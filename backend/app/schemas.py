"""API request/response schemas (Pydantic)."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field, field_validator

# Professions offered for NEW interviews (the v2 concept: IT students). `marketing_intern` was a
# v1 role: it is no longer accepted for new sessions, but old sessions keep their label (ROLE_LABELS).
Role = Literal["data_analyst", "frontend", "python_developer", "qa_engineer"]
NEW_SESSION_ROLES: tuple[str, ...] = ("data_analyst", "frontend", "python_developer", "qa_engineer")
Language = Literal["en", "ru"]
Level = Literal["intern", "junior"]
Mode = Literal["training", "simulation"]

ROLE_LABELS: dict[str, dict[str, str]] = {
    "data_analyst": {"en": "Data Analyst", "ru": "Аналитик данных"},
    "frontend": {"en": "Frontend Developer", "ru": "Frontend-разработчик"},
    "marketing_intern": {"en": "Marketing Intern", "ru": "Стажёр по маркетингу"},  # legacy (v1 sessions)
    "python_developer": {"en": "Python Developer", "ru": "Python-разработчик"},
    "qa_engineer": {"en": "QA Engineer", "ru": "QA-инженер"},
}


def _clip_list(v: Any, n: int) -> Any:
    return v[:n] if isinstance(v, list) else v


class ResumeProject(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    stack: list[str] = Field(default_factory=list, max_length=12)
    summary: str = Field(default="", max_length=400)
    own_role: str = Field(default="", max_length=120)  # "" when the CV does not say

    @field_validator("stack", mode="before")
    @classmethod
    def clip_stack(cls, v):
        return _clip_list(v, 12)


class ResumeProfile(BaseModel):
    """What the interview needs from a CV (LLM output). Built from masked text; no contact data."""

    skills: list[str] = Field(default_factory=list, max_length=30)
    projects: list[ResumeProject] = Field(default_factory=list, max_length=6)
    experience_level_hint: Literal["intern", "junior", "unknown"] = "unknown"

    @field_validator("skills", mode="before")
    @classmethod
    def clip_skills(cls, v):
        return _clip_list(v, 30)

    @field_validator("projects", mode="before")
    @classmethod
    def clip_projects(cls, v):
        return _clip_list(v, 6)

    @property
    def is_empty(self) -> bool:
        return not self.skills and not self.projects


class ResumeOut(BaseModel):
    id: int
    created_at: datetime
    language: str
    pages: int
    char_count: int
    pii_found: list[str]
    masked_preview: str
    profile: ResumeProfile
    provider: str
    is_mock: bool


class SessionCreate(BaseModel):
    role: Role
    language: Language = "en"
    level: Level = "intern"
    num_questions: int = Field(default=7, ge=6, le=8)
    resume_id: Optional[int] = None  # v2: personalised questions from an uploaded resume
    # training: evaluation after every answer, re-answer allowed.
    # simulation: no evaluation until the session is finished, one answer per question.
    mode: Mode = "training"


class AnswerCreate(BaseModel):
    text: str = Field(min_length=1, max_length=5000)
    # "voice" = the text came from speech recognition (possibly edited); the audio is never stored.
    input_type: Literal["text", "voice"] = "text"

    @field_validator("text")
    @classmethod
    def not_blank(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("answer must not be blank")
        return v


class EvaluationOut(BaseModel):
    relevance: int
    structure: int
    specificity: int
    average: float
    feedback: str
    improved_answer: str
    top_fix: str
    provider: str
    is_mock: bool


class AnswerOut(BaseModel):
    id: int
    question_id: int
    text: str
    input_type: str = "text"  # text | voice
    evaluation: Optional[EvaluationOut]  # null in a simulation session until it is finished
    created_at: datetime


class QuestionOut(BaseModel):
    id: int
    position: int  # 1-based order including inserted follow-ups
    text: str
    category: str
    kind: str = "base"  # base | follow_up
    parent_question_id: Optional[int] = None
    source: str = "general"  # resume | general | follow_up
    project_ref: Optional[str] = None
    answer: Optional[AnswerOut] = None


class Progress(BaseModel):
    answered: int
    total_questions: int
    follow_ups_used: int


class AnswerSubmitOut(AnswerOut):
    """v1 AnswerOut fields unchanged at the top level (v1 clients keep working) + v2 fields."""

    follow_up: Optional[QuestionOut] = None  # the inserted follow-up question, if any
    next_question_id: Optional[int] = None  # first unanswered question by position; None when done
    progress: Progress


class CriterionAverages(BaseModel):
    relevance: float
    structure: float
    specificity: float


class Recommendation(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    detail: str = Field(min_length=1, max_length=800)
    question_ids: list[int] = Field(default_factory=list, max_length=10)


class FinalSummary(BaseModel):
    answered: int
    total_questions: int
    averages: CriterionAverages
    overall: float
    strongest_criterion: str
    weakest_criterion: str
    priority_fixes: list[str]
    best_question_id: Optional[int] = None
    weakest_question_id: Optional[int] = None
    # v2: personal recommendations from recommend() at finish; [] if that call failed.
    # Defaults keep summaries stored by v1 sessions readable.
    recommendations: list[Recommendation] = Field(default_factory=list)
    recommendations_is_mock: bool = False


class SessionOut(BaseModel):
    id: int
    role: str
    role_label: str
    language: str
    level: str
    status: str
    provider: str
    is_mock: bool
    created_at: datetime
    finished_at: Optional[datetime] = None
    mode: str = "training"
    evaluations_hidden: bool = False  # true while a simulation session is in progress
    resume_id: Optional[int] = None
    max_follow_ups: int = 0
    follow_ups_used: int = 0
    current_question_id: Optional[int] = None  # next unanswered question; None when all answered
    questions: list[QuestionOut]
    summary: Optional[FinalSummary] = None


class SessionListItem(BaseModel):
    id: int
    role: str
    role_label: str
    language: str
    level: str
    status: str
    provider: str
    created_at: datetime
    finished_at: Optional[datetime] = None
    mode: str = "training"
    is_mock: bool = False
    used_resume: bool = False
    answered: int
    total_questions: int
    overall: Optional[float] = None  # only for finished sessions


class Profession(BaseModel):
    id: str
    label: dict[str, str]  # {"en": ..., "ru": ...}


class MetaOut(BaseModel):
    """What the frontend may offer; it never hardcodes these (API contract, GET /meta)."""

    professions: list[Profession]
    levels: list[str]
    languages: list[str]
    modes: list[str]
    limits: dict[str, Any]


class ProgressPoint(BaseModel):
    session_id: int
    finished_at: datetime
    role: str
    mode: str
    overall: float
    relevance: float
    structure: float
    specificity: float
    is_mock: bool


class PlayerOut(BaseModel):
    """Level and XP from finished real (non-mock) sessions; see app/player.py for the rules."""

    level: int  # starts at 1
    xp: int
    xp_in_level: int  # progress inside the current level: xp % xp_per_level
    xp_per_level: int
    xp_per_mode: dict[str, int]  # {"training": 50, "simulation": 100}
    counted_sessions: int
    excluded_mock_sessions: int  # finished with the mock provider: no XP, not on the chart


class ProgressOut(BaseModel):
    points: list[ProgressPoint]  # real (non-mock) finished sessions only
    latest_vs_first: Optional[dict[str, float]] = None  # null with fewer than two points
    player: PlayerOut


class HealthOut(BaseModel):
    status: str
    llm_provider: str
    is_mock: bool
    llm_ready: bool
    detail: Optional[str] = None
    stt_provider: str = "mock"
    stt_ready: bool = False
    stt_is_mock: bool = True


class TranscriptionOut(BaseModel):
    """Recognised text of one voice answer. Nothing is stored; the client submits the text."""

    text: str
    language: str
    duration_seconds: Optional[float] = None
    provider: str
    is_mock: bool
