/* Prova dei comandi MI con i registri di hml-igd-sw.h (mi-esegui=on) e della lettura di storia-scritture, fuori da
 * QEMU. Registri e memoria finti; i comandi sono scritti con le codifiche di Gen9 (PRM vol. 2a, MI_MATH e «MI ALU»):
 * MI_LOAD_REGISTER_IMM, MI_LOAD_REGISTER_MEM, MI_LOAD_REGISTER_REG, MI_MATH (LOAD, ADD, SUB, AND, OR, XOR, STORE,
 * STOREINV, LOAD0, LOAD1, CF e ZF), MI_STORE_REGISTER_MEM, MI_COPY_MEM_MEM e MI_STORE_DATA_IMM con 8 parole (prima il
 * simulatore ne scriveva al più 2). Atteso: «PROVA MI OK»; esce con 1 se qualcosa non va.
 *   sed -n '/INIZIO-MI/,/FINE-MI/p' ../hml-igd-sw.h > /tmp/q/mi.h
 *   cc -Wall -Wextra -I/tmp/q -o prova-mi prova-mi.c && ./prova-mi */
#include <stdio.h>
#include <stdint.h>
#include <stdbool.h>
#include <stdlib.h>
#include <string.h>
#include <inttypes.h>

#include "mi.h"

#define MEM 65536
static uint32_t mem[2][MEM / 4];       /* 0 = PPGTT, 1 = GGTT (due spazi diversi per vedere il bit 22) */
static uint32_t regs[0x40000 / 4];
static int errors, writes;
static unsigned hows;

static uint32_t rd(void *o, uint32_t r) { (void)o; return regs[(r & 0x3FFFF) / 4]; }
static void wr(void *o, uint32_t r, uint32_t v, int how) { (void)o; regs[(r & 0x3FFFF) / 4] = v; hows |= how; }
static bool mrd(void *o, bool g, uint64_t a, uint32_t *v)
{
    (void)o;
    if (a + 4 > MEM) {
        return false;
    }
    *v = mem[g][a / 4];
    return true;
}
static bool mwr(void *o, bool g, uint64_t a, uint32_t v)
{
    (void)o;
    if (a + 4 > MEM) {
        return false;
    }
    mem[g][a / 4] = v;
    writes++;
    return true;
}

static void check(const char *what, uint64_t got, uint64_t want)
{
    printf("%s %s: %#" PRIx64 " (atteso %#" PRIx64 ")\n", got == want ? "ok " : "NO ", what, got, want);
    errors += got != want;
}

#define MI(op, len) (((uint32_t)(op) << 23) | ((len) - 2))
#define ALU(o, a, b) (((uint32_t)(o) << 20) | ((uint32_t)(a) << 10) | (uint32_t)(b))
#define GPR(n) (0x2600 + 8 * (n))

static void run(const HmlMi *m, const uint32_t *d, uint32_t len)
{
    hml_mi_exec(m, d, len);
}

int main(void)
{
    HmlMi m = { NULL, 0x2000, rd, wr, mrd, mwr };
    regs[0x2358 / 4] = 0x12345678;                                     /* un registro qualsiasi (timestamp) */
    mem[0][0x100 / 4] = 7;
    mem[1][0x200 / 4] = 0xCAFE;

    /* LRI: R0 = 5 (64 bit), R1 = 0; LRM: R1 basso = mem[0x100] = 7; LRR: R2 basso = registro 0x2358 */
    uint32_t lri[] = { MI(0x22, 5), GPR(0), 5, GPR(0) + 4, 0 };
    run(&m, lri, 5);
    uint32_t lrm[] = { MI(0x29, 4), GPR(1), 0x100, 0 };
    run(&m, lrm, 4);
    uint32_t lrr[] = { MI(0x2A, 3), 0x2358, GPR(2) };
    run(&m, lrr, 3);
    check("MI_LOAD_REGISTER_IMM R0", regs[GPR(0) / 4], 5);
    check("MI_LOAD_REGISTER_MEM R1", regs[GPR(1) / 4], 7);
    check("MI_LOAD_REGISTER_REG R2", regs[GPR(2) / 4], 0x12345678);

    /* MI_MATH: R3 = R0 + R1 = 12; R4 = R0 - R1 (prestito: CF) -> R5 = CF = ~0; R6 = ~(R0 ^ R1); R7 = R0 & R1;
     * R8 = R0 | R1; R9 = 1 (LOAD1 + LOAD0 + ADD); R10 = ZF di 0 + 0 */
    uint32_t math[] = {
        MI(0x1A, 1 + 31),
        ALU(0x080, 0x20, 0), ALU(0x080, 0x21, 1), ALU(0x100, 0, 0), ALU(0x180, 3, 0x31),
        ALU(0x080, 0x20, 0), ALU(0x080, 0x21, 1), ALU(0x101, 0, 0), ALU(0x180, 4, 0x31), ALU(0x180, 5, 0x33),
        ALU(0x080, 0x20, 0), ALU(0x080, 0x21, 1), ALU(0x104, 0, 0), ALU(0x580, 6, 0x31),
        ALU(0x080, 0x20, 0), ALU(0x080, 0x21, 1), ALU(0x102, 0, 0), ALU(0x180, 7, 0x31),
        ALU(0x080, 0x20, 0), ALU(0x080, 0x21, 1), ALU(0x103, 0, 0), ALU(0x180, 8, 0x31),
        ALU(0x481, 0x20, 0), ALU(0x081, 0x21, 0), ALU(0x100, 0, 0), ALU(0x180, 9, 0x31),
        ALU(0x081, 0x20, 0), ALU(0x081, 0x21, 0), ALU(0x100, 0, 0), ALU(0x180, 10, 0x32),
        ALU(0x000, 0, 0), ALU(0x000, 0, 0),
    };
    run(&m, math, sizeof(math) / 4);
    uint64_t r[11];
    for (int k = 3; k <= 10; k++) {
        r[k] = regs[GPR(k) / 4] | (uint64_t)regs[GPR(k) / 4 + 1] << 32;
    }
    check("MI_MATH ADD", r[3], 12);
    check("MI_MATH SUB (con prestito)", r[4], (uint64_t)5 - 7);
    check("MI_MATH CF dopo SUB", r[5], ~0ull);
    check("MI_MATH XOR + STOREINV", r[6], ~(uint64_t)(5 ^ 7));
    check("MI_MATH AND", r[7], 5 & 7);
    check("MI_MATH OR", r[8], 5 | 7);
    check("MI_MATH LOAD1 + LOAD0", r[9], 1);
    check("MI_MATH ZF", r[10], ~0ull);

    /* SRM: R3 in PPGTT 0x300; SRM con il bit 22 nella GGTT 0x304 */
    uint32_t srm[] = { MI(0x24, 4), GPR(3), 0x300, 0 };
    run(&m, srm, 4);
    uint32_t srmg[] = { MI(0x24, 4) | (1u << 22), GPR(3), 0x304, 0 };
    run(&m, srmg, 4);
    check("MI_STORE_REGISTER_MEM (PPGTT)", mem[0][0x300 / 4], 12);
    check("MI_STORE_REGISTER_MEM (GGTT)", mem[1][0x304 / 4], 12);

    /* COPY_MEM_MEM: sorgente GGTT 0x200 (bit 22) -> destinazione PPGTT 0x400 (bit 21 spento) */
    uint32_t cmm[] = { MI(0x2E, 5) | (1u << 22), 0x400, 0, 0x200, 0 };
    run(&m, cmm, 5);
    check("MI_COPY_MEM_MEM (GGTT -> PPGTT)", mem[0][0x400 / 4], 0xCAFE);

    /* SDI con 8 parole a 0x820: le costanti di un buffer di 3DSTATE_CONSTANT_VS (32 byte da +0x20) */
    uint32_t sdi[11] = { MI(0x20, 11), 0x820, 0 };
    for (int k = 0; k < 8; k++) {
        sdi[3 + k] = 0x3F800000u + k;
    }
    writes = 0;
    int nw = hml_mi_exec(&m, sdi, 11);
    check("MI_STORE_DATA_IMM: parole scritte", (uint64_t)nw, 8);
    check("MI_STORE_DATA_IMM: ultima parola (+0x3c)", mem[0][0x83C / 4], 0x3F800007);
    check("MI_STORE_DATA_IMM: niente oltre", mem[0][0x840 / 4], 0);
    check("comando non MI di questi: -1", (uint64_t)(int64_t)hml_mi_exec(&m, (const uint32_t[]){ 0x05000000 }, 1),
          (uint64_t)(int64_t)-1);
    check("modi di scrittura dei registri (LRI|LRM|LRR|MATH)", hows, 15);
    check("comandi che mi-esegui sa fare", hml_mi_handles(0x1A) && hml_mi_handles(0x2E) && !hml_mi_handles(0x2F), 1);

    /* storia-scritture: le zone */
    HmlSwSpec sp[12];
    bool av;
    int n = hml_sw_parse("0x40c31900:0x80/vs/f0x1d2551f80:0x100/0x10", sp, 12, &av);
    check("storia-scritture: zone", (uint64_t)n, 3);
    check("storia-scritture: vs", av, 1);
    check("zona 0 indirizzo", sp[0].a, 0x40c31900);
    check("zona 0 lunghezza", sp[0].len, 0x80);
    check("zona 1 fisica", sp[1].fis, 1);
    check("zona 1 tagliata alla pagina", sp[1].len, 0x80);
    check("zona 2 lunghezza predefinita", sp[2].len, 0x80);

    if (errors) {
        printf("PROVA MI: %d ERRORI\n", errors);
        return 1;
    }
    printf("PROVA MI OK\n");
    return 0;
}
