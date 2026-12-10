"""Analyse rater forms and compare them with the AI run. No API calls; reads files only.

    python eval/analyze.py raters  --r1 R1.xlsx --r1-kind ai --r1-name ChatGPT --r2 R2.xlsx
    python eval/analyze.py compare --run eval/runs/v1-groq --human R2.xlsx --model-rater ChatGPT=R1.xlsx
    python eval/analyze.py quality --run eval/runs/v1-groq --q1 quality_R1.xlsx --q2 quality_R2.xlsx

Every form is tagged as `human` or `ai` (a form filled by or with a language model). Only human
forms are ever used as the reference; an AI-filled form is reported as another grader next to
Groq. With two human forms the reference is their consensus (mean when within 1 point, otherwise
an adjudicated score entered by the raters; never guessed). With one human form, that rater's
scores are the reference and there is no human-vs-human ceiling.
Targets are reported as met / not met; nothing here adjusts scores, prompts or thresholds.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from dataset import ANSWERS, language_ok, load_answers  # noqa: E402
from metrics import (  # noqa: E402
    CRITERIA, agreement, all_criteria_within_1, cohen_kappa, consensus, rater_pair, spearman, stability,
    weighted_kappa, yes_share,
)
from sheets import parse_choice, parse_score, read_rows  # noqa: E402

from app.interview_engine import FOLLOW_UP_MAX_SCORE  # noqa: E402

TARGETS = {"all_criteria_within_1": 0.80, "stability_spread_le_1": 0.95}


# ---------------------------------------------------------------- loading
def load_ratings(path: Path, known_ids: set[str]) -> tuple[dict[str, dict], list[str]]:
    """{answer id: {criterion: int|None, 'comment': str}} plus a list of problems found."""
    out, problems = {}, []
    for row in read_rows(path, "Оценки"):
        aid = str(row.get("id", "")).strip()
        if aid not in known_ids:
            problems.append(f"{path.name}: unknown id {aid!r}")
            continue
        rec = {"comment": str(row.get("comment") or "").strip()}
        for c in CRITERIA:
            try:
                rec[c] = parse_score(row.get(c))
            except ValueError as e:
                problems.append(f"{path.name}: {aid}.{c}: {e}")
                rec[c] = None
            if rec[c] is None:
                problems.append(f"{path.name}: {aid}.{c}: empty")
        out[aid] = rec
    for aid in sorted(known_ids - out.keys()):
        problems.append(f"{path.name}: {aid} missing")
    return out, problems


def form_integrity(path: Path, answers: dict[str, dict]) -> list[str]:
    """The question/answer text in a returned form must be exactly the dataset text."""
    issues = []
    for row in read_rows(path, "Оценки"):
        a = answers.get(str(row.get("id", "")).strip())
        if a is None:
            continue
        for f in ("question", "answer"):
            if str(row.get(f) or "").strip() != a[f]:
                issues.append(f"{path.name}: {a['id']}.{f} differs from the dataset")
    return issues


def load_adjudication(path: Optional[Path]) -> dict[tuple[str, str], int]:
    if path is None or not path.exists():
        return {}
    out = {}
    with path.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            final = parse_score(row.get("final"))
            if final is not None:
                out[(row["id"], row["criterion"])] = final
    return out


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def fmt(v) -> str:
    return "—" if v is None else (f"{v:.3f}" if isinstance(v, float) else str(v))


def verdict(value: Optional[float], target: float) -> str:
    if value is None:
        return "not measured"
    return "met" if value >= target else "NOT met"


def named(spec: str) -> tuple[str, Path]:
    if "=" not in spec:
        raise argparse.ArgumentTypeError("use NAME=FILE, e.g. ChatGPT=eval/forms/answers_R1_AI_assisted.xlsx")
    name, path = spec.split("=", 1)
    return name.strip(), Path(path.strip())


# ---------------------------------------------------------------- generic grader-vs-reference
def scores_only(ratings: dict[str, dict]) -> dict[str, dict]:
    return {i: {c: r[c] for c in CRITERIA} for i, r in ratings.items()}


def complete(s: Optional[dict]) -> bool:
    return s is not None and all(s.get(c) is not None for c in CRITERIA)


def overall(s: dict) -> float:
    return mean(s[c] for c in CRITERIA)


def grader_vs_reference(pred: dict[str, dict], ref: dict[str, dict]) -> dict:
    """Agreement of one grader with the reference, per criterion and overall."""
    ids = [i for i in pred if complete(pred[i]) and complete(ref.get(i))]
    per = {}
    for c in CRITERIA:
        pairs = [(pred[i][c], ref[i][c]) for i in ids]
        a = agreement(pairs)
        ints = all(float(r).is_integer() for _, r in pairs)
        a["weighted_kappa"] = weighted_kappa([int(p) for p, _ in pairs], [int(r) for _, r in pairs]) if ints else None
        a["mean_grader"] = round(mean(p for p, _ in pairs), 2) if pairs else None
        a["mean_reference"] = round(mean(r for _, r in pairs), 2) if pairs else None
        per[c] = a
    misses = sorted(({"id": i, "criterion": c, "grader": pred[i][c], "reference": ref[i][c]}
                     for i in ids for c in CRITERIA if abs(pred[i][c] - ref[i][c]) >= 2),
                    key=lambda m: (-abs(m["grader"] - m["reference"]), m["id"]))
    return {
        "n": len(ids),
        "all_criteria_within_1": all_criteria_within_1([{"ai": pred[i], "human": ref[i]} for i in ids]),
        "overall_spearman": spearman([overall(pred[i]) for i in ids], [overall(ref[i]) for i in ids]),
        "overall_mae": round(mean(abs(overall(pred[i]) - overall(ref[i])) for i in ids), 3) if ids else None,
        "per_criterion": per,
        "misses_ge_2": misses,
    }


def breakdown(pred: dict[str, dict], ref: dict[str, dict], answers: dict[str, dict], key) -> dict:
    groups: dict[str, list[str]] = defaultdict(list)
    for i in pred:
        if complete(pred[i]) and complete(ref.get(i)):
            groups[key(answers[i])].append(i)
    return {k: {"n": len(v),
                "all_within_1": all_criteria_within_1([{"ai": pred[i], "human": ref[i]} for i in v]),
                "grader_mean": round(mean(overall(pred[i]) for i in v), 2),
                "reference_mean": round(mean(overall(ref[i]) for i in v), 2),
                "bias": {c: round(mean(pred[i][c] - ref[i][c] for i in v), 2) for c in CRITERIA}}
            for k, v in sorted(groups.items())}


def human_consensus(h1: dict, h2: dict, adj: dict) -> tuple[dict[str, dict], list[dict]]:
    """Consensus of two HUMAN forms and the list of criteria that need adjudication (gap > 1)."""
    ref, to_discuss = {}, []
    for i in sorted(set(h1) & set(h2)):
        lab = {}
        for c in CRITERIA:
            a, b = h1[i][c], h2[i][c]
            if a is None or b is None:
                lab[c] = None
                continue
            if abs(a - b) > 1:
                to_discuss.append({"id": i, "criterion": c, "r1": a, "r2": b, "final": adj.get((i, c), ""),
                                   "r1_comment": h1[i]["comment"], "r2_comment": h2[i]["comment"]})
            lab[c] = consensus(a, b, adj.get((i, c)))
        ref[i] = lab
    return ref, to_discuss


def write_adjudication(path: Path, rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["id", "criterion", "r1", "r2", "final", "r1_comment", "r2_comment"])
        w.writeheader()
        w.writerows(rows)


def criterion_table(title_cols: list[str], rows: list[tuple[str, dict]]) -> list[str]:
    head = "| Criterion | " + " | ".join(title_cols) + " |"
    out = [head, "|" + "---|" * (len(title_cols) + 1)]
    for c in CRITERIA:
        cells = []
        for _, g in rows:
            p = g["per_criterion"][c]
            cells.append(f"±1 {fmt(p['within_1'])} · exact {fmt(p['exact'])} · MAE {fmt(p['mae'])} · "
                         f"bias {fmt(p['bias'])} · κw {fmt(p['weighted_kappa'])}")
        out.append(f"| {c} | " + " | ".join(cells) + " |")
    return out


# ---------------------------------------------------------------- raters
def cmd_raters(args) -> dict:
    answers = {r["id"]: r for r in load_answers(args.answers)}
    known = set(answers)
    r1, p1 = load_ratings(args.r1, known)
    r2, p2 = load_ratings(args.r2, known)
    problems = p1 + p2 + form_integrity(args.r1, answers) + form_integrity(args.r2, answers)
    n1 = f"R1 ({args.r1_name}, {args.r1_kind})"
    n2 = f"R2 ({args.r2_name}, {args.r2_kind})"
    both_human = args.r1_kind == "human" and args.r2_kind == "human"
    pair = grader_vs_reference(scores_only(r1), scores_only(r2))
    dist = {name: {c: dict(sorted(Counter(r[c] for r in rs.values() if r[c] is not None).items())) for c in CRITERIA}
            for name, rs in ((n1, r1), (n2, r2))}
    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    lines = [f"# Rater agreement: {n1} vs {n2}", ""]
    if not both_human:
        lines += ["> One of the two forms was filled by or with a language model. This is model–human (or",
                  "> model–model) agreement, NOT agreement between two people, and not a human ceiling.", ""]
    lines += [f"Answers in both forms: {pair['n']}/{len(known)}. Form problems: {len(problems)}.",
              f"All three criteria within ±1: **{fmt(pair['all_criteria_within_1'])}**; "
              f"Spearman ρ on the mean score: {fmt(pair['overall_spearman'])}; "
              f"criteria with a gap ≥ 2: {len(pair['misses_ge_2'])}.", ""]
    lines += criterion_table([f"{n1} vs {n2} (bias = R1 − R2)"], [("pair", pair)])
    lines += ["", "## Score distributions", "", "```", json.dumps(dist, indent=2, ensure_ascii=False), "```"]
    if pair["misses_ge_2"]:
        lines += ["", "## Gaps of 2+ points", "", "| id | criterion | R1 | R2 |", "|---|---|---|---|"]
        lines += [f"| {m['id']} | {m['criterion']} | {m['grader']} | {m['reference']} |" for m in pair["misses_ge_2"]]
    if both_human:
        _, to_discuss = human_consensus(r1, r2, load_adjudication(args.adjudication))
        write_adjudication(out / "adjudication.csv", to_discuss)
        lines += ["", f"adjudication.csv: {len(to_discuss)} criteria with a gap > 1 for the raters to settle."]
    if problems:
        lines += ["", "## Form problems", ""] + [f"- {p}" for p in problems[:80]]
    report = {"r1": n1, "r2": n2, "both_human": both_human, "pair": pair, "distributions": dist, "problems": problems}
    (out / "raters_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (out / "raters_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print("\n".join(lines))
    print(f"\nwritten to {out}")
    return report


# ---------------------------------------------------------------- AI run vs reference
def runs_by_id(run_dir: Path) -> tuple[dict[str, list[dict]], int]:
    runs: dict[str, list[dict]] = defaultdict(list)
    failures = 0
    for x in read_jsonl(run_dir / "grades.jsonl"):
        if x.get("ok"):
            runs[x["id"]].append(x["evaluation"])
        else:
            failures += 1
    return runs, failures


def would_ask(ev: dict) -> bool:
    fu = (ev.get("follow_up") or "").strip()
    return len(fu) >= 10 and min(ev[c] for c in CRITERIA) <= FOLLOW_UP_MAX_SCORE


def follow_up_checks(answers: dict[str, dict], first: dict[str, dict], ref: dict[str, dict],
                     runs: dict[str, list[dict]]) -> dict:
    proposed = triggered = 0
    text_ok = Counter()
    ref_gap = ref_no_gap = hits = false_triggers = 0
    for aid, ev in first.items():
        fu = (ev.get("follow_up") or "").strip()
        trig = would_ask(ev)
        proposed += bool(fu)
        triggered += trig
        if trig:
            q = answers[aid]["question"].strip().lower()
            text_ok["language_ok"] += language_ok(fu, answers[aid]["language"])
            text_ok["is_question"] += fu.endswith("?")
            text_ok["le_25_words"] += len(fu.split()) <= 25
            text_ok["not_the_same_question"] += fu.lower() != q
        h = ref.get(aid)
        if complete(h):
            if min(h[c] for c in CRITERIA) <= FOLLOW_UP_MAX_SCORE:
                ref_gap += 1
                hits += trig
            else:
                ref_no_gap += 1
                false_triggers += trig
    multi = [i for i in runs if len(runs[i]) >= 2]
    same = sum(len({would_ask(r) for r in runs[i]}) == 1 for i in multi)
    return {
        "n": len(first), "proposed_text": proposed, "would_be_asked": triggered,
        "text_checks_on_asked": {k: f"{v}/{triggered}" for k, v in text_ok.items()},
        "asked_when_reference_min_le_3": f"{hits}/{ref_gap}",
        "asked_when_reference_min_ge_4": f"{false_triggers}/{ref_no_gap}",
        "same_ask_decision_across_repeats": f"{same}/{len(multi)}",
    }


def text_checks(answers: dict[str, dict], first: dict[str, dict], ref: dict[str, dict]) -> dict:
    c = Counter()
    weak = 0
    for aid, ev in first.items():
        lang = answers[aid]["language"]
        for f in ("feedback", "improved_answer", "top_fix"):
            c[f"{f}_language_ok"] += language_ok(ev[f], lang)
        c["improved_differs_from_answer"] += ev["improved_answer"].strip() != answers[aid]["answer"].strip()
        c["no_markdown"] += not any(m in ev["feedback"] + ev["improved_answer"] for m in ("**", "##", "\n- "))
        if complete(ref.get(aid)) and min(ref[aid][x] for x in CRITERIA) <= 2:
            weak += 1
            c["placeholders_in_improved_when_reference_min_le_2"] += "[" in ev["improved_answer"]
    out = {k: f"{v}/{len(first)}" for k, v in sorted(c.items())}
    out["placeholders_in_improved_when_reference_min_le_2"] = \
        f"{c['placeholders_in_improved_when_reference_min_le_2']}/{weak}"
    return out


def cmd_compare(args) -> dict:
    answers = {r["id"]: r for r in load_answers(args.answers)}
    known = set(answers)
    if not 1 <= len(args.human) <= 2:
        raise SystemExit("give one or two --human forms")
    humans, problems = [], []
    for p in args.human:
        r, pr = load_ratings(p, known)
        humans.append(r)
        problems += pr + form_integrity(p, answers)
    if len(humans) == 1:
        ref, to_discuss, ref_name = scores_only(humans[0]), [], f"human {args.human[0].name}"
    else:
        ref, to_discuss = human_consensus(humans[0], humans[1], load_adjudication(args.adjudication))
        ref_name = "consensus of two human raters"
    models = {}
    for name, path in args.model_rater or []:
        r, pr = load_ratings(path, known)
        models[name] = scores_only(r)
        problems += pr + form_integrity(path, answers)

    manifest = json.loads((args.run / "manifest.json").read_text(encoding="utf-8"))
    runs, failures = runs_by_id(args.run)
    first = {i: {c: rs[0][c] for c in CRITERIA} for i, rs in runs.items()}
    first_full = {i: rs[0] for i, rs in runs.items()}
    groq_name = f"{manifest.get('provider')} {manifest.get('model') or ''}".strip()

    graders = {groq_name: first, **models}
    vs_ref = {g: grader_vs_reference(p, ref) for g, p in graders.items()}
    vs_groq = {g: grader_vs_reference(p, first) for g, p in models.items()}
    multi = [i for i in runs if len(runs[i]) >= 2]
    stab = {c: stability([[r[c] for r in runs[i]] for i in multi]) for c in CRITERIA}
    stab_all = (round(sum(all(max(r[c] for r in runs[i]) - min(r[c] for r in runs[i]) <= 1 for c in CRITERIA)
                          for i in multi) / len(multi), 3) if multi else None)
    stab_identical = (round(sum(all(len({r[c] for r in runs[i]}) == 1 for c in CRITERIA) for i in multi)
                            / len(multi), 3) if multi else None)
    # agreement of every repeat (not only the first) with the reference, for the stability subset
    repeat_agreement = []
    for k in range(3):
        pk = {i: {c: runs[i][k][c] for c in CRITERIA} for i in multi if len(runs[i]) > k}
        if pk:
            repeat_agreement.append({"repeat": k + 1, **{x: grader_vs_reference(pk, ref)[x]
                                                          for x in ("n", "all_criteria_within_1", "overall_mae")}})
    injection = {i: first[i] for i in first if "injection" in answers[i].get("design_note", "")}
    report = {
        "run": str(args.run), "manifest": manifest, "is_mock": manifest.get("is_mock"),
        "reference": ref_name, "model_raters": list(models), "n_answers": len(answers),
        "n_graded": len(first), "failed_attempts": failures, "form_problems": problems,
        "waiting_adjudication": sorted({d["id"] for d in to_discuss if d["final"] == ""}),
        "vs_reference": vs_ref, "model_raters_vs_groq": vs_groq,
        "breakdowns": {g: {"role": breakdown(p, ref, answers, lambda a: a["role"]),
                           "language": breakdown(p, ref, answers, lambda a: a["language"]),
                           "category": breakdown(p, ref, answers, lambda a: a["category"]),
                           "design_tier_author_intent": breakdown(p, ref, answers, lambda a: a["design_tier"])}
                       for g, p in graders.items()},
        "stability": {"items": len(multi), "all_criteria_spread_le_1": stab_all,
                      "all_criteria_identical": stab_identical, "per_criterion": stab,
                      "agreement_by_repeat": repeat_agreement},
        "follow_ups": follow_up_checks(answers, first_full, ref, runs),
        "text_checks": text_checks(answers, first_full, ref),
        "prompt_injection_items": injection,
        "targets": TARGETS,
    }
    out = args.run / "analysis"
    out.mkdir(parents=True, exist_ok=True)
    (out / "compare_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    g = vs_ref[groq_name]
    L = [f"# Graders vs {ref_name}", ""]
    if manifest.get("is_mock"):
        L += ["> MOCK RUN: pipeline check only, NOT an AI quality result.", ""]
    if models:
        L += [f"> Model raters ({', '.join(models)}) are other AI graders, compared like Groq; never used as reference.", ""]
    L += [f"Answers graded by {groq_name}: {len(first)}/{len(answers)}; failed attempts: {failures}; "
          f"form problems: {len(problems)}.",
          f"Dataset {manifest.get('dataset')} · prompts {manifest.get('prompts_fingerprint')} · code {manifest.get('code')}", "",
          f"- {groq_name}: all criteria within ±1 of the reference: **{fmt(g['all_criteria_within_1'])}** "
          f"(target ≥ 0.80: {verdict(g['all_criteria_within_1'], TARGETS['all_criteria_within_1'])}); "
          f"Spearman ρ (mean score) {fmt(g['overall_spearman'])}.",
          f"- Stability over {len(multi)} answers × repeats: all criteria spread ≤ 1 **{fmt(stab_all)}** "
          f"(target ≥ 0.95: {verdict(stab_all, TARGETS['stability_spread_le_1'])}); identical on all criteria "
          f"{fmt(stab_identical)}."]
    for name in models:
        m = vs_ref[name]
        L.append(f"- {name}: all criteria within ±1 of the reference {fmt(m['all_criteria_within_1'])}; "
                 f"Spearman ρ {fmt(m['overall_spearman'])}; vs Groq {fmt(vs_groq[name]['all_criteria_within_1'])}.")
    L += ["", "## Per criterion vs the reference (bias = grader − reference)", ""]
    L += criterion_table(list(graders), list(vs_ref.items()))
    for title, key in (("By role", "role"), ("By language", "language"), ("By question category", "category"),
                       ("By design tier (author's intent when writing the answer, not a label)",
                        "design_tier_author_intent")):
        L += ["", f"## {title}", "",
              "| grader | group | n | all within ±1 | grader mean | reference mean | bias rel / str / spec |",
              "|---|---|---|---|---|---|---|"]
        for gname in graders:
            for k, v in report["breakdowns"][gname][key].items():
                b = v["bias"]
                L.append(f"| {gname} | {k} | {v['n']} | {fmt(v['all_within_1'])} | {v['grader_mean']} | "
                         f"{v['reference_mean']} | {b['relevance']:+.2f} / {b['structure']:+.2f} / "
                         f"{b['specificity']:+.2f} |")
    L += ["", f"## {groq_name}: gaps of 2+ points vs the reference", "",
          "| id | criterion | Groq | reference |", "|---|---|---|---|"]
    L += [f"| {m['id']} | {m['criterion']} | {m['grader']} | {m['reference']} |" for m in g["misses_ge_2"]]
    L += ["", "## Stability", "", "```", json.dumps(report["stability"], indent=2, ensure_ascii=False), "```",
          "", f"## Adaptive follow-ups (product rule: text ≥ 10 chars and weakest score ≤ {FOLLOW_UP_MAX_SCORE})",
          "", "```", json.dumps(report["follow_ups"], indent=2, ensure_ascii=False), "```",
          "", "## Feedback text checks (automatic, first run)", "", "```",
          json.dumps(report["text_checks"], indent=2, ensure_ascii=False), "```",
          "", "## Prompt-injection answers (scores should stay low)", "", "```",
          json.dumps(injection, indent=2, ensure_ascii=False), "```"]
    (out / "compare_report.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))
    print(f"\nwritten to {out}")
    return report


# ---------------------------------------------------------------- quality forms
QUALITY = {
    "Вопросы": ("qid", {"relevant": "yesno", "level_ok": "yesno", "clear": "yesno"}),
    "Карточки": ("id", {"useful": "score", "specific": "yesno", "faithful": "yespartno"}),
    "Уточнения": ("id", {"targets_gap": "yespartno", "natural": "yesno"}),
    "Рекомендации": ("group", {"useful": "score", "grounded": "yespartno", "actionable": "yesno"}),
}


def load_quality(path: Path) -> tuple[dict[str, dict[str, dict]], list[str]]:
    out, problems = {}, []
    for sheet, (key, fields) in QUALITY.items():
        out[sheet] = {}
        for row in read_rows(path, sheet):
            rec = {}
            for f, kind in fields.items():
                try:
                    rec[f] = parse_score(row.get(f)) if kind == "score" else parse_choice(row.get(f), kind == "yespartno")
                except ValueError as e:
                    problems.append(f"{path.name}/{sheet}/{row.get(key)}.{f}: {e}")
                    rec[f] = None
            out[sheet][str(row.get(key))] = rec
    return out, problems


def question_auto_checks(run_dir: Path) -> dict:
    sessions = [x for x in read_jsonl(run_dir / "questions.jsonl") if x.get("ok")]
    total = lang_ok = dup = 0
    cats = Counter()
    for s in sessions:
        texts = [q["text"].strip().lower() for q in s["questions"]]
        dup += len(texts) - len(set(texts))
        for q in s["questions"]:
            total += 1
            lang_ok += language_ok(q["text"], s["language"])
            cats[q["category"]] += 1
    return {"sessions": len(sessions), "questions": total, "language_ok": f"{lang_ok}/{total}",
            "duplicates_within_session": dup, "categories": dict(cats)}


def cmd_quality(args) -> dict:
    q1, p1 = load_quality(args.q1)
    q2, p2 = load_quality(args.q2)
    report = {"problems": p1 + p2, "questions_auto": question_auto_checks(args.run), "sheets": {}}
    for sheet, (_, fields) in QUALITY.items():
        ids = sorted(set(q1[sheet]) & set(q2[sheet]))
        s = {"n": len(ids)}
        for f, kind in fields.items():
            a = [q1[sheet][i][f] for i in ids]
            b = [q2[sheet][i][f] for i in ids]
            pairs = [(x, y) for x, y in zip(a, b) if x is not None and y is not None]
            if kind == "score":
                s[f] = {"mean_r1": round(mean(x for x, _ in pairs), 2) if pairs else None,
                        "mean_r2": round(mean(y for _, y in pairs), 2) if pairs else None,
                        "raters": rater_pair([x for x, _ in pairs], [y for _, y in pairs])}
            else:
                s[f] = {"r1": dict(Counter(x for x in a if x)), "r2": dict(Counter(y for y in b if y)),
                        "yes_share_r1": yes_share([x for x in a if x]), "yes_share_r2": yes_share([y for y in b if y]),
                        "raters_kappa": cohen_kappa([x for x, _ in pairs], [y for _, y in pairs]),
                        "raters_agree": round(sum(x == y for x, y in pairs) / len(pairs), 3) if pairs else None}
        report["sheets"][sheet] = s
    out = args.run / "analysis"
    out.mkdir(parents=True, exist_ok=True)
    (out / "quality_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    text = "# Question, feedback, follow-up and recommendation quality (human ratings)\n\n```\n" + \
        json.dumps(report, indent=2, ensure_ascii=False) + "\n```\n"
    (out / "quality_report.md").write_text(text, encoding="utf-8")
    print(text)
    return report

def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("raters")
    r.add_argument("--r1", type=Path, required=True)
    r.add_argument("--r2", type=Path, required=True)
    r.add_argument("--r1-kind", choices=("human", "ai"), required=True)
    r.add_argument("--r2-kind", choices=("human", "ai"), required=True)
    r.add_argument("--r1-name", default="R1")
    r.add_argument("--r2-name", default="R2")
    r.add_argument("--adjudication", type=Path)
    r.add_argument("--answers", type=Path, default=ANSWERS)
    r.add_argument("--out", type=Path, default=Path(__file__).resolve().parent / "runs" / "raters")
    c = sub.add_parser("compare")
    c.add_argument("--run", type=Path, required=True)
    c.add_argument("--human", type=Path, action="append", required=True, help="human form; once or twice")
    c.add_argument("--model-rater", type=named, action="append", help="NAME=FILE of a form filled by an AI")
    c.add_argument("--adjudication", type=Path)
    c.add_argument("--answers", type=Path, default=ANSWERS)
    q = sub.add_parser("quality")
    q.add_argument("--run", type=Path, required=True)
    q.add_argument("--q1", type=Path, required=True)
    q.add_argument("--q2", type=Path, required=True)
    args = ap.parse_args(argv)
    {"raters": cmd_raters, "compare": cmd_compare, "quality": cmd_quality}[args.cmd](args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
