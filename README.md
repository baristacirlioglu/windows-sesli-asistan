# Windows Sesli Asistan

Bu repo, Windows uzerinde calisacak kisisel bir "Atlas" masaustu asistani icin
temiz ve test edilebilir mimari iskeleti icerir.

Bu branch bilincli olarak gercek Realtime API baglantisi, gercek wake word modeli,
WhatsApp gonderimi, PowerShell komut calistirma ve ekran kontrolu yapmaz. Amac,
sonraki branch'lerde bu parcalari guvenli adapter sinirlari icinde doldurabilmek.

## Proje Hafizasi

Yeni bir calismaya baslamadan once su dosyalari oku:

- `CurrentState.md`: projenin guncel ozeti.
- `FullAtlasImplementationPlan.md`: tam Atlas implementation plani.
- `AtlasPlanTracer.md`: son yapilan is, mevcut asama ve kesin sonraki adim.

## Mimari

- `atlas/app`: config, logging ve uygulama yasam dongusu.
- `atlas/audio`: wake word, mikrofon ve hoparlor adapter arayuzleri.
- `atlas/realtime`: OpenAI Realtime API icin client/session/event/tool bridge skeletonlari.
- `atlas/tools`: BaseTool, ToolRegistry ve ilk guvenli tool implementasyonlari.
- `atlas/safety`: risk seviyeleri, safety policy ve confirmation yonetimi.
- `atlas/memory`: SQLite tabanli hafiza skeletonlari.
- `atlas/ui`: tray/status placeholder modulleri.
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

## Guvenlik Modeli

Risk seviyeleri:

- `LOW`: direkt calisabilir.
- `MEDIUM`: calisabilir, loglanir ve kullaniciya aciklama tasir.
- `HIGH`: confirmation olmadan calismaz.

`ConfirmationManager`, pending action olusturur, onay ve iptal akislarini tutar.
High risk islem onaylansa bile bu branch'te tehlikeli gercek implementasyonlar
aktif degildir.

## Kurulum

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
Copy-Item .env.example .env
```

`.env` icinde `OPENAI_API_KEY` bos kalabilir. Bu branch gercek API baglantisi
kurmadigi icin uygulama crash etmez, sadece warning loglar.

## Test ve Kalite

```powershell
python -m ruff format .
python -m ruff check .
python -m pytest
```

## Wake Word Mimarisi

Wake word katmani `atlas/audio/wake_word.py` icindedir:

- `WakeWordProvider`: provider protokolu. `start`, `stop`, `listen` ve `is_running`
  sozlesmesini tanimlar.
- `WakeWordEvent`: algilanan phrase, confidence, timestamp, provider ve opsiyonel raw
  payload tasir.
- `MockWakeWordProvider`: test ve lokal gelistirme icin mikrofon istemeyen provider.
- `WakeWordListener`: config'teki phrase, confidence threshold ve cooldown ayarlarini
  uygular; kabul edilen event'i lifecycle'a bildirir.
- `OptionalOpenWakeWordProvider`: openWakeWord icin ileride doldurulacak skeleton.

Mock provider defaulttur ve gercek mikrofon gerektirmez. Manuel tetikleme icin:

```powershell
python -m atlas.app.main --mock-trigger
```

Bu komut mock provider ile `hey atlas` event'i uretir ve lifecycle'in `active`
state'e gectigini loglarda gosterir. Normal bootstrap kontrolu icin:

```powershell
python -m atlas.app.main
```

Gercek provider bu branch'te zorunlu degildir. openWakeWord ve Windows mikrofon
pipeline'i agir bagimlilik ve cihaz erisimi gerektirdigi icin sonraki branch'e
birakildi; CI/test ortami mikrofon veya ses cihazi istemez.

## Mevcut Tool'lar

- `app.launch`: Chrome, VS Code, Spotify ve Steam icin whitelist tabanli app acma.
- `browser.open_url`: Sadece `http` ve `https` URL'lerini acar.
- `youtube.search`: YouTube search URL'si olusturup tarayicida acar.
- `filesystem.open_folder`: Klasor acma skeletonu; dosya silme yok.
- `whatsapp.message`: `draft_message` skeletonu ve `send_message` icin HIGH risk ornegi.
- `powershell.disabled`: Bilincli olarak kapali placeholder.
- `screen.placeholder`: Ekran islemleri icin placeholder.

## Sonraki Branch Plani

1. `realtime-client-connection`: OpenAI Realtime WebSocket adapter implementasyonu.
2. Gercek offline wake word provider entegrasyonu.
3. Ses giris/cikis pipeline'i.
4. UI tray kontrolu ve durum gostergeleri.
5. Tool'lar icin daha zengin schema, audit log ve kullanici confirmation UI'i.
6. Hafiza katmani icin tercih ve komut gecmisi akislarinin tamamlanmasi.
