"""FastAPI application: interview sessions, answers, evaluation, summary and history.

Local single-user demo mode: there is no authentication. Do not deploy publicly as-is.
"""
from __future__ import annotations

import json
import logging
import re
from typing import Callable, Optional

from fastapi import Depends, FastAPI, File, Form, Request, Response, UploadFile
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.engine import Engine
from sqlmodel import Session, select

from app import interview_engine as engine_rules
from app.config import get_settings
from app.db import init_db, make_engine
from app.interview_engine import AppError, evaluations_hidden, follow_ups_used, load_questions, next_question_id
from app.llm import LLMConfigError, LLMError, LLMProvider, LLMRateLimitError, get_provider, recommend_for_session
from app.models import Answer, InterviewSession, Question, Resume, utcnow
from app.player import counts_as_real, player_stats
from app.resume import MAX_BYTES, MAX_PAGES, PREVIEW_CHARS, ResumeError, mask_contacts, prepare_resume
from app.stt import AUDIO_MAX_BYTES, AUDIO_MAX_SECONDS, AUDIO_MIN_BYTES, AUDIO_TYPES, Transcriber, get_transcriber
from app.schemas import (
    NEW_SESSION_ROLES,
    ROLE_LABELS,
    AnswerCreate,
    AnswerOut,
    AnswerSubmitOut,
    EvaluationOut,
    FinalSummary,
    HealthOut,
    MetaOut,
    Profession,
    ProgressOut,
    ProgressPoint,
    Progress,
    QuestionOut,
    ResumeOut,
    ResumeProfile,
    SessionCreate,
    SessionListItem,
    SessionOut,
    TranscriptionOut,
)
from app.summary import build_summary

log = logging.getLogger("interview_coach")


def _answer_out(a: Answer, hidden: bool = False) -> AnswerOut:
    return AnswerOut(
        id=a.id,
        question_id=a.question_id,
        text=a.text,
        input_type=a.input_type or "text",
        created_at=a.created_at,
        evaluation=None if hidden else EvaluationOut(
            relevance=a.relevance,
            structure=a.structure,
            specificity=a.specificity,
            average=round((a.relevance + a.structure + a.specificity) / 3, 2),
            feedback=a.feedback,
            improved_answer=a.improved_answer,
            top_fix=a.top_fix,
            provider=a.provider,
            is_mock=a.provider == "mock",
        ),
    )


def _load(db: Session, session_id: int):
    s = db.get(InterviewSession, session_id)
    if s is None:
        raise AppError(404, "NOT_FOUND", "session not found")
    questions, answers = load_questions(db, session_id)
    return s, questions, answers


def _question_out(q: Question, answers: dict[int, Answer], hidden: bool = False) -> QuestionOut:
    return QuestionOut(
        id=q.id,
        position=q.position,
        text=q.text,
        category=q.category,
        kind=q.kind,
        parent_question_id=q.parent_question_id,
        source=q.source,
        project_ref=q.project_ref,
        answer=_answer_out(answers[q.id], hidden) if q.id in answers else None,
    )


def _resume_out(r: Resume) -> ResumeOut:
    return ResumeOut(
        id=r.id, created_at=r.created_at, language=r.language, pages=r.pages, char_count=r.char_count,
        pii_found=json.loads(r.pii_found_json), masked_preview=r.masked_text[:PREVIEW_CHARS],
        profile=ResumeProfile.model_validate_json(r.profile_json), provider=r.provider,
        is_mock=r.provider == "mock",
    )


def _guess_language(text: str) -> str:
    letters = re.findall(r"[A-Za-zА-Яа-яЁё]", text)
    cyr = sum(1 for ch in letters if "А" <= ch <= "я" or ch in "Ёё")
    return "ru" if letters and cyr / len(letters) > 0.3 else "en"


def _scrub_profile(p: ResumeProfile) -> ResumeProfile:
    """Second line of defence: contact data must not survive into the stored profile."""
    data = p.model_dump()
    data["skills"] = [mask_contacts(x) for x in data["skills"]]
    for proj in data["projects"]:
        for k in ("name", "summary", "own_role"):
            proj[k] = mask_contacts(proj[k])
        proj["stack"] = [mask_contacts(x) for x in proj["stack"]]
    return ResumeProfile.model_validate(data)


def _session_out(db: Session, session_id: int) -> SessionOut:
    s, questions, answers = _load(db, session_id)
    return SessionOut(
        id=s.id,
        role=s.role,
        role_label=ROLE_LABELS[s.role][s.language],
        language=s.language,
        level=s.level,
        status=s.status,
        provider=s.provider,
        is_mock=s.provider == "mock",
        created_at=s.created_at,
        finished_at=s.finished_at,
        mode=s.mode or "training",
        evaluations_hidden=evaluations_hidden(s),
        resume_id=s.resume_id,
        max_follow_ups=s.max_follow_ups or 0,
        follow_ups_used=follow_ups_used(questions),
        current_question_id=next_question_id(questions, answers),
        questions=[_question_out(q, answers, evaluations_hidden(s)) for q in questions],
        summary=FinalSummary.model_validate_json(s.summary_json) if s.summary_json else None,
    )


def create_app(
    database_url: Optional[str] = None,
    provider_factory: Callable[[], LLMProvider] = get_provider,
    transcriber_factory: Callable[[], Transcriber] = get_transcriber,
) -> FastAPI:
    settings = get_settings()
    engine: Engine = make_engine(database_url or settings.database_url)
    init_db(engine)

    app = FastAPI(title="AI Interview Coach API", version="0.1.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Content-Type"],
    )
    app.state.engine = engine

    @app.exception_handler(LLMError)
    async def llm_error_handler(request: Request, exc: LLMError):
        # Full reason goes to the server log; the client gets a code and a safe message.
        log.warning("%s %s -> %s %s: %s", request.method, request.url.path, exc.http_status, exc.code, exc)
        body = {"detail": exc.public_message, "code": exc.code}
        headers = {}
        if isinstance(exc, LLMRateLimitError):
            body["retry_after_seconds"] = exc.retry_after_seconds
            headers["Retry-After"] = str(exc.retry_after_seconds)
        return JSONResponse(status_code=exc.http_status, content=body, headers=headers)

    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError):
        return JSONResponse(status_code=exc.http_status, content={"detail": exc.detail, "code": exc.code})

    @app.exception_handler(ResumeError)
    async def resume_error_handler(request: Request, exc: ResumeError):
        return JSONResponse(status_code=exc.http_status, content={"detail": str(exc), "code": exc.code})

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(request: Request, exc: RequestValidationError):
        # FastAPI's list format is kept in `detail` (v1 clients read it); `code` is added.
        return JSONResponse(
            status_code=422,
            content={"detail": jsonable_encoder(exc.errors()), "code": "VALIDATION_ERROR"},
        )

    def get_db():
        with Session(engine) as db:
            yield db

    def provider() -> LLMProvider:
        return provider_factory()  # LLMConfigError -> 503 AI_NOT_CONFIGURED via the handler

    def transcriber() -> Transcriber:
        return transcriber_factory()  # LLMConfigError -> 503 AI_NOT_CONFIGURED via the handler

    @app.get("/health", response_model=HealthOut)
    def health():
        try:
            t = transcriber_factory()
            stt = {"stt_provider": t.name, "stt_ready": True, "stt_is_mock": t.is_mock}
        except LLMConfigError:
            stt = {"stt_provider": settings.stt_provider, "stt_ready": False, "stt_is_mock": False}
        try:
            p = provider_factory()
            return HealthOut(status="ok", llm_provider=p.name, is_mock=p.is_mock, llm_ready=True, **stt)
        except LLMConfigError as e:
            return HealthOut(status="ok", llm_provider=settings.llm_provider, is_mock=False, llm_ready=False,
                             detail=str(e), **stt)

    @app.get("/meta", response_model=MetaOut)
    def meta():
        nq = SessionCreate.model_fields["num_questions"]
        ge = next(m.ge for m in nq.metadata if hasattr(m, "ge"))
        le = next(m.le for m in nq.metadata if hasattr(m, "le"))
        return MetaOut(
            professions=[Profession(id=k, label=ROLE_LABELS[k]) for k in NEW_SESSION_ROLES],
            levels=["intern", "junior"],
            languages=["en", "ru"],
            modes=["training", "simulation"],
            limits={
                "num_questions": {"min": ge, "max": le, "default": nq.default},
                "max_follow_ups": settings.max_follow_ups,
                "resume_max_mb": MAX_BYTES // (1024 * 1024),
                "resume_max_pages": MAX_PAGES,
                "answer_max_chars": 5000,
                "audio_max_seconds": AUDIO_MAX_SECONDS,
                "audio_max_mb": AUDIO_MAX_BYTES // (1024 * 1024),
            },
        )

    @app.get("/progress", response_model=ProgressOut)
    def progress(
        role: Optional[str] = None,
        language: Optional[str] = None,
        mode: Optional[str] = None,
        db: Session = Depends(get_db),
    ):
        q = select(InterviewSession).where(InterviewSession.status == "finished")
        if role:
            q = q.where(InterviewSession.role == role)
        if language:
            q = q.where(InterviewSession.language == language)
        if mode:
            q = q.where(InterviewSession.mode == mode)
        points = []
        for s in db.exec(q.order_by(InterviewSession.finished_at)).all():
            # Mock-graded sessions are not real progress: they stay in GET /sessions, not here.
            if not s.summary_json or not counts_as_real(s):
                continue
            summ = FinalSummary.model_validate_json(s.summary_json)
            points.append(ProgressPoint(
                session_id=s.id, finished_at=s.finished_at, role=s.role, mode=s.mode or "training",
                overall=summ.overall, relevance=summ.averages.relevance, structure=summ.averages.structure,
                specificity=summ.averages.specificity, is_mock=s.provider == "mock",
            ))
        delta = None
        if len(points) >= 2:
            first, last = points[0], points[-1]
            delta = {k: round(getattr(last, k) - getattr(first, k), 2)
                     for k in ("overall", "relevance", "structure", "specificity")}
        # XP and level ignore the filters: they describe the player, not the selection.
        finished = db.exec(select(InterviewSession).where(InterviewSession.status == "finished")).all()
        return ProgressOut(points=points, latest_vs_first=delta, player=player_stats(finished))

    @app.post("/resumes", response_model=ResumeOut, status_code=201)
    def upload_resume(
        file: UploadFile = File(...),
        language: Optional[str] = Form(None),
        db: Session = Depends(get_db),
        llm: LLMProvider = Depends(provider),
    ):
        # The PDF is processed in memory and never written to disk or the database.
        data = file.file.read(MAX_BYTES + 1)
        masked, pages = prepare_resume(data, file.filename)  # ResumeError -> 413/415/422
        lang = language if language in ("en", "ru") else _guess_language(masked.text)
        profile = _scrub_profile(llm.extract_profile(masked.text, lang))  # LLMError -> handler
        r = Resume(
            language=lang, pages=pages, char_count=len(masked.text), masked_text=masked.text,
            profile_json=profile.model_dump_json(), pii_found_json=json.dumps(masked.pii_found),
            provider=llm.name,
        )
        db.add(r)
        db.commit()
        db.refresh(r)
        return _resume_out(r)

    @app.get("/resumes/{resume_id}", response_model=ResumeOut)
    def get_resume(resume_id: int, db: Session = Depends(get_db)):
        r = db.get(Resume, resume_id)
        if r is None:
            raise AppError(404, "NOT_FOUND", "resume not found")
        return _resume_out(r)

    @app.delete("/resumes/{resume_id}", status_code=204)
    def delete_resume(resume_id: int, db: Session = Depends(get_db)):
        # User-initiated removal of their own resume data; sessions and questions are kept.
        r = db.get(Resume, resume_id)
        if r is None:
            raise AppError(404, "NOT_FOUND", "resume not found")
        for s in db.exec(select(InterviewSession).where(InterviewSession.resume_id == resume_id)).all():
            s.resume_id = None
            db.add(s)
        db.delete(r)
        db.commit()
        return Response(status_code=204)

    @app.post("/transcriptions", response_model=TranscriptionOut)
    def transcribe(
        file: UploadFile = File(...),
        language: str = Form(...),
        question_id: Optional[int] = Form(None),
        db: Session = Depends(get_db),
        stt: Transcriber = Depends(transcriber),
    ):
        # The audio stays in memory for this request only: not saved, not logged, not in the DB.
        if language not in ("en", "ru"):
            raise AppError(422, "VALIDATION_ERROR", "language must be en or ru")
        content_type = (file.content_type or "").split(";")[0].strip().lower()
        ext = AUDIO_TYPES.get(content_type)
        if ext is None:
            raise AppError(415, "UNSUPPORTED_MEDIA_TYPE", "unsupported audio format")
        audio = file.file.read(AUDIO_MAX_BYTES + 1)
        if len(audio) > AUDIO_MAX_BYTES:
            raise AppError(413, "FILE_TOO_LARGE", f"audio is larger than {AUDIO_MAX_BYTES // (1024 * 1024)} MB")
        if len(audio) < AUDIO_MIN_BYTES:
            raise AppError(422, "EMPTY_AUDIO", "the recording is empty")
        # The question text helps Whisper spell its terms (SQL, pandas...). It is our own text.
        q = db.get(Question, question_id) if question_id else None
        result = stt.transcribe(audio, f"answer.{ext}", content_type, language, q.text if q else None)
        del audio
        if result.duration_seconds and result.duration_seconds > AUDIO_MAX_SECONDS + 5:
            raise AppError(413, "AUDIO_TOO_LONG", f"recordings are limited to {AUDIO_MAX_SECONDS} s")
        if not result.text:
            raise AppError(422, "NO_SPEECH", "no speech was recognised in the recording")
        return TranscriptionOut(text=result.text, language=result.language,
                                duration_seconds=result.duration_seconds, provider=stt.name, is_mock=stt.is_mock)

    @app.post("/sessions", response_model=SessionOut, status_code=201)
    def create_session(body: SessionCreate, db: Session = Depends(get_db), llm: LLMProvider = Depends(provider)):
        # LLMError subclasses become 429/502/503/504 responses in llm_error_handler; nothing is saved.
        s = engine_rules.create_session(db, llm, body, settings.max_follow_ups)
        return _session_out(db, s.id)

    @app.get("/sessions", response_model=list[SessionListItem])
    def list_sessions(db: Session = Depends(get_db)):
        out = []
        for s in db.exec(select(InterviewSession).order_by(InterviewSession.created_at.desc())).all():
            _, questions, answers = _load(db, s.id)
            summary = FinalSummary.model_validate_json(s.summary_json) if s.summary_json else None
            out.append(
                SessionListItem(
                    id=s.id, role=s.role, role_label=ROLE_LABELS[s.role][s.language],
                    language=s.language, level=s.level, status=s.status, provider=s.provider,
                    created_at=s.created_at, finished_at=s.finished_at,
                    mode=s.mode or "training", is_mock=s.provider == "mock",
                    used_resume=any(q.source == "resume" for q in questions),
                    answered=len(answers), total_questions=len(questions),
                    overall=summary.overall if summary else None,
                )
            )
        return out

    @app.get("/sessions/{session_id}", response_model=SessionOut)
    def get_session(session_id: int, db: Session = Depends(get_db)):
        return _session_out(db, session_id)

    @app.post("/questions/{question_id}/answers", response_model=AnswerSubmitOut, status_code=201)
    def submit_answer(
        question_id: int,
        body: AnswerCreate,
        db: Session = Depends(get_db),
        llm: LLMProvider = Depends(provider),
    ):
        res = engine_rules.submit_answer(db, llm, question_id, body.text, body.input_type)  # errors: see handlers
        return AnswerSubmitOut(
            **_answer_out(res.answer, res.hidden).model_dump(),
            follow_up=_question_out(res.follow_up, res.answers) if res.follow_up else None,
            next_question_id=next_question_id(res.questions, res.answers, res.answered_position),
            progress=Progress(
                answered=len(res.answers), total_questions=len(res.questions),
                follow_ups_used=follow_ups_used(res.questions),
            ),
        )

    @app.post("/sessions/{session_id}/finish", response_model=SessionOut)
    def finish_session(session_id: int, db: Session = Depends(get_db)):
        s, questions, answers = _load(db, session_id)
        if s.status == "finished":
            return _session_out(db, session_id)  # idempotent
        if not answers:
            raise AppError(400, "NOTHING_ANSWERED", "answer at least one question before finishing")
        summary = build_summary(questions, answers)
        # One recommend() call per session. Any AI failure (not configured, 429, bad output...)
        # must not block finishing: the deterministic summary is kept and recommendations stay [].
        try:
            llm = provider_factory()
            summary.recommendations = recommend_for_session(llm, s, questions, answers)
            summary.recommendations_is_mock = llm.is_mock
        except LLMError as e:
            log.warning("recommend() failed for session %s: %s %s", s.id, e.code, e)
        s.status, s.finished_at, s.summary_json = "finished", utcnow(), summary.model_dump_json()
        db.add(s)
        db.commit()
        return _session_out(db, session_id)

    return app


app = create_app()
