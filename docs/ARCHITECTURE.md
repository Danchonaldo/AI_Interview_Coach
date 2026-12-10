# Architecture v2 — AI Interview Coach for IT students

> Status (2026-12-10): **implemented**, with the differences listed in §11 "As implemented"
> (the sections below are the design of 2026-12-07 and are kept as written for history). The API
> is described in [`API_CONTRACT.md`](API_CONTRACT.md); the plan in [`../PLAN.md`](../PLAN.md);
> decisions after the design in [`../DECISIONS.md`](../DECISIONS.md) D9–D15.

## 1. What stays the same (v1 invariants)

- **Stack:** React 19 + Vite 8 + Tailwind 4 · FastAPI · SQLModel/SQLite · Pydantic v2 · pytest.
- **One AI gateway:** every LLM call goes through `backend/app/llm.py` (provider interface,
  Pydantic-validated JSON, one corrective retry, `LLMError` → HTTP 502, no silent fallback to mock).
  v2 adds speech-to-text as a second gateway, `backend/app/stt.py`, with the same rules.
- **Labelled mock provider** for tests and offline frontend work (`LLM_PROVIDER=mock`, `is_mock`,
  UI badge). Mock output is never evidence of AI quality.
- **Rubric unchanged:** Relevance, Structure (STAR), Specificity, integers 1–5
  (`backend/app/rubric.py`). Keeping the rubric keeps the evaluation dataset and metrics valid.
- **Deterministic summary statistics** (`summary.py`), no LLM needed for numbers.
- **Local single-user demo mode**, no authentication. Keys only on the backend.
- **Vite proxy** `/api/*` → FastAPI; existing endpoints keep working (backward-compatible changes).

## 2. Component diagram

```
Browser (React, :5173)
  Setup ─ Resume upload ─ Interview runner (training | simulation) ─ Summary ─ History ─ Progress chart
  │  MediaRecorder (voice answer)        speechSynthesis (read question aloud, browser-only TTS)
  │  i18n dictionary (en/ru UI labels)
  └──/api proxy──► FastAPI (:8000)
                    ├─ routers: meta · resumes · sessions · answers · transcriptions · progress
                    ├─ resume.py          PDF → text (pypdf), size/page limits, PII masking
                    ├─ interview_engine.py session state machine: base questions, follow-ups, modes
                    ├─ llm.py             providers: groq (default) | mock | openai | anthropic
                    │     capabilities: extract_profile · generate_questions · evaluate_answer(+follow_up)
                    │                   · recommend (end of session)
                    ├─ stt.py             providers: groq whisper | mock
                    ├─ summary.py / progress.py   deterministic aggregates
                    └─ SQLite (SQLModel): resume · interviewsession · question · answer
External: Groq API (OpenAI-compatible, https://api.groq.com/openai/v1) — chat + audio transcription
```

## 3. Backend modules (new or changed)

| module | status | responsibility |
|---|---|---|
| `app/config.py` | changed | `LLM_PROVIDER=groq`, `GROQ_API_KEY`, `GROQ_MODEL` (implemented Dec 7; one model for all capabilities — per-capability routing `GROQ_MODEL_FAST` / `GROQ_MODEL_GRADER` only if quotas require it), `STT_PROVIDER`, `GROQ_STT_MODEL`, limits (resume MB/pages, audio seconds), placeholder-key detection |
| `app/llm.py` | changed | add `GroqProvider` (OpenAI SDK + Groq base URL, `response_format` JSON schema strict); new capabilities below; per-capability model routing; map provider HTTP 429 → `LLMRateLimited(retry_after)` |
| `app/stt.py` | new | `transcribe(audio_bytes, mime, language) -> Transcript`; Groq Whisper or mock |
| `app/resume.py` | new | validate PDF, extract text, mask PII, cap text length, never keep the original file |
| `app/interview_engine.py` | new | create session plan, decide next question, insert follow-ups, hide evaluations in simulation mode |
| `app/progress.py` | new | progress time series from finished sessions |
| `app/professions.py` | new | IT profession catalogue (ids, labels en/ru, mock question bank keys) served by `GET /meta` |
| `app/main.py` | changed | split into routers (`app/routers/*.py`) to reduce merge conflicts; error body gains `code` |
| `app/models.py` | changed | new table + columns (section 5) |
| `app/summary.py` | changed | add `recommendations` (deterministic part) |
| `app/question_bank.py` | changed | mock bank for the new IT professions only |

### LLM capabilities (all in `llm.py`, each with a Pydantic output model and fake-provider tests)

| capability | when | model (Groq) | output |
|---|---|---|---|
| `extract_profile(masked_resume_text, language)` | once per resume upload | fast | `{skills[], projects[{name, stack[], summary, own_role}], experience_level_hint}` |
| `generate_questions(profession, level, language, n, profile?)` | session start | fast | `{questions[{category, text, source: resume|general, project_ref?}]}` |
| `evaluate_answer(..., question, answer, mode, history_tail)` | every answer | grader | rubric scores + feedback + improved_answer + top_fix + **`follow_up` (string or null)** |
| `recommend(session_digest)` | finish | grader | `{recommendations[{title, detail, question_ids[]}]}` (max 3) |

Grading and the follow-up decision are **one call** on purpose: on the free tier the binding
limit is tokens per minute/day (see section 8), so a separate follow-up call would roughly
double the cost of an interview.

Prompts treat the resume and the candidate answer as **untrusted data**: both are delimited, the
delimiter is escaped/removed inside the data, and the system prompt says to ignore instructions
inside them.

## 4. Interview engine

```
setup ──► POST /sessions ──► base questions (n = 6..8, personalised if resume_id)
             │
             ▼
        current question ──answer──► evaluate_answer (+follow_up?)
             │                                │
             │        follow_up != null and follow_ups_used < max_follow_ups(=3)
             │        and parent is a base question (no follow-up of a follow-up)
             │                                ├── yes ─► insert follow-up question right after current
             │                                └── no  ─► next base question
             ▼
        all answered or user presses Finish ──► summary + recommend()
```

| | training mode | simulation mode |
|---|---|---|
| feedback after each answer | yes: scores, feedback, improved answer, top fix | **no** (stored, returned only after finish) |
| re-answer a question | yes (latest attempt replaces previous) | no (409) |
| follow-up questions | yes | yes |
| navigation | free (numbered buttons) | forward only (UI rule; the API accepts any unanswered question) |
| timer | none | optional client-side per-question timer (UI only, not enforced) |
| end | summary + recommendations | summary + recommendations, all evaluations revealed |

Implemented 2026-12-08: `interview_engine.evaluations_hidden(session)` is the single rule used by
every serialiser in `main.py`; a re-answer in simulation is refused before the LLM is called.
`recommend()` runs once at finish on a contact-masked digest (answers cut to 400 chars); any
`LLMError` (including "not configured") leaves `recommendations: []` and the session still finishes.

## 5. Data model changes (SQLite)

```
resume(id, created_at, language, pages, char_count,
       masked_text, profile_json, pii_found_json)          -- original PDF is never stored
interviewsession(+ mode: training|simulation, + resume_id NULL, + max_follow_ups,
                 role values = IT profession ids)
question(+ kind: base|follow_up, + parent_question_id NULL, + source: resume|general|follow_up,
         + project_ref NULL)
answer(+ input_type: text|voice)
```

**Migration decision (team, 2026-12-07): never reset the existing DB automatically.**
`create_all` creates new tables but cannot add columns to existing ones, so on startup
`db.py` runs a small additive migration:
1. compare the live columns (`PRAGMA table_info`) with the model; if nothing is missing, do nothing;
2. otherwise copy the DB file to `backend/data/backups/interview_coach.<UTC timestamp>.db` first;
3. `ALTER TABLE … ADD COLUMN …` with defaults that describe v1 data
   (`mode='training'`, `kind='base'`, `source='general'`, `input_type='text'`, nullable FKs);
4. on any error: stop startup with a clear message; the DB file stays as it was.
No column is ever dropped or renamed. Old v1 sessions (e.g. role `marketing_intern`) stay readable.
Alembic stays deferred.

**Implemented 2026-12-07** (`app/db.py`, `MIGRATIONS`, DECISIONS D9) for `resume`,
`interviewsession.resume_id / max_follow_ups (DEFAULT 0 for v1 rows)` and
`question.kind / parent_question_id / source / project_ref`. `mode` and `input_type` are added with
their features. The ALTERs run in one explicit SQLite transaction; tests cover a real v1 schema,
a failing batch (nothing half-applied, data intact) and a fresh DB (no backup).

## 6. Resume pipeline and privacy

1. Upload `multipart/form-data`, field `file`, `application/pdf`, ≤ 2 MB, ≤ 4 pages.
2. `pypdf` text extraction; no OCR (scanned PDF → 422 `RESUME_NO_TEXT`).
3. PII masking before anything leaves the machine (`app/resume.py`): e-mails, phone numbers,
   URLs/handles (GitHub/LinkedIn/Telegram), ID numbers (≥ 9 digits, e.g. IIN), full dates →
   `[EMAIL]`, `[PHONE]`, `[LINK]`, `[NUMBER]`, `[DATE]`; labelled personal lines (Name/ФИО, Address/
   Адрес, Date of birth/Дата рождения, Phone, Email, Telegram, GitHub, Age, Gender, Citizenship…) →
   `Label: [REDACTED]`; a first line of 2–3 capitalised words (not a job title) → `[NAME]`, and the same
   words elsewhere. Names cannot be detected reliably in general → the UI must ask for an anonymised
   CV and show the masked preview before the interview starts. Answers are masked for contacts and
   ID numbers before grading.
4. Truncate masked text to ~6 000 characters (token budget).
5. Only masked text + extracted profile are stored; `DELETE /resumes/{id}` removes them.
6. Groq: inputs are not retained by default; enable **Zero Data Retention** in the Groq console
   Data Controls for the team key.

## 7. Voice

- **Speech-to-text (answers):** browser `MediaRecorder` (webm/ogg opus at 32 kbps; mp4 on Safari)
  → `POST /transcriptions` → Groq `whisper-large-v3` (implemented Dec 8; chosen over `-turbo` after a
  live comparison, DECISIONS D12) with `language=en|ru` and the question text as the prompt →
  transcript is shown **editable**, then submitted through the normal answer endpoint with
  `input_type: "voice"`. Max 120 s per answer (Groq free tier file limit is 25 MB; billing minimum
  is 10 s per request). Silent recordings are stopped in the browser (level meter) and segments
  Whisper marks as non-speech are dropped on the server. Audio is never stored.
- **Text-to-speech (questions):** browser `window.speechSynthesis` — free and local. Groq TTS
  (Orpheus) has English and Arabic voices only, **no Russian**, so it is not used.
- **Fallbacks:** no microphone permission / unsupported browser / STT error → text input stays
  available; voice is never the only way to answer.

## 8. Groq on the free plan (checked 2026-12-07)

Verified on Groq docs pages (models, structured outputs, speech-to-text, text-to-speech, your data,
OpenAI compatibility):

| item | value |
|---|---|
| base URL | `https://api.groq.com/openai/v1` (OpenAI SDK works; `n` must be 1; `logprobs`, `logit_bias`, `messages[].name` → 400; `temperature=0` is converted to 1e-8) |
| grader model | `openai/gpt-oss-120b` — production, 131 072 context, 65 536 max output, strict JSON schema |
| fast model | `openai/gpt-oss-20b` — production, 131 072 context, 65 536 max output, strict JSON schema |
| fallback model | `qwen/qwen3.8-27b` — **preview** (may be removed), strict JSON schema |
| not usable | `llama-3.3-70b-versatile`, `llama-3.1-8b-instant` are listed as Enterprise / contact sales |
| structured outputs | `response_format` `json_schema` `strict: true` on gpt-oss-20b/120b; all properties required, `additionalProperties: false`; **no streaming / tool use** together with structured outputs |
| STT | `whisper-large-v3-turbo` (fast), `whisper-large-v3`; formats flac/mp3/mp4/mpeg/mpga/m4a/ogg/wav/webm; 25 MB on free tier; 10 s minimum billed |
| TTS | `canopylabs/orpheus-v1-english`, `canopylabs/orpheus-arabic-saudi` (preview) — no Russian |
| data | inputs/outputs not retained by default (may be logged ≤ 30 days for abuse/reliability); ZDR can be enabled by any customer; stored in US |

**Verified live on 2026-12-07** (team key, free plan, `x-ratelimit-*` response headers):
`openai/gpt-oss-120b` — **1 000 requests/day, 8 000 tokens/minute**. Tokens-per-day is not
exposed in headers and remains unverified.

Measured cost and latency (20 live requests, `reasoning_effort=low`, strict JSON schema):

| call | prompt tokens | completion (of which reasoning) | total | model time |
|---|---|---|---|---|
| generate 6 questions | 322 | 343–382 (20–75) | 665–704 | 1.6–2.0 s |
| grade one answer | 812–904 | 311–470 (42–134) | 1 123–1 374 | 0.9–2.7 s |
| grade, `reasoning_effort` omitted (model default) | — | — | 1 766 | 2.3 s |

HTTP latency through the API: `POST /sessions` 1.8–2.3 s, `POST …/answers` 1.1–1.6 s.
Same answer graded 3× with default settings → identical scores (feedback wording varies).

Earlier figures from third-party summaries (only partly confirmed above — check the console *Limits* page):

| model | RPM | RPD | TPM | TPD |
|---|---|---|---|---|
| gpt-oss-120b / gpt-oss-20b / qwen3.8-27b | 30 | 1 000 | 8 000 | 200 000 |
| whisper-large-v3(-turbo) | 20 | 2 000 | audio: 7 200 s/hour, 28 800 s/day | |

One source reports a Groq e-mail announcing **10 RPM / 100 RPD per model from 14 Dec 2026** —
after the code freeze but possibly before the defence. Unconfirmed; plan the demo for it.

**Budget per interview (re-estimated from the measurements above):** 1 question generation (~0.7k)
+ 8 gradings (~1.2k each) ≈ **10k tokens**; resume extraction and recommendations will add an
estimated 2–4k. The per-minute limit is the real constraint: 8 000 TPM ≈ 6 gradings per minute,
so a fast batch (evaluation runs) must pace itself on `x-ratelimit-remaining-tokens` /
`x-ratelimit-reset-tokens`. A human answering at normal speed stays well below it. If the
200 000 TPD figure holds, one key covers ~15–20 full interviews per day → still use
`LLM_PROVIDER=mock` for UI development.

**Live findings to fix (Dec 7):** (1) temperature ≈ 0 makes question sets repeat for the same
profession/level/language; (2) `improved_answer` sometimes invents facts (e.g. "a tool I had never
used before") despite the placeholder rule; (3) `improved_answer` contains Markdown (`**Situation:**`)
that the UI shows as raw asterisks; (4) a correct but short technical answer gets Structure 1 —
the STAR criterion may be too strict for technical questions (check in evaluation); (5) the RU
motivation question says "в нашей компании" without a company context.

## 9. Error handling contract (backend → frontend)

| HTTP | `code` | meaning |
|---|---|---|
| 400 | `NOTHING_ANSWERED`, `BAD_STATE` | finish without answers, wrong flow step |
| 404 | `NOT_FOUND` | unknown id |
| 409 | `SESSION_FINISHED`, `REANSWER_NOT_ALLOWED` | answer after finish; re-answer in simulation |
| 413 | `FILE_TOO_LARGE` | resume > 2 MB, audio > limit |
| 415 | `UNSUPPORTED_MEDIA_TYPE` | not a PDF / unsupported audio |
| 422 | `VALIDATION_ERROR`, `RESUME_NO_TEXT`, `RESUME_TOO_LONG` | invalid input |
| 429 | `AI_RATE_LIMITED` | Groq limit hit; `retry_after_seconds` in body and `Retry-After` header |
| 502 | `AI_BAD_OUTPUT`, `AI_UPSTREAM_ERROR` | invalid model output after retry; provider error |
| 503 | `AI_NOT_CONFIGURED` | missing / placeholder / rejected (401) key |
| 504 | `AI_TIMEOUT` | provider did not answer within `LLM_TIMEOUT_SECONDS` (after SDK retries) |

Upstream error messages are **never** forwarded to the client (Groq rate-limit messages contain the
organisation id); the client gets the code and a generic message, the server log gets status and type.

## 10. Testing strategy

- Backend (pytest, always mock or fake providers, temp DB): contract shape tests per endpoint,
  PDF fixtures (text PDF, scanned/no-text PDF, oversize), PII masking, follow-up insertion rules,
  simulation hides evaluations, progress aggregation, STT endpoint with fake provider,
  Groq provider parsing via fake `_complete`, 429 mapping, placeholder key → 503.
- Frontend: `npm run build`; Playwright smoke (`scripts/ui_smoke.py`) extended to resume upload,
  both modes, follow-up and progress chart, against mock backend.
- Live (manual, logged in agent-logs): one RU and one EN interview on Groq; one voice answer.
- Evaluation: see PLAN.md section 4 and `eval/README.md`.

## 11. As implemented — differences from the design above (checked against the code 2026-12-10)
**Simplifications**
- No `app/routers/`, `app/progress.py` or `app/professions.py`: all endpoints and `/progress` live in
  `main.py`; XP/levels in `app/player.py` (derived from finished non-mock sessions: training +50,
  simulation +100, a level per 200 XP); the profession catalogue is `ROLE_LABELS` in `schemas.py`
  (+ the mock bank); `NEW_SESSION_ROLES` lists the four offered IT professions, `marketing_intern`
  is kept only for old sessions (D16).
- One Groq model (`GROQ_MODEL`, `openai/gpt-oss-120b`) for every text call; no per-capability routing.
- Recommendations are produced at finish by `llm.recommend_for_session`, not by `summary.py`.
- No client-side question timer in simulation; no UI i18n dictionary (UI labels are English;
  questions, feedback and profession labels follow the chosen language).
- Prompt delimiters `<<<X … X>>>` are not escaped inside the data; the system rule and the
  strict JSON schema are the protection (injection items in the evaluation scored 1/1/1).

**Interfaces as coded** (`llm.py`, `stt.py`)
- `generate_questions(role, language, level, n, profile=None, avoid=(), themes=None)` — level rules,
  2 random behavioral themes of 8, up to 15 recent base questions with the same role and language
  to avoid (`interview_engine.recent_question_texts`); with a profile at least ceil(n/2) questions
  must come from the resume (else one retry, then `LLMBadOutputError`).
- `evaluate_answer(role, language, level, question, answer, category=None)` — rubric v2: technical
  questions are judged as explanations (no STAR), a factually wrong explanation caps RELEVANCE at 3;
  `follow_up` is `""` when none. Answers are masked with `mask_contacts` before grading.
- `recommend(role, language, level, digest)` — the digest has per-answer `weak_criteria`;
  `_clean_recommendations` strips Markdown, drops invented ids and ids of answers with no weak
  criterion, keeps 1–3 items.
- Errors: `LLMRateLimitError` (429 + `Retry-After`), `LLMTimeoutError` (504), `LLMBadOutputError`
  (502, also Groq `json_validate_failed`, truncated or empty output), `LLMConfigError` (503, also
  HTTP 401/403/404 from the provider), other upstream errors 502. The Anthropic/OpenAI providers
  map every failure to 502.
- `stt.transcribe(audio, filename, content_type, language, prompt=None)` via `get_transcriber()`;
  server limits in `stt.py` (10 MB, 125 s, 200 bytes minimum); segments with
  `no_speech_prob > 0.6` are dropped; the browser does not send a silent recording (peak level
  check after Stop) or one shorter than 0.8 s.

**Engine rules as coded** (`interview_engine.py`)
- A follow-up is inserted only if the session is in progress, the answered question is a base
  question without a follow-up, the weakest score ≤ `FOLLOW_UP_MAX_SCORE` (3), the text is ≥ 10
  characters and not a duplicate, and `follow_ups_used < max_follow_ups` (env, 0–3). It inherits the
  parent's category and `project_ref`.
- `next_question_id` = the first unanswered question after the answered one (any kind), then
  wrapping to skipped ones.

**Data and migrations:** `mode` and `input_type` columns exist (in `db.MIGRATIONS`); the `resume`
table also stores `provider`. The migration compares live columns with the `MIGRATIONS` list.

**§8 "Live findings to fix (Dec 7)" — all addressed:** repeating questions (themes + recent
questions), invented facts (grounding + placeholders), Markdown (`strip_markdown`), STAR on
technical answers (rubric v2, D15), "our company" (prompt rule).

**Testing as built:** backend pytest 168 (incl. `test_migration.py`, `test_personalization.py`,
`test_stt.py`, `test_ai_v2.py`; Groq tests drive the real SDK against an in-memory transport),
eval pytest 18, `scripts/ui_smoke.py` (training, simulation, voice answer with a fake microphone,
history, XP; no resume upload), `scripts/personal_interview_check.py`, `scripts/modes_check.py`,
`scripts/groq_live_check.py`. There is no schema-driven contract test.
