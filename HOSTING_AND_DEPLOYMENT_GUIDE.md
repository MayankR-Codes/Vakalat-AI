# 🚀 Vakalat AI — Hosting & Production Deployment Guide

> **Goal:** Host the Vakalat AI FastAPI backend, ChromaDB vector database, Whisper/Edge-TTS audio engine, and database on a cloud server with HTTPS so the **Flutter mobile app works independently** from any device.

---

## 1. Server Requirements

Because Vakalat AI runs local embeddings (`all-MiniLM-L6-v2` via PyTorch), ChromaDB (`12,239` legal chunks), and optional Whisper fallback alongside FastAPI & Gemini:

| Resource | Minimum | Recommended (Production) |
|----------|---------|--------------------------|
| **RAM** | 2 GB | **4 GB** |
| **CPU** | 1 vCPU | **2 vCPU** |
| **Disk Storage** | 5 GB | **10+ GB** (persistent disk for `data/chroma_db` & `venv`/Docker) |
| **System Packages** | `ffmpeg`, `python3.10` | `ffmpeg`, `python3.10`, `nginx` (for SSL) |

> **Important:** Make sure `data/chroma_db/` (or `data/Acts/` + running `ingest_pdfs.py` once during setup) is present on the server disk so ChromaDB has all 26 Indian Acts indexed.

---

## 2. Production Environment Variables (`.env`)

Before deploying, configure a production `.env` file on your server:

```env
# Required — Google Gemini API Key
GOOGLE_API_KEY=your_production_gemini_api_key
GEMINI_MODEL=gemini-3.5-flash-lite

# Embeddings & Vector DB
EMBEDDING_PROVIDER=local
LOCAL_EMBEDDING_MODEL=all-MiniLM-L6-v2
CHROMA_PERSIST_DIR=data/chroma_db
CHROMA_COLLECTION_NAME=indian_laws
AUTO_INGEST_ON_EMPTY=true

# Production Database (PostgreSQL recommended; SQLite works for single-instance)
DATABASE_URL=postgresql://user:password@host:5432/vakalat_db

# Security — Generate a strong 32+ char secret!
JWT_SECRET_KEY=replace_with_openssl_rand_hex_32_secret
ACCESS_TOKEN_EXPIRE_MINUTES=1440

# Set to false in production to enforce JWT login & subscription paywall
FREE_TESTING_MODE=false
```

Generate a secure `JWT_SECRET_KEY`:
```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

---

## 2B. Converting Local SQLite (`data/vakalat.db`) to PostgreSQL

If you already have users or quiz history in local SQLite (`data/vakalat.db`) and want to migrate them to PostgreSQL:

1. Ensure dependencies are installed (`psycopg2-binary>=2.9.9` and `sqlalchemy>=2.0.0` in `requirements.txt`).
2. Set your PostgreSQL `DATABASE_URL` in `.env` (or pass `--target`).
3. Preview or run the migration script ([`backend/scripts/migrate_sqlite_to_postgres.py`](backend/scripts/migrate_sqlite_to_postgres.py)):
   ```bash
   # Preview row counts
   python backend/scripts/migrate_sqlite_to_postgres.py --dry-run

   # Migrate tables, rows & PostgreSQL ID sequences
   python backend/scripts/migrate_sqlite_to_postgres.py \
     --source sqlite:///data/vakalat.db \
     --target "postgresql://user:password@host:5432/vakalat_db"
   ```
   *(Pass `--reset` if you want to truncate existing PostgreSQL rows before copying.)*

---

## 3. Production `Dockerfile`

Create a `Dockerfile` in the project root (`Vakalat gemini/Dockerfile`):

```dockerfile
FROM python:3.10-slim

# Install ffmpeg (required for mobile .m4a/.aac audio decoding) and build tools
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy backend code and legal Acts
COPY backend/ ./backend/
COPY data/ ./data/

# Pre-build ChromaDB from data/Acts/*.pdf during image build (safe if already ignored in Git)
RUN python backend/scripts/ingest_pdfs.py --no-save-chunks

WORKDIR /app/backend

EXPOSE 8000

# Run FastAPI with Uvicorn
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
```

> **Why `--workers 1`?** Each worker loads `all-MiniLM-L6-v2` (~400 MB RAM) and ChromaDB into memory. On a 2–4 GB server, 1 async worker handles high concurrency via FastAPI's `async` event loop without running out of RAM.

---

## 4. Cloud Hosting Options

### Option A — Deploy on Railway or Render (Fastest, Zero Server Maintenance)

1. **Push your repository** (code + `Dockerfile` + `requirements.txt` + `data/Acts/`) to GitHub.
   - Note: `data/chroma_db/` (~107 MB) and `*.db` files are intentionally ignored in `.gitignore`. Since all 26 Act PDFs in `data/Acts/` are tracked in Git, `Dockerfile` pre-indexes ChromaDB during image build (`ingest_pdfs.py --no-save-chunks`), and if you mount an empty Persistent Volume at `/app/data`, FastAPI automatically detects `doc_count == 0` (`AUTO_INGEST_ON_EMPTY=true`) and indexes all 26 Acts on first boot while `init_db()` creates database tables automatically.
2. **Add a Managed PostgreSQL database** (1-click in Railway/Render) and copy its `DATABASE_URL` into environment variables.
3. **Set all environment variables** from Section 2 in the Railway/Render dashboard (`GOOGLE_API_KEY`, `JWT_SECRET_KEY`, `FREE_TESTING_MODE=false`, etc.).
4. **Select a plan with at least 2 GB – 4 GB RAM** (512 MB free tiers will OOM when loading PyTorch + SentenceTransformer).
5. Railway/Render automatically gives you an **HTTPS URL** like `https://vakalat-ai-backend.up.railway.app`.

---

### Option B — Deploy on a Linux VPS (AWS EC2 / DigitalOcean / Hetzner) with Docker + HTTPS

1. **Provision an Ubuntu 22.04+ VPS** (4 GB RAM, 2 vCPU) and point your domain (e.g. `api.vakalat.ai`) to the VPS IP via an `A` DNS record.
2. **Install Docker & Nginx:**
   ```bash
   sudo apt update && sudo apt install -y docker.io docker-compose nginx certbot python3-certbot-nginx
   ```
3. **Copy project files & `data/chroma_db/`** to `/opt/vakalat-ai`, create `.env`, and run:
   ```bash
   docker build -t vakalat-backend .
   docker run -d --name vakalat-api \
     --restart unless-stopped \
     -p 127.0.0.1:8000:8000 \
     --env-file .env \
     -v /opt/vakalat-ai/data:/app/data \
     vakalat-backend
   ```
4. **Configure Nginx Reverse Proxy (`/etc/nginx/sites-available/vakalat`):**
   ```nginx
   server {
       server_name api.vakalat.ai;
       client_max_body_size 30M; # Allow audio (.m4a) & answer image uploads

       location / {
           proxy_pass http://127.0.0.1:8000;
           proxy_set_header Host $host;
           proxy_set_header X-Real-IP $remote_addr;
           proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
           proxy_set_header X-Forwarded-Proto $scheme;
           proxy_read_timeout 120s;
       }
   }
   ```
5. **Enable Free SSL (HTTPS) with Certbot:**
   ```bash
   sudo ln -s /etc/nginx/sites-available/vakalat /etc/nginx/sites-enabled/
   sudo nginx -t && sudo systemctl reload nginx
   sudo certbot --nginx -d api.vakalat.ai
   ```

---

## 5. Connecting the Flutter App Independently

1. Open `ApiClient` in your Flutter codebase and update `baseUrl` to your live HTTPS URL:
   ```dart
   static const String baseUrl = 'https://api.vakalat.ai';
   ```
2. **Android/iOS HTTPS:** Because the live server uses HTTPS (Certbot / Railway / Render), Flutter mobile builds (APK/AAB/IPA) work out-of-the-box without needing `usesCleartextTraffic="true"`.
3. **Verify Production Readiness:**
   - `GET https://api.vakalat.ai/health` → `{"status": "healthy", ...}`
   - `GET https://api.vakalat.ai/docs` → Swagger UI loads
   - `POST https://api.vakalat.ai/api/v1/tutor/explain` (without token when `FREE_TESTING_MODE=false`) → `401 Unauthorized`
   - `POST https://api.vakalat.ai/api/v1/offense/identify` → `200 OK` with sections, bail status & `citation_details`.
