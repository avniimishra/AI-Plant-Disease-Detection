from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import torch
from sklearn.metrics import accuracy_score, precision_recall_fscore_support
from torch.utils.data import DataLoader

# Allow running as a script: `python backend/app/ml/evaluate.py ...`
if __package__ is None or __package__ == "":
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from backend.app.ml.dataset import build_transforms, create_datasets, default_data_dir
from backend.app.ml.predict import default_checkpoint_path, load_class_labels, load_model


def _repo_root() -> Path:
    # backend/app/ml/evaluate.py -> repo root
    return Path(__file__).resolve().parents[3]


def default_models_dir() -> Path:
    return _repo_root() / "models_saved"


def default_metrics_path() -> Path:
    return default_models_dir() / "eval_metrics.json"


def evaluate(
    checkpoint_path: Path | str | None = None,
    data_dir: Path | str | None = None,
    batch_size: int = 32,
    num_workers: int = 0,
    max_batches: int | None = None,
    device: torch.device | None = None,
) -> dict[str, Any]:
    """Evaluate a trained checkpoint on the processed test split."""
    resolved_device = device or torch.device("cpu")
    data_root = Path(data_dir) if data_dir is not None else default_data_dir()
    test_dir = data_root / "test"
    if not test_dir.exists():
        raise FileNotFoundError(f"Test split directory not found: {test_dir}")

    class_labels = load_class_labels()
    model, class_labels, resolved_device = load_model(
        checkpoint_path=checkpoint_path,
        class_labels=class_labels,
        device=resolved_device,
    )

    # Use the test dataset via create_datasets (ensures same mapping/transform conventions).
    # We rebuild a loader here so we can control batch_size/num_workers/max_batches explicitly.
    _train_ds, _val_ds, test_ds = create_datasets(data_dir=data_root)
    # create_datasets() builds the test dataset with val/test transforms already; keep it explicit.
    test_ds.transform = build_transforms(train=False)

    test_loader = DataLoader(
        test_ds,
        batch_size=batch_size,
        shuffle=False,
        num_workers=num_workers,
        pin_memory=False,
    )

    y_true: list[int] = []
    y_pred: list[int] = []
    total_loss = 0.0
    total_samples = 0
    batches_evaluated = 0
    criterion = torch.nn.CrossEntropyLoss()

    with torch.no_grad():
        for batch_idx, (inputs, targets) in enumerate(test_loader, start=1):
            inputs = inputs.to(resolved_device)
            targets = targets.to(resolved_device)

            logits = model(inputs)
            loss = criterion(logits, targets)
            preds = torch.argmax(logits, dim=1)

            batch_size_actual = targets.size(0)
            total_loss += loss.item() * batch_size_actual
            total_samples += batch_size_actual
            batches_evaluated += 1

            y_true.extend(targets.cpu().tolist())
            y_pred.extend(preds.cpu().tolist())

            if max_batches is not None and batch_idx >= max_batches:
                break

    if total_samples == 0:
        raise ValueError("No test samples were evaluated. Check the test dataset and max_batches setting.")

    accuracy = float(accuracy_score(y_true, y_pred))
    precision_macro, recall_macro, f1_macro, _ = precision_recall_fscore_support(
        y_true,
        y_pred,
        average="macro",
        zero_division=0,
    )
    avg_loss = total_loss / total_samples

    metrics: dict[str, Any] = {
        "checkpoint_path": str((Path(checkpoint_path) if checkpoint_path else default_checkpoint_path()).as_posix()),
        "data_dir": str(data_root.as_posix()),
        "split": "test",
        "device": str(resolved_device),
        "num_classes": len(class_labels),
        "samples_evaluated": int(total_samples),
        "batches_evaluated": int(batches_evaluated),
        "max_batches": max_batches,
        "batch_size": batch_size,
        "num_workers": num_workers,
        "loss": float(avg_loss),
        "accuracy": accuracy,
        "precision_macro": float(precision_macro),
        "recall_macro": float(recall_macro),
        "f1_macro": float(f1_macro),
    }
    return metrics


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Evaluate plant disease classifier on the test split.")
    parser.add_argument(
        "--checkpoint",
        type=str,
        default=None,
        help="Path to model checkpoint (.pth). Defaults to models_saved/mobilenetv3_plant_disease.pth.",
    )
    parser.add_argument(
        "--data-dir",
        type=str,
        default=None,
        help="Processed data directory containing train/val/test folders.",
    )
    parser.add_argument("--batch-size", type=int, default=32, help="Batch size for evaluation.")
    parser.add_argument("--num-workers", type=int, default=0, help="DataLoader worker count.")
    parser.add_argument(
        "--max-batches",
        type=int,
        default=None,
        help="Limit number of batches for a fast CPU smoke test.",
    )
    parser.add_argument(
        "--output",
        type=str,
        default=None,
        help="Where to save metrics JSON. Defaults to models_saved/eval_metrics.json.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    metrics = evaluate(
        checkpoint_path=args.checkpoint,
        data_dir=args.data_dir,
        batch_size=args.batch_size,
        num_workers=args.num_workers,
        max_batches=args.max_batches,
        device=torch.device("cpu"),
    )

    output_path = Path(args.output) if args.output else default_metrics_path()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as f:
        json.dump(metrics, f, indent=2)
        f.write("\n")

    print(json.dumps(metrics, indent=2))
    print(f"Saved evaluation metrics to {output_path}")


if __name__ == "__main__":
    main()
