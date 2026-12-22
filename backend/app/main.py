from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from PIL import UnidentifiedImageError

from backend.app.ml.predictor import PlantDiseasePredictor

logger = logging.getLogger(__name__)


def _load_predictor() -> PlantDiseasePredictor:
    """Load and return the plant disease predictor (CPU, cached by caller)."""
    return PlantDiseasePredictor(device="cpu")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Initialize once at startup so the model stays cached in memory on CPU.
    app.state.predictor = _load_predictor()
    app.state.model_loaded = True
    logger.info("PlantDiseasePredictor loaded and ready.")
    yield


app = FastAPI(title="AI Plant Disease Detection API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _get_predictor(app: FastAPI) -> PlantDiseasePredictor:
    predictor = getattr(app.state, "predictor", None)
    if predictor is None:
        raise HTTPException(status_code=503, detail="Model is not loaded.")
    return predictor


@app.get("/health")
def health() -> dict[str, Any]:
    return {"status": "ok", "model_loaded": bool(getattr(app.state, "model_loaded", False))}


@app.post("/predict")
async def predict(file: UploadFile = File(...)) -> dict[str, Any]:
    content_type = (file.content_type or "").lower()
    if not content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="Invalid file type. Please upload an image.")

    try:
        image_bytes = await file.read()
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Could not read uploaded file.") from exc

    if not image_bytes:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    predictor = _get_predictor(app)

    try:
        result = predictor.predict_from_bytes(image_bytes, top_k=3)
    except (UnidentifiedImageError, OSError, ValueError, TypeError) as exc:
        # Corrupt/unsupported image bytes or invalid input.
        raise HTTPException(status_code=400, detail="Invalid or corrupt image file.") from exc
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Prediction failed unexpectedly.")
        raise HTTPException(status_code=500, detail="Internal server error during prediction.") from exc

    return result
