"""Pydantic domain schemas for study state."""

from __future__ import annotations

from datetime import date, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


Course = str


class EstimatedStrength(StrEnum):
    WEAK = "weak"
    MODERATE = "moderate"
    STRONG = "strong"


class Stability(StrEnum):
    STABLE = "stable"
    UNSTABLE = "unstable"
    FRAGILE = "fragile"


class Result(StrEnum):
    CORRECT = "correct"
    INCORRECT = "incorrect"
    PARTIAL = "partial"


class ReasoningQuality(StrEnum):
    STRONG = "strong"
    ACCEPTABLE = "acceptable"
    WEAK = "weak"


class Difficulty(StrEnum):
    EASY = "easy"
    OK = "ok"
    HARD = "hard"


class PastExamStatus(StrEnum):
    UNSEEN = "unseen"
    SEEN = "seen"
    CORRECT = "correct"
    INCORRECT = "incorrect"
    FRAGILE = "fragile"


class ExamFileRole(StrEnum):
    PAPER = "paper"
    COMMENTARY = "commentary"


class TopicState(BaseModel):
    """Current state for a topic or subtopic."""

    model_config = ConfigDict(use_enum_values=True)

    topic: str
    subtopic: str = ""
    course: Course = Field(..., min_length=1)
    strength_score: int = Field(default=0, ge=0, le=5)
    estimated_strength: EstimatedStrength = EstimatedStrength.WEAK
    stability: Stability = Stability.UNSTABLE
    last_seen: date | None = None
    last_result: Result | None = None
    reasoning_quality: ReasoningQuality | None = None
    difficulty: Difficulty | None = None
    error_types: list[str] = Field(default_factory=list)
    notes: str = ""
    review_priority: int = Field(default=0, ge=0)
    page_id: str | None = None

    @field_validator("topic")
    @classmethod
    def topic_required(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("topic is required")
        return value.strip()

    @field_validator("course")
    @classmethod
    def course_required(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("course is required")
        return value.strip()


class PastExamQuestion(BaseModel):
    """State for a past exam question."""

    model_config = ConfigDict(use_enum_values=True)

    course: Course = Field(..., min_length=1)
    exam_source: str
    question_id: str
    topic: str = ""
    subtopic: str = ""
    status: PastExamStatus = PastExamStatus.UNSEEN
    reasoning_quality: ReasoningQuality | None = None
    last_attempt: date | None = None
    needs_revisit: bool = False
    notes: str = ""
    year: int | None = None
    session: str = ""
    zone: str = ""
    page_id: str | None = None


class SessionLog(BaseModel):
    """A single study session record."""

    model_config = ConfigDict(use_enum_values=True)

    date: date
    course_focus: Course = Field(..., min_length=1)
    blocks_completed: list[str] = Field(default_factory=list)
    topics_touched: list[str] = Field(default_factory=list)
    errors_observed: list[str] = Field(default_factory=list)
    topics_strengthened: list[str] = Field(default_factory=list)
    topics_marked_fragile: list[str] = Field(default_factory=list)
    past_exam_questions_completed: list[str] = Field(default_factory=list)
    next_session_anchor: str = ""
    full_simulation: bool = False
    notes: str = ""
    page_id: str | None = None


class ExamRecord(BaseModel):
    """Metadata for an imported exam paper and examiner commentary files."""

    model_config = ConfigDict(use_enum_values=True)

    course: Course = Field(..., min_length=1)
    exam_name: str
    exam_date: date
    focus_start: date | None = None
    exam_source: str = ""
    paper_file_paths: list[Path] = Field(default_factory=list)
    commentary_file_paths: list[Path] = Field(default_factory=list)
    imported_at: datetime = Field(default_factory=datetime.now)
    question_count: int = Field(default=0, ge=0)
    notes: str = ""
    page_id: str | None = None


class OpenAIFileRef(BaseModel):
    """File reference shape sent by GPT Actions for uploaded files."""

    id: str | None = None
    name: str | None = None
    mime_type: str | None = Field(default=None, alias="mime_type")
    download_link: str | None = Field(default=None, alias="download_link")

    model_config = ConfigDict(populate_by_name=True, extra="allow")

    @classmethod
    def from_unknown(cls, value: Any) -> "OpenAIFileRef":
        """Accept OpenAI file ref objects or plain URLs for defensive compatibility."""

        if isinstance(value, str):
            return cls(download_link=value, name=Path(value).name)
        if isinstance(value, dict):
            return cls.model_validate(value)
        raise TypeError("file reference must be an object or URL string")


class SnapshotData(BaseModel):
    """Computed data used to render a session-start snapshot."""

    date: date
    active_course: Course
    active_exam_name: str = ""
    active_exam_date: date | None = None
    days_until_exam: int
    weakest_topics: list[TopicState]
    unstable_topics: list[TopicState]
    fragile_topics: list[TopicState]
    strong_topics: list[TopicState]
    recurring_errors: list[tuple[str, int]]
    past_exam_completed: int
    past_exam_total: int
    coverage_warning: str
    full_simulation_required: bool


class ParsedSessionUpdate(BaseModel):
    """Heuristic end-session parsing result."""

    session: SessionLog
    topic_updates: list[TopicState] = Field(default_factory=list)
    exam_updates: list[PastExamQuestion] = Field(default_factory=list)
    raw_text: str
