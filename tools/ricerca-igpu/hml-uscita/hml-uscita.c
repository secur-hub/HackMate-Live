/* hml-uscita: le uscite audio di Core Audio e quella in uso (prove dell'audio, A22/H3).
 *   hml-uscita          elenca i dispositivi con un'uscita: numero, nome, «*» per quello in uso
 *   hml-uscita NUMERO   lo mette come uscita in uso (e come uscita dei suoni di sistema)
 * Serve a far suonare afplay, che usa sempre l'uscita in uso, su ogni uscita una per volta. Scritto da noi; si collega a
 * CoreAudio, CoreFoundation e libSystem tramite le descrizioni testuali della cartella stub: nessun file Apple per costruirlo. */
typedef unsigned int UInt32;
typedef int OSStatus;
typedef long CFIndex;
typedef const void *CFStringRef;
typedef struct { UInt32 sel, scope, elem; } Indirizzo;

extern OSStatus AudioObjectGetPropertyDataSize(UInt32 obj, const Indirizzo *a, UInt32 qs, const void *q, UInt32 *size);
extern OSStatus AudioObjectGetPropertyData(UInt32 obj, const Indirizzo *a, UInt32 qs, const void *q, UInt32 *size, void *out);
extern OSStatus AudioObjectSetPropertyData(UInt32 obj, const Indirizzo *a, UInt32 qs, const void *q, UInt32 size, const void *in);
extern unsigned char CFStringGetCString(CFStringRef s, char *buf, CFIndex size, UInt32 enc);
extern void CFRelease(const void *p);
extern int printf(const char *, ...);
extern int atoi(const char *);

#define Q(a, b, c, d) ((UInt32)(a) << 24 | (UInt32)(b) << 16 | (UInt32)(c) << 8 | (UInt32)(d))
#define SISTEMA 1u                    /* kAudioObjectSystemObject */
#define GLOB Q('g', 'l', 'o', 'b')
#define OUTP Q('o', 'u', 't', 'p')

static UInt32 in_uso(void)
{
    Indirizzo a = { Q('d', 'O', 'u', 't'), GLOB, 0 };
    UInt32 id = 0, n = sizeof id;
    AudioObjectGetPropertyData(SISTEMA, &a, 0, 0, &n, &id);
    return id;
}

int main(int argc, char **argv)
{
    Indirizzo a = { Q('d', 'e', 'v', '#'), GLOB, 0 };
    UInt32 n = 0, ids[64];
    if (AudioObjectGetPropertyDataSize(SISTEMA, &a, 0, 0, &n) || n > sizeof ids) {
        printf("dispositivi: nessuno (o troppi)\n");
        return 1;
    }
    AudioObjectGetPropertyData(SISTEMA, &a, 0, 0, &n, ids);
    if (argc > 1) {
        UInt32 id = (UInt32)atoi(argv[1]);
        Indirizzo d = { Q('d', 'O', 'u', 't'), GLOB, 0 }, s = { Q('s', 'O', 'u', 't'), GLOB, 0 };
        OSStatus e1 = AudioObjectSetPropertyData(SISTEMA, &d, 0, 0, sizeof id, &id);
        OSStatus e2 = AudioObjectSetPropertyData(SISTEMA, &s, 0, 0, sizeof id, &id);
        printf("uscita in uso: %u (risposte %d %d, ora %u)\n", id, e1, e2, in_uso());
        return e1 != 0;
    }
    UInt32 cur = in_uso();
    for (UInt32 i = 0; i < n / sizeof(UInt32); i++) {
        Indirizzo st = { Q('s', 't', 'm', '#'), OUTP, 0 }, nm = { Q('l', 'n', 'a', 'm'), GLOB, 0 };
        UInt32 sz = 0;
        if (AudioObjectGetPropertyDataSize(ids[i], &st, 0, 0, &sz) || !sz)
            continue;                 /* solo ingressi */
        CFStringRef s = 0;
        char nome[256] = "?";
        UInt32 k = sizeof s;
        if (!AudioObjectGetPropertyData(ids[i], &nm, 0, 0, &k, &s) && s) {
            CFStringGetCString(s, nome, sizeof nome, 0x08000100);
            CFRelease(s);
        }
        printf("uscita %u%s %s\n", ids[i], ids[i] == cur ? " *" : "", nome);
    }
    return 0;
}
