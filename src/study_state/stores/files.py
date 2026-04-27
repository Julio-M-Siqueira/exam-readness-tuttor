"""Local file storage adapter for exam PDFs."""

from __future__ import annotations

import re
import shutil
from dataclasses import dataclass
from pathlib import Path

import httpx
from pypdf import PdfReader

from study_state.schemas.models import ExamFileRole, OpenAIFileRef


@dataclass(frozen=True)
class StoredFile:
    """A stored local file with light metadata."""

    path: Path
    role: ExamFileRole
    page_count: int | None = None


def _safe_name(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", value.strip()).strip("-")
    return cleaned or "file"


def pdf_page_count(path: Path) -> int | None:
    """Return a PDF page count when possible."""

    try:
        return len(PdfReader(str(path)).pages)
    except Exception:
        return None


class ExamFileStore:
    """Store imported exam files in a gitignored local data directory."""

    def __init__(self, base_dir: Path) -> None:
        self._base_dir = base_dir

    def exam_dir(self, course: str, exam_name: str) -> Path:
        return self._base_dir / "exams" / _safe_name(course) / _safe_name(exam_name)

    def store_local_file(
        self, source: Path, *, course: str, exam_name: str, role: ExamFileRole
    ) -> StoredFile:
        if not source.exists():
            raise FileNotFoundError(f"Exam file not found: {source}")
        destination_dir = self.exam_dir(course, exam_name)
        destination_dir.mkdir(parents=True, exist_ok=True)
        destination = destination_dir / f"{role.value}-{_safe_name(source.name)}"
        shutil.copy2(source, destination)
        return StoredFile(path=destination, role=role, page_count=pdf_page_count(destination))

    async def download_openai_file(
        self, file_ref: OpenAIFileRef, *, course: str, exam_name: str, role: ExamFileRole
    ) -> StoredFile:
        if not file_ref.download_link:
            raise ValueError("OpenAI file reference is missing download_link")

        destination_dir = self.exam_dir(course, exam_name)
        destination_dir.mkdir(parents=True, exist_ok=True)
        filename = _safe_name(file_ref.name or file_ref.id or "uploaded.pdf")
        destination = destination_dir / f"{role.value}-{filename}"

        async with httpx.AsyncClient(timeout=60) as client:
            response = await client.get(file_ref.download_link)
            response.raise_for_status()
            destination.write_bytes(response.content)

        return StoredFile(path=destination, role=role, page_count=pdf_page_count(destination))
