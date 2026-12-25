# A36: macOS 27 con più processori nel simulatore (25/12)

Ramo `prova/a36` (da `prova/f11`: simulatore con le correzioni del panic «EL[0]», copia `d7a1104` con la lista di
fiducia). Domanda: la chiavetta del PC di un amico (i5-6600, HD 530, 4 core senza Hyper-Threading) può partire con
tutti i processori invece che con `cpus=1`?

## Cosa è cambiato sul ramo

- `tools/ricerca-igpu/chiavetta-intel.sh`: interruttore `HML_CPUS`.
  - vuoto: come oggi (il passo 70 di Anathema mette `cpus=1`);
  - `0`: `M27_CPUS=0` al passo 70 e ogni `cpus=` tolto da `xargs.txt`: partono tutti i processori;
  - un numero N: come `0`, poi `cpus=N` in `xargs.txt`.
  - Serve toglierlo e non aggiungerlo: il kernel prende la prima occorrenza di `cpus=`.
- `.github/workflows/prova-igpu-macos.yml` (solo su questo ramo; su `main` il file c'è già, quindi non è servito
  metterci niente), input nuovo `cpu`:
  - vuoto o `1`: come sempre (`-smp 1`, `cpus=1`);
  - `N`: `-smp N,sockets=1,cores=N,threads=1` e `HML_CPUS=0` (con `metal=live` la chiavetta la fa lo script della
    live: lì passa `M27_CPUS=0`);
  - `CxT`: C core da T thread (`4x2` = 8 processori, come un i7 con Hyper-Threading);
  - un passo che rilegge `xargs.txt` dalla chiavetta e si ferma se c'è ancora `cpus=1`;
  - un servizio di launchd nel disco (`tools/ricerca-cpu/a36/cpu.sh`, solo testo) che scrive sulla seriale righe
    `HMLCPU`: `hw.ncpu`, `hw.activecpu`, argomenti di avvio, carico, programmi che usano più processore;
  - nei registri una sezione «più processori»: panic, «IPI timeout», tempo non monotono, crash, righe del caricatore
    e del kernel sui processori e sul TSC, `info cpus` di QEMU.
- Tutte le prove: macchina AMD di GitHub (4 processori veri, EPYC 9V74), macOS con `EPYC-Rome`, come F7.

## Run

| Run | Prova | Processori | Esito |
| --- | --- | --- | --- |
| `51776834568` (R1) | skl, `metal=live`, copia 0.1.0 `51178794578`, 35 min | 4 | **riuscita**: `hw.activecpu` 4, nessun panic, nessun crash; CompositorMetal per tutta la prova, 24.323 command buffer a 1990 s, 0 errori |
| `51781419267` (R2) | come R1 | 4 | **riuscita**: 4 processori, nessun panic; 19.308 command buffer a 1500 s, 0 errori |
| `51781421913` (R3) | come R1 | 4 | **riuscita**: 4 processori, nessun panic; 18.490 command buffer a 1500 s, 0 errori |
| `51776837046` (R4) | come R1, confronto | 1 | riuscita, come F7 (`51638919697`): 17.219 command buffer a 1500 s |
| `51776983428` (R5) | skl, `metal=si-iop`, `adattatore=driver`, copia `d7a1104` `51586887077` con la lista di fiducia (come F11), 30 min | 4 | **avvio riuscito, schermo fermo dopo 5 min**: 4 processori, nessun panic, nessun crash, 56 pipeline; però WindowServer smette di mandare lavoro a 300 s (2.075 command buffer, poi più niente). Le sue pile a 300 s sono tutte in attesa di messaggi: non è bloccato, non ha niente da disegnare. Vedi sotto |
| `51781442411` (R6) | cfl, `metal=live`, copia 0.1.0, 35 min | 8 (4x2) | **riuscita ma lenta**: `hw.activecpu` 8, nessun panic; 8 processori virtuali su una macchina che ne ha 4, carico 18-23, WindowServer fino al 170%, tre «VBlank Timeout» del driver dello schermo, 8.519 command buffer a 1500 s (metà del ritmo) |
| `51786190735` (R7) | come R5, ripetuta | 4 | **riuscita**: 4 processori, nessun panic, nessun crash; finestra di accesso (SecurityAgent) a 141 s dall'avvio; composizione continua per tutta la prova (30.559 immagini nuove sullo schermo a 1770 s) |
| `51786132510` (R8) | come R5, confronto | 1 | **non arriva alla composizione**: carico 186, finestra di accesso solo a 656 s dall'avvio; WindowServer consuma 7 minuti di processore aspettando il compilatore degli shader, resta a 10 pipeline su 56 e 16 command buffer, poi lo schermo si spegne («nessun transcoder»). Nessun panic. Con un processore F11 (`51663470721`) era invece riuscita |

Le run `51781424008`, `51786130084`, `51786144495`, `51786165882` sono finite su macchine Intel al passo «Macchina
giusta» e si sono rilanciate da sole: non contano.

## Tempi

Secondi da quando QEMU parte a quando la composizione con Metal va avanti di continuo (più di 100 immagini nuove sullo
schermo del simulatore). È il tempo fino alla finestra di accesso: la copia non entra da sola nella scrivania (Dock e
Finder non partono in nessuna prova, nemmeno con un processore).

| Copia | 1 processore | 4 processori |
| --- | --- | --- |
| 0.1.0, skl, `live` | 390 s (R4), 390 s (F7) | 270 s (R1), 240 s (R2), 300 s (R3): **circa 30% prima** |
| `d7a1104`, skl, `si-iop` | 540 s (F11 `51663470721`); mai (R8) | 300 s (R5), 240 s (R7): **circa la metà** |
| 0.1.0, cfl, `live` | — | 330 s (R6, 8 su 4 veri) |

- Finestra di accesso (SecurityAgent acceso, secondi dall'avvio di macOS, solo R7 e R8 con lo script nuovo): 141 s
  con 4 processori, 656 s con uno.
- Compilazione degli shader di WindowServer (55-56 pipeline pronte, secondi da quando parte WindowServer): 190-200 s
  con 1 processore (R4, F7), 150-190 s con 4 (R1-R3). **Non cambia**: la compila un solo `MTLCompilerService` alla volta,
  che con 4 processori ne usa uno (100%). Il tempo di processore del compilatore è 14-26 s in tutte le prove.
- Il guadagno vero è nel resto dell'avvio: con un processore, 5 minuti dopo l'avvio il carico medio è 80 (R4) e
  Spotlight (`mds`, `mds_stores`) si mangia il processore per 8 minuti; con 4 processori il carico resta sotto 6 e
  Spotlight usa 1,5-2 processori senza togliere niente a WindowServer.
- Con 8 processori virtuali su 4 veri (R6) tutto va più piano: non è una misura di un i7 vero.

## Processori, orologio e panic

- In tutte le prove con più processori: `AnathemaACPI: registered N CPUs before ml_set_max_cpus` (la correzione della
  commpage c'è già nella 0.1.0), `hw.ncpu` = `hw.activecpu` = `hw.physicalcpu` = N, `machdep.cpu.core_count` giusto.
- Il caricatore vede la macchina virtuale e scrive `hypervisor: kernel lock and tlb shootdown timeouts at the kernel's
  own vm value (slto_us)`, poi applica `lock_panic_timeout << 6`. Sono le due correzioni di Anathema per «IPI timeout»
  (`60717e8e`, `90943735`): **ci sono già nella 0.1.0 `8083935`** e nella `d7a1104`.
- **Nessun «IPI timeout», nessun panic per tempo non monotono, nessun panic in 6 avvii con più processori** (R1, R2,
  R3, R5 e R7 con 4, R6 con 8), né nei due con uno. Il problema noto a monte («un avvio su tre» con `-smp 4`)
  era prima di queste correzioni.
- Il kernel scrive `Unsynchronized TSC for cpu N` quando un processore virtuale parte in ritardo (R5, R6: fino a 9,7
  milioni di cicli con 8 su 4). È solo un avviso, non ha dato panic. Sul PC vero il BIOS allinea i TSC dei core: è il
  tema di A37 (con la 0.1.0 manca la correzione del TSC `7d2d31f9`/`ab61f5b9`, che c'è solo nel `main`).
- Nessun programma in crash (`m27aot-crash`), nessun errore di `libdispatch` (era il sintomo della commpage sbagliata).

## R5: schermo fermo con la copia `d7a1104`

- In R5 WindowServer compone fino a 300 s (2.075 command buffer, 56 pipeline, 0 errori) e poi non manda più lavoro:
  lo schermo del simulatore resta sulla stessa immagine per 25 minuti.
- Non è un blocco: le pile di WindowServer a 300 s sono tutte in attesa di messaggi (`mach_msg`, `CGXRunOneServicesPass`,
  il server di Core Animation), nessuna in un lock; WindowServer usa il 4% di processore, il sistema è fermo (carico 0,3),
  nessun panic, nessun crash.
- R7, con lo stesso identico ingresso, compone per tutti i 30 minuti. Quindi non si ripete e non dipende dai
  processori in modo evidente: con ogni probabilità in R5 sullo schermo non si muoveva niente (nelle altre prove la
  composizione continua viene da qualcosa che cambia sulla finestra di accesso). Senza l'immagine dello schermo
  (F14, cifrata) non si può dire di più.
- Il confronto con un processore sulla stessa copia (R8) va peggio di tutti: il sistema è così carico (186) che
  WindowServer non finisce le pipeline. Con un processore la copia `d7a1104` nel simulatore è al limite (F11 riuscita,
  R8 no); con 4 processori 2 avvii su 2 arrivano alla finestra di accesso.
- Cosa servirebbe per capire R5: la prova con l'immagine cifrata dello schermo (F14) e `cpu=4`, oppure le pile di tutti
  i thread di WindowServer ogni minuto (oggi solo a 45, 150, 300, 600 e 1200 s).

## Cosa vuol dire per il PC di un amico

- Nel simulatore, sulla strada della sua chiavetta (copia 0.1.0, HD 530, `metal=live`), **4 processori funzionano**: 3
  avvii su 3 senza panic, la composizione Metal come con un processore, avvio fino alla finestra di accesso circa il 30%
  più veloce. Anche sulla copia `d7a1104` (strada del prossimo Anathema) 2 avvii su 2 senza panic.
- La compilazione degli shader di WindowServer non diventa più veloce (un solo compilatore alla volta): resta il
  minuto e mezzo-tre minuti già visto, ma il resto del sistema non si ferma mentre compila.
- Non dice niente sul TSC e sulla gestione dell'energia di uno Skylake vero (la macchina virtuale è un EPYC; XCPM su
  AMD è spento dal caricatore): per questo serve la prova sul PC vero.
- Prova consigliata sul PC vero, senza rifare la chiavetta: `\anathema\xargs-try.txt` con la riga di `xargs.txt` senza
  `cpus=1` (una sola partenza, poi torna da solo a `xargs.txt`); se arriva alla scrivania, `sysctl hw.activecpu`
  (atteso 4) e `sysctl machdep.tsc.frequency`. Se si ferma presto («IPI timeout» o «non-monotonic»), si riparte da
  solo con `cpus=1` e il `boot.log` della partenza fallita serve ad A37.

## Per la live (A38) e per chi riprende

- Nella live la chiavetta la fa `costruisci-in-alpine.sh intel` con `chiavetta-intel.sh`: basta passare
  `M27_CPUS=0` al passo 70 (con `metal=live` questa prova fa proprio così) oppure usare `HML_CPUS` di questo ramo.
  Il passo di controllo del workflow mostra come rileggere `xargs.txt` dalla chiavetta.
- Lo script `cpu.sh` si può riusare per altre prove: dice quanti processori vede macOS e quando arriva la finestra di
  accesso (righe `HMLCPU`).
- Le prove con 8 processori vanno fatte su una macchina con almeno 8 processori veri; quelle di GitHub ne hanno 4.
