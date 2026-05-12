# v1.0 Release Checklist And Handoff

Status: Automated gates passed through Phase 21E source scope; Phase 22
computer/app control source scope is in progress. Phase 23+ live screen and
agentic app control is planned as the next major capability track. Not ready
for release until real wake/UI/PTT/controlled action usage is manually
verified.

This checklist is the v1.0 release handoff. It consumes the Phase 19 runbook and
the Phase 20 result artifact:

- Runbook: `docs/phase19_release_candidate_qa.md`
- QA results: `docs/phase20_real_windows_qa_results.md`
- Phase 21 scope: `docs/phase21_wake_word_ui_control_plan.md`
- Phase 22 scope: `docs/phase22_controlled_computer_app_actions_plan.md`
- Phase 23+ scope: `docs/phase23_live_screen_agentic_app_control_plan.md`

## Release Gate

| Gate | Required evidence | Status | Notes |
| --- | --- | --- | --- |
| Source lint | `python -m ruff check .` | PASS | Fake-first |
| Source tests | `python -m pytest -q` | PASS | Fake-first; no real API/audio/desktop |
| Source smoke | `python -m atlas.app.main --release-smoke` | PASS | No real mutation |
| Source readiness | `python -m atlas.app.main --release-readiness` | PASS | Manual gates expected |
| Build | `python scripts/build.py` | PASS | PyInstaller build and frozen smoke passed |
| Frozen smoke | `dist\atlas-assistant\atlas-assistant.exe --release-smoke` | PASS | Passed inside build script |
| Frozen readiness | `dist\atlas-assistant\atlas-assistant.exe --release-readiness` | PASS | User-data paths under `%LOCALAPPDATA%\Atlas` |
| Tray/window QA | Phase 20 tray section | Pending | Real desktop dependency only |
| Audio QA | Phase 20 audio section | Pending | Real devices only |
| Wake-word QA | Phase 20 wake-word section | Pending | Local model/provider only |
| Realtime/PTT QA | Phase 20 Realtime section | Pending | Local ignored API key only |
| Startup QA | Phase 20 Startup section | Pending | Explicit shortcut mutation only |
| Diagnostics/telemetry QA | Phase 20 diagnostics section | Pending | Masked and bounded |
| Secret review | Phase 20 evidence and diagnostics review | Pending | No tracked secrets |
| Known issue triage | Table below | Pending | Owner/workaround required |
| Wake-word-first product runtime | Phase 21 21B acceptance | PASS (source) | No idle Realtime preconnect; real wake/audio manual QA still pending |
| Modern assistant UI | Phase 21 21C acceptance | PASS (source) | Daily-use main window; real desktop QA still pending |
| UI push-to-talk | Phase 21 21D acceptance | PASS (source) | Off/hold/toggle/manual preference and fake-first callbacks |
| Controlled browser/app actions | Phase 21 21E acceptance | PASS (source) | Typed, whitelisted, fake-first; real browser/app QA pending |
| Controlled computer/app actions | Phase 22 acceptance | PASS (source slice) | System controls and direct active-window/app actions; no confirmation prompts; real desktop QA pending |
| Live screen/agentic app control | Phase 23+ plan | PLANNED | Post-v1 capability track unless explicitly promoted; starts with safe `screen.observe` foundation |

## Known Issues And Handoff

| ID | Severity | Area | Status | Owner | Release decision | Workaround |
| --- | --- | --- | --- | --- | --- | --- |
| V1-KI-001 | Medium | Wake word | Open | Release owner | Accept only if documented | No bundled `Hey Atlas` model; use `windows_speech`, `vosk` or local openWakeWord model path outside repo. |
| V1-KI-002 | Medium | Realtime | Open | Release owner | Accept only if manual QA passes | Real Realtime requires explicit local `OPENAI_API_KEY`, `ATLAS_REALTIME_ENABLED=true` and `ATLAS_REALTIME_MOCK_MODE=false`. |
| V1-KI-003 | Medium | Desktop shell | Open | Release owner | Accept if fallback behavior passes | `desktop` extra is optional; missing `pystray`/`pywebview` falls back to headless unless fallback is disabled. |
| V1-KI-004 | Medium | Audio | Open | Release owner | Accept only with device QA evidence | Real microphone/speaker behavior depends on target hardware and remains manual. |
| V1-KI-005 | Low | Startup | Open | Release owner | Accept only with manual install/remove evidence | Startup shortcut mutation is not automated and must be verified per user. |
| V1-KI-006 | Medium | Tool capability | By design | Product owner | Accepted for v1.0 | WhatsApp send, arbitrary PowerShell execution and legacy screen placeholder remain disabled; Phase 23+ plans safe live screen context and agentic app control. Atlas no longer asks for confirmation before actions. |
| V1-KI-007 | Low | Telemetry | Open | Release owner | Accept if diagnostics review passes | Telemetry is local-only and diagnostics include summary, not raw JSONL. |
| P20-KI-001 | Medium | First-run voice UX | Mitigated | Atlas | Accept with setup guidance | Frozen exe without `%LOCALAPPDATA%\Atlas\.env` starts in safe defaults and will not answer; runtime now prints setup hints, and user must add a rotated local key plus real audio/wake/realtime flags or use `--live-realtime-now`. |
| P20-KI-002 | Medium | Wake word | Open | Atlas | Accept only with workaround documented | Windows speech recognizer may be missing on target Windows installs; configure Vosk/openWakeWord/Windows speech or use `--live-realtime-now` for wake-word-free live QA. |
| P20-KI-003 | High | Realtime audio playback | Mitigated | Atlas | Retest before release | Assistant audio could be cut by echo-triggered server VAD; real audio echo guard, playback drain wait, client-controlled interrupt and larger speaker queue are implemented, but target hardware should still be retested. |
| P21-KI-001 | High | Product scope | Mitigated | Atlas | Manual QA required before v1.0 | Wake-word-first runtime is implemented in 21B, modern UI in 21C, UI PTT product controls in 21D and first controlled browser/app action source scope in 21E; real target Windows QA remains. |
| P21-KI-002 | Medium | Wake-word runtime QA | Open | Release owner | Accept only if manual QA passes | 21B fake-first tests prove no idle preconnect and bounded session return, but target Windows real wake/audio/Realtime behavior still needs manual QA. |

## Release Decision Rubric

- Release can proceed only when all source and frozen automated gates pass.
- Release can proceed only when Phase 20 manual tray, audio, wake-word,
  Realtime/PTT, Startup and diagnostics/telemetry results are recorded.
- Release can proceed only when Phase 21 controlled browser/app action gates
  and 21B/21C/21D real wake/audio/desktop/PTT behavior are verified on the
  target Windows machine.
- `FAIL` or `BLOCKED` manual results require either a fix or an explicit owner,
  severity, workaround and release decision in the known issues table.
- Raw API keys, tokens, raw diagnostics bundles, raw telemetry JSONL and full
  user transcripts must never be committed.
- Known issues accepted for v1.0 must be visible in user-facing release notes or
  first-run guidance when they affect setup or expected behavior.

## Handoff Notes

- Default release remains safe: headless shell, fake audio and Realtime mock mode
  do not require API key, real devices or desktop dependencies.
- Real Windows QA is opt-in and manual because it can touch local devices,
  optional UI dependencies, OpenAI network and Startup shortcuts.
- Phase 23+ screen observation and agentic app control must stay visible,
  pausable, bounded, masked and fake-first in automated tests.
- Diagnostics evidence should be referenced by local path or summary only; do
  not commit generated diagnostic bundles.
- After Phase 20 manual QA and Phase 21E manual QA are completed, update the
  gate statuses above and remove or replace placeholder Phase 20/21 known
  issues.
