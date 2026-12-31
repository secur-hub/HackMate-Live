// Cronometro semplice dell'avvio, visto da fuori: avvia un comando e dice dopo quanti secondi compare la prima finestra nuova.
//   conta-finestra SECONDI LARGHEZZA_MIN ALTEZZA_MIN comando [argomenti...]
// Scrive «FINESTRA secondi larghezza altezza proprietario» (o «NIENTE secondi») e lascia acceso il programma.
// Quello che scrive il comando va in /dev/null, o nel file CONTA_USCITA: così chi legge l'uscita di conta-finestra non resta
// ad aspettare wineserver, che la erediterebbe e resta acceso.
// Guarda solo la misura e il proprietario delle finestre sullo schermo (nessuna fotografia, niente titoli).
#import <Foundation/Foundation.h>
#import <CoreGraphics/CoreGraphics.h>
#include <spawn.h>
#include <time.h>
#include <fcntl.h>
extern char **environ;

static double ora(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec + t.tv_nsec / 1e9; }

int main(int c, char **v) { @autoreleasepool {
    if (c < 5) { fprintf(stderr, "uso: conta-finestra SECONDI LARGHEZZA ALTEZZA comando...\n"); return 2; }
    double massimo = atof(v[1]); int lmin = atoi(v[2]), amin = atoi(v[3]);
    NSMutableSet *prima = [NSMutableSet set];
    NSArray *l = CFBridgingRelease(CGWindowListCopyWindowInfo(kCGWindowListOptionAll, kCGNullWindowID));
    for (NSDictionary *d in l) [prima addObject:d[(id)kCGWindowNumber]];
    pid_t p; double t0; posix_spawn_file_actions_t fa; const char *u = getenv("CONTA_USCITA");
    posix_spawn_file_actions_init(&fa);
    posix_spawn_file_actions_addopen(&fa, 0, "/dev/null", O_RDONLY, 0);
    posix_spawn_file_actions_addopen(&fa, 1, u ? u : "/dev/null", O_WRONLY | O_CREAT | O_APPEND, 0644);
    posix_spawn_file_actions_adddup2(&fa, 1, 2);
    t0 = ora();
    if (posix_spawnp(&p, v[4], &fa, NULL, v + 4, environ)) { perror("posix_spawnp"); return 3; }
    while (ora() - t0 < massimo) {
        usleep(20000);
        @autoreleasepool {
            NSArray *w = CFBridgingRelease(CGWindowListCopyWindowInfo(kCGWindowListOptionOnScreenOnly, kCGNullWindowID));
            for (NSDictionary *d in w) {
                if ([prima containsObject:d[(id)kCGWindowNumber]] || [d[(id)kCGWindowLayer] intValue] != 0) continue;
                CGRect r; CGRectMakeWithDictionaryRepresentation((CFDictionaryRef)d[(id)kCGWindowBounds], &r);
                if (r.size.width < lmin || r.size.height < amin || [d[(id)kCGWindowAlpha] doubleValue] <= 0) continue;
                printf("FINESTRA %.2f %.0f %.0f %s\n", ora() - t0, r.size.width, r.size.height, [[d[(id)kCGWindowOwnerName] description] UTF8String]);
                return 0;
            }
        }
    }
    printf("NIENTE %.2f\n", ora() - t0); return 1;
}}
