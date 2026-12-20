# Vakalat AI — Implementation Guide (Not Yet Implemented)

This document covers **only** features, upgrades, and hardening items that are **not yet implemented** in the current repository. Existing working pieces (basic ChromaDB RAG, `answer_cache.py` in-memory LRU cache, `request_limits.py` single-worker limiter, `mcp_server.py` with `search_acts` + `map_law_section`, `TutorChain` simple-query `small=True` routing, `is_legal_incident`/`is_legal_topic` prompt guardrails, and `validate_answer_file`) are intentionally excluded except where a concrete gap remains.

---

## Suggested Priority Order

| Priority | Area | Why it matters |
| --- | --- | --- |
| P0 | Security & Guardrail gaps (CORS, JWT secret, PII in logs, citation verifier) | Real production safety & legal accuracy |
| P1 | Structured Logging, Tracing & LLM Evals | Visibility into hallucinations, latency, costs, and fallbacks |
| P1 | Structured Output (`with_structured_output`) + Model Routing | Prevents JSON parse failures & cuts Gemini spend |
| P2 | Redis Shared Cache & Distributed Rate Limiter | Required before running >1 worker or multiple replicas |
| P2 | Expanded MCP Tools + Wiring into Offense & Quiz Chains | Eliminates guessed bail/cognizable flags & weak retrieval |
| P3 | Voice-on-Tutor, Multi-Turn Memory, Alembic, Docker/CI, Frontend | Full product polish & repeatable deployments |

---

## 1. Observability, Tracing & Cost Tracking

*Currently missing: No request/correlation IDs, no structured JSON logs, no LLM tracing, no token/cost tracking, no metrics endpoint, no error tracking, and no user feedback endpoint.*

### 1.1 Request ID & Structured JSON Logging
1. Add a lightweight middleware in `backend/app/main.py` (before `RequestLimits`):
   - Read incoming `X-Request-ID` or generate a `uuid4()`.
   - Store it in a `contextvars.ContextVar("request_id")`.
   - Attach `X-Request-ID` to every response.
2. Replace plain-text `logging.basicConfig` formatting with JSON log output (`python-json-logger` or a custom `logging.Formatter`) containing:
   - `timestamp`, `level`, `request_id`, `route`, `method`, `status_code`, `latency_ms`
   - `user_id` (numeric ID only — never email or raw query text)
   - `cache_status` (`HIT` / `MISS` / `BYPASS`)
   - `model_used`, `fallback_used`, `input_tokens`, `output_tokens`, `estimated_cost_usd`
   - `num_chunks`, `mcp_tool_calls`
3. Stop logging raw user queries in `offense_chains.py` and `tutor_chain.py` (currently logs `query[:60]` / `clean_query[:60]`). Log query length + SHA-256 hash instead.

### 1.2 LLM Tracing (Pick One)
- **Option A — LangSmith (fastest, already on LangChain `0.3.25`):**
  - Add env vars: `LANGCHAIN_TRACING_V2=true`, `LANGCHAIN_API_KEY`, `LANGCHAIN_PROJECT=vakalat-ai`.
  - Decorate non-LangChain calls (`research_statutes`, `answer_cache.resolve`, `OCRService.extract_text`, `STTService.transcribe`, `TTSService.synthesize`) with `@traceable`.
- **Option B — Langfuse (open-source, self-hostable for legal privacy):**
  - Run Langfuse via Docker on your own infrastructure so citizen incident text stays in-house.
  - Attach a Langfuse callback handler to `ChatGoogleGenerativeAI` inside `backend/app/services/gemini.py`.
  - Record custom spans for MCP tool execution (`search_acts`, `map_law_section`), ChromaDB retrieval scores, and cache hits.

### 1.3 Metrics, Error Tracking & Feedback Endpoint
1. Add `prometheus-fastapi-instrumentator` exposing `/metrics` (protected on an internal network/port):
   - Counters: `vakalat_cache_total{route,status}`, `vakalat_llm_fallback_total{from_model,to_model}`, `vakalat_out_of_scope_total{route}`, `vakalat_rate_limit_total{route}`, `vakalat_json_parse_error_total{chain}`.
   - Histograms: `vakalat_llm_latency_seconds{model,route}`, `vakalat_retrieval_latency_seconds`, `vakalat_audio_seconds{operation}`.
2. Add **Sentry** (`sentry-sdk[fastapi]`) for uncaught exceptions and slow transactions (`traces_sample_rate=0.1`).
3. Create a new ORM table `answer_feedback` and endpoint `POST /api/v1/feedback`:
   - Fields: `user_id` (optional), `feature` (`offense` / `tutor` / `quiz` / `irac`), `history_id` or `request_id`, `rating` (`up` / `down`), `reason` (`wrong_section`, `hallucinated_quote`, `wrong_language`, `other`), `comment` (optional).
   - Export downvoted records (anonymized) into your eval dataset.

---

## 2. Automated LLM Evals & Regression Pipeline

*Currently missing: `test_model_accuracy.py` and `test_retrieval.py` exist as standalone scripts, `test_offense_chain.py` is a 1-line placeholder, and there is no golden JSONL dataset, faithfulness/grounding checker, IRAC calibration test, Hinglish script test, OCR/STT WER eval, or CI workflow.*

### 2.1 Build a Versioned Golden Dataset
Create `backend/tests/evals/dataset.jsonl` (~100–150 curated cases across tags):
- **Offense ID (30+):** crime descriptions in `en`, `hi`, `hinglish` with expected `act_name`, `section_numbers`, `is_bailable`, `is_cognizable`, `old_equivalent`.
- **Law Tutor (30+):** every tag mode (`\full`, `\summary`, `\points`, `\quotes`, `\example`, `\punishment`), tricky section collisions (`BNS 304` vs `IPC 304`), and legacy lookups (`IPC 420`, `CrPC 154`, `IEA 65B`).
- **Out-of-Scope (15+):** tech questions, math, greetings, prompt-injection attempts.
- **IRAC Grading (15+):** 5 weak / 5 average / 5 strong pre-scored sample answers for rank-order calibration.
- **Audio & OCR (10+):** short Hindi/Hinglish legal audio fixtures and handwritten answer photos with exact ground-truth transcripts containing section numbers.

### 2.2 Evaluation Metrics to Automate (`pytest` or `promptfoo` / `ragas` / `deepeval`)
1. **Retrieval metrics:** `Hit@5`, `MRR`, exact-section hit rate, and legacy-mapping hit rate (100% deterministic).
2. **Citation & quote grounding (deterministic):**
   - Check that every `official_quotes` string is a fuzzy substring (`rapidfuzz` ratio >= 0.85) of the returned `citation_details[].excerpt`.
   - Check that every cited `section_number` appears in retrieved excerpts or the curated `LAW_MAPPINGS` table.
3. **Mode & language conformance (deterministic):**
   - Verify `\summary` only populates `summary`, `\points` only `points`, etc.
   - Verify `hinglish` responses contain **zero** Devanagari characters (`[\u0900-\u097F]`).
   - Verify `hi` responses actually contain Devanagari script.
4. **LLM-as-a-Judge faithfulness:** Score answer claims strictly against `citation_details` (use Ragas `faithfulness` or DeepEval `HallucinationMetric`) on a pinned stronger model.
5. **IRAC score monotonicity & drift:** Assert `score(strong) > score(average) > score(weak)` and variance stays within ±1.0 marks across repeated runs.
6. **ASR/OCR accuracy:** Compute Word Error Rate (WER) and exact section-number preservation rate.
7. **Complete `backend/tests/test_offense_chain.py`:** Replace the placeholder comment with mocked unit tests covering `identify`, `is_legal_incident=False` cleanup, legacy mapping enrichment, and JSON parse failure handling.

### 2.3 CI Workflow (`.github/workflows/ci.yml`)
- **On every PR (free / offline):** `ruff` lint, unit tests (`test_request_limits.py`, `test_answer_delivery.py`, mocked chain tests), deterministic retrieval tests.
- **On prompt/model/embedding change or nightly (uses Gemini API key):** Run the full golden eval suite, fail the build if `Hit@5`, citation grounding, out-of-scope accuracy, or JSON validity drops below thresholds (e.g., 95% grounding, 100% out-of-scope, 99% valid JSON).

---

## 3. Missing MCP Tools & Agent Upgrades

*Currently implemented: `mcp_server.py` has 2 tools (`search_acts`, `map_law_section`) and is only used by `TutorChain` via an in-process stdio session. `OffenseChain` and `QuizChain` bypass MCP completely, and there is no live streaming.*

### 3.1 New Read-Only MCP Tools to Add (`backend/app/mcp_server.py`)
1. **`lookup_bnss_schedule(act, section)`** — Deterministic table/JSON lookup of the **BNSS First Schedule** returning authoritative `is_bailable`, `is_cognizable`, `triable_by`, and maximum punishment. *(Fixes the current risk where `offense_prompts.py` forces Gemini to never return `null` even when the chunk lacks the schedule.)*
2. **`get_section_text(act_name, section)`** — Fetch full adjacent chunks for a single section (e.g., chunk `n-1`, `n`, `n+1`) so long sections aren't cut off mid-punishment or mid-proviso.
3. **`list_indexed_acts()`** — Returns the canonical list of all 26 indexed Act names, metadata counts, and short aliases so the agent stops guessing invalid `act_name` filters.
4. **`lookup_punishment_range(act_name, section)`** — Extracts structured statutory penalty/fine metadata for comparison questions (e.g., "difference between BNS 303 and 304").
5. **`get_irac_rubric(question_type)`** — Exposes standardized scoring criteria so grading stays consistent across tools and external MCP clients.

### 3.2 Reuse MCP Across Remaining Chains
- Migrate `OffenseChain._retrieve_context` to reuse `_exact_section_lookup` + `lookup_bnss_schedule` (instead of plain vector similarity only).
- Migrate `QuizChain._retrieve_context_str` to reuse exact section lookup when a topic names a specific section (e.g., `"BNS Section 304"`).

### 3.3 Agent Loop & Runtime Improvements (`backend/app/services/research_agent.py`)
- **Reuse a persistent MCP session / direct async tool registry** instead of spawning a new `create_connected_server_and_client_session(server)` on every single request (reduces overhead).
- **Add Server-Sent Events (SSE) endpoint** (`POST /api/v1/tutor/explain/stream`) emitting real events: `research_started` → `tool_call` (`search_acts` / `map_law_section`) → `sources_found` → `generating` → `completed`. *(Frontend currently can only show a generic spinner.)*
- **Fix Gemini tool-call round-tripping** when upgrading `langchain-google-genai`, replacing the manual `completed_research` JSON loop workaround.
- **External MCP security (only if exposing over HTTP/SSE):** Add API key/OAuth auth, per-client rate limits, and keep tools strictly read-only.

---

## 4. Caching Upgrades

*Currently implemented: `answer_cache.py` stores up to 256 per-worker in-memory entries (900s TTL) for signed-in `/tutor/explain` and `/offense/identify` only.*

### 4.1 Shared Redis Cache (Multi-Worker Ready)
- Replace the in-memory `OrderedDict` with **Redis** (`redis.asyncio`) so multiple Uvicorn/Gunicorn workers or containers share cache entries and survive restarts.
- Keep single-flight request coalescing (distributed lock or short TTL pending key) to prevent thundering herds on concurrent duplicate requests.
- Add an **automatic version prefix** (`v:{CORPUS_VERSION}:{PROMPT_VERSION}:...`) in cache keys so re-ingesting PDFs or changing prompts immediately invalidates stale answers without manual flushing.

### 4.2 Cache Additional High-Cost Operations
- **Query normalization before key hashing:** Lowercase, collapse extra whitespace, strip trailing punctuation (`?`, `.`, `।`) so `"BNS 304?"` and `"bns  304"` hit the same entry.
- **TTS MP3 caching:** Hash `(text, language, voice)` and cache synthesized audio bytes (Redis or local disk / S3 with TTL) — Edge-TTS round-trips are slow and deterministic for identical text.
- **Embedding query cache:** LRU cache for `embed_query(text)` to avoid recomputing embeddings for repeated terms (especially helpful if switching to paid Gemini embeddings).
- **Public shared cache (optional, opt-in):** Cache *strictly non-personal* reference responses like `TutorChain` simple section lookups (`BNS 304 \summary`) or `GET /offense/law-map` responses safely across users (never cache private offense incident narratives across users).
- **Semantic caching (later):** Check cosine similarity (`>= 0.96`) against recent cached *reference* Tutor queries (not citizen incidents) to catch paraphrases like `"explain BNS 304"` vs `"what is section 304 of BNS"`.

### 4.3 Cache Observability & Admin Controls
- Emit hit/miss/bypass/eviction counters to Prometheus.
- Add an admin-only cache flush/stats endpoint (e.g., `POST /api/v1/admin/cache/flush`) protected by an admin role/API key.

---

## 5. Model Routing & LLM Reliability

*Currently implemented: `gemini.py` routes `small=True` ONLY for simple English `TutorChain` queries (`full`, `summary`, `points`). Everything else uses the primary model with basic `with_fallbacks`.*

### 5.1 Smarter Task-Based Routing
| Task | Recommended Tier | Reason |
| --- | --- | --- |
| `_to_english_search_query` in `OffenseChain` & `TutorChain` | `GEMINI_SMALL_MODEL` | Currently uses primary model; simple translation is much cheaper on small tier |
| Intent / out-of-scope pre-classifier | `GEMINI_SMALL_MODEL` (or keyword/embedding filter) | Rejects obvious off-topic inputs before ChromaDB + primary LLM call |
| Simple English section lookup (`TutorChain`) | `GEMINI_SMALL_MODEL` | Already implemented |
| Complex multi-section offense analysis / Hindi / Hinglish | `GEMINI_MODEL` | Needs better nuance and Devanagari/Roman fluency |
| Strict IRAC judicial grading & Quiz generation | `GEMINI_MODEL` (upgrade to `GEMINI_FALLBACK_MODEL` / Pro tier on retries) | High-stakes rubric reasoning |
| Handwritten OCR (`ocr_service.py`) | Vision-capable primary model with dedicated env var `GEMINI_OCR_MODEL` | Decouples OCR quality from text routing |
| Audio STT (`stt_service.py`) | Dedicated `GEMINI_STT_MODEL` + Whisper fallback | Allows tuning audio accuracy independently |

### 5.2 Replace Brittle JSON Parsing with Structured Outputs
- `offense_chains.py`, `tutor_chain.py`, and `quiz_chain.py` all strip markdown fences and call `json.loads()` manually.
- Migrate to LangChain's `llm.with_structured_output(PydanticSchema)` (or Gemini native `response_schema`) with **1 automatic repair retry** on validation failure.

### 5.3 Resilience & Cost Controls
- **Circuit breaker** around Gemini providers (e.g., open for 30s after 5 consecutive `5xx`/`429` errors to route straight to fallback instead of waiting for timeouts on every request).
- **Explicit per-feature timeout budgets** (e.g., 10s translation, 25s Tutor/Offense, 45s OCR/Quiz).
- **Token budget / daily cost guard:** Track estimated daily spend in Redis; degrade to `small` model or return `503` gracefully if a runaway spike hits the cap.
- **Unify model name drift:** Align `config.py` (`GEMINI_FALLBACK_MODEL=gemini-3.6-flash`), `.env.example` (`gemini-3.1-flash-lite`), and stale comments/docstrings in `offense_chains.py` ("Gemini 2.5 Flash") and `offense.py` ("Gemini 3.6 Flash").
- **Remove redundant `GEMINI_MODEL` imports** / keep a single source of truth for model metadata exposed in `/health` or `/openapi.json`.

---

## 6. Guardrails & Security Hardening

*Currently implemented: Domain out-of-scope prompts in all 3 chains, prompt-injection wording in `quiz_prompts.py` & `ocr_service.py` & `research_agent.py`, image magic/dimension checks, bcrypt hashing, JWT auth, body size limits.*

### 6.1 Post-Generation Legal Accuracy Guardrails
1. **Deterministic citation verifier:**
   - Parse every section number cited in `sections[]` (Offense) and `official_quotes[]` (Tutor).
   - Flag or remove quotes that don't match retrieved `citation_details[].excerpt` (`rapidfuzz` check).
   - Attach a `verification_status` field (`"verified"`, `"partial"`, `"unverified"`) so the UI warns citizens when a quote/section isn't verbatim in the retrieved chunks.
2. **Stop forcing guessed `is_bailable` / `is_cognizable` values:**
   - Update `offense_prompts.py` lines 68–70 so the model returns `null` when the BNSS First Schedule is not in context (instead of "NEVER return `null`"), and populate deterministically via the `lookup_bnss_schedule` MCP tool.
3. **Script & schema guardrails:**
   - Enforce Devanagari absence for `hinglish` and presence for `hi`, with 1 automatic regeneration if violated.
   - Clamp/flag `confidence_score` downwards if `citation_details` is empty or section verification fails.
4. **Add an explicit legal disclaimer field** in API responses (or consistent metadata) and emergency helpline info (`112`, Cyber Crime `1930`, Women Helpline `181`, Childline `1098`) for critical offense categories (POCSO, assault, domestic violence, cyber fraud).

### 6.2 Prompt-Injection & Input Guardrails
- Add explicit prompt-injection boundary instructions to `offense_prompts.py` and `tutor_prompts.py` (currently only present in `quiz_prompts.py`, `ocr_service.py`, and `research_agent.py`).
- Add a fast pre-LLM input filter checking for excessive repetition, known jailbreak patterns, and binary/control characters.
- Add **PII redaction** (`presidio` or regex for Aadhaar, PAN, phone numbers, email, bank account/UPI IDs) before sending logs/traces externally and optionally before caching/storing histories.

### 6.3 API & Auth Hardening
1. **CORS lockdown (`backend/app/main.py`):** Replace `allow_origins=["*"]` + `allow_credentials=True` with an env-driven allowlist (`ALLOWED_ORIGINS`).
2. **Fail fast on default JWT secret:** In production (`ENV=production`), refuse to start if `JWT_SECRET_KEY` is still `"vakalat-dev-secret-change-in-production"`.
3. **Full auth lifecycle (currently only register/login/me):**
   - Short-lived access tokens + rotated refresh tokens with revocation list (logout invalidates token).
   - Email verification + password reset flow.
   - Account deletion endpoint (`DELETE /api/v1/auth/me`) that cascades/anonymizes user history and quiz attempts.
   - Role field (`user` / `admin`) for admin/metrics/cache-flush routes.
4. **Distributed rate limiting + reverse proxy support (`request_limits.py`):**
   - Move `MinuteWindows` + concurrency counters to **Redis** so limits work across multiple workers/containers.
   - Safely read client IP from `X-Forwarded-For` **only** when behind a configured `TRUSTED_PROXY_IPS` allowlist (otherwise all users behind Nginx/Cloudflare share one IP bucket and hit 429 together).
5. **History retention / delete controls:** Add `DELETE /api/v1/tutor/history/{id}`, `DELETE /api/v1/offense/history/{id}`, and clear-all endpoints so users control sensitive incident history.
6. **Upload hardening:** Strip EXIF metadata from uploaded handwritten answer images before sending to Gemini Vision OCR or storing; consider malware scanning (ClamAV) if uploads are ever persisted.

---

## 7. Other Missing Product & Engineering Features

### 7.1 Backend Product Features
- **Direct voice endpoint for Law Tutor (`POST /api/v1/tutor/explain-voice`):** Currently `/tutor/explain` is JSON text-only (unlike `/offense/identify-voice`), forcing clients to chain `/audio/transcribe` → `/tutor/explain`.
- **True multi-turn conversation memory:** `law_tutor_history` only stores logs for display. Add optional `conversation_id` / `session_id` + sliding-window summary memory (with token cap) so follow-ups like `"Give an example of that"` work naturally.
- **PDF answer uploads for Quiz & IRAC grading:** Currently only image (`.jpg`/`.jpeg`/`.png`/`.webp`) and audio files are accepted.
- **Hybrid search (BM25 + Dense Vector + Reranker):** Combine ChromaDB dense retrieval with BM25 lexical search (e.g., `rank_bm25`) and a lightweight cross-encoder reranker (`bge-reranker-base`) so rare section numbers, Latin maxims, and case names rank accurately.
- **Async PDF / bare-act viewer endpoint:** Serve indexed bare-act PDFs safely with page anchors (or verify PDF serving URLs) if the frontend should let users inspect original gazette pages.
- **Quiz analytics endpoint:** Aggregate average score by Act/topic and weak IRAC pillars (`issue` vs `rule` vs `application` vs `conclusion`) from `QuizAttempt`.
- **Case law / landmark judgments corpus (future data expansion):** Currently only bare Acts (26 PDFs) are indexed — no Supreme Court / High Court precedents, which hurts PCS-J / LLB / IRAC quality.
- **Version mismatch cleanup:** `main.py` sets `version="1.0.0"` on `FastAPI(...)` and `/health`, while `GET /` returns `"version": "2.0.0"`.

### 7.2 Infrastructure & DevOps
- **Database migrations (Alembic):** Replace `Base.metadata.create_all()` in `backend/app/db/database.py` with Alembic migrations, and cleanly migrate away from the `_legacy_subscription` column hack in `backend/app/models/user.py`.
- **Containerization:** Add `Dockerfile`, `docker-compose.yml` (FastAPI + PostgreSQL + Redis + optional Langfuse), and `.dockerignore`.
- **Deployment health probes:** Split `/health` into `/health/live` (fast process check) and `/health/ready` (verifies PostgreSQL, ChromaDB document count > 0, and Redis connectivity).
- **Automated ingestion & indexing job:** Add a CLI/versioned manifest for `ingest_pdfs.py` tracking PDF SHA-256 hashes so only changed Acts are re-embedded and `CORPUS_VERSION` increments automatically.
- **Frontend application:** Build `frontend/` (Next.js App Router + TypeScript + Tailwind) following `WEBSITE_BUILD_PROMPT.md` (and add the missing `/api/v1/tutor/history` and `/api/v1/offense/history` routes to its API table).
