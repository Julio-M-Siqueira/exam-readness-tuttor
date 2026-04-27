"""Request and response schemas for the Custom GPT API."""

from __future__ import annotations

from datetime import date as Date
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from study_state.schemas.models import Course, OpenAIFileRef


class SnapshotResponse(BaseModel):
    """Response body for session-start study snapshots."""

    snapshot: str


class EndSessionRequest(BaseModel):
    """Request body sent by the Custom GPT at the end of a lesson."""

    summary_markdown: str = Field(..., min_length=1)
    session_date: Date | None = Field(default=None, alias="date")
    course_focus: Course | None = None


class EndSessionResponse(BaseModel):
    """Response body after an end-session update."""

    status: str
    topics_updated: int
    past_exam_questions_updated: int


class AddExamRequest(BaseModel):
    """Request body for GPT Action exam imports."""

    model_config = ConfigDict(populate_by_name=True)

    course: Course
    exam_name: str = Field(..., min_length=1)
    exam_date: Date
    focus_start: Date | None = None
    notes: str = ""
    openai_file_id_refs: list[OpenAIFileRef] = Field(default_factory=list, alias="openaiFileIdRefs")

    @field_validator("openai_file_id_refs", mode="before")
    @classmethod
    def parse_file_refs(cls, value: Any) -> list[OpenAIFileRef]:
        """Normalise GPT Action file references before validation."""

        if value is None:
            return []
        if not isinstance(value, list):
            raise ValueError("openaiFileIdRefs must be a list")
        return [OpenAIFileRef.from_unknown(item) for item in value]


class AddExamResponse(BaseModel):
    """Response body after importing an exam."""

    status: str
    page_id: str | None
    exam_name: str
    stored_files: list[str]


class CreateCourseRequest(AddExamRequest):
    """Request body for adding a new course exam through a GPT Action."""


class CreateCourseResponse(AddExamResponse):
    """Response body after adding a course exam."""
