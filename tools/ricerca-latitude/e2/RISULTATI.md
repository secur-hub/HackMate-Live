# Latitude 5285: Bluetooth Intel 8265 su macOS 27 con Anathema (E2)

Sessione E, agente E2, 23/12/2026. Anathema v0.1.0-beta1 (`9a5310c`), macOS 27.3 (26C62), KDK 26C60. Il PC è quello di
un amico (Dell Latitude 5285, scheda Intel Dual Band Wireless-AC 8265). Il Bluetooth della 8265 è un dispositivo USB a
parte, `8087:0a2b`, attaccato a una porta USB 2 interna del controller xHCI del chipset.

**Esito in una riga: da provare sul PC.** Il lato kernel di 27 è uguale a quello di Tahoe e IntelBluetoothFirmware (che
non usa Lilu) si collega senza simboli aperti; **Lilu e BlueToolFixup no: Lilu blocca l'avvio sotto Anathema**. Restano
da fare tre cose nostre: riaccendere `bluetoothd` (provato in QEMU: l'avvio regge), mettere due variabili NVRAM a ogni
avvio e correggere tre punti di `bluetoothd` nel file, senza Lilu. La prova vera si può fare solo sul PC, perché QEMU non
simula nessun adattatore Bluetooth.
Run: `51275290900` (prova a tavolino), `51276751080` (avvio con Lilu e i plug-in: **avvio bloccato**),
`51283955009` (avvio senza Lilu, con IntelBluetoothFirmware, IOBluetoothFamily e `bluetoothd` riacceso: **arriva al login**).

## 1. Cosa esiste

| Progetto | Versione usata | Licenza | Cosa fa | Cosa chiede |
| --- | --- | --- | --- | --- |
| [OpenIntelWireless/IntelBluetoothFirmware](https://github.com/OpenIntelWireless/IntelBluetoothFirmware) `IntelBluetoothFirmware.kext` | v2.4.0 (8/2/2024; il ramo principale dice «Tahoe» dal 15/1/2026, nessuna release nuova) | GPL-3.0; firmware Intel con la sua licenza (ridistribuzione permessa in forma binaria non modificata) | si aggancia al dispositivo USB (`IOUSBHostDevice`, per la 8265 `idProduct` 2603 = 0x0a2b), carica il firmware nella radio e la riavvia; poi la radio è un normale controller HCI USB | solo `IOUSBHostFamily` e le KPI; **niente Lilu, niente OpenCore, niente ACPI** |
| stesso progetto, `IntelBTPatcher.kext` | v2.4.0 | GPL-3.0 | plug-in di Lilu: su Monterey e successivi intercetta `IOUSBHostDevice::deviceRequest` e manda un indirizzo casuale prima della scansione LE (corregge la ricerca dei dispositivi Bluetooth LE) | Lilu, i simboli di `IOUSBHostFamily` |
| stesso progetto, `IntelBluetoothInjector.kext` | v2.4.0 | GPL-3.0 | solo personalità per i vecchi trasporti USB di Apple (`BroadcomBluetoothHostControllerUSBTransport`) | **inutile da Monterey in poi**: quei kext non esistono più (né in Tahoe né in 27) |
| [acidanthera/BrcmPatchRAM](https://github.com/acidanthera/BrcmPatchRAM) `BlueToolFixup.kext` | 2.7.2 (8/2/2026; la 2.7.3 non è ancora uscita) | GPL-2.0 | plug-in di Lilu: intercetta `cs_validate_page` del kernel e, quando le pagine di `/usr/sbin/bluetoothd` e `/usr/sbin/BlueTool` vengono lette dal disco, cambia pochi byte (controllo del produttore Broadcom, controllo del «chipset», file di aggiornamento del firmware) | Lilu; le variabili NVRAM `bluetoothExternalDongleFailed` e `bluetoothInternalControllerInfo` (dalla 2.7.0, per tutti i macOS) |
| [acidanthera/Lilu](https://github.com/acidanthera/Lilu) `Lilu.kext` | 1.7.2 (18/1/2026) | BSD-3-Clause | piattaforma per correggere kernel, kext e programmi mentre girano | trova i simboli del kernel in memoria (collezione `MH_FILESET` di Apple) o nel file `/System/Library/Kernels/kernel` |

Firmware per la 8265: IntelBluetoothFirmware 2.4.0 porta dentro `ibt-12-16.sfi` e `ibt-12-16.ddc` di linux-firmware,
compressi nel kext (per questo il kext pesa 11 MB). Il file è quello del commit `f23ceabb` di linux-firmware (19/9/2021,
sha256 `1ed0d8ab…cef6fe`); linux-firmware ne ha uno più nuovo (commit `d27abd48` del 24/2/2022, sha256 `cb205507…eb63`, e uno
ancora diverso sul ramo principale, `75b8b8cc…a373`). Con quello del kext Linux e macOS (Tahoe) vanno da anni; aggiornarlo
vorrebbe dire ricompilare il kext (GPL, si può), non serve per cominciare. Fonte controllata: il mirror ufficiale di
linux-firmware su gitlab.com (git.kernel.org è bloccato dalla rete di queste prove).

Release scaricate nelle run (mai nel repository), con sha256 fissato nei workflow:

| File | sha256 |
| --- | --- |
| `Lilu-1.7.2-RELEASE.zip` | `53967d7dcfaab01023a33df2e969a89522f13d6654a6a56ac4711b62dabf3ab8` |
| `BrcmPatchRAM-2.7.2-RELEASE.zip` | `e1c1c55347526d031a8ae2fdd1f52efa3019161e497fb38e1cfa809752f8af21` |
| `IntelBluetooth-v2.4.0.zip` | `78418daa11f620012fc53ba68cbd643c2642a45f2f96c594fd01aaf2bc68fe2b` |

Tutti e quattro i kext sono solo x86_64 (Lilu anche i386), con riferimenti di tipo che kcbuild sa trattare (controllato
prima con il `Macho` di kcbuild: solo puntatori a 64 bit, salti relativi e rilocazioni locali) e con `_kmod_info`.

## 2. Il Bluetooth in macOS 27 (KDK 26C60 e installer 26C62, run `51275290900`)

**Lato kernel uguale a Tahoe 26.7.3.** Il confronto dei due KDK dà gli stessi kext Bluetooth per x86_64:

- `IOBluetoothFamily` 9.0.0 (x86_64 + arm64e): `IOBluetoothHCIController` si aggancia a `IOResources`; librerie
  `IOACPIFamily`, `IOReportFamily`, `IOUSBHostFamily`, KPI. Altre due personalità solo per i Mac (proprietà USB per
  dispositivi Apple, hub del Mac Pro 2013).
- `IOBluetoothHIDDriver`, `AppleBluetoothHIDKeyboard`, `AppleBluetoothHIDMouse`, `AppleBluetoothMultitouch`,
  `AppleBluetoothRemote`: tastiere, mouse e trackpad Bluetooth (sopra `IOBluetoothL2CAPChannel`).
- `AppleBluetoothModule`, `AppleBluetoothDebug*`: solo per i Mac con Apple Silicon (UART, `AppleARMIODevice`).
- **Nessun trasporto USB nel kernel**, né in 27 né in Tahoe (niente `IOBluetoothHostControllerUSBTransport`,
  `BroadcomBluetoothHostController...`, `CSR...`). Da Monterey il trasporto USB sta in `bluetoothd`, che parla con la radio
  attraverso `IOUSBHostDevice` dallo spazio utente. In 27 cambiano solo kext per Apple Silicon (`VTL*Transport`,
  `AppleHIDTransportMailbox`).

**Programmi (installer 26C62, solo nomi e conteggi):**

- `/usr/sbin/bluetoothd` è universale con **x86_64** (più arm64e e arm64): in Anathema gira il programma di Apple così
  com'è (non è tradotto da m27aot; `aot_targets.txt` non lo elenca). Contiene le stringhe `USB Transport` (4 volte),
  `THIRD_PARTY_DONGLE`, `IOUSBHostDevice`, `IOBluetoothHCIController`, `bluetoothExternalDongleFailed` e
  `bluetoothInternalControllerInfo`: il percorso per gli adattatori USB non Apple c'è ancora, e legge ancora le due
  variabili NVRAM.
- `/usr/sbin/BlueTool` x86_64 c'è (contiene il nome del file `SkipBluetoothAutomaticFirmwareUpdate`).
- `/usr/libexec/bluetoothuserd` è solo arm64: Anathema lo compila con m27aot (è in `aot_targets.txt`).
- Il plist di launchd `com.apple.bluetoothd.plist` avvia `/usr/sbin/bluetoothd` con `RunAtLoad`. **Anathema lo spegne
  sempre**: `m27_apply.rs` (e `guest/apply.sh`) lo rinominano in `.plist.off` («no Bluetooth controller in QEMU,
  bluetoothd hangs the session»). Il blocco di allora veniva da `IOKitWaitQuiet`, che il caricatore ora corregge
  (`KEXTD_BUSY_PATCHES` in `patches.rs`, cita proprio `bluetoothd`).

**Le sequenze di BlueToolFixup 2.7.2 nel `bluetoothd` x86_64 di 27.3:**

| Correzione | Quando la applica BlueToolFixup | Trovata in 27.3 |
| --- | --- | --- |
| `kVendorCheck` (`cmp edx, 0xa5c; jnz` → `jmp`: il produttore Broadcom) | sempre | **1 volta** |
| `kBadChipsetCheck` (`cmp ecx, 1999; jb`) | sempre | **3 volte** |
| `kBadChipsetCheck15_4` (`cmp ecx, 5999; ja` → nop) | macOS 15 e successivi | **1 volta** |
| `kBadChipsetCheck13_3` | solo 13 e 14 | 0 (giusto) |
| `kSkipInternalControllerNVRAMCheck13_3` (`-btlfxnvramcheck`) | solo fino a 14 | 0 |
| `kSkipAddressCheck` (`-btlfxallowanyaddr`) | a richiesta | 0 |
| `kSkipUpdateFilePath` in `BlueTool` | sempre | **1 volta** |

Quindi `bluetoothd` di 27.3 ha gli stessi punti di quello di Sequoia e Tahoe: le correzioni di BlueToolFixup troverebbero
il loro posto. Le due variabili NVRAM restano necessarie (la scorciatoia `-btlfxnvramcheck` non c'è più).

**Simboli che servono mentre girano** (tabella dei simboli completa del kernel del KDK): `_cs_validate_page`,
`_cs_validate_range`, `_PE_initialize_console`, `_vn_getpath`, `_mac_policy_register`,
`OSKext::saveLoadedKextPanicList`, `_vm_shared_region_*` e gli altri usati da Lilu ci sono tutti; mancano solo
`_vm_map_switch_protect` e `_kmod_create_internal`, che Lilu usa solo per il vecchio modo di correggere i programmi
(spento da Big Sur in poi). In `IOUSBHostFamily` 1.2 c'è esattamente il metodo che IntelBTPatcher intercetta
(`IOUSBHostDevice::deviceRequest(IOService*, DeviceRequest&, void*, IOMemoryDescriptor*, unsigned&, IOUSBHostCompletion*, unsigned)`).

## 3. Collegamento nella collezione dei driver (kcbuild di Anathema beta1, run `51275290900`)

`kc-con-bt.sh` usa gli stessi argomenti di kcbuild del passo 70 di Anathema (`70-stick-portable.sh`) più le radici del
gruppo; `kcbuild-tutti.py` (copia di quello di A6) stampa l'elenco intero dei simboli non risolti.

| Gruppo | Radici in più | Collezione | Simboli non risolti in più rispetto alla base |
| --- | --- | --- | --- |
| base | nessuna | 9,6 MB, 50 kext con codice | (quelli di sempre: 3 di AppleMobileFileIntegrity in IOAcceleratorFamily2, IONVMeFamily, IOUSBHostFamily) |
| firmware | IntelBluetoothFirmware | 20,5 MB | **nessuno** |
| firmware-iobt | + IOBluetoothFamily | 20,8 MB | **nessuno** |
| lilu | + Lilu, BlueToolFixup, IntelBTPatcher | 21,0 MB | 2 in Lilu e 2 in BlueToolFixup: `IOService::_RESERVEDIOService0/1` |

- Librerie: tutte quelle chieste esistono in 27 con versione buona (`IOUSBHostFamily` 1.2, KPI 27.3.0; Lilu per i due
  plug-in).
- I due simboli di Lilu e BlueToolFixup sono **caselle di vtable** della loro classe `IOService` (compilati con un SDK in
  cui quei due posti di riserva erano ancora vuoti; in 27 sono metodi veri). kcbuild riempie questi posti copiandoli dal
  padre solo se il padre è in un kext, ma `IOService` sta nel kernel: restano alla funzione che restituisce 0. Si
  romperebbe qualcosa solo se qualcuno chiamasse quei due metodi sull'oggetto di Lilu (Lilu comunque oggi blocca l'avvio
  per un altro motivo, § 4).
  Possibile miglioramento di kcbuild (per gli autori): cercare la vtable del padre anche tra i simboli del kernel.
- Nessun conflitto: nessun bundle id di terze parti esiste in 27, e la collezione (21 MB, fine a circa 0x3500000) resta
  sotto l'area dei registri del caricatore (0x6000000). L'11 MB in più è quasi tutto il firmware dentro
  IntelBluetoothFirmware.

## 4. Lilu senza OpenCore (conclusione per E4 ed E6)

Letto il codice di Lilu 1.7.2 (`kern_start.cpp`, `kern_devinfo.cpp`, `kern_patcher.cpp`, `kern_mach.cpp`) e di Anathema
beta1 (`kcbuild.py`, `crates/anathema-xboot/src/dt.rs`, `macho.rs` e `main.rs`, `build_root.py`,
`anathema-core/src/root.rs`), poi provato con un avvio (run `51276751080`, § 5).

**In breve: con Anathema beta1 Lilu non si può usare. Si collega e si carica, ma blocca l'avvio.**

- **Chi lo carica e quando.** Non serve OpenCore: kcbuild mette Lilu nella collezione come qualunque kext (basta
  nominarlo tra le radici, o come libreria di un plug-in) e il kernel lo avvia appena un plug-in si aggancia a
  `IOResources` (BlueToolFixup, IntelBTPatcher, AppleALC, VirtualSMC lo tirano dentro come libreria), cioè presto, prima
  del disco di sistema. Il collegamento riesce (§ 3). Con `-lilubetaall` Lilu accetta 27 («force enabling on an
  unsupported operating system due to beta flag»); senza si spegne da solo (arriva fino a Tahoe, Darwin 25; 27 è Darwin 26).
- **Blocco 1, l'avvio si ferma (provato).** Nella sua funzione di avvio (`kern_start` → `BaseDeviceInfo::init` →
  `updateModelInfo`) Lilu vuole il modello e il `board-id` del computer: li cerca in `/efi/platform` (`Model`,
  `board-id`) e poi nella radice dell'albero dei dispositivi (`board-id`, `model`), e **finché non li trova riprova ogni
  millisecondo, per sempre**. L'albero che costruisce il caricatore di Anathema (`dt.rs`) ha `model` = `Anathema1,1` nella
  radice ma **nessun `board-id`** da nessuna parte, e `/efi/platform` ha solo `FSBFrequency` e `system-id`. Nella prova la
  seriale si riempie di «Lilu dev: @ failed to obtain model information, retrying...» (319.000 righe in 15 minuti),
  WindowServer e loginwindow non partono mai, lo schermo resta fermo (4% di punti accesi). Senza Lilu la stessa copia
  arriva al login in 4 minuti (run `51283955009`, § 5, e il controllo di A7 `51236782139`).
  Rimedio possibile (non fatto, per B o per gli autori di Anathema): il caricatore aggiunge `board-id` (e `Model` in
  `/efi/platform`) all'albero, poche righe in `dt.rs`. Un kext nostro che scrive `board-id` nella radice potrebbe
  sbloccare il ciclo (Lilu rilegge la radice a ogni giro), ma solo se parte su un altro filo: non provato.
- **Blocco 2, trovare il kernel (letto nel codice, non raggiunto nella prova).** Da Big Sur Lilu legge i simboli del
  kernel in memoria se il kernel è una collezione `MH_FILESET` di Apple: cerca all'indietro dall'indirizzo di `IOLog`, a
  passi di 1 MB, la prima intestazione Mach-O. Il caricatore di Anathema carica il `kernel` del KDK come programma
  normale (`MH_EXECUTE`) e fa solo una finta intestazione `MH_FILESET` (`fake_kc`) **sopra** il kernel e **senza**
  `__TEXT_EXEC`: Lilu trova prima quella vera e non si crede in una collezione. Allora cerca il file
  `/System/Library/Kernels/kernel`, che **Anathema non copia** (`build_root.py` e `root.rs` saltano
  `System/Library/Kernels/`, anche se l'installer di 27.3 lo contiene). Il file si può aggiungere: nella prova
  `anathema-media apfs-edit` lo ha scritto senza problemi sul volume `M27` (21 MB, lo stesso kernel del KDK). Con il file,
  dopo il blocco 1, Lilu registrerebbe una sua politica MAC e si inizializzerebbe al primo programma avviato (`launchd`):
  le correzioni del **kernel** (come `cs_validate_page` per BlueToolFixup) avrebbero i loro simboli.
- **Blocco 3, le correzioni dei kext non possono funzionare.** Per correggere un kext Lilu ne vuole i simboli: in
  memoria non ci sono (kcbuild butta `__LINKEDIT` e svuota `LC_SYMTAB` di ogni kext, per i panic) e sul disco di 27 i
  kext di Apple non hanno eseguibile (sul volume `M27` della copia `IOUSBHostFamily.kext` e `IOBluetoothFamily.kext` hanno
  solo `Info.plist`, `PlugIns`, `_CodeSignature`, `version.plist`; lo stesso nell'installer). Quindi IntelBTPatcher (che
  corregge `IOUSBHostFamily`) e **AppleALC (che corregge AppleHDA) non lavorerebbero** nemmeno superati i blocchi 1 e 2,
  a meno di mettere sul disco anche gli eseguibili dei kext dal KDK (Lilu li confronta per UUID) o di cambiare kcbuild
  perché tenga i simboli dei kext.
- **Altre note:** Lilu non trova i servizi di runtime EFI («invalid or unsupported firmware abi», «failed to obtain
  firmware vendor»: la tabella EFI di Anathema è finta) e continua; il kernel ha tutti i simboli che Lilu e BlueToolFixup
  cercano (§ 2); `keepsyms=1` è già tra gli argomenti di Anathema ma non cambia niente di questo.
- **Stesso risultato di E6** (run `51275288117`, Lilu 1.7.2 + VirtualSMC 1.3.8: stesso ciclo «failed to obtain model information»), trovato in modo indipendente.
- **Per E4 ed E6:** finché il caricatore non mette un `board-id` nell'albero, **qualunque plug-in di Lilu (AppleALC,
  VirtualSMC e i suoi plug-in, WhateverGreen, BlueToolFixup, IntelBTPatcher) blocca l'avvio**. Anche risolto quello,
  restano utilizzabili solo le correzioni del kernel (con il kernel sul disco), non quelle dei kext. Le strade senza Lilu
  (correzioni fatte prima, nei file, come fa Anathema) sono le sole che oggi possono funzionare.

## 5. QEMU

- Il QEMU 11.1.4 di Alpine 3.25 **non ha nessun adattatore Bluetooth simulato**: `usb-bt-dongle` e l'opzione `-bt` sono
  stati tolti da QEMU (la 11 risponde «-bt: invalid option»); gli unici nomi con «bt» sono `isa-ipmi-bt` e `pci-ipmi-bt`
  (IPMI, non Bluetooth). Neanche `usb-host`/`usb-redir` ci sono in quel pacchetto, e comunque sulle macchine di GitHub non
  c'è hardware da passare. Un dispositivo USB con l'identità `8087:0a2b` non si può fare con i dispositivi di QEMU.
- Quindi in QEMU si prova solo se la collezione con i kext del Bluetooth (con o senza Lilu) e `bluetoothd` acceso lasciano
  arrivare macOS al login.

Prove d'avvio (copia `50842167900`, QEMU 11.1.4 di Alpine, `qemu-xhci` sul bus 0 come in prova-amd-avvio, nessun
adattatore Bluetooth, 15 minuti; lo schermo si misura ogni minuto, nessuna immagine salvata):

| Run | Collezione | Sul disco | Esito |
| --- | --- | --- | --- |
| `51276751080` | IntelBluetoothFirmware, IOBluetoothFamily, Lilu, BlueToolFixup, IntelBTPatcher, `-lilubetaall` (21 MB, simboli aperti come in § 3) | kernel del KDK in `/System/Library/Kernels/kernel` (scritto con `apfs-edit`) | **bloccato**: Lilu ripete «failed to obtain model information, retrying...» (319.000 righe), schermo fermo al 4%, nessun WindowServer né loginwindow, nessun panic (§ 4) |
| `51283955009` | IntelBluetoothFirmware, IOBluetoothFamily (21 MB) | `com.apple.bluetoothd.plist` riacceso (`apfs-edit`: `get` del `.off`, `put` del `.plist`, `rm` del `.off`) | **come senza kext**: schermo al 100% dal 4° minuto e cambiato 14 volte (il controllo di A7: 100% dal 4° minuto, 18 cambi), loginwindow parte, solo i crash noti di `mds`, nessun panic, nessuna riga del Bluetooth nella seriale |

Quindi: i kext del Bluetooth senza Lilu non disturbano l'avvio, e **`bluetoothd` riacceso senza radio non blocca più la
sessione** (il motivo per cui Anathema lo spegne non vale più con il caricatore beta1). Che cosa fa `bluetoothd` con una
radio vera non si vede in QEMU.

Sul volume `M27` della copia (letto con `apfs-edit`, solo nomi e grandezze): `/usr/sbin/bluetoothd` 12,8 MB e
`/usr/sbin/BlueTool` 0,3 MB (più piccoli di quelli universali dell'installer, 37,7 e 1,1 MB: Anathema tiene la sola parte
x86_64), `com.apple.BlueTool.plist` acceso, `com.apple.bluetoothd.plist.off` spento, nessuna cartella
`/System/Library/Kernels`, kext di Apple senza eseguibili.

## 6. Rischi

- **Avvio:** IntelBluetoothFirmware si avvia solo se trova `8087:0a2b`; se il caricamento del firmware fallisce il kext
  si ferma, la radio resta in modo «bootloader» e non succede altro. IOBluetoothFamily parte anche senza radio (come su
  ogni Mac). **Lilu e i suoi plug-in bloccano l'avvio** (§ 4): non vanno messi nella collezione.
- **`bluetoothd` riacceso:** Anathema lo spegneva perché bloccava la sessione; senza radio ora non la blocca più (run
  `51283955009`). Con la radio vera non è provato. Se si blocca, il login può restare fermo: si spegne di nuovo rinominando il plist (dalla live, con
  `apfs-edit`).
- **Porta USB:** l'xHCI del Latitude (Sunrise Point-LP) potrebbe avere più di 15 porte; il caricatore di Anathema tiene
  per ultime le porte USB 2 interne (Bluetooth, lettori di schede). Se la porta della radio resta fuori, macOS non la vede:
  si corregge con `\anathema\usbmap.txt` sulla chiavetta (docs/usb-port-map.md di Anathema).
- **Sospensione:** dopo il risveglio la radio Intel di solito ricarica il firmware; non provato.
- **Licenze:** i kext GPL vanno distribuiti con il loro sorgente (basta il link alla release); il firmware Intel va
  insieme alla sua licenza. Nel repository non c'è nessun binario.

## 7. Piano per il PC vero

Dati da chiedere (la sonda `hwprobe` della live li raccoglie già quasi tutti):
1. il rapporto `hwprobe` del Latitude: nella sezione USB, `bluetooth` dà `8087:0a2b` con `bus_port` (porta della radio) e
   la versione USB dei controller; serve per sapere a quale porta sta la radio. **Proposta per `hwprobe/usb.py` (non
   fatta):** aggiungere `bcdDevice` (versione del firmware in ROM della radio) e, per i controller, il numero di porte
   dell'xHCI;
2. dopo il primo avvio di macOS 27 sul PC: `\anathema\boot.log` dalla chiavetta (righe `usb map 00:14.0: ...`) e la cartella
   `\anathema\firmware-acpi\` (tabelle ACPI salvate dal caricatore): dicono se la porta della radio è tenuta.

Passi, in ordine (ognuno si prova da solo, senza toccare il resto):
1. **Solo firmware:** IntelBluetoothFirmware + IOBluetoothFamily (+ IOBluetoothHIDDriver per tastiere e mouse Bluetooth)
   nella collezione (`chiavetta-bt.sh` con `HML_BT_RADICI`). Prova: nel registro del kernel le righe del kext
   (`IntelBluetoothFirmware`: firmware caricato, «boot» della radio) e in `ioreg` il dispositivo USB che si ripresenta dopo
   il caricamento. Niente Lilu.
2. **Variabili NVRAM:** l'NVRAM di Anathema (in AnathemaACPIPlatform) vive solo in memoria e riparte vuota a ogni avvio.
   Le due variabili (`7C436110-AB2A-4BBB-A880-FE41995C9F82:bluetoothExternalDongleFailed` = `00` e
   `...:bluetoothInternalControllerInfo` = 14 byte a zero) vanno messe a ogni avvio prima di `bluetoothd`: un piccolo kext
   nostro che le scrive in `/options` appena c'è `IONVRAM`, oppure un LaunchDaemon che lancia `nvram`. Il kext è più sicuro
   (arriva prima di launchd).
3. **Riaccendere `bluetoothd`:** rinominare `com.apple.bluetoothd.plist.off` in `.plist` sul disco installato
   (`anathema-media apfs-edit`, come in `prova-latitude-e2-avvio.yml`).
4. **Correzioni di `bluetoothd`:** due strade.
   - *Senza Lilu (consigliata):* correggere il file una volta, come fa Anathema con i suoi programmi di Tahoe
     (`fixes/fix88-patch-da.py`: parte x86_64, byte cambiati, firma ad hoc con l'identificativo e gli entitlement di
     Apple): `kVendorCheck`, `kBadChipsetCheck` (pagina per pagina, come BlueToolFixup: la prima in ogni pagina da 4 KB),
     `kBadChipsetCheck15_4`, e in `BlueTool` il nome del file. Va scritto e provato.
   - *Con Lilu:* oggi no, Lilu blocca l'avvio (§ 4). Diventerebbe possibile solo se il caricatore mettesse un `board-id`
     nell'albero dei dispositivi; servirebbe anche il kernel del KDK in `/System/Library/Kernels/kernel` sul disco e
     `-lilubetaall`.
5. **IntelBTPatcher:** non serve per cominciare (corregge la ricerca dei dispositivi LE) e sotto Anathema non può
   lavorare (§ 4). Se la ricerca LE non va, la stessa cosa si può fare senza Lilu in un piccolo kext nostro.
6. **Prova sul PC:** menu Bluetooth e Impostazioni (attivo, indirizzo), poi un mouse o una tastiera Bluetooth, poi delle
   cuffie (audio A2DP: con radio Intel ci sono problemi noti, BrcmPatchRAM 2.7.3 ha una correzione nuova).

Il BIOS del PC non va toccato per il Bluetooth (va lasciato acceso «Bluetooth» in «Wireless Device Enable»).

## File

- `tools/ricerca-latitude/e2/bt-analisi.py`: inventario dei kext Bluetooth, librerie, simboli, sequenze di BlueToolFixup
  nei programmi, riepilogo del collegamento (solo testo).
- `tools/ricerca-latitude/e2/kc-con-bt.sh`, `kcbuild-tutti.py`: collegamento con kcbuild di Anathema.
- `tools/ricerca-latitude/e2/chiavetta-bt.sh`: passo 70 di Anathema con i kext del Bluetooth (copia adattata di
  `chiavetta-amd.sh`).
- `.github/workflows/prova-latitude-e2-kc.yml` (a tavolino) e `.github/workflows/prova-latitude-e2-avvio.yml` (avvio in QEMU).
