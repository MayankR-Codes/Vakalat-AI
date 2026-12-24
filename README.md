<div align="center">

# ⚖️ Vakalat — AI Legal Assistant & Law Tutor for Indian Law

**Dual-Engine Legal Intelligence Platform · Grounded in 26 Official Indian Statutes & 12,239+ Bare-Act Vector Chunks**

[![FastAPI](https://img.shields.io/badge/FastAPI-0.115.0-009688?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Python](https://img.shields.io/badge/Python-3.10+-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![Gemini](https://img.shields.io/badge/Google_Gemini-3.5_Flash_Lite-4285F4?style=for-the-badge&logo=google&logoColor=white)](https://ai.google.dev/)
[![ChromaDB](https://img.shields.io/badge/ChromaDB-12,239_Chunks-FF6F00?style=for-the-badge)](https://www.trychroma.com/)

*Built for everyday citizens navigating legal emergencies, and for LLB / Judiciary (PCS-J, CLAT PG) aspirants mastering Indian statutes.*

[Architecture](#-system-architecture) · [How It Works](#-how-it-works-under-the-hood) · [Features](#-core-features) · [Corpus](#-indexed-legal-corpus-26-indian-acts) · [API Reference](#-api-endpoints-reference) · [Future Roadmap](#-future-aspects--roadmap)

</div>

---

## Website integration

The Vakalat Next.js website uses this FastAPI backend for account registration and login, Offense Identifier, Law Tutor, audio, quizzes, IRAC grading, and private histories. The frontend's server-side API proxy forwards requests to the Render service. The backend connects to PostgreSQL on Neon for accounts, histories, and quizzes. [Website source](https://github.com/MayankR-Codes/Vakaalat-AI-Frontend) · [Live API](https://vakalat-backend.onrender.com) · [API docs](https://vakalat-backend.onrender.com/docs)

Set `VAKALAT_API_BASE_URL=https://vakalat-backend.onrender.com`, `WEB_ORIGIN` to the website's exact origin, and `WEB_SESSION_KEY` on the frontend host. For a local backend, set the base URL to `http://127.0.0.1:8000`. Store `DATABASE_URL`, `GOOGLE_API_KEY`, and `JWT_SECRET_KEY` in the backend environment.

## 🎯 Vision & Problem Statement

Legal literacy in India faces three critical barriers:
1. **The Criminal Code Transition Gap**: With the replacement of **IPC, CrPC, and IEA** by **BNS, BNSS, and BNSA (Bharatiya Sakshya Adhiniyam)**, citizens, lawyers, and police officers struggle to map legacy section numbers (e.g., `IPC 420`, `IPC 302`) to their new equivalents (`BNS 318`, `BNS 103`).
2. **Language & Accessibility Barriers**: Everyday legal incidents are rarely described in formal English legal jargon—people speak naturally in **Hindi** or mixed **Hinglish** (*"Mere bhai ke saath UPI pe fraud hua hai"*).
3. **AI Hallucination Risk in Law**: Standard LLMs invent non-existent section numbers and fake punishments. High-stakes legal tools must cite **exact, verifiable bare-act pages** and refuse out-of-domain queries instead of guessing.

Vakalat combines retrieval-augmented generation over 26 bare-act PDFs, an old-to-new law mapper, voice input in English, Hindi, and Hinglish, source excerpts, and an IRAC coach for law students.

---

## 🏗️ System Architecture

Vakalat uses a FastAPI backend with a Next.js website, ChromaDB for statute retrieval, and PostgreSQL for application data.

```mermaid
flowchart TD
    Client["Next.js website and API proxy"] -->|"HTTPS / JSON / Multipart"| Gateway["FastAPI on Render"]

    Gateway --> Auth["🔐 JWT Authentication (HS256 / bcrypt)"]
    Auth --> DB[("Neon Postgres (accounts, quizzes, chat histories)")]

    Gateway --> Engine1["🛡️ Model 1: Public Offense Identifier"]
    Gateway --> Engine2["🎓 Model 2: Free Law Tutor & Exam Coach"]
    Gateway --> Audio["Audio pipeline (Gemini STT, Whisper fallback, Edge-TTS)"]

    Engine1 --> LangCheck{"Query in Hindi / Hinglish?"}
    Engine2 --> LangCheck
    LangCheck -->|"Yes"| Translate["🌐 Gemini Query Translator (to Formal English Legal Terms)"]
    LangCheck -->|"No (en)"| Retriever["Bare-act vector retrieval"]
    Translate --> Retriever

    Engine2 --> ExactMatch["🎯 Exact Section & Act Filter (ChromaDB where_document)"]
    ExactMatch --> Retriever
    Retriever --> Chroma[("📚 ChromaDB Vector Store (12,239 Chunks · all-MiniLM-L6-v2)")]

    Chroma -->|"Top-K Chunks + Page Metadata"| Guard["🚧 Strict Domain Guardrail Check"]
    Guard -->|"Out-of-Domain"| Refusal["⛔ Structured Non-Legal Refusal"]
    Guard -->|"Grounded Context"| LLM["🧠 Gemini 3.5 Flash Lite Reasoning Engine"]

    LLM --> Mapper["🔄 Bidirectional Law Mapper (IPC/CrPC/IEA ↔ BNS/BNSS/BNSA)"]
    LLM --> Citations["Statutory citations with retrieved excerpts"]
    Engine2 --> Vision["Gemini Vision OCR for handwritten answer images"]

    Mapper --> Response["Structured JSON with optional audio"]
    Citations --> Response
    Vision --> LLM
    Audio --> Response
```

---

## ⚙️ How It Works Under the Hood

### 1. Dual-Stage Cross-Lingual RAG (`en`, `hi`, `hinglish`)
Because the vector embeddings (`all-MiniLM-L6-v2`) operate in English vector space over English bare-act PDFs, raw Hindi or Hinglish queries would lose semantic similarity against statutory text.
- **Step 1 (Query Normalization)**: If the user selects `hi` or `hinglish` (or speaks mixed Hinglish like *"kisi ne mere dost ka phone chheen liya"*), Gemini translates the intent into crisp English legal concepts (e.g., *"robbery, theft, snatching of mobile phone under BNS"*).
- **Step 2 (Vector + Metadata Retrieval)**: ChromaDB retrieves the most relevant chunks alongside exact source file names and PDF page numbers.
- **Step 3 (Localized Generation & Voice)**: Gemini generates the structured legal response in the user's requested language (`en`, `hi`, or natural `hinglish`), and **Edge-TTS** synthesizes natural Indian-accented audio (`en-IN-NeerjaNeural`, `hi-IN-SwaraNeural`, or `en-IN-NeerjaExpressiveNeural`).

### 2. Exact section matching
In standard semantic search, searching `"Section 304 BNS"` can accidentally rank chunks that mention `"304"` tangentially alongside unrelated sections.
- Vakalat parses explicit **Section/Article numbers** and **Act names** from the user's Law Tutor query and prioritizes matching bare-act passages before semantic retrieval adds supporting context.

### 3. Bidirectional Old Law ↔ New Law Mapper
Maintains an indexed statutory crosswalk dictionary in `backend/app/services/law_mapper.py` covering major provisions across:
- **IPC (1860) ↔ BNS (2023)** (e.g., `IPC 420 ↔ BNS 318` Cheating, `IPC 302 ↔ BNS 103` Murder, `IPC 376 ↔ BNS 64` Rape, `IPC 498A ↔ BNS 85` Cruelty)
- **CrPC (1973) ↔ BNSS (2023)** (e.g., `CrPC 154 ↔ BNSS 173` FIR, `CrPC 438 ↔ BNSS 482` Anticipatory Bail)
- **IEA (1872) ↔ BNSA (2023)** (e.g., `IEA 65B ↔ BNSA 63` Electronic Evidence Admissibility)

Automatically enriches both **Offense Identifier** and **Law Tutor** outputs with side-by-side legacy and new statutory badges, plus exposes a dedicated instant lookup endpoint (`/api/v1/offense/law-map`).

### 4. Statute citations

Tutor and Offense responses can include readable citations and a structured `citation_details` array. Each entry contains the Act name, PDF page, and retrieved excerpt so users can inspect the source behind an answer.

### 5. Strict Domain Guardrails
Vakalat is strictly scoped to **Indian Law**. If a user asks an off-topic technical, coding, cooking, or general trivia question (e.g., *"what is RAG and prompt engineering"*), the pipeline refuses cleanly with a structured out-of-scope response rather than hallucinating an unrelated Act or forced legal analogy.

### 6. Judicial IRAC Answer Coach & Handwritten OCR Grading
Built to grade law school and judiciary exam answers like a strict High Court / PCS-J examiner:
- Grades answers out of **10.0 marks** across the four IRAC pillars:
  - **I — Issue Identification** (`2.0` marks)
  - **R — Rule / Statutory & Case Law Authority** (`3.0` marks)
  - **A — Application to Facts** (`3.5` marks)
  - **C — Conclusion & Legal Relief** (`1.5` marks)
- Penalizes missing section numbers, vague assertions, and skipped counter-arguments, returning concrete **missing elements**, **examiner remarks**, and a **model distinction-grade IRAC rewrite**.
- Accepts handwritten answer images (JPEG, PNG, or WebP) and supported audio recordings at `/irac-coach-file` and `/quiz/grade-file`. Images use Gemini Vision OCR and audio uses speech transcription.

---

## ✨ Core Features

| Module | Access | Key Capabilities |
| :--- | :--- | :--- |
| **🛡️ Offense Identifier** | Public | Text or voice incident analysis, suggested offense classification, old-to-new law mapping, statute excerpts, and support for English, Hindi, and Hinglish. |
| **🎓 Law Tutor & Tag Search** | Free account | Deep-dive statutory tutoring supporting 6 instant study modes: `\full`, `\summary`, `\points`, `\quotes` (verbatim Act quotes), `\example` (practical illustration), and `\punishment`. |
| **📝 AI 50-Mark Quiz Engine** | Free account | Dynamic 5-question subjective scenario tests (10 marks each = 50 total), strict AI grading, handwritten answer sheet OCR grading, and persisted attempt history in SQL. |
| **🏛️ IRAC Answer Coach** | Free account | Pillar-by-pillar IRAC grading with feedback and model answers from text, images, or audio. |
| **🎙️ Voice & Audio Suite** | Public / Integrated | Gemini speech transcription with local Whisper fallback, plus Indian neural voices through Edge-TTS. |
| **🔐 Free accounts** | Public / Protected | JWT (`HS256`) registration/login, bcrypt password hashing, free access to study tools, and private quiz history. |

---

## 🛠️ Tech Stack & Models

| Layer | Technology / Model | Purpose |
| :--- | :--- | :--- |
| **API Framework** | `FastAPI 0.115.0` + `Uvicorn 0.34.0` | High-performance async REST API with OpenAPI/Swagger docs |
| **LLM & Vision OCR** | `Google Gemini 3.5 Flash Lite` (`langchain-google-genai`) | Cross-lingual query translation, grounded legal reasoning, strict IRAC/quiz grading, handwritten answer OCR |
| **Embeddings** | `all-MiniLM-L6-v2` (`sentence-transformers 3.3.1`) | Local CPU/GPU dense embeddings with zero per-token embedding cost |
| **Vector Database** | `ChromaDB 0.6.3` | Persistent HNSW vector index over `12,239` statutory bare-act chunks (`indian_laws` collection) |
| **Speech-to-Text** | Gemini audio with local Whisper fallback | Multi-format audio transcription (`mp3`, `wav`, `m4a`, `ogg`, `webm`) |
| **Text-to-Speech** | `Edge-TTS 7.3.1` | High-clarity Indian neural voices (`en-IN-NeerjaNeural`, `hi-IN-SwaraNeural`, `en-IN-NeerjaExpressiveNeural`) |
| **Relational DB & ORM** | `SQLAlchemy >= 2.0` (PostgreSQL default / SQLite compatible) | User accounts, quiz sessions, grading, and separate tutor and offense histories |
| **Authentication** | `PyJWT >= 2.10` + `bcrypt >= 4.0` | Stateless `HS256` bearer tokens + salted password hashing |

---

## 📚 Indexed Legal Corpus (26 Indian Acts)

All PDFs stored in `data/Acts/` are ingested, cleaned, page-tagged, and chunked into **12,239 vector chunks**:

<details>
<summary><b>Click to view all 26 indexed Indian Statutes</b></summary>

1. **Bharatiya Nyaya Sanhita (BNS), 2023** (`BNS.pdf`)
2. **Bharatiya Nagarik Suraksha Sanhita (BNSS), 2023** (`BNSS.pdf`)
3. **Bharatiya Sakshya Adhiniyam (BNSA), 2023** (`BNSA.pdf`)
4. **Constitution of India** (`Constitution of india.pdf`)
5. **Information Technology Act, 2000** (`IT ACT.pdf`)
6. **Digital Personal Data Protection Act, 2023** (`Digital Personal Data Protection Act.pdf`)
7. **Indian Contract Act, 1872** (`THE INDIAN CONTRACT ACT,.pdf`)
8. **Companies Act, 2013** (`Companies Act.pdf`)
9. **Central Goods and Services Tax (CGST) Act** (`CGST Act.pdf`)
10. **Income Tax Act** (`Income Tax Act.pdf`)
11. **Consumer Protection Act** (`Consumer protection act.pdf`)
12. **Copyright Act** (`Copyright Act.pdf`)
13. **Trade Marks Act** (`The Trade Marks Act.pdf`)
14. **Prevention of Money Laundering Act (PMLA)** (`Prevention of Money Laundering Act.pdf`)
15. **Prevention of Corruption Act** (`THE PREVENTION OF CORRUPTION ACT,.pdf`)
16. **Narcotic Drugs and Psychotropic Substances (NDPS) Act** (`NDPS ACT.pdf`)
17. **Arms Act** (`ARMS ACT.pdf`)
18. **Motor Vehicles Act** (`MOTOR VEHICLE ACT.pdf`)
19. **POCSO Act (Protection of Children from Sexual Offences)** (`POCSO ACT.pdf`)
20. **Juvenile Justice (Care and Protection of Children) Act** (`CARE AND PROTECTION OF CHILDREN ACT.pdf`)
21. **Protection of Women from Domestic Violence Act, 2005** (`protection_of_women_from_domestic_violence_act,_2005.pdf`)
22. **Dowry Prohibition Act** (`DOWRY PROHIBITION ACT.pdf`)
23. **Scheduled Castes and Scheduled Tribes (Prevention of Atrocities) Act** (`The SC And The ST.pdf`)
24. **Environment (Protection) Act, 1986** (`Environment (Protection) Act, 1986.pdf`)
25. **Wild Life (Protection) Act** (`Wildlife Protection Act.pdf`)
26. **Disaster Management Act** (`The Disaster Management Act.pdf`)

</details>

---

## 🔌 API Endpoints Reference

Interactive Swagger UI is automatically served at `GET /docs` and ReDoc at `GET /redoc`.

| Group | Method & Path | Auth | Description |
| :--- | :--- | :--- | :--- |
| **System** | `GET /` | Public | API service metadata & documentation links |
| **System** | `GET /health` | Public | Service health and version |
| **Auth** | `POST /api/v1/auth/register` | Public | Register a new account and receive a JWT access token |
| **Auth** | `POST /api/v1/auth/login` | Public | Authenticate with email/password for a JWT token |
| **Auth** | `GET /api/v1/auth/me` | Bearer | Fetch current user profile |
| **Auth** | `GET /api/v1/auth/tutor-access-check` | Bearer | Verify whether current user has access to free Law Tutor modules |
| **Auth** | `POST /api/v1/auth/google/start` | Public / Bearer for linking | Start the optional Google sign-in or account-link flow |
| **Auth** | `GET /api/v1/auth/google/callback` | Google OAuth flow | Handle Google’s response and redirect back to the website |
| **Auth** | `POST /api/v1/auth/google/exchange` | One-time code and verifier | Redeem the web handoff for an API session |
| **Offense** | `POST /api/v1/offense/identify` | Public | Analyze incident text, return applicable laws, Old↔New mapping & citations |
| **Offense** | `POST /api/v1/offense/identify-voice` | Public | Transcribe an audio upload and analyze the incident |
| **Offense** | `GET /api/v1/offense/law-map` | Public | Instant IPC/CrPC/IEA ↔ BNS/BNSS/BNSA crosswalk lookup (`?query=...`) |
| **Offense** | `GET /api/v1/offense/history` | Bearer | List the signed-in user's incident analyses |
| **Audio** | `POST /api/v1/audio/transcribe` | Public | Transcribe an audio upload using Gemini with Whisper fallback |
| **Audio** | `POST /api/v1/audio/synthesize` | Public | Generate spoken MP3 stream from text (`en`, `hi`, `hinglish`) |
| **Audio** | `GET /api/v1/audio/synthesize` | Public | GET convenience wrapper for streaming TTS audio |
| **Audio** | `GET /api/v1/audio/voices` | Public | List supported Edge-TTS neural voice IDs |
| **Tutor** | `POST /api/v1/tutor/explain` | Free account | Statutory Q&A supporting tags (`\summary`, `\points`, `\quotes`, `\example`, `\punishment`, `\full`) |
| **Tutor** | `GET /api/v1/tutor/history` | Free account | List the signed-in user's tutor questions and answers |
| **Tutor** | `POST /api/v1/tutor/quiz/generate` | Free account | Generate a 5-question, 50-mark scenario-based legal exam |
| **Tutor** | `POST /api/v1/tutor/quiz/grade` | Free account | Grade typed quiz answers (50 marks total) & persist to history |
| **Tutor** | `POST /api/v1/tutor/quiz/grade-file` | Free account | Extract an answer from an image or audio recording and grade it |
| **Tutor** | `GET /api/v1/tutor/quiz/history` | Free account | Retrieve user's past quiz sessions and scores |
| **Tutor** | `POST /api/v1/tutor/irac-coach` | Free account | Strict judicial IRAC grading (Issue/Rule/Application/Conclusion) on text |
| **Tutor** | `POST /api/v1/tutor/irac-coach-file` | Free account | Grade a handwritten image or audio answer using the IRAC rubric |

---

## 📁 Project Structure

```text
Vakalat gemini/
├── backend/
│   ├── app/
│   │   ├── main.py                  # FastAPI entry point, CORS, DB & ChromaDB lifespan warmup
│   │   ├── config.py                # Env settings, model IDs, JWT
│   │   ├── api/
│   │   │   ├── deps.py              # JWT authentication dependency
│   │   │   └── v1/
│   │   │       ├── router.py        # Aggregates all v1 routers
│   │   │       ├── auth.py          # Authentication endpoints
│   │   │       ├── offense.py       # Offense identifier, voice pipeline & law mapper
│   │   │       ├── audio.py         # Whisper STT & Edge-TTS synthesis
│   │   │       └── tutor.py         # Law Tutor, 50-mark Quiz, OCR & IRAC Coach
│   │   ├── chains/
│   │   │   ├── offense_chains.py    # Cross-lingual RAG + domain guardrail + citations
│   │   │   ├── tutor_chain.py       # Tag-aware exact-section retriever & explainer
│   │   │   └── quiz_chain.py        # Quiz generator, strict grader & IRAC judge
│   │   ├── db/
│   │   │   └── database.py          # SQLAlchemy engine, sessions & init_db()
│   │   ├── models/                  # Pydantic v2 schemas & SQLAlchemy ORM models
│   │   ├── prompts/                 # Engineered system & grading prompts
│   │   ├── services/                # law_mapper, stt, tts, ocr, auth & vector_store
│   │   └── utils/                   # Local embedding wrapper & PDF chunker
│   ├── scripts/
│   │   └── ingest_pdfs.py           # CLI pipeline to parse data/Acts/*.pdf into ChromaDB
│   └── tests/                       # Verification suites for retrieval, accuracy & audio
├── data/
│   ├── Acts/                        # 26 official Indian Act PDFs
│   ├── chroma_db/                   # Local persisted Chroma vector index (gitignored)
│   └── vakalat.db                   # Local SQLite database (gitignored)
├── Dockerfile                       # Backend image with prebuilt ChromaDB index
├── render.yaml                      # Render service blueprint
├── ROADMAP_IMPLEMENTATION_GUIDE.md   # Planned improvements
├── requirements.txt                 # Python dependencies
├── .env.example                     # Required environment variables template
└── README.md                        # Project overview & documentation
```

---

## 🚀 Quickstart (Local Development)

### 1. Prerequisites
- Python **3.10+**
- **FFmpeg** installed and on your system `PATH` (required by OpenAI Whisper for audio decoding)
- A **Google Gemini API Key**

### 2. Setup Environment & Dependencies
```bash
# Clone repository and create virtual environment
python -m venv .venv

# Windows (PowerShell)
.\.venv\Scripts\Activate.ps1
# Linux / macOS
# source .venv/bin/activate

pip install -r requirements.txt
```

Create a `.env` file from `.env.example`:
```env
GOOGLE_API_KEY=your_gemini_api_key_here
DATABASE_URL=postgresql://vakalat:replace-with-password@localhost:5432/vakalat_db
JWT_SECRET_KEY=replace_with_a_long_random_hex_secret
```

### 3. Ingest Legal PDFs (Automatic on First Boot or Manual)
If `data/chroma_db/` is missing (such as on a fresh cloud deploy or fresh clone), FastAPI automatically indexes `data/Acts/*.pdf` once on startup when `AUTO_INGEST_ON_EMPTY=true`. To pre-build it manually:
```bash
python backend/scripts/ingest_pdfs.py
```

### 4. Start the API Server
```bash
uvicorn backend.app.main:app --host 0.0.0.0 --port 8000 --reload
```
Verify the server at `http://localhost:8000/health` and explore all endpoints at `http://localhost:8000/docs`.

---

## Private chat history

Signed-in tutor and typed offense requests reuse successful responses for 15 minutes per worker. A hit requires the same account, question, language, and answer options. Inspect `X-Cache` for `HIT`, `MISS`, or `BYPASS`. Set `ANSWER_CACHE_TTL_SECONDS=0` to disable caching. Restart workers to clear entries after a legal-index or prompt update.

Short English requests about one named statutory section start with `GEMINI_SMALL_MODEL` in Full, Summary, and Study Points modes. Other tasks start with `GEMINI_MODEL`. On a rate limit, timeout, server error, or missing model, a small request can try the main model, and main-model requests can try `GEMINI_FALLBACK_MODEL`. All models use the configured Gemini credentials. Set either optional model variable to an empty value to disable that tier.

The Law Tutor saves each completed question and structured answer in `law_tutor_history`. The Offense Identifier saves signed-in text requests and voice transcripts in `offense_identifier_history`. Guests can use the public offense routes without creating a history. Audio files are not stored in either table.

Use a bearer token with `GET /api/v1/tutor/history` or `GET /api/v1/offense/history`. Each returns only the caller's turns, newest first, including the original query, language, input mode, answer, citations when available, and timestamp. The default page size is 20. Pass `limit` (1–100) and the last returned ID as `before_id` for the next page. The tutor still processes each question independently.

Configure PostgreSQL through `DATABASE_URL`. To carry over accounts and quizzes, pause API writes and migrate into a dedicated empty database using `python backend/scripts/migrate_sqlite_to_postgres.py` before starting the API against it. ChromaDB continues to store the Acts index separately.

## MCP tools for the Law Tutor

The existing `POST /api/v1/tutor/explain` route gives Gemini up to three rounds to choose research tools and inspect their results before writing its answer. The API runs the MCP client and server in the same process. Start the backend as usual.

| Tool | Inputs | Result |
| --- | --- | --- |
| `search_acts` | English search query, optional indexed Act name and base section number | Up to five passages from ChromaDB with Act names and PDF pages |
| `map_law_section` | Act abbreviation and section number | Matching entries from Vakalat's curated old-to-new section table |

For a local MCP client, choose the stdio transport, set the working directory to the repository root, and launch the project virtual environment's Python with arguments `-m backend.app.mcp_server`. On Windows the equivalent command is:

```powershell
.\venv\Scripts\python.exe -m backend.app.mcp_server
```

The server waits for MCP messages on standard input. Statute searches use the same index and embedding configuration as the backend. To try the agent from the app, ask the Law Tutor “What replaced IPC Section 420? Give me the source pages. /summary”.

## Deploying the backend

The [Render blueprint](render.yaml) defines a Docker web service and uses `/health` for its health check. The [Docker image](Dockerfile) builds the statute index before deployment and serves it with one API worker.

In Render's **Environment** settings, set `DATABASE_URL` to the pooled connection string for the Neon `vakalat_db` database. Set `GOOGLE_API_KEY` and a strong `JWT_SECRET_KEY` there too. After a database URL change, choose **Save and deploy** and check that the service becomes Live. The backend initializes its application tables on startup. [Neon connection pooling](https://neon.com/docs/connect/connection-pooling) · [Render environment variables](https://render.com/docs/configure-environment-variables)

### Request limits

Limits use rolling 60-second windows per worker. By default, the API allows 60 requests per IP and 600 per worker. Login, registration, and Google sign-in start share a limit of 5 attempts per IP and 60 per worker. AI routes allow 6 requests per client and 20 per worker, including up to 3 AI uploads per client. Render permits one active AI request at a time through `AI_MAX_CONCURRENT=1`. The backend returns `429` with `Retry-After` when it rejects a request for capacity or rate.

## Backend tests

Run the request-limit, answer-delivery, and Google sign-in tests without calling live AI services.

```bash
python -m unittest backend.tests.test_request_limits backend.tests.test_answer_delivery backend.tests.test_google_auth -v
```

---

## 🔮 Future Aspects & Roadmap

Vakalat's modular RAG and FastAPI architecture makes it ready to evolve from a dual-model assistant into a complete legal-tech ecosystem:

### Phase 3 — Citizen Action & Emergency Empowerment
- **📄 One-Click FIR / Complaint Draft Generator**: Automatically compile verified incident facts, offender details, and mapped BNS/BNSS sections into a printable, police-station-ready PDF complaint draft or cybercrime portal (`cybercrime.gov.in`) submission summary.
- **🆘 Context-Aware SOS & Helpline Routing**: Automatically attach instant tap-to-call cards based on detected offense category (`112` Emergency, `1930` Cyber Fraud Helpline, `181` Women's Helpline, `1098` Childline, `15100` NALSA Free Legal Aid).
- **📑 Legal Notice & Rent/Employment Contract Analyzer**: Upload scanned contracts, eviction notices, or loan agreements via Gemini Vision OCR to highlight unfair clauses, hidden penalties, and statutory protections under the Indian Contract Act or Consumer Protection Act.

### Phase 4 — Advanced Legal Exam & Practice Intelligence
- **⚖️ Landmark Supreme Court & High Court Precedent Linker**: Pair bare-act chunks with landmark rulings (*Kesavananda Bharati*, *Arnesh Kumar*, *Lalita Kumari*, *Maneka Gandhi*, *K.S. Puttaswamy*) so IRAC Coach and Law Tutor responses cite binding judicial precedent alongside statutory sections.
- **🎙️ Interactive AI Moot Court Simulator**: Real-time conversational voice mode using Whisper + Gemini + Edge-TTS where the AI acts as an opposing counsel or High Court Bench interrupting with tough statutory cross-examination questions.
- **📊 Personalized Weak-Topic Exam Radar**: Aggregate `QuizAttempt` and IRAC pillar scores over time to generate heatmaps showing which Acts (e.g., *BNS vs. Evidence vs. Constitutional Law*) or IRAC pillars (*Issue* vs. *Application*) need revision.
- **🗺️ State-Specific Bare-Act & Amendment Packs**: Support state judicial service (PCS-J) syllabi (e.g., UP, Delhi, Rajasthan, Bihar Rent Control & Revenue Acts) via isolated ChromaDB metadata namespaces.

### Phase 5 — Production Scale & Enterprise Hardening
- Shared rate limits across multiple workers and structured audit logs.
- Optional managed vector search and background queues for longer OCR and grading jobs.

---

## ⚠️ Disclaimer

*Vakalat is an AI-powered legal education and informational assistance platform. Outputs generated from the indexed statutory corpus do not constitute formal legal advice or establish an attorney–client relationship. Always consult a qualified advocate enrolled with the Bar Council of India before taking legal action.*

## Google web sign-in

Create a Google Auth Platform Web application client with the exact callback
URL below. Set these environment variables on the backend service. The
OAuth client secret and the Gemini API key are different credentials.

~~~dotenv
GOOGLE_CLIENT_ID=
GOOGLE_CLIENT_SECRET=
GOOGLE_REDIRECT_URI=https://vakalat-backend.onrender.com/api/v1/auth/google/callback
GOOGLE_FRONTEND_ORIGIN=http://localhost:3000
~~~

Use the exact frontend origin without a path. For production replace the
localhost value with the HTTPS site origin and set the same WEB_ORIGIN in
Next.js. Deploy the application after configuring Render. Startup creates
google_identities and google_oauth_flows beside the existing users table.
Missing Google settings disable the Google flow while leaving password
authentication available.

For a website that implements Google sign-in, the integration starts with POST /api/v1/auth/google/start. Google returns to the
backend callback, which validates the ID token and redirects the browser to
/api/auth/google/finish on the configured website with a one-use code.
The website server redeems it within 90 seconds via POST
/api/v1/auth/google/exchange using its browser-bound verifier.
Keep callback and finish query strings out of logs.

Account linking requires an existing signed-in session and a matching Google email.
The Google subject is the permanent identity key. The current website uses
email/password sign-in.

## Email verification and recovery

The Next.js server sends six-digit Gmail OTPs through Nodemailer and validates a purpose-bound, email-bound proof before calling FastAPI. The browser sends password confirmation to Next.js. Both FastAPI writes require the private X-Registration-Key header.

| POST route | JSON fields | Success |
| --- | --- | --- |
| /api/v1/auth/register | email, full_name, password | 201 with access_token, token_type and user |
| /api/v1/auth/reset-password | email, password, verified_at_ms (integer Unix milliseconds) | 200 with {"ok": true} |

Registration returns 409 for an existing account. Reset returns 404 for an unavailable account. Missing or incorrect server credentials and expired or reused approvals return 403. Invalid inputs return 422 and rate limits return 429. Passwords require six or more characters with an ASCII uppercase letter, lowercase letter, digit and punctuation character, up to 72 UTF-8 bytes. A reset approval must be under ten minutes old. Reset revokes existing bearer sessions.

1. Apply [the authentication migration](backend/migrations/email_verification.sql) in Neon against the existing Vakalat application database. It adds reset tracking and both OTP tables. The frontend migration's separate feedback constraint change belongs to the feedback database.
2. On Render set DATABASE_URL, JWT_SECRET_KEY and REGISTRATION_KEY as backend secrets. Keep the existing Gemini and Google OAuth settings.
3. On Vercel configure SMTP_USER, SMTP_APP_PASSWORD (Gmail App Password), FEEDBACK_DATABASE_URL, WEB_SESSION_KEY, WEB_ORIGIN, VAKALAT_API_BASE_URL and the same REGISTRATION_KEY. Set OTP_DATABASE_URL to the pooled application database URL if feedback uses a separate database. The frontend database role must have access to the OTP tables under their row-level security settings. Keep these settings server-side.
4. After tests pass, deploy the backend and frontend together. Verify signup and recovery with a mailbox you control and confirm an old session requires sign-in.
