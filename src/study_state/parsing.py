"""Heuristic parsers for GPT end-session summaries."""

from __future__ import annotations

import re
from datetime import date

from study_state.schemas.models import (
    Course,
    ParsedSessionUpdate,
    PastExamQuestion,
    PastExamStatus,
    ReasoningQuality,
    Result,
    SessionLog,
    Stability,
    TopicState,
)

_HEADING_RE = re.compile(r"^\s{0,3}(?:#{1,6}\s*)?(?P<name>[A-Za-z][A-Za-z\s/-]+):?\s*$")
_BULLET_RE = re.compile(r"^\s*(?:[-*]|\d+[.)])\s+(?P<value>.+?)\s*$")
_KEY_VALUE_RE = re.compile(r"^\s*(?:[-*]\s*)?(?P<key>[A-Za-z][A-Za-z\s/-]+):\s*(?P<value>.+?)\s*$")
_QUESTION_RE = re.compile(r"\b(?P<qid>Q(?:uestion)?\s*\d+[A-Za-z]?)\b", re.IGNORECASE)


def _normalise_key(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", value.strip().lower()).strip("_")


def _split_values(value: str) -> list[str]:
    parts = re.split(r",|;", value)
    return [part.strip(" -\t") for part in parts if part.strip(" -\t")]


def _parse_sections(text: str) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {}
    current: str | None = None
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue

        key_value = _KEY_VALUE_RE.match(line)
        if key_value:
            key = _normalise_key(key_value.group("key"))
            sections.setdefault(key, []).extend(_split_values(key_value.group("value")))
            current = key
            continue

        heading = _HEADING_RE.match(line)
        if heading and len(line) <= 60:
            current = _normalise_key(heading.group("name"))
            sections.setdefault(current, [])
            continue

        bullet = _BULLET_RE.match(line)
        if bullet and current:
            sections.setdefault(current, []).append(bullet.group("value").strip())
    return sections


def _first(sections: dict[str, list[str]], *keys: str) -> str:
    for key in keys:
        values = sections.get(key, [])
        if values:
            return values[0]
    return ""


def _items(sections: dict[str, list[str]], *keys: str) -> list[str]:
    values: list[str] = []
    for key in keys:
        values.extend(sections.get(key, []))
    return values


def _parse_course(value: str, fallback: Course) -> Course:
    return value.strip() or fallback


def _topic_parts(label: str) -> tuple[str, str]:
    cleaned = label.strip()
    for sep in (" / ", " > ", " - "):
        if sep in cleaned:
            topic, subtopic = cleaned.split(sep, 1)
            return topic.strip(), subtopic.strip()
    return cleaned, ""


def _reasoning_from_text(text: str) -> ReasoningQuality | None:
    lowered = text.lower()
    if "weak" in lowered:
        return ReasoningQuality.WEAK
    if "acceptable" in lowered or "ok" in lowered:
        return ReasoningQuality.ACCEPTABLE
    if "strong" in lowered:
        return ReasoningQuality.STRONG
    return None


def parse_session_summary(
    text: str, today: date | None = None, default_course: Course | None = None
) -> ParsedSessionUpdate:
    """Parse a GPT session summary without requiring a brittle exact format."""

    session_date = today or date.today()
    fallback_course = default_course or "Unassigned"
    sections = _parse_sections(text)
    course = _parse_course(_first(sections, "course_focus", "course"), fallback_course)

    blocks_completed = _items(sections, "blocks_completed", "blocks", "completed_blocks")
    topics_touched = _items(sections, "topics_touched", "topics")
    errors_observed = _items(sections, "errors_observed", "errors", "error_types")
    topics_strengthened = _items(sections, "topics_strengthened", "strengthened")
    topics_marked_fragile = _items(sections, "topics_marked_fragile", "fragile_topics")
    past_exam_questions = _items(
        sections,
        "past_exam_questions_completed",
        "past_exam_completed",
        "past_exam_questions",
    )
    next_anchor = _first(sections, "next_session_anchor", "next_session", "anchor")
    lowered = text.lower()
    full_simulation = "full simulation" in lowered or "3-hour simulation" in lowered

    session = SessionLog(
        date=session_date,
        course_focus=course,
        blocks_completed=blocks_completed,
        topics_touched=topics_touched,
        errors_observed=errors_observed,
        topics_strengthened=topics_strengthened,
        topics_marked_fragile=topics_marked_fragile,
        past_exam_questions_completed=past_exam_questions,
        next_session_anchor=next_anchor,
        full_simulation=full_simulation,
        notes=text[:1800],
    )

    topic_updates: list[TopicState] = []
    for label in topics_strengthened:
        topic, subtopic = _topic_parts(label)
        topic_updates.append(
            TopicState(
                course=course,
                topic=topic,
                subtopic=subtopic,
                strength_score=4,
                estimated_strength="strong",
                stability=Stability.STABLE,
                last_seen=session_date,
                last_result=Result.CORRECT,
                reasoning_quality=ReasoningQuality.STRONG,
                error_types=[],
                notes="Auto-updated from end-session summary.",
            )
        )
    for label in topics_marked_fragile:
        topic, subtopic = _topic_parts(label)
        topic_updates.append(
            TopicState(
                course=course,
                topic=topic,
                subtopic=subtopic,
                strength_score=1,
                estimated_strength="weak",
                stability=Stability.FRAGILE,
                last_seen=session_date,
                last_result=Result.INCORRECT,
                reasoning_quality=ReasoningQuality.WEAK,
                error_types=errors_observed,
                notes="Marked fragile from end-session summary.",
            )
        )

    exam_updates: list[PastExamQuestion] = []
    for label in past_exam_questions:
        match = _QUESTION_RE.search(label)
        if not match:
            continue
        lowered_label = label.lower()
        if "incorrect" in lowered_label:
            status = PastExamStatus.INCORRECT
        elif "fragile" in lowered_label:
            status = PastExamStatus.FRAGILE
        else:
            status = PastExamStatus.CORRECT if "correct" in lowered_label else PastExamStatus.SEEN
        exam_updates.append(
            PastExamQuestion(
                course=course,
                exam_source=label.replace(match.group("qid"), "").strip(" -:") or "Unknown",
                question_id=match.group("qid").replace(" ", ""),
                status=status,
                reasoning_quality=_reasoning_from_text(label),
                last_attempt=session_date,
                needs_revisit=status in {PastExamStatus.INCORRECT, PastExamStatus.FRAGILE},
                notes="Auto-updated from end-session summary.",
            )
        )

    return ParsedSessionUpdate(
        session=session,
        topic_updates=topic_updates,
        exam_updates=exam_updates,
        raw_text=text,
    )
