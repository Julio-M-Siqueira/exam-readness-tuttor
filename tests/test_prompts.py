from datetime import date

from study_state.prompts import render_snapshot
from study_state.schemas.models import SnapshotData


def test_snapshot_includes_required_blocks_and_commands() -> None:
    text = render_snapshot(
        SnapshotData(
            date=date(2026, 4, 27),
            active_course="EC1002",
            days_until_exam=11,
            weakest_topics=[],
            unstable_topics=[],
            fragile_topics=[],
            strong_topics=[],
            recurring_errors=[],
            past_exam_completed=0,
            past_exam_total=10,
            coverage_warning="Behind pace",
            full_simulation_required=True,
        )
    )

    assert "Block 2: Past Exam (mandatory)" in text
    assert r"\knowledge-gaps" in text
    assert r"\daily-practice" in text
    assert "Full 3-hour simulation still required" in text
