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

## 3. Docker image

The [Dockerfile](Dockerfile) installs FFmpeg and CPU PyTorch, caches the local embedding model, and builds the ChromaDB index from the tracked Act PDFs. A container starts with the baked index and binds one Uvicorn worker to `PORT`, with a default of 8000 for local Docker runs. Rebuild the image when the Acts change.

---

## 4. Cloud Hosting Options

### Option A — Render Free with the existing Neon database

1. Push the backend repository, including [render.yaml](render.yaml), the Dockerfile, and the Act PDFs, to GitHub.
2. In the Render Dashboard, choose **New → Blueprint** and select the backend repo and branch. Render reads `render.yaml` from the repo root and provisions one Free Docker web service in Singapore.
3. Supply the secret values in Render. Use the existing pooled Neon URL for `DATABASE_URL` so user accounts, chats, and quiz attempts stay in the same database. Supply the current `GOOGLE_API_KEY` and `JWT_SECRET_KEY` from the backend's private configuration.
4. After the service goes live, open its HTTPS URL with `/health` appended and check for HTTP 200. Set `VAKALAT_API_BASE_URL` in the Next.js frontend's environment to the resulting backend URL, without an `/api/v1` suffix, and restart or redeploy the frontend.

The Blueprint uses the image's baked index and caps model processing at one concurrent AI request. Render Free can sleep when idle, and its 512 MB memory limit can still affect local embeddings and the Whisper fallback. Check the Render logs and memory metrics during the first Tutor and audio requests. [Render Free limits](https://render.com/docs/free)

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

### Request limits and model capacity

Use one API worker and one replica for the in-process counters below. Each additional worker or replica has its own budget, and restarting a worker clears its counters. Before scaling horizontally, enforce a shared budget at an API gateway or implement atomic shared counters and concurrency leases. For public deployments, put connection and request limits at the ingress as well. Keep the origin reachable only through that ingress. Configure Uvicorn to accept forwarded client addresses exclusively from the trusted proxy IPs. Verify that two external clients arrive with distinct client IPs.

| Scope | Default rolling 60-second allowance |
| --- | --- |
| Versioned API requests | 60 per IP, 600 per worker |
| Registration and login combined | 5 per IP, 60 per worker |
| All AI routes combined, including synthesis | 6 per IP and 20 per worker |
| Authenticated tutor AI routes | Also 6 per verified account across IPs |
| File grading, voice analysis and transcription combined | 3 per IP, also 3 per account on tutor file routes |

Each worker admits up to four simultaneous AI requests, including at most two uploads. Each IP and each verified tutor account can occupy at most two AI slots. Excess requests receive HTTP 429 with a Retry-After header in seconds. The API checks declared and streamed POST body sizes before parsing, with a 128 KiB limit for ordinary requests, a 26 MiB multipart envelope for uploads, and 30 seconds to receive a body. Grading accepts one still image per answer of at most 20 megapixels and checks the image format. The existing 25 MiB audio file limit also applies to uploaded answers.

Tune the environment variables in `.env.example` to the model quota and available hardware. Limits count incoming operations. Multi-step research, translation, grading several answers, and provider retries can use multiple model calls per operation. Compare provider request and token usage with your project quotas before raising admission limits. [Gemini rate limits](https://ai.google.dev/gemini-api/docs/rate-limits)

### Restarting the project-local Windows database

The migrated development copy uses PostgreSQL on `127.0.0.1:55432`. The cluster is under `data/postgresql/main`. The app role's connection string is in the private `.env`, and the local administrator's pgpass file is under `data/postgresql/`. Keep this directory and its credentials private. This instance runs as a local process. After a reboot, run the following from the project root before starting FastAPI.

```powershell
.\venv\Lib\site-packages\pgserver\pginstall\bin\pg_ctl.exe -D data/postgresql/main -l data/postgresql/server.log -w start
```

Use `status` to check the cluster and `stop -m fast` after shutting down the API for maintenance. If you recreate the Windows virtual environment, install `pgserver==0.1.4` there to restore the matching utilities. Hosted deployments use their own PostgreSQL service and `DATABASE_URL`.

## 5. Connecting the Flutter App Independently

1. Open `ApiClient` in your Flutter codebase and update `baseUrl` to your live HTTPS URL:
   ```dart
   static const String baseUrl = 'https://api.vakalat.ai';
   ```
2. **Android/iOS HTTPS:** Because the live server uses HTTPS (Certbot / Railway / Render), Flutter mobile builds (APK/AAB/IPA) work out-of-the-box without needing `usesCleartextTraffic="true"`.
3. **Verify Production Readiness:**
   - `GET https://api.vakalat.ai/health` → `{"status": "healthy", ...}`
   - `GET https://api.vakalat.ai/docs` → Swagger UI loads
   - `POST https://api.vakalat.ai/api/v1/tutor/explain` (without a token) → `401 Unauthorized`
   - `POST https://api.vakalat.ai/api/v1/offense/identify` → `200 OK` with sections, bail status & `citation_details`.
