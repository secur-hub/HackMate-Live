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

## Primo risultato (run 52713858796, job «gcenx, 26.8.4»: Wine 11.23 ORIGINALE di Gcenx, macOS 15 Intel)

- **Il difetto è di Wine in generale, non solo del nostro motore.** Con Wine originale LibreOffice 26.8.4 cade sempre
  (conversione in PDF, uscita 5 dopo circa 35 s, anche con win7/win11, impostazioni SAL, profilo già creato, .docx, .html):
  ```
  trace:seh:find_catch_block4 matched type ... in tryblock 0 catchblock 0      (eccezione com.sun.star.container.NoSuchElementException)
  trace:seh:RtlUnwindEx code=80000029 flags=3 end_frame=0000000EF91DF730 target_ip=...
  trace:seh:RtlUnwindEx calling handler 00006FC9C3344B00 (... frame=ef91dc270 ...)   returned 1
  trace:seh:RtlUnwindEx calling handler 00006FC9C3344B00 (... frame=ef91dd3c0 ...)
  trace:seh:__CxxUnregisterExceptionObject (0000000EF91DD400)
  trace:seh:_FindAndUnlinkFrame (0000000EF91DD400)
  trace:seh:dispatch_exception code=c0000005 (EXCEPTION_ACCESS_VIOLATION) addr=... (ucrtbase.dll+00025b73)  info[1]=0000000000000008
  ```
  Lettura: siamo dentro un blocco catch (FH4, `call_catch_block4` di `vcruntime140_1` di Wine, frame ef91dd3c0); dentro quel
  catch parte una nuova eccezione UNO che viene presa da un try della stessa funzione (end_frame ef91df730, più in alto).
  Lo srotolamento consolidato passa per il `__FINALLY` di `call_catch_block4` e toglie il frame del catch esterno; ma la
  lista è già vuota, e in Wine originale `_FindAndUnlinkFrame` legge l'indirizzo 8 (`cur->next` con `cur` nullo).
  Nel nostro motore la patch 37 salta questo caso con «already unregistered» e poi LibreOffice cade più avanti.
- **Cosa lo fa partire senza toccare il motore:** usare le librerie di Visual C++ che l'MSI di LibreOffice installa in
  `system32` (sono di Microsoft, le porta LibreOffice: nessun file nostro):
  `WINEDLLOVERRIDES="vcruntime140,vcruntime140_1,msvcp140,msvcp140_1,msvcp140_2,msvcp140_atomic_wait,msvcp140_codecvt_ids,concrt140,vcomp140=n,b"`.
  Con Wine originale: .odt → PDF in 75 s (20917 byte), .docx → PDF in 73 s, anche aggiungendo `ucrtbase=n,b` (87 s). 3 su 3.
- Dopo l'installazione in `system32` sono di Microsoft: vcruntime140, msvcp140_1, msvcp140_atomic_wait, msvcp140_codecvt_ids,
  concrt140. Restano di Wine vcruntime140_1, msvcp140, msvcp140_2, vcomp140, ucrtbase (l'MSI non le sovrascrive: la
  versione dei file di Wine è più alta). Quindi con la regola sopra si usano il `vcruntime140` di Microsoft e il
  `vcruntime140_1` di Wine, che importa quello di Microsoft.
- Per F37b: il caso da correggere è «catch dentro un catch nella stessa funzione» con `__CxxFrameHandler4` (handler4.c):
  lo srotolamento verso un try della stessa funzione non deve eseguire la pulizia di `call_catch_block4` del catch ancora
  attivo (o deve farla una volta sola). Da guardare anche except.c (`call_catch_block`, FH3) per lo stesso caso.
