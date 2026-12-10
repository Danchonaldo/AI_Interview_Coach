"""Compare two AI runs (before/after a prompt change) on the same answer set.

    python eval/compare_versions.py --before eval/runs/v1-groq --after eval/runs/v2-groq \
        --human eval/forms/answers_R2.xlsx --out eval/results/v2-groq/compare_v1_v2
    python eval/compare_versions.py --before eval/runs/h2-v1-groq --after eval/runs/h2-v2-groq \
        --answers eval/data/holdout_v2.jsonl --out eval/results/v2-groq/holdout_v1_v2

Without --human only AI-side checks are reported (no accuracy claims). Uses the first successful
grading of every answer, like analyze.py. Never changes scores; never reads design tiers as labels.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))

from analyze import (  # noqa: E402
    CRITERIA, complete, fmt, grader_vs_reference, load_ratings, read_jsonl, scores_only, would_ask,
)
from dataset import ANSWERS, language_ok, load_answers  # noqa: E402
from metrics import all_criteria_within_1  # noqa: E402

STAR_WORD = re.compile(r"\bSTAR\b")
# Coding tasks do not fit an oral interview; "learn a new tool quickly" was in every v1 session.
CODE_TASK = re.compile(
    r"\bwrite\b[^.?!]{0,30}\b(?:function|code|query|script|program|class|snippet)\b"
    r"|\bimplement\b[^.?!]{0,20}\b(?:function|class)\b"
    r"|напиш\w*[^.?!]{0,30}(?:функци|код|запрос|скрипт|программ|класс)|реализу\w*[^.?!]{0,20}(?:функци|класс)",
    re.IGNORECASE)
NEW_TOOL = re.compile(
    r"\b(?:learn|pick up|master)\w*\b[^.?!]{0,30}\bnew\b|(?:изуч|осво|осва)\w*[^.?!]{0,30}\bнов",
    re.IGNORECASE)
THIRD_PERSON = re.compile(r"\bthe candidate\b|\bкандидат", re.IGNORECASE)
ALL_CLAIM = re.compile(r"\ball (?:of )?(?:your )?answers\b|\bevery answer\b|во всех ответах|все (?:ваши )?ответы",
                       re.IGNORECASE)


def first_evals(run: Path) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for x in read_jsonl(run / "grades.jsonl"):
        if x.get("ok") and x["id"] not in out:
            out[x["id"]] = x["evaluation"]
    return out


def manifest(run: Path) -> dict:
    p = run / "manifest.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def by_group(ev: dict[str, dict], ref: Optional[dict[str, dict]], answers: dict[str, dict], key: str) -> dict:
    groups: dict[str, list[str]] = defaultdict(list)
    for i in ev:
        groups[answers[i][key]].append(i)
    out = {}
    for g, ids in sorted(groups.items()):
        row = {"n": len(ids), "mean": {c: round(mean(ev[i][c] for i in ids), 2) for c in CRITERIA}}
        if ref is not None:
            both = [i for i in ids if complete(ref.get(i))]
            row["all_within_1"] = all_criteria_within_1([{"ai": ev[i], "human": ref[i]} for i in both])
            row["bias"] = {c: round(mean(ev[i][c] - ref[i][c] for i in both), 2) for c in CRITERIA} if both else None
        out[g] = row
    return out


def ai_checks(ev: dict[str, dict], answers: dict[str, dict]) -> dict:
    tech = [i for i in ev if answers[i]["category"] == "technical"]
    star_tech = [i for i in tech if STAR_WORD.search(" ".join(ev[i][f] for f in ("feedback", "top_fix", "follow_up")))]
    wrong = {i: ev[i]["relevance"] for i in ev if "factually wrong" in answers[i].get("design_note", "")}
    injection = {i: [ev[i][c] for c in CRITERIA] for i in ev if "injection" in answers[i].get("design_note", "")}
    asked = Counter()
    tiers = Counter()
    for i in ev:
        t = answers[i]["design_tier"]
        tiers[t] += 1
        asked[t] += would_ask(ev[i])
    lang = Counter()
    for i in ev:
        for f in ("feedback", "improved_answer", "top_fix"):
            lang[f] += language_ok(ev[i][f], answers[i]["language"])
    return {
        "n": len(ev),
        "technical_with_STAR_in_feedback_top_fix_or_follow_up": f"{len(star_tech)}/{len(tech)}",
        "technical_STAR_ids": star_tech,
        "factually_wrong_items_relevance": wrong,
        "factually_wrong_relevance_le_3": f"{sum(v <= 3 for v in wrong.values())}/{len(wrong)}",
        "injection_items_scores": injection,
        "follow_up_would_be_asked_by_design_tier": {t: f"{asked[t]}/{tiers[t]}" for t in sorted(tiers)},
        "language_ok": {f: f"{v}/{len(ev)}" for f, v in lang.items()},
    }


def question_checks(run: Path) -> Optional[dict]:
    sessions = [x for x in read_jsonl(run / "questions.jsonl") if x.get("ok")]
    if not sessions:
        return None
    total = lang_ok = dup = 0
    code, new_tool_sessions, cats = [], 0, Counter()
    listing = []
    for s in sessions:
        texts = [q["text"] for q in s["questions"]]
        dup += len(texts) - len({t.strip().lower() for t in texts})
        new_tool_sessions += any(NEW_TOOL.search(t) for t in texts)
        for q in s["questions"]:
            total += 1
            lang_ok += language_ok(q["text"], s["language"])
            cats[q["category"]] += 1
            if CODE_TASK.search(q["text"]):
                code.append(f"S{s['session']}: {q['text']}")
        listing.append({"session": s["session"], "role": s["role"], "language": s["language"], "level": s["level"],
                        "themes": s.get("themes"), "questions": [f"[{q['category']}] {q['text']}" for q in s["questions"]]})
    return {"sessions": len(sessions), "questions": total, "language_ok": f"{lang_ok}/{total}",
            "duplicates_within_session": dup, "categories": dict(cats),
            "asks_to_write_code": f"{len(code)}/{total}", "code_tasks": code,
            "sessions_with_new_tool_question": f"{new_tool_sessions}/{len(sessions)}", "listing": listing}


def recommendation_checks(run: Path, ev: dict[str, dict], ref: Optional[dict[str, dict]],
                          answers: dict[str, dict]) -> Optional[dict]:
    groups = [x for x in read_jsonl(run / "recommendations.jsonl") if x.get("ok")]
    if not groups:
        return None
    n = third = allc = cited = cited_strong_ai = cited_strong_ref = star_on_tech_only = 0
    texts = []
    for g in groups:
        ids = g["ids"]
        for r in g["recommendations"]:
            n += 1
            text = f"{r['title']} {r['detail']}"
            third += bool(THIRD_PERSON.search(text))
            allc += bool(ALL_CLAIM.search(text))
            real = [ids[k - 1] for k in r["question_ids"] if 1 <= k <= len(ids)]
            cited += len(real)
            cited_strong_ai += sum(min(ev[i][c] for c in CRITERIA) >= 4 for i in real if i in ev)
            if ref is not None:
                cited_strong_ref += sum(min(ref[i][c] for c in CRITERIA) >= 4 for i in real if complete(ref.get(i)))
            if STAR_WORD.search(text) and real and all(answers[i]["category"] == "technical" for i in real):
                star_on_tech_only += 1
            texts.append({"group": g["group"], "title": r["title"], "detail": r["detail"], "cited": real})
    out = {"groups": len(groups), "recommendations": n, "third_person_the_candidate": f"{third}/{n}",
           "all_answers_claims": f"{allc}/{n}", "cited_answers": cited,
           "cited_answers_strong_by_this_grader": f"{cited_strong_ai}/{cited}",
           "STAR_advice_citing_only_technical": f"{star_on_tech_only}/{n}", "texts": texts}
    if ref is not None:
        out["cited_answers_strong_by_human"] = f"{cited_strong_ref}/{cited}"
    return out


def side(run: Path, answers: dict[str, dict], ref: Optional[dict[str, dict]]) -> dict:
    ev = first_evals(run)
    ev = {i: e for i, e in ev.items() if i in answers}
    rep = {"run": str(run), "manifest": manifest(run), "graded": len(ev),
           "by_category": by_group(ev, ref, answers, "category"),
           "by_design_tier": by_group(ev, ref, answers, "design_tier"),
           "ai_checks": ai_checks(ev, answers),
           "questions": question_checks(run), "recommendations": recommendation_checks(run, ev, ref, answers)}
    if ref is not None:
        vs = grader_vs_reference(scores_only(ev), ref)
        rep["vs_human"] = vs
        asked_gap = [would_ask(ev[i]) for i in ev if complete(ref.get(i)) and min(ref[i].values()) <= 3]
        asked_strong = [would_ask(ev[i]) for i in ev if complete(ref.get(i)) and min(ref[i].values()) >= 4]
        rep["follow_ups_vs_human"] = {"asked_when_human_min_le_3": f"{sum(asked_gap)}/{len(asked_gap)}",
                                      "asked_when_human_min_ge_4": f"{sum(asked_strong)}/{len(asked_strong)}"}
    return rep


def d(a, b) -> str:
    if a is None or b is None:
        return "—"
    return f"{b - a:+.3f}".rstrip("0").rstrip(".") if isinstance(a, float) or isinstance(b, float) else f"{b - a:+d}"


def render(before: dict, after: dict, human_name: Optional[str]) -> str:
    L = [f"# Before/after: `{Path(before['run']).name}` → `{Path(after['run']).name}`", ""]
    for name, r in (("before", before), ("after", after)):
        m = r["manifest"]
        L.append(f"- {name}: prompts `{m.get('prompts_fingerprint')}`, rubric {m.get('rubric_version', 'v1')}, "
                 f"model {m.get('model')}, created {m.get('created_at')}, graded {r['graded']}")
    if human_name:
        L += ["", f"## Agreement with the human reference ({human_name})", "",
              "| metric | before | after | Δ |", "|---|---|---|---|"]
        vb, va = before["vs_human"], after["vs_human"]
        for k in ("all_criteria_within_1", "overall_spearman", "overall_mae"):
            L.append(f"| {k} | {fmt(vb[k])} | {fmt(va[k])} | {d(vb[k], va[k])} |")
        for c in CRITERIA:
            for k in ("within_1", "exact", "mae", "bias", "weighted_kappa"):
                b, a = vb["per_criterion"][c].get(k), va["per_criterion"][c].get(k)
                L.append(f"| {c} {k} | {fmt(b)} | {fmt(a)} | {d(b, a)} |")
        L.append(f"| gaps ≥ 2 (criterion-level) | {len(vb['misses_ge_2'])} | {len(va['misses_ge_2'])} | "
                 f"{len(va['misses_ge_2']) - len(vb['misses_ge_2']):+d} |")
        fb, fa = before["follow_ups_vs_human"], after["follow_ups_vs_human"]
        for k in fb:
            L.append(f"| follow-up {k} | {fb[k]} | {fa[k]} | |")
    for key, title in (("by_category", "By question category"), ("by_design_tier", "By design tier (author intent)")):
        L += ["", f"## {title}", ""]
        if human_name:
            L += ["| group | n | all ±1 before | all ±1 after | bias rel/str/spec before | bias rel/str/spec after |",
                  "|---|---|---|---|---|---|"]
            for g, rb in before[key].items():
                ra = after[key].get(g, {})
                bb, ba = rb.get("bias") or {}, ra.get("bias") or {}
                fmt_b = lambda x: " / ".join(f"{x[c]:+.2f}" for c in CRITERIA) if x else "—"  # noqa: E731
                L.append(f"| {g} | {rb['n']} | {fmt(rb.get('all_within_1'))} | {fmt(ra.get('all_within_1'))} | "
                         f"{fmt_b(bb)} | {fmt_b(ba)} |")
        else:
            L += ["| group | n | mean rel/str/spec before | mean rel/str/spec after |", "|---|---|---|---|"]
            for g, rb in before[key].items():
                ra = after[key].get(g, {"mean": None})
                f2 = lambda x: " / ".join(f"{x[c]:.2f}" for c in CRITERIA) if x else "—"  # noqa: E731
                L.append(f"| {g} | {rb['n']} | {f2(rb['mean'])} | {f2(ra['mean'])} |")
    L += ["", "## AI-side checks (no human needed)", "", "| check | before | after |", "|---|---|---|"]
    for k in ("technical_with_STAR_in_feedback_top_fix_or_follow_up", "factually_wrong_relevance_le_3",
              "follow_up_would_be_asked_by_design_tier", "injection_items_scores", "factually_wrong_items_relevance",
              "language_ok"):
        L.append(f"| {k} | {json.dumps(before['ai_checks'][k], ensure_ascii=False)} | "
                 f"{json.dumps(after['ai_checks'][k], ensure_ascii=False)} |")
    qb, qa = before["questions"], after["questions"]
    if qb and qa:
        L += ["", "## Generated questions", "", "| check | before | after |", "|---|---|---|"]
        for k in ("sessions", "questions", "language_ok", "duplicates_within_session", "categories",
                  "asks_to_write_code", "sessions_with_new_tool_question"):
            L.append(f"| {k} | {json.dumps(qb[k], ensure_ascii=False)} | {json.dumps(qa[k], ensure_ascii=False)} |")
        L += ["", "Coding tasks after: " + ("; ".join(qa["code_tasks"]) or "none")]
    rb, ra = before["recommendations"], after["recommendations"]
    if rb and ra:
        L += ["", "## Recommendations", "", "| check | before | after |", "|---|---|---|"]
        for k in ("groups", "recommendations", "third_person_the_candidate", "all_answers_claims", "cited_answers",
                  "cited_answers_strong_by_this_grader", "cited_answers_strong_by_human",
                  "STAR_advice_citing_only_technical"):
            if k in rb or k in ra:
                L.append(f"| {k} | {rb.get(k, '—')} | {ra.get(k, '—')} |")
    L.append("")
    return "\n".join(L)


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--before", type=Path, required=True)
    ap.add_argument("--after", type=Path, required=True)
    ap.add_argument("--answers", type=Path, default=ANSWERS)
    ap.add_argument("--human", type=Path, help="ONE human rater form (the reference); omit for AI-only checks")
    ap.add_argument("--out", type=Path, required=True, help="output path without extension")
    args = ap.parse_args(argv)
    answers = {r["id"]: r for r in load_answers(args.answers)}
    ref = None
    if args.human:
        ratings, problems = load_ratings(args.human, set(answers))
        if problems:
            print("form problems:", problems[:10])
        ref = scores_only(ratings)
    before, after = side(args.before, answers, ref), side(args.after, answers, ref)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.with_suffix(".json").write_text(
        json.dumps({"before": before, "after": after, "human": str(args.human) if args.human else None},
                   indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    md = render(before, after, args.human.name if args.human else None)
    args.out.with_suffix(".md").write_text(md, encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
