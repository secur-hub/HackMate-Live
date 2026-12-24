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
 * Altri modelli: skl (HD 530 di un PC Skylake, monitor HDMI senza convertitore) e kbl (HD 620 di un Dell Latitude 5285:
 *     pannello interno eDP sull'uscita A con il transcoder EDP, alimentazione del pannello e retroilluminazione).
 * La parte 3D è un motore «vuoto»: esegue i comandi con cui il driver si sincronizza (scritture in memoria,
 *     interruzioni, fine del contesto come la GPU vera, execlist di Gen9) e salta il disegno; niente GuC.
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
#include "hml-igd-kbl.h"

#define TYPE_HML_IGD "hml-igd"
OBJECT_DECLARE_SIMPLE_TYPE(HmlIgd, HML_IGD)

#define REGS_SIZE      (2 * MiB)
#define BAR0_SIZE      (16 * MiB)
#define GTT_OFFSET     (8 * MiB)
#define GTT_ENTRIES    (GTT_OFFSET / 8)
#define APERTURE_SIZE  (256 * MiB)
#define OPREGION_SIZE  (8 * KiB)
#define OPREGION_OFF   0x7F0000          /* la OpRegion sta in BAR0, fra i registri e la GGTT: ASLS punta qui */
#define FW_MODESET     0x1FFF00          /* registro nostro: il driver UEFI della scheda (gop/) chiede l'uscita accesa */
#define RES_AUTO       UINT32_MAX        /* xres, yres non dati: decide il modello */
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
#define PLANE(n)           (0x100 * (n))             /* da sommare ai PLANE_*: piano n + 1 della stessa pipe */
#define NPLANES 4
#define PIPE_FLIPCNT(p)    (0x70044 + 0x1000 * (p))
#define PIPE_FRMTMSTMP(p)  (0x70048 + 0x1000 * (p))
#define PIPE_FLIPTMSTMP(p) (0x7004C + 0x1000 * (p))
#define DE_TIMESTAMP       0x44070                   /* orologio dello schermo, in microsecondi */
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
/* solo modello=kbl: il transcoder del pannello interno, la sua alimentazione (PPS) e la retroilluminazione (PWM) */
#define VTOTAL(p)          (0x6000C + 0x1000 * (p))
#define VTOTAL_EDP         0x6F00C
#define TRANS_DDI_FUNC_CTL_EDP 0x6F400
#define PIPECONF_EDP       0x7F008
#define SWF18              0x4F060       /* il firmware ci scrive che lo schermo è già acceso */
#define PCH_RAWCLK_FREQ    0xC6204
#define PP_STATUS          0xC7200
#define PP_CONTROL         0xC7204
#define PP_ON_DELAYS       0xC7208
#define PP_OFF_DELAYS      0xC720C
#define PP_DIVISOR         0xC7210
#define BLC_PWM_PCH_CTL1   0xC8250
#define BLC_PWM_PCH_CTL2   0xC8254
#define PP_POWER_ON        (1u << 0)
#define PP_RESET           (1u << 1)
#define PP_BACKLIGHT       (1u << 2)
#define PP_FORCE_VDD       (1u << 3)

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
#define PIPE_FLIP_DONE(n)  (1u << (3 + (n)))         /* piano n + 1: immagine nuova in uso */
#define SDE_GMBUS          (1u << 17)
static const uint32_t aux_irq_bit[NPORTS] = { 1u << 0, 1u << 25, 1u << 26, 1u << 27, 0 };
static const uint32_t sde_hpd_bit[NPORTS] = { 0, 1u << 21, 1u << 22, 1u << 23, 0 };
#define SDE_HPD_A_SPT      (1u << 24)    /* solo modello=kbl */

/* --- I2C: i dispositivi dietro un'uscita ------------------------------------------------------------- */
#define I2C_LSPCON  0x40
#define I2C_EDID    0x50
#define I2C_SEGMENT 0x30

typedef struct Sink {
    bool connected;          /* un monitor attaccato */
    bool lspcon;             /* convertitore LSPCON sull'uscita (DisplayPort -> HDMI 2.0) */
    bool hdmi_only;          /* monitor HDMI collegato direttamente (senza convertitore): niente canale AUX */
    bool unpowered;          /* pannello interno senza alimentazione: non risponde (solo modello=kbl) */
    bool aux_only;           /* monitor dietro una USB-C (esterno=): solo il canale AUX, nessun filo DDC sul GMBUS */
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

#define NENGINES 5                     /* rcs, bcs, vcs, vcs2, vecs */
#define EQ 64
#define GT_DIARIO 48                   /* ultimi eventi di un motore, scritti quando il driver lo riavvia */
typedef struct Engine {
    uint32_t elsp[4];
    int elsp_n;
    uint64_t q[EQ][2];       /* richieste (elemento 0, elemento 1) in attesa */
    int qh, qn;
    uint32_t csb_wp;
    uint64_t runs, cmds;
    int64_t next, limit;     /* la prossima richiesta: non prima di, e senza aspettare il driver oltre */
    int qmax;                /* richieste in attesa, al massimo */
    uint64_t held, late;     /* richieste trattenute perché il driver non aveva letto; mandate lo stesso */
    struct { int64_t t; char what; uint32_t a, b; } diary[GT_DIARIO];
    uint32_t ndiary;
} Engine;

struct HmlIgd {
    PCIDevice parent_obj;
    MemoryRegion bar0, aperture, opregion_mr, stolen_mr;
    MemoryRegion stolen_win[64];   /* solo kbl: la memoria riservata nell'apertura, a pezzi da 1 MiB */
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
    /* cambi di immagine (flip): in attesa del vblank (un bit per piano) e conteggi per il registro */
    uint32_t flip_pending[3];
    uint32_t flip_from[3], flip_moved, flip_done, flip_irq, flip_waits, flip_said;
    char last_status[160];
    uint32_t last_hash, img_changes;
    char last_state[256];
    DisplaySurface *ds;
    int dw, dh;
    /* monitor-4k=on: il modo che il driver ha acceso, misurato dai registri (vedi mode_check) */
    bool mon4k;
    bool mon1440;              /* monitor-1440=on (A29): con monitor-4k=on, anche 2560x1440 a 60 Hz nell'EDID */
    int64_t frame_ns;          /* durata di un fotogramma: 1/60 s, o quella del modo misurato con monitor-4k=on */
    uint32_t mode_vtotal;      /* righe del modo misurato (PIPEDSL), 0 = quelle del 1080p di sempre */
    char last_mode[200];
    /* monitor-4k=on: cambio del CDCLK da parte di un driver (sequenza di i915 skl_set_cdclk, vedi cdclk_write) */
    bool cdclk_prep;           /* il pcode ha detto «pronto» (SKL_PCODE_CDCLK_CONTROL, PREPARE_FOR_CHANGE) */
    uint32_t cdclk_changes;    /* cambi di frequenza scritti */
    bool cdclk_notify;         /* dopo un cambio la prossima richiesta al pcode è la tensione */
    uint32_t cdclk_from;       /* kHz prima del cambio, mentre CDCLK_CTL ha la frequenza a zero (passo intermedio) */
    /* superficie=on (A26): dove sta l'immagine di ogni schermo, pagina per pagina attraverso la GGTT */
    bool surf_log;
    uint32_t surf_said[2][16], surf_lines[2];
    /* proprietà */
    char *vbt_file, *edid_file, *lspcon_mode_prop, *monitor_port;
    uint32_t xres, yres;
    uint32_t lspcon_vendor;    /* 0 = MegaChips, 1 = Parade */
    bool debug;
    bool lspcon_locked;        /* prova: il convertitore ignora il cambio di modo (resta come all'avvio) */
    bool trace;                /* scrive le letture e scritture dei registri dello schermo (una volta per valore) */
    bool trace_gt;             /* come trace, ma per la parte 3D/GT (tutto ciò che non è schermo) */
    char *model;               /* cfl (predefinito: Iris Plus 655 dei NUC8), skl (HD 530 di un PC Skylake) o kbl (HD 620) */
    bool skl;
    bool kbl;                  /* portatile Kaby Lake: pannello eDP sull'uscita A. Mai insieme a skl */
    uint32_t fw_cdclk;         /* MHz: il CDCLK che lascia il firmware (450, oppure 540 o 675; non con kbl) */
    uint32_t stolen_mb;        /* «memoria rubata», dove il firmware tiene l'immagine dello schermo: 64 MB (o 32, solo kbl) */
    uint64_t stolen_size;
    int backlight;             /* ultima percentuale detta: -1 = ancora niente, 0 = spenta */
    int backlight_lines;      /* cambi di luce già scritti */
    uint32_t gt_reads[0x40000 / 4]; /* letture GT dall'ultimo riepilogo: chi viene interrogato in attesa */
    uint32_t ticks;
    GHashTable *seen;
    /* motore 3D vuoto */
    bool gt;
    bool gt_started;
    int gt_reports;            /* diagnosi del motore già scritte */
    bool gt_debug;
    Engine eng[NENGINES];
    QEMUTimer *gt_timer;
    uint32_t gt_resets;
    /* esterno=B|C (solo modello=kbl, spento se vuoto): un monitor DisplayPort dietro una delle USB-C del portatile, con il
     * suo DPCD e la sua EDID sul canale AUX, il rilevamento (HPD) e il collegamento a caldo. Vedi ext_*. */
    char *ext_prop;
    uint32_t ext_after;        /* esterno-dopo: secondi dopo che il driver accende il rilevamento (0 = collegato all'avvio) */
    uint32_t ext_xres, ext_yres;
    int ext_port;              /* -1 = nessun monitor esterno */
    bool ext_armed;            /* il conto alla rovescia del collegamento a caldo è partito */
    uint8_t ext_edid[256];
    QemuConsole *ext_con;
    DisplaySurface *ext_ds;
    int ext_dw, ext_dh;
    char ext_status[288];
    uint32_t ext_hash, ext_changes;
    QEMUTimer *ext_timer;
    /* inventario=on e blitter=on (F9, spenti di base): vedi hml-igd-inv.h */
    bool inv, blit;
    GHashTable *inv_cmds[NENGINES], *inv_seen, *inv_kernels, *inv_rt;
    uint32_t inv_lines, inv_sba_lines, inv_draw_lines, inv_walker_lines, blt_lines;
    struct InvState *inv_st;
    struct InvPlane *inv_planes;
    int inv_nplanes;
    uint32_t inv_plane_next;
    uint32_t bcs_swctrl;           /* BCS_SWCTRL 0x22200: tiling Y per XY_SRC_COPY_BLT e XY_COLOR_BLT */
    uint64_t blt_done, blt_skipped, blt_other, blt_px, blt_screen, blt_lit;
    uint64_t inv_draws, inv_draws_screen, inv_walkers, inv_last_screen_draw;
    /* disegno 3D di prova di F10 (hml-igd-3d.h, copiato da prova/f10 d5f6645), spento di base */
    bool d3d;
    struct D3 *d3;
};

#define LOG(s, ...) do { if ((s)->debug) { fprintf(stderr, "hml-igd: " __VA_ARGS__); fputc('\n', stderr); } } while (0)
#define SAY(...) do { fprintf(stderr, "hml-igd: " __VA_ARGS__); fputc('\n', stderr); } while (0)

static inline uint32_t R(HmlIgd *s, uint32_t off) { return s->regs[off / 4]; }
static inline void W(HmlIgd *s, uint32_t off, uint32_t v) { s->regs[off / 4] = v; }

static bool gt_reg_write(HmlIgd *s, uint32_t off, uint32_t val);
static void gt_ack(HmlIgd *s, uint32_t off, uint32_t val);
static void gt_reset(HmlIgd *s, uint32_t val);
static bool gt_reg_read(HmlIgd *s, uint32_t off, uint32_t *v);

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
    /* GT: banco 0 = render (bit 0) e copia (bit 1), banco 1 = video (2, 3), banco 2 = PM (4), banco 3 = vecs (6) */
    uint32_t g0 = R(s, 0x44308), g1 = R(s, 0x44318);
    m |= ((g0 & 0xFFFF) ? 1u : 0) | ((g0 >> 16) ? 2u : 0) | ((g1 & 0xFFFF) ? 4u : 0) | ((g1 >> 16) ? 8u : 0);
    m |= (R(s, 0x44328) ? 0x10u : 0) | (R(s, 0x44338) ? 0x40u : 0);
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
static bool mon4k_model;           /* monitor-4k=on: un dispositivo per processo, come skl_model */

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
        if (mon4k_model) {      /* monitor-4k=on: capacità dettagliate della porta HDMI, 600 MHz come l'HDMI 2.0 */
            k->dpcd[0x005] |= 0x10;
            k->dpcd[0x081] = 600000 / 2500;
        }
    }
    k->dpcd[0x200] = 0x01;      /* un monitor a valle */
    k->trained = false;
}

static bool native_aux_ok(Sink *k)
{
    /* senza monitor nessuno risponde; con l'LSPCON in LS il canale AUX non è DisplayPort; un monitor HDMI non ce l'ha */
    return k->connected && !k->unpowered && (k->lspcon ? k->lspcon_mode == 1 : !k->hdmi_only);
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
        const uint8_t *e = s->ext_port >= 0 && k == &s->sink[s->ext_port] ? s->ext_edid : s->edid;
        return off < sizeof(s->edid) ? e[off] : 0;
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
        if ((!k->lspcon && !k->connected) || (!k->lspcon && k->hdmi_only) || k->unpowered) {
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

/* --- il pannello interno (solo modello=kbl) ------------------------------------------------------------
 * Sull'uscita A, sempre dal transcoder EDP: la pipe la sceglie TRANS_DDI_FUNC_CTL_EDP. L'alimentazione segue PP_CONTROL
 * senza i tempi veri: acceso e spento sono immediati. */
static void dpcd_init_edp(Sink *k)
{
    dpcd_init(k, false, 0);
    k->dpcd[0x001] = HML_KBL_EDP_RATE_KHZ / 27000;       /* 2,7 Gbit/s */
    k->dpcd[0x002] = 0x80 | HML_KBL_EDP_LANES;           /* enhanced framing */
    k->dpcd[0x700] = 0x02;                               /* eDP 1.3: niente tabella delle velocità, luminosità dal PWM */
}

/* la pipe del transcoder EDP acceso, o -1 (come GVT-g, gvt/display.c) */
static int edp_pipe(HmlIgd *s)
{
    uint32_t f = R(s, TRANS_DDI_FUNC_CTL_EDP);
    if (!(f & (1u << 31)) || !(R(s, PIPECONF_EDP) & (1u << 31))) {
        return -1;
    }
    switch ((f >> 12) & 7) {
    case 0: case 4: return 0;
    case 5: return 1;
    case 6: return 2;
    default: return -1;
    }
}

/* righe della pipe, sincronismo compreso: dal transcoder che la usa */
static uint32_t pipe_lines(HmlIgd *s, int p)
{
    uint32_t n = ((R(s, edp_pipe(s) == p ? VTOTAL_EDP : VTOTAL(p)) >> 16) & 0x1fff) + 1;
    return n > 1 ? n : HML_KBL_VTOTAL;
}

/* 0 = spenta, altrimenti 1-100: servono il bit in PP_CONTROL, il PWM del PCH acceso e un livello maggiore di zero */
static int backlight_percent(HmlIgd *s)
{
    uint32_t max = R(s, BLC_PWM_PCH_CTL2) >> 16, duty = R(s, BLC_PWM_PCH_CTL2) & 0xffff;
    if (!(R(s, PP_CONTROL) & PP_BACKLIGHT) || !(R(s, BLC_PWM_PCH_CTL1) & (1u << 31)) || !max || !duty) {
        return 0;
    }
    return MIN(MAX(duty * 100 / max, 1u), 100u);
}

/* accesa o spenta si dice subito; se cambia solo la percentuale, al controllo periodico (una dissolvenza ne fa cento) */
static void backlight_say(HmlIgd *s, bool percent_too)
{
    int p = backlight_percent(s);
    if (p == s->backlight || (!percent_too && s->backlight >= 0 && !p == !s->backlight)) {
        return;
    }
    s->backlight = p;
    if (s->backlight_lines >= 500) {                     /* un sistema impazzito non deve riempire il registro */
        return;
    }
    if (++s->backlight_lines == 500) {
        SAY("pannello: troppi cambi di luce, non li scrivo più");
        return;
    }
    if (p) {
        SAY("pannello: retroilluminazione accesa (%d%%)", p);
    } else {
        SAY("pannello: retroilluminazione SPENTA: sul PC vero lo schermo sarebbe nero");
    }
}

static void pp_control_write(HmlIgd *s, uint32_t val)
{
    Sink *k = &s->sink[PORT_A];
    bool turned_off = R(s, PP_CONTROL) & ~val & PP_POWER_ON;
    W(s, PP_CONTROL, val);
    k->unpowered = !(val & (PP_POWER_ON | PP_FORCE_VDD));
    if (k->unpowered || turned_off) {                    /* il collegamento va rifatto */
        memset(&k->dpcd[0x100], 0, 4);
        memset(&k->dpcd[0x202], 0, 4);
        k->trained = false;
    }
    backlight_say(s, false);
}

/* --- il monitor esterno dietro una USB-C (esterno=B|C, solo modello=kbl) -------------------------------------
 * Sul Latitude 5285 la DisplayPort delle USB-C esce dalla grafica (DDI B o C, la cosa non è ancora verificata sul PC
 * vero) attraverso il controller USB-C, che passa il segnale e il rilevamento (HPD) e non ha fili DDC: il monitor si
 * legge solo dal canale AUX. Collegare o staccare il monitor accende l'impulso lungo nello stato di SHOTPLUG_CTL (se il
 * driver ha acceso il rilevamento di quell'uscita) e l'interruzione del PCH, come sul chipset vero (Sunrise Point). */
static void ext_set(HmlIgd *s, bool on, const char *why)
{
    int p = s->ext_port, sh = (p - PORT_B) * 8;
    if (p < 0 || s->sink[p].connected == on) {
        return;
    }
    s->sink[p].connected = on;
    dpcd_init(&s->sink[p], false, 0);                    /* collegamento da rifare */
    if (R(s, SHOTPLUG_CTL) & (0x10u << sh)) {
        W(s, SHOTPLUG_CTL, R(s, SHOTPLUG_CTL) | (2u << sh));
    }
    raise_sde(s, sde_hpd_bit[p]);
    SAY("monitor esterno: %s sull'uscita %c (USB-C, %s)", on ? "COLLEGATO" : "STACCATO", 'A' + p, why);
}

static void ext_tick(void *opaque)
{
    HmlIgd *s = opaque;
    ext_set(s, true, s->ext_armed ? "collegamento a caldo" : "collegamento a caldo, ma il driver non ha mai acceso il "
            "rilevamento di questa uscita");
}

/* il driver ha scritto SHOTPLUG_CTL: con esterno-dopo, la prima volta che il rilevamento dell'uscita è acceso parte il conto */
static void ext_hpd_enabled(HmlIgd *s)
{
    int p = s->ext_port;
    if (p < 0 || !s->ext_after || s->ext_armed || !(R(s, SHOTPLUG_CTL) & (0x10u << ((p - PORT_B) * 8)))) {
        return;
    }
    s->ext_armed = true;
    timer_mod(s->ext_timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + (int64_t)s->ext_after * NANOSECONDS_PER_SECOND);
    SAY("monitor esterno: il driver ha acceso il rilevamento dell'uscita %c, lo collego tra %u s", 'A' + p, s->ext_after);
}

static bool ext_get_connected(Object *obj, Error **errp)
{
    HmlIgd *s = HML_IGD(obj);
    return s->ext_port >= 0 && s->sink[s->ext_port].connected;
}

/* dal monitor di QEMU: qom-set igd esterno-collegato on|off */
static void ext_set_connected(Object *obj, bool on, Error **errp)
{
    HmlIgd *s = HML_IGD(obj);
    if (s->ext_port < 0) {
        error_setg(errp, "hml-igd: nessun monitor esterno (serve esterno=B o C)");
        return;
    }
    timer_del(s->ext_timer);
    ext_set(s, on, "a mano dal monitor di QEMU");
}

/* i registri che kbl legge a modo suo: true se gestito qui */
static bool kbl_reg_read(HmlIgd *s, uint32_t off, uint32_t *v)
{
    switch (off) {
    case PP_STATUS:                                      /* acceso e fermo, oppure tutto spento; la sola VDD non si vede */
        *v = (R(s, PP_CONTROL) & PP_POWER_ON) ? 0x80000008 : 0;
        return true;
    case PIPECONF_EDP:
        *v = (R(s, off) & ~(1u << 30)) | ((R(s, off) >> 1) & (1u << 30));
        return true;
    case SDEISR:
        *v = (s->sink[PORT_A].connected ? SDE_HPD_A_SPT : 0) |
             (s->ext_port >= 0 && s->sink[s->ext_port].connected ? sde_hpd_bit[s->ext_port] : 0);
        return true;
    case PIPEDSL(0): case PIPEDSL(1): case PIPEDSL(2): {
        int64_t frame = NANOSECONDS_PER_SECOND / 60;
        *v = (qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) % frame) * pipe_lines(s, (off - PIPEDSL(0)) / 0x1000) / frame;
        return true;
    }
    }
    return false;
}

static bool kbl_reg_write(HmlIgd *s, uint32_t off, uint32_t val)
{
    switch (off) {
    case PP_STATUS:                                      /* sola lettura */
        return true;
    case PP_CONTROL:
        pp_control_write(s, val);
        return true;
    case BLC_PWM_PCH_CTL1: case BLC_PWM_PCH_CTL2:
        W(s, off, val);
        backlight_say(s, false);
        return true;
    case SHOTPLUG_CTL:                                   /* abilitazioni; i bit di stato si cancellano scrivendo 1 */
        W(s, off, (val & 0x10101010) | (R(s, off) & ~val & 0x03030303));
        ext_hpd_enabled(s);
        return true;
    case DDI_BUF_CTL(PORT_A):                            /* il bit 0 (uscita presente) è di sola lettura */
        W(s, off, val | 1);
        return true;
    }
    return false;
}

/* --- GMBUS (I2C delle uscite HDMI) -------------------------------------------------------------------- */
static bool skl_model;             /* modello=skl: un dispositivo per processo, basta una variabile */
static bool kbl_model;             /* modello=kbl: stessi piedini di skl */
static int skl_hdmi_port = 1;      /* modello=skl: l'uscita con la presa HDMI della scheda madre (monitor=B|C|D) */

static int gmbus_pin_port(int pin)
{
    if (skl_model || kbl_model) {  /* piedini del PCH Sunrise Point (Skylake): 5 = B, 4 = C, 6 = D */
        return pin == 5 ? PORT_B : pin == 4 ? PORT_C : pin == 6 ? PORT_D : -1;
    }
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
    /* una riga per transazione (pin, uscita, indirizzo, verso): si legge con trace=on */
    if (s->trace) {
        fprintf(stderr, "hml-igd: GMBUS pin %u (uscita %c) indirizzo %02x %s %d byte -> %s\n", R(s, GMBUS0) & 7,
                port >= 0 ? 'A' + port : '?', addr, (val & 1) ? "lettura" : "scrittura", s->gm_len,
                (port < 0 || s->sink[port].aux_only || !i2c_present(&s->sink[port], addr)) ? "nessuna risposta" : "ok");
    }
    if (port < 0 || s->sink[port].aux_only || !i2c_present(&s->sink[port], addr)) {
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
static void firmware_plane(HmlIgd *s, int w, int h)
{
    W(s, PLANE_STRIDE(0), (w * 4) / 64);
    W(s, PLANE_OFFSET(0), 0);
    W(s, 0x7018C, 0);                                                    /* PLANE_POS */
    W(s, 0x70190, ((h - 1) << 16) | (w - 1));                            /* PLANE_SIZE */
    W(s, PLANE_SURF(0), 0);
    W(s, PLANE_SURFLIVE(0), 0);
    W(s, PLANE_CTL(0), (1u << 31) | (4u << 24));                         /* acceso, XRGB 8888, lineare */
}

/* modello=kbl: il pannello interno come lo lascia il BIOS di un portatile. Pipe A sul transcoder EDP e uscita A, orologio
 * da DPLL0 (la stessa del CDCLK), pannello alimentato e illuminato. Il transcoder A resta spento: per i915 una pipe con
 * due transcoder accesi è un errore. I valori sono quelli letti da un Latitude 5285 (BIOS 1.16.0); la finestra dello
 * scaler (0x68174) non è stata letta: qui è la misura del pannello. */
static void firmware_edp(HmlIgd *s, pcibus_t ap)
{
    const uint32_t htotal = ((HML_KBL_HTOTAL - 1) << 16) | (HML_KBL_HACTIVE - 1);
    const uint32_t vtotal = ((HML_KBL_VTOTAL - 1) << 16) | (HML_KBL_VACTIVE - 1);
    const uint32_t hs = HML_KBL_HACTIVE + HML_KBL_HFRONT, vs = HML_KBL_VACTIVE + HML_KBL_VFRONT;
    const uint32_t pwm = 24000000 / (HML_KBL_PWM_HZ * 16);
    Sink *k = &s->sink[PORT_A];
    W(s, SWF18, 8);                                                      /* con 0 i915 rifà il CDCLK e DPLL0 cambia velocità */
    W(s, 0x6C058, (1u << 1) | 1);                                        /* DPLL_CTRL1: DPLL0 a 2,7 Gbit/s (VCO 8100) */
    W(s, 0x6C05C, 1);                                                    /* DPLL_CTRL2: l'uscita A da DPLL0 */
    W(s, PP_ON_DELAYS, 0);                                               /* il BIOS li fa lui: chi li legge non trova niente */
    W(s, PP_OFF_DELAYS, HML_KBL_PPS_T10 << 16);
    W(s, PP_DIVISOR, (1199u << 8) | (HML_KBL_PPS_T11_T12 / 1000 + 1));   /* 100 us con l'orologio a 24 MHz; pausa + 1 */
    pp_control_write(s, PP_POWER_ON | PP_RESET | PP_BACKLIGHT);
    W(s, 0x6F000, htotal);
    W(s, 0x6F004, htotal);
    W(s, 0x6F008, ((hs + HML_KBL_HSYNC - 1) << 16) | (hs - 1));
    W(s, VTOTAL_EDP, vtotal);
    W(s, 0x6F010, vtotal);
    W(s, 0x6F014, ((vs + HML_KBL_VSYNC - 1) << 16) | (vs - 1));
    W(s, PIPESRC(0), ((HML_KBL_HACTIVE - 1) << 16) | (HML_KBL_VACTIVE - 1));
    /* DATA_M/N e LINK_M/N */
    W(s, 0x6F030, (63u << 25) | (uint32_t)((uint64_t)HML_KBL_EDP_BPP * HML_KBL_CLOCK_KHZ * 0x800000 /
                                           ((uint64_t)HML_KBL_EDP_RATE_KHZ * 8 * HML_KBL_EDP_LANES)));
    W(s, 0x6F034, 0x800000);
    W(s, 0x6F040, (uint32_t)((uint64_t)HML_KBL_CLOCK_KHZ * 0x80000 / HML_KBL_EDP_RATE_KHZ));
    W(s, 0x6F044, 0x80000);
    W(s, 0x6F410, 0x21);                                                 /* MSA_MISC: 8 bit, orologio sincrono */
    W(s, DP_TP_CTL(PORT_A), (1u << 31) | (1u << 18) | (3u << 8));
    W(s, DDI_BUF_CTL(PORT_A), (1u << 31) | ((HML_KBL_EDP_LANES - 1) << 1) | 1);
    W(s, TRANS_DDI_FUNC_CTL_EDP, (1u << 31) | (2u << 24) | ((HML_KBL_EDP_LANES - 1) << 1));
    W(s, PIPECONF_EDP, 1u << 31);
    k->dpcd[0x100] = k->dpcd[0x001]; k->dpcd[0x101] = k->dpcd[0x002]; k->dpcd[0x600] = 1;
    k->dpcd[0x202] = 0x77; k->dpcd[0x203] = 0; k->dpcd[0x204] = 0x01; k->dpcd[0x205] = 0x01;
    k->trained = true;
    firmware_plane(s, HML_KBL_HACTIVE, HML_KBL_VACTIVE);
    W(s, 0x68170, 0);                                                    /* scaler 1 della pipe A acceso, 1 a 1 */
    W(s, 0x68174, (HML_KBL_HACTIVE << 16) | HML_KBL_VACTIVE);
    W(s, 0x68180, 0x90800000);
    W(s, 0x48254, (pwm << 16) | pwm);                                    /* il PWM del processore: acceso, ma non è il suo */
    W(s, 0x48250, 1u << 31);
    W(s, BLC_PWM_PCH_CTL2, (pwm << 16) | (pwm / 2 + 14));                /* luce al 50% (0x1D4C0EB4) */
    W(s, BLC_PWM_PCH_CTL1, 1u << 31);
    SAY("firmware: uscita A accesa %dx%d (DisplayPort), immagine all'inizio dell'apertura %#" PRIx64,
        HML_KBL_HACTIVE, HML_KBL_VACTIVE, (uint64_t)ap);
    backlight_say(s, false);
}

static void firmware_modeset(HmlIgd *s, uint32_t req)
{
    PCIDevice *pd = PCI_DEVICE(s);
    int w = req >> 16, h = req & 0xffff;
    pcibus_t ap = pci_get_bar_addr(pd, 2);
    /* l'uscita con il monitor, come fa il BIOS: B sui NUC8, quella della presa HDMI con modello=skl */
    int fp = s->skl ? skl_hdmi_port : PORT_B;
    Sink *k = &s->sink[fp];
    bool dp = k->lspcon ? k->lspcon_mode == 1 : !k->hdmi_only;
    if (w < 64 || h < 64 || ap == PCI_BAR_UNMAPPED || (s->kbl && (w != HML_KBL_HACTIVE || h != HML_KBL_VACTIVE))) {
        SAY("firmware: richiesta non valida %dx%d", w, h);
        return;
    }
    /* GGTT: le prime pagine puntano all'inizio dell'apertura, che è la memoria rubata */
    for (uint64_t i = 0; i < s->stolen_size / 4096; i++) {
        s->gtt[i] = (ap + i * 4096) | 1;
    }
    pci_set_long(pd->config + 0x5C, (uint32_t)ap);                     /* BDSM: dove sta la memoria rubata */
    for (uint64_t i = 0; s->kbl && i < s->stolen_size / MiB; i++) {
        memory_region_set_enabled(&s->stolen_win[i], true);
    }
    for (uint32_t o = PWR_WELL_CTL1; o <= PWR_WELL_CTL4; o += 4) {
        W(s, o, 0);
    }
    W(s, PWR_WELL_CTL1, 0xAAAAAAAA);                                     /* il BIOS ha chiesto tutti i power well */
    W(s, DBUF_CTL, 1u << 31);
    /* CDCLK 450 MHz (o quello di cdclk-firmware=, con la stessa VCO 8100: 540 o 675); kbl 337,5, quanto basta al pannello */
    W(s, 0x46000, s->kbl ? 0x080002A1 : s->fw_cdclk == 675 ? 0x0C000544 : s->fw_cdclk == 540 ? 0x04000436 : 0x382);
    W(s, LCPLL1_CTL, 1u << 31);
    if (s->kbl) {
        firmware_edp(s, ap);
        return;
    }
    /* temporizzazioni CEA 1080p60: 1920 2008 2052 2200 / 1080 1084 1089 1125 */
    W(s, 0x60000, ((2200 - 1) << 16) | (w - 1));
    W(s, 0x60004, ((2200 - 1) << 16) | (w - 1));
    W(s, 0x60008, ((2052 - 1) << 16) | (2008 - 1));
    W(s, 0x6000C, ((1125 - 1) << 16) | (h - 1));
    W(s, 0x60010, ((1125 - 1) << 16) | (h - 1));
    W(s, 0x60014, ((1089 - 1) << 16) | (1084 - 1));
    W(s, PIPESRC(0), ((w - 1) << 16) | (h - 1));
    W(s, 0x46140, (uint32_t)(fp + 1) << 29);                             /* TRANS_CLK_SEL A: orologio dell'uscita */
    if (dp) {
        W(s, 0x6C058, 0x5 | (1u << 6));                                  /* DPLL_CTRL1: DPLL0 (CDCLK, VCO 8100) e DPLL1 per DP 5,4 Gbit/s */
        W(s, 0x6C05C, (1u << (fp * 3 + 1)) | (1u << (fp * 3)));          /* DPLL_CTRL2: l'uscita da DPLL1 */
        W(s, LCPLL2_CTL, 1u << 31);
        W(s, 0x60030, (63u << 25) | 0x1A6666);                           /* DATA_M/N, LINK_M/N per 148,5 MHz su 4 corsie */
        W(s, 0x60034, 0x800000);
        W(s, 0x60040, 0x23333);
        W(s, 0x60044, 0x80000);
        W(s, DP_TP_CTL(fp), (1u << 31) | (1u << 18) | (3u << 8));
        W(s, DDI_BUF_CTL(fp), (1u << 31) | (3u << 1));
        W(s, TRANS_DDI_FUNC_CTL(0), (1u << 31) | ((uint32_t)fp << 28) | (2u << 24) | (3u << 16) | (3u << 1));
        k->dpcd[0x100] = 0x14; k->dpcd[0x101] = 0x84; k->dpcd[0x600] = 1;
        k->dpcd[0x202] = 0x77; k->dpcd[0x203] = 0x77; k->dpcd[0x204] = 0x01; k->dpcd[0x205] = 0x03;
        k->trained = true;
    } else {
        W(s, 0x6C058, 0x5 | (1u << 12) | (1u << 17));                    /* DPLL_CTRL1: DPLL0 (CDCLK) e DPLL2 in modo HDMI */
        W(s, 0x6C05C, (2u << (fp * 3 + 1)) | (1u << (fp * 3)));          /* DPLL_CTRL2: l'uscita da DPLL2 */
        /* DPLL2 per 148,5 MHz: DCO 8910 MHz (371 + 0,25 volte 24 MHz), divisori p0=2 p1=3 p2=2 (x5) */
        W(s, 0x6C048, (1u << 31) | (0x2000u << 9) | 371);                /* DPLL2_CFGCR1 */
        W(s, 0x6C04C, (3u << 8) | (1u << 7) | (1u << 5) | (1u << 2) | 1); /* DPLL2_CFGCR2: qdiv 3, kdiv 2, pdiv 2, 9 GHz */
        W(s, WRPLL_CTL1, 1u << 31);
        W(s, DDI_BUF_CTL(fp), 1u << 31);
        W(s, TRANS_DDI_FUNC_CTL(0), (1u << 31) | ((uint32_t)fp << 28) | (0u << 24) | (3u << 16));
    }
    W(s, PIPECONF(0), 1u << 31);
    firmware_plane(s, w, h);
    SAY("firmware: uscita %c accesa %dx%d (%s), immagine all'inizio dell'apertura %#" PRIx64,
        'A' + fp, w, h, !k->lspcon ? (dp ? "DisplayPort" : "HDMI") : dp ? "DisplayPort via LSPCON in PCON" : "HDMI via LSPCON in LS",
        (uint64_t)ap);
}

/* --- cambio di immagine (flip) ------------------------------------------------------------------------
 * Come Gen9: scrivere PLANE_SURF (o MI_DISPLAY_FLIP nell'anello) chiede l'immagine nuova; la pipe la prende al vblank, o
 * subito se il cambio è asincrono o la pipe è spenta. Solo allora PLANE_SURFLIVE cambia e arriva l'interruzione «flip
 * done» del piano. PIPE_FLIPCNT e PIPE_FLIPTMSTMP contano le richieste del piano 1. Riferimenti: PRM Skylake volume 2a
 * (MI_DISPLAY_FLIP, MI_WAIT_FOR_EVENT), i915 e GVT-g (gvt/handlers.c, pri_surf_mmio_write; gvt/cmd_parser.c).
 * Le righe cominciano con «gt lavori», così i rapporti le mostrano e il confronto con Linux le salta. */
enum { FLIP_MMIO, FLIP_CS, FLIP_50080 };

static uint32_t display_time(void)
{
    return qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) / 1000;
}

static bool pipe_on(HmlIgd *s, int p)
{
    return (R(s, PIPECONF(p)) & (1u << 31)) || (s->kbl && edp_pipe(s) == p);
}

static void flip_finish(HmlIgd *s, int p, int n)
{
    uint32_t isr = DE_PIPE_ISR(p), bit = PIPE_FLIP_DONE(n);
    s->flip_pending[p] &= ~(1u << n);
    W(s, PLANE_SURFLIVE(p) + PLANE(n), R(s, PLANE_SURF(p) + PLANE(n)));
    s->flip_done++;
    /* solo se il driver la vuole (i915 la tiene mascherata: per lui non cambia niente) */
    if (pipe_on(s, p) && !(R(s, isr + 4) & bit) && (R(s, isr + 0xC) & bit)) {
        s->flip_irq++;
        raise_event(s, isr, bit);
        W(s, isr, R(s, isr) & ~bit);                      /* nell'ISR è un impulso */
    }
}

static void inv_plane_add(HmlIgd *s, int p, uint32_t gaddr);  /* hml-igd-inv.h */
static void d3_note_scanout(HmlIgd *s, uint32_t surf);    /* hml-igd-3d.h */

static void plane_flip(HmlIgd *s, int p, int n, uint32_t surf, bool async, int from)
{
    if (s->d3d && p == 0 && n == 0) {
        d3_note_scanout(s, surf);
    }
    static const char *const how[] = { "PLANE_SURF", "MI_DISPLAY_FLIP", "0x50080" };
    uint32_t live = R(s, PLANE_SURFLIVE(p) + PLANE(n)), ctl = R(s, PLANE_CTL(p) + PLANE(n));
    W(s, PLANE_SURF(p) + PLANE(n), surf);
    s->flip_from[from]++;
    if (s->inv && n == 0) {
        inv_plane_add(s, p, surf);
    }
    if (n == 0) {
        W(s, PIPE_FLIPCNT(p), R(s, PIPE_FLIPCNT(p)) + 1);
        W(s, PIPE_FLIPTMSTMP(p), display_time());
    }
    if ((surf ^ live) & ~0xFFFu) {                        /* indirizzo nuovo: una riga al primo, al 10°, al 100°, ... */
        uint32_t k = ++s->flip_moved;
        while (k >= 10 && k % 10 == 0) {
            k /= 10;
        }
        if (k == 1) {
            SAY("gt lavori schermo: immagine nuova n. %u: pipe %c piano %d, da %#x a %#x, tiling %u formato %u%s%s (%s)",
                s->flip_moved, 'A' + p, n + 1, live & ~0xFFFu, surf & ~0xFFFu, (ctl >> 10) & 7, (ctl >> 24) & 0xF,
                (ctl & (1u << 15)) ? " compressa" : "", async ? " asincrono" : "", how[from]);
        }
    }
    s->flip_pending[p] |= 1u << n;
    if (async || !pipe_on(s, p)) {
        flip_finish(s, p, n);
    }
}

/* i registri dei cambi di immagine: true se gestito qui */
static bool flip_reg_write(HmlIgd *s, uint32_t off, uint32_t val)
{
    /* la porta dei cambi per il motore (GVT-g, gvt/reg.h): piano 1 e piano 2 delle pipe A, B e C */
    static const uint32_t de_flip[6] = { 0x50080, 0x50088, 0x5008C, 0x50090, 0x50098, 0x5009C };
    for (int p = 0; p < 3; p++) {
        for (int n = 0; n < NPLANES; n++) {
            if (off == PLANE_SURF(p) + PLANE(n)) {
                plane_flip(s, p, n, val, R(s, PLANE_CTL(p) + PLANE(n)) & (1u << 9), FLIP_MMIO);
                return true;
            }
            if (off == PLANE_SURFLIVE(p) + PLANE(n)) {    /* sola lettura */
                return true;
            }
        }
    }
    for (int i = 0; i < 6; i++) {
        if (off == de_flip[i]) {
            W(s, off, val);
            plane_flip(s, i % 3, i / 3, val & ~0xFFFu, (val & 3) == 1, FLIP_50080);
            return true;
        }
    }
    return false;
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
    uint32_t gv;
    if (gt_reg_read(s, off, &gv) || (s->kbl && kbl_reg_read(s, off, &gv))) {
        return gv;
    }
    switch (off) {
    case FORCEWAKE_ACK_RENDER:  return R(s, FORCEWAKE_RENDER) & 0xffff;
    case FORCEWAKE_ACK_MEDIA:   return R(s, FORCEWAKE_MEDIA) & 0xffff;
    case FORCEWAKE_ACK_BLITTER: return R(s, FORCEWAKE_BLITTER) & 0xffff;
    case GT_THREAD_STATUS:      return 0;
    case 0x941C:                return 0;          /* GDRST: il reset è già finito */
    /* fusibili della Iris Plus 655 (GT3e): 2 slice, 3 subslice ciascuna (la quarta spenta), 8 EU ognuna = 48 EU;
     * della HD 530 e della HD 620 (GT2): 1 slice, 24 EU */
    case 0x9120:                                                             /* GEN8_FUSE2 */
        return ((s->skl || s->kbl ? 0x1u : 0x3u) << 25) | (0x8u << 20);
    case 0x9134: case 0x9138: case 0x913C:                                   /* GEN9_EU_DISABLE(slice) */
        return (off == 0x913C || ((s->skl || s->kbl) && off == 0x9138)) ? 0xFFFFFFFF : 0;
    /* le unità accese di ogni slice, un bit per EU (3 subslice x 8): il driver di macOS le conta e le passa a Metal, che
     * con 0 unità rifiuta la scheda. Stessi numeri dei fusibili qui sopra: 48 EU la 655, 24 la HD 530 */
    case 0xA260:                return 0xFFFFFF;                             /* slice 0 */
    case 0xA264:                return s->skl || s->kbl ? 0 : 0xFFFFFF;      /* slice 1 */
    case 0xA268:                return 0;                                    /* slice 2 */
    case 0xC000:                return 1;                                    /* GUC_STATUS: microcontrollore in reset */
    case 0x4260: case 0x4264: case 0x4268: case 0x426C: case 0x4270:
        return 0;                                  /* invalidazione dei TLB dei motori: già fatta */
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
    case DE_TIMESTAMP:          return display_time();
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
            if (s->mode_vtotal) {                   /* monitor-4k=on: righe e durata del modo acceso */
                return (now % s->frame_ns) * s->mode_vtotal / s->frame_ns;
            }
            return (now / 14815) % 1125;
        }
        if (p < 3 && off == PIPE_FRMCOUNT(p)) {
            return s->frames[p];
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

/* --- monitor-4k=on: un driver che cambia il CDCLK -----------------------------------------------------------
 * Sequenza di i915 (skl_set_cdclk, Skylake, Kaby Lake, Coffee Lake), che vale anche per HMLGraficaIntel hml-cdclk=:
 *   1. pcode: comando SKL_PCODE_CDCLK_CONTROL (7) con PREPARE_FOR_CHANGE (3) finché risponde READY_FOR_CHANGE (bit 0);
 *   2. CDCLK_CTL (0x46000) con DIVMUX_CD_OVERRIDE (bit 19), poi frequenza (bit 27:26) e decimale (bit 10:0) nuovi,
 *      poi senza override; DPLL0 si spegne e si riaccende solo se cambia la VCO (8100 o 8640 MHz);
 *   3. pcode: SKL_PCODE_CDCLK_CONTROL con il livello di tensione (0-3; 3 sopra 540 MHz, 2 sopra 450, 1 sopra 337,5).
 * Qui il simulatore lo accetta come sempre (il registro si scrive, il pcode risponde subito «pronto») e in più lo
 * racconta: una riga per ogni frequenza nuova, con l'avviso se manca la richiesta al pcode o se la tensione detta
 * dopo non basta. Sul PC vero un cambio senza la richiesta può bloccare lo schermo. */
static uint32_t cdclk_khz(uint32_t ctl)
{
    return (ctl & 0x7ff) * 500 + 1000;
}

static int cdclk_level(uint32_t khz)
{
    return khz > 540000 ? 3 : khz > 450000 ? 2 : khz > 337500 ? 1 : 0;
}

static void cdclk_write(HmlIgd *s, uint32_t val)
{
    uint32_t old = R(s, 0x46000), from;
    int on = -1;
    if (!(val & 0x7FF)) {                       /* passo intermedio di i915: frequenza a zero, divisore in override */
        if (!s->cdclk_from) {
            s->cdclk_from = cdclk_khz(old);
        }
        return;
    }
    from = s->cdclk_from ? s->cdclk_from : cdclk_khz(old);
    s->cdclk_from = 0;
    if (from == cdclk_khz(val)) {
        return;                                 /* solo l'override del divisore */
    }
    for (int p = 0; p < 3 && on < 0; p++) {
        on = (R(s, PIPECONF(p)) & (1u << 31)) ? p : -1;
    }
    s->cdclk_changes++;
    SAY("CDCLK: da %u a %u kHz (CDCLK_CTL 0x%08x -> 0x%08x, VCO di DPLL0 %s)%s", from, cdclk_khz(val), old, val,
        ((R(s, 0x6C058) >> 1) & 7) >= 3 ? "8640" : "8100",
        s->cdclk_prep ? ", il pcode era pronto" : ", ERRORE: senza la richiesta al pcode (PREPARE_FOR_CHANGE)");
    if (on >= 0) {
        SAY("CDCLK: cambiato con la pipe %c accesa (i915 spegne prima tutte le pipe; qui l'immagine continua)", 'A' + on);
    }
    s->cdclk_prep = false;
    s->cdclk_notify = true;
}

static void cdclk_pcode(HmlIgd *s, uint32_t mbox)
{
    uint32_t data = R(s, PCODE_DATA), khz = cdclk_khz(R(s, 0x46000));
    if ((mbox & 0xff) != 7) {
        return;
    }
    if (s->cdclk_notify && data <= 3) {         /* dopo un cambio: la tensione (3 vale anche «prepara», come in i915) */
        s->cdclk_notify = false;
        SAY("pcode: CDCLK a %u kHz, livello di tensione %u%s", khz, data,
            (int)data < cdclk_level(khz) ? " ERRORE: troppo basso per questa frequenza" : "");
    } else if (data == 3) {
        if (!s->cdclk_prep) {
            SAY("pcode: pronto al cambio del CDCLK (adesso %u kHz)", khz);
        }
        s->cdclk_prep = true;
    } else if (data <= 3) {
        SAY("pcode: CDCLK a %u kHz, livello di tensione %u%s", khz, data,
            (int)data < cdclk_level(khz) ? " ERRORE: troppo basso per questa frequenza" : "");
    }
}

static void reg_write(HmlIgd *s, uint32_t off, uint32_t val)
{
    trace_reg(s, 'W', off, val);
    if (gt_reg_write(s, off, val) || (s->kbl && kbl_reg_write(s, off, val)) || flip_reg_write(s, off, val)) {
        return;
    }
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
        if ((val & (1u << 31)) && s->mon4k) {
            cdclk_pcode(s, val);
        }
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
    case 0x46000:                               /* CDCLK_CTL: con monitor-4k=on il cambio si racconta */
        if (s->mon4k) {
            cdclk_write(s, val);
        }
        W(s, off, val);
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
        off == 0x44308 || off == 0x44318 || off == 0x44328 || off == 0x44338 ||          /* IIR del GT */
        off == 0x64838) {                                                               /* IIR di un blocco DDI */
        gt_ack(s, off, val);
        W(s, off, R(s, off) & ~val);
        update_irq(s);
        return;
    }
    if (off == 0x941C && s->gt) {                   /* GDRST */
        gt_reset(s, val);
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

/* --- la memoria riservata alla grafica (kbl) --------------------------------------------------------------
 * L'inizio dell'apertura è memoria vera, veloce, finché la GGTT lì punta alla memoria riservata, come la lascia il
 * firmware. Se il driver ci mappa altro, quel pezzo (1 MiB) torna a passare dalla GGTT: altrimenti il processore
 * scriverebbe l'immagine nella memoria riservata e lo schermo la leggerebbe altrove, nera.
 * cfl e skl restano come sono sempre stati: lì i primi 64 MB sono sempre memoria riservata. */
static uint8_t *stolen_ptr(HmlIgd *s, uint64_t phys, int len)
{
    uint64_t base = pci_get_long(PCI_DEVICE(s)->config + 0x5C) & 0xFFF00000u;      /* BDSM */
    if (!s->kbl || !base || phys < base || phys + len > base + s->stolen_size) {
        return NULL;
    }
    return (uint8_t *)memory_region_get_ram_ptr(&s->stolen_mr) + (phys - base);
}

static void gpu_read(HmlIgd *s, uint64_t phys, void *buf, int len)
{
    uint8_t *m = stolen_ptr(s, phys, len);
    if (m) {
        memcpy(buf, m, len);
    } else {
        pci_dma_read(PCI_DEVICE(s), phys, buf, len);
    }
}

static void gpu_write(HmlIgd *s, uint64_t phys, const void *buf, int len)
{
    uint8_t *m = stolen_ptr(s, phys, len);
    if (m) {
        memcpy(m, buf, len);
    } else {
        pci_dma_write(PCI_DEVICE(s), phys, buf, len);
    }
}

static void stolen_check(HmlIgd *s, uint64_t page)
{
    uint64_t base = pci_get_long(PCI_DEVICE(s)->config + 0x5C) & 0xFFF00000u, e = s->gtt[page];
    if (s->kbl && page < s->stolen_size / 4096 && !((e & 1) && (e & 0x7FFFFFF000ull) == base + page * 4096)) {
        memory_region_set_enabled(&s->stolen_win[page / 256], false);
    }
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
        stolen_check(s, (addr - GTT_OFFSET) / 8);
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
        gpu_read(s, phys, &v, size);
    }
    return le64_to_cpu(v);
}

static void aperture_write(void *opaque, hwaddr addr, uint64_t val, unsigned size)
{
    HmlIgd *s = opaque;
    uint64_t phys, v = cpu_to_le64(val);
    if (ggtt_phys(s, addr, &phys)) {
        gpu_write(s, phys, &v, size);
    }
}

static const MemoryRegionOps aperture_ops = {
    .read = aperture_read,
    .write = aperture_write,
    .endianness = DEVICE_LITTLE_ENDIAN,
    .valid = { .min_access_size = 1, .max_access_size = 8 },
    .impl = { .min_access_size = 1, .max_access_size = 8 },
};

/* --- motore 3D «vuoto» --------------------------------------------------------------------------------------
 * Non disegna: legge i comandi che il driver manda ai motori (execlist, come Gen9), esegue quelli che servono a
 * sincronizzarsi (scritture in memoria, interruzioni, registri) e salta il resto, poi dice «finito» come la GPU
 * vera (voci nel buffer di stato dei contesti, CSB, anche nella pagina di stato; interruzione di cambio contesto).
 * Così un driver che aspetta il proprio lavoro (stamp, seqno) va avanti; le immagini 3D restano vuote.
 * Riferimenti: i915 (gt/intel_execlists_submission.c, intel_lrc.c, intel_gpu_commands.h) e GVT-g (cmd_parser.c).
 */
static const uint32_t eng_base[NENGINES]  = { 0x2000, 0x22000, 0x12000, 0x1C000, 0x1A000 };
static const char *const eng_name[NENGINES] = { "rcs", "bcs", "vcs", "vcs2", "vecs" };
static const int eng_bank[NENGINES]  = { 0, 0, 1, 1, 3 };     /* GT_IIR(n) = 0x44308 + 0x10 * n */
static const int eng_shift[NENGINES] = { 0, 16, 0, 16, 0 };
#define GT_ISR(n)          (0x44300 + 0x10 * (n))
#define GT_USER_IRQ        (1u << 0)
#define GT_CTX_SWITCH_IRQ  (1u << 8)
#define CSB_ENTRIES        6
#define CTX_IDLE_ACTIVE    (1u << 0)
#define CTX_ELEMENT_SWITCH (1u << 2)
#define CTX_ACTIVE_IDLE    (1u << 3)
#define CTX_COMPLETE       (1u << 4)
#define PT_ADDR            0x0000FFFFFFFFF000ull

#define GT_LAST            8          /* quanti comandi e salti si ricordano per la diagnosi */
#define GT_MAX_CMDS        4000000    /* oltre, il batch è considerato un ciclo */
#define GT_MAX_TOTAL       (4 * GT_MAX_CMDS)  /* per contesto: oltre, i batch che restano si saltano */
#define GT_MAX_REPORTS     20         /* diagnosi scritte al massimo, per non riempire il registro */

typedef struct GtCtx {
    int e;
    uint64_t lrca;           /* indirizzo GGTT del contesto (pagina 0 = PPHWSP, pagina 1 = registri) */
    int mode;                /* 1 = PPGTT a 3 livelli (4 PDP), 3 = a 4 livelli (PML4) */
    uint64_t pdp[4];
    uint32_t dwords;         /* comandi letti nel batch in corso (limite contro i cicli) */
    uint32_t total;          /* comandi letti nei batch di tutto il contesto */
    bool bad;                /* il batch in corso si abbandona (l'anello invece continua) */
    /* per la diagnosi: conteggi, ultimi comandi e ultimi salti del batch in corso */
    uint32_t noops, jumps, too_deep;
    uint32_t head, size;     /* anello: HEAD all'inizio (con i giri, bit 31:21) e grandezza in byte */
    uint32_t pos;            /* parole dell'anello già lette */
    struct { uint64_t va; uint32_t h; int depth; } last[GT_LAST];
    struct { uint64_t from, to; uint32_t h; } jump[GT_LAST];
} GtCtx;

static int gt_engine_of(uint32_t off)
{
    for (int e = 0; e < NENGINES; e++) {
        if (off >= eng_base[e] && off < eng_base[e] + 0x800) {
            return e;
        }
    }
    return -1;
}

static uint64_t gt_rd64(HmlIgd *s, uint64_t pa)
{
    uint64_t v = 0;
    gpu_read(s, pa, &v, 8);
    return le64_to_cpu(v);
}

/* indirizzo della GPU -> indirizzo fisico (GGTT oppure la PPGTT del contesto) */
static bool gt_xlate(HmlIgd *s, GtCtx *c, bool ggtt, uint64_t va, uint64_t *pa)
{
    if (ggtt || !c) {
        return ggtt_phys(s, va & 0xFFFFFFFFull, pa);
    }
    uint64_t e;
    if (c->mode == 3) {
        e = gt_rd64(s, (c->pdp[0] & PT_ADDR) + ((va >> 39) & 511) * 8);
        if (!(e & 1)) {
            return false;
        }
        e = gt_rd64(s, (e & PT_ADDR) + ((va >> 30) & 511) * 8);
    } else {
        e = c->pdp[(va >> 30) & 3];
    }
    if (!(e & 1)) {
        return false;
    }
    if (c->mode == 3 && (e & 0x80)) {
        *pa = (e & PT_ADDR & ~0x3FFFFFFFull) | (va & 0x3FFFFFFF);
        return true;
    }
    e = gt_rd64(s, (e & PT_ADDR) + ((va >> 21) & 511) * 8);           /* PDE */
    if (!(e & 1)) {
        return false;
    }
    if (e & 0x80) {
        *pa = (e & PT_ADDR & ~0x1FFFFFull) | (va & 0x1FFFFF);
        return true;
    }
    if (e & (1u << 11)) {                                                 /* tabella di pagine da 64 KiB */
        e = gt_rd64(s, (e & PT_ADDR) + ((va >> 16) & 31) * 8);
        *pa = (e & PT_ADDR & ~0xFFFFull) | (va & 0xFFFF);
        return e & 1;
    }
    e = gt_rd64(s, (e & PT_ADDR) + ((va >> 12) & 511) * 8);
    *pa = (e & PT_ADDR) | (va & 0xFFF);
    return e & 1;
}

static bool gt_mem(HmlIgd *s, GtCtx *c, bool ggtt, uint64_t va, void *buf, int len, bool write)
{
    uint8_t *b = buf;
    while (len > 0) {
        int chunk = MIN(len, 4096 - (int)(va & 0xFFF));
        uint64_t pa;
        if (!gt_xlate(s, c, ggtt, va, &pa)) {
            if (!write) {
                memset(b, 0, len);
            }
            return false;
        }
        if (write) {
            gpu_write(s, pa, b, chunk);
        } else {
            gpu_read(s, pa, b, chunk);
        }
        va += chunk;
        b += chunk;
        len -= chunk;
    }
    return true;
}

static void gt_store(HmlIgd *s, GtCtx *c, bool ggtt, uint64_t va, const uint32_t *data, int n)
{
    uint32_t le[4];
    n = MIN(n, 4);
    for (int i = 0; i < n; i++) {
        le[i] = cpu_to_le32(data[i]);
    }
    if (s->gt_debug) {
        SAY("gt:   scrivo %08x%s a %#" PRIx64 " (%s)", data[0], n > 1 ? "+" : "", va, ggtt ? "GGTT" : "PPGTT");
    }
    if (!gt_mem(s, c, ggtt, va, le, 4 * n, true)) {
        LOG(s, "gt: scrittura fuori dalla memoria mappata a %#" PRIx64 " (%s)", va, ggtt ? "GGTT" : "PPGTT");
    }
}

static uint64_t gt_timestamp(void)
{
    return (uint64_t)qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) * 12 / 1000;    /* 12 MHz, come Gen9 */
}

static void gt_irq(HmlIgd *s, int e, uint32_t bit)
{
    raise_event(s, GT_ISR(eng_bank[e]), bit << eng_shift[e]);
}

static void gt_unknown(HmlIgd *s, const char *what, uint32_t dw)
{
    uint64_t key = (3ull << 62) | dw >> 16;
    if (g_hash_table_size(s->seen) < 20000 && !g_hash_table_contains(s->seen, &key)) {
        uint64_t *k = g_new(uint64_t, 1);
        *k = key;
        g_hash_table_add(s->seen, k);
        SAY("gt: %s %08x (saltato)", what, dw);
    }
}

/* Perché un batch è stato abbandonato: solo numeri (indirizzi della GPU e intestazioni dei comandi). */
static void gt_report(HmlIgd *s, GtCtx *c, const char *why, bool ggtt, uint64_t va, int depth)
{
    if (s->gt_reports >= GT_MAX_REPORTS) {
        return;
    }
    s->gt_reports++;
    SAY("gt: %s: %s a %#" PRIx64 " (%s, livello %d): %u comandi, %u NOOP, %u salti, %u batch troppo annidati",
        eng_name[c->e], why, va, ggtt ? "GGTT" : "PPGTT", depth, c->dwords, c->noops, c->jumps, c->too_deep);
    for (uint32_t k = c->jumps > GT_LAST ? c->jumps - GT_LAST : 0; k < c->jumps; k++) {
        SAY("gt:   salto %u: %08x da %#" PRIx64 " a %#" PRIx64, k + 1, c->jump[k % GT_LAST].h,
            c->jump[k % GT_LAST].from, c->jump[k % GT_LAST].to);
    }
    for (uint32_t k = c->dwords > GT_LAST ? c->dwords - GT_LAST : 0; k < c->dwords; k++) {
        SAY("gt:   comando %u: %08x a %#" PRIx64 " (livello %d)", k + 1, c->last[k % GT_LAST].h,
            c->last[k % GT_LAST].va, c->last[k % GT_LAST].depth);
    }
}

/* MI_DISPLAY_FLIP: piano in 12:8 (0-2 = piano 1 di A, B, C; 4-12 = piani 2, 3 e 4), passo e tiling nella seconda parola
 * (non per i cambi asincroni), indirizzo GGTT e tipo nella terza */
static void gt_display_flip(HmlIgd *s, const uint32_t *d)
{
    int code = (d[0] >> 8) & 0x1F, p = code < 3 ? code : (code - 4) % 3, n = code < 3 ? 0 : (code - 4) / 3 + 1;
    bool async = (d[2] & 3) == 1;
    if (code == 3 || code > 12) {
        gt_unknown(s, "MI_DISPLAY_FLIP di un piano che non esiste", d[0]);
        return;
    }
    if (!async) {
        uint32_t stride = PLANE_STRIDE(p) + PLANE(n), ctl = PLANE_CTL(p) + PLANE(n);
        if ((d[1] >> 6) & 0x3FF) {
            W(s, stride, (R(s, stride) & ~0x3FFu) | ((d[1] >> 6) & 0x3FF));
        }
        W(s, ctl, (R(s, ctl) & ~(7u << 10)) | ((d[1] & 7) << 10));
    }
    plane_flip(s, p, n, d[2] & ~0xFFFu, async, FLIP_CS);
}

/* MI_WAIT_FOR_EVENT su un cambio in attesa: qui il motore non si può fermare, quindi il cambio si fa subito. Così ciò che
 * segue nell'anello («l'immagine vecchia è libera») resta vero. Le attese del vblank e delle righe passano e basta. */
static void gt_wait_flip(HmlIgd *s, uint32_t h)
{
    static const uint8_t bit[3][NPLANES] = { { 1, 2, 6, 17 }, { 9, 10, 7, 18 }, { 15, 20, 16, 19 } };
    for (int p = 0; p < 3; p++) {
        for (int n = 0; n < NPLANES; n++) {
            if ((h & (1u << bit[p][n])) && (s->flip_pending[p] & (1u << n))) {
                s->flip_waits++;
                flip_finish(s, p, n);
            }
        }
    }
}

/* HEAD dopo n parole dell'anello, con il conteggio dei giri nei bit 31:21 come il registro vero */
static uint32_t gt_ring_head(const GtCtx *c, uint32_t n)
{
    uint32_t o = (c->head & 0x1FFFFC) + 4 * n, turns = c->head >> 21;
    if (o >= c->size) {
        o -= c->size;
        turns++;
    }
    return turns << 21 | o;
}

#include "hml-igd-inv.h"
#include "hml-igd-3d.h"

/* Esegue una sequenza di comandi; buf = i comandi già letti (anello) oppure NULL e si legge dalla memoria (batch). */
static void gt_run(HmlIgd *s, GtCtx *c, const uint32_t *buf, uint32_t nbuf, bool ggtt, uint64_t va, int depth)
{
    uint32_t i = 0;
    while (!c->bad) {
        uint32_t d[16] = { 0 };          /* 16: i blit hanno 10 parole, STATE_BASE_ADDRESS 19 (ne servono 12) */
        if (buf) {
            if (i >= nbuf) {
                return;
            }
            for (int k = 0; k < 16 && i + k < nbuf; k++) {
                d[k] = buf[i + k];
            }
        } else {
            uint64_t pa;
            /* memoria non mappata: una GPU vera darebbe un errore di pagina. Letta come zeri sarebbe una fila di NOOP
             * senza fine: il batch si chiude qui e l'anello continua. */
            if (!gt_xlate(s, c, ggtt, va + 4ull * i, &pa)) {
                gt_report(s, c, "batch in memoria non mappata, chiuso", ggtt, va + 4ull * i, depth);
                c->bad = true;
                return;
            }
            gt_mem(s, c, ggtt, va + 4ull * i, d, sizeof(d), false);
            for (int k = 0; k < 16; k++) {
                d[k] = le32_to_cpu(d[k]);
            }
        }
        if (c->dwords >= GT_MAX_CMDS) {
            gt_report(s, c, "troppi comandi, batch chiuso (ciclo?)", ggtt, va + 4ull * i, depth);
            c->bad = true;
            return;
        }
        uint32_t h = d[0], type = h >> 29, len = 1;
        c->last[c->dwords % GT_LAST].va = va + 4ull * i;
        c->last[c->dwords % GT_LAST].h = h;
        c->last[c->dwords % GT_LAST].depth = depth;
        c->dwords++;
        c->total += !buf;
        c->noops += h == 0;
        if (s->inv) {
            inv_count(s, c->e, h);
        }
        if (s->gt_debug && c->dwords < 400) {
            SAY("gt:   %s[%u] %08x %08x %08x %08x %08x %08x", depth ? "batch" : "anello", i, d[0], d[1], d[2], d[3],
                d[4], d[5]);
        }
        if (type == 0) {                                          /* MI_* */
            uint32_t op = (h >> 23) & 0x3F;
            /* lunghezza: 6 bit di solito (gli altri sono flag), 8 per LRI/MATH/SRM/LRM/ATOMIC, 10 per STORE_DATA_IMM */
            uint32_t lm = op == 0x20 ? 0x3FF : (op == 0x22 || op == 0x1A || op == 0x24 || op == 0x29 || op == 0x2F)
                          ? 0xFF : 0x3F;
            len = op < 0x10 ? 1 : (h & lm) + 2;
            switch (op) {
            case 0x00: case 0x04: case 0x05: case 0x08: case 0x0B:              /* NOOP, ARB, ... */
                break;
            case 0x03:                                            /* MI_WAIT_FOR_EVENT */
                gt_wait_flip(s, h);
                break;
            case 0x07: {                                          /* MI_REPORT_HEAD: fin dove è stato letto l'anello */
                /* il driver di Apple conta così i posti liberi: senza risposta, dopo un giro (32 KB) crede fermo il
                 * motore e lo riavvia. Parola 4 della pagina di stato (i915, intel_read_status_page). Non verificato se
                 * con le execlist sia quella del contesto o quella del motore: si scrive in tutte e due. */
                uint32_t v = gt_ring_head(c, buf ? i + 1 : c->pos), hws = R(s, eng_base[c->e] + 0x80) & ~0xFFFu;
                gt_store(s, c, true, c->lrca + 0x10, &v, 1);
                if (hws) {
                    gt_store(s, c, true, hws + 0x10, &v, 1);
                }
                break;
            }
            case 0x02:                                            /* MI_USER_INTERRUPT */
                gt_irq(s, c->e, GT_USER_IRQ);
                break;
            case 0x0A:                                            /* MI_BATCH_BUFFER_END */
                if (!buf) {
                    return;
                }
                break;
            case 0x20: {                                          /* MI_STORE_DATA_IMM */
                uint64_t a = ((uint64_t)(d[2] & 0xFFFF) << 32) | (d[1] & ~3u);
                gt_store(s, c, h & (1u << 22), a, &d[3], MIN(len - 3, 2));
                break;
            }
            case 0x21: {                                          /* MI_STORE_DATA_INDEX: nella PPHWSP */
                gt_store(s, c, true, c->lrca + (d[1] & 0xFFC), &d[2], MIN(len - 2, 2));
                break;
            }
            case 0x22:                                            /* MI_LOAD_REGISTER_IMM */
                for (uint32_t k = 1; k + 1 < len; k += 2) {
                    uint32_t r, v;
                    if (buf) {
                        r = i + k + 1 < nbuf ? buf[i + k] : 0;
                        v = i + k + 1 < nbuf ? buf[i + k + 1] : 0;
                    } else {
                        uint32_t p[2];
                        gt_mem(s, c, ggtt, va + 4ull * (i + k), p, 8, false);
                        r = le32_to_cpu(p[0]);
                        v = le32_to_cpu(p[1]);
                    }
                    r &= 0x7FFFFC;
                    if (r == 0x22200) {                            /* BCS_SWCTRL, con maschera nei bit alti */
                        s->bcs_swctrl = (s->bcs_swctrl & ~(v >> 16)) | (v & (v >> 16) & 0xFFFF);
                    }
                    if (display_reg(r)) {
                        reg_write(s, r, v);                        /* per esempio un cambio di immagine */
                    }
                }
                break;
            case 0x24: {                                          /* MI_STORE_REGISTER_MEM */
                uint32_t v = reg_read_raw(s, d[1] & 0x7FFFFC);
                gt_store(s, c, h & (1u << 22), ((uint64_t)(d[3] & 0xFFFF) << 32) | (d[2] & ~3u), &v, 1);
                break;
            }
            case 0x26: {                                          /* MI_FLUSH_DW */
                uint32_t op2 = (h >> 14) & 3;
                uint64_t a = ((uint64_t)(d[2] & 0xFFFF) << 32) | (d[1] & ~7u);
                bool idx = h & (1u << 21), g = idx || (d[1] & (1u << 2));
                if (idx) {
                    a = c->lrca + (d[1] & 0xFF8);
                }
                if (op2 == 1) {
                    gt_store(s, c, g, a, &d[3], len >= 5 ? 2 : 1);
                } else if (op2 == 3) {
                    uint64_t t = gt_timestamp();
                    uint32_t tv[2] = { (uint32_t)t, (uint32_t)(t >> 32) };
                    gt_store(s, c, g, a, tv, 2);
                }
                if (h & (1u << 8)) {
                    gt_irq(s, c->e, GT_USER_IRQ);
                }
                break;
            }
            case 0x31: {                                          /* MI_BATCH_BUFFER_START */
                uint64_t a = ((uint64_t)(d[2] & 0xFFFF) << 32) | (d[1] & ~3u);
                bool g = !(h & (1u << 8));
                if (buf) {                                        /* un batch nuovo: limite e conteggi ripartono */
                    c->pos = i + len;
                    c->dwords = c->noops = c->jumps = c->too_deep = 0;
                }
                c->jump[c->jumps % GT_LAST].from = va + 4ull * i;
                c->jump[c->jumps % GT_LAST].to = a;
                c->jump[c->jumps % GT_LAST].h = h;
                c->jumps++;
                if (buf || (h & (1u << 22))) {                    /* dall'anello, o batch di secondo livello */
                    if (c->total >= GT_MAX_TOTAL) {
                        gt_report(s, c, "contesto troppo lungo, batch saltato", g, a, depth);
                    } else if (depth < 3) {
                        gt_run(s, c, NULL, 0, g, a, depth + 1);
                    } else {
                        c->too_deep++;
                    }
                    if (buf) {
                        /* batch abbandonato: l'anello va avanti lo stesso, così il driver riceve il suo «finito» */
                        c->bad = false;
                        c->dwords = 0;
                    }
                    break;
                }
                ggtt = g;                                         /* batch concatenato: si continua di là */
                va = a;
                i = 0;
                continue;
            }
            case 0x36: {                                          /* MI_CONDITIONAL_BATCH_BUFFER_END */
                uint64_t a = ((uint64_t)(d[3] & 0xFFFF) << 32) | (d[2] & ~7u);
                uint32_t v[2] = { 0, 0 };
                /* il batch continua solo se il valore in memoria è maggiore di quello nel comando */
                if (!buf && (h & (1u << 21)) && gt_mem(s, c, h & (1u << 22), a, v, sizeof(v), false)) {
                    uint32_t m = le32_to_cpu(v[0]);
                    if (h & (1u << 19)) {                         /* con maschera: la seconda parola */
                        m &= le32_to_cpu(v[1]);
                    }
                    if (m <= d[1]) {
                        c->bad = depth > 1;                       /* da un secondo livello chiude anche il primo */
                        return;
                    }
                }
                break;
            }
            case 0x14:                                            /* MI_DISPLAY_FLIP */
                gt_display_flip(s, d);
                break;
            case 0x1A: case 0x1C: case 0x29: case 0x2A: case 0x2F: case 0x12: case 0x13: case 0x28:
                break;                                            /* MATH, SEMAPHORE_WAIT, LRM, LRR, ATOMIC, ... */
            default:
                gt_unknown(s, "MI", h);
            }
        } else if (type == 3) {                                   /* 3D / media */
            uint32_t op = h >> 16;
            len = (op == 0x6904 || op == 0x780B || (h >> 27) == 0x0D) ? 1 : (h & 0xFF) + 2;
            if (s->d3d) {                                         /* disegno-3d=on (F10): stato 3D e 3DPRIMITIVE */
                d3_cmd(s, c, buf ? buf + i : NULL, buf ? nbuf - i : 0, len, ggtt, va + 4ull * i);
            }
            if ((h & 0xFFFF0000) == 0x7A000000) {                 /* PIPE_CONTROL */
                uint32_t f = d[1], op2 = (f >> 14) & 3;
                bool idx = f & (1u << 21), g = idx || (f & (1u << 24));
                uint64_t a = idx ? c->lrca + (d[2] & 0xFF8) : ((uint64_t)(d[3] & 0xFFFF) << 32) | (d[2] & ~7u);
                if (op2 == 1) {
                    gt_store(s, c, g, a, &d[4], len >= 6 ? 2 : 1);
                } else if (op2 == 2 || op2 == 3) {
                    uint64_t t = op2 == 3 ? gt_timestamp() : 0;
                    uint32_t tv[2] = { (uint32_t)t, (uint32_t)(t >> 32) };
                    gt_store(s, c, g, a, tv, 2);
                }
                if (f & (1u << 8)) {
                    gt_irq(s, c->e, GT_USER_IRQ);
                }
            }
            if (s->inv) {
                inv_3d(s, c, buf ? !c->pdp[0] : ggtt, d, len);
            }
        } else if (type == 2) {                                   /* 2D (copia) */
            len = (h & 0xFF) + 2;
            if (s->inv || s->blit) {
                gt_blt(s, c, buf ? !c->pdp[0] : ggtt, d, len);
            }
            if (s->d3d) {
                d3_get(s)->op2[(h >> 22) & 0x7F]++;
            }
        } else {
            gt_unknown(s, "comando", h);
        }
        i += len;
    }
}

/* Un contesto: legge i registri salvati (anello, PDP), esegue l'anello da HEAD a TAIL e salva HEAD = TAIL. */
static void gt_run_context(HmlIgd *s, int e, uint64_t desc)
{
    uint32_t base = eng_base[e];
    GtCtx c = { .e = e, .lrca = desc & 0xFFFFF000u, .mode = (desc >> 3) & 3 };
    uint32_t st[1024];
    gt_mem(s, NULL, true, c.lrca + 4096, st, sizeof(st), false);
    int head_i = -1, tail_i = -1, start_i = -1, ctl_i = -1;
    for (int i = 0; i < 1024;) {
        uint32_t dw = le32_to_cpu(st[i]);
        if ((dw >> 23) == 0x22) {                                 /* MI_LOAD_REGISTER_IMM */
            int n = (dw & 0xFF) + 1;
            for (int k = i + 1; k + 1 <= i + n && k + 1 < 1024; k += 2) {
                uint32_t r = le32_to_cpu(st[k]) & 0x7FFFFC;
                uint32_t v = le32_to_cpu(st[k + 1]);
                if (r == base + 0x34) {
                    head_i = k + 1;
                } else if (r == base + 0x30) {
                    tail_i = k + 1;
                } else if (r == base + 0x38) {
                    start_i = k + 1;
                } else if (r == base + 0x3C) {
                    ctl_i = k + 1;
                } else if (r >= base + 0x270 && r < base + 0x290) {
                    int p = (r - base - 0x270) / 8;
                    c.pdp[p] = (r & 4) ? deposit64(c.pdp[p], 32, 32, v) : deposit64(c.pdp[p], 0, 32, v);
                }
            }
            i += n + 1;
        } else if (dw == 0x05000000) {                            /* MI_BATCH_BUFFER_END */
            break;
        } else {
            i++;
        }
    }
    if (head_i < 0 || tail_i < 0 || start_i < 0 || ctl_i < 0) {
        SAY("gt: %s: contesto %#" PRIx64 " senza registri dell'anello", eng_name[e], c.lrca);
        return;
    }
    uint32_t head = le32_to_cpu(st[head_i]), tail = le32_to_cpu(st[tail_i]) & 0x1FFFF8;
    uint32_t start = le32_to_cpu(st[start_i]) & ~0xFFFu, ctl = le32_to_cpu(st[ctl_i]);
    uint32_t size = (((ctl >> 12) & 0x1FF) + 1) * 4096, h = head & 0x1FFFFC;
    if (h >= size || tail >= size) {
        SAY("gt: %s: anello non valido (head %#x tail %#x size %#x)", eng_name[e], h, tail, size);
        return;
    }
    uint32_t n = ((tail + size - h) % size) / 4;
    if (s->gt_debug) {
        SAY("gt: %s: contesto %#" PRIx64 " modo %d, anello %#x head %#x tail %#x (%u comandi)", eng_name[e], c.lrca,
            c.mode, start, h, tail, n);
    }
    if (n) {
        uint32_t *ring = g_new(uint32_t, n);
        for (uint32_t k = 0, o = h; k < n; k++, o = (o + 4) % size) {
            uint32_t v;
            gt_mem(s, NULL, true, start + o, &v, 4, false);
            ring[k] = le32_to_cpu(v);
        }
        c.head = head;
        c.size = size;
        gt_run(s, &c, ring, n, true, 0, 0);
        g_free(ring);
    }
    uint32_t turns = (head >> 21) + (tail < h);                   /* un giro in più se si è tornati all'inizio */
    uint32_t nh = cpu_to_le32(turns << 21 | tail);
    gt_mem(s, NULL, true, c.lrca + 4096 + 4ull * head_i, &nh, 4, true);
    W(s, base + 0x34, le32_to_cpu(nh));
    W(s, base + 0x30, tail);
    W(s, base + 0x38, start);
    W(s, base + 0x3C, ctl);
    s->eng[e].runs++;
    s->eng[e].cmds += n;
}

/* Il diario: L = lavoro mandato dal driver (i due contesti), C = voce nel CSB (stato, contesto), I = interruzione
 * (IIR, scritture del CSB), A = il driver ha tolto l'interruzione. Solo numeri. */
static void gt_note(HmlIgd *s, int e, char what, uint32_t a, uint32_t b)
{
    Engine *g = &s->eng[e];
    uint32_t i = g->ndiary++ % GT_DIARIO;
    g->diary[i].t = qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL);
    g->diary[i].what = what;
    g->diary[i].a = a;
    g->diary[i].b = b;
}

/* Il driver toglie un'interruzione del GT (scrive nell'IIR) */
static void gt_ack(HmlIgd *s, uint32_t off, uint32_t val)
{
    for (int e = 0; e < NENGINES; e++) {
        if (off == GT_ISR(eng_bank[e]) + 8 && (R(s, off) & val & (GT_CTX_SWITCH_IRQ << eng_shift[e]))) {
            gt_note(s, e, 'A', R(s, off), val);
        }
    }
}

/* GDRST: il driver riavvia uno o più motori. Come la GPU vera: la coda si svuota e il CSB riparte dalla voce 0
 * (i915, reset_csb_pointers). La pagina di stato non si tocca: la rimette a posto il driver. */
static void gt_reset(HmlIgd *s, uint32_t val)
{
    static const uint32_t bit[NENGINES] = { 1u << 1, 1u << 3, 1u << 2, 1u << 7, 1u << 4 };
    int64_t now = qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL);
    s->gt_resets++;
    for (int e = 0; e < NENGINES; e++) {
        Engine *g = &s->eng[e];
        uint32_t base = eng_base[e];
        if (!(val & (bit[e] | 1u))) {
            continue;
        }
        if (s->gt_resets <= 4 && g->ndiary) {
            SAY("gt lavori riavvio n. %u del motore %s (GDRST %#x): in coda %d, ELSP a meta' %d, IIR %08x IMR %08x IER %08x, "
                "CSB scritto fino a %u", s->gt_resets, eng_name[e], val, g->qn, g->elsp_n, R(s, GT_ISR(eng_bank[e]) + 8),
                R(s, GT_ISR(eng_bank[e]) + 4), R(s, GT_ISR(eng_bank[e]) + 0xC), g->csb_wp);
            for (uint32_t k = g->ndiary > GT_DIARIO ? g->ndiary - GT_DIARIO : 0; k < g->ndiary; k++) {
                SAY("gt lavori riavvio:   %s -%" PRId64 " us %c %08x %08x", eng_name[e], (now - g->diary[k % GT_DIARIO].t) / 1000,
                    g->diary[k % GT_DIARIO].what, g->diary[k % GT_DIARIO].a, g->diary[k % GT_DIARIO].b);
            }
        }
        g->qh = g->qn = g->elsp_n = 0;
        g->next = g->limit = 0;
        g->ndiary = 0;
        g->csb_wp = CSB_ENTRIES - 1;
        W(s, base + 0x3A0, 0x7);                                  /* il valore dopo un riavvio: nessuna voce */
        W(s, base + 0x234, 0);
        W(s, base + 0x238, 0);
        W(s, base + 0x30, 0);
        W(s, base + 0x34, 0);
    }
}

static void gt_csb(HmlIgd *s, int e, uint32_t status, uint32_t id)
{
    Engine *g = &s->eng[e];
    gt_note(s, e, 'C', status, id);
    uint32_t base = eng_base[e];
    g->csb_wp = (g->csb_wp + 1) % CSB_ENTRIES;
    if (s->gt_debug) {
        SAY("gt: %s: CSB[%u] = %#x contesto %#x (HWS %#x)", eng_name[e], g->csb_wp, status, id,
            R(s, eng_base[e] + 0x80));
    }
    W(s, base + 0x370 + 8 * g->csb_wp, status);
    W(s, base + 0x374 + 8 * g->csb_wp, id);
    W(s, base + 0x3A0, (R(s, base + 0x3A0) & ~0xFu) | g->csb_wp);
    uint32_t hws = R(s, base + 0x80) & ~0xFFFu;
    if (hws) {
        uint32_t v[2] = { cpu_to_le32(status), cpu_to_le32(id) }, wp = cpu_to_le32(g->csb_wp);
        gt_mem(s, NULL, true, hws + 4 * (0x10 + 2 * g->csb_wp), v, 8, true);
        gt_mem(s, NULL, true, hws + 4 * 0x1F, &wp, 4, true);
    }
}

/* Una richiesta: le voci nel CSB e l'interruzione */
static void gt_submit(HmlIgd *s, int e, const uint64_t *el)
{
    bool v0 = el[0] & 1, v1 = el[1] & 1;
    if (!v0 && !v1) {
        return;
    }
    gt_csb(s, e, CTX_IDLE_ACTIVE, (uint32_t)((v0 ? el[0] : el[1]) >> 32));
    if (v0) {
        gt_run_context(s, e, el[0]);
    }
    if (v0 && v1) {
        gt_csb(s, e, CTX_ELEMENT_SWITCH | CTX_COMPLETE, (uint32_t)(el[0] >> 32));
    }
    if (v1) {
        gt_run_context(s, e, el[1]);
    }
    gt_csb(s, e, CTX_ACTIVE_IDLE | CTX_COMPLETE, (uint32_t)((v1 ? el[1] : el[0]) >> 32));
    W(s, eng_base[e] + 0x234, 0);                                  /* EXECLIST_STATUS: fermo */
    W(s, eng_base[e] + 0x238, (uint32_t)((v1 ? el[1] : el[0]) >> 32));
    gt_irq(s, e, GT_CTX_SWITCH_IRQ);
    gt_note(s, e, 'I', R(s, GT_ISR(eng_bank[e]) + 8), s->eng[e].csb_wp);
}

/* Una richiesta per volta e per motore. Il CSB ha sei voci e una richiesta ne scrive due o tre: con tre richieste
 * insieme il puntatore torna dov'era e il driver, che guarda se è cambiato, non vede niente di finito. Perciò la
 * richiesta dopo parte quando il driver ha tolto l'interruzione di quella prima, più un momento per leggere le voci;
 * se non la toglie entro 100 ms si va avanti lo stesso. */
static void gt_tick(void *opaque)
{
    HmlIgd *s = opaque;
    int64_t now = qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL);
    bool again = false;
    for (int e = 0; e < NENGINES; e++) {
        Engine *g = &s->eng[e];
        if (!g->qn) {
            continue;
        }
        if ((R(s, GT_ISR(eng_bank[e]) + 8) & (GT_CTX_SWITCH_IRQ << eng_shift[e])) && now < g->limit) {
            g->held++;
            g->next = now + 100000;
        }
        if (now < g->next) {
            again = true;
            continue;
        }
        g->late += g->limit && now >= g->limit
                   && (R(s, GT_ISR(eng_bank[e]) + 8) & (GT_CTX_SWITCH_IRQ << eng_shift[e]));
        uint64_t el[2] = { g->q[g->qh][0], g->q[g->qh][1] };
        g->qh = (g->qh + 1) % EQ;
        g->qn--;
        gt_submit(s, e, el);
        g->next = now + 100000;
        g->limit = now + 100000000;
        again |= g->qn > 0;
    }
    if (again) {
        timer_mod(s->gt_timer, now + 50000);
    }
}

/* ELSP: quattro scritture (elemento 1 alto, basso, elemento 0 alto, basso); alla quarta il motore parte */
static void gt_elsp(HmlIgd *s, int e, uint32_t val)
{
    Engine *g = &s->eng[e];
    g->elsp[g->elsp_n++] = val;
    if (g->elsp_n < 4) {
        return;
    }
    g->elsp_n = 0;
    if (g->qn == EQ) {
        SAY("gt: %s: troppe richieste in coda", eng_name[e]);
        return;
    }
    uint64_t *el = g->q[(g->qh + g->qn++) % EQ];
    el[1] = ((uint64_t)g->elsp[0] << 32) | g->elsp[1];
    el[0] = ((uint64_t)g->elsp[2] << 32) | g->elsp[3];
    g->qmax = MAX(g->qmax, g->qn);
    gt_note(s, e, 'L', (el[0] & 1) ? g->elsp[2] : ~0u, (el[1] & 1) ? g->elsp[0] : ~0u);
    if (!s->gt_started) {
        s->gt_started = true;
        SAY("gt: primo lavoro sul motore %s (contesto %#x)", eng_name[e], g->elsp[3] & ~0xFFFu);
    }
    timer_mod(s->gt_timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + 20000);   /* 20 µs dopo, come una GPU svelta */
}

/* registri dei motori: true se gestito qui */
static bool gt_reg_write(HmlIgd *s, uint32_t off, uint32_t val)
{
    int e = gt_engine_of(off);
    if (e < 0 || !s->gt) {
        return false;
    }
    uint32_t r = off - eng_base[e];
    if (r == 0x230) {
        gt_elsp(s, e, val);
        return true;
    }
    if (r == 0x3A0) {                                             /* RING_CONTEXT_STATUS_PTR, «masked» */
        uint32_t mask = val >> 16, v = (R(s, off) & ~mask) | (val & mask);
        W(s, off, v & 0xFFFF);
        if (mask & 0xF) {
            s->eng[e].csb_wp = (v & 0xF) < CSB_ENTRIES ? (v & 0xF) : CSB_ENTRIES - 1;
        }
        return true;
    }
    if (r == 0x29C || r == 0x244 || r == 0x9C) {                  /* MODE, CONTEXT_CONTROL, MI_MODE: «masked» */
        uint32_t mask = val >> 16;
        W(s, off, (R(s, off) & ~mask) | (val & mask));
        return true;
    }
    return false;
}

static bool gt_reg_read(HmlIgd *s, uint32_t off, uint32_t *v)
{
    int e = gt_engine_of(off);
    if (e < 0) {
        return false;
    }
    uint32_t r = off - eng_base[e];
    switch (r) {
    case 0x358: *v = (uint32_t)gt_timestamp(); return true;        /* RING_TIMESTAMP */
    case 0x35C: *v = gt_timestamp() >> 32; return true;
    case 0x3A8: *v = (uint32_t)gt_timestamp(); return true;        /* CTX_TIMESTAMP */
    case 0x9C:  *v = R(s, off) | (1u << 9); return true;           /* MI_MODE: MODE_IDLE */
    case 0x74:  *v = R(s, eng_base[e] + 0x34) & 0x1FFFFC; return true;  /* ACTHD = HEAD */
    }
    return false;
}

/* --- vblank e immagine ------------------------------------------------------------------------------- */
/* modello=kbl: la fine della riga «stato», con il transcoder EDP (sulla sua pipe), l'uscita A e il pannello */
static void edp_state(HmlIgd *s, char *st, size_t n)
{
    uint32_t f = R(s, TRANS_DDI_FUNC_CTL_EDP), pp = R(s, PP_CONTROL);
    int p = edp_pipe(s), o;
    if (f & (1u << 31)) {
        o = snprintf(st, n, "TEDP:%s ->A pipe%s piano%s ",
                     (const char *[]){ "HDMI", "DVI", "DP", "MST", "FDI", "?", "?", "?" }[(f >> 24) & 7],
                     p >= 0 ? "+" : "-", p >= 0 && (R(s, PLANE_CTL(p)) & (1u << 31)) ? "+" : "-");
        if (p >= 0) {
            o += snprintf(st + o, n - o, "(pipe %c) ", 'A' + p);
        }
    } else {
        o = snprintf(st, n, "TEDP:- pipe%s piano- ", (R(s, PIPECONF_EDP) & (1u << 31)) ? "+" : "-");
    }
    snprintf(st + o, n - o, "| DDI A%s B%s C%s D%s | DPLL_CTRL2 %08x | pannello %s, luce%s",
             (R(s, DDI_BUF_CTL(PORT_A)) & (1u << 31)) ? "+" : "-", (R(s, DDI_BUF_CTL(PORT_B)) & (1u << 31)) ? "+" : "-",
             (R(s, DDI_BUF_CTL(PORT_C)) & (1u << 31)) ? "+" : "-", (R(s, DDI_BUF_CTL(PORT_D)) & (1u << 31)) ? "+" : "-",
             R(s, 0x6C05C), (pp & PP_POWER_ON) ? "acceso" : (pp & PP_FORCE_VDD) ? "solo VDD" : "spento",
             backlight_percent(s) ? "+" : "-");
}

/* --- monitor-4k=on: il modo acceso dal driver, misurato -------------------------------------------------
 * Dai registri come li ha scritti il driver: misure e totali dal transcoder, frequenza dei punti dalla DPLL dell'uscita
 * (HDMI: DCO e divisori di DPLL_CFGCR1/2) o dal rapporto LINK_M/N (DisplayPort), CDCLK da CDCLK_CTL. Le formule sono
 * quelle di i915 (skl_ddi_wrpll_get_freq, skl_ddi_lcpll_get_freq, intel_dp_get_m_n, skl_get_cdclk). Solo con
 * monitor-4k=on il monitor rifiuta un segnale fuori dai limiti (mode_limit) e il vblank segue il modo. */
typedef struct ModeInfo {
    int w, h, htotal, vtotal, lanes, bpp;
    uint32_t clock, tmds, link, cdclk, refresh;    /* kHz; refresh in mHz */
} ModeInfo;

static void mode_read(HmlIgd *s, int t, int port, ModeInfo *m)
{
    static const uint32_t dp_rate[8] = { 540000, 270000, 162000, 324000, 216000, 432000, 0, 0 };
    static const int bpp[8] = { 24, 30, 18, 36, 0, 0, 0, 0 };
    static const int pdiv[8] = { 1, 2, 3, 0, 7, 0, 0, 0 }, kdiv[4] = { 5, 2, 3, 1 };
    uint32_t f = R(s, TRANS_DDI_FUNC_CTL(t)), c1 = R(s, 0x6C058), c2 = R(s, 0x6C05C);
    uint32_t ht = R(s, 0x60000 + 0x1000 * t), vt = R(s, VTOTAL(t));
    int sel = (c2 >> (port * 3 + 1)) & 3;
    memset(m, 0, sizeof(*m));
    m->w = (ht & 0x1fff) + 1;
    m->htotal = ((ht >> 16) & 0x1fff) + 1;
    m->h = (vt & 0x1fff) + 1;
    m->vtotal = ((vt >> 16) & 0x1fff) + 1;
    m->bpp = bpp[(f >> 20) & 7];
    m->cdclk = (R(s, 0x46000) & 0x7ff) * 500 + 1000;
    if (((f >> 24) & 7) == 2) {                          /* DisplayPort: velocità del collegamento dalla DPLL, punti da M/N */
        uint32_t lm = R(s, 0x60040 + 0x1000 * t) & 0xffffff, ln = R(s, 0x60044 + 0x1000 * t) & 0xffffff;
        m->link = dp_rate[(c1 >> (sel * 6 + 1)) & 7];
        m->lanes = ((f >> 1) & 7) + 1;
        m->clock = ln ? (uint64_t)lm * m->link / ln : 0;
        m->tmds = m->clock;                              /* l'LSPCON in PCON manda l'HDMI a 8 bit: TMDS = punti */
    } else if (sel > 0 && ((c1 >> (sel * 6 + 5)) & 1)) {   /* HDMI: DPLL1-3 in modo HDMI */
        uint32_t r1 = R(s, 0x6C040 + (sel - 1) * 8), r2 = R(s, 0x6C044 + (sel - 1) * 8);
        int p0 = pdiv[(r2 >> 2) & 7], p1 = (r2 & (1u << 7)) ? (r2 >> 8) & 0xff : 1, p2 = kdiv[(r2 >> 5) & 3];
        uint64_t dco = (uint64_t)(r1 & 0x1ff) * 24000 + (uint64_t)((r1 >> 9) & 0x7fff) * 24000 / 0x8000;
        m->tmds = p0 && p1 ? dco / ((uint64_t)p0 * p1 * p2 * 5) : 0;
        m->clock = m->bpp ? (uint64_t)m->tmds * 24 / m->bpp : m->tmds;
    } else if (sel > 0) {                                /* HDMI su una DPLL in modo DisplayPort: un orologio fisso */
        m->tmds = dp_rate[(c1 >> (sel * 6 + 1)) & 7] / 2;
        m->clock = m->bpp ? (uint64_t)m->tmds * 24 / m->bpp : m->tmds;
    }
    if (m->clock && m->htotal > 1 && m->vtotal > 1) {
        m->refresh = (uint64_t)m->clock * 1000000 / ((uint64_t)m->htotal * m->vtotal);
    }
}

/* la pipe (= transcoder) accesa verso l'uscita, o -1 */
static int mode_pipe(HmlIgd *s, int port)
{
    for (int t = 0; t < 3; t++) {
        uint32_t f = R(s, TRANS_DDI_FUNC_CTL(t));
        if ((f & (1u << 31)) && ((f >> 28) & 7) == (uint32_t)port && (R(s, PIPECONF(t)) & (1u << 31))) {
            return t;
        }
    }
    return -1;
}

/* i limiti veri che il monitor finto controlla: false (e il motivo) se sul PC vero lo schermo resterebbe nero o rotto.
 * CDCLK: su Gen9 la frequenza dei punti di una pipe non può superarlo (i915, intel_pixel_rate_to_cdclk). HDMI diretta
 * di Skylake/Kaby Lake/Coffee Lake: 300 MHz (HDMI 1.4, i915 intel_hdmi_source_max_tmds_clock); LSPCON in LS: come un
 * adattatore DP++ di tipo 2, 300 MHz; il monitor finto: 600 MHz (il suo blocco HDMI Forum). DisplayPort 8b/10b: la
 * banda del collegamento è velocità x corsie x 8 bit. */
static bool mode_limit(HmlIgd *s, int t, int port, int mode, char *why, size_t n)
{
    Sink *k = &s->sink[port];
    ModeInfo m;
    mode_read(s, t, port, &m);
    if (!m.clock) {
        return true;                                     /* orologio non letto: il monitor non giudica */
    }
    if (m.clock > m.cdclk) {
        snprintf(why, n, "NESSUN SEGNALE: %ux%d a %u kHz con il CDCLK a %u kHz: sul PC vero l'immagine si rompe", m.w, m.h,
                 m.clock, m.cdclk);
    } else if (mode == 2 && m.link && m.bpp && (uint64_t)m.clock * m.bpp > (uint64_t)m.link * 8 * m.lanes) {
        snprintf(why, n, "NESSUN SEGNALE: il collegamento DisplayPort (%u kHz x%d) non basta per %ux%d a %u kHz", m.link,
                 m.lanes, m.w, m.h, m.clock);
    } else if (mode < 2 && k->hdmi_only && m.tmds > 300000) {
        snprintf(why, n, "NESSUN SEGNALE: HDMI a %u kHz, oltre i 300 MHz dell'uscita HDMI 1.4 della scheda", m.tmds);
    } else if (mode < 2 && k->lspcon && k->lspcon_mode == 0 && m.tmds > 300000) {
        snprintf(why, n, "NESSUN SEGNALE: HDMI a %u kHz con l'LSPCON in LS (HDMI 1.4, 300 MHz)", m.tmds);
    } else if (m.tmds > 600000) {
        snprintf(why, n, "NESSUN SEGNALE: HDMI a %u kHz, oltre i 600 MHz del monitor", m.tmds);
    } else {
        return true;
    }
    return false;
}

/* i secondi delle righe e i vblank in un secondo: con monitor-4k=on il vblank segue il modo (anche 30 Hz), quindi i
 * secondi vengono dall'orologio; senza, come sempre, 60 vblank al secondo */
static uint32_t say_secs(HmlIgd *s)
{
    return s->mon4k ? qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) / NANOSECONDS_PER_SECOND : s->ticks / 60;
}

static uint32_t ticks_per_s(HmlIgd *s)
{
    return s->mon4k ? MAX(1, (uint32_t)(NANOSECONDS_PER_SECOND / s->frame_ns)) : 60;
}

/* una riga «modo: ...» a ogni cambiamento; il vblank e PIPEDSL seguono il modo acceso */
static void mode_say(HmlIgd *s, int port)
{
    char st[200];
    int t = port >= 0 && port < NPORTS ? mode_pipe(s, port) : -1;
    ModeInfo m;
    if (t < 0) {
        snprintf(st, sizeof(st), "nessuna pipe accesa verso l'uscita %c", 'A' + port);
    } else {
        int o;
        mode_read(s, t, port, &m);
        o = snprintf(st, sizeof(st), "pipe %c %dx%d (totale %dx%d), %u kHz, %u.%03u Hz, CDCLK %u kHz", 'A' + t, m.w, m.h,
                     m.htotal, m.vtotal, m.clock, m.refresh / 1000, m.refresh % 1000, m.cdclk);
        if (m.link) {
            snprintf(st + o, sizeof(st) - o, ", DisplayPort %u kHz x%d, %d bit per punto", m.link, m.lanes, m.bpp);
        } else {
            snprintf(st + o, sizeof(st) - o, ", HDMI TMDS %u kHz, %d bit per punto", m.tmds, m.bpp);
        }
        if (m.refresh >= 20000 && m.refresh <= 125000) {
            s->frame_ns = (int64_t)NANOSECONDS_PER_SECOND * 1000 / m.refresh;
            s->mode_vtotal = m.vtotal;
        }
    }
    if (strcmp(st, s->last_mode)) {
        pstrcpy(s->last_mode, sizeof(s->last_mode), st);
        SAY("modo %us: %s", say_secs(s), st);
    }
}

static void vblank_tick(void *opaque)
{
    HmlIgd *s = opaque;
    for (int p = 0; p < 3; p++) {
        bool on = pipe_on(s, p);
        if (on) {
            s->frames[p]++;
            W(s, PIPE_FRMTMSTMP(p), display_time());
        }
        for (int n = 0; n < NPLANES; n++) {                /* le immagini chieste nel fotogramma che finisce */
            if (s->flip_pending[p] & (1u << n)) {
                flip_finish(s, p, n);
            }
        }
        if (on) {
            raise_event(s, DE_PIPE_ISR(p), PIPE_VBLANK);
        }
    }
    /* stato delle uscite, scritto a ogni cambiamento (controllato ogni 1/4 di secondo) */
    if (s->ticks % 15 == 0) {
        char st[256];
        int o = 0;
        for (int t = 0; t < 3; t++) {
            uint32_t f = R(s, TRANS_DDI_FUNC_CTL(t));
            o += snprintf(st + o, sizeof(st) - o, "T%c:%s ", 'A' + t, !(f & (1u << 31)) ? "-" :
                          (const char *[]){ "HDMI", "DVI", "DP", "MST", "FDI", "?", "?", "?" }[(f >> 24) & 7]);
            if (f & (1u << 31)) {
                o += snprintf(st + o, sizeof(st) - o, "->%c ", 'A' + (int)((f >> 28) & 7));
            }
            o += snprintf(st + o, sizeof(st) - o, "pipe%s piano%s ", (R(s, PIPECONF(t)) & (1u << 31)) ? "+" : "-",
                          (R(s, PLANE_CTL(t)) & (1u << 31)) ? "+" : "-");
        }
        if (s->kbl) {
            edp_state(s, st + o, sizeof(st) - o);
            backlight_say(s, true);
        } else {
            o += snprintf(st + o, sizeof(st) - o, "| DDI B%s C%s D%s | DPLL_CTRL2 %08x | LSPCON %s",
                          (R(s, DDI_BUF_CTL(PORT_B)) & (1u << 31)) ? "+" : "-",
                          (R(s, DDI_BUF_CTL(PORT_C)) & (1u << 31)) ? "+" : "-",
                          (R(s, DDI_BUF_CTL(PORT_D)) & (1u << 31)) ? "+" : "-", R(s, 0x6C05C),
                          s->sink[PORT_B].lspcon ? (s->sink[PORT_B].lspcon_mode ? "PCON" : "LS") : "assente");
        }
        if (strcmp(st, s->last_state)) {
            pstrcpy(s->last_state, sizeof(s->last_state), st);
            SAY("stato %us: %s", say_secs(s), st);
        }
        if (s->mon4k) {
            mode_say(s, s->skl ? skl_hdmi_port : s->ext_port >= 0 ? s->ext_port : PORT_B);
        }
    }
    /* ogni 30 s, solo se ce ne sono stati: i cambi di immagine dall'inizio */
    uint32_t flips = s->flip_from[FLIP_MMIO] + s->flip_from[FLIP_CS] + s->flip_from[FLIP_50080];
    if ((s->ticks + 1) % (ticks_per_s(s) * 30) == 0 && flips != s->flip_said) {
        s->flip_said = flips;
        SAY("gt lavori schermo %us: cambi chiesti con PLANE_SURF=%u MI_DISPLAY_FLIP=%u 0x50080=%u, a un indirizzo nuovo=%u, "
            "finiti=%u, interruzioni=%u, attesi dal motore=%u", s->mon4k ? say_secs(s) : (s->ticks + 1) / 60,
            s->flip_from[FLIP_MMIO],
            s->flip_from[FLIP_CS], s->flip_from[FLIP_50080], s->flip_moved, s->flip_done, s->flip_irq, s->flip_waits);
    }
    if (s->d3d && (s->ticks + 1) % (ticks_per_s(s) * 60) == 0) {
        d3_report(s, say_secs(s));
    }
    if (s->inv && (s->ticks + 1) % (ticks_per_s(s) * 60) == 0) {
        inv_summary(s, say_secs(s));
    }
    /* ogni 30 s: i registri GT letti più spesso (un driver che aspetta il motore 3D li interroga in giro) */
    if (++s->ticks % (ticks_per_s(s) * 30) == 0 && s->trace_gt) {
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
            g_string_append_printf(g, " %05x=%u(%08x)", bo * 4, best, reg_read_raw(s, bo * 4));
            s->gt_reads[bo] = 0;
        }
        memset(s->gt_reads, 0, sizeof(s->gt_reads));
        fprintf(stderr, "hml-igd: gt letture %us:%s\n", say_secs(s), g->len ? g->str : " nessuna");
        g_string_truncate(g, 0);
        for (int e = 0; e < NENGINES; e++) {
            g_string_append_printf(g, " %s=%" PRIu64 "/%" PRIu64, eng_name[e], s->eng[e].runs, s->eng[e].cmds);
        }
        fprintf(stderr, "hml-igd: gt lavori (contesti/comandi dell'anello):%s\n", g->str);
        g_string_truncate(g, 0);
        for (int e = 0; e < NENGINES; e++) {
            g_string_append_printf(g, " %s=%d/%" PRIu64 "/%" PRIu64, eng_name[e], s->eng[e].qmax, s->eng[e].held,
                                   s->eng[e].late);
        }
        fprintf(stderr, "hml-igd: gt lavori in coda (massimo in attesa/controlli in attesa del driver/mandati senza risposta):%s; "
                "riavvii=%u\n", g->str, s->gt_resets);
        g_string_free(g, true);
    }
    timer_mod(s->vblank, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + s->frame_ns);
}

static const char *const modes[] = { "HDMI", "DVI", "DisplayPort", "DisplayPort MST", "FDI", "?", "?", "?" };

/* modello=kbl: la pipe che arriva al pannello interno, o -1. La retroilluminazione non conta: la dice backlight_say. */
static int panel_source(HmlIgd *s, char *why, size_t n)
{
    uint32_t f = R(s, TRANS_DDI_FUNC_CTL_EDP);
    int mode = (f >> 24) & 7, p = edp_pipe(s);
    if (!(R(s, PP_CONTROL) & PP_POWER_ON)) {
        snprintf(why, n, "NESSUN SEGNALE: il pannello non è alimentato");
    } else if (!(f & (1u << 31))) {
        snprintf(why, n, "NESSUN SEGNALE: transcoder EDP spento");
    } else if (mode != 2) {
        snprintf(why, n, "NESSUN SEGNALE: il pannello eDP vuole DisplayPort ma la scheda manda %s", modes[mode]);
    } else if (!(R(s, DDI_BUF_CTL(PORT_A)) & (1u << 31))) {
        snprintf(why, n, "NESSUN SEGNALE: uscita A: buffer DDI spento");
    } else if (!(R(s, PIPECONF_EDP) & (1u << 31))) {
        snprintf(why, n, "NESSUN SEGNALE: transcoder EDP senza pipe accesa");
    } else if (p < 0) {
        snprintf(why, n, "NESSUN SEGNALE: il transcoder EDP chiede una pipe che non esiste (%u)", (f >> 12) & 7);
    } else if (!s->sink[PORT_A].trained) {
        snprintf(why, n, "NESSUN SEGNALE: collegamento DisplayPort non addestrato");
    } else if (!(R(s, PLANE_CTL(p)) & (1u << 31))) {
        snprintf(why, n, "NESSUN SEGNALE: il piano della pipe %c è spento", 'A' + p);
    } else {
        snprintf(why, n, "IMMAGINE: uscita A, %s, pipe %c", modes[mode], 'A' + p);
        return p;
    }
    return -1;
}

/* L'uscita che arriva al monitor: transcoder attivo su quella porta e segnale coerente con il convertitore.
 * Restituisce la pipe, che fuori dal pannello interno ha lo stesso numero del transcoder. */
static int monitor_source(HmlIgd *s, int port, char *why, size_t n)
{
    Sink *k = &s->sink[port];
    if (s->kbl && port == PORT_A) {
        return panel_source(s, why, n);
    }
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
        if (k->hdmi_only && mode > 1) {
            snprintf(why, n, "NESSUN SEGNALE: il monitor HDMI è collegato direttamente ma la scheda manda %s", modes[mode]);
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
        if (s->mon4k && !mode_limit(s, t, port, mode, why, n)) {
            return -1;
        }
        snprintf(why, n, "IMMAGINE: uscita %c, %s%s, pipe %c", 'A' + port, modes[mode],
                 k->lspcon ? (k->lspcon_mode ? " via LSPCON in PCON" : " via LSPCON in LS") : "", 'A' + t);
        return t;
    }
    snprintf(why, n, "uscita %c: nessun transcoder la usa", 'A' + port);
    return -1;
}

static void put_surface_on(QemuConsole *con, DisplaySurface **ds, int *dw, int *dh, int w, int h)
{
    if (!*ds || *dw != w || *dh != h) {
        *ds = qemu_create_displaysurface(w, h);
        qemu_console_set_surface(con, *ds);
        *dw = w;
        *dh = h;
    }
}

static void put_surface(HmlIgd *s, int w, int h)
{
    put_surface_on(s->con, &s->ds, &s->dw, &s->dh, w, h);
}

static void read_gfx(HmlIgd *s, uint64_t gaddr, uint8_t *dst, int len)
{
    while (len > 0) {
        int chunk = MIN(len, 4096 - (int)(gaddr & 0xfff));
        uint64_t phys;
        if (ggtt_phys(s, gaddr, &phys)) {
            gpu_read(s, phys, dst, chunk);
        } else {
            memset(dst, 0, chunk);
        }
        gaddr += chunk;
        dst += chunk;
        len -= chunk;
    }
}

/* l'uscita con il monitor: quella chiesta con monitor=, altrimenti B, o A (il pannello interno) con modello=kbl */
static int monitor_index(HmlIgd *s)
{
    return s->monitor_port && s->monitor_port[0] ? toupper(s->monitor_port[0]) - 'A' : s->kbl ? PORT_A : PORT_B;
}

/* una riga di punti del piano -> XRGB 8888: 10 bit per colore (formato 2) e rosso e blu scambiati (bit 20). Il formato a
 * 64 bit per punto (6) non è gestito. */
static void line_to_xrgb(uint32_t *px, int n, uint32_t ctl)
{
    bool ten = ((ctl >> 24) & 0xF) == 2, rgbx = ctl & (1u << 20);
    for (int i = 0; (ten || rgbx) && i < n; i++) {
        uint32_t v = px[i];
        if (ten) {
            v = ((v >> 6) & 0xFF0000) | ((v >> 4) & 0xFF00) | ((v >> 2) & 0xFF);
        }
        px[i] = rgbx ? (v & 0xFF00) | ((v >> 16) & 0xFF) | ((v & 0xFF) << 16) : v;
    }
}

/* superficie=on: a ogni immagine nuova di uno schermo (le prime 16 diverse), quante delle sue pagine stanno nella memoria
 * riservata alla grafica (stolen, da BDSM) e dove, quante nella RAM e quante senza GGTT. Serve a sapere se il driver
 * lascia l'immagine nella memoria riservata (con 32 MB un'immagine 4K di 31,6 MiB non ci sta insieme al resto) */
static void surf_say(HmlIgd *s, int i, const char *who, uint32_t surf, uint64_t bytes)
{
    uint64_t base = pci_get_long(PCI_DEVICE(s)->config + 0x5C) & 0xFFF00000u, lo = UINT64_MAX, hi = 0;
    uint32_t pages = (bytes + 4095) / 4096, in = 0, ram = 0, none = 0;
    char where[96] = "";
    if (!s->surf_log || s->surf_lines[i] >= 16) {
        return;
    }
    for (uint32_t n = 0; n < s->surf_lines[i]; n++) {
        if (s->surf_said[i][n] == surf) {
            return;                                     /* già detta: con Metal le immagini si alternano */
        }
    }
    s->surf_said[i][s->surf_lines[i]++] = surf;
    for (uint32_t n = 0; n < pages; n++) {
        uint64_t phys;
        if (!ggtt_phys(s, surf + (uint64_t)n * 4096, &phys)) {
            none++;
        } else if (base && phys >= base && phys < base + s->stolen_size) {
            in++;
            lo = MIN(lo, phys - base);
            hi = MAX(hi, phys - base + 4096);
        } else {
            ram++;
        }
    }
    if (in) {
        snprintf(where, sizeof(where), " (da +%" PRIu64 " a +%" PRIu64 " KiB dei %" PRIu64 " MiB)", lo >> 10, hi >> 10,
                 s->stolen_size >> 20);
    }
    SAY("%s: superficie %#x di %" PRIu64 " KiB (%u pagine): %u nella memoria riservata%s, %u nella RAM, %u senza GGTT",
        who, surf, bytes >> 10, pages, in, where, ram, none);
}

/* l'immagine della pipe t su una console, e nel registro solo numeri: quanto è accesa e quante volte cambia */
static void draw_pipe(HmlIgd *s, int t, QemuConsole *con, DisplaySurface **ds, int *dw, int *dh, uint32_t *last_hash,
                      uint32_t *changes, const char *who)
{
    uint32_t src = R(s, PIPESRC(t));
    int w = ((src >> 16) & 0x1fff) + 1, h = (src & 0x1fff) + 1;
    uint32_t ctl = R(s, PLANE_CTL(t));
    int tiling = (ctl >> 10) & 7;
    uint32_t surf = R(s, PLANE_SURFLIVE(t)) & ~0xfffu;         /* quella in uso, non quella appena chiesta */
    uint32_t stride = (R(s, PLANE_STRIDE(t)) & 0x3ff) * (tiling == 1 ? 512 : tiling >= 4 ? 128 : 64);
    uint32_t offs = R(s, PLANE_OFFSET(t));
    int ox = offs & 0x1fff, oy = (offs >> 16) & 0x1fff;
    surf_say(s, con == s->con ? 0 : 1, who, surf, (uint64_t)stride * (h + oy));
    put_surface_on(con, ds, dw, dh, w, h);
    uint8_t *out = surface_data(*ds);
    int ostride = surface_stride(*ds);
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
        line_to_xrgb((uint32_t *)(out + y * ostride), w, ctl);
    }
    /* solo numeri nel registro (nessuna immagine): quanto è acceso lo schermo e se il contenuto cambia */
    uint32_t hash = 2166136261u;
    uint64_t lit = 0;
    /* inventario=on o disegno-3d=on: quanti colori diversi (4 bit per canale) */
    g_autofree uint8_t *hist = (s->inv || s->d3d) ? g_malloc0(4096) : NULL;
    for (int y = 0; y < h; y += 4) {
        const uint32_t *px = (const uint32_t *)(out + y * ostride);
        for (int x = 0; x < w; x += 4) {
            hash = (hash ^ (px[x] & 0xFFFFFF)) * 16777619u;
            lit += (px[x] & 0xF0F0F0) != 0;
            if (hist) {
                hist[(px[x] >> 12 & 0xF00) | (px[x] >> 8 & 0xF0) | (px[x] >> 4 & 0xF)] = 1;
            }
        }
    }
    if (hash != *last_hash) {
        uint64_t cells = (uint64_t)((w + 3) / 4) * ((h + 3) / 4);
        char pm[64] = "";
        *last_hash = hash;
        (*changes)++;
        if (s->mon4k || hist) {                             /* a 3840x2160 una console di testo sta sotto l'1% */
            snprintf(pm, sizeof(pm), " (%u per mille)", (unsigned)(lit * 1000 / cells));
        }
        if (hist) {
            unsigned nc = 0;
            for (int k = 0; k < 4096; k++) {
                nc += hist[k];
            }
            snprintf(pm + strlen(pm), sizeof(pm) - strlen(pm), ", %u colori diversi", nc);
        }
        SAY("%s: contenuto %dx%d da %#x (tiling %d): %u%% di punti accesi%s, cambiato %u volte", who, w, h, surf, tiling,
            (unsigned)(lit * 100 / cells), pm, *changes);
    }
    qemu_console_update_full(con);
}

/* il monitor esterno (esterno=): se ha immagine, da quale pipe, in che modo, e se è la stessa immagine del pannello */
static bool ext_update(void *opaque)
{
    HmlIgd *s = opaque;
    char why[160], st[sizeof(s->ext_status)];
    int t = monitor_source(s, s->ext_port, why, sizeof(why)), p = edp_pipe(s);
    if (t >= 0) {
        const Sink *k = &s->sink[s->ext_port];
        uint32_t src = R(s, PIPESRC(t)), surf = R(s, PLANE_SURFLIVE(t)) & ~0xfffu;
        snprintf(st, sizeof(st), "%s, %ux%u (righe e colonne totali %ux%u), %u corsie a %u Mbit/s, %s", why,
                 ((src >> 16) & 0x1fff) + 1, (src & 0x1fff) + 1, (R(s, 0x60000 + 0x1000 * t) >> 16) + 1,
                 (R(s, VTOTAL(t)) >> 16) + 1, k->dpcd[0x101] & 0x1f, k->dpcd[0x100] * 270,
                 p < 0 ? "pannello spento" : surf == (R(s, PLANE_SURFLIVE(p)) & ~0xfffu) ?
                 "stessa immagine del pannello (copia)" : "immagine sua, non quella del pannello");
    } else {
        pstrcpy(st, sizeof(st), why);
    }
    if (strcmp(st, s->ext_status)) {
        SAY("monitor esterno: %s", st);
        pstrcpy(s->ext_status, sizeof(s->ext_status), st);
    }
    if (t < 0) {
        put_surface_on(s->ext_con, &s->ext_ds, &s->ext_dw, &s->ext_dh, 640, 480);
        memset(surface_data(s->ext_ds), 0, surface_stride(s->ext_ds) * s->ext_dh);
        qemu_console_update_full(s->ext_con);
        return true;
    }
    draw_pipe(s, t, s->ext_con, &s->ext_ds, &s->ext_dw, &s->ext_dh, &s->ext_hash, &s->ext_changes, "monitor esterno");
    return true;
}

static const GraphicHwOps ext_gfx_ops = {
    .gfx_update = ext_update,
};

static bool gfx_update(void *opaque)
{
    HmlIgd *s = opaque;
    char why[160] = "uscita del monitor non valida";
    int port = monitor_index(s);
    int t = (port >= 0 && port < NPORTS) ? monitor_source(s, port, why, sizeof(why)) : -1;

    if (strcmp(why, s->last_status)) {
        SAY("monitor: %s", why);
        pstrcpy(s->last_status, sizeof(s->last_status), why);
    }
    if (s->ext_port >= 0) {                              /* chi guarda il pannello (screendump) vede anche l'esterno */
        ext_update(s);
    }
    if (t < 0) {
        put_surface(s, 640, 480);
        memset(surface_data(s->ds), 0, surface_stride(s->ds) * s->dh);
        qemu_console_update_full(s->con);
        return true;
    }
    draw_pipe(s, t, s->con, &s->ds, &s->dw, &s->dh, &s->last_hash, &s->img_changes, "monitor");
    return true;
}

static const GraphicHwOps gfx_ops = {
    .gfx_update = gfx_update,
};

/* --- OpRegion, VBT ed EDID ------------------------------------------------------------------------------ */
static size_t default_vbt(uint8_t *out, size_t max)
{
    /* Come un NUC8: HDMI sull'uscita B con LSPCON, DisplayPort (USB-C) sull'uscita C. VBT versione 221.
     * modello=skl: come una scheda madre Skylake, HDMI sull'uscita B (senza convertitore), DisplayPort sulla C. */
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
    if (skl_model) {
        /* la presa HDMI sull'uscita del monitor, la DisplayPort su un'altra; piedini Sunrise Point B=5 C=4 D=6 */
        static const uint8_t pin[4] = { 0, 0x05, 0x04, 0x06 }, aux[4] = { 0, 0x10, 0x20, 0x30 };
        int h = skl_hdmi_port, d = h == 2 ? 1 : 2;
        child[0][2] = 0xD2; child[0][3] = 0x60;          /* HDMI */
        child[0][16] = h;                                /* DVO_PORT_HDMIB/C/D = 1/2/3 */
        child[0][19] = pin[h];
        child[0][23] = 0x00;                             /* niente lspcon */
        child[0][24] = 0x01;                             /* hdmi */
        child[0][25] = aux[h];
        child[1][16] = 6 + d;                            /* DVO_PORT_DPB/C = 7/8 */
        child[1][19] = pin[d];
        child[1][25] = aux[d];
    }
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
    memcpy(out, skl_model ? "$VBT SKYLAKE       " : "$VBT KABYLAKE      ", 20);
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
    } else if (s->kbl) {
        len = hml_kbl_vbt(vbt, sizeof(vbt));
        if (len && s->ext_port == PORT_B) {              /* la DisplayPort della VBT (una USB-C) sull'uscita B invece della C */
            hml_kbl_vbt_usbc(vbt, len, PORT_B);
        }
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

/* monitor-4k=on: un monitor HDMI 2.0 da 3840x2160. Modo preferito 3840x2160 a 60 Hz (594 MHz, CTA-861 VIC 97), poi a
 * 30 Hz (297 MHz, VIC 95, anche come VIC HDMI 1) e 1920x1080 a 60 Hz. Estensione CTA-861 con il blocco HDMI (LLC, 340
 * MHz) e il blocco HDMI Forum (600 MHz, SCDC): come un monitor 4K vero, senza audio in più (lo stesso 0x70 di sempre). */
static void edid_dtd(uint8_t *d, uint32_t khz, int ha, int hb, int hf, int hsw, int va, int vb, int vf, int vsw)
{
    d[0] = (khz / 10) & 0xff; d[1] = (khz / 10) >> 8;
    d[2] = ha & 0xff; d[3] = hb & 0xff; d[4] = ((ha >> 8) << 4) | (hb >> 8);
    d[5] = va & 0xff; d[6] = vb & 0xff; d[7] = ((va >> 8) << 4) | (vb >> 8);
    d[8] = hf & 0xff; d[9] = hsw & 0xff; d[10] = ((vf & 0xf) << 4) | (vsw & 0xf);
    d[11] = ((hf >> 8) << 6) | ((hsw >> 8) << 4) | ((vf >> 4) << 2) | (vsw >> 4);
    d[12] = 600 & 0xff; d[13] = 340 & 0xff; d[14] = ((600 >> 8) << 4) | (340 >> 8);   /* 600 x 340 mm */
    d[15] = 0; d[16] = 0;
    d[17] = 0x1E;                                        /* digitale separato, sincronismi positivi */
}

static void edid_sum(uint8_t *b)
{
    uint8_t sum = 0;
    for (int i = 0; i < 127; i++) {
        sum += b[i];
    }
    b[127] = -sum;
}

/* monitor-1440=on (A29, spento se non lo si chiede): il monitor 4K offre anche 2560x1440 a 60 Hz (CVT a intervalli
 * ridotti, 241,5 MHz), come un descrittore in più nell'estensione CTA-861, dopo i 30 Hz. Serve a vedere quale modo
 * sceglie macOS quando il 4K non ci sta (32 MB riservati sul KBL portatile) e ne restano due, 1440p e 1080p. */
static void build_edid_4k(uint8_t *e, bool con1440)
{
    static const uint8_t head[35] = {
        0x00, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0x00,
        0x21, 0xAC, 0x34, 0x4B, 0x01, 0x00, 0x00, 0x00,  /* «HML», prodotto 0x4B34, numero 1 */
        0x01, 36, 0x01, 0x04,                            /* settimana 1 del 2026, EDID 1.4 */
        0xA2, 60, 34, 120, 0x0A,                         /* digitale 8 bit HDMI-a, 60x34 cm, gamma 2,2, RGB e YCbCr */
        0xEE, 0x91, 0xA3, 0x54, 0x4C, 0x99, 0x26, 0x0F, 0x50, 0x54,     /* colori sRGB */
    };
    static const uint8_t std[19] = {
        0x21, 0x08, 0x00,                                /* 640x480, 800x600, 1024x768 a 60 Hz */
        0xD1, 0xC0, 0x81, 0xC0, 0x01, 0x01, 0x01, 0x01, 0x01, 0x01, 0x01, 0x01, 0x01, 0x01, 0x01, 0x01,
    };
    static const uint8_t range[18] = { 0, 0, 0, 0xFD, 0, 24, 75, 15, 160, 60, 0x01, 0x0A, 0x20, 0x20, 0x20, 0x20, 0x20, 0x20 };
    static const uint8_t name[18] = { 0, 0, 0, 0xFC, 0, 'H', 'M', 'L', ' ', '4', 'K', '\n', 0x20, 0x20, 0x20, 0x20, 0x20, 0x20 };
    static const uint8_t blocks[] = {
        0x44, 97, 95, 16, 4,                             /* modi CTA: 2160p60, 2160p30, 1080p60, 720p60 */
        0x6B, 0x03, 0x0C, 0x00, 0x10, 0x00, 0x00, 68,    /* HDMI (LLC): indirizzo 1.0.0.0, 340 MHz */
        0x20, 0x00, 0x20, 0x01,                          /*   con un modo HDMI: VIC HDMI 1 = 2160p30 */
        0x67, 0xD8, 0x5D, 0xC4, 0x01, 120, 0x80, 0x00,   /* HDMI Forum: versione 1, 600 MHz, SCDC */
    };
    uint8_t *c = e + 128;
    memset(e, 0, 256);
    memcpy(e, head, sizeof(head));
    memcpy(e + 35, std, sizeof(std));
    edid_dtd(e + 54, 594000, 3840, 560, 176, 88, 2160, 90, 8, 10);
    edid_dtd(e + 72, 148500, 1920, 280, 88, 44, 1080, 45, 4, 5);
    memcpy(e + 90, range, sizeof(range));                /* 24-75 Hz, 15-160 kHz, fino a 600 MHz */
    memcpy(e + 108, name, sizeof(name));
    e[126] = 1;
    edid_sum(e);
    c[0] = 0x02; c[1] = 0x03; c[2] = 4 + sizeof(blocks); c[3] = 0x70;
    memcpy(c + 4, blocks, sizeof(blocks));
    edid_dtd(c + c[2], 297000, 3840, 560, 176, 88, 2160, 90, 8, 10);
    if (con1440) {
        edid_dtd(c + c[2] + 18, 241500, 2560, 160, 48, 32, 1440, 41, 3, 5);
    }
    edid_sum(c);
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
    if (s->kbl) {                                        /* il pannello interno: un blocco solo, senza la parte HDMI */
        hml_kbl_edid(s->edid);
        return;
    }
    if (s->mon4k) {
        build_edid_4k(s->edid, s->mon1440);
        return;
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

/* il monitor esterno: un DisplayPort qualsiasi, 1920x1080 il modo preferito (esterno-xres, esterno-yres), altri fino a
 * 2560x1600 per vedere quale sceglie il sistema. Un blocco solo: niente HDMI, è un monitor DisplayPort */
static void ext_build_edid(HmlIgd *s)
{
    if (s->mon4k) {         /* monitor-4k=on con kbl (A26): il monitor esterno è il 4K, dichiarato DisplayPort */
        build_edid_4k(s->ext_edid, s->mon1440);
        s->ext_edid[20] = 0xA5;                          /* digitale 8 bit, DisplayPort */
        edid_sum(s->ext_edid);
        return;
    }
    qemu_edid_info info = {
        .vendor = "HML", .name = "monitor USB-C", .serial = "0002",
        .prefx = s->ext_xres, .prefy = s->ext_yres, .maxx = MAX(s->ext_xres, 2560), .maxy = MAX(s->ext_yres, 1600),
    };
    qemu_edid_generate(s->ext_edid, 128, &info);
}

/* --- ciclo di vita ------------------------------------------------------------------------------------- */
static void hml_igd_realize(PCIDevice *dev, Error **errp)
{
    HmlIgd *s = HML_IGD(dev);
    Object *obj = OBJECT(dev);

    s->skl = s->model && !strcmp(s->model, "skl");
    s->kbl = s->model && !strcmp(s->model, "kbl");
    if (s->model && *s->model && !s->skl && !s->kbl && strcmp(s->model, "cfl")) {
        error_setg(errp, "hml-igd: modello sconosciuto: %s (cfl, skl o kbl)", s->model);
        return;
    }
    skl_model = s->skl;
    kbl_model = s->kbl;
    mon4k_model = s->mon4k;
    s->xres = s->xres != RES_AUTO ? s->xres : s->kbl ? HML_KBL_HACTIVE : 1920;
    s->yres = s->yres != RES_AUTO ? s->yres : s->kbl ? HML_KBL_VACTIVE : 1080;
    if (s->stolen_mb != 64 && !(s->kbl && s->stolen_mb == 32)) {
        error_setg(errp, "hml-igd: stolen vale 64, oppure 32 con modello=kbl");
        return;
    }
    s->stolen_size = s->stolen_mb * MiB;
    s->backlight = -1;
    if (s->kbl && s->monitor_port && s->monitor_port[0] && toupper(s->monitor_port[0]) != 'A') {
        error_setg(errp, "hml-igd: con modello=kbl il monitor è il pannello interno, sull'uscita A");
        return;
    }
    if (s->kbl && !(s->edid_file && *s->edid_file) && (s->xres != HML_KBL_HACTIVE || s->yres != HML_KBL_VACTIVE)) {
        error_setg(errp, "hml-igd: con modello=kbl il pannello è %dx%d: per un altro servono edid= e vbt=",
                   HML_KBL_HACTIVE, HML_KBL_VACTIVE);
        return;
    }
    s->ext_port = -1;
    if (s->ext_prop && *s->ext_prop) {
        int ep = toupper(s->ext_prop[0]) - 'A';
        if (!s->kbl || s->ext_prop[1] || (ep != PORT_B && ep != PORT_C)) {
            error_setg(errp, "hml-igd: esterno vale B o C, solo con modello=kbl (le due uscite DDI dei Kaby Lake U)");
            return;
        }
        s->ext_port = ep;
    }
    if ((s->fw_cdclk != 450 && s->fw_cdclk != 540 && s->fw_cdclk != 675) || (s->kbl && s->fw_cdclk != 450)) {
        error_setg(errp, "hml-igd: cdclk-firmware vale 450, 540 o 675 (MHz), e non con modello=kbl");
        return;
    }
    /* kbl: il monitor 4K può essere solo quello esterno (A26), il pannello interno resta com'è */
    if (s->mon1440 && !s->mon4k) {
        error_setg(errp, "hml-igd: monitor-1440 vale solo insieme a monitor-4k=on (un modo in più del monitor 4K)");
        return;
    }
    if (s->mon4k && s->kbl && s->ext_port < 0) {
        error_setg(errp, "hml-igd: monitor-4k vale per cfl e skl, e per kbl solo con esterno=B|C (il monitor esterno)");
        return;
    }
    if (s->skl && s->monitor_port && s->monitor_port[0]) {
        int mp = toupper(s->monitor_port[0]) - 'A';
        if (mp < PORT_B || mp > PORT_D) {
            error_setg(errp, "hml-igd: con modello=skl il monitor va sull'uscita B, C o D");
            return;
        }
        skl_hdmi_port = mp;
    }
    if (!build_opregion(s, errp)) {
        return;
    }
    build_edid(s);
    s->regs = g_new0(uint32_t, REGS_SIZE / 4);
    s->seen = g_hash_table_new_full(g_int64_hash, g_int64_equal, g_free, NULL);
    if (s->inv || s->blit) {
        s->inv_st = g_new0(InvState, NENGINES);
        s->inv_planes = g_new0(InvPlane, INV_MAX_PLANES);
        inv_init(s);
    }
    s->gtt = g_new0(uint64_t, GTT_ENTRIES);

    int port = monitor_index(s);
    if (!s->skl && !s->kbl) {                           /* NUC8: LSPCON sull'uscita B */
        s->sink[PORT_B].lspcon = true;
        lspcon_init(&s->sink[PORT_B], s->lspcon_mode_prop && !strcmp(s->lspcon_mode_prop, "pcon") ? 1 : 0,
                    s->lspcon_vendor);
    }
    if (port >= 0 && port < NPORTS) {
        s->sink[port].connected = true;
        s->sink[port].hdmi_only = s->skl;               /* Skylake: monitor HDMI sulla presa HDMI della scheda madre */
    }
    for (int p = 0; p < NPORTS; p++) {
        dpcd_init(&s->sink[p], s->sink[p].lspcon, s->lspcon_vendor);
    }
    if (s->kbl) {                                       /* pannello spento: lo accende il firmware (con la ROM) o il driver */
        dpcd_init_edp(&s->sink[PORT_A]);
        s->sink[PORT_A].unpowered = true;
        W(s, DDI_BUF_CTL(PORT_A), 1);                   /* uscita presente, 2 corsie (bit 4 spento) */
        W(s, PCH_RAWCLK_FREQ, 0x18);                    /* 24 MHz: da qui i915 ricava i tempi del pannello e il PWM */
    }
    if (s->ext_port >= 0) {                             /* monitor DisplayPort dietro la USB-C: collegato ora o più tardi */
        s->sink[s->ext_port].aux_only = true;
        s->sink[s->ext_port].connected = !s->ext_after;
        ext_build_edid(s);
    }
    s->gm_port = -1;

    pci_config_set_vendor_id(dev->config, 0x8086);
    pci_config_set_device_id(dev->config, s->kbl ? HML_KBL_DEVICE_ID : s->skl ? 0x1912 : 0x3EA5);
    pci_config_set_class(dev->config, PCI_CLASS_DISPLAY_VGA);
    pci_set_word(dev->config + PCI_SUBSYSTEM_VENDOR_ID, s->kbl ? HML_KBL_SUBVENDOR_ID : 0x8086);
    pci_set_word(dev->config + PCI_SUBSYSTEM_ID, s->kbl ? HML_KBL_SUBDEVICE_ID : s->skl ? 0x2212 : 0x2074);
    pci_set_byte(dev->config + PCI_REVISION_ID, s->kbl ? HML_KBL_REVISION : s->skl ? 0x06 : 0x01);   /* stepping di serie */
    pci_set_byte(dev->config + PCI_INTERRUPT_PIN, 1);
    /* GGC: GTT da 8 MiB (GGMS=3), 64 MiB di memoria riservata (GMS=2; 1 = 32 MiB, stolen=32), VGA spenta */
    pci_set_word(dev->config + 0x50, ((s->stolen_mb / 32) << 8) | (3 << 6) | (1 << 1));
    pci_set_long(dev->wmask + 0x5C, 0xFFF00000);        /* BDSM: lo scrive il firmware */

    memory_region_init_io(&s->bar0, obj, &bar0_ops, s, "hml-igd-mmio", BAR0_SIZE);
    memory_region_init_ram(&s->opregion_mr, obj, "hml-igd-opregion", OPREGION_SIZE, &error_fatal);
    memcpy(memory_region_get_ram_ptr(&s->opregion_mr), s->opregion, OPREGION_SIZE);
    memory_region_add_subregion_overlap(&s->bar0, OPREGION_OFF, &s->opregion_mr, 1);
    memory_region_init_io(&s->aperture, obj, &aperture_ops, s, "hml-igd-aperture", APERTURE_SIZE);
    pci_register_bar(dev, 0, PCI_BASE_ADDRESS_SPACE_MEMORY, &s->bar0);         /* 32 bit: ASLS è a 32 bit */
    /* memoria rubata: l'inizio dell'apertura è memoria vera (veloce), il resto passa dalla GGTT */
    memory_region_init_ram(&s->stolen_mr, obj, "hml-igd-stolen", s->stolen_size, &error_fatal);
    if (s->kbl) {                                       /* a pezzi, accesi dal firmware (vedi stolen_check) */
        for (uint64_t i = 0; i < s->stolen_size / MiB; i++) {
            memory_region_init_alias(&s->stolen_win[i], obj, "hml-igd-stolen-win[*]", &s->stolen_mr, i * MiB, MiB);
            memory_region_set_enabled(&s->stolen_win[i], false);
            memory_region_add_subregion_overlap(&s->aperture, i * MiB, &s->stolen_win[i], 1);
        }
    } else {
        memory_region_add_subregion_overlap(&s->aperture, 0, &s->stolen_mr, 1);
    }
    /* a 32 bit: BDSM (0x5C) è a 32 bit e indica l'inizio dell'apertura */
    pci_register_bar(dev, 2, PCI_BASE_ADDRESS_SPACE_MEMORY | PCI_BASE_ADDRESS_MEM_PREFETCH, &s->aperture);
    if (msi_init(dev, 0xAC, 1, true, false, errp) < 0) {
        return;
    }
    s->con = qemu_graphic_console_create(DEVICE(dev), 0, &gfx_ops, s);
    if (s->ext_port >= 0) {
        s->ext_con = qemu_graphic_console_create(DEVICE(dev), 1, &ext_gfx_ops, s);
        s->ext_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, ext_tick, s);
        object_property_add_bool(obj, "esterno-collegato", ext_get_connected, ext_set_connected);
        if (s->ext_after) {                             /* se il driver non accende mai il rilevamento: dopo 10 minuti */
            timer_mod(s->ext_timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) +
                      (int64_t)(s->ext_after + 600) * NANOSECONDS_PER_SECOND);
        }
    }
    s->vblank = timer_new_ns(QEMU_CLOCK_VIRTUAL, vblank_tick, s);
    s->gt_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, gt_tick, s);
    for (int e = 0; e < NENGINES; e++) {
        s->eng[e].csb_wp = CSB_ENTRIES - 1;
    }
    s->frame_ns = NANOSECONDS_PER_SECOND / 60;
    timer_mod(s->vblank, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + s->frame_ns);
    if (s->kbl) {
        SAY("8086:%04X pronta (HD 620, Kaby Lake): monitor sull'uscita A, pannello interno eDP, %u MB di memoria riservata",
            HML_KBL_DEVICE_ID, s->stolen_mb);
        if (s->ext_port >= 0) {
            SAY("monitor esterno DisplayPort (USB-C) sull'uscita %c, AUX %c, senza DDC, %ux%u preferito: %s",
                'A' + s->ext_port, 'A' + s->ext_port, s->ext_xres, s->ext_yres,
                s->ext_after ? "si collega dopo, a caldo" : "collegato dall'avvio");
        }
        return;
    }
    SAY("8086:%04X pronta (%s): monitor sull'uscita %c, LSPCON %s all'avvio (%s)", s->skl ? 0x1912 : 0x3EA5,
        s->skl ? "HD 530, Skylake" : "Iris Plus 655, Coffee Lake", 'A' + port,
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
    timer_free(s->gt_timer);
    if (s->ext_timer) {
        timer_free(s->ext_timer);
        qemu_graphic_console_close(s->ext_con);
    }
    msi_uninit(dev);
    g_free(s->regs);
    g_free(s->gtt);
    qemu_graphic_console_close(s->con);
}

static const Property hml_igd_properties[] = {
    DEFINE_PROP_STRING("vbt", HmlIgd, vbt_file),
    DEFINE_PROP_STRING("modello", HmlIgd, model),
    DEFINE_PROP_STRING("edid", HmlIgd, edid_file),
    DEFINE_PROP_STRING("lspcon", HmlIgd, lspcon_mode_prop),
    DEFINE_PROP_STRING("monitor", HmlIgd, monitor_port),
    DEFINE_PROP_UINT32("lspcon-vendor", HmlIgd, lspcon_vendor, 0),
    DEFINE_PROP_UINT32("xres", HmlIgd, xres, RES_AUTO),                 /* 1920x1080; con modello=kbl 1920x1280 */
    DEFINE_PROP_UINT32("yres", HmlIgd, yres, RES_AUTO),
    DEFINE_PROP_UINT32("stolen", HmlIgd, stolen_mb, 64),               /* MB di memoria riservata: 32 solo con modello=kbl */
    DEFINE_PROP_BOOL("monitor-4k", HmlIgd, mon4k, false),             /* monitor HDMI 2.0 3840x2160 (60 e 30 Hz) */
    DEFINE_PROP_BOOL("monitor-1440", HmlIgd, mon1440, false),         /* con monitor-4k: anche 2560x1440 a 60 Hz */
    DEFINE_PROP_BOOL("superficie", HmlIgd, surf_log, false),           /* dove sta l'immagine: memoria riservata o RAM */
    DEFINE_PROP_UINT32("cdclk-firmware", HmlIgd, fw_cdclk, 450),       /* MHz, il CDCLK acceso dalla ROM: 450, 540, 675 */
    DEFINE_PROP_BOOL("debug", HmlIgd, debug, false),
    DEFINE_PROP_BOOL("lspcon-locked", HmlIgd, lspcon_locked, false),
    DEFINE_PROP_BOOL("trace", HmlIgd, trace, false),
    DEFINE_PROP_BOOL("trace-gt", HmlIgd, trace_gt, false),
    DEFINE_PROP_BOOL("gt", HmlIgd, gt, true),
    DEFINE_PROP_BOOL("gt-debug", HmlIgd, gt_debug, false),
    DEFINE_PROP_BOOL("inventario", HmlIgd, inv, false),               /* F9: che cosa arriva ai motori (righe «inv») */
    DEFINE_PROP_BOOL("blitter", HmlIgd, blit, false),
    DEFINE_PROP_BOOL("disegno-3d", HmlIgd, d3d, false),                /* F10: disegna i 3DPRIMITIVE (hml-igd-3d.h) */                  /* F9: XY_SRC_COPY/FAST_COPY/COLOR_BLT eseguiti */             /* motore 3D vuoto (off = motori fermi, come prima) */
    DEFINE_PROP_STRING("esterno", HmlIgd, ext_prop),                    /* solo kbl: B o C, monitor DisplayPort sulla USB-C */
    DEFINE_PROP_UINT32("esterno-dopo", HmlIgd, ext_after, 0),           /* secondi dopo l'HPD acceso dal driver; 0 = subito */
    DEFINE_PROP_UINT32("esterno-xres", HmlIgd, ext_xres, 1920),
    DEFINE_PROP_UINT32("esterno-yres", HmlIgd, ext_yres, 1080),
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
