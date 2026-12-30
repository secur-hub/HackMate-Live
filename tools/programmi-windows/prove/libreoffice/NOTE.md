# LibreOffice nel nostro Wine (F37a): note di lavoro

Note condivise con F37b (correzione nel motore, ramo `prova/f37b`). Si aggiornano a ogni giro.

## Che cosa si vede in F32d (run 52658161661, LibreOffice 26.8.4 x64, motore wine-unito)

```
0114:err:seh:__CxxUnregisterExceptionObject frame 000000886E9DCF40 already unregistered: head 0000000000000000, exception 0000000000000000 (0), saved 0000000000000000, in_use 1
0114:err:seh:__CxxUnregisterExceptionObject frame 000000886E9DCF80 already unregistered: head 0000000000000000, ...
wine: Unhandled page fault on read access to FFFFFFFFFFFFFFFF at address 00006F9720FBBEE1 (thread 0114), starting debugger...
```

## Da dove viene il messaggio

- Non è di Wine originale: lo scrive la nostra patch `37-msvcrt-eccezione-gia-tolta` (ramo `prova/office-patch`, dentro wine-unito),
  messa per il servizio di installazione di Office. In Wine 11.23 originale lo stesso caso legge l'indirizzo 8 in `_FindAndUnlinkFrame`
  (lista vuota, `cur->next` con `cur` nullo) e cade subito.
- La lista è quella dei «frame» delle eccezioni C++ del filo (`thread_data->frame_info_head`, in ucrtbase di Wine).
  La riempie e la svuota Wine stesso in `call_catch_block` (except.c per `__CxxFrameHandler3`, handler4.c di `vcruntime140_1` per
  `__CxxFrameHandler4`): `__CxxRegisterExceptionObject` prima del blocco catch, `__CxxUnregisterExceptionObject` nel `__FINALLY`.
- `in_use 1` vuol dire che il blocco catch ha rilanciato l'eccezione (`throw;`), `head 0` che al momento della pulizia la lista è
  già vuota: il frame è stato tolto una volta (o non è mai stato messo nella lista di questo modulo). Con la patch 37 Wine salta la
  pulizia e va avanti, ma lo stato dell'eccezione corrente resta sbagliato e poco dopo LibreOffice legge `FFFFFFFFFFFFFFFF`.
- Ipotesi da verificare con i registri `+seh,+loaddll`:
  1. mescolanza di runtime: LibreOffice installa con l'MSI le sue librerie di Visual C++ (`vcruntime140*.dll`, `msvcp140*.dll`);
     se un pezzo usa quelle di Wine e un altro quelle portate da LibreOffice, i frame finiscono in due liste diverse;
  2. rilancio annidato (`throw;` dentro un catch dentro un altro catch, FH4) che Wine pulisce due volte durante lo srotolamento.

## Giro di prova

Workflow `prova-libreoffice-f37.yml` (parte a ogni push di `prova/f37a`), script `prova.sh`, versioni e varianti in `giro.txt`.
