"""Phase 21 tests: requested product plan stays visible in handoff docs."""

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def read_doc(relative_path: str) -> str:
    return (REPO_ROOT / relative_path).read_text(encoding="utf-8")


def test_phase21_plan_captures_requested_product_scope() -> None:
    text = read_doc("docs/phase21_wake_word_ui_control_plan.md")

    required_phrases = (
        "local wake-word listening mode",
        "`hey atlas` starts a bounded Realtime conversation",
        "does not keep a full Realtime API session open while idle",
        "modern main assistant window",
        "Push-to-talk is available in the UI",
        "Browser and desktop-app actions",
        "typed commands and fake-first tests",
    )
    for phrase in required_phrases:
        assert phrase in text


def test_phase21_plan_is_linked_from_memory_and_release_handoff() -> None:
    for relative_path in (
        "CurrentState.md",
        "AtlasPerfectAssistantTracer.md",
        "FullAtlasImplementationPlan.md",
        "AtlasPlanTracer.md",
        "README.md",
        "docs/v1_release_checklist.md",
    ):
        text = read_doc(relative_path)
        assert "docs/phase21_wake_word_ui_control_plan.md" in text
        assert "Phase 21" in text
