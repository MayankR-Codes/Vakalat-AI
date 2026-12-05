# 📱 Vakalat AI — Flutter Integration Guide

> **Target Audience:** Flutter Mobile Developers integrating the **Vakalat AI Python FastAPI Backend** (Phase 1 & Phase 2).  
> **Interactive API Docs:** Start the backend and open `http://<SERVER_IP>:8000/docs` (Swagger UI) or `http://<SERVER_IP>:8000/openapi.json`.

---

## 1. Prerequisites & Recommended Flutter Packages

Add these packages to your `pubspec.yaml`:

```yaml
dependencies:
  dio: ^5.7.0                   # HTTP client with multipart upload & JWT interceptor
  flutter_secure_storage: ^9.2.2 # Store JWT access_token securely
  record: ^5.1.2                # Record voice (.m4a) on Android & iOS
  just_audio: ^0.9.40           # Stream & play MP3 audio_url responses
  image_picker: ^1.1.2          # Capture/pick handwritten answer photos
  path_provider: ^2.1.4         # Temporary path for audio recordings
```

### Mobile Permissions
- **Android (`android/app/src/main/AndroidManifest.xml`):**
  ```xml
  <uses-permission android:name="android.permission.INTERNET" />
  <uses-permission android:name="android.permission.RECORD_AUDIO" />
  <uses-permission android:name="android.permission.CAMERA" />
  ```
- **iOS (`ios/Runner/Info.plist`):** Add `NSMicrophoneUsageDescription`, `NSCameraUsageDescription`, and `NSPhotoLibraryUsageDescription`.

---

## 2. Base URL & Environment Setup

| Environment | `baseUrl` |
|-------------|-----------|
| **Android Emulator** (Backend on same PC) | `http://10.0.2.2:8000` |
| **iOS Simulator** (Backend on same Mac) | `http://127.0.0.1:8000` |
| **Physical Phone** (Same Wi-Fi as PC) | `http://<YOUR_PC_LAN_IP>:8000` |
| **Production Hosted Server** | `https://api.yourdomain.com` |

> **Tip:** Run the backend with `--host 0.0.0.0 --port 8000` so physical devices on your Wi-Fi can reach it.

---

## 3. API Client Setup (`ApiClient` with JWT Interceptor)

```dart
import 'package:dio/dio.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';

class ApiClient {
  static const String baseUrl = 'http://10.0.2.2:8000'; // Change per environment
  final Dio dio;
  final FlutterSecureStorage _storage = const FlutterSecureStorage();

  ApiClient()
      : dio = Dio(BaseOptions(
          baseUrl: baseUrl,
          connectTimeout: const Duration(seconds: 15),
          receiveTimeout: const Duration(seconds: 60),
        )) {
    dio.interceptors.add(InterceptorsWrapper(
      onRequest: (options, handler) async {
        final token = await _storage.read(key: 'access_token');
        if (token != null && token.isNotEmpty) {
          options.headers['Authorization'] = 'Bearer $token';
        }
        return handler.next(options);
      },
    ));
  }

  Future<void> saveToken(String token) =>
      _storage.write(key: 'access_token', value: token);

  Future<void> clearToken() => _storage.delete(key: 'access_token');
}
```

> **Note on `FREE_TESTING_MODE`:** While developing, if the backend has `FREE_TESTING_MODE=true` (default), Phase 2 endpoints work even without a JWT token (using a demo account). Before production release, the backend will set `FREE_TESTING_MODE=false` and require both JWT (`401`) and active subscription (`402`).

---

## 4. Supported Languages

All AI & Audio endpoints accept these exact `language` codes:

| Code | Language | Edge-TTS Voice |
|------|----------|----------------|
| `"en"` | English | `en-IN-NeerjaNeural` |
| `"hi"` | Hindi (Devanagari) | `hi-IN-SwaraNeural` |
| `"hinglish"` | Hinglish (Roman Hindi + English) | `en-IN-NeerjaExpressiveNeural` |

*(For voice upload on `/offense/identify-voice`, omit `language` to let the backend auto-detect English, Hindi, or Hinglish from the audio.)*

---

## 5. Step-by-Step Feature Integration

### Step A — System Health Check
- **`GET /health`**
  - **Response:** `{"status": "healthy", "service": "Vakalat AI Backend", "version": "1.0.0"}`
  - Call on app splash screen to confirm server connectivity.

---

### Step B — Authentication & Subscription Paywall

| Action | Method & Endpoint | Body |
|--------|-------------------|------|
| **Register** | `POST /api/v1/auth/register` | `{"email": "...", "full_name": "...", "password": "..."}` |
| **Login** | `POST /api/v1/auth/login` | `{"email": "...", "password": "..."}` |
| **Profile** | `GET /api/v1/auth/me` | *(Bearer token)* |
| **Activate Plan** | `POST /api/v1/auth/subscribe` | `{"plan": "monthly"}` or `{"plan": "yearly"}` |
| **Check Paywall** | `GET /api/v1/auth/tutor-access-check` | *(Bearer token)* |

**Login/Register Response (`TokenResponse`):**
```json
{
  "access_token": "eyJhbGciOi...",
  "token_type": "bearer",
  "user": {
    "id": 1,
    "email": "student@vakalat.ai",
    "full_name": "Mayank",
    "is_active": true,
    "is_subscribed": true,
    "subscription_plan": "monthly",
    "subscription_expires_at": "2027-01-04T10:00:00Z",
    "created_at": "2026-12-05T10:00:00Z"
  }
}
```
- **Error Handling:**
  - `401 Unauthorized` → Redirect user to Login screen.
  - `402 Payment Required` → Open Subscription / Paywall screen.

---

### Step C — Phase 1: Offense Identifier (Free Tier)

#### 1. Text Incident Analysis — `POST /api/v1/offense/identify`
```json
// Request
{
  "query": "Mere bhai ke saath UPI pe 15000 ka fraud hua hai",
  "language": "hinglish",
  "filter_act": null
}
```

```json
// Response (OffenseIdentifyResponse)
{
  "primary_offense": "Cheating and dishonestly inducing delivery of property",
  "primary_act": "Bharatiya Nyaya Sanhita (BNS), 2023",
  "sections": [
    {
      "section_number": "Section 318",
      "section_title": "Cheating",
      "punishment": "Imprisonment up to 7 years and fine",
      "is_bailable": false,
      "is_cognizable": true,
      "old_equivalent": "IPC Section 420"
    }
  ],
  "plain_explanation": "...",
  "recommended_action": "...",
  "confidence_score": 0.92,
  "source_citations": ["BNS (Pages 82,83)"],
  "citation_details": [
    {
      "label": "BNS (Pages 82,83)",
      "act_name": "BNS",
      "pages": "82,83",
      "excerpt": "Exact bare-act paragraph retrieved from PDF..."
    }
  ],
  "audio_url": null
}
```

> **Out-of-Scope Handling:** If the user enters a non-legal query (e.g., `"what is rag"`), the API returns `primary_act: "None"`, `sections: []`, `confidence_score: 0.0`, and `citation_details: []`. In Flutter, hide the bail badges, citations, and audio button when `primary_act == "None"`, and show `plain_explanation` as an info/warning banner.

#### 2. Voice Incident Analysis — `POST /api/v1/offense/identify-voice`
Send `multipart/form-data`:
- `file`: `.m4a` / `.aac` / `.wav` / `.mp3` recording
- `language` *(optional)*: `"en"`, `"hi"`, `"hinglish"` (omit to auto-detect)
- `filter_act` *(optional)*: e.g. `"BNS"`

```dart
final formData = FormData.fromMap({
  'file': await MultipartFile.fromFile(audioPath, filename: 'incident.m4a'),
});
final res = await api.dio.post('/api/v1/offense/identify-voice', data: formData);
// Play response audio:
final audioFullUrl = '${ApiClient.baseUrl}${res.data['audio_url']}';
await audioPlayer.setUrl(audioFullUrl);
await audioPlayer.play();
```

#### 3. Verified Citation Modal (Recommended UI)
Render `citation_details` as clickable `Chip` widgets showing `c['label']`. When tapped, open a `showModalBottomSheet` displaying:
- `c['act_name']` and `PDF Page(s): ${c['pages']}`
- Full bare-act text: `c['excerpt']`

#### 4. Old Law ↔ New Law Converter — `GET /api/v1/offense/law-map`
- Query params: `?query=IPC 420` or `?act=BNS&section=304`
- Returns bidirectional mappings (`IPC / CrPC / IEA ↔ BNS / BNSS / BNSA`).

---

### Step D — Audio Utilities (Standalone STT & TTS)

| Endpoint | Purpose | Request | Response |
|----------|---------|---------|----------|
| `POST /api/v1/audio/transcribe` | Voice → Text | `multipart/form-data` (`file`) | `{"text": "...", "detected_language": "hi"}` |
| `POST /api/v1/audio/synthesize` | Text → MP3 | `{"text": "...", "language": "en"}` | Raw `audio/mpeg` bytes |
| `GET /api/v1/audio/synthesize` | Streamable MP3 URL | `?text=...&language=hi` | Direct `audio/mpeg` stream |
| `GET /api/v1/audio/voices` | Supported voices | — | `{"voices": {...}, "default_language": "en"}` |

---

### Step E — Phase 2: Law Tutor & Tag Search (`POST /api/v1/tutor/explain`)

Supports **tag modifiers** appended to `query`:
- No tag (or `\full`) → `full_explanation` (paragraph) + `keywords` + `official_quotes` + `punishment_and_bail` + `real_world_example`
- `\summary` → `summary` only
- `\points` → `points` (bullet list) only
- `\quotes` → `official_quotes` only
- `\example` → `real_world_example` only
- `\punishment` → `punishment_and_bail` only

```json
// Request
{
  "query": "Explain IPC 420 \\points",
  "language": "en",
  "include_audio": true
}
```

Key response fields to display in Flutter:
- `mode`: `"full"`, `"summary"`, `"points"`, `"quotes"`, `"example"`, `"punishment"`, or `"out_of_scope"`
- `new_law_section` & `old_law_equivalent`: Display side-by-side (e.g., `BNS Section 318(4)` ↔ `IPC Section 420`)
- `citation_details`: Clickable verified bare-act chips
- `audio_url`: Prefix with `ApiClient.baseUrl` and pass to `just_audio`

---

### Step F — Phase 2: 50-Mark Quiz & Strict IRAC Coach

#### 1. Generate 5-Question Quiz (10 Marks Each = 50 Marks)
- **`POST /api/v1/tutor/quiz/generate`**
  ```json
  // Request
  { "topic": "BNS Section 304 Snatching", "language": "en" }
  ```
  - Returns `session_id`, `topic`, `act_name`, `total_max_marks` (`50.0`), and `questions` (5 items numbered 1–5).
  - Returns `400 Bad Request` if `topic` is not related to Indian law.

#### 2. Grade Typed Text Answers
- **`POST /api/v1/tutor/quiz/grade`**
  ```json
  // Request
  {
    "session_id": 1,
    "answers": [
      { "question_number": 1, "answer_text": "ISSUE: ... RULE: ... APPLICATION: ... CONCLUSION: ..." }
    ]
  }
  ```

#### 3. Grade Voice Recording or Handwritten Photo (OCR)
- **`POST /api/v1/tutor/quiz/grade-file`** (`multipart/form-data`)
  - Fields: `session_id` (int), `question_number` (1–5), `file` (`.jpg`/`.png`/`.webp` OR `.m4a`/`.mp3`/`.wav`)

#### 4. Standalone IRAC Answer Coach (Any Custom Question)
- **Text:** `POST /api/v1/tutor/irac-coach`
  ```json
  {
    "question_text": "A snatches B's gold chain on a street. Discuss liability.",
    "student_answer": "...",
    "language": "en"
  }
  ```
- **Photo OCR / Audio:** `POST /api/v1/tutor/irac-coach-file` (`multipart/form-data`: `question_text`, `language`, `file`)

**IRAC Grade Response (`QuestionGradeResult`):**
```json
{
  "question_number": 1,
  "input_mode": "image",
  "extracted_answer": "Transcribed text from handwritten photo...",
  "score": 7.5,
  "max_marks": 10.0,
  "feedback": "Senior Judge verdict...",
  "irac_breakdown": {
    "issue":       { "score": 1.5, "max_score": 2.0, "critique": "..." },
    "rule":        { "score": 2.5, "max_score": 3.0, "critique": "..." },
    "application": { "score": 2.5, "max_score": 3.5, "critique": "..." },
    "conclusion":  { "score": 1.0, "max_score": 1.5, "critique": "..." }
  },
  "missing_elements": ["Did not mention BNSS Schedule I bail status"],
  "improvement_advice": "Cite BNS Section 304(1) & (2) explicitly...",
  "model_answer": "ISSUE: ... | RULE: ... | APPLICATION: ... | CONCLUSION: ..."
}
```

#### 5. Student Score History
- **`GET /api/v1/tutor/quiz/history`** → Returns list of past `QuizHistoryItem` (`attempt_id`, `session_id`, `topic`, `total_score`, `max_score`, `percentage`, `created_at`).

---

## 6. Flutter Integration Checklist

- [ ] Configure `ApiClient` with JWT interceptor (`Authorization: Bearer <token>`).
- [ ] Handle `401` (login required) and `402` (subscription required).
- [ ] Build **Offense Screen** (text input + mic recording, bail/cognizable badges, `old_equivalent` badge, TTS player, clickable `citation_details` modal).
- [ ] Build **Law Mapper Screen** (`GET /api/v1/offense/law-map`).
- [ ] Build **Law Tutor Screen** (tag chips `\summary`, `\points`, `\quotes`, `\example`, `\punishment`, side-by-side `new_law_section` ↔ `old_law_equivalent`, TTS player, clickable `citation_details` modal).
- [ ] Build **Quiz & IRAC Coach Screen** (5 questions × 10 marks, text/audio/camera photo upload, 4-pillar IRAC scorecard UI, history list).
