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

Mevcut kod tabani bilerek gercek Realtime API baglantisi, gercek mikrofon
pipeline'i, gercek wake word modeli, WhatsApp gonderimi, PowerShell calistirma
ve ekran kontrolu yapmaz. Su anki hedef temiz, test edilebilir ve guvenli
adapter sinirlari olan mimari iskeleti koruyarak bu parcalari asama asama
doldurmaktir.

## Mevcut Mimari

- `atlas/app`: config yukleme, logging, uygulama lifecycle'i ve bootstrap.
- `atlas/audio`: wake word katmani, mikrofon ve hoparlor adapter arayuzleri.
- `atlas/realtime`: Realtime client/session/event/instructions/tool bridge
  skeletonlari.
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
  `REALTIME_SYSTEM_INSTRUCTIONS` ve `ToolBridge` skeletonlari mevcut.
- Realtime system instructions Atlas kimligiyle guncellendi.
- Tool sistemi `BaseTool`, `ToolRegistry`, `ToolResult` ve Realtime schema
  uretimi ile hazirlandi.
- Mevcut tool'lar: `app.launch`, `browser.open_url`, `youtube.search`,
  `filesystem.open_folder`, `whatsapp.message`, `powershell.disabled`,
  `screen.placeholder`.
- Safety modeli `LOW`, `MEDIUM`, `HIGH` risk seviyeleri uzerinden calisiyor.
- HIGH risk islemler confirmation olmadan calismiyor.
- Memory tarafinda SQLite store, preferences ve command history skeletonlari var.
- UI tarafinda tray/status placeholderlari var.
- Testler tool registry, risk policy, app launcher, browser ve wake word
  davranislarini kapsiyor.
- Paket klasoru ve butun importlar eski paket adindan `atlas` adina tasindi.

## Bilinen Eksikler

- Gercek OpenAI Realtime WebSocket baglantisi henuz yok.
- Gercek mikrofon input pipeline'i henuz yok.
- Gercek speaker/audio output pipeline'i henuz yok.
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

## Son Dogrulama

2026-05-04 tarihinde:

- `python -m ruff format .` calisti; 43 dosya degismeden kaldi.
- `python -m ruff check .` basarili oldu.
- `python -m pytest` basarili oldu; 17 test gecti.
- `python -m atlas.app.main --mock-trigger` mock wake word akisini calistirdi.
- Eski isim taramasi bos dondu.

## Kesin Sonraki Asama

Bir sonraki uygulama asamasi `FullAtlasImplementationPlan.md` icindeki Phase 1:
gercek OpenAI Realtime client connection adapter'ini eklemek.

Phase 1'e baslarken resmi ve guncel OpenAI Realtime dokumantasyonu kontrol
edilmeli, sonra `atlas/realtime/client.py`, `atlas/realtime/session.py`,
`atlas/app/main.py` ve ilgili testler bu baglanti akisina gore guncellenmelidir.
