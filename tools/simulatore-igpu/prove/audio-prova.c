/*
 * audio-prova: nel piccolo Linux di prova (crea-sistema-prova.sh con HML_AUDIO=1), suona 3 secondi di un tono di 1000 Hz
 * (48 kHz, 16 bit, 2 canali, picco 16000) sull'uscita HDMI di ALSA, con le chiamate del kernel e senza librerie.
 *   audio-prova [DISPOSITIVO...]     predefiniti: /dev/snd/pcmC0D3p (HDMI 0) e, se quello non va, D7, D8, D9
 * Scrive una riga per dispositivo: «audio-prova: DISPOSITIVO: OK, N campioni in T s» oppure l'errore.
 * Con hml_specchio=1 fra gli argomenti del kernel, dopo PREPARE mette lo stesso flusso anche sugli altri due convertitori del
 * codec HDMI (0x02-0x04, con /dev/snd/hwC0D2), come fa IOAudioHDA sotto macOS: prova per il codec finto (hml-hda.c).
 *   audio-prova -a [DISPOSITIVO]     uscita analogica (codec Realtek all'indirizzo 0, hml-hda-realtek.c; predefinito
 *                                    /dev/snd/pcmC0D0p): prima scrive i coefficienti 7 e 0x10 del nodo 0x20 (/dev/snd/hwC0D0) e
 *                                    i comandi del mixer di ALSA, poi accende tutti i «Playback Switch» e porta i «Playback
 *                                    Volume» al massimo (0 dB sui DAC Realtek) (come farebbe alsactl), poi suona.
 */
#include <errno.h>
#include <fcntl.h>
#include <math.h>
#include <stdio.h>
#include <string.h>
#include <sys/ioctl.h>
#include <time.h>
#include <unistd.h>
#include <sound/asound.h>

struct hda_verb_ioctl {
    unsigned int verb, res;
};
#define HDA_IOCTL_VERB_WRITE _IOWR('H', 0x11, struct hda_verb_ioctl)

#define RATE 48000

static unsigned verb(int fd, unsigned nid, unsigned v, unsigned p)
{
    struct hda_verb_ioctl x = { .verb = (nid << 24) | (v << 8) | p };
    return ioctl(fd, HDA_IOCTL_VERB_WRITE, &x) < 0 ? ~0u : x.res;
}

/* lo stesso flusso su tutti e tre i convertitori del codec HDMI */
static void specchio(void)
{
    char c[512] = "";
    FILE *f = fopen("/proc/cmdline", "r");
    if (!f || !fgets(c, sizeof(c), f) || !strstr(c, "hml_specchio=1")) {
        if (f) {
            fclose(f);
        }
        return;
    }
    fclose(f);
    int fd = open("/dev/snd/hwC0D2", O_RDWR);
    if (fd < 0) {
        printf("audio-prova: specchio: /dev/snd/hwC0D2 non si apre (%s)\n", strerror(errno));
        return;
    }
    unsigned st = 0, fmt = 0, from = 0;
    for (unsigned n = 2; n <= 4 && !from; n++) {
        unsigned v = verb(fd, n, 0xF06, 0);
        if (v != ~0u && (v >> 4) & 0xF) {
            st = v & 0xFF;
            fmt = verb(fd, n, 0xA00, 0) & 0xFFFF;
            from = n;
        }
    }
    for (unsigned n = 2; n <= 4 && from; n++) {
        if (n != from) {
            verb(fd, n, 0x200 | (fmt >> 8), fmt & 0xFF);      /* formato (16 bit: il byte alto va nel verbo) */
            verb(fd, n, 0x706, st);                         /* flusso e canale */
        }
    }
    printf("audio-prova: specchio: flusso %u del convertitore 0x%02x anche sugli altri due\n", st >> 4, from);
    close(fd);
}
#define SECONDS 3

/* coefficiente idx del nodo 0x20 del codec all'indirizzo 0 (verbi Realtek 0x5 indice, 0xC lettura) */
static void coef_say(unsigned idx)
{
    int fd = open("/dev/snd/hwC0D0", O_RDWR);
    if (fd < 0) {
        printf("audio-prova: /dev/snd/hwC0D0 non si apre (%s)\n", strerror(errno));
        return;
    }
    verb(fd, 0x20, 0x500 | (idx >> 8), idx & 0xFF);
    unsigned v = verb(fd, 0x20, 0xC00, 0);
    printf("audio-prova: coefficiente 0x%02x del codec 0: 0x%04x\n", idx, v & 0xFFFF);
    close(fd);
}

/* i comandi del mixer della scheda 0: li scrive e accende le uscite (switch accesi, volumi al massimo) */
static void mixer_up(void)
{
    int fd = open("/dev/snd/controlC0", O_RDWR);
    if (fd < 0) {
        printf("audio-prova: /dev/snd/controlC0 non si apre (%s)\n", strerror(errno));
        return;
    }
    static struct snd_ctl_elem_id ids[256];
    struct snd_ctl_elem_list l = { .space = 256, .pids = ids };
    if (ioctl(fd, SNDRV_CTL_IOCTL_ELEM_LIST, &l) < 0) {
        printf("audio-prova: elenco del mixer rifiutato (%s)\n", strerror(errno));
        close(fd);
        return;
    }
    for (unsigned i = 0; i < l.used; i++) {
        struct snd_ctl_elem_info in = { .id = ids[i] };
        struct snd_ctl_elem_value v = { .id = ids[i] };
        const char *name = (const char *)ids[i].name;
        if (ioctl(fd, SNDRV_CTL_IOCTL_ELEM_INFO, &in) < 0 || ioctl(fd, SNDRV_CTL_IOCTL_ELEM_READ, &v) < 0) {
            continue;
        }
        if (!strstr(name, "Playback") || (in.type != SNDRV_CTL_ELEM_TYPE_BOOLEAN && in.type != SNDRV_CTL_ELEM_TYPE_INTEGER)) {
            continue;
        }
        long before = v.value.integer.value[0], want;
        if (in.type == SNDRV_CTL_ELEM_TYPE_BOOLEAN) {
            want = 1;
        } else {
            want = in.value.integer.max;            /* sui DAC Realtek il massimo è 0 dB */
        }
        for (unsigned c = 0; c < in.count && c < 128; c++) {
            v.value.integer.value[c] = want;
        }
        int ok = ioctl(fd, SNDRV_CTL_IOCTL_ELEM_WRITE, &v) >= 0;
        printf("audio-prova: mixer «%s»: %ld -> %ld%s\n", name, before, want, ok ? "" : " (rifiutato)");
    }
    close(fd);
}

static void mask_only(struct snd_pcm_hw_params *p, int var, unsigned v)
{
    struct snd_mask *m = &p->masks[var - SNDRV_PCM_HW_PARAM_FIRST_MASK];
    memset(m, 0, sizeof(*m));
    m->bits[v >> 5] |= 1u << (v & 31);
}

static void interval(struct snd_pcm_hw_params *p, int var, unsigned min, unsigned max)
{
    struct snd_interval *i = &p->intervals[var - SNDRV_PCM_HW_PARAM_FIRST_INTERVAL];
    i->min = min;
    i->max = max;
    i->openmin = i->openmax = 0;
    i->integer = 1;
    i->empty = 0;
}

static int play(const char *dev)
{
    static short buf[RATE * SECONDS * 2];
    for (int i = 0; i < RATE * SECONDS; i++) {
        short v = (short)(16000 * sin(2 * M_PI * 1000 * i / RATE));
        buf[2 * i] = buf[2 * i + 1] = v;
    }
    int fd = open(dev, O_WRONLY);
    if (fd < 0) {
        printf("audio-prova: %s: non si apre (%s)\n", dev, strerror(errno));
        return 1;
    }
    struct snd_pcm_hw_params p;
    memset(&p, 0, sizeof(p));
    for (int m = 0; m <= SNDRV_PCM_HW_PARAM_LAST_MASK - SNDRV_PCM_HW_PARAM_FIRST_MASK; m++) {
        memset(&p.masks[m], 0xff, sizeof(p.masks[m]));
    }
    for (int i = 0; i <= SNDRV_PCM_HW_PARAM_LAST_INTERVAL - SNDRV_PCM_HW_PARAM_FIRST_INTERVAL; i++) {
        p.intervals[i].max = ~0u;
    }
    p.rmask = ~0u;
    mask_only(&p, SNDRV_PCM_HW_PARAM_ACCESS, SNDRV_PCM_ACCESS_RW_INTERLEAVED);
    mask_only(&p, SNDRV_PCM_HW_PARAM_FORMAT, SNDRV_PCM_FORMAT_S16_LE);
    mask_only(&p, SNDRV_PCM_HW_PARAM_SUBFORMAT, SNDRV_PCM_SUBFORMAT_STD);
    interval(&p, SNDRV_PCM_HW_PARAM_CHANNELS, 2, 2);
    interval(&p, SNDRV_PCM_HW_PARAM_RATE, RATE, RATE);
    interval(&p, SNDRV_PCM_HW_PARAM_PERIOD_SIZE, 1024, 1024);
    if (ioctl(fd, SNDRV_PCM_IOCTL_HW_PARAMS, &p) < 0) {
        printf("audio-prova: %s: HW_PARAMS rifiutato (%s)\n", dev, strerror(errno));
        close(fd);
        return 1;
    }
    if (ioctl(fd, SNDRV_PCM_IOCTL_PREPARE) < 0) {
        printf("audio-prova: %s: PREPARE rifiutato (%s)\n", dev, strerror(errno));
        close(fd);
        return 1;
    }
    specchio();
    struct timespec t0, t1;
    clock_gettime(CLOCK_MONOTONIC, &t0);
    long done = 0;
    while (done < RATE * SECONDS) {
        struct snd_xferi x = { .buf = buf + 2 * done, .frames = RATE * SECONDS - done };
        if (ioctl(fd, SNDRV_PCM_IOCTL_WRITEI_FRAMES, &x) < 0) {
            if (errno == EPIPE) {                       /* vuoto: si riparte */
                ioctl(fd, SNDRV_PCM_IOCTL_PREPARE);
                continue;
            }
            printf("audio-prova: %s: scrittura fallita dopo %ld campioni (%s)\n", dev, done, strerror(errno));
            close(fd);
            return 1;
        }
        done += x.result;
    }
    ioctl(fd, SNDRV_PCM_IOCTL_DRAIN);
    clock_gettime(CLOCK_MONOTONIC, &t1);
    printf("audio-prova: %s: OK, %ld campioni in %.1f s\n", dev, done,
           (t1.tv_sec - t0.tv_sec) + (t1.tv_nsec - t0.tv_nsec) / 1e9);
    close(fd);
    return 0;
}

int main(int argc, char **argv)
{
    static const char *def[] = { "/dev/snd/pcmC0D3p", "/dev/snd/pcmC0D7p", "/dev/snd/pcmC0D8p", "/dev/snd/pcmC0D9p" };
    setvbuf(stdout, NULL, _IONBF, 0);
    if (argc > 1 && !strcmp(argv[1], "-a")) {
        const char *dev = argc > 2 ? argv[2] : "/dev/snd/pcmC0D0p";
        coef_say(7);
        coef_say(0x10);                         /* F22: quello dell'ALC235 (bit 9) */
        mixer_up();
        int bad = play(dev);
        coef_say(7);
        coef_say(0x10);
        return bad;
    }
    if (argc > 1) {
        int bad = 0;
        for (int i = 1; i < argc; i++) {
            bad |= play(argv[i]);
        }
        return bad;
    }
    for (unsigned i = 0; i < sizeof(def) / sizeof(def[0]); i++) {
        if (access(def[i], F_OK) == 0 && play(def[i]) == 0) {
            return 0;
        }
    }
    printf("audio-prova: nessuna uscita HDMI ha suonato\n");
    return 1;
}
