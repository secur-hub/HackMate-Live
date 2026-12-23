/* Prova dei dati del modello kbl di hml-igd (hml-igd-kbl.h): scrive edid.bin e vbt.bin in una cartella e li rilegge
 * da zero, con gli stessi controlli di i915 (intel_bios.c). Atteso: «PROVA DATI KBL OK»; esce con 1 se qualcosa non va.
 *   cc -Wall -Wextra -Werror -o prova-kbl-dati prova-kbl-dati.c && ./prova-kbl-dati CARTELLA */
#include <stdio.h>
#include "../hml-igd-kbl.h"

#define VBT_MAX (8192 - 0x400)          /* lo spazio nella OpRegion */

static int errori;

static void controlla(int ok, const char *cosa)
{
    if (!ok) {
        printf("NO  %s\n", cosa);
        errori++;
    }
}

static unsigned le16(const uint8_t *p) { return p[0] | p[1] << 8; }
static uint32_t le32(const uint8_t *p) { return le16(p) | (uint32_t)le16(p + 2) << 16; }

static unsigned somma(const uint8_t *p, size_t n)
{
    unsigned s = 0;
    while (n--) {
        s += *p++;
    }
    return s & 0xFF;
}

static int scrivi(const char *dir, const char *nome, const uint8_t *p, size_t n)
{
    char path[1024];
    int len = snprintf(path, sizeof(path), "%s/%s", dir, nome);
    if (len < 0 || (size_t)len >= sizeof(path)) {
        return 0;
    }
    FILE *f = fopen(path, "wb");
    if (!f) {
        perror(path);
        return 0;
    }
    int ok = fwrite(p, 1, n, f) == n;
    return (fclose(f) == 0) && ok;
}

/* il DTD letto come drm_mode_detailed e fill_detail_timing_data; i numeri attesi sono scritti qui apposta */
static void prova_dtd(const uint8_t *d, const char *dove)
{
    unsigned clock = le16(d) * 10;
    unsigned ha = d[2] | (d[4] & 0xF0) << 4, hb = d[3] | (d[4] & 0x0F) << 8;
    unsigned va = d[5] | (d[7] & 0xF0) << 4, vb = d[6] | (d[7] & 0x0F) << 8;
    unsigned hso = d[8] | (d[11] & 0xC0) << 2, hsw = d[9] | (d[11] & 0x30) << 4;
    unsigned vso = d[10] >> 4 | (d[11] & 0x0C) << 2, vsw = (d[10] & 0x0F) | (d[11] & 0x03) << 4;
    unsigned mmw = d[12] | (d[14] & 0xF0) << 4, mmh = d[13] | (d[14] & 0x0F) << 8;
    double hz = clock * 1000.0 / ((double)(ha + hb) * (vb + va));
    printf("%s: %ux%u, %u kHz, totale %ux%u, %.3f Hz, %ux%u mm\n", dove, ha, va, clock, ha + hb, va + vb, hz, mmw, mmh);
    controlla(ha == 1920 && va == 1280, "DTD: 1920x1280");
    controlla(clock == 168480 && va + vb == 1350, "DTD: clock 168480 kHz, 1350 righe in tutto");
    controlla(hz > 59.95 && hz < 60.05, "DTD: 60 Hz");
    controlla(hsw && vsw && hso + hsw < hb && vso + vsw < vb, "DTD: sincronismi dentro i tempi morti");
    controlla(mmw == 259 && mmh == 173, "DTD: 259x173 mm");
    controlla(d[17] == 0x18, "DTD: progressivo, sincronismi separati e negativi");
    controlla(clock / 1000.0 * 24 / 8 <= 270.0 * HML_KBL_EDP_LANES, "il modo sta nel collegamento eDP dichiarato");
}

static void prova_edid(const uint8_t *e)
{
    static const uint8_t testa[8] = { 0, 255, 255, 255, 255, 255, 255, 0 };
    controlla(!memcmp(e, testa, 8), "EDID: intestazione");
    controlla(somma(e, 128) == 0, "EDID: somma di controllo");
    controlla(e[18] == 1 && e[19] == 4, "EDID: versione 1.4");
    controlla(e[8] == 0x21 && e[9] == 0xAC, "EDID: marca HML");
    controlla((e[20] & 0x80) && (e[20] >> 4 & 7) == 2 && (e[20] & 15) == 5, "EDID: digitale, 8 bit, DisplayPort");
    controlla(e[24] & 2, "EDID: il primo modo è quello nativo");
    controlla(e[126] == 0, "EDID: nessuna estensione");
    prova_dtd(e + 54, "EDID");
    for (int i = 72; i < 126; i += 18) {
        controlla(le16(e + i) == 0, "EDID: un solo detailed timing");
    }
}

/* come find_raw_section di i915 */
static const uint8_t *blocco(const uint8_t *bdb, int id, unsigned *size)
{
    size_t i = le16(bdb + 18), tot = le16(bdb + 20);
    while (i + 3 < tot) {
        unsigned n = le16(bdb + i + 1);
        if (i + 3 + n > tot) {
            return NULL;
        }
        if (bdb[i] == id) {
            *size = n;
            return bdb + i + 3;
        }
        i += 3 + n;
    }
    return NULL;
}

/* come fixup_lfp_data_ptrs + validate_lfp_data_ptrs di i915 */
static void prova_lfp(const uint8_t *bdb, const uint8_t *ptr, const uint8_t *data, unsigned size, const uint8_t *edid)
{
    unsigned base = (unsigned)(data - bdb), fp0 = le16(ptr + 1), passo = le16(ptr + 10) - fp0;
    controlla(ptr[0] == 3, "41: tre tabelle");
    controlla(passo * 16 <= size, "42: 16 righe dentro il blocco");
    controlla(fp0 == base, "41: la prima riga è all'inizio del blocco 42");
    for (unsigned i = 0; i < 16; i++) {
        const uint8_t *p = ptr + 1 + i * 9;
        unsigned fp = le16(p), dvo = le16(p + 3), pnp = le16(p + 6);
        controlla(p[2] >= 32 && p[5] == 18 && p[8] == 10, "41: misure delle tabelle");
        controlla(p[2] + 6u + 18 + 10 == passo, "41: la riga è fp_timing + 6 + DTD + PNP");
        controlla(fp == fp0 + i * passo && dvo == fp + p[2] + 6 && pnp == dvo + 18, "41: puntatori in fila");
        if (fp < base || pnp + 10 > base + size || pnp + 10 != fp + passo) {
            controlla(0, "41: puntatore fuori dal blocco 42");
            return;
        }
        controlla(le16(bdb + dvo - 2) == 0xFFFF, "42: terminatore di fp_timing");
        controlla(le16(bdb + fp) == 1920 && le16(bdb + fp + 2) == 1280, "42: risoluzione in fp_timing");
        controlla(!memcmp(bdb + dvo, edid + 54, 18), "42: DTD uguale a quello dell'EDID");
        controlla(!memcmp(bdb + pnp, edid + 8, 10), "42: marca e prodotto uguali all'EDID");
    }
    unsigned nome = le16(ptr + 145);
    controlla(ptr[147] == 13 && nome >= base && nome + 16 * 13 <= base + size, "41: nomi dei pannelli dentro il blocco");
}

static void prova_vbt(const uint8_t *v, size_t n, const uint8_t *edid)
{
    static const struct { int id; unsigned size; } attesi[] = {
        { 1, 5 }, { 2, 5 + 2 * 39 }, { 12, 19 }, { 27, 748 }, { 40, 26 }, { 41, 148 }, { 42, 1298 }, { 43, 129 },
    };
    const uint8_t *b[8];
    unsigned size;
    controlla(n >= 70 && n <= VBT_MAX && !memcmp(v, "$VBT", 4), "VBT: firma e lunghezza");
    if (errori) {
        return;
    }
    controlla(le16(v + 24) == n, "VBT: lunghezza dichiarata");
    controlla(somma(v, n) == 0, "VBT: somma di controllo");
    controlla(le32(v + 28) == 48 && le16(v + 22) == 48, "VBT: posizione del BDB");
    const uint8_t *bdb = v + 48;
    controlla(!memcmp(bdb, "BIOS_DATA_BLOCK ", 16) && le16(bdb + 18) == 22, "BDB: firma e intestazione");
    controlla(48u + le16(bdb + 20) == n, "BDB: lunghezza");
    if (errori) {
        return;
    }

    /* tutti i blocchi in fila, senza avanzi */
    size_t i = 22, tot = le16(bdb + 20);
    while (i + 3 <= tot) {
        printf("blocco %2u: %4u byte\n", bdb[i], le16(bdb + i + 1));
        i += 3 + le16(bdb + i + 1);
    }
    controlla(i == tot, "BDB: i blocchi finiscono dove finisce il BDB");
    for (int k = 0; k < 8; k++) {
        size = 0;
        b[k] = blocco(bdb, attesi[k].id, &size);
        if (!b[k] || size != attesi[k].size) {
            printf("NO  blocco %d: assente o di %u byte invece di %u\n", attesi[k].id, size, attesi[k].size);
            errori++;
        }
    }
    if (errori) {
        return;
    }

    /* 2: le uscite. Versione 216-255 = figli da 39 byte */
    unsigned versione = le16(bdb + 16), edp = 0, dp = 0;
    controlla(versione >= 216 && versione < 224 && b[1][4] == 39, "2: figli da 39 byte per la versione del BDB");
    for (unsigned o = 5; o + 39 <= attesi[1].size; o += 39) {
        const uint8_t *c = b[1] + o;
        unsigned tipo = le16(c + 2);
        printf("uscita: handle %04x, tipo %04x, porta %u, DDC %u, AUX %02x\n", le16(c), tipo, c[16], c[19], c[25]);
        if ((tipo & 0x1004) == 0x1004) {                  /* interno + DisplayPort = eDP per i915 */
            edp++;
            controlla(c[16] == 10 && c[25] == 0x40, "2: eDP sull'uscita A con AUX A");
            controlla(le16(c) == 0x0008, "2: eDP con handle LFP1");
        } else if (tipo & 0x0004) {
            dp++;
            controlla(c[16] == 8 && c[25] == 0x20 && c[19] == 4, "2: DisplayPort sull'uscita C, AUX C, DDC 4");
        }
        controlla(!(tipo & 0x0010), "2: nessuna uscita HDMI/DVI");
    }
    controlla(edp == 1 && dp == 1, "2: un pannello eDP e una DisplayPort");

    controlla((le16(b[2] + 7) >> 11 & 3) == 3, "12: lvds_config = eDP");
    controlla(!(le16(b[2] + 17) & (1 << 5 | 1 << 9)), "12: DRRS e PSR spenti");

    unsigned tipo = b[4][0];
    controlla(tipo < 16, "40: numero del pannello");
    if (tipo >= 16) {
        return;
    }
    const uint8_t *t = b[3] + tipo * 10, *link = b[3] + 164 + tipo * 2;
    printf("pannello %u: tempi %u/%u/%u/%u/%u (x100 us), collegamento %02x%02x\n", tipo, le16(t), le16(t + 2),
           le16(t + 4), le16(t + 6), le16(t + 8), link[0], link[1]);
    /* i limiti sono quelli delle specifiche eDP usati da pps_init_delays_spec */
    controlla(le16(t) && le16(t) <= 2100 && le16(t + 2) && le16(t + 2) <= 500 && le16(t + 4) && le16(t + 6) &&
              le16(t + 6) <= 5000 && le16(t + 8) && le16(t + 8) <= 5100, "27: tempi di accensione");
    controlla((le32(b[3] + 160) >> tipo * 2 & 3) == 1, "27: 24 bit per punto");
    controlla((link[0] & 15) == 1 && (link[0] >> 4) + 1 == HML_KBL_EDP_LANES, "27: HBR, corsie");

    prova_lfp(bdb, b[5], b[6], attesi[6].size, edid);
    prova_dtd(bdb + le16(b[5] + 1 + tipo * 9 + 3), "VBT ");

    const uint8_t *r = b[7] + 1 + tipo * 6;
    printf("retroilluminazione: %u Hz, minimo %u\n", le16(r + 1), r[3]);
    controlla(b[7][0] == 6 && (r[0] & 3) == 2 && !(r[0] & 4), "43: PWM attiva alta");
    controlla(le16(r + 1) >= 100 && r[3] <= 64, "43: frequenza e minimo");
    controlla(b[7][113 + tipo] == 2, "43: regolatore dello schermo");
}

int main(int argc, char **argv)
{
    static uint8_t edid[128], vbt[VBT_MAX];
    if (argc != 2) {
        fprintf(stderr, "uso: %s CARTELLA\n", argv[0]);
        return 1;
    }
    size_t ne = hml_kbl_edid(edid), nv = hml_kbl_vbt(vbt, sizeof(vbt));
    printf("EDID %u byte, VBT %u byte (posto: %u)\n", (unsigned)ne, (unsigned)nv, (unsigned)VBT_MAX);
    controlla(ne == 128, "EDID: 128 byte");
    prova_edid(edid);
    prova_vbt(vbt, nv, edid);
    static uint8_t corta[VBT_MAX];
    controlla(nv && hml_kbl_vbt(corta, nv - 1) == 0 && corta[0] == 0, "VBT: rifiuta uno spazio troppo piccolo");
    controlla(scrivi(argv[1], "edid.bin", edid, ne), "scrittura di edid.bin");
    controlla(scrivi(argv[1], "vbt.bin", vbt, nv), "scrittura di vbt.bin");
    if (errori) {
        printf("PROVA DATI KBL FALLITA: %d errori\n", errori);
        return 1;
    }
    puts("PROVA DATI KBL OK");
    return 0;
}
