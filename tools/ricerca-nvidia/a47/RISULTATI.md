# GTX 1660 6 GB (Turing TU116) sotto macOS 27 con la live: ricerca A47

Scritto il 30/12. Solo ricerca: la live non cambia, nessuna run di costruzione della live. I repository degli altri
(summythq/anathema, summythq/anathema-drivers) sono stati letti con cloni anonimi, senza scrivere nulla da loro.
Nessun firmware NVIDIA, nessun kext e nessun file di Apple in questo ramo: solo testo, uno script di collegamento e un
workflow che costruisce senza firmware.

Versioni lette:

| Cosa | Commit | Note |
|---|---|---|
| Anathema 0.1.5 (la nostra 1.13) | `070cf06` (`070cf06ac279470e83da11e4fde85b65909a51d5`) | sottomodulo `tools/m27/kext` = `8ed6c7ab9131c6e7f10e00d8c0ada2c5ffdf5a9f` |
| Anathema `main` del 29/12 | `4cd2366` | stesso sottomodulo `8ed6c7a` |
| anathema-drivers `main` | `3084f2a` | dopo `8ed6c7a` solo due commit sul Wi-Fi |
| PR #474 di Anathema, aperta | `4c8b89a` (ramo `agent/nvclean-turing-desktop`) | la scrivania disegnata dalla scheda sulla GTX 1650 |

## 0. In breve

- **Sì, NVClean è fatto proprio per questa famiglia.** Riconosce le Turing per numero di dispositivo `10de:1e00`-`21ff`
  (`NVClean/src/nvos/family.c`, riga 142): la GTX 1660 (`10de:2184`; la 1660 SUPER è `21c4`, la 1660 Ti `2182`) ci
  sta dentro. La scheda su cui è stato scritto e provato è una GTX 1650 con lo **stesso chip TU116** (`10de:2188`),
  4 GB, su un Ryzen 5 5500 con scheda madre A520, collegata in DisplayPort.
- **Cosa funziona oggi su quella GTX 1650 (pochi avvii, un solo PC):** schermo alla risoluzione vera (1920x1080 a
  144 Hz), i test della GPU del driver, Vulkan con NVK, **Metal per i singoli programmi che lo chiedono** (150 controlli su
  150, un avvio). La **scrivania disegnata dalla scheda** c'è solo nella PR #474, non unita e con modifiche alla cache
  di sistema. Senza la PR la scrivania la disegna il processore, ma alla risoluzione giusta.
- **Non è nel download di Anathema** (né 0.1.5 né `main`): il motore della collezione (`anathema-core`, `kc.rs`) non
  conosce NVClean e il passo 70 nemmeno. Però **si costruisce su Linux** e lo abbiamo costruito (in locale, e con il
  workflow `prova-nvclean-a47`, § 3).
- **Firmware:** serve `gsp_tu10x.bin` più `ucodes_tu10x.bin` **della versione 620.70.06 esatta** (impronte fissate nel
  driver). Si prendono solo dal pacchetto ufficiale NVIDIA di quella versione, sul PC dell'amico, mai nel nostro repository.
- **Tahoe (macOS 26) no:** Apple non ha mai fatto driver per Turing e NVClean è solo per macOS 27.3 sotto Anathema.
  Su Tahoe la GTX 1660 resta senza accelerazione.
- **Consiglio:** non aspettare Anathema, che su NVClean è ferma dal 24/12. Si prende NVClean in un nostro ramo di prova,
  come facciamo con i driver Intel, un passo alla volta e sempre con la prova «una sola partenza» (`xkc-try.bin`). Prima
  il solo schermo, poi Metal per i programmi, la scrivania sulla scheda per ultima.

## 1. NVClean e il Metal nub oggi

### 1.1 Dove sta e com'è fatto

Tutto nel sottomodulo `tools/m27/kext` (repository `summythq/anathema-drivers`, commit `8ed6c7a` per 0.1.5):

- `NVClean/`: il driver. `src/rm`, `src/uapi`, `build/nvrm.mk` e `build/nvkms.mk` compilano il **resource manager
  aperto di NVIDIA** (open-gpu-kernel-modules, tag `620.70.06`) e il suo nucleo del modeset. `src/nvos/` è lo strato del
  sistema scritto da loro (memoria, interrupt, firmware, test della GPU), `src/kext/` è la parte IOKit: `NVCleanFB` (un
  `IOFramebuffer`), il client per i programmi (`AnathemaGPU`, `gpuclient.cpp`), il registro su disco (`persist.cpp`), la
  schermata di panic (`panic.cpp`), il passaggio dei fotogrammi (`scanpipe.cpp`, `cardcopy.cpp`). Documenti in
  `NVClean/README.md`, `HANDOFF.md` e `docs/` (in particolare `TU116-SMOKE.md`, `METAL-TU116.md`, `VULKAN-TU116.md`,
  `DESIGN.md`).
- `AnathemaMetalNub/`: un piccolo kext (30 KB) che pubblica un acceleratore **senza schermo** appeso a `IOResources`, con
  il nome del livello Metal di Anathema (`AnathemaMetal.bundle`, cartella `tools/m27/metal` del repository principale).
  Parte solo con `anametal=1`, e anche allora Metal lo danno solo ai programmi con `ANATHEMA_METAL=1` o elencati in
  `/Library/Preferences/net.summyt.anathema.metal.plist` (`AnathemaMetalNub/README.md`, `NVClean/docs/METAL-TU116.md`).
  La catena è: programma → Metal.framework → `AnathemaMetal.bundle` → `libanametal` → loader Vulkan → **NVK** (il driver
  Vulkan di Mesa, portato su macOS) → client `AnathemaGPU` di NVClean → scheda.
- `NVClean/tools/`: `fetch_firmware.sh` (firmware dal pacchetto NVIDIA), `agpu-smoke.c` (prova del client),
  `nvk/build.sh` (NVK per macOS costruito su Linux), `metal/build.sh` + `install.sh` + `run.sh` (livello Metal, installatore
  con «undo», test).
- Il workflow di Anathema `.github/workflows/kext-nvclean.yml` (nel repository principale) costruisce NVClean e il nub su
  Ubuntu 24.04 con `NVC_NO_FIRMWARE=1`, `anathema-kextld` e clang 18. Non fa nessuna collezione e nessun avvio.

Personalità (`NVClean/src/kext/Info.plist`): `NVCleanFB` prende ogni dispositivo PCI `10de` di classe `0x03xxxx`
(punteggio 61000); `NVCleanRender` le schede senza uscite (classe `0x0302`). Librerie: IOACPIFamily, IOGraphicsFamily,
IOPCIFamily e le KPI. Il driver controlla da solo il kernel: **parte solo su Darwin 27.3** (`src/kext/gpu.cpp`, righe
393-397; `nvc_anykernel=1` salta il controllo). La nostra copia è 26C62 con il kernel di 26C60 (xnu-13432.61.2): va bene.

### 1.2 Schede dichiarate

`NVClean/README.md` (tabella «Family») e `src/nvos/family.c`:

| Famiglia | Schede | Firmware | Stato dichiarato |
|---|---|---|---|
| **Turing TU10x/TU11x** | GTX 16, RTX 20 (`10de:1e00`-`21ff`) | `gsp_tu10x`, `ucodes_tu10x` | display, test della GPU, client, Vulkan, Metal: **sulla sola GTX 1650 (TU116)** |
| Blackwell GB20x | RTX 50 | `gsp_ga10x`, `ucodes_ga10x` | in una macchina virtuale con RTX 5060 Ti |
| Ampere GA107 | RTX 3050 Ti Laptop | come Blackwell | in macchina virtuale, senza uscite |
| altre Ampere, Ada | RTX 30, 40 | come Blackwell | rifiutate senza `nvc_untested=1` |

Quindi la RTX 3070 del README di Anathema è una prova in macchina virtuale (nota `PROGRESS.md` del loro `main`), mentre
**la famiglia della GTX 1660 è proprio quella con più prove su hardware vero**. Le differenze dalla scheda provata:
6 GB di memoria invece di 4, uscite di solito DisplayPort + HDMI + DVI (provato solo DisplayPort), PC diverso
(Intel o AMD, scheda madre diversa), macOS 26C62 invece della 26C5056a.

### 1.3 Stato, pezzo per pezzo

Dai documenti di `8ed6c7a` (`NVClean/README.md`, `HANDOFF.md`, `docs/*.md`) e dalla PR #474:

| Pezzo | Stato sulla GTX 1650 (TU116) | Dove |
|---|---|---|
| Presa della scheda, BAR, finestre PCI | sì; controlla che ogni BAR stia in una finestra `_CRS` e fuori da MCFG, altrimenti non avvia la GPU e lascia la schermata d'avvio | `docs/DESIGN.md` righe 100-111 |
| GSP (firmware) e resource manager | sì, «GSP up», test della BAR1 riuscito | `TU116-SMOKE.md`, `HANDOFF.md` |
| Memoria video, canali, copie | sì: test interni `nvc_gputest=1` (9 su 9) e `=3` (11 su 11, anche il guasto voluto); copie fino a 13,4 GB/s da e verso la RAM, 49 GB/s dentro la scheda | README «The GPU test», `docs/COPY-SPEED.md` |
| Display, modeset | sì: 1920x1080 a 143,98 Hz su DisplayPort, «lit» in 7,4-15 s; più avvii, uno a freddo | `HANDOFF.md` «The display, in detail» |
| Accelerazione 2D/3D dal kernel | 3D clear, programma di calcolo e copie verificati dal driver stesso | `src/nvos/gputest.c` |
| Client per i programmi (`AnathemaGPU`, interfaccia 1.2) | `agpu-smoke` 168 su 168 (basics, limits, speed, race); **`fault` mai provato** su Turing | README «agpu-smoke on a card» |
| Vulkan (NVK) | 33 su 33 controlli, compreso un disegno, due avvii | `docs/VULKAN-TU116.md` |
| **Metal per i singoli programmi** (nub + `anametal=1`) | **150 su 150, un avvio** (23/12): calcolo 39, interfaccia 43, disegno 54, finestra a 15,6 fotogrammi al secondo | `docs/METAL-TU116.md` |
| **Scrivania disegnata dalla scheda** (Metal per WindowServer) | solo PR #474: GTX 1650, 26C5056a, quattro avvii, 47-76 fotogrammi al secondo, cursore e vblank della scheda; per 26C62 **solo QEMU con una scheda finta** | PR #474, `docs/DESKTOP-TU116.md`, `docs/26C62.md` del ramo |
| Sospensione, più monitor, hot-plug, cambio di risoluzione, HDMI, `cpus=1` | mai provati | `HANDOFF.md` «What has not been shown» |

Note importanti:

- **Le prove sulla scheda sono di build diverse da quella di 0.1.5.** Il driver si identifica con un «build id» (hash
  dei sorgenti, `build.sh` riga 73). L'ho ricalcolato commit per commit nella storia di anathema-drivers:

  | Commit di anathema-drivers | Build id di NVClean | Sulla GTX 1650 |
  |---|---|---|
  | `c84bc93`, `ecd7291`, **`39f8921`** (22-23/12, con AnathemaMetalNub) | **`e8c5e9b21160`** | **sì**: scrivania, `agpu-smoke` 168/168, NVK 33/33, **Metal 150/150** |
  | dodici commit dopo (Ampere, ordine di chiusura, «twins», blocchi di IOKit) | vari | no (solo RTX 3070/3050 Ti in macchina virtuale) |
  | **`8ed6c7a`** (= `b5a1c2c`, quella di **0.1.5**) | **`8bb09f9e9fb8`** | **mai avviato su una Turing vera** |
  | PR #474 `4c8b89a` | `cd80567ed904` | no: solo computer di costruzione e QEMU con 26C62 (le build `bdb574dc781c` e `96e1b1663713` della stessa PR sì, ma su 26C5056a) |

  Per la prima prova conviene quindi **`39f8921` (e8c5e9b21160 + nub)**, cioè esattamente quello avviato sulla scheda;
  `8ed6c7a` ha correzioni in più (un blocco per sempre in `r2test`, chiusura in ordine, un controllo più stretto) ma
  nessun avvio su Turing.
- **Un panic una volta** sulla GTX 1650 (issue summythq/anathema#430, aperta): attesa di un interrupt fra processori
  scaduta dopo 70 ms, 42,7 s dopo la partenza, causa sconosciuta, sospettato il TPM del Ryzen; non ripetuto.
- **Regola degli autori prima di darlo ad altri** (README «Before anyone else runs it»): nessuna build con il client della
  GPU più vecchio dell'interfaccia 1.2 può arrivare ad altri. `39f8921` e `8ed6c7a` sono tutte e due all'1.2
  (`docs/GPU-INTERFACE.md`, riga 1). Per le prime prove del solo schermo conviene comunque `nvc_gpuclient=0` (il client
  si apre solo a root e WindowServer).
- **Clean room:** NVClean è MIT e scritto senza leggere un altro driver NVIDIA (quello di NullMoth, licenza PolyForm
  Noncommercial). Noi non scriviamo codice dentro NVClean e non leggiamo quell'altro progetto: lo costruiamo e basta.
- **Cosa manca per Anathema stessa** (`HANDOFF.md` «Put it in a kext collection» e «What to do next», `docs/PLAN-STATUS.md`
  del loro `main`): NVClean non è in `OPTIONAL_KEXTS` di `crates/anathema-core/src/kc.rs` (a `070cf06` e a `4cd2366` ci
  sono 14 kext, nessun NVIDIA), quindi né il loro installatore né `try-driver.sh` lo mettono nella collezione; la PR #474
  lo aggiunge ma è aperta dal 23/12 e «non da unire così com'è». Ultimo commit su NVClean: `b5a1c2c` del 24/12.

### 1.4 Licenze

- File di NVClean e di AnathemaMetalNub: **MIT** (`NVClean/LICENSE`, «Copyright (c) 2026 the nvclean authors»; `LICENSE`
  del repository dei driver, «Anathema contributors»).
- Sorgenti NVIDIA open-gpu-kernel-modules 620.70.06: **doppia MIT/GPL-2.0, usati come MIT** (`THIRD_PARTY.md` del
  repository principale, sezione «NVIDIA open GPU kernel modules and GSP firmware (NVClean)»). Si scaricano alla
  costruzione, non sono in nessun repository.
- MacKernelSDK (acidanthera), commit `3f750085…`, solo intestazioni per compilare.
- Firmware GSP: licenza NVIDIA, non aperta (§ 2).
- NVK, Mesa, LLVM, loader Vulkan per la parte Metal: licenze aperte loro (MIT e simili, `THIRD_PARTY.md`); per costruire il
  livello Metal serve però **l'SDK di macOS di Apple** (`NVClean/tools/metal/build.sh`, variabile `SDK`), come per i
  nostri pezzi Metal Intel.

## 2. Il firmware GSP

- **Cosa serve:** per Turing `gsp_tu10x.bin` (16.692.112 byte) e `ucodes_tu10x.bin` (12.532.480 byte), con le impronte
  fissate in `NVClean/src/nvos/firmware.c` (righe 28-33) e in `tools/fetch_firmware.sh`:
  `92af243e…9bacc10a18fd38342cddeaf83fd8` e `db482009…59b645ea9b987d0f6f14f4567a4f`. **Un file diverso viene rifiutato
  prima che la GPU lo veda** («REFUSED: SHA-256 …»). Il firmware deve essere della stessa versione del resource manager
  (620.70.06): quello di linux-firmware, fatto per nouveau con altre versioni, **non va bene** anche se ha i file con
  nomi simili (non l'ho potuto rileggere qui: kernel.org è bloccato dal proxy, ma le impronte fissate bastano a escluderlo).
- **Da dove si prende in modo lecito:** solo dal pacchetto ufficiale per Linux `NVIDIA-Linux-x86_64-620.70.06.run`
  (`https://download.nvidia.com/XFree86/Linux-x86_64/620.70.06/`, impronta del pacchetto
  `29118e3abd08c07559bcca3d9c76238d039490af0362a2e5bcfcbe7204afd4b1`). `fetch_firmware.sh` lo scarica, lo controlla,
  estrae i quattro file e la licenza (`NVIDIA-Driver-License.txt`) e controlla di nuovo le impronte.
- **Licenza:** NVIDIA Driver License Agreement (25 febbraio 2025). Secondo `THIRD_PARTY.md` di Anathema la sezione
  1.1(d) permette di ridistribuirlo solo per sistemi con kernel sotto licenza open source approvata OSI, file non
  modificati e con la licenza data a chi lo riceve. La scelta di Anathema: **le build distribuite non contengono
  firmware** (`NVC_NO_FIRMWARE=1`); il firmware si scarica sul computer dell'utente, con l'impronta fissata e la licenza
  mostrata. Una build fatta da sé per i propri computer può averlo dentro (è la scelta predefinita di `build.sh`).
  **Per noi:** mai nel repository, mai negli artifact; si scarica sul PC dell'amico, dalla live, dopo avergli mostrato la
  licenza NVIDIA (un «accetto» suo, come per le licenze Apple).
- **Come lo carica NVClean con `NVC_NO_FIRMWARE=1`:** il kext non ha immagini dentro (`build.sh` lo controlla: nessun
  `incbin`) e legge `gsp_tu10x.bin` e `ucodes_tu10x.bin` da **`/private/var/db/nvclean/`** sul disco di macOS
  (`src/nvos/firmware.c` righe 9-10, 34 e `load_file` da riga 161), con il filo di avvio che prima aspetta fino a 30 s
  che il volume accetti scritture (`src/kext/persist.cpp` righe 665-690, `mk.cpp` riga 764). Se manca un file o
  l'impronta è sbagliata lo scrive nel registro e **lascia la schermata d'avvio** (nessun danno).
- **Come lo mettiamo noi:** nelle installazioni di Anathema `/private/var/db` sta nel volume `M27` (la live ci scrive
  già: `accesso-macos.py` cambia `/private/var/db/dslocal/...` con `anathema-media apfs-edit`). Quindi la live può fare,
  dopo aver scritto macOS 27: `apfs-edit … --volume M27 mkdir /private/var/db/nvclean` e `put` dei due file (root:wheel,
  644) più la licenza accanto, e rileggerli con `stat`. Niente da fare dentro macOS.

## 3. Costruirlo con un nostro workflow e metterlo nella collezione

### 3.1 La costruzione: si può, verificato

- **In locale nel contenitore** (Anathema `070cf06` + driver `8ed6c7a`, clang 18, `NVC_NO_FIRMWARE=1`): tutti i controlli
  di `build.sh` passano (hostcheck, synccheck, scancheck, accelcheck, gputestcheck, clientcheck come Turing e Ampere;
  clientcheck ha avuto un errore saltuario di tempi, «a lock was held for 9.7 ms», ripetuto da solo e passato).
  `anathema-kextld` collega `NVClean`: **17.986.912 byte, 545 simboli importati, nessun `incbin`** (niente firmware).
  AnathemaMetalNub: 30.144 byte. In locale il controllo finale «build paths or names in the binary» si è fermato per
  falsi allarmi (il nome della macchina «vm» e l'utente «root» compaiono come parole dentro il codice NVIDIA): sulle
  macchine di GitHub (utente `runner`) non succede, come nel loro `kext-nvclean.yml`. Servono anche `libclang-rt-18-dev`
  (i controlli usano i sanitizer di clang).
- **Con il workflow `prova-nvclean-a47`** (`.github/workflows/prova-nvclean-a47.yml`, solo su questo ramo): due versioni
  dei driver (`8ed6c7a` di 0.1.5 e `39f8921` provata sulla scheda), costruzione senza firmware, il nub, poi il KDK 26C60
  da Apple (licenza accettata per le prove) e il **collegamento vero** con il `kcbuild.py` di 0.1.5
  (`tools/ricerca-nvidia/a47/kc-con-nvclean.sh`, come `kc-con-amd.sh`). **Riuscita** (run `52749239154`), risultati
  in § 3.4.

### 3.2 Come entra nella collezione (come per Intel)

La nostra strada per i driver Intel (`tools/ricerca-igpu/chiavetta-intel.sh`, usata dalla live in
`costruisci-in-alpine.sh intel` e `corredo`) va bene così com'è, con una cartella in più:

1. compilare (o prendere già compilati dal nostro workflow) `NVClean.kext` con `NVC_NO_FIRMWARE=1` e
   `AnathemaMetalNub.kext`, alla versione fissata dei driver;
2. nel passo 70 di 0.1.5 (`tools/m27/r273/pipeline/70-stick-portable.sh`, righe 442-459) aggiungere `--ext "$NVIDIA_EXT"`
   accanto a `--ext "$S/ext_ana"` e le radici `net.summyt.anathema.nvclean` (e `net.summyt.anathema.metalnub`), con lo
   stesso `sed` controllato che `chiavetta-intel.sh` fa per `INTEL_EXT` (righe 295-299);
3. il passo 70 si ferma da solo se un simbolo di un nostro kext resta aperto (`need_resolved … "'net\.summyt\."`, riga
   462): NVClean ha l'id `net.summyt.anathema.nvclean`, quindi è controllato;
4. lista di fiducia: come per Intel si prende quella della collezione installata (`collezione-anathema.py lista`,
   `chiavetta-intel.sh` righe 383-460) e caricatore e collezione restano in coppia (0.1.5 con 0.1.5);
5. grandezza: la collezione deve finire sotto `0x6000000` (64 MB da `0x2000000`); NVClean senza firmware è circa 18 MB
   (con il firmware dentro sarebbero di più); Anathema riporta una collezione intera con NVClean di 44.261.440 byte
   (`docs/26C62.md` della PR #474). Su un PC con la sola GTX non servono i kext Intel. Con molti driver insieme va
   guardata (come già facciamo con `PLIST_RESERVE`).

### 3.3 Ostacoli

- **Kernel 27.3:** nessuno; NVClean è fatto per Darwin 27.3 e controlla le grandezze delle classi del KDK 27.3
  (`fb.cpp` righe 27-31).
- **Firme:** nessuna per il kext: sotto Anathema i kext stanno nella collezione e nessuno ne controlla la firma
  (`HANDOFF.md` «Security notes»). Le librerie della parte Metal (NVK, `libanametal`, il bundle) sono firmate «ad hoc»
  e su 26C5056a una libreria senza firma viene uccisa (`METAL-TU116.md` «Found on the way»): il loro `build.sh` lo fa già.
- **Lista di fiducia e AnathemaAMFI:** valgono per i programmi, non per i kext; NVClean non c'entra. La parte Metal
  carica librerie fuori dalla lista dentro i programmi che chiedono Metal: Anathema l'ha fatto girare su 26C62 in
  macchina virtuale (RTX 3050 Ti, `README.md` di NVClean) e la PR #474 anche con la lista (QEMU). Non usa
  `DYLD_INSERT_LIBRARIES` (che con la lista non va più, § 3.5c di STATO), ma `MetalPluginName`, quindi non ha il nostro
  problema dell'adattatore Intel. Da verificare sul PC.
- **Il livello Metal e NVK** (fase 4) si costruiscono su Linux ma vogliono l'**SDK di macOS** e una costruzione lunga di
  LLVM per macOS (`tools/metal/build.sh`, «the first run builds LLVM for macOS and takes long») e di Mesa
  (`tools/nvk/build.sh`, 2 GB). Fattibile in un workflow, con la cache. Il loro installatore `metal/i` a `39f8921`
  **accetta solo la 26C5056a** (`METAL-TU116.md` «Installing it»); quello della PR #474 conosce anche 26C62
  (`tools/metal/install.sh` riga 11: `WANT=26C5056a 26C62`).
- **Scrivania sulla scheda (PR #474):** cambia due punti della cache condivisa (CoreDisplay; per 26C62 la posizione
  127225696 è **la stessa di fix40** che `metal-iop.py` già conosce) e riconosce solo la cache con l'impronta di un
  `main` preciso di Anathema: con una cache fatta da 0.1.5 l'impronta sarà diversa e il loro `card/i` chiede di
  accettarla a mano (`install SUM`). È la parte più delicata: per ultima.
- **anathema-core non conosce NVClean:** per noi non importa, usiamo il passo 70 con `--ext` come per Intel.

### 3.4 Risultati del workflow (run `52749239154`, riuscita, circa 10 minuti per versione)

Tutte e due le versioni si costruiscono senza firmware e si collegano senza simboli aperti:

| | driver `8ed6c7a` (0.1.5) | driver `39f8921` (provato sulla GTX 1650) |
|---|---|---|
| build id ricalcolato | `8bb09f9e9fb8` | **`e8c5e9b21160`**, lo stesso delle prove sulla scheda |
| controlli di `build.sh` (modello di RM e GPU) | tutti passati, anche clientcheck come Turing, Ampere e GB20x | tutti passati |
| `NVClean` (eseguibile) | 17.986.912 byte, 545 simboli importati, sha256 `84c03ea5…a839e6c2` (uguale alla costruzione in locale) | 17.928.728 byte, 544 importati, sha256 `eba988e4…d762f` |
| firmware dentro | nessuno (0 `incbin`, «no NVIDIA firmware inside») | nessuno |
| sorgenti NVIDIA / MacKernelSDK | `620.70.06` / `3f750085…` | uguali |
| `AnathemaMetalNub` | 30.144 byte, sha256 `f1e08fc5…eea4f6` | identico |
| collegamento con il KDK 26C60 e `kcbuild.py` di 0.1.5 | uscita 0; NVClean 16,1 MB nella collezione; collezione senza i kext di Anathema 27.172.928 byte | uscita 0; 16,0 MB; 27.123.776 byte |
| simboli non risolti | **nessuno nei nostri kext**; solo i 3 soliti di AMFI dei kext di Apple (IOAcceleratorFamily2, IONVMeFamily, IOUSBHostFamily), che anche Anathema vede («3 unresolved AMFI symbols as usual», `TU116-SMOKE.md`) | uguale |
| importazioni fuori dalle KPI | 3, solo avvisi: `_iso_font`, `_debug_buf_ptr`, `_debug_buf_base` (il carattere per la schermata di panic e il registro del kernel); kcbuild le risolve dal kernel | uguale |

Quindi **la parte «kernel» per la fase 2 è pronta da mettere in una collezione di prova**: con i kext di Anathema la
collezione cresce ancora; Anathema riporta 44.261.440 byte per una collezione intera con NVClean (`docs/26C62.md` della
PR #474), sotto il limite di 64 MB, ma con i driver Intel o Wi-Fi insieme va misurata. Manca
solo farlo nel passo 70 vero, con la lista di fiducia della copia (§ 3.2), e provarlo nel simulatore senza scheda
(§ 4, punto 3).

## 4. Provarlo senza la scheda

GitHub non ha GPU e QEMU non può imitare una Turing: il resource manager e il GSP girano solo su una scheda vera.
Quello che si può fare senza scheda:

1. **Costruzione e controlli sul computer di costruzione** (fatto, § 3): i test di NVClean girano su un modello del
   resource manager e della GPU, come Turing e come Blackwell (`build.sh` righe 39-52).
2. **Collegamento statico nella collezione** (workflow `prova-nvclean-a47`): simboli risolti, grandezza.
3. **Avvio senza scheda NVIDIA** nel nostro simulatore QEMU con una collezione che contiene NVClean: dimostra solo che
   la collezione parte e che NVClean, senza dispositivo `10de`, non fa niente (Anathema: «NVClean silent (no lines), boot
   reached userspace», `TU116-SMOKE.md`). È quello che serve prima di ogni prova sul PC. Si può fare con le nostre prove
   QEMU (per esempio la strada di `prova-amd-avvio` o del simulatore Intel, con la copia cifrata), con `nvc=0` e senza.
4. **Dispositivo finto**: NVClean ha un gancio di prova, `nvc_mock=1`, per un dispositivo NVIDIA finto in QEMU (BAR e
   identificazione PCI, niente GSP, niente motore del display): prova il proprio test della BAR1, il passaggio della
   schermata d'avvio, i fallimenti e i blocchi voluti (`nvc_mock_fail=`, `nvc_mock_hang=`; README «Boot arguments»).
   **Il dispositivo QEMU «nv-mock» però non è pubblico** («a private test variant», `HANDOFF.md`). Si potrebbe scrivere
   un nostro dispositivo QEMU che risponda a `10de:2184` con le BAR giuste, sul modello di `tools/simulatore-amd/hml-amd.c`,
   ma con `nvc_mock=1` NVClean salta tutto il codice NVIDIA: dice poco sulla scheda vera. **Non lo consiglio** come primo
   passo.

Quindi la prova vera è solo sul PC. Modo sicuro «una sola partenza», come «Processori → prova» (A38, § 3.10) e come
`prova-rx570.sh` di C (ramo `prova/c7-rx570-rom` `694f145`, `tools/ricerca-amd/pc-b85/radice/usr/local/hackmate/prova-rx570.sh`):

- La collezione stabile `\anathema\xkc.bin` e `\anathema\xargs.txt` **non si toccano mai**.
- La collezione con NVClean va in `\anathema\xkc-try.bin`, gli argomenti di prova in `\anathema\xargs-try.txt`. Il
  caricatore 0.1.5 li rinomina in `xkc-tried.bin`/`xargs-tried.txt` **prima** di partire, li usa una volta, e la
  partenza dopo torna da sola a quelli stabili (`docs/boot-report.md` di 0.1.5, righe 177-182). Registro del caricatore in
  `\anathema\boot-try.log`, confronto con `tools/boot_compare.py`.
- Con `\anathema\xreport` (rapporto e riavvio da solo dopo un panic) e `\anathema\xwatchdog-try` (riavvio sempre dopo N
  secondi, come i 1200 di `prova-rx570.sh`).
- **NVClean ha in più il suo registro che sopravvive ai reset**: `/private/var/db/nvclean.state` (32 KB di testo: stadio,
  errori, ultimi passi), `nvclean.prev.state`, `nvclean.history` (una riga per avvio, `DIED` se un avvio si è fermato) e,
  con i test, `nvclean.gpu`. Si leggono **dalla live** con `apfs-edit … --volume M27 get` (come fa già
  `prova-metal-live/prova.sh`), oppure da macOS con `cat`. Contengono indirizzi PCI e del kernel: si guardano prima di
  pubblicarli, e nel repository vanno solo riassunti.
- NVClean si protegge da solo: dopo **due avvii di fila non finiti** con la stessa build lascia stare la scheda per un
  avvio (`README.md` «What it logs»); `nvc_timeout` (100 s) rimette la schermata d'avvio se la partenza non finisce;
  durante un panic disegna lui il testo sullo schermo e aspetta 60 s (`nvc_panicwait`) per la foto.
- Il modo più semplice da fare dalla live, senza Terminale di macOS: una voce «Prova la scheda NVIDIA (una volta)» che
  scrive `xkc-try.bin`, `xargs-try.txt`, `xreport` e `xwatchdog-try` nella partizione EFI del disco di macOS (FAT,
  facile da Linux), poi al ritorno nella live legge `boot-try.log` e i file `nvclean.*` e li salva sulla chiavetta. In
  alternativa uno script `prova-nvidia.sh` in macOS come `prova-rx570.sh` (stessi controlli: scheda `10de:21xx`
  presente, impronta della collezione, posto libero, «SI» scritto da chi è al PC).

## 5. Rischi sul PC vero e come evitarli

| Rischio | Quanto | Come evitarlo |
|---|---|---|
| Schermo nero o fermo durante la partenza | normale fino a ~15 s (fino a 100 s al massimo) | filmare; aspettare; `nvc_timeout` rimette la schermata d'avvio |
| Blocco totale o reset durante la partenza | possibile (sulla GTX 1650 è successo più volte durante lo sviluppo, `HANDOFF.md` «What went wrong on the way») | prova «una sola partenza»: spegnere col tasto (o reset), la partenza dopo è quella stabile; registro `nvclean.state` già su disco prima di ogni stadio |
| Panic | raro (#430, una volta) | `xreport`, `nvc_panicwait`, foto dello schermo |
| PC che si resetta appena il GSP tocca le BAR | visto sul PC di sviluppo con «Above 4G Decoding» spento | **Above 4G Decoding acceso** nel BIOS (`docs/DESCRIPTION.md` righe 100-108) |
| BAR3 messa da macOS sopra la configurazione PCI (MCFG) | risolto in Anathema (#165, `AnathemaACPIPlatform`), presente in 0.1.5 | il driver lo controlla e in quel caso non avvia la GPU |
| BAR troppo grandi (Resizable BAR) | la GTX 1660 non ha ReBAR; il caricatore 0.1.5 rimpicciolisce comunque ogni BAR video oltre 256 MB (`crates/anathema-xboot/src/rebar.rs`) | ReBAR spento se il BIOS lo offre |
| File system rovinato da un reset | possibile («Use a test installation», `HANDOFF.md`) | macOS 27 su un disco di prova, niente dati dell'amico lì |
| Niente ritorno indietro | no: il caricatore torna da solo alla collezione stabile; se anche quella desse problemi, `nvc=0` in `xargs.txt` dalla live lascia la scheda al driver della schermata d'avvio | |
| La scheda «rovinata» | no: il driver non scrive VBIOS, EEPROM, fusibili, orologi, tensioni o ventole (`TU116-SMOKE.md` «Why it is safe») | |
| HDMI 2.0 o monitor strani | HDMI mai provato | DisplayPort se c'è; altrimenti `nvc_60hz=1` (1920x1080 a 60 Hz, senza lo «scrambling» dell'HDMI 2.0) |
| Accesso della scheda alla memoria | il driver gira con `dart=0` (niente IOMMU), come tutta 0.1.5 | nessuno in pratica; da sapere |

Cosa deve fare chi sta al PC (prima della prima prova):

- **BIOS:** avvio solo UEFI, **CSM spento** (serve la GOP della scheda: tutte le GTX 1660 l'hanno), Secure Boot spento,
  **Above 4G Decoding acceso**, Resizable BAR spento (se c'è), scheda nello slot x16 principale, uscita video primaria =
  PCIe/PEG (non la grafica integrata).
- **Monitor collegato alla GTX**, meglio in **DisplayPort** (l'unico provato), un solo monitor. La schermata d'avvio deve
  stare sulla GTX: NVClean è fatto per prenderla da lì (con il monitor sulla grafica integrata la strada non è provata).
- Grafica integrata (se il processore ce l'ha): per le prime prove meglio **spenta** nel BIOS o almeno senza monitor; i
  driver Intel non vanno messi nella stessa collezione di prova.
- macOS 27 installato con la live **su un disco di prova**, prima senza NVClean: deve già arrivare alla scrivania con lo
  schermo della GOP (il driver di Apple della schermata d'avvio funziona anche senza NVClean, a bassa risoluzione).
- Durante ogni prova: filmare lo schermo dall'accensione, non toccare per il tempo indicato, poi spegnere col tasto se
  resta fermo; tornare nella live per salvare i registri.

## 6. Piano a fasi e fattibilità

| Fase | Cosa | Dove | Fattibilità |
|---|---|---|---|
| 0 | Costruzione senza firmware, controlli, collegamento con il KDK (questo ramo) | GitHub | fatta (§ 3, § 7) |
| 1 | Dati dal PC: rapporto della live; installazione di macOS 27 senza NVClean | PC | sicura |
| 2 | Collezione di prova con NVClean (`39f8921`, e8c5e9b21160) come `xkc-try.bin`, firmware in `/private/var/db/nvclean/` dalla live; quattro partenze come `TU116-SMOKE.md`: `nvc=0`; `nvc_gsponly=1 nvc_sync=1`; schermo (`nvc_gpuclient=0`); di nuovo a freddo | PC + live | **buona**: stesso chip e stesso codice della scheda provata; incognite: scheda madre, HDMI/DVI, 26C62, 6 GB |
| 3 | Test della GPU nel driver: `nvc_gputest=1`, poi `nvc_gputest=3` | PC | buona, se la fase 2 va |
| 4 | Metal per i singoli programmi: nub e `anametal=1` nella collezione, NVK e `AnathemaMetal.bundle` messi nel volume M27 dalla live (oppure con `metal/i` da macOS), costruiti in un workflow con l'SDK di Apple; prova con il loro `m` | GitHub + PC | media: lavoro di costruzione lungo, installatore da adattare a 26C62 (la PR #474 lo fa già) |
| 5 | Scrivania disegnata dalla scheda (PR #474: `nvc_pipe=1 anametal=1 anaiop=1 kernel_stack_pages=8` + cache cambiata + guardiano) | PC | bassa per ora: mai su una scheda con 26C62, impronte della cache di `main` e non di 0.1.5; aspettare o portarla con calma |
| 6 | Se tutto va: collezione con NVClean come stabile (la vecchia tenuta), voce nella live «Driver NVIDIA (sperimentale)» scelta dagli ID `10de:1e00`-`21ff` di `hwprobe` (oggi `hwprobe/checks.py` dà per le NVIDIA l'avviso «gpu-unsupported», che lascia comunque installare) | live (C) | dopo |

**Aspettare Anathema o prenderlo noi?** Prenderlo noi in un ramo di prova. Motivi: NVClean è MIT e si costruisce su
Linux alla versione fissata; la nostra pipeline sa già mettere kext nella collezione di 0.1.5 con la lista di fiducia
giusta; Anathema non lo ha nel motore né nell'installatore, la PR #474 è ferma dal 24/12 e nessun commit su NVClean dopo
quel giorno. Se Anathema lo pubblica in una versione futura, si passa alla loro strada cambiando solo da dove vengono i
kext. **Una sola cosa da non fare:** mettere il firmware nel repository o negli artifact, e dare a qualcuno una build con
il firmware dentro.

**Dati che servono dal PC dell'amico** (rapporto della live, salvato sulla chiavetta; niente numeri di serie):

- `lspci -nnk` intero, e in particolare la riga della scheda: ID (`10de:2184` GTX 1660, `21c4` SUPER, `2182` Ti),
  sottosistema (marca), driver Linux in uso (nouveau);
- `dmesg | grep -i -E 'nouveau|BAR|resiz'` (il nome del chip, per esempio «NVIDIA TU116», e dove il BIOS mette le BAR);
- processore e grafica integrata (modello, accesa o spenta), scheda madre e versione del BIOS, RAM;
- impostazioni del BIOS: CSM, Above 4G Decoding, Resizable BAR, uscita primaria, Secure Boot;
- monitor: modello, risoluzione, **con quale cavo e su quale uscita della GTX** (DisplayPort, HDMI, DVI);
- dischi: su quale disco libero si installa macOS 27 (gli altri staccati);
- scheda di rete (per sapere quale driver di Anathema serve).

**La VBIOS non serve:** il resource manager legge da solo quella della scheda; e `hml-salva-vbios` è fatto per le schede
AMD (vendor 1002), non per le NVIDIA.

## 7. Run e file di questo lavoro

| Run | Cosa | Esito |
|---|---|---|
| `52749239154` | `prova-nvclean-a47` (`ab89898`): costruzione senza firmware di NVClean e del nub con driver `8ed6c7a` e `39f8921`, collegamento con il KDK 26C60 e il `kcbuild.py` di 0.1.5 | **riuscita** (due lavori verdi, § 3.4) |
| — | costruzione in locale nel contenitore (0.1.5 + `8ed6c7a`) | NVClean e nub costruiti, stessa sha256 della run; solo il controllo dei nomi nel binario dà falsi allarmi in locale (§ 3.1) |

Dopo la run il workflow ha avuto una sola correzione, senza rilanciarlo (`[skip ci]`): l'uscita del collegamento ora si
prende da `PIPESTATUS` (la shell predefinita di GitHub non ha `pipefail`); nella run l'esito era comunque giusto
(«kcbuild: uscita 0», «nessun simbolo non risolto»).

File:

- `tools/ricerca-nvidia/a47/RISULTATI.md` (questo);
- `tools/ricerca-nvidia/a47/kc-con-nvclean.sh`: collegamento statico di NVClean e del nub nella collezione di 0.1.5;
- `.github/workflows/prova-nvclean-a47.yml`: costruzione senza firmware e collegamento (parte solo su questo ramo).
