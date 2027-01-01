# Anathema nuovo: tastiera e touchpad dei portatili (G2)

Filone G2 della sessione G. Domanda: che cosa cambia per l'input dei portatili (tastiera PS/2, touchpad e touchscreen
su I2C) tra la nostra Anathema (v0.1.0-beta1 `9a5310c`, installer-v0.1.0 `8083935`) e le uscite nuove
(installer-v0.1.1 `791efbf`, installer-v0.1.2 `a8b20fb`, main `d7a1104`), e che cosa vuol dire per il PC di un amico
(Dell Latitude 5285, chipset Sunrise Point-LP) rispetto a quello che aveva trovato E5
(`tools/ricerca-latitude/e5/RISULTATI.md`, STATO § 3.8). Codice di Anathema con licenza MIT: qui solo commit, percorsi e
riassunti, nessun pezzo copiato.

**Esito in breve:**
- **Tutto il lavoro sull'input è solo nel main** (`d7a1104`). Nelle 0.1.1 e 0.1.2 AnathemaI2CHID, AnathemaPS2,
  AnathemaAMDGPIO e AnathemaACPIPlatform sono **identici alla beta1** (`git diff 9a5310c a8b20fb` vuoto su quei percorsi),
  e il passo 70 li mette solo con `M27_LAPTOP=1`, come oggi.
- **Nel main i tre driver d'input entrano di base** (`c71f7212`), quando i kext si compilano dai sorgenti: è il nostro
  caso (`M27_KEXT_LINUX=1` in `costruisci-in-alpine.sh` e `chiavetta-intel.sh`). `M27_INPUT=0` li toglie.
  **`M27_LAPTOP=1` non serve più per l'I2C**: ora aggiunge solo AnathemaPlatform (batteria, coperchio, EC) e
  `anacpi_events=1`, cioè la parte di E6 con i suoi rischi.
- **AnathemaI2CHID del main prende anche i controller I2C in modo ACPI `INT3442`-`INT3447`** (`0712a000`): era il buco
  principale di E5 per il Latitude (I2C4 = `INT3446` da Linux). Mai provato dagli autori su hardware vero.
- **Lascia stare i controller senza un dispositivo HID sotto** (`ccc57681`): sul Latitude l'I2C4 (fotocamere, memoria
  condivisa con `GEXP` secondo Linux) non viene toccato.
- **GpioInt su Intel: ancora nessun driver GPIO** (`INT344B` resta un buco dichiarato in `tools/m27/drivers/PLATFORM.md`):
  il touchpad o touchscreen del Latitude, se ha l'interrupt su GPIO, viene **letto ogni 8 ms**. Funziona, consuma un po'.
- **Tasti del tablet (`INT33D5`/`INT33D6`): niente** neanche nel main.
- **VoodooI2C e `HMLAcpiPath` non servono più** per la strada principale (§ 4).
- **Prova in QEMU riuscita** (run `51556351593`): con i driver del main collegati come fa il loro passo 70 (senza
  `M27_LAPTOP`), il touchpad I2C muove il puntatore con il controller in PCI, **in modo ACPI (`INT3442`)** e **in modo ACPI
  con un `GpioInt` su un controller `INT344B` senza driver (letto ogni 8 ms)**, il caso probabile del Latitude. Nessun panic. § 3.

## 1. Che cosa arriva e dove

`git log --oneline 8083935..d7a1104 -- tools/m27/kext/AnathemaI2CHID tools/m27/kext/AnathemaPS2 tools/m27/kext/AnathemaAMDGPIO`
e il passo 70. Nessuno di questi commit è antenato di `791efbf` o di `a8b20fb` (controllato con `git merge-base
--is-ancestor`): **sono tutti solo nel main**.

| Commit | Cosa | Per il Latitude |
| --- | --- | --- |
| `f1a4d3d7` | i2chid: rifiuta gli indirizzi I2C a 10 bit invece di confonderli con uno a 7 bit | sicurezza, niente di specifico |
| `32eefad2` | ps2: parte solo se ACPI ha un nodo tastiera o mouse presente (`PNP0303`, `PNP0F13` e simili); interrupt sorvegliato; stato nel registro | se il DSDT del Dell ha un `PS2K` presente ma niente i8042, legge le porte e non trova nulla |
| `1cf13b80` | amdgpio: prende l'interrupt del controller al primo cliente | solo AMD |
| `ccc57681` | i2chid: sveglia la funzione PCI LPSS se il firmware la lascia in D3 (scrive D0 nel PMCSR, `lpss_wake` in `i2chid.h`); se il nodo ACPI non ha la proprietà `_ADR` la chiede come metodo; **lascia stare un controller senza figli `PNP0C50`**; passa a leggere a tempo se l'interrupt non va; stato in `ioreg` | D3 e `_ADR` sono guasti visti su un HP Raptor Lake, utili anche ai Dell; l'I2C4 del 5285 resta intatto |
| `c71f7212` | passo 70: ps2, i2chid e amdgpio di base, `M27_INPUT=0` li toglie (`70-stick.sh`, `70-stick-portable.sh`); prove unitarie nella CI | niente più `M27_LAPTOP=1` per l'input |
| `ed2efd9b` | anathema-core: li collega anche il loro installatore quando i kext ci sono; il controllo dice «dovrebbero funzionare» | solo per il loro installatore |
| `0712a000` | i2chid e ps2: continuano a sorvegliare l'interrupt anche dopo che ha funzionato (`shared/input_watch.h`); **i2chid: `INT3442`-`INT3447`**, con l'uscita dal reset LPSS a 0x204 anche in modo ACPI | il punto 4 del piano di E5, fatto da loro |
| `39c007b2`, `f20ac342`, `b8b67f37` | ps2: tasti tenuti durante il cambio dei LED; resta attaccato e fermo senza dispositivo (prima IOKit lo rilanciava una dozzina di volte); guarda le porte in un suo thread (una porta vuota teneva fermo il disco di avvio per 10 s) | **importante se il Dell ha un nodo PS/2 senza i8042**: con la beta1 e `M27_LAPTOP=1` poteva rallentare l'avvio |
| `e1030087`, `e30dce9a` | i2chid: in modo mouse toglie le collezioni del touchpad (una riga di registro per ogni rapporto); note sui guasti dell'HP non riprodotti | meno rumore nel registro |
| `1e2efc64` | installatore: su un portatile (tipo di telaio SMBIOS) avvisa che possono servire tastiera e mouse USB | solo main. **Correzione per STATO § 3.5c**: l'avviso non è nella 0.1.1 né nella 0.1.2 |

In AnathemaACPIPlatform, tra beta1 e main, per l'input contano solo `a7ecf478` (l'override MADT di un IRQ ISA vale anche
se dice «edge, active high»: IRQ 1 dei portatili) e `fc6dac25` (il `_PRT` di un ponte PCI prima di quello della radice).
Non mette ancora `acpi-path` e non traduce i `GpioInt` (lo fa il driver d'input, § 2).

## 2. Come lavora AnathemaI2CHID del main (`tools/m27/kext/AnathemaI2CHID/`, `d7a1104`)

- **Personalità:** PCI (Sunrise Point-LP 9d60-9d65 e tutte le famiglie fino a Meteor Lake), ACPI Intel (`INT33C2/3`,
  `INT3432/3`, **`INT3442`-`INT3447`**), ACPI AMD (`AMDI0010`). Punteggio 1000.
- **Prima di toccare l'hardware** aspetta la risorsa `ACPI` (tutto lo spazio dei nomi pubblicato), trova il nodo ACPI del
  controller (lui stesso in modo ACPI, oppure il figlio della radice PCI con lo stesso `_ADR`) e conta i figli con
  `PNP0C50`/`ACPI0C50`. **Se non ce ne sono si ferma** e scrive «no HID device in ACPI, left alone».
- **In modo ACPI** prende l'indirizzo dal `Memory32Fixed` di `_CRS`, mappa 4 KiB, apre il clock gate a 0x800 solo per
  Haswell/Broadwell e per `INT344x` fa uscire dal reset con i registri privati a 0x204, come la funzione PCI.
  Limite: legge solo `Memory32Fixed`; un `_CRS` con un altro descrittore di memoria non verrebbe capito (sul Dell va visto
  nel DSDT).
- **Per ogni figlio HID:** `_DSM` HID (registro del descrittore), `_PS0`, lettura del descrittore (3 tentativi), un
  `IOHIDDevice` con `HIDDefaultBehavior`. Interrupt: quello dell'I/O APIC se `_CRS` lo dà; altrimenti un `GpioInt`
  diventa un interrupt **solo se un driver ha preso il controller GPIO** e pubblica un `IOInterruptController` con
  `InterruptControllerName` (lo fa AnathemaAMDGPIO); se no «GPIO n of PATH has no driver: polled», lettura ogni 8 ms.
- **Interrupt sorvegliato** (`shared/input_watch.h`): letture a tempo ogni 250 ms finché l'interrupt non porta dati, poi
  ogni secondo; 3 letture a tempo con dati senza interrupt, o 200 interrupt vuoti, e passa a leggere ogni 8 ms.
- **Stato nel registro:** `ioreg -l -w0 | grep -E 'Anathema(PS2|I2CHID|AMDGPIO) state'` dice per ogni controller fin dove è
  arrivato, e per ogni dispositivo vid:pid, indirizzo, interrupt («irq 5 level high» o «GPIO 9 of ... which has no
  driver»), polled o interrupt, rapporti e interrupt contati. È la riga da chiedere sul PC vero.
- I touchpad di precisione restano in modo mouse (niente gesti). Sospensione: `setPowerState` rimette in piedi controller
  e dispositivi.

Prove unitarie del main (`AnathemaI2CHID/test.cpp`, `AnathemaPS2/test.cpp`, `AnathemaAMDGPIO/test.cpp`): compilate e
riuscite qui con clang e anche nella prova (§ 3).

## 3. Prova in QEMU (`prova-anathema-nuovo-g2.yml`)

Stesso schema di E5 (`prova-latitude-e5.yml`, che non è stato toccato): copia personale beta1 `50842167900`, si rifà solo
la chiavetta, QEMU 11.1.4 di destinal/anthem-qemu `caafa7ff` compilato nella prova, eventi mandati con `invia.py` di E5
(tastiera USB, touchpad I2C, tavoletta USB) e controllati con `HIDIdleTime`.

**Cosa cambia rispetto a E5:**
- `chiavetta-g2.sh` prende i sorgenti della beta1 ma sostituisce `kext/AnathemaI2CHID`, `kext/AnathemaPS2`,
  `kext/AnathemaAMDGPIO` e `kext/shared` con quelli del main `d7a1104`, e ritocca (solo nella copia di lavoro) il passo 70
  della beta1 come fa il main: copia `kext/shared` accanto ai kext (`c09019c3`) e collega i tre driver d'input **senza
  AnathemaPlatform e senza `anacpi_events=1`**, cioè come il main senza `M27_LAPTOP`. Il resto della chiavetta (kernel,
  AMFI, ACPI platform, USB) resta quello della beta1, che sa avviare la copia.
- QEMU con tre ritocchi di prova (`qemu/ritocchi.py`, solo nella copia compilata): `acpi-i2c` accetta `INT3442`-`INT3447`
  (con il clock aperto, come su Skylake), `amd-gpio` accetta `hid=INT344B` (un controller GPIO che si chiama come quello
  Intel del Sunrise Point-LP e per cui Anathema non ha driver).
- `servizio-g2.py` (da `servizio-input.py` di E5) scrive anche le righe «Anathema... state» del registro e i nodi ACPI
  `I2C0` e `GPIO`.

**Modi (input `modo`, `tutti` = i tre in parallelo):**

| Modo | Dispositivi QEMU | Cosa imita |
| --- | --- | --- |
| `pci` | `intel-lpss-i2c` 8086:9d60 a 00:15.0 + `i2c-hid-touchpad` a 0x2c, interrupt I/O APIC | come E5: controllo che i driver nuovi non rompano niente |
| `acpi` | `acpi-i2c hid=INT3442` (memoria fissa 0xfedc2000) + touchpad a 0x2c, interrupt I/O APIC | un controller del Latitude in modo ACPI |
| `acpi-gpio` | come `acpi`, ma il touchpad ha un `GpioInt` (pin 9) su un controller `INT344B` senza driver | il caso più probabile del Latitude: modo ACPI e interrupt su GPIO Intel |

**Risultati:** run `51556351593` (24/12, tre job in parallelo su macchine AMD, circa 1 ora ciascuno), **tutti e tre riusciti**.

- **Collegamento (uguale nei tre):** i tre driver del main si compilano con LLVM dentro i sorgenti della beta1 e si
  collegano: nella collezione ci sono `net.summyt.anathema.ps2`, `.i2chid`, `.amdgpio`, **non** `.platform`; argomenti di
  avvio senza `anacpi_events=1`; simboli non risolti solo i 3 soliti di AMFI; collezione fino a 0x2a16040, 53,9 MB sotto
  l'area dei registri. Prove unitarie del main (`test.cpp` di I2CHID, PS2, AMDGPIO): riuscite.
- **Registro del kernel e stato in `ioreg`:**

  | Modo | AnathemaI2CHID | Stato nel registro |
  | --- | --- | --- |
  | `pci` | «1 device in ACPI, standard mode», «0627:0050 at 0x2c, interrupt» | `working; TPD0 0627:0050 at 0x2c, irq 5 level high, interrupt` |
  | `acpi` | «1 device in ACPI, standard mode, SSCN, FMCN», «0627:0050 at 0x2c, interrupt» | `working; TPD0 ... irq 5 level high, interrupt`, sul nodo `I2C0` (`_HID` `INT3442`) |
  | `acpi-gpio` | «GPIO 9 of \_SB.PCI0.SF8.GPIO has no driver: polled», «0627:0050 at 0x2c, polled» | `working; TPD0 ... GPIO 9 of \_SB.PCI0.SF8.GPIO level low, which has no driver, polled` |

  In tutti e tre AnathemaPS2 scrive «no PS/2 keyboard or mouse in ACPI, ports not touched» (la macchina non ha i8042 né
  nodo PS/2): non parte e non tocca le porte.
- **Eventi arrivati a macOS** (`HIDIdleTime`): in tutti e tre i modi **tastiera USB, touchpad I2C (due volte) e
  tavoletta USB: ARRIVATI**, con l'inattività che prima di ogni fase era di qualche secondo (tastiera: 211-325 s prima,
  cioè nessun evento spurio). Quindi anche **il touchpad letto ogni 8 ms, senza interrupt, muove il puntatore**.
- Nessun panic, nessun kext rifiutato, nessun programma in crash tranne `mds` («Expected boot data disk to be
  non-null»), già noto con questa copia (come in E5). La riga «Backtrace 0xffffff80009f363a ...» c'era anche in E5.
- Limite della prova: la lettura finale dei contatori (rapporti e interrupt) non è arrivata perché il ciclo del servizio
  dura più dei 25 minuti; nello stato letto prima degli eventi i contatori sono a 0. Corretto dopo in `servizio-g2.py`
  (stato ogni 3 minuti circa), non rilanciato: i movimenti arrivati bastano.

**Quindi:** il caso del Latitude che E5 non poteva coprire, **controller I2C in modo ACPI `INT344x` con il touchpad su
un `GpioInt` senza driver, funziona nel simulatore con i driver del main**, senza `M27_LAPTOP`, senza VoodooI2C e senza
`HMLAcpiPath`. Restano ipotesi da verificare sul PC: che il controller vero in modo ACPI esca dal reset con la scrittura a 0x204
(il modello `acpi-i2c` di QEMU ha i registri privati solo a 0x800 e parte già acceso; quello PCI li ha a 0x200, ma non
simula il D3), il `_CRS` con `Memory32Fixed`, il pin GPIO letto ogni 8 ms senza perdere
tocchi su un touchscreen multi-dito.

## 4. Confronto con E5: che cosa cade e che cosa resta

| Punto di E5 | Con il main |
| --- | --- |
| Touchpad/touchscreen I2C con `M27_LAPTOP=1` (AnathemaI2CHID) | **di base**, senza `M27_LAPTOP` |
| Controller in modo ACPI (`INT3442`/`INT3443`, I2C4 = `INT3446`) non presi da nessuno; piano E5 § 6 punto 4 «copia di AnathemaI2CHID con queste ID» | **fatto dagli autori** (`0712a000`); la nostra copia non serve. Da provare sul PC |
| AnathemaI2CHID tocca tutti i controller con un figlio HID; I2C4 con le fotocamere e memoria condivisa con `GEXP` | **tocca solo i controller con un figlio `PNP0C50`** (`ccc57681`) |
| `GpioInt` letto ogni 8 ms (nessun driver GPIO Intel) | **uguale**. Ma ora il driver usa da solo qualunque driver GPIO che pubblichi un `IOInterruptController` sul nodo (`InterruptControllerName`, specificatore `{pin, flag GpioInt}`): un nostro driver `INT344B` basterebbe, senza toccare AnathemaI2CHID |
| VoodooI2C + VoodooGPIO + VoodooI2CHID con `HMLAcpiPath` (seconda scelta, timeout in QEMU) | **non serve più** per toccare touchpad e touchscreen. Inoltre VoodooI2C in modo ACPI conosce solo `INT33C2/3` e `INT3432/3`: per i controller `INT344x` non sarebbe mai stato una strada. Resterebbe solo per gli interrupt GPIO veri e i gesti: rimandato, `HMLAcpiPath` resta in E5 come archivio |
| PS/2 «probabilmente non serve» | entra di base ma parte solo se ACPI ha un nodo PS/2 presente; con i commit `f20ac342` e `b8b67f37` non rallenta più l'avvio. Se desse fastidio: `anps2=0` negli argomenti di avvio |
| Tastiera della cover USB | uguale (driver USB di Apple); il loro installatore ora avvisa di tenere una tastiera USB |
| Tasti del tablet `INT33D5`/`INT33D6` | **uguale: nessun driver** |
| Penna, touchscreen multi-tocco | uguale: modo mouse, la penna non è provata |
| `anacpi_events=1` rischioso su un BIOS Dell (E5 § 6) | **non più legato all'input**: arriva solo con `M27_LAPTOP=1` (E6) |

## 5. Proposte per i nostri file (non fatte)

1. **`costruisci-in-alpine.sh` e `tools/ricerca-igpu/chiavetta-intel.sh` (di C e D):**
   - finché `ANATHEMA_REV` resta alla beta1 o alle 0.1.x, il touchpad I2C del Latitude vuole `M27_LAPTOP=1`, che porta
     con sé AnathemaPlatform e `anacpi_events=1`. Proposta: un interruttore `HML_PORTATILE=1` che esporta `M27_LAPTOP=1`
     (scelto dalla guida su un portatile, o a mano), come già proposto da E;
   - quando `ANATHEMA_REV` passa al main (lo decide B): **nessun interruttore per l'input**, i driver ci sono già perché
     usiamo `M27_KEXT_LINUX=1`. Proposta: lasciar passare `M27_INPUT` (per esempio `HML_INPUT=0` → `M27_INPUT=0`) per
     togliere i driver d'input se su un PC dessero problemi, e tenere `HML_PORTATILE=1` → `M27_LAPTOP=1` solo per batteria
     e coperchio. Nel controllo dopo il passo 70 di `chiavetta-intel.sh` si può verificare che nella mappa ci siano
     `net.summyt.anathema.i2chid` e `.ps2` (oggi controlla solo i driver Intel).
   - **strada di mezzo (per B, se il passaggio al main tarda per la lista di fiducia e AMFI, STATO § 3.5c):** prendere
     dal main solo i quattro percorsi `kext/AnathemaI2CHID`, `kext/AnathemaPS2`, `kext/AnathemaAMDGPIO`, `kext/shared`
     e ritoccare il passo 70 della versione che usiamo come fa `chiavetta-g2.sh` (copia di `kext/shared`, driver d'input
     senza AnathemaPlatform). È esattamente quello provato nella run `51556351593` sulla beta1; con l'installer 0.1.0
     `8083935` il passo 70 ha le stesse tre righe (controllato con `git show 8083935:...`). Si potrebbe fare come patch in
     `patches/<rev>/` (licenza MIT: va bene, citando la provenienza).
2. **`guide.py`:** sul Latitude la nota «tieni una tastiera USB» resta valida (anche Anathema ora la dà).
3. **Driver GPIO Intel `INT344B` (nostro, facoltativo):** solo se sul PC il touchscreen letto ogni 8 ms va male. Un kext
   sul modello di AnathemaAMDGPIO (`IOInterruptController`, `InterruptControllerName`, specificatore `{pin, flag}`) con i
   registri dei pad del Sunrise Point-LP (come `pinctrl-sunrisepoint` di Linux, da riscrivere, non copiare). AnathemaI2CHID
   lo userebbe senza modifiche. Da valutare dopo il DSDT.
4. **Tasti del tablet:** resta la proposta di E5 (kext per `INT33D5` con `anacpi_events=1`), dopo il DSDT.
5. **`raccogli.sh` / `hwprobe` (di E):** niente di nuovo da raccogliere sotto Linux oltre a quanto già proposto da E5; sul
   lato macOS la riga da chiedere è quella dello stato nel registro (§ 6).

## 6. Cosa resta da provare sul PC vero

Dalla live (già in `raccogli.sh` di E): il DSDT e le SSDT, `lspci -nn`, `ls -l /sys/bus/i2c/devices/`, i `firmware_node`
dei bus I2C, `/proc/bus/input/devices`, `lsusb`. Servono a sapere:
- se i controller del touchscreen sono in PCI (9d60/9d61 in `lspci`) o in modo ACPI (`INT3442`/`INT3443` nel DSDT);
- se il `_CRS` del controller in modo ACPI usa `Memory32Fixed` (l'unico che AnathemaI2CHID legge);
- se il touchscreen ha un `GpioInt` (allora sarà «polled») o un `Interrupt`;
- se c'è un nodo PS/2 presente (`PNP0303`) senza i8042.

Sotto macOS 27, con una chiavetta fatta con il main (o con `M27_LAPTOP=1` sulla beta1/0.1.x), dal Terminale o da un
servizio come quello della prova:

    ioreg -l -w0 | grep -E 'Anathema(PS2|I2CHID|AMDGPIO) state'
    hidutil list
    log show --last boot --predicate 'sender == "kernel"' | grep -E 'AnathemaI2CHID|AnathemaPS2'

Se un controller dice «no DesignWare controller there» o «its registers can't be mapped», il problema è il modo ACPI
(memoria in `_CRS`); se il dispositivo dice «polled» è il GpioInt (atteso); se la tastiera PS/2 tiene fermo l'avvio,
`anps2=0`.

## File

- `chiavetta-g2.sh`: la chiavetta della prova (driver d'input del main dentro la beta1).
- `servizio-g2.py`: il servizio di launchd della prova e la lettura del suo registro.
- `qemu/Dockerfile`, `qemu/ritocchi.py`: il QEMU della prova con i tre ritocchi.
- `.github/workflows/prova-anathema-nuovo-g2.yml`: il workflow (input `modo`: `tutti`, `pci`, `acpi`, `acpi-gpio`).
