# Agent session 05 — 2026-12-08 — SkillQuest frontend

- **Tool:** Claude Code (Claude desktop app, Code tab), model Claude Opus 5.5
- **Operator:** project team (repository owner's machine, Windows 11)
- **Date:** 2026-12-08 (UTC+5), same conversation and working copy as sessions 02–04, local branch
  `docs/plan-v2` on top of commit `6fcd3ea`. **Nothing was committed or pushed.**

## How this log was produced (read first)
Written by the agent at the end of the task from its own tool history. Outputs are quoted from what
the tools returned; saved outputs and screenshots are in
[`2026-12-08_session-05_evidence/`](2026-12-08_session-05_evidence/). Part 1 (the UI build) used only the
**mock** provider and a temporary database, so its screenshots in `screenshots/` show mock scores
(labelled "Mock AI"), not evidence of AI quality. Part 2 (XP rules, below) ran the full scenario
with **real Groq** on the free plan; its screenshots are in `screenshots/final/`.

## Task (prompt summary)
New frontend "SkillQuest" on the existing React app: pixel RPG + cyber/esports, dark graphite, neon
green accent, pixel characters/icons, pixel headings with a readable body font, minimal text, no
template look. Screens: Home (Training Ground / Boss Interview, level and progress), Setup
(profession, level, language, question count, resume), Interview (pixel interviewer, question,
answer, progress), Results (score, three characteristics, recommendations, expandable breakdown),
History (chart + list). Existing API contract, real data only, loading/error/empty states,
adaptive questions, no scores before the end of a simulation. No voice, currency, shop,
achievements. Backend only if needed. Study UI/UX and animation skills first; check every screen,
mobile, full flow and build in the browser; screenshots; no commit/push; report.

## What was done
- Skills read before coding: `frontend-design`, `emil:animate`, `dataviz`, built-in browser.
- Backend (read-only, listed in the contract): `GET /meta`, `GET /progress` + schemas, 2 tests
  (`tests/test_meta_progress.py`).
- Frontend rewritten: `index.css` (Tailwind `@theme` tokens, pixel-corner `clip-path`, CSS motion
  with reduced-motion variants), `ui/sprites.jsx` (robot, boss, player, sword, skull, chart, page as
  SVG pixel maps), `ui/kit.jsx`, `lib.js` (hash router, level formula), `api.js` (`ApiError` with
  backend `code`, `meta`, `progress`, resume upload/delete, `mode`), five screens in `screens/`.
  Old `components.jsx` removed. Fonts: `@fontsource/pixelify-sans`, `@fontsource-variable/onest`.
- `scripts/ui_smoke.py` rewritten for the new UI (training + simulation); **not executed** —
  Python Playwright is not installed here and was not installed.
- Docs: DECISIONS D11, README (features, usage, API table), API_CONTRACT status, CLAUDE.md.

## Browser checks (built-in browser + headless Chrome, mock backend, temp DB)
- Empty state: Home "Ready, player one?", History "No interviews yet" with start buttons.
- Setup: options from `/meta`; non-PDF upload → "Only PDF resumes are supported." (415);
  fictional EN CV → masked kinds listed, 2 projects, skills chips, "What the AI sees".
- Training (Python Developer, EN, CV): vague first answer → score 1.0, follow-up inserted
  (7 → 8 questions, short segment, "Follow-up to question 1"); retry replaced 1.0 by 3.7;
  finish → results 3.8 with 3 recommendations and expandable breakdown.
- Boss (Data Analyst, RU, fictional RU CV): 8 answers incl. a follow-up; during the run the API
  returned `evaluation: null` for all 8, `summary: null`, list `overall: null`, and the page showed
  no evaluation text; after finish → 2.9 and recommendations in Russian.
- History: chart with hollow (mock) squares, hover tooltip, delta vs first; list with in-progress
  row; Home shows Level from real averages and "Continue".
- "Finish early" with confirmation; unknown session → "Not found" + Go home; unknown route.
- Backend stopped → Home/Setup show "Can't reach the server…", doors disabled; after restart
  "Try again" recovers.
- Mobile 375 px (browser pane emulation + iframe capture) and desktop 1280 px for every screen.
- Keyboard: focus ring visible on links/buttons (pixel-clipped controls draw it on a wrapper).

## Problems found and fixed during the checks (real)
1. Behind the Vite proxy a stopped backend returns 502 without a body → UI said "Request failed
   (502)". Fixed: 502–504 without the backend's JSON body are treated as "server not reachable".
2. Home said "no AI provider configured" when the server was simply offline. Fixed (separate
   offline / no-AI messages).
3. Server status was fetched once and stayed "offline" after the backend came back. Fixed:
   re-checked on every screen change.
4. Screens kept the previous scroll position on navigation; moving to the next question did not
   scroll to it. Fixed.
5. XP bar rounded up (8 cells for 75 %). Fixed: cells never exceed what was earned.
6. "/5" in the pixel font read as "/S"; mock badge wrapped on mobile; dates followed the browser's
   Russian locale in an English UI; recommendation question numbers unsorted. Fixed.
7. My first "leak" check in the simulation matched the answer counter "0/5000" — a false alarm;
   confirmed via the API and a stricter pattern (used in `ui_smoke.py`).
8. Headless Chrome cannot render narrower than ~500 px, so the first mobile PNGs were cropped;
   re-captured through a 375 px iframe (scratch file, not in the repo).

## Results
- `npm run build`: success (`npm_build.txt`). Backend `pytest -q`: 117 passed. `pytest eval -q`:
  3 passed. Real DB `backend/data/interview_coach.db` untouched (mtime Dec 7 23:42).

## Not verified
- With Groq (real model) — not run, to save the free quota; UI is provider-agnostic.
- 429 / timeout banners (mock cannot produce them; code path only).
- `prefers-reduced-motion` behaviour (CSS written, not emulated); screen readers.
- `scripts/ui_smoke.py` (Playwright not installed).
  (Part 1 status; Groq and `ui_smoke.py` were run in part 2.)

## Part 2 — level/XP rules, live Groq run (same day, second request)

### Task (prompt summary)
Owner's level formula: start at Level 1; finished training +50 XP; finished simulation +100 XP;
every 200 XP a level; mock sessions excluded from progress and XP; no double award per session.
No new visual blocks, keep the minimal design. Check the whole user scenario in the browser with
real Groq (free plan), run the UI smoke test and the other tests, show the five screens. No
commit or push.

### What was done
- `backend/app/player.py` (new): XP derived from finished sessions on every `/progress` call;
  nothing stored, no migration. Dedupe by session id; `provider == "mock"` → no XP and not on the
  chart. `ProgressOut.player` (`schemas.py`), wired in `main.py`.
- Frontend: Home shows "Level N" and an 8-cell bar (25 XP per cell) with the XP caption; the old
  average-score level (`playerLevel` in `lib.js`) and History's mock markers were removed. No new
  blocks.
- Tests: `tests/test_meta_progress.py` rewritten (new player = Level 1 / 0 XP; +50 / +100; level
  every 200; finishing twice adds nothing; mock sessions give no XP and stay off the chart — a
  fake non-mock provider and a mock app share one temp DB).
- `scripts/ui_smoke.py`: after History it opens Home and checks the XP caption; on a mock backend
  it requires "Level 1" and "0/200 XP".
- Docs: DECISIONS (D11 level rule replaced), API_CONTRACT (`player`, mock excluded), README,
  CLAUDE.md.

### Live Groq run (built-in browser, Vite dev server, backend with `LLM_PROVIDER=groq`, temp DB)
Fictional CVs and answers only. Model `openai/gpt-oss-120b`.

| # | Mode | Setup | What happened | Overall | XP after |
|---|---|---|---|---|---|
| 1 | Training | Python Developer, EN, fictional EN CV, 6 questions | 3 follow-ups asked; a vague answer scored 1.3; "Try this one again" on question 9: 1.7 → 3.7 | 2.8 | 50 (a repeated `finish` call: still 50) |
| 2 | Boss | Data Analyst, RU, fictional RU CV | 9 answers; while in progress the API returned `evaluation: null` for all, `summary: null`, list `overall: null`; nothing on screen | 2.2 | 150 |
| 3 | Boss | Data Analyst, EN, no CV (after the fix below) | 9 answers, no leak; two extra `finish` calls changed nothing | 2.2 | 250 → Level 2, 50/200 |

Low scores are real grading: several prepared answers did not match the questions Groq generated.
Groq requests counted in the server logs: 25 + 11, plus 2 from the recheck script; 0 rate-limit
(429) responses.

### Problem found live and fixed
Session 2's recommendations said "вопросы 10 и 16" — database `question_id`s, while the candidate
sees questions 1–9. Cause: `session_digest()` in `llm.py` gave the model only ids. Fix: the digest
adds `number` (1-based position), the prompt asks for numbers and forbids ids; test
`test_digest_numbers_questions_as_the_candidate_sees_them`. Rechecked with Groq on session 2's data
(`groq_recommendation_numbers_recheck.txt`: ids 10–18, numbers in text 1–6) and in session 3's UI
("Questions 1, 3, 5, 7, and 9" next to "Based on questions 1, 3, 5, 7, 9"). Session 2 keeps the
text it was given before the fix. The recheck script first failed twice on my side (wrong temp-DB
path; console encoding), which cost one extra Groq call.

### Results
- Backend `pytest -q`: 122 passed (`pytest_backend_final.txt`). `pytest eval -q`: 3 passed
  (`pytest_eval_final.txt`). `npm run build`: success (`npm_build_final.txt`; built in a scratch
  copy with identical `src/`, because this folder has no `node_modules`).
- `scripts/ui_smoke.py` on the mock backend: UI SMOKE TEST PASSED, Home "0/200 XP to level 2"
  (`ui_smoke_mock.txt`). Playwright was installed in a scratch virtualenv only (not a project
  dependency) and drove the system Chrome.
- Five screens, desktop and 375 px mobile, from the Groq run: `screenshots/final/`.
- Real DB `backend/data/interview_coach.db` untouched (mtime 2026-12-07 23:42).

### Not verified (part 2)
- `ui_smoke.py` against the Groq backend (run on mock to save the free quota; the Groq scenario
  was checked by hand in the browser instead).
- 429 / timeout banners with the real provider (no limit was hit).
- Mock recommendation text still has a grammar issue from part 1 (mock only, not changed).

## Part 3 — voice interview (same day, third request)

### Task (prompt summary)
Voice answers in SkillQuest: microphone recording in the browser, recognition with Groq Whisper
(free plan), editing the recognised text before sending, questions read aloud with the browser's
SpeechSynthesis, English and Russian, states for recording / recognising / processing, handling of
microphone refusal, errors and API limits, switching between voice and text. Do not store audio.
Check language support and free limits; keep the minimal design; check both interview modes,
mobile, real voice requests and regressions. No commit or push.

### Research (Groq docs, fetched by a sub-agent)
- Models `whisper-large-v3` and `whisper-large-v3-turbo`, both multilingual; free-tier file limit
  25 MB; formats include webm, ogg, mp4, wav; minimum billed length 10 s.
- Rate-limit page: both models 20 RPM, 2 000 RPD, 7 200 audio-seconds/hour, 28 800/day (the page
  does not state the plan unambiguously). Live responses confirmed `x-ratelimit-limit-requests: 2000`;
  audio-second limits are not exposed in headers.
- "Your data" page: inference (including `/audio/transcriptions`) not retained by default; logs for
  reliability/abuse up to 30 days; Zero Data Retention available in the console.

### What was done
- Backend: `app/stt.py` (new; Groq Whisper via the OpenAI SDK, labelled mock), `POST /transcriptions`
  (type/size checks before any provider call, question text as Whisper prompt, 413/415/422 codes),
  `input_type` on answers (+ additive migration `answer.input_type`), `/health` `stt_*`, `/meta`
  audio limits, `STT_PROVIDER` / `GROQ_STT_MODEL` settings. `tests/test_stt.py`: 25 tests, real SDK
  over a fake transport (request shape, 429 with Retry-After, error mapping, nothing stored/logged).
- Frontend: `src/voice.js` (MediaRecorder at 32 kbps, level meter, SpeechSynthesis with device
  voices preferred), interview screen: Text/Voice switch, Record / Stop with a timer, "Recognising",
  editable transcript, "Record more", speaker button on the question, auto-read once per question
  in voice mode, specific error messages with "Try again" (re-sends the recording kept in memory)
  or "Type instead". Two pixel icons (mic, speaker). No other new blocks.
- `scripts/ui_smoke.py`: a voice step in the simulation (Chrome's fake microphone, mock
  recognition, expects `[MOCK` in the answer box and answer types `text`, `voice`).
- Docs: DECISIONS D12, API_CONTRACT, ARCHITECTURE §7, README, CLAUDE.md, `.env.example`.

### Live checks with real Groq (fictional, synthetic speech)
Speech was synthesised with Windows voices (Zira EN, Irina RU) from the scripts in
`voice/script_*.txt` and played through Chrome's fake microphone (`--use-file-for-fake-audio-capture`)
in headless Chrome driven by Playwright (scratch virtualenv). Backend `LLM_PROVIDER=groq` on a
temporary DB.
- Model comparison (`voice/compare_models.txt`, 4 direct calls): large-v3 EN exact; turbo wrote
  "PowerBy" for "Power BI"; Russian recognised well by both (WER numbers there are inflated by my
  phonetic spelling in the reference). Default set to `whisper-large-v3`.
- Training, English, desktop: voice answer recognised word for word in 1.4–1.9 s, edited by typing,
  real feedback shown (3.3 and 3.7 in two runs); second answer typed; API stored `voice`, `text`.
- Simulation, Russian, 375 px mobile: two voice answers recognised with punctuation; nothing scored
  on screen; API `evaluation: null` for all answers and `summary: null`; answer types `voice`.
- Errors: microphone blocked → message + "Type instead" (switches to text); 0.3 s recording → "too
  short", no request; a 429 (faked in the browser with Playwright routing, to avoid burning quota)
  → "Speech recognition is at its free-plan limit. Wait about 17 s", "Try again" re-sent the same
  recording and succeeded; digital silence → "No speech was heard", 0 requests.
- Read aloud, built-in browser pane: speaker button → `speechSynthesis.speaking: true`, button
  becomes "Stop reading"; installed voices are all local (Microsoft Irina, Pavel RU; Zira, David,
  Mark EN); a Russian utterance with Irina started.
- Groq requests counted in the server logs: 14 Whisper + 28 chat; plus 9 direct Whisper calls from
  check scripts. No real 429.

### Problems found and fixed during the checks (real)
1. Whisper turned silence into "Thank you." / "Продолжение следует...". Whisper's two-condition rule
   (`no_speech_prob > 0.6` and `avg_logprob < -1`) kept them: measured silence 0.70 / -0.27..-0.71,
   real speech 0.0015–0.006. Fixed: `no_speech_prob > 0.6` alone drops a segment (recheck: empty →
   422 `NO_SPEECH`), plus a browser level meter that does not send a silent recording.
2. On a 375 px screen the error appeared below the fold after tapping Record. Fixed: a new error is
   scrolled into view (checked with `to_be_in_viewport`).
3. React warning "two children with the same key" (question card and answer box both keyed by the
   question id) seen in the built-in browser console. Fixed with a separate key.
4. Chrome records at ~110 kbps (316 KB for 23 s), so 2 minutes would pass Starlette's 1 MB spool
   threshold and be written to a temporary file. Fixed: 32 kbps (78 KB for 23 s; same transcript,
   recognised in 0.84 s).
5. My own mistakes on the way: the first Russian WAV was empty (PromptBuilder defaulted to en-US),
   two test-patch scripts failed their own assertions and one test assumed the wrong provider name;
   all corrected before the results below. A Vite process from part 2 was still holding port 5173
   (TaskStop had ended only its npx wrapper); I stopped that process (my scratch copy only).

### Results
- Backend `pytest -q`: 147 passed (`pytest_backend_voice.txt`). `pytest eval -q`: 3 passed.
  `npm run build`: success (`npm_build_voice.txt`).
- `scripts/ui_smoke.py` (mock backend): UI SMOKE TEST PASSED, simulation answer types
  `['text', 'voice']` (`ui_smoke_voice_mock.txt`). `modes_check.py`: 27/27; `personal_interview_check.py`:
  30/30 on the mock backend.
- Migration rehearsed on a copy of the local DB (`voice/migration_dry_run_copy.txt`): backup made,
  `answer.input_type` (and the pending `interviewsession.mode`) added, row counts unchanged; the
  real file untouched (mtime 2026-12-07 23:42).
- No audio in the DB (no BLOB columns), no recognised text in the server logs.
- Screenshots: `voice/screenshots/` (d* desktop 1280 px, m* mobile 375 px).

### Not verified (part 3)
- A real human voice, accents, background noise; only synthetic speech through a fake microphone.
- Safari / iOS (mp4 recording) and Firefox; Android Chrome. Only Chrome (desktop + mobile emulation)
  and the built-in browser pane.
- A real Groq 429 (simulated in the browser; the server mapping is unit-tested).
- Audible playback of read-aloud (only `speechSynthesis.speaking` was observed).

## Part 4 — evaluation materials (same day, fourth request)

### Task (prompt summary)
Start the Evaluation stage: study the rubric, dataset, metrics and scripts; prepare 60 fictional
answers of mixed quality for four IT professions in Russian and English; two separate forms for
independent human rating; inter-rater agreement; Groq vs human comparison; checks of stability,
question relevance, recommendation quality and adaptive follow-ups; a run plan within Groq free
limits. Do not generate human ratings, do not tune results to targets, no mass API requests yet,
do not change the interface, no commit or push.
The owner chose (question in chat) to add Frontend and QA to the product as full roles.

### What was done
- Roles: `frontend`, `qa_engineer` in `Role` / `ROLE_LABELS` (`schemas.py`), 8 EN + 8 RU mock questions
  each (`question_bank.py`); `/meta` lists five professions; the Setup screen renders them unchanged
  (desktop 3+2 grid, mobile one column, checked in the browser pane). Tests: `/meta` ids/labels,
  every profession has 8 distinct mock questions in both languages.
- `eval/data/answers_v1.jsonl`: 60 answers written by the agent (4 roles × 15, 30 EN / 30 RU,
  5 weak / 5 medium / 5 strong by design per role, edge cases incl. two prompt injections and one
  factual error). No ratings in the file.
- `eval/data/subsets_v1.json`: stability (20), feedback cards (24) and question sessions (8), drawn
  once with seed 20261208, stratified by role, design tier and language.
- `eval/forms/answers_R1.xlsx`, `answers_R2.xlsx`: blank, different row order, rubric verbatim,
  1–5 drop-downs. `make_forms.py quality` builds the second-stage forms from a run.
- `eval/run_eval.py` rewritten: `grade` / `questions` / `recommend`, pacing, token-window waits from
  `x-ratelimit-*`, stop on 429 / 3 failures / call budget / <100 requests left, resume, `--dry-run`,
  `manifest.json` with dataset/subset/prompt hashes. `eval/analyze.py`: `raters`, `compare`, `quality`.
  `eval/metrics.py`: weighted κ, Cohen's κ, consensus. `eval/RUN_PLAN.md`; DECISIONS D13.
- New eval-only dependency `openpyxl` (`eval/requirements.txt`), installed in the scratch venv only.

### Free-tier figures used for the plan
- Groq rate-limit page via a fetch sub-agent: `openai/gpt-oss-120b` 30 RPM / 1K RPD / 8K TPM / 200K TPD;
  the page did not make clear whether this table is the Free or Developer plan.
- Token use per grading call from this app's earlier live server logs (100 calls): p50 ~1.4K, p90 ~1.6K,
  max ~2.5K. Plan: 116 calls, ~212K tokens with margin, over two days.

### Results (all without network, mock / fake providers)
- Backend `pytest`: 148 passed (147 before). `pytest eval`: 16 passed (3 before).
- `npm run build` OK. `scripts/ui_smoke.py` on a mock backend with a temp DB: UI SMOKE TEST PASSED.
- Dry runs: grade 60 calls ~102K tokens; questions 8 / ~21K; recommendations 8 / ~21K.
- No Groq call was made in this part. No human rating was created; forms are blank. The test suite
  fills temporary copies of the forms with values computed by the test (in pytest's tmp dir) only
  to exercise the code.
- Real DB `backend/data/interview_coach.db` untouched (mtime 2026-12-07 23:42).

### Not verified (part 4)
- The forms were checked through openpyxl (sheets, hidden key row, drop-downs, empty cells), not
  opened in Excel or Google Sheets.
- Any live behaviour: grader agreement, stability, question and feedback quality are unknown until
  the team rates the answers and the owner approves the Groq run.
- The org's actual Groq limits (console → Limits); the runner prints them from headers on the first call.
