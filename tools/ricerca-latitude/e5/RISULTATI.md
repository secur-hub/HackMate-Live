# Latitude 5285: input sotto macOS 27 con Anathema (E5)

Filone E5 della sessione E: touchscreen, touchpad e tastiera della cover, penna attiva, tasti del volume e di accensione,
PS/2. Anathema beta1 `9a5310c`, macOS 27.3 26C62, KDK 26C60, copia personale `50842167900`. Il PC è «il PC di un
amico» (Dell Latitude 5285 2-in-1, i5-7300U, chipset Sunrise Point-LP).

**Esito in breve:**
- **Tastiera USB:** funziona già (la tastiera della cover, se è USB come si pensa, va vista sul PC).
- **Touchpad e touchscreen I2C-HID:** funzionano con `M27_LAPTOP=1` (AnathemaI2CHID), come mouse. Sul PC vero sono da
  provare.
- **VoodooI2C:** si collega senza simboli mancanti, ma da solo non parte (manca `acpi-path`). Con la nostra aggiunta
  HMLAcpiPath parte e trova il touchpad; in QEMU però i trasferimenti I2C vanno in timeout (§ 4.2, § 4.3). Per ora la
  strada è AnathemaI2CHID.
- **Tasti del tablet (volume, accensione):** oggi non funzionano, manca un driver per `INT33D5`/`INT33D6`.
- **PS/2:** probabilmente non serve.

Run: `51275771171` (fallita subito: nome del bus I2C sbagliato nel workflow), `51277541989` (riuscita, solo i driver di
Anathema), `51285767435` e `51296296826` (VoodooI2C con HMLAcpiPath, § 4.2 e § 4.3).

## 1. Il punto decisivo: chi fa ACPI in macOS 27 e cosa c'è nel registro di IOKit

In macOS 27.3 per x86 Apple non dà più `AppleACPIPlatform`, né `AppleACPIEC` o `AppleACPIButtons`. Restano invece
`AppleIntelLpssI2C` e `AppleIntelLpssI2CController`, ma senza un driver HID su I2C per x86 da metterci sopra.
**Anathema li sostituisce con un kext suo, `AnathemaACPIPlatform`** (`tools/m27/kext/AnathemaACPIPlatform/`, con
dentro ACPICA di Intel). Il kext è sempre nella collezione dei driver: le radici `com.apple.iokit.IOACPIFamily
net.summyt.anathema.acpi` stanno nel passo 70. Dai sorgenti (`platform.cpp`) e dal registro letto nella prova
(`51277541989`, servizio di launchd con `ioreg`) risulta questo:

- **È il platform expert.** La classe è `AnathemaPlatform`, sottoclasse di `IOACPIPlatformExpert` sul nodo `ACPI`.
  Carica le tabelle del firmware così come sono, cioè il DSDT e tutte le SSDT. Il caricatore `anathema-xboot` aggiunge
  solo una SSDT per i processori AMD e quelle messe a mano in `\anathema\acpi\*.aml` sulla chiavetta. Sui PC veri
  salva una copia delle tabelle del firmware in `\anathema\firmware-acpi\`.
- **Pubblica un `IOACPIPlatformDevice` per ogni dispositivo ACPI presente.** È la classe di Apple di IOACPIFamily, e
  conta il bit «presente» di `_STA`. I nodi stanno nel piano `IOACPIPlane` e anche in `IODeviceTree` (senza `\_SB`,
  come su un Mac). Nella prova: `_SB/PCI0@0/SA8@150000/TPD0@1`, cioè il controller I2C 00:15.0 con sotto il touchpad.
  Su ogni nodo ci sono:
  - il nome a 4 lettere;
  - `name` = `_HID`;
  - `compatible` = `_HID` più `_CID`. Nella prova: `<"QEMU0050","PNP0C50">`;
  - `_ADR` e `_UID`;
  - la memoria e le porte di `_CRS`;
  - gli interrupt di `_CRS` che vanno sull'I/O APIC. Nella prova: `IOInterruptControllers = ("io-apic")`,
    `IOInterruptSpecifiers = (<05000000 01000000>)`.

  `evaluateObject` esegue i metodi AML con ACPICA, compreso `_DSM` con un pacchetto come argomento. Quindi
  `IONameMatch` su `IOACPIPlatformDevice` funziona come con il kext di Apple.
- **Non** mette `acpi-path` (né `acpi-device`) sui dispositivi PCI. Nella prova nessun `IOPCIDevice` ce l'ha.
- **Non** traduce i `GpioInt` di `_CRS`. Un dispositivo con l'interrupt su un pin GPIO non ha `IOInterruptSpecifiers`.
- **`_OSI`:** ACPICA risponde «sì» a tutte le versioni di Windows fino a «Windows 2022» e «no» a `Darwin`. Il DSDT del
  Dell vede quindi un Windows 10. I dispositivi I2C che i Dell accendono solo con `OSYS` da Windows 8 in su restano
  accesi, senza le SSDT `XOSI` che servono con OpenCore.
- **Eventi ACPI** (SCI, `_Lxx`/`_Exx`, `Notify`): ci sono solo con l'argomento di avvio `anacpi_events=1`, che mette
  `M27_LAPTOP=1`. Non gestisce le query dell'embedded controller (`_Qxx`) né gli eventi su GPIO (`_AEI`).

**Conseguenze:**
- Funzionano i kext che cercano il nodo ACPI da soli, sia con `IOACPIPlatformDevice` come provider sia cercando nel
  piano `IOACPIPlane`.
- Non funzionano quelli che leggono `acpi-path` sul dispositivo PCI. VoodooI2C fa proprio così per i controller I2C
  PCI del Latitude (8086:9d60/9d61, personalità `VoodooI2CPCISunrisePointController`, in
  `VoodooI2CPCIController::getACPIDevice`). Senza `acpi-path`, `start` esce subito con «Could not get ACPI device for
  PCI provider» e non tocca l'hardware.
- VoodooI2CHID cerca i dispositivi con `IOPropertyMatch compatible = "PNP0C50"`. Con la lista `_HID`+`_CID` di
  Anathema il confronto non riesce. **Sotto Anathema VoodooI2C non parte così com'è** (rimedio in § 4.2).

## 2. Cosa esiste

| Progetto | Versione | Licenza | Cosa fa | Cosa chiede | Sotto Anathema |
| --- | --- | --- | --- | --- | --- |
| **AnathemaI2CHID** (Anathema) | `9a5310c`, compilato dai sorgenti nel passo 70 con `M27_LAPTOP=1` | MIT | Driver DesignWare per i controller I2C Intel LPSS: in PCI (compresi 9d60-9d65 del Sunrise Point-LP) e in ACPI (solo Haswell/Broadwell, `INT33C2/3` e `INT3432/3`), più AMD. Fa HID su I2C per ogni figlio ACPI del controller che ha il `_DSM` HID. Pubblica un `IOHIDDevice` per dispositivo con `HIDDefaultBehavior`: senza, l'`IOHIDEventDriver` di 27 lo ignora | IOACPIFamily, IOHIDFamily, IOPCIFamily. Il nodo ACPI lo trova da solo: è il figlio della radice PCI con lo stesso `_ADR` | **Funziona in QEMU** (§ 4). Un `GpioInt` su Intel viene **letto ogni 8 ms**, perché non c'è un driver GPIO Intel. I touchpad di precisione vanno solo in modo mouse, senza gesti. I controller I2C in modo ACPI del Sunrise Point (`INT3442`-`INT3447`) non li prende |
| **AnathemaPS2** (Anathema) | idem | MIT | Tastiera e mouse PS/2 come HID, con tre tasti del volume | `PNP0303`/`PNP0F13`, oppure interroga l'i8042 | Serve solo se il Latitude ha un i8042, probabilmente no (§ 5) |
| **AnathemaPlatform** (Anathema) | idem | MIT | Batteria, alimentatore, coperchio, retroilluminazione (`_BCM`), tasti della luminosità come `Notify` 0x86/0x87 | ACPI | È il filone E6. Qui conta solo che entra con `M27_LAPTOP=1` |
| **VoodooI2C** | 2.9.1, `VoodooI2C-2.9.1-RELEASE.zip`, sha256 `368e5eb60794583c340764813bd7e8244e94d3d3c06ea5b67034addd539487f4` | GPL-3.0 | Controller I2C. PCI: Sunrise Point 9d60-9d63 e successivi. ACPI: solo `INT33C2/3`, `INT3432/3` e AMD | IOACPIFamily 1.4, IOPCIFamily 2.9, IOHIDFamily 2.0, VoodooGPIO 1.1, VoodooI2CServices 1.0. Vuole **`acpi-path` sul dispositivo PCI**, che mette AppleACPIPlatform | **Non parte da solo** (§ 1). Con HMLAcpiPath: § 4.2 |
| VoodooGPIO (plug-in di VoodooI2C) | 1.1 | GPL-3.0 | GPIO Intel per gli interrupt `GpioInt`, compreso `INT344B` del Sunrise Point-LP | IOACPIFamily 1.4. Nodo ACPI `INT344B` con la memoria in `_CRS` | Si aggancia al nodo di Anathema (match per nome). Serve solo a VoodooI2C |
| VoodooI2CServices (plug-in) | 1 | GPL-3.0 | Servizio di registro | kpi | Sì |
| VoodooInput (plug-in di VoodooI2C e di VoodooPS2) | 1.1.6 | GPL-2.0 | Emula un trackpad Apple (Magic Trackpad 2) per i gesti | IOHIDFamily. In macOS servono `AppleMultitouchTrackpadHIDEventDriver` e `MultitouchHID.plugin` | Nel KDK di 27 ci sono `AppleMultitouchDriver.kext` 1010.6 e `AppleTopCase.kext` 1020.1, con la classe `AppleMultitouchTrackpadHIDEventDriver` (§ 3). Non provato |
| VoodooI2CHID | 1, nel pacchetto 2.9.1 | GPL-3.0 | HID su I2C, touchscreen, penna, touchpad di precisione, sensor hub | VoodooI2C 2.0 | Dipende da VoodooI2C |
| **VoodooPS2Controller** | 2.3.7, `VoodooPS2Controller-2.3.7-RELEASE.zip`, sha256 `d5483298736ba4b3b82c7203d9a46968c668fb7af732b8b22c2096deb0acf83f` | APSL-2.0 | Tastiera e touchpad PS/2 | IOACPIFamily. Nodo `PNP0303` | Si collega (§ 3), ma va in conflitto con AnathemaPS2 e serve solo se c'è un i8042 |
| BrightnessKeys | acidanthera | BSD-3 | Tasti della luminosità da `Notify` | **Lilu** | Non serve: AnathemaPanel gestisce già 0x86/0x87. E6 ha visto che **Lilu sotto Anathema blocca l'avvio** (run `51275288117`) |
| intel-hid / intel-vbtn (driver di Linux) | — | — | Tasti del volume e di accensione del tablet: `INT33D5` (5-button array con `HEBC`/`HDMM`) e `INT33D6` | ACPI con `Notify` | **Nessun driver, né in 27 né in Anathema** |

Le release vengono scaricate dalle pagine ufficiali di GitHub (VoodooI2C/VoodooI2C, acidanthera/VoodooPS2). Lo sha256 è
fissato in `.github/workflows/prova-latitude-e5.yml` e i file non stanno nel repository. Nessuno di questi kext vuole
Lilu (tranne BrightnessKeys) né firmware.

QEMU della prova: [destinal/anthem-qemu](https://github.com/destinal/anthem-qemu), ramo `anthem/v11.1.4`, commit
`caafa7ff3c629266111725aa2bc30bacce69ab1c`, licenza GPL-2.0-or-later. È QEMU 11.1.4 con i dispositivi da portatile
che usa Anathema. Viene compilato nella prova (`tools/ricerca-latitude/e5/qemu/Dockerfile`).

## 3. Collegamento nella collezione di macOS 27 (kcbuild di Anathema)

Run `51277541989`, script `chiavetta-e5.sh`, elenco `UNRESOLVED` intero.

- **Chiavetta con `M27_LAPTOP=1`:** si costruisce. Ha 77 kext (58 con codice) e una collezione da 10 MB, sotto l'area
  dei registri di 53,9 MB. Ci sono `net.summyt.anathema.acpi`, `.ps2`, `.platform`, `.i2chid`, `.amdgpio` e
  `IOUSBHostHIDDevice`. Simboli non risolti: solo i 3 soliti di AppleMobileFileIntegrity. Argomenti di avvio: si
  aggiunge `anacpi_events=1`.
- **Collegamento di prova con tutti i kext di terze parti insieme** (driver di Anathema più VoodooI2C, VoodooI2CHID,
  VoodooGPIO, VoodooI2CServices, VoodooInput e VoodooPS2Controller con i plug-in Keyboard, Mouse e Trackpad): kcbuild
  finisce con 78 kext (59 con codice) e tutti risultano collegati. **Simboli non risolti nei kext di terze parti:
  nessuno.** Restano solo i 3 di AMFI.
- **Librerie** (`kdk-input.py`; kcbuild salta in silenzio quelle che non trova): tutte quelle chieste da VoodooI2C,
  VoodooGPIO, VoodooI2CHID, VoodooInput e VoodooPS2 ci sono in 27 con una versione adatta: IOACPIFamily 1.4,
  IOPCIFamily 2.9, IOHIDFamily 2.0.0 e kpi 27.3.0. **Nessuno dipende da AppleACPIPlatform.**
- **Kext di Apple in 27 che riguardano l'input:** `IOHIDFamily` (con `IOHIDEventDriver`, `IOHIDSystem`),
  `IOUSBHostHIDDevice`, `AppleHIDKeyboard`, `AppleHIDMouse`, `AppleMultitouchDriver`, `AppleTopCase` (con
  `AppleTopCaseHIDEventDriver` e la classe `AppleMultitouchTrackpadHIDEventDriver` che VoodooInput imita),
  `AppleIntelLpssI2C`/`I2CController`/`Gspi`/`Dmac`. Mancano `AppleACPIButton`, `AppleACPIEC` e qualunque driver per
  `INT33D5`, `INT33D6`, `INT344B` o `PNP0C50`. Le personalità di 27 su `IOACPIPlatformDevice` sono 13, tutte per Mac
  (SMC, backlight, mux, pvpanic e simili).
- **Conflitti:** VoodooI2C (punteggio 9999) e AnathemaI2CHID (1000) prendono gli stessi controller PCI.
  VoodooPS2Controller e AnathemaPS2 prendono lo stesso i8042. Va scelto uno dei due per ciascuna coppia: § 4.2 e § 6.

## 4. Prova in QEMU

### 4.1 Driver di Anathema (run `51277541989`, `voodoo=no`)

La macchina è q35 senza i8042 (`i8042=off`), come un portatile senza PS/2. Ha questi dispositivi:
- `intel-lpss-i2c` a 00:15.0, cioè 8086:9d60, lo stesso controller I2C0 del Latitude;
- `i2c-hid-touchpad` a 0x2c (ACPI `QEMU0050`, `_CID PNP0C50`, interrupt dell'I/O APIC);
- `usb-kbd` e `usb-tablet` su xHCI.

Un servizio di launchd scrive `ioreg` e, ogni 3 secondi, `HIDIdleTime` sulla console. Dall'esterno `invia.py` manda,
tramite QMP, eventi a un dispositivo alla volta: in QEMU solo `usb-kbd` prende i tasti, solo il touchpad i movimenti
relativi e solo la tavoletta quelli assoluti.

- Kernel: `AnathemaI2CHID: 1 device in ACPI, standard mode`, poi `AnathemaI2CHID: 0627:0050 at 0x2c, interrupt`.
- Registro: `pci8086,9d60@15` → `AnathemaI2CHID` → `AnathemaI2CDevice` → `IOHIDInterface` (Transport I2C, pagina 1
  uso 2, cioè mouse) → `IOHIDEventDriver` → `IOHIDEventServiceUserClient`. `hidutil list` lo mostra accanto a «QEMU
  USB Keyboard» e «QEMU USB Tablet» (tutti e due `IOUSBHostHIDDevice` → `IOHIDEventDriver`).
- **Eventi arrivati a macOS** (`HIDIdleTime`, `servizio-input.py rapporto`):

  | Fase | Inattività prima | Esito |
  | --- | --- | --- |
  | tastiera USB, 12 tasti | 246 s | **arrivati** |
  | touchpad I2C, movimenti e un clic | 4 s | **arrivati** |
  | tavoletta USB, posizioni assolute | 1 s | **arrivati** |
  | touchpad I2C, seconda volta | 4 s | **arrivati** |

- Nessun panic e nessun kext rifiutato. L'unico errore è il crash di `mds` («Expected boot data disk to be non-null»),
  già noto in questa copia. In 25 minuti WindowServer non compare nella seriale, ma la prova non ne ha bisogno.

**Quindi:**
- In macOS 27 sotto Anathema **una tastiera e un puntatore USB HID funzionano già** con i kext di Apple della
  collezione. Lo dicono anche Anathema (Dell 9020 vero) e le prove della sessione A.
- **Il touchpad HID su un controller I2C Sunrise Point funziona con AnathemaI2CHID**, come mouse, con l'interrupt
  dell'I/O APIC.

### 4.2 VoodooI2C con HMLAcpiPath (run `51285767435`, `voodoo=si`)

`tools/ricerca-latitude/e5/HMLAcpiPath/` è un kext nostro di una cinquantina di righe, solo `probe`, con punteggio
100000 e una categoria sua. Gira prima di VoodooI2C e AnathemaI2CHID, non si aggancia mai e non tocca l'hardware.
Sui controller I2C Intel LPSS in PCI fa questo:
1. aspetta la risorsa `ACPI`;
2. trova il nodo ACPI con lo stesso `_ADR` sotto la radice PCI;
3. mette `acpi-path` = il suo percorso nel piano `IOACPIPlane`, come fa AppleACPIPlatform sui Mac Intel.

Si compila nella prova come i kext di Anathema (`portable/build.sh`, LLVM e anathema-kextld).

**Prima versione (run `51285767435`):**
- HMLAcpiPath si compila, entra nella collezione e funziona: `acpi-path = "IOACPIPlane:/PCI0@0/SA8@150000"` sul
  9d60.
- **VoodooI2C parte sotto Anathema:** «Starting I2C controller», «Found valid Synopsys component», «SSCN/FMCN not
  implemented» (il modello di QEMU non li ha), «Found I2C device: QEMU0050», «Found valid APIC interrupt pin (0x5)».
  Nel registro c'è la catena `VoodooI2CPCIController` → `VoodooI2CControllerNub` → `VoodooI2CControllerDriver` →
  `TPD0` (`VoodooI2CDeviceNub`).
- **VoodooI2CHID però non si aggancia.** Nella copia di lavoro la sua personalità era stata cambiata in `IONameMatch
  PNP0C50`, ma su un `IOService` normale `IONameMatch` guarda solo il nome del nodo («TPD0»). Il touchpad quindi resta
  senza driver: nella fase del touchpad arriva un solo evento, il clic, che in QEMU va alla tavoletta. Tastiera e
  tavoletta USB arrivano come prima.
- Nessun panic, nessun conflitto con AnathemaI2CHID: vince VoodooI2C, che ha il punteggio più alto, e AnathemaI2CHID
  non parte.

**Seconda versione (run `51296296826`):** VoodooI2CHID resta originale. HMLAcpiPath mette anche `compatible` =
`"PNP0C50"` (solo il `_CID`, come AppleACPIPlatform) sui figli ACPI del controller che hanno il `_CID` HID-over-I2C.
Il nodo di VoodooI2C copia le proprietà del figlio ACPI, quindi la personalità originale (`IOPropertyMatch compatible
= "PNP0C50"`) dovrebbe trovarlo. Risultato in § 4.3.

### 4.3 VoodooI2C con HMLAcpiPath, seconda versione (run `51296296826`)

- La correzione di `compatible` funziona: **VoodooI2CHID ora si aggancia** al touchpad (`VoodooI2CHIDDevice::QEMU0050`).
- Subito dopo: «VoodooI2CControllerDriver: Timeout waiting for bus to accept transfer request», «Request for HID
  descriptor failed», «Could not get HID descriptor». Il touchpad resta senza driver: nella fase del touchpad c'è solo
  il clic, e la seconda fase non arriva. Tastiera e tavoletta USB arrivano come prima. Nessun panic.
- Sullo stesso controller simulato AnathemaI2CHID legge il descrittore e funziona (§ 4.1). Il problema quindi sta tra
  VoodooI2C e il modello DesignWare di QEMU (scritto e provato con i driver di Linux e di Anathema), oppure
  nell'interrupt del controller. VoodooI2C aspetta l'interrupt PCI del controller, mentre AnathemaI2CHID legge i
  registri di stato. Non l'ho chiarito: servirebbe una traccia degli accessi al controller in QEMU. **Sul PC vero
  VoodooI2C con HMLAcpiPath resta da provare**, ed è una seconda scelta dopo AnathemaI2CHID.
- In ogni caso VoodooI2C porterebbe tre cose in più: gli interrupt GPIO con VoodooGPIO (`INT344B`), i gesti con
  VoodooInput (le classi multitouch di Apple ci sono in 27, § 3) e i suoi driver per touchscreen e penna.

## 5. Il Latitude 5285: cosa si sa e cosa no

Da fonti pubbliche:
- Il chipset è Sunrise Point-LP. Linux 7.4 (commit `194da454d5e2`, quirk in `intel-lpss`) dice che sul 5285 **l'I2C4
  è in modo ACPI (`INT3446`)**: il BIOS dà la stessa area di memoria al dispositivo `GEXP` e al controller (variabile
  `SB04`), e lì c'è la fotocamera anteriore (filone E8). Quindi su questo PC almeno un controller I2C **non** è PCI.
- Per gli altri controller non si sa dove siano il touchscreen e la penna, né se stiano in PCI (9d60/9d61, che
  AnathemaI2CHID e VoodooI2C prendono) o in ACPI (`INT3442`/`INT3443`, che oggi non prende nessuno dei due).
- Nei Dell di quegli anni il touchpad e il touchscreen I2C hanno quasi sempre l'interrupt su un **GPIO** (`GpioInt` sul
  controller `INT344B`). Con AnathemaI2CHID vuol dire lettura ogni 8 ms: funziona, ma consuma un po' di processore e
  può perdere o ripetere qualche rapporto.
- La tastiera della cover («Latitude 2-in-1 Travel Keyboard», con touchpad) si aggancia con contatti a pressione. Non
  ho trovato fonti certe che sia USB: va visto con `lsusb` sul PC. Se è USB HID, tastiera e touchpad della cover vanno
  già (§ 4.1): il touchpad come mouse, perché un touchpad di precisione USB parte in modo mouse.
- La penna (Dell Active Pen, protocollo AES) di solito passa dallo stesso controller I2C del touchscreen, come
  collezione «Pen» della pagina Digitizer. Che `IOHIDEventDriver` di 27 la trasformi in un puntatore non è provato:
  il modello di QEMU non ha un touchscreen.
- I tasti del volume e di accensione del tablet sui Dell 2-in-1 passano di solito da `INT33D5` (intel-hid, 5-button
  array) o da `INT33D6` (intel-vbtn), con `Notify`. In 27 e in Anathema non c'è nessun driver.
- PS/2: sui tablet Dell un i8042 spesso non c'è, o c'è solo nel DSDT. AnathemaPS2 in quel caso non trova niente e
  basta. VoodooPS2 non serve.

**La sonda della live (`hwprobe`)** salva già nella cartella del rapporto:
- tutte le tabelle ACPI (`acpi/*.aml`, compreso il DSDT);
- l'elenco dei dispositivi ACPI con `_HID`, `_CID`, percorso e `_STA` (`facts.json`, voce `acpi.devices`);
- i PCI e il touchpad scelto (`input.touchpad`).

Non salva:
- l'elenco dei dispositivi USB (conta solo gli «altri»);
- `/proc/bus/input/devices` completo;
- i dispositivi I2C con il controller a cui sono attaccati;
- i descrittori HID.

Proposta (non fatta, `hwprobe/` non è di E5):
- salvare `usb.devices` con vid:pid, classe e nome;
- salvare il testo di `/proc/bus/input/devices`;
- salvare `/sys/bus/i2c/devices/*` (nome e controller);
- salvare `/sys/bus/hid/devices/*/uevent` e `report_descriptor`;
- **non mettere `acpi/MSDM.aml` nei file da condividere, perché contiene la chiave di Windows.** Lo stesso vale per
  `dmi/DMI.bin`, che contiene il numero di serie.

**Cosa chiedere al proprietario** (dal PC vero, con la live; nessun dato inventato qui):
1. La cartella del rapporto di `hwprobe` (`HackMate-Live-Rapporto`): servono `facts.json` e `acpi/DSDT.aml` più
   `acpi/SSDT*.aml`. **Non** mandare `acpi/MSDM.aml` né `dmi/DMI.bin`.
2. Con la cover agganciata, dalla shell di root (F9), queste uscite di testo:

   ```
   lspci -nn | grep -iE '9d6[0-5]|serial io|i2c'
   ls -l /sys/bus/i2c/devices/
   for d in /sys/bus/i2c/devices/i2c-*/firmware_node; do echo "$d $(cat $d/path 2>/dev/null) $(cat $d/hid 2>/dev/null)"; done
   cat /proc/bus/input/devices
   lsusb; lsusb -t
   for d in /sys/bus/hid/devices/*; do echo "== $d"; cat $d/uevent; done
   dmesg | grep -iE 'i2c|hid|elan|wacom|lpss|gpio|intel-hid|vbtn|serio|i8042|5285'
   ```

3. Il modello della penna, se c'è, e se la tastiera funziona nel BIOS (sarebbe un indizio di USB).

## 6. Rischi e piano per il PC vero

**Rischi per l'avvio:**
- `anacpi_events=1` fa eseguire i metodi `_Lxx`/`_Exx` del BIOS Dell, cosa mai provata su un BIOS vero: c'è il rischio
  di una tempesta di eventi o di un metodo che si blocca. Rimedio: avviare con `anacpi_events=0` negli argomenti di
  avvio. I driver per portatili allora leggono lo stato da soli.
- AnathemaI2CHID manda `_PS0` e un reset a tutti i figli ACPI dei controller I2C PCI che hanno il `_DSM` HID. Un
  dispositivo che non risponde viene solo scritto nel registro. Non ci sono panic noti.
- VoodooI2C insieme ad AnathemaI2CHID: vince VoodooI2C (punteggio più alto). Se fallisce, IOKit passa al successivo.
  Meglio non metterli tutti e due finché la prova § 4.2 non lo conferma.
- Nessun kext di questo filone vuole Lilu (che sotto Anathema blocca l'avvio, E6).

**Piano:**
1. **Prima la tastiera USB.** Già ora, con una chiavetta normale, la tastiera della cover dovrebbe funzionare se è
   USB. Per la prima prova tenere a portata una tastiera e un mouse USB (consiglio di Anathema per i portatili).
2. **Chiavetta con `M27_LAPTOP=1`.** È la stessa del filone E6 (batteria, coperchio, luminosità) e porta
   AnathemaI2CHID. Oggi `costruisci-in-alpine.sh` e `chiavetta-intel.sh` non passano `M27_LAPTOP`: va aggiunto da chi
   tiene quei file (la sessione E coordinatrice e D). `chiavetta-e5.sh` mostra come si fa (passo 70 con
   `M27_LAPTOP=1` e `M27_KEXT_LINUX=1`, intestazioni dell'SDK con AGREE).
3. **Leggere sul PC** (dalla console o dalla seriale USB, `anusbcon=1`, oppure dal registro di avvio
   `\anathema\boot.log`) cosa scrive AnathemaI2CHID: quanti dispositivi in ACPI, vid:pid, «interrupt» o «polled».
   Se scrive «polled» e il touchscreen risponde male, il passo successivo è un driver GPIO Intel per `INT344B` (vedi
   il punto 5).
4. **Se i controller del touchscreen sono in modo ACPI** (`INT3442`/`INT3443` nel DSDT, niente 9d60/9d61 in `lspci`):
   copia di AnathemaI2CHID con queste ID in più e l'uscita dal reset LPSS a 0x204 anche in modo ACPI. È una piccola
   modifica, da fare solo se le tabelle lo confermano. Il BIOS del Dell non ha opzioni per passare i controller in PCI.
5. **Interrupt GPIO:** un driver `INT344B` sul modello di `AnathemaAMDGPIO` (porting di `pinctrl-sunrisepoint` di
   Linux o di VoodooGPIO), oppure VoodooI2C con HMLAcpiPath (§ 4.2), che usa già VoodooGPIO.
6. **Tasti del tablet:** un piccolo kext per `INT33D5` (`HDEM`/`HEBC`, `Notify` 0xC4-0xC7 per il volume, 0xCE/0xCF
   per l'accensione), con `anacpi_events=1`. Da scrivere solo dopo aver visto il DSDT.
7. BIOS: nessuna modifica serve per l'input. Niente da aggiornare né da flashare.

## 7. Riepilogo

| Pezzo | Come | Esito |
| --- | --- | --- |
| Tastiera della cover (se USB) | `IOUSBHostHIDDevice` + `IOHIDEventDriver` di Apple, già nella collezione | **funziona** (QEMU, run `51277541989`); bus da verificare sul PC |
| Touchpad della cover | USB: come la tastiera, in modo mouse. I2C: come il touchscreen | **funziona con** USB HID o `M27_LAPTOP=1` (QEMU), **da provare sul PC** |
| Touchscreen I2C-HID | AnathemaI2CHID (`M27_LAPTOP=1`), interrupt GPIO letto ogni 8 ms | **funziona con `M27_LAPTOP=1`** (QEMU, touchpad sul 9d60), **da provare sul PC** (bus, GPIO, digitizer) |
| VoodooI2C + VoodooGPIO + VoodooI2CHID + VoodooInput | si collega senza simboli mancanti; con HMLAcpiPath parte e trova il dispositivo, ma in QEMU i trasferimenti vanno in timeout | **da provare sul PC** (seconda scelta) |
| Penna attiva | collezione Pen sul controller del touchscreen | **da provare sul PC** |
| Tasti volume e accensione (`INT33D5`/`INT33D6`) | nessun driver | **non supportato oggi** (serve un kext nuovo) |
| PS/2 (AnathemaPS2 / VoodooPS2) | probabilmente nessun i8042 | **non serve** (da confermare nel DSDT) |

Run fatte: `51275771171` (fallita, nome del bus), `51277541989` (driver di Anathema: tutto arriva),
`51285767435` (VoodooI2C parte, VoodooI2CHID non si aggancia), `51296296826` (VoodooI2CHID si aggancia, timeout I2C).

**Esito del filone: «funziona con `M27_LAPTOP=1`»** per la tastiera USB e per il touchpad e il touchscreen I2C-HID
come mouse (QEMU). Tutto il resto è **«da provare sul PC»**: il bus della cover, i controller I2C in PCI o in ACPI,
gli interrupt GPIO, la penna e VoodooI2C. I tasti del tablet sono **«non supportabili oggi»**: serve un kext nuovo,
dopo aver visto il DSDT.
