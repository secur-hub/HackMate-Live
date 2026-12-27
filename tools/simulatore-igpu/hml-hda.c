/*
 * hml-hda: l'audio HDMI/DisplayPort della finta grafica Intel (hml-igd con audio=on), per provare in macchina
 * virtuale i driver audio che lo usano (snd_hda_intel + i915 di Linux, IOAudioHDA e simili sotto macOS).
 *
 * Due dispositivi:
 *   - hml-hda-hdmi: il codec HDMI/DP della grafica (Intel 8086:280b «Kabylake HDMI», lo stesso su Kaby Lake e Coffee
 *     Lake; id=0x80862809 per Skylake), all'indirizzo 2 del collegamento HDA come sui PC veri: tre convertitori
 *     (0x02-0x04), tre piedini digitali (0x05 = uscita B, 0x06 = C, 0x07 = D), il nodo del produttore 0x08 (verbo
 *     0xF81/0x781: bit 0 tutti i piedini, bit 1 DisplayPort 1.2 con una voce per pipe). Presenza del monitor e ELD
 *     vengono dalla grafica (AUD_PIN_ELD_CP_VLD, AUD_EDID_DATA): se il driver grafico non accende l'audio del
 *     transcoder, il codec non vede nessun monitor, come sul PC vero.
 *   - hml-pci-esca (solo per le prove): un dispositivo PCI Intel di classe «schermo» senza registri e senza driver, che
 *     macOS registra subito. Serve a capire se un driver audio che cerca la grafica Intel all'avvio (IOAudioHDA) la manca
 *     perché la grafica vera è ancora occupata con il suo driver; su un PC vero non c'è.
 *   - hml-hda-a170, hml-hda-9d71, hml-hda-9dc8: il controller HDA di QEMU (intel-hda) con l'ID del chipset dei PC veri
 *     (Sunrise Point-H dei PC Skylake, Sunrise Point-LP dei portatili Kaby Lake, Cannon Point-LP dei NUC8), perché
 *     Linux leghi l'audio a i915 come sui PC veri (con l'ID di QEMU, 8086:2668, non lo fa).
 *
 * Il suono che il driver manda a un convertitore arriva all'uscita audio di QEMU (audiodev=) solo se un piedino
 * acceso lo porta a un'uscita su cui la grafica manda immagine e audio al monitor; altrimenti al suo posto va
 * silenzio, e il registro dice perché («AUDIO MUTO: ...»). Ogni 5 s di suono: quanto ne è arrivato e il picco.
 * Non imitati: il codec senza risposta con il power well 2 spento (si scrive solo), i piedini nascosti con il bit 0
 * del nodo 0x08 spento (qui sono sempre visibili), le correzioni dei campioni (canali, InfoFrame: si tengono e basta),
 * formati diversi da 16 bit.
 *
 * Valori del codec: quelli dei codec Intel veri come li mostra Linux in /proc/asound/card0/codec#2 (capacità dei
 * nodi, configurazioni dei piedini 0x18560010/20/30); il controller è quello di QEMU, solo con un altro ID.
 * Licenza: GPL-2.0-or-later, come QEMU (la parte dei flussi viene da hw/audio/hda-codec.c).
 */
#include "qemu/osdep.h"
#include "qemu/timer.h"
#include "qemu/host-utils.h"
#include "qemu/cutils.h"
#include "qemu/module.h"
#include "qapi/error.h"
#include "hw/pci/pci_device.h"
#include "hw/core/qdev-properties.h"
#include "hw/audio/intel-hda.h"
#include "hw/audio/intel-hda-defs.h"
#include "qemu/audio.h"
#include "migration/vmstate.h"
#include "hml-igd-audio.h"

#define TYPE_HML_HDA_HDMI "hml-hda-hdmi"
OBJECT_DECLARE_SIMPLE_TYPE(HmlHdaHdmi, HML_HDA_HDMI)

#define NCVT 3
#define NPIN 3
#define NID_AFG 0x01
#define NID_CVT 0x02            /* 0x02..0x04 */
#define NID_PIN 0x05            /* 0x05..0x07: uscite B, C, D */
#define NID_VENDOR 0x08
#define INTEL_EN_ALL_PINS 0x01
#define INTEL_EN_DP12     0x02
#define VERB_GET_DEVICE_SEL  0xF35
#define VERB_GET_DEVICE_LIST 0xF36
#define VERB_SET_DEVICE_SEL  0x735
#define PAR_DEVLIST_LEN      0x15
#define B_SIZE 8192             /* potenza di due */
#define B_MASK (B_SIZE - 1)
#define TICK SCALE_MS

typedef struct HmlHdaPin {
    uint32_t pinctl, config, conn, unsol, power, dev, mute, cp, dip_index, dip_xmit;
    uint32_t slot[8];
    uint8_t dip[8][32];
    uint32_t sense;             /* ultima presenza detta con una risposta non richiesta */
} HmlHdaPin;

typedef struct HmlHdaCvt {
    HmlHdaHdmi *s;
    int idx;
    uint32_t stream, channel, format, power, dig1, dig2, chans;
    bool running;
    struct audsettings as;
    SWVoiceOut *voice;
    uint8_t buf[B_SIZE];
    int64_t rpos, wpos, start;
    QEMUTimer *timer;
    /* conti per il registro */
    uint64_t got, heard, said_got;
    int peak, peak_heard;
    bool was_audible;
    char why[256];
} HmlHdaCvt;

struct HmlHdaHdmi {
    HDACodecDevice hda;
    AudioBackend *audio_be;
    uint32_t vendor_id, debug;
    uint32_t vendor;            /* nodo 0x08 */
    uint32_t afg_power;
    bool running_real[2 * 16];
    HmlHdaCvt cvt[NCVT];
    HmlHdaPin pin[NPIN];
    QEMUTimer *unsol_timer;
};

#define SAY(...) do { fprintf(stderr, "hml-hda %llds: ", (long long)(qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) / NANOSECONDS_PER_SECOND)); \
                         fprintf(stderr, __VA_ARGS__); fputc('\n', stderr); } while (0)

static void parse_fmt(uint32_t format, struct audsettings *as)
{
    as->freq = (format & AC_FMT_BASE_44K) ? 44100 : 48000;
    as->freq *= ((format & AC_FMT_MULT_MASK) >> AC_FMT_MULT_SHIFT) + 1;
    as->freq /= ((format & AC_FMT_DIV_MASK) >> AC_FMT_DIV_SHIFT) + 1;
    as->fmt = AUDIO_FORMAT_S16;                     /* solo 16 bit (vedi in alto) */
    as->nchannels = ((format & AC_FMT_CHAN_MASK) >> AC_FMT_CHAN_SHIFT) + 1;
}

/* il piedino che porta il convertitore c al monitor, se c'è: acceso in uscita, non muto, collegato a c */
static bool cvt_audible(HmlHdaHdmi *s, HmlHdaCvt *c, char *why, size_t n)
{
    bool any = false;
    snprintf(why, n, "AUDIO MUTO: nessun piedino acceso collegato al convertitore 0x%02x", NID_CVT + c->idx);
    for (int p = 0; p < NPIN; p++) {
        HmlHdaPin *pin = &s->pin[p];
        if (pin->conn != (uint32_t)c->idx) {
            continue;
        }
        if (!(pin->pinctl & AC_PINCTL_OUT_EN)) {
            if (!any) {
                snprintf(why, n, "AUDIO MUTO: piedino 0x%02x (uscita %c) con l'uscita spenta (controllo 0x%02x)",
                         NID_PIN + p, 'B' + p, pin->pinctl);
            }
            continue;
        }
        if ((pin->mute & 3) == 3) {
            if (!any) {
                snprintf(why, n, "AUDIO MUTO: piedino 0x%02x (uscita %c) silenziato", NID_PIN + p, 'B' + p);
            }
            continue;
        }
        HmlAudioSink k;
        int dev = (s->vendor & INTEL_EN_DP12) ? (int)pin->dev : -1;
        if (!hml_igd_audio_sink(1 + p, dev, &k)) {
            snprintf(why, n, "AUDIO MUTO: %s", k.why);
            continue;
        }
        if (k.audible) {
            snprintf(why, n, "%s (piedino 0x%02x)", k.why, NID_PIN + p);
            return true;
        }
        snprintf(why, n, "%s (piedino 0x%02x)", k.why, NID_PIN + p);
        any = true;
    }
    return false;
}

static inline uint32_t bytes_per_second(HmlHdaCvt *c)
{
    return 2 * (uint32_t)c->as.nchannels * (uint32_t)c->as.freq;
}

static void cvt_say(HmlHdaCvt *c, const char *what)
{
    uint32_t bps = bytes_per_second(c);
    SAY("convertitore 0x%02x, flusso %u (%u Hz, %u canali): %s %.1f s di suono ricevuti, picco %d; al monitor %.1f s, "
        "picco %d; %s", NID_CVT + c->idx, c->stream, c->as.freq, c->as.nchannels, what, (double)c->got / bps, c->peak,
        (double)c->heard / bps, c->peak_heard, c->why);
}

/* Più convertitori sullo stesso flusso (IOAudioHDA ne mette uno per piedino) ricevono sul PC vero gli stessi campioni.
 * In QEMU ogni lettura del flusso li consuma: li legge solo il primo convertitore acceso di quel flusso, e il suono va
 * al monitor se uno qualsiasi di quei convertitori ci arriva. Gli altri mandano silenzio alla loro voce di QEMU: una
 * voce attiva senza campioni ferma il mixer di QEMU (suona quanto ha la voce più indietro), e con lui il flusso. */
static HmlHdaCvt *stream_leader(HmlHdaHdmi *s, uint32_t stream)
{
    for (int i = 0; i < NCVT; i++) {
        if (s->cvt[i].running && s->cvt[i].stream == stream) {
            return &s->cvt[i];
        }
    }
    return NULL;
}

static bool stream_audible(HmlHdaHdmi *s, HmlHdaCvt *c, char *why, size_t n)
{
    bool first = true;
    for (int i = 0; i < NCVT; i++) {
        HmlHdaCvt *k = &s->cvt[i];
        if (k != c && !(k->running && k->stream == c->stream)) {
            continue;
        }
        char w[256];
        if (cvt_audible(s, k, w, sizeof(w))) {
            snprintf(why, n, "%s%s", w, k != c ? " (dal convertitore che segue lo stesso flusso)" : "");
            return true;
        }
        if (first || k == c) {
            pstrcpy(why, n, w);
            first = false;
        }
    }
    return false;
}

static void cvt_timer(void *opaque)
{
    HmlHdaCvt *c = opaque;
    HmlHdaHdmi *s = c->s;
    int64_t now = qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL);
    int64_t up = now - c->start;
    bool lead = stream_leader(s, c->stream) == c;   /* legge il flusso solo il primo convertitore che lo segue */
    if (up > 0) {
        int64_t want = muldiv64(up, bytes_per_second(c), NANOSECONDS_PER_SECOND) & -4;
        int64_t n = MIN(B_SIZE - (c->wpos - c->rpos), want - c->wpos);
        while (n > 0) {
            uint32_t at = c->wpos & B_MASK, chunk = MIN(B_SIZE - at, n);
            if (!lead) {
                memset(c->buf + at, 0, chunk);
                c->wpos += chunk;
                n -= chunk;
                continue;
            }
            if (!hda_codec_xfer(&s->hda, c->stream, true, c->buf + at, chunk)) {
                break;
            }
            char why[256];
            bool audible = stream_audible(s, c, why, sizeof(why));
            int16_t *v = (int16_t *)(c->buf + at);
            int peak = 0;
            for (uint32_t i = 0; i < chunk / 2; i++) {
                peak = MAX(peak, abs(v[i]));
            }
            c->got += chunk;
            c->peak = MAX(c->peak, peak);
            if (audible) {
                c->heard += chunk;
                c->peak_heard = MAX(c->peak_heard, peak);
            } else {
                memset(c->buf + at, 0, chunk);      /* il monitor non riceve niente: silenzio */
            }
            if (audible != c->was_audible || strcmp(why, c->why)) {
                c->was_audible = audible;
                pstrcpy(c->why, sizeof(c->why), why);
                SAY("convertitore 0x%02x: %s", NID_CVT + c->idx, why);
            }
            c->wpos += chunk;
            n -= chunk;
        }
        if (c->got - c->said_got >= 5ull * bytes_per_second(c)) {
            c->said_got = c->got;
            cvt_say(c, "finora");
        }
    }
    if (c->running) {
        timer_mod_anticipate_ns(c->timer, now + TICK);
    }
}

static void cvt_output_cb(void *opaque, int avail)
{
    HmlHdaCvt *c = opaque;
    int64_t n = MIN(c->wpos - c->rpos, avail);
    if (c->wpos - c->rpos == B_SIZE) {              /* pieno: si butta e si riparte, come hda-codec */
        c->rpos = c->wpos = 0;
        c->start = qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL);
        return;
    }
    while (n > 0) {
        uint32_t at = c->rpos & B_MASK, chunk = MIN(B_SIZE - at, n);
        uint32_t w = audio_be_write(c->s->audio_be, c->voice, c->buf + at, chunk);
        c->rpos += w;
        n -= w;
        if (w != chunk) {
            break;
        }
    }
    /* come hda-codec: tiene il buffer pieno a metà spostando l'inizio del tempo */
    int64_t fill = (c->wpos - c->rpos) - (B_SIZE >> 1), lim = B_SIZE / 8;
    if (fill > lim) {
        c->start += TICK;
    } else if (fill < -2 * lim) {
        c->start -= 4 * TICK;
    } else if (fill < -lim) {
        c->start -= TICK;
    }
}

static void cvt_setup(HmlHdaCvt *c)
{
    char name[32];
    snprintf(name, sizeof(name), "hml-hdmi.cvt%d", c->idx);
    timer_del(c->timer);
    c->voice = audio_be_open_out(c->s->audio_be, c->voice, name, c, cvt_output_cb, &c->as);
}

static void cvt_set_running(HmlHdaCvt *c, bool running)
{
    if (c->running == running) {
        return;
    }
    c->running = running;
    if (running) {
        int64_t now = qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL);
        c->rpos = c->wpos = 0;
        c->start = now;
        c->got = c->heard = c->said_got = 0;
        c->peak = c->peak_heard = 0;
        c->was_audible = stream_audible(c->s, c, c->why, sizeof(c->why));
        SAY("flusso %u avviato sul convertitore 0x%02x (formato 0x%04x: %u Hz, %u canali; canali del convertitore %u): %s",
            c->stream, NID_CVT + c->idx, c->format, c->as.freq, c->as.nchannels, c->chans + 1, c->why);
        timer_mod_anticipate_ns(c->timer, now + TICK);
    } else {
        timer_del(c->timer);
        if (c->got) {
            cvt_say(c, "fermato:");
        }
    }
    audio_be_set_active_out(c->s->audio_be, c->voice, running);
}

/* presenza (bit 31) e ELD valida (bit 30) del piedino p, per la voce scelta se DisplayPort 1.2 è acceso */
static uint32_t pin_sense(HmlHdaHdmi *s, int p, int dev, HmlAudioSink *k)
{
    HmlAudioSink tmp;
    k = k ? k : &tmp;
    if (!hml_igd_audio_sink(1 + p, dev, k)) {
        return 0;
    }
    return (k->present ? AC_PINSENSE_PRESENCE : 0) | (k->present && k->eld_valid ? AC_PINSENSE_ELDV : 0);
}

static int pin_dev(HmlHdaHdmi *s, int p)
{
    return (s->vendor & INTEL_EN_DP12) ? (int)s->pin[p].dev : -1;
}

/* la grafica ha cambiato presenza o ELD: risposta non richiesta dai piedini che la vogliono (un po' dopo, fuori dalla
 * scrittura del registro della grafica) */
static void unsol_timer(void *opaque)
{
    HmlHdaHdmi *s = opaque;
    for (int p = 0; p < NPIN; p++) {
        HmlHdaPin *pin = &s->pin[p];
        uint32_t sense = pin_sense(s, p, pin_dev(s, p), NULL);
        if (sense == pin->sense) {
            continue;
        }
        pin->sense = sense;
        SAY("piedino 0x%02x (uscita %c): monitor %s, ELD %s%s", NID_PIN + p, 'B' + p,
            (sense & AC_PINSENSE_PRESENCE) ? "presente" : "assente", (sense & AC_PINSENSE_ELDV) ? "valida" : "non valida",
            (pin->unsol & AC_UNSOL_ENABLED) ? " (risposta non richiesta)" : "");
        if (pin->unsol & AC_UNSOL_ENABLED) {
            uint32_t dev = pin_dev(s, p) < 0 ? 0 : pin->dev;
            hda_codec_response(&s->hda, false, ((pin->unsol & AC_UNSOL_TAG) << AC_UNSOL_RES_TAG_SHIFT) | (dev << 15) |
                               ((sense & AC_PINSENSE_ELDV) ? AC_UNSOL_RES_ELDV : 0) |
                               ((sense & AC_PINSENSE_PRESENCE) ? AC_UNSOL_RES_PD : 0));
        }
    }
}

static void igd_changed(void *opaque)
{
    HmlHdaHdmi *s = opaque;
    timer_mod(s->unsol_timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + SCALE_MS);
}

static uint32_t param(HmlHdaHdmi *s, uint32_t nid, uint32_t id)
{
    if (nid == 0) {
        switch (id) {
        case AC_PAR_VENDOR_ID:   return s->vendor_id;
        case AC_PAR_SUBSYSTEM_ID: return 0x80860101;
        case AC_PAR_REV_ID:      return 0x00100000;
        case AC_PAR_NODE_COUNT:  return (NID_AFG << 16) | 1;
        }
        return 0;
    }
    if (nid == NID_AFG) {
        switch (id) {
        case AC_PAR_FUNCTION_TYPE: return AC_GRP_AUDIO_FUNCTION;
        case AC_PAR_NODE_COUNT:    return (NID_CVT << 16) | (NID_VENDOR - NID_CVT + 1);
        case AC_PAR_POWER_STATE:   return 0x80000009;           /* D0, D3, EPSS */
        }
        return 0;
    }
    if (nid >= NID_CVT && nid < NID_CVT + NCVT) {
        switch (id) {
        case AC_PAR_AUDIO_WIDGET_CAP: return 0x00006611;         /* uscita digitale, 8 canali, formato proprio */
        case AC_PAR_PCM:              return 0x001E07F0;         /* 16-32 bit, 32-192 kHz */
        case AC_PAR_STREAM:           return 0x00000005;         /* PCM, AC3 */
        case AC_PAR_POWER_STATE:      return 0x80000009;
        }
        return 0;
    }
    if (nid >= NID_PIN && nid < NID_PIN + NPIN) {
        switch (id) {
        case AC_PAR_AUDIO_WIDGET_CAP: return 0x0040778D;         /* piedino digitale, 8 canali, amp. in uscita, CP */
        case AC_PAR_PIN_CAP:          return 0x0B000094;         /* uscita, presenza, HDMI, DP, HBR */
        case AC_PAR_AMP_OUT_CAP:      return 0x80000000;         /* solo muto */
        case AC_PAR_CONNLIST_LEN:     return NCVT;
        case AC_PAR_POWER_STATE:      return 0x80000009;
        case PAR_DEVLIST_LEN:         return (s->vendor & INTEL_EN_DP12) ? 2 : 0;
        }
        return 0;
    }
    if (nid == NID_VENDOR && id == AC_PAR_AUDIO_WIDGET_CAP) {
        return 0x00F00000;                                      /* nodo del produttore */
    }
    return 0;
}

static void command(HDACodecDevice *hda, uint32_t nid, uint32_t data)
{
    HmlHdaHdmi *s = HML_HDA_HDMI(hda);
    uint32_t verb, pay, r = 0;
    if ((data & 0x70000) == 0x70000) {
        verb = (data >> 8) & 0xfff;
        pay = data & 0xff;
    } else {
        verb = (data >> 8) & 0xf00;
        pay = data & 0xffff;
    }
    HmlHdaCvt *c = nid >= NID_CVT && nid < NID_CVT + NCVT ? &s->cvt[nid - NID_CVT] : NULL;
    HmlHdaPin *pin = nid >= NID_PIN && nid < NID_PIN + NPIN ? &s->pin[nid - NID_PIN] : NULL;
    int p = pin ? (int)(nid - NID_PIN) : -1;
    if (nid > NID_VENDOR) {
        goto unknown;
    }
    switch (verb) {
    case AC_VERB_PARAMETERS:          r = param(s, nid, pay); break;
    case AC_VERB_GET_SUBSYSTEM_ID:    r = 0x80860101; break;
    case AC_VERB_GET_POWER_STATE:
        r = c ? c->power : pin ? pin->power : s->afg_power;
        r = (r & 0xf) | ((r & 0xf) << 4);           /* stato vero = stato chiesto */
        break;
    case AC_VERB_SET_POWER_STATE:
        if (c) {
            c->power = pay & 0xf;
        } else if (pin) {
            pin->power = pay & 0xf;
        } else {
            s->afg_power = pay & 0xf;
        }
        break;
    case 0xF81:                       r = s->vendor; break;      /* Intel: nodo del produttore */
    case 0x781:
        if (nid == NID_VENDOR) {
            if (s->vendor != pay) {
                SAY("nodo 0x08: 0x%02x -> 0x%02x (tutti i piedini %s, DisplayPort 1.2 %s)", s->vendor, pay,
                    (pay & INTEL_EN_ALL_PINS) ? "sì" : "no", (pay & INTEL_EN_DP12) ? "sì" : "no");
            }
            s->vendor = pay;
            r = pay;
        }
        break;
    default:
        if (c) {
            switch (verb) {
            case AC_VERB_SET_CHANNEL_STREAMID:
                cvt_set_running(c, false);
                c->stream = (pay >> 4) & 0xf;
                c->channel = pay & 0xf;
                cvt_set_running(c, c->stream && s->running_real[16 + c->stream]);
                goto done;
            case AC_VERB_GET_CONV:            r = c->stream << 4 | c->channel; goto done;
            case AC_VERB_SET_STREAM_FORMAT:
                c->format = pay;
                parse_fmt(pay, &c->as);
                cvt_setup(c);
                if (c->running) {
                    timer_mod_anticipate_ns(c->timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + TICK);
                }
                goto done;
            case AC_VERB_GET_STREAM_FORMAT:   r = c->format; goto done;
            case AC_VERB_SET_DIGI_CONVERT_1:  c->dig1 = pay; goto done;
            case AC_VERB_SET_DIGI_CONVERT_2:  c->dig2 = pay; goto done;
            case AC_VERB_GET_DIGI_CONVERT_1:  r = c->dig1 | (c->dig2 << 8); goto done;
            case AC_VERB_SET_CVT_CHAN_COUNT:  c->chans = pay & 7; goto done;
            case AC_VERB_GET_CVT_CHAN_COUNT:  r = c->chans; goto done;
            case AC_VERB_SET_AMP_GAIN_MUTE: case AC_VERB_GET_AMP_GAIN_MUTE: goto done;
            }
        } else if (pin) {
            HmlAudioSink k;
            switch (verb) {
            case AC_VERB_GET_CONFIG_DEFAULT:  r = pin->config; goto done;
            case AC_VERB_SET_CONFIG_DEFAULT_BYTES_0: pin->config = (pin->config & ~0xffu) | pay; goto done;
            case AC_VERB_SET_CONFIG_DEFAULT_BYTES_1: pin->config = (pin->config & ~0xff00u) | (pay << 8); goto done;
            case AC_VERB_SET_CONFIG_DEFAULT_BYTES_2: pin->config = (pin->config & ~0xff0000u) | (pay << 16); goto done;
            case AC_VERB_SET_CONFIG_DEFAULT_BYTES_3: pin->config = (pin->config & ~0xff000000u) | (pay << 24); goto done;
            case AC_VERB_GET_PIN_WIDGET_CONTROL: r = pin->pinctl; goto done;
            case AC_VERB_SET_PIN_WIDGET_CONTROL: pin->pinctl = pay; goto done;
            case AC_VERB_GET_CONNECT_LIST:
                for (uint32_t i = pay, sh = 0; i < NCVT && sh < 32; i++, sh += 8) {
                    r |= (NID_CVT + i) << sh;
                }
                goto done;
            case AC_VERB_GET_CONNECT_SEL:     r = pin->conn; goto done;
            case AC_VERB_SET_CONNECT_SEL:     pin->conn = pay < NCVT ? pay : pin->conn; goto done;
            case AC_VERB_GET_UNSOLICITED_RESPONSE: r = pin->unsol; goto done;
            case AC_VERB_SET_UNSOLICITED_ENABLE:   pin->unsol = pay; goto done;
            case AC_VERB_GET_PIN_SENSE:
                r = pin_sense(s, p, pin_dev(s, p), &k);
                goto done;
            case AC_VERB_SET_PIN_SENSE:       goto done;
            case AC_VERB_GET_AMP_GAIN_MUTE:
                r = ((pin->mute >> ((pay & AC_AMP_GET_LEFT) ? 0 : 1)) & 1) ? AC_AMP_MUTE : 0;
                goto done;
            case AC_VERB_SET_AMP_GAIN_MUTE:
                if (pay & AC_AMP_SET_OUTPUT) {
                    uint32_t m = (pay & AC_AMP_MUTE) ? 1 : 0;
                    if (pay & AC_AMP_SET_LEFT) {
                        pin->mute = (pin->mute & ~1u) | m;
                    }
                    if (pay & AC_AMP_SET_RIGHT) {
                        pin->mute = (pin->mute & ~2u) | (m << 1);
                    }
                }
                goto done;
            case AC_VERB_GET_HDMI_DIP_SIZE:
                r = (pay & AC_DIPSIZE_ELD_BUF) ? HML_ELD_BYTES : 32;
                goto done;
            case AC_VERB_GET_HDMI_ELDD:
                if (pay < HML_ELD_BYTES && (pin_sense(s, p, pin_dev(s, p), &k) & AC_PINSENSE_ELDV)) {
                    r = AC_ELDD_ELD_VALID | k.eld[pay];
                }
                goto done;
            case AC_VERB_GET_HDMI_DIP_INDEX:  r = pin->dip_index; goto done;
            case AC_VERB_SET_HDMI_DIP_INDEX:  pin->dip_index = pay; goto done;
            case AC_VERB_GET_HDMI_DIP_DATA:
                r = pin->dip[(pin->dip_index >> 5) & 7][pin->dip_index & 0x1f];
                goto done;
            case AC_VERB_SET_HDMI_DIP_DATA:
                pin->dip[(pin->dip_index >> 5) & 7][pin->dip_index & 0x1f] = pay;
                pin->dip_index = (pin->dip_index & ~0x1fu) | ((pin->dip_index + 1) & 0x1f);
                goto done;
            case AC_VERB_GET_HDMI_DIP_XMIT:   r = pin->dip_xmit; goto done;
            case AC_VERB_SET_HDMI_DIP_XMIT:   pin->dip_xmit = pay; goto done;
            case AC_VERB_GET_HDMI_CP_CTRL:    r = pin->cp; goto done;
            case AC_VERB_SET_HDMI_CP_CTRL:    pin->cp = pay; goto done;
            case AC_VERB_GET_HDMI_CHAN_SLOT:  r = pin->slot[pay & 7]; goto done;
            case AC_VERB_SET_HDMI_CHAN_SLOT:  pin->slot[pay & 7] = pay; goto done;
            case VERB_GET_DEVICE_SEL:         r = pin->dev; goto done;
            case VERB_SET_DEVICE_SEL:         pin->dev = (pay & 0x3f) < 3 ? (pay & 0x3f) : pin->dev; goto done;
            case VERB_GET_DEVICE_LIST:
                for (int d = 0; d < 3 && (s->vendor & INTEL_EN_DP12); d++) {
                    uint32_t sn = pin_sense(s, p, d, &k);
                    r |= (((sn & AC_PINSENSE_PRESENCE) ? 1u : 0) | ((sn & AC_PINSENSE_ELDV) ? 2u : 0)) << (8 * d);
                }
                goto done;
            }
        } else if (nid == NID_AFG && (verb == 0x7FF || verb == AC_VERB_SET_CODEC_RESET)) {
            goto done;
        }
        goto unknown;
    }
done:
    if (s->debug) {
        SAY("nodo 0x%02x verbo 0x%03x dato 0x%04x -> 0x%08x", nid, verb, pay, r);
    }
    hda_codec_response(hda, true, r);
    return;
unknown:
    if (s->debug) {
        SAY("verbo non gestito: nodo 0x%02x verbo 0x%03x dato 0x%04x", nid, verb, pay);
    }
    hda_codec_response(hda, true, 0);
}

static void stream(HDACodecDevice *hda, uint32_t stnr, bool running, bool output)
{
    HmlHdaHdmi *s = HML_HDA_HDMI(hda);
    s->running_real[output * 16 + stnr] = running;
    if (!output) {
        return;
    }
    for (int i = 0; i < NCVT; i++) {
        if (s->cvt[i].stream == stnr && stnr) {
            cvt_set_running(&s->cvt[i], running);
        }
    }
}

static void hdmi_init(HDACodecDevice *hda, Error **errp)
{
    HmlHdaHdmi *s = HML_HDA_HDMI(hda);
    if (!audio_be_check(&s->audio_be, errp)) {
        return;
    }
    s->vendor = INTEL_EN_ALL_PINS;
    for (int p = 0; p < NPIN; p++) {
        s->pin[p].config = 0x18560010 + 0x10 * p;   /* presa digitale HDMI/DP, associazione 1, sequenza p */
    }
    for (int i = 0; i < NCVT; i++) {
        HmlHdaCvt *c = &s->cvt[i];
        c->s = s;
        c->idx = i;
        c->format = AC_FMT_TYPE_PCM | AC_FMT_BITS_16 | (1 << AC_FMT_CHAN_SHIFT);
        parse_fmt(c->format, &c->as);
        c->timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, cvt_timer, c);
        cvt_setup(c);
    }
    s->unsol_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, unsol_timer, s);
    hml_igd_audio_listen(igd_changed, s);
    SAY("codec HDMI %08x all'indirizzo %u: piedini 0x05-0x07 (uscite B-D)", s->vendor_id, hda->cad);
}

static void hdmi_exit(HDACodecDevice *hda)
{
    HmlHdaHdmi *s = HML_HDA_HDMI(hda);
    for (int i = 0; i < NCVT; i++) {
        timer_free(s->cvt[i].timer);
        audio_be_close_out(s->audio_be, s->cvt[i].voice);
    }
    timer_free(s->unsol_timer);
}

static void hdmi_reset(DeviceState *dev)
{
    HmlHdaHdmi *s = HML_HDA_HDMI(dev);
    for (int i = 0; i < NCVT; i++) {
        cvt_set_running(&s->cvt[i], false);
    }
}

static const Property hdmi_properties[] = {
    DEFINE_AUDIO_PROPERTIES(HmlHdaHdmi, audio_be),
    DEFINE_PROP_UINT32("id", HmlHdaHdmi, vendor_id, 0x8086280b),
    DEFINE_PROP_UINT32("debug", HmlHdaHdmi, debug, 0),
};

static const VMStateDescription vmstate_hdmi = {
    .name = TYPE_HML_HDA_HDMI,
    .unmigratable = 1,
};

static void hdmi_class_init(ObjectClass *klass, const void *data)
{
    DeviceClass *dc = DEVICE_CLASS(klass);
    HDACodecDeviceClass *k = HDA_CODEC_DEVICE_CLASS(klass);
    k->init = hdmi_init;
    k->exit = hdmi_exit;
    k->command = command;
    k->stream = stream;
    set_bit(DEVICE_CATEGORY_SOUND, dc->categories);
    device_class_set_legacy_reset(dc, hdmi_reset);
    dc->vmsd = &vmstate_hdmi;
    dc->desc = "codec HDMI/DisplayPort della finta grafica Intel (hml-igd,audio=on), per HackMate-Live";
    device_class_set_props(dc, hdmi_properties);
}

static const TypeInfo hdmi_info = {
    .name = TYPE_HML_HDA_HDMI,
    .parent = TYPE_HDA_CODEC_DEVICE,
    .instance_size = sizeof(HmlHdaHdmi),
    .class_init = hdmi_class_init,
};

/* il controller HDA di QEMU con l'ID del chipset di un PC vero: cambia solo l'ID */
static void pch_class_init(ObjectClass *klass, const void *data)
{
    PCIDeviceClass *k = PCI_DEVICE_CLASS(klass);
    DeviceClass *dc = DEVICE_CLASS(klass);
    const uint32_t *id = data;
    k->device_id = id[0];
    k->revision = id[1];
    dc->desc = "controller HDA di QEMU con l'ID di un chipset Intel vero, per HackMate-Live";
}

static const uint32_t id_a170[2] = { 0xa170, 0x31 };   /* Sunrise Point-H (PC Skylake) */
static const uint32_t id_9d71[2] = { 0x9d71, 0x21 };   /* Sunrise Point-LP (portatili Kaby Lake) */
static const uint32_t id_9dc8[2] = { 0x9dc8, 0x30 };   /* Cannon Point-LP (NUC8) */

static const TypeInfo pch_info[] = {
    { .name = "hml-hda-a170", .parent = "intel-hda", .class_init = pch_class_init, .class_data = id_a170 },
    { .name = "hml-hda-9d71", .parent = "intel-hda", .class_init = pch_class_init, .class_data = id_9d71 },
    { .name = "hml-hda-9dc8", .parent = "intel-hda", .class_init = pch_class_init, .class_data = id_9dc8 },
};

/* l'esca (vedi in alto): solo lo spazio PCI, nessuna BAR. Con vendor= e bar-mb= fa anche da scheda dedicata senza driver
 * (per esempio la Radeon R5 M330 di un portatile, 1002:6660, classe 0x0380): una BAR di memoria da bar-mb MB e una da
 * 256 KiB, tutte e due a 32 bit (sui PC di quegli anni il BIOS le mette sotto i 4 GiB), che rispondono 0. Il registro
 * dice chi le tocca e chi scrive nello spazio PCI (le prime volte): così si vede se macOS o il caricatore la usano. */
typedef struct HmlEsca {
    PCIDevice parent_obj;
    uint32_t device_id, vendor_id, class_id, bar_mb;
    MemoryRegion bar0, bar2;
    int accessi, scritture;
} HmlEsca;

static uint64_t esca_read(void *opaque, hwaddr addr, unsigned size)
{
    HmlEsca *e = opaque;
    if (e->accessi < 20 && ++e->accessi) {
        SAY("esca %04x:%04x: lettura BAR +0x%" PRIx64 " (%u byte)", e->vendor_id, e->device_id, (uint64_t)addr, size);
    }
    return 0;
}

static void esca_write(void *opaque, hwaddr addr, uint64_t val, unsigned size)
{
    HmlEsca *e = opaque;
    if (e->accessi < 20 && ++e->accessi) {
        SAY("esca %04x:%04x: scrittura BAR +0x%" PRIx64 " = 0x%" PRIx64, e->vendor_id, e->device_id, (uint64_t)addr, val);
    }
}

static const MemoryRegionOps esca_ops = {
    .read = esca_read,
    .write = esca_write,
    .endianness = DEVICE_LITTLE_ENDIAN,
    .valid = { .min_access_size = 1, .max_access_size = 4 },
};

static void esca_config_write(PCIDevice *dev, uint32_t addr, uint32_t val, int len)
{
    HmlEsca *e = (HmlEsca *)dev;
    /* le BAR le misura ogni firmware e ogni sistema: si scrivono solo i cambi del registro di comando (memoria, bus
     * master) e le scritture oltre l'intestazione (risparmio energetico, capacità) */
    bool dice = addr >= 0x40 || (addr == PCI_COMMAND && (val & 0xffff) != pci_get_word(dev->config + PCI_COMMAND));
    if (e->bar_mb && dice && e->scritture < 40 && ++e->scritture) {
        SAY("esca %04x:%04x: spazio PCI +0x%02x = 0x%x (%d byte)", e->vendor_id, e->device_id, addr, val, len);
    }
    pci_default_write_config(dev, addr, val, len);
}

static void esca_realize(PCIDevice *dev, Error **errp)
{
    HmlEsca *e = (HmlEsca *)dev;
    pci_config_set_vendor_id(dev->config, e->vendor_id);
    pci_config_set_device_id(dev->config, e->device_id);
    pci_config_set_class(dev->config, e->class_id);
    if (e->bar_mb) {
        memory_region_init_io(&e->bar0, OBJECT(dev), &esca_ops, e, "hml-pci-esca-bar0", (uint64_t)e->bar_mb << 20);
        pci_register_bar(dev, 0, PCI_BASE_ADDRESS_SPACE_MEMORY | PCI_BASE_ADDRESS_MEM_PREFETCH, &e->bar0);
        memory_region_init_io(&e->bar2, OBJECT(dev), &esca_ops, e, "hml-pci-esca-bar2", 256 * 1024);
        pci_register_bar(dev, 2, PCI_BASE_ADDRESS_SPACE_MEMORY, &e->bar2);
        pci_set_byte(dev->config + PCI_INTERRUPT_PIN, 1);
    }
    SAY("esca: %04x:%04x di classe 0x%04x (schermo), %s", e->vendor_id, e->device_id, e->class_id,
        e->bar_mb ? "con le BAR, senza driver" : "senza registri");
}

static const Property esca_properties[] = {
    DEFINE_PROP_UINT32("device-id", HmlEsca, device_id, 0x0bad),   /* un ID che nessun driver conosce («id» è il nome di QEMU) */
    DEFINE_PROP_UINT32("vendor", HmlEsca, vendor_id, 0x8086),
    DEFINE_PROP_UINT32("classe", HmlEsca, class_id, 0x0380),
    DEFINE_PROP_UINT32("bar-mb", HmlEsca, bar_mb, 0),       /* 0 = nessuna BAR, come prima */
};

static void esca_class_init(ObjectClass *klass, const void *data)
{
    PCIDeviceClass *k = PCI_DEVICE_CLASS(klass);
    DeviceClass *dc = DEVICE_CLASS(klass);
    k->vendor_id = 0x8086;
    k->device_id = 0x0bad;
    k->class_id = 0x0380;                         /* PCI_CLASS_DISPLAY_OTHER */
    k->realize = esca_realize;
    k->config_write = esca_config_write;
    dc->desc = "dispositivo PCI di classe schermo, vuoto (prove dell'audio HDMI, scheda dedicata senza driver), per HackMate-Live";
    device_class_set_props(dc, esca_properties);
}

static const TypeInfo esca_info = {
    .name = "hml-pci-esca",
    .parent = TYPE_PCI_DEVICE,
    .instance_size = sizeof(HmlEsca),
    .class_init = esca_class_init,
    .interfaces = (const InterfaceInfo[]) {
        { INTERFACE_CONVENTIONAL_PCI_DEVICE },
        { },
    },
};

static void hml_hda_register_types(void)
{
    type_register_static(&hdmi_info);
    type_register_static(&esca_info);
    for (size_t i = 0; i < ARRAY_SIZE(pch_info); i++) {
        type_register_static(&pch_info[i]);
    }
}

type_init(hml_hda_register_types)
