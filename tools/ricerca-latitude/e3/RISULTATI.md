# E3: Ethernet con un adattatore USB sul Latitude 5285 (macOS 27.3 con Anathema beta1)

Lavoro di E3 per la sessione E, 23/12. Il Latitude 5285 non ha una porta di rete e il Wi-Fi Intel 8265 probabilmente
non andrà (lo segue E1). Per questo la rete dovrà passare da un adattatore USB.

**Esito in una riga:** **funziona con un adattatore Realtek RTL8153** (USB-C o USB-A, gigabit) e una chiavetta fatta con
`M27_NET=1 M27_NET_URE=1`. La strada usa i driver di Apple ed è già stata provata dagli autori di Anathema sui modelli
QEMU. Resta **da provare sul PC**: nessun adattatore vero è mai stato provato sotto Anathema. La nostra prova in QEMU è
pronta (`prova-latitude-e3.yml`) ma **non è partita**: l'avvio della run è stato bloccato dai permessi di questa
sessione (vedi «Run»).

## 1. Cosa c'è in Anathema beta1 (`9a5310c`) per la rete via USB

Ho letto i sorgenti di Anathema: `tools/m27/r273/pipeline/70-stick-portable.sh`, `tools/kc-roots.txt`,
`tools/kcbuild.py`, `docs/hardware.md`, `tools/m27/kext/AnathemaAXEN/`. Ho letto anche le note dei modelli QEMU di
Anthem (destinal/anthem, `qemu/MODEL-rtl8153.md`, `MODEL-ax88179.md`, `README.md`), che sono il progetto di prova
degli stessi autori.

- **Senza `M27_NET=1` non c'è nessuna rete.** `kc-roots.txt` non ha `IONetworkingFamily` né alcun driver Ethernet. La
  collezione di base della copia personale (`50842167900`) quindi non vede nessun adattatore, qualunque sia.
- **I dext di DriverKit non partono sotto Anathema.** `kcbuild.py` ha l'opzione `--undefer` («no driverkit handoff on
  m27») proprio perché le personalità che aspettano il passaggio a DriverKit non si legano mai. Servono kext nella
  collezione: un driver che esiste solo come `.dext` in `/System/Library/DriverExtensions` non serve.
- **`M27_NET=1`** mette nella collezione `IONetworkingFamily` (con la correzione dell'entitlement) e questi driver USB
  di Apple:
  - `com.apple.driver.usb.cdc.ecm` (AppleUSBECM, CDC ECM), con `--undefer` su `usb.cdc` e `usb.cdc.ecm`;
  - `com.apple.driver.usb.ethernet.asix` (il driver ASIX di Apple, per i vecchi adattatori USB 2.0);
  - più AnathemaEM e gli altri driver PCI. La prova `50678615649` e quelle sulla copia beta1 (`50954368452`) mostrano
    che con `M27_NET=1` la rete di questa copia funziona (DHCP, DNS, connessioni).
- **`M27_NET_URE=1`** (vuole `M27_NET=1`) aggiunge `com.apple.driver.usb.realtek8153patcher` e
  `com.apple.driver.usb.cdc.ncm`. È il percorso dei Mac veri per i Realtek RTL8153 e RTL8156/8156B:
  1. il patcher di Apple riconosce l'adattatore (26 marche, tra cui 0bda:8156) e carica la patch del microcontrollore
     di Realtek, che è dentro il kext: niente firmware da scaricare;
  2. `AppleUSBCDCCompositeDevice` sceglie la configurazione CDC dell'adattatore: ECM sull'RTL8153 (AppleUSBECM, `en0`
     a 1 Gbit), NCM sull'RTL8156 (AppleUSBNCM, 2,5 Gbit).
- **`M27_NET_AXEN=1`** (vuole `M27_NET=1`) aggiunge **AnathemaAXEN**, il port di axen(4) di OpenBSD fatto da Anathema
  (licenza MIT, codice ISC di OpenBSD) per l'ASIX AX88179 e l'AX88178A. Lo stesso codice guida anche AX88179A e
  AX88772D. macOS non ha un driver per questi chip. È un kext di Anathema, «sperimentale». Prende:
  - 0b95:1790 (AX88179 e AX88179A, che si distinguono da bcdDevice 0x0100 e 0x0200);
  - 0b95:178a (AX88178A);
  - D-Link 2001:4a00, Lenovo 17ef:304b, Samsung 04e8:a100, Sitecom 0df6:0072.
- **RNDIS** (telefoni Android in tethering, la seconda configurazione di `usb-net` di QEMU): macOS non ha mai avuto un
  driver RNDIS, e il vecchio HoRNDIS di terze parti non è per macOS 27. Non supportabile.
- **Lilu, OpenCore, ACPI, firmware:** non servono. Il microcodice Realtek è dentro il kext di Apple, l'AX88179 non ne
  ha. Non c'è nulla di terze parti da scaricare, quindi non ci sono sha256 da fissare.

### Cosa hanno già provato gli autori (Anthem, QEMU 11.1.4 con i loro modelli, macOS 27.3 sotto Anathema)

| Adattatore (modello QEMU) | Driver | Esito dichiarato (note `MODEL-*.md`, 14/12) |
| --- | --- | --- |
| RTL8153 0bda:8153 (`usb-rtl8153`) | patcher + AppleUSBECM (Apple) | `en0` 1 Gbit, DHCP, ping, 32 MB scaricati e 24 MB inviati con sha256 giusto (152/71 Mbit/s nel modello), giù/su 3 volte, riavvio, nessun panic |
| RTL8153 TP-Link UE300 2357:0601 | idem | tutto riuscito |
| RTL8153 con ID non in lista (Microsoft 045e:07c6) | AppleUSBECM senza patch | `en0` e DHCP (lista di prove non completa) |
| RTL8153B (`chipver=0x6010`) | patcher + ECM | `en0` e DHCP |
| RTL8156 (`usb-rtl8156`) | patcher + AppleUSBNCM | `en0` a 2500, con la correzione dell'xHCI di QEMU |
| AX88179 e AX88178A (`usb-ax88179`) | AnathemaAXEN | `en0` 1000/full, DHCP, 32 MB scaricati e 24 MB inviati con md5 giusto, giù/su, 5 riavvii, nessun panic |

Un difetto del **QEMU di serie** (non dell'hardware vero): dopo un pacchetto corto l'xHCI di QEMU non manda l'evento
IOC dell'ultimo TRB, e i driver di rete USB di macOS si bloccano in ricezione (DHCP che finisce su 169.254). Anthem lo
corregge (`0016-xhci-short-packet-ioc.patch`, nel fork `destinal/anthem-qemu`). Sui controller Intel veri il problema
non c'è.

## 2. Collegamento nella collezione

Non ho potuto fare una run, quindi non ho un `kcbuild` mio. Quello che si sa:
- il passo 70 di beta1 ha questi interruttori così come sono, e si ferma da solo se un kext `net.summyt.*` ha simboli
  aperti;
- i driver USB di rete di Apple vengono dal KDK 26C60 stesso, quindi le versioni combaciano per costruzione;
- AnathemaAXEN dipende solo da `IONetworkingFamily`, `IOUSBHostFamily`, `AppleUSBHostCompositeDevice` e dalle KPI;
- nessun conflitto previsto. AnathemaAXEN prende solo ID ASIX, che nessun driver di Apple tocca, e il patcher Realtek
  solo ID Realtek e OEM.

Il workflow `prova-latitude-e3.yml` stampa comunque i simboli aperti, i kext della collezione e l'elenco completo delle
personalità USB dei driver di rete del KDK 26C60 (vendor:product, classi, configurazione, punteggio, `IOMatchDefer`, «nella
collezione» sì/no). Lo fa `rete-usb.py kdk`, solo con nomi e numeri.

## 3. Prova in QEMU (pronta, non eseguita)

File (tutti in `tools/ricerca-latitude/e3/`, più il workflow):
- `chiavetta-e3.sh`: copia di `chiavetta-amd.sh` che rifà il solo passo 70 con gli interruttori di rete scelti (input
  `rete`, predefinito `M27_NET=1 M27_NET_URE=1 M27_NET_AXEN=1`) e scrive l'elenco del KDK;
- `Dockerfile`: QEMU 11.1.4 di Anthem (`destinal/anthem-qemu` al commit `caafa7ff3c629266111725aa2bc30bacce69ab1c`, quello
  fissato in `destinal/anthem/build.sh`, GPL-2.0-or-later). Ha `usb-rtl8153`, `usb-rtl8156`, `usb-ax88179` e la correzione
  dell'xHCI. Si costruisce nella run, nessun binario nel repository;
- `rete-usb.py`:
  - `radice`: servizio di launchd che, come in `prova-sottotipo-cpu`, scrive sulla console righe `HMLRETE` 4 volte in
    circa 9 minuti: `ifconfig`, `networksetup -listallhardwareports`, `scutil --nwi`/`--dns`, albero USB con i driver
    presi (`ioreg`), proprietà dei controller di rete, e per ogni `en*` DHCP (`ipconfig getpacket`), ping al gateway,
    scaricamento di 16 MB dal server della run con sha256, `curl` verso github.com, apple.com, example.com e `netstat -i`.
    Gli indirizzi MAC vengono filtrati;
  - `rapporto`: legge le righe `HMLRETE` dal registro seriale;
- `.github/workflows/prova-latitude-e3.yml`, due avvii della copia `50842167900`:
  - `anthem`: QEMU di Anthem con quattro adattatori, ognuno sulla sua rete e con la sua cattura contata da
    `conta-rete.py`:
    - `usb-net` di QEMU su 10.0.11.0/24. Ha due configurazioni: la prima è RNDIS (valore 2, interfaccia 2/2/ff), la
      seconda CDC ECM (valore 1, 2/6/0); classe del dispositivo 2, ID 0525:a4a2;
    - `usb-rtl8153` su .12, con ID scelto dall'input `rtl8153_id`;
    - `usb-ax88179` su .13;
    - `usb-rtl8156` su .14;
  - `stock`: QEMU di Alpine con il solo `usb-net`, senza correzione dell'xHCI, per confronto.

Cosa mi aspetto, senza averlo visto:
- RTL8153, RTL8156 e AX88179 come nella tabella sopra;
- `usb-net`: interfaccia ECM se `AppleUSBCDCCompositeDevice` sceglie la configurazione ECM e non quella RNDIS;
- in `stock`, ricezione bloccata (DHCP fallito) per il difetto dell'xHCI.

## 4. Il PC vero: porte, rischi, piano

**Porte** (scheda tecnica Dell e recensioni):
- due USB-C (DisplayPort su USB-C, una anche per la ricarica) e una USB-A 3.0 (3.1 Gen 1);
- **niente Thunderbolt 3**. Gli adattatori finiscono quindi sul controller xHCI del chipset (Sunrise Point-LP), che
  `AppleUSBXHCIPCI` gestisce. Va bene un adattatore USB-C, ma anche uno USB-A.

**Limite delle 15 porte:**
- l'xHCI di Sunrise Point-LP ha più di 15 porte (USB 2 più USB 3) e il driver di Apple ne crea al massimo 15;
- AnathemaUSBMap le sceglie dalle tabelle ACPI (`_UPC`/`_PLD`) e tiene prima le porte con un dispositivo collegato;
- quindi conviene **collegare l'adattatore prima di accendere**. Se una porta non va, provare l'altra: il caricatore
  scrive le sue scelte (`usb map 00:14.0: ...`) in `\anathema\boot.log` sulla chiavetta.

**Rischi:**
- `M27_NET=1` vuole nel disco la voce `sandbox_check_network` di m27aot, che senza manda in panic launchd. La copia beta1
  ce l'ha, come mostrano le prove con rete sulla copia `50842167900`;
- AnathemaAXEN è un driver di terze parti mai provato su un chip vero: nel caso peggiore si toglie l'adattatore e si
  rifà la chiavetta senza `M27_NET_AXEN`;
- staccare l'adattatore a caldo è gestito dai driver (willTerminate), ma non è provato su hardware;
- la collezione cresce di poco (qualche MB), molto meno dei kext AMD che A7 ha avviato senza problemi.

**Piano:**
1. **Comprare un adattatore Realtek RTL8153** (vedi sotto). Prima di tutto collegarlo al PC con la live HackMate: nel
   rapporto `hwprobe` (sezione USB, rete) deve risultare con il driver Linux **`r8152`** (oppure `cdc_ether`) e con il
   suo vendor:product. Questo conferma il chip.
2. Chiavetta di macOS 27 con `M27_NET=1 M27_NET_URE=1`, e `M27_NET_AXEN=1` solo se si usa un ASIX. Oggi la live, con
   «aggiungi anche la rete», mette solo `M27_NET=1` (`HML_RETE=1` in `chiavetta-intel.sh`). **Proposta per chi tiene
   quei file:** con `HML_RETE=1` esportare anche `M27_NET_URE=1` (e `M27_NET_AXEN=1`). In più serve un modo di avere la
   rete **senza** i driver Intel, che sul Latitude non vanno messi finché non è pronta la correzione dei 32 MB di D.
3. Avvio con l'adattatore già collegato, cavo di rete attaccato a un router con DHCP. Poi controllare:
   - Impostazioni di Sistema, Rete: compare «USB 10/100/1000 LAN» o simile;
   - `ifconfig en0`: deve dire `status: active`;
   - una pagina web che si apre.
4. Se non va: `ioreg -p IOUSB`, per vedere se l'adattatore c'è e quale driver ha preso, `\anathema\boot.log` per le porte,
   e il registro del kernel (`anusbcon=1` con un adattatore seriale USB, se serve).

**Cosa chiedere dal PC vero:**
- il rapporto `hwprobe` della live **con l'adattatore collegato** (ID, driver Linux, velocità);
- se possibile `lsusb -t` e `ls -l /sys/bus/usb/devices/usb*`, per sapere su quale controller e su quale porta finisce
  ogni presa.

**Proposta per `hwprobe` (non fatta):**
- `usb.py` oggi raccoglie ID, nome, driver Linux e velocità degli adattatori di rete, ma per i root hub non dice a quale
  controller PCI appartengono. Basterebbe leggere il link `/sys/bus/usb/devices/usbN` per avere il PCI del controller;
- la tabella `data/anathema-compat.json` (KDK 26C5056a) dà per 0bda:8153 il solo `AppleUSBHostMergeProperties`,
  «untested». È fuorviante: il driver vero è il patcher più AppleUSBECM, e solo nella collezione con
  `M27_NET=1 M27_NET_URE=1`. Mancano anche 0b95:1790 (AnathemaAXEN con `M27_NET_AXEN=1`) e 0bda:8156 (NCM).

## 5. Consiglio d'acquisto per l'amico

| Scelta | Chip | Driver sotto Anathema | Certezza |
| --- | --- | --- | --- |
| **1ª, da comprare** | **Realtek RTL8153** (o 8153B), gigabit, USB-C o USB-A. È il chip della maggior parte degli adattatori USB-C gigabit di marca: TP-Link UE300/UE300C, molti Anker, UGREEN, Belkin, Lenovo, Dell e i doppi «USB-C a Ethernet» | patcher Realtek + AppleUSBECM di **Apple** (quelli dei Mac veri), `M27_NET=1 M27_NET_URE=1` | **alta** sul driver (codice Apple, provato dagli autori nel modello QEMU anche con ID non in lista); media sul PC finché non si prova un adattatore vero |
| 2ª, se serve 2,5 Gbit | Realtek RTL8156/8156B | patcher + AppleUSBNCM di Apple, stessi interruttori | media (solo modello QEMU, e lì serve la correzione dell'xHCI, che sul PC vero non conta) |
| 3ª, solo se già in casa | ASIX AX88179 / AX88179A (molti adattatori USB 3.0 «generici», 0b95:1790) | AnathemaAXEN (port di OpenBSD, sperimentale), `M27_NET_AXEN=1` | bassa-media (solo modello QEMU, driver di terze parti nuovo) |
| da evitare | dock Thunderbolt (il 5285 non ha Thunderbolt), dock DisplayLink, RNDIS e tethering dei telefoni, Realtek RTL8157 (5 Gbit, mai visto), Microchip LAN78xx, ASIX AX88772 (USB 2.0, 100 Mbit: il driver ASIX di Apple c'è con `M27_NET=1`, ma non è provato) | — | — |

**Come scegliere in negozio:** cercare «RTL8153» nella scheda del prodotto o nelle recensioni. In dubbio, la prova con la
live (driver `r8152`) toglie ogni dubbio prima di installare.

Un hub USB-C semplice (non Thunderbolt, non DisplayLink) con Ethernet di solito ha dentro un RTL8153 e va bene uguale:
anche lì vale la prova con la live.

## Run

- Nessuna run eseguita. Il comando di avvio
  `gh api -X POST repos/secur-hub/HackMate-Live/actions/workflows/prova-latitude-e3.yml/dispatches -f ref=main -f 'inputs[licenze_apple]=AGREE'`
  è stato **rifiutato dai permessi automatici di questa sessione**. La sessione E o il proprietario possono lanciarlo
  così com'è: circa 1 ora e 30 minuti, con la costruzione di QEMU di Anthem e due avvii da 14 minuti.
- Il risultato si legge nel registro del passo «Registri (solo testo)», più il passo della chiavetta per l'elenco del
  KDK.

## Fonti

- Anathema `9a5310c`: `tools/m27/r273/pipeline/70-stick-portable.sh`, `docs/hardware.md`, `tools/m27/kext/AnathemaAXEN/`,
  `THIRD_PARTY.md` (axen di OpenBSD, ISC).
- destinal/anthem (`qemu/README.md`, `MODEL-rtl8153.md`, `MODEL-ax88179.md`), destinal/anthem-qemu commit `caafa7ff`
  (GPL-2.0-or-later).
- Porte del Latitude 5285: scheda tecnica Dell
  (https://si.cdn.dell.com/sites/doccontent/shared-content/data-sheets/en/Documents/Latitude-5285-2-in-1-spec-sheet.pdf),
  guida visiva Dell (https://www.dell.com/support/kbdoc/en-us/000125768), recensione Windows Central
  (https://m.windowscentral.com/dell-latitude-5285-review).

## Esito della prova in QEMU (run 51300216222, 23/12, lanciata dalla sessione E)

Riuscita, macchina AMD, interruttori `M27_NET=1 M27_NET_URE=1 M27_NET_AXEN=1`, copia `50842167900`, 14 minuti per avvio.

| Adattatore finto | Driver in macOS 27 | Interfaccia | DHCP | DNS | Connessioni TCP |
| --- | --- | --- | --- | --- | --- |
| usb-net (CDC ECM) | AppleUSBECMData | en0, 10baseT | 2/2 | 87 | 45 |
| usb-rtl8153 0bda:8153 | patcher Realtek + AppleUSBECMData | en1, «USB 10/100/1000 LAN», 1000baseT | 2/2 | 2 | 16 |
| usb-ax88179 | AnathemaAXEN | en2, «AX88179» | 2/2 | 2 | 16 |
| usb-rtl8156 | AppleUSBNCMData | en3, «USB 10/100/1G/2.5G LAN», 2500Base-T | 2/2 | 2 | 16 |

Avvio di confronto (solo usb-net, QEMU di Alpine): AppleUSBECMData, DHCP, 74 DNS, 62 connessioni. In tutti e due nessun
panic; cade solo `mds` (problema noto della copia). I DNS si concentrano su en0 perché è l'interfaccia primaria.
