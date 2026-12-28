# RX 570, acceleratore: i prossimi valori che il driver aspetta

Per C3. Fatto a tavolino, senza run nuove, dai rapporti di 52321847854, 52323413423 e 52324911302 (kext 25G342).
- **[K]** letto nel codice del kext; **[V]** visto in una prova; **[L]** letto in amdgpu (Linux v6.12: `vi.c`,
  `gmc_v8_0.c`, `gfx_v8_0.c`, `uvd_v6_0.c`, `vce_v3_0.c`, `sdma_v3_0.c`): dice come si comporta la scheda, NON che
  il kext faccia la stessa attesa.
- Numeri: registro (indirizzo in byte). «ok» = `hml-amd.c` a `acae47d` risponde già bene.

**Limite.** Il corpo di `_CAIL_ASICSetup`, `_Cail_Powerup`, `_Cail_WaitForMCIdle_Internal`, dell'avvio di UVD e di
`_tonga_perform_srbm_soft_reset` non è in nessun rapporto: l'ordine delle attese lì dentro non è noto, e l'elenco può
non essere completo. In fondo c'è il filtro per averlo dentro una run già prevista.

## Dove siamo
`AmdCailServices::initializeAdapter` [K]: `_CAILFixChipsetBugs`, `_CAILNoBiosInitializeAdapter`, **`_CAIL_ASICSetup`**,
`_CAILQueryASICInfo`, `_CAILQuerySystemInfo`. Ognuna, se fallisce, scrive «AMD Error» e initCAIL fallisce.
Visto in 52324911302 prima del fermo [V]: registri d'oro, zona alta della VRAM azzerata con MM_INDEX, lista
salva/ripristina della RLC, poi CG_VCLK_STATUS letto 20891 volte.

`_Cail_MCILWaitFor` [K] riceve registro, maschera e valore. Se il servizio del sistema risponde «scaduto», restituisce 1:
in alcune funzioni è un errore, in altre viene ignorato (sotto è scritto quale).

## A. Valori che una scheda sana dà sempre: si possono imitare
| Registro | Valore atteso | Chi lo aspetta | Se manca | Stato |
|---|---|---|---|---|
| SMC 0xC05000A0/A8/B0, CG_DCLK/VCLK/ECLK_STATUS | bit 0 = 1 | ASICSetup [V per VCLK], `vi_set_uvd_clock` [L] | «CAIL_ASICSetup() failed» [V] | ok (acae47d) |
| RLC_SAFE_MODE 0xEC05 (0x3B014) | dopo una scrittura con CMD (bit 0) = 1, CMD torna 0 | `gfx_v8_0_set_safe_mode` [L] | attesa fino allo scadere | **da fare**: oggi si rilegge 1 |
| RLC_GPM_STAT 0xEC40 (0x3B100) | bit 1 e 2 = 1 (alimentazione e orologio GFX), bit 0 = 0 | come sopra [L] | come sopra | **da fare**: oggi 0; proposta 0x6 |
| RLC_SERDES_CU_MASTER_BUSY 0xEC61 (0x3B184), NONCU 0xEC62 (0x3B188) | 0 | `gfx_v8_0_wait_for_rlc_serdes` [L] | attesa | ok finché nessuno li scrive |
| GRBM_STATUS 0x2004 (0x8010) | bit 31 = 0 | `_Cail_Ellesmere_WaitForIdleGui` [K] | la funzione fallisce | ok |
| GRBM_STATUS2 0x2002 (0x8008) | bit 28-30 = 0 | stessa funzione [K] | la funzione fallisce | ok |
| SRBM_STATUS 0x394 (0xE50) | MCB, MCC, MCD, VMC a 0 | `_Cail_Tonga_IsUVDIdle` lo legge [K]; `gmc_v8_0_wait_for_idle` [L]; probabile in WaitForMCIdle | attesa | ok |
| VM_INVALIDATE_RESPONSE 0x51F (0x147C) | bit chiesti in 0x51E | TLB di GART e VMM [L] | attesa a ogni cambio di tabella | ok |
| MC_SEQ_MISC0 0xA80 (0x2A00) | bit 7 = 1 | addestramento della memoria [L] | attesa | ok |
| MC_SEQ_TRAIN_WAKEUP_CNTL 0xA3A (0x28E8) | bit 30 e 31 = 1 | addestramento [L] | attesa | ok |
| CP_HQD_ACTIVE 0x3247 (0xC91C) | bit 0 = 0 | `_Cail_Ellesmere_MicroEngineControlMec` [K], due volte, solo se prima il bit era 1 | non è mortale: se scade, il driver azzera il registro da sé e prosegue | ok solo se resta 0: se il driver scrive 1 e poi chiede lo svuotamento (0x325D, 0xC974), deve tornare 0 |
| MC_SHARED_BLACKOUT_CNTL 0x82B (0x20AC), BIF_FB_EN 0x1524 (0x5490), PCIE_MC_RCV0 0xC0 (0x300) | si rileggono i valori scritti | `_Cail_Tonga_Disable/EnableFbMemAccess` [K] | - | ok (memoria semplice) |
| CRTC, 0x1B9C (0x6E70) più passo del CRTC, bit 0 | 0 se il CRTC è spento | `_Cail_Tonga_DisableFbMemAccess` [K]: se è acceso ferma le letture e fa un `WaitFor` | esito non controllato [K] | ok da spento |
| CRTC, 0x1BA8 (0x6EA0) più passo | deve **cambiare** fra due letture, 10 giri da 100 microsecondi | `_Cail_Tonga_IsDisplayBlockHang` [K], solo per i CRTC accesi | il display risulta bloccato | **da guardare** quando il controller accende il CRTC: basta un contatore |

Anche la zona alta della VRAM: il driver ci scrive con MM_INDEX_HI/MM_INDEX/MM_DATA oltre il BAR0 [V] e oggi si rilegge
0. Il commit «PER C3, da provare: ... VRAM oltre il BAR0» sul ramo prova/c5-rx570-acc la ricorda. Non è compilato né
provato, e non so se qualcuno la rilegge: è facoltativo.

## B. Stato di un microprocessore: si può fingere «avviato», ma poi servirebbero risposte vere
| Registro | Valore atteso | Chi lo aspetta | Se manca |
|---|---|---|---|
| UcodeLoadStatus nella RAM della SMC | bit del firmware chiesto | `_Cail_MCILWaitForFwLoadFinished` [K], attraverso il servizio PowerPlay: SDMA0 = 1, SDMA1 = 2, CP = 3-5, MEC = 6 (numeri di CAIL) | restituisce 1; `MicroEngineControlCp` e `Sdma` non controllano l'esito [K] |
| UVD_STATUS 0x3DAF (0xF6BC) | bit 1 = 1 (VCPU partita), poi azzerabile | `uvd_v6_0_start` [L]; `AMDUVDHWEngine::initHardwareCail` si ferma se CAIL restituisce un errore [K] | in amdgpu 10 tentativi da 1 s, poi errore [L] |
| VCE_STATUS 0x8001 (0x20004) | bit 1 = 1 (firmware caricato) | `_Cail_Ellesmere_VceInit` fa un `WaitFor` e fallisce se scade [K]; registro e bit presi da `vce_v3_0_firmware_loaded` [L] | `AMDVCEHWEngine::initHardwareCail` libera il firmware e fallisce [K] |
| tre attese di `_Cail_Tonga_VceSuspend` | registri non visibili nel rapporto; probabile VCE_LMI_STATUS 0x85A7 (0x2169C) | [K] per le attese, supposto il registro | la funzione fallisce [K] |

UcodeLoadStatus è già imitato in `hml-amd.c`: vale la maschera dell'ultimo messaggio LoadUcodes. Se il driver chiede i
firmware in più messaggi, i bit dei precedenti si perdono: conviene sommarli.
Fingere UVD_STATUS e VCE_STATUS ha senso solo per vedere il passo dopo, e va scritto nel rapporto della prova: non dice
niente sul PC vero. `_Cail_Ellesmere_UvdInit` invece non aspetta niente [K].

## C. Serve un motore vero: qui ci si ferma
- **CP, coda grafica e di calcolo**: il driver scrive comandi in memoria e aspetta che la scheda li esegua (amdgpu:
  SCRATCH_REG0 0xC040 (0x30100) da 0xCAFEDEAD a 0xDEADBEEF [L]); lettura CP_RB0_RPTR 0x21C0 (0x8700) che avanza.
- **SDMA0/1**: comando che scrive una parola in memoria [L]; SDMA0/1_GFX_RB_RPTR 0x3483/0x3683 (0xD20C/0xDA0C).
- **UVD, VCE, SAMU**: risposte ai comandi delle code; `AMDSPUHWEngine::setKernelMemoryCail` passa da CAIL [K].
- **Interruzioni e fence** scritti dalla scheda in memoria.
`AMDEllesmereHardware::allocateHWEngines` crea PM4, due SDMA, UVD, SAMU e VCE [K]. `powerUpHWEngines` si ferma al primo
che fallisce [K]: quindi un blocco video finto può nascondere lo stato degli altri.

## Ordine consigliato
1. In una volta sola: RLC_SAFE_MODE (CMD si azzera) e RLC_GPM_STAT = 0x6.
2. Se la prova arriva ai motori: contatore del CRTC; CP_HQD_ACTIVE dopo lo svuotamento fa solo perdere tempo.
3. UVD_STATUS e VCE_STATUS solo dopo, dietro un'opzione della scheda.

Attenzione al «DRIVER STATE TRACE»: in C3 52321215273 e in 52324911302 è identico (0xa0c5, initCail 0) anche se la
seconda è arrivata molto più avanti, dentro initCAIL [V]. Fanno fede le righe «AMD Error» e gli ultimi registri letti.

## Per completare l'elenco senza una run in più
Il ramo prova/c5-rx570-acc aggiunge a `prova-amd-avvio` l'input `funzioni`: stessa run, niente download in più.
Alla prossima run già prevista:
`AMDRadeonX4000HWLibs:chiama:_Cail_MCILWaitFor,flusso:_CAIL_ASICSetup,flusso:_Cail_Powerup,flusso:WaitForMCIdle,flusso:ellesmere_,flusso:tonga_perform_srbm,flusso:safe_mode,flusso:uvd_clock,flusso:CAILNoBiosInit`
