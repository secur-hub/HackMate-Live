# Ricerca: grafica Intel Coffee Lake / Kaby Lake su macOS 27 (Anathema)

macOS 27 non ha driver grafici Intel. Questa è una **prova a tavolino**: i driver di Tahoe 26.7.3 per Kaby Lake e
Coffee Lake (per esempio la Iris Plus 655 dei NUC8i7BEH e NUC8i3BEK) si aggancerebbero a macOS 27.3? Nessun file di
Apple finisce nel repository o negli artefatti: i programmi leggono i file scaricati sul momento e scrivono solo
testo (nomi di file, simboli, classi, metodi, grandezze).

- `kernel_simboli.py TAHOE_KDK M27_KDK OUT.json`: i simboli che AppleIntelCFLGraphicsFramebuffer e
  AppleIntelKBLGraphics chiedono ci sono nel kernel e nei driver di macOS 27?
- `kernel-taglie.py TAHOE_KDK M27_KDK`: le classi madri hanno la stessa grandezza in Tahoe e in macOS 27?
- `kernel-vtable.py TAHOE_KDK M27_KDK`: versioni dei driver di base e grandezza delle tabelle dei metodi.
- `analizza-metal.py`: la parte Metal (nei programmi) contro le librerie x86_64 di macOS 27 (cache Rosetta).
- `metal-fase1.py` e il flusso `prova-metal-intel`: Metal, fase 1. Estrae il driver Metal Intel dalla cache x86_64h di
  Tahoe (ipsw dyld extract) con i suoi pacchetti (libigdmd, libigc), controlla il file estratto e le librerie che chiede
  contro la cache x86_64 di macOS 27, i 12 metodi tolti in macOS 27, e se il Metal di macOS 27 carica ancora un
  driver esterno (MetalPluginName). Rapporto solo testo; i pezzi solo cifrati con CHIAVE_PERSONALE.
- `metal-taglio.py` (fase 2a, nello stesso flusso): ricostruisce dalla cache di Tahoe i pezzi Metal Intel come
  librerie caricabili con `cache-dylib` di [hao](https://github.com/lythka/hao) (licenza MIT; preso a un commit fisso,
  con le impronte controllate, mai copiato qui) e controlla che ogni simbolo che usano esista in macOS 27. I file
  ricostruiti sono di Apple: solo cifrati.
- `chiavetta-intel.sh` e `HMLGraficaIntel/`: il caricatore di Anathema con i driver Intel. Li usano `prova-igpu-macos`
  e la **live** (copiati nella ISO da `scripts/03-configure-autostart.sh`): una modifica qui vale per tutte e due.
- `HMLGraficaIntel/` con l'argomento di avvio `hml-cdclk=1` (o `675`; `540` per 540 MHz; spento se manca): alza il CDCLK
  prima che parta il driver dello schermo di Apple, che non lo cambia (con 450 MHz un monitor 4K resta a 30 Hz). Sequenza
  di i915 (`skl_set_cdclk`): pcode «pronto», `CDCLK_CTL` con l'override del divisore, pcode con la tensione; la VCO di
  DPLL0 non cambia. Provato nel simulatore (NUC8 a 4K e 60 Hz), **mai su un PC vero**. Per leggere sul PC quanto lascia
  il BIOS c'è `hml-cdclk-info` nella live.
- `HMLGraficaIntel/` con `hml-ytile=1` (spento se manca): mette `AAPL,GfxYTile` = 1, che la guida di WhateverGreen consiglia
  per le schede Skylake con i driver Kaby Lake. Per lo sfarfallio con due monitor: **non ancora provato su un PC vero**.
- `opengl-intel.sh` (con `anathema-media-x86.patch`): l'OpenGL accelerato Intel della live, parte facoltativa del
  passo «Driver Intel» (`prepara`: driver GL di Tahoe ricostruito dalla cache come in `gl-pezzi.sh`; `installa DISCO`:
  copiato nel volume di macOS 27 dopo «scrivi»). Anche questo va nella ISO; la prova della strada intera è
  `prova-opengl-live.yml`.
- `metal-analisi.py` (fase 2b, nello stesso flusso; da solo e senza scaricare da Apple in
  `prova-metal-analisi.yml`): analisi a tavolino di un metodo del driver ricostruito. Dice
  quali funzioni chiama e in quali condizioni restituisce solo 0 («bivi decisivi»). Solo nomi e numeri, mai
  istruzioni; le frasi trovate nel driver non si riportano. `prova-metal-analisi/` la prova su un driver finto scritto
  da noi (`prova.py`: Linux con capstone, clang e lld, oppure zig).
- `kernel-campo.py` (flusso `prova-kernel-campo.yml`): nella parte kernel del driver Intel, chi scrive un campo di una
  struttura restituita ai programmi (per hwCaps: +0x14) e da dove prende il valore. Solo nomi e numeri. Riusa
  `metal-analisi.py`; `prova-kernel-campo/` la prova su un driver finto scritto da noi.
- `anathema-media-x86.patch`: aggiunge ad `anathema-media m27-extract` la parte `cryptex-x86` (la cryptex x86_64
  di un installer, dove sta la cache delle librerie di Tahoe).

Il flusso `.github/workflows/prova-driver-intel.yml` fa tutto su GitHub. Scarica da Apple solo con
`licenze_apple=AGREE`.
- `memoria-kbl.py`: nel driver dello schermo KBL la piattaforma `0x59160000` chiede 20 MB di memoria riservata invece di 35,
  per i portatili il cui BIOS ne riserva 32 (molti Dell). Cambia 2 byte nel driver di Tahoe 25G342 e poi ricontrolla.
  Lo chiama `chiavetta-intel.sh` con `HML_MEMORIA=19,9`; la live lo decide da sola. macOS 27 nel simulatore con 32 MB:
  senza, panic dopo un secondo (`51271992081`); con, acceso per 25 minuti (`51272078313`). `prova-memoria-kbl/` lo prova
  su driver finti scritti da noi (flusso `prova-memoria-kbl.yml`).
- `due-monitor.py`: nel driver dello schermo KBL la funzione `hwRegsNeedUpdate` risponde sempre «sì», così con due monitor
  insieme ognuno si riaccende da capo (come fa WhateverGreen per gli schermi esterni). Lo chiama `chiavetta-intel.sh` con
  `HML_DUE_MONITOR=1`, solo per i PC fissi con `HML_MODELLO=skl`. Spento di base: **non ancora provato su un PC vero**.
  `due-monitor-analisi.py` guarda il driver vero (solo nomi e numeri), `tests/test_due_monitor.py` uno finto.
- `HMLMetalAdattatore/`: piccola libreria x86_64 (C, compilata su Linux con clang e lld, firmata ad hoc) che rimette
  nelle classi `_MTLRenderPipelineState` e `_MTLComputePipelineState` di macOS 27 i 12 metodi
  `set*GlobalConstants{Base,Size}:` che il driver Metal Intel di Tahoe usa. `build.sh` la costruisce; `stub/` sono le
  descrizioni testuali delle sole funzioni di libSystem e libobjc che usa (nessun file Apple).
