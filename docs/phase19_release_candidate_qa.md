# Phase 19 Release Candidate QA Runbook

Phase 19 is the release-candidate gate for Atlas on a real Windows machine. The
repo still stays fake-first: automated checks must pass without a real API key,
audio device, wake model, desktop dependency or Windows desktop automation.

## Scope

- Confirm the release candidate can be built and smoke-tested from source and
  frozen bundle.
- Verify real Windows tray/window behavior manually with optional desktop deps.
- Verify microphone, speaker, wake-word, push-to-talk and Realtime behavior
  manually on target hardware.
- Verify Startup shortcut install/remove behavior manually.
- Verify diagnostics and local telemetry are useful, bounded and masked.
- Keep API keys and secrets only in ignored local files or process env.

## Automated Gate

Run these first. They must not start real audio, desktop shell or network:

```powershell
python -m ruff check .
python -m pytest -q
python -m atlas.app.main --release-smoke
python -m atlas.app.main --release-readiness
```

Expected readiness result:

- Exit code `0` when there are no hard failures.
- `WARN` is allowed for missing local API key, mock wake word fallback or
  disabled telemetry.
- `MANUAL` is expected for tray, audio, wake-word, Realtime and Startup checks.
- Exit code `2` means a hard release-candidate fix is needed before manual QA.

## Build Gate

```powershell
python scripts/build.py
dist\atlas-assistant\atlas-assistant.exe --release-smoke
dist\atlas-assistant\atlas-assistant.exe --release-readiness
```

The frozen smoke/readiness run must write mutable files under
`%LOCALAPPDATA%\Atlas`, not the bundle directory.

## Secret Handling

- Do not write real keys to tracked files.
- For source QA, use process env or an ignored local `.env`.
- For frozen QA, prefer `%LOCALAPPDATA%\Atlas\.env` or set `ATLAS_ENV_FILE` to
  another ignored local file.
- `atlas_settings.json`, diagnostics bundles and telemetry summaries must not
  contain raw `OPENAI_API_KEY`, `sk-...`, bearer tokens or full user messages.

## Manual Tray And Window QA

Prepare optional desktop dependencies:

```powershell
python -m pip install -e ".[dev,desktop]"
$env:ATLAS_DESKTOP_SHELL_BACKEND = "pystray_pywebview"
python -m atlas.app.main --shell-backend pystray_pywebview
```

Checklist:

- Atlas tray icon appears and exits cleanly.
- Tray menu opens Assistant, Settings, Memory, Diagnostics and Shutdown actions.
- Assistant window shows lifecycle, model preset, voice mode, PTT state,
  Realtime readiness and last error consistently.
- Settings save accepts supported fields and rejects unsupported/secret fields.
- Memory view works; delete/disable actions create HIGH risk confirmation first.
- Shutdown quick action creates confirmation and does not shut down before
  approval.
- Diagnostics export shows a result window and notification without leaking
  secrets.
- Missing `desktop` dependency falls back to headless by default; with
  `--no-shell-fallback` it returns an explicit error.

## Manual Audio QA

Run the passive checklist first:

```powershell
python -m atlas.app.main --live-audio-check
```

Then probe real streams:

```powershell
$env:ATLAS_AUDIO_FAKE_MODE = "false"
python -m atlas.app.main --live-audio-check --live-audio-check-start-streams
```

Checklist:

- Selected/default input and output devices are correct.
- Microphone stream starts and stops once without hanging.
- Speaker stream starts and stops once without hanging.
- Sample format is expected: 24000 Hz, mono, 16-bit PCM unless deliberately
  changed.
- Buffer frames and speaker jitter values are visible and reasonable.
- Invalid or unavailable devices produce a clear user-facing error and useful
  technical detail in logs/diagnostics.

## Manual Wake-Word QA

Use one real provider path. Windows speech is the lightest local option:

```powershell
$env:ATLAS_AUDIO_FAKE_MODE = "false"
$env:ATLAS_WAKE_WORD_PROVIDER = "windows_speech"
python -m atlas.app.main --live-wake-word --live-wake-word-timeout-seconds 120
```

For openWakeWord or Vosk, keep model files outside the repo and point
`ATLAS_WAKE_WORD_MODEL_PATH` at the local model.

Checklist:

- `Hey Atlas` is detected within the timeout.
- False starts are acceptable but not frequent in a quiet room.
- Wake listener returns to listening after sleep.
- Missing package/model falls back to mock only when
  `ATLAS_WAKE_WORD_ALLOW_MOCK_FALLBACK=true`.

## Manual Realtime And Voice QA

Use a local ignored API key:

```powershell
$env:OPENAI_API_KEY = "<local key>"
$env:ATLAS_REALTIME_ENABLED = "true"
$env:ATLAS_REALTIME_MOCK_MODE = "false"
$env:ATLAS_AUDIO_FAKE_MODE = "false"
$env:ATLAS_MODEL_PRESET = "gpt_mini"
python -m atlas.app.main --live-wake-word --live-realtime-max-duration-seconds 180
```

Checklist:

- Realtime connects only when key and real mode are explicitly configured.
- First user speech creates a response and speaker playback works.
- Barge-in cuts playback promptly and the next response remains coherent.
- `uyku moduna gec`, `uyan` and `kendini kapat` behave deterministically.
- Push-to-talk hold/toggle works from the assistant window and does not race
  wake-word mode.
- Reconnect or network failure returns the UI to a clear recoverable state.
- HIGH risk tool calls ask for confirmation; WhatsApp send, PowerShell execution
  and screen control remain disabled.

## Manual Startup QA

From source or frozen build, inspect and install the per-user Startup shortcut
through the packaging helper or the UI path that calls it:

```powershell
python -c "from atlas.packaging.startup import install_startup_shortcut; print(install_startup_shortcut())"
```

Checklist:

- Shortcut path is under `shell:startup` and named `Atlas Assistant.lnk`.
- Frozen target is `atlas-assistant.exe`; dev target is Python with
  `-m atlas.app.main`.
- Working directory is the exe folder for frozen and repo cwd for dev.
- Sign out/in or reboot starts Atlas.
- Removing the shortcut removes only `Atlas Assistant.lnk`.

## Diagnostics And Telemetry QA

After a manual run:

- Export diagnostics from tray or settings.
- Confirm source summary lists included, missing and truncated sources clearly.
- Confirm raw telemetry JSONL is not copied into the diagnostics bundle.
- Confirm telemetry summary includes event counts, reconnect/crash/confirmation
  counts and P95 latency metrics.
- Confirm secrets and full user messages are masked or previewed.

## Release Decision

Release candidate can move forward only when:

- Automated gate passes.
- Frozen smoke/readiness passes.
- Manual tray/audio/wake-word/Realtime/startup checks have recorded results.
- Diagnostics bundle from the manual run is masked and useful.
- Known failures are documented with owner, severity and workaround.

Record Phase 20 results in `docs/phase20_real_windows_qa_results.md`, then carry
unresolved known issues into `docs/v1_release_checklist.md`.
