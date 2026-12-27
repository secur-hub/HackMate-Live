/* hml-igd-sw.h: storia delle scritture su una zona di memoria e comandi MI con i registri (F25, ramo prova/f25).
 * Tutto spento di base. Incluso da hml-igd.c dopo hml-igd-inv.h.
 *
 * storia-scritture=ZONA/ZONA/... (fino a 12 zone, separate da /):
 *   0x40c31900[:0x80]   indirizzo della GPU (PPGTT del contesto che lo usa), lunghezza in byte (al più 256, dentro la
 *                       pagina; 0x80 se manca). Il fisico si trova quando un 3DSTATE_CONSTANT_* o un comando MI lo usa.
 *   f0x1d2551900[:0x80] indirizzo fisico.
 *   vs                  le costanti del VS dei disegni dei PS seguiti (eu-traccia) diventano zone da sole (fino a 8).
 * Per ogni zona: chi la scrive (comandi MI con il loro numero, blitter, disegni 3D, processore attraverso l'apertura),
 * con l'indirizzo del batch, del comando e il numero del 3DPRIMITIVE; i cambi che la GPU non ha fatto (processore o
 * altro), trovati confrontando il contenuto all'inizio e alla fine di ogni invio e a ogni 3DSTATE_CONSTANT_* che la usa;
 * gli usi da parte di 3DSTATE_CONSTANT_VS/PS (buffer, registro, contenuto). Righe «storia scritture».
 * Con storia-scritture o mi-esegui (F26: non più con il solo inventario): righe «gt comandi MI» con tutti i comandi MI visti (contatori per opcode)
 * e cosa fa il simulatore con ognuno (eseguito, in parte, NON eseguito), i registri salvati con MI_STORE_REGISTER_MEM e
 * caricati con MI_LOAD_REGISTER_MEM, e le voci della GGTT nella finestra della memoria riservata che puntano altrove.
 *
 * mi-esegui=on: i comandi MI che lavorano con i registri del motore si eseguono davvero: MI_LOAD_REGISTER_IMM (tutti i
 * registri, in una copia che vedono solo i comandi), MI_LOAD_REGISTER_MEM, MI_LOAD_REGISTER_REG, MI_MATH (ALU di Gen9 su
 * R0-R15 = CS_GPR, base del motore + 0x600), MI_STORE_REGISTER_MEM (dalla copia), MI_COPY_MEM_MEM e MI_STORE_DATA_IMM
 * con tutte le parole (prima al più 2). Prova: prove/prova-mi.c. */

/* INIZIO-MI (prove/prova-mi.c copia queste righe fino a FINE-MI: niente QEMU qui dentro) */
typedef struct HmlMi {
    void *o;
    uint32_t base;                                                  /* registri del motore: 0x2000 rcs, 0x22000 bcs */
    uint32_t (*rd)(void *o, uint32_t reg);
    void (*wr)(void *o, uint32_t reg, uint32_t v, int how);         /* how: 1 LRI, 2 LRM, 4 LRR, 8 MATH */
    bool (*mrd)(void *o, bool ggtt, uint64_t a, uint32_t *v);       /* una parola */
    bool (*mwr)(void *o, bool ggtt, uint64_t a, uint32_t v);
} HmlMi;

static uint64_t hml_mi_addr(uint32_t lo, uint32_t hi)
{
    return ((uint64_t)(hi & 0xFFFF) << 32) | (lo & ~3u);
}

static uint64_t hml_mi_gpr(const HmlMi *m, int n)
{
    return m->rd(m->o, m->base + 0x600 + 8 * n) | (uint64_t)m->rd(m->o, m->base + 0x604 + 8 * n) << 32;
}

static void hml_mi_setgpr(const HmlMi *m, int n, uint64_t v)
{
    m->wr(m->o, m->base + 0x600 + 8 * n, (uint32_t)v, 8);
    m->wr(m->o, m->base + 0x604 + 8 * n, (uint32_t)(v >> 32), 8);
}

static bool hml_mi_handles(uint32_t op)
{
    return op == 0x1A || op == 0x20 || op == 0x22 || op == 0x24 || op == 0x29 || op == 0x2A || op == 0x2E;
}

/* Esegue un comando MI intero d[0..len-1] (MI_MATH, MI_STORE_DATA_IMM, MI_LOAD_REGISTER_IMM/MEM/REG,
 * MI_STORE_REGISTER_MEM, MI_COPY_MEM_MEM). Ritorna le parole scritte in memoria, -1 se il comando non è di questi. */
static int hml_mi_exec(const HmlMi *m, const uint32_t *d, uint32_t len)
{
    uint32_t h = d[0], op = (h >> 23) & 0x3F;
    bool g = h & (1u << 22);
    int nw = 0;
    switch (op) {
    case 0x20:                                                      /* MI_STORE_DATA_IMM: tutte le parole */
        for (uint32_t k = 3; k < len; k++) {
            nw += m->mwr(m->o, g, hml_mi_addr(d[1], d[2]) + 4ull * (k - 3), d[k]);
        }
        return nw;
    case 0x22:                                                      /* MI_LOAD_REGISTER_IMM */
        for (uint32_t k = 1; k + 1 < len; k += 2) {
            m->wr(m->o, d[k] & 0x7FFFFC, d[k + 1], 1);
        }
        return 0;
    case 0x24:                                                      /* MI_STORE_REGISTER_MEM */
        return len >= 4 && m->mwr(m->o, g, hml_mi_addr(d[2], d[3]), m->rd(m->o, d[1] & 0x7FFFFC));
    case 0x29: {                                                    /* MI_LOAD_REGISTER_MEM */
        uint32_t v = 0;
        if (len >= 4 && m->mrd(m->o, g, hml_mi_addr(d[2], d[3]), &v)) {
            m->wr(m->o, d[1] & 0x7FFFFC, v, 2);
        }
        return 0;
    }
    case 0x2A:                                                      /* MI_LOAD_REGISTER_REG */
        if (len >= 3) {
            m->wr(m->o, d[2] & 0x7FFFFC, m->rd(m->o, d[1] & 0x7FFFFC), 4);
        }
        return 0;
    case 0x2E: {                                                    /* MI_COPY_MEM_MEM: destinazione DW1, sorgente DW3 */
        uint32_t v = 0;
        if (len >= 5 && m->mrd(m->o, h & (1u << 22), hml_mi_addr(d[3], d[4]), &v)) {
            nw = m->mwr(m->o, h & (1u << 21), hml_mi_addr(d[1], d[2]), v);
        }
        return nw;
    }
    case 0x1A: {                                                    /* MI_MATH: ALU di Gen9 */
        uint64_t a = 0, b = 0, acc = 0;
        bool zf = false, cf = false;
        for (uint32_t k = 1; k < len; k++) {
            uint32_t ins = d[k], aop = ins >> 20, o1 = (ins >> 10) & 0x3FF, o2 = ins & 0x3FF;
            uint64_t src = 0;
            if (o2 < 16) {
                src = hml_mi_gpr(m, o2);
            } else if (o2 == 0x31) {
                src = acc;
            } else if (o2 == 0x32) {
                src = zf ? ~0ull : 0;
            } else if (o2 == 0x33) {
                src = cf ? ~0ull : 0;
            } else if (o2 == 0x20) {
                src = a;
            } else if (o2 == 0x21) {
                src = b;
            }
            switch (aop) {
            case 0x080: case 0x480: case 0x081: case 0x481: {       /* LOAD, LOADINV, LOAD0, LOAD1 */
                uint64_t v = aop == 0x081 ? 0 : aop == 0x481 ? 1 : aop == 0x480 ? ~src : src;
                if (o1 == 0x20) {
                    a = v;
                } else if (o1 == 0x21) {
                    b = v;
                }
                break;
            }
            case 0x100: acc = a + b; cf = acc < a; zf = !acc; break;          /* ADD */
            case 0x101: acc = a - b; cf = a < b; zf = !acc; break;           /* SUB */
            case 0x102: acc = a & b; zf = !acc; break;                      /* AND */
            case 0x103: acc = a | b; zf = !acc; break;                      /* OR */
            case 0x104: acc = a ^ b; zf = !acc; break;                      /* XOR */
            case 0x180: case 0x580:                                         /* STORE, STOREINV */
                if (o1 < 16) {
                    hml_mi_setgpr(m, o1, aop == 0x580 ? ~src : src);
                }
                break;
            default:                                                        /* NOOP e il resto */
                break;
            }
        }
        return 0;
    }
    }
    return -1;
}

/* storia-scritture: le zone, scritte come 0xVA[:LEN], f0xFISICO[:LEN] o vs, separate da /. Ritorna quante. */
typedef struct HmlSwSpec { uint64_t a; uint32_t len; bool fis; } HmlSwSpec;

static int hml_sw_parse(const char *s, HmlSwSpec *out, int max, bool *autovs)
{
    int n = 0;
    *autovs = false;
    while (s && *s && n < max) {
        const char *e = strchr(s, '/');
        size_t l = e ? (size_t)(e - s) : strlen(s);
        char tok[64];
        if (l && l < sizeof(tok)) {
            memcpy(tok, s, l);
            tok[l] = 0;
            if (!strcmp(tok, "vs")) {
                *autovs = true;
            } else {
                char *p = tok, *q;
                bool fis = *p == 'f' || *p == 'F';
                p += fis;
                uint64_t a = strtoull(p, &q, 0);
                uint32_t len = 0x80;
                if (q != p && *q == ':') {
                    len = (uint32_t)strtoul(q + 1, NULL, 0);
                }
                if (q != p) {
                    len = len < 4 ? 4 : len > 256 ? 256 : len;
                    if ((a & 0xFFF) + len > 4096) {
                        len = 4096 - (uint32_t)(a & 0xFFF);
                    }
                    out[n].a = a;
                    out[n].len = len;
                    out[n].fis = fis;
                    n++;
                }
            }
        }
        s = e ? e + 1 : NULL;
    }
    return n;
}
/* FINE-MI */

#define SW_MAXW     12
#define SW_MAXLEN   256
#define SW_RING     8192           /* ultime scritture di comandi e blitter, per cercare chi ha scritto prima */
#define SW_MAXLINES 1600           /* righe «storia scritture» al più */
#define SW_WLINES   80             /* per zona */

typedef struct SwWatch {
    uint64_t va, pa;               /* pa = fisico dell'inizio (0 = non ancora noto) */
    uint32_t len;
    bool fis, autov, have, pend;   /* pend: scritture di render target annunciate, non ancora confrontate */
    bool snap_ok;                  /* snap letto almeno una volta */
    uint64_t lrca;
    uint8_t snap[SW_MAXLEN];
    uint32_t n_cmd, n_blt, n_3d, n_ap, n_out, n_use, n_lines, n_xlate;
    uint32_t n_op[64];
} SwWatch;

typedef struct SwRing {
    uint64_t pa, cmd_va, batch, prim;
    uint32_t h, len, e, v0;
} SwRing;

typedef struct HmlSw {
    int nw, nauto;
    bool autovs;
    SwWatch w[SW_MAXW];
    /* chi sta scrivendo: il comando in corso */
    int e, depth;
    uint64_t batch, cmd_va, prims, submits;
    uint32_t cmd_h;
    SwRing ring[SW_RING];
    uint64_t nring;
    uint32_t lines;
    /* inventario dei comandi MI */
    uint64_t mi[NENGINES][64];
    uint64_t sdi_long, sdi_maxw, srm_touched, srm_n, mi_words, atomic_n, prim_ind, prim_ind_done;
    GHashTable *srm_regs, *lrm_regs;   /* registro -> volte */
    GHashTable *touched;               /* registro -> come l'hanno scritto i comandi (1 LRI, 2 LRM, 4 LRR, 8 MATH) */
    GHashTable *regs;                  /* mi-esegui: i valori dei registri scritti dai comandi */
} HmlSw;

#define SW_SAY(s, ...) do { if ((s)->sw->lines < SW_MAXLINES) { (s)->sw->lines++; SAY(__VA_ARGS__); } } while (0)

static const char *sw_mi_name(uint32_t op)
{
    static const char *const n[64] = {
        [0x00] = "MI_NOOP", [0x01] = "MI_SET_PREDICATE", [0x02] = "MI_USER_INTERRUPT", [0x03] = "MI_WAIT_FOR_EVENT",
        [0x05] = "MI_ARB_CHECK", [0x06] = "MI_RS_CONTROL", [0x07] = "MI_REPORT_HEAD", [0x08] = "MI_ARB_ON_OFF",
        [0x0A] = "MI_BATCH_BUFFER_END", [0x0B] = "MI_SUSPEND_FLUSH", [0x0C] = "MI_PREDICATE",
        [0x0D] = "MI_TOPOLOGY_FILTER", [0x0E] = "MI_SET_APPID", [0x0F] = "MI_RS_CONTEXT",
        [0x12] = "MI_LOAD_SCAN_LINES_INCL", [0x13] = "MI_LOAD_SCAN_LINES_EXCL", [0x14] = "MI_DISPLAY_FLIP",
        [0x18] = "MI_SET_CONTEXT", [0x19] = "MI_URB_CLEAR", [0x1A] = "MI_MATH", [0x1B] = "MI_SEMAPHORE_SIGNAL",
        [0x1C] = "MI_SEMAPHORE_WAIT", [0x1D] = "MI_FORCE_WAKEUP", [0x20] = "MI_STORE_DATA_IMM",
        [0x21] = "MI_STORE_DATA_INDEX", [0x22] = "MI_LOAD_REGISTER_IMM", [0x23] = "MI_UPDATE_GTT",
        [0x24] = "MI_STORE_REGISTER_MEM", [0x26] = "MI_FLUSH_DW", [0x27] = "MI_CLFLUSH",
        [0x28] = "MI_REPORT_PERF_COUNT", [0x29] = "MI_LOAD_REGISTER_MEM", [0x2A] = "MI_LOAD_REGISTER_REG",
        [0x2B] = "MI_RS_STORE_DATA_IMM", [0x2C] = "MI_LOAD_URB_MEM", [0x2D] = "MI_STORE_URB_MEM",
        [0x2E] = "MI_COPY_MEM_MEM", [0x2F] = "MI_ATOMIC", [0x31] = "MI_BATCH_BUFFER_START",
        [0x36] = "MI_CONDITIONAL_BATCH_BUFFER_END",
    };
    return n[op & 0x3F] ? n[op & 0x3F] : "MI_?";
}

/* che cosa fa il simulatore con un comando MI */
static const char *sw_mi_state(HmlSw *w, bool ex, uint32_t op)
{
    (void)w;
    switch (op) {
    case 0x00: case 0x02: case 0x03: case 0x07: case 0x0A: case 0x14: case 0x21: case 0x26: case 0x31: case 0x36:
        return "eseguito";
    case 0x05: case 0x08: case 0x0B:
        return "senza effetto";
    case 0x20: return ex ? "eseguito" : "in parte: al più 2 parole";
    case 0x22: return ex ? "eseguito" : "in parte: solo BCS_SWCTRL e schermo";
    case 0x24: return ex ? "eseguito" : "in parte: valore dai registri MMIO";
    case 0x1A: case 0x29: case 0x2A: case 0x2E: return ex ? "eseguito" : "NON eseguito";
    default: return "NON eseguito";
    }
}

static void sw_hex(char *b, size_t n, const uint8_t *p, uint32_t len)
{
    size_t o = 0;
    b[0] = 0;
    for (uint32_t k = 0; k + 4 <= len && o + 10 < n; k += 4) {
        uint32_t v;
        memcpy(&v, p + k, 4);
        o += snprintf(b + o, n - o, "%s%08x", k ? " " : "", le32_to_cpu(v));
    }
}

/* chi sta scrivendo, in parole */
static void sw_who(HmlSw *w, int how, char *b, size_t n)
{
    uint32_t h = w->cmd_h, t = h >> 29;
    const char *what = how == 3 ? "processore (apertura BAR2)" : how == 2 ? "render target (shader)" :
                       how == 1 ? "disegno 3D" : t == 0 ? sw_mi_name((h >> 23) & 0x3F) : t == 2 ? "blitter" :
                       (h >> 16) == 0x7A00 ? "PIPE_CONTROL" : "comando 3D";
    if (how == 3) {
        snprintf(b, n, "%s", what);
    } else {
        snprintf(b, n, "%s, %s batch %#" PRIx64 " comando %#" PRIx64 " (%08x) disegno n.%" PRIu64 " invio n.%" PRIu64,
                 what, w->e >= 0 && w->e < NENGINES ? eng_name[w->e] : "?", w->batch, w->cmd_va, h, w->prims,
                 w->submits);
    }
}

static void sw_show(HmlIgd *s, int i, const char *why);

static void sw_snap(HmlSw *w, HmlIgd *s, SwWatch *z)
{
    gpu_read(s, z->pa, z->snap, z->len);
}

/* una scrittura della GPU (o del processore attraverso l'apertura) su pa..pa+len: how 0 comando (MI, blitter,
 * PIPE_CONTROL), 1 disegno 3D, 2 render target (prima della scrittura), 3 processore attraverso l'apertura.
 * Chiamata dopo la scrittura, tranne how 2. */
static void sw_write(HmlIgd *s, uint64_t pa, int len, int how)
{
    HmlSw *w = s->sw;
    if (how == 0) {
        SwRing *r = &w->ring[w->nring++ % SW_RING];
        r->pa = pa;
        r->len = len;
        r->cmd_va = w->cmd_va;
        r->batch = w->batch;
        r->prim = w->prims;
        r->h = w->cmd_h;
        r->e = w->e;
        r->v0 = 0;
        gpu_read(s, pa, &r->v0, MIN(len, 4));
    }
    for (int i = 0; i < w->nw; i++) {
        SwWatch *z = &w->w[i];
        if (!z->have || !z->snap_ok || pa >= z->pa + z->len || pa + len <= z->pa) {
            continue;
        }
        uint32_t o0 = pa > z->pa ? (uint32_t)(pa - z->pa) : 0;
        uint32_t o1 = MIN(z->len, (uint32_t)(pa + len - z->pa));
        if (how == 3) {
            z->n_ap++;
        } else if (how >= 1) {
            z->n_3d++;
        } else if ((w->cmd_h >> 29) == 2) {
            z->n_blt++;
        } else {
            z->n_cmd++;
            if ((w->cmd_h >> 29) == 0) {
                z->n_op[(w->cmd_h >> 23) & 0x3F]++;
            }
        }
        char who[200], hex[600];
        sw_who(w, how, who, sizeof(who));
        if (how == 2) {
            if (!z->pend && z->n_lines++ < SW_WLINES) {
                SW_SAY(s, "storia scritture z%d: scrive %s, byte +%#x..+%#x (valori al prossimo confronto)", i, who, o0,
                       o1);
            }
            z->pend = true;
            continue;
        }
        uint8_t old[SW_MAXLEN];
        memcpy(old, z->snap, z->len);
        sw_snap(w, s, z);
        if (z->n_lines++ < SW_WLINES) {
            sw_hex(hex, sizeof(hex), z->snap + (o0 & ~3u), MIN(((o1 + 3) & ~3u) - (o0 & ~3u), 64));
            SW_SAY(s, "storia scritture z%d: scrive %s, byte +%#x..+%#x = %s%s", i, who, o0, o1, hex,
                   memcmp(old, z->snap, z->len) ? "" : " (uguale a prima)");
        }
    }
}

/* confronto: ciò che è cambiato e che la GPU non ha scritto (o render target annunciati) */
static void sw_check(HmlIgd *s, const char *where)
{
    HmlSw *w = s->sw;
    for (int i = 0; i < w->nw; i++) {
        SwWatch *z = &w->w[i];
        if (!z->have) {
            continue;
        }
        uint8_t cur[SW_MAXLEN];
        if (!z->snap_ok) {
            sw_snap(w, s, z);
            z->snap_ok = true;
            if (z->n_lines++ < SW_WLINES) {
                sw_show(s, i, where);
            }
            continue;
        }
        gpu_read(s, z->pa, cur, z->len);
        if (!memcmp(cur, z->snap, z->len)) {
            continue;
        }
        uint32_t a = 0, b = z->len;
        while (a < z->len && cur[a] == z->snap[a]) {
            a++;
        }
        while (b > a && cur[b - 1] == z->snap[b - 1]) {
            b--;
        }
        if (!z->pend) {
            z->n_out++;
        }
        if (z->n_lines++ < SW_WLINES) {
            char hex[600], was[600];
            uint32_t a4 = a & ~3u, l4 = MIN(((b + 3) & ~3u) - a4, 64);
            sw_hex(hex, sizeof(hex), cur + a4, l4);
            sw_hex(was, sizeof(was), z->snap + a4, l4);
            SW_SAY(s, "storia scritture z%d: cambiata %s, visto %s, byte +%#x..+%#x = %s (prima %s)", i,
                   z->pend ? "dai render target" : "FUORI DALLA GPU (processore o altro)", where, a, b, hex, was);
        }
        memcpy(z->snap, cur, z->len);
        z->pend = false;
    }
}

static void sw_show(HmlIgd *s, int i, const char *why)
{
    SwWatch *z = &s->sw->w[i];
    char hex[1200];
    sw_hex(hex, sizeof(hex), z->snap, MIN(z->len, 128));
    SW_SAY(s, "storia scritture z%d: %s va %#" PRIx64 " fisico %#" PRIx64 " lunghezza %#x (contesto %#" PRIx64 "): %s",
           i, why, z->va, z->pa, z->len, z->lrca, hex);
}

/* le scritture di comandi e blitter già fatte (anello) che toccano la zona i */
static void sw_before(HmlIgd *s, int i)
{
    HmlSw *w = s->sw;
    SwWatch *z = &w->w[i];
    uint64_t n = MIN(w->nring, SW_RING);
    int found = 0;
    for (uint64_t k = 0; k < n && found < 12; k++) {
        SwRing *r = &w->ring[(w->nring - 1 - k) % SW_RING];
        if (r->pa < z->pa + z->len && r->pa + r->len > z->pa) {
            found++;
            SW_SAY(s, "storia scritture z%d: prima, %" PRIu64 " scritture fa: %s %s batch %#" PRIx64 " comando %#" PRIx64
                   " (%08x) disegno n.%" PRIu64 ", byte +%#x (%u byte, prima parola %08x)", i, k + 1,
                   (r->h >> 29) == 0 ? sw_mi_name((r->h >> 23) & 0x3F) : (r->h >> 29) == 2 ? "blitter" : "comando 3D",
                   r->e < NENGINES ? eng_name[r->e] : "?", r->batch, r->cmd_va, r->h, r->prim,
                   (unsigned)(r->pa > z->pa ? r->pa - z->pa : 0), r->len, le32_to_cpu(r->v0));
        }
    }
    if (!found) {
        SW_SAY(s, "storia scritture z%d: nessuna scrittura di comandi o blitter fra le ultime %" PRIu64, i, n);
    }
}

/* una zona data come indirizzo della GPU: il fisico nel contesto c */
static void sw_bind(HmlIgd *s, GtCtx *c, int i, const char *why)
{
    SwWatch *z = &s->sw->w[i];
    uint64_t pa;
    if (z->fis || !gt_xlate(s, c, false, z->va, &pa)) {
        return;
    }
    if (z->have && pa == z->pa) {
        return;
    }
    if (z->have) {
        sw_check(s, why);
    }
    z->pa = pa;
    z->lrca = c ? c->lrca : 0;
    z->have = true;
    z->snap_ok = true;
    z->n_xlate++;
    sw_snap(s->sw, s, z);
    if (z->n_lines++ < SW_WLINES) {
        sw_show(s, i, why);
    }
    sw_before(s, i);
}

/* una scrittura di un comando all'indirizzo della GPU va (PPGTT): le zone date così, non ancora tradotte */
static void sw_va(HmlIgd *s, GtCtx *c, bool ggtt, uint64_t va, int len)
{
    HmlSw *w = s->sw;
    for (int i = 0; i < w->nw && !ggtt && c; i++) {
        SwWatch *z = &w->w[i];
        if (!z->fis && !z->have && va < z->va + z->len && va + len > z->va) {
            sw_bind(s, c, i, "tradotta da una scrittura di un comando");
        }
    }
}

/* 3DSTATE_CONSTANT_VS (vs true) o _PS: d = il comando (11 parole) */
static void sw_const(HmlIgd *s, GtCtx *c, const uint32_t *d, bool vs)
{
    HmlSw *w = s->sw;
    int reg = 0;
    for (int b = 0; b < 4; b++) {
        uint32_t rl = b == 0 ? d[1] & 0xFFFF : b == 1 ? d[1] >> 16 : b == 2 ? d[2] & 0xFFFF : d[2] >> 16;
        uint64_t p = ((uint64_t)d[4 + 2 * b] << 32 | d[3 + 2 * b]) & 0xFFFFFFFFFFE0ull, pp;
        if (!rl) {
            continue;
        }
        bool okp = p && gt_xlate(s, c, false, p, &pp);
        for (int i = 0; i < w->nw; i++) {
            SwWatch *z = &w->w[i];
            uint64_t blen = 32ull * rl;
            if (!z->fis && z->va < p + blen && z->va + z->len > p) {
                sw_bind(s, c, i, vs ? "tradotta da 3DSTATE_CONSTANT_VS" : "tradotta da 3DSTATE_CONSTANT_PS");
            }
            if (!z->have || !okp || pp >= z->pa + z->len || pp + blen <= z->pa ||
                (pp & ~0xFFFull) != (z->pa & ~0xFFFull)) {
                continue;
            }
            char where[160];
            snprintf(where, sizeof(where), "a 3DSTATE_CONSTANT_%s del comando %#" PRIx64 " disegno n.%" PRIu64,
                     vs ? "VS" : "PS", w->cmd_va, w->prims);
            sw_check(s, where);
            z->n_use++;
            if (z->n_use <= 24 && z->n_lines++ < SW_WLINES) {
                char hex[1200];
                int64_t off = (int64_t)z->pa - (int64_t)pp;
                sw_hex(hex, sizeof(hex), z->snap, MIN(z->len, 128));
                SW_SAY(s, "storia scritture z%d: usata da 3DSTATE_CONSTANT_%s buffer %d (%u registri da %#" PRIx64
                       ", la zona da +%#" PRIx64 " del buffer = registro %" PRId64 " delle costanti) comando %#" PRIx64
                       " batch %#" PRIx64 " disegno n.%" PRIu64 ": %s", i, vs ? "VS" : "PS", b, rl, p,
                       (uint64_t)(off > 0 ? off : 0), reg + off / 32, w->cmd_va, w->batch, w->prims, hex);
            }
        }
        reg += rl;
    }
}

/* storia-scritture=vs: le costanti del VS di un disegno di un PS seguito diventano zone */
static void sw_auto_vs(HmlIgd *s, GtCtx *c, const uint32_t *cs)
{
    HmlSw *w = s->sw;
    if (!w || !w->autovs) {
        return;
    }
    for (int b = 0; b < 4 && w->nauto < 8 && w->nw < SW_MAXW; b++) {
        uint32_t rl = b == 0 ? cs[1] & 0xFFFF : b == 1 ? cs[1] >> 16 : b == 2 ? cs[2] & 0xFFFF : cs[2] >> 16;
        uint64_t p = ((uint64_t)cs[4 + 2 * b] << 32 | cs[3 + 2 * b]) & 0xFFFFFFFFFFE0ull;
        if (!rl || !p) {
            continue;
        }
        bool dup = false;
        for (int i = 0; i < w->nw; i++) {
            dup |= !w->w[i].fis && w->w[i].va == p;
        }
        if (dup) {
            continue;
        }
        SwWatch *z = &w->w[w->nw];
        memset(z, 0, sizeof(*z));
        z->va = p;
        z->len = MIN(MIN(32u * rl, (uint32_t)SW_MAXLEN), 4096u - (uint32_t)(p & 0xFFF));
        z->autov = true;
        w->nw++;
        w->nauto++;
        s->sw_zones = true;
        SW_SAY(s, "storia scritture z%d: zona automatica, buffer %d delle costanti del VS (%u registri) al disegno n.%"
               PRIu64 " comando %#" PRIx64 " batch %#" PRIx64, w->nw - 1, b, rl, w->prims, w->cmd_va, w->batch);
        sw_bind(s, c, w->nw - 1, "al disegno del PS seguito");
    }
}

/* inizio (end false) e fine di un invio */
static void sw_ctx(HmlIgd *s, GtCtx *c, bool end)
{
    HmlSw *w = s->sw;
    char where[96];
    if (!end) {
        w->submits++;
    }
    snprintf(where, sizeof(where), "%s dell'invio n.%" PRIu64 " (%s, contesto %#" PRIx64 ")", end ? "alla fine" :
             "all'inizio", w->submits, eng_name[c->e], c->lrca);
    sw_check(s, where);
}

/* --- registri dei comandi MI ------------------------------------------------------------------------------- */
typedef struct SwMiCtx { HmlIgd *s; GtCtx *c; } SwMiCtx;

static uint32_t sw_reg_rd(void *o, uint32_t reg)
{
    HmlIgd *s = ((SwMiCtx *)o)->s;
    gpointer v;
    if (s->sw->regs && g_hash_table_lookup_extended(s->sw->regs, GUINT_TO_POINTER(reg + 1), NULL, &v)) {
        return GPOINTER_TO_UINT(v);
    }
    return reg_read_raw(s, reg);
}

/* un registro come lo vedono i comandi: scritto da un comando (mi-esegui) o quello dei registri MMIO */
static uint32_t sw_reg(HmlIgd *s, uint32_t reg)
{
    gpointer v;
    if (s->mi_exec && g_hash_table_lookup_extended(s->sw->regs, GUINT_TO_POINTER(reg + 1), NULL, &v)) {
        return GPOINTER_TO_UINT(v);
    }
    return reg_read_raw(s, reg);
}

static void sw_touch(HmlSw *w, uint32_t reg, int how)
{
    gpointer k = GUINT_TO_POINTER(reg + 1);
    g_hash_table_insert(w->touched, k, GUINT_TO_POINTER(GPOINTER_TO_UINT(g_hash_table_lookup(w->touched, k)) | how));
}

static void sw_reg_wr(void *o, uint32_t reg, uint32_t v, int how)
{
    HmlIgd *s = ((SwMiCtx *)o)->s;
    sw_touch(s->sw, reg, how);
    g_hash_table_insert(s->sw->regs, GUINT_TO_POINTER(reg + 1), GUINT_TO_POINTER(v));
}

static bool sw_mem_rd(void *o, bool ggtt, uint64_t a, uint32_t *v)
{
    SwMiCtx *m = o;
    uint32_t x = 0;
    bool ok = gt_mem(m->s, m->c, ggtt, a, &x, 4, false);
    *v = le32_to_cpu(x);
    return ok;
}

static bool sw_mem_wr(void *o, bool ggtt, uint64_t a, uint32_t v)
{
    SwMiCtx *m = o;
    uint32_t x = cpu_to_le32(v);
    return gt_mem(m->s, m->c, ggtt, a, &x, 4, true);
}

static void sw_count(GHashTable *t, uint32_t reg)
{
    gpointer k = GUINT_TO_POINTER(reg + 1);
    g_hash_table_insert(t, k, GUINT_TO_POINTER(GPOINTER_TO_UINT(g_hash_table_lookup(t, k)) + 1));
}

/* conteggi di un comando MI (sempre, con s->sw); d = le prime 16 parole */
static void sw_mi_seen(HmlIgd *s, int e, const uint32_t *d, uint32_t len)
{
    HmlSw *w = s->sw;
    uint32_t op = (d[0] >> 23) & 0x3F;
    w->mi[e][op]++;
    switch (op) {
    case 0x20:
        if (len > 5) {
            w->sdi_long++;
        }
        w->sdi_maxw = MAX(w->sdi_maxw, (uint64_t)(len - 3));
        break;
    case 0x22:
        if (!s->mi_exec) {
            for (uint32_t k = 1; k + 1 < MIN(len, 16u); k += 2) {
                sw_touch(w, d[k] & 0x7FFFFC, 1);
            }
        }
        break;
    case 0x24: {
        uint32_t reg = d[1] & 0x7FFFFC;
        w->srm_n++;
        sw_count(w->srm_regs, reg);
        if (g_hash_table_contains(w->touched, GUINT_TO_POINTER(reg + 1))) {
            w->srm_touched++;
        }
        break;
    }
    case 0x29:
        sw_count(w->lrm_regs, d[1] & 0x7FFFFC);
        if (!s->mi_exec) {
            sw_touch(w, d[1] & 0x7FFFFC, 2);
        }
        break;
    case 0x2A:
        if (!s->mi_exec) {
            sw_touch(w, d[2] & 0x7FFFFC, 4);
        }
        break;
    case 0x1A:
        if (!s->mi_exec) {
            sw_touch(w, eng_base[e] + 0x600, 8);
        }
        break;
    case 0x2F:
        w->atomic_n++;
        break;
    }
}

/* mi-esegui=on: esegue il comando MI d (tutte le parole, len) */
static void sw_mi_run(HmlIgd *s, GtCtx *c, const uint32_t *d, uint32_t len)
{
    SwMiCtx o = { s, c };
    HmlMi m = { &o, eng_base[c->e], sw_reg_rd, sw_reg_wr, sw_mem_rd, sw_mem_wr };
    int n = hml_mi_exec(&m, d, len);
    if (n > 0) {
        s->sw->mi_words += n;
    }
}

static gint sw_by_count(gconstpointer a, gconstpointer b)
{
    const uint64_t *x = a, *y = b;
    return x[1] < y[1] ? 1 : x[1] > y[1] ? -1 : 0;
}

static void sw_top(HmlSw *w, GHashTable *t, GString *g, int max)
{
    guint n = g_hash_table_size(t), i = 0;
    if (!n) {
        g_string_append(g, " nessuno");
        return;
    }
    uint64_t *a = g_new(uint64_t, 2 * n);
    GHashTableIter it;
    gpointer k, v;
    g_hash_table_iter_init(&it, t);
    while (g_hash_table_iter_next(&it, &k, &v)) {
        a[2 * i] = GPOINTER_TO_UINT(k) - 1;
        a[2 * i + 1] = GPOINTER_TO_UINT(v);
        i++;
    }
    qsort(a, n, 16, sw_by_count);
    for (i = 0; i < n && (int)i < max; i++) {
        guint how = GPOINTER_TO_UINT(g_hash_table_lookup(w->touched, GUINT_TO_POINTER(a[2 * i] + 1)));
        g_string_append_printf(g, " %05" PRIx64 "=%" PRIu64 "%s%s%s%s", a[2 * i], a[2 * i + 1], how & 1 ? "(LRI)" : "",
                               how & 2 ? "(LRM)" : "", how & 4 ? "(LRR)" : "", how & 8 ? "(MATH)" : "");
    }
    if (n > (guint)max) {
        g_string_append_printf(g, " e altri %u", n - max);
    }
    g_free(a);
}

static void sw_report(HmlIgd *s, unsigned secs)
{
    HmlSw *w = s->sw;
    for (int e = 0; e < NENGINES; e++) {
        GString *g = g_string_new(NULL);
        uint64_t tot = 0;
        for (int op = 0; op < 64; op++) {
            if (w->mi[e][op]) {
                tot += w->mi[e][op];
                g_string_append_printf(g, " %s(%x)=%" PRIu64 "[%s]", sw_mi_name(op), op, w->mi[e][op],
                                       sw_mi_state(w, s->mi_exec, op));
            }
        }
        if (tot) {
            SAY("gt comandi MI %us %s: tutti i comandi MI visti (%" PRIu64 "):%s", secs, eng_name[e], tot, g->str);
        }
        g_string_free(g, true);
    }
    GString *g = g_string_new(NULL);
    g_string_append_printf(g, "MI_STORE_DATA_IMM con più di 2 parole=%" PRIu64 " (al più %" PRIu64 " parole); "
                           "MI_STORE_REGISTER_MEM=%" PRIu64 ", di registri scritti prima da comandi=%" PRIu64
                           "; MI_ATOMIC=%" PRIu64 "; parole scritte da mi-esegui=%" PRIu64 "; 3DPRIMITIVE indiretti=%"
                           PRIu64 " (con i parametri dai registri: %" PRIu64 "); registri salvati:",
                           w->sdi_long, w->sdi_maxw, w->srm_n, w->srm_touched, w->atomic_n, w->mi_words, w->prim_ind,
                           w->prim_ind_done);
    sw_top(w, w->srm_regs, g, 12);
    g_string_append(g, "; registri caricati da MI_LOAD_REGISTER_MEM:");
    sw_top(w, w->lrm_regs, g, 8);
    SAY("gt comandi MI %us: %s", secs, g->str);
    g_string_free(g, true);
    /* la GGTT nella finestra della memoria riservata: con cfl e skl l'apertura lì è sempre la memoria riservata */
    uint64_t base = pci_get_long(PCI_DEVICE(s)->config + 0x5C) & 0xFFF00000u, n = s->stolen_size / 4096, other = 0,
             first = ~0ull;
    for (uint64_t p = 0; p < n && p < GTT_ENTRIES; p++) {
        uint64_t e = s->gtt[p];
        if ((e & 1) && (e & 0x7FFFFFF000ull) != base + p * 4096) {
            other++;
            first = MIN(first, p);
        }
    }
    SAY("gt comandi MI %us: GGTT nei primi %" PRIu64 " MB (memoria riservata nell'apertura%s): voci che puntano altrove=%"
        PRIu64 "%s", secs, s->stolen_size >> 20, s->kbl ? ", kbl: a pezzi" : ", cfl/skl: sempre la memoria riservata",
        other, other ? " (il processore che scrive lì attraverso l'apertura non arriva alla pagina della GPU)" : "");
    if (other) {
        SAY("gt comandi MI %us: la prima voce così: %#" PRIx64 " -> %#" PRIx64, secs, first * 4096,
            (uint64_t)(s->gtt[first] & 0x7FFFFFF000ull));
    }
    for (int i = 0; i < w->nw; i++) {
        SwWatch *z = &w->w[i];
        GString *o = g_string_new(NULL);
        for (int op = 0; op < 64; op++) {
            if (z->n_op[op]) {
                g_string_append_printf(o, " %s=%u", sw_mi_name(op), z->n_op[op]);
            }
        }
        char hex[1200] = "";
        if (z->have) {
            uint8_t cur[SW_MAXLEN];
            gpu_read(s, z->pa, cur, z->len);
            sw_hex(hex, sizeof(hex), cur, MIN(z->len, 128));
        }
        SAY("storia scritture %us: z%d%s va %#" PRIx64 " fisico %#" PRIx64 " (%u traduzioni): comandi %u%s, blitter %u, "
            "disegni 3D %u, processore dall'apertura %u, cambi fuori dalla GPU %u, usi da 3DSTATE_CONSTANT %u; ora: %s",
            secs, i, z->autov ? " (automatica)" : z->fis ? " (fisico)" : "", z->va, z->pa, z->n_xlate, z->n_cmd, o->str,
            z->n_blt, z->n_3d, z->n_ap, z->n_out, z->n_use, z->have ? hex : "non ancora vista");
        g_string_free(o, true);
    }
}

static void sw_init(HmlIgd *s)
{
    HmlSw *w = s->sw = g_new0(HmlSw, 1);
    HmlSwSpec sp[SW_MAXW];
    int n = hml_sw_parse(s->sw_spec, sp, SW_MAXW, &w->autovs);
    for (int i = 0; i < n; i++) {
        SwWatch *z = &w->w[i];
        z->len = sp[i].len;
        z->fis = sp[i].fis;
        if (z->fis) {
            z->pa = sp[i].a;
            z->have = true;
        } else {
            z->va = sp[i].a;
        }
    }
    w->nw = n;
    w->e = -1;
    s->sw_zones = n > 0;
    s->sw_live = n > 0 || w->autovs;
    w->srm_regs = g_hash_table_new(g_direct_hash, g_direct_equal);
    w->lrm_regs = g_hash_table_new(g_direct_hash, g_direct_equal);
    w->touched = g_hash_table_new(g_direct_hash, g_direct_equal);
    w->regs = g_hash_table_new(g_direct_hash, g_direct_equal);
    if (s->sw_spec || s->mi_exec) {
        SAY("storia scritture: %d zone%s, mi-esegui=%s", n, w->autovs ? " e le costanti del VS dei PS seguiti" : "",
            s->mi_exec ? "on" : "off");
    }
}
