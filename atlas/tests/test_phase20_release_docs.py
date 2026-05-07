"""Phase 20 tests: real Windows QA artifacts stay recordable and fake-first."""

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def read_doc(relative_path: str) -> str:
    return (REPO_ROOT / relative_path).read_text(encoding="utf-8")


def test_phase20_qa_results_artifact_records_manual_gates() -> None:
    text = read_doc("docs/phase20_real_windows_qa_results.md")

    required_sections = (
        "## Automated Gate Record",
        "## Manual Tray And Window Result",
        "## Manual Audio Result",
        "## Manual Wake-Word Result",
        "## Manual Realtime And Voice Result",
        "## Manual Startup Result",
        "## Diagnostics And Telemetry Result",
        "## Known Issues Found In Phase 20",
        "## Release Decision",
    )
    for section in required_sections:
        assert section in text

    assert "python -m atlas.app.main --release-readiness" in text
    assert "must not open a real Realtime network" in text
    assert "Result: Not run" in text
    assert "Known issue IDs: Pending" in text


def test_v1_release_checklist_carries_phase20_handoff_and_known_issues() -> None:
    text = read_doc("docs/v1_release_checklist.md")

    assert "docs/phase20_real_windows_qa_results.md" in text
    assert "## Release Gate" in text
    assert "## Known Issues And Handoff" in text
    assert "## Release Decision Rubric" in text

    for issue_id in ("V1-KI-001", "V1-KI-002", "V1-KI-006", "P20-KI-001"):
        assert issue_id in text

    assert "Raw API keys, tokens" in text
    assert "Real Windows QA is opt-in and manual" in text
