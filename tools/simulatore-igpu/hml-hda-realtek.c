/*
 * hml-hda-realtek: un codec audio analogico Realtek da PC fisso, finto, per provare in macchina virtuale i driver che lo
 * guidano (snd_hda_intel + snd-hda-codec-alc662/alc882 di Linux, AnathemaHDA sotto macOS 27) sulle prese posteriori
 * (verde, rosa, blu e le altre di una scheda a sei prese), sul pannello frontale (cuffie e microfono) e sull'S/PDIF.
 * Spento se non lo si chiede: è un dispositivo a parte, da mettere sul collegamento HDA, di solito all'indirizzo 0, anche
 * insieme al codec HDMI finto (hml-hda-hdmi all'indirizzo 2) sullo stesso controller hml-hda-a170, come su un PC vero.
 *
 *   -device hml-hda-realtek,bus=hda.0,cad=0,audiodev=a0[,modello=alc892][,muto-coef7=on][,prese=14:1b][,uscita=0x14]
 *   -device hml-hda-realtek,bus=hda.0,cad=0,audiodev=a0,modello=alc235[,muto-coef10=on][,prese=21:19][,uscita=0x21]
 *   -device hml-hda-realtek,bus=hda.0,cad=0,audiodev=a0,modello=alc225[,muto-coef10=on][,prese=14:21][,uscita=0x14]
 *   -device hml-hda-realtek,bus=hda.0,cad=0,audiodev=a0,modello=alc233[,muto-coef10=on][,prese=21:19][,uscita=0x21]
 *
 * modello: alc887, alc892 (predefinito), alc897, alc662, alc1150, alc1220. Cambiano l'ID (quello vero), la revisione, il
 * numero di DAC (3 sull'ALC662), le configurazioni dei piedini (valori tipici di schede H110/Z170) e quale coefficiente
 * del nodo 0x20 Linux tocca all'avvio per dare l'EAPD ai piedini (alc_fill_eapd_coef in sound/hda/codecs/realtek):
 * coefficiente 7 bit 5 su ALC892/ALC897, coefficiente 7 bit 1 su ALC1150/ALC1220, coefficiente 4 bit 10 sull'ALC662 della
 * variante 0x30, niente sull'ALC887.
 *
 * Nodi (come i codec veri della famiglia ALC882/ALC662): DAC 0x02-0x05 (0x05 manca sull'ALC662), DAC digitale 0x06
 * (S/PDIF), ADC 0x08 e 0x09 (con i mixer 0x23 e 0x22 davanti), mixer di ingresso 0x0b, mixer di uscita 0x0c-0x0f (DAC e
 * 0x0b), piedini 0x14 (linea verde), 0x15, 0x16, 0x17 (posteriori: nera, arancio, grigia), 0x18 (microfono rosa dietro),
 * 0x19 (microfono davanti), 0x1a (linea blu), 0x1b (cuffie davanti), 0x1c (CD), 0x1d (beep), 0x1e (S/PDIF), 0x1f
 * (ingresso S/PDIF), 0x20 il nodo del produttore con i coefficienti (verbi 0x500/0xD00 indice, 0x400/0xC00 valore;
 * l'indice avanza da solo dopo ogni lettura o scrittura, come sui Realtek veri). I nodi che mancano rispondono come
 * nodi «del produttore», che i driver saltano.
 *
 * Il suono: quello che il driver manda ai DAC arriva all'uscita audio di QEMU (audiodev=) come lo sentirebbe chi ha le
 * casse sulla presa scelta con uscita= (predefinita 0x14, la verde): solo se il piedino ha l'uscita accesa e non è
 * silenziato, la selezione porta a un mixer con l'ingresso del DAC aperto, il DAC ha un flusso che corre, il gruppo della
 * funzione audio è acceso (D0) e, con muto-coef7=on, il bit del coefficiente è stato spento e l'EAPD del piedino acceso.
 * Il volume del DAC è applicato. Altrimenti silenzio e una riga «AUDIO MUTO: motivo»; quando passa, «SUONO: pin 0x14
 * ...». Ogni 5 s di suono una riga con quanto ne è arrivato e il picco. I flussi di registrazione ricevono silenzio.
 *
 * prese: i piedini con qualcosa attaccato (esadecimale senza 0x, separati da due punti o, con qom-set, da virgole;
 * predefinito 14 = casse sulla verde). Sulla riga di -device la virgola separa le opzioni: prese=14:1b (o 14,,1b).
 * Si cambia anche a macchina accesa (qom-set /machine/peripheral/ID prese 14,1b: «infila le cuffie»): il codec manda
 * la risposta non richiesta ai piedini che la vogliono, come quello vero.
 *
 * modello=alc235 (F22): il codec di un NUC8 vero (Realtek ALC235, 0x10ec0235 revisione 0x100002), della famiglia
 * ALC269/ALC255 di Linux (sound/hda/codecs/realtek/alc269.c), con nodi diversi da quelli sopra: DAC 0x02 e 0x03, DAC
 * digitale 0x06, ADC 0x08 <- 0x23 e 0x09 <- 0x22 (mixer con tutti gli ingressi, anche i microfoni digitali), mixer di
 * ingresso 0x0b (0x18, 0x19, 0x1a, 0x1b, 0x1d), mixer di uscita 0x0c (DAC 0x02 e 0x0b) e 0x0d (DAC 0x03 e 0x0b), piedini
 * 0x12 e 0x13 (microfoni digitali, solo ingresso), 0x14 (altoparlante), 0x18, 0x19, 0x1a (solo ingresso: microfoni),
 * 0x1b (ingresso e uscita), 0x1d (beep), 0x1e (S/PDIF), 0x21 (cuffie). Le configurazioni dei piedini sono quelle che
 * macOS legge sul NUC8 vero: 0x12 = 0x90a60120 (microfono digitale interno), 0x19 = 0x00a71030 (microfono della presa
 * combinata), 0x21 = 0x02211010 (cuffie davanti), 0x13 = 0x40000000, 0x1d = 0x40900001, tutto il resto non collegato.
 * Sottosistema del codec 8086:2074 (come il controller del NUC8). Linux all'avvio spegne il bit 9 del coefficiente 0x10
 * (alc_fill_eapd_coef, insieme ad ALC233/255/283): con muto-coef10=on (o muto-coef7=on, è la stessa opzione) il codec
 * parte con quel bit acceso e resta muto finché il driver non lo spegne. Predefiniti: si ascoltano le cuffie (uscita
 * 0x21) e sulla presa combinata c'è una cuffia con microfono (prese=21:19). Non imitati: il modo «headset» della presa
 * combinata (coefficienti 0x45/0x46/0x49 che Linux cambia per riconoscere il tipo di spina), la bassa potenza delle
 * cuffie (coefficiente 0x57), il microfono digitale invertito (Linux lo corregge nel software per il NUC8). L'EAPD dei
 * piedini 0x14, 0x1b e 0x21 parte acceso, come sui codec veri della famiglia.
 *
 * modello=alc225 (F24): il codec del Dell Latitude 5285 (Realtek ALC225, 0x10ec0225, che Dell chiama ALC3253), della stessa
 * famiglia e con gli stessi nodi dell'ALC235 qui sopra. Il codec del PC vero non è ancora stato letto (tools/ricerca-latitude/e4,
 * § 6): le configurazioni dei piedini sono quelle tipiche dei portatili Dell con ALC225 secondo Linux (alc269.c,
 * ALC225_FIXUP_DELL1_MIC_NO_PRESENCE: microfono digitale interno su 0x12 con 0xb7a60130, altoparlanti su 0x14), cioè
 * 0x12 = 0xb7a60130 (microfono digitale interno), 0x14 = 0x90170110 (altoparlanti interni), 0x21 = 0x02211020 (cuffie),
 * 0x13 = 0x40000000, 0x1d = 0x40700001; la presa combinata 0x19 il BIOS non la dichiara (non collegata), come dice Linux,
 * che la aggiunge a mano. Sottosistema del codec 1028:0000 (Dell, modello non letto). Lo stesso coefficiente 0x10 bit 9
 * dell'ALC235 (in alc_fill_eapd_coef l'ALC225 ci arriva passando anche per i coefficienti 0x67 e 0x36, non imitati):
 * muto-coef10=on. Predefiniti: si ascoltano gli altoparlanti (uscita 0x14), prese=14 (niente cuffie infilate).
 *
 * modello=alc233 (F28b, spento se non lo si chiede): un NUC8i7 «BE» con il Realtek ALC233 vero (ID 0x10ec0233; revisione
 * 0x100002 non letta da un codec vero), della stessa famiglia e con gli stessi nodi dell'ALC235. Linux (alc269.c) lo
 * tratta come l'ALC283 (alc283_init) e in alc_fill_eapd_coef lo mette nello stesso caso dell'ALC235: coefficiente 0x10
 * bit 9 a 0, quindi muto-coef10=on come per gli altri. L'unico NUC Intel con 0x10ec0233 che Linux conosce per nome è lo
 * Skull Canyon (NUC6i7KYK: cuffie 0x21 = 0x02211020, uscita dietro 0x1b, S/PDIF 0x1e); il NUC8 «BE» non ha né l'una né
 * l'altro, quindi qui i piedini sono quelli dell'ALC235 del NUC8 (cuffie davanti 0x21, presa combinata 0x19, microfono
 * digitale 0x12), con il sottosistema 8086:2074. Attenzione: Linux chiama «ALC233» anche l'ALC235 (0x10ec0235), quindi
 * un NUC8 che sotto Linux dice «ALC233» può essere il modello alc235. Non imitati: i valori di fabbrica dei coefficienti
 * e il modo «capless» delle cuffie (coefficienti 0x43 e 0x46) di alc283_init, che servono contro i «tic».
 *
 * Non imitati: il PLL (coefficienti 0x0a o 0x04 che Linux azzera anche), i modi «headset» dei portatili, la separazione
 * delle uscite posteriori quando il driver ne cambia il compito (retasking: si guarda solo il controllo del piedino), il
 * microfono (i flussi in ingresso sono silenzio), lo stato di alimentazione dei singoli nodi, l'S/PDIF (si tiene e basta).
 * Licenza: GPL-2.0-or-later, come QEMU (la parte dei flussi segue hw/audio/hda-codec.c).
 */
#include "qemu/osdep.h"
#include <math.h>
#include "qemu/timer.h"
#include "qemu/host-utils.h"
#include "qemu/cutils.h"
#include "qemu/module.h"
#include "qapi/error.h"
#include "qapi/visitor.h"
#include "hw/pci/pci_device.h"
#include "hw/core/qdev-properties.h"
#include "hw/audio/intel-hda.h"
#include "hw/audio/intel-hda-defs.h"
#include "qemu/audio.h"
#include "migration/vmstate.h"

#define TYPE_HML_HDA_REALTEK "hml-hda-realtek"
OBJECT_DECLARE_SIMPLE_TYPE(HmlRealtek, HML_HDA_REALTEK)

#define NNODES 0x24
#define NID_AFG 0x01
#define NID_COEF 0x20
#define NCOEF 0x100
#define MAXCONN 11
#define B_SIZE 16384            /* potenza di due */
#define B_MASK (B_SIZE - 1)
#define TICK SCALE_MS
#define T_VENDOR 0xf

/* verbi Realtek dei coefficienti (nodo 0x20) */
#define VERB_SET_COEF_INDEX 0x500
#define VERB_GET_COEF_INDEX 0xD00
#define VERB_SET_PROC_COEF  0x400
#define VERB_GET_PROC_COEF  0xC00

typedef struct RtPin {
    uint8_t nid;
    uint32_t cfg;
} RtPin;

typedef struct RtModel {
    const char *name, *linux_name;
    uint32_t vid, rev;
    int ndacs;                  /* DAC analogici da 0x02 */
    int coef_idx;               /* coefficiente che Linux tocca per l'EAPD, -1 nessuno */
    uint16_t coef_mask;         /* il bit che Linux spegne */
    uint16_t coef0;             /* coefficiente 0 (variante del chip) */
    uint32_t cfg[12];           /* piedini 0x14..0x1f (famiglia ALC882/ALC662) */
    int fam;                    /* FAM_882 (0) o FAM_269 */
    uint32_t ssid;              /* sottosistema del codec, 0 = 0x1458a182 */
    uint32_t def_out;           /* presa ascoltata di base, 0 = 0x14 */
    const char *def_jacks;      /* prese con la spina di base, NULL = "14" */
    const RtPin *pins;          /* FAM_269: i piedini e le loro configurazioni */
    size_t npins;
} RtModel;

#define FAM_882 0
#define FAM_269 1

#define NC 0x411111f0           /* piedino non collegato */
/* sei prese dietro (verde, nera, arancio, grigia, rosa, blu), cuffie e microfono davanti, S/PDIF ottico: i valori tipici
 * dei BIOS delle schede H110/Z170 con ALC892/ALC1150/ALC1220 */
#define CFG_SEI { 0x01014410, 0x01011412, 0x01016411, 0x01012414, 0x01a19c50, 0x02a19c60, 0x0181345f, 0x02214c20, \
                  NC, 0x4005e601, 0x01451130, NC }
/* tre prese dietro (verde, rosa, blu) e il pannello frontale: le schede economiche con ALC887/ALC662/ALC897 */
#define CFG_TRE { 0x01014010, NC, NC, NC, 0x01a19030, 0x02a19040, 0x0181303f, 0x0221401f, NC, 0x4005e601, NC, NC }

static const RtModel models[] = {
    { "alc892", "Realtek ALC892", 0x10ec0892, 0x00100302, 4, 7, 0x0020, 0x0000, CFG_SEI },
    { "alc897", "Realtek ALC897", 0x10ec0897, 0x00100402, 4, 7, 0x0020, 0x0000, CFG_TRE },
    { "alc887", "Realtek ALC887-VD", 0x10ec0887, 0x00100302, 4, -1, 0, 0x0030, CFG_TRE },
    { "alc662", "Realtek ALC662 rev3", 0x10ec0662, 0x00100300, 3, 4, 0x0400, 0x0030, CFG_TRE },
    { "alc1150", "Realtek ALC1150", 0x10ec0900, 0x00100001, 4, 7, 0x0002, 0x0000, CFG_SEI },
    { "alc1220", "Realtek ALC1220", 0x10ec1220, 0x00100003, 4, 7, 0x0002, 0x0000, CFG_SEI },
};

/* piedini dell'ALC235 del NUC8 (configurazioni lette da macOS sul NUC8 vero) */
static const RtPin pins_alc235[] = {
    { 0x12, 0x90a60120 }, { 0x13, 0x40000000 }, { 0x14, NC }, { 0x18, NC }, { 0x19, 0x00a71030 }, { 0x1a, NC },
    { 0x1b, NC }, { 0x1d, 0x40900001 }, { 0x1e, NC }, { 0x21, 0x02211010 },
};

/* piedini dell'ALC225 del Latitude 5285: valori tipici dei Dell con ALC225 (Linux), non letti dal PC vero */
static const RtPin pins_alc225[] = {
    { 0x12, 0xb7a60130 }, { 0x13, 0x40000000 }, { 0x14, 0x90170110 }, { 0x18, NC }, { 0x19, NC }, { 0x1a, NC },
    { 0x1b, NC }, { 0x1d, 0x40700001 }, { 0x1e, NC }, { 0x21, 0x02211020 },
};

static const RtModel models_269[] = {
    /* NUC8: coefficiente 0x10 bit 9 (alc_fill_eapd_coef), due DAC, piedini nella tabella di build_269() */
    { "alc235", "Realtek ALC235", 0x10ec0235, 0x00100002, 2, 0x10, 0x0200, 0x0000, { 0 }, FAM_269, 0x80862074, 0x21,
      "21:19", pins_alc235, ARRAY_SIZE(pins_alc235) },
    /* Latitude 5285: lo stesso coefficiente e lo stesso bit; si ascoltano gli altoparlanti */
    { "alc225", "Realtek ALC225", 0x10ec0225, 0x00100002, 2, 0x10, 0x0200, 0x0000, { 0 }, FAM_269, 0x10280000, 0x14,
      "14", pins_alc225, ARRAY_SIZE(pins_alc225) },
    /* NUC8 «BE» con l'ALC233 vero (0x10ec0233): stesso coefficiente e stesso bit, piedini dell'ALC235 del NUC8 */
    { "alc233", "Realtek ALC233", 0x10ec0233, 0x00100002, 2, 0x10, 0x0200, 0x0000, { 0 }, FAM_269, 0x80862074, 0x21,
      "21:19", pins_alc235, ARRAY_SIZE(pins_alc235) },
};

typedef struct RtNode {
    uint32_t wcaps, pincap, inamp, outamp, pcm;
    uint8_t conn[MAXCONN];
    int nconn;
    /* stato */
    uint32_t sel, pinctl, eapd, unsol, power, config, sense;
    uint32_t stream, channel, format, dig1, dig2;
    uint8_t amp[2][MAXCONN][2];  /* [0 in, 1 out][indice][0 sinistra, 1 destra]: bit 7 muto, 6:0 guadagno */
} RtNode;

typedef struct RtStream {      /* un flusso del controller (1..15) in una direzione */
    bool on;
    int64_t start, pos;
} RtStream;

struct HmlRealtek {
    HDACodecDevice hda;
    AudioBackend *audio_be;
    char *model_name, *jacks;
    bool muted_coef, muted_coef10, debug;
    uint32_t vendor_id, out_pin;
    const RtModel *m;
    RtNode n[NNODES];
    uint32_t afg_power;
    uint16_t coef[NCOEF];
    uint32_t coef_index;
    bool running_real[2][16];
    RtStream st[2][16];         /* [0 ingresso, 1 uscita] */
    /* uscita verso QEMU */
    SWVoiceOut *voice;
    struct audsettings as;
    bool voice_on;
    int clock;                  /* flusso che dà il tempo all'uscita, 0 nessuno */
    uint8_t buf[B_SIZE];
    int64_t rpos, wpos;
    QEMUTimer *timer;
    uint64_t got, heard, said;
    int peak, peak_heard;
    bool was_audible;
    char why[320];
};

#define SAY(...) do { fprintf(stderr, "hml-hda-realtek %llds: ", \
                         (long long)(qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) / NANOSECONDS_PER_SECOND)); \
                         fprintf(stderr, __VA_ARGS__); fputc('\n', stderr); } while (0)

/* ---- nodi ---------------------------------------------------------------------------------------------------- */

static int wtype(const RtNode *w)
{
    return (w->wcaps >> 20) & 0xf;
}

static bool is_dac(HmlRealtek *s, uint32_t nid)
{
    return nid >= 0x02 && nid < 0x02 + (uint32_t)s->m->ndacs;
}

static void set_conn(RtNode *w, const uint8_t *c, int n)
{
    memcpy(w->conn, c, n);
    w->nconn = n;
    w->wcaps |= AC_WCAP_CONN_LIST;
}

static void build_269(HmlRealtek *s);

static uint32_t ssid(HmlRealtek *s)
{
    return s->m->ssid ? s->m->ssid : 0x1458a182;
}

static void build(HmlRealtek *s)
{
    if (s->m->fam == FAM_269) {
        build_269(s);
        return;
    }
    static const uint8_t mix_in[10] = { 0x18, 0x19, 0x1a, 0x1b, 0x1c, 0x1d, 0x14, 0x15, 0x16, 0x17 };
    static const uint8_t adc_in[11] = { 0x18, 0x19, 0x1a, 0x1b, 0x1c, 0x1d, 0x14, 0x15, 0x16, 0x17, 0x0b };
    uint8_t outmix[4] = { 0x0c, 0x0d, 0x0e, 0x0f };
    int nmix = s->m->ndacs;
    memset(s->n, 0, sizeof(s->n));
    for (int i = 0; i < NNODES; i++) {
        s->n[i].wcaps = T_VENDOR << 20;         /* nodo che non c'è: «del produttore», i driver lo saltano */
    }
    for (int d = 0; d < s->m->ndacs; d++) {     /* DAC: stereo, amplificatore in uscita senza muto, 64 passi */
        RtNode *w = &s->n[0x02 + d];
        w->wcaps = 0x0000041d;
        w->outamp = 0x00034040;
        w->pcm = 0x000e0560;                    /* 16/20/24 bit; 44,1, 48, 96, 192 kHz */
        for (int c = 0; c < 2; c++) {
            w->amp[1][0][c] = 0x40;             /* 0 dB */
        }
    }
    s->n[0x06].wcaps = 0x00000611;              /* DAC digitale (S/PDIF) */
    s->n[0x06].pcm = 0x000e0560;
    for (int a = 0; a < 2; a++) {               /* ADC 0x08 <- 0x23, 0x09 <- 0x22 */
        RtNode *w = &s->n[0x08 + a];
        uint8_t c = a ? 0x22 : 0x23;
        w->wcaps = 0x0010011b;
        w->inamp = 0x80032e10;
        w->pcm = 0x000e0560;
        set_conn(w, &c, 1);
        for (int ch = 0; ch < 2; ch++) {
            w->amp[0][0][ch] = 0x80 | 0x10;
        }
    }
    s->n[0x0b].wcaps = 0x0020010b;              /* mixer di ingresso (il «loopback» verso le uscite) */
    s->n[0x0b].inamp = 0x80051f17;
    set_conn(&s->n[0x0b], mix_in, 10);
    for (int i = 0; i < 10; i++) {
        s->n[0x0b].amp[0][i][0] = s->n[0x0b].amp[0][i][1] = 0x80;
    }
    for (int i = 0; i < nmix; i++) {            /* mixer di uscita: DAC e 0x0b, ingressi solo muto, chiusi all'avvio */
        RtNode *w = &s->n[0x0c + i];
        uint8_t c[2] = { 0x02 + i, 0x0b };
        w->wcaps = 0x0020010b;
        w->inamp = 0x80000000;
        set_conn(w, c, 2);
        for (int k = 0; k < 2; k++) {
            w->amp[0][k][0] = w->amp[0][k][1] = 0x80;
        }
    }
    for (int i = 0; i < 2; i++) {               /* mixer davanti agli ADC */
        RtNode *w = &s->n[0x22 + i];
        w->wcaps = 0x0020010b;
        w->inamp = 0x80000000;
        set_conn(w, adc_in, 11);
        for (int k = 0; k < 11; k++) {
            w->amp[0][k][0] = w->amp[0][k][1] = 0x80;
        }
    }
    for (uint32_t p = 0x14; p <= 0x1f; p++) {
        RtNode *w = &s->n[p];
        bool out = p <= 0x1b, in = p >= 0x18 && p <= 0x1d;
        if (p == 0x17 && s->m->ndacs < 4) {
            continue;                           /* l'ALC662 non ha 0x17 */
        }
        w->config = s->m->cfg[p - 0x14];
        if (out) {                              /* uscite analogiche (anche 0x18-0x1a: si possono girare in uscita) */
            w->wcaps = 0x0040018d | (in ? AC_WCAP_IN_AMP : 0);
            w->outamp = 0x80000000;             /* solo muto */
            w->pincap = AC_PINCAP_OUT | AC_PINCAP_HP_DRV | AC_PINCAP_PRES_DETECT | AC_PINCAP_TRIG_REQ |
                        (in ? AC_PINCAP_IN : 0);
            if (p == 0x14 || p == 0x15 || p == 0x1b) {
                w->pincap |= AC_PINCAP_EAPD;
                w->eapd = 0;
            }
            set_conn(w, outmix, nmix);
            for (int c = 0; c < 2; c++) {
                w->amp[1][0][c] = 0x80;         /* piedini silenziati all'avvio */
            }
        } else if (in) {                        /* CD 0x1c, beep 0x1d: solo ingresso */
            w->wcaps = 0x00400001;
            w->pincap = AC_PINCAP_IN;
        } else if (p == 0x1e) {                 /* S/PDIF in uscita */
            uint8_t c = 0x06;
            w->wcaps = 0x00400300;
            w->pincap = AC_PINCAP_OUT;
            set_conn(w, &c, 1);
        } else if (p == 0x1f) {                 /* S/PDIF in ingresso */
            w->wcaps = 0x00400200;
            w->pincap = AC_PINCAP_IN;
        }
        if (in) {
            w->inamp = 0x00270300;              /* amplificazione del microfono: 0, 10, 20, 30 dB */
            if (p != 0x1c && p != 0x1d) {
                w->pincap |= 0x3700;            /* VREF: HiZ, 50, GRD, 80, 100 */
            }
        }
    }
    s->n[NID_COEF].wcaps = 0x00f00040;          /* nodo del produttore con i coefficienti */
}

/* ALC235 (famiglia ALC269/ALC255): capacità come nei dump dei codec veri */
static void build_269(HmlRealtek *s)
{
    static const uint8_t mix_in[5] = { 0x18, 0x19, 0x1a, 0x1b, 0x1d };
    static const uint8_t adc_in[8] = { 0x18, 0x19, 0x1a, 0x1b, 0x1d, 0x0b, 0x12, 0x13 };
    static const uint8_t outmix[2] = { 0x0c, 0x0d };
    memset(s->n, 0, sizeof(s->n));
    for (int i = 0; i < NNODES; i++) {
        s->n[i].wcaps = T_VENDOR << 20;
    }
    for (int d = 0; d < 2; d++) {               /* DAC 0x02, 0x03: amplificatore senza muto, 0x57 passi da 0,75 dB */
        RtNode *w = &s->n[0x02 + d];
        w->wcaps = 0x0000041d;
        w->outamp = 0x00025757;
        w->pcm = 0x000e0560;
        w->amp[1][0][0] = w->amp[1][0][1] = 0x57;   /* 0 dB */
    }
    s->n[0x06].wcaps = 0x00000611;              /* DAC digitale (S/PDIF) */
    s->n[0x06].pcm = 0x000e0560;
    for (int a = 0; a < 2; a++) {               /* ADC 0x08 <- 0x23, 0x09 <- 0x22 */
        RtNode *w = &s->n[0x08 + a];
        uint8_t c = a ? 0x22 : 0x23;
        w->wcaps = 0x0010011b;
        w->inamp = 0x80023f17;
        w->pcm = 0x000e0560;
        set_conn(w, &c, 1);
        w->amp[0][0][0] = w->amp[0][0][1] = 0x80 | 0x17;
    }
    s->n[0x0b].wcaps = 0x0020010b;              /* mixer di ingresso (loopback) */
    s->n[0x0b].inamp = 0x80051f17;
    set_conn(&s->n[0x0b], mix_in, 5);
    for (int i = 0; i < 5; i++) {
        s->n[0x0b].amp[0][i][0] = s->n[0x0b].amp[0][i][1] = 0x80;
    }
    for (int i = 0; i < 2; i++) {               /* mixer di uscita 0x0c (DAC 0x02), 0x0d (DAC 0x03), chiusi all'avvio */
        RtNode *w = &s->n[0x0c + i];
        uint8_t c[2] = { 0x02 + i, 0x0b };
        w->wcaps = 0x0020010b;
        w->inamp = 0x80000000;
        set_conn(w, c, 2);
        for (int k = 0; k < 2; k++) {
            w->amp[0][k][0] = w->amp[0][k][1] = 0x80;
        }
    }
    for (int i = 0; i < 2; i++) {               /* mixer davanti agli ADC */
        RtNode *w = &s->n[0x22 + i];
        w->wcaps = 0x0020010b;
        w->inamp = 0x80000000;
        set_conn(w, adc_in, 8);
        for (int k = 0; k < 8; k++) {
            w->amp[0][k][0] = w->amp[0][k][1] = 0x80;
        }
    }
    for (size_t i = 0; i < s->m->npins; i++) {
        uint32_t p = s->m->pins[i].nid;
        RtNode *w = &s->n[p];
        w->config = s->m->pins[i].cfg;
        switch (p) {
        case 0x12: case 0x13:                   /* microfoni digitali: solo ingresso, amplificazione 0-30 dB */
            w->wcaps = 0x0040000b;
            w->pincap = AC_PINCAP_IN;
            w->inamp = 0x00270300;
            break;
        case 0x18: case 0x19: case 0x1a:        /* prese dei microfoni: solo ingresso */
            w->wcaps = 0x0040008b;
            w->pincap = AC_PINCAP_IN | AC_PINCAP_PRES_DETECT | AC_PINCAP_TRIG_REQ | 0x3700;
            w->inamp = 0x00270300;
            break;
        case 0x1d:                              /* beep */
            w->wcaps = 0x00400000;
            w->pincap = AC_PINCAP_IN;
            break;
        case 0x1e: {                            /* S/PDIF in uscita */
            uint8_t c = 0x06;
            w->wcaps = 0x00400300;
            w->pincap = AC_PINCAP_OUT | AC_PINCAP_PRES_DETECT;
            set_conn(w, &c, 1);
            break;
        }
        default:                                /* 0x14 altoparlante, 0x1b, 0x21 cuffie: uscite con EAPD */
            w->wcaps = 0x0040018d | (p == 0x1b ? AC_WCAP_IN_AMP : 0);
            w->outamp = 0x80000000;
            w->pincap = AC_PINCAP_OUT | AC_PINCAP_EAPD | AC_PINCAP_PRES_DETECT | AC_PINCAP_TRIG_REQ |
                        (p == 0x21 ? AC_PINCAP_HP_DRV : 0) | (p == 0x1b ? AC_PINCAP_IN | 0x3700 : 0);
            if (p == 0x1b) {
                w->inamp = 0x00270300;
            }
            set_conn(w, outmix, 2);
            w->amp[1][0][0] = w->amp[1][0][1] = 0x80;
            /* EAPD già acceso dopo il reset, come «EAPD 0x2» nei dump dei codec veri della famiglia ALC269: Linux lo
             * accende solo su 0x14 (alc_auto_setup_eapd) e le cuffie 0x21 suonano lo stesso (prova F22 nel Linux) */
            w->eapd = AC_EAPDBTL_EAPD;
            break;
        }
    }
    s->n[NID_COEF].wcaps = 0x00f00040;
}

static const char *const colors[16] = { "?", "nera", "grigia", "blu", "verde", "rossa", "arancio", "gialla", "viola",
                                         "rosa", "?", "?", "?", "?", "bianca", "altra" };

static void pin_name(HmlRealtek *s, uint32_t nid, char *out, size_t n)
{
    uint32_t c = s->n[nid].config;
    uint32_t dev = (c >> 20) & 0xf, geo = (c >> 24) & 0xf;
    static const char *const devs[16] = { "linea", "altoparlante", "cuffie", "CD", "S/PDIF", "digitale", "modem",
                                          "telefono", "ingresso di linea", "aux", "microfono", "telefono", "ingresso S/PDIF",
                                          "ingresso digitale", "riservato", "altro" };
    if ((c >> 30) == 1) {
        snprintf(out, n, "non collegato");
        return;
    }
    snprintf(out, n, "%s %s %s%s", devs[dev], colors[(c >> 12) & 0xf],
             geo == 1 ? "dietro" : geo == 2 ? "davanti" : (c >> 28 & 3) == 1 ? "interno" :
             geo == 3 || geo == 4 ? "di lato" : "senza posizione", ((c >> 16) & 0xf) == 6 ? " (digitale)" : "");
}

/* ---- prese (presenza) ---------------------------------------------------------------------------------------- */

static uint32_t parse_jacks(const char *str)
{
    uint32_t mask = 0;
    const char *p = str ? str : "";
    while (*p) {
        char *end;
        unsigned long v = strtoul(p, &end, 16);
        if (end == p) {
            p++;
            continue;
        }
        if (v >= 0x12 && v <= 0x21) {
            mask |= 1u << (v - 0x12);
        }
        p = end;
    }
    return mask;
}

static uint32_t pin_sense(HmlRealtek *s, uint32_t nid)
{
    if (nid < 0x12 || nid > 0x21 || !(s->n[nid].pincap & AC_PINCAP_PRES_DETECT)) {
        return 0;
    }
    return (parse_jacks(s->jacks) >> (nid - 0x12)) & 1 ? AC_PINSENSE_PRESENCE : 0;
}

static void jacks_changed(HmlRealtek *s)
{
    for (uint32_t p = 0x12; p <= 0x21; p++) {
        RtNode *w = &s->n[p];
        uint32_t now = pin_sense(s, p);
        if (now == w->sense) {
            continue;
        }
        char name[80];
        pin_name(s, p, name, sizeof(name));
        w->sense = now;
        SAY("presa 0x%02x (%s): %s%s", p, name, now ? "spina infilata" : "spina tolta",
            (w->unsol & AC_UNSOL_ENABLED) ? " (risposta non richiesta)" : "");
        if (w->unsol & AC_UNSOL_ENABLED) {
            hda_codec_response(&s->hda, false, (w->unsol & AC_UNSOL_TAG) << AC_UNSOL_RES_TAG_SHIFT);
        }
    }
}

static char *jacks_get(Object *obj, Error **errp)
{
    return g_strdup(HML_HDA_REALTEK(obj)->jacks ? HML_HDA_REALTEK(obj)->jacks : "");
}

static void jacks_set(Object *obj, const char *v, Error **errp)
{
    HmlRealtek *s = HML_HDA_REALTEK(obj);
    g_free(s->jacks);
    s->jacks = g_strdup(v);
    if (s->m) {                                 /* acceso: come una spina vera */
        jacks_changed(s);
    }
}

/* ---- percorso del suono -------------------------------------------------------------------------------------- */

static double dac_db(RtNode *d)
{
    int g = MAX(d->amp[1][0][0] & 0x7f, d->amp[1][0][1] & 0x7f);
    return (g - (int)(d->outamp & 0x7f)) * 0.75;    /* 0 dB a 0x40 (ALC882/662) o 0x57 (ALC235) */
}

/* il DAC che arriva al piedino lungo la selezione (senza guardare i muti), o 0 */
static uint32_t pin_dac(HmlRealtek *s, uint32_t pin)
{
    RtNode *w = &s->n[pin];
    if (!w->nconn || w->sel >= (uint32_t)w->nconn) {
        return 0;
    }
    uint32_t mix = w->conn[w->sel];
    if (is_dac(s, mix)) {
        return mix;
    }
    RtNode *m = &s->n[mix];
    for (int k = 0; k < m->nconn; k++) {
        if (is_dac(s, m->conn[k])) {
            return m->conn[k];
        }
    }
    return 0;
}

/* si sente il piedino? Se sì, il DAC; altrimenti 0 e il motivo */
static uint32_t pin_audible(HmlRealtek *s, uint32_t pin, char *why, size_t n)
{
    RtNode *w = &s->n[pin];
    char name[80];
    pin_name(s, pin, name, sizeof(name));
    if (pin >= NNODES || wtype(w) != AC_WID_PIN || !(w->pincap & AC_PINCAP_OUT) || (w->wcaps & AC_WCAP_DIGITAL)) {
        snprintf(why, n, "AUDIO MUTO: il piedino 0x%02x non è un'uscita analogica", pin);
        return 0;
    }
    if ((s->afg_power & 0xf) != 0) {
        snprintf(why, n, "AUDIO MUTO: codec spento (gruppo audio in D%u)", s->afg_power & 0xf);
        return 0;
    }
    if (!(w->pinctl & AC_PINCTL_OUT_EN)) {
        snprintf(why, n, "AUDIO MUTO: pin 0x%02x (%s) con l'uscita spenta (controllo 0x%02x)", pin, name, w->pinctl);
        return 0;
    }
    if ((w->amp[1][0][0] & 0x80) && (w->amp[1][0][1] & 0x80)) {
        snprintf(why, n, "AUDIO MUTO: pin 0x%02x (%s) silenziato (amplificatore del piedino muto)", pin, name);
        return 0;
    }
    if (s->muted_coef && s->m->coef_idx >= 0 && (s->coef[s->m->coef_idx] & s->m->coef_mask)) {
        snprintf(why, n, "AUDIO MUTO: coefficiente 0x%02x = 0x%04x, bit 0x%04x ancora acceso: l'EAPD lo comanda il "
                 "coefficiente e non il piedino (Linux lo spegne in alc_fill_eapd_coef)", s->m->coef_idx,
                 s->coef[s->m->coef_idx], s->m->coef_mask);
        return 0;
    }
    if (s->muted_coef && (w->pincap & AC_PINCAP_EAPD) && !(w->eapd & AC_EAPDBTL_EAPD)) {
        snprintf(why, n, "AUDIO MUTO: pin 0x%02x (%s) con l'EAPD spento (amplificatore esterno senza corrente)", pin, name);
        return 0;
    }
    uint32_t mix = w->conn[MIN(w->sel, (uint32_t)w->nconn - 1)];
    RtNode *m = &s->n[mix];
    uint32_t dac = 0;
    for (int k = 0; k < m->nconn; k++) {
        if (is_dac(s, m->conn[k])) {
            dac = m->conn[k];
            if ((m->amp[0][k][0] & 0x80) && (m->amp[0][k][1] & 0x80)) {
                snprintf(why, n, "AUDIO MUTO: pin 0x%02x (%s) <- mixer 0x%02x: l'ingresso del DAC 0x%02x è chiuso", pin,
                         name, mix, dac);
                return 0;
            }
        }
    }
    if (!dac) {
        snprintf(why, n, "AUDIO MUTO: pin 0x%02x (%s) <- 0x%02x senza DAC", pin, name, mix);
        return 0;
    }
    RtNode *d = &s->n[dac];
    if (!d->stream) {
        snprintf(why, n, "AUDIO MUTO: pin 0x%02x (%s) <- mixer 0x%02x <- DAC 0x%02x senza flusso", pin, name, mix, dac);
        return 0;
    }
    if (!s->running_real[1][d->stream]) {
        snprintf(why, n, "AUDIO MUTO: pin 0x%02x (%s) <- mixer 0x%02x <- DAC 0x%02x: il flusso %u non corre", pin, name,
                 mix, dac, d->stream);
        return 0;
    }
    snprintf(why, n, "SUONO: pin 0x%02x (%s) <- mixer 0x%02x <- DAC 0x%02x (flusso %u, canali %u-%u), volume %.2f dB%s",
             pin, name, mix, dac, d->stream, d->channel, d->channel + 1, dac_db(d),
             pin_sense(s, pin) ? "" : " (ma sulla presa non c'è niente)");
    return dac;
}

/* ---- flussi -------------------------------------------------------------------------------------------------- */

static void parse_fmt(uint32_t format, struct audsettings *as, int *bytes)
{
    as->freq = (format & AC_FMT_BASE_44K) ? 44100 : 48000;
    as->freq *= ((format & AC_FMT_MULT_MASK) >> AC_FMT_MULT_SHIFT) + 1;
    as->freq /= ((format & AC_FMT_DIV_MASK) >> AC_FMT_DIV_SHIFT) + 1;
    as->nchannels = ((format & AC_FMT_CHAN_MASK) >> AC_FMT_CHAN_SHIFT) + 1;
    as->fmt = AUDIO_FORMAT_S16;
    *bytes = (format & AC_FMT_BITS_MASK) == AC_FMT_BITS_16 ? 2 : (format & AC_FMT_BITS_MASK) == AC_FMT_BITS_8 ? 1 : 4;
}

/* il primo convertitore (DAC o ADC) del flusso: dà il formato */
static RtNode *stream_leader(HmlRealtek *s, int out, int stnr)
{
    for (uint32_t i = 0x02; i < NNODES; i++) {
        RtNode *w = &s->n[i];
        int t = wtype(w);
        if (w->stream == (uint32_t)stnr && ((out && t == AC_WID_AUD_OUT) || (!out && t == AC_WID_AUD_IN))) {
            return w;
        }
    }
    return NULL;
}

static void out_cb(void *opaque, int avail);

/* un flusso di registrazione parte: da quale piedino arriverebbe il suono (il codec manda comunque silenzio) */
static void say_rec(HmlRealtek *s, int stnr)
{
    for (uint32_t a = 0x02; a < NNODES; a++) {
        RtNode *adc = &s->n[a];
        if (wtype(adc) != AC_WID_AUD_IN || adc->stream != (uint32_t)stnr || !adc->nconn) {
            continue;
        }
        char list[256] = "";
        uint32_t mix = adc->conn[MIN(adc->sel, (uint32_t)adc->nconn - 1)];
        RtNode *m = &s->n[mix];
        bool adc_muted = (adc->inamp & AC_AMPCAP_MUTE) && (adc->amp[0][0][0] & 0x80) && (adc->amp[0][0][1] & 0x80);
        for (int k = 0; k < m->nconn && wtype(m) == AC_WID_AUD_MIX; k++) {
            uint32_t p = m->conn[k];
            if ((m->amp[0][k][0] & 0x80) && (m->amp[0][k][1] & 0x80)) {
                continue;
            }
            char name[80], one[200];
            if (p < NNODES && wtype(&s->n[p]) == AC_WID_PIN) {
                pin_name(s, p, name, sizeof(name));
                snprintf(one, sizeof(one), "%s0x%02x (%s%s%s)", *list ? ", " : "", p, name,
                         (s->n[p].pinctl & AC_PINCTL_IN_EN) ? "" : ", ingresso del piedino spento",
                         (s->n[p].pincap & AC_PINCAP_PRES_DETECT) && !pin_sense(s, p) ? ", presa vuota" : "");
            } else {
                snprintf(one, sizeof(one), "%s0x%02x", *list ? ", " : "", p);
            }
            pstrcat(list, sizeof(list), one);
        }
        SAY("REGISTRAZIONE: flusso %d, ADC 0x%02x%s <- 0x%02x <- ingressi aperti: %s (il codec finto manda silenzio)",
            stnr, a, adc_muted ? " (muto)" : "", mix, *list ? list : "nessuno");
    }
}

static void voice_setup(HmlRealtek *s, uint32_t freq)
{
    if (s->voice && s->as.freq == (int)freq) {
        return;
    }
    s->as.freq = freq;
    s->as.nchannels = 2;
    s->as.fmt = AUDIO_FORMAT_S16;
    s->voice = audio_be_open_out(s->audio_be, s->voice, "hml-realtek", s, out_cb, &s->as);
    s->rpos = s->wpos = 0;
}

static void say_counts(HmlRealtek *s, const char *what)
{
    uint32_t bps = 4 * s->as.freq;
    SAY("%s %.1f s di suono ricevuti, picco %d; alla presa 0x%02x %.1f s, picco %d; %s", what, (double)s->got / bps,
        s->peak, s->out_pin, (double)s->heard / bps, s->peak_heard, s->why);
}

static int16_t sample(const uint8_t *p, int bytes)
{
    if (bytes == 2) {
        return (int16_t)lduw_le_p(p);
    }
    if (bytes == 1) {
        return (int16_t)(((int)p[0] - 128) << 8);
    }
    return (int16_t)(ldl_le_p(p) >> 16);        /* 20/24/32 bit in contenitori da 32, allineati in alto */
}

/* sposta i campioni dovuti del flusso (out: dal controller; ingresso: silenzio verso il controller) */
static void stream_move(HmlRealtek *s, int out, int stnr, int64_t now)
{
    RtStream *t = &s->st[out][stnr];
    RtNode *lead = stream_leader(s, out, stnr);
    if (!lead) {
        return;
    }
    struct audsettings as;
    int bytes;
    parse_fmt(lead->format, &as, &bytes);
    int frame = bytes * as.nchannels;
    int64_t want = muldiv64(MAX(now - t->start, 0), (uint64_t)as.freq, NANOSECONDS_PER_SECOND) * frame;
    uint8_t tmp[4096];
    while (want - t->pos >= frame) {
        int64_t n = MIN(want - t->pos, (int64_t)(sizeof(tmp) / frame) * frame);
        if (!out) {
            memset(tmp, 0, n);
            if (!hda_codec_xfer(&s->hda, stnr, false, tmp, n)) {
                break;
            }
            t->pos += n;
            continue;
        }
        bool clock = s->clock == stnr;
        if (clock) {                            /* non più di quanto entra nell'uscita */
            int64_t room = (B_SIZE - (s->wpos - s->rpos)) / 4 * frame;
            n = MIN(n, room);
            if (n < frame) {
                break;
            }
        }
        if (!hda_codec_xfer(&s->hda, stnr, true, tmp, n)) {
            break;
        }
        t->pos += n;
        if (!clock) {
            continue;
        }
        char why[320];
        uint32_t dac = pin_audible(s, s->out_pin, why, sizeof(why));
        RtNode *d = dac ? &s->n[dac] : NULL;
        bool audible = d && d->stream == (uint32_t)stnr;
        double gain = d ? pow(10.0, dac_db(d) / 20.0) : 0;
        int peak = 0;
        for (int64_t f = 0; f < n / frame; f++) {
            int16_t v[2] = { 0, 0 };
            for (int c = 0; c < 2; c++) {
                int ch = (d ? (int)d->channel : 0) + c;
                int16_t x = ch < as.nchannels ? sample(tmp + f * frame + ch * bytes, bytes) : 0;
                peak = MAX(peak, abs(x));
                if (audible) {
                    v[c] = (int16_t)lrint(x * gain);
                }
            }
            uint32_t at = s->wpos & B_MASK;
            stw_le_p(s->buf + at, v[0]);
            stw_le_p(s->buf + at + 2, v[1]);
            s->wpos += 4;
        }
        s->got += 4 * (n / frame);
        s->peak = MAX(s->peak, peak);
        if (audible) {
            s->heard += 4 * (n / frame);
            s->peak_heard = MAX(s->peak_heard, (int)(peak * gain));
        }
        if (audible != s->was_audible || strcmp(why, s->why)) {
            s->was_audible = audible;
            pstrcpy(s->why, sizeof(s->why), why);
            SAY("%s", why);
        }
        if (s->got - s->said >= 5ull * 4 * s->as.freq) {
            s->said = s->got;
            say_counts(s, "finora");
        }
    }
}

/* quale flusso dà il tempo all'uscita: quello del DAC della presa ascoltata, se corre, se no il primo che corre */
static int pick_clock(HmlRealtek *s)
{
    uint32_t dac = pin_dac(s, s->out_pin);
    if (dac && s->n[dac].stream && s->st[1][s->n[dac].stream].on) {
        return s->n[dac].stream;
    }
    for (int i = 1; i < 16; i++) {
        if (s->st[1][i].on) {
            return i;
        }
    }
    return 0;
}

static void update_streams(HmlRealtek *s)
{
    int64_t now = qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL);
    bool any = false;
    for (int out = 0; out < 2; out++) {
        for (int i = 1; i < 16; i++) {
            bool on = s->running_real[out][i] && stream_leader(s, out, i);
            RtStream *t = &s->st[out][i];
            if (on && !t->on) {
                t->start = now;
                t->pos = 0;
                if (!out) {
                    say_rec(s, i);
                }
            }
            t->on = on;
            any |= on;
        }
    }
    int clock = pick_clock(s);
    if (clock != s->clock) {
        if (s->clock && s->got) {
            say_counts(s, "fermato:");
        }
        s->clock = clock;
        if (clock) {
            struct audsettings as;
            int bytes;
            RtNode *lead = stream_leader(s, 1, clock);
            parse_fmt(lead->format, &as, &bytes);
            voice_setup(s, as.freq);
            s->rpos = s->wpos = 0;
            s->got = s->heard = s->said = 0;
            s->peak = s->peak_heard = 0;
            s->st[1][clock].start = now;
            s->st[1][clock].pos = 0;
            uint32_t dac = pin_audible(s, s->out_pin, s->why, sizeof(s->why));
            s->was_audible = dac && s->n[dac].stream == (uint32_t)clock;
            SAY("flusso %d avviato (formato 0x%04x: %d Hz, %d canali, %d bit): %s", clock, lead->format, as.freq,
                as.nchannels, bytes * 8, s->why);
        }
    }
    bool von = clock != 0;
    if (von != s->voice_on && s->voice) {
        audio_be_set_active_out(s->audio_be, s->voice, von);
        s->voice_on = von;
    }
    if (any) {
        timer_mod_anticipate_ns(s->timer, now + TICK);
    } else {
        timer_del(s->timer);
    }
}

static void tick(void *opaque)
{
    HmlRealtek *s = opaque;
    int64_t now = qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL);
    for (int out = 0; out < 2; out++) {
        for (int i = 1; i < 16; i++) {
            if (s->st[out][i].on) {
                stream_move(s, out, i, now);
            }
        }
    }
    update_streams(s);
}

static void out_cb(void *opaque, int avail)
{
    HmlRealtek *s = opaque;
    int64_t n = MIN(s->wpos - s->rpos, avail);
    while (n > 0) {
        uint32_t at = s->rpos & B_MASK, chunk = MIN(B_SIZE - at, n);
        uint32_t w = audio_be_write(s->audio_be, s->voice, s->buf + at, chunk);
        s->rpos += w;
        n -= w;
        if (w != chunk) {
            break;
        }
    }
    if (!s->clock) {
        return;
    }
    /* come hda-codec: tiene il buffer pieno a metà spostando l'inizio del tempo del flusso */
    RtStream *t = &s->st[1][s->clock];
    int64_t fill = (s->wpos - s->rpos) - (B_SIZE >> 1), lim = B_SIZE / 8;
    if (fill > lim) {
        t->start += TICK;
    } else if (fill < -2 * lim) {
        t->start -= 4 * TICK;
    } else if (fill < -lim) {
        t->start -= TICK;
    }
}

/* ---- verbi --------------------------------------------------------------------------------------------------- */

static uint32_t param(HmlRealtek *s, uint32_t nid, uint32_t id)
{
    if (nid == 0) {
        switch (id) {
        case AC_PAR_VENDOR_ID:    return s->vendor_id;
        case AC_PAR_SUBSYSTEM_ID: return ssid(s);
        case AC_PAR_REV_ID:       return s->m->rev;
        case AC_PAR_NODE_COUNT:   return (NID_AFG << 16) | 1;
        }
        return 0;
    }
    if (nid == NID_AFG) {
        switch (id) {
        case AC_PAR_FUNCTION_TYPE: return AC_GRP_AUDIO_FUNCTION | 0x100;    /* con risposte non richieste */
        case AC_PAR_NODE_COUNT:    return (0x02 << 16) | (NNODES - 0x02);
        case AC_PAR_PCM:           return 0x000e0560;
        case AC_PAR_STREAM:        return AC_SUPFMT_PCM;
        case AC_PAR_POWER_STATE:   return 0x0000000f;
        case AC_PAR_GPIO_CAP:      return 0x40000002;                       /* due GPIO, come i Realtek veri */
        }
        return 0;
    }
    if (nid >= NNODES) {
        return 0;
    }
    RtNode *w = &s->n[nid];
    switch (id) {
    case AC_PAR_AUDIO_WIDGET_CAP: return w->wcaps;
    case AC_PAR_PCM:              return w->pcm;
    case AC_PAR_STREAM:           return w->pcm ? AC_SUPFMT_PCM : 0;
    case AC_PAR_PIN_CAP:          return w->pincap;
    case AC_PAR_AMP_IN_CAP:       return w->inamp;
    case AC_PAR_AMP_OUT_CAP:      return w->outamp;
    case AC_PAR_CONNLIST_LEN:     return w->nconn;
    case AC_PAR_POWER_STATE:      return (w->wcaps & AC_WCAP_POWER) ? 0x0000000f : 0;
    case AC_PAR_PROC_CAP:         return nid == NID_COEF ? 0x00000101 : 0;
    }
    return 0;
}

static void coef_write(HmlRealtek *s, uint32_t idx, uint32_t v)
{
    uint16_t old = s->coef[idx];
    s->coef[idx] = v;
    if (old != v || s->debug) {
        const char *what = "";
        if (s->m->coef_idx == (int)idx && (old & s->m->coef_mask) && !(v & s->m->coef_mask)) {
            what = ": bit dell'EAPD spento, ora l'EAPD lo comandano i piedini (come fa Linux)";
        } else if (s->m->coef_idx == (int)idx && !(old & s->m->coef_mask) && (v & s->m->coef_mask)) {
            what = ": bit dell'EAPD acceso, l'EAPD torna al coefficiente";
        }
        SAY("coefficiente 0x%02x: 0x%04x -> 0x%04x%s", idx, old, v, what);
    }
}

static void command(HDACodecDevice *hda, uint32_t nid, uint32_t data)
{
    HmlRealtek *s = HML_HDA_REALTEK(hda);
    uint32_t verb, pay, r = 0;
    bool streams = false;
    if ((data & 0x70000) == 0x70000) {
        verb = (data >> 8) & 0xfff;
        pay = data & 0xff;
    } else {
        verb = (data >> 8) & 0xf00;
        pay = data & 0xffff;
    }
    RtNode *w = nid >= 0x02 && nid < NNODES ? &s->n[nid] : NULL;
    switch (verb) {
    case AC_VERB_PARAMETERS:       r = param(s, nid, pay); goto done;
    case AC_VERB_GET_SUBSYSTEM_ID: r = ssid(s); goto done;
    case AC_VERB_GET_POWER_STATE:
        r = w ? w->power : s->afg_power;
        r = (r & 0xf) | ((r & 0xf) << 4);
        goto done;
    case AC_VERB_SET_POWER_STATE:
        if (w) {
            w->power = pay & 0xf;
        } else if (nid == NID_AFG) {
            if ((s->afg_power & 0xf) != (pay & 0xf)) {
                SAY("gruppo audio: D%u -> D%u", s->afg_power & 0xf, pay & 0xf);
            }
            s->afg_power = pay & 0xf;
        }
        goto done;
    }
    if (nid == NID_AFG) {
        switch (verb) {
        case AC_VERB_SET_CODEC_RESET:
            goto done;
        case AC_VERB_GET_GPIO_DATA: case AC_VERB_GET_GPIO_MASK: case AC_VERB_GET_GPIO_DIRECTION:
        case AC_VERB_SET_GPIO_DATA: case AC_VERB_SET_GPIO_MASK: case AC_VERB_SET_GPIO_DIRECTION:
        case AC_VERB_GET_GPIO_UNSOLICITED_RSP_MASK: case AC_VERB_SET_GPIO_UNSOLICITED_RSP_MASK:
            goto done;
        }
        goto unknown;
    }
    if (!w || wtype(w) == T_VENDOR) {
        if (nid != NID_COEF) {
            goto unknown;
        }
        switch (verb) {
        case VERB_SET_COEF_INDEX: s->coef_index = pay & (NCOEF - 1); goto done;
        case VERB_GET_COEF_INDEX: r = s->coef_index; goto done;
        case VERB_SET_PROC_COEF:
            coef_write(s, s->coef_index, pay);
            s->coef_index = (s->coef_index + 1) & (NCOEF - 1);
            streams = true;
            goto done;
        case VERB_GET_PROC_COEF:
            r = s->coef[s->coef_index];
            s->coef_index = (s->coef_index + 1) & (NCOEF - 1);
            goto done;
        case AC_VERB_GET_PROC_STATE: case AC_VERB_SET_PROC_STATE:
            goto done;
        }
        goto unknown;
    }
    switch (verb) {
    case AC_VERB_GET_CONNECT_LIST:
        for (uint32_t i = pay, sh = 0; i < (uint32_t)w->nconn && sh < 32; i++, sh += 8) {
            r |= (uint32_t)w->conn[i] << sh;
        }
        goto done;
    case AC_VERB_GET_CONNECT_SEL: r = w->sel; goto done;
    case AC_VERB_SET_CONNECT_SEL:
        if (pay < (uint32_t)w->nconn) {
            w->sel = pay;
        }
        streams = true;
        goto done;
    case AC_VERB_GET_AMP_GAIN_MUTE: {
        int dir = (pay & AC_AMP_GET_OUTPUT) ? 1 : 0, idx = dir ? 0 : MIN(pay & 0xf, MAXCONN - 1);
        r = w->amp[dir][idx][(pay & AC_AMP_GET_LEFT) ? 0 : 1];
        goto done;
    }
    case AC_VERB_SET_AMP_GAIN_MUTE: {
        int idx = MIN((pay >> AC_AMP_SET_INDEX_SHIFT) & 0xf, MAXCONN - 1);
        for (int dir = 0; dir < 2; dir++) {
            if (!(pay & (dir ? AC_AMP_SET_OUTPUT : AC_AMP_SET_INPUT))) {
                continue;
            }
            uint32_t caps = dir ? w->outamp : w->inamp;
            uint32_t v = (pay & AC_AMP_MUTE) && (caps & AC_AMPCAP_MUTE) ? 0x80 : 0;
            v |= MIN(pay & 0x7f, (caps >> 8) & 0x7f);
            for (int c = 0; c < 2; c++) {
                if (pay & (c ? AC_AMP_SET_RIGHT : AC_AMP_SET_LEFT)) {
                    w->amp[dir][dir ? 0 : idx][c] = v;
                }
            }
        }
        streams = true;
        goto done;
    }
    }
    if (wtype(w) == AC_WID_AUD_OUT || wtype(w) == AC_WID_AUD_IN) {
        switch (verb) {
        case AC_VERB_SET_CHANNEL_STREAMID:
            w->stream = (pay >> 4) & 0xf;
            w->channel = pay & 0xf;
            streams = true;
            goto done;
        case AC_VERB_GET_CONV:           r = w->stream << 4 | w->channel; goto done;
        case AC_VERB_SET_STREAM_FORMAT:  w->format = pay; streams = true; goto done;
        case AC_VERB_GET_STREAM_FORMAT:  r = w->format; goto done;
        case AC_VERB_SET_DIGI_CONVERT_1: w->dig1 = pay; goto done;
        case AC_VERB_SET_DIGI_CONVERT_2: w->dig2 = pay; goto done;
        case 0x73e:                      goto done;      /* digitale, byte 3 */
        case AC_VERB_GET_DIGI_CONVERT_1: r = w->dig1 | (w->dig2 << 8); goto done;
        }
        goto unknown;
    }
    if (wtype(w) == AC_WID_PIN) {
        switch (verb) {
        case AC_VERB_GET_CONFIG_DEFAULT:  r = w->config; goto done;
        case AC_VERB_SET_CONFIG_DEFAULT_BYTES_0: w->config = (w->config & ~0xffu) | pay; goto done;
        case AC_VERB_SET_CONFIG_DEFAULT_BYTES_1: w->config = (w->config & ~0xff00u) | (pay << 8); goto done;
        case AC_VERB_SET_CONFIG_DEFAULT_BYTES_2: w->config = (w->config & ~0xff0000u) | (pay << 16); goto done;
        case AC_VERB_SET_CONFIG_DEFAULT_BYTES_3: w->config = (w->config & ~0xff000000u) | (pay << 24); goto done;
        case AC_VERB_GET_PIN_WIDGET_CONTROL: r = w->pinctl; goto done;
        case AC_VERB_SET_PIN_WIDGET_CONTROL: w->pinctl = pay; streams = true; goto done;
        case AC_VERB_GET_EAPD_BTLENABLE:  r = w->eapd; goto done;
        case AC_VERB_SET_EAPD_BTLENABLE:
            if ((w->pincap & AC_PINCAP_EAPD) && ((w->eapd ^ pay) & AC_EAPDBTL_EAPD)) {
                SAY("pin 0x%02x: EAPD %s", nid, (pay & AC_EAPDBTL_EAPD) ? "acceso" : "spento");
            }
            w->eapd = pay & 7;
            streams = true;
            goto done;
        case AC_VERB_GET_UNSOLICITED_RESPONSE: r = w->unsol; goto done;
        case AC_VERB_SET_UNSOLICITED_ENABLE:
            w->unsol = pay;
            w->sense = pin_sense(s, nid);
            goto done;
        case AC_VERB_GET_PIN_SENSE:       r = pin_sense(s, nid); goto done;
        case AC_VERB_SET_PIN_SENSE:       goto done;
        }
        goto unknown;
    }
    if (wtype(w) == AC_WID_AUD_MIX) {
        goto unknown;
    }
unknown:
    if (s->debug) {
        SAY("verbo non gestito: nodo 0x%02x verbo 0x%03x dato 0x%04x", nid, verb, pay);
    }
    hda_codec_response(hda, true, 0);
    return;
done:
    if (s->debug) {
        SAY("nodo 0x%02x verbo 0x%03x dato 0x%04x -> 0x%08x", nid, verb, pay, r);
    }
    hda_codec_response(hda, true, r);
    if (streams) {
        update_streams(s);
        if (s->clock) {                         /* un cambio di percorso si vede subito nel registro */
            char why[320];
            uint32_t dac = pin_audible(s, s->out_pin, why, sizeof(why));
            bool audible = dac && s->n[dac].stream == (uint32_t)s->clock;
            if (audible != s->was_audible || strcmp(why, s->why)) {
                s->was_audible = audible;
                pstrcpy(s->why, sizeof(s->why), why);
                SAY("%s", why);
            }
        }
    }
}

static void stream(HDACodecDevice *hda, uint32_t stnr, bool running, bool output)
{
    HmlRealtek *s = HML_HDA_REALTEK(hda);
    if (stnr < 16) {
        s->running_real[output][stnr] = running;
    }
    update_streams(s);
}

static void reset_state(HmlRealtek *s)
{
    build(s);
    memset(s->coef, 0, sizeof(s->coef));
    s->coef[0] = s->m->coef0;
    if (s->muted_coef && s->m->coef_idx >= 0) {
        s->coef[s->m->coef_idx] |= s->m->coef_mask;
    }
    s->coef_index = 0;
    s->afg_power = 0;
    for (uint32_t p = 0x12; p <= 0x21; p++) {
        s->n[p].sense = pin_sense(s, p);
    }
}

static void rt_init(HDACodecDevice *hda, Error **errp)
{
    HmlRealtek *s = HML_HDA_REALTEK(hda);
    s->m = NULL;
    for (size_t i = 0; i < ARRAY_SIZE(models); i++) {
        if (!strcmp(s->model_name ? s->model_name : "alc892", models[i].name)) {
            s->m = &models[i];
        }
    }
    for (size_t i = 0; i < ARRAY_SIZE(models_269); i++) {
        if (s->model_name && !strcmp(s->model_name, models_269[i].name)) {
            s->m = &models_269[i];
        }
    }
    if (!s->m) {
        error_setg(errp, "hml-hda-realtek: modello «%s» sconosciuto (alc887, alc892, alc897, alc662, alc1150, alc1220, "
                   "alc235, alc225, alc233)", s->model_name);
        return;
    }
    s->muted_coef |= s->muted_coef10;           /* muto-coef10 (ALC235/225/233) e muto-coef7 sono la stessa opzione */
    if (!s->jacks) {
        s->jacks = g_strdup(s->m->def_jacks ? s->m->def_jacks : "14");
    }
    if (!s->out_pin) {
        s->out_pin = s->m->def_out ? s->m->def_out : 0x14;
    }
    if (!audio_be_check(&s->audio_be, errp)) {
        return;
    }
    if (!s->vendor_id) {
        s->vendor_id = s->m->vid;
    }
    reset_state(s);
    if (s->out_pin >= NNODES || wtype(&s->n[s->out_pin]) != AC_WID_PIN || !(s->n[s->out_pin].pincap & AC_PINCAP_OUT) ||
        (s->n[s->out_pin].wcaps & AC_WCAP_DIGITAL)) {
        error_setg(errp, "hml-hda-realtek: uscita=0x%02x non è una presa analogica in uscita dell'%s (%s)", s->out_pin,
                   s->m->name, s->m->fam == FAM_269 ? "0x14, 0x1b, 0x21" : s->m->ndacs < 4 ? "0x14-0x16, 0x18-0x1b" :
                   "0x14-0x1b");
        return;
    }
    s->timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, tick, s);
    voice_setup(s, 48000);
    char name[80];
    pin_name(s, s->out_pin, name, sizeof(name));
    SAY("codec %s (%08x) all'indirizzo %u; si ascolta la presa 0x%02x (%s); prese con la spina: %s%s", s->m->linux_name,
        s->vendor_id, hda->cad, s->out_pin, name, s->jacks && *s->jacks ? s->jacks : "nessuna",
        s->muted_coef ? (s->m->coef_idx >= 0 ? "; muto finché il driver non spegne il bit del coefficiente"
                                             : "; muto-coef7 chiesto, ma questo modello non ha un coefficiente noto")
                      : "");
    if (s->m->fam == FAM_269) {
        SAY("sottosistema del codec %08x; piedini: 0x12 %08x, 0x14 %08x, 0x19 %08x, 0x21 %08x (%s)",
            ssid(s), s->n[0x12].config, s->n[0x14].config, s->n[0x19].config, s->n[0x21].config,
            s->m->vid == 0x10ec0235 ? "come li legge macOS sul NUC8 vero" :
            s->m->vid == 0x10ec0233 ? "quelli dell'ALC235 del NUC8, ID dell'ALC233" :
                                      "valori tipici dei Dell con ALC225, non letti");
    }
    if (s->muted_coef && s->m->coef_idx >= 0) {
        SAY("coefficiente 0x%02x all'avvio: 0x%04x (bit 0x%04x acceso, come lo lascia certo BIOS)", s->m->coef_idx,
            s->coef[s->m->coef_idx], s->m->coef_mask);
    }
}

static void rt_exit(HDACodecDevice *hda)
{
    HmlRealtek *s = HML_HDA_REALTEK(hda);
    if (s->timer) {
        timer_free(s->timer);
        s->timer = NULL;
    }
    if (s->voice) {
        audio_be_close_out(s->audio_be, s->voice);
        s->voice = NULL;
    }
}

static void rt_reset(DeviceState *dev)
{
    HmlRealtek *s = HML_HDA_REALTEK(dev);
    if (!s->m) {
        return;
    }
    memset(s->running_real, 0, sizeof(s->running_real));
    reset_state(s);
    update_streams(s);
}

static void rt_instance_init(Object *obj)
{
    HmlRealtek *s = HML_HDA_REALTEK(obj);
    s->jacks = NULL;                            /* quelle del modello, decise in rt_init */
    object_property_add_str(obj, "prese", jacks_get, jacks_set);
}

static void rt_instance_finalize(Object *obj)
{
    g_free(HML_HDA_REALTEK(obj)->jacks);
}

static const Property rt_properties[] = {
    DEFINE_AUDIO_PROPERTIES(HmlRealtek, audio_be),
    DEFINE_PROP_STRING("modello", HmlRealtek, model_name),
    DEFINE_PROP_BOOL("muto-coef7", HmlRealtek, muted_coef, false),
    DEFINE_PROP_BOOL("muto-coef10", HmlRealtek, muted_coef10, false),
    DEFINE_PROP_UINT32("uscita", HmlRealtek, out_pin, 0),     /* 0: quella del modello (0x14, o 0x21 sull'ALC235) */
    DEFINE_PROP_UINT32("vendor-id", HmlRealtek, vendor_id, 0),
    DEFINE_PROP_BOOL("debug", HmlRealtek, debug, false),
};

static const VMStateDescription vmstate_rt = {
    .name = TYPE_HML_HDA_REALTEK,
    .unmigratable = 1,
};

static void rt_class_init(ObjectClass *klass, const void *data)
{
    DeviceClass *dc = DEVICE_CLASS(klass);
    HDACodecDeviceClass *k = HDA_CODEC_DEVICE_CLASS(klass);
    k->init = rt_init;
    k->exit = rt_exit;
    k->command = command;
    k->stream = stream;
    set_bit(DEVICE_CATEGORY_SOUND, dc->categories);
    device_class_set_legacy_reset(dc, rt_reset);
    dc->vmsd = &vmstate_rt;
    dc->desc = "codec audio analogico Realtek finto (ALC887/892/897/662/1150/1220 da PC fisso, ALC235 del NUC8, ALC225 del "
                  "Latitude 5285), per "
               "HackMate-Live";
    device_class_set_props(dc, rt_properties);
}

static const TypeInfo rt_info = {
    .name = TYPE_HML_HDA_REALTEK,
    .parent = TYPE_HDA_CODEC_DEVICE,
    .instance_size = sizeof(HmlRealtek),
    .instance_init = rt_instance_init,
    .instance_finalize = rt_instance_finalize,
    .class_init = rt_class_init,
};

static void hml_realtek_register_types(void)
{
    type_register_static(&rt_info);
}

type_init(hml_realtek_register_types)
