"""Shared application services for CLI and API entrypoints."""

from __future__ import annotations

from datetime import date

from study_state.analytics import active_course as choose_active_course
from study_state.analytics import build_snapshot_data, with_priorities
from study_state.schemas.models import (
    Course,
    ExamFileRole,
    ExamRecord,
    OpenAIFileRef,
    ParsedSessionUpdate,
)
from study_state.parsing import parse_session_summary
from study_state.prompts import render_snapshot
from study_state.stores.base import StudyStateStore
from study_state.stores.files import ExamFileStore, StoredFile


def generate_snapshot_text(store: StudyStateStore, today: date | None = None) -> str:
    """Load current state from Notion and render a Custom GPT snapshot."""

    snapshot_date = today or date.today()
    data = build_snapshot_data(
        snapshot_date,
        store.list_exams(),
        store.list_topics(),
        store.list_past_exam_questions(),
        store.list_sessions(),
    )
    return render_snapshot(data)


def record_end_session(
    store: StudyStateStore,
    summary_text: str,
    today: date | None = None,
    default_course: Course | None = None,
) -> ParsedSessionUpdate:
    """Persist an end-session summary and clear structured updates."""

    session_date = today or date.today()
    default_course = default_course or choose_active_course(session_date, store.list_exams())
    parsed = parse_session_summary(summary_text, today=today, default_course=default_course)
    focused_topics = with_priorities(parsed.topic_updates, parsed.session.course_focus)
    for topic in focused_topics:
        store.upsert_topic(topic)
    for question in parsed.exam_updates:
        store.upsert_past_exam_question(question)
    store.create_session_log(parsed.session, raw_summary=parsed.raw_text)
    return parsed


def _exam_notes(notes: str, files: list[StoredFile]) -> str:
    page_bits = [
        f"{stored.role.value} pages: {stored.page_count}"
        for stored in files
        if stored.page_count is not None
    ]
    return "\n".join([part for part in [notes.strip(), *page_bits] if part])


async def add_exam_from_openai_files(
    store: StudyStateStore,
    file_store: ExamFileStore,
    *,
    course: Course,
    exam_name: str,
    exam_date: date,
    file_refs: list[OpenAIFileRef],
    focus_start: date | None = None,
    notes: str = "",
) -> ExamRecord:
    """Download GPT Action file refs, store them locally, and register the exam."""

    stored_files: list[StoredFile] = []
    for index, file_ref in enumerate(file_refs):
        role = ExamFileRole.PAPER if index == 0 else ExamFileRole.COMMENTARY
        stored_files.append(
            await file_store.download_openai_file(
                file_ref, course=str(course), exam_name=exam_name, role=role
            )
        )

    exam = ExamRecord(
        course=course,
        exam_name=exam_name,
        exam_date=exam_date,
        focus_start=focus_start or date.today(),
        exam_source=exam_name,
        paper_file_paths=[
            stored.path for stored in stored_files if stored.role == ExamFileRole.PAPER
        ],
        commentary_file_paths=[
            stored.path for stored in stored_files if stored.role == ExamFileRole.COMMENTARY
        ],
        notes=_exam_notes(notes, stored_files),
    )
    page_id = store.create_exam_record(exam)
    return exam.model_copy(update={"page_id": page_id})
