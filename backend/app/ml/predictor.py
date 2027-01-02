from __future__ import annotations

import argparse
import io
import json
import os
import sys
from pathlib import Path
from typing import Any

import torch
from PIL import Image
from torchvision import transforms

# Allow running as a script: `python backend/app/ml/predictor.py ...`
if __package__ is None or __package__ == "":
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from backend.app.core.config import resolve_model_path
from backend.app.ml.model import DEFAULT_MODEL_NAME, build_model

# Preprocessing constants (must match training/evaluation).
IMAGE_SIZE = 224
IMAGENET_MEAN = [0.485, 0.456, 0.406]
IMAGENET_STD = [0.229, 0.224, 0.225]


def _repo_root() -> Path:
    # backend/app/ml/predictor.py -> repo root
    return Path(__file__).resolve().parents[3]


def default_models_dir() -> Path:
    return _repo_root() / "models_saved"


def default_checkpoint_path() -> Path:
    """Default checkpoint path (honors the MODEL_PATH environment variable)."""
    return resolve_model_path(os.getenv("MODEL_PATH"))


def default_class_labels_path() -> Path:
    return default_models_dir() / "class_labels.json"


def build_inference_transform() -> transforms.Compose:
    """Build the deterministic inference transform (no augmentation)."""
    return transforms.Compose(
        [
            transforms.Resize((IMAGE_SIZE, IMAGE_SIZE)),
            transforms.ToTensor(),
            transforms.Normalize(mean=IMAGENET_MEAN, std=IMAGENET_STD),
        ]
    )


def load_class_labels(path: Path | str | None = None) -> dict[str, str]:
    """Load class labels from a JSON object mapping index -> class name."""
    labels_path = Path(path) if path is not None else default_class_labels_path()
    if not labels_path.exists():
        raise FileNotFoundError(f"Class labels file not found: {labels_path}")
    with labels_path.open("r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError(f"Class labels must be a JSON object mapping index->label: {labels_path}")
    # Normalize keys to strings ("0", "1", ...).
    return {str(k): str(v) for k, v in data.items()}


def _extract_state_dict(checkpoint: Any) -> dict[str, torch.Tensor]:
    """Extract a model state_dict from supported checkpoint formats."""
    if isinstance(checkpoint, dict):
        for key in ("model_state_dict", "state_dict", "model"):
            value = checkpoint.get(key)
            if isinstance(value, dict):
                return value
        # Heuristic: a raw state dict (tensor values).
        if checkpoint and all(isinstance(v, torch.Tensor) for v in checkpoint.values()):
            return checkpoint  # type: ignore[return-value]
    raise ValueError(
        "Unsupported checkpoint format. Expected a dict with 'model_state_dict' "
        "or a raw state_dict."
    )


class PlantDiseasePredictor:
    """
    Standalone plant-disease predictor.

    Loads the trained checkpoint and class labels once at initialization and keeps
    the model cached in memory on CPU for repeated inference calls.
    """

    def __init__(
        self,
        checkpoint_path: Path | str | None = None,
        class_labels_path: Path | str | None = None,
        device: str | torch.device | None = "cpu",
    ) -> None:
        self.checkpoint_path = Path(checkpoint_path) if checkpoint_path is not None else default_checkpoint_path()
        self.class_labels_path = Path(class_labels_path) if class_labels_path is not None else default_class_labels_path()
        self.device = torch.device(device) if device is not None else torch.device("cpu")

        checkpoint = self._load_checkpoint()
        self.class_labels = self._resolve_labels(checkpoint)
        self.model = self._load_model(checkpoint)
        self.transform = build_inference_transform()

    def _load_checkpoint(self) -> Any:
        """Load the checkpoint file once using safe (weights-only) unpickling."""
        if not self.checkpoint_path.exists():
            raise FileNotFoundError(f"Model checkpoint not found: {self.checkpoint_path}")
        return torch.load(self.checkpoint_path, map_location="cpu", weights_only=True)

    def _resolve_labels(self, checkpoint: Any) -> dict[str, str]:
        labels = load_class_labels(self.class_labels_path)
        # If the checkpoint embeds labels, prefer them for model/label sync.
        if isinstance(checkpoint, dict) and isinstance(checkpoint.get("class_indices"), dict):
            labels = {str(k): str(v) for k, v in checkpoint["class_indices"].items()}
        return labels

    def _load_model(self, checkpoint: Any) -> torch.nn.Module:
        num_classes = len(self.class_labels)
        if isinstance(checkpoint, dict) and checkpoint.get("num_classes") is not None:
            num_classes = int(checkpoint["num_classes"])

        model_name = DEFAULT_MODEL_NAME
        if isinstance(checkpoint, dict) and isinstance(checkpoint.get("model_name"), str):
            model_name = checkpoint["model_name"]

        model = build_model(
            num_classes=num_classes,
            pretrained=False,
            freeze_backbone_layers=False,
            model_name=model_name,
        )
        state_dict = _extract_state_dict(checkpoint)
        model.load_state_dict(state_dict)
        model.to(self.device)
        model.eval()
        return model

    @property
    def class_names(self) -> list[str]:
        """Class names ordered by class index."""
        return [self.class_labels[str(i)] for i in range(len(self.class_labels))]

    def _preprocess_image(self, image: Image.Image) -> torch.Tensor:
        if image.mode != "RGB":
            image = image.convert("RGB")
        tensor = self.transform(image)
        return tensor.unsqueeze(0)  # add batch dimension

    def _predict_tensor(self, input_tensor: torch.Tensor, top_k: int) -> list[dict[str, Any]]:
        if top_k < 1:
            raise ValueError("top_k must be >= 1")

        k = min(top_k, len(self.class_labels))
        input_tensor = input_tensor.to(self.device)

        with torch.inference_mode():
            logits = self.model(input_tensor)
            probs = torch.softmax(logits, dim=1).squeeze(0)
            top_probs, top_indices = torch.topk(probs, k=k)

        results: list[dict[str, Any]] = []
        for rank, (prob, idx) in enumerate(zip(top_probs.tolist(), top_indices.tolist()), start=1):
            class_index = int(idx)
            results.append(
                {
                    "rank": rank,
                    "class_index": class_index,
                    "class_name": self.class_labels.get(str(class_index), f"class_{class_index}"),
                    "confidence": round(float(prob), 6),
                }
            )
        return results

    def predict_from_path(self, image_path: Path | str, top_k: int = 3) -> dict[str, Any]:
        """Predict top-k classes for an image file path."""
        path = Path(image_path)
        if not path.exists():
            raise FileNotFoundError(f"Image not found: {path}")

        with Image.open(path) as img:
            image = img.convert("RGB")

        predictions = self._predict_tensor(self._preprocess_image(image), top_k=top_k)
        return {
            "image_path": str(path),
            "top_k": min(top_k, len(self.class_labels)),
            "predictions": predictions,
        }

    def predict_from_bytes(self, image_bytes: bytes, top_k: int = 3) -> dict[str, Any]:
        """Predict top-k classes for raw image bytes (e.g., FastAPI upload)."""
        if not isinstance(image_bytes, (bytes, bytearray)):
            raise TypeError("image_bytes must be bytes or bytearray")
        if len(image_bytes) == 0:
            raise ValueError("image_bytes is empty")

        with Image.open(io.BytesIO(image_bytes)) as img:
            image = img.convert("RGB")

        predictions = self._predict_tensor(self._preprocess_image(image), top_k=top_k)
        return {
            "top_k": min(top_k, len(self.class_labels)),
            "predictions": predictions,
        }

    def predict(self, image: Path | str | bytes | bytearray, top_k: int = 3) -> dict[str, Any]:
        """Convenience method: predict from a file path or raw image bytes."""
        if isinstance(image, (bytes, bytearray)):
            return self.predict_from_bytes(bytes(image), top_k=top_k)
        return self.predict_from_path(image, top_k=top_k)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run plant disease inference on a single image.")
    parser.add_argument("--image", required=True, help="Path to the input image.")
    parser.add_argument("--top-k", type=int, default=3, help="Number of top predictions to return.")
    parser.add_argument(
        "--checkpoint",
        type=str,
        default=None,
        help="Path to model checkpoint (.pth). Defaults to MODEL_PATH or models_saved/mobilenetv3_plant_disease.pth.",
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
    predictor = PlantDiseasePredictor(
        checkpoint_path=args.checkpoint,
        class_labels_path=args.class_labels,
    )
    result = predictor.predict_from_path(args.image, top_k=args.top_k)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
