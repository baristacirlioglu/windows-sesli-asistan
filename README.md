# Windows Sesli Asistan

Bu repo, Windows uzerinde calisacak kisisel bir "Atlas" masaustu asistani icin
temiz ve test edilebilir mimari iskeleti icerir.

Bu branch varsayilan olarak gercek Realtime API baglantisi, gercek wake word
modeli, WhatsApp gonderimi, PowerShell komut calistirma ve ekran kontrolu yapmaz.
Phase 1 ile OpenAI Realtime WebSocket adapter mimarisi eklendi; gercek baglanti
sadece `--connect-realtime` ve `OPENAI_API_KEY` ile denenir. Amac, sonraki
branch'lerde bu parcalari guvenli adapter sinirlari icinde doldurabilmek.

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

`.env` icinde `OPENAI_API_KEY` bos kalabilir. API key yoksa uygulama Realtime
icin mock/fake transport modunda kalir, crash etmez ve sadece warning loglar.

## Test ve Kalite

```powershell
python -m ruff format .
python -m ruff check .
python -m pytest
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
ATLAS_REALTIME_URL=wss://api.openai.com/v1/realtime
ATLAS_REALTIME_CONNECT_TIMEOUT_SECONDS=10
ATLAS_REALTIME_CLOSE_TIMEOUT_SECONDS=5
ATLAS_REALTIME_MOCK_MODE=true
```

Gercek baglantiyi denemek icin:

```powershell
$env:OPENAI_API_KEY = "..."
python -m atlas.app.main --connect-realtime
```

`--connect-realtime` verilmezse uygulama mevcut dev/smoke akisinda kalir.
API key yoksa gercek network denenmez; flag verilmedigi durumda config'teki
mock mode korunur. Bu sayede `python -m atlas.app.main --mock-trigger`
deterministik olarak calisir.

Session update icinde Atlas instructions ve `ToolRegistry.realtime_schemas()`
sonucu tools listesi gonderilir. Gelen function/tool call eventleri
`ToolBridge` uzerinden calisir; HIGH risk tool'lar confirmation olmadan
calismaz ve pending result modele `function_call_output` olarak bildirilir.

Testlerde `FakeRealtimeTransport` kullanilir. Bu sayede `session.created`,
`session.updated`, function call, invalid JSON ve unknown tool senaryolari
gercek OpenAI network'una baglanmadan dogrulanir.

Ses pipeline'i bu phase'in disindadir. Mikrofon frame gonderimi,
Base64 audio buffer, gelen audio playback, device selection ve barge-in davranisi
Phase 2'de ele alinacak.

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

1. Ses giris/cikis pipeline'i.
2. Gercek offline wake word provider entegrasyonu.
3. Conversation orchestration.
4. UI tray kontrolu ve durum gostergeleri.
5. Tool'lar icin daha zengin schema, audit log ve kullanici confirmation UI'i.
6. Hafiza katmani icin tercih ve komut gecmisi akislarinin tamamlanmasi.
