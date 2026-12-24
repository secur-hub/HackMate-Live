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
  `monitor=B|C`, `monitor-4k=on` (vedi sotto), `xres`, `yres`, `debug=on` (scrive ogni transazione AUX), `lspcon-locked=on` (prova: il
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

## Il monitor 4K (`monitor-4k=on`, proposta di A23, spento se non lo si chiede)

Per cfl e skl. Il monitor finto diventa un HDMI 2.0 da 3840x2160: modo preferito a 60 Hz (594 MHz, VIC 97), poi a 30 Hz
(297 MHz, VIC 95 e VIC HDMI 1) e 1920x1080; blocco HDMI a 340 MHz e blocco HDMI Forum a 600 MHz con SCDC. L'LSPCON in
PCON dichiara nel DPCD la porta HDMI con le capacità dettagliate e 600 MHz (senza, i915 la tiene a 300 MHz e sceglie i 30 Hz).
Il firmware accende sempre 1920x1080, con il CDCLK a 450 MHz (`cdclk-firmware=540|675` per cambiarlo). A ogni cambiamento una riga «modo: pipe A 3840x2160 (totale 4400x2250), 593999 kHz,
59.999 Hz, CDCLK 675000 kHz, DisplayPort 540000 kHz x4, ...», con l'orologio ricavato dalle DPLL (HDMI) o da LINK_M/N
(DisplayPort); vblank e `PIPEDSL` seguono il modo. Il monitor resta nero, con il motivo, se la frequenza dei punti supera
il CDCLK, se il collegamento DisplayPort non basta, se l'HDMI diretta (skl) o l'LSPCON in LS passano i 300 MHz.

Sempre con `monitor-4k=on` (A26), quando un driver cambia il CDCLK il simulatore lo racconta: «pcode: pronto al cambio
del CDCLK», «CDCLK: da 450000 a 675000 kHz (...), il pcode era pronto», «pcode: CDCLK a 675000 kHz, livello di tensione 3».
Avvisa con «ERRORE» se il cambio arriva senza la richiesta al pcode (`SKL_PCODE_CDCLK_CONTROL`, `PREPARE_FOR_CHANGE`) o se
la tensione detta dopo è troppo bassa, e dice se una pipe era accesa (i915 le spegne prima). Il registro e il pcode si
comportano come prima: è solo un racconto, per confrontare la sequenza di `HMLGraficaIntel` (`hml-cdclk=`) con quella di i915.

Con `modello=kbl` (A26) `monitor-4k=on` vale solo insieme a `esterno=B|C`: è il monitor esterno dietro la USB-C a essere
4K (la stessa EDID, dichiarata DisplayPort), il pannello interno resta com'è. `superficie=on` (spenta se non la si chiede)
scrive, per ognuna delle prime 16 immagini diverse di ogni schermo, quante pagine stanno nella memoria riservata (e dove),
quante nella RAM e quante senza GGTT: dice se il driver lascia l'immagine dello schermo nella memoria riservata.

`monitor-1440=on` (A29, spenta se non la si chiede, vale solo con `monitor-4k=on`): il monitor 4K offre anche 2560x1440 a
60 Hz (CVT a intervalli ridotti, 241,5 MHz), come descrittore in più nell'estensione CTA-861. Serve a vedere quale modo
resta quando il 4K non ci sta: con `modello=kbl,stolen=32` e la correzione dei 32 MB macOS accende 2560x1440, non 1080p.

`inventario=on` e `blitter=on` (F9, spente se non le si chiede, codice in `hml-igd-inv.h`). Con `inventario=on` il
simulatore conta, per ogni motore, i tipi di comando ricevuti e scrive righe «inv»: ogni 60 s i conteggi (MI_*, XY_*_BLT,
3DSTATE_*, 3DPRIMITIVE, GPGPU_WALKER, PIPE_CONTROL...), poi una riga per ogni blit, disegno o lavoro di calcolo diverso,
con le superfici (indirizzo, pagina fisica, formato, dimensioni, passo, tiling) e i kernel (indirizzo, lunghezza e
impronta FNV-1a, mai i byte). Ogni superficie si confronta con le immagini date al piano dello schermo: se è la stessa
memoria la riga dice «SCHERMO». Con `blitter=on` il simulatore esegue davvero `XY_SRC_COPY_BLT`, `XY_FAST_COPY_BLT` e
`XY_COLOR_BLT` nella memoria della macchina (GGTT o PPGTT del contesto), con tiling lineare, X e Y; Yf e Ys si contano e
basta. In `prova-igpu-macos` si accendono con l'input `simulatore` (per esempio `inventario=on,blitter=on`).

Con Linux 7.3 (i915), 23/12: cfl accende 3840x2160 a 60 Hz via LSPCON (DisplayPort 5,4 Gbit/s x4, CDCLK 675 MHz), skl
3840x2160 a 30 Hz in HDMI (i 60 Hz scartati, «CLOCK_HIGH»: 300 MHz al massimo), con e senza ROM.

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
