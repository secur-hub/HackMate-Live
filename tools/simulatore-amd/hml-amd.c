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
#include "migration/vmstate.h"
#include "system/system.h"

#define TYPE_HML_AMD "hml-amd"
OBJECT_DECLARE_SIMPLE_TYPE(HmlAmd, HML_AMD)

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

enum { SP_MMIO, SP_IND, SP_SMN, SP_DB, SP_IO, SP_N };
static const char sp_name[SP_N] = { 'M', 'I', 'S', 'D', 'P' };

typedef struct Cnt {
    uint32_t r, w, rp, wp;      /* letture e scritture: totale e al riepilogo precedente */
    uint32_t last;              /* ultimo valore visto */
} Cnt;

typedef struct Last {
    uint8_t sp;
    char rw;
    uint64_t off;
    uint32_t val;
} Last;

struct HmlAmd {
    PCIDevice parent_obj;
    MemoryRegion vram, doorbell, mmio, io;
    uint32_t vram_mb, mmio_kb, memsize_mb, log_max, subsys_vendor, subsys_id, revision, rom_kb;
    bool bar64;

    uint32_t *regs;             /* valori del BAR5 */
    GHashTable *ind;            /* registri oltre il BAR5 (indiretti) e SMN: chiave spazio<<48|offset -> valore */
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
    QEMUTimer *timer;
    unsigned ticks;
    Notifier exit_notifier;
};

#define SAY(...) do { fprintf(stderr, "hml-amd: " __VA_ARGS__); fputc('\n', stderr); } while (0)

static uint64_t key(int sp, uint64_t off)
{
    return ((uint64_t)sp << 48) | (off & 0xFFFFFFFFFFFFull);
}

static const char *reg_name(int sp, uint64_t off)
{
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

/* Conta e, a basso volume, scrive l'accesso. */
static void note(HmlAmd *s, int sp, char rw, uint64_t off, uint32_t val)
{
    uint64_t k = key(sp, off);
    Cnt *c = g_hash_table_lookup(s->cnt, &k);
    bool first = !c;
    if (!c) {
        uint64_t *kk = g_new(uint64_t, 1);
        *kk = k;
        c = g_new0(Cnt, 1);
        g_hash_table_insert(s->cnt, kk, c);
    }
    if (rw == 'R') {
        c->r++;
    } else {
        c->w++;
    }
    c->last = val;
    s->total[sp][rw == 'W']++;
    s->last[s->last_pos++ % NLAST] = (Last){ sp, rw, off, val };
    if (s->logged < s->log_max) {
        s->logged++;
        SAY("%c %c %06" PRIx64 " %08x %s", rw, sp_name[sp], off, val, reg_name(sp, off));
    } else if (first && s->first_logged < s->log_max) {
        s->first_logged++;
        SAY("nuovo %c %c %06" PRIx64 " %08x %s", rw, sp_name[sp], off, val, reg_name(sp, off));
    }
}

/* Valori fissi: chi li legge trova sempre questo, qualunque cosa abbia scritto. */
static bool reg_fixed(HmlAmd *s, int sp, uint64_t off, uint32_t *v)
{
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

static uint32_t vram_rw(HmlAmd *s, uint64_t addr, bool write, uint32_t v)
{
    uint8_t *p = memory_region_get_ram_ptr(&s->vram);
    if (addr + 4 > (uint64_t)s->vram_mb * MiB) {
        return 0;               /* oltre il BAR: la VRAM «vera» da 16 GB non c'è */
    }
    if (write) {
        stl_le_p(p + addr, v);
        return v;
    }
    return ldl_le_p(p + addr);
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
    if (s->rom_logged < 400) {
        s->rom_logged++;
        SAY("rom R %05" PRIx64 " (%u byte) = %" PRIx64 " [%.1f s]", (uint64_t)addr, size, v,
            qemu_clock_get_ms(QEMU_CLOCK_VIRTUAL) / 1000.0);
    }
    return v;
}

static void rom_write(void *opaque, hwaddr addr, uint64_t val, unsigned size)
{
    SAY("rom W %05" PRIx64 " <- %" PRIx64 " (ignorata)", (uint64_t)addr, val);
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

/* Lettura e scrittura di un registro (diretto, indiretto o SMN) con le regole speciali. */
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
        SAY("PSP %s <- %#x (anello %#x:%08x, grandezza %#x)", reg_name(sp, off), v,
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
        g_string_append_printf(g, " %c%" PRIx64 "%s%s=%u(%08x)", sp_name[sp], off, *reg_name(sp, off) ? ":" : "",
                               reg_name(sp, off), tr[i].n, tr[i].last);
    }
    SAY("  più letti:%s", g->len ? g->str : " nessuno");
    g_string_truncate(g, 0);
    for (int i = 0; i < NW && tw[i].n; i++) {
        int sp = tw[i].k >> 48;
        uint64_t off = tw[i].k & 0xFFFFFFFFFFFFull;
        g_string_append_printf(g, " %c%" PRIx64 "%s%s=%u(%08x)", sp_name[sp], off, *reg_name(sp, off) ? ":" : "",
                               reg_name(sp, off), tw[i].n, tw[i].last);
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

    if (s->mmio_kb < 512 || (s->mmio_kb & (s->mmio_kb - 1))) {
        error_setg(errp, "hml-amd: mmio-kb deve essere una potenza di 2 da 512 in su");
        return;
    }
    pci_config_set_vendor_id(dev->config, 0x1002);
    pci_config_set_device_id(dev->config, 0x73BF);
    pci_config_set_class(dev->config, PCI_CLASS_DISPLAY_VGA);
    pci_set_byte(dev->config + PCI_REVISION_ID, s->revision);
    pci_set_word(dev->config + PCI_SUBSYSTEM_VENDOR_ID, s->subsys_vendor);
    pci_set_word(dev->config + PCI_SUBSYSTEM_ID, s->subsys_id);
    pci_set_byte(dev->config + PCI_INTERRUPT_PIN, 1);

    s->regs = g_new0(uint32_t, s->mmio_kb * KiB / 4);
    s->ind = g_hash_table_new_full(g_int64_hash, g_int64_equal, g_free, NULL);
    s->cnt = g_hash_table_new_full(g_int64_hash, g_int64_equal, g_free, g_free);
    s->regs[MP1_C2PMSG_90 / 4] = 1;     /* la SMU ha risposto «OK» all'ultimo messaggio (stato dopo il VBIOS) */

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
        if (pcie_endpoint_cap_init(dev, 0x64) < 0) {
            error_setg(errp, "hml-amd: capacità PCI Express non creata");
            return;
        }
    } else {
        dev->cap_present &= ~QEMU_PCI_CAP_EXPRESS;
    }
    if (msi_init(dev, 0xA0, 1, true, false, errp) < 0) {
        return;
    }
    s->timer = timer_new_ms(QEMU_CLOCK_VIRTUAL, tick, s);
    timer_mod(s->timer, qemu_clock_get_ms(QEMU_CLOCK_VIRTUAL) + 30000);
    s->exit_notifier.notify = at_exit;
    qemu_add_exit_notifier(&s->exit_notifier);
    SAY("1002:73BF pronta (Navi 21, RX 6800 XT; sottosistema %04X:%04X, revisione %02X): VRAM %u MB nel BAR0 (%u MB "
        "dichiarati), registri %u KB nel BAR5, PCI Express %s, ROM %s", s->subsys_vendor, s->subsys_id, s->revision,
        s->vram_mb, s->memsize_mb, s->mmio_kb, pci_bus_is_express(pci_get_bus(dev)) ? "sì" : "no",
        s->rom ? s->vbios_file : dev->romfile && *dev->romfile ? dev->romfile : "nessuna");
}

static void hml_amd_exit(PCIDevice *dev)
{
    HmlAmd *s = HML_AMD(dev);
    timer_free(s->timer);
    notifier_remove(&s->exit_notifier);
    msi_uninit(dev);
    g_free(s->regs);
    g_free(s->rom);
    g_hash_table_destroy(s->ind);
    g_hash_table_destroy(s->cnt);
}

static const Property hml_amd_properties[] = {
    DEFINE_PROP_UINT32("vram-mb", HmlAmd, vram_mb, 256),        /* grandezza del BAR0 */
    DEFINE_PROP_UINT32("memsize-mb", HmlAmd, memsize_mb, 16384), /* VRAM dichiarata in RCC_CONFIG_MEMSIZE (16 GB) */
    DEFINE_PROP_UINT32("mmio-kb", HmlAmd, mmio_kb, 1024),
    DEFINE_PROP_UINT32("righe", HmlAmd, log_max, 3000),
    DEFINE_PROP_UINT32("sub-vendor", HmlAmd, subsys_vendor, 0x1DA2), /* Sapphire */
    DEFINE_PROP_UINT32("sub-id", HmlAmd, subsys_id, 0xE438),         /* Nitro+ RX 6800 XT */
    DEFINE_PROP_UINT32("revisione", HmlAmd, revision, 0xC1),         /* RX 6800 XT (la 6900 XT è C0, la 6800 C3) */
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
    dc->desc = "finta AMD Navi 21 (1002:73BF), solo identità e registri, per HackMate-Live";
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
    type_register_static(&hml_amd_info);
}

type_init(hml_amd_register_types)
