# C4: le patch di HacktinMac per la RX 580 confrontate con la nostra strada

Fonte: [macOS27-HacktinMac](https://github.com/minhnhan-tran/macOS27-HacktinMac), commit
`a9659189f3fd526b933ed2420c25eaf67d763acd` (15/12/2026), licenza MIT, Copyright (c) 2026 lythka, autore delle patch AMD
minhnhan-tran. Il suo PC: RX 580 1002:67DF, i5-10400, OpenCore, macOS **27.2.1** (26B131). La nostra base è **27.3**
(26C60) con Anathema: nessuno ha provato queste patch lì.

Come leggere: **visto** = in una nostra prova; **letto** = nel loro codice o nei loro README (le prove sono loro);
**supposto** = ragionamento. I test locali non usano file di Apple.

## Tabella

| Patch | Che cosa corregge (letto) | Serve con Anathema? | Da noi | OpenCore? |
| --- | --- | --- | --- | --- |
| `amd-metal-polaris`: cinque immagini dalla cache x86_64h (Bronze, AMDShared, libSC, libAMDIL902, libGCNASM) | senza, niente dispositivo Metal | sì | **già coperta**: `polaris-taglia.py`, stesso donatore 25G342; visti caricarsi (A32, run `51583468687`) | no |
| `amd-metal-polaris` r2, `managed_to_shared.py` | QuartzCore 27 non avvisa la scheda quando cambia i buffer «Managed»: sfarfallio del vetro, barre nere | sì, dipende da QuartzCore e dal driver, non dal caricatore (supposto) | **portata**: `polaris-correzioni.py metal` | no |
| `amd-metal-polaris` r4, `shared_heaps.py` | il driver rifiuta gli heap «Shared»: `mediaanalysisd` e chi usa MPSGraph si chiudono | sì, come sopra | **portata**: `polaris-correzioni.py metal` | no |
| `amd-metal-polaris` r3, dipendenza debole nel driver | porta `libmetal-framebuffer` in ogni programma che usa Metal | sì, lo stesso mezzo porta il nostro adattatore quando c'è la lista di fiducia | **portata l'idea con il nostro strumento**: `aggiungi-dylib.py`, `HML_ADATTATORE_NEL_DRIVER=1` | no |
| `metal-framebuffer` r18 e `native-metal-framebuffer` | gli shader che leggono lo schermo già disegnato danno vuoto: icone, menu del Dock, Centro di Controllo, widget | sì, ma solo quando Metal disegna | **non coperta, non portata**: vedi sotto | no; `native` usa il loro caricatore `m27`, che Anathema non ha |
| `amd-media-gl`: VADriver, VADriver2, GLDriver, SCLib | video e OpenGL | sì | **già coperta** (A32) | no |
| `amd-media-gl` r2, `edit_vce_irq.py` | la prima codifica video dopo l'accensione si ferma circa 3 minuti (3 avvii su 3) | sì, è nel kext AMDSupport di Tahoe che usiamo anche noi | **portata** sul kext del KDK prima di `kcbuild`: `polaris-correzioni.py vce`, `HML_AMD_VCE=1` | no |
| `amd-media-gl` r3, OpenCL | calcolo OpenCL sulla scheda | non per arrivare alla scrivania | non portata: sostituisce un programma di sistema (CVMServer) e vuole altri file di Tahoe | no |
| `opencore-macpro71` | SMBIOS, SSDT, VirtualSMC, `ResizeAppleGpuBars=0` | no | non serve: il Resizable BAR del PC è spento nel BIOS (rapporto) | **sì** |

**Differenza di fondo (letto):** la loro collezione System porta le famiglie di Tahoe (IOPCIFamily, ACPI, IOGraphics); la
nostra usa IOPCIFamily di 27 e `AnathemaACPIPlatform`. Il loro successo prova che driver Metal, OpenGL e video di Tahoe
vanno bene con macOS 27 su una 67DF. **Non** prova che i kext AMD accendano la scheda con le famiglie di 27: è il lavoro
di C3 e C5, e nessuna di queste patch lo sostituisce.

## Che cosa c'è sul ramo

- `polaris-correzioni.py metal FILE`: tre sostituzioni (22, 22 e 21 byte) nel codice di `AMDMTLBronzeDriver`. Lo lancia
  `polaris-pezzi.sh` prima della firma; `HML_POLARIS_CORREZIONI=no` lo salta.
- `polaris-correzioni.py vce CARTELLA`: due byte in `AMDSupport`. `kc-con-amd.sh` lo lancia con `HML_AMD_VCE=1` (spento se non
  chiesto).
- Ogni sequenza deve esserci una volta sola in `__text`; altrimenti errore e file com'era. `--prova` controlla senza scrivere.
- `polaris-pezzi.sh` con `HML_ADATTATORE_NEL_DRIVER=1` mette l'adattatore fra le librerie del driver e **toglie**
  `DYLD_INSERT_LIBRARIES` dal programma di prova. Era il punto lasciato aperto da A32.
- `prova-polaris-utente.yml`: `pezzi` accetta anche `si-driver` e `si-originali`.
- `LICENZA-HacktinMac.txt`: testo MIT intero. `tests/test_polaris_correzioni.py`: 10 test su Mach-O finti.

**Visto nei file veri (run `52324745440`, 28/12):** le tre sequenze Metal ci sono, una volta sola, nel nostro taglio del driver
(`0x11f1ac`, `0x11f222`, `0x11e406`), con gli stessi byte di HacktinMac: la riserva di `heap` non è servita. **Non ancora
visto:** la sequenza `vce` nel kext del KDK (prova 1).

## Perché `metal-framebuffer` non è portata

Sono circa 1.000 righe in C++ e Objective-C++ che riscrivono gli shader mentre girano. Si compilano solo con l'SDK di
macOS (il nostro adattatore si fa su Linux senza), qui non si possono né compilare né provare, e su 27.3 non le ha provate
nessuno. Con quattro campioni per punto sbagliano ancora 30 casi su 360 (letto). Conviene riprenderla **quando Metal
disegna** e si vedono icone o menu vuoti:
1. compilarla su un runner macOS dal commit fissato, con la variante `FB_SYSTEM` (non solleva eccezioni, si spegne da sola);
2. farla caricare dal nostro `HMLMetalAdattatore`, se il file c'è: nel driver Bronze lo spazio per i comandi è poco e
   conviene una sola dipendenza debole;
3. controllare che in 27.3 ci sia `GPUCompiler.framework/Versions/32023/Libraries/libLLVM.dylib`, che le serve.

## X4000HWLibs o X4100HWLibs per la 67DF: **X4000HWLibs**

- **Visto** (A7, `amd-loadplugin.py`, run `51236155131` e `51238225171`): `LoadPlugIn` viene da una tabella solo per le schede
  dei Mac (67EF/106B:00C2 -> `Load4100`; 67DF/106B:00C0 -> `Load4400`/`Load4700`). Le altre prendono `Load4000`. La scheda è
  1043:0519, quindi `Load4000`.
- **Visto** (A33): i firmware SMU, MC, CP, UVD e VCE di Polaris 10 sono dentro X4000HWLibs.
- **Letto**: HacktinMac nomina X4100HWLibs solo in una nota sul calcolo dei watt (`_PhwPolaris10_GetCurrentPower`), senza
  registri né `ioreg`. La sua configurazione non cambia le proprietà della scheda. Ogni HWLibs nomina quasi tutti i chip:
  probabilmente ha aperto quella copia per leggere la funzione (**supposto**).
- Si tiene `HML_HWLIBS=AMDRadeonX4000HWLibs`. Conferma definitiva solo sul PC: `ioreg -l | grep LoadPlugIn`.

## Prove

1. **`prova-amd-kc`, coperta dal consenso del 28/12.** Portare sul proprio ramo `polaris-correzioni.py`,
   `LICENZA-HacktinMac.txt` e `kc-con-amd.sh`; nel workflow, `env` del lavoro, aggiungere `HML_AMD_VCE: "1"`; `gruppi=ridotti`.
   Atteso: `correzioni AMDSupport: vce AtiFbInterrupt::enable(void*): corretta a 0x...` e lo stesso esito di prima per i
   gruppi. Se dice `NON fatte`, `kc-con-amd.sh` esce con 2 e il gruppo risulta `kcbuild FERMO`: togliere la variabile.
2. **`prova-polaris-utente` senza scheda: RIUSCITA**, run `52324745440` (`copia_da=50842167900`, `pezzi=si-driver`,
   `gruppo=polaris10`, 18 min; consenso del proprietario del 28/12 per questo workflow su questo ramo). Correzioni applicate;
   per l'adattatore mancava posto (24 byte liberi, ne servono 64) e `--libera-sezioni` ne ha fatto (104). In macOS 27.3 il
   driver corretto si carica (36 classi). Senza `DYLD_INSERT_LIBRARIES`, nel passo `metal` i 12 metodi sono 0 prima del driver;
   caricato il driver l'adattatore ne aggiunge 10 + 2. Nessun panic. Metal resta a 0 dispositivi: non c'è una scheda.
3. **La stessa con la scheda finta di C3, quando l'acceleratore si pubblica** (si lancia solo al via): `modo=avvio`,
   `copia_da=51586887077` (Anathema d7a1104, lista di fiducia), `pezzi=si-driver`, `gruppo=polaris10-fb`, `scheda=570-hdmi`,
   `rif_a31=` commit intero di `prova/c3-rx570`, `argomenti=io=0x7`, `minuti=25`. Attese: `MetalPluginName` nel registro,
   poi `HMLMetal[WindowServer]` con `metodi aggiunti` e il dispositivo Metal nel programma di prova. Il motore di Anathema,
   `chiavetta-amd.sh` e `collezione-anathema.py` sono copie identiche di quelli di C3.
4. L'effetto delle correzioni si vede solo con una scheda che disegna: sul PC vero.

## Appunti per C3 (niente toccato nei suoi file)

- In `chiavetta-amd.sh`, subito dopo la riga di `amd-entitlement.py`:
  `if [ "${HML_AMD_VCE:-0}" = 1 ]; then python3 -I /ricerca-amd/polaris-correzioni.py vce "$W/amd" || exit 4; fi`
  e `-e HML_AMD_VCE=1` nel `docker run` di `prova-amd-avvio.yml`. Serve per il video, **non** per accendere la scheda: non
  mescolarla con le prove dell'acceleratore finché quello non parte.
- Non cambiare HWLibs per la nota di HacktinMac sui watt.

## Appunti per C5

- In tutto il loro repository l'unico kext AMD modificato è `AMDSupport` (correzione `vce`). `AMDRadeonX4000`,
  `X4000HWServices` e `X4000HWLibs` restano quelli di Tahoe: con le famiglie di Tahoe prendono la RX 580 così come sono (letto). Se `initCail` fallisce da noi, i sospetti sono la scheda finta e le
  famiglie di 27, prima dei kext (supposto).
- La correzione `vce` tocca solo `AMDSupport`.

## Altre cose trovate

- **HEVC:** sulla loro RX 580 va in hardware (1080p, H.264/HEVC: decodifica 663/417 fps, codifica 123/154 fps; letto).
  Corregge il «niente HEVC in hardware su Polaris» di A32, dedotto dalla chiave `IOGVAHEVCDecode` che manca.
- **I 12 metodi tolti da Metal:** HacktinMac non ne parla in nessun file e la sua scrivania funziona. Forse su Polaris non
  vengono chiamati nell'uso normale (supposto). L'adattatore resta: aggiunge solo quello che manca.
- **A17 (`prepare_layers_roi`):** la loro `golden-gate-windowserver-filter` descrive lo stesso blocco. Rimedio: dopo
  `CARenderUpdateAddedAllContexts`, per il solo disegno software di SkyLight, chiamare
  `CARenderUpdateClipBackdropInvalidations(update, NULL)`. Non cambia il codice di QuartzCore. I profili sono per 26A428 e
  26B131, non per 27.3. Può interessare anche alla parte Intel.
- **cache-dylib:** noi usiamo r9, loro r11. r10 corregge i numeri di sezione nella tabella dei simboli: riguarda gli
  strumenti di analisi, non il caricamento (dlopen visto riuscire con r9). r11 aggiunge `--weak-dylib`, che da noi fa
  `aggiungi-dylib.py`. Non serve aggiornare.
