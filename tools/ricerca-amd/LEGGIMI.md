# Ricerca: grafica AMD di Tahoe su macOS 27 (Anathema), collegamento statico

macOS 27 non ha driver grafici AMD. Questa è una **prova a tavolino**, come quella Intel di `tools/ricerca-igpu/`: i kext
grafici AMD di Tahoe 26.7.3 (25G342) si collegano nella collezione dei driver del kernel di macOS 27.3 (KDK 26C60) come
la costruisce Anathema v0.1.0-beta1 (`tools/kcbuild.py`, rev `9a5310c`)? Nessun avvio di macOS, nessuna scheda AMD.
Nessun file di Apple finisce nel repository o negli artifact: si scrive solo testo (nomi, bundle id, versioni, numeri
PCI, nomi di simboli).

- `amd-analisi.py elenco EXT_AMD KDK_TAHOE KDK_27 CARTELLA`: elenco dei kext AMD (plug-in compresi), quali prendono le
  famiglie comuni (per numero PCI: GCN vecchie, Polaris, Vega, Navi 1x, Navi 2x), librerie chieste e se macOS 27 le ha,
  simboli importati che macOS 27 non definisce (con chi li fornisce in Tahoe), uso di
  `IOUserClient::copyClientEntitlement`, conflitti (bundle id già in 27, classi definite due volte). Scrive anche
  `gruppi.txt`: un gruppo di prova per famiglia, più `tutti`.
- `kc-con-amd.sh ANATHEMA KDK_27 EXT_AMD CARTELLA BUNDLE_ID...`: come `kc-con-intel.sh`, costruisce la collezione con il
  gruppo di kext AMD e dice se restano simboli aperti. La collezione si cancella subito.
- `kcbuild-tutti.py`: lancia `kcbuild.py` di Anathema senza toccarlo, con l'elenco `UNRESOLVED` intero (kcbuild ne stampa
  40) e, solo se chiesto (`HML_PLIST_RISERVA`), più spazio per l'elenco dei kext.
- `amd-analisi.py kc KCBUILD.LOG CARTELLA`: dal registro di kcbuild, i simboli aperti dei soli kext AMD.

- `amd-hwlibs.py EXT_AMD CARTELLA`: personalità dei kext AMD, nomi in codice dei chip nelle HWLibs (solo conteggi: non
  distinguono, ogni HWLibs nomina quasi tutti i chip); scrive `gruppi-ridotti.txt`, un gruppo per chip con la sola HWLibs
  che l'HWServices sceglie per una scheda da PC.
- `amd-loadplugin.py EXT_AMD`: chi pubblica `LoadPlugIn` (la chiave con cui ogni HWLibs si aggancia) e su che cosa
  decide: tabelle per le sole schede dei Mac, altrimenti `Load4000`/`Load5000`/`Load6000` (serve capstone).
- `amd-entitlement.py CARTELLA`: negli acceleratori AMD (in una copia) l'import `IOUserClient::copyClientEntitlement`
  diventa `OSBoolean::withBoolean`, come fa `gen_kext_overrides.py` di Anathema per gli altri driver grafici.
  `kc-con-amd.sh` lo applica con `HML_AMD_ENTITLEMENT=1`; con `HML_HWLIBS="..."` tiene solo quelle HWLibs.
- `chiavetta-amd.sh`: come `tools/ricerca-igpu/chiavetta-intel.sh`, rifà la chiavetta di una copia personale con un
  gruppo di kext AMD nella collezione (`HML_AMD_RADICI`, `HML_HWLIBS`, `HML_AMD_ENTITLEMENT`). Lo usa
  `.github/workflows/prova-amd-avvio.yml`: avvio in QEMU **senza scheda AMD** (schermo VGA), per vedere se il
  caricatore accetta la collezione e se macOS arriva a WindowServer come senza i kext AMD. Rapporto solo testo.

- `amd-funzioni.py EXT_AMD KEXT FILTRO...`: le funzioni di un kext scelte per nome del simbolo (`AmdGpuWrangler`), per
  stringa usata (`usa:LoadController`) o per funzione chiamata (`chiama:createBiosParser`): funzioni chiamate (con
  l'indirizzo letto nello spazio PCI quando è un numero fisso), spostamenti delle chiamate virtuali, nomi di proprietà
  usati, numeri confrontati. Solo nomi e numeri (serve capstone). In `prova-amd-kc` con l'input `funzioni`
  (`KEXT:FILTRO,FILTRO ...`).
- Con `scheda=73bf` / `73bf-rom`, `prova-amd-avvio` mette in QEMU la finta Navi 21 di `tools/simulatore-amd/` (`hml-amd.c`,
  1002:73BF, solo identità, BAR e registri contati; `crea-rom.py`: ROM minima scritta da zero, solo intestazioni ATOM).

Il flusso `.github/workflows/prova-amd-kc.yml` fa tutto su GitHub (input `gruppi`: famiglie, ridotti, entrambi;
`entitlement`); scarica da Apple solo con `licenze_apple=AGREE`.
`fonte=installer` prende i kext dalla parte `system` dell'installer di Tahoe (come `metal-pezzi.sh`) e li confronta
con quelli del KDK. Nell'installer i kext
AMD non hanno eseguibile: la fonte giusta è il KDK. Risultati e proposta in `STATO-DEI-LAVORI.md` (§ 3.3b, § 5 punto 6).

## Spazio utente di Polaris (A32, `polaris-utente/`)
- `polaris-utente/polaris-inventario.py`: come `tools/ricerca-igpu/inventario-intel.py` (che riusa), per i pezzi AMD di
  Tahoe: dove stanno (disco o solo cache x86_64h), quanto pesano, dipendenze e simboli in macOS 27, chiavi dei kext che li
  scelgono e i metodi Objective-C che il driver Metal chiama e che macOS 27 ha tolto (controllo: il driver Metal Intel).
- `polaris-utente/polaris-pezzi.sh` (con `polaris-taglia.py`): come `gl-pezzi.sh`/`metal-pezzi.sh`, prepara
  `AMDShared`, `AMDMTLBronzeDriver`, `AMDRadeonX4000GLDriver`, `AMDRadeonVADriver` e `AMDRadeonVADriver2` per il disco di
  macOS 27 (taglio con hao, sottotipo 8 -> 3, firma ad hoc con m27aot), più `HMLMetalAdattatore` e il programma di prova
  `HMLProvaPolaris` (dlopen dei pezzi, IOKit, Metal, CGL, VideoToolbox). Solo nei passi del workflow, mai pubblicati.
- Workflow `.github/workflows/prova-polaris-utente.yml`: `modo=inventario` (a tavolino) o `modo=avvio` (pezzi nel disco,
  collezione `polaris10`, QEMU; `scheda=67df-rom` usa la finta Polaris di A31 dal ramo `prova/a31`).
