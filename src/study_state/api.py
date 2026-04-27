"""FastAPI app for Custom GPT Actions."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, status

from study_state.config import Settings, load_settings
from study_state.schemas.api import (
    AddExamRequest,
    AddExamResponse,
    CreateCourseRequest,
    CreateCourseResponse,
    EndSessionRequest,
    EndSessionResponse,
    SnapshotResponse,
)
from study_state.services import (
    add_exam_from_openai_files,
    generate_snapshot_text,
    record_end_session,
)
from study_state.stores import ExamFileStore, NotionStudyStateClient, StudyStateStore


def create_app(
    settings: Settings | None = None,
    store: StudyStateStore | None = None,
    file_store: ExamFileStore | None = None,
) -> FastAPI:
    """Create the FastAPI application with injectable dependencies for tests."""

    app_settings = settings or load_settings()
    app_store = store or NotionStudyStateClient(app_settings)
    app_file_store = file_store or ExamFileStore(Path(app_settings.data_dir))

    app = FastAPI(
        title="Study State API",
        version="0.1.0",
        description="Custom GPT Action API for Notion-backed study state.",
    )

    def require_auth(authorization: Annotated[str | None, Header()] = None) -> None:
        expected = f"Bearer {app_settings.study_state_api_key}"
        if authorization != expected:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or missing API key.",
            )

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/snapshot", response_model=SnapshotResponse, dependencies=[Depends(require_auth)])
    def snapshot() -> SnapshotResponse:
        return SnapshotResponse(snapshot=generate_snapshot_text(app_store))

    @app.post(
        "/api/sessions/end",
        response_model=EndSessionResponse,
        dependencies=[Depends(require_auth)],
    )
    def end_session(payload: EndSessionRequest) -> EndSessionResponse:
        parsed = record_end_session(
            app_store,
            payload.summary_markdown,
            today=payload.session_date,
            default_course=payload.course_focus,
        )
        return EndSessionResponse(
            status="ok",
            topics_updated=len(parsed.topic_updates),
            past_exam_questions_updated=len(parsed.exam_updates),
        )

    @app.post("/api/exams", response_model=AddExamResponse, dependencies=[Depends(require_auth)])
    async def add_exam(payload: AddExamRequest) -> AddExamResponse:
        exam = await add_exam_from_openai_files(
            app_store,
            app_file_store,
            course=payload.course,
            exam_name=payload.exam_name,
            exam_date=payload.exam_date,
            focus_start=payload.focus_start,
            file_refs=payload.openai_file_id_refs,
            notes=payload.notes,
        )
        stored_files = [str(path) for path in [*exam.paper_file_paths, *exam.commentary_file_paths]]
        return AddExamResponse(
            status="ok",
            page_id=exam.page_id,
            exam_name=exam.exam_name,
            stored_files=stored_files,
        )

    @app.post(
        "/api/courses",
        response_model=CreateCourseResponse,
        dependencies=[Depends(require_auth)],
    )
    async def create_course(payload: CreateCourseRequest) -> CreateCourseResponse:
        exam = await add_exam_from_openai_files(
            app_store,
            app_file_store,
            course=payload.course,
            exam_name=payload.exam_name,
            exam_date=payload.exam_date,
            focus_start=payload.focus_start,
            file_refs=payload.openai_file_id_refs,
            notes=payload.notes,
        )
        stored_files = [str(path) for path in [*exam.paper_file_paths, *exam.commentary_file_paths]]
        return CreateCourseResponse(
            status="ok",
            page_id=exam.page_id,
            exam_name=exam.exam_name,
            stored_files=stored_files,
        )

    return app
