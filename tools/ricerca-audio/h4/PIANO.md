# Audio sotto macOS 27 sul PC di un amico: che cosa mettere nella chiavetta (H4)

Ramo `prova/h4`, partito da `guida/wifi-itlwm`. Il PC: fisso con i5-6600, grafica HD 530 (8086:1912, data ai driver di
Tahoe come Kaby Lake 0x59120000, modello `skl`), chipset Skylake serie 100, controller audio probabilmente 8086:a170,
codec analogico Realtek ancora da scoprire, monitor collegato in HDMI alla scheda madre.

## 1. Il punto di partenza

- **Un solo driver alla volta.** Il controller audio del chipset porta due codec: quello analogico (le prese della scheda
  madre, di solito all'indirizzo 0) e quello HDMI della grafica Intel (8086:2809 su Skylake, all'indirizzo 2). Un solo
  driver di macOS può prendere il controller:
  - **AnathemaHDA** (`M27_HDA=1`, dentro Anathema): solo i codec analogici. Salta apposta l'audio delle schede video
    («skipping GPU audio function»), quindi **niente audio dal monitor HDMI**. Provato in QEMU con ALC1150 e ALC1220
    (uscita di linea, cuffie del frontale che prendono il posto delle casse); con ALC892/ALC897 c'è il rischio del bit 5
    del coefficiente 7 (A34), con l'ALC225 dei portatili quello del coefficiente 0x10 (E4, G3).
  - **IOAudioHDA 2.0.0 con la correzione di A25** (`ioaudiohda-grafica.patch`): l'uscita «HDMI» della grafica Intel,
    provata nel simulatore (tono a 1000 Hz arrivato), ed eventualmente anche l'analogico, mai provato con un codec vero.
  - Mai i due insieme.
- **La chiavetta che l'amico ha oggi** è la chiavetta completa di D (ramo `guida/metal-intel`, copia `51178794578`,
  Anathema 0.1.0). **Né la chiavetta di base né quella completa mettono l'audio**: nessuna delle due ha `M27_HDA=1` né
  IOAudioHDA. Nei caricatori già pronti della chiavetta completa (il «corredo») non c'è audio.

## 2. Che cosa fa questo ramo

- `hwprobe/audio.py`: oltre ai codec (già letti da `/sys/bus/hdaudio`, `/sys/class/sound/hwC*D*` e
  `/proc/asound/card*/codec#*`), ora c'è **una proposta per macOS 27**, `facts["audio"]["anathema"]`:
  - nessun codec → niente;
  - solo un codec analogico Realtek → `anathemahda`;
  - analogico Realtek + HDMI Intel, con la grafica Intel come schermo → `anathemahda`, e `ioaudiohda` come alternativa
    per chi vuole l'audio del monitor;
  - solo HDMI Intel (con la grafica Intel come schermo) → `ioaudiohda`;
  - codec analogico non Realtek (Conexant, IDT...) → nessuna proposta, ma `anathemahda` resta «da provare»;
  - l'HDMI di una Radeon o di una GeForce non conta (né AnathemaHDA né IOAudioHDA la guidano), e nemmeno l'HDMI Intel
    se lo schermo è su un'altra scheda.

  **La scelta fra le due quando ci sono tutti e due i codec sta in una riga:** `PREFER_HDMI = False` in
  `hwprobe/audio.py`. Dopo le prove di H2/H3 (e del PC vero) basta cambiare quella.
- Il rapporto hardware ha una riga in più alla fine del riassunto: «Audio sotto macOS 27: proposto AnathemaHDA (prese
  della scheda madre); in alternativa IOAudioHDA (HDMI della grafica Intel)».
- `hmlanathema.py`: `intel_plan()` porta la proposta (`plan["audio"]`, solo se c'è qualcosa da proporre);
  `start_intel(..., audio=...)` passa **`HML_AUDIO`** (`anathemahda` o `ioaudiohda`) a `costruisci-in-alpine.sh intel`,
  che lo lascia arrivare a `chiavetta-intel.sh` (l'interfaccia concordata con H3); senza audio la variabile non c'è
  proprio, quindi tutto resta come prima. `m27/intel.txt` ha una riga `audio=`.
- `guide.py`, schermata di Anathema, «Driver Intel»: dopo la scelta dei driver, **solo se hwprobe ha trovato un codec**,
  una seconda domanda «Audio (prova, facoltativo)» con «Niente audio, come finora» evidenziato per primo, poi il driver
  consigliato e l'altro. Il testo dice cosa va (uscita verde sul retro, cuffie davanti; oppure le casse del monitor
  HDMI) e cosa no (microfono incerto, audio che può tacere dopo la sospensione), e come tornare indietro. Esc annulla
  tutto.
- `costruisci-in-alpine.sh`: i caricatori con l'audio hanno un nome a parte nel corredo (`..._rete0_audio-anathemahda.img.zst`,
  `..._audio-ioaudiohda...`; i nomi di prima non cambiano) e la fase `corredo` li prepara **solo se** `chiavetta-completa.yml`
  si lancia con l'input `audio` (un driver solo, vuoto di base). Nota del ramo riunito `prova/h5`: vale il modo di H3 (un
  driver solo per tutte le varianti); `HML_CORREDO_AUDIO` di questo piano non c'è più.
- Test: `tests/test_hwprobe_audio_m27.py` (i5-6600 con a170 + ALC892 + HDMI 8086:2809, lo stesso con una Radeon come
  schermo, portatile con ALC225 che Linux chiama ALC3253, nessun codec, nessun audio), più casi in `test_hmlanathema.py`
  e `test_guide.py`.

**Cosa manca perché funzioni davvero:** `chiavetta-intel.sh` deve capire `HML_AUDIO=anathemahda` (→ `M27_HDA=1`) e
`HML_AUDIO=ioaudiohda` (IOAudioHDA corretto e IOAudioFamily nella collezione). È il lavoro di H3 sul ramo `prova/h3`;
questo ramo non tocca né `chiavetta-intel.sh` né i workflow.

## 3. Come avere l'audio sulla chiavetta dell'amico

Tre strade, dalla più semplice per l'amico alla più veloce per noi.

1. **Rifare la chiavetta completa con l'audio già dentro (consigliata).** Si lancia `chiavetta-completa.yml` con l'input `audio`
   (`ioaudiohda` oppure `anathemahda`; c'è nel ramo riunito `prova/h5`). Sul PC dell'amico: «Driver Intel» → driver → «Audio» → driver audio, **senza Internet**
   e senza licenze da accettare, come oggi. Costo: un caricatore in più per ogni variante e ogni rete del corredo (una
   trentina di file compressi in più circa 200 MB l'uno prima della compressione): la chiavetta cresce. Per
   risparmiare si può limitare alle uscite HDMI del PC dell'amico, se le si conosce già dal rapporto (`hdmi_outputs`).
2. **«Driver Intel» dalla live con l'audio, sulla chiavetta completa che ha già.** Funziona appena la live ha questo ramo e
   quello di H3, ma con l'audio il caricatore non è nel corredo e si rifà da capo: servono **Internet**, la parola AGREE
   per le licenze Apple e **circa 12 GB liberi nell'area di lavoro**, che sulla chiavetta completa non ci sono. Quindi
   un'area di lavoro su un disco del PC (la guida lo dice da sola se lo spazio manca).
3. **Per la prima prova soltanto**: un caricatore fatto da noi con un workflow (strada di H3, `copia_da=51178794578` per
   restare su Anathema 0.1.0, la stessa versione della chiavetta dell'amico), da copiare a mano sul disco già installato
   come al punto 5.2. Utile per non far rifare niente all'amico finché non si sa quale driver va.

## 4. Prima di macOS: cosa leggere dalla live Linux (solo lettura)

```sh
lspci -nn | grep -Ei 'audio|vga'                # 00:02.0 8086:1912 e 00:1f.3 8086:a170 attesi
lspci -k -s 00:1f.3                             # driver: snd_hda_intel (se è SOF, segnarlo)
for f in /proc/asound/card*/codec#*; do echo "== $f"; head -6 "$f"; done
for f in /proc/asound/card*/eld#*; do echo "== $f"; grep -E 'monitor_present|eld_valid|monitor_name|sad0_coding' "$f"; done
aplay -l
```

- Il nome del codec analogico (`Codec: Realtek ALC...`, `Vendor Id: 0x10ec....`) e quello HDMI (`0x80862809`).
- **Il monitor ha le casse?** Sull'`eld#2.N` del monitor: `monitor_present 1` **e** `eld_valid 1` con righe `sad0_*`.
  Molti monitor da ufficio non hanno altoparlanti (`eld_valid 0`): in quel caso IOAudioHDA non serve, si va dritti su
  AnathemaHDA.
- Prova del suono da Linux, volume basso, per sapere che prese e monitor funzionano prima di dare la colpa a macOS:
  `speaker-test -D plughw:0,0 -c 2 -t sine -f 440 -l 1` (prese) e
  `speaker-test -D hdmi:CARD=PCH,DEV=0 -c 2 -r 48000 -t sine -f 1000 -l 1` (HDMI, provare DEV=0, 1, 2).
- Il riassunto di «Rapporto hardware» della live dice già quale driver propone (ultima riga).

## 5. Sul PC vero: in che ordine

### 5.1 L'ordine delle prove

0. **macOS 27 senza audio, con i driver Intel che l'amico usa già.** Serve come base: se questo non parte, l'audio non
   c'entra. Annotare quanto ci mette ad arrivare alla scrivania.
1. **AnathemaHDA per prima** (salvo che all'amico interessi solo il monitor HDMI e il monitor abbia le casse). Motivi: è
   dentro Anathema e non aspetta nessun altro driver; è quella provata di più (QEMU con tre codec Realtek da fisso);
   non tocca la grafica, quindi non può disturbare il driver dello schermo; se l'ALC dell'amico è un 892/897 e resta muto
   sappiamo già dove guardare (bit 5 del coefficiente 7, A34). Collegare casse o cuffie all'**uscita verde sul retro**,
   poi provare le cuffie nel frontale.
2. **IOAudioHDA dopo**, se si vuole l'audio del monitor HDMI e il monitor ha le casse (punto 4). È la strada più delicata:
   aspetta il driver dello schermo di Tahoe (nel simulatore fino a 8 s) e lavora accanto a lui; nel simulatore, con
   l'esca, c'era stato un panic `AppleIntelFramebuffer::setPowerState ... timed out` (A22), sparito con la correzione di
   A25 ma mai visto su un PC vero. Se anche le prese della scheda madre suonano con IOAudioHDA, è la scelta che fa tutto.

Una prova alla volta, cambiando solo il caricatore (punto 5.2): il disco con macOS resta lo stesso.

### 5.2 Cambiare solo il caricatore, senza reinstallare (da verificare la prima volta)

Il disco scritto dalla guida ha nella prima partizione (EFI, a 20480 settori) le cartelle `EFI` e `anathema` copiate dal
caricatore (`m27/stick/stick.img`, passo `usb-caricatore` di `costruisci-in-alpine.sh`); la collezione dei driver sta lì,
non nel sistema. Dalla live, con l'area di lavoro aperta e il disco di macOS `/dev/sdX` (controllare con `lsblk` che
sia quello giusto):

```sh
W=/run/hml/anathema/alpine/work        # l'area di lavoro vista dalla live (sulla chiavetta completa è la sua partizione)
# prima di tutto, una copia del caricatore che funziona (senza audio)
cp "$W/m27/stick/stick.img" "$W/m27/stick/senza-audio.img"
# dopo aver rifatto il caricatore con l'audio da «Driver Intel», copiarlo nel disco già installato
cd "$(mktemp -d)" && export MTOOLS_SKIP_CHECK=1
mcopy -s -n -i "$W/m27/stick/stick.img" ::/EFI ::/anathema .
mcopy -s -o -i /dev/sdX@@20480 EFI anathema ::/
sync
```

La via ufficiale, più lunga ma già provata, resta: «Driver Intel» con la scelta voluta e poi «Installa» di nuovo (il
disco viene riscritto, quindi quello che c'è in macOS si perde).

## 6. Sotto macOS: che cosa leggere (solo testo)

Tutto in un file di testo su una chiavetta, niente schermate:

```sh
OUT=/Volumes/NOME_CHIAVETTA/audio-$(date +%H%M).txt
{
  sw_vers
  system_profiler SPAudioDataType                       # uscite: «Built-in Output»/«Line Out»/«Headphones» o «HDMI»
  ioreg -l -w0 | grep -E 'AnathemaHDA|IOAudioHDA|IOAudioEngine|IOAudioDevice|AppleGFXHDA' | head -80
  ioreg -r -n HDEF -l -w0 | head -60                    # il controller 00:1f.3 e chi lo ha preso
  kmutil showloaded --list-only 2>/dev/null | grep -i -E 'audio|hda'
  log show --last boot --style compact \
    --predicate 'eventMessage CONTAINS[c] "HDA" OR eventMessage CONTAINS[c] "IOAudio" OR sender CONTAINS[c] "Audio"' \
    | grep -v -i bluetooth | head -300
} >"$OUT" 2>&1
```

Le righe da cercare:
- con AnathemaHDA: il codec riconosciuto (nome Realtek), «skipping GPU audio function» per il codec HDMI (normale), le
  uscite create;
- con IOAudioHDA: «Intel framebuffer after N s» (ha trovato la grafica), oppure «no Intel graphics» (non l'ha trovata),
  e l'uscita «HDMI»;
- in tutti e due: nessun «panic», nessun «timed out» del driver dello schermo.

Prova del suono, volume basso: `afplay /System/Library/Sounds/Ping.aiff` e `say "prova audio"`, prima con le casse
sull'uscita verde, poi con le cuffie nel frontale (devono prendere il posto delle casse), poi l'HDMI. L'uscita si sceglie
in Impostazioni di Sistema → Suono, e lì si vede anche se c'è il microfono (ingresso rosa sul retro): annotare se c'è e se
la barra si muove parlando. Infine una sospensione (menu Apple → Stop) e un risveglio, e di nuovo `afplay`: dopo la
sospensione l'audio può tacere (noto in AnathemaHDA, e la sospensione su questi PC spegne solo lo schermo, A34).

Se resta muto ma macOS vede l'uscita: annotare il nome esatto del codec e quale uscita era scelta. Con ALC892/897 è il
caso del coefficiente 7 (A34); va proposto a chi segue Anathema, non si corregge qui.

## 7. Se l'audio blocca l'avvio: come tornare indietro

Dal più rapido al più lungo:

1. **Nel BIOS spegnere l'audio della scheda madre** («HD Audio Controller», «Azalia», «Onboard Audio»: Disabled). Il
   controller sparisce, nessuno dei due driver parte e macOS si avvia come senza audio. Per IOAudioHDA basta a volte
   spegnere solo l'audio HDMI della grafica, se il BIOS ha la voce. Poi riaccenderlo quando si torna sulla live.
2. **Rimettere il caricatore senza audio** nel disco (punto 5.2 con `senza-audio.img`), oppure dalla guida «Driver Intel»
   rifatto con «Niente audio, come finora» e «Installa» di nuovo.
3. «Togli i driver Intel dal caricatore» rimette il caricatore di prima di tutti i driver Intel (`stick.img.originale`).

Prima di ogni prova: annotare quale caricatore c'è (`cat /run/hml/anathema/alpine/work/m27/intel.txt`, ora con la riga
`audio=`).

## 8. Che cosa resta da sapere dal PC vero

- Il nome del codec analogico e se il codec HDMI 8086:2809 c'è (dalla live, punto 4).
- Se il monitor ha le casse (`eld_valid 1`): decide se IOAudioHDA serve.
- Se AnathemaHDA fa suonare l'uscita posteriore e le cuffie del frontale con il codec vero, e se il microfono si vede.
- Se IOAudioHDA trova la grafica su un PC vero e quanto aspetta, se suona sull'HDMI, se fa anche l'analogico e se il
  driver dello schermo resta tranquillo.
- Che cosa succede dopo la sospensione.
- Con queste risposte: il valore di `PREFER_HDMI`, e se valga la pena mettere i caricatori con l'audio nella chiavetta
  completa (input `audio` di `chiavetta-completa.yml`) per tutti.
