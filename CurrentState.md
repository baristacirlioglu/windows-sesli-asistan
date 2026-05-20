# CurrentState

Son guncelleme: 2026-05-20 (Phase 26 common app packs ilk fake-first slice)

Bu dosya yeni sohbetlerde ilk okunacak proje hafizasidir. Amaci Atlas projesinin
bugune kadar geldigi noktayi hizli ve kesin sekilde anlatmaktir.

## Proje Kimligi

- Asistanin adi Atlas'tir.
- Eski asistan adi koddan, testlerden, config'ten ve README'den
  kaldirildi.
- Python paketi artik `atlas` klasoru altindadir.
- CLI entrypoint `atlas-assistant = "atlas.app.main:main"` olarak ayarlandi.
- Varsayilan wake word `hey atlas` olarak ayarlandi.
- Env degiskenleri `ATLAS_` prefix'i ile kullanilir.

## Proje Amaci

Atlas, Windows uzerinde calisacak, sesle uyanan, OpenAI Realtime oturumu ile
konusan, yerel bilgisayar islemlerini guvenli tool sinirlari icinde yapan bir
masaustu asistani olarak tasarlaniyor.

Mevcut kod tabani varsayilan olarak gercek Realtime API baglantisi, gercek
audio cihaz zorunlulugu, repo'ya gomulu gercek wake word modeli, WhatsApp
gonderimi, PowerShell calistirma ve ekran kontrolu yapmaz. Phase 1 ile
Realtime WebSocket adapter'i eklendi. Phase 2 ile fake-first ses giris/cikis
pipeline'i kuruldu. Phase 3 ile opsiyonel offline wake word provider siniri
eklendi, ancak default akis mock/dev guvenli modda kalir.
Phase 4 ile wake word, Realtime session, audio pipeline, tool result ve
sleep/shutdown akislarini birlestiren conversation orchestration katmani
eklendi.
Phase 5 ile tool implementasyonlari daha belirgin guvenli adapter sinirlari,
validation, whitelist, safe path policy ve deterministic ToolResult davranislari
ile derinlestirildi.
Phase 6 ile legacy confirmation lifecycle'i, headless/tray UI placeholder
state'i, audit event formati ve hassas veri maskeleme katmani eklendi.
Phase 7 ile SQLite migration'li memory store, allowlist'li preferences,
command history, deterministic conversation summary kaydi ve memory
view/delete/disable kontrolleri uygulama akisina baglandi. Phase 8 ile gercek
Windows tray dependency'si eklemeden headless tray status/quick action modeli,
persisted settings UI sozlesmesi, desktop shell adapter karari, audio device
catalog siniri ve bounded diagnostic export/planning siniri baslatildi; devam
dilimlerinde opsiyonel `pystray` + `pywebview` adapterinin ilk gercek
davranislari ve bootstrap/config/CLI secim siniri headless sozlesmeyi bozmadan
eklendi.
Phase 9 ile PyInstaller --onedir paketleme karari, Startup folder shortcut
stratejisi, bundle-aware path resolution, release smoke testi ve build
orkestrasyonu iskeleti eklendi.
Phase 10 ile yapisal (structured JSON) loglama, hassas veri maskeleme,
global crash/error raporlama (DiagnosticExporter entegrasyonu ile birlikte) ve
long-running oturumlar (websocket kopmalari vs.) icin session reconnect/recovery
mekanizmasi orchestrator seviyesinde uygulandi; test kapsami genisletildi.
Phase 11-16 ile model preset/voice mode control plane, push-to-talk runtime,
latency/barge-in/recovery, ana asistan penceresi, real voice checklist ve tool
yetkinligi/guvenligi tamamlandi. Phase 17 ile PyInstaller `--onedir` release
hardening tamamlandi: frozen mutable dosyalar bundle/repo yerine user-data
kokune cozulur, startup shortcut target/working directory/args sozlesmesi
testlidir, release smoke config/path/fallback/no-secret kontrollerini kapsar.
Phase 18 ile internet'e gondermeyen local telemetry/product metrics katmani
eklendi: bounded/masked JSONL store, P95 latency/crash/reconnect/confirmation
summary, diagnostics export icinde masked telemetry summary ve kapatilabilir
telemetry settingleri tamamlandi. Phase 19 ile release candidate QA kapisi
eklendi: fake-first `--release-readiness` komutu config/path/secret/fallback/
startup/diagnostics/telemetry durumunu raporlar, gercek Windows tray/audio/
realtime/wake-word/startup kontrolleri `docs/phase19_release_candidate_qa.md`
manual runbook'unda tutulur. Phase 20 ile bu runbook'un sonuc kaydi icin
`docs/phase20_real_windows_qa_results.md` artifact'i ve v1.0 release gate,
known issues ve handoff icin `docs/v1_release_checklist.md` eklendi. Phase 21
planlamasi ile aktif urun yonu netlestirildi. Phase 21B ile wake-word-first
runtime sertlestirildi: normal wake/PTT urun modlari idle durumda Realtime
preconnect/network acmaz, local `hey atlas` wake word veya PTT ile bounded
Realtime oturum baslar, wake session idle timeout/sleep/recoverable error
sonrasi wake listening'e doner ve PTT response sonrasi Realtime session
kapatilir. Phase 21C ile modern ana asistan penceresi gunluk kullanim yuzeyine
tasindi: current state, connection/wake setup, model ve voice mode secimleri,
PTT button state, recent activity feed, son tool/action sonucu, last
error/retry, diagnostics export ve settings/memory/diagnostics shortcut'lari
tek yuzeyde gorunur. Phase 21D ile push-to-talk product UX tamamlandi: wake
word / PTT hold / PTT toggle / manual secimi ana yuzeyde netlesti, hold ve
toggle button davranislari ayrildi, PTT cancel/reset callback siniri eklendi,
PTT error/active/responding state'leri status/activity yuzeyinde gorunur kaldi
ve voice mode tercihi secret yazmadan persisted settings'e kaydedilip runtime
config'e yansir. Phase 21E ile controlled browser/app actions'in ilk guvenli
dilimi eklendi: `browser.controlled_action` typed URL/web search/YouTube search
akisini default veya whitelisted browser hedefleriyle calistirir;
`app.controlled_action` whitelisted app launch ve VS Code'da mevcut workspace/
home altindaki proje klasoru acma akislarini fake-first launcher sinirinda
sunar. Phase 22 ile daha kapsamli bilgisayar/app kontrol katmani baslatildi:
`system.control` ses arttir/azalt/set/mute, Bluetooth ayarlari/status ve
Bluetooth on/off denemelerini typed allowlist ile onay istemeden sunar;
`desktop.automation` aktif pencere icin click/type/hotkey/close tab/window
aksiyonlarini onay istemeden, audit'li ve fake-first sinirda calistirir;
`app.desktop_action`
Chrome, WhatsApp ve Spotify gibi sik kullanilan uygulamalar icin semantic
hotkey/text/media aksiyonlari saglar. Daha derin Chrome DOM tiklama, tab
listeleme ve WhatsApp/Spotify element-level kontrol future extension/UI
Automation adapter kapsamina birakildi. 2026-05-12 itibariyla Phase 23+
plani eklendi: Atlas'in calisirken kullanici izniyle canli ekran baglami
okuyabilmesi, aktif pencere/UIA/OCR/gorsel sahne bilgisini birlestirebilmesi
ve hazir tool olmayan durumlarda observe-act-observe agentic action loop ile
Spotify gibi uygulamalarin icinde islem yapabilmesi yeni aktif urun yonudur.
Phase 23 ilk source slice'i ile `atlas/vision` altinda fake-first screen
context modelleri, fake screenshot/window/text provider sozlesmeleri, active
window metadata modeli, config adaylari ve masked `screen.observe` tool'u
eklendi. Default kapali kalir, unit testlerde gercek ekran goruntusu alinmaz ve
tool full screenshot bytes veya kalici ekran kaydi dondurmez. Phase 23 ikinci
source slice'i ile screen context enabled/off/paused/running state'i status,
tray ve ana assistant UI yuzeyine baglandi; settings persistence
`ATLAS_SCREEN_CONTEXT_*` alanlarini ve mevcut frame/text/metadata limitlerini
okuyup yazabilir hale geldi. Pause/resume runtime-only kontrol olarak kalir:
paused modda `screen.observe` provider cagirmadan durur, resume sonrasi config
izinliyse fake provider ile masked observe tekrar calisir.
Phase 24 ilk fake-first source slice'i ile `ScreenScene`, fake accessibility/
UIA provider sozlesmesi, accessibility element modeli, source availability ve
privacy metadata, deterministic element candidate finder ve `ui.inspect` tool'u
eklendi. `ui.inspect`, screen context disabled veya paused ise provider
cagirmadan durur; enabled/running modda fake active window, fake OCR/text
blocklari ve fake accessibility elementlerini masked/safe payload olarak
dondurur. Phase 24 ikinci fake-first source slice'i ile element finder
confidence policy'si zenginlesti: exact, case-insensitive, partial/token ve
deterministic fuzzy-ish text match; role-only ve role+query scoring; disabled
element penalty; focused/enabled/bounds/source bilgisini koruyan candidate
payload; no-match, low-confidence ve ambiguous durumlari icin structured
`candidate_search` sonucu eklendi. Spotify-like, WhatsApp-like, browser-like
ve secret-like fake scene fixture'lari eklendi; masking korunur. Gercek
Windows UIA/OCR/capture adapter'i, screenshot byte dump, mouse/keyboard/action
eklenmedi. Phase 25 ilk fake-first foundation slice'i ile `atlas/agent`
altinda `TaskPlan`/`ActionStep` modelleri, fake executor/verifier sozlesmesi ve
`app.agentic_action` tool skeleton'i eklendi. Tool, semantic tool -> app
adapter -> UIA -> OCR/vision -> coordinate fallback karar sirasini modeller;
Spotify-like search/play acceptance flow'u icin observe -> search edit bulma ->
fake type text -> result/play/verify trace'i dondurur, ancak gercek click,
type, hotkey, screenshot byte dump veya app mutation yapmaz.
Phase 26 ilk fake-first source slice'i ile agentic loop tek Spotify hard-code
akisindan `atlas/agent/app_packs.py` common app pack sozlesmesine tasindi:
Spotify search/play, Chrome/Edge browser search/page verify ve WhatsApp chat
search/draft/read-visible-summary akislari `app_context` ile daha zengin fake
state tasir. WhatsApp draft flow'u mesaj gondermez; browser flow'u real network
navigation yapmaz; tum akislar `ScreenScene` fixture'lari ve structured
candidate stop/recovery payload'lari uzerinden dogrulanir.

## Mevcut Mimari

- `atlas/app`: config yukleme, logging, uygulama lifecycle'i, conversation
  orchestration, local telemetry ve bootstrap.
- `atlas/audio`: wake word katmani, mikrofon, hoparlor ve Realtime audio
  pipeline adapter arayuzleri.
- `atlas/realtime`: Realtime WebSocket/fake transport, client/session/event,
  instructions ve tool bridge katmani.
- `atlas/tools`: BaseTool, ToolRegistry, tool schema ve ilk tool implementasyonlari.
- `atlas/vision` ve `atlas/agent`: Phase 23+ icin canli ekran algilama, UI
  scene model, element targeting ve agentic action loop katmanlari.
  `atlas/vision` fake-first active-window metadata, screenshot metadata,
  masked visible text preview, fake accessibility elementleri, `ScreenScene` ve
  confidence-based element candidate modellerini tasir. `atlas/agent`, Phase
  25/26 fake-first `TaskPlan`, `ActionStep`, common app pack sozlesmeleri,
  executor/verifier contract ve structured stop/recovery payload modellerini
  tasir. Real UIA/OCR adapter, screenshot byte dump ve real desktop mutation
  sonraki fazlardadir.
- `atlas/safety`: risk seviyeleri, safety policy, legacy confirmation yonetimi,
  audit eventleri ve masking. Runtime policy HIGH risk aksiyonlari onay
  istemeden calistirir.
- `atlas/memory`: SQLite migration'li hafiza, tercih, komut gecmisi,
  conversation summary ve personalization servisleri.
- `atlas/ui`: tray, status, settings, diagnostics, legacy confirmation ve memory
  placeholder modulleri.
- `atlas/packaging`: PyInstaller/release pathleri, Startup shortcut,
  release smoke ve release readiness kontrolleri.
- `atlas/tests`: pytest testleri.

## Tamamlanan Isler

- Python packaging iskeleti kuruldu.
- `pytest` ve `ruff` kalite araclari pyproject icinde tanimli.
- `.env.example` Atlas env degiskenleri ile guncellendi.
- Gercek API key sadece git tarafindan ignore edilen yerel `.env` icinde
  tutulur; takip dosyalarina veya `.env.example` icine yazilmaz.
- `AtlasConfig` config modeli olusturuldu.
- Config loader `.env` dosyasi ve process env degerlerini okuyabiliyor.
- Varsayilan test modeli `gpt-realtime-mini`, varsayilan wake word `hey atlas`.
- Production'a yakin Realtime denemeler icin model override degeri
  `ATLAS_MODEL=gpt-realtime-1.5` olarak planlandi.
- `AtlasLifecycle` ve `AtlasState` ile `idle`, `listening`, `active`,
  `sleeping`, `shutting_down` durumlari tanimli.
- Turkce komut normalizasyonu ile `uyku moduna gec` ve `kendini kapat`
  komutlari lifecycle'a baglandi.
- Wake word katmaninda `WakeWordProvider`, `WakeWordEvent`,
  `MockWakeWordProvider`, `WakeWordListener`,
  `OptionalOpenWakeWordProvider` ve `FallbackWakeWordProvider` var.
- Wake word listener phrase eslesmesi, confidence threshold ve cooldown
  kontrollerini yapiyor.
- Mock provider mikrofon gerektirmeden test ve lokal deneme sagliyor.
- Phase 3 wake word provider entegrasyonu tamamlandi:
  - Offline provider karari `openWakeWord` oldu.
  - `openwakeword>=0.6.0` default dependency degil, `wake-word` optional
    dependency grubundadir.
  - Varsayilan openWakeWord inference framework `onnx` olarak belirlendi.
  - `OptionalOpenWakeWordProvider`, lazy import ile model yukleyen ve 16 kHz
    mono 16-bit PCM frame'leri inference'a veren gercek adapter siniridir.
  - `ATLAS_WAKE_WORD_MODEL_PATH`,
    `ATLAS_WAKE_WORD_INFERENCE_FRAMEWORK` ve
    `ATLAS_WAKE_WORD_ALLOW_MOCK_FALLBACK` config degerleri eklendi.
  - Paket, model path veya cihaz/audio baslatma sorunu varsa mock fallback
    korunur.
  - `Hey Atlas` icin gercek custom model repo'ya dahil degildir; gercek modda
    kullanici model path vermelidir.
- Realtime tarafinda `RealtimeClient`, `RealtimeSession`, `RealtimeEvent`,
  `REALTIME_SYSTEM_INSTRUCTIONS` ve `ToolBridge` mevcut.
- Realtime system instructions Atlas kimligiyle guncellendi.
- Realtime Phase 1 tamamlandi: sync WebSocket transport adapter, fake transport,
  session update, instructions/tools gonderimi, event normalizer, tool-call
  bridge entegrasyonu ve graceful close akislari eklendi.
- WebSocket dependency karari `websocket-client` olarak verildi.
- API key yoksa Realtime fake/mock transport modunda kalir ve crash etmez.
- `--connect-realtime` CLI flag'i gercek Realtime bootstrap denemesi icin eklendi.
- Phase 2 ses pipeline'i tamamlandi:
  - `AudioFrame`, `MicrophoneInput`, `SpeakerOutput` protokolleri eklendi.
  - `FakeMicrophoneInput` queued frame okuma ile deterministic calisiyor.
  - `FakeSpeakerOutput` yazilan audio framelerini test icin kaydediyor.
  - `SoundDeviceMicrophoneInput` ve `SoundDeviceSpeakerOutput` lazy import ile
    gercek cihaz adapter siniri olarak eklendi.
  - `AudioPipeline`, mikrofon frame'ini Base64 encoded
    `input_audio_buffer.append` event'ine cevirip Realtime client/transport
    `send_event` sinirina gonderebiliyor.
  - Playback handler guncel `response.output_audio.delta` event'ini decode edip
    speaker output'a yaziyor; legacy `response.audio.delta` toleransli
    destekleniyor.
  - Bilinmeyen audio eventleri crash ettirmeden ignore ediliyor.
- Phase 4 conversation orchestration tamamlandi:
  - `AtlasConversationOrchestrator`, wake word listener callback'ini aktif
    konusma baslatma akisina baglar.
  - Wake word kabul edilince lifecycle `active` olur, wake listener aktif
    konusma boyunca durur, Realtime session acilir ve audio pipeline baslar.
  - `pump_audio_once()` fake/real mikrofon frame'ini Realtime
    `input_audio_buffer.append` event'ine tasir.
  - Realtime event handling, assistant audio playback ve tool call -> tool
    result event akisini tek orchestration sinirinda koordine eder.
  - Orchestrator history user text/audio, assistant text/audio, Realtime event,
    tool result, sleep, shutdown ve error kayitlarini bellek icinde tutar.
  - `uyku moduna gec` session'i ve audio pipeline'i kapatip cooldown'u sifirlar
    ve wake word dinlemeye geri doner; Turkce karakterli varyant da normalize
    edilir.
  - `kendini kapat` session/audio/wake listener kaynaklarini kapatip lifecycle'i
    `shutting_down` state'ine alir.
- Phase 5 tool implementasyonlari tamamlandi:
  - `app.launch`, whitelist kapsaminda Chrome, Edge, Firefox, Brave, VS Code,
    Spotify, Steam, Discord ve VLC alias'larini destekler; Windows App Paths
    registry ve PATH discovery ile executable cozer, whitelist disini reddeder.
  - `browser.open_url`, sadece absolute `http`/`https` URL acar; credentials,
    `file:` scheme, unsafe whitespace, kontrol karakterleri ve host'suz URL'leri
    deterministik hata ile reddeder.
  - `youtube.search`, `search` ve `play_video` action'larini ayirir; search
    results URL'si, valid video id veya YouTube/youtu.be URL'sinden canonical
    watch URL uretir; scraping veya player control yapmaz.
  - `filesystem.open_folder`, sadece user home altindaki mevcut klasorleri acar;
    relative path'leri home altinda cozer, `home`/`desktop`/`documents`/
    `downloads` alias'larini destekler, dosya veya home disi path reddeder.
  - `whatsapp.message`, `draft_message` icin manuel draft bilgisi uretir ve
    `send_message` icin gercek gonderimi disabled tutar; Atlas onay istemez.
  - `powershell.disabled`, HIGH risk disabled adapter siniri olarak kalir;
    `command_id` ve structured `arguments` schema alanlari gelecekteki explicit
    allowlist stratejisi icin tanimlandi, ancak execution yoktur.
  - `screen.placeholder`, passive action'lari MEDIUM, control action'lari HIGH
    risk olarak modeller; gercek screenshot/OCR/click/type/hotkey yoktur.
- Tool schema, dynamic risk level, ToolResult data ve failure davranislari
  deterministic fake tests ile kapsandi.
- Phase 6 safety/audit/confirmation UI tamamlandi:
  - `AuditLogger`, `AuditEvent`, `LoggingAuditSink`, `JsonlAuditSink` ve
    `InMemoryAuditSink` ile `atlas.audit.v1` JSON audit event formati tanimlandi.
  - `mask_sensitive_data`, API key/token/secret/password benzeri alanlari ve
    metin icindeki `sk-...`, `Bearer ...`, `token=...` benzeri degerleri
    maskeler.
  - `message`, `text`, `body`, `content` ve `command` alanlari audit/result
    serilestirmesinde preview + length + truncated formatina cevrilir.
  - URL query icindeki content ve secret parametreleri maskelenir.
  - `ToolResult.to_dict()` default olarak safe/masked result uretir.
  - `ToolRegistry` ve `ToolBridge`, tool args/result/error eventlerini masked
    sekilde log/audit sinirina verir.
  - `ConfirmationManager`, pending/approved/cancelled/timed_out lifecycle'ini
    legacy/fake adapter sinirinda deterministic tutar; runtime policy artik
    HIGH risk tool cagrilarini pending'e almaz.
  - `HeadlessConfirmationUI` ve derinlestirilmis `TrayApp`, pending
    confirmation view model state'ini tutar; gercek tray/window dependency'si
    eklenmedi.
  - HIGH risk tool cagrilari artik onay istemeden dogrudan calisir; audit ve
    masking davranisi korunur.
  - WhatsApp draft result'i mesajli URL dondurmez; preview/length ve
    `draft_url_contains_message=false` stratejisi kullanir.
  - Audit ve legacy confirmation testleri fake sink, fake clock/id ve fake tool ile
    gercek API, cihaz veya desktop automation gerektirmeden calisir.
- Phase 7 memory ve kisisellestirme tamamlandi:
  - `SQLiteStore`, `schema_migrations` tablosu ve `PRAGMA user_version=1`
    kullanan idempotent migration stratejisine tasindi.
  - Legacy `preferences(key, value)` ve `command_history(id, command,
    created_at)` tablolarina eksik kolonlari veri kaybetmeden ekleyen migration
    davranisi eklendi.
  - Yeni memory tablolari: `memory_settings`, genisletilmis `preferences`,
    genisletilmis `command_history` ve `conversation_summaries`.
  - `AtlasMemory`, config enable ve store enable durumunu birlikte degerlendiren
    effective memory status siniri olarak eklendi.
  - Config'e `ATLAS_MEMORY_ENABLED`, `ATLAS_MEMORY_PATH`,
    `ATLAS_MEMORY_RECORD_COMMAND_HISTORY` ve
    `ATLAS_MEMORY_RECORD_CONVERSATION_SUMMARIES` eklendi.
  - Preference yazimi allowlist ile sinirlandi:
    `preferred_language`, `response_style`, `user_name`, `timezone`,
    `accessibility_notes`, `favorite_apps`, `favorite_websites`.
  - Preference degerleri Realtime instructions icine sadece guvenli
    kisisellestirme context'i olarak eklenir; safety, audit, confirmation veya
    tool restriction davranisini gevsetmez.
  - Secret benzeri preference key/value'lari reddedilir; command ve summary
    metinleri `sanitize_text` ile store'a yazilir.
  - Orchestrator user text ve Realtime transcript kayitlarini command history'ye
    yazar; session kapanirken API kullanmadan deterministic conversation summary
    kaydeder.
  - `memory.manage` tool'u status/view, allowlist'li preference yazma,
    preference/history/summary delete-clear, delete_all ve enable/disable
    action'larini ekledi.
  - Memory view result'lari full free-text yerine preview + length + truncated
    formatini kullanir.
  - Memory delete/clear/disable HIGH risk olarak loglanir ve artik onay
    istemeden store'a uygulanir; set_preference ve enable MEDIUM risk olarak
    loglanir.
  - `HeadlessMemoryUI`, Phase 8 tray/settings UI icin memory view,
    enable/disable ve delete event state sozlesmesini ekledi.
  - Phase 7 tests migration, write/read/delete/disable, audit masking,
    personalized instructions ve orchestrator persistence davranislarini fake
    transport/audio/SQLite ile dogrular.
- Phase 8 tray UI ve ayarlar baslatildi:
  - `atlas_settings.json` icin secrets icermeyen persisted settings katmani
    eklendi; `.gitignore` altindadir.
  - Config precedence karari: process env > persisted settings JSON > `.env` >
    default degerler. `OPENAI_API_KEY` settings JSON'dan okunmaz.
  - `ATLAS_SETTINGS_PATH`, `ATLAS_DIAGNOSTIC_EXPORT_PATH`,
    `ATLAS_DIAGNOSTIC_MAX_FILES`, `ATLAS_DIAGNOSTIC_MAX_FILE_BYTES` ve
    `ATLAS_DIAGNOSTIC_MAX_TOTAL_BYTES` config degerleri eklendi.
  - `SettingsController` ve `HeadlessSettingsUI`, model, wake word provider,
    audio device, memory ve diagnostic limit ayarlarini
    validate edip persisted settings store'a yazabiliyor.
  - `StatusModel`, `TrayIndicator`, quick action view modeli ve `TrayApp`
    lifecycle binding ile headless tray state sozlesmesi genisletildi.
  - `AtlasLifecycle.add_state_listener(...)`, UI state'in lifecycle
    degisimlerini deterministic olarak izlemesini saglar.
  - `DiagnosticExporter`, `atlas.diagnostics.v1` JSON bundle formatinda
    bounded ve masked log/status/settings export sozlesmesini ekledi.
  - Gercek Windows tray/window adapter karari `pystray` + `pywebview` olarak
    kayda alindi; iki kutuphane de henuz default dependency degil ve
    `atlas/ui/shell.py` altinda lazy/opsiyonel adapter sinirinda tutuluyor.
  - `HeadlessDesktopShellAdapter`, mevcut headless `TrayApp` sozlesmesini
    bozmadan status/settings/diagnostic result state'ini deterministic kaydeder.
  - `atlas/audio/devices.py`, `AudioDeviceEnumerator`,
    `HeadlessAudioDeviceEnumerator` ve lazy `SoundDeviceAudioDeviceEnumerator`
    ile settings UI icin input/output device catalog sozlesmesini ekledi.
  - `SettingsViewModel`, audio input/output device listesi ve enumeration error
    alanlarini tasir; testler fake catalog ile gercek cihaz gerektirmez.
  - Diagnostic export UX icin export package konumu, timestamp'li bundle dosya
    adi ve audit/extra log kaynak listesi plan modeli eklendi.
  - Phase 8 testleri gercek API, cihaz, tray/window dependency'si veya desktop
    automation gerektirmeden temp dosya ve fake clock ile calisir.
- Phase 8 Windows shell adapter ilk davranislari eklendi:
  - `pystray` ve `pywebview`, `desktop` optional dependency grubuna alindi;
    default dependency degildir.
  - `OptionalWindowsDesktopShellAdapter`, lazy import ve injected fake module
    siniriyle pystray icon/menu olusturur, status/title/menu senkronizasyonu
    yapar ve quick action callback'lerini iletir.
  - Settings ve diagnostic result icin pywebview window siniri eklendi; ayni
    tur window tekrar tekrar acilmaz, mevcut window HTML'i guncellenir.
  - Diagnostic result, tray notification sinirina da yansitilir.
  - `SettingsShellLayout` ve HTML render siniri; general, devices,
    memory_privacy, safety ve diagnostics sekmelerini uretir.
- `TrayApp.handle_quick_action(...)` ve `export_diagnostics(...)`, diagnostic
  quick action'ini runtime status, settings view ve audit/extra log kaynaklari
  ile bounded/masked bundle export akisine baglamaya basladi.
- Optional real shell adapteri app bootstrap/config/CLI secimine baglandi:
  default backend `headless`, opsiyonel backend `pystray_pywebview`;
  `ATLAS_DESKTOP_SHELL_BACKEND`, `ATLAS_DESKTOP_SHELL_FALLBACK_TO_HEADLESS`,
  `--shell-backend` ve `--no-shell-fallback` sinirlari eklendi.
- Dependency eksiginde real shell secimi default olarak kontrollu headless
  fallback'e duser; acik hata istenirse fallback kapatilabilir.
- Pywebview settings penceresi `SettingsController.save(...)` callback
  sinirina baglandi; save callback persisted settings JSON'a yazar ve
  `OPENAI_API_KEY` settings JSON'dan okunmaz.
- Memory privacy UI aksiyonlari ilk callback sinirina tasindi: view LOW risk
  olarak calisir, delete/disable gibi HIGH risk action'lar `memory.manage`
  uzerinden onay istemeden store'a uygulanir.
- Diagnostic export result modeli kaynak sayisi, included source id'leri ve
  missing source id'leriyle genisledi; pywebview result HTML'i bu bilgiyi
  gosterir.
- Memory privacy view action sonucu pywebview result/detail penceresine
  yansitilir; snapshot icinde status, preference, command history ve summary
  preview'lari kullaniciya gosterilebilir hale geldi.
- Memory delete/disable/delete_all gibi HIGH risk UI action'lari onay istemeden
  SQLite store'a uygulanir; fake pywebview testleri bunu disable ve delete_all
  akislariyla dogrular.
- Pywebview confirmation penceresi legacy adapter sinirinda kalir; product
  runtime artik pending confirmation uretmez.
- Shutdown quick action onay istemeden gercek lifecycle shutdown callback'ini
  calistirir ve lifecycle `shutting_down` durumuna gecer.
- Diagnostic export result modeli truncated source id'leri ve source-level
  included/missing/truncated/byte detaylariyla genisledi; result HTML'i export
  path, package location ve source detaylarini tablo olarak gosterir.
- Pywebview confirmation penceresinin coklu pending liste davranisi legacy fake
  testlerle korunur, ancak normal tool/UI aksiyonlari artik bu pencereyi acmaz.
- Memory privacy result/detail penceresi success ve failed durumlarini daha
  acik status/banner metniyle gosterir; onay pending state'i runtime'dan
  kaldirilmistir.
- Diagnostic result penceresi source summary, included/missing/truncated grup
  bilgisi ve okunur source status metinleriyle genisledi; export path, package
  location, source table ve bounded/masked bundle davranisi korundu.
- Optional real shell start/status/settings/memory/diagnostics smoke sozlesmesi
  fake pystray/webview testleriyle tek deterministik akista dogrulandi.
- Settings shell save sonucu artik kaydedilen alanlari ve validation hatalarini
  daha net result/detail metinleriyle gosterir; memory action butonlari ve
  diagnostics limit alanlari daha okunur hale getirildi.
- Memory privacy result/detail snapshot listeleri preference, command history ve
  summary tablolarina ayrildi; bos listeler acik empty state metinleriyle
  gosterilir.
- Diagnostic result penceresi basari/hata banner'i, source summary/table ve
  source status siniflariyla okunabilirligi koruyarak final polish aldi.
- Secret/unsupported settings alanlari, ozellikle `OPENAI_API_KEY`, settings
  save callback sinirinda reddedilmeye devam eder ve settings JSON'a yazilmaz.
- Audio config degerleri `.env.example` ve `AtlasConfig` icine eklendi:
  sample rate, channel count, sample width, frame duration, buffer frames,
  input/output device ve fake mode.
- Gercek Windows audio dependency karari `sounddevice` olarak verildi ve
  `pyproject.toml` icine eklendi.
- Tool sistemi `BaseTool`, `ToolRegistry`, `ToolResult` ve Realtime schema
  uretimi ile hazirlandi.
- Mevcut tool'lar: `app.launch`, `browser.open_url`, `youtube.search`,
  `filesystem.open_folder`, `whatsapp.message`, `powershell.disabled`,
  `screen.placeholder`, `memory.manage`.
- Safety modeli `LOW`, `MEDIUM`, `HIGH` risk seviyeleri uzerinden calisiyor.
- HIGH risk islemler pending confirmation UI/manager onayi beklemeden dogrudan
  calisiyor; `confirm_high_risk` legacy/no-op config sinirinda kaldi.
- Memory tarafinda SQLite store, preferences, command history ve conversation
  summary uygulama akisina baglandi.
- UI tarafinda tray/status, settings, diagnostics, legacy headless confirmation
  ve memory placeholderlari var.
- Testler tool registry, risk policy, app launcher, browser, wake word ve
  Realtime fake transport/client/event/tool-call davranislarini kapsiyor.
- Paket klasoru ve butun importlar eski paket adindan `atlas` adina tasindi.
- Phase 17 release hardening tamamlandi:
  - `atlas.packaging.paths`, dev/source modda `Path.cwd()` davranisini korur;
    frozen modda `.env`, settings, memory, log/audit ve diagnostics pathlerini
    `%LOCALAPPDATA%\Atlas` altina cozer.
  - `ATLAS_USER_DATA_DIR` user-data kokunu, `ATLAS_ENV_FILE` yalnizca `.env`
    dosyasini override eder.
  - Startup shortcut `StartupShortcutSpec` ile target, args ve working
    directory sozlesmesini tasir; `overwrite=False` idempotenttir.
  - Release smoke config load, safe defaults, path kararlarini, desktop
    fallback'i, optional wake/speech fallback'i, API key yokken startup'i ve
    no-secret persistence/export kontrollerini fake-first dogrular.
- Phase 18 local telemetry/product metrics tamamlandi:
  - `atlas/app/telemetry.py`, `atlas.telemetry.v1` JSONL event store'u ekler;
    eventler bounded kalir, secret degerleri maskelenir ve metin/komut benzeri
    alanlar preview + length formatina cevrilir.
  - Config ve settings UI alanlari eklendi:
    `ATLAS_TELEMETRY_ENABLED`, `ATLAS_TELEMETRY_PATH`,
    `ATLAS_TELEMETRY_MAX_EVENTS`, `ATLAS_TELEMETRY_MAX_FILE_BYTES`.
  - Runtime path resolution telemetry dosyasini da user-data kokune cozer.
  - Conversation orchestration latency/reconnect/transport eventlerini,
    confirmation manager pending/approved/cancelled/timed_out eventlerini ve
    global crash reporter crash eventlerini local metrics store'a yazabilir.
  - `DiagnosticExporter`, raw telemetry JSONL yerine masked summary ekler:
    event count, event type counts, crash count, reconnect count,
    confirmation count ve P95 latency metricleri.
  - Telemetry disabled ise yeni event yazilmaz; release smoke telemetry path,
    masking, disabled davranis ve diagnostics summary sinirlarini dogrular.
- Phase 19 release candidate QA/readiness tamamlandi:
  - `atlas/packaging/readiness.py`, release adayini fake-first kontrol eden
    rapor katmani ekler. Durumlar `PASS`, `WARN`, `FAIL` ve `MANUAL` olarak
    ayrilir.
  - `python -m atlas.app.main --release-readiness`, gercek Realtime network'u
    acmadan, audio stream baslatmadan, desktop shell launch etmeden ve Startup
    shortcut mutate etmeden config/path/secret/realtime/audio/wake-word/
    desktop/startup/diagnostics/telemetry durumunu raporlar.
  - Settings JSON icinde API-key benzeri veya unsupported secret field varsa
    readiness hard fail verir; output API key degerini yazmaz.
  - `docs/phase19_release_candidate_qa.md`, real Windows tray/window, audio,
    wake-word, Realtime voice, push-to-talk, Startup shortcut, diagnostics ve
    telemetry manuel QA checklist'ini toplar.
  - Phase 19 testleri, readiness komutunun fake-first kaldigini, real Realtime
    key yokken fail verdigini, real audio probesuz manual gate oldugunu ve
    secret degerlerini output'a yazmadigini dogrular.
- Phase 20 real Windows QA kayit/handoff tamamlandi:
  - `docs/phase20_real_windows_qa_results.md`, Phase 19 runbook sonucunu
    source/frozen automated gate ve manual tray/audio/wake-word/Realtime/PTT/
    Startup/diagnostics/telemetry bolumleriyle kaydetmek icin eklendi.
  - `docs/v1_release_checklist.md`, v1.0 release gate, known issues ve handoff
    kararlarini tek checklist'te toplar.
  - Gercek API key, real audio device, desktop dependency ve Startup mutation
    otomasyona alinmadi; sadece explicit manual QA adimi olarak belgelendi.
  - `atlas/tests/test_phase20_release_docs.py`, QA artifact'lerinin manual
    gate'leri ve fake-first guvenlik notlarini tasidigini dogrular.
  - Frozen exe no-key/mock wake/fake audio safe mode'da acildiginda artik
    console'da first-run setup hint'i yazar; bu modun neden sesli cevap
    vermedigini kullaniciya soyler.
  - Windows Speech recognizer eksikse wake provider mock'a duser ve gercek
    wake-word duyamaz. Canli Realtime voice QA icin wake-word bypass eden
    `--live-realtime-now` CLI modu eklendi.
  - Real audio playback kesilmelerini azaltmak icin assistant cevap verirken
    mikrofon input'u gecici pause edilir, `speech_started` echo olarak ignore
    edilir ve `response.done` sonrasinda tahmini local playback drain bitince
    input resume olur. Server VAD auto-interrupt kapatildi; gercek interrupt
    karari echo-aware client orchestration'da verilir. Speaker output queue
    kapasitesi 500 chunk'a cikarildi.
- Phase 21 wake-word/UI/control plan hazirlandi:
  - `docs/phase21_wake_word_ui_control_plan.md`, yeni aktif urun yonunu
    tanimlar: idle durumda local wake-word-first, `hey atlas` ile bounded
    Realtime session, full realtime olmayan varsayilan davranis, modern ana
    asistan UI'i, UI icinde acilip kapanabilen bas-konus ve kontrollu
    browser/desktop uygulama aksiyonlari.
  - Browser ve desktop kontrol hedefi guvenlik katmanlarina bolundu: mevcut
    launch/open/search tool'lari korunur, 21E ile typed controlled browser/app
    action tool'lari eklendi, daha derin app-specific semantic adapters future
    kapsama birakildi; raw click/type/hotkey Phase 22'de active-window scoped,
    audit'li ve onaysiz typed adapter olarak baslatildi.
  - Phase 20 QA artifact'leri release kaniti olarak kalir; aktif sonraki
    feature roadmap Phase 21'dir.
  - `atlas/tests/test_phase21_plan_docs.py`, Phase 21 planinin kullanici
    isteklerini tasidigini ve ana handoff dosyalarindan linklendigini dogrular.
- Phase 21B wake-word-first runtime hardening tamamlandi:
  - `ATLAS_REALTIME_PRECONNECT` default'u false yapildi; normal runtime
    otomatik preconnect'i sadece explicit manual voice mode/debug sinirinda
    degerlendirir. `wake_word` ve PTT urun modlari idle durumda Realtime
    connect/network acmaz.
  - `ATLAS_REALTIME_WAKE_SESSION_IDLE_TIMEOUT_SECONDS` eklendi; wake-word ile
    baslayan aktif Realtime session idle timeout'a ulasinca kapanir,
    lifecycle tekrar `listening` olur ve wake listener yeniden baslar.
  - Aktif wake session sirasinda ikinci wake event'i yeni session baslatmaz.
  - PTT response tamamlaninca veya PTT cancel olunca audio ve Realtime session
    kapanir; idle PTT modunda full Realtime baglantisi acik kalmaz.
  - Recoverable Realtime transport error session'i kapatir, wake listening'e
    doner ve son hata status/log/diagnostics yuzeyinde gorunur kalir.
  - `--live-realtime-now` manual QA/debug bypass olarak korundu; product
    default wake-word-first kalir.
  - `atlas/tests/test_phase21b_wake_word_runtime.py`, no-idle-preconnect,
    wake timeout/listening'e donus, active wake guard ve recoverable error
    akislarini fake-first dogrular.
- Phase 21C modern ana asistan UI tamamlandi:
  - `atlas/ui/assistant.py`, current state'i idle/listening/active/speaking/
    error/sleeping olarak okunur hale getirir ve PTT button state'ini
    disabled/idle/listening/responding/error olarak view modelde tasir.
  - Ana pencere connection state, wake-word setup/fallback, model preset,
    voice mode, recent activity feed, son tool/action sonucu, last error,
    retry/recovery ve diagnostics/settings/memory shortcut'larini tek yuzeyde
    toplar.
  - Model ve voice mode secimleri existing `SettingsController` uzerinden
    secrets yazmadan persisted settings'e gider; `OPENAI_API_KEY` settings
    JSON'a yazilmaz.
  - Optional pywebview callback'leri fake module/adapter sinirinda testlidir;
    real desktop automation unit testlere girmez.
  - UI retry/recovery, `wake_word` veya PTT urun modlarinda idle Realtime
    preconnect acmaz; sadece manual/debug preconnect siniri korunur.
- Phase 21D push-to-talk product UX tamamlandi:
  - Ana assistant view voice mode secimini `Wake word`, `PTT hold`,
    `PTT toggle` ve `Manual` olarak net gosterir; secimler
    `SettingsController` uzerinden non-secret persisted settings'e yazilir.
  - Hold modunda pointer down capture baslatir, pointer up input turn'u commit
    edip response akisina gecer; pointer capture ile kayip release daha
    deterministik yakalanir.
  - Toggle modunda click callback'i ilk basista capture, ikinci basista
    commit/response akisini tetikler; gereksiz release callback'i
    gonderilmez.
  - Wake-word ve manual modlarda PTT button disabled/off state gosterir;
    manual mod debug/manual sinirinda kalir ve product idle preconnect'e
    donusmez.
  - PTT cancel/reset fake-first UI callback'i eklendi; listening/responding/
    error durumlarinda session bounded sekilde kapanip idle state'e doner.
  - PTT state listener ana assistant view'i headless/fake shell icinde
    senkron tutar; response error PTT error status'una ve activity feed error
    kaydina yansir.
  - Runtime settings save listener'i, voice mode/model degisikliklerini calisan
    orchestrator, Realtime client, wake listener ve PTT controller config'ine
    uygular; 21B no-idle-preconnect davranisi korunur.
- Phase 21E controlled browser/app actions tamamlandi:
  - `atlas/tools/controlled_actions.py`, `browser.controlled_action` ve
    `app.controlled_action` tool'larini ekler.
  - Browser action `open_url`, `search_web`, `search_youtube` typed schema'si
    ile default browser veya Chrome/Edge/Firefox/Brave hedeflerine gider;
    URL'ler `http`/`https` validation policy'sinden gecer.
  - App action `open_app` icin controlled whitelist uygular;
    `open_vscode_project` sadece mevcut directory olan workspace/home altindaki
    proje klasorlerini fake-first launcher sinirinda acar.
  - `atlas/tests/test_phase21e_controlled_actions.py`, schema, fake browser
    launcher, app whitelist ve VS Code path policy davranisini real desktop
    automation olmadan dogrular.

## Bilinen Eksikler

- Gercek OpenAI Realtime WebSocket adapter'i var; default dev modda gercek
  network'e baglanmaz.
- Gercek mikrofon ve speaker adapter sinirlari orchestration'a baglanabilir,
  ancak default fake mode'dur; testler gercek cihaz gerektirmez.
- Barge-in/interrupt orchestration fake-first ve recovery sinirinda mevcut;
  gercek audio cihazlariyla live QA halen manual kalir.
- Offline wake word adapter siniri var, ancak repo'ya gomulu `Hey Atlas` model
  dosyasi yok; gercek kullanim icin custom ONNX model path gerekir.
- Gercek Windows tray/window adapterinin opsiyonel davranislari bootstrap
  secimine baglandi; yine de default shell headless kalir ve desktop
  dependency'leri default kuruluma alinmadi.
- Tool'larin tehlikeli bolumleri guvenlik nedeniyle disabled durumda:
  WhatsApp send ve arbitrary PowerShell execution gercek calismaz. Legacy
  `screen.placeholder` hala gercek screenshot/OCR yapmaz. Yeni `screen.observe`
  screen context acik ve paused degilken fake provider uzerinden masked aktif
  pencere/text ozeti dondurur; kapali veya paused modda provider cagirmaz.
  Yeni `ui.inspect` fake UIA/OCR scene ve candidate search dondurur. Real
  capture, real UIA/OCR adapterleri ve agentic action loop sonraki dilimlerde
  kalir.
- Memory store uygulama akisina, settings/memory privacy callback sinirina ve
  pywebview result/detail gorunumune baglandi.
- Paketleme `--onedir` olarak build/smoke/readiness edilebilir durumdadir; son
  kullanici makinesinde real tray/audio/realtime/wake-word/startup QA halen
  manuel release adimidir.
- Local telemetry Atlas'in calisma kalitesini olcmeye yarar; tek basina real
  audio, API key, wake model veya desktop dependency eksiklerini gidermez.
- Phase 20 dokumanlari real QA sonucunu kaydetmek icin hazirdir; manual
  bolumlerdeki `Pending` alanlari gercek hedef makine uzerinde doldurulmadan
  v1.0 release karari verilmemelidir.
- Frozen exe `%LOCALAPPDATA%\Atlas\.env` yokken safe defaults ile calisir ve
  sesli cevap vermez; real voice icin rotated local API key, real Realtime,
  real audio ve real wake provider ayarlari gerekir.
- Windows Speech recognizer hedef makinede kurulu olmayabilir; bu durumda
  `windows_speech` provider mock fallback'e duser. Workaround:
  `--live-realtime-now`, Vosk model path veya openWakeWord model path.
- Echo cancellation olmayan hoparlor/mikrofon duzenlerinde Atlas'in kendi sesi
  server VAD tarafindan user speech gibi algilanabilir. Phase 20 echo guard,
  playback drain bekleme ve client-controlled interrupt bu kesilmeyi azaltir;
  kulaklik veya echo-canceling mikrofon yine onerilir.
- Kullanici hedefi artik Phase 21 kapsaminda net: Atlas varsayilan olarak
  `hey atlas` wake word ile uyanmali, idle durumda full Realtime kalmamali,
  modern ana UI ve tercih edilebilir bas-konus sunmali, browser ve bilgisayar
  uygulamalari icinde spesifik ama whitelisted/typed islemler yapabilmelidir.
  Wake-word-first runtime kismi Phase 21B ile, modern ana UI kismi Phase 21C
  ile ve product PTT UX kismi Phase 21D ile tamamlandi; controlled
  browser/app action dilimi Phase 21E ile, ilk computer/app source slice'i
  Phase 22 ile tamamlandi. Yeni aktif hedef Phase 23+ ile Atlas'in canli ekran
  baglamini anlayip app-specific tool olmayan durumlarda da AI/vision fallback
  ile islem yapabilmesidir.

## Dogrulama Komutlari

```powershell
python -m ruff format .
python -m ruff check .
python -m pytest -q
python -m atlas.app.main --release-smoke
python -m atlas.app.main --release-readiness
python scripts/build.py
dist\atlas-assistant\atlas-assistant.exe --release-smoke
dist\atlas-assistant\atlas-assistant.exe --release-readiness
```

Phase 21 plan hazirligi kapsaminda degisen/eklenen ana dosyalar:

- `docs/phase21_wake_word_ui_control_plan.md` (yeni)
- `atlas/tests/test_phase21_plan_docs.py` (yeni)
- `README.md`
- `CurrentState.md`
- `AtlasPerfectAssistantTracer.md`
- `FullAtlasImplementationPlan.md`
- `AtlasPlanTracer.md`
- `docs/v1_release_checklist.md`

Phase 21B kapsaminda degisen/eklenen ana dosyalar:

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

Phase 21C kapsaminda degisen/eklenen ana dosyalar:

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

Phase 21D kapsaminda degisen/eklenen ana dosyalar:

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

Phase 23+ planlama kapsaminda degisen/eklenen ana dosyalar:

- `docs/phase23_live_screen_agentic_app_control_plan.md` (yeni)
- `README.md`
- `CurrentState.md`
- `AtlasPerfectAssistantTracer.md`
- `FullAtlasImplementationPlan.md`
- `AtlasPlanTracer.md`
- `docs/v1_release_checklist.md`

Phase 23 live screen context foundation ilk source slice kapsaminda
degisen/eklenen ana dosyalar:

- `atlas/vision/__init__.py` (yeni)
- `atlas/vision/models.py` (yeni)
- `atlas/vision/screen_capture.py` (yeni)
- `atlas/vision/window_context.py` (yeni)
- `atlas/vision/ocr.py` (yeni)
- `atlas/vision/context.py` (yeni)
- `atlas/tools/screen_observe.py` (yeni)
- `atlas/app/config.py`
- `atlas/app/main.py`
- `atlas/tests/test_phase23_live_screen_context.py` (yeni)
- `.env.example`
- `README.md`
- `CurrentState.md`
- `AtlasPerfectAssistantTracer.md`
- `FullAtlasImplementationPlan.md`
- `AtlasPlanTracer.md`

Phase 23 live screen context foundation ikinci source slice kapsaminda
degisen ana dosyalar:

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
degisen/eklenen ana dosyalar:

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
degisen ana dosyalar:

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
degisen/eklenen ana dosyalar:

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

Phase 26 common app packs ilk fake-first source slice kapsaminda degisen/eklenen
ana dosyalar:

- `atlas/agent/app_packs.py` (yeni)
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

Phase 20 kapsaminda degisen/eklenen ana dosyalar:

- `docs/phase20_real_windows_qa_results.md` (yeni)
- `docs/v1_release_checklist.md` (yeni)
- `atlas/tests/test_phase20_release_docs.py` (yeni)
- `docs/phase19_release_candidate_qa.md`
- `README.md`
- `CurrentState.md`
- `AtlasPerfectAssistantTracer.md`
- `FullAtlasImplementationPlan.md`
- `AtlasPlanTracer.md`

Phase 19 kapsaminda degisen/eklenen ana dosyalar:

- `atlas/packaging/readiness.py` (yeni)
- `atlas/app/main.py`
- `atlas/tests/test_phase19_release_candidate_qa.py` (yeni)
- `docs/phase19_release_candidate_qa.md` (yeni)
- `README.md`
- `CurrentState.md`
- `AtlasPerfectAssistantTracer.md`
- `FullAtlasImplementationPlan.md`
- `AtlasPlanTracer.md`

Phase 9 kapsaminda degisen/eklenen ana dosyalar:

- `atlas/packaging/__init__.py` (yeni)
- `atlas/packaging/paths.py` (yeni)
- `atlas/packaging/startup.py` (yeni)
- `atlas/packaging/smoke.py` (yeni)
- `atlas/app/main.py`
- `atlas.spec` (yeni)
- `scripts/build.py` (yeni)
- `atlas/tests/test_phase9_packaging.py` (yeni)
- `.gitignore`
- `FullAtlasImplementationPlan.md`
- `CurrentState.md`
- `AtlasPlanTracer.md`

Phase 8 kapsaminda degisen ana dosyalar:

- `atlas/app/config.py`
- `atlas/app/main.py`
- `atlas/app/settings.py`
- `atlas/app/lifecycle.py`
- `atlas/audio/devices.py`
- `atlas/ui/shell.py`
- `atlas/ui/status.py`
- `atlas/ui/settings.py`
- `atlas/ui/diagnostics.py`
- `atlas/ui/tray.py`
- `pyproject.toml`
- `atlas/tests/test_phase8_tray_settings.py`
- `.env.example`
- `.gitignore`
- `README.md`
- `CurrentState.md`
- `FullAtlasImplementationPlan.md`
- `AtlasPlanTracer.md`

Phase 7 kapsaminda degisen ana dosyalar:

- `atlas/memory/sqlite_store.py`
- `atlas/memory/service.py`
- `atlas/memory/preferences.py`
- `atlas/memory/command_history.py`
- `atlas/memory/conversation_summary.py`
- `atlas/memory/personalization.py`
- `atlas/tools/memory.py`
- `atlas/app/config.py`
- `atlas/app/main.py`
- `atlas/app/orchestration.py`
- `atlas/realtime/client.py`
- `atlas/ui/memory.py`
- `atlas/ui/tray.py`
- `atlas/ui/status.py`
- `atlas/tests/test_phase7_memory.py`
- `atlas/tests/test_config_model.py`
- `.env.example`
- `README.md`
- `CurrentState.md`
- `FullAtlasImplementationPlan.md`
- `AtlasPlanTracer.md`

Phase 6 kapsaminda degisen ana dosyalar:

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

Onceki Phase 5 kapsaminda degisen ana dosyalar:

- `atlas/tools/app_launcher.py`
- `atlas/tools/browser.py`
- `atlas/tools/youtube.py`
- `atlas/tools/filesystem.py`
- `atlas/tools/whatsapp.py`
- `atlas/tools/powershell.py`
- `atlas/tools/screen.py`
- `atlas/tests/test_app_launcher.py`
- `atlas/tests/test_browser_tool.py`
- `atlas/tests/test_phase5_tools.py`
- `README.md`
- `CurrentState.md`
- `FullAtlasImplementationPlan.md`
- `AtlasPlanTracer.md`

Onceki Phase 4 kapsaminda degisen ana dosyalar:

- `atlas/app/orchestration.py`
- `atlas/app/main.py`
- `atlas/app/lifecycle.py`
- `atlas/realtime/client.py`
- `atlas/audio/wake_word.py`
- `atlas/tests/test_conversation_orchestration.py`
- `README.md`
- `CurrentState.md`
- `FullAtlasImplementationPlan.md`
- `AtlasPlanTracer.md`

Onceki Phase 3 ana dosyalari:

- `atlas/audio/wake_word.py`
- `atlas/app/config.py`
- `.env.example`
- `pyproject.toml`
- `README.md`
- `CurrentState.md`
- `FullAtlasImplementationPlan.md`
- `AtlasPlanTracer.md`
- `atlas/tests/test_wake_word.py`
- `atlas/tests/test_config_wake_word.py`

## Son Dogrulama

2026-05-20 tarihinde Phase 26 common app packs ilk fake-first source slice'i
tamamlandiktan sonra:

- `python -m py_compile atlas/agent/app_packs.py atlas/agent/action_loop.py atlas/tools/agentic_action.py atlas/tests/test_phase26_common_app_packs.py`
  basarili oldu.
- `python -m pytest atlas/tests/test_phase25_agentic_action_loop.py atlas/tests/test_phase26_common_app_packs.py -q`
  basarili oldu; 13 test gecti.
- `python -m ruff check .` basarili oldu.
- `python -m pytest atlas/tests/test_phase24_uia_ocr_screen_scene.py atlas/tests/test_phase25_agentic_action_loop.py atlas/tests/test_phase26_common_app_packs.py`
  basarili oldu; 23 test gecti.
- `python -m pytest atlas/tests/test_phase24_uia_ocr_screen_scene.py -q`
  onceki Phase 24 odakli dogrulamanin parcasi olarak korunur.
- `python -m pytest atlas/tests/test_phase23_live_screen_context.py -q`
  onceki Phase 23 odakli dogrulamanin parcasi olarak korunur.
- `python -m pytest atlas/tests/test_phase23_live_screen_context.py atlas/tests/test_phase24_uia_ocr_screen_scene.py -q`
  basarili oldu; 17 test gecti.
- `python -m pytest atlas/tests/test_phase25_agentic_action_loop.py atlas/tests/test_phase23_live_screen_context.py atlas/tests/test_phase24_uia_ocr_screen_scene.py atlas/tests/test_phase23_live_screen_agentic_plan_docs.py -q`
  basarili oldu; 28 test gecti.
- `python -m pytest -q` basarili oldu; 299 test gecti.

## Kesin Sonraki Asama

Phase 26 common app packs ilk fake-first source slice'i baslatildi. Siradaki
net asama, bu pack sozlesmesini File Explorer, VS Code ve YouTube/web media
fixture'lariyla genisletmek; app-specific state modellerini workflow memory'ye
hazir hale getirmek ve structured stop/recovery payload'larini daha genis
benchmark akislariyla dogrulamaktir. Phase 23/24 screen context ve UI inspect
guvenlik sinirlari korunur; real API/audio/desktop/screen mutation adimlari
explicit manual QA kapsaminda kalir.
