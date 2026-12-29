/*
 * hml-amd: finta scheda grafica AMD Navi 21 (1002:73BF, Radeon RX 6800 XT) per QEMU. Solo identità PCI, BAR e pochi
 * registri: nessuna grafica, nessun firmware AMD. Serve a vedere fin dove arrivano i driver AMD di Apple in macOS 27
 * (match, start, cosa leggono) senza una scheda vera.
 *
 * Cosa imita:
 *   - spazio PCI di una RX 6800 XT da PC (sottosistema Sapphire 1DA2:E438, revisione C1), PCI Express se sta dietro una
 *     porta PCIe, risparmio energetico e MSI agli stessi indirizzi della scheda vera (0x50, 0x64, 0xA0);
 *   - BAR0 «VRAM» (memoria vera, 256 MB come una scheda senza Resizable BAR), BAR2 doorbell (2 MB), BAR4 porte I/O (256
 *     byte), BAR5 registri (1 MB, come Navi 21); la ROM con vbios=FILE (almeno 256 KB, vedi sotto);
 *   - registri: un registro vale l'ultimo valore scritto (0 all'inizio), tranne quelli elencati in reg_fixed() e
 *     reg_special(), ognuno con il motivo. Accesso indiretto ai registri e alla VRAM con MM_INDEX/MM_INDEX_HI/MM_DATA,
 *     ai registri SMN con PCIE_INDEX/PCIE_DATA e PCIE_INDEX2/PCIE_DATA2, alla ROM con ROM_INDEX/ROM_DATA (SMUIO), come
 *     fa amdgpu di Linux;
 *   - la ROM d'espansione (BAR6) la gestisce hml-amd stesso (vbios=FILE), per contare e scrivere le letture;
 *   - SMU 11 (MP1): ogni messaggio ha subito risposta «OK» (1) e alcuni hanno il valore che un driver si aspetta.
 *
 * Registro (sullo standard error di QEMU, righe «hml-amd: ...», poche):
 *   - le prime `righe` letture e scritture una per una (predefinito 3000), poi solo il primo accesso a ogni registro
 *     nuovo (altre 3000 al massimo);
 *   - ogni 30 s (se c'è stato lavoro) un riepilogo: accessi nel periodo, registri più letti e più scritti, ultimi accessi;
 *   - i messaggi alla SMU, le scritture nello spazio PCI (BAR, comando, MSI), le scritture nei doorbell;
 *   - all'uscita di QEMU il riepilogo totale.
 *
 * Offset dei registri: quelli di amdgpu di Linux per Sienna Cichlid (Navi 21), header *_offset.h e *_ip_offset.h
 * (NBIO 2.3, MP0/MP1 11.0, SMUIO 11.0, GC 10.3). Licenza: GPL-2.0-or-later, come QEMU.
 *
 * Modello Polaris (modello=polaris, rx580 o rx570; A31, 24/12). Il modello predefinito resta la Navi 21 (modello=navi21),
 * con lo stesso comportamento di prima. Polaris 10/20 (GFX8, «VI» in amdgpu):
 *   - 1002:67DF, revisione E7 (RX 580) o EF (RX 570), sottosistema d'esempio Sapphire (1DA2:E366 per la 580, 1DA2:E343
 *     per la 570: valori plausibili, da sostituire con quelli della scheda vera, lspci -nn -v);
 *   - BAR0 VRAM (predefinito 256 MB, come senza Above 4G / Resizable BAR; vram-mb=8192 con bar64=on per la scheda
 *     intera), BAR2 doorbell 2 MB, BAR4 porte I/O, BAR5 registri 256 KB, ROM con vbios=FILE; PCI Express a 0x58;
 *   - registri (offset di bif_5_0_d.h, smu_7_1_3_d.h, gmc_8_1_d.h, gfx_8_0_d.h, oss_3_0_d.h, dce_11_2_d.h di amdgpu):
 *     CONFIG_MEMSIZE (VRAM in MB, scheda «già avviata»), PCIE_EFUSE4 (revisione interna), BIOS_SCRATCH_7 con
 *     ASIC_INIT_COMPLETE, controller di memoria con GDDR5 e addestramento finito (MC_SEQ_MISC0, MC_SEQ_SUP_CNTL,
 *     MC_SEQ_TRAIN_WAKEUP_CNTL, MC_ARB_RAMCFG, MC_SHARED_CHMAP, MC_VM_FB_LOCATION), stati di GRBM/SRBM/CP fermi, SDMA
 *     fermo, VM_INVALIDATE_RESPONSE che risponde subito, HPD dei connettori (monitor=MASCHERA: DC_HPD_INT_STATUS e
 *     DC_GPIO_HPD_Y), DENTIST_DISPCLK_CNTL con i cambi di frequenza sempre finiti;
 *   - SMC (SMU 7): spazio indiretto con SMC_IND_INDEX_n/SMC_IND_DATA_n (n = 0-7 e 11, incremento automatico da
 *     SMC_IND_ACCESS_CNTL), SMC già partito come dopo il VBIOS (smu7_is_smc_ram_running: ck_disable 0 e SMC_PC_C >=
 *     0x20100, qui 0x20600, dentro la finestra 0x20500-0x206FF di AMD9500Controller::statusSMURunning;
 *     RCU_UC_EVENTS, SMU_STATUS, SMU_FIRMWARE, FIRMWARE_FLAGS), intestazione del firmware finta a 0x20000
 *     (SMU74_Firmware_Header: solo indirizzi delle tabelle, nessun codice), messaggi con SMC_MESSAGE_0/SMC_RESP_0/
 *     SMC_MSG_ARG_0 che rispondono «OK» (1); LoadUcodes scrive in UcodeLoadStatus i firmware chiesti come «caricati»;
 *     la ROM anche con ixROM_INDEX/ixROM_DATA dello spazio SMC (vi_read_bios_from_rom);
 *   - linee DDC dei connettori (DC_GPIO_DDC1-6: MASK, A, EN, Y): il controller di Apple, dopo l'HPD, legge il monitor
 *     muovendo i pin (I2C «a mano»; nella run 51600320165 trovava Y sempre a 0, cioè linea bloccata, e rinunciava).
 *     Qui le linee stanno alte quando nessuno le tira giù e, per i connettori in `monitor`, dietro c'è un monitor
 *     finto (indirizzo 0x50) con un EDID scritto da noi: 1920x1080 a 60 Hz, HDMI. Il motore I2C (DC_I2C_*: il driver
 *     lo usa dopo il cambio di modo, run 52345316394) fa le stesse letture sulle stesse linee. Il canale
 *     AUX (DP_AUX*) non è simulato: ha solo il nome nel registro, così si vede se serve;
 *   - rom-privata=on: per una ROM vera data da fuori con vbios=FILE. Nel registro restano i conteggi e i nomi dei
 *     registri, mai i valori letti dalla ROM né quelli che il driver ne ricava e copia nella RAM della SMC o in VRAM;
 *   - nessun firmware AMD, nessun byte di un VBIOS vero. Nel registro lo spazio SMC è «C».
 */
#include "qemu/osdep.h"
#include "qemu/units.h"
#include "qemu/module.h"
#include "qemu/timer.h"
#include "qapi/error.h"
#include "hw/pci/pci_device.h"
#include "hw/pci/pcie.h"
#include "hw/pci/msi.h"
#include "hw/core/qdev-properties.h"
#include "hw/i2c/i2c.h"
#include "hw/i2c/bitbang_i2c.h"
#include "migration/vmstate.h"
#include "system/system.h"
#include <sys/mman.h>

#define TYPE_HML_AMD "hml-amd"
OBJECT_DECLARE_SIMPLE_TYPE(HmlAmd, HML_AMD)

#define TYPE_HML_AMD_MONITOR "hml-amd-monitor"
OBJECT_DECLARE_SIMPLE_TYPE(HmlAmdMonitor, HML_AMD_MONITOR)

#define DOORBELL_SIZE (2 * MiB)
#define IO_SIZE       256
#define NLAST         24

/* --- registri (offset in byte nel BAR5) ------------------------------------------------------------------------ */
#define MM_INDEX        0x0000      /* mmMM_INDEX: bit 31 = VRAM, altrimenti registro (offset in byte) */
#define MM_DATA         0x0004
#define MM_INDEX_HI     0x0018
#define PCIE_INDEX      0x0030      /* NBIO 2.3 mmPCIE_INDEX (0x0c): indirizzo SMN (il controller di Apple usa questa) */
#define PCIE_DATA       0x0034
#define PCIE_INDEX2     0x0038      /* NBIO 2.3 mmPCIE_INDEX2 (0x0e): indirizzo SMN (amdgpu usa questa) */
#define PCIE_DATA2      0x003C
#define RCC_STRAP0      0x34BC      /* mmRCC_DEV0_EPF0_STRAP0 (NBIO seg2 0xD20 + 0x0F): bit 28-31 = revisione */
#define RCC_MEMSIZE     0x378C      /* mmRCC_DEV0_EPF0_RCC_CONFIG_MEMSIZE (0xD20 + 0xC3): VRAM in MB, != 0 = «già avviata» */
#define HDP_FLUSH_REQ   0x3888      /* mmBIF_BX_PF_GPU_HDP_FLUSH_REQ (0xD20 + 0x106) */
#define HDP_FLUSH_DONE  0x388C      /* ... _DONE: risponde con i bit chiesti */
#define GRBM_STATUS     0x8010      /* GC 10.3 mmGRBM_STATUS (0x1260 + 0xDA4): 0 = fermo */
/* PSP (MP0 11.0, base 0x16000): C2PMSG_n è il registro 0x40 + n, cioè il byte 0x58000 + 4 * (0x40 + n). Sono i numeri
 * che usa la X6000HWLibs (amd-funzioni.py, A14: psp_bootloader_*_11_0 leggono 0x91, 0x7a, 0xa4 e scrivono 0x63, 0x64;
 * psp_ring_create_11_0 scrive 0x80, 0x85-0x87) e amdgpu (mmMP0_SMN_C2PMSG_32 = 0x60). Fino ad A8 qui c'erano
 * 0x5810C/0x58180/0x581C4, sbagliati di 0x80 byte: il driver non vedeva mai la PSP pronta. */
#define MP0_C2PMSG_35   0x5818C     /* PSP: bit 31 = bootloader pronto (0x63) */
#define MP0_C2PMSG_36   0x58190     /* PSP: indirizzo del firmware da caricare (0x64) */
#define MP0_C2PMSG_64   0x58200     /* PSP: comandi dell'anello, bit 31 = risposta pronta (0x80) */
#define MP0_C2PMSG_67   0x5820C     /* PSP: puntatore di scrittura dell'anello (0x83) */
#define MP0_C2PMSG_69   0x58214     /* PSP: indirizzo dell'anello, bassa (0x85) */
#define MP0_C2PMSG_70   0x58218     /* PSP: indirizzo dell'anello, alta (0x86) */
#define MP0_C2PMSG_71   0x5821C     /* PSP: grandezza dell'anello (0x87) */
#define MP0_C2PMSG_81   0x58244     /* PSP: != 0 = sistema operativo sicuro (sOS) già in funzione (0x91) */
#define MP1_C2PMSG_66   0x58A08     /* SMU 11: messaggio */
#define MP1_C2PMSG_82   0x58A48     /* SMU 11: argomento e valore di ritorno */
#define MP1_C2PMSG_90   0x58A68     /* SMU 11: risposta (1 = OK) */
#define ROM_INDEX       0x5A2C8     /* SMUIO 11 mmROM_INDEX (0x16800 + 0xB2) */
#define ROM_DATA        0x5A2CC
#define SMN_MP1_FW_FLAGS 0x3010024  /* SMN: bit 0 = interruzioni della SMU attive (firmware partito) */

/* --- Polaris (VI): offset in byte nel BAR5 = numero del registro di amdgpu × 4 ------------------------------- */
#define P_(r)               ((r) * 4)
#define P_SMC_IND_INDEX_0   P_(0x80)    /* smu_7_1_3_d.h: coppie INDEX/DATA 0-7 a 0x80-0x8F */
#define P_SMC_IND_INDEX_11  P_(0x1AC)
#define P_SMC_IND_DATA_11   P_(0x1AD)
#define P_SMC_ACCESS_CNTL   P_(0x92)    /* bit n = incremento automatico della coppia n */
#define P_SMC_MESSAGE_0     P_(0x94)
#define P_SMC_RESP_0        P_(0x95)
#define P_SMC_MSG_ARG_0     P_(0xA4)
#define P_DPREFCLK_CNTL     P_(0x118)   /* dce_11_2_d.h */
#define P_DENTIST_DISPCLK   P_(0x124)   /* bit 19 DISPCLK_CHG_DONE, bit 20 DPREFCLK_CHG_DONE */
#define P_DC_GPIO_HPD_Y     P_(0x488F)  /* stato dei pin HPD: HPD1 bit 0, HPD2 bit 8, HPD3 16, HPD4 24, HPD5 26, HPD6 28 */
#define P_DC_GPIO_DDC1_MASK P_(0x4868)  /* DDC n (0-5): MASK, A, EN, Y a 0x4868 + 4n; SCL bit 0, SDA bit 8 */
#define P_DC_I2C_CONTROL    P_(0x16D4)  /* motore I2C: bit 0 = GO, bit 8-10 = linea DDC, bit 20-21 = transazioni - 1 */
#define P_DC_I2C_SW_STATUS  P_(0x16D7)
#define P_DC_I2C_TRANS0     P_(0x16EA)  /* 4 registri: bit 0 lettura, 8 fermati al NACK, 12 START, 13 STOP, 16-25 byte */
#define P_DC_I2C_DATA       P_(0x16EE)
#define P_DP_AUX0_CONTROL   P_(0x5C00)  /* canali AUX, 6 da 0x1C registri (non simulati) */
#define P_PIPE0_DMIF        P_(0x321)   /* dce_11_2_d.h: memoria del DMIF per 6 pipe; bit 4 = assegnazione finita */
#define P_CC_GC_SHADER_ARRAY P_(0x226F) /* gfx_8_0_d.h: CC_GC_SHADER_ARRAY_CONFIG, CU spente nei bit 16-31 */
#define P_VGA_RENDER_CONTROL P_(0xC0)
#define P_D1VGA_CONTROL     P_(0xCC)
#define P_SRBM_STATUS2      P_(0x393)   /* oss_3_0_d.h */
#define P_SRBM_STATUS       P_(0x394)
#define P_IH_RB_CNTL        P_(0xE30)   /* oss_3_0_d.h, tonga_ih.c: anello delle interruzioni in memoria del PC */
#define P_IH_RB_BASE        P_(0xE31)   /* indirizzo fisico >> 8 */
#define P_IH_RB_RPTR        P_(0xE32)
#define P_IH_RB_WPTR        P_(0xE33)
#define P_IH_RB_WPTR_HI     P_(0xE34)   /* copia in memoria del puntatore di scrittura */
#define P_IH_RB_WPTR_LO     P_(0xE35)
#define P_CP_RB0_BASE       P_(0x3040)  /* gfx_8_0_d.h: anello grafico */
#define P_CP_RB0_CNTL       P_(0x3041)
#define P_CP_RB0_WPTR       P_(0x3045)
#define P_CP_RB0_RPTR       P_(0x21C0)
#define P_CP_ME_CNTL        P_(0x21B6)
#define P_CP_HQD_ACTIVE     P_(0x3247)
#define P_CP_HQD_DEQUEUE    P_(0x325D)
#define P_HDP_FLUSH_REQ     P_(0x1537)  /* bif_5_0_d.h */
#define P_HDP_FLUSH_DONE    P_(0x1538)
#define P_SDMA_RB_CNTL(i)   P_(0x3480 + (i) * 0x200)    /* oss_3_0_d.h: anelli SDMA0 e SDMA1 */
#define P_VM_INV_REQUEST    P_(0x51E)   /* gmc_8_1_d.h */
#define P_VM_INV_RESPONSE   P_(0x51F)
#define P_BIOS_SCRATCH_0    P_(0x5C9)   /* bif_5_0_d.h */
#define P_BIOS_SCRATCH_7    P_(0x5D0)
#define P_MC_SHARED_CHMAP   P_(0x801)
#define P_MC_VM_FB_LOCATION P_(0x809)
#define P_MC_ARB_RAMCFG     P_(0x9D8)
#define P_MC_SEQ_SUP_CNTL   P_(0xA32)
#define P_MC_SEQ_TRAIN_WAKE P_(0xA3A)
#define P_MC_SEQ_MISC0      P_(0xA80)
#define P_PCIE_EFUSE4       P_(0xFC3)   /* bit 28-31: revisione interna (vi_get_rev_id) */
#define P_BUS_CNTL          P_(0x1508)
#define P_CONFIG_APER_SIZE  P_(0x150C)  /* BAR0 in MB, vista dall'acceleratore (AMDVIHWMemory::getHWMemoryApertureSize) */
#define P_CONFIG_REG_APER_SIZE P_(0x150D) /* BAR dei registri in byte (AMDVIHardware::getRegisterAperSize) */
#define P_CONFIG_MEMSIZE    P_(0x150A)  /* VRAM in MB; != 0 = già avviata (amdgpu_device_need_post) */
#define P_RLC_SAFE_MODE     P_(0xEC05)  /* gfx_8_0_d.h: bit 0 = CMD, torna 0 quando la RLC ha preso il comando */
#define P_HDP_MEM_FLUSH     P_(0x1520)
#define P_DC_HPD_INT_STATUS P_(0x1898)  /* dce_11_2_d.h: HPD n a 0x1898 + 8n; bit 1 = SENSE, bit 4 = SENSE_DELAYED */
#define P_CRTC_CONTROL      P_(0x1B9C)
#define P_CRTC_STATUS       P_(0x1BA3)
#define P_GRBM_STATUS2      P_(0x2002)  /* gfx_8_0_d.h */
#define P_GRBM_STATUS       P_(0x2004)
#define P_GRBM_STATUS_SE0   P_(0x2005)
#define P_GRBM_STATUS_SE1   P_(0x2006)
#define P_GRBM_STATUS_SE2   P_(0x200E)
#define P_GRBM_STATUS_SE3   P_(0x200F)
#define P_CP_STAT           P_(0x21A0)
#define P_GB_ADDR_CONFIG    P_(0x263E)
#define P_SDMA0_STATUS      P_(0x340D)
#define P_SDMA1_STATUS      P_(0x360D)
#define P_RLC_CNTL          P_(0xEC00)
#define P_RLC_STAT          P_(0xEC04)
#define P_RLC_GPM_STAT      P_(0xEC40)
/* spazio SMC (indirizzi di smu_7_1_3_d.h; sotto 0x40000 è la RAM della SMC) */
#define SMC_FW_HEADER       0x20000     /* SMU7_FIRMWARE_HEADER_LOCATION */
#define SMC_SOFT_REGS       0x3F800     /* scelto qui: SoftRegisters dell'intestazione finta */
/* smu_7_1_3_d.h: orologi di UVD (DCLK, VCLK) e VCE (ECLK), CNTL e subito dopo STATUS */
#define SMC_CG_DCLK_CNTL    0xC050009Cu
#define SMC_CG_ECLK_STATUS  0xC05000B0u
#define SMC_UCODE_STATUS    (SMC_SOFT_REGS + 0x6C)  /* SMU74_SoftRegisters.UcodeLoadStatus */
#define SMC_FEATURE_STATUS  0x3F010     /* ixFEATURE_STATUS: che cosa la SMC ha acceso (polaris10_is_dpm_running) */
/* oltre ECLK: ACLK e, per la stessa regola CNTL/STATUS, una coppia a 0xC05000E4/E8 (supposto: SAMCLK) */
#define SMC_CG_ACLK_STATUS  0xC05000E0u
#define SMC_CG_SAMCLK_STATUS 0xC05000E8u
#define SMC_FIRMWARE_FLAGS  0x3F000     /* ixFIRMWARE_FLAGS: bit 0 = interruzioni attive */
#define SMC_SYSCON_RESET    0x80000000
#define SMC_SYSCON_CLOCK0   0x80000004  /* bit 0 = ck_disable */
#define SMC_PC_C            0x80000370
#define SMC_RCU_UC_EVENTS   0xC0000004
#define SMC_CG_MULT_THERMAL 0xC0300014  /* CTF_TEMP nei bit 9-17, in gradi */
#define SMC_ROM_CNTL        0xC0600000
#define SMC_ROM_INDEX       0xC0600010
#define SMC_ROM_DATA        0xC0600014
#define SMC_SMU_STATUS      0xE0003088
#define SMC_SMU_FIRMWARE    0xE00030A4

enum { SP_MMIO, SP_IND, SP_SMN, SP_DB, SP_IO, SP_SMC, SP_N };
static const char sp_name[SP_N] = { 'M', 'I', 'S', 'D', 'P', 'C' };

typedef struct Cnt {
    uint32_t r, w, rp, wp;      /* letture e scritture: totale e al riepilogo precedente */
    uint32_t last;              /* ultimo valore visto */
    uint32_t uguali;            /* letture di fila con lo stesso valore, senza scritture in mezzo */
} Cnt;

typedef struct Last {
    uint8_t sp;
    char rw;
    uint64_t off;
    uint32_t val;
} Last;

/* Monitor finto sulla linea DDC (I2C 0x50): 256 byte di EDID, indirizzo che avanza da solo come una EEPROM */
struct HmlAmdMonitor {
    I2CSlave parent_obj;
    uint8_t edid[256], pos;
    bool first;
    unsigned linea, letti, inizio;
};

struct HmlAmd {
    PCIDevice parent_obj;
    MemoryRegion vram, doorbell, mmio, io;
    uint32_t vram_mb, mmio_kb, memsize_mb, log_max, subsys_vendor, subsys_id, revision, rom_kb;
    bool bar64;
    char *modello;              /* navi21 (predefinito), polaris/rx580, rx570 */
    bool polaris;
    uint16_t device_id;
    uint32_t hpd_mask, ddc_mask, strap_rev;
    bool rom_privata;
    uint8_t i2c_buf[1024];      /* memoria del motore I2C (DC_I2C_DATA) */
    unsigned i2c_pos;
    uint32_t i2c_logged;
    uint32_t sclk, mclk;        /* orologi che la SMC dichiara, in 10 kHz */
    uint32_t smc_idx[12];       /* indirizzi delle coppie SMC_IND_INDEX_n (0-7 e 11) */
    uint32_t smc_logged;
    bitbang_i2c_interface ddc[6];
    I2CBus *ddc_bus[6];
    uint32_t ddc_logged;

    uint32_t *regs;             /* valori del BAR5 */
    GHashTable *ind;            /* registri oltre il BAR5 (indiretti) e SMN: chiave spazio<<48|offset -> valore */
    uint8_t *alta;              /* VRAM intera (le pagine si occupano solo se scritte); si usa oltre il BAR0 */
    uint32_t cp_rptr;           /* Polaris: anello grafico, in parole */
    bool motore_dentro, motore_fermo[3 + 64];
    uint32_t hqd[65][64];       /* code di calcolo del MEC: registri 0x3240-0x327F di ognuna; 64 = nessuna coda scelta */
    int hqd_ora, coda;          /* banco scelto da SRBM_GFX_CNTL; coda del pacchetto in corso, -1 = anello grafico */
    uint64_t hqd_fatti[64], sdma_piastrelle;
    uint32_t mec_logged;
    uint32_t motore_logged, vm_logged;
    uint32_t guasto;            /* prove del ritorno: 1 = motori che non eseguono (il driver va in panic), 2 = la TLB non risponde mai */
    bool guasto_detto;
    uint64_t cp_op[256], sdma_op[256], disegni;
    uint64_t vm_ib[16], vm_disegni[16], vm_calcoli[16], vm_somma;   /* per contesto (VMID): 0 = kernel, altri = programmi */
    uint32_t schermo_h[6];
    GHashTable *cnt;            /* conteggi: chiave spazio<<48|offset -> Cnt */
    uint64_t mm_index, smn_index, smn_index1;
    char *vbios_file;
    uint8_t *rom;
    uint32_t rom_size;
    MemoryRegion rom_mr;
    uint64_t rom_reads, rom_reads_prev;
    uint32_t rom_logged, rom_lo, rom_hi, rom_series;
    int64_t rom_last_ms;
    uint32_t rom_index;

    uint64_t total[SP_N][2], total_prev[SP_N][2];
    uint32_t logged, first_logged, smu_logged, cfg_logged, db_logged;
    uint64_t cfg_reads, cfg_reads_prev;
    Last last[NLAST];
    unsigned last_pos;
    QEMUTimer *timer, *vblank;
    uint8_t flip_atteso;        /* CRTC con un cambio di superficie da confermare al prossimo vblank */
    uint32_t ih_logged;
    uint64_t ih_eventi[256];    /* interruzioni mandate, per numero di sorgente */
    unsigned ticks;
    Notifier exit_notifier;
};

#define SAY(...) do { fprintf(stderr, "hml-amd: " __VA_ARGS__); fputc('\n', stderr); } while (0)

static uint64_t key(int sp, uint64_t off)
{
    return ((uint64_t)sp << 48) | (off & 0xFFFFFFFFFFFFull);
}

/* linea DDC (0-5) a cui appartiene un registro DC_GPIO_DDCn_*, -1 se nessuna */
static int p_ddc(uint64_t off)
{
    return off >= P_DC_GPIO_DDC1_MASK && off < P_DC_GPIO_DDC1_MASK + P_(6 * 4) ? (off - P_DC_GPIO_DDC1_MASK) / 16 : -1;
}

static const char *p_reg_name(int sp, uint64_t off)
{
    if (sp == SP_SMC) {
        switch (off) {
        case SMC_FW_HEADER + 0x14: return "FW_VERSION";
        case SMC_FW_HEADER + 0x30: return "FW_SOFT_REGS";
        case SMC_FW_HEADER + 0x34: return "FW_DPM_TABLE";
        case SMC_UCODE_STATUS: return "UCODE_LOAD_STATUS";
        case SMC_CG_DCLK_CNTL: return "CG_DCLK_CNTL";
        case SMC_CG_DCLK_CNTL + 4: return "CG_DCLK_STATUS";
        case SMC_CG_DCLK_CNTL + 8: return "CG_VCLK_CNTL";
        case SMC_CG_DCLK_CNTL + 12: return "CG_VCLK_STATUS";
        case SMC_CG_DCLK_CNTL + 16: return "CG_ECLK_CNTL";
        case SMC_CG_ECLK_STATUS: return "CG_ECLK_STATUS";
        case SMC_FIRMWARE_FLAGS: return "FIRMWARE_FLAGS";
        case SMC_FEATURE_STATUS: return "FEATURE_STATUS";
        case SMC_CG_ACLK_STATUS: return "CG_ACLK_STATUS";
        case SMC_CG_SAMCLK_STATUS: return "CG_SAMCLK_STATUS?";
        case SMC_SYSCON_RESET: return "SMC_SYSCON_RESET_CNTL";
        case SMC_SYSCON_CLOCK0: return "SMC_SYSCON_CLOCK_CNTL_0";
        case SMC_PC_C: return "SMC_PC_C";
        case SMC_RCU_UC_EVENTS: return "RCU_UC_EVENTS";
        case SMC_CG_MULT_THERMAL: return "CG_MULT_THERMAL_STATUS";
        case SMC_ROM_CNTL: return "ROM_CNTL";
        case SMC_ROM_INDEX: return "ROM_INDEX";
        case SMC_ROM_DATA: return "ROM_DATA";
        case SMC_SMU_STATUS: return "SMU_STATUS";
        case SMC_SMU_FIRMWARE: return "SMU_FIRMWARE";
        }
        return "";
    }
    if (sp != SP_MMIO && sp != SP_IND) {
        return "";
    }
    if (off >= P_SMC_IND_INDEX_0 && off < P_SMC_IND_INDEX_0 + 64) {
        return (off / 4) & 1 ? "SMC_IND_DATA_n" : "SMC_IND_INDEX_n";
    }
    if (off >= P_DC_HPD_INT_STATUS && off < P_DC_HPD_INT_STATUS + 6 * 32 && !(off & 31)) {
        return "DC_HPD_INT_STATUS";
    }
    if (p_ddc(off) >= 0) {
        static const char *const n[4] = { "DC_GPIO_DDCn_MASK", "DC_GPIO_DDCn_A", "DC_GPIO_DDCn_EN", "DC_GPIO_DDCn_Y" };
        return n[(off / 4) & 3];
    }
    if (off >= P_DC_I2C_CONTROL && off <= P_DC_I2C_DATA) {
        return off == P_DC_I2C_CONTROL ? "DC_I2C_CONTROL" : off == P_DC_I2C_SW_STATUS ? "DC_I2C_SW_STATUS" : "DC_I2C";
    }
    if (off >= P_DP_AUX0_CONTROL && off < P_DP_AUX0_CONTROL + P_(6 * 0x1C)) {
        return "DP_AUXn (non simulato)";
    }
    if (off >= P_PIPE0_DMIF && off < P_PIPE0_DMIF + 24) {
        return "PIPEn_DMIF_BUFFER_CONTROL";
    }
    switch (off) {
    case P_CC_GC_SHADER_ARRAY: return "CC_GC_SHADER_ARRAY_CONFIG";
    case MM_INDEX: return "MM_INDEX";
    case MM_DATA: return "MM_DATA";
    case MM_INDEX_HI: return "MM_INDEX_HI";
    case PCIE_INDEX: return "PCIE_INDEX_2";
    case PCIE_DATA: return "PCIE_DATA_2";
    case PCIE_INDEX2: return "PCIE_INDEX";
    case PCIE_DATA2: return "PCIE_DATA";
    case P_SMC_IND_INDEX_11: return "SMC_IND_INDEX_11";
    case P_SMC_IND_DATA_11: return "SMC_IND_DATA_11";
    case P_SMC_ACCESS_CNTL: return "SMC_IND_ACCESS_CNTL";
    case P_SMC_MESSAGE_0: return "SMC_MESSAGE_0";
    case P_SMC_RESP_0: return "SMC_RESP_0";
    case P_SMC_MSG_ARG_0: return "SMC_MSG_ARG_0";
    case P_VGA_RENDER_CONTROL: return "VGA_RENDER_CONTROL";
    case P_D1VGA_CONTROL: return "D1VGA_CONTROL";
    case P_SRBM_STATUS: return "SRBM_STATUS";
    case P_SRBM_STATUS2: return "SRBM_STATUS2";
    case P_VM_INV_REQUEST: return "VM_INVALIDATE_REQUEST";
    case P_VM_INV_RESPONSE: return "VM_INVALIDATE_RESPONSE";
    case P_BIOS_SCRATCH_0: return "BIOS_SCRATCH_0";
    case P_BIOS_SCRATCH_7: return "BIOS_SCRATCH_7";
    case P_MC_SHARED_CHMAP: return "MC_SHARED_CHMAP";
    case P_MC_VM_FB_LOCATION: return "MC_VM_FB_LOCATION";
    case P_MC_ARB_RAMCFG: return "MC_ARB_RAMCFG";
    case P_MC_SEQ_SUP_CNTL: return "MC_SEQ_SUP_CNTL";
    case P_MC_SEQ_TRAIN_WAKE: return "MC_SEQ_TRAIN_WAKEUP_CNTL";
    case P_MC_SEQ_MISC0: return "MC_SEQ_MISC0";
    case P_PCIE_EFUSE4: return "PCIE_EFUSE4";
    case P_RLC_SAFE_MODE: return "RLC_SAFE_MODE";
    case P_BUS_CNTL: return "BUS_CNTL";
    case P_CONFIG_MEMSIZE: return "CONFIG_MEMSIZE";
    case P_CONFIG_APER_SIZE: return "CONFIG_APER_SIZE";
    case P_CONFIG_REG_APER_SIZE: return "CONFIG_REG_APER_SIZE";
    case P_HDP_MEM_FLUSH: return "HDP_MEM_COHERENCY_FLUSH_CNTL";
    case P_CRTC_CONTROL: return "CRTC0_CONTROL";
    case P_DPREFCLK_CNTL: return "DPREFCLK_CNTL";
    case P_DENTIST_DISPCLK: return "DENTIST_DISPCLK_CNTL";
    case P_DC_GPIO_HPD_Y: return "DC_GPIO_HPD_Y";
    case P_IH_RB_CNTL: return "IH_RB_CNTL";
    case P_IH_RB_BASE: return "IH_RB_BASE";
    case P_IH_RB_RPTR: return "IH_RB_RPTR";
    case P_IH_RB_WPTR: return "IH_RB_WPTR";
    case P_(0x1AA2): return "REGAMMA_LUT_DATA";
    case P_(0x4A47): return "DIG0_DIG_BE_CNTL";
    case P_CRTC_STATUS: return "CRTC0_STATUS";
    case P_GRBM_STATUS: return "GRBM_STATUS";
    case P_GRBM_STATUS2: return "GRBM_STATUS2";
    case P_CP_STAT: return "CP_STAT";
    case P_GB_ADDR_CONFIG: return "GB_ADDR_CONFIG";
    case P_SDMA0_STATUS: return "SDMA0_STATUS_REG";
    case P_SDMA1_STATUS: return "SDMA1_STATUS_REG";
    case P_RLC_CNTL: return "RLC_CNTL";
    case P_RLC_STAT: return "RLC_STAT";
    case P_RLC_GPM_STAT: return "RLC_GPM_STAT";
    }
    return "";
}

static const char *reg_name(HmlAmd *s, int sp, uint64_t off)
{
    if (s->polaris) {
        return p_reg_name(sp, off);
    }
    if (sp == SP_SMN) {
        return off == SMN_MP1_FW_FLAGS ? "MP1_FIRMWARE_FLAGS" : "";
    }
    if (sp != SP_MMIO && sp != SP_IND) {
        return "";
    }
    switch (off) {
    case MM_INDEX: return "MM_INDEX";
    case MM_DATA: return "MM_DATA";
    case MM_INDEX_HI: return "MM_INDEX_HI";
    case PCIE_INDEX: return "PCIE_INDEX";
    case PCIE_DATA: return "PCIE_DATA";
    case PCIE_INDEX2: return "PCIE_INDEX2";
    case PCIE_DATA2: return "PCIE_DATA2";
    case RCC_STRAP0: return "RCC_STRAP0";
    case RCC_MEMSIZE: return "RCC_CONFIG_MEMSIZE";
    case HDP_FLUSH_REQ: return "HDP_FLUSH_REQ";
    case HDP_FLUSH_DONE: return "HDP_FLUSH_DONE";
    case GRBM_STATUS: return "GRBM_STATUS";
    case MP0_C2PMSG_35: return "MP0_C2PMSG_35";
    case MP0_C2PMSG_64: return "MP0_C2PMSG_64";
    case MP0_C2PMSG_81: return "MP0_C2PMSG_81";
    case MP0_C2PMSG_36: return "MP0_C2PMSG_36";
    case MP0_C2PMSG_67: return "PSP_RING_WPTR";
    case MP0_C2PMSG_69: return "PSP_RING_LO";
    case MP0_C2PMSG_70: return "PSP_RING_HI";
    case MP0_C2PMSG_71: return "PSP_RING_SIZE";
    case MP1_C2PMSG_66: return "SMU_MSG";
    case MP1_C2PMSG_82: return "SMU_ARG";
    case MP1_C2PMSG_90: return "SMU_RESP";
    case ROM_INDEX: return "ROM_INDEX";
    case ROM_DATA: return "ROM_DATA";
    default: return "";
    }
}

/* rom-privata: valori che vengono dalla ROM vera (letture della ROM, tabelle che il driver ne ricava e copia nella RAM
 * della SMC, parole di VRAM): nel registro va solo l'indirizzo */
static bool valore_privato(int sp, uint64_t off)
{
    if (sp == SP_SMC) {
        return off == SMC_ROM_DATA ||
               (off < 0x40000 && off != SMC_FIRMWARE_FLAGS && off != SMC_FEATURE_STATUS &&
                off != SMC_UCODE_STATUS && !(off >= SMC_FW_HEADER && off < SMC_FW_HEADER + 0x80));
    }
    return sp == SP_MMIO && off == MM_DATA;
}

/* Conta e, a basso volume, scrive l'accesso. */
static void note(HmlAmd *s, int sp, char rw, uint64_t off, uint32_t val)
{
    uint64_t k = key(sp, off);
    Cnt *c = g_hash_table_lookup(s->cnt, &k);
    if (s->rom_privata && valore_privato(sp, off)) {
        val = 0xCACACACA;       /* segnaposto: il valore non si scrive */
    }
    bool first = !c;
    if (!c) {
        uint64_t *kk = g_new(uint64_t, 1);
        *kk = k;
        c = g_new0(Cnt, 1);
        g_hash_table_insert(s->cnt, kk, c);
    }
    if (rw == 'R') {
        c->r++;
        c->uguali = c->last == val ? c->uguali + 1 : 1;
        if (c->uguali == 1000000 || c->uguali == 10000000) {
            SAY("AVVISO: %c %06" PRIx64 " %s letto %u milioni di volte di fila, sempre %08x: il driver aspetta un altro "
                "valore? [%.1f s]", sp_name[sp], off, reg_name(s, sp, off), c->uguali / 1000000, val,
                qemu_clock_get_ms(QEMU_CLOCK_VIRTUAL) / 1000.0);
        }
    } else {
        c->w++;
        c->uguali = 0;
    }
    c->last = val;
    s->total[sp][rw == 'W']++;
    s->last[s->last_pos++ % NLAST] = (Last){ sp, rw, off, val };
    if (s->polaris && sp == SP_MMIO && p_ddc(off) >= 0 && ++s->ddc_logged > 80) {
        return;                 /* un EDID letto a mano sono migliaia di accessi: contati, scritti solo i primi 80 */
    }
    if (s->logged < s->log_max) {
        s->logged++;
        SAY("%c %c %06" PRIx64 " %08x %s", rw, sp_name[sp], off, val, reg_name(s, sp, off));
    } else if (first && s->first_logged < s->log_max) {
        s->first_logged++;
        SAY("nuovo %c %c %06" PRIx64 " %08x %s", rw, sp_name[sp], off, val, reg_name(s, sp, off));
    }
}

/* Polaris: valori fissi (registri di stato, che sulla scheda vera non si scrivono) */
static bool p_reg_fixed(HmlAmd *s, int sp, uint64_t off, uint32_t *v)
{
    if (sp == SP_SMC) {
        switch (off) {
        case SMC_PC_C:
            /* la SMC esegue dalla sua RAM: >= 0x20100 per amdgpu (smu7_is_smc_ram_running); AMD9500Controller::
             * statusSMURunning confronta con 0x20500 e 0x206FF (amd-funzioni.py, run 51585640174): nel mezzo */
            *v = 0x20600;
            return true;
        case SMC_FIRMWARE_FLAGS:
            *v = 1;             /* INTERRUPTS_ENABLED */
            return true;
        case SMC_RCU_UC_EVENTS:
            *v = 0x10080;       /* boot_seq_done e INTERRUPTS_ENABLED (polaris10_start_smu_in_protection_mode) */
            return true;
        case SMC_SMU_STATUS:
            *v = 3;             /* SMU_DONE e SMU_PASS */
            return true;
        case SMC_SMU_FIRMWARE:
            *v = 0x10000;       /* SMU_MODE = 1: modo protetto, come le Polaris da PC */
            return true;
        }
        return false;
    }
    if (sp == SP_SMN && off == 0x150FFF3) {
        /* spazio PCIE_INDEX/PCIE_DATA: numero del chip nei bit 4-19, che ASIC_INFO__BAFFIN::populateDeviceInfo di
         * AMD9500Controller rilegge dall'hardware (A33); con 0 la famiglia resta 0xff (sconosciuta). Bit 28-31 a 0 */
        *v = (uint32_t)s->device_id << 4;
        return true;
    }
    if (sp != SP_MMIO && sp != SP_IND) {
        return false;
    }
    if (off >= P_DC_HPD_INT_STATUS && off < P_DC_HPD_INT_STATUS + 6 * 32 && !(off & 31)) {
        /* connettore n: SENSE e SENSE_DELAYED accesi se il bit n di monitor è acceso */
        *v = (s->hpd_mask >> ((off - P_DC_HPD_INT_STATUS) / 32)) & 1 ? 0x12 : 0;
        return true;
    }
    switch (off) {
    case P_DC_GPIO_HPD_Y: {
        /* pin HPD come li legge AMD9500Controller (terzo giro di A31: legge DC_GPIO_HPD_Y, non DC_HPD_INT_STATUS) */
        static const uint8_t sh[6] = { 0, 8, 16, 24, 26, 28 };
        *v = 0;
        for (int i = 0; i < 6; i++) {
            *v |= ((s->hpd_mask >> i) & 1) << sh[i];
        }
        return true;
    }
    case P_CONFIG_MEMSIZE:
        *v = s->memsize_mb;     /* VRAM in MB; != 0 = il VBIOS ha già avviato la scheda («posted») */
        return true;
    case P_CONFIG_APER_SIZE:
        /* con 0 AMDRadeonX4000_AMDHWMemory::init fallisce e l'acceleratore si ferma prima di initCAIL (C5) */
        *v = s->vram_mb;
        return true;
    case P_CONFIG_REG_APER_SIZE:
        *v = s->mmio_kb * KiB;  /* con 0 l'acceleratore passa da MM_INDEX per ogni registro */
        return true;
    case P_RLC_GPM_STAT:
        *v = 6;                     /* GFX alimentata e con l'orologio, RLC ferma (gfx_v8_0_set_safe_mode) */
        return true;
    case P_PCIE_EFUSE4:
        *v = s->strap_rev << 28;    /* STRAP_BIF_ATI_REV_ID */
        return true;
    case P_GRBM_STATUS2:
        *v = 8;                 /* tutto fermo: gfx_v8_0_is_idle di amdgpu vuole proprio 8 */
        return true;
    case P_GRBM_STATUS: case P_GRBM_STATUS_SE0: case P_GRBM_STATUS_SE1:
    case P_GRBM_STATUS_SE2: case P_GRBM_STATUS_SE3: case P_SRBM_STATUS: case P_SRBM_STATUS2: case P_CP_STAT:
        *v = 0;                 /* motore grafico, SRBM e CP fermi */
        return true;
    case P_SDMA0_STATUS: case P_SDMA1_STATUS:
        *v = 0x5;               /* SDMA: IDLE e RB_EMPTY */
        return true;
    }
    return false;
}

/* Valori fissi: chi li legge trova sempre questo, qualunque cosa abbia scritto. */
static bool reg_fixed(HmlAmd *s, int sp, uint64_t off, uint32_t *v)
{
    if (s->polaris) {
        return p_reg_fixed(s, sp, off, v);
    }
    if (sp == SP_SMN) {
        if (off == SMN_MP1_FW_FLAGS) {
            *v = 1;             /* firmware della SMU partito (amdgpu: smu_v11_0_check_fw_status) */
            return true;
        }
        return false;
    }
    switch (off) {
    case RCC_MEMSIZE:
        *v = s->memsize_mb;     /* VRAM in MB; != 0 dice al driver che il VBIOS ha già avviato la scheda («posted») */
        return true;
    case RCC_STRAP0:
        *v = 0;                 /* revisione interna 0 (A0) */
        return true;
    case GRBM_STATUS:
        *v = 0;                 /* motore grafico fermo (GUI_ACTIVE = 0) */
        return true;
    case MP0_C2PMSG_35:
        *v = 0x80000000;        /* bootloader della PSP pronto */
        return true;
    case MP0_C2PMSG_64:
        *v = 0x80000000;        /* anello della PSP: risposta pronta, stato 0 */
        return true;
    case MP0_C2PMSG_81:
        *v = 0x1;               /* sOS della PSP già in funzione: il driver non deve caricarlo */
        return true;
    }
    return false;
}

static uint32_t store_get(HmlAmd *s, int sp, uint64_t off);
static void store_set(HmlAmd *s, int sp, uint64_t off, uint32_t v);

/* --- linee DDC e monitor finto ------------------------------------------------------------------------------ */
/* livelli che il driver mette sulla linea n: bassa solo se il pin è suo (MASK), in uscita (EN) e a 0 (A) */
static void p_ddc_livelli(HmlAmd *s, int n, int *scl, int *sda)
{
    uint64_t b = P_DC_GPIO_DDC1_MASK + 16 * n;
    uint32_t giu = store_get(s, SP_MMIO, b) & store_get(s, SP_MMIO, b + 8) & ~store_get(s, SP_MMIO, b + 4);
    *scl = !(giu & 1);
    *sda = !(giu & 0x100);
}

/* dopo una scrittura in MASK, A o EN: il clock che scende va prima del dato, quello che sale dopo */
static void p_ddc_aggiorna(HmlAmd *s, int n)
{
    int scl, sda;
    p_ddc_livelli(s, n, &scl, &sda);
    if (!scl) {
        bitbang_i2c_set(&s->ddc[n], BITBANG_I2C_SCL, 0);
    }
    bitbang_i2c_set(&s->ddc[n], BITBANG_I2C_SDA, sda);
    if (scl) {
        bitbang_i2c_set(&s->ddc[n], BITBANG_I2C_SCL, 1);
    }
}

/* DC_GPIO_DDCn_Y: lo stato vero delle due linee (il dato può tenerlo giù anche il monitor) */
static uint32_t p_ddc_y(HmlAmd *s, int n)
{
    int scl, sda;
    p_ddc_livelli(s, n, &scl, &sda);
    sda = bitbang_i2c_set(&s->ddc[n], BITBANG_I2C_SDA, sda);    /* stesso livello: non cambia niente, risponde la linea */
    return scl | (sda << 8);
}

/* Motore I2C del DCE (dce_i2c_hw di amdgpu): le transazioni partono con GO e finiscono subito. In memoria, per ogni
 * transazione, il byte dell'indirizzo e poi i dati (scritti dal driver o letti dal dispositivo). */
static void p_i2c_motore(HmlAmd *s, uint32_t v)
{
    unsigned linea = (v >> 8) & 7, n = ((v >> 20) & 3) + 1, p = 0;
    uint32_t st = 0x4;                                  /* DC_I2C_SW_DONE, stato 0 = fermo */
    if (v & 0xA) {                                      /* SOFT_RESET o SW_STATUS_RESET */
        store_set(s, SP_MMIO, P_DC_I2C_SW_STATUS, 0);
    }
    if (!(v & 1)) {
        return;
    }
    I2CBus *bus = linea < 6 ? s->ddc_bus[linea] : NULL;
    for (unsigned i = 0; i < n; i++) {
        uint32_t t = store_get(s, SP_MMIO, P_DC_I2C_TRANS0 + 4 * i);
        unsigned quanti = (t >> 16) & 0x3FF;
        uint8_t ind = s->i2c_buf[p++ & 1023];
        bool nack = !bus || i2c_start_transfer(bus, ind >> 1, ind & 1);
        for (unsigned k = 0; k < quanti; k++, p++) {
            if (nack) {
                continue;
            }
            if (ind & 1) {
                s->i2c_buf[p & 1023] = i2c_recv(bus);
            } else if (i2c_send(bus, s->i2c_buf[p & 1023])) {
                nack = true;
            }
        }
        if (s->i2c_logged < 60) {
            s->i2c_logged++;
            SAY("motore I2C: DDC%u indirizzo %#x %s, %u byte: %s", linea + 1, ind >> 1, ind & 1 ? "lettura" : "scrittura",
                quanti, nack ? "nessuna risposta" : "ok");
        }
        if (nack) {
            st |= 0x1000u << i | (t & 0x100);           /* NACKn e, se chiesto, STOPPED_ON_NACK */
            if (t & 0x100) {
                break;
            }
        }
    }
    if (bus) {
        i2c_end_transfer(bus);
    }
    store_set(s, SP_MMIO, P_DC_I2C_SW_STATUS, st);
}

static uint8_t edid_somma(const uint8_t *b)
{
    uint8_t t = 0;
    for (int i = 0; i < 127; i++) {
        t += b[i];
    }
    return -t;
}

/* EDID 1.3 inventato: marca «HML», 1920x1080 a 60 Hz (CEA VIC 16), estensione CEA-861 con il blocco HDMI */
static void edid_crea(uint8_t *e)
{
    static const uint8_t base[126] = {
        0x00, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0x00,
        0x21, 0xAC, 0x80, 0x10, 0x01, 0x00, 0x00, 0x00, 1, 36,          /* HML, prodotto 0x1080, 2026 */
        1, 3, 0x80, 53, 30, 120, 0x0A,                                  /* digitale, 53x30 cm, gamma 2,2, RGB */
        0xEE, 0x91, 0xA3, 0x54, 0x4C, 0x99, 0x26, 0x0F, 0x50, 0x54,     /* colori sRGB */
        0x21, 0x08, 0x00,                                               /* 640x480, 800x600, 1024x768 a 60 Hz */
        1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1,
        0x02, 0x3A, 0x80, 0x18, 0x71, 0x38, 0x2D, 0x40, 0x58, 0x2C, 0x45, 0x00, 0x12, 0x2C, 0x21, 0x00, 0x00, 0x1E,
        0, 0, 0, 0xFC, 0, 'H', 'M', 'L', ' ', 'F', 'I', 'N', 'T', 'O', '\n', ' ', ' ', ' ',
        0, 0, 0, 0xFD, 0, 50, 76, 30, 83, 17, 0, '\n', ' ', ' ', ' ', ' ', ' ', ' ',
        0, 0, 0, 0x10, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    };
    static const uint8_t cea[14] = {
        0x02, 0x03, 14, 0x00,
        0x43, 0x90, 0x04, 0x01,                                         /* VIC 16 (nativo), 4, 1 */
        0x65, 0x03, 0x0C, 0x00, 0x10, 0x00,                             /* HDMI (00-0C-03), indirizzo 1.0.0.0 */
    };
    memset(e, 0, 256);
    memcpy(e, base, sizeof(base));
    e[126] = 1;
    e[127] = edid_somma(e);
    memcpy(e + 128, cea, sizeof(cea));
    e[255] = edid_somma(e + 128);
}

static int monitor_event(I2CSlave *i2c, enum i2c_event event)
{
    HmlAmdMonitor *m = HML_AMD_MONITOR(i2c);
    if (event == I2C_START_SEND) {
        m->first = true;
    } else if (event == I2C_START_RECV) {
        m->inizio = m->pos;
        m->letti = 0;
    } else if (event == I2C_FINISH && m->letti) {
        SAY("monitor DDC%u: EDID letto, %u byte da %#x [%.1f s]", m->linea + 1, m->letti, m->inizio,
            qemu_clock_get_ms(QEMU_CLOCK_VIRTUAL) / 1000.0);
        m->letti = 0;
    }
    return 0;
}

static uint8_t monitor_recv(I2CSlave *i2c)
{
    HmlAmdMonitor *m = HML_AMD_MONITOR(i2c);
    m->letti++;
    return m->edid[m->pos++];
}

static int monitor_send(I2CSlave *i2c, uint8_t data)
{
    HmlAmdMonitor *m = HML_AMD_MONITOR(i2c);
    if (m->first) {
        m->pos = data;          /* primo byte: l'indirizzo; gli altri sarebbero scritture nell'EDID, ignorate */
        m->first = false;
    }
    return 0;
}

static void hml_amd_monitor_init(Object *obj)
{
    edid_crea(HML_AMD_MONITOR(obj)->edid);
}

static void hml_amd_monitor_class_init(ObjectClass *klass, const void *data)
{
    I2CSlaveClass *k = I2C_SLAVE_CLASS(klass);
    k->event = monitor_event;
    k->recv = monitor_recv;
    k->send = monitor_send;
    DEVICE_CLASS(klass)->user_creatable = false;
}

static const TypeInfo hml_amd_monitor_info = {
    .name = TYPE_HML_AMD_MONITOR,
    .parent = TYPE_I2C_SLAVE,
    .instance_size = sizeof(HmlAmdMonitor),
    .instance_init = hml_amd_monitor_init,
    .class_init = hml_amd_monitor_class_init,
};

static uint32_t store_get(HmlAmd *s, int sp, uint64_t off)
{
    if (sp == SP_MMIO && off < s->mmio_kb * KiB) {
        return s->regs[off / 4];
    }
    uint64_t k = key(sp, off);
    return GPOINTER_TO_UINT(g_hash_table_lookup(s->ind, &k));
}

static void store_set(HmlAmd *s, int sp, uint64_t off, uint32_t v)
{
    if (sp == SP_MMIO && off < s->mmio_kb * KiB) {
        s->regs[off / 4] = v;
        return;
    }
    uint64_t *k = g_new(uint64_t, 1);
    *k = key(sp, off);
    g_hash_table_replace(s->ind, k, GUINT_TO_POINTER(v));
}

static uint8_t *vram_ptr(HmlAmd *s, uint64_t off)
{
    if (off < (uint64_t)s->vram_mb * MiB) {
        return (uint8_t *)memory_region_get_ram_ptr(&s->vram) + off;
    }
    return s->alta && off < (uint64_t)s->memsize_mb * MiB ? s->alta + off : NULL;
}

/* una parola di VRAM; oltre il BAR0 ci si arriva con MM_INDEX/MM_DATA (la HWLibs azzera la zona riservata in cima, C5)
 * o dai motori */
static uint32_t vram_rw(HmlAmd *s, uint64_t addr, bool write, uint32_t v)
{
    uint8_t *p = vram_ptr(s, addr & ~3ull);
    if (!p) {
        return write ? v : 0;
    }
    if (write) {
        if (v || ldl_le_p(p)) {         /* uno zero su una pagina mai scritta non la occupa */
            stl_le_p(p, v);
        }
        return v;
    }
    return ldl_le_p(p);
}

static uint32_t rom_word(HmlAmd *s, uint32_t idx)
{
    if (!s->rom || idx + 4 > s->rom_size) {
        return 0;
    }
    return ldl_le_p(s->rom + idx);
}

/* ROM d'espansione (BAR6): letture contate, le prime 400 scritte una per una */
static uint64_t rom_read(void *opaque, hwaddr addr, unsigned size)
{
    HmlAmd *s = opaque;
    uint64_t v = 0;
    for (unsigned i = 0; i < size && addr + i < s->rom_size; i++) {
        v |= (uint64_t)s->rom[addr + i] << (8 * i);
    }
    if (!s->rom_reads || addr < s->rom_lo) {
        s->rom_lo = addr;
    }
    if (addr + size > s->rom_hi) {
        s->rom_hi = addr + size;
    }
    s->rom_reads++;
    /* una nuova serie di letture dopo 5 s di pausa (il firmware legge tutta la ROM all'avvio, poi tocca a macOS):
     * altre 400 righe, fino a 6 serie */
    int64_t now = qemu_clock_get_ms(QEMU_CLOCK_VIRTUAL);
    if (s->rom_reads > 1 && now - s->rom_last_ms > 5000 && s->rom_series < 6) {
        s->rom_series++;
        s->rom_logged = 0;
        SAY("rom: nuova serie di letture (%u) dopo %.1f s di pausa", s->rom_series, (now - s->rom_last_ms) / 1000.0);
    }
    s->rom_last_ms = now;
    if (s->rom_logged < 400 && !s->rom_privata) {
        s->rom_logged++;
        SAY("rom R %05" PRIx64 " (%u byte) = %" PRIx64 " [%.1f s]", (uint64_t)addr, size, v,
            qemu_clock_get_ms(QEMU_CLOCK_VIRTUAL) / 1000.0);
    }
    return v;
}

static void rom_write(void *opaque, hwaddr addr, uint64_t val, unsigned size)
{
    SAY("rom W %05" PRIx64 " (ignorata)", (uint64_t)addr);
}

static const MemoryRegionOps rom_ops = {
    .read = rom_read,
    .write = rom_write,
    .endianness = DEVICE_LITTLE_ENDIAN,
    .valid = { .min_access_size = 1, .max_access_size = 8 },
    .impl = { .min_access_size = 1, .max_access_size = 8 },
};

static void smu_message(HmlAmd *s, uint32_t msg)
{
    uint32_t arg = store_get(s, SP_MMIO, MP1_C2PMSG_82), ret = arg;
    /* SMU 11 di Sienna Cichlid (smu11_driver_if / smu_v11_0_7_ppsmc.h): numeri dei messaggi più comuni */
    switch (msg) {
    case 0x1: ret = arg + 1; break;          /* TestMessage */
    case 0x2: ret = 0x003A5800; break;       /* GetSmuVersion: 58.88.0, una versione di serie */
    case 0x3: ret = 0x40; break;             /* GetDriverIfVersion di Sienna Cichlid */
    }
    store_set(s, SP_MMIO, MP1_C2PMSG_82, ret);
    store_set(s, SP_MMIO, MP1_C2PMSG_90, 1); /* risposta: OK */
    if (s->smu_logged < 400) {
        s->smu_logged++;
        SAY("SMU messaggio %#x argomento %#x -> risposta 1, valore %#x", msg, arg, ret);
    }
}

/* Polaris: messaggio alla SMC (SMU 7). Numeri di smu7_ppsmc.h di amdgpu; ogni messaggio risponde «OK» (1). */
static void smc_message(HmlAmd *s, uint32_t msg)
{
    uint32_t arg = store_get(s, SP_MMIO, P_SMC_MSG_ARG_0), ret = arg, fs = store_get(s, SP_SMC, SMC_FEATURE_STATUS);
    /* FEATURE_STATUS: ogni «accendi» mette il suo bit, ogni «spegni» lo toglie (smu_7_1_3_sh_mask.h). Con 0 fisso il
     * PowerPlay di macOS diceva «DPM is not running right now» (run 52345316394) */
    static const struct { uint16_t acceso, spento; uint32_t bit; } f[] = {
        { 0x109, 0x135, 0x2000 }, { 0x14E, 0x14F, 0x1 }, { 0x150, 0x151, 0x2 }, { 0x152, 0x153, 0x4 },
        { 0x154, 0x155, 0x8 }, { 0x15A, 0x15B, 0x10 }, { 0x156, 0x157, 0x20 }, { 0x158, 0x159, 0x40 },
        { 0x136, 0x13D, 0x80 }, { 0x169, 0x16A, 0x4000 }, { 0x53, 0x54, 0x8000 },
    };
    for (unsigned i = 0; i < ARRAY_SIZE(f); i++) {
        if ((msg & 0xFFFF) == f[i].acceso) {
            fs |= f[i].bit;
        } else if ((msg & 0xFFFF) == f[i].spento) {
            fs &= ~f[i].bit;
        }
    }
    store_set(s, SP_SMC, SMC_FEATURE_STATUS, fs);
    switch (msg & 0xFFFF) {
    case 0x200: ret = s->sclk; break;       /* API_GetSclkFrequency (in 10 kHz) */
    case 0x201: ret = s->mclk; break;       /* API_GetMclkFrequency */
    case 0x254:                             /* LoadUcodes: i firmware chiesti (argomento) risultano caricati */
        store_set(s, SP_SMC, store_get(s, SP_SMC, SMC_FW_HEADER + 0x30) + 0x6C,
                  store_get(s, SP_SMC, store_get(s, SP_SMC, SMC_FW_HEADER + 0x30) + 0x6C) | (arg ? arg : 0xFFFFFFFF));
        break;
    case 0x282: ret = 40 << 8; break;       /* GetCurrPkgPwr: 40 W (8.8) */
    }
    store_set(s, SP_MMIO, P_SMC_MSG_ARG_0, ret);
    store_set(s, SP_MMIO, P_SMC_RESP_0, 1);
    if (s->smu_logged < 400) {
        s->smu_logged++;
        SAY("SMC messaggio %#x argomento %#x -> risposta 1, valore %#x [%.1f s]", msg, arg, ret,
            qemu_clock_get_ms(QEMU_CLOCK_VIRTUAL) / 1000.0);
    }
}

/* Polaris: coppia SMC_IND_INDEX_n / SMC_IND_DATA_n che contiene l'offset (n = 0-7 o 11), -1 se nessuna */
static int p_smc_pair(uint64_t off, bool *data)
{
    if (off >= P_SMC_IND_INDEX_0 && off < P_SMC_IND_INDEX_0 + 64) {
        *data = (off / 4) & 1;
        return (off - P_SMC_IND_INDEX_0) / 8;
    }
    if (off == P_SMC_IND_INDEX_11 || off == P_SMC_IND_DATA_11) {
        *data = off == P_SMC_IND_DATA_11;
        return 11;
    }
    return -1;
}

/* Polaris: accesso allo spazio SMC con la coppia n (incremento automatico se il bit n di SMC_IND_ACCESS_CNTL è acceso) */
static uint32_t reg_read(HmlAmd *s, int sp, uint64_t off);
static void reg_write(HmlAmd *s, int sp, uint64_t off, uint32_t v);

static uint32_t smc_rw(HmlAmd *s, int n, bool write, uint32_t v)
{
    uint32_t a = s->smc_idx[n];
    if (write) {
        reg_write(s, SP_SMC, a, v);
    } else {
        v = reg_read(s, SP_SMC, a);
    }
    if (store_get(s, SP_MMIO, P_SMC_ACCESS_CNTL) & (1u << n)) {
        s->smc_idx[n] += 4;
    }
    return v;
}

static void p_motori(HmlAmd *s);
static void p_motori_scritto(HmlAmd *s, uint64_t off, uint32_t v);
static const uint16_t p_crtc[6] = { 0, 0x200, 0x400, 0x2600, 0x2800, 0x2A00 };     /* passo dei registri dei 6 CRTC */
#define P_CRTC_NS   (1125 * 14815LL)    /* un quadro di 1080p a 60 Hz */

/* Interruzione: un vettore di 16 byte nell'anello IH (tonga_ih_decode_iv) e poi MSI, o la linea INTx */
static void p_ih_avvisa(HmlAmd *s)
{
    PCIDevice *d = PCI_DEVICE(s);
    if (msi_enabled(d)) {
        msi_notify(d, 0);
    } else {
        pci_set_irq(d, 1);
    }
}

static void p_ih_evento(HmlAmd *s, uint8_t sorgente, uint32_t dato, uint32_t anello)
{
    uint32_t cntl = store_get(s, SP_MMIO, P_IH_RB_CNTL), wptr, dim;
    uint32_t iv[4] = { cpu_to_le32(sorgente), cpu_to_le32(dato), cpu_to_le32(anello), 0 };
    PCIDevice *d = PCI_DEVICE(s);

    if (!(cntl & 1)) {
        return;                 /* RB_ENABLE spento */
    }
    dim = 4u << ((cntl >> 1) & 31);
    wptr = store_get(s, SP_MMIO, P_IH_RB_WPTR) & (dim - 1) & ~15u;
    pci_dma_write(d, ((uint64_t)store_get(s, SP_MMIO, P_IH_RB_BASE) << 8) + wptr, iv, sizeof(iv));
    wptr = (wptr + 16) & (dim - 1);
    store_set(s, SP_MMIO, P_IH_RB_WPTR, wptr);
    if (cntl & 0x100) {         /* WPTR_WRITEBACK_ENABLE */
        uint32_t le = cpu_to_le32(wptr);
        pci_dma_write(d, (uint64_t)(store_get(s, SP_MMIO, P_IH_RB_WPTR_HI) & 0xFF) << 32 |
                      (store_get(s, SP_MMIO, P_IH_RB_WPTR_LO) & ~3u), &le, 4);
    }
    if (s->ih_logged < 60) {
        s->ih_logged++;
        SAY("interruzione %u dato %#x: vettore scritto, %s [%.1f s]", sorgente, dato,
            !(cntl & 0x20000) ? "avvisi spenti" : msi_enabled(d) ? "MSI" : "INTx",
            qemu_clock_get_ms(QEMU_CLOCK_VIRTUAL) / 1000.0);
    }
    s->ih_eventi[sorgente]++;
    if (cntl & 0x20000) {       /* ENABLE_INTR */
        p_ih_avvisa(s);
    }
}

/* Inizio del vblank dei CRTC accesi: stati, conferma dei cambi di superficie e interruzioni chieste
 * (ivsrcid_vislands30.h: 1-6 vblank e vline, 7 + 2n V_UPDATE, 8 + 2n cambio di superficie) */
static void p_vblank(void *opaque)
{
    HmlAmd *s = opaque;
    int64_t ora = qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL);
    p_motori(s);                /* un anello fermo su un'attesa si riprova qui, 60 volte al secondo */
    for (int i = 0; i < 6; i++) {
        uint32_t m, b = p_crtc[i];
        if (!(store_get(s, SP_MMIO, P_(0x1B9C + b)) & 1)) {
            continue;
        }
        m = store_get(s, SP_MMIO, P_(0x1AC8 + b));      /* LB_INTERRUPT_MASK */
        store_set(s, SP_MMIO, P_(0x1ACB + b), 0x1001 | (m & 1) << 16);
        if (m & 1) {
            p_ih_evento(s, 1 + i, 0, 0);
        }
        if (m & 0x10) {
            store_set(s, SP_MMIO, P_(0x1AC9 + b), 0x11001);
            p_ih_evento(s, 1 + i, 1, 0);
        }
        if (store_get(s, SP_MMIO, P_(0x1BB4 + b)) & 0x10) {     /* CRTC_INTERRUPT_CONTROL: V_UPDATE */
            p_ih_evento(s, 7 + 2 * i, 0, 0);
        }
        if (s->flip_atteso & (1u << i)) {
            s->flip_atteso &= ~(1u << i);
            store_set(s, SP_MMIO, P_(0x1A16 + b), 1);           /* GRPH_PFLIP_INT_OCCURRED */
            if (store_get(s, SP_MMIO, P_(0x1A17 + b)) & 1) {
                p_ih_evento(s, 8 + 2 * i, 0, 0);
            }
        }
    }
    timer_mod_ns(s->vblank, (ora / P_CRTC_NS + 1) * P_CRTC_NS + 1080 * 14815LL);
}

/* scritture nei registri dei CRTC che hanno un effetto (conferme e cambi di superficie) */
static void p_dce_scritto(HmlAmd *s, uint64_t off, uint32_t v)
{
    uint32_t r = off / 4;
    for (int i = 0; i < 6; i++) {
        switch (r - p_crtc[i]) {
        case 0x1ACB: case 0x1AC9:       /* LB_VBLANK_STATUS, LB_VLINE_STATUS: ACK */
            store_set(s, SP_MMIO, off, 0);
            return;
        case 0x1A16:                    /* GRPH_INTERRUPT_STATUS: PFLIP_INT_CLEAR */
            store_set(s, SP_MMIO, off, 0);
            return;
        case 0x1A04:                    /* GRPH_PRIMARY_SURFACE_ADDRESS: vale dal prossimo vblank */
            s->flip_atteso |= 1u << i;
            return;
        }
    }
}

/* Polaris: registri di stato del DCE, dei PLL e degli UNIPHY che le tabelle di comando di un VBIOS vero aspettano (le
 * tabelle della ROM finta sono vuote e non li leggono mai). Un bit di stato segue subito il bit di comando: sulla
 * scheda passano microsecondi. Nomi di dce_11_2_d.h; per gli UNIPHY e i PLL l'header di AMD dà solo numeri. */
static void p_dce_stato(HmlAmd *s, uint64_t off, uint32_t *v)
{
    const uint16_t *passo = p_crtc;
    static const uint16_t phy[8] = { 0x48C0, 0x4960, 0x9A00, 0x9AA0, 0x9B40, 0x9BE0, 0x9C80, 0x9D20 };
    uint32_t r = off / 4;

    for (int i = 0; i < 6; i++) {
        switch (r - passo[i]) {
        case 0x1B9C:            /* CRTC_CONTROL: CURRENT_MASTER_EN_STATE (16) = MASTER_EN (0) */
            *v = (*v & ~0x10000u) | (*v & 1) << 16;
            return;
        case 0x1B9D:            /* CRTC_BLANK_CONTROL: CURRENT_BLANK_STATE (0) = BLANK_DATA_EN (8) */
            *v = (*v & ~1u) | (*v >> 8 & 1);
            return;
        case 0x1BA3: {          /* CRTC_STATUS: V_BLANK, V_ACTIVE_DISP, V_SYNC_A con il tempo di 1080p a 60 Hz */
            uint32_t riga = ((uint64_t)qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) / 14815) % 1125;
            *v = !(store_get(s, SP_MMIO, P_(0x1B9C + passo[i])) & 1) ? 0 : riga < 1080 ? 2 :
                 1 | (riga >= 1084 && riga < 1089 ? 4 : 0);
            return;
        }
        case 0x1BB6:            /* CRTC_DOUBLE_BUFFER_CONTROL: niente in sospeso */
            *v &= ~1u;
            return;
        case 0x1A7F:            /* DC_LUT_AUTOFILL: DONE (1) = AUTOFILL (0) */
            *v = (*v & ~2u) | (*v & 1) << 1;
            return;
        }
    }
    for (int i = 0; i < 8; i++) {
        uint32_t n = r - phy[i];
        if (n >= 0xA0) {
            continue;
        }
        if (n == 0x11) {
            *v = (*v & ~4u) | (*v & 2) << 1;
        } else if (n >= 0x20 && n < 0x60 && (n & 15) == 0) {
            *v |= 0x100;
        } else if (n >= 0x20 && n < 0x60 && (n & 15) == 2) {
            *v = (*v & ~0x2000u) | (*v & 0x1000) << 1;
        } else if (n == 0x9F) {
            *v = (*v & ~0x2000u) | (*v & 0x4000) >> 1;
        }
        return;
    }
    if (r >= 0x5C00 && r < 0x5C00 + 6 * 0x1C) {
        switch ((r - 0x5C00) % 0x1C) {
        case 0:                 /* AUX_CONTROL: RESET_DONE (5) = RESET (4) */
            *v = (*v & ~0x20u) | (*v & 0x10) << 1;
            break;
        case 4:                 /* AUX_SW_STATUS: finito, nessuno risponde (non ci sono monitor DisplayPort) */
            *v = 0x81;
            break;
        }
        return;
    }
    switch (r) {
    case 0x1868:                /* DCO_POWER_MANAGEMENT_CNTL */
        *v = (*v & ~0x100u) | (*v & 1) << 8;
        break;
    case 0x1724: case 0x174E: case 0x1778:      /* PLL agganciato */
        *v |= 0x200;
        break;
    case 0x16F6:                /* GENERIC_I2C_STATUS: DONE */
        *v |= 0x10;
        break;
    }
}

/* Lettura e scrittura di un registro (diretto, indiretto o SMN) con le regole speciali. */
/* Polaris: registri di posizione di un CRTC acceso (CRTC_CONTROL bit 0), con il tempo di 1080p a 60 Hz: 1125 righe.
 * Solo il tempo che passa: nessuna immagine. CRTC spento: 0 = resta il valore scritto. */
static bool p_crtc_conta(HmlAmd *s, uint64_t off, uint32_t *v)
{
    static const uint16_t passo[6] = { 0, 0x200, 0x400, 0x2600, 0x2800, 0x2A00 };
    for (int i = 0; i < 6; i++) {
        uint64_t righe, base = P_(0x1B9C + passo[i]);
        if (off != base + 4 * 10 && off != base + 4 * 12) {    /* STATUS_FRAME_COUNT 0x1BA6, STATUS_HV_COUNT 0x1BA8 */
            continue;
        }
        if (!(store_get(s, SP_MMIO, base) & 1)) {
            return false;
        }
        righe = (uint64_t)qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) / 14815;
        *v = off == base + 4 * 10 ? (righe / 1125) & 0xFFFFFF : righe % 1125;
        return true;
    }
    return false;
}

static uint32_t reg_read(HmlAmd *s, int sp, uint64_t off)
{
    uint32_t v;
    if (sp == SP_MMIO && off == MM_DATA) {
        if (s->mm_index & 0x80000000) {
            uint64_t a = (s->mm_index & 0x7FFFFFFF) | ((s->mm_index >> 32) << 31);
            v = vram_rw(s, a, false, 0);
            note(s, SP_MMIO, 'R', off, v);
            return v;
        }
        uint64_t a = s->mm_index & 0x7FFFFFFF;
        v = reg_read(s, a < s->mmio_kb * KiB ? SP_MMIO : SP_IND, a);
        return v;
    }
    if (sp == SP_MMIO && (off == PCIE_DATA2 || off == PCIE_DATA)) {
        return reg_read(s, SP_SMN, off == PCIE_DATA ? s->smn_index1 : s->smn_index);
    }
    if (s->polaris) {
        bool data;
        int n = sp == SP_MMIO ? p_smc_pair(off, &data) : -1;
        if (n >= 0 && data) {
            return smc_rw(s, n, false, 0);
        }
        if (sp == SP_SMC && off == SMC_ROM_DATA) {     /* ROM letta attraverso la SMC (vi_read_bios_from_rom) */
            v = rom_word(s, s->rom_index);
            s->rom_index += 4;
            note(s, sp, 'R', off, v);
            return v;
        }
        if (!reg_fixed(s, sp, off, &v)) {
            v = store_get(s, sp, off);
            if (sp == SP_MMIO && n >= 0) {
                v = s->smc_idx[n];
            } else if (sp == SP_MMIO && off == P_VM_INV_RESPONSE) {
                v &= 0xFFFF;                            /* scritta insieme alla richiesta, che è subito finita */
            } else if (sp == SP_MMIO && off == P_HDP_FLUSH_DONE) {
                v = store_get(s, SP_MMIO, P_HDP_FLUSH_REQ);     /* svuotamento subito finito */
            } else if (sp == SP_MMIO && off == P_MC_SEQ_MISC0) {
                v = (v & 0x0FFFFF7F) | 0x50000080;      /* GDDR5 (MT = 5), addestramento finito (bit 7) */
            } else if (sp == SP_MMIO && off == P_MC_SEQ_SUP_CNTL) {
                v |= 1;                                 /* RUN: il firmware del controller di memoria gira */
            } else if (sp == SP_MMIO && off == P_MC_SEQ_TRAIN_WAKE) {
                v |= 0xC0000000;                        /* TRAIN_DONE_D0 e TRAIN_DONE_D1 */
            } else if (sp == SP_MMIO && p_ddc(off) >= 0 && ((off / 4) & 3) == 3) {
                v = p_ddc_y(s, p_ddc(off));
            } else if (sp == SP_SMC && ((off > SMC_CG_DCLK_CNTL && off <= SMC_CG_ECLK_STATUS && (off & 4) == 0) ||
                                        off == SMC_CG_ACLK_STATUS || off == SMC_CG_SAMCLK_STATUS)) {
                /* CG_{DCLK,VCLK,ECLK}_STATUS: orologio stabile (bit 0, lo aspetta anche vi_set_uvd_clock di amdgpu);
                 * DIR_CNTL_DONETOG (bit 1) segue DIR_CNTL_TOG (bit 9) del CNTL. Con 0 CAIL leggeva CG_VCLK_STATUS
                 * 20891 volte, poi «CAIL_ASICSetup() failed» (run 52324911302);
                 * 0xC05000E8 25689 volte, mezzo minuto (run 52345316394) */
                v = (v & ~3u) | 1 | ((store_get(s, SP_SMC, off - 4) >> 9 & 1) << 1);
            } else if (sp == SP_MMIO && off == P_RLC_SAFE_MODE) {
                v &= ~1u;                               /* comando preso subito */
            } else if (sp == SP_MMIO && p_crtc_conta(s, off, &v)) {
                ;
            } else if (sp == SP_MMIO && off >= P_PIPE0_DMIF && off < P_PIPE0_DMIF + 24) {
                v |= 0x10;                              /* DMIF_BUFFERS_ALLOCATION_COMPLETED (6001 letture) */
            } else if (sp == SP_MMIO && off == P_DC_I2C_CONTROL + 4) {
                /* DC_I2C_ARBITRATION: chiesto (bit 20) = in mano al driver (bit 2-3 = 1), finito (bit 21) = libero */
                v = v & 0x200000 ? v & ~0x30000Cu : v & 0x100000 ? (v & ~0xCu) | 4 : v & ~0xCu;
            } else if (sp == SP_MMIO && off == P_DC_I2C_DATA) {
                v = (v & 1) | s->i2c_buf[s->i2c_pos & 1023] << 8 | (s->i2c_pos & 1023) << 16;
                s->i2c_pos++;
            } else if (sp == SP_MMIO && off == P_DENTIST_DISPCLK) {
                v |= 0x180000;  /* cambio di DISPCLK e DPREFCLK finito (il controller lo leggeva 110 volte, sempre 0) */
            } else if (sp == SP_MMIO) {
                p_dce_stato(s, off, &v);
            }
        }
        note(s, sp, 'R', off, v);
        return v;
    }
    if (sp == SP_MMIO && off == ROM_DATA) {
        v = rom_word(s, s->rom_index);
        s->rom_index += 4;
        note(s, sp, 'R', off, v);
        return v;
    }
    if (!reg_fixed(s, sp, off, &v)) {
        v = store_get(s, sp, off);
        if (off == HDP_FLUSH_DONE && sp == SP_MMIO) {
            v = store_get(s, SP_MMIO, HDP_FLUSH_REQ);   /* il flush è subito finito */
        }
    }
    note(s, sp, 'R', off, v);
    return v;
}

static void reg_write(HmlAmd *s, int sp, uint64_t off, uint32_t v)
{
    if (sp == SP_MMIO && off == MM_DATA) {
        if (s->mm_index & 0x80000000) {
            uint64_t a = (s->mm_index & 0x7FFFFFFF) | ((s->mm_index >> 32) << 31);
            vram_rw(s, a, true, v);
            note(s, SP_MMIO, 'W', off, v);
            return;
        }
        uint64_t a = s->mm_index & 0x7FFFFFFF;
        reg_write(s, a < s->mmio_kb * KiB ? SP_MMIO : SP_IND, a, v);
        return;
    }
    if (sp == SP_MMIO && (off == PCIE_DATA2 || off == PCIE_DATA)) {
        reg_write(s, SP_SMN, off == PCIE_DATA ? s->smn_index1 : s->smn_index, v);
        return;
    }
    if (s->polaris) {
        bool data;
        int n = sp == SP_MMIO ? p_smc_pair(off, &data) : -1;
        if (n >= 0 && data) {
            smc_rw(s, n, true, v);
            return;
        }
        note(s, sp, 'W', off, v);
        if (sp == SP_SMC && off == SMC_ROM_INDEX) {
            s->rom_index = v;
        }
        if (sp == SP_SMC && s->smc_logged < 300 && (off >= 0x80000000 || off == SMC_UCODE_STATUS)) {
            s->smc_logged++;
            SAY("SMC scrittura %s %#" PRIx64 " <- %#x", p_reg_name(sp, off), off, v);
        }
        if (sp == SP_MMIO) {
            switch (off) {
            case MM_INDEX:
                s->mm_index = (s->mm_index & ~0xFFFFFFFFull) | v;
                break;
            case MM_INDEX_HI:
                s->mm_index = (s->mm_index & 0xFFFFFFFFull) | ((uint64_t)v << 32);
                break;
            case PCIE_INDEX2:
                s->smn_index = v;
                break;
            case PCIE_INDEX:
                s->smn_index1 = v;
                break;
            }
            if (n >= 0) {
                s->smc_idx[n] = v;
            }
        }
        store_set(s, sp, off, v);
        if (sp == SP_MMIO && p_ddc(off) >= 0) {
            p_ddc_aggiorna(s, p_ddc(off));
        }
        if (sp == SP_MMIO) {
            p_dce_scritto(s, off, v);
        }
        if (sp == SP_MMIO && off == P_CP_HQD_DEQUEUE && (v & 7)) {
            store_set(s, SP_MMIO, P_CP_HQD_ACTIVE, 0);  /* coda di calcolo tolta subito (gfx_v8_0_deactivate_hqd) */
        }
        if (sp == SP_MMIO) {
            p_motori_scritto(s, off, v);
        }
        if (sp == SP_MMIO && off == P_VM_INV_REQUEST) {
            if (s->guasto == 2) {               /* il bit chiesto resta acceso: il driver aspetta per sempre */
                if (!s->guasto_detto) {
                    s->guasto_detto = true;
                    SAY("GUASTO 2 in atto: la TLB non risponde [%.0f s]", qemu_clock_get_ms(QEMU_CLOCK_VIRTUAL) / 1000.0);
                }
                store_set(s, SP_MMIO, P_VM_INV_REQUEST, v);
                store_set(s, SP_MMIO, P_VM_INV_RESPONSE, 0);
                return;
            }
            /* finita: la risposta ha i bit chiesti e la richiesta torna 0. Con la richiesta ferma a 1 il driver di macOS
             * la rileggeva senza scadenza, 53 milioni di volte (run 52523762160) */
            store_set(s, SP_MMIO, P_VM_INV_RESPONSE, v);
            store_set(s, SP_MMIO, P_VM_INV_REQUEST, 0);
        }
        if (sp == SP_MMIO && off == P_IH_RB_RPTR) {
            if (v == store_get(s, SP_MMIO, P_IH_RB_WPTR)) {
                pci_set_irq(PCI_DEVICE(s), 0);
            } else if (store_get(s, SP_MMIO, P_IH_RB_CNTL) & 0x20000) {
                p_ih_avvisa(s);                         /* RPTR_REARM: c'è ancora qualcosa da leggere */
            }
        }
        if (sp == SP_MMIO && off == P_DC_I2C_DATA) {
            if (v & 0x80000000) {
                s->i2c_pos = (v >> 16) & 0x3FF;
            }
            if (!(v & 1)) {
                s->i2c_buf[s->i2c_pos++ & 1023] = v >> 8;
            }
        }
        if (sp == SP_MMIO && off == P_DC_I2C_CONTROL) {
            p_i2c_motore(s, v);
        }
        if (sp == SP_MMIO && off == P_SMC_MESSAGE_0) {
            smc_message(s, v);
        }
        return;
    }
    note(s, sp, 'W', off, v);
    if (sp != SP_MMIO) {
        store_set(s, sp, off, v);
        return;
    }
    switch (off) {
    case MM_INDEX:
        s->mm_index = (s->mm_index & ~0xFFFFFFFFull) | v;
        break;
    case MM_INDEX_HI:
        s->mm_index = (s->mm_index & 0xFFFFFFFFull) | ((uint64_t)v << 32);
        break;
    case PCIE_INDEX2:
        s->smn_index = v;
        break;
    case PCIE_INDEX:
        s->smn_index1 = v;
        break;
    case ROM_INDEX:
        s->rom_index = v;
        break;
    }
    store_set(s, sp, off, v);
    if (off == MP1_C2PMSG_66) {
        smu_message(s, v);
    }
    if (off == MP0_C2PMSG_64 || off == MP0_C2PMSG_35 || off == MP0_C2PMSG_67) {
        /* PSP: comandi del bootloader e dell'anello e puntatore di scrittura; la risposta (bit 31, stato 0) è fissa in
         * reg_fixed. Niente esecuzione dei comandi dell'anello: si scrive solo cosa chiede il driver */
        SAY("PSP %s <- %#x (anello %#x:%08x, grandezza %#x)", reg_name(s, sp, off), v,
            store_get(s, SP_MMIO, MP0_C2PMSG_70), store_get(s, SP_MMIO, MP0_C2PMSG_69), store_get(s, SP_MMIO, MP0_C2PMSG_71));
    }
}

static uint64_t mmio_read(void *opaque, hwaddr addr, unsigned size)
{
    HmlAmd *s = opaque;
    uint64_t a = addr & ~3ull;
    uint32_t v = reg_read(s, SP_MMIO, a);
    if (size == 8 && a + 4 < s->mmio_kb * KiB) {
        return v | ((uint64_t)reg_read(s, SP_MMIO, a + 4) << 32);
    }
    return v >> ((addr & 3) * 8);
}

static void mmio_write(void *opaque, hwaddr addr, uint64_t val, unsigned size)
{
    HmlAmd *s = opaque;
    uint64_t a = addr & ~3ull;
    if (size < 4) {             /* scrittura parziale: si fonde con il valore attuale */
        unsigned sh = (addr & 3) * 8;
        uint32_t m = (size == 1 ? 0xFF : 0xFFFF) << sh;
        val = (store_get(s, SP_MMIO, a) & ~m) | ((val << sh) & m);
    }
    reg_write(s, SP_MMIO, a, (uint32_t)val);
    if (size == 8) {
        reg_write(s, SP_MMIO, a + 4, (uint32_t)(val >> 32));
    }
}

static const MemoryRegionOps mmio_ops = {
    .read = mmio_read,
    .write = mmio_write,
    .endianness = DEVICE_LITTLE_ENDIAN,
    .valid = { .min_access_size = 1, .max_access_size = 8 },
    .impl = { .min_access_size = 1, .max_access_size = 8 },
};

/* ---- Polaris: memoria vista dalla scheda e motori CP e SDMA ----
 * Quel che basta perché il driver veda i suoi comandi finiti: scritture, copie, attese, fence e interruzioni. I comandi
 * di disegno e di calcolo si contano e NON si eseguono (niente shader): un'immagine fatta con Metal resta vuota. */

static uint64_t p_mc_vram(HmlAmd *s, uint64_t a)
{
    uint32_t loc = store_get(s, SP_MMIO, P_MC_VM_FB_LOCATION);
    uint64_t base = (uint64_t)(loc & 0xFFFF) << 24, cima = ((uint64_t)(loc >> 16) + 1) << 24;
    uint64_t sposta = (uint64_t)store_get(s, SP_MMIO, P_(0x81A)) << 22;     /* MC_VM_FB_OFFSET */
    return a >= base && a < cima ? a - base : sposta && a >= sposta ? a - sposta : a;
}

static uint64_t p_leggi_voce(HmlAmd *s, uint64_t a, bool sistema)
{
    uint64_t v = 0;
    if (sistema) {
        pci_dma_read(PCI_DEVICE(s), a, &v, 8);
        return le64_to_cpu(v);
    }
    a = p_mc_vram(s, a);
    return (uint64_t)vram_rw(s, a + 4, false, 0) << 32 | vram_rw(s, a, false, 0);
}

/* indirizzo della scheda -> VRAM o memoria del PC: finestra della VRAM (solo contesto 0) o tabelle del contesto */
static bool p_traduci(HmlAmd *s, unsigned vmid, uint64_t va, uint64_t *pa, bool *sistema)
{
    uint32_t loc = store_get(s, SP_MMIO, P_MC_VM_FB_LOCATION), cntl;
    uint64_t base, inizio, fine, pagina, voce;
    unsigned blocco;

    va &= 0xFFFFFFFFFFull;
    if (!vmid && va >= (uint64_t)(loc & 0xFFFF) << 24 && va < ((uint64_t)(loc >> 16) + 1) << 24) {
        *pa = va - ((uint64_t)(loc & 0xFFFF) << 24);
        *sistema = false;
        return true;
    }
    cntl = store_get(s, SP_MMIO, P_(vmid ? 0x505 : 0x504));
    base = (uint64_t)store_get(s, SP_MMIO, P_(vmid < 8 ? 0x54F + vmid : 0x50E + vmid - 8)) << 12;
    inizio = (uint64_t)store_get(s, SP_MMIO, P_(vmid ? 0x558 : 0x557)) << 12;
    fine = ((uint64_t)store_get(s, SP_MMIO, P_(vmid ? 0x560 : 0x55F)) << 12) + 0xFFF;
    if (!(cntl & 1) || va < inizio || va > fine) {
        return false;
    }
    pagina = (va - inizio) >> 12;
    *sistema = false;
    if (cntl >> 1 & 3) {
        blocco = 9 + (cntl >> 24 & 15);
        voce = p_leggi_voce(s, base + (pagina >> blocco) * 8, false);
        if (!(voce & 1)) {
            return false;
        }
        base = voce & 0xFFFFFFF000ull;
        *sistema = voce & 2;
        pagina &= (1ull << blocco) - 1;
    }
    voce = p_leggi_voce(s, base + pagina * 8, *sistema);
    if (!(voce & 1)) {
        return false;
    }
    *sistema = voce & 2;
    *pa = (voce & 0xFFFFFFF000ull) | (va & 0xFFF);
    if (!*sistema) {
        *pa = p_mc_vram(s, *pa);
    }
    return true;
}

static bool p_mem(HmlAmd *s, unsigned vmid, uint64_t va, void *buf, uint64_t len, bool scrivi)
{
    uint8_t *b = buf;
    bool bene = true;
    while (len) {
        uint64_t n = MIN(len, 0x1000 - (va & 0xFFF)), pa = 0;
        bool sistema = false;
        uint8_t *p = NULL;
        if (!p_traduci(s, vmid, va, &pa, &sistema) || (!sistema && !(p = vram_ptr(s, pa)))) {
            if (s->vm_logged < 60) {
                s->vm_logged++;
                SAY("VM: contesto %u, indirizzo %#" PRIx64 " non mappato (%s)", vmid, va, scrivi ? "scrittura" : "lettura");
            }
            bene = false;
            if (!scrivi) {
                memset(b, 0, n);
            }
        } else if (sistema) {
            if (scrivi) {
                pci_dma_write(PCI_DEVICE(s), pa, b, n);
            } else {
                pci_dma_read(PCI_DEVICE(s), pa, b, n);
            }
        } else if (scrivi) {
            memcpy(p, b, n);
        } else {
            memcpy(b, p, n);
        }
        va += n;
        b += n;
        len -= n;
    }
    return bene;
}

static uint32_t p_mem_r32(HmlAmd *s, unsigned vmid, uint64_t va)
{
    uint32_t v = 0;
    p_mem(s, vmid, va & ~3ull, &v, 4, false);
    return le32_to_cpu(v);
}

static void p_mem_w32(HmlAmd *s, unsigned vmid, uint64_t va, uint32_t v)
{
    v = cpu_to_le32(v);
    p_mem(s, vmid, va & ~3ull, &v, 4, true);
}

static void p_mem_copia(HmlAmd *s, unsigned vmid, uint64_t dst, uint64_t src, uint64_t len)
{
    uint8_t b[4096];
    while (len) {
        uint64_t n = MIN(len, sizeof(b));
        p_mem(s, vmid, src, b, n, false);
        p_mem(s, vmid, dst, b, n, true);
        src += n;
        dst += n;
        len -= n;
    }
}

static bool p_confronta(uint32_t f, uint32_t v, uint32_t rif, uint32_t masch)
{
    v &= masch;
    switch (f & 7) {
    case 1: return v < rif;
    case 2: return v <= rif;
    case 3: return v == rif;
    case 4: return v != rif;
    case 5: return v >= rif;
    case 6: return v > rif;
    default: return true;
    }
}

static uint64_t p_64(uint32_t lo, uint32_t hi)
{
    return (uint64_t)hi << 32 | lo;
}

/* Code di calcolo (HQD). SRBM_GFX_CNTL sceglie il banco: canale nei bit 0-1, ME nei 2-3 (1 e 2 = MEC), coda negli 8-10.
 * I registri del banco scelto stanno al loro posto nel BAR5, gli altri in s->hqd. */
#define P_SRBM_GFX_CNTL P_(0x391)
#define HQD_REG0        0x3240
#define HQD_ACTIVE      0x3247
#define HQD_DOORBELL    0x3254
#define HQD_WPTR        0x3255

static int p_hqd_numero(uint32_t srbm)
{
    unsigned me = srbm >> 2 & 3;
    return me == 1 || me == 2 ? (me - 1) * 32 + (srbm & 3) * 8 + (srbm >> 8 & 7) : 64;
}

static void p_hqd_scegli(HmlAmd *s, uint32_t srbm)
{
    int q = p_hqd_numero(srbm);
    if (q == s->hqd_ora) {
        return;
    }
    for (int k = 0; k < 64; k++) {
        s->hqd[s->hqd_ora][k] = store_get(s, SP_MMIO, P_(HQD_REG0 + k));
        store_set(s, SP_MMIO, P_(HQD_REG0 + k), s->hqd[q][k]);
    }
    s->hqd_ora = q;
}

static uint32_t p_hqd(HmlAmd *s, int q, uint32_t reg)
{
    return q == s->hqd_ora ? store_get(s, SP_MMIO, P_((uint64_t)reg)) : s->hqd[q][reg - HQD_REG0];
}

static void p_hqd_metti(HmlAmd *s, int q, uint32_t reg, uint32_t v)
{
    if (q == s->hqd_ora) {
        store_set(s, SP_MMIO, P_((uint64_t)reg), v);
    } else {
        s->hqd[q][reg - HQD_REG0] = v;
    }
}

/* ring_id delle interruzioni (gfx_v8_0_eop_irq): canale, ME << 2, coda << 4; l'anello grafico è 0 */
static uint32_t p_coda_id(int q)
{
    return q < 0 ? 0 : (q / 8 % 4) | (q / 32 + 1) << 2 | (q % 8) << 4;
}

/* CP_INT_CNTL_RING0 per la grafica, CP_MEn_PIPEm_INT_CNTL per il MEC */
static uint32_t p_coda_avvisi(HmlAmd *s, int q)
{
    return store_get(s, SP_MMIO, P_((uint64_t)(q < 0 ? 0x306A : 0x3085 + q / 8)));
}

static void p_scrivi_reg(HmlAmd *s, uint32_t reg, uint32_t v)
{
    if (reg == 0x30B5 && s->coda >= 0) {        /* CPC_INT_STATUS: la KIQ di Linux avvisa così (GENERIC2, sorgente 178) */
        if ((v & 0x20000000) && ((p_coda_avvisi(s, s->coda) | store_get(s, SP_MMIO, P_(0x30B4))) & 0x20000000)) {
            p_ih_evento(s, 178, 0, p_coda_id(s->coda));
        }
        return;
    }
    if (P_((uint64_t)reg) < s->mmio_kb * KiB) {
        reg_write(s, SP_MMIO, P_((uint64_t)reg), v);
    }
}

/* fence di fine lavoro: dato in memoria (1 = 32 bit, 2 = 64 bit, 3-4 = orologio) e interruzione 181 */
static void p_cp_fence(HmlAmd *s, unsigned vmid, uint64_t va, uint32_t sel, uint32_t interr, uint32_t lo, uint32_t hi)
{
    if (sel >= 3) {
        uint64_t ora = qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) / 10;      /* 100 MHz, come il riferimento della scheda */
        lo = ora;
        hi = ora >> 32;
    }
    if (sel) {
        p_mem_w32(s, vmid, va, lo);
        if (sel > 1) {
            p_mem_w32(s, vmid, va + 4, hi);
        }
    }
    if (interr && (p_coda_avvisi(s, s->coda) & 0x04000000)) {   /* TIME_STAMP_INT_ENABLE */
        p_ih_evento(s, 181, 0, vmid << 8 | p_coda_id(s->coda));
    }
}

#define MEC_SAY(...) do { if (s->mec_logged < 200) { s->mec_logged++; SAY(__VA_ARGS__); } } while (0)

/* MAP_QUEUES: i registri della coda si leggono dalla sua descrizione in memoria (vi_structs.h, struct vi_mqd:
 * cp_mqd_base_addr_lo è la parola 128, poi un registro per parola fino a CP_HQD_EOP_DONES) */
static void p_coda_metti(HmlAmd *s, unsigned vmid, uint32_t dove, uint64_t mqd, uint64_t wptr)
{
    int q = (dove >> 31) * 32 + (dove >> 29 & 3) * 8 + (dove >> 26 & 7);
    for (uint32_t r = 0x3245; r <= 0x327A; r++) {
        p_hqd_metti(s, q, r, p_mem_r32(s, vmid, mqd + (128 + r - 0x3245) * 4ull));
    }
    p_hqd_metti(s, q, HQD_DOORBELL, (p_hqd(s, q, HQD_DOORBELL) & ~0x7FFFFCu) | (dove & 0x7FFFFC) | 0x40000000);
    if (wptr) {
        p_hqd_metti(s, q, HQD_WPTR, p_mem_r32(s, vmid, wptr));
    }
    p_hqd_metti(s, q, HQD_ACTIVE, 1);
    MEC_SAY("MEC: coda %d.%d.%d messa dalla KIQ: anello %#x00, controllo %#x, doorbell %#x, letto %#x, scritto %#x [%.1f s]",
            q / 32 + 1, q / 8 % 4, q % 8, p_hqd(s, q, 0x324D), p_hqd(s, q, 0x3256), p_hqd(s, q, HQD_DOORBELL),
            p_hqd(s, q, 0x324F), p_hqd(s, q, HQD_WPTR), qemu_clock_get_ms(QEMU_CLOCK_VIRTUAL) / 1000.0);
}

static void p_coda_togli(HmlAmd *s, unsigned vmid, int q)
{
    uint64_t mqd = p_64(p_hqd(s, q, 0x3245) & ~3u, p_hqd(s, q, 0x3246) & 0xFFFF);
    p_hqd_metti(s, q, HQD_ACTIVE, 0);
    if (mqd) {
        p_mem_w32(s, vmid, mqd + 130 * 4, 0);
        p_mem_w32(s, vmid, mqd + 138 * 4, p_hqd(s, q, 0x324F));
        p_mem_w32(s, vmid, mqd + 144 * 4, p_hqd(s, q, HQD_WPTR));
    }
    MEC_SAY("MEC: coda %d.%d.%d tolta dalla KIQ [%.1f s]", q / 32 + 1, q / 8 % 4, q % 8,
            qemu_clock_get_ms(QEMU_CLOCK_VIRTUAL) / 1000.0);
}

/* un pacchetto PM4 (vid.h): parole consumate, 0 = attesa non ancora vera (solo nell'anello: dentro un IB si passa) */
static uint32_t p_pm4(HmlAmd *s, unsigned vmid, const uint32_t *p, uint32_t n, int livello)
{
    uint32_t h = p[0], c = (h >> 16 & 0x3FFF) + 1, op = h >> 8 & 0xFF, k;

    switch (h >> 30) {
    case 0:                                     /* registri di fila */
        for (k = 1; k <= c && k < n; k++) {
            p_scrivi_reg(s, (h & 0xFFFF) + k - 1, p[k]);
        }
        return c + 1;
    case 3:
        break;
    default:
        return 1;
    }
    if (op == 0x10 && c == 0x4000) {
        s->cp_op[op]++;
        return 1;                               /* NOP di una parola sola */
    }
    if (c + 1 > n) {
        return n;
    }
    switch (op) {
    case 0x3C: {                                /* WAIT_REG_MEM */
        uint32_t v;
        if (c < 6) {
            break;
        }
        if ((p[1] >> 6 & 3) == 1) {             /* scrivi, aspetta, scrivi: svuotamento della HDP */
            p_scrivi_reg(s, p[2], p[4]);
            v = reg_read(s, SP_MMIO, P_((uint64_t)(p[3] & 0xFFFF)));
        } else if (p[1] >> 4 & 1) {
            v = p_mem_r32(s, vmid, p_64(p[2], p[3] & 0xFFFF));
        } else {
            v = reg_read(s, SP_MMIO, P_((uint64_t)(p[2] & 0xFFFF)));
        }
        if (!p_confronta(p[1], v, p[4], p[5])) {
            if (!livello) {
                return 0;
            }
            if (s->motore_logged < 300) {
                s->motore_logged++;
                SAY("motore CP: attesa non vera dentro un IB, si passa oltre");
            }
        }
        break;
    }
    case 0x37:                                  /* WRITE_DATA */
        for (k = 4; k <= c; k++) {
            uint32_t passo = p[1] & 0x10000 ? 0 : k - 4;
            if ((p[1] >> 8 & 15) == 0) {
                p_scrivi_reg(s, p[2] + passo, p[k]);
            } else {
                p_mem_w32(s, vmid, p_64(p[2], p[3] & 0xFFFF) + passo * 4ull, p[k]);
            }
        }
        break;
    case 0x40: {                                /* COPY_DATA */
        uint32_t da, a, lo = 0, hi = 0;
        if (c < 5) {
            break;
        }
        da = p[1] & 15;
        a = p[1] >> 8 & 15;
        if (da == 0) {
            lo = reg_read(s, SP_MMIO, P_((uint64_t)(p[2] & 0xFFFF)));
            hi = p[1] & 0x10000 ? reg_read(s, SP_MMIO, P_((uint64_t)((p[2] + 1) & 0xFFFF))) : 0;
        } else if (da == 5) {
            lo = p[2];
            hi = p[3];
        } else if (da == 9) {
            uint64_t ora = qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) / 10;
            lo = ora;
            hi = ora >> 32;
        } else {
            lo = p_mem_r32(s, vmid, p_64(p[2], p[3] & 0xFFFF));
            hi = p[1] & 0x10000 ? p_mem_r32(s, vmid, p_64(p[2], p[3] & 0xFFFF) + 4) : 0;
        }
        if (a == 0) {
            p_scrivi_reg(s, p[4], lo);
            if (p[1] & 0x10000) {
                p_scrivi_reg(s, p[4] + 1, hi);
            }
        } else {
            p_mem_w32(s, vmid, p_64(p[4], p[5] & 0xFFFF), lo);
            if (p[1] & 0x10000) {
                p_mem_w32(s, vmid, p_64(p[4], p[5] & 0xFFFF) + 4, hi);
            }
        }
        break;
    }
    case 0x47:                                  /* EVENT_WRITE_EOP */
        if (c >= 5) {
            p_cp_fence(s, vmid, p_64(p[2], p[3] & 0xFFFF), p[3] >> 29, p[3] >> 24 & 3, p[4], p[5]);
        }
        break;
    case 0x48:                                  /* EVENT_WRITE_EOS: 2 = dato di 32 bit */
        if (c >= 4 && p[3] >> 29 == 2) {
            p_mem_w32(s, vmid, p_64(p[2], p[3] & 0xFFFF), p[4]);
        }
        break;
    case 0x49:                                  /* RELEASE_MEM */
        if (c >= 6) {
            p_cp_fence(s, vmid, p_64(p[3], p[4] & 0xFFFF), p[2] >> 29, p[2] >> 24 & 7, p[5], p[6]);
        }
        break;
    case 0x50: {                                /* DMA_DATA */
        uint32_t len;
        if (c < 6) {
            break;
        }
        len = p[6] & 0x1FFFFF;
        if ((p[1] >> 20 & 3) == 1) {
            break;                              /* verso la GDS: non c'è */
        }
        if ((p[1] >> 29 & 3) == 2) {
            for (k = 0; k + 4 <= len; k += 4) {
                p_mem_w32(s, vmid, p_64(p[4], p[5] & 0xFFFF) + k, p[2]);
            }
        } else if ((p[1] >> 29 & 3) != 1) {
            p_mem_copia(s, vmid, p_64(p[4], p[5] & 0xFFFF), p_64(p[2], p[3] & 0xFFFF), len);
        }
        break;
    }
    case 0x33: case 0x3F: {                     /* INDIRECT_BUFFER(_CONST) */
        uint32_t len, i = 0, giri = 0;
        unsigned v2;
        uint32_t *ib;
        if (c < 3 || livello >= 3) {
            break;
        }
        len = p[3] & 0xFFFFF;
        v2 = livello ? vmid : p[3] >> 24 & 15;
        s->vm_ib[v2 & 15]++;
        ib = g_new(uint32_t, len + 1);
        if (len && p_mem(s, v2, p_64(p[1] & ~3u, p[2] & 0xFFFF), ib, len * 4ull, false)) {
            for (k = 0; k < len; k++) {
                ib[k] = le32_to_cpu(ib[k]);
            }
            while (i < len && giri++ < 1000000) {
                i += MAX(p_pm4(s, v2, ib + i, len - i, livello + 1), 1);
            }
        }
        g_free(ib);
        break;
    }
    case 0x68: case 0x69: case 0x76: case 0x79: {       /* SET_CONFIG/CONTEXT/SH/UCONFIG_REG */
        uint32_t base = op == 0x68 ? 0x2000 : op == 0x69 ? 0xA000 : op == 0x76 ? 0x2C00 : 0xC000;
        for (k = 2; k <= c; k++) {
            p_scrivi_reg(s, base + (p[1] & 0xFFFF) + k - 2, p[k]);
        }
        break;
    }
    case 0x22:                                  /* COND_EXEC: con 0 in memoria le parole dopo si saltano */
        if (c >= 4) {
            uint32_t v = 0;
            if (p_mem(s, vmid, p_64(p[1] & ~3u, p[2] & 0xFFFF), &v, 4, false) && !v) {
                s->cp_op[op]++;
                return c + 1 + (p[4] & 0x3FFF);
            }
        }
        break;
    case 0xA2:                                  /* MAP_QUEUES */
        if (s->coda < 0 || (p[1] >> 26 & 7)) {
            MEC_SAY("MEC: MAP_QUEUES per il motore %u non simulato (coda %d)", p[1] >> 26 & 7, s->coda);
            break;
        }
        for (k = 2; k + 4 <= c; k += 5) {
            p_coda_metti(s, vmid, p[k], p_64(p[k + 1] & ~3u, p[k + 2]), p_64(p[k + 3] & ~3u, p[k + 4]));
        }
        break;
    case 0xA3:                                  /* UNMAP_QUEUES: 0 = quelle con i doorbell detti, 2 e 3 = tutte */
        if (s->coda < 0 || (p[1] >> 26 & 7) || (p[1] >> 4 & 3) == 1) {
            MEC_SAY("MEC: UNMAP_QUEUES %#x non simulato (coda %d)", p[1], s->coda);
            break;
        }
        for (int q = 0; q < 64; q++) {
            bool questa = (p[1] >> 4 & 3) >= 2;
            for (k = 2; !questa && k <= c && k < 2 + (p[1] >> 29); k++) {
                questa = (p_hqd(s, q, HQD_DOORBELL) & 0x7FFFFC) == (p[k] & 0x7FFFFC);
            }
            if (questa && q != s->coda && (p_hqd(s, q, HQD_ACTIVE) & 1)) {
                p_coda_togli(s, vmid, q);
            }
        }
        break;
    case 0xA4:                                  /* QUERY_STATUS: 0 = solo avviso, 1-2 = dato, 3 = tutti e due */
        if (c >= 6) {
            uint32_t che = p[1] >> 30;
            p_cp_fence(s, vmid, p_64(p[3], p[4] & 0xFFFF), che ? 2 : 0, che == 0 || che == 3, p[5], p[6]);
        }
        break;
    case 0x15: case 0x16:
        s->disegni++;
        s->vm_calcoli[vmid & 15]++;
        break;
    case 0x24: case 0x25: case 0x27: case 0x2C: case 0x2D: case 0x30: case 0x35: case 0x38:
        s->vm_disegni[vmid & 15]++;
        s->disegni++;                           /* disegno o calcolo: contato, non eseguito */
        break;
    }
    s->cp_op[op]++;
    return c + 1;
}

/* riga del registro per i primi lavori di un motore: solo i codici dei pacchetti */
static void p_motore_dice(HmlAmd *s, const char *chi, uint32_t da, uint32_t a, GString *g)
{
    if (s->motore_logged < 300) {
        s->motore_logged++;
        SAY("motore %s: da %#x a %#x, pacchetti%s [%.1f s]", chi, da, a, g->len ? g->str : " nessuno",
            qemu_clock_get_ms(QEMU_CLOCK_VIRTUAL) / 1000.0);
    }
}

static void p_attesa_dice(HmlAmd *s, int quale, const char *chi, uint64_t dove, uint32_t rif, uint32_t masch)
{
    if (!s->motore_fermo[quale] && s->motore_logged < 300) {
        s->motore_logged++;
        SAY("motore %s: fermo su un'attesa, indirizzo o registro %#" PRIx64 ", atteso %#x con maschera %#x", chi, dove, rif,
            masch);
    }
    s->motore_fermo[quale] = true;
}

/* il pacchetto PM4 all'indice rptr di un anello di dim parole: parole lette */
static uint32_t p_pm4_leggi(HmlAmd *s, unsigned vmid, uint64_t base, uint32_t dim, uint32_t rptr, uint32_t resto, uint32_t *p)
{
    uint32_t n;
    p[0] = p_mem_r32(s, vmid, base + rptr * 4ull);
    n = p[0] >> 30 == 3 || p[0] >> 30 == 0 ? MIN((p[0] >> 16 & 0x3FFF) + 2, resto) : 1;
    n = MIN(n, 0x4001);
    if (p[0] >> 30 == 3 && (p[0] >> 16 & 0x3FFF) == 0x3FFF) {
        n = 1;
    }
    for (uint32_t k = 1; k < n; k++) {
        p[k] = p_mem_r32(s, vmid, base + ((rptr + k) & (dim - 1)) * 4ull);
    }
    return n;
}

static bool p_coda_corri(HmlAmd *s, int q)
{
    uint32_t cntl = p_hqd(s, q, 0x3256), dim = 2u << MIN(cntl & 0x3F, 24), wptr, rptr, inizio, giri = 0;
    uint64_t base = p_64(p_hqd(s, q, 0x324D), p_hqd(s, q, 0x324E) & 0xFF) << 8, dove;
    unsigned vmid = p_hqd(s, q, 0x3248) & 15;
    g_autoptr(GString) g = NULL;
    g_autofree uint32_t *p = NULL;
    char nome[24];

    if (!(p_hqd(s, q, HQD_ACTIVE) & 1) || !base ||
        (store_get(s, SP_MMIO, P_(0x208D)) & (q < 32 ? 0x40000000 : 0x10000000))) {     /* CP_MEC_CNTL: ME fermato */
        return false;
    }
    wptr = p_hqd(s, q, HQD_WPTR) & (dim - 1);
    inizio = rptr = p_hqd(s, q, 0x324F) & (dim - 1);
    if (rptr == wptr) {
        return false;
    }
    snprintf(nome, sizeof(nome), "MEC %d.%d.%d", q / 32 + 1, q / 8 % 4, q % 8);
    g = g_string_new(NULL);
    p = g_new0(uint32_t, 0x4001);
    s->coda = q;
    while (rptr != wptr && giri++ < 1000000 && (p_hqd(s, q, HQD_ACTIVE) & 1)) {
        uint32_t resto = (wptr - rptr) & (dim - 1), n = p_pm4_leggi(s, vmid, base, dim, rptr, resto, p), fatte;
        fatte = p_pm4(s, vmid, p, n, 0);
        if (!fatte) {
            p_attesa_dice(s, 3 + q, nome, p_64(p[2], p[1] & 0x10 ? p[3] & 0xFFFF : 0), p[4], p[5]);
            break;
        }
        s->motore_fermo[3 + q] = false;
        s->hqd_fatti[q]++;
        if (g->len < 200) {
            g_string_append_printf(g, p[0] >> 30 == 3 ? " %02x" : " t%x", p[0] >> 30 == 3 ? p[0] >> 8 & 0xFF : p[0] >> 30);
        }
        rptr = (rptr + MIN(fatte, resto)) & (dim - 1);
    }
    s->coda = -1;
    if (rptr == inizio) {
        return false;
    }
    p_hqd_metti(s, q, 0x324F, rptr);
    dove = p_64(p_hqd(s, q, 0x3250) & ~3u, p_hqd(s, q, 0x3251) & 0xFFFF);
    if (!(cntl & 0x08000000) && dove) {         /* NO_UPDATE_RPTR spento: copia del puntatore in memoria */
        p_mem_w32(s, vmid, dove, rptr);
    }
    MEC_SAY("motore %s: da %#x a %#x, pacchetti%s [%.1f s]", nome, inizio, rptr, g->str,
            qemu_clock_get_ms(QEMU_CLOCK_VIRTUAL) / 1000.0);
    return true;
}

static bool p_cp_corri(HmlAmd *s)
{
    uint32_t cntl = store_get(s, SP_MMIO, P_CP_RB0_CNTL), dim = 2u << MIN(cntl & 0x3F, 24), wptr, inizio, giri = 0;
    uint64_t base = p_64(store_get(s, SP_MMIO, P_CP_RB0_BASE), store_get(s, SP_MMIO, P_(0x30B1)) & 0xFF) << 8;
    unsigned vmid = store_get(s, SP_MMIO, P_(0x3051)) & 15;
    g_autoptr(GString) g = NULL;
    g_autofree uint32_t *p = NULL;

    if (!base || (store_get(s, SP_MMIO, P_CP_ME_CNTL) & 0x15000000)) {
        return false;                           /* nessun anello, o CE, PFP e ME fermati dal driver */
    }
    wptr = store_get(s, SP_MMIO, P_CP_RB0_WPTR) & (dim - 1);
    s->cp_rptr &= dim - 1;
    if (s->cp_rptr == wptr) {
        return false;
    }
    g = g_string_new(NULL);
    p = g_new0(uint32_t, 0x4001);
    inizio = s->cp_rptr;
    while (s->cp_rptr != wptr && giri++ < 1000000) {
        uint32_t resto = (wptr - s->cp_rptr) & (dim - 1), n, fatte;
        n = p_pm4_leggi(s, vmid, base, dim, s->cp_rptr, resto, p);
        fatte = p_pm4(s, vmid, p, n, 0);
        if (!fatte) {
            p_attesa_dice(s, 0, "CP", p_64(p[2], p[1] & 0x10 ? p[3] & 0xFFFF : 0), p[4], p[5]);
            break;
        }
        s->motore_fermo[0] = false;
        if (g->len < 200) {
            g_string_append_printf(g, p[0] >> 30 == 3 ? " %02x" : " t%x", p[0] >> 30 == 3 ? p[0] >> 8 & 0xFF : p[0] >> 30);
        }
        s->cp_rptr = (s->cp_rptr + MIN(fatte, resto)) & (dim - 1);
    }
    if (s->cp_rptr == inizio) {
        return false;
    }
    store_set(s, SP_MMIO, P_CP_RB0_RPTR, s->cp_rptr);
    if (!(cntl & 0x08000000)) {                 /* RB_NO_UPDATE spento: copia del puntatore in memoria */
        uint64_t dove = p_64(store_get(s, SP_MMIO, P_(0x3043)) & ~3u, store_get(s, SP_MMIO, P_(0x3044)) & 0xFFFF);
        if (dove) {
            p_mem_w32(s, vmid, dove, s->cp_rptr);
        }
    }
    p_motore_dice(s, "CP", inizio, s->cp_rptr, g);
    return true;
}

/* un pacchetto SDMA (tonga_sdma_pkt_open.h): parole consumate, 0 = attesa non vera, UINT32_MAX = sconosciuto */
static uint32_t p_sdma_pacchetto(HmlAmd *s, int i, unsigned vmid, const uint32_t *p, int livello)
{
    uint32_t op = p[0] & 0xFF, sub = p[0] >> 8 & 0xFF, k;
    s->sdma_op[op]++;
    switch (op) {
    case 0:                                     /* NOP */
        return 1 + (p[0] >> 16 & 0x3FFF);
    case 1:                                     /* COPY: lineare, intera o a finestra; a piastrelle contata, non eseguita */
        if (sub == 4) {                         /* passi e misure meno uno, in elementi di 1 << ELEMENTSIZE byte */
            unsigned e = p[0] >> 29;
            uint64_t passo_s = (p[4] >> 16 & 0x3FFF) + 1, piano_s = (p[5] & 0x0FFFFFFF) + 1;
            uint64_t passo_d = (p[9] >> 16 & 0x3FFF) + 1, piano_d = (p[10] & 0x0FFFFFFF) + 1;
            uint32_t largo = (p[11] & 0x3FFF) + 1, alto = (p[11] >> 16 & 0x3FFF) + 1, fondo = (p[12] & 0x7FF) + 1;
            for (uint32_t z = 0; z < fondo; z++) {
                for (k = 0; k < alto; k++) {
                    p_mem_copia(s, vmid,
                                p_64(p[6], p[7]) + ((((p[9] & 0x7FF) + z) * piano_d + ((p[8] >> 16 & 0x3FFF) + k) * passo_d +
                                                     (p[8] & 0x3FFF)) << e),
                                p_64(p[1], p[2]) + ((((p[4] & 0x7FF) + z) * piano_s + ((p[3] >> 16 & 0x3FFF) + k) * passo_s +
                                                     (p[3] & 0x3FFF)) << e), (uint64_t)largo << e);
                }
            }
            return 13;
        }
        if (sub == 1 || sub == 5 || sub == 6) {
            if (s->sdma_piastrelle++ < 10) {
                SAY("motore SDMA%d: copia a piastrelle 1.%u contata e NON eseguita (contesto %u)", i, sub, vmid);
            }
            return sub == 1 ? 12 : sub == 5 ? 14 : 15;
        }
        if (sub) {
            return UINT32_MAX;
        }
        p_mem_copia(s, vmid, p_64(p[5], p[6]), p_64(p[3], p[4]), p[1] & 0x3FFFFF);
        return 7;
    case 2: {                                   /* WRITE: solo lineare */
        uint32_t n = p[3] & 0x3FFFFF;
        if (sub || n > 0x3FF0) {
            return UINT32_MAX;
        }
        for (k = 0; k < n; k++) {
            p_mem_w32(s, vmid, p_64(p[1], p[2]) + k * 4ull, p[4 + k]);
        }
        return 4 + n;
    }
    case 4: {                                   /* INDIRECT */
        uint32_t n = p[3] & 0xFFFFF, j = 0, giri = 0;
        unsigned v2 = p[0] >> 16 & 15;
        uint32_t *ib;
        if (livello) {
            return UINT32_MAX;
        }
        ib = g_new0(uint32_t, n + 0x4001);
        if (n && p_mem(s, v2, p_64(p[1] & ~31u, p[2]), ib, n * 4ull, false)) {
            for (k = 0; k < n; k++) {
                ib[k] = le32_to_cpu(ib[k]);
            }
            while (j < n && giri++ < 1000000) {
                uint32_t fatte = p_sdma_pacchetto(s, i, v2, ib + j, 1);
                if (fatte == UINT32_MAX) {
                    SAY("motore SDMA%d: pacchetto %u.%u non simulato dentro un IB, resto dell'IB saltato", i,
                        ib[j] & 0xFF, ib[j] >> 8 & 0xFF);
                    break;
                }
                j += fatte ? fatte : 6;         /* attesa non vera dentro un IB: si passa oltre */
            }
        }
        g_free(ib);
        return 6;
    }
    case 5:                                     /* FENCE */
        p_mem_w32(s, vmid, p_64(p[1], p[2]), p[3]);
        return 4;
    case 6:                                     /* TRAP: interruzione 224 */
        if (store_get(s, SP_MMIO, P_(0x3404 + i * 0x200)) & 1) {
            p_ih_evento(s, 224, p[1] & 0x0FFFFFFF, i);
        }
        return 2;
    case 7:                                     /* SEMAPHORE */
        return 3;
    case 8: {                                   /* POLL_REGMEM */
        uint32_t v;
        if (p[0] & 1u << 26) {                  /* svuotamento della HDP: chiesto e finito */
            store_set(s, SP_MMIO, P_HDP_FLUSH_REQ, p[3]);
            return 6;
        }
        v = p[0] >> 31 ? p_mem_r32(s, vmid, p_64(p[1], p[2])) : reg_read(s, SP_MMIO, p[1] & 0x3FFFC);
        return p_confronta(p[0] >> 28, v, p[3], p[4]) ? 6 : 0;
    }
    case 9:                                     /* COND_EXE */
        return 5;
    case 10:                                    /* ATOMIC */
        return 8;
    case 11: {                                  /* CONST_FILL */
        uint32_t n = p[4] & 0x3FFFFF, b[1024];
        uint64_t dst = p_64(p[1], p[2]);
        for (k = 0; k < 1024; k++) {
            b[k] = cpu_to_le32(p[3]);
        }
        while (n) {
            uint32_t m = MIN(n, sizeof(b));
            p_mem(s, vmid, dst, b, m, true);
            dst += m;
            n -= m;
        }
        return 5;
    }
    case 12: {                                  /* GEN_PTEPDE: voci delle tabelle, valore che cresce */
        uint64_t dst = p_64(p[1], p[2]), bit = p_64(p[3], p[4]), v = p_64(p[5], p[6]);
        for (k = 0; k < (p[9] & 0x7FFFF); k++) {
            p_mem_w32(s, vmid, dst, v | bit);
            p_mem_w32(s, vmid, dst + 4, (v | bit) >> 32);
            v += p_64(p[7], p[8]);
            dst += 8;
        }
        return 10;
    }
    case 13: {                                  /* TIMESTAMP */
        uint64_t ora = qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) / 10;
        if (sub) {
            p_mem_w32(s, vmid, p_64(p[1], p[2]), ora);
            p_mem_w32(s, vmid, p_64(p[1], p[2]) + 4, ora >> 32);
        }
        return 3;
    }
    case 14:                                    /* SRBM_WRITE */
        p_scrivi_reg(s, p[1] & 0xFFFF, p[2]);
        return 3;
    case 15:                                    /* PRE_EXE */
        return 2;
    }
    return UINT32_MAX;
}

static bool p_sdma_corri(HmlAmd *s, int i)
{
    uint64_t r = P_SDMA_RB_CNTL(i), base;
    uint32_t cntl = store_get(s, SP_MMIO, r), dim = 1u << MIN(cntl >> 1 & 31, 24), rptr, wptr, inizio, giri = 0;
    unsigned vmid = cntl >> 24 & 15;
    const char *nome = i ? "SDMA1" : "SDMA0";
    g_autoptr(GString) g = NULL;
    g_autofree uint32_t *p = NULL;

    base = p_64(store_get(s, SP_MMIO, r + P_(1)), store_get(s, SP_MMIO, r + P_(2)) & 0xFFFFFF) << 8;
    if (!(cntl & 1) || (store_get(s, SP_MMIO, P_(0x3412 + i * 0x200)) & 1)) {
        return false;                           /* anello spento o microprocessore fermo (F32_CNTL.HALT) */
    }
    rptr = store_get(s, SP_MMIO, r + P_(3)) / 4 & (dim - 1);
    wptr = store_get(s, SP_MMIO, r + P_(4)) / 4 & (dim - 1);
    if (rptr == wptr) {
        return false;
    }
    g = g_string_new(NULL);
    p = g_new0(uint32_t, 0x4001);
    inizio = rptr;
    while (rptr != wptr && giri++ < 1000000) {
        uint32_t resto = (wptr - rptr) & (dim - 1), n = MIN(resto, 16), fatte;
        for (uint32_t k = 0; k < 16; k++) {
            p[k] = k < n ? p_mem_r32(s, vmid, base + ((rptr + k) & (dim - 1)) * 4ull) : 0;
        }
        if ((p[0] & 0xFF) == 2) {               /* WRITE: anche i dati */
            n = MIN(MIN((p[3] & 0x3FFFFF) + 4, resto), 0x4000);
            for (uint32_t k = 16; k < n; k++) {
                p[k] = p_mem_r32(s, vmid, base + ((rptr + k) & (dim - 1)) * 4ull);
            }
        }
        fatte = p_sdma_pacchetto(s, i, vmid, p, 0);
        if (!fatte) {
            p_attesa_dice(s, 1 + i, nome, p_64(p[1], p[2]), p[3], p[4]);
            break;
        }
        s->motore_fermo[1 + i] = false;
        if (fatte == UINT32_MAX) {
            SAY("motore %s: pacchetto %u.%u non simulato, resto dell'anello saltato", nome, p[0] & 0xFF, p[0] >> 8 & 0xFF);
            rptr = wptr;
            break;
        }
        if (g->len < 200) {
            g_string_append_printf(g, " %u", p[0] & 0xFF);
        }
        rptr = (rptr + MIN(fatte, resto)) & (dim - 1);
    }
    if (rptr == inizio) {
        return false;
    }
    store_set(s, SP_MMIO, r + P_(3), rptr * 4);
    if (cntl & 0x1000) {                        /* RPTR_WRITEBACK_ENABLE */
        p_mem_w32(s, vmid, p_64(store_get(s, SP_MMIO, r + P_(9)), store_get(s, SP_MMIO, r + P_(8))), rptr * 4);
    }
    p_motore_dice(s, nome, inizio * 4, rptr * 4, g);
    return true;
}

static void p_motori(HmlAmd *s)
{
    if (s->guasto == 1) {
        if (!s->guasto_detto) {
            s->guasto_detto = true;
            SAY("GUASTO 1 in atto: lavoro nuovo per i motori, non eseguito [%.0f s]", qemu_clock_get_ms(QEMU_CLOCK_VIRTUAL) / 1000.0);
        }
        return;
    }
    if (s->motore_dentro) {
        return;                                 /* un pacchetto che scrive un registro dei motori */
    }
    s->motore_dentro = true;
    for (int giro = 0; giro < 16; giro++) {     /* un motore può aspettare un altro: si rifà finché qualcosa va avanti */
        bool avanti = p_cp_corri(s);
        avanti |= p_sdma_corri(s, 0);
        avanti |= p_sdma_corri(s, 1);
        for (int q = 0; q < 64; q++) {
            avanti |= p_coda_corri(s, q);
        }
        if (!avanti) {
            break;
        }
    }
    s->motore_dentro = false;
}

static void p_motori_scritto(HmlAmd *s, uint64_t off, uint32_t v)
{
    if (off == P_CP_RB0_BASE) {
        s->cp_rptr = 0;
        store_set(s, SP_MMIO, P_CP_RB0_RPTR, 0);
    } else if (off == P_CP_RB0_CNTL && v >> 31) {               /* RB_RPTR_WR_ENA */
        s->cp_rptr = store_get(s, SP_MMIO, P_(0x3042));
        store_set(s, SP_MMIO, P_CP_RB0_RPTR, s->cp_rptr);
    } else if (off == P_CP_RB0_WPTR || off == P_CP_ME_CNTL || off == P_(HQD_WPTR) || off == P_(HQD_ACTIVE) ||
               off == P_(0x208D)) {                             /* anche le code di calcolo e CP_MEC_CNTL */
        p_motori(s);
    } else if (off == P_SRBM_GFX_CNTL) {
        p_hqd_scegli(s, v);
    }
    for (int i = 0; i < 2; i++) {
        if (off == P_SDMA_RB_CNTL(i) || off == P_SDMA_RB_CNTL(i) + P_(4) || off == P_(0x3412 + i * 0x200)) {
            p_motori(s);
        }
    }
}

/* dce_11_2_d.h, numeri di registro del DIG0; gli altri a passi di 0x100 (il DIG6 a 0x5400) */
#define P_DIG_FE        0x4a00
#define P_DIG_BE        0x4a47
#define P_DIG_BE_EN     0x4a48
#define P_HDMI_CONTROL  0x4a09

/* Che cosa mostrerebbe ogni CRTC acceso: misure e quanti punti accesi. Solo numeri: l'immagine non esce da qui. */
static void p_schermo(HmlAmd *s)
{
    for (int i = 0; i < 6; i++) {
        uint64_t b = p_crtc[i], sup;
        uint32_t cntl, larg, alt, pitch, byte, punti = 0, accesi = 0, h = 2166136261u;
        g_autofree uint8_t *riga = NULL;
        if (!(store_get(s, SP_MMIO, P_(0x1B9C + b)) & 1)) {
            continue;
        }
        cntl = store_get(s, SP_MMIO, P_(0x1A01 + b));
        sup = p_64(store_get(s, SP_MMIO, P_(0x1A04 + b)) & ~0xFFu, store_get(s, SP_MMIO, P_(0x1A07 + b)) & 0xFF);
        larg = store_get(s, SP_MMIO, P_(0x1A0D + b)) & 0x7FFF;
        alt = store_get(s, SP_MMIO, P_(0x1A0E + b)) & 0x7FFF;
        pitch = store_get(s, SP_MMIO, P_(0x1A06 + b)) & 0x7FFF;
        byte = 1u << (cntl & 3);
        riga = g_malloc0((larg + 1) * byte);
        for (uint32_t y = 0; larg && pitch && y < alt; y += 4) {
            if (!p_mem(s, 0, sup + (uint64_t)y * pitch * byte, riga, larg * byte, false)) {
                break;
            }
            for (uint32_t x = 0; x < larg; x += 5) {
                uint32_t colore = 0;
                memcpy(&colore, riga + x * byte, MIN(byte, 3));         /* senza la trasparenza */
                punti++;
                accesi += colore != 0;
                h = (h ^ colore) * 16777619u;
            }
        }
        SAY("schermo CRTC%d: %ux%u, pitch %u, %u byte per punto, disposizione %u, superficie %#" PRIx64 ", %s%s; punti accesi "
            "%.1f%%, %s dall'ultima volta [%.0f s]", i, larg, alt, pitch, byte, cntl >> 20 & 15, sup,
            store_get(s, SP_MMIO, P_(0x1A00 + b)) & 1 ? "superficie accesa" : "superficie spenta",
            store_get(s, SP_MMIO, P_(0x1B9D + b)) & 0x100 ? ", oscurato" : "", punti ? 100.0 * accesi / punti : 0,
            h == s->schermo_h[i] ? "uguale" : "cambiato", qemu_clock_get_ms(QEMU_CLOCK_VIRTUAL) / 1000.0);
        s->schermo_h[i] = h;
    }
    for (int i = 0; i < 7; i++) {               /* uscite digitali accese: quale CRTC prendono e il segnale */
        uint32_t b = i < 6 ? i * 0x100 : 0xA00, en = store_get(s, SP_MMIO, P_(P_DIG_BE_EN + b));
        if (en & 1) {
            SAY("schermo, uscita DIG%d accesa: FE_CNTL %#x (CRTC %u), BE_CNTL %#x, BE_EN_CNTL %#x, HDMI_CONTROL %#x", i,
                store_get(s, SP_MMIO, P_(P_DIG_FE + b)), store_get(s, SP_MMIO, P_(P_DIG_FE + b)) & 7,
                store_get(s, SP_MMIO, P_(P_DIG_BE + b)), en, store_get(s, SP_MMIO, P_(P_HDMI_CONTROL + b)));
        }
    }
}

/* Lavori arrivati al CP, per contesto: ogni 30 s, solo se è cambiato qualcosa. Disegni e calcoli sono contati e basta. */
static void p_contesti(HmlAmd *s)
{
    g_autoptr(GString) g = g_string_new(NULL);
    uint64_t somma = 0;
    for (int i = 0; i < 16; i++) {
        if (s->vm_ib[i] || s->vm_disegni[i] || s->vm_calcoli[i]) {
            g_string_append_printf(g, " [%d: IB %" PRIu64 ", disegni %" PRIu64 ", calcoli %" PRIu64 "]", i, s->vm_ib[i],
                                   s->vm_disegni[i], s->vm_calcoli[i]);
        }
        somma += s->vm_ib[i] + s->vm_disegni[i] + s->vm_calcoli[i];
    }
    if (somma != s->vm_somma) {
        s->vm_somma = somma;
        SAY("motore CP, per contesto:%s; copie del CP %" PRIu64 ", copie SDMA %" PRIu64 ", riempimenti SDMA %" PRIu64 " [%.0f s]",
            g->str, s->cp_op[0x50], s->sdma_op[1], s->sdma_op[11], qemu_clock_get_ms(QEMU_CLOCK_VIRTUAL) / 1000.0);
    }
}

static void p_motori_riepilogo(HmlAmd *s)
{
    g_autoptr(GString) g = g_string_new(NULL);
    for (int k = 0; k < 2; k++) {
        const uint64_t *c = k ? s->sdma_op : s->cp_op;
        g_string_truncate(g, 0);
        for (int i = 0; i < 256; i++) {
            if (c[i]) {
                g_string_append_printf(g, " %02x=%" PRIu64, i, c[i]);
            }
        }
        SAY("motore %s, pacchetti eseguiti:%s", k ? "SDMA" : "CP", g->len ? g->str : " nessuno");
    }
    SAY("motore CP, disegni e calcoli contati e non eseguiti: %" PRIu64 "; copie SDMA a piastrelle non eseguite: %" PRIu64,
        s->disegni, s->sdma_piastrelle);
    for (int q = 0; q < 64; q++) {
        if (s->hqd_fatti[q] || (p_hqd(s, q, HQD_ACTIVE) & 1)) {
            SAY("motore MEC %d.%d.%d: %" PRIu64 " pacchetti, %s, letto %#x, scritto %#x%s", q / 32 + 1, q / 8 % 4, q % 8,
                s->hqd_fatti[q], p_hqd(s, q, HQD_ACTIVE) & 1 ? "accesa" : "spenta", p_hqd(s, q, 0x324F), p_hqd(s, q, HQD_WPTR),
                s->motore_fermo[3 + q] ? ", FERMA su un'attesa" : "");
        }
    }
}

/* Doorbell: il driver ci scrive per dire a un motore che c'è lavoro nuovo. Si contano. */
static uint64_t db_read(void *opaque, hwaddr addr, unsigned size)
{
    HmlAmd *s = opaque;
    uint32_t v = store_get(s, SP_DB, addr & ~3ull);
    note(s, SP_DB, 'R', addr, v);
    return v;
}

static void db_write(void *opaque, hwaddr addr, uint64_t val, unsigned size)
{
    HmlAmd *s = opaque;
    store_set(s, SP_DB, addr & ~3ull, val);
    note(s, SP_DB, 'W', addr, val);
    if (s->db_logged < 200) {
        s->db_logged++;
        SAY("doorbell %#" PRIx64 " <- %#" PRIx64, (uint64_t)addr, val);
    }
    if (s->polaris) {
        uint32_t d = store_get(s, SP_MMIO, P_(0x3059));         /* CP_RB_DOORBELL_CONTROL: EN bit 30 */
        if ((d & 0x40000000) && addr == (d & 0x7FFFFC)) {
            store_set(s, SP_MMIO, P_CP_RB0_WPTR, val);
            p_motori(s);
        }
        for (int q = 0; q < 64; q++) {          /* code di calcolo e KIQ: il valore è il puntatore, in parole */
            d = p_hqd(s, q, HQD_DOORBELL);
            if ((p_hqd(s, q, HQD_ACTIVE) & 1) && (d & 0x40000000) && addr == (d & 0x7FFFFC)) {
                p_hqd_metti(s, q, HQD_WPTR, val);
                p_motori(s);
                break;
            }
        }
        for (int i = 0; i < 2; i++) {
            d = store_get(s, SP_MMIO, P_SDMA_RB_CNTL(i) + P_(0x12));    /* SDMAn_GFX_DOORBELL: ENABLE bit 28 */
            if ((d & 0x10000000) && addr == (uint64_t)(d & 0x1FFFFF) * 4) {
                store_set(s, SP_MMIO, P_SDMA_RB_CNTL(i) + P_(4), val);
                p_motori(s);
            }
        }
    }
}

static const MemoryRegionOps db_ops = {
    .read = db_read,
    .write = db_write,
    .endianness = DEVICE_LITTLE_ENDIAN,
    .valid = { .min_access_size = 4, .max_access_size = 8 },
};

/* BAR4, porte I/O: come sulla scheda vera, 0 = MM_INDEX e 4 = MM_DATA. */
static uint64_t io_read(void *opaque, hwaddr addr, unsigned size)
{
    HmlAmd *s = opaque;
    if (addr == 4) {
        return reg_read(s, SP_MMIO, MM_DATA);
    }
    note(s, SP_IO, 'R', addr, 0);
    return addr == 0 ? (uint32_t)s->mm_index : 0;
}

static void io_write(void *opaque, hwaddr addr, uint64_t val, unsigned size)
{
    HmlAmd *s = opaque;
    if (addr == 0 || addr == 4) {
        reg_write(s, SP_MMIO, addr, val);
        return;
    }
    note(s, SP_IO, 'W', addr, val);
}

static const MemoryRegionOps io_ops = {
    .read = io_read,
    .write = io_write,
    .endianness = DEVICE_LITTLE_ENDIAN,
    .valid = { .min_access_size = 1, .max_access_size = 4 },
    .impl = { .min_access_size = 4, .max_access_size = 4 },
};

/* --- riepiloghi -------------------------------------------------------------------------------------------- */
typedef struct Top {
    uint64_t k;
    uint32_t n, last;
} Top;

static void top_insert(Top *t, int n, uint64_t k, uint32_t c, uint32_t last)
{
    if (!c || c <= t[n - 1].n) {
        return;
    }
    int i = n - 1;
    while (i > 0 && t[i - 1].n < c) {
        t[i] = t[i - 1];
        i--;
    }
    t[i] = (Top){ k, c, last };
}

static void summary(HmlAmd *s, bool all, const char *when)
{
    enum { NR = 12, NW = 8 };
    Top tr[NR] = { 0 }, tw[NW] = { 0 };
    GHashTableIter it;
    gpointer kp, vp;
    g_hash_table_iter_init(&it, s->cnt);
    while (g_hash_table_iter_next(&it, &kp, &vp)) {
        Cnt *c = vp;
        uint64_t k = *(uint64_t *)kp;
        top_insert(tr, NR, k, all ? c->r : c->r - c->rp, c->last);
        top_insert(tw, NW, k, all ? c->w : c->w - c->wp, c->last);
        c->rp = c->r;
        c->wp = c->w;
    }
    GString *g = g_string_new(NULL);
    for (int sp = 0; sp < SP_N; sp++) {
        uint64_t r = s->total[sp][0] - (all ? 0 : s->total_prev[sp][0]);
        uint64_t w = s->total[sp][1] - (all ? 0 : s->total_prev[sp][1]);
        if (r || w) {
            g_string_append_printf(g, " %c=%" PRIu64 "/%" PRIu64, sp_name[sp], r, w);
        }
    }
    SAY("riepilogo %s: letture/scritture%s; registri diversi %u", when, g->len ? g->str : " nessuna",
        g_hash_table_size(s->cnt));
    g_string_truncate(g, 0);
    for (int i = 0; i < NR && tr[i].n; i++) {
        int sp = tr[i].k >> 48;
        uint64_t off = tr[i].k & 0xFFFFFFFFFFFFull;
        g_string_append_printf(g, " %c%" PRIx64 "%s%s=%u(%08x)", sp_name[sp], off, *reg_name(s, sp, off) ? ":" : "",
                               reg_name(s, sp, off), tr[i].n, tr[i].last);
    }
    SAY("  più letti:%s", g->len ? g->str : " nessuno");
    g_string_truncate(g, 0);
    for (int i = 0; i < NW && tw[i].n; i++) {
        int sp = tw[i].k >> 48;
        uint64_t off = tw[i].k & 0xFFFFFFFFFFFFull;
        g_string_append_printf(g, " %c%" PRIx64 "%s%s=%u(%08x)", sp_name[sp], off, *reg_name(s, sp, off) ? ":" : "",
                               reg_name(s, sp, off), tw[i].n, tw[i].last);
    }
    SAY("  più scritti:%s", g->len ? g->str : " nessuno");
    g_string_truncate(g, 0);
    unsigned n = MIN(s->last_pos, NLAST);
    for (unsigned i = s->last_pos - n; i < s->last_pos; i++) {
        Last *l = &s->last[i % NLAST];
        g_string_append_printf(g, " %c%c%" PRIx64 "=%x", l->rw, sp_name[l->sp], l->off, l->val);
    }
    SAY("  ultimi accessi:%s", g->len ? g->str : " nessuno");
    g_string_free(g, true);
    memcpy(s->total_prev, s->total, sizeof(s->total));
}

static void tick(void *opaque)
{
    HmlAmd *s = opaque;
    s->ticks++;
    if (s->cfg_reads != s->cfg_reads_prev) {    /* chi legge lo spazio PCI (firmware, IOPCIFamily, driver) e quando */
        SAY("pci: %" PRIu64 " letture dello spazio PCI fino a %u s", s->cfg_reads - s->cfg_reads_prev, s->ticks * 30);
        s->cfg_reads_prev = s->cfg_reads;
    }
    if (s->rom_reads != s->rom_reads_prev) {
        SAY("rom: %" PRIu64 " letture fino a %u s (in tutto %" PRIu64 ", da %#x a %#x)", s->rom_reads - s->rom_reads_prev,
            s->ticks * 30, s->rom_reads, s->rom_lo, s->rom_hi);
        s->rom_reads_prev = s->rom_reads;
    }
    if (s->polaris) {
        p_schermo(s);
        p_contesti(s);
    }
    if (memcmp(s->total, s->total_prev, sizeof(s->total))) {
        char when[32];
        snprintf(when, sizeof(when), "%us (ultimi 30 s)", s->ticks * 30);
        summary(s, false, when);
    }
    timer_mod(s->timer, qemu_clock_get_ms(QEMU_CLOCK_VIRTUAL) + 30000);
}

static void at_exit(Notifier *n, void *data)
{
    HmlAmd *s = container_of(n, HmlAmd, exit_notifier);
    summary(s, true, "finale (dall'avvio)");
    if (s->polaris) {
        p_schermo(s);
        p_motori_riepilogo(s);
    }
    for (int i = 0; i < 256; i++) {
        if (s->ih_eventi[i]) {
            SAY("interruzioni con sorgente %d: %" PRIu64, i, s->ih_eventi[i]);
        }
    }
}

/* --- spazio PCI ------------------------------------------------------------------------------------------- */
static uint32_t cfg_read(PCIDevice *d, uint32_t addr, int len)
{
    HML_AMD(d)->cfg_reads++;
    return pci_default_read_config(d, addr, len);
}

static void cfg_write(PCIDevice *d, uint32_t addr, uint32_t val, int len)
{
    HmlAmd *s = HML_AMD(d);
    pci_default_write_config(d, addr, val, len);
    if (s->cfg_logged < 300) {
        s->cfg_logged++;
        SAY("pci scrittura %#04x (%d byte) <- %#x [%.1f s]", addr, len, val,
            qemu_clock_get_ms(QEMU_CLOCK_VIRTUAL) / 1000.0);
    }
}

static void hml_amd_realize(PCIDevice *dev, Error **errp)
{
    HmlAmd *s = HML_AMD(dev);
    Object *obj = OBJECT(dev);

    s->hqd_ora = 64;
    s->coda = -1;
    /* modello: i valori lasciati a 0 nelle proprietà prendono quelli del modello */
    const char *m = s->modello && *s->modello ? s->modello : "navi21";
    bool rx570 = !strcmp(m, "rx570");
    if (!strcmp(m, "navi21") || !strcmp(m, "navi")) {
        s->polaris = false;
        s->device_id = 0x73BF;
        s->revision = s->revision ? s->revision : 0xC1;          /* RX 6800 XT (la 6900 XT è C0, la 6800 C3) */
        s->subsys_vendor = s->subsys_vendor ? s->subsys_vendor : 0x1DA2;    /* Sapphire */
        s->subsys_id = s->subsys_id ? s->subsys_id : 0xE438;    /* Nitro+ RX 6800 XT */
        s->memsize_mb = s->memsize_mb ? s->memsize_mb : 16384;  /* 16 GB */
        s->mmio_kb = s->mmio_kb ? s->mmio_kb : 1024;
    } else if (!strcmp(m, "polaris") || !strcmp(m, "rx580") || rx570) {
        s->polaris = true;
        s->device_id = 0x67DF;
        s->revision = s->revision ? s->revision : rx570 ? 0xEF : 0xE7;
        s->subsys_vendor = s->subsys_vendor ? s->subsys_vendor : 0x1DA2;
        s->subsys_id = s->subsys_id ? s->subsys_id : rx570 ? 0xE343 : 0xE366;
        s->memsize_mb = s->memsize_mb ? s->memsize_mb : rx570 ? 4096 : 8192;
        s->mmio_kb = s->mmio_kb ? s->mmio_kb : 256;             /* BAR5 di Polaris: 256 KB */
    } else {
        error_setg(errp, "hml-amd: modello %s sconosciuto (navi21, polaris, rx580, rx570)", m);
        return;
    }
    if (s->mmio_kb < (s->polaris ? 256 : 512) || (s->mmio_kb & (s->mmio_kb - 1))) {
        error_setg(errp, "hml-amd: mmio-kb deve essere una potenza di 2 da %u in su", s->polaris ? 256 : 512);
        return;
    }
    pci_config_set_vendor_id(dev->config, 0x1002);
    pci_config_set_device_id(dev->config, s->device_id);
    pci_config_set_class(dev->config, PCI_CLASS_DISPLAY_VGA);
    pci_set_byte(dev->config + PCI_REVISION_ID, s->revision);
    pci_set_word(dev->config + PCI_SUBSYSTEM_VENDOR_ID, s->subsys_vendor);
    pci_set_word(dev->config + PCI_SUBSYSTEM_ID, s->subsys_id);
    pci_set_byte(dev->config + PCI_INTERRUPT_PIN, 1);

    s->regs = g_new0(uint32_t, s->mmio_kb * KiB / 4);
    s->ind = g_hash_table_new_full(g_int64_hash, g_int64_equal, g_free, NULL);
    s->cnt = g_hash_table_new_full(g_int64_hash, g_int64_equal, g_free, g_free);
    if (!s->polaris) {
        s->regs[MP1_C2PMSG_90 / 4] = 1; /* la SMU ha risposto «OK» all'ultimo messaggio (stato dopo il VBIOS) */
    } else {
        /* Polaris: stato «dopo il VBIOS» (valori iniziali, il driver li può riscrivere) */
        s->regs[P_SMC_RESP_0 / 4] = 1;                  /* la SMC ha risposto «OK» all'ultimo messaggio */
        s->regs[P_BIOS_SCRATCH_7 / 4] = 0x200;          /* ATOM_S7_ASIC_INIT_COMPLETE */
        s->regs[P_MC_SEQ_MISC0 / 4] = 0x50000080;       /* GDDR5, addestramento finito */
        s->regs[P_MC_SEQ_SUP_CNTL / 4] = 1;             /* firmware del controller di memoria in funzione */
        s->sclk = rx570 ? 30000 : 134000;
        s->mclk = rx570 ? 30000 : 200000;               /* RX 570: orologi d'avvio, 300 e 300 MHz */
        s->regs[P_MC_ARB_RAMCFG / 4] = rx570 ? 0x60A2 : 0x100;  /* RX 570: 16 banchi, canali da 32 bit; 580: da 64 */
        s->regs[P_MC_SHARED_CHMAP / 4] = (rx570 ? 3 : 2) << 12; /* NOOFCHAN 3 = 8 canali, 2 = 4: sempre 256 bit */
        if (rx570) {
            s->regs[P_MC_SEQ_MISC0 / 4] |= 0x600;       /* memoria Hynix */
            s->regs[P_CC_GC_SHADER_ARRAY / 4] = 0x01000000;     /* una CU spenta su 9: 32 in tutto (4 SE da 8) */
        }
        /* VRAM a 0xF400000000 come la mette il VBIOS (amdgpu: FB_BASE e FB_TOP in unità di 16 MB) */
        s->regs[P_MC_VM_FB_LOCATION / 4] = ((0xF400 + s->memsize_mb / 16 - 1) << 16) | 0xF400;
        s->regs[P_GB_ADDR_CONFIG / 4] = 0x22011003;     /* valore «golden» di Polaris 10 in gfx_v8_0.c */
        /* divisori del DFS di DISPCLK e DPREFCLK diversi da 0 (valori d'esempio, non letti da una scheda vera) */
        s->regs[P_DENTIST_DISPCLK / 4] = (0x3C << 24) | (0x3C << 8) | 0x3C;
        /* SMC: intestazione finta del firmware a 0x20000 (SMU74_Firmware_Header), solo versione e indirizzi */
        store_set(s, SP_SMC, SMC_FW_HEADER + 0x14, 0x00182600);         /* Version */
        store_set(s, SP_SMC, SMC_FW_HEADER + 0x18, 0x100);              /* HeaderSize */
        store_set(s, SP_SMC, SMC_FW_HEADER + 0x2C, SMC_FW_HEADER + 0x400);  /* Rtos */
        store_set(s, SP_SMC, SMC_FW_HEADER + 0x30, SMC_SOFT_REGS);      /* SoftRegisters */
        store_set(s, SP_SMC, SMC_FW_HEADER + 0x34, 0x30000);            /* DpmTable */
        store_set(s, SP_SMC, SMC_FW_HEADER + 0x38, 0x33000);            /* FanTable */
        store_set(s, SP_SMC, SMC_FW_HEADER + 0x3C, 0x33400);            /* CacConfigTable */
        store_set(s, SP_SMC, SMC_FW_HEADER + 0x40, 0x33800);            /* CacStatusTable */
        store_set(s, SP_SMC, SMC_FW_HEADER + 0x44, 0x34000);            /* mcRegisterTable */
        store_set(s, SP_SMC, SMC_FW_HEADER + 0x48, 0x36000);            /* mcArbDramTimingTable */
        store_set(s, SP_SMC, SMC_FW_HEADER + 0x4C, 0x36800);            /* PmFuseTable */
        store_set(s, SP_SMC, SMC_FW_HEADER + 0x50, 0x37000);            /* Globals */
        store_set(s, SP_SMC, SMC_FW_HEADER + 0x54, 0x37800);            /* ClockStretcherTable */
        store_set(s, SP_SMC, SMC_FW_HEADER + 0x58, 0x37C00);            /* VftTable */
        store_set(s, SP_SMC, SMC_FW_HEADER + 0x60, 0x38000);            /* AvfsTable */
        store_set(s, SP_SMC, SMC_SOFT_REGS, 2700);                      /* RefClockFrequency: 27 MHz (10 kHz) */
        store_set(s, SP_SMC, SMC_CG_MULT_THERMAL, 45 << 9);             /* 45 gradi */
        /* linee DDC: connettore n = HPD n+1 = DDC n+1, salvo monitor-ddc (nelle schede vere i numeri sono diversi) */
        for (int i = 0; i < 6; i++) {
            g_autofree char *nome = g_strdup_printf("hml-amd-ddc%d", i + 1);
            I2CBus *bus = i2c_init_bus(DEVICE(s), nome);
            bitbang_i2c_init(&s->ddc[i], bus);
            s->ddc_bus[i] = bus;
            if (((s->ddc_mask ? s->ddc_mask : s->hpd_mask) >> i) & 1) {
                I2CSlave *mon = i2c_slave_new(TYPE_HML_AMD_MONITOR, 0x50);
                HML_AMD_MONITOR(mon)->linea = i;
                i2c_slave_realize_and_unref(mon, bus, &error_abort);
            }
        }
    }

    memory_region_init_ram(&s->vram, obj, "hml-amd-vram", (uint64_t)s->vram_mb * MiB, &error_fatal);
    memory_region_init_io(&s->doorbell, obj, &db_ops, s, "hml-amd-doorbell", DOORBELL_SIZE);
    memory_region_init_io(&s->io, obj, &io_ops, s, "hml-amd-io", IO_SIZE);
    memory_region_init_io(&s->mmio, obj, &mmio_ops, s, "hml-amd-mmio", s->mmio_kb * KiB);
    /* come la scheda vera BAR0 e BAR2 sono a 64 bit; con bar64=off a 32 bit, così il firmware li mette sotto 4 GB */
    uint8_t t64 = s->bar64 ? PCI_BASE_ADDRESS_MEM_TYPE_64 : 0;
    pci_register_bar(dev, 0, PCI_BASE_ADDRESS_SPACE_MEMORY | t64 | PCI_BASE_ADDRESS_MEM_PREFETCH, &s->vram);
    pci_register_bar(dev, 2, PCI_BASE_ADDRESS_SPACE_MEMORY | t64 | PCI_BASE_ADDRESS_MEM_PREFETCH, &s->doorbell);
    pci_register_bar(dev, 4, PCI_BASE_ADDRESS_SPACE_IO, &s->io);
    pci_register_bar(dev, 5, PCI_BASE_ADDRESS_SPACE_MEMORY, &s->mmio);

    if (s->vbios_file && *s->vbios_file) {
        gchar *buf;
        gsize len;
        GError *err = NULL;
        if (!g_file_get_contents(s->vbios_file, &buf, &len, &err)) {
            error_setg(errp, "hml-amd: vbios %s: %s", s->vbios_file, err->message);
            g_error_free(err);
            return;
        }
        /* almeno rom-kb (256 KB): con 128 KB o meno IOPCIFamily mette la ROM a 0xA0000, dove in QEMU risponde la
         * memoria della VGA standard e il driver non la legge mai (run 51270804272) */
        s->rom_size = pow2ceil(MAX(len, (gsize)s->rom_kb * KiB));
        s->rom = g_malloc0(s->rom_size);
        memcpy(s->rom, buf, len);
        g_free(buf);
        memory_region_init_io(&s->rom_mr, obj, &rom_ops, s, "hml-amd-rom", s->rom_size);
        pci_register_bar(dev, PCI_ROM_SLOT, PCI_BASE_ADDRESS_SPACE_MEMORY, &s->rom_mr);
    }
    if (pci_pm_init(dev, 0x50, errp) < 0) {
        return;
    }
    if (pci_bus_is_express(pci_get_bus(dev))) {
        if (pcie_endpoint_cap_init(dev, s->polaris ? 0x58 : 0x64) < 0) {
            error_setg(errp, "hml-amd: capacità PCI Express non creata");
            return;
        }
    } else {
        dev->cap_present &= ~QEMU_PCI_CAP_EXPRESS;
    }
    if (msi_init(dev, 0xA0, 1, true, false, errp) < 0) {
        return;
    }
    s->alta = mmap(NULL, (uint64_t)s->memsize_mb * MiB, PROT_READ | PROT_WRITE,
                   MAP_PRIVATE | MAP_ANONYMOUS | MAP_NORESERVE, -1, 0);
    if (s->alta == MAP_FAILED) {
        s->alta = NULL;
        SAY("VRAM oltre il BAR0 non disponibile (mmap): si legge 0");
    }
    s->timer = timer_new_ms(QEMU_CLOCK_VIRTUAL, tick, s);
    timer_mod(s->timer, qemu_clock_get_ms(QEMU_CLOCK_VIRTUAL) + 30000);
    if (s->polaris) {
        s->vblank = timer_new_ns(QEMU_CLOCK_VIRTUAL, p_vblank, s);
        timer_mod_ns(s->vblank, P_CRTC_NS);
    }
    s->exit_notifier.notify = at_exit;
    qemu_add_exit_notifier(&s->exit_notifier);
    SAY("1002:%04X pronta (%s; sottosistema %04X:%04X, revisione %02X): VRAM %u MB nel BAR0 (%u MB "
        "dichiarati), registri %u KB nel BAR5, PCI Express %s, ROM %s", s->device_id,
        !s->polaris ? "Navi 21, RX 6800 XT" : rx570 ? "Polaris 20, RX 570" : "Polaris 20, RX 580",
        s->subsys_vendor, s->subsys_id, s->revision,
        s->vram_mb, s->memsize_mb, s->mmio_kb, pci_bus_is_express(pci_get_bus(dev)) ? "sì" : "no",
        s->rom ? s->vbios_file : dev->romfile && *dev->romfile ? dev->romfile : "nessuna");
}

static void hml_amd_exit(PCIDevice *dev)
{
    HmlAmd *s = HML_AMD(dev);
    timer_free(s->timer);
    if (s->vblank) {
        timer_free(s->vblank);
    }
    notifier_remove(&s->exit_notifier);
    msi_uninit(dev);
    g_free(s->regs);
    g_free(s->rom);
    g_hash_table_destroy(s->ind);
    if (s->alta) {
        munmap(s->alta, (uint64_t)s->memsize_mb * MiB);
    }
    g_hash_table_destroy(s->cnt);
}

static const Property hml_amd_properties[] = {
    DEFINE_PROP_UINT32("vram-mb", HmlAmd, vram_mb, 256),        /* grandezza del BAR0 */
    /* le proprietà a 0 prendono il valore del modello (realize): Navi 21 16 GB, 1 MB di registri, Sapphire 1DA2:E438,
     * revisione C1; Polaris 8 GB (RX 570: 4 GB), 256 KB di registri, 1DA2:E366 (RX 570: 1DA2:E343), revisione E7 (EF) */
    DEFINE_PROP_UINT32("memsize-mb", HmlAmd, memsize_mb, 0),   /* VRAM dichiarata (RCC_CONFIG_MEMSIZE o CONFIG_MEMSIZE) */
    DEFINE_PROP_UINT32("mmio-kb", HmlAmd, mmio_kb, 0),
    DEFINE_PROP_UINT32("righe", HmlAmd, log_max, 3000),
    DEFINE_PROP_UINT32("sub-vendor", HmlAmd, subsys_vendor, 0),
    DEFINE_PROP_UINT32("sub-id", HmlAmd, subsys_id, 0),
    DEFINE_PROP_UINT32("revisione", HmlAmd, revision, 0),
    DEFINE_PROP_STRING("modello", HmlAmd, modello),                  /* navi21 (predefinito), polaris = rx580, rx570 */
    DEFINE_PROP_UINT32("monitor", HmlAmd, hpd_mask, 0),              /* Polaris: connettori con un monitor acceso (bit n: HPD e EDID su DDC n+1) */
    DEFINE_PROP_UINT32("monitor-ddc", HmlAmd, ddc_mask, 0),          /* linee DDC con il monitor, se diverse da `monitor` */
    DEFINE_PROP_UINT32("guasto", HmlAmd, guasto, 0),
    DEFINE_PROP_BOOL("rom-privata", HmlAmd, rom_privata, false),     /* vbios vero: nessun suo valore nel registro */
    DEFINE_PROP_UINT32("rev-interna", HmlAmd, strap_rev, 1),         /* Polaris: PCIE_EFUSE4 (rev_id di amdgpu) */
    DEFINE_PROP_BOOL("bar64", HmlAmd, bar64, true),
    DEFINE_PROP_STRING("vbios", HmlAmd, vbios_file),
    DEFINE_PROP_UINT32("rom-kb", HmlAmd, rom_kb, 256),                /* grandezza minima del BAR della ROM */                 /* ROM d'espansione con le letture registrate */
};

static const VMStateDescription vmstate_hml_amd = {
    .name = "hml-amd",
    .unmigratable = 1,
};

static void hml_amd_class_init(ObjectClass *klass, const void *data)
{
    DeviceClass *dc = DEVICE_CLASS(klass);
    PCIDeviceClass *k = PCI_DEVICE_CLASS(klass);

    k->vendor_id = 0x1002;
    k->device_id = 0x73BF;
    k->class_id = PCI_CLASS_DISPLAY_VGA;
    k->realize = hml_amd_realize;
    k->exit = hml_amd_exit;
    k->config_write = cfg_write;
    k->config_read = cfg_read;
    dc->vmsd = &vmstate_hml_amd;
    dc->desc = "finta AMD Navi 21 (1002:73BF) o Polaris (1002:67DF, modello=polaris), solo identità e registri, per HackMate-Live";
    device_class_set_props(dc, hml_amd_properties);
    set_bit(DEVICE_CATEGORY_DISPLAY, dc->categories);
}

/* PCI Express dietro una porta PCIe (come la scheda vera), PCI semplice altrimenti: il realize toglie il segno */
static void hml_amd_init(Object *obj)
{
    PCI_DEVICE(obj)->cap_present |= QEMU_PCI_CAP_EXPRESS;
}

static const TypeInfo hml_amd_info = {
    .name = TYPE_HML_AMD,
    .parent = TYPE_PCI_DEVICE,
    .instance_size = sizeof(HmlAmd),
    .instance_init = hml_amd_init,
    .class_init = hml_amd_class_init,
    .interfaces = (const InterfaceInfo[]) {
        { INTERFACE_PCIE_DEVICE },
        { INTERFACE_CONVENTIONAL_PCI_DEVICE },
        { },
    },
};

static void hml_amd_register_types(void)
{
    type_register_static(&hml_amd_monitor_info);
    type_register_static(&hml_amd_info);
}

type_init(hml_amd_register_types)
