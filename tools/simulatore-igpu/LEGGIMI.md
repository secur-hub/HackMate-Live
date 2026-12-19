# Simulatore: finta grafica Intel Coffee Lake con LSPCON (hml-igd)

Un dispositivo per QEMU che si presenta come la grafica integrata dei NUC8 (Iris Plus 655, `8086:3EA5`) e imita
la parte schermo: registri, tabella video del BIOS (VBT) nella OpRegion, canali AUX e GMBUS, un convertitore
LSPCON sull'uscita B (parte in modo LS, come lo lasciano alcuni BIOS) e un monitor HDMI finto. Il monitor mostra
l'immagine solo se il segnale è coerente: LSPCON in LS con sorgente HDMI, oppure LSPCON in PCON con sorgente
DisplayPort e collegamento addestrato. Altrimenti resta nero e scrive il motivo («NESSUN SEGNALE: ...»).
Niente 3D: i driver che lo usano lo trovano fermo.

- `hml-igd.c` il dispositivo; `applica.sh QEMU` lo aggiunge ai sorgenti di QEMU (provato con QEMU 11.1.4).
- Opzioni: `vbt=FILE` (per esempio il `vbt.bin` del rapporto della live di un NUC vero), `edid=FILE`,
  `lspcon=ls|pcon` (modo all'avvio, predefinito `ls`), `lspcon-vendor=0|1` (MegaChips o Parade),
  `monitor=B|C`, `xres`, `yres`, `debug=on` (scrive ogni transazione AUX), `lspcon-locked=on` (prova: il
  convertitore ignora il cambio di modo).
- `crea-sistema-prova.sh` e `prova-linux.sh`: la taratura con il driver i915 di Linux.

Taratura con Linux 7.3 (i915), 19 dicembre 2026: il driver legge la VBT dalla OpRegion («Port B ... LSPCON:1»),
trova il convertitore («LSPCON detected ... Vendor: Mega Chips»), lo legge in modo LS e lo porta in PCON, vede il
monitor sull'uscita (DP-1 collegato, 1920x1080) e accende l'immagine: sul monitor finto compare la console di Linux.
È il comportamento di Linux sui NUC8 veri.

Caso negativo (`lspcon-locked=on`): il driver di Linux non riesce a portare il convertitore in PCON («LSPCON mode
change to PCON failed», «Failed to probe lspcon») e l'uscita resta spenta, come su un PC vero con quel problema.
