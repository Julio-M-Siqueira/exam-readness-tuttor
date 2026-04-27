"""Pure analytics for adaptive study state."""

from __future__ import annotations

from collections import Counter
from datetime import date
from math import ceil

from study_state.schemas.models import (
    Course,
    Difficulty,
    EstimatedStrength,
    ExamRecord,
    PastExamQuestion,
    PastExamStatus,
    ReasoningQuality,
    Result,
    SessionLog,
    SnapshotData,
    Stability,
    TopicState,
)

UNASSIGNED_COURSE = "Unassigned"


def active_exam(today: date, exams: list[ExamRecord]) -> ExamRecord | None:
    """Return the nearest upcoming exam, falling back to the most recent known exam."""

    if not exams:
        return None
    upcoming = [exam for exam in exams if exam.exam_date >= today]
    if upcoming:
        return min(upcoming, key=lambda exam: exam.exam_date)
    return max(exams, key=lambda exam: exam.exam_date)


def active_course(today: date, exams: list[ExamRecord]) -> Course:
    """Return the active course focus from stored exam records."""

    exam = active_exam(today, exams)
    return exam.course if exam else UNASSIGNED_COURSE


def exam_date_for(course: Course, exams: list[ExamRecord]) -> date | None:
    """Return the nearest known exam date for a course."""

    course_exams = [exam for exam in exams if exam.course == course]
    if not course_exams:
        return None
    return min(course_exams, key=lambda exam: exam.exam_date).exam_date


def focus_start_for(exam: ExamRecord) -> date:
    """Return the stored focus start, falling back to the import date."""

    return exam.focus_start or exam.imported_at.date()


def days_until_exam(today: date, exam: ExamRecord | None) -> int:
    """Return non-negative whole days until the exam."""

    if exam is None:
        return 0
    return max((exam.exam_date - today).days, 0)


def compute_review_priority(topic: TopicState, course_focus: Course) -> int:
    """Score a topic from 0 to 10 for review urgency."""

    score = 0
    if topic.course == course_focus:
        score += 2

    score += max(0, 5 - topic.strength_score)

    if topic.stability == Stability.FRAGILE:
        score += 4
    elif topic.stability == Stability.UNSTABLE:
        score += 2
    elif topic.stability == Stability.STABLE:
        score -= 1

    if topic.last_result == Result.INCORRECT:
        score += 3
    elif topic.last_result == Result.PARTIAL:
        score += 2
    elif topic.last_result == Result.CORRECT:
        score -= 1

    if topic.reasoning_quality == ReasoningQuality.WEAK:
        score += 2
    elif topic.reasoning_quality == ReasoningQuality.ACCEPTABLE:
        score += 1
    elif topic.reasoning_quality == ReasoningQuality.STRONG:
        score -= 1

    if topic.difficulty == Difficulty.HARD:
        score += 1

    score += min(len(topic.error_types), 3)

    if topic.estimated_strength == EstimatedStrength.STRONG:
        score -= 1

    return max(0, min(score, 10))


def with_priorities(topics: list[TopicState], course_focus: Course) -> list[TopicState]:
    """Return topics with recalculated review priorities."""

    return [
        topic.model_copy(update={"review_priority": compute_review_priority(topic, course_focus)})
        for topic in topics
    ]


def _course_topics(topics: list[TopicState], course: Course) -> list[TopicState]:
    return [topic for topic in topics if topic.course == course]


def weakest_topics(topics: list[TopicState], course: Course, limit: int = 5) -> list[TopicState]:
    """Return the highest-priority weak topics."""

    ranked = with_priorities(_course_topics(topics, course), course)
    return sorted(
        ranked,
        key=lambda topic: (topic.review_priority, 5 - topic.strength_score, topic.topic),
        reverse=True,
    )[:limit]


def unstable_topics(topics: list[TopicState], course: Course, limit: int = 5) -> list[TopicState]:
    """Return topics with shaky reasoning or unstable state."""

    candidates = [
        topic
        for topic in _course_topics(topics, course)
        if topic.stability == Stability.UNSTABLE
        or (
            topic.last_result == Result.CORRECT
            and topic.reasoning_quality in {ReasoningQuality.ACCEPTABLE, ReasoningQuality.WEAK}
        )
        or (topic.difficulty in {Difficulty.OK, Difficulty.HARD} and topic.strength_score <= 3)
    ]
    return weakest_topics(candidates, course, limit)


def fragile_topics(topics: list[TopicState], course: Course, limit: int = 5) -> list[TopicState]:
    """Return explicitly fragile or repeated-error topics."""

    candidates = [
        topic
        for topic in _course_topics(topics, course)
        if topic.stability == Stability.FRAGILE
        or topic.last_result == Result.INCORRECT
        or len(topic.error_types) >= 2
    ]
    return weakest_topics(candidates, course, limit)


def strong_topics_to_skip(
    topics: list[TopicState], course: Course, limit: int = 5
) -> list[TopicState]:
    """Return strong topics that can be skipped unless exam-critical."""

    candidates = [
        topic
        for topic in _course_topics(topics, course)
        if topic.strength_score >= 4
        and topic.stability == Stability.STABLE
        and topic.last_result == Result.CORRECT
        and topic.reasoning_quality == ReasoningQuality.STRONG
    ]
    return sorted(candidates, key=lambda topic: (topic.strength_score, topic.topic), reverse=True)[
        :limit
    ]


def recurring_errors(
    topics: list[TopicState], sessions: list[SessionLog] | None = None, limit: int = 6
) -> list[tuple[str, int]]:
    """Aggregate recurring error patterns across topics and sessions."""

    counter: Counter[str] = Counter()
    for topic in topics:
        counter.update(error for error in topic.error_types if error and error.lower() != "none")
    for session in sessions or []:
        counter.update(
            error for error in session.errors_observed if error and error.lower() != "none"
        )
    return counter.most_common(limit)


def past_exam_coverage(
    questions: list[PastExamQuestion], course: Course
) -> tuple[int, int, list[PastExamQuestion]]:
    """Return completed count, total count, and revisit-needed questions for a course."""

    course_questions = [question for question in questions if question.course == course]
    completed_statuses = {PastExamStatus.CORRECT, PastExamStatus.INCORRECT, PastExamStatus.FRAGILE}
    completed = sum(question.status in completed_statuses for question in course_questions)
    revisit = [
        question
        for question in course_questions
        if question.needs_revisit
        or question.status in {PastExamStatus.INCORRECT, PastExamStatus.FRAGILE}
    ]
    return completed, len(course_questions), revisit


def linear_coverage_warning(
    today: date, exam: ExamRecord | None, completed: int, total: int
) -> str:
    """Return a compact on-track/behind message for linear past-exam coverage."""

    if exam is None:
        return "No exam schedule found; add a course exam before judging coverage."
    if total == 0:
        return "No past exam inventory found; add questions before judging coverage."

    start = focus_start_for(exam)
    end = exam.exam_date
    window_days = max((end - start).days, 1)
    elapsed_days = min(max((today - start).days, 0), window_days)
    expected = ceil(total * elapsed_days / window_days)
    remaining = max(total - completed, 0)

    if completed < expected:
        return (
            f"Behind pace: {completed}/{total} completed; expected at least {expected} "
            f"by {today.isoformat()}. Remaining: {remaining}."
        )
    return f"On track: {completed}/{total} completed. Remaining: {remaining}."


def full_simulation_required(sessions: list[SessionLog], course: Course) -> bool:
    """Return whether the course still lacks a full 3-hour simulation session."""

    return not any(
        session.course_focus == course and session.full_simulation for session in sessions
    )


def build_snapshot_data(
    today: date,
    exams: list[ExamRecord],
    topics: list[TopicState],
    questions: list[PastExamQuestion],
    sessions: list[SessionLog],
) -> SnapshotData:
    """Compute the complete snapshot data structure."""

    exam = active_exam(today, exams)
    course = exam.course if exam else UNASSIGNED_COURSE
    completed, total, _revisit = past_exam_coverage(questions, course)
    return SnapshotData(
        date=today,
        active_course=course,
        active_exam_name=exam.exam_name if exam else "",
        active_exam_date=exam.exam_date if exam else None,
        days_until_exam=days_until_exam(today, exam),
        weakest_topics=weakest_topics(topics, course),
        unstable_topics=unstable_topics(topics, course),
        fragile_topics=fragile_topics(topics, course),
        strong_topics=strong_topics_to_skip(topics, course),
        recurring_errors=recurring_errors(_course_topics(topics, course), sessions),
        past_exam_completed=completed,
        past_exam_total=total,
        coverage_warning=linear_coverage_warning(today, exam, completed, total),
        full_simulation_required=full_simulation_required(sessions, course),
    )
