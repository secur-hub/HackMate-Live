/*
 * hml-igd-3d.h: disegno 3D di prova per il motore «vuoto» di hml-igd (opzione disegno-3d=on, spenta di base).
 *
 * Il motore 3D del simulatore non esegue gli shader. Per far comparire qualcosa della scrivania composta da
 * WindowServer con Metal (CompositorMetal) qui si segue lo stato 3D dei comandi (Gen9: STATE_BASE_ADDRESS, vertex
 * buffer ed element, binding table, sampler, blend, viewport, scissor, 3DSTATE_VS/PS, costanti) e a ogni 3DPRIMITIVE
 * si disegna «ad alto livello» sul render target vero, senza eseguire le istruzioni EU:
 *   - dello shader dei pixel si leggono solo i messaggi SEND (quale binding table è il render target, quali texture e
 *     sampler legge): da lì si capisce se il disegno è «texture» o «colore pieno»;
 *   - le posizioni si prendono dal primo vertex element (coordinate già normalizzate, oppure punti dello schermo, oppure
 *     con una matrice 4x4 cercata nelle costanti del vertex shader), le coordinate della texture dal primo elemento a
 *     due componenti fra 0 e 1 (altrimenti la texture si stende sul rettangolo del disegno);
 *   - triangoli e rettangoli si riempiono in C, con il campionamento (punto più vicino) e il blend del BLEND_STATE.
 * È una prova: niente interprete delle istruzioni, niente profondità, niente compressione. Nel registro vanno solo
 * numeri: contatori, formati, misure, hash e nomi delle istruzioni dei kernel (mai i kernel stessi).
 *
 * Riferimenti: i manuali pubblici di Intel (PRM Skylake, volumi 2 e 7) e Mesa (genxml gen9.xml, brw_disasm.c,
 * isl_format.c). Licenza: GPL-2.0-or-later, come QEMU. Questo file si include da hml-igd.c dopo il motore vuoto.
 */

#include <math.h>
#include "qemu/rcu.h"

#define D3_MAX_VE      34
#define D3_MAX_VB      33
#define D3_MAX_VERTS   16384
#define D3_TLB         256
#define D3_KMAX        16384          /* byte di kernel letti al massimo */
#define D3_SAY_DRAWS   12             /* disegni descritti per intero all'inizio */
#define D3_SAY_KERNELS 40             /* kernel descritti al massimo */

typedef struct D3State {
    uint64_t lrca;
    uint64_t sba_general, sba_surface, sba_dynamic, sba_instruction, sba_bindless;
    uint64_t bt_pool;               /* 3DSTATE_BINDING_TABLE_POOL_ALLOC, 0 = spento */
    struct { uint64_t addr; uint32_t pitch, size; bool null; bool set; } vb[D3_MAX_VB];
    uint32_t ve[D3_MAX_VE][2];
    int nve;
    uint32_t topo;
    uint64_t ib_addr;
    uint32_t ib_size, ib_fmt;
    uint32_t bt_vs, bt_ps, samp_vs, samp_ps;
    uint32_t blend_ptr, cc_ptr, sfclip_ptr, scissor_ptr;
    bool blend_set;
    uint32_t drect[3];
    uint32_t vs[9], ps[12], ps_extra[2], wm[2], raster[5], sbe[6];
    uint32_t const_vs[11], const_ps[11];
    uint32_t pipeline;              /* PIPELINE_SELECT: 0 = 3D, 1 = media, 2 = GPGPU */
    /* F12: profondità e stencil, 3DSTATE_PS_BLEND, valore di pulizia della profondità */
    uint32_t ps_blend[2], wmds[4], dbuf[8], sbuf[5], clrp[3];
} D3State;

typedef struct D3Kernel {
    uint64_t addr, hash;
    uint32_t prefix;                /* hash dei primi 64 byte: se cambia, il kernel all'indirizzo è un altro */
    uint32_t size, ninstr, ncompact;
    int stage;                      /* 0 = VS, 1 = PS */
    int rt_bti;                     /* binding table del render target (scrittura con EOT), -1 = nessuna */
    int nsample;                    /* messaggi al campionatore */
    uint8_t tex_bti[4], samp_idx[4], samp_type[4];
    uint32_t n_dp_read, n_urb, n_sends_reg, n_sends_split, n_other;
    uint32_t n_rtread;              /* letture del render target (render cache, tipo 1101b): blend fatto dallo shader */
    int dp_bti;                     /* binding table della prima lettura di dati con descrittore immediato, -1 = nessuna */
    uint64_t draws;
    uint16_t opc[128];
    bool said;
    int id;
} D3Kernel;

typedef struct D3KStat {
    uint64_t hash, draws;
    uint32_t size;
    int stage, rt_bti, nsample, dp_bti;
} D3KStat;

typedef struct D3Surf {
    uint32_t type, fmt, tile, w, h, pitch, chsel;
    uint64_t base;
    uint32_t raw[16];
    bool ok;
} D3Surf;

typedef struct D3Tlb {
    uint64_t va;                    /* pagina (senza i 12 bit bassi) + 1; 0 = vuota */
    uint8_t *host;
    hwaddr len;
    bool mapped, written, slow;
    uint64_t pa;
} D3Tlb;

/* attribuzione=on (F12): uno «scrittore» è un tipo di disegno (impronta del PS, come lo disegna il simulatore, formato
 * della texture). Per ogni immagine dello schermo si ricorda chi ha scritto ogni punto e di che colore. */
#define D3_MAXW   4000
#define D3_MAXOWN 10
typedef struct D3Writer {
    uint64_t key, hash;
    uint32_t id;
    int kind;                       /* 0 texture, 1 colore dai vertici, 2 colore costante, 3 pulizia veloce, 4 riempimento */
    uint32_t tex_fmt, tex_w, tex_h, tex_tile, tex_chsel, samp_type, nsample, blend_e0, wmask, rt_fmt, rt_w, rt_h;
    uint32_t psize, tce, texc, rtread;
    uint32_t tx_fmt[4], tx_w[4], tx_h[4];   /* tutte le texture campionate dal PS (fino a 4) */
    uint64_t tex_pa;
    float konst[4], vcol[4];
    uint64_t draws, draws_screen, px_screen, px_all;
    uint16_t mg_c[4], mt_c[4];      /* colori RGBA a 4 bit più frequenti (Misra-Gries): in uscita e texel letti */
    uint64_t mg_n[4], mt_n[4];
    bool said;
} D3Writer;

typedef struct D3Own {
    uint64_t pa;                    /* pagina fisica dell'inizio dell'immagine */
    uint32_t w, h;
    bool screen;                    /* è stata (almeno una volta) un'immagine dello schermo */
    uint32_t *px;                   /* scrittore << 12 | RGB a 4 bit; 0 = mai scritto dal 3D */
} D3Own;

typedef struct D3Src {              /* chi ha scritto per ultimo una superficie (pagina fisica dell'inizio) */
    uint32_t last_id, n3d, nblit, nclear;
    uint32_t secs;                  /* F19b: quando (secondi del riepilogo d3d), per eu-sorgente */
} D3Src;

typedef struct D3 {
    GHashTable *states;             /* lrca -> D3State */
    GHashTable *kernels;            /* indirizzo -> D3Kernel */
    uint32_t *op3;                  /* comandi 3D per intestazione (bit 31:16) */
    uint32_t op2[128];              /* comandi 2D (blitter) per codice */
    uint32_t nkernels;
    uint64_t prims, drawn, drawn_tex, drawn_color, drawn_clear, pixels, pixels_tex;
    uint64_t skip_nort, skip_pos, skip_fmt, skip_topo, skip_resolve, skip_color, skip_mem, skip_media;
    uint64_t pos_ndc, pos_pix, pos_mat, tc_vert, tc_bbox, flip_y;
    uint64_t rt_on_screen;
    uint64_t ns;                    /* tempo del processore speso a disegnare */
    uint32_t said_draws, said_rts;
    uint64_t rt_seen[16];
    uint32_t last_said;
    D3Tlb tlb[D3_TLB];
    GHashTable *khash;              /* hash del kernel -> D3KStat (kernel diversi davvero, ovunque siano) */
    uint64_t scan_pa[8];            /* pagine fisiche delle ultime immagini date al piano 1 della pipe A */
    uint32_t scan_n;
    int64_t win_start, win_ns;      /* tempo speso nell'ultimo secondo: oltre il 95% i disegni si saltano */
    uint64_t skip_budget, pulled_fill, skip_complex;
    /* F12 */
    uint64_t n_ztest, n_stest, n_norw, n_zbuf, n_sbuf, n_hz, n_hz_clear, n_copy, n_copy_px, n_radial, z_fail, s_fail;
    uint64_t n_texc, n_yuv, n_rtr;
    uint32_t ds_said, copy_said;
    GtCtx *cur;                     /* il contesto del disegno in corso (per le descrizioni) */
    /* attribuzione=on */
    GHashTable *writers;            /* chiave -> D3Writer */
    D3Writer *wlist[D3_MAXW + 1];
    uint32_t nwriters, attr_said, clears_said;
    D3Own own[D3_MAXOWN];
    GHashTable *srcs;               /* pagina fisica -> D3Src */
    /* F14: attribuzione anche dei disegni fatti dall'interprete EU (eu=on): scrittore di tipo 6 */
    D3Writer *eu_wr;
    D3Own *eu_own;
    uint64_t eu_base, eu_px;
    /* F19b: eu-sorgente=HASH:HASH, superfici lette e render target dei PS scelti */
    bool sorg_parsed;
    int nsorg;
    struct D3Sorg *sorg;
    uint32_t rep_secs;
    int64_t rep_ns;
    float sorg_bb[4];               /* riquadro dei vertici dell'ultimo disegno EU (x0, y0, x1, y1), per eu-sorgente */
    int sorg_tag[4];                /* taglio dell'ultimo disegno EU */
    uint32_t sorg_nv, sorg_cull;
} D3;

static inline uint32_t d3_now_secs(struct D3 *d)
{
    return d->rep_secs + (uint32_t)(d->rep_ns ? (get_clock() - d->rep_ns) / 1000000000 : 0);
}

#define D3_SORG_MAX   8
#define D3_SORG_LINES 60            /* righe «eu sorgente» per PS, oltre al riepilogo */
typedef struct D3Sorg {
    uint64_t hash;
    uint64_t draws, draws_eu, draws_screen, px, px_screen;
    uint32_t lines, changes[4], rt_changes, nrt;
    uint32_t imp[4];                /* impronta dell'ultimo contenuto visto di ogni texture */
    uint64_t tex_pa[4], rt_pa, rt_pas[8];
    uint32_t chg_secs[4], last_secs;
    uint32_t zero_draws[4];         /* disegni con la texture tutta a zero (nei punti provati) */
    uint32_t big;                   /* disegni grandi già scritti */
} D3Sorg;

static const char *const d3_opname[128] = {
    [0x01] = "mov", [0x02] = "sel", [0x03] = "movi", [0x04] = "not", [0x05] = "and", [0x06] = "or", [0x07] = "xor",
    [0x08] = "shr", [0x09] = "shl", [0x0A] = "smov", [0x0C] = "asr", [0x10] = "cmp", [0x11] = "cmpn", [0x12] = "csel",
    [0x17] = "bfrev", [0x18] = "bfe", [0x19] = "bfi1", [0x1A] = "bfi2", [0x20] = "jmpi", [0x21] = "brd", [0x22] = "if",
    [0x23] = "brc", [0x24] = "else", [0x25] = "endif", [0x27] = "while", [0x28] = "break", [0x29] = "cont",
    [0x2A] = "halt", [0x2B] = "calla", [0x2C] = "call", [0x2D] = "ret", [0x2E] = "goto", [0x2F] = "join",
    [0x30] = "wait", [0x31] = "send", [0x32] = "sendc", [0x33] = "sends", [0x34] = "sendsc", [0x38] = "math",
    [0x40] = "add", [0x41] = "mul", [0x42] = "avg", [0x43] = "frc", [0x44] = "rndu", [0x45] = "rndd", [0x46] = "rnde",
    [0x47] = "rndz", [0x48] = "mac", [0x49] = "mach", [0x4A] = "lzd", [0x4B] = "fbh", [0x4C] = "fbl", [0x4D] = "cbit",
    [0x4E] = "addc", [0x4F] = "subb", [0x50] = "sad2", [0x51] = "sada2", [0x54] = "dp4", [0x55] = "dph", [0x56] = "dp3",
    [0x57] = "dp2", [0x59] = "line", [0x5A] = "pln", [0x5B] = "mad", [0x5C] = "lrp", [0x5D] = "madm", [0x7E] = "nop",
};

static D3 *d3_get(HmlIgd *s)
{
    if (!s->d3) {
        D3 *d = g_new0(D3, 1);
        d->states = g_hash_table_new_full(g_int64_hash, g_int64_equal, NULL, g_free);
        d->kernels = g_hash_table_new_full(g_int64_hash, g_int64_equal, NULL, g_free);
        d->op3 = g_new0(uint32_t, 65536);
        d->khash = g_hash_table_new_full(g_int64_hash, g_int64_equal, NULL, g_free);
        s->d3 = d;
    }
    return s->d3;
}

static D3State *d3_state(HmlIgd *s, uint64_t lrca)
{
    D3 *d = d3_get(s);
    D3State *st = g_hash_table_lookup(d->states, &lrca);
    if (!st) {
        if (g_hash_table_size(d->states) > 4096) {
            g_hash_table_remove_all(d->states);
        }
        st = g_new0(D3State, 1);
        st->lrca = lrca;
        g_hash_table_insert(d->states, &st->lrca, st);
    }
    return st;
}

/* --- memoria della GPU con una piccola TLB: pagina virtuale -> puntatore del processore ------------------------ */
static void d3_tlb_flush(HmlIgd *s)
{
    D3 *d = d3_get(s);
    for (int i = 0; i < D3_TLB; i++) {
        D3Tlb *t = &d->tlb[i];
        if (t->mapped) {
            address_space_unmap(pci_get_address_space(PCI_DEVICE(s)), t->host, t->len, true, t->written ? t->len : 0);
        }
        memset(t, 0, sizeof(*t));
    }
}

static D3Tlb *d3_page(HmlIgd *s, GtCtx *c, uint64_t va)
{
    D3 *d = d3_get(s);
    uint64_t pg = (va >> 12) + 1;
    D3Tlb *t = &d->tlb[(va >> 12) % D3_TLB];
    if (t->va == pg) {
        return t->host || t->slow ? t : NULL;
    }
    if (t->mapped) {
        address_space_unmap(pci_get_address_space(PCI_DEVICE(s)), t->host, t->len, true, t->written ? t->len : 0);
    }
    memset(t, 0, sizeof(*t));
    uint64_t pa;
    if (!gt_xlate(s, c, false, va & ~0xFFFull, &pa)) {
        t->va = pg;                 /* non mappata: si ricorda il «no» */
        return NULL;
    }
    t->va = pg;
    t->pa = pa & ~0xFFFull;
    uint8_t *m = stolen_ptr(s, t->pa, 4096);
    if (m) {
        t->host = m;
        return t;
    }
    AddressSpace *as = pci_get_address_space(PCI_DEVICE(s));
    hwaddr xlat, l = 4096;
    bool ram;
    {
        RCU_READ_LOCK_GUARD();
        MemoryRegion *mr = address_space_translate(as, t->pa, &xlat, &l, true, MEMTXATTRS_UNSPECIFIED);
        ram = memory_region_is_ram(mr) && !memory_region_is_rom(mr) && l >= 4096;
    }
    if (ram) {
        hwaddr len = 4096;
        void *p = address_space_map(as, t->pa, &len, true, MEMTXATTRS_UNSPECIFIED);
        if (p && len == 4096) {
            t->host = p;
            t->len = len;
            t->mapped = true;
            return t;
        }
        if (p) {
            address_space_unmap(as, p, len, true, 0);
        }
    }
    t->slow = true;
    return t;
}

static bool d3_rd(HmlIgd *s, GtCtx *c, uint64_t va, void *buf, int len)
{
    uint8_t *b = buf;
    while (len > 0) {
        int chunk = MIN(len, 4096 - (int)(va & 0xFFF));
        D3Tlb *t = d3_page(s, c, va);
        if (!t) {
            memset(b, 0, len);
            return false;
        }
        if (t->host) {
            memcpy(b, t->host + (va & 0xFFF), chunk);
        } else {
            gpu_read(s, t->pa + (va & 0xFFF), b, chunk);
        }
        va += chunk;
        b += chunk;
        len -= chunk;
    }
    return true;
}

static bool d3_wr(HmlIgd *s, GtCtx *c, uint64_t va, const void *buf, int len)
{
    const uint8_t *b = buf;
    while (len > 0) {
        int chunk = MIN(len, 4096 - (int)(va & 0xFFF));
        D3Tlb *t = d3_page(s, c, va);
        if (!t) {
            return false;
        }
        if (t->host) {
            memcpy(t->host + (va & 0xFFF), b, chunk);
            t->written = true;
        } else {
            gpu_write(s, t->pa + (va & 0xFFF), b, chunk);
        }
        va += chunk;
        b += chunk;
        len -= chunk;
    }
    return true;
}

static uint32_t d3_rd32(HmlIgd *s, GtCtx *c, uint64_t va)
{
    uint32_t v = 0;
    d3_rd(s, c, va, &v, 4);
    return le32_to_cpu(v);
}

/* --- formati ------------------------------------------------------------------------------------------------ */
static float d3_half(uint16_t h)
{
    uint32_t sgn = (h >> 15) & 1, e = (h >> 10) & 31, m = h & 1023;
    float v;
    if (e == 0) {
        v = ldexpf((float)m, -24);
    } else if (e == 31) {
        v = m ? NAN : INFINITY;
    } else {
        v = ldexpf((float)(m | 1024), (int)e - 25);
    }
    return sgn ? -v : v;
}

static uint16_t d3_tohalf(float f)
{
    if (!(f > 0)) {
        return 0;                   /* colori: i negativi e NaN a zero */
    }
    if (f >= 65504.0f) {
        return 0x7BFF;
    }
    int e;
    float m = frexpf(f, &e);        /* f = m * 2^e, m in [0.5, 1) */
    int he = e + 14;
    if (he <= 0) {
        return (uint16_t)lrintf(ldexpf(f, 24));
    }
    uint32_t mm = (uint32_t)lrintf((m * 2.0f - 1.0f) * 1024.0f);
    if (mm == 1024) {
        mm = 0;
        he++;
    }
    return (uint16_t)((he << 10) | mm);
}

/* byte per punto dei formati delle superfici che si sanno leggere (0 = sconosciuto) */
static int d3_bpp(uint32_t fmt)
{
    switch (fmt) {
    case 0x0C0: case 0x0C1: case 0x0C2: case 0x0C3: case 0x0C7: case 0x0C8: case 0x0D1: case 0x0D2:
    case 0x0E9: case 0x0EA: case 0x0EB: case 0x0EC: case 0x0D8: case 0x0D7: case 0x0CC: case 0x0D0:
        return 4;
    case 0x084: case 0x080: case 0x085:
        return 8;
    case 0x000:
        return 16;
    case 0x100: case 0x106: case 0x10A: case 0x10E:
        return 2;
    case 0x140: case 0x144:
        return 1;
    default:
        return 0;
    }
}

static float d3_unorm(uint32_t v, int bits)
{
    return (float)v / (float)((1u << bits) - 1);
}

static void d3_unpack(uint32_t fmt, const uint8_t *p, float o[4])
{
    uint32_t v = (uint32_t)p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24;
    o[0] = o[1] = o[2] = 0;
    o[3] = 1;
    switch (fmt) {
    case 0x0C0: case 0x0C1: case 0x0E9: case 0x0EA:          /* B8G8R8A8 / B8G8R8X8 */
        o[0] = p[2] / 255.0f; o[1] = p[1] / 255.0f; o[2] = p[0] / 255.0f;
        o[3] = (fmt == 0x0C0 || fmt == 0x0C1) ? p[3] / 255.0f : 1;
        break;
    case 0x0C7: case 0x0C8: case 0x0EB: case 0x0EC:          /* R8G8B8A8 / R8G8B8X8 */
        o[0] = p[0] / 255.0f; o[1] = p[1] / 255.0f; o[2] = p[2] / 255.0f;
        o[3] = (fmt == 0x0C7 || fmt == 0x0C8) ? p[3] / 255.0f : 1;
        break;
    case 0x0D1: case 0x0D2:                                  /* B10G10R10A2 */
        o[2] = d3_unorm(v & 1023, 10); o[1] = d3_unorm((v >> 10) & 1023, 10); o[0] = d3_unorm((v >> 20) & 1023, 10);
        o[3] = d3_unorm(v >> 30, 2);
        break;
    case 0x0C2: case 0x0C3:                                  /* R10G10B10A2 */
        o[0] = d3_unorm(v & 1023, 10); o[1] = d3_unorm((v >> 10) & 1023, 10); o[2] = d3_unorm((v >> 20) & 1023, 10);
        o[3] = d3_unorm(v >> 30, 2);
        break;
    case 0x0CC:                                              /* R16G16_UNORM */
        o[0] = d3_unorm(v & 0xFFFF, 16); o[1] = d3_unorm(v >> 16, 16);
        break;
    case 0x0D0:                                              /* R16G16_FLOAT */
        o[0] = d3_half((uint16_t)(v & 0xFFFF));
        o[1] = d3_half((uint16_t)(v >> 16));
        break;
    case 0x10E:                                              /* R16_FLOAT */
        o[0] = d3_half((uint16_t)(v & 0xFFFF));
        break;
    case 0x0D8: {                                            /* R32_FLOAT */
        float f;
        memcpy(&f, p, 4);
        o[0] = f;
        break;
    }
    case 0x084:                                              /* R16G16B16A16_FLOAT */
        for (int k = 0; k < 4; k++) {
            o[k] = d3_half((uint16_t)(p[2 * k] | p[2 * k + 1] << 8));
        }
        break;
    case 0x080:                                              /* R16G16B16A16_UNORM */
        for (int k = 0; k < 4; k++) {
            o[k] = d3_unorm((uint32_t)(p[2 * k] | p[2 * k + 1] << 8), 16);
        }
        break;
    case 0x000:
        memcpy(o, p, 16);
        break;
    case 0x100:                                              /* B5G6R5 */
        o[2] = d3_unorm(v & 31, 5); o[1] = d3_unorm((v >> 5) & 63, 6); o[0] = d3_unorm((v >> 11) & 31, 5);
        break;
    case 0x106:                                              /* R8G8 */
        o[0] = p[0] / 255.0f; o[1] = p[1] / 255.0f;
        break;
    case 0x10A:                                              /* R16_UNORM */
        o[0] = d3_unorm(v & 0xFFFF, 16);
        break;
    case 0x140:                                              /* R8 */
        o[0] = p[0] / 255.0f;
        break;
    case 0x144:                                              /* A8 */
        o[3] = p[0] / 255.0f;
        break;
    default:
        o[0] = o[1] = o[2] = 0.5f;
    }
}

static uint8_t d3_u8(float f)
{
    return f <= 0 ? 0 : f >= 1 ? 255 : (uint8_t)lrintf(f * 255.0f);
}

static uint32_t d3_u10(float f)
{
    return f <= 0 ? 0 : f >= 1 ? 1023 : (uint32_t)lrintf(f * 1023.0f);
}

static bool d3_pack(uint32_t fmt, const float c[4], uint8_t *p)
{
    uint32_t v;
    switch (fmt) {
    case 0x0C0: case 0x0C1: case 0x0E9: case 0x0EA:
        p[0] = d3_u8(c[2]); p[1] = d3_u8(c[1]); p[2] = d3_u8(c[0]); p[3] = (fmt == 0x0C0 || fmt == 0x0C1) ? d3_u8(c[3]) : 255;
        return true;
    case 0x0C7: case 0x0C8: case 0x0EB: case 0x0EC:
        p[0] = d3_u8(c[0]); p[1] = d3_u8(c[1]); p[2] = d3_u8(c[2]); p[3] = (fmt == 0x0C7 || fmt == 0x0C8) ? d3_u8(c[3]) : 255;
        return true;
    case 0x0D1: case 0x0D2:
        v = d3_u10(c[2]) | d3_u10(c[1]) << 10 | d3_u10(c[0]) << 20 | (uint32_t)(c[3] >= 1 ? 3 : c[3] <= 0 ? 0 : lrintf(c[3] * 3)) << 30;
        p[0] = v; p[1] = v >> 8; p[2] = v >> 16; p[3] = v >> 24;
        return true;
    case 0x0C2: case 0x0C3:
        v = d3_u10(c[0]) | d3_u10(c[1]) << 10 | d3_u10(c[2]) << 20 | (uint32_t)(c[3] >= 1 ? 3 : c[3] <= 0 ? 0 : lrintf(c[3] * 3)) << 30;
        p[0] = v; p[1] = v >> 8; p[2] = v >> 16; p[3] = v >> 24;
        return true;
    case 0x084:
        for (int k = 0; k < 4; k++) {
            uint16_t h = d3_tohalf(c[k]);
            p[2 * k] = h;
            p[2 * k + 1] = h >> 8;
        }
        return true;
    case 0x0D0: {
        uint16_t r = d3_tohalf(c[0]), g = d3_tohalf(c[1]);
        p[0] = r; p[1] = r >> 8; p[2] = g; p[3] = g >> 8;
        return true;
    }
    case 0x10E: {
        uint16_t r = d3_tohalf(c[0]);
        p[0] = r; p[1] = r >> 8;
        return true;
    }
    case 0x140:
        p[0] = d3_u8(c[0]);
        return true;
    case 0x144:
        p[0] = d3_u8(c[3]);
        return true;
    case 0x106:
        p[0] = d3_u8(c[0]); p[1] = d3_u8(c[1]);
        return true;
    default:
        return false;
    }
}

/* elemento dei vertici -> 4 float (solo i formati che servono a posizioni, coordinate e colori) */
static bool d3_vfetch(uint32_t fmt, const uint8_t *p, float o[4], int *ncomp)
{
    float f[4] = { 0, 0, 0, 1 };
    int n = 4;
    switch (fmt) {
    case 0x000: memcpy(f, p, 16); n = 4; break;
    case 0x040: memcpy(f, p, 12); n = 3; break;
    case 0x085: memcpy(f, p, 8); n = 2; break;
    case 0x0D8: memcpy(f, p, 4); n = 1; break;
    case 0x084:
        for (int k = 0; k < 4; k++) {
            f[k] = d3_half((uint16_t)(p[2 * k] | p[2 * k + 1] << 8));
        }
        break;
    case 0x0D0:
        f[0] = d3_half((uint16_t)(p[0] | p[1] << 8));
        f[1] = d3_half((uint16_t)(p[2] | p[3] << 8));
        n = 2;
        break;
    case 0x0C7: case 0x0C0: case 0x0CC: case 0x080: {
        float t[4];
        d3_unpack(fmt, p, t);
        memcpy(f, t, sizeof(f));
        n = fmt == 0x0CC ? 2 : 4;
        break;
    }
    case 0x002: case 0x001: {                                 /* R32G32B32A32_UINT/SINT */
        for (int k = 0; k < 4; k++) {
            int32_t v;
            memcpy(&v, p + 4 * k, 4);
            f[k] = fmt == 0x001 ? (float)v : (float)(uint32_t)v;
        }
        break;
    }
    case 0x086: case 0x087: {                                 /* R32G32_SINT/UINT */
        for (int k = 0; k < 2; k++) {
            int32_t v;
            memcpy(&v, p + 4 * k, 4);
            f[k] = fmt == 0x086 ? (float)v : (float)(uint32_t)v;
        }
        n = 2;
        break;
    }
    case 0x0D6: case 0x0D7: {
        int32_t v;
        memcpy(&v, p, 4);
        f[0] = fmt == 0x0D6 ? (float)v : (float)(uint32_t)v;
        n = 1;
        break;
    }
    default:
        return false;
    }
    memcpy(o, f, sizeof(f));
    *ncomp = n;
    return true;
}

/* --- kernel: solo la forma (lunghezza, nomi delle istruzioni, messaggi SEND) ------------------------------------ */
static uint64_t d3_fnv(const uint8_t *b, size_t n)
{
    uint64_t h = 1469598103934665603ull;
    for (size_t i = 0; i < n; i++) {
        h = (h ^ b[i]) * 1099511628211ull;
    }
    return h;
}

static void d3_kernel_analyze(D3Kernel *k, const uint8_t *code, uint32_t max)
{
    uint32_t off = 0;
    k->rt_bti = -1;
    k->dp_bti = -1;
    k->nsample = 0;
    memset(k->opc, 0, sizeof(k->opc));
    k->ninstr = k->ncompact = k->n_dp_read = k->n_urb = k->n_sends_reg = k->n_sends_split = k->n_other = 0;
    k->n_rtread = 0;
    while (off + 8 <= max) {
        uint32_t dw[4];
        memcpy(dw, code + off, 8);
        dw[0] = le32_to_cpu(dw[0]);
        uint32_t op = dw[0] & 0x7F;
        k->ninstr++;
        k->opc[op]++;
        if (dw[0] & (1u << 29)) {                 /* istruzione compatta, 64 bit */
            k->ncompact++;
            off += 8;
            continue;
        }
        if (off + 16 > max) {
            break;
        }
        memcpy(dw, code + off, 16);
        for (int i = 0; i < 4; i++) {
            dw[i] = le32_to_cpu(dw[i]);
        }
        off += 16;
        if (op == 0x31 || op == 0x32) {
            uint32_t sfid = (dw[0] >> 24) & 0xF;
            bool imm = ((dw[2] >> 25) & 3) == 3;          /* src1: file dei registri, 3 = immediato */
            if (!imm) {
                k->n_sends_reg++;
                continue;
            }
            uint32_t desc = dw[3];
            if (sfid == 5 && ((desc >> 14) & 0xF) == 0xC) {   /* render cache: scrittura del render target */
                if (k->rt_bti < 0 || (desc >> 31)) {
                    k->rt_bti = desc & 0xFF;
                }
            } else if (sfid == 5 && ((desc >> 14) & 0xF) == 0xD) {   /* lettura del render target */
                k->n_rtread++;
            } else if (sfid == 2) {                           /* campionatore */
                if (k->nsample < 4) {
                    k->tex_bti[k->nsample] = desc & 0xFF;
                    k->samp_idx[k->nsample] = (desc >> 8) & 0xF;
                    k->samp_type[k->nsample] = (desc >> 12) & 0x1F;
                }
                k->nsample++;
            } else if (sfid == 6) {
                k->n_urb++;
            } else if (sfid == 9 || sfid == 10 || sfid == 12 || sfid == 4) {
                k->n_dp_read++;
                if (k->dp_bti < 0) {
                    k->dp_bti = desc & 0xFF;
                }
            } else {
                k->n_other++;
            }
            if (desc >> 31) {                                 /* fine del thread */
                break;
            }
        } else if (op == 0x33 || op == 0x34) {           /* sends (Gen9): descrittore immediato se il bit 77 è 0 */
            k->n_sends_split++;
            uint32_t sfid = (dw[0] >> 24) & 0xF, desc = dw[3];
            if (!((dw[2] >> 13) & 1)) {
                if (sfid == 5 && ((desc >> 14) & 0xF) == 0xC) {
                    if (k->rt_bti < 0 || (desc >> 31)) {
                        k->rt_bti = desc & 0xFF;
                    }
                } else if (sfid == 5 && ((desc >> 14) & 0xF) == 0xD) {
                    k->n_rtread++;
                } else if (sfid == 2) {
                    if (k->nsample < 4) {
                        k->tex_bti[k->nsample] = desc & 0xFF;
                        k->samp_idx[k->nsample] = (desc >> 8) & 0xF;
                        k->samp_type[k->nsample] = (desc >> 12) & 0x1F;
                    }
                    k->nsample++;
                } else if (sfid == 6) {
                    k->n_urb++;
                } else if (sfid == 9 || sfid == 10 || sfid == 12 || sfid == 4) {
                    k->n_dp_read++;
                    if (k->dp_bti < 0) {
                        k->dp_bti = desc & 0xFF;
                    }
                }
            } else {
                k->n_sends_reg++;
            }
            if (desc >> 31) {
                break;
            }
        }
    }
    k->size = off;
}

static void d3_kernel_say(D3Kernel *k)
{
    GString *g = g_string_new(NULL);
    uint16_t done[128] = { 0 };
    for (int n = 0; n < 10; n++) {
        int best = -1;
        for (int i = 0; i < 128; i++) {
            if (k->opc[i] && !done[i] && (best < 0 || k->opc[i] > k->opc[best])) {
                best = i;
            }
        }
        if (best < 0) {
            break;
        }
        done[best] = 1;
        if (d3_opname[best]) {
            g_string_append_printf(g, " %s=%u", d3_opname[best], k->opc[best]);
        } else {
            g_string_append_printf(g, " op%02x=%u", best, k->opc[best]);
        }
    }
    SAY("d3d: kernel %s n.%d all'indirizzo %#" PRIx64 ": hash %016" PRIx64 ", %u byte, %u istruzioni (%u compatte);%s; "
        "render target bt=%d, campionature %d (bt/sampler/tipo %u/%u/%u %u/%u/%u), letture dati %u, URB %u, send da "
        "registro %u, sends %u, altri %u, letture RT %u", k->stage ? "PS" : "VS", k->id, k->addr, k->hash, k->size, k->ninstr,
        k->ncompact, g->str, k->rt_bti, k->nsample, k->tex_bti[0], k->samp_idx[0], k->samp_type[0], k->tex_bti[1],
        k->samp_idx[1], k->samp_type[1], k->n_dp_read, k->n_urb, k->n_sends_reg, k->n_sends_split, k->n_other,
        k->n_rtread);
    g_string_free(g, true);
}

static D3Kernel *d3_kernel(HmlIgd *s, GtCtx *c, uint64_t addr, int stage)
{
    D3 *d = d3_get(s);
    uint8_t pre[64];
    if (!d3_rd(s, c, addr, pre, sizeof(pre))) {
        return NULL;
    }
    uint32_t ph = (uint32_t)d3_fnv(pre, sizeof(pre));
    D3Kernel *k = g_hash_table_lookup(d->kernels, &addr);
    if (k && k->prefix == ph && k->stage == stage) {
        return k;
    }
    if (!k) {
        if (g_hash_table_size(d->kernels) > 8192) {
            g_hash_table_remove_all(d->kernels);
        }
        k = g_new0(D3Kernel, 1);
        k->addr = addr;
        g_hash_table_insert(d->kernels, &k->addr, k);
    }
    g_autofree uint8_t *code = g_malloc0(D3_KMAX);
    d3_rd(s, c, addr, code, D3_KMAX);
    k->prefix = ph;
    k->stage = stage;
    d3_kernel_analyze(k, code, D3_KMAX);
    k->hash = d3_fnv(code, k->size);
    k->said = false;
    k->id = ++d->nkernels;
    if (k->id <= D3_SAY_KERNELS) {
        d3_kernel_say(k);
        k->said = true;
    }
    return k;
}

/* --- superfici ---------------------------------------------------------------------------------------------- */
static bool d3_surface(HmlIgd *s, GtCtx *c, D3State *st, uint32_t bt, int idx, D3Surf *o)
{
    memset(o, 0, sizeof(*o));
    uint64_t btbase = st->bt_pool ? st->bt_pool : st->sba_surface;
    uint32_t off = d3_rd32(s, c, btbase + bt + 4u * idx) & ~0x3Fu;
    uint32_t raw[16];
    if (!d3_rd(s, c, st->sba_surface + off, raw, sizeof(raw))) {
        return false;
    }
    for (int i = 0; i < 16; i++) {
        o->raw[i] = le32_to_cpu(raw[i]);
    }
    o->type = o->raw[0] >> 29;
    o->fmt = (o->raw[0] >> 18) & 0x1FF;
    o->tile = (o->raw[0] >> 12) & 3;
    o->w = (o->raw[2] & 0x3FFF) + 1;
    o->h = ((o->raw[2] >> 16) & 0x3FFF) + 1;
    o->pitch = (o->raw[3] & 0x3FFFF) + 1;
    o->chsel = (o->raw[7] >> 16) & 0xFFF;
    o->base = ((uint64_t)o->raw[9] << 32 | o->raw[8]) & 0xFFFFFFFFFFFFull;
    o->ok = o->type == 1 && d3_bpp(o->fmt) && o->base;
    return true;
}

/* indirizzo del punto (x, y) secondo il tiling: 0 lineare, 2 X (512 byte x 8 righe), 3 Y (128 byte x 32 righe) */
static inline uint64_t d3_texel(const D3Surf *f, uint32_t x, uint32_t y, int bpp)
{
    uint64_t xb = (uint64_t)x * bpp;
    switch (f->tile) {
    case 2:
        return f->base + ((uint64_t)(y >> 3) * (f->pitch >> 9) + (xb >> 9)) * 4096 + (y & 7) * 512 + (xb & 511);
    case 3:
        return f->base + ((uint64_t)(y >> 5) * (f->pitch >> 7) + (xb >> 7)) * 4096 + ((xb & 127) >> 4) * 512 +
               (y & 31) * 16 + (xb & 15);
    default:
        return f->base + (uint64_t)y * f->pitch + xb;
    }
}

static void d3_swizzle(uint32_t chsel, float c[4])
{
    if (!chsel) {
        return;
    }
    float in[4] = { c[0], c[1], c[2], c[3] }, out[4];
    for (int k = 0; k < 4; k++) {
        uint32_t sel = (chsel >> (9 - 3 * k)) & 7;
        out[k] = sel == 0 ? 0 : sel == 1 ? 1 : sel >= 4 ? in[sel - 4] : in[k];
    }
    memcpy(c, out, sizeof(out));
}

static int d3_wrap(int v, int n, uint32_t mode)
{
    switch (mode) {
    case 0:                                                    /* WRAP */
        v %= n;
        return v < 0 ? v + n : v;
    case 1: {                                                  /* MIRROR */
        int p = v % (2 * n);
        p = p < 0 ? p + 2 * n : p;
        return p < n ? p : 2 * n - 1 - p;
    }
    default:                                                   /* CLAMP e il resto */
        return v < 0 ? 0 : v >= n ? n - 1 : v;
    }
}

/* --- blend -------------------------------------------------------------------------------------------------- */
static float d3_factor(uint32_t f, const float s[4], const float d[4], const float k[4], int ch)
{
    switch (f) {
    case 0x01: return 1;
    case 0x02: return s[ch];
    case 0x03: return s[3];
    case 0x04: return d[3];
    case 0x05: return d[ch];
    case 0x06: return ch == 3 ? 1 : MIN(s[3], 1 - d[3]);
    case 0x07: return k[ch];
    case 0x08: return k[3];
    case 0x11: return 0;
    case 0x12: return 1 - s[ch];
    case 0x13: return 1 - s[3];
    case 0x14: return 1 - d[3];
    case 0x15: return 1 - d[ch];
    case 0x17: return 1 - k[ch];
    case 0x18: return 1 - k[3];
    default: return ch == 3 ? 1 - s[3] : 1 - s[3];
    }
}

static void d3_blend(uint32_t e0, const float src[4], float dst[4], const float k[4])
{
    if (!(e0 >> 31)) {
        memcpy(dst, src, 4 * sizeof(float));
        return;
    }
    uint32_t sf = (e0 >> 26) & 31, df = (e0 >> 21) & 31, fn = (e0 >> 18) & 7;
    uint32_t saf = (e0 >> 13) & 31, daf = (e0 >> 8) & 31, afn = (e0 >> 5) & 7;
    float o[4];
    for (int ch = 0; ch < 4; ch++) {
        uint32_t a = ch == 3 ? saf : sf, b = ch == 3 ? daf : df, f = ch == 3 ? afn : fn;
        float x = src[ch] * d3_factor(a, src, dst, k, ch), y = dst[ch] * d3_factor(b, src, dst, k, ch);
        switch (f) {
        case 1: o[ch] = x - y; break;
        case 2: o[ch] = y - x; break;
        case 3: o[ch] = MIN(src[ch], dst[ch]); break;
        case 4: o[ch] = MAX(src[ch], dst[ch]); break;
        default: o[ch] = x + y;
        }
    }
    memcpy(dst, o, sizeof(o));
}

/* --- il disegno --------------------------------------------------------------------------------------------- */
typedef struct D3Vert {
    float x, y, z;
    float tc[2];
    float col[4];
} D3Vert;

typedef struct D3Draw {
    D3Surf rt, tex;
    int rt_bpp, tex_bpp;
    bool textured, has_tc, has_col, has_const;
    float konst[4];                 /* colore dalle costanti del PS (colore pieno senza colore nei vertici) */
    float blendk[4];
    uint32_t blend_e0;
    uint32_t wmask;                 /* bit 3..0 = scrittura spenta di A, R, G, B */
    uint32_t samp_mode[2];          /* TCX, TCY */
    bool nonorm;
    int x0, y0, x1, y1;             /* rettangolo di taglio (incluso x0,y0, escluso x1,y1) */
    uint64_t pixels;
    bool mask1;                     /* maschere=on e texture a un canale: copertura del colore */
    /* profondita=on (F12): test di profondità e di stencil sui buffer veri, colore solo se il PS ha un RT scrivibile */
    bool ztest, zwrite, stest, swrite, norw, radial;
    bool yuv;                       /* yuv=on: [0] luminanza R8/R16, [1] crominanza R8G8/R16G16 (video a due piani) */
    D3Surf tex2;
    int tex2_bpp;
    D3Surf zb, sb;
    int zbpp, zfmt, zfunc, sfunc, sfail, szfail, spass;
    uint8_t sref, smask, swmask;
    D3Writer *wr;                   /* attribuzione=on */
    D3Own *own;                     /* attribuzione=on e render target sullo schermo */
} D3Draw;

/* --- attribuzione=on ------------------------------------------------------------------------------------------ */
static inline uint16_t d3_rgba4(const float c[4])
{
    return (uint16_t)((d3_u8(c[0]) >> 4) << 12 | (d3_u8(c[1]) >> 4) << 8 | (d3_u8(c[2]) >> 4) << 4 | d3_u8(c[3]) >> 4);
}

static void d3_mg(uint16_t *cv, uint64_t *nv, uint16_t c)
{
    int fr = -1;
    for (int i = 0; i < 4; i++) {
        if (nv[i] && cv[i] == c) {
            nv[i]++;
            return;
        }
        if (!nv[i] && fr < 0) {
            fr = i;
        }
    }
    if (fr >= 0) {
        cv[fr] = c;
        nv[fr] = 1;
        return;
    }
    for (int i = 0; i < 4; i++) {
        nv[i]--;
    }
}

static D3Src *d3_src(D3 *d, uint64_t pa, bool make)
{
    if (!d->srcs) {
        d->srcs = g_hash_table_new_full(g_int64_hash, g_int64_equal, g_free, g_free);
    }
    D3Src *r = g_hash_table_lookup(d->srcs, &pa);
    if (!r && make) {
        if (g_hash_table_size(d->srcs) > 65536) {
            g_hash_table_remove_all(d->srcs);
        }
        uint64_t *k = g_new(uint64_t, 1);
        *k = pa;
        r = g_new0(D3Src, 1);
        g_hash_table_insert(d->srcs, k, r);
    }
    return r;
}

/* il blitter (hml-igd-inv.h) ha scritto una superficie che comincia a va */
static G_GNUC_UNUSED void d3_note_blit(HmlIgd *s, GtCtx *c, bool g, uint64_t va)
{
    uint64_t pa;
    if (!s->d3attr || !s->d3 || !gt_xlate(s, c, g, va & ~0xFFFull, &pa)) {
        return;
    }
    D3Src *r = d3_src(s->d3, pa & ~0xFFFull, true);
    r->nblit++;
    r->last_id = 0xFFFF;
    r->secs = d3_now_secs(s->d3);
}

static D3Writer *d3_writer(D3 *d, uint64_t hash, int kind, const D3Surf *tex, uint32_t extra)
{
    if (!d->writers) {
        d->writers = g_hash_table_new_full(g_int64_hash, g_int64_equal, NULL, g_free);
    }
    uint64_t key = (hash * 31 + (uint64_t)kind) * 1099511628211ull ^ ((uint64_t)(tex ? tex->fmt : 0x3FF) << 20 | extra);
    D3Writer *w = g_hash_table_lookup(d->writers, &key);
    if (!w) {
        if (d->nwriters >= D3_MAXW) {
            return NULL;
        }
        w = g_new0(D3Writer, 1);
        w->key = key;
        w->hash = hash;
        w->kind = kind;
        w->id = ++d->nwriters;
        d->wlist[w->id] = w;
        g_hash_table_insert(d->writers, &w->key, w);
    }
    return w;
}

static D3Own *d3_own(D3 *d, uint64_t pa, const D3Surf *rt)
{
    D3Own *fr = NULL;
    for (int i = 0; i < D3_MAXOWN; i++) {
        if (d->own[i].px && d->own[i].pa == pa && d->own[i].w == rt->w && d->own[i].h == rt->h) {
            return &d->own[i];
        }
        if (!d->own[i].px && !fr) {
            fr = &d->own[i];
        }
    }
    if (!fr || rt->w > 8192 || rt->h > 8192) {
        return NULL;
    }
    fr->pa = pa;
    fr->w = rt->w;
    fr->h = rt->h;
    fr->px = g_new0(uint32_t, (size_t)rt->w * rt->h);
    return fr;
}

static void d3_writer_say(HmlIgd *s, D3 *d, D3Writer *w, int depth)
{
    static const char *const kn[] = { "texture", "colore dai vertici", "colore costante", "pulizia veloce", "riempimento",
                                      "copia fra immagini", "shader veri (eu)" };
    if (!w || w->said) {
        return;
    }
    w->said = true;
    char src[160] = "";
    D3Writer *sw = NULL;
    if (w->kind == 0 || w->kind == 5) {
        D3Src *r = d3_src(d, w->tex_pa, false);
        if (!r) {
            snprintf(src, sizeof(src), "nessuno (né 3D né blitter)");
        } else {
            if (r->last_id && r->last_id <= D3_MAXW) {
                sw = d->wlist[r->last_id];
            }
            snprintf(src, sizeof(src), "ultimo %s%u, disegni 3D %u, pulizie %u, blit %u",
                     r->last_id == 0xFFFF ? "blitter" : "scrittore n.", r->last_id == 0xFFFF ? 0 : r->last_id, r->n3d,
                     r->nclear, r->nblit);
        }
    }
    SAY("a3d: scrittore n.%u: PS %016" PRIx64 " (%u byte, campionature %u, tipo %u), %s; render target formato %#x %ux%u; "
        "texture formato %#x %ux%u tiling %u canali %03x coordinate %s, scritta da: %s; blend %08x maschera %x; "
        "costante %.3g %.3g %.3g %.3g; colore dei vertici %.3g %.3g %.3g %.3g; disegni %" PRIu64 " (sullo schermo %" PRIu64
        "), punti %" PRIu64 " (sullo schermo %" PRIu64 "); in uscita (RGBA a 4 bit) %04x~%" PRIu64 " %04x~%" PRIu64
        " %04x~%" PRIu64 " %04x~%" PRIu64 "; texel %04x~%" PRIu64 " %04x~%" PRIu64 " %04x~%" PRIu64 " %04x~%" PRIu64,
        w->id, w->hash, w->psize, w->nsample, w->samp_type, kn[w->kind], w->rt_fmt, w->rt_w, w->rt_h, w->tex_fmt, w->tex_w,
        w->tex_h, w->tex_tile, w->tex_chsel, w->tce ? "dai vertici" : "stese", src[0] ? src : "-", w->blend_e0, w->wmask,
        w->konst[0], w->konst[1], w->konst[2], w->konst[3], w->vcol[0], w->vcol[1], w->vcol[2], w->vcol[3], w->draws,
        w->draws_screen, w->px_all, w->px_screen, w->mg_c[0], w->mg_n[0], w->mg_c[1], w->mg_n[1], w->mg_c[2], w->mg_n[2],
        w->mg_c[3], w->mg_n[3], w->mt_c[0], w->mt_n[0], w->mt_c[1], w->mt_n[1], w->mt_c[2], w->mt_n[2], w->mt_c[3],
        w->mt_n[3]);
    if (w->rtread) {
        SAY("a3d: scrittore n.%u: il PS legge il render target (%u letture): il blend lo fa lo shader", w->id, w->rtread);
    }
    if (w->nsample > 1) {
        SAY("a3d: scrittore n.%u: texture campionate [0: %#x %ux%u] [1: %#x %ux%u] [2: %#x %ux%u] [3: %#x %ux%u]", w->id,
            w->tx_fmt[0], w->tx_w[0], w->tx_h[0], w->tx_fmt[1], w->tx_w[1], w->tx_h[1], w->tx_fmt[2], w->tx_w[2], w->tx_h[2],
            w->tx_fmt[3], w->tx_w[3], w->tx_h[3]);
    }
    if (sw && depth < 4) {
        d3_writer_say(s, d, sw, depth + 1);
    }
}

/* chi ha scritto i punti delle immagini dello schermo (ogni 60 s, con il riepilogo) */
static void d3_attr_report(HmlIgd *s, D3 *d, uint32_t secs)
{
    g_autofree uint32_t *cnt = g_new0(uint32_t, D3_MAXW + 1);
    g_autofree uint32_t *hist = g_new0(uint32_t, 8 * 4096);
    g_autofree int16_t *slot = g_new0(int16_t, D3_MAXW + 1);
    for (int i = 0; i < D3_MAXOWN; i++) {
        D3Own *o = &d->own[i];
        if (!o->px) {
            continue;
        }
        size_t n = (size_t)o->w * o->h;
        memset(cnt, 0, sizeof(uint32_t) * (D3_MAXW + 1));
        for (size_t k = 0; k < n; k++) {
            cnt[MIN(o->px[k] >> 12, D3_MAXW)]++;
        }
        uint32_t top[8] = { 0 };
        int nt = 0;
        for (int t = 0; t < 8; t++) {
            uint32_t best = 0;
            for (uint32_t id = 1; id <= d->nwriters; id++) {
                bool used = false;
                for (int u = 0; u < nt; u++) {
                    used |= top[u] == id;
                }
                if (!used && cnt[id] && (!best || cnt[id] > cnt[best])) {
                    best = id;
                }
            }
            if (!best || !cnt[best]) {
                break;
            }
            top[nt++] = best;
        }
        memset(slot, 0, sizeof(int16_t) * (D3_MAXW + 1));
        memset(hist, 0, sizeof(uint32_t) * 8 * 4096);
        for (int t = 0; t < nt; t++) {
            slot[top[t]] = t + 1;
        }
        g_autofree uint32_t *all = g_new0(uint32_t, 4096);
        for (size_t k = 0; k < n; k++) {
            uint32_t id = MIN(o->px[k] >> 12, D3_MAXW);
            if (id) {
                all[o->px[k] & 0xFFF]++;
            }
            if (slot[id]) {
                hist[(slot[id] - 1) * 4096 + (o->px[k] & 0xFFF)]++;
            }
        }
        GString *g = g_string_new(NULL);
        for (int t = 0; t < nt; t++) {
            uint32_t *h = hist + t * 4096, b = 0;
            for (uint32_t c = 1; c < 4096; c++) {
                b = h[c] > h[b] ? c : b;
            }
            g_string_append_printf(g, " n.%u=%u%% (%03x %u%%)", top[t], (unsigned)((uint64_t)cnt[top[t]] * 100 / n), b,
                                   cnt[top[t]] ? (unsigned)((uint64_t)h[b] * 100 / cnt[top[t]]) : 0);
        }
        uint32_t b1 = 0;
        for (uint32_t c = 1; c < 4096; c++) {
            b1 = all[c] > all[b1] ? c : b1;
        }
        SAY("a3d %us: immagine %d (fisico %#" PRIx64 ", %ux%u%s): mai scritti dal 3D %u%%, colore più frequente fra gli "
            "scritti %03x %u%%; scrittori:%s", secs, i, o->pa, o->w, o->h, o->screen ? ", schermo" : ", non sullo schermo",
            (unsigned)((uint64_t)cnt[0] * 100 / n), b1,
            n - cnt[0] ? (unsigned)((uint64_t)all[b1] * 100 / (n - cnt[0])) : 0, g->len ? g->str : " nessuno");
        g_string_free(g, true);
        for (int t = 0; t < nt; t++) {
            d3_writer_say(s, d, d->wlist[top[t]], 0);
        }
    }
}

/* stencil in tiling W (tessere da 64 x 64 byte, come intel_offset_S8 di Mesa, passo vero) */
static inline uint64_t d3_wtile(const D3Surf *f, uint32_t x, uint32_t y)
{
    uint32_t bx = x % 64, by = y % 64;
    return f->base + (uint64_t)(y / 64) * 64 * f->pitch + (uint64_t)(x / 64) * 4096 + 512 * (bx / 8) + 64 * (by / 8) +
           32 * ((by / 4) % 2) + 16 * ((bx / 4) % 2) + 8 * ((by / 2) % 2) + 4 * ((bx / 2) % 2) + 2 * (by % 2) + (bx % 2);
}

static inline bool d3_cmp(int f, float a, float b)
{
    switch (f) {
    case 0: return true;            /* ALWAYS */
    case 1: return false;           /* NEVER */
    case 2: return a < b;
    case 3: return a == b;
    case 4: return a <= b;
    case 5: return a > b;
    case 6: return a != b;
    default: return a >= b;
    }
}

static uint8_t d3_sop(int op, uint8_t v, uint8_t ref)
{
    switch (op) {
    case 1: return 0;
    case 2: return ref;
    case 3: return v == 255 ? 255 : v + 1;
    case 4: return v == 0 ? 0 : v - 1;
    case 5: return v + 1;
    case 6: return v - 1;
    case 7: return ~v;
    default: return v;
    }
}

static float d3_zread(HmlIgd *s, GtCtx *c, const D3Draw *w, uint64_t a)
{
    uint32_t v = 0;
    d3_rd(s, c, a, &v, w->zbpp);
    v = le32_to_cpu(v);
    if (w->zfmt == 1) {
        float f;
        memcpy(&f, &v, 4);
        return f;
    }
    return w->zfmt == 5 ? (v & 0xFFFF) / 65535.0f : (v & 0xFFFFFF) / 16777215.0f;
}

static void d3_zwrite(HmlIgd *s, GtCtx *c, const D3Draw *w, uint64_t a, float z)
{
    uint32_t v;
    if (w->zfmt == 1) {
        memcpy(&v, &z, 4);
    } else {
        float q = z < 0 ? 0 : z > 1 ? 1 : z;
        v = w->zfmt == 5 ? (uint32_t)lrintf(q * 65535.0f) : (uint32_t)lrintf(q * 16777215.0f);
    }
    v = cpu_to_le32(v);
    d3_wr(s, c, a, &v, w->zbpp);
}

/* test di profondità e di stencil (solo la faccia davanti); true = il punto passa */
static bool d3_ds(HmlIgd *s, GtCtx *c, D3Draw *w, int x, int y, float z)
{
    D3 *d = s->d3;
    bool zpass = true;
    uint64_t za = 0;
    float zold = 0;
    if (w->ztest || w->zwrite) {
        za = d3_texel(&w->zb, x, y, w->zbpp);
        if (w->ztest) {
            zold = d3_zread(s, c, w, za);
            zpass = d3_cmp(w->zfunc, z, zold);
        }
    }
    if (w->stest || w->swrite) {
        uint64_t sa = d3_wtile(&w->sb, x, y);
        uint8_t sv = 0;
        d3_rd(s, c, sa, &sv, 1);
        bool spass = !w->stest || d3_cmp(w->sfunc, (float)(w->sref & w->smask), (float)(sv & w->smask));
        int op = !spass ? w->sfail : !zpass ? w->szfail : w->spass;
        uint8_t nv = d3_sop(op, sv, w->sref);
        if (w->swrite && nv != sv) {
            nv = (sv & ~w->swmask) | (nv & w->swmask);
            d3_wr(s, c, sa, &nv, 1);
        }
        if (!spass) {
            d->s_fail++;
            return false;
        }
    }
    if (!zpass) {
        d->z_fail++;
        return false;
    }
    if (w->zwrite) {
        d3_zwrite(s, c, w, za, z);
    }
    return true;
}

static void d3_shade(HmlIgd *s, GtCtx *c, D3Draw *w, int x, int y, const float tc[2], const float col[4], float z)
{
    float src[4];
    if ((w->ztest || w->zwrite || w->stest || w->swrite) && !d3_ds(s, c, w, x, y, z)) {
        return;
    }
    if (w->norw) {
        return;
    }
    if (w->textured) {
        float u = tc[0], v = tc[1];
        if (w->radial) {                                  /* sfumature=on: gradiente radiale, distanza dal centro */
            u = sqrtf(tc[0] * tc[0] + tc[1] * tc[1]);
            u = u > 1 ? 1 : u;
            v = 0.5f;
        }
        if (!w->nonorm) {
            u *= (float)w->tex.w;
            v *= (float)w->tex.h;
        }
        int tx = d3_wrap((int)floorf(u), (int)w->tex.w, w->samp_mode[0]);
        int ty = d3_wrap((int)floorf(v), (int)w->tex.h, w->samp_mode[1]);
        uint8_t p[16];
        if (!d3_rd(s, c, d3_texel(&w->tex, tx, ty, w->tex_bpp), p, w->tex_bpp)) {
            return;
        }
        d3_unpack(w->tex.fmt, p, src);
        d3_swizzle(w->tex.chsel, src);
        if (w->yuv) {                                     /* yuv=on: BT.709, gamma video (16-235) */
            float u2 = w->nonorm ? u / w->tex.w * w->tex2.w : tc[0] * w->tex2.w;
            float v2 = w->nonorm ? v / w->tex.h * w->tex2.h : tc[1] * w->tex2.h;
            int cx = d3_wrap((int)floorf(u2), (int)w->tex2.w, 2), cy = d3_wrap((int)floorf(v2), (int)w->tex2.h, 2);
            float ch[4] = { 0.5f, 0.5f, 0, 1 };
            uint8_t q[16];
            if (d3_rd(s, c, d3_texel(&w->tex2, cx, cy, w->tex2_bpp), q, w->tex2_bpp)) {
                d3_unpack(w->tex2.fmt, q, ch);
            }
            float yy = (src[0] * 255.0f - 16.0f) / 219.0f, cb = (ch[0] * 255.0f - 128.0f) / 224.0f;
            float cr = (ch[1] * 255.0f - 128.0f) / 224.0f;
            src[0] = yy + 1.5748f * cr;
            src[1] = yy - 0.1873f * cb - 0.4681f * cr;
            src[2] = yy + 1.8556f * cb;
            src[3] = 1;
        }
        if (w->wr) {
            d3_mg(w->wr->mt_c, w->wr->mt_n, d3_rgba4(src));
        }
        if (w->mask1) {                                   /* maschere=on: il canale è la copertura del colore */
            float m = w->tex.fmt == 0x144 ? src[3] : src[0];
            const float *base = w->has_col ? col : w->konst;
            for (int k = 0; k < 4; k++) {
                src[k] = base[k] * m;
            }
        } else if (w->has_col) {
            for (int k = 0; k < 4; k++) {
                src[k] *= col[k];
            }
        }
    } else if (w->has_col) {
        memcpy(src, col, sizeof(src));
    } else {
        memcpy(src, w->konst, sizeof(src));
    }
    uint64_t a = d3_texel(&w->rt, x, y, w->rt_bpp);
    uint8_t p[16];
    float dst[4];
    if ((w->blend_e0 >> 31) || w->wmask) {
        if (!d3_rd(s, c, a, p, w->rt_bpp)) {
            return;
        }
        d3_unpack(w->rt.fmt, p, dst);
    } else {
        dst[0] = dst[1] = dst[2] = dst[3] = 0;
    }
    float old[4] = { dst[0], dst[1], dst[2], dst[3] };
    d3_blend(w->blend_e0, src, dst, w->blendk);
    if (w->wmask) {
        if (w->wmask & 8) { dst[3] = old[3]; }
        if (w->wmask & 4) { dst[0] = old[0]; }
        if (w->wmask & 2) { dst[1] = old[1]; }
        if (w->wmask & 1) { dst[2] = old[2]; }
    }
    if (d3_pack(w->rt.fmt, dst, p)) {
        d3_wr(s, c, a, p, w->rt_bpp);
        w->pixels++;
        if (w->wr) {
            uint16_t c4 = d3_rgba4(dst);
            d3_mg(w->wr->mg_c, w->wr->mg_n, c4);
            w->wr->px_all++;
            if (w->own && (uint32_t)x < w->own->w && (uint32_t)y < w->own->h) {
                w->own->px[(size_t)y * w->own->w + x] = w->wr->id << 12 | c4 >> 4;
                w->wr->px_screen++;
            }
        }
    }
}

static inline float d3_edge(const D3Vert *a, const D3Vert *b, float px, float py)
{
    return (b->x - a->x) * (py - a->y) - (b->y - a->y) * (px - a->x);
}

/* triangolo (rect = rettangolo di Gen: il riquadro dei tre vertici, attributi estesi dal triangolo) */
static void d3_tri(HmlIgd *s, GtCtx *c, D3Draw *w, const D3Vert *v0, const D3Vert *v1, const D3Vert *v2, bool rect)
{
    float area = d3_edge(v0, v1, v2->x, v2->y);
    if (fabsf(area) < 1e-6f || !isfinite(area)) {
        return;
    }
    float minx = MIN(v0->x, MIN(v1->x, v2->x)), maxx = MAX(v0->x, MAX(v1->x, v2->x));
    float miny = MIN(v0->y, MIN(v1->y, v2->y)), maxy = MAX(v0->y, MAX(v1->y, v2->y));
    int x0 = MAX(w->x0, (int)floorf(minx)), x1 = MIN(w->x1, (int)ceilf(maxx));
    int y0 = MAX(w->y0, (int)floorf(miny)), y1 = MIN(w->y1, (int)ceilf(maxy));
    for (int y = y0; y < y1; y++) {
        float py = y + 0.5f;
        for (int x = x0; x < x1; x++) {
            float px = x + 0.5f;
            if (rect && (px < minx || px >= maxx || py < miny || py >= maxy)) {
                continue;
            }
            float b0 = d3_edge(v1, v2, px, py) / area, b1 = d3_edge(v2, v0, px, py) / area;
            float b2 = 1.0f - b0 - b1;
            if (!rect && (b0 < 0 || b1 < 0 || b2 < 0)) {
                continue;
            }
            float tc[2], col[4];
            for (int k = 0; k < 2; k++) {
                tc[k] = b0 * v0->tc[k] + b1 * v1->tc[k] + b2 * v2->tc[k];
            }
            for (int k = 0; k < 4; k++) {
                col[k] = b0 * v0->col[k] + b1 * v1->col[k] + b2 * v2->col[k];
            }
            d3_shade(s, c, w, x, y, tc, col, b0 * v0->z + b1 * v1->z + b2 * v2->z);
        }
    }
}

static const char *d3_topo_name(uint32_t t)
{
    static const char *const n[] = { "?", "POINTLIST", "LINELIST", "LINESTRIP", "TRILIST", "TRISTRIP", "TRIFAN",
                                     "QUADLIST", "QUADSTRIP", "LINELIST_ADJ", "LINESTRIP_ADJ", "TRILIST_ADJ",
                                     "TRISTRIP_ADJ", "TRISTRIP_REV", "POLYGON", "RECTLIST" };
    return t < ARRAY_SIZE(n) ? n[t] : "altro";
}

/* costanti (push constant) del buffer 0 di 3DSTATE_CONSTANT_*: prima come indirizzo assoluto, poi relativo allo stato
 * dinamico */
static int d3_consts(HmlIgd *s, GtCtx *c, D3State *st, const uint32_t *cst, float *out, int max)
{
    for (int b = 0; b < 4; b++) {
        uint32_t rl = b == 0 ? cst[1] & 0xFFFF : b == 1 ? cst[1] >> 16 : b == 2 ? cst[2] & 0xFFFF : cst[2] >> 16;
        uint64_t p = ((uint64_t)cst[4 + 2 * b] << 32 | cst[3 + 2 * b]) & ~0x1Full;
        if (!rl) {
            continue;
        }
        int n = MIN(max, (int)rl * 8);
        if (p && d3_rd(s, c, p, out, n * 4)) {
            return n;
        }
        if (d3_rd(s, c, st->sba_dynamic + p, out, n * 4)) {
            return n;
        }
        return 0;
    }
    return 0;
}

static void d3_say_draw(HmlIgd *s, D3 *d, D3State *st, D3Kernel *vk, D3Kernel *pk, const D3Surf *rt,
                        const D3Surf *tex, uint32_t topo, uint32_t count, uint32_t inst, float (*vf)[D3_MAX_VE][4],
                        int nv, const char *esito)
{
    GString *g = g_string_new(NULL);
    for (int i = 0; i < st->nve && i < 6; i++) {
        uint32_t e0 = st->ve[i][0], e1 = st->ve[i][1];
        g_string_append_printf(g, " [%d: vb%u fmt %#x off %u ctl %x%s]", i, e0 >> 26, (e0 >> 16) & 0x1FF, e0 & 0xFFF,
                               (e1 >> 16) & 0x7777, (e0 >> 25) & 1 ? "" : " non valido");
    }
    SAY("d3d: disegno n.%" PRIu64 " (%s): %s %u vertici x %u, VS %d PS %d; elementi %d:%s", d->prims, esito,
        d3_topo_name(topo), count, inst, vk ? vk->id : -1, pk ? pk->id : -1, st->nve, g->str);
    g_string_truncate(g, 0);
    for (int v = 0; v < nv && v < 4; v++) {
        g_string_append_printf(g, " v%d:", v);
        for (int e = 0; e < st->nve && e < 3; e++) {
            g_string_append_printf(g, " (%.4g %.4g %.4g %.4g)", vf[v][e][0], vf[v][e][1], vf[v][e][2], vf[v][e][3]);
        }
    }
    SAY("d3d:   vertici:%s", g->str);
    SAY("d3d:   render target: tipo %u formato %#x %ux%u passo %u tiling %u base %#" PRIx64 "; texture: tipo %u "
        "formato %#x %ux%u passo %u tiling %u base %#" PRIx64, rt->type, rt->fmt, rt->w, rt->h, rt->pitch, rt->tile,
        rt->base, tex->type, tex->fmt, tex->w, tex->h, tex->pitch, tex->tile, tex->base);
    float cv[8] = { 0 }, cp[8] = { 0 };
    GtCtx *c = s->d3->cur;
    int nvc = d3_consts(s, c, st, st->const_vs, cv, 8), npc = d3_consts(s, c, st, st->const_ps, cp, 8);
    g_string_truncate(g, 0);
    for (int i = 0; i < 4 && st->bt_vs; i++) {
        D3Surf b;
        d3_surface(s, c, st, st->bt_vs, i, &b);
        g_string_append_printf(g, " [%d: tipo %u fmt %#x %ux%ux%u base %#" PRIx64 "]", i, b.type, b.fmt, b.w, b.h,
                               (b.raw[3] >> 21) + 1, b.base);
    }
    SAY("d3d:   VS: binding table %#x:%s; costanti VS (%d): %.4g %.4g %.4g %.4g %.4g %.4g %.4g %.4g; costanti PS (%d): "
        "%.4g %.4g %.4g %.4g %.4g %.4g %.4g %.4g; aux del render target %08x", st->bt_vs, g->len ? g->str : " nessuna",
        nvc, cv[0], cv[1], cv[2], cv[3], cv[4], cv[5], cv[6], cv[7], npc, cp[0], cp[1], cp[2], cp[3], cp[4], cp[5],
        cp[6], cp[7], rt->raw[6]);
    SAY("d3d:   stato: drawrect %08x %08x %08x, raster %08x, sbe %08x %08x, ps %08x %08x %08x, ps_extra %08x, blend %s "
        "%#x, costanti VS %u/%u PS %u/%u, bt_ps %#x samp_ps %#x, base superfici %#" PRIx64 " dinamica %#" PRIx64
        " istruzioni %#" PRIx64 "%s", st->drect[0], st->drect[1], st->drect[2], st->raster[1], st->sbe[1], st->sbe[2],
        st->ps[3], st->ps[6], st->ps[7], st->ps_extra[1], st->blend_set ? "si" : "no", st->blend_ptr,
        st->const_vs[1] & 0xFFFF, st->const_vs[1] >> 16, st->const_ps[1] & 0xFFFF, st->const_ps[1] >> 16, st->bt_ps,
        st->samp_ps, st->sba_surface, st->sba_dynamic, st->sba_instruction, st->bt_pool ? " (pool delle binding table)" : "");
    g_string_free(g, true);
}

#ifdef HML_EU
/* eu=on (hml-igd-eu.h): esegue VS e PS veri; se non sa farlo il disegno continua qui sotto */
static bool eu_draw(HmlIgd *s, GtCtx *c, D3State *st, const uint32_t *cmd, uint32_t len, D3Kernel *vk, D3Kernel *pk,
                    D3Surf *rt);
static void eu_cmd(HmlIgd *s, GtCtx *c, D3State *st, const uint32_t *cmd, uint32_t n);
#endif
/* profondita=on: riempie un rettangolo di una superficie (Y o W) con un valore; tutta la superficie = memoria di fila */
static void d3_fill(HmlIgd *s, GtCtx *c, const D3Surf *f, int bpp, bool wtile, int x0, int y0, int x1, int y1,
                    uint32_t val)
{
    uint8_t pat[4096];
    for (int k = 0; k < 4096; k += bpp) {
        uint32_t v = cpu_to_le32(val);
        memcpy(pat + k, &v, bpp);
    }
    int th = wtile ? 64 : 32;
    if (x0 <= 0 && y0 <= 0 && (uint32_t)x1 >= f->w && (uint32_t)y1 >= f->h) {
        uint64_t n = (uint64_t)f->pitch * ((f->h + th - 1) / th * th);
        for (uint64_t o = 0; o < n; o += 4096) {
            d3_wr(s, c, f->base + o, pat, (int)MIN(4096, n - o));
        }
        return;
    }
    for (int y = MAX(y0, 0); y < y1 && (uint32_t)y < f->h; y++) {
        for (int x = MAX(x0, 0); x < x1 && (uint32_t)x < f->w; x++) {
            d3_wr(s, c, wtile ? d3_wtile(f, x, y) : d3_texel(f, x, y, bpp), pat, bpp);
        }
    }
}

/* copia-immagini=on: copia un rettangolo fra due superfici uguali (stesso formato, tiling e passo) */
static uint64_t d3_copy(HmlIgd *s, GtCtx *c, const D3Surf *dst, const D3Surf *src, int bpp, int x0, int y0, int x1, int y1)
{
    uint8_t buf[4096];
    int th = dst->tile == 2 ? 8 : dst->tile == 3 ? 32 : 1;
    if (x0 <= 0 && y0 <= 0 && (uint32_t)x1 >= dst->w && (uint32_t)y1 >= dst->h) {
        uint64_t n = (uint64_t)dst->pitch * ((dst->h + th - 1) / th * th);
        for (uint64_t o = 0; o < n; o += 4096) {
            int l = (int)MIN(4096, n - o);
            d3_rd(s, c, src->base + o, buf, l);
            d3_wr(s, c, dst->base + o, buf, l);
        }
        return (uint64_t)dst->w * dst->h;
    }
    uint64_t px = 0;
    for (int y = MAX(y0, 0); y < y1 && (uint32_t)y < dst->h; y++) {
        for (int x = MAX(x0, 0); x < x1 && (uint32_t)x < dst->w; x++) {
            d3_rd(s, c, d3_texel(src, x, y, bpp), buf, bpp);
            d3_wr(s, c, d3_texel(dst, x, y, bpp), buf, bpp);
            px++;
        }
    }
    return px;
}

/* il render target è l'immagine dello schermo? (stessa pagina fisica del piano 1 della pipe A) */
static bool d3_on_screen(HmlIgd *s, D3 *d, GtCtx *c, uint64_t base, uint64_t *ppa)
{
    uint64_t pa_rt = 0, pa_scr = 0, pa_live = 0;
    bool ok = gt_xlate(s, c, false, base, &pa_rt);
    *ppa = ok ? pa_rt : 0;
    if (!ok) {
        return false;
    }
    bool on = ggtt_phys(s, R(s, PLANE_SURF(0)) & ~0xFFFu, &pa_scr) && pa_rt == pa_scr;
    on |= ggtt_phys(s, R(s, PLANE_SURFLIVE(0)) & ~0xFFFu, &pa_live) && pa_rt == pa_live;
    for (int i = 0; i < 8 && pa_rt; i++) {
        on |= d->scan_pa[i] == pa_rt;
    }
    return on;
}

#ifdef HML_EU
/* --- eu-sorgente (F19b, spento di base): per i PS scelti, che cosa leggono e dove scrivono ---------------------
 * Per ogni disegno di quei PS: le texture campionate (indirizzo, fisico, formato, passo, tiling, alcune DW della
 * superficie) e il loro contenuto su 32x18 punti del livello 0 (byte grezzi: quanti a zero, medie, minimo, massimo,
 * impronta), chi le ha scritte per ultimo (3D o blitter, con attribuzione=on; «nessuno» = il processore o un motore che
 * il simulatore non esegue), e il render target dopo il disegno (fisico, schermo sì/no, immagine dell'attribuzione,
 * contenuto sugli stessi punti). Righe «eu sorgente»: i primi 3 disegni, poi solo quando cambia un indirizzo o un
 * contenuto (al massimo D3_SORG_LINES), e un riepilogo per PS a ogni riepilogo d3d. Solo numeri. */
static D3Sorg *d3_sorg_find(HmlIgd *s, D3 *d, uint64_t hash)
{
    if (!s->eu_sorg || !*s->eu_sorg) {
        return NULL;
    }
    if (!d->sorg_parsed) {
        d->sorg_parsed = true;
        d->sorg = g_new0(D3Sorg, D3_SORG_MAX);
        const char *q = s->eu_sorg;
        while (*q && d->nsorg < D3_SORG_MAX) {
            char *end;
            uint64_t h = g_ascii_strtoull(q, &end, 16);
            if (end == q) {
                break;
            }
            d->sorg[d->nsorg++].hash = h;
            q = *end ? end + 1 : end;
        }
    }
    for (int i = 0; i < d->nsorg; i++) {
        if (d->sorg[i].hash == hash) {
            return &d->sorg[i];
        }
    }
    return NULL;
}

static uint32_t d3_sorg_secs(D3 *d)
{
    return d3_now_secs(d);
}

typedef struct D3SorgStat {
    uint32_t n, zero, imp, nch, mn[4], mx[4];
    uint64_t sum[4];
} D3SorgStat;

/* contenuto di una superficie su 32x18 punti (livello 0, fetta 0): byte grezzi, senza interpretare il formato */
static void d3_sorg_scan(HmlIgd *s, GtCtx *c, const D3Surf *f, D3SorgStat *o)
{
    memset(o, 0, sizeof(*o));
    int bpp = d3_bpp(f->fmt);
    if (bpp <= 0 || bpp > 16 || !f->base || !f->w || !f->h) {
        return;
    }
    o->nch = MIN(bpp, 4);
    for (int k = 0; k < 4; k++) {
        o->mn[k] = 255;
    }
    uint32_t h = 2166136261u;
    for (int j = 0; j < 18; j++) {
        for (int i = 0; i < 32; i++) {
            uint32_t x = (uint32_t)((uint64_t)f->w * (2 * i + 1) / 64), y = (uint32_t)((uint64_t)f->h * (2 * j + 1) / 36);
            uint8_t b[16];
            if (!d3_rd(s, c, d3_texel(f, x, y, bpp), b, bpp)) {
                continue;
            }
            o->n++;
            bool z = true;
            for (int k = 0; k < bpp; k++) {
                z &= b[k] == 0;
                h = (h ^ b[k]) * 16777619u;
            }
            o->zero += z;
            for (uint32_t k = 0; k < o->nch; k++) {
                o->sum[k] += b[k];
                o->mn[k] = MIN(o->mn[k], b[k]);
                o->mx[k] = MAX(o->mx[k], b[k]);
            }
        }
    }
    o->imp = h;
}

static void d3_sorg_fmtstat(const D3SorgStat *o, char *buf, size_t n)
{
    if (!o->n) {
        snprintf(buf, n, "punti letti 0");
        return;
    }
    char m[64] = "", lo[64] = "", hi[64] = "";
    for (uint32_t k = 0; k < o->nch; k++) {
        size_t a = strlen(m), b = strlen(lo), c = strlen(hi);
        snprintf(m + a, sizeof(m) - a, "%s%u", k ? " " : "", (unsigned)(o->sum[k] / o->n));
        snprintf(lo + b, sizeof(lo) - b, "%s%u", k ? " " : "", o->mn[k]);
        snprintf(hi + c, sizeof(hi) - c, "%s%u", k ? " " : "", o->mx[k]);
    }
    snprintf(buf, n, "punti letti %u, tutti i byte a zero %u%%, media dei byte %s, minimo %s, massimo %s, impronta %08x",
             o->n, o->zero * 100 / o->n, m, lo, hi, o->imp);
}

static void d3_sorg_src(HmlIgd *s, D3 *d, uint64_t pa, char *buf, size_t n)
{
    D3Src *r = pa ? d3_src(d, pa & ~0xFFFull, false) : NULL;
    if (!s->d3attr) {
        snprintf(buf, n, "? (serve attribuzione=on)");
    } else if (!r) {
        snprintf(buf, n, "nessuno (né 3D né blitter: il processore o un motore non simulato)");
    } else {
        snprintf(buf, n, "ultimo %s%u a %us, disegni 3D %u, pulizie %u, blit %u", r->last_id == 0xFFFF ? "blitter" : "scrittore n.",
                 r->last_id == 0xFFFF ? 0 : r->last_id, r->secs, r->n3d, r->nclear, r->nblit);
    }
}

/* dopo un disegno di un PS scelto (done = eseguito dagli shader veri) */
static void d3_sorg_draw(HmlIgd *s, GtCtx *c, D3State *st, D3 *d, D3Sorg *g, D3Kernel *pk, const D3Surf *rt, bool done,
                         uint64_t px)
{
    uint32_t secs = d3_sorg_secs(d);
    g->draws++;
    g->draws_eu += done;
    g->px += px;
    g->last_secs = secs;
    uint64_t pa_rt = 0;
    bool on = rt->base && d3_on_screen(s, d, c, rt->base, &pa_rt);
    g->draws_screen += on;
    g->px_screen += on ? px : 0;
    bool say = g->draws <= 3;
    float bw = d->sorg_bb[2] - d->sorg_bb[0], bh = d->sorg_bb[3] - d->sorg_bb[1];
    if (d->sorg_nv && bw * bh >= 0.25f * (float)rt->w * (float)rt->h && rt->w >= 1280 && g->big < 20) {
        g->big++;                                         /* disegno grande (un quarto dell'immagine o più): sempre */
        say = true;
    }
    if (pa_rt != g->rt_pa) {
        if (g->rt_pa) {
            g->rt_changes++;
        }
        g->rt_pa = pa_rt;
        bool seen = false;
        for (uint32_t i = 0; i < MIN(g->nrt, 8u); i++) {
            seen |= g->rt_pas[i] == pa_rt;
        }
        if (!seen) {
            if (g->nrt < 8) {
                g->rt_pas[g->nrt] = pa_rt;
            }
            g->nrt++;
            say = true;
        }
    }
    D3Surf tx[4];
    D3SorgStat ts[4];
    uint64_t tpa[4] = { 0 };
    int nt = MIN(pk->nsample, 4);
    for (int k = 0; k < nt; k++) {
        if (!d3_surface(s, c, st, st->bt_ps, pk->tex_bti[k], &tx[k]) || !tx[k].base) {
            memset(&ts[k], 0, sizeof(ts[k]));
            continue;
        }
        gt_xlate(s, c, false, tx[k].base, &tpa[k]);
        d3_sorg_scan(s, c, &tx[k], &ts[k]);
        if (ts[k].n && ts[k].zero == ts[k].n) {
            g->zero_draws[k]++;
        }
        if (tpa[k] != g->tex_pa[k]) {
            g->tex_pa[k] = tpa[k];
            say = true;
        }
        if (ts[k].imp != g->imp[k]) {
            if (g->imp[k]) {
                g->changes[k]++;
                g->chg_secs[k] = secs;
            }
            g->imp[k] = ts[k].imp;
            say = true;
        }
    }
    if (!say || g->lines >= D3_SORG_LINES) {
        return;
    }
    g->lines++;
    int own = -1;
    for (int i = 0; i < D3_MAXOWN && pa_rt; i++) {
        if (d->own[i].px && d->own[i].pa == pa_rt && d->own[i].w == rt->w && d->own[i].h == rt->h) {
            own = i;
        }
    }
    D3SorgStat rs;
    char b1[256], b2[160];
    d3_sorg_scan(s, c, rt, &rs);
    d3_sorg_fmtstat(&rs, b1, sizeof(b1));
    SAY("eu sorgente %016" PRIx64 " n.%" PRIu64 " %us: %s; RT base %#" PRIx64 " (fisico %#" PRIx64 ") formato %#x %ux%u passo %u "
        "tiling %u, %s, immagine %d, punti scritti %" PRIu64 "; vertici %u, riquadro %.0f,%.0f-%.0f,%.0f, taglio %d,%d-%d,%d, "
        "triangoli scartati (w<0) %u; RT dopo il disegno: %s", g->hash, g->draws, secs,
        done ? "shader veri" : "tornato a disegno-3d", rt->base, pa_rt, rt->fmt, rt->w, rt->h, rt->pitch, rt->tile,
        on ? "schermo" : "non sullo schermo", own, px, d->sorg_nv, d->sorg_bb[0], d->sorg_bb[1], d->sorg_bb[2],
        d->sorg_bb[3], d->sorg_tag[0], d->sorg_tag[1], d->sorg_tag[2], d->sorg_tag[3], d->sorg_cull, b1);
    for (int k = 0; k < nt; k++) {
        d3_sorg_fmtstat(&ts[k], b1, sizeof(b1));
        d3_sorg_src(s, d, tpa[k], b2, sizeof(b2));
        SAY("eu sorgente %016" PRIx64 " n.%" PRIu64 " tex[%d] bti %u: base %#" PRIx64 " (fisico %#" PRIx64 ") formato %#x %ux%u "
            "passo %u tiling %u, dw1 %08x dw5 %08x dw6 %08x dw10 %08x dw11 %08x; %s; cambiata %u volte (l'ultima a %us); "
            "scritta da: %s", g->hash, g->draws, k, pk->tex_bti[k], tx[k].base, tpa[k], tx[k].fmt, tx[k].w, tx[k].h,
            tx[k].pitch, tx[k].tile, tx[k].raw[1], tx[k].raw[5], tx[k].raw[6], tx[k].raw[10], tx[k].raw[11], b1,
            g->changes[k], g->chg_secs[k], b2);
    }
}

static void d3_sorg_report(D3 *d, uint32_t secs)
{
    for (int i = 0; i < d->nsorg; i++) {
        D3Sorg *g = &d->sorg[i];
        SAY("eu sorgente %016" PRIx64 " %us: disegni %" PRIu64 " (shader veri %" PRIu64 ", sullo schermo %" PRIu64 "), punti %"
            PRIu64 " (sullo schermo %" PRIu64 "), render target diversi %u (cambi %u, ultimo fisico %#" PRIx64 "); texture "
            "cambiate %u %u %u %u volte (ultime a %us %us %us %us), disegni con la texture tutta a zero %u %u %u %u; "
            "ultimo disegno a %us", g->hash, secs, g->draws, g->draws_eu, g->draws_screen, g->px, g->px_screen, g->nrt,
            g->rt_changes, g->rt_pa, g->changes[0], g->changes[1], g->changes[2], g->changes[3], g->chg_secs[0],
            g->chg_secs[1], g->chg_secs[2], g->chg_secs[3], g->zero_draws[0], g->zero_draws[1], g->zero_draws[2],
            g->zero_draws[3], g->last_secs);
    }
}
#endif

static void d3_primitive(HmlIgd *s, GtCtx *c, D3State *st, const uint32_t *cmd, uint32_t len)
{
    D3 *d = d3_get(s);
    int64_t t0 = get_clock();
    d->prims++;
    d->cur = c;
    if (t0 - d->win_start > 1000000000) {
        d->win_start = t0;
        d->win_ns = 0;
    }
#ifdef HML_EU
    bool limit = !(s->eu && s->eu_tempo >= 100);           /* eu-tempo=100 (F18): nessuna protezione */
#else
    bool limit = true;
#endif
    if (limit && d->win_ns > 950000000) {                 /* oltre il 95% di un secondo: si salta (protezione) */
        d->skip_budget++;
        return;
    }
    if (st->pipeline != 0) {
        d->skip_media++;
        return;
    }
    if (len < 7) {
        return;
    }
    uint32_t topo = st->topo ? st->topo : cmd[1] & 0x3F;
    bool random = cmd[1] & (1u << 8);
    uint32_t count = cmd[2], start = cmd[3], inst = cmd[4];
    int32_t basev = (int32_t)cmd[6];
    if (cmd[0] & (1u << 10)) {                            /* parametri indiretti: non ancora */
        d->skip_topo++;
        return;
    }
    /* kernel */
    D3Kernel *vk = NULL, *pk = NULL;
    if (st->vs[7] & 1) {
        uint64_t ksp = ((uint64_t)st->vs[2] << 32 | st->vs[1]) & ~0x3Full;
        vk = d3_kernel(s, c, st->sba_instruction + ksp, 0);
    }
    uint64_t ksp0 = ((uint64_t)st->ps[2] << 32 | st->ps[1]) & ~0x3Full;
    if (st->ps[6] & 7) {
        pk = d3_kernel(s, c, st->sba_instruction + ksp0, 1);
    }
    for (int i = 0; i < 2; i++) {
        D3Kernel *k = i ? pk : vk;
        if (!k) {
            continue;
        }
        k->draws++;
        D3KStat *ks = g_hash_table_lookup(d->khash, &k->hash);
        if (!ks && g_hash_table_size(d->khash) < 4096) {
            ks = g_new0(D3KStat, 1);
            ks->hash = k->hash;
            ks->size = k->size;
            ks->stage = k->stage;
            ks->rt_bti = k->rt_bti;
            ks->nsample = k->nsample;
            ks->dp_bti = k->dp_bti;
            g_hash_table_insert(d->khash, &ks->hash, ks);
        }
        if (ks) {
            ks->draws++;
        }
    }
    /* render target */
    D3Surf rt = { 0 }, tex = { 0 };
    uint64_t pa_rt = 0;
    bool on = false, on_done = false;
    D3Draw w = { 0 };
    int rt_bti = pk && pk->rt_bti >= 0 ? pk->rt_bti : 0;
#ifdef HML_EU
    if (s->eu && pk && !((st->ps[6] >> 6) & 3) && !((st->ps[6] >> 8) & 1)) {
        D3Surf ert;
        if (d3_surface(s, c, st, st->bt_ps, rt_bti, &ert) && ert.base) {
            /* attribuzione=on (F14): anche i punti scritti dagli shader veri hanno uno scrittore (tipo 6) */
            uint64_t epa = 0;
            bool eon = false;
            d->eu_wr = NULL;
            d->eu_own = NULL;
            d->eu_px = 0;
            if (s->d3attr) {
                eon = d3_on_screen(s, d, c, ert.base, &epa);
                d->eu_wr = d3_writer(d, pk->hash, 6, NULL, ert.fmt);
                if (d->eu_wr) {
                    D3Writer *wr = d->eu_wr;
                    wr->psize = pk->size;
                    wr->rtread = pk->n_rtread;
                    wr->nsample = pk->nsample;
                    wr->samp_type = pk->samp_type[0];
                    wr->rt_fmt = ert.fmt; wr->rt_w = ert.w; wr->rt_h = ert.h;
                    if (!wr->draws) {
                        for (int k = 0; k < MIN(pk->nsample, 4); k++) {
                            D3Surf t2;
                            if (d3_surface(s, c, st, st->bt_ps, pk->tex_bti[k], &t2)) {
                                wr->tx_fmt[k] = t2.fmt; wr->tx_w[k] = t2.w; wr->tx_h[k] = t2.h;
                            }
                        }
                    }
                    if (epa && (eon || (ert.w >= 1280 && ert.h >= 720))) {
                        d->eu_own = d3_own(d, epa, &ert);
                        if (d->eu_own && eon) {
                            d->eu_own->screen = true;
                        }
                    }
                    d->eu_base = ert.base;
                }
            }
            d->sorg_nv = 0;
            d->sorg_cull = 0;
            memset(d->sorg_tag, 0, sizeof(d->sorg_tag));
            bool done = eu_draw(s, c, st, cmd, len, vk, pk, &ert);
            D3Sorg *sg = d3_sorg_find(s, d, pk->hash);
            if (sg) {                                     /* eu-sorgente (F19b) */
                d3_sorg_draw(s, c, st, d, sg, pk, &ert, done, d->eu_px);
            }
            if (done) {
                rt = ert;
                w.wr = d->eu_wr;
                w.own = d->eu_own;
                w.pixels = d->eu_px;
                pa_rt = epa;
                on = eon;
                on_done = s->d3attr;
            }
            d->eu_wr = NULL;
            d->eu_own = NULL;
            if (done) {
                goto out;
            }
        }
    }
#endif
    if (!pk || !d3_surface(s, c, st, st->bt_ps, rt_bti, &rt) || !rt.ok) {
        d->skip_nort++;
        goto out;
    }
    on = d3_on_screen(s, d, c, rt.base, &pa_rt);
    on_done = true;
    bool fast_clear = (st->ps[6] >> 8) & 1;              /* 3DSTATE_PS: render target fast clear */
    if ((st->ps[6] >> 6) & 3) {                           /* risoluzione della compressione: qui non c'è niente da fare */
        d->skip_resolve++;
        goto out;
    }
    w.rt = rt;
    w.rt_bpp = d3_bpp(rt.fmt);
    if (s->d3attr && (on || (rt.w >= 1280 && rt.h >= 720))) {   /* lo schermo e le immagini grandi (composizione) */
        w.own = d3_own(d, pa_rt, &rt);
        if (w.own && on) {
            w.own->screen = true;
        }
    }
    w.textured = pk->nsample > 0 && !fast_clear;
    if (w.textured) {
        if (!d3_surface(s, c, st, st->bt_ps, pk->tex_bti[0], &tex) || !tex.ok) {
            d->skip_fmt++;
            w.textured = false;
            goto out;
        }
        if (s->d3yuv && pk->nsample >= 2 && (tex.fmt == 0x140 || tex.fmt == 0x10A)) {
            D3Surf t2;
            if (d3_surface(s, c, st, st->bt_ps, pk->tex_bti[1], &t2) && t2.ok && (t2.fmt == 0x106 || t2.fmt == 0x0CC)) {
                w.yuv = true;
                w.tex2 = t2;
                w.tex2_bpp = d3_bpp(t2.fmt);
                d->n_yuv++;
            }
        }
        int tk = 0;
        if (s->d3texc && pk->nsample >= 2 && !w.yuv) {              /* texture-colore=on: la prima texture a 4 canali, non Nx1 */
            for (int k = 0; k < MIN(pk->nsample, 4); k++) {
                D3Surf t2;
                if (!d3_surface(s, c, st, st->bt_ps, pk->tex_bti[k], &t2) || !t2.ok) {
                    continue;
                }
                uint32_t f = t2.fmt;
                bool four = f == 0x0C0 || f == 0x0C1 || f == 0x0C7 || f == 0x0C8 || f == 0x0E9 || f == 0x0EA || f == 0x0EB ||
                            f == 0x0EC || f == 0x084 || f == 0x080 || f == 0x000 || f == 0x0D1 || f == 0x0D2 || f == 0x0C2 ||
                            f == 0x0C3;
                if (four && t2.h > 1) {
                    if (k) {
                        tex = t2;
                        d->n_texc++;
                    }
                    tk = k;
                    break;
                }
            }
        }
        w.tex = tex;
        w.tex_bpp = d3_bpp(tex.fmt);
        uint32_t ss[4];
        if (d3_rd(s, c, st->sba_dynamic + (st->samp_ps & ~0x1Fu) + 16u * pk->samp_idx[tk], ss, 16)) {
            uint32_t dw3 = le32_to_cpu(ss[3]);
            w.samp_mode[0] = (dw3 >> 6) & 7;
            w.samp_mode[1] = (dw3 >> 3) & 7;
            w.nonorm = (dw3 >> 10) & 1;
        }
        if (pk->samp_type[tk & 3] == 7) {                 /* ld: coordinate intere */
            w.nonorm = true;
        }
    }
    /* blend */
    w.blend_e0 = 0;
    if (st->blend_set && st->blend_ptr) {
        uint32_t e0 = d3_rd32(s, c, st->sba_dynamic + st->blend_ptr + 4 + 8u * MIN(rt_bti, 7));
        w.blend_e0 = e0;
        w.wmask = e0 & 0xF;
    }
    if (s->d3rtr && pk->n_rtread && !(w.blend_e0 >> 31)) {   /* lettura-rt=on: il PS mescola da sé: «sopra» premoltiplicato */
        w.blend_e0 = 1u << 31 | 0x01u << 26 | 0x13u << 21 | 0x01u << 13 | 0x13u << 8 | (w.blend_e0 & 0xF);
        d->n_rtr++;
    }
    if (st->cc_ptr) {
        uint32_t cc[6];
        if (d3_rd(s, c, st->sba_dynamic + st->cc_ptr, cc, sizeof(cc))) {
            for (int k = 0; k < 4; k++) {
                uint32_t v = le32_to_cpu(cc[2 + k]);
                memcpy(&w.blendk[k], &v, 4);
            }
        }
    }
    /* rettangolo di taglio: render target, drawing rectangle, scissor se acceso */
    w.x0 = 0; w.y0 = 0; w.x1 = rt.w; w.y1 = rt.h;
    if (st->drect[0] || st->drect[1]) {                   /* DW1 = minimo, DW2 = massimo (inclusi), DW3 = origine */
        w.x0 = MAX(w.x0, (int)(st->drect[0] & 0xFFFF));
        w.y0 = MAX(w.y0, (int)(st->drect[0] >> 16));
        w.x1 = MIN(w.x1, (int)(st->drect[1] & 0xFFFF) + 1);
        w.y1 = MIN(w.y1, (int)(st->drect[1] >> 16) + 1);
    }
    bool scissor = st->raster[1] & 2;
    int sx0 = 0, sy0 = 0, sx1 = rt.w, sy1 = rt.h;
    if (st->scissor_ptr) {
        uint32_t sc[2];
        if (d3_rd(s, c, st->sba_dynamic + st->scissor_ptr, sc, 8)) {
            sx0 = le32_to_cpu(sc[0]) & 0xFFFF; sy0 = le32_to_cpu(sc[0]) >> 16;
            sx1 = (le32_to_cpu(sc[1]) & 0xFFFF) + 1; sy1 = (le32_to_cpu(sc[1]) >> 16) + 1;
        }
    }
    if (scissor) {
        w.x0 = MAX(w.x0, sx0); w.y0 = MAX(w.y0, sy0); w.x1 = MIN(w.x1, sx1); w.y1 = MIN(w.y1, sy1);
    }
    if (fast_clear) {                                     /* Gen9: colore di pulizia a un bit per canale (DW7) */
        float cl[4] = { (rt.raw[7] >> 31) & 1, (rt.raw[7] >> 30) & 1, (rt.raw[7] >> 29) & 1, (rt.raw[7] >> 28) & 1 };
        if (s->d3clr9) {                                  /* pulizia-gen9=on: Skylake ha il colore intero nelle DW12-15 */
            for (int k = 0; k < 4; k++) {
                memcpy(&cl[k], &rt.raw[12 + k], 4);
                cl[k] = isfinite(cl[k]) ? cl[k] : 0;
            }
        }
        if (s->d3attr && d->clears_said < 12) {
            d->clears_said++;
            SAY("a3d: pulizia veloce n.%u: render target %#" PRIx64 " formato %#x %ux%u tiling %u%s, aux %08x, dw7 %08x, "
                "dw10-15 %08x %08x %08x %08x %08x %08x, colore usato %.4g %.4g %.4g %.4g, taglio %d,%d-%d,%d",
                d->clears_said, rt.base, rt.fmt, rt.w, rt.h, rt.tile, on ? " (schermo)" : "", rt.raw[6], rt.raw[7],
                rt.raw[10], rt.raw[11], rt.raw[12], rt.raw[13], rt.raw[14], rt.raw[15], cl[0], cl[1], cl[2], cl[3], w.x0,
                w.y0, w.x1, w.y1);
        }
        memcpy(w.konst, cl, sizeof(cl));
        w.blend_e0 = 0;
        w.wmask = 0;
        if (s->d3attr && (w.wr = d3_writer(d, pk->hash, 3, NULL, rt.fmt))) {
            w.wr->rt_fmt = rt.fmt; w.wr->rt_w = rt.w; w.wr->rt_h = rt.h; w.wr->psize = pk->size;
            memcpy(w.wr->konst, cl, sizeof(cl));
        }
        for (int y = w.y0; y < w.y1; y++) {
            for (int x = w.x0; x < w.x1; x++) {
                d3_shade(s, c, &w, x, y, cl, cl, 0);
            }
        }
        d->drawn_clear++;
        d->pixels += w.pixels;
        goto out;
    }
    /* F12: profondità, stencil e RT scrivibile (contati sempre; usati con profondita=on) */
    {
        uint32_t wd1 = st->wmds[1];
        bool zbuf = st->dbuf[0] && ((st->dbuf[1] >> 29) & 7) != 7 && (st->dbuf[2] || st->dbuf[3]);
        bool sbuf = st->sbuf[0] && (st->sbuf[1] >> 31) && (st->sbuf[2] || st->sbuf[3]);
        bool zt = zbuf && (wd1 & 2), stt = sbuf && (wd1 & 8);
        bool norw = st->ps_blend[0] && !(st->ps_blend[1] & (1u << 30));
        d->n_ztest += zt;
        d->n_stest += stt;
        d->n_norw += norw;
        d->n_zbuf += zbuf;
        d->n_sbuf += sbuf;
        if (s->d3attr && (zt || stt || norw || (wd1 & 0xF)) && d->ds_said < 16) {
            d->ds_said++;
            SAY("a3d: profondità/stencil n.%u (disegno %" PRIu64 ", PS %016" PRIx64 "%s): wm_depth_stencil %08x %08x %08x, "
                "depth buffer %08x base %#" PRIx64 " %08x, stencil buffer %08x base %#" PRIx64 ", clear params %08x %08x, "
                "ps_blend %08x", d->ds_said, d->prims, pk->hash, on ? ", schermo" : "", st->wmds[1], st->wmds[2], st->wmds[3],
                st->dbuf[1], (uint64_t)(((uint64_t)st->dbuf[3] << 32 | st->dbuf[2]) & 0xFFFFFFFFFFFFull), st->dbuf[4],
                st->sbuf[1], (uint64_t)(((uint64_t)st->sbuf[3] << 32 | st->sbuf[2]) & 0xFFFFFFFFFFFFull), st->clrp[1],
                st->clrp[2], st->ps_blend[1]);
        }
        if (s->d3ds) {
            w.norw = norw;
            if (zbuf) {
                w.zfmt = (st->dbuf[1] >> 18) & 7;
                w.zbpp = w.zfmt == 5 ? 2 : 4;
                w.zb.base = ((uint64_t)st->dbuf[3] << 32 | st->dbuf[2]) & 0xFFFFFFFFFFFFull;
                w.zb.pitch = (st->dbuf[1] & 0x3FFFF) + 1;
                w.zb.tile = 3;
                w.zb.w = ((st->dbuf[4] >> 4) & 0x3FFF) + 1;
                w.zb.h = ((st->dbuf[4] >> 18) & 0x3FFF) + 1;
                w.ztest = zt;
                w.zfunc = (wd1 >> 5) & 7;
                w.zwrite = (wd1 & 1) && ((st->dbuf[1] >> 28) & 1);
            }
            if (sbuf) {
                w.sb.base = ((uint64_t)st->sbuf[3] << 32 | st->sbuf[2]) & 0xFFFFFFFFFFFFull;
                w.sb.pitch = (st->sbuf[1] & 0x1FFFF) + 1;
                w.sb.w = 16384;
                w.sb.h = 16384;
                w.stest = stt;
                w.swrite = (wd1 & 4) != 0;
                w.sfunc = (wd1 >> 8) & 7;
                w.sfail = (wd1 >> 29) & 7;
                w.szfail = (wd1 >> 26) & 7;
                w.spass = (wd1 >> 23) & 7;
                w.smask = st->wmds[2] >> 24;
                w.swmask = (st->wmds[2] >> 16) & 0xFF;
                w.sref = (st->wmds[3] >> 8) & 0xFF;
            }
            if (w.zb.w < rt.w || w.zb.h < rt.h) {         /* buffer più piccolo del render target: niente test */
                w.ztest = w.zwrite = false;
            }
        }
    }
    /* vertici tirati dal VS (tutti gli elementi a costante) e PS senza texture che legge un buffer: è il riempimento
     * del driver (per esempio il clear di Metal fatto con un disegno). Colore = i primi 4 float del buffer del PS. */
    bool pulled = st->nve > 0 && vk && vk->n_dp_read > 0;
    for (int e = 0; e < st->nve && pulled; e++) {
        for (int k = 0; k < 4; k++) {
            uint32_t ctl = (st->ve[e][1] >> (28 - 4 * k)) & 7;
            pulled &= ctl != 1;
        }
    }
    /* copia-immagini=on: posizioni tirate dal VS, texture grande quanto il render target e uguale (formato, tiling,
     * passo), senza blend: è la copia di WindowServer fra le immagini dello schermo (le zone cambiate). Si copia tutto
     * il rettangolo di taglio: fuori dalle zone cambiate le due immagini sono già uguali. */
    if (s->d3copy && pulled && w.textured && tex.w == rt.w && tex.h == rt.h && tex.fmt == rt.fmt && tex.tile == rt.tile &&
        tex.pitch == rt.pitch && tex.base != rt.base && !(w.blend_e0 >> 31) && !w.norw) {
        uint64_t px = d3_copy(s, c, &rt, &tex, w.rt_bpp, w.x0, w.y0, w.x1, w.y1);
        d->n_copy++;
        d->n_copy_px += px;
        w.pixels = px;
        if (s->d3attr && (w.wr = d3_writer(d, pk->hash, 5, &tex, rt.fmt))) {
            w.wr->rt_fmt = rt.fmt; w.wr->rt_w = rt.w; w.wr->rt_h = rt.h; w.wr->psize = pk->size;
            w.wr->tex_fmt = tex.fmt; w.wr->tex_w = tex.w; w.wr->tex_h = tex.h; w.wr->tex_tile = tex.tile;
            uint64_t tpa = 0;
            if (gt_xlate(s, c, false, tex.base, &tpa)) {
                w.wr->tex_pa = tpa & ~0xFFFull;
            }
            w.wr->px_all += px;
            if (w.own) {                                  /* chi aveva scritto la sorgente resta l'autore */
                D3Own *so = NULL;
                for (int i = 0; i < D3_MAXOWN; i++) {
                    so = d->own[i].px && d->own[i].pa == tpa && d->own[i].w == rt.w && d->own[i].h == rt.h ? &d->own[i] : so;
                }
                for (int y = MAX(w.y0, 0); y < w.y1 && (uint32_t)y < rt.h; y++) {
                    for (int x = MAX(w.x0, 0); x < w.x1 && (uint32_t)x < rt.w; x++) {
                        size_t k = (size_t)y * rt.w + x;
                        w.own->px[k] = so ? so->px[k] : w.wr->id << 12;
                    }
                }
                w.wr->px_screen += px;
            }
        }
        if (d->copy_said < 8) {
            d->copy_said++;
            SAY("d3d: copia fra immagini n.%" PRIu64 ": %#" PRIx64 " -> %#" PRIx64 " %ux%u formato %#x tiling %u, taglio "
                "%d,%d-%d,%d, %" PRIu64 " punti%s", d->n_copy, tex.base, rt.base, rt.w, rt.h, rt.fmt, rt.tile, w.x0, w.y0,
                w.x1, w.y1, px, on ? ", sullo schermo" : "");
        }
        d->drawn++;
        d->drawn_tex++;
        d->pixels += px;
        goto out;
    }
    if (pulled && !w.textured && pk->dp_bti >= 0) {
        D3Surf b;
        float col[4];
        bool okc = d3_surface(s, c, st, st->bt_ps, pk->dp_bti, &b) && b.base && d3_rd(s, c, b.base, col, 16);
        for (int k = 0; k < 4 && okc; k++) {
            okc = col[k] >= 0 && col[k] <= 1;
        }
        if (d->pulled_fill < 6) {
            SAY("d3d: riempimento n.%" PRIu64 " (vertici dal VS): render target %#" PRIx64 " %ux%u, buffer del PS bt=%d "
                "tipo %u base %#" PRIx64 ", colore %.4g %.4g %.4g %.4g%s, taglio %d,%d-%d,%d", d->pulled_fill + 1, rt.base,
                rt.w, rt.h, pk->dp_bti, b.type, b.base, col[0], col[1], col[2], col[3], okc ? "" : " (non usato)", w.x0,
                w.y0, w.x1, w.y1);
        }
        if (okc) {
            d->pulled_fill++;
            memcpy(w.konst, col, sizeof(col));
            if (s->d3attr && (w.wr = d3_writer(d, pk->hash, 4, NULL, rt.fmt))) {
                w.wr->rt_fmt = rt.fmt; w.wr->rt_w = rt.w; w.wr->rt_h = rt.h; w.wr->psize = pk->size;
                w.wr->blend_e0 = w.blend_e0;
                memcpy(w.wr->konst, col, sizeof(col));
            }
            for (int y = w.y0; y < w.y1; y++) {
                for (int x = w.x0; x < w.x1; x++) {
                    d3_shade(s, c, &w, x, y, col, col, 0);
                }
            }
            d->drawn++;
            d->drawn_color++;
            d->pixels += w.pixels;
            goto out;
        }
    }
    /* vertici */
    uint32_t nverts = MIN(count, D3_MAX_VERTS);
    if (topo != 4 && topo != 5 && topo != 6 && topo != 0x0F && topo != 7) {
        d->skip_topo++;
        goto out;
    }
    if (!nverts || !st->nve) {
        d->skip_pos++;
        goto out;
    }
    float (*vf)[D3_MAX_VE][4] = g_malloc0(sizeof(*vf) * nverts);
    int ncomp[D3_MAX_VE] = { 0 };
    uint32_t vefmt[D3_MAX_VE] = { 0 };
    for (uint32_t v = 0; v < nverts; v++) {
        uint32_t idx = start + v;
        if (random) {
            uint32_t isz = st->ib_fmt == 0 ? 1 : st->ib_fmt == 1 ? 2 : 4;
            uint32_t iv = 0;
            d3_rd(s, c, st->ib_addr + (uint64_t)(start + v) * isz, &iv, isz);
            idx = le32_to_cpu(iv);
            if (isz == 1) {
                idx &= 0xFF;
            } else if (isz == 2) {
                idx &= 0xFFFF;
            }
            idx += basev;
        }
        for (int e = 0; e < st->nve; e++) {
            uint32_t e0 = st->ve[e][0], e1 = st->ve[e][1];
            uint32_t vbi = e0 >> 26, fmt = (e0 >> 16) & 0x1FF, off = e0 & 0xFFF;
            float f[4] = { 0, 0, 0, 1 };
            int n = 0;
            if ((e0 >> 25) & 1 && vbi < D3_MAX_VB && st->vb[vbi].set && !st->vb[vbi].null) {
                uint8_t raw[16] = { 0 };
                d3_rd(s, c, st->vb[vbi].addr + (uint64_t)idx * st->vb[vbi].pitch + off, raw, 16);
                if (!d3_vfetch(fmt, raw, f, &n)) {
                    n = 0;
                }
            }
            for (int k = 0; k < 4; k++) {               /* controlli dei componenti: 2 = 0, 3 = 1.0 */
                uint32_t ctl = (e1 >> (28 - 4 * k)) & 7;
                if (ctl == 2) {
                    f[k] = 0;
                } else if (ctl == 3) {
                    f[k] = 1;
                } else if (ctl == 4) {
                    f[k] = 1;
                }
            }
            memcpy(vf[v][e], f, sizeof(f));
            ncomp[e] = n;
            vefmt[e] = fmt;
        }
    }
    /* posizioni: elemento 0 */
    D3Vert *sv = g_new0(D3Vert, nverts);
    float vpm[6] = { 0 };
    bool vp = false;
    if (st->sfclip_ptr) {
        uint32_t m[6];
        if (d3_rd(s, c, st->sba_dynamic + st->sfclip_ptr, m, sizeof(m))) {
            for (int k = 0; k < 6; k++) {
                uint32_t x = le32_to_cpu(m[k]);
                memcpy(&vpm[k], &x, 4);
            }
            vp = vpm[0] != 0 && vpm[1] != 0;
        }
    }
    if (!vp) {
        vpm[0] = rt.w / 2.0f; vpm[1] = -(rt.h / 2.0f); vpm[3] = rt.w / 2.0f; vpm[4] = rt.h / 2.0f;
    }
    bool ndc = true, pix = true;
    for (uint32_t v = 0; v < nverts; v++) {
        float *p = vf[v][0], wv = p[3] != 0 ? p[3] : 1;
        if (!(fabsf(p[0] / wv) <= 1.001f && fabsf(p[1] / wv) <= 1.001f)) {
            ndc = false;
        }
        if (!(p[0] >= -4 && p[1] >= -4 && p[0] <= rt.w + 4 && p[1] <= rt.h + 4)) {
            pix = false;
        }
    }
    int mode = 0;                                          /* 1 NDC, 2 matrice delle costanti, 3 punti */
    float mat[16];
    if (ndc && ncomp[0] >= 2) {
        mode = 1;
    } else if (vk && ncomp[0] >= 2) {
        float cv[256];
        int n = d3_consts(s, c, st, st->const_vs, cv, 256);
        for (int o = 0; o + 16 <= n && !mode; o += 4) {
            for (int tr = 0; tr < 2 && !mode; tr++) {
                bool okm = true;
                float bx0 = 1e30f, bx1 = -1e30f, by0 = 1e30f, by1 = -1e30f;
                for (uint32_t v = 0; v < nverts && okm; v++) {
                    float *p = vf[v][0], q[4];
                    for (int r = 0; r < 4; r++) {
                        q[r] = 0;
                        for (int k = 0; k < 4; k++) {
                            q[r] += (tr ? cv[o + 4 * r + k] : cv[o + 4 * k + r]) * p[k];
                        }
                    }
                    if (!(q[3] > 1e-6f) || !isfinite(q[0]) || !isfinite(q[1])) {
                        okm = false;
                        break;
                    }
                    float x = q[0] / q[3], y = q[1] / q[3];
                    okm = fabsf(x) <= 64 && fabsf(y) <= 64;    /* il taglio fa il resto */
                    bx0 = MIN(bx0, x); bx1 = MAX(bx1, x); by0 = MIN(by0, y); by1 = MAX(by1, y);
                }
                if (okm && bx1 - bx0 > 1e-4f && by1 - by0 > 1e-4f && bx0 < 1 && bx1 > -1 && by0 < 1 && by1 > -1) {
                    for (int r = 0; r < 4; r++) {
                        for (int k = 0; k < 4; k++) {
                            mat[4 * r + k] = tr ? cv[o + 4 * r + k] : cv[o + 4 * k + r];
                        }
                    }
                    mode = 2;
                }
            }
        }
    }
    if (!mode && pix && ncomp[0] >= 2) {
        mode = 3;
    }
    if (!mode) {
        d->skip_pos++;
        if (d->said_draws < D3_SAY_DRAWS) {
            d->said_draws++;
            d3_say_draw(s, d, st, vk, pk, &rt, &tex, topo, count, inst, vf, nverts, "posizioni sconosciute");
        }
        g_free(vf);
        g_free(sv);
        goto out;
    }
    for (uint32_t v = 0; v < nverts; v++) {
        float *p = vf[v][0], x = p[0], y = p[1], z = p[2], wv = p[3] != 0 ? p[3] : 1;
        if (mode == 2) {
            float q[4];
            for (int r = 0; r < 4; r++) {
                q[r] = mat[4 * r] * p[0] + mat[4 * r + 1] * p[1] + mat[4 * r + 2] * p[2] + mat[4 * r + 3] * p[3];
            }
            x = q[0];
            y = q[1];
            z = q[2];
            wv = q[3];
        }
        if (mode == 3) {
            sv[v].x = x;
            sv[v].y = y;
            sv[v].z = z;
        } else {
            sv[v].x = vpm[0] * (x / wv) + vpm[3];
            sv[v].y = vpm[1] * (y / wv) + vpm[4];
            sv[v].z = vp ? vpm[2] * (z / wv) + vpm[5] : z / wv;
        }
    }
    d->pos_ndc += mode == 1;
    d->pos_mat += mode == 2;
    d->pos_pix += mode == 3;
    /* coordinate della texture: il primo elemento dopo la posizione con due componenti fra 0 e 1 (o in punti della
     * texture); colore: un elemento a 4 componenti fra 0 e 1 */
    int tce = -1, cole = -1;
    for (int e = 1; e < st->nve; e++) {
        bool in01 = true, inpx = true, c01 = true;
        for (uint32_t v = 0; v < nverts; v++) {
            float *p = vf[v][e];
            in01 &= p[0] >= -0.01f && p[0] <= 1.01f && p[1] >= -0.01f && p[1] <= 1.01f;
            inpx &= w.textured && p[0] >= -1 && p[1] >= -1 && p[0] <= tex.w + 1 && p[1] <= tex.h + 1;
            c01 &= p[0] >= 0 && p[0] <= 1 && p[1] >= 0 && p[1] <= 1 && p[2] >= 0 && p[2] <= 1 && p[3] >= 0 &&
                   p[3] <= 1;
        }
        if (tce < 0 && ncomp[e] >= 2 && (in01 || inpx) && w.textured) {
            tce = e;
            if (!in01) {
                w.nonorm = true;
            }
            continue;
        }
        if (cole < 0 && (ncomp[e] == 4 || vefmt[e] == 0x0C7 || vefmt[e] == 0x0C0) && c01) {
            cole = e;
        }
    }
    float bx0 = 1e30f, bx1 = -1e30f, by0 = 1e30f, by1 = -1e30f;
    for (uint32_t v = 0; v < nverts; v++) {
        bx0 = MIN(bx0, sv[v].x); bx1 = MAX(bx1, sv[v].x); by0 = MIN(by0, sv[v].y); by1 = MAX(by1, sv[v].y);
    }
    for (uint32_t v = 0; v < nverts; v++) {
        if (tce >= 0) {
            sv[v].tc[0] = vf[v][tce][0];
            sv[v].tc[1] = vf[v][tce][1];
        } else {                                           /* la texture stesa sul riquadro del disegno */
            sv[v].tc[0] = bx1 > bx0 ? (sv[v].x - bx0) / (bx1 - bx0) : 0;
            sv[v].tc[1] = by1 > by0 ? (sv[v].y - by0) / (by1 - by0) : 0;
        }
        for (int k = 0; k < 4; k++) {
            sv[v].col[k] = cole >= 0 ? vf[v][cole][k] : 1;
        }
    }
    if (w.textured && tce < 0) {
        w.nonorm = false;
    }
    if (s->d3grad && w.textured && tex.h == 1 && tce >= 0) {  /* sfumature=on: tabella Nx1 con coordinate da -1 a 1 */
        float mn = 1e30f;
        for (uint32_t v = 0; v < nverts; v++) {
            mn = MIN(mn, MIN(sv[v].tc[0], sv[v].tc[1]));
        }
        if (mn < -0.25f) {
            w.radial = true;
            w.nonorm = false;
            d->n_radial++;
        }
    }
    w.has_col = cole >= 0;
    /* senza texture, solo gli shader semplici (colore interpolato o costante) sono «colore pieno»: quelli con math,
     * lrp, cmp o sel (ombre, sfumature, effetti: nella prova 51661519404 dipingevano di bianco lo schermo intero) si
     * saltano */
    if (!w.textured && (pk->size > 160 || pk->opc[0x38] || pk->opc[0x5C] || pk->opc[0x10] || pk->opc[0x02])) {
        d->skip_complex++;
        g_free(vf);
        g_free(sv);
        goto out;
    }
    if (w.textured) {
        d->tc_vert += tce >= 0;
        d->tc_bbox += tce < 0;
    } else if (!w.has_col) {
        float cp[64];
        int n = d3_consts(s, c, st, st->const_ps, cp, 64);
        for (int o = 0; o + 4 <= n; o += 4) {
            if (cp[o] >= 0 && cp[o] <= 1 && cp[o + 1] >= 0 && cp[o + 1] <= 1 && cp[o + 2] >= 0 && cp[o + 2] <= 1 &&
                cp[o + 3] > 0 && cp[o + 3] <= 1) {
                memcpy(w.konst, &cp[o], sizeof(w.konst));
                w.has_const = true;
                break;
            }
        }
        if (!w.has_const) {
            d->skip_color++;
            if (d->said_draws < D3_SAY_DRAWS) {
                d->said_draws++;
                d3_say_draw(s, d, st, vk, pk, &rt, &tex, topo, count, inst, vf, nverts, "colore sconosciuto");
            }
            g_free(vf);
            g_free(sv);
            goto out;
        }
    }
    if (s->d3mask && w.textured && !w.yuv && (tex.fmt == 0x140 || tex.fmt == 0x144 || tex.fmt == 0x10A || tex.fmt == 0x10E)) {
        w.mask1 = true;                                    /* maschere=on: colore dai vertici o dalle costanti del PS */
        if (!w.has_col) {
            float cp[64];
            int n = d3_consts(s, c, st, st->const_ps, cp, 64);
            float k0[4] = { 0, 0, 0, 1 };
            memcpy(w.konst, k0, sizeof(k0));
            for (int o = 0; o + 4 <= n; o += 4) {
                if (cp[o] >= 0 && cp[o] <= 1 && cp[o + 1] >= 0 && cp[o + 1] <= 1 && cp[o + 2] >= 0 && cp[o + 2] <= 1 &&
                    cp[o + 3] > 0 && cp[o + 3] <= 1) {
                    memcpy(w.konst, &cp[o], sizeof(w.konst));
                    break;
                }
            }
        }
    }
    bool first_on_screen = false;
    if (s->d3attr) {
        int kind = w.textured ? 0 : w.has_col ? 1 : 2;
        w.wr = d3_writer(d, pk->hash, kind, w.textured ? &tex : NULL, (tce >= 0) << 10 | w.mask1 << 11 | w.yuv << 12);
        if (w.wr) {
            D3Writer *wr = w.wr;
            wr->psize = pk->size;
            wr->rtread = pk->n_rtread;
            wr->nsample = pk->nsample;
            wr->samp_type = pk->samp_type[0];
            wr->blend_e0 = w.blend_e0;
            wr->wmask = w.wmask;
            wr->rt_fmt = rt.fmt; wr->rt_w = rt.w; wr->rt_h = rt.h;
            wr->tce = tce >= 0;
            memcpy(wr->konst, w.konst, sizeof(wr->konst));
            memcpy(wr->vcol, sv[0].col, sizeof(wr->vcol));
            if (w.textured && !wr->draws) {
                for (int k = 0; k < MIN(pk->nsample, 4); k++) {
                    D3Surf t2;
                    if (d3_surface(s, c, st, st->bt_ps, pk->tex_bti[k], &t2)) {
                        wr->tx_fmt[k] = t2.fmt; wr->tx_w[k] = t2.w; wr->tx_h[k] = t2.h;
                    }
                }
            }
            if (w.textured) {
                wr->tex_fmt = tex.fmt; wr->tex_w = tex.w; wr->tex_h = tex.h; wr->tex_tile = tex.tile;
                wr->tex_chsel = tex.chsel;
                uint64_t tpa = 0;
                if (gt_xlate(s, c, false, tex.base, &tpa)) {
                    wr->tex_pa = tpa & ~0xFFFull;
                }
            }
            first_on_screen = w.own && wr->draws_screen == 0;
        }
    }
    if (d->said_draws < D3_SAY_DRAWS || d->prims % 5000 == 0 || (first_on_screen && d->attr_said < 40)) {
        if (first_on_screen && d->attr_said < 40) {
            d->attr_said++;
        } else {
            d->said_draws++;
        }
        char esito[200];
        snprintf(esito, sizeof(esito), "%s, posizioni %s, texture %s, colore %s, riquadro %.0f,%.0f-%.0f,%.0f, taglio "
                 "%d,%d-%d,%d%s%u", w.textured ? "texture" : "colore", mode == 1 ? "NDC" : mode == 2 ? "matrice" : "punti",
                 tce >= 0 ? "dai vertici" : "stesa", w.has_col ? "dai vertici" : w.has_const ? "costante" : "-",
                 bx0, by0, bx1, by1, w.x0, w.y0, w.x1, w.y1, first_on_screen ? ", primo sullo schermo dello scrittore n." :
                 w.wr ? ", scrittore n." : "", w.wr ? w.wr->id : 0);
        if (!w.wr) {
            char *z = strrchr(esito, '0');
            if (z && z[1] == 0) {
                *z = 0;
            }
        }
        d3_say_draw(s, d, st, vk, pk, &rt, &tex, topo, count, inst, vf, nverts, esito);
    }
    /* rasterizzazione */
    switch (topo) {
    case 4:
        for (uint32_t v = 0; v + 2 < nverts; v += 3) {
            d3_tri(s, c, &w, &sv[v], &sv[v + 1], &sv[v + 2], false);
        }
        break;
    case 5:
        for (uint32_t v = 0; v + 2 < nverts; v++) {
            d3_tri(s, c, &w, &sv[v], &sv[v + 1], &sv[v + 2], false);
        }
        break;
    case 6:
        for (uint32_t v = 1; v + 1 < nverts; v++) {
            d3_tri(s, c, &w, &sv[0], &sv[v], &sv[v + 1], false);
        }
        break;
    case 7:
        for (uint32_t v = 0; v + 3 < nverts; v += 4) {
            d3_tri(s, c, &w, &sv[v], &sv[v + 1], &sv[v + 2], false);
            d3_tri(s, c, &w, &sv[v], &sv[v + 2], &sv[v + 3], false);
        }
        break;
    case 0x0F:
        for (uint32_t v = 0; v + 2 < nverts; v += 3) {
            d3_tri(s, c, &w, &sv[v], &sv[v + 1], &sv[v + 2], true);
        }
        break;
    }
    g_free(vf);
    g_free(sv);
    d->drawn++;
    d->drawn_tex += w.textured;
    d->drawn_color += !w.textured;
    d->pixels += w.pixels;
    d->pixels_tex += w.textured ? w.pixels : 0;
out:
    if (w.wr) {                                           /* attribuzione=on: conti e chi ha scritto il render target */
        w.wr->draws++;
        w.wr->draws_screen += w.own != NULL;
        if (w.pixels && pa_rt) {
            D3Src *r = d3_src(d, pa_rt & ~0xFFFull, true);
            r->last_id = w.wr->id;
            r->secs = d3_now_secs(d);
            if (w.wr->kind == 3) {
                r->nclear++;
            } else {
                r->n3d++;
            }
        }
    }
    if (rt.base) {
        if (!on_done) {
            on = d3_on_screen(s, d, c, rt.base, &pa_rt);
        }
        d->rt_on_screen += on;
        bool seen = false;
        for (uint32_t k = 0; k < d->said_rts && k < 16; k++) {
            seen |= d->rt_seen[k] == rt.base;
        }
        if (!seen && d->said_rts < 16) {
            d->rt_seen[d->said_rts++] = rt.base;
            SAY("d3d: render target nuovo n.%u: base %#" PRIx64 " (fisico %#" PRIx64 "), formato %#x %ux%u passo %u "
                "tiling %u%s", d->said_rts, rt.base, pa_rt, rt.fmt, rt.w, rt.h, rt.pitch, rt.tile,
                on ? ", è l'immagine dello schermo" : "");
        }
    }
    d3_tlb_flush(s);
    int64_t dt = get_clock() - t0;
    d->ns += dt;
    d->win_ns += dt;
}

/* il piano 1 della pipe A riceve un'immagine nuova (indirizzo GGTT): se ne ricorda la pagina fisica */
static G_GNUC_UNUSED void d3_note_scanout(HmlIgd *s, uint32_t surf)
{
    uint64_t pa;
    if (!s->d3d || !ggtt_phys(s, surf & ~0xFFFu, &pa)) {
        return;
    }
    D3 *d = d3_get(s);
    for (int i = 0; i < 8; i++) {
        if (d->scan_pa[i] == pa) {
            return;
        }
    }
    d->scan_pa[d->scan_n++ % 8] = pa;
}

/* un comando 3D (tipo 3) del motore: si ricorda lo stato e si disegna a 3DPRIMITIVE */
static void d3_cmd(HmlIgd *s, GtCtx *c, const uint32_t *ring, uint32_t nring, uint32_t len, bool ggtt, uint64_t va)
{
    D3 *d = d3_get(s);
    uint32_t cmd[264] = { 0 };
    uint32_t n = MIN(len, 264);
    if (ring) {
        for (uint32_t k = 0; k < n && k < nring; k++) {
            cmd[k] = ring[k];
        }
    } else {
        gt_mem(s, c, ggtt, va, cmd, 4 * n, false);
        for (uint32_t k = 0; k < n; k++) {
            cmd[k] = le32_to_cpu(cmd[k]);
        }
    }
    uint32_t op = cmd[0] >> 16;
    d->op3[op]++;
    D3State *st = d3_state(s, c->lrca);
#ifdef HML_EU
    eu_cmd(s, c, st, cmd, n);
#endif
    switch (op) {
    case 0x6101:                                          /* STATE_BASE_ADDRESS */
        if (n >= 16) {
#define D3_SBA(i, f) do { if (cmd[i] & 1) { st->f = ((uint64_t)cmd[(i) + 1] << 32 | cmd[i]) & ~0xFFFull & 0xFFFFFFFFFFFFull; } } while (0)
            D3_SBA(1, sba_general);
            D3_SBA(4, sba_surface);
            D3_SBA(6, sba_dynamic);
            D3_SBA(10, sba_instruction);
            if (n >= 19) {
                D3_SBA(16, sba_bindless);
            }
#undef D3_SBA
        }
        break;
    case 0x7919:                                          /* 3DSTATE_BINDING_TABLE_POOL_ALLOC */
        st->bt_pool = (cmd[1] & (1u << 11)) ? (((uint64_t)cmd[2] << 32 | cmd[1]) & ~0xFFFull & 0xFFFFFFFFFFFFull) : 0;
        break;
    case 0x6904: case 0x6905:                             /* PIPELINE_SELECT */
        st->pipeline = cmd[0] & 3;
        break;
    case 0x7808:                                          /* 3DSTATE_VERTEX_BUFFERS */
        for (uint32_t k = 1; k + 3 < n; k += 4) {
            uint32_t i = cmd[k] >> 26;
            if (i < D3_MAX_VB) {
                st->vb[i].pitch = cmd[k] & 0xFFF;
                st->vb[i].null = (cmd[k] >> 13) & 1;
                st->vb[i].addr = ((uint64_t)cmd[k + 2] << 32 | cmd[k + 1]) & 0xFFFFFFFFFFFFull;
                st->vb[i].size = cmd[k + 3];
                st->vb[i].set = true;
            }
        }
        break;
    case 0x7809:                                          /* 3DSTATE_VERTEX_ELEMENTS */
        st->nve = 0;
        for (uint32_t k = 1; k + 1 < n && st->nve < D3_MAX_VE; k += 2) {
            st->ve[st->nve][0] = cmd[k];
            st->ve[st->nve][1] = cmd[k + 1];
            st->nve++;
        }
        break;
    case 0x784B:                                          /* 3DSTATE_VF_TOPOLOGY */
        st->topo = cmd[1] & 0x3F;
        break;
    case 0x780A:                                          /* 3DSTATE_INDEX_BUFFER */
        st->ib_fmt = (cmd[1] >> 8) & 3;
        st->ib_addr = ((uint64_t)cmd[3] << 32 | cmd[2]) & 0xFFFFFFFFFFFFull;
        st->ib_size = cmd[4];
        break;
    case 0x7826: st->bt_vs = cmd[1] & ~0x1Fu; break;      /* BINDING_TABLE_POINTERS_VS */
    case 0x782A: st->bt_ps = cmd[1] & ~0x1Fu; break;      /* BINDING_TABLE_POINTERS_PS */
    case 0x782B: st->samp_vs = cmd[1] & ~0x1Fu; break;    /* SAMPLER_STATE_POINTERS_VS */
    case 0x782F: st->samp_ps = cmd[1] & ~0x1Fu; break;    /* SAMPLER_STATE_POINTERS_PS */
    case 0x7824:                                          /* 3DSTATE_BLEND_STATE_POINTERS */
        st->blend_ptr = cmd[1] & ~0x3Fu;
        st->blend_set = cmd[1] & 1;
        break;
    case 0x780E: st->cc_ptr = cmd[1] & ~0x3Fu; break;     /* 3DSTATE_CC_STATE_POINTERS */
    case 0x7821: st->sfclip_ptr = cmd[1] & ~0x3Fu; break; /* VIEWPORT_STATE_POINTERS_SF_CLIP */
    case 0x780F: st->scissor_ptr = cmd[1] & ~0x1Fu; break;/* 3DSTATE_SCISSOR_STATE_POINTERS */
    case 0x7900:                                          /* 3DSTATE_DRAWING_RECTANGLE */
        memcpy(st->drect, &cmd[1], sizeof(st->drect));
        break;
    case 0x7810: memcpy(st->vs, cmd, sizeof(st->vs)); break;
    case 0x7820: memcpy(st->ps, cmd, sizeof(st->ps)); break;
    case 0x784F: memcpy(st->ps_extra, cmd, sizeof(st->ps_extra)); break;
    case 0x7814: memcpy(st->wm, cmd, sizeof(st->wm)); break;
    case 0x7850: memcpy(st->raster, cmd, sizeof(st->raster)); break;
    case 0x781F: memcpy(st->sbe, cmd, sizeof(st->sbe)); break;
    case 0x7815: memcpy(st->const_vs, cmd, sizeof(st->const_vs)); break;
    case 0x7817: memcpy(st->const_ps, cmd, sizeof(st->const_ps)); break;
    case 0x784D: memcpy(st->ps_blend, cmd, sizeof(st->ps_blend)); break;   /* 3DSTATE_PS_BLEND */
    case 0x784E: memcpy(st->wmds, cmd, sizeof(st->wmds)); break;           /* 3DSTATE_WM_DEPTH_STENCIL */
    case 0x7805: memcpy(st->dbuf, cmd, sizeof(st->dbuf)); break;           /* 3DSTATE_DEPTH_BUFFER */
    case 0x7806: memcpy(st->sbuf, cmd, sizeof(st->sbuf)); break;           /* 3DSTATE_STENCIL_BUFFER */
    case 0x7804: memcpy(st->clrp, cmd, sizeof(st->clrp)); break;           /* 3DSTATE_CLEAR_PARAMS */
    case 0x7852:                                          /* 3DSTATE_WM_HZ_OP: pulizia di profondità e stencil */
        d->n_hz++;
        if ((cmd[1] & (3u << 30)) && s->d3ds) {
            int x0 = cmd[2] & 0xFFFF, y0 = cmd[2] >> 16, x1 = cmd[3] & 0xFFFF, y1 = cmd[3] >> 16;
            if (cmd[1] & (1u << 25)) {
                x0 = y0 = 0;
                x1 = y1 = 16384;
            }
            d->n_hz_clear++;
            if ((cmd[1] & (1u << 30)) && st->dbuf[0] && ((st->dbuf[1] >> 29) & 7) != 7) {
                D3Surf zb = { .tile = 3 };
                zb.base = ((uint64_t)st->dbuf[3] << 32 | st->dbuf[2]) & 0xFFFFFFFFFFFFull;
                zb.pitch = (st->dbuf[1] & 0x3FFFF) + 1;
                zb.w = ((st->dbuf[4] >> 4) & 0x3FFF) + 1;
                zb.h = ((st->dbuf[4] >> 18) & 0x3FFF) + 1;
                int zf = (st->dbuf[1] >> 18) & 7;
                float zc = (st->clrp[2] & 1) ? 0 : 1;
                if (st->clrp[2] & 1) {
                    memcpy(&zc, &st->clrp[1], 4);
                }
                uint32_t v;
                if (zf == 1) {
                    memcpy(&v, &zc, 4);
                } else {
                    float q = zc < 0 ? 0 : zc > 1 ? 1 : zc;
                    v = zf == 5 ? (uint32_t)lrintf(q * 65535.0f) : (uint32_t)lrintf(q * 16777215.0f);
                }
                if (zb.base) {
                    d3_fill(s, c, &zb, zf == 5 ? 2 : 4, false, x0, y0, x1, y1, v);
                }
            }
            if ((cmd[1] & (1u << 31)) && st->sbuf[0] && (st->sbuf[1] >> 31)) {
                D3Surf sb = { 0 };
                sb.base = ((uint64_t)st->sbuf[3] << 32 | st->sbuf[2]) & 0xFFFFFFFFFFFFull;
                sb.pitch = (st->sbuf[1] & 0x1FFFF) + 1;
                sb.w = st->dbuf[0] ? ((st->dbuf[4] >> 4) & 0x3FFF) + 1 : (uint32_t)x1;
                sb.h = st->dbuf[0] ? ((st->dbuf[4] >> 18) & 0x3FFF) + 1 : (uint32_t)y1;
                if (sb.base) {
                    d3_fill(s, c, &sb, 1, true, x0, y0, x1, y1, (cmd[1] >> 16) & 0xFF);
                }
            }
            d3_tlb_flush(s);
        }
        break;
    case 0x7B00:                                          /* 3DPRIMITIVE */
        d3_primitive(s, c, st, cmd, n);
        break;
    default:
        break;
    }
}

/* riepilogo ogni 60 s (dal vblank) */
static void d3_report(HmlIgd *s, uint32_t secs)
{
    D3 *d = s->d3;
    if (!d || d->prims == d->last_said) {
        return;
    }
    d->last_said = d->prims;
    GString *g = g_string_new(NULL);
    uint8_t *done = g_new0(uint8_t, 65536);
    for (int n = 0; n < 24; n++) {
        int best = -1;
        for (int i = 0; i < 65536; i++) {
            if (d->op3[i] && !done[i] && (best < 0 || d->op3[i] > d->op3[best])) {
                best = i;
            }
        }
        if (best < 0) {
            break;
        }
        done[best] = 1;
        g_string_append_printf(g, " %04x=%u", best, d->op3[best]);
    }
    g_free(done);
    SAY("d3d %us: comandi 3D più usati:%s", secs, g->str);
    g_string_truncate(g, 0);
    for (int i = 0; i < 128; i++) {
        if (d->op2[i]) {
            g_string_append_printf(g, " %02x=%u", i, d->op2[i]);
        }
    }
    SAY("d3d %us: comandi 2D (blitter, codice 28:22):%s; blitter=on: eseguiti %" PRIu64 ", punti %" PRIu64 ", saltati %"
        PRIu64, secs, g->len ? g->str : " nessuno", s->blt_done, s->blt_px, s->blt_skipped);
    SAY("d3d %us: 3DPRIMITIVE %" PRIu64 ", disegnati %" PRIu64 " (texture %" PRIu64 ", colore %" PRIu64 ", pulizie %" PRIu64
        "), punti scritti %" PRIu64 " (da texture %" PRIu64 "); saltati: render target %" PRIu64 ", posizioni %" PRIu64
        ", formato %" PRIu64 ", topologia %" PRIu64 ", colore %" PRIu64 ", risoluzioni %" PRIu64 ", media/GPGPU %" PRIu64 "; posizioni NDC %"
        PRIu64 " matrice %" PRIu64 " punti %" PRIu64 "; coordinate dai vertici %" PRIu64 " stese %" PRIu64
        "; render target sullo schermo %" PRIu64 "; kernel diversi %u; tempo %" PRIu64 " ms", secs, d->prims, d->drawn,
        d->drawn_tex, d->drawn_color, d->drawn_clear, d->pixels, d->pixels_tex, d->skip_nort, d->skip_pos, d->skip_fmt,
        d->skip_topo, d->skip_color, d->skip_resolve, d->skip_media, d->pos_ndc, d->pos_mat, d->pos_pix, d->tc_vert, d->tc_bbox,
        d->rt_on_screen, d->nkernels, d->ns / 1000000);
    /* kernel diversi (per hash) e i più usati */
    GHashTableIter it;
    gpointer key, val;
    enum { NTOP = 24 };
    D3KStat *top[NTOP + 1] = { 0 };
    uint32_t nvs = 0, nps = 0;
    g_hash_table_iter_init(&it, d->khash);
    while (g_hash_table_iter_next(&it, &key, &val)) {
        D3KStat *k = val;
        nvs += !k->stage;
        nps += k->stage;
        for (int i = 0; i < NTOP; i++) {
            if (!top[i] || k->draws > top[i]->draws) {
                memmove(&top[i + 1], &top[i], (NTOP - 1 - i) * sizeof(top[0]));
                top[i] = k;
                break;
            }
        }
    }
    g_string_truncate(g, 0);
    for (int i = 0; i < NTOP && top[i]; i++) {
        g_string_append_printf(g, " %s %016" PRIx64 " %ub rt%d tex%d dati%d =%" PRIu64 ";", top[i]->stage ? "PS" : "VS",
                               top[i]->hash, top[i]->size, top[i]->rt_bti, top[i]->nsample, top[i]->dp_bti, top[i]->draws);
    }
    SAY("d3d %us: kernel diversi per hash: VS %u, PS %u; analisi %u; riempimenti %" PRIu64 ", saltati per tempo %"
        PRIu64 ", colori da shader complessi saltati %" PRIu64 "; più usati:%s", secs, nvs, nps, d->nkernels, d->pulled_fill,
        d->skip_budget, d->skip_complex, g->str);
    g_string_free(g, true);
    SAY("d3d %us: F12: profondità accesa %" PRIu64 " (buffer %" PRIu64 ", punti scartati %" PRIu64 "), stencil acceso %" PRIu64
        " (buffer %" PRIu64 ", punti scartati %" PRIu64 "), PS senza RT scrivibile %" PRIu64 ", WM_HZ_OP %" PRIu64 " (pulizie %"
        PRIu64 "), copie fra immagini %" PRIu64 " (punti %" PRIu64 "), sfumature radiali %" PRIu64 ", texture-colore %" PRIu64 ", video YUV %" PRIu64 ", blend dello shader %" PRIu64 "; comandi 784d=%u 784e=%u "
        "7804=%u 7805=%u 7806=%u 7807=%u 7852=%u", secs, d->n_ztest, d->n_zbuf, d->z_fail, d->n_stest, d->n_sbuf, d->s_fail,
        d->n_norw, d->n_hz, d->n_hz_clear, d->n_copy, d->n_copy_px, d->n_radial, d->n_texc, d->n_yuv, d->n_rtr, d->op3[0x784D], d->op3[0x784E],
        d->op3[0x7804], d->op3[0x7805], d->op3[0x7806], d->op3[0x7807], d->op3[0x7852]);
    if (s->d3attr) {
        d3_attr_report(s, d, secs);
    }
#ifdef HML_EU
    d3_sorg_report(d, secs);
#endif
    d->rep_secs = secs;
    d->rep_ns = get_clock();
}
