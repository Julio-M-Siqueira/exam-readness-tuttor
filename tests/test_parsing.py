from datetime import date

from study_state.schemas.models import PastExamStatus, Stability
from study_state.parsing import parse_session_summary


def test_parse_session_summary_preserves_raw_and_extracts_clear_updates() -> None:
    summary = """
Course Focus: EC1002
Blocks Completed: Weakness Fix, Past Exam
Errors Observed: Weak wording, Incomplete reasoning
Topics Strengthened:
- Balance of payments - Fixed exchange rates
Topics Marked Fragile:
- IS Curve - Slope intuition
Past Exam Questions Completed:
- May 2024 Zone B Q3 correct acceptable
Next Session Anchor: Externalities tax formalization
"""

    parsed = parse_session_summary(summary, today=date(2026, 4, 27))

    assert parsed.raw_text == summary
    assert parsed.session.course_focus == "EC1002"
    assert "Past Exam" in parsed.session.blocks_completed
    assert len(parsed.topic_updates) == 2
    assert parsed.topic_updates[1].stability == Stability.FRAGILE
    assert parsed.exam_updates[0].question_id == "Q3"
    assert parsed.exam_updates[0].status == PastExamStatus.CORRECT
