# Python 3.13 matches the pinned dependency wheels (numpy/scipy/scikit-learn require >=3.12).
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# libgomp1 provides the OpenMP runtime used by PyTorch and scikit-learn.
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt /app/backend/requirements.txt

# Install CPU-only PyTorch wheels first so images don't pull multi-GB CUDA/nvidia packages.
RUN python -m pip install --upgrade pip \
    && python -m pip install --no-cache-dir \
        torch==2.15.0 torchvision==0.29.2 \
        --index-url https://download.pytorch.org/whl/cpu \
    && python -m pip install --no-cache-dir -r /app/backend/requirements.txt

# Copy backend application code and model metadata/checkpoint.
COPY backend /app/backend
COPY models_saved /app/models_saved

# Run as an unprivileged user for better container security.
RUN useradd --create-home --uid 10001 appuser && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000

CMD ["uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8000"]
