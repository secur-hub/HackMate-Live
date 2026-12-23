# Latitude 5285: input sotto macOS 27 con Anathema (E5)

Filone E5 della sessione E: touchscreen, touchpad e tastiera della cover, penna attiva, tasti volume e accensione, PS/2.
Anathema beta1 `9a5310c`, macOS 27.3 26C62, KDK 26C60, copia personale `50842167900`. Il PC è «il PC di un amico»
(Dell Latitude 5285 2-in-1, i5-7300U, chipset Sunrise Point-LP).

**Esito in una riga:** _(vedi § 7)_

## 1. Il punto decisivo: chi fa ACPI in macOS 27 e cosa c'è nel registro di IOKit

In macOS 27.3 per x86 Apple non dà più `AppleACPIPlatform` (né `AppleACPIEC`, `AppleACPIButtons`, `AppleIntelLpssI2C`
con un driver HID sopra). **Anathema lo sostituisce con un suo kext, `AnathemaACPIPlatform`** (`tools/m27/kext/
AnathemaACPIPlatform/`, con ACPICA di Intel dentro), che è sempre nella collezione dei driver (radici
`com.apple.iokit.IOACPIFamily net.summyt.anathema.acpi` nel passo 70). Letto nei sorgenti (`platform.cpp`):

- È il platform expert (`AnathemaPlatform`, sottoclasse di `IOACPIPlatformExpert`, sul nodo `ACPI`). Carica le tabelle
  del firmware così come sono (DSDT e tutte le SSDT; il caricatore `anathema-xboot` ne aggiunge solo una per i
  processori AMD e quelle che si mettono a mano in `\anathema\acpi\*.aml` sulla chiavetta).
- **Pubblica un `IOACPIPlatformDevice` vero (la classe di Apple di IOACPIFamily) per ogni dispositivo ACPI presente**
  (`_STA` con il bit «presente»), nel piano `IOACPIPlane` e anche nel piano `IODeviceTree` (senza `\_SB`, come su un
  Mac). Su ogni nodo: nome a 4 lettere, `name` = `_HID`, `compatible` = `_HID` + `_CID`, `_ADR`, `_UID`, la memoria e le
  porte di `_CRS` (`getDeviceMemory`) e gli interrupt di `_CRS` che vanno sull'I/O APIC (`IOInterruptSpecifiers`).
  `evaluateObject` esegue i metodi AML con ACPICA (anche `_DSM` con pacchetti come argomento, aggiunto per l'I2C-HID).
  Quindi `IONameMatch` su `IOACPIPlatformDevice` funziona come con il kext di Apple.
- **Non** mette `acpi-path` (né `acpi-device`) sui dispositivi PCI: lo dice anche il commento in `AnathemaI2CHID.cpp`.
- **Non** traduce i `GpioInt` di `_CRS`: un dispositivo con l'interrupt su un pin GPIO non ha `IOInterruptSpecifiers`.
- `_OSI`: ACPICA risponde «sì» a tutte le versioni di Windows (fino a Windows 2022) e «no» a `Darwin`. Il DSDT del Dell
  vede quindi un Windows 10: i dispositivi I2C che i Dell accendono solo con `OSYS` da Windows 8 in su restano accesi,
  senza le SSDT `XOSI` che servono con OpenCore.
- Eventi ACPI (SCI, `_Lxx`/`_Exx`, `Notify`) solo con l'argomento di avvio `anacpi_events=1` (lo mette `M27_LAPTOP=1`).
  Non gestisce le query dell'embedded controller (`_Qxx`) né gli eventi su GPIO (`_AEI`).

**Conseguenze:** i kext che cercano il nodo ACPI da sé (con `IOACPIPlatformDevice` come provider o cercando nel piano
`IOACPIPlane`) funzionano; quelli che leggono `acpi-path` sul dispositivo PCI no. VoodooI2C, per i controller I2C PCI
del Latitude (8086:9d60/9d61, personalità `VoodooI2CPCISunrisePointController`), fa proprio così
(`VoodooI2CPCIController::getACPIDevice`): senza `acpi-path` `start` esce subito con «Could not get ACPI device for PCI
provider» e non tocca l'hardware. **Sotto Anathema VoodooI2C non parte** sui controller PCI.

## 2. Cosa esiste

| Progetto | Versione (release ufficiale) | Licenza | Cosa fa | Cosa chiede | Sotto Anathema |
| --- | --- | --- | --- | --- | --- |
| **AnathemaI2CHID** (in Anathema) | `9a5310c` (compilato dai sorgenti nel passo 70 con `M27_LAPTOP=1`) | MIT (Anathema) | driver DesignWare per i controller I2C Intel LPSS in PCI (anche 9d60-9d65 del Sunrise Point-LP) e in ACPI (solo Haswell/Broadwell `INT33C2/3`, `INT3432/3`) e AMD; HID-over-I2C per ogni figlio ACPI del controller con `_DSM` HID; un `IOHIDDevice` per dispositivo con `HIDDefaultBehavior` (senza, l'`IOHIDEventDriver` di 27 lo ignora) | IOACPIFamily, IOHIDFamily, IOPCIFamily; il nodo ACPI lo trova da sé (figlio della radice PCI con lo stesso `_ADR`) | **fatto per questo**; provato da Anathema solo in QEMU; `GpioInt` su Intel: **letto ogni 8 ms** (nessun driver GPIO Intel); touchpad di precisione solo in modo mouse (niente gesti) |
| **AnathemaPS2** (in Anathema) | idem | MIT | tastiera e mouse PS/2 come HID, tre tasti volume | `PNP0303`/`PNP0F13` o interroga l'i8042 | serve solo se il Latitude ha un i8042 (probabilmente no, da vedere nelle tabelle) |
| **AnathemaPlatform** (in Anathema) | idem | MIT | batteria, alimentatore, coperchio, retroilluminazione (`_BCM`, tasti luminosità come `Notify` 0x86/0x87), EC | ACPI | filone E6; qui conta solo che entra con `M27_LAPTOP=1` |
| **VoodooI2C** | 2.9.1 (`VoodooI2C-2.9.1-RELEASE.zip`, sha256 `368e5eb60794583c340764813bd7e8244e94d3d3c06ea5b67034addd539487f4`) | GPL-3.0 | controller I2C (PCI: Sunrise Point 9d60-9d63 e successivi; ACPI: solo `INT33C2/3`, `INT3432/3`, AMD) | IOACPIFamily 1.4, IOPCIFamily 2.9, IOHIDFamily 2.0, VoodooGPIO 1.1, VoodooI2CServices 1.0; **`acpi-path` sul dispositivo PCI** (lo mette AppleACPIPlatform) | **non parte** (manca `acpi-path`, § 1) |
| VoodooGPIO (plug-in di VoodooI2C) | 1.1 | GPL-3.0 | GPIO Intel per gli interrupt `GpioInt` (anche `INT344B`, Sunrise Point-LP) | IOACPIFamily 1.4; nodo ACPI `INT344B` con memoria in `_CRS` | si aggancerebbe al nodo di Anathema (match per nome), ma serve solo a VoodooI2C |
| VoodooI2CServices (plug-in) | 1 | GPL-3.0 | servizio di registro | kpi | sì (non fa niente da solo) |
| VoodooInput (plug-in di VoodooI2C e di VoodooPS2) | 1.1.6 | GPL-2.0 | emula un trackpad Apple (Magic Trackpad 2) per i gesti | IOHIDFamily; lato macOS `AppleMultitouchTrackpadHIDEventDriver` e `MultitouchHID.plugin` di `AppleMultitouchDriver` | _(vedi § 3: c'è in 27?)_ |
| VoodooI2CHID | 1 (nel pacchetto 2.9.1) | GPL-3.0 | HID su I2C, touchscreen, penna, touchpad di precisione, sensor hub | VoodooI2C 2.0 | dipende da VoodooI2C |
| **VoodooPS2Controller** | 2.3.7 (`VoodooPS2Controller-2.3.7-RELEASE.zip`, sha256 `d5483298736ba4b3b82c7203d9a46968c668fb7af732b8b22c2096deb0acf83f`) | APSL-2.0 | tastiera e touchpad PS/2 | IOACPIFamily; nodo `PNP0303` | conflitto con AnathemaPS2; serve solo se c'è un i8042 |
| BrightnessKeys | (acidanthera) | BSD-3 | tasti luminosità da `Notify` | **Lilu** | non serve: AnathemaPanel fa già 0x86/0x87; Lilu è del filone E4/E6 |
| intel-hid / intel-vbtn (Linux) | — | — | tasti volume e accensione del tablet (`INT33D5`, 5-button array con `HEBC`/`HDMM`; `INT33D6`) | ACPI con `Notify` | **nessun driver in 27 né in Anathema** |

Release scaricate dalle pagine ufficiali di GitHub (VoodooI2C/VoodooI2C, acidanthera/VoodooPS2), con sha256 fissato in
`.github/workflows/prova-latitude-e5.yml`; non stanno nel repository. Lilu non serve a nessuno di questi kext (solo a
BrightnessKeys).

## 3. Collegamento nella collezione di macOS 27 (kcbuild di Anathema)

_(run, in attesa)_

## 4. Prova in QEMU

_(run, in attesa)_

## 5. Il Latitude 5285: cosa si sa e cosa no

_(in scrittura)_

## 6. Rischi e piano per il PC vero

_(in scrittura)_

## 7. Riepilogo

_(in scrittura)_
