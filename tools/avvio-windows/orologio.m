// Orologio del banco di prova dell'avvio (tools/avvio-windows). Guarda da fuori, come l'app «Programmi Windows»:
// i processi di Wine si riconoscono dalla variabile WINEPREFIX con cui sono partiti, le finestre da CGWindowList
// (sullo schermo, più grandi di 40x40, come finestre(di:) in Motore.swift). Niente titoli, niente immagini salvate:
// le fotografie servono solo a contare le scritte (Vision) e si cancellano subito.
//
//   orologio misura PREFISSO LIMITE_S TESTI DOPO_S USCITA -- comando argomenti...
//       fa partire il comando (con l'uscita in USCITA, o /dev/null se «-») e misura, in millisecondi dalla partenza:
//         finestra   la prima finestra di un processo del prefisso, sullo schermo, più grande di 40x40 (la regola dell'app;
//                    non conta quella di wineboot, che dice che il prefisso si sta preparando)
//         grande     la prima finestra di almeno 320x200 (di solito la finestra principale, a volte la schermata d'avvio)
//         disegnata  il primo momento in cui nella finestra più grande si leggono almeno TESTI scritte (0 = non si guarda)
//         quieta     dopo la finestra, l'inizio del primo secondo in cui tutti i processi del prefisso insieme usano
//                    meno di un decimo di processore (wineserver compreso)
//       smette quando ha tutto, o DOPO_S secondi dopo la finestra, o dopo LIMITE_S. Scrive una riga JSON.
//   orologio chiudi PREFISSO [tutti|NOME]  chiude i programmi del prefisso (SIGTERM, poi SIGKILL); senza niente lascia
//                                      accesi wineserver e i servizi di Wine (services, explorer, winedevice...);
//                                      con NOME chiude solo i processi il cui comando contiene NOME
//   orologio processi PREFISSO         i processi del prefisso: pid, secondi di processore, comando
//   orologio finestre                  le finestre sullo schermo: proprietario, livello, misure (mai i titoli)
#import <Foundation/Foundation.h>
#import <CoreGraphics/CoreGraphics.h>
#import <Vision/Vision.h>
#include <libproc.h>
#include <sys/sysctl.h>
#include <spawn.h>
#include <signal.h>
#include <fcntl.h>
#include <mach/mach_time.h>
#include <sys/time.h>

extern char **environ;
static mach_timebase_info_data_t tb;
static double ora(void) { return (double)mach_absolute_time() * tb.numer / tb.denom / 1e6; }   // millisecondi

typedef struct { int del_prefisso; char comando[512]; uint64_t inizio; double letto; } Info;
static NSMutableDictionary<NSNumber *, NSValue *> *visti;

static uint64_t adesso_us(void) { struct timeval t; gettimeofday(&t, NULL); return (uint64_t)t.tv_sec * 1000000 + t.tv_usec; }
static uint64_t inizio_di(pid_t p) {
    struct proc_bsdinfo b; if (proc_pidinfo(p, PROC_PIDTBSDINFO, 0, &b, sizeof b) != sizeof b) return 0;
    return (uint64_t)b.pbi_start_tvsec * 1000000 + b.pbi_start_tvusec;
}
// Legge argomenti e variabili di un processo (KERN_PROCARGS2), come variabiliDi() dell'app.
static Info leggi(pid_t p, const char *prefisso) {
    Info r; memset(&r, 0, sizeof r); r.inizio = inizio_di(p);
    int m[3] = {CTL_KERN, KERN_PROCARGS2, p}; size_t n = 0;
    if (sysctl(m, 3, NULL, &n, NULL, 0) || n < 8) return r;
    char *b = malloc(n); if (!b) return r;
    if (sysctl(m, 3, b, &n, NULL, 0) || n < 8) { free(b); return r; }
    int argc; memcpy(&argc, b, sizeof argc); char *c = b + sizeof(int), *e = b + n;
    c += strnlen(c, e - c); while (c < e && !*c) c++;
    for (int i = 0; i < argc && c < e; i++) {
        size_t l = strnlen(c, e - c), u = strlen(r.comando);
        if (u + l + 2 < sizeof r.comando) { if (u) strcat(r.comando, " "); strncat(r.comando, c, l); }
        c += l + 1;
    }
    // le variabili: come variabiliDi() dell'app si guardano tutte le stringhe del blocco, senza fidarsi di argc, perché Wine
    // riscrive gli argomenti (il nome che si vede in ps) e la prima WINEPREFIX= che si trova è quella giusta
    size_t lp = strlen(prefisso);
    for (char *x = b + sizeof(int); x < e; ) {
        size_t l = strnlen(x, e - x);
        if (l > 11 && !strncmp(x, "WINEPREFIX=", 11)) { r.del_prefisso = l == 11 + lp && !strncmp(x + 11, prefisso, lp); break; }
        x += l + 1;
    }
    free(b); return r;
}
// I processi del prefisso, con il loro comando. La lettura si ricorda per pid e ora di partenza.
static NSDictionary<NSNumber *, NSString *> *processi(const char *prefisso) {
    static pid_t l[16384]; int n = proc_listallpids(l, sizeof l) ; NSMutableDictionary *d = [NSMutableDictionary dictionary];
    if (!visti) visti = [NSMutableDictionary dictionary];
    for (int i = 0; i < n; i++) {
        pid_t p = l[i]; if (p <= 1 || p == getpid()) continue;
        NSValue *v = visti[@(p)]; Info x;
        if (v) { [v getValue:&x]; if (x.inizio != inizio_di(p)) v = nil; }
        // chi non era del prefisso si rilegge ogni mezzo secondo se è partito da meno di due minuti: con exec (env, il
        // caricatore di Wine) il pid e l'ora di partenza restano, ma cambiano comando e variabili
        if (v && !x.del_prefisso && ora() - x.letto > 500 && adesso_us() - x.inizio < 120000000ULL) v = nil;
        if (!v) { x = leggi(p, prefisso); x.letto = ora(); visti[@(p)] = [NSValue valueWithBytes:&x objCType:@encode(Info)]; }
        if (x.del_prefisso) d[@(p)] = @(x.comando);
    }
    return d;
}
static double cpu_ms(pid_t p) {
    struct proc_taskinfo t; if (proc_pidinfo(p, PROC_PIDTASKINFO, 0, &t, sizeof t) != sizeof t) return -1;
    double u = (double)(t.pti_total_user + t.pti_total_system);
#if defined(__arm64__)
    u = u * tb.numer / tb.denom;   // su Apple Silicon sono tick di mach_absolute_time
#endif
    return u / 1e6;
}
static BOOL di_sistema(NSString *c) {
    for (NSString *s in @[@"wineserver", @"services.exe", @"winedevice.exe", @"plugplay.exe", @"svchost.exe", @"rpcss.exe", @"explorer.exe", @"lsass.exe"])
        if ([c.lowercaseString containsString:s]) return YES;
    return NO;
}
static NSArray *schermo(void) {
    return CFBridgingRelease(CGWindowListCopyWindowInfo(kCGWindowListOptionOnScreenOnly | kCGWindowListExcludeDesktopElements, kCGNullWindowID)) ?: @[];
}
// Quante scritte si leggono nella finestra numero n (fotografia cancellata subito).
static int scritte(unsigned n) {
    NSString *png = [NSTemporaryDirectory() stringByAppendingPathComponent:[NSString stringWithFormat:@"orologio-%d.png", getpid()]];
    NSTask *t = [NSTask new]; t.executableURL = [NSURL fileURLWithPath:@"/usr/sbin/screencapture"];
    t.arguments = @[@"-x", @"-o", [NSString stringWithFormat:@"-l%u", n], png];
    if (![t launchAndReturnError:NULL]) return -1;
    [t waitUntilExit];
    NSData *d = [NSData dataWithContentsOfFile:png]; [NSFileManager.defaultManager removeItemAtPath:png error:NULL];
    if (!d) return -1;
    VNRecognizeTextRequest *r = [VNRecognizeTextRequest new]; r.recognitionLevel = VNRequestTextRecognitionLevelFast; r.usesLanguageCorrection = NO;
    if (![[[VNImageRequestHandler alloc] initWithData:d options:@{}] performRequests:@[r] error:NULL]) return -1;
    int k = 0; for (VNRecognizedTextObservation *o in r.results) if ([o topCandidates:1].firstObject.confidence > 0.3) k++;
    return k;
}

static int misura(int argc, char **argv) {
    if (argc < 8) return 2;
    const char *prefisso = argv[2]; double limite = atof(argv[3]) * 1000, dopo = atof(argv[5]) * 1000; int testi = atoi(argv[4]);
    const char *fuori = argv[6]; int k = 7; if (strcmp(argv[k], "--")) return 2; k++;
    posix_spawn_file_actions_t fa; posix_spawn_file_actions_init(&fa);
    posix_spawn_file_actions_addopen(&fa, 0, "/dev/null", O_RDONLY, 0);
    const char *u = strcmp(fuori, "-") ? fuori : "/dev/null";
    posix_spawn_file_actions_addopen(&fa, 1, u, O_WRONLY | O_CREAT | O_APPEND, 0644);
    posix_spawn_file_actions_adddup2(&fa, 1, 2);
    pid_t figlio; double t0 = ora();
    if (posix_spawnp(&figlio, argv[k], &fa, NULL, argv + k, environ)) { printf("{\"esito\":\"non parte\"}\n"); return 1; }
    __block double t_finestra = -1, t_grande = -1, t_disegnata = -1, t_quieta = -1; __block int n_scritte = -1, max_scritte = -1;
    double w_w = 0, w_h = 0; int w_livello = 0; char w_chi[128] = "";
    int figlio_finito = 0, codice = -1, max_proc = 0; double visto_vuoto = -1; BOOL mai_visti = YES;
    NSMutableArray *storia = [NSMutableArray array];   // [t, cpu totale]
    NSMutableDictionary<NSNumber *, NSNumber *> *cpu_prima = [NSMutableDictionary dictionary]; double cpu_tot = 0;
    __block BOOL leggendo = NO; __block unsigned da_leggere = 0; double ultima_lettura = -1e9, ultimo_cpu = -1e9;
    dispatch_queue_t q = dispatch_queue_create("leggi", DISPATCH_QUEUE_SERIAL);
    NSMutableSet *nomi = [NSMutableSet set];
    for (;;) {
        double t = ora() - t0;
        if (!figlio_finito) { int s; if (waitpid(figlio, &s, WNOHANG) == figlio) { figlio_finito = 1; codice = WIFEXITED(s) ? WEXITSTATUS(s) : 128 + WTERMSIG(s); } }
        NSDictionary *p = processi(prefisso);
        if (p.count) { mai_visti = NO; visto_vuoto = -1; if ((int)p.count > max_proc) max_proc = (int)p.count; for (NSString *c in p.allValues) [nomi addObject:c.lastPathComponent]; }
        else if (!mai_visti && visto_vuoto < 0) visto_vuoto = t;
        // finestre dei processi del prefisso
        double area = 0; unsigned grande_n = 0;
        for (NSDictionary *w in schermo()) {
            NSNumber *pid = w[(id)kCGWindowOwnerPID]; if (!pid || !p[pid]) continue;
            if ([[p[pid] lowercaseString] containsString:@"wineboot"]) continue;   // la finestrella «aggiorno il prefisso» di Wine non è il programma
            CGRect r; if (!CGRectMakeWithDictionaryRepresentation((__bridge CFDictionaryRef)w[(id)kCGWindowBounds], &r)) continue;
            if (r.size.width <= 40 || r.size.height <= 40) continue;
            if (t_finestra < 0) { t_finestra = t; w_w = r.size.width; w_h = r.size.height; w_livello = [w[(id)kCGWindowLayer] intValue]; snprintf(w_chi, sizeof w_chi, "%s", [w[(id)kCGWindowOwnerName] UTF8String] ?: "?"); }
            if (t_grande < 0 && r.size.width >= 320 && r.size.height >= 200) t_grande = t;
            if (r.size.width * r.size.height > area) { area = r.size.width * r.size.height; grande_n = [w[(id)kCGWindowNumber] unsignedIntValue]; }
        }
        // le scritte, in un filo a parte: la lettura dura qualche decimo di secondo
        if (testi > 0 && t_disegnata < 0 && grande_n && !leggendo && t - ultima_lettura >= 400) {
            leggendo = YES; da_leggere = grande_n; ultima_lettura = t; double quando = t;
            dispatch_async(q, ^{ int s = scritte(da_leggere); n_scritte = s; if (s > max_scritte) max_scritte = s; if (s >= testi && t_disegnata < 0) t_disegnata = quando; leggendo = NO; });
        }
        // il processore usato da tutti i processi del prefisso, ogni decimo di secondo
        if (t - ultimo_cpu >= 100) {
            ultimo_cpu = t; NSMutableDictionary *ora_cpu = [NSMutableDictionary dictionary];
            for (NSNumber *pid in p) { double c = cpu_ms(pid.intValue); if (c < 0) continue; ora_cpu[pid] = @(c); NSNumber *v = cpu_prima[pid]; cpu_tot += v ? fmax(0, c - v.doubleValue) : c; }
            cpu_prima = ora_cpu; [storia addObject:@[@(t), @(cpu_tot)]];
            if (t_finestra >= 0 && t_quieta < 0) {
                for (NSArray *s in storia) {   // il punto di un secondo fa
                    double ts = [s[0] doubleValue]; if (ts < t_finestra - 1000 || ts < t - 1000) continue;
                    if (t - ts >= 950 && cpu_tot - [s[1] doubleValue] < 0.1 * (t - ts)) t_quieta = fmax(ts, t_finestra);
                    break;
                }
            }
        }
        BOOL tutto = t_finestra >= 0 && t_quieta >= 0 && (testi <= 0 || t_disegnata >= 0);
        if (tutto || t > limite || (t_finestra >= 0 && t - t_finestra > dopo)) break;
        if (visto_vuoto >= 0 && t - visto_vuoto > 8000 && figlio_finito) break;   // tutto chiuso da 8 s (l'app fa partire prima strumento.exe): non verrà più niente
        if (mai_visti && figlio_finito && codice != 0 && t > 5000) break;          // il comando non è partito
        usleep(25000);
    }
    dispatch_sync(q, ^{});
    if (t_finestra < 0) {   // per capire perché: chi ha finestre e chi è del prefisso (sull'errore, non nella riga JSON)
        NSDictionary *p = processi(prefisso);
        for (NSNumber *pid in p) fprintf(stderr, "diagnosi: del prefisso %d %s\n", pid.intValue, [p[pid] UTF8String]);
        for (NSDictionary *w in schermo()) { CGRect r; CGRectMakeWithDictionaryRepresentation((__bridge CFDictionaryRef)w[(id)kCGWindowBounds], &r);
            fprintf(stderr, "diagnosi: finestra di %d %s livello %d %.0fx%.0f\n", [w[(id)kCGWindowOwnerPID] intValue], [w[(id)kCGWindowOwnerName] UTF8String] ?: "?", [w[(id)kCGWindowLayer] intValue], r.size.width, r.size.height); }
    }
    double t_fine = ora() - t0;
    NSString *esito = t_finestra >= 0 ? @"ok" : (mai_visti ? @"nessun processo" : (visto_vuoto >= 0 ? @"chiuso senza finestra" : @"nessuna finestra"));
    NSMutableDictionary *j = [@{ @"esito": esito, @"finestra_ms": t_finestra >= 0 ? @(round(t_finestra)) : NSNull.null,
        @"grande_ms": t_grande >= 0 ? @(round(t_grande)) : NSNull.null, @"disegnata_ms": t_disegnata >= 0 ? @(round(t_disegnata)) : NSNull.null,
        @"quieta_ms": t_quieta >= 0 ? @(round(t_quieta)) : NSNull.null, @"scritte": @(n_scritte), @"scritte_max": @(max_scritte),
        @"cpu_ms": @(round(cpu_tot)), @"processi_max": @(max_proc), @"durata_ms": @(round(t_fine)),
        @"comando_finito": @(figlio_finito), @"comando_codice": @(codice), @"programmi": [[nomi allObjects] sortedArrayUsingSelector:@selector(compare:)] } mutableCopy];
    if (t_finestra >= 0) j[@"prima_finestra"] = @{ @"w": @(w_w), @"h": @(w_h), @"livello": @(w_livello), @"proprietario": @(w_chi) };
    NSData *d = [NSJSONSerialization dataWithJSONObject:j options:NSJSONWritingSortedKeys error:NULL];
    fwrite(d.bytes, 1, d.length, stdout); putchar('\n');
    return t_finestra >= 0 ? 0 : 1;
}

int main(int argc, char **argv) { @autoreleasepool {
    mach_timebase_info(&tb);
    if (argc < 2) return 2;
    if (!strcmp(argv[1], "misura")) return misura(argc, argv);
    if (!strcmp(argv[1], "finestre")) {
        for (NSDictionary *w in schermo()) { CGRect r; CGRectMakeWithDictionaryRepresentation((__bridge CFDictionaryRef)w[(id)kCGWindowBounds], &r);
            printf("%s livello %d %.0fx%.0f\n", [w[(id)kCGWindowOwnerName] UTF8String] ?: "?", [w[(id)kCGWindowLayer] intValue], r.size.width, r.size.height); }
        return 0;
    }
    if (argc < 3) return 2;
    NSDictionary *p = processi(argv[2]);
    if (!strcmp(argv[1], "processi")) {
        for (NSNumber *pid in [p.allKeys sortedArrayUsingSelector:@selector(compare:)]) printf("%6d %8.2f s  %s\n", pid.intValue, cpu_ms(pid.intValue) / 1000, [p[pid] UTF8String]);
        return 0;
    }
    if (!strcmp(argv[1], "chiudi")) {
        BOOL tutti = argc > 3 && !strcmp(argv[3], "tutti"); NSString *nome = argc > 3 && !tutti ? @(argv[3]).lowercaseString : nil; NSMutableArray *l = [NSMutableArray array];
        for (NSNumber *pid in p) if (nome ? [[p[pid] lowercaseString] containsString:nome] : (tutti || !di_sistema(p[pid]))) [l addObject:pid];
        for (NSNumber *pid in l) kill(pid.intValue, SIGTERM);
        for (int i = 0; i < 30; i++) { BOOL vivo = NO; for (NSNumber *pid in l) if (kill(pid.intValue, 0) == 0) vivo = YES; if (!vivo) break; usleep(100000); }
        for (NSNumber *pid in l) kill(pid.intValue, SIGKILL);
        printf("chiusi %lu\n", (unsigned long)l.count); return 0;
    }
    return 2;
} }
