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

## CAUSA TROVATA (30/12, run 52713858796, job «unito 25.8.7» con registro +seh)

**È un difetto di `__C_specific_handler` in ntdll di Wine 11.23, già corretto a monte**: commit di Wine
`5981c270876f88ce405791b54391e8391bca696e` (Wine di sviluppo, 14/12/2026) «ntdll: Stop at the target __except record when unwinding
in __C_specific_handler», dentro `wine-12.0-rc3`. Toglie anche quattro `todo_wine` dai test di ntdll. Diff: 3 righe uguali per
x86_64, arm64ec e arm64 in `dlls/ntdll/unwind.c`:

```c
-            if (table->ScopeRecord[i].JumpTarget) continue;
+            if (table->ScopeRecord[i].JumpTarget)
+            {
+                if (dispatch->TargetPc == base + table->ScopeRecord[i].JumpTarget) break;
+                continue;
+            }
```

Come succede, passo per passo (registro del filo 00f8):
1. LibreOffice entra in un `catch` (FH4): `call_catch_block4` di `vcruntime140_1` di Wine registra il frame `DD330`.
2. Nel catch fa `throw;` (rilancio). Il filtro `cxx_rethrow_filter` risponde EXECUTE_HANDLER e Wine srotola fino al
   `__EXCEPT_CTX` interno di `call_catch_block4` (target 0x28e0 nella DLL).
3. In `vcruntime140_1.dll` di Gcenx (compilata con clang) la tabella degli scope di `call_catch_block4` è:
   ```
   0 begin 0x27e8 end 0x27f8 handler 0x2a10 target 0x28e0   (__EXCEPT interno)
   1 begin 0x27e8 end 0x27f8 handler 0x29a0 target 0        (__FINALLY esterno, primo pezzo)
   2 begin 0x28e0 end 0x2995 handler 0x29a0 target 0        (__FINALLY esterno, secondo pezzo: il corpo dell'except)
   ```
   Il `__C_specific_handler` di Wine 11.23 salta la riga 0 senza guardare che il suo target è proprio quello dello
   srotolamento, e alla riga 1 controlla solo se il target sta nel suo intervallo (no: sta nella riga 2) → **esegue il
   `__FINALLY` esterno troppo presto**: `cxx_catch_cleanup` → `__CxxUnregisterExceptionObject(DD330)` con `rethrow` ancora
   FALSE → **distrugge l'oggetto eccezione** (`__DestructExceptionObject`) e toglie il frame.
4. Poi il corpo dell'except rilancia l'eccezione (con l'oggetto già distrutto); un catch più esterno la prende; lo
   srotolamento ripassa per lo stesso frame e il `__FINALLY` gira una seconda volta → lista vuota:
   Wine originale legge l'indirizzo 8 in `_FindAndUnlinkFrame`; il nostro motore (patch 37) scrive «already unregistered»
   e poi LibreOffice usa l'oggetto distrutto (`read access to FFFFFFFFFFFFFFFF`) o si blocca.

Perché le librerie di LibreOffice lo fanno partire: `vcruntime140_1.dll` di Wine importa `__C_specific_handler` da
`vcruntime140.dll`. Con `vcruntime140=n,b` si usa il `vcruntime140` di Microsoft che l'MSI di LibreOffice mette in
`system32`, e il suo `__C_specific_handler` è quello giusto. Con quello di Wine si inoltra a ntdll (difettoso).

**Per F37b:** portare il commit 5981c27 nel motore (patch nuova in ntdll, 12 righe). Probabilmente la patch 37
(`msvcrt-eccezione-gia-tolta`) curava lo stesso difetto visto dal servizio di installazione di Office: con 5981c27 si può
provare a toglierla (o lasciarla come rete di sicurezza). Prova minima senza LibreOffice: un programma nostro con
`try { try { throw 1; } catch (...) { throw; } } catch (...) {}` compilato con MSVC FH4 o con clang-cl `/EHsc` (x64).
La DLL `vcruntime140_1.dll` del motore va rifatta? No: il difetto è in ntdll, basta `ntdll.dll` corretta.

## Cosa fa partire LibreOffice senza cambiare il motore (giri 52713858796 e 52720330237, macOS 15 Intel)

PDF da un nostro .odt con `soffice --headless --convert-to pdf`, profilo nuovo a ogni prova, limite 240 s.

| prova | Wine 11.23 originale, LO 26.8.4 | wine-unito, LO 26.8.4 | wine-unito, LO 25.8.7 |
|---|---|---|---|
| come viene (base, anche con profilo già creato) | cade (uscita 5, ~35 s) | si blocca 240 s / cade | cade o si blocca |
| tutte le librerie di Visual C++ di LibreOffice (`n,b`) | **PDF** 75-87 s | **PDF** 63-84 s | **PDF** 28-37 s |
| solo `vcruntime140=n,b` | **PDF** 106 s | **PDF** 80 s | **PDF** 38 s |
| solo `concrt140` / solo `msvcp140_*` | cade | cade | cade / si blocca |
| tutte le librerie di Wine (`b`) | cade | si blocca | si blocca |
| win7, win11 | cade | si blocca | cade |
| SAL_DISABLEGL, SAL_SKIA=raster, --nologo..., un solo filo | cade | si blocca | si blocca |
| .docx, .html, .csv con le librerie di LO | **PDF** | **PDF** | **PDF** |
| regola nel registro `AppDefaults\soffice.bin` e `soffice.exe` | **PDF** (.odt e .docx) | **PDF** (.odt e .docx) | **PDF** (.odt e .docx), anche con Wine originale |
| finestra di Writer con le librerie di LO o con la regola | **«prova.odt — LibreOffice Writer» aperta** | **«prova-finestra.odt — LibreOffice Writer» aperta** (con la regola) | si apre l'aggiornamento di LO (`updater.exe`), anche con `ISCHECKFORPRODUCTUPDATES=0` |
| finestra di Writer senza | finestra «Error / Application Error» o niente | «Application Error» | «Application Error» |

Giro 52725532160 (regola, finestra) confermato. Nota: LibreOffice 25.8.7 al primo avvio con finestre apre `updater.exe`
(«Please wait while we update your installation»), anche installato con `ISCHECKFORPRODUCTUPDATES=0`: non è Wine, da capire
(con 26.8.4 non succede). In un giro (52720330237, wine-unito 26.8.4) alcune prove sono uscite con codice 1 in 9 s senza
messaggi; nel giro dopo le stesse sono andate: probabilmente un processo del giro prima non ancora chiuso. Le versioni vecchie (25.2, 24.8, 7.6) non si sono
potute provare: l'archivio downloadarchive.documentfoundation.org risponde 503 ai computer di GitHub.

### La regola da mettere nell'app (nessun file nostro, nessun componente da scaricare, niente AGREE)
Dopo l'installazione di LibreOffice, nell'ambiente «Programmi»:
```
HKCU\Software\Wine\AppDefaults\soffice.bin\DllOverrides   vcruntime140 = native,builtin
HKCU\Software\Wine\AppDefaults\soffice.exe\DllOverrides   vcruntime140 = native,builtin
```
(basta `vcruntime140`; nella prova c'era l'elenco intero). La libreria è quella che l'MSI di LibreOffice mette in
`system32`: se manca (LibreOffice portatile, o un'altra installazione) la regola non fa danni e Wine usa la sua.
Con il motore corretto da F37b (commit di Wine 5981c27) la regola non serve più.
