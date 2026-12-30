# A48: le BAR della GTX 1660 sul PC B85 senza «Above 4G Decoding»

Solo ricerca, nessuna run e nessuna modifica alla live. Ho letto i progetti degli autori solo in sola lettura, da cloni
anonimi:

- `summythq/anathema-drivers`: `8ed6c7a` (driver di 0.1.5) e `39f8921` (driver provato sulla GTX 1650).
  `39f8921` viene prima di `8ed6c7a`. Il codice delle BAR è lo stesso nei due, cambiano solo i numeri di riga (vedi
  sotto). Anche `DESCRIPTION.md`, `BLACKWELL-TESTS.md` e `HANDOFF.md` sono uguali.
- `summythq/anathema`: `070cf06` (installatore 0.1.5, tag `installer-v0.1.5`) e `main` `4cd23669` (29/12).
- Le descrizioni delle PR #165, #408 e #48 le ho lette con la ricerca pubblica di GitHub. L'API diretta del repository
  qui è chiusa.

Le righe citate sono di `8ed6c7a`, se non è scritto altro.

Il PC è un MEDION B85M-E45 (MS-7817) con i7-4770, 16 GB di RAM e BIOS V10.9 del 2015. La GTX 1660 è
`10de:2184`, sottosistema `1458:3FC8`, con 6 GB e VBIOS 90.16.25.00.4c. La HD 4600 è spenta.

## In breve

1. La GTX 1660 non ha bisogno di indirizzi sopra i 4 GB. Le sue BAR fanno in tutto circa 305 MiB:
   - BAR0, 16 MiB;
   - BAR1, 256 MiB;
   - BAR3, 32 MiB;
   - ROM, 512 KiB.

   Sotto i 4 GB ci stanno. Sullo stesso PC la RX 570 chiedeva già 256 MiB + 2 MiB e con macOS 27 è arrivata alla
   scrivania (C1).
2. **NVClean non vuole le BAR sopra i 4 GB.** Controlla solo quattro cose:
   - che le tre BAR abbiano un indirizzo;
   - che stiano in una finestra `_CRS` del ponte verso la CPU (host bridge);
   - che non stiano sull'area MCFG;
   - che la schermata d'avvio sia nella BAR1.

   Non sposta mai una BAR. Con una BAR1 da 256 MiB su Turing non cambia niente («nothing to do»). Anche il caricatore
   0.1.5 non sposta BAR:
   - `pci64` agisce solo se una scheda video sta già sopra i 4 GB;
   - `rebar` rimpicciolisce solo le BAR ridimensionabili oltre 256 MiB.

   Senza Above 4G nessuno dei due fa niente. Nessuno dei due può nemmeno «accendere» la decodifica sopra i 4 GB.
3. **Il reset sul PC degli autori (GTX 1650, A520)** non veniva da una BAR1 grande né da ReBAR. La GTX 1650 ha
   BAR1 da 256 MB e niente ReBAR. Il problema erano **BAR messe su indirizzi che la scheda madre non instrada**: la BAR3
   messa da macOS sopra l'area di configurazione PCI (MCFG), prima della correzione #165, e i tentativi del driver di
   spostare le BAR sopra i 4 GB con Above 4G spento. La #165 c'è in 0.1.5. Il driver ora controlla `_CRS` e MCFG e non
   sposta più niente.
4. **Sul B85 si può provare senza Above 4G**, con la riga d'avvio normale:
   - `npci=0x3000` resta;
   - niente `anxpci64=1`;
   - non serve `anxrebar=0`.

   Servono il CSM spento (avvio solo UEFI), l'uscita primaria sulla scheda PCIe e il monitor sulla GTX. Se il problema
   fosse lo spazio delle BAR, lo dicono righe precise in `boot-try.log` e in `nvclean.state` (§ 4.2). Nel caso peggiore,
   se il controllo funziona, la GPU non parte e resta la schermata d'avvio.

## 1. Le BAR della GTX 1660 e lo spazio sotto i 4 GB

### 1.1 Grandezze e tipo

Le TU116 (GTX 1650 e 1660) hanno di solito queste BAR. I valori vengono dagli elenchi `lspci` pubblici di queste
schede, non da questo PC. Vanno confermati con `lspci -vvv` o con il registro di NVClean.

| BAR | Cosa | Grandezza | Tipo |
| --- | --- | --- | --- |
| BAR0 (0x10) | registri | 16 MiB | 32 bit, non prefetchable |
| BAR1 (0x14) | finestra sulla memoria video | 256 MiB | 64 bit, prefetchable |
| BAR3 (0x1c) | memoria delle istanze | 32 MiB | 64 bit, prefetchable |
| BAR5 | porte I/O | 128 byte | I/O |
| ROM | VBIOS | 512 KiB | |

Che BAR1 e BAR3 siano a 64 bit lo dice anche NVClean:

- `NVClean/src/kext/gpu.cpp` righe 78-80: «BAR1 and BAR3 are 64-bit»;
- `src/nvos/gpu.c` riga 447: «BAR0 registers (config 0x10), BAR1 framebuffer window (0x14, 64-bit), BAR3 instance
  memory (0x1c, 64-bit)».

«64 bit» vuol dire solo che *possono* stare sopra i 4 GB, non che ci *devono* stare.

Le GTX 16 non hanno Resizable BAR, quindi la BAR1 resta di 256 MiB. Lo scrive anche
`NVClean/src/nvos/gpu.c` righe 310-319: «Every card without resizable BAR runs with 256 MB, as the tested GTX 1650
does».

### 1.2 Ci stanno sotto i 4 GB?

Sì. La porta PCIe 00:01.0 deve inoltrare due pezzi:

- circa 16,5 MiB non prefetchable (BAR0 e ROM);
- un pezzo prefetchable di 288 MiB, con la BAR1 allineata a 256 MiB.

Un B85 con 16 GB di RAM e BIOS AMI di quegli anni di solito ha:

- la fine della RAM sotto i 4 GB (TOLUD) fissata dal BIOS fra circa 0xC0000000 e 0xE0000000, secondo quanto MMIO
  serve;
- l'area MCFG (PCIEXBAR) di solito a 0xF8000000-0xFBFFFFFF;
- da 0xFEC00000 in su APIC, HPET, registri del chipset e flash.

Restano di solito da 0,5 a 1 GB per le schede PCI. Questi sono valori tipici, non letti da questo PC.

Che sul PC ci stiano davvero lo dicono già due fatti:

- **Windows usa la GTX 1660 su questo BIOS**. Il rapporto di Windows del 30/12 in STATO lo mostra, e il BIOS non ha la
  voce Above 4G. Quindi il firmware ha già trovato posto alle BAR, quasi certamente sotto i 4 GB.
- **La RX 570**, con una BAR0 da 256 MiB e una BAR2 da 2 MiB, stava sotto i 4 GB e sotto macOS 27 con Anathema
  (`npci=0x3000`) è arrivata alla scrivania (STATO, 28/12, «C1 avvio»). La GTX chiede circa 46 MiB in più. In più la
  HD 4600 spenta libera le sue BAR (circa 256 MiB + 4 MiB).

Gli autori di NVClean prevedono lo stesso caso per un PC Haswell del 2013 senza Above 4G, il loro Dell XPS 8700.
`NVClean/docs/BLACKWELL-TESTS.md` righe 13-15 dice: «The XPS 8700's 2013-era firmware may have no "Above 4G decoding":
then BAR1 must be 256 MB below 4 GB, or the card gets no BAR1 at all (and NVClean leaves it alone: "has no address
assigned")». Per loro quindi una BAR1 da 256 MB sotto i 4 GB è il caso normale.

## 2. Cosa chiedono NVClean e il caricatore 0.1.5

### 2.1 NVClean (`8ed6c7a` e `39f8921`)

**Condizioni per prendere la scheda.** Le elenca `NVClean/docs/DESIGN.md` righe 42-49:

- tutte e tre le BAR hanno un indirizzo e stanno nelle finestre `_CRS` del ponte verso la CPU;
- la schermata d'avvio è nella BAR1.

Non c'è nessuna richiesta di indirizzi sopra i 4 GB.

**Il codice** sta in `NVClean/src/kext/gpu.cpp`:

- `nvc_check_device`, righe 59-106:
  - per ogni BAR legge l'indirizzo dai registri della scheda, metà alta compresa;
  - se una BAR non ha indirizzo, scrive «%s has no address assigned: leaving the card to the firmware framebuffer»
    (righe 72-76);
  - se l'indirizzo è 0, scrive «reads as address 0» (righe 93-96);
  - scrive anche ogni BAR con grandezza e tipo (riga 88).
- `barUsable`, righe 164-172 (in `39f8921` riga 161):
  - la BAR deve stare tutta dentro una finestra `_CRS` e non toccare nessun intervallo MCFG;
  - altrimenti scrive «is outside every host bridge window» oppure «overlaps PCI configuration space (MCFG)».
- `checkBars`, righe 215-239 (in `39f8921` righe 212-236):
  - scrive «BARs usable: BAR0 yes/NO, BAR1 …, BAR3 …»;
  - se la BAR0 non va, scrive sulla console «the card's registers (BAR0 0x…) are not reachable; leaving the boot
    screen. Check Above 4G Decoding.» (righe 233-236);
  - se non vanno la BAR1 o la BAR3, `bars_ok` è falso e `nvc_gpu_start` rifiuta con «BARs not usable, refused»
    (`src/nvos/gpu.c`). La schermata d'avvio resta.
- Attenzione: se il ponte non ha `_CRS`, il controllo delle finestre passa sempre (`insideWindow`, riga 153:
  `if (!gHaveCrs) return true;`). Se manca la tabella MCFG, il controllo su MCFG non si fa (riga 147). Su un B85
  normale ci sono tutte e due.

**Schermata d'avvio nella BAR1.** In `NVClean/src/kext/fb.cpp` righe 158-166 i messaggi sono:

- «no usable boot screen» se il firmware non dà un framebuffer lineare;
- «the boot screen (…) is not in this card's BAR1: not taking it» se la schermata non è nella BAR1.

Serve quindi il GOP della GTX, cioè avvio UEFI con CSM spento e uscita primaria sulla scheda PCIe.

**Non sposta mai le BAR.** Lo dicono `fb.cpp` righe 197-198 e `DESIGN.md` righe 100-110: «The driver never moves a
BAR».

**BAR1 da 256 MiB.** `bar1_window` sta in `src/nvos/gpu.c` righe 321-343 (stessa riga in `39f8921`). Riga 326:
`if (size <= def && (reach == size || family == NVC_FAMILY_TURING)) return 1;`, con il commento «as every card
without resizable BAR, and Turing as it was tested: nothing to do».

- Con 256 MiB non scrive chiavi nel registro di NVIDIA e il resource manager usa la BAR1 così com'è.
- `nvc_bar1mb` serve solo per BAR1 più grandi di 256 MB (README, riga 168). Sulla GTX 1660 non serve.
- Una BAR1 grande serve solo per la «static BAR1» delle schede da 16-24 GB (`DESIGN.md` righe 149-174), che NVClean
  comunque spegne.

**Quanta BAR1 raggiunge la CPU.** `bar1Reach`, righe 177-212, guarda la finestra della porta PCIe sopra la scheda e i
bit d'indirizzo della CPU. Il risultato finisce nel registro come «root port …: memory window reg …» e, se qualcosa
taglia la BAR1, come «the root port forwards only N MB of it».

### 2.2 Caricatore 0.1.5 (`anathema-xboot`, `070cf06`)

**La riga d'avvio di base.** `crates/anathema-core/src/kc.rs` riga 715 contiene `npci=0x3000`. Secondo
`crates/anathema-xboot/src/pci64.rs` righe 1-2, «the 0x2000 in it forbids IOPCIFamily … to place anything above
4 GiB». Quindi macOS mette tutte le BAR sotto i 4 GB.

**`pci64`** (`pci64.rs`, chiamato da `main.rs` righe 2346-2362):

- cerca le schede video che il firmware ha messo **sopra** i 4 GB e che non ci stanno sotto;
- solo in quel caso cambia `npci=0x3000` in `npci=0x1000`, così macOS le lascia dove le ha messe il firmware;
- senza schede sopra i 4 GB scrive «pci64: no graphics card above 4 GiB, boot line left alone» (riga 280);
- non scrive mai una BAR: legge e misura soltanto;
- argomenti: `anxpci64=0` lo spegne, `anxpci64=1` toglie sempre il 0x2000 (righe 263-266).

Sul B85 senza Above 4G dirà «no graphics card above 4 GiB». **`anxpci64=1` non va usato**: senza una finestra sopra i
4 GB instradata dal chipset non c'è un posto sopra i 4 GB da usare.

**`rebar`** (`rebar.rs`, chiamato da `main.rs` righe 3340-3380, appena prima di passare al kernel):

- tocca solo le schede video (classe 03) che hanno la capability Resizable BAR (0x15);
- rimpicciolisce solo le BAR più grandi di 256 MiB, **allo stesso indirizzo** (righe 11-18; `shrink` riga 178;
  `TARGET` = 256 MiB riga 27);
- non ingrandisce, non sposta e non rimette com'era;
- `anxrebar=0` lo spegne (`main.rs` riga 3352).

Sulla GTX 1660 ci si aspetta «rebar 01:00.0 10de:2184: no resizable BAR capability, left alone» oppure «BAR1 256 MiB,
small enough for macOS, left alone». **Non serve nessun argomento.**

**Può il caricatore sostituire Above 4G?** No:

- la decodifica sopra i 4 GB la decide il firmware, con la finestra a 64 bit del ponte verso la CPU (`_CRS`) e
  l'instradamento del chipset;
- `pci64` e `rebar` non la creano e non spostano BAR;
- sulla GTX 1660 non serve comunque.

**Rischi dei due passi:** sul B85 nessuno. `rebar` spegne la decodifica della scheda per pochi accessi solo quando
c'è la capability e una BAR oltre 256 MiB (`main.rs` righe 3366-3371), cioè non qui.

### 2.3 AnathemaACPIPlatform con la #165 (in 0.1.5)

Commit `cf41a522`, 15/12, presente in `070cf06`. Il ponte PCI passa a macOS le finestre **senza** i registri della
scheda madre (PNP0C01/PNP0C02). Quello che il firmware ha dato ai dispositivi resta. Dalla descrizione della PR #165:
«macOS leaves a device where the firmware put it as long as everything fits. The bug needs something macOS has to
place itself: a BAR above 4 GB (the stick's `npci=0x3000` forbids those), a card without an address, a display ROM».

Sul B85 senza Above 4G nessuna BAR sta sopra i 4 GB, quindi macOS non ha niente da spostare.

## 3. Perché il PC degli autori si resettava

Il PC è un Ryzen 5 5500 con BIOSTAR A520MHP, 32 GB di RAM e GTX 1650 `10de:2188`. Ecco cosa dicono le loro fonti.

**Le fonti, dove dicono cosa:**

- `NVClean/docs/DESCRIPTION.md` righe 41-47: Above 4G acceso; il firmware mette la BAR1 a `0x7fe0000000`.
- Stesso file, righe 105-108: «Earlier finding on this PC: with "Above 4G Decoding" off, the windows were moved to
  addresses the board did not route, and the PC reset itself the first time the GPU firmware touched them. Check that
  the windows are in a range the host bridge really decodes (its ACPI `_CRS`) before using them».
- `NVClean/docs/DESIGN.md` righe 100-108:
  - MCFG sull'A520 è 0xf0000000-0xf7ffffff, dentro la finestra `_CRS` a 32 bit;
  - il firmware mette BAR1/BAR3 a 0x7fe0000000/0x7ff0000000;
  - macOS con `npci=0x3000` le rimette a 0xe0000000/0xf0000000, con la **BAR3 dentro MCFG**;
  - succedeva perché il kext di piattaforma passava finestre con dentro i registri della scheda madre («Anathema #165
    removes them»);
  - poi: «The driver never moves a BAR: two attempts on the test PC (both BARs above 4 GB with decoding off; BAR3 alone
    with the console live on BAR1) hung the machine or reset it».
- `NVClean/HANDOFF.md` riga 469: «GSP starts, then WindowServer crash loop or a reset | macOS put BAR3 on PCI
  configuration space (MCFG) | `AnathemaACPIPlatform` with #165».
- `anathema` `PROGRESS.md` (`070cf06` riga 231, 18/12): «NVClean root causes on that card, each found from a failed
  native boot: BAR3 on PCI configuration space without the platform kext of #165; …». Dice anche che altri due errori
  del driver (un mutex nullo e un puntatore `compressible` nullo) «looked like hardware resets».

**Cosa vuol dire.** Le loro note non danno altri dettagli sulla prova con Above 4G spento: non ci sono un'issue a parte
né un commit. La storia di NVClean è arrivata in `anathema-drivers` in un solo commit (`afed080`, 18/12). Le due letture
possibili, tutte e due con le loro parole, sono:

- **la più probabile**: con Above 4G spento il driver di allora spostava le BAR sopra i 4 GB, per toglierle da MCFG
  («both BARs above 4 GB with decoding off»). Il chipset non instradava quegli indirizzi, e al primo accesso del GSP
  il PC si resettava;
- **l'altra**: è lo stesso problema di MCFG di prima della #165, con BAR messe da macOS su indirizzi che non sono della
  PCI.

In tutti e due i casi:

- **non era la BAR1 grande** (la GTX 1650 ha 256 MB);
- **non era ReBAR** (la GTX 1650 non ce l'ha);
- **non era un difetto del firmware della A520 in sé**: erano BAR finite su indirizzi non instradati.

Oggi le due strade sono chiuse: la #165 è in 0.1.5, e NVClean non sposta BAR e rifiuta di avviare la GPU se una BAR è
fuori da `_CRS` o su MCFG.

**Gli autori stessi spengono Above 4G** quando la RAM sotto i 4 GB lascia poco spazio:

- `docs/hardware.md` (`070cf06` riga 35): «A520 board, Ryzen 3 4100, Radeon 550 | Desktop | Resize BAR and Above 4G
  Decoding off»;
- `PROGRESS.md` riga 54: «Ryzen 3 4100: needs Resize BAR and Above 4G Decoding off»;
- `docs/troubleshooting.md` (`070cf06` righe 53-57), per un blocco su «PCI configuration»: prima Resize BAR spento,
  poi «Turn off Above 4G Decoding too».

## 4. Cosa fare sul B85

### 4.1 Si può provare senza Above 4G? Sì

- **Riga d'avvio:** quella normale della collezione di prova, con `npci=0x3000` com'è.
  - Niente `anxpci64=1`.
  - `anxrebar=0` non serve: non fa danni, ma non serve.
  - `nvc_bar1mb` non serve.
- **Prima prova più prudente (proposta):** `nvc_gsponly=1` (README riga 174). Avvia il GSP e fa il test della BAR1
  senza accendere lo schermo. Poi la BAR1 torna in modo fisico e la schermata d'avvio resta. Così si vede se le BAR
  funzionano prima di provare lo schermo. Esiste sia in `39f8921` sia in `8ed6c7a`.
- **HDMI:** con il monitor su HDMI aggiungere `nvc_60hz=1` (README riga 188): 1920x1080 a 60 Hz, 148,5 MHz, senza
  lo scrambling di HDMI 2.0. Con DisplayPort non serve. DisplayPort resta il collegamento consigliato, come per A47:
  la scheda è stata provata solo così.
- **Utili sempre:** `nvc_dbg=3` (è già il valore di base) e `nvc_timeout` di base (100 s). Dopo una partenza morta
  serve `nvc_force=1` solo se si vuole riprovare subito.
- **Nota su STATO (A47):** A47 consiglia «Above 4G acceso». Per una scheda con BAR1 da 256 MiB, se la voce non esiste,
  va bene così. Se esiste, lasciarla come la usa Windows oggi. Spenta è la via in cui non si sposta niente: è quella
  degli autori per l'XPS 8700 e per la Radeon 550.

### 4.2 I segnali nei registri

**In `\anathema\boot-try.log`** sulla partizione EFI (lo scrive `main.rs` righe 3434-3442):

- `command line:` con `npci=0x3000`;
- `pci64: no graphics card above 4 GiB, boot line left alone`: atteso;
- `rebar 01:00.0 10de:2184: no resizable BAR capability, left alone` o `… small enough for macOS, left alone`:
  atteso;
- l'indirizzo della schermata d'avvio deve stare dentro la BAR1, per esempio 0xC0000000-0xE0000000.

Se sul B85 compaiono «does not fit», «stays N MiB» o «graphics card … is above 4 GiB», il firmware ha messo la
scheda sopra i 4 GB: vuol dire che la voce esiste ed è accesa.

**In `/private/var/db/nvclean.state`**, nelle righe `pinned:` (README righe 205-221), va tutto bene se:

- `BAR0: 0x…, 16 MiB (32-bit, not prefetchable; IOKit says 0x…)`;
- `BAR1: 0x…, 256 MiB (64-bit, prefetchable; …)`;
- `BAR3: 0x…, 32 MiB (64-bit, prefetchable; …)`;
- ci sono le righe `_CRS window N: …`, `MCFG (PCI config space) 0x…-0x…` e `root port 00:01.0: …`;
- `BARs usable: BAR0 yes, BAR1 yes, BAR3 yes`.

**Segnali che il problema è lo spazio o la posizione delle BAR:**

- `has no address assigned` oppure `reads as address 0`: il firmware o macOS non ha dato posto;
- `is outside every host bridge window`: la BAR sta fuori dalle finestre del ponte;
- `overlaps PCI configuration space (MCFG)`: la BAR sta su MCFG;
- `config registers say 0x…, IOKit 0x…`: macOS ha spostato una BAR;
- `BARs usable: … NO`, `nvc_gpu_start: BARs not usable, refused`, oppure sulla console `Check Above 4G Decoding.`;
- `the root port forwards only N MB of it`: la porta PCIe inoltra solo una parte della BAR1;
- `host bridge …: no _CRS` o `no ACPI MCFG table found`: i controlli sono ciechi, quindi **attenzione**, il driver non
  può proteggere da un reset.

**Segnali che il problema è la schermata d'avvio e non le BAR:**

- `no usable boot screen`;
- `the boot screen (…) is not in this card's BAR1`.

Di solito vengono dal CSM acceso o dall'uscita primaria sbagliata.

**In `nvclean.history`** c'è una riga per ogni avvio:

- `ok`, `failed` o `skipped`, con l'ultima fase;
- `DIED` se l'avvio è morto durante la partenza: l'ultima fase scritta dice dove.

Se le BAR risultano tutte «yes» e il PC si resetta lo stesso, la causa **non** è lo spazio delle BAR: va guardata la
fase.

Sul B85 la riga «last restart» non aiuta: legge un registro dei chipset AMD (README righe 218-221).

**Con Linux della live, prima della prova (proposta per le istruzioni):**

- `lspci -vvv -s 01:00.0`;
- `cat /proc/iomem`;
- `dmesg | grep -i -E "pci 0000:01|BAR|MCFG|ECAM"`.

Questi comandi danno le grandezze vere, gli indirizzi, la finestra a 32 bit e l'area MCFG. Si vede anche se la
capability Resizable BAR c'è. Nel rapporto pubblico vanno solo numeri, niente identificativi del PC.

### 4.3 Cosa chiedere a chi sta al PC (BIOS MSI Click BIOS 4, schede serie 8)

I nomi sono quelli tipici delle MSI serie 8. Sul BIOS MEDION possono cambiare un po'.

| Voce | Dove si trova di solito | Cosa fare |
| --- | --- | --- |
| Above 4G Decoding / «Above 4G memory» | Settings > Advanced > PCI Subsystem Settings | probabilmente non c'è; se c'è, dire com'è e lasciarla com'è con Windows |
| PCI Latency Timer | stesso menu | non c'entra con le BAR delle schede PCIe; lasciare il valore di base |
| Initiate Graphic Adapter / Primary Display / Init Display First | Settings > Advanced > Integrated Graphics Configuration | **PEG** (scheda PCIe); IGD Multi-Monitor spento |
| CSM / modo d'avvio | Settings > Advanced > Windows OS Configuration > «Windows 8.1/10 WHQL Support» = Enabled, oppure Settings > Boot > «Boot mode select» = UEFI | **solo UEFI (CSM spento)**: serve il GOP della GTX, cioè la schermata d'avvio nella BAR1 |
| Secure Boot | Windows OS Configuration > Secure Boot | spento |
| Monitor | | sulla GTX, meglio DisplayPort; con HDMI usare `nvc_60hz=1` |

Se con CSM spento si vede l'immagine del BIOS e della chiavetta sul monitor della GTX, il GOP della VBIOS
90.16.25.00.4c funziona.

### 4.4 Aggiornamento del BIOS

- **Pagine ufficiali:** le pagine MSI e MEDION (`www.msi.com`, `us.msi.com`, `www.medion.com`) **non sono
  raggiungibili da qui**: il proxy le rifiuta con 403. Non ho letto le note ufficiali delle versioni.
- **Ricerca pubblica sul web:** ho trovato solo elenchi di terzi per il BIOS 10.5 e 10.7 della variante «CSM-B85M-E45»
  di MSI. Nessuna fonte dice che un BIOS per la B85M-E45 abbia «Above 4G Decoding». I BIOS «per il mining» di MSI con
  questa voce erano per le schede della serie 100, non per le B85. Una guida pubblica (ReBarUEFI, «Enabling hidden 4G
  decoding») spiega come accendere la voce nascosta modificando il BIOS dei PC Haswell. È rischioso, **non lo
  consiglio** e per la GTX 1660 non serve.
- **BIOS MEDION:** la scheda è MEDION (OEM), quindi un BIOS MSI da negozio non va montato. Se c'è un aggiornamento,
  deve venire da MEDION per questo modello. Il V10.9 del 2015 è probabilmente già l'ultimo o quasi.

## Per D

A48 ha fatto **solo** questa ricerca:

- non ha toccato `prova/gtx1660`;
- non ha toccato il firmware NVIDIA o la licenza;
- non ha toccato lo script «una sola partenza», la collezione con NVClean, il simulatore o il disco USB;
- nessuna run.

Cosa può servirti nelle istruzioni e nello script:

1. **Above 4G non serve** alla GTX 1660: le BAR sono circa 305 MiB, tutte sotto i 4 GB. Riga d'avvio normale con
   `npci=0x3000`, niente `anxpci64=1`, `anxrebar` e `nvc_bar1mb` non servono. Con HDMI `nvc_60hz=1`. Come prima prova
   prudente c'è `nvc_gsponly=1`.
2. **Nel BIOS:** CSM spento (solo UEFI), uscita primaria PEG, Secure Boot spento, monitor sulla GTX.
3. **Righe da far leggere:** quelle di § 4.2 in `boot-try.log`, `nvclean.state` e `nvclean.history`. Se le BAR sono
  tutte «yes» e il PC si resetta, la causa non è lo spazio delle BAR.
4. **Comandi Linux prima della prova:** `lspci -vvv -s 01:00.0`, `/proc/iomem` e `dmesg`, per confermare le grandezze
   e la finestra.
