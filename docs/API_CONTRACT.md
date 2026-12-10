# API contract v2 (shared by frontend and backend)

> Status (2026-12-10): **implemented** — every endpoint below exists in `backend/app/main.py`
> and all but `GET /resumes/{id}` are used by the SkillQuest UI. The draft of 2026-12-07 was meant to be signed off by both
> developers on Dec 8; no sign-off is recorded in the repository. The section "As implemented —
> differences from the draft" at the end lists where the code is more specific than this text.
> History: Dec 7 resumes, follow-ups, AI error codes; Dec 8 modes, recommendations, `/meta`,
> `/progress`, XP, voice (`/transcriptions`, `input_type`). No HTTP change after Dec 8 (the AI v2
> changes of Dec 10 are prompt- and engine-internal).
> Design context: [`ARCHITECTURE.md`](ARCHITECTURE.md).

## Conventions

- Base path: the backend serves routes at `/…`; the frontend calls `/api/…` (Vite proxy strips `/api`).
- JSON, UTF-8, `snake_case` fields. Timestamps: ISO-8601 UTC with `Z`.
- IDs are integers. Enumerations are lower-case strings.
- **Backward compatibility:** v1 endpoints and fields keep working; new fields are additive.
  The request field stays `role` (its values are now IT professions) to avoid churn.
- Errors: `{"detail": "<human-readable message>", "code": "<MACHINE_CODE>"}`; 422 validation errors
  keep FastAPI's list format in `detail` plus `"code": "VALIDATION_ERROR"`. 429 adds
  `"retry_after_seconds": <int>`. Codes: [`ARCHITECTURE.md` §9](ARCHITECTURE.md#9-error-handling-contract-backend--frontend).
- `is_mock: true` on anything produced by the mock provider; the UI must show the mock badge.
- The frontend never hardcodes professions, levels or limits: it reads them from `GET /meta`.

## Shared types

```ts
type Lang = "en" | "ru";
type Level = "intern" | "junior";
type Mode = "training" | "simulation";
type Category = "behavioral" | "technical" | "situational" | "motivation";
type QuestionKind = "base" | "follow_up";
type QuestionSource = "resume" | "general" | "follow_up";
type InputType = "text" | "voice";
type Criterion = "relevance" | "structure" | "specificity";

interface Evaluation {
  relevance: 1|2|3|4|5; structure: 1|2|3|4|5; specificity: 1|2|3|4|5;
  average: number;            // 2 decimals
  feedback: string; improved_answer: string; top_fix: string;
  provider: string; is_mock: boolean;
}

interface Answer {
  id: number; question_id: number; text: string; input_type: InputType;
  created_at: string;
  evaluation: Evaluation | null;   // null while a SIMULATION session is in progress
}

interface Question {
  id: number; position: number;    // 1-based order including inserted follow-ups
  text: string; category: Category;
  kind: QuestionKind; parent_question_id: number | null;
  source: QuestionSource; project_ref: string | null;   // e.g. "Telegram bot (aiogram)"
  answer: Answer | null;
}

interface Recommendation { title: string; detail: string; question_ids: number[] }

interface Summary {
  answered: number; total_questions: number;
  averages: Record<Criterion, number>; overall: number;
  strongest_criterion: Criterion; weakest_criterion: Criterion;
  priority_fixes: string[];                   // v1, deterministic
  best_question_id: number | null; weakest_question_id: number | null;
  recommendations: Recommendation[];          // v2, max 3, from recommend(); [] if the call failed
  recommendations_is_mock: boolean;
}

interface Session {
  id: number; role: string; role_label: string; language: Lang; level: Level;
  mode: Mode; resume_id: number | null; max_follow_ups: number; follow_ups_used: number;
  status: "in_progress" | "finished"; provider: string; is_mock: boolean;
  created_at: string; finished_at: string | null;
  current_question_id: number | null;  // next unanswered question per the engine
  questions: Question[];
  summary: Summary | null;
}
```

## Endpoints

### `GET /health` (extended)
```json
{"status":"ok","llm_provider":"groq","is_mock":false,"llm_ready":true,
 "stt_provider":"groq","stt_ready":true,"stt_is_mock":false,"detail":null}
```
`llm_ready` is `false` when the key is missing **or still the `.env.example` placeholder**.

### `GET /meta` (new)
```json
{
  "professions": [
    {"id":"data_analyst","label":{"en":"Data Analyst","ru":"Аналитик данных"}},
    {"id":"frontend","label":{"en":"Frontend Developer","ru":"Frontend-разработчик"}},
    {"id":"python_developer","label":{"en":"Python Developer","ru":"Python-разработчик"}},
    {"id":"qa_engineer","label":{"en":"QA Engineer","ru":"QA-инженер"}}
  ],
  "levels": ["intern","junior"], "languages": ["en","ru"], "modes": ["training","simulation"],
  "limits": {"num_questions":{"min":6,"max":8,"default":7}, "max_follow_ups":3,
             "resume_max_mb":2, "resume_max_pages":4, "answer_max_chars":5000,
             "audio_max_seconds":120, "audio_max_mb":10}
}
```
The final profession list is a product decision; the frontend must render whatever `/meta` returns.

### `POST /resumes` (new) — `multipart/form-data`, field `file`, optional field `language`
`201` (implemented; `language` is echoed, detected from the text when not sent)
```json
{
  "id": 3, "created_at": "2026-12-09T10:00:00Z", "language": "en", "pages": 1, "char_count": 2140,
  "pii_found": ["email","phone","link"],
  "masked_preview": "… Contacts: [EMAIL], [PHONE], [LINK] … Projects: Telegram bot (aiogram, PostgreSQL) …",
  "profile": {
    "skills": ["Python","FastAPI","PostgreSQL","Git"],
    "projects": [{"name":"Telegram bot for a student club","stack":["Python","aiogram","PostgreSQL"],
                  "summary":"Bot for event registration","own_role":"sole developer"}],
    "experience_level_hint": "intern"
  },
  "provider": "groq", "is_mock": false
}
```
Errors: 413 `FILE_TOO_LARGE`, 415 `UNSUPPORTED_MEDIA_TYPE`, 422 `RESUME_NO_TEXT` / `RESUME_TOO_LONG`,
429/502/503 from the AI layer (profile extraction).

### `GET /resumes/{id}` → same body · `DELETE /resumes/{id}` → `204`
Sessions keep working after deletion (questions are already stored); `resume_id` becomes `null`.

### `POST /sessions` (extended)
Request:
```json
{"role":"python_developer","level":"intern","language":"ru","mode":"simulation",
 "num_questions":7,"resume_id":3}
```
`mode` defaults to `"training"`; `resume_id` optional (no resume → general questions for the
profession). Response `201`: `Session` with the base questions, `current_question_id` = first.
Errors: 404 `NOT_FOUND` (resume), 422, 429, 502, 503.

### `GET /sessions` (extended list item)
```json
[{"id":12,"role":"python_developer","role_label":"Python Developer","language":"en",
  "level":"intern","mode":"training","status":"finished","provider":"groq","is_mock":false,
  "created_at":"…","finished_at":"…","answered":7,"total_questions":9,"overall":3.62,
  "used_resume":true}]
```

### `GET /sessions/{id}` → `Session`
In a **simulation** session that is `in_progress`, every `answer.evaluation` is `null` and
`summary` is `null` — on every endpoint (the answer response, `GET /sessions/{id}`, `GET /sessions`).
Evaluations are computed and stored at answer time (the follow-up decision needs them) but never
serialised until `finish`. Note: an inserted follow-up implies that the weakest score was ≤ 3; this
is how a real interviewer behaves and is accepted.

### `POST /questions/{id}/answers` (extended response)
Request: `{"text": "…", "input_type": "text"}` (`input_type` optional, default `"text"`).

**Change of 2026-12-07 (proposed by backend, justification in DECISIONS D9 — needs the frontend
developer's OK):** the response is a *flat superset* of the v1 `AnswerOut` instead of the nested
`answer` object below, because the v1 UI (design frozen for this step) reads `evaluation` at the
top level and the contract's backward-compatibility rule forbids breaking it:
```json
{ "id": 40, "question_id": 101, "text": "…", "created_at": "…",
  "evaluation": { "relevance": 2, "...": "..." },
  "follow_up": { "id": 108, "position": 3, "kind": "follow_up", "parent_question_id": 101,
                 "source": "follow_up", "project_ref": "Campus Events Bot", "text": "…",
                 "category": "technical", "answer": null },
  "next_question_id": 108,
  "progress": {"answered": 2, "total_questions": 8, "follow_ups_used": 1} }
```
`next_question_id` = first unanswered question after the answered one (an inserted follow-up is
next), wrapping around to skipped questions; `null` when all are answered. `input_type`
(`"text"` | `"voice"`) is returned at the top level and in `Answer` (implemented Dec 8). Original
draft (superseded):
```json
{
  "answer": { "id": 40, "question_id": 101, "text": "…", "input_type": "voice",
              "created_at": "…", "evaluation": { "relevance": 3, "...": "..." } },
  "follow_up": { "id": 108, "position": 3, "text": "Which index did you add and how did you measure the speed-up?",
                 "category": "technical", "kind": "follow_up", "parent_question_id": 101,
                 "source": "follow_up", "project_ref": "Telegram bot (aiogram)", "answer": null },
  "next_question_id": 108,
  "progress": {"answered": 2, "total_questions": 8, "follow_ups_used": 1}
}
```
- `evaluation` is `null` in simulation mode; `follow_up` is `null` when none was inserted;
  `next_question_id` is `null` when every question is answered.
- Positions of later questions shift by one when a follow-up is inserted — the frontend re-reads
  `GET /sessions/{id}` or re-sorts by `position`.
- Errors: 404, 409 `SESSION_FINISHED`, 409 `REANSWER_NOT_ALLOWED` (simulation), 422, 429, 502, 503.

### `POST /transcriptions` (new) — `multipart/form-data`: `file` (audio), `language` (`en|ru`), optional `question_id`
`200`: `{"text":"…","language":"ru","duration_seconds":42.5,"provider":"groq","is_mock":false}`
Accepted types (codec parameters ignored): `audio/webm`, `audio/ogg`, `audio/mpeg`, `audio/mp4`,
`audio/m4a`, `audio/wav`, `audio/flac`. `question_id` makes the question text Whisper's prompt.
Errors: 413 `FILE_TOO_LARGE` (> 10 MB) or `AUDIO_TOO_LONG` (> 120 s, measured by the provider),
415 `UNSUPPORTED_MEDIA_TYPE`, 422 `EMPTY_AUDIO` / `NO_SPEECH` (only silence recognised) /
`VALIDATION_ERROR` (language), 429 `AI_RATE_LIMITED`, 502, 503 `AI_NOT_CONFIGURED`, 504.
Nothing is stored; the client submits the (possibly edited) text via the answers endpoint.
(Implemented Dec 8: the draft said 413 for > 25 MB; the server limit is 10 MB, Groq's is 25 MB.)

### `POST /sessions/{id}/finish` (extended)
Returns `Session` with `summary` (including `recommendations`). In simulation mode all
evaluations become visible. Idempotent. Errors: 400 `NOTHING_ANSWERED`, 404.
If `recommend()` fails, the session still finishes: `recommendations: []` (the deterministic
`priority_fixes` remain), and the failure is logged.

### `GET /progress?role=&language=&mode=` (new; all filters optional)
```json
{
  "points": [
    {"session_id":9,"finished_at":"2026-12-09T15:00:00Z","role":"python_developer","mode":"training",
     "overall":2.9,"relevance":3.4,"structure":2.6,"specificity":2.7,"is_mock":false}
  ],
  "latest_vs_first": {"overall": 0.7, "relevance": 0.4, "structure": 1.1, "specificity": 0.6},
  "player": {"level": 2, "xp": 250, "xp_in_level": 50, "xp_per_level": 200,
             "xp_per_mode": {"training": 50, "simulation": 100},
             "counted_sessions": 3, "excluded_mock_sessions": 0}
}
```
Only finished, non-mock sessions, ordered by `finished_at`. `latest_vs_first` is `null` with fewer
than two points. Sessions graded by the mock provider are left out of `points` and give no XP
(changed 2026-12-08; earlier draft: "included but flagged"). `player` ignores the filters: it is
the whole history. `level = 1 + xp // xp_per_level`; each session counts once.

## Working in parallel

1. Day 1 the backend lands Pydantic schemas and endpoints wired to the **mock** provider, so every
   shape above is live at `http://127.0.0.1:8000/docs` before real AI work starts.
2. The frontend develops against `LLM_PROVIDER=mock` (no key, no quota use).
3. Example payloads are kept in sync with tests: a backend contract test asserts each response
   validates against the schema used in this document.
4. Any contract change: edit this file in the same PR as the code, and tag the other developer.

## As implemented — differences from the draft (checked against the code 2026-12-10)
- **Professions** (`/meta`, `POST /sessions`): `data_analyst`, `frontend`, `python_developer`,
  `qa_engineer`; labels in en/ru. The v1 role `marketing_intern` is not accepted for new sessions
  (422) but old sessions with it are returned with their label (DECISIONS D16). `limits.max_follow_ups` comes from env
  `MAX_FOLLOW_UPS` (0–3; default 3; v1 sessions have 0).
- **Timestamps** are returned without a trailing `Z` (SQLite drops the timezone); they are UTC and
  the UI appends `Z` when missing (`frontend/src/lib.js`).
- **Answer response:** the flat form is implemented; the current UI reads only `follow_up` and
  `next_question_id` and then re-reads `GET /sessions/{id}`. Status `201`. `evaluations_hidden`
  is on `Session` (true during an unfinished simulation).
- **Errors not listed per endpoint above:** every endpoint that calls the AI (`POST /resumes`,
  `POST /sessions`, `POST /questions/{id}/answers`, `POST /sessions/{id}/finish`) can also return
  504 `AI_TIMEOUT`. `GET`/`DELETE /resumes/{id}` return 404 `NOT_FOUND`.
- **Resumes:** 415 also for a non-`.pdf` name, missing `%PDF-` header, encrypted or unreadable PDF;
  `RESUME_TOO_LONG` = more than 4 pages (long text is cut to 6000 characters, not rejected);
  `RESUME_NO_TEXT` = fewer than 100 extracted characters; `masked_preview` is the first 600
  characters; `experience_level_hint` may be `"unknown"`; an invalid `language` falls back to detection.
- **Transcriptions:** also accepts `video/webm`, `audio/mp3`, `audio/x-m4a`, `audio/x-wav`,
  `audio/wave`; server limit 10 MB; `EMPTY_AUDIO` below 200 bytes; `AUDIO_TOO_LONG` above 125 s and
  only when the provider reports a duration (never with the mock); an unknown `question_id` is ignored.
- **`GET /progress`:** filters are not validated (unknown value → empty `points`); mock sessions
  are excluded, so `is_mock` is always false; the UI calls it without filters.
- **`GET /sessions`:** newest first; `used_resume` is derived from questions with
  `source: "resume"`, so it stays true after the resume is deleted.
- **Client-only codes** (never sent by the server): `NETWORK_ERROR`, `HTTP_<status>`, and the
  voice codes `MIC_DENIED`, `MIC_NOT_FOUND`, `MIC_BUSY`, `MIC_FAILED`, `VOICE_UNSUPPORTED`,
  `VOICE_INSECURE`, `TOO_SHORT`, client-side `NO_SPEECH`.
- **Contract tests:** there is no schema-driven contract test; endpoint shapes are checked by the
  API tests in `backend/tests/`.
