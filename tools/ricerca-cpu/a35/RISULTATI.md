# A35: perché macOS 27 sotto Anathema usa un solo processore, e se si può togliere il limite

25/12, solo lettura (nessuna run). Fonti: il nostro repository (rami `main`, `prossima-versione`, `guida/metal-intel`) e il
clone di Anathema (`git fetch` del 25/12, `main` a monte `ca6fd015`). Le appartenenze dei commit sono controllate con
`git merge-base --is-ancestor`. Nessun file di Apple, nessun nome di persona.

## In breve

- `cpus=1` non lo mettiamo noi: viene **dal passo 70 di Anathema** (`70-stick-portable.sh`), che lo scrive in
  `\anathema\xargs.txt` a meno che non si esporti `M27_CPUS=0`. Nessuno dei nostri script, e nessun workflow, imposta
  `M27_CPUS`: per questo tutte le nostre chiavette, compresa la chiavetta completa di D, partono con un solo thread.
- Il loro **installatore** invece non mette più `cpus=1` dal 20/12 (`22ba390a`), e quel commit **c'è già nella 0.1.0**.
  Chi installa Anathema 0.1.0 con il loro programma parte quindi con tutti i processori. Il passo 70, che è uno strumento
  per gli sviluppatori, è rimasto prudente.
- Tutte le correzioni per più processori che riguardano anche i PC veri **ci sono già nella 0.1.0**. Quelle che mancano
  nella 0.1.0 (TSC, `7d2d31f9` e `ab61f5b9`) servono soprattutto quando il firmware lascia i contatori dei core sfasati
  (visto solo su un portatile AMD). La seconda riguarda l'orologio anche con un solo processore.
- **Verdetto per il PC di un amico (i5-6600, 4 core e 4 thread):** sì, si può provare subito con
  `\anathema\xargs-try.txt`. Vale per una sola partenza, e il caricatore 0.1.0 lo gestisce (codice letto, sotto). Il rischio
  è basso: nel caso peggiore c'è un panic o un blocco, si spegne il PC e la partenza dopo torna da sola a `cpus=1`.
  Istruzioni nel § 3.

## 1. Dove nasce `cpus=1`

| Dove | Che cosa fa | `cpus=1`? |
| --- | --- | --- |
| Anathema `tools/m27/r273/pipeline/70-stick-portable.sh` alla `8083935` (0.1.0), riga 439 | `CPU_ARGS=" cpus=1"; [ "${M27_CPUS:-1}" = 0 ] && CPU_ARGS=""` e poi `printf` della riga in `$S/xargs.txt` | **sì**, salvo `M27_CPUS=0` |
| lo stesso file alla `d7a1104` (riga 485) e nel `main` a monte (riga 484) | uguale; in più `${LIST_ARGS}` (lista di fiducia) | **sì**, salvo `M27_CPUS=0` |
| `70-stick.sh` (versione per Mac) alla `8083935` (riga 241) e alla `d7a1104` (riga 273) | uguale | **sì**, salvo `M27_CPUS=0` |
| `mk_helper_stick.sh` (chiavetta di servizio per l'installazione nella macchina virtuale) | `cpus=1` scritto fisso | sì (non la usiamo sul PC) |
| `debian/vm.sh` | `SMP`, 1 per difetto: «more than one also needs a stick built with M27_CPUS=0» | — |
| installatore di Anathema `crates/anathema-core/src/kc.rs` e `DEFAULT_ARGS` del caricatore (`boot_data.rs`), dalla `22ba390a` (20/12, **già nella 0.1.0**) | riga senza `cpus=` | **no** |
| nostro `tools/ricerca-igpu/chiavetta-intel.sh` (`main` riga 182, `prossima-versione` e `guida/metal-intel` riga 204) | lancia `./70-stick-portable.sh` con `M27_KEXT_LINUX=1` e, se `HML_RETE=1`, `M27_NET=1`; non tocca `M27_CPUS`. `HML_XARGS` **aggiunge** in fondo alla riga | sì (dal passo 70) |
| nostro `rootfs-overlay/.../anathema/costruisci-in-alpine.sh` (`main` riga 367, `prossima-versione` 396, `guida/metal-intel` 480: `passo 70-stick ./70-stick-portable.sh`); la fase `intel` e la fase `corredo` passano da `chiavetta-intel.sh` | non tocca `M27_CPUS` (la variabile `cpus` alla riga 54/60/66 è solo il numero di lavori della compilazione) | sì (dal passo 70) |
| `.github/workflows/chiavetta-completa.yml` (`guida/metal-intel`, `ANATHEMA_REV` `808393528dd1…` = 0.1.0) | `importa risultato` della copia `51178794578` (chiavetta fatta dal passo 70 di quella run), poi `corredo` (un caricatore per ogni scheda Intel, sempre col passo 70); niente `M27_CPUS` né `HML_XARGS` | sì |
| altri workflow del repository | solo `prova-desktop-a34.yml` ammette `M27_CPUS=[01]` fra gli interruttori; nessuno lo mette a 0 per difetto | — |

**Perché `HML_XARGS`/l'input `argomenti` non bastano:** aggiungono in fondo, e `PE_parse_boot_argn` di XNU prende la
prima occorrenza (STATO, § 3.4c). `cpus=4` messo dopo `cpus=1` non conta: serve `M27_CPUS=0` al passo 70, oppure togliere
` cpus=1` dalla riga.

**La riga che c'è sulla chiavetta dell'amico** (`\anathema\xargs.txt` nella partizione EFI del disco con macOS, sia con il
caricatore della copia sia con uno del corredo Intel: tutti e due vengono dal passo 70 della 0.1.0 senza interruttori
che cambiano gli argomenti):

```
-v keepsyms=1 debug=0x14e npci=0x3000 dart=0 cpus=1 kt_fixed_zones=200 kt_var_heaps=6 rd=uuid boot-uuid=<UUID della copia> ipc_control_port_options=0 serial=3 anxlog=1 dk=0x8001 anxcsrint=1 m27aot_crash_detail=1
```

(`m27aot_crash_detail=1` perché `M27_CRASH_DETAIL` non è impostato; niente `anacpi_events=1` perché `M27_LAPTOP` non
c'è. All'avvio il caricatore toglie `serial=3` se il PC non ha una porta COM1, ma solo in memoria: il file resta com'è.)

## 2. Le correzioni di Anathema per più processori

| Commit (data) | Che cosa risolve | 0.1.0 `8083935` | `d7a1104` | Riguarda |
| --- | --- | --- | --- | --- |
| `5375fcfa` (20/11), `df18e9be`, `79eca8cc` (1/12) | primi avvii con più CPU (AMD a 4 core in QEMU, senza `cpus=1`) | sì | sì | storia |
| `9cd0bdab` (8/12) | `\anathema\xnosmt` (file vuoto): il caricatore passa al kernel una copia della MADT senza i secondi thread, quindi un thread per core. I bit dei thread si leggono da CPUID (foglia 0xB) | sì | sì | PC veri con Hyper-Threading |
| `ffe84abe` (8/12) | `xmark-273.bin` toglieva il bit HTT di CPUID: con 2 o più core `cpu_thread_alloc` divideva per zero. Ora HTT resta | sì | sì | **tutti** i PC con più core |
| `1baa6de9` (8/12) | su Intel non si applicano più le due patch `rdmsr 0x35` (1 core e 1 thread) della serie AMD: con 2 o più CPU `x86_validate_topology` andava in panic («1 threads but 2 registered from MADT») | sì | sì | **PC Intel veri** |
| `e4a15144` (8/12) | `xargs-try.txt` / `xkc-try.bin`: una sola partenza di prova | sì | sì | tutti |
| `05e10424`, `8840314b` (12/12) | appunti: con più CPU in QEMU `launchd` (tradotto da m27aot) andava in crash | sì | sì | — |
| `ccb18a4c` (13/12) | m27aot: le cache dei puntatori a funzione pubblicate con release/acquire (una corsa fra CPU nei programmi tradotti) | sì | sì | **tutti** (programmi della copia) |
| `c766c05c` (13/12) | **commpage**: AnathemaACPIPlatform chiamava `initCPUInterruptController` (cioè `ml_set_max_cpus`, che sveglia `commpage_populate`) prima di `ml_processor_register`, quindi la commpage diceva 1 CPU. libdispatch dimensiona su quel numero la sua memoria per CPU, e i processi andavano in crash sulla CPU 1 (`kernelmanagerd`). Ora le CPU si registrano prima: commpage 02 02 02, desktop con `-smp 2` e `-smp 4`. (Il titolo del commit parla d'altro, il blocco è in `platform.cpp`.) | sì | sì | **tutti** |
| `60717e8e` (13/12) | «IPI timeout, unresponsive CPU»: `xmark.bin` nasconde il bit hypervisor, quindi in macchina virtuale il kernel teneva i timeout di spinlock e TLB da PC vero (0,5 s). Un vCPU fermato dall'host non rispondeva in tempo. **Solo se CPUID dice hypervisor**, il caricatore aggiunge `slto_us=32000000`. Risultato: 6 avvii su 6 a 4 CPU | sì | sì | **solo macchine virtuali** |
| `90943735` (16/12) | lo stesso per `lock_panic_timeout` (×64), con patch del kernel solo in VM (`patches::vm_patches`) | sì | sì | **solo macchine virtuali** |
| `edd45517` (14/12) | passo 70: `M27_CPUS=0` toglie `cpus=1`; `SMP` per la macchina virtuale | sì | sì | — |
| `22ba390a` (20/12) | installatore e `DEFAULT_ARGS`: niente più `cpus=1`; nasce `docs/one-cpu-fallback.md` (con un «IPI timeout» si torna a una CPU con `xargs-try.txt` + `cpus=1`) | sì | sì | tutti (ma non il passo 70) |
| `7d2d31f9` (23/12, con `edd4903d`) | TSC: ogni processore confronta il suo contatore con quello che lo avvia e lo corregge se è sfasato di più di 500 tick (`anxtsc=0` la spegne). XNU stampa solo «Unsynchronized TSC» e va avanti, poi «Non-monotonic time» al primo thread che cambia CPU. Visto su un Lenovo Legion AMD (5 s di sfasamento lasciati dal firmware). Vale anche dopo il risveglio da S3 | **no** | sì | PC veri con più CPU (soprattutto AMD) |
| `ab61f5b9` (24/12) | velocità del TSC misurata col timer ACPI PM invece che con l'attesa del firmware di 100 ms (orologio lento dello 0,2 % su un Lenovo) | **no** | sì | PC veri, **anche con una sola CPU** |
| `a7ecf478` (23/12) | AnathemaACPIPlatform: override della MADT per gli IRQ ISA anche se «edge, active high» | no | sì | interrupt, non le CPU |
| dopo `d7a1104` (`main` a monte, 205 commit) | nulla di nuovo su CPU, SMP, TSC o MADT | — | — | — |

**Che cosa dicono i loro documenti.**
- `PROGRESS.md` (tabella «All cores»): Dell OptiPlex 9020 (Haswell, 4 core) ✅ «4 cores, one install» (installazione col
  programma grafico il 20/12, desktop su tutti i core, con una pausa del kernel di circa due minuti all'inizio di
  quell'avvio); Dell XPS 8700 (i7-4790K, **4 core e 8 thread**) al login «without `cpus=1`»; HP ProDesk 400 G5 (Coffee
  Lake) ✅; Ryzen 5 5500 ✅ 12 thread (prove con `cpus=2`, `cpus=4` e senza limite, un avvio ciascuna); HP 14" Raptor
  Lake 🟡 `cpus=2` («with `cpus=4` or more the boot sometimes stalls at `cpu 1`», processore ibrido, non è dei nostri).
  QEMU 🟡: un avvio a 4 CPU su tre con «IPI timeout» **prima** di `60717e8e`, dopo 6 su 6.
- `docs/hardware.md`: i tester con l'installatore 0.1.0/0.1.1 (quindi senza `cpus=1`) arrivano al desktop anche su un
  **NUC8** («With 0.1.0…»), su un i9-9900K/Z390, su un i9-10900 e su un «HP laptop from 2017». La sezione «CPU» ripete che il
  passo 70 parte da `cpus=1` e che `M27_CPUS=0` lo toglie.
- `docs/handoff/drivers.md` (12/12, prima delle correzioni): «The shipped Dell stick stays at `cpus=1`». È la ragione storica
  del valore predefinito del passo 70, ed è superata dalle righe sopra.
- `docs/one-cpu-fallback.md`: il caso opposto al nostro (tutti i processori di base, una CPU per una partenza).

## 3. Verdetto per il PC di un amico (i5-6600, chiavetta completa di D, Anathema 0.1.0)

**Si può provare subito, senza ricostruire niente.**

**Perché è sicuro:** il caricatore 0.1.0 (`crates/anathema-xboot/src/main.rs` alla `8083935`, funzione `take_try`, righe
1659-1674 e 1910-1922) fa così:
1. legge `\anathema\xargs-try.txt`;
2. ne scrive una copia in `\anathema\xargs-tried.txt` e cancella `xargs-try.txt`, **prima** di avviare il kernel;
3. solo se tutti e due i passi riescono, usa la riga di prova per questa partenza. Sullo schermo compare
   `TEST BOOT: \anathema\xargs-try.txt (N bytes) used once, now \anathema\xargs-tried.txt; the next boot is back on the stable file`.
   Se la partizione è piena o di sola lettura, compare `test boot: ... NOT used (...)` e il PC parte normale.

Quindi, qualunque cosa succeda (panic, blocco, spegnimento col tasto), la partenza dopo usa di nuovo `xargs.txt` con
`cpus=1`. Il registro di quella partenza resta anche in `\anathema\boot-try.log`, con la riga «command line».

**Perché dovrebbe funzionare:** sul PC vero valgono le stesse correzioni che fanno partire con tutti i core gli
installatori 0.1.0 dei tester: commpage `c766c05c`, HTT `ffe84abe`, MSR 0x35 `1baa6de9`, m27aot `ccb18a4c`. Il blocco «IPI
timeout» era delle macchine virtuali (un vCPU fermato dall'host) e sul PC vero non si applica. I processori Skylake
fissi hanno il TSC invariante e `TSC_ADJUST`, e di solito il firmware lascia i contatori allineati. L'i5-6600 non ha
Hyper-Threading: senza `cpus=1` partono 4 processori, uno per core.

**Rischi (da sapere prima):**
- **panic all'avvio** («IPI timeout», «Unsynchronized TSC» seguito da «Non-monotonic time», o un panic in un driver).
  La correzione del TSC non c'è nella 0.1.0. Sul PC vero non ci aspettiamo nessuno di questi panic, ma non sono mai stati
  provati su uno Skylake fisso;
- **blocco** senza messaggio (sul portatile Raptor Lake succedeva «a `cpu 1`», su processori ibridi), oppure la pausa di un
  paio di minuti vista sul Dell: conviene aspettare almeno 5 minuti prima di spegnere;
- **programmi tradotti (m27aot)** con corse non ancora trovate: qualche crash di programmi in più. Il driver grafico Intel
  e Metal non sono mai stati provati con più processori: il panic «EL[0] was invalidated» del simulatore (§ 3.4c) potrebbe
  cambiare frequenza, in meglio o in peggio;
- **orologio:** la velocità del TSC si misura come oggi (attesa del firmware di 100 ms), quindi non peggiora con più
  processori. Se i contatori dei core fossero sfasati, l'ora potrebbe andare avanti e indietro o dare il panic sopra;
- **disco:** come per ogni spegnimento forzato. APFS regge, ma non va fatto mentre si copiano file importanti;
- **calore e consumo:** senza XCPM (frequenza fissa del BIOS) i 3 core in più, quando sono a riposo, aspettano con le
  istruzioni di attesa del kernel. Ci aspettiamo un poco più di consumo, niente di pericoloso (dettagli: A37).

### 3.1 Istruzioni dalla live HackMate (Linux)

1. Avviare la chiavetta con la live, aprire il Terminale.
2. Trovare la partizione EFI del disco dove è scritto macOS 27: è la **prima** partizione (circa 200 MB, `vfat`) del disco
   che ha una seconda partizione `apfs`.
   ```
   lsblk -o NAME,SIZE,FSTYPE,LABEL,MODEL,TRAN
   ```
   Per esempio `sdb1` se macOS è su un disco USB, `nvme0n1p1` o `sda1` se è sul disco interno.
3. Montarla e controllare che sia quella giusta (deve esserci `xkernel` e la riga deve contenere ` cpus=1`):
   ```
   sudo mkdir -p /mnt/esp
   sudo mount /dev/sdb1 /mnt/esp        # al posto di sdb1 il nome trovato al punto 2
   ls /mnt/esp/anathema/
   cat /mnt/esp/anathema/xargs.txt; echo
   ```
4. Scrivere la riga di prova (la stessa, senza ` cpus=1`):
   ```
   sed 's/ cpus=1//' /mnt/esp/anathema/xargs.txt | sudo tee /mnt/esp/anathema/xargs-try.txt >/dev/null
   cat /mnt/esp/anathema/xargs-try.txt; echo
   grep -c 'cpus=' /mnt/esp/anathema/xargs-try.txt      # deve dire 0
   ```
5. (facoltativo, solo se un primo tentativo si blocca senza scritte utili) un file vuoto `xreport`: con questo, dopo un panic
   il PC si riavvia da solo e la partenza seguente scrive `\anathema\report.txt` su com'è andata:
   ```
   sudo touch /mnt/esp/anathema/xreport
   ```
   Non usare `xwatchdog-try`: manda in panic il sistema dopo N secondi anche quando l'avvio va bene.
6. Smontare e riavviare:
   ```
   sync; sudo umount /mnt/esp
   ```
   Poi riavviare e scegliere macOS 27 dal menu di avvio del PC, come sempre. Nelle prime righe deve comparire
   `TEST BOOT: \anathema\xargs-try.txt ... used once`.
7. Se arriva al desktop, nel Terminale di macOS:
   ```
   sysctl hw.ncpu hw.activecpu hw.physicalcpu hw.logicalcpu
   sysctl machdep.tsc.frequency
   date
   ```
   Ci si aspetta 4 e 4 (`hw.ncpu`, `hw.activecpu`) e una frequenza intorno a 3 300 000 000 (i5-6600 a 3,3 GHz). Confrontare
   `date` con un telefono, ora e dopo almeno mezz'ora. Usare il PC come al solito per almeno 20-30 minuti: Finder, Safari,
   Impostazioni, Monitoraggio Attività (finestra «Cronologia CPU»: 4 grafici).
8. Se si ferma (panic o niente per più di 5 minuti): fare una **foto dello schermo**, tenere premuto il tasto di accensione e
   riaccendere. Partirà da solo con un solo processore, come prima.
9. Dopo, dalla live (come al punto 3), copiare per noi `boot-try.log` e, se c'è, `report.txt`. Il resto della partizione
   non serve. Prima di mandarli **leggerli**: contengono solo testo del caricatore, senza numeri di serie, ma si controlla
   lo stesso.
   ```
   cat /mnt/esp/anathema/boot-try.log
   ls /mnt/esp/anathema/
   ```
10. **Per ripetere la prova** basta rifare il punto 4 (oppure `sudo cp /mnt/esp/anathema/xargs-tried.txt /mnt/esp/anathema/xargs-try.txt`).
    **Per tenere tutti i processori sempre** (solo dopo almeno due prove andate bene), si salva la riga vecchia e si toglie
    `cpus=1` dal file stabile:
    ```
    sudo cp /mnt/esp/anathema/xargs.txt /mnt/esp/anathema/xargs-1cpu.txt
    sudo sed -i 's/ cpus=1//' /mnt/esp/anathema/xargs.txt
    ```
    Per tornare indietro: `sudo cp /mnt/esp/anathema/xargs-1cpu.txt /mnt/esp/anathema/xargs.txt`. Se si riscrive il disco
    con la live, o si sceglie di nuovo il driver Intel, `cpus=1` torna.

### 3.2 Istruzioni da macOS 27 (alternativa, mai provata sotto Anathema)

1. Terminale: `diskutil list`. Cercare il disco con macOS (contenitore APFS) e la sua prima partizione «EFI» o «ESP»
   da circa 200 MB, per esempio `disk2s1`.
2. `sudo diskutil mount disk2s1`. Il comando dice dove l'ha montata, per esempio `/Volumes/ESP` (o `/Volumes/EFI`).
3. ```
   cat /Volumes/ESP/anathema/xargs.txt; echo
   sed 's/ cpus=1//' /Volumes/ESP/anathema/xargs.txt > /tmp/xargs-try.txt
   cat /tmp/xargs-try.txt; echo
   sudo cp /tmp/xargs-try.txt /Volumes/ESP/anathema/xargs-try.txt
   sudo diskutil unmount /Volumes/ESP
   ```
4. Riavviare (menu Apple > Riavvia) e continuare dal punto 7 del § 3.1.

Se `diskutil mount` non riesce (FAT sotto macOS 27 passa da FSKit, provato solo con chiavette USB), si usa la live.
**Non scrivere il file con TextEdit:** deve restare una sola riga di testo semplice, senza formattazione.

## 4. Gli altri PC

| PC | Processore | Oggi con `cpus=1` | Senza `cpus=1` | Note |
| --- | --- | --- | --- | --- |
| PC di un amico (fisso Skylake) | i5-6600, 4 core / 4 thread | 1 di 4 | 4 | il primo da provare (§ 3) |
| PC fisso i7-6700K (§ 3.9) | 4C/8T, HT | 1 di 8 | 8 thread | HT funziona con la 0.1.0 (`ffe84abe`, `1baa6de9`; l'XPS 8700 con i7-4790K, anche lui 4C/8T, è arrivato al login senza `cpus=1`). Se 8 thread danno problemi: file vuoto `\anathema\xnosmt` (nella 0.1.0) e di nuovo la prova senza `cpus=1`, così partono **4 core con un thread ciascuno**. `sysctl machdep.tsc.frequency` circa 4 000 000 000 |
| NUC8 i5-8259U / i7-8559U | Coffee Lake, 4C/8T | 1 di 8 | 8 | un NUC8 di un tester è arrivato al desktop con l'installatore 0.1.0 (che non ha `cpus=1`); HP ProDesk Coffee Lake ✅ in `PROGRESS.md`. Stessa strada del 6700K |
| Latitude 5285 | i5-7300U, 2C/4T | 1 di 4 | 4 | portatile: la sospensione resta da evitare (E7). Dopo S3 il kernel riavvia gli altri processori e i contatori ripartono da dove li lascia il firmware: è uno dei casi coperti da `7d2d31f9`, che nella 0.1.0 manca. «HP laptop from 2017» al desktop con la 0.1.1 |
| PC con processore AMD (Ryzen) | da 4 a 16 core, SMT | 1 di N | N | Ryzen 5 5500 con 12 thread al desktop; ma lo sfasamento del TSC lasciato dal firmware è stato visto proprio su un AMD (Legion), e la correzione è solo nel `main`: con la 0.1.0 si prova, ma con un «Non-monotonic time» si resta a `cpus=1` finché non si passa al `main` |
| Intel 12ª-14ª generazione, Core Ultra | ibridi | — | — | non partono comunque (`compat.json`); con Raptor Lake e `cpus=4` o più ogni tanto si fermava a `cpu 1` |

**Che cosa cambia con Hyper-Threading.**
- Senza `cpus=` partono tutti i processori logici abilitati nella MADT: 8 su un 4C/8T. AnathemaACPIPlatform
  (`parseMADT`) prende le voci Local APIC (tipo 0) e x2APIC (tipo 9) con il bit «enabled» nell'ordine della tabella, prima il
  processore di avvio, al massimo 64 (`kAnMaxCPUs`). Il bit «online capable» non lo guarda.
- Con `cpus=N` e N minore del totale partono le **prime N voci** della MADT. Molti firmware Intel elencano prima i primi
  thread di ogni core (APIC 0, 2, 4, 6, poi 1, 3, 5, 7), altri le coppie vicine: con le coppie vicine `cpus=4` vuol dire
  2 core con 2 thread ciascuno. `\anathema\xnosmt` toglie i secondi thread, quindi con xnosmt `cpus=N` vuol dire N core.
- Le due correzioni che servono a chi ha HT (`ffe84abe` HTT, `1baa6de9` MSR 0x35) sono già nella 0.1.0.
- Senza XCPM (A34, E7) non c'è turbo né gestione della frequenza: HT aiuta il lavoro in parallelo (compilazione degli
  shader Metal di più pipeline, programmi tradotti), non un singolo thread.

## 5. Proposta per B, C e F (non applicata)

1. **Subito, senza ricostruire niente:** la prova del § 3 sul PC di un amico. Poi la stessa sul 6700K, prima senza
   `cpus=1` e, se serve, con `xnosmt`. Per C (lo prepara A38): un pulsante nella live che scriva `xargs-try.txt` come al
   punto 4 del § 3.1, e uno «rendi definitivo» che modifichi `xargs.txt` solo dopo che `boot-try.log` dice che la prova
   è partita e la persona conferma che è arrivata al desktop.
2. **Interruttore nei nostri script (B/C):** `HML_CPUS=tutti` → `export M27_CPUS=0` prima di `./70-stick-portable.sh` in
   `chiavetta-intel.sh` e in `costruisci-in-alpine.sh` (fasi `completa`, `intel`, `corredo`). Per un numero preciso:
   `M27_CPUS=0` e poi `HML_XARGS="cpus=N"`. Va in fondo alla riga, ma allora è l'unico `cpus=` e conta. Lasciarlo spento
   all'inizio.
3. **Quando renderlo predefinito (`M27_CPUS=0` di base) per i PC Intel** con la 0.1.0. Servono tutte e quattro:
   - (a) almeno una prova andata bene sul PC di un amico: `hw.activecpu` = 4, almeno 30 minuti di uso senza panic, ora
     giusta dopo mezz'ora, `boot-try.log` senza righe strane;
   - (b) A36: nel simulatore skl/HD 530, sulla copia `51178794578`, almeno 5 avvii con `-smp 4` senza «IPI timeout». Il
     caricatore 0.1.0 ha già le correzioni per le macchine virtuali: nel registro deve comparire la riga
     `hypervisor: kernel lock and tlb shootdown timeouts ...`;
   - (c) A37: niente di contrario su TSC e MADT degli Skylake/Kaby Lake/Coffee Lake (dalla live: `dmesg | grep -i -E 'tsc|smpboot'`
     senza «Marking TSC unstable» né «TSC ADJUST» con valori diversi da 0);
   - (d) la guida spiega come tornare a una CPU per una partenza: il contrario del § 3, cioè `xargs-try.txt` con `cpus=1`,
     come in `docs/one-cpu-fallback.md` di Anathema.
4. **AMD e portatili:** lasciare `cpus=1` di base finché `ANATHEMA_REV` non arriva a una versione con `7d2d31f9` e
   `ab61f5b9` (il `main` `d7a1104` o dopo), oppure finché non c'è una patch nostra sul caricatore (G1 propone
   `05-xboot-tsc-pm.patch` per il timer PM; servirebbe anche `7d2d31f9`). Sui portatili la sospensione resta sconsigliata.
5. **Quando B sposta `ANATHEMA_REV` al `main`:** `M27_CPUS=0` di base per tutti, con la strada di ritorno del punto 3d.
   Le correzioni del TSC lì ci sono.

## 6. Cose utili per gli altri agenti

- **A36 (simulatore):**
  - `slto_us=32000000` (`60717e8e`) e la patch di `lock_panic_timeout` (`90943735`) sono già nel caricatore 0.1.0. Scattano
    solo se il caricatore vede il bit 31 di CPUID.1:ECX (hypervisor), che QEMU di solito dà ma conviene controllare
    (con `-cpu ...,-hypervisor` sparisce). Se nel registro manca la riga `hypervisor: ...`, l'«IPI timeout» può tornare.
  - Il caricatore non conosce un `cpus=` suo: serve proprio `M27_CPUS=0` al passo 70, oppure togliere ` cpus=1` dopo con
    `mcopy`, come fa `HML_XARGS` (che però aggiunge in fondo).
  - `xwatchdog-try` (secondi, da 10 a 7200, solo nelle partenze di prova, vuole `xreport`) fa finire con un panic un avvio
    di prova che si blocca. Utile nelle prove senza nessuno davanti.
- **A37 (Skylake vero):**
  - nella 0.1.0 la velocità del TSC si misura con `boot::stall(100 ms)` del firmware;
  - `parseMADT` (AnathemaACPIPlatform, `platform.cpp` righe 94-121 alla `8083935`) prende le voci tipo 0 con il bit 0, le
    tipo 9 con id < 255, ignora «online capable»;
  - con `cpus=1` AnathemaACPIPlatform chiama lo stesso `ml_processor_register` per tutte le voci, ed è il kernel a fermarsi a una;
  - la riga `AnathemaACPI: registered N CPUs before ml_set_max_cpus` / `AnathemaACPI: N CPUs, M I/O APIC inputs` è nel
    registro del kernel;
  - `xnosmt` legge i bit dei thread dalla foglia 0xB e lascia stare la MADT se il processore di avvio è un secondo thread.
- **A38 (live):**
  - la prova consiste in un file di una sola riga, senza BOM: il caricatore toglie solo gli spazi e gli a capo agli estremi;
  - il caricatore copia il file in `xargs-tried.txt` e poi lo cancella (non è una vera rinomina);
  - `boot-try.log` resta dopo la partenza di prova;
  - `report.txt` c'è solo con `xreport` e solo dopo un panic;
  - per sapere dalla live se l'ultima prova è partita: `xargs-try.txt` non c'è più, `xargs-tried.txt` sì, e
    `boot-try.log` ha la riga `command line:` senza `cpus=`.
