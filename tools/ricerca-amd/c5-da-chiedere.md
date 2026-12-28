# Che cosa serve sapere dal PC vero con Tahoe (per l'acceleratore, C5)

1. `ioreg -lw0`, dispositivo PCI 1002:67DF: `revision-id`, lunghezze e indirizzi di `IODeviceMemory` (BAR0, BAR2, BAR5, ROM: BAR0 da 256 MB o da 8 GB? sotto o sopra 4 GB?), presenza di `ATY,bin_image` (lunghezza e sha256), `ATY,CAIL_IRI` (solo se c'è), `iofb_no_regptr`; se esiste, il nodo di `IONDRVFramebuffer`.
2. Sotto lo stesso dispositivo: `LoadPlugIn` di `AMDRadeonX4000_AMDRadeonHWServicesPolaris` (Load4000 o Load4100?) e il kext HWLibs caricato; in `AMDRadeonX4000_AMDEllesmereGraphicsAccelerator`: `MetalPluginName`, `IOGLBundleName`, `cail_properties`, `IOAccelRevision`; argomenti d'avvio e versione di WhateverGreen (può cambiare LoadPlugIn).
