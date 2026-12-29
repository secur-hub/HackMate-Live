/* Prova della traduzione degli indirizzi della PPGTT di hml-igd.c (hml_pt_walk, opzione ppgtt-64k) fuori da QEMU.
 * Costruisce in una memoria finta una PML4 con una PDE da 64 KiB (bit IPS 11) scritta come la scrive i915 su Gen9
 * (gen8_ppgtt_insert_huge: tutte le 512 voci da 4 KiB; poi come il selftest scrub_64K, che lascia solo le voci 0, 16,
 * 32, ...), una tabella normale da 4 KiB e una pagina da 2 MiB. Atteso: «PROVA PPGTT OK»; esce con 1 se qualcosa non va.
 *   sed -n '/INIZIO-PT/,/FINE-PT/p' ../hml-igd.c > /tmp/q/pt-walk.h
 *   cc -Wall -Wextra -I/tmp/q -o prova-ppgtt prova-ppgtt.c && ./prova-ppgtt */
#include <stdio.h>
#include <stdint.h>
#include <stdbool.h>
#include <string.h>
#include <inttypes.h>

#include "pt-walk.h"

#define MEM (1u << 20)                 /* tabelle in 1 MiB di memoria finta; le pagine dati sono solo indirizzi */
static uint64_t mem[MEM / 8];
static int errors;

static uint64_t rd(void *o, uint64_t pa)
{
    (void)o;
    return pa < MEM ? mem[pa / 8] : 0;
}

static void wr(uint64_t pa, uint64_t v)
{
    mem[pa / 8] = v;
}

static void check(const char *what, bool pt64, uint64_t va, bool want_ok, uint64_t want_pa)
{
    uint64_t pa = 0, old;
    bool ok = hml_pt_walk(rd, NULL, 3, (const uint64_t[4]){ 0x1000 }, va, pt64, &pa, &old);
    bool good = ok == want_ok && (!ok || pa == want_pa);
    printf("%s %s ppgtt-64k=%s va %#" PRIx64 ": %s %#" PRIx64 " (atteso %s %#" PRIx64 ")\n", good ? "ok " : "NO ",
           what, pt64 ? "on " : "off", va, ok ? "presente" : "assente", pa, want_ok ? "presente" : "assente", want_pa);
    if (!good) {
        errors++;
    }
}

int main(void)
{
    /* PML4 0x1000 -> PDP 0x2000 -> PD 0x3000; PD[0] = tabella da 64 KiB 0x4000, PD[1] = tabella da 4 KiB 0x5000,
     * PD[2] = pagina da 2 MiB a 0x80000000 */
    const uint64_t P = 3;                                 /* presente + scrivibile */
    wr(0x1000, 0x2000 | P);
    wr(0x2000, 0x3000 | P);
    wr(0x3000, 0x4000 | P | (1u << 11));
    wr(0x3008, 0x5000 | P);
    wr(0x3010, 0x80000000ull | P | 0x80);
    /* 32 pagine da 64 KiB sparse (non contigue): la k-esima a 0x100000000 + k * 0x350000 */
    for (int i = 0; i < 512; i++) {                       /* come i915: tutte le voci da 4 KiB */
        uint64_t base = 0x100000000ull + (uint64_t)(i / 16) * 0x350000;
        wr(0x4000 + 8 * i, (base + (uint64_t)(i % 16) * 0x1000) | P);
    }
    for (int i = 0; i < 512; i++) {                       /* tabella normale: pagina i a 0x200000000 + i * 0x7000 */
        wr(0x5000 + 8 * i, (0x200000000ull + (uint64_t)i * 0x7000) | P);
    }

    /* tutte le voci scritte: la voce 16*k dà la pagina giusta; la voce k (prima) cade dentro la pagina 0 o la k/16 */
    check("64k pagina 0", true, 0x00000 + 0x1234, true, 0x100000000ull + 0x1234);
    check("64k pagina 3", true, 0x30000 + 0xABCD, true, 0x100000000ull + 3 * 0x350000 + 0xABCD);
    check("64k pagina 31", true, 0x1F0000 + 0xFFF8, true, 0x100000000ull + 31 * 0x350000 + 0xFFF8);
    /* prima: voce 3 = 0x100003000, tagliata a 64 KiB = la pagina 0 (due pagine virtuali sulla stessa pagina fisica) */
    check("64k pagina 3 vecchia", false, 0x30000 + 0xABCD, true, 0x100000000ull + 0xABCD);

    /* come il selftest scrub_64K: solo le voci 0, 16, 32, ... restano presenti */
    for (int i = 0; i < 512; i++) {
        if (i % 16) {
            wr(0x4000 + 8 * i, 0);
        }
    }
    check("64k ripulita pagina 0", true, 0x0FFFF, true, 0x10000FFFFull);
    check("64k ripulita pagina 5", true, 0x50000 + 0x40, true, 0x100000000ull + 5 * 0x350000 + 0x40);
    check("64k ripulita pagina 16", true, 0x100000, true, 0x100000000ull + 16 * 0x350000);
    check("64k ripulita pagina 5 vecchia", false, 0x50000 + 0x40, false, 0);
    check("64k ripulita pagina 16 vecchia", false, 0x100000, true, 0x100000000ull + 0x350000);  /* voce 16 = pagina 1 */

    /* tabella da 4 KiB e pagina da 2 MiB: uguali con e senza l'opzione */
    for (int on = 0; on < 2; on++) {
        check("4k pagina 7", on, 0x200000 + 7 * 0x1000 + 0x10, true, 0x200000000ull + 7 * 0x7000 + 0x10);
        check("2m", on, 0x400000 + 0x12345, true, 0x80000000ull + 0x12345);
        check("assente", on, 0x600000, false, 0);
    }
    if (errors) {
        printf("PROVA PPGTT FALLITA: %d errori\n", errors);
        return 1;
    }
    printf("PROVA PPGTT OK\n");
    return 0;
}
