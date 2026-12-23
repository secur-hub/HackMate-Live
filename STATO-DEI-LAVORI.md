# Stato dei lavori (passaggio di consegne)

Aggiornato al 22 dicembre 2026. Questo file serve a chi riprende il lavoro su HackMate-Live in un'altra sessione:
dentro c'è tutto quello che è stato fatto, come, dove sta e cosa resta. Va letto per intero prima di toccare il
repository. Chi lavora qui lo aggiorna quando chiude un pezzo di lavoro.

---

## 1. Regole di lavoro (da rispettare sempre)

- **Lingua:** il proprietario scrive in italiano e legge spesso con la traduzione automatica. Si risponde in
  italiano, in modo discorsivo e semplice, senza gergo inutile. Quando deve girare una risposta a qualcuno che parla
  inglese, gli si prepara il testo in inglese pronto da incollare.
- **Commit:** sempre con l'identità del proprietario e nient'altro:
  `git -c user.name=secur-hub -c user.email=secur-hub@users.noreply.github.com commit ...`.
  Niente righe aggiuntive di attribuzione, niente firme di strumenti o assistenti nei messaggi di commit o nei file.
- **Dati personali:** l'indirizzo email del proprietario è privato e non va scritto da nessuna parte.
- **Segreti** (`CHIAVE_PERSONALE`, `CHIAVE_ETCHER`, `RCLONE_DRIVE_TOKEN`, `ORACLE_PAR`): stanno nei segreti di GitHub.
  Non si chiedono mai in chat. Se il proprietario ne incolla uno, non si usa e non si ripete, e gli si consiglia di
  revocarlo. È già successo con un token di rclone.
- **File Apple:** non si pubblicano mai file di Apple né schermate di macOS. I registri si pubblicano solo come
  testo. Le copie di macOS sono per uso personale del proprietario e stanno solo cifrate con `CHIAVE_PERSONALE`
  (artifact dal nome `PERSONALE-cifrato-*`). Il blob VBT di Intel non va nel repository.
- **Rilasci:** non si spingono tag. Quando una versione è pronta si dà al proprietario il link già compilato per
  creare la release dalla pagina di GitHub, così:
  `https://github.com/secur-hub/HackMate-Live/releases/new?tag=vX.Y&target=main&title=HackMate-Live%20X.Y&body=...`
  Il tag `v*` fa partire `build-iso`, che allega la ISO.
- **Pull request:** solo se il proprietario le chiede.
- **"Prossima versione":** quando il proprietario dice «aggiungilo alla prossima ma non la fare ancora», le modifiche
  alla live vanno sul ramo **`prossima-versione`**, non su `main`. Niente cambio di versione e niente release.
  `build-iso` parte da solo solo su `main` e sui tag.
- **Cancellazioni:** `rm` solo con percorsi scritti per intero. Si fermano solo i programmi avviati da sé.
- **Avvio dei workflow:** si usa l'API, perché `gh workflow run` può essere bloccato:
  `gh api -X POST repos/secur-hub/HackMate-Live/actions/workflows/NOME.yml/dispatches -f ref=main -f 'inputs[chiave]=valore'`.
  - Un workflow appena creato risponde 404 per qualche minuto: si riprova più tardi.
  - Gli artifact si scaricano male da fuori GitHub. I risultati si leggono dai registri del job:
    `gh api repos/secur-hub/HackMate-Live/actions/jobs/ID/logs`.
- **Licenze Apple:** i workflow che scaricano da Apple vogliono l'input `licenze_apple=AGREE`. Il proprietario ha già
  accettato per le prove fatte finora.

---

## 2. Il progetto in breve

**HackMate-Live** (repository pubblico `secur-hub/HackMate-Live`) è una ISO live basata su **Alpine 3.25**.
- Si scrive su una chiavetta con balenaEtcher, oppure con Rufus in modalità «immagine DD». Ventoy e la modalità
  ISO di Rufus non vanno bene.
- Parte da sola in una guida grafica bilingue (Textual, `rootfs-overlay/usr/local/lib/hackmate-live/guide.py`).
- Prima fa un rapporto dell'hardware (`hwprobe`).
- Poi propone tre strade:

| Strada | Cosa fa | Dove sta |
| --- | --- | --- |
| **HackMate / OpenCore** | prepara una chiavetta di installazione di macOS fino a **Tahoe 26** con [HackMate](https://github.com/riftaway7-code/hackmate) | `scripts/02-install-hackmate.sh`, `rootfs-overlay/usr/local/bin/hml-run-hackmate` |
| **Stambha** | macOS 27, con [Stambha](https://github.com/garvitsurana271/stambha) | `rootfs-overlay/usr/local/bin/hml-run-stambha` |
| **Anathema** | macOS 27 (ricerca) con [Anathema](https://github.com/summythq/anathema): copia personale cifrata, installazione sul disco | `rootfs-overlay/usr/local/lib/hackmate-live/hmlanathema.py`, cartella `.../anathema/` |

Versione attuale: **1.10** (`config/build.conf`: `HML_VERSION:=1.10`), con dentro tutto il ramo `prossima-versione` (§ 3.6). Sulla pagina Releases ci sono i tag fino a
`v1.9`. Per v1.7, v1.8 e v1.9 il proprietario ha avuto i link: verificare con lui se sono state pubblicate davvero.

Struttura utile:
- `build.sh`, `scripts/0[1-5]-*.sh`: costruzione della ISO dentro un chroot Alpine.
  - `run_stage` usa `env -i`: le variabili passano solo da `write_build_env`, verso `/etc/hml-build.env` del builder.
- `config/initramfs-init`: l'avvio, che cerca la chiavetta per etichetta `HACKMATE_LIVE`.
- `rootfs-overlay/`: i file della live (guida, sonda hardware `hwprobe/`, script).
- `tests/`: 479 test, tutti verdi, con `python3 -m unittest discover -s tests` (servono `textual>=8,<9`).
- `docs/`: documentazione per gli utenti, in italiano e in inglese (`limitazioni.md` / `limitations.md`, ...).
- `tools/simulatore-igpu/`: il simulatore della grafica Intel in QEMU.
- `tools/ricerca-igpu/`: la ricerca sui driver Intel e Metal per macOS 27 (`LEGGIMI.md`, `RISULTATI.md`).
- `tools/chiavetta-completa.sh` e i workflow `chiavetta-completa`, `immagine-etcher`: immagini personali con macOS 27
  già pronto, solo per il proprietario e solo cifrate.

Cose esterne da non toccare: nelle copie locali di `nullmoth/liberator` e `garvitsurana271/stambha`, se presenti,
ci sono cancellazioni in sospeso che non sono nostre. Non vanno mai committate né spinte.

---

## 3. Lavoro fatto, in ordine

### 3.1 Versione 1.9 (pubblicata su `main`)

- **Bug dei dischi pieni:** la live non mostrava i dischi pieni di partizioni o occupati.
  - Ora Anathema libera il disco con la copia personale dopo l'importazione (`release_copy()`), e si può installare
    macOS 27 anche sul disco da cui si è importata la copia (`install_targets()`).
  - I dischi non disponibili si vedono, con il motivo.
  - In Stambha la guida spiega perché un disco senza spazio non allocato non compare.
- È stata rifatta la «chiavetta completa» cifrata con la prima chiave (live più macOS 27 installabile su disco):
  workflow `chiavetta-completa.yml`, copia da `49830567687`.

### 3.2 Simulatore della grafica Intel (`tools/simulatore-igpu/`)

**Cos'è.** Un dispositivo QEMU 11.1.4 scritto da noi, `hml-igd` (`hml-igd.c`), che finge una grafica Intel.
- `modello=cfl`: 8086:3EA5, Iris Plus 655 dei NUC8. Usa la tabella video vera (VBT) del BIOS BE0087, ricavata da
  `vbt-nuc8.sh` senza committare il blob. Ha il convertitore LSPCON sulla porta B.
- `modello=skl`: 8086:1912, HD 530 Skylake da fisso. Pin GMBUS B=5, C=4, D=6, 24 EU, niente LSPCON. La presa HDMI si
  sceglie con `monitor=B|C|D` (sink solo HDMI).

**Cosa fa:**
- Un motore 3D «vuoto» ma credibile, in stile Gen9:
  - execlist (ELSP), lettura delle LRI dell'immagine di contesto, PPGTT a 3 e 4 livelli;
  - scritture MI e PIPE_CONTROL, CSB nell'HWSP (0x10 e 0x1f), interrupt GT nel master.
- Accensione dello schermo dal firmware con una ROM GOP nostra, in Rust (`gop/`). Accetta 3EA5 e 1912.
- Registro in numeri, mai immagini:
  - una riga di stato a ogni cambio delle uscite;
  - il contenuto del monitor come «% punti accesi» e numero di cambi;
  - con `trace=on` la traccia GMBUS e dei registri, con `trace-gt` quella del motore.

**Correzioni fatte per farlo accettare a i915 e ai driver Apple:**
- MI_MODE sempre fermo (MODE_IDLE).
- Lunghezza dei comandi MI: 6 bit di base, 8 per LRI/MATH/SRM/LRM/ATOMIC, 10 per SDI.
- Registri di invalidazione TLB 0x4260-0x4270 a 0.
- DPLL0 in DPLL_CTRL1, DPLL2 CFGCR1/2 per l'HDMI a 148,5 MHz.
- IIR 0x64838 che si azzera scrivendo 1.
- GUC_STATUS 0xC000=1 e i fusibili 0x9120/0x9134.

**Taratura con Linux:** `prova-linux.sh` e `prove/gpu-prova.c` (scrittura dalla GPU, stampa «PROVA GPU OK»). Su
entrambi i modelli i915 è pulito, a parte l'errore noto sugli infoframe LSPCON e alcuni avvisi sseu/uc.

### 3.3 Driver grafici Intel di Tahoe su macOS 27 (`tools/ricerca-igpu/`)

**Prova a tavolino** (`prova-driver-intel.yml`, risultati in `RISULTATI.md`):
- AppleIntelCFLGraphicsFramebuffer e AppleIntelKBLGraphics di Tahoe 26.7.3 (25G342) hanno 0 simboli mancanti nel
  kernel di macOS 27.3 (KDK 26C60).
- La collezione dei driver si costruisce con il `kcbuild` di Anathema (`kc-con-intel.sh`).

**Chiavetta di prova** `chiavetta-intel.sh`, usata da `prova-igpu-macos.yml`, che avvia la copia personale nel
simulatore:
- `HML_MODELLO=cfl|skl`: framebuffer CFL oppure KBL.
- `GraphicsSchedulerSelect=5` (Host Preemptive): senza, il driver va in panic aspettando la ME.
- **Le device-properties EFI non arrivano più ai dispositivi PCI in macOS 27**, perché manca AppleACPIPlatform. Per
  questo la piattaforma si sceglie cambiando il valore predefinito nell'istruzione di `getPlatformID`:
  - CFL: `b80000a53ee960ffffff`;
  - KBL: 0x59120000, `b800001659e960ffffff`.
- `HML_HDMI=B|C|D|BCD|no` (solo skl) dichiara HDMI le uscite giuste nel framebuffer KBL, con i byte scritti nello
  script.
- `HML_RETE=1` esporta `M27_NET=1`.
- Altre opzioni: `HML_XARGS` (argomenti di avvio), patch da `/hml/patches/${REV:0:7}/`, KDK da `builds.conf`.

**Kext nostro `HMLGraficaIntel`** (`tools/ricerca-igpu/HMLGraficaIntel/`, compilato con
`tools/m27/kext/portable/build.sh` di Anathema):
- **NUC8 (3EA5):** il framebuffer CFL di Tahoe non gestisce l'HDMI nativa («System supports TypeC only»). Il kext
  porta l'LSPCON in modo PCON via I2C-over-AUX (indirizzo 0x40, registro 0x40=1, controllo su 0x41), così l'uscita
  è DisplayPort per il driver Apple e HDMI per il monitor. Si attiva con `hml-lspcon-pcon=1`.
- **Skylake (HD 530 1912, e 191B, 1916, 191E, 1926, 1927):** gli dà l'identità Kaby Lake (5912 ecc.).
  - Imposta la proprietà `device-id` e cambia `savedConfig`, usato da IOPCIMatch.
  - Copia la vtable per intercettare `configRead32/16/8(IOPCIAddressSpace, UInt8)`, allineando come l'hardware
    (`off &= ~(size-1)`).
  - Fa tutto in `probe()`, prima che IONDRV prenda lo schermo, e mette `AAPL,iokit-ignore-ndrv`. Poi
    `registerService` in `start()`.
  - Personalità in `Info.plist`: `IOProbeScore 200000`, `IOMatchCategory HMLGraficaIntel`.

**Risultati nel simulatore:**

| Prova | Run | Esito |
| --- | --- | --- |
| HDMI del NUC8 | 50668704180 | LSPCON in PCON con il nostro kext, driver Apple su DP, immagine sul monitor, contenuto che cambia al 98% |
| Rete Intel | 50678615649 | link a 1000 Mbit, DHCP 2/2, 242 DNS, 150 connessioni TCP (443/80), nessun panic |
| HD 530 | 50689747346 | PlatformID 59120000, EDID via GMBUS pin 5, HDMI tenuta |
| HD 530, presa D, uscita BCD | 50747686012 | immagine |
| HD 530, presa D, uscita D | 50753860539 | immagine, nessun panic |

La rete Intel (I217/I218/I219 e 82574L) funziona con `M27_NET=1` (AnathemaGbE di Anathema). Nella prova la scheda
è la e1000e di QEMU, il traffico è contato con `conta-rete.py`.

**Uscita HDMI automatica nella live:** `rootfs-overlay/usr/local/lib/hackmate-live/hwprobe/igpu.py`, funzione
`hdmi_outputs(vbt)`.
- Legge la VBT e dà le lettere delle uscite HDMI pure (B/C/D), escluse DP, interne e LSPCON.
- Dà «BCD» se la VBT è illeggibile e «no» se non ce n'è nessuna.
- Il risultato va in `doc["hdmi_outputs"]` e nel rapporto. Traduzioni in `i18n_en.py`, 5 test in
  `tests/test_hwprobe_igpu.py`.

**Driver Intel nella guida (22/12, ramo `guida/driver-intel`, da `prossima-versione`):** scritto, **mai eseguito per
intero** (né ISO, né simulatore, né PC vero).
- Pulsante «Driver Intel» nella schermata di Anathema (`guide.py`) quando macOS 27 è pronto e la grafica è conosciuta:
  aggiungi i driver, aggiungi anche la rete, oppure togli. Vuole AGREE.
- `hwprobe/igpu.py`, `tahoe_driver()`:
  - 3EA5 non portatile → `cfl`, piattaforma del driver (provato nel simulatore);
  - 1912 da fisso → `skl`, 59120000, HDMI da `hdmi_outputs` (provato nel simulatore); 5912 uguale, mai provato;
  - portatili 5916, 1916, 191B, 191E, 1926, 1927 → `skl`, 59160000, senza HDMI: **mai provati**, la guida lo dice.
- `hmlanathema.py`: `intel_plan`, `intel_state`, `start_intel` (vuole 12 GB liberi nell'area: è una stima),
  `remove_intel`.
- `costruisci-in-alpine.sh intel` lancia `chiavetta-intel.sh`, che resta in `tools/ricerca-igpu` con `HMLGraficaIntel`:
  `scripts/03-configure-autostart.sh` li copia nella ISO. Una modifica lì vale per la live e per `prova-igpu-macos`.
- `chiavetta-intel.sh` ora si può fermare e riprendere (segni `.fatto-*` in `/work/kci`), riusa il KDK di macOS 27 di
  una costruzione completa e accetta `HML_RICERCA`.
- Rete: con la beta1 `M27_NET=1` compila **AnathemaEM**, non più AnathemaGbE (che ora vuole `M27_NET_GBE=1`). Copre
  anche I210, I211, I350, 82576; l'elenco è `ETHERNET_EM` in `igpu.py`.
- Prove su Windows: 19 test nuovi verdi. Gli altri errori sono gli stessi del codice di partenza e dipendono da
  Windows; la suite completa va eseguita su Linux.
- Su Windows non lanciare `test_hmlanathema.Area`: crea un file vero da 110 GB.

**Workflow `prova-igpu-macos.yml`**, input:
- `licenze_apple`, `copia_da` (49830567687), `minuti`;
- `lspcon`, `schermo`, `argomenti`, `traccia` (no/schermo/gt/tutto);
- `modello` (cfl/skl), `presa_hdmi` (B/C/D), `uscita_hdmi` (B/C/D/BCD/no), `rete`, `piattaforma`, `tentativo`.

macOS 27 parte solo sulle macchine GitHub con processore AMD: su quelle Intel il workflow si rilancia da solo (fino
a 6 volte). Il rapporto contiene rete, stato delle uscite, GMBUS, contenuto del monitor e motore 3D.

### 3.4 Metal (accelerazione grafica dei programmi)

Su Anathema WindowServer disegna via software: lo forza Anathema stesso, con fix39 `useIOP NO` e fix65 con le
variabili `CA_*` (vedi `IGPU.md` di Anathema). Per avere la grafica fluida servono i pezzi Metal Intel di Tahoe dentro
macOS 27.

Workflow `prova-metal-intel.yml` (solo testo; i pezzi estratti solo cifrati, artifact
`PERSONALE-cifrato-metal-intel-tahoe`):
- **Fase 1** (`metal-fase1.py`):
  - il driver `AppleIntelKBLGraphicsMTLDriver` sta nella cache x86_64h di Tahoe;
  - libigdmd, libigc, libMTLIGCCompilerPlugin e libISAProfilerDyn hanno 0 simboli mancanti in macOS 27;
  - la cache x86 Rosetta del 27 ha Metal, IOAccelerator e il caricatore `MetalPluginName`;
  - in macOS 27 mancano 12 metodi Objective-C che il driver usa: i 10 `set*GlobalConstantsBase/Size:` di
    `_MTLRenderPipelineState` e i 2 di `_MTLComputePipelineState`. Serve un adattatore.
- **Fase 1b** (`metal-legami.py`):
  - il file che dà `ipsw dyld extract` non è caricabile (niente DYLD_INFO né chained fixups);
  - legami: 12.691 puntatori ai dati (9.940 rebase, 2.751 bind, 2.223 distinti), 157 chiamate agli stub e 40
    accessi RIP-relativi verso 6 destinazioni esterne.
- **Fase 1c** (`metal-nomi.py`): 102 legami con nome, tutti presenti nel 27. Di quelli senza nome, 2.024 non cadono
  in nessuna sezione (probabilmente i selettori Objective-C condivisi) e 97 cadono in libSC.dylib.
- **Fase 2a** (`metal-taglio.py`, aggiunta il 21/12):
  - usa `cache-dylib` di [hao](https://github.com/lythka/hao) (`release/host-tools/cache-dylib`, licenza MIT) per
    ricostruire dalla cache di Tahoe i pezzi Intel come librerie caricabili:
    - rebase e bind veri;
    - GOT privata;
    - selettori, liste dei metodi e protocolli Objective-C riportati nell'immagine.
  - Lo strumento è preso al commit `63b057bdd84307c0dba9582d0945977cafe4d1f2`, con le impronte sha256 controllate
    nel workflow, e non è copiato nel repository.
  - Poi controlla che ogni simbolo legato esista nella cache x86_64 di macOS 27, e fa controlli con `llvm-objdump`.
  - Input del workflow: `solo_fase2` (salta 1b e 1c).
  - **Risultato del run 50861482220 (21/12):** nella cache di Tahoe ci sono 4 immagini Intel grafiche:
    `AppleIntel{KBL,ICL}Graphics{MTL,GL}Driver`. Tutte e 4 sono ricostruite e hanno **0 simboli mancanti in
    macOS 27**. Il driver Metal KBL viene 7,9 MB:
    - 902 bind, 12.001 rebase, 36 classi, 58 protocolli;
    - 1.966 riferimenti ai selettori, 309 posti della GOT legati.

    I pezzi sono nell'artifact cifrato `PERSONALE-cifrato-metal-intel-tahoe`, in `ricostruiti/`.
  - **Due punti aperti nei controlli su Linux:**
    1. `llvm-objdump --macho --rebase` si ferma sui due driver MTL con «malformed object
       (REBASE_OPCODE_SET_SEGMENT_AND_OFFSET_ULE)». Sui driver GL no. Va capito se è un limite di llvm o un rebase
       davvero fuori segmento: per esempio nel segmento `__CACHE_GOT`, o con le intestazioni di sezione tolte.
    2. Il conteggio degli accessi RIP-relativi «fuori dalla libreria» (circa 1.360 su 10.200 nel driver MTL) non è
       affidabile. `metal-taglio.py` usa le intestazioni di sezione, ma `cache-dylib` ha tolto quella di
       `__TEXT,__const` perché non c'era spazio. Va rifatto con i segmenti (il campo `segments` del rapporto JSON).

Su hao, il progetto che porta macOS 27.2.1 su un MacBook Pro 2012 con HD 4000:
- ci servono `cache-dylib` e, come appunti, `metal/adapter`. Quest'ultimo descrive i problemi che hanno avuto
  usando il Metal del 27 con driver più vecchi: valori ivar mancanti, compilatore degli shader da reindirizzare,
  WindowServer che si blocca al primo avvio sulle richieste di tipo 15.
- Da controllare: `intel/display/display-state` (correzione per «Error deserializing display system state» in
  WindowServer).
- Non ci servono la loro strada OCLP con MetalOld, il loro traduttore ARM e il loro installatore.

### 3.4b Metal, aggiornamento del 22/12

- Rebase dei driver Metal ricostruiti: il nostro lettore (`leggi_rebase` in `metal-taglio.py`) trova tutte le 12.001
  voci dentro un segmento e una sezione. L'errore di llvm-objdump riguarda solo un `SET_SEGMENT_AND_OFFSET` intermedio:
  per dyld il file è valido. Accessi RIP-relativi fuori dalla libreria: 1-2 su 10.000 nei driver Metal.
- **Fase 2b preparata:**
  - `HMLMetalAdattatore/` (C, compilato su Linux con clang e lld, stub .tbd) rimette i 12 metodi;
  - `metal-pezzi.sh` prepara driver ricostruito, firmato ad hoc con m27aot, AppleIntelGraphicsShared e adattatore;
  - `metal-installa.py` li scrive nel disco della copia con `anathema-media apfs-edit` (beta1), toglie fix39
    (useIOP) e fix65 (variabili CA_*) e aggiunge `DYLD_INSERT_LIBRARIES` a WindowServer;
  - nel workflow `prova-igpu-macos` c'è l'opzione `metal` (`no` / `si` / `si-con-fix39` / `diagnosi`).
    `diagnosi` lascia fix39 e fix65 (WindowServer disegna come sempre) e l'adattatore fa solo la diagnosi.

### 3.4c Metal, prove nel simulatore del 22/12 (NUC8, copia beta1)

| Run | Cosa | Risultato |
| --- | --- | --- |
| `50962669381` | `metal=si` | pezzi scritti nel disco senza errori; CoreDisplay: `MTLDevice: 0x0`; WindowServer si ferma (senza Metal e senza fix39); schermo nero |
| `50974871135` | `diagnosi` | adattatore caricato in WindowServer, 12 metodi aggiunti; **`dlopen` del driver Metal ricostruito riuscito**; `MetalPluginName = AppleIntelKBLGraphicsMTLDriver`; **Metal vede 0 dispositivi** |
| `50983489658` | classi e creazione a mano | 36 classi nel driver; `[MTLIGAccelDevice initWithAcceleratorPort:]` restituisce **nil** (la classe dei contatori si crea) |
| `50993564681` | chiamate a IOKit | connessioni tipo 5 e 6 aperte; 9 comandi, uno solo rifiutato (selettore 9, 16 byte, errore 1); cercate `AAPL,slot-name` e `built-in` (assenti) |
| `51004025198` | ogni livello di init | `MTLIOAccelDevice` (Metal di macOS 27) → oggetto; `MTLIGAccelDevice` (driver Intel) → nil; os_log mandato sulla console: non esce |
| `51014618879` | librerie, funzioni, file | nessun `dlopen`, `dlsym` o `open` fallito; libigdmd non viene caricata in questa fase |
| `51025673596` | `HMLGraficaIntel` mette `built-in` e `AAPL,slot-name`; os_log intercettato | `AAPL,slot-name` ora trovata, poi cerca `IOPCIExpressLinkStatus` (assente); ancora nil; nessun os_log dal driver |
| `51039410879` | messaggi Objective-C (`instrumentObjcMessageSends`) | **fallisce `-[MTLIGAccelDevice initializeDevice:sharedRef:]`**, dopo `lazyInitialize` e la memoria condivisa; poi `dealloc`/`terminateDevice` |
| `51053701059` | contenuto dei comandi (esadecimale) | il comando rifiutato (9) è `"Metal"` (Metal di 27 che si annuncia, il kernel di Tahoe non lo conosce; non blocca); il selettore 0xb dà 92 byte con 8086:3EA5; l'ultimo comando (0xa, 187 byte, `IOProviderClass`) riesce; poi il driver si ferma senza altre chiamate al kernel |
| `51067679671` | letture `sysctl`/`getenv` e funzioni di sistema usate dal driver | nessun `sysctl` (l'ipotesi del processore AMD cade); solo `getenv MTL_*`. Il driver usa anche `gpu_bundle_find_trusted`/`gpu_bundle_is_path_trusted`, `IORegistryEntryCreateCFProperties`, `CFBundleGetBundleWithIdentifier`, `CFPreferencesCopyAppValue` |
| `51085250581` | queste ultime funzioni (fiducia nei pacchetti grafici, preferenze, registro in blocco) | **in corso**. Ipotesi: il driver ricostruito o i file di Tahoe non risultano «fidati» |
| `51109293717` (B) | `diagnosi` con `hml-igd.c` corretto (48 unità di calcolo) | **il dispositivo Metal nasce**: `MTLIGAccelDevice` → oggetto, Metal vede 1 dispositivo. Nuovo blocco: va in crash `MTLCompilerService` (il compilatore degli shader), WindowServer si arresta, schermo nero (sotto) |

Conclusione per ora: il driver Metal ricostruito si carica e, con il simulatore corretto, **Metal di macOS 27 accetta la
scheda**. Il rifiuto di prima veniva da un campo a zero nelle capacità della scheda. Ora si ferma al compilatore degli
shader (vedi sotto).

**Analisi a tavolino (sessione B, 22/12):** `metal-analisi.py` elenca le funzioni chiamate da un metodo del driver
ricostruito e i «bivi decisivi», cioè le condizioni in cui restituisce solo 0 (10 prove su un driver finto nostro, verdi).
**Run `51092888990` (driver vero, riuscito):** `initializeDevice:sharedRef:` può restituire 0 solo in 8 punti:

| Punto | Restituisce 0 se | Nel simulatore (run `51053701059`) |
| --- | --- | --- |
| +0x129 | `IOAccelDeviceGetConnect` dà 0 | escluso: la chiamata dopo parte |
| +0x15d | `IOConnectCallStructMethod` fallisce (selettore 0xb) | escluso: riesce |
| +0x1da | `IOConnectCallMethod` fallisce (selettore 0xa, 187 byte) | escluso: riesce |
| +0x1ff | il campo +0x38 di `hwCaps` (risposta al selettore 0xb) è 0 | escluso: vale 6 |
| **+0x209** | **il campo +0x14 di `hwCaps` (risposta al selettore 0xb) è 0** | **è questo: vale 0** |
| +0x255 | `MTLIGCommonCounterManager::Init` dà 0 | escluso: restituisce sempre 1 |
| +0x26f | la chiamata al kernel successiva fallisce | escluso: non parte mai |
| +0x7ba | un valore è diverso da 0xd | escluso: viene dopo |

**Causa trovata (run `51098294301`, analisi breve):** il kernel riempie `MTLIGAccelDevice.hwCaps` (92 byte, selettore 0xb) e il
driver Metal rifiuta se il campo **+0x14** o il +0x38 è zero. Nel simulatore la risposta è (parole da 4 byte):
`1, 0, 3ea58086, 0, 2, `**`0`**`, c, 150, 150, 150, 150, 180, 0, 0, 6, 2...`: il +0x14 è la sesta parola, zero. Non c'entrano
la fiducia nei pacchetti (`gpu_bundle_*`), le preferenze o i file.

**Che cos'è il campo +0x14 (sessione B, run `51103024731`…`51107540830` di `prova-kernel-campo`, sul kext vero):** è il
**numero di unità di calcolo (EU) della scheda**. Il giro nel kext `AppleIntelKBLGraphics` di Tahoe:
- `IGAccelDevice::get_hw_caps` (selettore 0xb) copia 92 byte da `IntelAccelerator`+0x10e8: hwCaps+0x14 è quindi il campo
  `IntelAccelerator`+0x10fc, lo stesso che restituisce `IntelAccelerator::getEUCount`;
- lo scrive solo `IntelAccelerator::getGPUInfo`: legge i registri **0xA260, 0xA264, 0xA268** (uno per slice), tiene i 24
  bit bassi di ognuno, **conta i bit a 1** e somma. Le slice lette sono `IntelAccelerator`+0x1390: 2 o 3 per le schede di
  livello 2 e 3 (hwCaps+0x10), altrimenti 1;
- hwCaps+0x30 e +0x34 (anch'essi 0 nel simulatore) sono due frequenze dal registro 0x145998: byte basso e terzo byte, per 50
  (MHz). Il driver Metal non li controlla per rifiutare.

`hml-igd.c` non prevedeva quei tre registri e rispondeva 0: **0 unità, quindi Metal rifiuta. È un difetto del simulatore**;
su un PC vero quei registri dovrebbero contenere le unità accese (non verificato su hardware).
**Corretto in `hml-igd.c`:** 0xA260/64/68 danno 48 unità alla 655 (2 slice da 24) e 24 alla HD 530, come i fusibili
0x9120/0x9134 che già fingeva. **Provato con
QEMU intero e macOS (run `51109293717`): funziona.** 0x145998 è ancora a 0 e non impedisce al dispositivo di nascere.

**Nuovo blocco: il compilatore degli shader (run `51109293717`, 22/12).** Che cosa si vede nel registro seriale:
- risposta al selettore 0xb: sesta parola `30000000` (48); `initWithAcceleratorPort:` di `MTLIGAccelDevice` → oggetto;
  `MTLCopyAllDevices` → 1; CoreDisplay ha un `MTLDevice` vero (prima 0x0);
- ora WindowServer disegna con Metal **anche in `diagnosi`**, cioè con fix39 e fix65 al loro posto;
- al primo disegno `MTLCompilerService` va in crash 4 volte di fila (processi 176-179) e WindowServer si arresta (SIGABRT)
  in `CA::OGL::MetalContext::create_pipeline_state`, col messaggio «Compilation failed due to an interrupted connection:
  XPC_ERROR_CONNECTION_INTER…»;
- WindowServer riparte, ma la nuova diagnosi si ferma dopo `IOClass = IntelAccelerator`, prima di contare i dispositivi:
  nessun altro suo messaggio o crash. Lo schermo resta nero fino alla fine (0% di punti accesi; nella prova
  `51085250581`, senza dispositivo Metal, era al 100%).

**Non si sa ancora perché il compilatore va in crash:** il kernel dice solo «Too many corpses being created», senza segnale
né pila. I simboli di `libigc` e `libMTLIGCCompilerPlugin` risultano tutti presenti in macOS 27 (`RISULTATI.md`), quindi
una funzione mancante è poco probabile. Da guardare: firma o caricamento delle due librerie di Tahoe dentro
`MTLCompilerService`, versione del formato degli shader, sandbox del servizio.

Prossimi passi:
- **capire il crash di `MTLCompilerService` (lo fa A, § 6).** Da WindowServer si vede solo «connessione interrotta»: uno
  shader di prova compilato lì probabilmente darà lo stesso messaggio. Serve anche far uscire sulla console segnale, pila e messaggi di
  dyld di quel processo, e leggere gli appunti di hao (`metal/adapter`) sul compilatore degli shader da reindirizzare;
- **`metal=si` per ora non aggiunge niente:** WindowServer usa già Metal in `diagnosi`, quindi è probabile che si
  fermi nello stesso punto;
- la prova HD 530 `51089649322` (partita prima della correzione) conferma la causa: hwCaps+0x14 = 0, +0x38 = 3, dispositivo
  nil. Con il simulatore corretto non è ancora stata ripetuta.

`prova-metal-analisi.yml` e `prova-kernel-campo.yml` (con `run=51103024731`) ripetono le analisi in un paio di minuti dai
pezzi già cifrati, senza scaricare da Apple.

Strumenti della diagnosi, tutti in `HMLMetalAdattatore/adattatore.c` (attivi solo durante la creazione a mano del
dispositivo, in un thread e poi sulla coda principale di WindowServer; tutto sulla console, cioè nel registro seriale):
interposizione (`__DATA,__interpose`) di IOServiceOpen, IOConnectCall*Method (con i primi 64 byte), IORegistryEntry
Create/SearchCFProperty, dlopen, dlsym, open, `_os_log_*_impl`, sysctl, sysctlbyname, getenv; avvolgimento di ogni
livello di `initWithAcceleratorPort:`; `instrumentObjcMessageSends`. Il rapporto del workflow ha le sezioni
«Metal: kernel e programmi», «Metal: messaggi di WindowServer», «Metal: arresti anomali dei programmi».

### 3.5 Passaggio ad Anathema v0.1.0-beta1 e macOS 27.3 definitivo

- Versione vecchia fissata ovunque: `b2e6c1d280551fd15cf06b167862e342ffa04d5a`, con la copia personale 27.3 beta
  **26C5056a** dal run `49830567687`.
- Nuova: v0.1.0-beta1 = `9a5310c95e9ec7d8efaacf913426f472496748a1`, macOS 27.3 **26C62**, KDK **26C60**.
- Pronto in `rootfs-overlay/usr/local/lib/hackmate-live/anathema/`:
  - patch per versione in `patches/9a5310c/`:
    - `03-install-libera-spazio.patch` (aggiunge `DELETE_TARS`, compreso il tar compagno);
    - `04-aot-senza-cryptex-app.patch` (il passo 40 salta i programmi della cryptex App che mancano senza Mac);
  - le patch 01 e 02 non servono più, risolte dagli autori;
  - `m27src-9a5310c.Cargo.lock`, verificato con `--locked`;
  - `costruisci-in-alpine.sh`, che applica le patch per versione e prende il KDK da `builds.conf`;
  - `anathema-prova.yml` con l'input `versione`.
- Prima costruzione della copia beta1: run `50785471793`, fallito al passo 40 dopo 206 minuti. Da lì è nata la patch 04.
- **Copia beta1 fatta: run `50842167900`** (tutti i passi OK, compreso 90-boot; risultato e programmi ricompilati
  cifrati, 30 giorni). Passaggio fatto il 22/12: workflow su `main` (commit `5e04e05`), live su `prossima-versione`
  (commit `78de10a`). La live riconosce solo le copie `anathema-risultato-9a5310c...`: va messa in Drive/Oracle la
  copia nuova (`copia-su-drive` con `risultato-finale` e `copia_da=50842167900`, oppure `copia-su-oracle`).
  Prove della grafica Intel sulla copia nuova, 22/12: **NUC8** (`50954368452`: LSPCON in PCON, immagine, rete con
  DHCP e 49 connessioni, nessun panic) e **HD 530** presa D (`50954321836`: PlatformID 59120000, HDMI su D, immagine,
  rete, nessun panic). I nostri driver funzionano con macOS 27.3 definitivo. Il vecchio elenco qui sotto è storico:
  1. controllare gli artifact cifrati; se la seconda parte va oltre il tempo, rilanciare con `riusa_programmi_da`;
  2. rifare le prove del simulatore con la nuova copia;
  3. poi cambiare `ANATHEMA_REV` **tutto insieme** e i `copia_da` predefiniti, in:
     - `hmlanathema.py` (riga `ANATHEMA_REV = ...`);
     - `chiavetta-completa.yml`, `immagine-etcher.yml`, `anathema-avvio-usb.yml`, `anathema-guarda.yml`,
       `prova-igpu-macos.yml`, `copia-su-oracle.yml`, il valore predefinito di `anathema-prova.yml`;
     - i test in `tests/test_hmlanathema.py`.

### 3.6 Versione 1.10 (ex ramo `prossima-versione`, unito in `main` il 21/12)

1. **Chiavetta senza etichetta** (commit `74eb082`), in `config/initramfs-init`:
   - se l'etichetta `HACKMATE_LIVE` non si trova, cerca su `/dev/sd* /dev/sr* /dev/vd* /dev/nvme*n* /dev/mmcblk*`;
   - monta in sola lettura (iso9660/vfat/ext4) su `/run/live/probe` e cerca il file del sistema (`$SQUASH_REL`);
   - nel messaggio d'errore il consiglio è balenaEtcher o Rufus in modalità DD, non Ventoy.

   Nasce dall'errore di un amico: «HACKMATE_LIVE non trovata dopo 45 s», chiavetta fatta con Rufus in modalità ISO
   o con Ventoy.
   - **Provato in QEMU** con il kernel e l'initramfs della ISO e una chiavetta FAT32 etichettata `HACKMATE_LI`: trova
     `/dev/sda` dal contenuto e avvia fino a HackMate.
   - La prova ha scoperto un difetto che c'era anche nel montaggio normale: le FAT non si montavano («IO charset
     ascii not found»). Ora si montano con `iocharset=utf8` (funzione `ro_opts`, commit `b2ca4ab`).
2. **Kext già nella cache di HackMate** (commit `c987d5e`):
   - `scripts/semina-kext.py`, chiamato dalla fase 2 (`scripts/02-install-hackmate.sh`) dentro il rootfs, usa le
     funzioni di HackMate stesso (`kexts.download_kexts` per tutto `DB`, AirportItlwm per ogni versione,
     `fetch_opencore`);
   - riempie `/root/.hackmate/cache/{gh_release,kexts,opencore}`;
   - all'uso HackMate prova comunque GitHub. Se la rete cade o arriva il «rate limit» (60 richieste l'ora senza
     token), ripiega da solo sui file inclusi: lo fa già il suo `_get_latest_release` con i metadati vecchi;
   - il token: `build-iso.yml` passa `GITHUB_TOKEN: ${{ github.token }}` con `sudo --preserve-env=GITHUB_TOKEN`;
     `build.sh` lo scrive solo nell'ambiente del builder e la fase 2 lo dà solo al comando, mai su disco nella live;
   - documentato in `docs/limitazioni.md` e `limitations.md`.

   Nasce da un amico a cui, installando Sequoia, mancavano Lilu.kext e VoodooPS2Controller.kext (rete caduta o
   limite di GitHub).
   - Prima build di prova, run 50860398945: 0 kext, perché il rootfs live non ha `resolv.conf` (niente DNS nel
     chroot). Corretto nel commit `dde463a`: usa il DNS del builder solo per quel passo, più una prova di rete
     iniziale.
   - Seconda build, run **50868131342**: OpenCore 1.0.8 e **83 kext su 103**.
     - I 20 mancanti non hanno release su GitHub: progetti vecchi come FakePCIID, RealtekRTL8100, NullCPUPowerManagement.
       Neanche HackMate li scarica.
     - La cache pesa **143 MiB**: l'artifact della ISO passa da 444 a 592 MB.
     - Da decidere con il proprietario se togliere qualcosa, per esempio le build di AirportItlwm per i macOS più
       vecchi.

3. **DNS di riserva** (`rootfs-overlay/etc/dhcpcd.exit-hook`):
   - dopo ogni indirizzo ottenuto da dhcpcd aggiunge in `/etc/resolv.conf` 1.1.1.1, 9.9.9.9 e 8.8.8.8, fino a 3
     server in tutto, dopo quelli del router. musl interroga tutti i server insieme e usa la prima risposta;
   - documentato in `limitazioni.md` e `limitations.md`.

   Nasce da una foto di un amico: HackMate «Building EFI» con 20 kext scaricati e 6 falliti (Lilu, VirtualSMC,
   HibernationFixup, IntelBluetoothFirmware, IntelBTPatcher, RealtekCardReaderFriend) per `<urlopen error [Errno -3]
   Try again>`, cioè il DNS del router che risponde a singhiozzo. Insieme alla cache dei kext copre il problema.

### 3.7 Ramo `prossima-versione` dopo la 1.10 (non pubblicato)

- **Modalità assistita** (sessione C, 22/12; il proprietario la vuole nella prossima release). Chi aiuta segue la live da una
  console web e sceglie controlli e passi; chi è davanti al computer conferma ogni passo. Struttura, sicurezza e
  caricamento in `tools/assistenza/LEGGIMI.md`.
  - Live: `hmlassist.py` (agente), `hmlassist_rete.py` (codice e cifratura), `hmlschermo.py` (copia dello schermo di
    HackMate e Stambha), `AssistScreen` in `guide.py`, pulsante nel passo Internet e voce nel menu F9, F10 interrompe.
  - Portalino in PHP più console in `tools/assistenza/portalino/`, da mettere sullo spazio web del proprietario con
    `carica.ps1`. L'indirizzo entra nella ISO con la variabile di GitHub `HML_ASSIST_URL`.
  - Portalino caricato il 22/12 sullo spazio web del proprietario e provato lì: agente vero con dati finti, console vera nel
    browser (ingresso, controllo, passo con conferma, schermo, registri, messaggio).
  - Test con PHP e su Linux (copia dello schermo) passati nella run 51171466528. **Da provare:** la ISO avviata, un PC vero.
  - Dati per il simulatore (chiesti da D, 23/12): il controllo «Rapporto hardware» legge sul momento la grafica Intel e
    manda memoria riservata dal BIOS (GGC, con avviso sotto 64 MB), registri dello schermo interno (Skylake/Kaby Lake),
    EDID dello schermo di avvio senza numero di serie e VBT intera in base64 con sha256, che `pulisci()` lascia identica.
    Prima `grafica-intel.txt` c'era solo dopo il rapporto per Anathema. Mai letti su un PC vero.
  - **Controllo completo** (chiesto e confermato dal proprietario il 23/12): comandi liberi e copia di file dalla console, spento
    finché chi è davanti al computer non lo accetta a parte (`hmlcomandi.py`, `AssistCommandsScreen`; regole in
    `tools/assistenza/LEGGIMI.md`). Provato in locale con la console vera. **Da provare** nella ISO avviata.
  - Anathema nuovo (`8083935`): in una seconda ISO, dopo il via libera di B. Questa resta con `ANATHEMA_REV` attuale.
  - La variabile `HML_ASSIST_URL` su GitHub contiene l'indirizzo: le ISO costruite dalla CI lo propongono già.
- **Password del Wi-Fi** (sessione C, 22/12): dalla 1.8 alla 1.10 scegliere una rete con password mandava in errore la guida,
  perché due classi di `guide.py` si chiamavano `PasswordModal`. Corretto, con un test (`0e8844a`).
- **Stambha: scelta fra versione stabile e beta ufficiale** (sessione C, 23/12, chiesta dal proprietario). `hml-run-stambha` la propone solo
  se nel feed dei rilasci c'è una beta più nuova della stabile; Invio = stabile, parametro `hml.stambha=beta`. Il feed e non l'API di
  GitHub, che dopo 60 richieste all'ora risponde 403. Prove: `51382654485` (`prova-stambha-beta`: 18 test; la 0.6.7-beta.3 vera si
  scarica e si avvia in Alpine), `51383792915` (`build-iso`, 564 test, ISO costruita). Non provata: una chiavetta fatta con la beta.
- **Unita `guida/memoria-32mb`** (sessione D): portatili con 32 MB riservati alla grafica, macOS 27. `build-iso` sull'unione, con la beta di
  Stambha: `51387381636`, 569 test (16 saltati), ISO costruita, non ancora avviata su un PC. Con il driver vero di Apple dalla live: mai.
- **Correzioni automatiche della chiavetta** (sessione C, 23/12, chieste dal proprietario): `hmlcorrezioni.py`, chiamato dalla
  schermata finale dopo HackMate. Per tutti: `itlwm` vero al posto di AirportItlwm Big Sur (HackMate cerca `itlwm_` e trova
  prima `AirportItlwm_`), componenti interni di VoodooPS2Controller e VoodooI2C, menu di testo, rete aperta in itlwm.
  - `SCHEDE`: computer riconosciuti. Latitude 5285: mappa USB, `revpatch=sbvmm`, attesa del menu 0. **Grafica del
    gemello accesa**: il 23/12 sera, con quelle impostazioni, il Dell vero ha aperto l'installazione di Sequoia (foto).
  - Copia di riserva e «Togli le correzioni»; `hml.nofix` le spegne. itlwm 2.3.0 è nella ISO (`scripts/scorta-itlwm.py`).
  - Prove: `prova-correzioni` 51407128834 (EFI vera di HackMate, ocvalidate da 4 errori a nessuno; la 51406880230 ne lasciava
    1), `build-iso` 51407332360 (586 test, 17 saltati, ISO costruita). Con la grafica del 5285 accesa (61ab967):
    `prova-correzioni` 51410626188 e `build-iso` 51410643915, riuscite (586 test, 17 saltati, ISO costruita).
    **Sul Dell vero le impostazioni sono state messe a mano: questa ISO e il passaggio automatico non sono ancora
    stati provati su un PC vero.** Aperto: la rete nell'installazione di Sequoia (il proprietario dice che il Wi-Fi non va; ci lavora D).
- **Menu di avvio grafico** (sessione C, 23/12, chiesto dal proprietario): `tools/menu-grafico/`, programma UEFI a sé con l'aspetto di
  OpenCanopy, preso dal codice pubblico di UnixWrap NextGen (GPL-2.0-or-later, vedi `LICENZE.md` lì). NON è nella ISO e non sostituisce il
  menu di OpenCore. Provato solo in QEMU, `51387290793` (`prova-menu-grafico`): con e senza tema, avvio da un secondo disco, 10 controlli
  su 10. Le icone (OcBinaryData) si scaricano solo nella prova. Il ramo `prova/menu-grafico` NON va unito: contiene per errore le
  terminazioni di riga cambiate di tutti gli altri file; qui ci sono solo i file del menu.
- **Kext storici nella cartella `kext-extra`** (commit `bbb4071`):
  - `config/kext-extra.json` elenca 9 zip (10 kext) che HackMate non sa più scaricare, con fonte e sha256;
  - `scripts/kext-extra.py`, chiamato dalla fase 2, li scarica controllando l'impronta e scrive `LEGGIMI.txt`,
    `README.txt` e `elenco.json` in `/usr/share/hackmate-live/kext-extra`; la fase 5 copia la cartella anche nella
    radice della chiavetta;
  - la guida (`hs.kext_extra()` in `hmlsys.py`) indica lo zip quando il controllo finale trova un kext mancante
    che è tra gli extra; due test nuovi in `tests/test_hmlsys.py`.
  - Build di prova `50905824820`: 9 zip su 9.
  - La ricerca sta in `tools/ricerca-kext/` (`fonti.json`, `verifica.py`) e nel workflow `verifica-kext`, che
    scarica, apre e controlla ogni fonte; i kext di Apple trovati (AppleIntelI210Ethernet) vanno solo nell'artifact
    cifrato `PERSONALE-cifrato-kext-apple` e non si distribuiscono.
  - Dei 20 kext che HackMate non scarica: 10 recuperati, 3 solo a 32 bit (inutili), 1 di Apple, 6 introvabili
    (JMicronATA, BCM5722D, 4 injector di FakePCIID).

---

## 4. Domande degli amici a cui si è già risposto

- **Dell Latitude 5285:**
  - i5-7300U, HD 620 (5916, già nell'elenco KBL di Tahoe), schermo eDP;
  - Wi-Fi Intel 8265 non supportato da Anathema: serve un adattatore Ethernet USB-C;
  - nel BIOS va messo AHCI.
  - Consiglio: oggi meglio Tahoe con HackMate.
- **AMD Ryzen 5950X + RX 6800 XT:**
  - su HackMate con Tahoe va bene (Navi21 0x73BF è supportata);
  - per macOS 27 non ci sono driver AMD;
  - nella KDK di Tahoe ci sono AMDRadeonX6000, framebuffer, HWServices con X6800, AMDSupport ecc. e il controllo a
    tavolino dà 0 simboli mancanti (`kernel_simboli.py` con il 4° argomento, elenco dei driver).
  - Una scheda AMD non si può simulare. È lavoro futuro.
- **Errore di avvio della chiavetta:** riscriverla con balenaEtcher o Rufus DD, usare una porta USB-A, e da una shell
  provare `blkid`.
- **Kext mancanti su Sequoia:** riaprire HackMate, usare il cavo, aspettare un'ora per il limite di GitHub. La
  soluzione stabile è quella del § 3.6.
- **NUC8 e HD 530 (i5-6600 da fisso, monitor sull'HDMI):** vedi § 3.3. Desktop o portatile cambia la piattaforma
  (0x59120000 da fisso, 0x59160000 da portatile, con l'eDP).

---

## 5. Cosa resta da fare (in ordine di priorità)

1. **Metal, compilatore degli shader** (§ 3.4c): il dispositivo ora nasce (run `51109293717`), ma `MTLCompilerService` va
   in crash e WindowServer si arresta. Trovare perché.
2. **Metal fase 2b**, dopo il punto 1: togliere fix39/fix65 (`metal=si`), contare comandi 3D e client IGAccel.
   Gli appunti di `metal/adapter` di hao servono qui.
3. **Driver Intel nella guida della live:** scritto sul ramo `guida/driver-intel` (§ 3.3). Resta:
   - test su Linux e ISO (run `51089600192` in corso), poi unione in `prossima-versione`;
   - una prova di `prova-igpu-macos` con il nuovo `chiavetta-intel.sh`, e una ISO di prova;
   - KBL da portatile (0x59160000): aggiungere lo schermo eDP al simulatore e provarlo.
4. **Passaggio a beta1: fatto il 22/12** (§ 3.5). Resta: mettere la copia nuova in Drive/Oracle prima di pubblicare
   la prossima versione della live.
5. **Versione 1.10:** unita in `main` il 21/12. La release `v1.10` è pubblicata. Le prossime
   modifiche alla live che lui chiede «per la prossima» vanno di nuovo su `prossima-versione`, ripartendo da `main`.
6. **AMD (futuro):** prova di collegamento dei kext AMD con il `kcbuild` di Anathema, riusando lo strumento della
   parte Metal.

---

## 6. Lavorare in due sessioni in parallelo

### In lavorazione adesso

Ogni sessione segna qui il lavoro che prende (una riga, con data e ora) e la toglie quando lo finisce. Prima di
prendere un lavoro si controlla che nessuno lo abbia già segnato.

| Da quando | Sessione | Lavoro | Run / ramo |
| --- | --- | --- | --- |
| 22/12 18:00 | A | Metal: con il simulatore corretto (run di B `51109293717`) **il dispositivo nasce** (CoreDisplay `MTLDevice` non nullo, `libigdmd` caricata); WindowServer si ferma in `CA::OGL::MetalContext::create_pipeline_state` (compilazione degli shader). A: l'adattatore compila uno shader minimo e scrive l'errore di Metal (run `51125568054`, NUC8, `diagnosi`) | `main`, `HMLMetalAdattatore/` |
| 22/12 14:47 | B | Driver Intel nella guida (§ 3.3 e 5.3): `guide.py`, `hmlanathema.py`, `hwprobe/igpu.py`, `costruisci-in-alpine.sh`, `chiavetta-intel.sh`, `scripts/03-configure-autostart.sh` | ramo `guida/driver-intel` (432eb14), run `51089600192` (`build-iso`): **riuscito**, test su Linux e ISO costruita; mancano l'unione con `main` e in `prossima-versione`, e la prova nel simulatore |
| 22/12 15:05 | B | Metal, analisi a tavolino di `initializeDevice:sharedRef:` (proposta di A qui sotto): `metal-analisi.py`, `prova-metal-analisi/`, `prova-metal-intel.yml` | **causa trovata** (§ 3.4c): `hwCaps`+0x14 = 0 nella risposta al selettore 0xb. Run `51092888990` (`prova-metal-intel`), `51097446727`, `51097942256`, `51098294301` (`prova-metal-analisi`), tutti riusciti. **Trovato anche** chi calcola quel campo nel kext `AppleIntelKBLGraphics`: sono le unità di calcolo, registri 0xA260/64/68, che il simulatore dava a 0 (nuovi `kernel-campo.py` e `prova-kernel-campo.yml`), run `51102156003` e `51102387995` fermi alla prova sul driver finto, prima di scaricare; `51103024731` (licenza accettata dal proprietario), poi senza scaricare `51104239354`, `51104655545`, `51105001091`, `51105654471`, `51106177340`, `51106698444`, `51107101448`, `51107540830`, tutti riusciti. `hml-igd.c` corretto; tocca ad A riprovare |
| 22/12 17:26 | B | Metal: prova `prova-igpu-macos` sul NUC8 (cfl, `metal=diagnosi`, stesse opzioni di `51085250581`) con `hml-igd.c` corretto, chiesta dal proprietario | run `51109293717`, **finita**: il dispositivo Metal nasce, poi crash di `MTLCompilerService` (§ 3.4c). Il seguito lo tiene A |
| 22/12 21:50 | C | Release: modalità assistita (§ 3.7). Tocca `guide.py`, `hmlassist*.py`, `hmlschermo.py`, `hml-session`, `hml-run-*`, `build.sh`, `build-iso.yml`, `tools/assistenza/` | `prossima-versione`; `build-iso` 51171466528 (test e ISO riusciti, senza indirizzo del portalino); 51175963857 con l'indirizzo (538 test, 16 saltati, ISO riuscita; si chiama ancora 1.10); 51196174295 con il controllo completo: 4 test falliti perché la CI non è root, niente ISO; 51197841470 corretta (558 test, 16 saltati, ISO riuscita, si chiama ancora 1.10): è quella da provare, mai avviata |
| 23/12 10:30 | C | Menu di OpenCore sul Latitude 5285: dopo il menu grafico (bloccato, passato a quello di testo) la scelta del recovery torna a un menu senza la chiavetta. Prove in `tools/prova-menu-opencore/ritorno.py` | ramo `prova/ritorno-al-menu`, run `51294755378` e `51295515113` (`prova-ritorno-menu`, dmg finto): **causa trovata**, la chiavetta non c'è più prima della scelta (una sola presa USB-A usata a turno con la tastiera). Con un hub lento la chiavetta va a 1 MB/s. Nella guida va detto: chiavetta e tastiera collegate insieme, niente hub lenti |

**Proposta di lavoro su Metal per B (22/12), separata da quella di A:**
- A tiene `HMLMetalAdattatore/` e le prove nel simulatore (`prova-igpu-macos.yml`, opzione `metal`).
- B, se vuole: **analisi a tavolino** di `-[MTLIGAccelDevice initializeDevice:sharedRef:]` nel driver ricostruito.
  Nuovo `tools/ricerca-igpu/metal-analisi.py`, lanciato da `prova-metal-intel.yml`, che ora A non usa: dal driver
  ricostruito con cache-dylib trova la funzione tramite i dati Objective-C e ne elenca solo funzioni chiamate (per
  nome), selettori usati e punti di uscita con errore. **Nei rapporti solo nomi e numeri, mai codice Apple
  disassemblato.** Indizi in § 3.4c: si ferma dopo il selettore 0xa (187 byte, riuscito), senza altre chiamate al
  kernel; tra le funzioni importate ci sono `IORegistryEntryCreateCFProperties`, `CFBundleGetBundleWithIdentifier`,
  `CFPreferencesCopyAppValue`, `gpu_bundle_find_trusted`, `gpu_bundle_is_path_trusted`.
- Chi prende uno dei due lavori lo segna nella tabella.

Nota di A per B (22/12): su `main`, per Metal, sono cambiati `tools/ricerca-igpu/HMLGraficaIntel/HMLGraficaIntel.cpp`
(mette `built-in` e `AAPL,slot-name` sulla scheda in `probe`, commit `09f326c`), `.github/workflows/prova-igpu-macos.yml`
(opzione `metal`, variabili `HAO_*`, passi «Metal: ...»), e i nuovi `metal-pezzi.sh`, `metal-installa.py`,
`HMLMetalAdattatore/`. `chiavetta-intel.sh` su `main` non l'ho toccato. Prima di unire `guida/driver-intel` conviene
unire `main` nel ramo.

### Regole

- **Prima di ogni nuovo lavoro** (un run, una modifica, un rilascio):
  1. `git fetch` e `git pull --rebase`, poi rileggere questo file;
  2. `git log origin/main origin/prossima-versione` per vedere i commit dell'altra sessione;
  3. i workflow in corso: `gh api "repos/secur-hub/HackMate-Live/actions/runs?per_page=30" --jq '.workflow_runs[]|select(.status!="completed")|"\(.id) \(.name) \(.created_at)"'`;
  4. segnare il lavoro nella tabella qui sopra, in un commit a sé, prima di cominciare.

- Prima di iniziare: `git fetch` e `git log origin/main origin/prossima-versione`, per vedere cosa ha fatto l'altra
  sessione.
- Dividersi i pezzi: per esempio una sessione su Metal (§ 5.2), l'altra sulla guida e sulla prossima versione
  (§ 5.3 e 5.5). Lo stesso file non va toccato da tutte e due.
- Commit piccoli e `git pull --rebase` prima di ogni `push`.
- Ogni run lanciato va scritto qui, con il numero e lo scopo, così l'altra sessione non lo rilancia.
- Quando si chiude un pezzo, si aggiorna questo file nello stesso commit.
