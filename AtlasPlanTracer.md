# AtlasPlanTracer

Son guncelleme: 2026-05-20 (Phase 26B File Explorer/VS Code/web media fake-first slice)

Bu dosya plan takibidir. Yeni sohbette once bu dosya okunmali; sonra
`CurrentState.md` ve `FullAtlasImplementationPlan.md` ile durum dogrulanmalidir.

## Mevcut Asama

Tarihsel not: Bu dosya Phase 9 kaydini korur. Aktif phase takibi
`AtlasPerfectAssistantTracer.md` icindedir. 2026-05-07 Phase 18 local telemetry
tamamlandi; frozen release mutable dosyalari bundle root yerine user-data
kokune cozer ve local telemetry de bounded/masked user-data path kapsamindadir.
2026-05-07 Phase 19 release candidate QA tamamlandi; fake-first
`--release-readiness` komutu ve `docs/phase19_release_candidate_qa.md` manual
real Windows QA runbook'u aktif release kapisidir. 2026-05-07 Phase 20 ile
`docs/phase20_real_windows_qa_results.md` QA sonuc artifact'i ve
`docs/v1_release_checklist.md` v1.0 release checklist/known issues handoff'u
eklendi. 2026-05-07 Phase 21 plan hazirligi ile aktif sonraki is
wake-word-first runtime, modern ana UI, UI bas-konus ve controlled
browser/desktop app actions olarak guncellendi. 2026-05-10 Phase 21B ile
wake-word-first runtime hardening tamamlandi: normal wake/PTT urun modlari
idle Realtime preconnect acmaz, wake session idle timeout/sleep/recoverable
error sonrasi listening'e doner ve PTT response/cancel Realtime session'i
kapatir. 2026-05-10 Phase 21C ile modern ana asistan UI tamamlandi:
current state, connection/wake setup, model ve voice mode secimleri, PTT
button state, activity feed, son tool/action sonucu, error/retry, diagnostics
export ve settings/memory/diagnostics shortcut'lari daily-use yuzeye baglandi.
2026-05-10 Phase 21D ile push-to-talk product UX tamamlandi: wake word / PTT
hold / PTT toggle / manual secimi ana yuzeyde netlesti, hold pointer
capture ve toggle click davranisi ayrildi, PTT cancel/reset callback'i eklendi,
state degisimleri headless/fake shell assistant view ile senkronlandi ve voice
mode tercihi secret yazmadan persisted settings'e ve runtime config'e yansidi.
2026-05-10 Phase 21E ile controlled browser/app actions'in ilk guvenli dilimi
tamamlandi: `browser.controlled_action` typed URL/web search/YouTube search
akislarini default veya whitelisted browser hedefleriyle calistirir;
`app.controlled_action` whitelisted app launch ve VS Code workspace/home proje
acma davranisini fake-first launcher sinirinda sunar.
2026-05-10 Phase 22 controlled computer/app action dilimi baslatildi:
`system.control` ses ve Bluetooth allowlist akislarini, `desktop.automation`
onaysiz aktif pencere click/type/hotkey/close tab akislarini ve
`app.desktop_action` Chrome/WhatsApp/Spotify semantic hotkey/media aksiyonlarini
ekler.
2026-05-12 Phase 23+ live screen ve agentic app control plani eklendi:
Atlas'in calisirken kullanici izniyle canli ekran baglamini okuyabilmesi,
UIA/OCR/vision ile uygulama ekranini anlayabilmesi ve hazir tool olmayan
durumlarda observe-act-observe action loop ile Spotify gibi uygulamalarin
icinde islem yapabilmesi aktif sonraki urun yonu olarak tanimlandi.
2026-05-12 Phase 23 live screen context foundation ilk source slice eklendi:
`atlas/vision` fake-first screen context modelleri ve provider sozlesmeleri,
active-window metadata, config adaylari ve masked `screen.observe` tool'u
default registry'ye baglandi. Screen context kapaliyken provider cagrilmaz;
acikken fake provider screenshot metadata, active-window summary ve masked text
preview dondurur. Unit testlerde gercek ekran, mouse, klavye, API, audio veya
app mutation yoktur.
2026-05-12 Phase 23 live screen context foundation ikinci source slice eklendi:
screen context status modeli enabled/off/paused/running state'ini, capture
provider'i ve observe interval'i tasir; settings persistence
`ATLAS_SCREEN_CONTEXT_ENABLED`, `ATLAS_SCREEN_CAPTURE_PROVIDER`,
`ATLAS_SCREEN_OBSERVE_INTERVAL_MS` ve mevcut max frame/text/metadata
limitlerini okuyup yazar. Ana assistant UI, tray quick action modeli ve
headless shell indicator'u "Screen context: off/on/paused" gorunumunu tasir.
Pause/resume runtime-only kalir; paused modda `screen.observe` provider
cagirmadan durur, resume sonrasi config enabled ise fake provider observe
tekrar calisir.
2026-05-13 Phase 24 UIA/OCR element targeting ilk fake-first source slice
eklendi: `ScreenScene`, fake accessibility/UIA provider contract'i, fake
accessibility provider, accessibility element modeli, source availability ve
privacy metadata, deterministic element candidate finder ve `ui.inspect`
default registry'ye baglandi. `ui.inspect`, screen context disabled veya
paused modda fake screenshot/window/text/UIA provider cagirmadan durur;
enabled/running modda fake active window, fake OCR/text blocks, fake
accessibility summary ve optional `query`/`role`/`limit` candidate search
dondurur. Real Windows UIA/OCR/capture adapter, full screenshot bytes,
mouse/keyboard/action ve Phase 25 action loop eklenmedi.
2026-05-13 Phase 24 UIA/OCR confidence policy ikinci fake-first source slice
eklendi: finder exact, case-insensitive, partial/token ve deterministic
fuzzy-ish match yapar; role-only ve role+query scoring deterministiktir;
disabled element dusuk confidence'a penalize edilir; focused/enabled/bounds/
source candidate payload'da korunur. `ui.inspect` artik `target_found`,
`ambiguous`, `top_confidence`, `reason` ve safe candidates listesi dondurur;
no-match, low-confidence ve ambiguous durumlari ayri structured result olarak
gorunur. Spotify-like, WhatsApp-like, browser-like ve secret-like fake scene
fixture'lari eklendi. Mouse/keyboard/action/app mutation veya real UIA/OCR
adapter eklenmedi.
2026-05-15 Phase 25 agentic action loop ilk fake-first foundation slice
eklendi: `atlas/agent` altinda `TaskPlan`, `ActionStep`, fake executor ve
verifier contract'i olustu; `app.agentic_action` default registry'ye baglandi.
Tool, `goal`, `target_app`, `allowed_actions`, `max_steps`,
`max_duration_seconds`, `verification_target` ve fake `cancel_requested`
schema'sini tasir. Semantic tool -> app adapter -> UIA -> OCR/vision ->
coordinate fallback sirasi plan payload'inda modellenir; Spotify-like
search/play akisi observe -> search edit -> fake type text -> result/play/
verify trace'i dondurur. Gercek click/type/hotkey, app mutation, full
screenshot bytes veya diagnostics screenshot dump yoktur.
2026-05-20 Phase 26 common app packs ilk fake-first source slice eklendi:
`atlas/agent/app_packs.py` common pack sozlesmesi Spotify, Chrome/Edge browser
ve WhatsApp akislari icin `app_context`, pack metadata, semantic contract ve
vision fallback contract payload'larini tasir. `app.agentic_action` artik
Chrome/Edge search/page verify ve WhatsApp chat search/draft/read-visible-
summary fake akislarini da planlar; gercek navigation, mesaj gonderme,
keyboard/mouse mutation veya screenshot dump yoktur.
2026-05-20 Phase 26B common app packs genisletmesi eklendi: File Explorer
folder/search/open-visible-file, VS Code project/file/terminal focus ve
YouTube/web media search/video/page/media verify fake akislarini ayni common
pack sozlesmesine baglar. VS Code fake state workspace/home path policy
metadata'si tasir; File Explorer destructive operation, web media real browser
navigation ve tum real desktop/app mutation adimlari kapali kalir.

Phase 9 tamamlandi. Proje artik Phase 1-8'deki tum sinirlar ve Phase 9
PyInstaller paketleme, Startup folder shortcut yonetimi, release smoke testi
ve bundle-aware path resolution sinirina sahiptir. Ilk gercek build basarili
oldu ve frozen bundle uzerinde smoke testi gecti. Default davranis hala
mock/dev guvenli moddur.

## Son Yapilanlar

- Paket klasoru eski paket adindan `atlas` adina tasindi.
- Kod, test, README, pyproject ve `.env.example` icindeki eski ad Atlas'a
  cevrildi.
- Varsayilan wake word `hey atlas` yapildi.
- Config env prefix'i `ATLAS_` yapildi.
- `AtlasConfig`, `AtlasLifecycle`, `AtlasState` isimleri kodda kullaniliyor.
- Realtime system instructions Atlas kimligiyle guncellendi.
- CLI entrypoint `atlas-assistant` olarak degistirildi.
- Proje takip dosyalari olusturuldu:
  `CurrentState.md`, `FullAtlasImplementationPlan.md`, `AtlasPlanTracer.md`.
- Phase 1'de `RealtimeTransport`, `WebSocketRealtimeTransport`,
  `FakeRealtimeTransport` ve `RealtimeClient` eklendi.
- `session.update` instructions ve tool schema gonderimi yapiliyor.
- Realtime event normalizer ve tool-call -> `ToolBridge` -> tool result event
  akisi eklendi.
- `websocket-client` dependency'si secildi.
- `--connect-realtime` flag'i eklendi.
- Phase 2'de `AudioFrame`, `MicrophoneInput`, `SpeakerOutput`,
  `FakeMicrophoneInput`, `FakeSpeakerOutput`, `SoundDeviceMicrophoneInput`,
  `SoundDeviceSpeakerOutput` ve `AudioPipeline` eklendi.
- Audio frame -> Realtime `input_audio_buffer.append` event builder eklendi;
  raw PCM bytes Base64 encoded `audio` alanina yaziliyor.
- Playback handler guncel `response.output_audio.delta` event'ini decode edip
  fake/real speaker adapter sinirina `AudioFrame` olarak yazabiliyor.
- Legacy `response.audio.delta` toleransli destekleniyor; unknown audio eventler
  crash ettirmeden ignore ediliyor.
- Config'e sample rate, channel count, sample width, frame duration, buffer
  frames, input/output device ve fake mode ayarlari eklendi.
- Gercek Windows audio dependency karari `sounddevice` oldu ve
  `pyproject.toml` icine eklendi.
- README Phase 2 audio mimarisi ve sonraki Phase 3 bilgisiyle guncellendi.
- Phase 3'te offline wake word provider karari `openWakeWord` oldu.
- `openwakeword>=0.6.0`, `wake-word` optional dependency grubuna eklendi;
  default kurulumda zorunlu degil.
- `OptionalOpenWakeWordProvider`, lazy import yapan, custom model path ile
  openWakeWord `Model.predict(...)` sinirina 16 kHz mono 16-bit PCM frame
  veren adaptere donusturuldu.
- `FallbackWakeWordProvider`, paket/model/cihaz baslatma hatasinda mock
  provider'a duser.
- Config'e `ATLAS_WAKE_WORD_MODEL_PATH`,
  `ATLAS_WAKE_WORD_INFERENCE_FRAMEWORK` ve
  `ATLAS_WAKE_WORD_ALLOW_MOCK_FALLBACK` eklendi.
- Fake microphone ve fake model factory ile deterministic wake word testleri
  eklendi; gercek mikrofon, gercek model veya gercek audio cihazi gerekmez.
- Phase 4'te `AtlasConversationOrchestrator` eklendi.
- Wake word -> Realtime session -> audio pipeline bootstrap akisi tek
  orchestration katmanina baglandi.
- Aktif konusma baslarken wake word listener durur; sleep komutu session'i
  kapatip cooldown'u sifirlar ve wake word dinlemeyi yeniden baslatir.
- `kendini kapat` komutu session, audio pipeline ve wake listener kaynaklarini
  temiz kapatip lifecycle'i `shutting_down` state'ine alir.
- Realtime eventleri, assistant audio playback ve tool call -> tool result
  eventleri orchestrator uzerinden koordine edilir.
- Orchestrator history user text/audio, assistant text/audio, Realtime event,
  tool result, sleep, shutdown ve error kayitlarini bellek icinde tutar.
- Deterministic fake orchestration testleri eklendi; gercek API, mikrofon,
  speaker, wake word modeli veya desktop automation gerekmez.
- Phase 5'te `app.launch` whitelist'i Chrome, Edge, Firefox, Brave, VS Code,
  Spotify, Steam, Discord ve VLC alias'lariyla genisletildi.
- App launcher icin PATH ve Windows App Paths registry discovery siniri eklendi;
  whitelist disi app talepleri calistirilmadan reddedilir.
- `browser.open_url`, default browser opener sinirinda validated `http`/`https`
  URL acacak sekilde guclendirildi; credentials, `file:` URL, host'suz URL ve
  unsafe karakterler reddedilir.
- `youtube.search`, `search` ve `play_video` action'larini ayirdi; valid video id
  veya YouTube/youtu.be URL'sinden canonical watch URL uretilir, scraping veya
  player control yapilmaz.
- `filesystem.open_folder`, user-home-only safe path policy kazandi; relative
  path'ler home altina cozulur, `home`/`desktop`/`documents`/`downloads`
  alias'lari desteklenir, dosya ve home disi path reddedilir.
- `whatsapp.message`, `draft_message` icin manuel draft result'i uretir;
  `send_message` HIGH risk olarak onay istemeden disabled kalir.
- `powershell.disabled`, gercek execution eklemeden HIGH risk disabled adapter
  siniri olarak saglamlastirildi; enabled command id listesi bostur.
- `screen.placeholder`, passive action'lari MEDIUM, control action'lari HIGH risk
  olarak modeller; gercek screenshot/OCR/click/type/hotkey yoktur.
- Tool schema, dynamic risk level, ToolResult data ve failure davranislari
  deterministic fake tests ile kapsandi.
- Phase 6'da `atlas.audit.v1` JSON audit event formati tanimlandi.
- `AuditLogger`, `LoggingAuditSink`, `JsonlAuditSink` ve deterministic testler
  icin `InMemoryAuditSink` eklendi.
- `mask_sensitive_data`, API key/token/secret/password/authorization/cookie
  alanlarini ve metin icindeki secret patternlerini maskeler.
- `ToolResult.to_dict()` default safe/masked payload uretir; Realtime tool
  result eventleri bu safe payload'i kullanir.
- `ToolRegistry` ve `ToolBridge`, tool args/result/error eventlerini masked
  audit/log sinirina verir.
- `ConfirmationManager`, `ConfirmationDecision` ve `ConfirmationStatus` ile
  pending/approved/cancelled/timed_out lifecycle'ini deterministic hale getirdi.
- Timeout dolduktan sonra approve denemesi tool execution yapmadan timed_out
  result doner.
- `HeadlessConfirmationUI` ve minimal `TrayApp`, pending confirmation view
  model state'ini tutar; gercek Windows tray/window dependency'si eklenmedi.
- HIGH risk tool cagrilari UI/manager pending action onayi olmadan calismaz.
- WhatsApp draft result'i mesajli URL dondurmez; preview/length stratejisi
  kullanir.
- `ATLAS_CONFIRMATION_TIMEOUT_SECONDS` ve `ATLAS_AUDIT_LOG_PATH` config
  degerleri eklendi.
- Phase 6 fake tests audit masking, confirmation UI state, approve/cancel/
  timeout ve masked Realtime result eventlerini kapsar.
- Phase 7'de `SQLiteStore`, `schema_migrations` tablosu ve
  `PRAGMA user_version=1` ile idempotent migration stratejisine tasindi.
- Legacy `preferences(key, value)` ve `command_history(id, command, created_at)`
  tablolari veri kaybetmeden genisletilmis Phase 7 schema'sina migrate edilir.
- Yeni memory tablolari: `memory_settings`, genisletilmis `preferences`,
  genisletilmis `command_history` ve `conversation_summaries`.
- `AtlasMemory`, config enable ve persisted store enable durumlarini birlikte
  degerlendiren effective memory status servisidir.
- Config'e `ATLAS_MEMORY_ENABLED`, `ATLAS_MEMORY_PATH`,
  `ATLAS_MEMORY_RECORD_COMMAND_HISTORY` ve
  `ATLAS_MEMORY_RECORD_CONVERSATION_SUMMARIES` eklendi.
- Preference yazimi allowlist ile sinirlandi:
  `preferred_language`, `response_style`, `user_name`, `timezone`,
  `accessibility_notes`, `favorite_apps`, `favorite_websites`.
- Stored preferences Realtime instructions icine yalnizca guvenli
  personalization context'i olarak eklenir; safety, confirmation, audit veya
  tool restriction davranislari gevsemez.
- Orchestrator user text ve Realtime transcriptlerini command history'ye yazar;
  session kapanisinda API kullanmadan deterministic conversation summary
  olusturur.
- `memory.manage` tool'u status/view, set_preference, delete/clear/delete_all ve
  enable/disable action'larini ekledi.
- Memory view result'lari full free-text yerine preview + length + truncated
  formatini kullanir.
- Memory delete/clear/disable HIGH risk olarak audit'lenir ve onay istemeden
  uygulanir; set_preference ve enable MEDIUM risk olarak loglanir.
- `HeadlessMemoryUI`, Phase 8 tray/settings UI icin memory view,
  enable/disable ve delete event state sozlesmesini tutar.
- Phase 7 fake tests SQLite migration, memory write/read/delete/disable,
  ToolBridge confirmation, audit masking, personalized Realtime instructions ve
  orchestrator persistence davranislarini kapsar.
- Phase 8'de `atlas_settings.json` icin secrets icermeyen persisted settings
  katmani eklendi ve `.gitignore` ile takip disi tutuldu.
- Config precedence karari verildi: process env > persisted settings JSON >
  `.env` > default. `OPENAI_API_KEY` settings JSON'dan okunmaz.
- Config'e `ATLAS_SETTINGS_PATH`, `ATLAS_DIAGNOSTIC_EXPORT_PATH`,
  `ATLAS_DIAGNOSTIC_MAX_FILES`, `ATLAS_DIAGNOSTIC_MAX_FILE_BYTES` ve
  `ATLAS_DIAGNOSTIC_MAX_TOTAL_BYTES` eklendi.
- `SettingsController` ve `HeadlessSettingsUI`, model, wake word provider,
  audio input/output device, memory, confirmation policy ve diagnostic limit
  ayarlarini validate edip persisted settings store'a yazabiliyor.
- `StatusModel`, `TrayIndicator`, `QuickActionViewModel` ve `TrayApp`, lifecycle
  status indicator ve quick action event sozlesmesiyle genisletildi.
- `AtlasLifecycle.add_state_listener(...)` ve `TrayApp.bind_lifecycle(...)`,
  UI state modelinin wake word listening, active, sleeping, shutting down ve
  error gorunumleriyle senkron kalmasini saglar.
- `DiagnosticExporter`, `atlas.diagnostics.v1` JSON bundle formatinda bounded
  ve masked log/status/settings export sozlesmesini ekledi.
- `build_tool_bridge(...)` ve app bootstrap, confirmation UI olarak headless
  `TrayApp` kullanabilecek sekilde baglandi; gercek tray/window dependency'si
  eklenmedi.
- Phase 8 testleri settings persistence, tray lifecycle sync, quick action ve
  diagnostic export davranislarini temp dosya/fake clock ile dogrular.
- Phase 8 devam diliminde gercek Windows shell karari `pystray` + `pywebview`
  olarak verildi; dependency default kuruluma eklenmedi ve karar
  `atlas/ui/shell.py` altinda opsiyonel/lazy adapter sinirinda tutuldu.
- `HeadlessDesktopShellAdapter`, `TrayApp` status/settings/diagnostic result
  yansimasini fake-first desktop shell contract'i olarak kaydeder.
- `atlas/audio/devices.py`, settings UI icin `AudioDeviceEnumerator`,
  deterministic `HeadlessAudioDeviceEnumerator` ve lazy
  `SoundDeviceAudioDeviceEnumerator` sinirini ekledi.
- `SettingsViewModel`, audio input/output device catalog ve enumeration error
  alanlarini tasir.
- Diagnostic UX icin `DiagnosticExportPlan`, `DiagnosticLogSource`,
  timestamp'li package path ve audit/extra log source discovery eklendi.
- Phase 8 Windows shell adapter ilk implementasyonunda `pystray` ve
  `pywebview`, default dependency yapilmadan `desktop` optional dependency
  grubu olarak tanimlandi.
- `OptionalWindowsDesktopShellAdapter`, lazy import sinirinda pystray icon/menu
  olusturur, lifecycle/status kaynakli title/menu sync yapar ve quick action
  callback'lerini iletir.
- Pywebview settings ve diagnostic result window davranisi eklendi; her window
  turu icin tek acik window siniri korunur ve tekrar cagri mevcut HTML'i
  gunceller.
- Diagnostic result tray notification sinirina da yansitilir.
- `SettingsShellLayout`, device selection ve memory privacy tab'leriyle
  genisletildi; settings HTML render siniri eklendi.
- `TrayApp.handle_quick_action(...)` ve `export_diagnostics(...)`, diagnostics
  quick action'ini runtime status/settings/log source bilgisinden masked ve
  bounded bundle uretimine baglamaya basladi.
- Phase 8 testleri fake pystray/webview module'leriyle real adapter davranisini
  dogrular; gercek desktop automation, cihaz, network veya OpenAI API cagrisi
  gerekmez.
- App bootstrap/config/CLI siniri real shell backend secimini destekler:
  `ATLAS_DESKTOP_SHELL_BACKEND=headless|pystray_pywebview`,
  `ATLAS_DESKTOP_SHELL_FALLBACK_TO_HEADLESS=true|false`,
  `--shell-backend` ve `--no-shell-fallback` eklendi.
- Default shell backend headless kalir. Opsiyonel real backend secilip
  dependency eksikse fallback acikken headless adaptere kontrollu donulur;
  fallback kapaliysa uygulama acik hata ile 1 doner.
- `TrayApp` artik `SettingsController` ve `HeadlessMemoryUI` ile bootstrap
  edilir; `MemoryTool` ayni UI sozlesmesiyle registry'ye kaydedilir.
- Pywebview settings window `save_settings` callback'i
  `SettingsController.save(...)` uzerinden persisted settings JSON'a baglandi.
- Memory privacy UI callback'i `memory.manage` tool'u ve ToolBridge uzerinden
  calisir; delete/disable HIGH risk action'lari onay istemeden SQLite store'a
  uygulanir.
- Diagnostic export result modeli source count, included source id ve missing
  source id bilgileriyle genisledi; diagnostics result HTML'i bunlari gosterir.
- Memory privacy view action'i ayri pywebview result/detail penceresine
  yansitildi; snapshot status, preferences, command history ve summary
  preview'lari kullaniciya gosterilebilir oldu.
- Memory disable ve delete_all gibi HIGH risk UI action'lari onay istemeden
  store mutasyonu yapar; fake pywebview testleri bunu dogrular.
- Pywebview confirmation penceresi legacy adapter sinirinda korunur; product
  runtime artik pending HIGH risk action uretmez.
- Shutdown quick action onay istemeden lifecycle shutdown calistirir ve
  `shutting_down` state'i lifecycle listener'lariyla tray status'a yansir.
- Diagnostic export result modeli truncated source id'leri ve source-level
  included/missing/truncated/byte detaylariyla genisledi; pywebview result
  HTML'i export path, package location ve source detaylarini gosterir.
- Pywebview confirmation penceresinin coklu pending liste davranisi legacy fake
  testlerle korunur; normal runtime bu pencereyi acmaz.
- Memory privacy result/detail penceresi success ve failed durumlarini daha
  okunur banner/status metniyle gosterir.
- Diagnostic result HTML'i source summary, included/missing/truncated kaynak
  gruplari ve okunur source status metinleriyle genisledi; export path, package
  location ve source table bilgileri korunur.
- Optional Windows adapter start/status/settings/memory/diagnostics akislari
  fake pystray/webview module'leriyle tek smoke test sozlesmesinde dogrulandi.
- Settings shell save sonucu kaydedilen alanlari veya validation hatalarini
  acik result/detail payload'i olarak doner; UI bu sonucu status panelinde
  gosterir.
- Memory privacy action butonlari ve diagnostics limit alanlari daha okunur hale
  getirildi; `OPENAI_API_KEY` ve unsupported settings field'lari reddedilmeye
  devam eder.
- Memory privacy result/detail snapshot listeleri preference, command history ve
  conversation summary tablolarina ayrildi; empty state metinleri eklendi.
- Diagnostic result HTML'i basari/hata banner'i ve source-level status siniflari
  ile final okunabilirlik polish'i aldi.
- Phase 20'de `docs/phase20_real_windows_qa_results.md`, Phase 19 runbook'una
  gore source/frozen gate ve manual tray/audio/wake-word/Realtime/PTT/Startup/
  diagnostics/telemetry sonuc kaydi icin eklendi.
- Phase 20'de `docs/v1_release_checklist.md`, v1.0 release gate, known issues
  ve handoff kararlarini tek dokumanda toplamak icin eklendi.
- Phase 20'de `docs/phase19_release_candidate_qa.md`, sonuc artifact'i ve v1.0
  checklist'e yonlendirecek sekilde guncellendi.
- Phase 20'de `atlas/tests/test_phase20_release_docs.py`, release QA
  dokumanlarinin required manual gate ve fake-first secret guvenligi notlarini
  tasidigini dogrular.
- Phase 20 first-run QA bulgusu kayda gecti: frozen exe `%LOCALAPPDATA%\Atlas\.env`
  yokken safe defaults ile acilip cevap vermiyor. Runtime artik no-key/mock
  wake/fake audio setup hint'lerini console'da yazar.
- Phase 20 wake-word QA bulgusu kayda gecti: Windows Speech recognizer hedef
  makinede kurulu degilse provider mock fallback'e duser ve Atlas cevap
  baslatmaz. `--live-realtime-now` wake-word bypass modu eklendi.
- Phase 20 realtime audio QA bulgusu kayda gecti: assistant sesi mikrofona
  geri girerse server VAD `speech_started` uretip cevabi kesebiliyor. Real
  audio echo guard, `response.done` sonrasi playback drain bekleme,
  client-controlled interrupt ve daha genis speaker queue eklendi.
- Phase 21 plan hazirlandi: `docs/phase21_wake_word_ui_control_plan.md`,
  Atlas'in idle durumda full Realtime olmadan local `hey atlas` wake word ile
  uyanmasini, modern ana UI'i, UI icinde optional bas-konus'u ve controlled
  browser/desktop app actions roadmap'ini tanimlar.
- `atlas/tests/test_phase21_plan_docs.py`, Phase 21 plan artifact'inin ana
  memory/handoff dosyalarindan linkli kaldigini ve kullanici kapsam maddelerini
  tasidigini dogrular.
- Phase 21B wake-word-first runtime hardening tamamlandi:
  `ATLAS_REALTIME_PRECONNECT=false` default oldu; normal runtime
  `wake_word`/PTT modlarinda idle preconnect/network acmaz.
- `ATLAS_REALTIME_WAKE_SESSION_IDLE_TIMEOUT_SECONDS` eklendi; wake-word ile
  acilan Realtime session idle timeout'a ulasinca kapanir, cooldown resetlenir
  ve listener tekrar `listening` state'inde baslar.
- Aktif wake session sirasinda gelen ikinci wake event'i yeni session baslatmaz.
- PTT response tamamlaninca veya cancel olunca Realtime session kapanir; PTT
  idle/preconnected full session birakmaz.
- Recoverable transport error artik otomatik idle reconnect yapmaz; session
  kapanir, wake listening'e donulur ve `last_error` status/log yuzeyinde
  gorunur kalir.
- `atlas/tests/test_phase21b_wake_word_runtime.py`, no-idle-preconnect,
  wake-timeout-listening'e donus, active wake guard ve recoverable error
  akislarini fake-first dogrular.
- Phase 21C modern ana asistan UI tamamlandi:
  `atlas/ui/assistant.py` current state, PTT button state, voice mode selector,
  last tool/action result ve shortcut yuzeylerini tasir; `atlas/ui/shell.py`
  fake pywebview API'si model/voice/PTT/retry/shortcut callbacks'i iletir;
  `atlas/app/main.py` UI retry/recovery'nin wake/PTT urun modlarinda Realtime
  preconnect acmasini engeller.
- `atlas/tests/test_phase14_assistant_window.py`, headless/fake pywebview UI
  state, settings save, model/voice mode secimi, last action result ve no-idle
  preconnect retry davranisini dogrular.
- Phase 21D push-to-talk product UX tamamlandi:
  ana view voice mode label'lari `Wake word`, `PTT hold`, `PTT toggle` ve
  `Manual` olarak netlesti; hold mode pointer down/up, toggle mode click
  sozlesmesi ayrildi; PTT cancel/reset fake shell callback'i eklendi; response
  error PTT error state'i, `last_error` ve activity feed error kaydi olarak
  gorunur kalir.
- Runtime settings save listener'i, model/voice mode secimlerini calisan
  orchestrator, Realtime client, wake listener ve PTT controller config'ine
  uygular; mode degisiminde wake listener/PTT session cakismasi temizlenir ve
  21B no-idle-preconnect davranisi korunur.

## Aktif Durum

Tarihsel Phase 9 tamamlandi. Guncel aktif durumda Phase 20 tamamlandi, Phase 21
planlandi, Phase 21B wake-word-first runtime hardening, Phase 21C modern ana
UI, Phase 21D push-to-talk product UX, Phase 21E ilk controlled browser/app
action dilimi ve Phase 22 ilk controlled computer/app action source slice'i
tamamlandi. 2026-05-12 itibariyla Phase 23+ live screen ve agentic app control
plani eklendi, Phase 23 foundation tamamlandi, Phase 24 UIA/OCR element
targeting ikinci fake-first confidence policy source slice'i tamamlandi ve
Phase 25 agentic action loop ilk fake-first foundation slice'i eklendi.
Release adayinda source/frozen smoke'a ve fake-first readiness komutuna ek
olarak manual real Windows QA sonuc artifact'i hazirdir; aktif sonraki urun
yonu Phase 26 common app packs'e gecmeden once agentic loop'u app-specific
fixtures ile derinlestirmektir.
Phase 22 manual QA kaniti korunur, fakat teknik derinlesme
artik Atlas'in ekrani goren ve tool olmayan app'lerde AI/vision fallback ile
islem yapabilen personal assistant katmanidir.

- `python -m ruff check .` basarili.
- `python -m pytest atlas/tests/test_phase25_agentic_action_loop.py -q`
  basarili; 9 test gecti.
- `python -m pytest atlas/tests/test_phase24_uia_ocr_screen_scene.py -q`
  Phase 24 odakli regression olarak korunur.
- `python -m pytest atlas/tests/test_phase23_live_screen_context.py -q`
  Phase 23 odakli regression olarak korunur.
- `python -m pytest atlas/tests/test_phase23_live_screen_context.py atlas/tests/test_phase24_uia_ocr_screen_scene.py -q`
  basarili; 17 test gecti.
- `python -m pytest atlas/tests/test_phase8_tray_settings.py atlas/tests/test_config_model.py -q`
  sonraki tam regression'da korunacak.
- `python -m pytest atlas/tests/test_phase25_agentic_action_loop.py atlas/tests/test_phase23_live_screen_context.py atlas/tests/test_phase24_uia_ocr_screen_scene.py atlas/tests/test_phase23_live_screen_agentic_plan_docs.py -q`
  basarili; 28 test gecti.
- `python -m pytest -q` basarili; 295 test gecti.
- `python -m atlas.app.main --release-smoke` basarili; exit code 0.
- `python -m atlas.app.main --release-readiness` basarili; exit code 0.
  Kaynak ortamda real Realtime/audio ayarlari inspect edildi ama network veya
  audio stream acilmadi.
- `python scripts/build.py` basarili; ruff format check, ruff lint, pytest,
  PyInstaller build ve frozen smoke gecti.

Phase 21 plan hazirligi kapsaminda degisen/eklenen dosyalar:

- `docs/phase21_wake_word_ui_control_plan.md` (yeni)
- `atlas/tests/test_phase21_plan_docs.py` (yeni)
- `README.md`
- `CurrentState.md`
- `AtlasPerfectAssistantTracer.md`
- `FullAtlasImplementationPlan.md`
- `AtlasPlanTracer.md`
- `docs/v1_release_checklist.md`

Phase 21B kapsaminda degisen/eklenen dosyalar:

- `atlas/app/config.py`
- `atlas/app/main.py`
- `atlas/app/orchestration.py`
- `atlas/tests/test_phase21b_wake_word_runtime.py` (yeni)
- `atlas/tests/test_phase12_push_to_talk.py`
- `atlas/tests/test_phase13_realtime_latency_barge_in_recovery.py`
- `atlas/tests/test_config_model.py`
- `.env.example`
- `README.md`
- `CurrentState.md`
- `AtlasPerfectAssistantTracer.md`
- `FullAtlasImplementationPlan.md`
- `AtlasPlanTracer.md`
- `docs/phase21_wake_word_ui_control_plan.md`
- `docs/v1_release_checklist.md`

Phase 21C kapsaminda degisen/eklenen dosyalar:

- `atlas/ui/assistant.py`
- `atlas/ui/shell.py`
- `atlas/ui/tray.py`
- `atlas/app/main.py`
- `atlas/tests/test_phase14_assistant_window.py`
- `README.md`
- `CurrentState.md`
- `AtlasPerfectAssistantTracer.md`
- `FullAtlasImplementationPlan.md`
- `AtlasPlanTracer.md`
- `docs/phase21_wake_word_ui_control_plan.md`
- `docs/v1_release_checklist.md`

Phase 21D kapsaminda degisen/eklenen dosyalar:

- `atlas/app/control_plane.py`
- `atlas/app/lifecycle.py`
- `atlas/app/main.py`
- `atlas/app/orchestration.py`
- `atlas/app/push_to_talk.py`
- `atlas/ui/assistant.py`
- `atlas/ui/shell.py`
- `atlas/ui/status.py`
- `atlas/ui/tray.py`
- `atlas/tests/test_phase12_push_to_talk.py`
- `atlas/tests/test_phase14_assistant_window.py`
- `README.md`
- `CurrentState.md`
- `AtlasPerfectAssistantTracer.md`
- `FullAtlasImplementationPlan.md`
- `AtlasPlanTracer.md`
- `docs/phase21_wake_word_ui_control_plan.md`
- `docs/v1_release_checklist.md`

Phase 23+ planlama kapsaminda degisen/eklenen dosyalar:

- `docs/phase23_live_screen_agentic_app_control_plan.md` (yeni)
- `README.md`
- `CurrentState.md`
- `AtlasPerfectAssistantTracer.md`
- `FullAtlasImplementationPlan.md`
- `AtlasPlanTracer.md`
- `docs/v1_release_checklist.md`

Phase 23 live screen context foundation ilk source slice kapsaminda
degisen/eklenen dosyalar:

- `atlas/vision/__init__.py` (yeni)
- `atlas/vision/models.py` (yeni)
- `atlas/vision/screen_capture.py` (yeni)
- `atlas/vision/window_context.py` (yeni)
- `atlas/vision/ocr.py` (yeni)
- `atlas/vision/context.py` (yeni)
- `atlas/tools/screen_observe.py` (yeni)
- `atlas/tests/test_phase23_live_screen_context.py` (yeni)
- `atlas/app/config.py`
- `atlas/app/main.py`
- `.env.example`
- `README.md`
- `CurrentState.md`
- `AtlasPerfectAssistantTracer.md`
- `FullAtlasImplementationPlan.md`
- `AtlasPlanTracer.md`

Phase 23 live screen context foundation ikinci source slice kapsaminda
degisen dosyalar:

- `atlas/vision/context.py`
- `atlas/tools/screen_observe.py`
- `atlas/app/main.py`
- `atlas/app/settings.py`
- `atlas/ui/status.py`
- `atlas/ui/tray.py`
- `atlas/ui/assistant.py`
- `atlas/ui/shell.py`
- `atlas/ui/settings.py`
- `atlas/tests/test_phase23_live_screen_context.py`
- `atlas/tests/test_phase8_tray_settings.py`
- `atlas/tests/test_phase14_assistant_window.py`
- `README.md`
- `CurrentState.md`
- `AtlasPerfectAssistantTracer.md`
- `FullAtlasImplementationPlan.md`
- `AtlasPlanTracer.md`

Phase 24 UIA/OCR element targeting ilk fake-first source slice kapsaminda
degisen/eklenen dosyalar:

- `atlas/vision/accessibility.py` (yeni)
- `atlas/vision/element_finder.py` (yeni)
- `atlas/tools/ui_inspect.py` (yeni)
- `atlas/tests/test_phase24_uia_ocr_screen_scene.py` (yeni)
- `atlas/vision/models.py`
- `atlas/vision/context.py`
- `atlas/vision/__init__.py`
- `atlas/app/config.py`
- `atlas/app/settings.py`
- `atlas/app/main.py`
- `atlas/ui/settings.py`
- `.env.example`
- `README.md`
- `CurrentState.md`
- `AtlasPerfectAssistantTracer.md`
- `FullAtlasImplementationPlan.md`
- `AtlasPlanTracer.md`

Phase 24 UIA/OCR confidence policy ikinci fake-first source slice kapsaminda
degisen dosyalar:

- `atlas/vision/accessibility.py`
- `atlas/vision/ocr.py`
- `atlas/vision/element_finder.py`
- `atlas/vision/models.py`
- `atlas/tools/ui_inspect.py`
- `atlas/tests/test_phase24_uia_ocr_screen_scene.py`
- `README.md`
- `CurrentState.md`
- `AtlasPerfectAssistantTracer.md`
- `FullAtlasImplementationPlan.md`
- `AtlasPlanTracer.md`

Phase 25 agentic action loop ilk fake-first foundation slice kapsaminda
degisen/eklenen dosyalar:

- `atlas/agent/__init__.py` (yeni)
- `atlas/agent/models.py` (yeni)
- `atlas/agent/action_loop.py` (yeni)
- `atlas/tools/agentic_action.py` (yeni)
- `atlas/app/main.py`
- `atlas/vision/element_finder.py`
- `atlas/tools/ui_inspect.py`
- `atlas/tests/test_phase25_agentic_action_loop.py` (yeni)
- `README.md`
- `CurrentState.md`
- `AtlasPerfectAssistantTracer.md`
- `FullAtlasImplementationPlan.md`
- `AtlasPlanTracer.md`

Phase 26/26B common app packs fake-first source slice'lari kapsaminda
degisen/eklenen dosyalar:

- `atlas/agent/app_packs.py` (yeni)
- `atlas/agent/__init__.py`
- `atlas/agent/action_loop.py`
- `atlas/agent/models.py`
- `atlas/tools/agentic_action.py`
- `atlas/vision/accessibility.py`
- `atlas/vision/ocr.py`
- `atlas/tests/test_phase26_common_app_packs.py` (yeni)
- `atlas/tests/test_phase25_agentic_action_loop.py`
- `docs/phase23_live_screen_agentic_app_control_plan.md`
- `README.md`
- `CurrentState.md`
- `AtlasPerfectAssistantTracer.md`
- `FullAtlasImplementationPlan.md`
- `AtlasPlanTracer.md`

Phase 20 kapsaminda degisen/eklenen dosyalar:

- `docs/phase20_real_windows_qa_results.md` (yeni)
- `docs/v1_release_checklist.md` (yeni)
- `atlas/tests/test_phase20_release_docs.py` (yeni)
- `docs/phase19_release_candidate_qa.md`
- `README.md`
- `CurrentState.md`
- `AtlasPerfectAssistantTracer.md`
- `FullAtlasImplementationPlan.md`
- `AtlasPlanTracer.md`

Phase 19 kapsaminda degisen/eklenen dosyalar:

- `atlas/packaging/readiness.py` (yeni)
- `atlas/app/main.py` (`--release-readiness` flag)
- `atlas/tests/test_phase19_release_candidate_qa.py` (yeni)
- `docs/phase19_release_candidate_qa.md` (yeni)
- `README.md`
- `CurrentState.md`
- `AtlasPerfectAssistantTracer.md`
- `FullAtlasImplementationPlan.md`
- `AtlasPlanTracer.md`

Phase 9 kapsaminda degisen/eklenen dosyalar:

- `atlas/packaging/__init__.py` (yeni)
- `atlas/packaging/paths.py` (yeni)
- `atlas/packaging/startup.py` (yeni)
- `atlas/packaging/smoke.py` (yeni)
- `atlas/app/main.py` (--release-smoke flag, frozen env path)
- `atlas.spec` (yeni — PyInstaller spec)
- `scripts/build.py` (yeni — build orkestrasyonu)
- `atlas/tests/test_phase9_packaging.py` (yeni — 16 test)
- `.gitignore` (PyInstaller artifact'leri eklendi)
- `README.md` (Phase 9 paketleme/startup dokumantasyonu)
- `FullAtlasImplementationPlan.md`
- `CurrentState.md`
- `AtlasPlanTracer.md`

Onceki Phase 6 ana dosyalari:

- `atlas/safety/audit.py`
- `atlas/safety/masking.py`
- `atlas/safety/confirmation.py`
- `atlas/safety/policies.py`
- `atlas/ui/confirmation.py`
- `atlas/ui/tray.py`
- `atlas/ui/status.py`
- `atlas/tools/schemas.py`
- `atlas/tools/registry.py`
- `atlas/tools/whatsapp.py`
- `atlas/realtime/tool_bridge.py`
- `atlas/realtime/client.py`
- `atlas/app/config.py`
- `atlas/app/main.py`
- `atlas/tests/test_phase6_safety_audit.py`
- `atlas/tests/test_phase5_tools.py`
- `atlas/tests/test_config_model.py`
- `.env.example`
- `README.md`
- `CurrentState.md`
- `FullAtlasImplementationPlan.md`
- `AtlasPlanTracer.md`

## Kesin Sonraki Asama

Phase 26B File Explorer, VS Code ve YouTube/web media fake app pack
genisletmesi tamamlandi. Siradaki net adim app-specific state payload'larini
Phase 27 workflow memory icin secret saklamadan routine/preference modeline
hazirlamak ve structured stop/recovery davranisini daha genis app benchmark
akislariyla dogrulamaktir. Phase 23 screen context foundation fake-first,
gorunur ve durdurulabilir durumda kalir. Phase 22 manual QA artifact'leri
release kaniti olarak korunur; real API/audio/desktop/screen mutation adimlari
explicit manual QA disinda calistirilmaz.

Siradaki net adimlar:

1. Phase 27 workflow memory icin app pack state payload'larini secret
   saklamadan routine/preference modeline hazirla.
2. Phase 22 controlled computer/app action manual QA sonucunu
   `docs/v1_release_checklist.md` gate notlariyla birlikte kaydetmeyi release
   kaniti olarak surdur.

## Karar Kaydi

- Asistan adi: Atlas.
- Wake phrase: `Hey Atlas`.
- Config prefix: `ATLAS_`.
- Paket adi: `atlas`.
- Test branch Realtime modeli: `gpt-realtime-mini`.
- Production'a yakin Realtime modeli icin planlanan override:
  `ATLAS_MODEL=gpt-realtime-1.5`.
- API key guvenligi: Gercek key yalnizca git tarafindan ignore edilen yerel
  `.env` icinde tutulur; `.env.example`, README ve takip dosyalari secret
  icermez.
- Realtime transport: sync WebSocket adapter icin `websocket-client`.
- Realtime test transport: `FakeRealtimeTransport`, gercek network kullanmaz.
- Realtime preconnect karari: `ATLAS_REALTIME_PRECONNECT=false` product
  defaulttur. Normal `wake_word` ve PTT modlari idle durumda Realtime
  connect/network acmaz; preconnect sadece manual/debug sinirinda kalir.
- Wake session timeout karari:
  `ATLAS_REALTIME_WAKE_SESSION_IDLE_TIMEOUT_SECONDS=15` defaulttur; timeout
  sonrasinda session kapanir ve wake listener tekrar baslar.
- Recoverable Realtime error karari: runtime error sonrasi idle reconnect
  yapilip full session acik birakilmaz; session kapanir, wake listening'e
  donulur ve hata status/log tarafinda gorunur kalir.
- PTT bounded-session karari: PTT response tamamlaninca/cancel olunca Realtime
  session kapanir; PTT idle durumda preconnected session tutmaz.
- PTT product UX karari: ana UI voice mode secimi `Wake word`, `PTT hold`,
  `PTT toggle`, `Manual` olarak gorunur; hold pointer down/up, toggle click
  akisidir; cancel/reset fake shell callback'i vardir ve voice mode preference
  non-secret settings'e yazilip runtime config'e yansir.
- Windows audio adapter: `sounddevice`, lazy import ile fake adapterlerin
  arkasinda opsiyonel gercek cihaz entegrasyonu olarak tutulur.
- Wake word provider: `openWakeWord`, lazy import ve optional dependency olarak
  tutulur.
- Wake word inference framework: Windows uyumlulugu icin varsayilan `onnx`.
- `Hey Atlas` gercek modda custom model path ister; repo model dosyasi
  barindirmaz.
- Wake word fallback: Paket, model veya cihaz/audio baslatma sorunu varsa ve
  `ATLAS_WAKE_WORD_ALLOW_MOCK_FALLBACK=true` ise mock provider kullanilir.
- Realtime audio input event'i: `input_audio_buffer.append` ve Base64 encoded
  audio bytes.
- Realtime audio output event'i: guncel GA adi `response.output_audio.delta`;
  legacy `response.audio.delta` toleransli desteklenir.
- Conversation orchestration: `AtlasConversationOrchestrator`, lifecycle'i tek
  state kaynagi olarak tutar ve wake word, Realtime, audio pipeline, tool result,
  sleep ve shutdown akislarini koordine eder.
- Sleep komutu: `uyku moduna gec` session'i kapatir, audio pipeline'i durdurur,
  cooldown'u sifirlar ve wake word listener'i `listening` state'inde yeniden
  baslatir; Turkce karakterli varyant da normalize edilir.
- Shutdown komutu: `kendini kapat` session/audio/wake listener kaynaklarini
  temiz kapatir ve lifecycle'i `shutting_down` state'ine alir.
- Phase 5 tool stratejisi: URL/app/folder gibi sinirli acma islemleri
  whitelist/validation/home policy ile yapilir; WhatsApp send, PowerShell
  execution ve legacy screen placeholder gercek calismaz. Phase 22 active-window
  scoped desktop automation'i baslatti; Phase 23+ live screen context ve
  agentic app control bunu ekran anlayisi ile derinlestirecek.
- PowerShell stratejisi: Gelecekte sadece explicit allowlist `command_id`,
  structured args ve audit log ile dusunulecek; su anda
  enabled command id yoktur.
- Screen stratejisi: Phase 5'te passive/control risk modeli placeholder olarak
  tutuldu. Phase 23 ile `screen.observe` fake-first ve masked gozlem tool'u
  olarak eklendi; default kapali kalir, paused modda provider cagirmaz, full
  screenshot bytes veya recording dondurmez. UI/status/settings yuzeyinde
  screen context off/on/paused gorunur ve runtime-only pause/resume edilebilir.
  Phase 24 ile `ui.inspect` fake UIA/OCR `ScreenScene`, confidence policy,
  ambiguity/low-confidence payload ve richer fake app fixtures dondurur.
  Phase 25 ile `app.agentic_action` fake-first `TaskPlan`/`ActionStep`,
  executor/verifier contract ve structured stop/recovery payload'lari dondurur;
  real click/type/hotkey veya screenshot bytes halen yoktur.
- Real API, real audio ve real desktop automation isleri adapter sinirlari,
  explicit typed allowlist ve manual QA olmadan genisletilmeyecek; product
  runtime onay prompt'u kullanmaz.
- Phase 6 audit formati: `atlas.audit.v1` JSON eventleri; default logger sink,
  opsiyonel `ATLAS_AUDIT_LOG_PATH` JSONL sink.
- Confirmation timeout default: `ATLAS_CONFIRMATION_TIMEOUT_SECONDS=30`.
- Confirmation UI stratejisi: default `HeadlessConfirmationUI`, minimal
  `TrayApp` state placeholder; gercek Windows tray/window entegrasyonu sonraki
  UI phase'lerine kalir.
- Masking stratejisi: secret-like keyler `[REDACTED]`, kullanici metinleri
  preview + length + truncated, URL query content/secret parametreleri masked.
- WhatsApp draft stratejisi: mesajli URL result icinde tutulmaz; gercek send
  disabled kalir.
- Memory schema stratejisi: `schema_migrations` + `PRAGMA user_version`; Phase 7
  schema version `1`.
- Memory default path: `ATLAS_MEMORY_PATH=atlas_memory.sqlite3`; SQLite dosyalari
  `.gitignore` ile takip disi.
- Memory effective enable: config enable ve persisted store enable birlikte true
  olmali; disable mevcut store'u silmez, sadece yeni yazmalari durdurur.
- Preference allowlist: `preferred_language`, `response_style`, `user_name`,
  `timezone`, `accessibility_notes`, `favorite_apps`, `favorite_websites`.
- Preferences, Realtime instructions icinde guvenli personalization context'i
  olarak kullanilir; safety/audit/tool policy degistirmez.
- Memory delete/clear/disable: HIGH risk olarak audit'lenir ve onay istemeden
  uygulanir.
- Memory set_preference ve enable: MEDIUM risk, audit/log kapsaminda.
- Command history ve summary: secret pattern'leri sanitize edilerek SQLite'a
  yazilir; view result'lari preview + length + truncated formatindadir.
- Conversation summary: API/model kullanmadan deterministic sayaclar ve son
  user/assistant preview'lari ile uretilir.
- Phase 8 settings persistence: `atlas_settings.json` secrets icermeyen UI
  settings store'udur ve `.gitignore` altindadir.
- Config precedence: process env > persisted settings JSON > `.env` > default.
  `OPENAI_API_KEY` persisted settings JSON'dan okunmaz.
- Tray UI stratejisi: gercek Windows tray dependency'sinden once `TrayApp`,
  `StatusModel`, `TrayIndicator` ve quick action event sozlesmesi headless fake
  akista tutulur.
- Windows shell karari: tray icin `pystray`, settings/memory/diagnostics window
  icin `pywebview`; ikisi de default dependency degil, `desktop` optional
  dependency grubundadir ve `atlas/ui/shell.py` opsiyonel adapter siniridir.
- Optional shell adapter davranisi: pystray icon/menu status sync ve quick
  action callback iletimi; pywebview settings/memory/diagnostics windows ve
  legacy confirmation window icin tek-window sinirlari; notification/result display masked
  diagnostic bundle sonucunu gostermekle sinirli.
- Shell backend secimi: default `headless`; real backend
  `pystray_pywebview`, `ATLAS_DESKTOP_SHELL_BACKEND` veya `--shell-backend`
  ile acilir.
- Shell fallback: `ATLAS_DESKTOP_SHELL_FALLBACK_TO_HEADLESS=true` defaulttur;
  dependency eksiginde headless adaptere donulur. `--no-shell-fallback` veya
  config false ise acik hata ile cikilir.
- Lifecycle UI sync stratejisi: `AtlasLifecycle.add_state_listener(...)` ve
  `TrayApp.bind_lifecycle(...)` state degisimlerini UI modeline deterministik
  yansitir; error gorunumu orchestrator `last_error` bilgisinden turetilir.
- Settings UI kapsami: model, wake word provider, wake phrase/threshold/cooldown,
  audio input/output device, fake audio mode, memory toggles ve diagnostic
  limitler; secret/API key yazimi yoktur.
- Audio device enumeration stratejisi: `AudioDeviceEnumerator` protokolu,
  deterministic `HeadlessAudioDeviceEnumerator` ve lazy `sounddevice` sorgusu
  yapan `SoundDeviceAudioDeviceEnumerator`; tests gercek cihaz sorgulamaz.
- Diagnostics export formati: `atlas.diagnostics.v1` JSON bundle; max file
  count, per-file bytes ve total bytes limitleri uygulanir, log/status/settings
  icerigi Phase 6 masking/sanitize katmanindan gecer.
- Diagnostics UX stratejisi: `DiagnosticExportPlan`, timestamp'li package path
  ve audit/extra log source listesi; bundle yazimi yine bounded/masked kalir.
- Diagnostics quick action stratejisi: runtime `StatusModel`,
  `SettingsViewModel` ve log source planindan bundle uretimi; OPENAI_API_KEY
  settings JSON'dan veya export payload'undan okunmaz.
- Pywebview settings callback stratejisi: save callback yalnizca
  `SettingsController.save(...)` validation/persistence sinirindan gecer;
  unsupported field ve secret alanlari settings store'a yazilmaz.
- Memory privacy callback stratejisi: UI action'lari `memory.manage` tool'una
  ToolBridge uzerinden gider; HIGH risk delete/disable action'lari onay
  istemeden store'a uygulanir.
- Memory privacy detail stratejisi: view result'lari pywebview result/detail
  penceresinde snapshot preview'lariyla gosterilir; HIGH risk action result'i
  success/error status/banner ve masked payload olarak gorunur.
- Confirmation shell stratejisi: pywebview confirmation window legacy fake
  adapter testlerinde korunur; normal memory, shutdown ve tool runtime'i pending
  confirmation penceresi acmaz.
- Diagnostic result stratejisi: export path, package location, source summary,
  included/missing/truncated source id'leri ve source-level byte/truncation
  bilgisi UI'da gosterilir; bundle bounded/masked kalir.
- Paketleme stratejisi: PyInstaller `--onedir` bundle; `atlas.spec` ile
  hiddenimports tanimli, opsiyonel dependency'ler excluded.
- Startup stratejisi: Windows Startup folder `.lnk` shortcut; COM + PowerShell
  fallback. Yonetici yetkisi gerekmez.
- Frozen path davranisi: `sys.frozen` kontrolu ile `.env`, settings JSON,
  memory SQLite ve diagnostics bundle root'a cozulur; dev modda `Path.cwd()`
  korunur.
- Release smoke: `--release-smoke` CLI flag'i ile full bootstrap oncesi
  headless smoke; exit 0 basari, exit 2 hata.

## Yeni Sohbet Baslangic Checklist'i

1. `CurrentState.md` oku.
2. `FullAtlasImplementationPlan.md` oku.
3. `AtlasPlanTracer.md` oku.
4. `git status --short` calistir.
5. Eski isim taramasi yap ve hicbir sonuc kalmadigini kontrol et.
6. Aktif sonraki is olarak Phase 26 common app packs'e hazirlik yap;
   21B wake-word-first runtime hardening, 21C modern ana UI, 21D push-to-talk
   product UX, 21E ilk controlled action implementasyonu ve 22 ilk source
   slice tamamlanmis durumdadir. Phase 23/24 screen context + UI inspect ve
   Phase 25 fake-first agentic loop foundation tamamlanmistir. Phase 22 manual
   QA kanitlari release artifact olarak ayrica korunur.

## Acik Sorular

- `console=True` olarak birakildi; tray-only release moduna geciste
  `console=False` + `windowed=True` karari stabilizasyon sonrasi
  verilebilir.
- Opsiyonel dependency'ler (pystray, pywebview, openwakeword) bundle'a
  ihtiyac duyuldugunda nasil dahil edilecegi Phase 10 icinde
  netlestirilebilir.
