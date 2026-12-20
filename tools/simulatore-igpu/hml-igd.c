/*
 * hml-igd: finta grafica integrata Intel di 9ª generazione (Coffee Lake, 8086:3EA5 come la Iris Plus 655 dei
 * NUC8), solo la parte schermo, per provare in macchina virtuale i driver che la accendono (i915 di Linux, i driver
 * di Apple) prima di usarli su un PC vero.
 *
 * Cosa imita:
 *   - lo spazio PCI (BAR0 registri + GGTT, BAR2 apertura), la OpRegion con la tabella video del BIOS (VBT),
 *     esposta dalla scheda stessa in BAR0 (il registro ASLS la indica, come su un PC vero);
 *   - i registri dello schermo che un driver aspetta: power well, PLL, DDI, transcoder, pipe, piani, vblank,
 *     interruzioni (MSI), forcewake, mailbox del pcode;
 *   - i canali AUX (DisplayPort nativo e I2C sopra AUX) e il GMBUS (I2C delle uscite HDMI);
 *   - dietro l'uscita B: un convertitore LSPCON (registri DP++ all'indirizzo I2C 0x40, modo LS o PCON, DPCD in
 *     modo PCON) e un monitor HDMI (EDID);
 *   - il monitor mostra l'immagine solo se il segnale è coerente: LSPCON in LS e sorgente HDMI/DVI, oppure LSPCON in
 *     PCON e sorgente DisplayPort con il collegamento addestrato; altrimenti resta nero e lo dice nel registro.
 * Non imita la parte 3D (anelli di comando, GuC): i driver che la usano la trovano ferma.
 *
 * Riferimenti: il driver i915 di Linux e la sua scheda virtuale GVT-g (drivers/gpu/drm/i915/gvt), WhateverGreen per
 * il convertitore LSPCON. Licenza: GPL-2.0-or-later, come QEMU.
 */
#include "qemu/osdep.h"
#include "qemu/log.h"
#include "qemu/units.h"
#include "qemu/module.h"
#include "qemu/timer.h"
#include "qapi/error.h"
#include "hw/pci/pci_device.h"
#include "hw/pci/msi.h"
#include "hw/core/qdev-properties.h"
#include "hw/display/edid.h"
#include "ui/console.h"
#include "migration/vmstate.h"
#include "qemu/cutils.h"

#define TYPE_HML_IGD "hml-igd"
OBJECT_DECLARE_SIMPLE_TYPE(HmlIgd, HML_IGD)

#define REGS_SIZE      (2 * MiB)
#define BAR0_SIZE      (16 * MiB)
#define GTT_OFFSET     (8 * MiB)
#define GTT_ENTRIES    (GTT_OFFSET / 8)
#define APERTURE_SIZE  (256 * MiB)
#define OPREGION_SIZE  (8 * KiB)
#define OPREGION_OFF   0x7F0000          /* la OpRegion sta in BAR0, fra i registri e la GGTT: ASLS punta qui */
#define STOLEN_SIZE    (64 * MiB)        /* «memoria rubata»: qui il firmware tiene l'immagine dello schermo */
#define FW_MODESET     0x1FFF00          /* registro nostro: il driver UEFI della scheda (gop/) chiede l'uscita accesa */
#define NPORTS 5                       /* A..E */

enum { PORT_A, PORT_B, PORT_C, PORT_D, PORT_E };

/* --- registri (offset del driver i915) ------------------------------------------------------------ */
#define FORCEWAKE_RENDER   0xA278
#define FORCEWAKE_MEDIA    0xA270
#define FORCEWAKE_BLITTER  0xA188
#define FORCEWAKE_ACK_RENDER  0x0D84
#define FORCEWAKE_ACK_MEDIA   0x0D88
#define FORCEWAKE_ACK_BLITTER 0x130044
#define GT_THREAD_STATUS   0x13805C
#define PCODE_MAILBOX      0x138124
#define PCODE_DATA         0x138128
#define PCODE_DATA1        0x13812C
#define SKL_FUSE_STATUS    0x42000
#define MASTER_IRQ         0x44200
#define DE_PIPE_ISR(p)     (0x44400 + 0x10 * (p))
#define DE_PORT_ISR        0x44440
#define DE_MISC_ISR        0x44460
#define PCU_ISR            0x444E0
#define PWR_WELL_CTL1      0x45400
#define PWR_WELL_CTL4      0x4540C
#define DBUF_CTL           0x45008
#define LCPLL1_CTL         0x46010
#define LCPLL2_CTL         0x46014
#define WRPLL_CTL1         0x46040
#define WRPLL_CTL2         0x46060
#define DPLL_STATUS        0x6C060
#define TRANS_DDI_FUNC_CTL(t) (0x60400 + 0x1000 * (t))
#define PIPESRC(p)         (0x6001C + 0x1000 * (p))
#define DDI_BUF_CTL(port)  (0x64000 + 0x100 * (port))
#define DP_TP_CTL(port)    (0x64040 + 0x100 * (port))
#define DP_TP_STATUS(port) (0x64044 + 0x100 * (port))
#define AUX_CTL(port)      (0x64010 + 0x100 * (port))
#define PIPEDSL(p)         (0x70000 + 0x1000 * (p))
#define PIPECONF(p)        (0x70008 + 0x1000 * (p))
#define PIPE_FRMCOUNT(p)   (0x70040 + 0x1000 * (p))
#define PLANE_CTL(p)       (0x70180 + 0x1000 * (p))
#define PLANE_STRIDE(p)    (0x70188 + 0x1000 * (p))
#define PLANE_OFFSET(p)    (0x701A4 + 0x1000 * (p))
#define PLANE_SURF(p)      (0x7019C + 0x1000 * (p))
#define PLANE_SURFLIVE(p)  (0x701AC + 0x1000 * (p))
#define SFUSE_STRAP        0xC2014
#define SDEISR             0xC4000
#define SDEIMR             0xC4004
#define SDEIIR             0xC4008
#define SDEIER             0xC400C
#define SHOTPLUG_CTL       0xC4030
#define GMBUS0             0xC5100
#define GMBUS1             0xC5104
#define GMBUS2             0xC5108
#define GMBUS3             0xC510C
#define GMBUS4             0xC5110
#define GMBUS5             0xC5120

#define AUX_SEND_BUSY  (1u << 31)
#define AUX_DONE       (1u << 30)
#define AUX_INTERRUPT  (1u << 29)
#define AUX_TIME_OUT   (1u << 28)
#define AUX_RX_ERROR   (1u << 25)
#define AUX_SIZE_SHIFT 20
#define AUX_SIZE_MASK  (0x1fu << AUX_SIZE_SHIFT)

#define GMBUS_SW_CLR_INT   (1u << 31)
#define GMBUS_SW_RDY       (1u << 30)
#define GMBUS_CYCLE_WAIT   (1u << 25)
#define GMBUS_CYCLE_INDEX  (2u << 25)
#define GMBUS_CYCLE_STOP   (4u << 25)
#define GMBUS_INUSE        (1u << 15)
#define GMBUS_HW_WAIT      (1u << 14)
#define GMBUS_HW_RDY       (1u << 11)
#define GMBUS_SATOER       (1u << 10)
#define GMBUS_ACTIVE       (1u << 9)

/* bit delle interruzioni (gen8+) */
#define MASTER_ENABLE      (1u << 31)
#define MASTER_DE_PIPE(p)  (1u << (16 + (p)))
#define MASTER_DE_PORT     (1u << 20)
#define MASTER_DE_PCH      (1u << 23)
#define PIPE_VBLANK        (1u << 0)
#define SDE_GMBUS          (1u << 17)
static const uint32_t aux_irq_bit[NPORTS] = { 1u << 0, 1u << 25, 1u << 26, 1u << 27, 0 };
static const uint32_t sde_hpd_bit[NPORTS] = { 0, 1u << 21, 1u << 22, 1u << 23, 0 };

/* --- I2C: i dispositivi dietro un'uscita ------------------------------------------------------------- */
#define I2C_LSPCON  0x40
#define I2C_EDID    0x50
#define I2C_SEGMENT 0x30

typedef struct Sink {
    bool connected;          /* un monitor attaccato */
    bool lspcon;             /* convertitore LSPCON sull'uscita (DisplayPort -> HDMI 2.0) */
    uint8_t lspcon_regs[256];
    int lspcon_mode;         /* 0 = LS (HDMI 1.4), 1 = PCON (HDMI 2.0) */
    int lspcon_pending;      /* letture prima che il nuovo modo sia attivo (come il chip vero) */
    int lspcon_target;
    uint8_t dpcd[0x800];
    bool trained;
    /* I2C sopra AUX / GMBUS */
    bool i2c_ptr_set;
    uint8_t i2c_addr;
    uint8_t lspcon_ptr;
    uint8_t edid_seg;
    uint8_t edid_ptr;
} Sink;

struct HmlIgd {
    PCIDevice parent_obj;
    MemoryRegion bar0, aperture, opregion_mr, stolen_mr;
    QemuConsole *con;
    uint32_t *regs;
    uint64_t *gtt;
    QEMUTimer *vblank;
    uint8_t opregion[OPREGION_SIZE];
    uint8_t edid[256];
    Sink sink[NPORTS];
    /* GMBUS */
    int gm_port, gm_target, gm_len, gm_pos;
    bool gm_read, gm_active;
    uint32_t gm_status;
    uint8_t gm_buf[512];
    /* pcode, schermo */
    int64_t t0;
    uint32_t frames[4];
    char last_status[160];
    DisplaySurface *ds;
    int dw, dh;
    /* proprietà */
    char *vbt_file, *edid_file, *lspcon_mode_prop, *monitor_port;
    uint32_t xres, yres;
    uint32_t lspcon_vendor;    /* 0 = MegaChips, 1 = Parade */
    bool debug;
    bool lspcon_locked;        /* prova: il convertitore ignora il cambio di modo (resta come all'avvio) */
    bool trace;                /* scrive le letture e scritture dei registri dello schermo (una volta per valore) */
    bool trace_gt;             /* come trace, ma per la parte 3D/GT (tutto ciò che non è schermo) */
    uint32_t gt_reads[0x40000 / 4]; /* letture GT dall'ultimo riepilogo: chi viene interrogato in attesa */
    uint32_t ticks;
    GHashTable *seen;
};

#define LOG(s, ...) do { if ((s)->debug) { fprintf(stderr, "hml-igd: " __VA_ARGS__); fputc('\n', stderr); } } while (0)
#define SAY(...) do { fprintf(stderr, "hml-igd: " __VA_ARGS__); fputc('\n', stderr); } while (0)

static inline uint32_t R(HmlIgd *s, uint32_t off) { return s->regs[off / 4]; }
static inline void W(HmlIgd *s, uint32_t off, uint32_t v) { s->regs[off / 4] = v; }

/* --- interruzioni ------------------------------------------------------------------------------------- */
static uint32_t pending_master(HmlIgd *s)
{
    uint32_t m = 0;
    for (int p = 0; p < 3; p++) {
        if (R(s, DE_PIPE_ISR(p) + 8)) {
            m |= MASTER_DE_PIPE(p);
        }
    }
    if (R(s, DE_PORT_ISR + 8)) {
        m |= MASTER_DE_PORT;
    }
    if (R(s, SDEIIR)) {
        m |= MASTER_DE_PCH;
    }
    return m;
}

static void update_irq(HmlIgd *s)
{
    PCIDevice *pd = PCI_DEVICE(s);
    bool level = (R(s, MASTER_IRQ) & MASTER_ENABLE) && pending_master(s);
    if (msi_enabled(pd)) {
        if (level) {
            msi_notify(pd, 0);
        }
    } else {
        pci_set_irq(pd, level);
    }
}

/* un evento: ISR, e IIR se non mascherato (IMR = isr+4, IIR = isr+8, IER = isr+0xC) */
static void raise_event(HmlIgd *s, uint32_t isr, uint32_t bit)
{
    W(s, isr, R(s, isr) | bit);
    if (!(R(s, isr + 4) & bit) && (R(s, isr + 0xC) & bit)) {
        W(s, isr + 8, R(s, isr + 8) | bit);
    }
    update_irq(s);
}

static void raise_sde(HmlIgd *s, uint32_t bit)
{
    if (!(R(s, SDEIMR) & bit) && (R(s, SDEIER) & bit)) {
        W(s, SDEIIR, R(s, SDEIIR) | bit);
        update_irq(s);
    }
}

/* --- il convertitore LSPCON e il monitor ------------------------------------------------------------- */
static void lspcon_init(Sink *k, int mode, uint32_t vendor)
{
    static const char id[16] = "DP-HDMI ADAPTOR\x04";
    memset(k->lspcon_regs, 0, sizeof(k->lspcon_regs));
    memcpy(k->lspcon_regs, id, 16);
    k->lspcon_regs[0x10] = 0xA8;                       /* tipo 2, con DPCD: un LSPCON */
    if (vendor == 1) {                                 /* Parade PS175 */
        k->lspcon_regs[0x11] = 0x00; k->lspcon_regs[0x12] = 0x1C; k->lspcon_regs[0x13] = 0xF8;
        memcpy(&k->lspcon_regs[0x14], "PS175\0", 6);
    } else {                                           /* MegaChips MCDP2800 */
        k->lspcon_regs[0x11] = 0x00; k->lspcon_regs[0x12] = 0x60; k->lspcon_regs[0x13] = 0xAD;
        memcpy(&k->lspcon_regs[0x14], "MCDP28", 6);
    }
    k->lspcon_mode = k->lspcon_target = mode;
    k->lspcon_regs[0x41] = mode;
}

static void dpcd_init(Sink *k, bool branch, uint32_t vendor)
{
    memset(k->dpcd, 0, sizeof(k->dpcd));
    k->dpcd[0x000] = 0x12;      /* DPCD 1.2 */
    k->dpcd[0x001] = 0x14;      /* 5,4 Gbit/s */
    k->dpcd[0x002] = 0x84;      /* 4 corsie, enhanced framing */
    k->dpcd[0x003] = 0x01;
    k->dpcd[0x004] = 0x01;
    if (branch) {
        k->dpcd[0x005] = 0x05;  /* porta a valle presente: HDMI/DVI/DP++ */
        k->dpcd[0x007] = 0x81;
        k->dpcd[0x080] = 0x0B;  /* porta a valle HDMI con capacità dettagliate */
        k->dpcd[0x500] = 0x00;
        k->dpcd[0x501] = vendor == 1 ? 0x1C : 0x60;
        k->dpcd[0x502] = vendor == 1 ? 0xF8 : 0xAD;
    }
    k->dpcd[0x200] = 0x01;      /* un monitor a valle */
    k->trained = false;
}

static bool native_aux_ok(Sink *k)
{
    /* senza monitor nessuno risponde; con l'LSPCON in LS il canale AUX non è DisplayPort */
    return k->connected && (!k->lspcon || k->lspcon_mode == 1);
}

static bool i2c_present(Sink *k, uint8_t addr)
{
    if (addr == I2C_LSPCON) {
        return k->lspcon;
    }
    if (addr == I2C_EDID || addr == I2C_SEGMENT) {
        return k->connected;
    }
    return false;
}

static void i2c_start(Sink *k, uint8_t addr)
{
    k->i2c_addr = addr;
    k->i2c_ptr_set = false;
}

static void i2c_write(HmlIgd *s, Sink *k, uint8_t b)
{
    if (k->i2c_addr == I2C_SEGMENT) {
        k->edid_seg = b;
        return;
    }
    if (!k->i2c_ptr_set) {
        k->i2c_ptr_set = true;
        if (k->i2c_addr == I2C_LSPCON) {
            k->lspcon_ptr = b;
        } else {
            k->edid_ptr = b;
        }
        return;
    }
    if (k->i2c_addr == I2C_LSPCON) {
        if (k->lspcon_ptr == 0x40 && s->lspcon_locked) {
            SAY("LSPCON: chiesto il modo %s, ma il chip è bloccato (prova)", b & 1 ? "PCON" : "LS");
        } else if (k->lspcon_ptr == 0x40) {        /* cambio di modo */
            k->lspcon_target = b & 1;
            k->lspcon_pending = 3;
            SAY("LSPCON: chiesto il modo %s", b & 1 ? "PCON (DisplayPort -> HDMI 2.0)" : "LS (HDMI 1.4)");
        } else if (k->lspcon_ptr >= 0x20) {
            k->lspcon_regs[k->lspcon_ptr] = b;
        }
        k->lspcon_ptr++;
    }
}

static uint8_t i2c_read(HmlIgd *s, Sink *k)
{
    if (k->i2c_addr == I2C_LSPCON) {
        uint8_t p = k->lspcon_ptr++;
        if (p == 0x41) {
            if (k->lspcon_pending > 0 && --k->lspcon_pending == 0) {
                k->lspcon_mode = k->lspcon_target;
                SAY("LSPCON: ora in modo %s", k->lspcon_mode ? "PCON" : "LS");
                if (k->lspcon_mode) {
                    dpcd_init(k, true, s->lspcon_vendor);
                }
            }
            return k->lspcon_mode;
        }
        return k->lspcon_regs[p];
    }
    if (k->i2c_addr == I2C_EDID) {
        unsigned off = (unsigned)k->edid_seg * 256 + k->edid_ptr++;
        return off < sizeof(s->edid) ? s->edid[off] : 0;
    }
    return 0xff;
}

/* --- canale AUX ------------------------------------------------------------------------------------- */
static void dpcd_write(Sink *k, unsigned addr, uint8_t v)
{
    if (addr >= sizeof(k->dpcd)) {
        return;
    }
    k->dpcd[addr] = v;
    if (addr == 0x102) {                         /* TRAINING_PATTERN_SET, come GVT-g */
        switch (v & 3) {
        case 1:
            k->dpcd[0x202] |= 0x11; k->dpcd[0x203] |= 0x11;
            break;
        case 2: case 3:
            k->dpcd[0x202] |= 0x77; k->dpcd[0x203] |= 0x77; k->dpcd[0x204] |= 0x01;
            break;
        case 0:
            if ((k->dpcd[0x202] & 0x77) == 0x77) {
                k->dpcd[0x205] = 0x03;
                k->trained = true;
            }
            break;
        }
    }
}

static void aux_ctl_write(HmlIgd *s, int port, uint32_t val)
{
    uint32_t ctl = AUX_CTL(port);
    uint8_t tx[20], rx[20];
    int txlen = (val & AUX_SIZE_MASK) >> AUX_SIZE_SHIFT, rxlen = 0;
    Sink *k = &s->sink[port];
    bool timeout = false;

    if (!(val & AUX_SEND_BUSY)) {
        W(s, ctl, val & ~(AUX_DONE | AUX_TIME_OUT | AUX_RX_ERROR));
        return;
    }
    for (int i = 0; i < 20; i++) {
        tx[i] = R(s, ctl + 4 + (i / 4) * 4) >> (24 - 8 * (i % 4));
    }
    uint8_t cmd = tx[0] >> 4;
    unsigned addr = ((tx[0] & 0xf) << 16) | (tx[1] << 8) | tx[2];
    int len = txlen > 3 ? tx[3] + 1 : 0;
    memset(rx, 0, sizeof(rx));

    if (cmd & 0x8) {                                    /* DisplayPort nativo */
        if (!native_aux_ok(k)) {
            timeout = true;
        } else if (cmd == 0x9) {
            rx[0] = 0x00;
            for (int i = 0; i < len && i < 16; i++) {
                rx[1 + i] = addr + i < sizeof(k->dpcd) ? k->dpcd[addr + i] : 0;
            }
            rxlen = 1 + len;
        } else {
            for (int i = 0; i < len && i < 16; i++) {
                dpcd_write(k, addr + i, tx[4 + i]);
            }
            rx[0] = 0x00;
            rxlen = 1;
        }
    } else {                                            /* I2C sopra AUX */
        bool mot = cmd & 0x4, read = (cmd & 0x3) == 0x1;
        uint8_t a = addr & 0x7f;
        if (!k->lspcon && !k->connected) {
            timeout = true;
        } else if (!i2c_present(k, a)) {
            rx[0] = 0x40;                               /* I2C NAK */
            rxlen = 1;
        } else {
            if (txlen == 3) {                           /* solo indirizzo: START (con MOT) o STOP */
                if (mot) {
                    i2c_start(k, a);
                } else {
                    k->i2c_addr = 0;
                }
            } else if (k->i2c_addr != a) {
                i2c_start(k, a);                        /* START implicito */
            }
            if (txlen == 3) {
                rx[0] = 0x00;
                rxlen = 1;
            } else if (read) {
                rx[0] = 0x00;
                for (int i = 0; i < len && i < 16; i++) {
                    rx[1 + i] = i2c_read(s, k);
                }
                rxlen = 1 + len;
            } else {
                for (int i = 0; i < len && i < 16; i++) {
                    i2c_write(s, k, tx[4 + i]);
                }
                rx[0] = 0x00;
                rxlen = 1;
            }
            if (!mot && txlen > 3) {
                k->i2c_addr = 0;                        /* STOP dopo i dati */
            }
        }
    }

    for (int r = 0; r < 5; r++) {
        uint32_t w = 0;
        for (int b = 0; b < 4; b++) {
            w |= (uint32_t)rx[r * 4 + b] << (24 - 8 * b);
        }
        W(s, ctl + 4 + r * 4, w);
    }
    val &= ~(AUX_SEND_BUSY | AUX_SIZE_MASK | AUX_TIME_OUT | AUX_RX_ERROR);
    val |= AUX_DONE | ((uint32_t)rxlen << AUX_SIZE_SHIFT) | (timeout ? AUX_TIME_OUT : 0);
    W(s, ctl, val);
    LOG(s, "AUX %c cmd %x addr %05x len %d -> %s", 'A' + port, cmd, addr, len,
        timeout ? "timeout" : rx[0] == 0x40 ? "NAK" : "ACK");
    if (val & AUX_INTERRUPT) {
        raise_event(s, DE_PORT_ISR, aux_irq_bit[port]);
    }
}

/* --- GMBUS (I2C delle uscite HDMI) -------------------------------------------------------------------- */
static int gmbus_pin_port(int pin)
{
    switch (pin) {                 /* piedini del PCH Cannon Point (quello dei NUC8): 1 = B, 2 = C, 4 = D */
    case 1: return PORT_B;
    case 2: return PORT_C;
    case 4: return PORT_D;
    default: return -1;
    }
}

static void gmbus_irq(HmlIgd *s)
{
    if (R(s, GMBUS4)) {
        raise_sde(s, SDE_GMBUS);
    }
}

static void gmbus1_write(HmlIgd *s, uint32_t val)
{
    W(s, GMBUS1, val);
    if (val & GMBUS_SW_CLR_INT) {
        s->gm_active = false;
        s->gm_status = 0;
        return;
    }
    if (!(val & GMBUS_SW_RDY)) {
        return;
    }
    uint32_t cycle = val & (7u << 25);
    if (cycle & GMBUS_CYCLE_STOP && !((val >> 16) & 0x1ff)) {
        if (s->gm_port >= 0) {
            s->sink[s->gm_port].i2c_addr = 0;
        }
        s->gm_active = false;
        s->gm_status = 0;
        gmbus_irq(s);
        return;
    }
    int port = gmbus_pin_port(R(s, GMBUS0) & 7);
    uint8_t addr = (val >> 1) & 0x7f;
    s->gm_port = port;
    s->gm_read = val & 1;
    s->gm_len = (val >> 16) & 0x1ff;
    s->gm_pos = 0;
    s->gm_active = true;
    if (port < 0 || !i2c_present(&s->sink[port], addr)) {
        s->gm_status = GMBUS_SATOER | GMBUS_ACTIVE;
        gmbus_irq(s);
        return;
    }
    Sink *k = &s->sink[port];
    i2c_start(k, addr);
    if (cycle & GMBUS_CYCLE_INDEX) {
        uint32_t g5 = R(s, GMBUS5);
        if (g5 & (1u << 31)) {
            i2c_write(s, k, (g5 >> 8) & 0xff);
            i2c_write(s, k, g5 & 0xff);
        } else {
            i2c_write(s, k, (val >> 8) & 0xff);
        }
    }
    if (s->gm_read) {
        for (int i = 0; i < s->gm_len && i < (int)sizeof(s->gm_buf); i++) {
            s->gm_buf[i] = i2c_read(s, k);
        }
        s->gm_status = GMBUS_ACTIVE | GMBUS_HW_RDY;
    } else {
        uint32_t d = R(s, GMBUS3);
        for (int i = 0; i < 4 && s->gm_pos < s->gm_len; i++, s->gm_pos++) {
            i2c_write(s, k, d >> (8 * i));
        }
        s->gm_status = GMBUS_ACTIVE | (s->gm_pos < s->gm_len ? GMBUS_HW_RDY : GMBUS_HW_WAIT | GMBUS_HW_RDY);
    }
    if (s->gm_len == 0) {
        s->gm_status = GMBUS_ACTIVE | GMBUS_HW_WAIT | GMBUS_HW_RDY;
    }
    gmbus_irq(s);
}

static uint32_t gmbus3_read(HmlIgd *s)
{
    uint32_t v = 0;
    if (!s->gm_active || !s->gm_read) {
        return 0;
    }
    for (int i = 0; i < 4 && s->gm_pos < s->gm_len; i++, s->gm_pos++) {
        v |= (uint32_t)s->gm_buf[s->gm_pos] << (8 * i);
    }
    s->gm_status = GMBUS_ACTIVE | (s->gm_pos < s->gm_len ? GMBUS_HW_RDY : GMBUS_HW_WAIT | GMBUS_HW_RDY);
    gmbus_irq(s);
    return v;
}

static void gmbus3_write(HmlIgd *s, uint32_t v)
{
    W(s, GMBUS3, v);
    if (!s->gm_active || s->gm_read || s->gm_port < 0) {
        return;
    }
    Sink *k = &s->sink[s->gm_port];
    for (int i = 0; i < 4 && s->gm_pos < s->gm_len; i++, s->gm_pos++) {
        i2c_write(s, k, v >> (8 * i));
    }
    s->gm_status = GMBUS_ACTIVE | (s->gm_pos < s->gm_len ? GMBUS_HW_RDY : GMBUS_HW_WAIT | GMBUS_HW_RDY);
    gmbus_irq(s);
}

/* --- l'uscita accesa dal firmware ----------------------------------------------------------------------
 * Come la lascia il BIOS di un NUC8: pipe A sull'uscita B, 1920x1080 a 60 Hz, piano 1 lineare XRGB all'inizio della
 * memoria rubata (GGTT 0, cioè l'inizio dell'apertura). Con l'LSPCON in PCON il segnale è DisplayPort (collegamento
 * già addestrato), in LS è HDMI. Il driver UEFI della scheda (gop/) lo chiede scrivendo (larghezza<<16)|altezza. */
static void firmware_modeset(HmlIgd *s, uint32_t req)
{
    PCIDevice *pd = PCI_DEVICE(s);
    int w = req >> 16, h = req & 0xffff;
    pcibus_t ap = pci_get_bar_addr(pd, 2);
    Sink *k = &s->sink[PORT_B];
    bool dp = !k->lspcon || k->lspcon_mode == 1;
    if (w < 64 || h < 64 || ap == PCI_BAR_UNMAPPED) {
        SAY("firmware: richiesta non valida %dx%d", w, h);
        return;
    }
    /* GGTT: le prime pagine puntano all'inizio dell'apertura, che è la memoria rubata */
    for (uint64_t i = 0; i < STOLEN_SIZE / 4096; i++) {
        s->gtt[i] = (ap + i * 4096) | 1;
    }
    pci_set_long(pd->config + 0x5C, (uint32_t)ap);                     /* BDSM: dove sta la memoria rubata */
    for (uint32_t o = PWR_WELL_CTL1; o <= PWR_WELL_CTL4; o += 4) {
        W(s, o, 0);
    }
    W(s, PWR_WELL_CTL1, 0xAAAAAAAA);                                     /* il BIOS ha chiesto tutti i power well */
    W(s, DBUF_CTL, 1u << 31);
    W(s, 0x46000, 0x382);                                                /* CDCLK 450 MHz */
    W(s, LCPLL1_CTL, 1u << 31);
    /* temporizzazioni CEA 1080p60: 1920 2008 2052 2200 / 1080 1084 1089 1125 */
    W(s, 0x60000, ((2200 - 1) << 16) | (w - 1));
    W(s, 0x60004, ((2200 - 1) << 16) | (w - 1));
    W(s, 0x60008, ((2052 - 1) << 16) | (2008 - 1));
    W(s, 0x6000C, ((1125 - 1) << 16) | (h - 1));
    W(s, 0x60010, ((1125 - 1) << 16) | (h - 1));
    W(s, 0x60014, ((1089 - 1) << 16) | (1084 - 1));
    W(s, PIPESRC(0), ((w - 1) << 16) | (h - 1));
    W(s, 0x46140, (PORT_B + 1) << 29);                                   /* TRANS_CLK_SEL A: orologio dell'uscita B */
    if (dp) {
        W(s, 0x6C058, 1u << 6);                                          /* DPLL_CTRL1: DPLL1 per DisplayPort 5,4 Gbit/s */
        W(s, 0x6C05C, (1u << 4) | (1u << 3));                            /* DPLL_CTRL2: uscita B da DPLL1 */
        W(s, LCPLL2_CTL, 1u << 31);
        W(s, 0x60030, (63u << 25) | 0x1A6666);                           /* DATA_M/N, LINK_M/N per 148,5 MHz su 4 corsie */
        W(s, 0x60034, 0x800000);
        W(s, 0x60040, 0x23333);
        W(s, 0x60044, 0x80000);
        W(s, DP_TP_CTL(PORT_B), (1u << 31) | (1u << 18) | (3u << 8));
        W(s, DDI_BUF_CTL(PORT_B), (1u << 31) | (3u << 1));
        W(s, TRANS_DDI_FUNC_CTL(0), (1u << 31) | (PORT_B << 28) | (2u << 24) | (3u << 16) | (3u << 1));
        k->dpcd[0x100] = 0x14; k->dpcd[0x101] = 0x84; k->dpcd[0x600] = 1;
        k->dpcd[0x202] = 0x77; k->dpcd[0x203] = 0x77; k->dpcd[0x204] = 0x01; k->dpcd[0x205] = 0x03;
        k->trained = true;
    } else {
        W(s, 0x6C058, 1u << 17);                                         /* DPLL_CTRL1: DPLL2 in modo HDMI */
        W(s, 0x6C05C, (2u << 4) | (1u << 3));                            /* DPLL_CTRL2: uscita B da DPLL2 */
        W(s, WRPLL_CTL1, 1u << 31);
        W(s, DDI_BUF_CTL(PORT_B), 1u << 31);
        W(s, TRANS_DDI_FUNC_CTL(0), (1u << 31) | (PORT_B << 28) | (0u << 24) | (3u << 16));
    }
    W(s, PIPECONF(0), 1u << 31);
    W(s, PLANE_STRIDE(0), (w * 4) / 64);
    W(s, PLANE_OFFSET(0), 0);
    W(s, 0x7018C, 0);                                                    /* PLANE_POS */
    W(s, 0x70190, ((h - 1) << 16) | (w - 1));                            /* PLANE_SIZE */
    W(s, PLANE_SURF(0), 0);
    W(s, PLANE_CTL(0), (1u << 31) | (4u << 24));                         /* acceso, XRGB 8888, lineare */
    SAY("firmware: uscita B accesa %dx%d (%s), immagine all'inizio dell'apertura %#" PRIx64,
        w, h, dp ? "DisplayPort via LSPCON in PCON" : "HDMI via LSPCON in LS", (uint64_t)ap);
}

/* --- registri ------------------------------------------------------------------------------------------ */
static uint32_t pwr_well_state(HmlIgd *s)
{
    uint32_t req = 0;
    for (uint32_t o = PWR_WELL_CTL1; o <= PWR_WELL_CTL4; o += 4) {
        req |= R(s, o) & 0xAAAAAAAA;
    }
    return req >> 1;
}

/* traccia: solo la parte schermo (0x40000-0x7FFFF, PCH 0xC0000-0xCFFFF), una riga per coppia registro/valore */
static bool display_reg(uint32_t off)
{
    return (off >= 0x40000 && off < 0x80000) || (off >= 0xC0000 && off < 0xD0000);
}

static void trace_reg(HmlIgd *s, char rw, uint32_t off, uint32_t v)
{
    if (off >= 0x800000) {
        return;                                     /* GGTT: non è un registro */
    }
    if (display_reg(off) ? !s->trace : !s->trace_gt) {
        return;
    }
    uint64_t key = ((uint64_t)(rw == 'W') << 63) | ((uint64_t)off << 32) | v;
    if (g_hash_table_size(s->seen) > 20000 || g_hash_table_contains(s->seen, &key)) {
        return;
    }
    uint64_t *k = g_new(uint64_t, 1);
    *k = key;
    g_hash_table_add(s->seen, k);
    fprintf(stderr, "hml-igd: %s%c %06x %08x\n", display_reg(off) ? "" : "gt ", rw, off, v);
}

static uint32_t reg_read_raw(HmlIgd *s, uint32_t off);

static uint32_t reg_read(HmlIgd *s, uint32_t off)
{
    uint32_t v = reg_read_raw(s, off);
    if (s->trace_gt && off < 0x40000) {
        s->gt_reads[off / 4]++;
    }
    trace_reg(s, 'R', off, v);
    return v;
}

static uint32_t reg_read_raw(HmlIgd *s, uint32_t off)
{
    int64_t now = qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL);
    switch (off) {
    case FORCEWAKE_ACK_RENDER:  return R(s, FORCEWAKE_RENDER) & 0xffff;
    case FORCEWAKE_ACK_MEDIA:   return R(s, FORCEWAKE_MEDIA) & 0xffff;
    case FORCEWAKE_ACK_BLITTER: return R(s, FORCEWAKE_BLITTER) & 0xffff;
    case GT_THREAD_STATUS:      return 0;
    case 0x941C:                return 0;          /* GDRST: il reset è già finito */
    case SKL_FUSE_STATUS:       return 0xFE000000;
    case DBUF_CTL:              return (R(s, off) & ~(1u << 30)) | ((R(s, off) >> 1) & (1u << 30));
    case LCPLL1_CTL: case LCPLL2_CTL: case WRPLL_CTL1: case WRPLL_CTL2:
        return (R(s, off) & ~(1u << 30)) | ((R(s, off) >> 1) & (1u << 30));
    case DPLL_STATUS: {
        static const uint32_t ctl[4] = { LCPLL1_CTL, LCPLL2_CTL, WRPLL_CTL1, WRPLL_CTL2 };
        uint32_t v = 0;
        for (int i = 0; i < 4; i++) {
            if (R(s, ctl[i]) & (1u << 31)) {
                v |= 1u << (i * 8);
            }
        }
        return v;
    }
    case SFUSE_STRAP:           return (1u << 2) | (1u << 1);      /* DDI B e C presenti */
    case SDEISR: {
        uint32_t v = 0;
        for (int p = PORT_B; p <= PORT_D; p++) {
            if (s->sink[p].connected) {
                v |= sde_hpd_bit[p];
            }
        }
        return v;
    }
    case MASTER_IRQ:            return (R(s, off) & MASTER_ENABLE) | pending_master(s);
    /* RING_MI_MODE dei motori (render, video, video 2, enhance, copia): niente gira, quindi sempre «fermo» (MODE_IDLE) */
    case 0x0209C: case 0x1209C: case 0x1C09C: case 0x1A09C: case 0x2209C:
        return R(s, off) | (1u << 9);
    case GMBUS2:                return s->gm_status | GMBUS_INUSE;
    case GMBUS3:                return gmbus3_read(s);
    }
    if (off >= PWR_WELL_CTL1 && off <= PWR_WELL_CTL4) {
        return (R(s, off) & 0xAAAAAAAA) | pwr_well_state(s);
    }
    for (int p = 0; p < 4; p++) {
        if (off == PIPECONF(p) || off == PIPECONF(3) + 0) {
            uint32_t v = R(s, off);
            return (v & ~(1u << 30)) | ((v >> 1) & (1u << 30));
        }
        if (p < 3 && off == PIPEDSL(p)) {
            return (now / 14815) % 1125;
        }
        if (p < 3 && off == PIPE_FRMCOUNT(p)) {
            return s->frames[p];
        }
        if (p < 3 && off == PLANE_SURFLIVE(p)) {
            return R(s, PLANE_SURF(p));
        }
    }
    for (int port = 0; port < NPORTS; port++) {
        if (off == DDI_BUF_CTL(port)) {
            uint32_t v = R(s, off);
            return (v & ~(1u << 7)) | ((v & (1u << 31)) ? 0 : (1u << 7));
        }
        if (off == DP_TP_STATUS(port)) {
            return (1u << 25) | (1u << 12);
        }
    }
    return R(s, off);
}

static void reg_write(HmlIgd *s, uint32_t off, uint32_t val)
{
    trace_reg(s, 'W', off, val);
    switch (off) {
    case FW_MODESET:
        firmware_modeset(s, val);
        return;
    case FORCEWAKE_RENDER: case FORCEWAKE_MEDIA: case FORCEWAKE_BLITTER:
    case 0x0209C: case 0x1209C: case 0x1C09C: case 0x1A09C: case 0x2209C: {
        uint32_t mask = val >> 16;                  /* registri «masked» */
        W(s, off, (R(s, off) & ~mask) | (val & mask));
        return;
    }
    case PCODE_MAILBOX:
        /* risposta immediata e senza errori (byte basso = 0); i dati dicono «pronto» (SKL_CDCLK_READY_FOR_CHANGE) */
        if (val & (1u << 31)) {
            W(s, PCODE_DATA, 0x1);
            W(s, PCODE_DATA1, 0);
        }
        W(s, off, 0);
        return;
    case MASTER_IRQ:
        W(s, off, val & MASTER_ENABLE);
        update_irq(s);
        return;
    case SDEIIR:
        W(s, off, R(s, off) & ~val);
        update_irq(s);
        return;
    case SHOTPLUG_CTL:
        W(s, off, val & 0x00FF00FF);           /* abilitazioni; i bit di stato si cancellano scrivendo 1 */
        return;
    case GMBUS1:
        gmbus1_write(s, val);
        return;
    case GMBUS2:
        if (val & GMBUS_INUSE) {
            s->gm_status &= ~GMBUS_INUSE;
        }
        return;
    case GMBUS3:
        gmbus3_write(s, val);
        return;
    }
    for (int p = 0; p < 3; p++) {
        if (off == DE_PIPE_ISR(p) + 8) {
            W(s, off, R(s, off) & ~val);
            update_irq(s);
            return;
        }
    }
    if (off == DE_PORT_ISR + 8 || off == DE_MISC_ISR + 8 || off == PCU_ISR + 8 ||
        off == 0x44308 || off == 0x44318 || off == 0x44328 || off == 0x44338) {         /* IIR del GT */
        W(s, off, R(s, off) & ~val);
        update_irq(s);
        return;
    }
    for (int e = 0; e < 5; e++) {
        static const uint32_t reset_ctl[5] = { 0x20d0, 0x220d0, 0x120d0, 0x1c0d0, 0x1a0d0 };
        if (off == reset_ctl[e]) {                  /* RESET_CTL dei motori: «masked», risponde «pronto» */
            uint32_t mask = val >> 16, v = (R(s, off) & ~mask) | (val & mask);
            W(s, off, (v & 1) ? (v | 2) : (v & ~2u));
            return;
        }
    }
    for (int port = 0; port < NPORTS; port++) {
        if (off == AUX_CTL(port)) {
            aux_ctl_write(s, port, val);
            return;
        }
    }
    W(s, off, val);
}

/* --- BAR0: registri e GGTT -------------------------------------------------------------------------- */
static uint64_t bar0_read(void *opaque, hwaddr addr, unsigned size)
{
    HmlIgd *s = opaque;
    if (addr >= GTT_OFFSET) {
        uint64_t e = s->gtt[(addr - GTT_OFFSET) / 8];
        return size == 8 ? e : (uint32_t)(e >> (8 * (addr & 4)));
    }
    if (addr >= REGS_SIZE) {
        return 0;
    }
    uint32_t v = reg_read(s, addr & ~3);
    if (size == 8) {
        return v | ((uint64_t)reg_read(s, (addr & ~3) + 4) << 32);
    }
    return extract32(v, 8 * (addr & 3), 8 * size);
}

static void bar0_write(void *opaque, hwaddr addr, uint64_t val, unsigned size)
{
    HmlIgd *s = opaque;
    if (addr >= GTT_OFFSET) {
        uint64_t *e = &s->gtt[(addr - GTT_OFFSET) / 8];
        if (size == 8) {
            *e = val;
        } else {
            *e = deposit64(*e, 8 * (addr & 4), 32, val);
        }
        return;
    }
    if (addr >= REGS_SIZE) {
        return;
    }
    if (size == 8) {
        reg_write(s, addr & ~3, (uint32_t)val);
        reg_write(s, (addr & ~3) + 4, val >> 32);
    } else if (size == 4) {
        reg_write(s, addr, val);
    } else {
        uint32_t o = addr & ~3;
        reg_write(s, o, deposit32(R(s, o), 8 * (addr & 3), 8 * size, val));
    }
}

static const MemoryRegionOps bar0_ops = {
    .read = bar0_read,
    .write = bar0_write,
    .endianness = DEVICE_LITTLE_ENDIAN,
    .valid = { .min_access_size = 1, .max_access_size = 8 },
    .impl = { .min_access_size = 1, .max_access_size = 8 },
};

/* --- BAR2: l'apertura, attraverso la GGTT -------------------------------------------------------------- */
static bool ggtt_phys(HmlIgd *s, uint64_t gaddr, uint64_t *phys)
{
    uint64_t e = s->gtt[(gaddr >> 12) % GTT_ENTRIES];
    if (!(e & 1)) {
        return false;
    }
    *phys = (e & 0x7FFFFFF000ull) | (gaddr & 0xfff);
    return true;
}

static uint64_t aperture_read(void *opaque, hwaddr addr, unsigned size)
{
    HmlIgd *s = opaque;
    uint64_t phys, v = 0;
    if (ggtt_phys(s, addr, &phys)) {
        pci_dma_read(PCI_DEVICE(s), phys, &v, size);
    }
    return le64_to_cpu(v);
}

static void aperture_write(void *opaque, hwaddr addr, uint64_t val, unsigned size)
{
    HmlIgd *s = opaque;
    uint64_t phys, v = cpu_to_le64(val);
    if (ggtt_phys(s, addr, &phys)) {
        pci_dma_write(PCI_DEVICE(s), phys, &v, size);
    }
}

static const MemoryRegionOps aperture_ops = {
    .read = aperture_read,
    .write = aperture_write,
    .endianness = DEVICE_LITTLE_ENDIAN,
    .valid = { .min_access_size = 1, .max_access_size = 8 },
    .impl = { .min_access_size = 1, .max_access_size = 8 },
};

/* --- vblank e immagine ------------------------------------------------------------------------------- */
static void vblank_tick(void *opaque)
{
    HmlIgd *s = opaque;
    for (int p = 0; p < 3; p++) {
        if (R(s, PIPECONF(p)) & (1u << 31)) {
            s->frames[p]++;
            raise_event(s, DE_PIPE_ISR(p), PIPE_VBLANK);
        }
    }
    /* ogni 30 s: i registri GT letti più spesso (un driver che aspetta il motore 3D li interroga in giro) */
    if (s->trace_gt && ++s->ticks % (60 * 30) == 0) {
        GString *g = g_string_new(NULL);
        for (int k = 0; k < 8; k++) {
            uint32_t best = 0, bo = 0;
            for (uint32_t i = 0; i < 0x40000 / 4; i++) {
                if (s->gt_reads[i] > best) {
                    best = s->gt_reads[i];
                    bo = i;
                }
            }
            if (!best) {
                break;
            }
            g_string_append_printf(g, " %05x=%u(%08x)", bo * 4, best, R(s, bo * 4));
            s->gt_reads[bo] = 0;
        }
        memset(s->gt_reads, 0, sizeof(s->gt_reads));
        fprintf(stderr, "hml-igd: gt letture %us:%s\n", s->ticks / 60, g->len ? g->str : " nessuna");
        g_string_free(g, true);
    }
    timer_mod(s->vblank, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + NANOSECONDS_PER_SECOND / 60);
}

/* L'uscita che arriva al monitor: transcoder attivo su quella porta e segnale coerente con il convertitore. */
static int monitor_source(HmlIgd *s, int port, char *why, size_t n)
{
    Sink *k = &s->sink[port];
    static const char *modes[] = { "HDMI", "DVI", "DisplayPort", "DisplayPort MST", "FDI", "?", "?", "?" };
    if (!k->connected) {
        snprintf(why, n, "nessun monitor sull'uscita %c", 'A' + port);
        return -1;
    }
    for (int t = 0; t < 3; t++) {
        uint32_t f = R(s, TRANS_DDI_FUNC_CTL(t));
        if (!(f & (1u << 31)) || ((f >> 28) & 7) != (uint32_t)port) {
            continue;
        }
        int mode = (f >> 24) & 7;
        if (!(R(s, DDI_BUF_CTL(port)) & (1u << 31))) {
            snprintf(why, n, "uscita %c: buffer DDI spento", 'A' + port);
            return -1;
        }
        if (!(R(s, PIPECONF(t)) & (1u << 31))) {
            snprintf(why, n, "uscita %c: pipe %c spenta", 'A' + port, 'A' + t);
            return -1;
        }
        if (k->lspcon && k->lspcon_mode == 0 && mode > 1) {
            snprintf(why, n, "NESSUN SEGNALE: l'LSPCON è in modo LS (vuole HDMI) ma la scheda manda %s", modes[mode]);
            return -1;
        }
        if (k->lspcon && k->lspcon_mode == 1 && mode != 2) {
            snprintf(why, n, "NESSUN SEGNALE: l'LSPCON è in modo PCON (vuole DisplayPort) ma la scheda manda %s",
                     modes[mode]);
            return -1;
        }
        if (mode == 2 && !k->trained) {
            snprintf(why, n, "NESSUN SEGNALE: collegamento DisplayPort non addestrato");
            return -1;
        }
        if (!(R(s, PLANE_CTL(t)) & (1u << 31))) {
            snprintf(why, n, "segnale ok (%s%s), ma il piano della pipe %c è spento", modes[mode],
                     k->lspcon ? (k->lspcon_mode ? " via LSPCON PCON" : " via LSPCON LS") : "", 'A' + t);
            return -1;
        }
        snprintf(why, n, "IMMAGINE: uscita %c, %s%s, pipe %c", 'A' + port, modes[mode],
                 k->lspcon ? (k->lspcon_mode ? " via LSPCON in PCON" : " via LSPCON in LS") : "", 'A' + t);
        return t;
    }
    snprintf(why, n, "uscita %c: nessun transcoder la usa", 'A' + port);
    return -1;
}

static void put_surface(HmlIgd *s, int w, int h)
{
    if (!s->ds || s->dw != w || s->dh != h) {
        s->ds = qemu_create_displaysurface(w, h);
        qemu_console_set_surface(s->con, s->ds);
        s->dw = w;
        s->dh = h;
    }
}

static void read_gfx(HmlIgd *s, uint64_t gaddr, uint8_t *dst, int len)
{
    while (len > 0) {
        int chunk = MIN(len, 4096 - (int)(gaddr & 0xfff));
        uint64_t phys;
        if (ggtt_phys(s, gaddr, &phys)) {
            pci_dma_read(PCI_DEVICE(s), phys, dst, chunk);
        } else {
            memset(dst, 0, chunk);
        }
        gaddr += chunk;
        dst += chunk;
        len -= chunk;
    }
}

static bool gfx_update(void *opaque)
{
    HmlIgd *s = opaque;
    char why[160] = "uscita del monitor non valida";
    int port = s->monitor_port && s->monitor_port[0] ? toupper(s->monitor_port[0]) - 'A' : PORT_B;
    int t = (port >= 0 && port < NPORTS) ? monitor_source(s, port, why, sizeof(why)) : -1;

    if (strcmp(why, s->last_status)) {
        SAY("monitor: %s", why);
        pstrcpy(s->last_status, sizeof(s->last_status), why);
    }
    if (t < 0) {
        put_surface(s, 640, 480);
        memset(surface_data(s->ds), 0, surface_stride(s->ds) * s->dh);
        qemu_console_update_full(s->con);
        return true;
    }
    uint32_t src = R(s, PIPESRC(t));
    int w = ((src >> 16) & 0x1fff) + 1, h = (src & 0x1fff) + 1;
    uint32_t ctl = R(s, PLANE_CTL(t));
    int tiling = (ctl >> 10) & 7;
    uint32_t surf = R(s, PLANE_SURF(t)) & ~0xfffu;
    uint32_t stride = (R(s, PLANE_STRIDE(t)) & 0x3ff) * (tiling == 1 ? 512 : tiling >= 4 ? 128 : 64);
    uint32_t offs = R(s, PLANE_OFFSET(t));
    int ox = offs & 0x1fff, oy = (offs >> 16) & 0x1fff;
    put_surface(s, w, h);
    uint8_t *out = surface_data(s->ds);
    int ostride = surface_stride(s->ds);
    g_autofree uint8_t *line = g_malloc(stride ? stride : 4);

    for (int y = 0; y < h; y++) {
        int sy = y + oy;
        if (tiling == 0) {
            read_gfx(s, surf + (uint64_t)sy * stride, line, stride);
        } else if (tiling == 1) {                           /* X: tessere da 512 byte x 8 righe */
            for (uint32_t tx = 0; tx < stride / 512; tx++) {
                uint64_t base = surf + ((uint64_t)(sy / 8) * (stride / 512) + tx) * 4096 + (sy % 8) * 512;
                read_gfx(s, base, line + tx * 512, 512);
            }
        } else {                                            /* Y: tessere da 128 byte x 32 righe, colonne da 16 */
            for (uint32_t tx = 0; tx < stride / 128; tx++) {
                uint64_t tile = surf + ((uint64_t)(sy / 32) * (stride / 128) + tx) * 4096;
                for (int c = 0; c < 8; c++) {
                    read_gfx(s, tile + c * 512 + (sy % 32) * 16, line + tx * 128 + c * 16, 16);
                }
            }
        }
        memcpy(out + y * ostride, line + ox * 4, MIN((uint32_t)w * 4, stride > (uint32_t)ox * 4 ? stride - ox * 4 : 0));
    }
    qemu_console_update_full(s->con);
    return true;
}

static const GraphicHwOps gfx_ops = {
    .gfx_update = gfx_update,
};

/* --- OpRegion, VBT ed EDID ------------------------------------------------------------------------------ */
static size_t default_vbt(uint8_t *out, size_t max)
{
    /* Come un NUC8: HDMI sull'uscita B con LSPCON, DisplayPort (USB-C) sull'uscita C. VBT versione 221. */
    uint8_t child[2][39] = { { 0 } };
    child[0][0] = 0x04; child[0][1] = 0x01;              /* handle */
    child[0][2] = 0xD6; child[0][3] = 0x60;              /* DP dual mode (DP + HDMI) */
    child[0][16] = 1;                                    /* DVO_PORT_HDMIB */
    child[0][19] = 0x01;                                 /* DDC pin B (Cannon Point) */
    child[0][23] = 0x04;                                 /* lspcon */
    child[0][24] = 0x03;                                 /* hdmi + dp */
    child[0][25] = 0x10;                                 /* AUX B */
    child[1][0] = 0x02; child[1][1] = 0x02;
    child[1][2] = 0xC6; child[1][3] = 0x68;              /* DisplayPort */
    child[1][16] = 8;                                    /* DVO_PORT_DPC */
    child[1][19] = 0x02;                                 /* DDC pin C */
    child[1][24] = 0x02;                                 /* dp */
    child[1][25] = 0x20;                                 /* AUX C */
    uint8_t gen[5 + sizeof(child)];
    gen[0] = 0x02; gen[1] = 0; gen[2] = 0; gen[3] = 0; gen[4] = 39;
    memcpy(gen + 5, child, sizeof(child));
    size_t blocks_len = 3 + sizeof(gen);
    size_t bdb_len = 22 + blocks_len;
    size_t total = 48 + bdb_len;
    if (total > max) {
        return 0;
    }
    memset(out, 0, total);
    memcpy(out, "$VBT KABYLAKE      ", 20);
    stw_le_p(out + 20, 100);
    stw_le_p(out + 22, 48);
    stw_le_p(out + 24, total);
    stl_le_p(out + 28, 48);
    uint8_t *b = out + 48;
    memcpy(b, "BIOS_DATA_BLOCK ", 16);
    stw_le_p(b + 16, 221);
    stw_le_p(b + 18, 22);
    stw_le_p(b + 20, bdb_len);
    b[22] = 2;
    stw_le_p(b + 23, sizeof(gen));
    memcpy(b + 25, gen, sizeof(gen));
    return total;
}

static bool build_opregion(HmlIgd *s, Error **errp)
{
    uint8_t vbt[OPREGION_SIZE - 0x400];
    size_t len = 0;
    if (s->vbt_file && *s->vbt_file) {
        g_autofree gchar *data = NULL;
        gsize n = 0;
        if (!g_file_get_contents(s->vbt_file, &data, &n, NULL) || n < 48 || memcmp(data, "$VBT", 4) || n > sizeof(vbt)) {
            error_setg(errp, "hml-igd: VBT non valida: %s", s->vbt_file);
            return false;
        }
        memcpy(vbt, data, n);
        len = n;
    } else {
        len = default_vbt(vbt, sizeof(vbt));
    }
    memset(s->opregion, 0, sizeof(s->opregion));
    memcpy(s->opregion, "IntelGraphicsMem", 16);
    stl_le_p(s->opregion + 16, 8);                      /* 8 KiB */
    s->opregion[22] = 0;                                /* versione 2.0 */
    s->opregion[23] = 2;
    stl_le_p(s->opregion + 0x58, 1u << 2);              /* solo la casella ASLE (niente SWSCI) */
    memcpy(s->opregion + 0x400, vbt, len);
    return true;
}

static void build_edid(HmlIgd *s)
{
    qemu_edid_info info = {
        .vendor = "HML", .name = "monitor finto", .serial = "0001",
        .prefx = s->xres, .prefy = s->yres, .maxx = MAX(s->xres, 3840), .maxy = MAX(s->yres, 2160),
    };
    if (s->edid_file && *s->edid_file) {
        g_autofree gchar *data = NULL;
        gsize n = 0;
        if (g_file_get_contents(s->edid_file, &data, &n, NULL) && n >= 128) {
            memcpy(s->edid, data, MIN(n, sizeof(s->edid)));
            return;
        }
        SAY("EDID non letta (%s): uso quella generata", s->edid_file);
    }
    qemu_edid_generate(s->edid, 128, &info);
    /* un'estensione CEA-861 con il blocco HDMI: senza, il monitor sarebbe DVI */
    uint8_t *c = s->edid + 128;
    memset(c, 0, 128);
    c[0] = 0x02; c[1] = 0x03; c[2] = 4 + 8; c[3] = 0x70;
    static const uint8_t vsdb[8] = { 0x67, 0x03, 0x0C, 0x00, 0x10, 0x00, 0x00, 0x78 };   /* OUI 000C03, 1.0.0.0, 600 MHz */
    memcpy(c + 4, vsdb, sizeof(vsdb));
    uint8_t sum = 0;
    for (int i = 0; i < 127; i++) {
        sum += c[i];
    }
    c[127] = -sum;
    s->edid[126] = 1;
    sum = 0;
    for (int i = 0; i < 127; i++) {
        sum += s->edid[i];
    }
    s->edid[127] = -sum;
}

/* --- ciclo di vita ------------------------------------------------------------------------------------- */
static void hml_igd_realize(PCIDevice *dev, Error **errp)
{
    HmlIgd *s = HML_IGD(dev);
    Object *obj = OBJECT(dev);

    if (!build_opregion(s, errp)) {
        return;
    }
    build_edid(s);
    s->regs = g_new0(uint32_t, REGS_SIZE / 4);
    s->seen = g_hash_table_new_full(g_int64_hash, g_int64_equal, g_free, NULL);
    s->gtt = g_new0(uint64_t, GTT_ENTRIES);

    int port = s->monitor_port && s->monitor_port[0] ? toupper(s->monitor_port[0]) - 'A' : PORT_B;
    s->sink[PORT_B].lspcon = true;
    lspcon_init(&s->sink[PORT_B], s->lspcon_mode_prop && !strcmp(s->lspcon_mode_prop, "pcon") ? 1 : 0,
                s->lspcon_vendor);
    if (port >= 0 && port < NPORTS) {
        s->sink[port].connected = true;
    }
    for (int p = 0; p < NPORTS; p++) {
        dpcd_init(&s->sink[p], s->sink[p].lspcon, s->lspcon_vendor);
    }
    s->gm_port = -1;

    pci_config_set_vendor_id(dev->config, 0x8086);
    pci_config_set_device_id(dev->config, 0x3EA5);
    pci_config_set_class(dev->config, PCI_CLASS_DISPLAY_VGA);
    pci_set_word(dev->config + PCI_SUBSYSTEM_VENDOR_ID, 0x8086);
    pci_set_word(dev->config + PCI_SUBSYSTEM_ID, 0x2074);
    pci_set_byte(dev->config + PCI_REVISION_ID, 0x01);
    pci_set_byte(dev->config + PCI_INTERRUPT_PIN, 1);
    /* GGC: GTT da 8 MiB (GGMS=3), 64 MiB di memoria riservata (GMS=2), VGA spenta */
    pci_set_word(dev->config + 0x50, (2 << 8) | (3 << 6) | (1 << 1));
    pci_set_long(dev->wmask + 0x5C, 0xFFF00000);        /* BDSM: lo scrive il firmware */

    memory_region_init_io(&s->bar0, obj, &bar0_ops, s, "hml-igd-mmio", BAR0_SIZE);
    memory_region_init_ram(&s->opregion_mr, obj, "hml-igd-opregion", OPREGION_SIZE, &error_fatal);
    memcpy(memory_region_get_ram_ptr(&s->opregion_mr), s->opregion, OPREGION_SIZE);
    memory_region_add_subregion_overlap(&s->bar0, OPREGION_OFF, &s->opregion_mr, 1);
    memory_region_init_io(&s->aperture, obj, &aperture_ops, s, "hml-igd-aperture", APERTURE_SIZE);
    pci_register_bar(dev, 0, PCI_BASE_ADDRESS_SPACE_MEMORY, &s->bar0);         /* 32 bit: ASLS è a 32 bit */
    /* memoria rubata: l'inizio dell'apertura è memoria vera (veloce), il resto passa dalla GGTT */
    memory_region_init_ram(&s->stolen_mr, obj, "hml-igd-stolen", STOLEN_SIZE, &error_fatal);
    memory_region_add_subregion_overlap(&s->aperture, 0, &s->stolen_mr, 1);
    /* a 32 bit: BDSM (0x5C) è a 32 bit e indica l'inizio dell'apertura */
    pci_register_bar(dev, 2, PCI_BASE_ADDRESS_SPACE_MEMORY | PCI_BASE_ADDRESS_MEM_PREFETCH, &s->aperture);
    if (msi_init(dev, 0xAC, 1, true, false, errp) < 0) {
        return;
    }
    s->con = qemu_graphic_console_create(DEVICE(dev), 0, &gfx_ops, s);
    s->vblank = timer_new_ns(QEMU_CLOCK_VIRTUAL, vblank_tick, s);
    timer_mod(s->vblank, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + NANOSECONDS_PER_SECOND / 60);
    SAY("8086:3EA5 pronta: monitor sull'uscita %c, LSPCON %s all'avvio (%s)", 'A' + port,
        s->sink[PORT_B].lspcon_mode ? "in PCON" : "in LS", s->lspcon_vendor ? "Parade" : "MegaChips");
}

/* ASLS (0xFC): l'indirizzo della OpRegion, che sta in BAR0 */
static uint32_t hml_igd_config_read(PCIDevice *dev, uint32_t addr, int len)
{
    pcibus_t bar = pci_get_bar_addr(dev, 0);
    pci_set_long(dev->config + 0xFC, bar != PCI_BAR_UNMAPPED ? (uint32_t)(bar + OPREGION_OFF) : 0);
    return pci_default_read_config(dev, addr, len);
}

static void hml_igd_exit(PCIDevice *dev)
{
    HmlIgd *s = HML_IGD(dev);
    timer_free(s->vblank);
    msi_uninit(dev);
    g_free(s->regs);
    g_free(s->gtt);
    qemu_graphic_console_close(s->con);
}

static const Property hml_igd_properties[] = {
    DEFINE_PROP_STRING("vbt", HmlIgd, vbt_file),
    DEFINE_PROP_STRING("edid", HmlIgd, edid_file),
    DEFINE_PROP_STRING("lspcon", HmlIgd, lspcon_mode_prop),
    DEFINE_PROP_STRING("monitor", HmlIgd, monitor_port),
    DEFINE_PROP_UINT32("lspcon-vendor", HmlIgd, lspcon_vendor, 0),
    DEFINE_PROP_UINT32("xres", HmlIgd, xres, 1920),
    DEFINE_PROP_UINT32("yres", HmlIgd, yres, 1080),
    DEFINE_PROP_BOOL("debug", HmlIgd, debug, false),
    DEFINE_PROP_BOOL("lspcon-locked", HmlIgd, lspcon_locked, false),
    DEFINE_PROP_BOOL("trace", HmlIgd, trace, false),
    DEFINE_PROP_BOOL("trace-gt", HmlIgd, trace_gt, false),
};

static const VMStateDescription vmstate_hml_igd = {
    .name = "hml-igd",
    .unmigratable = 1,
};

static void hml_igd_class_init(ObjectClass *klass, const void *data)
{
    DeviceClass *dc = DEVICE_CLASS(klass);
    PCIDeviceClass *k = PCI_DEVICE_CLASS(klass);

    k->vendor_id = 0x8086;
    k->device_id = 0x3EA5;
    k->class_id = PCI_CLASS_DISPLAY_VGA;
    k->realize = hml_igd_realize;
    k->config_read = hml_igd_config_read;
    k->exit = hml_igd_exit;
    dc->vmsd = &vmstate_hml_igd;
    dc->desc = "finta grafica Intel Coffee Lake (solo schermo) con LSPCON, per HackMate-Live";
    device_class_set_props(dc, hml_igd_properties);
    set_bit(DEVICE_CATEGORY_DISPLAY, dc->categories);
}

static const TypeInfo hml_igd_info = {
    .name = TYPE_HML_IGD,
    .parent = TYPE_PCI_DEVICE,
    .instance_size = sizeof(HmlIgd),
    .class_init = hml_igd_class_init,
    .interfaces = (const InterfaceInfo[]) {
        { INTERFACE_CONVENTIONAL_PCI_DEVICE },
        { },
    },
};

static void hml_igd_register_types(void)
{
    type_register_static(&hml_igd_info);
}

type_init(hml_igd_register_types)
