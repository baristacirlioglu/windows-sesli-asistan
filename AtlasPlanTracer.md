# AtlasPlanTracer

Son guncelleme: 2026-05-04

Bu dosya plan takibidir. Yeni sohbette once bu dosya okunmali; sonra
`CurrentState.md` ve `FullAtlasImplementationPlan.md` ile durum dogrulanmalidir.

## Mevcut Asama

Phase 1 tamamlandi ve dogrulandi. Proje artik OpenAI Realtime WebSocket adapter
mimarisine sahip; default davranis hala mock/dev guvenli moddur.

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

## Aktif Durum

Phase 1 dogrulamasi tamamlandi.

- `python -m ruff check .` basarili.
- `python -m pytest` basarili; 33 test gecti.
- `python -m atlas.app.main --mock-trigger` basarili.
- Eski isim taramasi bos dondu.

## Kesin Sonraki Asama

Phase 2: Ses giris/cikis pipeline'i implemente edilecek.

Siradaki net adimlar:

1. Windows mikrofon capture adapter secimini yap.
2. Speaker/audio output adapter secimini yap.
3. Fake microphone ve fake speaker test adapterlerini ekle.
4. Realtime audio frame gonderimi icin adapter sinirini tasarla.
5. Gelen audio playback ve backpressure davranisini belirle.
6. Device selection, sample rate ve buffer ayarlarini config'e al.
7. Barge-in/interrupt davranisini planla.
8. README, `CurrentState.md` ve bu tracer'i guncelle.

## Karar Kaydi

- Asistan adi: Atlas.
- Wake phrase: `Hey Atlas`.
- Config prefix: `ATLAS_`.
- Paket adi: `atlas`.
- Realtime transport: sync WebSocket adapter icin `websocket-client`.
- Realtime test transport: `FakeRealtimeTransport`, gercek network kullanmaz.
- Real API, real audio ve real desktop automation isleri adapter sinirlari
  tamamlanmadan dogrudan eklenmeyecek.

## Yeni Sohbet Baslangic Checklist'i

1. `CurrentState.md` oku.
2. `FullAtlasImplementationPlan.md` oku.
3. `AtlasPlanTracer.md` oku.
4. `git status --short` calistir.
5. Eski isim taramasi yap ve hicbir sonuc kalmadigini kontrol et.
6. Aktif sonraki is olarak Phase 2 ses giris/cikis pipeline'ina basla.

## Acik Sorular

- Gercek wake word icin openWakeWord mu, farkli offline provider mi kullanilacak?
- Windows audio pipeline'i icin hangi kutuphane tercih edilecek?
- Confirmation UI once tray uzerinden mi, ayrik pencere uzerinden mi gelecek?
