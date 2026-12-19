# Risultati della prova a tavolino (19 dicembre 2026)

Driver di Tahoe 26.7.3 (25G342) per Kaby Lake / Coffee Lake contro macOS 27.3 (kernel 26C60, sistema 26C62,
cache Rosetta x86_64) come lo usa Anathema v0.1.0-beta1. Flusso `prova-driver-intel`, prova 50546511855.

## Parte kernel (KDK)

| Driver | Simboli importati | Mancanti in macOS 27 |
| --- | --- | --- |
| AppleIntelCFLGraphicsFramebuffer (schermo, copre 0x3EA5) | 588 | 0 |
| AppleIntelKBLGraphics (accelerazione, copre 0x3EA5) | 1168 | 0 |

- Driver di base: IOGraphicsFamily 600, IOPCIFamily 2.9, IOACPIFamily 1.4, IOReportFamily 47 e
  AppleGraphicsDeviceControl 8.1.12 sono della stessa versione; IOAcceleratorFamily2 passa da 487.4.4 a 492 e
  IOSurface da 393.5.11 a 403.1.3.
- Le 31 classi madri dei due driver (IOFramebuffer, IOGraphicsAccelerator2, IOAccelSurface, IOAccelDevice2...) hanno
  in macOS 27 la stessa grandezza che in Tahoe; 66 tabelle dei metodi su 67 sono uguali (quella di OSMetaClassBase
  differisce di 8 byte nella misura, ma le classi che ne derivano sono identiche).

## Parte Metal (programmi)

| Programma di Tahoe | Simboli importati | Mancanti in macOS 27 |
| --- | --- | --- |
| AppleIntelKBLGraphicsMTLDriver (nella cache x86_64h di Tahoe) | 406 | 0 |
| libigdmd.dylib (AppleIntelKBLGraphicsMTLDriver.bundle) | 149 | 0 |
| libigc.dylib (compilatore degli shader, AppleIntelGraphicsShared.bundle) | 297 | 0 |
| libMTLIGCCompilerPlugin.dylib | 88 | 0 |
| libISAProfilerDyn.dylib | 134 | 0 |

Classi Objective-C esterne del driver Metal (62): nessun metodo tolto, tranne due casi.

- `_MTLRenderPipelineState` perde i 10 `set*GlobalConstantsBase:` / `set*GlobalConstantsSize:` e
  `_MTLComputePipelineState` perde `setGlobalConstantsBase:` / `setGlobalConstantsSize:`. Da verificare: se il
  driver Intel li chiama sulla classe madre, va aggiunto un piccolo adattatore.
- Le classi di MetalPerformanceShaders (MPSExternal...) non sono state lette in Tahoe. Servono alle reti neurali, non
  al disegno dello schermo.

Gli altri cambiamenti sono metodi aggiunti in macOS 27 (tensori, nuove capacità `supports...`), che la classe madre
fornisce già.

## Collegamento vero (kcbuild di Anathema)

`kc-con-intel.sh`: con lo strumento di Anathema v0.1.0-beta1 (tools/kcbuild.py) l'insieme dei driver del kernel di
macOS 27.3 (KDK 26C60) si costruisce con dentro AppleIntelCFLGraphicsFramebuffer e AppleIntelKBLGraphics di Tahoe:
71 driver, e i soli simboli non risolti sono i 3 di AppleMobileFileIntegrity che Anathema lascia aperti anche nella sua
costruzione normale. I due driver Intel non usano IOUserClient::copyClientEntitlement (il controllo dei permessi che
Anathema sostituisce negli altri driver grafici).

## Cosa non dice

Che il driver funzioni. Restano da provare su un NUC vero: l'identità della piattaforma (ig-platform-id) senza
OpenCore, l'uscita HDMI dei NUC8 (LSPCON), il WindowServer di Anathema, che oggi disegna senza scheda grafica, e il
caricamento delle librerie estratte dalla cache.
