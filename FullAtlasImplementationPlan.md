# FullAtlasImplementationPlan

Son guncelleme: 2026-05-20 (Phase 26B File Explorer/VS Code/web media fake-first slice)

Bu dosya Atlas'in tam uygulama planidir. Her yeni sohbette `CurrentState.md`
ve `AtlasPlanTracer.md` ile birlikte okunmalidir.

Phase 17 notu: Phase 9 altindaki bundle-root user file karari tarihsel
kalmistir. Guncel release karari frozen modda `.env`, settings, memory, log,
audit, telemetry ve diagnostics pathlerinin bundle/repo yerine
`%LOCALAPPDATA%\Atlas` user-data kokune cozulmesidir. Dev/source modda
`Path.cwd()` davranisi korunur.

## Urun Hedefi

Atlas; Windows'ta calisan, `Hey Atlas` ile uyanan, OpenAI Realtime uzerinden
sesli konusan, yerel bilgisayar islemlerini guvenli tool'larla yapan ve
kullanici tercihlerini hatirlayan masaustu asistanidir. Uzun vadeli hedefte
Atlas, canli ekran baglamini izinli sekilde okuyabilen, sik kullanilan Windows
uygulamalarinda hazir tool olmasa bile UI Automation, OCR ve vision-guided
observe-act-observe dongusuyle kullanici hedefini tamamlayabilen guclu bir
kisisel bilgisayar asistani olacaktir.

## Temel Ilkeler

- Once guvenli adapter sinirlari, sonra gercek entegrasyon.
- High risk islemler typed allowlist, audit ve masking sinirlariyla calisir;
  product runtime kullanicidan onay istemez.
- Mikrofon, hoparlor, ekran, dosya sistemi ve shell islemleri test edilebilir
  protokoller arkasinda tutulur.
- Lokal gelistirme ve CI mikrofon, ses cihazi veya gercek API zorunlulugu
  olmadan calisabilmelidir.
- Her asama sonunda test ve tracer guncellenmelidir.
- Screen/vision tabanli kontrol, kullaniciya gorunur ve durdurulabilir
  olmalidir; kalici ekran kaydi varsayilan olmamali, diagnostics bounded ve
  masked kalmalidir.

## Phase 0 - Isimlendirme ve Mimari Iskelet

Durum: Tamamlandi.

Kapsam:

- Eski asistan isimlendirmesini Atlas'a tasima.
- `atlas` paket klasoru, `AtlasConfig`, `AtlasLifecycle`, `AtlasState`.
- Varsayilan wake word: `hey atlas`.
- Env prefix: `ATLAS_`.
- Mock wake word provider ve lifecycle testleri.
- Tool registry, safety policy, confirmation manager ve placeholder tool'lar.
- Proje takip dosyalari: `CurrentState.md`,
  `FullAtlasImplementationPlan.md`, `AtlasPlanTracer.md`.

Kabul kriteri:

- Kodda eski asistan adinin hicbir izi kalmamalidir.
- `python -m atlas.app.main --mock-trigger` mock wake word akisiyla active
  state'e gecmelidir.
- Testler gecmelidir.

## Phase 1 - OpenAI Realtime Client Connection

Durum: Tamamlandi.

Kapsam:

- Resmi ve guncel OpenAI Realtime dokumantasyonunu kontrol et.
- Gerekli bagimlilikleri `pyproject.toml` icine ekle.
- `RealtimeClient.connect()` icinde gercek session connection akisini kur.
- Auth, model, instructions ve tool schema gonderimini destekle.
- Server eventlerini normalize edip `RealtimeEvent` veya typed event yapisina
  tasiyan adapter ekle.
- Tool call eventlerini `ToolBridge` uzerinden calistir.
- Baglanti kopmasi, reconnect, graceful close ve timeout davranislarini tanimla.
- API anahtari yoksa skeleton/mock modda kalma davranisini koru.
- Unit testlerde gercek network yerine fake transport kullan.

Kabul kriteri:

- API key yokken uygulama crash etmez.
- Fake transport ile session create, instruction send, event receive ve tool call
  akislari test edilir.
- Realtime client tool schemasini registry'den alir.
- Sleep/shutdown niyetleri lifecycle ile uyumlu kapanis akisina hazir olur.

Tamamlanan ciktilar:

- `RealtimeTransport`, `WebSocketRealtimeTransport`, `FakeRealtimeTransport`
  ve `RealtimeClient` eklendi.
- Session state modeli disconnected/connecting/connected/configured/closing/
  closed/error durumlarini destekleyecek sekilde genisletildi.
- `session.update` builder instructions, text output modality, `tool_choice`
  ve tool schema gonderimi sagliyor.
- Realtime event normalizer known/unknown/error/tool-call eventlerini toleransli
  isliyor.
- Tool call eventleri `ToolBridge` uzerinden calisip `function_call_output`
  result eventine donusuyor.
- `websocket-client` dependency'si sync WebSocket adapter icin eklendi.
- `--connect-realtime` CLI flag'i eklendi; default smoke akis mock/dev modda
  kalir.
- 33 test geciyor.

## Phase 2 - Ses Giris/Cikis Pipeline'i

Durum: Tamamlandi.

Kapsam:

- Windows mikrofon capture adapter'i ekle.
- Speaker/audio output adapter'i ekle.
- Realtime'a audio frame gonderme ve gelen audio'yu oynatma akislarini kur.
- Device selection, sample rate, buffer size ve backpressure davranislarini
  ayarla.
- Konusma kesme/barge-in davranisini planla.
- Lokal testler icin fake microphone ve fake speaker kullan.

Kabul kriteri:

- Fake audio ile input/output pipeline test edilir.
- Gercek cihaz yokken testler calisir.
- Audio pipeline Realtime client'tan ayrik adapter sinirinda kalir.

Tamamlanan ciktilar:

- `AudioFrame` metadata modeli eklendi: bytes, sample rate, channel count,
  sample width ve timestamp.
- `MicrophoneInput` ve `SpeakerOutput` protokolleri `start`, `stop`,
  frame read/write ve `is_running` sinirlariyla tanimlandi.
- `FakeMicrophoneInput` queued frame okuma ile deterministic test adapteri
  sagliyor.
- `FakeSpeakerOutput` yazilan frameleri kaydediyor ve cihaz gerektirmiyor.
- Gercek Windows audio karari `sounddevice` olarak verildi; adapterler
  `SoundDeviceMicrophoneInput` ve `SoundDeviceSpeakerOutput` icinde lazy import
  ile tutuluyor.
- `AudioPipeline`, mikrofon frame'ini Base64 encoded
  `input_audio_buffer.append` event'ine cevirip `send_event` sozlesmesini
  saglayan Realtime client/transport'a gonderebiliyor.
- Gelen `response.output_audio.delta` eventleri Base64 decode edilip
  `SpeakerOutput` tarafina `AudioFrame` olarak yaziliyor; legacy
  `response.audio.delta` toleransli destekleniyor.
- Unknown/unsupported audio eventler crash ettirmeden ignore ediliyor.
- Config'e `ATLAS_AUDIO_SAMPLE_RATE`, `ATLAS_AUDIO_CHANNELS`,
  `ATLAS_AUDIO_SAMPLE_WIDTH`, `ATLAS_AUDIO_FRAME_DURATION_MS`,
  `ATLAS_AUDIO_BUFFER_FRAMES`, `ATLAS_AUDIO_INPUT_DEVICE`,
  `ATLAS_AUDIO_OUTPUT_DEVICE` ve `ATLAS_AUDIO_FAKE_MODE` eklendi.
- README, audio mimarisi, fake adapter amaci, `sounddevice` karari ve Phase 3
  sonraki asama bilgisiyle guncellendi.
- 45 test geciyor.

## Phase 3 - Gercek Wake Word Provider

Durum: Tamamlandi.

Kapsam:

- Offline wake word provider secimini netlestir.
- `Hey Atlas` modeli veya phrase tabanli algilama stratejisini belirle.
- `OptionalOpenWakeWordProvider` skeletonunu gercek inference pipeline'ina bagla.
- Confidence threshold, cooldown ve phrase normalization davranisini koru.
- Wake word dinleme ile active session baslatma akislarini entegre et.

Kabul kriteri:

- Mock provider testleri korunur.
- Gercek provider yoksa mock fallback calisir.
- `Hey Atlas` algilandiginda lifecycle `active` state'e gecer.

Tamamlanan ciktilar:

- Offline provider karari `openWakeWord` olarak verildi.
- openWakeWord default dependency yapilmadi; `wake-word` optional dependency
  grubu icine alindi.
- Windows uyumlulugu icin varsayilan inference framework `onnx` olarak
  belirlendi.
- `OptionalOpenWakeWordProvider`, lazy import yapan gercek adapter sinirina
  donusturuldu.
- Gercek provider, custom model path gerektirir; `Hey Atlas` modeli repo'ya
  gomulmez ve testte indirilmez.
- Adapter 16 kHz mono 16-bit PCM fake/real microphone frame'lerini
  `Model.predict(...)` sinirina verir.
- `FallbackWakeWordProvider`, paket/model/cihaz baslatma hatasinda mock provider
  fallback'ini korur.
- Config'e `ATLAS_WAKE_WORD_MODEL_PATH`,
  `ATLAS_WAKE_WORD_INFERENCE_FRAMEWORK` ve
  `ATLAS_WAKE_WORD_ALLOW_MOCK_FALLBACK` eklendi.
- Mevcut `ATLAS_WAKE_WORD`, `ATLAS_WAKE_WORD_PROVIDER`,
  `ATLAS_WAKE_WORD_CONFIDENCE_THRESHOLD` ve cooldown davranisi korundu.
- Fake microphone ve fake model factory ile deterministic wake word testleri
  eklendi.
- Gercek mikrofon, gercek model dosyasi ve gercek audio cihazi testlerde
  gerekmez.

## Phase 4 - Conversation Orchestration

Durum: Tamamlandi.

Kapsam:

- Wake word -> Realtime session -> tool calls -> sleep/idle state akislarini
  tek orchestration katmaninda birlestir.
- User text/audio, assistant text/audio ve tool result eventlerini kaydet.
- `uyku moduna gec` komutu session'i kapatip wake word dinlemeyi surdurur.
- `kendini kapat` komutu uygulamayi temiz kapatir.
- Error state ve retry stratejisi ekle.

Kabul kriteri:

- Lifecycle state transition testleri genisletilir.
- Session kapanis ve yeniden uyanma akislari deterministik test edilir.

Tamamlanan ciktilar:

- `AtlasConversationOrchestrator` eklendi ve wake word listener, Realtime
  client, audio pipeline ve lifecycle tek katmanda koordine edildi.
- Wake word event'i aktif konusma baslatir; lifecycle `active` olur, wake
  listener aktif session boyunca durur, Realtime session acilir ve audio
  pipeline baslar.
- `pump_audio_once()` fake/real mikrofon frame'ini Realtime
  `input_audio_buffer.append` event'ine gonderir.
- Realtime eventleri orchestrator uzerinden islenir; assistant audio output
  fake/real speaker adapterine yazilir.
- Tool call eventleri `ToolBridge` uzerinden calisir, Realtime
  `function_call_output` tool result eventleri olarak gonderilir ve
  orchestrator history icinde kaydedilir.
- User text/audio, assistant text/audio, Realtime event, tool result, sleep,
  shutdown ve error kayitlari in-memory conversation history olarak tutulur.
- `uyku moduna gec` aktif session'i kapatir, audio pipeline'i durdurur, wake
  word cooldown'unu sifirlar ve `listening` state'ine geri doner; Turkce
  karakterli varyant da normalize edilir.
- `kendini kapat` aktif session'i, audio pipeline'i ve wake listener'i temiz
  kapatir; lifecycle `shutting_down` olur ve sonraki wake word tetikleri
  calismaz.
- Deterministic fake tests wake word -> Realtime session, audio input/output,
  tool result, sleep yeniden dinleme ve shutdown kapanis senaryolarini kapsar.
- `python -m atlas.app.main --mock-trigger` regression akisi wake word'den fake
  Realtime/audio orchestration bootstrap'ina kadar korunur.

## Phase 5 - Tool Implementasyonlarini Derinlestirme

Durum: Tamamlandi.

Kapsam:

- `app.launch`: Windows app discovery ve whitelist genisletme.
- `browser.open_url`: default browser ile acma, URL validation ve audit log.
- `youtube.search`: arama ve oynatma akislarini netlestirme.
- `filesystem.open_folder`: safe path policy ve user home sinirlari.
- `whatsapp.message`: draft/send ayrimi ve HIGH risk disabled send siniri.
- `powershell.disabled`: explicit allowlist stratejisini adapter
  sinirinda planlama; bu phase'te gercek execution eklememe.
- `screen.placeholder`: screenshot, OCR ve kontrollu UI automation planini
  adapter arkasina alma; bu phase'te gercek screen control eklememe.

Kabul kriteri:

- Her tool icin risk seviyesi ve schema testleri vardir.
- HIGH risk tool onay istemeden calisir; audit/masking davranisi korunur.
- Destructive filesystem ve shell operasyonlari default kapali kalir.

Tamamlanan ciktilar:

- `app.launch`, whitelist kapsaminda Chrome, Edge, Firefox, Brave, VS Code,
  Spotify, Steam, Discord ve VLC alias'larini destekleyecek sekilde genisledi.
- App launcher, PATH ve Windows App Paths registry discovery sinirini ekledi;
  discovery bulunamazsa whitelist fallback komutunu kullanir, whitelist disi app
  taleplerini calistirmadan reddeder.
- `browser.open_url`, default browser opener sinirinda kalir ve sadece
  validated absolute `http`/`https` URL'leri acar; credentials, `file:` scheme,
  whitespace/control karakter ve host'suz URL'ler deterministic hata doner.
- `youtube.search`, `search` ve `play_video` action'larini ayirdi. Search
  results URL'si uretilir; playback akisi sadece valid video id veya YouTube/
  youtu.be URL'sinden canonical watch URL acar. Ilk sonucu secme, scraping veya
  player control yoktur.
- `filesystem.open_folder`, user-home-only safe path policy ile gerceklesti:
  relative path'ler home altina cozulur, `home`/`desktop`/`documents`/
  `downloads` alias'lari desteklenir, dosya, olmayan klasor ve home disi path
  reddedilir.
- `whatsapp.message`, `draft_message` icin manuel draft bilgisi ve draft URL'si
  uretir; `send_message` HIGH risk olarak onay istemeden disabled result doner.
  Gercek WhatsApp gonderimi yoktur.
- `powershell.disabled`, HIGH risk disabled adapter siniri olarak saglamlastirildi;
  `command_id` ve structured `arguments` schema alanlari var, ancak enabled
  command id listesi bostur ve execution yapilmaz.
- `screen.placeholder`, passive action'lari MEDIUM, control action'lari HIGH risk
  olarak modeller; gercek screenshot/OCR/click/type/hotkey calistirmaz.
- Deterministic fake tests tool schema, dynamic risk level, ToolResult data,
  validation failure, direct HIGH risk execution ve disabled tool
  davranislarini kapsar.

## Phase 6 - Safety, Audit ve Confirmation UI

Durum: Tamamlandi.

Kapsam:

- Pending confirmations icin tray veya desktop UI ekle.
- Audit log formatini tanimla.
- Tool argumanlari icin hassas veri maskeleme ekle.
- User consent ve iptal akislarini dogrudan UI'a bagla.

Kabul kriteri:

- Confirmation UI olmadan HIGH risk islem calismaz.
- Audit log testleri deterministic olur.

Tamamlanan ciktilar:

- `atlas.audit.v1` JSON audit event formati tanimlandi:
  `schema_version`, `event_id`, `timestamp_utc`, `event_type`, `severity`,
  `tool_name`, `risk_level`, `confirmation_id`, `call_id`, `outcome`, `data`
  ve `error`.
- `AuditLogger`, default logging sink, opsiyonel JSONL sink ve deterministic
  testler icin `InMemoryAuditSink` eklendi.
- `mask_sensitive_data`, API key/token/secret/password/authorization/cookie
  alanlarini ve metin icindeki OpenAI key, bearer token ve secret assignment
  patternlerini maskeler.
- Tool args/result/error eventleri audit ve Realtime result serilestirmesinde
  safe hale getirildi; WhatsApp/message/text/command benzeri kullanici icerigi
  preview + length + truncated olarak tutulur.
- `ToolResult.to_dict()` default safe/masked payload uretir.
- `ConfirmationManager`, pending/approved/cancelled/timed_out lifecycle'ini
  explicit `ConfirmationDecision` ve timeout kontrolleriyle deterministik hale
  getirdi.
- `HeadlessConfirmationUI` ve minimal `TrayApp` confirmation state sozlesmesi
  eklendi; gercek Windows tray/window kutuphanesi eklenmedi.
- `ToolBridge`, HIGH risk tool cagrilarini pending confirmation olmadan
  calistirmiyor; approve/cancel/timeout resultleri deterministic.
- WhatsApp draft flow mesajli URL dondurmeyecek sekilde guncellendi;
  `message_preview`, `message_length` ve `draft_url_contains_message=false`
  kullaniliyor.
- `ATLAS_CONFIRMATION_TIMEOUT_SECONDS` ve `ATLAS_AUDIT_LOG_PATH` config
  degerleri eklendi.
- Fake tests confirmation UI state, masked audit payload, approve/cancel/timeout
  ve masked Realtime tool result eventlerini kapsar; gercek API, mikrofon,
  speaker, wake word modeli veya desktop automation gerekmez.

## Phase 7 - Memory ve Kisisellestirme

Durum: Tamamlandi.

Kapsam:

- SQLite schema migration stratejisi ekle.
- Preferences akisini uygulama config ve assistant davranisina bagla.
- Command history ve conversation summary kaydi ekle.
- Kullaniciya hafizayi gosterme, silme ve devre disi birakma kontrolleri ekle.

Kabul kriteri:

- Memory yazma/okuma testleri var.
- Kullanici silme istegi kalici store'da uygulanir.

Tamamlanan ciktilar:

- `SQLiteStore`, `schema_migrations` tablosu ve `PRAGMA user_version=1` ile
  explicit/idempotent migration stratejisine tasindi.
- Legacy `preferences(key, value)` ve `command_history(id, command, created_at)`
  tablolari veri kaybetmeden Phase 7 kolonlarina migrate edilir.
- Yeni store tablolari: `memory_settings`, genisletilmis `preferences`,
  genisletilmis `command_history` ve `conversation_summaries`.
- Config'e `ATLAS_MEMORY_ENABLED`, `ATLAS_MEMORY_PATH`,
  `ATLAS_MEMORY_RECORD_COMMAND_HISTORY` ve
  `ATLAS_MEMORY_RECORD_CONVERSATION_SUMMARIES` eklendi.
- `AtlasMemory`, config enable + persisted store enable degerlerinden effective
  memory status hesaplar; disable yazmalari durdurur ama mevcut store'u silmez.
- Preference akisi allowlist ile sinirli tutuldu:
  `preferred_language`, `response_style`, `user_name`, `timezone`,
  `accessibility_notes`, `favorite_apps`, `favorite_websites`.
- Stored preferences Realtime instructions icine guvenli personalization context'i
  olarak eklenir; safety, audit ve tool restriction davranislari
  degismez.
- Orchestrator, user text ve Realtime transcriptlerini command history'ye yazar;
  session kapanisinda API kullanmadan deterministic conversation summary
  kaydeder.
- `memory.manage` tool'u status/view, set_preference, delete/clear, delete_all
  ve enable/disable action'larini ekledi.
- Memory view result'lari preview + length + truncated formatini kullanir.
- Memory delete/clear/disable HIGH risk olarak audit'lenir ve onay istemeden
  uygulanir; set_preference ve enable MEDIUM risk olarak loglanir.
- `HeadlessMemoryUI`, Phase 8 tray/settings UI icin memory view,
  enable/disable ve delete event state sozlesmesini tutar.
- Deterministic fake tests SQLite migration, memory write/read/delete/disable,
  ToolBridge direct-run, audit masking, personalized Realtime instructions ve
  orchestrator persistence davranislarini dogrular.

## Phase 8 - Tray UI ve Ayarlar

Durum: Tamamlandi.

Kapsam:

- Windows tray icon, status indicator ve quick actions.
- Wake word listening, active session, sleeping ve error durumlari.
- Settings UI: model, provider, devices, memory ve diagnostic ayarlari.
- Log ve diagnostic export.

Kabul kriteri:

- UI state modeli lifecycle ile senkron kalir.
- Ayarlar restart sonrasi korunur.

Tamamlanan ilk ciktilar:

- Gercek Windows tray/window dependency'si eklenmeden `TrayApp`, `StatusModel`,
  `TrayIndicator` ve quick action view modeli genisletildi.
- `AtlasLifecycle.add_state_listener(...)`, headless tray state'inin lifecycle
  degisimleriyle deterministik senkron kalmasini saglar.
- `TrayApp.bind_lifecycle(...)`, wake word listening, active session, sleeping,
  shutting down ve orchestrator error bilgisini UI status modeline yansitir.
- `atlas_settings.json` icin secrets icermeyen persisted settings katmani
  eklendi. Config precedence karari: process env > persisted settings JSON >
  `.env` > default. `OPENAI_API_KEY` settings dosyasindan okunmaz.
- `SettingsController` ve `HeadlessSettingsUI`, model, wake word provider,
  audio input/output device, memory enable/history/summary ayarlari,
  diagnostic limitleri validate edip store'a yazar.
- `ATLAS_SETTINGS_PATH`, `ATLAS_DIAGNOSTIC_EXPORT_PATH`,
  `ATLAS_DIAGNOSTIC_MAX_FILES`, `ATLAS_DIAGNOSTIC_MAX_FILE_BYTES` ve
  `ATLAS_DIAGNOSTIC_MAX_TOTAL_BYTES` config degerleri eklendi.
- `DiagnosticExporter`, `atlas.diagnostics.v1` JSON bundle formatinda bounded
  ve masked log/status/settings export sozlesmesini ekledi.
- Phase 8 fake tests settings persistence, tray lifecycle sync, quick actions ve
  bounded diagnostic export davranislarini gercek API/cihaz/tray dependency'si
  olmadan dogrular.

Devam dilimi ciktilari:

- Gercek tray/window kutuphane karari `pystray` + `pywebview` olarak verildi:
  `pystray` tray icon/menu, `pywebview` settings/memory/diagnostics window icin
  secildi. Bu kutuphaneler henuz default dependency degil; karar
  `atlas/ui/shell.py` icinde lazy/opsiyonel adapter siniri olarak kayitlidir.
- `HeadlessDesktopShellAdapter`, `TrayApp` state'ini desktop shell sozlesmesine
  yansitir ve tests icin status/settings/diagnostic result olaylarini kaydeder.
- Settings UI icin audio device enumeration siniri eklendi:
  `AudioDeviceEnumerator`, `HeadlessAudioDeviceEnumerator` ve lazy
  `SoundDeviceAudioDeviceEnumerator`. Settings view input/output device catalog
  ve enumeration error bilgisini tasir.
- Diagnostic UX icin `DiagnosticExportPlan`, `DiagnosticLogSource`,
  `build_diagnostic_export_plan(...)` ve audit/extra log source discovery
  eklendi. Bundle konumu timestamp'li `atlas-diagnostics-...json` path'iyle
  planlanir.
- `pystray` ve `pywebview`, `desktop` optional dependency grubu olarak
  tanimlandi; default dependency listesi degismedi.
- `OptionalWindowsDesktopShellAdapter`, injected fake module test siniri ve
  lazy import ile pystray icon/menu olusturma, status title/menu sync ve quick
  action callback iletme davranisi kazandi.
- Pywebview settings ve diagnostics result window davranisi eklendi; her window
  turu icin tek acik window siniri korunur ve tekrar cagri mevcut HTML'i
  gunceller.
- Settings shell layout'u `general`, `devices`, `memory_privacy`, `safety` ve
  `diagnostics` tab'leriyle modellendi; device selection ve memory privacy
  kontrolleri HTML render sinirina tasindi.
- `TrayApp.handle_quick_action(...)` ve `export_diagnostics(...)`, export
  diagnostics quick action'ini runtime `StatusModel`, `SettingsViewModel` ve
  audit/extra log source planindan masked/bounded bundle uretimine baglamaya
  basladi.
- App bootstrap/config/CLI siniri real shell backend secimini destekler:
  default `headless`, opsiyonel `pystray_pywebview`; secim
  `ATLAS_DESKTOP_SHELL_BACKEND`, persisted settings JSON veya
  `--shell-backend` ile yapilir.
- `ATLAS_DESKTOP_SHELL_FALLBACK_TO_HEADLESS` ve `--no-shell-fallback`,
  dependency eksiginde kontrollu headless fallback ile acik hata davranisi
  arasinda secim yapar.
- Pywebview settings window `js_api.save_settings(...)` callback'i
  `SettingsController.save(...)` sinirina baglandi ve non-secret persisted
  settings JSON'a yazar; `OPENAI_API_KEY` settings JSON'dan okunmaz.
- Memory privacy UI icin `js_api.memory_action(...)` callback siniri eklendi.
  LOW risk view action'i calisir; delete/disable gibi HIGH risk action'lar
  `memory.manage` tool'u uzerinden onay istemeden SQLite store'a uygulanir.
- Diagnostic export result, source count, included source id ve missing source
  id bilgilerini tasir; pywebview diagnostics result HTML'i bu runtime source
  bilgisini gosterir.
- Memory privacy view action'i pywebview result/detail penceresine baglandi;
  snapshot status, preferences, command history ve summary preview'lari ayri
  result yuzeyinde gosterilir.
- Memory disable/delete_all gibi HIGH risk UI action'lari onay istemeden store
  mutasyonu yapar.
- Pywebview confirmation penceresi legacy adapter sinirinda korunur; product
  runtime pending HIGH risk action uretmez.
- Shutdown quick action onay istemeden lifecycle shutdown calistirir ve
  `shutting_down` durumuna senkron gecer.
- Diagnostic export result UX'i source-level included/missing/truncated/byte
  detaylari ve truncated source id listesiyle genisledi; bounded/masked bundle
  davranisi korunur.
- Phase 8 testleri, real desktop automation calistirmadan fake pystray/webview
  module'leriyle real adapter davranisini dogrular.
- Pywebview confirmation penceresinin coklu pending liste davranisi legacy fake
  testlerle korunur; normal runtime bu pencereyi acmaz.
- Memory privacy result/detail penceresi success ve failed durumlarini
  banner/status metniyle daha okunur gosterir.
- Diagnostic result penceresi source summary, included/missing/truncated kaynak
  gruplari ve okunur source status metinleriyle genisledi; export path, package
  location ve source table bilgileri korunur.
- Optional adapter start/status/settings/memory/diagnostics smoke
  sozlesmesi fake pystray/webview module'leriyle tek deterministik test akisi
  altinda dogrulandi.
- Final shell polish ile settings save callback sonucu kaydedilen alanlari veya
  validation hatalarini acik result/detail payload'i olarak doner; settings
  HTML'i bu sonucu okunur status paneline yansitir.
- Memory privacy action butonlari ve diagnostics limit alanlari daha okunur hale
  getirildi; secret/unsupported settings alanlari, `OPENAI_API_KEY` dahil,
  reddedilmeye devam eder.
- Memory privacy result/detail snapshot listeleri ham JSON yerine preference,
  command history ve conversation summary tablolarina ayrildi; bos listeler
  acik empty state metinleriyle gosterilir.
- Diagnostic result HTML'i basari/hata banner'i, source summary/table ve
  source-level status siniflariyla okunabilirlik polish'i aldi; bounded/masked
  bundle davranisi korunur.
- Phase 8 smoke sozlesmesi fake pystray/webview module'leriyle
  start/status/settings/memory/diagnostics akisini deterministik
  tutar ve gercek desktop automation calistirmaz.

Kapanis notu:

- Phase 8 test-safe real shell ergonomisi kapatildi. Phase 9'a gecmeden once
  korunacak sinirlar: default headless backend, optional/lazy `desktop`
  dependency, HIGH risk direct-run, audit masking, memory privacy ve settings
  precedence kararlari.

## Phase 9 - Windows Paketleme ve Startup

Durum: Tamamlandi.

Kapsam:

- PyInstaller veya uygun paketleme stratejisini sec.
- Windows startup shortcut veya scheduled task akisini ekle.
- `.env`/settings dosyasi konumunu netlestir.
- Release build ve local dev modlarini ayir.

Kabul kriteri:

- Temiz Windows ortaminda kurulum adimlari dokumante edilir.
- Paketlenmis uygulama mock modda acilir.

Kararlar:

- Paketleme aracı: **PyInstaller --onedir** secildi. Gerekceler:
  - Python ekosisteminde en yaygin, en cok test edilmis Windows freezer.
  - `--onedir` modu tek .exe yerine klasor bazli bundle uretir; bu sayede
    `.env`, `atlas_settings.json`, `atlas_memory.sqlite3` ve `diagnostics/`
    kullanici dosyalari bundle root'ta tutulabilir.
  - Opsiyonel dependency'ler (pystray, pywebview, openwakeword, vosk)
    spec `excludes` listesinde tutulur; temel bundle onlari icermez.
  - Yeni dependency eklenmedi; `pyinstaller` yalnizca build-time gereklidir.
  - Alternatifler (`cx_Freeze`, `Nuitka`, `briefcase`) daha az kullanilan
    veya daha yavaş derleme sureleri nedeniyle elendi.

- Startup stratejisi: **Startup folder shortcut** secildi. Gerekceler:
  - Yonetici yetkisi gerektirmez (standard user ile calisir).
  - Kullanıcı `shell:startup` ile kolayca bulup kaldirabilir.
  - Task Scheduler'a kiyasla `schtasks.exe` veya COM bağımlılığı yok.
  - Shortcut olusturma COM (WScript.Shell) veya PowerShell fallback ile
    yapılır; `pywin32` zorunlu dependency olmaz.
  - Dezavantaj: yalnizca interaktif logon'da calisir; crash sonrasi
    otomatik restart yok — ancak Atlas zaten temiz hata logluyor.

- `.env` ve `atlas_settings.json` konum davranisi:
  - Dev modda: `Path.cwd()` bazli (mevcut davranis korunur).
  - Frozen (paketlenmis) modda: `sys.executable` parent dizini bazli;
    `.env`, `atlas_settings.json`, `atlas_memory.sqlite3` ve `diagnostics/`
    bundle root icinde tutulur.
  - `ATLAS_ENV_FILE` env override'i ile kullanici isterse farkli .env
    konumu verebilir.
  - `OPENAI_API_KEY` yine settings JSON'dan okunmaz; yalnizca `.env` veya
    process env ile verilir.

Tamamlanan ilk ciktilar:

- `atlas/packaging/` subpackage olusturuldu: `paths.py`, `startup.py`,
  `smoke.py`.
- `atlas/packaging/paths.py`, `is_frozen()`, `bundle_root()`,
  `resolve_user_data_path()` ve `env_file_path()` ile dev/frozen mod
  farkini soyutlar.
- `atlas/packaging/startup.py`, `install_startup_shortcut()`,
  `remove_startup_shortcut()` ve `is_startup_enabled()` ile Windows
  Startup klasorune .lnk shortcut yonetimi saglar; COM + PowerShell
  fallback stratejisi kullanir.
- `atlas/packaging/smoke.py`, `run_release_smoke()` fonksiyonu ile
  paketlenmis bundle icinde config, lifecycle, tool registry, memory,
  shell, wake word mock trigger ve startup path resolution akislarini
  gercek API/audio/desktop dependency'si olmadan dogrular.
- `--release-smoke` CLI flag'i `main.py`'a eklendi; calistirildığinda
  full bootstrap oncesi smoke test yapar ve exit code 0 (basarili) veya
  2 (basarisiz) ile cikar.
- `atlas.spec` PyInstaller spec dosyası olusturuldu; tum atlas
  subpackage'leri hiddenimports olarak tanimlandi, opsiyonel heavy
  dependency'ler excludes listesinde tutuldu, `.env.example` data
  olarak bundle'a dahil edildi.
- `scripts/build.py` build orkestrasyonu: ruff format check -> ruff lint
  -> pytest -> PyInstaller bundle -> opsiyonel release smoke.
- Frozen modda `main()`, `.env` dosyasini bundle root'tan yuklemek icin
  `env_file_path()` kullanir.
- Phase 9 testleri (`test_phase9_packaging.py`): bundle root resolution,
  user-data path, startup shortcut yonetimi, release smoke ve
  `--release-smoke` CLI flag davranislarini deterministik dogrular.
- README'ye paketleme, startup, release smoke ve bundle layout dokumantasyonu
  eklendi.
- Ilk gercek PyInstaller build basarili; bundle boyutu ~59 MB, exe ~5.2 MB.
- `dist/atlas-assistant/atlas-assistant.exe --release-smoke` frozen bundle
  uzerinde basarili oldu.
- 124 test basarili (108 mevcut + 16 yeni Phase 9).

## Phase 10 - QA, Observability ve Stabilizasyon

Kapsam:

- Unit, integration ve smoke testleri genislet.
- Structured logging ve hata raporlama.
- Long-running session stabilite testleri.
- Permission, privacy ve recovery senaryolari.

Kabul kriteri:

- Kritik akislarda test coverage vardir.
- Kullaniciya zarar verebilecek tool davranislari default guvenli kalir.
- README ve plan/tracer dosyalari guncel tutulur.

## Phase 18 - Local Telemetry ve Product Metrics

Durum: Tamamlandi.

Kapsam:

- Local metrics store veya bounded JSONL.
- P95 latency, crash count, reconnect count, confirmation count.
- Diagnostics export icine masked metric summary.
- Kullanici tarafindan kapatilabilir telemetry setting.

Tamamlanan ciktilar:

- `atlas/app/telemetry.py`, `atlas.telemetry.v1` JSONL event store ve summary
  katmanini ekledi; event count/file size bounded kalir.
- Metric payload'lari secret masking ve user text/command preview stratejisini
  kullanir; raw tam metin veya API key yazilmaz.
- Config/settings/env alanlari: `ATLAS_TELEMETRY_ENABLED`,
  `ATLAS_TELEMETRY_PATH`, `ATLAS_TELEMETRY_MAX_EVENTS`,
  `ATLAS_TELEMETRY_MAX_FILE_BYTES`.
- Orchestration latency/reconnect/transport error, confirmation lifecycle ve
  global crash reporter eventleri local telemetry store'a baglanabilir.
- Diagnostic bundle raw telemetry dosyasini degil masked summary payload'ini
  icerir.
- Release smoke telemetry path, masking, P95 summary ve disabled davranisini
  fake-first dogrular.

## Phase 19 - Release Candidate QA ve Real Windows Setup Hardening

Durum: Tamamlandi.

Kapsam:

- Release adayinda real Windows makinede yapilacak tray/audio/realtime/
  wake-word/startup/diagnostics/telemetry kontrollerini manual runbook olarak
  netlestir.
- Full bootstrap, real network, audio stream, desktop shell launch veya Startup
  shortcut mutasyonu yapmayan fake-first readiness komutu ekle.
- API key/secret degerlerinin settings, diagnostics ve readiness output'una
  yazilmamasini koru.

Tamamlanan ciktilar:

- `atlas.packaging.readiness`, release adayini `PASS`, `WARN`, `FAIL` ve
  `MANUAL` durumlariyla raporlar.
- `python -m atlas.app.main --release-readiness`, config/path/secret boundary,
  realtime mode, live audio checklist, wake-word setup, desktop shell fallback,
  Startup shortcut spec, diagnostics plan ve telemetry durumunu kontrol eder.
- Readiness default config ile API key, real audio device, desktop dependency
  veya real OpenAI network gerektirmez.
- Real Realtime mode API key olmadan secilirse hard fail verir; settings JSON
  icinde API-key benzeri deger veya unsupported secret field gorurse fail eder
  ve secret'i output'a yazmaz.
- `docs/phase19_release_candidate_qa.md`, gercek Windows release adayinda
  uygulanacak manuel QA checklist'ini tanimlar.
- `atlas/tests/test_phase19_release_candidate_qa.py`, fake-first readiness,
  real-mode fail, secret-output korumasi ve CLI flag davranisini dogrular.

## Phase 20 - Real Windows QA Kaydi ve v1.0 Handoff

Durum: Tamamlandi.

Kapsam:

- Phase 19 runbook'unu isletecek release sahibinin sonuc kaydedebilmesi icin
  tracked, secret-safe QA artifact'i ekle.
- v1.0 release checklist, known issues ve handoff kararlarini tek dokumanda
  topla.
- Gercek API key, real audio device, desktop dependency veya Startup shortcut
  mutation gerektiren adimlari otomasyona alma; explicit manual checklist
  olarak birak.
- Readiness ve fake-first test sinirlarini bozmadan dokuman artifact'lerinin
  kayit formatini test et.

Tamamlanan ciktilar:

- `docs/phase20_real_windows_qa_results.md`, automated source/frozen gate
  sonucunu ve manual tray/window, audio, wake-word, Realtime/PTT, Startup,
  diagnostics/telemetry sonucunu kaydetmek icin eklendi.
- `docs/v1_release_checklist.md`, release gate tablosunu, known issues/handoff
  kararlarini ve release decision rubric'ini tanimlar.
- `docs/phase19_release_candidate_qa.md`, Phase 20 result artifact'i ve v1.0
  checklist'e baglandi.
- `atlas/tests/test_phase20_release_docs.py`, dokumanlarin required manual
  gate'leri, readiness kayit alanlarini ve fake-first/secret guvenligi notunu
  tasidigini dogrular.
- `atlas/app/main.py`, frozen/source runtime safe defaults ile acildiginda
  eksik API key, Realtime mock mode, mock wake word ve fake audio durumlarini
  kullaniciya console hint'i olarak yazar.
- `--live-realtime-now`, real wake-word provider kurulu olmadiginda bounded live
  Realtime voice conversation'i manual olarak baslatir.
- Real audio echo guard, assistant playback sirasinda mikrofon input'unu pause
  edip echo kaynakli `input_audio_buffer.speech_started` eventlerini ignore
  eder; `response.done` sonrasinda local playback drain bekler ve sonra input
  resume olur. Server VAD auto-interrupt kapali tutulur; interrupt karari
  echo-aware client orchestration'da verilir.

## Phase 21 - Wake-Word-First UI ve Kontrollu App/Browser Aksiyonlari

Durum: Devam ediyor; 21A plan reconciliation, 21B wake-word-first runtime
hardening, 21C modern ana asistan UI, 21D push-to-talk product UX ve 21E ilk
controlled browser/app action dilimi tamamlandi. Phase 22 controlled
computer/app action dilimi baslatildi.

Kapsam:

- Atlas idle durumdayken full Realtime API session acik kalmayacak; local
  wake-word listener `hey atlas` duyunca bounded Realtime conversation
  baslatacak ve session bitince tekrar wake-word listening'e donecek.
- 21B ile normal runtime preconnect default'u kapatildi:
  `ATLAS_REALTIME_PRECONNECT=false`. Wake-word ve PTT urun modlari idle
  durumda Realtime connect/network acmaz; preconnect ancak manual/debug
  sinirinda kullanilabilir.
- 21B ile `ATLAS_REALTIME_WAKE_SESSION_IDLE_TIMEOUT_SECONDS` eklendi; wake
  session idle timeout ile kapanir, sleep ve recoverable transport error
  sonrasinda wake listening'e donulur.
- PTT response tamamlandiginda veya PTT cancel edildiginde audio ve Realtime
  session kapanir; idle PTT tam Realtime session birakmaz.
- `--live-realtime-now` yalnizca manual QA/debug bypass olarak kalacak.
- 21C ile modern ana asistan penceresi gunluk kullanim yuzeyi oldu:
  connection ve wake-word state, model preset, voice mode, bas-konus button'u,
  activity feed, son tool/action sonucu, error/retry ve diagnostics action'i
  fake-first UI sozlesmesine baglandi.
- 21D ile bas-konus UI icinden wake word / PTT hold / PTT toggle / manual
  olarak secilebilir hale geldi; hold/toggle button davranisi ayrildi,
  cancel/reset callback'i eklendi, runtime settings sync'i calisan controller'a
  yansir ve wake-word lifecycle'iyle ayni state modelini kullanir.
- 21E ile browser ve desktop uygulama islemleri ilk controlled action
  katmanina baglandi: mevcut safe launch/open/search tool'lari korunur;
  `browser.controlled_action` typed `open_url`, `search_web` ve
  `search_youtube` akislarini default veya whitelisted browser hedeflerine
  yollar; `app.controlled_action` whitelist-only app launch ve VS Code'da
  workspace/home altindaki mevcut proje klasoru acma davranisini sunar. Raw
  click/type/hotkey Phase 22'de active-window scoped, typed ve audit'li adapter
  sinirinda onay istemeden baslatildi.

Plan artifact'i:

- `docs/phase21_wake_word_ui_control_plan.md`, Phase 21 product intent,
  non-goals, operating model, UI scope, browser/desktop action tiers, safety
  rules, 21A-21E breakdown, test strategy ve handoff notlarini tanimlar.
- `docs/v1_release_checklist.md`, Phase 21 product scope tamamlanmadan v1.0'in
  hazir sayilmamasi gerektigini release gate'e tasir.
- `atlas/tests/test_phase21_plan_docs.py`, Phase 21 planinin ana memory/handoff
  dosyalarindan linkli kalmasini ve kullanici kapsam maddelerini korur.
- `atlas/tests/test_phase21e_controlled_actions.py`, 21E typed schema,
  whitelist, fake browser/app launcher ve VS Code path policy sozlesmesini
  dogrular.
- `docs/phase22_controlled_computer_app_actions_plan.md`, sistem kontrolu,
  direct desktop automation ve app semantic action yol haritasini tanimlar.
- `atlas/tests/test_phase22_computer_app_control.py`, ses/Bluetooth, onaysiz
  desktop automation ve Chrome/WhatsApp/Spotify semantic action sozlesmesini
  fake-first dogrular.

Kabul sinirlari:

- Unit/integration testler fake-first kalir; real API, real audio, real desktop
  automation ve startup mutation manual QA disinda calismaz.
- Wake-word-first default, Realtime network'un idle durumda acilmadigini test
  eder.
- UI state tests, PTT hold/toggle/off davranisini ve wake-word ile
  cakismadigini dogrular.
- Tool/action genisletmeleri typed schema, safety policy ve fake adapter tests
  olmadan real desktop/browser mutation'a gecmez.

21B tamamlanan ciktilar:

- `atlas/app/main.py`, normal runtime otomatik preconnect kararini
  `manual` voice mode disinda false yapar ve runtime loop icinde wake session
  idle timeout kontrolunu calistirir.
- `atlas/app/orchestration.py`, wake session activity/timeout takibi,
  `SESSION_TIMEOUT` history kaydi, PTT response/cancel session close ve
  recoverable error sonrasi idle reconnect yapmadan wake listening'e donus
  davranisini tasir.
- `atlas/tests/test_phase21b_wake_word_runtime.py`, idle preconnect guard,
  wake -> active -> timeout -> listening, active wake duplicate guard ve
  recoverable error akisini fake-first dogrular.
- `test_phase12_push_to_talk.py` ve Phase 13 recovery testi, Phase 21B
  bounded-session kararina gore guncellendi.

21C tamamlanan ciktilar:

- `atlas/ui/assistant.py`, daily-use assistant view modelini current state,
  PTT button state, voice mode selector, model preset selector, activity feed,
  son tool/action result, recovery ve shortcut alanlariyla genisletti.
- `atlas/ui/shell.py` ve `atlas/ui/tray.py`, fake pywebview/headless
  sinirinda model/voice mode save, PTT callbacks, retry/recovery ve shortcut
  callbacks sozlesmesini tasir.
- `atlas/app/main.py`, assistant PTT callback'lerinden sonra status sync yapar
  ve UI retry/recovery'nin `wake_word`/PTT urun modlarinda Realtime preconnect
  acmasini engeller; preconnect sadece manual/debug sinirinda kalir.
- `atlas/tests/test_phase14_assistant_window.py`, headless/fake UI state,
  settings save, model/voice mode secimi, last action result ve no-idle
  preconnect retry davranisini dogrular.

21D tamamlanan ciktilar:

- `atlas/ui/assistant.py`, PTT interaction mode bilgisini view modelde tasir:
  wake-word/manual disabled, hold pointer capture, toggle click ve cancel/reset
  control'u HTML/API sinirinda ayrilir.
- `atlas/ui/shell.py`, `atlas/ui/tray.py` ve `atlas/app/main.py`, PTT
  down/up/cancel callback'lerini fake shell sinirinda iletir; state listener
  assistant view'i async PTT state degisimlerinde senkronlar.
- `atlas/app/main.py`, settings save listener'i ile voice mode/model
  degisikliklerini runtime config'e, orchestrator'a, Realtime client'a, wake
  listener'a ve PTT controller'a uygular; mode degisiminde wake listener ve PTT
  session cakismasi temizlenir.
- `atlas/app/orchestration.py` ve `atlas/app/push_to_talk.py`, PTT response
  error eventlerini PTT error state'i, `last_error` ve activity feed error
  kaydi olarak gorunur tutar; cancel session'i bounded sekilde kapatir.
- `atlas/app/control_plane.py`, daily-use voice mode labels'i `Wake word`,
  `PTT hold`, `PTT toggle`, `Manual` olarak netlestirir.
- `atlas/tests/test_phase12_push_to_talk.py` ve
  `atlas/tests/test_phase14_assistant_window.py`, hold/toggle/off/manual UI,
  cancel/recovery, error surfacing, settings persistence, runtime config update
  ve headless/fake pywebview callback sozlesmesini fake-first dogrular.

21E tamamlanan ciktilar:

- `atlas/tools/controlled_actions.py`, `browser.controlled_action` ve
  `app.controlled_action` tool'larini ekler. Browser action URL validation'i
  `BrowserTool` policy'sini yeniden kullanir; browser target whitelist'i
  `default`, `chrome`, `edge`, `firefox`, `brave` ile sinirlidir.
- `app.controlled_action`, `open_app` icin controlled whitelist uygular ve
  `open_vscode_project` icin proje yolunu mevcut directory + workspace/home
  kokleriyle sinirlar.
- `atlas/app/main.py` default registry'ye 21E tool'larini ekler; mevcut
  `app.launch`, `browser.open_url` ve `youtube.search` geriye donuk uyumlu
  kalir.
- `atlas/tests/test_phase21e_controlled_actions.py`, real browser/app acmadan
  schema, Chrome YouTube search, default URL validation, app whitelist, VS Code
  workspace open ve outside-root rejection davranisini dogrular.

22 ilk source slice ciktilari:

- `atlas/tools/system_control.py`, `system.control` tool'unu ekler: volume
  up/down/set/mute, Bluetooth settings/status ve onaysiz allowlisted Bluetooth
  on/off.
- `atlas/tools/desktop_automation.py`, `desktop.automation` tool'unu ekler:
  aktif pencere click/type/key/hotkey/close tab/window/media key aksiyonlari
  onay istemeden active-window scoped ve audit'li calisir.
- `atlas/tools/desktop_automation.py`, `app.desktop_action` tool'unu da
  tasir: Chrome tab/search/navigation, WhatsApp chat search/new chat ve Spotify
  media aksiyonlarini semantic hotkey/text/media adimlarina cevirir.
- Daha derin Chrome DOM/sekme state'i ve WhatsApp/Spotify element-level
  kontrolu future Chrome extension/DevTools ve Windows UI Automation
  adapterlerine birakildi.

## Phase 23+ - Live Screen ve Agentic App Control

Durum: Devam ediyor; Phase 23 live screen context foundation, Phase 24 UIA/OCR
element targeting confidence policy, Phase 25 agentic action loop foundation ve
Phase 26/26B common app packs fake-first source slice'lari tamamlandi.

Ayrintili plan artifact'i:

- `docs/phase23_live_screen_agentic_app_control_plan.md`

Amac:

- Atlas'in calisirken kullanici izniyle canli ekran baglami gorebilmesi.
- Aktif pencere, uygulama, UI elementleri, OCR metinleri ve accessibility
  tree'yi birlestirerek ekran durumunu anlayabilmesi.
- Hazir Spotify/WhatsApp/Chrome tool'u olmadiginda bile AI/vision muhakemesi
  ve controlled desktop action loop ile kullanici hedefini tamamlayabilmesi.
- Her adimi ekrani tekrar okuyarak verify eden, durdurulabilir ve bounded bir
  personal computer-use agent katmani kurmak.

Fazlar:

- Phase 23 Live Screen Context Foundation:
  - screen capture adapter contract'i,
  - foreground window metadata,
  - masked `screen.observe` tool'u,
  - screen context on/off UI indicator,
  - pause/resume control,
  - fake screenshot/window tests.
- Phase 24 UIA/OCR Element Targeting:
  - Windows UI Automation adapter contract'i,
  - OCR provider contract'i,
  - `ScreenScene` modeli,
  - `ui.inspect` tool'u,
  - confidence-based element finder.
- Phase 25 Vision-Guided Action Loop:
  - `TaskPlan` ve `ActionStep` modelleri,
  - `app.agentic_action` tool'u,
  - semantic tool -> app adapter -> UIA -> OCR/vision -> coordinate fallback
    karar sirasi,
  - observe-act-observe verify dongusu,
  - max step/duration, wrong-window, low-confidence ve cancel guard'lari.
- Phase 26 Common App Packs:
  - Spotify search/play ve playback verify ilk fake pack tamamlandi,
  - Chrome/Edge tab/search/page element flows ilk fake pack tamamlandi,
  - WhatsApp chat search/draft/read-visible-summary ilk fake pack tamamlandi,
  - File Explorer folder/search/open-visible-file fake pack tamamlandi,
  - VS Code project/file/terminal focus fake pack tamamlandi,
  - YouTube/web media search/video/media verify fake pack tamamlandi,
  - chat/media uygulamalari ve workflow memory entegrasyonu sirada.
- Phase 27 Workflow Memory:
  - app tercihleri,
  - favori playlist/klasor/contact alias'lari,
  - secret saklamayan routine modelleri.
- Phase 28 Reliability/Safety/Evaluation:
  - app automation benchmark,
  - sensitive-screen matrix,
  - multi-monitor ve DPI QA,
  - release artifact'leri.
- Phase 29 Production Hardening:
  - event-driven sampling,
  - model routing,
  - latency/CPU budget,
  - crash recovery.
- Phase 30 Powerful Personal Assistant Release:
  - gunluk bilgisayar islerinde verified, ekran-goruslu, tool-less fallback
    yapabilen Atlas release'i.

Kabul sinirlari:

- Unit testler gercek ekran, mouse, keyboard veya app mutation yapmaz.
- Screen context kullaniciya gorunur ve tek aksiyonla durdurulabilir olur.
- Full-screen recording varsayilan olarak tutulmaz; diagnostics masked kalir.
- Odeme, satin alma, dosya silme, mesaj gonderme, admin/system mutation ve
  gizli veri okuma explicit user intent ve policy gate disinda otomatik
  tamamlanmaz.
- Spotify ornegi referans acceptance flow'dur: Atlas, direct Spotify search
  tool'u olmasa bile ekrandaki search alanini bulur, sarki adini yazar, sonucu
  acar ve playback durumunu verify eder.

Tamamlanan source slice ciktilari:

- `atlas/vision` altinda fake-first screen context foundation kuruldu:
  active-window metadata modeli, bounds modeli, screenshot metadata modeli,
  masked text block modeli, fake screenshot provider, fake foreground window
  provider, fake visible text provider ve `ScreenContextObserver`.
- `screen.observe` tool'u default registry'ye eklendi. Screen context kapaliyken
  provider cagirmadan reddeder; acikken fake provider uzerinden active window
  summary, screenshot metadata ve masked visible text preview dondurur.
- Config adaylari eklendi:
  `ATLAS_SCREEN_CONTEXT_ENABLED`, `ATLAS_SCREEN_CAPTURE_PROVIDER`,
  `ATLAS_SCREEN_OBSERVE_INTERVAL_MS`, `ATLAS_SCREEN_MAX_FRAME_BYTES`,
  `ATLAS_SCREEN_MAX_TEXT_BLOCKS`, `ATLAS_SCREEN_MAX_METADATA_ITEMS`.
- Unit testler gercek ekran, mouse, klavye, API, audio veya app mutation
  kullanmadan disabled-mode, fake provider, masking, metadata-only screenshot
  ve registry schema davranisini dogrular.
- Settings persistence screen context alanlarini secret yazmadan baglar:
  `ATLAS_SCREEN_CONTEXT_ENABLED`, `ATLAS_SCREEN_CAPTURE_PROVIDER`,
  `ATLAS_SCREEN_OBSERVE_INTERVAL_MS` ve frame/text/metadata limitleri.
- Status, tray quick action modeli ve ana assistant UI screen context
  indicator'unu tasir: off/on/paused, disabled/running/paused, capture
  provider ve observe interval gorunur.
- Pause/resume runtime-only kontroldur. Paused modda `screen.observe` fake
  screenshot/window/text provider'larini cagirmadan durur; resume sonrasi
  config enabled ise fake observe tekrar calisir.
- Phase 24 ilk fake-first source slice'i `ScreenScene`, fake accessibility/UIA
  provider contract'i, fake accessibility provider, accessibility element
  modeli, source availability/privacy metadata ve deterministic
  `ElementCandidate` finder'i ekledi.
- `ui.inspect` default registry'ye eklendi. Screen context disabled veya
  paused ise fake screenshot/window/text/UIA provider cagirmadan structured
  result dondurur; enabled/running modda fake active window, OCR/text blocks,
  accessibility summary ve optional `query`/`role`/`limit` candidate search
  dondurur.
- Phase 24 ikinci fake-first source slice'i confidence policy'yi tamamlar:
  exact, case-insensitive, partial/token ve deterministic fuzzy-ish match;
  role-only ve role+query scoring; disabled element penalty; focused/enabled/
  bounds/source bilgisini koruyan safe candidate payload; no-match,
  low-confidence ve ambiguity icin structured `candidate_search` sonucu.
- Fake scene fixture'lari Spotify-like search/play/result, WhatsApp-like new
  chat/search/chat text, browser-like address/search/tab/button/text ve
  secret-like UIA/OCR masking orneklerini kapsar.
- Phase 24 config/settings alanlari eklendi:
  `ATLAS_UIA_ENABLED`, `ATLAS_OCR_PROVIDER`, `ATLAS_UIA_MAX_ELEMENTS` ve
  `ATLAS_UI_INSPECT_MAX_CANDIDATES`; settings JSON secret yazmaz.
- Phase 25 ilk fake-first foundation slice'i `atlas/agent` paketini ekledi:
  `TaskPlan`, `ActionStep`, fake executor/verifier contract'i, structured
  stop/recovery payload'lari ve deterministic Spotify-like plan builder.
- `app.agentic_action` default registry'ye eklendi. Input schema bounded kalir:
  `goal`, `target_app`, `allowed_actions`, `max_steps`,
  `max_duration_seconds`, `verification_target` ve fake `cancel_requested`.
- Planner, `ui.inspect` ile ayni `candidate_search` payload'unu kullanir ve
  ambiguous/low-confidence/no-match durumlarinda fake executor'u baslatmadan
  durur. Wrong-window, sensitive-screen, disallowed action, max-step,
  max-duration ve cancel durumlari structured result olarak doner.
- Spotify-like acceptance flow'u observe -> search edit bulma -> fake type text
  -> result/play/verify trace'i uretir. Gercek click/type/hotkey, app mutation,
  screenshot bytes veya diagnostics screenshot dump yoktur.
- Phase 26 ilk fake-first source slice'i `atlas/agent/app_packs.py` common app
  pack sozlesmesini ekledi: pack metadata, `app_context`, semantic contract,
  vision fallback contract ve app-specific fake state payload'lari plan
  seviyesinde tasinir.
- Spotify search/play, Chrome/Edge browser search/page verify ve WhatsApp chat
  search/draft/read-visible-summary fake akislarina genisletildi. WhatsApp
  draft akisi mesaj gondermez; browser akisi real network navigation yapmaz;
  tum akislar `candidate_search` stop/recovery payload'larini kullanir.
- Phase 26B fake-first genisletmesi File Explorer folder/search/
  open-visible-file, VS Code project/file/terminal focus ve YouTube/web media
  search/video/page/media verify akislari ekledi. VS Code fake state'i
  workspace/home path policy metadata'si tasir; File Explorer destructive
  operation, web media real browser navigation/media control ve tum real
  desktop/app mutation adimlari kapali kalir.
- Real Windows UIA/OCR/capture adapter, full screenshot bytes, diagnostics
  screenshot dump, mouse/keyboard/action ve workflow memory entegrasyonu henuz
  eklenmedi.

## Surekli Handoff Kurali

Her calisma sonunda:

- `CurrentState.md` guncel proje ozetiyle revize edilir.
- `AtlasPlanTracer.md` icinde son yapilan is ve kesin sonraki asama yazilir.
- Yeni bir phase'e gecildiyse bu dosyadaki durumlar guncellenir.
- Test/format komutlarinin sonucu final mesaja eklenir.
