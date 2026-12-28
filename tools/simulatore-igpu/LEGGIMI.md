# Simulatore: finta grafica Intel Coffee Lake con LSPCON (hml-igd)

Un dispositivo per QEMU che si presenta come la grafica integrata dei NUC8 (Iris Plus 655, `8086:3EA5`) e imita
la parte schermo: registri, tabella video del BIOS (VBT) nella OpRegion, canali AUX e GMBUS, un convertitore
LSPCON sull'uscita B (parte in modo LS, come lo lasciano alcuni BIOS) e un monitor HDMI finto. Il monitor mostra
l'immagine solo se il segnale è coerente: LSPCON in LS con sorgente HDMI, oppure LSPCON in PCON con sorgente
DisplayPort e collegamento addestrato. Altrimenti resta nero e scrive il motivo («NESSUN SEGNALE: ...»).
La parte 3D è un motore «vuoto»: legge i comandi che il driver manda ai cinque motori (execlist come Gen9, con la
PPGTT a 3 o 4 livelli), esegue quelli con cui il driver si sincronizza (scritture in memoria, interruzioni, fine del
contesto nel buffer di stato) e salta il disegno. Il driver vede il proprio lavoro finire; le immagini 3D restano
vuote.

- `hml-igd.c` il dispositivo, `hml-igd-kbl.h` i dati del modello `kbl`; `applica.sh QEMU` li aggiunge ai sorgenti di
  QEMU (provato con QEMU 11.1.4).
- Opzioni: `modello=cfl|skl|kbl` (predefinito `cfl`, il NUC8; `skl` = HD 530 di un PC Skylake; `kbl` = portatile, vedi
  in fondo), `vbt=FILE` (per esempio il `vbt.bin` del rapporto della live di un NUC vero), `edid=FILE`,
  `lspcon=ls|pcon` (modo all'avvio, predefinito `ls`), `lspcon-vendor=0|1` (MegaChips o Parade),
  `monitor=B|C`, `xres`, `yres`, `debug=on` (scrive ogni transazione AUX), `lspcon-locked=on` (prova: il
  convertitore ignora il cambio di modo), `trace=on` (registri dello schermo), `trace-gt=on` (registri dei motori e,
  ogni 30 s, i registri letti più spesso e il lavoro fatto), `gt=off` (motori fermi), `gt-debug=on` (ogni
  comando e ogni scrittura del motore).
- Cambi di immagine (flip), con `PLANE_SURF` o `MI_DISPLAY_FLIP`: presi al vblank come sulla scheda vera, con
  `PLANE_SURFLIVE`, contatori e interruzione «flip done» se il driver la chiede. Righe «gt lavori schermo: ...» senza
  opzioni: al 1°, 10°, 100° indirizzo nuovo e un riepilogo ogni 30 s se ce ne sono stati. Provati solo con un QEMU finto.
- Coda dei motori: una richiesta per volta, la successiva quando il driver ha tolto l'interruzione di quella prima (al
  massimo 100 ms). Il CSB ha sei voci: con tre richieste insieme il puntatore tornava dov'era e il driver non vedeva
  finito niente. `GDRST` ora svuota la coda e fa ripartire il CSB dalla voce 0; ai primi quattro riavvii si scrivono gli
  ultimi 48 eventi («gt lavori riavvio: ...»: L mandato, C voce nel CSB, I interruzione, A interruzione tolta).
- `MI_REPORT_HEAD`: scrive fin dove è stato letto l'anello, parola 4 della pagina di stato (del contesto e del motore: quale
  delle due usi la scheda vera con le execlist non è verificato). Saltandolo, il driver di Apple credeva pieno l'anello dopo
  32 KB di comandi e riavviava il motore. `HEAD` conta i giri nei bit 31:21.
- `prove/gpu-prova.c`: nel sistema Linux di prova fa scrivere alla GPU tre numeri in memoria; atteso «PROVA GPU OK».
- `crea-sistema-prova.sh` e `prova-linux.sh`: la taratura con il driver i915 di Linux.

Taratura con Linux 7.3 (i915), 19 dicembre 2026: il driver legge la VBT dalla OpRegion («Port B ... LSPCON:1»),
trova il convertitore («LSPCON detected ... Vendor: Mega Chips»), lo legge in modo LS e lo porta in PCON, vede il
monitor sull'uscita (DP-1 collegato, 1920x1080) e accende l'immagine: sul monitor finto compare la console di Linux.
È il comportamento di Linux sui NUC8 veri.

Caso negativo (`lspcon-locked=on`): il driver di Linux non riesce a portare il convertitore in PCON («LSPCON mode
change to PCON failed», «Failed to probe lspcon») e l'uscita resta spenta, come su un PC vero con quel problema.

Motore vuoto con Linux 7.3, 20 dicembre 2026: i915 non dichiara più la GPU bloccata (prima la bloccava all'avvio
perché il lavoro di prova non finiva mai), registra i cinque motori (rcs0, bcs0, vcs0, vcs1, vecs0) e `gpu-prova`
scrive «PROVA GPU OK».

## La tabella video vera dei NUC8

`vbt-nuc8.sh CARTELLA` estrae la VBT dal BIOS Intel BE0087 dei NUC8 (NUC8i3BEx / i5BEx / i7BEx), che si trova
nell'archivio pubblico github.com/mackonsti/nuc8i7beh: un file di 4517 byte, «$VBT SKYLAKE», versione 228. Il file non
è nel nostro repository; lo script lo rifà. Si usa con `-device hml-igd,vbt=CARTELLA/vbt-nuc8.bin`.

Dice: uscita B DisplayPort/HDMI (DP++) con LSPCON, canale AUX B, piedino I2C 1; uscita C DisplayPort/HDMI senza
LSPCON, USB-C, AUX C, piedino 2. Con questa tabella il driver i915 di Linux, nel simulatore, trova l'LSPCON, lo porta in
PCON («Success: LSPCON init») e accende l'immagine sull'uscita B, come sul NUC vero.

## L'uscita accesa dal firmware («boot pipe»)

Su un NUC vero lo schermo di avvio è la grafica Intel stessa, accesa dal BIOS. `gop/` è il driver UEFI della finta
scheda (option ROM, Rust senza librerie): scrive il registro `FW_MODESET` della scheda, che accende l'uscita B come la
lascia il BIOS (pipe A, 1920x1080 a 60 Hz, piano lineare XRGB nella «memoria rubata» all'inizio dell'apertura;
DisplayPort se l'LSPCON è in PCON, HDMI se è in LS) e offre lo schermo ai programmi UEFI (GOP).
`crea-rom.py` lo impacchetta: `-device hml-igd,romfile=hml-gop.rom` e niente altra scheda video (`-vga none`).

Con Linux: il firmware UEFI disegna sul monitor finto, poi i915 trova «[CRTC:pipe A] hw state readout: enabled» e
«DDI B ... enabled, pipe A», l'LSPCON già in PCON, e usa «BIOS fb for initial console», come su un NUC vero.

## Il portatile Kaby Lake (modello=kbl)

Dell Latitude 5285: HD 620 `8086:5916`, pannello interno eDP 1920x1280 sull'uscita A con il transcoder EDP. I
registri vengono dalla lettura di i915; dal 23/12 i tempi del pannello (1350 righe in tutto, 168,48 MHz) e quello che lascia
il firmware sono quelli letti da un Latitude vero: tempi di accensione a 0, scaler acceso, luce al 50%. EDID e VBT sono
scritte da zero in `hml-igd-kbl.h`: non sono la copia di quelle vere (la VBT vera non si è potuta leggere).

- **Linux** (run `51197827331`): pannello acceso con immagine, con e senza ROM, 0 errori di i915.
- **macOS 27** (run `51203025392`, piattaforma `0x59160000`, senza Metal, processore AMD): schermo pieno e aggiornato per
  25 minuti, nessun panic. macOS imposta lui la luce al 100% (0xC8254 = 0x056C056C, periodo 1388 al posto dei 7500
  del firmware), ma tiene il pannello acceso dal firmware: spegnerlo e riaccenderlo resta da provare. Non provati: Metal,
  luce più bassa, `stolen=32` con macOS, sospensione.
- Linux con `stolen=32` e i dati veri del Latitude (23/12, `51231852355`): pannello acceso e motori a posto, con e senza ROM;
  con la ROM 10 ripetizioni su 10 sia a 32 sia a 64 MB. Nella prova prima (`51227469756`) `kbl-32-rom` si era bloccato una
  volta a un secondo dall'avvio, prima di i915, al cambio di orologio di Linux: non si è più ripetuto e la causa non è
  dimostrata. Per ricontare: `gh workflow run prova-simulatore-linux.yml --ref RAMO -f ripeti=10`.
- Solo con kbl, se il driver rimappa la GGTT sotto la memoria riservata, l'apertura la segue (a pezzi da 1 MiB). Con cfl e
  skl no: lì, senza ROM, lo schermo di Linux resta nero.

- `-device hml-igd,modello=kbl`: monitor sull'uscita A e 1920x1280 senza doverli dare. `vbt=` ed `edid=` valgono come
  sempre. `stolen=32` riserva 32 MB invece di 64, come fanno certi Dell.
- Senza ROM il pannello parte spento e lo accende il driver; con la ROM (`crea-rom.py ... 8086 5916`) lo accende il
  firmware.
- Il pannello risponde su AUX solo se alimentato (PP_CONTROL, acceso o VDD forzata); quando si spegne il collegamento va
  addestrato di nuovo. Le attese vere dell'alimentazione non sono imitate: tutto è immediato.
- «IMMAGINE» vuol dire segnale giusto, non pannello illuminato. La retroilluminazione ha una riga sua: «pannello:
  retroilluminazione accesa (P%)» oppure «SPENTA: sul PC vero lo schermo sarebbe nero».

## Audio HDMI/DisplayPort (audio=on, proposta di A22, 23/12)

Spento se non lo si chiede: senza `audio=on` la scheda è quella di prima. Con `audio=on` la grafica tiene i registri
audio dello schermo come la scheda vera (per ogni transcoder A-C: `AUD_PIN_ELD_CP_VLD` con «uscita audio accesa» e «ELD
valida», il buffer ELD di 21 parole in `AUD_EDID_DATA` con la posizione in `AUD_DIP_ELD_CTRL` che avanza da sola) e il
monitor finto dichiara gli altoparlanti (blocco audio PCM a 2 canali nell'EDID). `hml-hda.c` aggiunge:

- `hml-hda-hdmi`: il codec HDMI/DP della grafica Intel (`8086:280b`, `id=` per un altro), da mettere all'indirizzo 2 del
  collegamento HDA: piedini 0x05-0x07 = uscite B-D, convertitori 0x02-0x04, nodo 0x08 dei verbi Intel (tutti i piedini,
  DisplayPort 1.2 con una voce per pipe). Presenza e ELD li prende dalla grafica. Il suono arriva all'`audiodev` solo se
  un piedino acceso lo porta a un'uscita con immagine e audio accesi dal driver grafico; altrimenti silenzio e una riga
  «AUDIO MUTO: motivo». Ogni 5 s di suono una riga con quanto ne è arrivato e il picco.
- `hml-hda-a170`, `hml-hda-9d71`, `hml-hda-9dc8`: il controller HDA di QEMU con l'ID del chipset (PC Skylake, portatili Kaby
  Lake, NUC8). Con l'ID di QEMU Linux non lega l'audio a i915.

- Più convertitori sullo stesso flusso (IOAudioHDA ne mette uno per piedino) ricevono gli stessi campioni, come sul codec
  vero: legge il flusso solo il primo, gli altri danno silenzio alla loro voce di QEMU (una voce ferma blocca il mixer di
  QEMU e con lui il flusso: lo si vedeva sotto macOS e con `audio-prova` e `hml_specchio=1`, che copia il flusso sugli altri
  due convertitori).
- `hml-pci-esca` (solo prove): un dispositivo PCI Intel di classe schermo vuoto, `8086:0bad`. macOS lo registra subito, mentre
  la grafica vera resta «occupata» finché il suo driver non ha finito di partire (circa 96 s qui): serve a mostrare che
  IOAudioHDA, che all'avvio cerca la grafica Intel, la manca per questo. Su un PC vero non c'è (macOS ci attacca IONDRVFramebuffer).

Uso: `-device hml-igd,...,audio=on -audiodev wav,id=a0,path=hdmi.wav -device hml-hda-a170,id=hda,addr=1b.0
-device hml-hda-hdmi,bus=hda.0,cad=2,audiodev=a0`. Per Linux: `HML_AUDIO=1 crea-sistema-prova.sh` (moduli audio e
`prove/audio-prova.c`, che suona 3 s di un tono di 1000 Hz) e `HML_EXTRA="..." prova-linux.sh`.

Con Linux 7.3 (i915 + snd_hda_intel), 23/12, skl e cfl: «HDA Intel PCH» legata a i915, codec «Intel Kabylake HDMI», ELD
del monitor finto valida (HDMI su skl, DisplayPort su cfl, dove passa dall'LSPCON), il tono suonato su `pcmC0D3p` arriva
all'uscita di QEMU (1000 Hz, picco come scritto). Linux 7.3 non scrive più la ELD nei registri della grafica (la passa al
driver audio direttamente): accende solo l'uscita audio. Non imitati: codec che non risponde con il power well 2 spento,
piedini nascosti col bit 0 del nodo 0x08 spento, formati diversi da 16 bit, InfoFrame audio (si tengono e basta).

## Codec analogico Realtek da PC fisso (hml-hda-realtek, H2, 25/12)

Spento se non lo si mette: `hml-hda-realtek.c` è un dispositivo a parte (lo aggiunge `applica.sh`). Imita il codec
analogico di un PC fisso Skylake (ALC887, ALC892, ALC897, ALC662, ALC1150, ALC1220, con l'ID vero), all'indirizzo 0
dello stesso controller del codec HDMI (`hml-hda-hdmi` all'indirizzo 2), come sul PC di un amico:

    -audiodev wav,id=a1,path=linea.wav -device hml-hda-a170,id=hda,addr=1b.0
    -device hml-hda-realtek,bus=hda.0,cad=0,audiodev=a1,modello=alc892[,muto-coef7=on][,prese=14:1b][,uscita=0x14]
    -device hml-hda-hdmi,bus=hda.0,cad=2,audiodev=a0      (facoltativo, con hml-igd,audio=on)

- Nodi come i codec veri: DAC 0x02-0x05, S/PDIF 0x06, ADC 0x08/0x09, mixer 0x0b-0x0f e 0x22/0x23, piedini 0x14-0x1f
  con le configurazioni tipiche di una scheda H110/Z170 (sei prese dietro con ALC892/1150/1220, tre con ALC887/897/662),
  EAPD su 0x14, 0x15, 0x1b, presenza delle spine (`prese=14:1b`: i due punti, perché la virgola separa le opzioni di
  `-device`; anche a macchina accesa con `qom-set`), nodo 0x20 dei
  coefficienti (indice che avanza da solo).
- All'`audiodev` arriva quello che sentirebbero le casse sulla presa `uscita=` (predefinita la verde 0x14): solo se piedino,
  mixer, DAC e flusso sono accesi davvero; il volume del DAC è applicato. Righe «SUONO: pin 0x14 ...» o «AUDIO MUTO: motivo».
- `muto-coef7=on`: il coefficiente che Linux tocca all'avvio (`alc_fill_eapd_coef`: 7 bit 5 su ALC892/897, 7 bit 1 su
  ALC1150/1220, 4 bit 10 sull'ALC662) parte acceso e tiene muta l'uscita finché il driver non lo spegne e accende l'EAPD.
  `vendor-id=` cambia solo l'ID (per esempio un ALC892 che si presenta come ALC887, che Linux non corregge: caso negativo).
- Con Linux 7.3 (25/12, in locale, TCG): «Codec: Realtek ALC892» accanto a «Intel Kabylake HDMI» sulla stessa «HDA Intel
  PCH», `audio-prova -a` suona su `pcmC0D0p` e il tono di 1000 Hz arriva intero all'uscita (e quello HDMI all'altra); con
  `muto-coef7=on` Linux spegne il bit 5 («0x0020 -> 0x0000») e suona; con `vendor-id=0x10ec0887` il bit resta e l'uscita è
  muta, come previsto.

## Wi-Fi 9560 del NUC8 nella prova macOS (rete=wifi9560, F27b, 27/12)

Spento di base. Non è un dispositivo nostro: è `iwl-9560` del QEMU di Anthem (destinal/anthem-qemu, `hw/net/iwl-9000.c`,
arrivato con la sua pull request 4, commit `4b625fb`), già nel commit fissato da `tools/ricerca-desktop/a39/Dockerfile`.
Imita la Wireless-AC 9560 integrata dei NUC8 (8086:9df0, sottosistema 0034, radio JF2) con due reti finte, `anathema-open`
(aperta) e `anathema` (WPA2, password `anathema`); il firmware di Intel non gira, il modello prende quello che il driver
gli manda (itlwm: `iwm-9000-46`, dentro il kext) e risponde come lui. Con `rete=wifi9560` `prova-igpu-macos.yml` fa la
chiavetta con `HML_RETE=wifi` come la live sul NUC8, scrive la rete `anathema` sul disco (come dopo la domanda della guida)
e mette la scheda a 00:04.0, con `debug=on` (righe «iwl-9000: [tempo] ...»: firmware, scansione, associazione, chiavi) e
`-d guest_errors` (righe «iwl-9000: BAD: ...» quando il driver fa una cosa che la scheda vera rifiuterebbe), più la
82574L finta (e1000e) al posto della I219-V. Nei registri solo righe di testo e numeri (`conta-rete.py wifi.pcap`).

Prima prova (52184278541, 27/12): itlwm riconosce la 9df0, carica `iwm-9000-46` e il firmware INIT risponde «alive»,
ma la lettura della NVM fallisce («failed to read nvm», «attach failed», nessun panic): il modello accetta i comandi solo
nel gruppo LONG_GROUP (1), come Linux, mentre itlwm li manda nel gruppo 0 con l'intestazione corta (come iwm di
OpenBSD); il firmware vero tratta i due gruppi allo stesso modo. Seconda prova (52193832716, 28/12, con il gruppo 0
corretto): NVM letta, «attach succeed», indirizzo e versione del firmware (46.4e1ceb39.0); poi all'accensione
dell'interfaccia il modello manda i risultati della calibrazione insieme alla risposta al comando, itlwm comincia ad
aspettarli solo dopo, aspetta 2 secondi e spegne la scheda. Il firmware vero calibra per un po'. `iwl-9000-itlwm.patch`
(applicato da `iwl-9000-itlwm.sh`, solo quando il Dockerfile di a39 riceve `HML_IWL_ITLWM=1`, cioè con
`rete=wifi9560`) fa le due cose come il firmware vero: gruppo 0 uguale a LONG_GROUP, risultati 30 ms dopo.
Terza prova (52202422532, 28/12, con le due correzioni): calibrazione INIT finita, immagine di lavoro caricata (paging,
PHY DB, contesti PHY), poi itlwm si ferma a «could not init LAR (error 5)»: senza `lar=on` il modello risponde a
MCC_UPDATE_CMD solo con lo stato. Le schede vere hanno il LAR acceso: `rete=wifi9560` ora mette `lar=on`.
Quarta prova (52211423044, 28/12, con `lar=on`): questa volta itlwm si è fermato prima, durante il caricamento del
firmware INIT (dopo il primo pezzo il modello ha alzato l'interruzione, itlwm non ha mandato il secondo né scritto
«failed to load»); nelle prove 2 e 3 lo stesso punto era passato con lo stesso codice, quindi sembra una gara
saltuaria fra itlwm e il modello che risponde subito. Da capire alla prossima prova (al massimo 4 per agente: finite).
In tutte e quattro: collezione costruita (34 MB, nessun simbolo aperto in itlwm), macOS parte, nessun panic, la rete
via cavo (82574L al posto della I219-V) prende l'indirizzo e naviga.
