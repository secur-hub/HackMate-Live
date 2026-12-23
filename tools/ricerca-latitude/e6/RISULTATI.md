# Latitude 5285: batteria, alimentatore, luminosità, tasti Fn e sensori sotto macOS 27 con Anathema (E6)

Questo è il filone E6 della sessione E. Il PC è quello di un amico: un Dell Latitude 5285 2-in-1 (i5-7300U Kaby Lake,
schermo eDP 1920x1280, tastiera-cover staccabile). Il sistema è macOS 27.3 (26C62), avviato con Anathema v0.1.0-beta1
(`9a5310c`), con il KDK 26C60. Non ho inventato nessun dato del PC vero: quello che serve sapere del PC è elencato
in § 7.

**In breve.**
- **Batteria, alimentatore e coperchio: «funziona con» i driver da portatile di Anathema** (`M27_LAPTOP=1`, kext
  `AnathemaPlatform`). L'ho provato in QEMU con la nostra copia: batteria al 75 %, coperchio, EC, nessun panic.
  Con l'EC Dell vero è **da provare sul PC**.
- **Luminosità: da provare sul PC.** Dipende dal `_BCM` del BIOS Dell e dal framebuffer di D.
- **Tasti:** il volume dalla tastiera USB va da solo. I tasti della luminosità sono **da provare sul PC**.
- **Accelerometro, rotazione automatica e sensore di luce: non supportabili** oggi.
- **Temperature e ventole: non supportabili senza Lilu.**
- **Lilu e VirtualSMC: non servono, e oggi sotto Anathema non funzionano.** Lilu blocca l'avvio (§ 5).

Run: `51275284966` (variante laptop) e `51275288117` (variante lilu), workflow `prova-latitude-e6`.

## 1. Tabella

| Pezzo | Come si fa sotto macOS 27 + Anathema | Esito | Prova |
| --- | --- | --- | --- |
| Batteria (percentuale, mAh, carica/scarica, tempo) | `AnathemaBattery` (in `AnathemaPlatform`): legge `_BIX`/`_BIF`/`_BST` dal BIOS e pubblica una sorgente di classe `AppleSmartBattery` per powerd e la barra dei menu | **funziona con `M27_LAPTOP=1`** | QEMU: «AnathemaBattery: 75%, 3000/4000 mAh, on battery» (run 51275284966) |
| Embedded controller Dell (dove il BIOS tiene i dati della batteria) | `AnathemaEC`: dà all'AML del BIOS lo spazio degli indirizzi dell'EC (porte 0x62/0x66 o quelle del `_CRS`) e chiama `_REG` | **da provare sul PC** (Anathema non l'ha mai provato su un EC vero; QEMU non ne ha) | QEMU: «AnathemaEC: ports 0x62/0x66, address space handler 0x0» (registrato) |
| Alimentatore (AC) | `AnathemaBattery` segue `_PSR` dell'adattatore `ACPI0003` | funziona con `M27_LAPTOP=1` (QEMU), da provare sul PC | stessa run |
| Coperchio / modalità tablet | `AnathemaLid` (`PNP0C0D`, `_LID`) | coperchio aperto letto. Chiuderlo non manda a dormire (limite noto di Anathema). Sul 5285 la tastiera è staccabile: probabilmente niente `PNP0C0D` (da vedere nel DSDT) | QEMU: «AnathemaLid: lid open» |
| Eventi ACPI (Notify) | `AnathemaACPIPlatform` con `anacpi_events=1` (lo mette `M27_LAPTOP=1`) | funziona in QEMU. Le query dell'EC (`_Qxx`) **non sono gestite**: la batteria si rilegge ogni 10 s | QEMU: «events on GSI 9: AE_OK» |
| Luminosità dello schermo | (a) `AnathemaPanel`/`AnathemaBacklight`: `_BCL`/`_BCM`/`_BQC` del BIOS. (b) la strada dei Mac: `AppleBacklight.kext` (`AppleIntelPanelA`, c'è in 27 x86_64) su un dispositivo ACPI di nome «backlight» (PNLF), con il framebuffer Intel di Tahoe che regola il PWM | **da provare sul PC** (§ 3b) | inventario KDK (run 51275288117) |
| Tasti luminosità | Se il BIOS li manda come `Notify(0x86/0x87)` sull'uscita video, `AnathemaHotKeys` li trasforma in tasti HID. Se arrivano dalla tastiera USB come tasti HID, ci pensa macOS | **da provare sul PC** | — |
| Tasti volume (tastiera-cover) | Tasti HID standard di una tastiera USB: `IOHIDFamily`/`AppleHIDKeyboard` di 27 | dovrebbe funzionare (non provato) | — |
| Pulsanti laterali del tablet (volume, rotazione) | Su Dell 2-in-1 di solito passano da `INT33D5` (Intel HID event filter) o `INT33D6` (virtual buttons): in macOS nessun driver | **non supportabile** oggi (servirebbe un piccolo kext nostro, § 6) | — |
| Accelerometro, rotazione automatica | Probabilmente sensore HID dietro l'Intel Integrated Sensor Hub (ISH, su Kaby Lake-U 8086:9D35) | **non supportabile**: macOS non ha un driver ISH, e i kext di Apple per l'accelerometro in 27 sono solo arm64 | inventario KDK |
| Sensore di luce ambiente | ISH, oppure `ACPI0008` (`_ALI`) | **non supportabile** con l'ISH; con `ACPI0008` solo SMCLightSensor (vuole Lilu) | inventario KDK |
| Temperature CPU, ventola | SMCProcessor (MSR), SMCDellSensors (SMM Dell): plug-in di VirtualSMC, vogliono Lilu | **non supportabile senza Lilu**. Anathema non ha un sostituto | run 51275288117 |
| SMC Apple | `AppleSMC` di 27 è nella collezione di Anathema (`kc-roots.txt`), si aggancia solo a un dispositivo ACPI `APP0001`, che un PC non ha: resta fermo. macOS 27 parte lo stesso senza SMC | non serve | inventario, mappa della collezione |
| Gestione energetica del processore | `X86PlatformPlugin` c'è in 27, ma vuole `AppleACPICPU` e `AppleSMC`: sotto Anathema non parte. Niente `AppleIntelCPUPowerManagement` | il processore resta alle impostazioni del firmware (rischio di calore e consumi: § 4) | inventario |

## 2. Cosa esiste

### 2.1 Anathema stesso (licenza MIT, `summythq/anathema`)

- `tools/m27/kext/AnathemaACPIPlatform`: è il gestore della piattaforma che sotto Anathema prende il posto di
  `AppleACPIPlatform`, che in 27 per x86 non esiste più. Dentro c'è ACPICA di Intel (licenza BSD-3). Pubblica un nodo
  `IOACPIPlatformDevice` per ogni dispositivo del DSDT/SSDT, con `evaluateObject`, `Notify` e così via. **È lui a pubblicare
  i dispositivi ACPI in 27**: risponde alla domanda di § 3.3 dello stato dei lavori. È già in ogni chiavetta di Anathema
  e nella nostra copia.
- `tools/m27/kext/AnathemaPlatform` (bundle `net.summyt.anathema.platform`): `AnathemaEC`, `AnathemaBattery`
  (che pubblica la sua classe `AppleSmartBattery`), `AnathemaLid`, `AnathemaPanel`/`AnathemaBacklight`/`AnathemaHotKeys`.
  Si accende con `M27_LAPTOP=1` nel passo `70-stick(-portable).sh`, che compila anche `AnathemaPS2`, `AnathemaI2CHID` e
  `AnathemaAMDGPIO` e aggiunge `anacpi_events=1`. **La nostra copia `50842167900` è stata costruita senza `M27_LAPTOP`**
  (`costruisci-in-alpine.sh` non lo esporta): per ora la live non ha i driver da portatile.
- Documentazione: `tools/m27/drivers/PLATFORM.md` (laptop: batteria, coperchio, luminosità, sonno) e
  `tools/m27/drivers/handoff/laptop.md`. Sul PC vero Anathema non l'ha mai provato: i primi portatili veri previsti
  sono un ThinkPad e «un Dell o HP business di 8ª gen o successivo».
- Il caricatore (`anathema-xboot`) **salva una copia delle tabelle ACPI del firmware** in `\anathema\firmware-acpi\` sulla
  chiavetta al primo avvio su un PC vero. **Non sa aggiungere SSDT nostri**: aggiunge solo quello che genera lui per i
  processori AMD.

### 2.2 VirtualSMC e plug-in (acidanthera, BSD-3-Clause)

Release ufficiali scaricate nella run con lo sha256 fissato in `prova-latitude-e6.yml` (non stanno nel repository):

| Pacchetto | Versione | sha256 dello zip | Contenuto |
| --- | --- | --- | --- |
| `Lilu-1.7.2-RELEASE.zip` (github.com/acidanthera/Lilu) | 1.7.2 | `53967d7dcfaab01023a33df2e969a89522f13d6654a6a56ac4711b62dabf3ab8` | Lilu.kext |
| `VirtualSMC-1.3.8-RELEASE.zip` (github.com/acidanthera/VirtualSMC) | 1.3.8 | `2e29a8aaf91b4eb0bcdf5913ed17e70f5cf76531122acd4132eff7813a54de8b` | VirtualSMC, SMCBatteryManager, SMCProcessor, SMCSuperIO, SMCLightSensor, SMCDellSensors |

Nei sorgenti ci sono già Lilu 1.7.3 e VirtualSMC 1.3.9, ma senza release pubblicata: la 1.7.2 e la 1.3.8 sono le
ultime uscite.

Cosa vogliono:
- **Tutti vogliono Lilu.** Lilu è nato per partire presto tramite OpenCore e correggere il kernel e i kext in memoria.
- VirtualSMC si aggancia a `AppleACPIPlatformExpert`, che in 27 non c'è (§ 3.1). Poi si fa passare per il dispositivo
  `APP0001`, così `AppleSMC` gli si attacca sopra. Con Lilu intercetta gli accessi MMIO dell'SMC (instrada
  `_kernel_trap`) e corregge `AppleSMC`.
- SMCBatteryManager legge `_BIF`/`_BIX`/`_BST` dai nodi `PNP0C0A` (con qualsiasi piattaforma ACPI) e fa da controller
  SMBus finto per `AppleSmartBatteryManager` di Apple.
- SMCProcessor vuole nodi `processor` con `processor-index`. Quelli di Anathema si chiamano `cpu`: non si aggancerebbe.
- SMCSuperIO vuole un chip Super I/O, che un portatile non ha.
- SMCDellSensors usa le chiamate SMM del BIOS Dell (ventola e temperature).
- SMCLightSensor vuole un `ACPI0008`.

### 2.3 Kext di Apple in macOS 27 (KDK 26C60, solo nomi e numeri: run 51275288117)

- **C'è, x86_64:**
  - `AppleSMC` 3.1.9 (si aggancia a `APP0001`);
  - `AppleSmartBatteryManager` 161.0.0 (vuole `AppleSMC` come fornitore);
  - `IOSMBusFamily` 1.1, `AppleSMBusController`, `AppleSMBusPCI`;
  - `AppleBacklight` 180.12 (`AppleIntelPanelA`, si aggancia a un `IOACPIPlatformDevice` di nome `backlight`),
    `AppleBacklightExpert`, `AGDCBacklightControl`;
  - `IOGraphicsFamily` (con `AppleBacklightDisplay`);
  - `X86PlatformPlugin`, `IOPlatformPluginFamily`, `ACPI_SMC_PlatformPlugin` (questi tre vogliono `AppleACPICPU`);
  - `AppleHIDKeyboard`, `AppleIntelLpssI2C`/`I2CController`, `IOHIDPowerSource`, `AppleHIDALSService` (sensori di luce
    USB-HID).
- **Non c'è:** `AppleACPIPlatform`, `AppleACPIEC`, `AppleACPIButtons`, `AppleSMCLMU`, `AppleLMUController`,
  `AppleIntelCPUPowerManagement`.
- **Solo arm64:** `AppleEmbeddedAccelerometer`, `AppleEmbeddedNewAccelerometer`, `AppleEmbeddedLightSensor`,
  `AppleEmbeddedTempSensor`, `AppleALSColorSensor`, `AppleLMBacklight`.
- QEMU 11.1.4 (alpine 3.25) **non ha** `acpi-battery`, `acpi-ac-adapter` né `acpi-lid`. Ce li ha solo il QEMU modificato
  degli autori di Anathema. Ha `isa-applesmc`. La batteria finta l'ho fatta con l'SSDT di Anathema
  (`AnathemaPlatform/fake_ssdt.py`, `-acpitable`), che funziona con il QEMU normale.

## 3. Collegamento nella collezione dei driver di 27 (kcbuild di Anathema)

Run `51275288117`, passo «A tavolino». Il collegamento è quello vero del passo 70 della copia (`M27_LAPTOP=1`),
ripetuto con gruppi di kext in più (`e6-analisi.py gruppi`).

| Gruppo | kcbuild | Simboli non risolti nuovi | Classi doppie |
| --- | --- | --- | --- |
| base (passo 70 con laptop, Lilu, VirtualSMC, SMCProcessor, SMCBatteryManager, SMCLightSensor) | ok | solo `IOService::_RESERVEDIOService0/1` in Lilu, VirtualSMC, SMCProcessor (caselle di vtable che kcbuild riempie da IOService) + i 3 soliti di AMFI | nessuna |
| + SMCDellSensors, SMCSuperIO | ok | gli stessi due `_RESERVED` in SMCDellSensors | nessuna |
| + `AppleSmartBatteryManager` di Apple (con o senza VirtualSMC) | ok | nessuno | **`AppleSmartBattery`: in `net.summyt.anathema.platform` e in `com.apple.driver.AppleSmartBatteryManager`** |

- **Librerie:** tutte quelle chieste dai kext di acidanthera esistono in 27 con versione compatibile (`IOACPIFamily` 1.4,
  `IOSMBusFamily` 1.1, `kpi` 27.3.0). Nessuna dipende da `AppleACPIPlatform`. La collezione con tutto dentro pesa 10,5 MB
  e resta sotto l'area dei registri.
- **Conflitto vero:** il kext di Apple per la batteria e `AnathemaPlatform` definiscono tutti e due la classe
  `AppleSmartBattery`. Insieme, il secondo dei due non si carica. Quindi **o la batteria di Anathema o la catena
  VirtualSMC → SMCBatteryManager → AppleSmartBatteryManager, mai tutte e due.** La seconda però ha bisogno di Lilu (§ 5)
  e di un AppleSMC che parli con VirtualSMC: oggi non è percorribile.
- Il collegamento statico riesce, ma non dice se Lilu funziona: è l'avvio a dirlo (§ 5).

## 3b. Luminosità: cosa si sa e cosa no

Sul PC vero D ha visto che macOS accende la retroilluminazione al 100 %. Le strade sono due:
1. **`AnathemaPanel`** (già in `M27_LAPTOP=1`). Cerca nel DSDT l'uscita video con `_BCL`/`_BCM` (sui Dell di solito
   `\_SB.PCI0.GFX0.DD1F` o simile) e regola la luce chiamando `_BCM`. Due limiti:
   - Sui portatili Intel recenti `_BCM` spesso scrive solo nella OpRegion della grafica (ASLE) e aspetta che sia il driver
     grafico a muovere il PWM. Il framebuffer di Apple non lo fa, quindi la luce potrebbe non cambiare.
   - Il cursore della luminosità di 27 non arriva al pannello (lo scrive Anathema). Solo i tasti e
     `AnathemaBrightness` muovono `_BCM`.
2. **La strada dei Mac:** `AppleBacklight.kext` (`AppleIntelPanelA`, c'è in 27) su un dispositivo ACPI `backlight`, con
   il framebuffer Intel di Tahoe (D) che regola da solo il PWM del pannello eDP. Sugli hackintosh lo fa l'SSDT-PNLF più
   WhateverGreen. Sotto Anathema:
   - mancano l'SSDT (il caricatore non ne aggiunge) e WhateverGreen (vuole Lilu);
   - su Kaby Lake WhateverGreen di solito corregge anche i registri del PWM;
   - servirebbe un kext nostro che pubblichi un nodo «PNLF» (`IOACPIPlatformDevice` con `compatible` = `backlight`,
     come fa VirtualSMC per `APP0001`), da mettere in `HMLGraficaIntel` di D o in un kext a parte;
   - va tolta la personalità `AnathemaPanel`, perché i nodi `backlight` sarebbero due.

   Da decidere con D, solo dopo aver visto sul PC vero se `_BCM` funziona.

## 4. Prova in QEMU (copia personale `50842167900`, run `51275284966`, variante laptop)

Chiavetta rifatta con `M27_LAPTOP=1` (`chiavetta-e6.sh`), con il portatile finto nell'SSDT di Anathema: batteria
3000/4000 mAh in scarica a 1000 mA, AC staccato, coperchio aperto, EC0 con `_CRS` 0x62/0x66. Processore EPYC
simulato, 20 minuti:
- `AnathemaACPI`: 1 CPU, 24 ingressi IOAPIC, «events on GSI 9: AE_OK», NVRAM in RAM;
- «AnathemaEC: ports 0x62/0x66, address space handler 0x0» (gestore registrato);
- **«AnathemaBattery: 75%, 3000/4000 mAh, on battery»**;
- «AnathemaLid: lid open»;
- `AnathemaPS2`: tastiera e mouse dell'i8042 di q35 aperti da `IOHIDEventDriver` (per E5);
- **nessun panic, nessun kext rifiutato.** Lo schermo si accende del tutto dopo 4 minuti e cambia ogni minuto fino alla
  fine, come nelle prove della grafica. L'unico crash è quello già noto di `mds` («Expected boot data disk to be
  non-null»), che c'è anche senza questi driver (§ 3.5b dello stato).

`pmset -g batt` e `ioreg` non li ho letti: servirebbe un programma lanciato da launchd come in `prova-sottotipo-cpu`.
Gli autori di Anathema hanno già visto in QEMU che `pmset` e la barra dei menu seguono la batteria (su 26C5056a). Qui è
confermato solo il lato kernel sulla nostra copia 26C62.

## 5. Lilu sotto Anathema (conclusione mia, per E2 ed E4)

**Oggi Lilu blocca l'avvio di macOS 27 sotto Anathema.** Run `51275288117`, variante lilu: come la variante laptop, più
Lilu, VirtualSMC (con la personalità spostata su `IOACPIPlatformExpert` e `io-apic`), SMCProcessor, SMCBatteryManager
e SMCLightSensor, con gli argomenti `-lilubetaall -vsmcbeta`.

1. **Chi lo carica e quando.** kcbuild lo mette nella collezione come un kext qualsiasi, e IOKit lo avvia (personalità
   su `IOResources`, oppure come libreria di VirtualSMC). Nella pratica: «Lilu config: force enabling on an unsupported
   operating system due to beta flag». macOS 27 è Darwin 26, Lilu 1.7.2 arriva fino a Tahoe (25): senza
   `-lilubetaall` si spegne da solo.
2. **Si blocca subito:**
   - «Lilu efi: invalid or unsupported firmware abi»: niente servizi EFI a runtime sotto Anathema;
   - poi «Lilu dev: failed to obtain model information, retrying...» **all'infinito** (300 000 righe in 20 minuti).
     Lilu aspetta `board-id` e `model` in `/efi/platform` o nella radice del device tree. Il caricatore di Anathema
     scrive solo `model` = `Anathema1,1` e `compatible` = `ACPI` (`crates/anathema-xboot/src/dt.rs`), mai `board-id`.
   - L'avvio resta fermo: schermo al 4 %, mai cambiato, nessun driver da portatile partito.
3. **Anche con un `board-id`** (bisognerebbe cambiare il caricatore di Anathema, o fare un Lilu nostro corretto)
   resterebbero due ostacoli, visti nei sorgenti:
   - Lilu trova i simboli del kernel cercando in memoria una collezione `MH_FILESET` (Big Sur e dopo), oppure leggendo
     `/System/Library/Kernels/kernel` dal disco. Anathema carica il kernel da solo e la collezione di kcbuild non è un
     fileset.
   - kcbuild **toglie il `__LINKEDIT` e la tabella dei simboli** a ogni kext della collezione. Lilu quindi non può
     risolvere i simboli dei kext che deve correggere (`AppleSMC` per VirtualSMC, `AppleHDA` per AppleALC, il framebuffer
     per WhateverGreen).
4. **Quindi sotto Anathema la strada non è Lilu.** È quella che Anathema e noi usiamo già: correggere i kext *prima*,
   a file, quando si costruisce la collezione (`--override` con copie corrette come `gen_kext_overrides.py`,
   `amd-entitlement.py`), oppure con kext nostri che non correggono nessuno (`HMLGraficaIntel`, i kext di Anathema).
   Il collegamento di Lilu e dei plug-in riesce (§ 3): il problema è solo quando gira.

## 6. Rischi e piano per il PC vero

**Rischi:**
- `M27_LAPTOP=1` non è mai stato avviato da Anathema su un portatile vero. Nel caso peggiore:
  - `AnathemaEC` scrive sulle porte dell'EC Dell mentre il BIOS (SMM) le usa: l'accesso non è protetto dal global lock
    `_GLK`, e Anathema lo dice. Possono uscire letture sbagliate della batteria o, raramente, un EC bloccato fino allo
    spegnimento;
  - `anacpi_events=1` esegue i metodi `_Lxx`/`_Exx` del BIOS Dell, mai provati. Se uno si blocca, l'avvio si ferma.
  - Rimedio: togliere `anacpi_events=1` da `xargs.txt` (i driver vanno a polling) oppure rifare la chiavetta senza
    `M27_LAPTOP`.
- La classe `AppleSmartBattery` doppia: **mai** mettere `AppleSmartBatteryManager` di Apple nella collezione insieme ad
  `AnathemaPlatform`.
- **Mai** Lilu nella collezione finché il caricatore non dà un `board-id`: l'avvio si blocca.
- Senza gestione energetica (niente XCPM/`X86PlatformPlugin` sotto Anathema) il processore va alle impostazioni del
  firmware. Sui Kaby Lake-U Intel di solito il BIOS lascia fare l'HWP (Speed Shift) all'hardware: da verificare
  (temperatura, ventola, autonomia).

**Piano:**
1. **Dal PC vero, con la live HackMate** (prima di tutto):
   - il rapporto completo di `hwprobe`, che **copia già le tabelle ACPI** (`acpi/*.aml`, DSDT e SSDT) e l'elenco dei
     dispositivi ACPI con `_HID`: si vedono EC (`PNP0C09`), batteria (`PNP0C0A`), AC, coperchio, `INT33D5`/`INT33D6`,
     `ACPI0008`, l'uscita video con `_BCL`/`_BCM`;
   - da questi si guarda nel DSDT: `_BST`/`_BIX` (letti dall'EC?), `_BCM` (scrive nella OpRegion ASLE o nei registri
     PWM?), `_Qxx` dell'EC per i tasti della luminosità.
2. **Chiavetta con `M27_LAPTOP=1`** (proposta per la live, da fare in `costruisci-in-alpine.sh`/guida, non toccato da
   me): `export M27_LAPTOP=1` nel `config.local.sh` della costruzione, oppure solo il passo 70 come in
   `chiavetta-e6.sh` (non riscrive il sistema, servono il KDK e AGREE). Avvio sul PC con la seriale/USB console spenta
   e `-v`. Poi `pmset -g batt`, `ioreg -rc AppleSmartBattery`, staccare e riattaccare l'alimentatore, `pmset -g log`.
   Nel registro di avvio cercare «AnathemaEC ... timed out» e «AnathemaBattery».
3. **Luminosità:** con `M27_LAPTOP=1` vedere se compare «AnathemaBacklight: N levels» e se
   `IORegistryEntrySetCFProperty(AnathemaBacklight, "AnathemaBrightness", 30)` (o i tasti) cambia davvero la luce.
   - Se sì: basta così (cursore a parte).
   - Se no: kext «PNLF» nostro + `AppleBacklight` di Apple, da concordare con D (che ha il framebuffer), con la
     correzione dei registri PWM di Kaby Lake se serve.
4. **Tasti:** con la tastiera-cover attaccata, `ioreg -p IOUSB` e `hidutil list`: se la luminosità arriva come tasto HID,
   va già. Altrimenti si legge quale `Notify` manda il BIOS (con `anacpi_events=1`) e la si fa passare in
   `AnathemaHotKeys`.
5. **Pulsanti del tablet, rotazione, accelerometro, sensore di luce:** non supportabili oggi.
   - Per i pulsanti si potrebbe fare un piccolo kext nostro per `INT33D5`/`INT33D6`, come `AnathemaHotKeys`: `Notify` →
     tasti HID di volume. Solo se il DSDT li ha.
   - Per l'ISH servirebbe un driver intero (firmware ISH, protocollo HECI, sensori HID): non vale la pena.
   - Nella guida va detto che la rotazione si fa a mano (Impostazioni di Sistema, Monitor), se il framebuffer la permette.
6. **BIOS:** solo documentare. Versione dal rapporto `hwprobe` (DMI `bios_version`, `bios_date`), da confrontare con la
   pagina di supporto Dell del Latitude 5285 (dell.com/support, «Drivers & Downloads», categoria BIOS). Mai aggiornare in
   automatico. Nessun firmware da scaricare per questo filone.

**Proposta per `hwprobe` (non fatta):** aggiungere al rapporto, solo testo:
- `/sys/class/power_supply/*/uevent` (tipo, tecnologia, `energy_full_design`, `energy_full`, `cycle_count`; niente
  numero di serie);
- `/sys/class/backlight/*` (nome, `type`, `max_brightness`: si vede se Linux usa `intel_backlight` o `acpi_video0`);
- `/sys/bus/iio/devices/*/name` e i dispositivi `intel_ish_ipc`/`hid-sensor-*` (accelerometro, luce);
- `/sys/class/hwmon/*/name` (c'è `dell_smm`?);
- i dispositivi ACPI `INT33D5`, `INT33D6`, `ACPI0008`, `ACPI0003` (le liste in `hwprobe/acpi.py` già li vedono tutti,
  manca solo un riassunto).

## 7. Cosa serve dal PC vero

1. Il rapporto completo di `hwprobe` con la cartella `acpi/` (DSDT e SSDT). È la cosa più importante: batteria, EC,
   luminosità, tasti e pulsanti si decidono leggendo il DSDT.
2. `lsusb` e `lspci -nn` (dentro `hwprobe`): la tastiera-cover è USB? C'è l'ISH 8086:9D35?
3. Da Linux sulla live, se possibile: `cat /sys/class/backlight/*/max_brightness /sys/class/backlight/*/type`,
   `ls /sys/bus/iio/devices`, `cat /sys/class/hwmon/*/name`, `cat /sys/class/power_supply/BAT*/uevent` (senza la riga
   del numero di serie).
4. Versione del BIOS (sta già nel rapporto).
5. Con macOS 27 avviato con `M27_LAPTOP=1`: `pmset -g batt`, `ioreg -rc AppleSmartBattery`, il registro di avvio
   (righe `Anathema*`), e cosa fanno i tasti Fn della luminosità e del volume.

## 8. File

- `tools/ricerca-latitude/e6/chiavetta-e6.sh`: rifà il passo 70 della copia con `M27_LAPTOP=1` e, a richiesta, kext di
  terze parti. Copiato da `chiavetta-amd.sh`.
- `tools/ricerca-latitude/e6/kcbuild-e6.py`: kcbuild di Anathema con l'elenco UNRESOLVED intero e gli argomenti salvati.
- `tools/ricerca-latitude/e6/e6-analisi.py`: inventario dei kext di 27, librerie, collegamento per gruppi, classi doppie.
- `.github/workflows/prova-latitude-e6.yml`: `variante` (laptop, lilu, controllo), `ssdt` (batteria, batteria-ec,
  nessuno), `smc_qemu`, `minuti`, `argomenti`. Vuole AGREE.
- Run: `51275284966` (laptop: batteria, EC, coperchio in QEMU, nessun panic) e `51275288117` (lilu: inventario e
  collegamento per gruppi; avvio bloccato da Lilu).
