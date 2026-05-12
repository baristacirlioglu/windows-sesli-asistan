# Phase 21 Wake Word UI and Controlled App Actions Plan

Status: 21A-21E source scope completed; Phase 22 computer/app control underway
Owner: Atlas
Created: 2026-05-07
Updated: 2026-05-10

## Product Intent

Phase 21 turns the current release-candidate assistant into the product shape
requested for Atlas:

- Atlas stays in local wake-word listening mode by default.
- Hearing `hey atlas` starts a bounded Realtime conversation.
- Atlas does not keep a full Realtime API session open while idle.
- A modern main assistant window shows state, transcript/activity, settings,
  push-to-talk controls and recovery actions.
- Push-to-talk is available in the UI and can be enabled, disabled or used as
  hold/toggle mode.
- Browser and desktop-app actions grow from simple launch/open commands into
  whitelisted, testable, app-specific actions.

## Non Goals

- Do not store API keys or secrets in tracked files.
- Do not add always-on OpenAI Realtime while Atlas is idle.
- Do not add arbitrary PowerShell execution.
- Do not add unrestricted screen click/type automation.
- Do not make real API, real audio, real desktop UI automation or startup
  mutation part of unit tests.

## Operating Model

### Wake-Word-First Runtime

Default product mode is `wake_word`:

1. Atlas starts local wake-word detection.
2. Realtime WebSocket remains disconnected while idle.
3. On `hey atlas`, wake-word listening pauses and a Realtime session starts.
4. Atlas processes the command or short conversation.
5. After silence, explicit sleep command, timeout or recoverable error, the
   Realtime/audio session closes and wake-word listening resumes.

`--live-realtime-now` remains a manual QA/debug bypass only.

Preconnect may stay available as an advanced option, but the normal product
setting must not behave like full realtime while idle. As of 21B,
`ATLAS_REALTIME_PRECONNECT=false` is the default and automatic runtime
preconnect is not used for `wake_word` or push-to-talk product modes.

### Push-To-Talk Runtime

Push-to-talk is a first-class alternate input mode:

- Off: only wake word starts conversation.
- Hold: UI button press starts capture; release commits/stops the turn.
- Toggle: first click starts capture; second click stops/commits.
- PTT mode must be visible in status and persisted as non-secret settings.

PTT must not create a second session while a wake-word session is already
active. Wake-word and PTT must share one lifecycle/state model. As of 21B,
PTT response completion or cancel closes the Realtime/audio session instead of
leaving a preconnected idle session behind.

## Modern UI Scope

Phase 21 UI should feel like the actual assistant, not a diagnostics-only tool.

Required surfaces:

- Compact tray status with current state: idle/listening/active/speaking/error.
- Main assistant window with:
  - connection and wake-word state,
  - model preset selector,
  - voice mode selector,
  - push-to-talk button,
  - recent transcript/activity feed,
  - last tool/action result,
  - error/retry controls,
  - diagnostics export action.
- Settings window still owns detailed settings, but the main window owns daily
  assistant use.

Design constraints:

- Keep the first screen usable, not a landing page.
- Use dense, calm desktop-app layout.
- No tracked secrets in UI state or diagnostics.
- Controls should map to existing `TrayApp`, `StatusModel`,
  `SettingsController`, `PushToTalkController` and legacy confirmation
  adapter contracts without creating product confirmation prompts.

## Browser and Desktop Action Scope

Atlas should move from "open this app/page" toward "do a specific thing" in a
controlled way.

### Capability Tiers

Tier 1, keep and polish:

- Launch whitelisted apps.
- Open validated `http`/`https` URLs.
- Open safe user folders.
- Search or open YouTube through safe URL generation.

Tier 2, add next:

- App-specific adapters with typed commands and fake-first tests.
- Browser controlled-session adapter for Atlas-launched browser sessions.
- File Explorer safe actions under user-home policy.
- VS Code safe project/file open actions.
- Spotify/VLC safe playback launch actions where supported by URL/protocol or
  app-specific adapter.

Tier 3, later and gated:

- Current-browser tab inspection/control through a browser extension or explicit
  remote-debug profile.
- Windows UI Automation for app-specific semantic actions.
- Passive screen read/OCR before any click/type control.
- Click/type/hotkey only through typed allowlists, active-window scope and audit;
  current product policy does not ask for confirmation prompts.

### Safety Rules

- Prefer app-specific semantic commands over raw coordinates.
- Browser control must use an Atlas-owned profile/session first.
- Current-user browser control requires explicit setup and visible status.
- Destructive actions require explicit typed allowlists, visible status and
  audit; Atlas does not pause for user confirmation prompts.
- Every new tool path gets fake adapter tests before real adapter use.

## Phase Breakdown

### 21A - Plan Reconciliation and Defaults

- Update docs/tracers to make Phase 21 the active next phase.
- Declare wake-word-first product behavior as the default goal.
- Keep Phase 20 manual QA artifacts as release evidence, not the active feature
  roadmap.

Acceptance:

- New chats can read `CurrentState.md`, `AtlasPerfectAssistantTracer.md`,
  `FullAtlasImplementationPlan.md` and `AtlasPlanTracer.md` and see the same
  Phase 21 direction.

### 21B - Wake-Word-First Runtime Hardening

Status: Completed on 2026-05-10.

- Ensure `wake_word` mode starts no Realtime network while idle.
- Add/adjust tests for wake -> active Realtime -> close -> wake listening.
- Make missing real wake provider visible in UI/status.
- Keep `--live-realtime-now` manual only.

Acceptance:

- Fake-first tests prove no Realtime connect before wake or PTT. Completed in
  `atlas/tests/test_phase21b_wake_word_runtime.py`.
- Wake-word session timeout returns Atlas to `listening`; sleep and recoverable
  transport error also close the session and return to wake listening.
- Active wake session ignores a second wake event and does not open another
  session.
- PTT response/cancel closes the Realtime session so PTT idle does not hold a
  full session open.
- Missing real wake provider/fallback status remains visible through
  `describe_wake_word_setup`, `StatusModel` and assistant wake setup label/hint.
- Manual QA still must prove `hey atlas` starts a bounded real conversation and
  returns to listening after the turn/session on the target Windows machine.

### 21C - Modern Main Assistant Window

Status: Completed on 2026-05-10.

- Build the daily-use assistant window around current status and callbacks.
- Add PTT button state, voice mode switch, model preset selector and activity
  feed.
- Add retry/recover controls for Realtime/audio errors.

Acceptance:

- Headless and optional desktop-shell tests cover UI state. Completed in
  `atlas/tests/test_phase14_assistant_window.py`.
- Main assistant view now exposes current state including error/speaking
  derivation, connection state, wake-word setup/fallback, model preset selector,
  voice mode selector, PTT button state, recent activity, last tool/action
  result, recovery action, diagnostics shortcut and settings/memory shortcuts.
- Model and voice mode selectors save through the existing non-secret settings
  controller; unsupported settings and `OPENAI_API_KEY` remain rejected.
- Optional pywebview callbacks are covered with fake modules only; real desktop
  automation remains opt-in/manual.
- UI retry/recovery does not preconnect Realtime in `wake_word` or PTT product
  modes. It only restarts local wake/PTT readiness there; preconnect remains
  limited to explicit manual/debug settings.
- Real desktop optional dependency remains opt-in.
- UI never stores API keys.

### 21D - Push-To-Talk Product UX

Status: Completed on 2026-05-10.

- Connect hold/toggle PTT to the main window controls.
- Persist PTT preference safely.
- Show active capture/speaking/error state clearly.

Acceptance:

- PTT can be enabled/disabled from UI. Completed through the main assistant
  voice mode selector: `Wake word`, `PTT hold`, `PTT toggle` and `Manual`.
- Hold mode uses pointer down to start capture and pointer up to commit the
  turn; pointer capture keeps release handling deterministic.
- Toggle mode uses click semantics: first click starts capture, second click
  commits the input and starts the response flow.
- Wake-word and manual modes show disabled/off PTT button state; manual remains
  a debug/manual boundary and does not change the wake-word-first product
  default.
- PTT cancel/reset is available through the fake-first assistant shell API and
  closes the bounded session without leaving idle Realtime connected.
- PTT listening/responding/error states sync into `StatusModel`, the main
  assistant headless/fake shell view and the activity feed/error surface.
- Voice mode preference is persisted through `SettingsController` without
  storing API keys or secrets, and runtime config is updated for the active
  orchestrator/PTT controller.
- Fake-first tests cover hold/toggle/off/manual UI state, cancel, response
  error surfacing, settings persistence and headless/fake pywebview callbacks.

### 21E - Controlled Browser and App Actions

Status: First safe slice completed on 2026-05-10.

- Define typed command schemas for app/browser actions.
- Expand safe adapters incrementally:
  - browser controlled URL/search/open actions,
  - app launch plus app-specific safe actions,
  - File Explorer safe user-home actions,
  - VS Code safe open project/file actions.
- Keep screen/keyboard/mouse automation gated for later unless explicitly
  whitelisted, active-window scoped and auditable.

Acceptance:

- User commands like "Chrome'u ac", "Chrome'da YouTube'da X ara" and
  "VS Code'da bu projeyi ac" map to explicit typed tool calls. Completed with
  `app.controlled_action` and `browser.controlled_action`.
- Fake adapters cover every command. Completed in
  `atlas/tests/test_phase21e_controlled_actions.py`.
- `browser.controlled_action` exposes `open_url`, `search_web` and
  `search_youtube`; generated URLs stay validated `http`/`https` and specific
  browser targets are limited to Chrome, Edge, Firefox and Brave.
- `app.controlled_action` exposes `open_app` and `open_vscode_project`; app
  launch is whitelist-only and VS Code project paths must be existing
  directories under the Atlas workspace or user home.
- Raw screen, keyboard and mouse automation remains out of 21E scope; Phase 22
  starts active-window scoped desktop automation without confirmation prompts.
- Real desktop/browser mutation remains manual QA.

## Test Strategy

- Unit tests stay fake-first.
- Add integration-style fake tests for wake/PTT/session lifecycle.
- Add UI state tests for main window controls.
- Add tool schema and safety-policy tests for new app/browser actions.
- Add manual QA checklist entries for real wake word, real audio, UI and
  controlled browser/app behavior.

## Release/Handoff Notes

- Phase 20 release QA docs remain valid evidence artifacts.
- Phase 21 changes the product roadmap, not the secret policy.
- v1.0 should not be called complete until wake-word-first real usage, modern
  UI, Phase 21D PTT UX and Phase 21E controlled app/browser actions are tested
  on the target Windows machine.
