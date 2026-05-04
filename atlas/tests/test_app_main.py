from __future__ import annotations

from atlas.app.main import main


def test_mock_trigger_entrypoint_regression(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)

    assert main(["--mock-trigger"]) == 0
