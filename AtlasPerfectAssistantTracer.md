# AtlasPerfectAssistantTracer

Son guncelleme: 2026-05-20 (Phase 26 common app packs ilk fake-first slice)

Bu dosya Atlas'i hizli, az hatali, realtime calisan ve gercek bir sesli
asistan hissi veren urun haline getirmek icin yeni aktif plan/tracer dosyasidir.
Eski `AtlasPlanTracer.md` tarihsel phase kaydi olarak kalir. Yeni calismalarda
once bu dosya, sonra `CurrentState.md`, sonra gerekirse
`FullAtlasImplementationPlan.md` okunmalidir.

## Aktif Hedef

Atlas'in v1 urun hedefi:

- Windows'ta tray + ana asistan arayuzu ile acilir.
- Idle durumda full Realtime API session acmaz; local `Hey Atlas` wake word
  duyulunca bounded Realtime conversation baslatir.
- `Hey Atlas` wake word ve bas-konus modlari arasinda gecis yapar.
- Modern ana UI icinde bas-konus off/hold/toggle olarak acilip kapatilabilir.
- UI icinde model secimi sunar:
  - `GPT 1.5` etiketi -> `gpt-realtime-1.5`
  - `GPT Mini` etiketi -> `gpt-realtime-mini`
- Realtime oturumu wake word veya PTT ile hizli acilir; normal idle urun
  modunda full Realtime preconnect kullanmaz.
- Mikrofon, hoparlor, VAD, interruption/barge-in ve reconnect akislari
  kullaniciyi bekletmeden calisir.
- Hata oldugunda sessizce bozulmaz; UI, log ve diagnostic export ayni gercegi
  gosterir.
- Tehlikeli tool'lar typed allowlist, audit ve masking sinirinda onay istemeden
  calisir; guvenli tool'lar ise akici ve dogal kullanilir.
- Browser ve bilgisayar uygulamalari icindeki spesifik islemler typed,
  whitelisted, app-specific adapters ile genisletilir; raw click/type/hotkey
  otomasyonu active-window scope, allowlist ve audit olmadan eklenmez.
- Atlas calisirken kullanici izniyle canli ekran baglami okuyabilir; aktif
  pencereyi, UI elementlerini, OCR metinlerini ve uygulama durumunu anlayarak
  tool olmayan durumlarda da adim adim islem yapabilir.
- Spotify, Chrome, WhatsApp, File Explorer, VS Code ve benzeri sik kullanilan
  uygulamalarda once semantic/app-specific adapterleri, gerekirse UI Automation
  ve vision-guided observe-act-observe loop'unu kullanarak kullanici hedefini
  tamamlar.

## Baseline Snapshot

2026-05-06 Phase 11 sonunda:

- `python -m ruff check .` basarili oldu.
- `python -m pytest atlas/tests/test_config_model.py atlas/tests/test_phase8_tray_settings.py -q`
  sonucu: `29 passed in 0.78s`.
- `python -m pytest -q` sonucu: `146 passed in 2.24s`.
- Phase 10 kodlari mevcut: structured JSON logging, global crash reporting ve
  realtime transport error recovery testleri var.
- `CurrentState.md`, Phase 10'un tamamlandigini soyluyor.
- Eski `AtlasPlanTracer.md`, Phase 9/Phase 11 handoff metinleri tasiyor; yeni
  plan bu dosyada takip edilecek.
- Realtime WebSocket adapter, fake transport, session update, tool bridge ve
  recovery sinirlari mevcut.
- Audio pipeline, `sounddevice` real adapter ve fake-first test adapterleri ile
  mevcut.
- Wake word tarafinda mock, openWakeWord, Vosk ve Windows speech provider
  sinirlari var; default mock/dev guvenli kalir.
- UI tarafinda tray/status/settings/memory/diagnostics/confirmation,
  opsiyonel `pystray` + `pywebview` shell adapteri ve gunluk kullanim icin
  modern ana asistan penceresi var.

## Bilinen Sorunlar

1. Realtime varsayilan olarak dev guvenli modda: `ATLAS_REALTIME_ENABLED=false`
   ve `ATLAS_REALTIME_MOCK_MODE=true`. Gercek kullanici deneyimi icin real-mode
   konfigurasyon ve live QA gerekiyor.
2. Bas-konus runtime controller'i ve Phase 21D product UX'i tamamlandi.
   Hold/toggle fake-first akis deterministik calisiyor; ana pencerede wake
   word / PTT hold / PTT toggle / manual secimi, disabled/idle/listening/
   responding/error button state'i, cancel/reset callback'i ve persisted
   non-secret voice mode tercihi var.
3. Model secimi normal UI'da `GPT 1.5` ve `GPT Mini` presetlerine baglandi;
   serbest model override'i gelistirici `.env`/process env sinirinda kalir.
4. Barge-in/echo guard iyilestirildi: server auto-interrupt kapali, playback
   drain bekleme mevcut. Gercek cihazlarda ince ayar ve manual QA yine gerekli.
5. Runtime loop polling ile calisiyor. Audio pump ve event receive icin daha
   net background worker, backpressure ve latency olcumleri gerekiyor.
6. Phase 21C ile UI artik ana asistan penceresinde state, model/voice mode,
   PTT button state, activity feed, son tool/action sonucu ve recovery/
   diagnostics yuzeylerini tasir. Phase 21D ile PTT hold/toggle/off/manual
   product davranisi ve runtime settings sync'i sertlestirildi.
7. Real audio adapter var ama default fake. Mikrofon/speaker device mismatch,
   stream start failure, sample-rate uyumsuzlugu ve jitter pratikte daha cok
   live test ister.
8. Wake word real modda custom model veya speech provider gerektiriyor. Default
   mock davranis dogru ama urun deneyimi icin kurulum rehberi ve fallback UI
   daha gorunur olmali.
9. Tool'larin en tehlikeli bolumleri disabled. Bu guvenlik icin iyi, ancak
   "gercek asistan" hissi icin guvenli tool kapsamlarini secerek genisletmek
   gerekiyor.
10. Dokumantasyon/tracer uyumu dagilmaya baslamis. Yeni phase sonunda bu dosya
    ve gerekiyorsa eski handoff dosyalari guncellenmeli.
11. Browser/app icinde spesifik islem yeteneginin ilk guvenli dilimi 21E ile
    typed controlled action tool'larina baglandi; daha derin app-specific
    adapterler ve raw automation hala future gated kapsamdir.
12. Wake-word-first runtime Phase 21B ile, modern gunluk ana UI Phase 21C ile
    product PTT UX Phase 21D ile ve controlled app/browser action ilk dilimi
    Phase 21E ile sertlestirildi.
13. Phase 25 ilk fake-first foundation slice'i, Atlas'in canli ekran
    baglamindan bounded `TaskPlan`/`ActionStep` uretip fake execution trace
    donduren agentic action loop'unu baslatti. Real desktop mutation, real
    UIA/OCR adapter ve app pack derinligi halen sonraki fazlardadir.
14. Phase 26 ilk fake-first slice'i, bu loop'u Spotify/Chrome-or-Edge/WhatsApp
    common app pack sozlesmesine bagladi. `app_context`, pack metadata,
    semantic contract ve vision fallback contract payload'lari vardir; real
    navigation, mesaj gonderme ve desktop mutation hala kapali kalir.

## Urun Modlari

### Voice Input Mode

- `wake_word`: Atlas wake word dinler, algilaninca realtime conversation acar.
- `push_to_talk_hold`: UI veya hotkey basili kaldikca mikrofon aktif olur.
- `push_to_talk_toggle`: bir basista dinlemeye baslar, ikinci basista kapatir.
- `manual`: test/debug icin text veya explicit UI aksiyonu ile baslar.

### Model Presets

- `gpt_1_5`
  - UI etiketi: `GPT 1.5`
  - Config/model: `gpt-realtime-1.5`
  - Amac: daha kaliteli, production'a yakin realtime deneyim.
- `gpt_mini`
  - UI etiketi: `GPT Mini`
  - Config/model: `gpt-realtime-mini`
  - Amac: hizli, dusuk maliyetli ve gelistirme/test dostu deneyim.

Serbest model text girisi gelistirici moduna alinmali; normal UI guvenli
presetlerden secmeli.

## Performans Hedefleri

Bu hedefler ilk uygulamada olculecek, sonra gercek makine verisine gore
guncellenecek:

- UI acilis ve tray hazir olma: 2 saniye altinda.
- PTT basildiktan sonra mikrofon capture baslamasi: 150 ms altinda.
- Preconnected realtime session'da ilk audio frame gonderimi: 250 ms altinda.
- Kullanici konusmasi bittikten sonra assistant audio baslangici: hedef 900 ms
  alti, kabul 1500 ms alti.
- Barge-in sonrasi assistant playback kesilmesi: 150 ms altinda.
- Reconnect sonrasi wake/PTT'e geri donus: 3 saniye altinda.
- Runtime loop idle CPU: normal bekleme modunda dusuk ve stabil.

## Phase 11 - Plan Reconciliation ve Control Plane

Durum: Tamamlandi.

Amac:

- Yeni planin kod tarafindaki kontrol duzlemini hazirla.
- PTT ve model presetleri icin config/settings/status sozlesmesini kur.
- Eski handoff karmasasini temizlemeden kod davranisini riske atma.

Kapsam:

- `VoiceInputMode` veya esdeger enum ekle.
- `ATLAS_VOICE_INPUT_MODE`, `ATLAS_PUSH_TO_TALK_HOTKEY`,
  `ATLAS_PUSH_TO_TALK_TOGGLE` config alanlarini planla/ekle.
- Model preset haritasi ekle: `gpt_1_5 -> gpt-realtime-1.5`,
  `gpt_mini -> gpt-realtime-mini`.
- Settings controller/view model icinde model preset ve voice mode alanlarini
  validate et.
- Status model icine aktif voice mode, selected model label ve realtime
  readiness alanlari ekle.
- `.env.example`, README ve eski tracer handoff notlarini yeni planla uyumlu
  hale getir.

Kabul kriterleri:

- Settings save, `GPT 1.5` ve `GPT Mini` secimini persisted settings'e yazar.
- Unsupported model preset reddedilir.
- Voice mode gecersiz degerde default guvenli moda duser veya validation error
  verir.
- API key settings JSON'a yazilmaz.
- Unit testler fake-first calisir.

Tamamlanan ciktilar:

- `atlas/app/control_plane.py` icinde model preset ve voice input mode
  sozlesmesi tek kaynak olarak tanimlandi:
  - `gpt_1_5` / `GPT 1.5` -> `gpt-realtime-1.5`
  - `gpt_mini` / `GPT Mini` -> `gpt-realtime-mini`
  - `wake_word`, `push_to_talk_hold`, `push_to_talk_toggle`, `manual`
- `AtlasConfig`, `ATLAS_MODEL_PRESET`, `ATLAS_VOICE_INPUT_MODE`,
  `ATLAS_PUSH_TO_TALK_HOTKEY` ve `ATLAS_PUSH_TO_TALK_TOGGLE` alanlarini
  okuyor. Settings presetleri `.env` model degerine gore oncelikli kalir;
  process env `ATLAS_MODEL` gelistirici override'i olarak korunur.
- Settings JSON sozlesmesine `model_preset`, `voice_input_mode`,
  `push_to_talk_hotkey` ve `push_to_talk_toggle` eklendi. `OPENAI_API_KEY`
  halen allowlist disinda oldugu icin okunmaz/yazilmaz.
- Settings UI model alani serbest text yerine `GPT 1.5` / `GPT Mini` select
  secimine tasindi. Unsupported model preset ve unsupported voice mode
  validation error verir.
- Status model aktif voice mode, model label/preset ve realtime readiness
  alanlarini tasir. Tray runtime sync bu alanlari config'ten besler.
- `.env.example` ve README, Phase 11 control plane ayarlariyla guncellendi.

Dogrulama:

```powershell
python -m ruff check .
python -m pytest atlas/tests/test_config_model.py atlas/tests/test_phase8_tray_settings.py -q
python -m pytest -q
```

## Phase 12 - Bas-Konus Runtime

Durum: Tamamlandi.

Amac:

- UI ve runtime icinde bas-konus modunu gercek konusma akisi olarak calistir.

Kapsam:

- `PushToTalkController` veya benzer bir servis ekle.
- PTT down/up eventlerini orchestrator'a bagla.
- Hold modunda button/key down: session hazirla, mic start, audio pump baslat.
- Hold modunda button/key up: input turn'u bitir, response bekle, gerekirse
  session'i idle/preconnected tut.
- Toggle modunda ac/kapa state makinesi ekle.
- Wake word ve PTT ayni anda cakismayacak sekilde state guard yaz.
- UI quick action ve ana pencere button state'lerini status modelden besle.

Kabul kriterleri:

- Fake microphone ile PTT down/up deterministik test edilir.
- PTT aktifken wake word tekrar session baslatmaz.
- PTT release sonrasi Atlas cevap verebilir ve sonra idle/listening durumuna
  temiz doner.
- Runtime loop Ctrl+C/shutdown durumunda PTT worker'larini temiz kapatir.

Tamamlanan ciktilar:

- `atlas/app/push_to_talk.py` icinde `PushToTalkController` ve
  `PushToTalkState` eklendi:
  - `push_to_talk_hold`: button/key down dinlemeyi baslatir, up input turn'u
    commit edip response akisini bekler.
  - `push_to_talk_toggle`: ilk basista dinler, ikinci basista input turn'u
    bitirir.
- Orchestrator, PTT modlarinda wake listener'i baslatmaz; PTT aktifken gelen
  wake word event'i yeni session baslatmaz.
- PTT turn baslangicinda Realtime input buffer temizlenir, audio pipeline
  baslar; turn sonunda mikrofon input'u durur, `input_audio_buffer.commit` ve
  `response.create` gonderilir.
- Realtime session update, PTT modlarinda resmi OpenAI Realtime push-to-talk
  dokumanina uygun sekilde manual turn boundary icin VAD'i kapatir
  (`turn_detection=None`).
- Audio pipeline mikrofon input'unu speaker playback'ten ayiracak sekilde
  `pause_input()` ve `is_input_enabled` sozlesmesini tasir. Bu sayede release
  sonrasi mic kapanirken assistant audio playback fake-first testte calisir.
- Status model `push_to_talk_state`, `push_to_talk_active` ve
  `push_to_talk_hotkey` alanlarini tasir; tray runtime sync bu state'i
  okuyabilecek hale geldi.
- `atlas/tests/test_phase12_push_to_talk.py`, hold/toggle akislarini,
  PTT aktifken wake guard'ini, manual mode ayrimini ve UI status sozlesmesini
  fake microphone/fake realtime ile dogrular.

OpenAI dokuman kontrolu:

- Resmi Realtime conversations dokumani, WebSocket PTT akisi icin VAD'i
  kapatmayi, push up sonrasinda `input_audio_buffer.commit` ve ardindan
  `response.create` gondermeyi tarif ediyor.
- Disable VAD bolumu, granular PTT kontrolu icin `turn_detection=null`,
  yeni input oncesi `input_audio_buffer.clear`, manuel commit ve response
  create eventlerini dogruluyor.

Dogrulama:

```powershell
python -m pytest atlas/tests/test_conversation_orchestration.py -q
python -m pytest atlas/tests/test_phase12_push_to_talk.py -q
python -m pytest -q
```

## Phase 13 - Realtime Latency, Barge-in ve Recovery

Durum: Tamamlandi.

Amac:

- Atlas'i "gercek zamanli" hissettiren kisimlari sertlestir.

Kapsam:

- Realtime dokumantasyonu coding oncesi resmi kaynaklardan tekrar dogrula.
- Audio pump ve realtime receive icin kontrollu background worker tasarla.
- Session preconnect'i UI'da gorunur ve guvenilir hale getir.
- VAD presetleri ekle:
  - `fast`: dusuk silence duration, hizli cevap.
  - `balanced`: mevcut default'a yakin.
  - `careful`: daha az kesme, daha uzun silence.
- Barge-in policy:
  - user speech started -> speaker clear,
  - aktif assistant response varsa cancel/interrupt event,
  - transcript/history state'i bozulmadan devam.
- Reconnect policy:
  - transport error -> close, wake/PTT mode'a geri don,
  - user-visible error,
  - bounded retry.
- Latency tracer eventleri:
  - session_connect_ms,
  - first_audio_frame_ms,
  - first_assistant_audio_ms,
  - interruption_cutoff_ms,
  - reconnect_ms.

Kabul kriterleri:

- Fake transport ile response cancel/interruption akisi test edilir.
- Transport error sonrasinda yeni wake/PTT denemesi calisir.
- Diagnostic export latency snapshot'i maskelenmis sekilde icerir.
- Long-running fake session testi belirlenen event sayisinda memory leak veya
  state leak uretmez.

Dogrulama:

```powershell
python -m pytest atlas/tests/test_realtime_client.py atlas/tests/test_realtime_transport.py -q
python -m pytest atlas/tests/test_phase10_orchestration_recovery.py -q
python -m pytest -q
```

Tamamlanan ciktilar:

- Realtime interruption davranisi coding oncesi resmi OpenAI Realtime
  dokumanlarindan tekrar dogrulandi:
  - WebSocket audio akisinda client, Base64 audio chunk gonderme/alma ve
    playback yonetiminden sorumlu.
  - `input_audio_buffer.speech_started` kullanici konusmasinin basladigini
    bildirir; WebSocket client mevcut playback'i hemen durdurup oynanmamis
    audio icin `conversation.item.truncate` gondermelidir.
  - Push-to-talk WebSocket akisinda yeni input baslarken aktif response varsa
    `response.cancel`, ongoing playback varsa `conversation.item.truncate`,
    release sonrasinda `input_audio_buffer.commit` ve `response.create`
    beklenen eventlerdir.
- `RealtimeLatencyTracer` ve `RealtimeLatencySnapshot` eklendi. Runtime artik
  su alanlari fake-first ve diagnostics uyumlu olarak tasir:
  `session_connect_ms`, `first_audio_frame_ms`, `first_assistant_audio_ms`,
  `interruption_cutoff_ms`, `reconnect_ms`, `reconnect_attempts`, `last_error`.
- Orchestrator aktif assistant response/item state'ini takip eder. Assistant
  audio delta suresi PCM byte sayisindan hesaplanir; barge-in sirasinda oynanan
  kisim kadar `audio_end_ms` ile truncate edilir.
- Barge-in policy testli hale getirildi:
  - `input_audio_buffer.speech_started` -> speaker playback clear,
    aktif response icin `response.cancel`, aktif assistant item varsa
    `conversation.item.truncate`.
  - PTT awaiting-response durumundayken yeni button down/toggle tekrar
    dinlemeye gecer, onceki assistant playback/response'u keser ve input
    buffer'i temizler.
  - Transcript/history kayitlari korunur; interruption ayrica
    `ASSISTANT_INTERRUPTED` conversation record'i olarak tutulur.
- Recovery policy sertlestirildi:
  - Transport error, audio pump veya receive tarafinda yakalanir; session/audio
    kapatilir, lifecycle wake/PTT/manual moda temiz geri dondurulur.
  - `ATLAS_REALTIME_RECONNECT_MAX_ATTEMPTS` ve
    `ATLAS_REALTIME_RECONNECT_BACKOFF_SECONDS` eklendi. Default retry 0'dur;
    retry acilirsa bounded calisir ve `reconnect_ms` snapshot'a yansir.
  - Recovery basarili olursa `last_error` temizlenir; retry basarisizsa son
    hata status/diagnostics tarafinda gorunur kalir.
- Status/diagnostics sozlesmesi latency snapshot'i okuyacak sekilde genisledi.
  `StatusModel.realtime_latency`, tray runtime sync ve diagnostic export
  payload'i ayni snapshot'i maskelenmis JSON icinde tasiyabilir.
- Runtime loop siniri mevcut bounded `pump_realtime_io_once` uzerinden korundu;
  Phase 13 degisiklikleri polling/backpressure davranisini fake-first testlerle
  bozmadan audio pump ve receive error sinirlarini tek recovery yoluna topladi.
- Kullanici dirty degisiklikleri korunarak kapsamla uyumlu kaldi:
  app discovery/tool aciklamalari, Vosk bundle siniri, speaker jitter buffer ve
  build sirasinda kullanici dosyalarini koruma degisiklikleri revert edilmedi.
- Yeni test dosyasi:
  `atlas/tests/test_phase13_realtime_latency_barge_in_recovery.py`.

OpenAI dokuman kontrolu:

- Resmi Realtime conversations dokumaninin interruption/truncation bolumu,
  WebSocket client'in `input_audio_buffer.speech_started` eventini izlemesini,
  playback'i durdurmasini ve `conversation.item.truncate` ile oynanmamis audio
  kismini conversation state'ten cikarmasini dogrular.
- Resmi Realtime conversations WebSocket PTT bolumu, push down sirasinda
  gerekirse `response.cancel` ve `conversation.item.truncate`, push up
  sonrasinda `input_audio_buffer.commit` ve `response.create` eventlerini
  dogrular.
- Resmi Realtime WebSocket dokumani, session'in client-sent/server-sent JSON
  eventleriyle yonetildigini ve WebSocket client'in Base64 audio chunk'larini
  islemekten sorumlu oldugunu dogrular.

Dogrulama:

```powershell
python -m ruff check .
python -m pytest atlas/tests/test_realtime_client.py atlas/tests/test_realtime_transport.py -q
python -m pytest atlas/tests/test_phase10_orchestration_recovery.py -q
python -m pytest atlas/tests/test_phase13_realtime_latency_barge_in_recovery.py -q
python -m pytest -q
```

Son sonuc:

- `python -m ruff check .` basarili.
- Realtime client/transport testleri: 8 passed.
- Phase 10 recovery testleri: 2 passed.
- Phase 13 testleri: 5 passed.
- Full suite: 156 passed.

## Phase 14 - Ana Asistan Arayuzu

Durum: Tamamlandi.

Amac:

- Settings penceresinin yanina gercek kullanici deneyimini tasiyan ana Atlas
  arayuzunu ekle.

Kapsam:

- `AssistantWindow` veya `AtlasMainWindow` UI sozlesmesi ekle.
- Ana pencerede:
  - state indicator,
  - buyuk bas-konus buttonu,
  - wake/PTT mode switch,
  - `GPT 1.5` / `GPT Mini` segmented model secimi,
  - realtime connection/preconnect durumu,
  - transcript/activity feed,
  - son hata ve retry aksiyonu,
  - settings/memory/diagnostics kisa yollari.
- Pywebview adapter icin single-window lifecycle ekle.
- Headless adapter test sozlesmesini koru.
- UI textleri kisa, urun hissi veren ve dogrudan kullanilabilir olmali.

Kabul kriterleri:

- Ana pencere headless/fake shell testlerinde acilir ve status sync alir.
- Model segmented control settings controller'a gider.
- PTT button down/up callback'i runtime'a gider.
- Textler button/container icinde tasmaz.
- Shell backend eksikse headless fallback bozulmaz.

Dogrulama:

```powershell
python -m pytest atlas/tests/test_phase8_tray_settings.py -q
python -m pytest atlas/tests/test_phase14_assistant_window.py -q
python -m pytest -q
```

Tamamlanan ciktilar:

- `atlas/ui/assistant.py` icinde ana Atlas penceresi icin fake-first view
  model, activity feed donusturucusu ve pywebview HTML renderer'i eklendi.
- Ana pencere su yuzeyleri StatusModel/runtime snapshot'larindan okur:
  state indicator, buyuk bas-konus butonu, gorunur voice mode state'i,
  `GPT 1.5` / `GPT Mini` segmented model secimi, realtime connection ve
  preconnect durumu, transcript/activity feed, son hata ve retry/recovery
  paneli, settings/memory/diagnostics kisa yollari.
- Phase 13 latency snapshot alanlari ana pencerede okunur metrik olarak
  gosterilir:
  `session_connect_ms`, `first_audio_frame_ms`, `first_assistant_audio_ms`,
  `interruption_cutoff_ms`, `reconnect_ms`.
- `DesktopShellAdapter` sozlesmesi ana pencereyi destekleyecek sekilde
  genisledi. Headless adapter assistant view snapshot'larini deterministik
  tutar; pywebview adapter tek `Atlas` penceresi acar ve status sync geldikce
  HTML'i yeniler.
- Pywebview ana pencere API'si PTT down/up callback'lerini, retry/recovery
  handler'ini, tray quick action shortcut'larini ve model preset save akisini
  fake-first sinirda iletir.
- `TrayApp` ana pencereyi acabilir, assistant model secimini
  `SettingsController.save({"model_preset": ...})` uzerinden persist eder ve
  status modelini secilen preset ile hemen senkronlar.
- Runtime bootstrap, ana pencere PTT down/up handler'larini
  `PushToTalkController`'a; retry/recovery aksiyonunu
  `AtlasConversationOrchestrator.preconnect_realtime()` ve status sync akisine
  baglar. Real OpenAI network, real audio, API key veya desktop automation
  test zorunlulugu eklenmedi.
- Tray quick actions listesine `open_assistant` / `Atlas` aksiyonu eklendi;
  mevcut settings, memory, diagnostics ve confirmation davranislari korunur.
- Yeni test dosyasi:
  `atlas/tests/test_phase14_assistant_window.py`.

Dogrulama:

```powershell
python -m ruff check .
python -m pytest atlas/tests/test_phase8_tray_settings.py -q
python -m pytest atlas/tests/test_phase12_push_to_talk.py -q
python -m pytest atlas/tests/test_phase13_realtime_latency_barge_in_recovery.py -q
python -m pytest atlas/tests/test_phase14_assistant_window.py -q
python -m pytest -q
```

## Phase 15 - Gercek Ses Deneyimi

Durum: Tamamlandi.

Amac:

- Atlas'i sadece calisan degil, konusmasi dogal ve guven veren bir sesli
  asistan haline getirmek.

Kapsam:

- Live audio checklist: mic, speaker, sample rate, device selection, jitter.
- Wake word real-mode kurulum yolu: openWakeWord model path veya Windows speech.
- Voice persona/instructions polish: kisa, dogal, komutlari net tekrar eden.
- HIGH risk tool UX: onay istemeden calisma, kisa safety note ve masked audit.
- Error copy: kullaniciya anlasilir hata, log'a teknik hata.
- Memory personalization'in realtime instructions'a dogru ve kisa girmesi.

Kabul kriterleri:

- Real audio smoke komutu dokumante edilir.
- Fake tests korunur; real audio tests opsiyonel/manual kalir.
- Voice flow sleep/wake/shutdown komutlarinda dogal ve deterministik davranir.
- UI ile ses durumu celismez.

Dogrulama:

```powershell
python -m ruff check .
python -m pytest atlas/tests/test_audio_microphone.py -q
python -m pytest atlas/tests/test_audio_speaker.py -q
python -m pytest atlas/tests/test_audio_pipeline.py -q
python -m pytest atlas/tests/test_config_audio.py -q
python -m pytest atlas/tests/test_wake_word.py -q
python -m pytest atlas/tests/test_phase14_assistant_window.py -q
python -m pytest atlas/tests/test_phase15_real_voice_experience.py -q
python -m pytest -q
```

Tamamlanan ciktilar:

- `atlas/audio/health.py` eklendi. Live audio checklist artik fake-first ve
  manual-real ayrimini acik tasir:
  mic start/failure, speaker start/failure, sample rate/channel/sample width,
  input/output device secimi, input buffer frame sayisi ve speaker jitter ms.
- `python -m atlas.app.main --live-audio-check` stream baslatmadan checklist
  yazar. `--live-audio-check-start-streams`, manual smoke icin real/fake
  adapterleri bir kez baslatip kapatir; OpenAI network veya API key kullanmaz.
- Audio pipeline mikrofon frame formatini Realtime'a gondermeden once kontrol
  eder. Format mismatch teknik ayrintiyla loglanir, UI tarafinda kisa kullanici
  hatasi olarak gorunur.
- Settings ve assistant status yuzeyi real voice setup bilgilerini tasir:
  wake model path, inference framework, mock fallback, audio sample format,
  buffer ve jitter degerleri gorunur/persist edilebilir hale geldi.
- Wake word real-mode setup status'u eklendi:
  openWakeWord model path, Vosk model klasoru, Windows speech provider metni ve
  mock fallback'in aktif olup olmadigi UI/status tarafinda anlasilir.
- Realtime persona/instructions kisa ve dogal Atlas kimligine cekildi.
  `uyku moduna gec`, `uyan` ve `kendini kapat` akislari deterministik komut
  sinirinda siniflandirilir.
- Memory personalization realtime instructions icine yalnizca kisa, allowlistli
  ve guvenli tercih ozetleri girer; safety/audit/tool kisitlarini
  gevsetemeyecegi tekrar yazilir.
- HIGH risk tool cagrilari artik UI confirmation view veya sesli onay metni
  uretmez; tool dogrudan calisir, result'a safety note eklenir ve masked audit
  event'i yazilir.
- README Phase 15 manual smoke akislariyla guncellendi:
  live audio checklist, openWakeWord, Windows speech fallback ve real
  audio+Realtime manuel smoke komutlari.

OpenAI dokuman kontrolu:

- Resmi Realtime conversations dokumani, WebSocket audio akisini
  `session.update`, `input_audio_buffer.append`, `input_audio_buffer.commit`,
  `response.create` ve `response.output_audio.delta` eventleriyle tarif ediyor.
- Phase 15 bu event/model sozlesmesini degistirmedi; sadece session/tool result
  instructions metinleri ve yerel fake-first runtime/UI yuzeyleri cilalandi.

Son sonuc:

- `python -m ruff check .` basarili.
- Audio microphone/speaker/pipeline/config targeted testleri basarili.
- Wake word, Phase 14 assistant window ve Phase 15 real voice experience
  targeted testleri basarili.
- Full suite: 168 passed.

## Phase 16 - Tool Yetkinligi ve Guvenlik

Durum: Tamamlandi.

Amac:

- Atlas'in bilgisayarda ise yarayan ama guvenli kalan asistan olmasini sagla.

Kapsam:

- App launcher alias ve discovery kalitesini artir.
- Browser/Youtube akisini daha dogal komutlarla kullan.
- Filesystem safe path deneyimini UI/voice ile acik hale getir.
- Passive screen inspection icin ayri consent ve MEDIUM/HIGH sinirlarini netlestir.
- WhatsApp draft davranisini urunlestir; gercek send icin explicit policy olmadan acma.
- PowerShell'i sadece allowlisted `command_id` ve HIGH confirmation ile dusun; default disabled kalabilir.

Kabul kriterleri:

- HIGH risk tool confirmation olmadan hicbir mutasyon yapmaz. (Gecildi)
- Tool resultleri masked/safe kalir. (Gecildi)
- Kullaniciya giden tool mesajlari kisa ve anlasilir olur. (Gecildi)
- Audit log her kritik tool denemesini tutar. (Gecildi)

Dogrulama:

```powershell
python -m pytest atlas/tests/test_phase16_tool_capability_safety.py -q
python -m pytest -q
```

Tamamlanan ciktilar:

- `app_launcher.py`: "Chrome'u ac", "Spotify'i baslat" gibi dogal Turkce komutlari parse eden, "'u ac" gibi ekleri normalize eden mekanizma eklendi. Hatali uygulamalarda ve basarili acilislarda sesli asistanina uygun (orn. "Chrome aciliyor") kisa, dogal `message` donusu saglandi.
- `browser.py`: Http/https, credentials, whitespace ve empty URL engellemeleri guclendirildi. Engelleme nedenleri dogal Turkce (orn. "URL guvenli olmayan karakterler iceriyor") mesaja cevrildi. Basari durumunda "google.com tarayicida aciliyor" mesaji donuyor.
- `youtube.py`: Uzun query limiti (200 karakter) eklendi, hatalar "Arama sorgusu cok uzun" olarak soylendi. Play ve search ayrimi korundu; izinsiz islem ve gecersiz ID engellemeleri guclendirildi.
- `filesystem.py`: `ev`, `resimler`, `videolar`, `muzik` gibi yeni Turkce alias'lar eklendi. Sadece "home" disi dizinler uyarisi "Sadece ev klasorunun icindeki klasorleri acabilirim" olarak kisaltildi. Destructive eylemlerin devre disi oldugu metadata icinde netlestirildi.
- `whatsapp.py`: `send_message` tamamen kapali, high-risk ve confirmation onayi istense dahi sonuc uretmiyor. Kullaniciya "WhatsApp taslagi hazirlandi. Gonderilmedi, manuel inceleme gerekiyor." mesaji donuyor. Gizli mesajlar `url` result'inda maskeleniyor.
- `powershell.py`: Arbitrary kod calistirma engellendi, default mesaj "PowerShell calistirma bu surumde devre disi." olarak kisaltildi, future command_id whitelist contract'i netlesti.
- `screen.py`: Passive (MEDIUM) ve control (HIGH) olarak eylemler keskinlestirildi. Hata mesajlari "Ekran kontrolu bu surumde aktif degil. Bu islem yuksek risk tasiyor." seklinde kisaltildi.

Son sonuc:

- `python -m ruff check .` basarili.
- 39 yeni Phase 16 fake-first tool guvenligi testi eklendi ve basarili.
- Full suite: 207 passed.

## Phase 17 - Release Hardening

Durum: Tamamlandi.

Amac:

- Atlas'i kullanici makinesinde kurulabilir, calistirilabilir ve geri
  bildirimi alinabilir hale getir.

Kapsam:

- PyInstaller bundle'a gerekli opsiyonel dependency stratejisini netlestir.
- Tray-only/windowed release karari ver.
- Startup shortcut ve diagnostics path davranisini real bundle'da test et.
- First-run setup: API key yok, audio fake, real mode, model preset, devices.
- Known issues ve recovery rehberi yaz.
- Release smoke kapsamlarini genislet.

Kabul kriterleri:

- `python -m atlas.app.main --release-smoke` gecer.
- Frozen bundle smoke gecer.
- Settings/memory/diagnostics pathleri bundle root/user-data kararina uygun
  calisir.
- Kullanici API key'ini tracked dosyaya yazmaya yonlendirilmez.

Dogrulama:

```powershell
python -m ruff check .
python -m pytest -q
python -m atlas.app.main --release-smoke
python scripts/build.py
dist\atlas-assistant\atlas-assistant.exe --release-smoke
```

Tamamlanan ciktilar:

- PyInstaller `--onedir` stratejisi korundu; `atlas.spec`, build artifact
  path'i (`dist\atlas-assistant`) ile frozen app path'ini ve user-data path'ini
  ayri tutacak sekilde guncellendi. `vosk` hidden import/binary davranisi
  paket kuruluysa devreye girer; `desktop`, `wake-word` ve `speech` extra'lari
  default bundle icin zorunlu degildir.
- `atlas.packaging.paths`, frozen modda user-mutable dosyalari
  `%LOCALAPPDATA%\Atlas` altina cozer. Dev/source modda `Path.cwd()` davranisi
  korunur; `ATLAS_USER_DATA_DIR` ve `ATLAS_ENV_FILE` override'lari vardir.
- Runtime config pathleri `resolve_user_data_config_paths(...)` ile settings,
  memory, diagnostics, app log ve audit JSONL icin tek yerden normalize edilir.
  Frozen release settings/memory/diagnostics dosyalarini bundle root'a yazmaz.
- Startup shortcut sozlesmesi `StartupShortcutSpec` ile target path, working
  directory ve args'i test edilebilir hale geldi. Dev mode working directory
  proje cwd'sidir; frozen mode working directory exe klasorudur. Existing
  shortcut icin `overwrite=False` idempotent kalir; remove yalnizca kullanici
  Startup klasorundeki beklenen `Atlas Assistant.lnk` dosyasini siler.
- Release smoke kapsami genisletildi:
  config load, safe defaults, settings path, memory path, diagnostics path,
  desktop shell fallback, optional dependency missing fallback, no API key
  crash-free startup, startup shortcut pathleri ve secret persistence/export
  kontrolleri tek raporda dogrulanir.
- First-run guvenli varsayimlari korundu: API key yokken Realtime mock/fake
  modda kalir, audio fake defaulttur, model preset `GPT Mini`, voice input mode
  `wake_word`, desktop shell backend `headless` kalir.
- Settings JSON ve diagnostics export API key/secret yazmaz; unsupported
  `OPENAI_API_KEY`/`api_key` settings field'lari reddedilir, diagnostic payload
  maskelenir ve bounded kalir.
- README Phase 17 release hardening, build, release smoke, first-run checklist
  ve known issues/recovery notlariyla guncellendi.
- Yeni test dosyasi:
  `atlas/tests/test_phase17_release_hardening.py`.

Son sonuc:

- `python -m ruff check .` basarili.
- `python -m pytest -q` basarili: 220 passed.
- `python -m atlas.app.main --release-smoke` basarili; config/safe defaults,
  user-data paths, memory/diagnostics paths, desktop fallback, optional
  dependency fallback, API key yokken startup ve no-secret kontrolleri gecti.
- `python scripts/build.py` basarili; ruff format check, ruff lint, pytest,
  PyInstaller build ve build icindeki frozen smoke gecti.
- `dist\atlas-assistant\atlas-assistant.exe --release-smoke` basarili.

## Phase 18 - Local Telemetry ve Product Metrics

Durum: Tamamlandi.

Amac:

- Internet'e gondermeden, lokal ve masked metriklerle Atlas'in hizini ve
  hata oranini izlemek.

Kapsam:

- Local metrics store veya bounded JSONL.
- P95 latency, crash count, reconnect count, confirmation count.
- Diagnostics export icine masked metric summary.
- Kullanici tarafindan kapatilabilir telemetry setting.

Kabul kriterleri:

- Secret/user text metriklere full yazilmaz.
- Telemetry disabled ise yeni event yazilmaz.
- Diagnostic bundle sadece masked summary icerir.

Tamamlanan ciktilar:

- `atlas/app/telemetry.py` eklendi: `atlas.telemetry.v1` JSONL event store'u
  bounded event count/file size uygular, secret'lari maskeler ve metin/komut
  alanlarini preview + length formatina cevirir.
- Config, `.env.example`, persisted settings ve settings UI su alanlari
  destekler: `ATLAS_TELEMETRY_ENABLED`, `ATLAS_TELEMETRY_PATH`,
  `ATLAS_TELEMETRY_MAX_EVENTS`, `ATLAS_TELEMETRY_MAX_FILE_BYTES`.
- Frozen/dev runtime path resolution telemetry dosyasini da user-data kokune
  cozer; release smoke telemetry path ve disabled davranisini dogrular.
- Conversation orchestration latency/reconnect/transport error eventlerini,
  confirmation manager pending/approved/cancelled/timed_out eventlerini ve
  global crash reporter crash eventlerini telemetry store'a yazabilir.
- `DiagnosticExporter`, raw telemetry event dosyasini bundle'a koymak yerine
  masked summary ekler: event count, event type counts, crash count,
  reconnect count, confirmation count ve P95 latency metricleri.
- Yeni test dosyasi: `atlas/tests/test_phase18_local_telemetry.py`.

Son sonuc:

- `python -m ruff format .` basarili.
- `python -m ruff check .` basarili.
- `python -m pytest -q` basarili: 226 passed.
- `python -m atlas.app.main --release-smoke` basarili.
- `python scripts/build.py` basarili; PyInstaller build ve build icindeki
  frozen release smoke gecti.

## Phase 19 - Release Candidate QA ve Real Windows Setup Hardening

Durum: Tamamlandi.

Amac:

- Release adayini gercek Windows makineye tasimadan once fake-first readiness
  kapisi ve net manuel QA runbook'u olusturmak.

Kapsam:

- Manual tray/audio/realtime/wake-word/startup/diagnostics/telemetry QA
  checklist.
- Gercek API key, real audio device veya desktop dependency gerektirmeyen
  readiness/check komutu.
- Real QA gereken yerleri manual adim olarak belgelemek.

Kabul kriterleri:

- Readiness komutu default config ile real network/audio/desktop baslatmadan
  exit code 0 verir.
- Real Realtime mode secilip API key yoksa hard fail verir.
- Settings JSON icinde API-key benzeri deger veya unsupported secret field
  varsa fail eder ve secret degerini output'a yazmaz.
- Manual QA runbook'u tray/window, audio, wake-word, Realtime voice, PTT,
  Startup, diagnostics ve telemetry adimlarini kapsar.

Tamamlanan ciktilar:

- `atlas/packaging/readiness.py`, release adayini `PASS`, `WARN`, `FAIL` ve
  `MANUAL` durumlariyla raporlayan fake-first readiness katmanini ekledi.
- `python -m atlas.app.main --release-readiness`, full bootstrap oncesi config,
  mutable path, secret boundary, realtime mode, audio checklist, wake-word
  setup, desktop shell dependency/fallback, Startup shortcut spec, diagnostics
  plan ve local telemetry durumunu raporlar.
- Readiness gercek Realtime network'u acmaz, audio stream baslatmaz, desktop
  shell launch etmez ve Startup shortcut olusturup silmez.
- `docs/phase19_release_candidate_qa.md`, real Windows release adayinda
  manuel dogrulanacak tray/window, audio stream, wake-word, Realtime voice,
  push-to-talk, Startup shortcut, diagnostics ve telemetry adimlarini toplar.
- Yeni test dosyasi:
  `atlas/tests/test_phase19_release_candidate_qa.py`.

Son sonuc:

- `python -m ruff check .` basarili.
- `python -m pytest -q` basarili: 232 passed.
- `python -m atlas.app.main --release-smoke` basarili.
- `python -m atlas.app.main --release-readiness` basarili.
- `python scripts/build.py` basarili; PyInstaller build ve build icindeki
  frozen release smoke gecti.
- `dist\atlas-assistant\atlas-assistant.exe --release-smoke` basarili.
- `dist\atlas-assistant\atlas-assistant.exe --release-readiness` basarili.

## Phase 20 - Real Windows QA Kaydi ve v1.0 Handoff

Durum: Tamamlandi.

Amac:

- Phase 19 manual runbook'unu sonuc kaydi, release checklist ve known issues
  handoff'una baglamak.

Kapsam:

- Real Windows tray/audio/realtime/wake-word/startup/diagnostics/telemetry QA
  sonuc kayit artifact'i.
- v1.0 release checklist ve known issues/handoff dokumantasyonu.
- Real API key, audio device, desktop dependency ve Startup mutation isteyen
  isleri sadece explicit manual adim olarak birakmak.
- Fake-first readiness ve test sinirlarini bozmadan dokuman artifact'lerini
  test etmek.

Kabul kriterleri:

- Phase 20 QA artifact'i her manual gate icin result/evidence/known issue
  alanlari tasir.
- v1.0 checklist automated gate, frozen gate, manual gate ve known issue
  kararlarini tek yerde toplar.
- Takip dosyalari Phase 20'yi kesin sonraki adimla birlikte yansitir.
- Tracked dosyalara API key/secret veya raw diagnostics/telemetry yazilmaz.

Tamamlanan ciktilar:

- `docs/phase20_real_windows_qa_results.md`, source/frozen smoke-readiness
  sonucunu ve manual tray/window, audio, wake-word, Realtime voice, PTT,
  Startup, diagnostics ve telemetry sonucunu kaydetmek icin eklendi.
- `docs/v1_release_checklist.md`, v1.0 release gate'lerini, Phase 20'den
  tasinacak known issue'lari ve handoff kararlarini toplar.
- `docs/phase19_release_candidate_qa.md`, Phase 20 sonuc artifact'ine ve v1.0
  checklist'e yonlendirecek sekilde guncellendi.
- `atlas/tests/test_phase20_release_docs.py`, QA artifact'lerinin required
  manual gate bolumlerini ve fake-first/secret guvenligi notlarini tasidigini
  dogrular.
- Real API key, real audio stream, real desktop shell launch ve Startup shortcut
  mutation otomasyona alinmadi; hepsi manual checklist olarak kalir.
- `atlas/app/main.py`, no-key/mock wake/fake audio safe mode'da runtime startup
  hint'leri basacak sekilde guncellendi; exe'nin neden sesli cevap vermedigini
  first-run'da aciklar.
- Windows Speech provider eksiginde wake-word beklemeden canli ses QA yapmak
  icin `--live-realtime-now` CLI modu eklendi.
- Real audio assistant playback icin echo guard eklendi: playback sirasinda
  mikrofon input'u pause edilir, echo kaynakli `speech_started` ignore edilir,
  `response.done` sonrasinda local playback drain beklenir ve sonra input resume
  olur. Server VAD auto-interrupt kapatildi; interrupt karari echo-aware client
  orchestration'da verilir. Speaker queue kapasitesi de genisletildi.

Son sonuc:

- `python -m ruff check .` basarili.
- `python -m pytest -q` basarili: 238 passed.
- `python -m atlas.app.main --release-smoke` basarili.
- `python -m atlas.app.main --release-readiness` basarili; kaynak ortamda real
  Realtime/audio ayarlari inspect edildi ama network/audio stream acilmadi.
- `python scripts/build.py` basarili; ruff format check, ruff lint, pytest,
  PyInstaller build ve frozen smoke gecti.
- `dist\atlas-assistant\atlas-assistant.exe --release-readiness` basarili.

## Phase 21 - Wake-Word-First UI ve Kontrollu App/Browser Aksiyonlari

Durum: Devam ediyor; 21A plan reconciliation, 21B wake-word-first runtime
hardening, 21C modern ana asistan UI, 21D push-to-talk product UX ve 21E ilk
controlled browser/app action dilimi tamamlandi.

Yeni kullanici hedefi:

- Atlas `hey atlas` duyunca uyansin; idle durumda full Realtime session acik
  kalmasin.
- Modern, gunluk kullanim icin tasarlanmis ana asistan UI'i olsun.
- UI icinde bas-konus off/hold/toggle olarak kullanilabilsin.
- Tarayici ve bilgisayar uygulamalari icinde spesifik islemler yapabilsin,
  ancak bu yetenekler typed, whitelisted, app-specific ve fake-first
  testlenmis adapterlerle gelsin.

Plan:

- 21A: Dokuman/tracer reconciliation ve Phase 21'i aktif sonraki is yapma.
- 21B: Tamamlandi. Wake-word-first runtime hardening; idle durumda Realtime
  network yok, wake/PTT ile bounded session, session bitince wake listening/
  idle moda donus.
- 21C: Tamamlandi. Modern ana asistan penceresi; status,
  transcript/activity, model, voice mode, PTT, retry/recovery ve diagnostics
  controls.
- 21D: Tamamlandi. Bas-konus product UX; UI button state, hold/toggle/off/
  manual persistence, cancel/reset ve wake-word ile cakismayan lifecycle.
- 21E: Ilk guvenli dilim tamamlandi. Kontrollu browser/app aksiyonlari;
  `browser.controlled_action` typed URL/web search/YouTube search, default veya
  whitelisted browser target; `app.controlled_action` whitelist-only app launch
  ve VS Code workspace/home proje acma. Future raw screen/keyboard actions HIGH
  risk confirmation sinirinda kalir.

Plan artifact'i:

- `docs/phase21_wake_word_ui_control_plan.md`
- `docs/v1_release_checklist.md`, Phase 21 product scope tamamlanmadan v1.0'in
  hazir sayilmamasi icin gate notuyla guncellendi.
- `atlas/tests/test_phase21_plan_docs.py`, Phase 21 kapsam maddelerinin ve
  dokuman linklerinin korunmasini test eder.

Kabul sinirlari:

- Unit testler fake-first kalir.
- Real API/audio/browser/desktop mutation sadece explicit manual QA olur.
- API key ve secret degerleri tracked dosyalara yazilmaz.
- `--live-realtime-now` manual QA/debug bypass olarak kalir; product default
  wake-word-first olur.

21B tamamlanan ciktilar:

- `ATLAS_REALTIME_PRECONNECT` default'u false yapildi; normal runtime otomatik
  preconnect'i `wake_word` veya PTT urun modlarinda calistirmaz. Manual/debug
  bypass olarak `--live-realtime-now` korunur.
- `ATLAS_REALTIME_WAKE_SESSION_IDLE_TIMEOUT_SECONDS` eklendi. Wake-word ile
  acilan Realtime session idle timeout'a ulasinca audio/session kapanir,
  lifecycle `listening` olur ve wake listener yeniden baslar.
- Aktif wake session sirasinda tekrar gelen wake event'i ikinci session
  baslatmaz.
- PTT response tamamlaninca veya cancel olunca Realtime session kapanir; PTT
  idle durumda preconnected/full Realtime session birakmaz.
- Recoverable Realtime transport error artik otomatik idle reconnect yapmaz;
  session kapanir, wake listening'e donulur ve son hata UI/status/log tarafinda
  gorunur kalir.
- Missing real wake provider/fallback status modeli korunur:
  `describe_wake_word_setup`, `StatusModel` ve assistant wake setup label/hint
  fake-first testlerle gorunur kalmaya devam eder.
- Yeni test dosyasi:
  `atlas/tests/test_phase21b_wake_word_runtime.py`.

21C tamamlanan ciktilar:

- Ana asistan penceresi current state'i idle/listening/active/speaking/error/
  sleeping olarak okunur hale getirir ve PTT button state'i disabled/idle/
  listening/responding/error olarak view modelde tasir.
- Connection state, wake-word setup/fallback, `GPT 1.5` / `GPT Mini` model
  preset selector, wake word / PTT hold / PTT toggle / manual voice mode
  selector, recent activity feed, son tool/action sonucu, last error +
  retry/recovery, diagnostics export ve settings/memory/diagnostics
  shortcut'lari tek gunluk kullanim yuzeyinde gorunur.
- Model ve voice mode secimleri `SettingsController` uzerinden persisted
  non-secret settings'e yazilir; `OPENAI_API_KEY` veya secret alanlari settings
  JSON'a yazilmaz.
- Optional pywebview assistant API'si fake module/adapter sinirinda model,
  voice mode, PTT, retry ve shortcut callback'lerini test eder; gercek desktop
  automation unit testlere girmez.
- UI retry/recovery, `wake_word` ve PTT urun modlarinda Realtime preconnect
  yapmaz; manual/debug preconnect karari `ATLAS_REALTIME_PRECONNECT` ve manual
  voice mode sinirinda kalir.
- Guncellenen test dosyasi:
  `atlas/tests/test_phase14_assistant_window.py`.

21D tamamlanan ciktilar:

- Ana assistant view'da voice mode secimi `Wake word`, `PTT hold`,
  `PTT toggle` ve `Manual` olarak netlestirildi; secim existing
  `SettingsController` uzerinden non-secret persisted settings JSON'a yazilir.
- Hold mode UI davranisi pointer down ile capture baslatir, pointer up ile
  commit/response akisina gecer ve pointer capture kullanir. Toggle mode click
  davranisi ilk basista capture, ikinci basista commit/response olacak sekilde
  ayrildi.
- Wake-word ve manual modlarda PTT button disabled/off state gosterir; manual
  mod debug/manual sinirinda kalir ve idle product default'u Realtime
  preconnect'e cevirmeyi surdurmez.
- PTT cancel/reset callback'i main assistant fake shell API'sine eklendi.
  Listening/responding/error durumlarinda cancel session'i bounded sekilde
  kapatip idle state'e doner.
- PTT state listener ana assistant view'i headless/fake shell icinde async
  state degisimlerinde senkron tutar. Response error, PTT error status'una,
  `last_error` yuzeyine ve activity feed error kaydina yansir.
- Runtime settings save listener'i voice mode/model degisikliklerini calisan
  orchestrator, Realtime client, wake listener ve PTT controller config'ine
  uygular; mode degisiminde wake listener/PTT session cakismasi temizlenir.
- Guncellenen test dosyalari:
  `atlas/tests/test_phase12_push_to_talk.py`,
  `atlas/tests/test_phase14_assistant_window.py`.

Dogrulama:

```powershell
python -m ruff check .
python -m pytest -q
python -m atlas.app.main --release-smoke
python -m atlas.app.main --release-readiness
python scripts/build.py
```

Son sonuc:

- `python -m ruff check .` basarili.
- `python -m pytest -q` basarili: 250 passed.
- Source release smoke ve readiness basarili; readiness real Realtime/audio
  ayarlarini sadece raporladi, network/audio stream acmadi.
- `python scripts/build.py` basarili; ruff format check, ruff lint, pytest,
  PyInstaller build ve frozen smoke gecti.

## Phase 23+ - Live Screen ve Agentic App Control

Durum: Devam ediyor; Phase 23 live screen context foundation, Phase 24 UIA/OCR
element targeting ikinci fake-first confidence policy source slice'i, Phase 25
agentic action loop foundation ve Phase 26 common app packs ilk fake-first
source slice'i tamamlandi.
Ayrintili plan:
`docs/phase23_live_screen_agentic_app_control_plan.md`.

Yeni hedef:

- Atlas calisirken kullanici izniyle canli ekran baglami okuyacak, aktif
  pencereyi ve uygulama durumunu anlayacak.
- Hazir tool olmayan durumlarda bile AI/vision muhakemesiyle ekrandaki
  input, buton, sekme, arama alani ve sonuc elementlerini bulup islem
  yapabilecek.
- Spotify ornegi hedef kabul senaryosudur: Atlas'in Spotify search tool'u
  olmasa bile ekrani okuyup arama alanini bulmasi, sarki adini yazmasi,
  sonucu acmasi ve playback durumunu verify etmesi beklenir.
- Genel hareket sirasi semantic tool -> app-specific adapter -> Windows UI
  Automation/accessibility -> OCR/vision-guided element -> active-window
  coordinate fallback olacaktir.
- Her otomasyon adimi observe-act-observe dongusuyle dogrulanacak; user stop,
  wrong-window, low-confidence ve sensitive-screen durumlari loop'u durduracak.

Fazlar:

- Phase 23: Live screen context foundation. Screen capture adapter, active
  window metadata, masked `screen.observe`, UI indicator, pause/resume ve fake
  screenshot tests. Fake-first adapter/model/tool/config katmani ve
  UI/status/settings pause/resume kontrol dilimi tamamlandi.
- Phase 24: UIA/OCR ve element targeting. `ScreenScene`, `ui.inspect`,
  element finder, confidence policy ve fake UIA/OCR fixtures.
- Phase 25: Vision-guided action loop. `TaskPlan`, `ActionStep`,
  `app.agentic_action`, fake executor/verifier, max-step/max-duration guard,
  verify ve cancel/recovery ilk foundation dilimi tamamlandi.
- Phase 26: Common app packs. Spotify, Chrome/Edge ve WhatsApp ilk fake pack
  akislari tamamlandi; File Explorer, VS Code, YouTube/web media ve
  chat/media uygulamalari icin genisletme siradadir.
- Phase 27: Workflow memory. Kullanici aliskanliklari, app tercihleri ve
  tekrar eden routine'ler secret saklamadan memory'ye baglanir.
- Phase 28: Reliability/safety/evaluation. App automation benchmark, sensitive
  screen matrix, multi-monitor/DPI QA ve release artifact'leri.
- Phase 29: Production hardening. Event-driven sampling, model routing,
  latency/CPU budget, crash recovery ve long-running stability.
- Phase 30: Powerful personal assistant release. Gunluk bilgisayar islerinde
  ekran-goruslu, tool-less fallback yapabilen, durdurulabilir ve verified
  Atlas release'i.

Kabul sinirlari:

- Screen context kullaniciya gorunur olacak ve pause/resume edilebilecek.
- Varsayilan davranis full-screen recording saklamayacak; diagnostics bounded
  ve masked kalacak.
- Unit testler gercek ekran, mouse, klavye veya app mutation yapmayacak.
- Odeme, satin alma, dosya silme, gercek mesaj gonderme, admin/sistem
  degisikligi ve gizli veri okuma gibi akislar explicit user intent ve policy
  gate disinda otomatik tamamlanmayacak.

Source slice ciktilari:

- `atlas/vision` paketi eklendi: `Bounds`, `ActiveWindowMetadata`,
  `ScreenCaptureMetadata`, `TextBlock`, fake screen capture provider, fake
  foreground window provider, fake visible text provider ve
  `ScreenContextObserver`.
- `ATLAS_SCREEN_CONTEXT_ENABLED`, `ATLAS_SCREEN_CAPTURE_PROVIDER`,
  `ATLAS_SCREEN_OBSERVE_INTERVAL_MS`, `ATLAS_SCREEN_MAX_FRAME_BYTES`,
  `ATLAS_SCREEN_MAX_TEXT_BLOCKS` ve `ATLAS_SCREEN_MAX_METADATA_ITEMS` config
  alanlari eklendi.
- `screen.observe` tool'u default registry'ye eklendi. Screen context kapaliyken
  provider cagirmadan reddeder; acikken fake provider uzerinden active-window
  summary, screenshot metadata ve masked text preview dondurur.
- Unit testler disabled-mode, fake screenshot provider, fake window metadata
  provider, masking, max text block limiti, unsupported provider ve registry
  schema davranisini gercek ekran/mouse/klavye/API kullanmadan dogrular.
- Screen context status modeli enabled/off/paused/running state'ini, capture
  provider'i ve observe interval'i tasir; tray quick action modeli ve ana
  assistant UI "Screen context: off/on/paused" indicator'unu gosterir.
- Settings persistence `ATLAS_SCREEN_CONTEXT_ENABLED`,
  `ATLAS_SCREEN_CAPTURE_PROVIDER`, `ATLAS_SCREEN_OBSERVE_INTERVAL_MS` ve
  mevcut frame/text/metadata limitlerini secret yazmadan okuyup yazar.
- Pause/resume runtime-only kalir. Paused modda `screen.observe` fake provider,
  window provider veya text provider cagirmadan durur; resume sonrasi config
  enabled ise fake provider observe tekrar calisir.
- Phase 24 ilk fake-first source slice'i tamamlandi: accessibility/UIA provider
  contract'i, fake accessibility provider, `AccessibilityElement`,
  `ScreenScene`, source availability/privacy metadata, deterministic
  `ElementCandidate` finder ve `ui.inspect` tool'u eklendi.
- `ui.inspect`, screen context disabled veya paused moddayken fake screenshot,
  window, text veya UIA provider cagirmadan structured disabled/paused result
  dondurur. Enabled/running modda fake scene, masked OCR/text blocks, masked
  accessibility elements ve optional `query`/`role`/`limit` candidate search
  dondurur.
- Phase 24 ikinci fake-first source slice'i confidence policy'yi genisletti:
  exact text, case-insensitive, partial/token ve deterministic fuzzy-ish match;
  role-only ve role+query scoring; disabled element penalty; focused/enabled/
  bounds/source bilgisini koruyan safe candidate payload; no-match,
  low-confidence ve ambiguous durumlari icin `target_found`, `ambiguous`,
  `top_confidence` ve `reason` alanlari eklendi.
- Fake scene fixture'lari Spotify-like search/play/result, WhatsApp-like new
  chat/search/chat text, browser-like address/search/tab/button/text ve
  secret-like UIA/OCR masking orneklerini kapsar.
- Phase 24 config/settings alanlari eklendi:
  `ATLAS_UIA_ENABLED`, `ATLAS_OCR_PROVIDER`, `ATLAS_UIA_MAX_ELEMENTS` ve
  `ATLAS_UI_INSPECT_MAX_CANDIDATES`. Settings JSON secret yazmaz.
- Phase 25 ilk fake-first foundation slice'i tamamlandi: `atlas/agent`
  altinda `TaskPlan`, `ActionStep`, fake action executor ve verifier contract'i
  eklendi; `app.agentic_action` default registry'ye baglandi.
- `app.agentic_action` bounded input schema tasir: `goal`, `target_app`,
  `allowed_actions`, `max_steps`, `max_duration_seconds`,
  `verification_target` ve deterministic `cancel_requested`.
- Loop semantic tool -> app adapter -> UIA -> OCR/vision -> coordinate fallback
  karar sirasini plan payload'inda modeller; gercek semantic/app pack veya
  coordinate mutation calistirmaz.
- Disabled/paused screen context modunda provider veya executor cagirmaz.
  Wrong-window, sensitive-screen, ambiguous, low-confidence, no-match,
  max-step, max-duration, disallowed-action ve cancel durumlari structured
  stop/recovery payload'i dondurur.
- Spotify-like fake acceptance flow'u observe -> search edit candidate ->
  fake type text -> result/play/verify trace'i uretir. Gercek click/type/
  hotkey, full screenshot bytes, diagnostics screenshot dump veya app mutation
  yoktur.
- Phase 26 ilk fake-first source slice'i tamamlandi: `atlas/agent/app_packs.py`
  common app pack contract'i Spotify, Chrome/Edge browser ve WhatsApp akislari
  icin pack metadata, `app_context`, semantic contract, vision fallback
  contract ve app-specific fake state payload'larini tasir.
- `app.agentic_action` Spotify search/play yaninda Chrome/Edge browser
  search/page verify ve WhatsApp chat search/draft/read-visible-summary
  akislarini planlar. WhatsApp draft mesaj gondermez; browser flow'u real
  network navigation yapmaz.
- Real Windows UIA/OCR/capture adapter, full screenshot bytes, diagnostics
  screenshot dump, mouse/keyboard/action, File Explorer/VS Code/YouTube packs
  ve workflow memory entegrasyonu henuz eklenmedi.

Dogrulama:

```powershell
python -m ruff check .
python -m pytest -q
```

Son sonuc:

- `python -m ruff check .` basarili.
- `python -m pytest atlas/tests/test_phase25_agentic_action_loop.py -q`
  basarili: 9 passed.
- `python -m pytest atlas/tests/test_phase25_agentic_action_loop.py atlas/tests/test_phase26_common_app_packs.py -q`
  basarili: 13 passed.
- `python -m pytest atlas/tests/test_phase24_uia_ocr_screen_scene.py atlas/tests/test_phase25_agentic_action_loop.py atlas/tests/test_phase26_common_app_packs.py`
  basarili: 23 passed.
- `python -m pytest atlas/tests/test_phase24_uia_ocr_screen_scene.py -q`
  Phase 24 odakli regression olarak korunur.
- `python -m pytest atlas/tests/test_phase23_live_screen_context.py -q`
  Phase 23 odakli regression olarak korunur.
- `python -m pytest atlas/tests/test_phase23_live_screen_context.py atlas/tests/test_phase24_uia_ocr_screen_scene.py -q`
  basarili: 17 passed.
- `python -m pytest atlas/tests/test_phase25_agentic_action_loop.py atlas/tests/test_phase23_live_screen_context.py atlas/tests/test_phase24_uia_ocr_screen_scene.py atlas/tests/test_phase23_live_screen_agentic_plan_docs.py -q`
  basarili: 28 passed.
- `python -m pytest -q` basarili: 299 passed.

## Phase Takip Tablosu

| Phase | Durum | Cikis Kriteri |
| --- | --- | --- |
| 11 - Plan Reconciliation ve Control Plane | Tamamlandi | Voice mode + model preset config/UI testleri gecti |
| 12 - Bas-Konus Runtime | Tamamlandi | PTT hold/toggle fake runtime testleri gecti |
| 13 - Realtime Latency/Barge-in/Recovery | Tamamlandi | interruption + reconnect + latency tracer testleri gecti |
| 14 - Ana Asistan Arayuzu | Tamamlandi | Main window PTT/model/status callbacks test edilir |
| 15 - Gercek Ses Deneyimi | Tamamlandi | live audio checklist ve voice UX fake-first testleri gecti |
| 16 - Tool Yetkinligi ve Guvenlik | Tamamlandi | guvenli tool kapsam genisledi, HIGH policy bozulmadi |
| 17 - Release Hardening | Tamamlandi | dev + frozen smoke gecer |
| 18 - Local Telemetry | Tamamlandi | masked local metrics calisir |
| 19 - Release Candidate QA | Tamamlandi | fake-first readiness + manual runbook hazir |
| 20 - Real Windows QA Kaydi | Tamamlandi | QA artifact + v1.0 checklist/handoff hazir |
| 21 - Wake-Word UI ve Kontrollu Aksiyonlar | Source tamamlandi | 21E ilk controlled browser/app action dilimi tamamlandi; real Windows manual QA sirada |
| 22 - Controlled Computer/App Actions | Devam ediyor | system control + onaysiz desktop/app action source slice eklendi |
| 23 - Live Screen Context | Source tamamlandi | Fake-first screen.observe ve UI indicator/pause source foundation tamamlandi |
| 24 - UIA/OCR Element Targeting | Source tamamlandi | ui.inspect confidence policy, ambiguity/low-confidence ve fake app fixtures tamamlandi |
| 25 - Vision-Guided Action Loop | Ilk source tamamlandi | fake-first `app.agentic_action`, TaskPlan/ActionStep ve structured stops |
| 26 - Common App Packs | Ilk source tamamlandi | Spotify/Chrome-or-Edge/WhatsApp fake app pack fixtures; File Explorer/VS Code/web media sirada |
| 27 - Workflow Memory | Planlandi | routine ve app preference memory, secret saklamadan |
| 28 - Reliability/Safety Evaluation | Planlandi | app automation benchmark ve sensitive-screen QA |
| 29 - Production Hardening | Planlandi | event-driven sampling, model routing ve stability budgets |
| 30 - Powerful Personal Assistant Release | Planlandi | gunluk app isleri verified agentic control ile tamamlanir |

## Calisma Kurallari

- Her phase sonunda bu dosyada phase durumu guncellenir.
- Kod degisikligi yapildiysa ilgili testler ve mumkunse `python -m pytest -q`
  calistirilir.
- Realtime API, OpenAI model/event isimleri veya Realtime davranislari
  uygulanmadan once resmi OpenAI dokumantasyonundan dogrulanir.
- Mevcut dirty worktree korunur; ilgisiz kullanici degisiklikleri revert
  edilmez.
- Unit testler fake-first kalir; real API, real audio ve real desktop
  automation sadece explicit/manual smoke kapsaminda kullanilir.
- API key ve secret degerleri tracked dosyalara yazilmaz.

## Kesin Sonraki Adim

Phase 26 common app packs ilk fake-first source slice tamamlandi. Siradaki net
adim File Explorer, VS Code ve YouTube/web media fixture'larini ayni pack
sozlesmesine eklemek; app-specific state payload'larini workflow memory'ye
hazirlamak ve real desktop/screen mutation'i explicit manual QA disinda kapali
tutmaktir.
