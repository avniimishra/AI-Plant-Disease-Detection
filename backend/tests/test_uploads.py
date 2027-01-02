from __future__ import annotations

import io
from typing import Any

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.app.main as main_module
from backend.app.db.database import Base, get_db
from backend.app.db import models  # noqa: F401 - ensure models registered


def _make_image_bytes(fmt: str, size: tuple[int, int] = (32, 32)) -> bytes:
    buffer = io.BytesIO()
    color = (34, 139, 34) if fmt != "JPEG" else (120, 80, 40)
    Image.new("RGB", size, color).save(buffer, format=fmt)
    return buffer.getvalue()


class DecodingFakePredictor:
    """Avoids loading model weights, but decodes images like the real predictor."""

    def __init__(self) -> None:
        self.calls = 0

    def predict_from_bytes(self, image_bytes: bytes, top_k: int = 3) -> dict[str, Any]:
        # Mirrors PlantDiseasePredictor.predict_from_bytes decoding step so
        # corrupt/truncated payloads raise PIL errors instead of passing silently.
        with Image.open(io.BytesIO(image_bytes)) as img:
            img.convert("RGB").load()
        self.calls += 1
        return {
            "top_k": 3,
            "predictions": [
                {"rank": 1, "class_index": 0, "class_name": "Tomato___Early_blight", "confidence": 0.91},
                {"rank": 2, "class_index": 1, "class_name": "Tomato___Late_blight", "confidence": 0.06},
                {"rank": 3, "class_index": 2, "class_name": "Tomato___healthy", "confidence": 0.03},
            ],
        }


@pytest.fixture()
def predictor() -> DecodingFakePredictor:
    return DecodingFakePredictor()


@pytest.fixture()
def client(monkeypatch: pytest.MonkeyPatch, predictor: DecodingFakePredictor):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    monkeypatch.setattr(main_module, "_load_predictor", lambda: predictor)
    monkeypatch.setattr(main_module, "_load_rag_engine", lambda: object())
    monkeypatch.setattr(main_module, "engine", engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    main_module.app.dependency_overrides[get_db] = override_get_db
    with TestClient(main_module.app) as test_client:
        yield test_client

    main_module.app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def test_predict_accepts_png_jpeg_and_webp(client: TestClient, predictor: DecodingFakePredictor):
    for filename, content_type, fmt in [
        ("leaf.png", "image/png", "PNG"),
        ("leaf.jpg", "image/jpeg", "JPEG"),
        ("leaf.jpeg", "image/jpeg", "JPEG"),
        ("leaf.webp", "image/webp", "WEBP"),
    ]:
        res = client.post(
            "/predict",
            files={"file": (filename, _make_image_bytes(fmt), content_type)},
        )
        assert res.status_code == 200, res.text
        body = res.json()
        assert body["predictions"][0]["class_name"] == "Tomato___Early_blight"
        assert isinstance(body["record_id"], int)
        assert body["record"]["image_filename"] == filename

    assert predictor.calls == 4


def test_predict_accepts_content_type_with_parameters(client: TestClient):
    res = client.post(
        "/predict",
        files={"file": ("leaf.jpg", _make_image_bytes("JPEG"), "image/jpeg; charset=binary")},
    )
    assert res.status_code == 200, res.text


@pytest.mark.parametrize(
    "content_type",
    [
        "text/plain",
        "application/pdf",
        "application/octet-stream",
        "image/gif",
        "image/svg+xml",
        "image/bmp",
        "image/tiff",
        "",
    ],
)
def test_predict_rejects_disallowed_mime_types(
    client: TestClient,
    predictor: DecodingFakePredictor,
    content_type: str,
):
    res = client.post(
        "/predict",
        files={"file": ("upload.bin", _make_image_bytes("PNG"), content_type)},
    )
    assert res.status_code == 400
    assert "detail" in res.json()
    assert predictor.calls == 0


def test_predict_rejects_spoofed_mime_with_non_allowed_real_format(
    client: TestClient,
    predictor: DecodingFakePredictor,
):
    # Valid GIF bytes labeled image/png must be rejected by content sniffing.
    gif_bytes = _make_image_bytes("GIF")
    res = client.post("/predict", files={"file": ("fake.png", gif_bytes, "image/png")})
    assert res.status_code == 400
    assert predictor.calls == 0


@pytest.mark.parametrize("content_type", ["image/png", "image/jpeg", "image/webp"])
def test_predict_rejects_corrupt_bytes_labeled_as_image(
    client: TestClient,
    predictor: DecodingFakePredictor,
    content_type: str,
):
    res = client.post(
        "/predict",
        files={"file": ("corrupt.png", b"not-an-image-at-all-just-garbage", content_type)},
    )
    assert res.status_code == 400
    assert predictor.calls == 0


def test_predict_rejects_truncated_image(client: TestClient, predictor: DecodingFakePredictor):
    png = _make_image_bytes("PNG", size=(256, 256))
    truncated = png[: len(png) // 3]
    res = client.post("/predict", files={"file": ("truncated.png", truncated, "image/png")})
    assert res.status_code == 400
    assert predictor.calls == 0


def test_predict_rejects_empty_file(client: TestClient, predictor: DecodingFakePredictor):
    res = client.post("/predict", files={"file": ("empty.png", b"", "image/png")})
    assert res.status_code == 400
    assert "empty" in res.json()["detail"].lower()
    assert predictor.calls == 0


def test_predict_rejects_oversize_file_without_calling_predictor(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    predictor: DecodingFakePredictor,
):
    monkeypatch.setattr(main_module.settings, "MAX_UPLOAD_SIZE_BYTES", 4096)
    monkeypatch.setattr(main_module.settings, "MAX_UPLOAD_SIZE_MB", 1)

    # Larger than the (patched) limit; size check must trigger before decoding.
    payload = b"\x89PNG\r\n\x1a\n" + (b"\x00" * 10_000)
    res = client.post("/predict", files={"file": ("huge.png", payload, "image/png")})
    assert res.status_code == 400
    assert "too large" in res.json()["detail"].lower()
    assert predictor.calls == 0


def test_predict_default_upload_cap_is_reasonable():
    # Default cap is 10 MB, matching the documented upload policy.
    from backend.app.core import config

    assert config.MAX_UPLOAD_SIZE_BYTES == 10 * 1024 * 1024


def test_predict_sanitizes_filename_and_scopes_history_to_user(client: TestClient):
    reg = client.post(
        "/auth/register",
        json={"email": "grower@example.com", "full_name": "Grower", "password": "secret-pass-123"},
    )
    assert reg.status_code == 200
    token = client.post(
        "/auth/login",
        json={"email": "grower@example.com", "password": "secret-pass-123"},
    ).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    res = client.post(
        "/predict",
        files={"file": ("../../outside/leaf.png", _make_image_bytes("PNG"), "image/png")},
        headers=headers,
    )
    assert res.status_code == 200
    record_id = res.json()["record_id"]

    history = client.get("/predictions", headers=headers)
    assert history.status_code == 200
    assert len(history.json()) == 1
    assert history.json()[0]["image_filename"] == "leaf.png"

    # PDF report download works for the owner.
    pdf = client.get(f"/predictions/{record_id}/report", headers=headers)
    assert pdf.status_code == 200
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.content.startswith(b"%PDF")
    assert 'filename="plantguard_report_' in pdf.headers["content-disposition"]

    # Another user cannot access someone else's report.
    client.post(
        "/auth/register",
        json={"email": "other@example.com", "full_name": "Other", "password": "secret-pass-123"},
    )
    other_token = client.post(
        "/auth/login",
        json={"email": "other@example.com", "password": "secret-pass-123"},
    ).json()["access_token"]
    forbidden = client.get(
        f"/predictions/{record_id}/report",
        headers={"Authorization": f"Bearer {other_token}"},
    )
    assert forbidden.status_code == 404


def test_cors_allows_configured_origins_only(client: TestClient):
    allowed = client.options(
        "/predict",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert allowed.status_code == 200
    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert allowed.headers.get("access-control-allow-origin") != "*"

    disallowed = client.options(
        "/predict",
        headers={
            "Origin": "https://untrusted.example.com",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert disallowed.headers.get("access-control-allow-origin") != "https://untrusted.example.com"
