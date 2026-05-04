# CurrentState

Son guncelleme: 2026-05-04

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
audio cihaz zorunlulugu, gercek wake word modeli, WhatsApp gonderimi,
PowerShell calistirma ve ekran kontrolu yapmaz. Phase 1 ile Realtime WebSocket
adapter'i eklendi. Phase 2 ile fake-first ses giris/cikis pipeline'i kuruldu,
ancak default akis mock/dev guvenli modda kalir.

## Mevcut Mimari

- `atlas/app`: config yukleme, logging, uygulama lifecycle'i ve bootstrap.
- `atlas/audio`: wake word katmani, mikrofon, hoparlor ve Realtime audio
  pipeline adapter arayuzleri.
- `atlas/realtime`: Realtime WebSocket/fake transport, client/session/event,
  instructions ve tool bridge katmani.
- `atlas/tools`: BaseTool, ToolRegistry, tool schema ve ilk tool implementasyonlari.
- `atlas/safety`: risk seviyeleri, safety policy ve confirmation yonetimi.
- `atlas/memory`: SQLite tabanli hafiza, tercih ve komut gecmisi skeletonlari.
- `atlas/ui`: tray ve status placeholder modulleri.
- `atlas/tests`: pytest testleri.

## Tamamlanan Isler

- Python packaging iskeleti kuruldu.
- `pytest` ve `ruff` kalite araclari pyproject icinde tanimli.
- `.env.example` Atlas env degiskenleri ile guncellendi.
- `AtlasConfig` config modeli olusturuldu.
- Config loader `.env` dosyasi ve process env degerlerini okuyabiliyor.
- Varsayilan model `gpt-realtime`, varsayilan wake word `hey atlas`.
- `AtlasLifecycle` ve `AtlasState` ile `idle`, `listening`, `active`,
  `sleeping`, `shutting_down` durumlari tanimli.
- Turkce komut normalizasyonu ile `uyku moduna gec` ve `kendini kapat`
  komutlari lifecycle'a baglandi.
- Wake word katmaninda `WakeWordProvider`, `WakeWordEvent`,
  `MockWakeWordProvider`, `WakeWordListener` ve
  `OptionalOpenWakeWordProvider` iskeleti var.
- Wake word listener phrase eslesmesi, confidence threshold ve cooldown
  kontrollerini yapiyor.
- Mock provider mikrofon gerektirmeden test ve lokal deneme sagliyor.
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
- Audio config degerleri `.env.example` ve `AtlasConfig` icine eklendi:
  sample rate, channel count, sample width, frame duration, buffer frames,
  input/output device ve fake mode.
- Gercek Windows audio dependency karari `sounddevice` olarak verildi ve
  `pyproject.toml` icine eklendi.
- Tool sistemi `BaseTool`, `ToolRegistry`, `ToolResult` ve Realtime schema
  uretimi ile hazirlandi.
- Mevcut tool'lar: `app.launch`, `browser.open_url`, `youtube.search`,
  `filesystem.open_folder`, `whatsapp.message`, `powershell.disabled`,
  `screen.placeholder`.
- Safety modeli `LOW`, `MEDIUM`, `HIGH` risk seviyeleri uzerinden calisiyor.
- HIGH risk islemler confirmation olmadan calismiyor.
- Memory tarafinda SQLite store, preferences ve command history skeletonlari var.
- UI tarafinda tray/status placeholderlari var.
- Testler tool registry, risk policy, app launcher, browser, wake word ve
  Realtime fake transport/client/event/tool-call davranislarini kapsiyor.
- Paket klasoru ve butun importlar eski paket adindan `atlas` adina tasindi.

## Bilinen Eksikler

- Gercek OpenAI Realtime WebSocket adapter'i var; default dev modda gercek
  network'e baglanmaz.
- Gercek mikrofon ve speaker adapter sinirlari var, ancak default fake mode'dur;
  gercek cihaz entegrasyonu bu phase'te uygulama lifecycle'ina baglanmadi.
- Barge-in/interrupt orchestration henuz yok.
- Offline `Hey Atlas` wake word modeli henuz entegre degil.
- Tray UI, confirmation UI ve status gostergeleri placeholder durumda.
- Tool'larin bir bolumu guvenlik nedeniyle skeleton veya disabled durumda.
- Memory katmani kalici kullanici tercihleri ve konusma ozetleri icin henuz
  uygulama akisina bagli degil.
- Paketleme, Windows startup ve installer akislarina henuz gecilmedi.

## Dogrulama Komutlari

```powershell
python -m ruff format .
python -m ruff check .
python -m pytest
python -m atlas.app.main --mock-trigger
```

## Son Degisen Dosyalar

Phase 2 kapsaminda degisen ana dosyalar:

- `atlas/audio/microphone.py`
- `atlas/audio/speaker.py`
- `atlas/audio/pipeline.py`
- `atlas/app/config.py`
- `atlas/realtime/client.py`
- `atlas/realtime/events.py`
- `.env.example`
- `pyproject.toml`
- `README.md`
- `atlas/tests/test_audio_microphone.py`
- `atlas/tests/test_audio_speaker.py`
- `atlas/tests/test_audio_pipeline.py`
- `atlas/tests/test_config_audio.py`
- `atlas/tests/test_app_main.py`

## Son Dogrulama

2026-05-04 tarihinde:

- `python -m ruff format .` calisti.
- `python -m ruff check .` basarili oldu.
- `python -m pytest` basarili oldu; 45 test gecti.
- `python -m atlas.app.main --mock-trigger` mock wake word akisini calistirdi.

## Kesin Sonraki Asama

Bir sonraki uygulama asamasi `FullAtlasImplementationPlan.md` icindeki Phase 3:
gercek offline wake word provider entegrasyonu.
