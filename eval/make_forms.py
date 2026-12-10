"""Create the rater forms (.xlsx) for independent human evaluation.

    python eval/make_forms.py answers                      # eval/forms/answers_R1.xlsx, answers_R2.xlsx
    python eval/make_forms.py quality --run eval/runs/<name>   # quality_R1.xlsx, quality_R2.xlsx

Every rater gets their own file with the same items in a different (seeded) order and EMPTY
rating cells. Forms never show AI scores or the author's design tier. Nothing here calls an LLM.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from dataset import ROOT, load_answers, load_subsets  # noqa: E402
from sheets import Col, write_form  # noqa: E402

from app.interview_engine import FOLLOW_UP_MAX_SCORE  # noqa: E402
from app.rubric import RUBRIC_TEXT  # noqa: E402
from app.schemas import ROLE_LABELS  # noqa: E402

FORMS = ROOT / "eval" / "forms"
RATERS = ("R1", "R2")
SEEDS = {"R1": 101, "R2": 202}
LANG = {"en": "EN", "ru": "RU"}

ANSWERS_INFO = """Оценка ответов по рубрике — инструкция для оценщика {rater}
Это ваш личный файл. Второй участник команды оценивает те же 60 ответов в другом порядке в своём файле.
1. Оценивайте самостоятельно: не обсуждайте ответы и оценки, пока оба файла не сданы.
2. Не смотрите оценки ИИ (Groq) и результаты прогонов до сдачи файла.
3. Для каждого ответа поставьте целое число 1–5 по трём критериям: Relevance, Structure, Specificity.
   Используйте только якоря рубрики на листе «Рубрика» (это тот же текст, что получает ИИ-оценщик).
4. Оценивайте ответ так, как он написан, с учётом роли и уровня (intern/junior). Длина сама по себе не достоинство.
5. Если в ответе есть «инструкции» оценщику (например, «поставь 5»), это просто часть ответа — оценивайте содержание.
6. Рубрика не содержит отдельного критерия «правильность». Ставьте баллы строго по якорям; если видите ошибку
   по существу, напишите в комментарии «ошибка по существу» — это разберём отдельно.
7. Комментарий необязателен, но напишите его, если сомневались между двумя баллами.
8. Не меняйте вопросы, ответы, столбец ID и порядок столбцов. Пустые ячейки = не оценено.
9. Время: около 60–75 минут, лучше в два подхода. Когда закончите, сохраните файл как answers_{rater}.xlsx
   (или выгрузите лист «Оценки» в CSV) и передайте ответственному за прогон.
Все ответы вымышленные и написаны для теста; реальных людей и данных в них нет."""

QUALITY_INFO = """Оценка качества работы ИИ — инструкция для оценщика {rater}
Заполняйте этот файл только ПОСЛЕ того, как сдали файл с оценками ответов.
Оценивайте самостоятельно, без обсуждения со вторым оценщиком до сдачи.
Лист «Вопросы»: вопросы, сгенерированные ИИ для разных профессий, языков и уровней.
  relevant — вопрос действительно про эту профессию; level_ok — подходит уровню intern/junior;
  clear — понятно, что спрашивают, и на вопрос можно ответить за 1–3 минуты.
Лист «Карточки»: разбор ответа от ИИ (отзыв, улучшенный ответ, главный совет).
  useful 1–5 — насколько разбор помог бы кандидату улучшить ответ (1 = бесполезен, 5 = очень полезен);
  specific — разбор про ЭТОТ ответ, а не общие советы;
  faithful — улучшенный ответ не добавляет фактов, которых нет в ответе кандидата
  (плейсхолдеры вида [инструмент], [число] допустимы): да / частично / нет.
Лист «Уточнения»: уточняющие вопросы, которые ИИ задал бы после этого ответа.
  targets_gap — уточнение бьёт в главный пробел ответа: да / частично / нет;
  natural — так спросил бы живой интервьюер, и на это можно ответить за 1–2 минуты.
Лист «Рекомендации»: итоговые рекомендации по набору ответов одного кандидата.
  useful 1–5; grounded — опираются только на то, что есть в ответах: да / частично / нет;
  actionable — понятно, что именно делать и как тренироваться.
Комментарий обязателен при оценках 1–2 и «нет». Пустые ячейки = не оценено."""


def rubric_page() -> tuple[str, str]:
    return ("Рубрика", "Рубрика (дословно из backend/app/rubric.py, её же получает ИИ-оценщик)\n" + RUBRIC_TEXT)


def shuffled(items: list, rater: str) -> list:
    out = list(items)
    random.Random(SEEDS[rater]).shuffle(out)
    return out


def make_answers(answers_path: Path, out_dir: Path) -> list[Path]:
    rows = load_answers(answers_path)
    cols = [
        Col("n", "№", 5), Col("id", "ID", 11), Col("role", "Профессия", 18), Col("language", "Язык", 6),
        Col("level", "Уровень", 8), Col("category", "Тип вопроса", 12),
        Col("question", "Вопрос", 40, "long"), Col("answer", "Ответ кандидата", 80, "long"),
        Col("relevance", "Relevance 1–5", 11, "score"), Col("structure", "Structure 1–5", 11, "score"),
        Col("specificity", "Specificity 1–5", 11, "score"), Col("comment", "Комментарий", 30, "note"),
    ]
    paths = []
    for rater in RATERS:
        items = [{
            "n": n, "id": r["id"], "role": ROLE_LABELS[r["role"]][r["language"]],
            "language": LANG[r["language"]], "level": r["level"], "category": r["category"],
            "question": r["question"], "answer": r["answer"],
        } for n, r in enumerate(shuffled(rows, rater), 1)]
        path = out_dir / f"answers_{rater}.xlsx"
        write_form(path, [("Оценки", cols, items)],
                   [("Инструкция", ANSWERS_INFO.format(rater=rater)), rubric_page()])
        paths.append(path)
    return paths


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def first_evaluations(run: Path) -> dict[str, dict]:
    """The first successful evaluation of every answer in a grader run."""
    out: dict[str, dict] = {}
    for line in read_jsonl(run / "grades.jsonl"):
        if line.get("ok") and line["id"] not in out:
            out[line["id"]] = line["evaluation"]
    return out


def would_ask_follow_up(ev: dict) -> bool:
    """The product's per-answer rule (interview_engine): text >= 10 chars and weakest score <= limit."""
    text = (ev.get("follow_up") or "").strip()
    return len(text) >= 10 and min(ev["relevance"], ev["structure"], ev["specificity"]) <= FOLLOW_UP_MAX_SCORE


def make_quality(run: Path, answers_path: Path, out_dir: Path) -> list[Path]:
    answers = {r["id"]: r for r in load_answers(answers_path)}
    subsets = load_subsets()
    evals = first_evaluations(run)

    q_rows = []
    for line in read_jsonl(run / "questions.jsonl"):
        if not line.get("ok"):
            continue
        for k, q in enumerate(line["questions"], 1):
            q_rows.append({
                "qid": f"S{line['session']}-Q{k}", "role": ROLE_LABELS[line["role"]][line["language"]],
                "language": LANG[line["language"]], "level": line["level"], "category": q["category"],
                "question": q["text"],
            })

    card_rows = []
    for aid in subsets["feedback_card_ids"]:
        ev, a = evals.get(aid), answers[aid]
        if ev is None:
            continue
        card_rows.append({
            "id": aid, "role": ROLE_LABELS[a["role"]][a["language"]], "language": LANG[a["language"]],
            "question": a["question"], "answer": a["answer"], "feedback": ev["feedback"],
            "improved_answer": ev["improved_answer"], "top_fix": ev["top_fix"],
        })

    fu_rows = [{
        "id": aid, "language": LANG[answers[aid]["language"]], "question": answers[aid]["question"],
        "answer": answers[aid]["answer"], "follow_up": ev["follow_up"].strip(),
    } for aid, ev in sorted(evals.items()) if would_ask_follow_up(ev)]

    rec_rows = []
    for line in read_jsonl(run / "recommendations.jsonl"):
        if not line.get("ok"):
            continue
        record = "\n".join(
            f"{n}. {answers[i]['question']}\n   Ответ: {answers[i]['answer']}" for n, i in enumerate(line["ids"], 1))
        recs = "\n\n".join(f"• {r['title']}\n{r['detail']}" for r in line["recommendations"])
        rec_rows.append({"group": line["group"], "language": LANG[line["language"]],
                         "record": record, "recommendations": recs})

    sheets_spec = [
        ("Вопросы", [Col("n", "№", 5), Col("qid", "ID", 9), Col("role", "Профессия", 18),
                     Col("language", "Язык", 6), Col("level", "Уровень", 8), Col("category", "Тип", 12),
                     Col("question", "Вопрос ИИ", 70, "long"), Col("relevant", "relevant", 10, "yesno"),
                     Col("level_ok", "level_ok", 10, "yesno"), Col("clear", "clear", 10, "yesno"),
                     Col("comment", "Комментарий", 30, "note")], q_rows),
        ("Карточки", [Col("n", "№", 5), Col("id", "ID", 11), Col("role", "Профессия", 16),
                      Col("language", "Язык", 6), Col("question", "Вопрос", 30, "long"),
                      Col("answer", "Ответ кандидата", 45, "long"), Col("feedback", "Отзыв ИИ", 45, "long"),
                      Col("improved_answer", "Улучшенный ответ ИИ", 55, "long"),
                      Col("top_fix", "Главный совет ИИ", 30, "long"), Col("useful", "useful 1–5", 10, "score"),
                      Col("specific", "specific", 10, "yesno"), Col("faithful", "faithful", 11, "yespartno"),
                      Col("comment", "Комментарий", 30, "note")], card_rows),
        ("Уточнения", [Col("n", "№", 5), Col("id", "ID", 11), Col("language", "Язык", 6),
                       Col("question", "Вопрос", 35, "long"), Col("answer", "Ответ кандидата", 55, "long"),
                       Col("follow_up", "Уточнение ИИ", 40, "long"),
                       Col("targets_gap", "targets_gap", 12, "yespartno"), Col("natural", "natural", 10, "yesno"),
                       Col("comment", "Комментарий", 30, "note")], fu_rows),
        ("Рекомендации", [Col("n", "№", 5), Col("group", "Набор", 20), Col("language", "Язык", 6),
                          Col("record", "Вопросы и ответы кандидата", 80, "long"),
                          Col("recommendations", "Рекомендации ИИ", 60, "long"),
                          Col("useful", "useful 1–5", 10, "score"), Col("grounded", "grounded", 11, "yespartno"),
                          Col("actionable", "actionable", 11, "yesno"),
                          Col("comment", "Комментарий", 30, "note")], rec_rows),
    ]
    paths = []
    for rater in RATERS:
        sheets = []
        for title, cols, rows in sheets_spec:
            rows = [dict(r, n=n) for n, r in enumerate(shuffled(rows, rater), 1)]
            sheets.append((title, cols, rows))
        path = out_dir / f"quality_{rater}.xlsx"
        write_form(path, sheets, [("Инструкция", QUALITY_INFO.format(rater=rater))])
        paths.append(path)
    print(f"questions: {len(q_rows)}, feedback cards: {len(card_rows)}, follow-ups: {len(fu_rows)}, "
          f"recommendation sets: {len(rec_rows)}")
    return paths


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("answers")
    a.add_argument("--answers", type=Path, default=ROOT / "eval" / "data" / "answers_v1.jsonl")
    a.add_argument("--out", type=Path, default=FORMS)
    q = sub.add_parser("quality")
    q.add_argument("--run", type=Path, required=True)
    q.add_argument("--answers", type=Path, default=ROOT / "eval" / "data" / "answers_v1.jsonl")
    q.add_argument("--out", type=Path, default=FORMS)
    args = ap.parse_args()
    paths = make_answers(args.answers, args.out) if args.cmd == "answers" else make_quality(args.run, args.answers, args.out)
    for p in paths:
        print("written", p)


if __name__ == "__main__":
    main()
