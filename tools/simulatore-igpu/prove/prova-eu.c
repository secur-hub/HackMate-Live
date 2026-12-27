/* Prova dell'interprete EU di hml-igd (hml-igd-eu.h, eu=on) fuori da QEMU: una memoria finta, kernel VS e PS scritti
 * qui a mano con le codifiche del PRM di Gen9 (istruzioni intere e compatte, align1 e align16, SEND e SENDS), i comandi
 * Gen9 di alcuni disegni e il controllo dei punti scritti. Nessun kernel di macOS. Atteso: «PROVA EU OK»; esce con 1
 * se qualcosa non va.
 *   mkdir -p /tmp/q/qemu && touch /tmp/q/qemu/rcu.h
 *   cc -Wall -Wextra -I/tmp/q -o prova-eu prova-eu.c $(pkg-config --cflags --libs glib-2.0) -lm && ./prova-eu */
#include <stdio.h>
#include <stdint.h>
#include <stdbool.h>
#include <string.h>
#include <inttypes.h>
#include <time.h>
#include <stdarg.h>
#include <stdlib.h>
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

typedef struct HmlIgd {
    bool d3d, eu, d3attr, d3clr9, d3mask, d3ds, d3copy, d3grad, d3texc, d3yuv, d3rtr, eu_lod, eu_salti, eu_masc, eu_alt;
    uint32_t eu_tempo, eu_kmax, eu_near;
    char *eu_trace, *eu_sup;
    struct D3 *d3;
    struct Eu *eu_st;
    uint64_t blt_done, blt_px, blt_skipped;
} HmlIgd;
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


#define HML_EU
#include "../hml-igd-3d.h"
#include "../hml-igd-eu.h"

/* --- un piccolo assemblatore Gen9 (codifiche del PRM, volume 7) ------------------------------------------------ */
static int errori;

static void controlla(int ok, const char *cosa)
{
    printf("%s %s\n", ok ? "ok " : "NO ", cosa);
    errori += !ok;
}

enum { T_UD = 0, T_D = 1, T_UW = 2, T_W = 3, T_F = 7, T_HF = 10 };       /* tipi dei registri */
enum { I_UD = 0, I_D = 1, I_F = 7, I_V = 6, I_VF = 5 };                  /* tipi degli immediati */

typedef struct Opd {
    int file;                       /* 0 ARF, 1 GRF, 3 immediato */
    int nr, sub, type, vs, w, hs;   /* vs/w/hs già codificati */
    uint32_t imm;
    int neg, abs;
} Opd;

static Opd G(int nr, int sub, int type) { Opd o = { 1, nr, sub, type, 4, 3, 1, 0, 0, 0 }; return o; }   /* <8;8,1> */
static Opd S(int nr, int sub, int type) { Opd o = { 1, nr, sub, type, 0, 0, 0, 0, 0, 0 }; return o; }   /* <0;1,0> */
static Opd IM(uint32_t v, int type) { Opd o = { 3, 0, 0, type, 0, 0, 0, v, 0, 0 }; return o; }
static Opd IMF(float f) { uint32_t v; memcpy(&v, &f, 4); return IM(v, I_F); }
static Opd FLG(void) { Opd o = { 0, 0x30, 0, T_UD, 0, 0, 1, 0, 0, 0 }; return o; }

static uint8_t *kp;                 /* dove si scrive il kernel */
static uint32_t kn;                 /* byte scritti */

static void put(const uint32_t w[4]) { memcpy(kp + kn, w, 16); kn += 16; }

static int esz(int n) { return n == 1 ? 0 : n == 2 ? 1 : n == 4 ? 2 : n == 8 ? 3 : n == 16 ? 4 : 5; }

/* istruzione align1 a 1 o 2 sorgenti */
static void alu(uint32_t w[4], int op, int n, Opd d, Opd s0, Opd s1, int cmod)
{
    memset(w, 0, 16);
    eu_setbits(w, 6, 0, op);
    eu_setbits(w, 23, 21, esz(n));
    eu_setbits(w, 27, 24, cmod);
    eu_setbits(w, 36, 35, d.file);
    eu_setbits(w, 40, 37, d.type);
    eu_setbits(w, 52, 48, d.sub);
    eu_setbits(w, 60, 53, d.nr);
    eu_setbits(w, 62, 61, d.hs);
    eu_setbits(w, 42, 41, s0.file);
    eu_setbits(w, 46, 43, s0.type);
    if (s0.file == 3) {
        eu_setbits(w, 127, 96, s0.imm);
    } else {
        eu_setbits(w, 68, 64, s0.sub);
        eu_setbits(w, 76, 69, s0.nr);
        eu_setbits(w, 77, 77, s0.abs);
        eu_setbits(w, 78, 78, s0.neg);
        eu_setbits(w, 81, 80, s0.hs);
        eu_setbits(w, 84, 82, s0.w);
        eu_setbits(w, 88, 85, s0.vs);
    }
    if (s1.file >= 0) {
        eu_setbits(w, 90, 89, s1.file);
        eu_setbits(w, 94, 91, s1.type);
        if (s1.file == 3) {
            eu_setbits(w, 127, 96, s1.imm);
        } else {
            eu_setbits(w, 100, 96, s1.sub);
            eu_setbits(w, 108, 101, s1.nr);
            eu_setbits(w, 109, 109, s1.abs);
            eu_setbits(w, 110, 110, s1.neg);
            eu_setbits(w, 113, 112, s1.hs);
            eu_setbits(w, 116, 114, s1.w);
            eu_setbits(w, 120, 117, s1.vs);
        }
    }
}

static Opd NONE(void) { Opd o = { -1, 0, 0, 0, 0, 0, 0, 0, 0, 0 }; return o; }

static void A(int op, int n, Opd d, Opd s0, Opd s1) { uint32_t w[4]; alu(w, op, n, d, s0, s1, 0); put(w); }
static void A1(int op, int n, Opd d, Opd s0) { A(op, n, d, s0, NONE()); }

/* compattazione (solo per la prova): cerca le voci nelle tabelle; false se non si può */
static int cerca(const uint32_t *t, int n, uint32_t v) { for (int i = 0; i < n; i++) if (t[i] == v) return i; return -1; }
static int cerca16(const uint16_t *t, int n, uint32_t v) { for (int i = 0; i < n; i++) if (t[i] == v) return i; return -1; }

static bool compatta(const uint32_t w[4], uint32_t c[2])
{
    if (eu_is3src(eu_bits(w, 6, 0))) {
        return false;
    }
    uint32_t ctl = eu_bits(w, 33, 31) << 16 | eu_bits(w, 23, 12) << 4 | eu_bits(w, 10, 9) << 2 | eu_bits(w, 34, 34) << 1 |
                   eu_bits(w, 8, 8);
    uint32_t dt = eu_bits(w, 63, 61) << 18 | eu_bits(w, 94, 89) << 12 | eu_bits(w, 46, 35);
    uint32_t sr = eu_bits(w, 100, 96) << 10 | eu_bits(w, 68, 64) << 5 | eu_bits(w, 52, 48);
    int ci = cerca(eu_ctl_tab, 32, ctl), di = cerca(eu_dt_tab, 32, dt), si = cerca16(eu_sub_tab, 32, sr);
    int s0 = cerca16(eu_src_tab, 32, eu_bits(w, 88, 77));
    bool imm = eu_bits(w, 42, 41) == 3 || eu_bits(w, 90, 89) == 3;
    int s1 = imm ? 0 : cerca16(eu_src_tab, 32, eu_bits(w, 120, 109));
    if (ci < 0 || di < 0 || si < 0 || s0 < 0 || s1 < 0) {
        return false;
    }
    uint32_t cc[4] = { 0, 0, 0, 0 };
    eu_setbits(cc, 6, 0, eu_bits(w, 6, 0));
    eu_setbits(cc, 7, 7, eu_bits(w, 30, 30));
    eu_setbits(cc, 12, 8, ci);
    eu_setbits(cc, 17, 13, di);
    eu_setbits(cc, 22, 18, si);
    eu_setbits(cc, 23, 23, eu_bits(w, 28, 28));
    eu_setbits(cc, 27, 24, eu_bits(w, 27, 24));
    eu_setbits(cc, 29, 29, 1);
    eu_setbits(cc, 34, 30, s0);
    eu_setbits(cc, 47, 40, eu_bits(w, 60, 53));
    eu_setbits(cc, 55, 48, eu_bits(w, 76, 69));
    if (imm) {
        int32_t v = (int32_t)eu_bits(w, 127, 96);
        if (v < -4096 || v > 4095) {
            return false;
        }
        eu_setbits(cc, 39, 35, ((uint32_t)v >> 8) & 31);
        eu_setbits(cc, 63, 56, (uint32_t)v & 0xFF);
    } else {
        eu_setbits(cc, 39, 35, s1);
        eu_setbits(cc, 63, 56, eu_bits(w, 108, 101));
    }
    /* verifica: l'espansione deve ridare la stessa istruzione */
    uint32_t back[4];
    eu_uncompact(cc, back);
    if (memcmp(back, w, 16)) {
        return false;
    }
    c[0] = cc[0];
    c[1] = cc[1];
    return true;
}

static int ncompatte;

static void AC(int op, int n, Opd d, Opd s0, Opd s1)
{
    uint32_t w[4], c[2];
    alu(w, op, n, d, s0, s1, 0);
    if (compatta(w, c)) {
        memcpy(kp + kn, c, 8);
        kn += 8;
        ncompatte++;
    } else {
        put(w);
    }
}

/* istruzione a 3 sorgenti align16 (mad, lrp); scalare = sorgente replicata */
static void A3(int op, int n, int dnr, int s0nr, int s0sub, bool s0rep, int s1nr, int s1sub, bool s1rep, int s2nr,
               int s2sub, bool s2rep)
{
    uint32_t w[4] = { 0 };
    eu_setbits(w, 6, 0, op);
    eu_setbits(w, 8, 8, 1);
    eu_setbits(w, 23, 21, esz(n));
    eu_setbits(w, 45, 43, 0);                                   /* F */
    eu_setbits(w, 48, 46, 0);
    eu_setbits(w, 63, 56, dnr);
    eu_setbits(w, 52, 49, 0xF);
    int nr[3] = { s0nr, s1nr, s2nr }, sub[3] = { s0sub, s1sub, s2sub };
    bool rep[3] = { s0rep, s1rep, s2rep };
    for (int k = 0; k < 3; k++) {
        int b = 64 + 21 * k;
        eu_setbits(w, b, b, rep[k]);
        eu_setbits(w, b + 8, b + 1, 0xE4);                     /* xyzw */
        eu_setbits(w, b + 11, b + 9, sub[k] / 4);
        eu_setbits(w, b + 19, b + 12, nr[k]);
    }
    put(w);
}

static void SENDI(int n, int sfid, int dst, int src, uint32_t desc, bool eot, int op)
{
    uint32_t w[4] = { 0 };
    eu_setbits(w, 6, 0, op);
    eu_setbits(w, 23, 21, esz(n));
    eu_setbits(w, 27, 24, sfid);
    eu_setbits(w, 36, 35, 1);
    eu_setbits(w, 40, 37, T_UD);
    eu_setbits(w, 60, 53, dst);
    eu_setbits(w, 42, 41, 1);
    eu_setbits(w, 46, 43, T_UD);
    eu_setbits(w, 76, 69, src);
    eu_setbits(w, 90, 89, 3);
    eu_setbits(w, 94, 91, I_UD);
    eu_setbits(w, 126, 96, desc);
    eu_setbits(w, 127, 127, eot);
    put(w);
}

static void SENDS(int n, int sfid, int dst, int src0, int src1, uint32_t desc, int exmlen, bool eot)
{
    uint32_t w[4] = { 0 };
    eu_setbits(w, 6, 0, 0x33);
    eu_setbits(w, 23, 21, esz(n));
    eu_setbits(w, 27, 24, sfid);
    eu_setbits(w, 35, 35, 1);
    eu_setbits(w, 36, 36, 1);
    eu_setbits(w, 60, 53, dst);
    eu_setbits(w, 51, 44, src1);
    eu_setbits(w, 42, 41, 1);
    eu_setbits(w, 76, 69, src0);
    eu_setbits(w, 67, 64, exmlen);
    eu_setbits(w, 126, 96, desc);
    eu_setbits(w, 127, 127, eot);
    put(w);
}

/* salti: if/else/endif con JIP e UIP in byte relativi all'istruzione */
static uint32_t BR(int op, int n, int pred)
{
    uint32_t w[4] = { 0 };
    eu_setbits(w, 6, 0, op);
    eu_setbits(w, 23, 21, esz(n));
    eu_setbits(w, 19, 16, pred);
    put(w);
    return kn - 16;
}

static void patch(uint32_t at, int32_t jip, int32_t uip)
{
    uint32_t w[4];
    memcpy(w, kp + at, 16);
    eu_setbits(w, 127, 96, (uint32_t)jip);
    eu_setbits(w, 95, 64, (uint32_t)uip);
    memcpy(kp + at, w, 16);
}

static uint32_t desc(int mlen, int rlen, bool hdr, uint32_t fn) { return (uint32_t)mlen << 25 | (uint32_t)rlen << 20 | (uint32_t)hdr << 19 | fn; }

/* --- memoria e stato ------------------------------------------------------------------------------------------- */
static void put32(uint64_t a, uint32_t v) { memcpy(mem + a, &v, 4); }
static void putf(uint64_t a, float v) { memcpy(mem + a, &v, 4); }

static void cmd(HmlIgd *s, GtCtx *c, const uint32_t *d, uint32_t n)
{
    d3_cmd(s, c, d, n, n, true, 0);
}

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
    memset(mem + at, 0, 64);
    put32(at + 0, 1u << 29 | fmt << 18 | tile << 12);
    put32(at + 8, (h - 1) << 16 | (w - 1));
    put32(at + 12, pitch - 1);
    put32(at + 32, (uint32_t)base);
    put32(at + 36, (uint32_t)(base >> 32));
}

/* VS: header = handles, VUE posto 0 vuoto, posto 1 = posizione * c0, posto 2 = coordinate; SENDS con EOT */
static void scrivi_vs(uint32_t at)
{
    kp = mem + SBA_INST + at;
    kn = 0;
    AC(0x01, 8, G(20, 0, T_UD), G(1, 0, T_UD), NONE());
    for (int k = 0; k < 4; k++) {
        AC(0x01, 8, G(21 + k, 0, T_F), IM(0, I_F), NONE());
    }
    AC(0x41, 8, G(25, 0, T_F), G(3, 0, T_F), S(2, 0, T_F));   /* x * c0 */
    AC(0x41, 8, G(26, 0, T_F), G(4, 0, T_F), S(2, 0, T_F));
    AC(0x01, 8, G(27, 0, T_F), G(5, 0, T_F), NONE());
    AC(0x01, 8, G(28, 0, T_F), G(6, 0, T_F), NONE());
    for (int k = 0; k < 4; k++) {
        AC(0x01, 8, G(29 + k, 0, T_F), G(7 + k, 0, T_F), NONE());
    }
    SENDS(8, 6, 0, 20, 29, desc(9, 0, true, 7), 4, true);       /* URB SIMD8 write, posto 0 */
}

/* PS SIMD16 con texture: pln u, v; sample; mad (align16); scrittura del render target */
static void scrivi_ps_tex(uint32_t at)
{
    kp = mem + SBA_INST + at;
    kn = 0;
    A(0x5A, 16, G(10, 0, T_F), S(7, 0, T_F), G(2, 0, T_F));
    A(0x5A, 16, G(12, 0, T_F), S(7, 16, T_F), G(2, 0, T_F));
    SENDI(16, 2, 20, 10, desc(4, 8, false, 2u << 17 | 0u << 12 | 0u << 8 | 1), false, 0x31);
    A3(0x5B, 16, 20, 6, 0, true, 20, 0, false, 6, 4, true);    /* R = c0 + R * c1 */
    SENDI(16, 5, 0, 20, desc(8, 0, false, 12u << 14 | 0u << 8 | 0), true, 0x32);
}

/* PS SIMD8: u < 0,5 -> rosso, altrimenti verde (cmp, if/else/endif); blu = inv(2) */
static void scrivi_ps_if(uint32_t at)
{
    kp = mem + SBA_INST + at;
    kn = 0;
    A(0x5A, 8, G(10, 0, T_F), S(5, 0, T_F), G(2, 0, T_F));
    {
        uint32_t w[4];
        alu(w, 0x10, 8, FLG(), G(10, 0, T_F), IMF(0.5f), 5);   /* cmp.l f0.0 */
        eu_setbits(w, 36, 35, 0);
        eu_setbits(w, 60, 53, 0x00);                            /* destinazione null */
        put(w);
    }
    uint32_t i_if = BR(0x22, 8, 1);
    A1(0x01, 8, G(20, 0, T_F), IMF(1.0f));
    A1(0x01, 8, G(21, 0, T_F), IMF(0.0f));
    uint32_t i_else = BR(0x24, 8, 0);
    A1(0x01, 8, G(20, 0, T_F), IMF(0.0f));
    A1(0x01, 8, G(21, 0, T_F), IMF(1.0f));
    uint32_t i_endif = BR(0x25, 8, 0);
    patch(i_if, (int32_t)(i_else - i_if), (int32_t)(i_endif - i_if));
    patch(i_else, (int32_t)(i_endif - i_else), (int32_t)(i_endif - i_else));
    patch(i_endif, 16, 0);
    {
        uint32_t w[4];
        alu(w, 0x38, 8, G(22, 0, T_F), IMF(2.0f), NONE(), 1);  /* math.inv */
        put(w);
    }
    A1(0x01, 8, G(23, 0, T_F), IMF(1.0f));
    SENDI(8, 5, 0, 20, desc(4, 0, false, 12u << 14 | 4u << 8 | 0), true, 0x31);
}

static void prova(HmlIgd *s, GtCtx *c)
{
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
    put32(SBA_DYN + 0x40 + 12, 2u << 6 | 2u << 3);                  /* sampler: CLAMP, punto più vicino */
    put32(SBA_DYN + 0x80 + 4, 0);                                   /* blend spento */
    putf(SBA_DYN + 0xC0 + 0, 32); putf(SBA_DYN + 0xC0 + 4, -16); putf(SBA_DYN + 0xC0 + 12, 32); putf(SBA_DYN + 0xC0 + 16, 16);
    /* costanti: VS c0 = 1; PS c0 = 0, c1 = 1 */
    putf(0x620000, 1.0f);
    putf(0x621000, 0.0f);
    putf(0x621004, 1.0f);
    scrivi_vs(0x2000);
    scrivi_ps_tex(0x1000);
    /* vertici: posizione float4 in NDC + coordinate float2, passo 24 */
    float vb[3][6] = { { 0.5f, -0.5f, 0, 1, 1, 1 }, { -0.5f, -0.5f, 0, 1, 0, 1 }, { -0.5f, 0.5f, 0, 1, 0, 0 } };
    memcpy(mem + 0x600000, vb, sizeof(vb));
    uint32_t vbs[5] = { 0x78080003, 0u << 26 | 24, 0x600000, 0, sizeof(vb) };
    uint32_t ves[5] = { 0x78090003, 0u << 26 | 1u << 25 | 0x000u << 16 | 0, 0x11110000, 0u << 26 | 1u << 25 | 0x085u << 16 | 16,
                        0x11320000 };
    uint32_t topo[2] = { 0x784B0000, 0x0F };
    uint32_t bt[2] = { 0x782A0000, 0 }, sp[2] = { 0x782F0000, 0x40 }, bl[2] = { 0x78240000, 0x80 | 1 };
    uint32_t vp[2] = { 0x78210000, 0xC0 };
    cmd(s, c, vbs, 5); cmd(s, c, ves, 5); cmd(s, c, topo, 2);
    cmd(s, c, bt, 2); cmd(s, c, sp, 2); cmd(s, c, bl, 2); cmd(s, c, vp, 2);
    uint32_t cvs[11] = { 0x78150009, 1, 0, 0x620000, 0 };
    uint32_t cps[11] = { 0x78170009, 1, 0, 0x621000, 0 };
    cmd(s, c, cvs, 11); cmd(s, c, cps, 11);
    uint32_t vs[9] = { 0x78100007, 0x2000 };
    vs[6] = 2u << 20 | 1u << 11 | 0u << 4;                         /* GRF 2, 2 attributi dal posto 0 */
    vs[7] = 1 | 4;                                                  /* acceso, SIMD8 */
    uint32_t ps[12] = { 0x7820000A, 0x1000 };
    ps[6] = 2 | 1u << 11;                                           /* SIMD16, costanti */
    ps[7] = 6u << 16;                                               /* GRF 6 per costanti e attributi */
    uint32_t wm[2] = { 0x78140000, 1u << 11 };                     /* baricentriche prospettiche al punto */
    uint32_t pse[2] = { 0x784F0000, 1u << 31 | 1u << 8 };
    uint32_t sbe[6] = { 0x781F0004, 1u << 22 | 1u << 11 | 1u << 5 | 3u << 28, 0, 0, 0xFFFFFFFF, 0xFFFFFFFF };   /* 1 attributo dal posto 2 */
    cmd(s, c, vs, 9); cmd(s, c, ps, 12); cmd(s, c, wm, 2); cmd(s, c, pse, 2); cmd(s, c, sbe, 6);
    uint32_t dr[4] = { 0x79000002, 0, 31u << 16 | 63, 0 };
    cmd(s, c, dr, 4);
    uint32_t prim[7] = { 0x7B000005, 0, 3, 0, 1, 0, 0 };
    cmd(s, c, prim, 7);
    Eu *e = s->eu_st;
    printf("    istruzioni compatte nel VS: %d\n", ncompatte);
    controlla(ncompatte >= 8, "il VS usa istruzioni compatte");
    controlla(e && e->done == 1 && e->fallback == 0, "disegno eseguito con gli shader");
    controlla(e && e->vs_thr == 1, "un thread del VS");
    printf("    punti: %08x %08x %08x, scritti %" PRIu64 "\n", rt_px(16, 8), rt_px(47, 23), rt_px(31, 15), e ? e->pixels : 0);
    controlla(rt_px(16, 8) == 0xFF0000C8u, "angolo in alto a sinistra = texel (0,0)");
    controlla(rt_px(47, 23) == (0xFF0000C8u | 7u * 32 << 16 | 7u * 32 << 8), "angolo in basso a destra = texel (7,7)");
    controlla(rt_px(31, 15) == (0xFF0000C8u | 3u * 32 << 16 | 3u * 32 << 8), "centro = texel (3,3)");
    controlla(rt_px(15, 8) == 0 && rt_px(48, 8) == 0 && rt_px(16, 7) == 0 && rt_px(16, 24) == 0, "fuori dal rettangolo niente");
    controlla(e && e->pixels == 32 * 16, "512 punti scritti");

    /* secondo disegno: due triangoli (TRILIST), PS SIMD8 con if/else, math, cmp */
    scrivi_ps_if(0x3000);
    float vb2[6][6] = { { -1, -1, 0, 1, 0, 0 }, { 1, -1, 0, 1, 1, 0 }, { 1, 1, 0, 1, 1, 1 },
                        { -1, -1, 0, 1, 0, 0 }, { 1, 1, 0, 1, 1, 1 }, { -1, 1, 0, 1, 0, 1 } };
    memcpy(mem + 0x610000, vb2, sizeof(vb2));
    uint32_t vbs2[5] = { 0x78080003, 0u << 26 | 24, 0x610000, 0, sizeof(vb2) };
    uint32_t topo2[2] = { 0x784B0000, 0x04 };
    uint32_t ps2[12] = { 0x7820000A, 0x3000 };
    ps2[6] = 1;                                                     /* SIMD8, senza costanti */
    ps2[7] = 5u << 16;                                              /* attributi da g5 (R0, R1, bary g2-g3, g4 libero) */
    cmd(s, c, vbs2, 5); cmd(s, c, topo2, 2); cmd(s, c, ps2, 12);
    uint32_t prim2[7] = { 0x7B000005, 0, 6, 0, 1, 0, 0 };
    cmd(s, c, prim2, 7);
    uint32_t pl = rt_px(10, 5), pr = rt_px(50, 20);
    printf("    sinistra %08x destra %08x\n", pl, pr);
    controlla(e && e->done == 2, "secondo disegno eseguito");
    controlla((pl & 0xFFFF00) == 0xFF0000 && (pl & 0xFF) >= 127 && (pl & 0xFF) <= 128, "sinistra rossa, blu = 1/2");
    controlla((pr & 0xFFFF00) == 0x00FF00 && (pr & 0xFF) >= 127 && (pr & 0xFF) <= 128, "destra verde, blu = 1/2");
    int full = 1;
    for (int y = 0; y < 32; y++) {
        for (int x = 0; x < 64; x++) {
            full &= (rt_px(x, y) >> 24) == 0xFF;
        }
    }
    controlla(full, "tutto il render target coperto (nessun buco fra i triangoli)");

    /* quarto disegno: VS che legge le posizioni da un buffer (VertexID dello SGVS, untyped surface read) e PS di
     * una sola istruzione (scrittura replicata dalle costanti), con il blend «sopra» (alfa della sorgente) */
    kp = mem + SBA_INST + 0x5000;
    kn = 0;
    A(0x09, 8, G(10, 0, T_UD), G(2, 0, T_UD), IM(4, I_UD));        /* indirizzo = VertexID * 16 */
    SENDI(8, 12, 12, 10, desc(1, 4, false, 1u << 14 | 0x20u << 8 | 2), false, 0x31);
    AC(0x01, 8, G(20, 0, T_UD), G(1, 0, T_UD), NONE());
    for (int k = 0; k < 4; k++) {
        AC(0x01, 8, G(21 + k, 0, T_F), IM(0, I_F), NONE());
        AC(0x01, 8, G(25 + k, 0, T_F), G(12 + k, 0, T_F), NONE());
    }
    SENDI(8, 6, 0, 20, desc(9, 0, true, 7), true, 0x31);
    kp = mem + SBA_INST + 0x6000;
    kn = 0;
    SENDI(16, 5, 0, 4, desc(1, 0, false, 12u << 14 | 1u << 8 | 0), true, 0x32);
    float pos[4][4] = { { -1, -1, 0, 1 }, { 0, -1, 0, 1 }, { -1, 1, 0, 1 }, { 0, 1, 0, 1 } };
    memcpy(mem + 0x640000, pos, sizeof(pos));
    put32(SBA_SURF + 0x200 + 8, 0xC0);                              /* binding table del VS: [2] = buffer */
    surface(SBA_SURF + 0xC0, 0x0D8, 0, 64, 1, 1, 0x640000);
    put32(SBA_SURF + 0xC0, 4u << 29 | 0x0D8u << 18);
    putf(0x622000, 1.0f); putf(0x622004, 0.0f); putf(0x622008, 0.0f); putf(0x62200C, 0.5f);
    put32(SBA_DYN + 0x80 + 4, 1u << 31 | 0x03u << 26 | 0x13u << 21 | 0x03u << 13 | 0x13u << 8);
    uint32_t btvs[2] = { 0x78260000, 0x200 };
    uint32_t ves4[3] = { 0x78090001, 0u << 26 | 1u << 25 | 0x0D7u << 16 | 0, 0x22220000 };
    uint32_t sgvs[2] = { 0x784A0000, 1u << 15 | 0u << 13 | 0 };
    uint32_t topo4[2] = { 0x784B0000, 0x05 };
    uint32_t vs4[9] = { 0x78100007, 0x5000 };
    vs4[6] = 2u << 20 | 1u << 11;
    vs4[7] = 1 | 4;
    uint32_t cvs0[11] = { 0x78150009, 0, 0, 0, 0 };
    uint32_t cps4[11] = { 0x78170009, 1, 0, 0x622000, 0 };
    uint32_t ps4[12] = { 0x7820000A, 0x6000 };
    ps4[6] = 2 | 1u << 11;
    ps4[7] = 4u << 16;                                              /* costanti da g4 (R0, R1, bary g2-g3) */
    cmd(s, c, btvs, 2); cmd(s, c, ves4, 3); cmd(s, c, sgvs, 2); cmd(s, c, topo4, 2); cmd(s, c, vs4, 9);
    cmd(s, c, cvs0, 11); cmd(s, c, cps4, 11); cmd(s, c, ps4, 12);
    uint32_t prim4[7] = { 0x7B000005, 0, 4, 0, 1, 0, 0 };
    cmd(s, c, prim4, 7);
    uint32_t pb = rt_px(10, 5), pg = rt_px(50, 20), pe = rt_px(31, 5), pf = rt_px(32, 5);
    printf("    con il blend: sinistra %08x destra %08x bordo %08x %08x\n", pb, pg, pe, pf);
    controlla(e && e->done == 3, "VS con lettura dal buffer eseguito");
    controlla(((pb >> 16) & 0xFF) == 0xFF && ((pb >> 8) & 0xFF) == 0 && (pb & 0xFF) >= 0x3F && (pb & 0xFF) <= 0x41 &&
              (pb >> 24) >= 0xBE && (pb >> 24) <= 0xC0, "blend sopra: rosso, blu 1/4, alfa 3/4");
    controlla(pg == pr && pe != pl && pf == rt_px(33, 5), "a destra della metà niente blend");
    put32(SBA_DYN + 0x80 + 4, 0);
    cmd(s, c, vbs, 5); cmd(s, c, ves, 5);
    uint32_t sgvs0[2] = { 0x784A0000, 0 };
    cmd(s, c, sgvs0, 2);

    /* quinto disegno: cr0, lettura del render target, scratch, scrittura a due sorgenti con il blend della seconda */
    kp = mem + SBA_INST + 0x7000;
    kn = 0;
    {
        Opd cr = { 0, 0x80, 0, T_UD, 0, 0, 1, 0, 0, 0 };
        A1(0x01, 1, cr, IM(0x10, I_UD));
    }
    SENDI(8, 5, 10, 0, desc(1, 4, false, 13u << 14 | 1u << 8 | 0), false, 0x32);
    for (int k = 0; k < 4; k++) {
        A1(0x01, 8, G(21 + k, 0, T_F), G(10 + k, 0, T_F));
    }
    SENDI(8, 10, 0, 20, desc(5, 0, true, 0x18u << 14 | 3u << 12 | 2), false, 0x31);
    SENDI(8, 10, 30, 20, desc(1, 4, true, 0x10u << 14 | 3u << 12 | 2), false, 0x31);
    for (int k = 0; k < 4; k++) {
        Opd n0 = G(30 + k, 0, T_F);
        n0.neg = 1;
        A(0x40, 8, G(40 + k, 0, T_F), n0, IMF(1.0f));
        A1(0x01, 8, G(44 + k, 0, T_F), IMF(0.5f));
    }
    SENDI(8, 5, 0, 40, desc(8, 0, false, 12u << 14 | 2u << 8 | 0), true, 0x32);
    put32(SBA_DYN + 0x80 + 4, 1u << 31 | 0x0Au << 26 | 0x1Au << 21 | 0x0Au << 13 | 0x1Au << 8);
    float vb5[4][6] = { { 0.5f, -1, 0, 1, 0, 0 }, { 1, -1, 0, 1, 0, 0 }, { 0.5f, 1, 0, 1, 0, 0 }, { 1, 1, 0, 1, 0, 0 } };
    memcpy(mem + 0x650000, vb5, sizeof(vb5));
    uint32_t vbs5[5] = { 0x78080003, 0u << 26 | 24, 0x650000, 0, sizeof(vb5) };
    uint32_t ps5[12] = { 0x7820000A, 0x7000 };
    ps5[6] = 1;
    ps5[7] = 5u << 16;
    cmd(s, c, vs, 9); cmd(s, c, vbs5, 5); cmd(s, c, topo4, 2); cmd(s, c, cvs, 11); cmd(s, c, ps5, 12);
    uint32_t before = rt_px(40, 20);
    cmd(s, c, prim4, 7);
    uint32_t p5 = rt_px(50, 20), p5b = rt_px(40, 20);
    printf("    lettura del render target e due sorgenti: %08x (prima %08x), fuori %08x\n", p5, pr, p5b);
    controlla(e && e->done == 4, "quinto disegno eseguito");
    controlla(p5 == 0x80808080u, "colore invertito a metà con il blend della seconda sorgente");
    controlla(p5b == before, "fuori dalla striscia niente");
    put32(SBA_DYN + 0x80 + 4, 0);

    /* terzo disegno: un PS con un'istruzione che qui non c'è (call): torna alla strada di disegno-3d */
    kp = mem + SBA_INST + 0x4000;
    kn = 0;
    {
        uint32_t w[4] = { 0x2C | 3u << 21, 0, 0, 0 };
        put(w);
    }
    SENDI(8, 5, 0, 20, desc(4, 0, false, 12u << 14 | 4u << 8 | 0), true, 0x31);
    uint32_t ps3[12] = { 0x7820000A, 0x4000 };
    ps3[6] = 1;
    uint64_t drawn = s->d3->drawn;
    cmd(s, c, ps3, 12);
    cmd(s, c, prim2, 7);
    controlla(e && e->fallback == 1, "kernel con call: contato fra i ritorni");
    (void)pe;
    controlla(s->d3->drawn == drawn + 1 || s->d3->skip_color + s->d3->skip_complex > 0, "disegnato (o saltato) da disegno-3d");
    d3_report(s, 60);
    eu_report(s, 60);
}

/* prova delle sole istruzioni: regioni, tipi, align16, flag, salti, sovrapposizioni */
static void prova_istruzioni(void)
{
    static uint8_t code[4096];
    EuThr *t = g_malloc0(sizeof(EuThr));
    EuDraw dw = { 0 };
    Eu e0 = { 0 };
    dw.e = &e0;
    t->dw = &dw;
    kp = code;
    kn = 0;
    /* g10 = 0..7 (V), g11 = g10 * 2 + 1 (W -> D), g12.0 = somma con un salto all'indietro (while) */
    A1(0x01, 8, G(10, 0, T_D), IM(0x76543210, I_V));
    A(0x41, 8, G(11, 0, T_D), G(10, 0, T_D), IM(2, I_D));
    A(0x40, 8, G(11, 0, T_D), G(11, 0, T_D), IM(1, I_D));
    /* mov con sovrapposizione: g12 = g11 spostato di un posto (g12.1 = g11.0 ...) letto prima di scrivere */
    A1(0x01, 8, G(12, 0, T_D), G(11, 0, T_D));
    {
        Opd d = G(12, 4, T_D);
        Opd s0 = G(12, 0, T_D);
        A1(0x01, 4, d, s0);
    }
    /* sel.ge = massimo; and, shl, asr con negativi; mov F -> D (troncato), D -> F */
    A(0x02, 8, G(13, 0, T_D), G(10, 0, T_D), IM(4, I_D));
    {
        uint32_t w[4];
        alu(w, 0x02, 8, G(13, 0, T_D), G(10, 0, T_D), IM(4, I_D), 4);
        put(w);
    }
    A1(0x01, 8, G(14, 0, T_F), IMF(-2.75f));
    A1(0x01, 8, G(15, 0, T_D), G(14, 0, T_F));
    A(0x0C, 8, G(16, 0, T_D), G(15, 0, T_D), IM(1, I_D));
    /* HF: mov F -> HF e ritorno */
    {
        Opd d = G(17, 0, T_HF);
        A1(0x01, 8, d, IMF(0.333333f));
        Opd s0 = { 1, 17, 0, T_HF, 4, 3, 1, 0, 0, 0 };
        A1(0x01, 8, G(18, 0, T_F), s0);
    }
    /* align16 dp4: g19 = dot(g10 come float, g10) per gruppi di 4 */
    A1(0x01, 8, G(20, 0, T_F), G(10, 0, T_D));
    {
        uint32_t w[4] = { 0 };
        eu_setbits(w, 6, 0, 0x54);
        eu_setbits(w, 8, 8, 1);
        eu_setbits(w, 23, 21, 3);
        eu_setbits(w, 36, 35, 1); eu_setbits(w, 40, 37, T_F); eu_setbits(w, 60, 53, 19); eu_setbits(w, 51, 48, 0xF);
        eu_setbits(w, 42, 41, 1); eu_setbits(w, 46, 43, T_F); eu_setbits(w, 76, 69, 20); eu_setbits(w, 88, 85, 3);
        eu_setbits(w, 65, 64, 0); eu_setbits(w, 67, 66, 1); eu_setbits(w, 81, 80, 2); eu_setbits(w, 83, 82, 3);
        eu_setbits(w, 90, 89, 1); eu_setbits(w, 94, 91, T_F); eu_setbits(w, 108, 101, 20); eu_setbits(w, 120, 117, 3);
        eu_setbits(w, 97, 96, 0); eu_setbits(w, 99, 98, 1); eu_setbits(w, 113, 112, 2); eu_setbits(w, 115, 114, 3);
        put(w);
    }
    /* mezza precisione sulla strada veloce: g28 = g17 + g17 (HF), g29 = g28 come F */
    A(0x40, 8, G(28, 0, T_HF), (Opd){ 1, 17, 0, T_HF, 4, 3, 1, 0, 0, 0 }, (Opd){ 1, 17, 0, T_HF, 4, 3, 1, 0, 0, 0 });
    A1(0x01, 8, G(29, 0, T_F), (Opd){ 1, 28, 0, T_HF, 4, 3, 1, 0, 0, 0 });
    /* jmpi in avanti sopra 32 byte che non sono istruzioni */
    {
        uint32_t w[4] = { 0x20, 0, 0, 32 };
        put(w);
        uint32_t junk[4] = { 0x2C | 3u << 21, 0, 0, 0 };
        put(junk);
        put(junk);
    }
    /* if/else fatto con due jmpi (il blocco else si raggiunge solo con il salto) */
    {
        uint32_t w[4];
        alu(w, 0x10, 8, FLG(), G(10, 0, T_D), IM(4, I_D), 5);  /* cmp.l f0.0: canale 0 vero */
        eu_setbits(w, 36, 35, 0);
        eu_setbits(w, 60, 53, 0);
        put(w);
        uint32_t j1 = kn;
        uint32_t jw[4] = { 0x20 | 1u << 16, 0, 0, 0 };          /* (f0.0) jmpi ELSE */
        put(jw);
        A1(0x01, 8, G(30, 0, T_D), IM(1, I_D));
        uint32_t j2 = kn;
        uint32_t jw2[4] = { 0x20, 0, 0, 0 };                    /* jmpi END */
        put(jw2);
        uint32_t lelse = kn;
        A1(0x01, 8, G(30, 0, T_D), IM(2, I_D));
        uint32_t lend = kn;
        uint32_t t1 = lelse - (j1 + 16), t2 = lend - (j2 + 16);
        memcpy(kp + j1 + 12, &t1, 4);
        memcpy(kp + j2 + 12, &t2, 4);
    }
    /* interi a 64 bit (Q) e madm (qui come mad) */
    {
        enum { T_Q = 9 };
        A1(0x01, 8, G(24, 0, T_Q), G(10, 0, T_D));
        A(0x40, 8, G(24, 0, T_Q), G(24, 0, T_Q), G(24, 0, T_Q));
        A3(0x5D, 8, 26, 20, 0, false, 20, 0, false, 20, 0, false);
    }
    /* ciclo: g21.0 = 0; ripeti g21 += 1 finché g21 < 5 (per canale: canale i si ferma a max(5, ...)) */
    A1(0x01, 8, G(21, 0, T_D), IM(0, I_D));
    uint32_t top = kn;
    A(0x40, 8, G(21, 0, T_D), G(21, 0, T_D), IM(1, I_D));
    {
        uint32_t w[4];
        alu(w, 0x10, 8, FLG(), G(21, 0, T_D), G(10, 0, T_D), 5);   /* cmp.l f0.0 g21 < g10 */
        eu_setbits(w, 36, 35, 0);
        eu_setbits(w, 60, 53, 0);
        put(w);
    }
    uint32_t wh = BR(0x27, 8, 1);
    patch(wh, (int32_t)top - (int32_t)wh, 0);
    SENDI(8, 0, 0, 0, desc(1, 0, false, 0), true, 0x31);
    EuProg *p = eu_build(code, kn, 0, NULL, false);
    controlla(p->bad == NULL, "kernel di prova decodificato");
    if (p->bad) {
        printf("    motivo: %s\n", p->why);
        return;
    }
    memset(t->r, 0, EU_R_SIZE);
    t->disp = 0xFF;
    int rc = eu_run(t, p, NULL);
    controlla(rc == 0, "eseguito fino all'EOT");
    int32_t *g = (int32_t *)t->r;
    controlla(g[10 * 8 + 5] == 5 && g[11 * 8 + 7] == 15, "V immediato, mul, add");
    controlla(g[12 * 8 + 0] == 1 && g[12 * 8 + 1] == 1 && g[12 * 8 + 2] == 3 && g[12 * 8 + 4] == 7, "regioni sovrapposte lette prima");
    controlla(g[13 * 8 + 2] == 4 && g[13 * 8 + 6] == 6, "sel.ge (massimo)");
    controlla(g[15 * 8] == -2 && g[16 * 8] == -1, "float -> intero troncato, asr");
    float f18;
    memcpy(&f18, &g[18 * 8 + 3], 4);
    controlla(fabsf(f18 - 0.333333f) < 0.0005f, "mezza precisione andata e ritorno");
    float f19a, f19b;
    memcpy(&f19a, &g[19 * 8 + 1], 4);
    memcpy(&f19b, &g[19 * 8 + 6], 4);
    controlla(f19a == 14.0f && f19b == 126.0f, "dp4 align16 (0+1+4+9, 16+25+36+49)");
    controlla(g[21 * 8 + 0] == 1 && g[21 * 8 + 3] == 3 && g[21 * 8 + 7] == 7, "while con canali che escono in momenti diversi");
    int64_t q5;
    memcpy(&q5, t->r + 24 * 32 + 5 * 8, 8);
    float m3;
    memcpy(&m3, &g[26 * 8 + 3], 4);
    controlla(q5 == 10 && m3 == 12.0f, "interi a 64 bit, madm");
    controlla(g[30 * 8 + 0] == 2 && g[30 * 8 + 7] == 2, "if/else con jmpi: il blocco raggiunto solo dal salto è decodificato");
    float h29;
    memcpy(&h29, &g[29 * 8 + 2], 4);
    controlla(fabsf(h29 - 0.6667f) < 0.001f && p->ins[0].fastf == 0, "mezza precisione sulla strada veloce, jmpi sopra i dati");
    g_free(p->ins);
    g_free(p);
    g_free(t);
}


/* F18, eu-salti=on: jmpi con il salto in un registro e un'istruzione che non si sa fare (call) in un ramo else mai
 * preso: si esegue; se il ramo si prende, errore del thread (non del kernel intero) */
static EuProg *salti_kernel(uint8_t *code, int cm, bool tol)
{
    kp = code;
    kn = 0;
    A1(0x01, 1, G(40, 0, T_D), IM(16, I_D));                   /* g40.0 = 16: si salta un'istruzione */
    {
        uint32_t w[4] = { 0 };
        eu_setbits(w, 6, 0, 0x20);
        eu_setbits(w, 90, 89, 1);
        eu_setbits(w, 94, 91, T_D);
        eu_setbits(w, 108, 101, 40);
        put(w);
    }
    A1(0x01, 8, G(41, 0, T_D), IM(1, I_D));                    /* saltata */
    A1(0x01, 8, G(42, 0, T_D), IM(2, I_D));
    {
        uint32_t w[4];
        alu(w, 0x10, 8, FLG(), G(42, 0, T_D), IM(100, I_D), cm);
        eu_setbits(w, 36, 35, 0);
        eu_setbits(w, 60, 53, 0);
        put(w);
    }
    uint32_t i_if = BR(0x22, 8, 1);
    A1(0x01, 8, G(43, 0, T_D), IM(3, I_D));
    uint32_t i_else = BR(0x24, 8, 0);
    {
        uint32_t junk[4] = { 0x2C | 3u << 21, 0, 0, 0 };
        put(junk);
    }
    uint32_t i_endif = BR(0x25, 8, 0);
    patch(i_if, (int32_t)(i_else - i_if), (int32_t)(i_endif - i_if));
    patch(i_else, (int32_t)(i_endif - i_else), (int32_t)(i_endif - i_else));
    patch(i_endif, 16, 0);
    SENDI(8, 0, 0, 0, desc(1, 0, false, 0), true, 0x31);
    return eu_build(code, kn, 1, NULL, tol);
}

static void prova_salti(void)
{
    static uint8_t code[1024];
    EuThr *t = g_malloc0(sizeof(EuThr));
    EuDraw dw = { 0 };
    Eu e0 = { 0 };
    dw.e = &e0;
    t->dw = &dw;
    EuProg *p0 = salti_kernel(code, 5, false);
    controlla(p0->bad != NULL, "eu-salti spento: kernel con call non eseguibile (come prima)");
    EuProg *p = salti_kernel(code, 5, true);
    printf("    eu-salti: motivo %s, non decodificate %d, jmpi da registro %d\n", p->bad ? p->why : "-", p->nbad, p->njreg);
    controlla(!p->bad && p->nbad == 1 && p->njreg == 1, "eu-salti: kernel eseguibile, call segnata, jmpi da registro");
    memset(t->r, 0, EU_R_SIZE);
    t->disp = 0xFF;
    int rc = eu_run(t, p, NULL);
    int32_t *g = (int32_t *)t->r;
    controlla(rc == 0 && g[41 * 8] == 0 && g[42 * 8 + 7] == 2 && g[43 * 8 + 3] == 3, "jmpi da registro e ramo else mai preso");
    EuProg *p2 = salti_kernel(code, 3, true);                   /* g42 > 100 falso: si entra nell'else con la call */
    memset(t->r, 0, EU_R_SIZE);
    t->err = NULL;
    rc = eu_run(t, p2, NULL);
    printf("    eu-salti, ramo preso: rc %d, errore %s\n", rc, t->err ? t->err : "-");
    controlla(rc < 0 && t->err && strstr(t->err, "call"), "istruzione non decodificata eseguita: errore del thread");
    g_free(p0->ins); g_free(p0); g_free(p->ins); g_free(p); g_free(p2->ins); g_free(p2);
    g_free(t);
}

/* F20, eu-maschere=on: un PS che, come il compositore del riquadro dell'utente, parte da sr0.2 (Dispatch Mask) per la
 * maschera dei punti vivi (f0.0 = sr0.2, f0.0 = ~f0.0, f1.0 = ~f0.0) e scrive solo con il predicato f1.0. Con sr0 letto
 * come zero (prima) non scrive nessun canale; con eu-maschere=on scrive i canali accesi della maschera. */
static Opd ARF(int nr, int sub, int type) { Opd o = { 0, nr, sub, type, 0, 0, 0, 0, 0, 0 }; return o; }   /* <0;1,0> */
static Opd ARFD(int nr, int sub, int type) { Opd o = { 0, nr, sub, type, 0, 0, 1, 0, 0, 0 }; return o; }

static EuProg *masc_kernel(uint8_t *code, bool on)
{
    kp = code;
    kn = 0;
    A1(0x01, 1, ARFD(0x30, 0, T_UW), ARF(0x70, 8, T_UD));      /* mov(1) f0.0:uw = sr0.2:ud */
    A1(0x04, 1, ARFD(0x30, 0, T_UW), ARF(0x30, 0, T_UW));      /* not(1) f0.0 = ~f0.0 (punti uccisi) */
    A1(0x04, 1, ARFD(0x30, 4, T_UW), ARF(0x30, 0, T_UW));      /* not(1) f1.0 = ~f0.0 (punti vivi) */
    A1(0x01, 1, G(30, 0, T_UD), ARF(0x40, 0, T_UD));           /* g30.0 = ce0 */
    A1(0x01, 1, G(30, 4, T_UD), ARF(0x70, 12, T_UD));          /* g30.1 = sr0.3 */
    {
        uint32_t w[4];
        alu(w, 0x01, 16, G(20, 0, T_F), IMF(1.0f), NONE(), 0); /* (+f1.0) mov(16) g20 = 1.0 */
        eu_setbits(w, 19, 16, 1);
        eu_setbits(w, 33, 33, 1);
        put(w);
    }
    SENDI(16, 0, 0, 0, desc(1, 0, false, 0), true, 0x31);
    eu_masc_ok = on;
    EuProg *p = eu_build(code, kn, 1, NULL, false);
    eu_masc_ok = false;
    return p;
}

static void prova_maschere(void)
{
    static uint8_t code[1024];
    EuThr *t = g_malloc0(sizeof(EuThr));
    EuDraw dw = { 0 };
    Eu e0 = { 0 };
    dw.e = &e0;
    t->dw = &dw;
    const uint32_t dmask = 0x0F35;                              /* punti accesi; i subspan mandati sono interi */
    for (int on = 0; on < 2; on++) {
        EuProg *p = masc_kernel(code, on);
        memset(t->r, 0, EU_R_SIZE);
        t->disp = 0xFFFF;
        t->err = NULL;
        eu_set_masc(t, on, dmask);
        int rc = eu_run(t, p, NULL);
        const float *g20 = (const float *)(t->r + 32 * 20);
        uint32_t got = 0, ce0, vm;
        for (int ch = 0; ch < 16; ch++) {
            got |= (uint32_t)(g20[ch] == 1.0f) << ch;
        }
        memcpy(&ce0, t->r + 32 * 30, 4);
        memcpy(&vm, t->r + 32 * 30 + 4, 4);
        printf("    eu-maschere=%s: rc %d (%s), canali scritti %04x, ce0 %04x, sr0.3 %04x, letture sr0 nei kernel %u\n",
               on ? "on" : "off", rc, t->err ? t->err : "-", got, ce0, vm, eu_arf_rd[7]);
        if (on) {
            controlla(rc == 0 && got == dmask && ce0 == 0xFFFF && vm == 0xFFFF,
                      "eu-maschere=on: sr0.2 = punti accesi, sr0.3 = subspan, ce0 = canali attivi; il predicato f1.0 scrive i punti accesi");
        } else {
            controlla(rc == 0 && got == 0, "eu-maschere spento: sr0 si legge zero e nessun canale si scrive (come prima)");
        }
        g_free(p->ins);
        g_free(p);
    }
    g_free(t);
}

/* misura (con PROVA_EU_TEMPO=1): un rettangolo 1920x1080 con texture, PS SIMD16, filtro bilineare */
static void misura(void)
{
    memset(mem, 0, MEM);
    slow_pages = 0;
    HmlIgd s = { .d3d = true, .eu = true };
    GtCtx c = { .e = 0, .lrca = 0x2000 };
    uint32_t sba[19] = { 0x61010011 };
    sba[4] = SBA_SURF | 1; sba[6] = SBA_DYN | 1; sba[10] = SBA_INST | 1;
    cmd(&s, &c, sba, 19);
    put32(SBA_SURF + 0, 0x40);
    put32(SBA_SURF + 4, 0x80);
    surface(SBA_SURF + 0x40, 0x0C0, 2, 1920, 1080, 7680, 0x1000000);
    surface(SBA_SURF + 0x80, 0x0C0, 3, 512, 512, 2048, 0x2000000);
    put32(SBA_DYN + 0x40, 1u << 17 | 1u << 14);                    /* bilineare */
    put32(SBA_DYN + 0x40 + 12, 0);
    putf(SBA_DYN + 0xC0 + 0, 960); putf(SBA_DYN + 0xC0 + 4, -540); putf(SBA_DYN + 0xC0 + 12, 960); putf(SBA_DYN + 0xC0 + 16, 540);
    putf(0x620000, 1.0f);
    putf(0x621004, 1.0f);
    scrivi_vs(0x2000);
    scrivi_ps_tex(0x1000);
    float vb[3][6] = { { 1, -1, 0, 1, 1, 1 }, { -1, -1, 0, 1, 0, 1 }, { -1, 1, 0, 1, 0, 0 } };
    memcpy(mem + 0x600000, vb, sizeof(vb));
    uint32_t vbs[5] = { 0x78080003, 0u << 26 | 24, 0x600000, 0, sizeof(vb) };
    uint32_t ves[5] = { 0x78090003, 0u << 26 | 1u << 25 | 0x000u << 16 | 0, 0x11110000, 0u << 26 | 1u << 25 | 0x085u << 16 | 16,
                        0x11320000 };
    uint32_t topo[2] = { 0x784B0000, 0x0F };
    uint32_t bt[2] = { 0x782A0000, 0 }, sp[2] = { 0x782F0000, 0x40 }, bl[2] = { 0x78240000, 0x80 | 1 };
    uint32_t vp[2] = { 0x78210000, 0xC0 };
    uint32_t cvs[11] = { 0x78150009, 1, 0, 0x620000, 0 };
    uint32_t cps[11] = { 0x78170009, 1, 0, 0x621000, 0 };
    uint32_t vs[9] = { 0x78100007, 0x2000 };
    vs[6] = 2u << 20 | 1u << 11;
    vs[7] = 1 | 4;
    uint32_t ps[12] = { 0x7820000A, 0x1000 };
    ps[6] = 2 | 1u << 11;
    ps[7] = 6u << 16;
    uint32_t wm[2] = { 0x78140000, 1u << 11 };
    uint32_t pse[2] = { 0x784F0000, 1u << 31 | 1u << 8 };
    uint32_t sbe[6] = { 0x781F0004, 1u << 22 | 1u << 11 | 1u << 5 | 3u << 28, 0, 0, 0xFFFFFFFF, 0xFFFFFFFF };
    uint32_t dr[4] = { 0x79000002, 0, 1079u << 16 | 1919, 0 };
    uint32_t prim[7] = { 0x7B000005, 0, 3, 0, 1, 0, 0 };
    cmd(&s, &c, vbs, 5); cmd(&s, &c, ves, 5); cmd(&s, &c, topo, 2); cmd(&s, &c, bt, 2); cmd(&s, &c, sp, 2);
    cmd(&s, &c, bl, 2); cmd(&s, &c, vp, 2); cmd(&s, &c, cvs, 11); cmd(&s, &c, cps, 11); cmd(&s, &c, vs, 9);
    cmd(&s, &c, ps, 12); cmd(&s, &c, wm, 2); cmd(&s, &c, pse, 2); cmd(&s, &c, sbe, 6); cmd(&s, &c, dr, 4);
    cmd(&s, &c, prim, 7);                                           /* la prima volta: kernel e pagine */
    int64_t t0 = get_clock();
    uint64_t px0 = s.eu_st->pixels;
    for (int i = 0; i < 3; i++) {
        s.d3->win_ns = 0;                                           /* qui niente protezione del 95% */
        cmd(&s, &c, prim, 7);
    }
    int64_t dt = (get_clock() - t0) / 3;
    printf("misura: 1920x1080 con texture bilineare: %.1f ms, %.1f ns per punto, punti %" PRIu64 "\n", dt / 1e6,
           (double)dt / (1920.0 * 1080), (s.eu_st->pixels - px0) / 3);
}


/* --- F18: livelli mip, scelta del LOD, filtro trilineare, render target a un LOD > 0, canali scambiati (SCS),
 * eu-tempo ed eu-kernel. Texture 64x64 B8G8R8A8 in tiling Y con 7 livelli (HALIGN 4, VALIGN 4), ogni livello di un
 * colore; le posizioni dei livelli sono scritte qui a mano dal PRM (LOD1 sotto LOD0, LOD2 a destra di LOD1, poi in
 * giù): (0,0) (0,64) (32,64) (32,80) (32,88) (32,92) (32,96) */
static const uint32_t lv_x[7] = { 0, 0, 32, 32, 32, 32, 32 }, lv_y[7] = { 0, 64, 64, 80, 88, 92, 96 };
enum { L_RT = 0x1000000, L_TEX = 0x1100000, L_R8 = 0x1200000, L_RT2 = 0x1300000 };

static uint32_t lv_col(int l) { return 0xFF000000u | (uint32_t)(10 + 40 * l) << 16 | (uint32_t)(200 - 20 * l) << 8 | (uint32_t)(30 * l); }

static uint32_t l_px(uint64_t base, uint32_t tile, uint32_t pitch, int x, int y)
{
    D3Surf f = { .tile = tile, .pitch = pitch, .base = base };
    uint32_t v;
    memcpy(&v, mem + d3_texel(&f, x, y, 4), 4);
    return v;
}

static bool l_near(uint32_t a, uint32_t b, int tol)
{
    for (int k = 0; k < 32; k += 8) {
        int d = (int)((a >> k) & 0xFF) - (int)((b >> k) & 0xFF);
        if (d < -tol || d > tol) {
            return false;
        }
    }
    return true;
}

/* PS SIMD16: [mov lod] pln u, v; sample (tipo) dalla texture 1; scrittura del render target 0 */
static void scrivi_ps_lod(uint32_t at, int type, float lod, int pad)
{
    kp = mem + SBA_INST + at;
    kn = 0;
    for (int i = 0; i < pad; i++) {                             /* kernel lungo: mov inutili */
        A1(0x01, 16, G(40, 0, T_F), G(40, 0, T_F));
    }
    int r = 10, ml = 4;
    if (type == 2) {                                            /* sample_l: lod, u, v */
        A1(0x01, 16, G(10, 0, T_F), IMF(lod));
        r = 12;
        ml = 6;
    }
    A(0x5A, 16, G(r, 0, T_F), S(7, 0, T_F), G(2, 0, T_F));
    A(0x5A, 16, G(r + 2, 0, T_F), S(7, 16, T_F), G(2, 0, T_F));
    SENDI(16, 2, 20, 10, desc(ml, 8, false, 2u << 17 | (uint32_t)type << 12 | 0u << 8 | 1), false, 0x31);
    SENDI(16, 5, 0, 20, desc(8, 0, false, 12u << 14 | 0u << 8 | 0), true, 0x32);
}

typedef struct LodSet {
    uint32_t tex_fmt, tex_base, tex_pitch, tex_tile, tex_w, tex_h, smin, nmip, chsel;
    uint32_t mipf, minf, magf;
    uint32_t rt_lod;
    float x0, y0, x1, y1;           /* rettangolo in NDC */
    uint32_t ps;                    /* kernel del PS */
} LodSet;

static void l_draw(HmlIgd *s, GtCtx *c, const LodSet *k)
{
    uint32_t sba[19] = { 0x61010011 };
    sba[4] = SBA_SURF | 1; sba[6] = SBA_DYN | 1; sba[10] = SBA_INST | 1;
    cmd(s, c, sba, 19);
    put32(SBA_SURF + 0, 0x40);
    put32(SBA_SURF + 4, 0x80);
    surface(SBA_SURF + 0x40, 0x0C0, 3, 64, 64, 256, k->rt_lod ? L_RT2 : L_RT);
    put32(SBA_SURF + 0x40, 1u << 29 | 0x0C0u << 18 | 3u << 12 | 1u << 16 | 1u << 14);
    put32(SBA_SURF + 0x40 + 20, k->rt_lod);
    put32(SBA_SURF + 0x40 + 28, 0x977u << 16);
    surface(SBA_SURF + 0x80, k->tex_fmt, k->tex_tile, k->tex_w, k->tex_h, k->tex_pitch, k->tex_base);
    put32(SBA_SURF + 0x80, 1u << 29 | k->tex_fmt << 18 | k->tex_tile << 12 | 1u << 16 | 1u << 14);
    put32(SBA_SURF + 0x80 + 20, k->smin << 4 | k->nmip);
    put32(SBA_SURF + 0x80 + 28, k->chsel << 16);
    put32(SBA_DYN + 0x40, k->mipf << 20 | k->magf << 17 | k->minf << 14);
    put32(SBA_DYN + 0x40 + 4, 0u << 20 | (14u * 256) << 8);   /* Min LOD 0, Max LOD 14 */
    put32(SBA_DYN + 0x40 + 12, 2u << 6 | 2u << 3);             /* CLAMP */
    put32(SBA_DYN + 0x80 + 4, 0);
    float W = k->rt_lod ? 32 : 64;
    putf(SBA_DYN + 0xC0 + 0, W / 2); putf(SBA_DYN + 0xC0 + 4, -W / 2); putf(SBA_DYN + 0xC0 + 12, W / 2);
    putf(SBA_DYN + 0xC0 + 16, W / 2);
    putf(0x620000, 1.0f);
    putf(0x621000, 0.0f);
    putf(0x621004, 1.0f);
    scrivi_vs(0x2000);
    float vb[3][6] = { { k->x1, k->y0, 0, 1, 1, 1 }, { k->x0, k->y0, 0, 1, 0, 1 }, { k->x0, k->y1, 0, 1, 0, 0 } };
    memcpy(mem + 0x600000, vb, sizeof(vb));
    uint32_t vbs[5] = { 0x78080003, 0u << 26 | 24, 0x600000, 0, sizeof(vb) };
    uint32_t ves[5] = { 0x78090003, 0u << 26 | 1u << 25 | 0x000u << 16 | 0, 0x11110000, 0u << 26 | 1u << 25 | 0x085u << 16 | 16,
                        0x11320000 };
    uint32_t topo[2] = { 0x784B0000, 0x0F };
    uint32_t bt[2] = { 0x782A0000, 0 }, sp[2] = { 0x782F0000, 0x40 }, bl[2] = { 0x78240000, 0x80 | 1 };
    uint32_t vp[2] = { 0x78210000, 0xC0 };
    uint32_t cvs[11] = { 0x78150009, 1, 0, 0x620000, 0 };
    uint32_t cps[11] = { 0x78170009, 1, 0, 0x621000, 0 };
    uint32_t vs[9] = { 0x78100007, 0x2000 };
    vs[6] = 2u << 20 | 1u << 11;
    vs[7] = 1 | 4;
    uint32_t ps[12] = { 0x7820000A, k->ps };
    ps[6] = 2 | 1u << 11;
    ps[7] = 6u << 16;
    uint32_t wm[2] = { 0x78140000, 1u << 11 };
    uint32_t pse[2] = { 0x784F0000, 1u << 31 | 1u << 8 };
    uint32_t sbe[6] = { 0x781F0004, 1u << 22 | 1u << 11 | 1u << 5 | 3u << 28, 0, 0, 0xFFFFFFFF, 0xFFFFFFFF };
    uint32_t dr[4] = { 0x79000002, 0, 63u << 16 | 63, 0 };
    uint32_t prim[7] = { 0x7B000005, 0, 3, 0, 1, 0, 0 };
    cmd(s, c, vbs, 5); cmd(s, c, ves, 5); cmd(s, c, topo, 2); cmd(s, c, bt, 2); cmd(s, c, sp, 2);
    cmd(s, c, bl, 2); cmd(s, c, vp, 2); cmd(s, c, cvs, 11); cmd(s, c, cps, 11); cmd(s, c, vs, 9);
    cmd(s, c, ps, 12); cmd(s, c, wm, 2); cmd(s, c, pse, 2); cmd(s, c, sbe, 6); cmd(s, c, dr, 4);
    cmd(s, c, prim, 7);
}

static void prova_lod(void)
{
    memset(mem, 0, MEM);
    slow_pages = 0;
    GtCtx c = { .e = 0, .lrca = 0x3000 };
    D3Surf tf = { .tile = 3, .pitch = 256, .base = L_TEX };
    for (int l = 0; l < 7; l++) {
        int w = 64 >> l, h = 64 >> l;
        for (int y = 0; y < h; y++) {
            for (int x = 0; x < w; x++) {
                uint32_t v = lv_col(l);
                memcpy(mem + d3_texel(&tf, lv_x[l] + x, lv_y[l] + y, 4), &v, 4);
            }
        }
    }
    /* posizioni dei livelli calcolate dall'interprete = quelle del PRM scritte qui */
    {
        D3Surf f = { .w = 64, .h = 64 };
        f.raw[0] = 1u << 16 | 1u << 14;
        int ok = 1;
        for (int l = 0; l < 7; l++) {
            uint32_t ox, oy;
            eu_mip_pos(&f, l, &ox, &oy);
            ok &= ox == lv_x[l] && oy == lv_y[l];
        }
        f.raw[0] = 3u << 16 | 3u << 14;                         /* HALIGN 16, VALIGN 16: LOD2 a x 32, LOD3 a y 64+16 */
        uint32_t ox2, oy2, ox3, oy3, ox5, oy5;
        eu_mip_pos(&f, 2, &ox2, &oy2);
        eu_mip_pos(&f, 3, &ox3, &oy3);
        eu_mip_pos(&f, 5, &ox5, &oy5);
        ok &= ox2 == 32 && oy2 == 64 && ox3 == 32 && oy3 == 80 && oy5 == 112;
        f.raw[0] |= 1u << 28;                                   /* array: fetta 2 con QPitch 128 righe (campo 32) */
        f.raw[1] = 32;
        f.raw[4] = 2u << 7;
        uint32_t oxa, oya;
        eu_mip_pos(&f, 0, &oxa, &oya);
        ok &= oxa == 0 && oya == 256;
        controlla(ok, "mip: posizioni dei livelli (HALIGN/VALIGN 4 e 16) e fetta dell'array");
    }
    LodSet base = { .tex_fmt = 0x0C0, .tex_base = L_TEX, .tex_pitch = 256, .tex_tile = 3, .tex_w = 64, .tex_h = 64,
                    .smin = 0, .nmip = 6, .chsel = 0x977, .mipf = 1, .minf = 0, .magf = 0, .rt_lod = 0,
                    .x0 = -1, .y0 = 0.5f, .x1 = -0.5f, .y1 = 1, .ps = 0x8000 };
    scrivi_ps_lod(0x8000, 0, 0, 0);                             /* sample */
    scrivi_ps_lod(0x9000, 2, 3.0f, 0);                          /* sample_l 3 */
    scrivi_ps_lod(0xA000, 2, 1.5f, 0);                          /* sample_l 1,5 */
    scrivi_ps_lod(0xB000, 0x18, 0, 0);                          /* sample_lz */

    /* senza eu-lod: sempre il livello 0 (come prima) */
    HmlIgd s0 = { .d3d = true, .eu = true };
    l_draw(&s0, &c, &base);
    uint32_t p0 = l_px(L_RT, 3, 256, 5, 5);
    printf("    senza eu-lod: %08x (livello 0 %08x)\n", p0, lv_col(0));
    controlla(s0.eu_st->done == 1 && p0 == lv_col(0), "eu-lod spento: livello 0 come prima");

    HmlIgd s = { .d3d = true, .eu = true, .eu_lod = true };
    /* 1: rettangolo 16x16 con tutta la texture 64x64: 4 texel per punto, LOD 2 */
    memset(mem + L_RT, 0, 0x10000);
    l_draw(&s, &c, &base);
    uint32_t p1 = l_px(L_RT, 3, 256, 5, 5), p1b = l_px(L_RT, 3, 256, 15, 15);
    printf("    LOD dalle derivate: %08x %08x (livello 2 %08x)\n", p1, p1b, lv_col(2));
    controlla(p1 == lv_col(2) && p1b == lv_col(2), "sample: LOD 2 dalle derivate (16x16 su 64x64)");
    controlla(s.eu_st->lod_draws == 1 && s.eu_st->lod_hist[2] > 0, "contatori: disegno con LOD > 0, livello 2");
    /* 2: 32x32: LOD 1; con il filtro mip NONE: livello 0 (Base Mip Level 0) */
    LodSet k = base;
    k.x1 = 0; k.y0 = 0;
    l_draw(&s, &c, &k);
    controlla(l_px(L_RT, 3, 256, 20, 20) == lv_col(1), "sample: LOD 1 (32x32)");
    k.mipf = 0;
    l_draw(&s, &c, &k);
    controlla(l_px(L_RT, 3, 256, 20, 20) == lv_col(0), "filtro mip NONE: livello di base");
    /* 3: sample_l 3 */
    k = base;
    k.ps = 0x9000;
    l_draw(&s, &c, &k);
    controlla(l_px(L_RT, 3, 256, 7, 7) == lv_col(3), "sample_l: LOD 3 dal messaggio");
    /* 4: sample_l 1,5 con filtro mip LINEAR: metà livello 1 e metà livello 2 */
    k.ps = 0xA000;
    k.mipf = 3;
    l_draw(&s, &c, &k);
    uint32_t a = lv_col(1), b = lv_col(2), mid = 0xFF000000u;
    for (int sh = 0; sh < 24; sh += 8) {
        mid |= ((((a >> sh) & 0xFF) + ((b >> sh) & 0xFF) + 1) / 2) << sh;
    }
    uint32_t p4 = l_px(L_RT, 3, 256, 7, 7);
    printf("    trilineare: %08x (atteso %08x)\n", p4, mid);
    controlla(l_near(p4, mid, 1), "filtro trilineare: metà fra i livelli 1 e 2");
    /* 5: Surface Min LOD 1: la vista parte dal livello 1 (32x32), il 16x16 dà LOD 1 = livello assoluto 2 */
    k = base;
    k.smin = 1;
    k.nmip = 5;
    l_draw(&s, &c, &k);
    controlla(l_px(L_RT, 3, 256, 5, 5) == lv_col(2), "Surface Min LOD 1: livello assoluto 2");
    /* 6: sample_lz e limite MIP Count: con MIP Count 1 il 4x4 (LOD 4) si ferma al livello 1 */
    k = base;
    k.ps = 0xB000;
    l_draw(&s, &c, &k);
    controlla(l_px(L_RT, 3, 256, 5, 5) == lv_col(0), "sample_lz: livello 0");
    k = base;
    k.nmip = 1;
    k.x1 = -0.875f; k.y0 = 0.875f;                             /* 4x4 */
    l_draw(&s, &c, &k);
    controlla(l_px(L_RT, 3, 256, 1, 1) == lv_col(1), "MIP Count 1: LOD 4 limitato al livello 1");
    /* 7: render target a LOD 1: si scrive nel livello 1 (sotto il livello 0), non nel livello 0 */
    memset(mem + L_RT2, 0, 0x10000);
    k = base;
    k.rt_lod = 1;
    k.x0 = -1; k.x1 = 1; k.y0 = -1; k.y1 = 1;                   /* tutto il livello 1 (32x32) */
    k.ps = 0xB000;                                              /* sample_lz: livello 0 della texture */
    l_draw(&s, &c, &k);
    int in1 = 1, out0 = 1;
    for (int y = 0; y < 64; y++) {
        for (int x = 0; x < 64; x++) {
            out0 &= l_px(L_RT2, 3, 256, x, y) == 0;
        }
    }
    for (int y = 0; y < 32; y++) {
        for (int x = 0; x < 32; x++) {
            in1 &= l_px(L_RT2, 3, 256, x, 64 + y) == lv_col(0);
        }
    }
    printf("    render target a LOD 1: livello 0 vuoto %d, livello 1 pieno %d, a destra %08x\n", out0, in1,
           l_px(L_RT2, 3, 256, 32, 64));
    controlla(out0 && in1 && l_px(L_RT2, 3, 256, 32, 64) == 0 && s.eu_st->rt_lod > 0, "render target a LOD 1");
    /* 8: canali scambiati (SCS): R8_UNORM letto come alfa (0, 0, 0, R) e come grigio (R, R, R, 1) */
    for (int y = 0; y < 64; y++) {
        for (int x = 0; x < 64; x++) {
            mem[L_R8 + y * 64 + x] = 0x80;
        }
    }
    k = base;
    k.tex_fmt = 0x140; k.tex_base = L_R8; k.tex_pitch = 64; k.tex_tile = 0; k.nmip = 0; k.mipf = 0;
    k.chsel = 0 << 9 | 0 << 6 | 0 << 3 | 4;
    l_draw(&s, &c, &k);
    uint32_t pa = l_px(L_RT, 3, 256, 5, 5);
    k.chsel = 4 << 9 | 4 << 6 | 4 << 3 | 1;
    l_draw(&s, &c, &k);
    uint32_t pg = l_px(L_RT, 3, 256, 5, 5);
    k.chsel = 0x977;
    l_draw(&s, &c, &k);
    uint32_t pr = l_px(L_RT, 3, 256, 5, 5);
    printf("    R8 con SCS: alfa %08x, grigio %08x, senza scambio %08x\n", pa, pg, pr);
    controlla(pa == 0x80000000u && pg == 0xFF808080u && pr == 0xFF800000u, "canali scambiati: A8 da R8, grigio, rosso");
    controlla(s.eu_st->fmt_scs[0x140] == 2, "contatore: R8 con i canali scambiati");
    controlla(s.eu_st->fallback == 0, "nessun disegno a disegno-3d");
    eu_report(&s, 1);

    /* eu-tempo: oltre il 60% del secondo il disegno torna a disegno-3d; con eu-tempo=100 no */
    HmlIgd st = { .d3d = true, .eu = true };
    l_draw(&st, &c, &base);
    st.d3->win_start = get_clock();
    st.d3->win_ns = 700000000;
    l_draw(&st, &c, &base);
    HmlIgd su = { .d3d = true, .eu = true, .eu_tempo = 100 };
    l_draw(&su, &c, &base);
    su.d3->win_start = get_clock();
    su.d3->win_ns = 990000000;
    l_draw(&su, &c, &base);
    printf("    eu-tempo: 60 -> ritorni %" PRIu64 ", 100 -> eseguiti %" PRIu64 " ritorni %" PRIu64 "\n", st.eu_st->fallback,
           su.eu_st->done, su.eu_st->fallback);
    controlla(st.eu_st->fallback == 1 && su.eu_st->done == 2 && su.eu_st->fallback == 0, "eu-tempo=100: nessun ritorno per il tempo");

    /* eu-traccia: i primi due thread del PS del primo disegno, istruzione per istruzione */
    HmlIgd sx = { .d3d = true, .eu = true, .eu_lod = true, .eu_trace = (char *)"1234:712897db2220d1f0", .eu_near = 0x40 };
    l_draw(&sx, &c, &base);
    controlla(sx.eu_st->trace_thr == 2 && sx.eu_st->done == 1, "eu-traccia: due thread seguiti");

    /* eu-kernel: un PS di 17 KB (1100 mov e poi il campione) non si esegue con 16384 byte, sì con eu-kernel=65536 */
    scrivi_ps_lod(0x10000, 0, 0, 1100);
    controlla(kn > 16384, "PS più lungo di 16 KB");
    k = base;
    k.ps = 0x10000;
    HmlIgd sk = { .d3d = true, .eu = true };
    l_draw(&sk, &c, &k);
    memset(mem + L_RT, 0, 0x10000);
    HmlIgd sl = { .d3d = true, .eu = true, .eu_kmax = 65536 };
    l_draw(&sl, &c, &k);
    printf("    eu-kernel: 16384 -> eseguiti %" PRIu64 ", 65536 -> eseguiti %" PRIu64 " (%08x)\n", sk.eu_st->done,
           sl.eu_st->done, l_px(L_RT, 3, 256, 5, 5));
    controlla(sk.eu_st->done == 0 && sl.eu_st->done == 1 && l_px(L_RT, 3, 256, 5, 5) == lv_col(0),
              "eu-kernel=65536: kernel di 17 KB eseguito");

    /* F21: un PS di più di 256 KB (40000 mov e poi il campione) non si esegue con eu-kernel=262144, sì con 1048576 */
    scrivi_ps_lod(0x10000, 0, 0, 40000);
    uint32_t klen = kn;
    controlla(klen > 262144 && 0x10000 + klen < 0x400000, "PS più lungo di 256 KB");
    memset(mem + L_RT, 0, 0x10000);
    HmlIgd sm = { .d3d = true, .eu = true, .eu_kmax = 262144 };
    l_draw(&sm, &c, &k);
    memset(mem + L_RT, 0, 0x10000);
    HmlIgd sn = { .d3d = true, .eu = true, .eu_kmax = 1048576 };
    l_draw(&sn, &c, &k);
    printf("    eu-kernel: 262144 -> eseguiti %" PRIu64 ", 1048576 -> eseguiti %" PRIu64 " (%08x, kernel %u byte)\n",
           sm.eu_st->done, sn.eu_st->done, l_px(L_RT, 3, 256, 5, 5), klen);
    controlla(sm.eu_st->done == 0 && sn.eu_st->done == 1 && l_px(L_RT, 3, 256, 5, 5) == lv_col(0),
              "eu-kernel=1048576: kernel di più di 256 KB eseguito");
}

/* F25, eu-alt=on: con il bit 16 della DW3 di 3DSTATE_VS (modo dei float alternativo) math inv di 0 dà il float più
 * grande e non l'infinito, e 0 per quel valore dà 0 e non NaN (il VS d8e2add6fe035368 del riquadro fa 1/0 e poi lo
 * moltiplica per gli zeri della sua matrice); cr0.0 bit 0 dice ALT. Spento, o con il bit a 0: IEEE come prima. */
static void prova_alt(void)
{
    static EuThr th;
    EuOp d = { .file = EU_O_REG, .type = EU_F }, z = { .file = EU_O_REG, .type = EU_F };
    for (int ch = 0; ch < 32; ch++) {
        d.off[ch] = (uint16_t)(32 * 10 + 4 * (ch & 7));
        z.off[ch] = (uint16_t)(32 * 11 + 4 * (ch & 7));
    }
    for (int k = 0; k < 4; k++) {
        bool on = k & 1, bit = k & 2;
        uint64_t n = 0;
        memset(th.r, 0, EU_R_SIZE);
        eu_set_alt(&th, on, bit ? 1u << 16 : 0, &n);
        eu_putf(&th, &d, 0, eu_math(1, eu_getf(&th, &z, 0), 0), 0);   /* r10.0 = 1 / r11.0 (= 0) */
        float inv, prod;
        memcpy(&inv, th.r + 32 * 10, 4);
        eu_putf(&th, &d, 1, eu_getf(&th, &z, 1) * eu_getf(&th, &d, 0), 0); /* r10.1 = 0 * r10.0 */
        memcpy(&prod, th.r + 32 * 10 + 4, 4);
        uint32_t cr;
        memcpy(&cr, th.r + EU_R_CR, 4);
        bool alt = on && bit;
        printf("    eu-alt=%s, DW3 bit 16=%d: 1/0 = %g, 0 * (1/0) = %g, cr0 = %u, contati %" PRIu64 "\n", on ? "on " : "off",
               bit, inv, prod, cr, n);
        controlla(alt ? inv == FLT_MAX && prod == 0 && cr == 1 : isinf(inv) && isnan(prod) && cr == 0,
                  alt ? "eu-alt: in ALT 1/0 = Fmax e 0 * Fmax = 0" : "eu-alt: in IEEE 1/0 = inf e 0 * inf = NaN");
        controlla(n == (uint64_t)bit, "eu-alt: thread che chiedono ALT contati");
    }
}

int main(void)
{
    if (getenv("PROVA_EU_TEMPO")) {
        mem = g_malloc0(MEM);
        misura();
        return 0;
    }
    mem = g_malloc0(MEM);
    prova_istruzioni();
    prova_salti();
    prova_maschere();
    HmlIgd s = { .d3d = true, .eu = true };
    GtCtx c = { .e = 0, .lrca = 0x1000 };
    prova(&s, &c);
    memset(mem, 0, MEM);
    slow_pages = 1;
    ncompatte = 0;
    HmlIgd s2 = { .d3d = true, .eu = true };
    prova(&s2, &c);
    /* F14: con attribuzione=on anche i disegni degli shader veri hanno uno scrittore (tipo 6) con dei punti */
    memset(mem, 0, MEM);
    slow_pages = 0;
    ncompatte = 0;
    HmlIgd s3 = { .d3d = true, .eu = true, .d3attr = true };
    prova(&s3, &c);
    {
        uint64_t px6 = 0;
        uint32_t n6 = 0;
        for (uint32_t i = 1; s3.d3 && i <= s3.d3->nwriters; i++) {
            if (s3.d3->wlist[i]->kind == 6) {
                n6++;
                px6 += s3.d3->wlist[i]->px_all;
            }
        }
        printf("attribuzione degli shader veri: %u scrittori, %" PRIu64 " punti\n", n6, px6);
        if (!n6 || !px6) {
            printf("ERRORE: attribuzione degli shader veri vuota\n");
            errori++;
        }
    }
    /* F20: eu-superficie segue il render target (0xc0) e la texture della prova: chi scrive, chi legge, quanti punti */
    memset(mem, 0, MEM);
    ncompatte = 0;
    {
        static char sup[] = "0xc0:0xc7:0x84";
        HmlIgd s4 = { .d3d = true, .eu = true, .eu_sup = sup };
        prova(&s4, &c);
        Eu *e4 = s4.eu_st;
        uint64_t px = 0, rd = 0, de = 0;
        for (int i = 0; e4 && i < e4->nsupe; i++) {
            px += e4->supe[i].px;
            rd += e4->supe[i].rd;
            de += e4->supe[i].d_eu;
        }
        printf("    eu-superficie: superfici %d, disegni %" PRIu64 ", punti %" PRIu64 ", letture %" PRIu64 ", righe %u\n",
               e4 ? e4->nsupe : 0, de, px, rd, e4 ? e4->sup_said : 0);
        controlla(e4 && e4->nsupe > 0 && de > 0 && px > 0 && e4->sup_said > 0,
                  "eu-superficie: render target seguito, disegni e punti contati, righe «eu traccia superficie»");
    }
    prova_lod();
    prova_alt();
    if (errori) {
        printf("PROVA EU: %d errori\n", errori);
        return 1;
    }
    printf("PROVA EU OK\n");
    return 0;
}
