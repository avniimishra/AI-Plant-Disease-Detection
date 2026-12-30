from __future__ import annotations

import json
import logging
from contextlib import asynccontextmanager
from typing import Any

from fastapi import Depends, FastAPI, File, HTTPException, Request, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import ValidationError
from PIL import UnidentifiedImageError
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.auth import (
    authenticate_user,
    create_access_token,
    get_current_user,
    get_optional_current_user,
    hash_password,
)
from backend.app.db.database import Base, engine, get_db
from backend.app.db.models import PredictionRecord, User
from backend.app.ml.predictor import PlantDiseasePredictor
from backend.app.rag.rag_engine import PlantDiseaseRAG
from backend.app.schemas import (
    AdvisoryRequest,
    AdvisoryResponse,
    ChatRequest,
    ChatResponse,
    LoginRequest,
    PredictionHistoryResponse,
    Token,
    UserCreate,
    UserResponse,
)
from backend.app.services.report_generator import generate_prediction_report

logger = logging.getLogger(__name__)


def _load_predictor() -> PlantDiseasePredictor:
    """Load and return the plant disease predictor (CPU, cached by caller)."""
    return PlantDiseasePredictor(device="cpu")


def _load_rag_engine() -> PlantDiseaseRAG:
    """Load and return the RAG advisory engine (KB + TF-IDF index cached by caller)."""
    return PlantDiseaseRAG()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Create tables before serving requests (SQLite local dev / PostgreSQL prod).
    Base.metadata.create_all(bind=engine)
    # Initialize once at startup so the model stays cached in memory on CPU.
    app.state.predictor = _load_predictor()
    app.state.model_loaded = True
    logger.info("PlantDiseasePredictor loaded and ready.")
    # Initialize RAG engine once at startup (lightweight TF-IDF index, no GPU).
    app.state.rag_engine = _load_rag_engine()
    app.state.rag_loaded = True
    logger.info("PlantDiseaseRAG loaded and ready.")
    yield


app = FastAPI(title="AI Plant Disease Detection API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],
)


def _get_predictor(app: FastAPI) -> PlantDiseasePredictor:
    predictor = getattr(app.state, "predictor", None)
    if predictor is None:
        raise HTTPException(status_code=503, detail="Model is not loaded.")
    return predictor


def _get_rag_engine(app: FastAPI) -> PlantDiseaseRAG:
    rag_engine = getattr(app.state, "rag_engine", None)
    if rag_engine is None:
        raise HTTPException(status_code=503, detail="RAG engine is not loaded.")
    return rag_engine


@app.get("/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "model_loaded": bool(getattr(app.state, "model_loaded", False)),
        "rag_loaded": bool(getattr(app.state, "rag_loaded", False)),
    }


@app.post("/auth/register", response_model=UserResponse)
def register(user_in: UserCreate, db: Session = Depends(get_db)) -> User:
    email = user_in.email.strip().lower()
    existing = db.query(User).filter(func.lower(User.email) == email).first()
    if existing is not None:
        raise HTTPException(status_code=400, detail="Email already registered")

    user = User(
        email=email,
        full_name=user_in.full_name.strip(),
        hashed_password=hash_password(user_in.password),
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail="Email already registered") from exc
    db.refresh(user)
    return user


@app.post(
    "/auth/login",
    response_model=Token,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "application/json": {"schema": LoginRequest.model_json_schema()},
                "application/x-www-form-urlencoded": {
                    "schema": {
                        "type": "object",
                        "properties": {
                            "username": {"type": "string", "format": "email"},
                            "email": {"type": "string", "format": "email"},
                            "password": {"type": "string"},
                        },
                        "required": ["password"],
                    }
                },
            },
        }
    },
)
async def login(request: Request, db: Session = Depends(get_db)) -> Token:
    content_type = (request.headers.get("content-type") or "").lower()
    try:
        if "application/json" in content_type:
            login_data = LoginRequest.model_validate(await request.json())
        else:
            # Also accept OAuth2 form-encoded credentials (username or email + password)
            # so the standard Bearer flow works with tokenUrl="/auth/login".
            form = await request.form()
            login_data = LoginRequest.model_validate(
                {
                    "email": form.get("username") or form.get("email"),
                    "password": form.get("password"),
                }
            )
    except (ValidationError, ValueError, TypeError) as exc:
        raise HTTPException(status_code=422, detail="Invalid login payload.") from exc

    user = authenticate_user(db, login_data.email, login_data.password)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return Token(access_token=create_access_token({"sub": user.email}))


@app.get("/auth/me", response_model=UserResponse)
def read_current_user(current_user: User = Depends(get_current_user)) -> User:
    return current_user


@app.get("/predictions", response_model=list[PredictionHistoryResponse])
def read_predictions(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[PredictionHistoryResponse]:
    records = (
        db.query(PredictionRecord)
        .filter(PredictionRecord.user_id == current_user.id)
        .order_by(PredictionRecord.created_at.desc(), PredictionRecord.id.desc())
        .all()
    )
    return [PredictionHistoryResponse.from_record(record) for record in records]


@app.post("/predict")
async def predict(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User | None = Depends(get_optional_current_user),
) -> dict[str, Any]:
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

    # Persist the prediction for authenticated users and anonymous uploads alike.
    # Include the saved record ID in the response so the UI can download a report immediately.
    try:
        predictions = result.get("predictions") or []
        top_prediction = predictions[0] if predictions else {}
        record = PredictionRecord(
            user_id=current_user.id if current_user is not None else None,
            image_filename=file.filename or "upload",
            predicted_class=str(top_prediction.get("class_name", "")),
            confidence=float(top_prediction.get("confidence", 0.0)),
            top_k_json=json.dumps(predictions),
        )
        db.add(record)
        db.commit()
        db.refresh(record)
        result["record_id"] = record.id
        result["record"] = {
            "id": record.id,
            "image_filename": record.image_filename,
            "predicted_class": record.predicted_class,
            "confidence": record.confidence,
            "created_at": record.created_at.isoformat() if record.created_at else None,
        }
    except Exception:
        logger.exception("Failed to save prediction record.")
        db.rollback()

    return result


@app.post("/advisory", response_model=AdvisoryResponse)
def advisory(request: AdvisoryRequest) -> AdvisoryResponse:
    """Return a grounded, RAG-based plant disease advisory from the curated KB."""
    rag_engine = _get_rag_engine(app)
    try:
        result = rag_engine.generate_advisory(
            disease_class=request.disease_class,
            question=request.question,
            top_k=request.top_k,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception:
        logger.exception("Advisory generation failed unexpectedly.")
        raise HTTPException(status_code=500, detail="Internal server error during advisory generation.")
    return AdvisoryResponse(**result)


@app.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest) -> ChatResponse:
    """Conversational, KB-grounded plant-disease assistant (local RAG, no paid API)."""
    rag_engine = _get_rag_engine(app)
    try:
        result = rag_engine.chat(
            message=request.message,
            disease_class=request.disease_class,
            history=[m.model_dump() for m in request.history],
            top_k=2,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception:
        logger.exception("Chat generation failed unexpectedly.")
        raise HTTPException(status_code=500, detail="Internal server error during chat generation.")
    return ChatResponse(
        reply=result["reply"],
        disease_class=result.get("disease_class"),
        sources=result.get("sources", []),
        suggested_questions=result.get("suggested_questions", []),
    )


@app.get("/predictions/{prediction_id}/report")
def download_prediction_report(
    prediction_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """Generate and download a PDF diagnostic report for a saved prediction."""
    record = (
        db.query(PredictionRecord)
        .filter(PredictionRecord.id == prediction_id, PredictionRecord.user_id == current_user.id)
        .first()
    )
    if record is None:
        raise HTTPException(status_code=404, detail="Prediction not found.")

    rag_engine = _get_rag_engine(app)
    try:
        advisory = rag_engine.generate_advisory(disease_class=record.predicted_class, top_k=1)
    except Exception:
        logger.exception("Failed to generate advisory for report (prediction_id=%s).", prediction_id)
        advisory = None

    try:
        pdf_buffer = generate_prediction_report(record=record, user=current_user, advisory=advisory)
    except Exception as exc:
        logger.exception("Failed to generate PDF report (prediction_id=%s).", prediction_id)
        raise HTTPException(status_code=500, detail="Failed to generate report.") from exc

    filename = f"plantguard_report_{record.id}.pdf"
    headers = {"Content-Disposition": f'attachment; filename="{filename}"'}
    return StreamingResponse(pdf_buffer, media_type="application/pdf", headers=headers)
