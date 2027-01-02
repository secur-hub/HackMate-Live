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
  **Anche il committer conta:** `git pull --rebase` e `rebase` rifanno i commit con l'identità della config di git, non con
  quella del `-c`. Prima di lavorare, in ogni contenitore: `git config --global user.name secur-hub && git config --global
  user.email secur-hub@users.noreply.github.com`, e lo stesso con `git config` nel repo. Dopo ogni push si controlla
  `git log origin/main --format='%h %an %cn' -5`: deve comparire solo `secur-hub`.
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

**Driver Intel nella guida (22/12, unito in `prossima-versione`, d174d1f):** test su Linux e ISO riusciti (run
`51126833461`, 508 test); **mai eseguito** nel simulatore né su un PC vero.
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

macOS 27 parte sulle macchine GitHub AMD (`processore=amd`, predefinito: su una Intel il workflow si rilancia da solo,
fino a 6 volte) e, dal 23/12, anche sulle Intel (`processore=intel`: Haswell simulato con stepping 3; `cpu_qemu` per
scrivere a mano il processore, § 3.4c). Il rapporto contiene rete, stato delle uscite, GMBUS, contenuto del monitor e motore 3D.

**Spazio utente grafico e video Intel di Tahoe sotto macOS 27: inventario (A11, 23/12).** Run `51257669773`,
`51262873841`, `51267731823` (`prova-inventario-intel`, nuovo, solo a tavolino; `tools/ricerca-igpu/inventario-intel.py`):
Tahoe 26.7.3 scaricato con AGREE (Extensions, Video, alcuni framework, cryptex x86), copia `50842167900` per macOS 27.
Rapporto solo nomi e numeri.
- **Tahoe ha solo la cache `x86_64h`** (3625 immagini, nessuna cache `x86_64`); macOS 27 solo la `x86_64` (3964).
- **Chi sceglie i pezzi.** Il kext `AppleIntelKBLGraphics` (usato anche da CFL e da SKL presentato come KBL) mette
  `MetalPluginName` = `AppleIntelKBLGraphicsMTLDriver`, `IOGLBundleName` = `AppleIntelKBLGraphicsGLDriver`,
  `IODVDBundleName` = `AppleIntelKBLGraphicsVADriver`, `IOVARendererID` 17301536, `IOGVACodec`/`Scaler`/`BGRAEnc` = Gen95,
  `IOGVAHEVCDecode`/`HEVCEncode`/`XDecode` = 2, `GPURawCounterBundleName` = il driver Metal. `AppleIntelICLGraphics` uguale con
  i nomi ICL, `IOVARendererID` 17301632 e Gen11. La VAME la sceglie il VADriver: quello KBL nomina
  `AppleIntelKBLGraphicsVAME` e `AppleIntelCFLGraphicsVAME`, quello ICL `AppleIntelICLLPGraphicsVAME`.
- **In macOS 27 chi legge queste chiavi c'è ancora** (cache x86_64): `Metal` e `IOGPU` (`MetalPluginName`), `libGFXShared` di
  OpenGL (`IOGLBundleName`), `AppleGVA`, `AppleGVACore`, `AppleVA`, `AppleVPA` (`IODVDBundleName`, `IOVARendererID`),
  `VideoToolbox` e `MediaToolbox` (`IOGVACodec`). Sul disco del 27 con la parte x86_64: i plug-in `AppleGVAHEVCDecoder`,
  `AppleGVAHEVCEncoder`, `AppleGVAVPXDecoder`, `VTDecoderXPCService`, `VTEncoderXPCService`, `AppleVADriver`,
  `AppleMetalOpenGLRenderer`.

| Pezzo di Tahoe 26.7.3 | Eseguibile | Architettura | Serve per | Per macOS 27 |
| --- | --- | --- | --- | --- |
| `AppleIntelKBLGraphicsMTLDriver` (KBL, CFL, SKL) | solo cache x86_64h | x86_64h | Metal | taglio con hao (già in `metal-pezzi.sh`) |
| `AppleIntelICLGraphicsMTLDriver` | solo cache x86_64h | x86_64h | Metal ICL | taglio con hao (8,5 MB, ricostruibile) |
| `AppleIntelKBLGraphicsGLDriver` | solo cache x86_64h | x86_64h | OpenGL | taglio con hao (15,6 MB, ricostruibile, nessuna classe Objective-C) |
| `AppleIntelICLGraphicsGLDriver` | solo cache x86_64h | x86_64h | OpenGL ICL | taglio con hao (15,7 MB, ricostruibile) |
| `libigdmd.dylib` (una copia in ognuno dei 4 pacchetti GL/MTL) | disco | x86_64 | GL e Metal | copiare |
| `AppleIntelGraphicsShared`: `libigc`, `libISAProfilerDyn` | disco | x86_64 | compilatore degli shader | copiare |
| `AppleIntelGraphicsShared`: `libMTLIGCCompilerPlugin` | disco | **x86_64h** | compilatore Metal | sottotipo 8 → 3 e firma ad hoc (`metal-plugin-generico.sh`, già) |
| `AppleIntelKBLGraphicsVADriver`, `AppleIntelICLGraphicsVADriver` | disco | x86_64 | decodifica video (VideoToolbox, AppleGVA) | copiare |
| `AppleIntelKBLGraphicsVAME`, `AppleIntelCFLGraphicsVAME`, `AppleIntelICLLPGraphicsVAME` | disco | x86_64 | codifica video | copiare |

- **Dipendenze:** tutte (IOAccelerator, IOSurface, IOKit, CoreFoundation, Foundation, ApplicationServices, Metal,
  MetalPerformanceShaders, GPURawCounter, CFNetwork, OpenGL con `libGLImage`, `libGLProgrammability`, `libCoreVMClient`,
  `libGPUSupportMercury`, e libc++, libobjc, libSystem) sono nella cache x86_64 di macOS 27, con **0 simboli mancanti** su
  tutti i pezzi (controllati i simboli legati per nome: funzioni, dati, classi; non i metodi Objective-C, per cui nel driver
  Metal ne mancano 12, § 3.4). **Nella catena non c'è nessun'altra libreria x86_64h**: l'unica resta il plugin del compilatore.
  I driver GL nominano anche `libCLVMIGCPlugin.dylib` (OpenCL): non è in nessuna delle due cache, serve solo a OpenCL.
- VAME nomina i servizi `AppleIntelMEClientController` e `AppleIntelMEVA` (la ME): nessun kext con questi nomi c'è né in
  Tahoe né in macOS 27, quindi non sono necessari nemmeno in Tahoe (dedotto, da vedere nella prova).
- I pezzi su disco sono firmati da Apple: quelli di `AppleIntelGraphicsShared` si caricano già così nelle prove Metal, quindi
  per i pacchetti video e per `libigdmd` dovrebbe bastare copiarli.
- **Per AMD (§ 5 punto 6.4):** in Tahoe i `AMDRadeonX{4000,5000,6000}GLDriver` sono su disco **solo x86_64h** (sottotipo da
  cambiare, come il plugin Intel); i driver Metal X5000/X6000, `AMDRadeonVADriver` e `VADriver2`, `AMDShared`,
  `AMDRadeonX{5000,6000}Shared` e gli `ATIRadeonX*SCLib` dei GL stanno solo nella cache x86_64h (taglio con hao).
- **Strada alternativa per OpenGL:** `AppleMetalOpenGLRenderer.bundle` (OpenGL sopra Metal, quello dei Mac Apple Silicon e
  della macchina virtuale paravirt) è nel disco di macOS 27 con la parte x86_64 e il suo `libGLDPlugin32023` è nella cache
  x86_64. Con `IOGLBundleName` = `AppleMetalOpenGLRenderer` sull'acceleratore Intel, OpenGL passerebbe dal Metal Intel senza
  driver GL di Tahoe. Non provato: serve Metal completo, e che il renderer accetti un dispositivo non Apple.

**Proposta (A11, non implementata: i file Metal e `prova-igpu-macos.yml` li tiene A10):**
1. **Prima il video, decodifica:** costa meno di tutto, niente hao e niente sottotipo. Copiare in
   `/System/Library/Extensions` (come `metal-installa.py`, con `apfs-edit put`) `AppleIntelKBLGraphicsVADriver.bundle` e la
   VAME del modello (NUC8 cfl: `AppleIntelCFLGraphicsVAME`; skl e kbl: `AppleIntelKBLGraphicsVAME`). Script nuovo
   `video-pezzi.sh`, oppure un'opzione `video=si` nel workflow, da concordare con chi lo tiene.
2. **Poi OpenGL:** taglio di `AppleIntelKBLGraphicsGLDriver` con hao (`cache_dylib.py extract`, come il driver Metal),
   firma ad hoc con m27aot, togliere `_CodeSignature`, con il suo `libigdmd.dylib`. Nessun adattatore noto: il driver GL non
   ha classi Objective-C e i suoi simboli ci sono tutti. In alternativa (o in confronto) `AppleMetalOpenGLRenderer`, quando
   Metal è completo.
3. **Metal** resta com'è (driver tagliato, plugin corretto, adattatore). **ICL** con gli stessi passi e i nomi ICL quando ci
   sarà un modello ICL nel simulatore (oggi no).
4. **Verifica nel simulatore:** un programma di prova x86_64 nostro (C, compilato su Linux con clang, lld e stub `.tbd`
   come `HMLMetalAdattatore`), lanciato da un servizio di launchd come in `prova-sottotipo-cpu`, che scrive sulla console:
   - `dlopen` di ogni pezzo installato, con `dlerror` (architettura e dipendenze);
   - OpenGL: `CGLQueryRendererInfo` (ID del renderer, accelerato sì/no), `CGLChoosePixelFormat` con
     `kCGLPFAAccelerated`, contesto, `glGetString(GL_RENDERER)` e `GL_VERSION`, `glClear` e `glFinish`;
   - video: `VTIsHardwareDecodeSupported` per H.264 e HEVC, `VTDecompressionSession` con
     `RequireHardwareAcceleratedVideoDecoder` su un fotogramma H.264 piccolo (fatto con x264 su Linux, dentro il programma),
     `VTCopyVideoEncoderList` e `VTCompressionSession` con `RequireHardwareAcceleratedVideoEncoder`.
   Il simulatore ha gli anelli `vcs`, `vcs2` e `vecs`: con `traccia=gt` si vedrebbe se arriva lavoro al motore video. I
   fotogrammi decodificati veri si vedranno solo su un PC vero.

**Video Intel di Tahoe sotto macOS 27 nel simulatore (A12, 23/12; passo 1 della proposta di A11).** Nuovi
`tools/ricerca-igpu/video-pezzi.sh`, `tools/ricerca-igpu/HMLProvaVideo/` e `.github/workflows/prova-video-intel.yml`
(NUC8 `cfl`, copia `50842167900`, input `video`, `servizi`, `firma`, `vame`, `traccia`, `processore`).
- `video-pezzi.sh` estrae da Tahoe 26.7.3 (solo la parte system) `AppleIntelKBLGraphicsVADriver.bundle` (26,4 MB) e la VAME del
  modello (cfl: `AppleIntelCFLGraphicsVAME`), già `x86_64` (sottotipo 3), versione 24.5.9, e li copia **così come sono, firme
  di Apple comprese**; il workflow li scrive nel disco con `apfs-edit` (una transazione, root:wheel). In Tahoe ci sono anche
  `AppleIntelICLGraphicsVADriver`, `AppleIntelICLLPGraphicsVAME`, `AppleIntelKBLGraphicsVAME`.
- `HMLProvaVideo` (C, clang + lld su Linux, solo uno stub di libSystem: i framework li prende con `dlopen`/`dlsym`), lanciato
  da `org.hackmate.provavideo` (LaunchDaemon) dopo 75 s; un processo per passo (limite 90 s), due giri. Dati di prova: tre
  fotogrammi 640x480 H.264 e HEVC fatti con ffmpeg (`genera-dati.py`, immagine «testsrc») e la somma della luminanza del primo
  per riconoscere una decodifica vera. `HMLVideoSonda.dylib` (con `DYLD_INSERT_LIBRARIES`): os_log con i valori, `dlopen`,
  `IOServiceOpen`, `IOConnectCallMethod`, proprietà del registro lette, `sysctlbyname`. Righe `HMLVIDEO[...]` e `HMLSONDA[...]`.
- **Esiti** (run `51272758272` `video=no`, `51272803035` `video=si`, AMD; `51282745721` `video=si` con la sonda, Intel Haswell;
  `51282611030` uguale su AMD: **panic del framebuffer** `setPowerState 2 -> 1` prima dei passi, quello già visto da A5):
  - l'acceleratore `IntelAccelerator` ha le chiavi giuste: `IODVDBundleName` = `AppleIntelKBLGraphicsVADriver`, `IOVARendererID`
    17301536, `IOGVACodec`/`Scaler`/`BGRAEnc` = Gen95, `IOGVAHEVCDecode`/`HEVCEncode`/`XDecode` = 2; `hw.model` = `Anathema1,1`;
  - `dlopen` riuscito di AppleGVA, AppleGVACore, AppleVA, AppleVPA, **del VADriver e della VAME di Tahoe** (nessun errore di dyld);
  - `VTIsHardwareDecodeSupported` = **1** per H.264 e HEVC, **anche senza i pacchetti** (lo decide dalle chiavi `IOGVA*`);
  - decodifica con `RequireHardwareAcceleratedVideoDecoder`: H.264 **-12906** (kVTCouldNotFindVideoDecoderErr), HEVC **stato 1**,
    uguale con e senza i pacchetti; senza obbligo VideoToolbox sceglie il software e i fotogrammi sono **uguali a ffmpeg**;
  - codifica con `RequireHardwareAcceleratedVideoEncoder`: H.264 -12903 sempre; **HEVC: senza pacchetti -12903, con i pacchetti
    la sessione nasce** (`UsingHardwareAcceleratedVideoEncoder` = true, codificatore `hevc.gva`) ma ogni fotogramma dà **-12912**
    (kVTVideoEncoderMalfunctionErr): la VAME/VADriver di Tahoe viene usata;
  - la sonda mostra che **creazione e decodifica avvengono nei servizi XPC** (`com.apple.coremedia.videodecoder` =
    VTDecoderXPCService, `com.apple.coremedia.videoencoder` = VTEncoderXPCService): nel nostro processo solo la lettura delle chiavi
    `IOGVACodec`, `IOGVAHEVCDecode`/`Encode` (c'è) e `IOAVDHEVCDecodeCapabilities`/`IOAVEHEVCEncode` (manca, sono di Apple Silicon).
    Nella codifica HEVC il servizio **si chiude e riparte** (`XPC_ERROR_CONNECTION_INTERRUPTED`, pid nuovo 2 volte);
  - **nel simulatore nessun lavoro sugli anelli video**: `vcs`, `vcs2`, `vecs` 0/0 per tutta la prova (il driver li inizializza:
    registri a 0x12000 e 0x1a000 scritti all'avvio), solo `rcs` 3 contesti/60 comandi.
- **Dentro i servizi XPC** (run `51292476058`, `servizi=si`, Intel Haswell; il nostro `HMLLanciatoreVideo` al posto di
  VTDecoderXPCService e VTEncoderXPCService, originali accanto come `.originale`, sonda dentro, `anx_dyld_flags=255`, come
  `metal=si-servizio`): 20 avvii dei servizi, tutti con la sonda. In ogni servizio, prima di scegliere il decodificatore
  H.264 o il codificatore, **AppleGVA legge `hw.model` (= `Anathema1,1`) e cerca `board-id` nel piano IOService dalla radice
  (ricorsivo): non c'è**; subito dopo la sessione si chiude con -12906 (H.264) senza aprire nessun servizio dell'acceleratore
  e senza caricare il VADriver. In `IODeviceTree:/`: `model` = `Anathema1,1`, `compatible` = `ACPI`, nessun `board-id`.
  **Ipotesi forte: AppleGVA sceglie l'hardware secondo il modello del Mac** (come sui Mac veri, dove le funzioni video
  dipendono dal board-id). Per HEVC il plug-in `AppleGVAHEVCDecoder` si carica (`GVACODEC_VTDecoder_CreateInstance`
  trovato) e `IOGVAHEVCDecodeCapabilities` c'è sul dispositivo PCI; le righe della nostra sessione HEVC nei servizi sono
  andate perse (console piena: ora la sonda nei servizi scrive senza i messaggi di debug).
- **Con l'identità di un Mac il decodificatore hardware nasce** (run `51306869330`, `23e69f6`, AMD,
  `finto=MacBookPro15,2:Mac-827FB448E656EC26`, il MacBook Pro 13" 2018 che ha proprio la Iris Plus 655; la sonda dà quel modello
  in `hw.model`/`hw.product` e quel `board-id` quando AppleGVA lo cerca, **solo** nel nostro programma e nei due servizi):
  - decodifica con `RequireHardwareAcceleratedVideoDecoder`: **H.264 e HEVC stato 0**, `UsingHardwareAcceleratedVideoDecoder` =
    **true**, 3 fotogrammi su 3 restituiti con stato 0 (640x480 `420v`, IOSurface); anche senza obbligo VideoToolbox ora sceglie
    l'hardware. **I fotogrammi sono tutti a zero** (somma della luminanza 0, attesa 38648002): il simulatore riceve il lavoro ma
    non esegue i comandi video (MFX), come previsto;
  - **lavoro vero sul motore video**: `vcs` da 0/0 a **312 contesti / 8432 comandi** in 20 minuti (e `rcs` 64/4076); `vcs2` e
    `vecs` sempre 0/0;
  - codifica H.264 con `RequireHardwareAcceleratedVideoEncoder`: **sessione nata** (hardware = true), fotogrammi 0 e 1
    accettati (stato 0, info 0x1 = asincrono), poi si ferma al terzo (il passo resta in attesa); HEVC: sessione nata, ogni
    fotogramma -12912 o -900 come prima;
  - nessun panic, nessun crash oltre a `mds`.
- **Conclusione:** i pacchetti video di Tahoe (`AppleIntelKBLGraphicsVADriver` e `AppleIntelCFLGraphicsVAME`, firme di Apple
  così come sono) funzionano sotto macOS 27 fino al motore video della GPU. **Quello che manca è l'identità della macchina:**
  AppleGVA abilita l'hardware video solo per un Mac conosciuto (`hw.model` e/o `board-id`), e Anathema dà `Anathema1,1` senza
  `board-id`.
- **Prossimi passi (proposta):**
  1. capire se basta il `board-id` (una run con `finto=Anathema1,1:Mac-827FB448E656EC26`) o serve anche `hw.model`;
  2. per la live: mettere il `board-id` (ed eventualmente il modello) di un Mac con la stessa grafica nel registro, non con la sonda:
     nel device tree del caricatore di Anathema oppure con `HMLGraficaIntel` come proprietà di `IOPlatformExpertDevice` (AppleGVA lo
     cerca ricorsivo dalla radice del piano IOService). NUC8 Iris Plus 655: `MacBookPro15,2` / `Mac-827FB448E656EC26`; per la HD
     620 e la HD 530 (driver KBL) un Mac Kaby Lake, da scegliere. Attenzione: il board-id cambia anche altre scelte di macOS
     (risparmio energetico, Wi-Fi, aggiornamenti), da provare prima nel simulatore;
  3. simulatore (D, `hml-igd.c`): eseguire o almeno registrare i comandi MFX sull'anello `vcs` (oggi il contesto finisce e i
     fotogrammi restano a zero) e vedere perché la codifica H.264 si ferma al terzo fotogramma;
  4. la prova vera dei fotogrammi decodificati solo su un PC vero.
- File: `tools/ricerca-igpu/video-pezzi.sh`, `tools/ricerca-igpu/HMLProvaVideo/` (`provavideo.c`, `sonda.c`, `lanciatore.c`,
  `genera-dati.py`, `dati.h`, `build.sh`, `stub/`), `.github/workflows/prova-video-intel.yml`. Commit `03c3130`, `95aaa31`,
  `a53db09`, `23e69f6`.

**A21: identità di un Mac per tutto il sistema e codifica H.264 ferma al terzo fotogramma (23/12; seguito di A12).**
Studio del codice di Anathema a `9a5310c` (beta1; uguale in `8083935` installer-v0.1.0 e nel `main` ufficiale `90cae81`),
non copiato nel repo, e prove `prova-video-intel` sul ramo `prova/a21`.
- **Da dove viene l'identità sotto Anathema:**
  - `hw.model` e `hw.product`: li dà il driver della piattaforma, `AnathemaPlatform::getModelName`
    (`tools/m27/kext/AnathemaACPIPlatform/platform.cpp`), con la scritta fissa «Anathema1,1»; `hw.machine` è `getMachineName`
    («x86_64»). Il kernel li chiede ogni volta che si legge il sysctl;
  - la radice del device tree, che è lo stesso oggetto di `IOPlatformExpertDevice` nel piano IOService, la costruisce il
    caricatore (`crates/anathema-xboot/src/dt.rs`, `build_device_tree_with_display_props`): `compatible` = «ACPI» (il driver
    della piattaforma si aggancia lì, `IONameMatch` ACPI), `model` = «Anathema1,1»; in `/efi/platform` ci sono solo
    `FSBFrequency` e `system-id`, e `system-id` (con `/options/platform-uuid`) sono 16 byte casuali presi a ogni avvio
    (`main.rs`, `device_tree`): l'UUID della macchina cambia a ogni avvio, problema già scritto in `PROGRESS.md` di Anathema;
  - `board-id`, numero di serie, dati SMBIOS: **nessuno li pubblica**. Su un Mac Intel lo faceva AppleSMBIOS, che macOS 27 non
    ha più per x86, e Anathema ha tolto tutti i 9 kext di piattaforma di Tahoe (`tools/m27/r273/NO_TAHOE.md`, § 2b). La tabella
    SMBIOS del firmware la legge solo il caricatore (`hwdump`, identificatori della macchina), non la passa a macOS;
  - la NVRAM (`nvram.cpp`, `AnathemaNVRAM`) vive solo in memoria: non resta fra un avvio e l'altro, quindi non va bene per una
    scelta come questa. Gli argomenti di avvio invece sì: sono in `\anathema\xargs.txt` sulla chiavetta.
- **Proposta per B: `tools/ricerca-igpu/anathema-identita.patch`** (circa 30 righe, solo `platform.cpp`). Con gli argomenti di
  avvio `anacpi_model=MODELLO` e `anacpi_board=BOARD-ID` (stesso stile di `anacpi_events`) il driver della piattaforma, all'avvio,
  mette `model` e `board-id` su `IOPlatformExpertDevice` (dati con lo zero finale, come su un Mac) e `getModelName` risponde con
  il modello scelto; senza i due argomenti non cambia niente. Si applica uguale a `9a5310c`, `8083935` e al `main` ufficiale.
  Nelle prove la applica `chiavetta-intel.sh` quando gli argomenti di avvio in più (`HML_XARGS`, l'input `argomenti`) la chiedono,
  quindi vale anche in `prova-igpu-macos` (A20). Una strada più lunga sarebbe un file `\anathema\xidentita` letto dal
  caricatore (come `xigpu`) che scrive `model` e `board-id` nella radice del device tree: servirebbe comunque cambiare
  `getModelName`, quindi non conviene. Numero di serie e UUID non servono ad AppleGVA.
- **Esiti dell'identità** (tabella sotto):
  - `51358060355` (`anacpi_model=MacBookPro15,2 anacpi_board=Mac-827FB448E656EC26`): sulla console «AnathemaACPI: identity
    model MacBookPro15,2, board-id Mac-827FB448E656EC26»; il programma di prova (sonda senza identità finta) legge `hw.model` e
    `hw.product` = MacBookPro15,2, in `IODeviceTree:/` `board-id` e `model` nuovi, `compatible` ancora ACPI. **Decodifica
    H.264 e HEVC con l'hardware obbligatorio: stato 0, `UsingHardwareAcceleratedVideoDecoder` = true, con l'identità che viene
    dal sistema** (fotogrammi a zero come in A12: il simulatore non esegue i comandi MFX; il software resta uguale a ffmpeg);
  - `51360036910` (solo `anacpi_board`, `hw.model` resta Anathema1,1): uguale. **Per AppleGVA basta il `board-id`**
    (risposta alla domanda 1 di A12). Per la live si può quindi lasciare `hw.model` = Anathema1,1 e dare solo il `board-id`
    di un Mac con la stessa grafica: meno effetti su altri programmi (CoreDisplay legge `hw.model` in `machine_is_hidpi`);
  - WindowServer con l'identità per tutto il sistema (`51380773811`, `metal=no` come sempre in questa prova, schermo letto come
    numeri ogni minuto): **lo schermo si accende (100% di punti) e cambia 9 volte in 12 minuti, nessun crash di WindowServer**
    (solo `mds`, problema noto). Concorda con A20: senza Metal l'identità non ferma WindowServer. Con Metal è da provare (A20).
- **Codifica H.264: perché si ferma.** Nuove parti per le prove (attive solo con l'input `pile`): la sonda scrive le pile dei
  thread di `VTEncoderXPCService` e dei passi «cod» a tempi dati, le chiamate a IOKit ancora in corso, le varianti
  `IOConnectCallStruct/Scalar/Async` (prima non si vedevano) e chi le chiama; i passi `hwrt` (tempo reale, nessun riordino,
  `MaxFrameDelayCount` 0, `CompleteFrames` dopo ogni fotogramma) e `hw6n` (6 fotogrammi, un'immagine nuova per ognuno); la
  traccia `gt-comandi` (gt-debug del simulatore) con il riassunto dei comandi per contesto (`HMLProvaVideo/riassumi-vcs.py`).
  - Il programma è fermo in `VTCompressionSessionEncodeFrame` → `RemoteVideoEncoder_EncodeFrameCommon` →
    `xpc_connection_send_message_with_reply_sync`: aspetta il servizio. Nel servizio il thread di codifica è in
    `GVAVideoEncoder_EncodeFrame` → AppleGVA → `AppleIntelKBLGraphicsVADriver` → `IOAccelContextSubmitDataBuffers` →
    `IOConnectCallStructMethod` selettore 2 del contesto di tipo 257 (il motore `vcs`), fermo nel kernel da 10-14 s;
  - prima di fermarsi il servizio fa **314 volte** la stessa coppia: invio sul contesto 257 e `IOAccelContextFinishFenceEvent`
    (selettore scalare 5): ogni lavoro sul `vcs` finisce (un contesto, 314 esecuzioni: sono i «312 contesti vcs» di A12, non la
    decodifica, che ne fa circa 12), ma il driver lo ripete;
  - **perché al terzo fotogramma:** con il riordino dei fotogrammi (predefinito) il codificatore comincia a lavorare solo quando ne
    ha tre; con `hwrt` (`51369789639`) si ferma già sul primo, dentro `CompleteFrames`. Con un'immagine nuova per ogni
    fotogramma (`hw6n`, `51360036910`) si ferma uguale al terzo: non è l'immagine riusata;
  - **cosa c'è nei comandi** (`51369789639`): sul `vcs` lo stato MFX completo per H.264 (`MFX_PIPE_MODE_SELECT`, stati di
    superficie e indirizzi, `MFX_AVC_IMG_STATE`, `QM`/`FQM`, `DIRECTMODE`, `SLICE_STATE`, `MFX_INSERT_OBJECT` per le intestazioni),
    poi un batch di secondo livello (GGTT 0x4012f000) **tutto a zero**: lì ci dovrebbero essere i comandi PAK di ogni macroblocco.
    Sul `rcs` il contesto del codificatore (`51380773811`) ha `PIPELINE_SELECT` media, `MEDIA_VFE_STATE`, `MEDIA_CURBE_LOAD`,
    `MEDIA_INTERFACE_DESCRIPTOR_LOAD`, `MEDIA_OBJECT_WALKER` e un `MI_SEMAPHORE_WAIT`: è il kernel di stima del moto (VME) che sui
    Gen9 produce i dati del PAK. **Il simulatore non esegue i kernel della GPU, quindi il PAK lavora su un batch vuoto**, nessun
    registro di stato MFC viene scritto e il driver riprova;
  - poi in tutte le prove con la codifica: **panic «EL[0] was invalidated!!» @IGHardwareCommandStreamer.cpp:64** (driver Intel,
    nell'interruzione del motore, compito `VTEncoderXPCService`), dopo circa 300 invii di fila sul `vcs`; in `51360036910` la
    macchina si spegne senza messaggio durante il secondo passo di codifica. In A12 (`51306869330`, simulatore di allora) non
    c'era il panic;
  - **conclusione: limite del simulatore, non un'attesa di AppleGVA o VideoToolbox.** Nota per D (non ho toccato `hml-igd.c`):
    (a) il panic EL[0] con molti invii di fila sullo stesso contesto del `vcs` (stato delle execlist/CSB), da guardare perché
    ferma tutto il sistema (A13 l'aveva visto una volta con Metal); (b) un fotogramma codificato vero vorrebbe i kernel VME sul
    `rcs`: fuori portata del simulatore, si vedrà solo su un PC vero. `riassumi-vcs.py igd.log rcs|vcs` fa il riassunto.

| Run (ramo `prova/a21`, AMD) | Prova | Esito |
|---|---|---|
| `51358060355` | `anacpi_model` + `anacpi_board`, `pile=40 75` | identità dal sistema; decodifica hardware H.264 e HEVC nata; codifica `hw` ferma al terzo fotogramma, pile; panic EL[0] a 11 min |
| `51358099363` (rilancio di `51358075305`, macchina Intel) | identità finta della sonda (`finto`), `pile=40 75` | stessa codifica (156 invii nel pezzo di rapporto), panic EL[0] a 7 min |
| `51360036910` | solo `anacpi_board` | decodifica hardware nata (basta il `board-id`); `hw` e `hw6n` fermi al terzo fotogramma; macchina spenta a 10 min |
| `51369789639` (rilanci di `51369705866`, `51369745513`) | identità, `pile=20 35`, `traccia=gt-comandi`, `hwrt` per primo | `hwrt` fermo al primo fotogramma; 314 invii + attese; batch PAK a zero; panic EL[0] a 8 min |
| `51373797040` (rilancio di `51373771656`) | `pile=senzacod` | non partita: la copia personale non si è scaricata (tre tentativi) |
| `51380773811` | identità, `pile=codtardi`, `traccia=gt-comandi` | schermo 100%, cambiato 9 volte, nessun crash di WindowServer; codifica nel giro 2: comandi media sul `rcs`; panic EL[0] a 12 min |

- **Prossimi passi:** B decide se prendere la patch (e se la live mette solo `anacpi_board` in `xargs.txt` per i modelli Intel con
  il driver video: MacBookPro15,2/`Mac-827FB448E656EC26` per la Iris Plus 655; per HD 620/HD 530 un Mac Kaby Lake da scegliere);
  A20 prova la stessa identità con Metal; D guarda il panic EL[0]; la decodifica vera dei fotogrammi solo su un PC vero.
- File: `tools/ricerca-igpu/anathema-identita.patch`, `tools/ricerca-igpu/chiavetta-intel.sh`, `tools/ricerca-igpu/video-pezzi.sh`,
  `tools/ricerca-igpu/HMLProvaVideo/` (`sonda.c`, `provavideo.c`, `riassumi-vcs.py`, `stub/`), `.github/workflows/prova-video-intel.yml`
  (input `pile`, traccia `gt-comandi`, schermo come numeri). Senza l'input `pile` la prova fa i passi di sempre.

**A20: l'identità di un Mac non ferma WindowServer; schermo e video hardware insieme (23/12; seguito di A12 e A16).** Ramo
`prova/a20` (e `prova/a20-metal` = lavoro + motore 3D di D, per Metal; nessuno dei due va in `main`), prove `prova-video-intel`
su AMD, NUC8 `cfl`, `video=si`, `servizi=si`.
- **Strumenti nuovi (solo prove):** in `prova-video-intel.yml` l'input `windowserver` (`sonda`: `HMLVideoSonda.dylib` anche in
  WindowServer, con `HML_SONDA=3` scrive solo l'identità chiesta, con il chiamante, e le chiamate ai client del framebuffer:
  selettore, argomenti, risposta, durata, e una riga «INIZIO» prima di ogni cambio di modo; `finto`: in più la stessa identità di
  `finto` anche in WindowServer, cioè un Mac finto per WindowServer, programma e servizi video), `metal=si-ca-occlusione` (pezzi
  Metal e adattatore come `prova-igpu-macos` `metal=si-ca hml_ca=OCCLUSION_CULLING`; l'identità a WindowServer la dà allora
  l'adattatore), `traccia=tutto`, la copia dello schermo ogni minuto (il simulatore scrive quanti punti sono accesi; l'immagine
  resta nella macchina della prova) e nel rapporto monitor, uscite, messaggi `[IGFB]`/AGDP. La sonda finge ora anche
  `sysctl` CTL_HW/HW_MODEL e il `model` di `IOPlatformExpertDevice`; in `finto` MODELLO o BOARD-ID «-» = quella parte resta vera.
  `HMLProvaVideo` tiene lo schermo acceso con un'asserzione di IOPM (sotto, il panic).
- **Risultato: con l'identità di un Mac WindowServer disegna e la decodifica hardware è accettata, anche insieme.** In tutte le
  prove WindowServer fa gli stessi quattro cambi di modo del framebuffer (selettore 4: modo 0x80001000 = 1920x1080 a profondità
  1, poi modo 0 a 1, poi 0x80001000 a 0 due volte), ognuno 3,3-4,1 s dentro il kernel, e arriva allo stato `wsrv` 1, **uguale
  senza identità** (`51358145233`), con MacBookPro15,2, con Macmini8,1, con il solo `board-id` e con l'identità di sistema di A21.
  Il monitor finto: **100% di punti accesi dal 3°-5° minuto** e contenuto che cambia (`51371772877`, `51378529329`). Video:
  sessioni H.264 e HEVC con l'hardware obbligatorio nate, `UsingHardwareAcceleratedVideoDecoder` = true, lavoro sul `vcs` (fino a
  314 contesti / 8484 comandi; fotogrammi a zero come in A12, il simulatore non esegue MFX).
- **Chi chiede l'identità in WindowServer** (con il chiamante, sonda): CoreDisplay `VorpalBlade` e `DefaultWhitePointMode`
  (`board-id`), `machine_is_hidpi` (`hw.model`; con MacBookPro15,2 due letture, +0x3c e +0x86, con Macmini8,1 una), IOPresentment
  `ioPresentmentValidatePlatformID` e CoreDisplay `IODisplayCreateInfoDictionary` (`board-id`), `WSGLAssignUnitNumbers` (`model`
  della piattaforma), `isSkylakeMux` (`board-id`), `isSkylakeMacBook` e `isMacPro7` (sysctl HW_MODEL), e AppleGVACore dentro
  WindowServer (`hw.model`, `board-id`). Nessuna di queste cambia il modo scelto qui (monitor esterno 1920x1080).
- **Perché A16 vedeva WindowServer fermo (`51322092755`):** dalla sua traccia, il processo fermo nel selettore 4 è un **secondo
  WindowServer** (2 aperture del framebuffer, tempi «a 0 s», selettore 4 «in corso»), nato dopo che il primo (3 aperture, i suoi 4
  cambi di modo finiti, poi migliaia di chiamate al cursore) se n'era andato: è lo stesso blocco del framebuffer che si vede dopo
  ogni crash di WindowServer senza identità (A16 `51310121715`, `51314329592`, e A4). Quella prova era `si-ca` con `hml_ca=nessuna`,
  la configurazione che va in crash in `prepare_layers_roi`; perché lì il primo WindowServer sia finito senza una riga di crash non
  l'ho visto. Con Metal e la sola `CA_DISABLE_OCCLUSION_CULLING` (`51373942943`) e MacBookPro15,2: un solo WindowServer, nessun
  crash, 4 cambi di modo finiti, schermo 100%, decodifica hardware accettata (vcs 281/8036). Quindi **la causa del blocco non è
  l'identità** ma il framebuffer che non si riprende quando il primo WindowServer muore (da guardare con D).
- **Lato kernel:** AppleGraphicsDevicePolicy e AppleGraphicsControl **non sono nella collezione dei driver** (0 righe nel registro
  di kcbuild) e il driver dice «[AGDC] AGDC not registered. Unmanaged display»: le regole per `board-id` di AGDP sotto Anathema non
  ci sono. Con l'identità di A21, che mette `board-id` e `model` nel registro del kernel (`51378529329`, «AnathemaACPI: identity model
  MacBookPro15,2»), il framebuffer si comporta uguale: WindowServer legge MacBookPro15,2 dal sistema, schermo 100%, video hardware.
- **Altro visto (non spiegato):** in `51358130056` (solo `board-id` finto) e in `51373942943` WindowServer chiama il cursore
  (selettori 0xc/0xd) migliaia di volte; in `51358139499` e `51378529329` (stessa identità) no: non dipende dall'identità in modo
  fisso. In `51358130056` lo schermo si è spento per inattività a 11 min (`wsrv` 4) e il kernel è andato in **panic
  «AppleIntelFramebuffer::setPowerState(2 -> 1) timed out after 45609 ms»** (lo stesso di A12 `51282611030`): è il simulatore
  (per D); dalla prova successiva l'asserzione di IOPM del programma di prova lo evita.

| Run | Prova | WindowServer e schermo | Video hardware |
|---|---|---|---|
| `51358139499` (rilancio di `51358098939`) | `metal=no`, MacBookPro15,2 finto in WindowServer, programma e servizi, `traccia=tutto` | 4 cambi di modo finiti (3,6-4,1 s), un solo WindowServer; schermo non misurato | sì, vcs 312/8432 |
| `51358177916` (rilanci di `51358113073`, `51358140357`) | `metal=no`, Macmini8,1 (`Mac-7BA5B2DFE22DDD8C`) finto ovunque | uguale | sì, H.264 e HEVC |
| `51358130056` | `metal=no`, solo `board-id` MacBookPro15,2 finto | uguale; cursore 3500 chiamate; panic `setPowerState 2 -> 1` a 12 min | non provato (programma partito tardi) |
| `51358145233` | controllo: sonda in WindowServer senza identità, MacBookPro15,2 solo nel video | 4 cambi di modo come sopra | sì, vcs 312/8432 |
| `51371772877` (rilancio di `51371729039`) | `metal=no`, Macmini8,1 ovunque, copia dello schermo | **schermo 100% poi 99%, cambiato 18 volte** | **sì**, vcs 314/8484 |
| `51378529329` | `metal=no`, **identità di sistema di A21** (`anacpi_model=MacBookPro15,2 anacpi_board=Mac-827FB448E656EC26`), sonda solo per guardare | **schermo 100%/99%, cambia**, nessun crash | **sì**, decodifica e codifica nate, vcs 307/8302 |
| `51373942943` (`prova/a20-metal`) | `metal=si-ca-occlusione`, MacBookPro15,2 (adattatore in WindowServer, sonda nel video) | un solo WindowServer, nessun crash, **schermo 100%** | **sì**, vcs 281/8036 |
| `51371750636`, `51378315189` | Metal con Macmini8,1 | non partite: copia non scaricata (tre tentativi); la seconda annullata da me | - |

- **Prossimi passi:** (1) per la live (B, con A21): l'identità di sistema di A21 regge anche lo schermo; con MacBookPro15,2 il
  modo scelto non cambia nel simulatore, ma su un portatile con pannello interno (Latitude) `machine_is_hidpi` potrebbe scegliere
  altro: da provare sul PC; A21 propone il solo `anacpi_board` (meno effetti), che in WindowServer ho provato solo con la sonda
  (`51358130056`, schermo non misurato); (2) Metal con l'identità di sistema (non provato: qui l'identità a WindowServer veniva
  dall'adattatore); (3) D: il framebuffer che resta fermo nel selettore 4 quando un secondo WindowServer riparte, il panic
  `setPowerState 2 -> 1` allo spegnimento dello schermo, i 3-4 s di ogni cambio di modo.
- File (solo sul ramo `prova/a20`): `tools/ricerca-igpu/HMLProvaVideo/sonda.c`, `provavideo.c`, `stub/libSystem.B.tbd`,
  `stub/IOKit.tbd`, `.github/workflows/prova-video-intel.yml`. Commit `fc05d2a`, `bda8f79`, `39b02ad`, `7d0a97b` (più `15e5861`,
  `main` nel ramo; `94d4046` su `prova/a20-metal`). Attenzione: A21 ha cambiato gli stessi file sul ramo `prova/a21`; se si
  uniscono, `sonda.c` e il workflow vanno messi insieme a mano.

**OpenGL accelerato Intel di Tahoe sotto macOS 27 nel simulatore (A15, 23/12; passo 2 della proposta di A11).** Nuovi
`tools/ricerca-igpu/gl-pezzi.sh`, `tools/ricerca-igpu/HMLProvaGL/` e `.github/workflows/prova-gl-intel.yml` (NUC8 `cfl` o
`skl`, copia `50842167900`, AMD `EPYC-Rome`; input `gl` no/si, `metal` no/si-con-fix65/diagnosi, `traccia`, `processore`).
- `gl-pezzi.sh` taglia `AppleIntelKBLGraphicsGLDriver` dalla cache x86_64h di Tahoe 26.7.3 con `cache_dylib.py extract` di hao
  (stessa rev e stesse impronte di `metal-pezzi.sh`), lo rimette nel suo pacchetto (Info.plist, `libigdmd.dylib` x86_64 già su
  disco), toglie `_CodeSignature` e lo firma ad hoc con m27aot (`com.apple.driver.AppleIntelKBLGraphicsGLDriver`). Il taglio
  esce **già con sottotipo 3 (x86_64)**: la correzione 8 → 3 non serve (resta nello script come controllo). Eseguibile 15,7 MB,
  lega per nome IOAccelerator (17), IOSurface, IOKit, CoreFoundation, Foundation, ApplicationServices, `libGPUSupportMercury`
  (41), `libGLImage`, `libGLProgrammability`, `libCoreVMClient`, libc++ e libSystem. Con sé mette `AppleIntelGraphicsShared`
  (plugin degli shader portato a x86_64 da `metal-plugin-generico.sh`): nelle prove `libigc` **non viene caricato** dal driver GL
  (gli shader GLSL li compila il driver stesso), quindi per OpenGL probabilmente non serve (`HML_GL_CONDIVISI=no`, non provato). Il workflow scrive tutto con `apfs-edit` (una
  transazione, root:wheel); con `metal` diverso da `no` mette anche i pezzi Metal con `metal-pezzi.sh` e `metal-installa.py`.
- `HMLProvaGL` (C, clang + lld su Linux, solo stub di libSystem: OpenGL, CoreGraphics, CoreFoundation e IOKit con
  `dlopen`/`dlsym`), lanciato da `org.hackmate.provagl` (LaunchDaemon) dopo 90 s; un processo per passo (limite 75 s), due giri.
  Passi: chiavi dell'acceleratore, `dlopen` dei pezzi, `CGLQueryRendererInfo`, schermo principale (CoreGraphics), sette
  contesti (`sw` = renderer software 0x20400; `core-acc`/`legacy-acc` = `kCGLPFAAccelerated` + `kCGLPFANoRecovery`, profilo 4.1
  o legacy; le stesse con `kCGLPFAAllowOfflineRenderers`; `core-offline` senza obbligo; `acc-id` per ID del renderer) con
  `glGetString`, FBO 64x64 RGBA8, `glClear`, un triangolo (shader GLSL 4.10 o glBegin), `glFinish`, `glReadPixels` di due punti,
  20 fotogrammi. `HMLGLSonda.dylib` (copia della sonda di A12 con `IOConnectCallStruct/ScalarMethod`, servizi XPC cercati e
  millisecondi). Righe `HMLGL[...]` e `HMLGLSONDA[...]`.

| Run | Prova | Esito |
| --- | --- | --- |
| `51303004497` | `gl=no` (controllo) | un solo renderer, **0x1020400 «Apple Software Renderer»**; `kCGLPFAAccelerated` → 10002 (invalid pixel format); il software disegna giusto (punti uguali a quelli attesi) |
| `51303074293` | `gl=si`, cfl | **due renderer: 0x1024506 accelerato** (VRAM 1536 MB, texture 3070 MB, OpenGL 4, calcolo 1) e il software. Tutti e sei i formati accelerati scelti, **contesti creati**: `GL_VENDOR` «Intel Inc.», `GL_RENDERER` **«Intel(R) Iris(TM) Plus Graphics 655»**, `GL_VERSION` **4.1 INTEL-24.5.9** (core, GLSL 4.10, 45 estensioni) e 2.1 INTEL-24.5.9 (legacy); FBO completo, shader compilati e collegati, nessun errore GL, `glFinish` torna (12-156 ms; 20 fotogrammi 160-1370 ms); motore 3D del simulatore **rcs 376 contesti / 15996 comandi** (con `gl=no`: 3/60) |
| `51314528402` | `gl=si`, cfl, sonda con i tempi | uguale; i 10 s di `CGLCreateContext` sono **nel kernel**: la prima chiamata del client GL (`IntelAccelerator` tipo 1, selettore 2, 136 byte) dura ~10,1 s, le altre pochi ms |
| `51314544441` | `gl=si`, `skl` (HD 530 come 5912) | uguale: renderer **0x1024501**, `GL_RENDERER` «KBL Graphics», 4.1 INTEL-24.5.9, contesti creati, rcs 377/15984 |
| `51314584702` | `gl=si`, `metal=si-con-fix65` | **ogni passo CGL si ferma** (75 s, anche `renderer` e `sw`), subito dopo la risposta di tccd, prima di `launchservicesd` e `CARenderServer`: il processo resta ad aspettare WindowServer (SkyLight), che qui compone con Metal. Non è il driver GL |
| `51326392226` | `gl=si`, `metal=diagnosi` (WindowServer con il dispositivo Metal ma con fix39 e fix65) | **tutti i passi finiti, uscita 0** (letta da A): renderer 0x1024506 accelerato, contesti core e legacy, anche fuori schermo, «Intel(R) Iris(TM) Plus Graphics 655», 4.1 INTEL-24.5.9; il renderer software dà i punti attesi, quello Intel 0 0 0 0 come prima (il simulatore non disegna il 3D). WindowServer crea le sue pipeline Metal (disegno 8, calcolo 1), nessun panic. Quindi il dispositivo Metal acceso non disturba OpenGL: il blocco di `si-con-fix65` viene dalla **composizione Metal** di WindowServer (§ 3.4c) |

- Che cosa fa il driver nel kernel (sonda, tutte le chiamate kr 0): client `IntelAccelerator` tipo 5 (dispositivo: selettori 9
  rifiutato come in Metal, 2, 0, 7, 10, 11, 23, poi 12 a decine), tipo 6 (memoria condivisa: 9, poi 0 con 3784 byte, 258, 2,
  1), **tipo 1 (contesto GL: 2 a ogni invio, 512, 259, 0, 256, 513)**. Il processo cerca `com.apple.CARenderServer` e
  `com.apple.cvmsServ` (si collega); `com.apple.analyticsd` non c'è (xpc_error=3, innocuo). Nessun crash, nessun messaggio del
  kernel su IOGL o sui contesti, nessun panic, nessun errore di dyld.
- **I punti letti sono 0 0 0 0** con il renderer Intel (il software dà i valori giusti): atteso, il simulatore finge i comandi
  del motore 3D e non disegna. Se il disegno è giusto si vedrà solo su un PC vero.
- **Risposta alla domanda: sì.** macOS 27 vede il renderer OpenGL accelerato Intel e crea contesti core 4.1 e legacy con il
  driver GL di Tahoe ricostruito dalla cache, senza adattatori (nessuna classe Objective-C, nessun simbolo mancante) e senza
  `anx_dyld_flags`: basta il pacchetto nel disco. L'alternativa `AppleMetalOpenGLRenderer` per ora non serve (resta come
  riserva; il suo `dlopen` riesce).

Prossimi passi (A15):
- **per la live/guida:** aggiungere a «Driver Intel» la copia di `AppleIntelKBLGraphicsGLDriver` ricostruito (come `gl-pezzi.sh`);
  costa un taglio con hao e una firma ad hoc. Da decidere con chi tiene `hmlanathema.py`;
- **per D (simulatore):** la prima chiamata di invio di ogni contesto GL resta ~10 s nel kernel (probabile attesa del driver
  su qualcosa che il motore finto non scrive: da vedere con `traccia=gt` quali registri o indirizzi il kernel legge in quei 10 s);
- **con WindowServer su Metal** (`si-con-fix65`) i programmi che usano CGL restano fermi alla connessione con WindowServer: da
  ripetere quando la composizione Metal sarà sistemata (§ 3.4c); intanto `diagnosi` (riga sopra) dice se basta il dispositivo
  Metal acceso;
- ICL: stessi passi con `AppleIntelICLGraphicsGLDriver` (c'è nella cache) quando ci sarà un modello ICL nel simulatore.

**A19: OpenGL nella guida (23/12, ramo `guida/opengl-intel` da `prossima-versione`, non unito: va dentro dopo la v1.11).**
Il passo «Driver Intel» della live ora ha una parte facoltativa, l'OpenGL accelerato. Dopo la scelta dei driver (schermo,
o schermo e rete) la guida chiede «OpenGL accelerato Intel?» con l'avviso che è sperimentale e provato solo nel
simulatore; con «Sì» l'AGREE copre anche la licenza di Tahoe. Vale per tutti i piani di `hwprobe/igpu.py` (NUC8 cfl,
Skylake e Kaby Lake da fisso e portatili come skl), perché il driver GL è quello dell'acceleratore `AppleIntelKBLGraphics`,
lo stesso per tutti. Il driver GL non è un kext e non va nel caricatore: va nel volume di macOS 27, quindi la live lo
prepara durante «Driver Intel» e lo copia nel disco a ogni «Installa su un disco».
- `tools/ricerca-igpu/opengl-intel.sh` (nuovo, copiato nella ISO con `anathema-media-x86.patch` da
  `scripts/03-configure-autostart.sh`). `prepara`: Anathema alla versione della live con la correzione per la parte
  `cryptex-x86`, anathema-media e m27aot, indirizzo di Tahoe 25G342 con `fetch_apple.py`, estrazione a pezzi
  (1,64 GB scaricati, la cache x86 occupa 6 GB nell'area per pochi minuti), taglio con hao alla stessa revisione e con le
  stesse impronte di `gl-pezzi.sh`, controllo che il taglio sia **identico a quello provato da A15** (impronta prima
  della firma), sottotipo, `_CodeSignature` tolta, firma ad hoc con l'identità del pacchetto. Il risultato appare tutto
  insieme in `/work/m27/gl` (radice con Info.plist, l'eseguibile e `libigdmd.dylib`, più l'anathema-media da usare
  dopo). `installa DISCO`: trova il volume M27 modificabile e ci scrive il pacchetto con apfs-edit in una sola
  transazione, root:wheel, poi controlla. Senza `AppleIntelGraphicsShared`: nella prova i contesti si creano lo stesso,
  quindi la domanda lasciata aperta da A15 ha risposta (non serve).
- `costruisci-in-alpine.sh`: `intel` con `HML_GL=1` fa il passo `intel-opengl` dopo `intel-driver`; se non riesce i
  driver nel caricatore restano e `intel.txt` dice `opengl=0`. `scrivi` dopo il caricatore fa `usb-opengl` se
  `intel.txt` dice `opengl=1`; se non riesce macOS 27 parte lo stesso, senza. `importa` e la costruzione completa
  cancellano anche `m27/gl`. `hmlanathema.py`: `intel_plan()` con `opengl` (se la live ha lo script),
  `start_intel(..., opengl=True)` passa `HML_GL=1` e chiede 10 GB liberi in più (22 in tutto), `remove_intel()` toglie
  anche l'OpenGL preparato. `guide.py`: la domanda, la riga «OpenGL accelerato pronto» nello stato, gli avvisi se
  `intel-opengl` o `usb-opengl` non riescono, i nomi dei passi. Documenti: `come-usare.md`/`how-to-use.md` (paragrafo
  nuovo), `limitazioni.md`/`limitations.md` (una riga). Test nuovi in `tests/test_hmlanathema.py` (fase `intel` con e
  senza OpenGL, `installa` con un anathema-media finto, script) e `tests/test_guide.py` (domanda, licenza, stato): 570
  test, tutti passati.
- Prova della strada intera: `.github/workflows/prova-opengl-live.yml` (nuovo). Prende la cartella `anathema/` fatta
  con le stesse righe della ISO, la versione di Anathema da `hmlanathema.py`, la copia `51178794578`, e usa solo gli
  script della live: `importa risultato`, `intel` con le variabili di `start_intel` e `HML_GL=1`, `scrivi` su un disco a
  blocchi (loop). Solo dopo, per la prova, aggiunge `HMLProvaGL` (preso da main) e il suo servizio.

| Run | Prova | Esito |
| --- | --- | --- |
| `51361978146` | cfl, AMD | **strada della live riuscita**: `intel-driver` 5 min, `intel-opengl` 10 min, taglio uguale a quello provato, `usb-opengl` OK (58 parole di apfs-edit). In macOS 27: renderer **0x1024506 accelerato**, contesti core, legacy e fuori schermo creati, «Intel(R) Iris(TM) Plus Graphics 655», **4.1 INTEL-24.5.9** e 2.1, FBO completo, `glFinish` torna. Segnata «failure» solo perché il controllo finale cercava le righe senza il numero del processo (corretto in `402c5a5`) |
| `51374803706` | skl (HD 530 come 5912), AMD, terzo tentativo dopo due macchine Intel | **riuscita**: `intel-driver` 4 min, `intel-opengl` 13 min, taglio uguale, `usb-opengl` OK; renderer **0x1024501 accelerato**, «KBL Graphics», 4.1 INTEL-24.5.9, contesti creati. Nessun crash, nessun panic in tutte e due |
| `51361984958`, `51378202197` | build-iso sul ramo | riuscite (test e ISO) |

Che cosa resta: provarlo su un PC vero (nel simulatore il motore 3D non disegna, quindi se il disegno è giusto si vedrà
solo lì); i portatili Skylake e Kaby Lake non sono mai stati provati nemmeno per i driver; la prima chiamata di ogni
contesto GL resta ~10 s nel kernel, come per A15 (cosa del simulatore). Sulla chiavetta completa non c'è spazio, come per
i driver. Il ramo va unito in `prossima-versione` dopo la v1.11: tocca `guide.py`, `hmlanathema.py` e
`costruisci-in-alpine.sh` (di B e C) in punti piccoli e separati; `chiavetta-intel.sh` non cambia.

**A23: risoluzioni alte (24/12, ramo `prova/a23` da `prova/schermo-metal`, proposta per D, non unita).** Il simulatore
ha un'opzione nuova, spenta se non la si chiede: `monitor-4k=on` (cfl e skl). Il monitor finto diventa un HDMI 2.0 da
3840x2160: preferito a 60 Hz (594 MHz), poi a 30 Hz (297 MHz) e 1920x1080, con il blocco HDMI Forum a 600 MHz. L'LSPCON in
PCON dichiara nel DPCD la porta HDMI a 600 MHz: senza, i915 la tiene a 300 MHz e sceglie i 30 Hz anche sul NUC8. A ogni
cambiamento il simulatore scrive una riga «modo» (misure, frequenza dei punti presa dalle DPLL o da LINK_M/N, CDCLK,
collegamento DisplayPort) e il vblank segue il modo. Il monitor resta nero, con il motivo, se la frequenza dei punti supera
il CDCLK, se il collegamento DisplayPort non basta, o se l'HDMI diretta della HD 530 o l'LSPCON in LS passano i 300 MHz.
Un'altra opzione, `cdclk-firmware=450|540|675`, sceglie il CDCLK che lascia la ROM (prima era sempre 450). In
`prova-igpu-macos.yml` c'è l'input `monitor` (`1920x1080`, `4k`, `4k-cdclk675`); in `prova-simulatore-linux.yml` quattro
prove 4K in più, solo sul ramo.

Con Linux (i915) il NUC8 accende 3840x2160 a 60 Hz via LSPCON (DisplayPort 5,4 Gbit/s su 4 corsie, CDCLK portato a 675
MHz). La HD 530 accende i 30 Hz in HDMI: i 60 Hz li scarta perché passano i 300 MHz. Va così con e senza ROM. Le prove
di prima, senza l'opzione, danno gli stessi fatti di main.

Con macOS 27 il driver di Apple sceglie da solo il modo giusto rispetto all'hardware, ma **non alza il CDCLK**: tiene
quello che trova. Con il CDCLK a 450 MHz lasciato dal firmware, il driver CFL scrive «Pixel clock (594000000) is greater
than max supported CD clock (450000000)» e accende i 30 Hz, sempre in DisplayPort a 5,4 Gbit/s su 4 corsie. Con il
firmware che lascia 675 MHz accende i 60 Hz (594 MHz). La HD 530 (driver KBL) va a 30 Hz in HDMI a 297 MHz, come
l'hardware permette. In tutte le prove lo schermo è pieno e cambia, e non c'è nessun panic. Con Metal (`si-iop`) la
scrivania la compone `CompositorMetal` anche a 4K: circa 13.600-13.700 command buffer in 22 minuti, nessun errore,
circa 21.000 cambi di immagine. Lo schermo resta allo 0% come a 1080p, perché la scheda finta non disegna il 3D.
`metal=live` non l'ho provato.

| Run | Prova | Esito |
| --- | --- | --- |
| `51454753512`, `51476861244` | Linux, tutte le prove | uguali a main; cfl 4K a 60 Hz, skl 4K a 30 Hz |
| `51454757803` | cfl, `4k`, senza Metal | 3840x2160 a 30 Hz (CDCLK 450), schermo pieno, 25 min, nessun panic |
| `51454789642` | skl, `4k`, senza Metal | 3840x2160 a 30 Hz HDMI 297 MHz, nessun panic |
| `51465165575` | cfl, `4k-cdclk675`, senza Metal | **3840x2160 a 60 Hz**, 594 MHz, CDCLK 675, nessun panic |
| `51465176779` | cfl, `4k-cdclk675`, `si-iop` | 4K a 60 Hz, `CompositorMetal`, 13.720 command buffer senza errori, nessun panic |
| `51465191439` | skl, `4k`, `si-iop` | 4K a 30 Hz, `CompositorMetal`, 13.593 command buffer senza errori, nessun panic |

Limiti per la live e per i PC veri:
- Il CDCLK lo decide il BIOS. Un NUC8 con un monitor 4K a 60 Hz avrà i 60 Hz sotto macOS 27 solo se il BIOS lascia il
  CDCLK ad almeno 594 MHz. Non sappiamo che cosa fa il BIOS vero del NUC8: serve leggere il registro 0x46000 (CDCLK_CTL)
  sul PC vero. Altrimenti il driver scende ai 30 Hz, se il monitor li offre.
- La HD 530 e le altre uscite HDMI dirette di Skylake e Kaby Lake arrivano a 4K solo a 30 Hz (300 MHz).
- Memoria: a 4K l'immagine dello schermo è di 31,6 MiB (3840 x 2160 x 4 byte) e il driver la mette all'indirizzo 0 della
  GGTT, dove il firmware ha la memoria riservata. Con 64 MB ci sta. Con i 32 MB di certi Dell non ci starebbe se
  restasse lì; non ho verificato se il driver rimappa quelle pagine. Lo schermo esterno del Latitude è di A24.
- Prima della prova a 4K, il driver CFL scrive «TRANS_LINKN1 is zero when attempting to gather TimingInfo»: il
  firmware ha acceso l'uscita in HDMI (LSPCON in LS) e il driver la legge come DisplayPort. Succede anche a 1080p e non
  ferma niente.

Non provati: l'USB-C, i 4K a 60 Hz in YCbCr 4:2:0, i 10 bit, due monitor, `cdclk-firmware=540` con macOS, `metal=live`.

**A26: 4K a 60 Hz, seguito (24/12, ramo `prova/a26` da `prova/a23`, con dentro `prova/a24`; proposta, non unita).** A23
aveva visto che il driver dello schermo di Apple non alza il CDCLK e tiene quello lasciato dal firmware: con 450 MHz un
monitor 4K va a 30 Hz. Ora lo alza il nostro `HMLGraficaIntel`, prima che parta il driver di Apple, solo se lo si chiede.

- **`HMLGraficaIntel`, argomento di avvio `hml-cdclk=1` (o `675`; `540` per 540 MHz), spento se manca.** Stessa
  sequenza di Linux (i915, `skl_set_cdclk`, valida per Skylake, Kaby Lake e Coffee Lake): richiesta al pcode
  (`SKL_PCODE_CDCLK_CONTROL` = 7, «prepara» = 3, mailbox 0x138124/0x138128) finché risponde «pronto», `CDCLK_CTL`
  (0x46000) con l'override del divisore (Display WA #1183), frequenza e decimale nuovi, override tolto, poi al pcode il
  livello di tensione (3 sopra 540 MHz). La VCO di DPLL0 (`DPLL_CTRL1` 0x6C058) non cambia: con 8100 MHz si arriva a
  675, con 8640 a 617,14 (bastano tutte e due per i 594 MHz del 4K a 60 Hz). Se DPLL0 è spenta (`LCPLL1_CTL` 0x46010) o
  il CDCLK è già alto non fa niente. **Attenzione:** lo cambia con lo schermo del firmware acceso. Intel chiede le pipe
  spente durante il cambio (i915 le spegne); nel simulatore l'immagine continua, sul PC vero potrebbe esserci un attimo di
  nero o di peggio: va provato sapendo che basta togliere l'argomento.
- **Simulatore** (`monitor-4k=on`): racconta ogni cambio del CDCLK («pcode: pronto», «CDCLK: da ... a ... kHz»,
  «pcode: livello di tensione N») e avvisa con «ERRORE» se manca la richiesta al pcode o la tensione è bassa. Il registro
  e il pcode si comportano come prima. Con Linux la sequenza di i915 si legge uguale a quella del nostro driver (run
  `51547482239`, cfl, skl, kbl uguali a main). Curiosità: con la ROM anche i915 cambia il CDCLK quando, per il simulatore,
  la pipe A è ancora accesa.
- **macOS 27, NUC8 (cfl), firmware a 450 MHz con `hml-cdclk=1`: 3840x2160 a 60 Hz** (594 MHz, DisplayPort 5,4 Gbit/s x4
  verso l'LSPCON), schermo pieno, nessun panic, sparito il messaggio «Pixel clock ... is greater than max supported CD
  clock». Due prove: `51547460046` e `51558231170`.
- **Argomento spento: niente cambia.** Con il firmware a 540 MHz e senza argomento il driver fa solo l'LSPCON, il CDCLK
  resta 540 e Apple scrive «Pixel clock (594000000) is greater than max supported CD clock (540000000)»: **4K a 30 Hz,
  confermato** che 540 non basta (`51547471192`).
- **Dove sta l'immagine 4K** (opzione nuova del simulatore `superficie=on`, spenta se non la si chiede). Senza Metal
  l'immagine 3840x2160 (tessere X, 32.400 KiB) sta tutta nella memoria riservata, da +0 a +31,6 MiB (`51558231170`).
  Con Metal (`si-iop` o `live`) all'inizio è lì, poi WindowServer usa immagini nella RAM.
- **4K con 32 MB sul KBL portatile (Latitude, 8086:5916).** Per provarlo ho unito `prova/a24` (monitor esterno sulla USB-C,
  `esterno=B|C`) e con `kbl` `monitor-4k=on` ora vale per il monitor esterno (EDID 4K dichiarata DisplayPort). Prove con
  Metal `si-iop` (senza Metal il piano dell'esterno resta spento, è il lavoro di A27) e `hml-cdclk=1` (il firmware del
  simulatore lascia 337,5 MHz: alzato a 675):
  - **64 MB, driver così com'è: monitor esterno a 3840x2160 a 60 Hz**, immagine nella RAM (`51559888433`);
  - **32 MB con la correzione di D (`32-corretta`): il monitor esterno si accende, ma a 1920x1080** (`51548205726`), con
    l'immagine nella RAM. Nessun panic, pannello acceso. Il resto è uguale: con 32 MB macOS scarta i modi 4K. Ipotesi, non
    dimostrata: il driver o IOFramebuffer limitano i modi alla memoria per lo schermo calcolata dalla memoria riservata
    (con la correzione chiede 19 MB e fbmem resta 0). Senza Metal un'immagine 4K da 31,6 MiB non starebbe comunque nei 32 MB.
    **Per D:** capire quale numero limita i modi (fbmem? la memoria riservata meno quella chiesta?).
  - In tutte e due «FB1: The color mode = 0x100 is not RGB for DP», senza effetti visibili.
- **4K con la live Metal (`metal=live`): 4K a 30 Hz** (CDCLK 450), nessun panic (`51558183239`). La live prende
  `HMLGraficaIntel` dal ramo `guida/metal-intel`, che non ha ancora `hml-cdclk`: l'argomento c'era ma non è servito.
  **Per C:** per i 60 Hz nella live serve il driver nuovo (passa da `scripts/03-configure-autostart.sh`) e `hml-cdclk=1`
  negli argomenti, almeno quando c'è un monitor 4K e il CDCLK del BIOS è sotto 594 MHz.
- **Lettura sul PC vero, `tools/ricerca-igpu/pc-vero-cdclk.sh`** (proposta per C, non è nella live e non tocca `hwprobe`):
  da root nella live, in sola lettura, scrive solo numeri: `CDCLK_CTL` dalla BAR0 (`resource0`), VCO e stato di DPLL0,
  pipe accese con le misure, memoria riservata da GGC e BDSM (e da `/proc/iomem`), e `i915_cdclk_info` se c'è. Se i915 è
  caricato il registro dice la frequenza che usa i915 adesso, non per forza quella del BIOS (i915 la cambia quando un modo
  ne chiede di più): per quella del BIOS, avviare con `modprobe.blacklist=i915`.

| Run | Prova | Esito |
| --- | --- | --- |
| `51547482239` | Linux, tutte le prove (prima dell'unione con A24) | uguali a main; si legge la sequenza del CDCLK di i915 |
| `51547460046` | cfl, `4k`, firmware 450, `hml-cdclk=1` | **4K a 60 Hz**, CDCLK alzato a 675 prima del driver, nessun panic |
| `51547471192` | cfl, `4k-cdclk540`, senza argomento | 4K a 30 Hz (540 non basta), il driver non tocca il CDCLK |
| `51548205726` | kbl, 32 MB corretti, esterno B 4K, `si-iop`, `hml-cdclk=1` | esterno a **1920x1080**, immagini nella RAM, nessun panic |
| `51558183239` (dopo `51558163458`, macchina Intel) | cfl, `4k`, `metal=live`, `hml-cdclk=1` | 4K a 30 Hz: la live ha il driver vecchio |
| `51558231170` (dopo `51558175164` e `51558202750`, Intel) | cfl, `4k`, `hml-cdclk=1`, senza Metal | 4K a 60 Hz; immagine nella memoria riservata da +0 a +31,6 MiB |
| `51559888433` | kbl, 64 MB, esterno B 4K, `si-iop`, `hml-cdclk=1` | esterno a **3840x2160 a 60 Hz**, immagini nella RAM |

**Da provare sul PC vero:** (1) `pc-vero-cdclk.sh` sul NUC8 e sul PC con la HD 530, con un monitor 4K collegato: quanto
lascia il BIOS; (2) sul NUC8 con un monitor 4K a 60 Hz, macOS 27 con e senza `hml-cdclk=1`: modo acceso, e se il cambio
con lo schermo acceso dà problemi; (3) sulla HD 530 non serve (HDMI 1.4: 30 Hz comunque); (4) sul Latitude, con 32 MB,
un monitor 4K sulla USB-C: quale modo sceglie macOS. Non provati: `hml-cdclk=540`, due monitor, un PC con la VCO a 8640.

**A29: 4K scartato con poca memoria grafica (24/12, ramo `prova/a29` da `prova/a26`; proposta, non unita).** Seguito
di A26: con 32 MB riservati e la correzione di D il monitor 4K sulla USB-C del Latitude si accendeva a 1920x1080. Domanda
del proprietario: il 4K va scartato in modo pulito, e macOS deve scegliere il modo più alto che ci sta.

- **Dove sta il controllo (analisi a tavolino in locale, driver KBL di Tahoe 25G342, con i simboli).** In
  `AppleIntelFramebuffer::ValidateSourceSize`, chiamata da `validateDetailedTiming` per ogni modo che IOFramebuffer propone
  (quelli dell'EDID). Il conto è: `((larghezza x 4 + 511) & ~511) x altezza <= stolen`, cioè un'immagine a 32 bit con le
  righe allineate a 512 byte deve stare nella memoria «stolen» di **un** framebuffer, il numero a +0x14 della voce della
  piattaforma (lo stesso che cambia `memoria-kbl.py`). Non è la memoria divisa per i framebuffer: è un tetto per ciascuno.
  La frequenza non conta (3840x2160 a 30 Hz pesa come a 60). Se non ci sta il modo è rifiutato con «Mode is unsupported
  by driver: Source size is out of bounds» (va in os_log, non sulla seriale) e **macOS non lo prova mai**. Nella stessa
  funzione ci sono anche i limiti di larghezza (4096 o 5120) e altezza (2880); dopo viene il controllo del CDCLK
  (`ValidatePixelClock`, A23).
- **Il controllo all'avvio** (`FBMemMgr_Init`, quello del panic «minStolenSize <= fStolenMemorySize»): stolen + fbmem + 1 MB
  di cursore deve stare nella memoria riservata dal BIOS meno 4 KiB (letta da GGC). Per la 0x59160000 (flag 0xB0B) la stolen
  conta una volta sola (bit 0x2: le altre immagini vanno nella RAM) e **fbmem conta solo se la compressione FBC è accesa**
  (bit 0x4, spento): per questo, con la correzione, la richiesta è 20 MB e fbmem non serve. Con 32 MB dal BIOS la stolen può
  arrivare al massimo a **30 MB**; il 4K ne vorrebbe 31,64 più 1 di cursore, 32,64: **con 32 MB il 4K non ci sta in nessun
  caso**, nemmeno cambiando i numeri.
- **Soglie:** 34 MB (driver così com'è, va solo con 64 MB): 4K sì. **19 MB (correzione di D): 3840x2160 no, a qualunque
  frequenza; 2560x1440 (14,06 MiB), 2560x1600 (15,62), 3440x1440 (18,98, appena) sì**; 2880x1800, 3200x1800 e 3840x1600 no.
  Nuovo `tools/ricerca-igpu/modi-kbl.py` (sul ramo): legge il driver, controlla che faccia proprio questo conto, scrive la
  voce e la tabella dei modi per i valori chiesti (solo numeri; senza driver fa solo il conto).
- **Simulatore** (sul ramo, spento se non lo si chiede): `monitor-1440=on`, con `monitor-4k=on` il monitor 4K offre anche
  2560x1440 a 60 Hz (241,5 MHz). In `prova-igpu-macos` il valore `monitor=4k-1440`.
- **Prove (32 MB con la correzione, monitor 4K + 1440p + 1080p sulla USB-C B): lo scarto è già pulito.** In tutte macOS
  fa **un solo cambio di modo, direttamente a 2560x1440 a 60 Hz** (mai un tentativo a 4K, mai 1080p), nessun panic,
  pannello acceso; con 64 MB, stesso monitor, va a 3840x2160 a 60 Hz. Quindi in A26 il 1080p era solo l'unico modo
  rimasto in quell'EDID. **Nessuna correzione serve.**

| Run | Prova | Esito |
| --- | --- | --- |
| `51573331552` (rilancio di `51573300443`, macchina Intel) | 32 MB corretti, `si-iop`, `hml-cdclk=1` | esterno **2560x1440 a 60 Hz**, scrivania estesa, un solo cambio di modo, nessun panic |
| `51573313426` | 32 MB corretti, `metal=no`, `hml-cdclk=1` | pipe B a **2560x1440**, piano spento come sempre senza Metal (A27); pannello 100% e vivo, nessun panic |
| `51573326430` | 32 MB corretti, `si-iop`, collegato a caldo dopo 120 s | a 216 s **2560x1440** diretto, piani riaccesi in 9 s, scrivania estesa, nessun panic |
| `51573416287` (rilancio di `51573352633`→`51573383696`) | 32 MB corretti, `si-iop`, senza `hml-cdclk` (CDCLK 337,5 MHz) | **2560x1440 a 60 Hz** lo stesso (241,5 MHz bastano), immagine 14.400 KiB nella RAM |
| `51573339352` | 64 MB, driver così com'è, `si-iop`, `hml-cdclk=1` | 3840x2160 a 60 Hz (controprova: con la memoria il 4K resta il preferito) |

**Proposta per D (non provata, facoltativa):** con 32 MB riservati si potrebbe portare la stolen fino a 24 MB (`HML_MEMORIA=24,0`,
25 MB chiesti) per avere anche 2880x1800, 3200x1800 e 3840x1600; oltre (fino a 30) non si guadagna niente di comune, e
vicino ai 32 MB c'è il dubbio della memoria che il BIOS tiene per sé in cima alla riservata (sotto Linux «usable» in
`dmesg`). Per il 4K serve comunque il BIOS a 64 MB. Il 19 di oggi va bene per i monitor fino a 2560x1600 e 3440x1440.

**Testo per la guida (proposta per C):** «Con 32 MB di memoria grafica, come sul Latitude 5285, un monitor esterno arriva al
massimo a 2560x1440 o 2560x1600 (anche 3440x1440): macOS scarta da solo i modi più grandi e accende il più alto che il
monitor offre fra quelli che ci stanno. Il 4K (3840x2160), a 30 o a 60 Hz, si ha solo con 64 MB riservati, se il BIOS lo
permette.»

**Da provare sul PC vero:** (1) un monitor 4K sulla USB-C con macOS e la correzione: modo acceso (atteso 2560x1440 se il
monitor lo offre, altrimenti 1920x1080); (2) un monitor che offra solo 4K e 1080p (atteso 1080p); (3) sotto Linux, `dmesg |
grep -i stolen` per la memoria che il BIOS tiene per sé, prima di alzare la stolen oltre 19.

**A22: audio via HDMI (23-24/12, ramo `prova/a22` da `prova/schermo-metal`, non unito).** Domanda del proprietario: con la
grafica Intel sotto macOS 27 il suono esce dalla presa HDMI (o DisplayPort) del monitor? Sui PC Intel il suono HDMI passa dal
controller audio del chipset (HDA) e da un secondo codec, quello della grafica (Intel `8086:280b` su Kaby Lake e Coffee Lake),
ma presenza del monitor e descrizione (ELD) gliele dà il driver dello schermo con i registri audio della grafica
(`AUD_PIN_ELD_CP_VLD`, `AUD_CONFIG`, buffer ELD).

- **A tavolino (KDK, solo nomi e numeri).** In macOS 27 (KDK 26C60) non ci sono AppleHDA, IOHDAFamily né AppleGFXHDA; c'è
  IOAudioFamily 800.1. Nel KDK di Tahoe 25G342 AppleHDA non c'è, ma c'è **AppleGFXHDA 550.1**, il driver di Apple per l'audio
  HDMI/DP delle grafiche dei Mac: ha personalità per i controller Intel `9DC8`/`A348` (Cannon Point, NUC8), `9D71`/`34C8`
  (Sunrise Point-LP, portatili Kaby Lake come il Latitude), `38C8` e per le AMD, e classi per i codec Intel 2805/2807/280C/280F.
  I driver dello schermo di Tahoe (CFL e KBL 24.0.5) hanno `hwEnableAudio`, `hwDisableAudio`, `hwUpdateAudioPresence`,
  `ConfigureAudio(AGDCAudioAssociate_t*)` e usano `AUD_CONFIG` (0x65000), `AUD_MISC_CTRL` (0x65010) e `AUD_PIN_ELD_CP_VLD`
  (0x650C0); il buffer ELD (0x65050, 0x650B4) non compare fra i numeri usati (la ricerca guarda solo i numeri scritti nel
  codice). Pubblicano `audio-codec-info` (codec, pipe, piedino) nell'AppleIntelFramebuffer.
- **Simulatore (proposta per D, spenta se non la si chiede).** `hml-igd,audio=on`: registri audio come la scheda vera e
  monitor finto con altoparlanti (blocco audio nell'EDID). `hml-hda.c` (nuovo): il codec HDMI finto `hml-hda-hdmi`
  (`8086:280b`, indirizzo 2, piedini 0x05-0x07 = uscite B-D) che prende presenza e ELD dalla grafica, e il controller HDA di
  QEMU con l'ID del chipset vero (`hml-hda-a170`, `-9d71`, `-9dc8`). Il suono arriva all'uscita audio di QEMU solo se la grafica
  manda immagine e audio a quel monitor, altrimenti «AUDIO MUTO: motivo». Linux 7.3 (i915 + snd_hda_intel): «Intel Kabylake
  HDMI», ELD del monitor finto valida, tono di 1000 Hz all'uscita, su skl (HDMI) e cfl (DisplayPort attraverso l'LSPCON).
  Nota: Linux 7.3 non scrive più la ELD nei registri, la passa al driver audio direttamente. Regressione: cfl, skl, kbl
  uguali al riferimento (`51456602926`; `51486258725` dopo l'ultima correzione).
- **macOS 27, che cosa succede.** I driver dello schermo di Tahoe **accendono l'audio da soli** (anche senza nessun driver audio
  di Apple): quando accendono il monitor (circa 100 s dopo l'avvio nel simulatore) scrivono «uscita audio accesa» per il
  transcoder A e `AUD_CONFIG` (N per HDMI su skl, N per DisplayPort su cfl), e pubblicano `audio-codec-info = 02 01 05`. Non
  scrivono la ELD: il codec vede il monitor ma senza nome.
- **IOAudioHDA 2.0.0 (chris1111): l'uscita HDMI c'è, ma solo se trova la grafica.** Così com'è, sotto Anathema parte prima che
  il driver dello schermo abbia finito: la grafica (`display@2`) resta «occupata» circa 96 s, e finché lo è
  `getMatchingServices` non la restituisce (XNU: solo servizi in stato «matched»). IOAudioHDA scrive «no Intel graphics
  found, no wait», legge i piedini quando la presenza non c'è ancora e non crea nessuna uscita (run `51456658442` skl,
  `51466768938` cfl). Con un dispositivo esca nel simulatore (`hml-pci-esca`, una finta grafica Intel vuota che macOS registra
  subito; solo prova) IOAudioHDA aspetta il driver dello schermo e crea **l'uscita «HDMI»** (Intel Corporation, uscita
  predefinita in Core Audio), la porta al piedino 0x05 leggendo `audio-codec-info`, e `afplay` suona: il suono arriva al
  monitor finto (run `51467055402`, skl). Lì il tono arrivava spezzato per un errore del codec finto (tre convertitori sullo
  stesso flusso se lo dividevano); la prima correzione fermava il mixer di QEMU e con lui macOS (`51477859830`, cfl).
  Corretto e controllato in locale con Linux e il flusso copiato su tre convertitori (`audio-prova`, `hml_specchio=1`): tono di
  1000 Hz pulito. **Il tono pulito sotto macOS dopo l'ultima correzione non è stato rifatto** (limite di prove).
- **AppleGFXHDA di Tahoe** si collega nella collezione di macOS 27 senza simboli in più (run `51474728042`, cfl, controller
  `9DC8`), ma all'avvio scrive «Sound assertion in AppleGFXHDAController at line 9349», il servizio di prova non parte e dopo
  12 minuti c'è un panic: `AppleIntelFramebuffer::setPowerState (2 -> 1) timed out after 46032 ms`. Le prove con IOAudioHDA,
  25 minuti ciascuna, non hanno avuto panic: la causa probabile è AppleGFXHDA, non dimostrata. Così com'è non serve.
- **Non provato:** un PC vero; 4K a 60 Hz e audio a più canali; il monitor attaccato dopo l'avvio; la sospensione; il
  DisplayPort dalla USB-C del Latitude (stessa strada del codec, uscite B/C).

| Run | Prova | Esito |
| --- | --- | --- |
| `51456602926` | Linux, regressione e audio (skl, cfl) | regressione uguale; ELD valida, tono all'uscita |
| `51456658442` | macOS skl, IOAudioHDA (dopo due macchine Intel, `51456606696` e `51456627450`) | audio acceso dallo schermo; IOAudioHDA senza uscite |
| `51466768938` | macOS cfl, IOAudioHDA, più analisi di AppleGFXHDA | come sopra; la grafica resta occupata 96 s |
| `51467055402` | macOS skl, IOAudioHDA con l'esca | uscita «HDMI» in Core Audio, afplay suona, suono al monitor (spezzato dal codec finto) |
| `51474728042` | macOS cfl, AppleGFXHDA di Tahoe | si collega; assertion e panic del driver dello schermo a 12 min |
| `51477859830` (dopo `51477835330`, Intel) | macOS cfl, IOAudioHDA con l'esca, prima correzione | uscita «HDMI» (DisplayPort), poi macOS fermo: errore del codec finto, corretto |
| `51486258725` | Linux dopo l'ultima correzione, anche `skl-specchio` (flusso su tre convertitori) | regressione uguale; tono pulito anche con tre convertitori |

Che cosa servirebbe alla live: IOAudioHDA e IOAudioFamily nella collezione (come E4, `M27_HDA` no: un solo driver per il
controller; IOAudioHDA farebbe anche l'analogico) e soprattutto **IOAudioHDA che trovi la grafica anche quando è ancora
occupata** (per esempio cercandola fra i figli del bus PCI del registro di IOKit invece che con `getMatchingServices`): è una
correzione da proporre all'autore (GPL-3.0). Sul PC vero il driver dello schermo parte più in fretta che nel simulatore, quindi
il problema potrebbe anche non presentarsi: va visto. File: `tools/simulatore-igpu/hml-hda.c`, `hml-igd-audio.h`, `hml-igd.c`
(`audio=on`), `prove/audio-prova.c`, `tools/ricerca-igpu/audio-hdmi.py`, `chiavetta-intel.sh` (`HML_AUDIO`), `prova-igpu-macos.yml`
(`audio=ioaudiohda|ioaudiohda-esca|gfxhda`), `prova-simulatore-linux.yml` (passo «Audio HDMI»).

**A25: audio HDMI, seguito (24/12, ramo `prova/a25` da `prova/a22`, non unito).** Obiettivo: IOAudioHDA che trova la
grafica Intel anche mentre il suo driver sta ancora partendo, senza il dispositivo esca, e il tono pulito sotto macOS con il
codec finto corretto.

- **La correzione di IOAudioHDA** (`tools/ricerca-igpu/ioaudiohda-grafica.patch`, su IOAudioHDA 2.0.0, commit `69160c3`,
  GPL-3.0, provenienza scritta in testa al file). Due cambiamenti piccoli in `IOAudioHDAHDMI.cpp`: la grafica Intel si cerca
  prima fra i fratelli del controller HDA sul bus PCI nel piano IOService (`getProvider()->getChildIterator`, guardando
  `vendor-id` e `class-code`, che ci sono da quando il dispositivo nasce), poi come prima con `getMatchingServices`; e finché
  la grafica è «occupata» (`getBusyState`) l'attesa del framebuffer arriva a 120 s invece di 30. Strada scelta perché è la
  più semplice: nessuna notifica da registrare e togliere, e la grafica (00:02.0) e il controller (00:1f.3, 00:1b.0) sono
  sempre sullo stesso bus.
- **Compilata dal sorgente su Linux** (`ioaudiohda-compila.sh`): clang di LLVM con le intestazioni Kernel.framework dell'SDK
  e anathema-kextld, come i kext di Anathema, con `kmod_glue.c` di Anathema al posto di libkmod. Due differenze dal clang e dal
  linker di Apple, risolte nello script: il controllo di tipo di `IODeleteData` usa un builtin che c'è solo nel clang di
  Apple (si toglie), e `os_log` in un kext vuole `__dso_handle`, che anathema-kextld non crea (i messaggi di debug di
  IOAudioFamily via os_log si tolgono; gli errori vanno comunque con IOLog). Nel workflow `audio=ioaudiohda` ora è questo;
  `audio=ioaudiohda-orig` è la release di prima. Il sorgente si scarica durante la prova, il kext non si pubblica.
- **macOS 27, senza esca, skl (HDMI)** (`51550058771`): IOAudioHDA scrive «Intel framebuffer after 8 s (graphics driver was
  still starting), reset 10 s later», crea l'uscita **«HDMI»** (Intel Corporation, uscita predefinita in Core Audio), la porta
  al piedino 0x05 leggendo `audio-codec-info` e `afplay` suona. Nel simulatore: «SUONO: uscita B, transcoder A, HDMI», nessun
  «AUDIO MUTO». Il tono arriva a **1000 Hz** (prima, con il codec finto vecchio, 9-69 Hz: spezzato); dei tre giri il primo è
  intero (3,0 s), negli altri due manca un pezzetto di circa 30 ms.
- **cfl (DisplayPort attraverso l'LSPCON)** (`51557550571`): uguale, uscita portata come DisplayPort («N per DP»), suono al
  monitor, nessun «AUDIO MUTO». Primo giro intero (3,0 s a 1000 Hz), terzo con un buco di 30 ms, il secondo perde circa 0,8 s
  in più punti.
- **cfl con Metal `si-iop` e audio insieme** (`51561408420`): stanno insieme. WindowServer usa `CompositorMetal` su tutti e due
  gli schermi, IOAudioHDA trova la grafica come sopra, nessun panic. Con il conteggio nuovo dei pezzi (`audio-hdmi.py wav`):
  l'ultimo giro è 3,0 s a 1000 Hz con un buco di 32 ms; il primo, mentre macOS sta ancora finendo di partire, ha 27 buchi
  (324 ms).
- **I buchi.** Dentro ogni pezzo la frequenza è giusta, quindi l'errore del codec finto di A22 è corretto. I buchi crescono
  con il carico della macchina virtuale (più con Metal, più nei primi giri) e il codec finto li riceve già così (conta i
  secondi ricevuti dal DMA): la spiegazione probabile è che coreaudiod, nella macchina virtuale carica, scriva in ritardo nel
  buffer e IOAudioFamily abbia già cancellato quella parte. Non dimostrato; sul PC vero non dovrebbe esserci.
- **Testo per l'autore** (in inglese, `tools/ricerca-igpu/ioaudiohda-proposta-en.md`), da aprire a mano come issue o pull
  request: **non inviato**.
- **PC vero**: `tools/ricerca-igpu/pc-vero-audio.md` dice cosa leggere dalla live Linux (codec in `/proc/asound/card*/codec#*`,
  ELD in `eld#*`, `aplay -l`, prova con `speaker-test` sull'uscita HDMI) e poi sotto macOS (`IOAudioHDAGraphicsWait`,
  `audio-codec-info`, `afplay`).
- **Non fatto:** l'analisi dell'assertion di AppleGFXHDA alla riga 9349 (facoltativa: servirebbe il binario di Apple in
  locale); un PC vero; il nome dell'uscita su DisplayPort resta «HDMI» (IOAudioHDA la nomina prima che il monitor ci sia).

| Run | Prova | Esito |
| --- | --- | --- |
| `51547648044` (dopo `51547594813` e `51547616719`, Intel) | skl, IOAudioHDA dal sorgente | non compilato: `IODeleteData` (builtin solo di Apple) |
| `51548959103` | skl, come sopra | compilato, non collegato: `__dso_handle` di os_log |
| `51550058771` | macOS skl, IOAudioHDA corretto, senza esca | grafica trovata mentre il driver parte, uscita «HDMI», afplay suona, tono a 1000 Hz (due buchi di 30 ms) |
| `51557550571` (dopo `51557519460`, Intel) | macOS cfl (DisplayPort), come sopra | uguale su DisplayPort; un giro con 0,8 s persi |
| `51561408420` (dopo `51561383360`, Intel) | macOS cfl, Metal `si-iop` e audio | insieme senza panic, `CompositorMetal`; ultimo giro 3,0 s con un buco di 32 ms |

File (ramo `prova/a25`): `tools/ricerca-igpu/ioaudiohda-grafica.patch`, `ioaudiohda-compila.sh`, `ioaudiohda-proposta-en.md`,
`pc-vero-audio.md`, `audio-hdmi.py` (conteggio dei pezzi), `LEGGIMI.md`, `.github/workflows/prova-igpu-macos.yml` (passo
«Audio: IOAudioHDA dal sorgente», `audio=ioaudiohda-orig`).

### 3.3b Driver grafici AMD di Tahoe su macOS 27: collegamento statico (`tools/ricerca-amd/`, A6, 23/12)

Stesso metodo di `kc-con-intel.sh`: `kc-con-amd.sh` costruisce la collezione dei driver di macOS 27.3 (KDK 26C60) con il
`kcbuild.py` di Anathema beta1 (`9a5310c`, lanciato senza modifiche da `kcbuild-tutti.py`, che stampa solo l'elenco
`UNRESOLVED` intero: kcbuild ne mostra 40) e un gruppo di kext AMD di Tahoe 26.7.3 (KDK 25G342). `amd-analisi.py` fa
elenco, famiglie (per numero PCI), librerie, simboli e conflitti. Workflow `prova-amd-kc.yml` (`licenze_apple=AGREE`,
`fonte=kdk|installer`), rapporto solo testo, nessun file di Apple salvato. Nessun avvio di macOS.

- **Kext AMD in Tahoe (28, plug-in compresi):** `AMDSupport`, `AMDFramebuffer`, `AMD9500Controller`, `AMD10000Controller`,
  `AMDRadeonServiceManager`; `AMDRadeonX4000` + `AMDRadeonX4000HWServices` (plug-in `AMDRadeonX4000/4100/4400/4700HWLibs`);
  `AMDRadeonX5000` + `AMDRadeonX5000HWServices` (`X5000/5100/5200/5400/5700HWLibs`); `AMDRadeonX6000`,
  `AMDRadeonX6000Framebuffer`, `AMDRadeonX6000HWServices` (`X6000/6100/6200/6300/6700/6800/6810HWLibs`). Tutti x86_64.
  Niente più `AMD7000/8000/9000Controller`: le GCN vecchie (HD 7000, R9 280/290/380, Fury) non le prende nessuno.
- **Chi prende le famiglie comuni:**
  - Polaris (RX 460/470/480/560/570/580/590: 67DF, 67EF, 67FF, 67E3, 67C0) → `AMD9500Controller` + `AMDRadeonX4000` +
    `X4000HWServices`, con `AMDSupport`. **Non presi:** 699F (RX 550 «Lexa») e 6FDF (RX 580 2048SP);
  - Vega (687F, 6863, 66AF Radeon VII, 69AF) → `AMD10000Controller` + `AMDRadeonX5000` + `X5000HWServices`, con `AMDSupport`;
  - Navi 1x (731F RX 5600/5700, 7340 RX 5500, 7360) e Navi 2x (73BF RX 6800/6900, 73A3, 73FF RX 6600, 73E3) →
    `AMDRadeonX6000` + `AMDRadeonX6000Framebuffer` + `X6000HWServices` (senza `AMDSupport`). 73AF (6900 XT XTXH) solo dal
    framebuffer; **non presi:** 73DF (RX 6700/6700 XT), 73EF (RX 6650 XT), 743F (RX 6500/6400).
- **Librerie:** tutte quelle chieste esistono in macOS 27 con versione uguale o più nuova (IOGraphicsFamily 600,
  IOAcceleratorFamily2 492, IOSurface 403.1.3, AppleGraphicsDeviceControl 8.1.12, IOACPIFamily 1.4, IOPCIFamily 2.9, kpi
  27.3.0). Nessuna dipendenza da AppleACPIPlatform.
- **Collegamento (run `51232326984` e `51233842292`, uguali): kcbuild finisce per tutti i gruppi.** Simboli aperti: la base
  (Anathema senza AMD) ha i suoi 3 di AppleMobileFileIntegrity; in più **uno solo per kext**:
  `Vega10SharedController::statusSMURunning()` (`AMD10000Controller`), `BaffinSharedController::statusSMURunning()`
  (`AMD9500Controller`) e `AMDRadeonX{4000,5000,6000}_AMDHardware::decrementInternalRefCount(unsigned)` (i tre acceleratori).
  Nessun file di Tahoe li definisce, non sono riferimenti deboli e **sono usati solo come caselle di vtable** (4, 6 e 8
  vtable negli acceleratori, 1 nei controller), mai chiamati direttamente: metodi virtuali dichiarati e mai scritti. kcbuild
  li manda alla sua funzione che restituisce 0, quindi il collegamento è di fatto completo.
- **Conflitti:** nessuno. Nessun bundle id AMD esiste già in macOS 27, nessuna classe definita due volte (tra i kext AMD o
  con il kernel e i kext di 27), l'elenco dei kext sta nello spazio di kcbuild (0x80000) anche con tutti e 28.
- **Grandezza della collezione:** base 10,1 MB; Polaris 79 MB (+66), Vega 140 MB (+124), Navi 142 MB (+126), tutti 340 MB.
  Quasi tutto sono le HWLibs (11-35 MB l'una): a ogni scheda ne serve una sola. Il caricatore di Anathema mette la
  collezione a 32 MB di memoria fisica (commento in `patches.rs`: «con GPU e Wi-Fi in più arriva a 0x42b0000»); oltre
  0x6000000 rinuncia all'area dei registri in memoria. Base fino a circa 0x29A0000, Polaris 0x6B90000, Navi 0xA720000
  (a 32 MB più la grandezza): già Polaris supera 0x6000000. Da provare con un avvio.
- **`IOUserClient::copyClientEntitlement`:** lo usano `AMDRadeonX4000`, `X5000` e `X6000`, come gli altri driver grafici che
  Anathema corregge in `gen_kext_overrides.py` (import rinominato). Per gli acceleratori AMD servirebbe la stessa correzione.
- **L'installer non serve** (`fonte=installer`, run `51231344009`): in `System/Library/Extensions` dell'installer i kext AMD
  hanno solo Info.plist, senza eseguibile (il codice sta nelle collezioni già fatte di Apple). La fonte giusta è il KDK.

**Seguito (A7, 23/12): una sola HWLibs, entitlement, avvio senza scheda AMD.**
- **Quale HWLibs** (run `51236155131` e `51238225171` di `prova-amd-kc`; `amd-hwlibs.py`, `amd-loadplugin.py`): **non dipende
  dal chip.** Ogni HWLibs si aggancia con `IOPropertyMatch {LoadPlugIn: LoadXXXX}` a `AMDRadeonX*_AMDRadeonHWServicesInterface`;
  il valore lo pubblica l'HWServices in `start` (`populateDeviceInfo`, `readProjectName`, `findPlugIn`): prima una tabella
  per le sole schede dei Mac (Polaris: numero PCI più sottosistema Apple 0x106b, per esempio 67EF/106b00c2 → Load4100,
  67DF/106b00c0 → Load4400/4700; Vega e Navi: per nome del progetto), altrimenti il valore predefinito di `getMatchProperty`:
  **Load4000, Load5000, Load6000** (Navi: `Load6000Sim` con l'argomento `-amd_simnow`). Per le schede da PC quindi:
  Polaris → `AMDRadeonX4000HWLibs` (13,6 MB), Vega → `X5000HWLibs` (35,2 MB), **Navi 10/14/21/23 → `X6000HWLibs` (27 MB),
  anche la RX 6800 XT**. Le altre 13 HWLibs sono per le schede dei Mac. Dedotto da tabelle e simboli, non visto su una
  scheda vera. I nomi dei chip dentro le HWLibs non servono a sceglierla: ognuna nomina quasi tutti i chip.
- **Grandezze con una sola HWLibs** (`kc-con-amd.sh`, `HML_HWLIBS`; base 9,6 MB): Navi 41,3 MB (fine in memoria
  0x494E040), Polaris 28,9 MB (0x3CEA040), Vega 48,7 MB (0x50AA040): **tutte sotto 0x6000000**, margine 22,7 / 35,1 /
  15,3 MB. Con tutte le HWLibs: Polaris 75,5 MB, Navi e Vega circa 135 MB, tutti 324 MB, oltre.
- **Entitlement:** `amd-entitlement.py` (stessa correzione di `gen_kext_overrides.py`) rinomina l'import in
  `OSBoolean::withBoolean`, uno per acceleratore (X4000, X5000, X6000); kcbuild lo risolve, nessun simbolo aperto in più.
  Acceso per default in `prova-amd-kc` e `prova-amd-avvio` (`entitlement`). Senza scheda nessun client lo chiama: non provato.
- **Avvio senza scheda AMD** (`prova-amd-avvio.yml` con `chiavetta-amd.sh`: passo 70 rifatto con i kext AMD come
  `chiavetta-intel.sh`; QEMU di Alpine 3.25, VGA standard, 1 processore, 8 GB, 20 minuti, copia `50842167900`, entitlement
  corretto). Lo schermo si misura ogni minuto (punti accesi e cambi), nessuna immagine salvata:

| Run | Gruppo | Collezione (stick) | Area dei registri | Esito |
| --- | --- | --- | --- | --- |
| `51236782139` | nessuno (controllo) | 10,0 MB, fine 0x2A02040 | accesa | login: schermo 100% dal 4° minuto, 18 cambi; `loginwindow` parte; crash solo `mds` (noto) |
| `51236798707` | `navi-tutte` (7 HWLibs) | 135 MB, fine 0xA77A040 | **«LOG AREA OFF»** (sfora di 71,5 MB) | **uguale al controllo**: seriale normale (2728 righe), schermo 100%, 18 cambi, nessun panic |
| `51239382492` | `navi21` (X6000HWLibs) | 41,7 MB, fine 0x49B2040 | accesa (margine 22,3 MB) | uguale al controllo, 19 cambi; su macchina Intel con EPYC simulato |
| `51239399694` | `polaris10` (X4000HWLibs, con `AMD9500Controller` e `AMDSupport`) | 29,3 MB, fine 0x3D4E040 | accesa (margine 34,7 MB) | uguale al controllo, 19 cambi; su macchina Intel con EPYC simulato |

  Risposte: **il caricatore accetta anche la collezione da 135 MB** (oltre 0x6000000 spegne solo l'area dei registri:
  niente registro del kernel in memoria, checkpoint e ganci di reset; la seriale resta) e **macOS arriva al login come senza
  kext AMD**. Senza scheda i kext AMD non partono (nessun numero PCI 1002 da prendere): la prova dice solo che collezione e
  caricatore reggono, non che i driver funzionino.
- **Codice del caricatore (Anathema beta1, sola lettura):** `crates/anathema-xboot/src/patches.rs`, `LOG_AREA_PA = 0x600_0000`
  e `LOG_PA = LOG_AREA_PA - 0x1000` (contatori di xmark); `main.rs` (circa riga 2188) calcola la fine della collezione
  (`base_va - KBASE + blob_len`, collezione a 0x2000000) e mette `log_area = ksize_end <= LOG_AREA_PA`. **Difetto:**
  `install_markers` (circa riga 2684, funzione a riga 922) riloca comunque le caselle di xmark su `LOG_PA` anche con l'area
  spenta: con una collezione oltre 0x5FFF000 i contatori scrivono dentro un kext (con tutte le HWLibs: in `X6200HWLibs`
  +0x78B000 per Navi, `X4700HWLibs` per Polaris, `X5200HWLibs` per Vega). Nella prova non ha fatto danni (HWLibs mai usata).
  **Proposta (non fatta, per B o per gli autori):** passare `log_area` a `install_markers` e saltare le caselle che
  scrivono su `LOG_PA` quando è spenta; volendo l'area anche con collezioni grandi, spostare `LOG_AREA_PA` più in alto (per
  esempio 0x1000_0000, che regge collezioni fino a 224 MB) tenendo `previous_run()` sullo stesso indirizzo. Ma più grande è
  l'area di caricamento, più memoria del firmware può coprire (il caricatore ne fa copia solo per la sospensione, `s3.rs`):
  per i PC veri la strada giusta è **una sola HWLibs** (tutti i gruppi sotto 0x6000000), che non chiede modifiche al caricatore.

**Seguito (A8, 23/12): una finta Navi 21 (1002:73BF) in QEMU, fin dove arrivano i driver.**
- **Il dispositivo:** `tools/simulatore-amd/hml-amd.c` (QEMU 11.1.4, costruito come `hml-igd` di D: `applica.sh`,
  `Dockerfile`). Solo identità di una RX 6800 XT da PC (1002:73BF, revisione C1, sottosistema Sapphire 1DA2:E438), BAR0
  «VRAM» 256 MB, BAR2 doorbell 2 MB, BAR4 I/O, BAR5 registri 1 MB, ROM con `vbios=FILE` (gestita dal dispositivo, letture
  contate), MSI. Registri: valgono l'ultimo valore scritto (0 all'inizio); fissi solo `RCC_CONFIG_MEMSIZE`=16384 (scheda
  «già avviata dal VBIOS»), bit di pronto della PSP, SMU 11 che risponde OK a ogni messaggio, firmware della SMU partito
  (SMN 0x3010024); accesso indiretto con MM_INDEX/MM_DATA, SMN con PCIE_INDEX/DATA e INDEX2/DATA2, ROM con ROM_INDEX/DATA.
  Registro a basso volume nel `qemu.log`: primi 3000 accessi, poi solo i registri nuovi, riepilogo ogni 30 s (più letti, più
  scritti, ultimi), spazio PCI con l'ora. `crea-rom.py`: ROM **scritta da zero** (0x55AA, PCIR 1002:73BF, « 761295520»,
  intestazione «ATOM», tabelle principali vuote), nessun VBIOS AMD. In `prova-amd-avvio`: `scheda=nessuna|73bf|73bf-rom`.
- **A tavolino** (`amd-funzioni.py`, input `funzioni` di `prova-amd-kc`, run `51257575420`, `51258820952`, `51263212659`,
  `51270919847`, `51272112888`): controller, acceleratore e HWServices hanno `IOPropertyMatch` `LoadController`,
  `LoadAccelerator`, `LoadHWServices`, che mette sul dispositivo PCI solo `AMDRadeonX6000_AmdGpuWrangler` (sottoclasse di
  `AppleGraphicsDeviceControl`) in `vendor_doDeviceAttribute`; la sua `probe` legge 0x2, 0x8, 0x2C, 0x2E dello spazio PCI.
  Il VBIOS il controller lo cerca in `ATY,bin_image` (`readEfiAtomBiosImage`) e nella ROM d'espansione
  (`readPciAtomBiosImage`, registro 0x30), controlla 0x55AA; poi `readFirmwareInfo`.
- **Prove** (`prova-amd-avvio`, `navi21`, 20 minuti, macchina AMD o EPYC simulato; **in tutte login come il controllo, nessun
  panic**):

| Run | Scheda | Esito |
| --- | --- | --- |
| `51248515765`, `51248770353`, `51255060283` | dietro `pcie-root-port` (senza ROM, con ROM, con ROM e `io=0x7`) | macOS **non la vede**: `AnathemaPCIRoot` pubblica solo il bus 0, nessun accesso ai registri |
| `51263091343` | bus 0 (00:05.0), BAR a 32 bit, ROM da 64 KB, `io=0x7` | Wrangler probe+start; `HWServicesNavi` start; **`X6000HWLibs` caricata e partita** (`LoadPlugIn=Load6000`, come previsto da A7); `ControllerNavi10` rifiuta («Check ID! device_id:0x73bf rev_id:0xc1»); `ControllerNavi21` start: «Could NOT Create Controller Core Services», «BIOS parser is NULL»: la ROM era a 0xA0000, sotto la memoria della VGA standard, mai letta |
| `51270804272` | come sopra, ROM gestita da `hml-amd` | uguale; conferma: nessuna lettura della ROM da macOS |
| `51270859780` | senza ROM | «[VRAM] mapMemorySpace() !!! Failed to get descriptor for ROM Base»: il BAR della ROM serve |
| `51278144175` | ROM da 256 KB (non entra più a 0xA0000), `io=0x7` | macOS **legge tutta la ROM** (64 KB, a 9,7 s), il parser nasce; nuovo fermo: «populateMemoryConfig() !!! Invalid Memory Type from VBIOS: 0» → «Could NOT Create Controller Core Services», start fallito dopo 2,5 s |

  **Acceleratore** (`AMDNavi21GraphicsAccelerator`, tutte le prove sul bus 0): si aggancia, poi «TTL Interface: Boot mode
  Normal», «[Accel] [CRITICAL] TTL::initialize() Failed! Error code: 0xe00002bc», «NULL TTL Handle», «FW Attestation Info not
  supported», «queryEngineQueueCount() for AMD_SWIP_QUEUE__VIDEO_DECODE failed». **Registri letti in tutto (29 accessi):**
  `RCC_CONFIG_MEMSIZE` 0x378C e vicini (0x34C4, 0x379C, 0x37A0), la zona MP0 0x5818C-0x58270 (messaggi della PSP, C2PMSG
  67-124, tutti 0), con PCIE_INDEX/PCIE_DATA gli indirizzi SMN 0x3810568, 0x3B30608, 0x3B3060C (tutti 0). Nessun messaggio
  alla SMU, nessuna scrittura nei doorbell, nessuna scrittura nei registri oltre PCIE_INDEX.
- **Primo blocco:** il controller vuole un VBIOS con le tabelle vere (prima: il tipo di memoria, `vram_info`/`umc_info`,
  GDDR6); l'acceleratore si ferma in `TTL::initialize` (HWLibs) con i registri della PSP e del firmware a 0. Una ROM finta
  con tabelle inventate porterebbe un passo più in là (tabella della memoria, poi `firmwareinfo`, oggetti dello schermo,
  PowerPlay di SMU 11), ma il lavoro vero lo dice solo un VBIOS vero.

**Seguito (A14, 23/12): `TTL::initialize` dell'acceleratore, PSP del simulatore, tabelle della ROM.**
- **Che cos'è il TTL** (`amd-funzioni.py` con i filtri nuovi `nomi:` e `testo:`, run `51286515956`, `51288132912`,
  `51289667102`, `51290921589` di `prova-amd-kc`, solo nomi e numeri): l'acceleratore
  (`AMDRadeonX6000_AMDRTHardware::initializeTtl`) chiama nella `X6000HWLibs` `AmdTtlServices::initialize(...)` (legge gli
  argomenti di avvio: «normal»/«safe», da qui «Boot mode Normal»), poi `createPciDeviceCache` e `AmdTtlServices::initialize()`:
  servizi del sistema (COS, memoria GMM, interruzioni ICM, PRM), poi `_ttl_initialize` = `_ttlIsSupportedDevice`,
  `_ttl_sw_init` (per ogni blocco del chip le sue informazioni di «discovery», poi `IpiSwInit`, `TlsSwInit`) e
  `_ttl_hw_init` (`TlsHwInit`: avvio blocco per blocco, prima la **PSP**). `ttlStatusToIoReturn` trasforma qualunque errore
  in 0xe00002bc (`kIOReturnError`): il numero non dice quale passo. **I firmware stanno dentro la HWLibs**
  (`_psp_sos_bin_navi21`, `_psp_sys_drv_bin_navi21`, `_psp_key_database_bin_navi21`, `_psp_tos_spl_bin_navi21`, messi in un
  `AMDFirmwareDirectory` da `populateFirmwareDirectory`): non serve nessun file in più.
- **Cosa aspetta dalla PSP** (MP0 11.0; numeri di registro come li passa la HWLibs a `psp_cgs_read/write_register`, uguali
  ad amdgpu `psp_v11_0`; C2PMSG_n = registro 0x40 + n, byte 0x58000 + 4 × registro):
  `psp_bootloader_is_sos_running_11_0` legge **C2PMSG_81 (0x91, byte 0x58244)**: se non è 0 il sistema sicuro (sOS) è già
  partito e i passi del bootloader si saltano; altrimenti `psp_hardware_initialization` carica in ordine chiave (keydb,
  comando 0x80000), sysdrv (0x10000), SPL (0x10000000) e sOS (0x20000): per ognuno aspetta (fino a 5000) il bit 31 di
  **C2PMSG_35 (0x63, byte 0x5818C)**, scrive l'indirizzo in C2PMSG_36 (0x64) e il comando in C2PMSG_35, poi per il sOS
  aspetta C2PMSG_81; legge anche C2PMSG_58/59 (0x7a/0x7b) e C2PMSG_100 (0xa4). Poi l'**anello** (`psp_ring_create_11_0`):
  indirizzo e grandezza in C2PMSG_69/70/71 (0x85-0x87), comando in C2PMSG_64 (0x80), attesa del bit 31 di C2PMSG_64; poi
  i comandi veri (TMR, firmware degli altri blocchi, ASD, DTM, ...) passano dall'anello: puntatore in C2PMSG_67 e risposta
  scritta dalla PSP **in memoria** (frame da 64 byte, «fence» e stato nel buffer del comando).
- **Difetto del simulatore trovato e corretto:** `hml-amd.c` rispondeva «pronto» a 0x5810C/0x58180/0x581C4, cioè 0x80
  byte prima dei registri veri. Nelle prove di A8 il driver leggeva C2PMSG_35 = 0 e C2PMSG_81 = 0 (bootloader non pronto,
  sOS fermo) e si fermava subito, senza nessuna scrittura (29 accessi in tutto). Ora C2PMSG_35 = 0x80000000, C2PMSG_64 =
  0x80000000 (stato 0) e C2PMSG_81 = 1 stanno ai byte 0x5818C, 0x58200 e 0x58244, e `hml-amd` scrive nel `qemu.log` ogni
  comando della PSP («hml-amd: PSP ...»: C2PMSG_35, C2PMSG_64, C2PMSG_67 con indirizzo e grandezza dell'anello).
- **Basta rispondere qualcosa?** Per il bootloader e la creazione dell'anello sì (registri fissi, fatto). Per i comandi
  dell'anello no: servirebbe una piccola PSP in `hml-amd` che legga i frame dalla memoria (DMA), scriva la «fence» e lo
  stato 0 nel buffer del comando. Fattibile, ma ogni comando (TMR, caricamento dei firmware di SMU, RLC, SDMA, MEC...) poi
  chiede ai blocchi veri di partire: da lì serve un VBIOS e una scheda veri.
- **ROM con tabelle inventate** (`crea-rom.py`, ora predefinito; `--senza-tabelle` per la ROM di A8): `firmwareinfo` v3.3
  (voce 4), `umc_info` v3.3 (voce 24, `vram_type` 0x70 = GDDR6) e `vram_info` v2.5 (voce 28, un modulo, GDDR6, 16 GB, 16
  canali da 16 bit; il tipo è scritto sia al byte 13 del modulo, posto del v11, sia al 29, posto di v9/v10), forme di
  `atomfirmware.h` di amdgpu (MIT), nessun byte di un VBIOS vero. Nel Framebuffer `getVideoMemoryType` restituisce solo un
  campo già letto e `translateMemoryType` confronta con 4 (cinque tipi): chi legge la tabella non si vede per nomi.
- **Prova** (`prova-amd-avvio`, `navi21`, `scheda=73bf-rom` con PSP corretta e tabelle, `ponti=si-nativo`, finta dietro la
  porta 00:08.0, run `51292466080`, macchina AMD, 14 minuti; login come il controllo, nessun panic):
  - **dietro la porta PCIe tutto parte come sul bus 0** (§ 3.3c): IOPCIFamily trova 3:0:0 «has root port 0:8:0», Wrangler,
    `HWServicesNavi`, `X6000HWLibs`, `ControllerNavi21` e acceleratore come nelle prove di A8. Da guardare: il BAR0 da 256 MB
    (prefetchable, a 32 bit) dietro la porta **non viene assegnato** da IOPCIFamily («!ok allocated»; gli altri BAR sì), e
    i driver partono lo stesso; sui PC veri con «Above 4G decoding»/«Resizable BAR» accesi il firmware mette il BAR0 sopra
    4 GB e Anathema avvia con `npci=0x3000` (niente finestre a 64 bit): consiglio prudente per l'amico, **spegnere Above 4G
    e Resizable BAR (SAM)** nella prima prova (ipotesi, non provata);
  - **controller:** con le tabelle nuove il parser di Apple dice di più: `AmdAtomFwServices` vuole **le stringhe del BIOS**
    (`initializeBiosStrings`, num_strings 0), la tabella di comando **`asic_init`** (`m_asicInit` nullo) e, nei dati, prima di
    tutto **`dce_info`** (voce 27: `AmdAtomDcInfo::createDcInfo` con tableOffset 0); senza `m_dcInfo` non legge nemmeno
    `firmwareinfo` (`getFirmwareInfo`) e la directory della PSP (`getPspFirmwareInfo`, `m_pspDirectory`). Quindi lo stesso
    «Invalid Memory Type from VBIOS: 0»: il tipo di memoria non arriva da `vram_info` finché il parser non è completo;
  - **acceleratore:** stessi 29 accessi di A8, ora con C2PMSG_35 = 0x80000000 e C2PMSG_81 = 1 letti giusti, e ancora nessuna
    scrittura né comando alla PSP; stesso «TTL::initialize() Failed! Error code: 0xe00002bc», poi «SWIP_Error_msgs is null».
    Il TTL non arriva alla PSP: si ferma prima (molto probabilmente perché i servizi del controller e il VBIOS non ci sono,
    il TTL li chiede con `cosGetVbiosRomImage`, che cerca `ATY,bin_image`); i registri letti sono un riepilogo di stato.
- **Prossimo passo, in ordine:** (1) il **VBIOS vero** della RX 6800 XT dell'amico (vedi sotto) con `vbios=`: risponde a
  tutto il parser in un colpo; (2) senza, in `crea-rom.py`: stringhe del BIOS, una tabella `asic_init` minima e `dce_info`
  v4.x (poi `displayobjectinfo`, directory della PSP), un passo per run; (3) per il TTL, solo dopo il controller: una
  piccola PSP in `hml-amd` che esegua i frame dell'anello (fence e stato 0).
- **Come prendere il VBIOS dalla live (solo per il proprietario, mai nel repository, solo cifrato con `CHIAVE_PERSONALE`
  come le copie personali):** da root, con la scheda nel PC e la live avviata, `B=0000:03:00.0` (il numero da `lspci -nn
  | grep 1002:73bf`), `echo 1 > /sys/bus/pci/devices/$B/rom; cat /sys/bus/pci/devices/$B/rom > /tmp/vbios.rom; echo 0 >
  /sys/bus/pci/devices/$B/rom`; deve iniziare con 55 AA e contenere « 761295520» e «ATOM». Poi si cifra subito (come gli
  artifact `PERSONALE-cifrato-*`) e il file in chiaro si cancella. Se la lettura dà errore (succede con la scheda che fa
  da schermo principale), si avvia la live con lo schermo su un'altra uscita o si usa il VBIOS letto da `amdgpu` in
  `/sys/kernel/debug/dri/*/amdgpu_vbios`. Non si chiede in chat.

#### A31: Polaris (RX 580) in QEMU sotto macOS 27 (24/12, finito; ramo `prova/a31`, non unito)

Come A8/A14 per la Navi 21, ma con una finta RX 580/570 e la collezione `polaris10` (una sola HWLibs, `X4000HWLibs`). Copia
`50842167900`, QEMU 11.1.4 con VGA standard, EPYC simulato, 18-20 minuti, finta sul bus 0. Il lavoro è in
`tools/simulatore-amd/` (non in `tools/ricerca-amd/polaris-qemu/`, che non è servita). Solo testo, nessun VBIOS vero.

**1. Il modello Polaris in `hml-amd.c`** (`modello=polaris` o `rx580`, `rx570`; senza opzione resta la Navi 21, provata
uguale con qtest: stessi registri e valori). Proprietà a 0 = valore del modello.
- Identità: 1002:67DF, revisione E7 (RX 580) o EF (RX 570). Sottosistemi d'esempio Sapphire 1DA2:E366 (580) e 1DA2:E343
  (570): sono valori plausibili, da sostituire con quelli della scheda dell'amico.
- BAR: BAR0 VRAM 256 MB (con `vram-mb=8192,bar64=on` la scheda intera), BAR2 doorbell 2 MB, BAR4 I/O, BAR5 registri 256 KB,
  ROM con `vbios=` (almeno 256 KB, come per la Navi). PCI Express a 0x58.
- Registri (offset di amdgpu per VI: `bif_5_0`, `smu_7_1_3`, `gmc_8_1`, `gfx_8_0`, `oss_3_0`, `dce_11_2`):
  - `CONFIG_MEMSIZE` = 8192 (4096 per la 570), cioè «già avviata»; `PCIE_EFUSE4` (revisione interna); `BIOS_SCRATCH_7`
    con ASIC_INIT_COMPLETE;
  - controller di memoria: GDDR5 e addestramento finito (`MC_SEQ_MISC0`), `MC_SEQ_SUP_CNTL` RUN,
    `MC_SEQ_TRAIN_WAKEUP_CNTL`, 256 bit (`MC_ARB_RAMCFG`, `MC_SHARED_CHMAP`), `MC_VM_FB_LOCATION` = 0xF5FFF400;
  - GRBM, SRBM, CP fermi; SDMA fermo; `VM_INVALIDATE_RESPONSE` risponde subito; `DC_HPD_INT_STATUS` e `DC_GPIO_HPD_Y`
    accesi per i connettori in `monitor=MASCHERA`; `DENTIST_DISPCLK_CNTL` con i cambi sempre finiti;
  - numero del chip in PCIE 0x150FFF3 (bit 4-19, quello che `populateDeviceInfo` rilegge, nota di A33).
- SMC (SMU 7): spazio indiretto con `SMC_IND_INDEX_n`/`SMC_IND_DATA_n` (n = 0-7 e 11, incremento automatico). SMC «già
  partita»: `SMC_PC_C` = 0x20600, dentro la finestra 0x20500-0x206FF che controlla `AMD9500Controller::statusSMURunning`
  (e sopra 0x20100 di amdgpu); `RCU_UC_EVENTS`, `SMU_STATUS`, `SMU_FIRMWARE` (modo protetto), `FIRMWARE_FLAGS`.
  Intestazione finta del firmware a 0x20000 (solo indirizzi delle tabelle, nessun codice). Messaggi con
  `SMC_MESSAGE_0`/`SMC_RESP_0`/`SMC_MSG_ARG_0`: risposta 1; `LoadUcodes` segna i firmware come caricati in
  `UcodeLoadStatus`. La ROM si legge anche con `ixROM_INDEX`/`ixROM_DATA` dello spazio SMC.
- Registro come per la Navi; lo spazio SMC è «C». `crea-rom.py --polaris` fa una ROM ATOM «vecchia» (`atombios.h`, v1.1),
  scritta da zero (vedi sotto); `--senza-tabelle` la lascia vuota.
- Workflow `prova-amd-avvio.yml` (sul ramo): `scheda=67df|67df-rom|570-rom`, `gruppo=polaris10-fb` (polaris10 più
  `AMDFramebuffer`, che prende gli `AtiFbStub` del controller e in `polaris10` mancava), `opzioni_scheda` (per esempio
  `monitor=1`).

**2. Le run** (tutte: login come il controllo, schermo VGA al 100%, nessun panic, crash solo di `mds`):

| Run | Prova | Esito |
| --- | --- | --- |
| `51584476643` | RX 580, `polaris10-fb`, ROM con tabelle vuote | ROM letta (64 KB, poi da macOS); **il parser di `AMDSupport` parte** e si ferma: «AtiObjectInfoTableInterface_V1::createObjectInfoTable: ASSERT(0 != objectInfoTableOffset)», poi `initializeAtomDataTable` e `AtiBiosParser1::init` falliti. Acceleratore: «setupCail: 1, initCail: 0, cailPowerUp: 0». 18 accessi ai registri |
| `51584487655` | RX 570, `polaris10`, `monitor=1`, stessa ROM | **uguale alla 580** (stessi messaggi, stessi 18 accessi) |
| `51592463984` | RX 580, ROM con tabelle di comando, FirmwareInfo, GPIO, Object_Header | gli oggetti passano; nuovo fermo: «createPowerPlayInfo: ASSERT(0 != powerPlayInfoOffset)» |
| `51600320165` | come sopra più GPIO_Pin_LUT, SS e **PowerPlay v7.1** | **nessun ASSERT del parser**; il controller **inizializza la parte schermo**: 838 letture e 7639 scritture su 484 registri (CRTC, tabelle gamma `REGAMMA_LUT_DATA` di 6 pipe, watermark, DIG, anello delle interruzioni `IH_RB_*`), legge `DENTIST_DISPCLK_CNTL` 110 volte (sempre 0), poi `DC_GPIO_HPD_Y` = 0 (nessun monitor) e si ferma dopo 90 s. Acceleratore come prima («initCail: 0») |

Altre 4 run di `prova-amd-kc` (analisi a tavolino con `amd-funzioni.py`, solo nomi e numeri): `51584582801`,
`51585640174`, `51588597088`, `51589748361`.

**3. Cosa abbiamo imparato.**
- **Il primo accesso** (tutte le run): `MM_INDEX`/`MM_DATA` su `CONFIG_REG_APER_SIZE`, `CC_DRM_ID_STRAPS`,
  `CONFIG_MEMSIZE`, `CONFIG_APER_SIZE`; diretti `BIF_IOV_FUNC_IDENTIFIER` (0x540C, SR-IOV) e tre registri che non stanno
  negli header di VI di amdgpu: 0x5134 (scritto 0 e riletto), 0x4004 e 0x4010. Poi la ROM (tutta, 64 KB).
- **Chi è chi:** per tutte le Polaris il controller è `AMD9500Controller` con `BaffinSharedController` (anche per
  67DF/Ellesmere). `BaffinSharedController::statusSMURunning` è il simbolo aperto di A6, ma `AMD9500Controller` ha il suo
  (`smuR32`, confronto con 0x20500 e 0x206FF): il buco non si usa. Il parser per DCE 11 è `AtiBiosParser1`.
- **Che cosa vuole il parser dalla VBIOS (per A33):**
  - stringhe del BIOS (numero a 0x2F, puntatore a 0x6E): `findProjectByPartNumber` usa il numero di parte «113-...»,
    altrimenti `createProjectFromBIOS` costruisce «AMD Radeon Polaris» dai connettori;
  - tabelle di dati: `Object_Header` **v1.3** (connettori, codificatori, percorsi, record I2C, HPD ed etichetta),
    `FirmwareInfo` (v2.2 accettata), `ASIC_InternalSS_Info` (v1-3), `GPIO_Pin_LUT` (rev 1), **`PowerPlayInfo` v5, 6 o 7**
    (per Polaris la tabella «Tonga» v7). Senza una di queste `AtiBiosParser1::init` fallisce e il controller non parte;
  - tabelle di comando: ASIC_Init (revisione 2), DIGxEncoderControl (5 o 4), UNIPHYTransmitterControl (6 o 5),
    SetPixelClock (7, 6 o 5), SelectCRTC_Source (2 o 3), SetDCEClock (2.1), BlankCRTC, EnableCRTC. Nella ROM finta sono
    vuote (solo «fine»): il driver le esegue e va avanti, ma non programmano niente (per questo `DENTIST_DISPCLK_CNTL`
    resta 0);
  - **firmware:** il controller non chiede firmware; SMU, MC, CP, RLC, SDMA, UVD e VCE stanno nella HWLibs (A33).
- **Acceleratore:** in tutte le run «setupCail: 1, initCail: 0» **prima** che il controller abbia finito; nessun accesso
  ai registri dalla HWLibs. Con A33: `setupCAIL` vuole `ATY,bin_image` sul dispositivo, che pubblica il controller dopo
  aver letto la ROM; molto probabilmente l'acceleratore parte prima del controller e non la trova (da verificare).
- **Framebuffer:** con `polaris10-fb` `AMDFramebuffer` è nella collezione (0,2 MB), ma nessun `AtiFbStub` né
  `AMDFramebuffer` compare: il controller ha visto «nessun monitor» (HPD a 0).
- **RX 570 e RX 580** si comportano allo stesso modo fin qui.

**4. Passi successivi (in ordine; i primi tre sono già nel codice del ramo, non ancora provati in macOS):**
1. `DC_GPIO_HPD_Y` con il monitor acceso (`monitor=1`: il controller legge il pin, non `DC_HPD_INT_STATUS`) e
   `DENTIST_DISPCLK_CNTL` con i bit «cambio finito»: dovrebbe portare al rilevamento del connettore e agli `AtiFbStub`.
2. PCIE 0x150FFF3 con 0x67DF nei bit 4-19 (famiglia Polaris 10 invece di 0xff).
3. Con il monitor acceso servirà l'EDID: il controller lo chiede con la tabella `ProcessI2cChannelTransaction` o
   `ProcessAuxChannelTransaction` (DisplayPort) o con il motore I2C/AUX della DCE. Da simulare: un AUX DP minimo in
   `hml-amd` (registri `DP_AUX*` di `dce_11_2`) che risponda con un EDID inventato.
4. Acceleratore: guardare `AMDRadeonX4000_AMDHardware::setupCAIL`/`initCAIL` e `AmdCailServices::earlyInitialize` con
   `amd-funzioni.py` (che cosa fa fallire `initCail`); provare a mettere `ATY,bin_image` prima (proprietà sul dispositivo in
   QEMU non si può: serve un kext come `HMLGraficaIntel` o far ripartire l'acceleratore dopo il controller). Poi la HWLibs
   chiederà la SMC (messaggi, `UcodeLoadStatus`) e i blocchi GFX/SDMA: il simulatore ha già le risposte di base.
5. Con il VBIOS vero dell'amico (salvato cifrato con lo script di A33) al posto della ROM finta: tutte le tabelle giuste in
   un colpo, compresa la PowerPlay vera, che quella finta (2 livelli) non sostituisce.

**Da provare sul PC vero:** come A33 (CSM, Above 4G e Resizable BAR spenti; `ATY,bin_image` in `ioreg -l`). In più nel
registro di macOS cercare le righe «ATOM: ... ASSERT» (dicono quale tabella della VBIOS manca: con una VBIOS vera non
dovrebbero esserci), «setupCail / initCail / cailPowerUp» (devono valere 1) e gli `AtiFbStub` sotto il controller.

#### A33: VBIOS, firmware e memoria di Polaris (24/12, finito; ramo `prova/a33`, cartella `tools/ricerca-amd/polaris-vbios/`)

Tutto a tavolino, solo in locale, sui kext di Tahoe 26.7.3 (KDK 25G342) con `llvm-objdump` e `amd-funzioni.py`, e sul
codice di Anathema (`main` `d7a1104`, sola lettura). Nessun avvio, nessuna run di GitHub. Qui solo nomi e numeri.

**1. Da dove prendono la VBIOS i driver di Polaris.** Il controller usa `AtomBiosProxy` di `AMDSupport`:
- `AMD9500Controller::initializeResources` crea il proxy senza immagine (`AtomBiosInitData` con puntatore e grandezza
  0), quindi `initializeAtomBiosImage(NULL, 0)` chiama `readAtomBios`, che prova due fonti, nell'ordine:
  1. `readEfiAtomBiosImage`: la proprietà **`ATY,bin_image`** (OSData) del dispositivo PCI, al massimo 64 KB; la somma
     dei byte qui non si controlla;
  2. `readPciAtomBiosImage`: il **BAR della ROM** (registro 0x30). Se 0x30 vale 0 (BAR non assegnato) si ferma subito;
     altrimenti `mapDeviceMemoryWithRegister(0x30)`, accende il bit 0 di 0x30, copia al massimo 64 KB byte per byte,
     rimette 0x30 com'era e vuole 55 AA. Poi `validateAtomBiosImage`: il byte 2 deve stare tra 1 e 0x80 (prima immagine
     al massimo 64 KB) e la somma dei byte della prima immagine deve fare 0, altrimenti la scarta.
- Se il dispositivo non ha già `ATY,bin_image`, il controller **la pubblica lui** con quello che ha letto.
- Acceleratore (`AMDRadeonX4000_AMDHardware::setupCAIL`) e HWLibs (`AmdCailServices::earlyInitialize`) **non leggono la
  ROM**: prendono solo `ATY,bin_image` dal dispositivo PCI (fino a 128 KB; la HWLibs vuole anche 55 AA). Senza la
  proprietà `setupCAIL` fallisce: dipendono dal controller.
- **Nessuno legge la shadow a 0xC0000, l'ACPI `ATRM`/`VFCT` o la NVRAM** per la VBIOS. Le sole proprietà «EFI» lette
  (`AtiNvramParserV1/V2`) sono `ATY,EFILinebytes`, `ATY,EFIFBOffset`, `ATY,EFIFBSize` (lo schermo del firmware); l'HWServices
  legge solo un nome di progetto.
- **«Nessuna lettura della ROM da macOS» di A8 (Navi)** era la ROM da 64 KB messa a 0xA0000 in QEMU; con la ROM da 256
  KB macOS l'ha letta (run `51278144175`). La strada è la stessa per Polaris.
- **Con Anathema:** il BAR della ROM è un registro della scheda e lo assegna IOPCIFamily di macOS 27 (la stessa di
  OpenCore, qui sotto `AnathemaPCIRoot`). Il caricatore, sia beta1 sia il loro `main`, non tocca 0x30 (`rebar.rs` e
  `pci64.rs` misurano e riducono solo BAR di memoria). **Ci aspettiamo che sia leggibile**, come in QEMU con la ROM da
  256 KB. Con CSM spento la shadow a 0xC0000 non c'è (il firmware usa il GOP, non esegue la VBIOS x86), ma macOS non la
  usa: va bene. CSM va tenuto spento.
- **`ATY,bin_image` dal caricatore non si può dare sotto Anathema.** Il loro caricatore scrive `/efi/device-properties`
  solo per lo schermo d'avvio (`AAPL,boot-display`, `AAPL,ig-platform-id` da `\anathema\xigpu`), e comunque in macOS 27
  le device-properties non arrivano ai dispositivi PCI (§ 3.3). Se servisse (BAR della ROM non assegnato o prima immagine
  rifiutata), si farebbe con un kext nostro come `HMLGraficaIntel`: legge la ROM dalla scheda con ROM_INDEX e ROM_DATA
  dello spazio SMC (come `vi_read_bios_from_rom` di amdgpu, che A31 simula in `hml-amd`) e mette `ATY,bin_image` prima del
  controller. È una proposta, non l'ho fatta.
- **Con OpenCore** la strada è la stessa (prima `ATY,bin_image`, poi il BAR della ROM), ma lì le `DeviceProperties`
  arrivano: `ATY,bin_image` si potrebbe dare dal `config.plist`. Con le RX 570/580 di solito non serve.

**2. Firmware di Polaris: tutto dentro `AMDRadeonX4000HWLibs`, niente file esterni.** HWLibs, acceleratore, HWServices,
controller e `AMDSupport` non importano niente per caricare file (`OSKextRequestResource`, vnode). I nomi:

| Blocco | Dentro `AMDRadeonX4000HWLibs` | Linux (`amdgpu/`) |
| --- | --- | --- |
| SMU 7 | `polaris10_smcFirmware`, `polaris10_kicker_smcFirmware`, `polaris30_smcFirmware`, `polaris10_falcon_smcFirmware` | `polaris10_smc.bin`, `polaris10_k_smc.bin`, `polaris10_k2_smc.bin` (falcon: nessuno uguale) |
| MC | `polarisV2_20_4_0_3/5_mcmeFirmware`, `polarisV2_23_8_0_1_mcmeFirmware`, `aMC_ME_UCODE_POLARIS2*` | `polaris10_mc.bin`, `polaris10_k_mc.bin` |
| CP (CE, ME, PFP, MEC1, MEC2), RLC, SDMA0/1 | `Ellesmere_*_UCODE` (Ellesmere = Polaris 10/20/30; Baffin = Polaris 11) | `polaris10_ce/me/pfp/mec/mec2/rlc/sdma/sdma1(_2).bin` |
| UVD, VCE | `UVDFWLib_*`, `VCEFWLib_*` (immagine nella HWLibs, UVD cifrata: `Cail_MCILDecryptUVDFW`) | `polaris10_uvd.bin`, `polaris10_vce.bin` |

- **Scelta del firmware SMU** (`Polaris10_UploadSMUFirmwareImage`), uguale a quella di amdgpu:
  - falcon se il registro `PP_EnableLoadFalconSmcFirmware` vale 1;
  - 67DF revisione E3, E4, E5, E7 o EF → kicker;
  - 67DF E1 o F7 → polaris30 (il «k2» di Linux, RX 590);
  - 67DF altre revisioni (C7, C1, CF...) → polaris10;
  - **6FDF revisione E7, EF o FF → kicker**.
- Il firmware MC si sceglie per numero e revisione (`Polaris10_GetMCFirmware`).
- La HWLibs conosce 6FDF anche nel PowerPlay (12 funzioni `PhwPolaris10_*` confrontano con 0x6FDF).

**3. Memoria e BAR.**
- **Collezione `polaris10`** (A7, run `51239399694`): 29,3 MB, fine a 0x3D4E040, margine di 34,7 MB sotto 0x6000000. La
  VBIOS non entra nella collezione; tra 4 e 8 GB i kext non cambiano.
- **BAR di una RX 570/580:** BAR0 VRAM 256 MB (64 bit, prefetchable) anche con 8 GB, BAR2 doorbell 2 MB, BAR4 I/O, BAR5
  registri 256 KB, ROM 128 KB. BAR0 diventa grande (fino a 8 GB) solo con Resizable BAR acceso.
- **`main` di Anathema** (`cd8b7bb0`):
  - `rebar.rs` riduce a 256 MB (o 512 MB / 1 GB se il framebuffer del GOP va oltre) ogni BAR ridimensionabile di una
    scheda video più grande di 256 MB, perché macOS non prende BAR oltre 1 GB;
  - il test `63b39355` è proprio una Polaris (Radeon 550 Lexa, BAR0 da 256 MB a 4 GB, una voce): da 2 e 4 GB passa a
    256 MB, e a 256 MB non la tocca;
  - `pci64.rs`: se il firmware ha messo la scheda sopra 4 GB (Above 4G acceso) e sotto non c'è posto, toglie 0x2000 da
    `npci` e macOS la lascia sopra.

  Il nostro `ANATHEMA_REV` (beta1) non ha né l'uno né l'altro.
- **Z170:** «Above 4G decoding» c'è nel BIOS di quasi tutte, spento per default; Resizable BAR di solito no (è arrivato
  con schede più nuove: da guardare nel BIOS dell'amico). Con la HD 530 accesa sta sotto 4 GB anche il suo BAR da 256 MB.
- **Consiglio per l'amico (Anathema beta1):** CSM spento, Above 4G decoding spento, Resizable BAR spento se c'è. Così il
  firmware mette tutti i BAR sotto 4 GB e macOS non deve spostare niente. Con il `main` di Anathema dovrebbe andare
  anche acceso, ma non è provato.
- **4 GB e 8 GB:** stessi kext e stessi BAR. La quantità di memoria il driver la legge dalla scheda (`CONFIG_MEMSIZE`,
  vedi A31); le tabelle della memoria GDDR5 (Samsung, Hynix, Micron, Elpida) le legge dalla VBIOS. A tavolino nessuna
  differenza.

**4. Varianti.**
- **67DF EF (RX 570), E7 e C7 (RX 580 di varie marche, C7 anche RX 480):** tutte nelle IOPCIMatch di `AMD9500Controller`
  (Wrangler e Controller), di `AMDRadeonX4000` (classe Ellesmere) e di `X4000HWServices`. Cambia solo il firmware SMU
  (sopra). Le marche hanno sottosistemi diversi, ma l'HWServices guarda il sottosistema solo per le schede Apple (106b);
  per le altre usa `Load4000` (A7).
- **Revisioni «finte»:** il controller (`AMD9500Controller::isFakeDeviceId`) tratta come finte le 67DF con revisione
  3C-3E, 70-71 o F2-F5. Le schede in vendita non le usano.
- **6FDF (2048SP) non è in nessuna IOPCIMatch.**
  - Dentro, la HWLibs la conosce già.
  - `AMD9500Controller` invece (`ASIC_INFO__BAFFIN::populateDeviceInfo`) **rilegge il numero del chip dall'hardware**:
    registro 0x150FFF3 dello spazio PCIE_INDEX/PCIE_DATA (`BaffinRegisterService::readPCIe32`: registri 0x38/0x3C),
    con il numero nei bit 4-19 e altri 4 bit nei 28-31. La sua lista ha 67C0-67CF, 67DF, 67E0-67FF e 6940-699F (Lexa
    compresa), ma non 6FDF, che quindi finisce in famiglia 0xff, sconosciuta.
  - Con OpenCore si fa lo spoof `device-id` = 67DF con le `DeviceProperties` (lo usano in molti con WhateverGreen).
  - **Sotto Anathema le DeviceProperties non arrivano** (§ 3.3), quindi si allarga IOPCIMatch nella copia dei kext:
    `polaris-vbios/amd-pciid.py COPIA 0x67DF1002 0x6FDF1002` cambia 4 personalità, solo Info.plist (provato su una copia
    locale dei plist). Va agganciato a `kc-con-amd.sh` e `chiavetta-amd.sh` dopo `amd-entitlement.py`; non l'ho fatto
    perché quei file li usa anche A31.
  - Se il controller con famiglia 0xff si ferma, serve un kext come `HMLGraficaIntel` o una correzione del confronto in
    `populateDeviceInfo`. Lo dice solo una scheda vera.
- **Per A31:** `populateDeviceInfo` legge PCIE 0x150FFF3 con PCIE_INDEX/DATA del BAR dei registri. Per stare in
  famiglia Polaris 10 la finta deve rispondere con 0x67DF nei bit 4-19, altrimenti ha famiglia 0xff.

**5. Script per la live (proposta per C): `tools/ricerca-amd/polaris-vbios/salva-vbios.sh`.**
- **Che cosa fa:**
  - prende tutte le schede 1002 di classe 03, oppure quella indicata;
  - legge la VBIOS dal file `rom` (`echo 1`, `cat`, `echo 0`; lo spegne anche se viene interrotto). Se non va, prende la
    copia di amdgpu (`/sys/kernel/debug/dri/N/amdgpu_vbios`) o l'immagine nella tabella ACPI `VFCT` (struttura di
    `atombios.h`). Si può scegliere con `-f rom|debugfs|vfct`.
- **Chiave e cifratura:**
  - la chiave arriva da `HML_CHIAVE`, come in `costruisci-in-alpine.sh`, oppure si scrive nel terminale due volte, senza
    eco; almeno 12 caratteri, mai sulla riga di comando;
  - cifra subito con `openssl enc -aes-256-cbc -pbkdf2 -iter 200000`, come le copie personali (`openssl` non è nella
    live: lo installa con `apk` o si ferma);
  - riapre il file cifrato in memoria e controlla lo sha256;
  - salva `PERSONALE-cifrato-vbios-VEN-DEV-REV-SSV-SSD-FONTE.rom.aes`. Il file in chiaro sta solo in `/dev/shm`, si
    sovrascrive con zeri e si cancella.
- **Cosa stampa** (`vbios-info.py`):
  - identità: numeri PCI della scheda e della VBIOS (avvisa se sono diversi), immagini x86/EFI, intestazione ATOM,
    numero di parte «113-...»;
  - grandezze e sha256 (di tutta la VBIOS e della prima immagine);
  - **se macOS la prenderebbe dal BAR della ROM** (prima immagine entro 64 KB e somma giusta). È la risposta alla domanda
    del punto 1 sulla scheda vera.
- **Prova** `prova-finta.sh`: /sys finto con tre schede (67DF E7 con `rom`, 67DF EF solo in VFCT, 6FDF EF con somma
  sbagliata e copia in debugfs), più una Intel da saltare; ROM scritte da zero. **15 controlli su 15 passati con bash,
  dash e busybox sh**: chiave corta rifiutata, file cifrati, si riapre uguale solo con la chiave giusta, nessun file in
  chiaro rimasto. `shellcheck` pulito.
- Per C: si può mettere nella live (in `hwprobe`, o accanto a «Driver AMD» della guida) con la chiave chiesta nella
  pagina come per l'importazione della copia personale. La VBIOS vera non va mai nel repository né negli artifact in
  chiaro.

**Da provare sul PC vero, in ordine:**
1. dalla live, `salva-vbios.sh -o /media/CHIAVETTA`: dice da dove l'ha presa e se macOS la accetterebbe;
2. `lspci -vv -s 01:00.0`: «Expansion ROM at ...» assegnata e grandezza 128K, presenza di «Physical Resizable BAR», BAR0
   256M;
3. nel BIOS: CSM spento, Above 4G spento, Resizable BAR spento se c'è;
4. primo avvio di macOS 27 con la collezione `polaris10` e `pci_log=0x80000200 pci_log_mode=2`: nel registro di
   `AMD9500Controller` nessun «BIOS parser is NULL», e la proprietà `ATY,bin_image` sul dispositivo PCI (`ioreg -l`).

#### A32: spazio utente di Polaris (Metal, OpenGL, video) (24/12, finito; ramo `prova/a32`, cartella `tools/ricerca-amd/polaris-utente/`)

Come A11/A15 per Intel, per la RX 580/570 (acceleratore `AMDRadeonX4000`). Nuovi `polaris-inventario.py` (riusa
`inventario-intel.py` con i nomi AMD, più chiavi dei kext e metodi Objective-C), `polaris-pezzi.sh` + `polaris-taglia.py`,
il programma di prova `HMLProvaPolaris` e il workflow `prova-polaris-utente.yml` (`modo=inventario|avvio`, `scheda=nessuna|67df-rom|570-rom`).
Rapporti solo testo, nessun file di Apple pubblicato (i pezzi si fanno e si usano solo nei passi del workflow).

**Inventario in Tahoe 26.7.3** (run `51582857491`):

| Pezzo | Dove sta in Tahoe | Grandezza | Per macOS 27 |
| --- | --- | --- | --- |
| `AMDMTLBronzeDriver` (Metal di Polaris) | solo cache x86_64h | 2,5 MB di segmenti, taglio 4,0 MB (36 classi, 1787 selettori) | taglio con hao, firma ad hoc |
| `AMDRadeonX4000GLDriver` (OpenGL) | **sul disco**, solo x86_64h | 1,35 MB | sottotipo 8 → 3, firma ad hoc |
| `ATIRadeonX4000SCLib.dylib` (nel pacchetto GL) | solo cache x86_64h | taglio 1,0 MB | taglio con hao |
| `AMDRadeonVADriver2` (video, è quello scelto: `IODVDBundleName`) | solo cache x86_64h | taglio 1,8 MB | taglio con hao |
| `AMDRadeonVADriver` (vecchio, non scelto da X4000) | solo cache x86_64h | taglio 1,8 MB | taglio con hao (non serve) |
| `AMDShared` (compilatore degli shader) | solo cache x86_64h | taglio 0,8 MB | taglio con hao |
| `AMDShared/PlugIns/libAMDIL902`, `libGCNASM`, `libSC` | solo cache x86_64h | 15,6 + 14,2 + 26,0 MB | taglio con hao |
| `AMDShared/PlugIns/libAMDNTPlugin.dylib` | sul disco, x86_64h | 0,18 MB | serve solo a Vega/Navi (nomina `AMDRadeonX5000/6000Shared`) |
| `AMDShared/Resources` (`runtime.amdil*.builtin`, `*.bc`) | sul disco | 29,6 MB | copiare |

In tutto **94 MB** nel disco (quasi tutto il compilatore di `AMDShared`). Nessuno dei pezzi c'è in macOS 27.
- **Dipendenze e simboli:** tutte le librerie che chiedono (Metal, IOAccelerator, IOAccelMemoryInfo, IOSurface, IOKit,
  Foundation, CoreFoundation, OpenGL `libCoreVMClient`/`libGLImage`/`libGLProgrammability`, `libGPUSupportMercury`,
  Security, ApplicationServices, libz, libncurses, libedit, libxml2, libc++, libobjc, libSystem) sono nella cache x86_64 di
  macOS 27, con **0 simboli mancanti** su tutti i pezzi. Le sole dipendenze «mancanti» sono interne ad `AMDShared`.
- **Metodi Objective-C** (nuova sezione 15, con il driver Metal Intel come controllo, che dà i suoi 12 noti): il driver
  Bronze chiama **gli stessi 12 metodi** tolti in macOS 27 (`set{Vertex,Fragment,Tile,Object,Mesh}GlobalConstants{Base,Size}:`
  di `_MTLRenderPipelineState`, `setGlobalConstants{Base,Size}:` di `_MTLComputePipelineState`); nessun altro metodo delle
  classi madri (`MTLIOAccel*`, `_MTL*`) manca. Quindi **`HMLMetalAdattatore` va bene così com'è** anche per Polaris (lo
  stesso vale per i driver Metal X5000 di Vega e X6000 di Navi).
- **Chi sceglie i pezzi:** nell'Info.plist di `AMDRadeonX4000` (personalità `AMDEllesmereGraphicsAccelerator`, che prende
  67DF, e `AMDBaffinGraphicsAccelerator`) ci sono solo `IODVDBundleName = AMDRadeonVADriver2`, `IOGVACodec = AMDU6V3`
  (UVD 6 / VCE 3; manca `IOGVAHEVCDecode`, che Vega e Navi hanno: per macOS niente HEVC in hardware su Polaris), `IOVARendererID = 16908288` e le capacità H.264. `MetalPluginName`
  e `IOGLBundleName` non sono nell'Info.plist: li mette il kext all'avvio (le stringhe `AMDMTLBronzeDriver` e
  `AMDRadeonX4000GLDriver` le nominano i pezzi stessi). In macOS 27 chi legge queste chiavi c'è ancora (Metal, IOGPU,
  `libGFXShared`, AppleGVA, AppleGVACore, VideoToolbox), e il Metal di macOS 27 contiene ancora codice per AMD (`AMDMTL`).
- **Compilatore degli shader:** per AMD non è un plugin a parte come `libMTLIGCCompilerPlugin` di Intel (il problema
  x86_64h di A9/A10): sta in `AMDShared` (con le sue tre librerie) che il driver Bronze e lo SCLib di OpenGL caricano. Tutti
  i tagli escono x86_64 (sottotipo 3); `libGCNASM` e `libSC` sono già x86_64 nella cache. Il GL driver sul disco va portato
  a 3 come il plugin Intel (`polaris-taglia.py` lo fa).

**Si possono portare come i pezzi Intel?** Sì, con gli stessi passi: taglio con hao, sottotipo 3, `_CodeSignature` tolta,
firma ad hoc con m27aot (senza diritti), più `HMLMetalAdattatore`. `polaris-pezzi.sh` fa tutto (10 file firmati).
- **Lista di fiducia del `main` di Anathema** (§ 3.5c, A28, F4): i pezzi AMD sono librerie e pacchetti caricati da Metal,
  OpenGL e AppleGVA dentro i processi, senza diritti: AnathemaAMFI non li uccide. Il problema resta quello di Intel:
  con la lista WindowServer è di piattaforma e perde `DYLD_INSERT_LIBRARIES`, quindi l'adattatore non arriva. Il rimedio di
  F4 (`HML_ADATTATORE_NEL_DRIVER=1`, `LC_LOAD_WEAK_DYLIB` messo nel driver Metal da `aggiungi-dylib.py`) si applica uguale al
  driver Bronze: da aggiungere a `polaris-pezzi.sh` quando si passa al `main`. Non provato (la copia `50842167900` è senza lista).

**Prove in macOS 27** (copia `50842167900`, collezione `polaris10` con entitlement corretto, QEMU con VGA standard, EPYC
simulato, 18-20 minuti; nessun panic, crash solo di `mds` come sempre):

| Run | Prova | Esito |
| --- | --- | --- |
| `51583485438` | `pezzi=no` (controllo) | acceleratore solo `AnathemaGA` (senza `MetalPluginName`), 0 dispositivi PCI AMD; Metal 0 dispositivi; CGL solo 0x1020400 (software); VideoToolbox: decodifica hardware H.264/HEVC/VP9/AV1 tutte 0 |
| `51583468687` | `pezzi=si`, nessuna scheda | **pezzi installati e caricati**: `dlopen` riuscito di `AMDShared`, `libAMDIL902`, `libGCNASM`, `libSC`, `AMDMTLBronzeDriver` (36 classi Objective-C registrate, tra cui `BronzeMtlDevice`), `AMDRadeonX4000GLDriver` (ingressi `gldGetVersion`, `gldChoosePixelFormat`, `gldCreateContext`), `ATIRadeonX4000SCLib`, `AMDRadeonVADriver`, `AMDRadeonVADriver2`: nessun errore di architettura, firma o simboli. Unico errore: `libAMDNTPlugin.dylib` («symbol not found in flat namespace `llvm::DisableABIBreakingChecks`»): cerca LLVM nel processo che lo ospita, e serve solo a Vega/Navi. Metal 0 dispositivi, CGL solo software, nessuna decodifica hardware: **si ferma qui perché nessun acceleratore AMD pubblica `MetalPluginName`/`IOGLBundleName`/`IODVDBundleName`** (non c'è una scheda) |
| `51592970758` | `pezzi=si` con `HMLMetalAdattatore`, **finta RX 580 di A31** (`scheda=67df-rom`, `hml-amd` di `prova/a31` al commit `9bbfd99`), gruppo `polaris10-fb` | macOS vede la scheda (IOPCIDevice 1002:67DF, revisione E7, sottosistema 1DA2:E366, «display»), pezzi caricati come sopra; **l'adattatore funziona nel programma di prova** («metodi aggiunti: _MTLRenderPipelineState 10, _MTLComputePipelineState 2», 12 su 12 presenti); ma nessun acceleratore AMD nel registro (solo `AnathemaGA`), nessuna riga dei kext AMD nella seriale e solo 11 letture e 7 scritture nei registri della finta: quindi di nuovo Metal 0 dispositivi, CGL solo software, nessuna decodifica hardware |

**Dove si ferma e perché:** lo spazio utente è pronto e si carica (architettura, firma, dipendenze, simboli e i 12
metodi con l'adattatore: tutto a posto in macOS 27). Si ferma **prima di lui, nel kernel**: Metal, CGL e AppleGVA cercano
un `IOAccelerator` con `MetalPluginName`, `IOGLBundleName` e `IODVDBundleName`, e li mette solo
`AMDRadeonX4000_AMDEllesmereGraphicsAccelerator` dopo aver acceso la scheda. Senza scheda non c'è; con la finta di A31
(oggi) controller e acceleratore non arrivano ancora a pubblicarsi. Il prossimo passo è di A31 (o del PC vero): quando
l'acceleratore parte, la stessa prova (`scheda=67df-rom`) dice subito fin dove va Metal (creazione del dispositivo
`BronzeMtlDevice`, coda, compilazione degli shader con `AMDShared`), OpenGL e il video.

**Cosa provare sul PC vero (dopo che il kernel prende la scheda, lavoro di A31/A33):**
1. Mettere nel disco i pezzi di `polaris-pezzi.sh` (o una sua copia nella live, come `opengl-intel.sh` di A19) e l'adattatore.
2. Guardare nel registro (`ioreg -l | grep -E "MetalPluginName|IOGLBundleName|IODVDBundleName"`) che l'acceleratore
   `AMDRadeonX4000_AMDEllesmereGraphicsAccelerator` metta i tre nomi.
3. Lanciare `HMLProvaPolaris` (passi `metal`, `renderer`, `video`): ci si aspetta un dispositivo Metal «AMD Radeon RX 580»,
   un renderer CGL 0x21Bxx accelerato e `VTIsHardwareDecodeSupported(H.264) = 1` (HEVC probabilmente no, vedi sopra).
4. Per lo schermo con Metal servono poi WindowServer senza fix39/fix40 (strada `si-iop`) e l'adattatore in WindowServer,
   come per Intel.

### 3.3c Dispositivi dietro le porte PCIe (nota generale, vale per tutti i PC; E8 e A14, 23/12)

**Conclusione (certa per la macchina virtuale, molto probabile per i PC veri): non è un limite di Anathema.** Il «solo bus 0»
visto da A8 in QEMU è una differenza tra QEMU e l'hardware vero.
- **Codice (Anathema beta1 `9a5310c`, sola lettura, `tools/m27/kext/AnathemaACPIPlatform/pci.cpp`):** `AnathemaPCIRoot` è
  un `IOPCIHostBridge` su `PNP0A03`; prende `_BBN` e l'intervallo dei bus da `_CRS` (QEMU: 0-255), l'ECAM di tutti i bus
  da MCFG (altrimenti 0xCF8/0xCFC per i bus < 256) e dà a IOPCIFamily le finestre. Guarda solo il bus 0 per le **sue** liste
  (BAR e finestre dei ponti da non dare via), ma la scansione dietro i ponti la fa **IOPCIFamily di Apple**
  (`IOPCIConfigurator::bridgeScanBus`, poi `IOPCI2PCIBridge`), come su un Mac.
- **Causa in QEMU:** IOPCIFamily non scende dietro una porta che dichiara di saper riportare il collegamento (Link
  Capabilities bit 20) ma ha spento «Data Link Layer Link Active» (Link Status bit 13): la segna `nolink`. Le
  `pcie-root-port` di QEMU q35 accendono quel bit solo con l'hot-plug PCIe nativo; con l'hot-plug ACPI (predefinito di q35)
  resta spento, **anche con `hotplug=off` sulla porta**. Visto da E8 (run `51274897351`, xHCI e NVMe dietro porte) e
  rifatto da A14 (`prova-amd-avvio`, `ponti=si`, run `51286091007`: quattro porte, con e senza hot-plug e con uno switch
  x3130 dietro, con e1000e, NVMe e la finta Navi 21): per tutte `bridge 0:N:0(0x1b36:0xc) nolink linkStatus 0x0011,
  linkCaps 0x300604`; i quattro `pci-bridge` e i loro `IOPCI2PCIBridge` nascono, dietro nessun dispositivo.
- **Con `-global ICH9-LPC.acpi-pci-hotplug-with-bridge-support=off`** (hot-plug nativo) il bit è acceso (`linkStatus
  0x2011`) e macOS 27 pubblica e usa i dispositivi dietro le porte: E8 (run `51282694679`) monta la radice da un xHCI a
  1:0:0; A14 (`ponti=si-nativo`, run `51292466080`): tutte e quattro le porte `linkStatus 0x2011` e la finta Navi 21 dietro
  la porta 00:08.0 (bus 3) parte come sul bus 0 (Wrangler, HWServices, HWLibs, controller, acceleratore; § 3.3b «Seguito
  (A14)»). Il ponte a valle dello switch x3130 (`104c:8233`) ha il bit acceso, quello a monte (`104c:8232`) no, ma non
  dichiara di saperlo riportare e IOPCIFamily scende lo stesso.
  **Per le prove in QEMU con dispositivi dietro porte PCIe va messo sempre quel `-global`.**
- **PC veri:** le porte PCIe Intel e AMD accendono il bit quando il collegamento è su (i Mac Intel vedono così tutto quello
  che hanno dietro le porte). Prove dagli autori di Anathema (`PROGRESS.md`, `docs/hardware.md`): un Ryzen 5 5500 su
  A520 (dove USB e SATA stanno tutti dietro ponti interni) arriva alla scrivania con tastiera USB e disco SATA, e una GTX
  1650 nello slot x16 (dietro la porta del processore) accesa da NVClean. Quindi schede video, NVMe, Wi-Fi, lettori SD
  dietro le porte **dovrebbero essere visti**. Da controllare sul primo PC con `pci_log=0x80000200 pci_log_mode=2` negli
  argomenti: per ogni porta la riga `bridge 0:N:F ... linkStatus 0x....` deve avere il bit 0x2000 e non la parola `nolink`.
- **Proposta per B o per gli autori (non urgente):** nessuna correzione nel codice; nelle loro ricette QEMU con
  `pcie-root-port` mettere il `-global` sopra (in alternativa, solo per la macchina virtuale, la proprietà
  `IOPCIIgnoreLinkStatus` sui ponti, che IOPCIFamily già legge in `bridgeScanBus`).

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
| `51204534088` (A2, `main`) | `metal=si` (senza fix39/fix65), cfl, AMD | WindowServer parte con il dispositivo Metal (CoreDisplay: `MTLDevice` vero), **nessun crash di WindowServer**; il simulatore si ferma («rcs: troppi comandi, fermo»), schermo **0%** di punti accesi, cambiato 3 volte; crash solo di `mds` (4 volte) |
| `51204534431` (A2, ramo di D `simulatore/kbl-edp`) | come sopra, con il motore 3D corretto da D | niente più «troppi comandi»: l'anello va avanti; ma **WindowServer (processo 104) va in crash** in QuartzCore, `CA::OGL::prepare_layers_roi`+0x125 dentro una catena di `prepare_sublayers_roi_if_needed` (calcolo delle zone da ridisegnare), con un indirizzo non valido (0x4056800000000000, cioè il numero 90.0) nella pila; schermo **0%**, cambiato 3 volte |
| `51214765503` (A2, ramo di D, `traccia=gt`) | `metal=si` | WindowServer vivo, **nessun crash** (solo `mds`); il motore 3D riceve **12 lavori rcs (516 comandi dell'anello) e 7 bcs (122) nei primi 2-3 minuti, poi più niente** fino alla fine; schermo 0%, 3 cambi |
| `51214793271` (A2, ramo di D, `traccia=gt`) | `si-con-fix39` (toglie solo fix65) | identica a `si`: rcs 12/516, bcs 6/122, poi fermo; nessun crash di WindowServer; schermo 0%, 3 cambi |
| `51214779935` (A2, ramo di D, `traccia=gt`) | `diagnosi` (fix39/fix65 al loro posto) | il lavoro **continua fino alla fine**: rcs 74 lavori / 7956 comandi, bcs 114 / 4532 (circa 3 lavori rcs e 6 bcs ogni 30 s); schermo **100%**, cambiato 5 volte; pipeline di calcolo e disegno riuscite; crash solo `mds` |
| `51228054810` (A5, `main`, Intel) | `metal=si`, `processore=intel` (Haswell-noTSX, stepping 3), `traccia=gt` | dispositivo, frontend e pipeline riusciti (plugin corretto); motore 3D vecchio: «rcs: troppi comandi, fermo» (rcs 8/348, bcs 2/64); **panic del kernel a 12,9 min**: `AppleIntelFramebuffer::setPowerState(2 -> 1) timed out after 45253 ms`, la macchina riparte e la prova finisce (QEMU 13 min); schermo 0%, 2 cambi. Su AMD con `main` (`51204534088`) nessun panic in 25 min |
| `51228044211` (A5, ramo di D, Intel) | `metal=si`, `cpu_qemu=Haswell-noTSX-IBRS,stepping=3,kvm=on,+invtsc`, `traccia=gt` | **come su AMD**: WindowServer vivo, nessun crash (solo `mds`, 3 volte), nessun panic in 25 min; rcs **19/1044**, bcs **8/206**, letture del motore fino a ~330 s, poi più niente fino alla fine (AMD: 12/516 e 7/122 in 2-3 min); schermo 0%, 3 cambi |
| `51228713710` (A5, `main`, Intel) | `metal=diagnosi-plugin-originale` (plugin `x86_64h` non corretto), Haswell-noTSX | **il plugin originale non si carica nemmeno con Haswell**: dyld «incompatible architecture (have 'x86_64h', need 'x86_64')»; frontend riuscito, pipeline di calcolo e di disegno **NON riuscite** («Compilation failed»), WindowServer (104) in abort in `CA::OGL::MetalContext::create_pipeline_state`, schermo 0%, 1 cambio: come su AMD prima della correzione |
| `51239814141` (A5, `main`, Intel) | come sopra, `cpu_qemu=Haswell-IBRS,stepping=3,kvm=on,+invtsc` (con TSX), 15 min | uguale: «have 'x86_64h', need 'x86_64'», pipeline fallite, WindowServer (105) in abort, schermo 0%. Nel rapporto nessun avviso di QEMU su HLE/RTM, ma non è visto se il Xeon li passa davvero |
| `51251305404` (A9, `main`, Intel, `prova-sottotipo-cpu`; rilancio di `51251280660`) | Haswell-noTSX-IBRS, stepping 3; servizi di launchd con `sysctl`, `machine` e un eseguibile x86_64h | **`hw.cpusubtype: 8` (x86_64h)**, `hw.cpufamily` 0x10b282dc (Haswell), `machine` = `x86_64h`; FMA, SSE4.2, MOVBE, POPCNT, AVX, LZCNT, BMI1, AVX2, BMI2 sì, HLE/RTM no; `/usr/bin/true` con sottotipo 8 (rifirmato) **parte ed esce 0**. Nel `dyld` di 27.3 nessuna lista x86_64h (vedi «Perché il plugin x86_64h non si carica») |
| `51227555293` (A4, ramo `prova/a4-adattatore` = lavoro + motore 3D di D, `traccia=gt`) | `metal=si` con la traccia leggera dell'adattatore (`HML_METAL_TRACCIA=1`) | in 3 min WindowServer fa **1 solo commit Metal** (mandato e finito); client IGAccel aperti: tipi 2, 4, 5, 6, 8; **crash di WindowServer a ~185 s** in QuartzCore `prepare_layers_roi`; la traccia del nuovo WindowServer si ferma subito dopo l'apertura del framebuffer; GPU rcs 20/1116, bcs 11/290; schermo 0% |
| `51227541821` (A4, stesso ramo) | `metal=diagnosi` con traccia e diagnosi (`=2`) | anche qui **1 solo commit Metal** in 4 min, eppure il motore 3D lavora fino alla fine (rcs 79/8604, bcs 131/4910): **quel lavoro non viene dai command buffer Metal di WindowServer**; schermo 100% |
| `51237309470` (A4, stesso ramo) | `metal=si`, traccia con pile dei thread | 1 commit (`commitAndWaitUntilSubmitted`), finito; **a 45 s un thread di WindowServer è fermo in `-[MTLCompiler newRenderPipelineState...]` chiamato da `CA::OGL::MetalContext::create_pipeline_state`, in attesa sincrona della risposta XPC di `MTLCompilerService`**; crash di WindowServer tra 120 e 150 s (`prepare_layers_roi`, ricorsione); il secondo WindowServer resta **dentro il kernel** nel selettore 4 di `AppleIntelFramebuffer`; schermo 0% |
| `51243957092` (A4, stesso ramo) | `metal=si`, ripetizione | come `51237309470`: 1 commit, finito; a 45 s la pipeline di Core Animation aspetta `MTLCompilerService`; **a 150 s quei thread non ci sono più** (la risposta è arrivata o è scaduta) ma i commit restano 1; crash in `prepare_layers_roi` (3 su 3); il secondo WindowServer fermo nel kernel nel selettore 4 del framebuffer; rcs 12/516, bcs 7/122 come A2; registro seriale di sole 2977 righe, le ultime ~950 sono «anx enter» del kernel |
| `51254464147` (A10, ramo `prova/a10` = lavoro + motore 3D di D, `traccia=gt`) | `metal=si-compilatore-interno` (come `si`, più `MTL_MONOLITHIC_COMPILER=1` e `HML_METAL_INTERNO=1`) | **le pipeline di Core Animation si creano dentro WindowServer: 7 di disegno riuscite, 0 fallite** (più 2 librerie da file); una resta in compilazione da prima di 40 s a dopo 60 s (finita entro 100 s): a 45 s il thread è dentro `libigc` (LLVM, `JumpThreading`/`LazyValueInfo`) chiamato da `MTLCompilerBuildRequestWithSerializedBitcode` del plugin. Nessun processo `MTLCompilerService`. **Commit Metal sempre 1**; **crash di WindowServer (102) a ~125 s in `prepare_layers_roi`, come in `si`**; il secondo WindowServer fermo nel selettore 4 del framebuffer (`IOFBSetDisplayModeAndDepth`); rcs 12/516, bcs 7/122; schermo 0%, 3 cambi |
| `51254540884` (A10, stesso ramo; rilancio da `51254480269` e `51254511901`, macchine Intel) | `metal=si-servizio` (`si` + lanciatore al posto di `MTLCompilerService`, ambiente nell'Info.plist del servizio, `anx_dyld_flags=255`) | **il servizio parte e risponde**: lanciatore eseguito (processi 135 e 328, padre launchd), pipeline di disegno 5 riuscite a 30 s, 1 in corso fino a ~100 s, poi 6/0/0; **l'ambiente dell'Info.plist NON arriva** (il servizio riceve solo `XPC_SERVICE_NAME`); con `anx_dyld_flags=255` **l'adattatore si carica nell'originale** (`metodi aggiunti` 10 + 2, nome del programma «MTLCompilerService.originale», per questo il modo «compilatore» non si è acceso); commit 1, **stesso crash in `prepare_layers_roi`** (WindowServer 103), rcs 12/516, bcs 7/122; schermo 0% |
| `51267081388` (A10, stesso ramo) | `metal=si-servizio` con il nome del servizio corretto (pile del servizio a 15/40/90/200/400 s) e righe `m27aot-crash` nel rapporto | **adattatore e traccia dentro il servizio** (processi 157 e 324, «MTLCompilerService.originale»): caricati `MTLCompiler`, `GPUCompiler`, `libLLVM`, plugin e `libigc` (`dlopen` riusciti), «Compilation BEGIN»/«Compilation SUCCESS»; **a 15 e a 40 s dall'avvio il servizio sta compilando in `libigc`** (LLVM `ScalarEvolution`, poi vISA `preRA_Scheduler`/`PointsToAnalysis`), nessun segnale né errore; pipeline in WindowServer 5/0/1 da 50 a 60 s, 6/0/0 a 110 s. **Crash di WindowServer: `m27aot-crash[CursorAsset:103 uid 0] SIGSEGV(11) pc c+1122bfaf addr 0`**: puntatore nullo in `prepare_layers_roi`+0x125, non pila esaurita. Commit 1; rcs 15/1092, bcs 8/248; schermo 0% |
| `51267099977` (A10, stesso ramo) | `metal=si-con-fix65` (toglie solo fix39, tiene le variabili `CA_*`) | **nessun crash di WindowServer** (un solo processo, 104, per 25 min; in crash solo `mds`); pipeline 6/0/0; commit Metal sempre 1; **il motore 3D lavora fino alla fine: rcs 56/7440, bcs 177/3986**; schermo **100%**, 3 cambi: come `diagnosi`. Le chiamate al client `IntelAccelerator` tipo 2 (selettore 0xff) crescono per tutta la prova |
| `51284053822` (A13, ramo `prova/a13` = lavoro + motore 3D di D, `traccia=gt`) | `metal=si-ca`, `hml_ca=DIRTY_REGIONS hml_roi=1` (tiene solo `CA_DISABLE_DIRTY_REGIONS`) | **WindowServer cade lo stesso** (`prepare_layers_roi`+0x125, indirizzo 0x40); rcs 16/1368, bcs 8/248; schermo 0%. Analisi della funzione: legge `[rax + rdx*8]` con `rax` = `Renderer`→+0x8→+0x248 nullo (sotto) |
| `51284073957` (A13, stesso ramo) | `si-ca`, `hml_ca=OCCLUSION_CULLING` (solo `CA_DISABLE_OCCLUSION_CULLING`) | **nessun crash** (un solo WindowServer per 25 min), pipeline 6/0/0, commit Metal 1; rcs 97/10424, bcs 228/5708; schermo 100%: **è questa la variabile che evita il crash** |
| `51278869926` (A13, stesso ramo) | `si-ca`, `hml_ca=tutte hml_comp=1` (come `si-con-fix65` + traccia della composizione) | nessun crash di WindowServer; rcs 78/8844, bcs 210/4826; schermo 100%; **panic del kernel a ~20 min** «EL[0] was invalidated!!» (`IGHardwareCommandStreamer.cpp:64`, per D). Client dell'acceleratore per classe, chiamanti con le pile: Core Animation disegna in software (`SWContext`), un solo command buffer Metal (una cattura di SkyLight) |
| `51278885737` (A13, stesso ramo) | `si-ca`, `hml_ca=nessuna hml_comp=1` (come `si` + traccia) | come `si`: crash in `prepare_layers_roi` a ~150-180 s (registri: rax=0, rdx=0, rdi=0), rcs 12/516, bcs 7/122, schermo 0%; Core Animation usa `MetalContext` e cade al primo disegno, prima di qualunque commit |
| `51289527133` (A13, stesso ramo) | `si-ca`, `hml_ca=tutte hml_comp=1`, adattatore che riapre la console | traccia fino a 1200 s (prima si fermava a 120-180 s); nessun crash, rcs 82/8856, bcs 210/4910, schermo 100%; commit Metal 1 per tutta la prova; tipo 2 selettore 0x101 (`MPHWSync`) ~4 al secondo, `IOSurfaceClientLock/Unlock` ~40 al secondo |
| `51296814902` (A13, stesso ramo; letta da A16) | `si-ca`, `hml_ca=OCCLUSION_CULLING hml_comp=1` (la sola variabile buona, con la traccia della composizione) | nessun crash di WindowServer (in crash solo `mds`); rcs 83/8844, bcs 192/4910; schermo 100% dal 5° minuto; commit Metal 1 per tutta la prova (la cattura di SkyLight a 27 s, l'unico punto in cui Core Animation usa `MetalContext`: `copy_image_to_texture` dentro `MetalCompositeLayer`); per lo schermo **Core Animation disegna in software** (`SWContext::draw_elements` con `IOSurfaceClientLock`/`Unlock`, come con tutte le `CA_*`). Dispositivo Metal creato a 12 s; dopo 30 s nessuna chiamata ai metodi del driver |
| `51310121715` (A16, ramo `prova/a16` = lavoro + motore 3D di D, `traccia=gt`) | `si-ca`, `hml_ca=nessuna hml_comp=1 hml_roi=2 hml_cap=1` (capacità chieste al dispositivo, analisi `--campi`) | crash di WindowServer come sempre (`prepare_layers_roi`+0x125, indirizzo 0x20); rcs 12/516, bcs 5/122; schermo 0%. Analisi: il vettore nullo è di `CA::Render::Update`, non di `MetalContext` (sotto). Capacità: in parte (righe perse nella sezione della composizione, corretto) |
| `51314329592` (A16, stesso ramo) | `si-ca`, `hml_ca=nessuna hml_cap=1` (senza composizione) | stesso crash (indirizzo 0); rcs 12/516, bcs 7/122; schermo 0%; 302 righe di capacità |
| `51322092755` (A16, stesso ramo; rilancio di `51322057857`, macchina Intel) | `si-ca`, `hml_ca=nessuna hml_cap=1 hml_roi=2 hml_identita=MacBookPro15,2:Mac-827FB448E656EC26` (Mac finto solo per WindowServer) | **nessun crash, ma WindowServer non arriva a disegnare**: il thread principale resta nel kernel in `IOFBSetDisplayModeAndDepth` (selettore 4 del framebuffer, da `IOFBCreateSharedCursor` all'avvio di CoreDisplay) per tutta la prova; pipeline 6/0/0, commit 1, rcs 14/948, bcs 8/164, schermo 0%. Chi chiede l'identità: solo CoreDisplay (`board-id` in `VorpalBlade`, `hw.model` in `machine_is_hidpi`, `model` in `WSGLAssignUnitNumbers`), non QuartzCore né Metal |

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

**Analisi a tavolino del compilatore (B, 22/12; copia di macOS 27.3 già su GitHub, niente scaricato da Apple):**
- `MTLCompilerService` è il programma x86_64 originale di Apple (firma di piattaforma 27, non ricompilato da Anathema): per
  questo il suo crash non lascia righe `m27aot-crash`;
- **il servizio parte.** Nel registro di `51144628279` la compilazione del sorgente («frontend») riesce, poi il servizio cade
  sia per il calcolo sia per il disegno, anche con lo shader minimo: il guasto è nel passo «backend», quello che usa
  `libMTLIGCCompilerPlugin` e `libigc`. (Che il frontend giri in quel servizio è dedotto, non visto nel registro.)
- **escluso** il conflitto con la LLVM di macOS: il plugin e `libigc` usano solo libSystem, libc++, Foundation e libobjc;
- **escluse** le funzioni mancanti: macOS 27 cerca 17 funzioni `AIRNT*` che il plugin non ha, ma `GPUCompiler` le controlla
  tutte e la funzione di `MTLCompiler` (32023 e 32024) che chiama il plugin controlla le due che la riguardano
  (`AIRNTEmitPipelineImageWithModuleRef`, `AIRNTEmitDylibImageWithModuleRef`);
- i file esterni nominati dal plugin (`runtime.igc64.split`, `runtime.gpuencode.split`) stanno nei pacchetti già installati;
- **poco probabile** il formato degli shader: il plugin dichiara la versione di bitcode 3902 e `GPUCompiler` di macOS 27 la
  prevede (3600, 3702, 3901, 3902, 31001). Che la converta davvero bene non è provato (run `51165861662`);
- **CAUSA CONFERMATA: il plugin non si carica.** La diagnosi di A `51169832892` riporta l'errore di `dlopen`: architettura
  incompatibile, il file è `x86_64h` e serve `x86_64`. Nel registro di A `51157329505`, quando la compilazione fallisce dentro
  WindowServer, sono caricati `MTLCompiler`, `GPUCompiler`, il driver KBL e `libigdmd`, ma **non** `libMTLIGCCompilerPlugin`
  né `libigc`, che pure sono nel disco. Quel plugin è l'unico pezzo installato solo `x86_64h` (run `51170049925`): gli altri,
  compreso il driver ricostruito, sono `x86_64`. Spiegherebbe anche il crash del servizio (la funzione di `MTLCompiler` che
  chiama il plugin non controlla `AIRNTEmitPipelineImage` e `AIRNTInitCompilationContext`).
  (Che anche il crash del servizio nasca da qui resta dedotto.)
- **CORREZIONE RIUSCITA (run `51180607498`, NUC8, `metal=diagnosi`):** con il plugin portato a `x86_64` da
  `metal-plugin-generico.sh` si caricano plugin e `libigc`, e riescono le pipeline di calcolo e di disegno. WindowServer parte
  una volta sola e non si ferma più; schermo al 100% di punti accesi (prima 0%), cambiato però solo 3 volte. **Unita in
  `main`** (`metal-pezzi.sh`). In crash resta solo `mds` («Expected boot data disk to be non-null»): Anathema 0.1.0 monta
  quel volume prima di `mds` (loro #394), da verificare con la copia nuova (§ 3.5b);
- **blocco nuovo, nel nostro simulatore:** «rcs: troppi comandi, fermo (ciclo?)». In `hml-igd.c`, `gt_run` si ferma dopo 4
  milioni di comandi del primo lavoro vero di WindowServer. Due spiegazioni possibili, da distinguere: un indirizzo che non si
  traduce viene letto come zeri, cioè NOOP senza fine; oppure `MI_CONDITIONAL_BATCH_BUFFER_END` (0x36) e i salti con
  predicato, oggi ignorati, chiudono un ciclo. **Lo fa D**, che tiene il file: al limite scrivere profondità, indirizzo, numero
  di NOOP, salti e traduzioni fallite, poi correggere. Il simulatore comunque non disegna il 3D: il contenuto
  accelerato della scrivania si vedrà solo su una scheda vera.

Prossimi passi:
- **capire il crash di `MTLCompilerService` (lo fa A, § 6).** Da WindowServer si vede solo «connessione interrotta»: uno
  shader di prova compilato lì probabilmente darà lo stesso messaggio. Serve anche far uscire sulla console segnale, pila e messaggi di
  dyld di quel processo, e leggere gli appunti di hao (`metal/adapter`) sul compilatore degli shader da reindirizzare;
- **`metal=si` per ora non aggiunge niente:** WindowServer usa già Metal in `diagnosi`, quindi è probabile che si
  fermi nello stesso punto;
- la prova HD 530 `51089649322` (partita prima della correzione) conferma la causa: hwCaps+0x14 = 0, +0x38 = 3, dispositivo
  nil. Con il simulatore corretto non è ancora stata ripetuta.

**Metal fase 2b sul NUC8, `metal=si` (A2, 23/12; run nella tabella sopra):**
- con `main` (motore 3D vecchio) il simulatore si ferma ancora su «troppi comandi» e WindowServer resta lì, senza crash.
  Con il motore 3D di D (ramo `simulatore/kbl-edp`, `1ddcc47` e seguenti) **niente più «troppi comandi» né batch
  abbandonati**: la correzione di D va bene anche con macOS;
- **senza fix39/fix65 WindowServer compone con la GPU per 2-3 minuti, poi smette di mandare lavoro**: 12 lavori rcs e 7 bcs,
  poi nessuna scrittura in ELSP fino alla fine; il kernel non scrive nulla (nessun «hang», nessun reset). In `diagnosi` i
  lavori continuano a ritmo fisso per 25 minuti. Togliere solo fix65 (`si-con-fix39`) dà lo stesso risultato di `si`:
  conta che la composizione passi alla GPU, non le variabili `CA_*`;
- lettura: WindowServer ha 2-3 fotogrammi in volo e **aspetta che la GPU dica «finito»** per quelli già mandati. Il
  motore finge i comandi, quindi il «finito» arriva solo se il driver di Apple lo chiede con un comando che il simulatore
  esegue (PIPE_CONTROL, MI_FLUSH_DW, MI_STORE_DATA_IMM, MI_USER_INTERRUPT sì; **MI_ATOMIC, MI_SEMAPHORE_WAIT, MI_MATH,
  MI_LOAD_REGISTER_MEM oggi ignorati**). Che sia questo è un'ipotesi, non visto;
- il crash di WindowServer in QuartzCore (`prepare_layers_roi`) è uscito 1 volta su 3 prove senza fix39 (`51204534431`), non in
  `51214765503` né in `51214793271`: non si ripete sempre, forse legato allo stesso «finito» mancante (dati letti da
  memoria che la GPU non ha scritto). Da tenere d'occhio;
- client IGAccel: nei log si vedono solo le aperture fatte dall'adattatore (tipi 5 e 6, `IOServiceOpen` riuscito); quelle
  di WindowServer non sono registrate (l'adattatore guarda IOKit solo durante la sua creazione del dispositivo, e il
  kernel non le scrive). Schermo nero (0%) in `si` è atteso: il simulatore non disegna il 3D.

Proposte (A2), per chi tiene i file:
- **per D (`hml-igd.c`):** (1) unire in `main` il motore 3D del ramo (con macOS va); (2) nelle righe «gt lavori»
  aggiungere i contesti **finiti** (CSB «complete» mandati) e il numero di scritture in memoria (`gt_store`), e contare per
  tipo i comandi MI ignorati (ATOMIC, SEMAPHORE_WAIT, MATH, LRM, `gt_unknown`), con gli indirizzi degli ultimi; (3) se
  compaiono MI_ATOMIC o SEMAPHORE_WAIT negli ultimi lavori di WindowServer, eseguirli davvero (ATOMIC: somma/scrive in
  memoria; SEMAPHORE_WAIT: passa subito). Poi rilanciare `metal=si`, `traccia=gt`;
- **per A (`HMLMetalAdattatore/`):** in `si` tenere attiva per tutta la vita di WindowServer (non solo alla creazione a
  mano) la registrazione di `IOServiceOpen` (tipi dei client IGAccel) e contare i command buffer Metal mandati e finiti
  (`commit`, `addCompletedHandler`/`waitUntilCompleted`), così si vede se WindowServer aspetta la GPU;
- **per A3 (workflow):** nessuna modifica necessaria; `si-con-fix39` basta per separare fix39 da fix65.

**Traccia leggera dell'adattatore in `metal=si` (A4, 23/12; run nella tabella sopra):**
- l'adattatore ha un modo leggero, `HML_METAL_TRACCIA=1` (`si`, `si-con-fix39`; `=2` in `diagnosi`, insieme alla diagnosi di
  prima): niente dispositivi creati a mano né compilazioni di prova; per tutta la vita di WindowServer scrive righe
  «HMLMetal[WindowServer]: traccia ...»: ogni `IOServiceOpen` (classe, tipo, esito), le chiamate `IOConnectCall*Method`
  contate per client e selettore ogni 30 s (e quelle ferme nel kernel ogni 10 s), `IOConnectMapMemory64`,
  `IOConnectSetNotificationPort`, i command buffer Metal (`commit`, `commitAndWaitUntilSubmitted` e gli altri commit,
  programmati, finiti, in attesa, `waitUntil*`, eventi) ogni 10 s, e le **pile di tutti i thread** a 45, 150, 300, 600 e
  1200 s. Nel rapporto: sezione «Metal: traccia dell'adattatore in WindowServer»;
- **l'ipotesi «command buffer mandati e mai finiti» non regge, almeno per WindowServer:** in `si` e anche in `diagnosi`
  WindowServer fa **un solo commit Metal** nei primi 3-4 minuti (`commitAndWaitUntilSubmitted`, all'avvio), ed è finito.
  Il lavoro che il simulatore vede sui motori rcs e bcs (che in `diagnosi` continua per 25 minuti) non viene dai command
  buffer Metal di WindowServer: forse dal kernel (contesti dei client IGAccel, copie dello schermo) o da altri processi;
- **dove si ferma WindowServer in `si`:** a 45 s un thread di lavoro è dentro `CA::OGL::MetalContext::create_pipeline_state`
  → `-[MTLCompiler newRenderPipelineStateWithDescriptor...]` → `MTLCompilerScheduler::buildRequest`, in attesa di un altro
  thread fermo in `xpc_connection_send_message_with_reply_sync`: **la pipeline di disegno di Core Animation aspetta la
  risposta di `MTLCompilerService`**, che non arriva (nessun crash del servizio registrato). In `diagnosi` la compilazione
  è nel processo (`MTL_MONOLITHIC_COMPILER=1`, `HML_METAL_INTERNO=1`) e riesce; in `si` queste variabili non ci sono e la
  compilazione va al servizio. Il thread principale e il thread `com.apple.coreanimation.render-server` sono fermi a
  ricevere messaggi (normale);
- a 150 s (`51243957092`) i thread in attesa del compilatore non ci sono più, ma WindowServer non fa altri commit: dopo la
  compilazione non disegna con Metal;
- **WindowServer va in crash in `si` 3 volte su 3** con la traccia (A2: 1 su 3 senza), a 120-185 s, sempre in QuartzCore
  `CA::OGL::prepare_layers_roi` ↔ `LayerNode::prepare_sublayers_roi_if_needed`, ripetuti nella pila (ricorsione, forse
  pila esaurita o albero dei layer rovinato). Che la traccia lo renda più frequente non si può escludere;
- dopo il crash il nuovo WindowServer resta **dentro il kernel** nel selettore 4 del client `AppleIntelFramebuffer` (tipo 0)
  e non apre più l'acceleratore: il framebuffer non si riprende;
- client aperti da WindowServer (classe/tipo): `IntelAccelerator` 2 (3 aperture, solo selettori ≥ 255), 4 (6-7; il selettore 3
  asincrono), 5 (il dispositivo: selettore 0xc 57 volte, 9 rifiutato), 6 (selettore 0 decine di volte), 8 (1-3 aperture:
  0 asincrono, 1, 2, 5, una volta sola); `AppleIntelFramebuffer` 0 (selettore 0xd centinaia di volte al minuto dopo 1-2
  minuti), `IntelFBClientControl` 2, `AppleGPUWrangler`, `IOSurfaceRoot`, IOHID. Nessun client `IntelAccelerator` di
  tipo 9;
- difetto della traccia, corretto dopo le prove (non ancora provato): le pile si leggevano anche dei thread che girano
  dentro il kernel; con il secondo WindowServer fermo nel framebuffer la lettura non tornava più e la traccia taceva da
  45 s. Ora un thread che, sospeso, resta «in esecuzione» per 100 ms viene segnato «in esecuzione nel kernel» senza pila;
- metodi delle classi di Metal di macOS 27 (solo nomi): `_MTLCommandQueue` ha `submitCommandBuffers:count:`,
  `commitCommandBuffer:wake:`, `completeCommandBuffers:count:`, `commandBufferDidComplete:startTime:completionTime:error:`;
  `MTLIGAccelCommandBuffer` del driver ha solo `commit`.

Prossimi passi (A4):
- provare `si` con la compilazione nel processo (`MTL_MONOLITHIC_COMPILER=1` e `HML_METAL_INTERNO=1` anche in `si`, come
  in `diagnosi`): se WindowServer smette di aspettare `MTLCompilerService`, si vedrà se compone davvero con Metal (tanti
  commit) e se allora i command buffer finiscono. Serve una riga in più nel passo Metal del workflow (A3), per esempio un
  valore `si-compilatore-interno`;
- capire perché `MTLCompilerService` non risponde in `si` (in `diagnosi` il servizio riceve l'adattatore con
  `--xpc-ambiente`, in `si` no): mettere l'adattatore anche nel servizio in `si`, per vederne caricamenti, segnali e pila;
- il crash in `prepare_layers_roi`: se ricapita con la compilazione nel processo, guardarne la profondità della pila.

**Il compilatore degli shader in `metal=si` (A10, 23/12; run nella tabella sopra):**
- valori nuovi di `metal` (passo Metal di `prova-igpu-macos.yml`): **`si-compilatore-interno`** (come `si`, più
  `MTL_MONOLITHIC_COMPILER=1` e `HML_METAL_INTERNO=1` per WindowServer), **`si-servizio`** (come `si`, più l'adattatore con la
  traccia dentro `MTLCompilerService`: il suo eseguibile è sostituito da `HMLLanciatoreCompilatore`, nostro, che manda lo
  stderr sulla console, scrive l'ambiente ricevuto, aggiunge `DYLD_INSERT_LIBRARIES` e passa con `execve` all'originale,
  tenuto accanto come «MTLCompilerService.originale»; il workflow aggiunge da solo `anx_dyld_flags=255` agli argomenti di
  avvio), **`si-con-fix65`** (toglie solo fix39). In questi tre WindowServer ha anche `HML_METAL_SONDA=1`: ogni 2 s guarda
  i processi del compilatore (nascita, fine, stato, utente, thread, ambiente). In tutti i valori la traccia conta ora le
  pipeline create dal dispositivo («traccia pipeline a N s (riuscite/fallite/in corso)»). `diagnosi` e gli altri valori
  hanno lo stesso disco di prima (il lanciatore non va nella radice dei pezzi). File: `HMLMetalAdattatore/lanciatore.c`,
  `adattatore.c`, `build.sh`, `stub/libSystem.B.tbd`, `metal-pezzi.sh`, `metal-installa.py` (`--xpc-lanciatore`);
- **`MTLCompilerService` risponde, ma piano.** Con il compilatore dentro WindowServer o nel servizio il risultato è lo
  stesso: 6-7 pipeline di disegno di Core Animation riuscite, nessuna fallita; una richiede da 30 a 90 s (una sola CPU
  virtuale, `cpus=1`; a 45 s il thread è nelle ottimizzazioni LLVM di `libigc`). Il thread di WindowServer «in attesa di
  `MTLCompilerService`» visto da A4 a 45 s aspettava questa compilazione lunga, non un servizio fermo: a 150 s non c'era più;
- **perché finora l'adattatore non entrava nel servizio:** (1) l'ambiente messo nell'Info.plist del servizio XPC non
  arriva al processo (il lanciatore riceve solo `XPC_SERVICE_NAME`): launchd non lo usa per questo servizio; (2)
  `MTLCompilerService` è un programma di piattaforma di Apple e la politica di dyld di Anathema (`AnathemaAMFI`,
  `tools/m27/kext/AnathemaAMFI/policy.c` della beta1) ai programmi di piattaforma o con hardened runtime non dà le variabili
  `DYLD_`; WindowServer invece è tradotto da m27aot e firmato ad hoc, per questo l'adattatore vi entra. Con l'argomento
  di avvio `anx_dyld_flags=255` (tutti i permessi a tutti i programmi non set-id) e il lanciatore l'adattatore entra anche
  nel servizio. Solo per le prove: rilassa un controllo di sicurezza;
- **il crash di WindowServer in `prepare_layers_roi` non dipende dal compilatore:** arriva anche con la compilazione dentro
  WindowServer, poco dopo che le pipeline sono pronte (100-125 s): è il primo disegno vero di Core Animation con Metal che
  cade. Anche i commit restano 1 e il lavoro del motore 3D è lo stesso (rcs 12/516, bcs 7/122) in tutte e due le prove;
- **dentro il servizio (`51267081388`)**: con il lanciatore e `anx_dyld_flags=255` l'adattatore e la traccia girano in
  `MTLCompilerService`: carica MTLCompiler, GPUCompiler, LLVM, il plugin Intel e `libigc` senza errori, scrive
  «Compilation SUCCESS», e le sue pile a 15 e 40 s dall'avvio sono nelle ottimizzazioni di `libigc` (LLVM e vISA). Nessun
  segnale, nessun messaggio di dyld. **Causa della «mancata risposta»: nessuna, il servizio risponde; una pipeline di
  Core Animation costa 30-90 s di compilazione con una CPU sola.** Non serve una correzione per il compilatore;
- **il crash di WindowServer è un puntatore nullo**: `m27aot-crash[CursorAsset:103 uid 0] SIGSEGV(11) pc c+1122bfaf addr 0`
  (la riga del runtime di m27aot, ora nel rapporto), cioè lettura all'indirizzo 0 in `CA::OGL::prepare_layers_roi`+0x125,
  dentro la catena `prepare_layers_roi` ↔ `prepare_sublayers_roi_if_needed`; non è una pila esaurita. «CursorAsset» è il
  nome dell'immagine tradotta il cui gestore ha scritto la riga (WindowServer gira come utente 0);
- **il crash dipende dalle variabili `CA_*` (fix65), non da fix39 né dal compilatore (`51267099977`):** togliendo solo fix39
  e tenendo le cinque variabili `CA_*` WindowServer non cade per 25 minuti, il motore 3D lavora fino alla fine (rcs 56/7440,
  bcs 177/3986) e lo schermo è al 100%, come in `diagnosi`. Con A2 (`si-con-fix39`, cioè senza `CA_*`) si fermava come
  `si`. «roi» è la regione da ridisegnare: la variabile probabilmente decisiva è `CA_DISABLE_DIRTY_REGIONS` (non provato);
- anche qui WindowServer fa **un solo commit di command buffer Metal**: il lavoro sui motori non passa dai command buffer
  Metal che la traccia conta. Crescono invece per tutta la prova le chiamate al client `IntelAccelerator` tipo 2 (selettore
  0xff), quindi la composizione sembra andare per un'altra strada (da capire);
- la sonda da WindowServer (`HML_METAL_SONDA=1`) non vede mai i processi del compilatore, neanche dal percorso: probabilmente
  il sandbox di WindowServer non lascia elencare gli altri processi (non verificato). Le informazioni sul servizio ora
  vengono da dentro (lanciatore e adattatore).

Prossimi passi (A10):
- per WindowServer con Metal senza crash: provare `si` con una sola delle variabili `CA_*` alla volta (prima
  `CA_DISABLE_DIRTY_REGIONS`, poi `CA_DISABLE_OCCLUSION_CULLING`), con un valore `metal` per ciascuna o un valore che legga
  l'elenco dall'input `argomenti`; poi capire perché `prepare_layers_roi` trova un puntatore nullo (un livello del cursore
  senza contenuto? dati che la GPU finta non ha scritto?);
- capire da dove viene il lavoro dei motori se i commit Metal restano 1: nella traccia contare per selettore le chiamate dei
  client `IntelAccelerator` tipo 2 e 4 nel tempo (invio di lavoro 2D/blit?) e scrivere i nomi delle classi dei command
  buffer usati da Core Animation;
- `si-servizio` resta utile per guardare dentro `MTLCompilerService`; `anx_dyld_flags=255` vale solo per le prove. Per
  compilare meno a lungo si potrebbe dare alla macchina virtuale più di una CPU (`cpus=1` negli argomenti di avvio della
  copia: non è nostro, da chiedere a chi tiene la chiavetta).

**Variabili `CA_*` e percorso della composizione in `metal=si` (A13, 23/12; run nella tabella sopra):**
- valore nuovo `metal=si-ca` (passo Metal di `prova-igpu-macos.yml`): come `si` (toglie fix39 e fix65), ma tiene le variabili
  `CA_*` di fix65 scritte nell'input `argomenti` come `hml_ca=NOME,NOME` (nome intero o la sua fine, `tutte`, `nessuna`);
  `hml_comp=1` accende la traccia della composizione (`HML_METAL_COMPOSIZIONE=1`), `hml_roi=1` l'analisi del crash in
  QuartzCore (`metal-roi.py`). Questi pezzi si tolgono dagli argomenti di avvio ma passano nel rilancio su un'altra macchina
  (nessun input nuovo: restano 17 su 25). In `si-ca` lo stderr di WindowServer va sulla console: m27aot vi scrive i registri
  del processore quando un programma cade. `metal-installa.py --tieni-ca`. Gli altri valori hanno lo stesso disco di prima;
- **la variabile che evita il crash è `CA_DISABLE_OCCLUSION_CULLING`**: tenendo solo lei (`51284073957`) WindowServer non
  cade in 25 minuti (un solo processo), rcs 97/10424, bcs 228/5708, schermo 100%, come `si-con-fix65`. **Con solo
  `CA_DISABLE_DIRTY_REGIONS` (`51284053822`) cade lo stesso** (stesso punto, indirizzo 0x40), rcs 16/1368, bcs 8/248, schermo
  0%. Con tutte (`51278869926`, `51289527133`) nessun crash; con nessuna (`51278885737`) crash come `si`;
- **perché `prepare_layers_roi` legge un puntatore nullo** (`metal-roi.py` sulla cache x86_64 di macOS 27 della copia, solo
  distanze e nomi; registri dallo stderr di WindowServer): l'istruzione a +0x125 legge 8 byte da `[rax + rdx*8]` (un elemento
  di un vettore); `rax` viene da `[rcx + 0x248]`, `rcx` da `[r12 + 0x8]` e `r12` è il primo argomento (`Renderer&`): cioè
  `renderer->(+0x8)` (il contesto di disegno) `->(+0x248)` è un vettore **mai creato (nullo)**, letto all'indice `rdx` (0 in
  `51278885737`: rax=0, rdx=0; 8 in `51284053822`: indirizzo 0x40). Poco prima la funzione controlla un bit del contesto
  (`[rcx+0x56b] & 4`), che `rdx` non sia zero e lo confronta con un limite: il conteggio dice che il vettore ha elementi ma il
  vettore non c'è. Il contesto in quel momento è `CA::OGL::MetalContext` (vedi sotto): con l'occlusione attiva Core Animation
  passa da questo calcolo delle regioni per strato e trova una tabella del contesto Metal che il nostro driver (o la sua
  mancanza di qualche capacità) non ha fatto riempire. Il nome della tabella non si vede (funzioni interne di QuartzCore senza
  nome esportato);
- **chi sono i client dell'acceleratore** (dal registro di IOKit, a 60 s; `IOObjectGetClass` sulla connessione non funziona,
  0xe00002c2): tipo 2 = `IGAccel2DContext`, tipo 4 = `IOAccelDisplayPipeUserClient2`, tipo 5 = `IGAccelDevice`; il 6 (aperto da
  `IOAccelSharedCreate`) e l'8 (da `IOAccelCommandQueueCreateWithQoS`) sono con ogni probabilità `IGAccelSharedUserClient` e
  `IGAccelCommandQueue`, le classi che si vedono per `SecurityAgent`, che apre anche due code di comandi Metal sue;
- **il «selettore 0xff» del tipo 2 sono i metodi propri di `IGAccel2DContext`** (0x100 e oltre), usati dal plugin
  `IOAccelerator2D` che CoreDisplay carica per il suo motore di copia (`IOPSAllocateBlitEngine`): 0x100 = `SetSurface`
  all'avvio (13 volte), 0x102 = la copia `IOFBBlitSurfaceCopy` (1 volta, all'avvio, rifiutata), **0x101 = `MPHWSync`**, chiamato
  da `CGXReleaseDisplayDeviceSurface` ← `CDDisplay::present_update` a ogni aggiornamento dello schermo: circa 100-135 ogni
  30 s per tutta la prova (3837 in 20 min). Non è un invio di comandi Metal né del vecchio GL: è l'attesa che il motore di
  copia 2D abbia finito, prima che CoreDisplay riprenda la superficie dello schermo;
- **WindowServer non compone con Metal**, né con tutte le `CA_*` né senza: in tutte le prove fa **un solo command buffer
  Metal** (a 40 s), che viene da `CaptureSurfaceMetal::Populate` → `WSRedrawWindowsToDestinationAndRegion` →
  `CompositorMetal::composite` → `MetalContext::Flush` di SkyLight (una cattura dello schermo), sulla sua coda Metal
  (`MTLIOAccelCommandQueue`, client tipo 8, creata da `MetalContext::InitCommandQueue` di `CompositorMetal::new_compositor`;
  `submitCommandBuffers:count:` → `IOAccelCommandQueueSubmitCommandBuffers`, selettore 1, una volta). Dopo, i metodi dei
  command buffer e degli encoder del driver e delle code di Metal (639 metodi contati in 21 classi: `MTLIGAccel*`, `MTLIOAccelCommand*`,
  `_MTLCommand*`) non sono più chiamati: dopo 60 s solo domande al dispositivo per le compilazioni delle pipeline (fino a ~120
  s), poi 0 chiamate ogni 30 s (righe visibili: 150 s e da 630 a 1200 s). Con le `CA_*` il server di Core Animation disegna **in software** (`CA::OGL::SWContext::draw_elements`
  dentro `render_layers`/`ImagingNode::render`, con `IOSurfaceClientLock`/`Unlock` ~40 volte al secondo: 42359 in 20 min),
  poi CoreDisplay presenta con `present_update` e la sincronizzazione 2D (0x101). Senza le `CA_*` (`51278885737`) Core
  Animation usa `CA::OGL::MetalContext` (`copy_image_to_texture`, `bind_image`, `create_pipeline_state`) ma cade nel primo
  disegno, prima di qualunque commit;
- quindi il lavoro dei motori rcs/bcs che il simulatore vede in `si-con-fix65` **non sono command buffer Metal di
  WindowServer**: con ogni probabilità sono le code Metal di altri processi (`SecurityAgent`, `loginwindow`, che disegnano le
  loro finestre con Metal: `IGAccelCommandQueue`) e le sincronizzazioni del contesto 2D. Non verificato con certezza: la traccia
  gira solo in WindowServer;
- **difetto della traccia trovato e corretto:** dopo 2-3 minuti la console viene revocata (cambio di sessione) e da lì le righe
  dell'adattatore non arrivavano più al registro seriale (per questo tutte le tracce di A4 e A10 finivano a 120-180 s). Ora
  l'adattatore riapre la console (come fa m27aot): in `51289527133` la traccia arriva a 1200 s;
- nel simulatore: in `51278869926` **panic del kernel a ~20 min**: `"EL[0] was invalidated!!" @IGHardwareCommandStreamer.cpp:64`
  (dall'interrupt del framebuffer, processo `SecurityAgent`): una lista di esecuzione (execlist) che il driver trova
  invalidata; non ripetuto nelle altre tre prove lunghe. **Per D.**
- **più CPU (`cpus=1`):** con l'input `argomenti` no. Gli argomenti in più si aggiungono **dopo** quelli di `xargs.txt` e il
  kernel prende la **prima** occorrenza (`PE_parse_boot_argn` di XNU esce al primo nome trovato), quindi `cpus=4` aggiunto non
  conta; in più QEMU parte con `-smp 1` (passo «macOS 27 con la finta...», non del passo Metal) e `cpu_qemu` cambia solo `-cpu`.
  Servirebbero: togliere `cpus=1` da `xargs.txt` in `chiavetta-intel.sh` (per esempio con un `HML_CPUS`) e `-smp N` nel passo
  di QEMU. Nella documentazione di Anathema beta1 (`PROGRESS.md`): con `-smp 2`/`-smp 4` il desktop arriva, ma un avvio su tre
  con `-smp 4` si è fermato con «IPI timeout»; per questo le loro chiavette tengono `cpus=1`. Nessuna prova fatta.

Prossimi passi (A13):
- `metal=si` con la sola `CA_DISABLE_OCCLUSION_CULLING` è il primo WindowServer stabile senza fix39 (si può proporre come
  fix65 ridotta), **ma non compone con Metal**: Core Animation disegna in software. Per avere Metal davvero bisogna togliere
  anche quella variabile e capire quale tabella del `MetalContext` resta vuota: guardare le funzioni chiamate dalla funzione
  (per esempio quelle che riempiono `+0x248` nel costruttore del contesto) e le capacità chieste al dispositivo
  (`MTLIGAccelDevice`, `featureProfile`, `supportsFamily:`) prima del crash;
- contare le code Metal degli altri processi (`SecurityAgent`, `loginwindow`): l'adattatore entra solo in WindowServer;
- per D: il panic «EL[0] was invalidated».

**Chi deve riempire il vettore nullo e le capacità del dispositivo (A16, 23/12; run nella tabella sopra):**
- strumenti nuovi (solo `metal=si-ca`): `hml_roi=2` fa anche `metal-roi.py --campi` (simboli di QuartzCore da `LC_SYMTAB`: 13262
  funzioni con nome; in tutta QuartzCore le scritture che coprono +0x218, +0x240…+0x258 e +0x56b, le condizioni e i selettori
  prima di ognuna, i selettori di `CA::OGL::MetalContext` e di `new_metal_context`); `hml_cap=1` (`HML_METAL_CAPACITA=1`)
  avvolge ogni metodo con ritorno non void delle classi del dispositivo (`MTLIGAccelDevice` 133, `MTLIOAccelDevice` 66,
  `_MTLDevice` 593) e scrive per ognuno le prime risposte diverse con argomenti e chiamante, `respondsToSelector:` e
  l'identità chiesta (sysctl `hw.*`, proprietà del registro, con chiamante); `hml_finta=sel/arg/valore,...` cambia una
  risposta e `hml_identita=MODELLO:BOARD-ID` dà a WindowServer un Mac finto (tutte e due **solo per le prove**). La console
  del simulatore cambia le lettere accentate: «capacità» nel registro è «capacitC »;
- **il vettore a +0x248 non è del contesto Metal.** In `prepare_layers_roi` `Renderer`+0x8 è il `CA::Render::Update` del
  fotogramma (l'aggiornamento dell'albero dei layer), non `CA::OGL::Context`: lo dicono le scritture. +0x248 lo inizializza
  `CA::Render::Update::Update` (16 byte a zero) e lo scrive solo `Update::finalize_backdrop_invalidations` (+0x70), che se c'è
  lo scorre facendo `Shape::unref` su ogni elemento e poi lo rimette a posto; il bit `[+0x56b] & 4` lo accende **sempre
  `finalize_backdrop_invalidations`** (+0x13e, alla fine); il conteggio che il crash confronta è +0x218 (4 byte), scritto da
  `CA::Render::Updater::prepare_layer` e diminuito da `_CARenderUpdateRemoveContextNode`, letto 5 volte in
  `finalize_backdrop_invalidations`. Quindi: è la **lista delle invalidazioni dei backdrop** (i layer di sfocatura e
  trasparenza, `CABackdropLayer`) dell'aggiornamento; quando l'occlusione è attiva `prepare_layers_roi` la legge dopo il
  «finalize» con un conteggio diverso da zero e la trova vuota. `MetalContext` non scrive +0x248 né +0x56b in nessun punto
  (in `MetalContext` +0x248 è solo un byte in `start_command_buffer`). **Nessuna domanda al dispositivo precede quelle
  scritture**: in `finalize_backdrop_invalidations` e `add_backdrop_invalidations` ci sono solo operazioni sulle forme
  (`Shape::ref/unref/intersect`, `shape_union`, `invalidate_backdrops`). Perché il conteggio non è zero con la lista vuota
  non è ancora visto (servirebbe il racconto completo di `Updater::prepare_layer`, 0x9000 byte);
- **cosa chiede Core Animation al dispositivo** (statico): `new_metal_context` chiede `isFramebufferReadSupported`,
  `maxTextureHeight2D`, `minConstantBufferAlignmentBytes`, `supportsNativeHardwareFP16`, `supportsRasterOrderGroups`,
  `supportsSIMDGroup`, `supportsSIMDReduction`, `supportsSIMDShuffleAndFill`, `supportsTileShaders`, `supportsYCBCRFormats12`,
  `supportsYCBCRPackedFormats12`, `vendorName`; `MetalContext` chiede `supportsBufferlessClientStorageTexture`,
  `supportsDestination:`, `supportsExtendedXR10Formats`, `supportsLossyCompression`, `maxTotalThreadsPerThreadgroup`,
  `registryID`, `isCapturing`. Nessun `supportsFamily:`, `supportsFeatureSet:`, `maxBufferLength`, `hasUnifiedMemory`,
  `location`, `isLowPower` da `CA::OGL` (`supportsFamily:` e `isLowPower`/`isRemovable` solo in `CAMetalLayer`);
- **risposte (dinamico, nel simulatore):** `supportsFamily:` Mac2 (2002) = 1, Apple1/3/5/7/9 (1001…1009) = 0, come su un Mac
  Intel; `featureProfile` 0x2712; `argumentBuffersSupport` 1 (livello 2); `readWriteTextureSupport` 1 (livello 1);
  `maxBufferLength` 2 GB; `recommendedMaxWorkingSetSize` 1,5 GB; `maxThreadgroupMemoryLength` 64 KB; `isFramebufferReadSupported`
  1; `maxTextureWidth2D/Height2D` 16384; `isHeadless`/`isRemovable` 0; `supportsSIMDGroup`, `supportsSIMDReduction`,
  `supportsArrayOfTextures`, `supportsBufferlessClientStorageTexture` 1 quando li chiede Core Animation. **Anomalia (da
  verificare su un Mac vero):** `_MTLDeviceFeatureQueries initWithDevice:` (Metal, alla nascita del dispositivo) chiede circa
  160 `supports*` e quasi tutti rispondono 0 dalla classe base `_MTLDevice` (il driver di Tahoe non li ha), anche alcuni che
  poco dopo valgono 1 (`supportsSIMDGroup`, `supportsArrayOfTextures`…); 0 anche `supportsRasterOrderGroups`,
  `supportsNativeHardwareFP16`, `supportsArgumentBuffers`, `supportsBCTextureCompression`, `supportsLayeredRendering`,
  `supportsNonUniformThreadgroupSize`, che su un Mac Intel Mac2 (Iris Plus 655 dei MacBook Pro 2018, UHD 630 dei Mac mini 2018)
  ci si aspetta veri secondo le tabelle pubbliche di Apple (non visto su un Mac vero). Nessuna di queste risposte porta al
  vettore nullo (sopra), quindi **nessuna correzione provata con `hml_finta`**;
- **identità del Mac (indizio di A12):** in WindowServer `hw.model`, `board-id` e il `model` della piattaforma li chiede solo
  CoreDisplay (`machine_is_hidpi`, `VorpalBlade`, `WSGLAssignUnitNumbers`); QuartzCore ha la stringa `hw.model` ma non la
  chiede in questa prova, Metal no. Con il MacBookPro15,2 finto (`51322092755`, una prova) WindowServer resta fermo nel
  kernel nel cambio di modo dello schermo (selettore 4 del framebuffer) all'avvio e non disegna: forse CoreDisplay sceglie
  un modo HiDPI che il framebuffer simulato non regge. L'identità finta **non** risolve e qui peggiora.

Prossimi passi (A16):
- capire chi tiene +0x218 diverso da zero con la lista dei backdrop vuota: racconto intero di `Updater::prepare_layer` (le
  due scritture a +0x73dc e +0x8e57) e di `finalize_backdrop_invalidations` (+0x70: che valore scrive), con `metal-roi.py`
  (aggiungere i nomi a `RACCONTA`); nell'adattatore si può leggere l'`Update` al crash (registri già sullo stderr);
- controllare su un Mac Intel vero (o in una macchina virtuale con Tahoe) le risposte di `_MTLDeviceFeatureQueries` (qui
  quasi tutte 0) e di `supportsRasterOrderGroups`: se lì sono 1, il driver di Tahoe le dava da una tabella di Metal di Tahoe
  che Metal di macOS 27 non ha più;
- `hml_identita`: se serve per il video (A12), provarla senza il modello (solo `board-id`) per vedere se il blocco del
  framebuffer viene da `machine_is_hidpi`.

**A18: chi sceglie il disegno in software dello schermo (23/12; ramo `prova/a18`, strumenti in `main`):**
- **strumenti** (solo prove, tutti sotto `metal=si-sw`, che fa come `si-ca` con gli stessi pezzi `hml_*`, `si-ca` non cambia):
  `metal-sw.py` guarda nella cache x86_64 di macOS 27 SkyLight, CoreDisplay, QuartzCore e IOPresentment (nomi, chi
  chiama chi, racconto delle funzioni che scelgono, blocchi di `dispatch_once`, preferenze lette e stringhe vicine; solo
  nomi e distanze); `hml_pref=1` (`HMLMetalAdattatore/preferenze.c`) scrive le preferenze che CoreDisplay, SkyLight e
  Metal leggono, i formati di `os_log` di CoreDisplay, SkyLight e IOPresentment, l'acceleratore che CoreDisplay dà per lo
  schermo (`CGXAcceleratorForDisplayDevice`) e lo stato di CoreDisplay (`CoreDisplay_CopyCurrentState`, in un processo
  figlio); `hml_pref=2` in più risponde con l'IOAccelerator quando CoreDisplay dà 0; `hml_cd=K=V,...` scrive chiavi in
  `com.apple.CoreDisplay.plist` (`metal-installa.py --coredisplay`). Il figlio cade a volte in `_os_log_preferences_refresh`
  (SIGBUS, si vede come `m27aot-crash[CursorAsset:...]` con un pid diverso da WindowServer): è il figlio, non WindowServer;
- **a scegliere il software è SkyLight, non Core Animation e non `CA_DISABLE_OCCLUSION_CULLING`.** Lo schermo lo compone
  `CompositorSW`: `layer_blit_entry_block` lo manda in coda solo il blocco di `CompositorSW::CompositeLayersToDestination`,
  e da lì `layer_blit_entry` → `layer_blit_byte` → `CGLayerKitFetch` → `CARenderOGLRender` fa disegnare a Core Animation
  il contenuto delle finestre in memoria (`CA::OGL::SWContext`). Il compositore lo dà `WSGetCompositorForAccelerator`
  (chiamata da `CDDisplay::compositor()` con `CDDisplay::accelerator()` = `CGXGLDisplayDeviceAccelerator`): va a
  `WSGetCompositorMetal` solo se l'acceleratore dello schermo non è zero e se `WSSystemCanCompositeWithMetal` ha detto
  sì (scorre `MTLCopyAllDevices` e chiede solo `isHeadless`, qui 0, quindi sì). **CoreDisplay dà acceleratore 0 per lo
  schermo** per tutta la prova (`CGXAcceleratorForDisplayDevice` = 0, ~70 volte al secondo, run `51386849244`). La cattura
  dello schermo usa invece il compositore Metal (l'unico command buffer di WindowServer);
- **anche il crash di `prepare_layers_roi` è su questa strada** (detto ad A17): nella pila del crash di `51278885737`
  (`hml_ca=nessuna`) sotto `prepare_layers_roi` ci sono `CA::OGL::Renderer::render` ← `CARenderOGLRender` ←
  `CGLayerKitFetch` ← `layer_blit_byte` ← `layer_blit_entry`, cioè il disegno in software di `CompositorSW`;
- **perché l'acceleratore è 0:** la presentazione è quella vecchia (`CoreDisplay::Display::Present` →
  `CGXReleaseDisplayDeviceSurface` → `MPHWSync` del motore 2D; `present_update` ha la strada «legacy»), la strada di
  IOPresentment non si usa. Stato di CoreDisplay (`51370285865`): **`IsIOPEnabled` = no**, `IsWSAAEnabled` = sì,
  `IsMetalUsed` = sì; `CoreDisplay_UseIOPresentment()` = 0. Le chiavi lette da CoreDisplay (`GetBoolCFPreference`, dominio
  `com.apple.CoreDisplay`) sono `enableWSAA`, `enableWSAA_onIG/_onAMD/_onNVIDIA/_onAPV`, `useIOP`, `useIOP_onIG/...`,
  `useIOP_gamma_on*`, `useMetal` e altre ~90, tutte assenti con `si-sw`. `update_gl_acceleration` di CoreDisplay chiede
  `UseIOPresentment()` prima di dare l'accelerazione allo schermo (quando il byte +0x12e del dispositivo è 1). Con
  `useIOP`, `useIOP_onIG`, `enableWSAA`, `enableWSAA_onIG` a sì (`51370116143`) CoreDisplay le legge (sì) ma `IsIOPEnabled`
  resta no e lo schermo resta in software: la causa l'ha trovata D nel sorgente di Anathema, **fix40** in `gen_cache.py`
  fa rispondere sempre «no» a `CoreDisplay::UseIOPresentment()` nella cache (la prima istruzione della funzione manca
  anche nel mio racconto). Forzare l'acceleratore dello schermo (`hml_pref=2`, `51386881735`: 0 → la porta
  dell'IOAccelerator, decine di migliaia di volte) **non basta**: lo schermo resta a `CompositorSW`, nessun crash, commit
  Metal sempre 1. Il perché è nel racconto intero di `CGXGLDisplayDeviceAccelerator` (`51399552968`): dopo un
  acceleratore diverso da 0 guarda anche il byte +0x133 del dispositivo (l'accelerazione «OpenGL» dello schermo, che mette
  `CGXSetOpenGLAcceleration`/`update_gl_acceleration` di CoreDisplay, cioè di nuovo `UseIOPresentment()`), e prima ancora
  `WSMetalCompositorEnabled`. `UseIOPresentment()` calcola una volta sola i fornitori delle GPU dai servizi
  `IOFramebuffer` (`GetSystemGPUVendors`) e li confronta con le preferenze `useIOP*`; con fix40 non ci arriva;
- IOPresentment, all'avvio di CoreDisplay: «Valid ADGC node found», «AGDC Plane Scaler/Pipeline Scaler/Linearization/Gamma
  successful», «Successfully created presentment object», ma anche **«Warning: Unable to acquire capabilities for
  %#llx:%#llx:%#llx, return code: %#x»** (`IOPresentmentCapabilities::...Create`+0x249, due volte; solo il formato, i valori
  non si vedono). La `IOAccelDisplayPipe` (client tipo 4) si apre, `CopyCapabilities` (selettore 2) riesce, una delle
  sette creazioni (selettore 0) risponde 0xe00002c5. A tavolino (`51399552968`): l'avviso lo scrive
  `IOPresentmentCapabilities::IOPresentmentCreateCapabilities` quando `__gatherCapabilities` restituisce un codice diverso
  da 0 (0x821 vuol dire «in corso, riprova»); `__gatherCapabilities` fa `__GatherAGDCLogicalDeviceCapabilities` e poi
  `__GatherAGDCDisplayPipelineCapabilities` (le domande AGDC al framebuffer, `IntelFBClientControl` selettori 0x921,
  0x925, 0x988, 0x711). Quale delle due dà l'errore non si vede ancora (il codice non è nel registro). Da guardare quando
  fix40 sarà tolta (lo fa D, ramo `prova/schermo-metal`, `metal=si-iop`);
- **le capacità del dispositivo non c'entrano con questa scelta:** SkyLight al dispositivo chiede solo `isHeadless`
  (e `acceleratorPort`, `supportPriorityBand`, `recommendedMaxWorkingSetSize`, `peerGroupID` dopo, per creare il
  compositore Metal). Per questo **non ho provato `hml_finta`** (c'è già per più risposte, fino a 16). Valori pubblici
  di una UHD 630 vera (non visti su un Mac): famiglia Mac2; tabelle di Apple 2026 senza colonna Mac2 (Intel non più
  supportato), tile shader, lettura del framebuffer (programmable blending), compressione con perdita e SIMD shift/fill
  solo GPU Apple; dal sorgente di MoltenVK: Mac1/Mac2 danno layered rendering, threadgroup non uniformi, array di
  texture, permute SIMD e di quad, BC sempre su Mac; le riduzioni SIMD la UHD 630 le dichiara ma sbagliate; ROG dal
  dispositivo (`areRasterOrderGroupsSupported`, valore sul Mac vero non trovato); un registro pubblico di MoltenVK su una
  UHD 630 (MSL 3.1) dà «Read-Write Texture Tier 2» solo per la AMD accanto, quindi tier 1 come nel simulatore. Che
  `_MTLDeviceFeatureQueries` dia 0 dalla classe base resta un'anomalia del driver di Tahoe sotto Metal 27, senza effetto
  su questa scelta;
- run (tutte `si-sw`, cfl, AMD, `traccia=gt`, `hml_ca=OCCLUSION_CULLING`): `51358546492` (`hml_comp=1 hml_cap=1`, 15
  min: lo schermo da `CompositorSW`, analisi a tavolino); `51370285865` (`hml_pref=1`: preferenze e stato); `51370116143`
  (`hml_pref=1 hml_cd=useIOP,useIOP_onIG,enableWSAA,enableWSAA_onIG=YES`: `IsIOPEnabled` resta no); `51386849244`
  (`hml_pref=1`: acceleratore 0); `51386881735` (`hml_pref=2`: acceleratore forzato, niente cambia); in tutte nessun crash
  di WindowServer, commit Metal 1, schermo 100%, rcs 28-56 lavori; cadono solo `mds` e il figlio dello stato;
  `51399552968` (10 min, `hml_pref=1 hml_cd=useIOP,useIOP_onIG=YES`, analisi anche di IOPresentment e dei blocchi di
  `dispatch_once`). Rilanci automatici da macchine Intel: `51357966318`→`51358003147` (annullata da me per correggere
  lo script), `51370088913`→…→`51370285865`, `51399515105`→`51399552968`.

Prossimi passi (A18, il seguito lo tiene D su `prova/schermo-metal`):
- togliere fix40 (fatto da D in `metal=si-iop`) e vedere se `IsIOPEnabled` diventa sì, se CoreDisplay dà l'acceleratore e
  il byte +0x133 allo schermo e se `CDDisplay::compositor()` passa a `CompositorMetal` (con `hml_pref=1` di `si-sw` e lo
  `schermo.c` di D);
- se IOPresentment non legge le capacità (`__gatherCapabilities` ≠ 0): quale domanda AGDC al framebuffer simulato
  risponde male (codice di ritorno nell'adattatore o con un punto di arresto come quelli di A17);
- con il compositore Metal sullo schermo ricontare i command buffer di WindowServer, i lavori rcs e il crash di
  `prepare_layers_roi` (che oggi è nel disegno in software: con `CompositorMetal` la strada è `MetalCompositeLayer`).

**A17: perché `prepare_layers_roi` trova il conteggio dei backdrop senza la loro tabella (23/12; ramo `prova/a17`, run nella tabella del § 6):**
- strumenti nuovi (solo `metal=si-ca`, solo prove): `hml_roi=3` fa `metal-roi.py --chiamanti` (chi chiama `finalize_backdrop_invalidations`,
  `add_backdrop_invalidations`, `invalidate_backdrop_shapes`, `added_all_contexts` e `prepare_layers_roi`, con le condizioni
  e gli argomenti prima di ogni chiamata, fino alle funzioni esportate; le funzioni esportate dei backdrop per intero; chi
  scrive i bit +0x568…+0x56b; quali funzioni di QuartzCore chiamano SkyLight e CoreDisplay; con `hml_nomi=QC+0x…,0x7ff8…` i
  nomi degli indirizzi visti nella traccia). `hml_bd=N` (`HML_METAL_BACKDROP`, file nuovo `HMLMetalAdattatore/backdrop.c`)
  mette **punti di arresto** (int3) all'inizio di 17 funzioni di QuartzCore, trovate per nome nella tabella dei simboli già
  in memoria, e a ogni passaggio scrive +0x218, +0x248 e +0x56b dell'aggiornamento e chi ha chiamato (indirizzo nella
  cache); quando un aggiornamento arriva incoerente al disegno scrive anche gli ultimi 48 eventi. Il punto si mette solo
  su funzioni che cominciano con «push rbp» (la push si fa a mano nel gestore di SIGTRAP); la pagina si scrive con
  `VM_PROT_COPY`: **il kernel di Anathema lo permette** (nessun errore di firma). Correzioni di prova: `hml_bd=2` chiama
  `finalize_backdrop_invalidations(false)` all'ingresso di `prepare_layers_roi` se l'aggiornamento ha backdrop ma non la
  tabella; `hml_bd=3` mette il conteggio a 0; `hml_bd=4` fa diventare falso `CARenderUpdateSetWillClipBackdrops(update, vero)`
  di SkyLight;
- **il crash è un assert di Apple tolto da Anathema.** A `prepare_layers_roi`+0x103 c'era il salto «bit 4 di +0x56b spento →
  `__assert_rtn`» (+0x1084); **fix63** di Anathema (`tools/m27/r273/pipeline/gen_cache.py`, «ogl prepare_layers_roi
  assert») lo ha cambiato in un nop, e da lì il codice legge la tabella che non c'è. Il bit 4 vuol dire «finalize fatta»;
- **che cosa sono i campi** (statico, `51357663130`, e `51373354439`): +0x218 è **quanti backdrop** ha l'aggiornamento
  (`Updater::prepare_layer`+0x73dc crea un record di 0x88 byte per ogni layer di sfocatura, lo mette nella lista a +0x210 e
  aumenta +0x218); +0x248 è la **tabella delle forme da invalidare, una per backdrop**, che crea solo
  `finalize_backdrop_invalidations` (alla fine accende il bit 4). Quindi il conteggio diverso da zero con la tabella vuota
  vuol dire solo «la finalize non è stata fatta»;
- **chi deve fare la finalize:** `add_backdrop_invalidations` (da `added_all_contexts`, cioè da `CARenderUpdateAddedAllContexts`)
  la fa **solo se il bit 0 di +0x56b è spento**; quel bit lo accende `CARenderUpdateSetWillClipBackdrops` («la potatura dei
  backdrop la fa il chiamante»), e allora la finalize arriva da `CARenderUpdateClipBackdropInvalidations2`
  (`CARenderUpdateClipBackdropInvalidations` è la stessa con il terzo argomento a 0). Nessuna domanda al dispositivo, nessuna
  variabile d'ambiente, nessuna preferenza su questa strada;
- **che cosa succede nel simulatore** (`hml_bd`, `51359573101`, `51359550890`, `51373354439`): SkyLight crea ogni
  aggiornamento con `CARenderUpdateBegin2` e subito dopo chiama `CARenderUpdateSetWillClipBackdrops(update, 1)` (tutte e due
  dal blocco di `WS::Updater::defenestrator3::ca_prepare_begin_window_update`): il bit 0 è acceso in tutti. Poi:
  - strada Metal, `___MetalCompositeLayer_block_invoke`: `CARenderUpdateAddedAllContexts` (+0x9e7) e subito
    `CARenderUpdateClipBackdropInvalidations2` → finalize → disegno con il bit 4 acceso. Vista **una volta**, a 10 s (la
    cattura dello schermo di A13);
  - strada in software, `layer_tile_traverse` (+0x59) di `CompositorSW`: `CARenderUpdateAddedAllContexts` e poi
    `CARenderOGLRender` (da `CGLayerKitFetch`+0x1f9, la strada che A18 ha visto nella pila del crash) **senza nessuna
    `ClipBackdropInvalidations`**. Finché le finestre non hanno backdrop (+0x218 = 0) non succede niente; a 137-205 s
    arrivano aggiornamenti con +0x218 = 3, 6, 10 (le finestre con la sfocatura) e bit 0x11: il primo cade;
  - quindi **la condizione che manca non è del driver né del dispositivo**: è SkyLight che chiede di potare i backdrop da
    sé anche quando poi compone in software, dove la potatura non c'è. Sui Mac la scrivania la compone `CompositorMetal`
    (A18), che pota. È lo stesso crash che Anathema evita con `CA_DISABLE_OCCLUSION_CULLING` in fix65 («the software
    renderer crashes in prepare_layers_roi without it», #314);
- **correzione di prova `hml_bd=2` (run `51373354439`, `hml_ca=nessuna`, 15 min): WindowServer non cade più** senza
  `CA_DISABLE_OCCLUSION_CULLING`: la finalize fatta da noi circa 4000 volte in 11 minuti (4018 in tutto, 2 da `ClipBackdropInvalidations2`), 8132 `CARenderOGLRender`, 215085 ingressi
  in `prepare_layers_roi`, nessun crash di WindowServer (solo `mds`, noto), schermo 100% di punti accesi, cambiato 4 volte;
  rcs 53/4908, bcs 113/2726. **Ma non compone con Metal**: command buffer Metal di WindowServer sempre 1 (la cattura), come
  con la variabile: il compositore resta `CompositorSW` (A18), e il lavoro rcs/bcs viene dagli altri processi.
  `hml_bd=3` (`51359573101`) e la prima `hml_bd=2` (`51359550890`) avevano un errore mio (la correzione guardava un
  aggiornamento una volta sola, e malloc riusa gli indirizzi): sono cadute lo stesso dopo 3-4 correzioni riuscite;
- **correzione di prova `hml_bd=4`** (`51391536816` → rilancio `51391566161`, con `hml_comp=1`): funziona come meccanismo
  (il bit 0 resta spento e la finalize la fa `added_all_contexts` da sé, 6 volte), WindowServer non cade, ma in questa
  prova la scrivania non è arrivata: 7 aggiornamenti in 9 minuti, nessuna finestra con backdrop, schermo 0%, rcs 9/312 e
  molti più crash di `mds` del solito. **Non dimostrata**: non so se il blocco viene dalla correzione, dalla traccia della
  composizione o dalla prova (non ripetuta);

Prossimi passi (A17):
- il crash sparisce da solo quando la scrivania la compone `CompositorMetal` (lavoro di D e A18: fix40, IOPresentment),
  perché quella strada fa la `ClipBackdropInvalidations`; da verificare con `hml_bd=1` (solo traccia) appena `CompositorMetal`
  compone: la riga `ClipBackdropInvalidations2` deve comparire a ogni fotogramma;
- finché resta `CompositorSW`, nella live basta `CA_DISABLE_OCCLUSION_CULLING` (come Anathema); `hml_bd` è solo per le
  prove (scrive nel codice di QuartzCore in memoria);
- se servisse una correzione stabile senza la variabile: una toppa nella cache come fix63, ma al posto del nop un salto
  che **salti** la parte dei backdrop quando il bit 4 è spento (invece di leggerla), oppure `SetWillClipBackdrops` falso
  quando il compositore è quello in software. Non fatto: tocca la cache di Anathema (B/C).

**HD 530 (skl, 1912) con il simulatore corretto (A3, 23/12):**
- **Driver Metal:** Tahoe 26.7.3 non ha più i driver Skylake. Elenco dalla run `51204597941` (solo nomi): pacchetti
  `AppleIntelCFLGraphicsVAME`, `AppleIntelGraphicsShared`, `AppleIntelICLGraphics{GL,MTL,VA}Driver`, `AppleIntelICLLPGraphicsVAME`,
  `AppleIntelKBLGraphics{GL,MTL,VA}Driver`, `AppleIntelKBLGraphicsVAME`; driver Metal nella cache x86_64h: solo ICL e KBL.
  (`AppleIntelSKLGraphicsMTLDriver` c'era fino a Monterey 12, è sparito con Ventura 13: dato noto, non verificato qui.)
  **Non serve:** `HMLGraficaIntel` presenta la 1912 come 5912, il kernel le dà `AppleIntelKBLGraphics` e questo chiede
  `MetalPluginName = AppleIntelKBLGraphicsMTLDriver`. Un driver Metal SKL vorrebbe anche il kext SKL del kernel (di
  Monterey), quindi niente download di Sequoia/Monterey. `metal-pezzi.sh` vale già per skl senza parametri; aggiunto solo
  l'elenco qui sopra (righe «== Tahoe: driver grafici Intel»), il resto identico per cfl.
- **Run `51204597941`** (ramo `prova/metal-skl`, skl, `metal=diagnosi`, AMD, 25 min): **il dispositivo Metal nasce anche
  sulla HD 530** (`MTLCopyAllDevices` → 1, nome «Intel(R) KBL Unknown»: la 5912 non è nella tabella dei nomi del driver,
  sui Mac non c'è). Caricati driver KBL, `libigdmd`, plugin del compilatore e `libigc`; compilazione del sorgente
  riuscita. **Le righe delle pipeline (backend Intel) non compaiono**: né riuscita né fallita, e nessun crash di
  WindowServer o di `MTLCompilerService` (in crash solo `mds`, noto). Schermo: immagine, 100% di punti accesi, cambiato 4
  volte. Simulatore di `main`: «MI 03800000 (saltato)», senza «troppi comandi».
- **Panic del kernel a 24 min 35 s** (la QEMU si spegne 18 s prima della fine): pila in `AppleIntelKBLGraphics` chiamato da
  `AppleIntelKBLGraphicsFramebuffer`; il motivo non è nel rapporto (la sezione «kernel: errori» si riempie prima). Sul
  NUC8 (`51180607498`) nessun panic in 25 min.
- **Run `51217972424`** (stesso ramo, 30 min, stesse opzioni): **tutto riuscito sulla HD 530**: dispositivo, compilazione del
  sorgente, **pipeline di calcolo e di disegno (backend Intel) riuscite**, «fine della diagnosi»; **nessun panic** in 30 min;
  simulatore «rcs: troppi comandi, fermo (ciclo?)» come sul NUC8; schermo come nella prima (100%, 4 cambi); in crash solo
  `mds`. Tra le due run il codice di macOS, dell'adattatore e del simulatore era lo stesso (cambiato solo il workflow per le
  macchine Intel): **il blocco delle pipeline e il panic della prima non sono sistematici**, probabilmente un'attesa sul
  motore 3D finto andata male. Se ricapita, il motivo del panic ora esce nella sezione «== Metal: panic del kernel».
- Unito in `main` (avanti veloce, `ed1ed6d`, `22f924e`): elenco dei driver in `metal-pezzi.sh` e tre sezioni nuove nel rapporto
  Metal del workflow («esito della diagnosi», «ultime righe dell'adattatore», «panic del kernel»). Con `modello=cfl` cambia
  solo il testo del rapporto.
- Prossimi passi per la HD 530: `metal=si` con `modello=skl` dopo le prove di A2/A4 sul NUC8 (stesso blocco atteso: lavori 3D
  senza «finito»); il nome «KBL Unknown» si potrebbe evitare presentando la 1912 come 591B (HD 630 dei MacBook Pro 2017, come
  fa WhateverGreen su Ventura e successivi), da provare solo se serve.

`prova-metal-analisi.yml` e `prova-kernel-campo.yml` (con `run=51103024731`) ripetono le analisi in un paio di minuti dai
pezzi già cifrati, senza scaricare da Apple.

Strumenti della diagnosi, tutti in `HMLMetalAdattatore/adattatore.c` (attivi solo durante la creazione a mano del
dispositivo, in un thread e poi sulla coda principale di WindowServer; tutto sulla console, cioè nel registro seriale):
interposizione (`__DATA,__interpose`) di IOServiceOpen, IOConnectCall*Method (con i primi 64 byte), IORegistryEntry
Create/SearchCFProperty, dlopen, dlsym, open, `_os_log_*_impl`, sysctl, sysctlbyname, getenv; avvolgimento di ogni
livello di `initWithAcceleratorPort:`; `instrumentObjcMessageSends`. Il rapporto del workflow ha le sezioni
«Metal: kernel e programmi», «Metal: messaggi di WindowServer», «Metal: arresti anomali dei programmi».

**macOS 27 su una macchina Intel di GitHub (23/12, A1).** Le macchine Intel di GitHub sono Xeon 6975P-C (Granite
Rapids, famiglia 6 modello 0xAD). Nel caricatore `anathema-xboot` della beta1: se il modello Intel non è tra quelli che il
kernel conosce (`KERNEL_INTEL_MODELS`, fino a 0xA5) fa solo lo spoof Haswell e **non** applica l'insieme AMD; se lo
conosce (Skylake 0x5E) applica dell'insieme AMD **solo le correzioni degli MSR/xcpm** (tsc_init 0x198/0x194/0xce,
SYSENTER, xcpm, mitigazioni, rdmsr di i386_init/i386_vm_init). Il kernel scrive il suo registro in un'area in memoria
fisica `0x6000000` (intestazione `ANXLOG01`, registro a +0x8000, panic a +0x88000, kprintf a +0x8C000).

| Run | Processore per macOS | Esito |
| --- | --- | --- |
| `51187168228` | `host` (Xeon 6975P-C, spoof Haswell, nessuna correzione MSR) | fermo dopo «kernel copied, jumping», seriale 75 righe |
| `51203054464` | `Skylake-Client-noTSX-IBRS` (correzioni MSR applicate) | **uguale**: fermo dopo «jumping», seriale 91 righe per 25 minuti, QEMU non si spegne (nessun triplo errore) |
| `51204781519` | `host,family=6,model=94` | caduta la connessione scaricando la copia (prima di macOS); in `main` ora lo scaricamento riprova 3 volte (stessa modifica di D) |

Su AMD (EPYC 9V45, `EPYC-Rome`) dopo un minuto la seriale ha già ~860 righe. Quindi su Intel il kernel si ferma prima
di scrivere qualsiasi cosa, anche con un modello conosciuto e senza AVX-512/AMX: non è solo il modello sconosciuto né le
funzioni dei Xeon nuovi. Restano diverse dall'AMD le correzioni non-MSR dell'insieme AMD (cpufamily forzata Penryn,
controllo di versione con panic, cache da 0x8000001d, PAT) e la topologia. Nuova diagnosi nel workflow (se la seriale
ha meno di 300 righe): RIP del processore virtuale ogni minuto, registri all'ultimo minuto e testo dell'area in memoria.

**Causa probabile (dalla documentazione di Anathema, `docs/m27-linux.md` e `docs/handoff/drivers.md`):** il kernel 27.3
porta Skylake e successivi su `tsc_init` con la foglia CPUID 0x15, che KVM lascia a zero: divisione per zero prima
della prima riga del kernel. Gli autori usano su host Intel **`Haswell-noTSX,stepping=3`** (lo stepping 1 di QEMU dà
«Haswell pre-C0 steppings are not supported») e tengono `xpatch-amd` (senza, il kernel si ferma subito). Il
Xeon con `-cpu host` invece non riceve le correzioni MSR (modello sconosciuto). Prova: run `51216166384` con
`Haswell-noTSX-IBRS,stepping=3,kvm=on,+invtsc`; `51213634599` (Skylake, con la nuova diagnosi, per vedere la divisione
per zero nell'area in memoria) e `51213682324` (`EPYC-Rome,vendor=AuthenticAMD` su Intel: tutto l'insieme AMD).
`51212161035` (`host,model=94`, senza la nuova diagnosi) annullata: con un modello Skylake avrebbe la stessa divisione.

**Esiti (23/12, A1):**
- `51213682324` (Xeon 6975P-C, **`EPYC-Rome,kvm=on,vendor=AuthenticAMD`**): **macOS 27 parte sulla macchina Intel**
  (seriale 681 righe al primo minuto, 3703 a fine prova), con tutto l'insieme AMD del caricatore come sulle macchine AMD.
  Metal come su AMD: dispositivo «Intel(R) Iris(TM) Plus Graphics 655», driver caricato (36 classi), compilazione del
  sorgente, pipeline di calcolo e di disegno **riuscite**, `libMTLIGCCompilerPlugin` caricato (con la correzione del
  plugin `x86_64h` → `x86_64` di `metal-pezzi.sh`, sempre applicata); schermo 100% di punti accesi; arresti solo per
  «Expected boot data disk to be non-null» (processi 58, 267, 360, 366, come su AMD). **Quindi le macchine Intel di
  GitHub si possono usare** con `cpu_qemu=EPYC-Rome,kvm=on,vendor=AuthenticAMD`: dal punto di vista di macOS è uguale a una
  macchina AMD (cpufamily forzata Penryn), non prova un processore Intel vero.
- `51213634599` (Skylake con la nuova diagnosi): fermata prima di macOS, errore 504 di GitHub scaricando il KDK di Tahoe
  (`dortania/KdkSupportPkg`). Non ripetuta.
- `51216232397` (Xeon 6975P-C, **`Haswell-noTSX-IBRS,stepping=3,kvm=on,+invtsc`**, rilancio di `51216166384`): **macOS 27
  parte con un processore Intel** (Haswell, modello conosciuto dal kernel, solo le correzioni MSR dell'insieme AMD):
  seriale 740 righe al primo minuto, 3715 alla fine. Metal uguale: dispositivo Iris Plus 655, compilazione del sorgente,
  pipeline di calcolo e di disegno **riuscite**, `libMTLIGCCompilerPlugin` caricato; schermo 100% di punti accesi, cambiato
  3 volte; stessi arresti «Expected boot data disk to be non-null» (processi 58, 337, 354). **`processore=intel` ora usa
  questo Haswell** (prima Skylake, che si ferma).
- Non provato: il plugin **`x86_64h` originale** (senza la correzione). La correzione è sempre applicata da
  `metal-pezzi.sh` (di A3): per provarlo serve lì un interruttore (per esempio `HML_PLUGIN_ORIGINALE=1` che salta
  `metal-plugin-generico.sh`), poi una prova con `processore=intel`. Con Haswell il kernel dovrebbe dare il sottotipo
  `x86_64h` ai programmi, quindi il plugin originale dovrebbe caricarsi; sulle macchine AMD (cpufamily Penryn) no.
- Non provati, ormai poco utili: `host,model=94` (annullata) e `host` con funzioni tolte; con `-cpu host` il Xeon resta un
  modello sconosciuto per il kernel. La nuova diagnosi (RIP e area in memoria) non è ancora stata vista in un rapporto.

**Metal sulla macchina Intel di GitHub, `metal=si` e plugin originale (23/12, A5; run nella tabella in alto).**
- **`metal=si` su Intel uguale ad AMD:** con il motore 3D di D (`51228044211`) WindowServer manda un po' di lavoro (rcs 19
  lavori, bcs 8) nei primi ~5 minuti e poi si ferma, senza crash né panic, schermo 0%. Più lavori che su AMD (19 contro 12)
  ma stesso andamento: il processore della macchina non c'entra, resta l'ipotesi di A2 (WindowServer aspetta il «finito»
  della GPU). Quindi le prove `metal=si` si possono fare su tutte e due le macchine.
- **Con `main` (motore 3D vecchio) su Intel, panic a 12,9 min** (`51228054810`): `AppleIntelFramebuffer::setPowerState(2 -> 1)`
  scade dopo 45 s. Lettura probabile: dopo «troppi comandi» il lavoro di rcs non finisce mai, e quando il sistema abbassa
  lo stato di energia dello schermo il framebuffer aspetta una GPU ferma che non arriva. Visto 1 volta; su AMD con `main` nessun
  panic in 25 min. Somiglia al panic di A3 sulla HD 530 a 24,5 min (`AppleIntelKBLGraphics` chiamato dal framebuffer): da
  confrontare con il motivo uscito in `51217972424`. Un motivo in più per unire in `main` il motore 3D di D.
- **Plugin `x86_64h` originale con Haswell: NO** (`51228713710`). dyld dice «have 'x86_64h', need 'x86_64'»: in macOS 27 sotto
  Anathema i programmi accettano solo `x86_64` anche con un processore Haswell simulato. Pipeline fallite e WindowServer in
  abort come su AMD prima della correzione. **La correzione `x86_64h` → `x86_64` di `metal-pezzi.sh` serve anche con un
  processore Intel e va lasciata sempre** (non costa niente: `x86_64` gira ovunque). Perché il sottotipo non è `x86_64h` non
  è visto: o il kernel non lo dà (il modello `Haswell-noTSX` non ha HLE/RTM; oppure le correzioni del caricatore), o dyld di
  macOS 27 non conosce più `x86_64h`. **Con TSX chiesto a QEMU (`51239814141`, `Haswell-IBRS`) è uguale**: la mancanza di
  HLE/RTM nel modello `noTSX` non sembra la causa (non verificato che il Xeon li passi alla macchina virtuale). Non serve
  ripetere: la correzione va bene ovunque.
- **Proposta per A4 (`HMLMetalAdattatore/`):** nella diagnosi scrivere `hw.cpusubtype`, `hw.cpufamily` e
  `machdep.cpu.leaf7_features` (con `sysctlbyname` dall'adattatore), per sapere che sottotipo dà il kernel.

**Perché il plugin `x86_64h` non si carica, anche con un processore Intel (23/12, A9).** Run `51251305404`
(`prova-sottotipo-cpu`, nuovo, Intel, Haswell simulato come A5; file `tools/ricerca-igpu/sottotipo-cpu.py`).
- **Il kernel dà il sottotipo giusto.** Il kernel 27.3 (xkernel della copia) ha ancora la scelta di XNU in `cpuid_set_info`
  (stringhe `-enable_x86_64h`/`-disable_x86_64h`, maschere 0x10d01000 della foglia 1 e 0x128 della foglia 7); HLE/RTM non
  servono. Con il Haswell simulato, avviato: `hw.cpusubtype: 8`, `hw.cpufamily` Haswell, `machine` dice `x86_64h`. Nessuna
  correzione di Anathema lo cambia: il caricatore su un Intel conosciuto applica solo le correzioni MSR/xcpm, la cava CPUID
  di `xmark` toglie solo MONITOR, x2APIC e hypervisor dalla foglia 1. Un eseguibile x86_64h (`/usr/bin/true` con sottotipo 8,
  rifirmato ad hoc) **parte ed esce 0**: kernel e dyld accettano un programma principale x86_64h.
- **Chi rifiuta è dyld, per le librerie.** Il `/usr/lib/dyld` di macOS 27 è quello x86_64 della cryptex di Rosetta (non
  tradotto da m27aot). Nelle sue liste di architetture (`mach_o::GradedArchitectures`) c'è solo **`load_mac`** (x86_64) più
  quelle arm: **manca `load_macHaswell`** (x86_64h, poi x86_64), che nel dyld open source più recente (dyld-1378) c'è ancora
  e viene scelta con `host_info` quando il sottotipo è 8; manca anche la ricerca di `dyld_shared_cache_x86_64h`. Per Rosetta
  Apple non ha più bisogno di x86_64h. Quindi `dlopen`/caricamento di una libreria solo `x86_64h` dà sempre «have
  'x86_64h', need 'x86_64'», qualunque processore ci sia sotto (stesso messaggio di A5 con il sottotipo 8 appena visto).
- **PC veri (Kaby Lake i5-7300U, Coffee Lake i5-8259U):** il kernel darà 8 (modelli 0x8E e 0x9E conosciuti, tutte le
  funzioni presenti, niente spoof), ma dyld è lo stesso: **il plugin originale non si caricherebbe nemmeno lì.** La
  correzione `x86_64h` → `x86_64` di `metal-pezzi.sh` serve sempre (risposta certa per la parte di dyld: non dipende dal
  processore; resta da vedere solo il resto di Metal sul PC vero). Su AMD il kernel dà Penryn come famiglia; il sottotipo
  lì non è stato misurato ma non cambia niente, per lo stesso motivo.
- La proposta per A4 (sysctl nella diagnosi) non serve più per questa domanda.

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
  cifrati, 30 giorni). Passaggio fatto il 22/12: workflow su `main` (commit `971c412`), live su `prossima-versione`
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

### 3.5b Anathema installer 0.1.0 (beta 1), uscita il 22/12 (la prepara B, ramo `anathema/0.1.0`)

- È **più nuova** della nostra anche se il nome somiglia: noi v0.1.0-beta1 `9a5310c`, lei `installer-v0.1.0` =
  `808393528dd1d0b67622ff80588ea7dceb16d011` (75 commit in più). Stesso macOS 27.3 26C62.
- Cosa porta: correzioni a m27aot (Finder, Dock, widget, accesso remoto), tutti i processori accesi (via `cpus=1`, **ma solo nel loro installer**: `70-stick-portable.sh`, che usiamo noi, lascia `cpus=1`; si toglie con `M27_CPUS=0`, da provare a parte), mai
  scritture su altri dischi, avvio fermato se c'è la copia esatta di un disco, avviso per i processori Intel non riconosciuti
  dal kernel, macOS sulla chiavetta. **Quasi niente sui driver.** Avviso degli autori: i permessi della privacy di
  macOS non proteggono ancora; da riportare nella nostra guida.
- WindowServer (fix65) ha ora solo `CA_DISABLE_OCCLUSION_CULLING`: `metal-installa.py --togli-fix65` va bene per tutte e due.
- Sul ramo: `patches/8083935/` (la 03 e la 04 si applicano senza modifiche, come `anathema-media-x86.patch`) e
  `m27src-8083935.Cargo.lock` (dipendenze di m27src invariate). Strumenti compilati e patch applicate: run `51176837815`, riuscita.
- **Copia personale fatta: run `51178794578`** (5 ore), tutti i passi OK compreso `90-boot` nella macchina virtuale: 1008
  programmi ricompilati, schermo acceso e a colori fino alla fine, nessun panic nell'estratto. Artifact cifrati
  `PERSONALE-cifrato-anathema-risultato-finale` (12,3 GB) e `...-programmi-ricompilati` (3 GB), fino al 22/03/2027.
- **Prova sul NUC8 simulato riuscita: run `51272149153`** (ramo `prova/anathema-010`, `cfl`, `metal=diagnosi`, AMD, stesse
  opzioni di `51180607498`): driver Intel caricati, compilazione e pipeline di calcolo e di disegno riuscite, schermo al 100%
  di punti accesi dopo circa 10 minuti (come prima). **`mds` non va più in crash** (prima 3 volte): il volume dei dati è
  montato presto (`anathema-datavol`). Nessun programma in crash.
- **Panic del kernel a 24 min 36 s, non dovuto alla versione nuova:** «EL[0] was invalidated!!»
  (`IGHardwareCommandStreamer.cpp:64`), `AppleIntelKBLGraphics` chiamato dal framebuffer. È **lo stesso** della HD 530 con
  la beta1 (`51204597941`): stesso motivo, stessi punti del driver, stesso tempo dall'accensione (1475 s e 1476 s). Quindi parte
  da qualcosa a tempo, forse un cambio di energia dello schermo (ipotesi). Indizio: nelle due prove con il panic il
  simulatore **non** aveva scritto «troppi comandi», nelle due senza (`51180607498`, `51217972424`) sì. Da guardare in
  `hml-igd.c` (D): che cosa legge il driver sullo stato degli execlist quando il motore è fermo e gli si toglie corrente.
  Le prove da 25 minuti arrivano appena a quel punto: per vederlo servono almeno 30 minuti.
- **Unito in `prossima-versione` il 23/12** (`5fa535c`, sì del proprietario), dal ramo `anathema/0.1.0`:
  `ANATHEMA_REV`, i `copia_da`, il README e l'avviso nella guida (protezioni e permessi della privacy di macOS 27 non valgono
  ancora). I flussi di ricerca con `ANATHEMA_TAG_REV` restano alla beta1. ISO di prova: `build-iso` `51285377872`, riuscita (558 test, 16 saltati), mai avviata su un PC.
  **`main` non è cambiato:** le prove lanciate da lì usano ancora la beta1 (`copia_da=50842167900`); per la nuova si usa il ramo
  `prova/anathema-010` finché `prossima-versione` non arriva in `main`. Con la ISO nuova la copia beta1 non è riconosciuta: il
  proprietario prende la nuova dalla run `51178794578`, nella cartella principale di un disco NTFS o exFAT
  («Usa la mia copia» cerca al massimo due cartelle più sotto: `C:\Users\nome\Downloads` non ci arriva) oppure in rete. **Drive:** gli ultimi due caricamenti (`50478753623`, `50480830181`) si sono fermati, il primo per il
  limite di Google (errore 429). **Oracle:** il segreto `ORACLE_PAR` non c'è.
- **Dal loro `main` (non ancora pubblicato, `2b8bd0ee`)** idee per i nostri driver:
  - **ripiego automatico:** se Metal non può funzionare, il loro cancello lo spegne, WindowServer esce una volta e riparte
    disegnando con il processore, invece di restare nero. Da imitare nell'adattatore (A): così un NUC non resterebbe mai nero;
  - `anathema-kc` elenca le funzioni del kernel che un driver chiede fuori dalle librerie dichiarate: utile per i nostri kext;
  - hanno un Metal loro sopra Vulkan (`tools/m27/metal`), per schede virtuali e NVIDIA. Per le Intel vere manca il
    driver Vulkan per macOS: non sostituisce il nostro lavoro.

### 3.5c Novità di Anathema dopo l'installer 0.1.0 (letto da A il 24/12, nessuna prova ancora)

- **Versioni uscite:** `installer-v0.1.1` (`791efbf`) e `installer-v0.1.2` (`a8b20fb`, 23/12), 145 commit dopo la
  0.1.0. Il loro `main` è più avanti: `d7a1104`, 883 commit dopo la 0.1.2. Il motore resta `v0.1.0-beta1`, non c'è un tag nuovo.
  Sempre macOS 27.3 26C62.
- **Installer 0.1.1 e 0.1.2:** quasi tutto riguarda il menu di avvio loro (prende il posto del caricatore, ricrea la voce dell'altro
  sistema, si ferma dopo 8 avvii veloci di fila), i dischi con settori da 4096 byte (rifiutati con il motivo), più sistemi
  installati, la rete che va e torna. (Correzione di G2 e G4: l'avviso «su un portatile può servire una tastiera USB» **non** è nella 0.1.1 né nella 0.1.2, è solo nel loro `main`, `1e2efc64`, e nei loro appunti.)
  Lo salvaschermo resta acceso nella sessione (è l'unico blocco per inattività).
- **Dal loro `main`, utile per noi:**
  - **`--gpu` ufficiale** (`c87e5d82`): toglie fix39 e fix40 (IOPresentment acceso) e mette il «byte del fornitore» di
    CoreDisplay. **È la stessa strada di `metal=si-iop` di D**. Da loro vale solo per virtio-gpu, con il loro Metal sopra Vulkan e
    AnathemaFB. Per i driver Intel di Tahoe il byte non serve: CoreDisplay riconosce già la classe Intel. Utile a B per
    allineare la nostra patch alla loro.
  - **TSC corretto all'avvio e misurato col timer ACPI** (`7d2d31f9`, `ab61f5b9`): niente più panic per il tempo non monotono su
    alcuni portatili. Utile per il Latitude e i PC veri.
  - **Tastiera e touchpad dei portatili** (PS/2, I2C HID con INT3442-3447, `M27_INPUT=0` per toglierli) collegati di base:
    da confrontare con E5.
  - **AnathemaHDA:** gli altoparlanti di un portatile sono interni, il jack laterale non è un microfono posteriore (E4, ALC225). Per l'audio
    HDMI dicono ancora «non fatto, serve un driver grafico che accenda il codec»: A25 resta utile.
  - Nuovo `anssealign`: gli accessi SSE disallineati dei programmi vengono eseguiti invece di ucciderli. Altri cambi:
    rebar per tutte le schede video, CPPC per AMD, Ethernet Realtek 2,5 Gbit (`AnathemaRGE`), Wi-Fi Intel AX201 provato su una scheda vera.
    La 8265 del Latitude **non** è nella loro lista: E1 resta con itlwm.
  - Le patch xHCI INTx e 10-bit tag ritrovano i loro punti nei kext 27.3.
- **Possono rompere le nostre collezioni con i driver Intel (da provare prima di spostare `ANATHEMA_REV`, è di B):**
  - la collezione rifiuta un insieme di driver a cui manca un kext che il sistema installato usa (`61b2b397`);
  - lista di fiducia (trust cache) nella collezione: il caricatore del loro `main` non avvia una collezione senza la lista
    dei programmi del sistema installato (`--installed-xkc`);
  - AnathemaAMFI uccide all'avvio i programmi fuori dalla lista che dichiarano diritti riservati ad Apple (`com.apple.private.*`,
    rootless, task port). C'è `anx_ent_refuse=0`, che si limita a scriverlo. Da controllare sui nostri pezzi firmati ad hoc
    (`HMLLanciatoreCompilatore`, i servizi Metal, GL e video di Tahoe).
- **Proposta per B:** una prova di `chiavetta-intel.sh` più `kc-con-intel.sh` con il loro `main` `d7a1104` sul NUC8 simulato
  (`metal=si-iop`). Si sposta `ANATHEMA_REV` solo se va, e con il sì del proprietario.

#### A28: prova dell'Anathema nuovo (24/12, finito; ramo `prova/a28` da `prova/schermo-metal`, non unito)

**A tavolino (per F).** Nessuno dei cambi a rischio è nella 0.1.2 (`a8b20fb`): sono tutti solo nel loro `main` `d7a1104`.
Che cosa tocca la nostra strada Intel (`chiavetta-intel.sh` rifà il passo 70 con `70-stick-portable.sh`, kcbuild):
- `61b2b397`, `6f737459`, `9c4f920b` (`--installed-xkc`, «manca un kext del sistema»): **non ci toccano oggi**. Sono nel comando
  Rust `anathema collection` (provare un driver su un sistema già installato), non nel passo 70 che usiamo noi. Servirebbero solo se
  un giorno aggiungessimo i driver Intel a un sistema installato invece di rifare la chiavetta.
- `084301ec` + `f6249666` (lista di fiducia nella collezione, il caricatore la controlla): **ci toccano**.
  1. Il passo 70 del `main` si ferma subito se in `$WORK` non c'è `trustcache.bin` (`stick_list_args` in `config.sh`,
     con `INSTALL=host` predefinito). `chiavetta-intel.sh` lavora in una cartella nuova (`/work/kci/m27`), quindi oggi si
     ferma. Corretto sul ramo (`3df7d66`, `78086fe`): prende `trustcache.bin` della copia; se manca, lo legge dalla collezione
     della chiavetta della copia (posto «AnathemaTCSlot1» di AnathemaAMFI); se neanche lì c'è (copie fino alla 0.1.0) mette
     `M27_TRUST_CACHE=0`, che scrive `anx_no_trust_list=1` negli argomenti e il caricatore parte lo stesso.
  2. Una copia fatta col `main` ha la lista (passo 81). Ma `anathema-prova.yml` non mette `trustcache.bin` nel file cifrato
     (solo disco, `stick.img`, `target_uuid`, credenziali) e `costruisci-in-alpine.sh importa` non lo riporta: con la
     correzione 1 non serve più, perché la lista viene letta dalla chiavetta.
  3. `costruisci-in-alpine.sh` (costruzione completa) cancella `root27` **prima** del passo 81. Il passo 81 del `main` ne ha
     bisogno per fare la lista (`SRC_ROOT=$WORK/root27`) e altrimenti si ferma. Va tenuto fino a dopo l'81, o si costruisce con
     `M27_TRUST_CACHE=0`.
- `ee861e6d` + `40633931` (regole AMFI nel kext, il caricatore rifiuta una collezione dove AnathemaAMFI non prende il
  controllo): caricatore e collezione vanno **in coppia**. `chiavetta-intel.sh` usava sempre il caricatore della copia
  (`LOADER_EFI` preso da `stick.img`): va bene solo se copia e chiavetta sono della stessa versione. Sul ramo: con una versione
  diversa da quella della copia (`HML_CARICATORE=nuovo`) il caricatore si costruisce dalla versione della chiavetta.
  La live (`costruisci-in-alpine.sh`) usa sempre copia e caricatore della stessa versione: lì va bene.
- `b473d35b` (AnathemaAMFI uccide i programmi fuori lista che dichiarano diritti `com.apple.private.*`, rootless, task port,
  key bag): agisce **solo con la lista caricata** (`anx_rules_platform_mark`). Senza lista non fa niente. I nostri pezzi Metal,
  GL e video sono librerie e pacchetti senza diritti: non vengono uccisi. Il solo nostro eseguibile ad hoc è
  `HMLLanciatoreCompilatore` (solo `metal=si-servizio`, ricerca).
- **Il rischio vero con la lista (copia del `main`):** con la lista, i programmi di sistema ricompilati (WindowServer compreso)
  diventano «programmi di piattaforma» per il kernel. La politica di dyld di AnathemaAMFI **toglie le variabili `DYLD_`** ai
  programmi di piattaforma (lo dice il loro `kext/README.md`). Quindi `DYLD_INSERT_LIBRARIES=/usr/lib/HMLMetalAdattatore.dylib`
  nel plist di WindowServer (metal-installa.py e live) **non verrebbe più letto**: niente adattatore, niente Metal. Rimedi
  possibili, da scegliere (F): `anx_tc_platform=0` negli argomenti (niente segno di piattaforma: tutto come la 0.1.0, ma secondo
  loro i servizi XPC per processo e i .dmg non vanno); `anx_dyld_flags=255` (variabili `DYLD_` per tutti: allenta molto); una
  nostra patch ad AnathemaAMFI che le lasci solo a WindowServer. Da provare su una copia del `main`.
- `c87e5d82` (`--gpu`): è nel comando Rust `anathema build`, non nella pipeline r273 che usiamo. La loro distanza di fix40
  (127225696 nella cache 26C62) è la stessa di `metal-iop.py`. La cache dyld non è nella lista di fiducia (la lista contiene solo
  Mach-O), quindi cambiare fix40 dopo non toglie niente dalla lista. Il byte del fornitore di CoreDisplay per Intel non serve.
- `kc-con-intel.sh` (solo collegamento) va ancora: kcbuild ha in più `--kpi warn`, che elenca e basta.
- Altro del passo 70 del `main` che cambia la collezione: AppleKeyStore sempre dentro, tastiera e touchpad dei portatili
  (AnathemaPS2, AnathemaI2CHID, AnathemaAMDGPIO) di base con `M27_KEXT_LINUX=1` (`M27_INPUT=0` li toglie), AnathemaRGE con
  `M27_NET=1`. La riga di kcbuild che `chiavetta-intel.sh` cambia con `sed` c'è ancora.

**Esito: riuscita.** La chiavetta del loro `main` `d7a1104` (caricatore, collezione con i driver Intel di Tahoe, AnathemaAMFI
nuovo) avvia il sistema della copia 0.1.0 (`51178794578`) sul NUC8 simulato, con e senza Metal, 30 minuti, nessun panic,
nessun programma in crash. `prova-igpu-macos` sul ramo `prova/a28` con il nuovo input `anathema_chiavetta` (solo la
chiavetta; sistema, `metal-pezzi.sh` e `apfs-edit` restano alla versione della copia), cfl, AMD, 30 min:

| Run | Metal | Esito |
| --- | --- | --- |
| `51555422002` | `si-iop` | **riuscita**: caricatore del `main` («trust list: empty, started anyway (anx_no_trust_list=1)»), AnathemaAMFI prende il controllo; fix40 tolta, `UseIOPresentment` sì, **`CompositorMetal`**, 55 pipeline di disegno riuscite e 0 fallite, 13.808 command buffer Metal a 1250 s con **0 errori**, circa 27.000 cambi di immagine chiesti allo schermo; nessun panic, nessun crash. Schermo allo 0% come sempre con Metal (la scheda finta non disegna il 3D) |
| `51555434589` | `no` (controllo) | **riuscita**: immagine sull'uscita B (LSPCON in PCON), schermo al **100%** di punti accesi dopo circa 14 minuti e cambiato 21 volte; nessun panic in 30 minuti |

Confronto: `51424006639` (beta1, `si-iop`: `CompositorMetal`, 5386 command buffer, nessun panic), `51541049159` (0.1.0, `metal=live`:
14.043 command buffer, 0 errori), `51272149153` (0.1.0, `diagnosi`: 100% dopo 10 minuti, panic del driver Intel a 24 min 36 s,
già noto e non della versione). Con il `main` nessuna cosa va peggio; il panic a 24-25 minuti non si è visto in nessuna delle due.
Unica novità nei registri: AppleKeyStore ora è sempre nella collezione e senza lista nessun programma ha i diritti del key bag
(«AMFIEntitlementGetBool com.apple.keystore.lockassertion ... not held», qualche «AppleKeyStore operation failed»). Nei 30
minuti non ha dato problemi.

**Non provato (serve una copia del `main`):** la strada con la lista di fiducia accesa, e quindi lo spegnimento delle `DYLD_` per
WindowServer descritto sopra. Questa prova usa il sistema 0.1.0 senza lista, come farebbe una chiavetta nuova su un sistema vecchio.

**Copia nuova di macOS col `main`:** serve prima di spostare `ANATHEMA_REV` sul `main`, non per questa prova. Non lanciata.
Che cosa manca, controllato sul `d7a1104`:
- `patches/d7a1104/03-install-libera-spazio.patch`: la 03 della 0.1.0 si applica così com'è;
- la 04 (`aot-senza-cryptex-app`) **non serve più**: il loro passo 05 ora estrae anche la cryptex App (Safari). Non si applica e
  va lasciata fuori;
- `m27src-d7a1104.Cargo.lock` non serve: il loro lock di m27src è uguale al nostro `m27src-8083935.Cargo.lock`;
- `anathema-media-x86.patch` (metal-pezzi.sh) si applica;
- `costruisci-in-alpine.sh`: `root27` va tenuto fino a dopo il passo 81, se si vuole la lista, oppure `M27_TRUST_CACHE=0`.
  Da decidere per lo spazio: `root27` occupa circa 39 GB.
È lavoro di F (`patches/`, motore). Dopo, la prova da rifare è la stessa: `prova-igpu-macos` con la copia nuova e `metal=si-iop`,
guardando se WindowServer carica ancora l'adattatore.

**Correzioni per F, una per file:**
- `tools/ricerca-igpu/chiavetta-intel.sh`: fatte sul ramo (`3df7d66`, `78086fe`, `b1b6c4e`):
  1. caricatore costruito dalla versione della chiavetta quando è diversa da quella della copia (`HML_CARICATORE=nuovo`);
  2. lista presa da `trustcache.bin` o dalla collezione della chiavetta della copia;
  3. altrimenti `M27_TRUST_CACHE=0`.

  Da portare nella copia della live (`guida/metal-intel`, `rootfs-overlay/.../anathema/intel/`) quando si sposta `ANATHEMA_REV`.
- `rootfs-overlay/.../anathema/costruisci-in-alpine.sh`: `root27` fino a dopo il passo 81, o `M27_TRUST_CACHE=0`. Le fasi
  `intel` e `corredo` vanno bene così, perché copia e caricatore sono della stessa versione.
- `rootfs-overlay/.../anathema/patches/d7a1104/`: solo la 03.
- `.github/workflows/anathema-prova.yml`: `trustcache.bin` e `trustcache.tsv` nel file cifrato (facoltativo: la correzione
  2 di `chiavetta-intel.sh` li legge dalla chiavetta).
- `tools/ricerca-igpu/metal-installa.py` e lo script Metal della live: con la lista accesa WindowServer perde
  `DYLD_INSERT_LIBRARIES`. Scegliere fra `anx_tc_platform=0`, `anx_dyld_flags=255` o una nostra patch ad AnathemaAMFI
  (`policy.c`, `anx_dyld_policy`) che lasci le `DYLD_` solo a WindowServer. Da provare sulla copia nuova.
- `tools/ricerca-igpu/metal-iop.py`: niente da cambiare (stessa distanza di fix40, la cache non è nella lista).
- `.github/workflows/prova-igpu-macos.yml` (ramo `prova/a28`): input `anathema_chiavetta` e sezione «Anathema: caricatore, lista
  di fiducia e AnathemaAMFI» nel rapporto. Utile anche in futuro per provare una versione nuova senza rifare la copia.

**Consiglio su `ANATHEMA_REV` (è di B, serve il sì del proprietario):** la 0.1.2 (`a8b20fb`) non ha nessuno di questi cambi: si
può spostare prima, provandola come la 0.1.0. Il `main` `d7a1104` per i driver Intel va (chiavetta del `main` su sistema 0.1.0),
ma non è una versione pubblicata: gli autori stessi scrivono «no release from main until #441 is in». Meglio aspettare la loro
prossima versione con la lista di fiducia (0.2.0?) e intanto preparare con F le correzioni qui sopra. Poi una copia nuova e una
prova `si-iop` con la lista accesa prima di spostare.

#### F: adeguamenti per l'Anathema nuovo (24/12, sessione F, agenti F1-F6; copia completa di `d7a1104` riuscita)

**In breve.** Passare alla **0.1.2** (`a8b20fb`) è facile: per la nostra strada non cambia niente, le patch 03 e 04 si
applicano, e basta una copia completa nuova. Passare al **`main` `d7a1104`** cambia molto. C'è la lista di fiducia
(trust cache), caricatore e collezione vanno in coppia, e WindowServer diventa un programma «di piattaforma». Gli
adeguamenti sono pronti sui rami e si accendono solo con la versione nuova: con la 0.1.0 non cambia niente. **Manca la
copia completa di macOS fatta con `d7a1104`** (5 ore, non lanciata). Le prove vere si possono fare solo su quella.

- **F1, patch e strumenti** (ramo `anathema/main-d7a1104` `35c0c13`, da `prossima-versione`; `prova/f1` `d763c98`):
  - macOS, KDK e Rust non cambiano (26C62, KDK 26C60, 1.99.1).
  - **`a8b20fb`:** `patches/a8b20fb/` con la 03 e la 04 senza modifiche, e `m27src-a8b20fb.Cargo.lock` (uguale a quello della
    8083935).
  - **`d7a1104`:**
    - la 04 non serve più, perché il passo 05 ora estrae la cryptex App (`763a7b71`);
    - la 03 è rifatta con `DELETE_SRC_ROOT=1`, perché il passo 81 ora fa la lista leggendo `root27` (`db9d87fa`): `root27`
      va tenuto fino all'81 e poi cancellato, altrimenti lo spazio della macchina di GitHub non basta;
    - il `Cargo.lock` ufficiale è stato corretto dagli autori (`84d1791c`): il nostro è uguale.
  - **`costruisci-in-alpine.sh`:**
    - costruisce il caricatore con `tools/build-loader.sh`, quando c'è;
    - tiene `root27` fino all'81 solo se serve;
    - con `importa` rimette `trustcache.bin`, e `anathema-prova.yml` lo mette nella copia «risultato».
  - **`anathema-identita.patch`** (su `prova/f1`, perché `prossima-versione` non ha quel file) ora si applica a tutte le
    versioni, da `9a5310c` a `d7a1104`.
  - **Strumenti compilati** con le patch applicate: `51555874752` (`d7a1104`) e `51555891881` (`a8b20fb`), **tutte e due
    riuscite**.
- **F2, chiavetta e caricatore** (ramo `prova/f2` `dfe6d7a`):
  - fino alla 0.1.2 il passo 70 è identico;
  - nel `main` il passo 70 si ferma senza `trustcache.bin` del volume giusto, oppure se nella collezione AnathemaAMFI non
    prende il controllo (`40633931`); `M27_AMFI_POLICY=0` è rifiutato (noi non lo usiamo);
  - il caricatore controlla la lista prima del kernel (`f6249666`);
  - **caricatore e collezione vanno in coppia:** il caricatore nuovo non avvia le collezioni della 0.1.0 e della 0.1.2;
  - `chiavetta-intel.sh` riprende la lista dalla copia (`trustcache.bin`, oppure la collezione della sua chiavetta, letta con
    il nuovo `lista-fiducia.py`, provato byte per byte contro `anathema-media` vero); con una copia senza lista mette
    `anx_no_trust_list=1`;
  - di base entrano anche AnathemaPS2, I2CHID e AMDGPIO (`M27_INPUT`), AppleKeyStore e, con la rete, AnathemaRGE;
  - test: `tests/test_lista_fiducia.py`; suite intera 590 OK.
- **F3, collezioni con i driver Intel** (ramo `prova/f3` `f424197`, da `guida/metal-intel`):
  - **non toccano il nostro passo 70**, che rispetta comunque la loro regola: aggiunge i kext Intel e HMLGraficaIntel e non
    toglie nessuno dei 73 kext della copia:
    - `61b2b397` (kext mancanti);
    - `--installed-xkc` (`6f737459`, `9c4f920b`);
  - **attenzione:** una collezione ufficiale rifatta su un sistema installato con la nostra chiavetta verrebbe rifiutata,
    perché le mancano i kext Intel;
  - la lista (`084301ec`) contiene solo programmi Mach-O: niente kext, e i nostri pezzi restano fuori, come Anathema fa con i
    suoi;
  - `chiavetta-intel.sh` prende la lista, la controlla sul `target_uuid` e, dopo il passo 70, controlla la regola dei kext e
    che la lista sia arrivata intera;
  - nuovo `collezione-anathema.py`, e nuovo job `collezione` in `prova-igpu-macos` (input `solo_collezione`, `versione_kc`);
  - **prove di sola collezione, tutte riuscite:**
    - `51556300635` (0.1.0);
    - `51556277109` (`d7a1104` senza lista);
    - `51556289036` (`d7a1104` con lista finta, ritrovata intera).
- **F4, diritti AMFI** (ramo `prova/f4` `0d68b57`):
  - `b473d35b` rifiuta solo programmi fuori lista che dichiarano un diritto riservato ad Apple (`com.apple.private.*` tranne
    `signing-identifier`, `rootless`, `system-task-ports`, `task_for_pid-allow`, `keystore`): conta solo il CDHash;
  - **nessuno dei nostri pezzi verrebbe ucciso:**
    - quelli compilati con lld non hanno diritti;
    - `m27aot --sign` senza `--entitlements` li cancella (verificato);
    - i pacchetti Intel di Tahoe con la firma di Apple non ne hanno;
  - controllato con il codice vero di AnathemaAMFI (`diritti-amfi.py --giudice`): run `51556956618`, `51557610405`,
    `51558228802`, tutte riuscite;
  - mettere CDHash nostri nella lista si può (`--scrivi-lista`, poi `trust-cache-embed`), ma li renderebbe di piattaforma:
    oggi non serve;
  - **guasto vero:** con la lista WindowServer è di piattaforma e AnathemaAMFI gli toglie le variabili `DYLD_`, quindi
    `--inserisci` non porta più `HMLMetalAdattatore` (l'aveva previsto anche A28);
  - **rimedio pulito pronto, spento:** con `HML_ADATTATORE_NEL_DRIVER=1` in `metal-pezzi.sh` il driver Metal rifirmato chiede
    lui l'adattatore, con un `LC_LOAD_WEAK_DYLIB` messo da `aggiungi-dylib.py --libera-sezioni`;
  - è provato sul driver vero e rifirmato con m27aot, **non ancora su macOS**;
  - `anx_ent_refuse=0`, `anx_dyld_flags=255` e `anx_tc_platform=0` vanno usati solo per la diagnosi.
- **F5, `metal-iop.py` e `--gpu`** (ramo `prova/f5` `1f57955`, da `prova/schermo-metal`):
  - `--gpu` (`c87e5d82`) toglie fix40 dalla cache e fix39 dalle preferenze, e mette il byte del fornitore di CoreDisplay
    (128084084, da 1 a 2), che serve al loro AnathemaFB;
  - la cache rifirmata ad hoc va bene con l'AMFI nuovo, perché non è nella lista;
  - **per Intel fix39 va tolta** (`UseIOPresentment` guarda `useIOP*`): lo facciamo già con `--togli-fix39` in tutte le prove
    `si*`/`live`; il byte del fornitore non serve;
  - `metal-iop.py` ha `--fornitore`, `--fix39` e `--come-gpu`, spente di base, e riconosce una copia fatta con `--gpu`; senza
    opzioni fa quello che faceva prima;
  - run **`51556115672` riuscita** (cfl, copia 0.1.0, `si-iop` più `hml_gpu=1`, 15 min): `CompositorMetal`, circa 4.800 command
    buffer senza errori, nessun panic;
  - la pipeline a script che usiamo **non ha `--gpu` nemmeno in `d7a1104`**: si tiene `metal-iop.py` dopo la scrittura, oppure
    una patch nostra con `HML_GPU=1`;
  - `anathema-core build --gpu` vuole gli assets del loro Metal sopra Vulkan e va provato prima.

- **F6, adattatore Metal caricato dal driver** (ramo `prova/f6` `1f6f76e`, da `prova/f4` con workflow e pezzi Metal di `prova/f5`):
  - nuovo input `adattatore=driver` in `prova-igpu-macos`: pezzi costruiti con `HML_ADATTATORE_NEL_DRIVER=1` (il driver Metal
    rifirmato ha un `LC_LOAD_WEAK_DYLIB` verso `/usr/lib/HMLMetalAdattatore.dylib`) e `metal-installa.py` senza `--inserisci`;
  - run **`51605491826` riuscita** (cfl, copia 0.1.0, `si-iop` con `hml_gpu=1`, 20 min):
    - nel plist di WindowServer niente `DYLD_INSERT_LIBRARIES`;
    - l'adattatore arriva con il driver e aggiunge i 12 metodi;
    - **`CompositorMetal`**, 56 pipeline riuscite e 0 fallite;
    - **8.921 command buffer** a 800 s con 0 errori (F5: 4.797 a 540 s);
    - nessun panic, nessun crash;
  - differenze rispetto a `--inserisci`:
    - l'adattatore entra anche in SecurityAgent e VTDecoderXPCService (solo i metodi, nessun problema);
    - arrivando con `dlopen`, dyld non applica le sue interposizioni: mancano le righe IOKit, IOServiceOpen e pref della
      traccia, e le risposte finte `hml_finta`/`hml_identita` (servono solo per la diagnosi);
  - **non provato con la lista accesa**: va rifatta la stessa prova sulla copia di `d7a1104` (`51586887077`);
  - quando si sposta `ANATHEMA_REV`: `metal-installa.py` e lo script Metal della live senza `--inserisci`, con l'adattatore nel
    driver.

**Copia completa con il `main` `d7a1104` (run `51586887077`, riuscita, 24/12 12:58-18:27, circa 5 ore e mezza).**
- passi 05-50 OK (40-aot 259 min); niente `riusa_programmi_da`, m27aot ricompilato da zero;
- passo 81 OK in 11 min: lista di fiducia `trustcache.bin` con **5.115 programmi** (1.014 m27aot, 4.236 di Apple non
  toccati, 21 di Apple corretti dalla pipeline, 5 lasciati fuori), 112 KB; `root27` tenuto fino al passo 81 come previsto;
- spazio: massimo 82 GB usati su 105 (24 GB liberi dopo il passo 50), 30 GB usati dopo il passo 81 (`root27` cancellato);
- 82-disk, 70-stick (caricatore nuovo con la lista) e **90-boot OK** (15 min, 41 immagini rimaste sulla macchina, non
  pubblicate); al caricatore la lista risulta «5115 programs, checksum ok», nessun errore nel registro seriale;
- copia cifrata salvata: `PERSONALE-cifrato-anathema-risultato-finale` (12 GB, con `trustcache.bin`) e
  `PERSONALE-cifrato-anathema-programmi-ricompilati` (3 GB, riusabile con `riusa_programmi_da=51586887077`);
- prossime prove su questa copia: `prova/f6` (`adattatore=driver`, `metal=si-iop`) con la lista accesa e la collezione
  Intel di `prova/f3`.

**F17 (26/12): immagini dello schermo simulato come PNG in uno zip AES-256, da aprire con doppio clic e password.** Ramo `prova/f17` `f6df355` (da `prova/f14` `98bbf49`), non unito.
- `salva_schermo=si` ora funziona così, sulla macchina della run:
  - i PPM diventano PNG e vanno, con un `LEGGIMI.txt`, in uno zip AES-256 (`7z -mem=AES256`, mai ZipCrypto) con la password `CHIAVE_PERSONALE`;
  - un controllo rifiuta lo zip se un file non è AES-256;
  - i file in chiaro si cancellano sempre;
  - si carica solo lo zip, nell'artifact `PERSONALE-cifrato-schermo-simulato-<run>`, tenuto 7 giorni.
- Il modo vecchio resta disponibile con `salva_schermo=openssl`.
- C'è un'immagine nuova, `prima-di-spegnere`. L'«ultima» non si sovrascrive più con un piano a 0.
- Run `51938901070`, **riuscita**: skl/HD 530, `si-iop`, 25 min, `eu=on,blitter=on,attribuzione=on`.
  - CompositorMetal, 56 pipeline riuscite e 0 fallite, 7.171 command buffer con 0 errori, nessun panic.
  - 312.176 comandi di disegno 3D.
  - Lo schermo esce quasi nero (2% acceso, `000=97% f00=1%`), mentre il cfl di F14 era grigio. È da capire.
- Immagini: `PERSONALE-cifrato-schermo-simulato-51938901070`, sha256 dello zip `5eafc79b…19062a`, tenute fino al 02/01/2027. Nel registro la password compare solo come `***`.
- **Cosa mostrano le immagini** (guardate dal proprietario; qui solo la descrizione a parole): la **schermata di accesso di macOS**.
  - In basso la scritta «Your password is required to log in», leggibile, con il cursore nel campo della password e dietro una striscia dello sfondo sfocato disegnata giusta.
  - In alto al centro il riquadro dell'utente: all'inizio solo i bordi, nell'ultima immagine un rettangolo rosso pieno.
  - Tutto il resto è nero: manca lo sfondo sfocato a tutto schermo.
  - Ipotesi: nero perché l'interprete EU legge sempre il livello 0 (niente mip/LOD per la sfocatura); rosso per un formato a un solo canale letto come rosso.
  - Quindi sulla HD 530 simulata macOS con Metal arriva al login.

**F18 (26/12): sfondo del login e rettangolo rosso nella HD 530 simulata.** Ramo `prova/f18` `3ee9e7e` (da `prova/f17` `f6df355`), non unito.
- Lo sfondo nero di F17 non dipendeva da mip e LOD. Erano disegni che l'interprete EU rimandava a disegno-3d, quasi sempre per il tempo (13.135 disegni). Lo stesso PS eseguito davvero dà la foto sfocata.
- Opzioni nuove, tutte spente di base e valide solo con `eu=on`:
  - `eu-tempo=N`: con 100 i disegni non tornano mai a disegno-3d (QEMU può fermarsi qualche secondo per fotogramma);
  - `eu-kernel=N`: codice letto fino a 256 KB (prima 16 KB, tre PS grandi non giravano);
  - `eu-lod=on`: livelli mip di Gen9, LOD, filtro trilineare, render target a LOD > 0;
  - `eu-salti=on`: jmpi con il salto in un registro; un'istruzione sconosciuta ferma solo il suo thread;
  - `eu-traccia=HASH:HASH`: valori istruzione per istruzione dei primi due thread di un PS, solo numeri.
- `prova-eu` e `prova-3d` passano.
- Run skl/HD 530, copia `51178794578`, `si-iop`, 25 min, `eu=on,blitter=on,attribuzione=on,eu-tempo=100,eu-lod=on`, `salva_schermo=si`. Tutte e 4 riuscite, CompositorMetal, nessun panic:
  - `51955542356` (`eu-kernel=65536`): **sfondo sfocato a tutto schermo**, 97% acceso, 738 colori; resta un po' di rosso (`f00=1%`);
  - `51962658388` (`eu-kernel=262144`): fondo bianco, lo sfondo non arriva sullo schermo;
  - `51970356183` (`+eu-salti=on`): fondo bianco, niente rosso;
  - `51977808336` (come la precedente): **sfondo sfocato a tutto schermo**, 95% acceso, 575 colori, **niente rosso**, solo 84 ritorni a disegno-3d.
- Il rosso veniva dai ritorni a disegno-3d e da codice decodificato fuori posto; con `eu-salti=on` sparisce. Non è un problema di canali scambiati (tutte le superfici hanno la selezione dei canali normale).
- Immagini in `PERSONALE-cifrato-schermo-simulato-<run>` (zip AES-256), tenute fino al 02/01/2027. sha256 degli zip: `51955542356` `cc4e46b0…60cc88`, `51962658388` `329bd8ed…a445c390`, `51970356183` `c57ee7f1…325b99`, `51977808336` `986fa7b5…eff2bd`.
- Da fare:
  - il riquadro dell'utente ora non si disegna: la texture 305x115 da cui parte è vuota; va visto chi la riempie (attributi flat, disegni mancanti);
  - perché lo sfondo a volte non arriva sullo schermo (2 run su 4);
  - il PS `a4e76b53055a78be` senza fine (EOT), solo nei disegni dell'inizio;
  - la causa della decodifica fuori posto, che `eu-salti` per ora solo tollera.

**F19c (26/12): sfondo del login che a volte manca, confronto delle run e frequenza.** Ramo `prova/f19c` `06b6052` (da `prova/f18`), non unito.
- Opzione nuova `riepilogo-schermo=N`, spenta di base: ogni N secondi simulati i punti accesi e i colori dello schermo, solo numeri.
- Nelle 4 run di F18 i messaggi di macOS sono uguali: niente panic né riavvii della GPU, sempre CompositorMetal, stesse pipeline.
- La differenza è chi scrive il fondo dello schermo: nelle buone la foto, nelle bianche un riempimento a tinta unita (PS `99e404dd`, colore dai vertici). Il PS dello sfondo gira sempre e legge il video giusto, ma nelle bianche disegna solo la striscia in basso.
- Non dipende dal tempo: la scelta è fatta al primo fotogramma acceso e non cambia per 13-17 minuti. Non dipende nemmeno dall'ora del login né dalla macchina.
- Tre run identiche alla `51977808336` (`51998749969`, `51998758383`, `51998766353`), tutte riuscite e senza panic, sono uscite senza foto: fondo `fff` o `bbb` all'83-84% con la striscia e i riquadri. La foto arriva 1 volta su 4 con quella configurazione, 2 su 7 in tutto.
- Il colore di riserva cambia da run a run, quindi sembra una scelta di WindowServer, non un disegno sbagliato del simulatore. Da capire perché lo strato della foto non viene composto (con F19a e F19b).
- Immagini in `PERSONALE-cifrato-schermo-simulato-<run>`, sha256 dello zip interno: `51998749969` `42bfb1e2…4343eb`, `51998758383` `e82c10d5…8fdf38`, `51998766353` `f4f5390a…9f745546`.

**F19a (26/12): sfondo del login che a volte manca, lato schermo.** Ramo `prova/f19a` `b69bf3d` (da `prova/f18`), non unito. **Il lato schermo è escluso.**
- Opzione nuova `traccia-display=on`, spenta di base: righe `disp` ogni 60 s, solo numeri (piani, cambi di immagine, vblank in ritardo, chi scrive e chi legge le immagini grandi). `prova-eu` e `prova-3d` passano.
- In tutte le run il piano alterna gli stessi due buffer e mostra quello giusto. I due buffer hanno tutti e due il bianco o tutti e due la foto: li riempie il PS di copia `552ee23e` da un'immagine intermedia, che nelle run bianche scrive al primo fotogramma il riempimento `99e404dd`. Dopo, il PS dello sfondo disegna migliaia di volte, ma solo nella parte cambiata.
- VBlank Timeout, selettori del framebuffer e vblank in ritardo ci sono anche nelle run buone: non spiegano la differenza.
- Run (tutte e due riuscite, nessun panic): `51998969744` bianca; `51998981563` con WindowServer quasi fermo (25 command buffer, nessun cambio di immagine dopo il minuto 4, schermo grigio). sha256 degli zip: `066ae63d…52d72f`, `22559a33…acf24`.
- Resta da capire, lato WindowServer o video, perché al primo fotogramma lo sfondo non ha la foto.

**F19b (26/12): sfondo del login che a volte manca, il video sorgente.** Ramo `prova/f19b` `8990d4f` (da `prova/f18`), non unito. **Il video sorgente è escluso.**
- Opzione nuova `eu-sorgente=HASH:HASH`, spenta di base, solo numeri: texture lette e render target dei PS scelti, contenuto, chi li ha scritti e quando, riquadro e scissor dei disegni. `prova-eu` e `prova-3d` passano.
- Il video dello sfondo (R8 + R8G8 3840x2160, tiling Y) è lo stesso in tutte le run: mai vuoto, scritto una volta dal blitter e poi fermo, nessun lavoro sui motori video, letto giusto dall'interprete. Con piani vuoti uscirebbe un verde scuro, non il bianco.
- Lo sfondo esce solo se WindowServer chiede una volta il PS dello sfondo con lo scissor a tutto schermo, pochi secondi dopo la copia del video. Nelle run senza foto lo chiede solo per piccoli pezzi.
- Run, tutte riuscite: `51998917270` senza foto (grigio `aaa=55%`); `52006786085` e `52013555329` con foto (98% e 95% acceso). sha256 degli zip: `b72f5897…475b9c`, `6e4223f7…306882`, `25040e22…817c3d`.
- Da misurare, in una run senza foto, quando arriva la copia del video rispetto al primo fotogramma: se arriva tardi, è una corsa nei tempi fra la copia del blitter (o il suo avviso di fine) e la prima composizione. Da guardare a parte un comando blitter 0x53 saltato in tutte le run.

**F22 (27/12): audio del NUC8 (Realtek ALC235, controller 8086:9dc8).** Ramo `prova/f22` (da `prova/h6` `24ba300`), non unito.
- **Commit per la chiavetta e la live (candidato per la 1.11): `bb5130a`**, da mettere sopra l'audio di H (`prova/h6`). AnathemaHDA (una riga nuova nella patch di H) e IOAudioHDA (`ioaudiohda-realtek-coef.patch`, nuova) spengono il bit 9 del coefficiente 0x10 come fa Linux, solo sull'ALC235: con il bit acceso il codec resta muto. La guida riconosce già l'ALC235 come ogni Realtek (test aggiunto).
- **Commit del simulatore: `9f76c7a`.** Codec finto `alc235` con i piedini letti su un NUC8 vero (0x12 microfono digitale interno, 0x19 presa combinata, 0x21 cuffie), opzione `muto-coef10`, controller `hml-hda-9dc8-nuc8`. Il Linux di prova (`52036003844`) è riuscito.
- **Prove macOS** (cfl, copia `51178794578`, `metal=live`, 35 min, `alc235,muto-coef10=on`), tutte e due riuscite e senza panic:
  - AnathemaHDA `52031159520`: tono a 1000 Hz alle cuffie, in Core Audio «Headphones», «Internal Microphone» e «Microphone (rear)»;
  - IOAudioHDA `52031162747`: tono alle cuffie e all'HDMI, in Core Audio «Headphones», «HDMI» e «Internal Microphone».
- Test: 690 OK.
- Da fare: leggere sul NUC8 vero, con `hml-audio-info` dalla live, i piedini del BIOS e il coefficiente 0x10 (AppleALC li riscrive, quindi non li conosciamo). IOAudioHDA non usa il microfono della presa combinata. Il simulatore non imita il modo headset della presa né il microfono digitale invertito.

**F21 (27/12): perché il riquadro dell'utente non si disegna.** Ramo `prova/f21` `5ea0f21` (da `prova/f20`), non unito.
- Causa trovata: il VS `d8e2add6fe035368` dei disegni del PS `20755038314d00a4` riceve a zero il registro di costanti `r3` (buffer 1 di `3DSTATE_CONSTANT_VS`, da `+0x20`). Il VS fa il reciproco di uno dei 4 float di `r3.16`-`r3.28`, quindi i vertici arrivano con x infinita o NaN: nessun punto, la superficie 0xd1 resta pulita e tutta la catena che segue (0x84, sfocatura, composizione) lavora su zeri.
- I PS `9b97…` e `7eb8…` sono giusti: fanno l'ombra sfocata di una forma che qui è vuota.
- Corretti due errori veri del simulatore, dietro opzioni spente: `ppgtt-64k=on` (pagine da 64 KiB con la voce 16*k come Gen9 e i915; macOS non le usa) ed `eu-kernel` fino a 4 MB (il PS `a4e76b53055a78be` del riquadro è di 681 KB e prima tornava a disegno-3d; ora gira ma a volte va in ciclo; con `eu-tempo=100` blocca QEMU, usare `eu-tempo=90`).
- Nuove righe `eu traccia disegno`, `eu traccia kernel` e traccia del VS dei PS seguiti. `prova-eu`, `prova-3d`, `prova-ppgtt` passano.
- Run: `52030212213` (sfondo presente), `52037882287` e `52054270881` (sfondo assente, il problema noto di F19), `52044570897` annullata (QEMU bloccato).
- Prossimo passo: trovare chi scrive quei 32 byte di costanti (CPU, comandi MI o shader); serve una storia delle scritture per pagina fisica anche per CPU e MI. Poi il ciclo del PS a4e7 (`add` indiretto e destinazione indiretta align16).

**PC vero di un amico (28/12, i5-6600, HD 530, Z270, RTL8111, ALC887): installato con la chiavetta completa e funziona, anche con tutti i processori.** Rapporto del proprietario con foto, non pubblicate. Installato dalla chiavetta completa con «Driver Intel» «con Metal» e senza OpenGL: la guida ha segnato pronti i driver grafici Intel, Metal, la rete Ethernet e l'audio. In macOS 27: Informazioni di sistema → «Intel HD Graphics KBL CRB», Device ID 0x5912, VRAM 1536 MB, **Metal 3**, monitor 1920x1080 a 75 Hz, colore a 30 bit; Impostazioni → Rete: «Ethernet Adapter (en0) Connected», Safari apre google.com. Poi «Processori» → «Prova con tutti i processori»: macOS 27 parte con tutti e 4 i core e secondo l'amico è molto più veloce. Aggiornamento (28/12): secondo il proprietario all'amico **funziona tutto**. Restano solo piccoli blocchi saltuari di qualche secondo, per esempio quando si apre Informazioni di sistema (finestra bianca, poi si riempie), poi va avanti: probabilmente lavoro in sottofondo dei primi giorni (indicizzazione, servizi che si riavviano) o il tipo di disco; chiesti il tipo di disco, Monitoraggio Attività durante un blocco e `/private/var/tmp/HMLMetal.log`. L'OpenGL accelerato non è consigliato per questo (non riguarda scrivania e finestre, mai provato con Metal).

**NUC8i7 «BE» vero di un amico (28/12, UHD 620 8086:3ea9, i7-8560U): macOS 27.3 con il driver Intel.** Rapporto di A dal proprietario. Prima installazione senza la scelta dei driver: «Display 5 MB». Dopo la reinstallazione con la chiavetta `52224618671`: Informazioni → Grafica «Intel HD Graphics CFL CRB 1536 MB», monitor riconosciuto con l'EDID (1600x900). È lo stesso schema della HD 530 vera («KBL CRB»): la strada di F28a (3EA9 presentata come 3E9B) funziona sul PC vero almeno fino al driver dello schermo e dell'acceleratore. Mancano: Metal Support, rete, audio, Wi-Fi, e i comandi ioreg/log di HMLGraficaIntel. Nota: i dati «Iris Plus 655, 0x3ea5» arrivati prima venivano dal suo macOS Tahoe con OpenCore (device-id finto 0x3EA5 nella sua EFI), non da macOS 27: su Tahoe anche la 3EA5 va con Metal 3, utile come alternativa.

**F27b (28/12): il Wi-Fi 9560 del NUC8 con itlwm.** Ramo `prova/f27b` `45e210d` (da `prossima-versione` `444566b`), non unito.
- itlwm 2.3.0 guida la 9260 e la 9560/9462/9461 integrata con la stessa parte iwm della 8265 (firmware iwm-9000-46 dentro lo stesso kext, scelta dal solo ID del dispositivo). B si era fermato alla 8265 perché Anathema guida la 9560 con AnathemaWiFi, che però da noi era spento. `WIFI_ITLWM` comprende 2526, 9df0, a370, 30dc, 31dc; tolta la 4165, che itlwm non sceglie.
- Chiavetta e live: `52f60ad`, `48f6686` (corredo con `cfl||no||wifi|ioaudiohda` al posto di `rete1`; con M27_WIFI itlwm resta fuori). Solo simulatore: `rete=wifi9560` (iwl-9560 del QEMU di Anthem, con due correzioni del modello per itlwm). Test: 811 OK.
- Run `52184278541`, `52193832716`, `52202422532`, `52211423044`: collezione da 34 MB senza simboli aperti, macOS parte, nessun panic, rete via cavo a posto; itlwm arriva fino al firmware di lavoro e ai contesti PHY, ma non all'associazione (l'ultima si blocca prima, forse una gara saltuaria).
- Scelta di F: per la chiavetta va F27a (driver di Anathema, `anawifi`), che nel simulatore si associa, prende DHCP e naviga. F27b resta sul ramo di prova come alternativa (ha anche gli adattatori USB).

**F34 (30/12): chiavette che non comparivano.** Ramo `prova/f34` `adc1b34` (`cb3938f` le correzioni), da `prova/f33a`, non unito.
- Segnalazione: «Salva rapporto» non vedeva la chiavetta. Causa più probabile: con la live in memoria si toglie la chiavetta e se ne mette un'altra, che prende lo stesso nome (`sdb`) ed era creduta la chiavetta della live, quindi esclusa (corretto da F33a con il diskseq). Altre cause: FAT32/exFAT sul disco intero e NTFS mai accettati; «Salva rapporto» spento senza la chiavetta HACKINTOSH; l'elenco non si aggiornava.
- Ora `save_candidates()` mostra ogni chiavetta con il motivo e cosa fare (vuota, Linux/Mac, BitLocker, sola lettura); si salva anche su NTFS (ntfs3) e su un disco intero; finestra nuova `SaveTargetModal` che si aggiorna da sola (rapporto Anathema, HackMate Assistenza, «Salva rapporto»); della chiavetta della live solo la FAT32 di Rufus con il sistema in memoria; schede SD per il rapporto sì, per HackMate no; un'altra copia della live riconosciuta dall'etichetta.
- Test: `tests/test_chiavette_salva.py` (23) più 3 in `test_guide.py`; prova su file system veri `prova-chiavette` run `52654177673` riuscita (loop con trasporto USB finto).
- Da decidere (proprietario): togliere del tutto la possibilità di riusare la chiavetta della live come destinazione di HackMate (oggi voluta e documentata, con conferma, solo con il sistema in memoria).

**F32f (30/12): .NET Desktop Runtime 10 per HandBrake.** Ramo `prova/f32f` `a406b0b` (da `prova/f32e` `2035537`, con `prova/f32d` unito), non unito.
- Catalogo: `dotnetdesktop10` 10.0.16 (LTS), x86 e x64 da builds.dotnet.microsoft.com, gruppo .NET, licenza come .NET 8; sha512 del `releases.json` di Microsoft (anche per .NET 8), sha256 e dimensioni misurate. Verifica: run `52732983510`, `52733497894`, 37 file su 37 uguali.
- App: riconosce il messaggio dei `.exe` dei programmi .NET 5+ («You must install (or update) .NET…», «Framework: 'Microsoft.WindowsDesktop.App', version …», «App host version: …») e propone `dotnetdesktop6/8/10` secondo la versione maggiore; Wine parte con `DOTNET_DISABLE_GUI_ERRORS=1`. Prove Swift verdi (run `52733497858`). Senza licenze (run `52739266502`) HandBrake 1.12 viene riconosciuto come `dotnetdesktop10` e con «Non ora» non si scarica niente.
- **Giro con `licenze_microsoft=AGREE` (run `52746545724`, lanciato da F, «Accetta sempre le licenze Microsoft» del proprietario): HandBrake 1.12 chiede .NET, l'app riconosce `dotnetdesktop10`, la licenza è accettata, .NET 10 si installa (codice 0) e HandBrake si apre in 57 s (finestra «HandBrake» 1060x690).** Il giro senza consenso non scarica niente (la run è rossa solo per quello, atteso). Da fare: unione in `anatema-windows`.

**F36c (30/12): chiavetta e live, la grafica completa unita e provata nella live vera.** Ramo `prova/f36c` `c39d916` (da `prova/f36a` `5541559`, con `prova/f34` `adc1b34` unito), non unito. **Candidato «chiavetta e live» per la versione dopo la 1.13.**
- Il servizio ha tutte le «Richieste di F36a»: batteria, SSID della live e stessa rete Wi-Fi anche in macOS (la password resta nel servizio e in `/run/hml/wifi-live.json` 0600, mai nella pagina; anche nella guida testuale, «La stessa rete della live»), voci delle licenze e passo «File gratuiti di Apple», nome utente in sola lettura, ogni chiavetta di `save_candidates` con il motivo, copia di HackMate Assistenza, interruttori portatile e lingua di macOS.
- La strada HackMate porta il nome della versione che installa davvero (es. «macOS Ventura 13», da hwprobe); con la chiavetta completa e grafica Intel macOS 27 Golden Gate (Anatema) è proposto per primo con tutti i driver; con la ISO semplice nell'automatica non compare (solo «Prepara» nella guida). Testi corretti su che cosa si cancella; difetto vero corretto: `install_places` non riempiva `keep` («Resta com'è: niente» accanto a Windows). Installatore semplice dalla pagina iniziale, da Strumenti, da F9 e con `hml.installatore=semplice`.
- Prova in QEMU della ISO del ramo (run `52736181870` verde, su `2b7006e`, prima della correzione di `keep`; modalità di prova con grafica di un NUC8 finta, `hml.prova_pc=nuc8`): automatica fino all'installazione finta, rete, rapporto, assistenza, strumenti, esperti con spazio libero accanto a Windows, installatore semplice; 22 immagini in `tools/installatore-grafico/schermate/f36/qemu/`, 12 mandate al proprietario. Suite 1278 test verde salvo `test_hmlassist` (noto).
- Restano: nella pagina finale «È una prova di ricerca» da togliere (indicazione del proprietario), voce del menu di avvio scritta da efibootmgr ancora «macOS 27 (Anathema)», preparazione di macOS 27 e di una EFI nuova nella guida testuale, prova su un PC vero.

**F40a (30-31/12): banco di prova dell'avvio dei programmi Windows.** Ramo `prova/f40a` `b2f382d` (da `prova/f39` `b50e576`), da unire nei rami F40. Workflow `prova-avvio-windows.yml` (sui rami `prova/f40*`; al push solo controlli Linux, misure a mano o con `[misura]`; ingressi `unito_da`, `app_da`, `programmi`, `ripetizioni`, `mac`, `variabili`, `prima`, `preparazione`, `opzioni`, `licenze_microsoft`) e `tools/avvio-windows/` (`banco.sh`, `orologio.m` che guarda da fuori processi del prefisso e finestre ogni 25 ms, `ciao.c` di riferimento, `analizza.py` con `confronta`, formato `avvio-windows/1` in `LEGGIMI.md`). Misura finestra, disegno (Vision) e prefisso quieto in quattro scenari (a primo avvio, b server acceso, c dopo `wineserver -k`, d dopo `purge`), diretto e dall'icona dell'app, mediana di 3, più la scomposizione (prefisso, server, DLL con i tempi, `sample`, caratteri, registro). Riferimento Intel (motore `52749995713`, app `52757840043`, run `52851603979`), finestra a server spento → acceso: ciao 4.5 → 2.1 s, 7-Zip 3.7 → 1.2 s, Notepad++ 5.6 → 2.9 s, Paint.NET 5.4 → 2.8 s; LibreOffice disegnato 17.0 s (44-47 s al primo avvio). Cause principali: cache dei file del Mac vuota +5-9 s a ogni avvio; server e servizi a freddo circa 2.5 s (servizi in fila, prima DLL del programma dopo ~1.9 s); wineboot 22 s alla creazione del prefisso; pause dopo schannel/rsaenh (LibreOffice 7.5-9.5 s, Paint.NET 2.5 s; ipotesi: archivio ROOT dei certificati ricostruito a ogni processo); winedevice e wineserver che usano il processore a riposo (da correggere prima di tenere il server acceso); aprire un `.exe` dall'app costa 1.8-2.1 s in più (`strumento.exe elenco`). Word nei registri di D (`52775569629`): finestra 15-31 s, disegno 26-43 s, appesantito dalla mancanza di scheda grafica sui Mac di GitHub e dal servizio `OfficeClickToRun.exe`. **Per D:** proposta di rilanciare la parte `avvii` di Office con `WINEDEBUG=+timestamp,+pid,+loaddll,+process,err+all` su un avvio di Word, `orologio` al posto del controllo che lancia un processo Wine, un avvio con `wineserver -p` già acceso e uno dopo `sudo purge`, e `orologio processi` prima dell'avvio (istruzioni in `LEGGIMI.md`). Non provati: Apple Silicon (run `52851606917` in coda); HandBrake con AGREE lanciato da F (`52873112525`).

**F40c (31/12): cache per l'avvio dei programmi Windows.** Ramo `prova/f40c` `2e1eaf2` (da `prova/f39` `b50e576`, con `prova/f40a` fino a `b2f382d`), non unito. Tre cose che valgono per tutti i programmi. 1) App: dopo l'ultimo programma Wine resta pronto 10 minuti (`wineserver -p`, nelle Impostazioni da 0 a 30). Chi riapre un programma non rifà l'avvio di Windows (2,5–3 s): Notepad++ 6,9 → 4,2 s, 7-Zip 4,1 → 1,7 s, LibreOffice 8,5 → 5,8 s (run `52822854258`). I processi di Wine non contano come parte del programma; un aggiornamento dell'app spegne da solo un Wine senza programmi. 2) Motore: `cache-caratteri.patch` (`WINE_CACHE_CARATTERI=1`, `C:\windows\fontfiles.dat`): dopo `purge` da 1,5 a 3,5 s in meno (LibreOffice 15,5 → 11,9 s); l'elenco dei caratteri dentro un programma passa da 0,1–1,2 s a 0,005 s. 3) Motore: `cache-certificati.patch` (`WINE_CACHE_CERTIFICATI=1`): aprire ROOT passa da 0,4–0,9 s a 0,1 s; Notepad++ e Paint.NET circa 0,5 s prima (run `52907596482`). Le due patch sono spente di base nel motore, l'app le accende. Motore `52873647196`: cambiano solo `win32u.so` e `crypt32`; finestre 118/118, giochi 11/11, Linux, velocità 0 perdite su 60, LibreOffice fa il PDF, serie Office verde (office rifatta in `52898406969`). App `52879801347` verde, 0 NO. Rosetta: la traduzione resta nella cache e la creazione dell'ambiente la assorbe, non serve pre-tradurre. La pausa di 9,5 s di LibreOffice dopo `schannel.dll` resta: probabilmente lavoro di rete di LibreOffice. Da fare: controllare nel diario dell'app che parta `wineserver -p600`; Office vero con l'app nuova (D); HandBrake/.NET con AGREE (run `52910559588` base e `52910561622` con `DOTNET_TieredPGO=0`, lanciate da F); lettura in anticipo dei file del motore per il primo avvio dopo un riavvio. **Per D:** in `prova-programmi-office.yml` mettere `APP_DA: "52879801347"` e guardare «Word, seconda»: se la prova non spegne Wine fra un avvio e l'altro deve scendere di molto, «prima» dovrebbe guadagnare dalle due cache.

**F40d (31/12): motore più veloce all'avvio.** Ramo `prova/f40d` `9365426f` (da `prova/f39` `b50e576`, con `prova/f40a`), non unito. Motore `wine-unito` run `52876699677` (sha `e45cfc8a066736f2f8fd4f9248a35c0ed5692c1e420618f9fbefc1c84c1882ea`) = motore di F39 più `servizi-dopo.patch` (services.exe: con `WINE_SERVIZI_DOPO=1` i driver partono subito come prima, gli altri servizi in un filo a parte mentre il programma si apre; senza variabile fa le stesse cose di prima) e `cache-certificati.patch` di cryptnet, **inutile e da togliere alla prossima costruzione**: Wine tiene già il certificato in cache, e usa lo stesso nome di variabile `WINE_CACHE_CERTIFICATI` della cache delle radici di F40c. Tutte e due spente di base. Serie uguali a F39: office 396/0 (rilanciato un lavoro con attività pianificate in ritardo su un Mac carico), finestre 118/118, disegno, d2d1, giochi, Linux 106, nome 14, velocità 0 perdite su 60, PDF di LibreOffice in 57/29 s. App `52902676397` 302 ok/0 NO. Misure a turno sullo stesso Mac Intel (`52878858613`, 5 giri): a freddo x0,82-0,94 (7-Zip 3,75 → 3,48 s, SumatraPDF 4,90 → 4,00 s, Notepad++ 6,58 → 6,18 s, LibreOffice 7,93 → 6,49 s), a caldo uguale. Senza guadagno: opzioni di compilazione (già `-O2`; LTO e `-O3` già provati da D), `WINEDEBUG=-all`, msync spento, caricamento delle DLL. Trovati: aprire le radici dei certificati costa 0,4-0,6 s a ogni processo (risolto dalla cache di F40c); il bus SDL di winebus usa 0,9 s di processore ogni 30 s con un programma aperto (`DARWIN_JoystickDetect`); con `[HKEY_LOCAL_MACHINE\System\CurrentControlSet\Services\winebus] "Enable SDL"=dword:00000000` scende a zero (impostazione dell'ambiente, da mettere nell'app, non fatto). LibreOffice ha 3,5-4,7 s di lavoro suo dentro soffice.bin. Per usare `servizi-dopo` nell'app serve `v["WINE_SERVIZI_DOPO"] = "1"` in `Motore.variabili()`. Non provati: Apple Silicon, Office vero, Mac vero. Strumenti: `prova-avvio-motore.yml` e `tools/wine-unito/avvio/`. **Per D:** rilanciare la prova di Office vero (come `52775569629`) con `UNITO_DA=52876699677`, una volta senza variabili e una con `WINE_SERVIZI_DOPO=1`.

**F40b (31/12): avvio più veloce, Wine tenuto pronto, preparazione all'apertura dell'app, ambienti copiati da un modello.** Ramo `prova/f40b` `89337e7` (da `prova/f39` `b50e576`, con `prova/f40a` `b2f382d`), non unito; solo l'app, motore non toccato. Tre impostazioni (Impostazioni › Avvio dei programmi): 1) `wineserver -p300` (Spento/1/5/15 minuti): dopo l'ultimo programma server, registro, servizi e scrivania restano pronti, poi si spengono da soli anche senza l'app (da fermo 8 processi, 86-108 MB); 2) all'apertura dell'app Wine si prepara negli ambienti esistenti (`strumento.exe pronto`); 3) i nuovi ambienti sono copie istantanee APFS (`clonefile`) di un modello fatto da `wineboot --init`, legato alla versione del motore. In più, solo nell'ambiente Programmi, winebus senza SDL (`senzaSDL` in `Motore.swift`; Giochi lo tiene per i controller): winedevice a riposo 0-0,3 s invece di 0,8-7,5 s. I processi di Wine non contano come processi del programma; un server senza programmi si spegne prima di un aggiornamento del motore o di un componente Microsoft. Misure sullo stesso Mac, app di prima → nuova (Intel `52880630338`, Apple Silicon `52825687396`): riaprire entro 5 minuti Prova 3,4 → 1,5 s, 7-Zip 4,5 → 1,5, Notepad++ 6,1 → 3,0, LibreOffice 8,2 → 5,8 (Apple Silicon 6,4 → 2,6 / 6,4 → 2,9 / 9,1 → 6,9 / 13,1 → 9,9); dopo l'apertura dell'app 7-Zip 4,1 → 1,0; creazione del secondo ambiente 22 → 5,5 s (Apple Silicon 54 → 20 s); a freddo e dopo purge invariato; con «Spento» come prima; la prima creazione di Programmi è più lenta di qualche secondo (salva il modello). Prove dell'app `52880608388`: 159 controlli, 0 NO. Banco di F40a `52909533028` contro `52851603979`: LibreOffice e Paint.NET «server spento» in modo app sembrano più lenti, ma nel modo diretto e nel confronto sullo stesso Mac sono uguali: da ricontrollare con due run vicine. Non provati: Office, «Giochi creato per primo», disco non APFS, macOS 27. Nota per D: `prova.sh` esce verde senza NO se il .dmg non si scarica (`52825797734`). **Sovrapposizione con F40c:** tutti e due tengono Wine pronto con `wineserver -p` e tolgono i processi di Wine da quelli del programma, in modo diverso: prima di unire bisogna sceglierne uno. **Per D:** `APP_DA: "52880608388"` in `prova-programmi-office.yml`, parte «avvii», confronto con `52775569629`.

**F46 (1/1): aiuto a distanza in modo automatico, sempre con l'ok di chi sta al PC.** Ramo `prova/f44-aiuto-remoto` `a0a0032`, non unito. `tools/aiuto-remoto/Aiuto-a-distanza.command` (sha256 `1772bf441f1aed66230b62c55da931f8dbe38c734f7f3b3e08ec63bc106f9182`, commit `01ac9bce`): si installa una volta con doppio clic dopo SI. Mette upterm in `~/.hackmate-aiuto`, crea chiave e canale ntfy.sh `hml-…` (mostrato e copiato), e il LaunchAgent `org.hackmate.aiuto` che a ogni accesso apre una finestra visibile del Terminale. Ha `stato` e `togli`. Due sessioni upterm: nella prima chi entra vede solo l'attesa e sul Mac c'è una finestra di dialogo con un codice di 6 lettere; con l'ok si apre una seconda sessione solo per quella chiave (`--authorized-keys`), con il Terminale condiviso, e ogni ingresso in più vuole un altro ok. Sempre `--no-exec --no-sftp --no-forwarding`. Finestra chiusa = spento; se la rete cade riprova ogni 30 s per 2 ore. Serve così perché upterm 0.41.1 non chiede conferma per chi entra. `entra.sh` per chi aiuta (sha256 `5cf4f22b0484a5eb2492f46d31cdc23fe3f2879d8a381ddd831eed86a37aa6a5`), con `aspetta` e `riga`; non esegue mai la riga presa da ntfy. Provato su Linux con sessioni vere (niente ingresso senza ok, chiave estranea respinta, ingresso con ok) e su macOS 15 arm64 e Intel nella run `53141738077`, tutta verde. Non provati su un Mac vero: avvio automatico, finestra aperta da osascript, finestra di dialogo dell'ok, macOS 26/27. Per entrare da una sessione cloud servono `ntfy.sh` e `uptermd.upterm.dev` tra gli host permessi.

**F45a (1/1): crash di WindowServer del NUC8 BE riprodotto nel simulatore.** Ramo `prova/f45a` `e5a94318`, `tools/ricerca-igpu/f45a/RISULTATI.md`. Con Metal acceso basta un livello con il filtro `kCAFilterColorInvertDisplayAware` (tipo 0x71, inversione «display aware») perché WindowServer cada con la firma del NUC (SIGSEGV a 0, `prepare_one_filter+2040` ← `prepare_filters+155` ← `prepare_layer_image`). Cade al primo colpo, senza cambi di colore (parte `-da`), con copia 0.1.5 e d7a1104, su cfl/3EA9 (HDMI/LSPCON e DP) e su skl/1912; senza Metal no. Il blocco del crash è quello del tipo 0x71 (tabella dei salti 0x1d1710), non 0x7b. Il posto +0x3f0 del display segue `invertsColors` (+0x3e0) e `setInvertsColors:` (+0x3e8). È deterministico, non un display liberato (smentisce l'ipotesi di F41b/F45c). Profili ICC sintetici, gamma, grigi, inversione classica, filtri e contrasto di Accessibilità, cambi di modo e hotplug, senza quel filtro: mai caduto. Il NUC cade e il PC con HD 530 no perché sul NUC il pannello Suono (e Telegram) disegna quel filtro; il 30 bit non c'entra (anche l'HD 530 vero è a 30 bit). Il simulatore resta a 8 bpc per `force8BPC=YES` di CoreDisplay. Da chiedere al NUC: Accessibilità → Inverti colori, icona del monitor HDMI nel pannello Suono. Run: 53137702860, 53137833261, 53140467682, 53144074636, 53144192172; senza Metal 53144044535; lettura 53129842879 … 53138842328. Correzione: F45d.

**F45d (1/1): crash di WindowServer del NUC8 BE corretto, Metal acceso.** Ramo `prova/f45d` `2fbdf76c`, `tools/ricerca-igpu/f45d/RISULTATI.md`. Diagnosi dentro WindowServer: con il compositore Metal, la «vtable» letta da `prepare_one_filter` per il filtro 0x71 è `quartzcore_vtable` di SkyLight (SkyLight+0x3dd129d8, 14 funzioni di QuartzCore); la casella 126 (+0x3f0) sta oltre la fine, nei dati di SkyLight, dove c'è 0. È deterministico, non un uso dopo la liberazione. Correzione in `HMLMetalAdattatore` (`filtro.c`, solo WindowServer, accesa di base; si spegne con `nofiltro`/`spento` in `/usr/local/hackmate/metal-texture` o `HML_METAL_FILTRO=0`): un gestore di SIGSEGV riconosce solo quel salto e risponde 0 («lo schermo non inverte»); le altre cadute vanno come prima; non si scrive nella memoria di Apple. Unico effetto visibile: con Inverti colori acceso, le immagini che le app segnano «da non invertire» si invertono come il resto. In più la regola «allineamento»: una texture da buffer con riga o inizio non allineati a 256 dà nil invece di chiudere il programma (Metal 27); nel programma di prova 4 cadute → 0 (a volte 1). Prove `-da` nel simulatore: WindowServer mai caduto (prima cadeva sempre); pannelli, audio e Meteo ok, su cfl/3EA9 LSPCON e skl/1912, copia 0.1.5 e 1.12 (job 164588125055, 164588221709, 164588125034, 164624474378, 164624480248). Kit `tools/ricerca-igpu/kit-intel` (`ripara-intel-mac.sh` `ce70c27d…`, `ripara-intel.sh` `29cc802b…`, `kit-intel.zip` `e6bfc098…`, adattatore `d58c1503…`): Meteo (F41d) più allineamento più filtro; `ripristina` e `stato` (riconosce anche `0494b262…`); per 1.12, 1.13 e 1.14. Provato dalla live su cfl 1.13 (164589348943, 164624581132) e da macOS con i riavvii su skl 1.12 (164589251529) e skl 1.13 (164624365796); la 1.14 nel simulatore non si installa senza AGREE. Ramo per la chiavetta `prova/f45d-chiavetta` `3608d6d3` (da `prossima-versione` `c1d756e`, solo `HMLMetalAdattatore`, test_hmlanathema OK, 129 test), non unito: per A. La seconda texture di Meteo è `validateWithDevice:` dal driver (WeatherMaps), già coperta da «validazione»; nel simulatore Meteo non cade mai, né cfl né skl. Il NUC vero con Anathema originale (senza Metal): Suono non cade, Meteo e Impostazioni sì; con il kit di Meteo, Meteo cade ancora. Per il NUC servono il rapporto d'arresto di Meteo e `sudo sh ripara-intel-mac.sh stato`. Non provato su un PC vero.

**NUC8 BE, Meteo (1/1, rapporto dal PC vero, letto da F):** macOS 27.3 (26C62), Metal acceso con l'adattatore della chiavetta (non quello del kit). Meteo si apre, trova la posizione e mostra il meteo per circa un minuto; si chiude solo quando si scrive nel campo di ricerca delle città: SIGSEGV a `0xfffffffffffffff9` in `libswiftCore` (`OpaqueExistentialBox::initializeWithCopy`) sulla coda `com.apple.weather.localSearch`, nel codice di Meteo e di TeaFoundation. Nessuna funzione di Metal, del driver o dell'adattatore nello stack. Anche `WeatherIntents` cade con lo stesso indirizzo (`OpaqueExistentialBox::destroy`). Non è il crash di validazione del PC con HD 530 (F41d), e i kit F41d/F45d non lo toccano. Torna con quello che dice il NUC: con Anathema originale, senza Metal, Meteo cade lo stesso. A parte, nello stesso rapporto: `VTEncoderXPCService` fa abort (assert) in `AppleGVAHEVCEncoder` (codifica HEVC hardware), una cosa diversa. Da provare: la ricerca di una città in Meteo nel simulatore e sul PC con HD 530.

**F45e (1/1): Meteo del NUC8 BE (coda localSearch) riprodotto nel simulatore: è l'errore A14 di m27aot di Anathema, non nostro.** Ramo `prova/f45e` `7e9dc62c`, `tools/ricerca-igpu/f45e/RISULTATI.md`. Parti `suono[-skl]-tex-{predefinito|spento}-1600-ricerca[-vecchio]` (tastiera e tavoletta USB finte via QMP, clic dalla posizione della finestra perché lo schermo di QEMU è nero; cfl con rete Intel AnathemaGbE/e1000e; `m27aot_crash_detail=1`). Rete verso i servizi di Apple presente (la prova vale), it_IT. Meteo fermo 3 minuti, clic nell'elenco delle località, sola scrittura nel campo: mai caduto. Dopo una ricerca e il clic su un risultato Meteo cade con la firma del NUC (0xfffffffffffffff9, coda `com.apple.weather.localSearch`, `OpaqueExistentialBox<1u>::initializeWithCopy` ← `ClosedRange<>.Index` ← TeaFoundation +0x12e734 e +0x169a37), su cfl con la copia 0.1.5 e con la 1.12, 2 volte su 4 (job 164694799160, 164724028554; 0 su 4 in 164724048163 e su skl 164694715957). WeatherIntents cade allo stesso indirizzo in tutte le prove, anche con l'adattatore «spento». Nel simulatore la localizzazione è spenta, per questo la ricerca non parte da sola come sul NUC. Causa: libswiftCore +0xb3d8 legge la tabella dei witness a «tipo−8» con il tipo uguale a 1; TeaFoundation +0x12e734 è `PromiseDeduper.promise(…createBlock:)` dopo la chiamata al blocco di Meteo tradotto. È A14 di `KNOWN-ISSUES.md` di m27aot (Optional di Optional di `any P`: arm64 scrive 1, x86_64 vuole 2), aperto anche nel main di Anathema. Correzione: la richiesta #536 di Anathema (non unita); serve una copia nuova con quella patch, non basta un kit dell'adattatore (F45f). Metal, driver e adattatore non c'entrano (con «spento» a volte Meteo cade all'apertura per l'errore già noto di F41d, coperto da «validazione»). Non provato su un PC vero.

**PC con HD 530 (1912), rapporti d'arresto dal 28/12 al 2/1 (1/1, letti da F):** macOS 27.3. L'adattatore sha `6cc1e37f…` non è quello di nessun kit (Meteo `0494b262`/`81fb5fdb`/`dcfca110`/`ea1b438e`, Intel `d58c1503`). Anche il NUC8 BE ha un adattatore fuori dai kit (`b48d7f4d…`), forse quello della chiavetta: va controllato con `stato`. Cosa c'è:
- **Meteo**: 2 cadute il 30/12 per la validazione di Metal (`validateWithDevice:`, l'errore di F41d, coperto dai kit) e 1 caduta il 30/12 19:12 nella coda `localSearch` a `0xfffffffffffffff9`, cioè l'**A14** come sul NUC. Dopo il 30/12 nessuna caduta di Meteo.
- **WeatherIntents**: 4 cadute A14 (28-30/12).
- **Tre estensioni dei controlli di Centro di Controllo**: `DisplayControls`, `ScreenshotControls` e `WindowManagerControlsExtension` cadono sempre insieme, 24-25 volte ciascuna, fino al 2/1: `_assertionFailure` di libswiftCore dentro WidgetKit (+0x17511a, +0x174d18), senza adattatore.
- **ControlCenter**: 3 cadute il 30/12, SIGSEGV a 0x11 in SwiftUICore (+0xa995f1) ← AttributeGraph `AGDispatchEquatable`.
- **`com.apple.AppleUserHIDDrivers`**: 49 cadute nella notte del 29/12, all'avvio del processo (dyld `ProtectedStack::getRange` ← `__os_security_config_init`).
- **Una caduta ciascuno**: QuickLookUIHelper (anteprime: `CGBitmapContextGetData` ← `_QLDestroyVMBitmapContext`), Anteprima (eccezione nei vincoli di NSView), osascript (JavaScriptAppleEvents).
- **10 spegnimenti lenti** (shutdownStall, in formato binario).
- Nessuna caduta di WindowServer.
Da verificare (F45f): se WidgetKit, ControlCenter e AppleUserHIDDrivers sono problemi noti di m27aot o di Anathema, e se li corregge la #536.

**F45g (2/1): le cadute del PC con HD 530, capite.** Ramo `prova/f45g` `8b56fbf6`, `tools/ricerca-igpu/f45g/RISULTATI.md`. (1) DisplayControls, ScreenshotControls e WindowManagerControlsExtension: `WidgetKit/ControlAction.swift:70` (ScreenshotControls: :58) «Can't create CHSIntentReference from SetDarkModeEnabledIntent / StageManagerToggleIntent / CaptureScreenIntent: nilError», cornici uguali al PC vero. Non è il traduttore: nella copia d7a1104 siriactionsd (Comandi rapidi) è spento (fix273sa); Anathema lo ha riacceso in `2763bc1a` (nella 0.1.5, non in d7a1104). Nel simulatore skl, Metal acceso: 0.1.5 con siriactionsd acceso 0 cadute (job 164813554346); 0.1.5 con siriactionsd in `.off` cadute 1/1/2 (164813468754); d7a1104 2/2/1 (164813468778). Effetto: Modalità scura/Monitor, Istantanea schermo e Stage Manager non vanno in Centro di Controllo; con d7a1104 niente Comandi rapidi. Correzione: nessuna patch, basta una copia 0.1.5 (chiavetta 1.13/1.14 o F45f). Sul PC con HD 530 (installato con la 1.12) serve reinstallare: su d7a1104 riaccendere siriactionsd non basta. (2) ControlCenter, SIGSEGV a 0x11 in SwiftUICore ← `AGDispatchEquatable`, aprendo un menu: è E11/C1/D6 di Anathema (Optional annidati, `Text ==`). Non lo copre la #536; la correzione (fasi 1-3 di E11, circa 2.700 righe) è solo nell'albero 0.2.0, quindi niente per la chiavetta. Effetto: ControlCenter a volte si chiude e riparte. (3) AppleUserHIDDrivers: dext tradotto che cade nel dyld di DriverKit prima di partire, `83c5d14c` di Anathema (albero 0.2.0), già patch 09 di F45f (`prova/f45f-driverkit` `a0c234b5`). Parte solo con un dispositivo HID collegato, quasi certamente uno collegato la notte del 29/12 (quale, non si sa). Nel simulatore non parte. Run 53221627485, 53221654887.

**F45f (1-2/1): chiavetta con la correzione A14 di m27aot (Anathema #536) e ripara-meteo.** Ramo per A `prova/f45f-chiavetta` `cf13a38a` (da `prova/f45d-chiavetta`: Meteo F41d, filtro e allineamento F45d, adattatore `d58c1503…`), build-iso `53235595876` verde, non unito. Patch `patches/070cf06/08-aot-optional-a14.patch` (uguale per d7a1104; sha256 `0dd4b3d2…`) = richiesta #536 (956dba88, MIT, non unita): il runtime di m27aot legge l'1 di arm64 come «vuoto» negli Optional di Optional, quindi serve una copia tradotta di nuovo. Copia nuova 070cf06: anathema-prova `53235593930` (programmi da `53194682080`). Corretto in `anathema-prova.yml` il «risultato» non salvato (`for f` che riscriveva il nome del file cifrato; l'errore c'è anche su main). Simulatore: prima, WeatherIntents cade a `fffffffffffffff9` in 9 run su 15 e Meteo nella ricerca in 2 su 15; dopo, 0 su 6 e 0 su 24 scelte, runtime nuovo verificato nei programmi; con `-da` WindowServer non cade (job 164897126281, 164897355976, 164896821501, 164897022460, 164897019520, 164897176504, 164887292373). Per chi ha già installato: `ripara-meteo` (`stato`/`ripristina`) dalla live della chiavetta nuova (F9 → shell): copia gli 8 programmi di Weather.app corretti e l'adattatore d58c1503, aggiorna la lista di fiducia in `xkc.bin`, salva il prima sulla chiavetta. Provato su dischi 1.13 (070cf06) e 1.12 (d7a1104), cfl e skl. Da macOS non si può: i programmi tradotti sono codice Apple e non possono stare in un file pubblico. Sulla 1.12 restano le cadute dei controlli di Centro di Controllo (siriactionsd spento in d7a1104): reinstallare con la chiavetta nuova. DriverKit (83c5d14c) come patch 09 su `prova/f45f-driverkit` `4dd85679` (copia `53235719369`: si applica e parte), non provata su AppleUserHIDDrivers, fuori dalla chiavetta. La #536 non copre tre Optional annidati né i casi della #552 di Anathema (Finder/Spotlight, NetNewsWire, Podcasts); quando sarà unita in Anathema, togliere la 08. Prossimo passo di A: chiavetta-completa su `cf13a38a` con `copia_da=53235593930`, `iso_da=53235595876`, `driver_intel=true`, `audio=ioaudiohda`, `licenze_apple=AGREE`; la copia nuova ha un UUID di volume nuovo, quindi i caricatori nuovi vanno solo con dischi installati da questa copia.

**F45f, collaudo di A (2/1).** chiavetta-completa `53256872631` e prova-metal-live `53256943721` su `cf13a38a` verdi. Installazione da zero dalla chiavetta nuova nel simulatore (prova-desktop-a34 su `prova/f45f`, `chiavetta_da=53256872631`, live = cf13a38a, parti senza -tex): 9 su 9 verdi. suono-1600-ricerca 53266471192, 53266479238, 53266495956; suono-skl-1600-ricerca 53266462988, 53266471192, 53266540558; suono-1600-da 53266471192, 53266490644, 53266617093. Meteo 4 scelte su 4 senza cadute, WeatherIntents 0 e Weather 0 in tutte; siriactionsd acceso, controlli di Centro di Controllo 0; con -da WindowServer non cade (colore, profilo del NUC, Inverti colori smart, audio, pannelli), gestore del filtro messo in tutte. Non letti (artefatti non raggiungibili dal proxy): lo sha dell'adattatore nel disco (atteso d58c1503 da cf13a38a) e i nomi dei 1-4 rapporti durante l'audio nelle skl, che non sono di Meteo, WeatherIntents, WindowServer né dei controlli. L'adattatore non conta i salti del filtro. Non provata su un PC vero.

**F45b (1/1): l'LSPCON simulato che perde il segnale per un attimo.** Ramo `prova/f45b` `35099c5e` (da `prova/a53`). Nel simulatore `perdita=N`, spenta di base, tipi corto / sink / lungo / edid / spurio / secondo / misto; parti `suono…-perdita[-TIPO][-ogniN][-inverti]`, anche `-skl`; `hpd-driver.py` nella parte `nucfb`. Nel driver CFL di Tahoe un IRQ_HPD corto passa da `invokeShortPulseHandler` (`GetDPSinkCount`, `dpProcessInterrupt`) a `invokeHotplugHandler` e `InjectHPD`: ricrea il display senza staccare il monitor. Con SINK_COUNT 0 per 0,2-2 s (sink) o HPD basso per 100-600 ms (lungo) il display si ricrea davvero a quasi ogni perdita (fino a 62 IODisplayConnect nuovi in 35 minuti); lo stesso su skl con HDMI nativa. WindowServer non cade mai: 9 prove da 35 minuti, anche con Inverti colori acceso, anche con `online` (job `164524594326`, `164557069011`, `164524385018`, `164524732001`, `164524602073`, `164551523783`, `164551430232`, `164557142598`, `164524385033`; driver `164524385002`). Il tipo «corto» nel simulatore blocca il driver dello schermo dopo la prima volta: probabile limite del simulatore. La perdita di segnale da sola non spiega il crash (F45a lo riproduce con il filtro 0x71 anche senza hotplug).

**F45c (1/1): chi libera il display di Core Animation (seguito di F41b).** Ramo `prova/f45c` `af70858d`, file `tools/ricerca-igpu/f45c/RISULTATI.md` (solo testo, copia 0.1.5). Su Intel il display di CA è un `CA::WindowServer::VirtualDisplay` (l'unica sottoclasse, creata solo da `-[CAWindowServerVirtualDisplay initWithOptions:]`). Il distruttore `f_10003e` rimette la vtable di VirtualDisplay e poi quella della base, tutte e due complete (posto 126 = `f_103376`, niente 0 né pure virtual), e **libera W** (display+0x148). Contesto+0x280 non si azzera mai (si scrive solo all'inizio del disegno di un display, `f_1bc356`/`f_1bc5d6`): uso dopo la liberazione, con i 16 byte di W riusati da un altro oggetto. Distruzione da `-[CAWindowServerDisplay invalidate]`/`dealloc` ← `-[CAWindowServer removeDisplay:]`; chi lo fa dentro WindowServer resta aperto (SkyLight e CoreDisplay non nominano CAWindowServer). Correzione a F41b: il blocco è l'atomo 0x71, un'inversione dei colori che chiede al display se inverte già (Inverti colori, «smart invert»); il pannello Suono ha solo un livello con quel filtro, l'audio non c'entra e spegnere l'audio HDMI probabilmente non serve. Differenza NUC/HD 530: nessuna condizione in QuartzCore su 30 bit, connettore o HDR; sul NUC il VirtualDisplay viene rifatto senza lampeggio (candidati: LSPCON con getDisplayStatus 2/0 per un attimo, seconda uscita DP fantasma, cambio 8↔10 bpc). Per il simulatore: Inverti colori acceso più HPD corto / IRQ_HPD con SINK_COUNT 0 (F45b), guardando nel registro gli id dei display. Da provare per primo sul NUC vero: `online` di A53. Crash non riprodotto. Run `53129762937`, `53132058447`, `53134762879`, `53137030179`.

**F44 (1/1): aiuto a distanza e audio HDMI del NUC8 BE.** Ramo `prova/f44-aiuto-remoto` `63eba86`, non unito. `tools/aiuto-remoto/LEGGIMI.md`: upterm (prima volta, ogni volta, errori già visti), per ogni PC i passi con curl da un commit preciso e impronta sha256, più `Raccogli-rapporti.command` e `RX570-registri.command`. **F44b:** `tools/aiuto-remoto/nuc-audio-hdmi.sh` (sha256 `b63ac9285254d5f5bf4c3b2b46f05a7e7d06ce6d3413f7f1dbb5a2a563281705`, commit `8493b95d`), `stato`/`spegni`/`accendi`/`ripristina`, da macOS (`sudo`) o dalla live. IOAudioHDA 2.0.0 non ha un'opzione per escludere l'HDMI e sta dentro `\anathema\xkc.bin`: lo script cambia pochi byte di IOAudioHDA al loro posto (`detectDigitalSinks` → 0, `enableIntelHDMICodec` ritorna subito, `waitForIntelGraphics` → non aspettare; stesso effetto di `-iahdanohdmi` di H8 senza ricompilare), trovando le funzioni dalle frasi del registro, non da indirizzi fissi. Byte originali salvati in `\anathema\hackmate-audio-hdmi.txt`, collezione intera la prima volta in `/Users/Shared/HackMate` (da macOS) o sulla chiavetta (dalla live). Nessun binario nel repo. Simulatore NUC8 `53130177023` (ramo di prova `prova/f44b-sim` da `prova/a53`, chiavetta `52591911176`): dalla live stato/spegni/accendi giusti; in macOS uscite HDMI+Headphones+Microfono → dopo spegni solo Headphones+Microfono, `IOAudioHDAHDMI` sparito → dopo accendi come prima; nessun panic. Limiti: solo con IOAudioHDA; dopo aver rifatto chiavetta o caricatore va rilanciato `spegni`; `ripristina` rimette la collezione della prima volta e toglie anche le modifiche di `prova-nuc.sh`; provato su una sola chiavetta. L'audio HDMI del NUC resta acceso di base (decisione del proprietario): lo script serve solo come prova. Il kit RX 570 con `fissa` (`prova/f43-rx570-hdmi` `69e3dbd`) è provato solo su Linux con file finti.

**F39c (31/12-1/1): commit buono di D in `prova/f39` per la 1.14.** `prova/f39` `355cf6f` = merge di `prova/programmi-windows` `897830fa` (conflitti: `prova-programmi-m27.yml` APP_DA tenuto, gruppi completi in `prova-programmi-windows.yml`, logica antivirus di `m27/utente.sh` tenuta). App `52998111167` tutta verde (controlli, app, office, script, robusta, base, componenti, aggiorna); componenti AGREE `52998168527` verde; freeware AGREE `52998172295` rossa con i NO di sempre (keepass, qbittorrent, greenshot, paintnet, cpuz, mpchc32, audacity), GIMP e HandBrake ora vanno; macOS 27 `53055553236` con `app_da=52998111167` verde (scrivania, programma, gioco, pacchetto, documento: SCHERMO ok, nessun panic, nessun file di Microsoft). La `53011241382` era partita con la vecchia APP_DA e si fermava su «La copia non si scarica». `APP_DA` in `prova-programmi-m27.yml` resta `52757840043`: da portare a `52998111167` alla prossima modifica.

**F43 (31/12): RX 570 del PC B85, schermo nero sull'HDMI.** Ramo `prova/f43-rx570-hdmi` `ffe3ebb`, non unito. Kit `tools/ricerca-amd/pc-b85/kit/RX570-correzione.command` (sha256 `d9150e22469cd3605ae0d281b27c32d56d5d49ec46a47390b853bcb4c890ca5b`) da doppio clic sul macOS 27 del disco USB di C: la variante 1 toglie l'acceleratore AMD con un cambio di 2 byte nella collezione (`IOPCIDevice`→`IOPCIDevicX` nelle personalità di `AMDRadeonX4000`), fatto sul PC con il controllo delle impronte; la prova vale per un avvio solo. La diagnosi salva da sola a 3, 8 e 15 minuti nella EFI (`ioreg` della scheda, `dmesg`, `system_profiler`, kext caricati), poi `RX570-risultati.zip` sulla Scrivania e `ripristina`. Il primo kit (`6f0d378`) sul PC si fermava subito («Non riesco a copiare la collezione», niente cambiato): corretto in `56c2456`. Nel simulatore sopra il disco di C con la ROM vera tutto verde e nessun panic: variante 1 `53026475995`, variante 2 (driver AMD completi, nascosta) `53026485527`. Senza acceleratore il controller pubblica 6 framebuffer, il monitor è sulla presa HDMI (`connector-type` 2048) e l'uscita HDMI si accende a 1920x1080. Il driver legge la VBIOS da solo (`ATY,bin_image` di 64 KB) e la tabella dei connettori della ROM ha già l'HDMI: non c'è niente da forzare. Il caricatore 070cf06 non può comunque dare proprietà a una scheda PCI. Sospettata principale per lo schermo nero: la composizione Metal (driver Bronze su macOS 27). Limiti: nel simulatore la cattura dello schermo non va e l'immagine non si vede (solo «uscita accesa»); `log show` vuoto, sostituito da `dmesg`. Si aspetta la prova sul PC vero; il secondo zip di registri mandato era uguale al primo.

**F40e (31/12): le tre parti dell'avvio veloce insieme.** Ramo `prova/f40e` `ec00ec0` (da `prova/f40c` `2e1eaf2`, con `prova/f40b` `89337e7` e `prova/f40d` `9365426f` uniti con merge), non unito. Un solo «Wine pronto», quello di F40b: `wineserver -p` solo in un ambiente intero e allineato al motore, spento se il programma non parte o se resta solo il server; i processi di Wine riconosciuti dagli argomenti (explorer conta solo con `/desktop`). Una sola impostazione `serverAcceso`, di base 10 minuti (Spento/1/5/10/15/30). Restano preparazione all'apertura dell'app, ambienti dal modello APFS, SDL spento in Programmi, spegnimento prima di aggiornamenti e componenti; da F40c il filtro dell'avviatore. L'app accende `WINE_CACHE_CARATTERI`, `WINE_CACHE_CERTIFICATI` e `WINE_SERVIZI_DOPO`. Tolta la cache-certificati di cryptnet di F40d. Motore `52920088329` (sha `0bee805707a363d6ef014548c9f90a4c107ff56f8950c41cf56ef80527e923cf`): cambiano solo win32u.so, crypt32 e services.exe; finestre 118/118, giochi uguali, Linux uguale, velocità 0 perdite su 60, office 396/0, PDF di LibreOffice 57/33 s. App `52922596339` 318 ok/0 NO, «server pronto per 600 s» nel diario. Stesso Mac, app di F39 → F40e (Intel `52936147452`): riapertura Prova 4,1→1,7, 7-Zip 3,8→1,8, Notepad++ 7,4→3,9, SumatraPDF 4,9→2,4, LibreOffice 11,1→8,2; dopo l'apertura dell'app 7-Zip 5,1→2,0; a freddo Notepad++ 8,4→6,3, LibreOffice 17,0→12,4; dopo purge circa 1 s in meno; secondo ambiente 30,6→7,1 s. Apple Silicon (`52963716498`): riapertura 6,0→2,4 / 5,9→3,3 / 9,2→5,7 / 11,6→8,5. Wine pronto fermo 0,15 s di processore al minuto (con SDL acceso 3-4 s). Banco di F40a (`52934752307` contro `52851603979`): in modo app quasi tutto uguale o più veloce. LibreOffice e Paint.NET «server spento» ricontrollati (`52959412706`, `52963867002`): 7,0→6,8 e 9,1→6,9, il peggioramento di F40b non c'è. Da capire: LibreOffice con il server acceso dal banco e aperto dall'icona è 1,5–2,5 s più lento che con l'app di F39, solo in quel caso. `UNITO_DA` di `prova-wine-unito.yml` da portare a `52920088329` alla prossima modifica. **AGREE su F40b** (lanciate da F): freeware `52919578629` uguale a F39 (audacity, greenshot, cpuz, mpchc32 non si aprono anche in `52822766386`; keepass e qbittorrent «senza impronta»; paintnet non si installa); componenti `52919580751` **NO nuovo: l'installazione automatica di vb6run** (installato da solo, ripartenza del programma, msvbvm60 vera; con F39b era 144/0): da guardare su F40e. Non provati: Office (D: `APP_DA: "52922596339"`), macOS 27, un Mac vero.

**HandBrake con .NET 10, misure AGREE (31/12, lanciate da F).** Banco di F40a, Intel: run `52873112525` (app di F39), `52910559588` (app di F40c), `52910561622` (F40c con le due cache e `DOTNET_TieredPGO=0`, solo modo diretto). Si apre sempre. Prima finestra: Wine spento 5-7 s, Wine acceso 2,2-3,0 s, dopo `purge` circa 22 s; con le cache e PGO spento a Wine spento 4,7-6,5 s. L'installazione del .NET Desktop Runtime 10 prima del primo avvio costa 97-380 s secondo il Mac.

**F41e (30/12): strade che ricreano il display, nel simulatore.** Ramo `prova/f41` `176c6a5`. Parti nuove -modo (`modo-schermo.js`, 20 cambi di risoluzione 1600x900 ↔ 1344x756) e -dormi (20 volte `pmset displaysleepnow` più `caffeinate -u`), ognuna seguita da Suono; prima anche -hotplug (76-88 distacchi del monitor) e -30bit. Con Metal, copia 0.1.5 e cfl/3ea9, WindowServer non cade mai (job `163572467254`, `163571051542`, `163530523041`). Il framebuffer resta ARGB8888 anche con l'EDID a 10 bpc, su HDMI e su DP: il 30 bit del NUC vero non si riproduce. Con HDMI/LSPCON lo spegnimento dello schermo manda il kernel in panic (`AppleIntelFramebuffer::setPowerState(…, 2 -> 1) timed out after 45549 ms`, job `163571110191`); su DP no: forse un limite dell'LSPCON simulato, ma da tenere presente se sul NUC vero lo schermo va a dormire. Non c'entra con il crash di WindowServer. Profilo ColorSync non provato (API privata). La riproduzione del salto a 0 in `prepare_one_filter` resta da trovare sul ferro vero.

**A53 (31/12): NUC8 BE, le opzioni di WhateverGreen delle configurazioni pubbliche dei NUC8 (force-online, disable-agdc, piattaforma 0x3EA5000x, LSPCON).** Ramo `prova/a53` `8e86a20` (da `prova/f41d` `03f4474` con le parti di `prova/f41`), file `tools/ricerca-igpu/a53/RISULTATI.md`, `fb-nuc.py`, `prova-nuc.sh`, `tests/test_a53_fb_nuc.py`. **AGDC: già spento da sé** (AppleGraphicsDevicePolicy non è nella collezione; «[AGDC] AGDC not registered. Unmanaged display» anche con la 0.1.5): `disable-agdc`, `igfxagdc=0`, `agdpmod=pikera` non cambierebbero niente. Uscita dichiarata HDMI impossibile (driver CFL di Tahoe «TypeC only»); LSPCON rimesso in PCON a ogni collegamento solo intercettando il driver (no). **force-online e piattaforma da NUC si fanno cambiando byte del driver nella collezione già scritta** (`\anathema\xkc.bin`, come attesa_grafica.py): variante `online` = in `AppleIntelFramebuffer::getDisplayStatus` (590 byte, un solo ritorno, risultato in r15d: 0 HPD basso, 2 LSPCON senza monitor) `mov eax, r15d` → `push 1; pop rax`, 3 byte (firma unica dal KDK, parte `nucfb`); `p3ea50004`/`p3ea50009` = i byte di `getPlatformID`. Tutte spente di base, «togli» rimette i byte di Apple. Simulatore (cfl/3ea9, Metal, adattatore della 1.14, 20 cambi di risoluzione + Suono, audio, pannelli, Meteo): WindowServer mai caduto e niente di rotto con `p3ea50009` (job `164090777227`), `online` (`164108444550`), `online,p3ea50009` (`164108444648`), `p3ea50004` (`164144214105`), `online` con 76 distacchi del monitor (`164108444703`), kit dalla live (`164144343826`); il crash non si riproduce (come F41). **Da far provare sul NUC vero, dal proprietario: prima `online`, poi `online,p3ea50009`** (= Lorys89), con `prova-nuc.sh` dalla shell della live (istruzioni, ritorno e rischi in RISULTATI.md). Proposta per D: nel simulatore un IRQ_HPD con SINK_COUNT 0 per 1-2 s (il ramo «2» che `online` copre), mai provato. Run `52996118726`, `52996174020`, `53001425327`, `53012080057`, `53012121747`.

**F41d (30-31/12): Meteo (e le app con Metal) che si chiudono sulla grafica Intel.** Due errori, tutti e due controlli di validazione di Metal di macOS 27 che fanno abort, chiamati dal driver KBL di Tahoe: 1) `validateTextureDescriptor` (formati XR10 552-555 e almeno un altro); 2) `validateWithDevice(…MTLRenderPipelineDescriptorPrivate…)` chiamato dal driver a +0x33126, che **non guarda il risultato** e poi crea comunque `MTLIGRenderPipelineState`. Correzione in `HMLMetalAdattatore`: «formato» (XR10 → BGR10A2/RGBA16F) e «validazione», che salta solo le validazioni di texture e pipeline chiamate dal driver Intel; di base validazione, formato, memoria, compressione, uso. Adattatore sha256 `0494b262c5c16d4ad17117332ed79da7acef7f758b02cc24343859c32931ad7e`. Ramo per chiavetta e live `prova/f41d-chiavetta` `c1d756e` (da `prossima-versione` `45e9519`, cambia solo `tools/ricerca-igpu/HMLMetalAdattatore`; test_hmlanathema OK); la 1.14 ha già `4878d37` (primo errore soltanto). Kit `prova/f41d` `b68cf7d`, `tools/ricerca-igpu/kit-meteo/kit-meteo.zip` sha256 `6c41b7593aa365a70e98f972e35119d94daf0bd41ea282940a9aa7e83d88a9bc`: `ripara-meteo-mac.sh` (da macOS: `sudo sh ripara-meteo-mac.sh`, `ripristina`, `stato`; cambia solo `/usr/lib/HMLMetalAdattatore.dylib`, l'originale va in `/Users/Shared/HackMate`; funziona perché il caricatore Anathema tiene il disco di sistema scrivibile) e `ripara-meteo.sh` (dalla live: `sh ripara-meteo.sh`), adattatore in base64 con impronta controllata, valgono per la 1.12 e la 1.13. Prova finale nel simulatore (`prova-desktop-a34`, `b68cf7d`), 7/7 verde, Meteo aperto 5 minuti senza rapporto d'arresto, WindowServer mai caduto, pannelli e audio ok: predefinito cfl 0.1.5 `163800959187`, skl 0.1.5 `163801160609`, cfl d7a1104 `163801141984`; kit dalla live skl 1.12 `163800971227` e cfl 1.13 `163800869212`; kit da macOS con accensioni da freddo, ripristina e stato, skl 1.12 `163800869203` e cfl 1.13 `163800869234`. Il crash del NUC8 BE aprendo Suono (QuartzCore `prepare_one_filter`) è un'altra cosa e **non** è risolto da questo. I ripieghi si spengono con il file `/usr/local/hackmate/metal-texture` che contiene «spento». Restano: la seconda texture di Meteo che «formato» non conosce (la parte `suono-skl-tex-diag-vecchio` su `prova/f41d` `bb7d3b3` ora tiene le ultime 150 righe di Meteo); le prove `metal` (Safari/WebGL) non rifatte con l'adattatore nuovo; per unire con F41c bastano tre righe in `adattatore.c` (`texture.c` è a sé), più `stub/IOSurface.tbd` e tre simboli nello stub di libSystem; comando `ripara-meteo` nella live non fatto. Non provato su un PC vero.

**F41 (30/12): il NUC8 BE con la 1.13, WindowServer cade aprendo Suono.** Ramo `prova/f41` `9ea9dae` (da `prossima-versione` `b042a6b`), non unito. Nuove parti `suono*` e `filtro` in `prova-base-nuova.yml` (si lanciano da `prova-desktop-a34`, ingresso `base_nuova`, chiavetta `52591911176`, senza AGREE): disco della 1.13 per la 3EA9, simulatore con cfl-gt2, VBT del NUC8, HDMI via LSPCON, ALC233 e codec HDMI (simulatore solo sul ramo, opzioni spente: `edid-bpc=10`, `hotplug=N`). Dentro macOS: capacità Metal (`metal-caps.js`), `system_profiler`, registro unificato, `afplay`/`say`, pannelli Monitor, Sfondo, Salvaschermo e Suono, Meteo, conteggio degli arresti (`arresto.js`, solo testo). Varianti: -skl, -vecchio (copia d7a1104), -iahdaoff, -dp, -nometal, -senzaattesa, -1600, -30bit, -hotplug. **In 15 run WindowServer non cade mai**, nemmeno con d7a1104, HD 530, 1600x900, EDID a 10 bpc (il driver resta comunque a ARGB8888) o con il monitor staccato 76 volte in 37 minuti (`suono-hotplug`, job `163530523041`): nel simulatore non si riproduce. Stack del NUC: `prepare_one_filter+2040`, chiamata virtuale `[vtable+0x3f0]` su un oggetto preso da contesto+0x280 (`filtro-chiamata.py`): grafica, non audio; `-iahdaoff` e lo spegnimento dell'audio HDMI non servono. **Meteo riprodotto:** una texture BGR10_XR (554) fa abortire il processo con la stessa firma del PC vero (`MTLTextureDescriptor has invalid pixelFormat (554)` ← `validateTextureDescriptor+0x51`), con tutte e due le copie, su 3E9B e 1912; BGR10A2/RGB10A2 passano (correzione in F41d). Registro unificato nel simulatore funzionante con tutte e due le copie (logd acceso, `log show --last 5m` 300-390 mila righe, «System mode = INFO», /var/db/diagnostics 14 MB): il registro vuoto del NUC non dipende dalla copia.

**F41b (30/12): crash di WindowServer sul NUC8 BE, da dove viene il salto a 0.** Ramo `prova/f41b` `463b5180`, file `tools/ricerca-igpu/f41b/RISULTATI.md` (solo testo). Non dipende dalla copia: la 0.1.5 e la d7a1104 hanno la stessa cache di dyld (UUID `2faf0e8b…`, 26C62), con QuartzCore 1223.20.11 `37ce94f3…` come sul NUC. Nel ramo del filtro colore (tipo 0x7b) di `prepare_one_filter` (QuartzCore+0x1d0b16) si legge contesto+0x280: un involucro di 16 byte creato da `f_1bc2e8` e tenuto in display+0x148, il cui +0x10 restituisce il display stesso (`CA::WindowServer::Display` quasi certo: vtable da 296/318 caselle vicino a `_kCADisplayMode`, oggetto di oltre 26 KB). Poi si chiama il posto 126 del display, una domanda booleana che di base risponde false (`xor eax,eax; ret`). Lo 0 non c'è in nessuna vtable di QuartzCore (452), SkyLight (822) o CoreDisplay. Contesto+0x280 si scrive all'inizio del disegno e non torna mai a zero. Spiegazione più probabile: display già liberato dopo un hotplug o un riaddestramento dell'HDMI dietro LSPCON, mentre il contesto Metal resta vivo (uptime dei crash 430-2200 s; nel simulatore il display è stabile e non cade). Non mancano metodi di Metal, l'adattatore non c'entra. Correzione da cercare nel display/framebuffer (niente hotplug spuri dell'LSPCON, lato driver o HMLGraficaIntel), con Metal acceso. Run: `52816912387`, `52820117375`, `52822627731`, `52832005738`, `52834780134`. Resta: prova con hotplug ripetuti nel simulatore (F41, `suono-hotplug`), e leggere tutto il distruttore.

**F41c (30/12): metodi di Metal di macOS 27 che il driver KBL di Tahoe non ha.** Ramo `prova/f41c` `22c1f02`, non unito. Confronto a tavolino tra i selettori dei protocolli Metal di macOS 27 (copia 0.1.5) e quelli del driver KBL di Tahoe più le classi madri di 27 e l'adattatore (`tools/ricerca-igpu/metal-mancanti.py`, run `52812856613`): ne mancano 80, 17 usati, di questi QuartzCore ne usa solo 2 (`newTextureWithBytesNoCopy:length:descriptor:deallocator:`, `dispatchThreadsPerTile:inRegion:`), CoreDisplay nessuno, gli altri solo Metal per MTL4. L'allineamento delle texture lineari Metal 27 lo chiede al driver: l'abort di Meteo viene dalla validazione di Metal 27 (F41d). Le domande di capacità del contesto Metal di Core Animation (QuartzCore+0x27d3c7, regola per fornitore «intel» uguale per SKL e CFL) danno le stesse risposte su cfl/3ea9 e skl/1912, anche a 30 bit: tutte 0 (XR10, tile shader, ROG, memoryless, YCbCr12, compressione con perdita) tranne `isFramebufferReadSupported`=1, fisso nel driver e chiesto a ogni disegno. Nell'adattatore ripieghi spenti di base (`HMLMetalAdattatoreF41c=1`) e risposte NO a richiesta (`HMLMetalAdattatoreF41cNo=…`); nel simulatore non peggiorano niente, WindowServer mai caduto con pannello Suono e Meteo (`52819801715`, `52825363669`, `52828621064`, base `52819967351`). Resta da provare sul ferro, solo se F41b lo indica, il NO a `isFramebufferReadSupported` (parte `-f41cfb`).

**F39b (30/12): `prova/programmi-windows` di D unito in `prova/f39`.** Ramo `prova/f39` `62f047e` (da `b50e576`, avanti veloce), con `prova/programmi-windows` fino a `adcb5fa` (22 commit: `.zip` per macOS 27, fine di un'installazione che lascia accesi programmi senza finestre, `segui()` in `Attivita.swift`, Office vero e Outlook in giri a parte, icone in Applicazioni › Programmi Windows, avviso di spazio per Office). Conflitti in 7 file (workflow dell'app, `Finestra.swift`, `Motore.swift`, `compila.sh`, `prova.c`, `prova.sh`, `m27.yml`) risolti tenendo le due parti; `UNITO_DA` resta `52749995713`, `finally-una-volta.patch` una volta sola; le prove freeware e di macOS 27 cercano le icone dove le mette l'app adesso. vb6run (run AGREE `52788131035`, «Abort trap: 6» dello script in bash 3.2 a `estrai_tmp`, migliaia di nomi del pacchetto XP SP3): i nomi ora si scelgono con un solo awk, con versione di bash e conteggi nel registro. Freeware AGREE su `b50e576` (`52788134871`): nel giro «con» HandBrake si apre in 90 s dopo aver installato da solo .NET 10 (come F32f), gli altri NO uguali a F39 più Firefox che una volta si chiude con «serious problem» (nel giro «senza» va: da riguardare). Test locali verdi (pytest 742, script 63/63, catalogo). Prove sui Mac Intel in coda da ore: app `52804700863`, freeware `52790575758`, macOS 27 `52794431126`; AGREE lanciate da F su `62f047e`: componenti `52822614456`, freeware `52822766386`. D ha spinto altro dopo `adcb5fa`, non unito.

**F39 (30/12): «Programmi Windows» unito in `prova/f39`.** Ramo `prova/f39` `b50e576` (da `anatema-windows` `716d8d1`), con `prova/f32f` (dentro f32e e f32d), `prova/f38`, `prova/f37a`, `prova/f37b` e `prova/wine-unito` `268c2d9`; un solo conflitto (rami nel trigger di `prova-programmi-windows.yml`), risolto tenendo tutto. Motore: `wine-unito` della run di D `52749995713` (commit `4146096`, con `finally-una-volta.patch`; la run di F39 `52750610520` era un doppione senza Mac liberi, annullata): stessi sorgenti di `prova/f39`, rispetto a `52658185481` cambiano solo gli 8 file attesi (ntdll, ucrtbase, msvcrt, msvcr80-120 a 64 bit). Tutte le serie uguali al motore di prima (office 396/0, finestre 118/118, disegno, d2d1, giochi 11/11, Linux, nome, velocità 0 perdite su 60); LibreOffice 26.8.4 fa il PDF (77/32 s), Writer resta acceso, 0 cadute. App con il motore nuovo (`UNITO_DA=52749995713`): run `52757840043` verde su macOS 15 Intel (base, robusta, aggiorna, componenti, script, 151 controlli, 0 NO); freeware senza licenze (`52757840128`) uguale a prima più LibreOffice che si apre e fa il PDF (13 programmi invece di 12); macOS 27 nel simulatore (`52764575191`) 18 ok, solo il `.dmg` non si apre (noto). Test locali verdi (pytest 742). Run AGREE lanciate da F (licenze Microsoft accettate dal proprietario): componenti `52788131035`, freeware `52788134871`. `anatema-windows` resta a `716d8d1` finché non è unito anche `prova/programmi-windows` di D (16 commit, conflitti in 7 file). `UNITO_DA`/`PROVE_DA` di `prova-wine-unito.yml` (file di D) restano a `52658185481`.

**F36d (30/12): terminale di root negli Strumenti della grafica.** Ramo `prova/f36d` `23ff147` (da `prova/f36c` `c39d916`), non unito. Strumenti → «Terminale di root»: finestra con fino a 4 schede, avviso «i comandi possono cancellare dati», emulatore nostro senza librerie (`web/terminale.js`: colori, vi/nano/less, Ctrl+C, copia e incolla, misura e tema della pagina), collegato a `bash -l` come root in un pty (`hmlterminale.py`, `setsid -c`) con letture lunghe e il token anche per leggere; chiusura pulita, anche quando il servizio esce. «Apri il disco di macOS» (`hmlmacosdisco.py`): partizioni APFS/HFS+ aperte in sola lettura in `/mnt/macos/PARTIZIONE/Sistema|Dati` con apfs-fuse (nuovi pacchetti `apfs-fuse`, `fuse3`, `bash`; ISO 664 MB), `cd` lì e dove sono Sistema, Dati e Utenti; niente chroot. «Permetti la scrittura» (con la parola SCRIVI, mai nella prova) accende `hml-macos-scrivi`: un file alla volta con `anathema-media apfs-edit`, solo nei volumi che apfs-edit accetta. Anche nel menu F9 («Apri il disco di macOS in sola lettura»). 22 test nuovi più uno della guida; QEMU verde (`52753662335`, `52758479850`, `52762972253`, `52765762740`, `hml.pilota=terminale`): comandi, Ctrl+C e due schede nella live vera; un contenitore APFS vuoto fatto con mkapfs viene aperto e riconosciuto come «non è un macOS». Restano: prova con un macOS vero (volume sigillato, FileVault), apfs-edit vero, appunti di sistema in cage, messaggio di benvenuto della live fuori posto nel terminale.

**F38 (30/12): file .bat e .cmd aperti dall'app «Programmi Windows».** Ramo `prova/f38` `05aac5d` (da `prova/f32e`), non unito.
- `.bat` e `.cmd` sono tipi di documento dell'app: doppio clic, «Apri con» o trascinati su un ambiente → `cmd /c` di Wine nella cartella del file. Ambiente scelto nelle Impostazioni: «Programmi» di base, «Giochi» o «Chiedi ogni volta»; un file che sta dentro un ambiente resta lì. Percorso e argomenti passano a cmd in due variabili (`HML_SCRIPT`, `HML_ARGOMENTI`): spazi, accenti e virgolette arrivano intatti.
- Uscita dal vivo in una finestra dell'app (errori in rosso, codice di uscita, «Ferma», «Esegui di nuovo» con gli argomenti), letta in UTF-8 o nella pagina 850/437; in alternativa la console di Wine (`wineconsole`). Uno script in quarantena la prima volta parte solo dopo la conferma con nome e prime righe.
- Run `52734582185` riuscita: gruppo nuovo «script» 36/36 su macOS 15 Intel; base, robusta, aggiorna e componenti ancora verdi. Niente di Microsoft. Limiti: argomenti solo da «Esegui di nuovo»; nella finestra `pause` e `set /p` non leggono la tastiera (serve la console); non provato in macOS 27.

**F37b (30/12): LibreOffice nel motore `wine-unito`, corretto.** Ramo `prova/f37b` `29f84e7` (da `prova/wine-unito`), non unito.
- Causa: con clang ≥ 19 (Arrack, Gcenx) le `__TRY/__FINALLY` di Wine diventano `__try/__finally` veri, e il `__C_specific_handler` di Wine 11.23, quando un `__except` prende un'eccezione, esegue anche il `__finally` esterno. Così la pulizia del catch C++ (`call_catch_block4`/`call_catch_block`) gira due volte dopo un `throw;` in un catch: è l'«already unregistered» della correzione 37, poi la caduta di `soffice.bin`. Con Wine compilato con gcc il difetto non c'è.
- Correzione: `tools/wine-unito/finally-una-volta.patch` = commit di Wine `91c8ca4b61` (msvcrt) e `5981c27087` (ntdll) del 14/12 (dopo l'11.23, in 12.0-rc3), presi così come sono e agganciati in `compila.sh`. Cambiano solo ntdll, ucrtbase, msvcrt e msvcr80-120 a 64 bit; la 37 resta.
- Prove: Wine su Linux con clang 19 (run `52719513567`: prima rosso, dopo verde, PDF fatto); `prova-wine-unito` run `52719780483` verde: motore nuovo con LibreOffice 26.8.4 installato, PDF in 63/22 s, Writer acceso, 0 cadute; motore di prima cade. Office, caratteri, cartelle, servizio, attività, nome e misure verdi. Motore corretto: artifact `wine-unito` della run `52719780483`.
- Da fare: unire in `prova/wine-unito`, aggiornare `UNITO_DA` nelle prove di «Programmi Windows», rifare F32d; giochi, finestre, disegno e d2d1 da rifare con il motore nuovo (ntdll cambia per tutti).

**F37a (30/12): perché LibreOffice cade nel nostro Wine.** Ramo `prova/f37a` `bd0eceb` (da `prova/f32d`), non unito. Lo stesso difetto c'è anche nel Wine 11.23 originale (non solo nel nostro motore). Senza toccare il motore basta il `vcruntime140.dll` che l'MSI di LibreOffice installa da sé: regola `vcruntime140=native,builtin` in `HKCU\Software\Wine\AppDefaults\soffice.bin\DllOverrides` (e `soffice.exe`). Run `52713858796`, `52720330237`, `52725532160` su macOS 15 Intel: LibreOffice 26.8.4 e 25.8.7 fanno il PDF da .odt, .docx, .html e .csv con wine-unito e con Wine originale, Writer apre la finestra. Nessun AGREE serve. Con il motore di F37b la regola non serve più; resta utile come ripiego. Aperti: in 25.8.7 al primo avvio si apre `updater.exe`; versioni più vecchie non provate (archivio 503).

**F36a (30/12): grafica per tutto il sistema della chiavetta, l'interfaccia.** Ramo `prova/f36a` `5541559` (da `prova/f36`, con `prova/f36b` `c53ad3f` unito senza conflitti), non unito.
- `tools/installatore-grafico/web/` fa tutto quello che fa la guida testuale con la grafica di F35a: lingua e tastiera, poi Automatica o Per esperti; Rete e Wi-Fi, Rapporto hardware (con salvataggio su chiavetta), Assistenza da remoto, Strumenti (F9) e «Guida testuale» da ogni pagina; chiaro/scuro, it/en (638 testi).
- Automatica (indicazioni del proprietario del 30/12): «Il tuo computer» (ogni pezzo e cosa riceve, `/api/pezzi`) → sistema con i soli nomi «macOS 27 Golden Gate (Anatema)» e «macOS Tahoe 26», sceglie la persona → disco (tutto il disco proposto) → utente e password → «Impostazioni installazione» (interruttori accesi di base, «Maggiori informazioni», licenze Apple con un clic della persona, nome del disco da scrivere) → installazione → fine. Con Tahoe: chiavetta, HackMate, «Dopo». Per esperti: le pagine di sempre (partizione, Stambha, controllo EFI). L'installatore semplice di F35a resta in `semplice.html`.
- Dati finti con sei computer (`?finto=1&profilo=nuc8|fisso630|fisso530|portatile|rx570|nonadatto`); `schermate.js --prova` fa tutti i giri senza errori; 74 immagini in `schermate/f36/` (26 MB), 16 mandate al proprietario. Provata anche con il servizio vero di F36b in modalità di prova. 108 test verdi.
- Richieste aperte a F36b («Richieste di F36a» in API.md): batteria, SSID della live e stessa rete Wi-Fi in macOS, voci delle licenze, nome utente modificabile, tutte le chiavette di `save_candidates`, copia di HackMate Assistenza, interruttori `portatile` e `lingua_mac`. Restano: da dove aprire `semplice.html`, preparazione di macOS 27 e di una EFI nuova ancora nella guida testuale, prova nella live vera in QEMU e su un PC vero.

**F36b (30/12): grafica per tutto il sistema della chiavetta, servizio e piano automatico.** Ramo `prova/f36b` `92a5483` (da `prova/f36` `c5a6881`, cioè f35b con f33c unito), non unito.
- `installatore_web.py` ha le chiamate per tutto quello che fa la guida: lingua, tastiera e modo (automatico/esperti), piano, rete e Wi-Fi, controlli e rapporti su chiavetta, strade, chiavetta di HackMate/Stambha, preparazione di macOS 27, driver Intel/Metal/OpenGL (`AGREE` solo se si scarica), accesso, dopo l'installazione, processori e pause, controllo EFI, assistenza. Contratto in `tools/installatore-grafico/API.md`. Usa sempre le funzioni della guida, ogni scrittura vuole la stessa conferma; il controllo completo dell'assistenza e la preparazione della EFI restano alla guida testuale; nella modalità di prova le scritture sono finte.
- `hmlpiano.py`: macOS 27 se è pronto e la grafica Intel ha i driver, altrimenti Tahoe/OpenCore, altrimenti «non adatto». Metal da solo solo dove provato su un PC vero (`METAL_SICURO`, oggi HD 530 1912: **da aggiungere la UHD 620 3ea9 del NUC8 BE vero**, Metal attivo con la 1.12), OpenGL mai. Il disco non è mai deciso da solo con più dischi adatti, altri sistemi o dati; si chiedono sempre disco e password, le licenze solo se servono.
- Guida: legge `/run/hml/installatore-uscita` quando la pagina si chiude; voce «Grafica completa» in F9; la voce di avvio diventa «Installazione grafica (automatica o per esperti)».
- Test: `test_hmlpiano` (18) e `test_installatore_sistema` (36); suite verde salvo `test_hmlassist` (noto) e `test_carica_drive` lento a volte. Manca: l'interfaccia di F36a, QEMU, PC vero, la variante UHD 630 (1.14).

**F33c (30/12): prova in QEMU del doppio avvio.** Ramo `prova/f33c` `b056ae8`, con `prova/f33a` `490ea89` e `prova/f33b` `22c0388` uniti (conflitti in `guide.py`, `hmlanathema.py` e `test_guide.py` risolti tenendo le due parti; in più `side_only` è escluso per il disco della live), non unito. 295 test di scelta disco, accanto e guida verdi.
- Prova end-to-end `prova-dischi-doppio-avvio.yml`, lanciata da `prova-desktop-a34` con gli input `doppio_avvio` (es. «C D E») e `doppio_modo`. La live vera della chiavetta 1.13 `52591911176`, con sopra i file di questo ramo, è guidata da `tools/prova-dischi/pilota.py` con le funzioni della guida, su sei dischi finti: A vuoto, B exFAT, C Windows (EFI 100 MiB, MSR, NTFS), D macOS (EFI, APFS, HFS+), E Linux (EFI, ext4), F MBR. Impronte sha256 di ogni partizione prima e dopo.
- Esiti: l'elenco mostra tutti e sei. Su C, D ed E lo spazio libero si usa senza toccare le altre partizioni (impronte identiche, caricatore in `\anathema\` della EFI che c'è già, voce «macOS 27 (Anathema)» aggiunta senza cambiare l'ordine, o al primo posto se lo si sceglie). macOS 27 parte dalla sua voce fino alla scrivania (108-172 s) e a Safari e si allarga solo nello spazio dopo di sé; l'altro sistema finto parte ancora. Sul disco MBR esce il messaggio giusto. Run verdi `52660879371`, `52660882678`, `52660941631`, `52666309984`, `52666400417`.
- Da sistemare in F33b: la guida annuncia una EFI nuova da 315 MB ma lo script usa quella esistente (`ESP_NEED` da allineare); `mkfs.vfat` viene da `apk add dosfstools`, che manca nell'Alpine della chiavetta completa (rischio senza rete: aggiungerlo in `chiavetta-completa.yml` o rendere il controllo non bloccante); controllare che `_hana` in `test_guide` rimetta `install_places`.
- Da sapere: macOS 27 avviato scrive da solo sull'HFS+ di un altro Mac sullo stesso disco (dopo l'installazione le impronte erano identiche); il primo allargamento a volte fallisce (-69716) e il servizio riprova. Nelle prove QEMU con `-global cfi.pflash01,secure=on` la NVRAM non resta allo spegnimento: le prove con voci di avvio devono toglierlo. Mai provato su un PC vero.

**F32e (30/12): componenti di Microsoft, tutto verde con le licenze accettate.** Ramo `prova/f32e` `2035537` (da `anatema-windows`, con dentro `prova/f32a` `bfe22ce`, `prova/f32b` e `prova/f32c`), non unito.
- Run `52689026991` con `licenze_microsoft=AGREE` su macOS 15 Intel: PRIMA 19/19, DOPO 19/19, prova automatica 7/7 (un nostro programma chiede msvbvm60, l'app lo riconosce, chiede la licenza, installa vb6run e riapre il programma in 147 s). Prima: run `52661128640` (DOPO 14/19) e `52673677700` (DOPO 19/19, automatica no).
- Correzioni: msxml6 come winetricks (DLL dai `.cab` dentro il `.msi`, senza msiexec); i `.cab` che bsdtar non legge (Quantum, LZX di XP SP3 col bsdtar di macOS) li apre `strumento.exe cab` con `cabinet.dll` di Wine; dotnet40 con winxp64; dopo .NET la versione di Windows torna quella di prima (restava Windows 7 e .NET 8 non si installava); lo script non perde più `WINE`/`WINESERVER` quando lo lancia l'app. vcrun2022 e d3dcompiler_47 erano a posto: la run di f32c usava il catalogo vecchio.
- Prove corrette (caratteri controllati sul file in `C:\windows\Fonts`; prove .NET con `Handle`); registri di Wine e degli installatori quando qualcosa non riesce. Nessun file di Microsoft nel repository, negli artifact o nell'app.
- Da fare: unione in `anatema-windows`; prova su macOS 27; .NET 4.8 richiede circa 10 minuti e porta l'ambiente a 2,1 GB.

**F32d (30/12): programmi freeware comuni nell'app «Programmi Windows».** Ramo `prova/f32d` `d18329a` (da `prova/f32c`), non unito.
- `prova-freeware-windows.yml` su macOS 15 Intel: 24 programmi in `tools/programmi-windows/prove/freeware/elenco.tsv`, con versione e sha256 fissate e confrontate con quelle pubblicate dai progetti; si scaricano solo dentro la prova dal sito ufficiale, l'app li installa con `open`, li apre dall'icona, la prova legge le finestre da dentro Wine e fa un'azione semplice.
- Giro senza componenti (run `52658161661`, `52684430676`). Vanno, azione compresa: 7-Zip, Notepad++ (anche portatile), VLC, SumatraPDF, PuTTY (MSI e portatile), WinMerge, KeePassXC, Git. Si aprono: GIMP (212 s la prima volta), ShareX, Everything.
- Non vanno: LibreOffice (eccezioni C++ di Wine), HandBrake 1.12 (vuole .NET Desktop 10, non nel catalogo), Paint.NET (l'installatore dice di avere file danneggiati), MPC-HC e Firefox (wined3d senza GL: i Mac Intel di GitHub non hanno OpenGL, da riprovare su un Mac vero), Audacity 4 (nessuna finestra), CPU-Z (driver, atteso). Greenshot si installa ma resta acceso vicino all'orologio. KeePass e qBittorrent non provati.
- Difetto dell'app: se l'installatore fa partire `lsass.exe` o lascia acceso un programma senza finestre, l'app resta «in installazione» per sempre (correzione in `segui()` di `Attivita.swift`, da fare). Da aggiungere al catalogo .NET Desktop 10 e il riconoscimento del messaggio dell'apphost. Giro con `licenze_microsoft=AGREE` (run `52708528880`, lanciato da F su richiesta del proprietario): esiti identici al giro senza, nessun programma ha chiesto componenti di Microsoft; la run risulta rossa solo perché alcuni programmi non vanno.

**F35b (30/12): installatore grafico, servizio e avvio nella live.** Ramo `prova/f35b` `bb6cf8e` (da `prova/f33a`, con `prova/f33c` e `prova/f35a` uniti; NON contiene `22c0388` di f33b, `side_only`, in conflitto con f33a in `guide.py` e `hmlanathema.py`), non unito.
- Voce di avvio «Installa macOS 27 (grafico)» (`nomodeset hml.installatore`) e pulsante «Installatore grafico» nella guida; la pagina di F35a si apre con WebKitGTK 4.1 nello stesso cage della guida, disegno via software (anche con `nomodeset`); se non parte si resta nella guida. ISO da 580 a 663 MB (+83 MB; chromium ~267 MB, firefox-esr ~146 MB, cog/WPE non c'è in Alpine 3.25).
- `installatore_web.py` (solo 127.0.0.1, libreria standard) usa le stesse funzioni e conferme della guida (nome del disco scritto, `disk_identity` ricontrollata dallo script, spazio libero o partizione con l'impronta della tabella, partizioni aperte chiuse solo con un sì, driver solo se già pronti sulla chiavetta; Metal/OpenGL/licenze restano nella guida testuale). Token casuale a ogni avvio (meta o biscotto SameSite=Strict), controlli su Host, Origin e Sec-Fetch-Site, niente CORS, niente password nel registro. 41 test nuovi.
- Prova nella live vera in QEMU (run `52659310149`, modalità di prova `hml.installatore=auto`, scrittura finta): pagina in 18 s dall'avvio; dischi NVMe vuoto, chiavetta exFAT, disco con Windows, chiavetta piccola grigia con il motivo; spazio libero accanto a Windows scelto e «installato» fino alla pagina finale, anche a 1920x1080. Immagini (nostra interfaccia) mandate al proprietario; 7 sul ramo in `tools/installatore-grafico/schermate/qemu/`.
- Resta: scrittura vera su un PC con la chiavetta completa; scritta «modalità di prova» nella pagina; note in `docs/come-usare.md`.

**F35a (30/12): installatore grafico di macOS 27, l'interfaccia.** Ramo `prova/f35a` `9807361` (da `prova/f33a`), non unito.
- `tools/installatore-grafico/web/`: pagina sola (HTML, CSS, JavaScript, senza librerie né Internet; CSP solo locale) con i passi Benvenuto, Il tuo computer, Disco, Opzioni, Riepilogo, Installazione, Fine; modo chiaro e scuro, italiano e inglese, tutta da tastiera, 1024x768 e 1920x1080. Disco: tutti i dischi (i non usabili con il motivo), «Tutto il disco / Spazio libero / Una partizione» con una barra delle partizioni; conferma scrivendo il nome del disco; bottone rosso «Cancella e installa» se qualcosa si cancella.
- Grafica nostra: carattere Inter (SIL OFL 1.1, con la licenza), icone SVG e marchio «H» disegnati da noi; niente immagini, icone, caratteri o logo di Apple; nota «progetto indipendente, non legato ad Apple; macOS è un marchio di Apple Inc.».
- Contratto con il servizio locale in `tools/installatore-grafico/API.md` (`install_targets`, `install_places`, `intel_plan`, `progress`, `disk_login`). Dati finti con `?finto=1`; `schermate.js` fa le immagini con Playwright (36, tutte guardate e corrette; una scelta in `tools/installatore-grafico/schermate/`, mandate al proprietario); `tests/test_installatore_grafico.py` (4 test).
- Manca il servizio vero con l'avvio nella live (F35b) e l'unione di `prova/f33b`.

**F33b (30/12): macOS 27 accanto agli altri sistemi.** Ramo `prova/f33b` `22c0388` (da `prossima-versione` `b042a6b`), non unito.
- Dopo il disco la guida offre «Tutto il disco», «Spazio libero di N GB» (dischi GPT, almeno circa 36,3 GB) o «Una partizione che c'è già» (si cancella solo quella; mai la EFI, quelle aperte, quella dell'area, RAID/LVM). Conferma con cosa si cancella e cosa resta, avviso BitLocker, scelta dell'ordine di avvio (di base resta com'è).
- `anathema/accanto.py` e le funzioni `accanto_*` della fase scrivi (`HML_DOVE=libero|partizione`): copia della tabella (`sgdisk --backup` nell'area e in `\anathema\tabella-prima.gpt`; si rimette con `sgdisk --load-backup`), una sola chiamata di sgdisk con controllo che le altre partizioni restino identiche, copia del solo contenitore APFS (stesso UUID: il boot-uuid vale ovunque sia la partizione), caricatore in `\anathema\` della EFI esistente senza toccare `\EFI\Microsoft`/`\EFI\BOOT`/`\EFI\OC` (EFI nuova da 300 MB se è piccola o manca), voce «macOS 27 (Anathema)» con efibootmgr in fondo all'ordine salvo richiesta.
- Il servizio «disco intero» allarga solo nello spazio che segue la sua partizione (`disco_libero DISCO N` corretto). Metal e OpenGL usano `HML_M27_PARTE`. `install_targets` ha un campo nuovo `side_only` (da concordare con F33a).
- Limiti: solo GPT (MBR: si cancella tutto o `mbr2gpt`), BitLocker può chiedere la chiave di ripristino, niente RAID/RST, niente dischi a settori da 4K; un aggiornamento futuro di Anathema che riscriva `\EFI\BOOT\BOOTX64.EFI` non troverebbe il caricatore in `\anathema\`.
- Test: `tests/test_accanto.py` (17, dischi finti con sgdisk/mtools/qemu-img veri, confronto byte per byte), 3 in `test_guide`; 1100 test, unico errore `test_hmlassist` (ambiente). Prova in QEMU: F33c.

**F33a (30/12): scelta del disco per macOS 27 e per l'area di lavoro.** Ramo `prova/f33a` `490ea89` (da `prossima-versione` `b042a6b`), non unito.
- Causa della segnalazione: nella schermata dell'area di lavoro («Dove lavorare») sparivano senza spiegazione i dischi vuoti, le FAT32, quelli di un Mac, BitLocker e RAID; comparivano solo le partizioni NTFS/exFAT/Linux, quindi «Windows sì, gli altri no».
- Nella scelta del disco di installazione tre difetti veri: con la live in memoria un disco collegato dopo aver tolto la chiavetta prendeva il suo nome e spariva (ora l'initramfs salva il diskseq e `boot_disk` lo confronta); una partizione montata escludeva il disco (ora la guida chiede e la chiude, umount/swapoff, nessuna scrittura); una EFI montata un istante da un altro filo faceva sembrare il disco aperto (ora un solo lucchetto).
- In più: i pezzi di RAID Intel RST non sono più cancellabili (motivo e consiglio AHCI); i volumi LVM montati contano come aperti; si riconoscono disco vuoto, file system sul disco intero (ora va bene anche per l'area), macOS con avviso «verrà cancellato», SD/eMMC; la chiavetta della live è elencata con il motivo; una riga dice cosa fare se un disco interno manca (RST/VMD). Montaggio automatico nella live: non esiste.
- Test: `tests/test_scelta_disco.py` (19) più 2 della guida; suite verde salvo l'errore di `test_hmlassist` che c'era già su `b042a6b`. Non provato in QEMU né su PC veri (lo fa F33c); niente scritto sui dischi.

**F32b (30/12): l'app installa da sola i componenti quando un programma li chiede.** Ramo `prova/f32b` `7d862b7` (con dentro `prova/f32a` e la correzione `8491d32` di F32c), non unito.
- Legge i messaggi di Wine sulle DLL mancanti (DLL → componente dal catalogo `riconosci.dll` o dalla tabella nel codice; «Library X not found» e «unimplemented function X.dll»). La prima volta una sola finestra con le licenze di Microsoft (link del catalogo), la casella «Installa da solo i componenti di Microsoft quando un programma li chiede», «Non ora» (predefinito) e «Accetto»; poi scarica da Microsoft, installa le dipendenze e riapre il programma, con avanzamento e Annulla. Consenso per utente, si toglie in Impostazioni; senza consenso non si scarica niente.
- In ogni ambiente «Componenti di Windows…» (elenco, gruppi Essenziali e .NET, licenza prima di scaricare, errori in italiano); scelte e registri in `hackmate-componenti/`; casella «Prepara anche i componenti essenziali» alla creazione, spenta di base. Ambiente Giochi con `WINEDEBUG=-all,err+module,err+mscoree`.
- Prove: run `52647672346` verde (32/32 con catalogo finto e un .exe nostro che vuole una DLL nostra; base, robusta e aggiorna ancora verdi). Nessun file di Microsoft nel repository, nell'app o negli artifact. Prova con componenti veri: run `52644902574` di F32c (lanciata dal proprietario), **finita con errori**: PRIMA 17/19 come atteso, DOPO 10/19. Funzionano davvero vcrun2013, vcrun2010, d3dx9, xact, xact_x64, corefonts; falliti vcrun2022 e d3dcompiler_47 (impronta: f32c aveva il catalogo vecchio di f32a), msxml6 (msi), vb6run (URL vecchio 404), dotnet40/48 e dotnetdesktop8 (installazione); la prova automatica chiede la licenza giusta ma poi fallisce per vb6run. Correzioni e unione dei tre rami: F32e (`prova/f32e`).

**F32a (30/12): componenti gratuiti di Microsoft per «Programmi Windows».** Ramo `prova/f32a` `bfe22ce`, in `tools/programmi-windows/componenti/`, non unito.
- `catalogo.json` con 22 componenti (Visual C++ 2005-2022, .NET Framework 4.8, .NET Desktop 6.0.36 e 8.0.34, D3DX9/10/11, d3dcompiler_43/47, XACT, XAudio 2.9, MSXML3/6, VB6, caratteri core), gruppi «essenziali» e «dotnet», le DLL che fanno riconoscere ogni componente. Nel repository e nell'app solo indirizzi e impronte: i file si scaricano da Microsoft solo con `--accetto-licenza`. 35 file controllati il 30/12 (run `52643831200`: 35 su 35 uguali, poi cancellati).
- `installa-componente.sh` (uscite 0/1/2/3/4/5, cache con ripresa, dipendenze automatiche, salta quello che c'è già) ed `elenco-componenti.sh` (JSON); prove con un Wine finto verdi su Linux e su macOS 15.
- **Caratteri core da SourceForge (pacchetti originali di Microsoft, intatti, controllati con l'impronta): approvato dal proprietario il 30/12.** vb6run e msxml3 vengono da XP SP3 (316 MB) perché KB290887 non c'è più; PowerPoint Viewer (Calibri ecc.) e MSXML4 esclusi (404).
- Da fare con AGREE: installazione vera nel Wine dell'app (run `52644902574` lanciata dal proprietario), soprattutto .NET 4.8 e vcrun2022; prova su macOS 27.

**F32c (30/12): prove dei componenti di Windows.** Ramo `prova/f32c` `4016240` (da `anatema-windows`, con dentro `prova/f32a` e `prova/f32b`), non unito.
- Un programma di prova nostro per ogni componente (Visual C++ 2010/2013/2015-2022 a 32 e 64 bit, d3dx9_43, d3dcompiler_47, XAudio2 2.7, MSXML6, Arial e Times New Roman, vb6run con un import di msvbvm60, .NET Framework 4.8, .NET 8 desktop). Escono 0 solo con la libreria vera: le copie di Wine si riconoscono dall'intestazione in memoria, Wine Mono dal suo tipo, i caratteri liberi dal nome nel file. Esiti attesi scritti prima in `attese.txt` (PRIMA NO, DOPO ok).
- `prova-componenti-windows.yml`: a ogni push solo compilazione e controlli, nessun file di Microsoft (run `52641500296`, `52643199044`, `52643674258` riuscite). Con `licenze_microsoft=AGREE` su macOS 15 Intel installa i 12 componenti con gli script di F32a e prova l'installazione da sola di F32b (`chiede.exe` → vb6run). Lo stesso in macOS 27 con `prova-programmi-m27.yml`, con i download fatti fuori dal simulatore (mai provato).
- **Il lancio con AGREE è stato bloccato dai permessi dell'agente** (nonostante il sì generale del proprietario in STATO): lo lancia il proprietario o lo autorizza.
- Corretto sul ramo `leggiCatalogo` di F32b (`8491d32`), che non leggeva il catalogo vero.

**F30 (29/12): la UHD 630 dei PC fissi Coffee Lake (8086:3E92, 3E98, 3E91) con Metal compone la scrivania nel simulatore.** Ramo `prova/f30` `0504ec4` (da `prossima-versione` `5e7e82d`), non unito.
- Nei driver di Tahoe 25G342 le tre ci sono (personality dello schermo CFL e dell'acceleratore, 4 volte ciascuna nel programma dell'acceleratore e nel driver Metal): nessuna identità finta. HMLGraficaIntel ha la voce `UHD630-fisso`, che mette solo «built-in» e lo slot. La 3E9B sui fissi resta fuori (rara, ed è l'identità usata per la 3EA9).
- Piattaforma da fisso 0x3E9B0007 (Dortania e WhateverGreen; tre DisplayPort su B, C e D, 58 MB), messa con la patch a getPlatformID. I NUC8 restano con 0x3EA50000 e l'LSPCON. **Il driver CFL non accende le HDMI native dei fissi**: la guida chiede di usare una DisplayPort (`hdmi_native` dalla VBT). Scartata 0x3E910003 (senza uscite); 0x3E920000 non provata.
- Commit «chiavetta e live»: `ee75a17`, `e7a2d21`, `a1f4e60`, `0504ec4`. Corredo: `cfl|3e9b0007|no|` e il fisso tipico `cfl|3e9b0007|no||1|ioaudiohda`; `chiavetta-completa` accetta piattaforme esadecimali. `METAL_TESTED["3e92"]="desktop"` (3E98 e 3E91 «never», stesso driver, mai provate).
- Solo simulatore: `275d257`, `b98ab17`, `53ddb17` (`modello=cfl-desktop`: 3E92 GT2, niente LSPCON, VBT da fisso, monitor DisplayPort con EDID solo RGB).
- Run `52576468624` (si-iop, adattatore=driver): CompositorMetal, pipeline 56/0, 24.362 command buffer, 0 errori. Run `52589770433` (live): pipeline 56/0, 23.111 command buffer, 0 errori, «PlatformID found: 3e9b0007», un solo WindowServer, nessun panic.
- Con un'EDID da monitor HDMI (estensione CEA con YCbCr) il driver sceglie YCbCr 4:4:4 e lo rifiuta su DisplayPort («color mode = 0x100 is not RGB for DP»), e WindowServer si ferma dopo 16 command buffer (`52561030674`, `52561165238`): su un PC vero può succedere con monitor o TV HDMI attaccati con un adattatore DP-HDMI.
- Manca il PC vero (per esempio un mini PC per ufficio con i5-8500T): DVMT ≥ 64 MB, uscite reali dalla VBT, rete I219-LM, audio.

**F28a (28/12): la UHD 620 dei NUC8 BE (8086:3EA9) con Metal compone la scrivania nel simulatore.** Ramo `prova/f28a` `8195516` (da `prossima-versione` `444566b`), non unito.
- Nei driver di Tahoe 25G342 la 3EA9 non c'è (personality, acceleratore, driver Metal), la 3E9B sì. HMLGraficaIntel presenta la 3EA9 come 3E9B (UHD 630 GT2, 24 EU come lei; voce `NUC8-UHD620` con `hml-device-id` 0x3E9B e `hml-lspcon-pcon` 1), con la piattaforma predefinita 0x3EA50000 e l'LSPCON in PCON come la 3EA5. Scartata l'aggiunta dell'ID nelle personality: acceleratore e driver Metal hanno tabelle interne («Failed to map Device ID»).
- `tahoe_driver` dà alla 3ea9 non portatile la variante del NUC8: basta il caricatore del corredo `cfl||no||1|ioaudiohda`, nessuna voce nuova. `METAL_TESTED["3ea9"] = "desktop"`.
- Corretto in `chiavetta-intel.sh` (errore anche in 1.11 e 1.12): senza `HML_AUDIO` lo script si fermava con «unbound variable» (`1204a5d`, con test).
- Commit «chiavetta e live»: `a1c7f0f`, `1204a5d`, `8195516`. «Solo simulatore»: `0043d5d` (`modello=cfl-gt2`, spento di base). Test 764 OK.
- Run `52192661248` (si-iop): CompositorMetal, pipeline 56/0, 25.466 command buffer, 0 errori. Run `52192686715` (live): pipeline 56/0, 22.958 command buffer, 0 errori. Registri: «8086:3ea9 si presenta come 8086:3e9b», «PlatformID found: 3ea50000», immagine sull'HDMI via LSPCON; un solo WindowServer, nessun panic. `52190822589` fallita per HML_AUDIO (corretto), `52190777771` annullata.
- Manca il NUC vero: LSPCON vero, 4K, audio HDMI con l'identità 3E9B (insieme a F28b).

**F28b (28/12): audio ALC233 per il NUC8i7 «BE» di un amico.** Ramo `prova/f28b` `2b15e6e` da `prossima-versione` `444566b`, non unito.
- In Linux (`alc_fill_eapd_coef`) il codec 0x10ec0233 sta nello stesso caso dell'ALC235: coefficiente 0x10 bit 9 a 0. Con l'ID 0233 Linux fa anche `alc283_init` (cuffie «capless», coefficienti 0x43/0x46), che serve solo contro i «tic»: non fatto. Il quirk Linux 8086:2074 «Intel NUC 8» corregge solo il microfono digitale.
- Attenzione: Linux chiama «ALC233» anche lo 0x10ec0235 (`HDA_CODEC_ID(0x10ec0235, "ALC233")`), quindi il NUC dell'amico, che sotto la live dice «ALC233», potrebbe avere l'ID 0235, già coperto dalla 1.12. Conta la riga «Vendor Id» di `/proc/asound/card0/codec#0`.
- Chiavetta e live (`dc0d58c`): 0x10ec0233 in `ioaudiohda-realtek-coef.patch` (si applica a IOAudioHDA 69160c3), test della patch e della guida (`m27_audio` sceglie ioaudiohda), README. Solo simulatore: `817d763` (simulatore da `prova/f24b` `fd743e3`), `2b15e6e` (codec finto `alc233`, spento di base).
- Run `52191607665` (cfl, copia `51586887077`, `alc233,muto-coef10=on`, 25 min): «codec #0 ALC233: coefficient 0x10 was 0x0200: EAPD given back to the pins», il codec finto vede 0x0200 -> 0x0000, `engine-active-in-out`, tono di 1000 Hz alla presa cuffie 0x21 e all'HDMI, nessun panic.
- Manca: l'ID vero del codec sul NUC e la prova sul NUC vero.

**F27a (27/12): il Wi-Fi 9560 del NUC8 con il driver di Anathema, verde nel simulatore.** Ramo `prova/f27a` `6c51623` (da `prossima-versione` `444566b`), non unito.
- Chiavetta e live (`78e69a6`): nuovo valore `HML_RETE=anawifi` (rete Intel più AnathemaWiFi di d7a1104, `M27_WIFI=intel`, per macOS una scheda Ethernet), separato da `wifi` di itlwm. La guida lo sceglie dagli ID PCI (`wifi_anathema`: 9260, 9560/9462/9461, AX200, AX201, AX210, AX211). Firmware Intel scaricato al momento della costruzione con le impronte fissate da Anathema, mai nel repository; licenza nella chiavetta. Nome e password li chiede la guida all'installazione e vanno negli argomenti di avvio (`anxwifi_ssid`, `anxwifi_psk`, `%XX` per gli spazi con la nostra patch `05-wifi-nome-con-spazi.patch`); dopo l'avvio si cambia rete con `sysctl net.anxwifi.ssid/psk`. Corredo: voce nuova `cfl||no||anawifi|ioaudiohda`. Riserva dell'elenco dei driver a 1 MB.
- Scartato `native` (AnxWiFi80211): password salvate rifiutate (-25308), menu Wi-Fi senza finestra, dipende da airportd ricompilato.
- Solo simulatore (`3efc220`, `6c51623`): opzione `wifi=9560` con la scheda finta `iwl-9560` già presente nel QEMU di Anthem e i punti d'accesso finti.
- Test: 807 OK. Run `52185299972` (NUC8, metal=live, IOAudioHDA con ALC235, 9560 finta): driver caricato, firmware ALIVE, associazione WPA2, DHCP e 61 connessioni TCP via Wi-Fi, nessun panic in 30 minuti, audio e Metal come prima.
- Manca la 9560 vera; limiti del driver: 54 Mb/s, solo WPA2 o rete aperta, niente Bluetooth. Correzioni utili di Anathema dopo d7a1104 (repository `anathema-drivers`): arresto pulito, spegnimento e riavvio, chiavi nuove. Da decidere con F27b: `anawifi` non ha gli adattatori USB.

**F26 (27/12): il blocco di F25 tolto, il buco nelle costanti del riquadro.** Ramo `prova/f26` `d92c6ca` (da `prova/f25`), non unito.
- Con `prova/f25` WindowServer si fermava dopo 13-18 command buffer, ma non per colpa della GPU (tutti finiti, errori 0): non arrivava più lavoro. La struttura della storia delle scritture ora nasce solo con `storia-scritture` o `mi-esegui`, non con il solo `inventario`; con le opzioni di F21 le tre run di F26 disegnano come F21 (6200-9800 command buffer). La causa esatta non è dimostrata: il codice di F25 non cambiava nulla di visibile a macOS.
- Opzioni nuove spente di base: `query-conta=on` (statistiche e PS_DEPTH_COUNT dai conti dell'interprete EU) ed `eu-intorno=N` (memoria attorno alle costanti del VS seguito). Prove locali OK.
- Il driver Metal non usa query né statistiche (nessuna scrittura di PS_DEPTH_COUNT o di timestamp con PIPE_CONTROL, nessuna lettura dei contatori); il timestamp del simulatore avanza già. Quindi non spiegano `r3`.
- Nel blocco delle costanti del VS `d8e2add6fe035368` il processore scrive `+0x00..+0x17` e `+0x40..+0xa7`, mai `+0x18..+0x3f`; il VS legge `+0x30..+0x3f` (4 float scelti con VertexID, usati come `r4.0/k` e `corner+k`; forse i raggi degli angoli). Nessun comando GPU, blitter o shader li scrive: il riquadro resta vuoto. Ipotesi: un argomento Metal che il processore dovrebbe copiare lì e non copia, oppure una strada diversa del driver decisa da qualcosa che il simulatore risponde in modo diverso.
- Run `52134692211`, `52134727765` (`query-conta=on`), `52142325936` (`eu-intorno=512`): finite, disegnano; immagini cifrate `PERSONALE-cifrato-schermo-simulato-<run>`.
- Prossimo passo: il PS `a4e76b53055a78be` (ciclo oltre 200.000 istruzioni, istruzioni non decodificate) oppure capire quale argomento Metal dovrebbe stare a `+0x20` delle costanti.

**F25 (27/12): chi scrive le costanti `r3` del VS del riquadro.** Ramo `prova/f25` `8540c0d` (da `prova/f21`), non unito.
- Opzioni nuove spente di base (`hml-igd-sw.h`): `storia-scritture=0xVA:LEN/f0xFIS/vs` (chi scrive una zona: comandi MI, blitter, disegni, processore dall'apertura, cambi fuori dalla GPU a ogni invio e a ogni 3DSTATE_CONSTANT); righe `gt comandi MI` con tutti i comandi MI e cosa ne fa il simulatore (anche con il solo `inventario=on`); `mi-esegui=on` (LRI/LRM/LRR, MI_MATH, SRM, MI_COPY_MEM_MEM, MI_STORE_DATA_IMM lunghi, 3DPRIMITIVE indiretti); `eu-alt=on` (modo dei float alternativo). Prove: `prova-mi` nuova; `prova-eu`, `prova-3d`, `prova-ppgtt` passano.
- Risultato: le costanti del VS `d8e2add6fe035368` le scrive solo il processore (un anello di buffer); nessun comando MI, blitter o shader le tocca. Al disegno del PS `20755038` `r3` è zero o il resto del giro prima: il processore non lo scrive per quel disegno. `mi-esegui` non cambia nulla; il modo dei float è IEEE ovunque, quindi `eu-alt` non serve.
- Attenzione: nelle tre run di F25 (`52094304245`, `52094348442`, `52101833826`) WindowServer si ferma dopo 13-18 command buffer, mentre il controllo su `prova/f21` (`52108986863`) disegna normalmente: causa non trovata. Prima di usare il ramo serve una prova senza `inventario=on`.
- Prossimo passo: quella prova; poi cercare nel driver Metal di WindowServer chi riempie i byte +0x20..+0x3f delle costanti del VS, oppure accettare che `20755038` è vuoto anche sull'hardware vero e cercare il riquadro più avanti (PS `a4e7`).

**F24b (27/12): quinta prova del Latitude 5285, verde nel simulatore.** Ramo `prova/f24b` `fd743e3`: `prova/f24` unito sopra la 1.11 (`prossima-versione` `1e1d710`), tenendo OpenGL, ALC235 e `METAL_TESTED["5916"]`; in `intel.txt` ci sono sia `opengl=` sia `portatile=`. Sul ramo tornano il simulatore completo e `prova-igpu-macos.yml`. Test: 800 OK.
- Run `52092333679` (kbl, 32-corretta, metal=live, IOAudioHDA con ALC225 e coefficiente 0x10 muto all'avvio, rete=usb, 30 min): macOS parte, il disco intero arriva a 51,3 GB, Safari resta acceso; nessun panic né crash.
- Metal: 18.163 command buffer con 0 errori, pipeline 83/0. In modo live la riga «compositore scelto» non viene scritta.
- Audio: «ALC225: coefficient 0x10 was 0x0200: EAPD given back to the pins»; tono di 1000 Hz all'altoparlante interno, con piccoli buchi (forse QEMU con un solo processore).
- Rete: l'RTL8153 USB passa ad AppleUSBECM, en0 prende l'indirizzo con DHCP e apre 63 connessioni sulla porta 443. itlwm si carica senza panic (nessuna scheda nel simulatore).
- Portatile: `anacpi_events=1` e `M27_LAPTOP=1` ci sono; batteria e coperchio non si vedono in QEMU; AnathemaPS2 vede tastiera e mouse.
- Per A: i commit «chiavetta e live» `67c3c61`, `160ccde`, `0a46c5f` vanno presi nella forma risolta di `fd743e3`, cioè il diff da `prossima-versione` limitato a 18 file (`chiavetta-completa.yml`, `docs/come-usare.md`, `docs/how-to-use.md`, `rootfs-overlay/`, sei test, `chiavetta-intel.sh`, `ioaudiohda-realtek-coef.patch`, `prova-metal-live/prova.sh`); messo da solo su `prossima-versione` passa 787 test. Il simulatore resta sui rami di prova.
- Manca la prova sul Latitude vero: pannello eDP, batteria e coperchio, tastiera e touchpad I2C, Wi-Fi 8265 con itlwm, adattatore USB-C vero.

**F24 (27/12): Latitude 5285 nella chiavetta completa (audio, Wi-Fi e adattatori USB, driver da portatile).** Ramo `prova/f24` `934c286` da `chiavetta/amico-z270-safari` `98a0d2b`, con dentro `guida/wifi-itlwm` di B (merge `67c3c61`), non unito.
- Commit per la chiavetta e la live: `67c3c61`, `160ccde`, `0a46c5f`.
  - IOAudioHDA spegne il bit 9 del coefficiente 0x10 anche sull'ALC225, come Linux.
  - `HML_PORTATILE` accende da solo `M27_LAPTOP=1` con la piattaforma 59160000.
  - La guida dà la rete «wifi» (itlwm più adattatori USB) quando c'è una Wi-Fi Intel da itlwm o un portatile senza Ethernet supportata.
  - Il corredo ha `skl|59160000|no|19,9|wifi|ioaudiohda`.
  - La riserva dell'elenco dei driver in kcbuild.py sale a 1 MB su portatili e Wi-Fi, perché si superavano i 512 KB.
- Commit del simulatore: `3ae986b`, `934c286` (codec finto `alc225`, alc235 da F22, `rete=usb` con usb-rtl8153 sulla porta 2).
- Test: 711 OK, 112 saltati.
- Run (kbl, `memoria=32-corretta`, copia `51586887077`): `52045601756` e `52045612169` fallite per l'elenco troppo grande (corretto); `52049154528` chiavetta riuscita (34 MB, 109 kext, itlwm senza simboli aperti, disco scritto), poi QEMU fermo per la porta USB 5 inesistente (corretto); `52049106647` annullata.
- Manca una prova di avvio con tutto insieme (quinta run, serve il sì del proprietario), e poi il PC vero (codec, 8265, RTL8153, batteria, input I2C). Il microfono della presa combinata non è dichiarato dal BIOS.

**F23 (27/12): la HD 620 del portatile (5916) con Metal compone la scrivania, anche con 32 MB riservati.** Ramo `prova/f23` `ac8f040` (da `prova/f17`), non unito.
- Prove `prova-igpu-macos`, kbl, `memoria=32-corretta` (il driver chiede 20 MB invece di 35), copia `51178794578`, 40 min, `salva_schermo=si`, macchina AMD.
- `52042621690`, `si-iop` (il caso del Latitude): «compositore scelto: CompositorMetal» su tutti e due gli schermi; pipeline 56/0; 27.948 command buffer in 2.200 s, 0 errori; un solo WindowServer; nessun crash, nessun panic.
- `52042632778`, `live` (script di `guida/metal-intel` `6616ffe`, la strada della chiavetta): fix40 tolta; pipeline 56/0; 28.014 command buffer, 0 errori; nessun panic.
- Nessun messaggio del driver su memoria mancante; «PlatformID found: 59160000». La voce HD620 in `HMLGraficaIntel` non serve: la strada B va senza.
- Schermo allo 0%, come sempre con Metal senza `eu=on`.
- Immagini cifrate: `PERSONALE-cifrato-schermo-simulato-52042621690` (sha256 `2c2a4540…86d6686d`) e `-52042632778` (sha256 `86cc50c3…078964f42`), 7 giorni.
- Proposta: `METAL_TESTED["5916"] = "desktop"` con i test, in `tools/ricerca-igpu/proposte/f23-metal-5916.patch` (597 test OK su `guida/metal-intel`, si applica su `rilascio/v1.11`). Per la decisione del proprietario va nella chiavetta insieme a F24; lo unisce A.
- Manca la prova sul Latitude vero.

**F20 (27/12): riquadro dell'utente nel login della HD 530 simulata.** Ramo `prova/f20` `9f5254c` (da `prova/f18`), non unito. Il riquadro non si disegna ancora.
- Errore vero dell'interprete trovato e corretto: i registri `sr0` e `ce0` si leggevano sempre zero. Lo shader che compone il riquadro (`e675f185…`) prende da `sr0.2` la maschera dei punti vivi, quindi spegneva tutto. Con `eu-maschere=on` (spenta di base) `sr0.2`, `sr0.3` e `ce0` hanno i valori veri e il discard funziona.
- Ora lo shader scarta i punti perché l'alfa è 0: il contenuto che arriva è vuoto.
- Opzione nuova `eu-superficie=FMT:FMT`, spenta di base, solo numeri: chi scrive e chi legge le superfici di quei formati, storia per pagina fisica, copie del blitter con i byte non zero.
- Catena trovata: pulizia della superficie del riquadro (`bb8180`, giusta), PS a due render target `20755038` che legge una texture 320x128, poi `83899768`, poi `e675`. Quella texture la scrivono `7eb8bb70` e `9b975276`, ma solo con zeri.
- Run skl, tutte riuscite e senza panic: `52000873361` (sfondo assente, il problema di F19), `52008148923`, `52015081955`, `52022234286` (sfondo presente). Immagini in `PERSONALE-cifrato-schermo-simulato-<run>`. `prova-eu` e `prova-3d` passano.
- Da controllare: perché `7eb8bb70` e `9b975276` scrivono solo zeri; se `20755038` scrive su tutti e due i render target; una pagina fisica condivisa fra la texture e la superficie del riquadro; le pagine da 64 KB in `gt_xlate` (`hml-igd.c` legge la voce `(va>>16)&31`, mentre secondo i915 Gen9 usa `16*k`).

**Indicazioni di F per la chiavetta nuova di A41 (27/12, `chiavetta/amico-z270-safari`).**
- Copia `51586887077`: `PERSONALE-cifrato-anathema-risultato-finale` (con `trustcache.bin`) e `PERSONALE-cifrato-anathema-programmi-ricompilati` validi fino al 24/03/2027.
- Collezione e lista: partire da `prova/f3`, prendere da F2 `lista-fiducia.py` e il controllo della coppia caricatore/versione.
- `root27` fino a dopo il passo 81 (versione di F1), solo se si rifà la copia.
- Metal con la lista accesa: `HML_ADATTATORE_NEL_DRIVER=1` senza `--inserisci` e senza `DYLD_INSERT_LIBRARIES`, anche in `metal-installa.py` e nello script della live (F11, F15, F16).
- Lista dei pezzi Metal (`lista_pezzi`): non serve con `d7a1104` (F15 `51770778763`); meglio lasciarla fuori.
- Da lasciare fuori: le opzioni del simulatore (F8-F20, `hml-igd*`) e le correzioni di D per il panic EL[0], che erano del simulatore. Sul PC vero la HD 530 è già vista come 0x5912 con Metal 3: tenere lo stesso device-id.

**F14 (25/12): F12 e F13 uniti, e immagini dello schermo cifrate.** Ramo `prova/f14`, da `prova/f13` più i cinque commit di F12, ultimo commit `98bbf49`, non unito.
- `attribuzione=on` conta anche i disegni degli shader veri. `prova-3d` e `prova-eu` passano.
- Opzione nuova `salva-schermo=PERCORSO`, spenta di base: un PPM del piano mostrato ogni 5 min, più l'ultima immagine.
  - In `prova-igpu-macos` si accende con `salva_schermo=si`. Le immagini si cifrano con `CHIAVE_PERSONALE` sulla macchina e i file in chiaro si cancellano.
  - Si carica solo l'artifact `PERSONALE-cifrato-schermo-simulato-<run>`, tenuto 7 giorni.
- Run con `si-iop`, copia `51178794578`, 25 min: tutte riuscite, nessun panic.
  - `51771022554`, cfl, `eu` più le opzioni di F12: 1.460 disegni; schermo grigio `999` al 100%.
  - `51771031381`, **skl/HD 530**, stesse opzioni: 1.416 disegni; `bbb` 66%, `aaa` 29%, `f00` 1%; 20 colori.
  - `51778785277`, cfl, solo le opzioni di F13: 268.050 disegni; `fff` 97%, come F13.
  - `51787595552`, cfl, `eu` più `attribuzione`: 246.104 disegni; `bbb` 96%, 141 colori.
- Il fondo è sempre chiaro e quasi uniforme, scritto da un solo disegno a tutto schermo; il colore cambia da una run all'altra.
- Le opzioni di disegno di F12 insieme a `eu=on` fanno disegnare WindowServer circa 200 volte di meno. Non si sa ancora quale delle quattro sia: per ora con `eu=on` è meglio non accenderle.
- Resta da guardare le immagini, cosa che può fare solo il proprietario.

**F15 (25/12): NUC8 (cfl) con Metal sulla copia `d7a1104`, lista di fiducia accesa.** Ramo `prova/f15` (`6d866c0`, `2696740`), da `prova/f11` più simulatore e `salva-schermo` di F14 (`3cb4ffd`), non unito.
- Prove con `si-iop`, `adattatore=driver`, 40 min, `salva_schermo=si`. In tutte e tre: CompositorMetal su tutti e due gli schermi, pipeline 56/0, 0 errori, nessun panic (anche oltre i 25 min), nessun rifiuto (anx_ent_refuse, not platform code, EXEC REFUSED: 0).
- `51770785740`, `lista_pezzi=si`:
  - 25.185 command buffer;
  - lista di 5.121 voci (6 aggiunte, tutte «in lista» per il giudice);
  - schermo allo 0% (senza shader).
- `51770778763`, `lista_pezzi=no`:
  - 22.543 command buffer, lista di 5.115 voci;
  - **i pezzi Metal non vengono rifiutati nemmeno fuori lista**: non chiedono diritti, e AnathemaAMFI di d7a1104 rifiuta solo chi chiede diritti riservati;
  - le 6 voci per ora non servono; restano utili come protezione, se un pezzo un giorno chiedesse diritti.
- `51774034387`, `lista_pezzi=si` con gli shader veri di F14:
  - 14.298 command buffer;
  - monitor al 99% da circa 12 min, 381-388 colori, fff=83%;
  - tutto scritto dal 3D (scrittore n.1 83%, n.70 13%).
- Immagini solo cifrate:
  - `PERSONALE-cifrato-schermo-simulato-51774034387` (sha256 `c90b6d7c…0a337a`, 8 PPM, 7 giorni);
  - `PERSONALE-cifrato-schermo-cfl-51770785740` e `-51770778763` (`.tar.enc` senza zstd, 3 giorni, schermo nero).
- Restano:
  - il proprietario deve guardare l'immagine;
  - salvare l'ultima immagine prima che QEMU si spenga (oggi l'«ultima» di F14 esce con il piano a 0).

**F16 (25/12): NUC8 (cfl) con la strada della chiavetta (`metal=live`), shader veri e immagine cifrata.** Ramo `prova/f16` `00302ba` (da `prova/f14` `3cb4ffd`), non unito.
- Novità in `prova-igpu-macos`: con `metal=live`, scrivere `hml_schermo=1` negli argomenti accende la diagnosi dello schermo di `si-iop`, solo nella copia degli script. Senza, `live` resta identica alla live.
- `51771154140`: `live`, copia 0.1.0, 40 min, `eu=on` più le opzioni di F12, `salva_schermo=si`. **Riuscita**:
  - «compositore scelto: CompositorMetal» su tutti e due gli schermi: anche la strada della chiavetta compone con Metal;
  - 15.640 command buffer a 1.910 s, 0 errori; 56 pipeline riuscite; nessun crash, nessun panic in 40 min;
  - monitor: 99% acceso, 109-118 colori, bbb=97% (grigio);
  - il 94% dei disegni passa dagli shader veri; lo schermo lo scrive al 96% il PS `fa0a31eb` (legge il render target, senza texture).
- `51772824671`: `metal=no`, stesso simulatore. **Riuscita**: 100% acceso, 14 colori (aaa=58%, 999=33%); nessun panic.
- Immagini cifrate, conservate 7 giorni (fino al 01/01/2027), 8 PPM per artifact:
  - `PERSONALE-cifrato-schermo-simulato-51771154140`, sha256 del file cifrato `86c196ff…88fb2`;
  - `PERSONALE-cifrato-schermo-simulato-51772824671`, sha256 `ca68ffab…6f755d`.
- La riga «Backtrace 0xffffff80009f363a» senza panic c'è con e senza Metal: non viene da Metal.
- Restano:
  - il proprietario deve guardare le immagini (con Metal un grigio uniforme, senza Metal due grigi);
  - controllare lo shader `fa0a31eb` nell'interprete EU;
  - la prova sul NUC8 vero.

**F13 (25/12): interprete EU di Gen9 nel simulatore.** Ramo `prova/f13`, da `prova/f10` `9811563`, ultimo commit `473feb9`, non unito.
- Opzione `eu=on` in `hml-igd-eu.h` (circa 3.700 righe), spenta di base; accende anche `disegno-3d`. Esegue davvero i VS e i PS di macOS:
  - istruzioni intere e compatte, align1/align16, a 3 sorgenti, flag e salti, HF e interi a 64 bit;
  - messaggi URB, campionatore (punto più vicino e bilineare), scrittura e lettura del render target (anche a due sorgenti), letture di dati, scratch;
  - vertici come il VF, rasterizzazione 2x2, carico del PS SIMD8/16/32.
- Se manca qualcosa il disegno torna a `disegno-3d` e il motivo si conta nel registro (righe «d3d eu», inventario).
- `prove/prova-eu.c` prova tutto con kernel scritti a mano: 52 controlli su 52.
- Non esegue ancora: mip/LOD, profondità e stencil, MSAA, CCS, call/ret, la doppia precisione.
- Run cfl, `si-iop`, copia `51178794578`, 25 min, tutte riuscite e senza panic:
  - `51688714098` e `51696802344`: hanno trovato cosa mancava (dbg0/cr0, lettura del render target, due sorgenti, scratch);
  - `51704358116`: 166.818 disegni su 173.691 con gli shader veri, 97-99% acceso, 29-42 colori, ancora fff=97%;
  - `51712237864`: 206.192 disegni su 225.492; un'immagine ha **545 colori** (bbb=68%), l'altra è ancora bianca al 97%.
- Tempo di processore: circa 4%, contro il 2,7% di `disegno-3d` da solo. Oltre il 60% del secondo i disegni tornano a `disegno-3d`.
- Quinta run `51719441069`, lanciata da F con la correzione dei jmpi (`473feb9`): riuscita, nessun panic.
  - 253.517 disegni su 269.608 (94%) con gli shader veri; i ritorni per i jmpi sono spariti.
  - Restano i ritorni per tempo (12.846) e per kernel senza EOT (3.064); 0 PS interrotti.
  - Monitor: 97-99% acceso, 17-30 colori, fff=97%.
- Restano:
  - capire se il bianco è lo schermo vero (ci vorrebbe un'immagine in un artifact `PERSONALE-cifrato-`);
  - velocità, mip/LOD, attributi SBE «xy»;
  - unire F12 (`copia-immagini`, `yuv`) e F13 in un ramo solo.

**F12 (24-25/12): il disegno 3D semplificato, perché lo schermo esce bianco.** Ramo `prova/f12`, ultimo commit `8d32345`, da `prova/f10`.
- Opzioni nuove, tutte spente di base: `attribuzione`, `copia-immagini`, `yuv`, `maschere`, `profondita`, `sfumature`, `texture-colore`, `pulizia-gen9`, `lettura-rt`.
- Il bianco al 97% è un quadrato bianco opaco vero di WindowServer (PS `99e404dd`, blend spento).
- Lo sfondo che lo copre arriva alle immagini dello schermo con copie le cui posizioni le calcola il VS, e il simulatore le saltava. Con `copia-immagini=on` le 3-4 immagini dello schermo diventano uguali (400-600 copie in 25 min).
- Lo sfondo è un video 3840x2160 a due piani (R8 più R8G8): da qui veniva il rosso-arancio. Con `yuv=on` esce a colori.
- Profondità mai accesa; stencil solo sui render target intermedi; i colori delle pulizie veloci sono 0.
- Run cfl, `si-iop`, copia `51178794578`, 25 min, tutte riuscite e senza panic:
  - `51685202832`: misura con `attribuzione`;
  - `51693972381`: lo sfondo esce rosso (la luminanza letta come rosso);
  - `51702153906`: lo sfondo esce grigio;
  - `51710733540`: 98% acceso, 55 colori.
- Restano:
  - quinta run `51718939158`, lanciata da F con tutte le opzioni buone più `lettura-rt=on`: riuscita, nessun panic.
    - Il PS `1e598fc4` ora legge il render target e fa il blend da sé, quindi non copre più lo sfondo.
    - Torna in cima il quadrato bianco (scrittore n.1, 96%): 99% acceso, 100 colori, fff=97%.
  - i disegni con le posizioni calcolate dal VS (testo e icone), per cui serve l'interprete EU di F13;
  - `texture-colore` è da non usare.

**F11 (24/12): prove sulla copia completa di `d7a1104` con la lista di fiducia accesa.** Ramo `prova/f11` `db5aaf1`, da `prova/f6`.
- Presi da `prova/f3`: `chiavetta-intel.sh` e `collezione-anathema.py`, con il loro test.
- `prova-igpu-macos` usa Anathema `d7a1104` per la copia `51586887077`; per le altre copie non cambia niente.
- Nuovo input `lista_pezzi` (sì di base): i CDHash dei pezzi Metal cambiati entrano nella lista della chiavetta con il segno 8 (`diritti-amfi.py --voci`, `collezione-anathema.py aggiungi`, `HML_LISTA_VOCI`). Poi `diritti-amfi.py --giudice` controlla che nessuno venga rifiutato.
  - È un rilassamento della sicurezza, solo per le prove.
- **`51663455194`, cfl, `metal=no`, 25 min: riuscita.**
  - La lista di 5.115 programmi è intera nella collezione nuova; al caricatore «checksum ok».
  - La collezione nuova contiene tutti gli 82 kext della copia.
  - AnathemaAMFI attivo; nessun rifiuto, nessun panic.
  - Schermo Intel al 100% dopo circa 11 min.
- **`51663470721`, skl/HD 530, `si-iop`, `adattatore=driver`, 30 min: riuscita.**
  - 6 pezzi Metal aggiunti alla lista (5.121 voci), tutti «in lista» per il giudice.
  - CompositorMetal; 16.960 command buffer a 1.350 s con 0 errori; 56 pipeline riuscite.
  - Nessun panic, nessun crash, nessun programma rifiutato.
  - L'adattatore caricato dal driver funziona anche con WindowServer di piattaforma, quindi `--inserisci` non serve più.
- Aperti:
  - gli artifact dei registri non si scaricano da qui;
  - nessuna prova senza le 6 voci (`lista_pezzi=no`);
  - nessuna prova oltre i 30 min.
- Per spostare `ANATHEMA_REV` restano:
  - unire F1, F3 e F11;
  - portare nella live `HML_ADATTATORE_NEL_DRIVER=1` senza `--inserisci`;
  - decidere sulla lista dei pezzi;
  - il sì del proprietario e il parere di B.

**F7 (24/12): la HD 530 con Metal compone la scrivania come il NUC8.**
- Ramo `prova/f7`, uguale a `prova/f6`: nessun file cambiato.
- Due prove `prova-igpu-macos`: skl, Anathema 0.1.0 (`copia_da=51178794578`), 40 min, macchina AMD.
- `51638919697`, `metal=live` (la strada della chiavetta):
  - 27.335 command buffer mandati e finiti in 2190 s, 0 errori;
  - 55 pipeline di disegno riuscite, 0 fallite;
  - WindowServer resta lo stesso processo per tutta la prova; nessun programma in crash;
  - fix40 tolta;
  - monitor HDMI 1920x1080 sull'uscita B.
- `51651022935`, `metal=si-iop`: «compositore scelto: CompositorMetal» su tutti e due gli schermi; 22.121 command buffer, 0 errori.
- I numeri sono uguali a quelli del NUC8 (`51541049159`: 14.043 in 1220 s), allo stesso ritmo.
- Il panic «EL[0]» dei 24,5 min non c'è in nessuna delle due prove, che arrivano a 40 min (vedi F8).
- Lo schermo resta allo 0%, come sempre con Metal: la scheda finta non disegna il 3D.
- Con il sì del proprietario, `METAL_TESTED["1912"] = "desktop"` è sul ramo `guida/metal-intel` (`6616ffe`, 597 test OK); prima era solo una proposta: in `hwprobe/igpu.py` del ramo `guida/metal-intel`, aggiornando anche l'attesa in `tests/test_hwprobe_igpu.py:284`. La frase della guida per «desktop» va già bene.
- Manca la prova sul PC vero (PC di un amico: i5-6600 con HD 530 e monitor HDMI).

**F10 (24/12): disegno 3D di prova nel simulatore, ramo `prova/f10` (da `prova/f6`, non unito).**
- Opzione `disegno-3d=on` (`hml-igd-3d.h`), spenta di base. Va usata con `blitter=on` di F9 (`hml-igd-inv.h`, copiato da `ba112e0`): senza il blitter le texture restano vuote.
- Non esegue gli shader:
  - segue lo stato 3D di Gen9 e, a ogni 3DPRIMITIVE, disegna sul render target vero;
  - dello shader dei pixel legge solo i SEND (render target, texture, sampler, buffer);
  - prende le posizioni da Core Animation, in punti, con la matrice cercata nelle costanti del VS;
  - riempie con il punto più vicino e il blend del BLEND_STATE.
- La composizione usa 17 VS e 55 PS diversi, e circa 13.000 primitive al minuto.
- Run cfl, `si-iop`, copia `51178794578`, 25 min: `51641165498`, `51650919791`, `51652912046`, `51661519404`.
  - Lo schermo passa dallo 0% al 98-99% di punti accesi, senza panic, con circa il 2% di processore in più.
  - Però ci sono solo 13 colori: un'immagine è bianca all'88%, l'altra rosso-arancio al 98%. La scrivania vera non si vede ancora.
- Quinta run `51670071224`, lanciata da F (la `51670052907` era una macchina Intel), con `disegno-3d=on,blitter=on` e la correzione `9811563`: riuscita, nessun panic.
  - Il rosso-arancio è sparito.
  - Un'immagine è bianca al 97% (24 colori), l'altra è nera al 98-99% (15 colori).
  - A 1.440 s: 487.306 3DPRIMITIVE, 250.591 disegnati (175.211 con texture), 63.681 colori da shader complessi saltati, nessun disegno saltato per tempo; 1.037 blit eseguiti.
  - Quindi il bianco non viene dagli shader di effetti: viene da disegni con texture o con il colore dei vertici. La scrivania vera non si vede ancora.
- Restano:
  - capire da dove viene il rosso-arancio (formato BGRA o RGBA, campionamento in tile Y, shader dello sfondo con 7 campionature);
  - le campionature multiple e il filtro lineare;
  - un interprete EU (circa 3.000-4.000 righe), se servono gli effetti.

**F9 (24/12): cosa arriva ai motori con Metal, e blitter vero nel simulatore.** Ramo `prova/f9` `a72a6b7`, da `prova/f6` con `hml-igd.c` di `prova/a29`; nota in `tools/simulatore-igpu/note/f9-inventario.md`.
- Con `CompositorMetal` la scrivania passa tutta dal 3D:
  - le 4 immagini del piano dello schermo (X-tiled, 1920x1080) sono il render target `BT[0]` dei `3DPRIMITIVE` di rcs (circa 770.000 in 30 min);
  - nessun blit scrive sullo schermo;
  - la composizione non usa lavori di calcolo.
- Il blitter fa solo `XY_FAST_COPY_BLT` (circa 2.700 in 30 min): carica le IOSurface lineari in texture Y-tiled, che i disegni leggono come `BT[1]`. Solo il 5% dei punti copiati non è nero.
- Opzioni nuove, spente di base, passate con l'input `simulatore`:
  - `inventario=on`: righe «inv», solo numeri e impronte;
  - `blitter=on`: SRC, FAST e COLOR blit eseguiti davvero, con tiling lineare, X e Y.
- Run (cfl, tranne dove indicato):
  - `51640447938` (solo inventario) e `51640465010` (con il blitter): schermo allo 0%;
  - `51651893938`, insieme al `disegno-3d=on` di F10: 97-98%;
  - `51661817706`, skl/HD 530, come sopra: 98-99%, con 3-27 colori.
- Tutte riuscite: `CompositorMetal`, nessun panic, 0 errori Metal.
- Da fare: unire blitter e disegno 3D in un ramo solo (`prova/f10` li ha già tutti e due).

**F8 (24/12): il panic «EL[0] was invalidated» a 24,5 min era del simulatore, ora provato anche sulla HD 530.**
- Nelle run `51204597941` e `51272149153` il simulatore saltava `MI_REPORT_HEAD` («MI 03800000 (saltato)»).
- Dopo un giro dell'anello (32 KB, circa 8800 comandi su rcs) il driver credeva fermo il motore e lo riavviava con `GDRST`.
- Il simulatore vecchio non svuotava la coda e non faceva ripartire il CSB, così il driver andava in panic.
- Il tempo è sempre lo stesso perché con `metal=diagnosi` il lavoro arriva a un ritmo fisso.
- Dove il simulatore scriveva «troppi comandi», rcs si fermava e l'anello non faceva mai un giro: per questo lì il panic non c'era.
- Le correzioni sono di D: `ae7d2db` e `acf8029`. Sono sui rami `prova/schermo-metal`, `prova/f6` e successivi, **non ancora su `main`**.
- Ramo `prova/f8`: opzioni spente di base `gt-senza-report-head`, `gt-vecchio-riavvio` e `gt-conti`, più l'input `simulatore` in `prova-igpu-macos`.
- Run `skl`, `diagnosi`, copia 0.1.0, 36 min:
  - `51639352526`, simulatore attuale: nessun panic e 0 riavvii;
  - `51639417865`, senza `MI_REPORT_HEAD`: rcs riavviato a 1430 s, appena l'anello fa un giro, e il driver va avanti;
  - `51650846114`, simulatore vecchio per intero: panic «EL[0]» subito dopo il `GDRST`, nello stesso punto del driver delle run vecchie.
- **Sul PC vero con la HD 530 questo panic non deve venire**, perché la scheda vera esegue `MI_REPORT_HEAD`.
- Da fare, se D è d'accordo: portare in `main` l'`hml-igd.c` con `ae7d2db` e `acf8029`. Fino ad allora le prove lanciate da `main` lunghe più di circa 20 min possono dare questo panic falso.

**F12 e F13 insieme (25/12, lettura di F).** Con il disegno semplificato completo (F12) e con gli shader veri (F13) lo schermo esce bianco al 97%, scritto dal quadrato bianco di WindowServer.
- Due strade diverse danno lo stesso risultato. È probabile che lo schermo di macOS sia davvero quasi tutto bianco (per esempio una finestra chiara a tutto schermo come l'Assistente Configurazione), e non un errore del simulatore.
- Per esserne sicuri bisogna guardare l'immagine, ma solo dentro un artifact `PERSONALE-cifrato-`.
- Prossimi passi possibili:
  - unire `copia-immagini` e `yuv` di F12 con `eu=on` di F13;
  - salvare l'immagine dello schermo, cifrata.

**Doppioni da sistemare quando si unisce** (tre rami hanno corretto la stessa cosa):
- la lista in `chiavetta-intel.sh` è corretta in F2, in F3 e in A28 (`3df7d66`, `78086fe`): conviene partire da `prova/f3`
  (ha anche la regola dei kext e i test) e prendere da F2 `lista-fiducia.py` e il controllo della coppia caricatore/versione;
- `root27` fino al passo 81 in `costruisci-in-alpine.sh` è fatto sia in F1 sia in F2: tenere quello di F1, che è con
  `DELETE_SRC_ROOT`.

**Per spostare `ANATHEMA_REV`:**
1. **Solo 0.1.2:** una copia completa dal ramo `anathema/main-d7a1104` con `versione=a8b20fb...`, poi le solite prove nel
   simulatore.
2. **`main` `d7a1104`:**
   1. unire F1, F3 e F2 come detto sopra;
   2. una copia completa con `d7a1104` (5 ore, da decidere con il proprietario), guardando lo spazio al passo 81;
   3. sulla copia, `prova-igpu-macos` con `prova/f3`: deve uscire la lista intera e non «does not take over»;
   4. Metal con `HML_ADATTATORE_NEL_DRIVER=1` senza `--inserisci`;
   5. i risultati di A28 (`51555422002`, `51555434589`).
3. Poi il sì del proprietario e il parere di B, e il cambio tutto insieme come in § 3.5.

#### G: hardware e installatore con l'Anathema nuovo (sessione G, agenti G1-G5, 24/12)

Tutto a tavolino sul repository di Anathema (licenza MIT, come la nostra), più una prova in QEMU (G2). File in
`tools/ricerca-anathema-nuovo/gN/RISULTATI.md` (G1-G5), workflow `prova-anathema-nuovo-g2.yml`, rami `prova/g1`-`prova/g5`.
Nessun file di Apple pubblicato, `ANATHEMA_REV` e `patches/` non toccati, la live non toccata (solo proposte per C).

**Il punto principale:** fra l'installer 0.1.0 (`8083935`) e la 0.1.2 (`a8b20fb`) **non cambia nulla dell'hardware** (input, audio,
Wi-Fi, Ethernet, TSC) né dei passi che usiamo (`70-stick-portable.sh`, 81, 82, nomi dei risultati, `cpus=1`). Tutte le novità per i
PC veri stanno **solo nel `main` `d7a1104`**.

**Cosa porta di utile:**
- **G1, TSC** (`7d2d31f9`, `ab61f5b9`, solo nel caricatore `anathema-xboot`, solo nel `main`): (1) ogni processore allinea il suo
  contatore a quello di avvio (`anxtsc=0` la spegne): con il nostro `cpus=1` il panic per tempo non monotono **non può succedere**;
  l'unico caso visto è un portatile AMD. (2) La velocità del TSC misurata col timer ACPI PM invece che con l'attesa del firmware:
  **ci riguarda già oggi** anche con `cpus=1` (su un Lenovo l'orologio andava lento dello 0,2 %, 7 s all'ora); sui nostri PC mai misurato.
  Anathema tiene `cpus=1` anche per il blocco «IPI timeout» in QEMU, che questa correzione non risolve.
- **G2, tastiera e touchpad** (solo nel `main`): PS/2, I2C HID e AMD GPIO entrano di base con `M27_KEXT_LINUX=1` (`c71f7212`,
  `M27_INPUT=0` li toglie); AnathemaI2CHID prende anche i controller I2C in modo ACPI `INT3442`-`INT3447` (`0712a000`, il buco di
  E5), sveglia LPSS da D3, lascia stare i controller senza `PNP0C50` (così l'I2C4 delle fotocamere del 5285), legge a tempo se
  l'interrupt non va (`ccc57681`). PS/2 parte solo se ACPI ha un nodo PS/2. `M27_LAPTOP=1` serve ormai solo per batteria e coperchio (E6).
  **Run `51556351593` riuscita** (driver del `main` dentro la copia beta1 `50842167900`, senza `M27_LAPTOP`, QEMU con due ritocchi):
  touchpad I2C funzionante in PCI, in modo ACPI `INT3442` e con un `GpioInt` su un `INT344B` senza driver («polled», letto ogni 8 ms,
  il caso probabile del Latitude); nessun panic, solo il noto `mds`. La lettura finale dei contatori non è arrivata (servizio troppo
  lungo, corretto, non rilanciato). **VoodooI2C e `HMLAcpiPath` di E5 non servono più** (VoodooI2C non conosce nemmeno gli `INT344x`
  in modo ACPI). Mancano ancora un driver GPIO Intel `INT344B` e i tasti del tablet `INT33D5`/`INT33D6`.
- **G3, audio, Wi-Fi, Ethernet:** AnathemaHDA `bf5fa5f6` cambia **solo i nomi** (Internal Speakers, Microphone). La correzione del
  coefficiente 0x10 bit 9 dell'ALC225 manca anche nel `main`: il rischio degli altoparlanti muti di E4 resta, come HDMI e sospensione.
  Il loro `test/run.sh` non legge il file di `raccogli.sh` (due codec di fila): `g3/prova-codec.sh` lo divide e salta l'HDMI.
  AnathemaWiFi: ID invariati fino al `main`, **la 8265 (8086:24FD) non c'è**: E1 resta con itlwm, mai insieme a `M27_WIFI` o
  `M27_NET_3P`. Ethernet: AnathemaEM invariato, copre la I219-V del NUC8 (15BE/15BC). Nel `main` AnathemaRGE parte da solo con
  `M27_NET=1`, prende anche la Killer E3000 e scarica il microcode Realtek durante la costruzione.
- **G4, installatore 0.1.1/0.1.2:** quasi tutto è nell'installatore grafico, nel loro menu di avvio e nello scrittore di chiavette, che
  non usiamo. Con la 0.1.2 ci arriverebbero solo: panic del caricatore scritto in `\anathema\boot.log` con ritorno al firmware, voci a
  zero della XSDT saltate, salvaschermo e sfondo per i nuovi account. Le patch 03, 04 e `anathema-media-x86.patch` si applicano senza
  modifiche a `791efbf` e `a8b20fb` (`git apply --check`), il `Cargo.lock` di m27src è identico: spostarsi è facile, ma la copia
  personale va rifatta. Sul `main` la 04 non serve più (risolta da loro).
- **G5, hwprobe:** `anathema-compat.json` è identica byte per byte in tutte le versioni e in rete: niente da aggiornare. Anathema ha
  una seconda tabella (`crates/anathema-core/data/compat.json`) che dice «supported» per i modelli 6/142 e 6/94 (i nostri tre PC) e
  «unsupported» per gli Intel che il kernel di 27 non conosce; la loro sonda raccoglie l'USB completo con `bcdDevice`, le intestazioni
  ACPI e scrive un formato (`# anathema hwprobe 1`) che il loro `anathema-drvcov` legge. Il codice 8S di Lenovo (`4ba3b971`) da noi
  tocca solo i nomi USB di Bluetooth e rete.

**Cosa va cambiato da noi (proposte, non fatte):**
1. **Riservatezza, per primo (C):** «Salva il rapporto» (`hmlsys.copy_report_to_stick` con `hwprobe/report.py::write_report`) copia
   sulla chiavetta **`acpi/MSDM.aml` (la chiave di Windows in chiaro)** e `dmi/DMI.bin` grezzo (seriale, UUID); la nota avvisa solo
   del secondo. Vale su `main` e su `prossima-versione` (controllato). Bozza di correzione con test in
   `tools/ricerca-anathema-nuovo/g5/proposta-hwprobe.patch` (595 test OK, 22 saltati). **Fatto su `prossima-versione`** (chiesto dal
   proprietario): `0250346` toglie MSDM, SLIC e DMI.bin; `2da9710` aggiunge il resto della patch: niente MSDM, DMI ripulito, `util.clean_label`,
   e in più USB con `bcdDevice`, stato dei collegamenti PCIe (`dll_link_active`), intestazioni ACPI, rfkill, `mem_sleep`, clocksource e
   bit del TSC, I2C, HID, codec interi, alimentatori, `anathema-hwprobe.txt` (non ancora provato con drvcov).
2. **Voce di avvio (C, `hmlanathema.py`/passo di scrittura):** il nostro `efibootmgr -c` mette «macOS 27 (Anathema)» in testa
   all'ordine: con Windows su un altro disco il PC parte sempre con macOS, e ogni reinstallazione aggiunge una voce. Proposta (codice in
   `g4/RISULTATI.md` § 3.1): in fondo all'ordine con BootNext se c'è un altro sistema, togliere le nostre voci vecchie, numero libero.
3. **Dischi con settori da 4096 byte (C):** oggi non controllati, il disco verrebbe cancellato per niente. Rifiuto in `install_targets`
   (`logical_block_size`) e `blockdev --getss` prima di scrivere.
4. **Due dischi con la stessa copia (C):** «Installa su un altro disco» crea copie esatte e il caricatore (`check_copies`, già nella 0.1.0)
   si ferma: testo di avviso in `g4/RISULTATI.md`. Altri testi proposti in `guide.py` (italiano e inglese): batteria, tastiera e mouse
   USB sui portatili (sul Latitude la cover è USB, touchpad e touchscreen I2C no: serve un hub), tasto del menu di avvio (F12 su Dell),
   salvaschermo; `docs/limitazioni.md` dice ancora che non si installa sul disco interno.
5. **Interruttori (C/B, `costruisci-in-alpine.sh`, `chiavetta-intel.sh`):** restando su beta1/0.1.x, `HML_PORTATILE=1` → `M27_LAPTOP=1`
   (input I2C, batteria) e `HML_AUDIO=1` → `M27_HDA=1`; con il `main`, `HML_INPUT=0` → `M27_INPUT=0` per sicurezza e `M27_NET_RGE=0`
   se non c'è una Realtek 2,5 Gbit. Il commento di `chiavetta-intel.sh` dice AnathemaGbE, il driver è AnathemaEM.
6. **Per B/F:** strada di mezzo senza spostare tutto al `main`: prendere solo i quattro percorsi dei kext d'input (come nella run di G2;
   il passo 70 della `8083935` ha le stesse righe) e, se l'orologio risulta lento, una patch `05-xboot-tsc-pm.patch` (36 righe, da
   adattare a mano). `M27_CPUS=0` solo dopo la correzione dei contatori e una prova con più processori sul PC vero.
7. **hwprobe:** usare la tabella `compat.json` di Anathema per dire «supportato» ai nostri PC e «si ferma all'avvio» agli Intel di
   12ª-14ª generazione (oggi «non nel database» / «non ancora provato»); con l'avviso MIT accanto.

**Cosa resta da provare sul PC vero:**
- orologio (G1): dalla live `dmesg | grep -i -E 'tsc|clocksource'` («Refined TSC»), flag `constant_tsc nonstop_tsc tsc_adjust`; sotto
  macOS `sysctl machdep.tsc.frequency` e `sntp` a un'ora di distanza; `boot.log` della chiavetta (`g1/RISULTATI.md` § 5);
- input (G2): dal DSDT se i controller I2C sono in PCI o in modo ACPI, `Memory32Fixed` nel `_CRS`, `GpioInt`, nodo `PNP0303`; sotto
  macOS `ioreg -l -w0 | grep -E 'Anathema(PS2|I2CHID|AMDGPIO) state'`;
- audio (G3): `g3/prova-codec.sh latitude-dati-*/sys/audio-codec.txt CLONE_ANATHEMA d7a1104` con il codec vero, poi altoparlanti e
  cuffie sotto macOS (se le cuffie suonano e gli altoparlanti no, serve la correzione del coefficiente 0x10);
- NUC8: `lspci -nn` per l'ID della I219 (15BE o 15BC);
- installazione (G4): `efibootmgr -v` prima, dopo la scrittura e dopo il primo avvio di macOS; `cat /sys/block/*/queue/logical_block_size`.

#### H: audio sul PC di un amico (25/12, sessione H, agenti H1-H4; finito, niente unito)

**H8 (30/12): audio HDMI spegnibile sul NUC8 BE — pronto ma non unito, riserva; decisione del proprietario: audio HDMI
acceso.** Il crash del NUC8 BE è grafico, non audio: WindowServer salta a una funzione NULL in QuartzCore
`CA::OGL::prepare_one_filter`, un posto vuoto nella vtable di un oggetto legato al display, nel ramo del filtro della matrice
di colore (F41). Quindi `prova/h8` non entra nella 1.14 e l'audio HDMI non si spegne di base da nessuna parte. Anche
l'interruttore di F36e è fermo. Ramo **`prova/h8` `46fa8390`** (da `prossima-versione` `b042a6b0`), lasciato com'è. Quello
che segue è il lavoro fatto, da riprendere solo se servisse.
- **IOAudioHDA:** `tools/ricerca-igpu/ioaudiohda-senza-hdmi.patch` (GPL-3.0, solo righe aggiunte). Con l'argomento di avvio
  `-iahdanohdmi`:
  - nessuna uscita HDMI/DisplayPort (`IOAudioHDAHDMI` = «off by -iahdanohdmi»);
  - il codec audio della grafica non si tocca;
  - nessuna attesa del driver dello schermo.
  Restano le prese del Realtek; senza l'argomento non cambia niente. `ioaudiohda-compila.sh` la applica dopo le altre tre, e
  la ISO la copia. Il «segno» dei caricatori cambia (glob `ioaudiohda-*.patch`), quindi i caricatori pronti di prima vanno
  rifatti.
- **Chiavetta:** in `costruisci-in-alpine.sh`, fase `intel`, `HML_AUDIO_HDMI=0` con `HML_AUDIO=ioaudiohda` aggiunge
  `-iahdanohdmi` a `\anathema\xargs.txt` del caricatore, anche preso dal corredo (passo `intel-audio-hdmi`), e scrive
  `audio_hdmi=0` in `intel.txt`. `HML_AUDIO_HDMI=1` lo toglie; vuoto = come prima.
- **Live:** `hwprobe/igpu.py` dà `audio_hdmi: False` ai NUC8 BE (`CFL_NUC`: 3EA5 e 3EA9, tutti con l'LSPCON; costante
  `LSPCON_AUDIO_HDMI = False`, da rimettere a True quando il crash è capito). `_start_intel()` passa allora `HML_AUDIO_HDMI=0`.
  La guida lo dice nella riga dell'audio («l'audio del monitor (HDMI) su questo computer resta spento»).
- **Installatore grafico di F36:** non toccato. A F ho scritto cosa serve: basta mettere `plan["audio_hdmi"]` True/False
  secondo l'interruttore prima di `start_intel`, e leggere `audio_hdmi=0` da `intel.txt`.
- **Test:** `tests/test_audio_senza_hdmi.py` (patch, ordine, ISO, riga degli argomenti, scelta solo per i NUC8 BE) e un caso
  in `test_hmlanathema`. Suite intera: 1087 test, 38 saltati, **1 errore che c'è anche su `prossima-versione`**
  (`test_hmlassist ... test_killed_from_outside_keeps_the_reason`: in un contenitore root senza cgroup2 `prepara_gruppo` prova
  `mount` con il `Popen` finto del test). La suite intera ormai dura circa 12 minuti.
- **Simulatore:** run `52809300948`, ramo `prova/h8-sim` `ff18a7db` (da `prova/f28b` più la patch; solo per la prova): cfl,
  copia `51586887077`, `audio=ioaudiohda-realtek` con l'ALC233, `argomenti=-iahdanohdmi`. IOAudioHDA vede i codec #0
  (ALC233) e #2 (8086:280b), scrive «HDMI / DisplayPort audio off by -iahdanohdmi» e «no wait: HDMI off». Core Audio ha
  solo «Headphones» (predefinita) e «Internal Microphone»: il tono arriva alle cuffie, al monitor 0 campioni anche con il
  monitor presente sul codec. Nessun panic.
- **Per l'amico, subito:** l'argomento da solo non basta, perché l'IOAudioHDA già installato non lo conosce e lo ignora. Serve
  il kext nuovo nel caricatore, quindi «Driver Intel» con una live che ha questo ramo (1.14). Il corredo di prima non vale
  più, quindi servono Internet e le licenze. Poi si rimette il caricatore sul disco. Oggi, senza aspettare: dalla live
  `sed 's/$/ -iahdaoff/' /mnt/esp/anathema/xargs.txt | sudo tee /mnt/esp/anathema/xargs-try.txt` per una sola partenza
  senza IOAudioHDA (la prova di A). Per tenerlo, la stessa riga su `xargs.txt`, ma così resta senza audio anche alle cuffie.
  Oppure, finché non arriva la 1.14, non aprire il pannello Suono: il volume dalla barra dei menu va.


**Conferma sul PC vero (28/12, dal proprietario):** con la chiavetta completa (IOAudioHDA con le patch di A25 e H3, scelto da solo
dalla guida) sul PC di un amico (Z270, ALC887, HD 530 in HDMI) l'audio funziona, insieme a Metal 3, rete Realtek e 4 core. Non
sappiamo ancora su quali uscite (prese dietro, frontale, casse del monitor). Se qualcuno trova muto: l'uscita predefinita è «HDMI»
(`ioaudiohda-hdmi-prima.patch`), da cambiare in Impostazioni → Suono; poi `ioreg -w0 -r -l -c IOAudioHDAController`. Per
l'ALC887 resta il bit 10 del coefficiente 0x0a (PLL), che IOAudioHDA non spegne: una riga in `ioaudiohda-realtek-coef.patch`,
solo se servisse.

**Prima prova su un PC vero: macOS 27 parte (27/12, PC di un amico, foto del proprietario non pubblicata).** «Informazioni» di macOS: macOS 27.3, grafica «Intel HD Graphics KBL CRB 1536 MB» (il driver KBL ha preso la HD 530), 39,82 GB di memoria, monitor 27" 1920x1080 riconosciuto per nome sull'uscita della scheda madre. Installato con la scelta «con Metal» secondo il proprietario. **Informazioni di sistema → Grafica/Monitor (letto da una foto del proprietario, non pubblicata):** «Intel HD Graphics KBL CRB», Device ID 0x5912 (come la live la presenta), Revision 0x0006, VRAM dinamica 1536 MB, **Metal Support: Metal 3**, monitor principale 1920x1080 a **75 Hz**, colore a 30 bit (ARGB2101010), online. Quindi il dispositivo Metal nasce sulla HD 530 vera. **Da confermare ancora:** che WindowServer componga con Metal (`log show` di WindowServer), quale chiavetta (completa di D o A39), rete, audio, `sysctl hw.ncpu hw.activecpu`, `boot.log`.

**Dati veri del PC di un amico (26/12, rapporto della live, letto da A):** chipset **Z270 (serie 200)**, non serie 100: il controller HDA è quindi probabilmente 8086:a2f0 e l'xHCI 8086:a2af (le prove nel simulatore usavano a170 e a12f); codec **Realtek ALC887 (ALC887-VD)**; rete **Realtek RTL8111/8168 10ec:8168**, non Intel: serve `M27_NET=1 M27_NET_RE=1`, la chiavetta completa di D ha solo la rete Intel, quindi sotto macOS 27 oggi niente rete; nessun Wi-Fi; un solo disco interno, SSD SATA da 120 GB; 40 GB di RAM; UEFI, Secure Boot e CFG Lock spenti. Da confermare con `lspci -nn` gli ID del controller audio e USB.

Il PC: fisso con i5-6600, grafica HD 530 (`skl`, HDMI diretta), chipset serie 100, controller HDA probabilmente 8086:a170, codec
Realtek ancora sconosciuto, monitor in HDMI. Sul controller ci sono due codec: il Realtek (indirizzo 0) e l'HDMI Intel (8086:2809,
indirizzo 2). Un solo driver prende il controller. **In breve:** nel simulatore funzionano tutte e due le strade.
**IOAudioHDA corretto** fa insieme le prese della scheda madre e l'HDMI. **AnathemaHDA** fa solo l'analogico, salta il codec HDMI e
con l'ALC892/897 ha bisogno di una correzione nostra. Dal PC vero serve sapere il codec: per leggerlo c'è un comando nuovo nella live.
**Attenzione:** la chiavetta completa che il PC di un amico ha già (D, copia `51178794578`) **non ha nessun audio**; va rifatta con
l'opzione audio.

- **H1, dati del codec dalla live** (ramo `prova/h1` `05c82b0`, da `prossima-versione`; si unisce senza conflitti a
  `guida/metal-intel` e `guida/wifi-itlwm`):
  - nuovo comando `hml-audio-info` e voce del menu F9 «Dati audio di questo PC sulla chiavetta (senza dati personali)»;
  - scrive `hackmate-audio.txt` nella stessa cartella di «Salva il rapporto» (`HackMate-Live-Rapporto`). Dentro ci sono:
    - produttore e modello della scheda madre;
    - `lspci` di audio e grafica, con il sottosistema;
    - `/proc/asound/cards` e `pcm`;
    - tutti i `codec#*` e gli `eld#*`;
    - `vendor_id`, `subsystem_id` e pin config da `/sys/class/sound/hwC*D*`;
    - `dmesg` filtrato;
  - un filtro toglie MAC, UUID, IPv4, seriali, il codice 8S di Lenovo e il nome del computer;
  - test: `tests/test_hmlaudioinfo.py` e 2 test nuovi in `test_guide.py`, la suite passa;
  - istruzioni per il proprietario in `tools/ricerca-audio/h1/ISTRUZIONI.md`, anche per una live vecchia (righe da incollare nel
    terminale). Nella live manca `alsa-utils` (niente `aplay -l`): il file usa `/proc/asound/pcm`.
- **H2, AnathemaHDA con i Realtek da fisso** (ramo `prova/h2` `c248079`, da `prova/a25`; tabella in
  `tools/ricerca-audio/h2/RISULTATI.md`). Linux confrontato con AnathemaHDA (9a5310c e d7a1104 sono uguali qui):
  - ALC1150/1220/S1200A: va bene (coefficiente 7 bit 1, AnathemaHDA lo fa già);
  - **ALC892/897: coefficiente 7 bit 5 non spento → muto** se il BIOS lo lascia acceso;
  - ALC662 (0x30)/891 (coefficiente 4 bit 10), 888-VC/VD, ALC887 (PLL): rischio basso;
  - ALC283: codec da portatile, rischio sulle cuffie, fuori da questa correzione;
  - correzione `tools/ricerca-audio/h2/anathemahda-realtek-fisso.patch` (MIT, provenienza in testa): `eapdToVerb()` diventa una
    tabella con i bit di Linux. Si applica a 9a5310c e d7a1104. Nelle prove si accende con `audio=anathemahda-patch`
    (`HML_HDA_PATCH` in `chiavetta-intel.sh` del ramo);
  - simulatore: codec finto nuovo `hml-hda-realtek` (`tools/simulatore-igpu/hml-hda-realtek.c`, spento se non lo si mette):
    - modelli alc887/892/897/662/1150/1220 con le prese di una H110/Z170;
    - opzioni `muto-coef7=on`, `prese=14:1b` (due punti, non la virgola), `uscita=`, `vendor-id=`;
    - righe «SUONO: pin …» o «AUDIO MUTO: motivo»;
    - sta all'indirizzo 0 di `hml-hda-a170`, accanto al codec HDMI finto;
  - con Linux 7.3 in locale l'ALC892 accanto all'HDMI Intel suona alla presa verde, anche con `muto-coef7=on`, perché Linux spegne
    il bit; tutti gli altri modelli sono riconosciuti.

  | Run | Prova (skl, copia `51178794578`) | Esito |
  | --- | --- | --- |
  | `51773673116` | AnathemaHDA, ALC892 `muto-coef7=on`, senza correzione | «codec 0: Realtek ALC892», 4 uscite di linea + cuffie + 3 ingressi + S/PDIF in Core Audio; codec HDMI saltato; **presa verde muta** |
  | `51777002867` (rilancio `51777040654`) | come sopra, con la correzione | «coefficient 7 was 0020: EAPD given back»: **tono di 1000 Hz** alla presa verde |
  | `51780070842` | annullata (virgola nelle prese) | — |
  | `51780212794` | ALC897 con le cuffie infilate, senza correzione | «Output Source: Headphones», tono alle cuffie |

  Nessun panic. Qualche buco nel tono dal secondo giro in poi: è il simulatore (il codec riceve tutti i campioni).
- **H3, IOAudioHDA sulla strada della chiavetta** (ramo `prova/h3` `f2b21b7`, da `guida/wifi-itlwm`, con i pezzi di `prova/a25` e
  il codec finto di H2; dettagli in `tools/ricerca-audio/h3/RISULTATI.md`):
  - `chiavetta-intel.sh` con `HML_AUDIO`, spento di base. Valori:
    - `ioaudiohda`: IOAudioHDA compilato dal sorgente con le correzioni, più IOAudioFamily. Si compila mentre si costruisce il
      caricatore, con l'SDK e `anathema-kextld` che ci sono già, e il kext non va in nessun artifact pubblico;
    - `1`/`anathemahda`: `M27_HDA=1`;
    - tutti e due insieme: lo script si ferma;
  - fase `corredo` (varianti `_audio-…`), `intel.txt`, `hmlanathema.py` e input `audio` di `chiavetta-completa.yml`, tutti spenti
    di base;
  - correzione nuova `ioaudiohda-hdmi-prima.patch`: le uscite HDMI prendono un flusso prima delle prese analogiche in più (con 4
    flussi e un Realtek a 6 prese l'HDMI restava fuori);
  - `hml-uscita`: programmino nostro per suonare su ogni uscita di Core Audio;
  - lettura di AnathemaHDA: salta solo le funzioni audio di NVIDIA e AMD. Prende quindi l'a170, usa il primo codec analogico e il
    codec HDMI non lo legge: con AnathemaHDA niente HDMI;
  - lettura di IOAudioHDA 2.0.0:
    - legge tutti i codec;
    - fa piedini, EAPD, prese e cuffie davanti;
    - **non tocca i coefficienti Realtek**: stesso rischio dell'ALC892/897 di AnathemaHDA, non ancora corretto lì;
    - un solo microfono;
    - 48 kHz stereo.

  | Run | Prova (skl, copia `51178794578`) | Esito |
  | --- | --- | --- |
  | `51772796086` | `audio=ioaudiohda`, strada della live | compilato nella fase `intel`, «Intel framebuffer after 8 s», uscita «HDMI» predefinita, tono 1000 Hz (buchi di 30 ms come in A25) |
  | `51775280896` | due codec, ALC892 a 6 prese | verde, nera, arancio, cuffie, microfono; **niente HDMI** (4 flussi, `GCAP=0x4401`) |
  | `51782268462` | due codec, ALC887 a 3 prese | Line Out + HDMI + cuffie; tono su verde e HDMI |
  | `51782460425` | ALC892 con `ioaudiohda-hdmi-prima.patch` | Line Out + HDMI + nera + cuffie; **tono su verde e HDMI** |

  Nessun panic. Le macchine Intel `51772710540`, `51772726394`, `51772774742` e `51775253764` sono ripartite da sole.
- **H4, piano e guida** (ramo `prova/h4` `80816f8`, da `guida/wifi-itlwm`; `tools/ricerca-audio/h4/PIANO.md`):
  - `hwprobe/audio.py` propone il driver dal codec letto:
    - solo Realtek → `anathemahda`;
    - Realtek + HDMI Intel con la grafica Intel come schermo → `anathemahda`, con `ioaudiohda` come alternativa;
    - solo HDMI → `ioaudiohda`;
    - la scelta si cambia con la costante `PREFER_HDMI = False`;
  - riga «Audio sotto macOS 27» nel rapporto;
  - nella guida la domanda «Audio (prova, facoltativo)» dopo i driver Intel, con «Niente audio, come finora» per prima;
  - `HML_AUDIO` passato a `chiavetta-intel.sh`; `HML_CORREDO_AUDIO` nella fase `corredo` (vuota di base);
  - test: `tests/test_hwprobe_audio_m27.py`, suite intera 629 OK;
  - piano: prima macOS senza audio, poi AnathemaHDA, poi IOAudioHDA se il monitor ha le casse (`eld_valid 1`). Per tornare
    indietro: spegnere l'audio nel BIOS, oppure rimettere il caricatore senza audio.
- **H5, i rami riuniti** (26/12, chiesto da F per il proprietario; ramo `prova/h5` `fa3da88`, base `prova/h3`, cioè
  `guida/wifi-itlwm`; **non unito**: per `main` e `prossima-versione` servono il sì del proprietario e il parere di B):
  - dentro c'è tutto:
    - `prova/h4`, unito (hwprobe, domanda «Audio» della guida, piano);
    - i tre commit di `prova/h1` (`hml-audio-info`, voce F9, istruzioni);
    - da `prova/h2` il codec Realtek finto con le correzioni (prese separate con i due punti), il passo «Audio analogico» di
      `prova-simulatore-linux.yml`, lo stato di AnathemaHDA nel servizio di prova e `h2/RISULTATI.md`;
    - IOAudioHDA con le due patch (`ioaudiohda-grafica.patch`, `ioaudiohda-hdmi-prima.patch`);
  - **un solo nome per le varianti del corredo**, quello di H3: `..._rete0_audio-ioaudiohda.img.zst` e `_audio-anathemahda`
    (`audio_nome`, che accetta anche `1`), uguale in `costruisci-in-alpine.sh` e `hmlanathema.py`;
  - il corredo con l'audio si fa con l'input `audio` di `chiavetta-completa.yml` (un driver solo, per tutte le varianti);
    `HML_CORREDO_AUDIO` di H4 è tolto, e `PIANO.md` è aggiornato;
  - dalla live `HML_AUDIO` passa solo se scelto: senza audio l'ambiente resta quello di prima;
  - **la correzione dell'ALC892/897** ora è `tools/ricerca-igpu/anathemahda-realtek-fisso.patch`, copiata nella ISO.
    `chiavetta-intel.sh` la mette **di base** con `HML_AUDIO=anathemahda` (`HML_HDA_PATCH=no` per toglierla); se non si
    applica alla versione di Anathema si va avanti senza, con un avviso;
  - nel workflow `codec_analogico` accetta le opzioni del codec finto (per esempio `alc892,muto-coef7=on`);
  - test: **642 OK, 23 saltati** (`python3 -m unittest discover -s tests`); corretti `test_hwprobe_igpu` (file della ISO) e
    `test_hmlanathema` (nomi del corredo, `HML_AUDIO` solo se scelto).

  | Run | Prova (skl, copia `51178794578`, `strada=live`) | Esito |
  | --- | --- | --- |
  | `51942896577` | `audio=ioaudiohda` | IOAudioHDA compilato nella fase `intel` e messo nella collezione; «Intel framebuffer after 9 s»; uscita «HDMI» predefinita in Core Audio; il codec finto riceve tutto il tono (5-6 s, picco 16000) a 1000 Hz; all'uscita di QEMU buchi come in A25 (simulatore); nessun panic |
  | `51942965432` (dopo `51942933920` e `51942949467`, Intel) | `audio=anathemahda-realtek`, `alc892,muto-coef7=on` | correzione messa di base: «coefficient 7 was 0020: EAPD given back»; «Built-in Output» (Line Out) e «S/PDIF Output»; codec HDMI saltato; **primo tono alla presa verde intero (3,0 s, 1000 Hz)**, poi qualche buco del simulatore; nessun panic |

- **H6, core e audio insieme** (26/12, chiesto dal proprietario; ramo `prova/h6` `24ba300`, da `prova/h5`; **non unito**):
  - dentro:
    - l'audio di `prova/h5`;
    - i due commit di A38: `HML_CPUS` in `costruisci-in-alpine.sh` e `hmlanathema.py`, pulsante «Processori» nella guida,
      riga nel rapporto hardware;
    - di A36: `HML_CPUS` in `chiavetta-intel.sh`, servizio `cpu.sh`, e nel workflow l'input `cpu` (`-smp`), il controllo
      di `xargs.txt` e la sezione «più processori» del rapporto. Le parti del workflow sono riportate a mano, perché il ramo
      di A36 veniva da `prova/f11` con molte cose in più (lista di fiducia, AMFI);
    - gli appunti di A35 e `raccogli-cpu.sh` di A37;
    - `tools/ricerca-audio/h6/LEGGIMI.md`, con l'ordine della prova sul PC di un amico;
  - **un solo modo di scrivere `HML_CPUS`:** anche `chiavetta-intel.sh` ora accetta `1`, `tutti` o un numero, come la live
    (`1` = come sempre, `tutti` = `0` = nessun `cpus=`);
  - il workflow passa `HML_CPUS` alla chiavetta in tutte e due le strade;
  - niente è acceso di base: `cpu_default()` della live dice ancora `1`;
  - test: **679 OK, 24 saltati**.

  | Run | Prova (skl, copia `51178794578`, `metal=live`, `cpu=4`, 35 min) | Esito |
  | --- | --- | --- |
  | `51953665151` | `audio=ioaudiohda-realtek`, ALC892 | nessun `cpus=` in `xargs.txt`, `hw.activecpu` 4; finestra di accesso a 155 s; CompositorMetal fino a 1980 s (6.625 command buffer, 0 errori); IOAudioHDA trova la grafica dopo 8 s, uscite «Line Out (Green)», «Line Out (Black)», «HDMI»; tono a 1000 Hz arrivato alla presa verde e al monitor HDMI (il codec riceve tutto, buchi del simulatore all'uscita di QEMU); nessun panic, nessun «IPI timeout», nessun crash |
  | `51953687184` (dopo 5 macchine Intel, ripartite da sole) | `audio=anathemahda-realtek`, `alc892,muto-coef7=on` | 4 processori, finestra di accesso a 154 s; CompositorMetal fino a 1980 s (8.027 command buffer, 0 errori); correzione dell'ALC892 messa di base («coefficient 7 was 0020»), «Built-in Output», tre toni da 3,0 s a 1000 Hz alla presa verde (pochi buchi); nessun panic, nessun «IPI timeout», nessun crash |

  Nota: i command buffer a 1980 s sono meno che in A36 senza audio (18-19 mila a 1500 s). La composizione però va avanti
  senza errori: probabilmente pesano il servizio che suona e i 4 processori virtuali su 4 veri. Non misurato a parte.

- **Con i dati veri (Z270, ALC887-VD), letto da H il 26/12, a tavolino:**
  - **controller 8086:a2f0:** AnathemaHDA e IOAudioHDA 2.0.0 si agganciano per classe (`IOPCIClassMatch 0x04030000&0xffff0000`),
    non per ID: prendono qualunque controller HDA, quindi anche l'a2f0. Le impostazioni Intel (TCSEL, niente no-snoop)
    dipendono solo dal fornitore 8086. AnathemaHDA salta solo le schede video NVIDIA e AMD;
  - **codec HDMI della HD 530 (8086:2809):** IOAudioHDA lo conosce (2807-280B, «Haswell to Kaby Lake»);
  - **ALC887-VD:** Linux non gli cambia il coefficiente 7: l'ALC887 non c'è in `alc_fill_eapd_coef`, «-VD» è solo il nome
    per la revisione 0x30. Gli spegne solo il bit 10 del coefficiente 0x0a (PLL, `alc_fix_pll_init`), come la nostra
    correzione per AnathemaHDA. IOAudioHDA non lo fa: rischio basso;
  - **nel simulatore l'ALC887 a tre prese** con IOAudioHDA e il codec HDMI suona sulla presa verde e sull'HDMI (`51782268462`);
  - **da controllare sul PC:** `lspci -nn` per l'ID vero del controller, poi sotto macOS le uscite e il tono.

- **H7, core nella chiavetta di A39** (26/12, chiesto dal proprietario; ramo `prova/h7` `9db35e0`, da `chiavetta/amico-z270`
  `1171359`; **da unire in quel ramo a cura di A/A39**, H non lo tocca):
  - dentro: i processori come in `prova/h6` (A38 per la live e la guida, A36 per `chiavetta-intel.sh` e le prove), più gli
    appunti di A35-A37;
  - **scelta del proprietario: un core di base più il pulsante.** `cpu_default()` resta `1`. Dalla guida, «Processori» →
    «Prova con tutti i processori» fa una sola partenza con 4 core, che torna da sola a un core se va male; poi «Usa sempre
    tutti i processori»;
  - test: 654 OK. Due test di A39 vogliono `zstd` installato.

  | Run | Prova (skl, copia `51178794578`, `metal=live`, `cpu=4`, 35 min) | Esito |
  | --- | --- | --- |
  | `51963718487` | come il PC di un amico: `chipset=a2f0`, `rete=realtek`, `audio=ioaudiohda-realtek` con l'ALC887 | 4 processori, nessun `cpus=`; AnathemaRE prende la RTL8111H, DHCP con indirizzo (en0); IOAudioHDA sul controller `8086:a2f0` trova la grafica dopo 8 s, uscite «Line Out» e «HDMI», il tono arriva alla presa verde e al monitor; CompositorMetal fino a 2030 s (26.116 command buffer, 0 errori); nessun panic, nessun «IPI timeout», nessun crash |

- **Prima di unire (da fare, non fatto):**
  - H3 e H4 hanno toccato tutti e due `costruisci-in-alpine.sh` e `hmlanathema.py` con nomi diversi per le varianti del corredo
    (`_audio-…` contro `_audioioaudiohda`): va tenuta una sola versione. Proposta: la parte chiavetta e corredo di H3, la guida e
    hwprobe di H4;
  - con la decisione di H3, in H4 `PREFER_HDMI` passa a `True` (IOAudioHDA per tutti e due) se il monitor ha le casse;
  - la correzione del coefficiente 7 va portata anche in IOAudioHDA, se l'ALC892/897 resta muto;
  - `chiavetta-completa.yml` va lanciata con l'audio per rifare la chiavetta del PC di un amico (dopo il sì del proprietario).
- **Dal PC vero:** `hml-audio-info` (o le righe di `ISTRUZIONI.md`) per sapere:
  - il codec Realtek, con Pin Default e coefficiente;
  - se risponde il codec HDMI 0x80862809;
  - la ELD del monitor;
  - i flussi di uscita del controller (GCAP, comando in `h3/RISULTATI.md`).

  Sotto macOS: le righe `AnathemaHDA:` o `ioreg | grep IOAudioHDA`, `system_profiler SPAudioDataType`, `afplay` su ogni uscita, le
  cuffie infilate davanti.

### 3.6 Versione 1.10 (ex ramo `prossima-versione`, unito in `main` il 21/12)

1. **Chiavetta senza etichetta** (commit `da4c7df`), in `config/initramfs-init`:
   - se l'etichetta `HACKMATE_LIVE` non si trova, cerca su `/dev/sd* /dev/sr* /dev/vd* /dev/nvme*n* /dev/mmcblk*`;
   - monta in sola lettura (iso9660/vfat/ext4) su `/run/live/probe` e cerca il file del sistema (`$SQUASH_REL`);
   - nel messaggio d'errore il consiglio è balenaEtcher o Rufus in modalità DD, non Ventoy.

   Nasce dall'errore di un amico: «HACKMATE_LIVE non trovata dopo 45 s», chiavetta fatta con Rufus in modalità ISO
   o con Ventoy.
   - **Provato in QEMU** con il kernel e l'initramfs della ISO e una chiavetta FAT32 etichettata `HACKMATE_LI`: trova
     `/dev/sda` dal contenuto e avvia fino a HackMate.
   - La prova ha scoperto un difetto che c'era anche nel montaggio normale: le FAT non si montavano («IO charset
     ascii not found»). Ora si montano con `iocharset=utf8` (funzione `ro_opts`, commit `ff22e88`).
2. **Kext già nella cache di HackMate** (commit `1f57f7c`):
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
     chroot). Corretto nel commit `9222d3c`: usa il DNS del builder solo per quel passo, più una prova di rete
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

- **Driver Intel nella guida** (22/12, d174d1f, § 3.3): pulsante «Driver Intel» nella schermata di Anathema. Unito anche
  `main` fino a a77d60c.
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

### 3.8 Latitude 5285: hardware oltre la grafica (sessione E, agenti E1-E8, 23/12)

Il PC di un amico (Dell Latitude 5285 2-in-1, § 4) sotto macOS 27 con Anathema beta1 (`9a5310c`), tutto tranne la
grafica (che segue D). Ogni filone ha i suoi file in `tools/ricerca-latitude/eN/` (`RISULTATI.md` con fonti, sha256 e
licenze) e il suo workflow `prova-latitude-eN*.yml`. Nessun file di Apple pubblicato; i kext di terze parti si scaricano
nella run dalle release ufficiali con sha256 controllato, niente nel repository. Le prove in QEMU usano la copia `50842167900`.

**Scoperte che valgono per tutto il PC:**
- **Lilu non funziona sotto Anathema** (E6 run `51275288117`, E2 run `51276751080`): si collega con kcbuild, ma all'avvio
  ripete per sempre «failed to obtain model information, retrying» (il caricatore non mette `board-id` nel device tree), e
  comunque non troverebbe i simboli: kcbuild toglie le tabelle dei simboli, la collezione non è un fileset e il kernel è
  caricato in un altro modo. **Quindi niente AppleALC, VirtualSMC, BlueToolFixup, IntelBTPatcher, CPUFriend,
  HibernationFixup, RealtekCardReaderFriend, BrightnessKeys.** I kext di Apple si correggono a file prima di kcbuild.
- **ACPI in 27:** al posto di AppleACPIPlatform c'è `AnathemaACPIPlatform` (con ACPICA), in ogni chiavetta: pubblica veri
  `IOACPIPlatformDevice` (nome, `compatible`, `_CRS`, `evaluateObject`/`_DSM`), `_OSI` risponde Windows; non mette
  `acpi-path` sui dispositivi PCI e non traduce i `GpioInt` (E5).
- **Interruttori di Anathema che servono al Latitude** (oggi la nostra copia e `chiavetta-intel.sh` non li passano):
  `M27_LAPTOP=1` (AnathemaPlatform: batteria, alimentatore, coperchio, EC; AnathemaI2CHID; AnathemaPanel), `M27_HDA=1`
  (AnathemaHDA), `M27_NET=1 M27_NET_URE=1` (rete USB Realtek; `M27_NET_AXEN=1` per ASIX). Senza `M27_NET=1` nessuna rete:
  i dext di DriverKit non partono sotto Anathema.
- **Porte PCIe:** AnathemaPCIRoot non si ferma al bus 0 (E8). In QEMU q35 le `pcie-root-port` lasciano spento «Data Link
  Layer Link Active» e IOPCIFamily segna la porta `nolink`; con `-global ICH9-LPC.acpi-pci-hotplug-with-bridge-support=off`
  macOS 27 vede un xHCI sul bus 1 (e ci monta la radice) e un NVMe sul bus 2 (run `51274897351` senza, `51282694679` con).
  Sul PC vero Wi-Fi e lettore SD dietro le porte dovrebbero quindi essere visti: da verificare (`pci_log=0x600
  pci_log_mode=0x1`, niente `nolink`). Girato ad A per la scheda AMD finta (A8/A14).
- **Il 5285 non ha Thunderbolt:** 2 USB-C (USB 3.1 Gen 1, DisplayPort, ricarica) e 1 USB-A, tutte sul controller del chipset
  8086:9d2f (bus 0). Il limite di 15 porte lo gestisce AnathemaUSBMap (tiene prima le porte con un dispositivo collegato).

**Per filone:**
- **E1 Wi-Fi 8265 (8086:24FD):** strada **itlwm 2.3.0** (OpenIntelWireless, GPL-2.0, firmware dentro; progetto fermo dal
  2024), vista come Ethernet, con `M27_NET=1`. Run `51275144282`: si collega senza simboli aperti (collezione 27 MB, sotto
  l'area dei registri) e l'avvio regge (itlwm si carica e scarta le schede di QEMU; AnathemaEM con DHCP e 50 connessioni;
  nessun panic). `51276226436`, `51277423931`: vtable uguali a quelle di 27. Esclusi: AirportItlwm (37 simboli aperti, manca
  `IO80211FamilyLegacy`), i Wi-Fi di Anathema (dalla serie 9000), chiavette Wi-Fi USB (nessun driver). Rischi: itlwm prende
  ogni Intel (non insieme a `M27_WIFI`), senza MSI rinuncia; `WiFiConfig` lascia la password in chiaro sulla chiavetta.
- **E2 Bluetooth (USB 8087:0a2b):** run `51275290900` (a tavolino): in 27 come in Tahoe la radio la guida `bluetoothd`;
  IntelBluetoothFirmware 2.4.0 (firmware `ibt-12-16` dentro, senza Lilu) e IOBluetoothFamily si collegano senza simboli
  aperti; QEMU 11 non ha più adattatori Bluetooth. Run `51276751080` con Lilu: bloccato; `51283955009` senza Lilu, con
  `bluetoothd` riacceso (Anathema lo spegne): login, nessun panic. **Da fare:** rimettere a ogni avvio le variabili NVRAM
  `bluetoothExternalDongleFailed` e `bluetoothInternalControllerInfo` (l'NVRAM di Anathema sta in memoria) e correggere a file
  i tre controlli di `bluetoothd` che toglieva BlueToolFixup (firma ad hoc, come `fix88-patch-da.py` di Anathema).
- **E3 Ethernet USB-C:** in Anathema c'è già tutto: RTL8153/RTL8156 con i driver di Apple (patcher Realtek + AppleUSBECM/NCM)
  con `M27_NET=1 M27_NET_URE=1`, provati dagli autori nelle loro macchine virtuali; AX88179 con AnathemaAXEN sperimentale;
  RNDIS no. **Consiglio: adattatore Realtek RTL8153** (es. TP-Link UE300/UE300C), da verificare prima con la live (driver
  Linux `r8152`), collegato prima di accendere. Prova `prova-latitude-e3` (QEMU di Anthem `caafa7ff` con usb-rtl8153,
  usb-rtl8156, usb-ax88179, usb-net; più usb-net su QEMU di Alpine): **run `51300216222` riuscita** (macchina AMD, 14 min
  per avvio). Con `M27_NET=1 M27_NET_URE=1 M27_NET_AXEN=1` **tutti e quattro gli adattatori finti funzionano insieme**:
  usb-net → `AppleUSBECMData` (en0), RTL8153 0bda:8153 → patcher Realtek + `AppleUSBECMData` (en1, «USB 10/100/1000 LAN»,
  1000baseT), AX88179 → `AnathemaAXEN` (en2), RTL8156 → `AppleUSBNCMData` (en3, «USB 10/100/1G/2.5G LAN», 2500Base-T).
  Ognuno: DHCP 2/2 con indirizzo, DNS, 16-45 connessioni TCP (443/80/8080), decine di migliaia di pacchetti. Avvio di
  confronto con solo usb-net sul QEMU di Alpine: DHCP, 74 DNS, 62 connessioni. Nessun panic; cade solo `mds` (noto).
  Nel KDK 26C60 entrano nella collezione AppleUSBCDC, AppleUSBECM, AppleUSBNCM, AppleUSBEthernet (ASIX vecchi) e
  `AppleUSBRealtek8153Patcher`. Restano da vedere solo gli adattatori veri sul PC.
- **E4 Audio:** «ALC3253» è l'**ALC225** (0x10ec0225), non l'ALC255 (tabella dei nomi Dell di Linux; da confermare). In 27
  **non ci sono AppleHDA né IOHDAFamily** (c'è IOAudioFamily 800.1): AppleALC non ha niente da correggere. In QEMU (`intel-hda`
  + `hda-duplex`) **AnathemaHDA (`M27_HDA=1`) funziona** (run `51276122977`: «Built-in Output», tono di 1000 Hz arrivato
  all'uscita, nessun panic); riserva **IOAudioHDA 2.0.0** (GPL-3.0, sa fare anche l'HDMI Intel; run `51286573879` riuscita,
  `51279079500` fallita per un errore nostro poi corretto). VoodooHDA si collega ma prende solo un dispositivo ACPI `HDAS`.
  Rischi: altoparlanti muti (Linux cambia il coefficiente 0x10 bit 9 dell'ALC225, AnathemaHDA no: correzione di una riga da
  proporre a B o agli autori), microfono della presa combinata non visto, niente HDMI e sospensione in AnathemaHDA, i
  programmi registrano silenzio sotto Anathema. Run `51275105002` fallita prima di scaricare.
- **E5 Input:** run `51277541989` (QEMU di Anthem con I2C 8086:9d60 e touchpad HID su I2C, tastiera e tavoletta USB): gli
  eventi arrivano a macOS, **AnathemaI2CHID (`M27_LAPTOP=1`) funziona** con l'interrupt, nessun panic. VoodooI2C 2.9.1 (+
  GPIO, Services, Input, I2CHID) e VoodooPS2 2.3.7 si collegano senza simboli aperti, ma VoodooI2C non parte da solo (manca
  `acpi-path`): con il nostro kext `HMLAcpiPath` (`tools/ricerca-latitude/e5/HMLAcpiPath/`) parte e VoodooI2CHID si aggancia
  (run `51285767435`, `51296296826`), però in QEMU il trasferimento I2C scade: seconda scelta. `51275771171` fallita per il
  nome del bus. PS/2 probabilmente non serve; per i tasti del tablet (`INT33D5`/`INT33D6`) nessun driver: un kext nostro dopo
  aver visto il DSDT. Da Linux il controller I2C4 del 5285 è in modo ACPI (`INT3446`): se anche quello del touchscreen lo è,
  AnathemaI2CHID va esteso.
- **E6 Batteria, luminosità, sensori:** run `51275284966` con `M27_LAPTOP=1` e un SSDT da portatile finto: «AnathemaBattery:
  75%, 3000/4000 mAh, on battery», «AnathemaLid: lid open», EC ed eventi ACPI attivi, nessun panic (`pmset` non letto). Il KDK
  di 27 ha AppleSMC, AppleSmartBatteryManager, IOSMBusFamily, AppleBacklight; non AppleACPIEC, AppleSMCLMU. **Conflitto:**
  AppleSmartBatteryManager e AnathemaPlatform definiscono entrambi `AppleSmartBattery`, mai insieme. Luminosità: `_BCM` via
  AnathemaPanel, oppure un kext «PNLF» nostro con AppleBacklight, da concordare con D. Accelerometro (ISH), rotazione,
  sensore di luce, temperature, ventole: in 27 i driver Apple sono solo arm64, non supportabili. QEMU 11 non ha `acpi-battery`.
- **E7 Sospensione ed energia:** run `51274992456` (Intel, Haswell simulato): senza schermo S3 vero due volte (risveglio
  da `system_wakeup` e da RTC a 60 s), nessun panic; con lo schermo del firmware la sospensione è bloccata
  (`.Display_boot`); senza `_S3` Anathema scrive «no S3 on this machine» e spegne solo lo schermo. Il 5285 ha
  probabilmente solo Modern Standby (s2idle): **niente sospensione, solo schermo spento**. **XCPM è spento su ogni Intel**
  (correzioni MSR/xcpm di `xpatch-amd`, `machdep.xcpm.mode` 0): frequenze lasciate dal BIOS, niente stati profondi, più
  consumo; `cpus=1` (1 thread su 4); ibernazione assente. AppleIntelCPUPowerManagement non c'è in 27; X86PlatformPlugin si
  collega ma non partirebbe (vuole `AppleACPICPU`, in 27 c'è `AnathemaCPU`). Non togliere `xpatch-amd`: mai provato su un
  Intel vero, con CFG Lock dà panic. BIOS: ultima trovata 1.23.0 (avviso Dell DSA-2023-221, agosto 2023), da confermare sul
  sito Dell; solo documentata.
- **E8 microSD, fotocamere, USB:** **RealtekCardReader 0.9.8** (BSD-3-Clause, senza Lilu) si collega senza simboli aperti
  propri e l'avvio regge (run `51274897351`); il chip del lettore non è noto (PCIe `10ec:` o USB `0bda:`). **Fotocamere non
  supportabili:** OV5670 e OV8858 su IPU3 (CIO2) con TPS68470, non UVC. USB funziona (xHCI sul bus 0, AnathemaUSBMap).
  `51274672525` annullata dall'agente stesso (argomento sbagliato).

**Raccolta in un colpo solo (per il proprietario):** sul Latitude, avviata la live e collegata la rete (Wi-Fi della live o
adattatore), aprire la shell di root con F9, agganciare la cover, inserire una seconda chiavetta FAT32/exFAT e scrivere:

    curl -fsSL https://raw.githubusercontent.com/secur-hub/HackMate-Live/main/tools/ricerca-latitude/raccogli.sh | sh

Lo script (`tools/ricerca-latitude/raccogli.sh`, sola lettura, 1-2 minuti) esegue tutti i comandi qui sotto, rifà il rapporto
`hwprobe` togliendo MSDM, SLIC e `dmi/DMI.bin`, maschera numeri di serie, MAC e UUID nei testi e scrive
`latitude-dati-DATA-ORA.tar.gz` sulla seconda chiavetta (se non c'è, in `/root`, che si perde allo spegnimento); il percorso
è stampato alla fine. Senza rete: copiare il file sulla seconda chiavetta e lanciare `sh /percorso/raccogli.sh`. Provato
solo su Linux generico (flusso e mascheratura), non ancora nella live.

**Cosa chiedere al proprietario dal PC vero** (dalla live, in sola lettura; lo fa tutto `raccogli.sh`):
- la cartella `hwprobe` completa: `facts.json` e `acpi/DSDT.aml` + `SSDT*.aml` (**non** `acpi/MSDM.aml`, che ha la chiave di
  Windows, e **non** `dmi/DMI.bin`);
- dalla shell di root (F9), con la cover agganciata e l'adattatore Ethernet collegato: `lspci -nnvv`, `lspci -tv`, `lsusb`,
  `lsusb -t`, `rfkill list`, `cat /sys/power/mem_sleep`, `cat /proc/asound/card*/codec#*`, `cat /proc/bus/input/devices`,
  `ls -l /sys/bus/i2c/devices/`, `dmidecode -s bios-version` e `-s bios-release-date`, i flag `hwp` di `/proc/cpuinfo`, i tipi
  in `/sys/class/backlight`, `power_supply`, `iio`, `hwmon` (senza numeri di serie). Comandi esatti nei `RISULTATI.md` di E4,
  E5, E7, E8;
- dal BIOS: le voci del Wi-Fi e la versione; il modello della penna.

**Proposte per altri file (non fatte):** `hwprobe` dovrebbe salvare il contenuto del codec, l'elenco USB completo con
`bcdDevice` e il controller di ogni root hub, input, I2C e descrittori HID, `rfkill`, stato delle porte PCIe, `mem_sleep`,
`power_supply`/`backlight`/`iio`/`hwmon`; `chiavetta-intel.sh` (`HML_RETE=1` anche `M27_NET_URE=1` e `M27_NET_AXEN=1`) e
`costruisci-in-alpine.sh` (`M27_LAPTOP=1`, `M27_HDA=1`) e un modo di avere la rete senza i driver Intel (sul Latitude i driver
Intel non vanno installati finché non è pronta la correzione dei 32 MB di D); la voce 0bda:8153 di `anathema-compat.json`
(Anathema) indica solo `AppleUSBHostMergeProperties`, fuorviante.

**A24: monitor esterno dalla USB-C del Latitude** (agente di A, 23-24/12, ramo `prova/a24` da `prova/schermo-metal`, proposta
per D, non unito). Il 5285 non ha HDMI: un monitor esterno passa solo dalle due USB-C (DisplayPort in modalità alternativa,
senza Thunderbolt, E8). Un adattatore USB-C → HDMI è un convertitore DisplayPort → HDMI: per la grafica è sempre DisplayPort.

- **Quali uscite della grafica (ipotesi, da verificare):** i Kaby Lake U hanno, oltre all'eDP (DDI A), solo due uscite
  digitali, DDI B e DDI C (scheda tecnica Intel della 7ª generazione U; il simulatore lo dice già in `SFUSE_STRAP`). Con due
  USB-C video la cosa più probabile è una USB-C per uscita (B con AUX B, C con AUX C), con il controller USB-C che fa da
  ponte e passa l'HPD; non ho trovato fonti pubbliche con la tabella video (VBT) di un 5285, e quella vera non è ancora stata letta.
- **Il driver dello schermo di Tahoe (25G342), piattaforma 0x59160000** (letto con `tools/ricerca-igpu/connettori-kbl.py`, stessi
  numeri della tabella di WhateverGreen): `[0]` DDI A, busId 0, pipe 8, LVDS (pannello); `[1]` **DDI B, busId 5, DisplayPort**;
  `[2]` **DDI C, busId 4, HDMI**; flag 0x0B0B. Niente WhateverGreen (Lilu non va sotto Anathema): se servisse, `connettori-kbl.py
  --dp C` dichiara DisplayPort l'uscita C cambiando 1 byte del driver, come le altre correzioni a file (`HML_KBL_DP=C` in
  `chiavetta-intel.sh`, dopo la correzione dei 32 MB; provato sul driver vero con e senza `memoria-kbl.py`). Nelle prove però
  **non serve**: il driver sente il monitor dal canale AUX e accende la C in DisplayPort anche se la tabella dice HDMI.
- **Simulatore:** `modello=kbl,esterno=B|C` (spento se vuoto) mette un monitor DisplayPort 1920x1080 (EDID sua, altri modi fino
  a 2560x1600) dietro la USB-C: solo canale AUX (DPCD, EDID), nessun DDC sul GMBUS, HPD con `SHOTPLUG_CTL`/`SDEISR` di Sunrise
  Point, seconda console; `esterno-dopo=N` lo collega N secondi dopo che il driver accende il rilevamento, `qom-set igd
  esterno-collegato on|off` lo collega o stacca a mano. Con `esterno=B` la DisplayPort della VBT passa sull'uscita B. Il
  registro dice «monitor esterno: IMMAGINE ... copia» o «immagine sua» (scrivania estesa). In `prova-igpu-macos` le opzioni
  `esterno` (no, B, C, C-dp) ed `esterno_dopo`; in `prova-simulatore-linux` tre prove nuove.
- **Linux (i915):** accende pannello e monitor esterno insieme (copia della console), su B e su C, anche collegato a caldo
  («hotplug event received ... long») e con la ROM. Run `51461547330`: cfl, skl e kbl uguali a `main`, le tre prove nuove con
  pannello e monitor accesi; risulta rossa solo per un controllo mio (con la ROM i915 è `card1`), corretto dopo in `651a7c2`
  e non rilanciato. `51455648761` rossa per lo stesso tipo di controllo (`pipefail`).
- **macOS 27, `metal=no`:** il driver vede il monitor (FB1 per la B, FB2 per la C), legge DPCD ed EDID dal canale AUX, addestra
  il collegamento e accende transcoder e pipe, ma **il piano dell'uscita esterna resta spento**: WindowServer in software non
  ci disegna (nel driver il bit di accensione del piano lo mettono le transazioni di cambio immagine, `PerformFlipTransaction`).
  Il collegamento a caldo è visto («FB1 Conection status change: Disconnected --> Connected», impulso lungo letto e cancellato
  in `SHOTPLUG_CTL`), ma dopo il nuovo modo **si spegne anche il piano del pannello** e resta nero fino alla fine. Quindi
  senza Metal il monitor esterno non dà immagine e collegarlo ad avvio fatto può spegnere il pannello: sul PC vero è
  probabile lo stesso comportamento (è il driver di Apple), da verificare.
- **macOS 27, Metal `si-iop`:** **il monitor esterno si accende** (piano acceso a circa 200 s), 1920x1080 (il modo preferito
  dell'EDID), 4 corsie a 5,4 Gbit/s, **scrivania estesa** (immagine sua, non quella del pannello); il pannello resta acceso. Il
  contenuto è nero su tutti e due perché il motore 3D del simulatore non disegna (come nelle altre prove Metal). Collegamento a
  caldo con Metal non provato.

| Run | Prova | Esito |
| --- | --- | --- |
| `51455648761` | Linux, tre prove nuove | i915 accende tutto; rossa per il controllo della tabella (`pipefail`) |
| `51461547330` | Linux, ripetuta | cfl/skl/kbl uguali a `main`, B, B a caldo e C accesi; rossa per `card1` (controllo corretto in `651a7c2`) |
| `51455652024` | macOS, kbl, `esterno=B`, `metal=no` | monitor visto, collegamento addestrato, pipe B accesa, piano spento; pannello 100% |
| `51455655034` | macOS, kbl, `esterno=C`, `metal=no` | come B: DisplayPort sulla C nonostante il tipo HDMI della tabella |
| `51465176047` | macOS, kbl, `esterno=B`, a caldo dopo 120 s | collegamento visto, nuovo modo, piani del pannello e dell'esterno spenti fino alla fine |
| `51465204771` (rilancio di `51465181303`, macchina Intel) | macOS, kbl, `esterno=B`, `metal=si-iop` | monitor esterno acceso, scrivania estesa, pannello acceso |

**Da verificare sul PC vero (servono la live e un monitor):** (1) la VBT: `cat /sys/kernel/debug/dri/*/i915_vbt > vbt.bin`
dalla live (`raccogli.sh` oggi non la prende e `hwprobe/igpu.py` non ha trovato la firma della OpRegion; proposta per E: aggiungerla
alla raccolta, la VBT di Dell non va pubblicata) e `intel_vbt_decode`: porta (DPB/DPC), AUX, tipo di ogni figlio; (2) con un
cavo USB-C → DisplayPort, una USB-C alla volta: `cat /sys/class/drm/card*-DP-*/status` e, con `drm.debug=0x6`, le righe
«[ENCODER:...:DDI B]» o «DDI C»: dice quale USB-C va a quale uscita; (3) il collegamento a caldo sotto Linux (spina dopo
l'avvio); (4) che la modalità alternativa la gestisca da sola il firmware (sotto Linux senza `ucsi`); (5) un adattatore USB-C →
HDMI: è un convertitore DisplayPort → HDMI, il DPCD lo dice (porta a valle HDMI); se la USB-C dà solo 2 corsie (USB 3 insieme)
il 4K va al massimo a 30 Hz; (6) sotto macOS, con Metal e il monitor collegato prima di accendere: quale FB si accende, modo,
copia o estesa. **Prossimi passi:** per D, se vuole, unire `esterno=` nel simulatore; per A/D il piano spento con `metal=no`
(capire chi deve chiamare la transazione di cambio immagine sulla seconda uscita) e il collegamento a caldo con Metal.

**A27: monitor esterno senza Metal** (agente di A, 24/12, ramo `prova/a27` da `prova/a24`, proposta, non unito). Seguito di
A24: perché con `metal=no` l'uscita esterna ha la pipe accesa ma il piano spento, e perché il collegamento a caldo spegne
anche il pannello. Strumento nuovo: `HMLGraficaIntel` con l'argomento di avvio `hml_piano` (file `piani.cpp`, spento se
manca): `hml_piano=1` scrive nel registro del kernel, ogni mezzo secondo quando cambiano, pipe, transcoder e piano 1 delle pipe
A, B e C (solo letture, va bene anche sul PC vero); `=2` riaccende un piano già stato acceso che il driver lascia preparato
ma spento dopo un cambio di modo; `=3` accende anche un piano mai acceso. In `prova-igpu-macos` i piani di tutte le pipe in
ordine con i messaggi `[IGFB]`, e con `si-sw` l'opzione `hml_schermo=1` (la diagnosi dello schermo di `si-iop`).

- **Chi accende il piano (causa trovata):** il driver dello schermo di Apple non accende mai da solo il piano di un'uscita
  dopo un cambio di modo. Scrive `PLANE_CTL` con formato, tiling, dimensioni, passo e watermark, ma con il bit 31 spento
  (B: `42000400`, poi `44000400`); il bit lo mettono solo le transazioni di cambio immagine. Il pannello all'avvio fa eccezione
  perché il suo piano lo ha già acceso il firmware e il driver lo eredita (scrive `c4000000`, `c2000400`, `c4000400`, sempre
  con il bit acceso). Con Metal (`si-iop`) le transazioni arrivano da IOPresentment e accendono i piani pochi secondi dopo
  (`84082400`, `c4080400` con immagini sempre nuove); con `metal=no` non arriva nessuna transazione che accenda B.
  All'avvio di WindowServer il cambio di immagine su FB0 («FB0: Flip called without enabling VBL») riscrive anche il piano B
  spento (`44000400`). I cambi su FB1 («FB1: Flip called ...») usano sempre la stessa immagine (`0x4030c000`) e non accendono.
- **Anche con il piano acceso a forza l'esterno resta nero:** con `hml_piano=3` il simulatore dice «IMMAGINE» sull'uscita B
  (1920x1080, scrivania estesa), ma il contenuto resta 0% e non cambia mai in 15 minuti, mentre il pannello cambia di
  continuo (100%). Quindi senza Metal **WindowServer non disegna sul secondo schermo**: nel framebuffer di FB1 non scrive
  niente. Un driver «corretto» darebbe un monitor acceso ma nero. Senza Metal il monitor esterno non si può usare; la strada
  è Metal (A24, `si-iop`: esteso e acceso).
- **Il pannello che si spegne con il collegamento a caldo:** stessa causa. Al nuovo monitor il driver rifà la configurazione
  di tutte le pipe (nuovo spazio nel buffer dei dati, `PLANE_BUF_CFG`) e scrive anche il piano A spento (`00000000`, poi
  `44000400`); nessuno lo riaccende, perché la transazione che lo farebbe con `metal=no` non arriva. Non è un mirroring né un
  cambio di schermo principale: WindowServer continua a disegnare nel framebuffer del pannello. **Correzione di prova:**
  `hml_piano=2` riaccende il piano A (due volte, il driver lo rispegne una volta) e il pannello torna acceso con il contenuto
  che cambia (100%) fino alla fine; l'esterno resta spento. È fatta alle spalle del driver di Apple (scrive `PLANE_CTL` e
  `PLANE_SURF`): sul PC vero va provata con cautela, prima con `hml_piano=1`.
- **Collegamento a caldo con Metal (`si-iop`, monitor dopo 120 s):** funziona. Alla spina il driver spegne tutti e due i piani
  (come senza Metal), poi in circa 12 s le transazioni di IOPresentment li riaccendono: esterno 1920x1080 «immagine sua»
  (scrivania estesa), pannello di nuovo acceso. A circa 12 minuti dall'avvio si spengono pipe e pannello: è il riposo dello
  schermo di macOS (`mp_display_will_sleep_common` nel registro), non un errore. Nessun panic.
- **`metal=si-sw` (con `hml_schermo=1`):** non aiuta. Il piano B il driver lo rispegne a ogni cambio di immagine del pannello
  (riacceso 20 volte da `hml_piano`, sempre rispento) e l'esterno resta nero; il pannello nel simulatore è nero (0%) perché
  la diagnosi dice che compone `CompositorMetal`, e il motore 3D finto non disegna. Le preferenze (`hml_pref`, `hml_cd`) non
  sono state riprovate: A18 aveva già visto che non cambiano il compositore.
- **`metal=live` (ramo `guida/metal-intel`), monitor dopo 120 s:** come `si-iop`. Alla spina i due piani si spengono, dopo circa 13 s le
  transazioni li riaccendono: esterno 1920x1080 «immagine sua» (scrivania estesa), pannello acceso; 25 minuti senza panic,
  più di 22000 cambi di immagine a indirizzi nuovi. Il contenuto è nero perché il motore 3D finto non disegna.

| Run | Prova | Esito |
| --- | --- | --- |
| `51547245459` (rilancio di `51547195558`→`51547227705`, macchine Intel) | `metal=no`, `esterno=B`, `hml_piano=2` (prima versione, = `3` di ora) | B preparato e spento dal driver, acceso da `hml_piano`: «IMMAGINE» ma contenuto 0% fisso; pannello 100% |
| `51547206812` | `metal=no`, `esterno=B` a caldo dopo 120 s, `hml_piano=2` (prima versione) | driver: A e B spenti dopo il nuovo modo; riaccesi: pannello 100% che cambia, esterno 0% |
| `51547261374` (rilancio di `51547218257`→`51547241398`) | `si-iop`, `esterno=B` a caldo dopo 120 s, `hml_piano=1` | esterno e pannello riaccesi dalle transazioni in circa 12 s, scrivania estesa, nessun panic |
| `51549860547` | `si-sw`, `esterno=B`, `hml_schermo=1`, `hml_piano=2` (prima versione) | B rispento a ogni cambio di immagine, esterno nero; pannello 0% (`CompositorMetal`, 3D finto) |
| `51555692779` | `metal=live`, `esterno=B` a caldo dopo 120 s | come `si-iop`: piani riaccesi in circa 13 s, scrivania estesa, nessun panic in 25 minuti |
| `51557826330` (rilancio di `51557772601`→`51557799281`) | `metal=no`, `esterno=B` a caldo dopo 120 s, `hml_piano=2` | pannello riacceso e vivo (100%) fino alla fine, esterno spento come previsto |

**Lettura sul PC vero (proposta):** `tools/ricerca-igpu/pc-vero-uscite.sh` (ramo `prova/a27`), da lanciare come root dalla
live: copia la VBT in una cartella locale (`/tmp/hml-uscite`, non va caricata né pubblicata), la decodifica con
`intel_vbt_decode` se c'è e la legge anche da sé (porta, AUX, tipo, pin DDC, bit USB-C/Thunderbolt/LSPCON di ogni uscita),
poi mostra lo stato delle uscite (`/sys/class/drm/card*-*/status`), l'encoder di i915 («DDI B», «DDI C») e le porte
`/sys/class/typec`. Con `--stato` rifà solo l'ultima parte: un monitor su una USB-C alla volta dice quale USB-C va su quale
DDI. Non è nella live e non tocca `raccogli.sh` né `hwprobe`: se va bene, la parte della VBT la può prendere E nella
raccolta (senza mai caricare il file) e lo stato delle uscite C in `hwprobe`. Provata solo sulla VBT finta del simulatore e
su quella del NUC8.

**Da provare sul PC vero:** (1) `pc-vero-uscite.sh`, poi `--stato` con il monitor su una USB-C e poi sull'altra; (2) sotto
macOS 27 senza Metal, con `hml_piano=1` negli argomenti di avvio: se il registro del kernel mostra lo stesso piano preparato
ma spento (bit 31 a zero) sull'uscita esterna; (3) solo se serve, il collegamento a caldo con `hml_piano=2` (il pannello
dovrebbe restare acceso; l'esterno resta nero); (4) con Metal, il monitor collegato prima e dopo l'avvio. **Consiglio pratico:**
senza Metal non collegare il monitor esterno con macOS acceso (il pannello si spegne e nel simulatore resta nero fino alla fine) e non
aspettarsi immagine sul monitor; con Metal collegarlo prima di accendere è la strada più sicura (A24), e a caldo nel
simulatore funziona anche.

### 3.9 PC fisso i7-6700K con RX 580/570 (sessione A, agenti A30-A34, 24/12)

PC di un amico: i7-6700K (Skylake), scheda madre Z170 o H170 da confermare, HD 530 (8086:1912), RX 580 (1002:67DF).
Deve andare anche con una RX 570. Le parti sotto macOS 27 sono in § 3.3b (A31, A32, A33) e nella parte di A34.

#### A30: strada OpenCore (HackMate, fino a Tahoe 26) (24/12, finito; ramo `prova/a30`, cartella `tools/ricerca-desktop/a30/`)

Fonti: le guide Dortania (OpenCore Install Guide, commit `6680f2d` del 15/3/2026: pagine Tahoe, Ventura, Skylake,
SMBIOS; GPU Buyers Guide `63cad31`), lette da GitHub perché il sito non si raggiunge da qui. Driver di Tahoe 26.7.3
(KDK 25G342) guardati solo in locale, nella copia già estratta nello scratchpad. HackMate letto al commit `0fb724e`.
Nessuna run di GitHub.

**1. Fino a che macOS arriva questo PC.**
- **Hardware: fino a Tahoe 26.** Questo l'ho controllato sulle IOPCIMatch di Tahoe 26.7.3:
  - **RX 570/580/590 (67DF): driver nativi.** Li prendono `AMD9500Controller` (Wrangler e Controller),
    `AMDRadeonX4000` (classe Ellesmere) e `X4000HWServices`. La classe Baffin prende 67E0-67EF e 67FF.
    Non serve nessuna proprietà, e WhateverGreen non serve per farle riconoscere. Il Mac Pro 2019 (MacPro7,1),
    supportato da Tahoe, ha la Radeon Pro 580X, che è una Polaris.
  - **6FDF e 699F non sono in nessuna lista.**
  - **HD 530:** Tahoe non ha più `AppleIntelSKL*`, ma ha `AppleIntelKBLGraphicsFramebuffer` e
    `AppleIntelKBLGraphics` con 5912. Quindi si può ancora presentare come Kaby Lake. Secondo Dortania (pagina
    Ventura) questo cambio richiede WhateverGreen 1.6.1 o successivo.
  - **Processore:** Skylake ha AVX2 e XCPM. Per tutti gli SMBIOS che servono ci sono i profili energetici
    (`Mac-*.plist` di X86PlatformPlugin): iMac17,1, 19,1, 20,1, iMacPro1,1 e MacPro7,1.
  - **Audio integrato:** `AppleHDA` manca. C'è `AppleGFXHDA`, quindi l'audio HDMI/DP della RX funziona. Le
    prese della scheda madre in Tahoe restano mute: è il limite «audio» che la live già mette a 15.
- **Rischio per Tahoe (Dortania, pagina Tahoe):** WhateverGreen ha problemi con le uscite delle schede AMD in
  macOS 26 e, se va in panic, va tolto. Senza WhateverGreen la HD 530 non si può presentare come Kaby Lake.
  Per Tahoe conviene quindi **spegnere la HD 530 nel BIOS e usare MacPro7,1**. Ho guardato la politica degli
  schermi (`AppleGraphicsDevicePolicy` di Tahoe): MacPro7,1 non è nella sua tabella, quindi non ha limiti
  sulle uscite. iMac17,1 ha `Config2`, iMac19,1/20,1 `Config3` e iMacPro1,1 `Config4`, tutte con regole su
  `GFX0`. Sono le regole che WhateverGreen di solito toglie.
- **Con la live di oggi: fino a Ventura 13.** `recovery.compatible_versions()` di HackMate nasconde Sonoma,
  Sequoia e Tahoe a ogni processore Intel sotto la 7ª generazione (`min_gen=7`), anche se lo schermo lo
  gestisce la RX. La live copia questa regola (`hwprobe/macos.py`, `VERSIONS`): **consiglia macOS Ventura
  (13)**, con il motivo «Limite di HackMate per questo hardware».
- **SMBIOS:**
  - HackMate usa sempre **iMac17,1** per Skylake fisso (`SMBIOS_MAP[(6, "desktop")]`), anche per Ventura.
    Apple ha tolto iMac17,1 proprio in Ventura: si avvia solo grazie a `-no_compat_check`, che HackMate mette
    sempre. Gli aggiornamenti, e forse anche l'installatore, vogliono `revpatch=sbvmm`, che HackMate mette solo
    se nessuna scheda video è supportata. È la stessa classe del difetto (6) trovato da D per Sequoia sul
    MacBookPro14,1: **da verificare sul PC vero**.
  - Cosa conviene, secondo Dortania e la tabella sopra:
    - Monterey 12: iMac17,1;
    - Ventura 13: **iMac18,3** (Kaby Lake con Radeon Pro 570/575/580, la copia più vicina di questo PC) oppure
      MacPro7,1;
    - Sonoma 14 e Sequoia 15: iMac19,1 (con la HD 530 senza schermo) oppure iMacPro1,1 o MacPro7,1 (HD 530
      spenta);
    - Tahoe 26: **MacPro7,1** (iMac20,1 vorrebbe una grafica Comet Lake per i video).
  - Una sola scelta per tutto, da 13 a 26: MacPro7,1 con la HD 530 spenta. I video li fa la RX con il driver
    video AMD. RestrictEvents (HackMate lo mette sempre) toglie gli avvisi di memoria e PCI.
- **In breve:**
  - oggi, con la live: Ventura;
  - con l'hardware e una EFI corretta a mano: Sequoia 15 (tutto funziona) e Tahoe 26 (senza le prese audio
    della scheda madre, e con il rischio WhateverGreen);
  - con la RX 580 2048SP: nessuna versione con accelerazione grafica (punto 2).

**2. Varianti delle schede.**
- **RX 570/580 da 4 e 8 GB, RX 590 (67DF E1), RX 480/470 (C7/CF):** per macOS sono la stessa cosa. Stesso id,
  stessi kext, la memoria la legge dalla scheda (A33). Per la live sono tutte «Ellesmere [Radeon RX
  470/480/570/570X/580/580X/590]».
- **RX 580 2048SP e RX 590 GME (6FDF):** Dortania le dà come **non supportate**. Lo spoof a 67DF nelle
  `DeviceProperties` (`device-id` = `DF670000` su `PciRoot(0x0)/Pci(0x1,0x0)/Pci(0x0,0x0)`) fa agganciare i
  kext. Però A33 ha visto che `AMD9500Controller` rilegge il numero del chip dalla scheda (registro 0x150FFF3) e
  6FDF finisce in una famiglia sconosciuta. Per questo i successi di cui parla la comunità arrivano soprattutto
  dopo aver cambiato o riscritto la VBIOS. Va detto come esperimento, non come soluzione. HackMate non fa
  niente per queste schede, e oggi la live non avvisa.
- **Lexa (699F, RX 550/540):** spoof a 67FF (`FF670000`), verificato dalla comunità. HackMate non lo fa.
- **Uscite:** con le Polaris il driver legge le uscite dalla VBIOS. Di solito DP, HDMI (anche 4K a 60 Hz,
  HDMI 2.0) e DVI-D funzionano tutte, e l'audio HDMI/DP va con `AppleGFXHDA`. La parte analogica del DVI-I
  (adattatori VGA) no. Se un'uscita resta nera conviene la DisplayPort. Con gli SMBIOS iMac c'è la politica
  `GFX0` di sopra, e WhateverGreen la toglie. Dortania sconsiglia le Polaris XFX (460/560), PowerColor, HIS e
  VisionTek, per VBIOS che non vanno d'accordo con macOS.

**3. Cosa riconosce già la live** (finto PC `pc_6700k.py`: Z170, HD 530, RX 580/570/590/2048SP, I219-V,
ALC1150; prova `prova_pc.py`; 12 test in `test_pc_6700k.py`).
- **Bene:**
  - processore 06_5E «Skylake-S/H», generazione 6, `oc_platform` Skylake;
  - chipset Z170 (e H170) dal controller LPC;
  - HD 530 come grafica integrata e RX come dedicata AMD;
  - codec ALC1150 corretto (HackMate leggeva l'HDMI della RX);
  - SMBIOS iMac17,1;
  - kext attesi: Lilu, VirtualSMC, WhateverGreen, IntelMausi, AppleALC, USB.
- **Config.plist di HackMate (Ventura, HD 530 accesa):**
  - HD 530 senza schermo come Kaby Lake: `AAPL,ig-platform-id` **0x59120003** (`03001259`), `device-id`
    `12590000`, `AAPL,GfxYTile`. Per Monterey e precedenti resta **0x19120001** (`01001219`) senza `device-id`,
    come in Dortania;
  - nessuna proprietà per la RX, che va bene così;
  - argomenti di avvio `-v debug=0x100 keepsyms=1 -no_compat_check alcid=1`;
  - kext Lilu, VirtualSMC, WhateverGreen, AppleALC, RestrictEvents, FeatureUnlock, CPUFriend, SMCProcessor,
    SMCSuperIO, SMCRadeonGPU, IntelMausiEthernet, RadeonSensor e USBToolBox;
  - quirk `AppleXcpmCfgLock` e `AppleCpuPmCfgLock`.
  - Con la HD 530 spenta: niente proprietà per la grafica, sempre iMac17,1. Senza grafica integrata è una
    scelta debole per i video: meglio iMacPro1,1 o MacPro7,1.
  - `ocvalidate` di OpenCore 1.0.7: nessun problema in tutti e 9 i casi (3 schede, versioni 13, 15 e 26).
- **Mancanze (proposta per C: `tools/ricerca-desktop/a30/proposta-hwprobe.patch`, non applicata; con la patch
  passano i 479 test di `tests/`, con e senza HackMate vero):**
  1. nessun avviso per la 2048SP (6FDF) né per le Lexa: controlli nuovi `gpu-amd-6fdf` e `gpu-amd-lexa`
     (avviso, con la voce `device-id` da aggiungere e quanto ci si può fidare);
  2. nessuna spiegazione della HD 530 senza schermo: `igpu-senza-schermo` (informazione) per i fissi Intel dalla
     6ª alla 10ª generazione con una scheda AMD che funziona. Dice di collegare i monitor alla RX e cosa mettere
     nel BIOS (grafica principale PEG, iGPU Multi-Monitor attivo oppure grafica integrata spenta). Compare anche
     sul fisso Z390 dei test, ed è giusto;
  3. nessuna spiegazione del limite a Ventura: nota `macos-hackmate-amd` per i fissi Intel dalla 4ª alla 6ª
     generazione con una scheda AMD che funziona.
- **Per HackMate:** è un loro limite, non nostro. Il testo da passare agli autori, in inglese, è in
  `tools/ricerca-desktop/a30/LEGGIMI.md`: versioni 14-26 per i fissi dalla 4ª alla 6ª generazione con scheda
  AMD, SMBIOS per versione, il caso iMac17,1/Ventura, e `efi_check` che segnala come sbagliato il cambio
  corretto `03001259`. Non l'ho inviato.

**4. Prova della EFI.**
- `costruisci_efi.py` costruisce in locale, con `build_runner.run(device="local")` di HackMate, la EFI per la
  RX 580 e Ventura. **Arriva al menu di OpenCore in QEMU** (`avvia_qemu.sh`: OVMF, chiavetta USB, TCG senza
  KVM). Nel registro di OpenCore: «Loaded configuration», «Showing menu», risoluzione messa a 4096x2160 (con
  `Resolution=Max` prende il modo più grande, come sospettava D).
- **Limiti della prova:**
  - da qui l'API di GitHub per i repository degli altri dà 403, quindi HackMate non ha scaricato i 13 kext e
    li ha tolti dal config.plist (`ocvalidate` l'ho fatto anche sui config.plist interi, con i kext);
  - le SSDT vengono dal DSDT di questo contenitore, non dal PC (SSDT-PLUG non generata);
  - non c'è la Recovery e in QEMU non c'è una Polaris: dice solo che la configurazione si legge e il menu
    parte.
- La EFI contiene HfsPlus.efi: resta nello scratchpad, mai pubblicata.

**Da chiedere al proprietario del PC:**
1. marca e modello esatti della scheda madre (Z170 o H170? Lo dice anche il rapporto della live) e versione del
   BIOS;
2. nel BIOS:
   - CSM spento (solo UEFI);
   - Above 4G Decoding (c'è?);
   - grafica principale (PEG/IGFX) e «iGPU Multi-Monitor»;
   - CFG Lock (sui Z170 spesso non si vede: HackMate mette già `AppleXcpmCfgLock`);
   - Secure Boot, SATA in AHCI;
3. marca e modello della scheda video, e se è una «2048SP». L'id lo legge la live: 67DF va bene, 6FDF no;
4. quanta RAM, e quali dischi (SATA o NVMe, marca; il disco per macOS e se c'è Windows da tenere);
5. monitor e cavi: quali uscite della RX usa (DP, HDMI, DVI) e a che risoluzione;
6. che versione vuole:
   - Ventura si può già con la live;
   - Sequoia o Tahoe chiedono di sistemare la EFI a mano: MacPro7,1, HD 530 spenta, `revpatch=sbvmm` se serve;
7. scheda Wi-Fi o Bluetooth, se ce n'è una.

**Da provare sul PC vero:**
1. la live 1.10 in modalità assistita, per il rapporto. Si confronta con il finto PC, soprattutto la grafica e
   l'id della RX;
2. HackMate con Ventura: se l'installatore rifiuta il modello, aggiungere `revpatch=sbvmm` oppure mettere
   iMac18,3 nell'editor di HackMate («SMBIOS model»);
3. se si vuole andare oltre, una EFI a mano con MacPro7,1 e la HD 530 spenta nel BIOS, prima Sequoia, poi Tahoe.

#### A34: tutto tranne la grafica sotto macOS 27 (24/12, finito; ramo `prova/a34`, cartella `tools/ricerca-desktop/a34/`)

Lettura del codice di Anathema (beta1 `9a5310c`, 0.1.0, 0.1.2, `main` `d7a1104`) e due prove nel QEMU di Anthem (lo stesso di
E3) vestito da scheda Z170, con il nuovo `prova-desktop-a34`. Dettagli e fonti in `tools/ricerca-desktop/a34/RISULTATI.md`.

| Pezzo | Esito | Cosa serve |
| --- | --- | --- |
| USB del chipset (xHCI 8086:A12F, 26 porte: USB 2 1-16, USB 3 17-26) | **funziona in QEMU con la mappa di Anathema**: tiene le porte in uso e tutte le USB 3, toglie le USB 2 in più; senza mappa niente USB 3 e «Still waiting for root device» | niente: `AnathemaUSBMap` è già nella beta1 e la live costruisce con `M27_KEXT_LINUX=1`. Se una USB 2 importante resta fuori: `\anathema\usbmap.txt` |
| Patch xHCI INTx (`599955e5`) | non serve a un Z170 (scatta solo se tutti gli xHCI hanno un vettore MSI; il Sunrise Point ne ha 8, da confermare con `lspci -vv`) | niente |
| Intel I219-V 8086:15B8 / I219-LM 15B7 | **funziona in QEMU** (modello I219 di Anthem, anche con il PHY in ULP: run 2) con AnathemaEM (`em_pch_spt`) | `M27_NET=1` |
| Killer E2400 1969:E0A1 | **funziona in QEMU** con AnathemaALC | `M27_NET=1 M27_NET_ALC=1` |
| Realtek RTL8111 10ec:8168 | **funziona in QEMU** (RTL8111H) con AnathemaRE | `M27_NET=1 M27_NET_RE=1` |
| Audio ALC1150 / ALC1220 | **funziona in QEMU** con AnathemaHDA: coefficiente 7 corretto, tono sull'uscita di linea, cuffie del frontale che prendono il posto delle casse, S/PDIF elencato | `M27_HDA=1` |
| Audio ALC892/ALC897 | rischio: Linux azzera il bit 5 del coefficiente 7, AnathemaHDA no (il modello QEMU non lo simula) | `M27_HDA=1`; una riga in `eapdToVerb()` se resta muto |
| HDMI/DP della RX 580 | no con AnathemaHDA (salta le funzioni audio delle schede video, «skipping GPU audio function», e prende solo codec analogici); strada A22/A25 dopo un driver AMD | — |
| SATA 8086:A102 | driver di Apple `AppleIntelPchSeriesAHCI`; in QEMU (AHCI generico) APFS scritto e riletto | BIOS in AHCI, non RAID/RST |
| NVMe | **funziona in QEMU** dietro una porta PCIe (APFS scritto e riletto) | niente RST remapping |
| Processore | un solo thread su 8 (`cpus=1`), XCPM spento: frequenza fissa lasciata dal BIOS | prova con `\anathema\xargs-try.txt` senza `cpus=1` (una sola partenza, poi torna da solo) |
| Sospensione | solo schermo spento con lo schermo del firmware (`.Display_boot`, come E7); S3 vero solo con un driver grafico, risveglio dal tasto | `pmset -a sleep 0 hibernatemode 0 standby 0 autopoweroff 0` |

**Prove** (`prova-desktop-a34`, copia `50842167900`, AGREE): xHCI `p2=16,p3=10,usb2-first=on` (nel QEMU di Anthem il massimo delle
USB 2 è 16 come nel Sunrise Point) con il disco di macOS sulla porta USB 3 17; I219-V sul bus 0, Killer E2400 e RTL8111H dietro
porte PCIe, ognuna sulla sua rete; HDA 8086:A170 con il codec ALC1220 di Anthem vestito da ALC1150 (coefficiente 7 preso, tutto
muto finché il driver non accende il percorso); NVMe dietro porta PCIe; SATA; servizio di launchd `desktop.py`; a metà la
macchina infila le cuffie (`qom-set codec jack-headphone true`).

| Run | Prova | Esito |
| --- | --- | --- |
| `51584180288` | mappa 22 min + controllo `no-usb-map` 7 min, ALC1150 | **riuscita.** Mappa: `keeping 15 of 26 ports: 1-5,17-26`, avvio dalla porta 17, tre schede di rete con DHCP, ping, 16 MiB con sha256 giusto e web (en0 I219-V, en1 Killer E2400, en2 RTL8168H/8111H), «coefficient 7 was 0002: EAPD given back», 1000 Hz all'uscita di linea e 440 Hz solo alle cuffie dopo averle infilate, NVMe e SATA scritti e riletti; nessun panic. Senza mappa: «createPorts: ports limit reached», solo USB 2, «Still waiting for root device» |
| `51594129420` | mappa 18 min, I219 con `ulp=on` (PHY in Ultra Low Power), codec vestito da ALC892 | **riuscita**: AnathemaEM esce dall'ULP e porta su il collegamento (DHCP, 16 MiB giusti, web); ALC892 riconosciuto, tono all'uscita di linea (il bit 5 del coefficiente 7 il modello non lo simula); Killer, Realtek, USB, NVMe, SATA come sopra; le cuffie stavolta infilate dopo il secondo tono (tempo della prova, non del driver); nessun panic |

**Da leggere sul PC vero** (dalla live, sola lettura): `tools/ricerca-desktop/a34/raccogli-desktop.sh` (ramo `prova/a34`) fa tutto e
stampa un riassunto senza numeri di serie; l'archivio ha le tabelle ACPI (per le porte USB) e **non va pubblicato**. A mano:
`dmidecode -s baseboard-manufacturer` e `-s baseboard-product-name` (modello della scheda madre), `lspci -nn` (xHCI, rete, audio,
SATA A102 o RAID 2822, NVMe), `lspci -nnvv -d ::0c03 | grep MSI` (vettori dell'xHCI), `lsusb`, `lsusb -t`,
`cat /sys/bus/usb/devices/usb*/maxchild` (16 e 10 attesi), `cat /proc/asound/card*/codec#*` (codec: «Realtek ALC...»),
`lsblk -d -o NAME,MODEL,TRAN`, i flag `constant_tsc nonstop_tsc tsc_adjust` di `/proc/cpuinfo`, `cat /sys/power/mem_sleep`. Nel
BIOS: SATA in AHCI, niente RST remapping. Sotto macOS: `usb map` in `\anathema\boot.log`, `ifconfig`, `afplay`,
`sysctl hw.activecpu machdep.tsc.frequency` (circa 4 000 000 000), poi la prova di `xargs-try.txt`.

**Proposte (non fatte):** per C, dare la rete e l'audio anche senza i driver Intel scegliendo gli interruttori da `hwprobe`
(`ETHERNET_EM` → `M27_NET=1`; Killer 1969:e091/e0a1/e0b1 → anche `M27_NET_ALC=1`; Realtek 10ec:8168/8161/8136 → anche
`M27_NET_RE=1`; codec analogico → `M27_HDA=1`): oggi un PC fisso con la sola chiavetta di base non ha né rete né audio; in
`hwprobe` il numero di porte degli xHCI e «più di 15 porte»; nella guida per i fissi «macOS su una porta USB 3 del retro o su
SATA/NVMe», «SATA in AHCI», «la sospensione spegne solo lo schermo», `xargs-try.txt`. Per B/F o gli autori: ALC892/897 in
`eapdToVerb()` (bit 5), solo dopo averlo visto muto. Con il `main` di Anathema arrivano per questo PC `f9d0875e` (AnathemaRE), il DMA
sotto i 4 GB (`afc559eb`) e il TSC per più processori (`7d2d31f9`, `ab61f5b9`).

Il workflow `prova-desktop-a34.yml` è stato messo anche su `main` (solo il file, per poterlo lanciare); gli strumenti restano su
`prova/a34`.


### 3.10 Più processori sotto macOS 27 (A35-A38)

#### A35: perché un solo processore e come provarne di più (25/12, finito; ramo `prova/a35`, `tools/ricerca-cpu/a35/RISULTATI.md`)

Solo lettura del nostro codice e di Anathema (`8083935` = 0.1.0, `d7a1104`, `main` a monte), nessuna run.

- **Da dove viene `cpus=1`:** dal passo 70 di Anathema (`70-stick-portable.sh` e `70-stick.sh`, alla `8083935` e alla `d7a1104`:
  `CPU_ARGS=" cpus=1"`, tolto solo con `M27_CPUS=0`). I nostri `chiavetta-intel.sh`, `costruisci-in-alpine.sh` (in `main`,
  `prossima-versione` e `guida/metal-intel`) e `chiavetta-completa.yml` non impostano mai `M27_CPUS`, quindi tutte le nostre
  chiavette lo hanno. `HML_XARGS`/`argomenti` non bastano, perché il kernel prende il primo `cpus=`. Sulla chiavetta dell'amico la
  riga è `-v keepsyms=1 debug=0x14e npci=0x3000 dart=0 cpus=1 kt_fixed_zones=200 kt_var_heaps=6 rd=uuid boot-uuid=<UUID>
  ipc_control_port_options=0 serial=3 anxlog=1 dk=0x8001 anxcsrint=1 m27aot_crash_detail=1`. L'**installatore** di Anathema
  invece non mette più `cpus=1` dalla `22ba390a`, che **è già nella 0.1.0**.
- **Correzioni per più processori già nella 0.1.0** (valgono anche sui PC veri): commpage (`c766c05c`, le CPU registrate prima
  di `ml_set_max_cpus`), HTT tenuto in `xmark` (`ffe84abe`), niente patch MSR 0x35 su Intel (`1baa6de9`), corsa di m27aot
  (`ccb18a4c`), `xnosmt` (`9cd0bdab`), `xargs-try.txt` (`e4a15144`). Contro l'«IPI timeout», `60717e8e` e `90943735` sono
  **solo per le macchine virtuali**: si attivano col bit hypervisor. **Solo nel `main`:** il TSC corretto fra i processori
  (`7d2d31f9`, sfasamento visto solo su un AMD) e misurato col timer PM (`ab61f5b9`, conta anche con una CPU). Al desktop con
  tutti i core, secondo Anathema: OptiPlex 9020, XPS 8700 (4C/8T), HP ProDesk Coffee Lake, Ryzen 5 5500 (12 thread); un NUC8
  con l'installatore 0.1.0.
- **PC di un amico (i5-6600): si può provare subito**, senza ricostruire niente. Il caricatore 0.1.0 (`take_try`) copia
  `\anathema\xargs-try.txt` in `xargs-tried.txt` e lo cancella **prima** del kernel. Se la prova va male, la partenza dopo
  torna da sola a `cpus=1`; il registro resta in `boot-try.log`. Rischi: panic o blocco (si spegne e si riaccende),
  qualche crash in più dei programmi tradotti, «Non-monotonic time» se i TSC fossero sfasati (non atteso su uno Skylake
  fisso). Istruzioni passo per passo, dalla live e da macOS, in `RISULTATI.md` § 3. In breve, dalla live, sulla prima
  partizione del disco di macOS:
  `sed 's/ cpus=1//' /mnt/esp/anathema/xargs.txt | sudo tee /mnt/esp/anathema/xargs-try.txt`, poi si riavvia. Sotto
  macOS: `sysctl hw.ncpu hw.activecpu` (attesi 4 e 4), `sysctl machdep.tsc.frequency` (circa 3 300 000 000) e l'ora dopo mezz'ora.
- **Altri PC:** i7-6700K e NUC8 (4C/8T) passano da 1 a 8 thread; se 8 danno problemi, il file vuoto `\anathema\xnosmt` lascia
  4 core con un thread ciascuno. Il Latitude 5285 passa da 1 a 4 (niente sospensione). Sugli AMD si può provare, ma con un
  «Non-monotonic time» si resta a `cpus=1` finché non si passa al `main`.
- **Proposta per B/C/F (non fatta):** `HML_CPUS=tutti` → `M27_CPUS=0` nei nostri script, spento all'inizio. Diventa predefinito
  per i PC Intel solo con: una prova riuscita sul PC di un amico (30 minuti, ora giusta), 5 avvii a 4 CPU senza «IPI timeout»
  nel simulatore (A36), niente di contrario da A37 e la strada di ritorno nella guida (`xargs-try.txt` con `cpus=1`). Per AMD
  e portatili si aspetta `ANATHEMA_REV` con `7d2d31f9`.

#### A36: più processori nel simulatore (25/12, finito; ramo `prova/a36` da `prova/f11`, `tools/ricerca-cpu/a36/RISULTATI.md`)

Prove nel simulatore Intel (macchine AMD di GitHub con 4 processori veri, macOS con `EPYC-Rome`, come F7).

- **Sul ramo, non uniti:** `HML_CPUS` in `chiavetta-intel.sh` (vuoto = `cpus=1` come oggi; `0` = `M27_CPUS=0` al passo 70 e
  ogni `cpus=` tolto; `N` = `cpus=N`); in `prova-igpu-macos.yml` l'input `cpu` (`4` = `-smp 4,sockets=1,cores=4,threads=1`,
  `4x2` = 8 con Hyper-Threading; con `metal=live` passa `M27_CPUS=0` allo script della live), un passo che rilegge
  `xargs.txt` dalla chiavetta e si ferma se c'è ancora `cpus=1`, un servizio di launchd nel disco (`cpu.sh`, righe `HMLCPU`
  sulla seriale: `hw.ncpu`, `hw.activecpu`, carico, programmi, finestra di accesso) e una sezione «più processori» nei
  registri. Il workflow è già su `main`: non è servito metterci niente (`prova-cpu-a36.yml` non c'è).

| Run | Prova | CPU | Esito |
| --- | --- | --- | --- |
| `51776834568`, `51781419267`, `51781421913` | skl, `metal=live`, copia 0.1.0 `51178794578` (strada della chiavetta dell'amico), 35 min | 4 | **3 su 3 riuscite**: `hw.activecpu` 4, nessun panic né «IPI timeout», nessun crash; CompositorMetal per tutta la prova (18.490-19.308 command buffer a 1500 s, 0 errori, come con una CPU) |
| `51776837046` | come sopra, confronto | 1 | come F7: 17.219 command buffer a 1500 s; carico 80 a 5 minuti dall'avvio |
| `51776983428`, `51786190735` | skl, `si-iop`, `adattatore=driver`, copia `d7a1104` `51586887077` con la lista di fiducia (come F11), 30 min | 4 | **2 su 2 senza panic**, 4 processori. In `51786190735` composizione per tutti i 30 min; in `51776983428` WindowServer smette di disegnare a 300 s, ma non è bloccato (pile tutte in attesa di messaggi, sistema fermo): non si ripete, probabilmente uno schermo senza niente che si muove |
| `51786132510` | come sopra, confronto | 1 | non arriva alla composizione: carico 186, finestra di accesso a 656 s (con 4 CPU: 141 s), WindowServer fermo a 10 pipeline su 56, schermo spento; nessun panic (F11 con una CPU era riuscita) |
| `51781442411` | cfl, `metal=live`, copia 0.1.0, 35 min | 8 (4x2) | riuscita ma lenta: 8 processori virtuali su 4 veri, carico 20, metà dei command buffer, tre «VBlank Timeout»; nessun panic |

- **Nessun «IPI timeout» e nessun panic in 6 avvii con più processori** (5 con 4, 1 con 8). Il caricatore vede la
  macchina virtuale (`hypervisor: ... (slto_us)`) e alza `lock_panic_timeout`: le correzioni `60717e8e` e `90943735` sono
  già nella 0.1.0. `AnathemaACPI: registered N CPUs before ml_set_max_cpus` (commpage giusta), `hw.ncpu` = `hw.activecpu` = N.
  Il kernel scrive `Unsynchronized TSC for cpu N` quando un processore virtuale parte in ritardo: solo un avviso. La
  condizione di A35 «5 avvii a 4 CPU senza IPI timeout nel simulatore» è soddisfatta.
- **Tempi:** dall'accensione alla composizione continua sulla finestra di accesso 390 s con una CPU (R4 e F7), 240-300 s con 4
  (circa il 30% prima); sulla copia `d7a1104` 540 s (F11) contro 240-300 s. La compilazione degli shader di WindowServer
  **non accelera** (150-200 s in tutte le prove, un solo `MTLCompilerService` che usa un processore); il guadagno è che
  Spotlight e gli altri servizi non tolgono più il processore a WindowServer.
- **Non coperto:** TSC, riposo e XCPM di uno Skylake vero (A37); 8 processori su una macchina che ne ha 8 veri; la
  scrivania vera (la copia si ferma alla finestra di accesso anche con una CPU).
- **PC di un amico:** nel simulatore la sua strada (0.1.0, HD 530, Metal) regge 4 processori. Prova sul PC vero con
  `xargs-try.txt` senza `cpus=1` (istruzioni di A35), poi `sysctl hw.activecpu` (atteso 4).

#### A37: Intel veri di 6ª-9ª generazione con tutti i core: TSC, MADT, riposo, XCPM (25/12, finito; ramo `prova/a37`, `tools/ricerca-cpu/a37/`)

Lettura di Anathema (`8083935`, `d7a1104`), del sorgente pubblico di XNU (`tsc.c`, `mp.c`, `pmCPU.c`, `cpuid.c`,
`cpu_threads.c`, `cpu_topology.c`) e di `tsc_sync.c` di Linux. Nessuna run: sono cose del PC vero che QEMU non mostra.
Dettagli in `RISULTATI.md`, script `raccogli-cpu.sh`.

- **TSC fra i core:** su Skylake, Kaby Lake e Coffee Lake i contatori partono insieme. Se il firmware ne scrive uno, resta
  visibile in `IA32_TSC_ADJUST`; Linux lo dice con `[Firmware Bug] TSC ADJUST ...` e lo corregge, macOS no. XNU scrive solo
  «Unsynchronized TSC» e poi va in panic «Non-monotonic time» (`sched_prim.c`) già con 1-2 µs di sfasamento. La 0.1.0 non
  corregge; il `main` (`7d2d31f9`) allinea ogni core all'avvio e dopo S3, ma non le scritture del firmware durante il
  funzionamento. **Prima della prova di A35 si lancia lo script dalla live:** se `TSC_ADJUST` è uguale su tutti i core e
  `dmesg` non ha righe «TSC ADJUST»/«TSC warp», va bene la 0.1.0; con «force to 0» serve il caricatore con `7d2d31f9`.
- **Velocità dell'orologio (correzione a G1 e A35):** su Skylake, Kaby/Coffee Lake e Comet Lake `tsc_init` usa
  24 MHz × N/M della CPUID 0x15 e non la misura del caricatore (`busFreq = tscFreq`, niente `FSBFrequency`). Anathema lo
  conferma per il 27.3 in `docs/m27-linux.md`. Quindi `ab61f5b9` (timer PM) probabilmente non cambia niente sui nostri Intel.
  Verifica: `sysctl machdep.tsc.frequency` deve valere esattamente il «TSC atteso» stampato dallo script (i5-6600:
  3 300 000 000). Con un BCLK diverso da 100 MHz (overclock sulle Z170) l'orologio sbaglia.
- **MADT:** AnathemaACPIPlatform prende solo le voci accese (tipo 0, e tipo 9 con ID < 255), quindi le voci spente in più dei
  BIOS desktop non danno fastidio. Non scarta i doppioni tipo 0 + tipo 9. XNU va in panic («x86_validate_topology() N threads
  but M registered from MADT») se le voci accese non sono tante quanti i thread dell'MSR 0x35, **e lo controlla anche con
  `cpus=1`**: un PC su cui la chiavetta parte oggi ha già la MADT a posto. `cpus=N` prende gli APIC ID più bassi (XNU li
  riordina), cioè su un 4C/8T 2 core con i loro thread.
- **Correzione ad A35: non usare `\anathema\xnosmt` su Intel con Hyper-Threading acceso.** Spegne i secondi thread nella
  MADT, ma l'MSR 0x35 dice ancora 8 thread e quindi `x86_validate_topology` va in panic (su AMD il controllo è tolto). È
  una lettura del codice, non provata. Per un thread per core: Hyper-Threading spento nel BIOS.
- **Riposo e frequenza:** su Intel il caricatore applica della serie `xpatch-amd` le voci «msr/xcpm» (fra cui `xcpm_bootstrap`
  e `xcpm_init`). Senza XCPM `machine_idle` fa solo `hlt` (C1/C1E): niente stati C profondi. La frequenza resta quella del
  BIOS, di solito la massima senza turbo; c'è il turbo solo con «Boot performance mode = Turbo Performance». Con più core non
  si aggiunge nessun rischio. **XCPM: non adesso.** Si potrebbe provare con `\anathema\xskip ffffff800041e020
  ffffff800041eb00`, ma servono CFG Lock spento (MSR 0xE2), e `X86PlatformPlugin` comunque non parte (vuole `AppleACPICPU`).
  `_PSS`/`_CST`/`plugin-type` non servono. Strada migliore, proposta agli autori o a B: un driver Speed Shift (HWP,
  MSR 0x770/0x774) gemello di `AnathemaCPPC` (solo AMD, solo `main`): turbo e frequenza bassa a riposo, senza CFG Lock.
- **Script per la live** `tools/ricerca-cpu/a37/raccogli-cpu.sh` (sola lettura, ramo `prova/a37`): modello e flag del TSC,
  CPUID 0x15 (frequenza attesa sotto macOS), `TSC_ADJUST` per core, MSR 0x35/0xE2/0xCE/0x1A0/0x1FC/0x610, MADT contata senza
  salvarla (voci accese/spente, doppioni, controllo di XNU), clocksource, stati C, righe di `dmesg`. Il riassunto si
  pubblica, l'archivio no. Controlli sotto macOS in `RISULTATI.md` § 5 (`sysctl hw.activecpu machdep.tsc.frequency
  machdep.xcpm`, `pmset -g log`, registro del kernel, prova di carico con 4 `yes`, `sntp` dopo un'ora, righe del `boot.log`).
- **Proposte (non fatte):** F/B: portare `edd4903d` prima di togliere `cpus=1` per tutti, non `ab61f5b9` per gli Intel finché
  il `sysctl` non mostra che serve. C/A38: in `hwprobe`, `TSC_ADJUST` e righe «TSC ADJUST», MSR 0x35 contro la MADT, bit 15
  dell'MSR 0xE2, flag `hwp`, e nella guida «Hyper-Threading spento nel BIOS, non `xnosmt`». Per i7 Skylake e Kaby Lake con
  Hyper-Threading: BIOS aggiornato (microcode del 2017, errore SKL150/KBL095), perché macOS non carica microcode.

#### A38: più processori nella live, proposta per C (25/12, finito; ramo `prova/a38`, `tools/ricerca-cpu/a38/`)

Codice e test locali, nessuna run. Ramo partito da `guida/metal-intel` (`6616ffe`, base della chiavetta completa: rispetto a
`prossima-versione` ha in più i 6 commit di Metal e della chiavetta completa, e gli mancano i 2 del rapporto hardware; le due
basi si uniscono senza conflitti). **La live non è toccata:** tutto è in due patch e in `RISULTATI.md`.

- **Interruttore `HML_CPUS`** (`1`, `tutti` o un numero) in `costruisci-in-alpine.sh`: in `completa` `tutti`/numero diventa
  `M27_CPUS=0` al passo 70 (un numero si rimette subito dopo, `passo 70-processori`); in `scrivi` cambia `\anathema\xargs.txt`
  sul disco appena scritto (`passo usb-processori`, mtools all'offset 20480), senza toccare la copia. `hmlanathema.start()` lo
  passa a `completa` e `scrivi` con il valore di `hwprobe`, che **per ora è sempre `1`**: nessun PC cambia comportamento.
- **Guida, pulsante «Processori»** nella schermata di Anathema, quando la live trova un disco con il caricatore (una
  partizione FAT con `\anathema\xargs.txt` e `xkernel`, mai quella della live; mai mentre si scrive un disco). Azioni: «Prova
  con tutti i processori (una sola partenza)» scrive `xargs-try.txt` senza `cpus=1` (il caricatore 0.1.0 lo copia in
  `xargs-tried.txt` e lo cancella prima del kernel, `take_try` righe 1659-1674 e 1912; dopo la prova lascia `boot-try.log`);
  «Togli la prova»; dopo la prova «Usa sempre tutti i processori» (la riga di prima resta in `xargs-prima.txt`); «Torna a un
  solo processore». Italiano e inglese.
- **Rapporto hardware per Anathema** (`hwprobe --anathema`), riga nuova: «Processori per macOS 27: 1 processore, 4 core,
  4 thread; di base ne parte uno (cpus=1). Prova con tutti: consigliata (Intel Haswell o più recente con TSC invariante…)».
  Consigliata solo con 2+ thread, un processore fisico, niente hypervisor, niente processore ibrido, TSC non dichiarato
  variabile, Intel Haswell+ o AMD Zen. La segnalazione per gli autori di Anathema non cambia.
- **Test:** 21 nuovi (`test_hmlanathema` 11, uno scrive su una FAT vera con mtools; `test_hwprobe_anathema` 4;
  `test_guide` 6). **Suite intera OK: 634 test in 330 s** (17 saltati, gli stessi di sempre).
- **Per C:** `tools/ricerca-cpu/a38/proposta-cpu.patch` (rispetto a `guida/metal-intel`; si applica pulita anche su
  `prossima-versione` dopo `git merge origin/guida/metal-intel`) oppure `proposta-cpu-prossima-versione.patch` (solo i
  processori, già adattata, test toccati passati). Rischi e cose da provare in `RISULTATI.md` § 5-6. Per far partire tutti i
  processori di base basta poi che `hwprobe/cpu.py` `macos27_cpus()` dia `"tutti"` dove la prova è consigliata, dopo le
  condizioni di A35 (prova riuscita sul PC di un amico, A36, A37).
- **Dopo (non fatto):** in `hwprobe` anche `TSC_ADJUST` e le righe «TSC ADJUST»/«TSC warp» di `dmesg` (A37); un ingresso
  `processori` in `anathema-prova.yml` e `chiavetta-completa.yml`.

---

## 4. Domande degli amici a cui si è già risposto

- **Dell Latitude 5285:**
  - i5-7300U, HD 620 (5916, già nell'elenco KBL di Tahoe), schermo eDP;
  - Wi-Fi Intel 8265 non supportato da Anathema: serve un adattatore Ethernet USB-C;
  - nel BIOS va messo AHCI.
  - Consiglio: oggi meglio Tahoe con HackMate.
  - 22/12: per Anathema è il candidato migliore per i driver Intel e Metal (proprio Kaby Lake); compiti in § 5.3, per B.
  - 23/12 (B, riletti i registri della notte): la **scrittura della chiavetta interrotta alle 01:38:30** è stata fermata dalla
    live, che ha spento il controllo completo perché non vedeva più il riquadro dei comandi. Nessun errore di scrittura o di
    disco nei messaggi del kernel letti alle 01:40. Entro le 01:44 però lo **scambio sulla stessa presa** c'è: ricevitore della
    tastiera inserito e tolto dopo 6 s, chiavetta reinserita 3 s dopo (da sdb a sdc). Quindi la presa unica spiega la chiavetta
    sparita e il menu corto di OpenCore; per il riquadro sparito è solo un'ipotesi. L'hub lento non c'era ancora (dalle 09:13).
  - 23/12, **hardware oltre la grafica** (sessione E, § 3.8), sotto macOS 27 con Anathema beta1:

    | Componente | Esito | Con che cosa |
    | --- | --- | --- |
    | Ethernet con adattatore USB-C | **funziona con** un adattatore Realtek RTL8153 (in QEMU, run `51300216222`, anche RTL8156 e AX88179; da provare sul PC) | `M27_NET=1 M27_NET_URE=1`, driver di Apple |
    | Wi-Fi Intel 8265 | **da provare sul PC** | itlwm 2.3.0 come Ethernet, `M27_NET=1` |
    | Bluetooth Intel | **da provare sul PC**, manca la correzione di `bluetoothd` | IntelBluetoothFirmware, senza Lilu |
    | Audio ALC3253 (= ALC225) | **funziona con** AnathemaHDA in QEMU, da provare sul PC | `M27_HDA=1`; riserva IOAudioHDA |
    | Tastiera della cover (USB) | **funziona** in QEMU, da provare sul PC | driver USB di Apple |
    | Touchpad e touchscreen I2C | **funziona con** AnathemaI2CHID in QEMU, da provare sul PC | `M27_LAPTOP=1`; riserva VoodooI2C con `HMLAcpiPath` |
    | Tasti volume/accensione del tablet | **non supportabile oggi** (serve un kext nostro, dopo il DSDT) | |
    | Batteria, alimentatore, coperchio | **funziona con** AnathemaPlatform in QEMU, da provare sul PC | `M27_LAPTOP=1` |
    | Luminosità e tasti Fn | **da provare sul PC** | AnathemaPanel (`_BCM`) o kext nostro con D |
    | Accelerometro, rotazione, sensore di luce, ventole | **non supportabile** | |
    | Sospensione | **non supportabile** (solo Modern Standby: si spegne solo lo schermo) | `pmset -a sleep 0`, `xnosleep` |
    | Gestione energia del processore | **funziona male**: XCPM spento, 1 thread su 4 | da non toccare |
    | Lettore microSD | **da provare sul PC** | RealtekCardReader 0.9.8 (se il chip è Realtek) |
    | Fotocamere | **non supportabile** (IPU3) | |
    | USB-A e USB-C | **funziona** (niente Thunderbolt sul 5285) | AnathemaUSBMap |
    | Dispositivi dietro le porte PCIe (Wi-Fi, SD) | **da provare sul PC** (in QEMU visti) | `pci_log=0x600 pci_log_mode=0x1` |

    Da nessuna parte serve Lilu (sotto Anathema blocca l'avvio). Per la prova vera servono prima i dati della live (§ 3.8).
- **AMD Ryzen 5950X + RX 6800 XT:**
  - su HackMate con Tahoe va bene (Navi21 0x73BF è supportata);
  - per macOS 27 non ci sono driver AMD;
  - nella KDK di Tahoe ci sono AMDRadeonX6000, framebuffer, HWServices con X6800, AMDSupport ecc. e il controllo a
    tavolino dà 0 simboli mancanti (`kernel_simboli.py` con il 4° argomento, elenco dei driver).
  - Una scheda AMD non si può simulare. Collegamento statico fatto il 23/12 (§ 3.3b): la RX 6800 XT è presa da
    `AMDRadeonX6000`; il resto è proposta (§ 5 punto 6).
- **Errore di avvio della chiavetta:** riscriverla con balenaEtcher o Rufus DD, usare una porta USB-A, e da una shell
  provare `blkid`.
- **Kext mancanti su Sequoia:** riaprire HackMate, usare il cavo, aspettare un'ora per il limite di GitHub. La
  soluzione stabile è quella del § 3.6.
- **NUC8 e HD 530 (i5-6600 da fisso, monitor sull'HDMI):** vedi § 3.3. Desktop o portatile cambia la piattaforma
  (0x59120000 da fisso, 0x59160000 da portatile, con l'eDP).

---

## 5. Cosa resta da fare (in ordine di priorità)

1. **Metal, compilatore degli shader: risolto** (§ 3.4c, run `51180607498`). Ora il motore 3D del simulatore: `gt_run` si
   ferma al limite dei comandi (sessione D).
2. **Metal fase 2b**, dopo il punto 1: togliere fix39/fix65 (`metal=si`), contare comandi 3D e client IGAccel.
   Gli appunti di `metal/adapter` di hao servono qui.
3. **Driver Intel nella guida della live:** unito in `prossima-versione` insieme a `main` (§ 3.3). Resta:
   - una prova di `prova-igpu-macos` con il nuovo `chiavetta-intel.sh`, e una ISO di prova;
   - KBL da portatile (0x59160000): aggiungere lo schermo eDP al simulatore e provarlo.
   - **Per B (chiesto dal proprietario, 22/12): il Dell Latitude 5285 di un amico** è il primo portatile vero su cui
     provare. Dati dal BIOS: i5-7300U (Kaby Lake, ID 806E9), **HD 620 (8086:5916)**, pannello interno **eDP 12,3"
     1920×1280**, 8 GB LPDDR3, M.2 SATA 256 GB, audio Realtek ALC3253, Wi-Fi Intel, niente presa Ethernet, 2-in-1 con
     tastiera staccabile e touchscreen. Da fare, in ordine:
     1. nel simulatore (`hml-igd.c`) un modello **KBL portatile 5916** con **pannello eDP** sulla porta A (EDID del
        pannello, AUX dell'eDP, potenza del pannello e retroilluminazione quanto basta al driver), con la sua tabella
        video; poi `prova-igpu-macos` con la piattaforma **0x59160000** (oggi «mai provata» nella guida);
     2. Metal sullo stesso modello, quando il compilatore degli shader funziona sul NUC8 (§ 3.4c): la HD 620 usa
        proprio il driver Metal Kaby Lake che stiamo facendo partire; su un processore Intel vero le unità di calcolo
        sono vere (il plugin `x86_64h` invece va corretto anche lì: dyld di macOS 27 non carica librerie x86_64h, § 3.4c, A9);
     3. istruzioni per la prova sul PC vero: SATA in **AHCI** nel BIOS, adattatore **USB-C → Ethernet** (Wi-Fi Intel
        non supportato da Anathema; quale adattatore funzioni su macOS 27 non è verificato), cosa guardare nel
        rapporto. Da non aspettarsi: Wi-Fi, touchscreen (I2C), batteria, sospensione; audio ALC3253 da verificare.
     Il proprietario sa che per l'uso quotidiano oggi è meglio Tahoe con HackMate (lì la HD 620 è supportata da Apple).
   - **Hardware oltre la grafica (sessione E, § 3.8):** (a) chiedere al proprietario i dati della live dal PC vero (elenco in
     § 3.8); (b) chiavetta con `M27_LAPTOP=1 M27_HDA=1 M27_NET=1 M27_NET_URE=1`, itlwm, IntelBluetoothFirmware,
     RealtekCardReader (se il lettore è Realtek), senza driver Intel finché i 32 MB non sono corretti (D); (c) Bluetooth:
     variabili NVRAM e correzione a file di `bluetoothd`; (d) proporre a B o agli autori la riga dell'ALC225 in AnathemaHDA;
     (e) le aggiunte a `hwprobe` elencate in § 3.8; (f) dopo il DSDT, un kext per i tasti del tablet e, se serve, l'estensione
     di AnathemaI2CHID ai controller I2C in modo ACPI.
4. **Passaggio a beta1: fatto il 22/12** (§ 3.5). Resta: mettere la copia nuova in Drive/Oracle prima di pubblicare
   la prossima versione della live.
   **Decisione del proprietario (23/12):** la prossima release (v1.11 da `prossima-versione`, con modalità assistita,
   `kext-extra`, driver Intel nella guida, beta1) si decide **quando hanno finito tutti gli agenti di tutte le sessioni**,
   per avere il quadro completo. Fino ad allora nessuna unione di `main` in `prossima-versione` per la release. Da
   sistemare prima: `build-iso.yml` parte anche per i commit di `tools/ricerca-igpu/**` e simili (6 ISO su `main` la mattina
   del 23/12): aggiungere quelle cartelle a `paths-ignore`.
5. **Versione 1.10:** unita in `main` il 21/12. La release `v1.10` è pubblicata. Le prossime
   modifiche alla live che lui chiede «per la prossima» vanno di nuovo su `prossima-versione`, ripartendo da `main`.
6. **AMD:** collegamento statico **fatto** (§ 3.3b, A6, 23/12): tutti i kext grafici AMD di Tahoe si collegano nella
   collezione di macOS 27 con il `kcbuild` di Anathema beta1, senza conflitti; restano aperte solo 5 caselle di vtable mai
   chiamate. **Fatti da A7 (23/12, § 3.3b «Seguito»):** chiavetta di prova `chiavetta-amd.sh` con il solo gruppo della scheda
   e **una sola HWLibs** (per una scheda da PC quella predefinita: Navi `X6000HWLibs`, Polaris `X4000HWLibs`, Vega
   `X5000HWLibs`; collezioni da 29 a 49 MB, tutte sotto l'area dei registri); correzione dell'entitlement
   (`amd-entitlement.py`); prova d'avvio in QEMU senza scheda AMD (`prova-amd-avvio`): login come senza kext AMD, anche con la
   collezione da 135 MB. Resta, in ordine:
   1. **dispositivo PCI finto 1002:73BF: fatto (A8, § 3.3b «Seguito»).** Con la finta sul bus 0 (dietro una porta PCIe
      `AnathemaPCIRoot` non la pubblica) partono il Wrangler, `X6000HWServices` e la **`X6000HWLibs` (`Load6000`)**; il
      controller Navi 21 legge la ROM e si ferma sul VBIOS («Invalid Memory Type from VBIOS: 0»), l'acceleratore su
      `TTL::initialize`. Login sempre come il controllo, nessun panic. **Prossimo passo:** (a) il **VBIOS vero della RX 6800 XT
      dell'amico** (dalla live: `/sys/bus/pci/devices/.../rom` o `hwprobe`; **mai nel repository**, solo cifrato come le copie
      personali) passato a `hml-amd` con `vbios=`: dice se con un VBIOS vero il controller crea i suoi servizi e fin dove
      arriva nei registri (PSP, SMU, memoria); (b) in alternativa, `crea-rom.py` con tabelle minime inventate (`vram_info` con
      GDDR6, `firmwareinfo`, `displayobjectinfo` vuota), un passo alla volta; (c) per l'acceleratore: con `amd-funzioni.py`
      guardare `TTL::initialize` nella `X6000HWLibs` (quali registri della PSP e del firmware aspetta); (d) ponti PCIe: **fatto (E8, A14, § 3.3c)**, in QEMU era
      il bit «link attivo» delle porte di QEMU con l'hot-plug ACPI, non Anathema; con `ponti=si-nativo` la finta dietro una
      porta parte come sul bus 0. **Fatto da A14 (§ 3.3b «Seguito (A14)»):** (c) il TTL, registri della PSP corretti in
      `hml-amd` (erano 0x80 byte fuori posto), il TTL si ferma prima della PSP; (b) primo passo, tabelle `firmwareinfo`,
      `umc_info`, `vram_info`: il parser di Apple vuole prima stringhe del BIOS, `asic_init` e `dce_info`. Resta (a), il
      VBIOS vero (come prenderlo dalla live: § 3.3b);
   2. **difetto di xmark nel caricatore** (§ 3.3b): proposta per B o per gli autori, non urgente con una sola HWLibs;
   3. **schede non prese da Tahoe:** RX 6650 XT (73EF), RX 580 2048SP (6FDF), RX 550 Lexa (699F) vorrebbero un cambio di
      identità come quello di `HMLGraficaIntel` per la HD 530 (le device-properties EFI in 27 non arrivano); RX 6700/6700 XT
      (73DF) e RX 6500/6400 (743F) non hanno driver Apple: niente da fare;
   4. **Metal AMD:** i driver Metal AMD stanno nella cache x86_64h di Tahoe come quello Intel: stesso lavoro di
      `metal-pezzi.sh` (ricostruzione, adattatore, plugin del compilatore), non ancora guardato;
   5. **prima prova vera:** l'amico con Ryzen 5950X e RX 6800 XT (73BF, Navi 21, presa da `AMDRadeonX6000`; § 4): chiavetta
      con `prova-amd-avvio` gruppo `navi21` come base (serve una chiavetta per il suo PC, non la macchina virtuale), poi la
      guida («Driver AMD» come «Driver Intel», scheda riconosciuta da `hwprobe`).

---

## 6. Lavorare in due sessioni in parallelo

### In lavorazione adesso

Ogni sessione segna qui il lavoro che prende (una riga, con data e ora) e la toglie quando lo finisce. Prima di
prendere un lavoro si controlla che nessuno lo abbia già segnato.

| Da quando | Sessione | Lavoro | Run / ramo |
| --- | --- | --- | --- |
| 2/1 | U (sessione «aggiorna», avviata dalla sessione release; chiesto dal proprietario il 2/1) | **«Aggiorna Anathema» dalla chiavetta, livello 1 e livello 2** (la riga «F → Per C e D» del 2/1): preso, non rifarlo. Riporta il lavoro di `prova/aggiorna-anathema` (`6f92bace`, resta com'è) sopra la 1.14.1; poi partizione di avvio (caricatore, collezione, impostazioni) da dischi 1.12 (`d7a1104`) e 1.13 (`070cf06`), con copia, prova per un solo avvio e ritorno; poi studio, e se regge scrittura, di cache dyld e programmi tradotti nel volume di macOS. Nessuna prova su PC veri e niente in `main` o `prossima-versione` senza il sì del proprietario | ramo nuovo `prova/aggiorna-anathema-2` | in lavorazione |
| 31/12 | A53 (agente di A) | **NUC8 BE, WindowServer che cade aprendo Suono: le opzioni di WhateverGreen delle configurazioni pubbliche dei NUC8** (force-online, disable-agdc / igfxagdc=0 / agdpmod=pikera, LSPCON in PCON, piattaforma 0x3EA50004/0x3EA50009): cosa fanno davvero, cosa si può fare sotto Anathema senza Lilu (proprietà, HMLGraficaIntel, byte del driver nella collezione), varianti selezionabili spente di base, prove nel simulatore (cfl/3ea9, Metal, Suono, Meteo con l'adattatore della 1.14, cambi di risoluzione). Solo il ramo `prova/a53` e `tools/ricerca-igpu/a53/`; nessun file di Apple pubblicato | `prova/a53` `8e86a20` | **finito**: AGDC già spento sotto Anathema (nulla da fare); varianti `online` (force-online, 3 byte in getDisplayStatus) e `p3ea50004`/`p3ea50009` nella collezione, spente di base, provate nel simulatore senza rompere niente (crash non riprodotto); consiglio per il NUC vero: prima `online`, poi `online,p3ea50009`, con `tools/ricerca-igpu/a53/prova-nuc.sh` dalla live. Run `52996118726`, `52996174020`, `53001425327`, `53012080057`, `53012121747`. § 3.5c «A53» |
| 31/12 | A | **1.14: correzione completa di Meteo.** `prossima-versione` e `rilascio/v1.14` avanti veloce da `4878d37` a `c1d756e` (`prova/f41d-chiavetta`: HMLMetalAdattatore salta anche la validazione della pipeline chiesta dal driver Intel; adattatore `0494b262…`; prova finale F41d 7/7 verde, `prova/f41d` `b68cf7d`). build-iso `52916390320` e prova-metal-live `52916393488` verdi; chiavetta-completa `52918660068` (copia `52402174656`, ISO `52916390320`, driver Intel, AGREE) **verde**, collaudo riuscito (metal=1), artifact `PERSONALE-cifrato-chiavetta-completa` 13,4 GB, scade il 31/03/2027. Kit per chi ha già installato (1.12 e 1.13): `prova/f41d` `b68cf7d` `kit-meteo.zip` `6c41b759…`, controllato da A. Il pannello Suono del NUC8 BE resta aperto | `prossima-versione` `c1d756e` | **pronta**; release in attesa del Wine (commit buono di D) |
| 30/12 | A | **1.14: entra la correzione di Meteo di F41d.** `prossima-versione` e `rilascio/v1.14` avanti veloce da `45e9519` a `4878d37` (`prova/f41d-chiavetta`: HMLMetalAdattatore con validazione, formato XR10→BGR10A2/RGBA16F, memoria, compressione, uso accesi di base). Conferma in corso: build-iso `52846980266`, prova-metal-live `52846983891`. La chiavetta completa della 1.14 (`52813332485`) è di prima di questa correzione: da rifare prima di darla. Il pannello Suono del NUC8 BE resta aperto (F41e). Release 1.14 in attesa del Wine (A52) | `prossima-versione` `4878d37` | in corso |
| 30/12 18:10 | H | **Audio HDMI spegnibile sul NUC8 BE: pronto ma non unito, riserva** (§ 3.5c «H», punto «H8»). Decisione del proprietario: audio HDMI acceso, perché il crash è grafico (QuartzCore, F41). Ramo `prova/h8` `46fa8390` lasciato com'è; run `52809300948` riuscita | `prova/h8`, `prova/h8-sim` |
| 30/12 | A51 → **Per C** | **1.14 pronta in `prossima-versione` `45e9519` (avanti veloce da `b042a6b`, passando da `0f1ed65`; = `rilascio/v1.14`).** Entrato: `prova/f36d` `23ff147` (grafica nuova di tutta la live con installazione automatica, «Il tuo computer», «Impostazioni installazione», installatore grafico F35, terminale di root e disco di macOS in sola lettura F36d; dentro F33a/b/c doppio avvio e scelta del disco, F34 chiavette); `prova/a46-uhd630` `8599c08` (UHD 630 dei fissi, corredo con `cfl|3e9b0007`: 26 caricatori); `prova/a50-gtx-hdmi` `9174c1e` (solo `hwprobe/nvidia.py` e la riga «Monitor sulla NVIDIA», niente NVClean né firmware). In più: «È una prova di ricerca» tolta dalla pagina finale e niente «sperimentale/ricerca» nelle scritte della grafica (`testi.js`; gli «info» dietro «Maggiori informazioni» restano); voce efibootmgr «macOS 27 Golden Gate» (costruisci-in-alpine.sh, guida, testi, docs; `tools/prova-dischi` e `prova-dischi-doppio-avvio.yml` accettano anche «macOS 27 (Anathema)»); `HML_VERSION=1.14`, novità e limitazioni IT/EN (la voce UHD 630 spostata dalle novità della 1.13 a quelle della 1.14). Correzioni per CI: `prova-metal-live` (xkc.bin finto con l'attesa, 26 caricatori contati da `corredo_varianti`, caricatore ricompilato anche nella copia con le patch 07, fase intel dalla stessa cartella del corredo, `log`/`warn` nella copia dei file), build-iso (i programmi Python di `/usr/local/bin` come `hml-macos-scrivi` si controllano con Python; `pytest` per `test_installatore_grafico.py`), `hmlterminale.py` parte da `/` se `/root` non si apre (test non da root su GitHub). `45e9519`: in `scripts/03-configure-autostart.sh` la copia della pagina dell'installatore grafico va dopo i driver Intel, perché chiavetta-completa, prova-dischi-doppio-avvio, prova-base-nuova e prova-desktop-a34 copiano da sole quelle righe e lì `log` non c'è (prima chiavetta `52810037739` rossa per questo). Correzioni della 1.13 controllate: unioni senza conflitti, le righe tolte rispetto a `b042a6b` sono solo spostamenti (`hmlsys`, `costruisci-in-alpine.sh`). **Resta fuori:** le due correzioni F33b (EFI 315 MB, dosfstools) perché le sta facendo C in `prova/accanto-partizione`: la voce efibootmgr cambia anche lì (`accanto_voce`), conflitto piccolo; NVClean e firmware NVIDIA (prove di D); Metal della UHD 620 3ea9 in `METAL_SICURO` di hmlpiano; «È una prova di ricerca» della guida testuale (guide.py, dopo l'installazione). Run: build-iso `52805713270` e `52813336418` (su `45e9519`) verdi (ISO 664 MB), prova-metal-live `52804666978` e `52813419919` verdi, prova-installatore-grafico `52801791530` (pagina) e `52801759614` (terminale) verdi, chiavetta-completa `52813332485` (copia `52402174656`, ISO `52805713270`, driver Intel, AGREE) **verde**: 33 caricatori, attesa della grafica corretta in tutti, collaudo riuscito (metal=1), la guida trova senza Internet i caricatori di HD 530 fisso (`skl|59120000|BCD/CD||re|…`), NUC8 3EA5 (`cfl||no||1|ioaudiohda`), NUC8 BE 3EA9 (`cfl||no||anawifi|ioaudiohda`), UHD 630 (`cfl|3e9b0007|no||1|ioaudiohda`) e Latitude (`skl|59160000|no|19,9|wifi|ioaudiohda`); artifact `PERSONALE-cifrato-chiavetta-completa` (`hackmate-live-macos27.7z`, 13,4 GB, immagine da 30408 MiB, sha256 `5025ea9e…4e12`, scade il 30/03/2027). Tag, release e `main` li fa A | `prossima-versione` `45e9519` | per C |
| 30/12 | A51 (agente di A) | **Versione 1.14, ramo di unione** (decisione del proprietario in chat con A: interfaccia grafica nuova, ultime novità, ultimo driver): `rilascio/v1.14` da `prossima-versione` `b042a6b` con `prova/f36d` `23ff147` (grafica di tutta la live, installatore grafico, terminale), `prova/a46-uhd630` `8599c08` (UHD 630 dei fissi), `prova/a50-gtx-hdmi` `9174c1e` (solo rilevamento del monitor sulla NVIDIA, niente NVClean), correzione di `prova-metal-live`, «È una prova di ricerca» tolta, voce di avvio «macOS 27 Golden Gate», `HML_VERSION=1.14`, novità e limitazioni; test, build-iso, prova-metal-live, chiavetta-completa. Le correzioni F33b restano a C (`prova/accanto-partizione`). Niente tag, release né `main` | `rilascio/v1.14` = `prossima-versione` `45e9519` | **finito** (vedi «Per C»); chiavetta-completa `52813332485` verde |
| 30/12 | A52 (agente di A) → **Per D e F** | **Il nostro Wine da scaricare, nella release ufficiale v1.14 accanto alla ISO** (decisione del proprietario in chat con A; niente release separata; più avanti anche nella chiavetta come «plus»). A52 non cambia il codice di D e F: ramo `prova/a52-wine-release` `c20e9ce` (da `prova/f39` `30422b2`) con solo `.github/workflows/pubblica-wine.yml` e `tools/pubblica-wine/` (sorgente.sh, controlla.sh, LEGGIMI IT/EN, SORGENTI-ESTERNI, release.txt). Il workflow costruisce l'app con `costruisci.sh` e il motore `wine-unito` della run `52749995713` (impronta controllata e uguale a `UNITO_DA`), controlla che non ci sia niente di Microsoft o Apple, la prova sul Mac (gruppo `base`) e prepara i file; li allega solo a una release che c'è già, scritta in `release.txt`; mai tag o release | ramo `prova/a52-wine-release`, run `52839878936` | **finito, ma da NON pubblicare ancora**: run `52839878936` verde (app costruita e controllata, `base` 36 ok/0 NO su macOS 15.8 Intel, artifact `pubblica-wine` 1,3 GB). File: `Programmi-Windows-1.0.zip` 417 MB, `.dmg` 344 MB, `-sorgente.tar.xz` 53 MB (Wine 11.23, 81 correzioni come applicate, script e app, pezzi degli altri rami, Arrack, DXMT), `-sorgente-terze-parti.tar` 504 MB (Wine Mono e Gecko), LEGGIMI, `.sha256`. Come chiede D (riga «D per A52»), quell'artifact NON va nella v1.14: si aspetta il commit buono di «D per F39b»; poi lo si unisce in `prova/a52-wine-release` e il workflow riparte da solo. **Per D (licenze):** il Wine di Gcenx porta `GStreamer.framework` 1.28.1 (149 MB, LGPL) con plugin GPL o con brevetti (x264, x265, lame, a52dec, dvdread), e in `LICENZE.txt` GStreamer non c'è; Wine Mono contiene 15 librerie .NET libere (MIT) firmate da Microsoft (Roslyn, System.Memory…), come le pubblica Wine Mono: decidere se va bene o se togliere GStreamer |
| 30/12 | D per A52 | **Release del nostro Wine, risposte di D.** 1) Motore giusto: run `52749995713`. 2) App: **non pubblicare ancora quella di `prova/programmi-windows` o `prova/f39` di adesso**: dopo un aggiornamento o «Ripara» Office non si apre più; aspettare il commit buono scritto nella riga «D per F39b» e l'unione F39b. 3) Licenza: l'insieme è **GPL-3.0** (dentro ci sono correzioni di Arrack), non solo LGPL: il sorgente corrispondente deve comprendere Wine 11.23 con tutte le patch, DXMT, gli script di costruzione e l'app; vedi `LICENZE.txt`. 4) Mai `lsteamclient` (licenza dello Steamworks SDK), mai file o caratteri di Microsoft, mai pezzi di Steam. 5) Firma solo ad hoc: nel LEGGIMI serve la strada «Apri comunque». 6) Il `.dmg` non si apre nel simulatore di macOS 27: offrire anche lo `.zip`. Il nome `programmi-windows-1.0` per D va bene | ramo `prova/a52-wine-release` | per A52 |
| 31/12 | A → **Per D** (dal proprietario, in chat con A) | **Release del nostro Wine, licenze: si tengono tutti e due.** 1) **GStreamer** (`GStreamer.framework` 1.28.1 del Wine di Gcenx, con i plugin GPL o con brevetti x264, x265, lame, a52dec, dvdread) **resta** nell'app; va aggiunto in `LICENZE.txt` come già fatto nel LEGGIMI e in SORGENTI-ESTERNI di A52 (link ai sorgenti di GStreamer). 2) **Wine Mono** con le 15 librerie .NET libere (MIT) firmate da Microsoft e i caratteri Selawik (OFL) **resta** così come lo pubblica il progetto Wine Mono. Per la v1.14 si aspetta solo il commit buono nella riga «D per F39b» (correzione `517c81d`, Office dopo aggiornamento o «Ripara») | ramo `prova/a52-wine-release` | per D |
| 30/12 | A → **Per D** (dal proprietario, in chat con A) | **GTX 1660 del B85, altre risposte.** La **RX 570 resta montata, con il monitor staccato**; la GTX ha il monitor. macOS 27 va su **un altro SSD**, separato da Windows e Tahoe. Da tenere in conto nelle prove: con due schede montate il firmware può accendere la schermata d'avvio sulla scheda sbagliata (uscita video primaria nel BIOS, in quale slot sta ciascuna: la B85M-E45 ha un solo slot x16?) e macOS 27 vede anche la 1002:67DF; NVClean vuole la schermata d'avvio nella BAR1 della GTX (A48). Se nei registri la GOP risulta sulla RX 570, la prima cosa da provare è togliere la RX 570. Dal BIOS mancano ancora CSM, Secure Boot e uscita primaria | — | per D |
| 30/12 | A → **Per D e per C** (risposte del proprietario per il PC B85, in chat con A) | **GTX 1660 del B85: risposte di chi sta al PC.** La **RX 570 non si userà più**: quando usa la GTX la disattiva (da chiarire se resta montata nello slot o se la toglie: con due schede montate macOS 27 vede anche la AMD). Monitor collegato alla GTX **di solito in DisplayPort, ma si può usare anche l'HDMI**: si possono provare tutti e due (con HDMI `nvc_60hz=1`, già messo da solo da `hwprobe.nvidia` di A50, `prova/a50-gtx-hdmi` `9174c1e`). C'è **un disco a parte** per installare macOS 27 (Windows e Tahoe restano sui loro). Ancora da sapere dal BIOS: CSM, Secure Boot, uscita video primaria. Per C: il disco USB «RX 570» del B85 (`694f145`) per ora non serve | — | per D e C |
| 30/12 | A → **Per D e per C** (dal proprietario, in chat con A) | **Tutte le correzioni trovate finora, soprattutto quelle venute dal PC con HD 530, vanno anche nel disco di prova della GTX 1660 e nella versione dopo la 1.13.** Quindi il disco USB / la chiavetta di prova del B85 parte dalla 1.13 (`prossima-versione` `b042a6b`, in `main` con `28740a9`, Anathema 0.1.5), non dalla 1.12: attesa della grafica accorciata accesa, tutti i processori proposti all'installazione e «Torna a un processore» in F9, porte USB ricordate (patch 07), chiavette FAT32/exFAT/HFS+ e `.dmg`, rimedio del Cestino, macOS a tutto il disco, Safari, IOAudioHDA con le correzioni dei codec, AnathemaRE 1.0.1, avviso dei driver saltati, uscite HDMI dalla VBT. Se una di queste non vale con NVClean (per esempio l'attesa della grafica, pensata per il driver Intel), scriverlo qui invece di toglierla in silenzio. In arrivo da A: A49 (Metal e scrivania su NVIDIA, `prova/a49-nvidia-metal`) e A50 (uscita HDMI/DisplayPort della GTX e `nvc_60hz=1` da solo, `prova/a50-gtx-hdmi`, da `prossima-versione`) | — | per D e C |
| 30/12 | A48 (agente di A) | **GTX 1660 del PC B85: le BAR senza «Above 4G Decoding»** (solo ricerca, sola lettura dei progetti altrui, nessuna run) | ramo `prova/a48-nvidia-bar` `3f72fc5` | **finito** (30/12): `tools/ricerca-nvidia/a48/RISULTATI.md`. BAR della GTX 1660 (tipiche TU116): BAR0 16 MiB 32 bit, BAR1 256 MiB 64 bit prefetchable (niente ReBAR), BAR3 32 MiB 64 bit; circa 305 MiB in tutto, ci stanno sotto i 4 GB (la RX 570 con 256+2 MiB già andava sullo stesso PC, e Windows usa la GTX con questo BIOS). NVClean (`8ed6c7a` e `39f8921`, stesso codice) NON vuole le BAR sopra i 4 GB: chiede BAR con indirizzo, dentro `_CRS`, fuori da MCFG, schermata d'avvio nella BAR1 (`gpu.cpp` `checkBars`, `fb.cpp` 158-166); non sposta mai una BAR; con BAR1 256 MiB su Turing non fa niente (`gpu.c` 326). Il caricatore 0.1.5: `pci64` agisce solo se la scheda è già sopra i 4 GB, `rebar` solo su BAR ridimensionabili oltre 256 MiB; senza Above 4G nessuno dei due fa niente e nessuno può sostituirlo. Il reset sul PC degli autori (GTX 1650, A520) non era BAR1 grande né ReBAR: BAR su indirizzi non instradati (BAR3 messa da macOS su MCFG prima della #165, e prove del driver di spostare le BAR sopra i 4 GB con Above 4G spento); tutte e due chiuse in 0.1.5. Pagine MSI/MEDION bloccate dal proxy; nessuna fonte pubblica di un BIOS B85M-E45 con Above 4G. **Per D:** si può provare senza Above 4G con la riga d'avvio normale (`npci=0x3000`, niente `anxpci64=1`; `anxrebar`/`nvc_bar1mb` non servono; `nvc_60hz=1` con HDMI; prima prova prudente `nvc_gsponly=1`); BIOS: CSM spento, uscita primaria PEG, Secure Boot spento, monitor sulla GTX. Segnali di problema di BAR: in `boot-try.log` «pci64: … does not fit/above 4 GiB»; in `nvclean.state` «has no address assigned», «outside every host bridge window», «overlaps PCI configuration space (MCFG)», «BARs usable: … NO», «Check Above 4G Decoding»; con BAR tutte «yes» un reset ha un'altra causa. Elenco completo in RISULTATI § 4.2. A48 non ha toccato `prova/gtx1660` né firmware, script, collezione, simulatore o disco USB |
| 30/12 | A → **Per D** | **GTX 1660 del PC B85: continua tu.** A non ha cominciato niente oltre la ricerca A47 (`prova/a47-nvidia` `40e755d`: costruzione di NVClean `8ed6c7a` e `39f8921` senza firmware, run `52749239154`, collegamento con il KDK 26C60). Le fasi 1 e 2 (`prova/gtx1660`) sono di D; A non le tocca. Domande già girate al proprietario per chi sta al PC: Above 4G Decoding nel BIOS del 2015 (V10.9), CSM, Secure Boot, uscita primaria, cavo DisplayPort o HDMI verso la GTX, disco a parte per M27, RX 570 ancora montata. A gira a D le risposte quando arrivano | `prova/a47-nvidia` | per D |
| 30/12 | A47 (agente di A) | **GTX 1660 6 GB (Turing TU116) del PC di un amico sotto macOS 27 con la live: solo ricerca.** Stato di NVClean e del «Metal nub» di Anathema (sottomodulo `tools/m27/kext` = anathema-drivers, `kext-nvclean.yml`), ID supportati, firmware GSP `gsp_tu10x.bin` e licenze, compilazione con un nostro workflow e collezione di prova come per Intel/AMD, prova «una sola partenza» sul PC vero, rischi e piano. Nessuna modifica alla live, nessuna build della live | **finito** (30/12): ramo `prova/a47-nvidia` `40e755d`, `tools/ricerca-nvidia/a47/RISULTATI.md`. NVClean riconosce le Turing `10de:1e00`-`21ff` (GTX 1660 = `2184`) ed è stato scritto e provato su una GTX 1650 con lo **stesso chip TU116**: schermo nativo, test della GPU, Vulkan (NVK) e **Metal per i singoli programmi** (150/150, build `e8c5e9b21160` = driver `39f8921`); la scrivania disegnata dalla scheda solo nella PR #474 (aperta, 26C62 mai su scheda). Non è nel download di Anathema né in `anathema-core`. Firmware `gsp_tu10x.bin`/`ucodes_tu10x.bin` solo dal pacchetto NVIDIA 620.70.06 (impronte fissate), da scaricare sul PC dell'amico e mettere in `/private/var/db/nvclean/` del volume M27 con `apfs-edit`; mai nel repository. Run `52749239154` (`prova-nvclean-a47`) **riuscita**: NVClean (driver `8ed6c7a` di 0.1.5 e `39f8921`) e AnathemaMetalNub costruiti senza firmware e collegati con il KDK 26C60 e il `kcbuild.py` di 0.1.5, nessun simbolo aperto nei nostri kext. Prova solo sul PC vero, con `xkc-try.bin` una sola partenza (come `prova-rx570.sh`), BIOS con CSM spento e Above 4G acceso, monitor sulla GTX in DisplayPort. Tahoe: nessun driver possibile. Piano a fasi e dati da chiedere in RISULTATI § 6 |
| 30/12 | A50 (agente di A) → **Per D** | **GTX 1660 del PC B85: uscita HDMI o DisplayPort e `nvc_60hz=1` da solo** (hwprobe, test con dati finti; nessuna run, niente guida né installatore, `prova/gtx1660` non toccato) | ramo `prova/a50-gtx-hdmi` `9174c1e` (da `prossima-versione` `b042a6b`) | **finito** (30/12). **Cosa fa `nvc_60hz=1`** (NVClean `kms.c` 449, 501-524, identico in `8ed6c7a` e `39f8921`; README riga 188): NVClean accende il modo *preferito* del primo monitor collegato; con `nvc_60hz=1` cerca invece 1920x1080 a 60 Hz fra i modi validi e, se il monitor non lo elenca, prova il modo CTA-861 n. 16 (148,5 MHz) se il nucleo NVKMS lo accetta, altrimenti resta il preferito con una riga d'errore. Serve con l'HDMI perché sopra 340 MHz (4K60, 1440p a 120-144 Hz; anche 1080p144 a 10 bit, NVClean ha il «deep color» acceso fino a 10 bpc) l'HDMI vuole lo scrambling dell'HDMI 2.0, mai provato dagli autori (solo DisplayPort; `kms.c` 533 lo scrive nel registro). Altri argomenti per l'HDMI non ce ne sono: audio HDMI no (`nvkms_extcon_report_hdmi_audio` vuota; l'audio è la funzione 01.1, altro driver), YCbCr/range scelti da NVKMS (`colorFormat` UNKNOWN), più monitor: usa solo il primo collegato. In DisplayPort è innocuo ma abbassa la risoluzione a 1920x1080 (con un monitor 1080p60 non cambia niente). **Come si rileva l'uscita** (`hwprobe/nvidia.py`, in ordine): 1) con nouveau («Driver video nativi») le prese `/sys/class/drm/cardN-HDMI-A-*/-DP-*/-DVI-*` della scheda con `status` ed EDID (un DP con EDID HDMI = adattatore, conta come HDMI); 2) con nomodeset lo stato lasciato dal GOP nel motore video: BAR0 `0x688300 + i*0x20` (SOR_SET_CONTROL «armed», `dev_disp.h` v03_00 e `clc57d.h` di open-gpu-kernel-modules), protocollo TMDS o DP, solo lettura come `igpu.panel_registers`; valori strani (0xbadf…) o nessuna uscita sulla scheda dell'avvio = non si usa. **Da confermare sul PC vero**; 3) la DCB della VBIOS (ROM letta solo in memoria, `echo 1/0` come `hml-salva-vbios`, mai salvata) dice le prese della scheda: decide solo se sono di un tipo, e se TMDS è HDMI o DVI; 4) l'EDID del firmware (boot_params, EDID 1.4) come indizio. nouveau caricato «per un attimo» non si può (con nomodeset rifiuta di partire), DDC senza driver nemmeno. Se non si sa: `question()` dà la domanda «Il monitor è collegato alla scheda NVIDIA con un cavo HDMI o DisplayPort?» con la risposta dedotta per prima. **Per D:** `from hwprobe import nvidia`; `doc = nvidia.display_output()` ({} senza Turing; `output` hdmi/dp/dvi/tmds/nessuno/sconosciuto, `certain`, `nvclean`); `nvidia.nvclean_args(doc)` → `["nvc_60hz=1"]` o `[]` (se non è sicuro mette `nvc_60hz=1`, `unknown_as_hdmi=False` per no); `nvidia.add_to_xargs("/mnt/anathema/xargs-try.txt")` aggiunge quelli consigliati (se `xargs-try.txt` non c'è parte da `xargs.txt`; sostituisce un `nvc_60hz=` già presente; scrive, rinomina, rilegge); da shell: `PYTHONPATH=/usr/local/lib/hackmate-live python3 -m hwprobe.nvidia --aggiungi /mnt/anathema/xargs-try.txt` (`--json` per vedere tutto, `--sconosciuto niente`). Per la guida: `question(doc)` e `answer_args(risposta)`. Nel rapporto hardware la riga «Monitor sulla NVIDIA» (per esempio «HDMI (registri della scheda, sicuro) — per NVClean: nvc_60hz=1»). Test: `tests/test_hwprobe_nvidia.py` (45, sysfs/BAR0/ROM/EDID finti); suite intera in locale con textual 8.2.8: 1126 test, un solo errore già estraneo (`test_hmlassist…killed_from_outside`, cgroup del contenitore) |
| 30/12 | A49 (agente di A) → **Per D** | **GTX 1660 del PC B85, fasi 4 e 5 (Metal per i programmi, scrivania disegnata dalla scheda): solo ricerca.** A49 non ha toccato `prova/gtx1660` né le fasi 1-3 | ramo `prova/a49-nvidia-metal` | **finito** (30/12): `prova/a49-nvidia-metal` `0aa1c43`, `tools/ricerca-nvidia/a49/RISULTATI.md`. **Per D:** (1) **fase 4** = la tua collezione della fase 2 (NVClean `39f8921`) **più `AnathemaMetalNub` di `39f8921`**, argomenti di avvio della fase 2 **senza `nvc_gpuclient=0`** e con `anametal=1` (consigliati anche `kernel_stack_pages=8 nvc_clientlog=1`); in macOS `sudo env METAL_FOR=26C62 sh /Volumes/CHIAVETTA/metal/i` (l'installatore di `39f8921` accetta solo 26C5056a per prudenza: 26C62 lo aggiunge la PR #474, commit `cf5d4166`, e gli autori l'hanno fatto girare su 26C62 in VM), poi `sudo sh .../metal/m`: riesce con compute 39, runtime 43, render 54, window, speed, ending, desktop, nessun Xid; `undo` con `/private/var/db/anathema-metal/i undo`. Dieci file: bundle in `/System/Library/Extensions/AnathemaMetal.bundle`, caricatore e NVK in `/Library/Anathema/Vulkan/lib`, manifesto in `/usr/local/share/vulkan/icd.d` (si possono anche scrivere dalla live con `metal-installa.py --radice`). Attenzione: a NVClean `39f8921` manca `6b929466` (un programma che mappa un buffer mentre un altro filo aspetta può bloccarsi); se succede, riprovare con NVClean della PR (`96e1b1663713` = `7f6d28f8`, partito sulla scheda). (2) **Costruzione:** NVK si costruisce su Linux **senza SDK di Apple** (run `52786497816` e `52797225407`, 5 minuti); il livello Metal vuole l'SDK: sulla macchina macOS di GitHub con Xcode 26.6 (SDK 26.5) LLVM 23.1.5 per macOS e il caricatore si costruiscono; il livello Metal si è fermato per il bash 3.2 (`wait -n`, corretto in `4abdf9a`) e il tentativo 2 della run `52797225407` è **in coda** (macchine macOS arm64 di GitHub senza capacità oggi): leggerne l'esito. (3) **Fase 5 (PR #474)** solo dopo 2-4: cambia 68 byte della cache condivisa (fix40 tolta, come il nostro `metal-iop.py`, più il byte della classe del framebuffer `01`→`02` a 128084084 per 26C62) e sposta via `com.apple.CoreDisplay.plist`; guardiano che rimette tutto; **la cache cambiata vale per ogni partenza** (non è «una sola partenza»): prima salvare dalla live la cache originale sulla chiavetta e avere uno strumento della live che la rimette (proposta per C/D). La nostra cache di 0.1.5 non è tra quelle note: `card/i install SUM`. NVClean e nub della PR costruiti dentro i driver 0.1.5 senza firmware (build id `cd80567ed904`, come la PR) e `cachefix` provato su file finti 26C62 (tutto ok). Fattibilità: fase 4 media-buona, fase 5 bassa-media |
| 30/12 | A | **1.13 su `main`** (sì del proprietario in chat con A): unione normale `28740a9` di `prossima-versione` `b042a6b` (programma completo della 1.13, chiavetta definitiva `52591911176` di C). Fuori da STATO, `tools/ricerca-*`, `tools/simulatore-*` e `prova-*.yml` l'albero è identico a `b042a6b`; unico conflitto `prova-desktop-a34.yml`, presa la versione della 1.13. build-iso su `main` partita da sola. Link della release dato al proprietario con `target` = `28740a9` (non un commit [skip ci], così il tag fa partire build-iso e allega la ISO). Tag e release li fa il proprietario | `main` `28740a9` | finito, release al proprietario |
| 27/12 | D | **Arrack, giochi Windows in Steam per Mac** (chiesto dal proprietario; https://github.com/idiazraz/arrack `cdfc9b1`, GPL-3.0, uscito il 27/12, provato dall'autore solo con una RX 6000 e macOS 26). Primo passo: costruirlo su GitHub (macOS 15 Intel) con le correzioni a Wine 11.23 e DXMT 0.81, che il progetto lascia da compilare a mano, e lanciarne le prove prima e dopo. Nessun file di Apple. Il ponte con Steam (`lsteamclient`) non si pubblica (licenza dello Steamworks SDK). **Non entra nella chiavetta** finché Steam e Wine non girano su macOS 27 | ramo `prova/arrack`, workflow `prova-arrack` (parte a ogni push del ramo): `52172424372` (motore originale: tutte le prove riuscite; quello corretto non partiva, errore di `wine-corretto.sh` su libinotify), `52175780261` (corretto: 7 prove su 7; misura di msync non valida, wineserver restava acceso), **`52180759041` riuscita**: ntdll.so, win32u.so, wineserver e d3d11.dll (32 e 64 bit) corretti, artifact `arrack-wine-corretto` e `arrack-dxmt-corretto` (30 giorni); Play a 32 e 64 bit con Steam finto; msync: 2801-3285 gruppi di lavori/s contro 89-112 dell'originale, 24-27 mila passaggi/s fra due thread contro 8-10 mila. **Non provati:** DirectX (la scheda virtuale dei Mac di GitHub non ha Metal 3), Steam e giochi veri, macOS 27 |
| 28/12 | D | **Wine di Arrack dentro macOS 27**, nel simulatore (sì del proprietario; **niente scaricato da Apple**, copia `51586887077` d7a1104): si avvia a 64 e 32 bit? originale e corretto, msync, finestra magenta contata da fuori, `wineboot`; 4 processori, accesso automatico solo nel disco di prova. Workflow `prova-arrack-m27`, `tools/arrack-m27/` | ramo `prova/arrack` | **`52201334017` riuscita, 17 prove su 17, nessun panic**: Wine 11.23 si avvia a 64 e 32 bit; finestra di Windows a 64 e 32 bit sulla scrivania accesa (30,8% dello schermo, la misura giusta); Windows nuovo da zero (`wineboot --init`); 29 pezzi Mac di Wine caricati, 4.206 funzioni chieste a macOS e nessuna mancante; msync del motore corretto 1.101-1.975 gruppi di lavori/s contro 25-111. Prima: `52190161954` e `52194193029` fermate da errori della prova; `52190704210` e `52194813889` senza finestre perché la prova sovrascriveva `win32u.so` in uso (macOS tiene in memoria la firma del file di prima: cambiare un pezzo firmato sempre con un file nuovo e `mv`); `52198458040` spenta troppo presto. **Non provati:** DirectX (nel simulatore Metal non vede schede), Steam e giochi veri, un PC vero |
| 28/12 | D (con 7 agenti) | **Office per Windows, ultima versione, nel nostro Wine su macOS 27** (chiesto dal proprietario): quale Office gira in Wine, installazione e licenza, che cosa correggere nel sorgente di Wine, prove con programmi nostri e installazione vera con l'immagine ufficiale di Microsoft (sì del proprietario; solo sul computer di GitHub, mai caricata, senza attivazione e senza accettare la licenza al suo posto). In parallelo il pacchetto **«Prova giochi»** (DirectX 9 e 11 su un PC vero, doppio clic), provato su macOS 15 e sulle due copie di macOS 27 | rami `prova/app-m27` (`tools/office-wine/`), `prova/office-installa`, `prova/office-patch` (correzioni pubbliche per Office portate su Wine 11.23), `prova/wine-finestre` (disegno fra due processi), `prova/arrack` (pacchetto) e `prova/arrack-velocita` (velocità di Wine) | in corso. Dalle ricerche (lette, non provate da noi): Microsoft 365 gira in Wine **su Linux** con correzioni pubbliche (TitoTFP/o365-wine MIT, Teralysk/office-fedora LGPL); **su Mac nessun caso riuscito trovato**. Il rischio maggiore è la finestra di accesso: dal sorgente, winemac.drv non disegna un processo dentro la finestra figlia di un altro. Licenze a volume (MAK/KMS) quasi impossibili in Wine: serve un abbonamento 365 o Office Home 2024. **Simulazione dei requisiti finita** (programmi nostri, motore senza correzioni; run `52220019560` macOS 15, `52215011262` macOS 27; ramo `prova/app-m27`): macOS 27 si comporta come macOS 15, le mancanze sono di Wine. Vanno servizi, BITS, MSI, intercettazione di ntdll, DPAPI, finestre, appunti, IME; mancano licenze (segnaposto `sppc`), avvio delle attività pianificate, chiavi NCrypt salvate, DirectComposition; con DXMT Direct2D risponde bene ma non disegna. Office vero non provato in questa parte. **Office vero installato e aperto su macOS 15** (run `52229424914`, Mac Intel di GitHub, ramo `prova/office-installa`): Microsoft 365 canale corrente 16.0.20729.20116 a 64 bit in italiano, dai server di Microsoft, Wine 11.23 con le nostre correzioni, Windows 11; installazione con uscita 0 in circa 9 minuti; Word si apre, resta acceso e apre un nostro documento, Excel si apre; **PowerPoint no** (si ferma su una finestrella di avviso). Non attivato; davanti resta la finestra della privacy di Microsoft. Controllato dall'elenco delle finestre, non dai punti disegnati. Nel giro dopo (run `52234508703`) su macOS 15 si apre **anche PowerPoint**; in macOS 27 l'installazione si ferma subito con uscita 112 (spazio sul disco di prova insufficiente, da rifare con un disco più grande) |
| 30/12 | D (con agente) | **App «Programmi Windows», prima versione**: due ambienti separati, «Programmi» (Office e programmi classici) e «Giochi» (DXMT); doppio clic su `.exe` e `.msi`, scelta dell'ambiente ricordata, icone che aprono i programmi da sole, «Apri con» per i documenti, «Chiudi tutto», «Ripara», «Rimuovi». Run `52666771991` verde (commit `eb65163`): 148 controlli su 148 su macOS 15 Intel con programmi nostri, tra cui un finto Office (installazione, documenti, riparazione, rimozione) e l'aggiornamento dall'app del run `52632321086`; artifact `programmi-windows` con `.dmg` e `.zip`, scade il 28/02/2027. Dentro c'è il motore del run `52658185481`. macOS 27 nel simulatore (run `52677809769`): app aperta dallo `.zip`, due ambienti creati, `.exe` e `.msi` installati, tre avviatori su tre con finestra disegnata; il `.dmg` lì non si apre. Non provati: Office vero dentro l'app (prova pronta ma spenta, aspetta il sì dell'utente alla licenza), un PC vero, un gioco DirectX su scheda vera, il primo avvio con «Apri comunque» (firma ad hoc). L'app contiene pezzi di Arrack, quindi si distribuisce con GPL-3.0. **Non è nella chiavetta**: ci va solo dopo la prova su un PC vero | ramo `prova/programmi-windows` |
| 29/12 | D (con 3 agenti) | **Motore unico per giochi e Office, quale usare**: usare `wine-unito` del run `52658185481` (commit `b594bba`, sha256 `4b5052ef5b328ba0bdbc0c05fade960bbbd9280e54dcff74c30557557fca1fa2`, scade il 28/02/2027). È quello del run `52528201098` (commit `da6154b`) con le patch 58, 59 e 60: cambiano solo i due `d2d1.dll`, gli altri 136 file sono identici. Tutte le prove rifatte e verdi (finestre 118 su 118, disegno dopo il cambio di misura 240 su 240 a 64 bit e 80 su 80 a 32, giochi, Linux, velocità invariata su 60 misure; montaggio sopra quattro motori, run `52659721425`). Prove del motore di prima, `52528201098`: finestre 118 su 118, disegno 319 su 320 e 1 in ritardo, giochi 11 su 11, Linux, velocità invariata; montato sopra quattro Wine esistenti 12 finestre su 12 ciascuno (run `52530977473`). **Non usare quello del run `52448554238`** né la prima `cartelle-utente.patch`: con Office installato, o con un altro servizio automatico che apre una finestra propria, nessun programma apre più finestre (run `52465451305`). Causa: `wineboot` caricava `user32` prima dei servizi (run `52485786106`: 3 accensioni su 3 senza finestre, 0 su 2 togliendo la patch). Corretta: 10 su 10 con Office installato (run `52522801097`), 18 su 18 senza Office contro 0 su 18 di prima (run `52522372559`); anche in macOS 27 con Office vero (run `52531114962`). Dei 138 file cambia solo `wineboot.exe`. Dal motore `52448554238`, valido anche per il nuovo salvo `wineboot`: disegno dopo il cambio di misura in macOS 27 0 persi su 1440 (24 in ritardo), su macOS 15 1 perso su 960 a 64 bit, senza spiegazione (run `52452321960`, `52450758526`, `52466910914`); finestre 142 su 142 in macOS 27; cadute a 32 bit su AMD corrette dalla patch 57, che ricarica SS in `wow64cpu` (run `52445303799`, `52457233643`), provata solo nel simulatore; nome del computer con rete muta 4 s invece di circa 5 minuti (run `52473060146`); velocità uguale al motore `52348156052` su 60 misure (stesso run). Pagina di accesso di Office aperta e leggibile in Excel, Word e PowerPoint su macOS 15, senza accedere (run `52448395680`). **Office vero con questo motore (run `52531114962`)**: Microsoft 365 2612 si installa e si apre; in macOS 27 Word, Excel e PowerPoint partono 2 volte su 2, testo leggibile in Word ed Excel; su macOS 15 Word ed Excel aprono, salvano e fanno il PDF finché Office non dichiara la licenza scaduta (circa 1 minuto in Word). PowerPoint salva a 31 s e fa il PDF; dopo circa 50 s rifiuta tutto, quasi certo per la licenza (run `52568503543`). **Excel, blocchi lunghi**: 1326 s e 1066 s in due avvii su quattro, anche a mano, con `d2d1` nostra in quasi tutti i campioni e compilatore fermo (run `52583841894`); causa confermata con Office vero (run `52643848207`, quattro Mac): un gruppo di forme con curve uguali. Con le patch 58, 59 e 60 il blocco più lungo scende da 1314-1375 s a 8,7-11,3 s, menu e ridimensionamenti da 0 a 10 su 10. **Excel, pause brevi**: il compilatore OpenGL di Apple rifà gli shader sui Mac senza scheda grafica. Patch 58 (shader conservati), 59 (curve uguali) e 60 (shader piccoli) provate senza Office: disegno 50 su 50 a 64 e 32 bit, finestra rifatta da 7-9 s a 1,1-1,4 s, memoria stabile (run `52607457099`, `52621124084`, `52629021555`). **Giro finale con Office vero sul motore nuovo (run `52666804809`)**: Excel blocco più lungo 10,8 s, menu 50 su 50 nelle prime due partenze, salva e fa il PDF; Word finestre e menu 10 su 10, salva e fa il PDF finché la licenza non scade; PowerPoint finestre e menu 10 su 10, ma a 33 s salvataggio e PDF rifiutati (`0x80004005`). Gli stessi errori c'erano già con i motori senza 58-60 (run `52434119844`, `52531114962`): vedi il giro mirato. **Giro mirato (run `52695996427`, tre Mac, ordine nuova-vecchia-vecchia-nuova)**: PowerPoint rifiuta il salvataggio allo stesso modo con la `d2d1` vecchia e la nuova, quindi non è una regressione; licenza molto probabile, «Salva con nome» si spegne entro circa 30 s. Aspetto di Excel identico tra vecchia e nuova dove gli avvisi sono gli stessi (0,00% di punti diversi). Excel chiuso con la X esce da solo in 2-6 s, 11 volte su 11. **Aperti**: dalla terza partenza Excel cambia interfaccia (barra più bassa, solo l'avviso «Acquista») e il menu si apre 1 volta su 10, anche con chiusure pulite e con la `d2d1` vecchia, causa non nota; una serie di foto della prima partenza con la zona del documento quasi nera, non confrontabile con la vecchia; PowerPoint chiuso con la X è rimasto bloccato 1 volta su 2, con attese scadute di Direct3D. Da riprovare con un abbonamento vero e una scheda grafica vera. Non provati: accesso, attivazione, scheda grafica vera. Prova nuova `prova-wine-aggiorna`: motore montato sopra quattro Wine esistenti, 48 finestre su 48 (run `52484337447`) | rami `prova/wine-unito`, `prova/office-patch`, `prova/office-installa` |
| 29/12 | D (con 7 agenti) | **Documenti di Office su macOS 27 e disegno perso, in corso**: in macOS 27 Excel e Word non aprivano i documenti perché nella cartella di Wine copiata dal modello mancano `Desktop`, `Documents` e le altre dell'utente (il modello ha solo quelle di chi l'ha creato). Con le cartelle create Excel e Word mostrano il documento 2 volte su 2, PowerPoint resta acceso (un solo avvio; prima cadeva sempre); togliendo solo `Desktop` l'errore torna anche su macOS 15 (run `52418915416`). Lo stesso difetto è nel pacchetto dei giochi già consegnato, che però non usa quelle cartelle. Correzione in `wineboot` pronta, verde su Linux (run `52427108573`, ramo `prova/cartelle-utente`), non provata su un Mac né con la Scrivania protetta di macOS 27. Direct2D per Office senza scheda grafica (51–54): 50/50 a 64 e 32 bit su Linux e macOS 15 (run `52394976758`); resta una riserva, valore consigliato 0. Attesa lunga all'avvio della grafica: è il compilatore OpenGL di Apple, visto solo su Mac senza scheda (run `52406487612`). **Disegno perso**: c'è anche con Wine originale e su macOS 15 (run `52387579582`, `52407096463`). Soluzione in tre pezzi (disegno messo da parte in winemac, superficie della finestra mandata prima dello scambio in win32u, misura applicata prima della copia in wined3d); il buffer intermedio di Wine è scartato perché riporta il blocco (run `52406878694`). Patch vera compilata (run `52419904045`), in prova nei run `52426068596`, `52426191355`, `52429254918`. Aperto: 16 programmi su 60 spariti a 32 bit con il rimedio ancora emulato (run `52417065288`). Il motore unico con 73 correzioni si costruisce una volta sola, quando questi punti sono chiusi. Office vero in corso: run `52434119844` | rami `prova/wine-finestre`, `prova/disegno-wined3d`, `prova/disegno-prove`, `prova/cartelle-utente`, `prova/office-installa`, `prova/office-patch`, `prova/wine-unito`; in corso |
| 28/12 | D (con 5 agenti) | **Blocco di macOS 27 corretto, motore finale costruito**: la patch 48 (il cambio di misura lo fa il filo principale) toglie il blocco: 0 fermi su 8 avvii di Office vero in macOS 27, prima 3 su 6 (run `52351125336`). Le 49 e 50 tolgono le cadute `c0000005` di winemac: da 30/55 a 0 su macOS 15, da 19/47 a 0 in macOS 27 (run `52332049149`). Motore finale `wine-unito` del run `52348156052`: 65 correzioni, con attività programmate e stampante di riserva «PDF (Wine)»; verdi serie Office, finestre, giochi, Linux e 142 finestre su 142 in macOS 27. Fuori la patch 66 (condizione di rete). **Aperto**: in macOS 27 Office non apre i documenti e PowerPoint è caduto 1 volta su 2; un blocco raro a 32 bit (run `52372380258`); disegno singolo perso dopo il cambio di misura, difetto già di Wine, rimedio in prova (run `52373727577`); attesa di rete di 5 s al caricamento di `dnsapi` (run `52372153406`). L'utente ha dato il sì a premere «Avanti» nella finestra della privacy di Office, solo sulle macchine di prova, senza dati facoltativi. Giro completo con il motore finale: run `52377574753` | rami `prova/office-patch`, `prova/wine-finestre`, `prova/office-minori`, `prova/office-installa`, `prova/wine-unito` | in corso |
| 28/12 | D (con 5 agenti) | **Office con il motore unico** (`wine-unito` del run `52282155724`: velocità, finestre, 47 correzioni Office, caratteri liberi): su macOS 15 Word, Excel **e PowerPoint** mostrano schede e documento (run `52296219215`, parole lette nelle finestre). Finestre fra programmi in macOS 27: 142 su 142 (run `52285462368`). **Aperto**: in macOS 27, quando una finestra cambia misura mentre un altro filo disegna, Wine e QuartzCore si aspettano a vicenda (riprodotto senza Office, run `52297286983`; quattro rimedi scartati, altri in prova). In corso anche attività programmate all'orario, finestra di accesso senza accedere, prove d'uso e di stabilità | rami `prova/office-patch`, `prova/wine-finestre`, `prova/office-minori`, `prova/office-installa`, `prova/wine-unito` | in corso |
| 28/12 | D | **Office vero installato e aperto anche in macOS 27** nel simulatore (run `52251015950`, Microsoft 365 16.0.20729.20116, uscita 0 in 15 minuti; Word ed Excel e PowerPoint restano accesi, senza licenza). **Non ancora usabile**: con il disegno senza scheda grafica le finestre sono quasi vuote (Word 142 colori, 6,4% di punti); togliendo quell'impostazione, su macOS 15, Word sale a 1123 colori e 58,1%. **Confermato** nel run `52268855263` (macOS 15, `DisableHardwareAcceleration=0`), leggendo le parole nelle finestre: Word mostra le schede e il nostro documento, Excel le schede e i dati, PowerPoint la pagina iniziale (senza documento non ha le schede). Oltre all'impostazione serve la patch `45-superfici-condivise` (superfici Direct3D condivise, prima un segnaposto in Wine). **In macOS 27 nel simulatore** Office si installa ma le finestre non si completano: Word ed Excel restano alla schermata di avvio, fermi in attesa del blocco interno di Direct3D di Wine (`wined3d_cs`), causa ancora da trovare; lì OpenGL lo fa il processore, con una scheda vera non è provato. Office porta con sé solo alcuni caratteri (Calibri Light, Segoe UI Semilight, Arial Narrow), non Calibri né Aptos. **Motore unico** `prova/wine-unito` verde su macOS 15 e Linux (run `52258752708`, con caratteri liberi al posto di quelli di Office); in macOS 27 velocità riuscita, finestre 51 su 52 (run `52254367402`) | rami `prova/office-installa` e `prova/wine-unito` | in corso |
| 28/12 | D | **44 correzioni per Office su Wine 11.23** (da TitoTFP MIT, Teralysk e AltarsCN LGPL-2.1+, più le nostre; origine e licenza in testa a ogni patch; niente che finga una licenza): 41 prove su 41 a 64 e 32 bit su macOS 15 e Linux, 11 su 11 di Arrack. Office usa wined3d, non DXMT. Mancano: attività pianificate che partono da sole all'orario, caratteri Aptos/Calibri/Segoe, accesso con account (non provato); l'artifact finale non è ancora stato provato con Office vero | ramo `prova/office-patch` `47c963d`, run `52242696447`, artifact `wine-office` fino al 26/02/2027 | **fatto**, da unire in `prova/wine-unito` |
| 28/12 | D | **Wine disegna un programma dentro la finestra di un altro** (serve alla finestra di accesso di Office, che su Mac restava vuota): macOS 15 da 4 a 118 fasi giuste su 118 (run `52222780954`), macOS 27 nel simulatore da 3 a 52 su 52 (run `52232214411`). Vale per GDI, OpenGL e Direct3D di Wine; non per DXMT/Metal. Provato con un programma nostro, non con la finestra vera di Microsoft | ramo `prova/wine-finestre`, artifact `wine-finestre` fino al 27/01/2027 | **fatto**; in corso l'unione di velocità, finestre e correzioni Office in un solo motore (`prova/wine-unito`) |
| 28/12 | D | **Wine più veloce** (`tools/arrack-velocita/`, spiegazioni nel suo `LEGGIMI.md`): 18 misure su 60 migliorano, nessuna peggiora sui Mac Intel, 11 prove su 11. Rispetto ad Arrack, su macOS 15: avvio a caldo 0,61 s → 0,37 s, Windows nuovo 59 s → 28 s, programma nuovo 324 → 180 ms, sincronizzazione da 2,6 a 19 volte; l'avvio a freddo 12,6 → 2,1 s vale solo dove la rete non risolve il nome del computer. Confermato in macOS 27 nel simulatore (una misura, creazione di finestre, x0,91 in un run su due). DirectX non misurato | ramo `prova/arrack-velocita`, run `52230743814` e `52234711564`, artifact `arrack-wine-veloce` fino al 27/01/2027 | **fatto**, da unire alle correzioni per Office e per le finestre |
| 28/12 | D | **Pacchetto «Prova giochi»** per un PC vero: tre file, DirectX 9 e 11 con fotogrammi al secondo, esito in un testo senza dati personali. Prove verdi su macOS 15 e sulle due copie di macOS 27; DirectX non riuscito su nessuna macchina di prova (manca la scheda). In macOS 27 il doppio clic è rifiutato: si avvia da Terminale con `bash` | ramo `prova/arrack`, run finale `52241229694` con il motore veloce (e quello di prima come ripiego e confronto), artifact `Prova-Giochi` fino al 27/01/2027 | **pronto per il proprietario**; manca la prova su un PC vero |
| 27/12 | A (per B) | **Domanda per B: Wi-Fi itlwm nella chiavetta e nella 1.11.** Il proprietario ha deciso di unire `guida/wifi-itlwm` (`3f5ca33`) con i suoi test. F24 lo unisce in `prova/f24` (da `chiavetta/amico-z270-safari`), con `HML_RETE=wifi` per il Latitude e la prima prova nel simulatore con la collezione Intel e itlwm insieme. Prima di portarlo nella chiavetta (A41) o nella versione 1.11 (A42, `rilascio/v1.11`) serve il parere di B: obiezioni, cose da sapere (ordine dei kext, conflitti con AnathemaWiFi, versioni di Anathema)? Scrivilo in questa riga | **risposta di B (27/12): nessuna obiezione**, va bene com'è in `prossima-versione` (`444566b`). Da sapere: `HML_RETE=wifi` non va mai insieme a `M27_WIFI` (AnathemaWiFi); l'ordine dei kext non conta, serve solo `M27_NET=1`; per cambiare rete si reinstalla. Il proprietario scarica la chiavetta `52105454945` per la prova sui PC veri |
| 27/12 | A43 (agente di A) | **Portatile Lenovo ideapad 300-15ISK (80Q7) sotto macOS 27** (chiesto dal proprietario): i7-6500U 2C/4T, HD 520 8086:1916 (strada `skl` portatile, 59160000, mai provata) più AMD Radeon R5 M330 dedicata (GCN 1, senza driver macOS), BIOS 2015, Secure Boot acceso. Prove nel simulatore (modello `kbl` di D con l'identità 1916, pannello eDP, 32/64 MB riservati, Metal), comportamento con la Radeon presente, rete/audio/tastiera da capire dal rapporto della live. Ramo `prova/a43` da `chiavetta/amico-z270` | **finito** (27/12, `tools/ricerca-portatile/a43/RISULTATI.md` sul ramo `prova/a43`, non unito). **Nel simulatore macOS 27 parte** con la HD 520 presentata come 5916 (piattaforma 59160000) e una Radeon R5 M330 finta senza driver (1002:6660, BAR da 256 MB) presente: (a) 64 MB, senza Metal, pannello 1366x768 acceso al **97%** (`52043066777`); (b) 32 MB con la correzione `HML_MEMORIA=19,9` (chiede 20 MB), 97% (`52043075676`); (c) `metal=live` con 32 MB: WindowServer disegna con Metal, 14.230 command buffer a 1280 s, 0 errori (`52048349037`); (d) pannello 1920x1080 con 32 MB: 100% (`52048358724`). Nessun panic in 25 minuti, nessuno tocca la Radeon. Simulatore (solo sul ramo, file di D toccati poco): `hml-igd` con `device=0x1916` e `pannello=1366x768|1920x1080` (la ROM legge la misura), `hml-pci-esca` con `vendor=`/`device-id=`/`bar-mb=`; input `portatile` di `prova-igpu-macos`. **Radeon:** né il caricatore 0.1.0 né i driver di Anathema la toccano; resta accesa e consuma; per spegnerla basterebbe un SSDT in `\anathema\acpi\` (la 0.1.0 lo carica) con il percorso letto dal DSDT. **Tastiera e touchpad:** con la 0.1.0 della live non funzionano (`AnathemaPS2` solo con `M27_LAPTOP=1`): servono tastiera e mouse USB. **Per C:** `igpu.py` `simulated` anche per 1916 e `METAL_TESTED["1916"]="desktop"`; avviso tastiera/mouse USB e scheda dedicata accesa sui portatili. **Rischi sul PC vero:** retroilluminazione (valori PWM del driver Apple), pannello vero mai provato, HDMI esterna non dichiarata, Wi-Fi quasi certamente no, BitLocker se si spegne Secure Boot. Messaggio per chi ha il portatile e dati da leggere in RISULTATI |
| 27/12 | A42 (agente di A) | **Versione 1.11 della live** (decisione del proprietario del 27/12: la unisce A, perché C non è attiva; esce dopo A41, con Anathema `d7a1104`). Ramo di lavoro `rilascio/v1.11` da `prossima-versione`: dentro `guida/metal-intel`, `chiavetta/amico-z270` (rete, audio, processori), `guida/memoria-32mb`, `guida/opengl-intel`, `prova/a-stambha067`, `guida/solo-efi`, poi `chiavetta/amico-z270-safari` di A41 quando è finito; `build-iso.yml` con le cartelle di ricerca in `paths-ignore`; `HML_VERSION=1.11`. Solo alla fine `prossima-versione` e `main`. **Per B:** `ANATHEMA_REV` passa a `d7a1104` con il sì del proprietario; se hai obiezioni scrivile qui | **finito** (27/12): versione 1.11 in `prossima-versione` (`1e1d710`, avanti veloce da `rilascio/v1.11`) e in `main` (unione `8c66951`). Dentro: `chiavetta/amico-z270` (Metal Intel, rete e audio scelti da soli, IOAudioHDA, processori; con `guida/metal-intel` e `prova/h7`), `guida/opengl-intel`, `prova/a-stambha067`, `guida/solo-efi` (`guida/memoria-32mb` c'era già), le quattro proposte approvate (avvisi di A30, `hml-salva-vbios` di A33, `hml-cdclk=1` e `hml-cdclk-info` di A26, testo dei 32 MB di A29), `chiavetta/amico-z270-safari` di A41 (**`ANATHEMA_REV` = `d7a1104`**, lista di fiducia, Safari, disco intero, NUC8, ALC235 di F22) e la patch di F23 (`METAL_TESTED["5916"]`). Fuori: simulatore e cartelle di ricerca, F24 (Wi-Fi itlwm del Latitude). In più: `HML_VERSION=1.11`, HackMate da `hackmatelabs/hackmate`, `paths-ignore` di build-iso, copia dei kext senza permessi in `hmlcorrezioni`, novità e problema noto (WindowServer con un solo processore su `d7a1104`) nei README e nelle limitazioni. Test 765 OK. Run sul ramo: build-iso `52053668699` (ISO 608,3 MB), prova-metal-live `52053670378`, chiavetta-completa `52054661862` (26 caricatori, collaudo senza rete riuscito, artifact `PERSONALE-cifrato-chiavetta-completa` 12,9 GB fino al 27/03/2027); prima `52036686500`, `52036754783`, `52036792339`, `52040622756`, `52052037876`. Su `main` per le parti di main valgono STATO, `prova-igpu-macos.yml` e la ricerca; per la live la versione di `prossima-versione`. Tag e release `v1.11` li fa il proprietario |
| 27/12 | A41 (agente di A) | **Chiavetta del PC di un amico con Safari e disco intero** (sì del proprietario): la copia 0.1.0 non ha la cryptex App, quindi niente Safari. Chiavetta nuova con la copia `d7a1104` (`51586887077`, di F), con gli adeguamenti di F (`anathema/main-d7a1104`, `prova/f11`: lista di fiducia, adattatore nel driver) più tutto `chiavetta/amico-z270` (rete, audio, processori, Metal). In più: macOS allargato da solo a tutto il disco dopo l'installazione (oggi resta il contenitore APFS di circa 35 GB). Ramo nuovo `chiavetta/amico-z270-safari`. `ANATHEMA_REV` di `main` e `prossima-versione` non si tocca (solo sul ramo della chiavetta): **per B**, se ha obiezioni lo scriva qui | **finito** (27/12). Ramo `chiavetta/amico-z270-safari` (`64f3674`, non unito altrove), risultati in `tools/ricerca-desktop/a41/RISULTATI.md`. Copia `d7a1104` `51586887077` con la lista di fiducia (uniti `anathema/main-d7a1104` e `prova/f11` senza simulatore né `lista_pezzi`, più il controllo caricatore/collezione di F2); Metal con l'adattatore dal driver (`HML_ADATTATORE_NEL_DRIVER=1`, scelto da solo se la copia ha `trustcache.bin`); **Safari** presente (`/Applications/Safari.app` → cryptex App, 27.3, parte); **disco intero**: «scrivi» mette nel volume il servizio `org.hackmate.allarga-disco` che al primo avvio fa `diskutil apfs resizeContainer <partizione> 0` e si toglie (registro `/Library/Logs/HackMate/allarga-disco.log`; allungare la partizione da Linux non va: -69743). In più nel corredo il caricatore del **NUC8** (cfl, rete Intel, IOAudioHDA) e la correzione ALC235 di F22 (`bb5130a`, solo IOAudioHDA). Test 676 OK, 17 saltati. Prove (AMD, 1 CPU, 30 min, `metal=live`): `52031791669` skl come il PC di un amico: Metal 82 pipeline, 14.521 command buffer 0 errori, DHCP, tono verde+HDMI, Safari, nessun panic, disco non allargato (-69743, corretto dopo); `52034428057` cfl/NUC8 con e1000e: Metal 17.239 cb, DHCP, audio, Safari; `52040805194` skl con il disco corretto: **contenitore da 36,3 a 128,6 GB, `df` 120 Gi**, Safari, DHCP, audio verde, ma **WindowServer fermo a 10 pipeline su 56** (come A36 `51786132510`: con 1 CPU su `d7a1104` circa una volta su due; CPU di base non cambiate). ISO `52040784647`. **Chiavetta `52041708893` riuscita** (78 min, 26 caricatori, collaudo senza rete riuscito), artifact **`PERSONALE-cifrato-chiavetta-completa`** da 12,9 GB, immagine 29.929 MiB, fino al 27/03/2027 (non usare quello di `52034354002`). Mai provata su un PC vero |
| 27/12 | A40 (agente di A) | **Modo «solo EFI» nella live: finito.** Per chi ha già macOS (per esempio un portatile con Tahoe): HackMate prepara solo la cartella EFI con la sua modalità «Don't have USB», chiamata senza schermate attraverso il suo `src/bridge.py` (`build.run`, `device: "local"`): niente Recovery, niente formattazione, niente funzioni interne sostituite. La EFI nasce in memoria e poi va su una chiavetta FAT32 già esistente, oppure in una cartella nuova (anche exFAT); una EFI che c'era diventa `EFI.prima-di-HackMate-AAAAMMGG`, mai cancellata; con lo stesso modello di Mac si tiene il numero di serie; dopo, controllo dei kext della live e `hackmate.py --doctor`. «Controlla una EFI»: montaggio in sola lettura (anche del disco interno), `--doctor` più kext, nessuna scrittura. Voce nella scelta della strada e nel menu F9; `hml-run-hackmate --update-only`; documentazione IT/EN; `tests/test_hmlsoloefi.py` (39 test), serie intera 633 OK. Prova pratica con HackMate vero su una FAT32 vera (loop device): EFI completa (25 kext, OpenCore 1.0.8, 4 SSDT), EFI vecchia messa da parte intatta, impronta del dispositivo uguale prima e dopo il controllo. Il progetto ora è `hackmatelabs/hackmate` (il vecchio indirizzo funziona ancora). Risultati e limiti in `tools/solo-efi/RISULTATI.md`. Da unire nella live (C) | ramo `guida/solo-efi` `649bed7` (da `prossima-versione`, che non è stato toccato); run `52028931403` e `52029369221` (prova-solo-efi) riuscite |
| 26/12 14:55 | H | **Core nella chiavetta di A39: finito** (§ 3.5c «H», punto «H7»). Ramo `prova/h7` `9db35e0` da `chiavetta/amico-z270`; un core di base più il pulsante (scelta del proprietario); test 654 OK; run `51963718487` riuscita (a2f0, ALC887, RTL8111, Metal, 4 core). Da unire a cura di A/A39 | `prova/h7` |
| 26/12 14:30 | A39 (agente di A) | **Chiavetta completa nuova per il PC di un amico (Z270, RTL8111, ALC887)** (sì del proprietario): la guida della chiavetta riconosce da sola rete e audio e li mette con i driver Intel, senza scelte in più. Rete Realtek (`M27_NET_RE=1`) e Killer come proposto da A34, audio IOAudioHDA di H (`prova/h3`, `HML_AUDIO`), tutto già nel corredo della chiavetta (senza Internet). Prova nel simulatore `skl` con RTL8111 e ALC887, poi la chiavetta con la copia 0.1.0 `51178794578`. Ramo nuovo `chiavetta/amico-z270` da `guida/metal-intel`; `guida/metal-intel`, `prossima-versione` e `ANATHEMA_REV` non si toccano | **finito** (26/12). Ramo `chiavetta/amico-z270` (`fe4dfbe`, con i processori di H da `prova/h7`, non unito altrove), risultati in `tools/ricerca-desktop/a39/RISULTATI.md`. La guida sceglie da sola la rete dagli ID PCI (`hwprobe/igpu.py` `ethernet_anathema`: Intel `HML_RETE=1`, Realtek `re` = `M27_NET_RE=1`, Killer/Atheros `alc` = `M27_NET_ALC=1`) e l'audio dal codec (`hwprobe/audio.py` `m27_audio`: codec analogico sul controller Intel → IOAudioHDA, che si aggancia per classe e prende anche l'a2f0); nomi del corredo con rete e audio (`..._retere_audio-ioaudiohda`); «Driver Intel» con al massimo quattro scelte (con Metal, la rete e l'audio; senza Metal; solo i driver grafici; nessun driver); `HML_CORREDO_PIU`/`corredo_piu` per i caricatori in più; `prova-igpu-macos` con `rete=realtek|killer` (QEMU di Anthem con la finta grafica, `tools/ricerca-desktop/a39/Dockerfile`), `chipset=a2f0`, `uscita_hdmi=CD`. Test: 637 OK, 17 saltati. Prova `51959175799` (skl, HDMI C/CD, RTL8111H, a2f0, ALC887, Metal live, 30 min): **riuscita**: AnathemaRE con DHCP e 52 connessioni TCP, IOAudioHDA su 8086:a2f0 con tono su presa verde e HDMI, 13 429 command buffer Metal con 0 errori, nessun panic (una riga «watchdog timeout/link down» di AnathemaRE da guardare). Conferma di H `51963718487` con 4 processori: riuscita. ISO `build-iso` `51967712373`. **Chiavetta `chiavetta-completa` `51969047884`: riuscita** (69 min, 25 caricatori, collaudo senza rete riuscito; il ciclo della fase `intel` sui caricatori in più non era partito per `sudo`, corretto dopo sul ramo), artifact **`PERSONALE-cifrato-chiavetta-completa`** da 12,8 GB, immagine da 29 782 MiB, fino al 26/03/2027. Mai provata su un PC vero |
| 26/12 11:40 | A | **Uscite video della scheda madre del PC di un amico (Z270)** (chiesto dal proprietario): dalla tabella video (VBT) del BIOS pubblico del produttore, su quale porta DDI è collegata l'HDMI e come confrontarla con le uscite del driver Intel per la HD 530. La VBT resta fuori dal repository; si scrive solo il riassunto | **finito** (26/12). BIOS pubblico 2001 (10/08/2021, quello del PC), due VBT «SKYLAKE» (versioni 209 e 207) uguali nelle uscite, lette con `hwprobe/igpu.py parse_vbt`: DP A interna (eDP, non usata sul fisso), **HDMI C** (DDC 0x04) e **HDMI D** (DDC 0x06), entrambe TMDS senza LSPCON; nessuna uscita B. `hdmi_outputs` = `CD`. Le due prese digitali della scheda madre stanno quindi su C e D (quale sia quale la VBT non lo dice). Va bene così: la guida della chiavetta completa di D, al passo «Driver Intel», legge la VBT dal PC e passa `HML_HDMI` a `costruisci-in-alpine.sh` (`tahoe_driver`: piattaforma 59120000, `hdmi` dalla VBT, `BCD` se non la legge). B (`HML_HDMI` predefinita di `chiavetta-intel.sh`) vale solo fuori dalla guida. Monitor su una delle due prese della scheda madre. VBT solo nella cartella temporanea, mai pubblicata | — |
| 26/12 14:30 | H | **Core e audio insieme: finito** (§ 3.5c «H», punto «H6»). Ramo `prova/h6` `24ba300`, test 679 OK. Run `51953665151` (4 core, Metal, IOAudioHDA: verde e HDMI) e `51953687184` (4 core, Metal, AnathemaHDA con la correzione) riuscite, senza panic. Non unito | `prova/h6` |
| 26/12 11:20 | H | **Rami audio riuniti in `prova/h5`: finito** (§ 3.5c «H», punto «H5»). Commit `fa3da88`, test 642 OK; run di conferma `51942896577` (IOAudioHDA, HDMI) e `51942965432` (AnathemaHDA con la correzione dell'ALC892 messa di base) riuscite. Non unito: servono il sì del proprietario e il parere di B | `prova/h5` |
| 26/12 09:30 | A | **Stambha 0.6.7** (chiesto dal proprietario): cosa cambia rispetto alla 0.6.6, se lo strumento per Linux parte sulla live (gcompat e libreria di compatibilità), quali testi del rapporto e della guida vanno aggiornati per la prossima chiavetta | **finito** (26/12). La live scarica da sola l'ultima versione pubblicata, quindi ogni chiavetta Stambha fatta da oggi usa già la 0.6.7. Il file della 0.6.7 ha l'impronta giusta e parte nell'immagine della live (Alpine 3.25.1, gcompat e la nostra libreria; senza la libreria manca `__res_init`, come prima). `create --installer online` è invariato. Novità che toccano noi: Radeon RX 6000/7000/9000 supportate, grafica integrata dei Ryzen sperimentale, Wi-Fi MT7921 funzionante, BE200 sperimentale, AC 3165 solo con `--intel-wifi-7000`, domanda una tantum sui «rapporti di velocità» (`stambha report --off`). Ramo `prova/a-stambha067` (`74dba90`, da `prossima-versione`): `hwprobe/stambha.py` e testi inglesi, versione di riserva 0.6.5 → 0.6.7, istruzioni e limitazioni; tutta la serie passa (580). **Per C**, da unire in `prossima-versione`. Le HD 530 e le RX 570/580 restano fuori da Stambha | `prova/a-stambha067` |
| 25/12 11:15 | A35 (agente di A) | **Più processori sotto macOS 27: analisi** (chiesta dal proprietario): perché le nostre chiavette tengono `cpus=1`, quali correzioni SMP di Anathema ci sono nella 0.1.0 (`8083935`) e quali solo nel `main`, se sul PC di un amico (i5-6600, chiavetta completa di D) si può provare subito `xargs-try.txt` senza `cpus=1`, e quali altri PC hanno lo stesso limite. Solo lettura, `tools/ricerca-cpu/a35/` | ramo `prova/a35` | **finito** (§ 3.10 «A35»): `cpus=1` viene dal passo 70 di Anathema (`M27_CPUS` mai impostato da noi), l'installatore 0.1.0 non lo mette più (`22ba390a`); correzioni per più CPU sui PC veri già nella 0.1.0 (commpage `c766c05c`, HTT, MSR 0x35, m27aot), quelle per l'«IPI timeout» solo per le VM, il TSC (`7d2d31f9`, `ab61f5b9`) solo nel `main`. PC di un amico: prova subito con `xargs-try.txt` (una sola partenza, poi torna da solo a `cpus=1`), istruzioni in `RISULTATI.md` § 3. Nessuna run |
| 25/12 11:15 | A36 (agente di A) | **Più processori nel simulatore**: `HML_CPUS` in `chiavetta-intel.sh` e `-smp N` nel passo QEMU (solo sul ramo), prove ripetute skl/HD 530 con 4 CPU sulla copia 0.1.0 (`51178794578`, strada della chiavetta dell'amico) e sulla copia `d7a1104` (`51586887077`), cfl con 8; si cerca il blocco «IPI timeout». `tools/ricerca-cpu/a36/`, `prova-cpu-a36.yml` | ramo `prova/a36` | **finito** (§ 3.10 «A36»): con 4 processori nel simulatore **nessun «IPI timeout» né panic in 6 avvii** (0.1.0 skl `live` 3 su 3: `51776834568`, `51781419267`, `51781421913`; `d7a1104` 2 su 2: `51776983428`, `51786190735`; cfl 8 su 4 veri `51781442411`, lento), `hw.activecpu` 4, Metal come con una CPU, finestra di accesso circa il 30% prima; shader non più veloci. Confronti con una CPU `51776837046`, `51786132510`. `HML_CPUS`, input `cpu` e servizio `HMLCPU` solo sul ramo, `prova-cpu-a36.yml` non servito |
| 25/12 11:15 | A37 (agente di A) | **Skylake vero con più processori**: TSC e sincronizzazione fra core, tabelle MADT/APIC (con e senza Hyper-Threading), idle e C-state, XCPM e frequenza fissa del processore sotto Anathema (Skylake, Kaby Lake, Coffee Lake). Lettura del codice di Anathema e di XNU, script di raccolta per la live. `tools/ricerca-cpu/a37/` | ramo `prova/a37` | **finito** (§ 3.10 «A37»): TSC fra i core pulito → va anche la 0.1.0, firmware sporco (`TSC ADJUST` in `dmesg`) → serve `7d2d31f9`; su Skylake-Comet Lake la velocità del TSC viene dalla CPUID 0x15 (il timer PM `ab61f5b9` probabilmente non serve, da verificare con `machdep.tsc.frequency`); MADT già controllata da XNU anche con `cpus=1`; **`xnosmt` su Intel con HT dà probabilmente panic** (correzione ad A35); XCPM non adesso (CFG Lock, niente `AppleACPICPU`), proposta di un driver Speed Shift come `AnathemaCPPC`; script `raccogli-cpu.sh` per la live. Nessuna run |
| 25/12 11:15 | A38 (agente di A) | **Più processori nella live, proposta per C**: interruttore per `M27_CPUS=0` in `costruisci-in-alpine.sh`/chiavetta completa, scelta dagli ID di `hwprobe`, e un pulsante «prova con tutti i processori» che scrive `xargs-try.txt` sul disco di macOS dalla live. Solo patch e test sul ramo, la live non si tocca. `tools/ricerca-cpu/a38/` | ramo `prova/a38` | **finito** (§ 3.10 «A38»): `HML_CPUS` (1/tutti/numero) fino a `M27_CPUS=0` al passo 70 e a `xargs.txt` del disco scritto, valore di base da `hwprobe` ancora `1`; pulsante «Processori» nella guida (prova di una partenza con `xargs-try.txt`, fissa con `xargs-prima.txt`, ritorno a uno); riga «Processori per macOS 27» nel rapporto per Anathema. 21 test nuovi, suite intera OK (634). Patch per C: `proposta-cpu.patch` (su `guida/metal-intel`) e `proposta-cpu-prossima-versione.patch`. Nessuna run |
| 25/12 11:00 | H (sessione nuova, creata da F) | **Audio sotto macOS sul PC di un amico: finito** (§ 3.5c «H»). Nel simulatore (skl) IOAudioHDA corretto suona su presa verde e HDMI insieme (run `51782460425`); AnathemaHDA suona sull'analogico e salta l'HDMI, con l'ALC892/897 serve la nostra correzione del coefficiente 7 (`51777002867`). Comando `hml-audio-info` nella live per leggere il codec. La chiavetta completa del PC di un amico non ha audio: va rifatta con l'opzione. Niente unito | `prova/h1`, `prova/h2`, `prova/h3`, `prova/h4` |
| 22/12 23:50 | A | Metal: **gli shader si compilano** nella prova di B con il plugin corretto (`51180607498`, ramo `prova/plugin-generico`): compilazione del sorgente, pipeline di calcolo e pipeline di disegno **riuscite** sulla Iris Plus 655; WindowServer **non si ferma più** (va in errore solo `mds`, problema noto della copia); schermo al 100% di punti accesi ma cambiato solo 3 volte; il simulatore scrive «rcs: troppi comandi, fermo (ciclo?)»: il motore 3D riceve lavoro vero e si ferma al suo limite di sicurezza. **Proposte, da dividere:** (1) unire in `main` la correzione del plugin (`x86_64h` → `x86_64`, solo per la macchina virtuale AMD) — tocca a B, che l'ha scritta; (2) in `hml-igd.c` far eseguire (a vuoto) anche i lavori lunghi e le catene di batch invece di fermarsi, perché WindowServer non resti ad aspettare la GPU — **D lavora sullo stesso file per l'eDP: lo fa D o A dopo D, da decidere**; (3) poi `metal=si` (senza fix39/fix65) | **finito**: il seguito è di A2, A4, A10, A13 e A16 (§ 3.4c) |
| 23/12 00:50 | A | `prova-igpu-macos` su macchina Intel. **Run `51187168228` (Xeon 6975P-C, `-cpu host`): macOS 27 si ferma subito** dopo «kernel copied, jumping» (seriale ferma a 75 righe, nessun messaggio del kernel): probabile un'istruzione o una funzione dei Xeon nuovi (AVX-512, AMX, paginazione a 5 livelli) che il kernel o le correzioni di Anathema non reggono. Ora `processore=intel` usa un **Skylake simulato** sulla macchina Intel (`Skylake-Client-noTSX-IBRS`), il vecchio comportamento resta come `intel-host`. Prova con `metal=diagnosi` **senza** la correzione del plugin: con un processore Intel il plugin `x86_64h` dovrebbe caricarsi da solo | **finito**: risolto da A1 con `processore=intel` (Haswell simulato, § 3.3) |
| 23/12 01:05 | A1 (agente di A) | **Macchina Intel di GitHub: fatto.** macOS 27 parte sulle macchine Intel (Xeon 6975P-C) con `processore=intel`, ora un **Haswell simulato con stepping 3** (run `51216232397`), e con `cpu_qemu=EPYC-Rome,kvm=on,vendor=AuthenticAMD` (run `51213682324`, uguale a una macchina AMD). Metal in tutte e due: dispositivo, compilazione e pipeline riuscite. Skylake e `-cpu host` si fermano subito dopo il caricatore (foglia CPUID 0x15 / modello sconosciuto). Nuova opzione `cpu_qemu`; nel rapporto RIP e area dei registri in memoria se macOS si ferma presto; scaricamento della copia con 3 tentativi (modifica di D). Dettagli in § 3.4c. **Resta (proposta per A3):** interruttore in `metal-pezzi.sh` per provare il plugin `x86_64h` originale con `processore=intel` | finito; run `51203054464`, `51204781519`, `51212161035` (annullata), `51213611791`→`51213634599`, `51213625910`→`51213682324`, `51216166384`→`51216232397` |
| 23/12 01:05 | A2 (agente di A) | **Metal fase 2b sul NUC8 (AMD, cfl), `metal=si`:** fatto (§ 3.4c, «Metal fase 2b sul NUC8»). Con il motore 3D di D niente più «troppi comandi»; senza fix39/fix65 WindowServer manda 12 lavori rcs e 7 bcs e poi si ferma (aspetta il «finito» della GPU, ipotesi), in `diagnosi` il lavoro continua; un crash di WindowServer in QuartzCore 1 volta su 3. Proposte per D (motore 3D in `main`, contare contesti finiti e comandi MI ignorati, eseguire MI_ATOMIC/SEMAPHORE_WAIT) e per A (adattatore attivo per tutta la vita di WindowServer) | run `51204534088` (`main`), `51204534431`, `51214765503`, `51214779935`, `51214793271` (ramo di D), tutte riuscite; **finito** |
| 23/12 01:05 | A3 (agente di A) | **Metal sulla HD 530 (skl, 1912): fatto** (§ 3.4c, «HD 530 con il simulatore corretto»). Non serve un driver Metal Skylake (Tahoe non lo ha più): la 1912 diventa 5912 e usa il driver Metal KBL, `metal-pezzi.sh` vale già per skl. Run `51204597941`: dispositivo nato, pipeline senza esito, panic del kernel a 24,5 min; run `51217972424`: **dispositivo, compilazione e pipeline di calcolo e di disegno riuscite, nessun panic** (il primo esito non è sistematico). In `main`: elenco dei driver in `metal-pezzi.sh` e sezioni nuove del rapporto Metal (`ed1ed6d`, `22f924e`). **Interruttore per A5** (`8f1ce0e`): `HML_PLUGIN_ORIGINALE=1` in `metal-pezzi.sh` lascia il plugin degli shader x86_64h di Tahoe senza correzione (predefinito 0: correzione come prima, cfl/AMD invariato); nel workflow **`metal=diagnosi-plugin-originale`** (come `diagnosi`, passa anche nel rilancio su un'altra macchina) | finito, ramo `prova/metal-skl` unito |
| 23/12 02:00 | A4 (agente di A) | **Metal `si` sul NUC8, lato macOS:** fatto (§ 3.4c, «Traccia leggera dell'adattatore»). Adattatore con traccia leggera (`HML_METAL_TRACCIA=1` in `si`, `=2` in `diagnosi`, passati dal workflow; sezione nuova nel rapporto). Risultato: WindowServer fa **un solo commit Metal**, finito: nessun buffer «mandato e mai finito»; in `si` **la pipeline di disegno di Core Animation aspetta la risposta XPC di `MTLCompilerService`**; crash di WindowServer in `prepare_layers_roi` 3 volte su 3. Prossimo (per chi segue, § 3.4c): `si` con la compilazione nel processo. **Finito** | ramo `prova/a4-adattatore` (lavoro + motore 3D di D, solo per le prove): `51227555293` (`si`), `51227541821` (`diagnosi`), `51237309470` (`si`, pile), `51243957092` (`si`, ripetizione); i rilanci automatici da Intel `51227523978`, `51237280103`, `51243936029` |
| 23/12 02:30 | A5 (agente di A) | **Metal `si` su macchina Intel (Haswell simulato) a confronto con AMD** (A2: 12 lavori rcs e poi fermo): `prova-igpu-macos`, cfl, `metal=si`, `processore=intel`, `traccia=gt`, da `main` e dal ramo di D (motore 3D corretto; lì `processore=intel` è ancora Skylake, quindi `cpu_qemu=Haswell-noTSX-IBRS,stepping=3,kvm=on,+invtsc`). Poi, quando A3 mette l'interruttore, `metal=diagnosi` con il plugin `x86_64h` originale. Solo prove, nessun file toccato. **Fatto (§ 3.4c, «Metal sulla macchina Intel di GitHub»):** `metal=si` su Intel come su AMD (rcs 19 lavori nei primi ~5 min, poi fermo; nessun crash); con `main` panic del framebuffer a 12,9 min (`setPowerState 2 -> 1`); **il plugin `x86_64h` originale non si carica nemmeno con Haswell** (dyld vuole `x86_64`, anche con TSX): la correzione resta sempre. Proposta per A4: scrivere `hw.cpusubtype`/`hw.cpufamily` nella diagnosi | `51228054810` (`main`, rilancio di `51227987644`), `51228044211` (ramo di D, rilancio di `51228000450`), `51228713710` (`diagnosi-plugin-originale`), `51239814141` (idem con TSX, rilancio di `51239772271`), tutte su Intel e riuscite; **finito** |
| 23/12 03:00 | A6 (agente di A) | **AMD (§ 5 punto 6): collegamento statico dei kext grafici AMD di Tahoe 26.7.3 nella collezione dei driver di macOS 27** con il `kcbuild` di Anathema beta1 (`9a5310c`), come `kc-con-intel.sh`. File nuovi solo miei: `tools/ricerca-amd/`, `.github/workflows/prova-amd-kc.yml`. Nessun avvio di macOS. **Fatto** (§ 3.3b, § 5 punto 6): tutti i 28 kext AMD si collegano (Polaris, Vega, Navi 1x e 2x), nessun conflitto, aperte solo 5 caselle di vtable mai chiamate; collezione da 10 a 79-142 MB; l'installer non ha gli eseguibili, si usa il KDK. Proposta per le schede degli amici in § 5 punto 6 | **finito**; run `51230344573` (fermo prima di kcbuild, cartella del rapporto), `51231310368`, `51231344009` (`fonte=installer`), `51232326984`, `51233842292`, tutte su `main` |
| 23/12 04:00 | A7 (agente di A) | **AMD (§ 5 punto 6, punti 1-3 di A6): fatto** (§ 3.3b «Seguito»). (1) La HWLibs la sceglie l'HWServices con `LoadPlugIn`: per le schede da PC sempre quella predefinita della famiglia (Navi, anche RX 6800 XT: `X6000HWLibs`; Polaris `X4000HWLibs`; Vega `X5000HWLibs`); con una sola HWLibs la collezione va da 29 a 49 MB, sotto l'area dei registri. (2) Avvio in QEMU senza scheda AMD (`prova-amd-avvio.yml`, `chiavetta-amd.sh`): login come senza kext AMD con Navi e Polaris ridotti e anche con Navi a 135 MB («LOG AREA OFF», seriale normale); difetto di xmark nel caricatore con le collezioni grandi, proposta in § 3.3b. (3) Correzione dell'entitlement degli acceleratori (`amd-entitlement.py`), collegata senza simboli in più. File: `tools/ricerca-amd/` (`amd-hwlibs.py`, `amd-loadplugin.py`, `amd-entitlement.py`, `chiavetta-amd.sh`, `kc-con-amd.sh`), `prova-amd-kc.yml`, `prova-amd-avvio.yml` | **finito**; run `51236155131`, `51238225171` (`prova-amd-kc`), `51236782139` (controllo), `51236798707` (`navi-tutte`), `51239382492` (`navi21`), `51239399694` (`polaris10`) di `prova-amd-avvio`, tutte riuscite |
| 23/12 05:00 | A8 (agente di A) | **AMD (§ 5 punto 6, passo 1): dispositivo PCI finto 1002:73BF (Navi 21) in QEMU**, solo identità, BAR e registri minimi con registro degli accessi, per vedere fin dove arrivano `AMDRadeonX6000HWServices`, `Framebuffer`, acceleratore e `X6000HWLibs` in macOS 27. File solo miei: `tools/simulatore-amd/` (nuovo, `hml-amd.c`), `tools/ricerca-amd/**`, `prova-amd-*.yml` (opzione `scheda=nessuna|73bf|73bf-rom` in `prova-amd-avvio`; `73bf-rom` = ROM minima scritta da zero, solo intestazioni ATOM e tabelle vuote, `crea-rom.py`) | **finito** (§ 3.3b «Seguito (A8)», § 5 punto 6.1): Wrangler, HWServices e **X6000HWLibs partono**; il controller Navi 21 legge la ROM e si ferma sul VBIOS («Invalid Memory Type from VBIOS: 0»), l'acceleratore su `TTL::initialize`; login come il controllo, nessun panic. Run `prova-amd-avvio`: `51248515765`, `51248770353`, `51255060283`, `51263091343`, `51270804272`, `51270859780`, `51278144175`; `prova-amd-kc`: `51257575420`, `51258820952`, `51263212659`, `51270919847`, `51272112888`, tutte riuscite. |
| 23/12 05:30 | A9 (agente di A) | **Fatto. Perché dyld rifiuta il plugin degli shader `x86_64h` anche con Haswell simulato** e se sui PC Intel veri (i5-7300U, i5-8259U) sotto Anathema si caricherebbe: lettura del codice di Anathema beta1 (`9a5310c`) e di XNU; se serve, una prova piccola che scrive `hw.cpusubtype`, `hw.cpufamily` e le funzioni CPUID (file nuovi solo miei: `tools/ricerca-igpu/sottotipo-cpu.py`, `prova-sottotipo-cpu.yml`) | **finito** (§ 3.4c, «Perché il plugin `x86_64h` non si carica»): il kernel dà `x86_64h` (8), è il dyld di 27.3 (Rosetta) che non ha la lista x86_64h per le librerie; sui PC Intel veri il plugin originale non si caricherebbe, la correzione serve sempre. Run `51251280660` (macchina AMD, si è rilanciata), `51251305404` (Intel, riuscita) |
| 23/12 06:00 | A10 (agente di A) | **Metal `si`, compilatore degli shader: fatto** (§ 3.4c, «Il compilatore degli shader in `metal=si`»). `MTLCompilerService` **risponde**: le pipeline di Core Animation riescono (6-7, nessuna fallita) sia nel servizio sia dentro WindowServer, ma una costa 30-90 s di `libigc` con una CPU. Nel servizio l'ambiente dell'Info.plist non arriva e la politica di dyld di Anathema toglie le `DYLD_` ai programmi di piattaforma: con il lanciatore `HMLLanciatoreCompilatore` e `anx_dyld_flags=255` l'adattatore entra e mostra le pile. **Il crash di WindowServer in `prepare_layers_roi` è un puntatore nullo (SIGSEGV, indirizzo 0) e sparisce tenendo le variabili `CA_*`**: `si-con-fix65` lavora fino alla fine (rcs 56/7440, bcs 177/3986, schermo 100%). Valori nuovi: `si-compilatore-interno`, `si-servizio`, `si-con-fix65`; ramo di prova `prova/a10` (non in `main`) | `51254464147`, `51254540884`, `51267081388`, `51267099977` (finite) |
| 23/12 06:25 | A11 (agente di A) | **Inventario dello spazio utente grafico e video Intel di Tahoe 26.7.3 per macOS 27: fatto** (§ 3.3, «Spazio utente grafico e video Intel»). Solo 4 pezzi stanno nella cache x86_64h (driver GL e Metal, KBL e ICL: taglio con hao, tutti ricostruibili); tutto il resto è su disco già **x86_64** (VADriver, VAME, libigdmd, libigc, libISAProfilerDyn), tranne il plugin del compilatore (x86_64h, già corretto). Tutte le dipendenze sono nella cache x86_64 di macOS 27 con 0 simboli mancanti; nessun'altra libreria x86_64h nella catena. Proposta: prima il video (solo copia dei pacchetti), poi OpenGL (taglio come Metal, o `AppleMetalOpenGLRenderer`), programma di prova con `dlopen`, CGL e VideoToolbox. File: `tools/ricerca-igpu/inventario-intel.py`, `.github/workflows/prova-inventario-intel.yml` | **finito**; run `51257669773`, `51262873841`, `51267731823`, tutte riuscite |
| 23/12 07:00 | A12 (agente di A) | **Video Intel su macOS 27 (passo 1 della proposta di A11): fatto** (§ 3.3, «Video Intel di Tahoe sotto macOS 27 nel simulatore»). `AppleIntelKBLGraphicsVADriver` e `AppleIntelCFLGraphicsVAME` di Tahoe copiati così come sono; programma di prova `HMLProvaVideo` con la sonda `HMLVideoSonda` (anche dentro VTDecoderXPCService e VTEncoderXPCService con un lanciatore). Senza niente: H.264 -12906, HEVC 1, codifica H.264 -12903; **AppleGVA legge `hw.model` (`Anathema1,1`) e cerca `board-id` (manca)**. **Con l'identità finta di un MacBookPro15,2 il decodificatore hardware H.264 e HEVC nasce** (stato 0, hardware = true, fotogrammi restituiti, a zero nel simulatore) e il motore `vcs` riceve 312 contesti / 8432 comandi; codifica H.264 hardware nata, ferma al terzo fotogramma. Prossimo: `board-id` vero nel registro (Anathema o `HMLGraficaIntel`), MFX nel simulatore (D). File: `tools/ricerca-igpu/video-pezzi.sh`, `tools/ricerca-igpu/HMLProvaVideo/`, `.github/workflows/prova-video-intel.yml` | **finito**; run `51272758272` (`video=no`), `51272803035` (`video=si`), `51282611030` (panic del framebuffer prima dei passi), `51282745721` (sonda, Intel), `51292476058` (servizi, Intel), `51306869330` (identità finta, AMD), tutte riuscite; rilanci automatici `51272739271`, `51272752117`, `51272783478`, `51282656835`, `51282683613`, `51282704837`, `51282726687` |
| 23/12 08:00 | A13 (agente di A) | **Metal `si`, seguito di A10: fatto** (§ 3.4c, «Variabili `CA_*` e percorso della composizione»). Nuovo `metal=si-ca` (variabili `CA_*` scelte con `hml_ca=` nell'input `argomenti`, traccia della composizione con `hml_comp=1`, analisi del crash con `hml_roi=1`; nessun input nuovo). (1) **La variabile che evita il crash è `CA_DISABLE_OCCLUSION_CULLING`** (da sola: 25 min senza crash, rcs 97/10424, bcs 228/5708, schermo 100%); `CA_DISABLE_DIRTY_REGIONS` da sola no. Il puntatore nullo: in `prepare_layers_roi`+0x125 si legge un elemento di un vettore del contesto di disegno (`Renderer`→+0x8→+0x248) che non è mai stato creato. (2) **WindowServer non compone con Metal**: un solo command buffer (una cattura di SkyLight, coda `MTLIOAccelCommandQueue`, client tipo 8); con le `CA_*` Core Animation disegna in software (`CA::OGL::SWContext`), senza usa `MetalContext` e cade al primo disegno. Il «selettore 0xff» del tipo 2 sono i metodi propri di `IGAccel2DContext` (plugin `IOAccelerator2D` di CoreDisplay): 0x101 = `MPHWSync` a ogni aggiornamento dello schermo. Il lavoro rcs/bcs con ogni probabilità viene da altri processi (code Metal di `SecurityAgent`). Corretto: la traccia si fermava a 2-3 min (console revocata). Panic «EL[0] was invalidated!!» una volta (per D). (3) Più CPU: non con `argomenti` (vale la prima `cpus=`, e QEMU ha `-smp 1`). File: `HMLMetalAdattatore/adattatore.c`, `stub/*.tbd`, `metal-installa.py`, `metal-roi.py` (nuovo), passo Metal di `prova-igpu-macos.yml` | **finito**; ramo di prova `prova/a13` (lavoro + motore 3D di D, non va in `main`). Run `metal=si-ca`, `traccia=gt`, AMD: `51284053822` (`hml_ca=DIRTY_REGIONS hml_roi=1`), `51284073957` (`hml_ca=OCCLUSION_CULLING`), `51278869926` e `51289527133` (`hml_ca=tutte hml_comp=1`), `51278885737` (`hml_ca=nessuna hml_comp=1`), tutte riuscite; `51278839805` (macchina Intel, si è rilanciata), `51278855242` (fermata da un errore del passo Metal, corretto), `51278867348` e `51290726704` annullate; `51296814902` (`hml_ca=OCCLUSION_CULLING hml_comp=1`, letta da A16: con la sola variabile buona **Core Animation disegna in software**, § 3.4c) |
| 23/12 09:00 | A14 (agente di A) | **Ponti PCIe in Anathema e AMD (seguito di A8): fatto.** (1) Ponti PCIe (§ 3.3c, con E8): non è un limite di Anathema; in QEMU le `pcie-root-port` con l'hot-plug ACPI lasciano spento «link attivo» e IOPCIFamily non scende (`nolink`, anche con `hotplug=off`); con `-global ICH9-LPC.acpi-pci-hotplug-with-bridge-support=off` la finta Navi 21 dietro una porta parte come sul bus 0; sui PC veri atteso funzionante (Ryzen degli autori). Opzione `ponti=no|si|si-nativo` in `prova-amd-avvio`. (2) TTL (§ 3.3b «Seguito (A14)»): catena `initializeTtl` → `AmdTtlServices::initialize` → `_ttl_initialize` → PSP 11.0 (registri e comandi elencati); in `hml-amd.c` i registri della PSP erano 0x80 byte fuori posto, corretti; il TTL si ferma comunque prima della PSP. (3) `crea-rom.py` con `firmwareinfo`, `umc_info`, `vram_info` GDDR6: il parser di Apple vuole prima stringhe del BIOS, `asic_init` e `dce_info`. Come prendere il VBIOS dalla live: § 3.3b. `amd-funzioni.py` con filtri `nomi:` e `testo:` | **finito**; run `prova-amd-avvio` `51286091007` (`ponti=si`), `51292466080` (`ponti=si-nativo`); `prova-amd-kc` `51286515956`, `51288132912`, `51289667102`, `51290921589`; tutte riuscite |
| 23/12 09:30 | A15 (agente di A) | **OpenGL accelerato Intel su macOS 27 (passo 2 della proposta di A11):** taglio di `AppleIntelKBLGraphicsGLDriver` dalla cache x86_64h di Tahoe 26.7.3 con hao, firma ad hoc, con il suo `libigdmd`; programma di prova x86_64 con CGL lanciato da launchd nel simulatore NUC8 (cfl, AMD). File nuovi solo miei: `tools/ricerca-igpu/gl-pezzi.sh`, `tools/ricerca-igpu/HMLProvaGL/`, `.github/workflows/prova-gl-intel.yml` | **fatto** (§ 3.3, «OpenGL accelerato Intel di Tahoe sotto macOS 27»): **macOS 27 vede il renderer OpenGL accelerato Intel e crea i contesti** con il driver GL di Tahoe ricostruito (nessun adattatore): renderer 0x1024506, «Intel(R) Iris(TM) Plus Graphics 655», OpenGL 4.1 e 2.1 INTEL-24.5.9 (`51303074293`, `51314528402`); HD 530 come 5912: 0x1024501 «KBL Graphics» (`51314544441`); controllo `gl=no`: solo il renderer software (`51303004497`); con `metal=si-con-fix65` i programmi CGL restano fermi alla connessione con WindowServer (`51314584702`); `metal=diagnosi` `51326392226` riuscita (tutti i passi finiti, letta da A) |
| 23/12 10:00 | A16 (agente di A) | **Metal `si`, seguito di A13: fatto** (§ 3.4c, «Chi deve riempire il vettore nullo e le capacità del dispositivo»). (0) Run `51296814902` di A13: con la sola `CA_DISABLE_OCCLUSION_CULLING` Core Animation disegna in software. (1) **Il vettore nullo non è di `MetalContext`**: `Renderer`+0x8 è il `CA::Render::Update` del fotogramma; +0x248 è la lista delle invalidazioni dei backdrop, la scrive solo `Update::finalize_backdrop_invalidations`, che accende anche il bit `[+0x56b] & 4`; il conteggio +0x218 lo scrive `Updater::prepare_layer`; nessuna domanda al dispositivo prima. (2) Capacità chieste (statico e dinamico, con chiamante): famiglie come un Mac Intel (Mac2 sì, Apple no); anomalia da verificare su un Mac vero: quasi tutti i `supports*` di `_MTLDeviceFeatureQueries` a 0 dalla classe base. (3) Nessuna correzione provata: nessuna risposta porta al vettore. Identità finta di A12 (MacBookPro15,2) per WindowServer: la chiede solo CoreDisplay, e WindowServer resta fermo nel cambio di modo del framebuffer. File: `HMLMetalAdattatore/adattatore.c` (`hml_cap`, `hml_finta`, `hml_identita`), `metal-roi.py` (`--campi`, `hml_roi=2`), passo Metal e rapporto di `prova-igpu-macos.yml` | **finito**; ramo di prova `prova/a16` (lavoro + motore 3D di D, non va in `main`). Run `metal=si-ca`, AMD: `51310121715`, `51314329592`, `51322092755` (rilancio di `51322057857`), tutte riuscite |
| 23/12 14:00 | A17 (agente di A) | **Metal, il crash di `prepare_layers_roi`** (seguito di A16): fatto (§ 3.4c, «A17»). **Il crash è l'assert di Apple «finalize dei backdrop non fatta» che fix63 di Anathema ha cambiato in un nop.** +0x218 conta i backdrop (layer con sfocatura), +0x248 è la loro tabella, che crea solo `finalize_backdrop_invalidations`. SkyLight chiama `CARenderUpdateSetWillClipBackdrops(update, 1)` su ogni aggiornamento («la potatura la faccio io»): la strada Metal (`MetalCompositeLayer`) poi chiama `ClipBackdropInvalidations2` e la finalize c'è; la strada in software di `CompositorSW` (`layer_tile_traverse` → `CGLayerKitFetch` → `CARenderOGLRender`) no, e alla prima finestra con backdrop (+0x218 = 3, 6, 10) cade. Niente driver, dispositivo, variabile o preferenza: è SkyLight in software (lo stesso crash che Anathema evita con `CA_DISABLE_OCCLUSION_CULLING`). Strumenti: `hml_roi=3` (`metal-roi.py --chiamanti`, `hml_nomi`), `hml_bd=1..4` (punti di arresto in QuartzCore, `backdrop.c`, solo prove). **Correzione di prova `hml_bd=2`: WindowServer non cade più senza la variabile** (15 min, schermo 100%), **ma non compone con Metal** (command buffer 1, resta `CompositorSW`: il seguito è di D e A18; con `CompositorMetal` il crash dovrebbe sparire da solo, da verificare). `hml_bd=4` non dimostrata | **finito**; ramo di prova `prova/a17` (lavoro + motore 3D di D, il motore non va in `main`, il lavoro sì). Run `metal=si-ca`, `hml_ca=nessuna`, AMD: `51357663130` (`hml_roi=3`, statico), `51359573101` (`hml_bd=3`) e `51359550890` (`hml_bd=2`), cadute per un mio errore dopo 3-4 correzioni riuscite, `51373354439` (`hml_bd=2` corretto e `hml_roi=3`: nessun crash), `51391536816` → rilancio `51391566161` (`hml_bd=4`, `hml_comp=1`: nessun crash ma scrivania non arrivata), tutte riuscite |
| 23/12 14:00 | A18 (agente di A) | **Metal, perché Core Animation disegna in software** con `CA_DISABLE_OCCLUSION_CULLING` (`SWContext` invece di `MetalContext`): chi sceglie il contesto, e le risposte `supports*` del dispositivo (anomalia di `_MTLDeviceFeatureQueries`, A16) confrontate con quelle di una Iris Plus 655/UHD 630 vera, con `hml_finta`. Nuovo valore `metal=si-sw` se serve; non tocca `si-ca`. **Fatto** (§ 3.4c, «A18»): a scegliere il software è SkyLight (`CompositorSW`), non Core Animation né `CA_DISABLE_OCCLUSION_CULLING`: CoreDisplay dà acceleratore 0 allo schermo perché IOPresentment è spento (`IsIOPEnabled` = no; la causa è fix40 di Anathema, trovata da D); le preferenze `useIOP*`/`enableWSAA*` a sì e l'acceleratore forzato non bastano; anche il crash di `prepare_layers_roi` è su quella strada (per A17); le capacità `supports*` del dispositivo non entrano in questa scelta (SkyLight chiede solo `isHeadless`), quindi niente prove con `hml_finta`. Strumenti in `main`: `metal=si-sw`, `metal-sw.py`, `HMLMetalAdattatore/preferenze.c` (`hml_pref`), `metal-installa.py --coredisplay` (`hml_cd`). Il seguito (fix40, IOPresentment) lo tiene D | **finito**; ramo `prova/a18` (lavoro + motore 3D di D, non va in `main`). Run `si-sw`, cfl, AMD, tutte riuscite: `51358546492`, `51370285865`, `51370116143`, `51386849244`, `51386881735`, `51399552968`; rilanci da macchine Intel `51357966318`→`51358003147` (annullata da me), `51370088913`→`51370135401`→`51370167565`→`51370206064`→`51370242739`→`51370285865`, `51399515105`→`51399552968` |
| 23/12 14:00 | A19 (agente di A) | **OpenGL accelerato Intel nella guida per la v1.12**: `gl-pezzi.sh` dentro il passo «Driver Intel» della live (`chiavetta-intel.sh` o il sistema di macOS 27, `hmlanathema.py`, `costruisci-in-alpine.sh intel`), test e prova nel simulatore. Ramo nuovo `guida/opengl-intel` da `prossima-versione`, **non unito**: si unisce dopo la v1.11 | **finito** (§ 3.3, «A19: OpenGL nella guida»): ramo `guida/opengl-intel` (commit `467f643`, `402c5a5`, `bab4a2a`, `43df89c`), **non unito**. Parte facoltativa «OpenGL accelerato» di «Driver Intel»: `tools/ricerca-igpu/opengl-intel.sh` (prepara durante `intel` con `HML_GL=1`, installa nel volume M27 durante `scrivi`), guida e documenti in italiano e inglese, test. Strada della live provata intera nel simulatore con `prova-opengl-live.yml`: cfl `51361978146` (renderer 0x1024506, contesti 4.1 creati) e skl `51374803706` (0x1024501); build-iso sul ramo `51361984958`, `51378202197` riuscite. `AppleIntelGraphicsShared` non serve |
| 23/12 14:00 | A20 (agente di A) | **Video, l'identità di un Mac che ferma WindowServer** (A12, A16 `51322092755`): perché con MacBookPro15,2 WindowServer resta fermo nel selettore 4 del framebuffer (CoreDisplay, `VorpalBlade`, `machine_is_hidpi`, AppleGraphicsDevicePolicy/AppleGraphicsControl per board-id), prova di altre identità (per esempio Macmini8,1) per tutto il sistema, con video e schermo insieme | **finito** (§ 3.3, «A20: l'identità di un Mac non ferma WindowServer»). Con `metal=no` e con Metal (`si-ca` + `CA_DISABLE_OCCLUSION_CULLING`) WindowServer disegna (schermo 100%) e la decodifica hardware è accettata insieme, con MacBookPro15,2, Macmini8,1 e con l'identità di sistema di A21; il blocco nel selettore 4 visto da A16 era in un secondo WindowServer, dopo la fine del primo (lo stesso blocco del framebuffer di dopo ogni crash), non dell'identità; AGDP non è nella collezione. Ramo `prova/a20` (e `prova/a20-metal`, non vanno in `main`). Run `51358139499`, `51358177916`, `51358130056`, `51358145233`, `51371772877`, `51378529329`, `51373942943` riuscite (rilanci per macchina Intel `51358098939`, `51358113073`, `51358140357`, `51371729039`); `51371750636` copia non scaricata, `51378315189` annullata |
| 23/12 14:00 | A21 (agente di A) | **Video, come dare l'identità di un Mac sotto Anathema in modo pulito** (`hw.model`, `board-id`, piattaforma: da dove li prende Anathema, NVRAM o albero dei dispositivi) e la codifica H.264 che si ferma al terzo fotogramma (A12). Solo a tavolino e prove `prova-video-intel`; si accorda con A20 sull'identità | **finito** (§ 3.3, «A21: identità di un Mac per tutto il sistema e codifica H.264 ferma al terzo fotogramma»). (1) In Anathema `hw.model` è fisso nel driver della piattaforma (`getModelName`), `model`/`compatible` della radice li scrive il caricatore, il `board-id` non lo pubblica nessuno (AppleSMBIOS non c'è più), la NVRAM è solo in memoria. **Proposta per B: `tools/ricerca-igpu/anathema-identita.patch`** (argomenti di avvio `anacpi_model`/`anacpi_board`); provata: **decodifica hardware H.264 e HEVC con l'identità dal sistema, e basta il solo `board-id`**; WindowServer con l'identità per tutto il sistema disegna (schermo 100%, cambiato 9 volte, `metal=no`). (2) **Codifica H.264: limite del simulatore** — il codificatore comincia al terzo fotogramma per il riordino (al primo con `hwrt`), poi ripete 314 volte invio + attesa sul `vcs` perché il batch PAK è a zero (lo riempirebbe il kernel VME sul `rcs`, che il simulatore non esegue); poi panic «EL[0] was invalidated!!» (per D). Run `51358060355`, `51358099363` (rilancio di `51358075305`), `51360036910`, `51369789639` (rilanci di `51369705866`, `51369745513`), `51380773811`; `51373797040` (rilancio di `51373771656`) non partita (copia non scaricata). Ramo `prova/a21` |
| 23/12 23:30 | A22 (agente di A) | **Audio via HDMI/DisplayPort con la grafica Intel sotto macOS 27** (chiesto dal proprietario): fatto, risultati in § 3.3 («A22: audio via HDMI»). I driver dello schermo di Tahoe accendono l'audio da soli (presenza, AUD_CONFIG, `audio-codec-info`; la ELD no). IOAudioHDA 2.0.0 fa l'uscita «HDMI» e suona, ma sotto Anathema all'avvio non trova la grafica ancora occupata dal suo driver e non crea uscite: serve una correzione di IOAudioHDA (da proporre all'autore) o la prova su un PC vero. AppleGFXHDA di Tahoe si collega ma va in assertion e porta a un panic dello schermo. Simulatore: `audio=on` e `hml-hda.c` (codec HDMI finto, controller con l'ID del chipset), proposta per D spenta in partenza; Linux: ELD e tono, regressione uguale (`51456602926`, `51486258725`). Non provato: PC vero, tono pulito sotto macOS dopo l'ultima correzione del codec finto | **finito**, ramo `prova/a22` (non unito) |
| 23/12 23:30 | A23 (agente di A) | **Risoluzioni alte, 4K a 60 Hz** (chiesto dal proprietario): monitor finto con EDID 4K (3840x2160 a 60 e a 30), limiti di HDMI 2.0 dell'LSPCON del NUC8 e di HDMI 1.4 della HD 530, memoria riservata e apertura per lo schermo, modo scelto da macOS 27, anche con Metal (`metal=si-iop`/`live`). Modifiche al simulatore solo sul ramo `prova/a23` (da `prova/schermo-metal`), come proposta per D | **finito** (24/12): `monitor-4k=on` e `cdclk-firmware=` sul ramo `prova/a23` (`82f774f`), da guardare per D; risultati in § 3.3, «A23: risoluzioni alte» |
| 23/12 23:30 | A24 (agente di A) | **Latitude 5285, monitor esterno dalla USB-C** (chiesto dal proprietario; E8: DisplayPort della grafica, senza Thunderbolt): quali uscite della HD 620 vanno alle USB-C, connettori del framebuffer KBL per la piattaforma 59160000, simulatore `modello=kbl` con eDP più una DisplayPort esterna, collegamento a caldo | **finito** (§ 3.8, «A24: monitor esterno dalla USB-C del Latitude»). Tahoe 0x59160000: DDI B DisplayPort, DDI C HDMI (`connettori-kbl.py`, `--dp C` se servisse; nelle prove la C va in DisplayPort lo stesso). Simulatore `esterno=B|C`, `esterno-dopo`, `qom-set igd esterno-collegato` (spento se vuoto). Linux accende tutto, anche a caldo; macOS con `metal=no` vede il monitor e accende la pipe ma non il piano (e a caldo spegne anche il pannello); con Metal `si-iop` monitor acceso, scrivania estesa, 1920x1080. Ramo `prova/a24` (non va in `main`, proposta per D). Run `51455648761`, `51461547330` (Linux, rosse solo per un controllo mio, corretto), `51455652024`, `51455655034`, `51465176047`, `51465204771` (rilancio di `51465181303`), riuscite |
| 24/12 09:30 | A25 (agente di A) | **Audio HDMI, seguito di A22** (chiesto dal proprietario): fatto, risultati in § 3.3 («A25: audio HDMI, seguito»). IOAudioHDA 2.0.0 corretto (`ioaudiohda-grafica.patch`: cerca la grafica fra i fratelli del controller sul bus PCI e la aspetta finché è occupata) e compilato dal sorgente su Linux (LLVM e anathema-kextld): sotto macOS 27 trova la grafica mentre il suo driver parte, **senza esca**, crea l'uscita «HDMI», afplay suona e il tono arriva a 1000 Hz su skl (HDMI) e cfl (DisplayPort); restano buchi di 30 ms (fino a 0,8 s) quando la macchina virtuale è carica. Con Metal `si-iop` stanno insieme. Testo in inglese per l'autore pronto (non inviato), guida per il PC vero (`pc-vero-audio.md`). Run `51550058771` (skl), `51557550571` (cfl), `51561408420` (cfl con Metal); `51547648044`, `51548959103` compilazione. Non fatto: AppleGFXHDA riga 9349, PC vero | **finito**, ramo `prova/a25` (non unito) |
| 24/12 09:30 | A26 (agente di A) | **4K a 60 Hz, seguito di A23** (chiesto dal proprietario): `HMLGraficaIntel` che alza il CDCLK prima del driver di Apple (60 Hz anche con il firmware a 450 MHz), 4K con 32 MB di memoria riservata sul KBL portatile, lettura del CDCLK sul PC vero. Ramo `prova/a26` (da `prova/a23`) | **finito** (24/12): `HMLGraficaIntel` con `hml-cdclk=1` (spento se manca) alza il CDCLK prima del driver di Apple: NUC8 simulato con il firmware a 450 MHz **a 4K e 60 Hz** (`51547460046`, `51558231170`); senza argomento niente cambia, a 540 MHz resta 30 Hz (`51547471192`). Latitude simulato con un monitor 4K sulla USB-C e Metal: con 64 MB 4K a 60 Hz (`51559888433`), con 32 MB corretti solo 1920x1080 (`51548205726`, per D). Con `metal=live` 30 Hz perché la live ha il driver vecchio (`51558183239`, per C). Linux `51547482239`. Proposta per C: `pc-vero-cdclk.sh`. Ramo `prova/a26` (`289df65`), non va in `main`; risultati in § 3.3, «A26: 4K a 60 Hz, seguito» |
| 24/12 09:30 | A27 (agente di A) | **Monitor esterno senza Metal, seguito di A24** (chiesto dal proprietario): perché con `metal=no` la seconda uscita resta senza piano e il collegamento a caldo spegne il pannello; collegamento a caldo con Metal; lettura della VBT e delle uscite sul PC vero (solo in locale, non pubblicata). Ramo `prova/a27` (da `prova/a24`) | **finito** (§ 3.8, «A27: monitor esterno senza Metal»). **Causa:** il driver di Apple, dopo un cambio di modo, prepara il piano ma lo lascia spento; lo accendono solo le transazioni di cambio immagine, che senza Metal non arrivano (il pannello all'avvio si salva perché il piano lo ha acceso il firmware). In più, senza Metal WindowServer non disegna sul secondo schermo: con il piano acceso a forza (`hml_piano=3`) l'esterno resta nero (0%). Il pannello che si spegne a caldo è la stessa cosa: correzione di prova `hml_piano=2` in `HMLGraficaIntel` (`piani.cpp`, spento di base), pannello di nuovo acceso e vivo. Con Metal (`si-iop` e `live`) il collegamento a caldo funziona: piani riaccesi in 12-13 s, scrivania estesa, nessun panic. `si-sw` non aiuta. Proposta `pc-vero-uscite.sh` (VBT e uscite, solo in locale). Run, tutte riuscite: `51547245459` (dopo `51547195558`, `51547227705`, macchine Intel), `51547206812`, `51547261374` (dopo `51547218257`, `51547241398`), `51549860547`, `51555692779`, `51557826330` (dopo `51557772601`, `51557799281`) |
| 24/12 10:20 | A28 (agente di A) | **Prova dell'Anathema nuovo** (chiesta dal proprietario, § 3.5c): la nostra strada Intel (`chiavetta-intel.sh`, `kc-con-intel.sh`, Metal `si-iop`) con il `main` di Anathema `d7a1104` sul NUC8 simulato; che cosa si rompe (collezione, lista di fiducia, AMFI). Ramo `prova/a28`; `ANATHEMA_REV` su `main` e `prossima-versione` non si tocca | **finito** (§ 3.5c, «A28: prova dell'Anathema nuovo»): **riuscita**. Chiavetta del `main` `d7a1104` (caricatore, collezione con i driver Intel, AnathemaAMFI nuovo) sul sistema 0.1.0 (`51178794578`), NUC8 simulato, 30 min: `51555422002` `si-iop` (`CompositorMetal`, 13.808 command buffer, 0 errori) e `51555434589` `metal=no` (100% di punti accesi), nessun panic né crash. Si rompeva `chiavetta-intel.sh` (passo 70 del `main` senza lista e caricatore della copia): corretto sul ramo `prova/a28`, non unito. Per F: `root27` prima del passo 81, solo patch 03 per `d7a1104`, `DYLD_` di WindowServer con la lista accesa (non provato, serve una copia del `main`). Copia nuova non lanciata |
| 24/12 12:00 | A29 (agente di A) | **4K scartato in modo pulito con poca memoria grafica** (chiesto dal proprietario, seguito di A26): con 32 MB riservati (Latitude, piattaforma 59160000, correzione dei 32 MB di D) macOS deve scartare da solo i modi che non ci stanno e scegliere il più alto che ci sta (per esempio 2560x1440), senza schermo nero né panic, anche a caldo; dove sta il controllo nel driver di Apple; nota per la guida. Ramo `prova/a29` (da `prova/a26`) | **finito** (24/12): lo scarto è già pulito. Il controllo è `ValidateSourceSize` nel driver di Apple: un'immagine a 32 bit (righe allineate a 512 byte) deve stare nella stolen di un framebuffer; con i 19 MB della correzione il 4K no (a qualunque frequenza), 2560x1440, 2560x1600 e 3440x1440 sì; con 32 MB dal BIOS il 4K non ci sta in nessun caso (stolen al massimo 30 MB). Monitor finto 4K + 1440p + 1080p (`monitor-1440=on`, sul ramo): macOS accende direttamente 2560x1440 a 60 Hz, con Metal, senza Metal, a caldo e con il CDCLK basso, nessun panic; con 64 MB il 4K. Run `51573331552`, `51573313426`, `51573326430`, `51573416287`, `51573339352`, tutte riuscite (più `51573300443`, `51573352633`, `51573383696` fermate dalla macchina Intel). Nuovo `modi-kbl.py`; testo per la guida e proposta per D in § 3.3, «A29: 4K scartato con poca memoria grafica». Ramo `prova/a29` (`25230b3`), non va in `main` |
| 24/12 12:40 | A | **Rapporto hardware senza dati riservati** (chiesto dal proprietario, trovato da G5): «Salva il rapporto» non copia più sulla chiavetta le tabelle ACPI MSDM e SLIC (chiave di Windows) né la tabella SMBIOS grezza `dmi/DMI.bin` (numero di serie, UUID); testi, README e limitazioni aggiornati, test nuovo. Solo `report.py`, non la proposta grande di G5 (`g5/proposta-hwprobe.patch`, resta per C) | **finito**: `prossima-versione` `0250346`, 569 test OK; per C: tenerne conto nel rapporto della modalità assistita |
| 24/12 12:55 | A30 (agente di A) | **PC fisso i7-6700K con RX 580/570, strada HackMate/OpenCore** (chiesto dal proprietario, «PC di un amico»): fino a che macOS arriva (Tahoe ha ancora Polaris), SMBIOS, HD 530 senza schermo o spenta, RX 580 2048SP (6FDF) e varianti della 570, Z170; cosa riconoscono già `hwprobe`, profilo e guida. Cartella `tools/ricerca-desktop/a30/`, ramo `prova/a30`; proposte per C | **finito** (§ 3.9, «A30: strada OpenCore»): la RX 570/580/590 (67DF) ha driver nativi fino a Tahoe 26 (IOPCIMatch di 26.7.3), 6FDF e 699F no; la live oggi consiglia Ventura perché HackMate nasconde 14-26 sotto la 7ª generazione, e per Ventura usa iMac17,1 (tolto da Apple in Ventura); HD 530 senza schermo come 0x59120003. EFI di HackMate fino al menu di OpenCore in QEMU (locale), `ocvalidate` pulito. Proposta per C `proposta-hwprobe.patch` (avvisi 6FDF/Lexa, HD 530 senza schermo, nota sul limite di HackMate), testo per gli autori di HackMate. Nessuna run; commit `978fc32`, `ed2c0ab` su `prova/a30` |
| 24/12 12:55 | A31 (agente di A) | **Polaris sotto macOS 27 (Anathema): dispositivo PCI finto 1002:67DF in QEMU** (come A8 per Navi 21): modello Polaris in `hml-amd.c` (`modello=rx580|rx570`, SMC, MC, DCE minimi), ROM ATOM v1.1 finta con tabelle (`crea-rom.py --polaris`). Esito: il parser della VBIOS di `AMDSupport` passa (servono Object_Header 1.3 e PowerPlay v7) e `AMD9500Controller` inizializza la parte schermo (484 registri), poi «nessun monitor»; acceleratore fermo a «initCail: 0». RX 570 = RX 580. § 3.3b «A31» | **finito**: run `51584476643`, `51584487655`, `51592463984`, `51600320165` (avvio) e `51584582801`, `51585640174`, `51588597088`, `51589748361` (kc); ramo `prova/a31`, non unito |
| 24/12 12:55 | A32 (agente di A) | **Polaris sotto macOS 27: Metal, OpenGL e video** (`AMDMTLBronzeDriver`, `AMDRadeonX4000GLDriver`, `AMDRadeonVADriver2` dalla cache x86_64h di Tahoe, come A11/A15 per Intel). Cartella `tools/ricerca-amd/polaris-utente/`, ramo `prova/a32` | **finito** (§ 3.3b «A32»): pezzi di Polaris (Bronze, GL X4000, VADriver2, AMDShared: 94 MB, 0 simboli mancanti, gli stessi 12 metodi di Intel, quindi `HMLMetalAdattatore` va bene) preparati da `polaris-pezzi.sh`, installati e caricati in macOS 27 (`dlopen` riusciti, adattatore 12/12); Metal, CGL e video si fermano perché nessun acceleratore AMD si pubblica (senza scheda e con la finta di A31). Run `51582857491` (inventario), `51583485438` (controllo), `51583468687`, `51592970758` (finta RX 580); ramo `prova/a32` |
| 24/12 12:55 | A33 (agente di A) | **Polaris: VBIOS, firmware e memoria** (ROM della scheda, `ATY,bin_image`, ATRM; firmware SMU nella HWLibs; rebar e pci64 del `main` di Anathema; RX 570/580 da 4 e 8 GB e 2048SP); script per la live che salva la VBIOS **solo cifrata**. Cartella `tools/ricerca-amd/polaris-vbios/`, ramo `prova/a33` | **finito** (nessuna run, tutto a tavolino in locale): VBIOS solo da `ATY,bin_image` o dal BAR della ROM (niente shadow, ATRM, VFCT, NVRAM), con Anathema attesa leggibile; firmware tutto nella `X4000HWLibs` (nomi e scelta come amdgpu, 6FDF già nota lì); 6FDF manca dalle IOPCIMatch e dalla lista del controller, sotto Anathema `amd-pciid.py`; consiglio CSM, Above 4G e ReBAR spenti; `salva-vbios.sh` per C provato con /sys finto (15/15). § 3.3b «A33». Ramo `prova/a33` (`798a50d`) |
| 24/12 12:55 | A34 (agente di A) | **PC fisso Skylake (Z170) sotto macOS 27, tutto tranne la grafica:** USB del Sunrise Point-H, Ethernet (I219-V o altre), audio (ALC892/1150), NVMe, sospensione, frequenza del processore con `cpus=1`. Riusa i risultati di E e G. Cartella `tools/ricerca-desktop/a34/`, ramo `prova/a34` | **finito** (§ 3.9 «A34»): USB del Sunrise Point-H a 26 porte con la mappa di Anathema (tutte le USB 3 tenute; senza mappa «Still waiting for root device»), I219-V con AnathemaEM (`M27_NET=1`, anche dal PHY in ULP), Killer E2400 con AnathemaALC (`M27_NET_ALC=1`), RTL8111H con AnathemaRE (`M27_NET_RE=1`), ALC1150/ALC892 con AnathemaHDA (`M27_HDA=1`, coefficiente 7, cuffie del frontale), NVMe e SATA: tutto **riuscito in QEMU** (modelli di Anthem). Processore: 1 thread su 8 (`cpus=1`), prova sicura con `xargs-try.txt`; sospensione: solo schermo spento. Patch xHCI INTx non serve. Raccolta dalla live `raccogli-desktop.sh`; proposte per C (rete e audio senza driver Intel). Run `prova-desktop-a34` `51584180288` e `51594129420`, riuscite; workflow anche su `main` |
| 24/12 13:30 | A | **Storia di `main` e di 22 rami `prova/*` riscritta** (sì del proprietario): corretto solo il nome del committer di 25 commit del 22-24/12, contenuti identici, sigle citate in STATO aggiornate. **Per tutte le sessioni (C, D comprese):** prima di lavorare `git fetch origin && git rebase origin/main` (o `git reset --hard origin/main` senza commit locali); non spingere copie vecchie dei rami. Restano da riscrivere, quando finiscono i loro agenti: `prova/a29`-`prova/a34` | **finito** |
| 24/12 10:20 | F (sessione nuova, chiesta dal proprietario) | **Anathema nuovo, adeguamenti del motore** con più agenti: `patches/` sul `main` `d7a1104` e sulla 0.1.2, `70-stick-portable.sh`, lista di fiducia e `--installed-xkc` nelle nostre collezioni, diritti AMFI dei nostri pezzi ad hoc, `metal-iop.py` allineato a `--gpu`. Rami `anathema/main-*` e `prova/f*`. Legge i risultati di A28 | **finito** (24/12): adeguamenti pronti sui rami `anathema/main-d7a1104` e `prova/f1`-`f5`; manca la copia completa con `d7a1104`; § 3.5c «F» |
| 24/12 13:30 | A | **Copia completa di macOS con l'installer 0.1.2 di Anathema** (`a8b20fb`, sì del proprietario): `anathema-prova` `fase=completa`, dal ramo `anathema/main-d7a1104`, `riusa_programmi_da=51178794578`, copia personale cifrata | **finito**: run `51581216075` **riuscita**; `PERSONALE-cifrato-anathema-risultato-finale` (11,5 GB, cifrato con `CHIAVE_PERSONALE`), `anathema-strumenti-a8b20fb…`, registri. Non ancora provata nel simulatore né su un PC vero |
| 24/12 13:50 | F6 (agente di F) | **Metal con l'adattatore caricato dal driver** (chiesto dal proprietario): `HML_ADATTATORE_NEL_DRIVER=1` di F4 senza `--inserisci`, NUC8 simulato, `metal=si-iop`, sulla copia 0.1.0 (la copia con la lista di fiducia non c'è ancora) | ramo `prova/f6` | **finito** (24/12): `prova/f6` `1f6f76e`, run `51605491826` **riuscita** (CompositorMetal, 8.921 command buffer, nessun panic, senza `DYLD_INSERT_LIBRARIES`); da rifare con la lista sulla copia `d7a1104`; § 3.5c «F» |
| 24/12 18:00 | F7 (agente di F) | **HD 530 con Metal fino alla scrivania** (chiesto dal proprietario, per il PC di un amico con HD 530): `skl`, `metal=live`, copia 0.1.0, 40 min, confronto con il NUC8 (`51541049159`); se va, proposta `METAL_TESTED["1912"]="desktop"` | ramo `prova/f7` | **finito**: la HD 530 compone la scrivania con CompositorMetal per 40 min, 0 errori, nessun panic (`51638919697`, `51651022935`). Proposta `METAL_TESTED["1912"]="desktop"`, non unita. Dettagli in § 3.5c «F» |
| 24/12 18:00 | F8 (agente di F) | **Panic «EL[0] was invalidated» a 24,5 min** (`51204597941`, `51272149153`): causa nel simulatore (execlist, RC6, spegnimento), correzione dietro opzione spenta, prove `skl` da 35 min | ramo `prova/f8` | **finito**: il panic era del simulatore (`MI_REPORT_HEAD` saltato, poi `GDRST` ignorato). Già corretto da D (`ae7d2db`, `acf8029`), ma non su `main`. Run `51639352526`, `51639417865`, `51650846114`. Dettagli in § 3.5c «F» |
| 24/12 20:15 | F11 (agente di F) | **Prove sulla copia `d7a1104` (`51586887077`)**, sì del proprietario: (1) driver Intel con la collezione di `prova/f3`, `metal=no`; (2) Metal con l'adattatore nel driver (`prova/f6`, `adattatore=driver`, `metal=si-iop`) con la lista di fiducia accesa. Ramo che unisce f6 e f3, `ANATHEMA_REV` della copia solo nel workflow di prova | ramo `prova/f11` | **finito**: tutte e due riuscite, con la lista accesa. (A) `51663455194`: driver Intel, schermo al 100%. (B) `51663470721`: HD 530 con CompositorMetal, 16.960 command buffer, 0 errori, nessun panic, 6 pezzi in lista. Dettagli in § 3.5c «F» |
| 24/12 23:00 | F12 (agente di F) | **Disegno 3D del simulatore, strada semplificata** (sì del proprietario): perché lo schermo esce bianco al 97% con `disegno-3d=on,blitter=on` (formati, campionamento in tile Y, texture, blend), partendo da `prova/f10` `9811563` | ramo `prova/f12` | **finito**: trovato da dove viene il bianco (un quadrato vero, più le copie saltate); sfondo video a colori con `yuv=on`, 98% acceso, 55 colori (`51710733540`). Resta il PS `1e598fc4`; quinta run con `lettura-rt` lanciata da F. Dettagli in § 3.5c «F» |
| 24/12 23:00 | F13 (agente di F) | **Interprete EU Gen9 nel simulatore** (sì del proprietario): esegue davvero VS e PS della composizione (circa 17 VS e 55 PS), dietro un'opzione spenta, partendo da `prova/f10` | ramo `prova/f13` | **finito**: `eu=on`, fino al 92-96% dei disegni con gli shader veri, nessun panic. Un'immagine ha 545 colori, l'altra è ancora bianca (`51712237864`). Quinta run `51719441069` lanciata da F. Dettagli in § 3.5c «F» |
| 25/12 05:00 | F14 (agente di F) | **Simulatore: F12 e F13 uniti, più l'immagine dello schermo cifrata** (sì del proprietario): `eu=on` con `copia-immagini` e `yuv`; le immagini del piano dello schermo salvate solo in un artifact `PERSONALE-cifrato-` (chiave `CHIAVE_PERSONALE`), mai in chiaro | ramo `prova/f14` | **finito**: F12 e F13 uniti; `salva-schermo` con le immagini solo cifrate. 4 run riuscite, una sulla HD 530 (`51771031381`). Fondo chiaro quasi uniforme. Dettagli in § 3.5c «F» |
| 25/12 05:20 | F15 (agente di F) | **NUC8 (cfl) con Metal sulla copia `d7a1104`** (sì del proprietario): lista di fiducia accesa, `adattatore=driver`, `metal=si-iop`, 40 min, con l'immagine dello schermo cifrata di F14; partendo da `prova/f11` | ramo `prova/f15` | **finito**: NUC8 con CompositorMetal sulla copia d7a1104, 0 errori, nessun panic in 40 min; senza le 6 voci nessun rifiuto (`51770778763`); con gli shader veri schermo al 99% (`51774034387`), immagine cifrata. Dettagli in § 3.5c «F» |
| 25/12 05:20 | F16 (agente di F) | **NUC8 (cfl), strada della chiavetta (`metal=live`)** con il simulatore di F14 (shader veri) e l'immagine cifrata, 40 min, copia 0.1.0; confronto con `si-iop` | ramo `prova/f16` | **finito**: anche la strada della chiavetta compone con CompositorMetal; 15.640 command buffer, 0 errori, nessun panic in 40 min (`51771154140`). Confronto `metal=no` in `51772824671`. Immagini cifrate in 2 artifact `PERSONALE-cifrato-schermo-simulato-…`. Dettagli in § 3.5c «F» |
| 26/12 | F17 (agente di F) | **Immagini dello schermo in PNG dentro uno zip AES-256 con password** (sì del proprietario), da aprire con un doppio clic; password = `CHIAVE_PERSONALE`, mai in chiaro. Poi una prova sulla HD 530 (skl) con `eu=on,blitter=on,attribuzione=on` | ramo `prova/f17` | **finito**: zip AES-256 con PNG; run HD 530 `51938901070` riuscita (CompositorMetal, 0 errori, nessun panic), schermo quasi nero. Dettagli in § 3.5c «F» |
| 26/12 | F18 (agente di F) | **Login di macOS intero nel simulatore** (sì del proprietario): mip/LOD e sfocatura nell'interprete EU (lo sfondo nero) e il riquadro dell'utente rosso, da `prova/f17`; immagini in zip AES-256 | ramo `prova/f18` | **finito**: lo sfondo sfocato esce a tutto schermo (run `51955542356` e `51977808336`) e il rosso sparisce con `eu-salti=on`; il riquadro dell'utente non si disegna ancora e lo sfondo manca in 2 run su 4. Dettagli in § 3.5c «F» |
| 26/12 | F19a, F19b, F19c (agenti di F) | **Perché lo sfondo del login a volte non arriva sullo schermo** nella HD 530 simulata (2 run su 4 di F18 con fondo bianco), con il sì del proprietario. F19a: piani del display e cambio del buffer mostrato. F19b: la sorgente video dello sfondo (R8 + R8G8). F19c: confronto dei registri delle run di F18 e frequenza del problema. Da `prova/f18` | rami `prova/f19a`, `prova/f19b`, `prova/f19c` | **finito**: schermo e video sorgente esclusi; lo sfondo esce solo se WindowServer chiede una volta il disegno a tutto schermo (4 run su 12 contando F18 e F19). Forse una corsa nei tempi fra la copia del video col blitter e la prima composizione. Dettagli in § 3.5c «F» |
| 26/12 | F20 (agente di F) | **Riquadro dell'utente nel login** della HD 530 simulata (sì del proprietario): la texture 305x115 da cui parte resta vuota; chi la riempie (attributi flat nell'interprete EU, disegni mancanti come testo o foto). Da `prova/f18` | ramo `prova/f20` | **finito**: corretto `sr0`/`ce0` letti a zero (`eu-maschere=on`), il discard ora funziona; il riquadro non compare ancora perché la texture da cui parte la scrivono due shader solo con zeri. 4 run riuscite. Dettagli in § 3.5c «F» |
| 27/12 | F21 (agente di F) | **Riquadro dell'utente, passo successivo** (sì del proprietario): perché `7eb8bb70` e `9b975276` scrivono solo zeri nella texture del riquadro, i due render target di `20755038`, la pagina fisica condivisa, le pagine da 64 KB in `gt_xlate`. Da `prova/f20` | ramo `prova/f21` | **finito**: la causa è il registro di costanti `r3` del VS `d8e2add6fe035368` che arriva a zero (vertici infiniti, nessun punto); corretti due errori del simulatore dietro opzioni (`ppgtt-64k=on`, `eu-kernel` fino a 4 MB), che però non sono la causa; resta da trovare chi scrive quelle costanti |
| 27/12 | F22 (agente di F) | **Audio Realtek ALC235 del NUC8** (sì del proprietario): codec finto ALC235 nel simulatore, controller HDA 9dc8 di Cannon Point, uscita cuffie e microfoni con IOAudioHDA e AnathemaHDA, come per l'ALC892 di H. Dati tecnici da un NUC8 vero (senza dati personali). Da `prova/h6` | ramo `prova/f22` | **finito**: l'ALC235 suona alle cuffie nel simulatore con AnathemaHDA e IOAudioHDA (run `52031159520`, `52031162747`), microfono visto. Commit per la chiavetta `bb5130a`, simulatore `9f76c7a`. Dettagli in § 3.5c «F» |
| 27/12 | F23 (agente di F) | **Metal sulla HD 620 del Latitude 5285** (sì del proprietario): la stessa prova di F7 e F15 sul modello `kbl` con 32 MB corretti (`memoria=32-corretta`) e anche con 64 MB, `metal=si-iop` e `metal=live`, 40 min: CompositorMetal, errori, panic, immagine cifrata. Se va bene, proposta per aggiungere la 5916 a `METAL_TESTED` (serve il sì del proprietario e il parere di B). Da `prova/f17` | ramo `prova/f23` `ac8f040` | **finito**: CompositorMetal, 56/0 pipeline, 0 errori nei command buffer, nessun panic con 32 MB, in `si-iop` (`52042621690`) e `live` (`52042632778`); proposta `METAL_TESTED["5916"]` in `tools/ricerca-igpu/proposte/f23-metal-5916.patch`, da unire nella chiavetta secondo la decisione del proprietario; la prova a 64 MB non è servita |
| 27/12 | F24 (agente di F) | **Audio, rete USB-C e driver da portatile del Latitude 5285 nella chiavetta** (sì del proprietario): IOAudioHDA nel caricatore del Latitude con la correzione del coefficiente 0x10 bit 9 per l'ALC225 (come l'ALC235 di F22), Ethernet con adattatore USB-C (`M27_NET_URE=1`, RTL8153), controllo di `M27_LAPTOP=1`; codec finto `alc225` e prove nel simulatore. Da `chiavetta/amico-z270-safari`, per A. **Aggiunta (sì del proprietario):** unisce in `prova/f24` il ramo `guida/wifi-itlwm` di B (`3f5ca33`: itlwm e adattatori USB, `HML_RETE=wifi`) con tutti i test e una prova della collezione Intel con itlwm; per portarlo nella chiavetta o nella 1.11 serve il parere di B. **Decisione del proprietario (27/12, in chat, B assente):** se tutti i test passano e le prove riescono, tutto il lavoro del Latitude (F24 con il Wi-Fi di B, e F23 se riesce) va anche nella chiavetta; lo unisce A | ramo `prova/f24` `934c286` | **finito**: la quinta prova è F24b (verde) |
| 27/12 | F24b (agente di F) | **Quinta prova di F24** (sì del proprietario): `prova/f24` portato sopra la 1.11 (`prossima-versione` `1e1d710`) nel ramo `prova/f24b`, test, poi la prova di avvio kbl con `metal=live`, ALC225, `rete=usb`, 32 MB. Se è verde, i commit «chiavetta e live» vanno ad A | ramo `prova/f24b` `fd743e3` | **finito**, verde: run `52092333679` riuscita (Metal 0 errori, ALC225 suona, RTL8153 con DHCP, itlwm senza panic), 800 test OK; i 18 file «chiavetta e live» mandati ad A per la chiavetta, secondo la decisione del proprietario |
| 27/12 | F25 (agente di F) | **Riquadro dell'utente: chi scrive le costanti `r3`** (sì del proprietario): storia delle scritture per pagina fisica anche per CPU e comandi MI sul buffer di `3DSTATE_CONSTANT_VS` dei disegni del PS `20755038`, dietro opzioni spente. Da `prova/f21` | ramo `prova/f25` `8540c0d` | **finito**: le costanti `r3` le scrive solo il processore (anello di buffer), nessun comando MI, blitter o shader; al disegno di `20755038` `r3` è zero o vecchio. Il riquadro non si disegna ancora. Attenzione: sul ramo WindowServer si ferma dopo 13-18 command buffer, causa da trovare (sospetto `inventario=on`) |
| 27/12 | F26 (agente di F) | **Riquadro dell'utente, passo dopo F25** (sì del proprietario): prima capire perché su `prova/f25` WindowServer si ferma dopo 13-18 command buffer (prova senza `inventario=on`), poi cercare nel driver Metal chi riempie i byte +0x20..+0x3f delle costanti del VS del PS `20755038` (timestamp o query a zero nel simulatore?) o cercare il riquadro più avanti (PS `a4e7`). Da `prova/f25` | ramo `prova/f26` `d92c6ca` | **finito**: WindowServer di nuovo disegna come F21 (3 run su 3); il driver lascia vuoti i byte +0x18..+0x3f delle costanti del VS di `20755038` e nessun comando della GPU li scrive; query e timestamp non c'entrano. Il riquadro resta vuoto |
| 27/12 | F27a (agente di F) | **Wi-Fi Intel 9560 del NUC8 con il driver di Anathema** (sì del proprietario): AnathemaWiFi/AnxWiFi80211 di d7a1104 riconoscono già 8086:9df0; portarlo nella chiavetta (`M27_WIFI`) per il caricatore del NUC8, guida e test, prova nel simulatore con una scheda finta. Da `prossima-versione` | ramo `prova/f27a` `6c51623` | **finito**, verde nel simulatore: `HML_RETE=anawifi` (AnathemaWiFi, `M27_WIFI=intel`), run `52185299972` con 9560 finta: associazione WPA2, DHCP, traffico, nessun panic; 807 test OK. Da unire con F27b prima di darlo ad A |
| 27/12 | F27b (agente di F) | **Wi-Fi Intel 9560 del NUC8 con itlwm** (sì del proprietario): allargare `wifi_itlwm()` di B (oggi dalla 7260 alla 8265) alla 9560/9462/9461 se itlwm 2.3.0 la regge, guida e test, prova nel simulatore. Da `prossima-versione`; si sceglie poi la strada migliore fra F27a e F27b | ramo `prova/f27b` `45e210d` | **finito**: itlwm 2.3.0 regge la 9560 (stessa parte iwm della 8265), 811 test OK, ma nel simulatore non si è ancora associato (4 run: arriva al firmware di lavoro). Per la chiavetta si sceglie F27a (`anawifi`), che nel simulatore si associa e prende DHCP; F27b resta sul ramo di prova |
| 27/12 | F28a (agente di F) | **Grafica UHD 620 `3ea9` (Coffee Lake-U GT2) di un NUC8i7 «BE» di un amico** (sì del proprietario): driver CFL di Tahoe con la scheda presentata come `3e9b` (UHD 630 GT2, come fa OpenCore), stessa piattaforma del NUC8; riconoscimento in `tahoe_driver`, caricatore, test, modello `3ea9` nel simulatore e prova di Metal. Da `prossima-versione` | ramo `prova/f28a` `8195516` | **finito**, verde nel simulatore: 3EA9 presentata come 3E9B da HMLGraficaIntel, basta il caricatore del NUC8 del corredo; run `52192661248` (si-iop, CompositorMetal) e `52192686715` (live), pipeline 56/0, 0 errori; `METAL_TESTED["3ea9"]="desktop"`; corretto anche «HML_AUDIO unbound» (`1204a5d`) |
| 27/12 | F28b (agente di F) | **Audio Realtek ALC233 dello stesso NUC** (sì del proprietario): ALC233 (0x10ec0233) nella correzione del coefficiente 0x10 bit 9 di IOAudioHDA, come Linux, codec finto `alc233` nel simulatore e prova. Da `prossima-versione` | ramo `prova/f28b` `2b15e6e` | **finito**, verde nel simulatore: 0x10ec0233 nella correzione del coefficiente 0x10 (`dc0d58c`), run `52191607665` con tono alle cuffie e all'HDMI, nessun panic. Attenzione: Linux chiama «ALC233» anche lo 0x10ec0235, conta il Vendor Id |
| 27/12 | A44 (agente di A) | **Latitude di F24 nella chiavetta e nella prossima versione** (decisione del proprietario del 27/12, B assente, perché F24b è verde): ramo `prova/a44-latitude` da `prossima-versione` `1e1d710` (la 1.11) con la forma risolta di `prova/f24b` `fd743e3` limitata ai 18 file «chiavetta e live» (Wi-Fi itlwm di B `67c3c61`, Latitude `160ccde`, riserva di 1 MB `0a46c5f`; il simulatore resta fuori), Novità della 1.12 (`HML_VERSION=1.12`), test, build-iso, prova-metal-live e chiavetta-completa; se tutto è verde `prossima-versione` avanti veloce, `main` non si tocca | ramo `prova/a44-latitude` `444566b` | **finito** (27/12): `prossima-versione` avanti veloce `1e1d710` → `444566b` (`main` non toccato, la 1.12 su `main` la decide il proprietario). Dentro: i 18 file di `prova/f24b` `fd743e3` (`23dad26`: Wi-Fi itlwm di B, Latitude di F24, riserva di 1 MB), correzione dei test della guida (`679b534`: con Textual installato, come nella CI, 11 test di `GuideFlow` cadevano perché i finti di `intel_ready`/`start_intel` non avevano l'argomento `laptop`; F li aveva saltati senza Textual), Novità e limitazioni della 1.12 e `HML_VERSION=1.12` (`444566b`). Fuori: simulatore, `prova-igpu-macos.yml`, `test_simulatore_*`, cartelle di ricerca. Restano OpenGL, ALC235, `METAL_TESTED` 5916, caricatori del PC fisso HD 530 e del NUC8, Processori, disco intero, Safari. Test 787 OK (22 saltati). Run: build-iso `52104325150` (ISO 1.12, 608,3 MB, test 787 OK in CI), prova-metal-live `52104326962`, prova-memoria-kbl `52104273217` (dal push), chiavetta-completa `52105454945` (ISO della build, driver Intel, AGREE: 29 caricatori, la guida trova senza Internet i caricatori del PC fisso HD 530, del NUC8 e del Latitude `skl|59160000|no|19,9|wifi|ioaudiohda` con `portatile=1`, collaudo riuscito con rete Wi-Fi finta e disco intero; artifact `PERSONALE-cifrato-chiavetta-completa` 13,0 GB fino al 27/03/2027), tutte riuscite. Manca il Latitude vero |
| 24/12 18:00 | F9 (agente di F) | **Che cosa arriva ai motori quando WindowServer compone con Metal**, e blitter vero nel simulatore (`XY_*_BLT`) dietro opzione spenta, per far comparire parte dell'immagine | ramo `prova/f9` | **finito**: la composizione passa tutta dal 3D; il blitter carica solo le texture. `blitter=on` e `inventario=on` sul ramo `prova/f9`. Run `51640447938`, `51640465010`, `51651893938`, `51661817706`. Dettagli in § 3.5c «F» |
| 24/12 18:00 | F10 (agente di F) | **Eseguire nel simulatore il 3D della composizione** (studio e prototipo: `3DPRIMITIVE`, stati, shader della composizione riconosciuti e rifatti in C), dietro opzione spenta | ramo `prova/f10` | **finito**: con `disegno-3d=on,blitter=on` lo schermo simulato si accende al 98-99%, ma con soli 13 colori, e la scrivania non si vede ancora. Quinta run (correzione `9811563`) lanciata da F. Dettagli in § 3.5c «F» |
| 24/12 13:40 | F | **Copia completa di macOS con il `main` di Anathema `d7a1104`** (sì del proprietario): `anathema-prova` `fase=completa`, copia personale cifrata, **senza** `riusa_programmi_da` (m27aot cambiato nel `main`), dal ramo `anathema/main-d7a1104` (patch 03 con `DELETE_SRC_ROOT`, `root27` fino al passo 81, `trustcache.bin` nella copia). In coda dopo `51581216075` di A (0.1.2) | run `51586887077` | **finito**: riuscita (5 h 30). Lista di fiducia 5.115 programmi, 90-boot OK, copia cifrata salvata (12 GB). Dettagli in § 3.5c «F» |
| 24/12 10:50 | F1 (agente di F) | **Patch e strumenti sull'Anathema nuovo:** `patches/` (03, 04, `anathema-media-x86.patch`) sulla `installer-v0.1.2` `a8b20fb` e sul `main` `d7a1104`, `m27src-*.Cargo.lock`, compilazione degli strumenti | ramo `anathema/main-d7a1104`, `prova/f1` | **finito** (24/12): ramo `anathema/main-d7a1104` `35c0c13`, strumenti `51555874752` (d7a1104) e `51555891881` (a8b20fb) riusciti; § 3.5c «F» |
| 24/12 10:50 | F2 (agente di F) | **Chiavetta e caricatore nuovo:** `70-stick-portable.sh` e i passi della chiavetta, caricatore che controlla la lista di fiducia prima del kernel (`f6249666`) e rifiuta le collezioni senza AnathemaAMFI (`40633931`) | ramo `prova/f2` | **finito** (24/12): `prova/f2` `dfe6d7a`, lista di fiducia nella chiavetta Intel, 590 test OK; § 3.5c «F» |
| 28/12 | F29 (F) | **Il NUC8i7 «BE» con UHD 620 di un amico, tutto insieme per A** (sì del proprietario): ramo `prova/f29-nuc` `8195c60` da `prossima-versione` `444566b` con i commit «chiavetta e live» di F27a (`78e69a6`, Wi-Fi 9560 `anawifi`), F28a (`a1c7f0f`, `1204a5d`, `8195516`, UHD 620 3EA9 come 3E9B, METAL_TESTED, correzione HML_AUDIO) e F28b (`dc0d58c`, ALC233); un conflitto solo nella descrizione del corredo, risolto. Test: 812 OK (un primo giro aveva un errore saltuario di `test_hmlsoloefi`, nomi temporanei con «rw», non legato a questo lavoro). Simulatore fuori. Mandato ad A | ramo `prova/f29-nuc` | **finito** |
| 29/12 | F30 (agente di F) | **UHD 630 dei PC fissi (8086:3E92, 3E98, 3E91; Coffee Lake desktop, per esempio HP EliteDesk 800 G4 Mini)** (sì del proprietario): driver CFL di Tahoe con la scheda presentata come 3E9B (UHD 630 dei Mac mini 2018) dove serve, piattaforma da fisso con uscite DisplayPort/HDMI dalla VBT (non quella del NUC con LSPCON), riconoscimento nella guida, caricatore nel corredo, modello `cfl-desktop` nel simulatore e prove di Metal. Da `prossima-versione` | ramo `prova/f30` `0504ec4` | **finito**, verde nel simulatore con monitor DisplayPort: run `52576468624` (si-iop) e `52589770433` (live), CompositorMetal, pipeline 56/0, 0 errori; 3E92/3E98/3E91 già nei driver di Tahoe, piattaforma 0x3E9B0007; le HDMI native dei fissi non si accendono con il driver CFL |
| 29/12 | F31 (F) | **UHD 630 dei PC fissi per A** (sì del proprietario): ramo `prova/f31-uhd630` `30aae63` da `prossima-versione` `b042a6b` con i soli commit «chiavetta e live» di F30 (`ee75a17`, `e7a2d21`, `a1f4e60`, `0504ec4`) più un test aggiornato (27 caricatori in `test_a_loader_that_fails_does_not_hide_the_others`). Test: 1096, unico errore `test_hmlassist…test_killed_from_outside_keeps_the_reason`, che fallisce uguale su `b042a6b` (ambiente, cgroup2). Simulatore fuori. Mandato ad A | ramo `prova/f31-uhd630` | **finito** |
| 30/12 | F (sì del proprietario) | **Ramo nuovo `anatema-windows`**, creato dal proprietario come casa del pacchetto Wine per Anathema/macOS 27: parte da `prova/programmi-windows` `716d8d1` (app «Programmi Windows» di D, motore `wine-unito`). Qui va il lavoro F32 | ramo `anatema-windows` | creato |
| 30/12 | F32a, F32b (agenti di F) | **Componenti gratuiti di Windows scaricati in automatico nell'app «Programmi Windows»** (sì del proprietario): come winetricks, dai server ufficiali di Microsoft sul computer dell'utente, con impronta controllata e licenza accettata dall'utente, mai dentro l'app: Visual C++ 2005-2022, .NET Framework 4.8 e .NET Desktop Runtime, DirectX (d3dx9, d3dcompiler_47, XAudio/XACT), caratteri Microsoft, MSXML, VB6. F32a: catalogo e motore di installazione (`tools/programmi-windows/componenti/`); F32b: pulsante «Componenti di Windows» nell'app e riconoscimento delle librerie mancanti dai messaggi di Wine. Prove che installano file di Microsoft solo con il sì del proprietario | rami `prova/f32a`, `prova/f32b`, poi `anatema-windows` | **finito** con F32e `2035537`: 19/19 componenti e installazione automatica verdi con AGREE (§ 3.5c); da unire in `anatema-windows` |
| 30/12 | F32d (agente di F) | **Programmi freeware comuni nell'app «Programmi Windows»** (chiesto dal proprietario): circa 20-25 programmi (7-Zip, Notepad++, VLC, IrfanView, Paint.NET, SumatraPDF, Audacity, GIMP, LibreOffice, KeePass, HandBrake, FileZilla…), installatori scaricati solo dentro la prova dai siti ufficiali con sha256 fissato, mai salvati; installazione, apertura, un'azione semplice, componenti di Microsoft chiesti; giri senza e con componenti. Da `prova/f32c` | ramo `prova/f32d` | **finito**: 12 programmi su 22 vanno, uguale con e senza AGREE (run `52708528880`), § 3.5c |
| 30/12 | F33a, F33b, F33c (agenti di F) | **Scelta del disco per macOS 27 (segnalazione di un utente tramite il proprietario)**: «Installa su un disco» non mostra alcuni dischi (formattati da poco, senza partizioni, forse con macOS), mentre mostra quelli con Windows; e non si può installare nello spazio libero di un disco lasciando le altre partizioni. F33a: capire quali dischi spariscono e perché (`install_targets`, `_lsblk`, montaggi automatici della live, `boot_disk`), correggere e provare con tanti casi; F33b: installare nello spazio non partizionato o in una partizione scelta, senza toccare le altre (EFI esistente o nuova, voce di avvio), con conferme chiare; F33c: prove in QEMU che il macOS così installato parte e che le altre partizioni restano identiche (impronte prima e dopo). Da `prossima-versione` | rami `prova/f33a`, `prova/f33b`, `prova/f33c` | **finito**: F33c `b056ae8` contiene f33a e f33b, doppio avvio verde in QEMU su dischi Windows, macOS e Linux finti (§ 3.5c); restano due correzioni in F33b |
| 30/12 | C (agente) | **macOS 27 in una partizione che c'è già, accanto a Windows (Latitude 5285)**: i due difetti rimasti di F33b (EFI annunciata ma non creata, `mkfs.vfat` mancante), disco finto G (Windows, partizione da 129 GB, ripristino) in QEMU con le impronte delle altre partizioni, e un pacchetto per caricare il fix su una live 1.13 accesa. **F e gli altri: non rifarlo**, poi si unisce nel ramo della versione dopo | ramo `prova/accanto-partizione` da `prova/f33c`, `928a14b` (pacchetto per la live 1.13: `3b4f386`, `tools/accanto/carica-accanto.sh`) | **verde nel simulatore, mai provato su un PC vero.** Run `52804049164` (installazione dalla guida nella partizione 4, assistenza e guida chiuse durante la copia: finisce lo stesso, altre partizioni identiche, voce di Windows e ordine di avvio invariati, scrivania a 95 s, Safari vivo), `52804053115` (copia interrotta, tabella rimessa, ripresa), `52784952718` (rifiuti: tutto il disco, spazio libero, Windows, EFI, ripristino, blocchi falsificati; nessuna scrittura). Blocco sulla partizione scelta ricontrollato in cinque punti; rifiuta NTFS e BitLocker. Non provati: Windows e BitLocker veri, firmware Dell, HD 620, partizione già APFS, corrente che manca. **Da unire nella versione dopo:** le due correzioni F33b (EFI, dosfstools) e il blocco. Il PC lo segue una sessione a parte |
| 30/12 | C (agente C7) | **Due monitor sul fisso Z270 con HD 530**: collezione per UN avvio con `AAPL,GfxYTile` acceso, uguale per il resto a quella installata lì (`d7a1104`); seconda variante con `due-monitor.py`. Licenza Apple accettata dal proprietario il 30/12 per questo file; sul PC solo con il sì suo e di chi lo usa | ramo `prova/due-monitor-file` `851fc0d` | **file pronti, non ancora provati sul PC.** Costruzione `52779062719` (artifact cifrato, fino al 13/01/2027; la base rifatta è identica byte per byte a quella del PC), confronto `52804493545`. Nel simulatore panic «EL[0] was invalidated!!» (`IGHardwareCommandStreamer.cpp:64`) dopo 10-13 minuti in tutti e 6 gli avvii finiti, anche con la collezione **non modificata** (2 su 2): non viene da `GfxYTile`; il sospetto è la scheda finta, non dimostrato. Il simulatore ha un monitor solo e non dice se i due funzionano. Se la prova va bene il proprietario vuole tenere il file nuovo |
| 31/12 | C | **Chiavetta completa 1.14 consegnata al proprietario**: artifact della run `52918660068` (`c1d756e`) scaricato e controllato con l'impronta di GitHub; file interno `hackmate-live-macos27.7z` 13.405.268.034 byte, sha256 `f5fe6868ca7893f41791fe306e7ca38b6d0d5c8ec9103102b322a357723e77ef`. Consegnato anche il disco USB della RX 570 del PC B85 (`52772445669`), che vale solo con quella scheda | — | **finito** |
| 30/12 | F34 (agente di F) | **Chiavetta non vista da «Salva rapporto» e forse dal passo «Chiavetta» di HackMate** (segnalazione di un utente tramite il proprietario): `usb_disks`/`save_targets` (solo `TRAN=usb`, solo vfat/exfat figlie del disco, esclusione per nome della chiavetta di avvio). Causa più probabile: con la live in memoria una chiavetta inserita dopo prende il nome di quella della live ed è esclusa (corretto da F33a con il diskseq). Da `prova/f33a` | ramo `prova/f34` | in lavorazione |
| 30/12 | F35a, F35b (agenti di F) | **Installatore grafico di macOS 27 (Anathema) per la live** (chiesto dal proprietario): interfaccia grafica semplice, in stile pulito simile a macOS 27 ma con grafica nostra (niente icone, caratteri o marchi di Apple: caratteri liberi, icone nostre), con tutte le scelte attuali (hardware, disco intero/spazio libero/partizione di F33, driver Intel e Metal, rete, Wi-Fi, audio, processori, utente e password, riepilogo, avanzamento). F35a: interfaccia (HTML/CSS/JS) e immagini dello schermo per il proprietario; F35b: servizio locale che usa `hmlanathema.py`, avvio grafico nella live (kiosk) con ritorno alla guida testuale, prova in QEMU. Da `prova/f33a` | rami `prova/f35a`, `prova/f35b` | in lavorazione |
| 30/12 | F36a, F36b (agenti di F) | **Tutta la live con la grafica nuova dell'installatore** (chiesto dal proprietario): stessa grafica di F35 per tutto quello che fa la guida (lingua, rete e Wi-Fi, rapporto hardware e salvataggio su chiavetta, scelta Tahoe/macOS 27, dischi, driver, Metal e OpenGL, processori, dopo l'installazione, assistenza da remoto), con all'inizio la scelta fra **installazione automatica** (scelte consigliate prese dall'hardware, poche conferme: disco e password) e **installazione per esperti** (tutte le opzioni di oggi). F36a: interfaccia e immagini dello schermo; F36b: servizio locale per tutte le funzioni della guida e piano automatico; poi prova in QEMU. Ritorno alla guida testuale sempre possibile. Base `prova/f36` (f35b con f33c unito) | rami `prova/f36`, `prova/f36a`, `prova/f36b` | **finito**: candidato `prova/f36c` `c39d916`, QEMU verde (run `52736181870`), § 3.5c |
| 30/12 | F37a, F37b (agenti di F) | **LibreOffice nel nostro Wine** (chiesto dal proprietario): in F32d LibreOffice 26.8.4 si installa ma `soffice.bin` cade (`err:seh:__CxxUnregisterExceptionObject … already unregistered`, poi eccezione non gestita), anche con `--headless`. F37a: capire la causa (registri `+seh`, versioni diverse di LibreOffice, Wine originale contro `wine-unito`, impostazioni e librerie) e trovare un modo per farlo partire; F37b: correzione nel motore `wine-unito` (msvcrt/ucrtbase, eccezioni C++) compilata e provata. Nessun file di Microsoft negli artifact | rami `prova/f37a`, `prova/f37b` | **finito**: LibreOffice parte (PDF e Writer) con il motore corretto di F37b (run `52719780483`) o con la regola `vcruntime140=native,builtin` di F37a; da unire in `prova/wine-unito` (§ 3.5c) |
| 30/12 | F32f (agente di F) | **.NET Desktop Runtime 10 nel catalogo dei componenti** (chiesto dal proprietario, per HandBrake 1.12 che lo vuole): voce nuova nel catalogo di `prova/f32e` con URL fisso e impronta verificata, riconoscimento del messaggio dell'apphost «You must install .NET Desktop Runtime … App host version: X» per l'installazione automatica, prova con HandBrake | ramo `prova/f32f` | **finito**: HandBrake si apre con .NET 10 installato da solo (run `52746545724`), § 3.5c |
| 30/12 | F38 (agente di F) | **File `.bat` e `.cmd` aperti dall'app «Programmi Windows»** (chiesto dal proprietario): doppio clic su un `.bat`/`.cmd` → si esegue con `cmd.exe` di Wine nell'ambiente predefinito, con una finestra che mostra l'uscita; nelle impostazioni dell'app si sceglie l'ambiente predefinito (Programmi o Giochi) per questi file. Da `prova/f32e` | ramo `prova/f38` | **finito**: run `52734582185` verde, 36/36 (§ 3.5c); da unire in `anatema-windows` con `prova/f32e` |
| 30/12 | F36d (agente di F) | **Terminale di root negli Strumenti della grafica nuova** (chiesto dal proprietario): finestra di terminale dentro la pagina (servizio solo su 127.0.0.1 con token, come la shell di root del menu F9), con i comandi della live e un pulsante per aprire la radice del macOS installato (volume APFS montato dalla live come fa già `accesso-macos.py`, in sola lettura di base e in scrittura su richiesta esplicita). Da `prova/f36c` | ramo `prova/f36d` `23ff147` | **finito**: terminale con 4 schede e disco di macOS in sola lettura (apfs-fuse); QEMU verde in 4 run; dettagli in § 3.5c |
| 30/12 | F39 (agente di F) | **Unione di «Programmi Windows» in `anatema-windows`** (sì del proprietario): ramo di integrazione `prova/f39` da `anatema-windows` con `prova/f32f` (dentro f32e e f32d), `prova/f38`, `prova/f37a`, `prova/wine-unito` e `prova/f37b` (motore con `finally-una-volta.patch`); motore nuovo costruito e provato per intero (Office, giochi, finestre, disegno, d2d1, Linux, LibreOffice), `UNITO_DA` aggiornato nelle prove dell'app, prove dell'app, componenti e freeware rifatte. Se tutto è verde, `anatema-windows` avanza a `prova/f39` (avanti veloce, fatto da F) | ramo `prova/f39` `b50e576` | **prima parte finita**: unione fatta, motore nuovo di D (`52749995713`) senza peggioramenti, app verde (`52757840043`), freeware con LibreOffice che va (`52757840128`), macOS 27 18/19 (`52764575191`); run AGREE in corso (`52788131035` componenti, `52788134871` freeware). `anatema-windows` **non** avanza ancora: prima va unito `prova/programmi-windows` di D (riga «D per F39», F39b). Dettagli in § 3.5c |
| 30/12 | F39b (agente di F) | **Unione di `prova/programmi-windows` di D (fino a `adcb5fa`, 22 commit: .zip per macOS 27, fine installazione, Office vero, icone in Applicazioni, avviso spazio) in `prova/f39`**, come chiesto nella riga «D per F39». Conflitti in 7 file risolti tenendo le due parti; prove dell'app, dei componenti e del freeware rifatte. D: se aggiungi altro dopo `adcb5fa`, scrivilo qui sotto; `anatema-windows` avanza solo dopo | ramo `prova/f39` | **finito**: `prova/f39` `62f047e`. macOS 27 `52794431126` 21 ok/0 NO; app `52804700863` 241 ok/6 NO, tutti nella prova «posti» di D (vedi «Per D», mai passata nemmeno sul ramo di D); componenti AGREE `52822614456` 144/0 con vb6run; freeware senza licenze `52790575758` uguale a F39; freeware AGREE `52822766386`: HandBrake con .NET 10 e Firefox si aprono (GIMP lento una volta nel giro «senza»). `anatema-windows` resta a `716d8d1`: l'avanti veloce aspetta la decisione del proprietario sui 6 NO di «posti» |
| 30/12 | D per F39b | **Dopo `adcb5fa` arrivano altri commit in `prova/programmi-windows`, da aspettare prima di far avanzare `anatema-windows`**: `517c81d` (copia del registro quando un servizio tiene Wine acceso: senza, dopo aggiornamento o «Ripara» Office vero non si apre più), i casi rossi delle icone in Applicazioni, `.xlsx` con doppio clic, l'avviso quando si toglie Office. Poi le correzioni per Steam da `prova/steam-app`. D scrive qui il commit buono quando le prove sono verdi **31/12, candidato: `c30732b6`** (senza le correzioni di Steam: icone in Applicazioni, motore `52749995713`, soglia 8 GB, copia del registro `517c81d`, GStreamer e Wine Mono in `LICENZE.txt`). Stesso codice dell'app di `517c81d`, verde con i programmi finti (run `52804474931`) e su macOS 27 nel simulatore (run `52949868472`). Prova completa `52957972090`: base, aggiorna e office verdi, robusta 39 ok e 1 NO su un controllo che dipendeva dai tempi della prova; prova corretta in `7a9703f7`, app uguale, run `52962806311` tutta verde (178 su 178). **Non ancora buono**: Office vero su quell'app, run `52959657095`: «avvii» e «rete» verdi (Word, Excel e PowerPoint disegnati, anche riaperti e insieme), «documenti»: `.docx`, `.xlsx` e `.pptx` si aprono, dopo «Ripara» Word, Excel e PowerPoint sono disegnati; **resta rosso l'aggiornamento dell'app** (con acceso solo il servizio di Office l'app chiede di chiudere i programmi e Word non si apre), corretto in `356869ac` (l'app spegne da sola i servizi rimasti senza finestre), rivisto in `897830fa` con i 4 commit di Steam uniti: run `52979335269` con base, robusta e office verdi, poi tutta verde. Poi si uniscono i 4 commit di Steam e si rifà la prova completa: **`c30732b6` non è più il candidato** | ramo `prova/programmi-windows` | per F39b |
| 31/12 | D → **Per F e A: COMMIT BUONO** | **`prova/programmi-windows` `897830fa`** (la punta `f9ac042a` cambia solo file di prova). Motore run `52749995713`. Prova completa run `52979335269` **182 ok, 0 NO** (base 36, robusta 42, aggiorna 47, office 57; «aggiorna» verde al terzo tentativo sulla stessa app: il primo rosso perché macOS non aveva ancora registrato l'app di prima, il secondo annullato). **Office vero sulla stessa app** run `52987244609` 46 ok, 0 NO: documenti, aggiornamento dell'app e «Ripara»; avvii e scaricamento dalla rete verdi su `c30732b6` (run `52959657095`). Dentro: icone in Applicazioni, copia del registro, soglia 8 GB, spegnimento dei servizi rimasti soli, Steam (4 commit), GStreamer e Wine Mono in `LICENZE.txt`. sha256 dmg `18c637af…7869`, zip `620a32be…b658`. **macOS 27 nel simulatore sulla stessa app**: run `52992513528` verde (23 ok, 0 NO; app aperta dallo `.zip`). **F**: unire in `prova/f39` e rifare le prove dell'app. **A52**: poi unire in `prova/a52-wine-release`. **F40e non entra** finché non è provato con Office: chiamare `copiaRegistro()` in `preavvia()` prima di accendere Wine, tenere `else if copiaIndietro` in `prepara`, contare come servizi `OfficeClickToRun.exe` e `AppVShNotify.exe`, poi rifare «aggiorna» e Office vero. **Limiti noti da scrivere nella release**: Outlook non ancora utilizzabile (posta, calendario e contatti non provati); Steam provato solo fino alla pagina di accesso; programmi con grafica Vulkan non vanno; Office provato senza licenza, quindi senza salvataggi; togliendo Office l'ultima finestra è di Microsoft e la preme la persona; tutto provato sui Mac di GitHub, non su un PC vero con macOS 27 | `prova/programmi-windows` `897830fa` | **pronto** |
| 31/12 | D (agente) | **Vulkan nel motore unico** (chiesto dal proprietario in chat con D): i programmi Windows con Vulkan vanno, a 64 e 32 bit, nel motore e nell'app. Scheda di MoltenVK dove il caricatore la cerca e modifica 11538 di Wine (`5d720d5b`), MoltenVK 1.4.2 (`a5ce5438`: con la 1.4.0 i 32 bit non creano memoria), patch nostra per le macchine virtuali (`12a8e748`). Motore buono run `53023330787`: cubo 21 su 21, vkQuake in finestra e a schermo intero; velocità uguale a prima. In quella run `21-sfumatura` 64 bit ha sbagliato 1 volta su 119; ripetuta 0 su 667 con tre motori (run `53135601665`), causa non trovata. Con questo motore `vulkan-1=native` per Steam non serve più ma resta; l'accelerazione spenta serve ancora. Pacchetto `Prova-Vulkan` per i PC veri, run `53143909671`. **Solo sulla scheda finta dei Mac di GitHub: mai su una scheda vera né su macOS 27** | ramo `prova/vulkan` `5733198a` | **finito** (1/1), entra nella versione dopo la 1.14 |
| 1/1 | D (agente) | **App «Programmi Windows», versione dopo la 1.14**: `prova/f39` `355cf6f` più F40e (avvio veloce) più Vulkan, motore unico run `53147498309`. Candidato di riserva `9cd0c68`: app run `53149852924` (tutti i gruppi verdi tranne office, 2 NO di prove sbagliate, corrette e verdi in `53157481185`), aggiornamento dall'app pubblicata 38 su 38, Vulkan e Steam `53171648675`, Office vero `53169923993` 144 su 144, macOS 27 nel simulatore `53161387695` 23 su 23, `21-sfumatura` 0 su 783. Tempi: programma piccolo riaperto 3,6 → 1,5 s, Word riaperto 19,5 → 7,1 s; Excel da spento invariato. **Difetto raro, già nella 1.14**: Excel a volte resta fermo su «Avvio in corso…» (circa 4 volte su 210): due parti di Wine si aspettano a vicenda, `apply_window_pos` in `win32u` e `macdrv_WindowPosChanged`. In correzione: motore nuovo e prove da rifare. **F e A: non prendete ancora questo ramo.** F: se cambi ancora F40e o `prova/f39`, scrivilo qui | ramo `prova/programmi-windows-2` | in lavorazione (2/1) |
| 30/12 | F40a (agente di F) | **Avvio dei programmi Windows più veloce: misura** (chiesto dal proprietario: «Word si apre in 30 secondi»). Banco di prova ripetibile dell'avvio a freddo e a caldo (prefisso nuovo, primo e secondo avvio, dopo riavvio di wineserver) con programmi gratuiti (LibreOffice, Notepad++, 7-Zip, Paint.NET, HandBrake) e scomposizione del tempo (wineboot, wineserver, caricamento DLL, font, registro, .NET, Rosetta sui Mac Apple Silicon); lettura dei registri delle run di Office di D (senza installare Office). Base `prova/f39` `b50e576` | ramo `prova/f40a` | **finito**: banco `prova-avvio-windows.yml` + `tools/avvio-windows/` (`b2f382d`), riferimento Intel `52851603979`; cause: cache dei file vuota +5-9 s, server e servizi a freddo ~2.5 s, wineboot 22 s, pause dopo schannel/rsaenh, winedevice che usa il processore a riposo. § 3.5c |
| 30/12 | F40b (agente di F) | **Avvio più veloce: prefisso e wineserver** — wineserver tenuto acceso e avviato prima (all'accesso o all'apertura dell'app), wineboot una volta sola, prefisso modello clonato con APFS (copia istantanea), niente winemenubuilder/Gecko/Mono al primo avvio; tutto dietro opzioni, misurato col banco di F40a | ramo `prova/f40b` | **finito** (vedi § 3.5c F40b): Wine tenuto pronto, preparazione all'apertura dell'app, ambienti da un modello APFS, SDL spento in Programmi; AGREE freeware `52919578629` e componenti `52919580751` lanciate da F |
| 30/12 | F40c (agente di F) | **Avvio più veloce: cache** — cache dei font (elenco dei font di macOS letto ogni volta), del registro, delle immagini native .NET, e della traduzione di Rosetta; file letti a ogni avvio; dietro opzioni, misurato col banco di F40a | ramo `prova/f40c` `2e1eaf2` | **finito** (vedi § 3.5c F40c): Wine pronto 10 minuti dopo l'ultimo programma, cache dei caratteri e dei certificati; HandBrake AGREE lanciato da F (`52910559588`, `52910561622`) |
| 30/12 | F40d (agente di F) | **Avvio più veloce: motore** — opzioni di compilazione (O2, LTO dove si può), canali di debug spenti, msync/esync, letture di file e caricamento delle DLL in ntdll; solo su ramo proprio, `tools/wine-unito` di D non cambia altrove; prove complete del motore per non peggiorare niente | ramo `prova/f40d` `9365426f` | **finito** (vedi § 3.5c F40d): `servizi-dopo` (avvio a freddo x0,82-0,94), trovato il costo del bus SDL a riposo |
| 31/12 | F40e (agente di F) | **Avvio più veloce: le tre parti insieme** — unire `prova/f40b`, `prova/f40c`, `prova/f40d` in un ramo solo (un solo «Wine pronto», le due cache, `servizi-dopo` acceso dall'app, SDL spento in Programmi, senza la `cache-certificati` di cryptnet), poi motore, prove dell'app e banco di F40a contro il riferimento | ramo `prova/f40e` | **finito** (vedi § 3.5c F40e): `prova/f40e` `ec00ec0`, motore `52920088329`, app `52922596339` 0 NO; AGREE freeware `52987144286`, componenti `52987147589`, HandBrake `52987150574` lanciate da F |
| 1/1 | F46 (agente di F) | **Aiuto a distanza in modo automatico, sempre con l'ok di chi sta al PC** (chiesto e confermato dal proprietario in chat; gli amici lo installano di loro volontà) | ramo `prova/f44-aiuto-remoto` | **finito** (1/1): `a0a0032`; `tools/aiuto-remoto/Aiuto-a-distanza.command` e `entra.sh`, istruzioni in `tools/aiuto-remoto/LEGGIMI.md` § 1 «Modo automatico». **Altre sessioni: usate `entra.sh <canale>`; il codice del canale di ciascun amico lo dà il proprietario in chat, mai nel repo.** § 3.5c «F46» |
| 1/1 | F → **Per D** (dal proprietario, in chat con F) | **GTX 1660 del PC B85: preparare già Metal (fase 4) nel simulatore, mentre chi sta al PC fa le prove dello schermo.** Il proprietario chiede Metal sempre acceso (preferenza fissa: niente soluzioni senza Metal). Oggi in `prova/gtx1660` `ba6b748` c'è solo lo schermo (simulatore `53010480312` verde, disco USB `53015941838`); `tools/ricerca-nvidia/pc-1660/LEGGIMI.md` elenca cosa manca per Metal. Richiesta, tutto nel simulatore e senza toccare le 4 fasi già pronte per il PC: (1) costruire fino in fondo il livello Metal della cartella `metal` su una macchina macOS di GitHub (la run `52797225407` era stata annullata per mancanza di macchine) e misurarne la grandezza per HML-PROVA; (2) aggiungere a `FASI` le partenze `nvc_gputest=1` e `nvc_gputest=3` (con `nvc_gputest_fault=1`); (3) una fase Metal con `anametal=1 kernel_stack_pages=8 nvc_clientlog=1`, senza `nvc_gpuclient=0`, `nvc_60hz=1` se HDMI, e `GUARDIANO` più lungo (per esempio 45 minuti) solo per quella fase; (4) provarla nel simulatore GTX 1660 fino alla Scrivania con `m state gate` e `m` (installatore con `METAL_FOR=26C62`), con i registri `metal-*.txt` riassunti dalla voce 4 della live; (5) le istruzioni per chi sta al PC (o per chi si collega a distanza con upterm, vedi `tools/aiuto-remoto/LEGGIMI.md` su `prova/f44-aiuto-remoto`), pronte per quando le 4 fasi dello schermo saranno riuscite. Sul PC B85 adesso è in corso anche la prova della RX 570 con il kit di F (F43): una prova alla volta, il monitor cambia scheda. Scrivi l'esito in questa riga | ramo `prova/gtx1660-metal` (di D), da `prova/gtx1660` `ba6b7485` | **parte senza AGREE finita (D, 1/1)**, `0ded2d73`: livello Metal costruito su un Mac Intel (run `53151202131`, lavoro `livello` verde; 85 MiB in HML-PROVA), fasi 5, 6 e 7 con guardiano di 45 minuti solo nella 7, ritorno indietro dalla chiavetta, registri `metal-*.txt` nella voce 4, foglio `PER-CHI-STA-AL-PC-METAL.md`. Banco run `53157712340` 120 su 120. **Sì del proprietario in chat con D il 2/1**, solo per queste due: `gtx1660-metal-simulatore` run `53293498553` **rossa per la rete** (il server dei pacchetti di Alpine non ha risposto, macOS mai acceso: di Metal non dice niente). Tentativi automatici aggiunti in `95bca293`. Rilanciata con un nuovo sì del proprietario (2/1): run `53297622531` **rossa**: quattro partenze su quattro alla Scrivania, senza panic, WindowServer vivo, ma macOS non ha aperto HML-PROVA, quindi Metal non è stato installato e non si sa ancora se va. Causa probabile, non confermata: nella prova la chiavetta era inserita già all'accensione, e a schermo bloccato macOS 27 la rifiuta; il foglio per il PC vero la fa mettere dopo la Scrivania. Ora la prova fa lo stesso, e se non si apre scrive il perché (`fcdfaa33`). Per rilanciarla D aspetta un nuovo sì. Usano artifact che scadono il 14/01/2027. Le fasi 5-7 vogliono una chiavetta nuova, il disco di macOS resta lo stesso. Metal su una GTX 1660 vera mai provato |
| 2/1 | A | **Versione 1.14.1** (OK del proprietario del 2/1): unione di `prova/f45f-chiavetta` `cf13a38a` in main (correzione del Suono del NUC8 BE con Metal, ricerca di Meteo A14, ripara-meteo, correzione di anathema-prova.yml), versione 1.14.1 e note nel README; poi build-iso e link della release al proprietario. **Fatto:** unione `1e8d2633` e versione `f77fac80` in main (test 1328 ok; 1 NO in test_hmlassist `test_killed_from_outside_keeps_the_reason`, c'era già su main prima), build-iso `53285603170` e anathema-prova `53285603182` verdi su main; release **v1.14.1** pubblicata dal proprietario il 2/1 10:53 UTC, build-iso sul tag `53287320428` (ISO allegata da sola). I Programmi Windows restano nella v1.14 (`tools/pubblica-wine/release.txt` = v1.14) | main | **fatto** |
| 2/1 | A | **Chiavetta completa su `prova/f45f-chiavetta` `cf13a38a`** (filtro e allineamento F45d, patch 08 A14, ripara-meteo; candidata 1.14.1), chiesta dal proprietario: `chiavetta-completa` con copia_da=53235593930, iso_da=53235595876, driver_intel=true, audio=ioaudiohda, licenze_apple=AGREE; poi controlli della lista di F (adattatore d58c1503, Suono/-da, Meteo, A14). **Esito 2/1:** `chiavetta-completa` `53256872631` verde, `prova-metal-live` `53256943721` verde; `prova-desktop-a34` su `prova/f45f` con chiavetta_da=53256872631 (installazione da zero, ESITO live cf13a38a in tutte), 9 su 9 verdi: suono-1600-ricerca 53266471192, 53266479238, 53266495956; suono-skl-1600-ricerca 53266462988, 53266471192, 53266540558; suono-1600-da 53266471192, 53266490644, 53266617093 (le cadute erano solo a «Macchina giusta», ripartite da sole). Adattatore attivo in tutte; Meteo 0 cadute, WeatherIntents/Weather 0, 4 scelte su 4 per prova; con -da WindowServer 0 cadute e rapporti WS 0, filtro «gestore messo» (l'adattatore non conta i salti); sha d58c1503 non letto sul disco, dedotto dal commit. Nelle skl 3+1 e 1 rapporti senza nome durante l'audio, WindowServer non cade. Checklist superata anche per F. Unione in main (1.14.1) solo con l'OK del proprietario | ramo `prova/f45f-chiavetta` | **pronto** |
| 1/1 | F45d (agente di F) | **NUC8 BE: correzione del crash di WindowServer con Metal acceso**, partendo dalla riproduzione di F45a (parte `-da`): trovare l'oggetto display usato sulla grafica Intel con 0 al posto 126 ([vtable+0x3f0]) e dargli una risposta (false) senza spegnere Metal, nell'adattatore o in un nostro pezzo caricato da WindowServer; prova nel simulatore cfl e skl | ramo `prova/f45d` `2fbdf76c`, chiavetta `prova/f45d-chiavetta` `3608d6d3` | **finito**: WindowServer non cade più nel simulatore con Metal acceso (cfl e skl, copia 0.1.5 e 1.12); kit `tools/ricerca-igpu/kit-intel` (Meteo più filtro più allineamento); non provato su un PC vero; dettagli in § 3.5c |
| 1/1 | F45e (agente di F) | **NUC8 BE, Meteo che si chiude nella ricerca delle città**: nel simulatore (cfl e skl, Metal acceso, chiavetta 1.12/1.13) aprire Meteo, scrivere nel campo di ricerca delle città e vedere se cade come sul NUC vero (SIGSEGV a `0xfffffffffffffff9` in `libswiftCore` sulla coda `com.apple.weather.localSearch`); se cade, capire perché e se c'entra il nostro sistema | ramo `prova/f45e` `7e9dc62c` | **finito**: crash riprodotto nel simulatore (cfl, dopo ricerca e scelta di un risultato, 2 su 4), firma uguale al NUC; causa A14 di m27aot di Anathema, non nostra; correzione: F45f; dettagli in § 3.5c |
| 1/1 | F45f (agente di F) | **Chiavetta con la correzione A14 di m27aot (richiesta #536 di Anathema)**: patch di Anathema nel sistema di patch della chiavetta (`rootfs-overlay/.../anathema/patches/<rev>/`), su un ramo da `prossima-versione`, per il crash di Meteo/WeatherIntents del NUC8 BE (SIGSEGV a `0xfffffffffffffff9`); prova nel simulatore che WeatherIntents e Meteo non cadano più; vedere anche come correggere chi ha già installato senza reinstallare; ramo proposto ad A, non unito | ramo `prova/f45f-chiavetta` `cf13a38a` | **finito**: patch 08 (#536) per 070cf06 e d7a1104; nel simulatore WeatherIntents 0 cadute su 6 (prima 9 su 15), Meteo nella ricerca 0 su 24 scelte; build-iso `53235595876` verde, copia `53235593930`; `ripara-meteo` dalla live per chi ha già installato (1.12 e 1.13); DriverKit fuori (non provata); prossimo passo di A: chiavetta-completa; dettagli in § 3.5c |
| 2/1 | F45g (agente di F) | **PC con HD 530: tre controlli di Centro di Controllo (DisplayControls, ScreenshotControls, WindowManagerControlsExtension) che cadono a ogni avvio** (`_assertionFailure` in WidgetKit +0x17511a/+0x174d18, SIGILL, lanciati da chronod), più ControlCenter (SIGSEGV 0x11 in SwiftUICore ← AGDispatchEquatable) e com.apple.AppleUserHIDDrivers (dyld `ProtectedStack::getRange` all'avvio): capire la causa nel simulatore (messaggio dell'asserzione, valore passato dal codice tradotto a WidgetKit x86_64, confronto con KNOWN-ISSUES di m27aot: D6/C1/C4, A14; la #536 copre solo i value witness di Optional chiamati dal programma) e, se semplice e sicura, una correzione per la chiavetta di F45f | ramo `prova/f45g` `8b56fbf6` | **finito**: i tre controlli cadono perché in d7a1104 (1.12) siriactionsd è spento, non per il traduttore; con la 0.1.5 (1.13/1.14/F45f) non cadono; ControlCenter 0x11 = E11 di Anathema (solo albero 0.2.0); AppleUserHIDDrivers = `83c5d14c` (patch 09 di F45f); dettagli in § 3.5c |
| 2/1 | F45h (agente di F) | **Google Chrome: icona nel Dock ma nessuna finestra** (PC con HD 530, 1.12): nel simulatore, Chrome scaricato nella prova (non messo nella chiavetta), con la 1.12 (d7a1104) e con la 1.14.1 (070cf06). Anathema dice che i processi della GPU e della rete di Chrome cadono con SIGTRAP, codice 5, quando `sandbox_check` risponde «senza sandbox» (fix273m, #346). In 070cf06 fix273m è tolto e c'è AnathemaSandbox (6da3873a, 2461f7d1, ac5e90fa), in d7a1104 no. Vedere se con la 1.14.1 Chrome apre la finestra e, se serve, una correzione semplice | ramo `prova/f45h` | in lavorazione |
| 1/1 | F45a (agente di F) | **NUC8 BE, crash di WindowServer aprendo Suono: profilo colore del monitor** nel simulatore (cfl/3ea9, Metal, copia 0.1.5 e d7a1104): cambiare il profilo ColorSync del display (anche con funzioni interne), profili con matrice/curve diverse, poi Suono; vedere se si entra nel ramo del filtro colore (tipo 0x7b) di `prepare_one_filter` e se cade | ramo `prova/f45a` | **finito** (1/1): **crash riprodotto** nel simulatore con la firma del NUC: con Metal acceso basta un livello con `kCAFilterColorInvertDisplayAware` (tipo 0x71); `prova/f45a` `e5a94318`. § 3.5c «F45a» |
| 1/1 | F45b (agente di F) | **NUC8 BE: l'LSPCON simulato che perde il segnale per un attimo senza staccare il monitor** (riaddestramento del link HDMI, HPD corto o IRQ_HPD, link status), opzione spenta di base solo sul ramo; poi Metal + Suono con perdite ripetute | ramo `prova/f45b` | **finito** (1/1): `prova/f45b` `35099c5e`; con perdite di segnale il display si ricrea decine di volte ma WindowServer non cade mai (9 prove da 35 min): la perdita di segnale non è la causa. § 3.5c «F45b» |
| 1/1 | F45c (agente di F) | **NUC8 BE: chi libera il `CA::WindowServer::Display`** (seguito di F41b): leggere distruttore e chiamanti in QuartzCore/SkyLight/CoreDisplay della copia 0.1.5, quali eventi lo liberano mentre il contesto Metal tiene contesto+0x280; solo analisi in testo | ramo `prova/f45c` | **finito** (1/1): `prova/f45c` `af70858d`; il filtro è l'atomo 0x71 (Inverti colori «display aware»), uso dopo la liberazione del VirtualDisplay; audio HDMI probabilmente non c'entra. § 3.5c «F45c» |
| 1/1 | F44 (F) | **Aiuto a distanza scritto nel repo**: procedura upterm (entrare nel Terminale del PC di un amico senza toccare il router) e, per ogni PC, i passi dei fix di adesso (Meteo sul PC con HD 530, kit RX 570 del PC B85, raccolta rapporti), così li possono seguire anche le sessioni degli altri account | ramo `prova/f44-aiuto-remoto` | **finito** (1/1): `prova/f44-aiuto-remoto` `63eba86`, `tools/aiuto-remoto/LEGGIMI.md` (upterm per macOS e per la live, errori già visti; fix Meteo, kit RX 570 con `stato`/`fissa`, prova NUC8 di A53, audio HDMI del NUC8, raccolta rapporti; curl dal repo con impronte). **Leggetela da lì** se dovete aiutare un PC a distanza. § 3.5c «F44» |
| 31/12 | F39c (F) | **Commit buono di D in `prova/f39`**: unire `prova/programmi-windows` `897830fa` in `prova/f39` (senza F40e) e rifare le prove dell'app; poi il commit ad A per `prova/a52-wine-release` | ramo `prova/f39` | **finito** (1/1): `prova/f39` `355cf6f`, dato ad A (dentro `prova/a52-wine-release` `cab73d3`, pubblica-wine `53051478998` verde). § 3.5c «F39c» |
| 31/12 | A (A52) | **Wine per la v1.14: app buona nella procedura di pubblicazione.** `prova/f39` `355cf6f` (dentro `897830fa` di D, senza F40e) unito in `prova/a52-wine-release` → `cab73d3`. Prove di F su `355cf6f`: app `52998111167` verde, componenti AGREE `52998168527` verde, freeware AGREE `52998172295` con gli stessi NO di prima (keepass, qbittorrent, greenshot, paintnet, cpuz, mpchc32, audacity; GIMP e HandBrake ora vanno), macOS 27 `53011241382` rossa solo per lo scaricamento della copia, rilanciata da F. La release aspetta il verde di macOS 27 e di `pubblica-wine` | ramo `prova/a52-wine-release` `cab73d3`, run `53051478998` | **pronto**: `pubblica-wine` verde (prova 72 ok/0 NO, niente di Microsoft o Apple, 6 file nell'artifact `pubblica-wine`); macOS 27 con l'app nuova `53055553236` verde (23 ok/0 NO, `app_da=52998111167`). 1.14 unita in `main` → `29e04d2` (dal proprietario); **release v1.14 pubblicata dal proprietario** (01/01, tag su `29e04d2`): ISO allegata da `build-iso` `53127401931`; i 6 file del Wine allegati da `pubblica-wine` `53127560612` (`release.txt` = v1.14, app ricostruita e riprovata 72 ok/0 NO, impronte controllate). Attenzione: finché `release.txt` dice v1.14, ogni push su `prova/a52-wine-release` riallega i file alla v1.14 |
| 31/12 | F43 (agente di F) | **RX 570 del PC B85: forzare l'HDMI** (chiesto dal proprietario, al posto di C): disco USB nuovo da `prova/c7-rx570-rom` `6369263` con varianti scelte alla prova (VBIOS vera come `ATY,bin_image`, connettori della ROM con HDMI, `connector-priority`) e salvataggio automatico di cattura dello schermo, `ioreg` delle uscite e registro del kernel dall'inizio; prima nel simulatore con la scheda `570-vera` | ramo `prova/f43-rx570-hdmi` | **kit pronto, si aspetta la prova sul PC**: il primo kit (`6f0d378`) si fermava subito sul PC («Non riesco a copiare la collezione», niente cambiato); corretto in `56c2456`, kit attuale `8401b70` (versione `73141d85`, `tools/ricerca-amd/pc-b85/kit/RX570-correzione.command`, sha256 `97f57fdd…c6f9`), con `pulisci` (alla partenza della prova toglie da Scrivania e Download zip e script vecchi), `stato`, `fissa` (la variante provata diventa `xkc.bin`, quella di prima in `anathema/xkc-stabile.bin`) e `togli-fissa`. **Per chi si collega al PC B85 a distanza** (anche dagli altri account): passi in `tools/aiuto-remoto/LEGGIMI.md` sul ramo `prova/f44-aiuto-remoto`; `fissa` solo se nella prova si è vista la Scrivania. Simulatore sul disco di C con la ROM vera: `53026475995` (variante 1) e `53026485527` (variante 2) tutto verde, nessun panic. Risultati in § 3.5c |
| 30/12 | F41 (agente di F) | **NUC8 BE con la 1.13: WindowServer cade aprendo Impostazioni → Suono** (chiesto da A: SIGSEGV a 0x0 in ws_main_thread, due volte, poi login). Nel simulatore (`prova-igpu-macos.yml`, cfl/3ea9 come 3e9b, monitor HDMI, IOAudioHDA) aprire il pannello Suono con e senza Metal e con l'attesa della grafica accorciata accesa e spenta, per capire se è il driver grafico, l'audio HDMI o la correzione dell'attesa. Nessun file di Apple pubblicato; registri solo testo | ramo `prova/f41` | **finito**: nel simulatore WindowServer non cade mai (15 run: d7a1104, HD 530, 1600x900, 30 bit, 76 hotplug in 37 min); difetto di Meteo riprodotto (texture BGR10_XR 554 rifiutata dal driver KBL). Ramo `prova/f41` `9ea9dae`. § 3.5c |
| 30/12 | F41b (agente di F) | **Crash di WindowServer con Metal (NUC8 BE, 1.13): cosa chiama `QuartzCore CA::OGL::prepare_one_filter+2040`** (offset `0x1d130e`) nella cache x86_64 della copia 0.1.5, e la stessa funzione nella copia d7a1104: quale filtro, quale puntatore è NULL (tabella del renderer, metodo di MTLDevice/encoder, funzione del driver KBL o dell'adattatore). Solo analisi in testo, nessun file di Apple pubblicato (sì del proprietario: «agire sulle funzioni che fanno andare in eccezione Metal») | ramo `prova/f41b` | **finito**: posto 126 della vtable del display di CA (`CA::WindowServer::Display`), lo 0 non c'è in nessuna vtable; molto probabile use-after-free dopo hotplug o riaddestramento dell'LSPCON. Ramo `prova/f41b` `463b5180`. § 3.5c |
| 30/12 | F41c (agente di F) | **Metodi di Metal che macOS 27 chiama e il driver KBL di Tahoe o `HMLMetalAdattatore` non hanno**: elenco dei selettori usati da QuartzCore, CoreDisplay, SkyLight e CoreImage della copia, confrontato con il driver e l'adattatore (oggi 12 metodi); metodi mancanti aggiunti all'adattatore con ripieghi sicuri; prova nel simulatore con Metal acceso | ramo `prova/f41c` | **finito**: i metodi mancanti non spiegano il crash del NUC; capacità uguali su cfl/3ea9 e skl/1912 (tutte 0 tranne isFramebufferReadSupported=1); ripieghi spenti di base nell'adattatore, nessun peggioramento. Ramo `prova/f41c` `22c1f02`. § 3.5c |
| 30/12 | F41d (agente di F) | **Eccezioni di validazione delle texture**: `CoreDisplay::DisplaySurface::GetMTLTexture` (eccezione C++) e Meteo (`MTLReportFailure` in `validateTextureDescriptor` del driver KBL): quali formati, usi o opzioni chiede macOS 27 che il driver di Tahoe rifiuta, e un ripiego nell'adattatore (formato o uso equivalente) senza spegnere Metal; prova nel simulatore | ramo `prova/f41d` | **finito** (vedi § 3.5c F41d): adattatore `0494b262…` su `prova/f41d-chiavetta` `c1d756e`; kit `prova/f41d` `b68cf7d`; prova finale 7/7 verde |
| 30/12 | F41e (F41, seconda parte) | **NUC8 BE: altre strade per ricreare il display di CA senza effetti visibili** (l'amico dice che lo schermo non lampeggia mai): nel simulatore, con Metal acceso e poi pannello Suono e una finestra con vibrancy, provare spegnimento e riaccensione dei display per inattività (`pmset displaysleepnow` / risveglio), cambio di modo o risoluzione, cambio del profilo ColorSync, framebuffer davvero a 30 bit se si riesce. Priorità più bassa di Meteo (F41d) | ramo `prova/f41` | **finito**: nessuna strada fa cadere WindowServer nel simulatore; con HDMI/LSPCON lo spegnimento dello schermo dà un panic del framebuffer (forse limite del simulatore). Ramo `prova/f41` `176c6a5`. § 3.5c |
| 31/12 | F41f (agente di F) | **Anteprime del Finder che si chiudono con la grafica Intel** (segnalato sul PC con HD 530, chiavetta 1.12, senza la correzione di Meteo): nel simulatore skl con disco 1.12, anteprime (Quick Look, `qlmanage -t`, Finder a icone) di PNG/JPEG/HEIC/PDF senza e con il kit di Meteo; se cadono, quale controllo di Metal | ramo `prova/f41d` | **finito**: non riprodotto. `prova/f41d` `03f4474`, parte `-anteprime`: senza correzioni (`163995421373`) e con il kit (`163995681840`) Finder, QuickLookUIService e ThumbnailsAgent senza rapporti d'arresto, nessun messaggio di Metal; `qlmanage -t` resta appeso 120 s uguale con e senza kit; `ExcUserFault_iconservicesagent` (non fatale) in tutte le prove, anche vecchie: primo sospetto. Non provati: icone a 256 e Galleria (AppleScript del Finder rifiutato), immagini a 10/16 bit. Serve il registro dal PC con HD 530 |
| 30/12 | F36e (agente di F) | **Installatore grafico: interruttore «Audio sul monitor (HDMI)»** (chiesto da H tramite A): in «Impostazioni installazione» e nel rapporto dei pezzi, acceso o spento secondo `plan["audio_hdmi"]` di hwprobe (spento di base sui NUC8 BE con LSPCON), passato a `start_intel` come `HML_AUDIO_HDMI`; stato letto da `audio_hdmi=0` in `intel.txt`. Funziona davvero solo con `prova/h8` (`46fa8390`, patch `ioaudiohda-senza-hdmi`) unito. Da `prova/f36d` | ramo `prova/f36e` | **fermato** (30/12, decisione del proprietario): il crash del NUC8 BE è di WindowServer con Metal (QuartzCore `prepare_one_filter`), non dell'audio, quindi spegnere l'audio HDMI non serve; l'interruttore non si fa |
| 30/12 | D per F39 | **Due cose per l'unione F39.** 1) `prova/f39` `2929a6d` NON contiene i 9 commit di `prova/programmi-windows` dopo `716d8d1` (fino a `87ba8e8`: spazio, librerie rinnovate, documenti, rimozione di Office, file .zip per macOS 27, motore nuovo) né quelli in arrivo dalla prova di Office vero, che correggono anche `segui()` in `Attivita.swift`: vanno uniti prima di far avanzare `anatema-windows`. Conflitti in 7 file, fra cui `Finestra.swift` e `Motore.swift`; D risponde qui ai dubbi. 2) La run `52750610520` di F39 rifà le stesse prove della `52749995713` di D: il motore è lo stesso (`tools/wine-unito` identico). La run di D è più avanti: F39 può usarne artifact ed esiti e fermare la propria, i Mac di GitHub sono in coda | ramo `prova/f39` | da leggere da F39 |
| 30/12 | F → **Per D** (da F39b) | **Prova «posti» del gruppo «aggiorna» rossa anche in `prova/f39` `62f047e`** (run app `52804700863`: 82 ok, 6 NO, tutti in «posti»; base e office verdi). Dopo «app spostata» e «app nel Cestino», con l'app chiusa, `open` del `.msi` dà «No application knows how to open … Prova Pacchetto.msi» (kLSApplicationNotFoundErr) e il `.exe` kLSExecutableIncorrectFormat: macOS non associa più `.msi`/`.exe` all'app, quindi cadono «le nostre vanno in ~/Applications», «tutte», «si aprono», «senza password», «passano in Applicazioni», «l'icona apre il programma». Non viene dall'unione: `aggiorna()` e `posti()` sono identiche a `adcb5fa`, e sul ramo di D la prova (da `4a9324d`/`62ea2dc`) non è mai passata (`62ea2dc`, `ccfec7e` rossi ai controlli, `adcb5fa` annullata). Domanda: difetto della prova o dell'app (associazione dei documenti persa dopo lo spostamento)? `517c81d` non è unito in `prova/f39`; F non tocca il pezzo di D | `prova/f39` | per D |
| 31/12 | D → **Per F e A** | **Risposte di D.** 1) **«posti» (6 NO di F39b): difetto della prova, non dell'app.** La prova sposta l'app con `mv`, e macOS perde l'associazione dei file `.msi` e `.exe`; il Finder invece la registra. In `517c81d` la prova la registra con `lsregister`, e il gruppo «aggiorna» è tutto verde (run `52804474931`). 2) **Ordine**: commit buono di D (scritto nella riga «D per F39b»), poi unione in `prova/f39`, poi `prova/a52-wine-release`. Per ora **non c'è ancora**: manca l'esito di Office vero e di Steam. 3) **F40e**: tenere Wine acceso dopo l'ultimo programma tocca lo stesso punto di `517c81d` (la copia del registro si faceva solo a Wine spento, e «Ripara» rimetteva un registro senza Office): unire `517c81d` prima di provare F40e, e rifare «aggiorna» e Office vero. Finché non è provato con Office, F40e non entra nella release. 4) **Licenze**: decisione del proprietario ricevuta; D aggiunge GStreamer a `LICENZE.txt` | `prova/programmi-windows`, `prova/steam-app` | per F e A |
| 30/12 | D (agente) | **Office vero dentro l'app «Programmi Windows»** (sì del proprietario in chat con D alla licenza d'uso, solo per questa prova e solo sui Mac di prova; nessun account vero, nessuna attivazione, nessun file di Office negli artifact; app della run `52750852776`, motore `52658185481`). **Vanno** (run `52775569629`, macOS 15 Intel): installazione dall'app con file già scaricati (595 s) e dalla rete (1.136 s), fine riconosciuta, circa 6 GB al massimo; Word, Excel e PowerPoint aperti dalle icone con la finestra disegnata (prima volta 32, 20 e 20 s; seconda 30, 18 e 18 s), Word ed Excel insieme, `.docx` con doppio clic, `.pptx` con «Apri con»; Giochi non toccato. **Non vanno**: `.xlsx` con doppio clic; **dopo un aggiornamento dell'app o «Ripara» Office non si apre più** (file identici; correzione in prova, `517c81d`); togliendo Word l'app non avvisa che se ne vanno anche gli altri; la rimozione è ferma su una finestra di Microsoft. **Outlook** (run `52783697281`): icona trovata, chiede di configurare l'account, con un profilo vuoto la finestra principale è disegnata; calendario, contatti, messaggio nuovo e posta non ancora. Icone in `/Applications/Programmi Windows`: in prova, restano rossi i casi con cartella non scrivibile (run `52786312935`) **31/12:** app con le icone in Applicazioni e `517c81d`: prove con i programmi finti tutte verdi (run `52804474931`: base, robusta, aggiorna con «posti», office). Office vero: le run `52950010969` e `52949868452` sono rosse per un errore della prova (lo spazio finto era sopra la soglia nuova di 8 GB, quindi `setup.exe` partiva davvero e bloccava il secondo installatore), non dell'app né del motore; corretto in `11eb50c`. La run `52951745140` è solo una prova generale con programmi finti (i suoi NO sulle finestre non disegnate sono attesi), **non** Office vero. Il giro di Office vero si fa sull'app della run `52957972090`; Outlook `52951745032` in corso | ramo `prova/programmi-windows` | in lavorazione |
| 30/12 | D (agente) | **Steam per Windows dentro l'app «Programmi Windows»** (sì del proprietario in chat con D, solo sui Mac di prova; nessun account, nessun gioco, nessun file di Steam negli artifact). Run `52785129043` (macOS 15 Intel, Mac senza scheda grafica vera): SteamSetup.exe si installa in «Giochi» in 36-60 s, l'app capisce la fine, icona vera, Steam si aggiorna (1,8 GB) e «Chiudi tutto» lo chiude. **Così com'è resta sulla pagina di caricamento; con la grafica di steamwebhelper spenta la pagina di accesso è disegnata dopo 91 s**, ancora giusta dopo 42 s, e con la X Steam si chiude. Da capire se serve anche su un PC con scheda vera, e il rimedio da mettere nell'app: run `52804898978` in coda **31/12, prima del rimedio non affidabile** (corregge le righe di prima): si installa, icona e «Chiudi tutto» vanno, ma la pagina di accesso arriva solo qualche volta. Con l'app com'è 0 avvii su 6; con l'accelerazione delle pagine spenta 15 su 18 contando le varianti, ma nell'uso intero 2 riaperture su 4, e una volta il primo avvio è rimasto fermo dopo l'aggiornamento (run `52804898978` verde solo su varianti, `52950766134` rossa). Il processo grafico di Steam fallisce e riparte da 8 a oltre 100 volte: il suo disegno software chiede `VK_KHR_surface` e il Vulkan del nostro Wine non lo dà. **Rimedio trovato** (run `52963476137`): `vulkan-1` di Steam solo per `steamwebhelper.exe`, con l'accelerazione delle pagine spenta: pagina di accesso in 4 aperture su 4, in 14-19 s (senza 49-174 s), processo grafico avviato una volta sola. Messo nell'app in `d1832281`; **uso intero verde, run `52972207271`: pagina di accesso in 16 avvii su 16** (prima volta 135 s con l'aggiornamento, riaperture 14-23 s, X e «Chiudi tutto» in 4-5 s). Sui Mac di GitHub, senza scheda vera e fino alla pagina di accesso: negozio, scaricamenti e giochi non provati. **Difetto generale del motore, da correggere dopo la 1.14**: MoltenVK è nell'app, ma il caricatore Vulkan di Wine non trova la sua scheda (la cerca in `lib/wine/x86_64-unix/vulkan/icd.d`, sta in `share/vulkan/icd.d`) e manca la modifica 11538 di Wine: i programmi che usano Vulkan non vanno. **Entra nel candidato per la 1.14** (`1e40b95`, `6b3681d2`, `638a6a68`, `d1832281`) se la prova completa dopo l'unione è verde; altrimenti resta fuori | ramo `prova/steam-app` | in lavorazione |
| 30/12 | D (agente) | **Motore unico con la correzione di LibreOffice: pronto, è quello da usare.** `prova/f37b` unito in `prova/wine-unito` (`4146096`, prove `268c2d9`). **Artifact `wine-unito` della run `52749995713`** (52.521.658 byte, sha256 `37c052f2…6a87c`, scade il 28/02/2027). Cambiano solo ntdll, ucrtbase, msvcrt e msvcr80-120 a 64 bit. LibreOffice: PDF 2 su 2, Writer aperto, 0 cadute (motore di prima: 0 su 2). Giochi con programmi di prova, finestre, ridisegno, d2d1, serie Office con programmi nostri e Linux verdi; velocità uguale al motore di prima su due Mac (60 misure). Aggiornamento sopra cinque motori verde (run `52752776884`). Non provati con questo motore: Office vero, macOS 27, PC vero, giochi veri. L'unione dell'app la fa F39 | ramo `prova/wine-unito` | **finito** |
| 30/12 | F (decisione del proprietario, in chat) | **Licenze per le prove, sì generale del proprietario**: per le prove delle sessioni F sulle macchine di GitHub gli agenti possono usare `licenze_apple=AGREE` (come prima) e `licenze_microsoft=AGREE` per i componenti gratuiti di Microsoft (Visual C++, .NET, DirectX, caratteri, MSXML, VB6), scaricati dai server di Microsoft solo dentro la prova e mai salvati in artifact, repository o release. Non vale per software a pagamento (Office ecc.: niente licenza accettata al posto del proprietario), né per tag, release, unioni su `main`/`prossima-versione` o altre azioni fuori dalle prove: per quelle serve ancora un sì esplicito | — | in vigore |
| 29/12 21:50 | A46 (agente di A) | **UHD 630 dei PC fissi di F31 verso la 1.13**: ramo `prova/a46-uhd630` da `prova/f31-uhd630` `30aae63` (sopra `prossima-versione` `b042a6b`), controllo del diff (niente simulatore, niente dati di PC veri, niente file di Apple), novità e limitazioni della 1.13 IT/EN, test, build-iso e prova-metal-live. `prossima-versione` **non** si tocca: il programma della 1.13 è completo e la chiavetta definitiva `52591911176` è fatta da `dd3bf84`; decide C se unire | ramo `prova/a46-uhd630` | **finito**, `prossima-versione` **non avanzata** (resta `b042a6b`): programma della 1.13 chiuso da C e chiavetta definitiva `52591911176` fatta da `dd3bf84`; in più `prova-metal-live` è rossa, ma lo è uguale su `b042a6b`. Ramo `prova/a46-uhd630` `8599c08` = `prova/f31-uhd630` `30aae63` (avanti veloce su `b042a6b`) + `cc5bb1d` (novità e limitazioni 1.13 IT/EN) + `8599c08` (testo della guida sull'adattatore). Vedi la riga «Per C» |
| 29/12 22:20 | A46 → **Per C** | **UHD 630 dei PC fissi Coffee Lake pronta da unire nella 1.13, se e quando decidi tu.** Ramo `prova/a46-uhd630` `8599c08`, avanti veloce su `prossima-versione` `b042a6b` (nessun conflitto: basta `git merge --ff-only origin/prova/a46-uhd630`, se nel frattempo `prossima-versione` non è andata avanti). Dentro: i 5 commit «chiavetta e live» di F30/F31 (`d2e4e21` voce `UHD630-fisso` di HMLGraficaIntel per 3E92/3E98/3E91; `e9c0a05` CFL_DESKTOP con piattaforma `3e9b0007`, PLATFORM_MB 58, avviso della guida sulle HDMI native, corredo `cfl|3e9b0007|no|` e `cfl|3e9b0007|no||1|ioaudiohda`; `22ee10f` METAL_TESTED 3e92; `2c54711`; `30aae63` test), più `cc5bb1d`: novità della 1.13 IT/EN (UHD 630 dei fissi, es. HP EliteDesk 800 G4 Mini, Metal nel simulatore sulla 3E92, monitor su DisplayPort) e limitazioni IT/EN (solo simulatore, mai un PC vero, HDMI native spente, monitor HDMI con adattatore a rischio, DVMT 64 MB), e `come-usare`/`how-to-use` non dicono più che l'adattatore va bene; `8599c08` (tocca `guide.py`, si può togliere da solo): la guida dice «un monitor HDMI con un adattatore da DisplayPort a HDMI è a rischio» invece di «va bene anche un adattatore attivo» (F: nel simulatore l'EDID HDMI con YCbCr ferma WindowServer su DisplayPort). Diff controllato: niente simulatore (`tools/simulatore-igpu`, `prova-igpu-macos.yml`, `test_simulatore_*`), nessun dato di PC veri, nessun file di Apple o binario. Test in locale con textual: 1096, un solo errore `test_hmlassist…test_killed_from_outside_keeps_the_reason`, uguale su `b042a6b` (1081 test, stesso unico errore). Run: build-iso `52611754872` **verde** (test CI verdi, ISO 608,4 MB); prova-metal-live `52611758234` **rossa** al passo «corredo» (`corredo-attesa`: `mcopy: File "::/anathema/xkc.bin" not found`, poi il controllo dei 24 caricatori), **uguale su `prossima-versione` `b042a6b`** (`52612836930`): la prova finta del corredo non conosce ancora l'attesa della grafica della 1.13; nel ramo i caricatori fatti sono 26 contro 24 (i due nuovi della UHD 630). Da sistemare la prova (`tools/ricerca-igpu/prova-metal-live/prova.sh`: `xkc.bin` nel disco finto e conteggio 26 col ramo) prima di contarla verde. Se lo unisci: la chiavetta definitiva va rifatta (il corredo ha in più i caricatori della UHD 630 da fisso). Nessuna chiavetta-completa lanciata da A46. Mai provato su un PC vero | `prova/a46-uhd630` `8599c08` | da decidere (C) |
| 29/12 | F (decisione del proprietario) | **La UHD 630 dei PC fissi NON entra nella 1.13, va nella versione dopo (1.14)**: la 1.13 resta chiusa com'è (chiavetta definitiva `52591911176`). `prova/a46-uhd630` `8599c08` è nella lista delle cose da aggiungere alla 1.14, insieme alla correzione della prova finta `prova-metal-live` (non conosce l'attesa della grafica della 1.13: rossa anche su `b042a6b`) | — | da aggiungere alla 1.14 |
| 28/12 | A45 (agente di A) | **NUC8i7 «BE» di F29 nella chiavetta e nella prossima versione**: ramo `prova/a45-nuc-be` da `prova/f29-nuc` `8195c60` (avanti veloce su `prossima-versione` `444566b`), controllo del diff, correzione del test saltuario `test_hmlsoloefi`, novità e limitazioni della 1.12, test, build-iso, prova-metal-live e chiavetta-completa; se tutto è verde `prossima-versione` va avanti veloce | ramo `prova/a45-nuc-be` `021ea89` | **finito** (28/12): `prossima-versione` avanti veloce `444566b` → `021ea89` (`main` non toccato). Diff controllato: solo i 5 commit «chiavetta e live» di F29, niente simulatore (`tools/simulatore-igpu`, `prova-igpu-macos.yml`, `test_simulatore_*`), nessun dato di PC veri, nessun file binario: il firmware della 9560 lo scarica il passo 70 di Anathema con le impronte fissate (`fetch_firmware.py`), mai nel repository. In più: `aa92cbb` (`test_reads_only` di solo EFI guarda argomenti interi e le opzioni di `-o`, non più «rw» dentro i nomi temporanei casuali; 30 giri su 30 OK), `3f8c879` (test: il NUC8i7 BE finto con 3ea9, I219-V 15be, 9560 9df0 e ALC233 sceglie `cfl||no||anawifi|ioaudiohda`, con la Wi-Fi spenta nel BIOS `cfl||no||1|ioaudiohda`, con meno di 64 MB riservati nessun driver), `021ea89` (novità 1.12 IT/EN: NUC8 con UHD 620, Wi-Fi 9560 con il driver di Anathema, ALC233 spostato dalla 1.11; limitazioni: NUC8 BE solo simulatore, `anawifi` senza adattatori USB, 54 Mb/s, solo WPA2/aperte, DVMT almeno 64 MB; guida d'uso IT/EN con la scelta `anawifi`). Test 815 OK (22 saltati), anche in CI. Run: build-iso `52223126559` (ISO 1.12, 608,1 MB), prova-metal-live `52223129070`, chiavetta-completa `52224618671` (ISO della build, driver Intel, AGREE: 30 caricatori; la guida trova senza Internet `skl|59120000|BCD||re|ioaudiohda`, `skl|59120000|CD||re|`, `cfl||no||1|ioaudiohda`, `skl|59120000|CD||re|ioaudiohda`, `cfl||no||anawifi|ioaudiohda` e il Latitude `skl|59160000|no|19,9|wifi|ioaudiohda`; «Wi-Fi di Anathema nella collezione, con il firmware della 9560»; collaudo riuscito con disco intero e rete Wi-Fi finta; artifact `PERSONALE-cifrato-chiavetta-completa` 13,0 GB fino al 28/03/2027), prova-memoria-kbl `52235404087` (dal push di `prossima-versione`), tutte riuscite. Il NUC8i7 BE vero userà `cfl||no||anawifi|ioaudiohda` (rete Intel più Wi-Fi di Anathema). Fuori: itlwm per la 9560 (F27b), simulatore. Mai provato su un NUC vero |
| 28/12 | C (rilascio) | **Chiavetta completa 1.12 nel Google Drive del proprietario, senza passare dal suo PC**: copia `52224618671` (021ea89), `hackmate-live-macos27.7z`, 13.015.636.978 byte, sha256 `d96e80101da8219eca795ae221f41daf08fbc9b92ae40ab11ea1f8b53b9872f9`. Workflow `copia-su-drive` con le voci nuove `chiavetta-completa`, `cartella_esistente`, `nome_file` e `pezzi_mb` | `prossima-versione` `1cd2866` (solo il workflow) | **Fatto**: run `52279123150` riuscita, 13 pezzi uguali all'originale; uniti dal proprietario con Google Colab (impronta controllata prima di salvare), file unico in Drive con la misura giusta. Non riuscite: `52273003737`, `52273274919`, `52273503768` (cartella) e `52273708024` (file intero: Google risponde 429 ogni 3-4 GB, quindi servono i pezzi). **Attenzione**: `RCLONE_DRIVE_TOKEN` appartiene a un account con poco spazio, diverso da quello delle chiavette; per scrivere direttamente in quello giusto il workflow usa `RCLONE_DRIVE_TOKEN_PC`, **non ancora creato** |
| 28/12 | C (con agenti) | **Voce «Aggiorna Anathema» nella chiavetta, per la versione dopo la 1.13** (deciso dal proprietario). Livello 1: cambia solo la partizione EFI (caricatore, collezione con i driver, impostazioni), con copia prima, prova per un solo avvio e ritorno alla versione di prima; il volume M27 non si scrive. Da provare per primo: se caricatore e collezione 0.1.5 partono su un volume costruito con `d7a1104` (lista di fiducia, cache). La 1.13 lascia sulla EFI il registro di ciò che ha installato. Il livello 2 (programmi di macOS) è da studiare | `prova/aggiorna-anathema` | in corso |
| 28/12 | C (con agenti) | **Prossima versione 1.13: Anathema nuova e assistenza più sicura.** Decisione del proprietario: nella ISO va l'ultima Anathema (0.1.5 `070cf06`) al posto di `d7a1104`, e la 1.13 **aspetta tutti i pezzi** (29/12); la voce «Aggiorna Anathema» va invece nella versione dopo. Già in `prossima-versione` (`5e7e82d`): conferme dell'assistenza legate al testo mostrato; la 1.11 pubblica ha quasi sicuramente quel difetto. **Unione di prova `prova/unione-1.13`** (`dd3bf84`, programma completo: non si tocca più). ISO `52585150776` verde. **Unita in `prossima-versione` (`b042a6b`). Chiavetta definitiva `52591911176` pronta**; nel simulatore verdi le cinque prove su di lei: normale `52611043126`, `chiavetta-letta` `52611039911` (31 caricatori su 31), `riserva` `52611061233`, `riserva-anawifi` `52611170098`, `metal` `52611101930`. File consegnato al proprietario, sha256 controllata (30/12). Restano la release (link dato, la pubblica lui) e la prova su un PC vero. Test completi `52580959078` e assistenza con macOS in italiano `52578343737` verdi. **Copia di macOS 27 con la 0.1.5: `52402174656` verde.** Con quella copia, nel simulatore, verdi: accesso con la password proposta `52452268628` e scelta `52447898284`; 4 processori `52450780980` e cambio dei processori con Safari `52450154515`; chiavette FAT32, exFAT, HFS+ `52455443432`; porte USB con la patch 07 `52453848515`, `52447931756`, `52447844886`; disco della 1.12 `52447872420`; i `.dmg` si aprono (`52453455049`, rossa solo per i nostri file di prova). A schermo bloccato macOS espelle le chiavette nuove: è una regola di Apple (`52456627222`, `52463174542`), scritta nella guida. **Chiavetta completa di prova:** `52450831860` rossa (mancava mtools) e `52465445570` rossa (la 0.1.5 cerca `firmware.json` del Wi-Fi Intel nel posto sbagliato), corrette tutte e due (`52475095485`, `52473653318`, `52476791575` verdi, ISO `52474658961`). **`52485574621` VERDE** (29/12): 30 programmi di avvio su 30, driver Intel, pezzi di Metal, Wi-Fi Intel compreso; contiene la vecchia assistenza, non va data a nessuno. Sulla chiavetta, nel simulatore, **tutte verdi**: normale con 1 e 4 processori `52517955443`, `chiavetta-letta` `52517867880`, `riserva` `52517913655`, `riserva-anawifi` `52526398336`, `metal` `52526381721` (il WebGL di Safari non ha dato esito: si ripete). Il proprietario ha accettato le licenze Apple il 29/12 per tutte le `chiavetta-completa` della 1.13 fino alla definitiva, lanciate solo dalla sessione C. **Assistenza dentro macOS** (`prova/assistenza-macos` `5461d1c`): clic veri sentiti, «Accetta» funziona, verde su Linux e Mac veri 15 e 26 (`52487040883`); revisore di sicurezza: sì, nessun bloccante. I suoi punti sono chiusi in `9bee503` (il sì vale solo con un clic vero o con Spazio, mai con il «premi» dell'accessibilità): Linux, Mac 15 e 26 verdi (`52522646420`), secondo sì del revisore. macOS 27 nel simulatore verde, tutti gli esiti obbligatori (`52546648024`, `9a385e1`: stesso programma di `9bee503`). **Unita.** Non provata su un PC vero né col portalino vero. **Italiano di base** (deciso il 29/12, nella 1.13): lingua e tastiera italiane in macOS 27 appena installato, con ABC di riserva; inglese solo per chi lo sceglie nella guida. Verde e **unito** (`ef889e5`): `52538652394` parte `accesso-italiano`, `52541803643`, `52541778586`, test `52548069381`. **Cestino che non si svuota** (difetto di Anathema, visto sul PC con HD 530): il Finder butta i file in `/System/Volumes/Data/.Trashes` (volume finto AnxData) e li cerca in `/.Trashes`; a volte invece elimina subito i file. Rimedio nel programma (`nel-disco/cestino`: un servizio di root collega `/System/Volumes/Data/.Trashes` a `/.Trashes`, non cancella niente): funziona dal primo avvio, ogni utente vede solo il suo (verdi `52592176069` e `52592196739`, lo spazio torna). «Ripristina» dopo un riavvio non va, nemmeno per la chiavetta. Sui dischi già fatti con la 1.12 la prova non è ancora valida: non darlo a nessuno. **Attesa di 10 s della grafica accorciata: ACCESA nella 1.13**, deciso dal proprietario il 29/12 («Accendila comunque») dopo aver visto i numeri qui sotto; si spegne con `ACCESA = False` in `attesa_grafica.py`. Prova `attesa-lunga` sulla 1.12 (un'ora, niente di Apple): **nessun panic né riavvio** in tutte e quattro (`52486059998` e `52486002559` a 1 processore, con e senza correzione; `52486220330` e `52486261097` a 4). A 1 processore: 0 blocchi con la correzione, molti senza. **A 4 processori lo schermo finto smette di aggiornarsi con e senza correzione**, quindi lì non dimostra niente; causa non trovata, forse il simulatore. Un `JetsamEvent` solo nella corretta a 4 processori: da spiegare. Con la 0.1.5 a 4 processori, corretta (`52519160123`): un'ora senza panic, riavvii, attese da 10 s né `JetsamEvent`, ma lo schermo finto si ferma da circa 11 minuti; la run è verde e **non va contata come buona**. Con i byte di Apple (`52519146542`) si ferma anche lì, ma più tardi: immagini nuove prima del fermo 2339 e 2833 con la correzione, 9469 e 23286 senza (due prove per tipo: indizio, non dimostrazione); senza correzione 37 attese da 10 s sotto carico, con 0. A 1 processore, corretta (`52519129804`), un'ora con lo schermo sempre vivo. Otto run a 4 processori: ferme 3 su 4 con la correzione e 2 su 4 (più una dubbia) senza, nessuna differenza chiara; la correzione resta accesa. Rimedio che ha sempre retto: un processore. In F9 una voce per spegnerla e riaccenderla (verde, `52559739028`). Visto una volta un panic in `AppleIntelKBLGraphics` + 88716 da `WebKit.GPU`, senza correzione, a 2 processori (`52535535800`): in studio. run di conferma a 4 processori in partenza: non bloccano la 1.13. Dopo: ISO e chiavetta definitive, simulatore, Drive | `prova/unione-1.13` (da `prova/anathema-015`, `prova/attesa-grafica`, `prova/nuc-porte-sim`, `prova/assistenza-macos`) | in corso |
| 29/12 | C e sessione del NUC | **PC veri con macOS 27 della 1.12 (`d7a1104`): che cosa è aperto.** **Fisso Z270 con HD 530:** blocchi dello schermo di 10 s spariti con l'attesa accorciata, messa solo lì (il file di prima è conservato); poi un riavvio da solo dopo un video e una prova di velocità della rete, **causa sconosciuta**. Letto il 29/12, sola lettura: riavvio di colpo alle 02:20, nessun rapporto di panic, della GPU o di memoria; `kernel-prev.log` perso per i riavvii successivi. Con la correzione 0 attese da 10 s, contro 15 in 34 minuti prima. La correzione non compare da nessuna parte, ma il registro non basta a escluderla. La stessa prova (video e rete), rifatta e registrata: 41 minuti senza riavvii; alle 15:24 si è riavviato collegando il secondo monitor a PC acceso, guasto che c'era già con Tahoe. Tastiera Italian-Pro aggiunta alle 14:57 con il sì del proprietario, tasti da provare. Due monitor insieme (HDMI e DVI): l'HDMI sfarfalla e il DVI resta nero, causa non nota; per ora solo HDMI. Cestino: causa trovata, vedi la riga della 1.13. Una chiavetta è vista ma non si apre da sola (a mano sì): non è l'espulsione a schermo bloccato, perché lì il disco restava; causa non trovata. I `.dmg` non si aprivano: nel simulatore con la 0.1.5 sì, serve reinstallare. **NUC8 con UHD 620:** una chiavetta non si apre in nessuna presa; da provare tolta e rimessa a schermo sbloccato, senza riavviare e senza «Inizializza», poi `diskutil list external` | note della sessione del NUC, `prova/nuc-porte-sim` | in corso **Chiavetta già inserita all'accensione:** nel simulatore una FAT32 non si è aperta 2 volte su 50 (`52568255777`), causa non nota, non è il guasto del PC con HD 530; nelle limitazioni. |
| 28/12 | C e sessione del NUC | **NUC8i7BE vero (i7-8560U, UHD 620 8086:3EA9), macOS 27.3 con i driver della 1.12.** La prima installazione era senza driver perché la guida non avvisava (corretto su `prova/c1-b85-m27`). Con i driver: Metal attivo (3.555 lavori, 0 errori in `HMLMetal.log`). Con `cpus=1` molto lento e WindowServer uscito per SIGSEGV dopo 620 s; **con tutti i processori parte e lo schermo regge oltre 15 minuti** (riferito dal proprietario). **Rete col cavo (I219-V) e audio (ALC233/235) funzionano.** Aperti: Wi-Fi mai provato, una chiavetta USB in formato Mac non letta (causa non nota). **Decisioni per la prossima versione (1.13):** avviso se mancano Metal, audio o rete; tutti i processori dal primo avvio con avviso e ritorno a uno da F9; assistenza a distanza anche dal macOS installato (`prova/assistenza-macos`) | `prova/c1-b85-m27`, `prova/assistenza-macos` | in corso |
| 28/12 | C (rilascio) | **Copia in Drive in un file solo, senza pezzi né Colab**: `tools/carica-drive.py` (la sessione di caricamento riprende dal punto in cui Google la interrompe, sha256 confrontata alla fine), usato da `copia-su-drive` con `chiavetta-completa` e `pezzi_mb` vuoto | `prossima-versione` `6c0ee23`, `90ae987` | 17 test con un finto Google verdi; **non ancora provato con quello vero**: manca `RCLONE_DRIVE_TOKEN_PC` (oggi Google rifiuta nuovi accessi a rclone, limite di frequenza). Run `52313463789` fermata prima di scaricare, niente scritto |
| 28/12 | C (con 6 agenti) | **PC B85: i7-4770 (Haswell), MEDION B85M-E45 (MS-7817), RX 570 1002:67DF 1043:0519, RTL8111, ALC887; ci gira già Tahoe con OpenCore.** Obiettivo del proprietario: macOS 27 **con Anathema**, prima la scrivania poi Metal. **C1 avvio** (chiavetta 1.12 + correzioni, run `52323740236`): scrivania SÌ con 1 e con 4 processori, rete Realtek (AnathemaRE 1.0.1), audio, Safari e TextEdit; il disco finto con OpenCore cambiava solo per `NvVars` del firmware OVMF, anche senza macOS (run `52333621870`); revisione indipendente fatta, correzioni alla guida in corso (caricatore di un altro PC, grafica Intel non in elenco, installazione senza driver trovata sul NUC8 vero). **C2** strada OpenCore: solo riserva, nessun codice. **C3/C5 RX 570**: `initCail: 0` non era il punto del fermo; mancavano alla scheda finta CONFIG_APER_SIZE (`7a9b18d`, run `52324911302`) e gli orologi UVD/VCE (`acae47d`, run `52331378964`): ora EDID letto, framebuffer agganciati e **acceleratore registrato**, poi, tolti due panic dovuti alla ROM inventata (PowerTune, ventola), **muro attuale** (run `52345316394`): `PPLIB: Failed initialization` e panic `IOAccelDisplayMachine::display_mode_did_change … returns false` quando WindowServer apre lo schermo; motori mai programmati. **29/12, dati veri letti dal suo macOS 26.7.5** (file privato, non nel repository): la scheda va con i driver di serie, senza WhateverGreen (AMD9500Controller, framebuffer generico, X4000 Ellesmere, HWServices Polaris, Metal Bronze), 6 uscite con i loro tipi e nessun blocco della GPU nei messaggi di avvio. **29/12, VBIOS vera ricevuta** (privata, mai nel repository; per il simulatore sta nel segreto `ROM_RX570`, con il permesso del proprietario; da cancellare a lavoro finito). Nella ROM inventata erano sbagliati orologi, livelli PowerPlay (8 della GPU, 3 della memoria), tensioni e uscite (5 connettori, monitor sulla seconda HDMI), e mancavano i comandi ATOM. **C7** (`prova/c7-rx570-rom`), scheda `570-vera`, run `52523762160`: con la ROM vera PowerPlay si avvia, nessun panic in 12 minuti, acceleratore registrato in 8,4 s, monitor letto; poi, corretta la scheda finta, i kext AMD accendono CRTC e uscita HDMI a 1920x1080 senza panic (`52532989914`, `52539787672`), immagine nera: manca il driver Metal di Polaris. Con i pezzi Metal, corretta la scheda finta: riconosciuta, 0 blocchi, copie e riempimenti giusti (`52596940401`); immagine nera, il simulatore non esegue gli shader. Ritorno da solo alla versione sicura dopo panic e attesa infinita (`52559479701`), blocco totale con reset e corrente tolta (`52607778576`): in un blocco totale serve il tasto reset. Disco USB separato per il PC **pronto e consegnato al proprietario**, collaudo della collezione stabile verde, mai provato sul PC vero: `chiavetta-rx570-b85` `52772445669` (`6369263`; la prima, `52749279563`, rossa solo per lo spazio della EFI letto male; licenza Apple accettata dal proprietario il 30/12 per questo disco). Crash di AirPlayUIAgent (`52618990300`, `52619012665`): raro, solo allo spegnimento, anche senza i pezzi Metal (1 su 23 senza, 1 su 32 con). `prova-rx570.sh` provato nel simulatore (`52655844420`, 14 controlli su 14): prova la scheda per un avvio, dopo 20 minuti torna da solo alla versione sicura. Nessun kext nostro finora. Con i kext AMD lo schermo semplice non c'è: vanno usati solo con la prova «una volta sola» (`xkc-try.bin`). **C4 Metal**: tre correzioni di HacktinMac (MIT) applicate al driver Bronze vero, caricato da macOS 27.3 con l'adattatore chiesto dal driver (run `52324745440`), senza scheda: Metal che disegna NON provato. **C6 scheda madre**: nessun blocco ACPI; riga di `usbmap.txt` per le porte `SSP` di MS-7817 (`c496e91`), letta dal caricatore vero. **C7 tiene `hml-amd.c`, C1 l'avvio, C4 la prova Metal con la scheda** | `prova/c1-b85-m27`, `prova/c3-rx570`, `prova/c4-polaris-metal`, `prova/c5-rx570-acc`, `prova/c6-b85-acpi`, `prova/c7-rx570-rom` | in corso |
| 30/12 | F → **Per C** (proposta del proprietario, in chat) | **Disco USB del PC B85 con la RX 570 (`694f145`, `chiavetta-rx570-b85.yml`): partire già con i driver AMD al primo avvio, di base, con un'opzione per non farlo.** Sempre nel modo «una volta sola»: `xkc-try.bin` messo già dalla costruzione nella partizione EFI, così se va male il riavvio dopo torna da solo alla collezione stabile e salva i registri. Opzione per non farlo: un input del workflow (`amd_primo_avvio=si/no`, predefinito `si`) e/o un file da togliere o rinominare sulla partizione EFI (es. `senza-amd`). `PER-CHI-STA-AL-PC.md` da aggiornare: primo avvio = prova AMD (25 minuti senza toccare, foto), poi avvio normale per i registri; la strada con `prova-rx570.sh` dal Terminale resta per ripetere la prova. Il proprietario ha dato l'AGREE generale per le licenze nelle prove (riga del 30/12 più in alto): C può costruire il disco senza aspettarlo, il PC è lontano | — | per C |
| 31/12 | F → **Per C** (dal proprietario, registri dal PC) | **Disco RX 570 del PC B85, prima prova vera dei driver AMD (31/12, `chiavetta-rx570-b85` `52772445669`): schermo nero, ma macOS è rimasto vivo per tutti i 20 minuti.** Monitor in HDMI diretto alla RX 570, GTX staccata. Registri `report.txt` e `kernel-prev.log` della partizione EFI (privati, non nel repository): fine per il panic voluto `anathema watchdog: \anathema\xwatchdog ran out` dopo circa 1200 s, nessun altro panic; il registro del kernel parte da 54 s (l'inizio con il caricamento dei driver AMD è perso). Durante la prova WindowServer, loginwindow, rete (en0), Spotlight e servizi lavorano normalmente. **A 67 s `PMRD: Clamshell enabled`: macOS crede di non avere nessuno schermo collegato.** A 1123 s, quando chi sta al PC sposta il cavo HDMI: `Clamshell disabled`, `kPEDisableScreen`, a 1125 s `child display0 published` e `AppleDisplay` sotto `pci-bridge@1/display@0`, `kPEEnableScreen`, `IOAccelDisplayPipe::display_change_handler` e due volte `WARNING: Setting ACCELERATOR RENDER WSAA state without flip`. Quindi acceleratore e framebuffer AMD funzionano, e il monitor viene trovato solo dopo averlo ricollegato: all'avvio l'uscita HDMI dove sta il monitor non risulta collegata (uscite della ROM vera o riconoscimento dell'HDMI all'accensione). Se l'immagine sia comparsa dopo il ricollegamento non è ancora noto: il riavvio voluto è arrivato circa 75 s dopo. **Aggiornamento:** chi sta al PC dice che anche dopo il ricollegamento **non è comparsa nessuna immagine**, e il monitor era sempre in HDMI. Restano due ipotesi: segnale mandato a un'altra uscita (abbinamento delle uscite della ROM vera, DDC sulla presa giusta ma trasmettitore sbagliato) oppure scrivania non disegnata (composizione Metal di Polaris, come lo schermo nero nel simulatore). **Proposta per C:** nella prova «una volta sola», uno script che dopo circa 3 minuti salva da solo nella EFI `screencapture`, `ioreg` delle uscite AMD (AMDFramebuffer, connettori, `display0`), `system_profiler SPDisplaysDataType` e `log show` del kernel da 0 s (il kernel-prev.log perde l'inizio); in alternativa la stessa prova con la composizione senza Metal per separare le due ipotesi. Chiesti a chi sta al PC: foto delle uscite della scheda e se ha un cavo DisplayPort. Non rifare la prova così com'è. **Il proprietario chiede di forzare l'HDMI.** Fatti: con Tahoe sullo stesso PC la scheda va in HDMI con i driver di serie e senza WhateverGreen (dati del 29/12), quindi scheda e VBIOS vanno bene con i driver Apple; sotto macOS 27 gli stessi driver trovano il monitor via DDC solo dopo il ricollegamento e l'immagine non arriva. Nelle discussioni Hackintosh su RX 570/580 lo schermo nero in HDMI viene quasi sempre dal connettore della tabella del framebuffer segnato DP invece che HDMI, o da una VBIOS che i driver non leggono (proprietà `connector-priority`, patch dei connettori, VBIOS dell'ASUS). **Da provare, in ordine:** 1) dare ai driver la VBIOS vera come proprietà `ATY,bin_image` (sotto Tahoe la prende dalla ROM della scheda; sotto Anathema forse no: allora i connettori sono quelli generici); 2) patch dei connettori del framebuffer AMD con il tipo HDMI (0x800) e trasmettitore/codificatore presi dalla ROM vera (C7: 5 connettori, monitor sulla seconda HDMI); 3) `connector-priority` con la presa HDMI per prima. Ogni prova sempre «una volta sola» con il salvataggio automatico di cattura dello schermo e `ioreg` delle uscite | — | per C |
| 31/12 | F → **Per C** (chiesto dal proprietario) | **Disco RX 570 del PC B85: script per rendere fissi i driver AMD dopo la prova**, dato al proprietario da girare a chi sta al PC (file `RX570-rendi-fissa.command`, doppio clic dalla Scrivania; non nel repository). Chiede la password, poi F = copia `xkc.bin` in `xkc-stabile.bin` e mette `rx570/xkc-amd.bin` (impronta controllata) come `\anathema\xkc.bin`, solo se la prova è stata fatta con gli stessi driver (`xkc-tried.bin` uguale); T = rimette `xkc-stabile.bin`. Copia accanto, controllo, cambio di nome. Provato solo su Linux con file finti, non nel simulatore né sul PC. Con i driver fissi non c'è ritorno automatico se macOS non parte più: si rimette `xkc-stabile.bin` come `xkc.bin` da un altro computer o dalla chiavetta. Se C fa i comandi `fissa`/`torna` in `prova-rx570.sh`, questo script non serve più | — | per C |
| 2/1 | F → **Per C e D** (chiesto dal proprietario: chi ha più tempo libero) | **Riprendere «Aggiorna Anathema» dalla chiavetta, con anche il livello 2, per aggiornare senza reinstallare.** Il ramo `prova/aggiorna-anathema` (C, riga del 28/12) è fermo dal 29/12 a `6f92bace`, non unito: non c'è né nella 1.14 né nella 1.14.1. Serve per chi ha installato con una chiavetta vecchia. Esempio: il PC con HD 530 è alla 1.12 (Anathema `d7a1104`) e per avere le correzioni della 0.1.5 oggi deve reinstallare (dati da salvare prima). Cosa manca sulla 1.12, in base a quello che abbiamo visto: (1) Google Chrome mostra l'icona ma nessuna finestra: secondo Anathema i processi GPU e rete di Chrome, VS Code, Signal ed Electron cadono con SIGTRAP, codice 5 (#346). La correzione (`6da3873a`, `2461f7d1`, `ac5e90fa`, in `070cf06`, non in `d7a1104`) toglie fix273m dalla cache dyld (libsystem_sandbox e libsecinit come le ha scritte Apple) e vuole AnathemaSandbox.kext. Quindi tocca la collezione (livello 1) e anche la cache sul volume di macOS (livello 2): con il solo livello 1 non si corregge, e i due pezzi vanno aggiornati insieme. Verifica in corso nel simulatore: F45h. (2) siriactionsd spento (`2763bc1a`): i controlli DisplayControls, ScreenshotControls e WindowManagerControlsExtension cadono e mancano i Comandi rapidi (F45g). Su `d7a1104` riaccenderlo non basta. **Proposta:** (a) finire il livello 1 (EFI: caricatore, collezione, impostazioni, con copia, prova per un avvio e ritorno) e provarlo nel simulatore su dischi 1.12 e 1.13; (b) studiare il livello 2 sul modello di `ripara-meteo` (F45f: da Linux, programmi presi dalla copia della chiavetta, lista di fiducia in `xkc.bin` rifatta con `trust-cache-embed`, copia del prima sulla chiavetta, `stato`/`ripristina`). Per la cache dyld vedere se si può sostituire intera con quella della copia nuova, insieme ai programmi tradotti che cambiano tra `d7a1104` e `070cf06`. I dati degli utenti restano. Attenzione all'UUID del volume: i caricatori di una copia nuova vanno solo con dischi installati da quella copia (F45f). Chi lo prende scriva la sua riga in «In lavorazione adesso» | `prova/aggiorna-anathema` | per C o D |
| 2/1 | F → **Per U (sessione «aggiorna»)** (chiesto dal proprietario) | **Richieste del proprietario per «Aggiorna Anathema», perché funzioni anche con le versioni future di Anathema.** (1) **Generica:** da qualunque versione installata (1.12 `d7a1104`, 1.13/1.14 `070cf06`, quelle dopo) a quella della chiavetta. Non una correzione solo 1.12 → 1.14. Si prende dalla copia della chiavetta tutta la parte di sistema della versione nuova (caricatore, collezione, cache dyld, programmi tradotti, lista di fiducia) e la si mette al posto di quella vecchia. Utenti, documenti e programmi installati restano. (2) **Controllo prima di scrivere:** legge quale versione è installata (registro che la 1.13 lascia sulla EFI, `corredo/anathema`, scheda del disco) e quale c'è sulla chiavetta. Se la combinazione non è sicura si ferma con un messaggio chiaro e dice di reinstallare. (3) **Non deve dipendere dal simulatore per ogni versione nuova.** Il proprietario vuole che sia accurata da sola, basandosi su README, PROGRESS.md, KNOWN-ISSUES e note di rilascio delle versioni nuove di Anathema su git (summythq/anathema: api.github.com per quel repo è chiuso dal proxy, `git fetch` funziona). Per esempio: una tabella, scritta nel repo e letta dallo strumento, con quello che ogni versione cambia nel disco (volumi nuovi come Preboot o il Data finto, runtime di m27aot che obbliga a ritradurre, patch della cache, kext obbligatori come AnathemaAMFI e AnathemaSandbox, UUID del volume legato ai caricatori). Si aggiorna leggendo quei documenti a ogni versione nuova. Su quella base lo strumento decide cosa scrivere e quando rifiutare. **Nota di F:** i documenti non coprono tutto (esempio: A14 di Meteo era in KNOWN-ISSUES, fix273m/Chrome solo in `cache273.md`). Quindi restano obbligatori la copia del prima sulla chiavetta, la prova per un solo avvio e il ritorno da solo se macOS non arriva alla scrivania, come in `ripara-meteo` (`stato`/`ripristina`). Il simulatore resta utile per provare lo strumento stesso, non come condizione per ogni versione | ramo `prova/aggiorna-anathema-2` | per U |
| 2/1 | F → **Per U (sessione «aggiorna»)** (precisazione del proprietario, vale più della riga sopra) | **«Aggiorna Anathema» deve funzionare online.** Dalla chiavetta (voce F9 o del menu), con la rete: (1) guarda su git se c'è una versione di Anathema più nuova di quella installata (tag `installer-v*` e release di summythq/anathema; `git ls-remote`/`git fetch`, perché api.github.com per quel repo può essere chiuso); (2) se c'è, la scarica sul PC e costruisce lì la copia di macOS con quella versione, come già fanno la chiavetta e l'installatore online di Anathema (#341: file di macOS 27.3 scaricati da Apple sul PC, traduzione di circa 1.070 programmi; misurato da loro circa 90 min, 18 GB, circa 3 GB di RAM). Nessun file Apple passa da noi; (3) applica le nostre patch di `patches/` con `git apply --check`: quelle che la versione nuova ha già (esempio: la 08 quando la #536 sarà unita) vanno saltate; se non si applica una patch necessaria (adattatore Metal, Meteo, attesa della grafica) si ferma e lo dice; (4) mette la parte di sistema nuova (partizione di avvio, cache dyld, programmi tradotti, lista di fiducia, kext obbligatori) al posto della vecchia, senza toccare utenti, documenti e programmi installati. Prima controlla spazio libero e rete e dice quanto ci vorrà. Restano obbligatori: copia del prima sulla chiavetta o sul disco, prova per un solo avvio, ritorno da solo se macOS non arriva alla scrivania, comandi `stato`/`ripristina` come `ripara-meteo`. Attenzione all'UUID del volume (i caricatori vanno con il volume della loro copia) e ai cambi di struttura del disco tra versioni (letti da README, PROGRESS.md, KNOWN-ISSUES, come nella riga sopra). Per scegliere solo versioni stabili: tag di installatore e non `main`, salvo scelta esplicita di chi sta al PC | ramo `prova/aggiorna-anathema-2` | per U |
| 2/1 | F → **Per U (sessione «aggiorna»)** (precisazione del proprietario) | **L'aggiornamento non deve cancellare niente di quello che c'è: aggiorna solo il sistema.** Restano com'erano: utenti e password, documenti, Scrivania, foto, programmi installati da chi sta al PC (in /Applications e in ~/Applications), le loro impostazioni e i dati (~/Library, /Library/Application Support, /Library/Preferences di terzi), Wi-Fi salvati, stampanti, lingua, impostazioni di macOS, le aggiunte di HackMate (/usr/local/hackmate, prefissi di Wine). In pratica: (1) un elenco chiuso dei percorsi di sistema che si possono sostituire (/System, /usr esclusa /usr/local, /bin, /sbin, /Library/Apple e le app di Apple tradotte, partizione di avvio, lista di fiducia), preso dalla copia e non «tutto tranne gli utenti». Se il volume di macOS di Anathema tiene sistema e dati insieme, conta ancora di più; (2) nessun file fuori da quell'elenco viene cancellato o sovrascritto, neanche se la versione nuova non lo ha più; (3) prima di scrivere mostra cosa cambia e quanto spazio serve; (4) nella prova dello strumento: un documento, un'app di terzi installata, un'impostazione cambiata, la password e una rete Wi-Fi devono esserci ancora uguali dopo l'aggiornamento e dopo `ripristina` | ramo `prova/aggiorna-anathema-2` | per U |
| 2/1 | F → **Per U (sessione «aggiorna»)** (precisazione del proprietario) | **L'aggiornamento deve tenere tutte le correzioni di HackMate, quelle della grafica e del video per prime.** Dopo l'aggiornamento devono esserci ancora, o essere rimesse nella versione adatta a quella nuova di Anathema: adattatore Metal Intel (`HMLMetalAdattatore`: Meteo F41d, filtro e allineamento F45d, texture) con le scelte di chi sta al PC in `/usr/local/hackmate/metal-texture` (per esempio `nofiltro`/`spento`); Metal acceso; driver grafico Intel scelto all'installazione (`driver_intel`, UHD 630, HD 530, NUC8/LSPCON, VBT); correzione dell'attesa della grafica nei caricatori; audio scelto (IOAudioHDA, spegnimento dell'audio HDMI del NUC se messo); Wi-Fi scelto (itlwm o quello di Anathema); argomenti di avvio e impostazioni della partizione di avvio messi da HackMate; kit già applicati (kit Intel, `ripara-meteo`, RX 570 del PC B85 se c'è). Come: (1) prima di scrivere legge cosa c'è (scheda del disco, registro sulla EFI, `ripara-meteo stato`, `ripara-intel-mac.sh stato`, sha degli adattatori noti) e lo scrive nel rapporto; (2) rimette le stesse scelte con i pezzi della versione nuova (le patch di `patches/<rev>/` della chiavetta, l'adattatore della chiavetta); (3) se una correzione non si può rimettere per la versione nuova, si ferma prima di scrivere e lo dice, non aggiorna «senza»; (4) nella prova dello strumento: stesso sha dell'adattatore o quello nuovo atteso, Metal attivo, Meteo e Suono senza cadute (come le parti `suono-*-ricerca` e `-da`), audio e Wi-Fi uguali a prima | ramo `prova/aggiorna-anathema-2` | per U |
| 30/12 | F → **Per C** (proposta del proprietario, in chat) | **Disco USB del PC B85: poter anche installare sull'SSD dopo la prova.** Se la prova va bene, chi è al PC riavvia dal disco USB e sceglie di installare macOS 27 su un disco interno, con la collezione che ha funzionato (stabile o con i driver AMD). Idea: il disco USB come una chiavetta completa (live 1.13 più partizione `HML-MACOS27` con lo stesso macOS e le due collezioni), con la voce della live «Installa su un disco» e la scelta «con i driver AMD» solo se la prova li ha visti funzionare (dai registri salvati). Attenzione da scrivere nella pagina per chi sta al PC: l'installazione cancella tutto il disco scelto (oggi macOS prende tutto il disco) e sull'SSD c'è il Tahoe con OpenCore del proprietario del PC: usare un altro disco o un SSD libero, oppure salvare prima. Precisazione del proprietario: se ha un altro disco libero lo sceglie e Tahoe resta intatto; nella pagina scrivere di attaccare per l'installazione solo il disco libero (quello di Tahoe resta staccato), almeno 37 GB, e che poi all'accensione si sceglie con F11 fra «macOS 27 (Anathema)» e OpenCore/Tahoe | — | per C |
| 30/12 | F → **Per C** (dal proprietario, in chat, tramite A) | **PC B85 (MS-7817, i7-4770): forse la RX 570 non c'è più.** Il proprietario dice che sul PC dell'amico adesso c'è una **GTX 1660** (`10de:2184`, sottosistema `1458:3FC8`, 6 GB; dal rapporto di Windows del 30/12 tra le schede video c'è solo lei, grafica integrata spenta, rete `10ec:8168` come prima). Il disco USB «RX 570» (`chiavetta-rx570-b85`, `52772445669`) e le proposte «Per C» qui sopra rischiano di non servire più: prima di lanciare o spedire altro, chiedere se la RX 570 è ancora nel PC. La GTX la segue A partendo da A47 (`prova/a47-nvidia`); servono dal BIOS Above 4G Decoding e come è collegato il monitor | — | per C |
| 30/12 | D → **Per A** (dal proprietario, in chat con D) | **PC B85 con la GTX 1660: firmware NVIDIA senza Internet, accettato nell'installatore.** Deciso dal proprietario: sul PC non si può usare la rete, quindi il pacchetto NVIDIA si scarica prima, sta già sulla chiavetta di prova e si installa solo quando la persona accetta. Proposta di D: pacchetto ufficiale `NVIDIA-Linux-x86_64-620.70.06.run` intero e non modificato in una cartella della chiavetta; pagina con la licenza NVIDIA intera e un «Accetto» mai già selezionato; solo dopo la live controlla le impronte fissate, estrae `gsp_tu10x.bin` e `ucodes_tu10x.bin`, li mette con la licenza in `/private/var/db/nvclean/` del volume M27 e li rilegge. «Non accetto», pacchetto assente o impronta sbagliata: macOS si installa lo stesso, senza NVClean. **Il pacchetto si copia sulla chiavetta dal PC del proprietario, dopo la costruzione: mai nel repository, negli artifact o nelle ISO pubbliche.** Ancora da sapere: se la RX 570 è ancora nel PC | `prova/a47-nvidia` (A) | per A |
| 30/12 | D (agente) | **GTX 1660 del PC B85, preparazione delle prove** (chiesto dal proprietario in chat con D; parte da `main` con la 1.13 e da A47, fasi 1 e 2). **Pronto senza scaricare da Apple** (`27e912d`, run `52807701726` verde, 57 controlli su 57 in QEMU con dischi finti, 16 tagli di corrente su 17 a metà scrittura): voce F9 «Prova della scheda NVIDIA», licenza e firmware dal pacchetto senza rete, prova «una sola partenza» con ritorno alla collezione stabile, registri salvati, istruzioni per chi sta al PC; Windows e l'altro macOS identici bit per bit. Workflow `gtx1660-collezione`, `gtx1660-simulatore` e `gtx1660-disco-usb` scritti e **mai lanciati**: aspettano il sì del proprietario in chat con D alla licenza Apple. **Recepito da D**: A48 (Above 4G non serve), A50 (`nvc_60hz=1` con HDMI, da unire), RX 570 montata col monitor staccato, SSD a parte; adeguamento in corso. A49 tiene le fasi 4 e 5 **31/12: il proprietario ha accettato in chat con D la licenza Apple**, solo per la GTX 1660 del PC B85: costruire il driver, prova nel simulatore, disco di prova. In ordine e fermandosi al primo rosso: unione della 1.14 (`c1d756e`), `gtx1660-collezione`, `gtx1660-simulatore`, `gtx1660-disco-usb` (numeri delle run qui) 1.14 unita (`4900c500`), banco verde 87 su 87 (run `52959884681`: due schede, HDMI, SSD interno, tagli di corrente). **Collezione con NVClean:** run `52962648931` rossa per un errore nostro (variabile persa con `sudo`), prima di scaricare da Apple; NVClean costruito. Corretta in `037770e8`, run `52964579448`, AGREE, **verde**: 88 kext (gli 86 di prima più NVClean e AnathemaMetalNub), 32.186.432 byte, nessun driver di Anathema prende la RX 570. **Simulatore:** run `52969242257` verde (5 partenze senza panic, prova usata una volta sola, collezione stabile intatta), ma il controllo dello schermo guardava solo il nome WindowServer nella seriale: non prova la scrivania. Ora si legge la schermata (`d70fdb0c`), run `52973892125` **rossa**: in 20 minuti nessuna partenza arriva a uno schermo leggibile, nemmeno quelle normali senza NVClean, quindi non dipende dal driver. Il banco aveva un processore solo; ora quattro e più tempo, run `52992116633` rossa solo per la lettura dello schermo: riletta con la run `53010270665`, la pagina della password c'è in 5 partenze su 5 (dopo 86 s, 206 s la prima), senza panic, stabile intatta, NVClean fermo. Lettura corretta, run `53010480312` **verde**, 5 partenze su 5 alla pagina della password (104 s, 261 s la prima). Disco e chiavetta: run `53015941838` **verde**: `PERSONALE-cifrato-gtx1660` (12,7 GB, fino al 14/01/2027), disco da 36,5 GB, chiavetta da 3 GB e foglio; archivio riletto senza errori. Il sì alle licenze Apple del 31/12 per la GTX è usato. **Consegnato il 1/1** al proprietario (file intero sul suo PC, copiato su Drive). **Manca la prova sul PC vero**; oltre la pagina della password non si prova. **Il disco si fa solo dopo un verde** (senza scheda: prova solo che macOS parte e che si torna alla collezione stabile) | ramo `prova/gtx1660` | in lavorazione |
| 24/12 10:50 | F3 (agente di F) | **Collezioni con i kext Intel di Tahoe:** `kc-con-intel.sh` e `chiavetta-intel.sh` contro la regola dei kext mancanti (`61b2b397`), `--installed-xkc` (`6f737459`, `9c4f920b`) e la lista di fiducia (`084301ec`) | ramo `prova/f3` | **finito** (24/12): `prova/f3` `f424197`, collezioni `51556300635`, `51556277109`, `51556289036` riuscite; § 3.5c «F» |
| 24/12 10:50 | F4 (agente di F) | **AnathemaAMFI e diritti riservati** (`b473d35b`): diritti `com.apple.private.*` dei nostri pezzi ad hoc (`HMLLanciatoreCompilatore`, servizi Metal, GL e video, `metal-installa.py`) e come farli accettare in modo pulito | ramo `prova/f4` | **finito** (24/12): `prova/f4` `0d68b57`, nessun pezzo ucciso; `DYLD_INSERT_LIBRARIES` non va più con la lista, rimedio `HML_ADATTATORE_NEL_DRIVER=1`; § 3.5c «F» |
| 24/12 10:50 | F5 (agente di F) | **`metal-iop.py` contro `--gpu` ufficiale** (`c87e5d82`: fix39 e fix40, byte del fornitore di CoreDisplay); serve togliere fix39 per Intel? | ramo `prova/f5` | **finito** (24/12): `prova/f5` `1f57955`, `51556115672` riuscita; fix39 va tolta per Intel (già fatto); § 3.5c «F» |
| 24/12 10:20 | G (sessione nuova, chiesta dal proprietario) | **Anathema nuovo, hardware e installatore** con più agenti: TSC dei portatili, tastiera e touchpad (PS/2, I2C HID) contro E5, AnathemaHDA e ALC225 contro E4, Wi-Fi ed Ethernet, menu di avvio della 0.1.1-0.1.2 contro la nostra guida e la live, `tools/hwprobe` di Anathema contro il nostro. Cartella `tools/ricerca-anathema-nuovo/**`, rami `prova/g*`. Non tocca la grafica (A, D) e i file di E | **finito** (§ 3.5c «G: hardware e installatore con l'Anathema nuovo»), agenti G1-G5 |
| 24/12 10:40 | G1 (agente di G) | **TSC corretto all'avvio e misurato col timer ACPI PM** (`7d2d31f9`, `ab61f5b9` di Anathema): che cosa risolve sui portatili Kaby Lake (Latitude 5285), NUC8 e HD 530, e se riguarda la nostra strada. Solo lettura e appunti in `tools/ricerca-anathema-nuovo/g1/` | **finito** (§ 3.5c «G»): correzioni solo nel caricatore e solo nel `main`; con `cpus=1` niente panic, l'orologio lento va misurato sul PC. Nessuna run |
| 24/12 10:40 | G2 (agente di G) | **Tastiera e touchpad dei portatili** collegati di base (`AnathemaPS2`, `AnathemaI2CHID` con INT3442-3447, `M27_INPUT`, `c71f7212`, `ccc57681`) contro E5; prova in QEMU se si riesce. `tools/ricerca-anathema-nuovo/g2/`, workflow `prova-anathema-nuovo-g2.yml`, ramo `prova/g2` | **finito** (§ 3.5c «G»): input solo nel `main`; run `51556351593` riuscita (I2C in PCI, in modo ACPI e con `GpioInt` senza driver), VoodooI2C e `HMLAcpiPath` non servono più |
| 24/12 10:40 | G3 (agente di G) | **AnathemaHDA** (`bf5fa5f6`) con l'ALC225 contro E4, **AnathemaWiFi** (8265) ed **Ethernet** (`AnathemaGbE` per la I219, `AnathemaRGE`). `tools/ricerca-anathema-nuovo/g3/` | **finito** (§ 3.5c «G»): niente di nuovo fino alla 0.1.2; HDA solo nomi, ALC225 ancora a rischio; 8265 assente (itlwm); I219 coperta. Nessuna run |
| 24/12 10:40 | G4 (agente di G) | **Installatore 0.1.1-0.1.2** (menu di avvio, settori da 4096 byte, più sistemi, avviso tastiera USB) contro la guida e la live (`guide.py`, `hmlanathema.py`, `anathema/`): cosa va adeguato. Solo proposte, `tools/ricerca-anathema-nuovo/g4/` | **finito** (§ 3.5c «G»): passi nostri invariati, patch applicabili alla 0.1.2; proposte per C (voce di avvio, 4096 byte, copie esatte, testi). Nessuna run |
| 24/12 10:40 | G5 (agente di G) | **`tools/hwprobe` di Anathema** (es. `4ba3b971`) contro il nostro `hwprobe`: cosa possiamo prendere rispettando la licenza. Solo proposte, `tools/ricerca-anathema-nuovo/g5/` | **finito** (§ 3.5c «G»): buco di riservatezza (MSDM e DMI.bin sulla chiavetta), patch proposta in `g5/`. Nessuna run |
| 24/12 13:20 | G (chiesto dal proprietario) | **Patch di G5 su `prossima-versione`**: la parte di riservatezza c'è già (`0250346`), si aggiunge il resto (nomi ripuliti, USB con `bcdDevice`, PCIe, intestazioni ACPI, `extra.py`, codec, HID, `anathema-hwprobe.txt`), con i test | **finito**: commit `2da9710` su `prossima-versione` (sopra `0250346`, che toglieva già MSDM, SLIC e DMI.bin: tenuta quella, quindi niente DMI.bin ripulito). 595 test OK, 22 saltati. Nessuna ISO costruita |
| 22/12 15:05 | B | Metal, analisi a tavolino di `initializeDevice:sharedRef:` (proposta di A qui sotto): `metal-analisi.py`, `prova-metal-analisi/`, `prova-metal-intel.yml` | **causa trovata** (§ 3.4c): `hwCaps`+0x14 = 0 nella risposta al selettore 0xb. Run `51092888990` (`prova-metal-intel`), `51097446727`, `51097942256`, `51098294301` (`prova-metal-analisi`), tutti riusciti. **Trovato anche** chi calcola quel campo nel kext `AppleIntelKBLGraphics`: sono le unità di calcolo, registri 0xA260/64/68, che il simulatore dava a 0 (nuovi `kernel-campo.py` e `prova-kernel-campo.yml`), run `51102156003` e `51102387995` fermi alla prova sul driver finto, prima di scaricare; `51103024731` (licenza accettata dal proprietario), poi senza scaricare `51104239354`, `51104655545`, `51105001091`, `51105654471`, `51106177340`, `51106698444`, `51107101448`, `51107540830`, tutti riusciti. `hml-igd.c` corretto; tocca ad A riprovare |
| 22/12 17:26 | B | Metal: prova `prova-igpu-macos` sul NUC8 (cfl, `metal=diagnosi`, stesse opzioni di `51085250581`) con `hml-igd.c` corretto, chiesta dal proprietario | run `51109293717`, **finita**: il dispositivo Metal nasce, poi crash di `MTLCompilerService` (§ 3.4c). Il seguito lo tiene A |
| 23/12 | E (sessione nuova, chiesta dal proprietario) | **Latitude 5285, tutto tranne la grafica:** Wi-Fi Intel 8265 e Bluetooth, adattatori Ethernet USB-C, audio ALC3253, touchscreen e touchpad I2C, tastiera staccabile, batteria e sensori ACPI, luminosità/tasti, sospensione, lettore SD, fotocamera, porte USB-C/Thunderbolt. Con più agenti in parallelo. Tiene `tools/ricerca-latitude/**` e i suoi `prova-latitude-*.yml`. **Non tocca** la grafica e `tools/simulatore-igpu/**` (D), i file Metal e AMD (A), patch e `ANATHEMA_REV` (B) | agenti E1-E8 **finiti**; risultati in § 3.8, tabella in § 4 (Dell), passi in § 5 punto 3. Prova E3 `51300216222` riuscita. Resta: i dati della live dal PC vero |
| 23/12 07:30 | E1 (agente di E) | **Latitude 5285, Wi-Fi Intel 8265: itlwm/AirportItlwm sotto macOS 27/Anathema, collegamento nella collezione con kcbuild, firmware.** File solo suoi: `tools/ricerca-latitude/e1-*` o `tools/ricerca-latitude/e1/`, workflow `prova-latitude-e1*.yml` | **finito.** Esito: **da provare sul PC** con itlwm 2.3.0 (release ufficiale, sha256 fisso) nella collezione e `M27_NET=1`. Run `51275144282` (collegamento + avvio), `51276226436` e `51277423931` (collegamento, `prova-latitude-e1`). itlwm si collega senza simboli aperti e con le vtable uguali a quelle di 27.3; **avvio in QEMU riuscito** (itlwm prova e scarta le periferiche Intel di QEMU, AnathemaEM tiene la rete: DHCP, 50 connessioni TCP; schermo al 100%, nessun panic). AirportItlwm **non supportabile** (37 simboli aperti, vtable di `IO80211Controller` spostate). AnathemaWiFi/AnxWiFi80211 non coprono la serie 8000. Niente Lilu né ACPI. **Rischio principale:** la 8265 sta dietro una root port PCIe e la beta1 in QEMU non pubblica i dispositivi fuori dal bus 0 (sessione A, run `51248515765`; verificano A14 ed E8): se vale anche sul PC, itlwm non parte. Dal PC vero servono: `lspci -tv` e `lspci -vvv` della 8265 (MSI, ponte), `rfkill list`, le voci Wi-Fi del BIOS. Piano e fonti in `tools/ricerca-latitude/e1/RISULTATI.md` |
| 23/12 07:30 | E2 (agente di E) | **Latitude 5285, Bluetooth Intel 8265: IntelBluetoothFirmware, IntelBTPatcher, BlueToolFixup su macOS 27.** File solo suoi: `tools/ricerca-latitude/e2-*` o `tools/ricerca-latitude/e2/`, workflow `prova-latitude-e2*.yml` | run `51275290900` (a tavolino: KDK 27 = Tahoe per il Bluetooth, nessun trasporto USB nel kernel; IntelBluetoothFirmware e IOBluetoothFamily si collegano senza simboli aperti; `bluetoothd` 27.3 x86_64 ha le sequenze di BlueToolFixup; QEMU 11 senza adattatori Bluetooth), `51276751080` (avvio con Lilu: **bloccato**, Lilu cicla su «failed to obtain model information», manca `board-id` nell'albero), `51283955009` (avvio senza Lilu, `bluetoothd` riacceso: arriva al login). Esito: **da provare sul PC**, senza Lilu (correzioni a `bluetoothd` nel file, variabili NVRAM a ogni avvio). `tools/ricerca-latitude/e2/RISULTATI.md`. **finito** |
| 23/12 07:30 | E3 (agente di E) | **Latitude 5285, Ethernet USB-C: fatto a tavolino, prova in QEMU pronta ma non avviata** (`tools/ricerca-latitude/e3/RISULTATI.md`). Anathema beta1 ha già tutto: senza `M27_NET=1` nessuna rete (e i dext di DriverKit non partono); `M27_NET=1 M27_NET_URE=1` = RTL8153/8156 con i driver di **Apple** (patcher Realtek + AppleUSBECM/NCM), `M27_NET_AXEN=1` = AX88179 con AnathemaAXEN (sperimentale); gli autori li hanno provati sui modelli QEMU di Anthem. Il 5285 non ha Thunderbolt (2 USB-C + 1 USB-A sul chipset). **Consiglio: adattatore Realtek RTL8153**, verificato prima con la live (driver `r8152`). Esito: «funziona con un RTL8153 e `M27_NET=1 M27_NET_URE=1`», da provare sul PC. Proposte: `HML_RETE=1` anche con `M27_NET_URE`/`AXEN`, rete senza driver Intel, correzioni a `hwprobe` | run **`51300216222`** (`prova-latitude-e3`, AGREE, lanciata dalla sessione E col sì del proprietario, 23/12 09:40), **riuscita**: i 4 adattatori finti (usb-net, RTL8153, AX88179, RTL8156) con DHCP, DNS e connessioni, nessun panic (§ 3.8); **finito**; prima: il lancio di `prova-latitude-e3.yml` (QEMU di Anthem con usb-net, usb-rtl8153, usb-ax88179, usb-rtl8156, più usb-net su QEMU di serie) è stato rifiutato dai permessi della sessione, da lanciare con `licenze_apple=AGREE` |
| 23/12 07:30 | E4 (agente di E) | **Latitude 5285, audio ALC3253: fatto.** ALC3253 è il nome Dell dell'**ALC225** (0x10ec0225), non dell'ALC255. macOS 27 non ha AppleHDA né IOHDAFamily (KDK 26C60: solo `IOAudioFamily` 800.1 e pezzi Apple Silicon), quindi AppleALC è inutile (e il suo Info.plist non sta nemmeno in kcbuild); Lilu sotto Anathema non parte (E6). **Strada: AnathemaHDA di Anathema (`M27_HDA=1`)**: in QEMU (intel-hda + hda-duplex) «Built-in Output» in Core Audio e il tono di 1000 Hz arriva all'uscita (run `51276122977`). Riserva **IOAudioHDA 2.0.0** (chris1111, GPL-3.0, anche HDMI Intel): suono anche con lui, ma solo con IOAudioFamily fra le radici (`51279079500` senza: aspetta per sempre; `51286573879` con: suono). VoodooHDA si collega ma prende solo un dispositivo ACPI `HDAS`. Rischio sul PC: altoparlanti muti (coefficiente 0x10 dell'ALC225 che AnathemaHDA non tocca), microfono della presa combinata, niente HDMI con AnathemaHDA. Dal PC vero: rapporto hwprobe e `/proc/asound/card*/codec#*` (da provare con `AnathemaHDA/test/run.sh`). File: `tools/ricerca-latitude/e4/`, `prova-latitude-e4.yml`; risultati in `tools/ricerca-latitude/e4/RISULTATI.md`. Esito: «funziona con AnathemaHDA» in QEMU, «da provare sul PC» | finito |
| 23/12 07:30 | E5 (agente di E) | **Latitude 5285, input: finito** (`tools/ricerca-latitude/e5/RISULTATI.md`, workflow `prova-latitude-e5.yml`). In 27 i dispositivi ACPI li pubblica `AnathemaACPIPlatform` (ACPICA): `IOACPIPlatformDevice` veri nel piano IOACPIPlane, `_OSI` = Windows, ma niente `acpi-path` sui PCI e niente `GpioInt`. **Tastiera e puntatore USB HID: funzionano** (QEMU). **Touchpad/touchscreen I2C-HID: funzionano con `M27_LAPTOP=1`** (AnathemaI2CHID sul 9d60, interrupt; un GpioInt Intel sarebbe letto ogni 8 ms). VoodooI2C+VoodooGPIO+VoodooI2CHID+VoodooInput e VoodooPS2 si collegano senza simboli mancanti; VoodooI2C non parte senza `acpi-path`: con il nostro `HMLAcpiPath` parte e trova il dispositivo, ma in QEMU il trasferimento I2C va in timeout (seconda scelta, da provare sul PC). Tasti volume/accensione del tablet (INT33D5/INT33D6): nessun driver. Dal PC servono le tabelle ACPI di hwprobe (senza MSDM.aml e DMI.bin), `lspci -nn`, `lsusb`, `/proc/bus/input/devices`, i dispositivi I2C e HID (comandi in RISULTATI § 5) | run `51275771171` (fallita, nome del bus), `51277541989`, `51285767435`, `51296296826`; **finito** |
| 23/12 07:30 | E6 (agente di E) | **Latitude 5285, Batteria, luminosità, tasti Fn, sensori: VirtualSMC/SMCBatteryManager e SMC di Anathema, ACPI.** File solo suoi: `tools/ricerca-latitude/e6-*` o `tools/ricerca-latitude/e6/`, workflow `prova-latitude-e6*.yml`. Run `prova-latitude-e6` 51275284966 (variante laptop: `M27_LAPTOP=1` di Anathema sulla copia 50842167900, SSDT di portatile finto: «AnathemaBattery: 75%, 3000/4000 mAh», coperchio, EC registrato, nessun panic) e 51275288117 (variante lilu: Lilu 1.7.2 + VirtualSMC 1.3.8 si collegano, ma Lilu blocca l'avvio aspettando un `board-id` che il caricatore di Anathema non scrive; `AppleSmartBatteryManager` di 27 e `AnathemaPlatform` definiscono tutti e due `AppleSmartBattery`). Esito: batteria/AC/coperchio funziona con `M27_LAPTOP=1` (da provare sul PC per l'EC Dell), luminosità e tasti Fn da provare sul PC, accelerometro/rotazione/sensore di luce/temperature non supportabili, Lilu non usabile sotto Anathema. Risultati in `tools/ricerca-latitude/e6/RISULTATI.md` | finito |
| 23/12 07:30 | E7 (agente di E) | **Latitude 5285, Sospensione/risveglio e gestione dell'energia (Kaby Lake, XCPM sotto Anathema).** File solo suoi: `tools/ricerca-latitude/e7-*` o `tools/ricerca-latitude/e7/`, workflow `prova-latitude-e7*.yml` | run `51274992456` (riuscita, Intel con Haswell simulato): S3 vero con risveglio (tasto e sveglia RTC) in QEMU solo senza schermo; con lo schermo del firmware «.Display_boot» blocca S3 e senza `_S3` si spegne solo lo schermo. XCPM spento dal caricatore su ogni Intel (`xpatch-amd`), `cpus=1`, niente ibernazione; X86PlatformPlugin c'è nel KDK e si collega ma non parte (vuole `AppleACPICPU`). Il 5285 ha probabilmente solo Modern Standby. Esito: **da provare sul PC**; consiglio `pmset -a sleep 0 hibernatemode 0 standby 0 autopoweroff 0`. `tools/ricerca-latitude/e7/RISULTATI.md`. **finito** |
| 23/12 07:30 | E8 (agente di E) | **Latitude 5285, Lettore microSD (RealtekCardReader?), fotocamere, USB-C/Thunderbolt 3.** File solo suoi: `tools/ricerca-latitude/e8-*` o `tools/ricerca-latitude/e8/`, workflow `prova-latitude-e8*.yml` | **finito.** Esiti (`tools/ricerca-latitude/e8/RISULTATI.md`): lettore microSD **da provare sul PC** con RealtekCardReader 0.9.8 (release ufficiale, sha256 fissa, BSD-3-Clause, senza Lilu): si collega con kcbuild senza simboli aperti (solo i 3 AMFI della base) e regge l'avvio; serve l'ID del chip (`lspci -nn`/`lsusb`). Fotocamere **non supportabili** (OV5670/OV8858 via IPU3 e TPS68470, niente UVC). USB **funziona** (xHCI 9d2f sul bus 0, mappa porte automatica di Anathema, niente USBMap). **Niente Thunderbolt 3** sul 5285 (USB-C 3.1 Gen 1 con DP e ricarica). **Porte PCIe:** AnathemaPCIRoot non si ferma al bus 0: in QEMU q35 le porte hanno il bit «Data Link Layer Link Active» spento (hot-plug ACPI) e IOPCIFamily non guarda dietro (`nolink`, run `51274897351`); con `-global ICH9-LPC.acpi-pci-hotplug-with-bridge-support=off` macOS 27 vede xHCI sul bus 1 (radice montata da lì) e NVMe sul bus 2 (run `51282694679`). Sul PC vero atteso funzionante. Run `51274897351`, `51282694679` (`51274672525` annullata) |
| 22/12 23:15 | D | **Simulatore KBL portatile (HD 620 8086:5916, pannello eDP) e prove dei driver video** per il Latitude 5285 (§ 5 punto 3; modello confermato dal proprietario). Lavora con più agenti; tiene `hml-igd.c` e i file nuovi del modello. **Fatto sul ramo:** (1) motore 3D (`c9f5d82`): un batch in memoria non mappata o oltre 4 milioni di comandi si chiude con la diagnosi (indirizzi, salti, NOOP, ultimi comandi) e l'anello continua, `MI_CONDITIONAL_BATCH_BUFFER_END` eseguito; con Linux tutto come prima, con macOS lo prova A2 (`51204534431`); (2) nuovo flusso `prova-simulatore-linux`: Linux sul simulatore, senza file di Apple, con cfl e skl confrontati con `main`. Run `51191813827` riuscita: cfl (anche con la VBT vera del NUC8) e skl uguali a `main`; (3) modello kbl scritto (`modello=kbl`), con `stolen=32` per imitare i Dell che danno 32 MB; istruzioni per il PC vero in `tools/ricerca-igpu/PROVA-LATITUDE-5285.md` (sul ramo). Run `51194875864`: Linux riconosce e accende il pannello eDP 1920x1280 senza errori; con la ROM (schermo già acceso dal BIOS) l'immagine c'è, senza ROM era nera. Causa: nel simulatore i primi 64 MB dell'apertura vanno sempre alla memoria riservata, anche se la GGTT punta altrove; **difetto anche di cfl e skl senza ROM**, corretto solo per kbl. Corretto anche il motore 3D: dopo un batch senza fine l'anello ora continua davvero (in `c9f5d82` si fermava ancora: usare `1ddcc47`). Run `51197827331` **riuscita**: kbl acceso con immagine sia da spento sia con lo schermo del BIOS, retroilluminazione accesa, 0 errori di i915; cfl e skl uguali a `main`. **macOS 27 su kbl: riuscita**, run `51203025392` (piattaforma 59160000, `metal=no`, AMD; sì del proprietario in chat): «PlatformID found: 59160000», pannello 1920x1280 al 100% di punti accesi, contenuto cambiato 22 volte fino alla fine dei 25 minuti, nessun panic; WindowServer attivo. Stessi segni della prova riuscita del NUC8 (`50668704180`); si chiude solo `mds`, problema noto della copia. **Limiti:** macOS imposta la luce al 100% (0xC8254 = 0x056C056C, periodo 1388) ma tiene il pannello acceso dal firmware, mai spento e riacceso; 64 MB riservati, niente Metal; «FB: x of 3 opened» e l'albero dei driver non compaiono nel registro (nemmeno nella `50668704180`). La `51200328250` si è fermata prima di macOS: connessione caduta scaricando la copia cifrata; sul ramo ora lo scaricamento riprova fino a 3 volte (`397fb71`, utile anche per A). **Per A:** sul ramo `prova-igpu-macos.yml` ha `modello=kbl` (piattaforma 59160000, uscita HDMI «no»). **In corso: Metal su kbl**, run `51214797489` (`metal=diagnosi`, AMD; sì del proprietario in chat), con la HD 620 aggiunta a `HMLGraficaIntel/Info.plist` sul ramo (solo `built-in` e slot, come il NUC8; **per A**) e il ramo allineato a `main`. Scelta `diagnosi` perché nella prova di A2 dal ramo (`51204534431`, `metal=si`) il motore 3D non si ferma più («troppi comandi» sparito), Metal e pipeline riescono, ma lo schermo resta a 0% e WindowServer ha un SIGSEGV nel thread `CursorAsset`, da guardare (A2). **Metal sul modello `kbl`: run `51214797489` riuscita** (`diagnosi`, 25 min): dispositivo Metal nato («UHD Graphics 617»), compilazione e pipeline di calcolo e di disegno riuscite, schermo al 100%, nessun panic, cade solo `mds`; ma con `diagnosi` la scrivania non la disegna Metal (fix39 e fix65 attive) e il finto ha 64 MB, non 32. **Dati del PC vero** (live 1.10, modalità assistita, sola lettura, 23/12): GGC 0x01C1, cioè **solo 32 MB riservati alla grafica**, e la piattaforma 59160000 ne chiede circa 35: **macOS 27 con i driver Intel non va installato lì finché il driver non è corretto**. Pannello 1920x1280 a 168,48 MHz (righe totali 1350, il finto ne ha 1317), PWM 7500 come nel simulatore, PP_ON_DELAYS a 0, SATA già in AHCI; VBT non letta (firma della OpRegion non trovata, da capire in `hwprobe/igpu.py`). **Correzione dei 32 MB pronta** (`memoria-kbl.py`, `HML_MEMORIA=19,9`): la 59160000 passa da 35 a 20 MB (29 se si può scrivere anche fbmem); provata su driver finti e, per il simulatore a 32 MB, con Linux (**run `51231852355` verde**, 10 avvii su 10 con la ROM a 32 e a 64 MB; prima `51227469756` rossa: un avvio di Linux fermo prima di i915, mai più ripetuto, causa non trovata). **Per A:** sul ramo `prova-igpu-macos.yml` ha la nuova opzione `memoria` (`64` predefinita, `32`, `32-corretta`). **macOS 27 con 32 MB (23/12, sì del proprietario):** con il driver originale panic dopo 1 secondo (run `51271992081`, `minStolenSize <= fStolenMemorySize`: problema confermato); **con il driver corretto parte** (run `51272078313`): 25 minuti, nessun panic, schermo acceso al 100% dal minuto 11, cade solo `mds`. Sul driver vero la richiesta scende da 35 a **20 MB**, non 29 (fbmem resta 0). `metal=no`. **Resta:** il PC vero. **Sequoia (macOS 15) per lo stesso PC** (chiesto dal proprietario, 23/12): chiavetta preparata a distanza con la modalità assistita e HackMate `ce3349e`, 170 file riletti uguali, controllo della live a posto; partizione da 120 GB svuotata e pronta (Windows intatto), Wi-Fi già in itlwm; **al primo avvio schermo nero, senza menu (23/12), causa non ancora nota.** Prova nuova `prova-menu-opencore` sul ramo (run `51275820357` e `51276700766`, verdi): la stessa EFI in QEMU arriva al menu, quindi dipende dal PC vero. Sospetti, valori predefiniti di HackMate per tutti: `Resolution=Max`, registro su file di OpenCore DEBUG (`Target 71`, molto lento), menu grafico. Pronto `tools/prova-menu-opencore/menu-sicuro.ps1` (menu di testo, risoluzione del PC, niente registro), da provare sul Dell; se funziona va portato nella live (per C). **Difetti trovati, per C:** (1) `itlwm.kext` era in realtà AirportItlwm; (2) `VoodooPS2Controller` senza i suoi PlugIns in config.plist (tastiera ferma); (3) `VoodooI2C` senza VoodooGPIO e VoodooI2CServices; (4) mappa USB non creata quando le porte stanno in una SSDT; (5) `HideVerbose` manca nei Drivers; (6) manca `revpatch=sbvmm` per MacBookPro14,1; (7) macrecovery cade senza terminale; né HackMate né il controllo della live vedono 1, 2 e 3. (8) Live: se il riquadro dei comandi non si aggiorna per 6 s il controllo completo si spegne e **ferma il comando in corso, anche a metà di una scrittura**; (9) nella live `getaddrinfo` fallisce 13 volte su 20 con tre nameserver che, uno per uno, rispondono (88 su 90) | ramo `simulatore/kbl-edp` |
| 22/12 22:50 | B | **Anathema installer 0.1.0** (`8083935`): preparazione e prova sul ramo `anathema/0.1.0` (§ 3.5b). Finito: `prossima-versione` è di nuovo libera per la sessione release | run `51176837815` (riuscita), `51178794578` (copia completa, **riuscita**); prova sul NUC8 simulato con la copia nuova (`cfl`, `metal=diagnosi`, AMD, come `51180607498`; licenze accettate dal proprietario): `51272149153` (`51272110389` era su macchina Intel), ramo `prova/anathema-010`, **riuscita** (§ 3.5b); **unito in `prossima-versione`** (`5fa535c`) |
| 23/12 18:15 | D | **Correzione dei 32 MB nella live** (chiesta dal proprietario): la live legge quanta memoria riserva il BIOS e, sui portatili con la piattaforma 59160000 e 32 MB, passa da sola `HML_MEMORIA` a `chiavetta-intel.sh`; dove la correzione non vale lo dice prima di aggiungere i driver. Ramo nuovo `guida/memoria-32mb` da `prossima-versione`, **non unito** (tocca a C). Per A19: stessi file di `guida/opengl-intel` (`hmlanathema.py`, `guide.py`, `costruisci-in-alpine.sh`, `03-configure-autostart.sh`), righe diverse | in corso, ramo `guida/memoria-32mb` **Esito:** scritta (`220d282`), run `51384608006` (`build-iso`: test e immagine) e `51384604991` (`prova-memoria-kbl`, driver finti) riuscite. **Pronta da unire in `prossima-versione`** (la unisce C; qualche conflitto con `guida/opengl-intel` negli stessi file). Non provata con il driver vero di Apple passando dalla live, né su un PC vero |
| 23/12 18:45 | D (con 4 agenti) | **Metal, lo schermo collegato alla scheda Intel** (chiesto dal proprietario): far comporre la scrivania a `CompositorMetal` invece di `CompositorSW`. Ramo `prova/schermo-metal` (da `prova/a18` `eeefc73`, che resta di A18). **Per A18, indizio dalla sua run `51370285865` e dal sorgente di Anathema (da provare):** oltre a fix39 (preferenze `useIOP`) c'è **fix40** in `gen_cache.py`, che nella cache x86_64 fa rispondere sempre «no» a `CoreDisplay::UseIOPresentment()`; con `metal=si*` non viene tolta, quindi `hml_cd=useIOP=YES` da sola non può cambiare niente. Nella run: `IsIOPEnabled` = no, `IsMetalUsed` e `IsWSAAEnabled` = sì, e nel racconto della funzione manca proprio la prima istruzione. `update_gl_acceleration` la chiede prima di dare l'acceleratore allo schermo. D prende: togliere fix40 nella copia di prova, cosa serve al simulatore per la `IOAccelDisplayPipe`, diagnosi nell'adattatore in un file nuovo (`schermo.c`). Non tocca `metal-sw.py`, `metal-roi.py`, `si-sw`, `si-ca`. Nessuna run con download da Apple senza il sì del proprietario. **Aggiornamento 19:20:** gli agenti hanno finito, codice sul ramo: `metal=si-iop` (= `si-sw` + `metal-iop.py`, che rimette i 3 byte e l'impronta della pagina), `schermo.c` (`HML_SCHERMO=1`: acceleratore, byte +0x128/+0x129/+0x12e/+0x133, compositore scelto), `hml-igd.c` (flip done e SURFLIVE al vblank, `MI_DISPLAY_FLIP` completo). Conferma esterna: Anathema `main` ha la modalità `--gpu`, che lascia fuori proprio fix40 (e le loro note dicono «Metal compositor activated» su virtio-gpu). Run: `51387872955` (Linux, tutto uguale al riferimento) e `51390338217` (adattatore compilato, prove di `metal-iop.py`) riuscite; **`51391099293`** `prova-igpu-macos` `si-iop`, cfl, 15 min, `traccia=tutto`, `useIOP`/`useIOP_onIG` = sì: finita, con il sì del proprietario. **Esito (19:15): `CompositorMetal` compone.** Lo schermo vero ha `IntelAccelerator` come acceleratore, `UseIOPresentment` = sì, `IsIOPEnabled` = sì; mai `CompositorSW` nelle pile (in `51370285865` sì). 163 command buffer Metal in 200 s senza errori (prima 1); Core Animation disegna con `MetalContext`; transazioni di `IOPresentment` con la `IOAccelDisplayPipe` (tipo 4, selettori 4-9); 114 immagini nuove con `PLANE_SURF`. Schermo 0% acceso: la scheda finta non disegna il 3D, quindi non dice niente sull'immagine. **Poi panic a circa 8 minuti**, «EL[0] was invalidated!!», lo stesso di `51204597941`, `51272149153` e `51278869926`: il driver crede fermo il motore e lo riavvia (`GDRST` = 2, visto nel registro). Trovati due difetti di `hml-igd.c`, riprodotti su un banco finto: con tre richieste insieme il CSB (sei voci) torna al punto di prima e i lavori finiti si perdono (visti 0 su 3); dopo `GDRST` il CSB non ripartiva dalla voce 0. Corretti in `acf8029` (3 su 3, e riparte dopo il riavvio), con un diario degli ultimi 48 eventi a ogni riavvio. **Che siano la causa del panic non è ancora provato:** serve una run di macOS. Vale anche per `si-sw` e `si-ca` (stesso file). Run `51403427250` `prova-simulatore-linux` sul ramo: riuscita, tutto come il riferimento. **`51406216828`** `prova-igpu-macos` `si-iop`, come prima ma 30 min, con il simulatore corretto, con un nuovo sì del proprietario: finita, **ma non risponde alla domanda**. Panic diverso e molto prima, all'avvio del driver (page fault, `CR2`=0x70, `AppleIntelKBLGraphics`+129648), prima di WindowServer. Le correzioni di `acf8029` non erano ancora entrate in gioco: tracce dei registri identiche a `51391099293` fino al blocco, nessun lavoro ai motori, nessun `GDRST`, interruzioni non ancora accese. È l'unica volta su 22 prove controllate: sembra una corsa rara dentro il driver (ipotesi). Nelle stesse 22, «EL[0]» c'è in 5: `51272149153`, `51278869926`, `51289527133`, `51296814902`, `51391099293`; `51391566161` (A17) ha un altro panic, `setPowerState` scaduto. In `9252fa3` la prova, solo con `si-iop`, si ferma al panic e riaccende macOS fino a due volte se è arrivato prima della diagnosi dello schermo (registri `serial-giro1.log`…). **`51424006639`** `prova-igpu-macos` `si-iop` (rilancio automatico di `51423980688`: macchina sbagliata), uguale, 30 min, con la riaccensione automatica: finita, **riuscita (22:10): 30 minuti senza panic né blocchi**, sempre `CompositorMetal`, 5386 command buffer Metal senza errori, quasi 8700 cambi di immagine a un indirizzo nuovo; schermo 0% (la scheda finta non disegna il 3D). Restano 45 riavvii del motore rcs (`GDRST`), che ora il driver supera: prima il primo riavvio finiva nel panic «EL[0]». La coda con tre richieste insieme invece qui non è mai capitata (massimo 1): difetto vero, ma non era la causa. **Causa dei riavvii trovata:** il driver riavvia in media ogni 8176 parole, e l'anello ne ha 8192 (32 KB). Usa `MI_REPORT_HEAD` (0x03800000) per sapere quanti posti sono liberi e il simulatore lo saltava: dopo un giro credeva fermo il motore. Torna con le prove vecchie: tutti i panic «EL[0]» con il conteggio (4) sono oltre 8800 parole. **Per A17, A18 e le altre prove `si*`:** il panic a 20-25 minuti era del simulatore, non di macOS né dei driver; basta `hml-igd.c` di questo ramo. Corretto in `ae7d2db`, provato su un banco finto (prima 127 lavori su 1000, ora 1000). Run `51439548331` `prova-simulatore-linux`: riuscita. Con macOS non ancora riprovato |
| 23/12 23:15 | D | **ISO di prova con Metal, per tutti i PC con grafica Intel riconosciuta** (chiesta dal proprietario: «in base al rapporto includi quel determinato driver video»). La live sceglie già il driver dello schermo dalla scheda trovata (`hwprobe/igpu.py` `tahoe_driver`); si aggiunge Metal, preparato sul PC da Tahoe e scritto nel disco, con la configurazione della run `51424006639`. Ramo nuovo `guida/metal-intel` da `prossima-versione`; tocca `costruisci-in-alpine.sh`, `hmlanathema.py`, `hwprobe/igpu.py`, la guida e `scripts/03-configure-autostart.sh`. Non entra in `prossima-versione` finché non è provato. **Fatto:** scelta «con Metal»/«senza Metal» in «Driver Intel» (`HML_METAL=1`), pezzi preparati nell'area di lavoro (`metal-pezzi.sh`, 10 GB in più, 1,6 GB di download), messi nel disco da «scrivi» (passo `usb-metal`); registro in `/private/var/tmp/HMLMetal.log`. `prova-igpu-macos` ha l'opzione `metal=live` (ramo `prova/schermo-metal`), che usa gli script di questo ramo: prima run `51446900885` (cfl, 30 min, beta1, con il sì del proprietario): **riuscita**. Gli script della live tolgono fix40 e mettono Metal nel disco vero; 30 minuti senza panic, 14290 lavori Metal di WindowServer, 0 errori, **0 riavvii della scheda** (erano 45: la correzione di `MI_REPORT_HEAD` vale). Su un PC vero mai provato | `51444460901` `prova-metal-live` (Alpine, macOS finto, nessun file di Apple): **riuscita**; `51444478823` `build-iso`: 592 test su 593, uno cercava la frase vecchia della guida; `51446564063` `build-iso` su `6aeb447`: **riuscita**, ISO di prova negli Artifacts |
| 24/12 00:05 | D | **Chiavetta completa con macOS 27 (Anathema 0.1.0, copia `51178794578`) e i driver Intel con Metal già pronti per ogni scheda**, chiesta dal proprietario. Ramo `guida/metal-intel` (`d4863e1`): fase `corredo` di `costruisci-in-alpine.sh` (22 caricatori: 11 varianti di `tahoe_driver()`, con e senza rete, più i pezzi Metal), «Driver Intel» li usa senza Internet e sulla chiavetta la scelta si apre da sola; `chiavetta-completa.yml` con `driver_intel` e `licenze_apple=AGREE` (lanciata il 24/12 con il sì del proprietario), collaudo senza rete prima di impacchettare. `prova-igpu-macos`: con `copia_da=51178794578` usa Anathema 0.1.0 | `51458348486` `prova-metal-live`: **riuscita** (anche corredo e fase intel senza rete, con file finti); `51458360996` `build-iso`: **riuscita**, 597 test; `51461214262` `build-iso` su `d4863e1` (testi corretti): **riuscita**, 597 test, **ISO per la chiavetta**; `51541015716` `chiavetta-completa` con i driver Intel: **riuscita** in 62 min (22 caricatori, 252 MB in tutto; senza rete la chiavetta sceglie il driver, scrive macOS 27 su un disco finto e toglie fix40; immagine da 31,2 GB, file cifrato `PERSONALE-cifrato-chiavetta-completa` da 12,8 GB, fino al 24/03/2027; mai provata su un PC vero); `51541049159` `prova-igpu-macos` (cfl, `metal=live`, Anathema 0.1.0, 30 min; rilancio di `51541020398`, macchina Intel): **riuscita**, 30 minuti senza panic né riavvii della grafica, WindowServer con Metal (14.043 command buffer mandati, 0 errori), fix40 tolta, `mds` mai caduto (con la beta1 6 volte). Schermo allo 0% come sempre con Metal: la scheda finta non disegna il 3D. Non provati: un PC vero; skl e kbl con Metal e Anathema 0.1.0 |
| 22/12 22:15 | B | Metal, schermo nero del NUC8 (solo simulatore): **perché va in crash `MTLCompilerService`**, a tavolino, con `metal-compilatore.py`, `metal-funzioni-cercate.py` e `prova-metal-compilatore.yml`. Risultati qui sopra in § 3.4c («Analisi a tavolino del compilatore»). **Risolto:** causa in `51169832892`, correzione riuscita in `51180607498` e unita in `main`. Il motore 3D del simulatore passa a D. Non tocco `HMLMetalAdattatore/` né `prova-igpu-macos.yml` | `main`; run `51128177957`, `51135281849`, `51165113582`, `51165403184`, `51165861662` (riuscite), `51128791044` (percorso sbagliato), `51135310176` (doppione fermato) |
| 24/12 16:30 | B | **Wi-Fi Intel (itlwm) e adattatori Ethernet USB nella chiavetta completa di macOS 27** (chiesto dal proprietario, per il Latitude 5285; dai risultati di E1 ed E3). Ramo `guida/wifi-itlwm` (`3f5ca33`) da `guida/metal-intel` (D), **non unito**. `HML_RETE=wifi` in `chiavetta-intel.sh`: `M27_NET`, `M27_NET_URE`, `M27_NET_AXEN` e itlwm 2.3.0 (sha256 fisso, reti d'esempio degli autori tolte); si ferma se itlwm ha simboli aperti o se la collezione arriva all'area dei registri. Corredo da 22 a 24 caricatori (`…_retewifi`, solo portatili `59160000`). `hwprobe/igpu.py` `wifi_itlwm()`: dalla 7260 alla 8265. La guida chiede rete e password (WPA/WPA2 o aperta) prima del disco; `anathema/wifi-rete.py` le mette nella collezione **del solo disco di destinazione**, stessa grandezza, senza passare dall'area di lavoro. Senza Apple: `build-iso` `51622396809` (607 test, ISO buona), `prova-metal-live` `51622401728` (rete nel disco finto, nessuna traccia della password altrove), `prova-memoria-kbl` `51622397872`. **Mai provati:** la collezione vera con driver Intel e itlwm insieme, e itlwm con una scheda vera. Per cambiare rete si reinstalla (HeliPort non c'è). `chiavetta-completa` lanciata dal ramo con `iso_da=51622396809` e `driver_intel` (licenze Apple accettate dal proprietario in chat): `51624752135` **riuscita** in 62 minuti: 24 caricatori, collezione con driver Intel, rete e itlwm di 30 MB senza simboli aperti in itlwm, collaudo su disco finto con Metal e una rete finta. Non ancora avviata, nemmeno in QEMU | **finito**: chiavetta pronta (`51624752135`), da provare in QEMU e sul PC vero |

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
(mette `built-in` e `AAPL,slot-name` sulla scheda in `probe`, commit `32b6e8f`), `.github/workflows/prova-igpu-macos.yml`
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
