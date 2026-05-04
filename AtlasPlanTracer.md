# AtlasPlanTracer

Son guncelleme: 2026-05-04

Bu dosya plan takibidir. Yeni sohbette once bu dosya okunmali; sonra
`CurrentState.md` ve `FullAtlasImplementationPlan.md` ile durum dogrulanmalidir.

## Mevcut Asama

Phase 3 tamamlandi ve dogrulandi. Proje artik OpenAI Realtime WebSocket adapter
mimarisine ve fake-first ses giris/cikis pipeline'ina ek olarak opsiyonel
offline wake word provider sinirina sahip; default davranis hala mock/dev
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

## Aktif Durum

Phase 3 dogrulamasi tamamlandi.

- `python -m ruff format .` calisti.
- `python -m ruff check .` basarili.
- `python -m pytest` basarili; 52 test gecti.
- `python -m atlas.app.main --mock-trigger` basarili.

Degisen ana dosyalar:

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

## Kesin Sonraki Asama

Phase 4: Conversation orchestration implemente edilecek.

Siradaki net adimlar:

1. Wake word -> Realtime session baslatma akislarini orchestration katmaninda
   birlestir.
2. User audio/text, assistant audio/text ve tool result eventlerini tek akista
   koordine et.
3. `uyku moduna gec` komutunda session'i kapatip wake word dinlemeye don.
4. `kendini kapat` komutunda uygulamayi temiz kapat.
5. Error/retry stratejisini lifecycle state'leriyle uyumlu hale getir.

## Karar Kaydi

- Asistan adi: Atlas.
- Wake phrase: `Hey Atlas`.
- Config prefix: `ATLAS_`.
- Paket adi: `atlas`.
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
- Real API, real audio ve real desktop automation isleri adapter sinirlari
  tamamlanmadan dogrudan eklenmeyecek.

## Yeni Sohbet Baslangic Checklist'i

1. `CurrentState.md` oku.
2. `FullAtlasImplementationPlan.md` oku.
3. `AtlasPlanTracer.md` oku.
4. `git status --short` calistir.
5. Eski isim taramasi yap ve hicbir sonuc kalmadigini kontrol et.
6. Aktif sonraki is olarak Phase 4 conversation orchestration'a basla.

## Acik Sorular

- Confirmation UI once tray uzerinden mi, ayrik pencere uzerinden mi gelecek?
