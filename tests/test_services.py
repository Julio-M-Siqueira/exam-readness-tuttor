from __future__ import annotations

from datetime import date

from study_state.schemas.models import ExamRecord, PastExamQuestion, SessionLog, TopicState
from study_state.services import generate_snapshot_text, record_end_session


class FakeStore:
    def __init__(self) -> None:
        self.topics: list[TopicState] = []
        self.questions: list[PastExamQuestion] = []
        self.sessions: list[SessionLog] = []
        self.exams: list[ExamRecord] = []

    def check_databases(self) -> dict[str, str]:
        return {
            "topics": "Topics",
            "past_exams": "Past Exams",
            "sessions": "Sessions",
            "exams": "Exams",
        }

    def list_topics(self) -> list[TopicState]:
        return self.topics

    def list_past_exam_questions(self) -> list[PastExamQuestion]:
        return self.questions

    def list_sessions(self) -> list[SessionLog]:
        return self.sessions

    def list_exams(self) -> list[ExamRecord]:
        return self.exams

    def upsert_topic(self, topic: TopicState) -> str:
        self.topics.append(topic)
        return f"topic-{len(self.topics)}"

    def upsert_past_exam_question(self, question: PastExamQuestion) -> str:
        self.questions.append(question)
        return f"question-{len(self.questions)}"

    def create_session_log(self, session: SessionLog, raw_summary: str = "") -> str:
        self.sessions.append(session.model_copy(update={"notes": raw_summary[:1800]}))
        return f"session-{len(self.sessions)}"

    def create_exam_record(self, exam: ExamRecord) -> str:
        self.exams.append(exam)
        return f"exam-{len(self.exams)}"


def test_record_end_session_updates_clear_gap_state() -> None:
    store = FakeStore()
    summary = """
Course Focus: EC1002
Topics Marked Fragile:
- IS Curve - Derivation
Past Exam Questions Completed:
- May 2024 Q3 incorrect weak
"""

    parsed = record_end_session(store, summary, today=date(2026, 4, 27))

    assert len(parsed.topic_updates) == 1
    assert store.topics[0].topic == "IS Curve"
    assert len(store.questions) == 1
    assert len(store.sessions) == 1


def test_generate_snapshot_text_uses_store_state() -> None:
    store = FakeStore()
    store.exams.append(
        ExamRecord(course="EC1002", exam_name="Economics", exam_date=date(2026, 5, 8))
    )
    store.topics.append(TopicState(course="EC1002", topic="IS Curve", strength_score=1))

    text = generate_snapshot_text(store, today=date(2026, 4, 27))

    assert "STUDY STATE SNAPSHOT" in text
    assert "IS Curve" in text
