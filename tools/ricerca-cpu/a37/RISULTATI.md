# A37: tutti i core di un Intel di 6ª-9ª generazione sotto macOS 27 (Anathema)

25/12, lettura di codice e documenti, **nessuna run**. Fonti (tutte pubbliche, nessun file di Apple):
- Anathema (licenza MIT), clone in sola lettura: installer 0.1.0 `8083935` e `main` `d7a1104` (`crates/anathema-xboot`,
  `tools/m27/kext/AnathemaACPIPlatform`, `tools/m27/kext/AnathemaCPPC`, `docs/`, `PROGRESS.md`, `tools/m27/drivers/PLATFORM.md`);
- il sorgente pubblico di XNU (`apple-oss-distributions/xnu`, ramo `main`): `osfmk/i386/tsc.c`, `mp.c`, `pmCPU.c`,
  `cpuid.c`, `cpu_threads.c`, `cpu_topology.c`, `machine_routines.c`, `lapic_native.c`, `osfmk/kern/sched_prim.c`;
- il kernel Linux, `arch/x86/kernel/tsc_sync.c` (come Linux tratta `IA32_TSC_ADJUST`).

Non rifà il lavoro degli altri: perché c'è `cpus=1` e quali correzioni sono nella 0.1.0 è in `tools/ricerca-cpu/a35/`
(A35, ramo `prova/a35`), le prove nel simulatore sono di A36, la proposta per la live di A38. Qui c'è quello che riguarda
**il PC vero**: orologio (TSC), tabella MADT, attesa dei core a riposo e frequenza.

Riferimento: il **PC di un amico** con i5-6600 (Skylake da fisso, CPUID 0x506E3, 4 core / 4 thread), chipset serie 100,
chiavetta completa di D con Anathema 0.1.0. Valgono quasi uguali per i7-6700K, NUC8 (Coffee Lake U), Latitude 5285
(Kaby Lake U) e gli altri Intel da Skylake a Coffee Lake.

## In breve

1. **Orologio fra i core (TSC).** Su questi processori i contatori dei core partono insieme e vanno insieme, a meno che il
   firmware non ne scriva uno. Se lo fa, il valore resta visibile in `IA32_TSC_ADJUST`. La 0.1.0 non corregge niente: con
   contatori sfasati anche di 1-2 microsecondi macOS va in panic «Non-monotonic time» appena un programma cambia core. Il
   `main` `d7a1104` li allinea all'avvio (`7d2d31f9`). **Si sa prima dalla live** con lo script: se `TSC_ADJUST` è uguale su
   tutti i core e `dmesg` non ha righe «TSC ADJUST» né «TSC warp», la 0.1.0 va bene anche con 4 core.
2. **Velocità dell'orologio: una correzione a G1/A35.** Secondo il sorgente di XNU, su Skylake, Kaby Lake, Coffee Lake e
   Comet Lake il kernel **non** usa la misura del caricatore. Calcola la velocità del TSC dalla CPUID 0x15: 24 MHz × N/M.
   Anche la documentazione di Anathema conferma che il kernel 27.3 prende questa strada su Skylake e successivi. Quindi la
   correzione del timer ACPI PM (`ab61f5b9`) probabilmente **non cambia niente** sui nostri Intel: serve agli Haswell/Broadwell
   e agli AMD. Da verificare con un numero (§ 5). Rischio vero solo se il BCLK non è a 100 MHz (overclock sulle Z170).
3. **Processori e MADT.** AnathemaACPIPlatform prende dalla MADT solo le voci «accese», quindi le voci in più dei BIOS
   desktop (spente) non danno fastidio. Il kernel però controlla che le voci accese siano tante quanti i thread del
   processore (MSR 0x35). **Questo controllo c'è anche con `cpus=1`**: se la chiavetta parte oggi, la MADT di quel PC è già
   a posto, e togliere `cpus=1` non cambia niente su questo punto. Due rischi trovati nel codice: le voci doppie (tipo 0 e
   tipo 9 per lo stesso processore) verrebbero contate due volte, e **`\anathema\xnosmt` su un Intel con Hyper-Threading
   acceso dovrebbe dare un panic**. Per un thread per core si spegne l'Hyper-Threading nel BIOS.
4. **Riposo e frequenza.** Oggi XCPM è spento: il caricatore applica anche su Intel le correzioni «msr/xcpm» del file
   `xpatch-amd`. Senza XCPM il kernel mette i core a riposo con `hlt` (C1, o C1E se il BIOS lo permette): niente stati C
   profondi, niente stati del pacchetto. La frequenza resta quella lasciata dal BIOS, di solito la massima senza turbo
   (3,3 GHz sull'i5-6600). Con 4 core non cambia niente di pericoloso: i 3 core in più a riposo stanno in `hlt` come
   prima stavano nel ciclo del firmware.
5. **XCPM sui nostri Intel: non adesso.** Si potrebbe provare togliendo solo le due correzioni XCPM con
   `\anathema\xskip`, ma servono CFG Lock spento e un BIOS che non blocchi l'MSR 0xE2. Anche così `X86PlatformPlugin` non
   parte (vuole `AppleACPICPU`, che in 27 non c'è), e nessuno l'ha mai provato. La strada più pulita per avere turbo e
   frequenza bassa a riposo è un piccolo driver **Speed Shift (HWP)**, come `AnathemaCPPC` che Anathema ha fatto per AMD.
   È una proposta per gli autori o per B.

## 1. Il TSC fra i core

### 1.1 Cosa fa l'hardware

- Skylake/Kaby Lake/Coffee Lake hanno il TSC **invariante** (CPUID 80000007 EDX bit 8, flag Linux `constant_tsc`
  `nonstop_tsc`): va alla frequenza nominale anche in C-state profondi e con la frequenza che cambia. Tutti i core di un
  pacchetto lo azzerano insieme all'accensione, quindi partono allineati.
- Hanno anche **`IA32_TSC_ADJUST`** (MSR 0x3B, CPUID 7 EBX bit 1, flag `tsc_adjust`): se qualcuno scrive il TSC di un core
  (MSR 0x10), il processore mette la differenza in `TSC_ADJUST` di quel core. Un valore diverso da zero dice quindi «qui il
  firmware ha messo le mani».
- INIT e SIPI, con cui XNU accende gli altri core, non toccano il TSC (lo dice anche il commento di `tsc.rs` di Anathema,
  con il manuale Intel).

### 1.2 Come il firmware lo sporca (dal codice di Linux)

Linux (`tsc_sync.c`) ha tre messaggi per i firmware che scrivono il TSC, tutti marcati `[Firmware Bug]`:
- `TSC ADJUST: CPU0: <n> force to 0`: il BIOS ha scritto il TSC del core di avvio durante l'accensione. Linux rimette a 0;
- `TSC ADJUST differs within socket(s), fixing all errors`: valori diversi fra core dello stesso processore. Linux li
  allinea;
- `TSC ADJUST differs: CPU<n> <a> --> <b>. Restoring`: il firmware lo ha cambiato **mentre il sistema andava**, di solito
  al risveglio da S3 o in SMM. Linux lo ricontrolla a ogni riposo e ogni 10 minuti.

**Attenzione a leggere la live:** quando lo script gira, Linux ha già corretto i valori. Il valore originale del firmware
si vede solo nelle righe di `dmesg`. E a ogni accensione il firmware rifà le sue cose: quello che corregge Linux non arriva
a macOS.

### 1.3 Cosa fa XNU

- Quando accende un core confronta i due contatori (`mp.c`, `start_cpu`) e, oltre 0xFFF tick (`TSC_sync_margin`), scrive
  solo «Unsynchronized TSC» nel registro seriale. Non corregge niente e non tocca mai `TSC_ADJUST`.
- Il panic arriva dopo, in `sched_prim.c`: «Non-monotonic time: invoke at ..., runnable at ...» (ci sono tre punti così).
  Basta che un thread messo in coda su un core parta su un core che ha il contatore più indietro. Anathema l'ha visto in
  QEMU con uno sfasamento di 4600 tick (`tsc.rs`), cioè circa 1,4 µs a 3,3 GHz. Quindi non servono secondi di sfasamento:
  bastano pochi microsecondi.

### 1.4 Anathema: 0.1.0 contro `main`

| | 0.1.0 `8083935` (chiavetta dell'amico) | `main` `d7a1104` |
| --- | --- | --- |
| allineamento dei contatori all'avvio di ogni core | **no** | **sì** (`edd4903d`, unito in `7d2d31f9`): aggancia `cpu_syscall_init` e `delay_for_interval`, la più veloce di 64 misure, corregge oltre 500 tick, con `TSC_ADJUST` se c'è (sui nostri Intel sì) altrimenti scrivendo il TSC. Il core di avvio non viene mai toccato. Vale anche al risveglio da S3. Si spegne con `anxtsc=0` |
| riga nel `boot.log` alla partenza dopo | — | `tsc, previous start: N processor starts, counters A to B ticks ..., none written` (oppure `M moved` e una riga per core) |
| scritture del firmware **durante** il funzionamento (SMM) | no | no (Linux le ricontrolla, Anathema no) |
| velocità del TSC col timer ACPI PM | no | sì (`ab61f5b9`), ma vedi § 1.5 |

**Rischio di panic per tempo non monotono con più core sulla 0.1.0:** basso su un PC desktop Intel con firmware pulito.
Per il PC di un amico, prima di provare `xargs-try.txt` si guarda il riassunto dello script:
- `IA32_TSC_ADJUST` uguale su tutti i core, e in `dmesg` nessuna riga «TSC ADJUST», «TSC warp», «Marking TSC unstable»
  → si prova con la 0.1.0;
- righe «TSC ADJUST: CPU0 ... force to 0» o «differs within socket» → con la 0.1.0 quasi certamente panic. Serve il
  caricatore del `main` (o la patch `edd4903d` portata sulla 0.1.0, lavoro di F/B; G1 § 2 dice che si adatta);
- «TSC ADJUST differs ... Restoring» → il firmware scrive il TSC anche dopo. Neanche il `main` basta: meglio tenere
  `cpus=1` su quel PC.

### 1.5 La velocità del TSC su Skylake e successivi (correzione di quanto scritto in G1 e A35)

In `tsc.c` di XNU, `tsc_init` ha un ramo apposta per `CPUFAMILY_INTEL_SKYLAKE`, `KABYLAKE` (che comprende anche
Coffee Lake, modelli 0x8E e 0x9E), `ICELAKE` e `COMETLAKE`:

```
refFreq = EFI_get_frequency("ARTFrequency");   // il caricatore di Anathema non la passa: vale 0
if (refFreq == 0) refFreq = BASE_ART_CLOCK_SOURCE;   // 24 MHz
tscFreq = refFreq * N / M;                     // N, M dalla CPUID 0x15
busFreq = tscFreq;                             /* bus is APIC frequency */
```

In questo ramo non c'è `FSBFrequency` né il rapporto misurato dal caricatore. Su questi processori, dove la famiglia
non viene forzata (su Intel il caricatore applica solo le correzioni «msr/xcpm»), la velocità dell'orologio di macOS
viene quindi dalla CPUID, non dall'attesa del firmware. Anche `docs/m27-linux.md` di Anathema dice che il 27.3 porta
Skylake e successivi nel ramo della foglia 0x15 (è la divisione per zero sotto KVM).

Conseguenze:
- la correzione `ab61f5b9` (timer PM) sui nostri Intel di 6ª-10ª generazione **probabilmente non cambia l'orologio**. Non
  serve portarla sulla 0.1.0 per loro; per gli Haswell e gli AMD sì;
- resta un dubbio: il caricatore cambia un punto di `tsc_init` (`TSC_RATIO_SITE_PA` 0x403d8d, vicino alla divisione del
  ramo 0x15 che va in errore sotto KVM a 0x403d89) e senza smontare il kernel 27.3 non si sa con certezza quale ramo
  tocchi. **Verifica semplice** sotto macOS: `sysctl machdep.tsc.frequency` deve valere **esattamente** 24 MHz × N/M (lo
  script lo stampa come «TSC atteso sotto macOS»; per l'i5-6600 ci si aspetta 3 300 000 000). Se invece vale circa il
  «tsc: about NNNN MHz» del `boot.log`, allora la misura del caricatore conta e ha ragione G1;
- **BCLK:** il TSC vero va con il bus (BCLK), il calcolo di XNU no. Sulle schede Z170 che permettono di alzare il BCLK,
  con BCLK diverso da 100 MHz l'orologio di macOS sbaglia della stessa percentuale. BCLK va lasciato a 100 MHz. Lo script
  confronta la misura di Linux («Refined TSC») con il valore atteso e avvisa oltre lo 0,05 %.

## 2. Come Anathema trova e accende i processori

### 2.1 Il codice (`AnathemaACPIPlatform/platform.cpp`, `interrupts.cpp`)

- Il core di avvio si prende da CPUID 1 (EBX bit 31-24) e va sempre per primo.
- Dalla MADT prende le voci **local APIC (tipo 0) con il bit «enabled»** e le voci **x2APIC (tipo 9) con «enabled» e ID
  sotto 255**. Ignora le voci spente e quelle solo «online capable» (bit 1). Al massimo 64 processori.
- Registra tutti i processori nel kernel **prima** di `ml_set_max_cpus`: è la correzione del numero di CPU nella commpage
  (`c766c05c`), che c'è già nella 0.1.0. Poi crea un `AnathemaCPU` per ciascuno. `startCPU` non fa niente, perché INIT e
  SIPI li manda XNU (`intel_startCPU`).
- Tutte le interruzioni dei dispositivi (I/O APIC e MSI) vanno al core di avvio. Con più core funziona, solo che le
  interruzioni le serve tutte il core 0.
- **Non controlla i doppioni:** se un BIOS mette lo stesso processore sia in una voce tipo 0 sia in una tipo 9 con ID
  sotto 255 (le regole ACPI dicono di non farlo, ma capita), lo conta due volte.
- La parte che riguarda le CPU è uguale nella 0.1.0 e nel `main`: le differenze di `platform.cpp` sono negli override
  degli IRQ ISA, in `OSTypeAlloc` e in `anssealign`.

### 2.2 Cosa controlla XNU

- Su Intel il numero di core e thread viene dall'**MSR 0x35** (`MSR_CORE_THREAD_COUNT`, `cpuid.c`). Le due patch AMD che
  lo forzavano a 1 su Intel sono tolte dal `1baa6de9` (A35).
- `x86_validate_topology` (`cpu_threads.c`) va in panic con «x86_validate_topology() N threads but M registered from
  MADT» se i thread dell'MSR 0x35 (per numero di pacchetti) non sono uguali ai processori registrati.
- **Questo controllo vale anche con `cpus=1`.** `cpus=` limita solo quanti processori XNU accende (`max_ncpus`, in
  `ml_set_max_cpus`), mentre AnathemaACPIPlatform li registra comunque tutti. Quindi **un PC su cui la chiavetta parte
  oggi ha già una MADT giusta**. Togliendo `cpus=1` cambiano solo: l'accensione degli altri core, il TSC, i tempi di attesa
  fra core (spinlock, TLB: 0,5 s su un PC vero, più che abbondanti) e le corse nei driver e nei programmi.
- Se un core segnato acceso non risponde: «Failed to start CPU NN, rebooting...» e il kernel si ferma. Su questi PC non
  dovrebbe succedere, perché una voce fantasma farebbe già fallire il controllo sopra.

### 2.3 I BIOS desktop Z170/H170/H110/B150 (e i portatili)

- Gli AMI Aptio di quelle schede di solito mettono nella MADT più voci dei core veri (8 o 16), e quelle in più sono
  **spente**: Anathema le salta, XNU non le vede. Va bene.
- **Hyper-Threading spento nel BIOS** (i7-6700K): il BIOS spegne nella MADT le voci dei secondi thread e l'MSR 0x35 dice
  4 thread. È coerente: partono 4 processori, uno per core.
- **`\anathema\xnosmt` su Intel con Hyper-Threading acceso: da non usare.** Il caricatore spegne nella copia della MADT i
  secondi thread, ma l'MSR 0x35 dice ancora 8 thread, e quindi «8 threads but 4 registered from MADT». Su AMD questo non
  succede perché lì il controllo è tolto (`amd_topology_patches`). È una lettura del codice, non l'ho provato. Per un
  thread per core: Hyper-Threading spento nel BIOS.
- `cpus=N` accende il processore di avvio e poi quelli con l'APIC ID più basso: XNU riordina i processori registrati per
  APIC ID (`cpu_topology_sort`) e accende i primi N (`cpu_topology_start_cpu`). Su Skylake il bit 0 dell'APIC ID è il
  thread, quindi su un 4C/8T `cpus=4` vuol dire 2 core con i loro 2 thread, qualunque sia l'ordine della MADT.
- **x2APIC lasciato acceso dal firmware** (raro sui fissi, più frequente con VT-d e la «x2APIC opt-out»): XNU lo
  gestisce (`lapic_native.c`). Il caricatore in quel caso non misura il timer dell'APIC e passa 100 MHz, ma su Skylake e
  successivi XNU usa il timer TSC-deadline e quella velocità non conta. Si vede da `dmesg` della live: «x2apic: enabled
  by BIOS».
- **Portatili (Latitude 5285, NUC8):** stessa cosa. Il Latitude non ha S3 (E7), quindi niente risvegli che rimettono a
  posto i contatori.

## 3. Riposo (C-state) e frequenza (XCPM)

### 3.1 Perché oggi la frequenza è fissa

- Ogni chiavetta ha `\anathema\xpatch-amd`. Su un Intel conosciuto dal kernel (0x5E, 0x8E, 0x9E sono nella lista
  `KERNEL_INTEL_MODELS`), il caricatore applica della serie AMD solo le voci con «msr» o «xcpm» nel nome
  (`main.rs`, ciclo delle patch). Sono queste, con gli stessi indirizzi nella 0.1.0 e nel `main`:
  `xcpm_bootstrap` e `xcpm_init` (tornano subito), le letture 0x198/0x194/0xCE di `tsc_init`, le scritture SYSENTER,
  l'impostazione delle mitigazioni, la lettura 0x1A0 della commpage, le letture 0x198/0x199 di `i386_init` e
  `i386_vm_init`, la lettura e la scrittura del microcode (0x8B).
- Senza XCPM nessuno registra le funzioni di risparmio (`pmDispatch` vuoto). Allora `machine_idle` (`pmCPU.c`) fa solo
  `pal_hlt()`: C1, oppure C1E se il BIOS ha acceso C1E (MSR 0x1FC bit 1). Niente MWAIT, niente C3/C6/C7 dei core, quindi
  niente stati C del pacchetto (C2-C8). A riposo si consuma più che sotto Windows o Linux, soprattutto sui portatili.
- Nessuno scrive `IA32_PERF_CTL` (0x199) né i registri HWP: **la frequenza resta quella lasciata dal BIOS**. Di solito è
  la massima senza turbo (rapporto dell'MSR 0xCE: 33 = 3,3 GHz sull'i5-6600). Il turbo c'è solo se il BIOS ha l'opzione
  «Boot performance mode» su «Turbo Performance» (c'è in molti Aptio). Con C1E acceso i core fermi possono scendere al
  minimo. `hw.cpufrequency` sotto macOS è la frequenza del TSC, non quella vera.
- **Con più core:** i core in più a riposo stanno in `hlt`. Con `cpus=1` restavano dove li aveva lasciati il firmware,
  dopo ExitBootServices: di solito anche lì `hlt` o MWAIT. Il consumo a riposo cambia poco, quello sotto carico sale
  (lavorano 4 core invece di 1). Il timer TSC-deadline continua ad andare in C1 (e questi processori hanno comunque ARAT):
  nessun problema di timer persi.

### 3.2 Si può accendere XCPM su Skylake/Kaby Lake/Coffee Lake?

In teoria sì: Skylake 0x506E3 è un processore che XCPM conosce da sé (i Mac Skylake lo usano), quindi non serve nessun
boot-arg tipo `-xcpm`. In pratica oggi no:

| Cosa serve | Com'è sotto Anathema |
| --- | --- |
| non applicare le due patch XCPM | possibile senza ricompilare: `\anathema\xskip` (c'è già nella 0.1.0) con `ffffff800041e020 ffffff800041eb00` (indirizzi di `xcpm_bootstrap` e `xcpm_init`, uguali nella 0.1.0 e nel `main`). Le altre correzioni MSR restano. Non è un file «di prova»: se non parte va tolto da Linux |
| MSR 0xE2 scrivibile (**CFG Lock spento**) | XCPM scrive `MSR_PKG_CST_CONFIG_CONTROL`. Con CFG Lock acceso arriva un'eccezione e il panic all'avvio. Anathema non ha l'equivalente della correzione «AppleXcpmCfgLock» di OpenCore. Molti BIOS Z170/H110 non hanno la voce CFG Lock nel menu |
| `X86PlatformPlugin` (vettori di frequenza per il modello di Mac, `plugin-type`) | **non parte**: le sue personalità vogliono `AppleACPICPU` (di AppleACPIPlatform, che in 27 non c'è); i processori di Anathema sono `AnathemaCPU` (E7). Un SSDT con `plugin-type=1` non serve: lo legge `AppleACPICPU` |
| tabelle `_PSS`/`_CST` | XCPM non le usa (le usava AppleIntelCPUPowerManagement, che in 27 non c'è). Generare un SSDT `_PSS`/`_CST` non serve |
| MSR 0x610 (limiti di potenza) bloccato | XCPM ci scrive; se è bloccato le scritture vanno perse, ma non dovrebbe dare panic (da verificare) |
| prove | **nessuno** l'ha mai provato su un Intel vero sotto Anathema. I documenti di Anathema non lo prevedono: `PLATFORM.md` dice solo «XCPM is patched out» e la gestione dell'energia nuova (`AnathemaCPPC`, solo `main`) è solo per AMD |

**Verdetto:** non adesso. Al massimo, come prova a parte, **dopo** una partenza riuscita con tutti i core e solo su un PC
con CFG Lock spento (lo script legge il bit 15 dell'MSR 0xE2), si prova una partenza con `xskip`, sapendo che senza
`X86PlatformPlugin` XCPM lavora con i valori di base. Si guarda `sysctl machdep.xcpm` (mode 1) e si toglie `xskip` se non
va.

### 3.3 La strada migliore: Speed Shift (HWP) come AnathemaCPPC

Nel `main` di Anathema c'è `AnathemaCPPC` (`604eba81`, 24/12): un kext di 90 righe che sugli AMD accende le «hardware
P-states» con i limiti del firmware e la preferenza energetica 0x80, su tutti i core (`mp_rendezvous_no_intrs`), e le
riscrive dopo S3. Su Intel da Skylake in poi c'è la stessa cosa: **Speed Shift / HWP** (CPUID 6 EAX bit 7, flag `hwp`).
Si accende con `IA32_PM_ENABLE` (0x770) bit 0, i limiti si leggono da `IA32_HWP_CAPABILITIES` (0x771) e si scrive
`IA32_HWP_REQUEST` (0x774) con minimo, massimo e preferenza 0x80 su ogni core. Questi registri **non dipendono da CFG Lock**
e con XCPM spento non c'è nessun conflitto. Il processore sceglierebbe da solo frequenza e turbo: turbo sotto carico e
frequenza bassa a riposo, senza X86PlatformPlugin. Serve Speed Shift acceso nel BIOS (sui Dell e sui NUC di solito c'è la
voce). Non dà gli stati C profondi: per quelli servirebbe un `MachineIdle` con MWAIT registrato con `pmKextRegister`, un
lavoro più grande.

È una proposta per gli autori di Anathema o per B (noi non scriviamo kext). Va fatta **dopo** aver acceso i core: con
`cpus=1` gli altri core non sono di macOS e non avrebbero la richiesta.

## 4. Lo script per la live: `raccogli-cpu.sh`

```
sh raccogli-cpu.sh                 # archivio in /root (si perde allo spegnimento)
sh raccogli-cpu.sh /media/chiavetta
```

Sola lettura: carica solo i moduli `msr` e `cpuid` per leggere. Funziona con `python3` (c'è nella live); senza python fa
un riassunto ridotto (`rdmsr` se c'è, MADT contata con `od`/`awk`). Il **riassunto** stampato si può pubblicare; l'archivio
(`/proc/cpuinfo` intero, righe di `dmesg` su processore e orologio, modello della scheda e versione del BIOS) no. La MADT
viene letta da `/sys/firmware/acpi/tables/APIC` e solo contata, mai salvata. Niente seriali, UUID o MAC.

Cosa stampa:
- modello, famiglia/modello/stepping, microcode, processori logici, core, Hyper-Threading, flag `constant_tsc`
  `nonstop_tsc` `tsc_adjust` `tsc_known_freq` `tsc_deadline_timer` `arat` `x2apic` `hwp` ...; se il kernel 27 conosce il modello;
- CPUID: TSC invariante, `TSC_ADJUST`, TSC-deadline, HWP, foglia 0x15 e **la frequenza del TSC che macOS calcolerà**;
- MSR: `IA32_TSC_ADJUST` per core, MSR 0x35 (core e thread per macOS), 0xE2 (CFG Lock e limite C-state del pacchetto), 0xCE
  (rapporto senza turbo), 0x1A0 (SpeedStep, turbo), 0x1FC (C1E), 0x610 (bloccato o no), 0x770 e 0x1B (con l'avviso che
  possono essere stati cambiati da Linux);
- MADT: voci accese e spente (tipo 0 e 9), «online capable», I/O APIC, APIC ID nell'ordine, doppioni, e **se il controllo
  `x86_validate_topology` di XNU passa** (voci accese = thread dell'MSR 0x35); avviso su `xnosmt` se c'è l'Hyper-Threading;
- Linux: clocksource, intel_pstate, frequenze, stati C permessi (cpuidle), `mem_sleep`, righe di `dmesg` su TSC, x2APIC,
  smpboot, microcode, `[Firmware Bug]`, e il confronto fra il TSC misurato da Linux e quello atteso da macOS.

Provato qui solo in una macchina virtuale (niente MSR) e con valori finti di un i5-6600, per vedere che i calcoli tornano.

## 5. Cosa guardare sotto macOS dopo una partenza con più core

Prima della prova: la procedura di A35 (`tools/ricerca-cpu/a35/RISULTATI.md` § 3.1, `xargs-try.txt` senza ` cpus=1`, e
`xreport`, così dopo un panic il PC si riavvia da solo e scrive `\anathema\report.txt`). Aspettare almeno 5 minuti prima
di spegnere un PC che sembra fermo.

Nel Terminale di macOS:

```sh
sysctl hw.ncpu hw.activecpu hw.physicalcpu hw.logicalcpu machdep.cpu.core_count machdep.cpu.thread_count
#   i5-6600: tutti 4. (i7-6700K con HT: 8/8/4/8/4/8). Con cpus=1: activecpu 1.
sysctl machdep.tsc.frequency hw.tbfrequency machdep.cpu.brand_string
#   tsc.frequency = esattamente il «TSC atteso sotto macOS» dello script (i5-6600: 3300000000)?
#   Se è un numero tondo uguale a quello atteso, macOS usa la CPUID (§ 1.5); se è vicino al «tsc: about NNNN MHz» del boot.log, usa la misura del caricatore.
sysctl machdep.xcpm 2>&1 | head -20
#   atteso: machdep.xcpm.mode: 0 (XCPM spento, come E7)
pmset -g; pmset -g therm; pmset -g assertions | grep -i -E 'sleep|prevent'
pmset -g log | grep -i -E 'sleep|wake|thermal|panic|shutdown' | tail -20
log show --last boot --style compact --predicate 'sender == "kernel"' 2>/dev/null \
  | grep -i -E 'AnathemaACPI|Started cpu|Failed to start|TSC|monoton|IPI|timeout|topology' | head -40
#   atteso: «AnathemaACPI: 4 CPUs, N I/O APIC inputs»; nessun «Failed to start CPU», «Non-monotonic», «IPI timeout»
ls -t /Library/Logs/DiagnosticReports/ | grep -i panic | head
#   se c'è un panic: cercare «Non-monotonic time» (TSC), «NMIPI»/«TLB flush timeout»/«cross-call timeout» (IPI), «x86_validate_topology» (MADT)
```

Prova di carico (che i core lavorino davvero), poi orologio:

```sh
for i in 1 2 3 4; do (yes > /dev/null &); done; sleep 15; top -l 2 -n 0 | grep -i 'CPU usage'; killall yes
#   atteso: «CPU usage» vicino a 100 % user con 4 «yes» (con un solo core sarebbe il 100 % di uno)
sntp time.apple.com      # ripetere dopo un'ora senza toccare niente: lo scarto deve restare entro un secondo
```

Sulla partizione EFI (dalla live, come in A35): `\anathema\boot-try.log` (la partenza di prova) e `\anathema\boot.log`,
righe `TEST BOOT:`, `cpu: family 0x6 model 0x5e ... amd patches=true`, `tsc: about NNNN MHz, ratio R`,
`apic timer: N kHz, passed as FSBFrequency ...` (circa 24 000 kHz su questi Intel), nessuna riga `hypervisor:`; con il
caricatore del `main` anche `tsc: N ticks in 100 ms, M in the firmware's` e, dalla partenza dopo, `tsc, previous start: ...`.

## 6. Cosa fare sul PC vero (in ordine)

1. Dalla live: `sh raccogli-cpu.sh`, mandare il **riassunto**.
2. Nel BIOS, solo guardare o mettere in modo standard: BCLK 100 MHz (niente overclock del bus); SpeedStep (EIST),
   C-states e C1E accesi; «Boot performance mode» su «Turbo Performance» se c'è e se si vuole il turbo (sui fissi va bene,
   sui portatili meglio lasciare com'è); Speed Shift acceso (servirà per § 3.3); annotare se c'è CFG Lock, senza
   cambiarlo. Per i7-6700K e gli altri con Hyper-Threading: **BIOS aggiornato**, perché il microcode del 2017 corregge un
   errore di Skylake e Kaby Lake con l'Hyper-Threading (SKL150/KBL095, crash a caso), e macOS non carica microcode suo. Lo
   script mostra il microcode, e se la live ne carica uno più nuovo lo dice `dmesg` («microcode: updated early»).
3. Se il riassunto dice TSC pulito e «il controllo x86_validate_topology passa»: la prova di A35 con `xargs-try.txt`.
   Se dice «TSC ADJUST ... force to 0»: aspettare un caricatore con `7d2d31f9` (il `main`, o la patch portata da F/B).
4. Sotto macOS: i comandi del § 5. Mandare `sysctl`, la riga «CPU usage» e le righe del `boot.log`.

## 7. Gli altri PC

| PC | Processore | Cosa guardare |
| --- | --- | --- |
| PC di un amico | i5-6600, 0x506E3, 4C/4T | TSC atteso 3,3 GHz; niente HT, niente `xnosmt`; i BIOS H110/B150 spesso non hanno CFG Lock nel menu |
| fisso A30-A34 | i7-6700K, 0x506E3, 4C/8T | BIOS aggiornato (HT); BCLK a 100 (è una «K», le Z170 invitano all'overclock); con HT si accendono 8 processori, per 4 spegnere HT nel BIOS (non `xnosmt`) |
| NUC8 i5/i7 | Coffee Lake U, 0x806EA, 4C/8T | ramo Kaby Lake di `tsc_init` (24 MHz × N/M); Speed Shift di solito acceso nel BIOS Intel |
| Latitude 5285 | i5-7300U, 0x806E9, 2C/4T | niente S3 (E7); firmware Dell: guardare le righe «TSC ADJUST» |
| in generale 6ª-9ª generazione | modelli 0x4E 0x5E 0x8E 0x9E (e Comet Lake 0xA5) | conosciuti dal kernel 27; 0xA6 (Comet Lake U) **no**: finta Haswell, un'altra strada |

## 8. Proposte (non fatte)

- **F/B:** non portare `ab61f5b9` per i nostri Intel finché il `sysctl` del § 5 non mostra che serve. Portare invece
  `edd4903d` (TSC fra i core) prima di togliere `cpus=1` per tutti: costa poco e copre i firmware sporchi.
- **C (hwprobe/guida, con A38):** mettere in `hwprobe` le stesse letture dello script: `TSC_ADJUST` e righe «TSC ADJUST»
  di `dmesg`, MSR 0x35 contro voci accese della MADT, bit 15 dell'MSR 0xE2, flag `hwp`. Con quei tre dati la live può dire
  da sola «tutti i core: sì / sì con il caricatore nuovo / no». Nella guida: «non usare `xnosmt`, spegni l'Hyper-Threading
  nel BIOS».
- **Autori di Anathema:** un `AnathemaHWP` gemello di `AnathemaCPPC` per Intel; in `parseMADT` saltare gli APIC ID già
  visti; per `xnosmt` su Intel, sistemare anche il conto dei thread (MSR 0x35) oppure rifiutarlo con Hyper-Threading acceso.

## 9. Run

Nessuna. I punti di questo lavoro (valori di `TSC_ADJUST` lasciati dal firmware, MADT dei BIOS desktop, CFG Lock, Speed
Shift) non si riproducono in QEMU: KVM non passa gli MSR dell'energia (E7) e il simulatore ha la sua MADT. Le prove SMP nel
simulatore le fa A36.
