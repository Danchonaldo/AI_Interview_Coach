"""End-to-end check of the personalised text interview through the real HTTP API.

Provider-agnostic: start the backend with LLM_PROVIDER=mock or groq (use a temporary DATABASE_URL),
then run:
    python scripts/personal_interview_check.py --base http://127.0.0.1:8000 --out result.json

Scenario (fictional CVs from backend/tests/fixtures only):
  EN: upload CV -> profile -> session with 6 personalised questions -> weak answer -> follow-up
      -> answer the follow-up -> strong answer to another resume question -> finish
  RU: upload CV -> session -> weak answer -> follow-up -> answer it
Checks are printed as PASS/FAIL. On HTTP 429 it waits for Retry-After (free-plan pacing).
Never prints keys; it only talks to the local backend.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "backend" / "tests" / "fixtures"
PERSONAL = {
    "en": ["Jordan", "jordan.example@example.com", "555 010 0199", "01.02.2004"],
    "ru": ["Иван", "Примеров", "ivan.primerov@example.com", "000000000000", "15.03.2003"],
}
COMPANY_PATTERNS = re.compile(r"our company|our team|нашей компании|нашу компанию|нашей команде", re.I)

ANSWERS = {
    "en": {
        "weak": "I made it with Python and it worked fine.",
        "follow_up": (
            "I was the only developer. I wrote the registration handlers in aiogram and stored events and "
            "sign-ups in PostgreSQL. The hard part was duplicate sign-ups when students pressed the button "
            "twice, so I added a unique constraint and a check in the handler. About 300 students used it "
            "and organisers stopped collecting names by hand."
        ),
        "strong": (
            "In the Library API project my task was to build the catalogue endpoints for a university "
            "library. I designed the models with SQLAlchemy, wrote the FastAPI endpoints for search and "
            "loans, and packaged it with Docker so the team could run it the same way. I also wrote the "
            "pytest suite, which caught a bug in the loan return logic before the demo. As a result the "
            "API worked in the demo without errors and I learned how to structure tests around the database."
        ),
    },
    "ru": {
        "weak": "Я делал анализ в pandas, всё получилось.",
        "follow_up": (
            "Я сам загрузил учебные данные, почистил пропуски и посчитал отток по месяцам в pandas. "
            "Сложность была в том, что часть клиентов дублировалась, поэтому я убрал дубликаты по ID. "
            "Потом я сделал дашборд в Power BI с графиком оттока по сегментам, и на защите проекта "
            "преподаватель отметил, что выводы понятны."
        ),
    },
}


class Api:
    def __init__(self, base: str):
        self.c = httpx.Client(base_url=base, timeout=180)
        self.calls: list[dict] = []

    def req(self, method: str, path: str, **kw) -> httpx.Response:
        for attempt in range(4):
            t = time.perf_counter()
            r = self.c.request(method, path, **kw)
            self.calls.append({"method": method, "path": path, "status": r.status_code,
                               "seconds": round(time.perf_counter() - t, 2)})
            if r.status_code != 429:
                return r
            wait = int(r.headers.get("Retry-After", "10")) + 1
            print(f"  429 rate limited, waiting {wait}s (attempt {attempt + 1})")
            time.sleep(wait)
        return r


results: list[tuple[str, bool]] = []


def check(name: str, ok: bool) -> None:
    results.append((name, bool(ok)))
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}")


def answer(api: Api, qid: int, text: str) -> dict:
    r = api.req("POST", f"/questions/{qid}/answers", json={"text": text})
    if r.status_code != 201:
        print("  answer failed:", r.status_code, r.text[:300])
        sys.exit(1)
    return r.json()


def show_eval(label: str, q: dict, text: str, r: dict) -> None:
    ev = r["evaluation"]
    print(f"\n  Q ({label}, {q.get('source')}, {q.get('project_ref')}): {q['text']}")
    print(f"  A: {text}")
    print(f"  scores R/S/Sp = {ev['relevance']}/{ev['structure']}/{ev['specificity']}  avg {ev['average']}")
    print(f"  feedback: {ev['feedback']}")
    print(f"  improved: {ev['improved_answer']}")
    print(f"  top_fix: {ev['top_fix']}")
    print(f"  follow_up: {r['follow_up']['text'] if r['follow_up'] else None}")


def grounded_numbers(improved: str, answer_text: str, question: str) -> bool:
    nums = lambda s: {re.sub(r"\D", "", m) for m in re.findall(r"(?<![\w\[])\d+(?:[.,]\d+)?", s)}
    return nums(improved) <= nums(answer_text) | nums(question)


def run_language(api: Api, lang: str, role: str, transcript: dict) -> int:
    pdf = (FIXTURES / f"resume_fictional_{lang}.pdf").read_bytes()
    print(f"\n=== {lang.upper()} resume ===")
    r = api.req("POST", "/resumes", files={"file": (f"cv_{lang}.pdf", pdf, "application/pdf")})
    check(f"{lang}: upload 201", r.status_code == 201)
    if r.status_code != 201:
        print(r.text[:500])
        sys.exit(1)
    cv = r.json()
    print("  pii_found:", cv["pii_found"])
    print("  masked_preview:", cv["masked_preview"][:400].replace("\n", " | "))
    print("  profile:", json.dumps(cv["profile"], ensure_ascii=False))
    blob = json.dumps(cv, ensure_ascii=False)
    check(f"{lang}: no personal data in response", not any(p in blob for p in PERSONAL[lang]))
    check(f"{lang}: profile has projects", len(cv["profile"]["projects"]) >= 1)
    transcript[f"resume_{lang}"] = cv

    r = api.req("POST", "/sessions", json={"role": role, "language": lang, "level": "intern",
                                          "num_questions": 6, "resume_id": cv["id"]})
    check(f"{lang}: session 201", r.status_code == 201)
    s = r.json()
    print("  questions:")
    for q in s["questions"]:
        print(f"   {q['position']}. [{q['category']}/{q['source']}/{q['project_ref']}] {q['text']}")
    personal = [q for q in s["questions"] if q["source"] == "resume"]
    check(f"{lang}: >= 3 of 6 questions from the resume", len(personal) >= 3)
    check(f"{lang}: no 'our company' in questions",
          not any(COMPANY_PATTERNS.search(q["text"]) for q in s["questions"]))
    transcript[f"session_{lang}"] = {"questions": s["questions"]}

    dialogue = []
    q = personal[0] if personal else s["questions"][0]
    text = ANSWERS[lang]["weak"]
    r1 = answer(api, q["id"], text)
    show_eval("weak", q, text, r1)
    dialogue.append({"question": q, "answer": text, "result": r1})
    check(f"{lang}: weak answer scored low (min <= 3)",
          min(r1["evaluation"][k] for k in ("relevance", "structure", "specificity")) <= 3)
    check(f"{lang}: follow-up inserted after weak answer", r1["follow_up"] is not None)
    check(f"{lang}: improved answer adds no new numbers",
          grounded_numbers(r1["evaluation"]["improved_answer"], text, q["text"]))
    check(f"{lang}: improved answer has no Markdown", "**" not in r1["evaluation"]["improved_answer"])
    if r1["follow_up"]:
        fu = r1["follow_up"]
        check(f"{lang}: follow-up is next and right after parent",
              r1["next_question_id"] == fu["id"] and fu["position"] == q["position"] + 1)
        text2 = ANSWERS[lang]["follow_up"]
        r2 = answer(api, fu["id"], text2)
        show_eval("follow-up", fu, text2, r2)
        dialogue.append({"question": fu, "answer": text2, "result": r2})
        check(f"{lang}: no follow-up of a follow-up", r2["follow_up"] is None)
        check(f"{lang}: follow-up answer scores higher than the weak one",
              r2["evaluation"]["average"] > r1["evaluation"]["average"])
        check(f"{lang}: improved answer (follow-up) adds no new numbers",
              grounded_numbers(r2["evaluation"]["improved_answer"], text2, fu["text"]))

    if lang == "en":
        lib = next((x for x in personal if x["project_ref"] == "Library API"), None)
        if lib:
            text3 = ANSWERS["en"]["strong"]
            r3 = answer(api, lib["id"], text3)
            show_eval("strong", lib, text3, r3)
            dialogue.append({"question": lib, "answer": text3, "result": r3})
            # The canned answer may not fit the generated question exactly, so only compare with the weak one.
            check("en: detailed answer scores higher than the weak one",
                  r3["evaluation"]["average"] > r1["evaluation"]["average"])
        else:
            print("  (no Library API question generated; strong-answer step skipped)")
        fin = api.req("POST", f"/sessions/{s['id']}/finish")
        check("en: finish 200", fin.status_code == 200)
        summ = fin.json()["summary"]
        print("  summary:", json.dumps(summ, ensure_ascii=False))
        transcript["summary_en"] = summ
    transcript[f"dialogue_{lang}"] = dialogue
    return s["id"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8000")
    ap.add_argument("--out")
    ap.add_argument("--langs", default="en,ru")
    args = ap.parse_args()
    api = Api(args.base)
    health = api.req("GET", "/health").json()
    print("health:", health)
    transcript: dict = {"health": health}
    roles = {"en": "python_developer", "ru": "data_analyst"}
    for lang in args.langs.split(","):
        run_language(api, lang, roles[lang], transcript)
    transcript["calls"] = api.calls
    transcript["checks"] = results
    passed = sum(ok for _, ok in results)
    print(f"\n{passed}/{len(results)} checks passed; {len(api.calls)} HTTP calls")
    if args.out:
        Path(args.out).write_text(json.dumps(transcript, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
