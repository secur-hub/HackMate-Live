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

## Lo sfondo che a volte non arriva: il lato schermo (F19a, ramo `prova/f19a`)

Dai registri di testo delle quattro run di F18 (solo numeri):

- il piano 1 della pipe A alterna sempre due indirizzi GGTT, `0x4137a000` e `0x41b63000`, in tutte e quattro le run
  (cambi con `PLANE_SURF`, mai `MI_DISPLAY_FLIP`); nelle run bianche **tutti e due** i buffer mostrati hanno lo stesso
  contenuto bianco (fff=97%), in quelle buone tutti e due lo sfondo. Il monitor quindi non mostra un buffer sbagliato;
- l'attribuzione dice la stessa cosa dalla parte della memoria: le immagini 0 e 2 (i due buffer mostrati) sono scritte
  al 97-99% dallo stesso PS di copia `552ee23e5c57ceec` (64 byte, una texture), in tutte le run (n.42/n.43/n.47);
- la differenza è nell'immagine 3, una terza immagine 1920x1080 «di schermo» che non cambia più dopo il minuto 10:
  run buone: scritta dal PS dello sfondo `d40baf971bf0ae45` (n.46, 86%, run `51955542356`) o dal PS `fa0a31eb536b0413`
  che legge il render target (n.53, 95%, run `51977808336`); run bianche (`51962658388`, `51970356183`): scritta al
  96% dal PS di riempimento `99e404dd2f884877` (n.1, bianco) e lo sfondo non c'è;
- le run `51970356183` (bianca) e `51977808336` (buona) hanno le stesse opzioni (cambiano solo gli hash di
  `eu-traccia`): l'esito dipende dai tempi, non da un'opzione;
- i «VBlank Timeout» del driver (8-15 per run) e i cambi finiti (4.300-5.100) ci sono sia nelle run buone sia in quelle
  bianche: non spiegano la differenza.

Opzione nuova, spenta di base: `traccia-display=on` (serve `attribuzione=on` per sapere chi ha scritto). Ogni 60 s righe
`disp` con soli numeri: `PLANE_CTL`, passo, offset e indirizzo del piano mostrato (con la pagina fisica e chi l'ha
scritto per ultimo), gli altri piani e il cursore (il monitor mostra solo il piano 1), i cambi finiti al vblank, subito o
per un'attesa del motore, le richieste all'indirizzo già in uso o sostituite prima del vblank, l'attesa media e
massima in tempo virtuale, il tempo vero massimo fra due cambi, i vblank in ritardo (oltre 50 ms veri) e gli indirizzi
mostrati con il conteggio; poi, per ogni scrittore che usa un render target grande (1280x720 o più) o un'immagine
dell'attribuzione: dove scrive (fino a 4 pagine fisiche, con il numero dell'immagine a3d), quanti disegni senza punti,
e da quale texture 0 legge con chi l'aveva scritta per ultimo. `prove/prova-eu.c` la prova fuori da QEMU.

Esito delle run di F19a (skl, `si-iop`, copia `51178794578`, 25 min, opzioni della `51977808336` più
`traccia-display=on`; nessun panic; immagini solo negli artifact cifrati):

- `51998969744`: fondo bianco (fff=84%, 356 colori; 253.300 3DPRIMITIVE). Le righe `disp` dicono: il piano alterna le
  immagini 0 e 2 (4.180 e 4.149 cambi finiti), sempre al vblank; il PS dello sfondo `d40baf971bf0ae45` disegna 8.691
  volte, **tutte con dei punti**, direttamente nelle immagini 0 e 2 (4.280 e 4.244) e 167 volte nella 3, leggendo il
  video scritto dal blitter; il PS di copia `552ee23e5c57ceec` (99 disegni) copia fra le immagini 0, 2 e 3. Lo sfondo
  quindi arriva ai buffer mostrati, ma ogni fotogramma ridisegna solo una parte (con F19c: la striscia in basso);
  il resto è il bianco del riempimento `99e404dd2f884877` messo al primo fotogramma. Vblank in ritardo (oltre 50 ms
  veri) 268, il più lungo 399 ms; attesa media di un cambio 10,6 ms virtuali, massima 331 ms;
- `51998981563`: un terzo esito, WindowServer quasi fermo: 25 command buffer Metal in tutto, 2.395 3DPRIMITIVE,
  il piano resta dal minuto 4 sull'immagine 2 (grigio bbb=99%) mentre l'immagine 0, composta dopo, non viene mai
  mostrata (WindowServer non chiede più il cambio: 25 cambi finiti del piano 1, nessuna chiamata al selettore 0x12 del
  framebuffer, che nelle altre run va a circa 9 al secondo).

Conclusione per il lato schermo: il monitor mostra sempre il buffer giusto e i cambi di immagine funzionano; i
«VBlank Timeout» del driver, i selettori del framebuffer (0xc, 0xd, 0x12 con 3 errori 0xe00002ce) e i vblank in
ritardo ci sono nelle run buone e in quelle bianche. La scelta fra foto e bianco si fa in WindowServer al primo
fotogramma (quale contenuto ha lo strato dello sfondo in quel momento), non nella parte schermo del simulatore.
