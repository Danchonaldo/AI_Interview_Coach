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

## Deferred (to Dec 13 or later)
- Live verification with a real API key (blocked: no key configured on Nov 16).
- Human-labelled dataset and the actual evaluation run.
- Prompt-injection tests against the real model; question-relevance and feedback-usefulness reviews.
- REFLECTION.md, deployment considerations, attempt history, migrations.
