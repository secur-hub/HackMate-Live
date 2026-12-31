// Cronometro per le prove di avvio (F40b): fa partire un comando e misura quando compare la prima finestra di un programma.
//   orologio REGEX SECONDI -- COMANDO...
// REGEX (senza maiuscole/minuscole) si cerca negli argomenti dei processi che hanno finestre sullo schermo: così si riconosce
// il programma di Windows (per esempio «notepad\+\+\.exe»), non il pannello dell'avviatore. Scrive, in millisecondi dalla partenza
// del comando: «finestra N» (la prima almeno 200x150) e «grande N» (la prima almeno 600x380), oppure «niente» se non arriva.
// Si guarda ogni 50 ms. Niente fotografie, niente titoli: solo posizione e misura delle finestre.
#import <Cocoa/Cocoa.h>
#include <spawn.h>
#include <regex.h>
#include <sys/sysctl.h>
extern char **environ;
static double ora(void) { return [NSProcessInfo processInfo].systemUptime * 1000.0; }
static BOOL giusto(pid_t pid, regex_t *re) {
    int m[3] = { CTL_KERN, KERN_PROCARGS2, pid }; size_t n = 0;
    if (sysctl(m, 3, NULL, &n, NULL, 0) || n < 8) return NO;
    char *b = malloc(n); if (!b) return NO;
    if (sysctl(m, 3, b, &n, NULL, 0)) { free(b); return NO; }
    int quanti; memcpy(&quanti, b, 4); size_t i = 4; while (i < n && b[i]) i++; while (i < n && !b[i]) i++;
    BOOL si = NO;
    for (int k = 0; k < quanti && i < n && !si; k++) { si = regexec(re, b + i, 0, NULL, 0) == 0; i += strnlen(b + i, n - i) + 1; }
    free(b); return si;
}
int main(int argc, char **argv) { @autoreleasepool {
    if (argc < 5 || strcmp(argv[3], "--")) { fputs("orologio REGEX SECONDI -- COMANDO...\n", stderr); return 2; }
    regex_t re; if (regcomp(&re, argv[1], REG_EXTENDED | REG_ICASE | REG_NOSUB)) { fputs("regex sbagliata\n", stderr); return 2; }
    double fine = atof(argv[2]) * 1000.0, t0 = ora(), primo = -1, grande = -1; pid_t c;
    if (posix_spawnp(&c, argv[4], NULL, NULL, argv + 4, environ)) { perror("comando"); return 2; }
    NSMutableDictionary<NSNumber *, NSNumber *> *visti = [NSMutableDictionary new];   // pid -> è del programma?
    while (ora() - t0 < fine && grande < 0) {
        NSArray *l = CFBridgingRelease(CGWindowListCopyWindowInfo(kCGWindowListOptionOnScreenOnly | kCGWindowListExcludeDesktopElements, kCGNullWindowID));
        for (NSDictionary *w in l) {
            if ([w[(id)kCGWindowLayer] intValue] != 0) continue;
            CGRect r; CGRectMakeWithDictionaryRepresentation((CFDictionaryRef)w[(id)kCGWindowBounds], &r);
            if (r.size.width < 200 || r.size.height < 150) continue;
            NSNumber *p = w[(id)kCGWindowOwnerPID]; if (!visti[p]) visti[p] = @(giusto(p.intValue, &re));
            if (![visti[p] boolValue]) continue;
            double t = ora() - t0;
            if (primo < 0) primo = t;
            if (grande < 0 && r.size.width >= 600 && r.size.height >= 380) grande = t;
        }
        usleep(50000);
    }
    int s; waitpid(c, &s, WNOHANG);
    if (primo < 0) { puts("niente"); return 1; }
    printf("finestra %.0f\n", primo); if (grande >= 0) printf("grande %.0f\n", grande); else puts("grande -");
    return 0;
} }
