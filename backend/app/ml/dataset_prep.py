from __future__ import annotations

import json
import math
import random
import shutil
from pathlib import Path

from PIL import Image, UnidentifiedImageError


RANDOM_SEED = 42
SPLIT_RATIOS = {"train": 0.8, "val": 0.1, "test": 0.1}
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".gif", ".webp", ".tif", ".tiff"}


def is_valid_image(path: Path) -> bool:
    """Return True if the file is a readable image, else False."""
    try:
        with Image.open(path) as img:
            img.verify()
        # Re-open to ensure the image can be fully loaded/decoded.
        with Image.open(path) as img:
            img.load()
        return True
    except (UnidentifiedImageError, OSError, ValueError):
        return False


def split_counts(total: int) -> dict[str, int]:
    """Compute deterministic 80/10/10 split counts for a class."""
    n_train = math.floor(total * SPLIT_RATIOS["train"])
    n_val = math.floor(total * SPLIT_RATIOS["val"])
    n_test = total - n_train - n_val
    return {"train": n_train, "val": n_val, "test": n_test}


def gather_class_dirs(source_root: Path) -> list[Path]:
    """Return sorted class directories under the source root."""
    return sorted([p for p in source_root.iterdir() if p.is_dir()])


def gather_images(class_dir: Path) -> list[Path]:
    """Return sorted image candidate files from a class directory."""
    files = []
    for p in sorted(class_dir.iterdir()):
        if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS:
            files.append(p)
    return files


def prepare_dataset(
    source_root: Path,
    output_root: Path,
    summary_path: Path,
    seed: int = RANDOM_SEED,
) -> dict:
    if not source_root.exists():
        raise FileNotFoundError(f"Source directory not found: {source_root}")

    rng = random.Random(seed)
    class_dirs = gather_class_dirs(source_root)

    summary: dict = {
        "source": str(source_root.as_posix()),
        "output": str(output_root.as_posix()),
        "seed": seed,
        "ratios": SPLIT_RATIOS,
        "total_images": 0,
        "class_count": len(class_dirs),
        "classes": {},
    }

    for split in SPLIT_RATIOS:
        (output_root / split).mkdir(parents=True, exist_ok=True)

    for class_dir in class_dirs:
        class_name = class_dir.name
        candidates = gather_images(class_dir)

        valid_images: list[Path] = []
        corrupted: list[str] = []
        for img_path in candidates:
            if is_valid_image(img_path):
                valid_images.append(img_path)
            else:
                corrupted.append(img_path.name)

        rng.shuffle(valid_images)
        counts = split_counts(len(valid_images))

        split_assignments: dict[str, list[Path]] = {
            "train": valid_images[: counts["train"]],
            "val": valid_images[counts["train"] : counts["train"] + counts["val"]],
            "test": valid_images[counts["train"] + counts["val"] :],
        }

        # Safety check: all valid images are assigned.
        assigned_total = sum(len(v) for v in split_assignments.values())
        if assigned_total != len(valid_images):
            raise RuntimeError(
                f"Split assignment mismatch for {class_name}: "
                f"{assigned_total} != {len(valid_images)}"
            )

        for split_name, files in split_assignments.items():
            dest_dir = output_root / split_name / class_name
            dest_dir.mkdir(parents=True, exist_ok=True)
            for src in files:
                dest = dest_dir / src.name
                if dest.exists():
                    raise FileExistsError(
                        f"Destination already exists: {dest}. "
                        "Aborting to avoid overwriting data."
                    )
                shutil.move(str(src), str(dest))

        class_summary = {
            "total": len(valid_images),
            "train": len(split_assignments["train"]),
            "val": len(split_assignments["val"]),
            "test": len(split_assignments["test"]),
            "corrupted_skipped": len(corrupted),
            "corrupted_files": corrupted,
        }
        summary["classes"][class_name] = class_summary
        summary["total_images"] += len(valid_images)

        print(
            f"[{class_name}] total={class_summary['total']} "
            f"train={class_summary['train']} val={class_summary['val']} "
            f"test={class_summary['test']} corrupted={class_summary['corrupted_skipped']}"
        )

    summary_path.parent.mkdir(parents=True, exist_ok=True)
    with summary_path.open("w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
        f.write("\n")

    print(f"\nSummary written to: {summary_path}")
    print(f"Total images: {summary['total_images']}")
    print(f"Class count: {summary['class_count']}")
    return summary


def main() -> None:
    repo_root = Path(__file__).resolve().parents[3]
    source_root = repo_root / "data" / "raw" / "plantvillage"
    output_root = repo_root / "data" / "processed"
    summary_path = repo_root / "data" / "dataset_summary.json"
    prepare_dataset(source_root, output_root, summary_path)


if __name__ == "__main__":
    main()
