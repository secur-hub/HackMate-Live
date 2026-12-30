# GTX 1660 del PC B85, fasi 4 e 5: Metal per i programmi e scrivania disegnata dalla scheda (ricerca A49)

Scritto il 30/12. Solo ricerca. La live non cambia e non c'è nessuna run di costruzione della live; il ramo
`prova/gtx1660` e le fasi 1-3 sono di D e qui non si toccano. I progetti degli altri (summythq/anathema,
summythq/anathema-drivers, la porta NVK del fork `destinal/anathema`) li ho letti con cloni anonimi. Nel ramo ci sono solo testo
e un workflow di prova. Nessun firmware NVIDIA, nessun file di Apple, nessun SDK di Apple.

Si parte da A47 (`prova/a47-nvidia` `40e755d`, `tools/ricerca-nvidia/a47/RISULTATI.md`): NVClean, firmware, fasi 0-3.

Versioni lette:

| Cosa | Commit | Note |
|---|---|---|
| Anathema 0.1.5 (la nostra 1.13) | `070cf06` | sottomodulo `tools/m27/kext` = anathema-drivers `8ed6c7a` |
| Anathema `main` del 23/12, «metal on tu116: 150 of 150» | **`29f6075`** (`29f6075083112d06bd0f26b8421f3523b81fbfcf`) | `tools/m27/kext` = **stesso albero** di anathema-drivers **`39f8921`** (`857cfda8`), `tools/m27/metal` quello provato sulla GTX 1650 |
| Anathema `main` di oggi | `4cd2366` | niente di nuovo su NVClean o Metal dal 24/12 |
| PR #474 di Anathema (aperta), ramo `agent/nvclean-turing-desktop` | **`4c8b89a`** | NVClean build `cd80567ed904`; base `70aa68f` del 24/12, cioè **prima** che `tools/m27/kext` diventasse un sottomodulo |
| Porta NVK (fork `destinal/anathema`) | `6ccd8ffe` (`agent/nvk-darwin`), `00d728f8` (`agent/nvk-stencil-bind`) | la prima va con 39f8921, la seconda con la PR #474 |

## 0. Risposte in breve

1. **Com'è fatto.** Quattro pezzi: (a) **AnathemaMetalNub**, un kext da 30 KB nella collezione, che con `anametal=1`
   pubblica un acceleratore senza schermo con `MetalPluginName`; (b) **AnathemaMetal.bundle** in
   `/System/Library/Extensions` (il «cancello» `gate.m` più `libanametal.dylib`: traduttore AIR → SPIR-V con LLVM 23
   dentro, e il runtime Metal sopra Vulkan); (c) il **caricatore Vulkan** di Khronos 1.4.363 in
   `/Library/Anathema/Vulkan/lib`; (d) **NVK** (Mesa, driver Vulkan per NVIDIA, con la porta del fork `destinal/anathema` che parla al
   client `AnathemaGPU` di NVClean) più il suo manifesto in `/usr/local/share/vulkan/icd.d/`. Dieci file in tutto, più
   il nub. **La versione di macOS la controlla solo l'installatore** (`sw_vers -buildVersion`): a `39f8921` accetta solo
   26C5056a, perché è l'unica provata sulla scheda; la PR #474 (commit **`cf5d4166`**) aggiunge 26C62, provata solo in
   macchina virtuale. In `39f8921` basta `sudo env METAL_FOR=26C62 sh .../metal/i`: il resto non cambia (§ 1.4).
2. **Senza SDK di Apple:** **NVK sì** (si costruisce su Linux con le intestazioni aperte di Darwin che porta Zig e
   intestazioni IOKit/CoreFoundation scritte da loro): **fatto nella nostra run, in 5 minuti**. **Il livello Metal no**:
   è Objective-C che estende la classe Metal di Apple e si collega a Foundation, Metal, IOKit, IOSurface, QuartzCore e
   AppKit, quindi vuole le intestazioni e le liste dei simboli dell'SDK. Strada lecita: **una macchina macOS di GitHub
   con Xcode** (l'SDK viene con Xcode, su un computer Apple, ed è già lì: non lo scarichiamo e non lo mettiamo da nessuna
   parte). Anathema stessa lo fa per i pezzi che vogliono l'SDK (`rt.yml`, `runs-on: macos-latest`), ma **nessun loro
   workflow costruisce il livello Metal o NVK**: li costruiscono a mano. Risultato della nostra prova in § 4.
3. **PR #474:** cambia **68 byte** della cache condivisa (`dyld_shared_cache_x86_64`): i primi 3 byte di
   `CoreDisplay::UseIOPresentment()` (toglie fix40, la stessa cosa del nostro `metal-iop.py`), un byte della classe dei
   framebuffer di marca sconosciuta (`01` → `02`), e le impronte delle due pagine. Sposta via
   `com.apple.CoreDisplay.plist` (fix39) e mette un guardiano (LaunchDaemon) che rimette tutto com'era se la scrivania non
   arriva. **Il rischio vero: la cache cambiata vale per tutte le partenze, non solo per quella di prova.** Va provata per
   ultima, dopo che le fasi 2-4 sono passate, con la copia della cache originale salvata anche sulla chiavetta (§ 3).
4. **Prova senza scheda:** sì, in parte, senza nessuna copia di macOS. Run `52786497816`: NVK su Linux **riuscito**;
   NVClean e nub della PR #474 dentro i driver di 0.1.5 **riusciti** (build id `cd80567ed904` identico a quello della
   PR, tutti i controlli, nessun firmware); `cachefix` della PR su file finti a forma di cache 26C62: **28 controlli su
   28**; sulla macchina macOS di GitHub l'SDK di Xcode 26.6 basta per LLVM 23.1.5 per macOS e il caricatore Vulkan
   (costruiti); il livello Metal stesso si è fermato per il bash vecchio di macOS (corretto) e il nuovo tentativo è in
   coda per mancanza di macchine macOS (§ 4.3).
5. **Piano:** § 5. Fattibilità onesta: **fase 4 media-buona** (stesso chip e stessi file della prova 150/150, ma
   26C62 al posto di 26C5056a, e serve qualcuno che apra il Terminale di macOS); **fase 5 bassa-media** (mai su una
   scheda con 26C62, cache di 0.1.5 mai vista dalla PR, cambiamento persistente).

## 1. Il loro Metal per NVIDIA

### 1.1 La catena

    programma con ANATHEMA_METAL=1 → Metal.framework → AnathemaMetal.bundle (cancello) → libanametal.dylib
        → caricatore Vulkan → NVK (libvulkan_nouveau.dylib) → client AnathemaGPU di NVClean → scheda
    tutto il resto, scrivania compresa → nessun dispositivo Metal, disegna il processore come prima

Metal trova un livello «plugin» solo se nel kernel c'è un acceleratore con la proprietà `MetalPluginName`. Per una
scheda che ha già uno schermo (la nostra) lo pubblica **AnathemaMetalNub**: si appende a `IOResources` (non alla
scheda), non ha funzioni di schermo, parte solo con esattamente `anametal=1` e all'avvio controlla che `IOService` e
`IOAccelerator` del kernel abbiano le grandezze con cui è stato compilato (`NVClean/docs/METAL-TU116.md` di `39f8921`).

### 1.2 I pezzi e dove vanno nel volume M27

Dalla lista `sums` che fa `NVClean/tools/metal/build.sh` (riga «add FILE NOME POSTO») e da `install.sh`:

| Pezzo | Dove nel volume di macOS | Da dove viene, licenza |
|---|---|---|
| `AnathemaMetalNub.kext` | nella **collezione** (come NVClean, con `--ext`), radice `net.summyt.anathema.metalnub` | anathema-drivers, MIT |
| `Info.plist`, `MacOS/AnathemaMetal` (cancello), `Frameworks/libanametal.dylib`, `Resources/LICENSES/{LLVM-LICENSE.TXT,SPIRV-Headers-LICENSE}` | `/System/Library/Extensions/AnathemaMetal.bundle/Contents/...` | `tools/m27/metal` di Anathema (MIT), LLVM 23.1.5 (Apache-2.0 con eccezione LLVM) collegato dentro, SPIRV-Headers (MIT) |
| `libvulkan.1.4.363.dylib` e il collegamento `libvulkan.1.dylib` → quello | `/Library/Anathema/Vulkan/lib/` | Vulkan-Loader 1.4.363 (Apache-2.0) |
| `libvulkan_nouveau.dylib` (NVK) | `/Library/Anathema/Vulkan/lib/` | Mesa `41b693e0` + porta del fork `destinal/anathema` (MIT) |
| `anathema_nvk_icd.x86_64.json` | `/usr/local/share/vulkan/icd.d/` | scritto da `build.sh` |
| licenze di caricatore e Mesa | `/Library/Anathema/Vulkan/LICENSES/` | |
| (facoltativo) `net.summyt.anathema.metal.plist`, array `Processes` | `/Library/Preferences/` | per dare Metal a un programma per nome invece che con `ANATHEMA_METAL=1` |

L'installatore (`metal/i`, cioè `install.sh`) gira **dentro macOS** con `sudo`: controlla le impronte, salva quello che
c'era in `/private/var/db/anathema-metal/old`, scrive ogni file accanto e poi lo sposta sopra (una libreria scritta
sopra se stessa tiene la firma vecchia e viene rifiutata), e con `undo` rimette tutto. Scrive in
`/System/Library/Extensions`, cosa possibile solo perché un'installazione di Anathema ha il volume di sistema già
scrivibile e senza sigillo (`mount -uw /`). Non spegne niente: nessun argomento di avvio, nessun SIP, nessun controllo
di firme. Le librerie hanno una firma «ad hoc» (su 27.3 una libreria senza firma viene uccisa, e dyld rifiuta una
libreria con la tabella dei nomi non allineata a 8: `build.sh` controlla tutti e due).

**Dalla live si può fare lo stesso senza macOS:** la nostra `metal-installa.py --radice` (Intel, § 3.4c di STATO) scrive
già file in `/System/Library/Extensions` del volume M27 con `anathema-media apfs-edit`, in una sola transazione. Al
posto del collegamento simbolico basta una copia di `libvulkan.1.4.363.dylib` col nome `libvulkan.1.dylib` (il cancello
e il runtime la cercano per percorso, `runtime/vk.mm` riga 40). L'installatore loro però ha `undo` e controlli già
provati sulla scheda: per la prima prova consiglio quello (§ 5).

### 1.3 Chi riceve Metal (il cancello, `runtime/gate.m`)

- con `anametal=1`: **solo** i programmi che lo chiedono (`ANATHEMA_METAL=1` nell'ambiente, o il nome nell'array
  `Processes` di `/Library/Preferences/net.summyt.anathema.metal.plist`); i processi della scrivania (loginwindow,
  Dock, SystemUIServer, WindowServer...) mai;
- WindowServer riceve Metal solo se c'è la «strada del display» (acceleratore con le uscite e `useIOP` non spento):
  è la fase 5;
- `ANATHEMA_METAL_VK=NVIDIA` sceglie il dispositivo Vulkan; i test lo mettono da soli.

Quindi con la fase 4 la scrivania resta disegnata dal processore come nella fase 2: il rischio per la scrivania è
basso, perché i processi del sistema non caricano neanche `libanametal`.

### 1.4 Versioni di macOS accettate, e cosa serve per 26C62

| | `39f8921` (provato 150/150 sulla GTX 1650) | PR #474 `4c8b89a` |
|---|---|---|
| `metal/install.sh` | `WANT=${METAL_FOR:-26C5056a}`: un solo valore | `WANT=${METAL_FOR:-26C5056a 26C62}` (commit **`cf5d4166`**, 24/12) |
| altre differenze dell'installatore | — | tre tentativi per file (`b71f63de`), comando `update` per cambiare pacchetto senza `undo`, `wipe` sicuro a metà di un `undo` |
| `metal/build.sh` | uguale | uguale |
| `metal/run.sh` (test) | 15 casi di disegno | in più `newtex` e `newtex reuse` (`3ffa7e0e`) |
| porta NVK | `6ccd8ffe` | `00d728f8` (`1ee33af2`: con `6ccd8ffe` NVK **si ferma su Turing con un'immagine di profondità con stencil**; ai programmi di prova di 39f8921 non è successo, alla scrivania sì) |
| `tools/m27/metal` (runtime) | quello di `29f6075` | + 14 file: nuove texture non aspettano la GPU (`bc7426e5`), IOSurface a righe di 16 byte (`017c2e59`), limiti di memoria (`a50f3ee7`) |
| `desktop/` (cache, guardiano) | non c'è | c'è, conosce 26C5056a e 26C62 |

**Perché solo 26C5056a:** non c'è un controllo tecnico, è prudenza. 26C5056a era la build su cui girava il PC di prova
della GTX 1650; l'installatore rifiuta ogni build non provata. Le cose che davvero dipendono dalla build sono
(a) il kernel, che deve essere 27.3 (NVClean e il nub lo controllano da soli; 26C62 parte con il kernel di 26C60, che va
bene, A47 § 1.1), e (b) l'interfaccia privata di `Metal.framework` che `libanametal` estende (`_MTLDevice`). Per (b) c'è
una prova: uno degli autori di Anathema ha fatto girare gli stessi test su **26C62** in macchina virtuale con una RTX 3050 Ti vera
(«39, 45 and 51 passed», `METAL-TU116.md`). Non è la nostra scheda, ma è il nostro macOS.

**Per accettare 26C62 servono quindi:** con `39f8921`, solo `sudo env METAL_FOR=26C62 sh /Volumes/NOME/metal/i` (oppure
la riga `WANT` di `cf5d4166`); niente altro da cambiare nei file. Sconsiglio di prendere per la fase 4 tutto il
pacchetto della PR: il suo NVClean (`cd80567ed904`) non è mai partito su una scheda, il livello Metal della PR sì (su
26C5056a, con la scrivania).

### 1.5 Quale NVClean per la fase 4

| NVClean | Sulla scheda | Contro |
|---|---|---|
| **`e8c5e9b21160`** (`39f8921` = `29f6075`) | **Metal 150/150**, un avvio | manca `6b929466` (23/12): con il lucchetto di IOKit un programma che mappa un buffer mentre un altro filo aspetta la GPU **poteva bloccarsi per sempre** (visto in VM con RTX 3050 Ti, `r2test newtex reuse`, che a 39f8921 non si fa) |
| `8bb09f9e9fb8` (`8ed6c7a`, quella di 0.1.5) | mai su una Turing | ha `6b929466` e le correzioni Ampere |
| `96e1b1663713` (PR, commit **`7f6d28f8`**) | scrivania e Metal sulla GTX 1650, 24/12, su 26C5056a | ramo aperto, prima del sottomodulo |
| `cd80567ed904` (PR, testa `4c8b89a`) | mai su una scheda (due correzioni piccole e un `merge main` dopo `7f6d28f8`) | |

Consiglio: **fase 4 con `e8c5e9b21160` + nub di `39f8921`**, cioè la stessa collezione che D prepara per la fase 2
(`prova/gtx1660`, NVClean `39f8921`) con in più il nub. Il blocco di `6b929466` riguarda programmi con più fili che
mappano mentre aspettano: nei test `m` di 39f8921 non c'è; se capita, il programma si blocca (non il sistema), e il
passo dopo è la stessa prova con NVClean della PR (`96e1b1663713`).

## 2. Costruire la parte in spazio utente senza l'SDK di Apple

| Pezzo | Serve l'SDK di Apple? | Come lo fanno loro | Nostra prova |
|---|---|---|---|
| NVClean, AnathemaMetalNub | no (MacKernelSDK di acidanthera, solo intestazioni) | `kext-nvclean.yml` su Ubuntu | A47 (`52749239154`) e qui (PR #474) |
| **NVK** (`libvulkan_nouveau.dylib`, `nvkprobe`, `nvkwork`) | **no** | `NVClean/tools/nvk/build.sh`, a mano su Debian 13: intestazioni C di Darwin e lista dei simboli di libSystem **dalle release open source di Apple (APSL) incluse in Zig 0.17.1**, più `sdk/IOKit` e `sdk/CoreFoundation` scritte da loro con le poche chiamate che usa | **riuscito** nella run `52786497816` (§ 4) |
| caricatore Vulkan | in pratica sì (CMake con l'SDK come sysroot) | dentro `metal/build.sh` | § 4 |
| **livello Metal** (`AnathemaMetal.bundle`, `libanametal.dylib`, programmi di prova) | **sì** | `metal/build.sh` → `tools/m27/metal/build-macos.sh`, a mano, con `SDK=` «the full macOS SDK. Its licence is Apple's: it is not fetched here» | § 4 |

**Perché il livello Metal non si fa senza SDK.** `runtime/*.mm` è Objective-C++ che fa una sottoclasse di
`_MTLDevice` di Metal.framework, usa `MTLDevice`, `MTLTexture`, `IOSurface`, `CAMetalLayer` e Foundation; il
collegamento vuole le liste `.tbd` di quei framework. Le intestazioni di Metal non sono aperte: scriverne di nostre
sarebbe un lavoro grande e fragile (lo hanno fatto solo per IOKit e CoreFoundation in NVK, poche funzioni C). Non lo
consiglio.

**Strade lecite per l'SDK, senza metterlo nel repository:**

1. **Macchina macOS di GitHub con Xcode** (quella che uso nella prova, job `metal-macos`): Xcode e il suo SDK sono già
   installati sull'immagine della macchina, che è un computer Apple; non scarichiamo niente da Apple e non salviamo
   niente dell'SDK. I file che escono sono nostri e degli altri progetti aperti (MIT, Apache), collegati alle liste dei
   simboli. **È la strada più pulita**, ed è quella che Anathema usa per tutto ciò che vuole l'SDK vero (`rt.yml`:
   «must be built on macOS with the real SDK», `runs-on: macos-latest` e `xcode-27`).
2. Quella di Anathema per chi costruisce su Linux: `tools/m27/kext/fetch_kernel_headers.py --full` scarica dal catalogo
   pubblico di Apple il pacchetto SDK dei Command Line Tools dopo aver mostrato il contratto «MACOS SDK AND XCODE
   AGREEMENT» e chiesto `AGREE`. Noi lo usiamo già senza `--full` (solo le intestazioni del kernel) in
   `chiavetta-intel.sh`, `chiavetta-amd.sh` e altri, con `licenze_apple=AGREE`. Da quanto si sa del testo, quel
   contratto permette l'uso dell'SDK su computer a marchio Apple: su una macchina Linux è una zona grigia. Da qui non ho
   potuto rileggerlo (il catalogo di Apple è bloccato dal proxy di questa sessione). Per questo preferisco la strada 1.

**Versione fissata:** i sorgenti degli altri sono fissati per commit o impronta da `build.sh` (LLVM 23.1.5,
Vulkan-Headers e Loader 1.4.363, SPIRV-Headers 1.4.335.0, Mesa `41b693e0`, porta `6ccd8ffe`, Rust 1.100.1, Zig 0.17.1).
L'SDK invece è quello di Xcode della macchina: il workflow lo scrive nel registro (versione di Xcode e dell'SDK) e i
programmi dichiarano `minos 15.0`/`13.0`, quindi un SDK diverso cambia poco. Per fissarlo si sceglie un Xcode preciso
(`xcode-select -s /Applications/Xcode_X.Y.app`) invece del più nuovo.

## 3. La PR #474: la scrivania disegnata dalla scheda

### 3.1 Cosa serve, secondo la PR

| Cosa | Dettaglio |
|---|---|
| collezione | NVClean della PR, **AnathemaMetalNub della PR** (quello di 0.1.5 non ha il controllo «con `nvc_pipe=1` mi faccio da parte» e WindowServer potrebbe trovare lui invece dell'acceleratore), AnathemaAccel (quello di 0.1.5 va: ha già `AnathemaHeads`; in più ha solo il controllo `screen_rights` sul tipo 4, che WindowServer passa) |
| argomenti di avvio | quelli normali più `nvc_pipe=1 anametal=1 anaiop=1 kernel_stack_pages=8` |
| livello Metal e NVK | `card/metal/i` (come fase 4, ma la versione della PR e NVK `00d728f8`) |
| cache condivisa | `card/desktop/i`: 2 posti cambiati, § 3.2 |
| guardiano | `/Library/LaunchDaemons/net.summyt.anathema.desktopguard.plist` → `/private/var/db/anathema-desktop/g` |
| `\anathema\xpat-wc` | serve solo sui processori AMD (il caricatore cambia il tipo di memoria del framebuffer con la sua patch AMD): **il B85 è un i7-4770, non serve** |
| facoltativi | `card/m` (WindowManager tradotto di nuovo: con 0.1.5 non serve, `m27aot` è già nuovo), `card/w` (interruttori di QuartzCore) |

### 3.2 Cosa cambia nella cache di sistema

File `/System/Library/dyld/dyld_shared_cache_x86_64` (il file principale), per 26C62 (UUID
`2faf0e8b-2109-3e8d-a587-e0885e369d8f`, lo stesso che conosce il nostro `metal-iop.py`):

| Posizione nel file | Prima | Dopo | Cosa |
|---|---|---|---|
| 127225696 | `31 c0 c3` | `80 3d 16` | `CoreDisplay::UseIOPresentment()` riprende i suoi primi byte: fix40 lo faceva rispondere sempre «no». **È esattamente quello che fa già `tools/ricerca-igpu/metal-iop.py`** (strada `si-iop` di D) |
| 128084084 | `01` | `02` | la classe che CoreDisplay dà a un framebuffer di marca sconosciuta: come per una grafica integrata. Per Intel non serviva (STATO § 3.5c, F5), **per NVIDIA sì** |
| firma | | | lo SHA-256 delle due pagine da 4 KiB nella «code directory» del file |

68 byte in tutto, grandezza e altre pagine uguali. In più `/Library/Preferences/com.apple.CoreDisplay.plist` (fix39,
`useIOP=NO`) viene spostato via. `cachefix.c` riconosce la cache dall'UUID, controlla 8-13 byte prima e dopo ogni posto e
l'impronta di ogni pagina, e rifiuta tutto quello che non conosce (§ 4: 28 controlli su file finti, passati).

**Le impronte dell'intero file** conosciute dalla PR sono quelle della cache fatta dal `main` di Anathema del 24/12
(`6ee4424a`) e quella calcolata per l'installatore 0.1.2. **La nostra cache, fatta con 0.1.5 e le nostre patch, avrà
un'altra impronta:** l'installatore lo dice e chiede `card/i install SUM` dopo averla guardata; in quel caso prima di
cambiare qualcosa controlla che `cachefix back` sul file nuovo ridia byte per byte quello vecchio.

### 3.3 Rischi

| Rischio | Quanto | Cosa lo limita |
|---|---|---|
| **La cache cambiata vale per ogni partenza**, anche con la collezione stabile: la prova «una sola partenza» (`xkc-try.bin`) protegge la collezione, non la cache | il punto principale | la PR dice (e ha provato in QEMU) che con la cache cambiata e la riga normale si arriva alla scrivania normale, anche con `nvc=0`: senza «display pipe» CoreDisplay disegna come prima. L'eccezione (AnathemaGA su uno schermo non acceso da NVClean) è corretta nell'AnathemaGA di 0.1.5 |
| il kernel non accetta la cache cambiata: **nessun programma parte**, nemmeno il guardiano | basso: impronte esatte, `cachefix try` (il kernel prova la firma e ogni pagina) prima di metterla, una sola rinomina | la copia intera della cache vecchia resta in `/private/var/db/anathema-desktop/old/cache`; **dalla live** si può rimettere con `apfs-edit` (§ 3.5) |
| scrivania nera o ferma con `nvc_pipe=1` | possibile: mai su una scheda con 26C62 | il guardiano: dopo 150 s senza finestra di accesso o senza immagine, o tre uscite di WindowServer, o nessun «ok» in 10 minuti, **rimette tutto e riavvia** |
| partenza interrotta (panic, blocco, corrente) | possibile | il guardiano alla partenza dopo rimette tutto; un panic prima che il guardiano parta (visto in QEMU a 5,6 s) lascia l'installazione: la partenza dopo arriva comunque alla scrivania normale |
| spazio | servono 6 GB liberi (la copia della cache è ~0,9 GB) | `card/i ready` controlla senza cambiare niente |
| coppia caricatore e AnathemaAMFI | la PR insiste: vanno della stessa versione | noi usiamo quelli di 0.1.5 con la collezione fatta dal nostro passo 70 (A47 § 3.2) |
| 144 Hz, HDMI, più monitor | 144 Hz un po' irregolari, HDMI mai provato | `nvc_60hz=1` |
| sicurezza | la cache era già rifirmata senza chiave da Anathema; si aggiunge un programma che gira come root a ogni partenza | — |

### 3.4 Cosa manca nella PR

- **Mai su una scheda con 26C62** (`docs/26C62.md`: «On a card: nothing»), solo QEMU con una scheda finta.
- **Basata su un albero vecchio:** la PR tiene `tools/m27/kext` dentro il repository, mentre 0.1.5 e `main` lo hanno come
  sottomodulo: non si applica come patch. Si prende NVClean e nub dalla PR e si mettono nei driver di 0.1.5: l'ho
  fatto nella run (§ 4), le intestazioni condivise (`AnaScanout.h`, `AnaBusyMarks.h`) sono uguali e il build id viene
  `cd80567ed904`, lo stesso della PR.
- La testa `cd80567ed904` non è mai partita su una scheda; quella provata è `96e1b1663713` (`7f6d28f8`).
- Il test `t` e il guardiano danno per scontato che chi è al PC apra il Terminale, dia `sudo` e, la prima volta, dica
  entro 10 minuti che vede la scrivania (`card/desktop/i ok` o il test).
- Ferma dal 24/12; nessun commento nuovo letto (l'API di GitHub per quel repository non è raggiungibile da qui; letto
  tutto con `git`).

### 3.5 Ha senso sul B85? In che ordine, e come tornare indietro

Ha senso **solo dopo** che sono passate: fase 2 (schermo con NVClean, D), fase 3 (test della GPU nel driver, D) e
fase 4 (Metal per i programmi, sotto). Ordine proposto in § 5.

Come tornare indietro in modo sicuro, a strati:

1. **Prima di tutto, dalla live:** copia della cache originale (`/System/Library/dyld/dyld_shared_cache_x86_64`, circa
   920 MB) **sulla chiavetta** con `apfs-edit … --volume M27 get`, con la sua impronta. Così esiste una copia fuori dal
   disco di macOS anche se nessun programma di macOS parte più. (È un file di Apple: resta sulla chiavetta dell'amico,
   mai nel repository né negli artifact.)
2. **`card/i` dentro macOS** salva la sua copia in `/private/var/db/anathema-desktop/old/cache` e mette il guardiano
   prima di cambiare la cache.
3. **La partenza con la riga della scheda** si fa con la prova «una sola partenza»: `xkc-try.bin` con la collezione della
   PR e `xargs-try.txt` con `nvc_pipe=1 anametal=1 anaiop=1 kernel_stack_pages=8`; se va male, la partenza dopo usa
   `xkc.bin`/`xargs.txt` stabili, e il guardiano (se macOS arriva a farlo partire) rimette la cache.
4. **`sudo sh /private/var/db/anathema-desktop/i undo`** da macOS con la scrivania normale.
5. **Se macOS non arriva più a far partire programmi:** dalla live, `apfs-edit … --volume M27 put` della copia della
   chiavetta al posto di `dyld_shared_cache_x86_64` e rimettere `com.apple.CoreDisplay.plist` (oppure, più leggero,
   `metal-iop.py` al contrario: i due posti e le due impronte, che sono 68 byte). **Da scrivere prima della prova**: oggi
   `metal-iop.py` sa solo togliere fix40, non rimetterla, e non conosce il byte della classe (proposta per D/C, § 5).

## 4. Prova senza scheda (run `52786497816`, workflow `prova-metal-nvidia-a49.yml`, solo su questo ramo)

Nessuna copia di macOS, nessun download da Apple, nessun firmware NVIDIA.

### 4.1 NVK per macOS su Linux, senza SDK di Apple (job `nvk`, Debian 13 in contenitore): **riuscito**

`NVClean/tools/nvk/build.sh` di `39f8921` (porta `6ccd8ffe`, Mesa `41b693e0`, Rust 1.100.1, Zig 0.17.1), circa 5 minuti:

| File | Byte | SHA-256 | Firma | macOS minimo |
|---|---|---|---|---|
| `libvulkan_nouveau.dylib` | 10.446.608 | `7d6fc9fb…eab5faf35` | ad hoc | 13.0 |
| `nvkprobe` | 13.216 | `a1a04847…ece9435b7` | ad hoc | 13.0 |
| `nvkwork` | 79.440 | `9e2e064e…2b1b31438` | ad hoc | 13.0 |

NVK usa solo `libSystem`, `IOKit`, `CoreFoundation` e `libc++` di macOS; 2134 simboli importati, nessuno senza libreria
(lo controlla `build.sh`). È la parte che parla con la scheda: costruirla da noi alla versione fissata **è lecito e
facile**.

### 4.2 NVClean e nub della PR #474 dentro i driver di 0.1.5 (job `pr474`): **riuscito**

- Intestazioni condivise uguali tra 0.1.5 e PR (`AnathemaAccel/AnaScanout.h`, `AnathemaFB/AnaBusyMarks.h`,
  `AnathemaFB/AnaScanout.h`); `AnathemaGA.cpp` diverso di 2 righe (il controllo `screen_rights` di 0.1.5).
- NVClean con `NVC_NO_FIRMWARE=1`, tutti i controlli del loro `build.sh` passati: **build id `cd80567ed904`**, lo stesso
  della PR; 18.024.560 byte, 552 simboli importati, SHA-256 `68ca5723…0cfa19e`, **nessun firmware** (0 `incbin`).
- AnathemaMetalNub della PR: 30.152 byte, SHA-256 `203e0457…b55e557e7`.
- `cachecheck.py` (il programma che cambia la cache, su file finti con la forma della cache 26C5056a e 26C62 e nessun
  contenuto di Apple): **«cachecheck: ok»**; nel registro le 28 righe di 26C62 sono tutte «ok» (quelle di 26C5056a vengono prima e sono tagliate dal `tail`): `make` cambia solo i due posti e le due
  impronte (4 pagine diverse), `back` ridà il file byte per byte, ogni file diverso (un bit lontano, UUID di un altro
  macOS, codice diverso intorno, firma tagliata, pagine da 16 KiB...) è rifiutato senza lasciare niente.

Il collegamento nella collezione con il KDK non l'ho rifatto (vuole il KDK da Apple; A47 l'ha già fatto per
`39f8921` e `8ed6c7a`, e queste intestazioni sono le stesse).

### 4.3 Livello Metal su una macchina macOS di GitHub (job `metal-macos`)

Macchina avuta da GitHub (prima run): **macOS 26.7.3 (Tahoe) su arm64**, 3 core, 7 GB; Xcode da 26.0 a **26.6**
(scelto il più nuovo), **SDK 26.5**; Rosetta c'è; Apple clang 21, LLD 23.1.7 di Homebrew. **Non c'è un SDK di
macOS 27** sulle immagini di GitHub: il livello Metal si costruisce con l'SDK 26.5 e dichiara `minos 15.0`, come quello
di Anathema (`-target x86_64-apple-macos15`); i simboli che usa di Metal (`_MTLDevice`, `MTLResidencySet`...) ci sono
già dalla 15.

| Passo di `metal/build.sh` | Prima run `52786497816` (`0cd9ae0`) |
|---|---|
| `ld64.lld` con le liste `.tbd` dell'SDK di Xcode, senza toccarle | **sì** (il problema «arm64e.x1» di lld 19 non c'è con lld 23) |
| `anathema-kextld` costruito su macOS (per il nub) | **sì** |
| tabelle di LLVM per la macchina, poi **LLVM 23.1.5 statico per macOS x86_64** | **sì**, circa 15 minuti |
| **caricatore Vulkan 1.4.363** per macOS | **sì** |
| livello Metal (`build-macos.sh`) | **fermo subito**: `wait: -n: invalid option`. È il bash 3.2 di macOS, non un problema dell'SDK: `build-macos.sh` usa `wait -n` (bash 4.3 e oltre). Corretto in `4abdf9a` con il bash 5 di Homebrew davanti nel `PATH` |

Seconda run `52797225407` (`4abdf9a`): `nvk` e `pr474` di nuovo **riusciti**; `metal-macos` **mai partito**: dopo 66
minuti in coda GitHub l'ha annullato («The job was not acquired by Runner of type hosted even after multiple attempts»;
«Due to capacity constraints, jobs targeting macOS arm64 runners may experience longer queue times»). In quel momento
nessuna macchina macOS lavorava per il repository e una decina di job macOS di altre prove erano in coda. Rilanciato
solo quel job (stessa run, tentativo 2).

Alle 19:05 UTC il tentativo 2 era ancora in coda (oltre 50 minuti). **Lo lascio in coda, non annullato**: quando una
macchina macOS si libera costruisce il livello Metal e prova NVK senza scheda sotto Rosetta. Chi legge dopo guardi la
run `52797225407`, tentativo 2, job «Metal sopra NVK su macOS di GitHub, SDK di Xcode»: i passi «Cosa è uscito» (la
lista `sums` con dove va ogni file, librerie usate, `minos`/`sdk`) e «Senza scheda, sotto Rosetta» (atteso:
`nvkprobe` con «ok load», «ok instance», «GPUs: … 0 found» e uscita 0; il caricatore con il solo NVK «0 GPU»;
`mtldevs` senza il nostro dispositivo).

**Cosa si sa già, quindi:** sulla macchina macOS di GitHub l'SDK di Xcode basta per tutta la parte pesante (LLVM 23.1.5
per macOS e caricatore Vulkan, collegati con `ld64.lld` senza ritoccare l'SDK); manca solo la conferma della
compilazione di `tools/m27/metal` stesso (circa 30 file Objective-C++ e C++, più veloce di LLVM). Il rischio che
resta è che qualche intestazione dell'SDK 26.5 sia diversa da quella dell'SDK 27 con cui lo compila Anathema: il
codice dichiara `macos15` e non usa niente di 27 che io abbia trovato (cercati `MTL4`, `macos(27`, `@available`).
**Le macchine macOS di GitHub oggi sono il collo di bottiglia** (coda di un'ora, annullamenti per mancanza di
capacità): per la fase 4 conviene costruire la cartella `metal` una volta, salvarla (sono file aperti: MIT, Apache,
nessun file di Apple) e non ricostruirla a ogni prova.

## 5. Piano per il PC B85

Prima di tutto, **le fasi di D** (`prova/gtx1660`): firmware dalla chiavetta dopo «Accetto», collezione con NVClean
`39f8921` in `xkc-try.bin`, schermo (fase 2) e test della GPU (fase 3). La fase 4 comincia solo se nella fase 2-3:
`nvclean.state` arriva in fondo senza errori, lo schermo è alla risoluzione vera, `nvc_gputest=1` 9/9 e `=3` 11/11.

### Fase 4: Metal per i singoli programmi

Cosa preparare (GitHub, senza scheda):

1. **Collezione** = quella della fase 2 di D (NVClean `39f8921`) **più `AnathemaMetalNub` di `39f8921`** (radice
   `net.summyt.anathema.metalnub`, stesso `--ext`): A47 l'ha già collegata con il KDK 26C60 senza simboli aperti.
2. **Cartella `metal` per la chiavetta** (FAT32): i 10 file, `i`, `m`, i programmi di prova e `cases.tgz`, costruiti dal
   job `metal-macos` (§ 4.3) con NVK del job `nvk`. Nella `i` la riga `WANT` con `26C62` (la sola modifica di
   `cf5d4166`), oppure lanciarla con `METAL_FOR=26C62`.
3. Una riga di istruzioni per chi sta al PC (sotto).

Al PC (macOS 27 già installato dalla live, fasi 2-3 passate):

| Passo | Argomenti di avvio (`xargs-try.txt`) | Cosa guardare | Riesce se |
|---|---|---|---|
| 4a | quelli della fase 2 **senza** `nvc_gpuclient=0` (Metal nei programmi apre il client come utente) **più `anametal=1`**; consiglio anche `kernel_stack_pages=8` e `nvc_clientlog=1` (gli autori li usano per il codice nuovo su una scheda, `VFIO-TESTPLAN.md`) | `nvclean.state`/`nvclean.history` come nella fase 2; `ioreg -l | grep -i AnathemaMetalNub` | scrivania come in fase 2, nub presente, `dmesg` con «anathema-mnub» senza rifiuti |
| 4b | stessa partenza: nel Terminale `sudo env METAL_FOR=26C62 sh /Volumes/CHIAVETTA/metal/i` | uscita dell'installatore | «INSTALLED, 10 files» |
| 4c | stessa partenza: `sudo sh /Volumes/CHIAVETTA/metal/m state gate` | `metal-*.txt` sulla chiavetta | `gate`: un programma senza `ANATHEMA_METAL` non ha dispositivo, uno con lo ha e si chiama «NVIDIA GeForce GTX 1660 (NVK TU116)» |
| 4d | `sudo sh /Volumes/CHIAVETTA/metal/m` (circa 4 minuti) | `metal-*.txt`, `dmesg` per «Xid» | **compute 39/39, runtime 43, render 54, picture, window (guardare il triangolo), speed, ending, desktop**: `RESULT PASS`, nessun Xid, WindowServer mai riavviato |
| 4e | una seconda partenza a freddo con gli stessi file (prova «una sola partenza» di nuovo) | come 4d | uguale |
| se va male | `sudo sh /private/var/db/anathema-metal/i undo`; senza `anametal=1` i file installati non fanno niente | | |

Registri da portare indietro (dalla live, come per la fase 2): `/private/var/db/nvclean.state`, `nvclean.prev.state`,
`nvclean.history`, i `metal-*.txt` della chiavetta, `\anathema\boot-try.log`. Contengono indirizzi PCI e del kernel:
nel repository solo riassunti.

Cosa può non andare e cosa vuol dire:
- «no Metal device» per tutti: manca `anametal=1` o il nub nella collezione, o una libreria rifiutata (firma o
  allineamento, li controlla `build.sh`), o la `Metal.framework` di 26C62 diversa da quella che il runtime si aspetta
  (contro: gli autori lo hanno fatto girare su 26C62 in VM);
- un programma che si blocca: vedere `6b929466` (§ 1.5), poi riprovare con NVClean della PR;
- «Xid» o «device lost»: errore della scheda, si ferma tutto; registri a D.

### Fase 5: la scrivania disegnata dalla scheda (dopo la fase 4, e solo se passa)

Cosa preparare:

1. **Collezione per la scrivania**: NVClean della **PR** (consiglio `96e1b1663713` = `7f6d28f8`, quello partito sulla
   scheda; oppure la testa `cd80567ed904`, costruita in § 4.2), **nub della PR**, AnathemaAccel di 0.1.5, il resto come
   la collezione stabile. Collegamento come A47 (`kc-con-nvclean.sh`).
2. **Cartella `card`** (`desktop/build.sh` della PR): `metal/` (versione della PR, NVK `00d728f8`), `desktop/`
   (`cachefix`, `i`, `g`, `t`, `guard.plist`, `pipectl`, `deskmove`, `shorts`, `mtlwin`). Si costruisce sulla stessa
   macchina macOS di GitHub del livello Metal (vuole l'SDK).
3. **Dalla live, prima:** copia di `dyld_shared_cache_x86_64` e di `com.apple.CoreDisplay.plist` sulla chiavetta,
   con impronta (§ 3.5 punto 1); e uno strumento della live che li rimette (`apfs-edit put`), provato prima nel
   simulatore senza scheda. **Proposta per C/D**, non fatta qui.

Al PC:

| Passo | Avvio | Comando | Riesce se |
|---|---|---|---|
| 5a | riga normale (collezione stabile) | `sudo sh /Volumes/CHIAVETTA/card/i ready` | «This disk is right for it», oppure la richiesta di `install SUM` con l'impronta: **segnarla e mandarla a D prima di andare avanti** |
| 5b | riga normale | `sudo sh /Volumes/CHIAVETTA/card/i install SUM` (6 GB liberi) | «INSTALLED» |
| 5c | **riga normale con la cache cambiata**, collezione stabile | niente: aspettare la scrivania | scrivania normale come prima: dimostra che la cache cambiata non rompe le partenze normali |
| 5d | `xkc-try.bin` = collezione della PR, `xargs-try.txt` = `nvc_pipe=1 anametal=1 anaiop=1 kernel_stack_pages=8` (+ `nvc_60hz=1` se il monitor è HDMI) | entro 10 minuti `sudo sh /Volumes/CHIAVETTA/card/desktop/t` (test di 5 minuti, dice anche «ok» al guardiano) | `RESULT PASS`, scrivania (anche Liquid Glass), finestra che si muove a 40-70 fotogrammi al secondo, nessun Xid |
| se va male | il guardiano rimette tutto e riavvia da solo (log in `/private/var/db/anathema-desktop.log` e sulla chiavetta, `guard-log.txt`, `guard-why.txt`); poi `sudo sh /private/var/db/anathema-desktop/i undo` | | |

### Fattibilità, onesta

| Fase | Fattibilità | Perché |
|---|---|---|
| 4 (Metal per i programmi) | **media-buona** | stesso chip (TU116), stessi file e stesso NVClean della prova 150/150; la parte NVIDIA (NVK) l'abbiamo costruita da noi in 5 minuti; il livello Metal vuole la macchina macOS di GitHub (§ 4.3). Incognite: 26C62 al posto di 26C5056a (in VM va), PC Intel B85 invece di Ryzen, 6 GB, monitor; serve qualcuno che usi il Terminale di macOS con `sudo` |
| 5 (scrivania sulla scheda) | **bassa-media** | provata solo su 26C5056a sulla GTX 1650; con 26C62 solo QEMU; la nostra cache di 0.1.5 non è tra quelle conosciute (`install SUM`); cambiamento che vale per ogni partenza (guardiano e copia sulla chiavetta lo rendono reversibile); ramo della PR fermo e fuori dall'albero di 0.1.5 |

## 6. Run e file

| Run | Cosa | Esito |
|---|---|---|
| `52786497816` | `prova-metal-nvidia-a49` (`0cd9ae0`): NVK su Linux; NVClean e nub della PR #474 nei driver 0.1.5 con `cachecheck`; livello Metal su macOS di GitHub | `nvk` **riuscito**, `pr474` **riuscito**; `metal-macos` fermo nel livello Metal per il bash 3.2 di macOS (`wait -n`), dopo aver costruito LLVM 23.1.5 per macOS e il caricatore Vulkan |
| `52797225407` | stesso workflow (`4abdf9a`, bash 5 di Homebrew) | `nvk` e `pr474` di nuovo **riusciti**; `metal-macos` annullato da GitHub dopo 66 minuti in coda (nessuna macchina macOS arm64 libera); **tentativo 2 lasciato in coda** (solo quel job) |

File:

- `tools/ricerca-nvidia/a49/RISULTATI.md` (questo);
- `.github/workflows/prova-metal-nvidia-a49.yml` (parte solo su questo ramo).
