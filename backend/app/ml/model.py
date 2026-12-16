from __future__ import annotations

from typing import Iterable

import timm
import torch
from torch import nn


DEFAULT_MODEL_NAME = "mobilenetv3_large_100"
DEFAULT_NUM_CLASSES = 38


def create_mobilenet_v3(
    num_classes: int = DEFAULT_NUM_CLASSES,
    pretrained: bool = True,
    model_name: str = DEFAULT_MODEL_NAME,
) -> nn.Module:
    """Create a MobileNetV3-Large transfer-learning classifier."""
    model = timm.create_model(model_name, pretrained=pretrained, num_classes=num_classes)
    return model


def get_backbone_parameters(model: nn.Module) -> Iterable[nn.Parameter]:
    """
    Return parameters belonging to the backbone (feature extractor).

    For timm MobileNetV3 models this corresponds to `model.forward_features`
    / non-classifier parameters. We treat the classifier head as parameters
    named `classifier*` and everything else as backbone.
    """
    for name, param in model.named_parameters():
        if not name.startswith("classifier"):
            yield param


def get_classifier_parameters(model: nn.Module) -> Iterable[nn.Parameter]:
    """Return parameters belonging to the classifier head."""
    for name, param in model.named_parameters():
        if name.startswith("classifier"):
            yield param


def freeze_backbone(model: nn.Module) -> None:
    """Freeze backbone parameters for transfer learning (train classifier only)."""
    for param in get_backbone_parameters(model):
        param.requires_grad = False
    for param in get_classifier_parameters(model):
        param.requires_grad = True


def unfreeze_backbone(model: nn.Module) -> None:
    """Unfreeze all model parameters for fine-tuning."""
    for param in model.parameters():
        param.requires_grad = True


def build_model(
    num_classes: int = DEFAULT_NUM_CLASSES,
    pretrained: bool = True,
    freeze_backbone_layers: bool = True,
    model_name: str = DEFAULT_MODEL_NAME,
) -> nn.Module:
    """
    Build a MobileNetV3 classifier and optionally freeze backbone layers.

    Args:
        num_classes: Number of output classes.
        pretrained: Whether to load ImageNet-pretrained weights.
        freeze_backbone_layers: If True, freeze feature extractor params.
        model_name: timm model name.
    """
    model = create_mobilenet_v3(
        num_classes=num_classes,
        pretrained=pretrained,
        model_name=model_name,
    )
    if freeze_backbone_layers:
        freeze_backbone(model)
    else:
        unfreeze_backbone(model)
    return model


def count_parameters(model: nn.Module) -> dict[str, int]:
    """Return total/trainable parameter counts (useful for logs/tests)."""
    total = sum(p.numel() for p in model.parameters())
    trainable = sum(p.numel() for p in model.parameters() if p.requires_grad)
    return {"total": total, "trainable": trainable}
