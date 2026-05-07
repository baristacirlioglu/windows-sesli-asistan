"""Release candidate readiness checks for Atlas.

The readiness gate is intentionally fake-first. It inspects configuration,
paths, optional dependency availability and manual QA obligations without
opening a Realtime connection, starting audio streams, mutating Startup
shortcuts or launching the desktop shell.
"""

from __future__ import annotations

import importlib.util
import re
from dataclasses import asdict, dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any

from atlas.app.config import AtlasConfig, load_config, resolve_user_data_config_paths
from atlas.audio.health import build_live_audio_checklist
from atlas.audio.wake_word import describe_wake_word_setup
from atlas.packaging.paths import bundle_root, env_file_path, is_frozen
from atlas.packaging.startup import is_startup_enabled, startup_shortcut_spec
from atlas.ui.diagnostics import build_diagnostic_export_plan
from atlas.ui.shell import DesktopShellBackend


class ReleaseReadinessStatus(StrEnum):
    PASS = "pass"
    WARN = "warn"
    FAIL = "fail"
    MANUAL = "manual"


@dataclass(frozen=True)
class ReleaseReadinessCheck:
    check_id: str
    label: str
    status: ReleaseReadinessStatus
    message: str
    detail: str | None = None
    manual_steps: tuple[str, ...] = field(default_factory=tuple)

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["status"] = self.status.value
        return payload


@dataclass(frozen=True)
class ReleaseReadinessReport:
    config_summary: dict[str, Any]
    checks: tuple[ReleaseReadinessCheck, ...]

    @property
    def has_failures(self) -> bool:
        return any(check.status is ReleaseReadinessStatus.FAIL for check in self.checks)

    @property
    def status_counts(self) -> dict[str, int]:
        counts = {status.value: 0 for status in ReleaseReadinessStatus}
        for check in self.checks:
            counts[check.status.value] += 1
        return counts

    @property
    def summary_label(self) -> str:
        if self.has_failures:
            return "Readiness needs fixes"
        if self.status_counts[ReleaseReadinessStatus.MANUAL.value]:
            return "Ready for manual release QA"
        if self.status_counts[ReleaseReadinessStatus.WARN.value]:
            return "Ready with warnings"
        return "Ready"

    @property
    def manual_steps(self) -> tuple[str, ...]:
        steps: list[str] = []
        seen: set[str] = set()
        for check in self.checks:
            for step in check.manual_steps:
                if step not in seen:
                    seen.add(step)
                    steps.append(step)
        return tuple(steps)

    def to_dict(self) -> dict[str, Any]:
        return {
            "summary_label": self.summary_label,
            "has_failures": self.has_failures,
            "status_counts": self.status_counts,
            "config_summary": self.config_summary,
            "checks": [check.to_dict() for check in self.checks],
            "manual_steps": list(self.manual_steps),
        }


def run_release_readiness(config: AtlasConfig | None = None) -> int:
    """Print a release readiness report and return 0 unless hard failures exist."""
    active_config = config or _load_runtime_config()
    report = build_release_readiness_report(active_config)
    _print_release_readiness_report(report)
    return 2 if report.has_failures else 0


def build_release_readiness_report(config: AtlasConfig) -> ReleaseReadinessReport:
    checks = (
        _safe_runtime_check(config),
        _mutable_paths_check(config),
        _secret_boundary_check(config),
        _realtime_check(config),
        _audio_check(config),
        _wake_word_check(config),
        _desktop_shell_check(config),
        _startup_check(),
        _diagnostics_check(config),
        _telemetry_check(config),
        _manual_release_qa_gate(),
    )
    return ReleaseReadinessReport(config_summary=_config_summary(config), checks=checks)


def _load_runtime_config() -> AtlasConfig:
    env_path = env_file_path() if is_frozen() else None
    return resolve_user_data_config_paths(
        load_config(env_file=env_path),
        base_dir=env_path.parent if env_path else None,
    )


def _safe_runtime_check(config: AtlasConfig) -> ReleaseReadinessCheck:
    real_surfaces: list[str] = []
    if config.realtime_enabled and not config.realtime_mock_mode:
        real_surfaces.append("Realtime network")
    if not config.audio_fake_mode:
        real_surfaces.append("real audio")
    if config.desktop_shell_backend == DesktopShellBackend.PYSTRAY_PYWEBVIEW.value:
        real_surfaces.append("real desktop shell")

    if not real_surfaces:
        return ReleaseReadinessCheck(
            "safe_runtime_defaults",
            "Safe runtime defaults",
            ReleaseReadinessStatus.PASS,
            "Current config is fake-first and does not require API, audio or desktop access.",
            "headless shell, fake audio and Realtime mock/safe mode are active",
        )

    return ReleaseReadinessCheck(
        "safe_runtime_defaults",
        "Safe runtime defaults",
        ReleaseReadinessStatus.WARN,
        "Current config selects real surfaces; readiness will inspect only, not start them.",
        ", ".join(real_surfaces),
    )


def _mutable_paths_check(config: AtlasConfig) -> ReleaseReadinessCheck:
    paths = {
        "settings": config.settings_path,
        "memory": config.memory_path,
        "diagnostics": config.diagnostic_export_path,
        "telemetry": config.telemetry_path,
        "log": config.log_path,
        "audit": config.audit_log_path,
    }
    bundle = bundle_root()
    bad_paths: list[str] = []
    detail_parts: list[str] = []
    for label, raw_path in paths.items():
        if not raw_path or raw_path == ":memory:":
            continue
        path = Path(raw_path)
        detail_parts.append(f"{label}={path}")
        if is_frozen() and _is_inside(path, bundle):
            bad_paths.append(label)

    if bad_paths:
        return ReleaseReadinessCheck(
            "mutable_paths",
            "Mutable user paths",
            ReleaseReadinessStatus.FAIL,
            "Frozen release paths must not write mutable files into the bundle.",
            "bundle-scoped paths: " + ", ".join(bad_paths),
        )

    return ReleaseReadinessCheck(
        "mutable_paths",
        "Mutable user paths",
        ReleaseReadinessStatus.PASS,
        "Mutable settings, memory, diagnostics, telemetry and logs resolve safely.",
        "; ".join(detail_parts),
    )


def _secret_boundary_check(config: AtlasConfig) -> ReleaseReadinessCheck:
    settings_path = Path(config.settings_path)
    if settings_path.exists():
        text = settings_path.read_text(encoding="utf-8", errors="replace")
        if _has_settings_secret_leak(text):
            return ReleaseReadinessCheck(
                "secret_boundary",
                "Secret boundary",
                ReleaseReadinessStatus.FAIL,
                "Settings JSON contains an API-key-like or unsupported secret field.",
                "Remove secret values from settings JSON; use .env or process env instead.",
            )

    if config.openai_api_key:
        return ReleaseReadinessCheck(
            "secret_boundary",
            "Secret boundary",
            ReleaseReadinessStatus.PASS,
            "An OpenAI API key is available without being printed by readiness.",
            "Readiness does not persist or export the key.",
        )

    return ReleaseReadinessCheck(
        "secret_boundary",
        "Secret boundary",
        ReleaseReadinessStatus.WARN,
        "No OpenAI API key is configured; real Realtime QA must add one locally.",
        "Keep the key in ignored .env, ATLAS_ENV_FILE or process env only.",
        (
            "Create %LOCALAPPDATA%\\Atlas\\.env for frozen QA or use ATLAS_ENV_FILE; "
            "do not write API keys to tracked files.",
        ),
    )


def _realtime_check(config: AtlasConfig) -> ReleaseReadinessCheck:
    if config.realtime_enabled and not config.realtime_mock_mode:
        if not config.openai_api_key:
            return ReleaseReadinessCheck(
                "realtime_mode",
                "Realtime mode",
                ReleaseReadinessStatus.FAIL,
                "Realtime real mode is selected but OPENAI_API_KEY is missing.",
                "Set a local ignored key or return ATLAS_REALTIME_MOCK_MODE=true.",
            )
        return ReleaseReadinessCheck(
            "realtime_mode",
            "Realtime mode",
            ReleaseReadinessStatus.MANUAL,
            "Realtime real mode is configured; readiness will not open the network.",
            f"model={config.model}",
            (
                "Run a bounded live Realtime conversation manually with OPENAI_API_KEY set, "
                "ATLAS_REALTIME_ENABLED=true and ATLAS_REALTIME_MOCK_MODE=false.",
            ),
        )

    return ReleaseReadinessCheck(
        "realtime_mode",
        "Realtime mode",
        ReleaseReadinessStatus.PASS,
        "Realtime is in mock/safe mode for automated checks.",
        f"enabled={config.realtime_enabled}, mock_mode={config.realtime_mock_mode}",
    )


def _audio_check(config: AtlasConfig) -> ReleaseReadinessCheck:
    checklist = build_live_audio_checklist(config, check_streams=False)
    if checklist.has_failures:
        return ReleaseReadinessCheck(
            "audio_readiness",
            "Audio readiness",
            ReleaseReadinessStatus.FAIL,
            "Audio config has invalid values.",
            checklist.format_label,
        )

    if config.audio_fake_mode:
        return ReleaseReadinessCheck(
            "audio_readiness",
            "Audio readiness",
            ReleaseReadinessStatus.PASS,
            "Fake audio mode is active; readiness did not touch audio devices.",
            checklist.format_label,
            (
                "On the release machine run ATLAS_AUDIO_FAKE_MODE=false "
                "python -m atlas.app.main --live-audio-check --live-audio-check-start-streams.",
            ),
        )

    return ReleaseReadinessCheck(
        "audio_readiness",
        "Audio readiness",
        ReleaseReadinessStatus.MANUAL,
        "Real audio mode is selected; stream start remains a manual probe.",
        checklist.format_label,
        (
            "Run python -m atlas.app.main --live-audio-check --live-audio-check-start-streams "
            "and verify microphone input plus speaker output on the target device.",
        ),
    )


def _wake_word_check(config: AtlasConfig) -> ReleaseReadinessCheck:
    status = describe_wake_word_setup(config)
    detail = f"provider={status.provider}, active={status.active_provider}; {status.setup_hint}"
    if status.ready_for_real_mode:
        return ReleaseReadinessCheck(
            "wake_word_readiness",
            "Wake word readiness",
            ReleaseReadinessStatus.MANUAL,
            status.user_message,
            detail,
            (
                "Run python -m atlas.app.main --live-wake-word "
                "--live-wake-word-timeout-seconds 120 and confirm Hey Atlas detection.",
            ),
        )
    if status.mock_fallback_active:
        return ReleaseReadinessCheck(
            "wake_word_readiness",
            "Wake word readiness",
            ReleaseReadinessStatus.WARN,
            status.user_message,
            detail,
            (
                "Configure windows_speech, vosk or openwakeword on the release machine "
                "before real wake-word QA.",
            ),
        )
    return ReleaseReadinessCheck(
        "wake_word_readiness",
        "Wake word readiness",
        ReleaseReadinessStatus.FAIL,
        status.user_message,
        detail,
    )


def _desktop_shell_check(config: AtlasConfig) -> ReleaseReadinessCheck:
    backend = config.desktop_shell_backend
    if backend == DesktopShellBackend.HEADLESS.value:
        return ReleaseReadinessCheck(
            "desktop_shell",
            "Desktop shell",
            ReleaseReadinessStatus.PASS,
            "Headless shell is selected for automated checks.",
            "Real tray/window QA remains manual.",
            (
                "Install desktop extras and run python -m atlas.app.main "
                "--shell-backend pystray_pywebview on a real Windows desktop.",
            ),
        )

    if backend != DesktopShellBackend.PYSTRAY_PYWEBVIEW.value:
        return ReleaseReadinessCheck(
            "desktop_shell",
            "Desktop shell",
            ReleaseReadinessStatus.FAIL,
            "Unsupported desktop shell backend.",
            backend,
        )

    missing = tuple(
        module for module in ("pystray", "webview") if importlib.util.find_spec(module) is None
    )
    if missing and not config.desktop_shell_fallback_to_headless:
        return ReleaseReadinessCheck(
            "desktop_shell",
            "Desktop shell",
            ReleaseReadinessStatus.FAIL,
            "Real desktop shell is selected but required optional libraries are missing.",
            "missing: " + ", ".join(missing),
        )
    if missing:
        return ReleaseReadinessCheck(
            "desktop_shell",
            "Desktop shell",
            ReleaseReadinessStatus.WARN,
            "Real desktop shell dependencies are missing; fallback will use headless.",
            "missing: " + ", ".join(missing),
            ('Install with python -m pip install -e ".[dev,desktop]" before tray/window QA.',),
        )

    return ReleaseReadinessCheck(
        "desktop_shell",
        "Desktop shell",
        ReleaseReadinessStatus.MANUAL,
        "Real desktop shell dependencies are available; readiness did not launch UI.",
        "pystray and pywebview import specs found",
        (
            "Start Atlas with --shell-backend pystray_pywebview and verify tray menu, "
            "assistant, settings, memory, diagnostics and confirmation windows.",
        ),
    )


def _startup_check() -> ReleaseReadinessCheck:
    try:
        spec = startup_shortcut_spec()
        enabled = is_startup_enabled()
    except Exception as exc:
        return ReleaseReadinessCheck(
            "startup_shortcut",
            "Startup shortcut",
            ReleaseReadinessStatus.FAIL,
            "Startup shortcut specification could not be inspected.",
            str(exc),
        )

    detail = (
        f"shortcut={spec.shortcut_path}; target={spec.target_path}; "
        f"args={spec.arguments or 'none'}; cwd={spec.working_directory}"
    )
    if enabled:
        return ReleaseReadinessCheck(
            "startup_shortcut",
            "Startup shortcut",
            ReleaseReadinessStatus.PASS,
            "Atlas Startup shortcut exists for this user.",
            detail,
        )

    return ReleaseReadinessCheck(
        "startup_shortcut",
        "Startup shortcut",
        ReleaseReadinessStatus.MANUAL,
        "Atlas Startup shortcut is not installed; install/remove remains manual QA.",
        detail,
        (
            "Install the Startup shortcut, reboot or sign out/in, then verify Atlas starts "
            "from the expected target and can be removed from shell:startup.",
        ),
    )


def _diagnostics_check(config: AtlasConfig) -> ReleaseReadinessCheck:
    try:
        plan = build_diagnostic_export_plan(config)
    except Exception as exc:
        return ReleaseReadinessCheck(
            "diagnostics_export",
            "Diagnostics export",
            ReleaseReadinessStatus.FAIL,
            "Diagnostic export plan could not be built.",
            str(exc),
        )

    return ReleaseReadinessCheck(
        "diagnostics_export",
        "Diagnostics export",
        ReleaseReadinessStatus.PASS,
        "Diagnostics export path can be planned without reading real logs.",
        f"package={plan.package_location}, sources={len(plan.log_sources)}",
        (
            "After manual tray/audio/realtime QA, export diagnostics and confirm the bundle "
            "contains masked status/settings/telemetry summary only.",
        ),
    )


def _telemetry_check(config: AtlasConfig) -> ReleaseReadinessCheck:
    if config.telemetry_enabled:
        return ReleaseReadinessCheck(
            "telemetry",
            "Local telemetry",
            ReleaseReadinessStatus.PASS,
            "Local masked telemetry is enabled and remains file-only.",
            f"path={config.telemetry_path}, max_events={config.telemetry_max_events}",
        )
    return ReleaseReadinessCheck(
        "telemetry",
        "Local telemetry",
        ReleaseReadinessStatus.WARN,
        "Local telemetry is disabled; release QA will not collect product metrics.",
        "This is allowed, but diagnostics will have less runtime metric context.",
    )


def _manual_release_qa_gate() -> ReleaseReadinessCheck:
    return ReleaseReadinessCheck(
        "manual_release_qa",
        "Manual release QA",
        ReleaseReadinessStatus.MANUAL,
        "Real Windows tray, audio, wake-word, Realtime and startup behavior require manual QA.",
        "See docs/phase19_release_candidate_qa.md.",
        (
            "Run source and frozen --release-smoke on the release candidate.",
            "Verify real tray menu and windows with the desktop optional dependency installed.",
            "Probe microphone and speaker streams with fake mode disabled.",
            "Validate wake-word detection with windows_speech, vosk or openwakeword.",
            "Run a bounded real Realtime conversation with a local ignored API key.",
            "Install and remove the Startup shortcut, including a sign-in launch check.",
            "Export diagnostics after the run and inspect masking plus telemetry summary.",
        ),
    )


def _config_summary(config: AtlasConfig) -> dict[str, Any]:
    return {
        "model": config.model,
        "model_preset": config.model_preset,
        "voice_input_mode": config.voice_input_mode,
        "wake_word_provider": config.wake_word_provider,
        "desktop_shell_backend": config.desktop_shell_backend,
        "realtime_enabled": config.realtime_enabled,
        "realtime_mock_mode": config.realtime_mock_mode,
        "audio_fake_mode": config.audio_fake_mode,
        "telemetry_enabled": config.telemetry_enabled,
        "settings_path": config.settings_path,
        "memory_path": config.memory_path,
        "diagnostic_export_path": config.diagnostic_export_path,
        "telemetry_path": config.telemetry_path,
        "has_openai_api_key": bool(config.openai_api_key),
    }


def _print_release_readiness_report(report: ReleaseReadinessReport) -> None:
    print(f"Atlas release readiness: {report.summary_label}", flush=True)
    counts = ", ".join(
        f"{status}={count}" for status, count in report.status_counts.items() if count
    )
    print(f"Checks: {counts}", flush=True)
    for check in report.checks:
        print(
            f"[{check.status.value.upper()}] {check.label}: {check.message}",
            flush=True,
        )
        if check.detail:
            print(f"  detail: {check.detail}", flush=True)
    if report.manual_steps:
        print("Manual QA steps:", flush=True)
        for index, step in enumerate(report.manual_steps, start=1):
            print(f"  {index}. {step}", flush=True)


def _has_settings_secret_leak(text: str) -> bool:
    secret_patterns = (
        r"OPENAI_API_KEY",
        r'"api_key"\s*:',
        r"sk-[A-Za-z0-9_-]{8,}",
        r"Bearer\s+[A-Za-z0-9._-]{8,}",
    )
    return any(re.search(pattern, text, flags=re.IGNORECASE) for pattern in secret_patterns)


def _is_inside(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
    except ValueError:
        return False
    return True
