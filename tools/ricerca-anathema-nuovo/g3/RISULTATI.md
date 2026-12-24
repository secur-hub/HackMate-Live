# G3: audio, Wi-Fi ed Ethernet nell'Anathema nuovo (24/12)

Lavoro fatto a tavolino sul repository di Anathema (licenza MIT, `LICENSE` del loro repo), confrontando il nostro
`installer-v0.1.0` (`8083935`) con `installer-v0.1.1` (`791efbf`), `installer-v0.1.2` (`a8b20fb`) e il loro `main`
(`d7a1104`). Nessuna run di GitHub. Una sola prova in locale: il loro programma di prova dell'audio (`test/run.sh`) con
codec di esempio, su Linux, senza macOS.

**In breve:**

- **Tra 0.1.0 e 0.1.2 non cambia niente** in audio, Wi-Fi ed Ethernet, e nemmeno in `70-stick-portable.sh`. Tutte le novità
  di questo filone sono **solo nel loro `main`**.
- **AnathemaHDA, `bf5fa5f6`:** cambia solo i **nomi** che vede macOS (gli altoparlanti di un portatile diventano «Internal
  Speakers», il microfono della presa laterale diventa «Microphone» invece di «Microphone (rear)»). **Il rischio degli
  altoparlanti muti dell'ALC225 resta tutto:** nemmeno `main` tocca il coefficiente 0x10 dell'ALC225. Sospensione e HDMI
  restano «non fatto». La parte del codec (`azalia/`) è identica dalla beta1 a `main`.
- **La loro prova a tavolino del codec funziona anche da noi**, ma non come la scrivono: con gcc non compila, e con clang
  vuole le librerie dei sanitizer. Ho scritto `prova-codec.sh` (in questa cartella) che la fa girare con il solo clang e
  separa i codec del file di `raccogli.sh`. **Il file di `raccogli.sh` così com'è non va bene per il loro programma**: ha
  più codec uno dopo l'altro (analogico e HDMI) e il programma li mescola (`init -1`).
- **AnathemaWiFi:** la lista delle schede è **uguale** dalla 0.1.0 a `main`. **La Intel 8265 (8086:24FD) non c'è**, né la
  serie 7000/8000. Novità solo per le schede che c'erano già: prima AX201 vera collegata, sospensione. **E1 resta con
  itlwm.**
- **Ethernet:** AnathemaEM (quello che usiamo, I219 del NUC8 compresa) e AnathemaGbE **non cambiano**. AnathemaRGE (Realtek
  2,5 Gbit) c'era già nella 0.1.0 a richiesta; in `main` è **acceso di base** con `M27_NET=1`, prende anche la Killer E3000
  (10ec:3000) e **scarica il microcode da internet mentre si costruisce la chiavetta**.

## 1. AnathemaHDA

### 1.1 Cosa cambia e in che versione

| Commit | Cosa | 0.1.1 | 0.1.2 | main |
| --- | --- | --- | --- | --- |
| `afc559eb` | memoria DMA presa sotto i 4 GB una pagina alla volta e controllata (prima un'unica richiesta con maschera); se finisce sopra, il driver lo scrive e rinuncia | no | no | sì |
| `c09019c3` | il passo 70 copia `kext/shared` (serve dopo `afc559eb`, se no AnathemaHDA non si compila) | no | no | sì |
| `bf5fa5f6` | nomi da portatile (vedi sotto) | no | no | sì |
| `a9a92f83`, `d2337312`, `41f00628` | `test/run.sh` con i sanitizer di clang | no | no | sì |
| `217b45a5` | `tools/m27/r273/diag/zenbook-audio/`: una prova ripetibile di altoparlanti e microfono (toni sintetici, controllo della registrazione) per un portatile ASUS | no | no | sì |

Verificato con `git log 8083935..a8b20fb -- tools/m27/kext/AnathemaHDA` (vuoto) e `git merge-base --is-ancestor`.

**`bf5fa5f6` nel dettaglio** (`AnathemaHDA.cpp`, `setUpRouting`, `jacksChanged`, `sourceCode`, `sourceName`; funzione nuova
`onlySpeakers()`):

- se tutte le uscite principali sono di tipo «Speaker» (un portatile), l'uscita si chiama «Internal Speakers» e il
  selettore di IOAudio dice «altoparlante interno», invece di «Line Out»;
- un ingresso microfono è «Microphone (rear)» solo se la configurazione del pin dice davvero posteriore (posizione 0x1); se
  dice frontale (0x2) è «Microphone (front)», altrimenti (sinistra 0x3, destra 0x4, nessuna) è «Microphone». Prima ogni
  microfono non frontale era «posteriore».

**Non cambia il percorso del suono:** i pin degli altoparlanti c'erano già fra le uscite principali (`mainPins`, compresi
`codec.speaker` e `codec.speaker2`). Per il Latitude è una correzione di nomi nelle Impostazioni, utile ma non decisiva.

### 1.2 Confronto con E4 (ALC225 del Latitude)

| Rischio di E4 | Stato in `main` `d7a1104` |
| --- | --- |
| Altoparlanti muti: Linux mette a 0 il bit 9 del coefficiente 0x10 (e cambia 0x67 e 0x36) | **ancora aperto.** `eapdToVerb()` (`AnathemaHDA.cpp`, righe 311-333 circa) tocca solo il coefficiente 7 di 0x10ec0899, 0x10ec0900, 0x10ec0b00, 0x10ec1168, 0x10ec1220. In `azalia_codec.c` l'ALC225 ha solo il nome («Realtek ALC225»), **nessuna correzione** (i quirk di azalia sono per Apple, Lenovo, Acer; per Dell c'è solo il nome dell'ALC3204) |
| Microfono della presa combinata | **ancora aperto.** azalia vede solo i pin che il BIOS dichiara; se il pin 0x19 è «non collegato» (0x411111f0, il caso che Linux corregge con `ALC225_FIXUP_DELL1_MIC_NO_PRESENCE`) non c'è nessun microfono esterno. Se il BIOS lo dichiara, ora si chiama «Microphone» o «Microphone (front)». La commutazione cuffie/cuffie con microfono dei Dell (modo «headset» con i coefficienti) non c'è |
| Microfono interno digitale (pin 0x12) | va: azalia lo prende come `codec.mic` e AnathemaHDA lo chiama «Internal Microphone» (nella prova sotto) |
| Sospensione | **non fatto** (README di AnathemaHDA in `main`: «Not done: sleep/wake») |
| HDMI/DP | **non fatto** («needs a graphics driver to power the display codec»); prende solo il primo codec analogico. A25 e IOAudioHDA restano la strada |
| I programmi registrano silenzio | non toccato qui (è `tccd`, non il driver) |

### 1.3 La loro prova a tavolino: come funziona

`tools/m27/kext/AnathemaHDA/test/run.sh` compila `test/codec_dump.c` insieme ad `azalia/azalia_codec.c` e
`azalia/azalia_widget.c` per il computer su cui gira. `codec_dump.c` legge un file come `/proc/asound/card0/codec#0` di
Linux (righe `Vendor Id`, `Node 0x..`, `wcaps`, `Amp-In/Out caps`, `rates`, `bits`, `Pincap`, `Pin Default`, `Connection`)
e risponde ai comandi del codec al posto dell'hardware. Poi stampa cosa sceglie azalia: uscite con il loro DAC (`out PIN
dac DAC`), ingressi con l'ADC (`in PIN adc ADC`), gruppi di DAC e ADC, cuffie (`fhp`), altoparlante e microfono interno
(`speaker`, `mic`, **in decimale**: 20 = 0x14, 18 = 0x12), il gruppo del volume, e lo stato di ogni widget dopo
l'inizializzazione (`ctl` = pin acceso, `sel` = ingresso scelto, `eapd` = amplificatore). Senza argomenti controlla l'ALC1220
del loro esempio.

Limiti da sapere:

- prova **solo azalia**, non `AnathemaHDA.cpp`: i nomi di `bf5fa5f6`, `eapdToVerb()` e il controller non entrano. I nomi si
  ricavano a mano: altoparlante interno se le uscite sono solo «Speaker», microfono interno = `mic`;
- legge **un codec solo**: con il file di `raccogli.sh` (`sys/audio-codec.txt`, tutti i codec in fila con righe
  `== /proc/...`) i nodi del codec HDMI si sovrappongono a quelli dell'ALC225 e l'avvio fallisce (`init -1: (null)`, provato);
- il sottosistema è fisso nel programma (0x87241043, ASUS): per l'ALC225 non cambia niente perché azalia non ha correzioni
  per sottosistema su quel codec;
- i coefficienti (0x10, 0x36, 0x67) non sono nel file di `/proc` e il programma non li simula: **il rischio degli
  altoparlanti muti non si vede a tavolino**, solo sul PC;
- `run.sh` in `main` vuole clang con i sanitizer (`libclang_rt.asan`); con gcc si ferma su `azalia_codec.c`
  («case label does not reduce to an integer constant»). In questo contenitore: gcc fallisce, clang senza compiler-rt
  fallisce al collegamento, clang senza sanitizer funziona.

### 1.4 Prova fatta qui

`prova-codec.sh` (questa cartella): estrae `tools/m27/kext/AnathemaHDA` dalla revisione voluta con `git archive` (il clone non
si tocca), compila con clang senza sanitizer, divide il file per codec, salta quelli Intel (HDMI) e fa girare il programma
di Anathema su ognuno.

- ALC1220 del loro esempio: stesse righe che `run.sh` controlla (`out 14 dac 02`, `fhp 1b dac 05`, `volume group: 02 05 14 1b`...).
- Un ALC225 **sintetico** (fatto da me, non è il Latitude: pin come quelli che Linux descrive per i Dell, altoparlante 0x14
  0x90170110, cuffie 0x21 0x02211020, microfono digitale 0x12 0xb7a60130), più un codec HDMI finto nello stesso file:
  - pin 0x19 non dichiarato: `out 21 dac 02 hp`, `in 12 adc 08 mic`, `speaker 20 mic 18`, altoparlante 0x14 su DAC 0x03
    (mixer 0x0d), cuffie su DAC 0x02, EAPD acceso su 0x14 e 0x21. **Nessun microfono esterno**;
  - pin 0x19 dichiarato microfono a destra (0x04a11030): in più `in 19 adc 08 mic2` e il rilevamento sul pin 19.
    Con `bf5fa5f6` si chiamerebbe «Microphone», prima «Microphone (rear)»;
  - stesso risultato con le revisioni `9a5310c`, `8083935`, `a8b20fb` e `d7a1104` (azalia non è cambiato).

### 1.5 Comandi esatti quando arriverà il codec del Latitude

`raccogli.sh` di E prende già il codec (`sys/audio-codec.txt` nell'archivio `latitude-dati-DATA-ORA.tar.gz`; la mascheratura
dei MAC non tocca le righe del codec). Su qualunque Linux con clang e git (anche la live: `costruisci-in-alpine.sh`
installa già `clang`):

```sh
git clone https://github.com/summythq/anathema /tmp/anathema        # o un clone che c'è già
git clone https://github.com/secur-hub/HackMate-Live /tmp/hml
tar -xzf latitude-dati-*.tar.gz
sh /tmp/hml/tools/ricerca-anathema-nuovo/g3/prova-codec.sh latitude-dati-*/sys/audio-codec.txt /tmp/anathema d7a1104
# per la versione che usiamo oggi basta cambiare l'ultimo argomento: 8083935
```

Se si ha solo il file grezzo di un codec (`cat /proc/asound/card0/codec#0 > codec.txt`), lo stesso comando con `codec.txt`.
Con un clone di Anathema e clang con compiler-rt si può usare anche il loro: `bash tools/m27/kext/AnathemaHDA/test/run.sh
codec.txt` (`CC=clang`), ma **solo con un codec per file**.

Cosa guardare: `Vendor Id: 0x10ec0225`; un `out` o `speaker` sul pin 0x14 (o 0x1b) con un DAC; `fhp 21` con il suo DAC;
`mic 18` (pin 0x12); se c'è una riga `in 19`, il microfono della presa è dichiarato dal BIOS. Se manca `in 19`, sotto macOS
il microfono delle cuffie non ci sarà.

### 1.6 Proposte

- **B (patch per versione) o agli autori:** estendere `eapdToVerb()` con una tabella {codec, coefficiente, bit} e aggiungere
  0x10ec0225 con coefficiente 0x10, bit 9 (maschera 0x0200), con la stessa sequenza che usa già (indice, lettura, indice di
  nuovo, scrittura). Codice nostro, una decina di righe; il fatto viene da Linux (`alc_fill_eapd_coef`), come scrivono loro
  per il coefficiente 7. **Da fare solo se sul PC gli altoparlanti restano muti mentre le cuffie suonano**, con le righe
  `AnathemaHDA:` del registro come prova. Non c'è in nessuna delle loro versioni, quindi va con ogni `ANATHEMA_REV`.
- **`hwprobe` (sessione C):** salvare ogni codec in un file a parte (`audio/cardN-codecM.txt`, come già proposto da E4), così
  `prova-codec.sh` o il loro `run.sh` lo leggono subito. Il file unico di `raccogli.sh` va bene con `prova-codec.sh`.
- **`chiavetta-intel.sh` e `costruisci-in-alpine.sh`:** un interruttore `HML_AUDIO=1` → `export M27_HDA=1` (come `HML_RETE`),
  per il Latitude. Va bene per 0.1.0, 0.1.2 e `main` (stessa variabile). In `main` ricordarsi che il passo 70 deve copiare
  `kext/shared` (`c09019c3`, già nel loro script: nessuna modifica da noi).
- **Guida:** in macOS l'uscita del portatile si chiamerà «Line Out» con 0.1.0/0.1.2 e «Internal Speakers» solo con `main`:
  se la guida o le istruzioni citano il nome, scrivere tutti e due.
- **Per la prova sul PC:** la cartella `diag/zenbook-audio` di `main` è un buon modello per una prova ripetibile (toni
  sintetici sinistra/destra, registrazione con controllo numerico); si può copiare l'idea, non serve il loro codice.

## 2. AnathemaWiFi

### 2.1 Schede supportate (uguali in 0.1.0, 0.1.2 e `main`)

`tools/m27/kext/AnathemaWiFi/src/iwl/iwl_devices.c` e `Info.plist` (`IOPCIMatch`, punteggio 1000) **non cambiano** fra
`8083935` e `d7a1104` (`git diff --stat` vuoto). Elenco (tutti 8086:):

| Famiglia | ID | Firmware (linux-firmware, scaricato durante la costruzione) |
| --- | --- | --- |
| AX200 | 2723 | `iwlwifi-cc-a0-77.ucode` |
| AX201/AX101 integrati (Comet, Ice, Jasper, Tiger Lake) | 02f0, 06f0, 34f0, 3df0, 4df0, 43f0, a0f0 | serie 22000 / `so-a0-hr-b0-77` |
| AX210 | 2725 | `iwlwifi-ty-a0-gf-a0-77.ucode` + `.pnvm` |
| AX211/AX201/AX203/AX101 integrati dalla 12ª generazione | 7af0, 7f70, 51f0, 51f1, 54f0, 7a70 | `iwlwifi-so-a0-gf-a0-77.ucode` (+ `.pnvm`), `so-a0-gf4-a0-77`, `so-a0-hr-b0-77` |
| Meteor Lake e successivi (API MLD) | 7e40, 2729 | `iwlwifi-ma-b0-gf-a0-89.ucode` + `.pnvm` |
| Serie 9000 | 2526, 271b, 271c, 30dc, 31dc, 9df0, a370 | `iwlwifi-9260-th-b0-jf-b0-46.ucode`, `iwlwifi-9000-pu-b0-jf-b0-46.ucode` |
| MediaTek (con `M27_WIFI_MT76=1`) | 14c3:7961, 14c3:0608, 14c3:7922, 14c3:0616 | MT7921/MT7922 |
| Qualcomm (con `QWX_FW_DIR`) | 17cb:1103, 17cb:1101 | WCN6855, QCA6390 |

**8086:24FD (Intel 8265): non c'è.** Compare solo nella tabella di mercato di `tools/m27/drivers/WIFI.md` (serie
8000/7000, «not in scope yet»). Il loro `compat.json` (`installers/macos/.../compat.json`, uguale in tutte e tre le versioni)
indica ancora itlwm per 24fd, «unsupported».

**Novità solo in `main`** (`56213e50`, `c9ce8b35`, `c074be39`, `7feeabc1`, `a2763fa6`, `685773ca`, `e243b313`, `e2f6b873`):
prima scheda vera (una AX201 passata a una macchina virtuale) che si collega a una rete; spegnimento prima della
sospensione e riaccensione al risveglio; 128 reti in memoria; nomi delle reti e indirizzi tolti dal registro del kernel.
Niente di questo serve al Latitude.

### 2.2 Cosa vuol dire per noi

- **E1 resta con itlwm 2.3.0** (da fuori, sha256 fisso) con `M27_NET=1`, con qualunque `ANATHEMA_REV`.
- **Conflitti AnathemaWiFi/itlwm:** sul Latitude nessuno, finché non si mette `M27_WIFI`: AnathemaWiFi non prende la 24fd,
  quindi la scheda va solo a itlwm. Se un giorno si mettono tutti e due nella collezione (per un altro PC con AX200/AX201/9560),
  **si contendono le stesse schede** (itlwm le ha quasi tutte nella sua lista; AnathemaWiFi ha punteggio 1000) e danno due
  interfacce «Ethernet» diverse: regola, **uno solo dei due**, scelto dall'ID della scheda. Anche Anathema stesso ha una
  copia di itlwm in `thirdparty-net` (`M27_NET_3P=1`, solo in `70-stick.sh`, non nel `70-stick-portable.sh` che usiamo):
  non va acceso insieme al nostro itlwm.
- **Utile per itlwm in `main`:** `fc6dac25` (AnathemaACPIPlatform chiede prima il `_PRT` del ponte PCI e poi quello della
  radice). La 8265 sta dietro una porta PCIe: se itlwm non ottiene l'MSI e ripiega sull'interrupt classico, con `main`
  la linea dovrebbe essere quella giusta. Solo in `main`.

### 2.3 Proposte

- **`hwprobe`:** il `anathema-compat.json` della live (copia dalla loro hwdb) dice «itlwm» per tutte le Intel, anche quelle che
  AnathemaWiFi guida. Se la guida un giorno offrirà `M27_WIFI`, serve una piccola tabella nostra sopra quella (ID della lista
  sopra → «AnathemaWiFi, sperimentale, `M27_WIFI=intel`»); per la 24fd resta «itlwm (E1)».
- **Interruttori:** niente da cambiare per il Latitude. Un eventuale `HML_WIFI` in `chiavetta-intel.sh` dovrebbe scegliere fra
  `M27_WIFI=intel` (ID della tabella) e il nostro itlwm (24fd e altre vecchie), mai tutti e due. `M27_WIFI` vuole `M27_NET=1`
  e scarica il firmware da linux-firmware mentre si costruisce (serve rete nella live).

## 3. Ethernet

### 3.1 I219 del NUC8

Il NUC8 (i5-8259U, chipset Cannon Point-LP) ha una **I219-V**, molto probabilmente **8086:15BE** («Ethernet Connection (6)
I219-V»); da confermare con `lspci -nn` sul PC (potrebbe anche essere 15bc, I219-V (7)). Tutte e due sono:

- in **AnathemaEM** (`IOPCIMatch`: ..., 15bd, 15be, 15bb, 15bc, ...), che è il driver di base con `M27_NET=1` dalla beta1;
- in **AnathemaGbE** (solo con `M27_NET_GBE=1`, al posto di AnathemaEM);
- nella lista `ETHERNET_EM` di `hwprobe/igpu.py` della live (presa dall'`Info.plist` di AnathemaEM).

**AnathemaEM e AnathemaGbE non cambiano** fra `8083935` e `d7a1104`: quindi le nostre prove simulate (e1000e di QEMU con
AnathemaEM) valgono anche con la versione nuova, e la lista di `igpu.py` resta giusta. Mai provati su una I219 vera, né da
loro né da noi.

### 3.2 AnathemaRGE (Realtek 2,5 Gbit)

| | 0.1.0 / 0.1.2 | `main` |
| --- | --- | --- |
| Si accende con | `M27_NET=1 M27_NET_RGE=1` | **di base con `M27_NET=1`** (`33a2544b`); `M27_NET_RGE=0` per toglierlo |
| ID | 10ec:8125, 10ec:8126 | in più **10ec:3000** (Killer E3000, `4c67573a`) |
| Driver | porta di `rge(4)` di OpenBSD | aggiornato a `if_rge.c` 1.53 (RTL8125BP), sospensione e spegnimento, interrupt persi (`42bb76d3`, `12199785`, `372a5b48`, `a0ed7831`), stato nel registro (`c1ef3be4`) |
| Prove | solo QEMU | una scheda RTL8125B vera a 1 Gbit (parola di un utente); 2,5 Gbit mai provato |
| Microcode | | scaricato **durante la costruzione** da raw.githubusercontent.com (OpenBSD `rgemcode.h`, revisione fissa e sha256; `RGE_MCODE=percorso` per una copia locale) e nota di Realtek (`LICENCE.rge_firmware`) accanto alla chiavetta; senza nota il passo 70 si ferma |

Perché è acceso di base: AppleEthernetRL di Apple prende le RTL8125 ma rifiuta tutte le revisioni tranne la CP.

**Per i nostri PC:** nessuno dei tre ha una Realtek 2,5 Gbit. Serve a chi ha schede madri recenti (AMD e Intel 600/700).

### 3.3 Opzioni `M27_NET*` (passo 70, `70-stick-portable.sh`)

Fra `8083935` e `a8b20fb` **nessuna differenza** nel file. In `main` cambiano, per la rete, solo le righe di AnathemaRGE
(sopra). Restano uguali: `M27_NET=1` (IONetworkingFamily, AnathemaEM, driver Apple per CDC ECM, ASIX vecchi, Aquantia,
BCM5701, VirtIO), `M27_NET_GBE`, `M27_NET_URE` (RTL8153/8156 con i driver di Apple, E3), `M27_NET_AXEN` (AX88179, E3),
`M27_NET_MSK`, `M27_NET_IGC`, `M27_NET_RE`, `M27_NET_IX`, `M27_NET_AQ`, `M27_NET_ALC`, `M27_NET_BGE` (acceso di base con
`M27_NET=1` già nella 0.1.0). `M27_NET_3P` (driver di terze parti, itlwm compreso) esiste solo in `70-stick.sh`. Altri cambi del passo 70 in `main` che toccano la rete
indirettamente: AnathemaAMFI obbligatoria e lista di fiducia (vedi § 3.5c di STATO, B), tastiera e touchpad accesi di base
(`M27_INPUT`).

### 3.4 Confronto con quello che usiamo e proposte

- **Oggi** (STATO § 3.5b, § 3.8): `HML_RETE=1` in `chiavetta-intel.sh` → `M27_NET=1` → AnathemaEM. Con 0.1.0 e 0.1.2 **non c'è
  niente da cambiare** per la rete.
- **`tools/ricerca-igpu/chiavetta-intel.sh`** (di A/D, riga 177): il commento dice ancora «AnathemaGbE»; dalla beta1 è
  **AnathemaEM**. Da correggere a parole. E3 propone già `HML_RETE=1` → anche `M27_NET_URE=1 M27_NET_AXEN=1` (adattatori
  USB-C del Latitude): confermo, le variabili sono uguali in tutte le versioni.
- **Se `ANATHEMA_REV` passa a `main`** (decisione di B, con il sì del proprietario):
  - con `M27_NET=1` la costruzione **scarica il microcode Realtek** da raw.githubusercontent.com: nella live serve rete anche
    in quel passo, e nei workflow va bene. Proposta: in `chiavetta-intel.sh` mettere `M27_NET_RGE=0` se `hwprobe` non vede
    10ec:8125/8126/3000, così la chiavetta del NUC8 o del Latitude non dipende da un download in più;
  - `hwprobe/igpu.py`: accanto a `ETHERNET_EM`, una lista `ETHERNET_RGE` (10ec 8125 8126 3000) per offrire la rete anche
    su quei PC; e una per gli adattatori USB di E3 (0bda:8153, 0bda:8156, 0b95:1790) per il Latitude.
- **`hwprobe/data/anathema-compat.json`:** dice «net.summyt.anathema.gbe» per 15be e simili, ma il driver di base è
  AnathemaEM; per 10ec:8125 non dice niente. La copia viene dalla loro hwdb, che non è aggiornata: meglio una nota nostra
  sopra (sessione C) che lasciare i loro verdetti.

## 4. Da provare sul PC vero

**Latitude 5285** (dalla live, poi da macOS):

1. `raccogli.sh` come già previsto da E; poi `prova-codec.sh` sul file `sys/audio-codec.txt` (§ 1.5). Mandare l'uscita.
2. Chiavetta con `M27_HDA=1` (oggi a mano, o con `prova-latitude-e4` come modello): righe `AnathemaHDA:` in
   `\anathema\report.txt` / `kernel-prev.log` (codec, pin, DAC; con `main` anche «speakers play»). Provare: altoparlanti,
   cuffie infilate e tolte, microfono interno, microfono delle cuffie. Se gli altoparlanti sono muti e le cuffie no →
   correzione del coefficiente 0x10 (§ 1.6).
3. Wi-Fi: resta il piano di E1 (itlwm), niente di nuovo da provare per AnathemaWiFi.

**NUC8:**

1. Dalla live: `lspci -nn | grep -i ethernet` → conferma 8086:15be (o 15bc).
2. Chiavetta con `HML_RETE=1` (AnathemaEM): in macOS `ifconfig en0`, indirizzo da DHCP, `ping -c3 1.1.1.1`, registro del
   kernel con le righe `AnathemaEM`. Prima prova su una I219 vera per tutti (anche per loro).

## 5. File

- `tools/ricerca-anathema-nuovo/g3/prova-codec.sh`: prova a tavolino di AnathemaHDA su un codec registrato da Linux (clang,
  senza sanitizer, separa i codec, salta quelli HDMI Intel). Usa il codice di Anathema dal loro clone, non ne copia niente.
- Nessun codec vero del Latitude è ancora disponibile; il codec ALC225 della § 1.4 era sintetico e non è stato pubblicato.
