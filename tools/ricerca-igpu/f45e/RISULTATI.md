# F45e: Meteo del NUC8 BE che si chiude (coda com.apple.weather.localSearch), provato nel simulatore

Solo testo: nomi, offset, poche istruzioni. Nessun file di Apple, nessuna immagine dello schermo. Il rapporto d'arresto vero
del NUC8 BE non è qui.

## Risultato in breve

- **Nel simulatore Meteo non cade**, né su cfl/3EA9 né su skl/1912, né con la copia 0.1.5 né con la chiavetta 1.12: aperto e
  lasciato fermo 3 minuti, clic nella barra laterale (l'elenco delle località), ricerca di «R», «Roma», «Milano», «Napoli»,
  «Palermo» scritte piano, scelta di un risultato. La ricerca funziona davvero (righe `SearchViewModel`/«Search module» nel
  registro dopo «R» e «Roma»). La rete verso i servizi di Apple c'è (`gsp-ssl.ls.apple.com` 403, `gsp64`/`gspe35`/`configuration`
  404, `weatherkit` 302, `www.apple.com` 200; solo `gspe1-ssl` non risponde): **la prova vale per la rete**.
- **Differenza che conta rispetto al NUC: la posizione.** Nel simulatore i servizi di localizzazione sono spenti per tutto il
  sistema (`locationd`: «location disabled system-wide», BigSwitch 0) e non c'è Wi-Fi: Meteo usa la località predefinita
  (New York) e non chiede mai «dove sono». Sul NUC la posizione c'è, la geocodifica inversa riesce e il campo di ricerca si
  attiva da solo a 23 s, poi la coda `localSearch` cade. Quella strada qui non si può percorrere.
- **La firma è già nel simulatore, in WeatherIntents**, in tutte le prove (anche F45d): `m27aot-crash[WeatherIntents] SIGSEGV
  pc c+372c3d8 addr fffffffffffffff9`, rapporto `EXC_BAD_ACCESS KERN_INVALID_ADDRESS at 0xfffffffffffffff9`, durante la dealloc
  (libobjc `_objc_rootDealloc` ← Intents). Stesso indirizzo del NUC.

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

`-spento` (adattatore del ramo con `spento` in `/usr/local/hackmate/metal-texture`): su cfl Meteo non cade (ricerca uguale);
su skl Meteo cade all'apertura (7-18 s) con l'errore già noto di F41d (`MTLReportFailure` ← `validateWithDevice:` ←
`validateTextureDescriptor`+81 ← driver+0x30619 ← WeatherMaps), che la regola «validazione» corregge. Nessuna caduta nella
coda `localSearch`.

## Strumenti (ramo prova/f45e)

Parti `suono[-skl]-tex-{predefinito|spento}-1600-ricerca[-vecchio]` in `prova-base-nuova.yml` (da `prova-desktop-a34`):
`ricerca.sh` in macOS (rete, lingua, 3 minuti fermo, barra laterale, ricerca, rapporti con `meteo-arresto.js`, finestra con
`meteo-finestra.js`), `meteo-ricerca.py` sull'host (tastiera e tavoletta USB finte via QMP; lo schermo di QEMU con hml-igd è
nero, quindi la lettura delle parole non serve e i clic si fanno dalla posizione della finestra), cfl con rete Intel
(AnathemaGbE, e1000e), `m27aot_crash_detail=1`, `filtro-chiamata.py` con la modalità `cache` per i `c+` di m27aot.
