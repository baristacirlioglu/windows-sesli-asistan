# Phase 20 Real Windows QA Results

Status: Automated gates passed; manual real Windows QA pending

This artifact records the real Windows QA pass that follows
`docs/phase19_release_candidate_qa.md`. It is tracked documentation, so keep it
safe to share: do not paste API keys, bearer tokens, raw diagnostics bundles,
raw telemetry JSONL, full user transcripts, phone numbers or private file paths.
Use `[REDACTED]` when evidence might contain a secret or personal value.

## Scope

- Record source and frozen release smoke/readiness outcomes.
- Record manual tray/window, audio, wake-word, Realtime voice, push-to-talk,
  Startup, diagnostics and telemetry checks.
- Carry unresolved issues into `docs/v1_release_checklist.md`.
- Keep real API key, real audio device, desktop dependency and Startup mutation
  work as explicit manual QA only.

## Test Environment

| Field | Value |
| --- | --- |
| QA date | 2026-05-07 |
| QA owner | Codex automated fake-first pass; manual owner pending |
| Branch | `chore/phase-20-real-windows-release-qa` |
| Commit | See Git history for this Phase 20 commit |
| Windows version | Windows 11, PyInstaller reported `Windows-11-10.0.26200-SP0` |
| Python version | Python 3.13.5 |
| Source or frozen | Source and frozen automated gates run; manual real gates pending |
| Bundle path | `dist\atlas-assistant` |
| API key storage | Local ignored config detected by readiness; raw key not recorded |
| Audio devices | System default input/output |
| Wake provider/model | Vosk configured locally; model path outside tracked docs |
| Desktop shell backend | `headless` for automated checks; real tray/window pending |

## Automated Gate Record

These commands must stay fake-first. They must not open a real Realtime network
connection, start microphone/speaker streams, launch the desktop shell or mutate
Startup shortcuts.

| Command | Result | Exit code | Notes |
| --- | --- | --- | --- |
| `python -m ruff check .` | PASS | 0 | Lint only |
| `python -m pytest -q` | PASS | 0 | 234 fake-first tests passed |
| `python -m atlas.app.main --release-smoke` | PASS | 0 | Source smoke |
| `python -m atlas.app.main --release-readiness` | PASS | 0 | Source readiness; local config selected real surfaces but readiness stayed inspect-only |
| `python scripts/build.py` | PASS | 0 | Ruff format check, ruff lint, pytest, PyInstaller build and frozen smoke passed |
| `dist\atlas-assistant\atlas-assistant.exe --release-smoke` | PASS | 0 | Passed inside `python scripts/build.py` |
| `dist\atlas-assistant\atlas-assistant.exe --release-readiness` | PASS | 0 | Frozen readiness; mutable paths resolved under `%LOCALAPPDATA%\Atlas` |

Readiness output summary:

| Field | Value |
| --- | --- |
| Source summary label | Ready for manual release QA |
| Source counts | pass=5, warn=1, fail=0, manual=5 |
| Frozen summary label | Ready for manual release QA |
| Frozen counts | pass=7, warn=2, fail=0, manual=2 |
| Hard failures | None |
| Notes | No secret value was printed or recorded; source readiness inspected local real-mode config without opening network/audio |

## Manual Tray And Window Result

Required command path:

```powershell
python -m pip install -e ".[dev,desktop]"
$env:ATLAS_DESKTOP_SHELL_BACKEND = "pystray_pywebview"
python -m atlas.app.main --shell-backend pystray_pywebview
```

Result: Not run

Checklist:

- [ ] Tray icon appears and exits cleanly.
- [ ] Tray menu opens Assistant, Settings, Memory, Diagnostics and Shutdown.
- [ ] Assistant window status matches lifecycle, model preset, voice mode, PTT
      state, Realtime readiness and last error.
- [ ] Settings accepts supported fields and rejects unsupported/secret fields.
- [ ] Memory delete/disable creates HIGH risk confirmation before mutation.
- [ ] Shutdown quick action creates confirmation before shutdown.
- [ ] Diagnostics result window/notification appears without leaking secrets.
- [ ] Missing desktop dependency falls back to headless by default.
- [ ] `--no-shell-fallback` returns an explicit error when dependencies miss.

Evidence:

- Screenshot or short note: Pending
- Logs/diagnostics reference: Pending, do not commit raw bundle
- Known issue IDs: Pending

## Manual Audio Result

Required command path:

```powershell
python -m atlas.app.main --live-audio-check
$env:ATLAS_AUDIO_FAKE_MODE = "false"
python -m atlas.app.main --live-audio-check --live-audio-check-start-streams
```

Result: Programmatic stream probe passed; human device/audibility confirmation pending

Checklist:

- [ ] Selected/default input and output devices are correct.
- [x] Microphone stream starts and stops once without hanging.
- [x] Speaker stream starts and stops once without hanging.
- [x] Sample format is expected: 24000 Hz, mono, 16-bit PCM unless changed.
- [x] Buffer frames and speaker jitter values are visible and reasonable.
- [ ] Invalid or unavailable devices show clear user-facing error and technical
      diagnostic detail.

Evidence:

- Device summary: System default input and output; 24000 Hz, mono, 16-bit PCM
- Stream probe result: PASS; microphone started and speaker started
- Known issue IDs: Pending

## Manual Wake-Word Result

Required command path:

```powershell
$env:ATLAS_AUDIO_FAKE_MODE = "false"
$env:ATLAS_WAKE_WORD_PROVIDER = "windows_speech"
python -m atlas.app.main --live-wake-word --live-wake-word-timeout-seconds 120
```

Alternative providers may use `openwakeword` or `vosk` with model files outside
the repo and `ATLAS_WAKE_WORD_MODEL_PATH` pointing at the local model.

Result: Not run

Checklist:

- [ ] `Hey Atlas` is detected within timeout.
- [ ] False starts are not frequent in a quiet room.
- [ ] Wake listener returns to listening after sleep.
- [ ] Missing package/model falls back to mock only when
      `ATLAS_WAKE_WORD_ALLOW_MOCK_FALLBACK=true`.

Evidence:

- Provider and model summary: Pending
- Detection result: Pending
- Known issue IDs: Pending

## Manual Realtime And Voice Result

Required command path:

```powershell
$env:OPENAI_API_KEY = "<local ignored key>"
$env:ATLAS_REALTIME_ENABLED = "true"
$env:ATLAS_REALTIME_MOCK_MODE = "false"
$env:ATLAS_AUDIO_FAKE_MODE = "false"
$env:ATLAS_MODEL_PRESET = "gpt_mini"
python -m atlas.app.main --live-wake-word --live-realtime-max-duration-seconds 180
```

Result: Not run

Checklist:

- [ ] Realtime connects only when key and real mode are explicitly configured.
- [ ] First user speech creates a response and speaker playback works.
- [ ] Barge-in cuts playback promptly and the next response remains coherent.
- [ ] `uyku moduna gec`, `uyan` and `kendini kapat` behave deterministically.
- [ ] Push-to-talk hold/toggle works from the assistant window.
- [ ] Push-to-talk does not race wake-word mode.
- [ ] Reconnect or network failure returns UI to a clear recoverable state.
- [ ] HIGH risk tool calls ask for confirmation.
- [ ] WhatsApp send, PowerShell execution and screen control remain disabled.

Evidence:

- Model/preset summary: Pending
- Conversation result summary, no raw transcript: Pending
- Known issue IDs: Pending

## Manual Startup Result

Required command path:

```powershell
python -c "from atlas.packaging.startup import install_startup_shortcut; print(install_startup_shortcut())"
```

Result: Not run

Checklist:

- [ ] Shortcut path is under `shell:startup` and named `Atlas Assistant.lnk`.
- [ ] Frozen target is `atlas-assistant.exe`; dev target is Python with
      `-m atlas.app.main`.
- [ ] Working directory is exe folder for frozen and repo cwd for dev.
- [ ] Sign out/in or reboot starts Atlas.
- [ ] Removing the shortcut removes only `Atlas Assistant.lnk`.

Evidence:

- Shortcut target summary: Pending
- Sign-in launch result: Pending
- Known issue IDs: Pending

## Diagnostics And Telemetry Result

Result: Not run

Checklist:

- [ ] Diagnostics export succeeds after manual tray/audio/realtime QA.
- [ ] Source summary lists included, missing and truncated sources clearly.
- [ ] Raw telemetry JSONL is not copied into diagnostics bundle.
- [ ] Telemetry summary includes event counts, reconnect/crash/confirmation
      counts and P95 latency metrics.
- [ ] Secrets and full user messages are masked or previewed.

Evidence:

- Diagnostics package location: Pending, local only
- Masking review: Pending
- Known issue IDs: Pending

## Known Issues Found In Phase 20

Carry every unresolved row into `docs/v1_release_checklist.md`.

| ID | Severity | Area | Status | Owner | Workaround | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| P20-KI-001 | Medium | First-run voice UX | Mitigated | Atlas | Create `%LOCALAPPDATA%\Atlas\.env` with a rotated `OPENAI_API_KEY`, `ATLAS_REALTIME_ENABLED=true`, `ATLAS_REALTIME_MOCK_MODE=false`, `ATLAS_AUDIO_FAKE_MODE=false` and a real wake provider; or run `--live-realtime-now` for wake-word-free voice QA. | Frozen exe launched in safe defaults with no AppData `.env`, mock wake word and fake/mock Realtime, so it printed logs but did not answer. Runtime now prints explicit startup mode hints. |
| P20-KI-002 | Medium | Wake word | Open | Atlas | Install a Windows speech recognizer, configure Vosk/openWakeWord with a local model, or run `dist\atlas-assistant\atlas-assistant.exe --live-realtime-now --live-realtime-max-duration-seconds 180` to test live voice without wake word. | Windows speech provider failed with `No Windows speech recognizer is installed`, then fell back to mock. Realtime did connect, but mock wake word cannot hear the user, so no conversation started. |
| P20-KI-003 | High | Realtime audio playback | Mitigated | Atlas | Use the rebuilt exe; for best results use headphones or an echo-canceling mic. | Assistant playback could be interrupted when speaker audio leaked into the microphone and server VAD emitted `speech_started`. Real audio now pauses mic input during assistant playback, ignores echo `speech_started`, waits for estimated local playback drain after `response.done`, disables server auto-interrupt and uses a larger speaker queue. |

## Release Decision

| Gate | Decision | Notes |
| --- | --- | --- |
| Automated source gate | PASS | Ruff, pytest, source smoke and source readiness passed |
| Frozen build gate | PASS | `python scripts/build.py` and frozen readiness passed |
| Manual tray/window | Pending | |
| Manual audio | Pending | |
| Manual wake-word | Pending | |
| Manual Realtime/PTT | Pending | |
| Manual Startup | Pending | |
| Diagnostics/telemetry masking | Pending | |
| Known issues triage | Pending | |
| v1.0 release candidate decision | Pending | |
