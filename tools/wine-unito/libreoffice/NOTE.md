# LibreOffice nel motore wine-unito: note di F37b (correzione nel motore)

## Cosa si vede
Nella prova F32d (run 52658161661, macOS 15 Intel) LibreOffice 26.8.4 x64 si installa, ma `soffice.bin` cade subito:
`err:seh:__CxxUnregisterExceptionObject frame ... already unregistered: head 0, exception 0, saved 0, in_use 1`
ripetuto, poi `Unhandled page fault on read access to FFFFFFFFFFFFFFFF`.

## Da dove viene il messaggio
Il messaggio non è di Wine: lo scrive la nostra correzione 37 (`37-msvcrt-eccezione-gia-tolta.patch`, ramo
prova/office-patch), fatta per il servizio di installazione di Office. Wine originale, nello stesso caso, legge
l'indirizzo 8 e cade. La 37 evita la caduta ma non spiega chi toglie due volte la stessa eccezione: in LibreOffice
il problema arriva più avanti (lettura a FFFFFFFFFFFFFFFF).

In Wine l'eccezione C++ "corrente" di un filo è una lista (`frame_info_head`) più `exc_record`. Ogni blocco catch
la registra (`__CxxRegisterExceptionObject` in `call_catch_block`/`call_catch_block4`) e la toglie alla fine con un
`__finally` emulato (`cxx_catch_cleanup`), che su x86_64 è un frame nella lista del TEB chiamato da `RtlUnwindEx`.
"saved 0" vuol dire che il frame era il primo della lista: qualcuno lo ha già tolto e poi lo si toglie di nuovo.

## La causa (trovata il 30/12)
- Su Linux, con Wine 11.23 più le correzioni di Office compilato con **mingw gcc**, LibreOffice 26.8.4 parte e converte in PDF
  senza nessun errore (run 52715781645). Su Mac cade anche con il Wine 11.23 **originale** di Gcenx (F37a, run 52713858796).
  La differenza non è il Mac: è il compilatore delle parti Windows di Wine. Con **clang 19 o più nuovo** (Arrack, Gcenx)
  `include/excpt.h` accende `USE_COMPILER_EXCEPTIONS` e le `__TRY/__EXCEPT/__FINALLY` di Wine diventano `__try/__except/__finally`
  veri, gestiti da `__C_specific_handler`; con gcc restano frame nella lista del TEB.
- `call_catch_block4` (vcruntime140_1) e `call_catch_block` (ucrtbase) hanno la forma
  `__try { __try { catch } __except(cxx_rethrow_filter) { ...; RaiseException } } __finally { cxx_catch_cleanup }`.
  Un `throw;` dentro un catch di Visual C++ con `__CxxFrameHandler4` arriva a `cxx_rethrow_filter` (il funclet del catch non ha
  tryblock e non riconosce il rilancio), che risponde «esegui». `__C_specific_handler` srotola la funzione fino al `__except`, ma
  in Wine 11.23 non si ferma al record di quel `__except`: chiama anche il `__finally` esterno, perché clang mette il codice del
  `__except` fuori dall'intervallo del `__finally`. La pulizia gira subito (toglie l'eccezione corrente e può distruggerla) e poi
  una seconda volta all'uscita vera: è il «already unregistered» con `in_use 1` della correzione 37, e poi la lettura a FFFFFFFFFFFFFFFF.
- Wine lo ha corretto dopo l'11.23: `91c8ca4b61` (msvcrt) e `5981c27087` (ntdll), 14 dicembre 2026, «Stop at the target __except
  record when unwinding in __C_specific_handler».
- Riprodotto qui: `eccezioni.exe` (prova 10, stessa forma di `call_catch_block4`) con ucrtbase compilato con clang 19: `__finally`
  eseguito **2 volte**; con le due correzioni: 1 volta, tutte le prove ok. Con ucrtbase compilato con gcc: 1 volta anche senza.

## La correzione
`tools/wine-unito/finally-una-volta.patch`: i due commit di Wine così come sono (solo `dlls/msvcrt/except.c` e
`dlls/ntdll/unwind.c`), agganciata in `compila.sh` dopo `cartelle-utente.patch`. Cambia ucrtbase, msvcrt, msvcr* e ntdll, già
ricompilate dal motore. La correzione 37 resta.

## Prove su Linux con clang 19 (run 52719513567)
- Prima della correzione: `eccezioni.exe` prova 10 rossa (`__finally` 2 volte); LibreOffice non fa il PDF (fermato dopo 300 s).
  Traccia `+seh`: catch di `com.sun.star.container.NoSuchElementException` (FH4), nel catch un `throw;` (info tutte a 0) da
  kernelbase; `__CxxUnregisterExceptionObject` del frame del catch una prima volta subito, poi di nuovo → «already unregistered,
  in_use 1» (20 volte).
- Dopo la correzione: tutte le prove di `eccezioni.exe` ok, PDF fatto (19013 byte), nessun «already unregistered».

## Prova sul Mac con il motore compilato (run 52719780483, job libreoffice, macOS 15 Intel)
Motore unito ricompilato con `finally-una-volta.patch` (81 correzioni): rispetto al motore 52658185481 cambiano solo i file attesi
(ntdll, ucrtbase, msvcrt, msvcr80-120 a 64 bit), il resto è ripreso byte per byte.
- Motore nuovo: `eccezioni.exe` 0 errori; LibreOffice 26.8.4 installato in 136 s; `--headless --convert-to pdf` di un .html nostro
  fatto in 63 s la prima volta e 22 s la seconda (19013 byte); Writer con la finestra acceso dopo 60 s, nessuna riga di caduta.
- Motore di prima (52658185481): `eccezioni.exe` 3 errori (prove 6, 7 e 10: `__finally` due volte); PDF non fatto (fermato a 400 s,
  due volte); 21 righe «already unregistered» e `Unhandled exception` con winedbg.

- Stesso giro, prove del motore («solo blocchi e testo»): costruisci, office (caratteri, serie Office, difetti minori, prova
  ripetuta, cartelle del prefisso copiato, servizio con finestra, attività), nome e misure (2 Mac) tutti verdi. Non girati in questo
  giro: giochi, linux, finestre, disegno, d2d1 (non toccano i file cambiati in modo diverso da ntdll; da rifare all'unione).

## Strumenti su questo ramo
- `eccezioni.cpp`, `eccezioni.sh`: programma nostro (clang, bersaglio MSVC, solo librerie di Wine) con gli schemi
  del bridge UNO di LibreOffice: catch annidati, rilancio, `__try/__except` che prende un'eccezione C++ dentro un
  catch e legge `__current_exception()`, `__finally` intorno a `__except`.
- `giro.sh` e `.github/workflows/prova-libreoffice-wine.yml`: Wine 11.23 con le correzioni di Office compilato su
  Linux (runner di GitHub), programma di prova, LibreOffice installato, conversione in PDF e traccia `+seh`,
  prima e dopo le correzioni `*.patch` di questa cartella.

## Diario
- 30/12: ricerca. Nel Wine di sviluppo dopo l'11.23 c'è `91c8ca4b61` (msvcrt: `__C_specific_handler` si ferma
  al record `__except` di arrivo durante lo srotolamento): senza, un `__finally` che sta intorno a un `__except`
  può essere eseguito due volte. È un candidato, da verificare con la traccia.
