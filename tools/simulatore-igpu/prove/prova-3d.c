/* Prova del disegno 3D di prova di hml-igd (hml-igd-3d.h) fuori da QEMU: una memoria finta, i comandi Gen9 di due
 * disegni (un rettangolo con texture e blend su un render target in tiling X, una striscia di triangoli a colore pieno
 * in punti dello schermo) e il controllo dei punti scritti; poi le opzioni di F12 (pulizia-gen9, maschere, attribuzione). Atteso: «PROVA 3D OK»; esce con 1 se qualcosa non va.
 *   mkdir -p /tmp/q/qemu && touch /tmp/q/qemu/rcu.h
 *   cc -Wall -Wextra -I/tmp/q -o prova-3d prova-3d.c $(pkg-config --cflags --libs glib-2.0) -lm && ./prova-3d */
#include <stdio.h>
#include <stdint.h>
#include <stdbool.h>
#include <string.h>
#include <inttypes.h>
#include <time.h>
#include <glib.h>

/* --- quel poco di QEMU e di hml-igd.c che serve al file ------------------------------------------------------ */
typedef uint64_t hwaddr;
typedef struct { int x; } AddressSpace, MemoryRegion;
#define MEMTXATTRS_UNSPECIFIED 0
#define RCU_READ_LOCK_GUARD()
#define PCI_DEVICE(s) (s)
#define le32_to_cpu(x) (x)
#define cpu_to_le32(x) (x)
#ifndef MIN
#define MIN(a, b) ((a) < (b) ? (a) : (b))
#define MAX(a, b) ((a) > (b) ? (a) : (b))
#endif
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define SAY(...) do { printf("hml-igd: " __VA_ARGS__); putchar('\n'); } while (0)
#define PLANE_SURF(p) (0x7019C + 0x1000 * (p))
#define PLANE_SURFLIVE(p) (0x701AC + 0x1000 * (p))

#define MEM (64u << 20)
static uint8_t *mem;

typedef struct HmlIgd { bool d3d, d3attr, d3clr9, d3mask, d3ds, d3copy, d3grad, d3texc, d3yuv, d3rtr, trace_disp; struct D3 *d3; uint64_t blt_done, blt_px, blt_skipped; } HmlIgd;
typedef struct GtCtx { int e; uint64_t lrca; } GtCtx;

static AddressSpace as0;
static AddressSpace *pci_get_address_space(HmlIgd *s) { (void)s; return &as0; }
static MemoryRegion *address_space_translate(AddressSpace *a, hwaddr x, hwaddr *xl, hwaddr *l, bool w, int at)
{
    (void)a; (void)x; (void)xl; (void)l; (void)w; (void)at;
    return NULL;
}
static bool memory_region_is_ram(MemoryRegion *m) { return m != NULL; }
static bool memory_region_is_rom(MemoryRegion *m) { (void)m; return false; }
static void *address_space_map(AddressSpace *a, hwaddr x, hwaddr *l, bool w, int at)
{
    (void)a; (void)x; (void)l; (void)w; (void)at;
    return NULL;
}
static void address_space_unmap(AddressSpace *a, void *p, hwaddr l, bool w, hwaddr al)
{
    (void)a; (void)p; (void)l; (void)w; (void)al;
}
static int64_t get_clock(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1000000000LL + t.tv_nsec;
}
static int slow_pages;           /* 1 = la memoria si legge come se non fosse RAM (gpu_read/gpu_write) */
static uint8_t *stolen_ptr(HmlIgd *s, uint64_t pa, int len)
{
    (void)s;
    return slow_pages || pa + len > MEM ? NULL : mem + pa;
}
static void gpu_read(HmlIgd *s, uint64_t pa, void *b, int len) { (void)s; memcpy(b, mem + pa, len); }
static void gpu_write(HmlIgd *s, uint64_t pa, const void *b, int len) { (void)s; memcpy(mem + pa, b, len); }
static bool gt_xlate(HmlIgd *s, GtCtx *c, bool g, uint64_t va, uint64_t *pa)
{
    (void)s; (void)c; (void)g;
    *pa = va;
    return va < MEM;
}
static bool gt_mem(HmlIgd *s, GtCtx *c, bool g, uint64_t va, void *buf, int len, bool write)
{
    (void)s; (void)c; (void)g;
    if (va + len > MEM) {
        return false;
    }
    if (write) {
        memcpy(mem + va, buf, len);
    } else {
        memcpy(buf, mem + va, len);
    }
    return true;
}
static bool ggtt_phys(HmlIgd *s, uint64_t g, uint64_t *pa) { (void)s; *pa = g; return true; }
static uint32_t R(HmlIgd *s, uint32_t off) { (void)s; return off == PLANE_SURF(0) ? 0x400000 : 0; }

#include "../hml-igd-3d.h"

/* --- la prova ------------------------------------------------------------------------------------------------- */
static int errori;

static void controlla(int ok, const char *cosa)
{
    printf("%s %s\n", ok ? "ok " : "NO ", cosa);
    errori += !ok;
}

static void put32(uint64_t a, uint32_t v) { memcpy(mem + a, &v, 4); }
static void putf(uint64_t a, float v) { memcpy(mem + a, &v, 4); }

static void cmd(HmlIgd *s, GtCtx *c, const uint32_t *d, uint32_t n)
{
    d3_cmd(s, c, d, n, n, true, 0);
}

/* un punto del render target in tiling X (passo 512) */
static uint32_t rt_px(int x, int y)
{
    D3Surf f = { .tile = 2, .pitch = 512, .base = 0x400000 };
    uint32_t v;
    memcpy(&v, mem + d3_texel(&f, x, y, 4), 4);
    return v;
}

enum { SBA_SURF = 0x100000, SBA_DYN = 0x200000, SBA_INST = 0x300000 };

static void surface(uint64_t at, uint32_t fmt, uint32_t tile, uint32_t w, uint32_t h, uint32_t pitch, uint64_t base)
{
    put32(at + 0, 1u << 29 | fmt << 18 | tile << 12);
    put32(at + 8, (h - 1) << 16 | (w - 1));
    put32(at + 12, pitch - 1);
    put32(at + 32, (uint32_t)base);
    put32(at + 36, (uint32_t)(base >> 32));
}

/* istruzione SEND non compatta con descrittore immediato */
static void send(uint64_t at, uint32_t sfid, uint32_t desc)
{
    put32(at, 0x31 | sfid << 24);
    put32(at + 4, 0);
    put32(at + 8, 3u << 25);
    put32(at + 12, desc);
}

static void prova(HmlIgd *s, GtCtx *c)
{
    /* stato: basi, binding table [0] = render target, [1] = texture; un'altra per il PS senza texture */
    uint32_t sba[19] = { 0x61010011 };
    sba[4] = SBA_SURF | 1; sba[6] = SBA_DYN | 1; sba[10] = SBA_INST | 1;
    cmd(s, c, sba, 19);
    put32(SBA_SURF + 0, 0x40);
    put32(SBA_SURF + 4, 0x80);
    surface(SBA_SURF + 0x40, 0x0C0, 2, 64, 32, 512, 0x400000);      /* B8G8R8A8, tiling X */
    surface(SBA_SURF + 0x80, 0x0C0, 0, 8, 8, 32, 0x500000);         /* texture 8x8 lineare */
    for (int y = 0; y < 8; y++) {
        for (int x = 0; x < 8; x++) {
            put32(0x500000 + y * 32 + x * 4, 0xFF000000u | (uint32_t)(x * 32) << 16 | (uint32_t)(y * 32) << 8 | 200);
        }
    }
    put32(SBA_DYN + 0x40 + 12, 2u << 6 | 2u << 3);                  /* sampler: CLAMP */
    put32(SBA_DYN + 0x80 + 4, 1u << 31 | 0x01u << 26 | 0x13u << 21 | 0x01u << 13 | 0x13u << 8);   /* sopra, premoltiplicato */
    putf(SBA_DYN + 0xC0 + 0, 32); putf(SBA_DYN + 0xC0 + 4, -16); putf(SBA_DYN + 0xC0 + 12, 32); putf(SBA_DYN + 0xC0 + 16, 16);
    /* kernel: PS con una campionatura e la scrittura del render target, VS con una scrittura URB */
    put32(SBA_INST + 0x1000, 0x01 | 1u << 29);
    put32(SBA_INST + 0x1004, 0);
    send(SBA_INST + 0x1008, 2, 1 | 0 << 8 | 0 << 12);
    send(SBA_INST + 0x1018, 5, 1u << 31 | 0xCu << 14 | 0);
    send(SBA_INST + 0x2000, 6, 1u << 31);
    send(SBA_INST + 0x3000, 5, 1u << 31 | 0xCu << 14 | 0);          /* PS senza texture */
    /* vertici: posizione float4 in NDC + coordinate float2, passo 24 */
    float vb[3][6] = { { 0.5f, -0.5f, 0, 1, 1, 1 }, { -0.5f, -0.5f, 0, 1, 0, 1 }, { -0.5f, 0.5f, 0, 1, 0, 0 } };
    memcpy(mem + 0x600000, vb, sizeof(vb));
    uint32_t vbs[5] = { 0x78080003, 0u << 26 | 24, 0x600000, 0, sizeof(vb) };
    cmd(s, c, vbs, 5);
    uint32_t ves[5] = { 0x78090003, 0u << 26 | 1u << 25 | 0x000u << 16 | 0, 0x11110000, 0u << 26 | 1u << 25 | 0x085u << 16 | 16,
                        0x11320000 };
    cmd(s, c, ves, 5);
    uint32_t topo[2] = { 0x784B0000, 0x0F };
    cmd(s, c, topo, 2);
    uint32_t bt[2] = { 0x782A0000, 0 }, sp[2] = { 0x782F0000, 0x40 }, bl[2] = { 0x78240000, 0x80 | 1 };
    uint32_t vp[2] = { 0x78210000, 0xC0 };
    cmd(s, c, bt, 2); cmd(s, c, sp, 2); cmd(s, c, bl, 2); cmd(s, c, vp, 2);
    uint32_t vs[9] = { 0x78100007, 0x2000 };
    vs[7] = 1;
    uint32_t ps[12] = { 0x7820000A, 0x1000 };
    ps[6] = 1;
    cmd(s, c, vs, 9); cmd(s, c, ps, 12);
    uint32_t dr[4] = { 0x79000002, 0, 31u << 16 | 63, 0 };        /* drawing rectangle: tutto il render target */
    cmd(s, c, dr, 4);
    uint32_t prim[7] = { 0x7B000005, 0, 3, 0, 1, 0, 0 };
    cmd(s, c, prim, 7);

    D3 *d = s->d3;
    controlla(d->drawn == 1 && d->drawn_tex == 1, "rettangolo con texture disegnato");
    controlla(rt_px(16, 8) == 0xFF0000C8u, "angolo in alto a sinistra = texel (0,0)");
    controlla(rt_px(47, 23) == (0xFF0000C8u | 7u * 32 << 16 | 7u * 32 << 8), "angolo in basso a destra = texel (7,7)");
    controlla(rt_px(31, 15) == (0xFF0000C8u | 3u * 32 << 16 | 3u * 32 << 8), "centro = texel (3,3)");
    controlla(rt_px(15, 8) == 0 && rt_px(48, 8) == 0 && rt_px(16, 7) == 0 && rt_px(16, 24) == 0, "fuori dal rettangolo niente");
    controlla(d->pixels == 32 * 16, "512 punti scritti");

    /* secondo disegno: striscia di triangoli a colore pieno, posizioni in punti, colore R8G8B8A8 nei vertici, blend
     * sopra con alfa 0,5 (premoltiplicato) */
    struct { float x, y; uint8_t c[4]; } v2[4] = {
        { 2, 2, { 64, 0, 0, 128 } }, { 10, 2, { 64, 0, 0, 128 } }, { 2, 6, { 64, 0, 0, 128 } }, { 10, 6, { 64, 0, 0, 128 } } };
    memcpy(mem + 0x610000, v2, sizeof(v2));
    for (int y = 0; y < 8; y++) {                                  /* sotto: blu pieno */
        for (int x = 0; x < 12; x++) {
            D3Surf f = { .tile = 2, .pitch = 512, .base = 0x400000 };
            put32(d3_texel(&f, x, y, 4), 0xFF0000FFu);
        }
    }
    uint32_t vbs2[5] = { 0x78080003, 0u << 26 | 12, 0x610000, 0, sizeof(v2) };
    uint32_t ves2[5] = { 0x78090003, 0u << 26 | 1u << 25 | 0x085u << 16 | 0, 0x11330000, 0u << 26 | 1u << 25 | 0x0C7u << 16 | 8,
                         0x11110000 };
    uint32_t topo2[2] = { 0x784B0000, 0x05 };
    uint32_t ps2[12] = { 0x7820000A, 0x3000 };
    ps2[6] = 1;
    cmd(s, c, vbs2, 5); cmd(s, c, ves2, 5); cmd(s, c, topo2, 2); cmd(s, c, ps2, 12);
    uint32_t prim2[7] = { 0x7B000005, 0, 4, 0, 1, 0, 0 };
    cmd(s, c, prim2, 7);
    uint32_t p = rt_px(5, 4);
    printf("    punto (5,4) = %08x\n", p);
    controlla(d->drawn == 2 && d->drawn_color == 1 && d->pos_pix == 1, "striscia a colore pieno disegnata in punti");
    controlla((p & 0xFF) >= 126 && (p & 0xFF) <= 129 && ((p >> 16) & 0xFF) == 64 && (p >> 24) == 0xFF,
              "blend sopra: blu a metà più rosso 64");
    controlla(rt_px(1, 4) == 0xFF0000FFu && rt_px(10, 4) == 0xFF0000FFu && rt_px(5, 6) == 0xFF0000FFu, "fuori dalla striscia blu");

    /* terzo disegno: posizioni in punti con la matrice di Core Animation nelle costanti del VS (2/L, -2/A, -1, 1),
     * rettangolo che esce in basso dal render target (righe 28-40 su 32), colore pieno opaco */
    float m[16] = { 2.0f / 64, 0, 0, 0, 0, -2.0f / 32, 0, 0, 0, 0, 1, 0, -1, 1, 0, 1 };
    memcpy(mem + 0x620000, m, sizeof(m));
    struct { float x, y, z, w; uint8_t c[4]; } v3[6] = {
        { 20, 28, 0, 1, { 0, 255, 0, 255 } }, { 30, 28, 0, 1, { 0, 255, 0, 255 } }, { 30, 40, 0, 1, { 0, 255, 0, 255 } },
        { 20, 28, 0, 1, { 0, 255, 0, 255 } }, { 30, 40, 0, 1, { 0, 255, 0, 255 } }, { 20, 40, 0, 1, { 0, 255, 0, 255 } } };
    memcpy(mem + 0x630000, v3, sizeof(v3));
    uint32_t cvs[11] = { 0x78150009, 2, 0, 0x620000, 0 };
    uint32_t vbs3[5] = { 0x78080003, 0u << 26 | 20, 0x630000, 0, sizeof(v3) };
    uint32_t ves3[5] = { 0x78090003, 0u << 26 | 1u << 25 | 0x000u << 16 | 0, 0x11110000, 0u << 26 | 1u << 25 | 0x0C7u << 16 | 16,
                         0x11110000 };
    uint32_t topo3[2] = { 0x784B0000, 0x04 };
    cmd(s, c, cvs, 11); cmd(s, c, vbs3, 5); cmd(s, c, ves3, 5); cmd(s, c, topo3, 2);
    uint32_t prim3[7] = { 0x7B000005, 0, 6, 0, 1, 0, 0 };
    cmd(s, c, prim3, 7);
    controlla(d->pos_mat == 1, "posizioni con la matrice delle costanti");
    controlla(rt_px(25, 30) == 0xFF00FF00u && rt_px(20, 28) == 0xFF00FF00u && rt_px(29, 31) == 0xFF00FF00u,
              "rettangolo verde fino al bordo");
    controlla(rt_px(19, 30) != 0xFF00FF00u && rt_px(30, 30) != 0xFF00FF00u && rt_px(25, 27) != 0xFF00FF00u, "fuori niente verde");
    d3_report(s, 60);
}

/* F12: pulizia veloce con il colore delle DW12-15 (pulizia-gen9=on), maschera R8 sul colore dei vertici (maschere=on),
 * chi ha scritto i punti dello schermo (attribuzione=on). Si fa dopo prova(), con lo stesso stato. */
static void prova_f12(HmlIgd *s, GtCtx *c)
{
    D3 *d = s->d3;
    /* pulizia veloce: colore 0,25 0,5 0,75 1 nelle DW12-15 della superficie del render target */
    putf(SBA_SURF + 0x40 + 48, 0.25f); putf(SBA_SURF + 0x40 + 52, 0.5f);
    putf(SBA_SURF + 0x40 + 56, 0.75f); putf(SBA_SURF + 0x40 + 60, 1.0f);
    uint32_t psc[12] = { 0x7820000A, 0x3000 };
    psc[6] = 1 | 1u << 8;
    cmd(s, c, psc, 12);
    uint32_t prim[7] = { 0x7B000005, 0, 3, 0, 1, 0, 0 };
    cmd(s, c, prim, 7);
    printf("    pulizia: punto (2,2) = %08x\n", rt_px(2, 2));
    controlla(rt_px(2, 2) == 0xFF4080BFu && rt_px(63, 31) == 0xFF4080BFu, "pulizia veloce con il colore delle DW12-15");
    /* maschera R8 8x8 tutta a 128 sul colore rosso dei vertici, blend premoltiplicato sopra la pulizia */
    put32(SBA_SURF + 4, 0xC0);
    surface(SBA_SURF + 0xC0, 0x140, 0, 8, 8, 8, 0x510000);
    memset(mem + 0x510000, 128, 64);
    struct { float x, y, z, w, u, v; uint8_t c[4]; } v4[3] = {
        { 0.5f, -0.5f, 0, 1, 1, 1, { 255, 0, 0, 255 } }, { -0.5f, -0.5f, 0, 1, 0, 1, { 255, 0, 0, 255 } },
        { -0.5f, 0.5f, 0, 1, 0, 0, { 255, 0, 0, 255 } } };
    memcpy(mem + 0x640000, v4, sizeof(v4));
    uint32_t vbs[5] = { 0x78080003, 0u << 26 | 28, 0x640000, 0, sizeof(v4) };
    uint32_t ves[7] = { 0x78090005, 0u << 26 | 1u << 25 | 0x000u << 16 | 0, 0x11110000,
                        0u << 26 | 1u << 25 | 0x085u << 16 | 16, 0x11320000, 0u << 26 | 1u << 25 | 0x0C7u << 16 | 24, 0x11110000 };
    uint32_t topo[2] = { 0x784B0000, 0x0F };
    uint32_t ps[12] = { 0x7820000A, 0x1000 };
    ps[6] = 1;
    uint32_t cvs[11] = { 0x78150009 };
    cmd(s, c, cvs, 11); cmd(s, c, vbs, 5); cmd(s, c, ves, 7); cmd(s, c, topo, 2); cmd(s, c, ps, 12);
    cmd(s, c, prim, 7);
    uint32_t p = rt_px(31, 15);
    printf("    maschera: punto (31,15) = %08x\n", p);
    controlla(((p >> 16) & 0xFF) >= 158 && ((p >> 16) & 0xFF) <= 162 && ((p >> 8) & 0xFF) >= 62 && ((p >> 8) & 0xFF) <= 65,
              "maschera R8: rosso a metà sopra la pulizia");
    controlla(rt_px(2, 2) == 0xFF4080BFu, "fuori dalla maschera resta la pulizia");
    d3_report(s, 120);
    D3Own *o = &d->own[0];
    controlla(o->px && o->w == 64 && o->h == 32, "attribuzione: immagine dello schermo seguita");
    uint32_t id_mask = o->px ? o->px[15 * 64 + 31] >> 12 : 0, id_clear = o->px ? o->px[2 * 64 + 2] >> 12 : 0;
    controlla(id_mask && id_clear && id_mask != id_clear && d->wlist[id_clear]->kind == 3 && d->wlist[id_mask]->kind == 0,
              "attribuzione: la pulizia e la maschera sono due scrittori");
    controlla(o->px && (o->px[2 * 64 + 2] & 0xFFF) == 0x48B, "attribuzione: colore a 4 bit della pulizia");
}

/* F12: profondità (WM_HZ_OP + LESS) e copia fra immagini con le posizioni tirate dal VS */
static void prova_f12b(HmlIgd *s, GtCtx *c)
{
    D3 *d = s->d3;
    /* render target pulito a nero; profondità D32_FLOAT 64x32 in tiling Y a 0x700000, pulita a 1.0 */
    for (int y = 0; y < 32; y++) {
        for (int x = 0; x < 64; x++) {
            D3Surf f = { .tile = 2, .pitch = 512, .base = 0x400000 };
            put32(d3_texel(&f, x, y, 4), 0xFF000000u);
        }
    }
    uint32_t db[8] = { 0x78050006, 0u << 29 | 1u << 28 | 1u << 18 | (256 - 1), 0x700000, 0, 31u << 18 | 63u << 4 };
    uint32_t cp[3] = { 0x78040001, 0, 1 };
    float one = 1.0f;
    memcpy(&cp[1], &one, 4);
    uint32_t hz[5] = { 0x78520003, 1u << 30, 0, 32u << 16 | 64, 0 };
    uint32_t ds[4] = { 0x784E0002, 1u | 2u | 2u << 5, 0, 0 };              /* scrittura + test LESS */
    cmd(s, c, db, 8); cmd(s, c, cp, 3); cmd(s, c, hz, 5); cmd(s, c, ds, 4);
    float z0;
    memcpy(&z0, mem + 0x700000, 4);
    controlla(z0 == 1.0f && d->n_hz_clear == 1, "WM_HZ_OP: profondità pulita a 1.0");
    /* due rettangoli in punti con il colore dei vertici: il primo a z 0.5 (verde), il secondo a z 0.7 (rosso) */
    struct { float x, y, z, w; uint8_t c[4]; } q[6];
    float vp6[6] = { 32, -16, 1, 32, 16, 0 };                       /* viewport con m22 = 1, m32 = 0 */
    memcpy(mem + SBA_DYN + 0xC0, vp6, sizeof(vp6));
    uint32_t vbs[5] = { 0x78080003, 0u << 26 | 20, 0x650000, 0, sizeof(q) };
    uint32_t ves[5] = { 0x78090003, 0u << 26 | 1u << 25 | 0x000u << 16 | 0, 0x11110000, 0u << 26 | 1u << 25 | 0x0C7u << 16 | 16,
                        0x11110000 };
    uint32_t topo[2] = { 0x784B0000, 0x04 };
    uint32_t ps[12] = { 0x7820000A, 0x3000 };
    ps[6] = 1;
    uint32_t bl[2] = { 0x78240000, 0x100 | 1 };                     /* blend spento */
    uint32_t cvs[11] = { 0x78150009 };
    cmd(s, c, cvs, 11); cmd(s, c, vbs, 5); cmd(s, c, ves, 5); cmd(s, c, topo, 2); cmd(s, c, ps, 12); cmd(s, c, bl, 2);
    for (int pass = 0; pass < 2; pass++) {
        float z = pass ? 0.7f : 0.5f;
        uint8_t col[4] = { pass ? 255 : 0, pass ? 0 : 255, 0, 255 };
        float xy[6][2] = { { 4, 4 }, { 20, 4 }, { 20, 12 }, { 4, 4 }, { 20, 12 }, { 4, 12 } };
        for (int k = 0; k < 6; k++) {
            q[k].x = xy[k][0] + pass * 8;
            q[k].y = xy[k][1];
            q[k].z = z;
            q[k].w = 1;
            memcpy(q[k].c, col, 4);
        }
        memcpy(mem + 0x650000, q, sizeof(q));
        uint32_t prim[7] = { 0x7B000005, 0, 6, 0, 1, 0, 0 };
        cmd(s, c, prim, 7);
    }
    printf("    profondità: (6,6) = %08x (14,6) = %08x (26,6) = %08x\n", rt_px(6, 6), rt_px(14, 6), rt_px(26, 6));
    controlla(rt_px(6, 6) == 0xFF00FF00u && rt_px(14, 6) == 0xFF00FF00u, "profondità: il verde davanti resta");
    controlla(rt_px(26, 6) == 0xFFFF0000u, "profondità: il rosso dove non c'era niente");
    controlla(d->z_fail > 0, "profondità: punti scartati contati");
    uint32_t ds0[4] = { 0x784E0002, 0, 0, 0 };
    cmd(s, c, ds0, 4);
    /* copia: texture uguale al render target (64x32 X, passo 512) a 0x480000 con un disegno, VS che legge un buffer */
    for (int y = 0; y < 32; y++) {
        for (int x = 0; x < 64; x++) {
            D3Surf f = { .tile = 2, .pitch = 512, .base = 0x480000 };
            put32(d3_texel(&f, x, y, 4), 0xFF000000u | (uint32_t)(x * 4) << 8 | (uint32_t)y * 8);
        }
    }
    surface(SBA_SURF + 0xC0, 0x0C0, 2, 64, 32, 512, 0x480000);
    send(SBA_INST + 0x4000, 10, 3);
    send(SBA_INST + 0x4010, 6, 1u << 31);
    uint32_t vs[9] = { 0x78100007, 0x4000 };
    vs[7] = 1;
    uint32_t ves2[3] = { 0x78090001, 0u << 26 | 1u << 25 | 0x000u << 16 | 0, 0x22220000 };
    uint32_t ps2[12] = { 0x7820000A, 0x1000 };
    ps2[6] = 1;
    cmd(s, c, vs, 9); cmd(s, c, ves2, 3); cmd(s, c, ps2, 12);
    uint32_t prim[7] = { 0x7B000005, 0, 6, 0, 1, 0, 0 };
    cmd(s, c, prim, 7);
    printf("    copia: (10,20) = %08x\n", rt_px(10, 20));
    controlla(d->n_copy == 1 && rt_px(10, 20) == (0xFF000000u | 40u << 8 | 160u) && rt_px(63, 31) == (0xFF000000u | 252u << 8 | 248u),
              "copia fra immagini con le posizioni tirate dal VS");
    /* texture-colore=on: PS con due campionature, [0] una maschera R8, [1] una texture B8G8R8A8 verde: il colore viene
     * dalla seconda */
    put32(SBA_SURF + 4, 0xC0);
    put32(SBA_SURF + 8, 0x100);
    surface(SBA_SURF + 0xC0, 0x140, 0, 8, 8, 8, 0x510000);
    surface(SBA_SURF + 0x100, 0x0C0, 0, 8, 8, 32, 0x520000);
    for (int k = 0; k < 64; k++) {
        put32(0x520000 + 4 * k, 0xFF00FF00u);
    }
    send(SBA_INST + 0x5000, 2, 1 | 0 << 8);
    send(SBA_INST + 0x5010, 2, 2 | 0 << 8);
    send(SBA_INST + 0x5020, 5, 1u << 31 | 0xCu << 14 | 0);
    uint32_t vbs3[5] = { 0x78080003, 0u << 26 | 24, 0x600000, 0, 72 };
    uint32_t ves3[5] = { 0x78090003, 0u << 26 | 1u << 25 | 0x000u << 16 | 0, 0x11110000, 0u << 26 | 1u << 25 | 0x085u << 16 | 16,
                         0x11320000 };
    uint32_t vs3[9] = { 0x78100007, 0x2000 };
    vs3[7] = 1;
    uint32_t ps3[12] = { 0x7820000A, 0x5000 };
    ps3[6] = 1;
    uint32_t topo3[2] = { 0x784B0000, 0x0F };
    cmd(s, c, vs3, 9); cmd(s, c, vbs3, 5); cmd(s, c, ves3, 5); cmd(s, c, ps3, 12); cmd(s, c, topo3, 2);
    cmd(s, c, prim, 7);
    printf("    texture-colore: (31,15) = %08x\n", rt_px(31, 15));
    controlla(d->n_texc == 1 && rt_px(31, 15) == 0xFF00FF00u, "texture-colore: il colore dalla texture a 4 canali");
    /* yuv=on: [1] luminanza R8 = 63, [2] crominanza R8G8 = 102, 240 (rosso in BT.709 video) */
    surface(SBA_SURF + 0x100, 0x106, 0, 8, 8, 16, 0x530000);
    for (int k = 0; k < 64; k++) {
        mem[0x510000 + k] = 63;
        mem[0x530000 + 2 * k] = 102;
        mem[0x530000 + 2 * k + 1] = 240;
    }
    s->d3yuv = true;
    cmd(s, c, prim, 7);
    uint32_t py = rt_px(31, 15);
    printf("    yuv: (31,15) = %08x\n", py);
    controlla(d->n_yuv == 1 && ((py >> 16) & 0xFF) >= 250 && ((py >> 8) & 0xFF) <= 6 && (py & 0xFF) <= 6, "yuv: rosso dal video a due piani");
    s->d3yuv = false;
    /* lettura-rt=on: PS che campiona, legge il render target e lo scrive, blend spento: diventa «sopra» premoltiplicato.
     * Texel rosso 0,5 con alfa 0,5 sopra il rosso pieno: rosso pieno e alfa 1 (senza: rosso 128) */
    surface(SBA_SURF + 0x100, 0x0C0, 0, 8, 8, 32, 0x540000);
    put32(SBA_SURF + 4, 0x100);
    for (int k = 0; k < 64; k++) {
        put32(0x540000 + 4 * k, 0x80800000u);
    }
    send(SBA_INST + 0x6000, 2, 1 | 0 << 8);
    send(SBA_INST + 0x6010, 5, 0xDu << 14 | 0);
    send(SBA_INST + 0x6020, 5, 1u << 31 | 0xCu << 14 | 0);
    uint32_t ps4[12] = { 0x7820000A, 0x6000 };
    ps4[6] = 1;
    s->d3rtr = true;
    cmd(s, c, ps4, 12);
    cmd(s, c, prim, 7);
    uint32_t pr = rt_px(31, 15);
    printf("    lettura-rt: (31,15) = %08x\n", pr);
    controlla(d->n_rtr == 1 && ((pr >> 16) & 0xFF) >= 250 && (pr >> 24) >= 250, "lettura-rt: blend dello shader come «sopra»");
    d3_report(s, 180);
}

int main(void)
{
    mem = g_malloc0(MEM);
    HmlIgd s = { .d3d = true };
    GtCtx c = { .e = 0, .lrca = 0x1000 };
    prova(&s, &c);
    /* di nuovo, con la memoria letta e scritta un punto per volta (pagine che non sono RAM) */
    memset(mem, 0, MEM);
    slow_pages = 1;
    HmlIgd s2 = { .d3d = true };
    prova(&s2, &c);
    /* F12: con attribuzione=on, pulizia-gen9=on e maschere=on */
    memset(mem, 0, MEM);
    slow_pages = 0;
    HmlIgd s3 = { .d3d = true, .d3attr = true, .d3clr9 = true, .d3mask = true };
    prova(&s3, &c);
    prova_f12(&s3, &c);
    s3.d3ds = s3.d3copy = s3.d3grad = s3.d3texc = true;
    prova_f12b(&s3, &c);
    if (errori) {
        printf("PROVA 3D: %d errori\n", errori);
        return 1;
    }
    printf("PROVA 3D OK\n");
    return 0;
}
