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
- `metal-analisi.py` (fase 2b, nello stesso flusso; da solo e senza scaricare da Apple in
  `prova-metal-analisi.yml`): analisi a tavolino di un metodo del driver ricostruito. Dice
  quali funzioni chiama e in quali condizioni restituisce solo 0 («bivi decisivi»). Solo nomi e numeri, mai
  istruzioni; le frasi trovate nel driver non si riportano. `prova-metal-analisi/` la prova su un driver finto scritto
  da noi (`prova.py`: Linux con capstone, clang e lld, oppure zig).
- `kernel-campo.py` (flusso `prova-kernel-campo.yml`): nella parte kernel del driver Intel, chi scrive un campo di una
  struttura restituita ai programmi (per hwCaps: +0x14) e da dove prende il valore. Solo nomi e numeri. Riusa
  `metal-analisi.py`; `prova-kernel-campo/` la prova su un driver finto scritto da noi.
- `metal-compilatore.py` (flusso `prova-metal-compilatore.yml`, senza scaricare da Apple): librerie, firma e simboli
  esterni del compilatore degli shader Intel di Tahoe, quello che `MTLCompilerService` carica. Solo nomi e numeri.
- `metal-funzioni-cercate.py` (stesso flusso): quali funzioni `AIRNT*` del plugin cerca macOS 27 e se le controlla prima di
  chiamarle. Parte dai compilatori già estratti (`pezzi27_da`), senza riaprire la copia personale.
- `metal-tipi.py`: tipo di processore e firma dei pezzi Intel. `metal-plugin-generico.sh`: plugin del compilatore da
  `x86_64h` a `x86_64`, rifirmato (opzione `correzione` dello stesso flusso per verificarlo).
- `HMLGraficaIntel/`: il nostro driver per la grafica Intel (identità per Skylake, LSPCON in PCON per i NUC8). Con
  l'argomento di avvio `hml-cdclk=1` (o `675`; `540` per 540 MHz; spento se manca) alza il CDCLK prima che parta il driver
  dello schermo di Apple, che non lo cambia: con il CDCLK a 450 MHz lasciato dal firmware un monitor 4K resta a 30 Hz.
  Sequenza di i915 (`skl_set_cdclk`): pcode «pronto», `CDCLK_CTL` con l'override del divisore, pcode con la tensione;
  la VCO di DPLL0 non cambia (675 MHz con 8100, 617 con 8640). Lo cambia con lo schermo del firmware acceso: Intel chiede
  le pipe spente, i915 le spegne. **Sul PC vero non è ancora stato provato.** `pc-vero-cdclk.sh`: per la live Linux,
  legge il CDCLK lasciato dal BIOS e la memoria riservata (solo numeri, sola lettura).
- `memoria-kbl.py`: nel driver dello schermo KBL la piattaforma `0x59160000` chiede 20 MB (19 + 1; 29 se si può scrivere anche fbmem, che nel driver di Tahoe resta 0) invece di 35, per i
  portatili che ne riservano 32 alla grafica. Trova la voce seguendo il codice che riempie la tabella, si ferma se non è
  quella attesa e alla fine ricontrolla. Lo chiama `chiavetta-intel.sh` con `HML_MEMORIA=19,9`; in `prova-igpu-macos` è
  `memoria=32-corretta` (`memoria=32` è il confronto senza correzione). `prova-memoria-kbl/` la prova su driver finti scritti
  da noi, anche nel flusso `prova-simulatore-linux`. **Sul driver vero non è ancora stato provato.**
- `anathema-media-x86.patch`: aggiunge ad `anathema-media m27-extract` la parte `cryptex-x86` (la cryptex x86_64
  di un installer, dove sta la cache delle librerie di Tahoe).

Il flusso `.github/workflows/prova-driver-intel.yml` fa tutto su GitHub. Scarica da Apple solo con
`licenze_apple=AGREE`.
- `HMLMetalAdattatore/`: piccola libreria x86_64 (C, compilata su Linux con clang e lld, firmata ad hoc) che rimette
  nelle classi `_MTLRenderPipelineState` e `_MTLComputePipelineState` di macOS 27 i 12 metodi
  `set*GlobalConstants{Base,Size}:` che il driver Metal Intel di Tahoe usa. `build.sh` la costruisce; `stub/` sono le
  descrizioni testuali delle sole funzioni di libSystem e libobjc che usa (nessun file Apple).
