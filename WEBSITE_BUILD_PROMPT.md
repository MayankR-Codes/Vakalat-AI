# Vakalat AI website build prompt

Copy everything below the divider into a coding agent that can access this repository.

---

## Build the Vakalat AI web app

Act as the product designer and full-stack engineer for **Vakalat AI**. Build a polished, responsive public website and a working legal research and study workspace. Vakalat helps people understand Indian law and helps law students study Acts, practice exam questions, and improve written answers.

Create the site inside this repository. Start by inspecting the current frontend, if any, the FastAPI routes in `backend/app/api/v1/`, the Pydantic models in `backend/app/models/`, and the tutor integration in `backend/app/chains/tutor_chain.py`, `backend/app/services/research_agent.py`, and `backend/app/mcp_server.py`. Use the route implementations and running `/openapi.json` as the API contract. Some descriptions in the README predate the current implementation. Reuse an existing frontend stack when practical. For a new frontend, use Next.js App Router, React, TypeScript, and Tailwind CSS in `frontend/`.

Deliver the application code, integrated screens, responsive styles, working navigation, and a short setup guide. Implement the workflows below and verify them in the browser. Report which flows were verified against the live backend and which used test fixtures. Keep existing backend and mobile API callers compatible.

## Product and users

- **Citizens** can describe an incident in plain language, review AI-suggested legal information, and open supporting excerpts.
- **Law students and exam candidates** can ask the Law Tutor, compare section references, take quizzes, and get IRAC feedback on practice answers.
- **Returning users** can see account access and quiz attempts, then start another study session.
- Support English, Hindi, and Hinglish for answer generation wherever the API accepts a language. Use clear English interface labels with native-script language names where helpful. Keep selected output language visible near the composer. Display Hindi correctly with a Devanagari font fallback. Advertise translated interface copy only if it is implemented.

## Visual direction

Design a modern editorial site inspired by an Indian law library. Use an ivory canvas (`#F7F4EC`), ink navy (`#132436`), deep teal (`#126A60`), and a restrained brass accent (`#B78842`). Check foreground and surface combinations for contrast before finalizing. Use Instrument Serif or a similar expressive serif for the wordmark and major editorial headings, and Inter or Atkinson Hyperlegible Next for text and controls. Give statutory excerpts comfortable reading widths, line spacing, and clear provenance.

Use one realistic editorial image, such as annotated papers beside a study desk in warm daylight, for the public landing page. Source an appropriately licensed image or generate one for the site. Keep decorative imagery out of the main workspace. Use consistent line icons for voice, documents, sources, quizzes, and account actions. Use subtle motion for opening source panels, recording states, and transitions. Respect reduced-motion preferences.

Give the product a recognizable composition. Use a split landing-page hero with a short editorial heading and an interactive tutor preview. Use a quiet workspace with a left navigation column, a central reading and input area, and a source panel when evidence is available. On mobile, collapse navigation into a drawer and sources into an accessible sheet or full-screen panel. Keep the composer visible where practical without covering content or the mobile keyboard. Use readable copy, clear hierarchy, and meaningful whitespace throughout. Skip decorative labels, stock testimonials, fabricated metrics, and gratuitous animation.

## Routes and navigation

| Web route | Purpose | Access |
| --- | --- | --- |
| `/` | Landing page with the Tutor preview, feature entry points, and source demonstration | Public |
| `/app` | Workspace home with clear entry points and available recent quiz attempts | Public shell with account-specific content after login |
| `/app/offense` | Incident explanation from typed or spoken input | Public |
| `/app/tutor` | Agentic Law Tutor, study modes, and source viewer | Free account |
| `/app/law-map` | Bidirectional statutory section lookup | Public |
| `/app/quiz` | Generate, answer, and review quizzes | Free account |
| `/app/quiz/history` | Quiz attempt history | Free account |
| `/app/irac` | Standalone IRAC Answer Coach | Free account |
| `/login` and `/register` | Authentication with return to the original destination after sign-in | Public |
| `/app/account` | Profile, access, and sign-out | Signed in |
| `/about` and `/privacy` | Explain product scope, sources, and actual data handling | Public |

Use a shared site header on public pages and a shared workspace shell on app pages. Show the current destination in navigation. Keep feature links functional and preserve back navigation. On the public homepage use a headline such as “Read the law. See the source.” Offer two strong next steps, “Open Law Tutor” and “Describe an incident.” The preview should let visitors select a sample question and open an actual example source excerpt from a fixture checked against the corpus. Label the preview as a sample. Carry the selected example into the workspace as a prefilled draft and submit it only when the user asks.

Below the hero, give visitors direct paths to the Offense Identifier, Law Tutor, Law Mapper, Quiz, and IRAC Coach. Include a compact demonstration of how a citation opens to an Act, PDF pages, and excerpt. Use a short FAQ for scope, languages, source coverage, and study access. Keep explanatory copy factual and specific to the current product.

## Feature requirements

### Incident analysis

- Start with a large, labeled text field with a 5–2,000 character range. Include a language control and an optional Act filter. Add a small set of fictional examples users can insert and edit.
- Offer recording and file upload. The review-first voice path transcribes the audio into an editable draft before submitting text. Also support a clearly labeled direct voice analysis action using the combined endpoint. Show what will be sent before upload. Keep recording and upload optional.
- Render `primary_offense`, `primary_act`, `plain_explanation`, `recommended_action`, and each section's number, title, punishment, legacy equivalent, and available classification fields. Present model-suggested actions as informational. Render nullable bailable and cognizable values as unknown when appropriate and preserve actual false values.
- Show `confidence_score` as a model estimate if displayed. Keep it out of the headline and avoid implying that it measures legal certainty. Add source chips, copy, and explicit playback controls.
- Keep the draft on validation errors or backend failure. If results are missing, out of scope, or have no citations, show that state clearly.

### Agentic Law Tutor

- Build a chat-style interface with prompt suggestions, a multiline composer, optional voice dictation, and a language selector. Include mode chips for Full, Summary, Study Points, Act Quotes, Example, and Punishment and Bail. Map them to the existing `\full`, `\summary`, `\points`, `\quotes`, `\example`, and `\punishment` tags. Support typed tags and ensure the submitted query has one unambiguous mode. Enforce the API's 1,000 character limit including any appended tag.
- Send questions to `POST /api/v1/tutor/explain`. The backend discovers tools from its in-process MCP server and lets Gemini choose `search_acts` and `map_law_section` across a bounded research loop. The browser uses FastAPI and renders returned evidence. Keep Gemini credentials, ChromaDB, and MCP connections on the server.
- While the request runs, show a cancelable “Researching your question” state. The current response is a single JSON payload with no live tool events. Use generic loading status. A future live activity view requires real server events and an explicit backend change.
- Render the returned study mode from structured fields. Use paragraphs for `full_explanation` and `summary`, lists for `points` and `keywords`, blockquotes for `official_quotes`, and labeled sections for `punishment_and_bail` and `real_world_example` when present. Show `new_law_section` and `old_law_equivalent` when available. Handle `mode: "out_of_scope"` with its returned explanation and a working suggestion or back-to-composer action.
- Add context-specific actions such as “Show study points,” “Give an example,” and “Practice this topic.” Reuse the original question for mode changes and pass a topic draft to the quiz route. Each request is stateless. Load signed-in users' saved turns from `GET /api/v1/tutor/history` or `GET /api/v1/offense/history` on the corresponding screen. Guest offense requests have no saved history. Display the thread for the current session and let users send self-contained follow-ups. Avoid implying that the API automatically remembers prior turns.
- Add copy and audio controls. Group lengthy answers into readable sections. On desktop keep supporting citations next to the answer and on mobile provide a clearly labeled “View sources” button.

### Source viewer

Build a reusable source chip and evidence viewer for the incident and tutor flows. Read `label`, `act_name`, `pages`, and `excerpt` from `citation_details`. Show the excerpt verbatim as retrieved, preserving meaningful line breaks. Keep the AI explanation and the retrieved excerpt visually distinct. Use `source_citations` as a label-only fallback when excerpt details are unavailable. Provide keyboard navigation, close and back controls, and focus restoration. Show an original PDF link only if the repository serves an actual URL with a known file and page mapping. Keep general source listings separate from any claim that a particular sentence was supported by a particular passage.

### Old and new law mapper

Provide a simple search box such as “IPC 420” and an alternative form with Act and section fields. Call the existing mapping endpoint with either `query` or `act` and `section`. Display returned `old_label`, `new_label`, `title`, and `note` in a two-column comparison that stacks on mobile. Render all matching rows and an explicit no-match state. Treat mappings as entries in a curated crosswalk. Pass a selected section into the tutor as a draft so users can request sources and explanation.

### Quiz studio and history

- Generate quizzes by topic and language. Render the response's `session_id`, questions, question types, and marks. Present five-question practice sessions as 50 marks when confirmed by the response. Use a question stepper with progress, previous and next controls, and a final review of answered and unanswered questions.
- Collect one answer per question and submit typed answers together. Support partial attempts with explicit confirmation before grading and use the API's actual denominator. Avoid duplicate submissions. Preserve answers while switching questions and after recoverable errors.
- Support single-question grading from audio or a handwritten image. The file endpoint stores a separate attempt for that answer. Present it as single-question feedback and keep it distinct from a combined quiz grade. An audio transcription can also be edited and included in the typed batch submission.
- Render returned overall score, maximum score, percentage, and per-question feedback. Show extracted text for audio or image results, optional IRAC scoring, missing elements, improvement advice, and an expandable model answer after grading.
- Build history from `/quiz/history` using the returned date, topic, scores, and denominator. A responsive table or list works well. A compact trend chart can use completed 50-mark attempts when enough real data exists. Expose the data in a table as well. Add “Practice this topic again” to each history item.

### IRAC Answer Coach

- Provide a legal question field and a choice between typed answer, handwritten image, and audio. Use text submission for typed answers and multipart submission for attached or recorded answers. Show preview, replacement, and removal controls.
- Display the score out of 10 and four labeled rubric rows for Issue, Rule, Application, and Conclusion. Use the maximum returned for each pillar. Pair any visual meter with a text score and critique. Include missing elements, improvement advice, and the model answer. If the API omits optional fields, keep the layout readable.
- Allow users to copy feedback or make another attempt with the same question. Describe OCR or transcription as extracted text and show it verbatim so the student can spot recognition errors.
- The current grading routes accept `.jpg`, `.jpeg`, `.png`, and `.webp` images and supported audio formats. Match the file input and instructions to the actual route. PDF grading is a future addition unless the backend implements it.

### Voice and playback

- Use browser recording with user consent in supported secure contexts. Choose a supported MIME type and upload it with a filename extension that matches the actual bytes. Provide a file picker and text input if recording is unavailable or permission is denied.
- Show recording, elapsed time, stop, preview, discard, and upload states. Stop microphone tracks on cancellation and page exit. Revoke local object URLs when replacing previews or navigating away.
- Whisper transcription returns `text` and `detected_language`. Keep the user's explicitly selected output language. If the user has chosen automatic detection for a supported flow, show the detected result and allow corrections.
- Play returned audio on explicit interaction. For generated playback of displayed text, prefer JSON POST synthesis and use a blob URL. Resolve any returned relative `audio_url` against the configured backend or an allowlisted same-origin proxy. Handle loading, playback errors, and unavailable audio. Use the voices endpoint where voice descriptions are useful. The existing synthesize API selects by language.

## API contract

All API group paths in this table start with `/api/v1`. Check the Pydantic schemas for types, length limits, enums, and nullable fields.

| Method and path | Browser input | Output and use |
| --- | --- | --- |
| `POST /auth/register` | JSON `email`, `full_name`, `password` | Bearer token and user |
| `POST /auth/login` | JSON `email`, `password` | Bearer token and user |
| `GET /auth/me` | Bearer token | Profile |
| `GET /auth/tutor-access-check` | Bearer token for signed-in flow | Free tutor access for the signed-in account |
| `POST /offense/identify` | JSON `query`, optional `language`, `filter_act` | Structured analysis and sources |
| `POST /offense/identify-voice` | Multipart `file`, optional `language`, `filter_act` | Analysis and optional audio URL |
| `GET /offense/law-map` | URL-encoded `query` or `act` and `section` | `count` and `mappings` |
| `POST /audio/transcribe` | Multipart `file` | Transcription and detected language |
| `POST /audio/synthesize` | JSON `text` and optional `language` | MP3 bytes |
| `GET /audio/synthesize` | URL-encoded `text` and `language` | MP3 bytes for supported playback URLs |
| `GET /audio/voices` | No body | Voice mapping and default language |
| `POST /tutor/explain` | JSON `query`, optional `language`, `include_audio` | Study mode, structured response, citations, optional audio URL |
| `POST /tutor/quiz/generate` | JSON `topic`, optional `language` | Quiz session, questions, and marks |
| `POST /tutor/quiz/grade` | JSON `session_id`, `answers: [{question_number, answer_text}]` | Saved attempt, aggregate score, and per-question results |
| `POST /tutor/quiz/grade-file` | Multipart `session_id`, `question_number`, `file` | Saved single-question result |
| `GET /tutor/quiz/history` | Bearer token | Attempt summaries |
| `POST /tutor/irac-coach` | JSON `question_text`, `student_answer`, optional `language` | IRAC grading and feedback |
| `POST /tutor/irac-coach-file` | Multipart `question_text`, optional `language`, `file` | Extraction and IRAC grading |

Use `GET /health` at the backend root for a connectivity check and `GET /openapi.json` for schema verification. Tutor routes accept any active signed-in account. For multipart requests, let the browser set the boundary. Normalize FastAPI error responses, including the array of validation issues returned with HTTP 422. Handle unauthorized or expired sessions, access-required responses, unavailable AI providers, stale quiz sessions, and offline connections with clear recovery actions.

## Integration, access, and privacy

- On HTTP 429, read the Retry-After header, preserve the draft, show the wait in seconds, and enable a manual retry when the wait expires. For HTTP 413, offer to replace the file with a smaller one. For HTTP 415, show the supported formats.

- Use a typed API client with a server-side `VAKALAT_API_BASE_URL` pointing at FastAPI, such as `http://127.0.0.1:8000` for development. Prefer a same-origin server-side proxy or explicit route handlers with a fixed upstream and supported route/method allowlist. Document local and deployed URL configuration. Keep Gemini, database, and JWT signing secrets in backend environment variables.
- Keep the actual JWT/session handling server-side for the web app. When using cookies, use HttpOnly, Secure in production, and an appropriate SameSite policy. Add origin or CSRF protection to state-changing cookie-authenticated routes, and enforce same-origin return destinations after sign-in. Keep FastAPI's authorization checks authoritative. Sign-out clears the web session and account-specific application state.
- Use `/auth/me` for profile and `/auth/tutor-access-check` for availability. Handle HTTP 401 by prompting sign-in, and HTTP 403 with the relevant account state. Preserve a safe return path and non-sensitive navigation context.
- Avoid persisting raw incidents, chats, recordings, or attachments in browser storage by default. Keep sensitive drafts in memory and avoid exposing them through query strings, analytics, previews, or server logs. Audit existing backend logging and document actual retention and processor behavior before writing the privacy page. Use HTTPS in deployment, apply request size limits for uploads, and render model text safely without executing model-provided HTML. Use “For legal information and study” framing. Keep source coverage and AI uncertainty visible where they help users interpret an answer.
- Make the server boundaries clear in the implementation. Gemini handles legal generation, grading, and handwriting OCR. ChromaDB retrieves statutory text using the configured embeddings. MCP exposes retrieval and mappings for the Tutor. Whisper transcribes speech and Edge-TTS synthesizes audio. Use the existing backend for these operations and configure model versions there.
- Use verifiable interface states for all actions. Prevent duplicate submissions during long grading requests. Canceling a browser request should stop the local wait and ignore late results. Describe it as backend cancellation only if the backend confirms it. Reserve retries that may create quiz sessions or attempts for user actions unless the API supports idempotency.

## Accessibility and polish

- Build semantic landmarks, a skip link, visible focus, keyboard-operable tabs and dialogs, accessible names for icon buttons, and live status announcements for long operations. Associate validation errors with their fields. Test at 360 px mobile width through wide desktop, including with enlarged text and the on-screen keyboard.
- Cover initial, loading, success, no-results, access-required, and failure states. Keep composer text during recoverable errors. Use skeletons for real layouts and progress indicators where progress is measurable. Preserve copy and source-viewing controls for long Hindi and Hinglish answers.
- Use lightweight images, responsive image sizes, and lazy loading below the fold. Keep marketing pages indexable with descriptive titles and share metadata. Keep private routes and sensitive data out of search metadata. Check for horizontal overflow, broken links, low contrast, and console errors.

## Delivery and verification

1. Build in working slices. Start with the app shell and API client, then finish the public incident and mapper flows, auth and access, the agentic Tutor, quiz and history, and the IRAC and voice flows. Polish the landing page and accessibility across all routes.
2. Verify the mapped tutor question “What replaced IPC Section 420? /summary” against the backend, then open a returned source and switch the same question to Study Points. Try an out-of-scope request and a Hindi or Hinglish request. Verify that the browser uses FastAPI and no provider credentials or MCP internals are exposed.
3. Verify incident text and voice flows, mapping success and no matches, audio playback, and microphone-denied fallback. Use fictional material for test requests.
4. Verify registration, login, sign-out, expired sessions, and access-required states. Generate a quiz, submit typed answers, check history, and upload a supported image or audio sample for one question. Run both typed and file IRAC flows. Confirm file grading and partial attempts show their actual score denominators.
5. Run the production build, type checks, lint, and relevant end-to-end checks. Inspect mobile and desktop layouts, tab navigation, and modal focus. Use clearly labeled fixtures for repeatable tests where needed. Keep fixtures out of live customer workflows.
6. Document the frontend and backend start commands, environment variables, index-ingestion steps, model and FFmpeg dependencies, and deployment configuration. List any integrations that could not be verified live and the specific dependency or environment reason. Deliver a usable web app with real workflows for each feature above.
