# F45g: le cadute del PC con HD 530 (28/12-2/1): controlli di Centro di Controllo, ControlCenter, AppleUserHIDDrivers

Solo testo: nomi, offset, messaggi. Nessun file di Apple, nessuna immagine dello schermo. I rapporti d'arresto veri non sono qui.

## 1. DisplayControls, ScreenshotControls, WindowManagerControlsExtension (24-25 cadute ciascuno, a ogni avvio)

**Riprodotto nel simulatore e capito. Non è un errore del traduttore (non è A14 né E11): è siriactionsd spento nella copia
d7a1104.**

- Messaggio dell'asserzione (riga di m27aot con `m27aot_crash_detail=1`):
  - DisplayControls: `WidgetKit/ControlAction.swift:70: Fatal error: Can't create CHSIntentReference from SetDarkModeEnabledIntent: nilError`
  - WindowManagerControlsExtension: la stessa riga con `StageManagerToggleIntent`
  - ScreenshotControls: `WidgetKit/ControlAction.swift:58: ... from CaptureScreenIntent: nilError`
- Cornici uguali al PC vero: nella cache `c+10f1c811a < c+10f1dc6c3 < c+10f1dc72d < c+10f1dc08c < c+10f1db83d` (le
  distanze sono quelle di WidgetKit +0x17511a, +0x1896c3, +0x18972d, +0x18908c, +0x18883d); ScreenshotControls
  `c+10f1c7d18 < c+10f1e2bb5 < c+10f1e2dfa` (= +0x174d18, +0x18fbb5, +0x18fdfa) e poi codice tradotto. Nomi vicini:
  `__swift_closure_destructor.23+0x5fa` / `+0x1f8` (i simboli locali della cache non dicono di più).
- Causa: il controllo chiede a WidgetKit di trasformare la sua azione (un App Intent) in un `CHSIntentReference`; senza il
  servizio di Comandi rapidi (`siriactionsd`, VoiceShortcuts) la risposta è un errore nil e WidgetKit chiama fatalError.
  Nella copia d7a1104 di Anathema siriactionsd è spento per tutti (fix273sa: `com.apple.siriactionsd.plist.off`), perché lì
  si chiudeva da solo e bloccava ControlCenter. Anathema lo ha riacceso in `2763bc1a` (22/12, «siriactionsd stays on,
  fix273sa gone (AnathemaSandbox enforces its profile, control center's controls need it)»), insieme alle modifiche di
  AnathemaSandbox che fanno funzionare la sandbox di siriactionsd. È nella 0.1.5 (`070cf06`), non in d7a1104.
- Prova nel simulatore (HD 530 skl, Metal acceso, chiavetta di prima, nessun pannello, 7 minuti dall'avvio), run
  53221627485 / 53221654887:
  - `suono-skl-controlli` (0.1.5, siriactionsd acceso, job 164813554346): i tre controlli partono e restano accesi,
    **0 cadute**; siriactionsd `running`, mai uscito.
  - `suono-skl-controlli-nosiri` (0.1.5 con `com.apple.siriactionsd.plist` spostato in `.off` nel disco, come in d7a1104;
    job 164813468754): **cadute 1/1/2**, stessa firma e stesso messaggio.
  - `suono-skl-controlli-vecchio` (copia d7a1104, job 164813468778): siriactionsd già `.off`, **cadute 2/2/1**, stessa firma.
  - Già prima, F45e su d7a1104 (job 164724028554): le stesse cadute; F45e su 0.1.5 (164694799160, 164694715957): nessuna.
- Effetto per chi sta al PC: in Centro di Controllo e nella barra i controlli Modalità scura/Monitor, Istantanea schermo e
  Stage Manager non funzionano o mancano; un rapporto d'arresto per controllo a ogni avvio. Con d7a1104 non va nemmeno
  Comandi rapidi. Niente altro si rompe.
- Correzione: nessuna patch nuova. Basta una copia 0.1.5 (chiavetta 1.13/1.14 o quella di F45f, che parte da
  `prossima-versione`): ha già siriactionsd acceso. Da non fare: rispegnere siriactionsd. Su una installazione d7a1104 non
  basta riaccenderlo (senza l'AnathemaSandbox della 0.1.5 esce subito e ControlCenter resta ad aspettarlo: niente orologio),
  quindi per il PC con HD 530 serve reinstallare con la chiavetta nuova.

## 2. ControlCenter, SIGSEGV a 0x11 (3 volte il 30/12)

- Pila: menu della barra che si apre (`+[NSMenu(MenuBarAgent) _waitForRevealToSettleThenComplete:...]` ← codice tradotto di
  ControlCenter) → `-[NSWindow setContentView:]` → aggiornamento di SwiftUI → `AGGraphSetOutputValue` →
  `LayoutDescriptor::compare` → `AGDispatchEquatable` → SwiftUICore +0xd5ecdd → +0xa995f1, che legge `[1+0x10]`.
- È noto ad Anathema: E11 («extra inhabitants» di Swift: il nil di un Optional annidato è `k` su arm64 e `k<<1` su x86_64;
  «Control Center reads address 0x11 in `Text`'s `==` when its panel opens»), lo stesso di C1 e della parte aperta di D6
  («its own popover crashes it (Swift value layout)»). Stessa famiglia di A14, ma la #536 non lo copre: qui il valore scritto
  dal codice tradotto lo confronta AttributeGraph x86_64.
- Correzione di Anathema: fasi 1-3 di E11 (rt/aot_swhook.c, aot_swlayout.c, swiftxi.rs, circa 2.700 righe), solo
  nell'albero 0.2.0 (`9c09b477`), tolto dal main il 28/12 (`348714fc`, tornerà dopo la 0.1.4); nessuna richiesta aperta più
  piccola. C1 resta aperto anche lì. Non è una patch semplice per la chiavetta.
- Effetto: aprendo il pannello o un menu di Centro di Controllo a volte ControlCenter si chiude e riparte (icone e orologio
  spariscono per qualche secondo). Non riprovato nel simulatore (servono clic nella barra).

## 3. com.apple.AppleUserHIDDrivers (49 cadute nella notte del 29/12)

- È un dext tradotto da m27aot (immagine principale x86_64), ma cade prima del suo codice: nelle inizializzazioni di
  libSystem di DriverKit x86_64, `__os_security_config_init` chiama dyld e finisce su `lsl::ProtectedStack::getRange`, che
  scrive nel codice di libsystem_platform (KERN_PROTECTION_FAILURE).
- Noto ad Anathema: `83c5d14c` («driverkit cache: libdyld's calls into dyld go one slot further, dexts crashed before
  main»), anch'esso solo nell'albero 0.2.0. F45f l'ha già come patch 09 per 070cf06 (`prova/f45f-driverkit` `a0c234b5`).
  Nel 0.2.0 ci sono anche le altre due correzioni dei dext (funzioni mancanti nelle librerie di DriverKit, `Dispatch(IORPC)`):
  dopo la patch 09 il dext potrebbe fermarsi lì.
- Dipende da un dispositivo: un dext parte solo quando un dispositivo corrisponde a una sua voce. Voci lette nel simulatore:
  tastiere e mouse USB e HID generici, joystick e gamepad, telefonia (cuffie con tasti di chiamata), consumer, digitalizzatori
  (tavolette), sensori, dispositivi Apple (Touch Bar, Studio Display). Nel simulatore (tastiera e tavoletta USB di QEMU) il
  dext non parte e non cade mai. Sul PC vero le cadute vengono a gruppi di 6-7 in due avvii della stessa notte (anche 110 s
  dopo l'avvio) e poi mai più: quasi certamente un dispositivo collegato quella notte. Quale, dal rapporto non si sa.
- Effetto: quel dispositivo non funziona (o funziona solo con il driver classico); il resto no.

## Strumenti (ramo prova/f45g)

Parti `suono[-skl]-controlli[-nosiri][-vecchio]` in `prova-base-nuova.yml`: nessun pannello e niente Meteo,
`m27aot_crash_detail=1`, `controlli.sh` in macOS (stato di siriactionsd, processi e rapporti ogni 30 s fino a 6 minuti,
righe del registro, voci di AppleUserHIDDrivers), `rapporto/controlli.txt`. Con `-nosiri` il servizio di siriactionsd va in
`.off` nel disco prima dell'avvio.
