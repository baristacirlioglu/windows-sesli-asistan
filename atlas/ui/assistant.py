from __future__ import annotations

import html
import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from atlas.app.control_plane import MODEL_PRESET_OPTIONS, VOICE_INPUT_MODE_OPTIONS
from atlas.ui.status import StatusModel, TrayQuickAction

LATENCY_FIELDS: tuple[str, ...] = (
    "session_connect_ms",
    "first_audio_frame_ms",
    "first_assistant_audio_ms",
    "interruption_cutoff_ms",
    "reconnect_ms",
)


@dataclass(frozen=True)
class AssistantActivityItem:
    role: str
    text: str
    tone: str = "neutral"


@dataclass(frozen=True)
class AssistantLatencyMetric:
    metric_id: str
    label: str
    value: str


@dataclass(frozen=True)
class AssistantShortcut:
    action_id: str
    label: str
    enabled: bool


@dataclass(frozen=True)
class AssistantVoiceModeOption:
    mode_id: str
    label: str


@dataclass(frozen=True)
class AssistantWindowViewModel:
    status: StatusModel
    current_state: str
    state_label: str
    state_tone: str
    ptt_button_state: str
    ptt_enabled: bool
    ptt_active: bool
    ptt_label: str
    ptt_interaction_mode: str
    ptt_cancel_enabled: bool
    mode_label: str
    selected_voice_mode: str
    selected_model_preset: str | None
    selected_model_label: str
    screen_context_label: str
    screen_context_state: str
    screen_context_runtime_state: str
    screen_context_enabled: bool
    screen_context_pause_enabled: bool
    screen_context_resume_enabled: bool
    screen_capture_provider: str
    screen_observe_interval_label: str
    voice_mode_options: tuple[AssistantVoiceModeOption, ...] = tuple(
        AssistantVoiceModeOption(mode_id, label) for mode_id, label in VOICE_INPUT_MODE_OPTIONS
    )
    model_options: tuple[tuple[str, str], ...] = MODEL_PRESET_OPTIONS
    connection_label: str = "Not connected"
    preconnect_label: str = "Not ready"
    audio_label: str = "Audio not checked"
    audio_detail: str = ""
    wake_word_label: str = "Mock wake word active"
    wake_word_hint: str = ""
    confirmation_label: str | None = None
    latency_metrics: tuple[AssistantLatencyMetric, ...] = field(default_factory=tuple)
    activity_feed: tuple[AssistantActivityItem, ...] = field(default_factory=tuple)
    last_action_result: str | None = None
    last_error: str | None = None
    retry_enabled: bool = True
    shortcuts: tuple[AssistantShortcut, ...] = field(default_factory=tuple)


def build_assistant_window_view(
    status: StatusModel,
    *,
    activity_items: Iterable[AssistantActivityItem] = (),
) -> AssistantWindowViewModel:
    activity_feed = tuple(activity_items)
    ptt_enabled = status.voice_input_mode in {"push_to_talk_hold", "push_to_talk_toggle"}
    ptt_button_state = _ptt_button_state(status, ptt_enabled=ptt_enabled)
    return AssistantWindowViewModel(
        status=status,
        current_state=_current_state(status),
        state_label=_state_label(status),
        state_tone=_state_tone(status),
        ptt_button_state=ptt_button_state,
        ptt_enabled=ptt_enabled,
        ptt_active=status.push_to_talk_active,
        ptt_label=_ptt_label(status, ptt_button_state=ptt_button_state),
        ptt_interaction_mode=_ptt_interaction_mode(status),
        ptt_cancel_enabled=_ptt_cancel_enabled(status),
        mode_label=status.voice_input_mode_label,
        selected_voice_mode=status.voice_input_mode,
        selected_model_preset=status.selected_model_preset,
        selected_model_label=status.selected_model_label,
        screen_context_label=status.screen_context_label,
        screen_context_state=status.screen_context_state,
        screen_context_runtime_state=status.screen_context_runtime_state,
        screen_context_enabled=status.screen_context_enabled,
        screen_context_pause_enabled=(
            status.screen_context_enabled and not status.screen_context_paused
        ),
        screen_context_resume_enabled=(
            status.screen_context_enabled and status.screen_context_paused
        ),
        screen_capture_provider=status.screen_capture_provider,
        screen_observe_interval_label=f"{status.screen_observe_interval_ms} ms",
        connection_label=_connection_label(status),
        preconnect_label=_preconnect_label(status),
        audio_label=_audio_label(status.audio_summary),
        audio_detail=_audio_detail(status.audio_summary),
        wake_word_label=status.wake_word_setup_label,
        wake_word_hint=status.wake_word_setup_hint,
        confirmation_label=_confirmation_label(status),
        latency_metrics=_latency_metrics(status.realtime_latency),
        activity_feed=activity_feed,
        last_action_result=_last_action_result(activity_feed),
        last_error=status.user_error or status.last_error,
        retry_enabled=status.state.value != "shutting_down",
        shortcuts=_assistant_shortcuts(status),
    )


def activity_items_from_records(
    records: Iterable[object],
    *,
    limit: int = 12,
) -> tuple[AssistantActivityItem, ...]:
    items: list[AssistantActivityItem] = []
    for record in records:
        kind = _record_kind(record)
        payload = _record_payload(record)
        item = _activity_item_for_record(kind, payload)
        if item is not None:
            items.append(item)
    return tuple(items[-max(1, limit) :])


def render_assistant_window_html(view: AssistantWindowViewModel) -> str:
    model_buttons = "\n".join(
        _render_model_button(view, preset_id, label) for preset_id, label in view.model_options
    )
    voice_mode_buttons = "\n".join(
        _render_voice_mode_button(view, option) for option in view.voice_mode_options
    )
    latency_items = "\n".join(_render_latency_metric(metric) for metric in view.latency_metrics)
    activity_items = _render_activity_feed(view.activity_feed)
    last_action = _render_last_action_result(view)
    shortcuts = "\n".join(_render_shortcut(shortcut) for shortcut in view.shortcuts)
    last_error = _render_last_error(view)
    confirmation = _render_confirmation_status(view)
    ptt_disabled = " disabled" if not view.ptt_enabled else ""
    ptt_active = " active" if view.ptt_active else ""
    ptt_state_attr = _escape(view.ptt_button_state)
    ptt_enabled_json = json.dumps(view.ptt_enabled)
    ptt_mode_json = json.dumps(view.ptt_interaction_mode)
    ptt_cancel_disabled = " disabled" if not view.ptt_cancel_enabled else ""
    screen_pause_disabled = " disabled" if not view.screen_context_pause_enabled else ""
    screen_resume_disabled = " disabled" if not view.screen_context_resume_enabled else ""
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Atlas</title>
  <style>
    :root {{
      color-scheme: light;
      --ink: #172033;
      --muted: #5a6578;
      --line: #d8dee8;
      --surface: #f7f9fc;
      --panel: #ffffff;
      --accent: #0f8b7b;
      --accent-dark: #0b665b;
      --danger: #b42318;
      --warn: #9a5b12;
      --focus: #315efb;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: Segoe UI, Arial, sans-serif;
      color: var(--ink);
      background: var(--surface);
    }}
    header {{
      display: grid;
      grid-template-columns: minmax(0, 1fr) auto;
      gap: 12px;
      align-items: center;
      padding: 18px 22px 14px;
      border-bottom: 1px solid var(--line);
      background: var(--panel);
    }}
    h1, h2, p {{ margin: 0; }}
    h1 {{ font-size: 28px; line-height: 1.1; font-weight: 650; }}
    h2 {{ font-size: 15px; margin-bottom: 10px; }}
    main {{
      display: grid;
      grid-template-columns: minmax(280px, 380px) minmax(340px, 1fr);
      gap: 18px;
      padding: 18px 22px 22px;
    }}
    section {{
      background: var(--panel);
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 14px;
    }}
    button {{
      border: 1px solid #aeb8c8;
      border-radius: 6px;
      background: #ffffff;
      color: var(--ink);
      min-height: 36px;
      padding: 8px 12px;
      font: inherit;
      cursor: pointer;
    }}
    button:disabled {{
      color: #8792a2;
      background: #eef2f6;
      cursor: default;
    }}
    button:focus-visible {{
      outline: 2px solid var(--focus);
      outline-offset: 2px;
    }}
    .state {{
      display: inline-flex;
      align-items: center;
      gap: 8px;
      color: var(--muted);
      margin-top: 6px;
      min-width: 0;
    }}
    .dot {{
      width: 10px;
      height: 10px;
      border-radius: 999px;
      background: #8a95a6;
      flex: 0 0 auto;
    }}
    .dot.ready {{ background: var(--accent); }}
    .dot.active {{ background: #315efb; }}
    .dot.error {{ background: var(--danger); }}
    .dot.sleeping {{ background: var(--warn); }}
    .header-status {{
      text-align: right;
      color: var(--muted);
      font-size: 13px;
      min-width: 180px;
    }}
    .primary-pane {{
      display: grid;
      gap: 14px;
      align-content: start;
    }}
    .ptt {{
      width: min(100%, 280px);
      aspect-ratio: 1;
      border-radius: 999px;
      justify-self: center;
      border: 6px solid #d9efe9;
      background:
        radial-gradient(
          circle at 50% 34%,
          #21b89a 0,
          var(--accent) 58%,
          var(--accent-dark) 100%
        );
      color: white;
      font-size: 24px;
      font-weight: 700;
      line-height: 1.15;
      box-shadow: 0 14px 34px rgba(15, 139, 123, 0.22);
      padding: 22px;
    }}
    .ptt.active {{
      transform: translateY(1px);
      box-shadow: 0 8px 22px rgba(15, 139, 123, 0.25);
    }}
    .ptt:disabled {{
      border-color: #d8dee8;
      background: #e8edf3;
      color: #657083;
      box-shadow: none;
    }}
    .mode {{
      text-align: center;
      color: var(--muted);
      overflow-wrap: anywhere;
    }}
    .ptt-actions {{
      display: flex;
      justify-content: center;
      gap: 8px;
      margin-top: 10px;
    }}
    .small-detail {{
      color: var(--muted);
      font-size: 13px;
      line-height: 1.4;
      margin-top: 6px;
      overflow-wrap: anywhere;
    }}
    .segmented {{
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 6px;
    }}
    .segmented button.active {{
      background: #172033;
      color: #ffffff;
      border-color: #172033;
    }}
    .connection {{
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 8px;
      color: var(--muted);
    }}
    .connection strong {{
      display: block;
      color: var(--ink);
      font-size: 14px;
      margin-bottom: 2px;
    }}
    .context-line {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 8px;
      color: var(--muted);
    }}
    .context-line strong {{
      color: var(--ink);
    }}
    .latency {{
      display: grid;
      grid-template-columns: repeat(5, minmax(84px, 1fr));
      gap: 8px;
    }}
    .metric {{
      border: 1px solid var(--line);
      border-radius: 6px;
      padding: 8px;
      min-width: 0;
      background: #fbfcfe;
    }}
    .metric strong {{
      display: block;
      font-size: 16px;
      line-height: 1.2;
    }}
    .metric span {{
      display: block;
      color: var(--muted);
      font-size: 12px;
      overflow-wrap: anywhere;
      margin-top: 3px;
    }}
    .feed {{
      display: grid;
      gap: 8px;
      min-height: 240px;
      align-content: start;
    }}
    .feed-item {{
      border-left: 3px solid #9ba7b8;
      padding: 8px 10px;
      background: #fbfcfe;
      overflow-wrap: anywhere;
    }}
    .feed-item.user {{ border-left-color: #315efb; }}
    .feed-item.assistant {{ border-left-color: var(--accent); }}
    .feed-item.error {{ border-left-color: var(--danger); }}
    .feed-role {{
      color: var(--muted);
      font-size: 12px;
      margin-bottom: 3px;
    }}
    .error-surface {{
      border-color: #f2c3bd;
      background: #fff7f5;
    }}
    .error-surface p {{
      color: var(--danger);
      overflow-wrap: anywhere;
      margin-bottom: 10px;
    }}
    .shortcuts {{
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
    }}
    @media (max-width: 780px) {{
      header {{ grid-template-columns: 1fr; }}
      .header-status {{ text-align: left; }}
      main {{ grid-template-columns: 1fr; padding: 14px; }}
      .latency {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
      .ptt {{ width: min(100%, 240px); }}
    }}
  </style>
</head>
<body>
  <header>
    <div>
      <h1>Atlas</h1>
      <p class="state">
        <span class="dot {_escape(view.state_tone)}"></span>{_escape(view.state_label)}
      </p>
    </div>
    <div class="header-status">
      <div>{_escape(view.connection_label)}</div>
      <div>{_escape(view.preconnect_label)}</div>
    </div>
  </header>
  <main>
    <div class="primary-pane">
      <section aria-label="Push to talk">
        <button
          id="ptt"
          class="ptt{ptt_active}"
          type="button"
          data-ptt-state="{ptt_state_attr}"{ptt_disabled}>
          {_escape(view.ptt_label)}
        </button>
        <div class="ptt-actions">
          <button id="ptt-cancel" type="button"{ptt_cancel_disabled}>Cancel</button>
        </div>
        <p class="mode">{_escape(view.mode_label)}</p>
      </section>
      <section aria-label="Voice mode">
        <h2>Voice Mode</h2>
        <div class="segmented voice-modes">{voice_mode_buttons}</div>
      </section>
      <section aria-label="Model">
        <h2>Model</h2>
        <div class="segmented">{model_buttons}</div>
      </section>
      <section aria-label="Connection">
        <h2>Realtime</h2>
        <div class="connection">
          <p><strong>Connection</strong>{_escape(view.connection_label)}</p>
          <p><strong>Preconnect</strong>{_escape(view.preconnect_label)}</p>
        </div>
      </section>
      <section aria-label="Screen context">
        <h2>Screen Context</h2>
        <p class="context-line">
          <strong>{_escape(view.screen_context_label)}</strong>
          <span>{_escape(view.screen_context_runtime_state)}</span>
        </p>
        <p class="small-detail">
          Provider: {_escape(view.screen_capture_provider)};
          interval: {_escape(view.screen_observe_interval_label)}
        </p>
        <div class="ptt-actions">
          <button id="screen-pause" type="button"{screen_pause_disabled}>Pause</button>
          <button id="screen-resume" type="button"{screen_resume_disabled}>Resume</button>
        </div>
      </section>
      <section aria-label="Audio">
        <h2>Audio</h2>
        <p class="mode">{_escape(view.audio_label)}</p>
        <p class="small-detail">{_escape(view.audio_detail)}</p>
      </section>
      <section aria-label="Wake word">
        <h2>Wake</h2>
        <p class="mode">{_escape(view.wake_word_label)}</p>
        <p class="small-detail">{_escape(view.wake_word_hint)}</p>
      </section>
      {confirmation}
      {last_error}
      <section aria-label="Shortcuts">
        <h2>Shortcuts</h2>
        <div class="shortcuts">{shortcuts}</div>
      </section>
    </div>
    <div class="primary-pane">
      <section aria-label="Latency snapshot">
        <h2>Latency Snapshot</h2>
        <div class="latency">{latency_items}</div>
      </section>
      {last_action}
      <section aria-label="Activity feed">
        <h2>Activity</h2>
        <div class="feed">{activity_items}</div>
      </section>
    </div>
  </main>
  <script>
    const pttEnabled = {ptt_enabled_json};
    const pttMode = {ptt_mode_json};
    const ptt = document.getElementById("ptt");
    const pttCancel = document.getElementById("ptt-cancel");
    let pointerIsDown = false;

    async function callAtlasApi(method, ...args) {{
      if (!window.pywebview || !window.pywebview.api || !window.pywebview.api[method]) {{
        return {{ success: false, error: "desktop api unavailable" }};
      }}
      return await window.pywebview.api[method](...args);
    }}

    async function pttDown(event) {{
      if (!pttEnabled || pointerIsDown) return;
      pointerIsDown = true;
      if (event && ptt.setPointerCapture && event.pointerId !== undefined) {{
        ptt.setPointerCapture(event.pointerId);
      }}
      ptt.classList.add("active");
      await callAtlasApi("ptt_down");
    }}

    async function pttUp(event) {{
      if (!pttEnabled || !pointerIsDown) return;
      pointerIsDown = false;
      if (event && ptt.releasePointerCapture && event.pointerId !== undefined) {{
        try {{ ptt.releasePointerCapture(event.pointerId); }} catch (_error) {{}}
      }}
      ptt.classList.remove("active");
      await callAtlasApi("ptt_up");
    }}

    async function pttToggle() {{
      if (!pttEnabled) return;
      await callAtlasApi("ptt_down");
    }}

    if (ptt) {{
      if (pttMode === "toggle") {{
        ptt.addEventListener("click", pttToggle);
      }} else if (pttMode === "hold") {{
        ptt.addEventListener("pointerdown", pttDown);
        ptt.addEventListener("pointerup", pttUp);
        ptt.addEventListener("pointercancel", pttUp);
        ptt.addEventListener("lostpointercapture", pttUp);
      }}
    }}

    if (pttCancel) {{
      pttCancel.addEventListener("click", async () => {{
        await callAtlasApi("ptt_cancel");
      }});
    }}

    const screenPause = document.getElementById("screen-pause");
    const screenResume = document.getElementById("screen-resume");
    if (screenPause) {{
      screenPause.addEventListener("click", async () => {{
        await callAtlasApi("pause_screen_context");
      }});
    }}
    if (screenResume) {{
      screenResume.addEventListener("click", async () => {{
        await callAtlasApi("resume_screen_context");
      }});
    }}

    document.querySelectorAll("[data-model-preset]").forEach((button) => {{
      button.addEventListener("click", async () => {{
        await callAtlasApi("select_model_preset", button.getAttribute("data-model-preset"));
      }});
    }});

    document.querySelectorAll("[data-voice-mode]").forEach((button) => {{
      button.addEventListener("click", async () => {{
        await callAtlasApi("select_voice_mode", button.getAttribute("data-voice-mode"));
      }});
    }});

    document.querySelectorAll("[data-shortcut]").forEach((button) => {{
      button.addEventListener("click", async () => {{
        await callAtlasApi("open_shortcut", button.getAttribute("data-shortcut"));
      }});
    }});

    document.querySelectorAll("[data-retry]").forEach((button) => {{
      button.addEventListener("click", async () => {{
        await callAtlasApi("retry_recovery");
      }});
    }});
  </script>
</body>
</html>
"""


def _current_state(status: StatusModel) -> str:
    if status.user_error or status.last_error:
        return "error"
    if status.push_to_talk_state == "error":
        return "error"
    if status.push_to_talk_state == "awaiting_response":
        return "speaking"
    return status.indicator.value


def _state_label(status: StatusModel) -> str:
    if status.user_error or status.last_error:
        return f"Needs attention: {status.user_error or status.last_error}"
    if status.push_to_talk_state == "error":
        return "Push to talk needs attention"
    if _current_state(status) == "speaking":
        return "Speaking"
    return status.message or status.indicator.value.replace("_", " ").title()


def _state_tone(status: StatusModel) -> str:
    if status.user_error or status.last_error:
        return "error"
    if status.push_to_talk_state == "error":
        return "error"
    if status.indicator.value in {"listening", "idle"}:
        return "ready"
    if status.indicator.value == "active" or _current_state(status) == "speaking":
        return "active"
    if status.indicator.value == "sleeping":
        return "sleeping"
    return "neutral"


def _ptt_button_state(status: StatusModel, *, ptt_enabled: bool) -> str:
    if not ptt_enabled:
        return "disabled"
    if status.push_to_talk_state == "listening":
        return "listening"
    if status.push_to_talk_state == "awaiting_response":
        return "responding"
    if status.push_to_talk_state == "error":
        return "error"
    return "idle"


def _ptt_label(status: StatusModel, *, ptt_button_state: str) -> str:
    if ptt_button_state == "disabled":
        if status.voice_input_mode == "manual":
            return "Manual"
        return "PTT Off"
    if status.push_to_talk_state == "listening":
        return "Listening"
    if status.push_to_talk_state == "awaiting_response":
        return "Responding"
    if status.push_to_talk_state == "error":
        return "PTT Error"
    if status.voice_input_mode == "push_to_talk_toggle":
        return "Tap to Talk"
    return "Hold to Talk"


def _ptt_interaction_mode(status: StatusModel) -> str:
    if status.voice_input_mode == "push_to_talk_hold":
        return "hold"
    if status.voice_input_mode == "push_to_talk_toggle":
        return "toggle"
    if status.voice_input_mode == "manual":
        return "manual"
    return "off"


def _ptt_cancel_enabled(status: StatusModel) -> bool:
    return status.push_to_talk_state in {"listening", "awaiting_response", "error"}


def _connection_label(status: StatusModel) -> str:
    if status.realtime_connected:
        return "Connected"
    if status.realtime_ready:
        return "Ready"
    return "Unavailable"


def _preconnect_label(status: StatusModel) -> str:
    if status.realtime_connected:
        return "Preconnected"
    if status.realtime_ready and status.voice_input_mode in {
        "wake_word",
        "push_to_talk_hold",
        "push_to_talk_toggle",
    }:
        return "Connects on wake/PTT"
    if status.realtime_ready:
        return "Ready to connect"
    return "Waiting for setup"


def _audio_label(audio_summary: Mapping[str, Any]) -> str:
    value = audio_summary.get("label")
    return str(value) if value else "Audio not checked"


def _audio_detail(audio_summary: Mapping[str, Any]) -> str:
    if not audio_summary:
        return ""
    parts = [
        str(audio_summary.get("format") or ""),
        f"Input: {audio_summary.get('input_device') or 'System default input'}",
        f"Output: {audio_summary.get('output_device') or 'System default output'}",
        f"Jitter: {audio_summary.get('output_jitter_buffer_ms', 'pending')} ms",
        f"Buffer: {audio_summary.get('buffer_frames', 'pending')} frames",
    ]
    return "; ".join(part for part in parts if part)


def _confirmation_label(status: StatusModel) -> str | None:
    if not status.pending_confirmation_count:
        return None
    if status.pending_confirmation_count == 1:
        return "Confirmation needed. Check the Atlas confirmation window."
    return (
        f"{status.pending_confirmation_count} confirmations needed. "
        "Check the Atlas confirmation window."
    )


def _latency_metrics(latency: Mapping[str, Any]) -> tuple[AssistantLatencyMetric, ...]:
    return tuple(
        AssistantLatencyMetric(
            metric_id=field_name,
            label=field_name,
            value=_format_latency_value(latency.get(field_name)),
        )
        for field_name in LATENCY_FIELDS
    )


def _format_latency_value(value: Any) -> str:
    if value is None or value == "":
        return "pending"
    if isinstance(value, int | float):
        return f"{int(value)} ms"
    return str(value)


def _assistant_shortcuts(status: StatusModel) -> tuple[AssistantShortcut, ...]:
    wanted = {
        TrayQuickAction.OPEN_SETTINGS.value: "Settings",
        TrayQuickAction.SHOW_MEMORY.value: "Memory",
        TrayQuickAction.EXPORT_DIAGNOSTICS.value: "Diagnostics",
    }
    by_id = {action.action_id: action for action in status.quick_actions}
    shortcuts: list[AssistantShortcut] = []
    for action_id, label in wanted.items():
        action = by_id.get(action_id)
        shortcuts.append(
            AssistantShortcut(
                action_id=action_id,
                label=action.label if action else label,
                enabled=bool(action.enabled) if action else False,
            )
        )
    return tuple(shortcuts)


def _render_model_button(
    view: AssistantWindowViewModel,
    preset_id: str,
    label: str,
) -> str:
    active = " active" if preset_id == view.selected_model_preset else ""
    return (
        f'<button type="button" class="{active.strip()}" '
        f'data-model-preset="{_escape(preset_id)}">{_escape(label)}</button>'
    )


def _render_voice_mode_button(
    view: AssistantWindowViewModel,
    option: AssistantVoiceModeOption,
) -> str:
    active = " active" if option.mode_id == view.selected_voice_mode else ""
    return (
        f'<button type="button" class="{active.strip()}" '
        f'data-voice-mode="{_escape(option.mode_id)}">{_escape(option.label)}</button>'
    )


def _render_latency_metric(metric: AssistantLatencyMetric) -> str:
    return (
        f'<div class="metric" data-metric="{_escape(metric.metric_id)}">'
        f"<strong>{_escape(metric.value)}</strong><span>{_escape(metric.label)}</span></div>"
    )


def _render_activity_feed(items: tuple[AssistantActivityItem, ...]) -> str:
    if not items:
        return '<p class="feed-item"><span class="feed-role">Atlas</span>No activity yet.</p>'
    return "\n".join(
        f'<article class="feed-item {_escape(item.tone)}">'
        f'<div class="feed-role">{_escape(item.role)}</div>{_escape(item.text)}</article>'
        for item in items
    )


def _render_last_action_result(view: AssistantWindowViewModel) -> str:
    message = view.last_action_result or "No tool or action result yet."
    return (
        '<section aria-label="Last action result">'
        "<h2>Last Action</h2>"
        f'<p class="small-detail">{_escape(message)}</p>'
        "</section>"
    )


def _render_last_error(view: AssistantWindowViewModel) -> str:
    message = view.last_error or "No errors."
    retry_disabled = " disabled" if not view.retry_enabled else ""
    retry_button = f'<button type="button" data-retry="true"{retry_disabled}>Retry</button>'
    return (
        '<section class="error-surface" aria-label="Recovery">'
        "<h2>Recovery</h2>"
        f"<p>{_escape(message)}</p>"
        f"{retry_button}"
        "</section>"
    )


def _render_confirmation_status(view: AssistantWindowViewModel) -> str:
    if not view.confirmation_label:
        return ""
    return (
        '<section class="error-surface" aria-label="Confirmation status">'
        "<h2>Confirmation</h2>"
        f"<p>{_escape(view.confirmation_label)}</p>"
        "</section>"
    )


def _render_shortcut(shortcut: AssistantShortcut) -> str:
    disabled = " disabled" if not shortcut.enabled else ""
    return (
        f'<button type="button" data-shortcut="{_escape(shortcut.action_id)}"{disabled}>'
        f"{_escape(shortcut.label)}</button>"
    )


def _record_kind(record: object) -> str:
    raw_kind = getattr(record, "kind", "")
    return str(getattr(raw_kind, "value", raw_kind))


def _record_payload(record: object) -> Mapping[str, Any]:
    payload = getattr(record, "payload", {})
    return payload if isinstance(payload, Mapping) else {}


def _activity_item_for_record(
    kind: str,
    payload: Mapping[str, Any],
) -> AssistantActivityItem | None:
    if kind == "user_text":
        return AssistantActivityItem("You", _payload_text(payload), "user")
    if kind == "assistant_text":
        return AssistantActivityItem("Atlas", _payload_text(payload), "assistant")
    if kind == "error":
        return AssistantActivityItem("Error", _payload_text(payload), "error")
    if kind == "session_started":
        source = str(payload.get("input_source") or "session")
        return AssistantActivityItem("Session", f"Started from {source}.", "action")
    if kind == "session_closed":
        return AssistantActivityItem("Session", "Closed.", "action")
    if kind == "session_timeout":
        return AssistantActivityItem("Session", "Timed out; listening resumed.", "action")
    if kind == "tool_result":
        return AssistantActivityItem("Tool", _tool_result_text(payload), "tool")
    if kind == "push_to_talk_started":
        return AssistantActivityItem("PTT", "Listening started.", "action")
    if kind == "push_to_talk_finished":
        return AssistantActivityItem("PTT", "Input sent.", "action")
    if kind == "push_to_talk_response_completed":
        return AssistantActivityItem("PTT", "Response completed.", "action")
    if kind == "push_to_talk_cancelled":
        return AssistantActivityItem("PTT", "Cancelled.", "action")
    if kind == "sleep_requested":
        return AssistantActivityItem("Session", "Sleeping.", "action")
    if kind == "wake_requested":
        return AssistantActivityItem("Session", "Wake listening requested.", "action")
    if kind == "assistant_interrupted":
        return AssistantActivityItem("Atlas", "Response interrupted.", "assistant")
    return None


def _payload_text(payload: Mapping[str, Any]) -> str:
    for key in ("text", "message", "event_type"):
        value = payload.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return "Activity recorded."


def _tool_result_text(payload: Mapping[str, Any]) -> str:
    output = payload.get("output")
    if isinstance(output, Mapping):
        for key in ("message", "error"):
            value = output.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
        data = output.get("data")
        if isinstance(data, Mapping):
            for key in ("message", "action", "status"):
                value = data.get(key)
                if isinstance(value, str) and value.strip():
                    return value.strip()
    return _payload_text(payload)


def _last_action_result(items: tuple[AssistantActivityItem, ...]) -> str | None:
    for item in reversed(items):
        if item.tone in {"tool", "action", "error"}:
            return f"{item.role}: {item.text}"
    return None


def _escape(value: str) -> str:
    return html.escape(value, quote=True)
