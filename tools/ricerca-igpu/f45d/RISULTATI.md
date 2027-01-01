# F45d: correzione del crash di WindowServer del NUC8 BE (filtro colorInvertDisplayAware), con Metal acceso

Solo testo: nomi, offset, poche istruzioni. Nessun file di Apple, nessuna immagine dello schermo.

## Risultato in breve

**Corretto nel simulatore, Metal sempre acceso.** Con la parte `-da` di F45a (un livello con `kCAFilterColorInvertDisplayAware`,
che senza correzione fa cadere WindowServer al primo colpo) WindowServer **non cade più**: la chiamata che saltava a 0 ora
riceve la risposta 0 («lo schermo non inverte i colori») e il disegno va avanti. Provato su cfl/3EA9 (HDMI via LSPCON) e
skl/1912, con la copia 0.1.5 e con la chiavetta 1.12 (d7a1104), con l'adattatore del ramo, con il kit dalla live e con il kit
da macOS. Suono, Monitor, Sfondo, Salvaschermo, afplay/say e Meteo (5 minuti) ok in tutte le prove.

## Che cosa arriva al posto 126 (diagnosi dentro WindowServer)

Righe dell'adattatore in WindowServer alla prima chiamata (uguali su cfl e skl):

    salto a 0 da QuartzCore+0x1d130e (CA::OGL::prepare_one_filter(...)+0x7f8), call [rcx+0x3f0]
    vtable della chiamata: SkyLight+0x3dd129d8, simbolo «quartzcore_vtable»
    caselle che puntano a codice: 14 (la 126 è già oltre la fine)
      casella 0 = QuartzCore CARenderUpdateSetGlobalLightAngle
      casella 1 = QuartzCore CARenderUpdateGetAllBackdropLayerInfo
      casella 2 = QuartzCore CARenderOGLRenderWithOptions
      caselle 123..129 = numeri piccoli e 0 (dati di SkyLight dopo la tabella)
    porte di eccezione del task per EXC_BAD_ACCESS: 0 (il segnale arriva)

Quindi con il compositore Metal di SkyLight (`CompositorMetal::composite` → `MetalCompositeLayer` →
`CARenderOGLRenderDisplayWithOptions`) l'oggetto che QuartzCore trova come «display» non è un `CA::WindowServer::Display` /
`VirtualDisplay` (quello di F45c, con 296 caselle e il posto 126 = `xor eax,eax; ret`), ma un oggetto di SkyLight il cui
primo campo punta a `quartzcore_vtable`: una tabella di SkyLight con solo **14** puntatori a funzioni esportate di
QuartzCore. QuartzCore la usa come se fosse la vtable del display e legge la casella 126 (+0x3f0), che sta molto oltre la
fine della tabella, nei dati di SkyLight: lì c'è 0. Non è un uso dopo la liberazione (smentisce F45c § 1-2, conferma F45a):
è deterministico e capita a ogni livello con quel filtro. Senza Metal il percorso è un altro e non cade. Il codice è uguale
su HD 530 e UHD 620: il NUC cade perché il pannello Suono e Telegram disegnano quel filtro.

## La correzione (HMLMetalAdattatore, file nuovo `filtro.c`)

- Solo in WindowServer (l'adattatore lo carica il driver Metal Intel, quindi solo con la grafica Intel), all'avvio: un
  gestore di SIGSEGV (sigaction). Riconosce **solo** questo salto: indirizzo 0, indirizzo di ritorno dentro il __TEXT di
  QuartzCore, e i 6 byte prima sono `ff 9x f0 03 00 00` (`call [registro+0x3f0]`). Allora mette rax = 0, rip = indirizzo di
  ritorno, rsp += 8 (come un `ret` della funzione che risponde «no»). È la stessa risposta del posto 126 del display vero
  di Core Animation (`f_103376`).
- Ogni altra caduta va al gestore che c'era prima o a quello di sistema (la caduta si ripete e va come sempre).
- Un filo rimette il gestore davanti se qualcuno lo cambia, scrive una volta la diagnosi sopra e poi quante volte ha risposto
  (1, 10, 100, ...). Nelle prove: 100-114 risposte in una prova, nessun rallentamento visibile.
- Non si scrive niente nella memoria di QuartzCore o di SkyLight: mettere una funzione nella «casella vuota» vorrebbe dire
  scrivere nei dati di SkyLight dopo `quartzcore_vtable`, che sono di qualcun altro.
- Acceso di base. Si spegne con `HML_METAL_FILTRO=0` o con la parola `nofiltro` (solo questo) o `spento` (anche i ripieghi
  delle texture) nel file `/usr/local/hackmate/metal-texture`.
- Effetto: con Inverti colori spento il filtro non cambia niente (corretto). Con Inverti colori acceso le immagini che le app
  segnano «da non invertire» si invertono come il resto (come se lo schermo non invertisse). Nessun altro effetto.
- Se il livello con il filtro si disegna davvero: non verificato a occhio (il campione della finestra con `screencapture`
  nel simulatore non ha il permesso di registrare lo schermo); WindowServer continua a comporre (migliaia di immagini nuove
  dopo il filtro) e le app restano aperte.
- Ultima spiaggia non fatta: cambiare nella cache di dyld `prepare_one_filter`+2003 (W come assente) o la tabella di SkyLight.
  Non serve.

## Meteo: regola nuova «allineamento»

Con tutte le regole di F41d il programma di prova delle texture cadeva ancora su 4 casi, su skl e su cfl: texture da
MTLBuffer con `bytesPerRow` 400, 1000, 260 oppure offset 16. Metal 27 controlla sempre l'allineamento dichiarato dal
dispositivo Intel (256, `minimumLinearTextureAlignmentForPixelFormat:`) e chiude il programma
(`_mtlValidateStrideTextureParameters`: «Linear texture: bytesPerRow (400) must be aligned to 256 bytes»). Con
«allineamento» quella texture non si fa (nil, come fa il driver con quello che non sa fare). Dopo: 0 cadute su 98 casi nel
kit dalla live (cfl) e nel kit da macOS (skl); 1 caso a volte cade ancora (88 su cfl, 90 su skl, non sempre lo stesso:
probabilmente una corsa all'avvio del programma di prova, non di Meteo). Accesa di base nel kit e nel ramo per la chiavetta.

La «seconda texture» di Meteo (parte `suono-skl-tex-diag-vecchio`, regole senza «validazione»): è ancora
`-[MTLTextureDescriptorInternal validateWithDevice:]` chiamata dal driver (`validateTextureDescriptor`+81 ← driver+0x30619),
da WeatherMaps; con «validazione» (già nel kit di Meteo e nella 1.14) non cade. Su cfl/3EA9 Meteo resta acceso anche senza
«validazione» (`suono-tex-diag-1600`). Nel simulatore Meteo non cade mai con il kit, né su cfl né su skl. Il NUC vero cade
ancora con il kit di Meteo: serve il suo rapporto d'arresto di Meteo (e `sudo sh ripara-intel-mac.sh stato`).

## Kit (tools/ricerca-igpu/kit-intel)

`fai-kit.sh` costruisce `ripara-intel-mac.sh` (da macOS: `sudo sh ripara-intel-mac.sh`, `ripristina`, `stato`) e
`ripara-intel.sh` (dalla live, F9, riserva), ognuno un file unico con l'adattatore in base64 e la sua impronta, e
`kit-intel.zip` con `LEGGIMI.txt`. Cambia solo `/usr/lib/HMLMetalAdattatore.dylib`; l'originale va nello stesso posto del
kit di Meteo (`/Users/Shared/HackMate/originale-HMLMetalAdattatore.dylib`, dalla live `hackmate-meteo/originale.dylib`),
quindi `ripristina` torna a prima di tutti e due. Contiene tutto il kit di Meteo (validazione, formato, memoria,
compressione, uso) più «allineamento» e «filtro»: non serve lanciare tutti e due. `stato` riconosce anche l'adattatore della
1.14 e del kit di Meteo (`0494b262…`: «c'è solo la correzione di Meteo»). Vale per 1.12, 1.13, 1.14 (la 1.14 ha la stessa
copia e lo stesso Anathema della 1.13; nel simulatore non si installa dalla chiavetta 1.14 senza `LICENZE_APPLE=AGREE`,
quindi la 1.14 non è provata a parte).

Impronte: adattatore `d58c15039f6d81eb5aba624e79d9ff457ae15457db585b72cc223ff4c2a78b2f` (uguale a quello del ramo per la
chiavetta `prova/f45d-chiavetta`), `ripara-intel-mac.sh` `ce70c27d67ff771e7831733eb99872226249bfa73fba5d1817e9bf9b9fe7cc4d`,
`ripara-intel.sh` `29cc802b9140edacffd5a1c537fbb483eb2d23078e999ab03f27f412d4779b90`,
`kit-intel.zip` `e6bfc09877275c3086b4fda2454a8efb5972c88e33c3e3b7ba95e8f1ac6a4390`.

## Run (prova-desktop-a34, ingresso base_nuova; le «failure» senza passi sono le macchine non Intel rilanciate)

Adattatore con «filtro» (commit 545d811f/25369bc9):
- `suono-tex-predefinito-1600-da` cfl 0.1.5: job 164588125055 riuscito, WindowServer mai caduto, diagnosi sopra.
- `suono-skl-tex-predefinito-1600-da` skl: job 164588221709 riuscito.
- `suono-tex-predefinito-1600-da-vecchio` cfl 1.12: job 164588125034 riuscito.
- kit dalla live cfl 1.13 `suono-tex-kit-1600-da`: job 164589348943 riuscito (in questa il filtro non è arrivato: 0 salti).
- kit da macOS skl 1.12 `suono-skl-tex-mac-1600-da-vecchio`: job 164589251529 riuscito (applica, ripristina, applica, con
  riavvii da freddo; poi -da con 108 risposte).
- Meteo: `suono-tex-diag-1600` 164608265909, `suono-skl-tex-diag-vecchio` 164608262167, `suono-tex-meteo-1600-da` 164608063513.
- Kit dalla chiavetta 1.14: job 164589211303 e 164589211332 fermi a «Installa su un disco» (licenze).

Con «allineamento» (commit bab245e7, adattatore `d58c1503…`):
- `suono-tex-predefinito-1600-da` cfl: job 164624474378 riuscito.
- `suono-skl-tex-predefinito-1600-da` skl: job 164624480248 riuscito.
- `suono-tex-kit-1600-da` kit dalla live cfl 1.13: job 164624581132 riuscito (114 risposte, 0 cadute di texture).
- `suono-skl-tex-mac-1600-da` kit da macOS skl 1.13: job 164624365796 riuscito (anche i tre riavvii).

In tutte: WindowServer caduto NO, pannelli e audio ok, Meteo acceso. Rapporti d'arresto presenti anche prima (non nostri):
WeatherIntents (SIGSEGV dentro m27aot), ExcUserFault di Dock e iconservicesagent; nella parte -mac osascript e sudo (gli
spegnimenti tra le fasi).
