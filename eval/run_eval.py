"""Run the AI side of the evaluation: grade the answer set, generate questions, write recommendations.

    python eval/run_eval.py grade     --run v1-groq --provider groq --repeats 1 --sleep 13
    python eval/run_eval.py grade     --run v1-groq --provider groq --repeats 3 --subset stability_ids --sleep 13
    python eval/run_eval.py questions --run v1-groq --provider groq --sleep 20
    python eval/run_eval.py recommend --run v1-groq --provider groq --sleep 20
    python eval/run_eval.py grade --run v1-groq --provider groq --dry-run   # count calls/tokens, no API

All output goes to eval/runs/<run>/ (git-ignored): manifest.json, grades.jsonl, questions.jsonl,
recommendations.jsonl. Every line is one attempt; reruns RESUME (only missing work is done), so a
rate-limit stop costs nothing. A run directory is bound to one dataset, prompt set and model
(manifest.json): a change needs a new --run name, results are never mixed.

This script never reads human ratings and never changes scores. Compare with humans via analyze.py.
IMPORTANT: --provider mock only checks the pipeline. Mock numbers say nothing about AI quality.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import subprocess
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from dataset import ANSWERS, ROOT, load_answers, load_subsets, sha256_file  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.llm import (  # noqa: E402
    LLMConfigError, LLMError, LLMRateLimitError, evaluation_prompt, get_provider, pick_behavioral_themes,
    question_prompt, recommend_prompt, session_digest,
)
from app.rubric import RUBRIC_VERSION  # noqa: E402

RUNS = ROOT / "eval" / "runs"
# Tokens per call (prompt + completion incl. reasoning), from earlier live Groq logs of this app:
# grading p50 ~1.4k, p90 ~1.6k, max seen ~2.5k. Planning uses the pessimistic values below.
EST_TOKENS = {"grade": 1700, "questions": 2600, "recommend": 2600}
STOP_AFTER_CONSECUTIVE_FAILURES = 3


class Stop(Exception):
    """Stop the run cleanly (quota, config); progress is already on disk."""


# ---------------------------------------------------------------- run bookkeeping
def prompts_fingerprint() -> str:
    """Hash of the prompts (with fixed inputs): any prompt/rubric change -> new fingerprint."""
    parts = [
        evaluation_prompt("data_analyst", "en", "intern", "Q?", "A."),
        evaluation_prompt("data_analyst", "en", "intern", "Q?", "A.", category="technical"),
        evaluation_prompt("data_analyst", "en", "intern", "Q?", "A.", category="behavioral"),
        question_prompt("data_analyst", "en", "intern", 7, themes=["t1", "t2"], avoid=["x"]),
        recommend_prompt("data_analyst", "en", "intern", [{"question_id": 1, "answer": "A."}]),
    ]
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False).encode()).hexdigest()[:16]


def git_state() -> str:
    try:
        head = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True,
                              text=True, timeout=10).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True,
                               text=True, timeout=10).stdout.strip()
        return f"{head}{'+uncommitted' if dirty else ''}" or "unknown"
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def provider_config(provider: Any) -> dict:
    s = get_settings()
    cfg = {"provider": provider.name, "is_mock": bool(provider.is_mock)}
    if provider.name == "groq":
        cfg.update(model=s.groq_model, reasoning_effort=s.groq_reasoning_effort or None,
                   max_completion_tokens=s.groq_max_completion_tokens, temperature=0)
    return cfg


def ensure_manifest(run_dir: Path, provider: Any, answers_path: Path) -> dict:
    """Create manifest.json, or check that an existing run uses the same data, prompts and model."""
    want = {
        **provider_config(provider),
        "dataset": answers_path.name,
        "dataset_sha256": sha256_file(answers_path),
        "subsets_sha256": sha256_file(ROOT / "eval" / "data" / "subsets_v1.json"),
        "prompts_fingerprint": prompts_fingerprint(),
        "rubric_version": RUBRIC_VERSION,
    }
    path = run_dir / "manifest.json"
    if path.exists():
        have = json.loads(path.read_text(encoding="utf-8"))
        diff = {k: (have.get(k), v) for k, v in want.items() if have.get(k) != v}
        if diff:
            raise SystemExit(f"{run_dir} was made with a different setup {diff}; use a new --run name.")
        return have
    run_dir.mkdir(parents=True, exist_ok=True)
    manifest = {**want, "created_at": now(), "code": git_state()}
    path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return manifest


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def append(path: Path, record: dict) -> None:
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


_DUR = re.compile(r"(?:(\d+(?:\.\d+)?)h)?(?:(\d+(?:\.\d+)?)m(?!s))?(?:(\d+(?:\.\d+)?)s)?(?:(\d+(?:\.\d+)?)ms)?$")


def parse_duration(text: Optional[str]) -> Optional[float]:
    """Groq reset headers such as '7.66s', '2m59.56s', '1h2m3s', '120ms' -> seconds."""
    if not text:
        return None
    m = _DUR.match(str(text).strip())
    if not m or not any(m.groups()):
        return None
    h, mi, s, ms = (float(g) if g else 0.0 for g in m.groups())
    return h * 3600 + mi * 60 + s + ms / 1000


class Caller:
    """Wraps provider calls: pacing, call budget, token-window waits, usage capture, stop rules."""

    def __init__(self, provider: Any, kind: str, sleep: float, max_calls: Optional[int],
                 reserve_requests: int, sleeper: Callable[[float], None] = time.sleep):
        self.p, self.kind, self.sleep, self.max_calls = provider, kind, sleep, max_calls
        self.reserve_requests, self.sleeper = reserve_requests, sleeper
        self.calls = 0
        self.failures_in_row = 0
        self.tokens = 0

    def __call__(self, fn: Callable[[], Any]) -> tuple[Optional[Any], dict]:
        if self.max_calls is not None and self.calls >= self.max_calls:
            raise Stop(f"call budget reached (--max-calls {self.max_calls})")
        if self.calls:
            self.sleeper(self.sleep)
        log = getattr(self.p, "usage_log", None)
        if log is not None:
            log.clear()
        self.calls += 1
        started = time.perf_counter()
        meta: dict = {"ts": now()}
        try:
            result = fn()
            self.failures_in_row = 0
        except LLMRateLimitError as e:
            meta.update(ok=False, error_type="rate_limit", error=str(e)[:300])
            raise Stop(f"rate limit from the provider (retry after ~{e.retry_after_seconds}s); "
                       "rerun the same command later to resume") from e
        except LLMConfigError as e:
            raise Stop(f"provider not configured: {e}") from e
        except LLMError as e:
            self.failures_in_row += 1
            meta.update(ok=False, error_type=type(e).__name__, error=str(e)[:300])
            result = None
        finally:
            meta["seconds"] = round(time.perf_counter() - started, 2)
            usage = list(log) if log is not None else []
            meta["usage"] = [{k: u.get(k) for k in ("prompt_tokens", "completion_tokens", "reasoning_tokens",
                                                    "total_tokens", "finish_reason")} for u in usage]
            self.tokens += sum(u.get("total_tokens") or 0 for u in usage)
            if usage and usage[-1].get("ratelimit"):
                # Groq's own quota headers (limits, remaining, reset): evidence for the run plan.
                meta["ratelimit"] = dict(usage[-1]["ratelimit"])
            self._respect_windows(usage)
        if result is not None:
            meta["ok"] = True
        if self.failures_in_row >= STOP_AFTER_CONSECUTIVE_FAILURES:
            raise Stop(f"{self.failures_in_row} failures in a row; check the provider before continuing")
        return result, meta

    def _respect_windows(self, usage: list[dict]) -> None:
        if not usage:
            return
        rl = usage[-1].get("ratelimit") or {}
        remaining_req = rl.get("x-ratelimit-remaining-requests")
        if remaining_req is not None and int(float(remaining_req)) < self.reserve_requests:
            raise Stop(f"only {remaining_req} requests left today; keeping {self.reserve_requests} for the app")
        remaining_tok = rl.get("x-ratelimit-remaining-tokens")
        if remaining_tok is not None and int(float(remaining_tok)) < EST_TOKENS[self.kind]:
            wait = parse_duration(rl.get("x-ratelimit-reset-tokens")) or 60.0
            print(f"  token window nearly used ({remaining_tok} left); waiting {wait + 1:.0f}s", flush=True)
            self.sleeper(wait + 1)


def quota(meta: dict) -> str:
    rl = meta.get("ratelimit") or {}
    if not rl:
        return ""
    return (f" [tokens left this minute: {rl.get('x-ratelimit-remaining-tokens')}, "
            f"requests left today: {rl.get('x-ratelimit-remaining-requests')}]")


# ---------------------------------------------------------------- tasks
def plan_grade(rows: list[dict], done: Counter, repeats: int, ids: Optional[list[str]]) -> list[tuple[str, int]]:
    """(answer id, attempt number) still missing to reach `repeats` successful runs per answer."""
    wanted = [r["id"] for r in rows] if ids is None else ids
    return [(i, k) for i in wanted for k in range(done[i] + 1, repeats + 1)]


def grade(provider: Any, rows: list[dict], run_dir: Path, repeats: int, ids: Optional[list[str]],
          caller: Caller) -> dict:
    out = run_dir / "grades.jsonl"
    done = Counter(x["id"] for x in read_jsonl(out) if x.get("ok"))
    by_id = {r["id"]: r for r in rows}
    todo = plan_grade(rows, done, repeats, ids)
    print(f"grade: {len(todo)} calls to make ({sum(done.values())} successful already)", flush=True)
    for aid, attempt in todo:
        r = by_id[aid]
        # The product passes the question category (it decides how STRUCTURE is judged).
        ev, meta = caller(lambda: provider.evaluate_answer(r["role"], r["language"], r["level"],
                                                           r["question"], r["answer"], category=r["category"]))
        rec = {"id": aid, "attempt": attempt, **meta}
        if ev is not None:
            rec["evaluation"] = ev.model_dump()
        append(out, rec)
        print(f"  {aid} #{attempt}: {'ok' if ev is not None else meta.get('error_type')}{quota(meta)}", flush=True)
    return {"calls": caller.calls, "tokens": caller.tokens}


def questions(provider: Any, run_dir: Path, sessions: list[list[str]], n: int, caller: Caller) -> dict:
    out = run_dir / "questions.jsonl"
    done = {x["session"] for x in read_jsonl(out) if x.get("ok")}
    for i, (role, language, level) in enumerate(sessions, 1):
        if i in done:
            continue
        # The product draws two behavioral themes at random; here the draw is seeded per session
        # so a rerun asks for the same themes.
        themes = pick_behavioral_themes(random.Random(f"themes-{i}"))
        qs, meta = caller(lambda: provider.generate_questions(role, language, level, n, themes=themes))
        rec = {"session": i, "role": role, "language": language, "level": level, "themes": themes, **meta}
        if qs is not None:
            rec["questions"] = [{"category": q.category, "text": q.text, "source": getattr(q, "source", "general")}
                                for q in qs.questions[:n]]
        append(out, rec)
        print(f"  session {i} {role}/{language}/{level}: {'ok' if qs is not None else meta.get('error_type')}{quota(meta)}",
              flush=True)
    return {"calls": caller.calls, "tokens": caller.tokens}


def recommendation_groups(rows: list[dict]) -> list[dict]:
    """One simulated candidate per (role, language): all answers of that group in id order."""
    groups: dict[tuple[str, str], list[dict]] = {}
    for r in sorted(rows, key=lambda r: r["id"]):
        groups.setdefault((r["role"], r["language"]), []).append(r)
    out = []
    for (role, language), items in sorted(groups.items()):
        levels = Counter(r["level"] for r in items)
        level = "junior" if levels["junior"] >= levels["intern"] else "intern"
        out.append({"group": f"{role}/{language}", "role": role, "language": language, "level": level,
                    "ids": [r["id"] for r in items], "rows": items})
    return out


def first_ok(run_dir: Path) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for x in read_jsonl(run_dir / "grades.jsonl"):
        if x.get("ok") and x["id"] not in out:
            out[x["id"]] = x["evaluation"]
    return out


def digest_for(group: dict, evals: dict[str, dict]) -> list[dict]:
    """Build the product's own session digest (same masking/truncation as a real session)."""
    qs, answers = [], {}
    for k, r in enumerate(group["rows"], 1):
        ev = evals[r["id"]]
        qs.append(SimpleNamespace(id=k, text=r["question"], category=r["category"], kind="base"))
        answers[k] = SimpleNamespace(text=r["answer"], relevance=ev["relevance"], structure=ev["structure"],
                                     specificity=ev["specificity"], top_fix=ev["top_fix"])
    return session_digest(qs, answers)


def recommend(provider: Any, rows: list[dict], run_dir: Path, caller: Caller) -> dict:
    out = run_dir / "recommendations.jsonl"
    done = {x["group"] for x in read_jsonl(out) if x.get("ok")}
    evals = first_ok(run_dir)
    for g in recommendation_groups(rows):
        if g["group"] in done:
            continue
        missing = [i for i in g["ids"] if i not in evals]
        if missing:
            print(f"  {g['group']}: skipped, grade these first: {missing}", flush=True)
            continue
        digest = digest_for(g, evals)
        rs, meta = caller(lambda: provider.recommend(g["role"], g["language"], g["level"], digest))
        rec = {"group": g["group"], "role": g["role"], "language": g["language"], "level": g["level"],
               "ids": g["ids"], **meta}
        if rs is not None:
            rec["recommendations"] = [r.model_dump() for r in rs.recommendations]
        append(out, rec)
        print(f"  {g['group']}: {'ok' if rs is not None else meta.get('error_type')}{quota(meta)}", flush=True)
    return {"calls": caller.calls, "tokens": caller.tokens}


# ---------------------------------------------------------------- CLI
def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("task", choices=("grade", "questions", "recommend"))
    ap.add_argument("--run", required=True, help="run name: eval/runs/<run>/")
    ap.add_argument("--provider", default=None, help="mock | groq | anthropic | openai (default: LLM_PROVIDER)")
    ap.add_argument("--answers", type=Path, default=ANSWERS)
    ap.add_argument("--repeats", type=int, default=1, help="grade: successful runs wanted per answer")
    ap.add_argument("--subset", default=None, help="grade: key in subsets_v1.json, e.g. stability_ids")
    ap.add_argument("--sleep", type=float, default=0.0, help="seconds between calls (pacing)")
    ap.add_argument("--max-calls", type=int, default=None, help="stop after this many calls in this invocation")
    ap.add_argument("--reserve-requests", type=int, default=100,
                    help="stop when the provider reports fewer requests left today")
    ap.add_argument("--runs-dir", type=Path, default=RUNS)
    ap.add_argument("--dry-run", action="store_true", help="only count the calls and tokens; no API calls")
    args = ap.parse_args(argv)

    rows = load_answers(args.answers)
    subsets = load_subsets()
    run_dir = args.runs_dir / args.run
    ids = subsets[args.subset] if args.subset else None

    if args.dry_run:
        if args.task == "grade":
            done = Counter(x["id"] for x in read_jsonl(run_dir / "grades.jsonl") if x.get("ok"))
            n = len(plan_grade(rows, done, args.repeats, ids))
        elif args.task == "questions":
            done_s = {x["session"] for x in read_jsonl(run_dir / "questions.jsonl") if x.get("ok")}
            n = len([s for s in range(1, len(subsets["question_sessions"]) + 1) if s not in done_s])
        else:
            done_g = {x["group"] for x in read_jsonl(run_dir / "recommendations.jsonl") if x.get("ok")}
            n = len([g for g in recommendation_groups(rows) if g["group"] not in done_g])
        est = n * EST_TOKENS[args.task]
        print(f"{args.task}: {n} calls, ~{est} tokens (pessimistic), ~{n * max(args.sleep, 0) / 60:.1f} min pacing")
        return 0

    provider = get_provider(args.provider)
    if provider.is_mock:
        print("MOCK PROVIDER: pipeline check only, NOT an AI quality result.")
    ensure_manifest(run_dir, provider, args.answers)
    caller = Caller(provider, args.task, args.sleep, args.max_calls, args.reserve_requests)
    try:
        if args.task == "grade":
            stats = grade(provider, rows, run_dir, args.repeats, ids, caller)
        elif args.task == "questions":
            stats = questions(provider, run_dir, subsets["question_sessions"], subsets["questions_per_session"], caller)
        else:
            stats = recommend(provider, rows, run_dir, caller)
    except Stop as e:
        print(f"STOPPED: {e}. Calls this time: {caller.calls}, tokens: {caller.tokens}.")
        return 3
    print(f"done: {stats['calls']} calls, {stats['tokens']} tokens reported by the provider -> {run_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
