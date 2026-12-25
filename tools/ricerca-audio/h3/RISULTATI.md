# H3: audio HDMI con IOAudioHDA corretto sulla strada della chiavetta, e chi fa l'analogico

Agente H3 della sessione H, 25/12. Ramo `prova/h3`, nato da `guida/wifi-itlwm` (la strada della chiavetta più avanti),
con dentro i pezzi audio di `prova/a25` (A22/A25) e il codec Realtek finto di H2. Non unito a niente.

Il PC di un amico: PC fisso i5-6600, grafica HD 530 (8086:1912, nel simulatore `modello=skl`), chipset serie 100,
controller audio HDA probabilmente 8086:a170, un codec Realtek da scoprire all'indirizzo 0 e il codec HDMI della
grafica Intel all'indirizzo 2 dello **stesso** controller, monitor in HDMI.

## In breve

- **Decisione:** per questo PC conviene **IOAudioHDA per tutti e due** (Realtek e HDMI insieme, un solo driver, con
  le due correzioni nostre: A25 e `ioaudiohda-hdmi-prima.patch`), con
  AnathemaHDA come seconda scelta da offrire nella guida se l'analogico di IOAudioHDA non va (per esempio una presa che
  resta muta per il coefficiente 7 dei Realtek). AnathemaHDA da solo vuol dire niente audio HDMI: prende il controller
  e lascia muto il codec HDMI. I due insieme non si possono avere.
- **Chiavetta:** `HML_AUDIO` in `tools/ricerca-igpu/chiavetta-intel.sh`, spento di base: `ioaudiohda` = IOAudioHDA
  corretto compilato dal sorgente durante la costruzione del caricatore, più IOAudioFamily; `1` o `anathemahda` =
  `M27_HDA=1`. Tutti e due insieme: si ferma con un messaggio chiaro. Collegato anche a `costruisci-in-alpine.sh`
  (fasi `intel` e `corredo`), a `hmlanathema.py` (`start_intel(..., audio=)`) e alla chiavetta completa
  (`chiavetta-completa.yml`, input `audio`, spento di base).
- **Simulatore, strada della live** (gli script di questo ramo messi come nella ISO, `costruisci-in-alpine.sh intel`
  e `scrivi`): IOAudioHDA compilato dentro la fase `intel`, trova la grafica («Intel framebuffer after 8 s»), crea
  l'uscita «HDMI» (uscita predefinita in Core Audio), afplay suona e il tono arriva a 1000 Hz al monitor finto (run
  `51772796086`). Con i due codec insieme (Realtek finto di H2 e HDMI) crea uscite per tutti e due e il tono arriva su
  tutti e due (run `51782268462`, `51782460425`), ma su un Realtek a sei prese l'HDMI restava senza flusso finché non
  abbiamo messo le uscite HDMI prima delle altre prese analogiche (`ioaudiohda-hdmi-prima.patch`, run `51775280896`
  senza e `51782460425` con).

## 1. La chiavetta: `HML_AUDIO`

### Dove si compila IOAudioHDA

Durante la costruzione del caricatore, cioè dentro `chiavetta-intel.sh` (fase `intel` della live, fase `corredo`
della chiavetta completa, prova nel simulatore). Motivi:

- serve l'SDK con `Kernel.framework` (le intestazioni del kernel) e `anathema-kextld`: `chiavetta-intel.sh` li ha già
  in `/work/kci` per HMLGraficaIntel, quindi non si scarica niente di più da Apple;
- il kext non si pubblica: nasce dentro l'area di lavoro e finisce solo nella collezione dei driver del caricatore.
  Nella chiavetta completa il caricatore sta nell'archivio 7z cifrato personale (come tutto quello che contiene
  software Apple); nei registri delle prove c'è solo testo. Nessun artifact con il kext;
- la scrittura della chiavetta («scrivi») non rifà la collezione dei driver: lì sarebbe troppo tardi.

Il sorgente si scarica da GitHub a un commit fissato (chris1111/IOAudioHDA `69160c3`, v2.0.0) e si corregge con
`ioaudiohda-grafica.patch` (A25) e `ioaudiohda-hdmi-prima.patch` (H3, vedi la run 4). `ioaudiohda-compila.sh` ora prende la correzione da `HML_RICERCA` (nella live è la
cartella `intel/`, dove `scripts/03-configure-autostart.sh` copia anche lo script e la correzione) e non rifà Anathema
se è già pronto a quel commit. Nella chiavetta completa IOAudioHDA si compila una volta sola e si riusa per tutte le
varianti (`HML_IOAUDIOHDA_KEXT`). Quindi: per `ioaudiohda` sul PC serve Internet (come già per i driver Intel senza
chiavetta completa), oppure la chiavetta completa costruita con `audio=ioaudiohda`.

### Valori

| `HML_AUDIO` | Che cosa entra nel caricatore |
| :--- | :--- |
| vuoto, `0`, `no` (predefinito) | niente audio, come prima |
| `ioaudiohda` | IOAudioHDA corretto + IOAudioFamily di macOS 27 (con la correzione dell'entitlement di Anathema, anche fra le radici) |
| `1`, `anathemahda` | `M27_HDA=1`: AnathemaHDA, lo costruisce il passo 70 di Anathema |
| `gfxhda` | solo prove (A22): AppleGFXHDA di Tahoe |
| due driver (per esempio `ioaudiohda,anathemahda`, o `ioaudiohda` con `M27_HDA=1` nell'ambiente) | si ferma (uscita 3): «un solo driver audio per volta ... scegline uno» |

`costruisci-in-alpine.sh` scrive `audio=` in `m27/intel.txt` (la guida lo legge). Nel corredo, con `HML_AUDIO` ogni
variante si costruisce due volte (senza e con il driver audio); i nomi senza audio restano quelli di prima, quelli con
l'audio finiscono in `_audio-ioaudiohda` o `_audio-anathemahda`. Il corredo dell'ultima chiavetta completa ha preso 25
minuti: con l'audio circa il doppio. Il collaudo senza rete della chiavetta completa, con `audio`, sceglie anche un
caricatore Skylake da fisso con l'audio. Nella guida (`guide.py`) la scelta non c'è ancora: `hmlanathema.start_intel` e
`intel_ready` hanno già il parametro `audio`, manca solo la domanda a chi usa la live.

## 2. IOAudioHDA 2.0.0 e il codec Realtek (lettura del sorgente, `69160c3`)

Sì, IOAudioHDA guida anche il codec analogico, ed è il suo uso principale. In breve, da `IOAudioHDAController.cpp`,
`HDAOutputPlan.hpp`, `IOAudioHDAHDMI.cpp`:

- **Tutti i codec del controller.** Dopo il reset legge ogni codec presente (`STATESTS`, fino a 15 indirizzi), con il
  grafo dei widget, la «configuration default» di ogni piedino, le capacità di piedini e amplificatori. Niente lista di
  codec né layout: i percorsi li trova da solo, come il parser generico di Linux.
- **Uscite di entrambi i codec insieme.** `planOutputs` cerca casse, cuffie e linea (Line Out) su tutti i codec; poi
  le altre prese posteriori dello stesso codec analogico (Line Out nera, arancio, grigia, S/PDIF), ognuna con un DAC
  suo; poi le uscite HDMI/DP con un monitor, **su qualsiasi codec** (quindi anche quello Intel all'indirizzo 2). Se le
  uscite sono più di una, ognuna diventa un dispositivo a sé in Impostazioni Suono («split»): per il PC di un amico
  ci si aspetta «Line Out (Green)», le altre prese posteriori, «Headphones» quando si infilano le cuffie davanti, e
  «HDMI». Limiti: al più 8 uscite in tutto (`kMaxOutputs`) e una per ogni flusso di uscita del controller; l'HDMI viene
  per ultimo, quindi su una scheda con molte prese può restare fuori: nel simulatore succede davvero con 4 flussi e un
  ALC892 (run 2). Per questo `ioaudiohda-compila.sh` applica anche `ioaudiohda-hdmi-prima.patch` (HDMI prima delle
  prese analogiche in più; provata nella run 4). Senza monitor annunciato sul codec,
  un'uscita «HDMI» suona su tutti i piedini HDMI (è quello che succede nel simulatore, vedi sotto).
- **Piedini, EAPD, prese.** Accende i piedini (Pin Control), mette l'EAPD (verbo 0x70C) dove il piedino lo ha, la
  presenza delle prese (pin sense ogni 250 ms, senza il «trigger» che sugli ALC897 fa clic), le cuffie che compaiono e
  scompaiono, le casse spente con le cuffie dentro, le prese non usate spente.
- **Coefficienti Realtek: no.** Nessuna scrittura nel nodo 0x20 dei Realtek (il coefficiente 7 che su ALC892/897/1150/1220
  può togliere l'EAPD ai piedini: AnathemaHDA lo corregge per alcuni codec, H2 per altri). Se il BIOS lascia il bit
  acceso, con IOAudioHDA quella presa resta muta. Sulle schede provate dall'autore (ALC1168, ALC1220-VB, ALC897, ALC221,
  ALC662 con HDMI Intel) l'analogico va, quindi di solito il BIOS lo lascia spento; ma non è garantito.
- **Microfoni.** Un solo ingresso: prima il microfono interno, poi una presa microfono, poi la linea. Il passaggio fra
  microfono interno e presa c'è solo se esiste un microfono interno (portatili): su un PC fisso si usa la prima presa
  microfono trovata, senza scegliere fra quella davanti e quella dietro. AnathemaHDA invece dà un dispositivo per ogni
  presa d'ingresso (dietro, davanti, linea).
- **Formati.** 48 kHz, 16 bit (24 se il DAC lo sa), stereo; AnathemaHDA fa da 44,1 a 192 kHz e il 5.1.
- **HDMI Intel.** Mostra i piedini nascosti del codec Intel (nodo del produttore), ricostruisce le connessioni vuote,
  legge la porta dal framebuffer Intel, aspetta la grafica (con la correzione A25 la trova anche mentre il driver dello
  schermo sta partendo).
- **Priorità.** Si aggancia a ogni controller di classe 0403 con punteggio 10000; AnathemaHDA con 1000.

**AnathemaHDA** (Anathema `8083935`, `tools/m27/kext/AnathemaHDA`): sul PC di un amico **prende anche lui il
controller a170** (salta solo le funzioni audio delle schede video NVIDIA 10de e AMD 1002, «skipping GPU audio
function»: un controller Intel non lo salta). Poi usa **il primo codec con uscite analogiche** (il Realtek
all'indirizzo 0) e si ferma lì: il codec HDMI all'indirizzo 2 non viene nemmeno letto. Il README lo dice: «Not done:
HDMI/DisplayPort audio, more than one codec». Quindi con AnathemaHDA il controller è occupato e l'HDMI resta muto per
tutti: non si può aggiungere IOAudioHDA solo per l'HDMI.

### Conclusione

| | IOAudioHDA (`ioaudiohda`) | AnathemaHDA (`anathemahda`) |
| :--- | :--- | :--- |
| HDMI della HD 530 | sì (provato nel simulatore, con la correzione A25) | no |
| Realtek: casse/linea posteriore | sì, provato su molti Realtek veri dall'autore | sì |
| Coefficiente 7 (EAPD) dei Realtek | no | sì per ALC898/1150/1200/1220 (H2: anche ALC892/897...) |
| Cuffie davanti | sì, con il dispositivo che compare | sì, Line Out che diventa Headphones |
| Microfoni | uno solo (la prima presa) | uno per presa |
| Formati | 48 kHz, 16/24 bit, stereo | 44,1-192 kHz, 16/24 bit, 5.1 |
| Insieme all'altro | no (stesso controller) | no |

Per il PC di un amico, con il monitor in HDMI (e magari le casse nel monitor), **IOAudioHDA per tutti e due** è
l'unica scelta che dà l'HDMI e dà anche l'analogico. Nella guida conviene comunque **lasciare scegliere**, con
IOAudioHDA proposto per primo quando c'è un monitor HDMI/DP sulla grafica Intel e AnathemaHDA come alternativa «solo
casse/cuffie» se con IOAudioHDA una presa analogica resta muta o serve il microfono davanti. Di base, spento.

## 3. Prove nel simulatore

`prova-igpu-macos.yml` sul ramo `prova/h3`, sempre con `copia_da=51178794578` (Anathema 0.1.0, `ANATHEMA_REV` di
questo ramo, `8083935`), `modello=skl` (HD 530, HDMI diretta sull'uscita B), `strada=live`: la cartella `anathema/`
con `intel/` preparata come nella ISO (le righe di `scripts/03-configure-autostart.sh`), poi
`costruisci-in-alpine.sh intel` con `HML_AUDIO` e `costruisci-in-alpine.sh scrivi`. Novità nel flusso: input `strada`,
`audio=ioaudiohda-realtek` e `anathemahda-realtek` (in più il codec Realtek finto di H2, `hml-hda-realtek`, ALC892,
all'indirizzo 0 dello stesso controller `hml-hda-a170`, con le casse sulla presa verde) e `hml-uscita` (piccolo
programma nostro, compilato su Linux come HMLMetalAdattatore, che elenca le uscite di Core Audio e cambia quella in
uso, così afplay suona su ogni uscita una per volta).

### Run 1: `51772796086`, HDMI da solo (`audio=ioaudiohda`)

(`51772710540`, `51772726394`, `51772774742`: macchine Intel di GitHub, la prova è ripartita da sola.)

- Fase `intel` della live: IOAudioHDA compilato dentro `chiavetta-intel.sh` («patch: ioaudiohda-grafica.patch»,
  «IOAudioHDA compilato», 427 simboli importati), «audio: com.chris1111.IOAudioHDA e IOAudioFamily nella collezione»,
  nessun simbolo non risolto; `intel.txt` con `audio=ioaudiohda`.
- macOS 27: schermo acceso sul monitor finto (uscita B, HDMI), nessun panic.
- IOAudioHDA: `IOAudioHDAGraphicsWait` = «Intel framebuffer after 8 s (graphics driver was still starting), reset 10 s
  later»; stato `engine-active`; uscita «HDMI: codec 2: DAC 0x02 -> Pin 0x05», `IOAudioHDADisplayAudio` = «port 5
  pipe 1 (HDMI): codec 2 pin 0x05». Il codec non annuncia il monitor (ELD non valida, come in A22: i driver di Tahoe
  non la scrivono), quindi «one HDMI output on 3 pins (no announcement)».
- Core Audio (system_profiler): dispositivo «HDMI», Default Output Device: Yes, Manufacturer Intel, 2 canali, 48000 Hz,
  Output Source HDMI.
- afplay: «Playing file ... 2 ch, 48000 Hz, Int16», uscita 0 dopo 6 s.
- Al monitor finto (`audio-hdmi.py wav`): tre toni da 3,0 s a 1000 Hz, picco 15999 su 16000; il primo intero, gli
  altri due con uno o due buchi di circa 30 ms. È lo stesso risultato di A25 (`51550058771`): i buchi vengono dalla
  macchina virtuale carica, non dal driver.

### Run 2: i due codec insieme (`audio=ioaudiohda-realtek`)

Run fatte con il codec Realtek finto di H2 (`hml-hda-realtek`, cherry-pick di `2cfa5c4` da `prova/h2`) all'indirizzo 0
e quello HDMI all'indirizzo 2 dello stesso controller `hml-hda-a170`; le casse finte sono sulla presa verde (0x14).
In tutte e tre IOAudioHDA legge **tutti e due i codec** («codec #0 vendor 0x10ec08xx», «codec #2 vendor 0x8086280b»),
trova la grafica come nella run 1, stato `engine-active-in-out` (uscite e microfono), nessun panic, schermo acceso.

**Run 2: `51775280896`, ALC892 (sei prese dietro più il pannello frontale), sola correzione A25.**
(`51775253764`: macchina Intel, ripartita da sola.)

- Uscite create: «Line Out (Green)» (predefinita, Manufacturer Realtek), «Line Out (Black)», «Line Out (Orange)»,
  «Headphones» (le cuffie davanti hanno un DAC loro: compaiono quando si infilano), ingresso «External Microphone»
  (presa rosa dietro, 0x18). **Nessuna uscita HDMI**, anche se IOAudioHDA ha visto il codec HDMI.
- Perché: il controller finto ha `GCAP=0x4401`, cioè **4 flussi di uscita** (come il controller HDA di QEMU). IOAudioHDA
  dà un flusso a ogni uscita: cuffie, verde, nera, arancio, e l'HDMI, che nel suo ordine viene per ultimo, resta senza
  («pins on: Headphones + Line Out (Green) + Line Out (Black) + Line Out (Orange)»). Spente anche la presa grigia,
  l'S/PDIF e il microfono davanti.
- Tono (con `hml-uscita` afplay suona su ogni uscita): sulla presa verde arriva a 1000 Hz, il primo intero; nera e
  arancio suonano ma il codec finto ascolta solo la verde.

**Run 3: `51782268462`, ALC887 (tre prese dietro più il pannello frontale), sola correzione A25.**

- Uscite: «Line Out» (verde, predefinita), «HDMI: codec 2: DAC 0x02 -> Pin 0x05», «Headphones» (davanti, DAC suo),
  microfono dietro. «pins on: Headphones + Line Out + HDMI»: con meno prese i 4 flussi bastano.
- Tono su **tutte e due**: alla presa verde 3,0 s a 1000 Hz (il primo intero); al monitor HDMI tre toni a 1000 Hz (i
  due ultimi da 3,0 s con un buco di 30 ms, il primo spezzettato mentre macOS finisce di partire).

**Run 4: `51782460425`, ALC892 come la run 2, con in più `ioaudiohda-hdmi-prima.patch`.**

- La correzione nuova (nostra, piccola: in `planOutputs` le uscite HDMI/DP con un monitor si sistemano prima delle altre
  prese analogiche, non dopo) è applicata dalla fase `intel` («patch: ioaudiohda-hdmi-prima.patch»).
- Uscite: «Line Out (Green)», «HDMI», «Line Out (Black)», «Headphones»: l'HDMI prende il terzo flusso, l'arancio resta
  fuori al suo posto. Tono su verde e HDMI a 1000 Hz (al monitor due toni da 3,0 s con 1-2 buchi di 30-47 ms, il primo
  spezzettato come nella run 3; alla verde il primo con due buchi (32 ms in tutto), gli altri con buchi più lunghi: sono i tempi
  della macchina virtuale, non il driver).

Riassunto: con i due codec insieme IOAudioHDA crea uscite per entrambi e il tono arriva su entrambi; con un Realtek a
molte prese e un controller a 4 flussi, senza la correzione nuova l'HDMI resta fuori.

## 4. Che cosa leggere sul PC vero

Dalla live Linux, prima di macOS (vedi anche `tools/ricerca-igpu/pc-vero-audio.md` e il lavoro di H1):

1. `lspci -nn | grep -Ei 'audio|vga'`: il controller a `00:1f.3` è davvero `8086:a170`?
2. `cat /proc/asound/card*/codec#0 | head -5` e `codec#2`: quale Realtek (Vendor Id `0x10ec0xxx`) e se il codec Intel
   HDMI c'è (`0x80862809` Skylake, a volte `0x8086280b`). Se il codec Intel manca, l'HDMI non può funzionare con nessun
   driver: cercare nel BIOS l'audio della grafica.
3. Quanti flussi di uscita ha il controller (il registro GCAP: nel simulatore 4, sul PC vero non lo sappiamo):
   `sudo python3 -c "import mmap,os;f=os.open('/sys/bus/pci/devices/0000:00:1f.3/resource0',os.O_RDONLY);m=mmap.mmap(f,4096,mmap.MAP_SHARED,mmap.PROT_READ);g=int.from_bytes(m[0:2],'little');print(hex(g),'uscite',g>>12,'ingressi',(g>>8)&15)"`
   (solo lettura). Con la correzione `ioaudiohda-hdmi-prima.patch` l'HDMI ha comunque un flusso; senza, servono almeno
   tanti flussi quante sono le uscite (cuffie, linea verde, le altre prese posteriori, S/PDIF, HDMI).
4. Il nodo 0x20 del Realtek (coefficiente 7) e le configurazioni dei piedini (`Pin Default` di 0x14-0x1e): dicono se
   IOAudioHDA avrà prese mute (coefficiente 7 con il bit dell'EAPD acceso) e quante uscite creerà.
5. `/proc/asound/card*/eld#2.*`: il monitor ha gli altoparlanti (`monitor_present 1`, `eld_valid 1`)?

Sotto macOS 27 (con `HML_AUDIO=ioaudiohda`), da un Terminale o dal registro della live:

- `ioreg -l | grep IOAudioHDA`: `IOAudioHDAState` (deve essere `engine-active` o `engine-active-in-out`),
  `IOAudioHDAGraphicsWait` (deve dire «Intel framebuffer after ...»), `IOAudioHDACodecs` (devono esserci tutti e due),
  `IOAudioHDAController` (la riga GCAP con OSS, i flussi di uscita), `IOAudioHDALineOutPath`, `IOAudioHDAExtraOutputs`
  (le altre prese e «HDMI»), `IOAudioHDAHDMI`, `IOAudioHDAMicPath`.
- Impostazioni Suono, Uscita: «Line Out (Green)» (o simile), «HDMI», «Headphones» infilando le cuffie davanti.
- Se una presa analogica resta muta con IOAudioHDA: provare `HML_AUDIO=anathemahda` (solo analogico) e annotare il
  codec; vale la pena chiedere all'autore di IOAudioHDA la correzione del coefficiente 7 per quel codec.

## File toccati

- `tools/ricerca-igpu/chiavetta-intel.sh` (`HML_AUDIO`, compilazione di IOAudioHDA, controllo di un driver solo)
- `tools/ricerca-igpu/ioaudiohda-compila.sh` (`HML_RICERCA`, Anathema non rifatto, seconda correzione),
  `ioaudiohda-hdmi-prima.patch` (nuova), `ioaudiohda-grafica.patch`,
  `audio-hdmi.py` (servizio con `hml-uscita`, AnathemaHDA nel rapporto), `hml-uscita/` (nuovo), `pc-vero-audio.md`,
  `ioaudiohda-proposta-en.md` (da `prova/a25`)
- `rootfs-overlay/usr/local/lib/hackmate-live/anathema/costruisci-in-alpine.sh` (fasi `intel` e `corredo`),
  `rootfs-overlay/usr/local/lib/hackmate-live/hmlanathema.py`, `tests/test_hmlanathema.py`,
  `scripts/03-configure-autostart.sh` (copia nella ISO)
- `.github/workflows/chiavetta-completa.yml` (input `audio`), `.github/workflows/prova-igpu-macos.yml` (da `prova/a25`,
  con `ANATHEMA_REV` di questo ramo, `strada`, i due codec), `.github/workflows/prova-simulatore-linux.yml`
- `tools/simulatore-igpu/**` (da `prova/a25`, più `hml-hda-realtek.c` di H2)

## Run

| Run | Che cosa | Esito |
| :--- | :--- | :--- |
| `51772796086` | skl, `audio=ioaudiohda`, `strada=live` | IOAudioHDA compilato nella fase `intel`; uscita «HDMI»; tono a 1000 Hz al monitor (buchi di 30 ms come A25) |
| `51775280896` | skl, `audio=ioaudiohda-realtek`, ALC892 | uscite Realtek (verde, nera, arancio, cuffie, microfono), **niente HDMI** (4 flussi tutti presi); tono alla verde |
| `51782268462` | skl, `audio=ioaudiohda-realtek`, ALC887 | Line Out + HDMI + cuffie; tono su verde e HDMI |
| `51782460425` | come la seconda, con `ioaudiohda-hdmi-prima.patch` | Line Out (Green) + HDMI + Line Out (Black) + cuffie; tono su verde e HDMI |

Ripartite da sole per le macchine Intel di GitHub (non contano): `51772710540`, `51772726394`, `51772774742`,
`51775253764`. Il push del ramo ha avviato da solo `prova-memoria-kbl` (`51772712312`), che non è di questa prova.

## Che cosa resta

- La domanda nella guida (`guide.py`): IOAudioHDA proposto con un monitor HDMI/DP, AnathemaHDA come «solo analogico».
- La chiavetta completa con `audio=ioaudiohda` non è stata costruita (vuole la copia personale e ~1 ora in più).
- Sul PC vero: codec Realtek, flussi di uscita (GCAP), coefficiente 7, ELD del monitor (sopra).
- Proporre all'autore di IOAudioHDA anche `ioaudiohda-hdmi-prima.patch` (insieme a quella di A25,
  `ioaudiohda-proposta-en.md`), e la correzione del coefficiente 7 se sul PC vero serve.
