# Atlas Windows Masaustu Asistani

Bu repo, Windows uzerinde calisacak kisisel bir "Atlas" masaustu asistani icin
temiz ve test edilebilir mimari iskeleti icerir.

Bu branch varsayilan olarak gercek Realtime API baglantisi, gercek wake word
model dosyasi, gercek audio cihaz zorunlulugu, WhatsApp gonderimi, PowerShell
komut calistirma ve ekran kontrolu yapmaz. Phase 1-8 ile Realtime adapter,
fake-first audio, wake word, orchestration, tool guvenlik sinirlari,
legacy confirmation/audit/masking, SQLite memory, persisted settings ve desktop shell
adapter sinirlari eklendi. Phase 17 itibariyla PyInstaller `--onedir`
paketleme, Windows Startup folder shortcut yonetimi, AppData/user-data path
resolution, first-run guvenli varsayimlari ve genisletilmis release smoke testi
sertlestirildi. Phase 18 ile internet'e gondermeyen bounded/masked local
telemetry ve diagnostics icinde metric summary eklendi. Phase 19 ile release
candidate icin fake-first readiness komutu ve real Windows manuel
tray/audio/realtime/startup QA runbook'u eklendi. Phase 20 ile bu runbook'un
sonuc kayit artifact'i ve v1.0 release checklist/known issues handoff
dokumantasyonu eklendi; real API/audio/desktop/startup isleri yine explicit
manual QA adimi olarak kalir. Phase 21 planlamasi ile aktif urun yonu
netlestirildi; Phase 21B ile wake-word-first runtime sertlestirildi: Atlas
idle durumda full Realtime acmaz, local `hey atlas` veya PTT ile bounded
Realtime session baslatir, session sleep/timeout/recoverable error veya PTT
response sonrasinda kapanip wake listening/idle moda doner. Phase 21C ile
modern ana asistan penceresi gunluk kullanim yuzeyine tasindi: current state,
connection/wake setup, model ve voice mode secimleri, PTT button state,
activity feed, son tool/action sonucu, retry/recovery, diagnostics export ve
settings/memory/diagnostics kisa yollari tek yuzeyde gorunur. Phase 21D ile
push-to-talk product UX sertlestirildi: wake word / PTT hold / PTT toggle /
manual secimi ana yuzeyde netlesir, hold/toggle button davranisi ayrisir, PTT
cancel/reset callback siniri fake-first calisir, state degisimleri headless
assistant view ile senkron kalir ve tercih non-secret settings'e yazilir.
Phase 21E ile controlled browser/app actions'in ilk guvenli dilimi tamamlandi:
typed browser URL/web search/YouTube search akisleri default veya whitelisted
browser hedeflerine gider; typed app actions whitelisted app launch ve VS Code
proje klasoru acma davranisini fake-first adapter sinirinda sunar. Phase 22 ile
bilgisayar ve populer app kontrolu baslatildi: ses arttir/azalt/set/mute,
Bluetooth settings/status ve onaysiz Bluetooth on/off; aktif pencere icin
onaysiz click/type/hotkey/close tab;
Chrome, WhatsApp ve Spotify icin semantic desktop action ceviricileri eklendi.
Daha derin Chrome DOM/sekme state'i ve WhatsApp/Spotify element-level kontrolu
future extension veya Windows UI Automation adapterleriyle ele alinacak.
Phase 23+ plani ile sonraki urun hedefi canli ekran baglami ve agentic app
control'dur: Atlas kullanici izniyle aktif ekran/pencereyi okuyacak, UIA/OCR
ve gorsel muhakeme ile uygulama ekranini anlayacak, Spotify gibi hazir tool'u
olmayan durumlarda observe-act-observe dongusuyle kullanici hedefini
tamamlayabilecektir. Phase 23 ilk source slice'i ile `atlas/vision` altinda
fake-first screen context modelleri, fake screenshot/window/text provider
sozlesmeleri, config adaylari ve masked `screen.observe` tool'u eklendi; default
kapali kalir ve unit testlerde gercek ekran goruntusu almaz. Phase 23 ikinci
source slice'i ile screen context status/assistant/tray indicator'u,
settings persistence ve runtime-only pause/resume kontrolu tamamlandi; paused
modda `screen.observe` provider cagirmadan durur.
Phase 24 ile fake-first `ScreenScene`, UIA/accessibility provider contract'i,
OCR/text blocks ve `ui.inspect` candidate confidence policy'si eklendi. Phase
25 ilk fake-first foundation slice'i ile `atlas/agent` altinda `TaskPlan`,
`ActionStep`, fake executor/verifier contract'i ve `app.agentic_action` tool
skeleton'i eklendi. Bu tool Spotify-like search/play acceptance flow'u icin
plan ve fake execution trace dondurur; gercek click/type/hotkey, screenshot
byte dump veya app mutation yapmaz.
Phase 26 ilk fake-first source slice'i ile `atlas/agent/app_packs.py` common
app pack sozlesmesi eklendi: Spotify search/play, Chrome/Edge browser,
WhatsApp chat draft/summary ve Phase 26B ile File Explorer folder/search/
open-visible-file, VS Code project/file/terminal focus ve YouTube/web media
search/video/media verify akislari `app_context`, pack metadata, semantic
contract ve vision fallback contract payload'lariyla modellenir. WhatsApp draft
akisi mesaj gondermez; browser/web media akislari real network navigation
yapmaz; File Explorer ve VS Code akislari real dosya/app mutation yapmaz.

Gercek Realtime baglanti sadece `--connect-realtime` ve `OPENAI_API_KEY` ile
denenir. Real desktop shell varsayilan degildir;
`ATLAS_DESKTOP_SHELL_BACKEND=pystray_pywebview` veya
`--shell-backend pystray_pywebview` ile opsiyonel olarak acilir.
Wake-word provider eksikse canli ses testi wake-word beklemeden
`--live-realtime-now` ile baslatilabilir.
Bu flag product default degildir; normal kullanim wake-word-first kalir,
otomatik idle preconnect yapmaz ve Realtime session yalnizca wake word veya
PTT ile baslar.
Real audio modunda Atlas konusurken kendi sesi mikrofona geri girerse echo
guard mikrofona giden input'u gecici durdurur, local playback drain bekler ve
server auto-interrupt yerine client-controlled interrupt kullanir; bu,
cevaplarin server VAD tarafindan yarida kesilmesini azaltir.

## Proje Hafizasi

Yeni bir calismaya baslamadan once su dosyalari oku:

- `AtlasPerfectAssistantTracer.md`: aktif phase plan/tracer dosyasi.
- `CurrentState.md`: projenin guncel ozeti.
- `FullAtlasImplementationPlan.md`: tam Atlas implementation plani.
- `AtlasPlanTracer.md`: son yapilan is, mevcut asama ve kesin sonraki adim.
- `docs/phase23_live_screen_agentic_app_control_plan.md`: canli ekran gorusu
  ve agentic app control icin Phase 23-30 yol haritasi.

## Mimari

- `atlas/app`: config, logging, uygulama yasam dongusu, local telemetry ve
  conversation orchestration.
- `atlas/audio`: wake word, mikrofon, hoparlor ve Realtime audio pipeline
  adapterleri.
- `atlas/realtime`: OpenAI Realtime API icin client/session/event/tool bridge skeletonlari.
- `atlas/tools`: BaseTool, ToolRegistry ve ilk guvenli tool implementasyonlari.
- `atlas/vision` ve `atlas/agent`: Phase 23+ icin canli ekran algilama, UI
  scene model, element targeting ve observe-act-observe agentic action loop
  katmanlari. `atlas/vision` ilk dilimde fake-first active-window metadata,
  screenshot metadata, masked text preview, fake accessibility elements ve
  candidate confidence payload'larini tasir. `atlas/agent`, Phase 25/26
  itibariyla fake-first `TaskPlan`/`ActionStep`, common app pack contract,
  executor/verifier contract ve structured stop/recovery payload'larini tasir.
- `atlas/safety`: risk seviyeleri, safety policy, legacy confirmation yonetimi,
  audit eventleri ve masking. Product runtime HIGH risk aksiyonlarda onay
  istemez.
- `atlas/memory`: SQLite migration'li memory store, preferences, command history
  ve conversation summary servisleri.
- `atlas/ui`: tray/status, settings, diagnostics, legacy confirmation ve memory UI
  placeholder modulleri.
- `atlas/packaging`: PyInstaller bundle path resolution, Windows Startup
  shortcut yonetimi, release smoke testi ve release readiness kontrolleri.
- `atlas/tests`: pytest testleri.

## Tool Sistemi

Tum tool'lar `BaseTool` sinifindan turer ve sunlari saglar:

- `name`
- `description`
- `risk_level`
- `input_schema`
- `run(args)`

`ToolRegistry`, tool kaydi yapar, tool adiyla bulur, Realtime/function calling
formatina yakin JSON schema listesi uretir ve bilinmeyen tool adlarinda
`UnknownToolError` ile kontrollu hata verir.

Tool calisma sonucu `ToolResult` ile doner. Phase 6 itibariyla Realtime'a
serilestirilen result default olarak maskelenir: API key, token, secret ve
password benzeri alanlar `[REDACTED]` olur; mesaj/text/command gibi kullanici
icerikleri preview + length formatina cevrilir; URL query icindeki `text` ve
secret parametreleri de maskelenir. Testler gercek desktop automation
kullanmadan bu result sozlesmesini dogrular.

Phase 16 ile tool result mesajlari sesli asistan deneyimine uygun dogal ve kisa
Turkce metinler tasir. Ornegin `app.launch` basarili oldugunda "Chrome aciliyor",
`browser.open_url` basarili oldugunda "google.com tarayicida aciliyor",
`filesystem.open_folder` hata verdiginde "Sadece ev klasorunun icindeki
klasorleri acabilirim" gibi metinler doner.

Mevcut tool'lar ve guvenlik sinirlari:

- `app.launch`: Whitelist kapsaminda Chrome, Edge, Firefox, vb. alias'larini destekler. Turkce dogal komutlar normalize edilir. MEDIUM risk.
- `browser.open_url`: Sadece validated http/https URL acar. LOW risk.
- `youtube.search`: search/play_video ayrimi korunur. Canonical watch URL davranisi bozulmaz. LOW risk.
- `filesystem.open_folder`: User-home-only safe path policy. Dosya silme, tasima, yazma yoktur. MEDIUM risk.
- `whatsapp.message`: draft_message guvenli draft olarak kalir. send_message disabled kalir. HIGH risk.
- `powershell.disabled`: Default disabled. Arbitrary execution yoktur. HIGH risk.
- `screen.placeholder`: Legacy placeholder olarak gercek ekran erisimi yoktur.
  Phase 23+ yeni `screen.observe`/UIA/OCR/agentic action planina tasinir.
- `memory.manage`: Delete/clear/disable HIGH risk; set_preference MEDIUM risk.

## Guvenlik Modeli

Risk seviyeleri:

- `LOW`: direkt calisabilir.
- `MEDIUM`: calisabilir, loglanir ve kullaniciya aciklama tasir.
- `HIGH`: dogrudan calisir, audit/masking notu tasir ve Atlas kullanicidan onay istemez.

`ConfirmationManager` legacy/test adapter sinirinda durur. Product runtime
`ToolBridge` tarafinda pending action olusturmaz:

- HIGH risk tool cagrisi direkt execution sinirina gecer.
- `confirm_high_risk` ve confirmation timeout ayarlari legacy/no-op uyumluluk
  sinirinda kalir; settings shell artik bu onay kontrollerini gostermez.
- Audit eventleri ve hassas veri masking davranisi korunur.

`atlas/ui/confirmation.py` icindeki `HeadlessConfirmationUI` test ve default
dev akisi icin legacy pending confirmation state'i tutar. `atlas/ui/tray.py`
ayni sozlesmeyi uygulayan minimal tray placeholder olarak derinlestirildi;
lifecycle status, quick action eventleri ve settings view state'i fake-first
sekilde tutulur. Real Windows shell adapteri opsiyonel `desktop` dependency
grubundadir ve default headless davranisi bozmaz. WhatsApp send, PowerShell
execution ve legacy screen placeholder gibi gercek implementasyonlar hala
aktif degildir.

Memory tarafinda `memory.manage` tool'u kullanilir. Memory view/status LOW risk
kalir; preference yazma ve memory enable MEDIUM risk olarak loglanir; memory
delete/clear/disable HIGH risk olup onay istemeden uygulanir. Tool result ve
audit payload'lari Phase 6 masking katmanindan gecmeye devam eder. Real shell
modunda memory ve shutdown aksiyonlari confirmation penceresi acmadan callback
sinirindan calisir.

## Kurulum

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
Copy-Item .env.example .env
```

`.env` icinde `OPENAI_API_KEY` bos kalabilir. API key yoksa uygulama Realtime
icin mock/fake transport modunda kalir, crash etmez ve sadece warning loglar.
Bu test branch'inde varsayilan Realtime model `gpt-realtime-mini` olarak
ayarlidir. Normal UI/settings akisi guvenli preset kullanir:

```dotenv
ATLAS_MODEL_PRESET=gpt_mini
# GPT 1.5 -> gpt-realtime-1.5
# GPT Mini -> gpt-realtime-mini
```

Gelistirici denemelerinde preset disi model gerekiyorsa `.env` icinde
`ATLAS_MODEL` override'i kullanilabilir; settings JSON bu alan icin serbest
text yazmaz.

Phase 11 control plane ayarlari:

```dotenv
ATLAS_VOICE_INPUT_MODE=wake_word
ATLAS_PUSH_TO_TALK_HOTKEY=ctrl+space
ATLAS_PUSH_TO_TALK_TOGGLE=false
```

Desteklenen voice input mode degerleri: `wake_word`, `push_to_talk_hold`,
`push_to_talk_toggle` ve `manual`.

Phase 6 safety/audit ayarlari:

```dotenv
ATLAS_CONFIRM_HIGH_RISK=true
ATLAS_CONFIRMATION_TIMEOUT_SECONDS=30
ATLAS_AUDIT_LOG_PATH=
```

`ATLAS_AUDIT_LOG_PATH` bos kalirsa audit eventleri structured JSON string
olarak normal logger'a yazilir. Path verilirse JSONL formatinda dosyaya append
edilir.

Phase 7 memory ayarlari:

```dotenv
ATLAS_MEMORY_ENABLED=true
ATLAS_MEMORY_PATH=atlas_memory.sqlite3
ATLAS_MEMORY_RECORD_COMMAND_HISTORY=true
ATLAS_MEMORY_RECORD_CONVERSATION_SUMMARIES=true
```

`ATLAS_MEMORY_PATH` altindaki SQLite dosyalari `.gitignore` ile takip disidir.
`ATLAS_MEMORY_ENABLED=false` yazma davranisini devre disi birakir; mevcut store
silinmez. Silme/clear islemleri `memory.manage` uzerinden HIGH risk olarak
loglanir ve onay istemeden uygulanir.

Phase 8 tray/settings ve diagnostics ayarlari:

```dotenv
ATLAS_SETTINGS_PATH=atlas_settings.json
# Frozen release'te bos birakilirsa user data kokune cozulur:
# %LOCALAPPDATA%\Atlas. Dev modda Path.cwd() korunur.
ATLAS_USER_DATA_DIR=
ATLAS_DIAGNOSTIC_EXPORT_PATH=diagnostics
ATLAS_DIAGNOSTIC_MAX_FILES=20
ATLAS_DIAGNOSTIC_MAX_FILE_BYTES=65536
ATLAS_DIAGNOSTIC_MAX_TOTAL_BYTES=262144
ATLAS_TELEMETRY_ENABLED=true
ATLAS_TELEMETRY_PATH=atlas_telemetry.jsonl
ATLAS_TELEMETRY_MAX_EVENTS=1000
ATLAS_TELEMETRY_MAX_FILE_BYTES=262144
ATLAS_SCREEN_CONTEXT_ENABLED=false
ATLAS_SCREEN_CAPTURE_PROVIDER=fake
ATLAS_SCREEN_OBSERVE_INTERVAL_MS=1000
ATLAS_SCREEN_MAX_FRAME_BYTES=262144
ATLAS_SCREEN_MAX_TEXT_BLOCKS=20
ATLAS_SCREEN_MAX_METADATA_ITEMS=50
ATLAS_DESKTOP_SHELL_BACKEND=headless
ATLAS_DESKTOP_SHELL_FALLBACK_TO_HEADLESS=true
```

`atlas_settings.json` secrets icermeyen UI ayarlari icindir ve `.gitignore`
altindadir. Config precedence: process env > persisted settings JSON > `.env` >
default. `OPENAI_API_KEY` bu settings dosyasindan okunmaz.

Telemetry yalnizca local JSONL dosyasina yazilir; internet'e gonderilmez.
Secret degerleri maskelenir, kullanici metni/komut benzeri alanlar full metin
yerine preview + length formatinda tutulur. `ATLAS_TELEMETRY_ENABLED=false`
yeni metric event yazimini kapatir.

Screen context default kapali gelir. `ATLAS_SCREEN_CONTEXT_ENABLED=true`
yapildiginda Phase 23'te yalnizca `fake` provider desteklenir. Ana assistant,
tray ve headless status yuzeyi `Screen context: off/on/paused` durumunu,
capture provider'i ve observe interval'i gosterir. Pause/resume runtime-only
kontroldur; paused modda `screen.observe` fake screenshot/window/text
provider'larini cagirmadan durur, resume sonrasi config enabled ise fake
provider masked observe dondurur. Full screenshot bytes, kalici ekran kaydi,
mouse/klavye veya desktop mutation yoktur.

Desktop shell secenekleri:

- `headless`: default ve test-safe backend.
- `pystray_pywebview`: opsiyonel real Windows tray/settings/diagnostics shell.

Real shell icin `desktop` extra gerekir; dependency yoksa
`ATLAS_DESKTOP_SHELL_FALLBACK_TO_HEADLESS=true` ile Atlas headless backend'e
kontrollu doner. Acik hata istenirse `ATLAS_DESKTOP_SHELL_FALLBACK_TO_HEADLESS=false`
veya CLI'da `--no-shell-fallback` kullanilir.

Gercek openWakeWord adapterini denemek icin opsiyonel dependency grubu
kurulabilir. Offline Vosk speech provider icin `speech` extra kullanilir:

```powershell
python -m pip install -e ".[dev,wake-word]"
python -m pip install -e ".[dev,speech]"
python -m pip install -e ".[dev,desktop]"
```

Real shell denemesi:

```powershell
python -m atlas.app.main --shell-backend pystray_pywebview
```

## Test ve Kalite

```powershell
python -m ruff format .
python -m ruff check .
python -m pytest
python -m atlas.app.main --release-smoke
python -m atlas.app.main --release-readiness
```

## Phase 1 Realtime WebSocket Mimarisi

OpenAI resmi dokumantasyonu server-to-server Realtime baglantisi icin WebSocket
akisini destekler. Bu proje local Python desktop app oldugu icin Phase 1'de
WebRTC yerine WebSocket secildi; browser/mobile istemciler icin daha uygun olan
WebRTC bu branch'in kapsaminda degildir.

Realtime katmani `atlas/realtime/client.py` icinde su sinirlara ayrildi:

- `RealtimeTransport`: `connect`, `send_event`, `receive_event`, `close` ve
  `is_connected` sozlesmesi.
- `WebSocketRealtimeTransport`: OpenAI Realtime WebSocket URL'ini
  `ATLAS_REALTIME_URL` + `ATLAS_MODEL` ile kurar ve `Authorization: Bearer ...`
  header'i kullanir.
- `FakeRealtimeTransport`: unit testlerde incoming event queue ve sent event
  kaydi saglar; network kullanmaz.
- `RealtimeClient`: session update, instructions, tool schema gonderimi,
  text eventleri, event normalizasyonu, tool call handling ve graceful close
  akislarini koordine eder.

Bu phase'te `websocket-client` dependency'si secildi. Neden: resmi Python
WebSocket ornegi bu kutuphaneyi gosteriyor ve mevcut kod tabaninin sync
bootstrap yapisini bozmadan adapter eklemeye izin veriyor. Import lazy yapilir;
fake transport testleri bu dependency'yi veya network'u gerektirmez.

Realtime config degerleri:

```dotenv
ATLAS_REALTIME_ENABLED=false
ATLAS_REALTIME_PRECONNECT=false
ATLAS_REALTIME_WAKE_SESSION_IDLE_TIMEOUT_SECONDS=15
ATLAS_REALTIME_URL=wss://api.openai.com/v1/realtime
ATLAS_REALTIME_CONNECT_TIMEOUT_SECONDS=10
ATLAS_REALTIME_RECEIVE_TIMEOUT_SECONDS=0.001
ATLAS_REALTIME_CLOSE_TIMEOUT_SECONDS=5
ATLAS_REALTIME_MOCK_MODE=true
```

`wake_word` ve PTT urun modlarinda Atlas normal runtime baslangicinda
Realtime preconnect yapmaz. `ATLAS_REALTIME_PRECONNECT=true` yalnizca manual
gelistirici/debug akisi icin anlamlidir; wake-word-first default'u degistirmez.
Wake-word ile acilan Realtime session varsayilan olarak 15 saniye idle kalirsa
kapanir ve Atlas tekrar wake-word listening'e doner.

Gercek baglantiyi denemek icin:

```powershell
$env:OPENAI_API_KEY = "<local key>"
python -m atlas.app.main --connect-realtime
```

`--connect-realtime` verilmezse uygulama mevcut dev/smoke akisinda kalir.
API key yoksa gercek network denenmez; flag verilmedigi durumda config'teki
mock mode korunur. Bu sayede `python -m atlas.app.main --mock-trigger`
deterministik olarak calisir.

Session update icinde Atlas instructions ve `ToolRegistry.realtime_schemas()`
sonucu tools listesi gonderilir. Gelen function/tool call eventleri
`ToolBridge` uzerinden calisir; HIGH risk tool'lar onay istemeden calisir ve
masked/direct result modele `function_call_output` olarak bildirilir.

Testlerde `FakeRealtimeTransport` kullanilir. Bu sayede `session.created`,
`session.updated`, function call, invalid JSON ve unknown tool senaryolari
gercek OpenAI network'una baglanmadan dogrulanir.

## Phase 2 Ses Giris/Cikis Pipeline'i

Phase 2, gercek cihaz entegrasyonunu adapter arkasinda tutarak test edilebilir
audio pipeline'i kurar. Lokal gelistirme ve CI default olarak fake audio ile
calisir; mikrofon veya hoparlor cihazina ihtiyac yoktur.

Audio katmani:

- `atlas/audio/microphone.py`
  - `AudioFrame`: raw PCM bytes, sample rate, channel count, sample width ve
    timestamp metadata'sini tasir.
  - `MicrophoneInput`: `start`, `stop`, `read_frame` ve `is_running`
    sozlesmesi.
  - `FakeMicrophoneInput`: deterministic queued frame okuma saglar.
  - `SoundDeviceMicrophoneInput`: gercek cihaz icin lazy `sounddevice`
    adapteridir.
- `atlas/audio/speaker.py`
  - `SpeakerOutput`: `start`, `stop`, `write_frame` ve `is_running`
    sozlesmesi.
  - `FakeSpeakerOutput`: yazilan frameleri test icin kaydeder.
  - `SoundDeviceSpeakerOutput`: gercek cikis cihazini lazy `sounddevice`
    adapteriyle sarar.
- `atlas/audio/pipeline.py`
  - `AudioPipeline`, `MicrophoneInput`tan tek frame okuyup `send_event`
    sozlesmesini saglayan bir Realtime client veya transport'a
    `input_audio_buffer.append` event'i gonderir.
  - Event builder raw frame bytes'ini Base64 encode eder:
    `{"type": "input_audio_buffer.append", "audio": "..."}`.
  - Playback handler, guncel GA Realtime audio cikis eventi olan
    `response.output_audio.delta` icindeki Base64 delta'yi decode edip
    `SpeakerOutput.write_frame` ile cikarir. Legacy `response.audio.delta`
    toleransli olarak desteklenir.
  - Bilinmeyen veya unsupported audio eventleri frame yazmadan ignore edilir ve
    crash ettirmez.

OpenAI Realtime dokumani WebSocket uzerinden audio input icin
[`input_audio_buffer.append`](https://developers.openai.com/api/docs/guides/realtime-conversations#streaming-audio-input-to-the-server)
event'inde Base64-encoded audio bytes kullanildigini belirtir. Server audio
output icin guncel GA event adi
[`response.output_audio.delta`](https://developers.openai.com/api/docs/guides/realtime-conversations#working-with-audio-output-from-a-websocket)
olarak kullanilir; beta migration dokumani eski `response.audio.delta` adinin
`response.output_audio.delta` olarak degistigini soyler.

Gercek Windows audio dependency'si olarak `sounddevice` secildi. Sebep:
PortAudio tabanli, Windows/macOS/Linux destekli, sync/callback tabanli stream
API'si bu projenin adapter sinirina iyi oturuyor ve `RawInputStream` /
`RawOutputStream` ile raw PCM bytes kullanilabildigi icin fake adapterlerle ayni
`AudioFrame` modeline baglanabiliyor. Import lazy yapilir; fake audio testleri
`sounddevice`, PortAudio, mikrofon veya hoparlor gerektirmez.

Audio config degerleri:

```dotenv
ATLAS_AUDIO_SAMPLE_RATE=24000
ATLAS_AUDIO_CHANNELS=1
ATLAS_AUDIO_SAMPLE_WIDTH=2
ATLAS_AUDIO_FRAME_DURATION_MS=20
ATLAS_AUDIO_BUFFER_FRAMES=50
ATLAS_AUDIO_INPUT_DEVICE=
ATLAS_AUDIO_OUTPUT_DEVICE=
ATLAS_AUDIO_FAKE_MODE=true
```

Phase 2'de gercek wake word modeli, desktop automation, WhatsApp gonderimi,
PowerShell execution ve screen control kapsam disi birakildi. Phase 3 asagida
offline wake word adapter sinirini ekler; desktop automation ve gercek tool
execution hala kapsam disidir.

## Phase 3 Wake Word Mimarisi

Wake word katmani `atlas/audio/wake_word.py` icindedir:

- `WakeWordProvider`: provider protokolu. `start`, `stop`, `listen` ve `is_running`
  sozlesmesini tanimlar.
- `WakeWordEvent`: algilanan phrase, confidence, timestamp, provider ve opsiyonel raw
  payload tasir.
- `MockWakeWordProvider`: test ve lokal gelistirme icin mikrofon istemeyen provider.
- `WakeWordListener`: config'teki phrase, confidence threshold ve cooldown ayarlarini
  uygular; kabul edilen event'i lifecycle'a bildirir.
- `OptionalOpenWakeWordProvider`: openWakeWord modelini lazy import ile yukleyen,
  16 kHz mono 16-bit PCM frame'leri inference'a veren gercek adapter siniri.
- `FallbackWakeWordProvider`: openWakeWord paket/model/cihaz baslatma sorunu
  yasarsa mock provider'a guvenli sekilde duser.

Offline provider olarak `openWakeWord` secildi. Neden: acik kaynakli, Python
icinden kullanimi basit, Windows'ta ONNX Runtime ile calisabiliyor ve 16 kHz
16-bit PCM frame sozlesmesi mevcut audio adapter sinirlarina uyuyor. `Hey Atlas`
openWakeWord'un hazir modelleri arasinda olmadigi icin gercek modda custom
`hey atlas` ONNX model dosyasi gerekir; proje modeli repo'ya gommez ve testler
model indirmez.

Mock provider hala defaulttur ve gercek mikrofon gerektirmez. Manuel tetikleme
icin:

```powershell
python -m atlas.app.main --mock-trigger
```

Bu komut mock provider ile `hey atlas` event'i uretir ve lifecycle'in `active`
state'e gectigini loglarda gosterir. Normal bootstrap kontrolu icin:

```powershell
python -m atlas.app.main
```

Windows uzerinde gercek sesle tek seferlik wake word testi icin iki offline
provider yolu vardir. Windows `System.Speech` recognizer kuruluysa
`windows_speech` kullanilabilir; recognizer yoksa `vosk` provider lokal model
klasoruyle calisir:

```dotenv
ATLAS_WAKE_WORD_PROVIDER=vosk
ATLAS_WAKE_WORD_MODEL_PATH=C:/Users/<user>/AppData/Local/Atlas/models/vosk-model-small-en-us-0.15
ATLAS_AUDIO_FAKE_MODE=true
ATLAS_REALTIME_ENABLED=false
ATLAS_REALTIME_MOCK_MODE=true
```

```powershell
python -m atlas.app.main --live-wake-word --live-wake-word-timeout-seconds 120
```

Bu mod Windows'un yerel `System.Speech` recognizer'ini kullanir, OpenAI API'ye
veya Vosk'un lokal modeline baglanir, OpenAI API'ye baglanmaz ve wake word kabul
edilince Realtime/audio tarafinda fake-safe akisa gecer. Vosk modeli repo disinda
kullanici-local cache altinda tutulmalidir.

Wake word config degerleri:

```dotenv
ATLAS_WAKE_WORD=hey atlas
ATLAS_WAKE_WORD_PROVIDER=mock
ATLAS_WAKE_WORD_COOLDOWN_SECONDS=2
ATLAS_WAKE_WORD_CONFIDENCE_THRESHOLD=0.5
ATLAS_WAKE_WORD_MODEL_PATH=
ATLAS_WAKE_WORD_INFERENCE_FRAMEWORK=onnx
ATLAS_WAKE_WORD_ALLOW_MOCK_FALLBACK=true
```

Gercek openWakeWord denemesi icin provider `openwakeword` yapilir ve
`ATLAS_WAKE_WORD_MODEL_PATH` var olan bir custom `.onnx` modele ayarlanir.
Model path bos, paket kurulu degil, model dosyasi yok, `sounddevice`/audio cihaz
baslatilamiyor veya fallback kapatilmamis ise Atlas mock provider'a duser.
Fallback default aciktir; bu sayede cihazsiz ve modelsiz ortamda uygulama crash
etmez.

Testler gercek mikrofon, gercek model dosyasi veya gercek audio cihazi
kullanmaz. `FakeMicrophoneInput` ve fake openWakeWord model factory ile PCM
frame -> prediction -> `WakeWordEvent` -> `WakeWordListener` -> lifecycle
akisi deterministic dogrulanir. Incompatible audio format, model path eksigi ve
cihaz baslatma hatasi mock fallback senaryolari da test edilir.

Bu phase'te desktop automation, gercek WhatsApp gonderimi, PowerShell execution
ve screen control kapsam disidir. Bu wake word siniri Phase 4 orchestration
akisina asagida baglanir.

## Phase 15 Gercek Ses Deneyimi

Phase 15, gercek ses kurulumunu urun yuzeyine tasir ama test sozlesmesini
degistirmez: unit testler fake mikrofon, fake hoparlor, fake Realtime transport
ve headless UI ile calisir. Gercek mikrofon/hoparlor, OpenAI network, API key
ve desktop automation yalnizca manuel smoke akislari icindir.

Live audio checklist:

```powershell
# Config ve UI gorunurlugu; stream baslatmaz.
python -m atlas.app.main --live-audio-check

# Manuel real stream probe. Gercek cihazlari bir kez baslatir, OpenAI network kullanmaz.
$env:ATLAS_AUDIO_FAKE_MODE = "false"
python -m atlas.app.main --live-audio-check --live-audio-check-start-streams
```

Checklist su konulari tek yerde gosterir: mikrofon start/failure, speaker
start/failure, sample rate/channel/sample width uyumu, input/output device
secimi, input buffer frame sayisi ve speaker jitter buffer milisaniyesi.
Teknik hata log/diagnostics tarafinda korunur; ana UI kisa kullanici hatasi
gosterir.

Real wake word yollari:

```dotenv
ATLAS_WAKE_WORD_PROVIDER=openwakeword
ATLAS_WAKE_WORD_MODEL_PATH=C:/Users/<user>/AppData/Local/Atlas/models/hey-atlas.onnx
ATLAS_WAKE_WORD_INFERENCE_FRAMEWORK=onnx
ATLAS_WAKE_WORD_ALLOW_MOCK_FALLBACK=true
```

```powershell
python -m pip install -e ".[dev,wake-word]"
python -m atlas.app.main --live-wake-word --live-wake-word-timeout-seconds 120
```

Windows speech fallback yolu:

```dotenv
ATLAS_WAKE_WORD_PROVIDER=windows_speech
ATLAS_WAKE_WORD_ALLOW_MOCK_FALLBACK=true
```

Windows `System.Speech` recognizer yoksa veya provider baslayamazsa mock
fallback UI/status tarafinda gorunur kalir. Fallback kapatilirsa Atlas kisa bir
kurulum hatasi gosterir ve teknik ayrinti loglarda kalir.

Gercek ses + Realtime manuel smoke:

```powershell
$env:OPENAI_API_KEY = "<local key>"
$env:ATLAS_REALTIME_ENABLED = "true"
$env:ATLAS_REALTIME_MOCK_MODE = "false"
$env:ATLAS_AUDIO_FAKE_MODE = "false"
$env:ATLAS_DESKTOP_SHELL_BACKEND = "pystray_pywebview"
python -m atlas.app.main --shell-backend pystray_pywebview

# Wake-word provider yoksa dogrudan canli konusma testi:
python -m atlas.app.main --live-realtime-now --live-realtime-max-duration-seconds 180
```

HIGH risk tool istekleri kullanicidan onay istemeden execution sinirina gecer;
sonuc ve audit payload'lari maskelenir.

## Phase 4 Conversation Orchestration

Phase 4, onceki adapterleri tek bir uygulama akisi altinda birlestirir.
`atlas/app/orchestration.py` icindeki `AtlasConversationOrchestrator`
lifecycle'i tek state kaynagi olarak kullanir ve su sinirlari koordine eder:

- `WakeWordListener`: kabul edilen `hey atlas` event'i aktif konusma baslatir.
- `RealtimeClient`: fake-first Realtime session acilir, session update ve tool
  schema eventleri gonderilir.
- `AudioPipeline`: mikrofon frame'leri `input_audio_buffer.append` event'lerine
  cevrilir; `response.output_audio.delta` eventleri speaker adapterine yazilir.
- `ToolBridge`: Realtime function/tool call eventleri tool result eventine
  doner ve orchestrator history icinde kaydedilir.

Wake word -> active conversation akisi:

1. Uygulama baslarken wake word listener `listening` state'ini acar.
2. Mock veya gercek provider `hey atlas` event'i urettiginde lifecycle
   `active` olur.
3. Orchestrator aktif konusma boyunca wake word listener'i durdurur, Realtime
   session'i acar ve audio pipeline'i baslatir.
4. Mikrofon frame'i varsa Realtime'a fake/real sink uzerinden audio append
   event'i gider.
5. Realtime audio output speaker'a yazilir; tool call eventleri
   `function_call_output` result eventleriyle cevaplanir.

Sleep ve shutdown komutlari lokal kontrol komutlari olarak yakalanir. `uyku
moduna gec` aktif session'i kapatir, audio pipeline'i durdurur, cooldown'u
sifirlar ve wake word listener'i tekrar `listening` state'inde baslatir; Turkce
karakterli varyant da normalize edilir. `kendini kapat` aktif session'i
kapatir, audio pipeline'i ve wake word listener'i durdurur, lifecycle'i
`shutting_down` state'ine alir ve sonraki wake word tetiklerini yok sayar.

Fake-first test stratejisi:

- `MockWakeWordProvider` wake word icin manuel ve deterministik tetik saglar.
- `FakeRealtimeTransport` session, Realtime event queue, sent event log ve tool
  result dogrulamasi icin kullanilir.
- `FakeMicrophoneInput` ve `FakeSpeakerOutput` gercek mikrofon/hoparlor
  gerektirmeden audio input/output sinirini dogrular.
- Orchestrator history; user text/audio, assistant text/audio, Realtime event,
  tool result, sleep ve shutdown kararlarini bellek icinde kaydeder.

Bu phase'te desktop automation, gercek WhatsApp gonderimi, PowerShell execution,
screen control, gercek mikrofon/speaker zorunlulugu, gercek wake word modeli ve
gercek OpenAI API baglantisi test kapsamina alinmadi. API key, cihaz veya model
yokken default mock/fake davranis korunur ve uygulama crash etmez. Phase 5
asagida tool implementasyon sinirlarini derinlestirir.

## Phase 5 Tool Implementasyon Mimarisi

Phase 5, tool'lari gercek desktop automation'a gecmeden derinlestirir. Ortak
ilke: allowlist, validation, home-sandbox ve audit davranisi adapter
sinirinda deterministik olur; testlerde gercek uygulama, tarayici, Explorer,
WhatsApp, PowerShell veya ekran kontrolu kullanilmaz.

Tool davranis sinirlari:

- `app.launch`: Sadece whitelist icindeki uygulama adlarini kabul eder. Varsayilan
  whitelist Chrome, Edge, Firefox, Brave, VS Code, Spotify, Steam, Discord ve
  VLC alias'larini kapsar. Windows App Paths registry ve PATH discovery ile
  executable bulunmaya calisilir; bulunamazsa whitelist fallback komutu denenir.
  Whitelist disi uygulama acilmaz.
- `browser.open_url`: Sadece absolute `http` ve `https` URL acar. `file:`,
  credentials iceren URL'ler, host'suz URL'ler, kontrol karakterleri ve unsafe
  whitespace reddedilir. Atlas URL icerigini fetch etmez; sadece default browser
  opener sinirina validated URL verir.
- `youtube.search`: `search` action'i YouTube results URL'si olusturur.
  `play_video` action'i yalnizca 11 karakterlik video id veya dogrulanmis
  YouTube/youtu.be URL'sinden canonical watch URL acar. Ilk sonucu secme,
  scraping, playlist manipuluasyonu veya player kontrolu yapilmaz.
- `filesystem.open_folder`: Sadece kullanici home dizini altindaki mevcut
  klasorleri acar. Relative path'ler home altina cozulur; `home`, `desktop`,
  `documents` ve `downloads` alias'lari desteklenir. Dosya, olmayan klasor,
  home disi path ve destructive filesystem islemleri reddedilir.
- `whatsapp.message`: `draft_message` sadece manuel inceleme icin draft bilgisi
  ve mesaji query icinde tasimayan safe draft URL'si hazirlar; mesaj gondermez.
  `send_message` HIGH risk olarak onay istemeden disabled result doner.
- `powershell.disabled`: Gercek PowerShell execution yoktur. Tool HIGH risk
  kalir; gelecekteki adapter icin `command_id`/structured `arguments`
  alanlari vardir, ancak enable edilmis command id listesi bostur.
- `screen.placeholder`: Gercek screenshot, OCR, click, type veya hotkey
  calistirmaz. Passive screen action'lari MEDIUM, control action'lari HIGH risk
  olarak modellenir; hepsi placeholder result ile guvenli sekilde disabled kalir.

Fake-first/test stratejisi:

- App launch, browser, YouTube ve folder opener davranislari injected fake
  callable'larla dogrulanir.
- Filesystem testleri `tmp_path` altinda user-home benzeri sandbox kurar.
- WhatsApp send, PowerShell ve screen control icin disabled/direct-run akislari
  `ToolBridge` ve `SafetyPolicy` ile test edilir.
- Tool schema, dynamic risk level, `ToolResult` data alanlari ve failure
  mesajlari deterministic pytest testleriyle kapsanir.

Gercek desktop automation, gercek WhatsApp gonderimi, gercek PowerShell
execution, gercek screen control, gercek API, gercek mikrofon/speaker ve gercek
wake word modeli bu phase'te kapsam disidir.

## Phase 6 Safety, Audit ve Legacy Confirmation UI

Phase 6, audit-friendly event formatini, hassas veri maskelemesini ve legacy
confirmation UI adapter sinirini kurdu. Product runtime bugunku kararla HIGH
risk tool cagrilarini onay istemeden calistirir.

Guncel HIGH risk tool akisi:

1. `ToolBridge` Realtime veya test eventinden tool adini ve argumentleri
   normalize eder.
2. `SafetyPolicy` risk seviyesini degerlendirir. LOW/MEDIUM tool'lar mevcut
   policy ile calisir; HIGH tool'lar da direkt calisir.
3. `ToolBridge`, result icine safety note ekler ve masked `tool_call.result`
   audit event'i yazar.
4. `ConfirmationManager` API'leri legacy/fake adapter icin korunur; normal
   runtime path'i pending confirmation uretmez.

Audit log formati `atlas.audit.v1` JSON object olarak tanimlidir. Her event su
alanlari tasir: `schema_version`, `event_id`, `timestamp_utc`, `event_type`,
`severity`, `tool_name`, `risk_level`, `confirmation_id`, `call_id`, `outcome`,
`data` ve `error`. Default sink bu eventleri structured JSON string olarak
logger'a yazar; `ATLAS_AUDIT_LOG_PATH` verilirse JSONL sink dosyaya append eder.

Kaydedilen event tipleri:

- `tool_call.received`
- `tool_call.invalid`
- `tool_call.blocked`
- `tool_call.result`
- Legacy adapter path'inde `confirmation.pending`, `confirmation.approved`,
  `confirmation.cancelled`, `confirmation.timed_out`

Masking stratejisi:

- `api_key`, `token`, `secret`, `password`, `authorization`, `cookie` gibi key
  degerleri `[REDACTED]` olur.
- Metin icinde OpenAI key benzeri `sk-...`, `Bearer ...` ve
  `token=...`/`password=...` atamalari maskelenir.
- `message`, `text`, `body`, `content` ve shell `command` alanlari tam metin
  yerine preview + length + truncated bilgisiyle tutulur.
- URL query icindeki `text`, `message`, `token`, `secret`, `password` gibi
  degerler audit/result serilestirmesinde maskelenir.
- WhatsApp draft result'i mesaji ayri full payload veya mesajli draft URL olarak
  dondurmez; `message_preview`, `message_length` ve
  `draft_url_contains_message=false` kullanir.

Fake-first/test stratejisi:

- Confirmation UI icin `HeadlessConfirmationUI` kullanilir; gercek pencere veya
  tray dependency'si gerekmez.
- Audit testleri `InMemoryAuditSink`, fake clock ve fake id factory ile
  deterministic calisir.
- HIGH risk direct-run ve legacy missing-confirmation senaryolari fake tool ile
  dogrulanir.
- Realtime tool result eventleri `FakeRealtimeTransport` ile serilestirilir ve
  hicbir test gercek OpenAI API, mikrofon, speaker, wake word modeli veya
  desktop automation kullanmaz.

Kapsam disi kalan gercek islemler degismedi: WhatsApp send, PowerShell
execution, screen screenshot/OCR/click/type/hotkey ve destructive filesystem
action'lar hala yoktur.

## Phase 7 Memory ve Kisisellestirme

Phase 7, memory katmanini uygulama akisina fake-first ve privacy-first sekilde
baglar. SQLite store artik explicit migration stratejisi kullanir:

- `schema_migrations` tablosu her migration'in version/name/applied_at kaydini
  tutar.
- `PRAGMA user_version` guncel schema version'i `1` olarak isaretler.
- Legacy `preferences(key, value)` ve `command_history(id, command, created_at)`
  tablolarina eksik kolonlar `ALTER TABLE ADD COLUMN` ile eklenir.
- Yeni tablolar: `memory_settings`, `preferences`, `command_history` ve
  `conversation_summaries`.
- Migration idempotenttir; ayni store yeniden acildiginda veri korunur ve
  migration tekrar uygulanmaz.

Memory servis akisi:

- `AtlasMemory`, `SQLiteStore` uzerinde effective enable durumunu hesaplar:
  config enable ve store enable birlikte true ise yazma yapilir.
- Preference key'leri allowlist ile sinirli tutulur:
  `preferred_language`, `response_style`, `user_name`, `timezone`,
  `accessibility_notes`, `favorite_apps`, `favorite_websites`.
- Secret benzeri key/value'lar preference olarak kaydedilmez; command ve summary
  metinleri `sanitize_text` ile secret pattern'lerinden arindirilerek store'a
  yazilir.
- `RealtimeClient` session update instructions'i memory servisinden alabilir.
  Stored preferences sadece dil, ton ve erisilebilirlik gibi guvenli
  kisisellestirme icin kullanilir; safety, audit, confirmation veya tool
  restriction davranisini asla gevsetmez.
- `AtlasConversationOrchestrator`, user text ve Realtime transcript kayitlarini
  command history'ye yazar. Session kapanirken API kullanmadan deterministic
  summary olusturur: user/assistant text, audio ve tool result sayilari ile son
  user/assistant preview'lari kaydedilir.

Memory privacy ve kullanici kontrolleri:

- `memory.manage` action'lari:
  - `status` ve `view`: memory durumunu ve preview tabanli snapshot'i verir.
  - `set_preference`: allowlist'li preference yazar.
  - `delete_preference`, `clear_preferences`, `clear_command_history`,
    `delete_conversation_summary`, `clear_conversation_summaries`, `delete_all`:
    persistent SQLite store'da silme uygular.
  - `disable` ve `enable`: store seviyesinde memory yazma durumunu degistirir.
- View result'lari full free-text yerine preview + length + truncated formatini
  kullanir.
- Delete/clear/disable HIGH risk oldugu icin audit notu tasir ve onay
  istemeden store'a uygulanir.
- `HeadlessMemoryUI`, Phase 8 gercek tray/settings UI icin memory view,
  enable/disable ve delete event state sozlesmesini tutar; bu phase'te gercek
  Windows UI dependency'si eklenmedi.

Fake-first/test stratejisi:

- SQLite migration testleri legacy schema'dan Phase 7 schema'sina gecisi
  `tmp_path` ve deterministic clock ile dogrular.
- Memory write/read/delete/disable testleri `:memory:` veya temp SQLite store
  kullanir.
- `memory.manage` tests, `ToolBridge`, `SafetyPolicy`, `InMemoryAuditSink` ve
  `HeadlessMemoryUI` ile HIGH risk direct-run ve audit masking davranisini
  dogrular.
- Realtime personalization testi `FakeRealtimeTransport` kullanir; session
  update instructions icinde preference context'i gorulur ama gercek network
  yoktur.
- Orchestrator persistence testi `MockWakeWordProvider`, `FakeRealtimeTransport`,
  `FakeMicrophoneInput` ve `FakeSpeakerOutput` ile command history ve summary
  kaydini dogrular.

Gercek OpenAI API, gercek mikrofon/speaker, gercek wake word modeli, gercek
desktop automation, gercek WhatsApp send, gercek PowerShell execution, gercek
screen control ve destructive filesystem action'lar Phase 7 kapsaminda hala
yoktur.

## Phase 8 Tray UI ve Ayarlar

Phase 8, gercek Windows tray kutuphanesine hemen baglanmadan UI sozlesmesini,
restart sonrasi ayar kaliciligini ve gercek desktop shell icin adapter sinirini
kurar:

- `TrayApp`, `StatusModel` ve `TrayIndicator`; `idle`, `listening`, `active`,
  `sleeping`, `shutting_down` ve `error` gorunumlerini lifecycle state'i ve
  orchestrator error bilgisiyle esler.
- Quick action modeli `open_settings`, `show_memory`, `sleep`, `wake`,
  `export_diagnostics` ve `shutdown` eventlerini deterministic olarak tutar.
- `AtlasLifecycle.add_state_listener(...)`, tray placeholder'in lifecycle
  degisimlerini otomatik izlemesine izin verir.
- `SettingsController` ve `HeadlessSettingsUI`; model, wake word provider,
  audio input/output device, memory ve diagnostic limit ayarlarini validate
  edip settings store'a yazar.
- `atlas_settings.json`, secrets icermeyen persisted UI settings dosyasidir.
  `OPENAI_API_KEY` bu dosyadan okunmaz. Process env en yuksek onceliktedir,
  sonra settings JSON, sonra `.env`, sonra default degerler gelir.
- `DiagnosticExporter`, log/status/settings export'unu `atlas.diagnostics.v1`
  JSON bundle olarak yazar; max file count, per-file bytes ve total bytes
  limitlerini uygular ve Phase 6 masking/sanitize katmanini kullanir.
- Gercek Windows shell icin karar `pystray` + `pywebview`: `pystray` tray
  icon/menu, `pywebview` settings/memory/diagnostics window icin secildi.
  Kutuphaneler default dependency degildir; `desktop` optional dependency grubu
  altindadir. `OptionalWindowsDesktopShellAdapter`, lazy import ile pystray
  icon/menu status sync, quick action callback iletimi ve pywebview settings/
  diagnostics result window sinirini tasir.
  App bootstrap `ATLAS_DESKTOP_SHELL_BACKEND` veya `--shell-backend` ile real
  backend secimini destekler; dependency eksiginde default davranis kontrollu
  headless fallback'tir.
  Kaynaklar: [pystray usage](https://pystray.readthedocs.io/en/latest/usage.html),
  [pywebview guide](https://pywebview.idepy.com/en/guide/).
- Settings UI icin `atlas/audio/devices.py` altinda `AudioDeviceEnumerator`
  protokolu, deterministic `HeadlessAudioDeviceEnumerator` ve lazy
  `SoundDeviceAudioDeviceEnumerator` eklendi. View model input/output device
  catalog ve enumeration error bilgisini tasir.
- Diagnostic UX icin `DiagnosticExportPlan`, `DiagnosticLogSource` ve
  `build_diagnostic_export_plan(...)` eklendi. Varsayilan package path'i
  `ATLAS_DIAGNOSTIC_EXPORT_PATH` altinda timestamp'li
  `atlas-diagnostics-...json` dosyasidir; audit log ve ekstra log kaynaklari
  listelenir.
- `TrayApp.handle_quick_action(...)`, diagnostics quick action'ini runtime
  status/settings/log kaynaklariyla masked ve bounded bundle uretimine
  baglamaya basladi.
- Pywebview settings penceresi `SettingsController.save(...)` callback sinirina
  baglandi; memory privacy action'lari `memory.manage` tool'u uzerinden onay
  istemeden persistent store'a uygulanir.
- Memory privacy view action'i ayri pywebview result/detail penceresinde status,
  preference, command history ve summary preview'larini gosterir. Disable,
  delete_all ve benzeri HIGH risk action'lar onay istemeden store'a uygulanir.
- Pywebview confirmation penceresi legacy adapter sinirinda korunur; product
  runtime memory ve shutdown akislarinda pending confirmation penceresi acmaz.
  Shutdown quick action onay istemeden lifecycle `shutting_down` durumuna gecer.
- Diagnostic result penceresi export path, package location, source count,
  included/missing/truncated source id'leri, source summary ve source-level
  byte/truncation detaylarini gosterir; bounded/masked export davranisi
  korunur.
- Final shell polish ile settings save sonucu kaydedilen alanlar veya validation
  hatalari status panelinde daha net gorunur; memory aksiyon butonlari ve
  diagnostics limit alanlari daha okunurdur.
- Memory privacy snapshot listeleri preference, command history ve conversation
  summary tablolarina ayrildi; bos listeler acik empty state metinleriyle
  gosterilir.

Fake-first/test stratejisi:

- `test_phase8_tray_settings.py`, settings persistence, lifecycle-tray sync,
  desktop shell boundary, fake pystray/pywebview adapter davranisi, audio device
  catalog, quick action eventleri, memory result/detail, confirmation boundary
  ve pending listesi, fake real-shell smoke sozlesmesi ve bounded masked
  diagnostic export akisini temp dosya ve fake clock ile dogrular.
- Gercek API, gercek audio device, gercek Windows tray/window dependency'si ve
  desktop automation yoktur.

## Phase 17 Release Hardening

Phase 17, yeni urun ozelligi eklemeden release oncesi paketleme, path,
startup, diagnostics, first-run ve smoke davranislarini sertlestirir.

### Paketleme: PyInstaller --onedir

PyInstaller `--onedir` stratejisi korunur:

```text
dist/atlas-assistant/
|-- atlas-assistant.exe
|-- _internal/
`-- .env.example
```

Build komutu:

```powershell
python scripts/build.py
python scripts/build.py --skip-smoke
python -m PyInstaller atlas.spec --noconfirm
```

Bundle icinde `desktop` extra (`pystray`, `pywebview`) ve wake/speech
dependency'leri (`openwakeword`, `vosk`) zorunlu degildir. `desktop` extra yoksa
real shell secimi kontrollu headless fallback'e duser; fallback kapatilirsa CLI
acik hata ile cikar. Wake word veya speech paketi/modeli yoksa mock fallback
korunur. Fake audio default oldugu icin `sounddevice` veya cihaz problemi
release smoke'u bozmaz.

### Path Karari

| Mod | Runtime kok | User data kok | Override |
| --- | --- | --- | --- |
| Dev/source | `Path.cwd()` | `Path.cwd()` | `ATLAS_USER_DATA_DIR` |
| Frozen/PyInstaller | `sys.executable` parent | `%LOCALAPPDATA%\Atlas` | `ATLAS_USER_DATA_DIR` |

Frozen modda `.env`, `atlas_settings.json`, `atlas_memory.sqlite3`, `atlas.log`,
`atlas_audit.jsonl`, `atlas_telemetry.jsonl` ve `diagnostics/` bundle/repo icine
yazilmaz. Relative path override'lari user data kokune cozulur; absolute path
override'lari aynen kullanilir. `ATLAS_ENV_FILE` yalnizca `.env` dosyasini override eder.
`OPENAI_API_KEY` sadece process env veya `.env` icinden okunur; settings
JSON'dan okunmaz ve settings JSON'a yazilmaz.

### Release Smoke Testi

```powershell
python -m atlas.app.main --release-smoke
.\dist\atlas-assistant\atlas-assistant.exe --release-smoke
```

Smoke testi temp user-data kokunde ve fake-first calisir. Dogrulanan kapsam:

1. Config load.
2. Safe defaults: headless shell, fake audio, Realtime mock mode.
3. Settings, memory, telemetry, diagnostics ve log pathlerinin user-data altina cozulmesi.
4. Memory SQLite open/close.
5. Diagnostic export path planlama.
6. Local telemetry path, masking, P95 summary ve disabled davranisi.
7. Desktop shell dependency missing fallback ve explicit error modu.
8. Wake-word/speech optional dependency missing fallback.
9. API key yokken crash-free mock wake startup.
10. Settings ve diagnostics export icinde secret/API key kalmamasi.
11. Startup shortcut target, working directory, args ve Startup folder path'i.

Basarili smoke `Atlas release smoke OK.` yazar ve exit code `0` doner. Hata
durumunda hangi check'in bozuldugunu listeler ve exit code `2` doner.

### Release Readiness

```powershell
python -m atlas.app.main --release-readiness
.\dist\atlas-assistant\atlas-assistant.exe --release-readiness
```

Readiness komutu fake-first calisir: gercek Realtime network'u acmaz, audio
stream baslatmaz, desktop shell launch etmez ve Startup shortcut mutate etmez.
Config/path/secret/fallback/startup/diagnostics/telemetry durumunu raporlar;
gercek Windows uzerinde denenmesi gereken tray, audio, wake-word, Realtime,
startup ve diagnostics adimlarini `MANUAL` olarak listeler. Hard failure yoksa
exit code `0`, duzeltilmesi gereken release adayi problemi varsa `2` doner.

Detayli manuel checklist: `docs/phase19_release_candidate_qa.md`. Phase 20
sonuc kaydi `docs/phase20_real_windows_qa_results.md` icinde tutulur; v1.0
release gate ve known issues handoff'u `docs/v1_release_checklist.md`
dosyasindadir.

### First Run Checklist

1. Bundle'i ac: `dist\atlas-assistant\atlas-assistant.exe`.
2. Ilk calistirmadan once API key zorunlu degil; Atlas Realtime'i kapali/mock
   modda tutar ve crash etmez. Bu safe mode cevap vermez; runtime artik
   eksik API key, mock wake word ve fake audio durumunu console'da aciklar.
3. Gercek Realtime istenirse `%LOCALAPPDATA%\Atlas\.env` olustur veya
   `ATLAS_ENV_FILE` ile baska bir ignored/local dosya goster; `OPENAI_API_KEY`
   degerini tracked dosyalara yazma.
4. Varsayilan model preset `GPT Mini`, voice input mode `wake_word`, audio mode
   fake ve shell backend `headless` kalir.
5. Real shell istenirse `desktop` extra kur ve
   `ATLAS_DESKTOP_SHELL_BACKEND=pystray_pywebview` kullan.
6. Real audio istenirse once `python -m atlas.app.main --live-audio-check`,
   sonra manuel olarak `ATLAS_AUDIO_FAKE_MODE=false` ile cihaz kontrolu yap.
7. Sorun varsa once `--release-smoke`, sonra diagnostics export kullan.

### Windows Startup Shortcut

Startup folder shortcut stratejisi korunur:

- Yonetici yetkisi gerektirmez.
- `Win+R -> shell:startup` ile kullanici tarafindan gorulur ve kaldirilabilir.
- Frozen modda target `atlas-assistant.exe`, working directory exe klasorudur.
- Dev modda target `sys.executable`, args `-m atlas.app.main`, working directory
  shortcut install komutunun calistigi proje dizinidir.
- `install_startup_shortcut(overwrite=False)` mevcut shortcut'i oldugu gibi
  birakir. `remove_startup_shortcut()` yalnizca beklenen
  `Atlas Assistant.lnk` dosyasini kullanici Startup klasoru icinden siler.

```python
from atlas.packaging.startup import (
    install_startup_shortcut,
    remove_startup_shortcut,
    is_startup_enabled,
)
```

### Known Issues / Recovery

- API key yoksa gercek Realtime kapali kalir; bu beklenen first-run durumudur.
- `%LOCALAPPDATA%\Atlas\.env` yoksa frozen exe safe defaults ile acilir:
  Realtime mock, wake word mock ve fake audio. Bu mod test-safe'tir ama sesli
  cevap vermez; runtime setup hint'lerini takip et.
- Hoparlor sesi mikrofona geri girerse barge-in gibi algilanabilir. Phase 20
  echo guard mikrofonu assistant playback boyunca pause eder, `response.done`
  sonrasinda local playback drain bekler ve server auto-interrupt yerine
  client-controlled interrupt kullanir; en iyi sonuc icin kulaklik veya
  echo-canceling mikrofon kullan.
- `desktop` extra yoksa real tray/window yerine headless fallback kullanilir.
  Acik hata gormek icin `--no-shell-fallback` kullan.
- Wake word real mode icin `openwakeword` veya `vosk` paketi ve lokal model
  gerekir. Paket/model yoksa mock fallback aktif kalir.
- Audio cihaz secimi yoksa sistem varsayilani kullanilir. Cihaz bulunamazsa
  release smoke bozulmaz; real stream probe icin `--live-audio-check` kullan.
- Diagnostics export bounded ve masked kalir; secret veya tam kullanici metni
  export'a full yazilmamalidir.
- Telemetry local ve masked kalir; raw telemetry event dosyasi diagnostics
  bundle'a eklenmez, sadece metric summary eklenir.

Fake-first/test stratejisi:

- `test_phase9_packaging.py` eski packaging/startup sozlesmesini korur.
- `test_phase17_release_hardening.py` frozen/dev path resolution, startup
  idempotency, optional dependency fallback, settings/diagnostics secret
  guvenligi ve release smoke kapsamlarini gercek cihaz/API/desktop olmadan
  dogrular.

## Phase 18 Local Telemetry

Phase 18, Atlas'in hiz ve hata oranini internet'e veri gondermeden olcmek icin
local product metrics katmani ekler:

- `LocalTelemetryStore`, `atlas.telemetry.v1` JSONL eventlerini bounded event
  count ve max file size ile tutar.
- Metric payload'lari mevcut masking/sanitize sinirindan gecer; API key/token
  gibi secret'lar `[REDACTED]` olur, user text/command/transcript/prompt
  alanlari preview + length formatina cevrilir.
- Summary; event count, event type counts, crash count, reconnect count,
  confirmation count ve numeric `*_ms` alanlari icin P95 latency degerlerini
  uretir.
- Conversation orchestration latency/reconnect/transport error eventlerini,
  confirmation manager confirmation lifecycle eventlerini ve global crash
  reporter crash eventlerini telemetry store'a yazabilir.
- `DiagnosticExporter`, raw telemetry JSONL dosyasini export'a koymaz; sadece
  masked summary alanini diagnostic bundle'a ekler.
- `test_phase18_local_telemetry.py`, masked bounded write, disabled telemetry,
  config/settings path, confirmation metrics, crash metrics ve diagnostics
  summary davranislarini fake-first dogrular.

## Phase 19 Release Candidate QA

Phase 19, release adayini gercek Windows makinede dogrulamak icin kod tarafinda
test-safe readiness kapisi ve dokumante edilmis manuel runbook ekler:

- `atlas.packaging.readiness`, release adayinin config/path/secret/realtime/
  audio/wake-word/desktop/startup/diagnostics/telemetry durumunu `PASS`, `WARN`,
  `FAIL` ve `MANUAL` olarak raporlar.
- `--release-readiness`, fake-first calisir ve real API key, real audio device,
  real desktop shell veya Startup shortcut mutasyonu gerektirmez.
- `docs/phase19_release_candidate_qa.md`, real tray/window, audio stream,
  wake-word, Realtime voice, push-to-talk, Startup shortcut, diagnostics ve
  telemetry kontrollerini manuel QA checklist olarak toplar.
- `test_phase19_release_candidate_qa.py`, readiness komutunun fake-first
  kaldigini, real Realtime key yoksa hard fail verdigini ve secret degerleri
  output'a yazmadigini dogrular.

## Phase 20 Real Windows QA Kaydi ve v1.0 Handoff

Phase 20, Phase 19 runbook'unu release kararina baglayan takip katmanidir:

- `docs/phase20_real_windows_qa_results.md`, source/frozen smoke-readiness
  sonucunu ve real Windows tray/window, audio, wake-word, Realtime voice,
  push-to-talk, Startup, diagnostics ve telemetry manual QA sonucunu kaydetmek
  icin tek artifact'tir.
- `docs/v1_release_checklist.md`, v1.0 release gate'lerini, Phase 20'den
  tasinacak known issue'lari ve release handoff kararlarini toplar.
- Gercek `OPENAI_API_KEY`, real audio device, `desktop` extra veya Startup
  shortcut mutation gerektiren adimlar otomasyona alinmadi; yalnizca acik
  manual checklist olarak kaldilar.
- `test_phase20_release_docs.py`, bu dokumanlarin manual QA kapilarini ve
  fake-first guvenlik notlarini tasidigini dogrular.

## Phase 21 Wake-Word UI ve Kontrollu Aksiyon Plani

Phase 21 aktif urun yonudur. Ayrintili plan:
`docs/phase21_wake_word_ui_control_plan.md`.
Phase 22 bilgisayar/app kontrol plani:
`docs/phase22_controlled_computer_app_actions_plan.md`.
Phase 23+ live screen ve agentic app control plani:
`docs/phase23_live_screen_agentic_app_control_plan.md`.

Hedefler:

- Atlas idle durumdayken full Realtime API session acik kalmaz.
- Local `hey atlas` wake word duyulunca bounded Realtime conversation baslar.
- Session bitince Atlas wake-word listening'e geri doner.
- Modern ana asistan UI'i status, model preset, voice mode, bas-konus,
  activity feed, retry/recovery ve diagnostics kontrollerini tasir.
- Bas-konus UI icinden off/hold/toggle olarak acilip kapatilabilir.
- Browser ve desktop uygulama islemleri typed, whitelisted, app-specific ve
  fake-first adapterlerle genisletilir.

Guvenlik sinirlari:

- Real API key, real audio stream, real browser/desktop mutation ve Startup
  mutation unit testlere alinmaz.
- `--live-realtime-now` manual QA/debug bypass olarak kalir; product default
  wake-word-first davranistir.
- Raw click/type/hotkey veya genel ekran kontrolu typed allowlist, active-window
  scope ve audit siniri disinda eklenmez; Atlas onay istemeden calisir.

21B sonucu:

- Normal runtime `wake_word` veya PTT modunda idle Realtime preconnect acmaz.
- Wake word aktif session baslatir; aktif session sirasinda yeni wake event'i
  ikinci session acmaz.
- Wake session idle timeout ile kapanir ve listener tekrar `listening` olur.
- PTT response tamamlaninca Realtime session kapatilir; PTT idle durumda full
  session birakmaz.
- Recoverable transport error session'i kapatir, wake listening'e doner ve
  hatayi status/log tarafinda gorunur birakir.
- Yeni fake-first test: `atlas/tests/test_phase21b_wake_word_runtime.py`.

21C sonucu:

- Ana Atlas penceresi artik daily-use yuzeydir: state, connection, wake-word
  setup/fallback, model preset, voice mode, PTT button state, activity feed, son
  tool/action sonucu, last error/retry, diagnostics export ve
  settings/memory/diagnostics shortcut'lari gorunur.
- Voice mode secimi ve model preset secimi existing settings controller
  uzerinden non-secret settings JSON'a yazilir; `OPENAI_API_KEY` settings
  tarafindan yazilmaz.
- Headless ve fake pywebview testleri callback/state sozlesmesini dogrular;
  gercek desktop automation unit testlere girmez.
- UI retry/recovery, `wake_word` veya PTT urun modlarinda idle Realtime
  preconnect acmaz; manual/debug preconnect siniri korunur.

21D sonucu:

- Ana penceredeki voice mode secimi artik `Wake word`, `PTT hold`,
  `PTT toggle` ve `Manual` olarak net gorunur; secim `SettingsController`
  uzerinden non-secret settings JSON'a yazilir.
- Hold mode pointer down ile capture baslatir, pointer up ile input turn'u
  commit eder; toggle mode click ile ilk basista capture, ikinci basista
  commit/response akisini tetikler.
- Wake-word ve manual modlarda PTT button disabled/off davranisi gosterir;
  manual mod debug/manual sinirinda kalir.
- PTT listening/responding/error state'leri status model ve activity feed'e
  yansir; response error durumunda PTT error state'i gorunur ve session
  bounded sekilde kapanir.
- Ana pencere fake shell API'sinde PTT cancel callback'i vardir; cancel/reset
  Realtime session'i acik birakmadan idle state'e doner.
- Runtime settings save listener'i, voice mode/model degisikliklerini calisan
  orchestrator ve PTT controller config'ine yansitir; wake-word-first idle
  preconnect davranisi korunur.

21E sonucu:

- `browser.controlled_action`, typed `open_url`, `search_web` ve
  `search_youtube` aksiyonlarini default browser veya Chrome/Edge/Firefox/
  Brave hedefleriyle calistirir; URL'ler `http`/`https` policy'sinden gecer.
- `app.controlled_action`, whitelist-only `open_app` ve workspace/home altinda
  mevcut klasor gerektiren `open_vscode_project` akislarini sunar.
- Fake-first testler real browser/app acmadan Chrome'da YouTube arama, default
  URL validation, whitelisted app launch ve VS Code proje path policy
  davranisini dogrular.
- Phase 22 oncesi raw screen/keyboard/mouse automation kapaliydi; Phase 22'de
  active-window scoped typed desktop automation onay istemeden baslatildi.

22 sonucu:

- `system.control`, ses arttir/azalt/set/mute, Bluetooth settings/status ve
  onaysiz Bluetooth on/off aksiyonlarini typed allowlist ile sunar.
- `desktop.automation`, aktif pencere click/type/key/hotkey, close tab/window
  ve media key aksiyonlarini onay istemeden, audit'li ve fake-first sinirda
  calistirir.
- `app.desktop_action`, Chrome tab/search/navigation, WhatsApp chat search/new
  chat ve Spotify play/pause/next/previous semantic aksiyonlarini fake-first
  adapterlerle dogrular.
- Daha derin Chrome DOM click/tab enumeration ve WhatsApp/Spotify element-level
  kontrolu future extension/DevTools veya Windows UI Automation adapter
  kapsamindadir.

## Phase 23+ Live Screen ve Agentic App Control Plani

Phase 23+ hedefi Atlas'i ekrani anlayarak uygulama icinde islem yapabilen
guclu bir kisisel asistana donusturmektir. Atlas, kullanici izniyle canli ekran
baglami okuyacak; aktif pencere, UI Automation/accessibility tree, OCR metni ve
gorsel sahne bilgisini birlestirerek app-specific tool olmayan durumlarda bile
islem yapabilecektir. Phase 23 foundation source dilimleri tamamlandi:
`screen.observe`, config/settings persistence, fake-first `atlas/vision`
provider sozlesmeleri, UI indicator ve pause/resume kontrolu artik vardir.
Phase 24 ilk fake-first source slice'i ile `ScreenScene`, fake UIA/
accessibility provider, fake OCR/text uyumu, masked accessibility elementleri,
deterministic element candidate search ve `ui.inspect` foundation'i eklendi.
Phase 24 ikinci fake-first source slice'i ile confidence policy zenginlesti:
exact/case-insensitive/partial-token/fuzzy-ish matching, role-only ve
role+query scoring, disabled element penalty, focused/enabled/bounds/source
koruyan safe candidate payload ve no-match/low-confidence/ambiguous structured
sonuclari artik `ui.inspect` payload'inda gorunur. Spotify-like, WhatsApp-like,
browser-like ve secret-like fake scene fixture'lari eklendi.
Phase 25 ilk fake-first foundation slice'i ile `TaskPlan`, `ActionStep`,
`app.agentic_action`, fake executor/verifier contract'i, max-step/
max-duration guard'lari ve structured stop/recovery payload'lari eklendi.
Spotify-like acceptance flow'u observe -> search edit bulma -> fake type text
-> result/play/verify trace'i uretir. Gercek Windows UIA/OCR/capture adapter'i,
screenshot byte dump, real click/type/hotkey veya app mutation henuz yoktur.
Phase 26 source slice'lari ile `app.agentic_action` Spotify'a ek olarak
Chrome/Edge browser search/page verify, WhatsApp chat search/draft/
read-visible-summary, File Explorer folder/search/open-visible-file,
VS Code project/file/terminal focus ve YouTube/web media search/video/media
verify common app pack akislari uretir; `app_context` plan payload'ina
app-specific state ekler ve stop/recovery adaylari yine confidence-based
candidate search uzerinden dondurulur.

Modern calisma modeli:

1. Once semantic tool veya app-specific adapter kullan.
2. Yoksa Windows UI Automation/accessibility element'lerini kullan.
3. Yetmezse OCR/vision ile ekrandaki hedefi bul.
4. Son care olarak active-window scoped coordinate action kullan.
5. Her adimdan sonra ekrani tekrar oku ve sonucu verify et.

Planlanan fazlar:

- Phase 23: Live screen context foundation, masked `screen.observe`, active
  window metadata, screen context UI indicator ve pause/resume. Fake provider,
  settings persistence ve unit testlerle tamamlandi.
- Phase 24: UIA/OCR scene model, `ui.inspect`, element targeting ve confidence
  policy. Fake-first scene/inspect/candidate foundation, ambiguity/
  low-confidence policy ve richer fake app fixtures tamamlandi.
- Phase 25: Vision-guided action loop, `TaskPlan`, bounded/cancel edilebilir
  observe-act-observe fake executor. Ilk foundation slice tamamlandi.
- Phase 26: Spotify, Chrome/Edge, WhatsApp, File Explorer, VS Code ve
  YouTube/web media common app packs fake-first source dilimleri tamamlandi.
- Phase 27: Workflow memory ve secret saklamayan routine'ler.
- Phase 28: App automation benchmark, sensitive-screen QA ve release artifact.
- Phase 29: Event-driven sampling, model routing, latency/CPU budget ve crash
  recovery.
- Phase 30: Gunluk bilgisayar islerini verified agentic control ile tamamlayan
  guclu Atlas release'i.

Referans acceptance ornegi: Atlas'in Spotify search tool'u olmasa bile
"Spotify'da Daft Punk Get Lucky ara ve cal" isteginde Spotify'i acmasi, ekranda
arama alanini bulmasi, metni yazmasi, sonucu acmasi ve playback durumunu verify
etmesi. Mevcut Phase 25/26 slice'i bu akisi ve ilk browser/WhatsApp pack
akislarini yalnizca plan/fake execution trace olarak dondurur; real desktop
mutation manual QA kapilari disinda kapali kalir.

## Historical Phase 9 Windows Paketleme ve Startup

Bu bolum tarihsel Phase 9 karar kaydidir. Phase 17 path karari yukaridadir:
frozen release mutable dosyalari artik bundle root yerine user data kokune
cozer.

Phase 9, uygulamayi tek klasor halinde dagitilabilir bir Windows bundle'ina
donusturur ve bilgisayar acilisinda otomatik baslatma altyapisini kurar.

### Paketleme: PyInstaller --onedir

PyInstaller `--onedir` modu secildi. Bundle layout:

```
dist/atlas-assistant/
├── atlas-assistant.exe        ← frozen entry point
├── _internal/                 ← Python runtime + deps
├── .env.example               ← template
├── .env                       ← kullanici olusturur (API key)
├── atlas_settings.json        ← runtime settings (auto-created)
├── atlas_memory.sqlite3       ← memory store (auto-created)
└── diagnostics/               ← diagnostic exports (auto-created)
```

Build komutu:

```powershell
# Tek adimda: lint → test → bundle → smoke
python scripts/build.py

# Sadece bundle (smoke atla)
python scripts/build.py --skip-smoke

# Manuel PyInstaller
python -m PyInstaller atlas.spec --noconfirm
```

Bundle icinde opsiyonel dependency'ler (pystray, pywebview, openwakeword, vosk)
**dahil edilmez**; temel bundle yalnizca zorunlu runtime'i icerir.

### Release Smoke Testi

Paketlenmis veya source haliyle calistirma:

```powershell
# Source'dan
python -m atlas.app.main --release-smoke

# Frozen bundle'dan
.\dist\atlas-assistant\atlas-assistant.exe --release-smoke
```

Smoke testi su adimlari dogrular (gercek API/audio/desktop yok):

1. Config loading (`.env` / `atlas_settings.json`)
2. Headless desktop shell adapter bootstrap
3. Tool registry construction (≥7 default tool)
4. ToolBridge + confirmation manager wiring
5. Memory service open/close (temp SQLite)
6. Mock wake-word trigger → lifecycle transition
7. Startup shortcut path resolution
8. Bundle root resolution
9. Clean exit → **exit 0** (basarili) veya **exit 2** (hata)

### .env ve Settings Konum Davranisi

| Mod | Base dizin | Override |
|-----|:----------:|:--------:|
| **Dev** (source) | `Path.cwd()` | — |
| **Frozen** (PyInstaller) | `sys.executable` parent | `ATLAS_ENV_FILE` |

Frozen modda `.env`, `atlas_settings.json`, `atlas_memory.sqlite3` ve
`diagnostics/` exe'nin bulundugu dizine cozulur. `OPENAI_API_KEY` yalnizca
`.env` veya process env ile verilir; settings JSON'dan okunmaz.

### Windows Startup Shortcut

Startup folder shortcut stratejisi secildi (Task Scheduler yerine):

- Yonetici yetkisi gerektirmez.
- `Win+R → shell:startup` ile kullanici kolayca bulup kaldirabilir.
- COM (WScript.Shell) + PowerShell fallback ile `pywin32` zorunlu degil.

```python
from atlas.packaging.startup import (
    install_startup_shortcut,   # .lnk olusturur → Path
    remove_startup_shortcut,    # .lnk siler → bool
    is_startup_enabled,         # .lnk var mi? → bool
)
```

Kullanici kurulumu:

```powershell
# Bundle dizininde .env olustur
Copy-Item .env.example .env
# .env icinde OPENAI_API_KEY doldur

# Calistir
.\atlas-assistant.exe

# Bilgisayar acilisinda otomatik baslatma (opsiyonel, Python ile)
python -c "from atlas.packaging.startup import install_startup_shortcut; install_startup_shortcut()"
```

Fake-first/test stratejisi:

- `test_phase9_packaging.py`: bundle root resolution (frozen vs dev), user-data
  path, startup shortcut enable/remove, release smoke ve `--release-smoke` CLI
  flag davranislarini gercek PyInstaller build veya gercek shortcut olusturma
  olmadan deterministik dogrular.

## Mevcut Tool'lar

- `app.launch`: Whitelist + Windows/PATH discovery ile sinirli app acma.
- `browser.open_url`: Validated `http`/`https` URL'yi default browser'da acma.
- `browser.controlled_action`: Typed `open_url`, `search_web` ve
  `search_youtube` aksiyonlari; default browser veya whitelisted Chrome/Edge/
  Firefox/Brave hedefleri, fake-first launcher siniri.
- `app.controlled_action`: Typed `open_app` ve `open_vscode_project`
  aksiyonlari; whitelisted app alias'lari ve workspace/home altindaki mevcut
  VS Code proje klasorleri.
- `system.control`: Ses arttir/azalt/set/mute, Bluetooth ayarlari/status ve
  onaysiz Bluetooth on/off allowlist aksiyonlari.
- `desktop.automation`: Aktif pencere click/type/key/hotkey, close tab/window
  ve media key aksiyonlari; onay istemez.
- `app.desktop_action`: Chrome, WhatsApp, Spotify ve active window icin
  semantic hotkey/text/media aksiyonlari.
- `screen.observe`: Screen context acik ve paused degilken fake provider
  uzerinden aktif pencere metadata'si, screenshot metadata'si ve masked visible
  text preview dondurur; kapali/paused modda provider cagirmaz, full screenshot
  dump veya kayit yoktur.
- `ui.inspect`: Screen context acik ve paused degilken fake `ScreenScene`
  dondurur: active window, metadata-only screenshot bilgisi, masked OCR/text
  blocks, masked fake accessibility elements, source availability/privacy
  metadata ve optional `query`/`role`/`limit` candidate search. Candidate
  payload `target_found`, `ambiguous`, `top_confidence`, `reason` ve safe
  candidates listesi tasir; no-match, low-confidence ve ambiguous durumlari
  mutation yapmadan ayrilir. Mouse/keyboard, app mutation veya full screenshot
  bytes yoktur.
- `app.agentic_action`: Phase 25/26 fake-first action loop ve common app packs.
  Bounded
  `goal`, `target_app`, `allowed_actions`, `max_steps`,
  `max_duration_seconds`, `verification_target` ve optional `app_context`
  alir; Spotify, Chrome/Edge browser, WhatsApp, File Explorer, VS Code ve
  YouTube/web media fake pack akislari icin `TaskPlan`, pack metadata, fake
  execution trace ve verifier sonucu dondurur.
  Disabled/paused, ambiguous, low-confidence, wrong-window, sensitive-screen,
  max-step, max-duration, disallowed-action ve cancel durumlarinda real mutation
  yapmadan structured stop/recovery payload'i dondurur.
- `youtube.search`: YouTube search veya canonical video watch URL akisi.
- `filesystem.open_folder`: User-home altindaki mevcut klasoru acma; dosya
  silme/tasima/yazma yok.
- `whatsapp.message`: Manuel draft bilgisi hazirlar; gercek send disabled ve HIGH risk.
- `powershell.disabled`: Allowlist adapter plani var, execution yok.
- `screen.placeholder`: Legacy passive/control risk modeli var, screen access
  yok; Phase 23+ yeni live screen context ve agentic action planina tasinir.
- `memory.manage`: SQLite memory status/view, allowlist'li preference yazma,
  command history/summary snapshot'i, delete/clear ve enable/disable kontrolleri.

## Sonraki Branch Plani

1. Phase 27 workflow memory icin app pack state payload'larini secret
   saklamadan routine/preference modeline hazirla.
2. Phase 22 controlled computer/app action manual QA sonucunu release kaniti
   olarak koru ve real API/audio/desktop/screen mutation adimlarini explicit
   manual QA disinda calistirma.
