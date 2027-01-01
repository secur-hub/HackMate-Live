# F45a: il crash di WindowServer del NUC8 BE (Suono) riprodotto nel simulatore

Solo testo: nomi, offset, poche istruzioni. Nessun file di Apple, nessuna immagine dello schermo.

## Risultato in breve

**Riprodotto.** Nel simulatore (Metal acceso) basta che WindowServer disegni un livello con il filtro
`kCAFilterColorInvertDisplayAware` («colorInvertDisplayAware», l'inversione dei colori che tiene conto dello schermo,
quella di «Inverti colori» smart) perché WindowServer cada con la stessa firma del NUC:

    EXC_BAD_ACCESS SIGSEGV KERN_INVALID_ADDRESS at 0x0, filo ws_main_thread
    0  ??? (+0x0)
    1  QuartzCore  CA::OGL::prepare_one_filter(...) + 2040
    2  QuartzCore  CA::OGL::prepare_filters(...) + 155
    3  QuartzCore  CA::OGL::prepare_layer_image(...) + 9271
    ... CARenderOGLRenderDisplayWithOptions <- SkyLight MetalCompositeLayer <- CompositorMetal::composite

- Cade al primo colpo, senza nessun cambio di colore (parte `-da`), con la copia 0.1.5 e con la d7a1104, su cfl/3EA9
  (HDMI via LSPCON e DisplayPort) e su skl/1912 (HD 530).
- **Senza Metal non cade** (`suono-nometal-1600-da`): il ramo è quello del compositore Metal, come sul NUC.
- Il profilo colore non c'entra: profili ICC finti (matrice larga, curve a tabella), gamma per canale, scala di grigi,
  inversione classica (CGDisplaySetInvertedPolarity), filtri colore di Accessibilità (grigi, tinta), aumenta contrasto,
  ciascuno seguito da Suono e da una finestra con vibrancy e filtri colore sui livelli **senza** colorInvertDisplayAware:
  WindowServer mai caduto (5 run, anche con 20 cambi di risoluzione a EDID 10 bpc e con i distacchi del monitor).
  Appena la finestra ha anche colorInvertDisplayAware, cade.

## Perché il blocco è quello (a tavolino, prova-f45a-colore.yml)

- In `prepare_one_filter` (f_1d0b16) il tipo del filtro è in [filtro+0x28]; i tipi 0x68..0x80 passano da una tabella di
  salti a 0x1d1710. La chiamata a 0 (+2034, `call [rcx+0x3f0]`, ritorno +2040) sta nel blocco +1997 che si raggiunge
  **solo dal tipo 0x71**. Il confronto con 0x7b visto da F41b sta nel blocco prima (+1861, tipi 0x68 e 0x7b: matrice
  diagonale +1/-1) e finisce con un salto altrove: non è il ramo del crash.
- Il blocco 0x71: prende il display da contesto+0x280 (+0x10 dell'involucro), chiede il suo posto 126 (+0x3f0), poi
  guarda il bit 2 di contesto+0x638 e il parametro 0x1b5 del filtro, e costruisce una matrice di inversione.
- In `CAWindowServerDisplay`: `invertsColors` chiama il display a +0x3e0, `setInvertsColors:` a +0x3e8, `isGrayscale`
  +0x418, `setGrayscale:` +0x420. Il posto +0x3f0 sta subito dopo i due dell'inversione: è una domanda sull'inversione
  dello schermo. L'unico filtro «che guarda lo schermo» è `colorInvertDisplayAware` (esportato
  `_kCAFilterColorInvertDisplayAware`, nessun'altra immagine della cache ne ha il nome). F45c arriva allo stesso atomo
  0x71. Nel simulatore è bastato quel filtro per cadere: conferma sperimentale.
- Il salto a 0 è quindi **deterministico** (il display usato sulla grafica Intel ha 0 al posto 126), non un display già
  liberato: nessun hotplug, cambio di modo o sonno serve.

## Perché il NUC sì e il PC con HD 530 no

Non dipende dalla grafica: nel simulatore cade uguale con HD 530 (skl/1912) e con UHD 620 (cfl/3EA9). Dipende da chi
disegna un livello con colorInvertDisplayAware. Sul NUC lo fanno il pannello Suono e Telegram; nel simulatore e sul PC
con HD 530 il pannello Suono non lo fa (aperto decine di volte, mai caduto). AppKit mette quel filtro sui livelli che
non devono essere invertiti con «Inverti colori» smart (immagini, video, `accessibilityIgnoresInvertColors`): da chiedere
a chi sta al PC del NUC se ha acceso qualcosa in Accessibilità → Monitor (Inverti colori, smart o classico) o se il
pannello Suono mostra un'immagine/icona (uscita HDMI del monitor con la sua icona) che sul PC con HD 530 non c'è.
Il 30 bit non spiega la differenza: anche il PC con HD 530 lavora a 30 bit (ARGB2101010, § 3.5c prima prova su PC vero).

## 30 bit nel simulatore

Il simulatore resta a 24 bit (ARGB8888) anche con l'EDID a 10 bpc, su cfl e skl: i modi offerti a macOS sono solo
`--------RRRRRRRRGGGGGGGGBBBBBBBB` (6 su cfl, 9 su skl), nessun modo a 30 bit da scegliere. Il motivo è in CoreDisplay
(`get_display_device_info`, f_9bc64): nel registro di WindowServer del simulatore
`Display 0x6b048d01 force8BPC=YES isBDW=NO isSKL=NO isCNL=NO isAcc=YES isMUX=NO isBuiltIn=NO` e `force8BPC = YES`.
La decisione usa il fornitore della GPU, una proprietà letta dal servizio del framebuffer e un confronto fra impronte di
nomi (0x635d7313, 0x2025ad83) vicino a +3899..+4034: non chiarita fino in fondo. Sul ferro vero (NUC e HD 530) evidentemente
force8BPC=NO. Non serve per il crash, che cade anche a 24 bit.

## Strumenti (ramo prova/f45a)

- `tools/ricerca-igpu/f45a/colore-origine.py` (filtro-origine.py di F41b con: pezzo, costante, nomi, salti, esporta,
  testi, riferimenti, ovunque, metodi ObjC) e `.github/workflows/prova-f45a-colore.yml` (copia 0.1.5, solo testo).
- `tools/ricerca-desktop/base-nuova/colore.js` (JXA: profilo ICC con ColorSyncDeviceSetCustomProfiles, gamma, grigi,
  inversione CG, Night Shift, filtri e contrasto di Accessibilità, Inverti colori smart/classico, modo a 30 bit, finestra
  con vibrancy e filtri CAFilter sui livelli), `icc-finto.py` (profili ICC sintetici), parti `-colore` e `-da` in
  `prova-base-nuova.yml` (da `prova-desktop-a34`, ingresso `base_nuova`).

## Run

- Lettura a tavolino: 53129842879, 53131966800, 53135044433, 53137675463, 53138842328 (riuscite); 53133999761 fallita
  (caratteri non ammessi).
- Senza colorInvertDisplayAware, mai caduto: job 164525348619 (suono-1600-colore), 164525182755 (-vecchio),
  164525439308 (skl), 164525264863 (30bit-modo), 164525355411 (hotplug).
- Con colorInvertDisplayAware, caduto con la firma del NUC: 164548237506 (cfl), 164548651736 (cfl, d7a1104),
  164556888210 (skl), 164556888224 (cfl DP), 164568222970 (`suono-1600-da`, nessun cambio di colore),
  164568587969 (`-da-vecchio`). Senza Metal non cade: 164568115424 (`suono-nometal-1600-da`).
- Run delle prove con caduta: 53137702860, 53137833261, 53140467682, 53144074636, 53144192172; senza Metal 53144044535;
  senza il filtro 53130378619 e seguenti (run 53130325220 e i suoi rilanci).
- Dopo la caduta la sessione torna ma le Impostazioni non si aprono più: le prove dopo la prima caduta non contano.

## Da fare

- Correzione: evitare che il display usato sulla grafica Intel abbia 0 al posto 126 (chi lo crea e quale classe: F45c),
  oppure non lasciare arrivare il tipo 0x71 al renderer Metal; con Metal acceso. La prova per la correzione è pronta:
  parte `-da` (deve dare «caduto NO» con Metal).
- Sul NUC: capire chi disegna colorInvertDisplayAware nel pannello Suono (Accessibilità, icona del monitor HDMI).
