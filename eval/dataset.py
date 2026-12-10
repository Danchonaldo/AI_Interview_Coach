"""Loading and validating the evaluation answer set and the pre-registered subsets."""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "eval" / "data"
ANSWERS = DATA / "answers_v1.jsonl"
SUBSETS = DATA / "subsets_v1.json"

ROLES_IT = ("python_developer", "data_analyst", "frontend", "qa_engineer")
REQUIRED = ("id", "role", "language", "level", "category", "question", "answer", "design_tier")
TIERS = ("weak", "medium", "strong")
_CYR = re.compile(r"[а-яё]", re.IGNORECASE)
_LAT = re.compile(r"[a-z]", re.IGNORECASE)


def load_answers(path: Path = ANSWERS) -> list[dict]:
    rows, seen = [], set()
    for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        row = json.loads(line)
        missing = [k for k in REQUIRED if not row.get(k)]
        if missing:
            raise SystemExit(f"{path}:{i}: missing fields {missing}")
        if row["id"] in seen:
            raise SystemExit(f"{path}:{i}: duplicate id {row['id']}")
        if row["language"] not in ("en", "ru") or row["level"] not in ("intern", "junior"):
            raise SystemExit(f"{path}:{i}: bad language/level")
        if row["design_tier"] not in TIERS:
            raise SystemExit(f"{path}:{i}: design_tier must be one of {TIERS}")
        seen.add(row["id"])
        rows.append(row)
    return rows


def load_subsets(path: Path = SUBSETS) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def cyrillic_share(text: str) -> float:
    """Share of Cyrillic among letters (0..1); 0 for text without letters."""
    cyr, lat = len(_CYR.findall(text)), len(_LAT.findall(text))
    return cyr / (cyr + lat) if cyr + lat else 0.0


def language_ok(text: str, language: str) -> bool:
    """Coarse script check: RU text is mostly Cyrillic, EN text has almost none.

    Latin tool names inside Russian text (pandas, React) are expected, hence the loose bounds.
    """
    share = cyrillic_share(text)
    return share >= 0.5 if language == "ru" else share <= 0.05
