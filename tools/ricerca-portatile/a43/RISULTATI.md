# A43: un portatile Lenovo con HD 520 e Radeon sotto macOS 27 (27/12)

Ramo `prova/a43` da `chiavetta/amico-z270`. Prove nel simulatore con la copia 0.1.0 `51178794578`, sulle macchine AMD di
GitHub, workflow `prova-igpu-macos.yml`. Solo testo: nessun file di Apple, nessuna tabella del PC vero.

## Il portatile

Un portatile Lenovo ideapad 300 da 15,6" (BIOS UEFI del 2015, Secure Boot acceso):

- processore Intel i7-6500U (Skylake U, 2 core e 4 thread);
- grafica integrata Intel HD Graphics 520, **8086:1916**;
- scheda dedicata AMD Radeon R5 M330 (GCN 1, famiglia «Sun/Exo», di solito 1002:6660 o 1002:6665): macOS non ha driver
  per lei. Sui portatili di questo tipo è senza uscite («muxless»): pannello, HDMI e VGA sono tutti della Intel;
- Windows 11.

Rete, Wi-Fi, audio, tastiera, touchpad e pannello (misura, memoria riservata dal BIOS) non li conosciamo ancora.

Nella live (`hwprobe/igpu.py`, `tahoe_driver`) la 1916 di un portatile va sulla strada `skl`: piattaforma 0x59160000, senza
HDMI, `HMLGraficaIntel` la presenta come 5916 (Kaby Lake, HD 620; personalità `HD520` del suo `Info.plist`). Prima di oggi
era «mai provata».

## Cosa ho aggiunto al simulatore (solo sul ramo, piccolo)

- `hml-igd`, solo con `modello=kbl`:
  - `device=0x1916`: la scheda ha l'ID della HD 520 (revisione 07) invece di 5916; il resto del modello resta quello di D;
  - `pannello=1366x768` o `pannello=1920x1080`: pannello eDP da 15,6" con tempi tipici (72,3 MHz e 138,5 MHz, 60 Hz;
    non letti da un PC vero). Il predefinito resta il 1920x1280 del Latitude. In `hml-igd-kbl.h` i numeri del pannello ora
    stanno in una tabellina; le righe del firmware sono arrotondate a 64 byte (1366 punti diventano 1376 in memoria);
  - il driver UEFI della ROM (`gop/`) legge la misura del pannello dalla scheda (registro `FW_MODESET`, solo kbl) e accetta
    la 1916. Con 5916 e senza opzioni tutto resta come prima (provato in locale: 1920x1280 come sempre).
- `hml-pci-esca` (in `hml-hda.c`): con `vendor=0x1002,device-id=0x6660,bar-mb=256` fa da Radeon senza driver, classe
  0x0380, BAR di 256 MB e di 256 KiB a 32 bit (come le mette il BIOS di quegli anni, sotto i 4 GiB), che rispondono 0. Il
  registro dice chi legge o scrive le BAR e chi cambia il registro di comando. La proprietà `id` è diventata `device-id`
  (`id` è un nome riservato di QEMU: non si poteva usare).
- `prova-igpu-macos.yml`: input `portatile` (solo con `modello=kbl`): `hd520-1366`, `hd520-1366-radeon`,
  `hd520-1080-radeon`. Mette `device=0x1916` e il pannello, la ROM con 1916 e, con `-radeon`, una porta PCIe (00:1d.0) con
  la Radeon finta dietro (bus 1). Nel rapporto c'è una sezione «portatile (A43)».

Provato prima in locale (QEMU 11.1.4 compilato, OVMF, senza macOS): firmware acceso a 1366x768 e a 1920x1080, Radeon finta
vista da OVMF sul bus 1 con le BAR, nessun errore; i modelli di prima uguali.

## Le prove

Tutte: `modello=kbl`, piattaforma 0x59160000 (quella che sceglie la live), `HMLGraficaIntel` che presenta la 1916 come 5916,
Radeon finta presente, 25 minuti, macchine AMD.

| Run | Prova | Piattaforma | Pannello | Schermo | Panic | WindowServer | CompositorMetal |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `52043066777` | (a) driver Intel senza Metal, 64 MB, 1366x768 | 59160000 («PlatformID found») | acceso, 1366x768, luce 100% | **97%**, cambiato 22 volte | no | sì (scrivania disegnata, 1.654 cambi di immagine) | no (senza Metal) |
| `52043075676` | (b) come (a) con 32 MB e la correzione (`HML_MEMORIA=19,9`) | 59160000 | acceso, 1366x768, luce 100% | **97%**, cambiato 19 volte | no | sì | no (senza Metal) |
| `52048349037` | (c) Metal come la live (`metal=live`), 32 MB corretti, 1366x768 | 59160000 | acceso, 1366x768 | 0% (come sempre con Metal: la scheda finta non disegna il 3D), 21.120 immagini nuove | no | sì, disegna con Metal | **sì**: 14.230 command buffer finiti a 1280 s, 0 errori |
| `52048358724` | (d) senza Metal, 32 MB corretti, pannello 1920x1080 | 59160000 | acceso, 1920x1080 | **100%**, cambiato 23 volte | no | sì | no (senza Metal) |

Dettagli di (a) e (b):

- `HMLGraficaIntel: 8086:1916 si presenta come 8086:5916 (letta: 5916)`, poi `PlatformID found: 59160000`; il caricatore
  passa a macOS lo schermo del firmware `1366x768 stride 1376`.
- Lo schermo del firmware resta acceso fino al driver di Apple; da circa 5 minuti e mezzo il contenuto è al 97% e cambia
  fino alla fine (come nelle prove riuscite del Latitude finto, `51203025392` e `51272078313`).
- Con 32 MB: senza correzione il driver vorrebbe 35 MB e andrebbe in panic subito (già visto da D, `51271992081`); con la
  correzione ne chiede 20 (`stolen: da 34 a 19 MB`) e parte. Quindi **la correzione dei 32 MB vale anche per la HD 520**: è la
  stessa piattaforma 0x59160000 dello stesso driver.
- Solo i soliti messaggi del driver (`ME PCI ACPI device not found`, `AGDC not registered`, `DRMStatus`); nessun panic.

Dettagli di (c) e (d):

- (c) è la strada della chiavetta della live (`costruisci-in-alpine.sh intel` con `HML_METAL=1`): nel disco `metal=1` e
  `memoria=19,9` (qui la passa il workflow; sul PC vero la sceglie la live da GGC). WindowServer apre l'acceleratore Intel (client di tipo 2 e 4 a 8 s), le pipeline si compilano, e da circa
  3 minuti e mezzo la scrivania la disegna Metal: 14.230 command buffer mandati e finiti a 1280 s, **0 errori**, circa
  23.000 cambi di immagine chiesti allo schermo, nessun panic né crash di programmi in 25 minuti. Sono gli stessi segni della
  HD 530 (F7, `51638919697`) e del NUC8 (F16, `51771154140`), per cui la live ha messo `METAL_TESTED` a «desktop».
- (d): stessa cosa di (b) con un pannello 1920x1080 (righe di 1920 punti, nessun arrotondamento): 100% dei punti accesi,
  cambiato 23 volte, nessun panic. Anche 1920x1080 sta nei 19 MB della correzione (7,9 MB).

## La Radeon R5 M330

**Nel simulatore non dà fastidio.** La Radeon finta la toccano solo OVMF (registro di comando, all'avvio) e la
configurazione PCI di macOS (`PCI configuration end, bridges 2, devices 6`). Nessuno legge o scrive le sue BAR, nessuno
cambia il registro di comando dopo il firmware, nessun panic, nessun ritardo all'avvio.

**Nel codice di Anathema** (clone in `/home/user/summythq/anathema`, letto alla 0.1.0 `8083935` che usiamo e al `d7a1104`):

- **caricatore:** alla 0.1.0 non tocca nessuna scheda video. Nel `d7a1104` ci sono `rebar.rs` (rimpicciolisce una BAR
  «resizable» oltre 256 MB: la R5 M330 non ha questa capacità) e `pci64.rs` (toglie un bit dagli argomenti se una scheda
  video sopra i 4 GiB non ci sta sotto: con il BIOS del 2015, che mette tutto sotto i 4 GiB, non succede);
- **driver:** nessun driver di Anathema prende una scheda AMD. `AnathemaFB` (che c'è solo con `M27_FB=1`) per le schede
  che non sono virtio-gpu non fa niente senza `anfb`; `AnathemaAccel` prende solo NVIDIA e le schede virtuali. Resta
  `IONDRVFramebuffer` di Apple, che si attacca alle schede video senza driver ma, senza schermo del firmware su di lei, non
  disegna niente;
- **ACPI:** `AnathemaACPIPlatform` sa chiamare `_PS0`/`_PS3` di un dispositivo, ma in macOS 27 i dispositivi PCI non sono
  collegati ai nodi ACPI (niente `acpi-path`, visto da E5): la Radeon non viene spenta da nessuno.

**Quindi:** la Radeon resta accesa come la lascia il BIOS, senza lavorare. Non blocca l'avvio, ma consuma (qualche watt:
batteria più corta, più calore, ventola). **Spegnerla non serve per partire.** Per la batteria si può farlo dopo, senza
cambiare il caricatore: la 0.1.0 aggiunge le tabelle `\anathema\acpi\*.aml` della partizione EFI, quindi basta un SSDT che
chiami il metodo `_OFF` (o `_PS3`) della Radeon, come `SSDT-dGPU-Off` di Dortania, senza la condizione `_OSI("Darwin")`.
Il percorso ACPI (per esempio `\_SB.PCI0.RP01.PEGP`) va letto dal DSDT del PC vero, che resta privato. Se il BIOS ha una
voce per la sola grafica integrata («UMA»), è la strada più semplice; su questi Lenovo spesso non c'è.

## Tastiera e touchpad

- Con la 0.1.0 (quella della live) la tastiera e il touchpad interni **non funzionano**: `AnathemaPS2` e `AnathemaI2CHID`
  entrano solo con `M27_LAPTOP=1`, che la live non mette mai (`70-stick.sh` della 0.1.0, righe 170-177).
- Nel `d7a1104` entrano di base (`M27_INPUT=1`): PS/2 solo se l'ACPI ha un nodo tastiera o mouse (`PNP0303`, `PNP0F13` e
  simili, anche come ID compatibile), touchpad PS/2 nella sua emulazione da mouse; I2C HID anche in modo ACPI `INT3442`-
  `INT3447` (G2, run `51556351593`). Mai provato su un PC vero.
- Un ideapad 300 del 2015 ha quasi certamente la tastiera PS/2; il touchpad è PS/2 o I2C (lo dirà il rapporto).

**Serve una tastiera e un mouse USB** per l'installazione e per la prima accensione di macOS (Assistente Impostazioni),
almeno finché la live usa la 0.1.0.

## Cosa cambiare nella guida o nella chiavetta (proposte per C)

1. `hwprobe/igpu.py`: la 1916 da portatile ora è provata nel simulatore: `"simulated": dev in ("5916", "1916")` e
   `METAL_TESTED["1916"] = "desktop"` (run `52048349037`). Non serve altro: la strada (skl, 0x59160000, niente HDMI,
   correzione dei 32 MB scelta da GGC) è già quella giusta, anche con Metal.
2. Avviso nella guida per i portatili (già proposto da G4): «Tastiera e touchpad del portatile non funzionano ancora in
   macOS 27: collega una tastiera e un mouse USB». Facoltativo: `HML_PORTATILE=1` → `M27_LAPTOP=1` (PS/2, I2C, batteria),
   mai provato su un PC vero.
3. Avviso per i portatili con una scheda dedicata AMD o NVIDIA senza driver: «resta accesa e consuma: batteria più corta».
   Più avanti, se serve: l'SSDT che la spegne in `\anathema\acpi\`, con il percorso ACPI letto dal rapporto.
4. Uscite esterne: con 0x59160000 nessuna uscita è dichiarata HDMI (le istruzioni per farlo si conoscono solo per
   0x59120000). L'HDMI del portatile potrebbe non funzionare; la VGA (un convertitore da DisplayPort) non è mai stata provata.

## Rischi sul PC vero

- **Schermo nero o luce sbagliata:** il driver di Apple scrive i suoi valori della retroilluminazione (nel simulatore
  0xC8254 = 0x056C056C). Se il BIOS Lenovo usa un'altra frequenza, la luce può restare spenta o sfarfallare (su macOS 13+
  WhateverGreen lo corregge, da noi non c'è). Serve il valore di `BLC_PWM_CTL1/2` dal rapporto.
- **Pannello vero:** i tempi del 1366x768 del simulatore sono inventati; un pannello a 6 bit, o un'EDID senza la profondità del
  colore, non è imitato.
- **Prima volta su un pannello eDP vero:** la HD 530 da fisso presentata come Kaby Lake parte su un PC vero; il pannello
  interno con 0x59160000 non è mai stato provato su un PC (il Latitude è fermo prima).
- **Memoria:** se il BIOS dà 32 MB fissi la correzione la sceglie la live da sola (provata solo nel simulatore); sotto i 29 MB
  la live dice di no.
- **Radeon accesa:** batteria e calore, nessun blocco previsto.
- **Tastiera e touchpad interni muti** (vedi sopra); **Wi-Fi** quasi certamente no (Realtek, Atheros o Intel 3165: nessuno nei
  driver della 0.1.0); l'Ethernet Realtek RTL8101/8106E (10ec:8136), se c'è, è nell'elenco di `AnathemaRE` (`M27_NET_RE`).
- **Windows e Secure Boot:** se Windows 11 ha BitLocker o «Crittografia dispositivo», spegnendo Secure Boot può chiedere la
  chiave di ripristino: va annotata prima.
- **Orologio:** con il caricatore 0.1.0 su un Lenovo l'orologio andava lento dello 0,2% (G1); un processore solo (`cpus=1`)
  se non si usa `HML_CPUS`.
- **Sospensione e coperchio:** senza `M27_LAPTOP` non sono gestiti: meglio non chiudere il coperchio con macOS acceso.

## Dati da leggere sul PC vero dalla live

Le tabelle ACPI, la VBT e l'EDID con il numero di serie restano private (copia cifrata), mai nel repository.

1. **Rapporto:** F9 → «Rapporto hardware per Anathema (macOS 27, ricerca)» → «Salva su chiavetta USB». Contiene la grafica
   Intel (GGC, memoria riservata, registri del pannello e della luce, EDID, VBT), il chassis (portatile o no) e i dispositivi.
2. Dalla shell di root (F9 → «Apri una shell di root») o in modalità assistita:
   - `lspci -nnk` (Intel, Radeon con il suo ID esatto, rete, Wi-Fi, SATA: 9d03 = AHCI, 282a = RAID);
   - memoria riservata: `setpci -s 00:02.0 50.w` e `dmesg | grep -i stolen`;
   - pannello: `cat /sys/class/drm/card*-eDP-1/modes`, `edid-decode < /sys/class/drm/card*-eDP-1/edid` (misura, tempi, bit
     per colore), `cat /sys/class/backlight/*/max_brightness`;
   - Radeon: `cat /sys/bus/pci/devices/0000:01:00.0/firmware_node/path` (il percorso ACPI per lo spegnimento) e `power_state`;
   - tastiera e touchpad: `cat /proc/bus/input/devices` (SynPS/2, ETPS/2 = PS/2; «ELAN...:00» o «SYNA...:00» = I2C) e
     `cat /sys/bus/acpi/devices/*/hid | sort -u | grep -E 'PNP0F|PNP030|ELAN|SYN|ETD|INT34'`;
   - audio: `cat /proc/asound/cards` e `head -60 /proc/asound/card*/codec#0` (`hml-audio-info` di H1 non è ancora nella
     live: è solo su `prova/h1`);
   - rete e Wi-Fi: `lspci -nn | grep -iE 'net|ether'` e `lsusb` (Bluetooth); niente indirizzi MAC nel rapporto;
   - Secure Boot: `mokutil --sb-state`;
   - tabelle ACPI (solo copia privata): `/sys/firmware/acpi/tables/DSDT` e `SSDT*`.

## Messaggio per chi ha il portatile

> Ciao! Per provare macOS 27 sul tuo Lenovo servono due cose: sistemare il BIOS e mandarci un rapporto.
>
> **Prima di tutto:** se Windows usa BitLocker o la «Crittografia dispositivo», annota la chiave di ripristino (la trovi
> nel tuo account Microsoft, alla voce dei dispositivi): dopo il cambio nel BIOS Windows potrebbe chiedertela.
>
> **1. Nel BIOS.** Spegni il portatile. Premi il piccolo tasto «Novo» (un forellino o pulsantino vicino alla presa di
> alimentazione o al tasto di accensione; serve una graffetta) e scegli «BIOS Setup». In alternativa accendi e premi
> subito più volte F2 (o Fn+F2).
> - Nella scheda «Security»: **Secure Boot → Disabled**.
> - Nella scheda «Boot»: lascia **UEFI**.
> - Se trovi una voce «Graphic Device» con «Switchable» e «UMA», scegli **UMA** (solo la grafica Intel). Se non c'è, va
>   bene così.
> - Non cambiare altro. La memoria della grafica (DVMT) di solito su questi Lenovo non si può scegliere: la leggiamo noi.
> - Esci salvando: F10, poi «Yes».
>
> **2. Avvia la chiavetta HackMate Live:** con il tasto Novo scegli «Boot Menu» e poi la chiavetta (oppure F12 o Fn+F12
> all'accensione).
>
> **3. Salva il rapporto:** nella guida premi **F9** → «Rapporto hardware per Anathema (macOS 27, ricerca)», aspetta che
> compaia il testo e premi «Salva su chiavetta USB». Mandaci la cartella «HackMate-Live-Rapporto» che trovi sulla
> chiavetta. Se puoi, attiva anche la «Modalità assistita» (sempre da F9): così leggiamo noi il resto a distanza.
>
> **Per macOS ti serviranno una tastiera e un mouse USB:** quelli del portatile per ora non funzionano. Se hai un cavo di
> rete, tienilo a portata di mano: il Wi-Fi molto probabilmente non andrà.
