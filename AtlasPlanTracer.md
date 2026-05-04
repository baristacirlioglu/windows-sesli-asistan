# AtlasPlanTracer

Son guncelleme: 2026-05-04

Bu dosya plan takibidir. Yeni sohbette once bu dosya okunmali; sonra
`CurrentState.md` ve `FullAtlasImplementationPlan.md` ile durum dogrulanmalidir.

## Mevcut Asama

Phase 0 tamamlandi ve dogrulandi. Proje artik Atlas ismiyle devam ediyor.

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

## Aktif Durum

Phase 0 dogrulamasi tamamlandi.

- `python -m ruff check .` basarili.
- `python -m pytest` basarili; 17 test gecti.
- `python -m atlas.app.main --mock-trigger` basarili.
- Eski isim taramasi bos dondu.

## Kesin Sonraki Asama

Phase 1: OpenAI Realtime client connection adapter'i implemente edilecek.

Siradaki net adimlar:

1. Resmi ve guncel OpenAI Realtime dokumantasyonunu kontrol et.
2. Bagimlilik kararini ver ve `pyproject.toml` icine ekle.
3. `atlas/realtime/client.py` icinde gercek connection/transport katmanini ekle.
4. `atlas/realtime/session.py` ve event modellerini gercek oturum akisina gore
   genislet.
5. Tool schema gonderimi ve tool call handling akisini `ToolBridge` ile bagla.
6. API key yokken mock/skeleton modun korunmasini test et.
7. Fake transport ile unit testleri ekle.
8. README, `CurrentState.md` ve bu tracer'i guncelle.

## Karar Kaydi

- Asistan adi: Atlas.
- Wake phrase: `Hey Atlas`.
- Config prefix: `ATLAS_`.
- Paket adi: `atlas`.
- Real API, real audio ve real desktop automation isleri adapter sinirlari
  tamamlanmadan dogrudan eklenmeyecek.

## Yeni Sohbet Baslangic Checklist'i

1. `CurrentState.md` oku.
2. `FullAtlasImplementationPlan.md` oku.
3. `AtlasPlanTracer.md` oku.
4. `git status --short` calistir.
5. Eski isim taramasi yap ve hicbir sonuc kalmadigini kontrol et.
6. Aktif sonraki is olarak Phase 1 Realtime client connection'a basla.

## Acik Sorular

- Realtime entegrasyonunda hangi resmi client/transport yaklasimi secilecek?
- Gercek wake word icin openWakeWord mu, farkli offline provider mi kullanilacak?
- Windows audio pipeline'i icin hangi kutuphane tercih edilecek?
- Confirmation UI once tray uzerinden mi, ayrik pencere uzerinden mi gelecek?
