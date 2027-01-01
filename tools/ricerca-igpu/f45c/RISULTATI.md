# F45c: chi libera il display di Core Animation (seguito di F41b, crash di WindowServer sul NUC8 BE)

Solo testo: nomi, offset e poche istruzioni. La cache di dyld si apre solo dentro le run (`prova-f45c-display.yml`, stessa
macchina di F41b, copia 0.1.5, macOS 27.3 26C62, cache `2faf0e8b…`, QuartzCore 1223.20.11 come sul NUC).
Strumento: `display-chi.py` (usa `f41b/filtro-origine.py` e aggiunge i nomi dei metodi Objective-C presi dai metadati della
cache, così molte funzioni senza simbolo hanno un nome). Offset come `f_OFFSET` dall'inizio di QuartzCore.

## 1. Quale classe è il display, il suo distruttore, lo 0 al posto 126

- Su macOS Intel in QuartzCore c'è **una sola famiglia** di display di Core Animation: la base `CA::WindowServer::Display`
  (vt `0x2ff83ec0`) e una sola sottoclasse, `CA::WindowServer::VirtualDisplay` (vt `0x2ff80348`). La vtable della base si
  scrive in due soli posti: `-[CAWindowServerVirtualDisplay initWithOptions:]` (`f_35d547`, costruttore in linea, legge
  larghezza, altezza, frequenza e formato dei pixel da `kCAVirtualDisplay…`) e il distruttore `f_10003e`. Non ci sono display
  IOMFB (nessuna stringa IOMobileFramebuffer o IOFramebuffer in QuartzCore): sul NUC, come sul PC con HD 530, X è un
  **VirtualDisplay** (il display che WindowServer disegna e che CoreDisplay poi manda al framebuffer).
- Distruttore `f_10003e` (chiamato dai distruttori virtuali `f_100460`, posto 0, e `f_10046a`, posto 1, che poi libera i
  26 KB): rimette la vtable di VirtualDisplay, chiama `[this]+0x908` e `f_1003d8`, libera le liste e i contatori, poi rimette la
  vtable della base e continua. A +601 **libera W**: `mov rdi,[rbx+0x148]; call [rax+8]` (W = l'involucro da 16 byte di
  `f_1bc2e8`, distrutto col suo distruttore che libera). Nessun azzeramento di contesto+0x280.
- La vtable della base è completa: 296 caselle, il posto 126 è `f_103376` (`xor eax,eax; ret`) come in quella di
  VirtualDisplay; nessuna casella nulla o `__cxa_pure_virtual` prima della fine. **Lo 0 non viene da una vtable intermedia
  durante la distruzione** (e un `__cxa_pure_virtual` darebbe un abort, non un salto a 0).
- Quindi il salto a 0 è un **uso dopo la liberazione**: il distruttore libera insieme display e W, contesto+0x280 resta
  puntato a W. I 16 byte di W, liberati, vengono riusati subito da un altro oggetto piccolo (in quella classe di grandezza
  ce ne sono moltissimi, quasi tutti {vtable, puntatore}): la prima chiamata (`[W]+0x10`) va ancora su una vtable vera e
  restituisce un puntatore qualsiasi, la seconda (`[X]+0x3f0`) legge 0. Se W fosse rimasto libero e intatto si cadrebbe già
  alla prima chiamata (le prime due parole di un blocco libero sono puntatori della lista libera, con bit di controllo).

## 2. Chi chiama il distruttore, e contesto+0x280

- In QuartzCore il display si distrugge da `-[CAWindowServerDisplay invalidate]` (`f_35245b`) o da
  `-[CAWindowServerDisplay dealloc]` (`f_35251f`): tutte e due prendono impl = [self+8], chiamano il distruttore
  dell'oggetto in impl+0x40 (il «server» del display, che tiene il display in +0x60) e poi lo liberano.
  `invalidate` la chiama `-[CAWindowServer removeDisplay:]` (`f_351129`, poi `+[CADisplay updateDisplays]`);
  `-[CAWindowServer removeAllDisplays]` (`f_3511da`) fa lo stesso per tutti. `-[CAWindowServer _detectDisplays]` su macOS è
  vuota (6 byte).
- Chi crea e distrugge i VirtualDisplay dentro WindowServer **non si vede** con la lettura statica: in SkyLight e in
  CoreDisplay non ci sono riferimenti alle classi `CAWindowServer*`, né stringhe «CAWindowServer» o «removeDisplay»; le uniche
  immagini con riferimenti alla classe CAWindowServer sono H16ISP.mediacapture e LightSourceSupport. Probabilmente la classe
  si prende per nome a programma avviato. Resta aperto.
- contesto+0x280 si scrive solo all'inizio del disegno di un display: `f_1bc356` (da `f_12075e` e `f_37878e`, metodi virtuali
  del «server» del display, vtable in `0x2ff81e08` e `0x2ff918a8`) e `f_1bc5d6` (da `f_120676` e `f_3786fa`), oppure con
  `CARenderOGLSetDisplay` (= `f_2236cc`, esportata; nessuno nella cache la usa). **Non si azzera mai**, né a fine frame né
  quando il display si distrugge. `-[CAWindowServerDisplay detachingDisplay]` (`f_35b594`) dà il W del display che si
  stacca. W non ha contatore: vive quanto il display.
- Quindi c'è un caso in cui il display muore e il contesto resta con W vecchio: dopo la distruzione, fino al prossimo
  `f_1bc356`/`f_1bc5d6` su quel contesto, ogni disegno che passa da `prepare_one_filter` con quel filtro legge W liberato.
  Basta che un disegno del contesto passi dal filtro senza ripassare dall'inizio del disegno di un display vivo (per esempio
  un disegno fuori schermo o una cattura, oppure un contesto condiviso con un display che è stato distrutto). Per il
  percorso di `f_37878e` il contesto è creato dal «server» stesso (`f_378580`, contesto da 0x5320 byte in +0xc8, renderer da
  0x1a8 byte in +0xd0); per il percorso Metal (`f_12075e`) il renderer viene da `[this]+0x1d8` e non ho dimostrato se è
  condiviso tra display.

## 3. Il filtro: non è il tipo 0x7b ma l'atomo 0x71, un'inversione dei colori che chiede al display

- Correzione a F41b: in `prepare_one_filter` il filtro si sceglie con una tabella di salti sugli atomi 0x68-0x80 (tabella a
  `0x1d1710`). Il blocco della chiamata (+1997) è quello dell'**atomo 0x71**; 0x68 e 0x7b vanno a +501 (il `cmp ebx,0x7b` a
  +1945 è in quel blocco vicino).
- Nel blocco 0x71: se c'è W e X, chiede `X->posto 126` (un bool), poi guarda il bit 2 di contesto+0x638 (acceso da
  `f_1bc5d6`) e due bit del livello (+0x568), e confronta con il parametro del filtro all'atomo 0x1b5. Se serve costruisce una
  matrice con -1 sulla diagonale e +1 nella traslazione: **un'inversione dei colori**. È il filtro «inverti colori tenendo
  conto del display» (QuartzCore esporta `kCAFilterColorInvertDisplayAware`; `-[CAWindowServerDisplay invertsColors]` chiede
  al display il posto vicino 124, `+0x3e0`): serve a non invertire due volte le immagini quando il display inverte già
  (Accessibilità → Inverti colori, «smart invert»). Le app lo mettono sulle immagini e sui video che non vanno invertiti:
  pannello Suono e Telegram ne hanno. Il nome dell'atomo 0x71 non l'ho letto (la tabella degli atomi non è una lista di
  puntatori a stringhe), ma la matrice lo dice.
- Conseguenza: il pannello Suono non c'entra con l'audio; è solo una finestra che contiene un livello con questo filtro.
  Il crash arriva al primo livello così dopo che il display è stato distrutto.

## 4. Perché il NUC8 BE sì e il PC con HD 530 no

Il codice è uguale (stessa cache sulle due copie, F41b). Le condizioni per entrare nel blocco sono le stesse su tutti e due
(filtro 0x71 presente, W presente): in QuartzCore non ho trovato condizioni sulla profondità (30 bit), sul tipo di
connettore, su HDR o gamma ampia che decidano se creare il filtro o se creare due display. La differenza quindi è **quante
volte il VirtualDisplay viene distrutto e ricreato** mentre WindowServer gira: sul PC con HD 530 (HDMI nativa, 8 bit, un solo
display stabile) mai; sul NUC sì, senza lampeggio visibile. Candidati, in ordine:
1. **LSPCON**: `getDisplayStatus` che per un attimo risponde 2 («convertitore senza monitor», `GetDPSinkCount`=0) o 0
   (HPD basso) durante un riaddestramento o un IRQ_HPD: CoreDisplay/SkyLight vedono il display sparire e tornare e rifanno
   il VirtualDisplay; il framebuffer resta acceso, quindi non si vede niente. È proprio il caso che la variante `online` di
   A53 (force-online) toglie.
2. **Una seconda uscita fantasma**: la piattaforma 3E9B ha una seconda uscita DP (busid 4); se per un attimo risulta
   collegata, WindowServer crea e distrugge un secondo VirtualDisplay. Sul PC con HD 530 non c'è.
3. **30 bit**: il VirtualDisplay nasce con un formato dei pixel (`kCAVirtualDisplayPixelFormat`, anche «segue il modo»); un
   cambio 8↔10 bpc sul NUC vero può costringere a rifarlo. Nel simulatore il framebuffer resta ARGB8888 (F41e), quindi non si
   vede. Nessuna prova diretta in QuartzCore.
Gli uptime diversi dei crash (430-2200 s) vanno d'accordo con un evento raro e casuale come 1 o 2.

## 5. Audio HDMI (domanda in più)

Nessun segno che aprire Suono con l'uscita HDMI presente ricrei il display: in SkyLight e CoreDisplay non ci sono stringhe
«ELD» o «Audio» (in SkyLight solo «audio-selector» e la registrazione dell'audio di sistema), e la distruzione del display in
QuartzCore parte solo da `removeDisplay:`/`invalidate`/`dealloc`, senza percorsi legati all'audio. Lo scambio dell'ELD avviene
nel kernel (framebuffer ↔ AppleHDA) e in teoria potrebbe toccare il framebuffer, ma non ho visto niente che lo leghi al
display di Core Animation. Quindi spegnere l'audio HDMI (script di F44b) **probabilmente non evita** il crash; come già
deciso, resta di riserva. Il crash viene dal livello con il filtro di inversione, non dall'audio.

## 6. Come provocarlo nel simulatore (per F45a e F45b)

- **Serve il filtro 0x71**: provare con Accessibilità → Inverti colori acceso (`defaults write com.apple.universalaccess
  whiteOnBlack -bool true` più il riavvio della sessione, oppure dal pannello con AppleScript), e senza; app: pannello Suono,
  Telegram o una finestra con immagini (Foto, Safari con immagini).
- **F45b (LSPCON)**: HPD corto o IRQ_HPD con SINK_COUNT=0 per 0,2-2 s mentre il monitor resta «acceso», ripetuti ogni
  10-30 s, con il pannello Suono aperto e che si ridisegna (cursore sopra, scorrimento). Guardare nel registro di
  WindowServer se compaiono display nuovi (id diversi in `log show --predicate 'process == "WindowServer"'`, righe
  «VirtualDisplay::set_display_state display_id=…») senza lampeggio.
- **Seconda uscita fantasma**: collegare e staccare un secondo monitor sull'altra uscita per meno di un secondo, più volte.
- **F45a (profilo colore)**: il cambio di profilo da solo non distrugge il display in QuartzCore (nessun percorso trovato);
  utile però insieme a Inverti colori, perché cambia la risposta del display al posto 124/126.
- Segnale che ci siamo: un VirtualDisplay nuovo con un id diverso nel registro, e il crash con la stessa firma.

## 7. Correzioni possibili, con Metal acceso

1. **Evitare che il display venga rifatto (la strada giusta)**: sul NUC vero provare prima la variante `online` di A53
   (force-online, 3 byte in `getDisplayStatus`): toglie proprio le risposte 0/2 dell'LSPCON. Poi, se non basta,
   `online,p3ea50009`. È già pronta e provata nel simulatore senza danni.
2. **HMLGraficaIntel**: non c'è un gesto piccolo e sicuro da lì (non vede gli eventi del driver); il force-online nel
   driver è la stessa cosa fatta meglio.
3. **Ripiego in QuartzCore** (ultima spiaggia, non fatto): a `prepare_one_filter`+2003 trattare W come assente (`xor edi,edi`
   al posto del `mov rdi,[rax+0x280]`) fa saltare solo la domanda «il display inverte già i colori?»; l'unico effetto sarebbe
   una doppia inversione di immagini con Inverti colori acceso. Ma vuol dire cambiare la cache di dyld firmata: pesante e
   rischioso, da valutare solo se 1 non basta.
4. L'adattatore Metal non può aiutare: la chiamata non passa da Metal.

## Run (prova-f45c-display.yml, ramo prova/f45c, tutte riuscite)

- 53129762937: simboli esportati, classi Objective-C, distruttore `f_10003e`, `f_1bc2e8` e chi scrive +0x148, stringhe.
- 53132058447: chi scrive la vtable della base, `dealloc`/`invalidate`/`removeDisplay:`, `prepare_one_filter` intero,
  vtable della base, SkyLight.
- 53134762879: tabella dei salti del filtro, `f_1bc356`/`f_1bc5d6` e chiamanti, `invertsColors`, riferimenti nella cache.
- 53137030179: `f_378580`, SkyLight e CoreDisplay (CAWindowServer, removeDisplay, ELD, audio).
