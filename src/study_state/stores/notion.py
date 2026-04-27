"""Notion storage adapter for study state persistence."""

from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
from typing import Any

from notion_client import Client

from study_state.config import Settings
from study_state.schemas.models import (
    Course,
    ExamRecord,
    PastExamQuestion,
    SessionLog,
    TopicState,
)

MAX_RICH_TEXT = 1800


def _truncate(value: str, limit: int = MAX_RICH_TEXT) -> str:
    return value[:limit]


def _title(value: str) -> dict[str, Any]:
    return {"title": [{"text": {"content": _truncate(value)}}]}


def _rich_text(value: str) -> dict[str, Any]:
    return {"rich_text": [{"text": {"content": _truncate(value)}}] if value else []}


def _select(value: str | None) -> dict[str, Any]:
    return {"select": {"name": value} if value else None}


def _multi_select(values: list[str]) -> dict[str, Any]:
    return {"multi_select": [{"name": value} for value in values if value]}


def _number(value: int | float | None) -> dict[str, Any]:
    return {"number": value}


def _checkbox(value: bool) -> dict[str, Any]:
    return {"checkbox": value}


def _date(value: date | datetime | None) -> dict[str, Any]:
    if value is None:
        return {"date": None}
    return {"date": {"start": value.isoformat()}}


def _plain_text(prop: dict[str, Any]) -> str:
    kind = prop.get("type")
    if kind == "title":
        return "".join(item.get("plain_text", "") for item in prop.get("title", []))
    if kind == "rich_text":
        return "".join(item.get("plain_text", "") for item in prop.get("rich_text", []))
    if kind == "select":
        selected = prop.get("select")
        return selected.get("name", "") if selected else ""
    return ""


def _number_value(prop: dict[str, Any]) -> int:
    value = prop.get("number")
    return int(value or 0)


def _date_value(prop: dict[str, Any]) -> date | None:
    value = prop.get("date") or {}
    start = value.get("start")
    if not start:
        return None
    return date.fromisoformat(start[:10])


def _multi_select_value(prop: dict[str, Any]) -> list[str]:
    return [item.get("name", "") for item in prop.get("multi_select", []) if item.get("name")]


def _checkbox_value(prop: dict[str, Any]) -> bool:
    return bool(prop.get("checkbox"))


def _topic_name(topic: TopicState) -> str:
    return f"{topic.course} - {topic.topic}" + (f" - {topic.subtopic}" if topic.subtopic else "")


def _question_name(question: PastExamQuestion) -> str:
    return f"{question.course} - {question.exam_source} - {question.question_id}"


class NotionStudyStateClient:
    """Small wrapper that hides Notion property payloads from the rest of the app."""

    def __init__(self, settings: Settings, client: Client | None = None) -> None:
        self._settings = settings
        self._client = client or Client(auth=settings.notion_token)

    def check_databases(self) -> dict[str, str]:
        """Verify the configured Notion databases are reachable."""

        databases = {
            "topics": self._settings.notion_topics_db_id,
            "past_exams": self._settings.notion_past_exams_db_id,
            "sessions": self._settings.notion_sessions_db_id,
            "exams": self._settings.notion_exams_db_id,
        }
        results: dict[str, str] = {}
        for key, database_id in databases.items():
            response = self._client.databases.retrieve(database_id=database_id)
            title = "".join(item.get("plain_text", "") for item in response.get("title", []))
            results[key] = title or database_id
        return results

    def _query_all(self, database_id: str, **kwargs: Any) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        start_cursor: str | None = None
        while True:
            query_args: dict[str, Any] = {"database_id": database_id, "page_size": 100, **kwargs}
            if start_cursor:
                query_args["start_cursor"] = start_cursor
            response = self._client.databases.query(**query_args)
            results.extend(response.get("results", []))
            if not response.get("has_more"):
                return results
            start_cursor = response.get("next_cursor")

    def list_topics(self) -> list[TopicState]:
        pages = self._query_all(self._settings.notion_topics_db_id)
        return [self._topic_from_page(page) for page in pages]

    def list_past_exam_questions(self) -> list[PastExamQuestion]:
        pages = self._query_all(self._settings.notion_past_exams_db_id)
        return [self._question_from_page(page) for page in pages]

    def list_sessions(self) -> list[SessionLog]:
        pages = self._query_all(self._settings.notion_sessions_db_id)
        return [self._session_from_page(page) for page in pages]

    def list_exams(self) -> list[ExamRecord]:
        pages = self._query_all(self._settings.notion_exams_db_id)
        return [self._exam_from_page(page) for page in pages]

    def upsert_topic(self, topic: TopicState) -> str:
        properties = self._topic_properties(topic)
        page_id = topic.page_id or self._find_topic_page_id(topic)
        if page_id:
            self._client.pages.update(page_id=page_id, properties=properties)
            return str(page_id)
        response = self._client.pages.create(
            parent={"database_id": self._settings.notion_topics_db_id},
            properties=properties,
        )
        return str(response["id"])

    def upsert_past_exam_question(self, question: PastExamQuestion) -> str:
        properties = self._question_properties(question)
        page_id = question.page_id or self._find_question_page_id(question)
        if page_id:
            self._client.pages.update(page_id=page_id, properties=properties)
            return str(page_id)
        response = self._client.pages.create(
            parent={"database_id": self._settings.notion_past_exams_db_id},
            properties=properties,
        )
        return str(response["id"])

    def create_session_log(self, session: SessionLog, raw_summary: str = "") -> str:
        children = []
        if raw_summary:
            children.append(
                {
                    "object": "block",
                    "type": "paragraph",
                    "paragraph": {
                        "rich_text": [{"type": "text", "text": {"content": _truncate(raw_summary)}}]
                    },
                }
            )
        response = self._client.pages.create(
            parent={"database_id": self._settings.notion_sessions_db_id},
            properties=self._session_properties(session),
            children=children,
        )
        return str(response["id"])

    def create_exam_record(self, exam: ExamRecord) -> str:
        response = self._client.pages.create(
            parent={"database_id": self._settings.notion_exams_db_id},
            properties=self._exam_properties(exam),
        )
        return str(response["id"])

    def _find_topic_page_id(self, topic: TopicState) -> str | None:
        response = self._query_all(
            self._settings.notion_topics_db_id,
            filter={
                "and": [
                    {"property": "Course", "select": {"equals": str(topic.course)}},
                    {"property": "Topic", "rich_text": {"equals": topic.topic}},
                    {"property": "Subtopic", "rich_text": {"equals": topic.subtopic}},
                ]
            },
        )
        return str(response[0]["id"]) if response else None

    def _find_question_page_id(self, question: PastExamQuestion) -> str | None:
        response = self._query_all(
            self._settings.notion_past_exams_db_id,
            filter={
                "and": [
                    {"property": "Course", "select": {"equals": str(question.course)}},
                    {"property": "Exam Source", "rich_text": {"equals": question.exam_source}},
                    {"property": "Question ID", "rich_text": {"equals": question.question_id}},
                ]
            },
        )
        return str(response[0]["id"]) if response else None

    def _topic_properties(self, topic: TopicState) -> dict[str, Any]:
        return {
            "Name": _title(_topic_name(topic)),
            "Course": _select(str(topic.course)),
            "Topic": _rich_text(topic.topic),
            "Subtopic": _rich_text(topic.subtopic),
            "Strength Score": _number(topic.strength_score),
            "Estimated Strength": _select(str(topic.estimated_strength)),
            "Stability": _select(str(topic.stability)),
            "Last Seen": _date(topic.last_seen),
            "Last Result": _select(str(topic.last_result) if topic.last_result else None),
            "Reasoning Quality": _select(
                str(topic.reasoning_quality) if topic.reasoning_quality else None
            ),
            "Difficulty": _select(str(topic.difficulty) if topic.difficulty else None),
            "Error Types": _multi_select(topic.error_types),
            "Notes": _rich_text(topic.notes),
            "Review Priority": _number(topic.review_priority),
        }

    def _question_properties(self, question: PastExamQuestion) -> dict[str, Any]:
        return {
            "Name": _title(_question_name(question)),
            "Course": _select(str(question.course)),
            "Exam Source": _rich_text(question.exam_source),
            "Year": _number(question.year),
            "Session": _rich_text(question.session),
            "Zone": _rich_text(question.zone),
            "Question ID": _rich_text(question.question_id),
            "Topic": _rich_text(question.topic),
            "Subtopic": _rich_text(question.subtopic),
            "Status": _select(str(question.status)),
            "Reasoning Quality": _select(
                str(question.reasoning_quality) if question.reasoning_quality else None
            ),
            "Last Attempt": _date(question.last_attempt),
            "Needs Revisit": _checkbox(question.needs_revisit),
            "Notes": _rich_text(question.notes),
        }

    def _session_properties(self, session: SessionLog) -> dict[str, Any]:
        return {
            "Name": _title(f"{session.date.isoformat()} - {session.course_focus}"),
            "Date": _date(session.date),
            "Course Focus": _select(str(session.course_focus)),
            "Blocks Completed": _multi_select(session.blocks_completed),
            "Topics Touched": _rich_text(", ".join(session.topics_touched)),
            "Errors Observed": _multi_select(session.errors_observed),
            "Topics Strengthened": _rich_text(", ".join(session.topics_strengthened)),
            "Topics Marked Fragile": _rich_text(", ".join(session.topics_marked_fragile)),
            "Past Exam Questions Completed": _rich_text(
                ", ".join(session.past_exam_questions_completed)
            ),
            "Next Session Anchor": _rich_text(session.next_session_anchor),
            "Full Simulation": _checkbox(session.full_simulation),
            "Notes": _rich_text(session.notes),
        }

    def _exam_properties(self, exam: ExamRecord) -> dict[str, Any]:
        return {
            "Name": _title(exam.exam_name),
            "Course": _select(str(exam.course)),
            "Exam Date": _date(exam.exam_date),
            "Focus Start": _date(exam.focus_start),
            "Exam Source": _rich_text(exam.exam_source),
            "Paper File Paths": _rich_text("\n".join(str(path) for path in exam.paper_file_paths)),
            "Commentary File Paths": _rich_text(
                "\n".join(str(path) for path in exam.commentary_file_paths)
            ),
            "Imported At": _date(exam.imported_at),
            "Question Count": _number(exam.question_count),
            "Notes": _rich_text(exam.notes),
        }

    def _topic_from_page(self, page: dict[str, Any]) -> TopicState:
        props = page["properties"]
        return TopicState(
            page_id=page["id"],
            topic=_plain_text(props.get("Topic", {})) or _plain_text(props.get("Name", {})),
            subtopic=_plain_text(props.get("Subtopic", {})),
            course=Course(_plain_text(props.get("Course", {}))),
            strength_score=_number_value(props.get("Strength Score", {})),
            estimated_strength=_plain_text(props.get("Estimated Strength", {})) or "weak",
            stability=_plain_text(props.get("Stability", {})) or "unstable",
            last_seen=_date_value(props.get("Last Seen", {})),
            last_result=_plain_text(props.get("Last Result", {})) or None,
            reasoning_quality=_plain_text(props.get("Reasoning Quality", {})) or None,
            difficulty=_plain_text(props.get("Difficulty", {})) or None,
            error_types=_multi_select_value(props.get("Error Types", {})),
            notes=_plain_text(props.get("Notes", {})),
            review_priority=_number_value(props.get("Review Priority", {})),
        )

    def _question_from_page(self, page: dict[str, Any]) -> PastExamQuestion:
        props = page["properties"]
        return PastExamQuestion(
            page_id=page["id"],
            course=Course(_plain_text(props.get("Course", {}))),
            exam_source=_plain_text(props.get("Exam Source", {})),
            year=_number_value(props.get("Year", {})) or None,
            session=_plain_text(props.get("Session", {})),
            zone=_plain_text(props.get("Zone", {})),
            question_id=_plain_text(props.get("Question ID", {})),
            topic=_plain_text(props.get("Topic", {})),
            subtopic=_plain_text(props.get("Subtopic", {})),
            status=_plain_text(props.get("Status", {})) or "unseen",
            reasoning_quality=_plain_text(props.get("Reasoning Quality", {})) or None,
            last_attempt=_date_value(props.get("Last Attempt", {})),
            needs_revisit=_checkbox_value(props.get("Needs Revisit", {})),
            notes=_plain_text(props.get("Notes", {})),
        )

    def _exam_from_page(self, page: dict[str, Any]) -> ExamRecord:
        props = page["properties"]
        return ExamRecord(
            page_id=page["id"],
            course=_plain_text(props.get("Course", {})),
            exam_name=_plain_text(props.get("Name", {})),
            exam_date=_date_value(props.get("Exam Date", {})) or date.today(),
            focus_start=_date_value(props.get("Focus Start", {})),
            exam_source=_plain_text(props.get("Exam Source", {})),
            paper_file_paths=_split_paths(_plain_text(props.get("Paper File Paths", {}))),
            commentary_file_paths=_split_paths(_plain_text(props.get("Commentary File Paths", {}))),
            imported_at=datetime.combine(
                _date_value(props.get("Imported At", {})) or date.today(),
                datetime.min.time(),
            ),
            question_count=_number_value(props.get("Question Count", {})),
            notes=_plain_text(props.get("Notes", {})),
        )

    def _session_from_page(self, page: dict[str, Any]) -> SessionLog:
        props = page["properties"]
        session_date = _date_value(props.get("Date", {})) or date.today()
        return SessionLog(
            page_id=page["id"],
            date=session_date,
            course_focus=Course(_plain_text(props.get("Course Focus", {}))),
            blocks_completed=_multi_select_value(props.get("Blocks Completed", {})),
            topics_touched=_split_plain_list(_plain_text(props.get("Topics Touched", {}))),
            errors_observed=_multi_select_value(props.get("Errors Observed", {})),
            topics_strengthened=_split_plain_list(
                _plain_text(props.get("Topics Strengthened", {}))
            ),
            topics_marked_fragile=_split_plain_list(
                _plain_text(props.get("Topics Marked Fragile", {}))
            ),
            past_exam_questions_completed=_split_plain_list(
                _plain_text(props.get("Past Exam Questions Completed", {}))
            ),
            next_session_anchor=_plain_text(props.get("Next Session Anchor", {})),
            full_simulation=_checkbox_value(props.get("Full Simulation", {})),
            notes=_plain_text(props.get("Notes", {})),
        )


def _split_plain_list(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


def _split_paths(value: str) -> list[Path]:
    return [Path(item.strip()) for item in value.splitlines() if item.strip()]
