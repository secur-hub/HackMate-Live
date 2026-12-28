# Appunti di C3 per il passo 3 (acceleratore, `initCail` = 0)

Tutto letto nei registri delle run già fatte (artifact `registri-amd-avvio` di `51584476643` e `51600320165`): nessuna
run nuova. «Visto» = sta nei registri; «dedotto» = ragionamento, da verificare.

## L'ipotesi «l'acceleratore parte prima che ci sia `ATY,bin_image`» è debole
1. **Visto, ordine degli accessi (`qemu.log`).** In tutte e due le run gli accessi MM_INDEX 0x5434, 0x540C, 0x5134,
   0x4004, 0x4010, 0x5564, 0x5428, 0x5430 vengono **dopo** le prime 400 letture della ROM fatte da macOS (8,9 s). Nella
   `51600320165` vengono dopo che il controller ha già letto `BIOS_SCRATCH_7`, PCIE 0x150FFF3, `CONFIG_MEMSIZE`,
   `MC_VM_FB_LOCATION` e `MC_SEQ_MISC0`, cioè a ROM finita di leggere. Non si sa ancora **chi** fa questi accessi (HWServices
   o acceleratore): se è l'acceleratore, a quel punto la proprietà c'era già.
2. **Visto, «DRIVER STATE TRACE»:** `setupCail: 1`, `initCail: 0`. A33 ha letto che `setupCAIL` **fallisce** senza
   `ATY,bin_image`. Se il segno si mette a lavoro riuscito, la proprietà c'era e il guasto è dopo, in `initCAIL`.
   Un indizio in questo senso: `createHWInterface` vale 0 mentre `setupCail`, che sta dentro, vale 1: i segni sembrano
   messi alla fine del passo, non all'ingresso (gli ingressi hanno nomi a parte, `..._entry`). Dedotto, non letto nel codice.
3. **Visto:** stesso esito con ROM vuota (`51584476643`, il parser del controller fallisce) e con ROM completa
   (`51600320165`). Quindi il contenuto delle tabelle di dati provate finora non cambia `initCail`.
4. **Visto:** nella serie degli stati `hwRegistersInitialized` è 0.

Che cosa **non** si sa: le run di A31 sono senza `io=0x7`, quindi nella seriale non ci sono né l'aggancio di
`AMDRadeonX4000HWLibs` (`LoadPlugIn=Load4000`) né l'ordine tra controller, HWServices e acceleratore. Altra ipotesi da
guardare: `initCAIL` chiede i servizi alla HWLibs quando questa non è ancora pubblicata.

## Che cosa serve per decidere
- A tavolino, una run di `prova-amd-kc` (`gruppi=nessuno`) con
  `funzioni=AMDRadeonX4000:setupCAIL,initCAIL,createHWInterface,initializeHWRegisters AMDRadeonX4000HWLibs:AmdCailServices AMDRadeonX4000HWServices:getMatchProperty,start`:
  dove si mette il segno `setupCail` (prima o dopo la lettura di `ATY,bin_image`), chi legge 0x540C/0x5134/0x4004, che
  cosa controlla `initCAIL`.
- Un avvio con `argomenti=io=0x7`: ordine di attach/probe/start.
- **Tutti e due i workflow vogliono `licenze_apple=AGREE`: gli agenti non possono metterlo, lo decide il proprietario.**

Prima di scrivere un kext che pubblica `ATY,bin_image` conviene sapere queste due cose: se la proprietà c'è già, il kext
non cambia niente.

## Se servisse comunque: come leggere la ROM da un kext nostro
`tools/ricerca-igpu/HMLGraficaIntel` (ramo `prossima-versione`) è il modello: `probe` con `IOProbeScore` alto, categoria
sua, `mapDeviceMemoryWithRegister`. Per Polaris i registri sono nel BAR5 (0x24) e la ROM si legge anche dallo spazio SMC
(`ixROM_INDEX` 0xC0600010, `ixROM_DATA` 0xC0600014 con la coppia `SMC_IND_INDEX_11`/`DATA_11`, byte 0x6B0/0x6B4, come
`vi_read_bios_from_rom` di amdgpu); `hml-amd` lo imita già.
