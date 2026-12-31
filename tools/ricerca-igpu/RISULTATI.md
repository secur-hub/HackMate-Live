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

## Nel simulatore (prova-igpu-macos, prova 50563731249)

macOS 27.3 beta della copia, con i due driver Intel nella chiavetta e la finta Iris Plus 655 (tabella video vera del
NUC8, LSPCON in LS). I driver partono davvero:

- schermo (IGFB): «PlatformID found: 3ea50000» (nessun ig-platform-id: quello predefinito); «Boot pipe could not be
  found» (il firmware non aveva acceso l'uscita); «ME PCI ACPI device not found - PAVP services will be disabled»;
  poi «FB1: WriteAUX/ReadAUX Timeout for addr 600»: tratta l'uscita B come DisplayPort, ma il convertitore LSPCON è in
  modo LS e non risponde sul canale AUX. È il problema dell'HDMI dei NUC8.
- accelerazione (IGPU): anelli, pianificatore «Apple Firmware Scheduler», poi caricamento del firmware GuC e
  panic «[IGPU] Failed to wake the ME: reload=0, retries=50» (IGGuC.cpp:1698) dopo circa 3 minuti e mezzo.
  WhateverGreen evita proprio questo impostando `GraphicsSchedulerSelect = 5` (Host Preemptive): senza, anche sul NUC
  vero il driver cercherebbe il firmware dei Mac. chiavetta-intel.sh ora lo scrive nel driver.

Con `GraphicsSchedulerSelect = 5` (prova 50566842163): «[IGPU] Forced to use Host Preemptive Scheduler», nessun panic,
macOS acceso per tutti i 25 minuti con i due driver Intel caricati. L'uscita B resta spenta («nessun transcoder la
usa» per il monitor finto): il driver dello schermo la tratta come DisplayPort e con l'LSPCON in modo LS il canale AUX
non risponde (WriteAUX Timeout). Prossima prova: LSPCON in PCON.

LSPCON in PCON (prove 50571189079 e 50576049840, con la traccia): spariti gli errori AUX. Il driver dello schermo scrive
e rilegge il DPCD 0x600 (alimentazione) e legge 0x200 (numero di monitor): il convertitore risponde a tutto. Poi si
ferma: niente lettura dell'EDID, niente addestramento del collegamento, 39 scritture ai registri dello schermo in 15
minuti, uscita spenta. Il driver è pronto ma nessuno gli chiede di accendere uno schermo: nella macchina virtuale lo
schermo di sistema è quello del firmware (IONDRV sulla scheda VGA a parte) e lo stack grafico di Anathema usa solo
quello. Sul NUC vero la situazione è diversa: lo schermo del firmware è già acceso dalla grafica Intel stessa («boot
pipe») e il driver Apple lo prende in carico. Per imitarlo il simulatore deve partire con l'uscita già accesa come la
lascia il firmware, e dare al firmware della macchina virtuale quella stessa immagine.

Schermo del firmware (prove 50596923713, 50596930022, 50598677675): con «ramfb» o senza schermo il driver resta
fermo come prima e i programmi grafici di macOS vanno in crash a ripetizione. Con la grafica Intel accesa dal suo
driver UEFI (simulatore, `gop/`) come sul NUC: il caricatore usa quello schermo («framebuffer: 1920x1080 at
0x80000000»), il driver Apple trova la boot pipe (sparito «Boot pipe could not be found»), il monitor finto ha
l'immagine per tutti i 20 minuti e il WindowServer prova ad aprire i tre AppleIntelFramebuffer. L'apertura però scade:
«newUserClient waitQuietController failed: 0xe00002d6» e «FB: 0 of 3 opened». Qualcosa sotto il driver resta occupato.

Cosa restava occupato (prove 50603203901, 50608037025, 50612464647, con l'albero dei driver e la traccia dei motori):
il driver dello schermo parte in circa 10 s e attacca i tre AppleIntelFramebuffer; poi parte l'acceleratore
(IntelAccelerator) e non finisce mai: «busy timeout (240s): 'display'». La traccia mostra perché: l'acceleratore manda
lavoro al motore 3D (ELSP) e aspetta che finisca, svegliando e riaddormentando la GPU di continuo (circa 2700 letture
al secondo delle conferme di forcewake 0xD84 e 0xD88, per tutta la prova). Il simulatore fingeva solo lo schermo e il
lavoro non finiva mai: su un NUC vero il motore 3D c'è.

Con il motore 3D «vuoto» nel simulatore (prova 50615094271; provato prima con Linux, vedi simulatore-igpu/LEGGIMI.md):
«IntelAccelerator::start took 81953 ms», nessun «busy timeout», le attese finiscono dopo 2 minuti. Il WindowServer
apre i tre AppleIntelFramebuffer (IOFramebufferUserClient), il monitor compare (display0 sull'uscita), crea contesti
2D e superfici sull'acceleratore Intel (IGAccel2DContext, IGAccelSurface, IOAccelDisplayPipeUserClient2); sparito
«FB: 0 of 3 opened»; loginwindow avvia la schermata di accesso. Unico messaggio del driver: «[AGDC] AGDC not
registered. Unmanaged display» (normale senza AppleGraphicsDevicePolicy). Gli 82 s sono probabilmente la macchina
virtuale con una sola CPU (nello stesso momento il disco AHCI impiega 44 s). Le chiusure con NSAssertionHandler che
restano ci sono in tutte le prove, anche senza grafica Intel.

HDMI dei NUC8 (prove 50655807255, 50663529576, 50668704180). Il caricatore mette AAPL,ig-platform-id nelle
device-properties EFI, ma in macOS 27 non arrivano al dispositivo (le portava AppleACPIPlatform): la piattaforma si
sceglie cambiando la predefinita del driver (getPlatformID, «mov eax, 0x3ea50000»). Con l'uscita dichiarata HDMI il
driver CFL di Tahoe si ferma: «[Getonline_info] Should not reach here. System supports TypeC only» (non gestisce più
l'HDMI nativa). La strada è quella dei Mac: uscita DisplayPort e convertitore LSPCON in PCON (DisplayPort -> HDMI 2.0).
Il driver Apple non comanda il convertitore: lo fa HMLGraficaIntel (I2C sopra AUX, indirizzo 0x40, registro 0x40 = 1,
come i915 e WhateverGreen). Prova 50668704180, convertitore lasciato in LS e HDMI accesa dal firmware: «LSPCON
sull'uscita B: ora in PCON», poi il driver Apple riaccende l'uscita in DisplayPort, monitor con l'immagine e
WindowServer che disegna (98% di punti accesi, contenuto che cambia) fino alla fine.

Rete Intel (prova 50678615649, M27_NET=1, e1000e di QEMU con lo stesso AnathemaGbE delle I219): «link up, 1000
Mbit/s», indirizzo da DHCP, 242 domande DNS con risposta, 150 connessioni (443 e 80), nessun panic.

HD 530 di Skylake (simulatore modello=skl, 8086:1912; prove 50656803317 ... 50689747346). I driver di Tahoe non la
conoscono: HMLGraficaIntel le dà l'identità della HD 630 (5912) come WhateverGreen: proprietà device-id, copia dello
spazio PCI con cui si scelgono i driver (savedConfig) e letture dello spazio PCI intercettate (IntelAccelerator::probe
rilegge l'identità con extendedConfigRead32(2): «Failed to map Device ID: 0x19128086 to GPU SKU» senza), tutto nella
prova (probe), prima che IONDRVFramebuffer prenda il posto dello schermo («AAPL,iokit-ignore-ndrv»). Piattaforma
0x59120000 (HD 630 da fisso) e uscita B dichiarata HDMI: il driver KBL, a differenza di quello CFL, gestisce ancora
l'HDMI nativa. Prova 50689747346: «PlatformID found: 59120000», EDID letto dal GMBUS (piedino 5), l'uscita resta HDMI
e il driver la riprende con il suo piano; WindowServer disegna (contenuto che cambia).

## La UHD 620 dei NUC8 della serie BE (8086:3EA9, F28a, 28/12)

Nei driver di Tahoe 25G342 (contati nella prova, solo numeri) la 3EA9 non c'è: AppleIntelCFLGraphicsFramebuffer
riconosce 3E91 3E92 3E98 3E9B 3EA5 3EA6 9BC4 9BC5 9BC8, AppleIntelKBLGraphics anche le Kaby Lake e 87C0 9B41 9BCA
9BCC; nel programma dell'acceleratore e nel driver Metal ricostruito 3E9B e 3EA5 compaiono 4 volte ciascuna, 3EA9 e
3EA0 mai. Quindi HMLGraficaIntel presenta la 3EA9 come 3E9B (UHD 630 GT2 dei Mac mini 2018, 24 EU come la 3EA9; non
3EA5, che è una GT3 da 48 EU), con la piattaforma predefinita del driver (0x3EA50000) e l'LSPCON in PCON come per la
3EA5. Prove `prova-igpu-macos` con `modello=cfl-gt2` e la copia di d7a1104 (`51586887077`), 40 min:
- `52192661248`, `metal=si-iop`: «8086:3ea9 si presenta come 8086:3e9b», «PlatformID found: 3ea50000», LSPCON in PCON
  e immagine sull'HDMI; CompositorMetal; pipeline 56/0; 25.466 command buffer a 2.100 s, 0 errori; un solo
  WindowServer; nessun panic, nessun crash, nessun programma rifiutato.
- `52192686715`, `metal=live` (gli script della live): fix40 tolta; pipeline 56/0; 22.958 command buffer a 1.870 s,
  0 errori; un solo WindowServer; nessun panic.

## La UHD 630 dei PC fissi Coffee Lake (8086:3E92, 3E98, 3E91, F30, 29/12)

Nei driver di Tahoe 25G342 (contati nella prova, solo numeri) 3E92, 3E98 e 3E91 ci sono: nelle personality del driver
dello schermo CFL e dell'acceleratore, e 4 volte ciascuna nel programma dell'acceleratore e nel driver Metal ricostruito,
come 3E9B e 3EA5. Quindi nessuna identità finta: HMLGraficaIntel (voce `UHD630-fisso`) aggiunge solo «built-in» e
«AAPL,slot-name». Piattaforma da fisso 0x3E9B0007 (Dortania e WhateverGreen per la UHD 630 da fisso che accende lo
schermo), impostata con la patch a getPlatformID come per i NUC8: c'è nella tabella del driver CFL di Tahoe (cinque volte
l'identificativo; nella tabella, dopo 0x3E9B0006, «3e9b0007 03030300 00801302», tre uscite e i flag di WhateverGreen).
Scartata 0x3E910003 (senza uscite, per chi usa un'altra scheda per lo schermo); 0x3E920000 non è stata provata. Il driver CFL di Tahoe non accende le HDMI native: le prese solo HDMI non si dichiarano.
Prove `prova-igpu-macos` con `modello=cfl-desktop` (3E92 GT2, niente LSPCON, monitor DisplayPort sull'uscita B) e la
copia di d7a1104 (`51586887077`), 40 min:
- `52543474275`, `metal=si-iop` con l'adattatore inserito: «PlatformID found: 3e9b0007», immagine sulla DisplayPort,
  nessun panic; l'adattatore non arriva in WindowServer con questa versione di Anathema (serve `adattatore=driver`).
- `52561030674` (`si-iop`, adattatore dal driver) e `52561165238` (`live`): CompositorMetal, pipeline 10/0, ma
  WindowServer si ferma a 16 command buffer (0 errori): con l'EDID da monitor HDMI del simulatore (estensione CEA con
  YCbCr) il driver sceglie YCbCr 4:4:4 e lo rifiuta su DisplayPort («color mode = 0x100 is not RGB for DP»).
- Con l'EDID da monitor DisplayPort (solo RGB): `52576468624` (`si-iop`, adattatore dal driver): CompositorMetal,
  pipeline 56/0, 24.362 command buffer a 1.900 s, 0 errori; `52589770433` (`live`): fix40 tolta, pipeline 56/0, 23.111
  command buffer a 1.850 s, 0 errori. Un solo WindowServer, nessun panic, nessun programma caduto.

## Cosa non dice

Che il driver funzioni. Restano da provare su un NUC vero: l'identità della piattaforma (ig-platform-id) senza
OpenCore, l'uscita HDMI dei NUC8 (LSPCON), il WindowServer di Anathema, che oggi disegna senza scheda grafica, e il
caricamento delle librerie estratte dalla cache.
