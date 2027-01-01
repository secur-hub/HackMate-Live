# Latitude 5285 (E8): lettore microSD, fotocamere, USB e USB-C, dispositivi dietro le porte PCIe

Ricerca della sessione E (agente E8), 23/12. Anathema beta1 `9a5310c`, macOS 27.3 (26C62), KDK 26C60, copia personale
`50842167900`. File: questo, `chiavetta-e8.sh` (copia ridotta di `tools/ricerca-amd/chiavetta-amd.sh`: passo 70 con kext di
terze parti al posto dei kext AMD), `.github/workflows/prova-latitude-e8.yml`.

## In breve

| Parte | Cosa c'è sul 5285 (fonti pubbliche) | Sotto macOS 27 + Anathema | Esito |
| --- | --- | --- | --- |
| USB (controller xHCI del chipset, `8086:9d2f`, 00:14.0, **bus 0**) | Sunrise Point-LP: 1 USB-A 3.0, 2 USB-C 3.1 Gen 1 | `AppleUSBXHCIPCI` è nella collezione di Anathema; la mappa delle porte la fa da solo il caricatore (oltre 15 porte) | **funziona** (in QEMU l'avvio passa da USB); porte vere da guardare sul PC |
| USB-C | 2 porte USB-C con DisplayPort e ricarica, **senza Thunderbolt 3** | dati USB come sopra; DisplayPort sulla USB-C è della grafica (sessione D); ricarica/PD la fa il firmware | **funziona con** la parte USB; video: vedi D |
| Thunderbolt 3 | **non c'è** sul 5285 (Dell lo dà solo ad altri modelli) | niente da fare; nessun firmware NVM da documentare | non presente |
| Lettore microSD | Realtek, modello non confermato (PCIe `10ec:5xxx` oppure USB `0bda:01xx`) | **RealtekCardReader 0.9.8** (BSD-3-Clause): si collega nella collezione senza simboli aperti e non disturba l'avvio | **da provare sul PC** |
| Fotocamere | anteriore OV5670 e posteriore OV8858, via Intel IPU3 (CIO2, MIPI CSI-2) e PMIC TPS68470 | macOS non ha driver per IPU3/MIPI: nessuna strada | **non supportabile** |
| Dispositivi dietro porte PCIe (Wi-Fi, lettore SD se PCIe) | sul chipset stanno dietro le porte PCIe (bus > 0) | AnathemaPCIRoot **non** si limita al bus 0: è IOPCIFamily che non guarda dietro una porta se il bit «collegamento attivo» è spento. In QEMU è spento (hot-plug ACPI), sul PC vero no | **funziona** con porte che accendono il bit (seconda prova); sul PC vero atteso |

Run: `51274897351` (prima prova, 3 avvii; `51274672525` annullata da me dopo 3 minuti per un argomento di log sbagliato),
`51282694679` (seconda prova, hot-plug PCIe nativo in QEMU).

## 1. Lettore microSD

**Quale chip.** Dalle fonti pubbliche non si ricava il modello: Dell pubblica per il 5285 il pacchetto «Realtek Memory Card
Reader Driver» (10.0.17763.21313, A02), che non dice se è PCIe o USB; i Latitude della stessa epoca hanno di solito un
RTS525A PCIe (`10ec:525a`) o un lettore USB Realtek. Nessun rapporto di linux-hardware.org per il 5285 trovato. **Serve dal
PC vero**: `lspci -nn` (cercare `10ec:`) e `lsusb` (cercare `0bda:`), vedi § 6.

**RealtekCardReader** (https://github.com/0xFireWolf/RealtekCardReader), licenza BSD-3-Clause, release ufficiale **v0.9.8**
del 18/11/2026, file `RealtekCardReader_0.9.8_380819f_RELEASE.zip`, sha256
`46c8bccdb1fad730b3dfd06ac1b0b986df04c3b0b5a83bd9505d7c8c927026e1` (uguale al digest di GitHub; fissata nel workflow,
scaricata nella run, mai nel repository). Bundle `science.firewolf.rtsx`, `OSBundleRequired` Root, x86_64.
- Chip: PCIe RTS5209, 5227, 522A, 5229, 5249, 524A, **525A**, 5260, 5286, 5287, 5289 (5228 e 5261 ancora no); USB RTS5129,
  5139, 5179 (`0bda:0129/0139/0140`). Altri lettori USB Realtek che parlano il protocollo «mass storage» li prende già
  `IOUSBMassStorageDriver` di Apple, che è nella collezione di Anathema.
- **Non dipende da Lilu né da OpenCore.** Librerie: `IOPCIFamily 2.9`, `IOStorageFamily 2.1`, `IOUSBHostFamily 1.2`,
  `kpi.iokit/libkern 16.4`: ci sono tutte in macOS 27 (sono anche in `tools/kc-roots.txt` di Anathema). Il compagno
  **RealtekCardReaderFriend** dipende da Lilu (`as.vit9696.Lilu 1.4.7`) ma serve solo a far vedere il lettore come
  «interno» in Informazioni di sistema: non serve, e va lasciato fuori perché Lilu sotto Anathema non funziona (E6: blocca
  l'avvio, vedi `tools/ricerca-latitude/e6/RISULTATI.md`).
- **Collegamento (run `51274897351`, passo 70 di Anathema con `--ext` e la radice `science.firewolf.rtsx`):** kcbuild
  finisce, il kext entra nella collezione (`0xffffff800291c000`, 0x44000 byte = 272 KB), la collezione passa a 10,3 MB
  (fine in memoria 0x2A46040, lontano da 0x6000000). Simboli aperti: **solo i 3 di AppleMobileFileIntegrity** che ha già la
  base di Anathema; **nessuno** di RealtekCardReader. Nessun conflitto di bundle o di classi.
- **Avvio:** nell'avvio C (xHCI sul bus 0) macOS 27 con RealtekCardReader nella collezione monta la radice e parte
  `launchd` come senza; in QEMU non c'è un lettore Realtek da simulare (QEMU non ha un modello RTS5xxx né `sdhci` che il
  driver prenda), quindi il driver non parte: la prova dice solo che collegamento e avvio reggono.
- **Rischio:** basso. Senza il chip il driver non si aggancia. Con il chip, nelle versioni vecchie c'erano panic in
  sospensione, corretti in 0.9.8. Se dà problemi si toglie dalla collezione (un solo bundle id).

## 2. Fotocamere

Il 5285 ha due sensori MIPI: **OV5670** (anteriore) e **OV8858** (posteriore), collegati all'**Intel IPU3** del Kaby
Lake-U (unità CIO2, PCI `8086:9d32`) tramite il PMIC/clock **TI TPS68470** (in ACPI `INT3472`); su Linux servono driver
appositi, e il supporto del 5285 è arrivato solo con una serie di patch del 2026 (lista del kernel Linux, «Enable cameras
on Dell Latitude 5285 2-in-1», v1-v6). Non sono fotocamere USB (UVC): macOS non ha driver per IPU3/CIO2, per l'ISP
né per i sensori, e non esiste un progetto per hackintosh che li faccia (lo stesso vale per i Surface Pro con IPU3).
**Esito: non supportabile.** Alternativa: una webcam USB (UVC), che macOS prende da solo.

## 3. USB e USB-C

- **Controller:** xHCI del Sunrise Point-LP, `8086:9d2f`, a 00:14.0, cioè **sul bus 0**: non dipende dalla questione
  delle porte PCIe (§ 4). `AppleUSBXHCIPCI`, `AppleUSBXHCI`, hub, HID e mass storage sono già in `tools/kc-roots.txt`.
  In QEMU (qemu-xhci) l'avvio di macOS 27 passa proprio da una chiavetta USB.
- **Limite delle 15 porte:** c'è ancora in 27 (`AppleUSBXHCI` crea al massimo 15 porte radice). Il Sunrise Point-LP ne
  dichiara più di 15 (le USB 3 vengono dopo le USB 2), ma **Anathema lo gestisce già da solo**: il caricatore legge le
  capacità del controller e i `_UPC`/`_PLD` dell'ACPI e scrive una mappa, e `AnathemaUSBMap` la passa ad Apple (tiene tutte
  le USB 3, poi le metà USB 2 dei connettori esterni, interne per ultime; vedi `docs/usb-port-map.md` di Anathema). **Non
  servono USBToolBox/USBMap né «XHCI-unsupported»** (il 9d2f è un controller Intel standard). Si può forzare con
  `\anathema\usbmap.txt`. Il registro del caricatore (`\anathema\boot.log` e seriale) scrive «usb map 00:14.0: ...» con le
  porte tenute: è la prima cosa da guardare sul PC vero. In QEMU la mappa funziona anche su un xHCI dietro una porta PCIe
  (`usb map 01:00.0: ...`, run `51274897351`).
- **USB-C:** sul 5285 le due USB-C sono USB 3.1 Gen 1 con DisplayPort e ricarica (Power Delivery), **non Thunderbolt 3**
  (recensione di Windows Central, Dell KB 000130984 sui modelli con USB-C senza Thunderbolt, recensione Notebookcheck del
  5290 «come il 5285, niente Thunderbolt»; lo stesso ha trovato E3 dalle schede Dell). I dati USB vanno al controller del chipset: girare il connettore lo gestisce
  l'hardware. La ricarica e la scelta dei ruoli le fa il controller PD con il suo firmware, senza driver. La DisplayPort
  sulla USB-C esce dalla grafica Intel (sessione D).
- **Thunderbolt 3 / firmware NVM:** nessun controller Alpine Ridge sul 5285, quindi niente NVM da documentare. Se il PC
  dell'amico mostrasse un `8086:15xx` in `lspci` (non risulta da nessuna fonte), andrebbe solo documentata la versione NVM
  dal sito Dell, mai aggiornata da noi.

## 4. Dispositivi dietro le porte PCIe (importante per tutto il PC vero)

Sul 5285, come su ogni PC, alcuni dispositivi stanno **dietro una porta PCIe del chipset** (bus 1, 2, ...): il Wi-Fi
Intel 8265, il lettore SD se è PCIe, un eventuale NVMe. Altri stanno sul bus 0: xHCI 00:14.0, SATA/AHCI 00:17.0 (il disco
M.2 SATA del 5285), audio 00:1f.3, grafica 00:02.0, I2C 00:15.x. A8 aveva visto che una scheda dietro `pcie-root-port` in
QEMU non arriva a macOS («AnathemaPCIRoot pubblica solo il bus 0»).

**Codice (sola lettura, `tools/m27/kext/AnathemaACPIPlatform/pci.cpp`):** `AnathemaPCIRoot` è un `IOPCIHostBridge` per
`PNP0A03`: legge `_BBN` e l'intervallo dei bus da `_CRS` (QEMU: 0-255), dà a IOPCIFamily le finestre di memoria e I/O e
l'accesso allo spazio di configurazione (ECAM per tutti i bus da MCFG, altrimenti 0xCF8). Guarda solo il bus 0 per **le
sue** liste (BAR e finestre dei ponti da non dare via), ma **la scansione dietro i ponti la fa IOPCIFamily**
(`IOPCIConfigurator`, `IOPCI2PCIBridge`), come su un Mac.

**Prova (run `51274897351`, registro di IOPCIFamily con `pci_log=0x600 pci_log_mode=0x1`, più `io=0x7`):**

| Avvio | Dove stanno xHCI (con la chiavetta) e NVMe | Esito |
| --- | --- | --- |
| A | xHCI dietro porta con hot-plug (00:1c.0), NVMe dietro porta senza (00:1d.0) | il caricatore trova l'xHCI (01:00.0) e avvia; macOS vede i due ponti, avvia `IOPCI2PCIBridge`, ma **non guarda dietro**: «Still waiting for root device» |
| B | come A con hot-plug scambiato | uguale ad A |
| C | xHCI sul bus 0, due NVMe dietro porte con e senza hot-plug | radice montata dalla chiavetta, `launchd` parte (118 righe; con `io=0x7` in 10 minuti non arriva a WindowServer); i due NVMe **non** si vedono |

La riga che spiega tutto, uguale per ogni porta: `bridge 0:28:0 nolink linkStatus 0x0011, linkCaps 0x300604`, con
`supportsHotPlug 0`. La porta di QEMU dichiara di saper riportare lo stato del collegamento (Link Capabilities bit 20,
«Data Link Layer Link Active Reporting Capable») ma tiene **spento** il bit «Data Link Layer Link Active» (Link Status bit
13) anche con il dispositivo collegato; IOPCIFamily allora considera la porta senza collegamento e non scansiona il bus
dietro (`bridgeScanBus`, sorgente pubblico di IOPCIFamily). Nel codice di QEMU (`hw/pci/pcie.c`) quel bit si accende solo
in `pcie_cap_slot_plug_cb`, cioè quando l'hot-plug lo gestisce la porta stessa; nelle macchine q35 recenti l'hot-plug lo
gestisce l'ACPI (`ICH9-LPC.acpi-pci-hotplug-with-bridge-support=on`) e il bit resta spento. Il problema non è il numero
del bus né AnathemaPCIRoot: è una differenza tra QEMU e l'hardware vero.

**Sul PC vero** le porte PCIe Intel accendono quel bit quando il collegamento è su (è così che i Mac Intel vedono i loro
dispositivi, tutti dietro porte del genere), quindi **ci si aspetta che Wi-Fi e lettore SD dietro le porte siano visti**.
Resta da confermare sul PC, ed è facile da leggere: con `pci_log=0x600 pci_log_mode=0x1` negli argomenti, la seriale o il
registro mostrano per ogni porta `bridge 0:28:N ... linkStatus 0x....`: deve esserci il bit 0x2000 e non la parola
`nolink`.

**Seconda prova (run `51282694679`, stessi avvii A e B con `-global ICH9-LPC.acpi-pci-hotplug-with-bridge-support=off`,
cioè hot-plug PCIe nativo, che in QEMU accende il bit):** **riuscita.** Con il bit acceso (`bridge 0:28:0 linkStatus 0x2011`, senza `nolink`) IOPCIFamily scansiona i bus dietro
le porte: in entrambi gli avvii macOS 27 pubblica l'xHCI a 1:0:0 (`AppleUSBXHCIPCI` sotto `pci-bridge@1C/IOPP`), trova la
chiavetta e **monta la radice da lì** («Got boot device = .../pci-bridge@1C/IOPP/pci1b36,d@0/AppleUSBXHCIPCI/...»),
`launchd` parte (118 e 120 righe), e l'NVMe a 2:0:0 si avvia («Successfully initialized NVMe drive», `IOMediaBSDClient`
pubblicato; i due «AppleNVMe Assert failed» vengono dal disco vuoto). Uguale con e senza hot-plug sulla porta (A e B). Il
caricatore fa la mappa USB anche dell'xHCI sul bus 1 (`usb map 01:00.0`). **Conclusione: AnathemaPCIRoot non si ferma al
bus 0; in QEMU serve `-global ICH9-LPC.acpi-pci-hotplug-with-bridge-support=off` per avere porte PCIe che si comportano come
quelle vere.** Vale anche per le prove di A (scheda AMD finta dietro una porta) e per ogni prova futura con dispositivi
dietro porte PCIe. (A14 della sessione A studia lo stesso punto leggendo il codice: al momento di questa scrittura
non ha ancora un esito in STATO § 6; questo risultato va confrontato con il suo.)

## 5. Rischi

- RealtekCardReader: basso (vedi § 1). Si toglie togliendo un bundle id dalla collezione.
- Mappa USB: se il caricatore sceglie male le porte, un dispositivo USB 3 in una porta che macOS non crea non si vede
  (compresa la chiavetta di avvio: «Still waiting for root device»). Rimedio: provare un'altra porta, o
  `\anathema\usbmap.txt`. Sul 5285 il disco interno è SATA (bus 0), quindi una volta installato non dipende dall'USB.
- `pci_log`/`io=0x7` rallentano l'avvio (con `io=0x7` in 10 minuti non si arriva al login in QEMU): da usare solo per
  le prove, non nella chiavetta normale.

## 6. Piano per il PC vero e cosa chiedere

1. Dalla live HackMate sul 5285: `lspci -nnvv` (da root: serve per Link Status, Slot Capabilities e per vedere su
   quale porta stanno Wi-Fi e lettore SD) e `lsusb` (lettore SD USB? fotocamere: non devono comparire come UVC). Il
   rapporto `hwprobe` oggi ha gli ID PCI, la topologia e il tipo di porta PCIe, ma **non** lo stato del collegamento né le
   Slot Capabilities delle porte, e degli USB conta solo quanti dispositivi «altri» ci sono senza elencarli. **Proposta
   (non fatta):** in `hwprobe/pci.py`, `parse_config`, aggiungere a `caps["pcie"]` i bit Link Status 0x2000 (DLLLA), Link
   Capabilities bit 20 e Slot Capabilities bit 6 (hot-plug); in `hwprobe/usb.py` restituire anche l'elenco `devices`
   (vid:pid, nome) oltre al conteggio.
2. Prima chiavetta Anathema con RealtekCardReader nella collezione (come `chiavetta-e8.sh`) e argomenti
   `pci_log=0x600 pci_log_mode=0x1` solo per la prima volta. Guardare: «usb map 00:14.0» nel registro del caricatore;
   le righe `bridge 0:28:N ... linkStatus` (niente `nolink` dove c'è il Wi-Fi o il lettore); il lettore SD in
   Informazioni di sistema o in `ioreg -l | grep -i rtsx`; una scheda microSD che si monta.
3. Se le porte risultassero `nolink` anche sul PC vero (improbabile), la proprietà `kIOPCIIgnoreLinkStatusKey` sul nodo
   del ponte nel registro (IOPCIFamily la legge in `bridgeScanBus`) farebbe scansionare comunque: da proporre ad
   Anathema, non da fare noi.
4. BIOS: nessun aggiornamento necessario per queste parti; non si flasha nulla.

## Riepilogo

- Lettore microSD: **da provare sul PC** (RealtekCardReader 0.9.8 si collega e regge l'avvio; serve l'ID del chip).
- Fotocamere: **non supportabili** (IPU3 + MIPI, niente UVC).
- USB (A e C, dati): **funziona** (xHCI sul bus 0, mappa delle porte automatica di Anathema); USB-C video: grafica (D).
- Thunderbolt 3: non presente sul 5285.
- Dispositivi dietro porte PCIe: **funziona** in QEMU con hot-plug PCIe nativo (xHCI sul bus 1 con la radice, NVMe sul
  bus 2); sul PC vero atteso uguale, da guardare con `pci_log` (nessun `nolink`).
- Run: `51274897351`, `51282694679` (e `51274672525` annullata).

## Fonti

- RealtekCardReader: https://github.com/0xFireWolf/RealtekCardReader (README, Changelog, Info.plist), BSD-3-Clause;
  RealtekCardReaderFriend: https://github.com/0xFireWolf/RealtekCardReaderFriend (dipende da Lilu).
- IOPCIFamily (sorgente pubblico Apple): https://github.com/apple-oss-distributions/IOPCIFamily (`IOPCIConfigurator.cpp`,
  `bridgeScanBus`, `IOPCIIsHotplugPort`; `IOPCIBridge.cpp` per `pci_log`, `pci_log_mode`; `pci=0x1/0x2` è deprecato).
- QEMU `hw/pci/pcie.c` (https://github.com/qemu/qemu), `pcie_cap_slot_plug_cb`.
- Fotocamere: serie di patch «Enable cameras on Dell Latitude 5285 2-in-1» sulla lista del kernel Linux (2026).
- Porte: Dell «Latitude 5285 2-in-1 Visual Guide» (KB 000125768), Dell KB 000130984 (USB-C e Thunderbolt 3), recensioni
  Windows Central (5285) e Notebookcheck (5290).
- Anathema: `docs/usb-port-map.md`, `tools/m27/kext/AnathemaUSBMap`, `tools/m27/kext/AnathemaACPIPlatform/pci.cpp`.
