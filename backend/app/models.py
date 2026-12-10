"""SQLite tables (SQLModel)."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlmodel import Field, SQLModel


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Resume(SQLModel, table=True):
    """An uploaded CV after local anonymisation. The original PDF is never stored."""

    id: Optional[int] = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utcnow)
    language: str
    pages: int
    char_count: int  # length of the masked text that was stored / sent to the LLM
    masked_text: str
    profile_json: str  # ResumeProfile extracted by the LLM from masked_text
    pii_found_json: str  # list of PII kinds that were masked, e.g. ["email", "phone"]
    provider: str


class InterviewSession(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    role: str
    language: str
    level: str
    status: str = "in_progress"  # in_progress | finished
    provider: str  # which LLM provider generated the questions (e.g. "mock", "anthropic")
    created_at: datetime = Field(default_factory=utcnow)
    finished_at: Optional[datetime] = None
    summary_json: Optional[str] = None  # stored FinalSummary, set on finish
    # v2 (additive; see db.MIGRATIONS for the values existing v1 rows receive)
    resume_id: Optional[int] = Field(default=None, foreign_key="resume.id")
    max_follow_ups: int = 0
    mode: str = "training"  # training | simulation (v1 rows become "training")


class Question(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    session_id: int = Field(foreign_key="interviewsession.id", index=True)
    position: int
    text: str
    category: str
    # v2 (additive)
    kind: str = "base"  # base | follow_up
    parent_question_id: Optional[int] = Field(default=None, foreign_key="question.id")
    source: str = "general"  # resume | general | follow_up
    project_ref: Optional[str] = None


class Answer(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    question_id: int = Field(foreign_key="question.id", index=True, unique=True)
    text: str
    relevance: int
    structure: int
    specificity: int
    feedback: str
    improved_answer: str
    top_fix: str
    provider: str  # which LLM provider produced this evaluation
    created_at: datetime = Field(default_factory=utcnow)
    input_type: str = "text"  # text | voice (recognised speech, possibly edited); no audio is stored
