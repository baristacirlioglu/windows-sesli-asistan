# AtlasPlanTracer

Son guncelleme: 2026-05-04

Bu dosya plan takibidir. Yeni sohbette once bu dosya okunmali; sonra
`CurrentState.md` ve `FullAtlasImplementationPlan.md` ile durum dogrulanmalidir.

## Mevcut Asama

Phase 5 tamamlandi ve dogrulandi. Proje artik OpenAI Realtime WebSocket adapter
mimarisine, fake-first ses giris/cikis pipeline'ina, opsiyonel offline wake word
provider sinirina, conversation orchestration katmanina ve derinlestirilmis
guvenli tool implementasyon sinirlarina sahip; default davranis hala mock/dev
guvenli moddur.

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
  `send_message` HIGH risk confirmation ister ve onaydan sonra bile disabled
  kalir.
- `powershell.disabled`, gercek execution eklemeden HIGH risk disabled adapter
  siniri olarak saglamlastirildi; enabled command id listesi bostur.
- `screen.placeholder`, passive action'lari MEDIUM, control action'lari HIGH risk
  olarak modeller; gercek screenshot/OCR/click/type/hotkey yoktur.
- Tool schema, dynamic risk level, ToolResult data ve failure davranislari
  deterministic fake tests ile kapsandi.

## Aktif Durum

Phase 5 dogrulamasi tamamlandi.

- `python -m ruff format .` calisti.
- `python -m ruff check .` basarili.
- `python -m pytest` basarili; 71 test gecti.
- `python -m atlas.app.main --mock-trigger` basarili.

Degisen ana dosyalar:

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

## Kesin Sonraki Asama

Phase 6: Safety, audit ve confirmation UI.

Siradaki net adimlar:

1. Pending confirmations icin tray veya desktop UI kararini ver.
2. Audit log formatini ve ToolResult/audit event maskeleme kurallarini tanimla.
3. HIGH risk tool onay, iptal ve timeout akislarini UI'a bagla.
4. Kullanici onayi olmadan WhatsApp send, PowerShell execution ve screen control
   gibi gercek riskli adapterleri kapali tut.
5. Confirmation UI olmadan HIGH risk islem calismadigini testlerle genislet.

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
  execution ve screen control gercek calismaz.
- PowerShell stratejisi: Gelecekte sadece explicit allowlist `command_id`,
  structured args, HIGH risk confirmation ve audit log ile dusunulecek; su anda
  enabled command id yoktur.
- Screen stratejisi: Passive screen inspection MEDIUM, control actions HIGH risk
  olarak modellenir; gercek screenshot/OCR/click/type/hotkey adapteri Phase 5'te
  eklenmedi.
- Real API, real audio ve real desktop automation isleri adapter sinirlari ve
  kullanici onayi tamamlanmadan dogrudan eklenmeyecek.

## Yeni Sohbet Baslangic Checklist'i

1. `CurrentState.md` oku.
2. `FullAtlasImplementationPlan.md` oku.
3. `AtlasPlanTracer.md` oku.
4. `git status --short` calistir.
5. Eski isim taramasi yap ve hicbir sonuc kalmadigini kontrol et.
6. Aktif sonraki is olarak Phase 6 safety, audit ve confirmation UI'a basla.

## Acik Sorular

- Confirmation UI once tray uzerinden mi, ayrik pencere uzerinden mi gelecek?
