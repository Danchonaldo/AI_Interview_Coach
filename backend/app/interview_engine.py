"""Interview flow rules: session creation, answer submission and adaptive follow-ups.

Follow-up policy (deterministic; the LLM only proposes the text):
  a follow-up is inserted right after the answered question only if
    - the session is in progress and allows follow-ups (max_follow_ups > 0; v1 sessions have 0),
    - the answered question is a *base* question (never a follow-up of a follow-up),
    - that question has no follow-up yet (re-answering does not add another one),
    - fewer than max_follow_ups follow-ups exist in the session,
    - the evaluation proposed a non-empty follow-up and the weakest score is <= FOLLOW_UP_MAX_SCORE,
    - the text is not a duplicate of a question already in the session.
  So an interview has at most num_questions + max_follow_ups questions and cannot loop.

Modes:
  training   - the evaluation is returned after every answer; a question may be re-answered.
  simulation - the evaluation is computed and stored (follow-ups need it) but never returned
               while the session is in progress (`evaluations_hidden`); one answer per question
               (409 REANSWER_NOT_ALLOWED). Finishing reveals everything.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

from sqlmodel import Session, select

from app.llm import Evaluation, LLMProvider
from app.models import Answer, InterviewSession, Question, Resume, utcnow
from app.resume import mask_contacts
from app.schemas import ResumeProfile, SessionCreate

FOLLOW_UP_MAX_SCORE = 3
RECENT_QUESTIONS_TO_AVOID = 15


class AppError(Exception):
    """A non-AI API error with an HTTP status and a machine code (see docs/API_CONTRACT.md)."""

    def __init__(self, http_status: int, code: str, detail: str):
        super().__init__(detail)
        self.http_status = http_status
        self.code = code
        self.detail = detail


def evaluations_hidden(s: InterviewSession) -> bool:
    """The single rule every response goes through: no scores/feedback during a simulation."""
    return (s.mode or "training") == "simulation" and s.status != "finished"


def load_questions(db: Session, session_id: int) -> tuple[list[Question], dict[int, Answer]]:
    questions = list(
        db.exec(select(Question).where(Question.session_id == session_id).order_by(Question.position)).all()
    )
    qids = [q.id for q in questions]
    answers = (
        {a.question_id: a for a in db.exec(select(Answer).where(Answer.question_id.in_(qids))).all()}
        if qids
        else {}
    )
    return questions, answers


def next_question_id(
    questions: list[Question], answers: dict[int, Answer], after_position: Optional[int] = None
) -> Optional[int]:
    """First unanswered question after `after_position` (so an inserted follow-up comes next),
    wrapping around to skipped earlier questions; None when everything is answered."""
    open_qs = [q for q in questions if q.id not in answers]
    if after_position is not None:
        later = next((q.id for q in open_qs if q.position > after_position), None)
        if later is not None:
            return later
    return open_qs[0].id if open_qs else None


def follow_ups_used(questions: list[Question]) -> int:
    return sum(q.kind == "follow_up" for q in questions)


def _norm(text: str) -> str:
    return re.sub(r"[\W_]+", " ", text.lower()).strip()


def recent_question_texts(db: Session, role: str, language: str, limit: int = RECENT_QUESTIONS_TO_AVOID) -> list[str]:
    """Base questions of the latest earlier sessions with the same role and language, newest first.

    Passed to question generation so a new interview does not repeat them (Evaluation v1 found
    the same behavioral question in every session)."""
    rows = db.exec(
        select(Question.text)
        .join(InterviewSession, Question.session_id == InterviewSession.id)
        .where(InterviewSession.role == role, InterviewSession.language == language, Question.kind == "base")
        .order_by(InterviewSession.id.desc(), Question.position)
        .limit(limit)
    ).all()
    return list(dict.fromkeys(rows))


def create_session(db: Session, llm: LLMProvider, body: SessionCreate, max_follow_ups: int) -> InterviewSession:
    profile: Optional[ResumeProfile] = None
    if body.resume_id is not None:
        resume = db.get(Resume, body.resume_id)
        if resume is None:
            raise AppError(404, "NOT_FOUND", "resume not found")
        profile = ResumeProfile.model_validate_json(resume.profile_json)

    avoid = recent_question_texts(db, body.role, body.language)
    # LLMError -> handler; nothing has been saved yet
    qs = llm.generate_questions(body.role, body.language, body.level, body.num_questions,
                                profile=profile, avoid=avoid)

    s = InterviewSession(
        role=body.role, language=body.language, level=body.level, provider=llm.name,
        resume_id=body.resume_id, max_follow_ups=max_follow_ups, mode=body.mode,
    )
    db.add(s)
    db.flush()
    for i, q in enumerate(qs.questions, start=1):
        db.add(Question(
            session_id=s.id, position=i, text=q.text, category=q.category, kind="base",
            source=getattr(q, "source", "general"), project_ref=getattr(q, "project_ref", "") or None,
        ))
    db.commit()
    db.refresh(s)
    return s


@dataclass
class SubmitResult:
    answer: Answer
    follow_up: Optional[Question]
    questions: list[Question]
    answers: dict[int, Answer]
    answered_position: int
    hidden: bool


def _maybe_insert_follow_up(
    db: Session, s: InterviewSession, q: Question, ev: Evaluation, questions: list[Question]
) -> Optional[Question]:
    text = (getattr(ev, "follow_up", "") or "").strip()
    if (
        s.status != "in_progress"
        or q.kind != "base"
        or not text
        or len(text) < 10
        or min(ev.relevance, ev.structure, ev.specificity) > FOLLOW_UP_MAX_SCORE
        or follow_ups_used(questions) >= (s.max_follow_ups or 0)
        or any(x.parent_question_id == q.id for x in questions)
        or _norm(text) in {_norm(x.text) for x in questions}
    ):
        return None
    for later in questions:
        if later.position > q.position:
            later.position += 1
            db.add(later)
    fu = Question(
        session_id=s.id, position=q.position + 1, text=text[:600], category=q.category,
        kind="follow_up", parent_question_id=q.id, source="follow_up", project_ref=q.project_ref,
    )
    db.add(fu)
    return fu


def submit_answer(db: Session, llm: LLMProvider, question_id: int, text: str,
                  input_type: str = "text") -> SubmitResult:
    q = db.get(Question, question_id)
    if q is None:
        raise AppError(404, "NOT_FOUND", "question not found")
    s = db.get(InterviewSession, q.session_id)
    if s.status == "finished":
        raise AppError(409, "SESSION_FINISHED", "session already finished")
    existing = db.exec(select(Answer).where(Answer.question_id == question_id)).first()
    if existing is not None and s.mode == "simulation":
        # checked before the LLM call: no tokens are spent on a rejected attempt
        raise AppError(409, "REANSWER_NOT_ALLOWED", "in simulation mode each question is answered once")

    # Contact data typed into an answer is masked before it leaves the machine.
    # The category decides how STRUCTURE is judged: STAR for stories, logical flow for technical.
    ev = llm.evaluate_answer(s.role, s.language, s.level, q.text, mask_contacts(text), category=q.category)
    scores = ev.model_dump(exclude={"follow_up"})

    a = existing
    if a is None:
        a = Answer(question_id=question_id, text=text, provider=llm.name, input_type=input_type, **scores)
    else:  # re-answering a question replaces the previous attempt
        a.text, a.provider, a.created_at, a.input_type = text, llm.name, utcnow(), input_type
        for k, v in scores.items():
            setattr(a, k, v)
    db.add(a)

    questions, _ = load_questions(db, s.id)
    fu = _maybe_insert_follow_up(db, s, q, ev, questions)
    db.commit()
    db.refresh(a)
    if fu is not None:
        db.refresh(fu)
    questions, answers = load_questions(db, s.id)
    db.refresh(q)
    return SubmitResult(answer=a, follow_up=fu, questions=questions, answers=answers,
                        answered_position=q.position, hidden=evaluations_hidden(s))
