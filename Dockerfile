# syntax=docker/dockerfile:1
FROM python:3.10-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    HF_HOME=/opt/huggingface \
    EMBEDDING_PROVIDER=local \
    ANONYMIZED_TELEMETRY=False

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt ./

# The pinned Whisper release uses pkg_resources during its source build.
RUN python -m pip install --no-cache-dir "pip>=25.3" \
    && python -m pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch \
    && printf '%s\n' 'setuptools<81' > /tmp/build-constraints.txt \
    && python -m pip install --no-cache-dir --build-constraint /tmp/build-constraints.txt -r requirements.txt \
    && python -m pip check

COPY backend/ ./backend/
COPY data/Acts/ ./data/Acts/

RUN python -m backend.scripts.ingest_pdfs --no-save-chunks \
    && python -c "from chromadb import PersistentClient; count = PersistentClient('data/chroma_db').get_collection('indian_laws').count(); assert count > 0, 'The legal index is empty'"

ENV HF_HUB_OFFLINE=1 \
    OMP_NUM_THREADS=1 \
    MKL_NUM_THREADS=1 \
    OPENBLAS_NUM_THREADS=1

EXPOSE 8000

CMD ["sh", "-ec", ": \"${DATABASE_URL:?Set DATABASE_URL to the Neon connection string}\"; : \"${GOOGLE_API_KEY:?Set GOOGLE_API_KEY}\"; : \"${JWT_SECRET_KEY:?Set JWT_SECRET_KEY}\"; exec python -m uvicorn backend.app.main:app --host 0.0.0.0 --port \"${PORT:-8000}\" --workers 1 --no-access-log"]
