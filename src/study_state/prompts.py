"""Rendering functions for Custom GPT session-start context."""

from __future__ import annotations

from study_state.schemas.models import SnapshotData, TopicState


def _topic_label(topic: TopicState) -> str:
    label = topic.topic
    if topic.subtopic:
        label = f"{label} / {topic.subtopic}"
    details: list[str] = []
    details.append(f"strength {topic.strength_score}/5")
    details.append(str(topic.stability))
    if topic.reasoning_quality:
        details.append(f"reasoning {topic.reasoning_quality}")
    if topic.error_types:
        details.append(f"errors: {', '.join(topic.error_types[:2])}")
    return f"- {label} ({'; '.join(details)})"


def _section(title: str, lines: list[str]) -> list[str]:
    return [title, *(lines or ["- None recorded"])]


def render_snapshot(data: SnapshotData) -> str:
    """Render a compact block to paste into a Custom GPT session."""

    recurring = [f"- {name}: {count}" for name, count in data.recurring_errors]
    simulation_line = (
        "- Full 3-hour simulation still required."
        if data.full_simulation_required
        else "- Full 3-hour simulation already recorded."
    )

    lines: list[str] = [
        "STUDY STATE SNAPSHOT",
        f"Date: {data.date.isoformat()}",
        (
            f"Course priority: {data.active_course}"
            + (f" / {data.active_exam_name}" if data.active_exam_name else "")
            + f" ({data.days_until_exam} days until exam)"
        ),
        "",
        *_section("Weakest topics", [_topic_label(topic) for topic in data.weakest_topics]),
        "",
        *_section("Unstable topics", [_topic_label(topic) for topic in data.unstable_topics]),
        "",
        *_section("Fragile topics", [_topic_label(topic) for topic in data.fragile_topics]),
        "",
        *_section(
            "Strong topics to skip unless exam-critical",
            [_topic_label(topic) for topic in data.strong_topics],
        ),
        "",
        *_section("Recurring error patterns", recurring),
        "",
        "Past exam coverage",
        f"- {data.past_exam_completed}/{data.past_exam_total} completed",
        f"- {data.coverage_warning}",
        simulation_line,
        "",
        "Recommended daily-practice blocks",
        "- Block 1: Weakness Fix",
        "- Block 2: Past Exam (mandatory)",
        "- Block 3: Reinforcement / Interleaving",
        "- Block 4: Timed practice if relevant",
        "",
        "Start commands",
        r"\knowledge-gaps",
        r"\daily-practice",
    ]
    return "\n".join(lines).strip() + "\n"
