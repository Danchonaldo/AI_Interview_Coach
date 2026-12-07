# API contract v2 (shared by frontend and backend)

> Status: **draft for review, 2026-12-07** — to be **agreed by both developers on Dec 8 before
> parallel implementation starts** (change this line to "agreed <date>, <names>").
> Owner: backend/AI developer. After agreement every change is a PR that edits code and this file
> together and is approved by the other developer.
> Implemented so far (Dec 7): `GET /health` with `llm_provider: "groq"`; the AI error codes
> (429 `Retry-After`, 502, 503, 504); `code` on every error (`NOT_FOUND`, `SESSION_FINISHED`,
> `NOTHING_ANSWERED`, `VALIDATION_ERROR`, resume codes); `POST/GET/DELETE /resumes`;
> `POST /sessions` with `resume_id`; `Question.kind/parent_question_id/source/project_ref`;
> `Session.resume_id/max_follow_ups/follow_ups_used/current_question_id`; the answer response
> (see the **change of 2026-12-07** below). Dec 8: `mode` (training | simulation) with hidden
> evaluations and 409 `REANSWER_NOT_ALLOWED`, `Summary.recommendations` /
> `recommendations_is_mock`, list item `mode` / `is_mock` / `used_resume`, plus the additive
> `Session.evaluations_hidden: boolean` (true while a simulation is in progress, so the UI knows
> why `evaluation` is null). Not implemented yet: `input_type`, `/meta`, `/transcriptions`,
> `/progress`, `stt_*` in `/health`.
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
 "stt_provider":"groq","stt_ready":true,"detail":null}
```
`llm_ready` is `false` when the key is missing **or still the `.env.example` placeholder**.

### `GET /meta` (new)
```json
{
  "professions": [
    {"id":"python_backend","label":{"en":"Python Backend Developer","ru":"Python Backend-разработчик"}},
    {"id":"frontend","label":{"en":"Frontend Developer","ru":"Frontend-разработчик"}},
    {"id":"data_analyst","label":{"en":"Data Analyst","ru":"Аналитик данных"}},
    {"id":"qa_engineer","label":{"en":"QA Engineer","ru":"QA-инженер"}}
  ],
  "levels": ["intern","junior"], "languages": ["en","ru"], "modes": ["training","simulation"],
  "limits": {"num_questions":{"min":6,"max":8,"default":7}, "max_follow_ups":3,
             "resume_max_mb":2, "resume_max_pages":4, "answer_max_chars":5000,
             "audio_max_seconds":120}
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
{"role":"python_backend","level":"intern","language":"ru","mode":"simulation",
 "num_questions":7,"resume_id":3}
```
`mode` defaults to `"training"`; `resume_id` optional (no resume → general questions for the
profession). Response `201`: `Session` with the base questions, `current_question_id` = first.
Errors: 404 `NOT_FOUND` (resume), 422, 429, 502, 503.

### `GET /sessions` (extended list item)
```json
[{"id":12,"role":"python_backend","role_label":"Python Backend Developer","language":"en",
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
next), wrapping around to skipped questions; `null` when all are answered. `input_type` will be
added at the top level with voice. Original draft (superseded):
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

### `POST /transcriptions` (new) — `multipart/form-data`: `file` (audio), `language` (`en|ru`)
`200`: `{"text":"…","language":"ru","duration_seconds":42.5,"provider":"groq","is_mock":false}`
Accepted types: `audio/webm`, `audio/ogg`, `audio/mpeg`, `audio/mp4`, `audio/wav`, `audio/flac`.
Errors: 413 `FILE_TOO_LARGE` (> 120 s or > 25 MB), 415, 422 (empty audio), 429, 502, 503.
Nothing is stored; the client submits the (possibly edited) text via the answers endpoint.

### `POST /sessions/{id}/finish` (extended)
Returns `Session` with `summary` (including `recommendations`). In simulation mode all
evaluations become visible. Idempotent. Errors: 400 `NOTHING_ANSWERED`, 404.
If `recommend()` fails, the session still finishes: `recommendations: []` (the deterministic
`priority_fixes` remain), and the failure is logged.

### `GET /progress?role=&language=&mode=` (new; all filters optional)
```json
{
  "points": [
    {"session_id":9,"finished_at":"2026-12-09T15:00:00Z","role":"python_backend","mode":"training",
     "overall":2.9,"relevance":3.4,"structure":2.6,"specificity":2.7,"is_mock":false}
  ],
  "latest_vs_first": {"overall": 0.7, "relevance": 0.4, "structure": 1.1, "specificity": 0.6}
}
```
Only finished sessions, ordered by `finished_at`. `latest_vs_first` is `null` with fewer than two
points. Mock sessions are included but flagged (the chart should mark or filter them).

## Working in parallel

1. Day 1 the backend lands Pydantic schemas and endpoints wired to the **mock** provider, so every
   shape above is live at `http://127.0.0.1:8000/docs` before real AI work starts.
2. The frontend develops against `LLM_PROVIDER=mock` (no key, no quota use).
3. Example payloads are kept in sync with tests: a backend contract test asserts each response
   validates against the schema used in this document.
4. Any contract change: edit this file in the same PR as the code, and tag the other developer.
