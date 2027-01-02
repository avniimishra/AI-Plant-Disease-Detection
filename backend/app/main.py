from __future__ import annotations

import io
import json
import logging
import warnings
from contextlib import asynccontextmanager
from typing import Any

from fastapi import Depends, FastAPI, File, HTTPException, Request, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from PIL import Image, UnidentifiedImageError
from pydantic import ValidationError
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.auth import (
    authenticate_user,
    create_access_token,
    get_current_user,
    get_optional_current_user,
    hash_password,
)
from backend.app.core import config as settings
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

logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL, logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

_UPLOAD_CHUNK_BYTES = 1024 * 1024  # 1 MiB per read chunk
_PIL_DECOMPRESSION_BOMB_ERROR = getattr(Image, "DecompressionBombError", Exception)


def _load_predictor() -> PlantDiseasePredictor:
    """Load and return the plant disease predictor (CPU, cached in app state)."""
    return PlantDiseasePredictor(checkpoint_path=settings.MODEL_PATH, device="cpu")


def _load_rag_engine() -> PlantDiseaseRAG:
    """Load and return the RAG advisory engine (KB + TF-IDF index cached in app state)."""
    return PlantDiseaseRAG()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Create tables before serving requests (SQLite local dev / PostgreSQL prod).
    Base.metadata.create_all(bind=engine)

    # Initialize model once at startup so it stays cached in memory on CPU.
    # If artifacts are missing, keep serving non-ML endpoints and report 503 on /predict.
    try:
        app.state.predictor = _load_predictor()
        app.state.model_loaded = True
        logger.info("PlantDiseasePredictor loaded and ready (checkpoint=%s).", settings.MODEL_PATH)
    except Exception:
        app.state.predictor = None
        app.state.model_loaded = False
        logger.exception("Failed to load PlantDiseasePredictor; /predict will return 503.")

    # Initialize RAG engine once at startup (lightweight TF-IDF index, no GPU).
    try:
        app.state.rag_engine = _load_rag_engine()
        app.state.rag_loaded = True
        logger.info("PlantDiseaseRAG loaded and ready.")
    except Exception:
        app.state.rag_engine = None
        app.state.rag_loaded = False
        logger.exception("Failed to load PlantDiseaseRAG; advisory/chat endpoints will return 503.")

    yield


app = FastAPI(
    title="PlantGuard AI API",
    description=(
        "REST API for PlantGuard AI: MobileNetV3-Large plant disease classification, "
        "JWT authentication, prediction history, RAG-based advisory & chatbot, and PDF reports."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],
)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Return a clean JSON 500 response instead of leaking stack traces."""
    logger.exception("Unhandled error on %s %s: %s", request.method, request.url.path, exc)
    return JSONResponse(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, content={"detail": "Internal server error."})


def _get_predictor(app: FastAPI) -> PlantDiseasePredictor:
    predictor = getattr(app.state, "predictor", None)
    if predictor is None:
        raise HTTPException(status_code=503, detail="Model is not loaded. Please check server configuration.")
    return predictor


def _get_rag_engine(app: FastAPI) -> PlantDiseaseRAG:
    rag_engine = getattr(app.state, "rag_engine", None)
    if rag_engine is None:
        raise HTTPException(status_code=503, detail="RAG engine is not loaded. Please try again later.")
    return rag_engine


def _safe_filename(raw_filename: str | None) -> str:
    """Strip directory components and bound length to the DB column size."""
    name = (raw_filename or "upload").replace("\\", "/").rsplit("/", 1)[-1].strip()
    return (name or "upload")[:255]


def _validate_image_bytes(image_bytes: bytes) -> None:
    """Verify the payload is a real, decodable JPEG, PNG, or WebP image."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(image_bytes)) as img:
                image_format = (img.format or "").upper()
                if image_format not in settings.ALLOWED_IMAGE_FORMATS:
                    raise HTTPException(
                        status_code=400,
                        detail="Unsupported image format. Only JPEG, PNG, and WebP images are allowed.",
                    )
                img.verify()
    except HTTPException:
        raise
    except (
        _PIL_DECOMPRESSION_BOMB_ERROR,
        Image.DecompressionBombWarning,
        UnidentifiedImageError,
        OSError,
        ValueError,
        SyntaxError,
    ) as exc:
        raise HTTPException(status_code=400, detail="Invalid or corrupt image file.") from exc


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
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database error during registration.")
        raise HTTPException(status_code=500, detail="Could not create account. Please try again.") from exc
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
    max_bytes = settings.MAX_UPLOAD_SIZE_BYTES
    max_mb = settings.MAX_UPLOAD_SIZE_MB

    try:
        # 1. Strict MIME type allowlist.
        content_type = (file.content_type or "").split(";")[0].strip().lower()
        if content_type not in settings.ALLOWED_IMAGE_CONTENT_TYPES:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Unsupported file type '{content_type or 'unknown'}'. "
                    "Please upload a JPEG (image/jpeg), PNG (image/png), or WebP (image/webp) image."
                ),
            )

        # 2. Early size check using multipart metadata when provided.
        if file.size is not None and file.size > max_bytes:
            raise HTTPException(
                status_code=400,
                detail=f"File is too large. Maximum allowed size is {max_mb} MB.",
            )

        # 3. Bounded chunked read so oversized payloads cannot exhaust server memory.
        buffer = bytearray()
        try:
            while True:
                chunk = await file.read(_UPLOAD_CHUNK_BYTES)
                if not chunk:
                    break
                buffer.extend(chunk)
                if len(buffer) > max_bytes:
                    raise HTTPException(
                        status_code=400,
                        detail=f"File is too large. Maximum allowed size is {max_mb} MB.",
                    )
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=400, detail="Could not read uploaded file.") from exc

        image_bytes = bytes(buffer)
        if not image_bytes:
            raise HTTPException(status_code=400, detail="Uploaded file is empty.")

        # 4. Verify bytes actually decode as JPEG/PNG/WebP (catches spoofed MIME types).
        _validate_image_bytes(image_bytes)
    finally:
        await file.close()

    predictor = _get_predictor(app)

    try:
        result = predictor.predict_from_bytes(image_bytes, top_k=3)
    except (
        _PIL_DECOMPRESSION_BOMB_ERROR,
        UnidentifiedImageError,
        OSError,
        ValueError,
        TypeError,
    ) as exc:
        # Corrupt/unsupported image bytes or invalid input.
        raise HTTPException(status_code=400, detail="Invalid or corrupt image file.") from exc
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Prediction failed unexpectedly.")
        raise HTTPException(status_code=500, detail="Internal server error during prediction.") from exc

    # Persist the prediction for authenticated users (and anonymously without owner link).
    # Include the saved record ID so the UI can download a report immediately.
    try:
        predictions = result.get("predictions") or []
        top_prediction = predictions[0] if predictions else {}
        record = PredictionRecord(
            user_id=current_user.id if current_user is not None else None,
            image_filename=_safe_filename(file.filename),
            predicted_class=str(top_prediction.get("class_name", ""))[:255],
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

    rag_engine = getattr(app.state, "rag_engine", None)
    advisory = None
    if rag_engine is not None:
        try:
            advisory = rag_engine.generate_advisory(disease_class=record.predicted_class, top_k=1)
        except Exception:
            logger.exception("Failed to generate advisory for report (prediction_id=%s).", prediction_id)

    try:
        pdf_buffer = generate_prediction_report(record=record, user=current_user, advisory=advisory)
    except Exception as exc:
        logger.exception("Failed to generate PDF report (prediction_id=%s).", prediction_id)
        raise HTTPException(status_code=500, detail="Failed to generate report.") from exc

    filename = f"plantguard_report_{record.id}.pdf"
    headers = {"Content-Disposition": f'attachment; filename="{filename}"'}
    return StreamingResponse(pdf_buffer, media_type="application/pdf", headers=headers)
