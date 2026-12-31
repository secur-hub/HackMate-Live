# A53: NUC8 BE, WindowServer che cade aprendo Suono — le opzioni di WhateverGreen delle configurazioni dei NUC8

Solo testo. I driver di Apple si leggono solo dentro le prove (KDK di Tahoe 25G342 scaricato nella macchina della prova,
collezione dei driver della chiavetta cifrata); qui ci sono soltanto nomi, numeri e poche istruzioni.

## Il punto di partenza

Sul NUC8 BE di un amico (UHD 620 8086:3EA9 presentata come 3E9B, monitor in HDMI dietro il convertitore LSPCON) con la
chiavetta 1.13 WindowServer cade aprendo Impostazioni → Suono (e con Telegram): salto a 0 in QuartzCore
`CA::OGL::prepare_one_filter+2040`, chiamata al posto 126 della vtable di un display di Core Animation già liberato (F41b).
Nel simulatore non si riproduce (F41, F41e). Le tre configurazioni pubbliche dei NUC8 BE con OpenCore (cloni di sola lettura)
fanno tutte qualcosa che noi non facciamo:

| Configurazione | Piattaforma | Uscite | AGDC/AGDP | force-online | LSPCON | Altro |
| --- | --- | --- | --- | --- | --- | --- |
| Lorys89 (Macmini8,1) | 0x3EA50009 | con1 busid 5 HDMI (0x800) pipe 0x12, con2 busid 4 DP pipe 0x12 | `disable-agdc`=1 | `force-online`=1 | — | `enable-hdmi20`, `igfxfw`=2, `AAPL,GfxYTile` |
| mackonsti (Macmini8,1) | 0x3EA50004 | con1 busid 5 HDMI | `igfxagdc=0` | — | — | `AAPL,GfxYTile` |
| zearp (iMac19,1) | 0x3EA50004 | con0 busid 5 HDMI, porte 2 | `agdpmod=pikera` | `force-online`=1 | `enable-lspcon-support`, `framebuffer-con0-has-lspcon`, `preferred-lspcon-mode`=1 | `enable-hdmi20`, `igfxfw`=2, `enable-hdmi-dividers-fix`, `enable-max-pixel-clock-override` |

Noi (1.13/1.14, `hwprobe/igpu.py` `tahoe_driver`, voce del corredo `cfl_base_no_intera_reteanawifi_audio-ioaudiohda`):
piattaforma predefinita del driver 0x3EA50000, nessuna uscita dichiarata HDMI, LSPCON messo in PCON da HMLGraficaIntel una
volta all'avvio, niente Lilu/WhateverGreen.

## Che cosa fa davvero ogni opzione (codice di WhateverGreen, acidanthera/WhateverGreen)

- **`disable-agdc` / `igfxagdc=0`** (`kern_igfx.cpp`, `AGDCDisabler`): intercetta
  `IntelFBClientControl::doAttribute` e alla richiesta 0x923 (`kAGDCRegisterCallback`, `kern_agdc.hpp`) risponde
  `kIOReturnUnsupported`. È la richiesta con cui AppleGraphicsDevicePolicy (AGDP, il plugin di AppleGraphicsControl con le regole
  per `board-id`) si registra presso il driver dello schermo. Senza registrazione il driver dice «[AGDC] AGDC not registered.
  Unmanaged display» e decide da solo (link training, modi, hotplug) senza chiedere alla politica.
- **`agdpmod=pikera`** (`kern_weg.cpp`): cambia `board-id` in `board-ix` dentro AppleGraphicsDevicePolicy, così AGDP non trova
  la configurazione del Mac e non applica regole. Agisce solo su AGDP.
- **`force-online` / `igfxonln=1`** (`ForceOnlineDisplay`): intercetta `AppleIntelFramebuffer::getDisplayStatus` e, quando il
  driver risponderebbe 0 (spento) o 2 (convertitore senza monitor, «empty dongle»), risponde 1 (acceso). La funzione di Apple
  gira comunque. Con `force-online-framebuffers` si limita ad alcuni framebuffer; le configurazioni dei NUC lo mettono su tutti.
  Il commento del manuale (`IntelFramebuffer.bt`) collega a `getDisplayStatus` anche il bit 0x40 dei flag della piattaforma
  (`FBForcePowerAlwaysConnected`).
- **LSPCON** (`kern_igfx_lspcon.cpp`): intercetta `AppleIntelFramebufferController::GetDPCDInfo` e, a ogni chiamata (avvio,
  ogni nuovo collegamento), controlla il modo del convertitore e lo rimette in PCON se serve, poi sveglia il canale AUX nativo.
  Le configurazioni con LSPCON dichiarano l'uscita HDMI (0x800).
- **Piattaforma 0x3EA50004 / 0x3EA50009** (manuale `FAQ.IntelHD.en.md`): stesse tre uscite di 0x3EA50000 (0 LVDS, 1 busid 5
  DP, 2 busid 4 DP), stessa memoria (57 MB). Cambiano i flag: 0x3EA50000 = 0x00030B0B, 0x3EA50004 = 0x00E30B0A, 0x3EA50009 =
  0x00830B0A (le due da NUC non hanno `FBAvoidFastLinkTraining` 0x1 e hanno `FBSupport5KSourceSize` 0x800000; la 0004 anche
  `FBEnableDynamicCDCLK` 0x200000 e 0x400000), i flag delle uscite DP (0x187 contro 0x3C7/0x1C7: in più 0x40
  `CNDisableBlitTranslationTable` e, nella 0004, 0x200) e il TCON (Camellia, che serve solo a un pannello interno).
- `enable-hdmi20`, `enable-hdmi-dividers-fix`, `enable-max-pixel-clock-override`: servono all'HDMI nativa del driver; `igfxfw=2`
  carica il firmware GuC di Apple (noi usiamo `GraphicsSchedulerSelect=5`, senza firmware: nel simulatore il GuC senza ME va in
  panic); `AAPL,GfxYTile`: piastrelle Y per l'acceleratore.

## Che cosa c'è sotto Anathema (niente Lilu)

- Le device-properties del caricatore non arrivano al dispositivo PCI (manca AppleACPIPlatform): `disable-agdc`,
  `force-online` ecc. sono proprietà che legge **WhateverGreen**, non il driver di Apple, quindi non avrebbero effetto comunque.
  Il driver di Apple legge da solo solo `AAPL,ig-platform-id` (e HMLGraficaIntel la può mettere: `hml-ig-platform-id` nella sua
  personalità, già nel codice) e il proprio `FeatureControl` nell'Info.plist.
- **AGDC/AGDP: c'è già l'equivalente.** AppleGraphicsDevicePolicy e AppleGraphicsControl non sono nella collezione dei driver di
  Anathema (c'è solo AppleGraphicsDeviceControl, il nodo che IOPresentment interroga); il driver lo dice: «[AGDC] AGDC not
  registered. Unmanaged display» (simulatore, già con la beta1: `tools/ricerca-igpu/RISULTATI.md`; per la 0.1.5 vedi sotto).
  Quindi `disable-agdc`, `igfxagdc=0` e `agdpmod=pikera` sotto Anathema non cambierebbero niente: è già come con loro.
- **force-online: si può fare** cambiando pochi byte del driver nella collezione, come già facciamo per `getPlatformID`
  (chiavetta-intel.sh) e per l'attesa della grafica (attesa_grafica.py). Variante `online` di `fb-nuc.py`.
- **Piattaforma da NUC: si può fare** con gli stessi byte di `getPlatformID` (`HML_IGPU` di chiavetta-intel.sh, oppure nella
  collezione già fatta: varianti `p3ea50004`, `p3ea50009`), oppure con `hml-ig-platform-id` nella personalità di HMLGraficaIntel.
- **Uscita dichiarata HDMI (0x800): no.** Il driver CFL di Tahoe si ferma con «[Getonline_info] Should not reach here. System
  supports TypeC only» (prove 50655807255 e seguenti): niente HDMI nativa. Resta la strada dei Mac, DP con LSPCON in PCON.
- **LSPCON rimesso in PCON a ogni collegamento (come WhateverGreen): non senza intercettare il driver.** HMLGraficaIntel lo
  mette una volta all'avvio; farlo di nuovo da fuori, mentre il driver usa lo stesso canale AUX, rischia di rovinare le sue
  transazioni. Sul NUC il convertitore resta in PCON finché è alimentato (lo schermo non lampeggia mai): non è la prima pista.

## Il driver CFL di Tahoe 25G342 dentro la collezione (parte `nucfb`, run 52996118726 e 53001425327)

`fb-nuc.py analizza` mette accanto il driver del KDK (con i simboli; scaricato e cancellato nella macchina della prova) e la
collezione della chiavetta 1.13 (voce `cfl_base_no_intera_reteanawifi_audio-ioaudiohda`). Il driver è quello del KDK con i
contatori di copertura (`inc qword [rip+…]` dappertutto, segmento `__LLVM_COV`); il codice sta in `__TEXT` (niente
`__TEXT_EXEC`); i byte della collezione sono quelli del KDK tranne gli indirizzi collegati.

- `AppleIntelFramebuffer::getDisplayStatus(AppleIntelDisplayPath*)`: 590 byte, **un solo ritorno**; il risultato sta in r15d
  (1 acceso, 0 spento con `IsHPDLow` o un errore, 2 con `GetDPSinkCount` = convertitore senza monitor) e finisce con
  `mov eax, r15d; add rsp, 0x18; pop …; ret`. Prima del ritorno il driver scrive nel suo registro il valore vero. La chiamano 7
  posti: `doSetPowerState`, `enableController`, `getDisplayStatus(AppleIntelFramebuffer*)`, `GetPortStatus` (AGDC) e altri.
  Nessun puntatore a lei nei dati (non è virtuale). Firma di 24 byte unica in tutta la collezione:
  `55 48 89 e5 41 57 41 56 53 48 83 ec 18 48 ff 05 .. .. .. .. 49 89 f6 48 89 fb`.
- `RegisterAGDCCallback(AGDCRegisterLinkControl_t*)`: 36 byte, salva il callback in controller+0x39c0/+0x39c8 e risponde 0;
  la chiama solo `IntelFBClientControl::doAttribute` (la richiesta 0x923 non è un confronto diretto: passa per gli
  intervalli e `vendor_doDeviceAttribute`).
- Testi del driver: «[AGDC] AGDC not registered. Unmanaged display», «Link training failed - notifying AGDC to take display
  offline», «Too many link integrity failures - notifying AGDC to take display offline», e due proprietà che il driver legge da
  solo: `AAPL0%d,no-hotplug-interrupt` e `AAPL0%d,no-hotplug-support` (per framebuffer).
- `getPlatformID`: i byte di chiavetta-intel.sh ci sono una volta.

## Le varianti (tools/ricerca-igpu/a53/fb-nuc.py), spente di base

Nessuna cambia la chiavetta, la live o il corredo: sono byte da cambiare nella collezione già scritta sul disco
(`\anathema\xkc.bin` della partizione EFI di macOS), come la correzione dell'attesa. «metti» parte sempre dai byte di Apple;
«togli» (= `metti nessuna`) li rimette tutti, uguali a prima (controllato nella prova e nei test).

- **`online`** (= force-online): in `getDisplayStatus` l'ultima istruzione prima del ritorno, `mov eax, r15d` (44 89 f8), diventa
  `push 1; pop rax` (6a 01 58). Tre byte, a +0x1ab dall'inizio della funzione. Il driver fa tutto come prima (compresa la riga
  del suo registro con il valore vero) e risponde «acceso». Come WhateverGreen senza `force-online-framebuffers`: vale per tutte e
  tre le uscite (la 0 è l'LVDS, che il driver tiene già sempre accesa; la 2 è quella USB-C).
- **`p3ea50004`**, **`p3ea50009`**: la piattaforma predefinita di `getPlatformID` (gli stessi byte di `HML_IGPU` in
  chiavetta-intel.sh), cioè le piattaforme di mackonsti/zearp e di Lorys89. Uscite uguali, cambiano i flag (vedi sopra).
- Si possono unire: `online,p3ea50009` è l'equivalente sotto Anathema della configurazione di Lorys89 (AGDC già spento da sé).
- Nel workflow: le parti `suono…-xVARIANTI` di `prova-base-nuova.yml` (per esempio `suono-tex-predefinito-1600-modo-xonline.p3ea50009`)
  mettono le varianti nel disco scritto, dopo la correzione dell'attesa, e controllano con `fb-nuc.py immagine stato`.
- `tests/test_a53_fb_nuc.py`: collezione finta, andata e ritorno, rifiuti (firma doppia, fine diversa, variante sconosciuta),
  scrittura sul posto. Fuori dal repository ho anche eseguito il codice cambiato con un emulatore x86: con `online` la funzione
  finta risponde 1 per 0, 1 e 2, con la pila a posto.

## Prove nel simulatore (prova-desktop-a34 → prova-base-nuova, ramo `prova/a53`)

Come F41/F41d: chiavetta 1.13 (`52591911176`, copia 0.1.5 `52402174656`), voce del corredo del NUC8 BE, simulatore cfl-gt2
(8086:3EA9 presentata come 3E9B) con la VBT vera del NUC8, monitor HDMI dietro l'LSPCON a 1600x900, HDA con ALC233 e codec
HDMI, Metal, attesa corretta, 4 processori. `-tex-predefinito` = l'adattatore Metal della 1.14 (regole accese di base, quello
di `prova/f41d-chiavetta` `c1d756e`) e il programma delle texture; `-modo` = 20 cambi di risoluzione (1600x900 ↔ 1344x756),
ognuno seguito dal pannello Suono; poi audio (afplay, say), pannelli Monitor, Sfondo, Salvaschermo e Suono, Meteo.
`-hotplug` = il monitor si stacca per 5 s ogni 45 s (76 volte), con Suono ripetuto. Telegram non c'è nel simulatore.

| Parte | Job | Varianti nel disco | WindowServer | Schermo, Metal, audio, Meteo |
| --- | --- | --- | --- | --- |
| `nucfb` (analisi) | 164090645363, 164108444668 | — | — | firme e prova delle varianti in memoria sulla collezione vera |
| `suono-tex-predefinito-1600-modo-xp3ea50009` | 164090777227 | p3ea50009 | mai caduto (0 rapporti dopo 20 cambi di modo e Suono) | immagine HDMI, 5924 immagini composte, Metal 3, Meteo acceso, audio analogico registrato |
| `suono-tex-predefinito-1600-modo-xonline` | 164108444550 | online | mai caduto | 7531 immagini, Metal 3, Meteo acceso, «Online: Yes», un solo monitor |
| `suono-tex-predefinito-1600-modo-xonline.p3ea50009` | 164108444648 | online,p3ea50009 | mai caduto | 7911 immagini, Metal 3, Meteo acceso |
| `suono-tex-predefinito-1600-modo-xp3ea50004` | 164144214105 | p3ea50004 | mai caduto | 7613 immagini, Metal 3, Meteo acceso |
| `suono-tex-predefinito-1600-modo-xkit` | 164144343826 | online, messa con `prova-nuc.sh` | mai caduto | il kit dalla live sulla partizione EFI vera del disco: stato «nessuna» → `online,p3ea50009` (copia `xkc.bin.apple` sulla chiavetta) → `togli` → «nessuna» → `online`; poi macOS parte, 6381 immagini, Meteo acceso |
| `suono-1600-hotplug-xonline` | 164108444703 | online | mai caduto con 76 distacchi del monitor | lo schermo torna a ogni riattacco (2199 immagini, come F41 senza varianti: 2172); una volta «Link training failed - notifying AGDC to take display offline» (monitor staccato ma tenuto «acceso») |

In tutte: «[AGDC] AGDC not registered. Unmanaged display» nel registro del kernel (copia 0.1.5), un solo monitor per
macOS (nessuno schermo fantasma con `online`), gli stessi rapporti d'arresto non grafici della prova finale di F41d senza
varianti (`163800959187`: iconservicesagent, WeatherIntents; qui anche dock.extra, e i casi del programma delle texture
che cadono apposta), nessun rapporto di WindowServer, nessun panic. Il crash del NUC non si riproduce, con e senza
varianti: nel simulatore non c'è il caso che lo provoca.

## Che cosa consiglio di far provare sul NUC vero (più avanti, dal proprietario)

1. **Prima `online`** (force-online). È la sola opzione delle configurazioni dei NUC8 che sotto Anathema manca davvero e che
   tocca proprio il punto dell'ipotesi di F41b: se il driver vede per un attimo l'uscita «spenta» (HPD basso) o «convertitore
   senza monitor» (l'LSPCON che dice 0 monitor a valle mentre il monitor rinegozia), macOS toglie e rimette lo schermo; per
   l'utente non si vede niente se il modo non cambia, ma Core Animation ricrea il suo display e il filtro colore può usare
   quello vecchio. Con `online` il driver risponde sempre «acceso» e lo schermo non viene tolto. Nel simulatore non rompe
   niente (vedi la tabella), nemmeno con il monitor staccato davvero 76 volte.
2. Se WindowServer cade ancora: **`online,p3ea50009`**, cioè la configurazione di Lorys89 tradotta per Anathema (AGDC è già
   spento da sé). Provata anche questa nel simulatore. In alternativa solo `p3ea50009` o `p3ea50004`, per capire.
3. Come capire se è andata: aprire Impostazioni → Suono 5 volte di fila (prima cadeva 4 volte su 5) e aprire Telegram; poi
   cercare in /Library/Logs/DiagnosticReports nuovi `WindowServer-*.ips`. Il registro del driver (se il registro unificato
   funziona) scrive ancora il valore vero di getDisplayStatus: righe di `getDisplayStatus` con 0 o 2 sul NUC confermerebbero
   la pista.

**Come si applica** (dalla live, F9 → shell, che è già root; il NUC con la chiavetta completa inserita):

    curl -fsSLO https://raw.githubusercontent.com/secur-hub/HackMate-Live/prova/a53/tools/ricerca-igpu/a53/prova-nuc.sh
    curl -fsSLO https://raw.githubusercontent.com/secur-hub/HackMate-Live/prova/a53/tools/ricerca-igpu/a53/fb-nuc.py
    sh prova-nuc.sh stato                  # deve dire «Adesso: nessuna»
    sh prova-nuc.sh online                 # poi riavviare macOS
    sh prova-nuc.sh online,p3ea50009       # seconda prova, se serve

(oppure i due file copiati su una chiavetta qualsiasi). Lo script trova da solo la partizione EFI del macOS installato da
HackMate (`\anathema\xkc.bin` e `hackmate-installato.json`; se ce n'è più di una chiede quale), la prima volta salva la
collezione com'era su HML-MACOS27/`hackmate-nuc/xkc.bin.apple`, cambia solo i byte della variante e rilegge il file. Se i byte
non sono quelli attesi non scrive niente. La parte `-xkit` della prova fa esattamente questi comandi sulla partizione EFI
del disco del simulatore (job 164144343826, run 53012121747), e dopo macOS parte e passa tutte le prove.

**Come si torna indietro:** `sh prova-nuc.sh togli` (rimette i byte di Apple, uguali a prima); in ogni caso c'è la copia
`xkc.bin.apple` sulla chiavetta. Reinstallare macOS con la guida riscrive la collezione (la variante sparisce). F9 «attesa»
e F9 «processori» non la toccano (cambiano altri byte o altri file).

**Rischi:**
- `online` vale per tutte le uscite: se si stacca davvero il monitor, macOS lo crede ancora acceso (schermo nero ma
  finestre «lì»); riattaccandolo l'immagine torna (simulatore, 76 volte). Con un secondo monitor sulla USB-C non provato.
- Lo spegnimento dello schermo per inattività con HDMI/LSPCON nel simulatore dava già un panic senza varianti (F41e,
  probabilmente un limite del simulatore): con `online` non provato in questa sede.
- `p3ea5000x` permette il link training veloce (manca `FBAvoidFastLinkTraining`) e abilita il 5K: sul monitor vero può
  cambiare il modo scelto o dare un primo collegamento più lento; si toglie con `togli`.
- La scheda del disco (`hackmate-installato.json`) ha ancora l'impronta della collezione di prima: la vedrà come cambiata
  (oggi è solo informativa). Non tocca il caricatore né il volume di macOS.
- Valido solo per il driver CFL di Tahoe 25G342 (le chiavette 1.13 e 1.14): con un altro driver le firme non si trovano e non
  si scrive niente.

## Cosa resta e proposte

- **Riprodurre nel simulatore il caso più probabile** (per D, `tools/simulatore-igpu`): non il distacco lungo già provato, ma
  un «impulso corto» (IRQ_HPD) con il DPCD 0x200 (SINK_COUNT) a 0 per 1-2 s e l'HPD alto, come fa un LSPCON in PCON quando il
  monitor HDMI abbassa e rialza il suo HPD (rinegoziazione, standby, cambio d'ingresso). È il ramo di getDisplayStatus che
  risponde 2 («convertitore senza monitor») e che `online` copre; nessuna prova finora lo esercita.
- **Proprietà che il driver di Apple legge da solo** (testi del driver): `AAPL0%d,no-hotplug-interrupt` e
  `AAPL0%d,no-hotplug-support` per framebuffer. HMLGraficaIntel potrebbe metterle sul dispositivo PCI come già fa con
  `AAPL,ig-platform-id` (`hml-ig-platform-id`), ma cambiarlo vuol dire rifare il corredo della chiavetta: da valutare solo se
  `online` non basta (effetto non provato).
- Se `online` risolve sul NUC vero: metterlo nella live come scelta automatica per i NUC8 BE (per esempio un
  `HML_FB_ONLINE=1` in chiavetta-intel.sh con gli stessi tre byte, e la voce del corredo), oppure come le correzioni già
  scritte sul disco (attesa_grafica.py).
- Non fatto: Telegram nel simulatore; prova sul ferro (non si contatta nessuno).
