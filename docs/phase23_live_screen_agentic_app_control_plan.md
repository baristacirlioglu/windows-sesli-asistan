# Phase 23+ Live Screen And Agentic App Control Plan

Status: In progress
Owner: Atlas
Created: 2026-05-12
Updated: 2026-05-20

## Product Intent

Atlas'in sonraki buyuk hedefi, yalnizca hazir tool'lari calistiran bir sesli
asistan olmaktan cikmasi ve kullanicinin bilgisayarini ekrani anlayarak
kullanabilen guclu bir kisisel asistana donusmesidir.

Atlas calisirken kullanici ekrani hakkinda canli, izinli ve gorunur bir baglam
tutabilmelidir. Kullanici "Spotify'da su sarkiyi ara", "WhatsApp'ta Ayse'yi
bul", "Chrome'da bu sekmeyi toparla" veya "bu uygulamada ayari degistir" dediginde
hazir app-specific tool yoksa bile Atlas su sirayi izlemelidir:

1. Ekrani ve aktif pencereyi algila.
2. UI Automation/accessibility, OCR ve gorsel model ile uygulamanin durumunu
   anla.
3. En guvenilir yolu sec: semantic tool, app adapter, accessibility element'i
   veya vision-guided click/type.
4. Kucuk, denetlenebilir adimlarla islemi yap.
5. Her adimdan sonra ekrani tekrar okuyup dogru ilerledigini kanitla.

Bu plan Phase 22'de eklenen controlled computer/app action katmanini daha akilli,
daha genel ve daha kullanisli bir "computer-use agent" katmanina tasir.

## North Star Experience

Atlas'in hedef deneyimi:

- Kullanici dogal dille hedef soyler; Atlas uygulama icinde calisir.
- Atlas hangi uygulamada oldugunu, hangi ekranin acik oldugunu ve hangi
  buton/input/sekmenin isleme uygun oldugunu anlayabilir.
- Spotify, Chrome, WhatsApp, File Explorer, VS Code, YouTube, Discord, VLC ve
  benzeri sik kullanilan uygulamalarda temel akislari tamamlayabilir.
- App-specific tool yoksa ekrandaki metinleri, ikonlari, focus durumunu ve
  layout'u kullanarak guvenli bir fallback yolu dener.
- Hata yaptiginda kendini tekrar gozlemler, geri alir veya kullaniciya kisa ve
  net bir durum bildirir.
- Gizli veri, odeme, silme, gonderme, sistem ayari ve admin yetkisi isteyen
  islerde policy gate'leri devrede kalir; rutin navigasyon akici kalir.

## Guiding Principles

- Semantic-first: App API, Chrome extension, DevTools, Windows UI Automation
  veya app-specific adapter varsa koordinat tiklamadan once bunlar kullanilir.
- Vision as fallback: Hazir tool yoksa Atlas ekran goruntusu ve OCR ile
  hedefi bulur, ancak confidence dusukse daha fazla gozlem yapar.
- Observe-act-observe: Her otomasyon adimi sonrasi ekran tekrar okunur.
- Active-window scoped: Genel click/type/hotkey sadece hedef pencere ve aktif
  scope icinde calisir.
- Visible and controllable: Kullanici ekran gorusu acikken bunu UI'da gorur ve
  tek tikla durdurabilir.
- No silent recording: Varsayilan davranis kalici video/screenshot kaydi
  tutmaz; diagnostics yalnizca bounded, masked ve opt-in artifact uretir.
- Fake-first engineering: Unit testler gercek ekran, mouse, klavye, API veya
  uygulama mutasyonu yapmaz; fixture screenshot, fake UIA tree ve recording
  adapters kullanir.

## Capability Layers

### Layer 0 - Existing Atlas Runtime

- Wake word, PTT, Realtime audio, tool registry, safety/audit/masking, memory,
  telemetry, modern assistant UI ve Phase 22 controlled actions korunur.
- Phase 23+ bu temelin uzerine yeni screen perception ve action loop ekler.

### Layer 1 - Live Screen Context

- Aktif monitor/pencere screenshot capture.
- Aktif pencere basligi, process name, bounds ve foreground state.
- Frame diff: ekran degisti mi, spinner/loading devam ediyor mu, yeni sayfa
  acildi mi.
- OCR text blocks: metin, bounding box, confidence.
- UI Automation/accessibility snapshot: element role, name, value, enabled,
  focused, bounds ve parent-child iliskisi.
- Privacy filter: password fields, token-like text, private windows ve
  user-defined privacy zones.

### Layer 2 - UI Understanding

- OCR + UIA + active window metadata tek `ScreenScene` modelinde birlesir.
- Element finder su sorgulari cevaplar:
  - "Search kutusunu bul"
  - "Spotify'daki arama alanini bul"
  - "Ayse yazan sohbeti bul"
  - "Play butonunu bul"
- Confidence skoru, alternatif hedefler ve neden secildigi kaydedilir.
- App context graph, uygulamanin son bilinen durumunu ve son aksiyon sonucunu
  tutar.

### Layer 3 - Agentic Action Loop

- Kullanici istegi `TaskPlan` haline gelir: hedef, uygulama, risk, adimlar,
  durma kosullari ve verify kriterleri.
- Executor her adimda bir action calistirir: focus app, click element, type,
  hotkey, wait, read screen, open app, semantic adapter call.
- Action sonrasi verifier ekran baglamini tekrar okur ve beklenen degisimin
  oldugunu kontrol eder.
- Loop limitleri: max step, max duration, repeated-failure guard ve cancel
  callback.
- Kullanici "dur" dediginde tum pending action loop kapatilir.

### Layer 4 - Common App Packs

App pack'ler genel vision fallback'i app bilgisiyle guclendirir:

- Spotify: arama, parca/album/sanatci bulma, cal/durdur, siradaki/onceki,
  playlist acma, ses ve oynatma durumu verify.
- Chrome/Edge: sekme bulma, URL/search, sayfa icinde element tiklama, form
  doldurma, sayfa metni ozetleme, download/open flow.
- WhatsApp: sohbet arama, mesaj taslagi hazirlama, gelen mesaj okuma/ozetleme;
  gercek send policy gate arkasinda kalir.
- File Explorer: klasor bulma, dosya acma, dosya secme; silme/tasima/yazma ayri
  risk policy gerektirir.
- VS Code: proje acma, dosya bulma, terminal/panel focus, test komutu onerme
  veya calistirma policy gate'i.
- YouTube/web media: arama, video acma, pause/play, caption/description okuma.
- Discord/Slack benzeri chat apps: kanal/sohbet bulma ve taslak yazma; gonderme
  risk policy ile ayrilir.

### Layer 5 - Personal Workflow Automation

- Kullanici aliskanliklari memory'de guvenli preference olarak tutulur:
  favori uygulamalar, sik aranan playlist'ler, calisma klasorleri, browser
  tercihleri, dil/cevap stili.
- Atlas tekrar eden workflow'lari "routine" olarak onerebilir:
  calisma ortami ac, muzik baslat, sabah sekmelerini hazirla, toplantidan once
  gerekli dokumanlari ac.
- Routine'ler typed action listesi olarak saklanir; secret veya hassas metin
  saklanmaz.

## Phase Breakdown

## Phase 23 - Live Screen Context Foundation

Amac:

- Atlas'a canli ekran baglami kazandirmak, ama henuz genis otomasyon
  yaptirmamak.

Kapsam:

- `atlas/vision` veya benzer paket altinda screen capture adapter contract'i.
- Windows icin adapter karari:
  - Baslangic: `mss`/PIL gibi basit screenshot adapter veya mevcut Windows API
    wrapper'i.
  - Sonraki: Windows Graphics Capture dusunulebilir.
- Foreground window metadata provider: title, process, bounds.
- `screen.observe` tool'u:
  - active window summary,
  - optional screenshot metadata,
  - OCR/UIA snapshot availability,
  - masked text preview.
- UI'da "Screen context: on/off" indicator ve pause/resume control.
- Ekran gorusu acikken audit ve telemetry eventleri.
- Unit test fixture'lari: fake screenshot, fake active window, fake OCR text.

Kabul kriterleri:

- Atlas gercek mouse/keyboard kullanmadan aktif pencereyi ve ekran ozetini
  fake-first okuyabilir.
- Screen context kapaliyken hicbir screenshot alinmaz.
- Diagnostics secret veya full screenshot dump'lamaz.
- README ve tracer dosyalari live screen mode'u acikca anlatir.

## Phase 24 - UIA, OCR And Element Targeting

Amac:

- Atlas'in ekrandaki hedefleri guvenilir sekilde bulmasini saglamak.

Kapsam:

- Windows UI Automation adapter contract'i:
  - element role/name/value/bounds/enabled/focused.
  - fake UIA tree tests.
- OCR provider contract'i:
  - baslangic icin optional dependency veya pluggable provider.
  - OCR yoksa UIA-only degraded mode.
- `ScreenScene` modeli:
  - active window metadata,
  - screenshot size,
  - text blocks,
  - accessibility elements,
  - privacy masked fields.
- `ui.inspect` tool'u:
  - app/window state summary,
  - clickable/input elements list,
  - element candidate search.
- Element targeting policy:
  - exact text,
  - fuzzy text,
  - role + nearby label,
  - app-specific hint,
  - coordinate fallback with confidence.

Kabul kriterleri:

- "Search", "Ara", "Play", "New chat" gibi fixture elementleri deterministic
  bulunur.
- Confidence dusukse action yerine "hedef belirsiz" sonucu doner.
- Unit testler gercek UIA/OCR dependency'si olmadan calisir.

## Phase 25 - Vision-Guided Action Loop

Amac:

- Hazir tool olmadiginda Atlas'in ekrani kullanarak islemi bitirebilmesi.

Kapsam:

- `TaskPlan` ve `ActionStep` modelleri.
- `app.agentic_action` veya `computer.use` tool'u:
  - goal,
  - target_app,
  - allowed_actions,
  - max_steps,
  - risk profile,
  - verification target.
- Planner stratejisi:
  - once semantic app tool,
  - sonra UIA element action,
  - sonra OCR/vision element action,
  - en son active-window coordinate action.
- Executor:
  - focus target app,
  - observe,
  - click/type/hotkey,
  - wait,
  - observe,
  - verify.
- Cancel/recovery:
  - user stop,
  - repeated failure,
  - unexpected app/window change,
  - sensitive screen detected.
- App UI'da current agent step ve last observed state gorunur.

Kabul kriterleri:

- Spotify fixture flow'u: "sarki ara" hedefi search alanini bulur, metni yazar,
  enter/play adimini planlar ve sonucu verify eder.
- Hazir Spotify search tool'u olmadan visual/UIA fallback testleri gecirir.
- Loop max step/duration limitlerini asamaz.
- Her action audit ve telemetry event'i uretir.

## Phase 26 - Common App Packs

Durum: Fake-first source dilimleri genisletildi. Spotify search/play,
Chrome/Edge browser search/page verify, WhatsApp chat search/draft/
read-visible-summary, File Explorer folder/search/open-visible-file, VS Code
project/file/terminal focus ve YouTube/web media search/video/media verify
akislarini `atlas/agent/app_packs.py` common pack sozlesmesi uzerinden
`app.agentic_action` plan payload'ina baglar.

Amac:

- Sik kullanilan uygulamalarda guvenilir, hizli ve dogal islemler saglamak.

Kapsam:

- Spotify pack:
  - search song/artist/album/playlist,
  - play selected result (ilk fake flow tamamlandi),
  - pause/play/next/previous,
  - current playback visible state verify.
- Chrome/Edge pack:
  - tab list/read current page through extension/DevTools where possible,
  - page search (ilk fake flow tamamlandi),
  - click by accessible text,
  - form fill draft mode.
- WhatsApp pack:
  - search chat (ilk fake flow tamamlandi),
  - open chat,
  - draft message (fake-only, send yok),
  - read visible conversation summary with privacy masking (ilk fake state
    payload'i eklendi).
- File Explorer pack:
  - open common folders (fake folder context),
  - search files,
  - select/open visible file intent (fake-only),
  - destructive operations out of scope until policy gate.
- VS Code pack:
  - open project fake state with workspace/home path policy metadata,
  - quick open file,
  - focus terminal,
  - read diagnostics panel when visible.
- YouTube/web media pack:
  - search media,
  - verify video/page title,
  - verify visible media state/control without real browser navigation.

Kabul kriterleri:

- Her app pack fake app state ve fake desktop adapter ile test edilir.
- App pack yoksa generic agentic action loop fallback calisir.
- App-specific action ile raw click fallback arasinda audit'te fark gorunur.

## Phase 27 - Workflow Memory And Personalization

Amac:

- Atlas'in kullanicinin bilgisayar kullanim tarzini hatirlayip daha hizli
  hareket etmesi.

Kapsam:

- App usage preferences:
  - preferred browser,
  - favorite Spotify playlists,
  - common WhatsApp contacts as user-provided aliases,
  - work folders,
  - morning/evening routines.
- Routine model:
  - typed action list,
  - app requirements,
  - risk gates,
  - last success/failure metadata.
- UI'da routine management:
  - view,
  - disable,
  - delete,
  - rerun.

Kabul kriterleri:

- Memory secret saklamaz.
- Routine action listeleri masked diagnostics ile export edilir.
- Kullanici routine'i silebilir veya memory'yi kapatabilir.

## Phase 28 - Reliability, Safety And Evaluation

Amac:

- Agentic app control'un gercek Windows ortaminda guvenilirligini olcmek ve
  release kapisina baglamak.

Kapsam:

- App automation benchmark:
  - Spotify search/play,
  - Chrome search/tab flow,
  - WhatsApp chat search/draft,
  - File Explorer open/search,
  - VS Code quick open.
- Metrics:
  - task success rate,
  - average steps,
  - recovery count,
  - wrong-target prevention,
  - user cancel latency,
  - screen observe latency.
- Safety test matrix:
  - private window,
  - password field,
  - payment/checkout,
  - delete/send/admin action,
  - multi-monitor,
  - DPI scaling.
- Manual QA artifacts:
  - fixture run,
  - live Windows run,
  - app version notes,
  - known failure patterns.

Kabul kriterleri:

- Release candidate icin app benchmark artifact'i vardir.
- Sensitive action policy beklenen yerde durdurur veya explicit user intent
  ister.
- Wrong-window/wrong-element action regression testleri vardir.

## Phase 29 - Production Hardening

Amac:

- Ekran-goruslu agentic control'u gunluk kullanimda stabil ve maliyet kontrollu
  hale getirmek.

Kapsam:

- Event-driven screen sampling:
  - active task sirasinda daha sik,
  - idle durumda dusuk frekans veya kapali,
  - frame diff ile gereksiz model cagrilarini azaltma.
- Model routing:
  - basit UIA/OCR kararlarini lokal deterministic kodla yap,
  - gorsel muhakeme gerektiginde vision/reasoning model kullan,
  - Realtime voice response ile agentic loop status'unu senkron tut.
- Performance budgets:
  - observe < 300 ms local metadata,
  - action verify < 1.5 s hedef,
  - cancel < 150 ms.
- Crash recovery:
  - incomplete task state,
  - adapter failure,
  - app not installed,
  - stale window handles.

Kabul kriterleri:

- Atlas uzun sure calisirken CPU/memory stabil kalir.
- Screen context pause/resume sorunsuzdur.
- Agentic action loop crash sonrasi guvenli idle/listening state'e doner.

## Phase 30 - Powerful Personal Assistant Release

Amac:

- Atlas'i kullanicinin gunluk bilgisayar islerinde guvenle kullanabilecegi
  guclu bir kisisel asistana donusturmek.

Release hedefi:

- Kullanici "Spotify'da X'i ara ve cal", "Chrome'da bu konuyu ac", "WhatsApp'ta
  Y sohbetini bul ve taslak yaz", "Downloads'taki PDF'i ac", "VS Code'da su
  projeyi ac" dediginde Atlas isi tamamlar veya neden tamamlayamadigini net
  soyler.
- Atlas ekran durumunu anlayabilir, app tool yoksa AI/vision fallback ile
  hareket edebilir ve yaptigi her adimi verify eder.
- Kullanici her an durdurabilir.
- Hassas/veri kaybi riski tasiyan aksiyonlar policy gate disinda otomatik
  tamamlanmaz.
- QA benchmark, release checklist ve diagnostics bu yetenegi kanitlar.

## Spotify Example Flow

Kullanici: "Atlas, Spotify'da Daft Punk Get Lucky ara ve cal."

Beklenen agentic flow:

1. Spotify acik mi bak; degilse `app.controlled_action/open_app` ile ac.
2. Active window Spotify mi verify et.
3. UIA veya OCR ile arama alanini bul.
4. Arama alanina tikla veya focus et.
5. "Daft Punk Get Lucky" yaz.
6. Enter veya gorunen sonuc elementine tikla.
7. Play state'ini verify et:
   - play/pause button state,
   - now playing text,
   - media key state veya visible playback area.
8. Basariliysa kisa cevap ver; basarisizsa son gorulen state'i soyle ve
   recovery oner.

Bu ornek, Spotify'a ozel direct search API/tool olmadan da ekran gorusu,
accessibility, OCR ve controlled desktop action loop ile tamamlanabilmelidir.

## Implementation Notes

Onerilen yeni paketler/moduller:

- `atlas/vision/screen_capture.py`
- `atlas/vision/window_context.py`
- `atlas/vision/ocr.py`
- `atlas/vision/accessibility.py`
- `atlas/vision/scene.py`
- `atlas/agent/task_plan.py`
- `atlas/agent/app_packs.py`
- `atlas/agent/action_loop.py`
- `atlas/agent/verification.py`
- `atlas/tools/screen_observe.py`
- `atlas/tools/ui_inspect.py`
- `atlas/tools/agentic_action.py`
- `atlas/apps/spotify.py`
- `atlas/apps/chrome.py`
- `atlas/apps/whatsapp.py`
- `atlas/apps/file_explorer.py`
- `atlas/apps/vscode.py`

Config adaylari:

- `ATLAS_SCREEN_CONTEXT_ENABLED`
- `ATLAS_SCREEN_CAPTURE_PROVIDER`
- `ATLAS_SCREEN_OBSERVE_INTERVAL_MS`
- `ATLAS_SCREEN_MAX_FRAME_BYTES`
- `ATLAS_SCREEN_PRIVACY_ZONES`
- `ATLAS_UIA_ENABLED`
- `ATLAS_OCR_PROVIDER`
- `ATLAS_AGENTIC_ACTION_MAX_STEPS`
- `ATLAS_AGENTIC_ACTION_MAX_SECONDS`
- `ATLAS_AGENTIC_ACTION_REQUIRE_EXPLICIT_INTENT_FOR_SEND_DELETE_PAY`

## Test Strategy

- Unit:
  - fake screen provider,
  - fixture screenshot metadata,
  - fake OCR blocks,
  - fake UIA tree,
  - recording desktop adapter,
  - planner/executor/verifier deterministic tests.
- Integration:
  - fake Spotify/Chrome/WhatsApp scenes,
  - wrong-window prevention,
  - sensitive field masking,
  - loop cancel and timeout.
- Manual QA:
  - real Windows single monitor,
  - multi-monitor,
  - DPI scaling 100/125/150,
  - Spotify installed/not installed,
  - Chrome/Edge active tabs,
  - WhatsApp Desktop or web,
  - network slow/loading states.

## Success Metrics

- Common app task success rate: first target 80%, release target 95% for
  supported flows.
- Wrong-target action rate: zero known release blockers.
- User cancel latency: 150 ms target.
- Screen observe local metadata latency: 300 ms target.
- Agentic loop max-step violation: zero.
- Sensitive-screen policy bypass: zero.

## Non-Goals For First Slice

- Hidden background surveillance.
- Arbitrary admin PowerShell execution.
- Automatic payments, purchases, message sending or file deletion without
  explicit user intent and policy gate.
- Browser password manager reading.
- Capturing or persisting full-screen recordings by default.
- Replacing app-specific integrations where a safer semantic API exists.

## Handoff

Phase 23 should start with the live screen context foundation and stop before
broad autonomous control. Once Atlas can observe and summarize the active
screen safely, Phase 24 and Phase 25 can add element targeting and the
observe-act-observe loop that makes tool-less app operation possible.
