# F45e: Meteo del NUC8 BE che si chiude (coda com.apple.weather.localSearch), riprodotto nel simulatore

Solo testo: nomi, offset, poche istruzioni. Nessun file di Apple, nessuna immagine dello schermo. Il rapporto d'arresto vero
del NUC8 BE non è qui.

## Risultato in breve

- **Crash riprodotto nel simulatore, con la firma del NUC**, su cfl/3EA9 con la copia 0.1.5 e con la chiavetta 1.12: dopo una
  ricerca («Roma», «Napoli») e il clic su un risultato, Meteo cade: `EXC_BAD_ACCESS KERN_INVALID_ADDRESS at
  0xfffffffffffffff9`, filo sulla coda `com.apple.weather.localSearch`, cima `ValueWitnesses<OpaqueExistentialBox<1u>>::
  initializeWithCopy` ← `initializeWithCopy for ClosedRange<>.Index` (due volte) ← 8 cornici senza immagine ← **TeaFoundation
  +0x12e734** ← 6 senza immagine ← **TeaFoundation +0x169a37**: le stesse cornici del NUC. Riga di m27aot: `m27aot-crash[Weather]
  SIGSEGV pc c+3732545 addr fffffffffffffff9 arm-lr a+11134`. Frequenza: 2 scelte su 4 in `ea2a735a` (0.1.5, job 164694799160) e
  in `4641c71a` (1.12, job 164724028554); 0 su 4 nella ripetizione 0.1.5 (job 164724048163) e su skl (job 164694715957).
- Meteo aperto e fermo 3 minuti, clic nella barra laterale, sola scrittura nel campo: **mai caduto** (tutte le parti).
- Rete verso Apple presente in tutte le prove (`gsp-ssl.ls.apple.com` 403, `gsp64`/`gspe35`/`configuration` 404, `weatherkit`
  302, `www.apple.com` 200; solo `gspe1-ssl` non risponde): la prova vale. La ricerca lavora davvero (righe `SearchViewModel`).
- Differenza dal NUC: qui la localizzazione è spenta per tutto il sistema (`locationd`: «location disabled system-wide») e non
  c'è Wi-Fi, quindi Meteo usa la località predefinita e la ricerca non parte da sola come sul NUC (posizione trovata,
  geocodifica inversa, «Initializing Search module» a 23 s). Sul NUC la stessa strada (localSearch che risolve una località)
  parte da sola; qui la si fa partire scegliendo un risultato.
- **WeatherIntents cade con lo stesso indirizzo in tutte le prove** (anche F45d, anche con l'adattatore «spento»):
  `pc c+372c3d8`, `_objc_rootDealloc` ← Intents.

## La causa (letta, non corretta): un errore noto di m27aot di Anathema (A14)

macOS 27 è solo arm64: Anathema traduce i programmi (Weather, WeatherIntents) con m27aot, mentre le librerie di sistema
(libswiftCore, TeaFoundation) sono quelle x86_64 di Apple. Le cornici «senza immagine» del NUC sono il codice tradotto di Meteo.

- `c+372c3d8` = libswiftCore +0xb3d8, in una funzione di 5 istruzioni:
  `mov rsi, [rdi+0x18]` (la parola del tipo di un `any P`) → `mov rax, [rsi-8]` (la tabella dei value witness) → `jmp [rax+8]`
  (destroy). Se la parola del tipo vale 1, si legge `1 - 8 = 0xfffffffffffffff9`: è esattamente l'indirizzo del NUC.
- TeaFoundation del NUC: +0x12e734 è dentro `PromiseDeduper.promise(key:loggingKey:createBlock:)`+1156, subito dopo
  `call [rbp-0x30]` (il blocco `createBlock`, cioè il codice tradotto di Meteo); +0x169a37 dopo `call rbx` in una funzione che
  poi chiama `DeferredPromise.reject`. Quindi: Meteo (tradotto) dentro una promessa di TeaFoundation copia un valore Optional
  di un `any P` e libswiftCore x86_64 ci trova 1 al posto del tipo.
- È il problema **A14** di `tools/m27/aot/KNOWN-ISSUES.md` di Anathema (aperto in 0.1.5 `070cf06`, in d7a1104 e nel `main`
  del 30/12): in un Optional di un Optional il codice arm64 scrive 1 per «vuoto», il runtime x86_64 si aspetta 2 (`k << 1`);
  il value witness prende l'1 per un tipo. Anathema lo cita proprio per WeatherIntents. La correzione è la richiesta #536 di
  Anathema (non unita): il runtime di m27aot riconosce le chiamate del programma ai value witness di Optional (destroy,
  initializeWithCopy, assign…, getEnumTag…) e legge l'1 di arm64 come «vuoto». Copre anche `initializeWithCopy`, che è la cima
  della pila del NUC.
- Niente di nostro: nessuna funzione di Metal, del driver o di `HMLMetalAdattatore` nelle pile; WeatherIntents cade uguale
  con l'adattatore «spento»; sul NUC Meteo cade anche con Anathema originale senza Metal. Non c'entrano lingua (it_IT,
  Europe/Rome anche qui), SMBIOS o kext.

## Correzione proposta (non fatta qui)

Il runtime di m27aot è collegato dentro ogni programma tradotto: serve tradurre di nuovo Weather (e WeatherIntents) con il
runtime della #536, cioè una copia nuova di macOS con quella richiesta applicata come patch di Anathema (o aspettare che
Anathema la unisca). Non si può fare con un file nel kit. Metal resta acceso; l'adattatore non va toccato.

## Variante senza adattatore (solo confronto)

`-spento` (adattatore del ramo con `spento` in `/usr/local/hackmate/metal-texture`, job 164724777878 e 164673173430): la
caduta di localSearch non è comparsa (una sola scelta riuscita), WeatherIntents cade uguale (0xfffffffffffffff9); a volte Meteo
cade all'apertura (7-18 s, cfl e skl) con l'errore già noto di F41d (`MTLReportFailure` ← `validateWithDevice:` ←
`validateTextureDescriptor`+81 ← driver+0x30619 ← WeatherMaps), che la regola «validazione» corregge. Nessuna caduta nella
coda `localSearch`.

## Strumenti (ramo prova/f45e)

Parti `suono[-skl]-tex-{predefinito|spento}-1600-ricerca[-vecchio]` in `prova-base-nuova.yml` (da `prova-desktop-a34`):
`ricerca.sh` in macOS (rete, lingua, 3 minuti fermo, barra laterale, ricerca, rapporti con `meteo-arresto.js`, finestra con
`meteo-finestra.js`), `meteo-ricerca.py` sull'host (tastiera e tavoletta USB finte via QMP; lo schermo di QEMU con hml-igd è
nero, quindi la lettura delle parole non serve e i clic si fanno dalla posizione della finestra), cfl con rete Intel
(AnathemaGbE, e1000e), `m27aot_crash_detail=1`, `filtro-chiamata.py` con la modalità `cache` per i `c+` di m27aot.
