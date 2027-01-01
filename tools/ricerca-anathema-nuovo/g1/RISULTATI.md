# G1: il TSC corretto all'avvio e misurato col timer ACPI PM (Anathema `main`)

Ricerca fatta leggendo il codice di Anathema (copia in sola lettura, licenza MIT). Nessuna run di GitHub: una prova in
QEMU non mostra niente di utile (il primo problema si vede solo con firmware che lasciano i contatori sfasati, il secondo
solo con un firmware vero che sbaglia l'attesa). Le proposte qui sotto non sono state applicate.

## 1. Che cosa sono le due correzioni

Il TSC è il contatore di cicli di ogni processore logico. Il kernel di macOS lo usa come orologio. Le due correzioni
stanno **solo nel caricatore** (`crates/anathema-xboot`, il programma EFI `BOOTX64.EFI` della chiavetta). Il kernel sul
disco non cambia (il caricatore lo modifica in memoria a ogni avvio, come già fa per altre cose) e non c'è nessun kext nuovo.

### 1a. Contatori diversi tra i processori (`edd4903d`, unito con `7d2d31f9` il 23/12)

- **Problema:** quando un programma passa da un processore all'altro, il kernel legge il contatore del nuovo processore.
  Se i contatori non vanno insieme il tempo «torna indietro» e il kernel va in panic con «Non-monotonic time». Il kernel
  confronta i contatori quando accende ogni processore, ma scrive solo «Unsynchronized TSC» e va avanti.
- **Dove l'hanno visto:** un Lenovo Legion Pro 7 16AFR10H (AMD, 2025). Il firmware lascia il processore di avvio circa
  5 secondi (12,2 miliardi di cicli) indietro rispetto agli altri. Nessuna segnalazione su Intel, nessun Dell.
  Dal loro `PROGRESS.md` (riga 89): la correzione **non è stata provata su quel portatile**, solo con i test sul PC di
  sviluppo e in QEMU (con `tools/m27/test/tsc-shift`, che sfasa apposta i contatori prima del caricatore). In QEMU, con
  contatori già in passo: «3 processor starts, counters -8 to +7 ticks ... none written» (riga 92).
- **Come funziona** (`crates/anathema-xboot/src/tsc.rs`): il caricatore aggancia due funzioni del kernel,
  `_cpu_syscall_init` (la prima cosa che fa un processore appena acceso) e `_delay_for_interval` (dove il processore che
  lo accende aspetta). Il nuovo processore misura la differenza dal processore di avvio (la più veloce di 64 misure) e, se
  è oltre 500 cicli, corregge il proprio contatore (con `IA32_TSC_ADJUST` se c'è, altrimenti scrivendo il TSC). Vale anche
  al risveglio da S3. Contatori che vanno già d'accordo non vengono mai toccati. Il processore di avvio non viene mai
  toccato. Se nessuno risponde entro un tempo limite, lascia stare.
- **Cosa scrive:** all'avvio dopo, `\anathema\boot.log` ha una riga
  `tsc, previous start: N processor starts, counters A to B ticks from the starting processor's, none written`
  (oppure `M moved, ...` e una riga per ogni processore corretto, con il suo APIC id).
- **Interruttore:** argomento di avvio `anxtsc=0` (in `xargs.txt`) toglie gli agganci. Senza area dei registri in memoria
  (collezione di kext che supera 0x6000000, come le AMD grandi di A6/A7) gli agganci non vengono messi
  («tsc: no hooks (no log area)»). Con la collezione base e con i driver Intel dovremmo essere sotto, da confermare.

### 1b. Velocità del TSC misurata col timer ACPI PM (`ab61f5b9`, PR #515, 24/12)

- **Problema:** il caricatore misura quanto va veloce il TSC chiedendo al firmware un'attesa di 100 ms
  (`boot::stall`). Se il firmware aspetta di più, il TSC sembra più veloce del vero. Il caricatore passa al kernel
  `FSBFrequency` e il rapporto del TSC (il kernel calcola la velocità del TSC come bus per rapporto), quindi **l'orologio
  di macOS va più lento dello stesso errore**. Su un Lenovo 83JN (Ryzen AI 7 350) l'attesa era lunga lo 0,2 %: circa
  7 secondi persi ogni ora, quasi 3 minuti al giorno.
- **Correzione:** intorno all'attesa legge anche il timer ACPI PM (3,579545 MHz su ogni PC, porta presa dalla tabella
  FACP). Se il timer c'è e concorda entro il 10 %, conta i cicli del TSC su quello; altrimenti fa come prima. Nessun
  interruttore (non serve: senza timer ricade da solo sul vecchio modo). Funzione `tsc_100ms_by_pm_timer` in
  `crates/anathema-xboot/src/boot_data.rs`, uso in `crates/anathema-xboot/src/main.rs`.
- **Riguarda tutti i PC e tutti i processori, anche con `cpus=1`.** Su Intel (dal codice di `lapic_timer_hz`, stesso in
  beta1 e 0.1.0): il caricatore misura il timer del local APIC (su Skylake/Kaby Lake/Coffee Lake probabilmente 24 MHz) e
  calcola `FSBFrequency` dalla stessa misura del TSC (`bus_for_lapic`): ogni errore dell'attesa del firmware arriva
  intero nell'orologio di macOS, non viene «arrotondato via».

## 2. In quale versione c'è

| Versione | 1a (contatori tra processori) | 1b (timer ACPI PM) |
|---|---|---|
| `v0.1.0-beta1` `9a5310c` (nostra, ricerca) | no | no |
| `installer-v0.1.0` `8083935` (nostra, `prossima-versione`) | no | no |
| `installer-v0.1.1` `791efbf` | no | no |
| `installer-v0.1.2` `a8b20fb` | no | no |
| `main` `d7a1104` | **sì** | **sì** |

Controllato con `git merge-base --is-ancestor`. Per averle bisogna spostare `ANATHEMA_REV` a un `main` dopo `ab61f5b9`
(per esempio `d7a1104`, con tutti i rischi già scritti da A in STATO § 3.5c: trust cache, AnathemaAMFI, collezioni che
rifiutano kext), oppure portarle a mano su `8083935` come patch nostre.

**Prova di applicazione sulla 0.1.0 (solo controllo, niente compilazione):** con `git apply --check` né la `edd4903d`
né la `ab61f5b9` si applicano pulite su `8083935` (e neanche su `a8b20fb`). Con `patch --dry-run -F3` tutti i pezzi del
codice trovano il loro posto (spostati di 100-370 righe, le righe `use` con fuzz 3); fallisce solo un pezzo del test
`tests/boot_data.rs`. Quindi una patch nostra `patches/8083935/05-xboot-tsc.patch` è fattibile ma va adattata a mano e
compilata (lavoro di F/B). La 1b da sola è piccola (36 righe) ed è la più facile da portare.

## 3. Che cosa vuol dire per noi

Oggi avviamo con `cpus=1`: `costruisci-in-alpine.sh` (ramo `prossima-versione`) chiama `./70-stick-portable.sh` senza
`M27_CPUS`, e lì `CPU_ARGS=" cpus=1"` resta (riga 439 in `8083935`, 485 in `d7a1104`). La copia personale (run
`51178794578`) e le prove di E hanno `cpus=1` in `xargs.txt` (E7: `hw.ncpu: 1`).

- **1a con `cpus=1`: il problema non c'è.** Il kernel accende solo il processore di avvio, non ci sono altri contatori da
  confrontare, nessun programma cambia processore. La correzione serve solo il giorno in cui togliamo `cpus=1`.
- **1a sui nostri PC, senza `cpus=1`:** rischio basso. L'unico caso visto è un AMD Lenovo. I firmware Intel di Dell e
  NUC di solito lasciano i contatori in passo (lo si controlla da Linux, sezione 5). Sul Latitude 5285 non c'è S3
  (solo Modern Standby, E7), quindi neanche il caso «contatori ripartiti male dopo il risveglio». Il motivo per cui
  Anathema tiene `cpus=1` sulle chiavette è un altro: il blocco/«IPI timeout» con più processori in QEMU (loro
  `PROGRESS.md` righe 328 e 356), che questa correzione **non** risolve. Sul loro `main` un Dell (test13, tutti i core) e
  un Dell XPS 8700 (i7-4790K, senza `cpus=1`) sono arrivati al desktop (riga 26).
- **1b: riguarda noi anche adesso, con `cpus=1`.** Se il firmware del Latitude, del NUC8 o del fisso HD 530 aspetta un po'
  più di 100 ms, l'orologio di macOS va lento. Non sappiamo se succede: nessuno l'ha misurato sui nostri PC. Effetti:
  ora sbagliata che si allontana col tempo (la sincronizzazione di rete di macOS la rimette a posto a scatti), timer e
  animazioni un poco più lenti, nessun panic. Con lo 0,2 % del Lenovo: circa 7 s all'ora.

## 4. Proposte (non fatte; le patch e `ANATHEMA_REV` sono di F e B)

1. **Prima misurare** sul Latitude (e se possibile NUC8 e fisso) con i comandi della sezione 5: se l'orologio di macOS
   resta entro qualche secondo al giorno, la 1b non è urgente.
2. **Se l'orologio va lento, oppure quando si sposta `ANATHEMA_REV`:**
   - via breve (F/B): `rootfs-overlay/usr/local/lib/hackmate-live/anathema/patches/8083935/05-xboot-tsc-pm.patch` con
     `ab61f5b9` adattata (e, se si vuole, anche `edd4903d` più il file nuovo `crates/anathema-xboot/src/tsc.rs`, la riga
     `pub mod tsc;` in `lib.rs`, `HDR_TSC` in `report.rs`). Va compilata e provata con un avvio in QEMU (la riga
     `tsc: N ticks in 100 ms, M in the firmware's` deve comparire, e con più processori la riga `tsc, previous start`).
   - via lunga (B): `ANATHEMA_REV` a un `main` dopo `ab61f5b9`, dopo la prova di § 3.5c.
3. **Togliere `cpus=1` (`M27_CPUS=0`)** in `costruisci-in-alpine.sh` (riga `passo 70-stick ./70-stick-portable.sh` →
   `passo 70-stick env M27_CPUS=0 ./70-stick-portable.sh`) e in `tools/ricerca-igpu/chiavetta-intel.sh`:
   **solo dopo** aver preso la 1a (così un PC con contatori sfasati non va in panic) **e** dopo una prova a parte con più
   processori sul PC vero (resta il blocco con più processori visto da loro in QEMU). Meglio come scelta nella guida
   («tutti i processori, sperimentale») che come valore predefinito. Per chi ha già la chiavetta basta togliere
   ` cpus=1` da `\anathema\xargs.txt` sulla partizione EFI (da Linux), e rimetterlo se non parte.
4. **Argomenti di avvio:** non serve aggiungere niente. `anxtsc=0` solo per escludere la correzione 1a se si sospetta
   che dia problemi. Gli argomenti di Linux tipo `tsc=reliable` o `tsc=unstable` non esistono in macOS/Anathema.
5. **`hwprobe` (sessione C, proposta):** salvare le righe `tsc`/`clocksource` di `dmesg`, il clocksource in uso, i flag
   `constant_tsc nonstop_tsc tsc_adjust tsc_known_freq` e, se si può leggere, `IA32_TSC_ADJUST` (MSR 0x3b) di ogni
   processore. Così sapremmo dal rapporto se un PC ha i contatori sfasati prima di togliere `cpus=1`.
6. **Guida (C):** quando si toglie `cpus=1`, se compare un panic con «Non-monotonic time» la causa è questa: serve un
   caricatore con la correzione 1a.

## 5. Cosa far lanciare sul PC vero

### Dalla live Linux (contatori e velocità vera del TSC)

```sh
dmesg | grep -i -E 'tsc|clocksource|hpet'
#   "tsc: Refined TSC clocksource calibration: NNNN.NNN MHz"  = velocità vera del TSC (da confrontare con macOS)
#   "TSC synchronization [CPU#0 -> CPU#n]" / "Measured ... TSC warp" / "Marking TSC unstable" = contatori sfasati
cat /sys/devices/system/clocksource/clocksource0/current_clocksource      # tsc = contatori buoni
cat /sys/devices/system/clocksource/clocksource0/available_clocksource
grep -o -w -E 'constant_tsc|nonstop_tsc|tsc_adjust|tsc_known_freq|tsc_deadline_timer' /proc/cpuinfo | sort | uniq -c
# IA32_TSC_ADJUST di ogni processore (0 dappertutto = il firmware non ha spostato niente):
modprobe msr 2>/dev/null; python3 -c '
import glob,os,struct
for p in sorted(glob.glob("/dev/cpu/*/msr")):
    f=os.open(p,os.O_RDONLY); print(p, struct.unpack("<q",os.pread(f,8,0x3b))[0]); os.close(f)'
```

### Dalla live Linux, il registro del caricatore sulla chiavetta (dopo un avvio di macOS)

```sh
mount /dev/sdX1 /mnt          # la partizione EFI della chiavetta o del disco con macOS
grep -i -E 'tsc|apic timer' /mnt/anathema/boot.log | tail -20
#   vecchio caricatore: "tsc: about NNNN MHz, ratio R", "apic timer: ... FSBFrequency F Hz with tsc ratio R"
#   nuovo caricatore:   "tsc: N ticks in 100 ms, M in the firmware's" (se M è più grande di N, il firmware aspetta troppo)
#                       "tsc, previous start: ..." (solo con più processori)
umount /mnt
```

Se la riga «about NNNN MHz» non c'è nel `boot.log`, si legge sullo schermo all'avvio (testo prima del kernel).

### Sotto macOS

```sh
sysctl machdep.tsc hw.cpufrequency hw.busfrequency hw.ncpu hw.activecpu
#   machdep.tsc.frequency diviso 1.000.000 va confrontato con il «Refined TSC ... MHz» di Linux:
#   se macOS dice di più, l'orologio di macOS va lento della stessa percentuale.
sudo dmesg | grep -i -E 'tsc|monoton'
#   con più processori: "TSC sync for cpu N" / "Unsynchronized TSC"
sntp time.apple.com           # scarto dell'ora; ripetere dopo 1 ora senza toccare niente
#   (lo scarto che cambia di 7 s in un'ora = 0,2 % lento come il Lenovo 83JN)
ls /Library/Logs/DiagnosticReports/ | grep -i panic   # panic precedenti, cercare "Non-monotonic"
```

Per la prova dell'ora conviene spegnere prima l'ora automatica (`sudo systemsetup -setusingnetworktime off`, poi
rimetterla `on`), altrimenti macOS la corregge mentre si misura.

## 6. Riferimenti (Anathema, licenza MIT)

- `7d2d31f9` merge `agent/xboot-tsc` (commit `edd4903d`): `crates/anathema-xboot/src/tsc.rs`, `src/main.rs`,
  `src/report.rs` (`HDR_TSC` = 0x7000 nell'area dei registri), `tests/tsc.rs`, `tools/m27/test/tsc-shift/`.
- `ab61f5b9` (PR #515, merge `539c52f9`): `src/boot_data.rs` (`tsc_100ms_by_pm_timer`), `src/main.rs` (`acpi_pm_timer`).
- `PROGRESS.md` di `d7a1104` righe 26, 89, 92, 328, 356; `tools/m27/drivers/PLATFORM.md` riga 83 (il panic per tempo non
  monotono è nella lista «non controllato» per le schede AMD).
- `tools/m27/r273/pipeline/70-stick-portable.sh` (`M27_CPUS=0`), uguale in `8083935` e `d7a1104`.
- Da noi: STATO § 3.5b, § 3.5c, § 3.8 (E7); `tools/ricerca-latitude/e7/RISULTATI.md`.
