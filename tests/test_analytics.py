from datetime import date

from study_state.analytics import (
    active_course,
    build_snapshot_data,
    linear_coverage_warning,
    recurring_errors,
)
from study_state.schemas.models import (
    ExamRecord,
    PastExamQuestion,
    PastExamStatus,
    ReasoningQuality,
    Result,
    SessionLog,
    Stability,
    TopicState,
)


def test_active_course_uses_nearest_upcoming_exam() -> None:
    exams = [
        ExamRecord(course="EC1002", exam_name="Economics", exam_date=date(2026, 5, 8)),
        ExamRecord(course="ST3189", exam_name="Machine Learning", exam_date=date(2026, 5, 20)),
    ]

    assert active_course(date(2026, 5, 7), exams) == "EC1002"
    assert active_course(date(2026, 5, 8), exams) == "EC1002"
    assert active_course(date(2026, 5, 9), exams) == "ST3189"


def test_linear_coverage_warning_uses_stored_focus_start() -> None:
    exam = ExamRecord(
        course="EC1002",
        exam_name="Economics",
        exam_date=date(2026, 5, 8),
        focus_start=date(2026, 4, 27),
    )

    warning = linear_coverage_warning(date(2026, 5, 3), exam, completed=1, total=12)

    assert warning.startswith("Behind pace")
    assert "expected at least" in warning


def test_snapshot_data_classifies_topics_and_coverage() -> None:
    topics = [
        TopicState(
            course="EC1002",
            topic="IS Curve",
            strength_score=1,
            stability=Stability.FRAGILE,
            last_result=Result.INCORRECT,
            reasoning_quality=ReasoningQuality.WEAK,
            error_types=["Incomplete reasoning", "Weak wording"],
        ),
        TopicState(
            course="EC1002",
            topic="Balance of payments",
            strength_score=5,
            stability=Stability.STABLE,
            last_result=Result.CORRECT,
            reasoning_quality=ReasoningQuality.STRONG,
        ),
    ]
    questions = [
        PastExamQuestion(
            course="EC1002",
            exam_source="May 2024",
            question_id="Q1",
            status=PastExamStatus.CORRECT,
        ),
        PastExamQuestion(course="EC1002", exam_source="May 2023", question_id="Q2"),
    ]
    exams = [
        ExamRecord(
            course="EC1002",
            exam_name="Economics",
            exam_date=date(2026, 5, 8),
            focus_start=date(2026, 4, 27),
        )
    ]

    snapshot = build_snapshot_data(date(2026, 4, 27), exams, topics, questions, [])

    assert snapshot.active_course == "EC1002"
    assert snapshot.weakest_topics[0].topic == "IS Curve"
    assert snapshot.fragile_topics[0].topic == "IS Curve"
    assert snapshot.strong_topics[0].topic == "Balance of payments"
    assert snapshot.past_exam_completed == 1
    assert snapshot.past_exam_total == 2
    assert snapshot.full_simulation_required is True


def test_recurring_errors_aggregates_topics_and_sessions() -> None:
    topics = [
        TopicState(
            course="EC1002",
            topic="Externalities",
            error_types=["Weak wording", "Weak wording"],
        )
    ]
    sessions = [
        SessionLog(
            date=date(2026, 4, 27),
            course_focus="EC1002",
            errors_observed=["Weak wording", "Algebra"],
        )
    ]

    assert recurring_errors(topics, sessions)[0] == ("Weak wording", 3)
