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

## La UHD 620 dei NUC8 (modello=cfl-gt2, F28a, ramo `prova/f28a`)

Alcuni NUC8 della serie BE (stessa scheda madre dei NUC8 con la Iris Plus 655, HDMI 2.0 con il convertitore LSPCON) hanno
la UHD 620 Coffee Lake-U GT2, 8086:3EA9. Con `modello=cfl-gt2` la finta grafica è come `cfl` (tabella video del NUC8,
LSPCON sull'uscita B, monitor HDMI), ma con l'identità 3EA9 e i fusibili di una GT2: una slice, tre subslice da 8 EU =
24 EU (come la HD 530 e la HD 620). Di base resta `cfl`. La eDRAM della Iris Plus 655 il simulatore non la imita in
nessun modello, e il chipset (Cannon Point-LP sui NUC8 veri) resta quello di QEMU, come per la 3EA5. La ROM della
scheda (`gop`) accetta anche 3EA9. In `prova-igpu-macos` si sceglie con `modello=cfl-gt2`: la chiavetta è quella di
`cfl` e HMLGraficaIntel presenta la scheda ai driver di Tahoe come 3E9B (UHD 630 GT2 dei Mac mini 2018).

## La UHD 630 dei PC fissi (modello=cfl-desktop, F30, ramo `prova/f30`)

I PC fissi Coffee Lake e Coffee Lake Refresh (per esempio i mini PC per ufficio con i5-8500T o i7-8700T) hanno la UHD
630 GT2, 8086:3E92 (anche 3E98 e 3E91), senza il convertitore LSPCON dei NUC8: le prese DisplayPort sono collegate
direttamente alla grafica e una eventuale HDMI è nativa. Con `modello=cfl-desktop` la finta grafica ha l'identità 3E92 e i
fusibili di una GT2 (24 EU, come `cfl-gt2`), niente LSPCON e una tabella video finta da PC fisso: uscite B e C
DisplayPort con il doppio modo (DP++), D solo HDMI (come la porta «flex» di molti mini PC), piedini del chipset Cannon
Point. Il monitor è DisplayPort, sull'uscita B (con `monitor=C` sulla C), con un'EDID da monitor DisplayPort: solo il
blocco base (ingresso DisplayPort, RGB 4:4:4), senza l'estensione CEA con il blocco HDMI e i formati YCbCr degli
altri modelli (con quella il driver CFL di Tahoe sceglieva YCbCr 4:4:4 e lo rifiutava su DisplayPort). La ROM della scheda (`gop`) accetta anche
3E92. Di base resta `cfl`. In `prova-igpu-macos` si sceglie con `modello=cfl-desktop`: la chiavetta è quella di `cfl`
con la piattaforma da PC fisso 0x3E9B0007 (se l'input `piattaforma` è vuoto); il passo che conta gli ID nei driver di
Tahoe conta anche 3E92, 3E98 e 3E91 e mostra i numeri delle piattaforme da fisso nel driver dello schermo.

## Disegno 3D di prova (disegno-3d=on, spento di base)

Il motore 3D è «vuoto»: con Metal la scrivania la compone `CompositorMetal`, ma senza esecuzione degli shader lo
schermo restava nero. Con `disegno-3d=on` (file `hml-igd-3d.h`) il simulatore segue lo stato 3D di Gen9 e a ogni
`3DPRIMITIVE` disegna sul render target vero senza eseguire le istruzioni EU («emulazione ad alto livello»):

- dello shader dei pixel legge solo i messaggi SEND/SENDS: quale binding table è il render target, quali texture e
  sampler legge, se legge un buffer; da lì il disegno è «texture», «colore» (dai vertici o dalle costanti) o
  «riempimento» (vertici tirati dal VS, colore da un buffer: il clear di Metal);
- le posizioni vengono dal primo elemento dei vertici: Core Animation le dà in punti dello schermo e il VS le moltiplica
  per una matrice 2/L, -2/A, -1, 1 nelle costanti (3DSTATE_CONSTANT_VS), che il simulatore cerca da solo;
- riempie triangoli e rettangoli con il campionamento al punto più vicino, il blend del BLEND_STATE, tiling lineare,
  X e Y, i formati a 8 e 10 bit e quelli a mezza precisione; i fast clear di Gen9 riempiono con il colore a un bit.

Le texture (sfondo, finestre) arrivano con `XY_FAST_COPY_BLT` sul bcs: insieme serve `blitter=on` (di F9, file
`hml-igd-inv.h`, preso da `prova/f9`). Nel registro solo numeri: comandi più usati, forma dei kernel (hash, byte, nomi
delle istruzioni), i primi disegni, un riepilogo ogni 60 s, e con il monitor i colori diversi e i più frequenti.
`prove/prova-3d.c` prova il file fuori da QEMU. In `prova-igpu-macos` si passa con l'input `simulatore`
(per esempio `disegno-3d=on,blitter=on`).

Opzioni in più (F12, ramo `prova/f12`, tutte spente di base; servono con `disegno-3d=on`):

- `attribuzione=on`: per ogni immagine grande (lo schermo e quelle di composizione) ricorda chi ha scritto ogni punto
  («scrittore» = impronta del PS + modo di disegno + formato della texture) e ogni 60 s scrive righe `a3d` con le
  percentuali, il colore a 4 bit di ogni scrittore, chi aveva scritto la sua texture (un altro scrittore o il blitter)
  e le pulizie veloci. Solo numeri.
- `profondita=on`: test di profondità e di stencil sui buffer veri (3DSTATE_DEPTH_BUFFER, STENCIL_BUFFER in tiling W,
  WM_DEPTH_STENCIL, WM_HZ_OP con CLEAR_PARAMS) e niente colore se 3DSTATE_PS_BLEND dice che il PS non ha un RT
  scrivibile.
- `copia-immagini=on`: i disegni con le posizioni tirate dal VS che leggono una texture uguale al render target (stesso
  formato, tiling e passo) sono le copie di WindowServer fra le immagini dello schermo: si copia il rettangolo di
  taglio (fuori dalle zone cambiate le due immagini sono già uguali).
- `sfumature=on`: una texture Nx1 con coordinate da -1 a 1 è un gradiente radiale (distanza dal centro).
- `texture-colore=on`: se il PS campiona più texture, il colore viene dalla prima a 4 canali che non è Nx1 (non dalla
  maschera di rumore R8 o dalla tabella del gradiente).
- `maschere=on`: le texture a un canale (R8, A8, R16) sono la copertura del colore dei vertici (o delle costanti).
- `pulizia-gen9=on`: il colore delle pulizie veloci dalle DW12-15 della superficie (Skylake), non dai bit della DW7.
- `yuv=on`: un PS che campiona [0] R8 (o R16) e [1] R8G8 (o R16G16) legge un video a due piani (luminanza e
  crominanza, come lo sfondo animato 3840x2160 della scrivania): si converte in RGB con BT.709 (16-235).
- `lettura-rt=on` (non ancora provata con macOS): un PS che legge il render target (messaggio della render cache di
  tipo 1101b) fa il blend da sé; con il blend spento si disegna come «sopra» premoltiplicato. Nel registro i kernel
  dicono quante «letture RT» hanno.

Con macOS (F12, run `51710733540`): le opzioni che servono sono `copia-immagini=on` (senza, le immagini dello schermo
restano a un vecchio contenuto: il bianco o il nero) e `yuv=on` (lo sfondo è un video 3840x2160 a due piani);
`texture-colore=on` in quella run ha peggiorato le cose (ha preso una texture di rumore 32x32 per il PS del gradiente).

## Shader veri (eu=on, spento di base)

Con `eu=on` (file `hml-igd-eu.h`, accende anche `disegno-3d`) ogni `3DPRIMITIVE` prova prima la strada vera: i vertici
come il VF, il vertex shader eseguito davvero (SIMD8, scrittura della VUE con i messaggi URB), la posizione con la
viewport, triangoli e RECTLIST a gruppi di 2x2 punti, il pixel shader eseguito davvero (SIMD8/16/32, carico di Gen9 con
baricentriche, costanti e piani per `pln`) con i messaggi del campionatore, le letture di dati e la scrittura del render
target con il blend. Le istruzioni compatte si espandono con le tabelle di Gen8/Gen9; i kernel si decodificano una volta
sola, per impronta. Se manca un'istruzione o un messaggio il disegno torna alla strada di `disegno-3d` e il motivo si
conta: righe «d3d eu» con i kernel eseguibili o no, i motivi dei ritorni, l'inventario di che cosa manca (numero di
kernel), le istruzioni e i messaggi eseguiti, il tempo. `prove/prova-eu.c` prova l'interprete fuori da QEMU con kernel
scritti a mano (nessun kernel di macOS); con `PROVA_EU_TEMPO=1` misura un disegno 1920x1080. Esempio per
`prova-igpu-macos`: `simulatore=eu=on,blitter=on,inventario=on`.

## Shader veri insieme alle opzioni di F12, e immagini dello schermo cifrate (F14, ramo `prova/f14`)

Il ramo unisce `eu=on` (F13) con le opzioni di F12. Con `eu=on` le opzioni di disegno di F12 (`copia-immagini`, `yuv`,
`maschere`, `lettura-rt`, `profondita`, `sfumature`, `texture-colore`, `pulizia-gen9`) valgono solo per i disegni che
tornano alla strada di `disegno-3d` (per tempo, kernel senza EOT, istruzioni che mancano): quando il VS e il PS sono
eseguiti davvero, le copie con le posizioni del VS, il video a due piani e le letture del render target li fanno gli
shader stessi. Restano spente di base e separate; `texture-colore` è da non usare.

`attribuzione=on` conta anche i disegni degli shader veri: hanno uno scrittore di tipo 6, «shader veri (eu)», con i
punti scritti sul render target e i colori più frequenti, come gli altri scrittori (righe `a3d`).

`salva-schermo=PERCORSO` (spento di base): il simulatore scrive in file PPM (P6, grezzi) l'immagine del piano che il
monitor mostra: `PERCORSO-05min.ppm`, `-10min`, `-15min`, ... ogni 5 minuti, e `PERCORSO-ultima.ppm` riscritta al
massimo ogni 30 secondi quando il contenuto cambia (resta l'ultima prima dello spegnimento). Nel registro vanno solo il
nome, le misure e la dimensione del file. **Le immagini sono di macOS: non si pubblicano mai in chiaro.** In
`prova-igpu-macos` si accende con l'input `salva_schermo=si` (F17): alla fine i PPM diventano PNG sulla macchina della
prova e finiscono, con un `LEGGIMI.txt` che spiega come aprirli, in uno zip cifrato **AES-256** (7z `-mem=AES256`, mai
ZipCrypto) con la password `CHIAVE_PERSONALE`; i file in chiaro (PPM e PNG) si cancellano e si carica soltanto l'artifact
`PERSONALE-cifrato-schermo-simulato-<run>` (7 giorni) con dentro il solo zip. Nel registro restano il nome, i byte, lo
sha256 e il metodo di ogni file dello zip (deve essere «AES-256»). Si apre con doppio clic e password: su Windows con
7-Zip, sul Mac con Keka o The Unarchiver (l'Utility Archivio non apre gli zip AES), sul telefono con un'app che apra gli
zip AES (per esempio iZip o Documents su iPhone, ZArchiver su Android). Oltre alle immagini ogni 5 minuti c'è
`giroN-prima-di-spegnere.png`, preso dal monitor di QEMU 45 secondi prima della fine del tempo (o subito prima di spegnere
dopo un panic); da F17 l'«ultima» non si sovrascrive più con un piano a 0 o tutto spento.

Il vecchio modo di F14 resta con `salva_schermo=openssl`: tar, zstd e openssl, da aprire con

    openssl enc -d -aes-256-cbc -pbkdf2 -iter 200000 -in schermo-simulato-RUN.tar.zst.aes | zstd -d | tar -xf -

(la chiave la chiede openssl). Esempio: `simulatore=eu=on,blitter=on,attribuzione=on` con `salva_schermo=si`. Con
`eu=on` meglio non accendere le opzioni di disegno di F12 (`copia-immagini`, `yuv`, `maschere`, `lettura-rt`, ...):
insieme fanno disegnare WindowServer circa 200 volte di meno; il workflow lo segnala con un avviso.

Esito delle run di F14 (cfl tranne dove detto, `si-iop`, copia `51178794578`, 25 min, tutte riuscite e senza panic):

- `51771022554`, `eu` con le opzioni di F12: solo 1.460 3DPRIMITIVE in 24 min (91% con gli shader veri), schermo
  grigio uniforme (999=100%), cambiato 3 volte;
- `51771031381`, skl, come sopra: 1.416 3DPRIMITIVE, 20 colori, bbb=66% aaa=29% f00=1%;
- `51778785277`, solo `eu=on,blitter=on,inventario=on` (come F13): 268.050 3DPRIMITIVE, fff=97% come in F13;
- `51787595552`, `eu=on,blitter=on,attribuzione=on`: 246.104 3DPRIMITIVE, bbb=96%, 141 colori, f00=1%.

Con le opzioni di disegno di F12 insieme a `eu=on` WindowServer disegna circa 200 volte di meno (da capire quale
opzione); con `attribuzione=on` da sola no. Il colore di fondo cambia da una run all'altra (fff, bbb, 999) ma è sempre
un fondo chiaro quasi uniforme scritto da un solo disegno a tutto schermo; le immagini sono negli artifact cifrati.

## Schermata di accesso intera: tempo, kernel lunghi, livelli mip (F18, ramo `prova/f18`)

Nella run `51938901070` (F17, skl, `eu=on,blitter=on,attribuzione=on`) lo schermo era nero al 97% con il riquadro
dell'utente rosso. L'attribuzione dice perché: gli scrittori che danno il nero con alfa 0,2 (`0003`) e il rosso
(`f00f`) sono disegni tornati alla strada di disegno-3d (tipo «texture», non «shader veri»), quasi tutti per il tempo
(«oltre il 60% del secondo», 13.135 disegni). Lo stesso PS eseguito davvero dà invece i grigi della foto sfocata
(scrittore n.49 contro n.74: stesso PS `1e598fc428e452d9`). In più tre PS grandi (sfocatura, 9 campioni) superano i
16 KB e non si eseguono («kernel senza EOT», «salto fuori dal kernel»). Opzioni nuove, tutte spente di base (valgono
solo con `eu=on`):

- `eu-tempo=N`: percentuale di ogni secondo oltre la quale i disegni tornano a disegno-3d (60, come prima); con 100
  i disegni restano sempre agli shader veri e non c'è nemmeno la protezione del 95% (QEMU può fermarsi qualche
  secondo per un fotogramma);
- `eu-kernel=N`: byte di kernel letti (16384 come prima, al massimo 262144);
- `eu-lod=on`: livelli mip delle texture 2D di Gen9 (posizioni dei livelli con HALIGN/VALIGN, fette dell'array con
  QPitch), LOD dalle derivate del 2x2 per sample/sample_b/sample_d, LOD dal messaggio per sample_l, livello 0 per
  sample_lz, bias di SAMPLER_STATE, Min/Max LOD, filtro mip NONE/NEAREST/LINEAR (trilineare), Surface Min LOD e MIP
  Count, `ld` e `resinfo` al livello chiesto, render target a un LOD > 0 o in una fetta.

- `eu-traccia=HASH:HASH` (fino a 8 hash, separati da `:`): i primi due thread di quei PS (hash del kernel o quello
  delle righe a3d) scritti istruzione per istruzione, righe `eu traccia`: ingressi, primi due canali di ogni
  destinazione, messaggi con il payload e la risposta, stato del campionatore e della texture, scrittura RT (solo
  numeri e nomi delle istruzioni);
- `eu-salti=on`: jmpi con il salto in un registro; un'istruzione che non si sa decodificare non ferma più tutto il
  kernel ma solo il thread che la esegue davvero (prima il disegno tornava a disegno-3d, che per il riquadro
  dell'utente dava il rosso).

Riga nuova nei riepiloghi: `d3d eu NNs: F18: ...` con le opzioni, le texture con più livelli, le campionature oltre il
primo livello (per livello), i formati letti e quelli con i canali scambiati (SCS diversi da R, G, B, A). Prova fuori
da QEMU: `prove/prova-eu.c` (livelli, LOD, trilineare, Surface Min LOD, MIP Count, RT a LOD 1, SCS su R8, eu-tempo,
eu-kernel, eu-traccia, eu-salti). Esempio: `simulatore=eu=on,blitter=on,attribuzione=on,eu-tempo=100,eu-kernel=65536,eu-lod=on,eu-salti=on`.

Esito delle run di F18 (skl, `si-iop`, copia `51178794578`, 25 min, `eu=on,blitter=on,attribuzione=on,eu-tempo=100,
eu-lod=on` più quanto detto; tutte riuscite, CompositorMetal, nessun panic; immagini solo negli artifact cifrati):

- `51955542356`, `eu-kernel=65536`: ritorni a disegno-3d da 13.534 (F17) a 705; schermo acceso al 97%, 738 colori
  (111=4% c97=3% b98=3%): lo sfondo sfocato c'è (PS `d40baf971bf0ae45`, video 3840x2160 R8 + R8G8); resta il
  riquadro rosso (f00 1%);
- `51962658388`, `eu-kernel=262144`, `eu-traccia`: 674 ritorni; questa volta lo sfondo non arriva sullo schermo
  (fondo bianco fff=97%, f00=1%), la traccia non parte (variante SIMD16 con un altro hash, corretto dopo);
- `51970356183`, `+eu-salti=on`: 342 ritorni (solo «kernel senza EOT»), il rosso sparisce; fondo ancora bianco;
- `51977808336`, come la precedente: 84 ritorni, schermo acceso al 95%, 575 colori (000=4% 111=3% a86=3%), sfondo
  sfocato e niente rosso.

Il rosso veniva da disegni tornati a disegno-3d (prima per il tempo, poi per un'istruzione decodificata fuori dal
codice). Con gli shader veri il PS `83899768ce90a016` (riquadro dell'utente, texture B10G10R10A2 305x115 vuota,
costanti dei buffer 1 e 2 di 3DSTATE_CONSTANT_PS) scrive (2, -1, -1, 1) e il PS che lo compone (`e675f18529d79c65`)
spegne tutti i canali: il riquadro ora non si vede, né rosso né giusto. Lo sfondo a volte non arriva (2 run su 4).

## Riquadro dell'utente: maschere sr0/ce0 e chi scrive le superfici (F20, ramo `prova/f20`)

La traccia di F18 (run `51970356183`) del PS `e675f18529d79c65`, che compone il riquadro dell'utente sullo schermo,
mostra come spegne tutti i punti: all'inizio `mov(1) f0.0 = ...` dà 0, poi `not(1) f0.0` dà `0xffff`, alla fine
`not(1) f1.0` dà 0 e la scrittura del render target, con il predicato su f1.0, parte con la maschera 0. È la maschera
dei punti vivi di un PS con discard, che il compilatore prende dalla Dispatch Mask (`sr0.2`): l'interprete leggeva
`sr0` e `ce0` sempre come zero. Il PS `bb8180d3e7d8b8c3` invece è giusto: è una pulizia a nero (`0xff000000`) di
un'immagine 1920x1080 BGRA vista come R32G32B32A32_UINT 480x1080, con l'attributo costante preso bit per bit.

Opzioni nuove, spente di base (solo con `eu=on`):

- `eu-maschere=on`: `sr0.2` = Dispatch Mask (per il PS i punti accesi, senza i punti d'aiuto dei subspan; per il VS
  i vertici mandati), `sr0.3` = Vector Mask (i canali mandati), `ce0` = i canali attivi, aggiornato a ogni
  istruzione (PRM vol. 7, «ARF Registers»). Le scritture restano senza effetto.
- `eu-superficie=FMT:FMT` (fino a 8 formati, esadecimali, per esempio `0xd1:0x84`): righe `eu traccia superficie`
  per i render target e le texture di quei formati (base, misure, tiling, aux): ogni disegno che li scrive (PS, shader
  veri o strada di disegno-3d, punti scritti, punti non zero, primo e ultimo valore), la prima lettura di ogni
  disegno (canali, non zero, primo valore), le copie del blitter verso una base già vista; nel riepilogo la riga
  `d3d eu NNs: F20:` con le letture dei registri ARF nei kernel decodificati (`sr0`, `ce0`, ...) e i totali per
  superficie. Solo numeri. In più una storia di tutte le superfici scritte (render target di ogni 3DPRIMITIVE, anche
  pulizie veloci, risoluzioni e disegni senza PS; destinazioni del blitter, anche le copie non eseguite col motivo),
  per indirizzo e pagina fisica: quando una superficie seguita si vede per la prima volta, una riga dice chi l'aveva
  già scritta prima (stesso indirizzo o stessa pagina fisica) o «nessuna scrittura prima». Per ogni copia del blitter
  (le prime 40) il numero del 3DPRIMITIVE di quel momento e i byte non zero della sorgente e della destinazione dopo la
  copia; una riga quando un render target scrive su una pagina fisica copiata prima dal blitter; i 3DPRIMITIVE che
  seguono (6) ogni disegno su un render target di un formato seguito (render target, PS, texture campionate), per
  vedere dove va il contenuto.

La traccia `eu-traccia` scrive ora anche da dove leggono le sorgenti (`s0 r1.28`, `s0 arf 0x70.8`, immediati) e i
flag f0/f1 dopo ogni istruzione. Prova fuori da QEMU: `prove/prova-eu.c` (un PS che parte da `sr0.2` e scrive con il
predicato: con l'opzione spenta nessun canale, con `eu-maschere=on` i punti accesi; `eu-superficie` sul render target
della prova). Esempio: `simulatore=eu=on,blitter=on,attribuzione=on,eu-tempo=100,eu-kernel=262144,eu-lod=on,eu-salti=on,eu-maschere=on,eu-superficie=0xd1:0x84`.

## Riquadro dell'utente: pagine da 64 KiB, kernel oltre 256 KB e vertici NaN (F21, ramo `prova/f21`)

Opzioni nuove o cambiate, spente di base:

- `ppgtt-64k=on`: con il bit IPS (11) di una PDE la tabella delle pagine resta di 512 voci e l'hardware Gen9 usa la
  voce `16*k` per la pagina da 64 KiB numero `k = VA[20:16]`. È quello che fa i915 (`gen8_ppgtt_insert_huge` scrive
  tutte le voci da 4 KiB e mette `GEN8_PDE_IPS_64K`; il selftest `scrub_64K` cancella le voci che non sono multiple
  di 16 e la GPU vera continua a funzionare). La forma compatta a 32 voci (`VA[20:16]`) è solo di Xe-HP
  (`GEN12_PDE_64K`). Il simulatore leggeva la voce `k`: due pagine virtuali sulla stessa pagina fisica, o una voce
  vuota. Righe `gt pagine64k` (traduzioni, quante con la voce vecchia diversa, le prime 12 differenze). Il percorso
  della PPGTT è ora in `hml_pt_walk` (fra `INIZIO-PT` e `FINE-PT`), provato da `prove/prova-ppgtt.c`:
  `sed -n '/INIZIO-PT/,/FINE-PT/p' ../hml-igd.c > /tmp/q/pt-walk.h && cc -Wall -Wextra -I/tmp/q -o prova-ppgtt prova-ppgtt.c && ./prova-ppgtt`.
  Con macOS sulla HD 530 simulata nessuna PDE ha il bit IPS (run `52030212213` e `52037882287`: zero traduzioni da
  64 KiB): la correzione è giusta ma non spiega il riquadro.
- `eu-kernel` fino a 4194304 (prima al massimo 262144; con valori fino a 262144 non cambia nulla). Il PS
  `a4e76b53055a78be` di WindowServer (89 campionature, salti con `jmpi`) è lungo 681344 byte con il primo EOT a
  416136: con 256 KB non aveva l'EOT e tutti i suoi disegni tornavano a disegno-3d senza scrivere un punto (è lui che
  mette sullo schermo, a 1920x1080 e 1920x64, le texture 0x84/0xc0 del riquadro). La tabella delle istruzioni cresce
  man mano oltre le 32768. Attenzione: con `eu-tempo=100` questo PS tiene QEMU occupato così a lungo che `timeout`
  non lo ferma più (run `52044570897`, annullata dopo un'ora): con `eu-kernel` oltre 262144 usare `eu-tempo` < 100.
- `eu-traccia`: per un kernel seguito che non si esegue, righe `eu traccia kernel` (pagine lette, tradotte o no, a
  zero, la prima istruzione con l'opcode 0 e le 16 prima); per ogni disegno di un PS seguito (i primi 8) una riga
  `eu traccia disegno` (vertici sullo schermo, triangoli, thread PS, punti scritti, taglio, render target per bti);
  nei primi 2 disegni anche il primo thread del VS (costanti, attributi, istruzioni, scrittura URB).

Che cosa si è visto (solo numeri, run `52030212213`, `52037882287`, `52044570897`):

- `9b97527607986e04` legge il proprio render target (messaggio Render Target Read, tipo 13, bti 0), prende l'alfa e
  lo scrive nei quattro canali della texture 0x84; `d160a2efbacf0884` (8 campionature, due volte) la sfoca in 0x10e;
  `7eb8bb7072b7915b` rilegge il render target e campiona la sfocatura solo dove l'alfa non è zero. Il render target
  0x84 è nuovo (nessuna scrittura prima, né 3D né blitter, nemmeno sulla stessa pagina fisica): gli zeri sono giusti
  e i due PS fanno bene il loro lavoro (un'ombra di una forma che qui è vuota).
- `20755038314d00a4` (due render target: bti 0 = 0xd1, bti 1 = 0xd0) non riceve nessun punto: in tutti i suoi
  disegni i 4 vertici arrivano con x infinita o NaN (w = 1), i 2 triangoli non coprono punti, zero thread PS. Per questo la
  superficie 0xd1 resta quella pulita da `bb8180d3e7d8b8c3`, `83899768ce90a016` legge zeri e scrive (2, -1, -1, 1).
  La scrittura su più bti dell'interprete è giusta (bti dal descrittore, BLEND_STATE per bti): il problema è prima,
  nel VS.
- Il VS di quei disegni (`d8e2add6fe035368`, run `52054270881`) prende l'indice del vertice (VertexID, `& 3`), sceglie
  con un indirizzamento indiretto (`a0 = 0x10 + 4 * indice`) uno dei 4 float che copia da `r3.16`-`r3.28` e ne fa il
  reciproco (`math inv`). Le costanti spinte sono il buffer 1 (4 registri, `r2`-`r5`) e il buffer 3 (1 registro, `r6`)
  di `3DSTATE_CONSTANT_VS`: `r2`, `r4`, `r5` hanno valori sensati (una trasformazione 2x3, misure), `r3` è tutto zero
  in tutti e due i disegni seguiti (buffer a `0x40c31900` e `0x40c2f700`): `1/0` dà infinito e poi NaN, e il quadrato
  non copre nessun punto. Da qui in poi la catena (0xd1, 0x84, composizione) lavora su zeri. Resta da capire chi
  doveva scrivere i 32 byte da `+0x20` di quel buffer (la CPU prima dell'invio, un comando MI, uno shader).
- `a4e76b53055a78be`, ora eseguito, in 228 disegni supera le 200000 istruzioni per thread (`PS: troppe istruzioni
  (ciclo?)`): nel kernel restano un'istruzione non decodificata (`PS indiretto non GRF (add)`) e una destinazione
  indiretta align16; con `eu-tempo=90` QEMU resta reattivo.

Run di F21 (skl, `copia_da=51178794578`, `metal=si-iop`, 25 min, `salva_schermo=si`, base della `52022234286`):

| run | opzioni in più | esito | schermo alla fine |
|---|---|---|---|
| `52030212213` | `ppgtt-64k=on`, `eu-superficie=0xd1:0x84`, `eu-traccia=7eb8…:9b97…:2075…` | finita | 95% acceso, sfondo c'è |
| `52037882287` | `ppgtt-64k=on`, `eu-traccia=a4e7…:2075…:8389…` | finita | 100% acceso, 97% bianco (sfondo assente) |
| `52044570897` | `eu-kernel=4194304`, `eu-tempo=100`, `eu-superficie=…:0xd0` | annullata (QEMU fermo nel PS `a4e7`) | 0% |
| `52054270881` | `eu-kernel=4194304`, `eu-tempo=90`, `eu-traccia=2075…` | finita | 99% acceso (bianco 64%, grigio 32%, sfondo assente) |

## Riquadro dell'utente: chi scrive le costanti r3 del VS (F25, ramo `prova/f25`)

Opzioni nuove, tutte spente di base (file nuovo `hml-igd-sw.h`):

- `storia-scritture=ZONA/ZONA/...` (fino a 12 zone separate da `/`): `0x40c31900:0x80` = indirizzo della GPU (PPGTT
  del contesto che lo usa) e lunghezza (al più 256 byte, dentro la pagina); `f0x1d2551900:0x80` = indirizzo fisico;
  `vs` = le costanti del VS dei disegni dei PS seguiti con `eu-traccia` diventano zone da sole (fino a 8). Righe
  `storia scritture`: ogni scrittura sulla zona dei comandi (MI con il nome, PIPE_CONTROL), del blitter, dei disegni 3D
  e dei render target, del processore attraverso l'apertura, con batch, comando, numero del 3DPRIMITIVE e dell'invio;
  i cambi che la GPU non ha fatto («FUORI DALLA GPU»), trovati confrontando il contenuto all'inizio e alla fine di ogni
  invio e a ogni 3DSTATE_CONSTANT_VS/PS che usa la zona; gli usi da 3DSTATE_CONSTANT (buffer, registro, contenuto);
  quando una zona nasce, le scritture di comandi e blitter già fatte su di lei (anello delle ultime 8192). Riepilogo
  ogni minuto: `storia scritture NNs: zN ...`.
- Con `storia-scritture` o `mi-esegui` (fino a F25 anche con il solo `inventario`, tolto in F26): righe `gt comandi MI NNs MOTORE:` con tutti i comandi MI visti
  (non più tagliati come la riga `inv comandi`) e cosa ne fa il simulatore (`eseguito`, `in parte`, `NON eseguito`);
  una riga con MI_STORE_DATA_IMM lunghi, i registri salvati con MI_STORE_REGISTER_MEM e caricati con
  MI_LOAD_REGISTER_MEM (con `(LRI)`, `(LRM)`, `(MATH)` se un comando li aveva scritti prima), i 3DPRIMITIVE indiretti, e
  le voci della GGTT nella finestra della memoria riservata che puntano altrove (con cfl e skl lì l'apertura è sempre la
  memoria riservata).
- `mi-esegui=on`: MI_LOAD_REGISTER_IMM (tutti i registri, in una copia vista solo dai comandi), MI_LOAD_REGISTER_MEM,
  MI_LOAD_REGISTER_REG, MI_MATH (ALU di Gen9 su R0-R15 = CS_GPR, CF e ZF), MI_STORE_REGISTER_MEM dalla copia,
  MI_COPY_MEM_MEM, MI_STORE_DATA_IMM con tutte le parole (prima al più 2), 3DPRIMITIVE indiretti con i parametri dai
  registri 3DPRIM_*. Prova: `prove/prova-mi.c`:
  `sed -n '/INIZIO-MI/,/FINE-MI/p' ../hml-igd-sw.h > /tmp/q/mi.h && cc -Wall -Wextra -I/tmp/q -o prova-mi prova-mi.c && ./prova-mi`.
- `eu-alt=on`: il modo dei float «alternativo» di Gen9 (DW3 bit 16 di 3DSTATE_VS/3DSTATE_PS, anche in cr0.0 bit 0:
  niente infiniti né NaN, 1/0 = Fmax e 0 * Fmax = 0) quando lo stato lo chiede. Sempre: i thread che lo chiedono
  contati nella riga `d3d eu NNs: F25:` e il modo dei float nella traccia del VS dei PS seguiti. Prova in
  `prove/prova-eu.c`.

Che cosa si è visto (solo numeri, run `52094304245`, `52094348442`, `52101833826`):

- Nessun comando MI, nessuna copia del blitter, nessun disegno e nessuno shader scrive le costanti del VS
  `d8e2add6fe035368` (zone automatiche e `0x40c2f700`/`0x40c31900`: «comandi 0, blitter 0, disegni 3D 0»; «nessuna
  scrittura di comandi o blitter fra le ultime 2500»). I buffer sono di un anello che riempie il processore: fra un
  invio e l'altro cambiano «fuori dalla GPU» (13 volte per `0x40c2f700` in 24 minuti). Al disegno del PS `20755038`
  `r2`, `r4`, `r5` ci sono, `r3` (+0x20..+0x3f) è zero, o con i valori vecchi del giro prima dell'anello (una volta
  `00000001 11d3526a 00000001 11d34f50 ...`, numeri da 64 bit, non float): il processore non li scrive per quel disegno.
- I comandi MI che non si eseguivano non c'entrano: su rcs in 24 minuti MI_MATH 75, MI_LOAD_REGISTER_MEM 15,
  MI_LOAD_REGISTER_REG 60, MI_SEMAPHORE_WAIT 15, MI_ATOMIC 3, MI_STORE_DATA_IMM 15 (mai più di 2 parole), nessun
  MI_COPY_MEM_MEM; MI_STORE_REGISTER_MEM soprattutto dei timestamp (0x2358/0x235c) e di R5 dopo MI_MATH. Con
  `mi-esegui=on` (run `52094348442`) r3 resta uguale.
- Il modo dei float è IEEE in tutti i thread (VS 0 di 19244, PS 0 di 1430730 in ALT; DW3 di 3DSTATE_VS e PS = 0):
  l'idea che l'hardware vero annulli `1/0 * 0` con il modo alternativo non regge, e con `eu-alt=on` i vertici restano NaN.
- Attenzione: in tutte e tre le run di F25 WindowServer si ferma dopo 13-18 command buffer (1000-2600 disegni, schermo
  tutto bianco o nero), mentre una run di controllo su `prova/f21` con le opzioni di F21 nello stesso periodo
  (`52108986863`) disegna normalmente (259000 disegni, 9065 command buffer). La causa non è chiara: con le opzioni nuove
  spente il codice nuovo non cambia niente di ciò che vede macOS, ma con `inventario=on` la struttura della storia
  esiste. Da provare prima di usare questo ramo: le opzioni di F21 senza `inventario=on` su `prova/f25`.

Run di F25 (skl, `copia_da=51178794578`, `metal=si-iop`, 25 min, `salva_schermo=si`, opzioni della `52054270881`):

| run | opzioni in più | esito | schermo alla fine |
|---|---|---|---|
| `52094304245` | `storia-scritture=vs/0x40c31900:0x80/0x40c2f700:0x80` | finita, WindowServer fermo a 18 command buffer | 100% bianco |
| `52094348442` | come sopra e `mi-esegui=on` | finita, fermo a 18 command buffer | 100% grigio chiaro |
| `52101833826` | `eu-alt=on` | finita, fermo a 13 command buffer | 0% (nero) |
| `52108986863` | nessuna, su `prova/f21` (controllo) | finita, disegna | 2% acceso (sfondo assente) |

## WindowServer fermo con prova/f25 e contatori delle query (F26, ramo `prova/f26`)

Cambi (tutto il nuovo spento di base):

- La struttura della storia delle scritture (`hml-igd-sw.h`) nasce solo con `storia-scritture` o `mi-esegui`, non più
  con il solo `inventario=on`: con le opzioni di F21 il simulatore di F26 fa esattamente quello che faceva `prova/f21`
  (le righe `gt comandi MI` escono solo con quelle due opzioni). `eu-alt=on` tocca `cr0` solo nei thread che chiedono
  davvero il modo alternativo.
- `query-conta=on`: i contatori delle statistiche della pipeline del motore 3D (0x2300-0x2357: IA_VERTICES,
  IA_PRIMITIVES, VS_INVOCATION, CL_*, PS_INVOCATION, PS_DEPTH_COUNT), letti dal processore o con
  MI_STORE_REGISTER_MEM, e PS_DEPTH_COUNT scritto da PIPE_CONTROL (post-sync 2) valgono i conti dell'interprete EU
  invece di zero (approssimati: 8 vertici per thread del VS). Righe `gt query NNs:` ogni minuto con quante scritture
  post-sync fanno PIPE_CONTROL e MI_FLUSH_DW (immediata, PS_DEPTH_COUNT, timestamp) e quante letture dei contatori.
  Il timestamp (0x2358/0x235c, 12 MHz dal tempo virtuale) e CTX_TIMESTAMP c'erano già e avanzano.
- `eu-intorno=N` (byte, al più 0x400, multipli di 32): nei primi due disegni di un PS seguito con `eu-traccia`, la memoria
  da N byte prima a N byte dopo ogni buffer di 3DSTATE_CONSTANT_VS (righe `eu traccia ... t0 intorno buffer B`, `<- spinto`
  sulle righe che arrivano nei registri): per vedere se i valori che mancano in `r3` stanno poco più in là.

Che cosa si è visto (solo numeri, run `52134692211`, `52134727765`, `52142325936`):

- WindowServer: il diff `prova/f21..prova/f25` non cambia niente di ciò che vede macOS con il solo `inventario=on`
  (nessun registro, nessuna scrittura in memoria, nessun tempo diverso: solo contatori e righe di testo). Nelle tre run di
  F25 WindowServer non era bloccato dalla GPU: tutti i command buffer mandati erano finiti (errori 0), i suoi thread
  aspettavano messaggi, e semplicemente non arrivava lavoro nuovo dopo 13-18 command buffer. Con la storia separata
  dall'inventario le tre run di F26 disegnano come F21 (9775, 6221 e 9088 command buffer; 415935 e 264165 disegni in
  23 minuti nelle prime due): la causa esatta non è dimostrata (potrebbe anche essere stato il caso), ma con le opzioni
  di F21 il codice di F26 è di nuovo quello di `prova/f21`.
- `query-conta=on`: in 23 minuti PIPE_CONTROL fa 153746 scritture immediate e nessuna di PS_DEPTH_COUNT o di
  timestamp; MI_FLUSH_DW 528 immediate e nessun timestamp; nessuna lettura dei contatori delle statistiche. Il driver
  Metal non usa query di occlusione né statistiche: i loro valori non possono spiegare `r3`. Con i contatori diversi
  da zero `r3` resta zero e i vertici restano NaN.
- `eu-intorno=512`: il blocco delle costanti di ogni disegno sta in un anello a passi di 0x100. Nel blocco del VS
  `d8e2add6fe035368` il processore scrive `+0x00..+0x17` (la trasformazione 2x3) e `+0x40..+0xa7` (r4, r5 e altre
  40 byte, fra cui due indirizzi del processore da 0x00007000...); `+0x18..+0x3f` restano come erano (zero, o i valori
  di un giro prima). Il VS legge proprio `r3.16..r3.28` = `+0x30..+0x3f`: 4 float scelti con `VertexID & 3`, poi
  `r4.0 / k` (r4.0 = larghezza/altezza del render target, 306/115 = 2.66, 88/115 = 0.765) e `corner + k`. Gli altri
  blocchi dell'anello (altri shader) sono pieni senza buchi. Nessuno scrive `+0x30..+0x3f` vicino, né prima né dopo
  (da -0x200 a +0x200 non c'è nessun gruppo di 4 float che sembri quello mancante).

Run di F26 (skl, `copia_da=51178794578`, `metal=si-iop`, 25 min, `salva_schermo=si`, `licenze_apple=AGREE`, opzioni
della `52108986863`: `eu=on,blitter=on,attribuzione=on,inventario=on,eu-tempo=90,eu-kernel=4194304,eu-lod=on,eu-salti=on,eu-maschere=on,eu-superficie=0xd1:0x84,eu-traccia=20755038314d00a4`):

| run | opzioni in più | esito | command buffer | schermo alla fine |
|---|---|---|---|---|
| `52134692211` | nessuna | finita, disegna | 9775 | 2% acceso (sfondo assente) |
| `52134727765` | `query-conta=on` | finita, disegna | 6221 | 99% acceso, 96% bianco |
| `52142325936` | `eu-intorno=512` | finita, disegna | 9088 | 99% acceso, bianco 81%, grigio 14% |
