from __future__ import annotations

from datetime import date
from pathlib import Path

from fastapi.testclient import TestClient

from study_state.api import create_app
from study_state.config import Settings
from study_state.schemas.models import ExamFileRole, ExamRecord, OpenAIFileRef
from study_state.stores.files import StoredFile
from tests.test_services import FakeStore


class FakeFileStore:
    async def download_openai_file(
        self, file_ref: OpenAIFileRef, *, course: str, exam_name: str, role: ExamFileRole
    ) -> StoredFile:
        path = Path("data") / course / exam_name / f"{role.value}-{file_ref.name or 'file.pdf'}"
        return StoredFile(path=path, role=role, page_count=3)


def _settings() -> Settings:
    return Settings(
        NOTION_TOKEN="secret",
        NOTION_TOPICS_DB_ID="topics",
        NOTION_PAST_EXAMS_DB_ID="past",
        NOTION_SESSIONS_DB_ID="sessions",
        NOTION_EXAMS_DB_ID="exams",
        STUDY_STATE_API_KEY="test-secret-key",
        STUDY_STATE_DATA_DIR=Path("data"),
    )


def test_snapshot_endpoint_requires_auth() -> None:
    client = TestClient(create_app(_settings(), FakeStore(), FakeFileStore()))

    response = client.get("/api/snapshot")

    assert response.status_code == 401


def test_snapshot_endpoint_returns_snapshot_with_auth() -> None:
    client = TestClient(create_app(_settings(), FakeStore(), FakeFileStore()))

    response = client.get("/api/snapshot", headers={"Authorization": "Bearer test-secret-key"})

    assert response.status_code == 200
    assert "STUDY STATE SNAPSHOT" in response.json()["snapshot"]


def test_add_exam_endpoint_accepts_openai_file_refs() -> None:
    store = FakeStore()
    client = TestClient(create_app(_settings(), store, FakeFileStore()))

    response = client.post(
        "/api/exams",
        headers={"Authorization": "Bearer test-secret-key"},
        json={
            "course": "EC1002",
            "exam_name": "May 2024 Zone B",
            "exam_date": "2024-05-08",
            "openaiFileIdRefs": [
                {"name": "paper.pdf", "download_link": "https://example.test/file"}
            ],
        },
    )

    assert response.status_code == 200
    assert response.json()["page_id"] == "exam-1"
    assert isinstance(store.exams[0], ExamRecord)
    assert store.exams[0].exam_date == date(2024, 5, 8)


def test_create_course_endpoint_accepts_dynamic_course_and_focus_start() -> None:
    store = FakeStore()
    client = TestClient(create_app(_settings(), store, FakeFileStore()))

    response = client.post(
        "/api/courses",
        headers={"Authorization": "Bearer test-secret-key"},
        json={
            "course": "CS9999",
            "exam_name": "Advanced Testing",
            "exam_date": "2026-06-01",
            "focus_start": "2026-05-01",
            "openaiFileIdRefs": [
                {"name": "paper.pdf", "download_link": "https://example.test/file"}
            ],
        },
    )

    assert response.status_code == 200
    assert response.json()["page_id"] == "exam-1"
    assert store.exams[0].course == "CS9999"
    assert store.exams[0].focus_start == date(2026, 5, 1)


def test_end_session_endpoint_updates_gap_state() -> None:
    store = FakeStore()
    client = TestClient(create_app(_settings(), store, FakeFileStore()))

    response = client.post(
        "/api/sessions/end",
        headers={"Authorization": "Bearer test-secret-key"},
        json={
            "date": "2026-04-27",
            "course_focus": "EC1002",
            "summary_markdown": "Topics Marked Fragile:\n- IS Curve - Slope\n",
        },
    )

    assert response.status_code == 200
    assert response.json()["topics_updated"] == 1
    assert store.topics[0].topic == "IS Curve"
