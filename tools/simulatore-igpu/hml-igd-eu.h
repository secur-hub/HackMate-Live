/*
 * hml-igd-eu.h: interprete delle istruzioni EU di Gen9 per il disegno 3D di prova (opzione eu=on, spenta di base).
 *
 * Con disegno-3d=on (hml-igd-3d.h) il simulatore segue lo stato 3D e disegna i 3DPRIMITIVE «ad alto livello», senza
 * eseguire gli shader. Con eu=on, per ogni 3DPRIMITIVE si prova la strada vera:
 *   - i vertici si leggono come fa il VF (vertex element, istanze, VertexID/InstanceID dello SGVS);
 *   - il vertex shader (SIMD8) si esegue davvero, 8 vertici per volta, e scrive la VUE con i messaggi URB;
 *   - la posizione (VUE, posto 1) passa per la divisione prospettica e la viewport; triangoli, strisce, ventagli,
 *     quadrati e RECTLIST si rasterizzano a gruppi di 2x2 punti (subspan), con taglio (scissor, drawing rectangle);
 *   - il pixel shader (SIMD8, SIMD16 o SIMD32) si esegue davvero con il carico di Gen9 (R0, R1 con le coordinate,
 *     baricentriche, costanti, piani degli attributi per pln) e scrive con il messaggio di scrittura del render target,
 *     che usa il blend del BLEND_STATE;
 *   - i messaggi del campionatore (sample, sample_b/l/lz, ld, ld_lz, resinfo, gather4; punto più vicino o bilineare)
 *     e le letture di dati (OWord block, untyped, byte scattered, A64) leggono la memoria vera.
 * Le istruzioni compatte si espandono con le tabelle di Gen8/Gen9; i kernel cambiano indirizzo a ogni disegno, quindi si
 * decodificano una volta sola e si tengono in una cache per impronta. Se un kernel ha un'istruzione, una regione o un
 * messaggio che qui non c'è, il disegno torna alla strada di disegno-3d e il motivo si conta nel registro (righe
 * «d3d eu»). Nel registro solo numeri e nomi: mai i byte dei kernel.
 *
 * Riferimenti: i manuali pubblici di Intel (PRM Skylake/Kaby Lake, volume 2 per comandi e stati, volume 7
 * «3D-Media-GPGPU» per le istruzioni EU, i messaggi e i carichi dei thread); Mesa (brw_eu_inst.h, brw_eu_compact.c,
 * brw_thread_payload.cpp, genxml gen8/gen9, licenza MIT) solo come riscontro delle posizioni dei campi e delle tabelle
 * di compattazione, che sono dati dell'hardware. Codice scritto qui. Licenza: GPL-2.0-or-later, come QEMU.
 * Si include da hml-igd.c dopo hml-igd-3d.h, con HML_EU definito.
 */

#include <float.h>

#define EU_MAXINS     32768          /* istruzioni per kernel fino a 256 KB; oltre (eu-kernel > 262144, F21) 1 ogni 8 byte */
#define EU_MAXVERT    4096           /* vertici per disegno eseguiti dal VS */
#define EU_VUE        64             /* posti da 128 bit nella VUE */
#define EU_MAXATTR    33             /* attributi d'ingresso del VS (vertex element + SGVS) */
#define EU_STEPS      200000         /* istruzioni al massimo per thread (protezione dai cicli) */
#define EU_SAY_BAD    40             /* righe «kernel non eseguibile» al massimo */
#define EU_SCRATCH    (128 * 1024)   /* memoria scratch del thread (offset di 12 bit in registri) */
#define EU_BUDGET_NS  600000000      /* tempo per secondo oltre il quale i disegni tornano a disegno-3d (eu-tempo=60) */
#define EU_KMAX_MAX   4194304        /* eu-kernel: byte di kernel letti al massimo (F21: 4 MB; prima 262144) */
#define EU_TRACE_THR  2              /* eu-traccia: thread seguiti per kernel */

/* spazio dei registri di un thread: GRF, poi accumulatori, flag, indirizzi, zeri e un pozzo per le scritture nulle */
#define EU_R_GRF      0
#define EU_R_ACC      4096
#define EU_R_FLAG     4224
#define EU_R_ADDR     4232
#define EU_R_ZERO     4288
#define EU_R_SINK     4544
#define EU_R_CR       5088
#define EU_R_SR       5120           /* eu-maschere=on (F20): sr0.0-sr0.3 */
#define EU_R_CE       5136           /* eu-maschere=on (F20): ce0 */
#define EU_R_SIZE     5152

enum { EU_UD, EU_D, EU_UW, EU_W, EU_UB, EU_B, EU_DF, EU_F, EU_UQ, EU_Q, EU_HF, EU_V, EU_UV, EU_VF, EU_TBAD };
/* F18: eu-tempo (percentuale del secondo, 100 = senza limite) ed eu-kernel (byte di kernel letti) */
static inline uint32_t eu_tempo_pct(const HmlIgd *s)
{
    return s->eu_tempo ? s->eu_tempo : 60;
}

static inline uint32_t eu_kmax(const HmlIgd *s)
{
    uint32_t k = s->eu_kmax ? s->eu_kmax : D3_KMAX;
    return k < 1024 ? 1024 : k > EU_KMAX_MAX ? EU_KMAX_MAX : k & ~7u;
}

static const uint8_t eu_tsize[EU_TBAD + 1] = { 4, 4, 2, 2, 1, 1, 8, 4, 8, 8, 2, 2, 2, 4, 4 };
static const uint8_t eu_treg[16] = { EU_UD, EU_D, EU_UW, EU_W, EU_UB, EU_B, EU_DF, EU_F, EU_UQ, EU_Q, EU_HF,
                                     EU_TBAD, EU_TBAD, EU_TBAD, EU_TBAD, EU_TBAD };
static const uint8_t eu_timm[16] = { EU_UD, EU_D, EU_UW, EU_W, EU_UV, EU_VF, EU_V, EU_F, EU_UQ, EU_Q, EU_DF, EU_HF,
                                     EU_TBAD, EU_TBAD, EU_TBAD, EU_TBAD };
static const uint8_t eu_t3src[8] = { EU_F, EU_D, EU_UD, EU_DF, EU_HF, EU_TBAD, EU_TBAD, EU_TBAD };

static inline bool eu_tfloat(int t)
{
    return t == EU_F || t == EU_HF || t == EU_DF || t == EU_VF;
}

static inline bool eu_tsigned(int t)
{
    return t == EU_D || t == EU_W || t == EU_B || t == EU_Q || t == EU_V;
}

/* --- istruzioni decodificate ------------------------------------------------------------------------------------ */
enum { EU_O_NULL, EU_O_REG, EU_O_IMM, EU_O_IND };

typedef struct EuOp {
    uint8_t file, type, mod;        /* mod: bit 0 abs, bit 1 negazione */
    uint8_t wmask;                  /* destinazione align16: componenti scritti */
    uint8_t arf, arfsub;            /* sorgente ARF (numero, sottoregistro) per eu-traccia; 0 = no */
    uint8_t ind_sub;                /* indiretto: sottoregistro di a0 (in parole) */
    uint8_t vxh, vxw;               /* indiretto VxH: un registro d'indirizzo ogni vxw canali */
    int16_t ind_imm;                /* indiretto: spostamento in byte */
    uint16_t off[32];               /* byte del canale nello spazio dei registri (anche per l'indiretto, da sommare) */
    uint64_t imm;
} EuOp;

typedef struct EuIns {
    uint8_t op, n, co;              /* opcode, canali, primo canale (QtrCtrl/NibCtrl) */
    uint8_t pred, pinv, cmod, sat, nomask, flag, a16, accwr, fn, nsrc;
    uint8_t sfid, eot, descreg, exdescreg, exsub;
    uint8_t src0reg, src1reg, dstreg, dstgrf;
    uint8_t fastf;                  /* tutto float a 32 bit, registri diretti: strada veloce */
    uint32_t desc, exdesc;
    int32_t jip, uip;               /* indici delle istruzioni di arrivo (-1 = nessuna) */
    uint32_t boff;                  /* byte dall'inizio del kernel */
    uint8_t ilen, jreg;             /* byte dell'istruzione (8 o 16); jmpi con il salto in un registro (eu-salti) */
    const char *bad;                /* eu-salti=on (F18): istruzione non decodificata, errore solo se si esegue */
    EuOp d, s[3];
} EuIns;

typedef struct EuProg {
    uint64_t key;
    int stage;
    int n;
    EuIns *ins;
    uint32_t size;
    const char *bad;                /* NULL = eseguibile */
    char why[160];
    uint64_t runs, draws, fails;
    uint64_t hash;
    uint32_t first_eot, far_from, far_to;   /* forma: primo EOT, il salto che porta più lontano */
    uint8_t far_op;
    int nbad, njreg;                /* eu-salti=on: istruzioni non decodificate (errore solo se eseguite), jmpi da registro */
} EuProg;

static void eu_fastcheck(EuIns *in);

/* tabelle di compattazione di Gen8/Gen9 (PRM, «EU Instruction Compaction»; le stesse in Mesa brw_eu_compact.c) */
static const uint32_t eu_ctl_tab[32] = {
    0x00002, 0x04000, 0x04001, 0x04002, 0x04003, 0x04004, 0x04005, 0x04007, 0x04008, 0x04009, 0x0400D, 0x06000,
    0x06001, 0x06002, 0x06003, 0x06004, 0x06005, 0x06007, 0x06009, 0x0600D, 0x06010, 0x06100, 0x08000, 0x08002,
    0x08004, 0x08100, 0x16000, 0x16010, 0x18000, 0x18100, 0x28000, 0x28100,
};
static const uint32_t eu_dt_tab[32] = {
    0x040001, 0x040040, 0x040041, 0x0400C1, 0x04015D, 0x0405DD, 0x040741, 0x040745, 0x04075D, 0x041041, 0x043040,
    0x043041, 0x045145, 0x047144, 0x047145, 0x05C75D, 0x05D71D, 0x05D75C, 0x05D75D, 0x05F75C, 0x00040C, 0x04005D,
    0x040145, 0x041040, 0x045144, 0x047104, 0x049209, 0x05775D, 0x05F75D, 0x04F34C, 0x049248, 0x04B248,
};
static const uint16_t eu_sub_tab[32] = {
    0x0000, 0x0001, 0x0008, 0x000F, 0x0010, 0x0080, 0x0100, 0x0180, 0x0200, 0x0210, 0x0280, 0x1000, 0x1001, 0x1081,
    0x1082, 0x1083, 0x1084, 0x1087, 0x1088, 0x108E, 0x108F, 0x1180, 0x11E8, 0x2000, 0x2180, 0x3000, 0x3C87, 0x4000,
    0x5000, 0x6000, 0x7000, 0x701C,
};
static const uint16_t eu_src_tab[32] = {
    0x000, 0x002, 0x010, 0x012, 0x018, 0x020, 0x028, 0x048, 0x050, 0x070, 0x078, 0x300, 0x302, 0x308, 0x310, 0x312,
    0x320, 0x328, 0x338, 0x340, 0x342, 0x348, 0x350, 0x360, 0x368, 0x370, 0x371, 0x378, 0x468, 0x469, 0x46A, 0x588,
};
static const uint32_t eu_ctl3_tab[4] = { 0x0806001, 0x0006001, 0x0008001, 0x0008021 };
static const uint64_t eu_src3_tab[4] = {
    0x7272720F000ull, 0x7272720F002ull, 0x7272720F008ull, 0x7272720F020ull,
};

static inline uint32_t eu_bits(const uint32_t *w, int hi, int lo)
{
    uint64_t v = (uint64_t)w[lo >> 5] | (lo >> 5 < 3 ? (uint64_t)w[(lo >> 5) + 1] << 32 : 0);
    return (uint32_t)((v >> (lo & 31)) & ((hi - lo == 31) ? 0xFFFFFFFFull : ((1ull << (hi - lo + 1)) - 1)));
}

static inline void eu_setbits(uint32_t *w, int hi, int lo, uint64_t v)
{
    for (int b = lo; b <= hi; b++, v >>= 1) {
        if (v & 1) {
            w[b >> 5] |= 1u << (b & 31);
        } else {
            w[b >> 5] &= ~(1u << (b & 31));
        }
    }
}

static inline bool eu_is3src(int op)
{
    return op == 0x5B || op == 0x5C || op == 0x18 || op == 0x1A || op == 0x12 || op == 0x5D;
}

/* istruzione compatta (64 bit) -> istruzione intera (128 bit), come le tabelle di Gen8/Gen9 */
static void eu_uncompact(const uint32_t c[2], uint32_t o[4])
{
    uint32_t cw[4] = { c[0], c[1], 0, 0 };
    memset(o, 0, 16);
    int op = eu_bits(cw, 6, 0);
    eu_setbits(o, 6, 0, op);
    if (eu_is3src(op)) {
        uint32_t un = eu_ctl3_tab[eu_bits(cw, 9, 8)];
        eu_setbits(o, 34, 32, (un >> 21) & 7);
        eu_setbits(o, 28, 8, un & 0x1FFFFF);
        eu_setbits(o, 36, 35, (un >> 24) & 3);
        uint64_t us = eu_src3_tab[eu_bits(cw, 11, 10)];
        eu_setbits(o, 83, 83, (us >> 43) & 1);
        eu_setbits(o, 114, 107, (us >> 35) & 0xFF);
        eu_setbits(o, 93, 86, (us >> 27) & 0xFF);
        eu_setbits(o, 72, 65, (us >> 19) & 0xFF);
        eu_setbits(o, 55, 37, us & 0x7FFFF);
        eu_setbits(o, 126, 125, (us >> 47) & 3);
        eu_setbits(o, 105, 104, (us >> 45) & 3);
        eu_setbits(o, 84, 84, (us >> 44) & 1);
        eu_setbits(o, 63, 56, eu_bits(cw, 18, 12));
        eu_setbits(o, 64, 64, eu_bits(cw, 28, 28));
        eu_setbits(o, 30, 30, eu_bits(cw, 30, 30));
        eu_setbits(o, 31, 31, eu_bits(cw, 31, 31));
        eu_setbits(o, 85, 85, eu_bits(cw, 32, 32));
        eu_setbits(o, 106, 106, eu_bits(cw, 33, 33));
        eu_setbits(o, 83, 76, eu_bits(cw, 49, 43));
        eu_setbits(o, 104, 97, eu_bits(cw, 56, 50));
        eu_setbits(o, 125, 118, eu_bits(cw, 63, 57));
        eu_setbits(o, 75, 73, eu_bits(cw, 36, 34));
        eu_setbits(o, 96, 94, eu_bits(cw, 39, 37));
        eu_setbits(o, 117, 115, eu_bits(cw, 42, 40));
        return;
    }
    eu_setbits(o, 30, 30, eu_bits(cw, 7, 7));
    uint32_t un = eu_ctl_tab[eu_bits(cw, 12, 8)];
    eu_setbits(o, 33, 31, un >> 16);
    eu_setbits(o, 23, 12, (un >> 4) & 0xFFF);
    eu_setbits(o, 10, 9, (un >> 2) & 3);
    eu_setbits(o, 34, 34, (un >> 1) & 1);
    eu_setbits(o, 8, 8, un & 1);
    un = eu_dt_tab[eu_bits(cw, 17, 13)];
    eu_setbits(o, 63, 61, un >> 18);
    eu_setbits(o, 94, 89, (un >> 12) & 0x3F);
    eu_setbits(o, 46, 35, un & 0xFFF);
    un = eu_sub_tab[eu_bits(cw, 22, 18)];
    eu_setbits(o, 100, 96, un >> 10);
    eu_setbits(o, 68, 64, (un >> 5) & 0x1F);
    eu_setbits(o, 52, 48, un & 0x1F);
    eu_setbits(o, 88, 77, eu_src_tab[eu_bits(cw, 34, 30)]);
    if (eu_bits(o, 42, 41) == 3 || eu_bits(o, 90, 89) == 3) {   /* immediato: 13 bit con segno */
        int32_t imm = (int32_t)((eu_bits(cw, 39, 35) << 8 | eu_bits(cw, 63, 56)) << 19) >> 19;
        eu_setbits(o, 127, 96, (uint32_t)imm);
    } else {
        eu_setbits(o, 120, 109, eu_src_tab[eu_bits(cw, 39, 35)]);
        eu_setbits(o, 108, 101, eu_bits(cw, 63, 56));
    }
    eu_setbits(o, 28, 28, eu_bits(cw, 23, 23));
    eu_setbits(o, 27, 24, eu_bits(cw, 27, 24));
    eu_setbits(o, 60, 53, eu_bits(cw, 47, 40));
    eu_setbits(o, 76, 69, eu_bits(cw, 55, 48));
}

static const char *eu_opname(int op)
{
    return op < 128 && d3_opname[op] ? d3_opname[op] : "?";
}

static inline int eu_vs_enc(int v)
{
    return v == 0 ? 0 : v <= 6 ? 1 << (v - 1) : -1;          /* 0xF = VxH (indiretto per elemento): non qui */
}

/* eu-maschere=on (F20) mentre si costruisce il kernel; letture dei registri ARF nei kernel decodificati (per tipo) */
static bool eu_masc_ok;
static uint32_t eu_arf_rd[16];

/* posizione nello spazio dei registri di un registro ARF: NULL = non supportato */
static int eu_arf(int nr, int sub, bool write, int *base)
{
    /* eu-maschere=on (F20), PRM vol. 7 «Registers and Register Regions»: sr0.2 è la Dispatch Mask (per il PS i punti
     * accesi), sr0.3 la Vector Mask (i subspan con almeno un punto acceso), ce0 i canali abilitati; prima si leggevano
     * come zero e un PS che parte da sr0.2 per la maschera dei punti uccisi (discard) li spegneva tutti */
    if (eu_masc_ok && !write && (nr & 0xF0) == 0x70 && (nr & 0xF) == 0) {
        *base = EU_R_SR + (sub & 15);
        return 1;
    }
    if (eu_masc_ok && !write && (nr & 0xF0) == 0x40 && (nr & 0xF) == 0) {
        *base = EU_R_CE + (sub & 3);
        return 1;
    }
    switch (nr & 0xF0) {
    case 0x00:                                                  /* null */
        *base = write ? EU_R_SINK : EU_R_ZERO;
        return 1;
    case 0x10:                                                  /* a0 */
        *base = EU_R_ADDR + sub;
        return 1;
    case 0x20:                                                  /* acc0, acc1 */
        if ((nr & 0xF) > 1) {
            return 0;
        }
        *base = EU_R_ACC + (nr & 0xF) * 32 + sub;
        return 1;
    case 0x30:                                                  /* f0, f1 */
        if ((nr & 0xF) > 1) {
            return 0;
        }
        *base = EU_R_FLAG + (nr & 0xF) * 4 + sub;
        return 1;
    case 0x40: case 0x50: case 0x60: case 0x70: case 0x90: case 0xA0: case 0xB0: case 0xC0: case 0xD0: case 0xE0:
    case 0xF0:                                                  /* ce0, sr0, n0, ip, tdr, tm0, dbg0...: zero */
        *base = write ? EU_R_SINK : EU_R_ZERO;
        return 1;
    case 0x80:                                                  /* cr0: modi del float (arrotondamento, denormali) */
        *base = EU_R_CR + (sub & 15);
        return 1;
    default:
        return 0;
    }
}

static char eu_arfwhy[48];

static const char *eu_arf_bad(int nr, bool write)
{
    snprintf(eu_arfwhy, sizeof(eu_arfwhy), "registro ARF %#x%s", nr, write ? " (destinazione)" : "");
    return eu_arfwhy;
}

/* offsets dei canali di un operando diretto (align1) */
static void eu_region(EuOp *o, int base, int vs, int w, int hs, int n)
{
    int ts = eu_tsize[o->type];
    for (int ch = 0; ch < 32; ch++) {
        int e = ch < n ? ch : 0;
        int off = base + (w ? (e / w) * vs * ts + (e % w) * hs * ts : 0);
        o->off[ch] = (uint16_t)off;
    }
}

static void eu_region16(EuOp *o, int base, int vs, const uint8_t swz[4], int n, bool rep)
{
    int ts = eu_tsize[o->type];
    for (int ch = 0; ch < 32; ch++) {
        int e = ch < n ? ch : 0;
        o->off[ch] = (uint16_t)(rep ? base + swz[0] * ts : base + (e >> 2) * vs * ts + swz[e & 3] * ts);
    }
}

/* un registro GRF fuori dai 4 KiB (codifica sbagliata) si piega dentro */
static void eu_clamp(EuOp *o, bool grf)
{
    for (int ch = 0; ch < 32; ch++) {
        if (grf) {
            o->off[ch] &= 4095;
        } else if (o->off[ch] >= EU_R_SIZE - 8) {
            o->off[ch] = EU_R_ZERO;
        }
    }
}

/* operando sorgente di un'istruzione a 1 o 2 sorgenti; ritorna il motivo se non si sa fare */
static const char *eu_dec_src(const uint32_t *w, int k, EuOp *o, bool a16, int n)
{
    int file = k ? eu_bits(w, 90, 89) : eu_bits(w, 42, 41);
    int hwt = k ? eu_bits(w, 94, 91) : eu_bits(w, 46, 43);
    memset(o, 0, sizeof(*o));
    if (file == 3) {
        o->file = EU_O_IMM;
        o->type = eu_timm[hwt];
        if (o->type == EU_TBAD) {
            return "tipo immediato";
        }
        o->imm = eu_bits(w, 127, 96);
        if (eu_tsize[o->type] == 8) {
            o->imm = (uint64_t)eu_bits(w, 127, 96) << 32 | eu_bits(w, 95, 64);
            if (k) {
                return "immediato a 64 bit in src1";
            }
        }
        return NULL;
    }
    o->type = eu_treg[hwt];
    if (o->type == EU_TBAD) {
        return "tipo di registro";
    }
    int lo = k ? 96 : 64;                                       /* inizio dei campi della sorgente */
    o->mod = (uint8_t)(eu_bits(w, lo + 13, lo + 13) | eu_bits(w, lo + 14, lo + 14) << 1);
    int amode = eu_bits(w, lo + 15, lo + 15);
    int vsenc = k ? eu_bits(w, 120, 117) : eu_bits(w, 88, 85);
    int vs = eu_vs_enc(vsenc);
    if (vs < 0 && !(vsenc == 0xF && amode && !a16)) {
        return "regione VxH";
    }
    if (amode) {                                                /* indiretto: a0.sub + imm */
        if (a16) {
            return "indiretto align16";
        }
        if (file != 1) {
            return "indiretto non GRF";
        }
        o->file = EU_O_IND;
        o->ind_sub = (uint8_t)(k ? eu_bits(w, 108, 105) : eu_bits(w, 76, 73));
        int imm = k ? (eu_bits(w, 104, 96) | eu_bits(w, 121, 121) << 9) : (eu_bits(w, 72, 64) | eu_bits(w, 95, 95) << 9);
        o->ind_imm = (int16_t)((imm << 22) >> 22);
        int wd = 1 << (k ? eu_bits(w, 116, 114) : eu_bits(w, 84, 82));
        int hs = k ? eu_bits(w, 113, 112) : eu_bits(w, 81, 80);
        hs = hs ? 1 << (hs - 1) : 0;
        if (vsenc == 0xF) {                                     /* VxH: riga r = a0.(sub + r) */
            o->vxh = 1;
            o->vxw = (uint8_t)wd;
            for (int ch = 0; ch < 32; ch++) {
                o->off[ch] = (uint16_t)((ch % wd) * hs * eu_tsize[o->type]);
            }
            return NULL;
        }
        eu_region(o, 0, vs, wd, hs, n);
        return NULL;
    }
    int nr = k ? eu_bits(w, 108, 101) : eu_bits(w, 76, 69);
    int base;
    if (a16) {
        int sub = (k ? eu_bits(w, 100, 100) : eu_bits(w, 68, 68)) * 16;
        uint8_t swz[4] = {
            (uint8_t)(k ? eu_bits(w, 97, 96) : eu_bits(w, 65, 64)), (uint8_t)(k ? eu_bits(w, 99, 98) : eu_bits(w, 67, 66)),
            (uint8_t)(k ? eu_bits(w, 113, 112) : eu_bits(w, 81, 80)), (uint8_t)(k ? eu_bits(w, 115, 114) : eu_bits(w, 83, 82)) };
        if (file == 1) {
            base = nr * 32 + sub;
        } else if (!eu_arf(nr, sub, false, &base)) {
            return eu_arf_bad(nr, false);
        } else if (nr & 0xF0) {
            o->arf = (uint8_t)nr;
            o->arfsub = (uint8_t)sub;
            eu_arf_rd[nr >> 4]++;
        }
        o->file = EU_O_REG;
        eu_region16(o, base, vs, swz, n, false);
        eu_clamp(o, file == 1);
        return NULL;
    }
    int sub = k ? eu_bits(w, 100, 96) : eu_bits(w, 68, 64);
    int wd = 1 << (k ? eu_bits(w, 116, 114) : eu_bits(w, 84, 82));
    int hs = k ? eu_bits(w, 113, 112) : eu_bits(w, 81, 80);
    hs = hs ? 1 << (hs - 1) : 0;
    if (file == 1) {
        base = nr * 32 + sub;
    } else if (!eu_arf(nr, sub, false, &base)) {
        return eu_arf_bad(nr, false);
    } else if (nr & 0xF0) {
        o->arf = (uint8_t)nr;
        o->arfsub = (uint8_t)sub;
        eu_arf_rd[nr >> 4]++;
    }
    o->file = EU_O_REG;
    if (file == 0 && (nr & 0xF0) == 0) {                        /* null: zero per tutti i canali */
        for (int ch = 0; ch < 32; ch++) {
            o->off[ch] = EU_R_ZERO;
        }
        return NULL;
    }
    eu_region(o, base, vs, wd, hs, n);
    eu_clamp(o, file == 1);
    return NULL;
}

static const char *eu_dec_dst(const uint32_t *w, EuOp *o, bool a16, int n)
{
    memset(o, 0, sizeof(*o));
    int file = eu_bits(w, 36, 35);
    o->type = eu_treg[eu_bits(w, 40, 37)];
    if (o->type == EU_TBAD || file == 3) {
        return "tipo della destinazione";
    }
    int nr = eu_bits(w, 60, 53), base;
    o->wmask = 0xF;
    if (eu_bits(w, 63, 63)) {
        if (a16 || file != 1) {
            static char why[64];
            snprintf(why, sizeof(why), "destinazione indiretta %s file %d tipo %d a0.%u%+d", a16 ? "align16" : "align1",
                     file, eu_bits(w, 40, 37), eu_bits(w, 60, 57),
                     (int)((uint32_t)(eu_bits(w, 56, 48) | eu_bits(w, 47, 47) << 9) << 22) >> 22);
            return why;
        }
        o->file = EU_O_IND;
        o->ind_sub = (uint8_t)eu_bits(w, 60, 57);
        int imm = eu_bits(w, 56, 48) | eu_bits(w, 47, 47) << 9;
        o->ind_imm = (int16_t)((imm << 22) >> 22);
        int hs = eu_bits(w, 62, 61);
        hs = hs ? 1 << (hs - 1) : 1;
        eu_region(o, 0, 0, 1, 0, 1);
        for (int ch = 0; ch < 32; ch++) {
            o->off[ch] = (uint16_t)(ch * hs * eu_tsize[o->type]);
        }
        return NULL;
    }
    if (a16) {
        int sub = eu_bits(w, 52, 52) * 16;
        o->wmask = (uint8_t)eu_bits(w, 51, 48);
        if (file == 1) {
            base = nr * 32 + sub;
        } else if (!eu_arf(nr, sub, true, &base)) {
            return eu_arf_bad(nr, true);
        }
        static const uint8_t id[4] = { 0, 1, 2, 3 };
        o->file = EU_O_REG;
        eu_region16(o, base, 4, id, n, false);
        eu_clamp(o, file == 1);
        return NULL;
    }
    int sub = eu_bits(w, 52, 48);
    int hs = eu_bits(w, 62, 61);
    hs = hs ? 1 << (hs - 1) : 1;
    if (file == 1) {
        base = nr * 32 + sub;
    } else if (!eu_arf(nr, sub, true, &base)) {
        return eu_arf_bad(nr, true);
    }
    o->file = EU_O_REG;
    if (file == 0 && ((nr & 0xF0) == 0 || base == EU_R_SINK)) { /* null e registri che non contano: un pozzo */
        for (int ch = 0; ch < 32; ch++) {
            o->off[ch] = EU_R_SINK;
        }
        return NULL;
    }
    for (int ch = 0; ch < 32; ch++) {
        o->off[ch] = (uint16_t)(base + (ch < n ? ch : 0) * hs * eu_tsize[o->type]);
    }
    eu_clamp(o, file == 1);
    return NULL;
}

/* istruzione a 3 sorgenti (align16 su Gen9) */
static const char *eu_dec_3src(const uint32_t *w, EuIns *in)
{
    if (!eu_bits(w, 8, 8)) {
        return "3 sorgenti align1";
    }
    int st = eu_t3src[eu_bits(w, 45, 43)], dt = eu_t3src[eu_bits(w, 48, 46)];
    if (st == EU_TBAD || dt == EU_TBAD) {
        return "tipo a 3 sorgenti";
    }
    memset(&in->d, 0, sizeof(in->d));
    in->d.file = EU_O_REG;
    in->d.type = (uint8_t)dt;
    in->d.wmask = (uint8_t)eu_bits(w, 52, 49);
    static const uint8_t id[4] = { 0, 1, 2, 3 };
    int dbase = eu_bits(w, 63, 56) * 32 + eu_bits(w, 55, 53) * 4;
    eu_region16(&in->d, dbase, 4, id, in->n, false);
    eu_clamp(&in->d, true);
    for (int k = 0; k < 3; k++) {
        static const int sb[3] = { 64, 85, 106 };
        int b = sb[k];
        EuOp *o = &in->s[k];
        memset(o, 0, sizeof(*o));
        o->file = EU_O_REG;
        o->type = (uint8_t)st;
        if (k == 1 && eu_bits(w, 36, 36)) {
            o->type = EU_HF;
        }
        if (k == 2 && eu_bits(w, 35, 35)) {
            o->type = EU_HF;
        }
        bool rep = eu_bits(w, b, b);
        uint8_t swz[4] = { (uint8_t)eu_bits(w, b + 2, b + 1), (uint8_t)eu_bits(w, b + 4, b + 3),
                           (uint8_t)eu_bits(w, b + 6, b + 5), (uint8_t)eu_bits(w, b + 8, b + 7) };
        int sub = eu_bits(w, b + 11, b + 9) * 4 + eu_bits(w, b + 20, b + 20) * 2;
        int nr = eu_bits(w, b + 19, b + 12);
        static const int ab[3] = { 37, 39, 41 };
        o->mod = (uint8_t)(eu_bits(w, ab[k], ab[k]) | eu_bits(w, ab[k] + 1, ab[k] + 1) << 1);
        eu_region16(o, nr * 32 + sub, 4, swz, in->n, rep);
        eu_clamp(o, true);
    }
    in->nsrc = 3;
    eu_fastcheck(in);
    return NULL;
}

/* la strada veloce: mov/sel/add/mul/mad/lrp/pln su float a 32 bit, senza indiretti, senza flag da scrivere */
static void eu_fastcheck(EuIns *in)
{
    int op = in->op;
    in->fastf = 0;
    if (op != 0x01 && op != 0x02 && op != 0x40 && op != 0x41 && op != 0x5B && op != 0x5C && op != 0x5A) {
        return;
    }
    if ((in->d.type != EU_F && in->d.type != EU_HF) || in->d.file != EU_O_REG || (in->cmod && op != 0x02) ||
        in->d.wmask != 0xF) {
        return;
    }
    bool hf = in->d.type == EU_HF;
    for (int k = 0; k < in->nsrc; k++) {
        const EuOp *o = &in->s[k];
        if ((o->type != EU_F && o->type != EU_HF) || o->file == EU_O_IND || o->file == EU_O_NULL) {
            return;
        }
        hf |= o->type == EU_HF;
    }
    if (op == 0x5A && in->s[0].type != EU_F) {
        return;
    }
    in->fastf = hf ? 2 : 1;                                     /* 2: con mezza precisione */
}

/* decodifica di un'istruzione intera; ritorna il motivo se non si sa eseguire */
static bool eu_jreg_ok;            /* eu-salti=on (F18) mentre si costruisce il kernel */

static const char *eu_decode(const uint32_t *w, EuIns *in)
{
    memset(in, 0, sizeof(*in));
    in->op = (uint8_t)eu_bits(w, 6, 0);
    in->a16 = (uint8_t)eu_bits(w, 8, 8);
    int esz = eu_bits(w, 23, 21);
    if (esz > 5) {
        return "larghezza";
    }
    in->n = (uint8_t)(1 << esz);
    in->co = (uint8_t)(eu_bits(w, 13, 12) * 8 + eu_bits(w, 11, 11) * 4);
    in->pred = (uint8_t)eu_bits(w, 19, 16);
    in->pinv = (uint8_t)eu_bits(w, 20, 20);
    in->cmod = (uint8_t)eu_bits(w, 27, 24);
    in->fn = in->cmod;
    in->accwr = (uint8_t)eu_bits(w, 28, 28);
    in->sat = (uint8_t)eu_bits(w, 31, 31);
    in->flag = (uint8_t)(eu_bits(w, 33, 33) * 32 + eu_bits(w, 32, 32) * 16);
    in->nomask = (uint8_t)eu_bits(w, 34, 34);
    in->jip = in->uip = -1;
    int op = in->op;
    if (in->co + in->n > 32) {
        return "canali oltre 32";
    }
    if (eu_is3src(op)) {
        in->flag = (uint8_t)(eu_bits(w, 33, 33) * 32 + eu_bits(w, 32, 32) * 16);
        const char *why = eu_dec_3src(w, in);
        if (!why && op == 0x5D) {                               /* madm: gli accumulatori speciali stanno al posto */
            static const uint8_t id[4] = { 0, 1, 2, 3 };       /* degli swizzle e della maschera: qui si ignorano */
            in->d.wmask = 0xF;
            for (int k = 0; k < 3; k++) {
                int b = 64 + 21 * k;
                int nr = eu_bits(w, b + 19, b + 12), sub = eu_bits(w, b + 11, b + 9) * 4;
                eu_region16(&in->s[k], nr * 32 + sub, 4, id, in->n, eu_bits(w, b, b));
                eu_clamp(&in->s[k], true);
            }
            in->op = 0x5B;
            in->fastf = 0;
        }
        return why;
    }
    switch (op) {
    case 0x31: case 0x32: case 0x33: case 0x34: {                /* send, sendc, sends, sendsc */
        in->sfid = (uint8_t)eu_bits(w, 27, 24);
        in->eot = (uint8_t)eu_bits(w, 127, 127);
        in->dstreg = (uint8_t)eu_bits(w, 60, 53);
        in->src0reg = (uint8_t)eu_bits(w, 76, 69);
        if (op >= 0x33) {
            in->dstgrf = (uint8_t)eu_bits(w, 35, 35);
            in->src1reg = (uint8_t)eu_bits(w, 51, 44);
            in->descreg = (uint8_t)eu_bits(w, 77, 77);
            in->exdescreg = (uint8_t)eu_bits(w, 61, 61);
            in->exsub = (uint8_t)eu_bits(w, 82, 80);
            in->exdesc = eu_bits(w, 95, 80) << 16 | eu_bits(w, 67, 64) << 6;
        } else {
            in->dstgrf = eu_bits(w, 36, 35) == 1;
            in->descreg = eu_bits(w, 90, 89) != 3;
            in->exdesc = eu_bits(w, 94, 91) << 28 | eu_bits(w, 88, 85) << 24 | eu_bits(w, 83, 80) << 20 |
                         eu_bits(w, 67, 64) << 16;
        }
        in->desc = eu_bits(w, 127, 96) & 0x7FFFFFFF;
        if (eu_bits(w, 79, 79)) {
            return "send con sorgente indiretta";
        }
        return NULL;
    }
    case 0x20:                                                  /* jmpi */
        in->jip = (int32_t)eu_bits(w, 127, 96);
        if (eu_jreg_ok && eu_bits(w, 90, 89) == 1) {            /* eu-salti=on: JIP in un registro (src1 GRF) */
            in->jreg = 1;
            in->jip = -1;
            return eu_dec_src(w, 1, &in->s[1], false, 1);
        }
        return NULL;
    case 0x22: case 0x24: case 0x28: case 0x29: case 0x2A: case 0x2E:   /* if else break cont halt goto */
        in->jip = (int32_t)eu_bits(w, 127, 96);
        in->uip = (int32_t)eu_bits(w, 95, 64);
        return NULL;
    case 0x25: case 0x27: case 0x2F:                            /* endif while join */
        in->jip = (int32_t)eu_bits(w, 127, 96);
        return NULL;
    case 0x7E: case 0x30:                                       /* nop, wait */
        return NULL;
    case 0x00:                                                  /* illegale: nei kernel di prova trattato come nop */
        in->op = 0x7E;
        in->sfid = 0xFF;
        return NULL;
    case 0x21: case 0x23: case 0x2B: case 0x2C: case 0x2D:
        return "salto non strutturato";
    default:
        break;
    }
    static const uint8_t nsrc[128] = {
        [0x01] = 1, [0x02] = 2, [0x04] = 1, [0x05] = 2, [0x06] = 2, [0x07] = 2, [0x08] = 2, [0x09] = 2, [0x0C] = 2,
        [0x10] = 2, [0x11] = 2, [0x17] = 1, [0x19] = 2, [0x38] = 2, [0x40] = 2, [0x41] = 2, [0x42] = 2, [0x43] = 1,
        [0x44] = 1, [0x45] = 1, [0x46] = 1, [0x47] = 1, [0x4A] = 1, [0x4B] = 1, [0x4C] = 1, [0x4D] = 1, [0x48] = 2,
        [0x49] = 2, [0x54] = 2, [0x55] = 2, [0x56] = 2, [0x57] = 2, [0x59] = 2, [0x5A] = 2, [0x4E] = 2, [0x4F] = 2,
    };
    if (op >= 128 || !nsrc[op]) {
        return "opcode";
    }
    if (in->a16 && (op == 0x59 || op == 0x5A)) {
        return "pln/line align16";
    }
    in->nsrc = nsrc[op];
    const char *why = eu_dec_dst(w, &in->d, in->a16, in->n);
    if (why) {
        return why;
    }
    for (int k = 0; k < in->nsrc; k++) {
        why = eu_dec_src(w, k, &in->s[k], in->a16, in->n);
        if (why) {
            return why;
        }
    }
    if (op == 0x38) {
        if (in->fn == 0 || in->fn == 8) {
            return "funzione math";
        }
        if (in->fn >= 14) {                                     /* invm, rsqrtm: come inv e rsq */
            in->fn = in->fn == 14 ? 1 : 5;
            in->d.wmask = 0xF;
            if (in->a16) {                                      /* negli swizzle ci sono gli accumulatori speciali */
                static const uint8_t id[4] = { 0, 1, 2, 3 };
                for (int k = 0; k < 2; k++) {
                    if (in->s[k].file != EU_O_REG) {
                        continue;
                    }
                    int nr = k ? eu_bits(w, 108, 101) : eu_bits(w, 76, 69);
                    int sub = (k ? eu_bits(w, 100, 100) : eu_bits(w, 68, 68)) * 16;
                    if ((k ? eu_bits(w, 90, 89) : eu_bits(w, 42, 41)) == 1) {
                        eu_region16(&in->s[k], nr * 32 + sub, 4, id, in->n, false);
                        eu_clamp(&in->s[k], true);
                    }
                }
            }
        }
        if (in->fn != 9 && in->fn != 10 && in->fn < 11) {
            in->nsrc = 1;                                       /* una sorgente sola (src1 è nullo) */
        }
        in->cmod = 0;
    }
    if ((op == 0x59 || op == 0x5A) && in->s[0].file != EU_O_REG) {
        return "pln/line con sorgente non registro";
    }
    if (in->d.type == EU_DF || in->s[0].type == EU_DF || (in->nsrc > 1 && in->s[1].type == EU_DF)) {
        return "doppia precisione";
    }
    if (in->op == 0x38 && (eu_tsize[in->d.type] == 8 || eu_tsize[in->s[0].type] == 8)) {
        return "math a 64 bit";
    }
    eu_fastcheck(in);
    return NULL;
}

/* --- esecuzione: un thread ----------------------------------------------------------------------------------- */
#define EU_ALIVE 0xFFFFFFFFu
#define EU_DEAD  0xFFFFFFFEu

struct EuDraw;

typedef struct EuThr {
    uint8_t r[EU_R_SIZE] __attribute__((aligned(32)));
    uint32_t wait[32];              /* per canale: indice dell'istruzione dove riprende, EU_ALIVE o EU_DEAD */
    uint32_t act, disp;             /* canali attivi, canali mandati */
    int nwait, width, stage;
    bool eot;
    const char *err;                /* errore durante l'esecuzione (messaggio non supportato, ciclo...) */
    struct EuDraw *dw;
    uint64_t steps;
    uint64_t trace;                 /* eu-traccia (F18): hash del kernel seguito, 0 = niente */
    int trace_n;
    bool masc;                      /* eu-maschere=on (F20): ce0 aggiornato a ogni istruzione */
    bool alt;                       /* eu-alt=on (F25): modo dei float «alternativo» chiesto dallo stato del VS o del PS */
} EuThr;

static uint16_t eu_f2h(float f)
{
    uint32_t x;
    memcpy(&x, &f, 4);
    uint32_t sgn = (x >> 16) & 0x8000, e = (x >> 23) & 0xFF, m = x & 0x7FFFFF;
    if (e == 0xFF) {
        return (uint16_t)(sgn | 0x7C00 | (m ? 0x200 : 0));
    }
    int he = (int)e - 127 + 15;
    if (he >= 31) {
        return (uint16_t)(sgn | 0x7C00);
    }
    if (he <= 0) {
        if (he < -10) {
            return (uint16_t)sgn;
        }
        m |= 0x800000;
        int sh = 14 - he;
        uint32_t hm = m >> sh, rem = m & ((1u << sh) - 1), half = 1u << (sh - 1);
        if (rem > half || (rem == half && (hm & 1))) {
            hm++;
        }
        return (uint16_t)(sgn | hm);
    }
    uint32_t hm = m >> 13, rem = m & 0x1FFF;
    uint32_t v = sgn | (uint32_t)he << 10 | hm;
    if (rem > 0x1000 || (rem == 0x1000 && (hm & 1))) {
        v++;
    }
    return (uint16_t)v;
}

static inline double eu_vf(uint32_t b)
{
    int e = (b >> 4) & 7, m = b & 15;
    double v = (e == 0 && m == 0) ? 0 : ldexp(1.0 + m / 16.0, e - 3);
    return (b & 0x80) ? -v : v;
}

static float *eu_h2f_tab;

static inline float eu_h2f(uint16_t h)
{
    if (!eu_h2f_tab) {
        eu_h2f_tab = g_new(float, 65536);
        for (uint32_t i = 0; i < 65536; i++) {
            eu_h2f_tab[i] = d3_half((uint16_t)i);
        }
    }
    return eu_h2f_tab[h];
}

static inline double eu_rawf(const uint8_t *p, int t)
{
    switch (t) {
    case EU_F: {
        float f;
        memcpy(&f, p, 4);
        return f;
    }
    case EU_HF: return eu_h2f((uint16_t)(p[0] | p[1] << 8));
    case EU_D: { int32_t v; memcpy(&v, p, 4); return v; }
    case EU_UD: { uint32_t v; memcpy(&v, p, 4); return v; }
    case EU_W: { int16_t v; memcpy(&v, p, 2); return v; }
    case EU_UW: { uint16_t v; memcpy(&v, p, 2); return v; }
    case EU_B: return (int8_t)p[0];
    case EU_UB: return p[0];
    case EU_Q: { int64_t v; memcpy(&v, p, 8); return (double)v; }
    case EU_UQ: { uint64_t v; memcpy(&v, p, 8); return (double)v; }
    default: return 0;
    }
}

static inline int64_t eu_rawi(const uint8_t *p, int t)
{
    switch (t) {
    case EU_D: { int32_t v; memcpy(&v, p, 4); return v; }
    case EU_UD: { uint32_t v; memcpy(&v, p, 4); return v; }
    case EU_W: { int16_t v; memcpy(&v, p, 2); return v; }
    case EU_UW: { uint16_t v; memcpy(&v, p, 2); return v; }
    case EU_B: return (int8_t)p[0];
    case EU_UB: return p[0];
    case EU_F: {
        float f;
        memcpy(&f, p, 4);
        return isnan(f) ? 0 : f >= 9.2e18f ? INT64_MAX : f <= -9.2e18f ? INT64_MIN : (int64_t)f;
    }
    case EU_HF: return (int64_t)d3_half((uint16_t)(p[0] | p[1] << 8));
    case EU_Q: case EU_UQ: { int64_t v; memcpy(&v, p, 8); return v; }
    default: return 0;
    }
}

static inline const uint8_t *eu_ptr(const EuThr *t, const EuOp *o, int ch)
{
    if (o->file == EU_O_IND) {
        uint16_t a;
        int sub = o->vxh ? (o->ind_sub + ch / o->vxw) & 15 : o->ind_sub;
        memcpy(&a, t->r + EU_R_ADDR + 2 * sub, 2);
        return t->r + ((a + o->ind_imm + o->off[ch]) & 4095);
    }
    return t->r + o->off[ch];
}

static inline double eu_imm_f(const EuOp *o, int ch)
{
    switch (o->type) {
    case EU_VF: return eu_vf((uint32_t)(o->imm >> (8 * (ch & 3))) & 0xFF);
    case EU_V: return (double)((int32_t)(((o->imm >> (4 * (ch & 7))) & 0xF) << 28) >> 28);
    case EU_UV: return (double)((o->imm >> (4 * (ch & 7))) & 0xF);
    default: return eu_rawf((const uint8_t *)&o->imm, o->type);
    }
}

static inline double eu_getf(const EuThr *t, const EuOp *o, int ch)
{
    double v = o->file == EU_O_IMM ? eu_imm_f(o, ch) : eu_rawf(eu_ptr(t, o, ch), o->type);
    if (t->alt && !isfinite(v)) {                               /* ALT: niente infiniti né NaN, il più grande float */
        v = isnan(v) ? FLT_MAX : v > 0 ? FLT_MAX : -FLT_MAX;
    }
    if (o->mod & 1) {
        v = fabs(v);
    }
    return (o->mod & 2) ? -v : v;
}

/* intero senza modificatori (per le operazioni logiche) */
static inline int64_t eu_getraw(const EuThr *t, const EuOp *o, int ch)
{
    if (o->file == EU_O_IMM) {
        if (o->type == EU_V || o->type == EU_UV || o->type == EU_VF) {
            return (int64_t)eu_imm_f(o, ch);
        }
        return eu_rawi((const uint8_t *)&o->imm, o->type);
    }
    return eu_rawi(eu_ptr(t, o, ch), o->type);
}

static inline int64_t eu_geti(const EuThr *t, const EuOp *o, int ch)
{
    int64_t v = eu_getraw(t, o, ch);
    if (o->mod & 1) {
        v = v < 0 ? -v : v;
    }
    return (o->mod & 2) ? -v : v;
}

static inline uint8_t *eu_dptr(EuThr *t, const EuOp *d, int ch)
{
    return (uint8_t *)eu_ptr(t, d, ch);
}

static inline int64_t eu_irange(int64_t v, int t)
{
    switch (t) {
    case EU_D: return v < INT32_MIN ? INT32_MIN : v > INT32_MAX ? INT32_MAX : v;
    case EU_UD: return v < 0 ? 0 : v > UINT32_MAX ? UINT32_MAX : v;
    case EU_W: return v < INT16_MIN ? INT16_MIN : v > INT16_MAX ? INT16_MAX : v;
    case EU_UW: return v < 0 ? 0 : v > UINT16_MAX ? UINT16_MAX : v;
    case EU_B: return v < INT8_MIN ? INT8_MIN : v > INT8_MAX ? INT8_MAX : v;
    case EU_UB: return v < 0 ? 0 : v > UINT8_MAX ? UINT8_MAX : v;
    default: return v;
    }
}

static inline void eu_wri(uint8_t *p, int t, int64_t v)
{
    uint32_t u = (uint32_t)v;
    switch (eu_tsize[t]) {
    case 1: p[0] = (uint8_t)u; break;
    case 2: p[0] = (uint8_t)u; p[1] = (uint8_t)(u >> 8); break;
    case 8: memcpy(p, &v, 8); break;
    default: memcpy(p, &u, 4); break;
    }
}

static inline void eu_putf(EuThr *t, const EuOp *d, int ch, double v, int sat)
{
    uint8_t *p = eu_dptr(t, d, ch);
    if (d->type == EU_F || d->type == EU_HF) {
        if (t->alt && !(fabs(v) <= FLT_MAX)) {                   /* ALT (PRM vol. 7, «Floating-Point Modes»): un risultato
                                                                 * troppo grande, infinito o NaN diventa ±Fmax */
            v = isnan(v) ? FLT_MAX : v > 0 ? FLT_MAX : -FLT_MAX;
        }
        if (sat) {
            v = !(v > 0) ? 0 : v > 1 ? 1 : v;
        }
        if (d->type == EU_F) {
            float f = (float)v;
            memcpy(p, &f, 4);
        } else {
            uint16_t h = eu_f2h((float)v);
            p[0] = (uint8_t)h;
            p[1] = (uint8_t)(h >> 8);
        }
        return;
    }
    int64_t iv = isnan(v) ? 0 : v >= 9.2e18 ? INT64_MAX : v <= -9.2e18 ? INT64_MIN : (int64_t)v;
    eu_wri(p, d->type, eu_irange(iv, d->type));
}

static inline void eu_puti(EuThr *t, const EuOp *d, int ch, int64_t v, int sat)
{
    if (eu_tfloat(d->type)) {
        eu_putf(t, d, ch, (double)v, sat);
        return;
    }
    eu_wri(eu_dptr(t, d, ch), d->type, sat ? eu_irange(v, d->type) : v);
}

static inline uint64_t eu_flags(const EuThr *t)
{
    uint64_t f;
    memcpy(&f, t->r + EU_R_FLAG, 8);
    return f;
}

static inline void eu_setflag(EuThr *t, int bit, bool v)
{
    uint64_t f = eu_flags(t), m = 1ull << (bit & 63);
    f = v ? f | m : f & ~m;
    memcpy(t->r + EU_R_FLAG, &f, 8);
}

/* canali dell'istruzione (0..n-1) per cui il predicato è vero */
static uint32_t eu_predmask(const EuThr *t, const EuIns *in)
{
    uint32_t all = in->n >= 32 ? 0xFFFFFFFFu : (1u << in->n) - 1;
    if (!in->pred) {
        return all;
    }
    uint64_t f = eu_flags(t);
    uint64_t fb = (f >> in->flag) | (f << (64 - in->flag));
    uint32_t m = 0;
    for (int ch = 0; ch < in->n; ch++) {
        int c = in->co + ch;
        bool b;
        if (in->a16) {
            int g = c & ~3;
            switch (in->pred) {
            case 2: case 3: case 4: case 5: b = (fb >> (g + in->pred - 2)) & 1; break;
            case 6: b = ((fb >> g) & 15) != 0; break;
            case 7: b = ((fb >> g) & 15) == 15; break;
            default: b = (fb >> c) & 1; break;
            }
        } else if (in->pred >= 2 && in->pred <= 11) {
            int gs = 2 << ((in->pred - 2) / 2);
            int g = c & ~(gs - 1);
            uint64_t gm = gs >= 64 ? ~0ull : ((1ull << gs) - 1);
            uint64_t bits = (fb >> g) & gm;
            b = (in->pred & 1) ? bits == gm : bits != 0;
        } else {
            b = (fb >> c) & 1;
        }
        m |= (uint32_t)b << ch;
    }
    return in->pinv ? ~m & all : m;
}

static inline bool eu_condf(int cm, double v)
{
    switch (cm) {
    case 1: return v == 0;
    case 2: return v != 0;
    case 3: return v > 0;
    case 4: return v >= 0;
    case 5: return v < 0;
    case 6: return v <= 0;
    case 9: return isnan(v);
    default: return false;
    }
}

static inline bool eu_condi(int cm, int64_t v)
{
    switch (cm) {
    case 1: return v == 0;
    case 2: return v != 0;
    case 3: return v > 0;
    case 4: return v >= 0;
    case 5: return v < 0;
    case 6: return v <= 0;
    default: return false;
    }
}

static inline bool eu_cmpf(int cm, double a, double b)
{
    switch (cm) {
    case 1: return a == b;
    case 2: return a != b;
    case 3: return a > b;
    case 4: return a >= b;
    case 5: return a < b;
    case 6: return a <= b;
    case 9: return isnan(a) || isnan(b);
    default: return false;
    }
}

static inline bool eu_cmpi(int cm, int64_t a, int64_t b)
{
    switch (cm) {
    case 1: return a == b;
    case 2: return a != b;
    case 3: return a > b;
    case 4: return a >= b;
    case 5: return a < b;
    case 6: return a <= b;
    default: return false;
    }
}

static inline int64_t eu_wrap(int64_t v, int t)
{
    switch (t) {
    case EU_D: return (int32_t)v;
    case EU_UD: return (uint32_t)v;
    case EU_W: return (int16_t)v;
    case EU_UW: return (uint16_t)v;
    case EU_B: return (int8_t)v;
    case EU_UB: return (uint8_t)v;
    default: return v;
    }
}

static double eu_math(int fn, double a, double b)
{
    switch (fn) {
    case 1: return 1.0 / a;
    case 2: return a > 0 ? log2(a) : a == 0 ? -INFINITY : NAN;
    case 3: return exp2(a);
    case 4: return sqrt(a);
    case 5: return 1.0 / sqrt(a);
    case 6: return sin(a);
    case 7: return cos(a);
    case 9: return a / b;
    case 10: return pow(a, b);
    default: return 0;
    }
}

static inline float eu_ff(const EuThr *t, const EuOp *o, int ch)
{
    float v;
    if (o->type == EU_HF) {
        uint16_t h;
        if (o->file == EU_O_IMM) {
            h = (uint16_t)o->imm;
        } else {
            memcpy(&h, t->r + o->off[ch], 2);
        }
        v = eu_h2f(h);
    } else if (o->file == EU_O_IMM) {
        uint32_t u = (uint32_t)o->imm;
        memcpy(&v, &u, 4);
    } else {
        memcpy(&v, t->r + o->off[ch], 4);
    }
    if (o->mod) {
        v = (o->mod & 1) ? fabsf(v) : v;
        v = (o->mod & 2) ? -v : v;
    }
    return v;
}

static void eu_alu_fast(EuThr *t, const EuIns *in, uint32_t em, uint32_t pm)
{
    const EuOp *d = &in->d, *s0 = &in->s[0], *s1 = &in->s[1], *s2 = &in->s[2];
    float res[32];
    int n = in->n;
    switch (in->op) {
    case 0x01:
        for (int ch = 0; ch < n; ch++) {
            res[ch] = eu_ff(t, s0, ch);
        }
        break;
    case 0x02:
        for (int ch = 0; ch < n; ch++) {
            float a = eu_ff(t, s0, ch), b = eu_ff(t, s1, ch);
            bool c = in->cmod ? eu_cmpf(in->cmod, a, b) : (pm >> ch) & 1;
            res[ch] = c ? a : b;
        }
        break;
    case 0x40:
        for (int ch = 0; ch < n; ch++) {
            res[ch] = eu_ff(t, s0, ch) + eu_ff(t, s1, ch);
        }
        break;
    case 0x41:
        for (int ch = 0; ch < n; ch++) {
            res[ch] = eu_ff(t, s0, ch) * eu_ff(t, s1, ch);
        }
        break;
    case 0x5B:
        for (int ch = 0; ch < n; ch++) {
            res[ch] = eu_ff(t, s0, ch) + eu_ff(t, s1, ch) * eu_ff(t, s2, ch);
        }
        break;
    case 0x5C:
        for (int ch = 0; ch < n; ch++) {
            float a = eu_ff(t, s0, ch);
            res[ch] = a * eu_ff(t, s1, ch) + (1 - a) * eu_ff(t, s2, ch);
        }
        break;
    case 0x5A: {
        float a, b, c;
        const uint8_t *p = t->r + s0->off[0];
        memcpy(&a, p, 4);
        memcpy(&b, p + 4, 4);
        memcpy(&c, p + 12, 4);
        for (int ch = 0; ch < n; ch++) {
            float u, v;
            unsigned uo = (s1->off[0] + (ch >> 3) * 64 + (ch & 7) * 4) & 4095;
            memcpy(&u, t->r + uo, 4);
            memcpy(&v, t->r + ((uo + 32) & 4095), 4);
            res[ch] = a * u + b * v + c;
        }
        break;
    }
    }
    bool hd = d->type == EU_HF;
    for (int ch = 0; ch < n; ch++) {
        if ((em >> ch) & 1) {
            float v = res[ch];
            if (in->sat) {
                v = !(v > 0) ? 0 : v > 1 ? 1 : v;
            }
            if (hd) {
                uint16_t h = eu_f2h(v);
                memcpy(t->r + d->off[ch], &h, 2);
            } else {
                memcpy(t->r + d->off[ch], &v, 4);
            }
        }
    }
}

/* una istruzione ALU sui canali em (bit = canale dell'istruzione) */
static uint32_t *eu_slowstat;

static void eu_alu(EuThr *t, const EuIns *in, uint32_t em, uint32_t pm)
{
    if (in->fastf && !t->alt) {
        eu_alu_fast(t, in, em, pm);
        return;
    }
    if (eu_slowstat) {
        eu_slowstat[in->op]++;
    }
    const EuOp *d = &in->d, *s0 = &in->s[0], *s1 = &in->s[1], *s2 = &in->s[2];
    int op = in->op, n = in->n, cm = in->cmod;
    bool fl = eu_tfloat(s0->type) || (in->nsrc > 1 && eu_tfloat(s1->type)) || (in->nsrc > 2 && eu_tfloat(s2->type));
    bool wflag = cm && op != 0x02 && op != 0x12;
    int fbase = in->flag + in->co;
    bool a16dst = in->a16 || in->nsrc == 3;
    double resf[32];
    int64_t resi[32];
    uint32_t resk = 0, wr = 0, cmpres = 0;
    for (int ch = 0; ch < n; ch++) {
        if (!((em >> ch) & 1)) {
            continue;
        }
        if (a16dst && !((d->wmask >> (ch & 3)) & 1)) {
            continue;
        }
        double rf = 0;
        int64_t ri = 0;
        bool isf = fl, done = false;
        switch (op) {
        case 0x01:                                              /* mov */
            if (fl) {
                rf = eu_getf(t, s0, ch);
            } else {
                ri = eu_geti(t, s0, ch);
            }
            break;
        case 0x02: {                                            /* sel */
            bool c = cm ? (fl ? eu_cmpf(cm, eu_getf(t, s0, ch), eu_getf(t, s1, ch))
                              : eu_cmpi(cm, eu_geti(t, s0, ch), eu_geti(t, s1, ch)))
                        : (pm >> ch) & 1;
            const EuOp *src = c ? s0 : s1;
            if (fl) {
                rf = eu_getf(t, src, ch);
            } else {
                ri = eu_geti(t, src, ch);
            }
            break;
        }
        case 0x04: ri = ~eu_getraw(t, s0, ch); isf = false; if (s0->mod & 2) ri = ~ri; break;   /* not */
        case 0x05: case 0x06: case 0x07: {                     /* and or xor */
            int64_t a = eu_getraw(t, s0, ch), b = eu_getraw(t, s1, ch);
            a = (s0->mod & 2) ? ~a : a;
            b = (s1->mod & 2) ? ~b : b;
            ri = op == 0x05 ? (a & b) : op == 0x06 ? (a | b) : (a ^ b);
            isf = false;
            break;
        }
        case 0x08: case 0x09: case 0x0C: {                     /* shr shl asr */
            int bits = eu_tsize[s0->type] * 8;
            int64_t a = eu_geti(t, s0, ch);
            int sh = (int)(eu_geti(t, s1, ch) & (bits - 1));
            uint64_t ua = (uint64_t)a & (bits == 32 ? 0xFFFFFFFFull : bits == 16 ? 0xFFFFull : 0xFFull);
            ri = op == 0x09 ? (int64_t)(ua << sh) : op == 0x08 ? (int64_t)(ua >> sh) : (eu_wrap(a, s0->type) >> sh);
            isf = false;
            break;
        }
        case 0x10: case 0x11: {                                /* cmp, cmpn */
            bool c = fl ? eu_cmpf(cm, eu_getf(t, s0, ch), eu_getf(t, s1, ch))
                        : eu_cmpi(cm, eu_geti(t, s0, ch), eu_geti(t, s1, ch));
            ri = c ? -1 : 0;
            isf = false;
            cmpres |= (uint32_t)c << ch;
            break;
        }
        case 0x12: {                                            /* csel */
            bool c = fl ? eu_condf(cm, eu_getf(t, s2, ch)) : eu_condi(cm, eu_geti(t, s2, ch));
            const EuOp *src = c ? s0 : s1;
            if (fl) {
                rf = eu_getf(t, src, ch);
            } else {
                ri = eu_geti(t, src, ch);
            }
            break;
        }
        case 0x17: {                                            /* bfrev */
            uint32_t v = (uint32_t)eu_getraw(t, s0, ch), r = 0;
            for (int b = 0; b < 32; b++) {
                r |= ((v >> b) & 1) << (31 - b);
            }
            ri = r;
            isf = false;
            break;
        }
        case 0x18: {                                            /* bfe (3 sorgenti: larghezza, posizione, valore) */
            int wd = (int)(eu_geti(t, s0, ch) & 31), of = (int)(eu_geti(t, s1, ch) & 31);
            uint32_t v = (uint32_t)eu_getraw(t, s2, ch);
            if (!wd) {
                ri = 0;
            } else if (wd + of < 32) {
                uint32_t r = (v << (32 - wd - of)) >> (32 - wd);
                ri = (s2->type == EU_D) ? ((int32_t)(v << (32 - wd - of)) >> (32 - wd)) : (int64_t)r;
            } else {
                ri = (s2->type == EU_D) ? ((int32_t)v >> of) : (int64_t)(v >> of);
            }
            isf = false;
            break;
        }
        case 0x19: {                                            /* bfi1 */
            int wd = (int)(eu_geti(t, s0, ch) & 31), of = (int)(eu_geti(t, s1, ch) & 31);
            ri = (uint32_t)(((1ull << wd) - 1) << of);
            isf = false;
            break;
        }
        case 0x1A: {                                            /* bfi2 */
            uint32_t m = (uint32_t)eu_getraw(t, s0, ch), a = (uint32_t)eu_getraw(t, s1, ch);
            uint32_t b = (uint32_t)eu_getraw(t, s2, ch);
            ri = (m & a) | (~m & b);
            isf = false;
            break;
        }
        case 0x38:                                              /* math */
            if (in->fn >= 11) {
                int64_t a = eu_geti(t, s0, ch), b = eu_geti(t, s1, ch);
                ri = b == 0 ? (in->fn == 13 ? a : -1) : in->fn == 13 ? a % b : a / b;
                isf = false;
            } else {
                rf = eu_math(in->fn, eu_getf(t, s0, ch), in->nsrc > 1 ? eu_getf(t, s1, ch) : 0);
                isf = true;
            }
            break;
        case 0x40:                                              /* add */
            if (fl) {
                rf = eu_getf(t, s0, ch) + eu_getf(t, s1, ch);
            } else {
                ri = eu_geti(t, s0, ch) + eu_geti(t, s1, ch);
            }
            break;
        case 0x41:                                              /* mul */
            if (fl) {
                rf = eu_getf(t, s0, ch) * eu_getf(t, s1, ch);
            } else {
                ri = eu_geti(t, s0, ch) * eu_geti(t, s1, ch);
            }
            break;
        case 0x48: {                                            /* mac: acc + src0 * src1 */
            const uint8_t *ap = t->r + EU_R_ACC + ((in->co + ch) * eu_tsize[d->type]) % 128;
            if (fl) {
                rf = eu_rawf(ap, d->type) + eu_getf(t, s0, ch) * eu_getf(t, s1, ch);
            } else {
                ri = eu_rawi(ap, d->type) + eu_geti(t, s0, ch) * eu_geti(t, s1, ch);
            }
            break;
        }
        case 0x49: {                                            /* mach: i 32 bit alti del prodotto */
            int64_t a = eu_geti(t, s0, ch), b = eu_geti(t, s1, ch);
            if (s0->type == EU_UD || s1->type == EU_UD) {
                ri = (int64_t)(((uint64_t)(uint32_t)a * (uint64_t)(uint32_t)b) >> 32);
            } else {
                ri = (int64_t)(((__int128)(int32_t)a * (int32_t)b) >> 32);
            }
            isf = false;
            break;
        }
        case 0x4E: case 0x4F: {                                 /* addc, subb: riporto nell'accumulatore */
            uint64_t a = (uint32_t)eu_geti(t, s0, ch), b = (uint32_t)eu_geti(t, s1, ch);
            uint64_t r = op == 0x4E ? a + b : a - b;
            uint32_t cy = op == 0x4E ? (uint32_t)(r >> 32) & 1 : (a < b);
            memcpy(t->r + EU_R_ACC + ((in->co + ch) * 4) % 128, &cy, 4);
            ri = (uint32_t)r;
            isf = false;
            break;
        }
        case 0x42:                                              /* avg */
            ri = (eu_geti(t, s0, ch) + eu_geti(t, s1, ch) + 1) >> 1;
            isf = false;
            break;
        case 0x43: rf = eu_getf(t, s0, ch); rf = rf - floor(rf); isf = true; break;   /* frc */
        case 0x44: rf = ceil(eu_getf(t, s0, ch)); isf = true; break;                   /* rndu */
        case 0x45: rf = floor(eu_getf(t, s0, ch)); isf = true; break;                  /* rndd */
        case 0x46: rf = nearbyint(eu_getf(t, s0, ch)); isf = true; break;              /* rnde */
        case 0x47: rf = trunc(eu_getf(t, s0, ch)); isf = true; break;                  /* rndz */
        case 0x4A: {                                            /* lzd */
            uint32_t v = (uint32_t)eu_geti(t, s0, ch);
            ri = v ? __builtin_clz(v) : 32;
            isf = false;
            break;
        }
        case 0x4B: {                                            /* fbh */
            uint32_t v = (uint32_t)eu_getraw(t, s0, ch);
            if (s0->type == EU_D && (v >> 31)) {
                v = ~v;
            }
            ri = v ? __builtin_clz(v) : -1;
            isf = false;
            break;
        }
        case 0x4C: {                                            /* fbl */
            uint32_t v = (uint32_t)eu_getraw(t, s0, ch);
            ri = v ? __builtin_ctz(v) : -1;
            isf = false;
            break;
        }
        case 0x4D: ri = __builtin_popcount((uint32_t)eu_getraw(t, s0, ch)); isf = false; break;   /* cbit */
        case 0x54: case 0x55: case 0x56: case 0x57: {          /* dp4 dph dp3 dp2 (align16) */
            int g = ch & ~3, k = op == 0x54 || op == 0x55 ? 4 : op == 0x56 ? 3 : 2;
            double sum = 0;
            for (int i = 0; i < (op == 0x55 ? 3 : k); i++) {
                sum += eu_getf(t, s0, g + i) * eu_getf(t, s1, g + i);
            }
            if (op == 0x55) {
                sum += eu_getf(t, s1, g + 3);
            }
            rf = sum;
            isf = true;
            break;
        }
        case 0x59: {                                            /* line: src0.0 * src1 + src0.3 */
            const uint8_t *p = eu_ptr(t, s0, 0);
            float a, c;
            memcpy(&a, p, 4);
            memcpy(&c, p + 12, 4);
            rf = a * eu_getf(t, s1, ch) + c;
            isf = true;
            break;
        }
        case 0x5A: {                                            /* pln: src0.0 * u + src0.1 * v + src0.3 */
            const uint8_t *p = eu_ptr(t, s0, 0);
            float a, b, c, u, v;
            memcpy(&a, p, 4);
            memcpy(&b, p + 4, 4);
            memcpy(&c, p + 12, 4);
            unsigned uo = (s1->off[0] + (ch >> 3) * 64 + (ch & 7) * 4) & 4095;
            memcpy(&u, t->r + uo, 4);
            memcpy(&v, t->r + ((uo + 32) & 4095), 4);
            rf = (double)a * u + (double)b * v + c;
            isf = true;
            break;
        }
        case 0x5B:                                              /* mad: src0 + src1 * src2 */
            if (fl) {
                rf = eu_getf(t, s0, ch) + eu_getf(t, s1, ch) * eu_getf(t, s2, ch);
            } else {
                ri = eu_geti(t, s0, ch) + eu_geti(t, s1, ch) * eu_geti(t, s2, ch);
            }
            break;
        case 0x5C: {                                            /* lrp: src0 * src1 + (1 - src0) * src2 */
            double a = eu_getf(t, s0, ch);
            rf = a * eu_getf(t, s1, ch) + (1 - a) * eu_getf(t, s2, ch);
            isf = true;
            break;
        }
        default:
            done = true;
            break;
        }
        if (done) {
            continue;
        }
        if (isf && in->sat && (d->type == EU_F || d->type == EU_HF)) {
            rf = !(rf > 0) ? 0 : rf > 1 ? 1 : rf;
        }
        resf[ch] = rf;
        resi[ch] = ri;
        resk |= (uint32_t)isf << ch;
        wr |= 1u << ch;
    }
    /* si scrive dopo aver letto tutte le sorgenti (destinazione e sorgenti possono sovrapporsi) */
    for (int ch = 0; ch < n; ch++) {
        if (!((wr >> ch) & 1)) {
            continue;
        }
        if (op == 0x10 || op == 0x11) {
            if (cm) {
                eu_setflag(t, fbase + ch, (cmpres >> ch) & 1);
            }
            eu_wri(eu_dptr(t, d, ch), d->type, resi[ch]);
            continue;
        }
        if ((resk >> ch) & 1) {
            if (wflag) {
                eu_setflag(t, fbase + ch, eu_condf(cm, resf[ch]));
            }
            eu_putf(t, d, ch, resf[ch], in->sat);
        } else {
            if (wflag) {
                eu_setflag(t, fbase + ch, eu_condi(cm, eu_wrap(resi[ch], eu_tfloat(d->type) ? EU_D : d->type)));
            }
            eu_puti(t, d, ch, resi[ch], in->sat);
        }
    }
}

static int eu_send(EuThr *t, const EuIns *in, uint32_t em);

static inline void eu_waitset(EuThr *t, uint32_t chans, int target)
{
    for (int ch = 0; ch < 32; ch++) {
        if ((chans >> ch) & 1) {
            if (t->wait[ch] == EU_ALIVE) {
                t->nwait++;
            }
            t->wait[ch] = (uint32_t)target;
        }
    }
    t->act &= ~chans;
}

/* esegue un thread fino alla scrittura con EOT; 0 = finito bene */
static bool eu_hasj(int op);
static int eu_find(const EuIns *ins, int n, int64_t boff);

/* eu-traccia: 8 valori a 32 bit di un registro (byte off) */
static void eu_trace_reg(const EuThr *t, const char *what, int reg)
{
    const uint32_t *v = (const uint32_t *)(t->r + 32 * (reg & 127));
    float f[8];
    memcpy(f, v, 32);
    SAY("eu traccia %016" PRIx64 " t%d %s r%d: %08x %08x %08x %08x %08x %08x %08x %08x (%g %g %g %g)", t->trace,
        t->trace_n, what, reg, v[0], v[1], v[2], v[3], v[4], v[5], v[6], v[7], f[0], f[1], f[2], f[3]);
}

/* eu-traccia: dopo un'istruzione, i primi due canali della destinazione */
static void eu_trace_ins(const EuThr *t, const EuIns *in, uint32_t em)
{
    char dv[96] = "";
    if (in->d.file == EU_O_REG && in->d.off[0] < EU_R_SIZE - 8) {
        const uint8_t *p0 = t->r + in->d.off[0], *p1 = t->r + in->d.off[in->n > 1 ? 1 : 0];
        int ty = in->d.type;
        if (eu_tfloat(ty)) {
            snprintf(dv, sizeof(dv), "r%d.%d = %g, %g", in->d.off[0] / 32, in->d.off[0] % 32, eu_rawf(p0, ty),
                     eu_rawf(p1, ty));
        } else {
            snprintf(dv, sizeof(dv), "r%d.%d = %#" PRIx64 ", %#" PRIx64, in->d.off[0] / 32, in->d.off[0] % 32,
                     (uint64_t)eu_rawi(p0, ty), (uint64_t)eu_rawi(p1, ty));
        }
    } else if (in->d.file == EU_O_IND) {
        snprintf(dv, sizeof(dv), "indiretta a0.%d%+d", in->d.ind_sub, in->d.ind_imm);
    }
    /* F20: da dove leggono le sorgenti (registro, ARF, immediato) e i flag dopo l'istruzione */
    char sv[120] = "";
    int sl = 0;
    for (int k = 0; k < MIN(in->nsrc, 3) && sl < (int)sizeof(sv) - 24; k++) {
        const EuOp *o = &in->s[k];
        if (o->file == EU_O_IMM) {
            sl += snprintf(sv + sl, sizeof(sv) - sl, " s%d imm %#" PRIx64, k, o->imm);
        } else if (o->file == EU_O_IND) {
            sl += snprintf(sv + sl, sizeof(sv) - sl, " s%d ind", k);
        } else if (o->arf) {
            sl += snprintf(sv + sl, sizeof(sv) - sl, " s%d arf %#x.%d", k, o->arf, o->arfsub);
        } else if (o->file == EU_O_REG) {
            sl += snprintf(sv + sl, sizeof(sv) - sl, " s%d r%d.%d", k, o->off[0] / 32, o->off[0] % 32);
        }
    }
    uint16_t fl[4];
    memcpy(fl, t->r + EU_R_FLAG, 8);
    SAY("eu traccia %016" PRIx64 " t%d @%04x %s(%d) em %08x pred %d/f%d.%d%s cmod %d sat %d tipi %d/%d/%d: %s;%s; "
        "f0 %04x %04x f1 %04x %04x", t->trace, t->trace_n, in->boff, eu_opname(in->op), in->n, em, in->pred,
        in->flag / 32, (in->flag / 16) & 1, in->pinv ? "!" : "", in->cmod, in->sat, in->d.type, in->s[0].type,
        in->s[1].type, dv, sv, fl[0], fl[1], fl[2], fl[3]);
}

/* eu-maschere=on (F20): sr0.2 = Dispatch Mask (per il PS i punti accesi, senza i punti d'aiuto dei subspan), sr0.3 =
 * Vector Mask (i canali mandati: subspan interi), ce0 = canali attivi (aggiornato a ogni istruzione) */
static void eu_set_masc(EuThr *t, bool on, uint32_t dmask)
{
    t->masc = on;
    memset(t->r + EU_R_SR, 0, 32);
    if (on) {
        memcpy(t->r + EU_R_SR + 8, &dmask, 4);
        memcpy(t->r + EU_R_SR + 12, &t->disp, 4);
        memcpy(t->r + EU_R_CE, &t->disp, 4);
    }
}

/* eu-alt=on (F25): il modo dei float del thread dal bit 16 della DW3 di 3DSTATE_VS/3DSTATE_PS (0 IEEE, 1 alternativo),
 * anche in cr0.0 bit 0. In ALT niente infiniti né NaN: ±Fmax al loro posto (così 1/0 * 0 = 0 e non NaN). Spento, o acceso
 * con un thread IEEE: come prima, cr0 non si tocca (F26). Conta sempre i thread che lo chiedono. */
static void eu_set_alt(EuThr *t, bool on, uint32_t dw3, uint64_t *count)
{
    bool want = (dw3 >> 16) & 1;
    *count += want;
    t->alt = on && want;
    if (t->alt) {                                   /* F26: cr0 si tocca solo se il thread è davvero in ALT */
        uint32_t cr = 1;
        memcpy(t->r + EU_R_CR, &cr, 4);
    }
}

static int eu_run(EuThr *t, const EuProg *p, uint32_t *opstat)
{
    int ip = 0;
    t->eot = false;
    t->nwait = 0;
    t->act = t->disp;
    for (int ch = 0; ch < 32; ch++) {
        t->wait[ch] = (t->disp >> ch) & 1 ? EU_ALIVE : EU_DEAD;
    }
    uint64_t steps = 0;
    while (ip >= 0 && ip < p->n) {
        if (++steps > EU_STEPS) {
            t->err = "troppe istruzioni (ciclo?)";
            return -1;
        }
        if (t->nwait) {
            for (int ch = 0; ch < 32; ch++) {
                if (t->wait[ch] == (uint32_t)ip) {
                    t->wait[ch] = EU_ALIVE;
                    t->act |= 1u << ch;
                    t->nwait--;
                }
            }
            if (!t->act) {                                      /* nessun canale: si va al prossimo punto d'arrivo */
                uint32_t best = EU_DEAD, lowest = EU_DEAD;
                for (int ch = 0; ch < 32; ch++) {
                    uint32_t wv = t->wait[ch];
                    if (wv < EU_DEAD) {
                        lowest = MIN(lowest, wv);
                        if (wv > (uint32_t)ip) {
                            best = MIN(best, wv);
                        }
                    }
                }
                if (lowest == EU_DEAD) {
                    break;
                }
                ip = (int)(best != EU_DEAD ? best : lowest);
                continue;
            }
        }
        const EuIns *in = &p->ins[ip];
        if (t->masc) {                                          /* eu-maschere=on (F20): ce0 = canali attivi */
            memcpy(t->r + EU_R_CE, &t->act, 4);
        }
        if (in->bad) {                                          /* eu-salti=on: istruzione non decodificata */
            t->err = in->bad;
            return -1;
        }
        uint32_t all = in->n >= 32 ? 0xFFFFFFFFu : (1u << in->n) - 1;
        uint32_t em = (in->nomask ? all : (t->act >> in->co)) & all;
        if (opstat) {
            opstat[in->op]++;
        }
        switch (in->op) {
        case 0x22: {                                            /* if */
            uint32_t pm = eu_predmask(t, in) & em;
            int tgt = in->jip;
            if (tgt >= 0 && tgt < p->n && p->ins[tgt].op == 0x24) {
                tgt++;                                          /* chi non entra riprende dopo l'else */
            }
            eu_waitset(t, (em & ~pm) << in->co, tgt);
            ip++;
            break;
        }
        case 0x24:                                              /* else */
            eu_waitset(t, em << in->co, in->jip);
            ip++;
            break;
        case 0x27: {                                            /* while */
            uint32_t pm = eu_predmask(t, in) & em;
            eu_waitset(t, (em & ~pm) << in->co, ip + 1);
            ip = t->act ? in->jip : ip + 1;
            break;
        }
        case 0x28: case 0x29: case 0x2A: case 0x2E: {         /* break cont halt goto */
            uint32_t pm = eu_predmask(t, in) & em;
            eu_waitset(t, pm << in->co, in->uip);
            ip++;
            break;
        }
        case 0x20: {                                            /* jmpi: salto uniforme */
            bool go = !in->pred || (eu_predmask(t, in) & 1);
            if (go && in->jreg) {                               /* eu-salti=on: JIP dal registro (canale 0) */
                int64_t tb = (int64_t)in->boff + in->ilen + eu_geti(t, &in->s[1], 0);
                int tg = eu_find(p->ins, p->n, tb);
                if (tg < 0) {
                    t->err = "jmpi da registro fuori dal kernel";
                    return -1;
                }
                ip = tg;
                break;
            }
            ip = go ? in->jip : ip + 1;
            break;
        }
        case 0x25: case 0x2F: case 0x7E: case 0x30:             /* endif join nop wait */
            ip++;
            break;
        case 0x31: case 0x32: case 0x33: case 0x34: {
            if (in->pred) {
                em &= eu_predmask(t, in);
            }
            if (eu_send(t, in, em) < 0) {
                return -1;
            }
            if (in->eot) {
                t->eot = true;
                t->steps += steps;
                return 0;
            }
            ip++;
            break;
        }
        default: {
            uint32_t pm = eu_predmask(t, in);
            if (in->op == 0x02) {
                eu_alu(t, in, em, pm);
            } else {
                eu_alu(t, in, em & pm, pm);
            }
            if (t->trace) {
                eu_trace_ins(t, in, em & (in->op == 0x02 ? 0xFFFFFFFFu : pm));
            }
            ip++;
            break;
        }
        }
        if (t->trace && (eu_hasj(in->op) || in->op == 0x25)) {
            eu_trace_ins(t, in, em);
        }
    }
    t->steps += steps;
    if (!t->eot) {
        t->err = "fine del kernel senza EOT";
        return -1;
    }
    return 0;
}

/* --- formati delle superfici (lettura per il campionatore, scrittura per il render target) ------------------- */
enum { EU_K_UNORM, EU_K_SNORM, EU_K_UINT, EU_K_SINT, EU_K_FLOAT, EU_K_R11G11B10 };

typedef struct EuFmt {
    uint16_t fmt;
    uint8_t bpp, nc, kind, srgb, xa;
    uint8_t bits[4], map[4];        /* componenti dal bit 0 in su; map = canale d'uscita (0 R, 1 G, 2 B, 3 A) */
} EuFmt;

#define EU_F4(f, b, k, s, x, b0, b1, b2, b3, m0, m1, m2, m3) { f, b, 4, k, s, x, { b0, b1, b2, b3 }, { m0, m1, m2, m3 } }
#define EU_F3(f, b, k, s, b0, b1, b2, m0, m1, m2) { f, b, 3, k, s, 0, { b0, b1, b2, 0 }, { m0, m1, m2, 0 } }
#define EU_F2(f, b, k, b0, b1) { f, b, 2, k, 0, 0, { b0, b1, 0, 0 }, { 0, 1, 0, 0 } }
#define EU_F1(f, b, k, b0, m0) { f, b, 1, k, 0, 0, { b0, 0, 0, 0 }, { m0, 0, 0, 0 } }
static const EuFmt eu_fmts[] = {
    EU_F4(0x000, 16, EU_K_FLOAT, 0, 0, 32, 32, 32, 32, 0, 1, 2, 3),
    EU_F4(0x001, 16, EU_K_SINT, 0, 0, 32, 32, 32, 32, 0, 1, 2, 3),
    EU_F4(0x002, 16, EU_K_UINT, 0, 0, 32, 32, 32, 32, 0, 1, 2, 3),
    EU_F4(0x006, 16, EU_K_FLOAT, 0, 1, 32, 32, 32, 32, 0, 1, 2, 3),
    EU_F3(0x040, 12, EU_K_FLOAT, 0, 32, 32, 32, 0, 1, 2),
    EU_F3(0x041, 12, EU_K_SINT, 0, 32, 32, 32, 0, 1, 2),
    EU_F3(0x042, 12, EU_K_UINT, 0, 32, 32, 32, 0, 1, 2),
    EU_F4(0x080, 8, EU_K_UNORM, 0, 0, 16, 16, 16, 16, 0, 1, 2, 3),
    EU_F4(0x081, 8, EU_K_SNORM, 0, 0, 16, 16, 16, 16, 0, 1, 2, 3),
    EU_F4(0x082, 8, EU_K_SINT, 0, 0, 16, 16, 16, 16, 0, 1, 2, 3),
    EU_F4(0x083, 8, EU_K_UINT, 0, 0, 16, 16, 16, 16, 0, 1, 2, 3),
    EU_F4(0x084, 8, EU_K_FLOAT, 0, 0, 16, 16, 16, 16, 0, 1, 2, 3),
    EU_F4(0x08E, 8, EU_K_UNORM, 0, 1, 16, 16, 16, 16, 0, 1, 2, 3),
    EU_F4(0x08F, 8, EU_K_FLOAT, 0, 1, 16, 16, 16, 16, 0, 1, 2, 3),
    EU_F2(0x085, 8, EU_K_FLOAT, 32, 32),
    EU_F2(0x086, 8, EU_K_SINT, 32, 32),
    EU_F2(0x087, 8, EU_K_UINT, 32, 32),
    EU_F4(0x0C0, 4, EU_K_UNORM, 0, 0, 8, 8, 8, 8, 2, 1, 0, 3),
    EU_F4(0x0C1, 4, EU_K_UNORM, 1, 0, 8, 8, 8, 8, 2, 1, 0, 3),
    EU_F4(0x0C2, 4, EU_K_UNORM, 0, 0, 10, 10, 10, 2, 0, 1, 2, 3),
    EU_F4(0x0C3, 4, EU_K_UNORM, 1, 0, 10, 10, 10, 2, 0, 1, 2, 3),
    EU_F4(0x0C4, 4, EU_K_UINT, 0, 0, 10, 10, 10, 2, 0, 1, 2, 3),
    EU_F4(0x0C7, 4, EU_K_UNORM, 0, 0, 8, 8, 8, 8, 0, 1, 2, 3),
    EU_F4(0x0C8, 4, EU_K_UNORM, 1, 0, 8, 8, 8, 8, 0, 1, 2, 3),
    EU_F4(0x0C9, 4, EU_K_SNORM, 0, 0, 8, 8, 8, 8, 0, 1, 2, 3),
    EU_F4(0x0CA, 4, EU_K_SINT, 0, 0, 8, 8, 8, 8, 0, 1, 2, 3),
    EU_F4(0x0CB, 4, EU_K_UINT, 0, 0, 8, 8, 8, 8, 0, 1, 2, 3),
    EU_F2(0x0CC, 4, EU_K_UNORM, 16, 16),
    EU_F2(0x0CD, 4, EU_K_SNORM, 16, 16),
    EU_F2(0x0CE, 4, EU_K_SINT, 16, 16),
    EU_F2(0x0CF, 4, EU_K_UINT, 16, 16),
    EU_F2(0x0D0, 4, EU_K_FLOAT, 16, 16),
    EU_F4(0x0D1, 4, EU_K_UNORM, 0, 0, 10, 10, 10, 2, 2, 1, 0, 3),
    EU_F4(0x0D2, 4, EU_K_UNORM, 1, 0, 10, 10, 10, 2, 2, 1, 0, 3),
    { 0x0D3, 4, 3, EU_K_R11G11B10, 0, 0, { 11, 11, 10, 0 }, { 0, 1, 2, 0 } },
    EU_F1(0x0D6, 4, EU_K_SINT, 32, 0),
    EU_F1(0x0D7, 4, EU_K_UINT, 32, 0),
    EU_F1(0x0D8, 4, EU_K_FLOAT, 32, 0),
    EU_F4(0x0E9, 4, EU_K_UNORM, 0, 1, 8, 8, 8, 8, 2, 1, 0, 3),
    EU_F4(0x0EA, 4, EU_K_UNORM, 1, 1, 8, 8, 8, 8, 2, 1, 0, 3),
    EU_F4(0x0EB, 4, EU_K_UNORM, 0, 1, 8, 8, 8, 8, 0, 1, 2, 3),
    EU_F4(0x0EC, 4, EU_K_UNORM, 1, 1, 8, 8, 8, 8, 0, 1, 2, 3),
    EU_F4(0x0EE, 4, EU_K_UNORM, 0, 1, 10, 10, 10, 2, 2, 1, 0, 3),
    EU_F3(0x100, 2, EU_K_UNORM, 0, 5, 6, 5, 2, 1, 0),
    EU_F3(0x101, 2, EU_K_UNORM, 1, 5, 6, 5, 2, 1, 0),
    EU_F4(0x102, 2, EU_K_UNORM, 0, 0, 5, 5, 5, 1, 2, 1, 0, 3),
    EU_F4(0x104, 2, EU_K_UNORM, 0, 0, 4, 4, 4, 4, 2, 1, 0, 3),
    EU_F2(0x106, 2, EU_K_UNORM, 8, 8),
    EU_F2(0x107, 2, EU_K_SNORM, 8, 8),
    EU_F2(0x108, 2, EU_K_SINT, 8, 8),
    EU_F2(0x109, 2, EU_K_UINT, 8, 8),
    EU_F1(0x10A, 2, EU_K_UNORM, 16, 0),
    EU_F1(0x10B, 2, EU_K_SNORM, 16, 0),
    EU_F1(0x10C, 2, EU_K_SINT, 16, 0),
    EU_F1(0x10D, 2, EU_K_UINT, 16, 0),
    EU_F1(0x10E, 2, EU_K_FLOAT, 16, 0),
    EU_F1(0x113, 2, EU_K_UNORM, 16, 3),
    EU_F1(0x117, 2, EU_K_FLOAT, 16, 3),
    EU_F4(0x11A, 2, EU_K_UNORM, 0, 1, 5, 5, 5, 1, 2, 1, 0, 3),
    EU_F1(0x140, 1, EU_K_UNORM, 8, 0),
    EU_F1(0x141, 1, EU_K_SNORM, 8, 0),
    EU_F1(0x142, 1, EU_K_SINT, 8, 0),
    EU_F1(0x143, 1, EU_K_UINT, 8, 0),
    EU_F1(0x144, 1, EU_K_UNORM, 8, 3),
};

static const EuFmt *eu_fmt(uint32_t fmt)
{
    for (size_t i = 0; i < ARRAY_SIZE(eu_fmts); i++) {
        if (eu_fmts[i].fmt == fmt) {
            return &eu_fmts[i];
        }
    }
    return NULL;
}

static inline float eu_s2l(float c)
{
    return c <= 0.04045f ? c / 12.92f : powf((c + 0.055f) / 1.055f, 2.4f);
}

static inline float eu_l2s(float c)
{
    return c <= 0.0031308f ? c * 12.92f : 1.055f * powf(c, 1.0f / 2.4f) - 0.055f;
}

static float eu_f11(uint32_t v, int mb)                     /* float senza segno a 11 o 10 bit (5 di esponente) */
{
    uint32_t e = v >> mb, m = v & ((1u << mb) - 1);
    if (e == 0) {
        return ldexpf((float)m, -14 - mb);
    }
    if (e == 31) {
        return m ? NAN : INFINITY;
    }
    return ldexpf((float)(m | (1u << mb)), (int)e - 15 - mb);
}

/* un punto -> 4 valori a 32 bit (float, oppure interi per i formati interi) */
static void eu_unpack(const EuFmt *f, const uint8_t *p, uint32_t o[4])
{
    float one = 1.0f;
    o[0] = o[1] = o[2] = 0;
    if (f->kind == EU_K_UINT || f->kind == EU_K_SINT) {
        o[3] = 1;
    } else {
        memcpy(&o[3], &one, 4);
    }
    if (f->kind == EU_K_R11G11B10) {
        uint32_t v = (uint32_t)p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24;
        float r = eu_f11(v & 0x7FF, 6), g = eu_f11((v >> 11) & 0x7FF, 6), b = eu_f11(v >> 22, 5);
        memcpy(&o[0], &r, 4);
        memcpy(&o[1], &g, 4);
        memcpy(&o[2], &b, 4);
        return;
    }
    int bit = 0;
    for (int i = 0; i < f->nc; i++) {
        int nb = f->bits[i], ch = f->map[i];
        uint32_t v = 0;
        if (nb == 32) {
            memcpy(&v, p + bit / 8, 4);
        } else if (nb == 8 && !(bit & 7)) {
            v = p[bit >> 3];
        } else if (nb == 16 && !(bit & 7)) {
            v = (uint32_t)p[bit >> 3] | (uint32_t)p[(bit >> 3) + 1] << 8;
        } else {
            uint32_t w = 0;
            int byte = bit >> 3;
            for (int k = 0; k < 4 && byte + k < f->bpp; k++) {
                w |= (uint32_t)p[byte + k] << (8 * k);
            }
            v = (w >> (bit & 7)) & ((1u << nb) - 1);
        }
        bit += nb;
        if (f->xa && ch == 3) {
            continue;
        }
        float fv;
        switch (f->kind) {
        case EU_K_UNORM:
            fv = nb == 32 ? (float)((double)v / 4294967295.0) : (float)v / (float)((1u << nb) - 1);
            if (f->srgb && ch < 3) {
                fv = eu_s2l(fv);
            }
            memcpy(&o[ch], &fv, 4);
            break;
        case EU_K_SNORM: {
            int32_t sv = nb == 32 ? (int32_t)v : (int32_t)(v << (32 - nb)) >> (32 - nb);
            float mx = nb == 32 ? 2147483647.0f : (float)((1u << (nb - 1)) - 1);
            fv = MAX(-1.0f, (float)sv / mx);
            memcpy(&o[ch], &fv, 4);
            break;
        }
        case EU_K_FLOAT:
            if (nb == 16) {
                fv = d3_half((uint16_t)v);
                memcpy(&o[ch], &fv, 4);
            } else {
                o[ch] = v;
            }
            break;
        case EU_K_SINT:
            o[ch] = nb == 32 ? v : (uint32_t)((int32_t)(v << (32 - nb)) >> (32 - nb));
            break;
        default:
            o[ch] = v;
        }
    }
}

/* 4 valori -> un punto (solo i formati scrivibili come render target) */
static bool eu_pack(const EuFmt *f, const uint32_t in[4], uint8_t *p)
{
    if (f->kind == EU_K_R11G11B10) {
        return false;
    }
    memset(p, 0, f->bpp);
    int bit = 0;
    for (int i = 0; i < f->nc; i++) {
        int nb = f->bits[i], ch = f->map[i];
        uint32_t v = 0;
        float fv;
        memcpy(&fv, &in[ch], 4);
        if (f->xa && ch == 3) {
            fv = 1.0f;
        }
        switch (f->kind) {
        case EU_K_UNORM: {
            if (f->srgb && ch < 3) {
                fv = eu_l2s(fv);
            }
            fv = !(fv > 0) ? 0 : fv > 1 ? 1 : fv;
            v = nb == 32 ? (uint32_t)llrint((double)fv * 4294967295.0) : (uint32_t)lrintf(fv * (float)((1u << nb) - 1));
            break;
        }
        case EU_K_SNORM: {
            fv = !(fv > -1) ? -1 : fv > 1 ? 1 : fv;
            float mx = nb == 32 ? 2147483647.0f : (float)((1u << (nb - 1)) - 1);
            v = (uint32_t)(int32_t)lrintf(fv * mx);
            break;
        }
        case EU_K_FLOAT:
            v = nb == 16 ? eu_f2h(fv) : in[ch];
            break;
        default:
            v = (f->xa && ch == 3) ? 1 : in[ch];
        }
        if (nb < 32) {
            v &= (1u << nb) - 1;
        }
        if (nb == 32) {
            memcpy(p + bit / 8, &v, 4);
        } else {
            uint64_t sh = (uint64_t)v << (bit & 7);
            for (int k = 0; (bit >> 3) + k < f->bpp && k < 5; k++) {
                p[(bit >> 3) + k] |= (uint8_t)(sh >> (8 * k));
            }
        }
        bit += nb;
    }
    return true;
}

/* --- stato in più che serve all'interprete (per contesto) e contatori --------------------------------------- */
typedef struct EuSt {
    uint64_t lrca;
    uint32_t sbe_swiz[16];          /* 3DSTATE_SBE_SWIZ: dettaglio degli attributi 0..15 */
    uint32_t sbe_acf[2];            /* 3DSTATE_SBE DW4-5 (Gen9): componenti attivi */
    uint32_t sgvs;                  /* 3DSTATE_VF_SGVS */
    uint32_t inst_step[D3_MAX_VE];  /* 3DSTATE_VF_INSTANCING: passo + 1 (0 = per vertice) */
    uint32_t sf[4], clip[4], vf[2];
    uint32_t wm_ds[4];
} EuSt;

typedef struct EuTex {
    bool tried, ok;
    D3Surf f;
    const EuFmt *fmt;
    /* eu-lod=on (F18): livelli mip. smin = Surface Min LOD, nmip = MIP Count (livelli in più dopo smin), base = Base Mip
     * Level (U4.1, per il filtro mip NONE); lox/loy = posizione di ogni livello nella superficie (punti) */
    bool mip;
    uint8_t smin, nmip;
    float base;
    uint32_t lox[16], loy[16];
} EuTex;

typedef struct EuRT {
    bool tried, ok;
    D3Surf f;
    const EuFmt *fmt;
    uint32_t e0;                    /* BLEND_STATE_ENTRY DW0 */
    uint32_t ox, oy;                /* eu-lod=on (F18): posizione del LOD (e della fetta) in cui si disegna */
} EuRT;

typedef struct Eu {
    GHashTable *progs;              /* impronta del kernel + stadio -> EuProg */
    GHashTable *sts;                /* lrca -> EuSt */
    GHashTable *why;                /* motivo -> contatore (disegni tornati a disegno-3d) */
    GHashTable *miss;               /* inventario: mancanza -> numero di kernel che ce l'hanno */
    EuThr *thr;
    uint64_t draws, done, fallback, vs_thr, ps_thr, pixels, prims, ns, ns_vs, ns_ps, aborted, rt_writes, samples;
    uint64_t alt_vs, alt_ps;        /* F25: thread con il bit «Floating Point Mode» (DW3 bit 16) = alternativo */
    uint64_t rt_reads, vs_off;
    uint64_t steps, culled, budget;
    uint32_t nprog_vs, nprog_ps, bad_vs, bad_ps, said_bad, said_draws;
    uint32_t opstat[128], slowop[128];
    uint32_t fmt_rt[512], fmt_tex[512];      /* formati visti (per disegno): render target e texture */
    /* eu-lod=on (F18): campionature a un livello oltre il primo, disegni che ne hanno, livelli usati, texture con più
     * livelli, render target a un LOD > 0 o in una fetta; texture con i canali scambiati (SCS non R, G, B, A) per formato */
    uint64_t lod_samples, lod_draws, lod_hist[16], mip_tex, rt_lod;
    uint32_t fmt_scs[512];
    /* eu-traccia (F18): kernel da seguire e thread ancora da scrivere */
    bool trace_parsed;
    int ntrace, trace_thr;
    uint64_t trace_hash[8];
    int trace_left[8];
    int trace_draws[8];             /* F21: righe «eu traccia disegno» già scritte per kernel */
    uint32_t msg[16][32];           /* SFID x tipo di messaggio */
    /* eu-superficie (F20): formati seguiti; superfici viste (render target o texture di quei formati, o scritte dal
     * blitter a una base già vista): disegni con gli shader veri / tornati a disegno-3d, punti scritti (non zero),
     * campionature (non zero), copie del blitter; righe già scritte */
    bool sup_parsed;
    int nsup, nsupe;
    uint32_t sup_fmt[8];
    struct {
        uint64_t base;
        uint32_t fmt, w, h;
        uint64_t d_eu, d_d3, px, px_nz, rd, rd_nz, blt, clr;
        uint64_t last_ps;
    } supe[24];
    uint32_t sup_said, sup_said_rd, sup_said_hist, sup_said_blt, sup_said_over, sup_said_next;
    int sup_follow;                 /* eu-superficie: 3DPRIMITIVE ancora da scrivere dopo un disegno su un formato seguito */
    GHashTable *sup_bltpa;          /* eu-superficie: pagina fisica scritta dal blitter -> 3DPRIMITIVE + 1 */
    GHashTable *sup_hist;           /* eu-superficie: indirizzo -> EuSupHist, tutti i render target e le copie */
    uint32_t acf_seen[4];
    uint64_t last_said;
    uint8_t *scratch;
} Eu;

typedef struct EuDraw {
    HmlIgd *s;
    GtCtx *c;
    D3State *st;
    EuSt *es;
    Eu *e;
    int stage;
    uint32_t bt, samp;              /* binding table e sampler dello stadio */
    /* VS */
    uint32_t (*vue)[EU_VUE][4];
    int nvue;
    uint64_t vs_trace;              /* F21: eu-traccia del primo thread VS di un disegno di un PS seguito (hash del PS) */
    /* PS */
    int16_t px[32], py[32];
    uint32_t cov;
    EuRT rt[8];
    EuTex tex[64];
    float blendk[4];
    bool blend_on;
    bool lod_any;                   /* eu-lod=on: il disegno ha campionato un livello oltre il primo */
    uint64_t pixels;
    int sup_i;                      /* eu-superficie (F20): voce della superficie del render target, -1 = niente */
    uint32_t sup_rd_said;           /* superfici lette già scritte nel registro per questo disegno (bit = voce) */
    uint64_t sup_px, sup_nz;
    uint8_t sup_first[16], sup_lastnz[16];
} EuDraw;

/* eu-superficie (F20): storia di ogni superficie scritta (render target di ogni disegno, destinazione di ogni copia
 * del blitter), anche prima che si sappia che va seguita: quando una superficie seguita si vede per la prima volta si
 * scrive chi l'aveva già scritta (stesso indirizzo o stessa pagina fisica) */
static Eu *eu_get(HmlIgd *s);
static bool eu_sup_fmt(HmlIgd *s, Eu *e, uint32_t fmt);

typedef struct EuSupHist {
    uint64_t va, pa;
    uint32_t fmt, w, h;
    uint64_t draws, fc, res, nopk, blt, blt_bad, first_prim, last_prim, last_ps, blt_prim;
    const char *blt_why;
} EuSupHist;

static EuSupHist *eu_sup_hist(Eu *e, uint64_t va, uint64_t pa)
{
    if (!e->sup_hist) {
        e->sup_hist = g_hash_table_new_full(g_int64_hash, g_int64_equal, NULL, g_free);
    }
    EuSupHist *h = g_hash_table_lookup(e->sup_hist, &va);
    if (!h && g_hash_table_size(e->sup_hist) < 8192) {
        h = g_new0(EuSupHist, 1);
        h->va = va;
        h->pa = pa;
        g_hash_table_insert(e->sup_hist, &h->va, h);
    }
    return h;
}

static void eu_sup_hist_say(Eu *e, const char *why, uint64_t va, uint64_t pa)
{
    if (!e->sup_hist || e->sup_said_hist >= 60) {
        return;
    }
    GHashTableIter it;
    gpointer kk, vv;
    int n = 0;
    g_hash_table_iter_init(&it, e->sup_hist);
    while (g_hash_table_iter_next(&it, &kk, &vv) && e->sup_said_hist < 60) {
        EuSupHist *h = vv;
        if (h->va != va && !(pa && h->pa == pa)) {
            continue;
        }
        n++;
        e->sup_said_hist++;
        SAY("eu traccia superficie %#" PRIx64 " (fisico %#" PRIx64 "): %s; già scritta come %#" PRIx64 " (fisico %#" PRIx64
            ", formato %#x %ux%u): disegni %" PRIu64 " (pulizie veloci %" PRIu64 ", risoluzioni %" PRIu64 ", senza PS %"
            PRIu64 "), 3DPRIMITIVE n.%" PRIu64 "-%" PRIu64 ", ultimo PS %016" PRIx64 ", blitter %" PRIu64 " (non eseguite %"
            PRIu64 "%s%s)", va, pa, why, h->va, h->pa, h->fmt, h->w, h->h, h->draws, h->fc, h->res, h->nopk, h->first_prim,
            h->last_prim, h->last_ps, h->blt, h->blt_bad, h->blt_why ? ": " : "", h->blt_why ? h->blt_why : "");
    }
    if (!n && e->sup_said_hist < 60) {
        e->sup_said_hist++;
        SAY("eu traccia superficie %#" PRIx64 " (fisico %#" PRIx64 "): %s; nessuna scrittura prima (né 3D né blitter, "
            "superfici viste %u)", va, pa, why, g_hash_table_size(e->sup_hist));
    }
}

/* eu-superficie (F20): ogni 3DPRIMITIVE, prima di disegnare (chiamata da hml-igd-3d.h): il render target nella storia */
static void eu_sup_draw_note(HmlIgd *s, GtCtx *c, D3State *st, D3Kernel *pk, int rt_bti, uint64_t prim)
{
    if (!s->eu || !s->eu_sup || !*s->eu_sup) {
        return;
    }
    Eu *e = eu_get(s);
    D3Surf f;
    if (!d3_surface(s, c, st, st->bt_ps, rt_bti, &f) || !f.base) {
        return;
    }
    uint64_t pa = 0;
    gt_xlate(s, c, false, f.base, &pa);
    if (pa && e->sup_bltpa && e->sup_said_over < 40) {          /* un render target sopra una copia del blitter */
        uint64_t k = pa & ~0xFFFull;
        uint64_t *v = g_hash_table_lookup(e->sup_bltpa, &k);
        if (v) {
            e->sup_said_over++;
            SAY("eu traccia superficie %#" PRIx64 " (fisico %#" PRIx64 ", formato %#x %ux%u): render target del "
                "3DPRIMITIVE n.%" PRIu64 " (PS %016" PRIx64 "%s%s) sopra una copia del blitter fatta al 3DPRIMITIVE n.%"
                PRIu64, f.base, pa, f.fmt, f.w, f.h, prim, pk ? pk->hash : 0, (st->ps[6] >> 8) & 1 ? ", pulizia veloce" : "",
                (st->ps[6] >> 6) & 3 ? ", risoluzione" : "", *v - 1);
        }
    }
    /* i 3DPRIMITIVE che seguono un disegno su un render target di un formato seguito: dove va il contenuto */
    bool want = eu_sup_fmt(s, e, f.fmt);
    if ((want || e->sup_follow > 0) && e->sup_said_next < 160) {
        e->sup_said_next++;
        char tb[96] = "";
        int tl = 0;
        for (int k = 0; pk && k < MIN(pk->nsample, 3) && tl < (int)sizeof(tb) - 32; k++) {
            D3Surf t2;
            if (d3_surface(s, c, st, st->bt_ps, pk->tex_bti[k], &t2)) {
                tl += snprintf(tb + tl, sizeof(tb) - tl, " %#x %ux%u@%#" PRIx64, t2.fmt, t2.w, t2.h, t2.base);
            }
        }
        SAY("eu traccia superficie seguito: 3DPRIMITIVE n.%" PRIu64 " render target %#" PRIx64 " (fisico %#" PRIx64
            ", formato %#x %ux%u)%s%s, PS %016" PRIx64 " (campionature %d, bti RT %d); texture:%s",
            prim, f.base, pa, f.fmt, f.w, f.h, (st->ps[6] >> 8) & 1 ? ", pulizia veloce" : "",
            (st->ps[6] >> 6) & 3 ? ", risoluzione" : "", pk ? pk->hash : 0, pk ? pk->nsample : 0, rt_bti,
            tl ? tb : " -");
    }
    e->sup_follow = want ? 6 : e->sup_follow - 1;
    EuSupHist *h = eu_sup_hist(e, f.base, pa);
    if (!h) {
        return;
    }
    h->fmt = f.fmt;
    h->w = f.w;
    h->h = f.h;
    if (!h->draws) {
        h->first_prim = prim;
    }
    h->draws++;
    h->last_prim = prim;
    h->fc += (st->ps[6] >> 8) & 1;
    h->res += ((st->ps[6] >> 6) & 3) != 0;
    h->nopk += !pk;
    h->last_ps = pk ? pk->hash : 0;
}

/* eu-superficie (F20): il formato è fra quelli seguiti? */
static bool eu_sup_fmt(HmlIgd *s, Eu *e, uint32_t fmt)
{
    if (!s->eu_sup || !*s->eu_sup) {
        return false;
    }
    if (!e->sup_parsed) {
        e->sup_parsed = true;
        const char *q = s->eu_sup;
        while (*q && e->nsup < 8) {
            char *end;
            uint64_t f = g_ascii_strtoull(q, &end, 16);
            if (end == q) {
                break;
            }
            e->sup_fmt[e->nsup++] = (uint32_t)f;
            q = *end ? end + 1 : end;
        }
    }
    for (int i = 0; i < e->nsup; i++) {
        if (e->sup_fmt[i] == fmt) {
            return true;
        }
    }
    return false;
}

/* eu-superficie (F20): voce di una superficie (base); nuova se add e il formato è seguito; -1 = niente */
static int eu_sup_find(HmlIgd *s, GtCtx *c, Eu *e, uint64_t base, uint32_t fmt, uint32_t w, uint32_t h, bool add)
{
    if (!s->eu_sup || !*s->eu_sup || !base) {
        return -1;
    }
    for (int i = 0; i < e->nsupe; i++) {
        if (e->supe[i].base == base) {
            return i;
        }
    }
    if (!add || !eu_sup_fmt(s, e, fmt) || e->nsupe >= (int)ARRAY_SIZE(e->supe)) {
        return -1;
    }
    int i = e->nsupe++;
    memset(&e->supe[i], 0, sizeof(e->supe[i]));
    e->supe[i].base = base;
    e->supe[i].fmt = fmt;
    e->supe[i].w = w;
    e->supe[i].h = h;
    {
        uint64_t pa = 0;
        EuSupHist *hh = e->sup_hist ? g_hash_table_lookup(e->sup_hist, &base) : NULL;
        if (hh) {
            pa = hh->pa;
        } else if (c) {
            gt_xlate(s, c, false, base, &pa);
        }
        char wb[64];
        snprintf(wb, sizeof(wb), "nuova superficie seguita, formato %#x %ux%u", fmt, w, h);
        eu_sup_hist_say(e, wb, base, pa);
    }
    return i;
}

static Eu *eu_get(HmlIgd *s)
{
    if (!s->eu_st) {
        Eu *e = g_new0(Eu, 1);
        e->progs = g_hash_table_new_full(g_int64_hash, g_int64_equal, NULL, NULL);
        e->sts = g_hash_table_new_full(g_int64_hash, g_int64_equal, NULL, g_free);
        e->why = g_hash_table_new_full(g_str_hash, g_str_equal, g_free, g_free);
        e->miss = g_hash_table_new_full(g_str_hash, g_str_equal, g_free, g_free);
        e->thr = g_malloc0(sizeof(EuThr));
        e->scratch = g_malloc0(EU_SCRATCH);
        eu_slowstat = e->slowop;
        s->eu_st = e;
    }
    return s->eu_st;
}

static EuSt *eu_state(Eu *e, uint64_t lrca)
{
    EuSt *st = g_hash_table_lookup(e->sts, &lrca);
    if (!st) {
        if (g_hash_table_size(e->sts) > 4096) {
            g_hash_table_remove_all(e->sts);
        }
        st = g_new0(EuSt, 1);
        st->lrca = lrca;
        g_hash_table_insert(e->sts, &st->lrca, st);
    }
    return st;
}

static void eu_why(Eu *e, const char *fmt, ...) G_GNUC_PRINTF(2, 3);
static void eu_why(Eu *e, const char *fmt, ...)
{
    char buf[96];
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(buf, sizeof(buf), fmt, ap);
    va_end(ap);
    uint64_t *n = g_hash_table_lookup(e->why, buf);
    if (!n) {
        if (g_hash_table_size(e->why) > 512) {
            return;
        }
        n = g_new0(uint64_t, 1);
        g_hash_table_insert(e->why, g_strdup(buf), n);
    }
    (*n)++;
}

/* comandi in più seguiti dall'interprete (si chiama da d3_cmd per ogni comando 3D) */
static void eu_cmd(HmlIgd *s, GtCtx *c, D3State *st3, const uint32_t *cmd, uint32_t n)
{
    (void)st3;
    if (!s->eu) {
        return;
    }
    EuSt *st = eu_state(eu_get(s), c->lrca);
    switch (cmd[0] >> 16) {
    case 0x7851:                                                /* 3DSTATE_SBE_SWIZ */
        for (uint32_t k = 0; k < 16 && 1 + k / 2 < n; k++) {
            st->sbe_swiz[k] = (cmd[1 + k / 2] >> (16 * (k & 1))) & 0xFFFF;
        }
        break;
    case 0x781F:                                                /* 3DSTATE_SBE */
        st->sbe_acf[0] = n > 4 ? cmd[4] : 0xFFFFFFFF;
        st->sbe_acf[1] = n > 5 ? cmd[5] : 0xFFFFFFFF;
        break;
    case 0x784A:                                                /* 3DSTATE_VF_SGVS */
        st->sgvs = n > 1 ? cmd[1] : 0;
        break;
    case 0x7849:                                                /* 3DSTATE_VF_INSTANCING */
        if (n > 2 && (cmd[1] & 0x3F) < D3_MAX_VE) {
            st->inst_step[cmd[1] & 0x3F] = (cmd[1] & (1u << 8)) ? cmd[2] + 1 : 0;
        }
        break;
    case 0x7813:                                                /* 3DSTATE_SF */
        memcpy(st->sf, cmd, sizeof(uint32_t) * MIN(n, 4u));
        break;
    case 0x7812:                                                /* 3DSTATE_CLIP */
        memcpy(st->clip, cmd, sizeof(uint32_t) * MIN(n, 4u));
        break;
    case 0x780C:                                                /* 3DSTATE_VF */
        memcpy(st->vf, cmd, sizeof(uint32_t) * MIN(n, 2u));
        break;
    case 0x784E:                                                /* 3DSTATE_WM_DEPTH_STENCIL */
        memcpy(st->wm_ds, cmd, sizeof(uint32_t) * MIN(n, 4u));
        break;
    default:
        break;
    }
}

/* --- superfici per il PS e i messaggi -------------------------------------------------------------------------- */
/* eu-lod=on (F18): posizione in punti del livello mip lev di una superficie 2D di Gen9 (PRM Skylake, «Surface Layout
 * and Tiling», 2D Surfaces: LOD0 in alto a sinistra, LOD1 sotto LOD0, LOD2 a destra di LOD1, ogni altro sotto il
 * precedente; larghezze allineate a HALIGN e altezze a VALIGN, in punti), più la fetta dell'array (Minimum Array
 * Element x QPitch; il campo QPitch vale le righe / 4) */
static void eu_mip_pos(const D3Surf *f, int lev, uint32_t *ox, uint32_t *oy)
{
    static const uint32_t al[4] = { 4, 4, 8, 16 };
    uint32_t ha = al[(f->raw[0] >> 14) & 3], va = al[(f->raw[0] >> 16) & 3];
    uint32_t w0 = f->w, h0 = f->h, x = 0, y = 0;
    for (int l = 1; l <= lev; l++) {
        if (l == 1) {
            y = (h0 + va - 1) / va * va;
        } else if (l == 2) {
            uint32_t w1 = MAX(1u, w0 >> 1);
            x = (w1 + ha - 1) / ha * ha;
        } else {
            uint32_t hp = MAX(1u, h0 >> (l - 1));
            y += (hp + va - 1) / va * va;
        }
    }
    if ((f->raw[0] >> 28) & 1) {                                /* Surface Array: Minimum Array Element */
        y += ((f->raw[4] >> 7) & 0x7FF) * ((f->raw[1] & 0x7FFF) << 2);
    }
    *ox = x;
    *oy = y;
}

static void eu_mip_init(const D3Surf *f, EuTex *t)
{
    t->mip = true;
    t->smin = (f->raw[5] >> 4) & 0xF;
    t->nmip = f->raw[5] & 0xF;
    t->base = ((f->raw[1] >> 19) & 0x1F) / 2.0f;
    for (int l = 0; l < 16; l++) {
        eu_mip_pos(f, l, &t->lox[l], &t->loy[l]);
    }
}

static EuTex *eu_tex(EuDraw *dw, int bti, EuTex *tmp)
{
    EuTex *t = bti < 64 ? &dw->tex[bti] : tmp;
    if (bti >= 64) {
        memset(tmp, 0, sizeof(*tmp));
    }
    if (!t->tried) {
        t->tried = true;
        if (d3_surface(dw->s, dw->c, dw->st, dw->bt, bti, &t->f) && t->f.base) {
            t->fmt = eu_fmt(t->f.fmt);
            dw->e->fmt_tex[t->f.fmt & 511]++;
            if (t->f.chsel && t->f.chsel != 0x977) {
                dw->e->fmt_scs[t->f.fmt & 511]++;
            }
            if (dw->s->eu_lod && t->f.type != 4) {
                eu_mip_init(&t->f, t);
                dw->e->mip_tex += t->nmip > 0;
            }
            t->ok = t->fmt != NULL;
            if (!t->ok) {
                eu_why(dw->e, "formato texture %#x", t->f.fmt);
            }
        }
    }
    return t;
}

/* puntatore del processore a len byte della memoria della GPU (stessa pagina), dalla TLB di disegno-3d */
static inline uint8_t *eu_hp(HmlIgd *s, GtCtx *c, uint64_t a, int len, bool wr)
{
    if ((a & 0xFFF) + (uint64_t)len > 4096) {
        return NULL;
    }
    D3Tlb *t = &s->d3->tlb[(a >> 12) % D3_TLB];
    if (t->va != (a >> 12) + 1 || !t->host) {
        t = d3_page(s, c, a);
        if (!t || !t->host) {
            return NULL;
        }
    }
    if (wr) {
        t->written = true;
        HML_SW_WRITE(s, t->pa + (a & 0xFFF), len, 2);
    }
    return t->host + (a & 0xFFF);
}

static float eu_u8f[256];

static inline void eu_unpack_fast(const EuFmt *f, const uint8_t *p, uint32_t o[4])
{
    if (f->bpp == 4 && f->kind == EU_K_UNORM && f->bits[0] == 8 && !f->srgb) {
        float v[4];
        if (!eu_u8f[255]) {
            for (int i = 0; i < 256; i++) {
                eu_u8f[i] = i / 255.0f;
            }
        }
        v[f->map[0]] = eu_u8f[p[0]];
        v[f->map[1]] = eu_u8f[p[1]];
        v[f->map[2]] = eu_u8f[p[2]];
        v[3] = f->xa ? 1.0f : eu_u8f[p[3]];
        if (f->xa) {
            v[f->map[3] == 3 ? 3 : f->map[3]] = 1.0f;
            v[3] = 1.0f;
        }
        memcpy(o, v, 16);
        return;
    }
    eu_unpack(f, p, o);
}

static inline bool eu_pack_fast(const EuFmt *f, const uint32_t in[4], uint8_t *p)
{
    if (f->bpp == 4 && f->kind == EU_K_UNORM && f->bits[0] == 8 && !f->srgb) {
        float v[4];
        memcpy(v, in, 16);
        for (int i = 0; i < 4; i++) {
            float x = (f->xa && f->map[i] == 3) ? 1.0f : v[f->map[i]];
            x = !(x > 0) ? 0 : x > 1 ? 1 : x;
            p[i] = (uint8_t)(x * 255.0f + 0.5f);
        }
        return true;
    }
    return eu_pack(f, in, p);
}

static bool eu_texel(EuDraw *dw, EuTex *t, int x, int y, uint32_t o[4])
{
    uint8_t p[16];
    uint64_t a;
    if (t->f.type == 4) {                                       /* buffer: x è l'elemento */
        a = t->f.base + (uint64_t)(uint32_t)x * t->fmt->bpp;
    } else {
        a = d3_texel(&t->f, (uint32_t)x, (uint32_t)y, t->fmt->bpp);
    }
    const uint8_t *hp = eu_hp(dw->s, dw->c, a, t->fmt->bpp, false);
    if (hp) {
        eu_unpack_fast(t->fmt, hp, o);
        return true;
    }
    if (!d3_rd(dw->s, dw->c, a, p, t->fmt->bpp)) {
        memset(o, 0, 16);
        return false;
    }
    eu_unpack_fast(t->fmt, p, o);
    return true;
}

/* eu-lod=on (F18): punto (x, y) del livello lev (assoluto) */
static bool eu_texel_l(EuDraw *dw, EuTex *t, int lev, int x, int y, uint32_t o[4])
{
    if (lev <= 0 || !t->mip) {
        return eu_texel(dw, t, x, y, o);
    }
    lev = MIN(lev, 15);
    return eu_texel(dw, t, x + (int)t->lox[lev], y + (int)t->loy[lev], o);
}

static inline int eu_wrapc(int v, int n, uint32_t mode, bool *border)
{
    switch (mode) {
    case 0: {                                                   /* WRAP */
        int r = v % n;
        return r < 0 ? r + n : r;
    }
    case 1: case 5: {                                           /* MIRROR, MIRROR_ONCE */
        int p = v % (2 * n);
        p = p < 0 ? p + 2 * n : p;
        if (mode == 5 && (v < -n || v >= 2 * n)) {
            return v < 0 ? 0 : n - 1;
        }
        return p < n ? p : 2 * n - 1 - p;
    }
    case 4: case 6:                                             /* CLAMP_BORDER, HALF_BORDER */
        if (v < 0 || v >= n) {
            *border = true;
            return 0;
        }
        return v;
    default:                                                    /* CLAMP, CUBE */
        return v < 0 ? 0 : v >= n ? n - 1 : v;
    }
}

/* --- messaggi ------------------------------------------------------------------------------------------------ */
static inline uint32_t eu_ld32(const uint8_t *p)
{
    uint32_t v;
    memcpy(&v, p, 4);
    return v;
}

static inline float eu_ldf32(const uint8_t *p)
{
    float v;
    memcpy(&v, p, 4);
    return v;
}

/* eu-lod=on (F18): un campione 2D al livello lev (assoluto), coordinate normalizzate (o in punti con nonorm), filtro
 * bilineare o punto più vicino; per i formati interi sempre il punto più vicino (valori interi) */
static void eu_samp2(EuDraw *dw, EuTex *tx, int lev, float u, float v, bool linear, bool isint, bool nonorm,
                     uint32_t tcx, uint32_t tcy, const float border[4], int offu, int offv, uint32_t o[4])
{
    int W = MAX(1, (int)tx->f.w >> lev), H = MAX(1, (int)tx->f.h >> lev);
    if (!nonorm) {
        u *= (float)W;
        v *= (float)H;
    }
    if (!linear || isint) {
        bool bd = false;
        int x = eu_wrapc((int)floorf(u) + offu, W, tcx, &bd), y = eu_wrapc((int)floorf(v) + offv, H, tcy, &bd);
        if (bd) {
            memcpy(o, border, 16);
        } else {
            eu_texel_l(dw, tx, lev, x, y, o);
        }
        return;
    }
    float fx = u - 0.5f + offu, fy = v - 0.5f + offv;
    float x0f = floorf(fx), y0f = floorf(fy), ax = fx - x0f, ay = fy - y0f;
    if (ax < 1.0f / 512) {                                      /* come la strada di prima: pesi quasi 0 o quasi 1 */
        ax = 0;
    } else if (ax > 1.0f - 1.0f / 512) {
        ax = 0;
        x0f += 1;
    }
    if (ay < 1.0f / 512) {
        ay = 0;
    } else if (ay > 1.0f - 1.0f / 512) {
        ay = 0;
        y0f += 1;
    }
    int x0 = (int)x0f, y0 = (int)y0f;
    float acc[4] = { 0, 0, 0, 0 };
    for (int k = 0; k < 4; k++) {
        float wgt = (k & 1 ? ax : 1 - ax) * (k & 2 ? ay : 1 - ay);
        if (wgt <= 0) {
            continue;
        }
        bool bd = false;
        int xx = eu_wrapc(x0 + (k & 1), W, tcx, &bd), yy = eu_wrapc(y0 + (k >> 1), H, tcy, &bd);
        uint32_t q[4];
        if (bd) {
            memcpy(q, border, 16);
        } else {
            eu_texel_l(dw, tx, lev, xx, yy, q);
        }
        for (int c2 = 0; c2 < 4; c2++) {
            float f;
            memcpy(&f, &q[c2], 4);
            acc[c2] += wgt * f;
        }
    }
    memcpy(o, acc, 16);
}

/* eu-lod=on (F18): scelta del LOD e campione con il filtro mip (PRM, «Sampler»: LOD dalle derivate del 2x2, + bias del
 * messaggio e di SAMPLER_STATE, limitato a Min/Max LOD; magnificazione se LOD <= 0; filtro mip NONE = Base Mip Level,
 * NEAREST = livello più vicino, LINEAR = fra i due livelli; poi + Surface Min LOD, fino a MIP Count) */
static void eu_samp_lod(EuDraw *dw, EuTex *tx, const uint32_t ss[4], float lod, bool isint, bool nonorm,
                        uint32_t tcx, uint32_t tcy, const float border[4], int offu, int offv, float u, float v,
                        uint32_t o[4])
{
    int mipf = (ss[0] >> 20) & 3, magf = (ss[0] >> 17) & 7, minf = (ss[0] >> 14) & 7;
    float minl = ((ss[1] >> 20) & 0xFFF) / 256.0f, maxl = ((ss[1] >> 8) & 0xFFF) / 256.0f;
    if (!isfinite(lod)) {
        lod = lod < 0 ? -32.0f : 0.0f;
    }
    lod = lod < minl ? minl : lod > maxl ? maxl : lod;
    bool linear = (lod <= 0 ? magf : minf) != 0;
    int nm = nonorm ? 0 : tx->nmip, l0;
    float frac = 0;
    if (mipf == 0) {
        l0 = (int)tx->base;
    } else if (mipf == 1) {
        l0 = (int)floorf(MAX(lod, 0.0f) + 0.5f);
    } else {
        float lc = MAX(lod, 0.0f);
        l0 = (int)floorf(lc);
        frac = lc - (float)l0;
    }
    if (l0 >= nm) {
        l0 = nm;
        frac = 0;
    }
    l0 = MAX(l0, 0);
    int a0 = MIN(tx->smin + l0, 15);
    while (a0 > 0 && ((tx->f.w >> a0) == 0 && (tx->f.h >> a0) == 0)) {
        a0--;
        frac = 0;
    }
    eu_samp2(dw, tx, a0, u, v, linear, isint, nonorm, tcx, tcy, border, offu, offv, o);
    if (frac > 1.0f / 256 && !isint && a0 < 15) {
        uint32_t o1[4];
        eu_samp2(dw, tx, a0 + 1, u, v, linear, isint, nonorm, tcx, tcy, border, offu, offv, o1);
        for (int k = 0; k < 4; k++) {
            float f0, f1;
            memcpy(&f0, &o[k], 4);
            memcpy(&f1, &o1[k], 4);
            f0 += frac * (f1 - f0);
            memcpy(&o[k], &f0, 4);
        }
    }
    int al = a0 - tx->smin + (frac > 0.5f);
    if (al > 0) {
        dw->e->lod_samples++;
        dw->e->lod_hist[MIN(al, 15)]++;
        dw->lod_any = true;
    }
}

/* campionatore (SFID 2) */
static int eu_sampler(EuThr *t, const EuIns *in, uint32_t desc, const uint8_t *pay, int mlen, uint8_t *resp, int rlen,
                      uint32_t em)
{
    EuDraw *dw = t->dw;
    int simd = (desc >> 17) & 3, type = (desc >> 12) & 0x1F, sidx = (desc >> 8) & 0xF, bti = desc & 0xFF;
    bool hdr = (desc >> 19) & 1;
    if (simd != 1 && simd != 2) {
        t->err = simd == 0 ? "campionatore SIMD4x2" : "campionatore SIMD32";
        return -1;
    }
    int nch = simd == 2 ? 16 : 8, pw = simd == 2 ? 2 : 1;
    uint32_t wmask = 0xF, gch = 0;
    int offu = 0, offv = 0;
    uint32_t sptr = dw->samp;
    if (hdr) {
        uint32_t h2 = eu_ld32(pay + 8);
        wmask = ~(h2 >> 12) & 0xF;
        offu = (int)((h2 >> 8) & 0xF) << 28 >> 28;
        offv = (int)((h2 >> 4) & 0xF) << 28 >> 28;
        gch = (h2 >> 16) & 3;
        uint32_t h3 = eu_ld32(pay + 12) & ~0x1Fu;
        if (h3) {
            sptr = h3;
        }
    }
    int p0 = hdr ? 1 : 0;
    EuTex tmp, *tx = eu_tex(dw, bti, &tmp);
    uint32_t ss[4] = { 0 };
    d3_rd(dw->s, dw->c, dw->st->sba_dynamic + sptr + 16u * sidx, ss, 16);
    if (t->trace) {
        SAY("eu traccia %016" PRIx64 " t%d campionatore: tipo %d SIMD%d bti %d sampler %d (%08x %08x %08x %08x), "
            "header %d; texture %s formato %#x %ux%u tiling %u, dw0 %08x dw1 %08x dw5 %08x dw7 %08x, base %#" PRIx64
            ", aux dw6 %08x", t->trace, t->trace_n, type, simd == 2 ? 16 : 8, bti, sidx, ss[0], ss[1], ss[2], ss[3], hdr,
            tx->ok ? "ok" : "NO", tx->f.fmt, tx->f.w, tx->f.h, tx->f.tile, tx->f.raw[0], tx->f.raw[1], tx->f.raw[5],
            tx->f.raw[7], tx->f.base, tx->f.raw[6]);
    }
    uint32_t tcx = (ss[3] >> 6) & 7, tcy = (ss[3] >> 3) & 7;
    bool nonorm = (ss[3] >> 10) & 1, linear = ((ss[0] >> 17) & 7) != 0;
    float border[4] = { 0, 0, 0, 0 };
    if (tcx >= 4 || tcy >= 4) {
        d3_rd(dw->s, dw->c, dw->st->sba_dynamic + ((ss[2] >> 6) << 6), border, 16);
    }
    /* parametri: [rif], [lod/bias], u, v, ... secondo il tipo */
    int pu = 0, pv = 1, plod = -1;
    bool ld = false;
    switch (type) {
    case 0: case 0x18: case 8: break;                           /* sample, sample_lz, gather4 */
    case 1: case 2: pu = 1; pv = 2; plod = type == 2 ? 0 : -1; break;   /* sample_b, sample_l */
    case 4: pu = 0; pv = 3; break;                              /* sample_d: u, dudx, dudy, v, ... */
    case 7: ld = true; plod = 2; break;                         /* ld: u, v, lod, r */
    case 0x1A: ld = true; break;                                /* ld_lz */
    case 10: break;                                             /* resinfo */
    default:
        t->err = "tipo di campionamento";
        eu_why(dw->e, "campionatore tipo %u", type);
        return -1;
    }
    int ri = 0;
    float r4[4][32];
    uint32_t i4[4][32];
    bool isint = tx->ok && (tx->fmt->kind == EU_K_UINT || tx->fmt->kind == EU_K_SINT);
    for (int ch = 0; ch < nch; ch++) {
        uint32_t o[4] = { 0, 0, 0, 0 };
        if (!((em >> ch) & 1) || !tx->ok) {
            for (int k = 0; k < 4; k++) {
                r4[k][ch] = 0;
                i4[k][ch] = 0;
            }
            continue;
        }
        const uint8_t *pp = pay + (p0 * 32);
        int W = (int)tx->f.w, H = tx->f.type == 4 ? 1 : (int)tx->f.h;
        if (type == 10 && dw->s->eu_lod && tx->mip) {        /* eu-lod=on: misure del livello chiesto */
            int lv = MIN(15, tx->smin + (int)eu_ld32(pp + ch * 4));
            i4[0][ch] = MAX(1, W >> lv);
            i4[1][ch] = tx->f.type == 4 ? 1 : MAX(1, H >> lv);
            i4[2][ch] = (tx->f.raw[3] >> 21) + 1;
            i4[3][ch] = tx->nmip + 1;
            continue;
        }
        if (type == 10) {                                       /* resinfo: larghezza, altezza, profondità, livelli */
            i4[0][ch] = W;
            i4[1][ch] = H;
            i4[2][ch] = (tx->f.raw[3] >> 21) + 1;
            i4[3][ch] = (tx->f.raw[5] & 0xF) + 1;
            continue;
        }
        if (ld && dw->s->eu_lod && tx->mip) {                /* eu-lod=on: ld al livello chiesto */
            int x = (int)eu_ld32(pp + (pu * pw) * 32 + ch * 4) + offu;
            int y = (int)eu_ld32(pp + (pv * pw) * 32 + ch * 4) + offv;
            int lq = type == 7 && (plod + 1) * pw <= mlen - p0 ? (int)eu_ld32(pp + (plod * pw) * 32 + ch * 4) : 0;
            int lv = tx->smin + lq;
            if (lq >= 0 && lq <= tx->nmip && lv < 16) {
                int Wl = MAX(1, W >> lv), Hl = tx->f.type == 4 ? 1 : MAX(1, H >> lv);
                if (x >= 0 && y >= 0 && x < Wl && y < Hl) {
                    eu_texel_l(dw, tx, lv, x, y, o);
                }
                if (lv > tx->smin) {
                    dw->e->lod_samples++;
                    dw->e->lod_hist[MIN(lq, 15)]++;
                    dw->lod_any = true;
                }
            }
        } else if (ld) {
            int x = (int)eu_ld32(pp + (pu * pw) * 32 + ch * 4) + offu;
            int y = (int)eu_ld32(pp + (pv * pw) * 32 + ch * 4) + offv;
            if (x >= 0 && y >= 0 && x < W && y < H) {
                eu_texel(dw, tx, x, y, o);
            }
        } else if (dw->s->eu_lod && tx->mip && type != 8) {   /* eu-lod=on: sample, sample_b, sample_l, sample_lz */
            float u = eu_ldf32(pp + (pu * pw) * 32 + ch * 4), v = eu_ldf32(pp + (pv * pw) * 32 + ch * 4);
            float lod = 0;
            if (type == 2) {                                    /* sample_l: LOD dal messaggio */
                lod = eu_ldf32(pp + ch * 4);
            } else if (type == 0 || type == 1 || type == 4) {   /* LOD dalle derivate nel 2x2 del canale */
                int q = ch & ~3;
                float Ws = (float)MAX(1, W >> tx->smin), Hs = (float)MAX(1, H >> tx->smin);
                float u0 = eu_ldf32(pp + (pu * pw) * 32 + q * 4), v0 = eu_ldf32(pp + (pv * pw) * 32 + q * 4);
                float u1 = eu_ldf32(pp + (pu * pw) * 32 + (q + 1) * 4), v1 = eu_ldf32(pp + (pv * pw) * 32 + (q + 1) * 4);
                float u2 = eu_ldf32(pp + (pu * pw) * 32 + (q + 2) * 4), v2 = eu_ldf32(pp + (pv * pw) * 32 + (q + 2) * 4);
                if (nonorm) {
                    Ws = Hs = 1;
                }
                float dxu = (u1 - u0) * Ws, dxv = (v1 - v0) * Hs, dyu = (u2 - u0) * Ws, dyv = (v2 - v0) * Hs;
                if (type == 4) {                                /* sample_d: derivate dal messaggio */
                    dxu = eu_ldf32(pp + (1 * pw) * 32 + ch * 4) * Ws;
                    dyu = eu_ldf32(pp + (2 * pw) * 32 + ch * 4) * Ws;
                    dxv = 5 * pw <= mlen - p0 ? eu_ldf32(pp + (4 * pw) * 32 + ch * 4) * Hs : 0;
                    dyv = 6 * pw <= mlen - p0 ? eu_ldf32(pp + (5 * pw) * 32 + ch * 4) * Hs : 0;
                }
                float rho = MAX(sqrtf(dxu * dxu + dxv * dxv), sqrtf(dyu * dyu + dyv * dyv));
                lod = rho > 0 ? log2f(rho) : -32.0f;
                if (type == 1) {                                /* sample_b: + bias del messaggio */
                    lod += eu_ldf32(pp + ch * 4);
                }
            }
            if (type != 0x18) {                                 /* bias di SAMPLER_STATE (S4.8), non per sample_lz */
                lod += (float)((int32_t)(ss[0] << 18) >> 19) / 256.0f;
            }
            eu_samp_lod(dw, tx, ss, lod, isint, nonorm, tcx, tcy, border, offu, offv, u, v, o);
        } else {
            float u = eu_ldf32(pp + (pu * pw) * 32 + ch * 4), v = eu_ldf32(pp + (pv * pw) * 32 + ch * 4);
            if (!nonorm) {
                u *= (float)W;
                v *= (float)H;
            }
            if (type == 8) {                                    /* gather4: i 4 punti del filtro, un canale */
                float fx = u - 0.5f + offu, fy = v - 0.5f + offv;
                int x0 = (int)floorf(fx), y0 = (int)floorf(fy);
                static const int gx[4] = { 0, 1, 1, 0 }, gy[4] = { 1, 1, 0, 0 };
                for (int k = 0; k < 4; k++) {
                    bool bd = false;
                    int xx = eu_wrapc(x0 + gx[k], W, tcx, &bd), yy = eu_wrapc(y0 + gy[k], H, tcy, &bd);
                    uint32_t q[4];
                    if (bd) {
                        memcpy(q, border, 16);
                    } else {
                        eu_texel(dw, tx, xx, yy, q);
                    }
                    o[k] = q[gch];
                }
            } else if (!linear || isint) {
                bool bd = false;
                int x = eu_wrapc((int)floorf(u) + offu, W, tcx, &bd), y = eu_wrapc((int)floorf(v) + offv, H, tcy, &bd);
                if (bd) {
                    memcpy(o, border, 16);
                } else {
                    eu_texel(dw, tx, x, y, o);
                }
            } else {                                            /* bilineare */
                float fx = u - 0.5f + offu, fy = v - 0.5f + offv;
                float x0f = floorf(fx), y0f = floorf(fy), ax = fx - x0f, ay = fy - y0f;
                /* pesi quasi 0 o quasi 1 (meno di 1/512): un texel solo, la differenza non si vede a 8 bit */
                if (ax < 1.0f / 512) {
                    ax = 0;
                } else if (ax > 1.0f - 1.0f / 512) {
                    ax = 0;
                    x0f += 1;
                }
                if (ay < 1.0f / 512) {
                    ay = 0;
                } else if (ay > 1.0f - 1.0f / 512) {
                    ay = 0;
                    y0f += 1;
                }
                int x0 = (int)x0f, y0 = (int)y0f;
                float acc[4] = { 0, 0, 0, 0 };
                for (int k = 0; k < 4; k++) {
                    float wgt = (k & 1 ? ax : 1 - ax) * (k & 2 ? ay : 1 - ay);
                    if (wgt <= 0) {
                        continue;
                    }
                    bool bd = false;
                    int xx = eu_wrapc(x0 + (k & 1), W, tcx, &bd), yy = eu_wrapc(y0 + (k >> 1), H, tcy, &bd);
                    uint32_t q[4];
                    if (bd) {
                        memcpy(q, border, 16);
                    } else {
                        eu_texel(dw, tx, xx, yy, q);
                    }
                    for (int c2 = 0; c2 < 4; c2++) {
                        float f;
                        memcpy(&f, &q[c2], 4);
                        acc[c2] += wgt * f;
                    }
                }
                memcpy(o, acc, 16);
            }
        }
        if (!isint && type != 8 && tx->f.chsel && tx->f.chsel != 0x977) {   /* 0x977 = R, G, B, A: niente da fare */
            float f4[4];
            memcpy(f4, o, 16);
            d3_swizzle(tx->f.chsel, f4);
            memcpy(o, f4, 16);
        }
        for (int k = 0; k < 4; k++) {
            i4[k][ch] = o[k];
        }
    }
    (void)r4;
    if (tx->ok && dw->s->eu_sup) {                             /* eu-superficie (F20): chi legge e che cosa */
        int si = eu_sup_find(dw->s, dw->c, dw->e, tx->f.base, tx->f.fmt, tx->f.w, tx->f.h, true);
        if (si >= 0) {
            Eu *e = dw->e;
            int nz = 0, n = 0, first = -1;
            for (int ch = 0; ch < nch; ch++) {
                if ((em >> ch) & 1) {
                    n++;
                    if (i4[0][ch] | i4[1][ch] | i4[2][ch] | i4[3][ch]) {
                        nz++;
                        if (first < 0) {
                            first = ch;
                        }
                    }
                }
            }
            e->supe[si].rd += n;
            e->supe[si].rd_nz += nz;
            if (e->sup_said_rd < 40 && t->stage == 1 && !((dw->sup_rd_said >> si) & 1)) {
                e->sup_said_rd++;
                dw->sup_rd_said |= 1u << si;
                int c0 = first >= 0 ? first : 0;
                SAY("eu traccia superficie %#" PRIx64 " (formato %#x %ux%u tiling %u, aux dw6 %08x): letta, campionatore "
                    "tipo %d bti %d, canali %d, non zero %d, primo non zero %08x %08x %08x %08x, punto %d,%d",
                    tx->f.base, tx->f.fmt, tx->f.w, tx->f.h, tx->f.tile, tx->f.raw[6], type, bti, n, nz, i4[0][c0],
                    i4[1][c0], i4[2][c0], i4[3][c0], dw->px[c0 + (in->co & 31)], dw->py[c0 + (in->co & 31)]);
            }
        }
    }
    for (int k = 0; k < 4; k++) {
        if (!((wmask >> k) & 1)) {
            continue;
        }
        for (int r = 0; r < pw; r++, ri++) {
            if (ri >= rlen) {
                break;
            }
            memcpy(resp + ri * 32, &i4[k][r * 8], 32);
        }
    }
    dw->e->samples += __builtin_popcount(em);
    (void)mlen;
    (void)in;
    return 0;
}

/* scrittura del render target (SFID 5, tipo 12) */
static EuRT *eu_rt(EuDraw *dw, int bti)
{
    if (bti >= 8) {
        return NULL;
    }
    EuRT *r = &dw->rt[bti];
    if (!r->tried) {
        r->tried = true;
        if (d3_surface(dw->s, dw->c, dw->st, dw->bt, bti, &r->f) && r->f.base && r->f.type == 1) {
            uint32_t lod = r->f.raw[5] & 0xF;                   /* per il render target: MIP Count / LOD = il LOD */
            bool arr = ((r->f.raw[0] >> 28) & 1) && ((r->f.raw[4] >> 7) & 0x7FF);
            if (dw->s->eu_lod && (lod || arr)) {                /* eu-lod=on (F18): si disegna nel livello giusto */
                eu_mip_pos(&r->f, (int)lod, &r->ox, &r->oy);
                r->f.w = MAX(1u, r->f.w >> lod);
                r->f.h = MAX(1u, r->f.h >> lod);
                dw->e->rt_lod++;
            }
            r->fmt = eu_fmt(r->f.fmt);
            dw->e->fmt_rt[r->f.fmt & 511]++;
            r->ok = r->fmt && r->fmt->kind != EU_K_R11G11B10;
            if (!r->ok) {
                eu_why(dw->e, "formato del render target %#x", r->f.fmt);
            }
        }
        if (dw->st->blend_set) {
            r->e0 = d3_rd32(dw->s, dw->c, dw->st->sba_dynamic + dw->st->blend_ptr + 4 + 8u * bti);
        }
    }
    return r->ok ? r : NULL;
}

/* blend con anche i fattori della seconda sorgente (dual source) */
static float eu_bfac(uint32_t f, const float s[4], const float s1[4], const float d[4], const float k[4], int ch)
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
    case 0x09: return s1[ch];
    case 0x0A: return s1[3];
    case 0x11: return 0;
    case 0x12: return 1 - s[ch];
    case 0x13: return 1 - s[3];
    case 0x14: return 1 - d[3];
    case 0x15: return 1 - d[ch];
    case 0x17: return 1 - k[ch];
    case 0x18: return 1 - k[3];
    case 0x19: return 1 - s1[ch];
    case 0x1A: return 1 - s1[3];
    default: return 1 - s[3];
    }
}

static void eu_blend2(uint32_t e0, const float src[4], const float s1[4], float dst[4], const float k[4])
{
    uint32_t sf = (e0 >> 26) & 31, df = (e0 >> 21) & 31, fn = (e0 >> 18) & 7;
    uint32_t saf = (e0 >> 13) & 31, daf = (e0 >> 8) & 31, afn = (e0 >> 5) & 7;
    float o[4];
    for (int ch = 0; ch < 4; ch++) {
        uint32_t a = ch == 3 ? saf : sf, b = ch == 3 ? daf : df, f = ch == 3 ? afn : fn;
        float x = src[ch] * eu_bfac(a, src, s1, dst, k, ch), y = dst[ch] * eu_bfac(b, src, s1, dst, k, ch);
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


/* lettura del render target (framebuffer fetch) */
static void eu_rt_get(EuDraw *dw, EuRT *r, int x, int y, uint32_t o[4])
{
    int bpp = r->fmt->bpp;
    uint8_t p[16];
    memset(o, 0, 16);
    if (x < 0 || y < 0 || (uint32_t)x >= r->f.w || (uint32_t)y >= r->f.h) {
        return;
    }
    uint64_t a = d3_texel(&r->f, (uint32_t)x + r->ox, (uint32_t)y + r->oy, bpp);
    const uint8_t *hp = eu_hp(dw->s, dw->c, a, bpp, false);
    if (hp) {
        eu_unpack_fast(r->fmt, hp, o);
    } else if (d3_rd(dw->s, dw->c, a, p, bpp)) {
        eu_unpack_fast(r->fmt, p, o);
    }
}

static void eu_rt_px2(EuDraw *dw, EuRT *r, int x, int y, const uint32_t col[4], const uint32_t *col1)
{
    int bpp = r->fmt->bpp;
    if (x < 0 || y < 0 || (uint32_t)x >= r->f.w || (uint32_t)y >= r->f.h) {
        return;
    }
    uint64_t a = d3_texel(&r->f, (uint32_t)x + r->ox, (uint32_t)y + r->oy, bpp);
    uint8_t p[16];
    uint8_t *hp = eu_hp(dw->s, dw->c, a, bpp, true);
    bool isint = r->fmt->kind == EU_K_UINT || r->fmt->kind == EU_K_SINT;
    uint32_t out[4];
    uint32_t wm = r->e0 & 0xF;                                  /* scrittura spenta: bit 0 B, 1 G, 2 R, 3 A */
    if (!isint && ((r->e0 >> 31) || wm)) {
        uint32_t old[4];
        float src[4], dst[4], o0[4];
        if (hp) {
            memcpy(p, hp, bpp);
        } else if (!d3_rd(dw->s, dw->c, a, p, bpp)) {
            return;
        }
        eu_unpack_fast(r->fmt, p, old);
        memcpy(src, col, 16);
        memcpy(dst, old, 16);
        memcpy(o0, old, 16);
        if (r->fmt->kind == EU_K_UNORM) {
            for (int k = 0; k < 4; k++) {
                src[k] = !(src[k] > 0) ? 0 : src[k] > 1 ? 1 : src[k];
            }
        }
        if (r->e0 >> 31) {
            float s1[4] = { 0, 0, 0, 0 };
            if (col1) {
                memcpy(s1, col1, 16);
            }
            eu_blend2(r->e0, src, s1, dst, dw->blendk);
        }
        if (wm & 8) { dst[3] = o0[3]; }
        if (wm & 4) { dst[0] = o0[0]; }
        if (wm & 2) { dst[1] = o0[1]; }
        if (wm & 1) { dst[2] = o0[2]; }
        memcpy(out, dst, 16);
    } else {
        memcpy(out, col, 16);
    }
    if (eu_pack_fast(r->fmt, out, p)) {
        if (hp) {
            memcpy(hp, p, bpp);
        } else {
            d3_wr(dw->s, dw->c, a, p, bpp);
        }
        dw->pixels++;
        if (dw->sup_i >= 0 && r->f.base == dw->e->supe[dw->sup_i].base) {   /* eu-superficie (F20) */
            bool nz = false;
            for (int k = 0; k < bpp; k++) {
                nz |= p[k] != 0;
            }
            if (!dw->sup_px) {
                memcpy(dw->sup_first, p, MIN(bpp, 16));
            }
            if (nz) {
                memcpy(dw->sup_lastnz, p, MIN(bpp, 16));
            }
            dw->sup_px++;
            dw->sup_nz += nz;
        }
        D3 *d = dw->s->d3;
        if (d->eu_wr && r->f.base == d->eu_base) {             /* attribuzione=on (F14) */
            D3Writer *wr = d->eu_wr;
            float fo[4] = { 0, 0, 0, 0 };
            if (!isint) {
                memcpy(fo, out, 16);
            }
            uint16_t c4 = d3_rgba4(fo);
            d3_mg(wr->mg_c, wr->mg_n, c4);
            wr->px_all++;
            d->eu_px++;
            if (d->eu_own && (uint32_t)x < d->eu_own->w && (uint32_t)y < d->eu_own->h) {
                d->eu_own->px[(size_t)y * d->eu_own->w + x] = wr->id << 12 | c4 >> 4;
                wr->px_screen++;
            }
        }
    }
}

static int eu_rtwrite(EuThr *t, const EuIns *in, uint32_t desc, const uint8_t *pay, int mlen, uint32_t em)
{
    EuDraw *dw = t->dw;
    int bti = desc & 0xFF, sub = (desc >> 8) & 7, sg = (desc >> 11) & 1;
    bool hdr = (desc >> 19) & 1;
    if (dw->stage != 1) {
        t->err = "render target fuori dal PS";
        return -1;
    }
    bool dual = sub == 2 || sub == 3;
    int nch = sub == 4 || dual ? 8 : 16, base = in->co ? in->co : dual ? (sub == 3 ? 8 : 0) : sg * nch;
    int o = hdr ? 2 : 0;
    EuRT *r = eu_rt(dw, bti);
    dw->e->rt_writes++;
    if (t->trace) {
        SAY("eu traccia %016" PRIx64 " t%d scrittura RT: bti %d tipo %d header %d; %s formato %#x %ux%u, blend %08x, "
            "LOD %u, primo punto %d,%d", t->trace, t->trace_n, bti, sub, hdr, r ? "ok" : "NO", r ? r->f.fmt : 0,
            r ? r->f.w : 0, r ? r->f.h : 0, r ? r->e0 : 0, r ? r->f.raw[5] & 0xF : 0, dw->px[base], dw->py[base]);
    }
    if (!r) {
        return 0;
    }
    for (int ch = 0; ch < nch; ch++) {
        int tc = base + ch;
        if (!((em >> ch) & 1) || tc >= 32 || !((dw->cov >> tc) & 1)) {
            continue;
        }
        uint32_t col[4], col1[4];
        for (int k = 0; k < 4; k++) {
            int reg, idx;
            if (sub == 1) {                                     /* replicato: RGBA nel primo registro */
                reg = o;
                idx = k;
            } else if (sub == 4 || dual) {
                reg = o + k;
                idx = ch;
            } else {
                reg = o + 2 * k + (ch >> 3);
                idx = ch & 7;
            }
            col[k] = reg < mlen ? eu_ld32(pay + reg * 32 + idx * 4) : 0;
            col1[k] = dual && reg + 4 < mlen ? eu_ld32(pay + (reg + 4) * 32 + idx * 4) : 0;
        }
        eu_rt_px2(dw, r, dw->px[tc], dw->py[tc], col, dual ? col1 : NULL);
    }
    return 0;
}

/* lettura del render target (SFID 5, tipo 13): il colore che c'è sotto i punti del thread */
static int eu_rtread(EuThr *t, const EuIns *in, uint32_t desc, uint8_t *resp, int rlen, uint32_t em)
{
    EuDraw *dw = t->dw;
    int bti = desc & 0xFF, sg = (desc >> 11) & 1;
    int nch = (desc >> 8) & 1 ? 8 : 16, pw = nch / 8, base = in->co ? in->co : sg * nch;
    if (dw->stage != 1) {
        t->err = "lettura del render target fuori dal PS";
        return -1;
    }
    EuRT *r = eu_rt(dw, bti);
    dw->e->rt_reads++;
    for (int ch = 0; ch < nch; ch++) {
        uint32_t o[4] = { 0, 0, 0, 0 };
        int tc = base + ch;
        if (r && ((em >> ch) & 1) && tc < 32) {
            eu_rt_get(dw, r, dw->px[tc], dw->py[tc], o);
        }
        for (int k = 0; k < 4; k++) {
            int reg = k * pw + (ch >> 3);
            if (reg < rlen) {
                memcpy(resp + reg * 32 + (ch & 7) * 4, &o[k], 4);
            }
        }
    }
    return 0;
}

/* scrittura URB SIMD8 del VS (SFID 6) */
static int eu_urb(EuThr *t, uint32_t desc, const uint8_t *pay, int mlen, uint32_t em)
{
    EuDraw *dw = t->dw;
    int opc = desc & 0xF;
    if (opc != 7) {
        t->err = "messaggio URB";
        eu_why(dw->e, "URB tipo %d", opc);
        return -1;
    }
    if (!dw->vue) {
        t->err = "URB fuori dal VS";
        return -1;
    }
    int gofs = (desc >> 4) & 0x7FF;
    bool perslot = (desc >> 17) & 1, mask = (desc >> 15) & 1;
    int k = 1, kslot = 0, kmask = 0;
    if (perslot) {
        kslot = k++;
    }
    if (mask) {
        kmask = k++;
    }
    int ndata = mlen - k;
    for (int v = 0; v < 8; v++) {
        if (!((em >> v) & 1)) {
            continue;
        }
        uint32_t vi = eu_ld32(pay + 4 * v);
        if ((int)vi >= dw->nvue) {
            continue;
        }
        int slot0 = gofs + (perslot ? (int)eu_ld32(pay + 32 * kslot + 4 * v) : 0);
        uint32_t cm = mask ? (eu_ld32(pay + 32 * kmask + 4 * v) >> 16) & 0xFF : 0xFF;
        for (int j = 0; j < ndata; j++) {
            int slot = slot0 + j / 4;
            if (slot >= 0 && slot < EU_VUE && ((cm >> (j & 7)) & 1)) {
                dw->vue[vi][slot][j & 3] = eu_ld32(pay + 32 * (k + j) + 4 * v);
            }
        }
    }
    return 0;
}

/* letture di dati: OWord block, untyped, byte scattered, A64 */
static uint64_t eu_buf_base(EuDraw *dw, int bti)
{
    if (bti >= 253) {                                           /* senza stato: relativo allo stato generale */
        return dw->st->sba_general;
    }
    D3Surf f;
    if (!d3_surface(dw->s, dw->c, dw->st, dw->bt, bti, &f)) {
        return 0;
    }
    return f.base;
}

static int eu_dataread(EuThr *t, int sfid, uint32_t desc, const uint8_t *pay, int mlen, uint8_t *resp, int rlen,
                       uint32_t em)
{
    EuDraw *dw = t->dw;
    int bti = desc & 0xFF, ctl = (desc >> 8) & 0x3F, type = (desc >> 14) & 0x1F;
    bool hdr = (desc >> 19) & 1;
    if ((sfid == 9 || sfid == 10) && (type == 0 || type == 1)) {          /* OWord block read (allineato o no) */
        uint32_t off = eu_ld32(pay + 8);
        uint64_t a = eu_buf_base(dw, bti) + (type == 0 ? (uint64_t)off * 16 : off);
        int bytes = MIN((ctl & 7) <= 1 ? 16 : 32 << ((ctl & 7) - 2), rlen * 32);
        d3_rd(dw->s, dw->c, a, resp, bytes);
        if ((ctl & 7) == 1 && rlen) {                           /* OWord alta: i dati nella seconda metà */
            memmove(resp + 16, resp, 16);
            memset(resp, 0, 16);
        }
        return 0;
    }
    if (sfid == 12 && type == 0x14) {                           /* A64 OWord block read */
        uint64_t a = (uint64_t)eu_ld32(pay) | (uint64_t)eu_ld32(pay + 4) << 32;
        int bytes = (ctl & 7) <= 1 ? 16 : 32 << ((ctl & 7) - 2);
        d3_rd(dw->s, dw->c, a, resp, MIN(bytes, rlen * 32));
        return 0;
    }
    if ((sfid == 12 && (type == 1 || type == 0x11)) || (sfid == 10 && type == 4) || (sfid == 12 && type == 0x10)) {
        bool a64 = type >= 0x10;
        int nch, pw, esz = 4;
        if (type == 1 || type == 0x11) {                        /* untyped: canali RGBA, maschera = spenti */
            int sm = (ctl >> 4) & 3;
            nch = sm == 1 ? 16 : 8;
        } else if (type == 4) {                                 /* byte scattered */
            nch = (ctl & 1) ? 16 : 8;
            esz = 1 << ((ctl >> 2) & 3);
        } else {                                                /* A64 scattered */
            nch = ((ctl >> 4) & 1) ? 16 : 8;
            esz = 1 << ((ctl >> 2) & 3);
            if ((ctl & 3) != 0) {                               /* dword o qword: esz elementi per canale */
                int nel = esz, ew = (ctl & 3) == 1 ? 4 : 8, pwq = nch / 8;
                int rr = 0;
                for (int k = 0; k < nel; k++) {
                    for (int half = 0; half < (ew == 8 ? 2 : 1); half++) {
                        for (int ch = 0; ch < nch; ch++) {
                            uint32_t v = 0;
                            if ((em >> ch) & 1) {
                                uint64_t a;
                                memcpy(&a, pay + (hdr ? 32 : 0) + ch * 8, 8);
                                d3_rd(dw->s, dw->c, a + (uint64_t)k * ew + half * 4, &v, 4);
                            }
                            int reg = rr + (ew == 8 ? (ch >> 2) : (ch >> 3)), idx = ew == 8 ? (ch & 3) * 2 + half : ch & 7;
                            if (reg < rlen) {
                                memcpy(resp + reg * 32 + idx * 4, &v, 4);
                            }
                        }
                    }
                    rr += ew == 8 ? 2 * pwq : pwq;
                }
                return 0;
            }
        }
        pw = nch / 8;
        int p0 = hdr ? 1 : 0;
        uint64_t base = a64 ? 0 : eu_buf_base(dw, bti);
        int r = 0;
        for (int k = 0; k < 4 && r < rlen; k++) {
            if ((type == 1 || type == 0x11) && ((ctl >> k) & 1)) {
                continue;
            }
            if (type != 1 && type != 0x11 && k > 0) {
                break;
            }
            for (int ch = 0; ch < nch; ch++) {
                uint32_t v = 0;
                if ((em >> ch) & 1) {
                    uint64_t a;
                    if (a64) {                          /* indirizzi a 64 bit, uno dopo l'altro */
                        memcpy(&a, pay + p0 * 32 + ch * 8, 8);
                    } else {
                        a = base + eu_ld32(pay + p0 * 32 + ch * 4);
                    }
                    a += (uint64_t)k * 4;
                    d3_rd(dw->s, dw->c, a, &v, MIN(esz, 4));
                }
                if (r + (ch >> 3) < rlen) {
                    memcpy(resp + (r + (ch >> 3)) * 32 + (ch & 7) * 4, &v, 4);
                }
            }
            r += pw;
        }
        return 0;
    }
    if (sfid == 10 && (type & 0x10)) {                          /* scratch: memoria privata del thread */
        bool wr = (type >> 3) & 1;
        int bs = (desc >> 12) & 3, nreg = bs == 3 ? 4 : bs + 1;
        uint32_t off = (desc & 0xFFF) * 32;
        uint8_t *sc = dw->e->scratch;
        if (off + nreg * 32 > EU_SCRATCH) {
            t->err = "scratch fuori";
            return -1;
        }
        if (wr) {
            memcpy(sc + off, pay + 32, (size_t)MIN(nreg, mlen - 1) * 32);
        } else {
            memcpy(resp, sc + off, (size_t)MIN(nreg, rlen) * 32);
        }
        return 0;
    }
    t->err = "lettura di dati";
    eu_why(dw->e, "messaggio SFID %d tipo %#x", sfid, type);
    return -1;
}

static int eu_send(EuThr *t, const EuIns *in, uint32_t em)
{
    uint32_t desc = in->desc, exdesc = in->exdesc;
    if (in->descreg) {
        desc = eu_ld32(t->r + EU_R_ADDR);
    }
    if (in->exdescreg) {
        exdesc = eu_ld32(t->r + EU_R_ADDR + 2 * in->exsub);
    }
    int mlen = (desc >> 25) & 0xF, rlen = (desc >> 20) & 0x1F;
    int exmlen = (in->op >= 0x33) ? (exdesc >> 6) & 0xF : 0;
    uint8_t pay[32 * 32], resp[32 * 32];
    for (int i = 0; i < mlen; i++) {
        memcpy(pay + 32 * i, t->r + ((in->src0reg + i) & 127) * 32, 32);
    }
    for (int i = 0; i < exmlen; i++) {
        memcpy(pay + 32 * (mlen + i), t->r + ((in->src1reg + i) & 127) * 32, 32);
    }
    int ml = mlen + exmlen;
    memset(resp, 0, (size_t)rlen * 32);
    int sfid = in->sfid & 0xF, rc = 0;
    if (t->trace) {
        SAY("eu traccia %016" PRIx64 " t%d @%04x %s(%d) em %08x: SFID %d desc %08x exdesc %08x mlen %d+%d rlen %d da r%d"
            " e r%d a r%d%s", t->trace, t->trace_n, in->boff, eu_opname(in->op), in->n, em, sfid, desc, exdesc, mlen,
            exmlen, rlen, in->src0reg, in->src1reg, in->dstreg, in->eot ? " EOT" : "");
        for (int i = 0; i < MIN(mlen, 10); i++) {
            eu_trace_reg(t, "messaggio", in->src0reg + i);
        }
        for (int i = 0; i < MIN(exmlen, 8); i++) {
            eu_trace_reg(t, "messaggio+", in->src1reg + i);
        }
    }
    t->dw->e->msg[sfid][sfid == 2 ? (desc >> 12) & 0x1F : sfid == 6 ? desc & 0xF : (desc >> 14) & 0x1F]++;
    switch (sfid) {
    case 2:
        rc = eu_sampler(t, in, desc, pay, ml, resp, rlen, em);
        break;
    case 5:
        if (((desc >> 14) & 0x1F) == 12) {
            rc = eu_rtwrite(t, in, desc, pay, ml, em);
        } else if (((desc >> 14) & 0x1F) == 13) {
            rc = eu_rtread(t, in, desc, resp, rlen, em);
        } else {
            t->err = "render cache";
            eu_why(t->dw->e, "render cache tipo %#x", (desc >> 14) & 0x1F);
            rc = -1;
        }
        break;
    case 6:
        rc = eu_urb(t, desc, pay, ml, em);
        break;
    case 9: case 10: case 12:
        rc = eu_dataread(t, sfid, desc, pay, ml, resp, rlen, em);
        break;
    case 0: case 3: case 7:                                     /* nullo, gateway, thread spawner: niente da fare */
        break;
    default:
        t->err = "SFID";
        eu_why(t->dw->e, "SFID %d", sfid);
        rc = -1;
    }
    if (rc < 0) {
        return rc;
    }
    if (rlen && in->dstgrf) {
        for (int i = 0; i < rlen; i++) {
            memcpy(t->r + ((in->dstreg + i) & 127) * 32, resp + 32 * i, 32);
        }
        for (int i = 0; t->trace && i < MIN(rlen, 8); i++) {
            eu_trace_reg(t, "risposta", in->dstreg + i);
        }
    }
    return 0;
}

/* --- kernel: decodifica una volta sola, cache per impronta ----------------------------------------------------- */
static bool eu_hasj(int op)
{
    return op == 0x20 || op == 0x22 || op == 0x24 || op == 0x25 || op == 0x27 || op == 0x28 || op == 0x29 ||
           op == 0x2A || op == 0x2E || op == 0x2F;
}

static int eu_find(const EuIns *ins, int n, int64_t boff)
{
    int lo = 0, hi = n - 1;
    while (lo <= hi) {
        int mid = (lo + hi) / 2;
        if (ins[mid].boff == boff) {
            return mid;
        }
        if (ins[mid].boff < boff) {
            lo = mid + 1;
        } else {
            hi = mid - 1;
        }
    }
    return -1;
}

/* messaggi che l'interprete sa fare (descrittore immediato); NULL = sì */
static const char *eu_msg_ok(int sfid, uint32_t desc, char *buf, size_t n)
{
    int t14 = (desc >> 14) & 0x1F;
    switch (sfid) {
    case 0: case 3: case 7:
        return NULL;
    case 2: {
        int simd = (desc >> 17) & 3, type = (desc >> 12) & 0x1F;
        if (simd != 1 && simd != 2) {
            snprintf(buf, n, "campionatore SIMD %d", simd);
            return buf;
        }
        if (type == 0 || type == 1 || type == 2 || type == 4 || type == 7 || type == 8 || type == 10 || type == 0x18 ||
            type == 0x1A) {
            return NULL;
        }
        snprintf(buf, n, "campionatore tipo %d", type);
        return buf;
    }
    case 5:
        if (t14 == 12 || t14 == 13) {
            return NULL;
        }
        snprintf(buf, n, "render cache tipo %d/%d", t14, (desc >> 8) & 7);
        return buf;
    case 6:
        if ((desc & 0xF) == 7) {
            return NULL;
        }
        snprintf(buf, n, "URB tipo %d", desc & 0xF);
        return buf;
    case 9: case 10:
        if (t14 == 0 || t14 == 1 || (sfid == 10 && t14 == 4) || (sfid == 10 && (t14 & 0x10))) {
            return NULL;                                        /* con il bit 18: scratch */
        }
        break;
    case 12:
        if (t14 == 1 || t14 == 0x11 || t14 == 0x14 || (t14 == 0x10 && ((desc >> 8) & 3) != 3)) {
            return NULL;
        }
        break;
    default:
        break;
    }
    snprintf(buf, n, "messaggio SFID %d tipo %#x", sfid, t14);
    return buf;
}

static void eu_miss(GHashTable *miss, const char *why)
{
    if (!miss) {
        return;
    }
    uint64_t *n = g_hash_table_lookup(miss, why);
    if (!n) {
        if (g_hash_table_size(miss) > 256) {
            return;
        }
        n = g_new0(uint64_t, 1);
        g_hash_table_insert(miss, g_strdup(why), n);
    }
    (*n)++;
}

static int eu_cmp_boff(const void *a, const void *b)
{
    uint32_t x = ((const EuIns *)a)->boff, y = ((const EuIns *)b)->boff;
    return x < y ? -1 : x > y;
}

/* decodifica seguendo il flusso: dall'inizio e da ogni punto d'arrivo dei salti, fino a un EOT o a un jmpi senza
 * condizione (dopo ci possono essere dati o altri blocchi raggiunti solo con i salti) */
static EuProg *eu_build(const uint8_t *code, uint32_t max, int stage, GHashTable *miss, bool tol)
{
    eu_jreg_ok = tol;
    GHashTable *seen = g_hash_table_new_full(g_str_hash, g_str_equal, g_free, NULL);
    char mbuf[64];
    EuProg *p = g_new0(EuProg, 1);
    /* F21: con eu-kernel oltre 256 KB (il PS a4e76b53055a78be di WindowServer, 89 campionature, non ha ancora l'EOT a
     * 256 KB) le istruzioni possono essere più di EU_MAXINS: la tabella cresce man mano, fino a una ogni 8 byte */
    int maxins = max > 262144 ? (int)(max / 8) + 16 : EU_MAXINS, cap = MIN(maxins, EU_MAXINS);
    EuIns *ins = g_new0(EuIns, cap);
    uint8_t *done = g_new0(uint8_t, max / 8 + 2);
    uint32_t work[256];
    int nw = 0, n = 0;
    uint32_t maxend = 0;
    int64_t far = 0;
    bool any_eot = false;
    p->stage = stage;
    work[nw++] = 0;
    while (nw && n < maxins) {
        uint32_t off = work[--nw];
        while (off + 8 <= max && n < maxins && !done[off / 8]) {
            uint32_t w[4], c2[2];
            int len;
            if (n >= cap) {                                     /* F21: solo con eu-kernel > 262144 */
                int nc = MIN(maxins, cap * 2);
                ins = g_renew(EuIns, ins, nc);
                memset(ins + cap, 0, sizeof(EuIns) * (size_t)(nc - cap));
                cap = nc;
            }
            memcpy(c2, code + off, 8);
            c2[0] = le32_to_cpu(c2[0]);
            c2[1] = le32_to_cpu(c2[1]);
            if (c2[0] & (1u << 29)) {
                eu_uncompact(c2, w);
                len = 8;
            } else {
                if (off + 16 > max) {
                    break;
                }
                memcpy(w, code + off, 16);
                for (int i = 0; i < 4; i++) {
                    w[i] = le32_to_cpu(w[i]);
                }
                len = 16;
            }
            EuIns *in = &ins[n];
            const char *why = eu_decode(w, in);
            in->boff = off;
            in->ilen = (uint8_t)len;
            p->njreg += in->jreg;
            done[off / 8] = 1;
            if (eu_hasj(in->op) && !in->jreg) {
                int64_t tj = (in->op == 0x20 ? (int64_t)off + len : (int64_t)off) + in->jip;
                int64_t tu = (int64_t)off + in->uip;
                in->jip = (int32_t)tj;                          /* per ora in byte assoluti */
                in->uip = (int32_t)tu;
                bool fj = in->op == 0x22 || in->op == 0x24 || in->op == 0x20 || in->op == 0x27 || in->op == 0x28 ||
                          in->op == 0x29 || in->op == 0x2A || in->op == 0x2E;
                bool fu = in->op == 0x28 || in->op == 0x29 || in->op == 0x2A || in->op == 0x2E;
                int64_t tg[2] = { fj ? tj : -1, fu ? tu : -1 };
                for (int k = 0; k < 2; k++) {
                    if (tg[k] >= 0 && tg[k] + 8 <= max && !(tg[k] & 7) && !done[tg[k] / 8] && nw < 256) {
                        work[nw++] = (uint32_t)tg[k];
                    }
                    if (tg[k] > far && tg[k] < max) {
                        far = tg[k];
                        p->far_op = in->op;
                        p->far_from = off;
                        p->far_to = (uint32_t)tg[k];
                    }
                }
            }
            if (in->op == 0x7E && in->sfid == 0xFF) {
                snprintf(mbuf, sizeof(mbuf), "%s opcode 0 trattato come nop", stage ? "PS" : "VS");
                if (!g_hash_table_contains(seen, mbuf)) {
                    g_hash_table_add(seen, g_strdup(mbuf));
                    eu_miss(miss, mbuf);
                }
            }
            if (!why && in->op >= 0x31 && in->op <= 0x34 && !in->descreg) {
                why = eu_msg_ok(in->sfid, in->desc, mbuf, sizeof(mbuf));
            }
            if (why) {
                char wb[96];
                snprintf(wb, sizeof(wb), "%s %s (%s)", stage ? "PS" : "VS", why, eu_opname(in->op));
                if (!g_hash_table_contains(seen, wb)) {           /* inventario: ogni mancanza una volta per kernel */
                    g_hash_table_add(seen, g_strdup(wb));
                    eu_miss(miss, wb);
                }
            }
            if (why && tol) {                                   /* eu-salti=on: errore solo se si esegue */
                char ib[120];
                snprintf(ib, sizeof(ib), "%s (%s, %#x)", why, eu_opname(in->op), in->op);
                in->bad = g_intern_string(ib);
                p->nbad++;
            } else if (why && !p->bad) {
                p->bad = why == mbuf ? "messaggio" : why;
                snprintf(p->why, sizeof(p->why), "%s (%s, %#x)", why, eu_opname(in->op), in->op);
            }
            n++;
            off += len;
            maxend = MAX(maxend, off);
            if (in->eot) {
                any_eot = true;
                if (!p->first_eot || off < p->first_eot) {
                    p->first_eot = off;
                }
                if (!in->pred) {
                    break;
                }
            }
            if (in->op == 0x20 && !in->pred && !in->jreg) {     /* salto senza condizione: il resto lo dicono i salti */
                break;
            }
        }
    }
    g_free(done);
    qsort(ins, n, sizeof(EuIns), eu_cmp_boff);
    p->n = n;
    p->size = maxend;
    if (!p->bad && !any_eot) {
        p->bad = "senza fine";
        snprintf(p->why, sizeof(p->why), "kernel senza EOT");
    }
    for (int i = 0; i < n && !p->bad; i++) {
        EuIns *in = &ins[i];
        if (!eu_hasj(in->op) || in->jreg) {
            continue;
        }
        int j = eu_find(ins, n, in->jip), u = eu_find(ins, n, in->uip);
        bool needj = in->op == 0x22 || in->op == 0x24 || in->op == 0x27 || in->op == 0x20;
        bool needu = in->op == 0x28 || in->op == 0x29 || in->op == 0x2A || in->op == 0x2E;
        if (((needj && j < 0) || (needu && u < 0)) && tol) {    /* eu-salti=on: errore solo se si esegue */
            if (!in->bad) {
                char ib[120];
                snprintf(ib, sizeof(ib), "salto fuori dal kernel (%s)", eu_opname(in->op));
                in->bad = g_intern_string(ib);
                p->nbad++;
            }
        } else if ((needj && j < 0) || (needu && u < 0)) {
            p->bad = "salto";
            snprintf(p->why, sizeof(p->why), "salto fuori dal kernel (%s)", eu_opname(in->op));
        }
        in->jip = j;
        in->uip = u;
    }
    p->ins = g_renew(EuIns, ins, MAX(n, 1));
    g_hash_table_destroy(seen);
    return p;
}

/* eu-traccia (F21): un kernel seguito che non si esegue. Pagine di memoria del kernel (tradotte o no, tutte a zero),
 * la prima istruzione con l'opcode 0 (memoria a zero) e le 16 istruzioni prima di lei, poi le ultime decodificate. */
static void eu_bad_kernel_note(HmlIgd *s, GtCtx *c, uint64_t addr, const uint8_t *code, uint32_t kmax, EuProg *p,
                               int stage)
{
    uint32_t pages = 0, unmapped = 0, zero = 0, first_un = UINT32_MAX, first_zero = UINT32_MAX;
    uint64_t pa0 = 0, pa_prev = 0;
    uint32_t breaks = 0;
    for (uint32_t off = 0; off < kmax; off += 4096) {
        uint64_t va = (addr & ~0xFFFull) + off, pa = 0;
        pages++;
        if (!gt_xlate(s, c, false, va, &pa)) {
            unmapped++;
            first_un = MIN(first_un, off);
        } else {
            if (!off) {
                pa0 = pa;
            } else if (pa != pa_prev + 4096) {
                breaks++;
            }
            pa_prev = pa;
        }
        bool z = true;
        uint32_t from = off ? off - (uint32_t)(addr & 0xFFF) : 0, to = MIN(kmax, off + 4096 - (uint32_t)(addr & 0xFFF));
        for (uint32_t i = from; i < to && z; i++) {
            z = !code[i];
        }
        if (z && from < to) {
            zero++;
            first_zero = MIN(first_zero, from);
        }
    }
    int op0 = -1;
    for (int i = 0; i < p->n; i++) {
        if (p->ins[i].op == 0x7E && p->ins[i].sfid == 0xFF) {
            op0 = i;
            break;
        }
    }
    SAY("eu traccia kernel %s %016" PRIx64 " non eseguibile (%s): indirizzo %#" PRIx64 " (fisico %#" PRIx64 "), %u pagine "
        "lette, non tradotte %u (la prima a +%#x), tutte a zero %u (la prima a +%#x), salti fisici %u; prima istruzione "
        "con opcode 0 a +%#x; istruzioni %d", stage ? "PS" : "VS", p->hash, p->why, addr, pa0, pages, unmapped,
        first_un == UINT32_MAX ? 0 : first_un, zero, first_zero == UINT32_MAX ? 0 : first_zero, breaks,
        op0 >= 0 ? p->ins[op0].boff : 0, p->n);
    int from = op0 >= 0 ? MAX(0, op0 - 16) : MAX(0, p->n - 16), to = op0 >= 0 ? MIN(p->n, op0 + 2) : p->n;
    for (int i = from; i < to; i++) {
        const EuIns *in = &p->ins[i];
        uint32_t w[4] = { 0 };
        memcpy(w, code + in->boff, MIN(16, (int)(kmax - in->boff)));
        SAY("eu traccia kernel %016" PRIx64 " +%#06x %s(%d)%s%s sfid %d desc %08x salti %d/%d %s; parole %08x %08x %08x %08x",
            p->hash, in->boff, in->op == 0x7E && in->sfid == 0xFF ? "opcode0" : eu_opname(in->op), in->n,
            in->eot ? " EOT" : "", in->pred ? " pred" : "", in->op >= 0x31 && in->op <= 0x34 ? in->sfid : -1,
            in->desc, in->jip, in->uip, in->bad ? in->bad : "", w[0], w[1], in->ilen == 16 ? w[2] : 0,
            in->ilen == 16 ? w[3] : 0);
    }
}

static EuProg *eu_prog(HmlIgd *s, GtCtx *c, Eu *e, uint64_t addr, D3Kernel *k, int stage)
{
    uint64_t key = k->hash ^ (stage ? 0x9E3779B97F4A7C15ull : 0) ^ ((uint64_t)k->size << 48);
    EuProg *p = g_hash_table_lookup(e->progs, &key);
    if (p) {
        return p;
    }
    if (g_hash_table_size(e->progs) > 2048) {                  /* non dovrebbe succedere: i kernel sono pochi */
        GHashTableIter it;
        gpointer kk, vv;
        g_hash_table_iter_init(&it, e->progs);
        while (g_hash_table_iter_next(&it, &kk, &vv)) {
            EuProg *q = vv;
            g_free(q->ins);
            g_free(q);
        }
        g_hash_table_remove_all(e->progs);
    }
    uint32_t kmax = eu_kmax(s);
    g_autofree uint8_t *code = g_malloc0(kmax);
    d3_rd(s, c, addr, code, kmax);
    eu_masc_ok = s->eu_masc;
    p = eu_build(code, kmax, stage, e->miss, s->eu_salti);
    p->key = key;
    p->hash = k->hash;
    if (p->bad && s->eu_trace) {                                /* F21: perché un kernel seguito non si esegue */
        char hx[20];
        snprintf(hx, sizeof(hx), "%016" PRIx64, k->hash);
        if (strstr(s->eu_trace, hx)) {
            eu_bad_kernel_note(s, c, addr, code, kmax, p, stage);
        }
    }
    g_hash_table_insert(e->progs, &p->key, p);
    if (stage) {
        e->nprog_ps++;
        e->bad_ps += p->bad != NULL;
    } else {
        e->nprog_vs++;
        e->bad_vs += p->bad != NULL;
    }
    if (e->said_bad < EU_SAY_BAD) {
        e->said_bad++;
        char forma[96] = "";
        if (p->far_op) {
            snprintf(forma, sizeof(forma), " (primo EOT a %u, salto più lontano: %s da %u a %u)", p->first_eot,
                     eu_opname(p->far_op), p->far_from, p->far_to);
        }
        char tolb[80] = "";
        if (p->nbad || p->njreg) {
            snprintf(tolb, sizeof(tolb), " (eu-salti: %d istruzioni non decodificate, %d jmpi da registro)", p->nbad,
                     p->njreg);
        }
        SAY("d3d eu: kernel %s %016" PRIx64 ": %d istruzioni, %u byte%s, %s%s%s", stage ? "PS" : "VS", p->hash, p->n,
            p->size, forma, p->bad ? "non eseguibile: " : "eseguibile", p->bad ? p->why : "", tolb);
    }
    return p;
}

/* --- costanti (push constant) di 3DSTATE_CONSTANT_*: i 4 buffer uno dopo l'altro ------------------------------- */
static int eu_push(EuDraw *dw, const uint32_t *cst, uint8_t *dst, int maxregs)
{
    int r = 0;
    for (int b = 0; b < 4; b++) {
        uint32_t rl = b == 0 ? cst[1] & 0xFFFF : b == 1 ? cst[1] >> 16 : b == 2 ? cst[2] & 0xFFFF : cst[2] >> 16;
        uint64_t p = ((uint64_t)cst[4 + 2 * b] << 32 | cst[3 + 2 * b]) & 0xFFFFFFFFFFE0ull;
        if (!rl) {
            continue;
        }
        int nr = MIN((int)rl, maxregs - r);
        if (nr <= 0) {
            break;
        }
        if (!(p && d3_rd(dw->s, dw->c, p, dst + 32 * r, 32 * nr))) {
            if (b != 0 || !d3_rd(dw->s, dw->c, dw->st->sba_dynamic + p, dst + 32 * r, 32 * nr)) {
                memset(dst + 32 * r, 0, 32 * nr);
            }
        }
        r += nr;
    }
    return r;
}

/* --- vertici: come il VF ------------------------------------------------------------------------------------- */
static const char *eu_vfetch(EuDraw *dw, uint32_t idx, uint32_t inst, uint32_t sinst, uint32_t attr[EU_MAXATTR][4])
{
    D3State *st = dw->st;
    static const uint32_t one_f = 0x3F800000;
    for (int e = 0; e < st->nve && e < EU_MAXATTR; e++) {
        uint32_t e0 = st->ve[e][0], e1 = st->ve[e][1];
        uint32_t vbi = e0 >> 26, fmt = (e0 >> 16) & 0x1FF, off = e0 & 0xFFF;
        uint32_t v[4] = { 0, 0, 0, one_f };
        if ((e0 >> 25) & 1 && vbi < D3_MAX_VB && st->vb[vbi].set && !st->vb[vbi].null) {
            const EuFmt *f = eu_fmt(fmt);
            if (!f) {
                eu_why(dw->e, "formato dei vertici %#x", fmt);
                return "formato dei vertici";
            }
            uint32_t step = dw->es->inst_step[e];
            uint32_t ix = step ? sinst + (step > 1 ? inst / (step - 1) : 0) : idx;
            uint8_t raw[16] = { 0 };
            d3_rd(dw->s, dw->c, st->vb[vbi].addr + (uint64_t)ix * st->vb[vbi].pitch + off, raw, f->bpp);
            eu_unpack(f, raw, v);
        }
        for (int k = 0; k < 4; k++) {
            uint32_t ctl = (e1 >> (28 - 4 * k)) & 7;
            attr[e][k] = ctl == 1 ? v[k] : ctl == 3 ? one_f : ctl == 4 ? 1 : 0;
        }
    }
    uint32_t sg = dw->es->sgvs;
    if ((sg >> 15) & 1 && (sg & 0x3F) < EU_MAXATTR) {
        attr[sg & 0x3F][(sg >> 13) & 3] = idx;
    }
    if ((sg >> 31) & 1 && ((sg >> 16) & 0x3F) < EU_MAXATTR) {
        attr[(sg >> 16) & 0x3F][(sg >> 29) & 3] = inst;
    }
    return NULL;
}

/* un thread del VS (SIMD8) per i vertici base..base+cnt-1 */
static int eu_vs(EuDraw *dw, const EuProg *p, int base, int cnt, uint32_t (*attr)[EU_MAXATTR][4])
{
    Eu *e = dw->e;
    EuThr *t = e->thr;
    D3State *st = dw->st;
    memset(t->r, 0, EU_R_SIZE);
    for (int v = 0; v < cnt; v++) {
        uint32_t h = (uint32_t)(base + v);
        memcpy(t->r + 32 + 4 * v, &h, 4);
    }
    int grf = (st->vs[6] >> 20) & 0x1F, ro = (st->vs[6] >> 4) & 0x3F, rl = (st->vs[6] >> 11) & 0x3F;
    int r = grf;
    if (r < 2) {
        r = 2;
    }
    r += eu_push(dw, st->const_vs, t->r + 32 * r, 128 - r);
    for (int a = 0; a < 2 * rl && r + 4 * a + 3 < 128; a++) {
        int src = 2 * ro + a;
        for (int k = 0; k < 4; k++) {
            uint8_t *q = t->r + 32 * (r + 4 * a + k);
            for (int v = 0; v < 8; v++) {
                uint32_t val = (v < cnt && src < EU_MAXATTR) ? attr[base + v][src][k] : 0;
                memcpy(q + 4 * v, &val, 4);
            }
        }
    }
    t->disp = (1u << cnt) - 1;
    eu_set_masc(t, dw->s->eu_masc, t->disp);
    eu_set_alt(t, dw->s->eu_alt, st->vs[3], &e->alt_vs);
    t->width = 8;
    t->stage = 0;
    t->err = NULL;
    t->dw = dw;
    if (dw->stage != 0 || base == 0) {
        memset(dw->tex, 0, sizeof(dw->tex));
    }
    dw->stage = 0;
    dw->bt = st->bt_vs;
    dw->samp = st->samp_vs;
    e->vs_thr++;
    t->trace = 0;
    if (dw->vs_trace && base == 0) {                            /* F21: il VS di un disegno di un PS seguito */
        t->trace = dw->vs_trace;
        t->trace_n = 0;
        const uint32_t *cs = st->const_vs;
        SAY("eu traccia %016" PRIx64 " t0: VS %016" PRIx64 " SIMD8, vertici %d, GRF dati %d, costanti fino a r%d (lunghezze "
            "%08x %08x, buffer %08x%08x %08x%08x), attributi %d da %d; il primo registro degli attributi r%d; modo dei "
            "float VS %s, PS %s (3DSTATE_VS DW3 %08x, 3DSTATE_PS DW3 %08x)%s",
            dw->vs_trace, p->hash, cnt, grf, r - 1, cs[1], cs[2], cs[4], cs[3], cs[6], cs[5], 2 * rl, 2 * ro, r,
            (st->vs[3] >> 16) & 1 ? "ALT" : "IEEE", (st->ps[3] >> 16) & 1 ? "ALT" : "IEEE", st->vs[3], st->ps[3],
            t->alt ? ", eseguito in ALT (eu-alt=on)" : "");
        for (int i = 0; i < MIN(r + 8 * rl, 40); i++) {
            eu_trace_reg(t, "ingresso", i);
        }
        HML_SW_VS(dw->s, dw->c, st->const_vs);              /* storia-scritture=vs (F25) */
        uint32_t nb = MIN(dw->s->eu_near, 0x400u) & ~31u;  /* eu-intorno=N (F26): la memoria attorno alle costanti */
        for (int b = 0; nb && b < 4; b++) {
            uint32_t bl = b == 0 ? cs[1] & 0xFFFF : b == 1 ? cs[1] >> 16 : b == 2 ? cs[2] & 0xFFFF : cs[2] >> 16;
            uint64_t bp = ((uint64_t)cs[4 + 2 * b] << 32 | cs[3 + 2 * b]) & 0xFFFFFFFFFFE0ull;
            if (!bl || !bp) {
                continue;
            }
            for (int64_t o = -(int64_t)nb; o < (int64_t)(32 * bl + nb); o += 32) {
                uint32_t m[8] = { 0 };
                bool ok = d3_rd(dw->s, dw->c, bp + o, m, 32);
                SAY("eu traccia %016" PRIx64 " t0 intorno buffer %d (%#" PRIx64 ") %s%#" PRIx64 ": %08x %08x %08x %08x "
                    "%08x %08x %08x %08x%s%s", dw->vs_trace, b, bp, o < 0 ? "-" : "+", (uint64_t)(o < 0 ? -o : o),
                    le32_to_cpu(m[0]), le32_to_cpu(m[1]), le32_to_cpu(m[2]), le32_to_cpu(m[3]), le32_to_cpu(m[4]),
                    le32_to_cpu(m[5]), le32_to_cpu(m[6]), le32_to_cpu(m[7]), ok ? "" : " (non tradotto)",
                    o >= 0 && o < 32 * (int64_t)bl ? " <- spinto" : "");
            }
        }
    }
    int rc = eu_run(t, p, e->opstat);
    t->trace = 0;
    return rc;
}

/* --- rasterizzazione e PS ------------------------------------------------------------------------------------ */
typedef struct EuPs {
    const EuProg *p;
    uint64_t hash0;                 /* hash del primo kernel del PS (quello delle righe a3d), per eu-traccia */
    int width, grf, nattr, nconst, halves;
    uint32_t bary;                  /* 3DSTATE_WM: modi baricentrici */
    bool srcz, srcw, cover, posoff, attr_en;
    uint8_t consts[128 * 32];
    float setup[64][2][8];          /* per attributo, 2 registri */
    int x0, y0, x1, y1;             /* taglio */
} EuPs;

typedef struct EuVtx {
    float x, y, z, w;               /* punto sullo schermo, z, w della clip */
    const uint32_t *vue;
} EuVtx;

/* eu-traccia (F18): il kernel con questo hash va seguito? (i primi EU_TRACE_THR thread) */
static uint64_t eu_trace_want(HmlIgd *s, Eu *e, uint64_t hash)
{
    if (!s->eu_trace || !*s->eu_trace) {
        return 0;
    }
    if (!e->trace_parsed) {
        e->trace_parsed = true;
        const char *q = s->eu_trace;
        while (*q && e->ntrace < 8) {
            char *end;
            uint64_t h = g_ascii_strtoull(q, &end, 16);
            if (end == q) {
                break;
            }
            e->trace_hash[e->ntrace] = h;
            e->trace_left[e->ntrace++] = EU_TRACE_THR;
            q = *end ? end + 1 : end;
        }
    }
    for (int i = 0; i < e->ntrace; i++) {
        if (e->trace_hash[i] == hash && e->trace_left[i] > 0) {
            e->trace_left[i]--;
            e->trace_thr++;
            return hash;
        }
    }
    return 0;
}

/* un thread del PS con nsub subspan raccolti in bx/by e la copertura cov (bit = canale) */
static void eu_ps_thread(EuDraw *dw, EuPs *ps, const EuVtx *v[3], const float bc[32][3], const float bp[32][3],
                         int nsub)
{
    Eu *e = dw->e;
    EuThr *t = e->thr;
    int W = ps->width, pw = MIN(16, W);
    uint8_t *r = t->r;
    memset(r, 0, 64 + 32 * ps->halves);
    uint32_t sp = dw->samp, btp = dw->bt;
    memcpy(r + 12, &sp, 4);
    memcpy(r + 16, &btp, 4);
    for (int j = 0; j < ps->halves; j++) {
        uint8_t *q = r + 32 * (1 + j);
        memset(q, 0, 32);
        for (int k = 0; k < 4; k++) {
            int sub = 4 * j + k;
            uint32_t xy = sub < nsub ? (uint32_t)(uint16_t)dw->px[4 * sub] | (uint32_t)(uint16_t)dw->py[4 * sub] << 16 : 0;
            memcpy(q + 8 + 4 * k, &xy, 4);
        }
        uint32_t m = (dw->cov >> (16 * j)) & 0xFFFF;
        memcpy(q + 28, &m, 4);
    }
    int reg = 1 + ps->halves;
    for (int j = 0; j < ps->halves; j++) {
        for (int mode = 0; mode < 6; mode++) {
            if (!((ps->bary >> mode) & 1)) {
                continue;
            }
            const float (*b)[3] = mode < 3 ? bp : bc;
            for (int g = 0; g < pw / 8; g++) {
                float *u = (float *)(r + 32 * (reg + 2 * g)), *vv = (float *)(r + 32 * (reg + 2 * g + 1));
                for (int i = 0; i < 8; i++) {
                    int ch = 16 * j + 8 * g + i;
                    u[i] = b[ch][1];
                    vv[i] = b[ch][2];
                }
            }
            reg += pw / 4;
        }
        if (ps->srcz) {
            float *z = (float *)(r + 32 * reg);
            for (int i = 0; i < pw; i++) {
                int ch = 16 * j + i;
                z[i] = bc[ch][0] * v[0]->z + bc[ch][1] * v[1]->z + bc[ch][2] * v[2]->z;
            }
            reg += pw / 8;
        }
        if (ps->srcw) {
            float *wv = (float *)(r + 32 * reg);
            for (int i = 0; i < pw; i++) {
                int ch = 16 * j + i;
                float iw = bc[ch][0] / v[0]->w + bc[ch][1] / v[1]->w + bc[ch][2] / v[2]->w;
                wv[i] = iw != 0 ? 1.0f / iw : 1.0f;
            }
            reg += pw / 8;
        }
        if (ps->posoff) {
            memset(r + 32 * reg, 0, 32);
            reg++;
        }
        if (ps->cover) {
            uint32_t *cv = (uint32_t *)(r + 32 * reg);
            for (int i = 0; i < pw; i++) {
                cv[i] = (dw->cov >> (16 * j + i)) & 1;
            }
            reg += pw / 8;
        }
    }
    int g0 = ps->grf;
    if (ps->nconst && g0 + ps->nconst <= 128) {
        memcpy(r + 32 * g0, ps->consts, 32 * ps->nconst);
    }
    int ga = g0 + ps->nconst;
    if (ps->attr_en && ga + 2 * ps->nattr <= 128) {
        memcpy(r + 32 * ga, ps->setup, 64 * ps->nattr);
    }
    uint32_t disp = 0;
    for (int s2 = 0; s2 < nsub; s2++) {
        disp |= 0xFu << (4 * s2);
    }
    t->disp = disp;
    eu_set_masc(t, dw->s->eu_masc, dw->cov & disp);
    eu_set_alt(t, dw->s->eu_alt, dw->st->ps[3], &e->alt_ps);
    t->width = W;
    t->stage = 1;
    t->err = NULL;
    t->dw = dw;
    e->ps_thr++;
    t->trace = eu_trace_want(dw->s, e, ps->p->hash);
    if (!t->trace && ps->hash0 != ps->p->hash) {
        t->trace = eu_trace_want(dw->s, e, ps->hash0);
    }
    if (t->trace) {
        t->trace_n = e->trace_thr;
        SAY("eu traccia %016" PRIx64 " t%d: PS SIMD%d, %d subspan, disp %08x, GRF dati %d, costanti %d, attributi %d, "
            "primo punto %d,%d", t->trace, t->trace_n, W, nsub, disp, ps->grf, ps->nconst, ps->nattr, dw->px[0], dw->py[0]);
        const uint32_t *cs = dw->st->const_ps;                  /* 3DSTATE_CONSTANT_PS e le due letture del buffer 0 */
        uint64_t b0 = ((uint64_t)cs[4] << 32 | cs[3]) & 0xFFFFFFFFFFE0ull;
        uint32_t va[4] = { 0 }, vr[4] = { 0 };
        bool oka = b0 && d3_rd(dw->s, dw->c, b0, va, 16), okr = d3_rd(dw->s, dw->c, dw->st->sba_dynamic + b0, vr, 16);
        SAY("eu traccia %016" PRIx64 " t%d costanti: %08x %08x %08x %08x %08x %08x %08x %08x %08x %08x, stato dinamico "
            "%#" PRIx64 "; buffer 0 assoluto %s %08x %08x %08x %08x, relativo %s %08x %08x %08x %08x", t->trace, t->trace_n,
            cs[1], cs[2], cs[3], cs[4], cs[5], cs[6], cs[7], cs[8], cs[9], cs[10], dw->st->sba_dynamic, oka ? "ok" : "no",
            va[0], va[1], va[2], va[3], okr ? "ok" : "no", vr[0], vr[1], vr[2], vr[3]);
        for (int i = 0; i < MIN(ps->grf + ps->nconst + 2 * ps->nattr, 40); i++) {
            eu_trace_reg(t, "ingresso", i);
        }
    }
    int rc = eu_run(t, ps->p, e->opstat);
    t->trace = 0;
    if (rc < 0) {
        e->aborted++;
        eu_why(e, "PS: %s", t->err ? t->err : "?");
    }
}

static inline int64_t eu_edge(int64_t ax, int64_t ay, int64_t bx, int64_t by, int64_t px, int64_t py)
{
    return (bx - ax) * (py - ay) - (by - ay) * (px - ax);
}

/* un triangolo (rect = RECTLIST: il riquadro dei tre vertici) */
static void eu_tri(EuDraw *dw, EuPs *ps, const EuVtx *v0, const EuVtx *v1, const EuVtx *v2, bool rect, bool *stop,
                   int64_t t0)
{
    const EuVtx *v[3] = { v0, v1, v2 };
    double area = (double)(v1->x - v0->x) * (v2->y - v0->y) - (double)(v1->y - v0->y) * (v2->x - v0->x);
    if (!isfinite(area) || fabs(area) < 1e-9) {
        return;
    }
    /* coordinate in punto fisso (8 bit sotto il punto) per gli spigoli */
    int64_t X[3], Y[3];
    for (int i = 0; i < 3; i++) {
        if (!isfinite(v[i]->x) || !isfinite(v[i]->y) || fabsf(v[i]->x) > 1e6f || fabsf(v[i]->y) > 1e6f) {
            return;
        }
        X[i] = llrintf(v[i]->x * 256.0f);
        Y[i] = llrintf(v[i]->y * 256.0f);
    }
    int64_t A = eu_edge(X[0], Y[0], X[1], Y[1], X[2], Y[2]);
    if (A == 0 && !rect) {
        return;
    }
    int sgn = A > 0 ? 1 : -1;
    float minx = MIN(v0->x, MIN(v1->x, v2->x)), maxx = MAX(v0->x, MAX(v1->x, v2->x));
    float miny = MIN(v0->y, MIN(v1->y, v2->y)), maxy = MAX(v0->y, MAX(v1->y, v2->y));
    int bx0 = MAX(ps->x0, (int)floorf(minx)) & ~1, bx1 = MIN(ps->x1, (int)ceilf(maxx));
    int by0 = MAX(ps->y0, (int)floorf(miny)) & ~1, by1 = MIN(ps->y1, (int)ceilf(maxy));
    if (bx0 >= bx1 || by0 >= by1) {
        return;
    }
    /* attributi: piani per pln (Δ1, Δ2, -, A0) */
    uint32_t cie = dw->st->sbe[3];
    for (int k = 0; k < ps->nattr; k++) {
        for (int c = 0; c < 4; c++) {
            float *q = &ps->setup[k][c >> 1][(c & 1) * 4];
            uint32_t r0 = v0->vue ? ((const uint32_t *)v0->vue)[k * 4 + c] : 0;
            uint32_t r1 = v1->vue ? ((const uint32_t *)v1->vue)[k * 4 + c] : 0;
            uint32_t r2 = v2->vue ? ((const uint32_t *)v2->vue)[k * 4 + c] : 0;
            float a0, a1, a2;
            memcpy(&a0, &r0, 4);
            memcpy(&a1, &r1, 4);
            memcpy(&a2, &r2, 4);
            if ((cie >> k) & 1) {
                q[0] = 0;
                q[1] = 0;
                memcpy(&q[3], &r0, 4);                          /* costante: il vertice che comanda, bit per bit */
            } else {
                q[0] = a1 - a0;
                q[1] = a2 - a0;
                q[3] = a0;
            }
            q[2] = 0;
        }
    }
    float bc[32][3], bp[32][3];
    int nsub = 0, per = ps->width / 4;
    dw->cov = 0;
    double ia = 1.0 / area;
    for (int y = by0; y < by1; y += 2) {
        for (int x = bx0; x < bx1; x += 2) {
            uint32_t m = 0;
            float lb[4][3];
            for (int k = 0; k < 4; k++) {
                int px = x + (k & 1), py = y + (k >> 1);
                double fx = px + 0.5, fy = py + 0.5;
                /* baricentriche: b1 = E(v2, v0, p) / area, b2 = E(v0, v1, p) / area */
                double b1 = ((double)(v0->x - v2->x) * (fy - v2->y) - (double)(v0->y - v2->y) * (fx - v2->x)) * ia;
                double b2 = ((double)(v1->x - v0->x) * (fy - v0->y) - (double)(v1->y - v0->y) * (fx - v0->x)) * ia;
                lb[k][0] = (float)(1 - b1 - b2);
                lb[k][1] = (float)b1;
                lb[k][2] = (float)b2;
                bool in;
                if (px < ps->x0 || py < ps->y0 || px >= ps->x1 || py >= ps->y1) {
                    in = false;
                } else if (rect) {
                    in = fx >= minx && fx < maxx && fy >= miny && fy < maxy;
                } else {
                    int64_t PX = (int64_t)px * 256 + 128, PY = (int64_t)py * 256 + 128;
                    in = true;
                    for (int ei = 0; ei < 3 && in; ei++) {
                        int a = (ei + 1) % 3, b = (ei + 2) % 3;
                        int64_t E = eu_edge(X[a], Y[a], X[b], Y[b], PX, PY) * sgn;
                        if (E < 0) {
                            in = false;
                        } else if (E == 0) {                    /* regola alto-sinistra */
                            int64_t dx = (X[b] - X[a]) * sgn, dy = (Y[b] - Y[a]) * sgn;
                            in = (dy < 0) || (dy == 0 && dx > 0);
                        }
                    }
                }
                m |= (uint32_t)in << k;
            }
            if (!m) {
                continue;
            }
            for (int k = 0; k < 4; k++) {
                int ch = 4 * nsub + k;
                dw->px[ch] = (int16_t)(x + (k & 1));
                dw->py[ch] = (int16_t)(y + (k >> 1));
                memcpy(bc[ch], lb[k], sizeof(lb[k]));
                float q0 = lb[k][0] / v0->w, q1 = lb[k][1] / v1->w, q2 = lb[k][2] / v2->w, sq = q0 + q1 + q2;
                if (sq != 0 && isfinite(sq)) {
                    bp[ch][0] = q0 / sq;
                    bp[ch][1] = q1 / sq;
                    bp[ch][2] = q2 / sq;
                } else {
                    memcpy(bp[ch], lb[k], sizeof(lb[k]));
                }
            }
            dw->cov |= m << (4 * nsub);
            if (++nsub == per) {
                eu_ps_thread(dw, ps, v, (const float (*)[3])bc, (const float (*)[3])bp, nsub);
                nsub = 0;
                dw->cov = 0;
                if (eu_tempo_pct(dw->s) < 100 && dw->s->d3->win_ns + (get_clock() - t0) > 950000000) {
                    *stop = true;
                    return;
                }
            }
        }
    }
    if (nsub) {
        eu_ps_thread(dw, ps, v, (const float (*)[3])bc, (const float (*)[3])bp, nsub);
        dw->cov = 0;
    }
}

/* --- un 3DPRIMITIVE eseguito con gli shader veri; false = torna alla strada di disegno-3d -------------------- */
static bool eu_draw(HmlIgd *s, GtCtx *c, D3State *st, const uint32_t *cmd, uint32_t len, D3Kernel *vk, D3Kernel *pk,
                    D3Surf *rt)
{
    if (!s->eu || len < 7) {
        return false;
    }
    Eu *e = eu_get(s);
    D3 *d = s->d3;
    int64_t t0 = get_clock();
    e->draws++;
    uint64_t f21_thr = e->ps_thr, f21_prims = e->prims, f21_culled = e->culled;   /* eu-traccia disegno (F21) */
    static EuDraw dwbuf;
    static EuPs psbuf;
    EuDraw *dw = &dwbuf;
    EuPs *ps = &psbuf;
    memset(dw, 0, sizeof(*dw));
    dw->s = s;
    dw->c = c;
    dw->st = st;
    dw->e = e;
    dw->es = eu_state(e, c->lrca);
    dw->sup_i = rt ? eu_sup_find(s, c, e, rt->base, rt->fmt, rt->w, rt->h, true) : -1;   /* eu-superficie (F20) */
    uint32_t (*attr)[EU_MAXATTR][4] = NULL;
    uint32_t (*vue)[EU_VUE][4] = NULL;
    uint32_t (*psin)[32][4] = NULL;
    EuVtx *vx = NULL;
    bool ok = false, any = false;
    const char *why = NULL;
    char whybuf[200];
#define EU_FALL(...) do { snprintf(whybuf, sizeof(whybuf), __VA_ARGS__); why = whybuf; goto end; } while (0)
    if (eu_tempo_pct(s) < 100 && d->win_ns > (int64_t)eu_tempo_pct(s) * 10000000) {   /* oltre il 60% (eu-tempo) */
        EU_FALL("tempo (oltre il %u%% del secondo)", eu_tempo_pct(s));
    }
    uint32_t topo = st->topo ? st->topo : cmd[1] & 0x3F;
    if (topo != 4 && topo != 5 && topo != 6 && topo != 7 && topo != 0x0E && topo != 0x0F) {
        EU_FALL("topologia %s", d3_topo_name(topo));
    }
    if (cmd[0] & (1u << 10)) {
        EU_FALL("parametri indiretti");
    }
    bool vs_on = vk && (st->vs[7] & 1);                         /* senza VS: la VUE sono i vertex element */
    if (vs_on && !(st->vs[7] & 4)) {
        EU_FALL("VS SIMD4x2");
    }
    if (!pk) {
        EU_FALL("senza PS");
    }
    /* quale kernel del PS: SIMD16 se c'è, poi SIMD8, poi SIMD32; se quello scelto non si decodifica (per esempio
     * niente EOT: puntatore non usato) si prova il successivo */
    uint32_t ps6 = st->ps[6], ps7 = st->ps[7];
    bool en8 = ps6 & 1, en16 = ps6 & 2, en32 = ps6 & 4;
    int cw[3], ck[3], nc = 0;
    if (en16) {
        cw[nc] = 16;
        ck[nc++] = en8 ? 2 : 0;
    }
    if (en8) {
        cw[nc] = 8;
        ck[nc++] = 0;
    }
    if (en32) {
        cw[nc] = 32;
        ck[nc++] = 1;
    }
    if (!nc) {
        EU_FALL("PS senza larghezza");
    }
    uint64_t vksp = ((uint64_t)st->vs[2] << 32 | st->vs[1]) & ~0x3Full;
    EuProg *vp = vs_on ? eu_prog(s, c, e, st->sba_instruction + vksp, vk, 0) : NULL;
    EuProg *fp = NULL;
    int width = 16;
    for (int i = 0; i < nc; i++) {
        int kidx = ck[i];
        uint64_t ksp = kidx == 0 ? ((uint64_t)st->ps[2] << 32 | st->ps[1])
                     : kidx == 1 ? ((uint64_t)st->ps[9] << 32 | st->ps[8]) : ((uint64_t)st->ps[11] << 32 | st->ps[10]);
        ksp &= ~0x3Full;
        D3Kernel *fk = kidx == 0 ? pk : d3_kernel(s, c, st->sba_instruction + ksp, 1);
        if (!fk) {
            continue;
        }
        EuProg *q = eu_prog(s, c, e, st->sba_instruction + ksp, fk, 1);
        if (!fp || (fp->bad && !q->bad)) {
            fp = q;
            width = cw[i];
            ps->grf = kidx == 0 ? (ps7 >> 16) & 0x7F : kidx == 1 ? (ps7 >> 8) & 0x7F : ps7 & 0x7F;
        }
        if (!fp->bad) {
            break;
        }
    }
    if (!fp) {
        EU_FALL("PS illeggibile");
    }
    if (vp) {
        vp->draws++;
    } else {
        e->vs_off++;
    }
    fp->draws++;
    if (vp && vp->bad) {
        EU_FALL("VS: %s", vp->why);
    }
    if (fp->bad) {
        EU_FALL("PS: %s", fp->why);
    }
    if ((ps6 >> 3) & 3) {
        EU_FALL("PS con posizione spostata");
    }
    uint32_t count = cmd[2], start = cmd[3], ninst = MAX(cmd[4], 1u), sinst = cmd[5];
    int32_t basev = (int32_t)cmd[6];
    bool random = cmd[1] & (1u << 8);
    if (count > EU_MAXVERT) {
        EU_FALL("troppi vertici");
    }
    if (!count) {
        ok = true;
        goto end;
    }
    ninst = MIN(ninst, 64u);
    /* il PS: carico fisso */
    ps->p = fp;
    ps->hash0 = pk->hash;                                       /* l'hash che usa l'attribuzione (primo kernel) */
    ps->width = width;
    ps->halves = width == 32 ? 2 : 1;
    ps->bary = (st->wm[1] >> 11) & 0x3F;
    uint32_t pse = st->ps_extra[1];
    ps->srcz = (pse >> 24) & 1;
    ps->srcw = (pse >> 23) & 1;
    ps->cover = (pse & 3) != 0;
    ps->posoff = false;
    ps->attr_en = (pse >> 8) & 1;
    uint32_t sbe1 = st->sbe[1];
    ps->nattr = MIN((int)((sbe1 >> 22) & 0x3F), 32);
    int sbe_ro = (sbe1 >> 5) & 0x3F;
    if (!((sbe1 >> 28) & 1)) {                                  /* senza «Force»: l'offset viene da 3DSTATE_VS */
        sbe_ro = (st->vs[8] >> 21) & 0x3F;
    }
    bool swz_en = (sbe1 >> 21) & 1;
    for (int k = 0; k < ps->nattr; k++) {
        uint32_t acf = (dw->es->sbe_acf[k / 16] >> (2 * (k % 16))) & 3;
        e->acf_seen[acf]++;
    }
    dw->bt = st->bt_ps;
    dw->samp = st->samp_ps;
    ps->nconst = (ps6 >> 11) & 1 ? eu_push(dw, st->const_ps, ps->consts, MAX(0, 128 - ps->grf)) : 0;
    /* taglio: render target, drawing rectangle, scissor */
    ps->x0 = 0;
    ps->y0 = 0;
    ps->x1 = (int)rt->w;
    ps->y1 = (int)rt->h;
    if (st->drect[0] || st->drect[1]) {
        ps->x0 = MAX(ps->x0, (int)(st->drect[0] & 0xFFFF));
        ps->y0 = MAX(ps->y0, (int)(st->drect[0] >> 16));
        ps->x1 = MIN(ps->x1, (int)(st->drect[1] & 0xFFFF) + 1);
        ps->y1 = MIN(ps->y1, (int)(st->drect[1] >> 16) + 1);
    }
    if (st->raster[1] & 2) {                                    /* il puntatore 0 è valido (inizio dello stato dinamico) */
        uint32_t sc[2];
        if (d3_rd(s, c, st->sba_dynamic + st->scissor_ptr, sc, 8)) {
            ps->x0 = MAX(ps->x0, (int)(le32_to_cpu(sc[0]) & 0xFFFF));
            ps->y0 = MAX(ps->y0, (int)(le32_to_cpu(sc[0]) >> 16));
            ps->x1 = MIN(ps->x1, (int)(le32_to_cpu(sc[1]) & 0xFFFF) + 1);
            ps->y1 = MIN(ps->y1, (int)(le32_to_cpu(sc[1]) >> 16) + 1);
        }
    }
    {
        uint32_t cc[6];
        if (d3_rd(s, c, st->sba_dynamic + st->cc_ptr, cc, sizeof(cc))) {
            for (int k = 0; k < 4; k++) {
                uint32_t v = le32_to_cpu(cc[2 + k]);
                memcpy(&dw->blendk[k], &v, 4);
            }
        }
    }
    /* viewport (SF_CLIP_VIEWPORT 0; il puntatore 0 è valido); se è vuota, quella del render target */
    float vpm[6] = { 0 };
    bool vpon = true;
    {
        uint32_t m[6];
        if (d3_rd(s, c, st->sba_dynamic + st->sfclip_ptr, m, sizeof(m))) {
            for (int k = 0; k < 6; k++) {
                uint32_t x = le32_to_cpu(m[k]);
                memcpy(&vpm[k], &x, 4);
            }
        }
        if (vpm[0] == 0 || vpm[1] == 0 || !isfinite(vpm[0]) || !isfinite(vpm[1])) {
            vpm[0] = rt->w / 2.0f;
            vpm[1] = -(rt->h / 2.0f);
            vpm[2] = 1;
            vpm[3] = rt->w / 2.0f;
            vpm[4] = rt->h / 2.0f;
            vpm[5] = 0;
        }
    }
    if (dw->es->sf[0] && !(dw->es->sf[1] & 2)) {
        vpon = false;
    }
    bool nodiv = dw->es->clip[0] && ((dw->es->clip[2] >> 9) & 1);
    int ox = (int16_t)(st->drect[2] & 0xFFFF), oy = (int16_t)(st->drect[2] >> 16);
    attr = g_malloc0(sizeof(*attr) * count);
    vue = g_malloc0(sizeof(*vue) * count);
    psin = g_malloc0(sizeof(*psin) * count);
    vx = g_new0(EuVtx, count);
    memset(e->thr->r, 0, EU_R_SIZE);
    bool stop = false;
    for (uint32_t in = 0; in < ninst && !stop; in++) {
        for (uint32_t v = 0; v < count; v++) {
            uint32_t idx = start + v;
            if (random) {
                uint32_t isz = st->ib_fmt == 0 ? 1 : st->ib_fmt == 1 ? 2 : 4, iv = 0;
                d3_rd(s, c, st->ib_addr + (uint64_t)(start + v) * isz, &iv, isz);
                idx = le32_to_cpu(iv) & (isz == 1 ? 0xFF : isz == 2 ? 0xFFFF : 0xFFFFFFFF);
                idx += basev;
            }
            const char *vw = eu_vfetch(dw, idx, in, sinst, attr[v]);
            if (vw) {
                if (!any) {
                    EU_FALL("%s", vw);
                }
                stop = true;
                break;
            }
        }
        if (stop) {
            break;
        }
        int64_t tv = get_clock();
        memset(vue, 0, sizeof(*vue) * count);
        dw->vue = vue;
        dw->nvue = (int)count;
        for (uint32_t b = 0; b < count && !vp; b++) {
            for (int a = 0; a < EU_MAXATTR && a < EU_VUE; a++) {
                memcpy(vue[b][a], attr[b][a], 16);
            }
        }
        dw->vs_trace = 0;
        if (vp && in == 0 && s->eu_trace) {                     /* F21: i primi 2 disegni di un PS seguito: anche il VS */
            eu_trace_want(s, e, 0);
            for (int i = 0; i < e->ntrace; i++) {
                if (e->trace_hash[i] == pk->hash && e->trace_draws[i] < 2) {
                    dw->vs_trace = pk->hash;
                }
            }
        }
        for (uint32_t b = 0; b < count && vp; b += 8) {
            if (eu_vs(dw, vp, (int)b, (int)MIN(8u, count - b), attr) < 0) {
                vp->fails++;
                if (!any) {
                    EU_FALL("VS: %s", e->thr->err ? e->thr->err : "?");
                }
                stop = true;
                break;
            }
        }
        dw->vue = NULL;
        e->ns_vs += get_clock() - tv;
        if (stop) {
            break;
        }
        /* posizioni e ingressi del PS (SBE) */
        for (uint32_t v = 0; v < count; v++) {
            float p[4];
            memcpy(p, vue[v][1], 16);
            float w = p[3];
            if (!nodiv) {
                if (!(w > 1e-20f)) {
                    vx[v].w = -1;
                    continue;
                }
                p[0] /= w;
                p[1] /= w;
                p[2] /= w;
            } else {
                w = 1;
            }
            if (vpon) {
                vx[v].x = vpm[0] * p[0] + vpm[3];
                vx[v].y = vpm[1] * p[1] + vpm[4];
                vx[v].z = vpm[2] * p[2] + vpm[5];
            } else {
                vx[v].x = p[0];
                vx[v].y = p[1];
                vx[v].z = p[2];
            }
            vx[v].x += ox;
            vx[v].y += oy;
            vx[v].w = w;
            for (int k = 0; k < ps->nattr; k++) {
                uint32_t sw = swz_en && k < 16 ? dw->es->sbe_swiz[k] : 0;
                int src = 2 * sbe_ro + (swz_en && k < 16 ? (int)(sw & 0x1F) : k);
                for (int cc = 0; cc < 4; cc++) {
                    psin[v][k][cc] = src < EU_VUE ? vue[v][src][cc] : 0;
                }
                if (swz_en && k < 16 && ((sw >> 12) & 0xF)) {
                    static const uint32_t cs[4][4] = { { 0, 0, 0, 0 }, { 0, 0, 0, 0x3F800000 },
                                                       { 0x3F800000, 0x3F800000, 0x3F800000, 0x3F800000 },
                                                       { 0, 0, 0, 0 } };
                    for (int cc = 0; cc < 4; cc++) {
                        if ((sw >> (12 + cc)) & 1) {
                            psin[v][k][cc] = cs[(sw >> 9) & 3][cc];
                        }
                    }
                }
            }
            vx[v].vue = &psin[v][0][0];
        }
        /* primitive */
        int64_t tp = get_clock();
        any = true;
        dw->stage = 1;
        dw->bt = st->bt_ps;
        dw->samp = st->samp_ps;
        memset(dw->tex, 0, sizeof(dw->tex));
        uint32_t ntri = topo == 4 || topo == 0x0F ? count / 3 : topo == 7 ? (count / 4) * 2 : count >= 3 ? count - 2 : 0;
        for (uint32_t i = 0; i < ntri && !stop; i++) {
            uint32_t a, b, cidx;
            bool rect = topo == 0x0F;
            switch (topo) {
            case 5:
                a = (i & 1) ? i + 1 : i;
                b = (i & 1) ? i : i + 1;
                cidx = i + 2;
                break;
            case 6: case 0x0E:
                a = 0;
                b = i + 1;
                cidx = i + 2;
                break;
            case 7:
                a = (i / 2) * 4;
                b = a + 1 + (i & 1);
                cidx = a + 2 + (i & 1);
                break;
            default:
                a = 3 * i;
                b = a + 1;
                cidx = a + 2;
            }
            if (vx[a].w < 0 || vx[b].w < 0 || vx[cidx].w < 0) {
                e->culled++;
                continue;
            }
            e->prims++;
            eu_tri(dw, ps, &vx[a], &vx[b], &vx[cidx], rect, &stop, t0);
        }
        e->ns_ps += get_clock() - tp;
    }
    if (stop) {
        e->budget++;
    }
    ok = true;
end:
#undef EU_FALL
    if (pk && s->eu_trace) {                                    /* F21: un disegno di un PS seguito, in breve */
        eu_trace_want(s, e, 0);                                 /* legge la lista se non è ancora letta */
        for (int i = 0; i < e->ntrace; i++) {
            if (e->trace_hash[i] != pk->hash || e->trace_draws[i] >= 8) {
                continue;
            }
            e->trace_draws[i]++;
            char vb[200] = "";
            for (int v = 0; vx && v < (int)MIN(cmd[2], 4u); v++) {
                size_t l = strlen(vb);
                snprintf(vb + l, sizeof(vb) - l, " (%.1f,%.1f w %.2f)", vx[v].x, vx[v].y, vx[v].w);
            }
            SAY("eu traccia disegno %016" PRIx64 " n.%" PRIu64 ": %s%s%s; vertici %u topologia %#x istanze %u; triangoli "
                "%" PRIu64 " scartati %" PRIu64 "; thread PS %" PRIu64 ", punti scritti %" PRIu64 "; taglio %d,%d-%d,%d; render "
                "target %#" PRIx64 " %#x %ux%u; RT bti 0..3:%s%s%s%s; vertici:%s", pk->hash, d->prims,
                ok ? "shader veri" : "disegno-3d (", ok ? "" : (why ? why : "?"), ok ? "" : ")", cmd[2],
                st->topo ? st->topo : cmd[1] & 0x3F, cmd[4], e->prims - f21_prims, e->culled - f21_culled,
                e->ps_thr - f21_thr, dw->pixels, ps->x0, ps->y0, ps->x1, ps->y1, rt ? rt->base : 0, rt ? rt->fmt : 0,
                rt ? rt->w : 0, rt ? rt->h : 0, dw->rt[0].ok ? " ok" : dw->rt[0].tried ? " no" : " -",
                dw->rt[1].ok ? " ok" : dw->rt[1].tried ? " no" : " -", dw->rt[2].ok ? " ok" : dw->rt[2].tried ? " no" : " -",
                dw->rt[3].ok ? " ok" : dw->rt[3].tried ? " no" : " -", vb);
        }
    }
    g_free(attr);
    g_free(vue);
    g_free(psin);
    g_free(vx);
    if (dw->sup_i >= 0) {                                       /* eu-superficie (F20): chi scrive e che cosa */
        typeof(e->supe[0]) *se = &e->supe[dw->sup_i];
        if (ok) {
            se->d_eu++;
        } else {
            se->d_d3++;
        }
        se->px += dw->sup_px;
        se->px_nz += dw->sup_nz;
        se->last_ps = pk ? pk->hash : 0;
        if (e->sup_said < 100) {
            e->sup_said++;
            const uint32_t *f0 = (const uint32_t *)dw->sup_first, *fz = (const uint32_t *)dw->sup_lastnz;
            SAY("eu traccia superficie %#" PRIx64 " (formato %#x %ux%u tiling %u): disegno n.%" PRIu64 " %s, PS %016" PRIx64
                " (%u byte, campionature %d), punti scritti %" PRIu64 ", non zero %" PRIu64 ", primo %08x %08x, ultimo non "
                "zero %08x %08x, blend %08x%s%s", rt->base, rt->fmt, rt->w, rt->h, rt->tile, d->prims,
                ok ? "shader veri" : "alla strada di disegno-3d", pk ? pk->hash : 0, pk ? pk->size : 0,
                pk ? pk->nsample : 0, dw->sup_px, dw->sup_nz, f0[0], f0[1], fz[0], fz[1], dw->rt[0].ok ? dw->rt[0].e0 : 0,
                ok ? "" : "; motivo: ", ok ? "" : (why ? why : "?"));
        }
    }
    if (ok) {
        e->done++;
        e->lod_draws += dw->lod_any;
        e->pixels += dw->pixels;
        d->pixels += dw->pixels;
    } else {
        e->fallback++;
        eu_why(e, "%s", why ? why : "?");
        if (e->said_draws < 12) {
            e->said_draws++;
            SAY("d3d eu: disegno n.%" PRIu64 " alla strada di disegno-3d: %s", d->prims, why ? why : "?");
        }
    }
    e->ns += get_clock() - t0;
    return ok;
}

/* le voci più grandi di una tabella testo -> contatore */
static void eu_top(GHashTable *h, GString *g, int nmax)
{
    GHashTableIter it;
    gpointer k, v;
    const char *wk[24] = { 0 };
    uint64_t wn[24] = { 0 };
    nmax = MIN(nmax, 24);
    g_hash_table_iter_init(&it, h);
    while (g_hash_table_iter_next(&it, &k, &v)) {
        uint64_t n = *(uint64_t *)v;
        for (int i = 0; i < nmax; i++) {
            if (!wk[i] || n > wn[i]) {
                memmove(&wk[i + 1], &wk[i], (nmax - 1 - i) * sizeof(wk[0]));
                memmove(&wn[i + 1], &wn[i], (nmax - 1 - i) * sizeof(wn[0]));
                wk[i] = k;
                wn[i] = n;
                break;
            }
        }
    }
    for (int i = 0; i < nmax && wk[i]; i++) {
        g_string_append_printf(g, " %s=%" PRIu64 ";", wk[i], wn[i]);
    }
}

/* riepilogo ogni 60 s (con quello di disegno-3d) */
static void eu_report(HmlIgd *s, uint32_t secs)
{
    Eu *e = s->eu_st;
    if (!e || e->draws == e->last_said) {
        return;
    }
    e->last_said = e->draws;
    SAY("d3d eu %us: F25: thread con il modo dei float alternativo (DW3 bit 16): VS %" PRIu64 " di %" PRIu64 ", PS %" PRIu64
        " di %" PRIu64 "; eu-alt=%s", secs, e->alt_vs, e->vs_thr, e->alt_ps, e->ps_thr, s->eu_alt ? "on" : "off");
    SAY("d3d eu %us: 3DPRIMITIVE %" PRIu64 ": eseguiti con gli shader %" PRIu64 ", alla strada di disegno-3d %" PRIu64
        "; thread VS %" PRIu64 " PS %" PRIu64 " (PS interrotti %" PRIu64 "), triangoli %" PRIu64 " (scartati %" PRIu64
        "), disegni fermati per tempo %" PRIu64 "; punti scritti %" PRIu64 ", scritture RT %" PRIu64 ", letture RT %"
        PRIu64 ", campionature %" PRIu64 ", istruzioni %" PRIu64 ", disegni senza VS %" PRIu64 "; tempo %" PRIu64
        " ms (VS %" PRIu64 ", PS %" PRIu64 ")", secs, e->draws, e->done, e->fallback, e->vs_thr, e->ps_thr, e->aborted,
        e->prims, e->culled, e->budget, e->pixels, e->rt_writes, e->rt_reads, e->samples, e->thr->steps, e->vs_off,
        e->ns / 1000000, e->ns_vs / 1000000, e->ns_ps / 1000000);
    GString *g = g_string_new(NULL);
    eu_top(e->why, g, 16);
    SAY("d3d eu %us: kernel VS %u (non eseguibili %u), PS %u (non eseguibili %u); motivi dei ritorni (disegni):%s", secs,
        e->nprog_vs, e->bad_vs, e->nprog_ps, e->bad_ps, g->len ? g->str : " nessuno");
    g_string_truncate(g, 0);
    eu_top(e->miss, g, 20);
    SAY("d3d eu %us: inventario, che cosa manca (numero di kernel):%s", secs, g->len ? g->str : " niente");
    g_string_truncate(g, 0);
    uint32_t done[128] = { 0 };
    for (int n = 0; n < 16; n++) {
        int best = -1;
        for (int i = 0; i < 128; i++) {
            if (e->opstat[i] && !done[i] && (best < 0 || e->opstat[i] > e->opstat[best])) {
                best = i;
            }
        }
        if (best < 0) {
            break;
        }
        done[best] = 1;
        g_string_append_printf(g, " %s=%u", eu_opname(best), e->opstat[best]);
    }
    g_string_append(g, "; di cui per la strada lenta:");
    memset(done, 0, sizeof(done));
    for (int n = 0; n < 10; n++) {
        int best = -1;
        for (int i = 0; i < 128; i++) {
            if (e->slowop[i] && !done[i] && (best < 0 || e->slowop[i] > e->slowop[best])) {
                best = i;
            }
        }
        if (best < 0) {
            break;
        }
        done[best] = 1;
        g_string_append_printf(g, " %s=%u", eu_opname(best), e->slowop[best]);
    }
    g_string_append(g, "; messaggi (SFID.tipo):");
    for (int sf = 0; sf < 16; sf++) {
        for (int ty = 0; ty < 32; ty++) {
            if (e->msg[sf][ty]) {
                g_string_append_printf(g, " %d.%d=%u", sf, ty, e->msg[sf][ty]);
            }
        }
    }
    g_string_append_printf(g, "; attributi SBE spenti/xy/xyz/xyzw %u/%u/%u/%u", e->acf_seen[0], e->acf_seen[1],
                           e->acf_seen[2], e->acf_seen[3]);
    for (int w = 0; w < 2; w++) {
        uint32_t *h = w ? e->fmt_tex : e->fmt_rt;
        g_string_append(g, w ? "; formati delle texture:" : "; formati dei render target:");
        uint8_t used[512] = { 0 };
        for (int n = 0; n < 6; n++) {
            int best = -1;
            for (int i = 0; i < 512; i++) {
                if (h[i] && !used[i] && (best < 0 || h[i] > h[best])) {
                    best = i;
                }
            }
            if (best < 0) {
                break;
            }
            used[best] = 1;
            g_string_append_printf(g, " %#x=%u", best, h[best]);
        }
    }
    SAY("d3d eu %us: istruzioni eseguite:%s", secs, g->str);
    /* F18: opzioni nuove, livelli mip, formati letti e canali scambiati (riga corta, si legge intera nel registro) */
    g_string_truncate(g, 0);
    for (int l = 1; l < 16; l++) {
        if (e->lod_hist[l]) {
            g_string_append_printf(g, " %d=%" PRIu64, l, e->lod_hist[l]);
        }
    }
    if (!g->len) {
        g_string_append(g, " nessuna");
    }
    g_string_append(g, ")");
    g_string_append(g, "; formati letti:");
    for (int w = 0; w < 2; w++) {
        uint32_t *h = w ? e->fmt_scs : e->fmt_tex;
        if (w) {
            g_string_append(g, "; con i canali scambiati (SCS):");
        }
        uint8_t used[512] = { 0 };
        int nn = 0;
        for (int n = 0; n < 12; n++) {
            int best = -1;
            for (int i = 0; i < 512; i++) {
                if (h[i] && !used[i] && (best < 0 || h[i] > h[best])) {
                    best = i;
                }
            }
            if (best < 0) {
                break;
            }
            used[best] = 1;
            nn++;
            g_string_append_printf(g, " %#x=%u", best, h[best]);
        }
        if (!nn) {
            g_string_append(g, " nessuno");
        }
    }
    SAY("d3d eu %us: F18: eu-tempo %u, eu-kernel %u, eu-lod %s; texture con più livelli %" PRIu64 ", render target a "
        "un LOD > 0 o in una fetta %" PRIu64 "; campionature a un livello oltre il primo %" PRIu64 " (disegni %" PRIu64
        "; per livello:%s", secs, eu_tempo_pct(s), eu_kmax(s), s->eu_lod ? "on" : "off", e->mip_tex, e->rt_lod,
        e->lod_samples, e->lod_draws, g->str);
    /* F20: eu-maschere, letture dei registri ARF nei kernel decodificati, superfici seguite (eu-superficie) */
    {
        static const char *an[16] = { "null", "a0", "acc", "f", "ce0", "ms", "msd", "sr0", "cr0", "n0", "ip", "tdr",
                                      "tm0", "0xd", "0xe", "0xf" };
        g_string_truncate(g, 0);
        for (int k = 1; k < 16; k++) {
            if (eu_arf_rd[k]) {
                g_string_append_printf(g, " %s=%u", an[k], eu_arf_rd[k]);
            }
        }
        GString *g2 = g_string_new("");
        for (int i = 0; i < e->nsupe; i++) {
            typeof(e->supe[0]) *se = &e->supe[i];
            EuSupHist *hh = e->sup_hist ? g_hash_table_lookup(e->sup_hist, &se->base) : NULL;
            g_string_append_printf(g2, " [%#" PRIx64 " %#x %ux%u: disegni eu %" PRIu64 " d3 %" PRIu64 ", punti %" PRIu64
                                   " (non zero %" PRIu64 "), letture %" PRIu64 " (non zero %" PRIu64 "), blitter %" PRIu64
                                   ", ultimo PS %016" PRIx64 "; storia: fisico %#" PRIx64 ", 3DPRIMITIVE %" PRIu64
                                   ", blitter %" PRIu64 "]", se->base, se->fmt, se->w, se->h, se->d_eu, se->d_d3, se->px,
                                   se->px_nz, se->rd, se->rd_nz, se->blt, se->last_ps, hh ? hh->pa : 0,
                                   hh ? hh->draws : 0, hh ? hh->blt : 0);
        }
        SAY("d3d eu %us: F20: eu-maschere %s; letture di registri ARF nei kernel:%s; superfici seguite (%s):%s", secs,
            s->eu_masc ? "on" : "off", g->len ? g->str : " nessuna", s->eu_sup ? s->eu_sup : "-",
            g2->len ? g2->str : " nessuna");
        g_string_free(g2, true);
    }
    /* i kernel più usati, con l'esito */
    enum { NK = 16 };
    EuProg *top[NK + 1] = { 0 };
    GHashTableIter it;
    gpointer kk, vv;
    g_hash_table_iter_init(&it, e->progs);
    while (g_hash_table_iter_next(&it, &kk, &vv)) {
        EuProg *q = vv;
        for (int i = 0; i < NK; i++) {
            if (!top[i] || q->draws > top[i]->draws) {
                memmove(&top[i + 1], &top[i], (NK - 1 - i) * sizeof(top[0]));
                top[i] = q;
                break;
            }
        }
    }
    g_string_truncate(g, 0);
    for (int i = 0; i < NK && top[i]; i++) {
        g_string_append_printf(g, " %s %016" PRIx64 " %ub =%" PRIu64 " %s;", top[i]->stage ? "PS" : "VS", top[i]->hash,
                               top[i]->size, top[i]->draws, top[i]->bad ? top[i]->why : "ok");
    }
    SAY("d3d eu %us: kernel più usati:%s", secs, g->str);
    g_string_free(g, true);
}

/* eu-superficie (F20): una copia del blitter verso una superficie seguita (chiamata da hml-igd-inv.h) */
/* eu-superficie: byte non zero in un intervallo di memoria (al massimo 1 MiB) */
static uint64_t eu_sup_nz(HmlIgd *s, GtCtx *c, bool g, uint64_t va, uint64_t len, uint64_t *tot)
{
    uint8_t buf[4096];
    uint64_t nz = 0;
    len = MIN(len, 1u << 20);
    *tot = 0;
    for (uint64_t o = 0; o < len; o += sizeof(buf)) {
        int n = (int)MIN((uint64_t)sizeof(buf), len - o);
        if (!gt_mem(s, c, g, va + o, buf, n, false)) {
            continue;
        }
        *tot += n;
        for (int i = 0; i < n; i++) {
            nz += buf[i] != 0;
        }
    }
    return nz;
}

G_GNUC_UNUSED static void eu_sup_blit(HmlIgd *s, GtCtx *c, bool g, uint64_t base, int w, int h, uint32_t fill,
                                      bool color, const char *why, uint64_t dpitch, int dtile, uint64_t src,
                                      uint64_t spitch, int sy, int sh)
{
    if (!s->eu || !s->eu_sup || !*s->eu_sup) {
        return;
    }
    Eu *e = eu_get(s);
    uint64_t pa = 0;
    gt_xlate(s, c, g, base, &pa);
    EuSupHist *hh = eu_sup_hist(e, base, pa);
    uint64_t prim = s->d3 ? s->d3->prims : 0;
    if (hh) {
        hh->blt++;
        hh->blt_prim = prim;
        if (why) {
            hh->blt_bad++;
            hh->blt_why = why;
        }
    }
    if (!e->sup_bltpa) {
        e->sup_bltpa = g_hash_table_new_full(g_int64_hash, g_int64_equal, g_free, g_free);
    }
    if (pa && !why) {                                           /* pagina fisica -> 3DPRIMITIVE della copia */
        uint64_t *k = g_new(uint64_t, 1), *v = g_new(uint64_t, 1);
        *k = pa & ~0xFFFull;
        *v = prim + 1;
        g_hash_table_replace(e->sup_bltpa, k, v);
    }
    if (e->sup_said_blt < 40) {                                 /* ogni copia: quando, e se porta dati */
        e->sup_said_blt++;
        uint64_t dt = 0, st = 0, dnz, snz = 0;
        uint64_t rows = dtile ? (uint64_t)((h + 31) & ~31) : (uint64_t)h;
        dnz = eu_sup_nz(s, c, g, base, dpitch * rows, &dt);
        if (src && !color) {
            snz = eu_sup_nz(s, c, g, src + (uint64_t)sy * spitch, spitch * (uint64_t)sh, &st);
        }
        SAY("eu traccia superficie copia del blitter al 3DPRIMITIVE n.%" PRIu64 ": dst %#" PRIx64 " (fisico %#" PRIx64
            ") %dx%d passo %" PRIu64 " tiling %d, byte non zero dopo %" PRIu64 "/%" PRIu64 "; %s %#" PRIx64 " passo %"
            PRIu64 ", byte non zero %" PRIu64 "/%" PRIu64 "; %s", prim, base, pa, w, h, dpitch, dtile, dnz, dt,
            color ? "colore" : "sorgente", color ? (uint64_t)fill : src, spitch, snz, st, why ? why : "eseguita");
    }
    int si = eu_sup_find(s, c, e, base, 0, 0, 0, false);
    if (si < 0) {
        return;
    }
    e->supe[si].blt++;
    if (e->sup_said < 100) {
        e->sup_said++;
        SAY("eu traccia superficie %#" PRIx64 ": blitter %dx%d%s%s%08x: %s", base, w, h, color ? " colore " : " copia",
            color ? "" : " ", color ? fill : 0, why ? why : "eseguito");
    }
}
