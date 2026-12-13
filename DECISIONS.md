# DECISIONS

Engineering decisions log. Newest at the bottom. Format: context → decision → trade-off.

## D1 — Stack (2026-11-16)
- **Context:** GitHub repo `Danchonaldo/AI_Interview_Coach` was empty; no existing stack to preserve.
- **Decision:** the course-suggested stack — React 19 + Vite 8 + Tailwind 4, FastAPI, SQLite + SQLModel, Pydantic v2, pytest.
- **Why:** FastAPI + Pydantic give request/response validation for free and match the need to validate LLM JSON; SQLite needs no server; Vite proxy keeps the API on one origin in dev.
- **Trade-off:** SQLite + no auth = single-user local demo only.

## D2 — LLM provider strategy (2026-11-16)
- **Decision:** one module `backend/app/llm.py` with a provider interface and three providers: `anthropic`, `openai`, `mock`; selected with `LLM_PROVIDER`.
- Real providers share one code path: prompt → text → JSON extraction (tolerates ```json fences) → Pydantic validation → **one corrective retry** with the validation error → `LLMError` (HTTP 502). Temperature 0 for grading stability.
- **No silent fallback** to mock when the real provider fails — a failed AI call must be visible, otherwise demos could pass off heuristic output as AI.
- The **mock** is a deterministic heuristic (STAR keyword detection, numbers, length). It exists so that tests and offline development are repeatable. All mock output is labelled `[MOCK …]`, the API returns `is_mock`, the UI shows a "MOCK MODE — not real AI" badge.
- **Trade-off:** two real SDKs to maintain; justified because the team has not yet decided which key it will use.

## D3 — Evaluation rubric (2026-11-16)
- Three criteria, integer 1–5, with written anchors for every level (`backend/app/rubric.py`): Relevance, Structure (STAR — for technical questions the equivalent context → approach → outcome flow), Specificity (own actions, tools, numbers).
- The same text is inserted into the grader prompt and given to human raters, so AI-vs-human agreement measures the model, not a rubric mismatch.
- Scores are strictly validated: floats like 3.5, booleans, 0 or 6 are rejected.
- The improved answer must keep the candidate's facts and use placeholders like `[number]` instead of inventing achievements.
- The candidate answer is delimited (`<<<ANSWER … ANSWER>>>`) and the system prompt says to ignore instructions inside it (basic prompt-injection mitigation; not yet tested against real models).

## D4 — Summary without an extra LLM call (2026-11-16)
- The final report (criterion averages, strongest/weakest criterion, top-3 priority fixes from the weakest answers) is computed deterministically from stored scores.
- **Why:** cheaper, instant, reproducible; avoids a third unvalidated AI output. An AI-written narrative summary is a possible stretch goal.

## D5 — Checkpoint trade-offs (2026-11-16)
- Re-answering a question replaces the previous attempt (simple practice loop; attempt history deferred).
- A session can be finished after ≥ 1 answer (partial interviews still produce a report).
- No authentication; "local single-user demo mode" instead of a fake email-only login.
- Schema created with `SQLModel.metadata.create_all` on startup; migrations (Alembic) deferred until the schema changes.
- UI text is English; questions/feedback follow the chosen interview language.

## D6 — Agent process notes (2026-11-16, factual)
- The agent (Claude Code, Claude Opus 5.5) first searched the user's computer and found no project folder, asked the user, then found the GitHub repository and confirmed by cloning that it had **no commits**. The project was therefore created from scratch rather than "extended".
- Pushing from the agent's cloud workspace initially failed because no GitHub account was linked to the agent (`add_repo: link your GitHub account…`); see the checkpoint file for how the commit was published.
- No incorrect code was committed during this session that later had to be reverted; all 22 backend tests passed on their first run. (Recorded so later sessions can compare.)

## D7 — Concept v2 approved (2026-12-07)
- **Context:** the team narrowed the audience to IT students and approved resume-based questions,
  adaptive follow-ups, voice, training/simulation modes, progress chart, four IT professions, the
  existing stack and a **$0 API budget**. Plan: [PLAN.md](PLAN.md) v2.1, design:
  [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), contract draft: [docs/API_CONTRACT.md](docs/API_CONTRACT.md).
- **Decision:** keep the v1 architecture and rubric; extend additively. The existing SQLite DB is
  never reset automatically (additive migration with a backup, see ARCHITECTURE §5).

## D8 — Groq as the real provider (2026-12-07)
- **Context:** $0 budget; no Anthropic/OpenAI key. The 2026-12-07 audit also showed the Anthropic
  provider fails on every call with the pinned SDK (`messages.create` has no `temperature` argument).
- **Decision:** `GroqProvider` in `llm.py`, using the already-pinned `openai` SDK against
  `https://api.groq.com/openai/v1` (no new dependency). Config: `GROQ_API_KEY`, `GROQ_MODEL`
  (default `openai/gpt-oss-120b`, production model with strict structured outputs).
  Output constrained with `response_format` JSON schema (`strict: true`), then validated with Pydantic
  as before; `reasoning_effort=low` to save tokens; `temperature=0` (Groq maps it to 1e-8).
  Anthropic/OpenAI/mock providers are kept unchanged (Anthropic bug documented, not fixed: not used).
- **Error policy:** only bad output (not JSON, schema violation, truncated, empty, Groq
  `json_validate_failed`) is retried once with feedback. Rate limits, timeouts, auth and 5xx are not
  retried by our code (the SDK retries once, `LLM_MAX_RETRIES=1`) and map to 429 / 504 / 503 / 502
  with a machine `code`. Upstream error texts are never sent to the client (Groq 429 messages
  contain the organisation id). Placeholder keys from `.env.example` count as "not configured".
- **Testing:** the real OpenAI SDK runs against an in-memory transport (`httpx2.MockTransport`), so
  a parameter the installed SDK does not accept fails the tests — the gap that hid the Anthropic bug.
- **Trade-off:** free-plan token limits (≈ 8k TPM / 200k TPD per model, to be confirmed in the console)
  cap live usage at a few interviews per day per key.

## D9 — Personalised text interview (2026-12-07)
- **Resume privacy:** the PDF is read in memory with `pypdf` (no OCR) and never stored. Before any
  LLM call the text is masked locally (e-mail, phone, links/handles, ID numbers, full dates,
  labelled personal fields, the name on the first line → placeholders). Only the masked text
  (≤ 6 000 chars) and the extracted profile are stored. Answers are masked for contacts before grading.
  Tests and live checks use fictional CVs only.
- **Personalisation:** `extract_profile` (1 call per upload) → `generate_questions(..., profile)`
  must return ≥ ceil(n/2) `source: "resume"` questions, otherwise one retry, then 502. Project names
  the model invents are dropped from `project_ref`.
- **Follow-ups:** proposed by the grading call (`Evaluation.follow_up`, no extra call — tokens per
  minute are the binding free-plan limit). The engine decides deterministically: only after a base
  question, weakest score ≤ 3, no follow-up yet for that question, ≤ `MAX_FOLLOW_UPS` (3) per session,
  no duplicates. v1 sessions get `max_follow_ups = 0`. Interviews therefore end in ≤ n + 3 questions.
- **Grounded improved answers:** prompt forbids invented companies/tools/numbers and asks for
  placeholders; code strips Markdown and replaces numbers absent from the answer and question with
  `[number]`. Prompt also forbids "our company"/employer names in questions.
- **Contract change (justified):** `POST /questions/{id}/answers` returns the v1 `AnswerOut` fields at
  the top level plus `follow_up`, `next_question_id`, `progress`, instead of the draft's nested
  `{"answer": …}`. Reason: the contract's own backward-compatibility rule and the frozen UI — the v1
  frontend reads `evaluation` at the top level. `next_question_id` = first unanswered question after
  the answered one (so an inserted follow-up comes next), wrapping to skipped ones.
- **Migration:** additive `ALTER TABLE ADD COLUMN` after a file backup, in one explicit SQLite
  transaction (the Python driver auto-commits DDL otherwise). Found by the test: `str(engine.url)`
  percent-escapes the path, which silently disabled the backup; fixed with `engine.url.database`.
- **Not in this step:** UI for upload (design frozen), training/simulation modes, `/meta`, four IT
  professions, voice, history/progress changes.

## D10 — Training and simulation modes (2026-12-08)
- **Rule:** `mode` on the session (`training` default; v1 rows migrated to `training`).
  Simulation stores each evaluation at answer time (follow-ups need it) but no endpoint returns
  scores, feedback, improved answer, top fix or summary until `finish`; one function
  (`evaluations_hidden`) decides this for every serialiser. A test walks every GET route.
- **Re-answer:** allowed in training (replaces the attempt); 409 `REANSWER_NOT_ALLOWED` in
  simulation, checked before the LLM call (no tokens spent).
- **Final report:** deterministic summary as before + `recommend()` (1 call, ≤ 3 items with the
  question ids they are based on; ids not in the session are dropped). Failure of that call never
  blocks finishing (`recommendations: []`). Stored v1 summaries stay valid (fields have defaults).
- **Accepted leak:** a follow-up appearing in simulation tells the candidate the answer was weak
  (weakest score ≤ 3). That is what a real interviewer does; documented in the contract.
- **Live finding → fix:** for fact-free answers Groq wrote complete invented stories in
  `improved_answer` (placeholders only for numbers). Prompt now requires a fill-in STAR outline;
  RU answers had English STAR labels → deterministic `localize_star_labels`.
- **Contract additions (additive):** `Session.evaluations_hidden`. No breaking change.

## D11 — SkillQuest frontend (2026-12-08)
- **Scope:** new UI on the existing contract; no voice, currency, shop, achievements or other
  mechanics. Backend change limited to two read-only endpoints the contract already listed:
  `GET /meta` (the UI must not hardcode professions/levels/limits) and `GET /progress` (chart
  data; summaries were otherwise only reachable one session at a time). No schema or migration change.
- **Look:** pixel RPG + esports on graphite `#1c1f22`, one accent (neon `#5cff8a`), coral for the
  boss mode and errors, amber only for the mock label. Signature: stepped "pixel corners"
  (`clip-path`) and hand-drawn SVG sprites (interviewer robot, boss, player, icons) as code — no
  image files, crisp at any scale. Glow only on primary actions and mode doors.
- **Fonts (new dependencies):** `@fontsource/pixelify-sans` (headings, scores; has Cyrillic) and
  `@fontsource-variable/onest` (body; readable, Cyrillic). Self-hosted through npm instead of a
  font CDN: works offline and sends no requests to third parties. `npm audit`: 0 vulnerabilities.
- **Motion:** CSS only (no animation library): screen fade-in 240 ms, press scale 0.97, staggered
  stat blocks, a follow-up segment growing into the progress bar, a two-frame idle bob of the
  interviewer. `transform`/`opacity` only; hover motion gated to fine pointers;
  `prefers-reduced-motion` keeps fades and drops movement.
- **Routing:** hash routes (`#/`, `#/setup/<mode>`, `#/interview/<id>`, `#/results/<id>`,
  `#/history`) with a 15-line hook instead of a router dependency; reload and back button work.
- **Level and XP (owner's formula, 2026-12-08; replaces the first "average of the last three
  scores" draft):** start at Level 1; a finished training gives 50 XP, a finished simulation
  100 XP; every 200 XP is one level (`level = 1 + xp // 200`). XP is derived on every
  `/progress` call from finished sessions (`app/player.py`) — nothing stored, no migration.
  Each session id counts once and `finish` is idempotent, so a session can never pay twice.
  Sessions graded by the mock provider (`provider == "mock"`) give no XP and are left out of the
  progress chart (`counted_sessions` / `excluded_mock_sessions` say how many). XP is for
  finishing, not for the score, so a low honest score is never punished.
- **Recommendation numbering fix (found in the live Groq run):** the recommend prompt saw only
  database `question_id`s, and Groq wrote "questions 10 and 16" in the text. The digest now
  carries `number` (the position the candidate sees) and the prompt forbids ids in the text.
- **Simulation:** the interview screen never renders evaluation components in simulation; the
  API already returns `null` there. Navigation is forward-only (no jumping between questions).
- **UI copy is English** (as before); questions and feedback follow the interview language.

## D12 — Voice answers (2026-12-08)
- **Scope:** record an answer in the browser, recognise it with Groq Whisper, edit the text, send it
  as a normal answer (`input_type: "voice"`); questions can be read aloud by the browser
  (`speechSynthesis`). Text stays available everywhere; the Text/Voice choice is remembered.
  Works the same in training and simulation (simulation still shows nothing before finish).
- **Model: `whisper-large-v3`** (configurable `GROQ_STT_MODEL`). Free-plan limits are the same for
  both Groq Whisper models (20 RPM, 2 000 RPD, 7 200 audio-s/hour, 28 800 audio-s/day per the Groq
  rate-limit page; RPD 2 000 confirmed by `x-ratelimit-limit-requests`). Live comparison on two
  synthetic fictional answers: large-v3 EN exact, `-turbo` wrote "PowerBy" for "Power BI"; both
  recognised Russian well. Groq recommends large-v3 for error-sensitive multilingual use. Turbo
  is only cheaper on paid plans.
- **No audio stored:** audio stays in memory for one request (`app/stt.py`), is sent to Groq and
  dropped; no DB column, no file, no log of audio or recognised text (only size, duration and
  rate-limit headers). Recording at 32 kbps keeps 2 minutes near 0.5 MB, under Starlette's 1 MB
  spool threshold, so the app's own recordings never touch disk. After a failed recognition the
  browser keeps the recording in memory only so "Try again" can re-send it. Groq's policy (its
  "Your data" page): inference requests are not retained by default, logs for reliability/abuse up
  to 30 days; Zero Data Retention can be enabled in the Groq console.
- **Silence:** Whisper invents text in silence ("Thank you.", "Продолжение следует..."). Measured on
  Groq: silence `no_speech_prob` 0.70 with a confident `avg_logprob`, real answers 0.0015–0.006, so
  segments with `no_speech_prob > 0.6` are dropped (Whisper's long-form rule also needs
  `avg_logprob < -1` and let them through); nothing left → 422 `NO_SPEECH`. The browser also skips
  sending a recording whose loudest moment stays under about -50 dBFS (muted mic): saves a billed call.
- **Prompt:** the question text goes to Whisper as `prompt` (it is our own text) to help with terms
  (SQL, pandas, Power BI) and punctuation; Russian answers kept their punctuation with it.
- **Speech provider:** `STT_PROVIDER=groq|mock`, default `groq` only when `LLM_PROVIDER=groq`; the
  mock returns a labelled "[MOCK transcription]" sentence. `/health` adds `stt_provider`,
  `stt_ready`, `stt_is_mock`; `/meta` adds `audio_max_seconds` (120) and `audio_max_mb` (10).
- **Read aloud:** browser voices only (free, offline with the Windows/macOS voices; Chrome's
  "Google …" voices send the text to Google, so device voices are preferred). In voice mode each
  new question is read once; the speaker button repeats or stops it. If a browser has no voice for
  the interview language the button is not shown.
- **Migration:** additive `answer.input_type VARCHAR NOT NULL DEFAULT 'text'` (backup first, as
  before); rehearsed on a copy of the local DB.
- **No new dependencies:** MediaRecorder, Web Audio and SpeechSynthesis are browser APIs; Groq is
  called through the OpenAI SDK already used for chat.

## D13 — Frontend and QA professions; evaluation toolkit (2026-12-08)
- **Professions:** `frontend` (Frontend Developer / Frontend-разработчик) and `qa_engineer`
  (QA Engineer / QA-инженер) are full roles: `Role`/`ROLE_LABELS` in `schemas.py`, 8 EN + 8 RU mock
  questions each, served by `/meta`, so the Setup screen shows them without UI changes.
  `marketing_intern` stays. Ids follow the `/meta` example in `docs/API_CONTRACT.md`.
- **Answer set:** 60 fictional answers written by the agent for the four IT roles (15 each,
  30 EN / 30 RU, 5 weak / 5 medium / 5 strong by design, with edge cases: off-topic, "we" not
  "I", long but empty, a factual error, prompt injection). The design tier is the author's intent,
  kept out of rater forms and never used as ground truth.
- **Two raters, blind, adjudicate only large gaps:** separate .xlsx forms per rater (different
  order, rubric text verbatim, 1–5 drop-downs, no AI scores). Consensus = mean when the raters are
  within 1 point; larger gaps are discussed and the agreed score entered by the raters; until then
  the criterion is excluded, never guessed. Rater agreement (weighted κ) is reported as the ceiling.
- **Pre-registration:** stability/card/question subsets are drawn once with a fixed seed and stored
  (`subsets_v1.json`); each run's `manifest.json` stores hashes of the dataset, subsets and prompts
  plus the model, and the runner refuses to mix runs. Targets (≥ 80% all-criteria ±1, ≥ 95%
  stability) come from the existing README and are reported as met / not met.
- **Free-tier budget:** 116 calls, about 212K tokens with margin, split over two days; tokens
  (8K TPM, 200K TPD for `openai/gpt-oss-120b` per Groq's rate-limit table) are the bottleneck, not
  requests. The runner paces calls, waits for the token window from `x-ratelimit-*` headers, stops
  on 429 and keeps 100 daily requests in reserve; reruns resume.
- **New dependency (eval only): `openpyxl`** in `eval/requirements.txt`, to write and read rater
  forms with drop-down validation (a plain CSV breaks in Excel with a Russian locale, which uses
  `;`). The backend does not import it; `.csv` exports of the forms are read without it.

## D14 — Evaluation v1: AI-assisted form is not a human reference (2026-12-10)
- **Forms returned:** R2 filled by a team member; R1 filled with ChatGPT and marked so in the file.
  R2 is the only human reference. R1 is reported as a second AI grader next to Groq (agreement with
  R2 and with Groq) and is never mixed into a "human" consensus. `analyze.py` now requires every form
  to be tagged `human` or `ai`; `compare` takes `--human` (one or two) and `--model-rater NAME=FILE`.
- **Consequence:** no human-vs-human ceiling and no adjudication in v1; with one human, `exact` and
  weighted κ are computed directly against that rater.
- **Budget:** actual use was 116 calls, 177 466 tokens (median 1 516 per grading call), so all steps
  ran on one day below 200K TPD instead of the planned two; 0 errors, 0 rate-limit responses.
- **No tuning:** prompts, rubric and thresholds unchanged; findings are in
  `eval/results/v1-groq/REPORT.md`. Any prompt fix must be measured on a new held-out answer set.

## D15 — AI fixes after Evaluation v1 and the v2 measurement protocol (2026-12-10)
- **Grader:** rubric v2 (`rubric.py`, `RUBRIC_VERSION`): STRUCTURE has separate anchors for technical
  questions (direct answer → how/why → example/trade-off; no STAR, story or metric required);
  RELEVANCE caps a factually wrong explanation at 3 (central claim wrong → 2). The engine passes
  the question `category` to `evaluate_answer(..., category=)`; the prompt switches its
  improved-answer rules by category (technical: a correct explanation, general technical knowledge
  allowed, personal facts still never invented; numbers like "404" are kept, invented metrics are
  still replaced). Chosen over a 4th "correctness" criterion: no schema/DB/UI change four days
  before the freeze, and R2's labels stay comparable.
- **Questions:** level rules for Intern/Junior, no coding tasks in an oral interview, no two
  questions on the same thing, two random behavioral themes per session (pool of 8), and the
  base questions of the latest 15 earlier sessions with the same role and language are passed as
  "do not repeat" (`recent_question_texts`). No new table, no new endpoint.
- **Recommendations:** the digest gets `weak_criteria` (scores ≤ 3); prompt forbids citing strong
  answers as problems, "all answers" claims, STAR advice for technical questions and "the
  candidate"; `_clean_recommendations` drops ids of answers with no weak criterion (never empties
  the set). Russian STAR step lists ("Situation, Task…") are translated in every text field.
- **UI consistency:** the answer placeholder is no longer STAR-only for technical questions.
- **Measurement protocol** (`eval/RUN_PLAN_v2.md`, written before any v2 call): re-grade the
  original 60 (explicitly *not* an independent check — the fixes came from them), a new 20-answer
  hold-out set (`holdout_v2.jsonl`, sha256 recorded) graded by both the v1 prompts (frozen code
  snapshot, fingerprint `e338e49b1f252e1f` reproduced) and v2, stability 20 × 3. The eval ran from
  a frozen copy of the v2 code so product fixes made meanwhile could not leak into the run.
  `eval/compare_versions.py` produces the before/after tables.
- **Outcome (Dec 13):** only part of the protocol ran before the code freeze — v2 questions 8/8 and
  54/60 re-grades; the hold-out, v2 recommendations and stability were not run (free-plan token
  quota). Results are published as partial in `eval/results/v2-groq/REPORT.md`.
- **Test doubles:** fake providers in tests accept the new keyword arguments (`**kw`); assertions
  were not changed. 18 regression tests in `backend/tests/test_ai_v2.py`.

## D16 — Marketing Intern removed from new interviews (2026-12-10)
- **Decision (team, agreed earlier; executed Dec 10):** the v2 concept targets IT students (PLAN v2),
  so `/meta` and `POST /sessions` accept only `python_developer`, `data_analyst`, `frontend`,
  `qa_engineer` (`schemas.NEW_SESSION_ROLES`; `marketing_intern` now gets 422 `VALIDATION_ERROR`).
  This supersedes "`marketing_intern` stays" in D13.
- **Compatibility:** `ROLE_LABELS` and the mock bank keep `marketing_intern`, so old sessions keep
  their label in History, can still be answered and finished, and count in progress. No data is
  changed or migrated. Tests: `test_marketing_intern_is_not_offered_for_new_sessions`,
  `test_legacy_marketing_session_still_works`.

## Deferred (to Dec 13 or later)
- Human rating of the 20-answer hold-out set by R2 (form `eval/forms/holdout_v2/answers_R2.xlsx`);
  until then hold-out results compare two AI versions only.
- A second human rating of the original 60 answers; human ratings of questions, feedback cards,
  follow-ups and recommendations (forms ready, see D14).
- Deployment, attempt history, authentication.
