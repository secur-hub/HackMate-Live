/*
 * hml-igd: inventario dei comandi e blitter vero (F9). Incluso da hml-igd.c subito prima di gt_run.
 *
 * inventario=on (spento di base): conta per ogni motore i tipi di comando ricevuti (MI_*, XY_*_BLT, 3DSTATE_*,
 * 3DPRIMITIVE, GPGPU_WALKER, PIPE_CONTROL...) e scrive, solo come numeri, le superfici usate: per i blit destinazione
 * e sorgente, per i disegni e i lavori di calcolo i kernel (indirizzo, lunghezza, impronta FNV-1a, mai i byte) e le
 * superfici della binding table (tipo, formato, dimensioni, passo, tiling, indirizzo). Ogni superficie è confrontata con
 * le immagini date al piano dello schermo (PLANE_SURF): se è la stessa memoria la riga dice «SCHERMO». Righe «inv ...».
 *
 * blitter=on (spento di base): il motore bcs (o chiunque li mandi) esegue davvero XY_SRC_COPY_BLT, XY_FAST_COPY_BLT e
 * XY_COLOR_BLT nella memoria vera della macchina (GGTT o PPGTT del contesto), con tiling lineare, X e Y (legacy; per
 * XY_SRC_COPY_BLT il tiling Y si accende con BCS_SWCTRL 0x22200 come in i915). Yf e Ys non sono fatti: si contano.
 * Riferimenti: PRM pubblico Skylake volume 2a (comandi BLT, RENDER_SURFACE_STATE, 3DSTATE_*), i915
 * (gt/intel_gpu_commands.h, XY_SRC_COPY_BLT_CMD e XY_COLOR_BLT_CMD a 64 bit) e IGT (igt_blitter_fast_copy__raw).
 */

#define INV_MAX_LINES   4000       /* righe «inv» scritte al massimo (i riepiloghi periodici non contano) */
#define INV_MAX_PLANES  8          /* immagini del piano dello schermo ricordate */
#define INV_BT_MAX      8          /* voci della binding table guardate */

typedef struct InvPlane {
    uint32_t gaddr;                /* indirizzo GGTT dato al piano */
    uint32_t npages;
    uint64_t *phys;                /* pagine fisiche, in ordine crescente (per la ricerca) */
} InvPlane;

typedef struct InvState {          /* stato 3D e media di un motore, come lo lasciano i comandi */
    uint64_t sba_general, sba_surface, sba_dynamic, sba_instr, bt_pool;
    bool bt_pool_on;
    uint32_t bt_ps, bt_vs;
    uint64_t ksp_ps, ksp_vs;
    uint32_t ps_dw[12];
    uint64_t vb_addr;
    uint32_t vb_dw0, vb_size;
    uint32_t ve[5];
    uint32_t topology;
    uint32_t idd_len, idd_off;
    uint32_t drawrect[2];
    uint32_t blend_ptr, cc_ptr, sampler_ps;
    uint32_t pipeline;
} InvState;

static void inv_sayf(HmlIgd *s, const char *fmt, ...) G_GNUC_PRINTF(2, 3);
static void inv_sayf(HmlIgd *s, const char *fmt, ...)
{
    va_list ap;
    if (s->inv_lines >= INV_MAX_LINES) {
        return;
    }
    s->inv_lines++;
    fputs("hml-igd: inv ", stderr);
    va_start(ap, fmt);
    vfprintf(stderr, fmt, ap);
    va_end(ap);
    fputc('\n', stderr);
}

static uint64_t inv_fnv(uint64_t h, const void *p, size_t n)
{
    const uint8_t *b = p;
    for (size_t i = 0; i < n; i++) {
        h = (h ^ b[i]) * 1099511628211ull;
    }
    return h;
}
#define INV_FNV0 14695981039346656037ull

/* una firma vista per la prima volta? (per scrivere una riga sola per ogni blit, disegno o kernel diverso) */
static bool inv_first(HmlIgd *s, uint64_t key)
{
    if (g_hash_table_size(s->inv_seen) >= 200000 || g_hash_table_contains(s->inv_seen, &key)) {
        return false;
    }
    uint64_t *k = g_new(uint64_t, 1);
    *k = key;
    g_hash_table_add(s->inv_seen, k);
    return true;
}

static const char *inv_name(uint32_t key)
{
    static const struct { uint32_t k; const char *n; } t[] = {
        { 0x10000, "MI_NOOP" }, { 0x10002, "MI_USER_INTERRUPT" }, { 0x10003, "MI_WAIT_FOR_EVENT" },
        { 0x10005, "MI_ARB_CHECK" }, { 0x10007, "MI_REPORT_HEAD" }, { 0x10008, "MI_ARB_ON_OFF" },
        { 0x1000A, "MI_BATCH_BUFFER_END" }, { 0x1000B, "MI_SUSPEND_FLUSH" }, { 0x1000C, "MI_PREDICATE" },
        { 0x1000D, "MI_TOPOLOGY_FILTER" }, { 0x10014, "MI_DISPLAY_FLIP" }, { 0x10018, "MI_SET_CONTEXT" },
        { 0x1001A, "MI_MATH" }, { 0x1001B, "MI_SEMAPHORE_SIGNAL" }, { 0x1001C, "MI_SEMAPHORE_WAIT" },
        { 0x1001D, "MI_FORCE_WAKEUP" }, { 0x10020, "MI_STORE_DATA_IMM" }, { 0x10021, "MI_STORE_DATA_INDEX" },
        { 0x10022, "MI_LOAD_REGISTER_IMM" }, { 0x10023, "MI_UPDATE_GTT" }, { 0x10024, "MI_STORE_REGISTER_MEM" },
        { 0x10026, "MI_FLUSH_DW" }, { 0x10027, "MI_CLFLUSH" }, { 0x10028, "MI_REPORT_PERF_COUNT" },
        { 0x10029, "MI_LOAD_REGISTER_MEM" }, { 0x1002A, "MI_LOAD_REGISTER_REG" }, { 0x1002B, "MI_RS_STORE_DATA_IMM" },
        { 0x1002C, "MI_LOAD_URB_MEM" }, { 0x1002D, "MI_STORE_URB_MEM" }, { 0x1002E, "MI_COPY_MEM_MEM" },
        { 0x1002F, "MI_ATOMIC" }, { 0x10031, "MI_BATCH_BUFFER_START" }, { 0x10036, "MI_CONDITIONAL_BATCH_BUFFER_END" },
        { 0x20001, "XY_SETUP_BLT" }, { 0x20003, "XY_SETUP_CLIP_BLT" }, { 0x20011, "XY_SETUP_MONO_PATTERN_SL_BLT" },
        { 0x20024, "XY_PIXEL_BLT" }, { 0x20025, "XY_SCANLINES_BLT" }, { 0x20026, "XY_TEXT_BLT" },
        { 0x20031, "XY_TEXT_IMMEDIATE_BLT" }, { 0x20040, "COLOR_BLT" }, { 0x20042, "XY_FAST_COPY_BLT" },
        { 0x20043, "SRC_COPY_BLT" }, { 0x20050, "XY_COLOR_BLT" }, { 0x20051, "XY_PAT_BLT" },
        { 0x20052, "XY_MONO_PAT_BLT" }, { 0x20053, "XY_SRC_COPY_BLT" }, { 0x20054, "XY_MONO_SRC_COPY_BLT" },
        { 0x20055, "XY_FULL_BLT" }, { 0x20056, "XY_FULL_MONO_SRC_BLT" }, { 0x20057, "XY_FULL_MONO_PATTERN_BLT" },
        { 0x20058, "XY_FULL_MONO_PATTERN_MONO_SRC_BLT" }, { 0x20071, "XY_MONO_SRC_COPY_IMMEDIATE_BLT" },
        { 0x20072, "XY_PAT_BLT_IMMEDIATE" }, { 0x20073, "XY_SRC_COPY_CHROMA_BLT" },
        { 0x6101, "STATE_BASE_ADDRESS" }, { 0x6102, "STATE_SIP" }, { 0x6904, "PIPELINE_SELECT" },
        { 0x7000, "MEDIA_VFE_STATE" }, { 0x7001, "MEDIA_CURBE_LOAD" }, { 0x7002, "MEDIA_INTERFACE_DESCRIPTOR_LOAD" },
        { 0x7004, "MEDIA_STATE_FLUSH" }, { 0x7100, "MEDIA_OBJECT" }, { 0x7102, "MEDIA_OBJECT_PRT" },
        { 0x7103, "MEDIA_OBJECT_WALKER" }, { 0x7105, "GPGPU_WALKER" }, { 0x7A00, "PIPE_CONTROL" },
        { 0x7B00, "3DPRIMITIVE" }, { 0x7800, "3DSTATE_PIPELINED_POINTERS?" }, { 0x7801, "3DSTATE_BINDING_TABLE_POINTERS?" },
        { 0x7804, "3DSTATE_CLIP_LEGACY?" }, { 0x7805, "3DSTATE_DEPTH_BUFFER?" },
        { 0x7808, "3DSTATE_VERTEX_BUFFERS" }, { 0x7809, "3DSTATE_VERTEX_ELEMENTS" }, { 0x780A, "3DSTATE_INDEX_BUFFER" },
        { 0x780B, "3DSTATE_VF_STATISTICS" }, { 0x780C, "3DSTATE_VF" }, { 0x780D, "3DSTATE_VIEWPORT_STATE_POINTERS" },
        { 0x780E, "3DSTATE_CC_STATE_POINTERS" }, { 0x7810, "3DSTATE_VS" }, { 0x7811, "3DSTATE_GS" },
        { 0x7812, "3DSTATE_CLIP" }, { 0x7813, "3DSTATE_SF" }, { 0x7814, "3DSTATE_WM" },
        { 0x7815, "3DSTATE_CONSTANT_VS" }, { 0x7816, "3DSTATE_CONSTANT_GS" }, { 0x7817, "3DSTATE_CONSTANT_PS" },
        { 0x7818, "3DSTATE_SAMPLE_MASK" }, { 0x7819, "3DSTATE_CONSTANT_HS" }, { 0x781A, "3DSTATE_CONSTANT_DS" },
        { 0x781B, "3DSTATE_HS" }, { 0x781C, "3DSTATE_TE" }, { 0x781D, "3DSTATE_DS" },
        { 0x781E, "3DSTATE_STREAMOUT" }, { 0x781F, "3DSTATE_SBE" }, { 0x7820, "3DSTATE_PS" },
        { 0x7821, "3DSTATE_VIEWPORT_STATE_POINTERS_SF_CLIP" }, { 0x7823, "3DSTATE_VIEWPORT_STATE_POINTERS_CC" },
        { 0x7824, "3DSTATE_BLEND_STATE_POINTERS" }, { 0x7825, "3DSTATE_DEPTH_STENCIL_STATE_POINTERS" },
        { 0x7826, "3DSTATE_BINDING_TABLE_POINTERS_VS" }, { 0x7827, "3DSTATE_BINDING_TABLE_POINTERS_HS" },
        { 0x7828, "3DSTATE_BINDING_TABLE_POINTERS_DS" }, { 0x7829, "3DSTATE_BINDING_TABLE_POINTERS_GS" },
        { 0x782A, "3DSTATE_BINDING_TABLE_POINTERS_PS" }, { 0x782B, "3DSTATE_SAMPLER_STATE_POINTERS_VS" },
        { 0x782F, "3DSTATE_SAMPLER_STATE_POINTERS_PS" }, { 0x7830, "3DSTATE_URB_VS" }, { 0x7831, "3DSTATE_URB_HS" },
        { 0x7832, "3DSTATE_URB_DS" }, { 0x7833, "3DSTATE_URB_GS" }, { 0x7848, "3DSTATE_VF_INSTANCING" },
        { 0x7849, "3DSTATE_VF_SGVS" }, { 0x784A, "3DSTATE_VF_TOPOLOGY" }, { 0x784B, "3DSTATE_WM_CHROMAKEY" },
        { 0x784C, "3DSTATE_PS_BLEND" }, { 0x784D, "3DSTATE_WM_DEPTH_STENCIL" }, { 0x784E, "3DSTATE_PS_EXTRA" },
        { 0x784F, "3DSTATE_RASTER" }, { 0x7850, "3DSTATE_SBE_SWIZ" }, { 0x7851, "3DSTATE_WM_HZ_OP" },
        { 0x7852, "3DSTATE_?7852" }, { 0x7900, "3DSTATE_DRAWING_RECTANGLE" }, { 0x7904, "3DSTATE_CLEAR_PARAMS?" },
        { 0x7905, "3DSTATE_DEPTH_BUFFER" }, { 0x7906, "3DSTATE_STENCIL_BUFFER" }, { 0x7907, "3DSTATE_HIER_DEPTH_BUFFER" },
        { 0x790A, "3DSTATE_POLY_STIPPLE_OFFSET" }, { 0x790D, "3DSTATE_MULTISAMPLE" }, { 0x790E, "3DSTATE_SAMPLE_PATTERN?" },
        { 0x7910, "3DSTATE_CLEAR_PARAMS" }, { 0x7912, "3DSTATE_PUSH_CONSTANT_ALLOC_VS" },
        { 0x7916, "3DSTATE_PUSH_CONSTANT_ALLOC_PS" }, { 0x7919, "3DSTATE_BINDING_TABLE_POOL_ALLOC" },
        { 0x791C, "3DSTATE_SAMPLE_PATTERN" },
    };
    for (size_t i = 0; i < ARRAY_SIZE(t); i++) {
        if (t[i].k == key) {
            return t[i].n;
        }
    }
    return "?";
}

static uint32_t inv_key(uint32_t h)
{
    uint32_t type = h >> 29;
    return type == 0 ? 0x10000 | ((h >> 23) & 0x3F) : type == 2 ? 0x20000 | ((h >> 22) & 0x7F) :
           type == 3 ? h >> 16 : 0x40000 | (h >> 29);
}

static void inv_count(HmlIgd *s, int e, uint32_t h)
{
    gpointer k = GUINT_TO_POINTER(inv_key(h) + 1);
    g_hash_table_insert(s->inv_cmds[e], k, GUINT_TO_POINTER(GPOINTER_TO_UINT(g_hash_table_lookup(s->inv_cmds[e], k)) + 1));
}

/* --- le immagini del piano dello schermo, per riconoscerle quando un motore le scrive ------------------------ */
static int inv_cmp64(const void *a, const void *b)
{
    uint64_t x = *(const uint64_t *)a, y = *(const uint64_t *)b;
    return x < y ? -1 : x > y;
}

static void inv_plane_add(HmlIgd *s, int p, uint32_t gaddr)
{
    gaddr &= ~0xFFFu;
    for (int i = 0; i < s->inv_nplanes; i++) {
        if (s->inv_planes[i].gaddr == gaddr) {
            return;
        }
    }
    uint32_t src = R(s, PIPESRC(p)), h = (src & 0x1fff) + 1, ctl = R(s, PLANE_CTL(p));
    int tiling = (ctl >> 10) & 7;
    uint32_t stride = (R(s, PLANE_STRIDE(p)) & 0x3ff) * (tiling == 1 ? 512 : tiling >= 4 ? 128 : 64);
    uint64_t bytes = (uint64_t)stride * (h + 32);
    if (bytes < 4096 || bytes > 64 * MiB) {
        bytes = 8 * MiB;
    }
    InvPlane *pl = &s->inv_planes[s->inv_nplanes < INV_MAX_PLANES ? s->inv_nplanes++ : (s->inv_plane_next++ % INV_MAX_PLANES)];
    g_free(pl->phys);
    pl->gaddr = gaddr;
    pl->npages = 0;
    pl->phys = g_new(uint64_t, bytes / 4096 + 1);
    for (uint64_t o = 0; o < bytes; o += 4096) {
        uint64_t ph;
        if (ggtt_phys(s, gaddr + o, &ph)) {
            pl->phys[pl->npages++] = ph & ~0xFFFull;
        }
    }
    qsort(pl->phys, pl->npages, 8, inv_cmp64);
    inv_sayf(s, "piano: immagine %#x della pipe %c, %u pagine nella GGTT (%u x %u righe, passo %u, tiling %d, formato %u)",
             gaddr, 'A' + p, pl->npages, ((src >> 16) & 0x1fff) + 1, h, stride, tiling, (ctl >> 24) & 0xF);
}

/* la pagina fisica ph è di un'immagine dello schermo? */
static const InvPlane *inv_screen(HmlIgd *s, uint64_t ph)
{
    ph &= ~0xFFFull;
    for (int i = 0; i < s->inv_nplanes; i++) {
        const InvPlane *pl = &s->inv_planes[i];
        if (pl->npages && bsearch(&ph, pl->phys, pl->npages, 8, inv_cmp64)) {
            return pl;
        }
    }
    return NULL;
}

/* «fis 0x...» e, se è memoria dello schermo, « SCHERMO(immagine 0x...)» */
static void inv_where(HmlIgd *s, GtCtx *c, bool g, uint64_t va, char *out, size_t n, bool *screen)
{
    uint64_t pa;
    if (!gt_xlate(s, c, g, va, &pa)) {
        snprintf(out, n, "non mappato");
        return;
    }
    const InvPlane *pl = inv_screen(s, pa);
    if (pl && screen) {
        *screen = true;
    }
    if (pl) {
        snprintf(out, n, "fis %#" PRIx64 " SCHERMO(immagine %#x)", pa, pl->gaddr);
    } else {
        snprintf(out, n, "fis %#" PRIx64, pa);
    }
}

/* --- blitter ----------------------------------------------------------------------------------------------- */
enum { BT_LIN, BT_X, BT_Y, BT_YF, BT_YS };
static const char *const blt_tname[] = { "lineare", "X", "Y", "Yf", "Ys" };

#ifdef HML_EU
static void eu_sup_blit(HmlIgd *s, GtCtx *c, bool g, uint64_t base, int w, int h, uint32_t fill, bool color,
                        const char *why, uint64_t dpitch, int dtile, uint64_t src, uint64_t spitch, int sy, int sh);
#endif

typedef struct BltSurf {
    uint64_t base;
    int64_t pitch;                 /* byte */
    int tiling, cpp;
} BltSurf;

typedef struct BltPage {
    bool ok, dirty;
    uint8_t data[4096];
} BltPage;

typedef struct BltCache {
    HmlIgd *s;
    GtCtx *c;
    bool g;
    GHashTable *pages;             /* pagina della GPU -> BltPage */
    uint64_t last_va;
    BltPage *last;
} BltCache;

static int64_t blt_off(const BltSurf *b, int x, int y)
{
    int64_t xb = (int64_t)x * b->cpp;
    switch (b->tiling) {
    case BT_X:
        return ((int64_t)(y / 8) * (b->pitch / 512) + xb / 512) * 4096 + (y % 8) * 512 + xb % 512;
    case BT_Y:
        return ((int64_t)(y / 32) * (b->pitch / 128) + xb / 128) * 4096 + ((xb % 128) / 16) * 512 + (y % 32) * 16 +
               xb % 16;
    default:
        return (int64_t)y * b->pitch + xb;
    }
}

static BltPage *blt_page(BltCache *bc, uint64_t va)
{
    va &= ~0xFFFull;
    if (bc->last && bc->last_va == va) {
        return bc->last;
    }
    BltPage *p = g_hash_table_lookup(bc->pages, &va);
    if (!p) {
        uint64_t *k = g_new(uint64_t, 1);
        *k = va;
        p = g_new0(BltPage, 1);
        p->ok = gt_mem(bc->s, bc->c, bc->g, va, p->data, 4096, false);
        g_hash_table_insert(bc->pages, k, p);
    }
    bc->last_va = va;
    bc->last = p;
    return p;
}

static void blt_flush(BltCache *bc)
{
    GHashTableIter it;
    gpointer k, v;
    g_hash_table_iter_init(&it, bc->pages);
    while (g_hash_table_iter_next(&it, &k, &v)) {
        BltPage *p = v;
        if (p->ok && p->dirty) {
            gt_mem(bc->s, bc->c, bc->g, *(uint64_t *)k, p->data, 4096, true);
        }
    }
    g_hash_table_destroy(bc->pages);
}

static void blt_px(BltCache *bc, const BltSurf *b, int x, int y, uint8_t *px, bool write, uint32_t mask32)
{
    uint64_t va = b->base + blt_off(b, x, y);
    BltPage *p = blt_page(bc, va);
    uint8_t *m = p->data + (va & 0xFFF);
    if (!write) {
        memcpy(px, m, b->cpp);
        return;
    }
    if (!p->ok) {
        return;
    }
    if (b->cpp == 4 && mask32 != 0xFFFFFFFFu) {
        uint32_t o, n;
        memcpy(&o, m, 4);
        memcpy(&n, px, 4);
        n = cpu_to_le32((le32_to_cpu(o) & ~mask32) | (le32_to_cpu(n) & mask32));
        memcpy(m, &n, 4);
    } else {
        memcpy(m, px, b->cpp);
    }
    p->dirty = true;
}

static const char *blt_check(const BltSurf *b, int x1, int y1, int x2, int y2)
{
    if (x1 < 0 || y1 < 0 || x2 <= x1 || y2 <= y1) {
        return "rettangolo vuoto o negativo";
    }
    if ((int64_t)(x2 - x1) * (y2 - y1) > 16384 * 16384) {
        return "rettangolo troppo grande";
    }
    if (b->tiling == BT_YF || b->tiling == BT_YS) {
        return "tiling Yf/Ys non fatto";
    }
    if (b->pitch <= 0 || (b->tiling == BT_X && b->pitch % 512) || (b->tiling == BT_Y && b->pitch % 128)) {
        return "passo non valido";
    }
    if (!b->cpp || (int64_t)x2 * b->cpp > b->pitch) {
        return "più largo del passo";
    }
    return NULL;
}

static int blt_cpp_br13(uint32_t br13)
{
    static const int cpp[4] = { 1, 2, 2, 4 };
    return cpp[(br13 >> 24) & 3];
}

static void blt_desc(char *o, size_t n, const BltSurf *b)
{
    snprintf(o, n, "%#" PRIx64 " passo %" PRId64 " %s %ubpp", b->base, b->pitch, blt_tname[b->tiling], b->cpp * 8);
}

/* type 2: i comandi del blitter. g = spazio degli indirizzi (GGTT o PPGTT del contesto). */
static void gt_blt(HmlIgd *s, GtCtx *c, bool g, const uint32_t *d, uint32_t len)
{
    uint32_t h = d[0], op = (h >> 22) & 0x7F;
    BltSurf dst = { 0 }, src = { 0 };
    bool has_src = false, color = false;
    int x1, y1, x2, y2, sx = 0, sy = 0;
    uint32_t rop = 0xCC, mask = 0xFFFFFFFFu, fill = 0;
    const char *why = NULL;
    const char *name = inv_name(0x20000 | op);

    if (op == 0x53 && len >= 10) {                                /* XY_SRC_COPY_BLT */
        dst.cpp = src.cpp = blt_cpp_br13(d[1]);
        rop = (d[1] >> 16) & 0xFF;
        dst.tiling = (h & (1u << 11)) ? ((s->bcs_swctrl & 1) ? BT_Y : BT_X) : BT_LIN;
        src.tiling = (h & (1u << 15)) ? ((s->bcs_swctrl & 2) ? BT_Y : BT_X) : BT_LIN;
        dst.pitch = (int16_t)(d[1] & 0xFFFF) * (dst.tiling ? 4 : 1);
        src.pitch = (int16_t)(d[7] & 0xFFFF) * (src.tiling ? 4 : 1);
        dst.base = ((uint64_t)(d[5] & 0xFFFF) << 32) | d[4];
        src.base = ((uint64_t)(d[9] & 0xFFFF) << 32) | d[8];
        sx = (int16_t)(d[6] & 0xFFFF);
        sy = (int16_t)(d[6] >> 16);
        has_src = true;
    } else if (op == 0x42 && len >= 10) {                         /* XY_FAST_COPY_BLT */
        static const int cpp[8] = { 1, 2, 0, 4, 8, 16, 0, 0 };
        int st = (h >> 20) & 3, dt = (h >> 13) & 3;
        src.tiling = st == 0 ? BT_LIN : st == 1 ? BT_X : st == 2 ? ((d[1] & (1u << 31)) ? BT_YF : BT_Y) : BT_YS;
        dst.tiling = dt == 0 ? BT_LIN : dt == 1 ? BT_X : dt == 2 ? ((d[1] & (1u << 30)) ? BT_YF : BT_Y) : BT_YS;
        dst.cpp = src.cpp = cpp[(d[1] >> 24) & 7];
        dst.pitch = (int16_t)(d[1] & 0xFFFF) * (dst.tiling ? 4 : 1);
        src.pitch = (int16_t)(d[7] & 0xFFFF) * (src.tiling ? 4 : 1);
        dst.base = ((uint64_t)(d[5] & 0xFFFF) << 32) | d[4];
        src.base = ((uint64_t)(d[9] & 0xFFFF) << 32) | d[8];
        sx = (int16_t)(d[6] & 0xFFFF);
        sy = (int16_t)(d[6] >> 16);
        has_src = true;
    } else if (op == 0x50 && len >= 7) {                          /* XY_COLOR_BLT */
        dst.cpp = blt_cpp_br13(d[1]);
        rop = (d[1] >> 16) & 0xFF;
        dst.tiling = (h & (1u << 11)) ? ((s->bcs_swctrl & 1) ? BT_Y : BT_X) : BT_LIN;
        dst.pitch = (int16_t)(d[1] & 0xFFFF) * (dst.tiling ? 4 : 1);
        dst.base = ((uint64_t)(d[5] & 0xFFFF) << 32) | d[4];
        fill = d[6];
        color = true;
    } else {
        s->blt_other++;
        if (s->inv && inv_first(s, (5ull << 60) | ((uint64_t)op << 40) | (len & 0xFF))) {
            inv_sayf(s, "blit %s %s (%#x) lungo %u: %08x %08x %08x %08x %08x %08x %08x %08x, non eseguito",
                     eng_name[c->e], name, op, len, d[0], d[1], d[2], d[3], d[4], d[5], d[6], d[7]);
        }
        return;
    }
    x1 = (int16_t)(d[2] & 0xFFFF);
    y1 = (int16_t)(d[2] >> 16);
    x2 = (int16_t)(d[3] & 0xFFFF);
    y2 = (int16_t)(d[3] >> 16);
    if (dst.cpp == 4 && op != 0x42) {
        mask = ((h & (1u << 21)) ? 0xFF000000u : 0) | ((h & (1u << 20)) ? 0x00FFFFFFu : 0);
        if (!mask) {
            mask = 0xFFFFFFFFu;
        }
    }
    why = blt_check(&dst, x1, y1, x2, y2);
    if (!why && has_src) {
        why = blt_check(&src, sx, sy, sx + (x2 - x1), sy + (y2 - y1));
    }
    if (!why && has_src && rop != 0xCC && rop != 0x00 && rop != 0xFF && op != 0x42) {
        why = "ROP non fatta";
    }
    if (!why && color && rop != 0xF0 && rop != 0xCC && rop != 0x00 && rop != 0xFF) {
        why = "ROP non fatta";
    }
    if (!s->blit && !why) {
        why = "blitter=off";
    }

    bool screen = false;
    char wd[96], ws[96] = "", dd[96], sd[96] = "", col[24] = "";
    inv_where(s, c, g, dst.base + (why ? 0 : blt_off(&dst, x1, y1)), wd, sizeof(wd), &screen);
    blt_desc(dd, sizeof(dd), &dst);
    if (has_src) {
        inv_where(s, c, g, src.base, ws, sizeof(ws), NULL);
        blt_desc(sd, sizeof(sd), &src);
    }

    if (!why) {
        BltCache bc = { .s = s, .c = c, .g = g, .pages = g_hash_table_new_full(g_int64_hash, g_int64_equal, g_free, g_free) };
        int w = x2 - x1, hgt = y2 - y1;
        uint8_t px[16];
        if (has_src && rop == 0xCC) {
            uint8_t *tmp = g_malloc((size_t)w * hgt * src.cpp);
            for (int y = 0; y < hgt; y++) {
                for (int x = 0; x < w; x++) {
                    blt_px(&bc, &src, sx + x, sy + y, tmp + ((size_t)y * w + x) * src.cpp, false, 0);
                }
            }
            for (int y = 0; y < hgt; y++) {
                for (int x = 0; x < w; x++) {
                    blt_px(&bc, &dst, x1 + x, y1 + y, tmp + ((size_t)y * w + x) * dst.cpp, true, mask);
                }
            }
            g_free(tmp);
        } else {
            uint32_t v = rop == 0x00 ? 0 : rop == 0xFF ? 0xFFFFFFFFu : fill;
            for (int k = 0; k < 16; k += 4) {
                uint32_t le = cpu_to_le32(v);
                memcpy(px + k, &le, 4);
            }
            for (int y = 0; y < hgt; y++) {
                for (int x = 0; x < w; x++) {
                    blt_px(&bc, &dst, x1 + x, y1 + y, px, true, mask);
                }
            }
        }
        blt_flush(&bc);
        d3_note_blit(s, c, g, dst.base);                          /* attribuzione=on (F12): chi scrive le texture */
        s->blt_done++;
        s->blt_px += (uint64_t)w * hgt;
        s->blt_screen += screen;
    } else {
        s->blt_skipped++;
    }

#ifdef HML_EU
    eu_sup_blit(s, c, g, dst.base, x2 - x1, y2 - y1, fill, color, why, (uint64_t)MAX(dst.pitch, 0), dst.tiling,  /* F20 */
                has_src ? src.base : 0, (uint64_t)MAX(src.pitch, 0), sy, y2 - y1);
#endif

    if (s->inv) {
        uint64_t key = inv_fnv(INV_FNV0, d, 4 * MIN(len, 10u));
        key = inv_fnv(key, &screen, 1);
        if (screen || s->blt_lines < 400) {
            /* senza ripetere lo stesso blit: la firma è il comando intero */
            if (inv_first(s, (6ull << 60) | (key >> 4))) {
                s->blt_lines++;
                inv_sayf(s, "blit %s %s n.%" PRIu64 ": dst %s (%s) (%d,%d)-(%d,%d)%s%s%s%s rop %02x maschera %08x%s%s: %s",
                         eng_name[c->e], name, s->blt_done + s->blt_skipped, dd, wd, x1, y1, x2, y2,
                         has_src ? " <- src " : "", sd, has_src ? " da " : "", ws, rop, mask,
                         color ? " colore " : "", color ? (snprintf(col, sizeof(col), "%08x", fill), col) : "",
                         why ? why : "eseguito");
            }
        }
    }
}

/* --- 3D e media: stato, kernel, superfici ------------------------------------------------------------------- */
static uint64_t inv_addr64(const uint32_t *d, int i)
{
    return (((uint64_t)d[i + 1] << 32) | d[i]) & 0xFFFFFFFFFFFFF000ull;
}

/* lunghezza e impronta di un kernel: fino alla prima SEND con EOT (istruzioni da 16 byte, compatte da 8) */
static void inv_kernel(HmlIgd *s, GtCtx *c, bool g, uint64_t va, uint32_t *plen, uint64_t *phash)
{
    uint64_t *cached = g_hash_table_lookup(s->inv_kernels, &va);
    if (cached) {
        *plen = cached[0];
        *phash = cached[1];
        return;
    }
    uint64_t h = INV_FNV0;
    uint32_t off = 0;
    bool end = false;
    while (off < 65536 && !end) {
        uint32_t ins[4];
        if (!gt_mem(s, c, g, va + off, ins, 16, false)) {
            break;
        }
        for (int k = 0; k < 4; k++) {
            ins[k] = le32_to_cpu(ins[k]);
        }
        uint32_t n = (ins[0] & (1u << 29)) ? 8 : 16;
        uint32_t opc = ins[0] & 0x7F;
        if (n == 16 && (opc == 0x31 || opc == 0x32) && (ins[3] >> 31)) {
            end = true;
        }
        h = inv_fnv(h, ins, n);
        off += n;
    }
    *plen = end ? off : 0;
    *phash = h;
    uint64_t *v = g_new(uint64_t, 2), *k = g_new(uint64_t, 1);
    v[0] = *plen;
    v[1] = h;
    *k = va;
    g_hash_table_insert(s->inv_kernels, k, v);
}

/* una superficie della binding table, in testo: tipo, formato, dimensioni, passo, tiling, indirizzo */
static uint64_t inv_surface(HmlIgd *s, GtCtx *c, bool g, InvState *st, uint32_t off, char *o, size_t n,
                            bool *screen, uint64_t *phys)
{
    uint32_t ss[16];
    static const char *const tm[4] = { "lin", "W", "X", "Y" };
    static const char *const ty[8] = { "1D", "2D", "3D", "CUBE", "BUFFER", "?5", "STRBUF", "NULL" };
    if (!gt_mem(s, c, g, st->sba_surface + (off & ~0x3Fu), ss, sizeof(ss), false)) {
        snprintf(o, n, "stato %#x non mappato", off);
        return 0;
    }
    for (int k = 0; k < 16; k++) {
        ss[k] = le32_to_cpu(ss[k]);
    }
    uint64_t base = ((uint64_t)ss[9] << 32) | ss[8];
    char wh[96];
    bool scr = false;
    uint64_t pa = 0;
    if (gt_xlate(s, c, g, base, &pa)) {
        scr = inv_screen(s, pa) != NULL;
        snprintf(wh, sizeof(wh), "fis %#" PRIx64 "%s", pa, scr ? " SCHERMO" : "");
    } else {
        snprintf(wh, sizeof(wh), "non mappato");
    }
    if (screen && scr) {
        *screen = true;
    }
    if (phys) {
        *phys = pa;
    }
    snprintf(o, n, "%s fmt %#x %ux%u passo %u tile %s aux %u [dw0 %08x dw1 %08x dw3 %08x dw5 %08x dw6 %08x dw7 %08x "
             "dw12 %08x] base %#" PRIx64 " %s",
             ty[ss[0] >> 29], (ss[0] >> 18) & 0x1FF, (ss[2] & 0x3FFF) + 1, ((ss[2] >> 16) & 0x3FFF) + 1,
             (ss[3] & 0x3FFFF) + 1, tm[(ss[0] >> 12) & 3], ss[6] & 7, ss[0], ss[1], ss[3], ss[5], ss[6], ss[7], ss[12],
             base, wh);
    return base;
}

/* binding table: le prime voci, una superficie per riga di testo; conta i disegni per ogni superficie */
static uint64_t inv_bt(HmlIgd *s, GtCtx *c, bool g, InvState *st, uint32_t bt, GString *out, bool *screen)
{
    uint32_t ent[INV_BT_MAX];
    uint64_t sig = INV_FNV0;
    uint64_t btb = st->bt_pool_on ? st->bt_pool : st->sba_surface;
    if (!gt_mem(s, c, g, btb + bt, ent, sizeof(ent), false)) {
        g_string_append_printf(out, " BT %#x non mappata", bt);
        return sig;
    }
    for (int i = 0; i < INV_BT_MAX; i++) {
        uint32_t e = le32_to_cpu(ent[i]);
        char t[400];
        uint64_t phys = 0;
        if (!e) {
            continue;
        }
        uint64_t base = inv_surface(s, c, g, st, e, t, sizeof(t), screen, &phys);
        sig = inv_fnv(sig, &base, 8);
        if (out) {
            g_string_append_printf(out, "\n    BT[%d] = %s", i, t);
        }
        if (phys) {
            uint64_t key = (phys & ~0xFFFull) | (uint64_t)i;
            gpointer kp = g_hash_table_lookup(s->inv_rt, &key);
            if (!kp) {
                uint64_t *k = g_new(uint64_t, 1);
                *k = key;
                g_hash_table_insert(s->inv_rt, k, GUINT_TO_POINTER(1));
            } else {
                g_hash_table_insert(s->inv_rt, g_memdup2(&key, 8), GUINT_TO_POINTER(GPOINTER_TO_UINT(kp) + 1));
            }
        }
    }
    return sig;
}

static void inv_draw(HmlIgd *s, GtCtx *c, bool g, const uint32_t *d, uint32_t len, bool walker)
{
    InvState *st = &s->inv_st[c->e];
    uint32_t klen = 0, vlen = 0;
    uint64_t kh = 0, vh = 0, kva;
    bool screen = false;
    GString *bt = g_string_new(NULL);
    uint32_t idd[8] = { 0 };

    if (walker) {
        uint32_t idx = d[1] & 0x3F;
        gt_mem(s, c, g, st->sba_dynamic + st->idd_off + 32 * idx, idd, sizeof(idd), false);
        for (int k = 0; k < 8; k++) {
            idd[k] = le32_to_cpu(idd[k]);
        }
        kva = st->sba_instr + ((((uint64_t)(idd[1] & 0xFFFF)) << 32) | (idd[0] & ~0x3Fu));
        inv_kernel(s, c, g, kva, &klen, &kh);
        s->inv_walkers++;
    } else {
        kva = st->sba_instr + st->ksp_ps;
        inv_kernel(s, c, g, kva, &klen, &kh);
        if (st->ksp_vs) {
            inv_kernel(s, c, g, st->sba_instr + st->ksp_vs, &vlen, &vh);
        }
        s->inv_draws++;
    }
    uint64_t sig = inv_bt(s, c, g, st, walker ? (idd[4] & 0xFFE0) : st->bt_ps, bt, &screen);
    s->inv_draws_screen += screen && !walker;
    if (screen && !walker) {
        s->inv_last_screen_draw = s->inv_draws;
    }
    sig = inv_fnv(sig, &kh, 8);
    sig = inv_fnv(sig, &st->topology, 4);
    sig = inv_fnv(sig, &walker, 1);
    uint32_t nshow = walker ? s->inv_walker_lines : s->inv_draw_lines;
    if ((nshow < 150 || screen) && inv_first(s, (7ull << 60) | (sig >> 4))) {
        if (walker) {
            s->inv_walker_lines++;
            inv_sayf(s, "calcolo %s %s n.%" PRIu64 ": kernel %#" PRIx64 " (base istr %#" PRIx64 ") lungo %u impronta %016" PRIx64
                     " idd %08x %08x %08x %08x %08x %08x %08x %08x; comando %08x %08x %08x %08x %08x %08x %08x %08x "
                     "%08x %08x %08x%s%s",
                     eng_name[c->e], inv_name(d[0] >> 16), s->inv_walkers, kva, st->sba_instr, klen, kh, idd[0], idd[1],
                     idd[2], idd[3], idd[4], idd[5], idd[6], idd[7], d[1], d[2], d[3], d[4], d[5], d[6], d[7], d[8],
                     d[9], d[10], d[11], screen ? " SCRIVE SCHERMO?" : "", bt->str);
        } else {
            s->inv_draw_lines++;
            uint32_t vb[16] = { 0 };
            if (st->vb_addr && s->inv_draw_lines <= 40) {
                gt_mem(s, c, g, st->vb_addr, vb, sizeof(vb), false);
            }
            inv_sayf(s, "disegno %s n.%" PRIu64 ": 3DPRIMITIVE %08x %08x %08x %08x %08x %08x topologia %u; PS %#" PRIx64
                     " lungo %u impronta %016" PRIx64 " [ps dw3 %08x dw6 %08x dw7 %08x]; VS +%#" PRIx64 " lungo %u impronta %016"
                     PRIx64 "; rettangolo %08x %08x; blend %#x cc %#x sampler %#x; VB %#" PRIx64 " [%08x] %u byte, "
                     "VE %08x %08x %08x %08x; dati %08x %08x %08x %08x %08x %08x %08x %08x %08x %08x %08x %08x "
                     "%08x %08x %08x %08x; BT %#x%s%s",
                     eng_name[c->e], s->inv_draws, d[1], d[2], d[3], d[4], d[5], d[6], st->topology, kva, klen, kh,
                     st->ps_dw[3], st->ps_dw[6], st->ps_dw[7], st->ksp_vs, vlen, vh, st->drawrect[0], st->drawrect[1],
                     st->blend_ptr, st->cc_ptr, st->sampler_ps, st->vb_addr, st->vb_dw0, st->vb_size, st->ve[0], st->ve[1],
                     st->ve[2], st->ve[3], vb[0], vb[1], vb[2], vb[3], vb[4], vb[5], vb[6], vb[7], vb[8], vb[9], vb[10],
                     vb[11], vb[12], vb[13], vb[14], vb[15], st->bt_ps, screen ? " SCRIVE SCHERMO?" : "", bt->str);
        }
    }
    g_string_free(bt, true);
}

/* type 3: aggiorna lo stato; a 3DPRIMITIVE e ai lavori di calcolo scrive l'inventario */
static void inv_3d(HmlIgd *s, GtCtx *c, bool g, const uint32_t *d, uint32_t len)
{
    InvState *st = &s->inv_st[c->e];
    uint32_t op = d[0] >> 16;
    switch (op) {
    case 0x6101:                                                  /* STATE_BASE_ADDRESS */
        if (d[1] & 1) {
            st->sba_general = inv_addr64(d, 1);
        }
        if (d[4] & 1) {
            st->sba_surface = inv_addr64(d, 4);
        }
        if (d[6] & 1) {
            st->sba_dynamic = inv_addr64(d, 6);
        }
        if (d[10] & 1) {
            st->sba_instr = inv_addr64(d, 10);
        }
        if (inv_first(s, (8ull << 60) | (inv_fnv(INV_FNV0, d, 48) >> 4)) && s->inv_sba_lines++ < 40) {
            inv_sayf(s, "stato %s STATE_BASE_ADDRESS: generale %#" PRIx64 " superfici %#" PRIx64 " dinamico %#" PRIx64
                     " istruzioni %#" PRIx64 " (%s)", eng_name[c->e], st->sba_general, st->sba_surface, st->sba_dynamic,
                     st->sba_instr, g ? "GGTT" : "PPGTT");
        }
        break;
    case 0x6904:
        st->pipeline = d[0] & 3;
        break;
    case 0x7919:                                                  /* 3DSTATE_BINDING_TABLE_POOL_ALLOC */
        st->bt_pool = inv_addr64(d, 1);
        st->bt_pool_on = d[1] & (1u << 11);
        break;
    case 0x782A:
        st->bt_ps = d[1] & (st->bt_pool_on ? 0x7FFE0 : 0xFFE0);
        break;
    case 0x7826:
        st->bt_vs = d[1] & (st->bt_pool_on ? 0x7FFE0 : 0xFFE0);
        break;
    case 0x7820:                                                  /* 3DSTATE_PS */
        memcpy(st->ps_dw, d, 4 * MIN(len, 12u));
        st->ksp_ps = (((uint64_t)d[2] << 32) | d[1]) & ~0x3Full;
        break;
    case 0x7810:                                                  /* 3DSTATE_VS */
        st->ksp_vs = (((uint64_t)d[2] << 32) | d[1]) & ~0x3Full;
        break;
    case 0x7808:                                                  /* 3DSTATE_VERTEX_BUFFERS: il primo */
        st->vb_dw0 = d[1];
        st->vb_addr = ((uint64_t)d[3] << 32) | d[2];
        st->vb_size = d[4];
        break;
    case 0x7809:
        memcpy(st->ve, d + 1, 4 * MIN(len - 1, 4u));
        break;
    case 0x784A:                                                  /* 3DSTATE_VF_TOPOLOGY */
        st->topology = d[1] & 0x3F;
        break;
    case 0x7900:
        st->drawrect[0] = d[1];
        st->drawrect[1] = d[2];
        break;
    case 0x7824:
        st->blend_ptr = d[1];
        break;
    case 0x780E:
        st->cc_ptr = d[1];
        break;
    case 0x782F:
        st->sampler_ps = d[1];
        break;
    case 0x7002:                                                  /* MEDIA_INTERFACE_DESCRIPTOR_LOAD */
        st->idd_len = d[2];
        st->idd_off = d[3];
        break;
    case 0x7B00:
        inv_draw(s, c, g, d, len, false);
        break;
    case 0x7105: case 0x7100: case 0x7103:
        inv_draw(s, c, g, d, len, true);
        break;
    }
}

static gint inv_by_count(gconstpointer a, gconstpointer b)
{
    uint64_t x = ((const uint64_t *)a)[1], y = ((const uint64_t *)b)[1];
    return x < y ? 1 : x > y ? -1 : 0;
}

/* ogni 60 s: comandi per motore (dall'inizio), blit e disegni, le superfici più usate dai disegni */
static void inv_summary(HmlIgd *s, unsigned secs)
{
    for (int e = 0; e < NENGINES; e++) {
        GHashTableIter it;
        gpointer k, v;
        guint n = g_hash_table_size(s->inv_cmds[e]), i = 0;
        if (!n) {
            continue;
        }
        uint64_t *a = g_new(uint64_t, 2 * n);
        g_hash_table_iter_init(&it, s->inv_cmds[e]);
        while (g_hash_table_iter_next(&it, &k, &v)) {
            a[2 * i] = GPOINTER_TO_UINT(k) - 1;
            a[2 * i + 1] = GPOINTER_TO_UINT(v);
            i++;
        }
        qsort(a, n, 16, inv_by_count);
        GString *g = g_string_new(NULL);
        for (i = 0; i < n && i < 60; i++) {
            g_string_append_printf(g, " %s(%" PRIx64 ")=%" PRIu64, inv_name(a[2 * i]), a[2 * i] & 0xFFFF, a[2 * i + 1]);
        }
        fprintf(stderr, "hml-igd: inv comandi %us %s:%s\n", secs, eng_name[e], g->str);
        g_string_free(g, true);
        g_free(a);
    }
    fprintf(stderr, "hml-igd: inv riepilogo %us: blit eseguiti=%" PRIu64 " (punti %" PRIu64 ", sullo schermo %" PRIu64 ") "
            "non eseguiti=%" PRIu64 " altri comandi 2D=%" PRIu64 "; disegni=%" PRIu64 " (sullo schermo %" PRIu64 ") calcolo=%"
            PRIu64 "; kernel diversi=%u; immagini del piano=%d; BCS_SWCTRL=%08x; righe inv=%u\n", secs, s->blt_done,
            s->blt_px, s->blt_screen, s->blt_skipped, s->blt_other, s->inv_draws, s->inv_draws_screen, s->inv_walkers,
            g_hash_table_size(s->inv_kernels), s->inv_nplanes, s->bcs_swctrl, s->inv_lines);
    guint n = g_hash_table_size(s->inv_rt), i = 0;
    if (n) {
        GHashTableIter it;
        gpointer k, v;
        uint64_t *a = g_new(uint64_t, 2 * n);
        g_hash_table_iter_init(&it, s->inv_rt);
        while (g_hash_table_iter_next(&it, &k, &v)) {
            a[2 * i] = *(uint64_t *)k;
            a[2 * i + 1] = GPOINTER_TO_UINT(v);
            i++;
        }
        qsort(a, n, 16, inv_by_count);
        GString *g = g_string_new(NULL);
        for (i = 0; i < n && i < 12; i++) {
            g_string_append_printf(g, " BT[%u]@fis %#" PRIx64 "%s=%" PRIu64, (unsigned)(a[2 * i] & 0xFFF),
                                   (uint64_t)(a[2 * i] & ~0xFFFull), inv_screen(s, a[2 * i]) ? "(SCHERMO)" : "", a[2 * i + 1]);
        }
        fprintf(stderr, "hml-igd: inv superfici più usate dai disegni e dal calcolo %us:%s\n", secs, g->str);
        g_string_free(g, true);
        g_free(a);
    }
}

static void inv_init(HmlIgd *s)
{
    for (int e = 0; e < NENGINES; e++) {
        s->inv_cmds[e] = g_hash_table_new(g_direct_hash, g_direct_equal);
    }
    s->inv_seen = g_hash_table_new_full(g_int64_hash, g_int64_equal, g_free, NULL);
    s->inv_kernels = g_hash_table_new_full(g_int64_hash, g_int64_equal, g_free, g_free);
    s->inv_rt = g_hash_table_new_full(g_int64_hash, g_int64_equal, g_free, NULL);
}
