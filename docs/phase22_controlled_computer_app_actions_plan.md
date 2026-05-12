# Phase 22 Controlled Computer And App Actions Plan

Status: Source slice implemented; confirmation gating removed by product decision
Owner: Atlas
Created: 2026-05-10
Updated: 2026-05-12

## Product Intent

Phase 22 moves Atlas from simple open/search tools toward controlled computer
operation:

- System controls such as volume up/down/mute and Bluetooth settings should be
  available through typed actions.
- Chrome, WhatsApp, Spotify and other common apps should support semantic
  actions where possible instead of raw coordinate automation.
- Direct click/type/hotkey remains active-window scoped, auditable and
  fake-first in tests; Atlas does not stop for user confirmation prompts.
- Unit tests stay fake-first: no real clicks, typing, Bluetooth mutation,
  browser mutation or audio/network startup.

## Safety Model

Capability tiers:

- Tier 1, direct safe/medium actions:
  - volume up/down/set/mute through Windows media keys,
  - open Bluetooth settings,
  - read Bluetooth status.
- Tier 2, direct semantic app actions:
  - Chrome tab/address/search/navigation hotkeys,
  - WhatsApp chat search/new chat hotkeys,
  - Spotify media controls,
  - active window close/tab close.
- Tier 3, direct raw active-window automation:
  - click/double-click/right-click,
  - type text,
  - press key/hotkey.
- Tier 4, future deeper integrations:
  - Chrome extension or DevTools profile for DOM/tab inspection and reliable
    element clicking,
  - Windows UI Automation adapters for WhatsApp/Spotify semantic elements,
  - app-specific state readers before destructive actions.

Rules:

- Prefer semantic app-specific commands over raw coordinates.
- HIGH risk actions run immediately through the typed allowlist; confirmation
  prompts are disabled by product policy.
- Bluetooth on/off uses allowlisted PowerShell command construction only; no
  arbitrary PowerShell is enabled.
- Raw desktop automation is active-window scoped and auditable.
- Destructive or privacy-sensitive actions remain future-gated.

## Implemented In This Slice

- `system.control`
  - `volume_up`
  - `volume_down`
  - `set_volume`
  - `toggle_mute`
  - `open_bluetooth_settings`
  - `bluetooth_status`
  - `bluetooth_on`
  - `bluetooth_off`
- `desktop.automation`
  - `click`
  - `double_click`
  - `right_click`
  - `type_text`
  - `press_key`
  - `hotkey`
  - `close_active_tab`
  - `close_active_window`
  - `media_play_pause`
  - `media_next`
  - `media_previous`
- `app.desktop_action`
  - Chrome: close tab, new tab, focus address bar, reload, back, forward,
    search/open text.
  - WhatsApp: search chat, new chat.
  - Spotify: play/pause, next track, previous track.
  - Active window: close tab/window.

## Known Limits

- Raw click by text or visual element is not reliable yet; it needs screen
  inspection/OCR or app accessibility state.
- Chrome DOM-level clicking and tab enumeration should be built through a
  Chrome extension or Atlas-owned DevTools profile, not blind coordinates.
- WhatsApp/Spotify deep controls should use app-specific semantic adapters or
  Windows UI Automation where available.
- Bluetooth on/off may require administrator permission or compatible hardware
  drivers; the tool reports failure instead of falling back to arbitrary shell.

## Acceptance

- Fake-first tests prove volume actions do not touch real audio in unit tests.
- Bluetooth on/off is HIGH risk and runs immediately through the fake-first
  adapter boundary in tests.
- Direct desktop click/type/hotkey is HIGH risk, active-window scoped and runs
  without confirmation prompts.
- Chrome/WhatsApp/Spotify semantic actions map to deterministic fake adapter
  operations.
- Default tool registry exposes the new Phase 22 tools.
- Release smoke/build still pass without real desktop automation.

## Next Steps

1. Add manual QA evidence for volume, Bluetooth status/settings, active tab
   close and common app hotkeys on the target Windows machine.
2. Start Phase 23 live screen context foundation:
   `docs/phase23_live_screen_agentic_app_control_plan.md`.
3. Add a Chrome-controlled profile or extension for tab list, close tab by
   title, click element by accessible text and page state readback.
4. Add Windows UI Automation app adapters for WhatsApp and Spotify with
   explicit app focus/status checks.
5. Add visual/screen readback before allowing broader coordinate-based click
   suggestions.
