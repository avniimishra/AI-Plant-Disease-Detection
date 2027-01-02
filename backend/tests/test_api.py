from __future__ import annotations

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.app.main as main_module
from backend.app.db.database import Base, get_db
from backend.app.db import models  # noqa: F401 - ensure models registered


class FakePredictor:
    def predict_from_bytes(self, image_bytes: bytes, top_k: int = 3) -> dict[str, Any]:
        return {
            "predictions": [
                {"rank": 1, "class_name": "Tomato___Early_blight", "confidence": 0.91},
                {"rank": 2, "class_name": "Tomato___Late_blight", "confidence": 0.06},
                {"rank": 3, "class_name": "Tomato___healthy", "confidence": 0.03},
            ]
        }


class FakeRAG:
    def generate_advisory(self, disease_class: str, question: str | None = None, top_k: int = 2) -> dict[str, Any]:
        return {
            "disease_class": disease_class,
            "answer": f"Grounded advisory for {disease_class}.",
            "sources": [
                {"disease_key": disease_class, "disease_name": disease_class, "crop": "Tomato", "score": 0.99}
            ],
            "retrieval_scores": [{"disease_key": disease_class, "score": 0.99}],
        }

    def chat(self, message: str, disease_class: str | None = None, history: list[dict] | None = None, top_k: int = 2) -> dict[str, Any]:
        resolved = disease_class or "Tomato___Early_blight"
        return {
            "reply": f"Grounded reply: {message}",
            "disease_class": resolved,
            "sources": [
                {"disease_key": resolved, "disease_name": resolved, "crop": "Tomato", "score": 0.95}
            ],
            "suggested_questions": ["What are the symptoms?"],
        }


@pytest.fixture()
def client(monkeypatch: pytest.MonkeyPatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    # Prevent heavy model/RAG loads and avoid writing to the real DB engine during lifespan.
    monkeypatch.setattr(main_module, "_load_predictor", lambda: FakePredictor())
    monkeypatch.setattr(main_module, "_load_rag_engine", lambda: FakeRAG())
    monkeypatch.setattr(main_module, "engine", engine)
    monkeypatch.setattr(main_module, "Base", Base)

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


def _register_user(client: TestClient, email: str = "test@example.com", password: str = "password123") -> dict[str, Any]:
    res = client.post(
        "/auth/register",
        json={"email": email, "full_name": "Test User", "password": password},
    )
    assert res.status_code == 200, res.text
    return res.json()


def _login_user(client: TestClient, email: str = "test@example.com", password: str = "password123") -> str:
    res = client.post("/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    data = res.json()
    assert "access_token" in data
    assert data.get("token_type") == "bearer"
    return data["access_token"]


def test_health_returns_ok(client: TestClient):
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok", "model_loaded": True, "rag_loaded": True}


def test_register_login_and_me(client: TestClient):
    created = _register_user(client)
    assert created["email"] == "test@example.com"
    assert created["full_name"] == "Test User"
    assert "id" in created

    token = _login_user(client)
    me = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    me_data = me.json()
    assert me_data["email"] == "test@example.com"
    assert me_data["full_name"] == "Test User"
    assert me_data["id"] == created["id"]


def test_predictions_requires_auth(client: TestClient):
    res = client.get("/predictions")
    assert res.status_code == 401


def test_predictions_returns_list_for_authenticated_user(client: TestClient):
    _register_user(client, email="history@example.com")
    token = _login_user(client, email="history@example.com")

    res = client.get("/predictions", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    data = res.json()
    assert isinstance(data, list)
    assert data == []


def test_advisory_returns_grounded_sources(client: TestClient):
    res = client.post(
        "/advisory",
        json={"disease_class": "Tomato___Early_blight", "question": "How do I treat it?", "top_k": 2},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["disease_class"] == "Tomato___Early_blight"
    assert "Grounded advisory" in data["answer"]
    assert isinstance(data["sources"], list)
    assert len(data["sources"]) >= 1
    assert data["sources"][0]["disease_key"] == "Tomato___Early_blight"
    assert isinstance(data["retrieval_scores"], list)


def test_chat_returns_grounded_sources(client: TestClient):
    res = client.post(
        "/chat",
        json={
            "message": "What should I do about early blight?",
            "disease_class": "Tomato___Early_blight",
            "history": [{"role": "user", "content": "Hi"}],
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert "Grounded reply" in data["reply"]
    assert data["disease_class"] == "Tomato___Early_blight"
    assert isinstance(data["sources"], list)
    assert len(data["sources"]) >= 1
    assert data["sources"][0]["disease_key"] == "Tomato___Early_blight"
    assert isinstance(data["suggested_questions"], list)
