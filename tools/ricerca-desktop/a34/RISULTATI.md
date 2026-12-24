# A34: PC fisso i7-6700K (Skylake, Z170/H170) sotto macOS 27 con Anathema, tutto tranne la grafica (24/12)

PC di un amico: i7-6700K (Skylake-S, famiglia 6 modello 94 = 0x5E), scheda madre probabilmente Z170 o H170 (chipset
Sunrise Point-H, da confermare), RX 580/570. Qui solo USB, rete, audio, dischi, processore e sospensione; la grafica è di
A30-A33. Lavoro a tavolino sul repository di Anathema (licenza MIT, copia in sola lettura) e sul QEMU di Anthem (GPL-2.0,
costruito nella run dal Dockerfile di E3), più una prova in QEMU (`prova-desktop-a34`). Nessun file di Apple pubblicato.

Versioni guardate: la nostra copia è `v0.1.0-beta1` `9a5310c` (ricerca, run `50842167900`) e `installer-v0.1.0` `8083935`
(`prossima-versione`); poi `installer-v0.1.2` `a8b20fb` e il loro `main` `d7a1104`.

## 0. In breve

| Pezzo | Esito previsto sul PC | Cosa serve | Prova |
| --- | --- | --- | --- |
| USB del chipset (xHCI 8086:A12F, 26 porte) | **funziona**, con la mappa delle porte di Anathema (tutte le USB 3 tenute, qualche USB 2 persa) | niente (`AnathemaUSBMap` c'è già: la live costruisce con `M27_KEXT_LINUX=1`) | **riuscita in QEMU** con 16+10 porte come il Sunrise Point-H, e controllo senza mappa fermo: § 7 |
| Patch xHCI INTx (`599955e5`) | **non serve** a un Z170: l'xHCI del chipset ha 8 vettori MSI | niente | a tavolino |
| Ethernet Intel I219-V 8086:15B8 / I219-LM 15B7 | **dovrebbe funzionare**: AnathemaEM ha il ramo `em_pch_spt` di OpenBSD | `M27_NET=1` (oggi `HML_RETE=1` solo nei driver Intel) | **riuscita in QEMU** (modello I219 di Anthem): § 7 |
| Killer E2400 1969:E0A1 | **dovrebbe funzionare** con AnathemaALC | `M27_NET=1 M27_NET_ALC=1` (oggi nessuna nostra chiavetta lo mette) | **riuscita in QEMU** (ar8171 vestito da E2400): § 7 |
| Realtek RTL8111 10ec:8168 | **dovrebbe funzionare** con AnathemaRE | `M27_NET=1 M27_NET_RE=1` (idem) | **riuscita in QEMU** (rtl8168 come RTL8111H): § 7 |
| Audio ALC1150 / ALC1220 | **dovrebbe funzionare** (uscite analogiche, cuffie, S/PDIF) | `M27_HDA=1` | **riuscita in QEMU** (codec ALC1220 di Anthem vestito da ALC1150, cuffie infilate a metà): § 7 |
| Audio ALC892 | come sopra, con un rischio: Linux azzera il bit 5 del coefficiente 7, AnathemaHDA no | `M27_HDA=1`; correzione di una riga se resta muto | a tavolino |
| HDMI/DP della RX 580 | **no** con AnathemaHDA (salta le funzioni audio delle schede video, prende solo codec analogici) | strada di A22/A25 (IOAudioHDA), da adattare ad AMD | a tavolino |
| SATA AHCI 8086:A102 | **funziona** (driver di Apple `AppleIntelPchSeriesAHCI`, lo stesso degli iMac 2015) | BIOS in AHCI, non RAID/RST | **riuscita in QEMU** (AHCI di q35, driver generico): § 7 |
| NVMe | **dovrebbe funzionare** (IONVMeFamily di Apple; dietro una porta PCIe del chipset, § 3.3c) | BIOS senza «RST remapping» | **riuscita in QEMU** dietro porta PCIe: § 7 |
| Processore | **va, ma un solo thread su 8** (`cpus=1`) e senza XCPM (frequenza fissa lasciata dal BIOS) | provare `cpus=1` tolto con `xargs-try.txt` (§ 5) | a tavolino |
| Orologio (TSC) | probabilmente giusto | `sysctl machdep.tsc.frequency` ≈ 4 000 000 000 | a tavolino (G1) |
| Sospensione | **solo schermo spento** finché la grafica è quella del firmware; S3 vero solo con un driver grafico, risveglio solo dal tasto | `pmset -a sleep 0 ...` (§ 6) | E7 |

## 1. USB (Sunrise Point-H, xHCI 8086:A12F)

- **Il limite delle 15 porte.** `AppleUSBXHCI` crea al massimo 15 porte per controller. Il Sunrise Point-H ne ha 26:
  USB 2 da 1 a 16 (14 vere più le due USB-R 15 e 16 della gestione remota) e USB 3 da 17 a 26. Senza niente macOS tiene le
  prime 15, cioè **solo USB 2**: una chiavetta USB 3 in una porta blu addestra il collegamento SuperSpeed sulla porta che
  macOS non ha creato e non compare da nessuna parte, e il sistema si ferma con «Still waiting for root device» (lo
  scrivono loro in `docs/usb-port-map.md`, con l'esempio di una scheda Dell H170, probabilmente un XPS 8900).
- **`AnathemaUSBMap` + mappa del caricatore** (`9ab3f8bd`, `e955a4fe`, `64d97929`, tutti **già nella beta1**, quindi anche
  nella nostra copia). Il caricatore legge le capacità dell'xHCI (quali porte sono USB 2 e quali USB 3) e le porte ACPI
  (`_ADR`, `_UPC`, `_PLD` nel DSDT e negli SSDT) e sceglie 15 porte: (1) toglie quelle che `_UPC` dice non collegabili;
  (2) tiene quelle con un dispositivo all'avvio (la chiavetta di macOS!) e l'altra metà del loro connettore; (3) poi tutte
  le USB 3, le metà USB 2 dei connettori USB 3 non interne, le altre USB 2 esterne, per ultime le interne. Il kext
  (punteggio 100000 su ogni xHCI) fa leggere ad `AppleUSBXHCIPCI` la tabella nel device tree; nessun binario di Apple
  corretto. Righe `usb map 00:14.0: ...` sulla seriale e in `\anathema\boot.log`.
- **Da noi c'è:** il passo 70 costruisce il kext solo con `USBMAP_KEXT` o `M27_KEXT_LINUX=1`, altrimenti «USB keeps
  Apple's first 15 root ports». `costruisci-in-alpine.sh` della live e `chiavetta-intel.sh` mettono `M27_KEXT_LINUX=1`:
  **va bene così**.
- **Cosa si perde:** su una Z170 di solito 6 porte USB 3 vere (le altre USB 3 sono «non collegabili») e 8-10 USB 2 vere: la
  mappa tiene le 6 USB 3, le loro 6 metà USB 2 e 3 USB 2 sole. Se una USB 2 importante (per esempio quella interna del
  Bluetooth, o un'intestazione per il pannello frontale) resta fuori, si scrive `\anathema\usbmap.txt` sulla partizione EFI:
  `00:14.0 1-8,10,17-22` (porte da tenere, al massimo 15), oppure `8086:a12f 1-5=usb2,...,17-22=usb3`. Si spegne tutto con
  `\anathema\no-usb-map` (sconsigliato su questo chipset).
- **Patch xHCI INTx** (`106d7a7c`, `b2e8f779` nella beta1 con i punti di macOS 26; `599955e5` del 23/12, solo nel `main`, li
  ritrova nei kext di 27.3): serve solo quando **tutti** gli xHCI del PC hanno un solo vettore MSI (AMD Krackan, Ryzen AI 300):
  lì `AppleUSBXHCI` mette gli eventi sugli interrupter 1-7, che non suonano, e ogni trasferimento aspetta 2 s. L'xHCI del
  Sunrise Point-H ha MSI con 8 vettori (su Linux `lspci -vv` dice `MSI: Enable+ Count=1/8`; da confermare sul PC con
  `lspci -nnvv -d ::0c03`), quindi la patch **non scatta e non serve**. Anche un ASMedia ASM1142 (USB 3.1 su molte Z170) ha
  più vettori. Con la nostra versione la patch, se scattasse, non troverebbe i punti: per un Z170 non importa.
- **Altri controller delle Z170:** ASMedia ASM1042/ASM1042A/ASM1142 (1b21:1042/1142/1242) con 2 porte: sotto le 15, nessuna mappa, li prende
  `AppleUSBXHCIPCI` per classe. Alpine Ridge (Thunderbolt 3, 8086:15b5/15b6, su poche schede o su schede aggiuntive): l'xHCI si
  vede solo se il controller è acceso all'avvio (spesso solo con un dispositivo collegato); niente Thunderbolt.
- **Passaggio dal firmware:** il caricatore toglie i controller USB al firmware (BIOS ownership) prima di partire (`8e4d532a`,
  nella beta1). Il Sunrise Point non ha più EHCI, quindi niente instradamento delle porte.

## 2. Ethernet

| Scheda | ID | Driver | Interruttori | Note |
| --- | --- | --- | --- | --- |
| Intel I219-V (2) | 8086:15B8 | AnathemaEM, tipo `em_pch_spt` di OpenBSD em(4) | `M27_NET=1` | ULP (`em_disable_ulp_lpt_lp`), flash GbE in BAR0+0xE000, errata di trasmissione del Sunrise Point, svuotamento degli anelli prima del reset, MSI. Un tester ha segnalato «Ethernet ✅» su una Z390 con I219-V (`PROGRESS.md`, versione non detta) |
| Intel I219-LM (2) | 8086:15B7 | AnathemaEM | `M27_NET=1` | come sopra (schede «business» Q170/B150) |
| Intel I211 (seconda porta su alcune Z170) | 8086:1539 | AnathemaEM, `em_i210` | `M27_NET=1` | MSI-X |
| Killer E2400 | 1969:E0A1 | AnathemaALC (porta di alc(4) di FreeBSD) | `M27_NET=1 M27_NET_ALC=1` | MSI; 10/100/1000; mai provata su una scheda vera da loro |
| Killer E2200 / E2500 | 1969:E091 / E0B1 | AnathemaALC | come sopra | |
| Realtek RTL8111 (E/F/G/H) | 10ec:8168 | AnathemaRE (porta di re(4) di OpenBSD) | `M27_NET=1 M27_NET_RE=1` | punteggio 10000; correzione `f9d0875e` (interrupt perso: collegamento ma niente traffico) **solo nel `main`** |

- Senza `M27_NET=1` **nessuna rete** (i dext di DriverKit non partono sotto Anathema, E3). Oggi la live non lo mette mai
  nella chiavetta di base; `chiavetta-intel.sh` lo mette con `HML_RETE=1` (bottone «aggiungi anche la rete» della guida,
  solo per le schede in `ETHERNET_EM`, dove la 15B8 c'è). Per Killer e Realtek non c'è niente nei nostri script.
- **DMA sotto i 4 GB** (`afc559eb`, solo nel `main`): in 27.3 una richiesta di una pagina «sotto i 4 GB» può finire ovunque.
  Con 16 GB di memoria conta per le schede che non arrivano sopra i 4 GB. AnathemaRE scrive anche la parte alta degli
  indirizzi dei suoi anelli (re(4) usa il DMA a 64 bit sulle PCIe) e AnathemaHDA pure (CORBUBASE/RIRBUBASE): sul nostro PC il
  rischio è piccolo. Da tenere a mente se la Realtek o la Killer partono e poi non passano traffico.
- **Comune su Z170:** ASUS (I219-V), ASRock (I219-V, a volte I211 o Killer), MSI Gaming (Killer E2400), Gigabyte (I219-V, Killer
  E2400 sulle Gaming, Realtek sulle più economiche). L'ID vero lo dà `lspci -nn`.

## 3. Audio

- **AnathemaHDA** (`M27_HDA=1`) è scelto per classe (0403), quindi anche per il controller audio della RX 580 (1002:AAF0), ma
  all'avvio salta subito le funzioni audio delle schede AMD e NVIDIA senza toccarle («skipping GPU audio function 1002:aaf0»,
  già nella beta1) e sul chipset (8086:A170) usa **il primo codec con uscite analogiche**: prende il Realtek e lascia il codec
  HDMI della HD 530 (8086:2809), se la grafica integrata è accesa. Fa uscite di linea, cuffie che prendono il posto delle casse quando si infilano, microfoni, ingresso di
  linea, 5.1, S/PDIF (ottico/coassiale), da 44,1 a 192 kHz. Niente HDMI, niente sospensione. I programmi registrano
  silenzio (è `tccd`, non il driver). Prove loro: un modello QEMU dell'ALC1220; un tester ha segnalato «Sound ✅» su una Z390 (codec non detto, su quella scheda è un ALC1220).
- **ALC1150 (0x10ec0900) e ALC1220 (0x10ec1220/0x10ec1168):** sono nella tabella di `eapdToVerb()` (coefficiente 7, bit 1:
  se il BIOS lo lascia acceso, l'amplificatore non ascolta il comando e la presa resta muta; il driver lo spegne). Bene.
- **ALC892 (0x10ec0892), ALC887/ALC897:** Linux (`alc_fill_eapd_coef` in `sound/hda/codecs/realtek/realtek.c`) azzera il
  **bit 5** del coefficiente 7 di ALC892 e ALC897; AnathemaHDA no. Se le casse restano mute mentre il driver dice che tutto è
  acceso, la correzione è una riga in più nella tabella di `eapdToVerb()` (coefficiente 7, maschera 0x0020 per 0x10ec0892 e
  0x10ec0897), come la proposta di G3 per l'ALC225. Da fare solo dopo averlo visto sul PC.
- **Uscita audio della RX 580 in HDMI/DP:** non con AnathemaHDA. È la strada di A22/A25 (IOAudioHDA 2.0.0 corretto, che
  aspetta la grafica occupata dal suo driver): per AMD serve prima che un driver AMD accenda l'uscita (A31-A33), poi la
  stessa correzione di IOAudioHDA verso il controller 1002:AAF0. AnathemaHDA quel controller lo lascia libero, quindi i due non si
  danno fastidio.

## 4. Dischi

- **SATA AHCI 8086:A102:** `AppleIntelPchSeriesAHCI` di Apple (IONameMatch `pci8086,a102`, punteggio 2000), lo stesso degli
  iMac con chipset serie 100. In modo RAID (8086:2822, Intel RST) la chiavetta ha un `AppleAHCI` che prende anche quello, ma
  con RST i dischi NVMe spariscono dietro il «remapping»: **nel BIOS mettere SATA in AHCI**.
- **NVMe:** `IONVMeFamily` di Apple. Sulle Z170 lo slot M.2 sta dietro una porta PCIe del chipset (00:1b.x o 00:1d.0): dietro le
  porte macOS 27 vede i dispositivi sui PC veri (§ 3.3c, E8 e A14). Nel mondo Hackintosh alcuni modelli (Samsung PM981/PM991,
  Micron 2200S) davano problemi con il driver di Apple: da verificare se valgono ancora in 27, nessuna prova nostra.

## 5. Processore e orologio

- **Modello noto:** il caricatore riconosce lo Skylake 0x5E come Intel conosciuto e applica solo le correzioni MSR/xcpm di
  `xpatch-amd` (§ 3.3, E7). La tabella `compat.json` di Anathema dice «supported» per 6/94.
- **XCPM spento** (`machdep.xcpm.mode` 0): niente gestione della frequenza da macOS. Il 6700K resta alla frequenza in cui lo
  lascia il BIOS (di solito il massimo senza turbo, 4,0 GHz, o il turbo se il BIOS ha «Boot performance mode: Turbo»), senza
  scendere quando è fermo: va bene su un fisso, consuma e scalda un po' di più. Non togliere `xpatch-amd` (E7).
- **`cpus=1`:** sì, con la nostra chiavetta macOS usa **un solo processore logico su 8** (4 core, 8 thread). Il passo 70
  mette `cpus=1` in tutte le versioni, anche nel `main` (`M27_CPUS=0` lo toglie); solo il loro installer grafico lo toglie
  dalla 0.1.0 (`22ba390a`, «start every CPU»). Su fissi Intel veri hanno visto il desktop con tutti i core: Dell OptiPlex 9020
  (i5-4570, 4 core) e Dell XPS 8700 (i7-4790K) «senza `cpus=1`». Il blocco «IPI timeout» con più processori è delle macchine
  virtuali (lo hanno corretto nel caricatore del `main`).
- **Prova sicura sul PC vero, senza ricostruire niente:** il caricatore della beta1 ha già `\anathema\xargs-try.txt` (una sola
  partenza con quegli argomenti, poi lo rinomina in `xargs-tried.txt`, `e4a15144`). Sulla partizione EFI: copiare la riga di
  `\anathema\xargs.txt`, togliere ` cpus=1` e salvarla come `\anathema\xargs-try.txt`. Se macOS arriva alla scrivania,
  `sysctl hw.activecpu` deve dire 8; se si blocca, si spegne e la volta dopo riparte da solo con `cpus=1`. Se va, si toglie
  `cpus=1` anche da `xargs.txt`.
- **TSC (G1):** con `cpus=1` il panic per tempo non monotono non può succedere. Con tutti i processori: i Skylake fissi hanno
  `tsc_adjust` e il firmware di solito allinea i contatori; la correzione all'avvio (`7d2d31f9`) è solo nel `main`: se dopo
  `xargs-try.txt` compare «Unsynchronized TSC» o «Non-monotonic time», resta `cpus=1`. La velocità del TSC è misurata con
  l'attesa del firmware (su un AMI Aptio di solito precisa): controllo `sysctl machdep.tsc.frequency` (deve essere circa
  4 000 000 000 per il 6700K) e l'ora dopo un'ora contro un orologio.

## 6. Sospensione e risveglio

- AnathemaACPIPlatform fa l'S3 vero (salva la memoria del firmware sotto il kernel, `_PTS`, S3, `_WAK`) e una Z170 ha `_S3`.
  Ma (E7): con lo schermo del firmware (nessun driver grafico: RX 580 senza driver AMD) IONDRV blocca la sospensione
  («System sleep preventers: .Display_boot») e `pmset sleepnow` spegne solo lo schermo. Con un driver grafico vero (Intel HD
  530 di Tahoe, o AMD quando A31-A33 ci arrivano) l'S3 potrebbe partire, ma: risveglio **solo dal tasto di accensione** o dalla
  sveglia RTC (non da tastiera USB né dalla rete), nessun driver di rete o audio sa fare la sospensione nella nostra versione,
  e la scheda video va riaccesa dal suo driver. **Consiglio:** `sudo pmset -a sleep 0 hibernatemode 0 standby 0 autopoweroff 0
  powernap 0`, lo schermo può spegnersi da solo; spegnere il PC invece di sospenderlo.

## 7. Prova in QEMU (`prova-desktop-a34`)

QEMU di Anthem (`destinal/anthem-qemu` `caafa7ff`, lo stesso di E3) vestito da scheda Z170: xHCI con 16 porte USB 2 e poi 10
USB 3 (`qemu-xhci,p2=16,p3=10,usb2-first=on`: nel QEMU di Anthem il massimo delle USB 2 è 16, come nel Sunrise Point; in quello normale 15), il
disco di macOS su una porta USB 3 (la 17), tastiera e mouse sulle USB 2 3 e 4, una chiavetta di dati sulla USB 3 26; I219-V
15B8 sul bus 0, Killer E2400 (modello ar8171 con `device-id=0xe0a1`) e RTL8111H (`rtl8168,hwrev=0x541`) dietro porte PCIe;
HDA 8086:A170 con il codec ALC1220 di Anthem vestito da ALC1150 (`vendor-id=0x10ec0900,coef7=0x2,strict-reset=on`: tutto
muto finché il driver non accende davvero il percorso, e il coefficiente 7 preso come su certe schede); NVMe dietro una porta
PCIe; un disco SATA sull'AHCI di q35. Chiavetta con `M27_NET=1 M27_NET_ALC=1 M27_NET_RE=1 M27_HDA=1`. Un servizio di launchd
(`desktop.py`) scrive cosa vede macOS; a metà la macchina di GitHub «infila» le cuffie (`qom-set codec jack-headphone true`).
Processore EPYC simulato come nelle altre prove (uno Skylake simulato si ferma, A1).

### 7.1 Run `51584180288`: riuscita (mappa 22 minuti + controllo senza mappa 7 minuti)

Copia `50842167900` (beta1), chiavetta con `M27_NET=1 M27_NET_ALC=1 M27_NET_RE=1 M27_HDA=1` (collezione 12 MB, 73 kext, aperti
solo i 3 simboli AMFI di sempre), processore EPYC simulato, 8 GB.

**USB, con la mappa (come il PC vero):**

- caricatore: `xhci 00:07.0: 16 msi vector(s)` (quindi niente patch INTx), `usb map 00:07.0: MaxPorts 26, protocols [usb2 1+16,
  usb3 17+10]`, `ports in use: 3-4,17,26`, nessun nodo ACPI (QEMU non ne ha), tolte le USB 2 dalla 16 alla 6 («USB2 only»),
  `keeping 15 of 26 ports: 1-5,17-26`;
- macOS: `AnathemaUSBMap: 00:07.0: 15 root ports from the loader's map`; porte 1-5 e 17-26 create, quelle sopra la 15 con
  `usb-port-location` 6-15; **il disco di macOS sulla porta USB 3 numero 17** (`Got boot device = .../port@17@07600000/QEMU USB
  HARDDRIVE`, velocità SuperSpeed), la chiavetta di dati sulla 26, tastiera e mouse sulle 3 e 4. Avvio fino alla scrivania.

**USB, controllo con `\anathema\no-usb-map`:** `usb map: skipped, \anathema\no-usb-map exists`; macOS: `AppleUSBXHCI::createPorts:
ports limit reached. Not creating the remaining 11 ports`, solo 15 porte `AppleUSB20XHCIPort` (tutte USB 2), la tastiera c'è, il
disco sulla 17 no: **«Still waiting for root device» per 7 minuti**, nessuna rete, nessun suono. È quello che succederebbe sul
PC vero senza la mappa con macOS su una chiavetta USB 3 in una porta blu.

**Rete, tutte e tre insieme:**

| Scheda finta | Driver e righe del kernel | macOS | Traffico |
| --- | --- | --- | --- |
| I219-V 8086:15B8 (bus 0) | `AnathemaEM: I219-V (8086:15b8 rev 16), mac 31 phy 11 (id 0x015400a0), platform flash, ... MSI`; `link up, 1000 Mbit/s full duplex` | en0 «I219-V», DHCP 10.0.11.15, ping 0 % persi, 16 MiB dal server della macchina in 1,1 s con sha256 giusto, github.com e example.com 200 | 38 168 pacchetti, 0 errori |
| Killer E2400 1969:E0A1 (dietro porta PCIe) | `AnathemaALC: Killer E2400 Gigabit Ethernet (1969:e0a1 rev 0x10), ... MSI`; `link up, 1000 Mbit/s full duplex, flow control` | en1 «Killer E2400 Gigabit Ethernet», DHCP, ping, 16 MiB in 1,25 s giusti, web 200 | 37 361 pacchetti, 0 errori |
| RTL8111H 10ec:8168 (dietro porta PCIe) | `AnathemaRE: RTL8168H/8111H (10ec:8168), PCIe, MSI`, `PHY RTL8251`; `link up, 1000 Mbit/s full duplex, master` | en2 «RTL8168H/8111H», DHCP, ping, 16 MiB in 1,4 s giusti, web 200 | 37 367 pacchetti, 0 errori |

Secondo giro dopo l'audio e la prova dei dischi: tutto uguale. Nessun «interrupt perso» di AnathemaRE in 22 minuti (la correzione
`f9d0875e` non c'è nella beta1: il problema non si è visto qui).

**Audio (ALC1150 finto, tutto muto finché il driver non accende il percorso):**

- `AnathemaHDA: controller 8086:a170 gcap 4401 codecs 0001`, `codec 0: Realtek ALC1150 (10ec0900, ...)`, **`coefficient 7 was
  0002: EAPD given back to the pins`**, tre uscite di linea (verde, arancio, nera), cuffie 0x1b, microfono dietro, ingresso di
  linea, microfono davanti, S/PDIF: `ready: 3 line outs, 1 headphones, 3 inputs, S/PDIF`;
- Core Audio: «Built-in Output» (Line Out, predefinita), «Microphone (rear)», «Line In», «Microphone (front)», «S/PDIF Output»;
- `afplay` del tono di 1000 Hz: **arrivato all'uscita di linea** (3 s a 1000 Hz, livello -19,5 dB: è il volume di partenza di
  macOS, il codec dice «dac 0x02 ... -19.50 dB»); poi la macchina infila le cuffie: `AnathemaHDA: headphones in: the headphones
  play`, il codec dice «line-out: silent, its output amp is muted; headphone: dac 0x05 ... -19.50 dB», e il tono di 440 Hz arriva
  **solo alle cuffie**. `0 FIFO or descriptor errors`. Il cambio casse/cuffie del pannello frontale funziona.

**Dischi:**

- NVMe dietro porta PCIe: `IONVMeController ... MSI-X configured`, `Successfully initialized NVMe drive` (due «AppleNVMe Assert
  failed» senza conseguenze, come in E8); `diskutil eraseDisk APFS` riuscito, 256 MiB scritti (69 MB/s nella macchina virtuale),
  smontati, rimontati e riletti **uguali**. macOS lo segna «External» perché la porta PCIe finta dichiara l'hot-plug; sul PC vero
  lo slot M.2 di solito non lo dichiara.
- SATA sull'AHCI di q35 (8086:2922, driver generico `AppleAHCI`; sul PC vero l'8086:A102 va a `AppleIntelPchSeriesAHCI`):
  «Internal», APFS creato, 256 MiB scritti e riletti **uguali**.
- USB: la chiavetta di dati sulla porta 26 vista (1,1 GB), il disco di sistema sulla 17.

**Processore e energia:** `hw.activecpu: 1` (`cpus=1`), `machdep.xcpm.mode: 0`, `kern.hibernatemode: 0`; `pmset`: «System sleep
preventers: .Display_boot» (lo schermo del firmware blocca l'S3, come in E7); il caricatore vede «firmware has _S3». Il TSC e le
correzioni MSR qui sono quelli di un processore AMD (EPYC simulato), non dicono niente sullo Skylake vero.

Cade solo `mds` (noto). Nessun panic.

### 7.2 Run `51594129420`: riuscita (I219 con il PHY in ULP, codec vestito da ALC892, solo mappa, 18 minuti)

Stessa chiavetta, `i219,device-id=0x15b8,ulp=on` (il PHY parte in Ultra Low Power, come dopo uno spegnimento con ULP armato; il
modello ha la ME che risponde alla richiesta di uscita) e `hda-alc1220,vendor-id=0x10ec0892,strict-reset=on`.

- **I219 in ULP:** `AnathemaEM: I219-V (8086:15b8 rev 16), mac 31 phy 11 ...`, `link up, 1000 Mbit/s full duplex`; en0 con DHCP,
  ping, 16 MiB con sha256 giusto e web, due giri. Quindi `em_disable_ulp_lpt_lp` (con la ME) fa il suo lavoro.
- Killer E2400 e RTL8111H come nella prima run; mappa USB e avvio dalla porta 17 uguali; NVMe e SATA scritti e riletti uguali.
- **ALC892:** `AnathemaHDA: codec 0: Realtek ALC892 (10ec0892, ...)` (niente riga del coefficiente 7: l'ALC892 non è nella tabella),
  stesse uscite e ingressi, il tono di 1000 Hz all'uscita di linea al livello giusto. Il modello non simula il bit 5 del
  coefficiente 7 di Linux: il rischio del § 3 resta da vedere sul PC.
- Le cuffie questa volta sono state infilate **dopo** il secondo tono (la macchina di GitHub legge la seriale ogni 20 s e il
  servizio è stato più veloce), quindi anche il 440 Hz è uscito dalla linea; il cambio casse/cuffie è provato nella prima run.
- Cade solo `mds` (noto). Nessun panic.

### 7.3 Cosa queste prove non dicono

- Il processore è un EPYC simulato con `cpus=1`: niente su Skylake, XCPM, TSC e più processori.
- I modelli di Anthem sono scritti seguendo i driver di Linux e OpenBSD (le stesse fonti dei driver di Anathema): una scheda vera
  può comportarsi diversamente (firmware della Killer, revisione del chip Realtek, NVM della I219). Il codec non simula il
  coefficiente dell'ALC892.
- L'xHCI è quello di QEMU (1b36:000d, 16 vettori), non l'8086:A12F, e non ci sono porte ACPI (`_UPC`/`_PLD`): sul PC vero la scelta
  delle 15 porte usa le tabelle della scheda madre.
- Lo SATA è l'AHCI di q35 con il driver generico, non `AppleIntelPchSeriesAHCI`.

## 8. Da leggere sul PC vero

Dalla live, shell di root (F9), cavo di rete collegato, una seconda chiavetta FAT32/exFAT inserita:

    curl -fsSL https://raw.githubusercontent.com/secur-hub/HackMate-Live/prova/a34/tools/ricerca-desktop/a34/raccogli-desktop.sh | sh

Sola lettura, 1-2 minuti; l'archivio `desktop-dati-DATA-ORA.tar.gz` **non va pubblicato** (ha le tabelle ACPI, che servono per
le porte USB; senza MSDM/SLIC né DMI.bin). Alla fine stampa un riassunto senza numeri di serie da copiare in chat. A mano:

1. `dmidecode -s baseboard-manufacturer`, `dmidecode -s baseboard-product-name`, `dmidecode -s bios-version`: il modello della
   scheda madre (Z170 o H170, quale marca).
2. `lspci -nn`: xHCI (8086:a12f; altri: ASMedia 1b21:1042/1142/1242, Alpine Ridge 8086:15b5/15b6), rete (8086:15b8/15b7, 1969:e0a1,
   10ec:8168, 8086:1539), audio (8086:a170 e 1002:aaf0 della RX 580), SATA (8086:a102 = AHCI, 8086:2822 = RAID), NVMe (classe
   0108).
3. `lspci -nnvv -d ::0c03 | grep -E 'MSI|^0'`: quanti vettori MSI ha ogni xHCI (atteso `Count=1/8`: la patch INTx non serve).
4. `lsusb` e `lsusb -t`; `cat /sys/bus/usb/devices/usb*/maxchild` (atteso 16 sulla radice a 480M e 10 su quella a 5000M);
   collegare una chiavetta a ogni porta del retro e del frontale e annotare il numero di porta in `lsusb -t` (serve per
   `\anathema\usbmap.txt` se una porta che interessa resta fuori).
5. `cat /proc/asound/card*/codec#*` (codec intero: «Codec: Realtek ALC...» e «Vendor Id»); poi
   `sh tools/ricerca-anathema-nuovo/g3/prova-codec.sh codec.txt /percorso/anathema 8083935` (G3) per vedere cosa sceglierà
   AnathemaHDA.
6. `lsblk -d -o NAME,MODEL,TRAN,SIZE` e `cat /sys/class/nvme/nvme*/model`: modello dell'NVMe.
7. `grep -m1 flags /proc/cpuinfo | tr ' ' '\n' | grep -E 'constant_tsc|nonstop_tsc|tsc_adjust|hwp'`;
   `dmesg | grep -i -E 'tsc|clocksource'`; `cat /sys/power/mem_sleep` (atteso `s2idle [deep]`).
8. Nel BIOS: SATA in AHCI, niente RST remapping; «Boot performance mode»; la grafica integrata accesa o spenta (con la RX 580
   come primaria, l'HD 530 serve solo se si vogliono i driver Intel di Tahoe).

Poi sotto macOS 27 (chiavetta con `M27_NET=1`, `M27_HDA=1` e, se serve, `M27_NET_ALC=1` o `M27_NET_RE=1`):
`\anathema\boot.log` (righe `usb map`), `ioreg -p IOUSB -l -w0 | grep -E 'USB Product Name|locationID'`, `ifconfig en0`, `ping -c3 1.1.1.1`,
`system_profiler SPAudioDataType`, `afplay` su un suono, `diskutil list`, `sysctl hw.activecpu machdep.tsc.frequency machdep.xcpm.mode`, `pmset -g`.

## 9. Proposte (non fatte: la live è di C, il motore di B/F)

1. **C, `costruisci-in-alpine.sh` / `hmlanathema.py`:** dare la rete anche senza i driver Intel. Dall'`lspci` di `hwprobe`:
   8086 in `ETHERNET_EM` → `M27_NET=1`; 1969:e091/e0a1/e0b1 e 1969:1091/10a1 → in più `M27_NET_ALC=1`; 10ec:8168/8161/8136 → in più
   `M27_NET_RE=1`; un controller HDA con codec analogico → `M27_HDA=1`. Oggi un PC fisso con la sola chiavetta di base non ha né
   rete né audio.
2. **C, `hwprobe`:** liste `ETHERNET_ALC` e `ETHERNET_RE` accanto a `ETHERNET_EM`; nel rapporto il numero di porte di ogni xHCI
   (`maxchild`) e «più di 15 porte: macOS ne terrà 15 (mappa di Anathema)»; i vettori MSI degli xHCI.
3. **C, guida:** per i fissi: «metti macOS su una porta USB 3 del retro o installalo su SATA/NVMe; tastiera e mouse sulle porte
   del retro»; «SATA in AHCI»; «la sospensione spegne solo lo schermo»; il trucco di `xargs-try.txt` per provare tutti i
   processori.
4. **B/F o autori di Anathema:** in `eapdToVerb()` di AnathemaHDA una tabella {codec, bit}: aggiungere 0x10ec0892/0x10ec0897
   con il bit 5 del coefficiente 7 (oltre allo 0x10ec0225 di G3). Solo dopo averlo visto muto sul PC.
5. **B, quando si sposta `ANATHEMA_REV`:** il `main` porta per questo PC la correzione di AnathemaRE (`f9d0875e`), il DMA sotto i
   4 GB (`afc559eb`) e la correzione del TSC per più processori (`7d2d31f9`, `ab61f5b9`); la patch xHCI `599955e5` qui non
   serve.

## 10. File

- `prova-desktop-a34.yml` (in `.github/workflows/`, anche su `main` solo per poterlo lanciare): la prova del § 7.
- `chiavetta-a34.sh`: passo 70 con gli interruttori di un PC fisso (copia di `chiavetta-e3.sh`).
- `desktop.py`: servizio di launchd nel disco, lettura della seriale e dei WAV.
- `raccogli-desktop.sh`: raccolta dalla live sul PC vero (sola lettura).
