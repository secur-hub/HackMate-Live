/*
 * hml-igd-kbl: i dati del modello «kbl» di hml-igd, un Dell Latitude 5285 (i5-7300U, HD Graphics 620 8086:5916) con il
 * pannello interno eDP da 12,3" 1920x1280 sull'uscita A: numeri PCI, temporizzazioni, EDID e tabella video (VBT).
 *
 * Solo dati e C puro, niente QEMU: così li può controllare anche un programmino a parte (prove/prova-kbl-dati.c).
 * EDID e VBT sono scritte da zero, non copiate da un PC vero. Dal PC vero (letto il 23/12/2026) vengono i numeri PCI, i
 * tempi e la misura del pannello (un Sharp LQ123N1, 259x173 mm) e i registri che il BIOS lascia. Altri dati:
 *   https://linux-hardware.org/?probe=9bdef7697e
 *
 * Formato della VBT: drivers/gpu/drm/i915/display/intel_vbt_defs.h e intel_bios.c di Linux 6.12.
 * Licenza: GPL-2.0-or-later, come QEMU.
 */
#ifndef HML_IGD_KBL_H
#define HML_IGD_KBL_H

#include <stddef.h>
#include <stdint.h>
#include <string.h>

/* --- numeri PCI (letti da un Latitude 5285 vero, vedi sopra) ---------------------------------------------- */
#define HML_KBL_DEVICE_ID      0x5916
#define HML_KBL_REVISION       0x02
#define HML_KBL_SUBVENDOR_ID   0x1028          /* Dell */
#define HML_KBL_SUBDEVICE_ID   0x07A4
#define HML_KBL_LPC_DEVICE_ID  0x9D4E          /* ponte LPC Sunrise Point-LP (rev 21): da qui i915 riconosce il PCH */

/* --- temporizzazioni del pannello ----------------------------------------------------------------------------
 * Quelli dell'EDID del pannello vero: orizzontale 48/32/80, verticale 3/10/57, 168,48 MHz / (2080 * 1350) = 60,00 Hz.
 * Sincronismi tutti e due negativi: nel DTD della VBT i915 legge le polarità in bit diversi da quelli dell'EDID, e
 * «negativo» (zero) è l'unico valore che le due letture intendono allo stesso modo. */
/* Altri pannelli (pannello=, prova di un portatile con un altro schermo, per esempio un 15,6" 1366x768 o 1920x1080):
 * temporizzazioni tipiche di quei pannelli, non lette da un PC vero. Il primo è quello del Latitude e resta il predefinito. */
typedef struct HmlKblPanel {
    const char *res;
    uint32_t clock_khz, hactive, hfront, hsync, hblank, vactive, vfront, vsync, vblank, width_mm, height_mm;
} HmlKblPanel;
static const HmlKblPanel hml_kbl_panels[] = {
    { "1920x1280", 168480, 1920, 48, 32, 160, 1280, 3, 10, 70, 259, 173 },
    { "1366x768",   72300, 1366, 48, 32, 160,  768, 3,  5, 22, 344, 194 },   /* 72,3 MHz / (1526 * 790) = 59,97 Hz */
    { "1920x1080", 138500, 1920, 48, 32, 160, 1080, 3,  5, 30, 344, 194 },   /* 138,5 MHz / (2080 * 1110) = 59,99 Hz */
};
static const HmlKblPanel *hml_kbl_panel = &hml_kbl_panels[0];
#define HML_KBL_CLOCK_KHZ      (hml_kbl_panel->clock_khz)
#define HML_KBL_HACTIVE        ((int)hml_kbl_panel->hactive)
#define HML_KBL_HFRONT         (hml_kbl_panel->hfront)
#define HML_KBL_HSYNC          (hml_kbl_panel->hsync)
#define HML_KBL_HBLANK         (hml_kbl_panel->hblank)
#define HML_KBL_HTOTAL         (HML_KBL_HACTIVE + HML_KBL_HBLANK)      /* 2080 */
#define HML_KBL_VACTIVE        ((int)hml_kbl_panel->vactive)
#define HML_KBL_VFRONT         (hml_kbl_panel->vfront)
#define HML_KBL_VSYNC          (hml_kbl_panel->vsync)
#define HML_KBL_VBLANK         (hml_kbl_panel->vblank)
#define HML_KBL_VTOTAL         (HML_KBL_VACTIVE + HML_KBL_VBLANK)      /* 1350 */
#define HML_KBL_WIDTH_MM       (hml_kbl_panel->width_mm)
#define HML_KBL_HEIGHT_MM      (hml_kbl_panel->height_mm)

/* --- collegamento eDP -----------------------------------------------------------------------------------------
 * 168,48 MHz * 24 bit = 505 MB/s: ci sta in 2 corsie HBR (540 MB/s), e 2 corsie sono quelle che i915 dà all'uscita A
 * se DDI_BUF_CTL_A non ha il bit DDI_A_4_LANES. Il DPCD del pannello finto deve dire le stesse cose. */
#define HML_KBL_EDP_LANES      2
#define HML_KBL_EDP_RATE_KHZ   270000
#define HML_KBL_EDP_BPP        24

/* tempi di accensione del pannello, in unità di 100 us come nei registri PP_ON/OFF_DELAYS */
#define HML_KBL_PPS_T1_T3      2000            /* alimentazione -> AUX pronto: 200 ms */
#define HML_KBL_PPS_T8         10              /* immagine -> retroilluminazione: 1 ms */
#define HML_KBL_PPS_T9         2000            /* retroilluminazione spenta -> immagine spenta: 200 ms */
#define HML_KBL_PPS_T10        500             /* immagine spenta -> alimentazione spenta: 50 ms */
#define HML_KBL_PPS_T11_T12    5000            /* pausa minima prima di riaccendere: 500 ms */

#define HML_KBL_PWM_HZ         200
#define HML_KBL_PWM_MIN        10              /* su 255; i915 accetta al massimo 64 */

/* --- identità del pannello finto (uguale nell'EDID e nella VBT) ----------------------------------------------- */
#define HML_KBL_PNP_ID         0x21AC          /* «HML»: 5 bit a lettera, byte alto per primo */
#define HML_KBL_PRODUCT        0x5285
#define HML_KBL_SERIAL         1
#define HML_KBL_WEEK           1
#define HML_KBL_YEAR           (2017 - 1990)
#define HML_KBL_NAME           "HML eDP 12.3"  /* al massimo 12 lettere: la tredicesima è l'a capo */

/* --- misure della VBT ----------------------------------------------------------------------------------------- */
#define HML_KBL_BDB_VERSION    221             /* come default_vbt: figli da 39 byte (216-255) */
#define HML_KBL_CHILD_SIZE     39
#define HML_KBL_CHILDREN       2
#define HML_KBL_PANEL_TYPE     2               /* quale delle 16 righe; le riempiamo comunque tutte uguali */

#define HML_KBL_B1_SIZE        5               /* fino alla versione 241 */
#define HML_KBL_B2_SIZE        (5 + HML_KBL_CHILDREN * HML_KBL_CHILD_SIZE)
#define HML_KBL_B12_SIZE       19
#define HML_KBL_B27_SIZE       748             /* fino ai campi della 203 (apical) */
#define HML_KBL_B40_SIZE       26              /* fino ai campi della 200 (lcdvcc_s0_enable) */
#define HML_KBL_B41_SIZE       148
#define HML_KBL_FP_SIZE        38              /* fp_timing: 32 dichiarati + 6 con il terminatore, come nelle VBT vere */
#define HML_KBL_LFP_ENTRY      (HML_KBL_FP_SIZE + 18 + 10)
#define HML_KBL_B42_SIZE       (16 * HML_KBL_LFP_ENTRY + 16 * 13 + 2 + 16 + 16)   /* fino alla 208 (pixel_overlap) */
#define HML_KBL_B43_SIZE       129             /* fino alla 191 (backlight_control) */

#define HML_KBL_VBT_HEADER     48
#define HML_KBL_BDB_HEADER     22
#define HML_KBL_BDB_SIZE       (HML_KBL_BDB_HEADER + 8 * 3 + HML_KBL_B1_SIZE + HML_KBL_B2_SIZE + HML_KBL_B12_SIZE + \
                                HML_KBL_B27_SIZE + HML_KBL_B40_SIZE + HML_KBL_B41_SIZE + HML_KBL_B42_SIZE + \
                                HML_KBL_B43_SIZE)
#define HML_KBL_VBT_SIZE       (HML_KBL_VBT_HEADER + HML_KBL_BDB_SIZE)

static inline void hml_kbl_put16(uint8_t *p, unsigned v)
{
    p[0] = v & 0xFF;
    p[1] = (v >> 8) & 0xFF;
}

static inline void hml_kbl_put32(uint8_t *p, uint32_t v)
{
    hml_kbl_put16(p, v & 0xFFFF);
    hml_kbl_put16(p + 2, v >> 16);
}

/* il byte che porta a zero (modulo 256) la somma di tutti */
static inline uint8_t hml_kbl_checksum(const uint8_t *p, size_t n)
{
    unsigned sum = 0;
    for (size_t i = 0; i < n; i++) {
        sum += p[i];
    }
    return (uint8_t)(0u - sum);
}

/* il «detailed timing» da 18 byte: lo stesso nell'EDID e nel blocco 42 della VBT */
static inline void hml_kbl_dtd(uint8_t d[18])
{
    hml_kbl_put16(d, HML_KBL_CLOCK_KHZ / 10);
    d[2] = HML_KBL_HACTIVE & 0xFF;
    d[3] = HML_KBL_HBLANK & 0xFF;
    d[4] = (HML_KBL_HACTIVE >> 8) << 4 | HML_KBL_HBLANK >> 8;
    d[5] = HML_KBL_VACTIVE & 0xFF;
    d[6] = HML_KBL_VBLANK & 0xFF;
    d[7] = (HML_KBL_VACTIVE >> 8) << 4 | HML_KBL_VBLANK >> 8;
    d[8] = HML_KBL_HFRONT & 0xFF;
    d[9] = HML_KBL_HSYNC & 0xFF;
    d[10] = (HML_KBL_VFRONT & 0xF) << 4 | (HML_KBL_VSYNC & 0xF);
    d[11] = (HML_KBL_HFRONT >> 8) << 6 | (HML_KBL_HSYNC >> 8) << 4 | (HML_KBL_VFRONT >> 4) << 2 | HML_KBL_VSYNC >> 4;
    d[12] = HML_KBL_WIDTH_MM & 0xFF;
    d[13] = HML_KBL_HEIGHT_MM & 0xFF;
    d[14] = (HML_KBL_WIDTH_MM >> 8) << 4 | HML_KBL_HEIGHT_MM >> 8;
    d[15] = 0;                                           /* niente bordi */
    d[16] = 0;
    d[17] = 0x18;                                        /* sincronismi digitali separati, -H -V */
}

/* marca, prodotto, matricola e data: 10 byte, uguali nell'EDID (da 8) e nel blocco 42 */
static inline void hml_kbl_pnp(uint8_t p[10])
{
    p[0] = HML_KBL_PNP_ID >> 8;
    p[1] = HML_KBL_PNP_ID & 0xFF;
    hml_kbl_put16(p + 2, HML_KBL_PRODUCT);
    hml_kbl_put32(p + 4, HML_KBL_SERIAL);
    p[8] = HML_KBL_WEEK;
    p[9] = HML_KBL_YEAR;
}

/* un nome da 13 byte: testo, a capo, spazi */
static inline void hml_kbl_name(uint8_t p[13])
{
    size_t n = strlen(HML_KBL_NAME);
    memset(p, ' ', 13);
    memcpy(p, HML_KBL_NAME, n);
    p[n] = '\n';
}

/* EDID 1.4 del pannello, un blocco solo. Restituisce 128. */
static inline size_t hml_kbl_edid(uint8_t out[128])
{
    static const uint8_t header[8] = { 0x00, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0x00 };
    static const uint8_t srgb[10] = { 0xEE, 0x91, 0xA3, 0x54, 0x4C, 0x99, 0x26, 0x0F, 0x50, 0x54 };
    memset(out, 0, 128);
    memcpy(out, header, sizeof(header));
    hml_kbl_pnp(out + 8);
    out[18] = 1;
    out[19] = 4;
    out[20] = 0xA5;                                      /* digitale, 8 bit per colore, DisplayPort */
    out[21] = (HML_KBL_WIDTH_MM + 5) / 10;
    out[22] = (HML_KBL_HEIGHT_MM + 5) / 10;
    out[23] = 120;                                       /* gamma 2,2 */
    out[24] = 0x06;                                      /* RGB 4:4:4, sRGB, il primo DTD è il modo nativo */
    memcpy(out + 25, srgb, sizeof(srgb));
    memset(out + 38, 0x01, 16);                          /* nessun modo «standard» */
    hml_kbl_dtd(out + 54);
    out[72 + 3] = 0xFC;                                  /* nome */
    hml_kbl_name(out + 72 + 5);
    out[90 + 3] = 0x10;                                  /* due descrittori vuoti */
    out[108 + 3] = 0x10;
    out[126] = 0;                                        /* nessuna estensione */
    out[127] = hml_kbl_checksum(out, 127);
    return 128;
}

/* apre un blocco del BDB (numero, lunghezza) e restituisce dove scriverne i dati */
static inline uint8_t *hml_kbl_block(uint8_t *bdb, size_t *pos, uint8_t id, unsigned size)
{
    uint8_t *b = bdb + *pos;
    b[0] = id;
    hml_kbl_put16(b + 1, size);
    *pos += 3 + size;
    return b + 3;
}

/* La VBT: 0 se non ci sta in max, altrimenti la lunghezza. */
static inline size_t hml_kbl_vbt(uint8_t *out, size_t max)
{
    if (max < HML_KBL_VBT_SIZE) {
        return 0;
    }
    memset(out, 0, HML_KBL_VBT_SIZE);
    memcpy(out, "$VBT KABYLAKE       ", 20);
    hml_kbl_put16(out + 20, 100);
    hml_kbl_put16(out + 22, HML_KBL_VBT_HEADER);
    hml_kbl_put16(out + 24, HML_KBL_VBT_SIZE);
    hml_kbl_put32(out + 28, HML_KBL_VBT_HEADER);

    uint8_t *bdb = out + HML_KBL_VBT_HEADER;
    size_t pos = HML_KBL_BDB_HEADER;
    memcpy(bdb, "BIOS_DATA_BLOCK ", 16);
    hml_kbl_put16(bdb + 16, HML_KBL_BDB_VERSION);
    hml_kbl_put16(bdb + 18, HML_KBL_BDB_HEADER);
    hml_kbl_put16(bdb + 20, HML_KBL_BDB_SIZE);

    /* 1, caratteristiche generali: niente VGA né TV, solo uscite digitali integrate */
    uint8_t *b = hml_kbl_block(bdb, &pos, 1, HML_KBL_B1_SIZE);
    b[4] = 0x04;                                         /* int_efp_support */

    /* 2, le uscite */
    b = hml_kbl_block(bdb, &pos, 2, HML_KBL_B2_SIZE);
    b[0] = 2;                                            /* piedino DDC della VGA (che non c'è): il valore solito */
    b[2] = 0x08;                                         /* all'avvio si accende il pannello (LFP1) */
    b[4] = HML_KBL_CHILD_SIZE;
    uint8_t *c = b + 5;                                  /* il pannello interno */
    hml_kbl_put16(c, 0x0008);                            /* DEVICE_HANDLE_LFP1: i915 lo pretende per il pannello */
    hml_kbl_put16(c + 2, 0x78C6);                        /* DEVICE_TYPE_eDP */
    c[16] = 10;                                          /* DVO_PORT_DPA */
    c[24] = 0x02;                                        /* dp */
    c[25] = 0x40;                                        /* AUX A */
    c[38] = 1;                                           /* al massimo HBR2 (216-229: 0 = HBR3, 1 = HBR2) */
    c += HML_KBL_CHILD_SIZE;                             /* una delle due USB-C, come DisplayPort normale */
    hml_kbl_put16(c, 0x0004);                            /* DEVICE_HANDLE_EFP1 */
    hml_kbl_put16(c + 2, 0x68C6);                        /* DEVICE_TYPE_DP */
    c[16] = 8;                                           /* DVO_PORT_DPC */
    c[19] = 0x04;                                        /* DDC dell'uscita C su Sunrise Point */
    c[24] = 0x02;                                        /* dp */
    c[25] = 0x20;                                        /* AUX C */
    c[38] = 1;                                           /* al massimo HBR2 */

    /* 12, scelte del driver: PSR e DRRS spenti (il pannello finto non li ha) */
    b = hml_kbl_block(bdb, &pos, 12, HML_KBL_B12_SIZE);
    hml_kbl_put16(b + 7, 1u << 0 | 3u << 11);            /* pannello come schermo principale; lvds_config 3 = eDP */
    hml_kbl_put16(b + 17, 1u << 15);                     /* pc_feature_valid: i bit spenti qui sono scelte, non buchi */

    /* 27, eDP: tempi, colori, collegamento */
    b = hml_kbl_block(bdb, &pos, 27, HML_KBL_B27_SIZE);
    for (int i = 0; i < 16; i++) {
        uint8_t *t = b + i * 10;
        hml_kbl_put16(t, HML_KBL_PPS_T1_T3);
        hml_kbl_put16(t + 2, HML_KBL_PPS_T8);
        hml_kbl_put16(t + 4, HML_KBL_PPS_T9);
        hml_kbl_put16(t + 6, HML_KBL_PPS_T10);
        hml_kbl_put16(t + 8, HML_KBL_PPS_T11_T12);
        b[164 + i * 2] = (HML_KBL_EDP_LANES - 1) << 4 | 1;   /* corsie (0, 1, 3 = 1, 2, 4) e velocità (1 = HBR) */
    }
    hml_kbl_put32(b + 160, 0x55555555);                  /* 2 bit a pannello: 1 = 24 bit per punto */
    /* edp_vswing_preemph (b + 204) resta 0: tensioni basse, le tabelle eDP di Kaby Lake U */

    /* 40, scelte del pannello */
    b = hml_kbl_block(bdb, &pos, 40, HML_KBL_B40_SIZE);
    b[0] = HML_KBL_PANEL_TYPE;
    b[1] = HML_KBL_PANEL_TYPE;                           /* secondo pannello: non c'è */
    b[2] = 0x40;                                         /* il pannello ha una sua EDID */

    /* 41 e 42, tabella dei pannelli e i suoi puntatori (contati dall'inizio del BDB) */
    uint8_t *ptr = hml_kbl_block(bdb, &pos, 41, HML_KBL_B41_SIZE);
    b = hml_kbl_block(bdb, &pos, 42, HML_KBL_B42_SIZE);
    size_t base = (size_t)(b - bdb);
    ptr[0] = 3;                                          /* tre tabelle a pannello */
    for (int i = 0; i < 16; i++) {
        size_t off = (size_t)i * HML_KBL_LFP_ENTRY;
        uint8_t *p = ptr + 1 + i * 9;
        hml_kbl_put16(p, base + off);
        p[2] = HML_KBL_FP_SIZE - 6;
        hml_kbl_put16(p + 3, base + off + HML_KBL_FP_SIZE);
        p[5] = 18;
        hml_kbl_put16(p + 6, base + off + HML_KBL_FP_SIZE + 18);
        p[8] = 10;
        hml_kbl_put16(b + off, HML_KBL_HACTIVE);         /* fp_timing: conta solo la risoluzione, il resto è LVDS */
        hml_kbl_put16(b + off + 2, HML_KBL_VACTIVE);
        hml_kbl_put16(b + off + HML_KBL_FP_SIZE - 2, 0xFFFF);
        hml_kbl_dtd(b + off + HML_KBL_FP_SIZE);
        hml_kbl_pnp(b + off + HML_KBL_FP_SIZE + 18);
        hml_kbl_name(b + 16 * HML_KBL_LFP_ENTRY + i * 13);
    }
    hml_kbl_put16(ptr + 145, base + 16 * HML_KBL_LFP_ENTRY);
    ptr[147] = 13;

    /* 43, retroilluminazione: PWM del PCH, attiva alta */
    b = hml_kbl_block(bdb, &pos, 43, HML_KBL_B43_SIZE);
    b[0] = 6;
    for (int i = 0; i < 16; i++) {
        uint8_t *e = b + 1 + i * 6;
        e[0] = 2;                                        /* PWM; il bit 2 spento = attiva alta */
        hml_kbl_put16(e + 1, HML_KBL_PWM_HZ);
        e[3] = HML_KBL_PWM_MIN;
        b[97 + i] = 255;                                 /* luminosità iniziale */
        b[113 + i] = 0x02;                               /* comandata dal blocco schermo, regolatore 0 */
    }

    /* i915 non controlla la somma; la mettiamo giusta (zero su tutta la VBT) per chi la guardasse */
    out[26] = hml_kbl_checksum(out, HML_KBL_VBT_SIZE);
    return pos == HML_KBL_BDB_SIZE ? HML_KBL_VBT_SIZE : 0;
}

#endif
