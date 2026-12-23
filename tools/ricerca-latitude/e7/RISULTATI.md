# Latitude 5285: sospensione, risveglio e gestione dell'energia sotto macOS 27 / Anathema (E7, 23/12)

Questa è una parte del lavoro della sessione E sul PC di un amico (Dell Latitude 5285 2-in-1, i5-7300U Kaby Lake 806E9,
cioè famiglia 6 modello 0x8E). Anathema è alla versione v0.1.0-beta1 (`9a5310c`), macOS 27.3 26C62, KDK 26C60.

**Esito in breve: «da provare sul PC».** Due cose funzionano: la sospensione vera (S3) con risveglio, provata in QEMU,
e lo spegnimento del solo schermo. Sul Latitude però, con ogni probabilità, la sospensione vera non ci sarà: il PC ha solo
Modern Standby e la gestione dell'energia del processore (XCPM) è spenta dal caricatore. L'ibernazione non esiste sotto
Anathema. Consiglio: niente sospensione (`pmset`, più sotto), spegnere il PC invece di chiudere il coperchio.
Run: `51274992456` (riuscita).

## 1. Cosa c'è e cosa fa

| Pezzo | Dove | Stato sotto Anathema beta1 | Per il Latitude |
| --- | --- | --- | --- |
| Sospensione S3 | `AnathemaACPIPlatform` (`sleep.cpp`, `sleep_low.cpp`), caricatore `crates/anathema-xboot/src/s3.rs` | funziona in QEMU. Il caricatore salva la memoria del firmware che sta sotto il kernel; il driver esegue `_PTS`, entra in S3, poi `_WAK`. Si risveglia con il tasto di accensione, la sveglia RTC, il coperchio o i tasti PS/2. Non si risveglia da USB né dalla rete | serve `_S3` nelle tabelle ACPI: il Latitude probabilmente non lo ha (sotto) |
| Spegnimento dello schermo senza S3 | `AnathemaACPIPlatform` (`IOPMSetSleepSupported` = no) | funziona: macOS va nel suo stato «scuro». Schermo spento, processore, disco e rete accesi. Un tasto riaccende lo schermo | sembra una sospensione, ma consuma quasi come da acceso |
| Il framebuffer del firmware (IONDRV) blocca S3 | IONDRV, «System sleep preventers: .Display_boot» | **sempre**, con lo schermo del firmware: `pmset sleepnow` spegne solo lo schermo | anche sul PC vero, finché lo schermo resta quello del firmware. Con il framebuffer Intel di Tahoe (sessione D) non si sa |
| Coperchio | `AnathemaLid` (`AnathemaPlatform`, solo con `M27_LAPTOP=1`, non nella nostra copia) | aprire il coperchio risveglia il PC; chiuderlo **non** lo sospende (gli autori non hanno trovato perché) | il coperchio chiuso lascia il PC acceso |
| Ibernazione (`hibernatemode`) | nessuna | **non c'è**: il caricatore non legge un'immagine di ibernazione. Nella copia `hibernatemode` vale già 0 | da tenere a 0 |
| XCPM: frequenza, turbo, stati C, HWP/Speed Shift | nel kernel (131 simboli `_xcpm_*`) | **spento**. Ogni chiavetta ha `\anathema\xpatch-amd`; su un Intel conosciuto dal kernel (0x8E lo è) il caricatore applica dell'insieme AMD le correzioni MSR/xcpm, compresi `xcpm_bootstrap` e `xcpm_init` che tornano subito | il processore resta come lo lascia il BIOS: nessuno sceglie gli stati P e gli stati C profondi. A riposo usa solo HLT (C1/C1E), quindi consuma e scalda di più |
| AppleIntelCPUPowerManagement | — | non c'è nel KDK 26C60 (lo dicono anche gli autori in `PLATFORM.md`) | — |
| X86PlatformPlugin, X86PlatformShim, IOPlatformPluginFamily, ACPI_SMC_PlatformPlugin | KDK 26C60, x86_64 | **ci sono** e si collegano (sotto), ma non partono: chiedono come fornitore `AppleACPICPU` (di AppleACPIPlatform, che in 27 non c'è). La CPU di Anathema è `AnathemaCPU` (un `IOCPU`), e anche XCPM è spento | inutili oggi |
| Processori | `cpus=1` in `xargs.txt` (beta1) | un solo processore logico (`hw.ncpu: 1`) | l'i5-7300U ne ha 4: macOS ne usa 1. L'installer 0.1.0 (`8083935`) toglie `cpus=1` |
| CPUFriend, HibernationFixup, RTCMemoryFixup | acidanthera, plug-in di Lilu | esclusi: **Lilu non va sotto Anathema** (E6, run `51275288117`) | e comunque non servirebbero: CPUFriend dà i vettori di frequenza a X86PlatformPlugin, che non parte; non c'è ibernazione da correggere; AppleRTC non c'è |

Fonti (sola lettura, Anathema `9a5310c`): `tools/m27/drivers/PLATFORM.md` (sezioni Sleep, Power management,
Battery/AC/lid), `PROGRESS.md`, `crates/anathema-xboot/src/main.rs` (circa righe 1719-1760 e 2149-2270, e il ciclo
delle correzioni: «on an intel cpu ... only the msr patches of the amd set are wanted»), `patches.rs`
(`AMD_PATCHES`, `KERNEL_INTEL_MODELS` con 0x8e), `s3.rs`, `tools/m27/r273/pipeline/70-stick-portable.sh` (scrive
`xpatch-amd` e `cpus=1`), `crates/anathema-core/src/kc.rs` (fa lo stesso), `tools/m27/kext/AnathemaACPIPlatform/sleep.cpp`.
`xpatch-amd` resta anche in `8083935` e nel loro `main`. La OptiPlex 9020 (Haswell vero) ha raggiunto la scrivania con
`xpatch-amd`, quindi con XCPM spento: è la strada provata per un Intel vero.

## 2. A tavolino (run `51274992456`, passo 1)

- **Kext di energia nel KDK 26C60** (sono x86_64): `IOPlatformPluginFamily` 6.0.0d8 con i plug-in `X86PlatformPlugin`,
  `X86PlatformShim`, `ACPI_SMC_PlatformPlugin`, `IOPlatformPluginLegacy`, `VMPlatformPlugin`, `AppleSMCPDRC`; poi
  `AppleFIVRDriver` 4.1.0 (si aggancia a `IOACPIPlatformDevice` `processor`), `AppleIntelSlowAdaptiveClocking` 4.0.0,
  `AppleSMC` 3.1.9, `AppleSMCLMU`, `AppleSmartBatteryManager` 161, `AppleSMBusController`, `AppleGraphicsPowerManagement`
  (AGPM) 137.2.
- **Non ci sono:** AppleIntelCPUPowerManagement (né il Client), AppleACPIPlatform, AppleRTC, AppleLPC, AppleHPET,
  AppleEFIRuntime/NVRAM, AppleACPIEC/Buttons, AppleSMBIOS.
- Personalità: `X86PlatformPlugin`, `ACPI_SMC_PlatformPlugin` e `VMPlatformPlugin` si agganciano tutti a
  `AppleACPICPU` con `IOCPUNumber` 0 e `IOResourceMatch` ACPI; `X86PlatformShim` si aggancia a `X86PlatformPlugin`.
- **Kernel:** 131 simboli `_xcpm_*` (`xcpm_bootstrap`, `xcpm_init`, `xcpm_cstate_table`, `xcpm_frequency_vector`,
  `xcpm_dvfs_*` e altri), `_pmKextRegister`, `_pmCPU*`, `_machine_idle`, `_acpi_idle_kernel`, `_acpi_sleep_kernel`,
  tutto `_hibernate_*`. Il codice dell'ibernazione nel kernel c'è; manca chi rilegge l'immagine all'avvio.
- **Collegamento con kcbuild** (base di `kc-roots.txt` più questi, `kc-energia.sh`): `IOPlatformPluginFamily`,
  `X86PlatformShim`, `X86PlatformPlugin` e `ACPI_SMC_PlatformPlugin`, uno alla volta e tutti insieme: uscita 0, sempre e
  solo i 3 simboli aperti di AMFI che ha anche la base, nessuno nuovo. La collezione va da 9,6 a 9,9 MB.
- **Collezione della copia `50842167900`:** 73 bundle id. Ci sono AppleSMC, IOACPIFamily e i kext di Anathema
  `acpi`, `accel`, `amfi`, `usbmap`. Non ci sono i kext da portatile (`M27_LAPTOP`) né nessun plug-in di piattaforma.
  `xargs.txt` ha `cpus=1`, e `xpatch-amd` c'è.

## 3. In QEMU (run `51274992456`, passo 2)

Macchina Intel di GitHub, `Haswell-noTSX-IBRS,stepping=3`: è un modello Intel conosciuto dal kernel, come lo 0x8E del
Latitude, quindi il caricatore prende la stessa strada. 8 GB, 1 processore, OVMF con SMM, la copia scritta come fa la
live. Un servizio di launchd (`energia.py radice`) scrive sulla console: sysctl, pmset e il root domain. Poi due
sospensioni con `pmset sleepnow`; la seconda ha anche la sveglia RTC `pmset relative wake 60`. Dal monitor di QEMU si
guarda lo stato: «suspended» vuol dire S3.

Caricatore, uguale in tutte le fasi: `cpu: family 0x6 model 0x3c, amd=false, amd patches=true`, `patched
xcpm_bootstrap`, `patched xcpm_init`, tsc_init 0x198/0x194/0xce, SYSENTER e rdmsr di i386_init. In macOS:
`machdep.xcpm.mode: 0`, `vectors_loaded_count: 0`, `ratio_changes_total: 0`, `deep_idle_count: 0`,
`machdep.cpu.mwait.sub_Cstates: 0`. Si vede anche `hw.cpufrequency` = min = max = 2,7 GHz: è la frequenza del TSC, non
quella vera. Poi `hw.ncpu: 1`, `kern.hibernatemode: 0`, `pmset sleep 0` (da `anathema-bootfix`), `IOSleepSupported = Yes`.

| Fase | Tabelle ACPI | Caricatore | Cosa fa `pmset sleepnow` | Risveglio | Panic |
| --- | --- | --- | --- | --- | --- |
| `vga-s3` (VGA standard) | con `_S3` | «firmware has _S3», blocco S3 a 0x7c47b000, 4 zone del firmware sotto il kernel (0x800000-0x900000) | **niente S3**: «System sleep preventers: .Display_boot» (IONDRV), solo «Display is turned off» | lo schermo si riaccende con un tasto («Display is turned on») | no |
| `vga-nos3` (come un portatile con solo Modern Standby) | senza `_S3` | «no _S3 in the DSDT/SSDTs, macOS only turns the display off»; `AnathemaACPI: no sleep, no S3 on this machine`; il root domain non offre più la sveglia a calendario | solo schermo spento (stato «scuro», processore acceso) | un tasto riaccende lo schermo | no |
| `novga-s3` (nessuno schermo) | con `_S3` | come la prima | **S3 vero**: `PMRD: System Sleep`, `IOCPUSleepKernel`, `AnathemaACPI: sleep 1, entering S3`, `acpi_sleep_kernel hib=0`; QEMU «paused (suspended)» | 1° giro: `system_wakeup` dal monitor dopo 45 s → «awake: PWRB», «Wake from Normal Sleep ... due to PWRB/User». 2° giro: **da solo con la sveglia RTC a 60 s** («awake: RTC (Alarm)», `kern.wakereason: RTC`). Dopo, il sistema va avanti normalmente | no |

Quindi sulla nostra copia la sospensione vera funziona in tutta la catena (caricatore, copia della memoria del firmware,
driver, kernel, risveglio a tasto e a sveglia), ma solo quando nessuno schermo la blocca. Con lo schermo del firmware
(IONDRV) e senza `_S3` si ha solo lo schermo spento. (Nel registro delle fasi manca qualche riga del monitor, perché la
sorveglianza si fermava dopo il primo comando. Il risveglio però si vede nella seriale. Il difetto è corretto nel
workflow per le prossime volte.)

Non provabili in QEMU: il framebuffer Intel di Tahoe (con la grafica simulata di D si potrebbe, ma non l'ho toccata), il
coperchio (servono i modelli `acpi-lid` del QEMU di Anathema), Modern Standby vero (S0ix, `_DSM` PEP), XCPM (KVM non
passa gli MSR di gestione dell'energia: per questo anche nel simulatore resta spento).

## 4. Il Latitude 5285: S3 o solo Modern Standby?

Cosa dicono le fonti pubbliche (da verificare sul PC):
- il documento di Dell «statement of volatility» del Latitude 5285 elenca tra gli stati supportati Modern Standby, S4
  e S5; S3 non compare tra quelli citati. Ho letto solo l'estratto di una ricerca: dl.dell.com non era raggiungibile da qui;
- i messaggi del 2017 sulla lista del kernel Linux («Modern Suspend on Dell Latitude 5285 does not resume») e una
  segnalazione su Arch (FS#54793) parlano di sospensione «s2idle» sul 5285;
- è un 2-in-1 senza ventola con Kaby Lake-U, del 2017: sono macchine pensate per Connected/Modern Standby.

Conclusione probabile: **niente S3**, quindi sotto Anathema si avrà lo stato della fase `vga-nos3`. Può darsi però che
il DSDT di Dell contenga `_S3_` dentro una condizione. Il caricatore cerca solo il nome, quindi scriverebbe «firmware
has _S3». Ma il driver valuta `\_S3` mentre il sistema gira (`AcpiGetSleepTypeData`), e se l'oggetto manca scrive «no S3
on this machine». In ogni caso non succede niente di male.

**BIOS (solo documentato, mai da aggiornare in automatico).** La versione più recente che ho trovato è **1.23.0
(agosto 2023)**: è la «remediated version» del Latitude 5285 2-in-1 nell'avviso di sicurezza Dell DSA-2023-221 (UEFI AMI).
La pagina di Dell (dell.com, Drivers & Downloads, Latitude 5285 2-in-1) non era raggiungibile da questa sessione:
versione, data e note vanno confermate lì. Dalle note che ho potuto vedere non risulta niente sulla sospensione:
sono aggiornamenti di sicurezza e microcodice. Nel setup del BIOS conviene guardare, senza cambiare niente per ora:
- Power Management: «Block Sleep», «Lid Switch», «USB Wake Support», «Wake on WLAN»;
- Performance: «Intel SpeedStep», «C-States Control», «Intel TurboBoost» e, se c'è, «Intel Speed Shift Technology».

Con XCPM spento, frequenza e turbo li governa solo il firmware: queste voci vanno lasciate **attive**. Se c'è una voce che
sceglie S3 («Sleep Mode», «Force S3»), si annota e non si cambia. I nomi delle voci sono quelli soliti dei Latitude
dell'epoca: sul 5285 sono da verificare.

## 5. Rischi sul PC vero

1. **Sospensione che non torna o schermo nero dopo il risveglio.** Se il PC avesse S3 e il framebuffer Intel di Tahoe
   (D) permettesse la sospensione, nessuno ha mai provato su un PC vero il risveglio di quel framebuffer sotto Anathema.
   AnathemaFB, per esempio, non riaccende un pannello Intel. Si rischia lo schermo nero o un PC che non risponde: allora
   bisogna spegnerlo tenendo premuto il tasto, e il lavoro aperto si perde. APFS di solito regge.
2. **Il «sonno» che non è sonno.** Senza S3 (il caso probabile), `pmset sleepnow` o il menu Apple spengono solo lo
   schermo, mentre processore, disco e Wi-Fi restano accesi. Nella borsa il PC scalda e scarica la batteria. Chiudere il
   coperchio non lo sospende (vale anche con `M27_LAPTOP=1`).
3. **Consumo e calore senza XCPM.** A riposo il processore usa solo HLT, senza stati C profondi né gestione della
   frequenza. Si aggiunge `cpus=1`: macOS usa 1 thread su 4. La batteria dura meno che sotto Windows o Linux. Non è un
   pericolo: il PC è senza ventola, la protezione termica del processore resta quella dell'hardware e funziona da sola.
4. **Ibernazione:** non c'è. Se qualcuno mettesse `hibernatemode 3` o `standby 1`, un'immagine scritta non verrebbe mai
   riletta. Va tenuto tutto a 0.
5. **Accendere XCPM sul PC vero** (togliere `xpatch-amd`): **mai provato da nessuno** su un Intel vero sotto Anathema.
   Il kernel scriverebbe l'MSR 0xE2: con CFG Lock attivo (lo legge già la sonda `hwprobe`, `firmware.py`) il risultato è
   un'eccezione e un panic all'avvio. In più toglierebbe anche le altre correzioni (tsc_init, SYSENTER, i386_init).
   Non va fatto adesso.

## 6. Piano per il PC vero

1. **Primo avvio così com'è.** Prima di fare qualsiasi altra cosa, nel Terminale di macOS:
   `sudo pmset -a sleep 0 hibernatemode 0 standby 0 autopoweroff 0 powernap 0`. Lo schermo può spegnersi
   (`displaysleep 10`), il sistema no. Se si vuole che macOS rifiuti qualsiasi sospensione, anche dal menu, si crea il
   file vuoto `\anathema\xnosleep` sulla chiavetta: il caricatore mette `/defaults/sleep-disabled`. Il PC si spegne
   invece di chiudere il coperchio.
2. **Leggere, sempre in macOS:** `sysctl hw.ncpu machdep.xcpm.mode`; `pmset -g`; `pmset -g assertions` (la riga
   «System sleep preventers»); sulla chiavetta, in `\anathema\boot.log`, le righe `sleep:`, `s3:` e `cpu: family`.
3. **Dalla live Linux** (non serve macOS), da chiedere al proprietario:
   - `cat /sys/power/mem_sleep`: «[s2idle]» da solo vuol dire niente S3; se c'è anche «deep», S3 esiste;
   - `sudo dmidecode -s bios-version` e `-s bios-release-date`;
   - le tabelle ACPI (`sudo acpidump > acpi.txt`), per cercare `_S3_` nel DSDT e il bit 21 (LOW_POWER_S0_IDLE) dei flag
     della FADT;
   - `grep -o 'hwp[a-z_]*' /proc/cpuinfo | sort -u`, per sapere se Speed Shift è attivo nel BIOS.

   **La sonda `hwprobe` oggi non raccoglie niente di questo**, a parte CFG Lock (MSR 0xE2) e la versione del BIOS
   (`dmi.py`). Proposta, non fatta: aggiungere a `hwprobe` `/sys/power/mem_sleep`, il flag LOW_POWER_S0 della FADT
   (`/sys/firmware/acpi/tables/FACP`, byte 112, bit 21), se `_S3_` compare nel DSDT, il bit HWP della CPUID 6, gli MSR
   0xCE (rapporti minimo e massimo) e 0x1A0 (turbo spento sì/no).
4. **Solo se `mem_sleep` mostra «deep»:** una prova di `pmset sleepnow` con niente di aperto, risveglio con il tasto di
   accensione. Annotare se torna lo schermo; se resta nero ma il PC risponde, annotarlo e spegnerlo. Se la grafica Intel
   di D non è attiva, lo schermo del firmware (IONDRV) bloccherà comunque S3, come nella fase `vga-s3`.
5. **Più avanti, solo come esperimento separato** e dopo un avvio riuscito: una chiavetta di prova senza `xpatch-amd`,
   solo se CFG Lock è spento, per vedere se XCPM nativo parte sul Kaby Lake. Se non riparte si rimette il file. Meglio
   chiedere prima agli autori di Anathema.
6. **Con l'installer 0.1.0 (`8083935`)**, quando B lo porta in `main`: non c'è più `cpus=1`, quindi tutti e 4 i thread.
   Va verificato sul PC che regga.

## 7. File e run

- `tools/ricerca-latitude/e7/energia.py`: elenco dei kext di energia del KDK e dei simboli, kext della collezione,
  servizio di prova per macOS, rapporto delle fasi.
- `tools/ricerca-latitude/e7/kc-energia.sh`: collegamento di prova con kcbuild (come `kc-con-amd.sh` di A6).
- `tools/ricerca-latitude/e7/kcbuild-tutti.py`: copia di quello di A6.
- `.github/workflows/prova-latitude-e7.yml`: input `licenze_apple`, `copia_da`, `fasi` (`vga-s3 vga-nos3 novga-s3`),
  `minuti`, `kdk`.
- Run `51274992456` (AGREE, copia `50842167900`, macchina Intel con Haswell simulato): riuscita. Nessun kext di terze
  parti scaricato (nessuno serve), nessun file di Apple pubblicato.

**Riepilogo: da provare sul PC.** La sospensione S3 funziona in QEMU quando nessuno schermo la blocca. Sul Latitude si
avrà probabilmente solo lo schermo spento (Modern Standby, nessun `_S3`). XCPM è spento, `cpus=1`, non c'è ibernazione.
Consiglio: `pmset -a sleep 0 hibernatemode 0 standby 0 autopoweroff 0`, eventualmente `\anathema\xnosleep`, e spegnere
il PC invece di chiudere il coperchio.
