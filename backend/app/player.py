"""Player level and XP, derived from finished sessions (nothing is stored).

Rules (product decision, 2026-12-08):
- everyone starts at level 1 with 0 XP;
- a finished training session gives 50 XP, a finished simulation 100 XP;
- every 200 XP is one level;
- sessions graded by the mock provider give no XP (they are not real progress);
- a session counts once: XP is recomputed from the set of finished sessions, so finishing the
  same session again (finish is idempotent) or reloading the page cannot add XP twice.
"""
from __future__ import annotations

from typing import Iterable

from app.models import InterviewSession
from app.schemas import PlayerOut

XP_PER_MODE: dict[str, int] = {"training": 50, "simulation": 100}
XP_PER_LEVEL = 200


def counts_as_real(s: InterviewSession) -> bool:
    """Finished and graded by a real model: the only sessions that count as progress."""
    return s.status == "finished" and s.finished_at is not None and s.provider != "mock"


def player_stats(sessions: Iterable[InterviewSession]) -> PlayerOut:
    seen: set[int] = set()
    xp = 0
    excluded_mock = 0
    for s in sessions:
        if s.id in seen or s.status != "finished":
            continue
        seen.add(s.id)
        if not counts_as_real(s):
            excluded_mock += 1
            continue
        xp += XP_PER_MODE.get(s.mode or "training", 0)
    counted = len(seen) - excluded_mock
    return PlayerOut(
        level=1 + xp // XP_PER_LEVEL,
        xp=xp,
        xp_in_level=xp % XP_PER_LEVEL,
        xp_per_level=XP_PER_LEVEL,
        xp_per_mode=dict(XP_PER_MODE),
        counted_sessions=counted,
        excluded_mock_sessions=excluded_mock,
    )
