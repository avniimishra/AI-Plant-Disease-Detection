from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

import torch
from PIL import Image

# Allow running as a script: `python backend/app/ml/predict.py ...`
if __package__ is None or __package__ == "":
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from backend.app.core.config import resolve_model_path
from backend.app.ml.dataset import build_transforms
from backend.app.ml.model import DEFAULT_MODEL_NAME, build_model


def _repo_root() -> Path:
    # backend/app/ml/predict.py -> repo root
    return Path(__file__).resolve().parents[3]


def default_models_dir() -> Path:
    return _repo_root() / "models_saved"


def default_checkpoint_path() -> Path:
    """Default checkpoint path (honors the MODEL_PATH environment variable)."""
    return resolve_model_path(os.getenv("MODEL_PATH"))


def default_class_labels_path() -> Path:
    return default_models_dir() / "class_labels.json"


def load_class_labels(path: Path | str | None = None) -> dict[str, str]:
    labels_path = Path(path) if path is not None else default_class_labels_path()
    if not labels_path.exists():
        raise FileNotFoundError(f"Class labels file not found: {labels_path}")
    with labels_path.open("r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError(f"Class labels must be a JSON object mapping index->label: {labels_path}")
    # Normalize keys to strings ("0", "1", ...)
    return {str(k): str(v) for k, v in data.items()}


def _extract_state_dict(checkpoint: Any) -> dict[str, torch.Tensor]:
    if isinstance(checkpoint, dict):
        for key in ("model_state_dict", "state_dict", "model"):
            value = checkpoint.get(key)
            if isinstance(value, dict):
                return value
        # Heuristic: a raw state dict (tensor values)
        if checkpoint and all(isinstance(v, torch.Tensor) for v in checkpoint.values()):
            return checkpoint  # type: ignore[return-value]
    raise ValueError(
        "Unsupported checkpoint format. Expected a dict with 'model_state_dict' "
        "or a raw state_dict."
    )


def load_model(
    checkpoint_path: Path | str | None = None,
    class_labels: dict[str, str] | None = None,
    device: torch.device | None = None,
) -> tuple[torch.nn.Module, dict[str, str], torch.device]:
    """Load the trained MobileNetV3 model and class labels for inference."""
    ckpt_path = Path(checkpoint_path) if checkpoint_path is not None else default_checkpoint_path()
    if not ckpt_path.exists():
        raise FileNotFoundError(f"Model checkpoint not found: {ckpt_path}")

    resolved_device = device or torch.device("cpu")
    checkpoint = torch.load(ckpt_path, map_location=resolved_device)

    labels = class_labels or load_class_labels()
    # Prefer labels embedded in checkpoint when present (keeps model/labels in sync).
    if isinstance(checkpoint, dict) and isinstance(checkpoint.get("class_indices"), dict):
        labels = {str(k): str(v) for k, v in checkpoint["class_indices"].items()}

    num_classes = len(labels)
    if isinstance(checkpoint, dict) and checkpoint.get("num_classes") is not None:
        num_classes = int(checkpoint["num_classes"])

    model_name = DEFAULT_MODEL_NAME
    if isinstance(checkpoint, dict) and isinstance(checkpoint.get("model_name"), str):
        model_name = checkpoint["model_name"]

    model = build_model(num_classes=num_classes, pretrained=False, freeze_backbone_layers=False, model_name=model_name)
    state_dict = _extract_state_dict(checkpoint)
    model.load_state_dict(state_dict)
    model.to(resolved_device)
    model.eval()
    return model, labels, resolved_device


def _load_image(image_path: Path | str) -> Image.Image:
    path = Path(image_path)
    if not path.exists():
        raise FileNotFoundError(f"Image not found: {path}")
    with Image.open(path) as img:
        return img.convert("RGB")


def predict_image(
    image_path: Path | str,
    top_k: int = 3,
    checkpoint_path: Path | str | None = None,
    class_labels_path: Path | str | None = None,
    device: torch.device | None = None,
) -> list[dict[str, Any]]:
    """
    Predict top-k classes for an image.

    Returns a JSON-serializable list of dicts:
      [{"rank": 1, "class_index": 0, "class_name": "...", "confidence": 0.98}, ...]
    """
    if top_k < 1:
        raise ValueError("top_k must be >= 1")

    labels = load_class_labels(class_labels_path)
    model, labels, resolved_device = load_model(
        checkpoint_path=checkpoint_path,
        class_labels=labels,
        device=device or torch.device("cpu"),
    )

    # Use the exact same val/test preprocessing as dataset.py
    transform = build_transforms(train=False)
    image = _load_image(image_path)
    input_tensor = transform(image).unsqueeze(0).to(resolved_device)

    k = min(top_k, len(labels))
    with torch.no_grad():
        logits = model(input_tensor)
        probs = torch.softmax(logits, dim=1).squeeze(0)
        top_probs, top_indices = torch.topk(probs, k=k)

    results: list[dict[str, Any]] = []
    for rank, (prob, idx) in enumerate(zip(top_probs.tolist(), top_indices.tolist()), start=1):
        class_index = int(idx)
        results.append(
            {
                "rank": rank,
                "class_index": class_index,
                "class_name": labels.get(str(class_index), f"class_{class_index}"),
                "confidence": float(prob),
            }
        )
    return results


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run plant disease inference on a single image.")
    parser.add_argument("--image", required=True, help="Path to the input image.")
    parser.add_argument("--top-k", type=int, default=3, help="Number of top predictions to return.")
    parser.add_argument(
        "--checkpoint",
        type=str,
        default=None,
        help="Path to model checkpoint (.pth). Defaults to models_saved/mobilenetv3_plant_disease.pth.",
    )
    parser.add_argument(
        "--class-labels",
        type=str,
        default=None,
        help="Path to class_labels.json. Defaults to models_saved/class_labels.json.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    predictions = predict_image(
        image_path=args.image,
        top_k=args.top_k,
        checkpoint_path=args.checkpoint,
        class_labels_path=args.class_labels,
    )
    result = {
        "image": str(Path(args.image)),
        "top_k": args.top_k,
        "predictions": predictions,
    }
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
