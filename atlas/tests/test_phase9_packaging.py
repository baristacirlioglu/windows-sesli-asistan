"""Phase 9 tests: packaging, paths, startup, smoke and --release-smoke flag."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from unittest import mock

# ── Path resolution ─────────────────────────────────────────────────────


class TestBundleRoot:
    def test_not_frozen_returns_cwd(self):
        from atlas.packaging.paths import bundle_root

        with mock.patch("atlas.packaging.paths._FROZEN", False):
            root = bundle_root()
            assert root == Path.cwd().resolve()

    def test_frozen_returns_executable_parent(self, tmp_path: Path):
        from atlas.packaging import paths as paths_mod

        fake_exe = tmp_path / "atlas-assistant.exe"
        fake_exe.touch()
        with (
            mock.patch.object(paths_mod, "_FROZEN", True),
            mock.patch.object(sys, "executable", str(fake_exe)),
        ):
            root = paths_mod.bundle_root()
            assert root == tmp_path


class TestResolveUserDataPath:
    def test_relative_resolves_to_user_data_root(self, tmp_path: Path):
        from atlas.packaging import paths as paths_mod

        with mock.patch.object(paths_mod, "user_data_root", return_value=tmp_path):
            result = paths_mod.resolve_user_data_path(".env")
            assert result == tmp_path / ".env"

    def test_absolute_returned_as_is(self, tmp_path: Path):
        from atlas.packaging import paths as paths_mod

        abs_path = tmp_path / "some" / "abs.json"
        result = paths_mod.resolve_user_data_path(abs_path)
        assert result == abs_path

    def test_env_file_path_uses_override(self, tmp_path: Path):
        from atlas.packaging import paths as paths_mod

        override = str(tmp_path / "custom.env")
        with mock.patch.dict(os.environ, {"ATLAS_ENV_FILE": override}):
            result = paths_mod.env_file_path()
            assert result == Path(override).resolve()


# ── Startup shortcut ────────────────────────────────────────────────────


class TestStartupShortcut:
    def test_startup_folder_uses_appdata(self):
        from atlas.packaging.startup import startup_folder

        folder = startup_folder()
        # Must end with ...\Startup on Windows
        assert folder.name == "Startup"
        assert "Start Menu" in str(folder)

    def test_shortcut_path_includes_lnk(self):
        from atlas.packaging.startup import shortcut_path

        sp = shortcut_path()
        assert sp.name == "Atlas Assistant.lnk"
        assert sp.parent.name == "Startup"

    def test_is_startup_enabled_false_when_no_shortcut(self, tmp_path: Path):
        from atlas.packaging import startup as startup_mod

        with mock.patch.object(startup_mod, "shortcut_path", return_value=tmp_path / "nofile.lnk"):
            assert not startup_mod.is_startup_enabled()

    def test_is_startup_enabled_true_when_exists(self, tmp_path: Path):
        from atlas.packaging import startup as startup_mod

        fake = tmp_path / "Atlas Assistant.lnk"
        fake.touch()
        with mock.patch.object(startup_mod, "shortcut_path", return_value=fake):
            assert startup_mod.is_startup_enabled()

    def test_remove_shortcut_deletes_file(self, tmp_path: Path, monkeypatch):
        from atlas.packaging import startup as startup_mod

        monkeypatch.setenv("APPDATA", str(tmp_path / "Roaming"))
        fake = startup_mod.shortcut_path()
        fake.parent.mkdir(parents=True)
        fake.touch()
        with mock.patch.object(startup_mod, "shortcut_path", return_value=fake):
            assert startup_mod.remove_startup_shortcut()
            assert not fake.exists()

    def test_remove_shortcut_noop_when_missing(self, tmp_path: Path, monkeypatch):
        from atlas.packaging import startup as startup_mod

        monkeypatch.setenv("APPDATA", str(tmp_path / "Roaming"))
        missing = startup_mod.shortcut_path()
        with mock.patch.object(startup_mod, "shortcut_path", return_value=missing):
            assert not startup_mod.remove_startup_shortcut()

    def test_executable_target_frozen(self, tmp_path: Path):
        from atlas.packaging import startup as startup_mod

        fake_exe = str(tmp_path / "atlas-assistant.exe")
        with (
            mock.patch.object(startup_mod, "is_frozen", return_value=True),
            mock.patch.object(sys, "executable", fake_exe),
        ):
            target, args = startup_mod._executable_target()
            assert target == fake_exe
            assert args == ""

    def test_executable_target_dev_mode(self):
        from atlas.packaging import startup as startup_mod

        with mock.patch.object(startup_mod, "is_frozen", return_value=False):
            target, args = startup_mod._executable_target()
            assert target == sys.executable
            assert "-m atlas.app.main" in args

    def test_startup_shortcut_spec_uses_dev_working_directory(self, tmp_path: Path, monkeypatch):
        from atlas.packaging import startup as startup_mod

        monkeypatch.chdir(tmp_path)
        with mock.patch.object(startup_mod, "is_frozen", return_value=False):
            spec = startup_mod.startup_shortcut_spec()
        assert spec.target_path == sys.executable
        assert spec.arguments == "-m atlas.app.main"
        assert spec.working_directory == str(tmp_path)


# ── Release smoke ───────────────────────────────────────────────────────


class TestReleaseSmoke:
    def test_smoke_passes_from_source(self):
        from atlas.packaging.smoke import run_release_smoke

        code = run_release_smoke()
        assert code == 0

    def test_release_smoke_flag_accepted(self):
        """Verify --release-smoke arg is parsed and the flag exists."""
        from atlas.app.main import _parse_args

        args = _parse_args(["--release-smoke"])
        assert args.release_smoke is True


# ── Config frozen env path ──────────────────────────────────────────────


class TestConfigFrozenPath:
    def test_load_config_uses_custom_env_file(self, tmp_path: Path):
        """Config loader respects an explicit env_file path."""
        env_file = tmp_path / ".env"
        env_file.write_text("ATLAS_MODEL=gpt-test-frozen\n", encoding="utf-8")
        from atlas.app.config import load_config

        config = load_config(env_file=str(env_file))
        assert config.model == "gpt-test-frozen"
