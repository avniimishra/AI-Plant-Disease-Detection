from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, Tuple

from torch.utils.data import DataLoader
from torchvision import datasets, transforms


IMAGENET_MEAN = [0.485, 0.456, 0.406]
IMAGENET_STD = [0.229, 0.224, 0.225]
IMAGE_SIZE = 224


def _repo_root() -> Path:
    # backend/app/ml/dataset.py -> repo root
    return Path(__file__).resolve().parents[3]


def default_data_dir() -> Path:
    return _repo_root() / "data" / "processed"


def default_class_indices_path() -> Path:
    return _repo_root() / "models_saved" / "class_indices.json"


def build_transforms(train: bool = False) -> transforms.Compose:
    """Build image transforms. Augmentation is applied only for training."""
    if train:
        return transforms.Compose(
            [
                transforms.Resize((IMAGE_SIZE, IMAGE_SIZE)),
                transforms.RandomHorizontalFlip(),
                transforms.RandomVerticalFlip(),
                transforms.RandomRotation(20),
                transforms.ColorJitter(
                    brightness=0.2,
                    contrast=0.2,
                    saturation=0.2,
                    hue=0.05,
                ),
                transforms.ToTensor(),
                transforms.Normalize(mean=IMAGENET_MEAN, std=IMAGENET_STD),
            ]
        )

    return transforms.Compose(
        [
            transforms.Resize((IMAGE_SIZE, IMAGE_SIZE)),
            transforms.ToTensor(),
            transforms.Normalize(mean=IMAGENET_MEAN, std=IMAGENET_STD),
        ]
    )


def save_class_indices(
    class_to_idx: Dict[str, int], output_path: Path = default_class_indices_path()
) -> Dict[str, str]:
    """
    Save deterministic class index mapping as {"0": "class_name", ...}.

    Returns the saved mapping (string keys for JSON compatibility).
    """
    index_to_class = {idx: name for name, idx in class_to_idx.items()}
    ordered = {str(i): index_to_class[i] for i in range(len(index_to_class))}

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as f:
        json.dump(ordered, f, indent=2)
        f.write("\n")
    return ordered


def create_datasets(
    data_dir: Path | str | None = None,
    class_indices_path: Path | str | None = None,
) -> Tuple[datasets.ImageFolder, datasets.ImageFolder, datasets.ImageFolder]:
    """Create train/val/test ImageFolder datasets from processed data directories."""
    root = Path(data_dir) if data_dir is not None else default_data_dir()
    train_dir = root / "train"
    val_dir = root / "val"
    test_dir = root / "test"

    for split_dir in (train_dir, val_dir, test_dir):
        if not split_dir.exists():
            raise FileNotFoundError(f"Dataset split directory not found: {split_dir}")

    train_ds = datasets.ImageFolder(train_dir, transform=build_transforms(train=True))
    val_ds = datasets.ImageFolder(val_dir, transform=build_transforms(train=False))
    test_ds = datasets.ImageFolder(test_dir, transform=build_transforms(train=False))

    # Ensure class mappings are consistent across splits.
    if train_ds.class_to_idx != val_ds.class_to_idx or train_ds.class_to_idx != test_ds.class_to_idx:
        raise ValueError(
            "Class mapping mismatch between splits. "
            f"train={train_ds.class_to_idx}, val={val_ds.class_to_idx}, test={test_ds.class_to_idx}"
        )

    indices_path = (
        Path(class_indices_path) if class_indices_path is not None else default_class_indices_path()
    )
    save_class_indices(train_ds.class_to_idx, indices_path)

    return train_ds, val_ds, test_ds


def create_dataloaders(
    data_dir: Path | str | None = None,
    batch_size: int = 32,
    num_workers: int = 0,
    class_indices_path: Path | str | None = None,
    pin_memory: bool = False,
) -> Tuple[DataLoader, DataLoader, DataLoader, Dict[str, str]]:
    """
    Create train/val/test data loaders.

    Returns (train_loader, val_loader, test_loader, class_indices).
    num_workers defaults to 0 for Windows/CPU-safe smoke tests.
    """
    train_ds, val_ds, test_ds = create_datasets(
        data_dir=data_dir,
        class_indices_path=class_indices_path,
    )

    train_loader = DataLoader(
        train_ds,
        batch_size=batch_size,
        shuffle=True,
        num_workers=num_workers,
        pin_memory=pin_memory,
    )
    val_loader = DataLoader(
        val_ds,
        batch_size=batch_size,
        shuffle=False,
        num_workers=num_workers,
        pin_memory=pin_memory,
    )
    test_loader = DataLoader(
        test_ds,
        batch_size=batch_size,
        shuffle=False,
        num_workers=num_workers,
        pin_memory=pin_memory,
    )

    index_to_class = {idx: name for name, idx in train_ds.class_to_idx.items()}
    class_indices = {str(i): index_to_class[i] for i in range(len(index_to_class))}
    return train_loader, val_loader, test_loader, class_indices
