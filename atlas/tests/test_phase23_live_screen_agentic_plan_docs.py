"""Phase 23 tests: live screen and agentic app control plan stays visible."""

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def read_doc(relative_path: str) -> str:
    return (REPO_ROOT / relative_path).read_text(encoding="utf-8")


def test_phase23_plan_captures_live_screen_agentic_scope() -> None:
    text = read_doc("docs/phase23_live_screen_agentic_app_control_plan.md")

    required_phrases = (
        "canli ekran baglami",
        "observe-act-observe",
        "UI Automation/accessibility",
        "OCR",
        "Spotify",
        "Hazir Spotify search tool'u olmadan",
        "screen.observe",
        "TaskPlan",
        "Common App Packs",
        "Powerful Personal Assistant Release",
    )
    for phrase in required_phrases:
        assert phrase in text


def test_phase23_plan_is_linked_from_handoff_docs() -> None:
    for relative_path in (
        "CurrentState.md",
        "AtlasPerfectAssistantTracer.md",
        "FullAtlasImplementationPlan.md",
        "AtlasPlanTracer.md",
        "README.md",
        "docs/v1_release_checklist.md",
        "docs/phase22_controlled_computer_app_actions_plan.md",
    ):
        text = read_doc(relative_path)
        assert "docs/phase23_live_screen_agentic_app_control_plan.md" in text
        assert "Phase 23" in text
