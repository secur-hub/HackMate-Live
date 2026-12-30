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
