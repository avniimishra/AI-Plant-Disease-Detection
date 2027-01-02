# PlantGuard AI — Plant Disease Detection & Agronomic Advisory

[![Python 3.13](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.168-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![PyTorch](https://img.shields.io/badge/PyTorch-2.15-EE4C2C?logo=pytorch&logoColor=white)](https://pytorch.org/)
[![React 19](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)](https://react.dev/)
[![Tailwind CSS v4](https://img.shields.io/badge/Tailwind_CSS-v4-06B6D4?logo=tailwindcss&logoColor=white)](https://tailwindcss.com/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![Docker Compose](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)](https://docs.docker.com/compose/)

PlantGuard AI is a full-stack plant disease detection and crop advisory platform. A grower uploads a leaf photo, a **MobileNetV3-Large** convolutional neural network classifies it across **38 PlantVillage crop/disease classes** (across 14 crops), and a local **RAG advisory engine and chatbot** ground treatment and prevention guidance in a curated agronomy knowledge base. Results are saved per user, visualized on an analytics dashboard, and exportable as polished **PDF diagnostic reports**.

Everything runs locally — CPU-only inference, local TF-IDF retrieval (no paid LLM API key required), SQLite out of the box or PostgreSQL via Docker Compose.

---

## Key Features

- **MobileNetV3-Large Transfer Learning (`timm` `mobilenetv3_large_100`)**
  - ImageNet-pretrained backbone with a 38-way classification head, 224×224 ImageNet-normalized preprocessing, and training-time augmentation (flips, rotation, color jitter).
  - Supports frozen-backbone head training and optional full fine-tuning (`--unfreeze-backbone`), AdamW + cosine annealing LR.
  - Checkpoint loaded **once at startup** on CPU and cached in memory (`weights_only=True` safe unpickling) for fast Top-3 softmax inference.
- **FastAPI + JWT Authentication**
  - Email/password registration and login with **bcrypt** password hashing and signed **HS256 JWT** Bearer tokens (`python-jose`).
  - Supports JSON login and OAuth2 form login (`tokenUrl="/auth/login"`), protected routes via FastAPI dependencies, and per-user data isolation on history and reports.
- **SQLAlchemy + PostgreSQL**
  - SQLAlchemy 2.0 ORM (`User`, `PredictionRecord`) with `pool_pre_ping` and automatic table creation at startup.
  - PostgreSQL 16 in Docker Compose (or any `DATABASE_URL`); zero-config local **SQLite** fallback when Postgres isn't running.
- **RAG Advisory & Chatbot**
  - Retrieval-augmented generation over a curated local knowledge base (`backend/app/rag/disease_kb.json`) with **39 entries**: all 38 PlantVillage classes plus a general guidance fallback.
  - **scikit-learn TF-IDF + cosine similarity** retrieval, intent detection (symptoms, causes, organic treatment, chemical treatment, prevention, overview), multi-turn disease context from chat history, cited sources with retrieval scores, suggested follow-up questions, and built-in safety notes.
  - Runs 100% locally — no external LLM API or network calls required.
- **PDF Diagnostic Reports (ReportLab)**
  - Styled A4 PDFs with grower/scan metadata, primary diagnosis & confidence, Top-3 predictions table, and knowledge-base advisory (symptoms, causes, organic & chemical treatments, prevention) plus an agricultural safety disclaimer.
  - Downloadable immediately after a scan or from history; restricted to the record owner.
- **Dark Mode**
  - Persistent theme toggle (`localStorage` + system preference) using Tailwind CSS v4 `.dark` variant across pages, cards, forms, and charts.
- **Top-3 Pie Chart & Dashboard Analytics**
  - Interactive Top-3 confidence donut chart (`recharts`) plus ranked confidence bars, scan summary stat cards (total scans, healthy scans, issues detected, recent scan), and a searchable/filterable history table.
- **Hardened Uploads & Environment-Driven Configuration**
  - Strict MIME allowlist (`image/jpeg`, `image/png`, `image/webp`) **and** real image format verification via Pillow (`img.verify()` + format check), decompression-bomb protection, and filename sanitization.
  - Bounded chunked reads with a default **10 MB** size cap reject oversized payloads before they exhaust memory.
  - Clean JSON `400` responses for bad types, oversize, empty, or corrupt uploads (never `500`).
  - CORS origins, JWT secret, database URL, and model checkpoint path are all read from environment variables (no wildcard CORS).

---

## Architecture

```text
                         ┌──────────────────────────────────────────┐
                         │        React 19 SPA (Vite, port 5173)     │
                         │  Tailwind CSS v4 · Axios · React Router   │
                         │  recharts (Top-3 Pie) · ThemeContext     │
                         │  Pages: Login, Register, Dashboard,      │
                         │         Assistant, History               │
                         └────────────────────┬─────────────────────┘
                                              │ HTTPS/HTTP + Bearer JWT
                                              │ VITE_API_URL
                                              ▼
                         ┌──────────────────────────────────────────┐
                         │      FastAPI API (backend/app/main.py)    │
                         │  CORSMiddleware (CORS_ORIGINS allowlist) │
                         │  /auth/* · /predict · /predictions ·      │
                         │  /advisory · /chat · /health             │
                         └───────┬──────────────┬─────────────┬───────┘
                                 │              │             │
                 ┌───────────────▼──┐  ┌────────▼────────┐  ┌─▼──────────────────┐
                 │  ML Predictor    │  │   RAG Engine    │  │ PDF Report Generator│
                 │ predictor.py     │  │ rag_engine.py   │  │ report_generator.py │
                 │ MobileNetV3-Lg   │  │ TF-IDF + cosine │  │ ReportLab (A4 PDF)  │
                 │ (PyTorch / timm) │  │ disease_kb.json │  │ + RAG summary       │
                 └──────────────────┘  └─────────────────┘  └─────────────────────┘
                                 │              │             │
                         ┌───────▼──────────────▼─────────────▼───────┐
                         │     SQLAlchemy ORM (db/models.py, Base)     │
                         │  users · prediction_records (owner FK)      │
                         └──────────────────────┬──────────────────────┘
                                                │
                              ┌─────────────────▼──────────────────┐
                              │  PostgreSQL 16 (Compose / prod)    │
                              │  or SQLite (local zero-config dev) │
                              └────────────────────────────────────┘
```

---

## Project Structure

```text
AI-Plant-Disease-Detection/
├── backend/
│   ├── app/
│   │   ├── main.py                     # FastAPI app, lifespan, CORS, all REST endpoints, upload validation
│   │   ├── auth.py                     # bcrypt hashing, JWT encode/decode, auth dependencies
│   │   ├── schemas.py                  # Pydantic request/response schemas
│   │   ├── core/
│   │   │   └── config.py               # Centralized env config (.env loading, CORS parsing, paths)
│   │   ├── db/
│   │   │   ├── database.py             # SQLAlchemy engine, session factory, get_db dependency
│   │   │   └── models.py               # User and PredictionRecord ORM models
│   │   ├── ml/
│   │   │   ├── model.py                # MobileNetV3-Large builder, backbone freezing utilities
│   │   │   ├── dataset.py              # Transforms & DataLoader builders (224×224, ImageNet norm)
│   │   │   ├── dataset_prep.py         # PlantVillage verification & deterministic 80/10/10 split
│   │   │   ├── train.py                # Training loop (AdamW, CosineAnnealingLR, checkpointing)
│   │   │   ├── evaluate.py             # Test-set accuracy / precision / recall / macro-F1
│   │   │   ├── predict.py              # Single-image CLI inference helper
│   │   │   └── predictor.py            # Cached inference class used by the API (Top-k)
│   │   ├── rag/
│   │   │   ├── disease_kb.json         # Curated KB (39 entries: 38 classes + general fallback)
│   │   │   └── rag_engine.py           # TF-IDF retrieval, advisory & chatbot logic
│   │   └── services/
│   │       └── report_generator.py     # ReportLab PDF report builder
│   ├── tests/
│   │   ├── test_api.py                 # Auth, history, advisory, chat endpoint tests
│   │   ├── test_uploads.py             # Upload MIME/size/corruption/empty tests, CORS, PDF access
│   │   └── test_config.py              # Env var parsing, DB URL & model path resolution
│   ├── .env.example                    # Backend environment template (no real secrets)
│   ├── Dockerfile                      # Python 3.13-slim, CPU torch wheels, non-root user
│   └── requirements.txt                # Pinned direct dependencies (verified against .venv)
├── frontend/
│   ├── src/
│   │   ├── api/client.js               # Axios instance (VITE_API_URL) + JWT interceptor
│   │   ├── components/                 # Navbar, ProtectedRoute, DiseaseChatbot
│   │   ├── context/                    # AuthContext, ThemeContext (dark mode)
│   │   ├── pages/                      # Login, Register, Dashboard, Assistant, History
│   │   ├── utils/predictions.js         # Label/confidence/timestamp formatting helpers
│   │   ├── App.jsx, main.jsx, index.css # Routing and Tailwind v4 theme tokens
│   ├── .env.example                    # VITE_API_URL=http://localhost:8000
│   ├── Dockerfile                      # Node 20 build stage + nginx serve stage
│   └── nginx.conf                      # SPA routing + client_max_body_size 12m
├── models_saved/
│   ├── class_labels.json               # Committed index -> class label mapping
│   ├── training_metrics.json           # Metrics from the local training run (read-only reference)
│   └── eval_metrics.json               # Test evaluation metrics from the local run
│   # mobilenetv3_plant_disease.pth     # Local checkpoint (gitignored, not committed)
├── data/
│   └── dataset_summary.json            # Split summary metadata (datasets themselves gitignored)
├── docker-compose.yml                  # Local Postgres + FastAPI + React/nginx stack
├── .dockerignore                       # Keeps .env, .venv, node_modules, datasets out of images
├── .env.example                        # Root env template (shared / Compose overrides)
└── README.md
```

> Note: `backend/app/api/`, `backend/app/models/`, `docker/`, and `notebooks/` are reserved placeholder directories from the initial scaffold. Active API routes live in `backend/app/main.py` and ML models in `backend/app/ml/` / `backend/app/db/models.py`.

---

## Model & Dataset Summary

### Dataset (PlantVillage)

- **54,305 images** across **38 classes** spanning **14 crops**: Apple, Blueberry, Cherry (including sour), Corn (maize), Grape, Orange, Peach, Bell Pepper, Potato, Raspberry, Soybean, Squash, Strawberry, and Tomato (healthy and diseased classes).
- Deterministic **80 / 10 / 10** train/validation/test split (`seed=42`) with per-file PIL verification to skip corrupted images (`data/dataset_summary.json`).
- Inference preprocessing: resize to `224×224`, convert to RGB tensor, normalize with ImageNet mean/std.

### Current Local Checkpoint Metrics (Baseline Smoke Run)

The checkpoint currently present in `models_saved/` comes from a short **CPU smoke run** with a **frozen backbone** and a capped batch budget (`max_batches=50`, i.e. 1,600 images per epoch and 1,600 test images evaluated), not a full multi-hour training run:

| Metric | Value |
| --- | --- |
| Architecture | `mobilenetv3_large_100` (38 classes) |
| Parameters (total / trainable in run) | 4,250,710 / 48,678 (classifier head only) |
| Training epochs / batch size / LR | 3 epochs (CosineAnnealingLR), batch size 32, initial LR `1e-3` |
| Best validation accuracy | **56.75%** (epoch 3, 1,600 validation samples) |
| Test accuracy (1,600 samples, CPU) | **57.38%** |
| Test macro precision / recall / F1 | 34.72% / 24.78% / **27.12%** |

These numbers are documented transparently from `models_saved/training_metrics.json` and `models_saved/eval_metrics.json`. Higher accuracy is expected with full-epoch training and `--unfreeze-backbone` fine-tuning (supported out of the box).

### Checkpoint Availability

`models_saved/*.pth` is **gitignored** so model weights are never committed to git. `models_saved/class_labels.json` is tracked.

- If `models_saved/mobilenetv3_plant_disease.pth` exists locally (or `MODEL_PATH` points to a valid checkpoint), `/predict` works immediately.
- If the checkpoint is missing at startup, the API **still starts** and serves auth, history, advisory, chat, and docs; `/health` reports `"model_loaded": false` and `/predict` returns `503` until a checkpoint is provided.

### Optional: Reproducing the ML Pipeline (Writes Local Artifacts)

These steps are **optional** — the web app runs without training anything. Run them only if you have the raw PlantVillage dataset and want to generate your own checkpoint (they write to `data/` and `models_saved/`):

```bash
# 1. Place raw PlantVillage class folders in data/raw/plantvillage/<ClassName>/
#    WARNING: dataset_prep.py MOVES (shutil.move) verified files into data/processed
#    using an 80/10/10 split (seed 42) and aborts if destination files already exist.
python backend/app/ml/dataset_prep.py

# 2. Train (default: frozen backbone, 5 epochs). Add --unfreeze-backbone for full fine-tuning,
#    or --max-batches 50 for a fast CPU smoke run.
python backend/app/ml/train.py --epochs 5 --batch-size 32 --lr 1e-3
# python backend/app/ml/train.py --epochs 15 --unfreeze-backbone --lr 1e-4

# 3. Evaluate on the test split and save models_saved/eval_metrics.json
python backend/app/ml/evaluate.py --checkpoint models_saved/mobilenetv3_plant_disease.pth

# 4. Single-image CLI inference
python backend/app/ml/predict.py --image path/to/leaf.jpg --top-k 3
```

---

## Configuration & Environment Variables

Copy the `.env.example` files to create local `.env` files — **never commit a real `.env` file** (already gitignored). Real OS environment variables always take precedence over `.env` values. The backend loads `.env` from the repo root and from `backend/`.

### Backend (`backend/.env` or root `.env`)

| Variable | Default | Description |
| --- | --- | --- |
| `DATABASE_URL` | `sqlite:///./plant_disease.db` | SQLAlchemy database URL. `postgres://` / `postgresql://` URLs are auto-normalized to `postgresql+psycopg2://`. SQLite path is relative to the process working directory. |
| `JWT_SECRET_KEY` | Dev-only fallback (`dev-only-secret-key-change-me-in-production`) | HMAC secret used to sign JWTs. **Set a long random value outside local dev.** Falls back to legacy `SECRET_KEY` if unset. A warning is logged if the dev default is used with `APP_ENV=production`. |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `30` | JWT lifetime in minutes. |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Comma-separated (or JSON array string) allowed frontend origins. Never defaults to `"*"`. |
| `MODEL_PATH` | `models_saved/mobilenetv3_plant_disease.pth` | Path to the `.pth` checkpoint. Relative paths resolve against CWD if present, else repo root. |
| `MAX_UPLOAD_SIZE_MB` | `10` | Maximum upload size in MB for `POST /predict`. |
| `APP_ENV` | `development` | Environment name (`production` triggers the default-secret warning). |
| `LOG_LEVEL` | `INFO` | Python logging level for the API. |

### Frontend (`frontend/.env`)

| Variable | Default in code | Description |
| --- | --- | --- |
| `VITE_API_URL` | `http://127.0.0.1:8000` | FastAPI base URL embedded into the Vite bundle at build time. `frontend/.env.example` sets `http://localhost:8000`. Legacy `VITE_API_BASE_URL` is also read as a fallback. |

Generate a strong local JWT secret with:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

---

## Local Setup

### Prerequisites

- **Python 3.12+** (3.13 is used and verified in this repo)
- **Node.js 20+** and npm (Node 20 is used in `frontend/Dockerfile`)
- **Docker Desktop / Docker Engine with Compose v2** — only for the Docker Compose path
- A model checkpoint at `models_saved/mobilenetv3_plant_disease.pth` (or `MODEL_PATH`) if you want `/predict` to run inference

### 1. Backend (FastAPI, SQLite by default)

Run commands from the **repository root** so `backend.app...` imports and the default relative SQLite path resolve predictably.

**macOS / Linux:**

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r backend/requirements.txt

cp backend/.env.example backend/.env
# Edit backend/.env to set a random JWT_SECRET_KEY (defaults work locally out of the box).

python -m uvicorn backend.app.main:app --reload --host 0.0.0.0 --port 8000
```

**Windows PowerShell:**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r backend/requirements.txt

Copy-Item backend\.env.example backend\.env
# Edit backend\.env to set a random JWT_SECRET_KEY (defaults work locally out of the box).

python -m uvicorn backend.app.main:app --reload --host 0.0.0.0 --port 8000
```

Once running:

- API base: `http://localhost:8000`
- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`
- Health check: `http://localhost:8000/health`

> **Tip — smaller/faster CPU PyTorch install:** On Linux/Windows CPU-only machines you can install CPU wheels first to avoid CUDA packages:
> `python -m pip install torch==2.15.0 torchvision==0.29.2 --index-url https://download.pytorch.org/whl/cpu` before installing `backend/requirements.txt`.
>
> **Tip — use PostgreSQL locally without containers for the API:** Start only Postgres via `docker compose up -d db` and set `DATABASE_URL=postgresql://plantguard:plantguard@localhost:5432/plant_disease_db` in `backend/.env`.

### 2. Frontend (React + Vite)

In a second terminal, from `frontend/`:

```bash
cd frontend
npm install            # or: npm ci
cp .env.example .env   # Windows PowerShell: Copy-Item .env.example .env
npm run dev
```

- Open `http://localhost:5173`.
- `frontend/.env.example` sets `VITE_API_URL=http://localhost:8000`. Restart `npm run dev` after changing `.env`.
- Register a new account from the UI (`/register`), log in, and upload a JPEG/PNG/WebP leaf photo from `/dashboard`.

Frontend scripts (from `frontend/`):

```bash
npm run dev       # Start Vite dev server (port 5173)
npm run build     # Production build into frontend/dist/
npm run preview   # Preview the production build locally
npm run lint      # Run Oxlint
```

### 3. Run Tests (Pytest)

From the **repository root** with the virtual environment activated:

```bash
python -m pytest backend/tests -v
```

Or directly with the repo's Windows venv interpreter without activating it:

```powershell
.\.venv\Scripts\python.exe -m pytest backend/tests -v
```

The suite (**31 tests**) uses in-memory SQLite and lightweight stand-in predictor/RAG services (no GPU or model weights needed), covering:

- Registration, login, JWT `/auth/me`, protected history access
- Upload validation: accepted JPEG/PNG/WebP, disallowed MIME types, spoofed MIME types (e.g. GIF labeled PNG), corrupt/truncated images, empty files, oversize files, and bounded filename sanitization
- Prediction persistence, per-user history/report isolation (`404` for non-owners), PDF content type/signature, and CORS origin enforcement
- Environment config parsing (`DATABASE_URL` normalization, `JWT_SECRET_KEY` with legacy `SECRET_KEY` fallback, `CORS_ORIGINS`, `MODEL_PATH`)

### 4. Local Docker Compose (Postgres + Backend + Frontend)

No cloud steps are needed — the entire stack runs on your machine.

```bash
# Optional: create a root .env from .env.example to customize secrets/passwords.
cp .env.example .env

# Build and start all three services (Postgres 16, FastAPI, React/nginx).
docker compose up --build -d

# Check status and health.
docker compose ps
docker compose logs -f backend
```

Compose services and ports:

| Service | Container | URL / Port | Notes |
| --- | --- | --- | --- |
| `frontend` | `plantguard-frontend` | `http://localhost:5173` | Multi-stage Vite build served by nginx; `VITE_API_URL` passed as build arg (default `http://localhost:8000`); nginx allows up to 12 MB bodies so FastAPI handles 10 MB validation |
| `backend` | `plantguard-backend` | `http://localhost:8000` | Uvicorn on CPU; `./models_saved` mounted **read-only**; waits for Postgres healthcheck; container healthcheck on `/health` |
| `db` | `plantguard-db` | `localhost:5432` | PostgreSQL 16 (`POSTGRES_DB`/`POSTGRES_USER`/`POSTGRES_PASSWORD` overridable in root `.env`); data persisted in `postgres_data` volume |

Stop and clean up:

```bash
docker compose down          # stop and remove containers (keeps DB volume)
docker compose down -v       # also remove the postgres_data volume
```

> Compose defaults `JWT_SECRET_KEY` to a local development string if unset. Override `JWT_SECRET_KEY` in your local (gitignored) root `.env` for any shared environment. Because `VITE_API_URL` is compiled into the frontend bundle, rebuild the frontend container (`docker compose up --build -d frontend`) after changing it.

---

## API Endpoints

Authentication uses `Authorization: Bearer <access_token>`. Interactive OpenAPI docs are available at `/docs` and `/redoc`.

| Method | Endpoint | Auth | Request | Success Response | Notable Error Codes |
| --- | --- | --- | --- | --- | --- |
| `GET` | `/health` | None | — | `200` `{status, model_loaded, rag_loaded}` | — |
| `POST` | `/auth/register` | None | JSON `{email, full_name, password}` | `200` `{id, email, full_name, created_at}` | `400` email already registered; `422` invalid payload |
| `POST` | `/auth/login` | None | JSON `{email, password}` **or** form `username` (or `email`) + `password` | `200` `{access_token, token_type: "bearer"}` | `401` wrong credentials; `422` invalid payload |
| `GET` | `/auth/me` | Bearer JWT | — | `200` `{id, email, full_name, created_at}` | `401` missing/invalid/expired token |
| `POST` | `/predict` | Optional Bearer JWT | `multipart/form-data` field `file` (JPEG, PNG, or WebP; ≤ 10 MB default) | `200` `{top_k, predictions: [{rank, class_index, class_name, confidence}], record_id, record}` | `400` bad MIME, non-image/spoofed/corrupt/empty/oversize file; `503` model not loaded |
| `GET` | `/predictions` | Bearer JWT | — | `200` list of caller's records (`id`, `image_filename`, `predicted_class`, `confidence`, `top_k`, `created_at`, …) | `401` unauthenticated |
| `GET` | `/predictions/{prediction_id}/report` | Bearer JWT (owner only) | — | `200` `application/pdf` (`Content-Disposition: attachment; filename="plantguard_report_<id>.pdf"`) | `401` unauthenticated; `404` not found or not owned by caller |
| `POST` | `/advisory` | None | JSON `{disease_class, question?, top_k? (≥1, default 2)}` | `200` `{disease_class, answer, sources, retrieval_scores}` | `400` invalid input; `422` schema error; `503` RAG unavailable |
| `POST` | `/chat` | None | JSON `{message (1–4000 chars), disease_class?, history?: [{role, content}]}` | `200` `{reply, disease_class, sources, suggested_questions}` | `400` empty message; `422` schema error; `503` RAG unavailable |

### Quick CLI Smoke Test (`curl`)

```bash
# 1. Register and log in
curl -X POST http://localhost:8000/auth/register \
  -H "Content-Type: application/json" \
  -d '{"email":"demo@example.com","full_name":"Demo Grower","password":"change-me-123"}'

TOKEN=$(curl -s -X POST http://localhost:8000/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"demo@example.com","password":"change-me-123"}' | python -c "import sys,json;print(json.load(sys.stdin)['access_token'])")

# 2. Upload a leaf photo
curl -X POST http://localhost:8000/predict \
  -H "Authorization: Bearer $TOKEN" \
  -F "file=@path/to/leaf.jpg;type=image/jpeg"

# 3. Ask the RAG assistant
curl -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -d '{"message":"What organic treatments help early blight?","disease_class":"Tomato___Early_blight"}'
```

---

## Security & Engineering Notes

- **Secrets & config**: No real secrets are committed. `.env` and `.env.*` (except `.env.example`) are gitignored. JWT secret, DB URL, CORS origins, and model path come from environment variables.
- **Upload hardening**: MIME type checked against a strict 3-type allowlist, size checked both via multipart metadata and during bounded 1 MiB chunked reads, actual decoded format verified with Pillow (blocking MIME spoofing), decompression bombs rejected, and path components stripped from stored filenames.
- **Authentication & isolation**: bcrypt password hashing (with 72-byte boundary handling), expiring HS256 JWTs, per-user filtering on `/predictions` and PDF reports, and clean `401`/`404` responses instead of leaking other users' records.
- **Safe model loading**: Checkpoints are unpickled with `torch.load(..., weights_only=True)` and loaded once at startup rather than per request.
- **Containers**: Backend container runs as a non-root user (`appuser`), uses CPU-only PyTorch wheels, and mounts model weights read-only. Root `.dockerignore` excludes `.env`, `.venv`, `node_modules`, local databases, and datasets from the Docker build context.
- **Resilient startup**: Missing model weights degrade gracefully (`/predict` returns `503`, `/health` exposes `model_loaded: false`) rather than crashing auth, advisory, or chat endpoints. Unhandled exceptions return a generic JSON `500` without leaking stack traces to clients.

## Known Limitations & Scope

- **Inference accuracy**: The locally generated checkpoint is a 3-epoch frozen-backbone CPU smoke run (see metrics above), so predictions should be treated as a baseline demonstration, not a field-ready agronomic diagnosis. The app surfaces confidence scores and safety disclaimers accordingly.
- **Database schema**: Tables are created automatically at startup via `Base.metadata.create_all`. Schema migrations (e.g., Alembic) are a natural next step for evolving a production database.
- **Local-only scope**: This repository is configured for local development and local Docker Compose deployment; no cloud infrastructure or hosted LLM dependency is required.
