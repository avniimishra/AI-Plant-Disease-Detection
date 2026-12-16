from __future__ import annotations

import argparse
import json
import random
import sys
import time
from pathlib import Path
from typing import Dict

import torch
from torch import nn
from torch.optim import AdamW
from torch.optim.lr_scheduler import CosineAnnealingLR
from torch.utils.data import DataLoader

# Allow running as a script: `python backend/app/ml/train.py ...`
if __package__ is None or __package__ == "":
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from backend.app.ml.dataset import create_dataloaders, default_data_dir
from backend.app.ml.model import build_model, count_parameters


def _repo_root() -> Path:
    # backend/app/ml/train.py -> repo root
    return Path(__file__).resolve().parents[3]


def default_models_dir() -> Path:
    return _repo_root() / "models_saved"


def set_seed(seed: int = 42) -> None:
    random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)


def get_device() -> torch.device:
    if torch.cuda.is_available():
        return torch.device("cuda")
    return torch.device("cpu")


def accuracy_from_logits(logits: torch.Tensor, targets: torch.Tensor) -> float:
    preds = torch.argmax(logits, dim=1)
    correct = (preds == targets).sum().item()
    total = targets.numel()
    return float(correct) / float(total) if total else 0.0


def run_epoch(
    model: nn.Module,
    loader: DataLoader,
    criterion: nn.Module,
    device: torch.device,
    optimizer: AdamW | None = None,
    max_batches: int | None = None,
) -> Dict[str, float]:
    """Run one train or eval epoch. If optimizer is None, runs in eval mode."""
    is_train = optimizer is not None
    model.train(is_train)

    total_loss = 0.0
    total_correct = 0
    total_samples = 0
    batch_count = 0

    for batch_idx, (inputs, targets) in enumerate(loader, start=1):
        inputs = inputs.to(device)
        targets = targets.to(device)

        if is_train:
            optimizer.zero_grad(set_to_none=True)

        with torch.set_grad_enabled(is_train):
            logits = model(inputs)
            loss = criterion(logits, targets)
            if is_train:
                loss.backward()
                optimizer.step()

        batch_size = targets.size(0)
        total_loss += loss.item() * batch_size
        total_correct += (torch.argmax(logits, dim=1) == targets).sum().item()
        total_samples += batch_size
        batch_count += 1

        if max_batches is not None and batch_idx >= max_batches:
            break

    avg_loss = total_loss / total_samples if total_samples else 0.0
    acc = total_correct / total_samples if total_samples else 0.0
    return {
        "loss": avg_loss,
        "accuracy": acc,
        "samples": float(total_samples),
        "batches": float(batch_count),
    }


def train(
    epochs: int = 5,
    batch_size: int = 32,
    lr: float = 1e-3,
    max_batches: int | None = None,
    data_dir: Path | str | None = None,
    num_workers: int = 0,
    seed: int = 42,
    freeze_backbone: bool = True,
) -> Dict:
    set_seed(seed)
    device = get_device()

    models_dir = default_models_dir()
    models_dir.mkdir(parents=True, exist_ok=True)
    checkpoint_path = models_dir / "mobilenetv3_plant_disease.pth"
    labels_path = models_dir / "class_labels.json"
    metrics_path = models_dir / "training_metrics.json"

    data_root = Path(data_dir) if data_dir is not None else default_data_dir()
    train_loader, val_loader, _test_loader, class_indices = create_dataloaders(
        data_dir=data_root,
        batch_size=batch_size,
        num_workers=num_workers,
    )

    # Persist class labels in the requested location/name.
    with labels_path.open("w", encoding="utf-8") as f:
        json.dump(class_indices, f, indent=2)
        f.write("\n")

    model = build_model(num_classes=len(class_indices), pretrained=True, freeze_backbone_layers=freeze_backbone)
    model.to(device)

    criterion = nn.CrossEntropyLoss()
    optimizer = AdamW((p for p in model.parameters() if p.requires_grad), lr=lr)
    scheduler = CosineAnnealingLR(optimizer, T_max=max(epochs, 1))

    params = count_parameters(model)
    history = []
    best_val_accuracy = -1.0
    best_epoch = -1

    print(f"Device: {device}")
    print(f"Data dir: {data_root}")
    print(f"Classes: {len(class_indices)}")
    print(f"Train batches: {len(train_loader)} | Val batches: {len(val_loader)}")
    print(f"Params: total={params['total']} trainable={params['trainable']}")
    if max_batches is not None:
        print(f"Max batches per epoch: {max_batches} (smoke-test mode)")

    for epoch in range(1, epochs + 1):
        epoch_start = time.time()
        train_metrics = run_epoch(
            model=model,
            loader=train_loader,
            criterion=criterion,
            device=device,
            optimizer=optimizer,
            max_batches=max_batches,
        )
        val_metrics = run_epoch(
            model=model,
            loader=val_loader,
            criterion=criterion,
            device=device,
            optimizer=None,
            max_batches=max_batches,
        )
        scheduler.step()
        epoch_time = time.time() - epoch_start

        current_lr = optimizer.param_groups[0]["lr"] if optimizer.param_groups else lr
        record = {
            "epoch": epoch,
            "lr": current_lr,
            "train_loss": train_metrics["loss"],
            "train_accuracy": train_metrics["accuracy"],
            "val_loss": val_metrics["loss"],
            "val_accuracy": val_metrics["accuracy"],
            "train_samples": int(train_metrics["samples"]),
            "val_samples": int(val_metrics["samples"]),
            "epoch_seconds": round(epoch_time, 3),
        }
        history.append(record)

        print(
            f"Epoch {epoch}/{epochs} "
            f"train_loss={record['train_loss']:.4f} train_acc={record['train_accuracy']:.4f} "
            f"val_loss={record['val_loss']:.4f} val_acc={record['val_accuracy']:.4f} "
            f"lr={current_lr:.6f} time={record['epoch_seconds']:.1f}s"
        )

        if record["val_accuracy"] > best_val_accuracy:
            best_val_accuracy = record["val_accuracy"]
            best_epoch = epoch
            checkpoint = {
                "model_state_dict": model.state_dict(),
                "model_name": "mobilenetv3_large_100",
                "num_classes": len(class_indices),
                "class_indices": class_indices,
                "epoch": epoch,
                "val_accuracy": best_val_accuracy,
                "val_loss": record["val_loss"],
            }
            torch.save(checkpoint, checkpoint_path)
            print(f"  Saved best checkpoint to {checkpoint_path} (val_acc={best_val_accuracy:.4f})")

    metrics = {
        "model_name": "mobilenetv3_large_100",
        "num_classes": len(class_indices),
        "device": str(device),
        "epochs": epochs,
        "batch_size": batch_size,
        "learning_rate": lr,
        "max_batches": max_batches,
        "freeze_backbone": freeze_backbone,
        "parameter_counts": params,
        "best_epoch": best_epoch,
        "best_val_accuracy": best_val_accuracy,
        "history": history,
        "checkpoint_path": str(checkpoint_path.as_posix()),
        "class_labels_path": str(labels_path.as_posix()),
    }

    with metrics_path.open("w", encoding="utf-8") as f:
        json.dump(metrics, f, indent=2)
        f.write("\n")

    print(f"Saved class labels to {labels_path}")
    print(f"Saved training metrics to {metrics_path}")
    if best_epoch > 0:
        print(f"Best validation accuracy: {best_val_accuracy:.4f} (epoch {best_epoch})")
    else:
        print("No checkpoint saved (no epochs completed).")

    return metrics


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Train MobileNetV3 plant disease classifier.")
    parser.add_argument("--epochs", type=int, default=5, help="Number of training epochs.")
    parser.add_argument("--batch-size", type=int, default=32, help="Batch size for data loaders.")
    parser.add_argument("--lr", type=float, default=1e-3, help="Learning rate for AdamW.")
    parser.add_argument(
        "--max-batches",
        type=int,
        default=None,
        help="Limit batches per epoch (for fast CPU smoke tests).",
    )
    parser.add_argument(
        "--data-dir",
        type=str,
        default=None,
        help="Processed data directory containing train/val/test folders.",
    )
    parser.add_argument("--num-workers", type=int, default=0, help="DataLoader worker count.")
    parser.add_argument("--seed", type=int, default=42, help="Random seed.")
    parser.add_argument(
        "--unfreeze-backbone",
        action="store_true",
        help="Unfreeze backbone for full fine-tuning (default freezes backbone).",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    train(
        epochs=args.epochs,
        batch_size=args.batch_size,
        lr=args.lr,
        max_batches=args.max_batches,
        data_dir=args.data_dir,
        num_workers=args.num_workers,
        seed=args.seed,
        freeze_backbone=not args.unfreeze_backbone,
    )


if __name__ == "__main__":
    main()
