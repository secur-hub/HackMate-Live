// Apri DMG: su macOS 27 con Anathema fino alla 0.1.2 i file .dmg non si aprono (errore 150, manca la quarantena vera).
// diskutil di Apple però monta anche un'immagine letta da un indirizzo web: qui dentro c'è un piccolo server che risponde
// solo su 127.0.0.1, in sola lettura, con un nome a caso per ogni file. L'app resta accesa finché un disco è montato.
#import <Cocoa/Cocoa.h>
#import <UniformTypeIdentifiers/UniformTypeIdentifiers.h>
#include <arpa/inet.h>
#include <fcntl.h>
#include <netinet/in.h>
#include <sys/mount.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <stdatomic.h>
#include <unistd.h>

@interface Immagine : NSObject
@property NSString *percorso, *gettone, *disco, *volume; @property int fd; @property off_t lunga;
@end
@implementation Immagine
- (void)dealloc { if (_fd >= 0) close(_fd); }
@end

static NSMutableDictionary<NSString *, Immagine *> *servite;   // per gettone; sempre sotto @synchronized
static int porta;

static BOOL manda(int c, const void *d, size_t n) {
    for (const char *p = d; n;) { ssize_t k = send(c, p, n, 0); if (k <= 0) return NO; p += k; n -= (size_t)k; }
    return YES;
}
static void rispondi(int c) {
    char r[8192]; size_t n = 0;
    struct timeval t = { 120, 0 }; setsockopt(c, SOL_SOCKET, SO_RCVTIMEO, &t, sizeof t);
    int si = 1; setsockopt(c, SOL_SOCKET, SO_NOSIGPIPE, &si, sizeof si);
    char *buf = malloc(1 << 18);
    for (;;) {
        char *fine; r[n] = 0;
        while (!(fine = strstr(r, "\r\n\r\n"))) {
            if (n >= sizeof r - 1) goto via;
            ssize_t k = recv(c, r + n, sizeof r - 1 - n, 0); if (k <= 0) goto via;
            n += (size_t)k; r[n] = 0;
        }
        size_t testa = (size_t)(fine - r) + 4; *fine = 0;
        BOOL get = !strncmp(r, "GET /", 5), head = !strncmp(r, "HEAD /", 6);
        char nome[64] = ""; if (get || head) sscanf(strchr(r, '/') + 1, "%63[A-Za-z0-9-]", nome);
        Immagine *m; @synchronized (servite) { m = servite[@(nome)]; }
        if (!m) { const char *no = "HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"; manda(c, no, strlen(no)); goto via; }
        off_t a = 0, b = m.lunga - 1; BOOL parte = NO; char *g = strcasestr(r, "\r\nRange:");
        if (g) { long long x, y; g = strstr(g, "bytes="); 
            if (g) { g += 6; parte = YES;
                if (*g == '-') { x = atoll(g + 1); a = x > m.lunga ? 0 : m.lunga - x; }
                else { int q = sscanf(g, "%lld-%lld", &x, &y); a = x; if (q == 2 && y < b) b = y; } } }
        if (a < 0 || a > b) { const char *no = "HTTP/1.1 416 Range Not Satisfiable\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"; manda(c, no, strlen(no)); goto via; }
        char h[512]; int l = snprintf(h, sizeof h, "HTTP/1.1 %s\r\nContent-Type: application/x-apple-diskimage\r\nAccept-Ranges: bytes\r\nETag: \"%s\"\r\nContent-Length: %lld\r\n",
            parte ? "206 Partial Content" : "200 OK", nome, (long long)(b - a + 1));
        if (parte) l += snprintf(h + l, sizeof h - (size_t)l, "Content-Range: bytes %lld-%lld/%lld\r\n", (long long)a, (long long)b, (long long)m.lunga);
        l += snprintf(h + l, sizeof h - (size_t)l, "\r\n");
        if (!manda(c, h, (size_t)l)) goto via;
        if (get) while (a <= b) {
            off_t v = b - a + 1; ssize_t k = pread(m.fd, buf, v > (1 << 18) ? (1 << 18) : (size_t)v, a);
            if (k <= 0 || !manda(c, buf, (size_t)k)) goto via;
            a += k;
        }
        memmove(r, r + testa, n - testa); n -= testa;
    }
via: free(buf); close(c);
}
static BOOL accendi(void) {
    int s = socket(AF_INET, SOCK_STREAM, 0); struct sockaddr_in i = { .sin_len = sizeof i, .sin_family = AF_INET, .sin_addr.s_addr = htonl(INADDR_LOOPBACK) }; socklen_t n = sizeof i;
    if (s < 0 || bind(s, (void *)&i, sizeof i) || listen(s, 64) || getsockname(s, (void *)&i, &n)) return NO;
    fcntl(s, F_SETFD, FD_CLOEXEC); porta = ntohs(i.sin_port); servite = [NSMutableDictionary new];
    [NSThread detachNewThreadWithBlock:^{ for (;;) { int c = accept(s, NULL, NULL); if (c < 0) { usleep(100000); continue; }
        fcntl(c, F_SETFD, FD_CLOEXEC); [NSThread detachNewThreadWithBlock:^{ @autoreleasepool { rispondi(c); } }]; } }];
    return YES;
}

// ---- che cosa c'è nel file, senza aprirlo
static BOOL cifrata(Immagine *m) {
    char t[8]; return (pread(m.fd, t, 8, 0) == 8 && !memcmp(t, "encrcdsa", 8)) || (m.lunga > 8 && pread(m.fd, t, 8, m.lunga - 8) == 8 && !memcmp(t, "cdsaencr", 8));
}
static NSAttributedString *licenza(Immagine *m) {
    unsigned char k[512]; if (m.lunga < 512 || pread(m.fd, k, 512, m.lunga - 512) != 512 || memcmp(k, "koly", 4)) return nil;
    uint64_t p = 0, n = 0; for (int i = 0; i < 8; i++) { p = p << 8 | k[216 + i]; n = n << 8 | k[224 + i]; }
    if (!n || n > (64 << 20) || p > (uint64_t)m.lunga || n > (uint64_t)m.lunga - p) return nil;
    NSMutableData *d = [NSMutableData dataWithLength:n]; if (pread(m.fd, d.mutableBytes, n, (off_t)p) != (ssize_t)n) return nil;
    NSDictionary *x = [NSPropertyListSerialization propertyListWithData:d options:0 format:NULL error:NULL];
    NSDictionary *f = [x isKindOfClass:NSDictionary.class] ? x[@"resource-fork"] : nil;
    if (![f isKindOfClass:NSDictionary.class] || !f[@"LPic"]) return nil;
    for (NSString *tipo in @[@"RTF ", @"TEXT"]) {
        NSDictionary *scelta = nil; NSArray *tutte = f[tipo]; if (![tutte isKindOfClass:NSArray.class] || !tutte.count) continue;
        for (NSString *lingua in @[@"ital", @"engl"]) for (NSDictionary *v in tutte) if (!scelta && [[v[@"Name"] description].lowercaseString containsString:lingua]) scelta = v;
        NSData *t = (scelta ?: tutte[0])[@"Data"]; if (![t isKindOfClass:NSData.class]) continue;
        if ([tipo isEqual:@"RTF "]) { NSAttributedString *a = [[NSAttributedString alloc] initWithRTF:t documentAttributes:NULL]; if (a.length) return a; }
        else { NSString *s = [[NSString alloc] initWithData:t encoding:NSUTF8StringEncoding] ?: [[NSString alloc] initWithData:t encoding:NSMacOSRomanStringEncoding];
            if (s.length) return [[NSAttributedString alloc] initWithString:[s stringByReplacingOccurrencesOfString:@"\r" withString:@"\n"]]; }
    }
    return [[NSAttributedString alloc] initWithString:@"Il testo della licenza non si legge: cercalo sul sito del produttore."];
}

// ---- diskutil
static int esegui(NSArray *arg, NSData *ingresso, int secondi, NSString **uscita) {
    NSTask *t = [NSTask new]; t.executableURL = [NSURL fileURLWithPath:@"/usr/sbin/diskutil"]; t.arguments = arg;
    NSPipe *o = [NSPipe pipe], *i = [NSPipe pipe]; t.standardOutput = o; t.standardError = o; t.standardInput = i;
    if (![t launchAndReturnError:NULL]) return -1;
    if (ingresso) [i.fileHandleForWriting writeData:ingresso error:NULL];
    [i.fileHandleForWriting closeFile];
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, secondi * NSEC_PER_SEC), dispatch_get_global_queue(QOS_CLASS_UTILITY, 0), ^{ if (t.running) [t terminate]; });
    NSDate *via = NSDate.date; NSData *d = [o.fileHandleForReading readDataToEndOfFile]; [t waitUntilExit];
    *uscita = [[NSString alloc] initWithData:d encoding:NSUTF8StringEncoding] ?: @"";
    if (via.timeIntervalSinceNow < -5) NSLog(@"diskutil %@: %.0f s, esce %d", arg[0], -via.timeIntervalSinceNow, t.terminationStatus);
    return t.terminationStatus;
}
// il disco è ancora quello nostro? Si guarda da dove viene il volume, non solo il nome del disco
static BOOL montata(Immagine *m) {
    struct statfs s; return m.volume && !statfs(m.volume.fileSystemRepresentation, &s) && !strcmp(s.f_mntonname, m.volume.fileSystemRepresentation) && (s.f_flags & MNT_RDONLY)
        && !strncmp(s.f_mntfromname, "/dev/disk", 9);
}
static NSString *aggancia(Immagine *m, NSString *password) {   // nil = riuscito
    NSMutableArray *a = [@[@"image", @"attach", @"--readOnly"] mutableCopy]; if (password) [a addObject:@"--stdinpassphrase"];
    [a addObject:[NSString stringWithFormat:@"http://127.0.0.1:%d/%@.dmg", porta, m.gettone]];
    NSString *u; int r = esegui(a, [password dataUsingEncoding:NSUTF8StringEncoding], 120, &u);
    for (NSString *riga in [u componentsSeparatedByString:@"\n"]) {
        if (![riga hasPrefix:@"/dev/disk"]) continue;
        if (!m.disco) m.disco = [[riga substringFromIndex:5] componentsSeparatedByCharactersInSet:NSCharacterSet.whitespaceCharacterSet][0];
        NSString *v = [[riga componentsSeparatedByString:@"\t"].lastObject stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceCharacterSet];
        if (!m.volume && [v hasPrefix:@"/Volumes/"]) m.volume = v;
    }
    if (r == 0 && montata(m)) return nil;
    if (m.disco) { NSString *x; esegui(@[@"eject", m.disco], nil, 20, &x); }
    return u.length ? u : @"diskutil non ha risposto";
}
// alla chiusura: con le buone, poi per forza (il disco è in sola lettura, non si perde niente)
static void smonta(Immagine *m) {
    NSString *u; if (!montata(m)) return;
    esegui(@[@"eject", m.volume], nil, 8, &u); if (!montata(m)) return;
    esegui(@[@"unmount", @"force", m.volume], nil, 8, &u); if (m.disco) esegui(@[@"eject", m.disco], nil, 8, &u);
}
static Immagine *prepara(NSURL *u) {
    Immagine *m = [Immagine new]; struct stat s; m.percorso = u.path; m.gettone = NSUUID.UUID.UUIDString;
    m.fd = open(u.fileSystemRepresentation, O_RDONLY | O_CLOEXEC);
    if (m.fd < 0 || fstat(m.fd, &s) || !S_ISREG(s.st_mode) || s.st_size < 1) return nil;
    m.lunga = s.st_size; @synchronized (servite) { servite[m.gettone] = m; } return m;
}
static void togli(Immagine *m) { @synchronized (servite) { [servite removeObjectForKey:m.gettone]; } }
static NSArray<Immagine *> *tutte(void) { @synchronized (servite) { return servite.allValues; } }

// ---- quale app apre i .dmg
static UTType *tipo(void) { return [UTType typeWithFilenameExtension:@"dmg"]; }
static NSURL *diApple(void) { return [NSURL fileURLWithPath:@"/System/Library/CoreServices/DiskImageMounter.app"]; }
static NSURL *attuale(void) { return [NSWorkspace.sharedWorkspace URLForApplicationToOpenContentType:tipo()]; }
static void predefinita(NSURL *app, void (^poi)(NSError *)) { [NSWorkspace.sharedWorkspace setDefaultApplicationAtURL:app toOpenContentType:tipo() completionHandler:poi]; }

// il Finder può metterci molto a rispondere: glielo si chiede senza aspettarlo, se no l'app resta ferma
static void mostra(NSString *volume) {
    [NSWorkspace.sharedWorkspace openURL:[NSURL fileURLWithPath:volume] configuration:[NSWorkspaceOpenConfiguration configuration] completionHandler:nil];
}

@interface App : NSObject <NSApplicationDelegate> @property int lavori; @property BOOL aperto; @property id sveglia; @end
@implementation App
- (NSModalResponse)avviso:(NSString *)t testo:(NSString *)s tasti:(NSArray *)b vista:(NSView *)v {
    NSAlert *a = [NSAlert new]; a.messageText = t; a.informativeText = s ?: @""; for (NSString *x in b) [a addButtonWithTitle:x];
    if (v) a.accessoryView = v;
    [NSApp activateIgnoringOtherApps:YES]; if (v) a.window.initialFirstResponder = v; return [a runModal];
}
- (void)application:(NSApplication *)n openURLs:(NSArray<NSURL *> *)f { self.aperto = YES; for (NSURL *u in f) [self apri:u]; }
- (void)apri:(NSURL *)u {
    NSString *nome = u.lastPathComponent;
    for (Immagine *g in tutte()) if ([g.percorso isEqual:u.path] && montata(g)) { mostra(g.volume); return; }
    Immagine *m = prepara(u);
    if (!m) { [self avviso:[NSString stringWithFormat:@"Non riesco a leggere «%@»", nome] testo:@"Controlla che il file ci sia ancora e che lo scaricamento sia finito." tasti:@[@"OK"] vista:nil]; return; }
    NSAttributedString *l = licenza(m);
    if (l) { NSScrollView *s = [NSTextView scrollableTextView]; s.frame = NSMakeRect(0, 0, 460, 260); NSTextView *t = s.documentView; t.editable = NO; [t.textStorage setAttributedString:l];
        if ([self avviso:[NSString stringWithFormat:@"Licenza di «%@»", nome] testo:@"Per aprirlo devi accettare la licenza del produttore." tasti:@[@"Accetto", @"Non accetto"] vista:s] != NSAlertFirstButtonReturn) { togli(m); return; } }
    NSString *pw = nil;
    if (cifrata(m)) { NSSecureTextField *c = [[NSSecureTextField alloc] initWithFrame:NSMakeRect(0, 0, 260, 24)];
        if ([self avviso:[NSString stringWithFormat:@"«%@» è protetto da password", nome] testo:@"Scrivi la password che ti ha dato chi ha creato il file." tasti:@[@"Apri", @"Annulla"] vista:c] != NSAlertFirstButtonReturn) { togli(m); return; }
        pw = c.stringValue; }
    self.lavori++;
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{ NSString *e = aggancia(m, pw);
        dispatch_async(dispatch_get_main_queue(), ^{ self.lavori--;
            if (!e) { mostra(m.volume); return; }
            togli(m); [self avviso:[NSString stringWithFormat:@"«%@» non si apre", nome] testo:[e substringToIndex:MIN(e.length, 600)] tasti:@[@"OK"] vista:nil]; }); });
}
- (void)applicationDidFinishLaunching:(NSNotification *)n {
    self.sveglia = [NSProcessInfo.processInfo beginActivityWithOptions:NSActivityUserInitiatedAllowingIdleSystemSleep reason:@"serve i dischi aperti"];
    __block NSMutableSet *visti = [NSMutableSet set];
    // un disco espulso sparisce: due giri di fila senza volume e si smette di servirlo; senza dischi l'app si chiude
    [NSTimer scheduledTimerWithTimeInterval:3 repeats:YES block:^(NSTimer *t) {
        for (Immagine *m in tutte()) { if (!m.volume || montata(m)) { [visti removeObject:m.gettone]; continue; }
            if ([visti containsObject:m.gettone]) togli(m); else [visti addObject:m.gettone]; }
        if (self.aperto && !self.lavori && !tutte().count && !NSApp.modalWindow) [NSApp terminate:nil]; }];
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, NSEC_PER_SEC), dispatch_get_main_queue(), ^{ if (!self.aperto) [self senzaFile]; });
}
- (BOOL)applicationShouldHandleReopen:(NSApplication *)a hasVisibleWindows:(BOOL)f { if (!NSApp.modalWindow) [self senzaFile]; return NO; }
- (void)senzaFile {
    BOOL nostra = [attuale().path isEqual:NSBundle.mainBundle.bundlePath];
    NSModalResponse r = [self avviso:@"Apri DMG" testo:[NSString stringWithFormat:@"Apre i file .dmg su questo macOS 27.\n\nAdesso il doppio clic sui .dmg usa %@.", nostra ? @"questa app" : @"l'app di Apple"]
        tasti:@[@"Scegli un .dmg…", nostra ? @"Torna all'app di Apple" : @"Usa questa app", @"Chiudi"] vista:nil];
    if (r == NSAlertFirstButtonReturn) { NSOpenPanel *p = [NSOpenPanel openPanel]; p.allowedContentTypes = @[tipo()]; if ([p runModal] == NSModalResponseOK) [self apri:p.URL]; }
    else if (r == NSAlertSecondButtonReturn) { self.lavori++; predefinita(nostra ? diApple() : NSBundle.mainBundle.bundleURL, ^(NSError *e) { dispatch_async(dispatch_get_main_queue(), ^{ self.lavori--;
        if (e) [self avviso:@"Non è cambiato niente" testo:e.localizedDescription tasti:@[@"OK"] vista:nil]; }); }); }
    self.aperto = YES;
}
- (NSApplicationTerminateReply)applicationShouldTerminate:(NSApplication *)a {
    NSLog(@"chiusura: dischi %lu, lavori %d", (unsigned long)tutte().count, self.lavori);
    // si smonta prima di spegnere il server; il lavoro va in un altro filo e qui si continua a rispondere a macOS
    NSDate *basta = [NSDate dateWithTimeIntervalSinceNow:10];
    while (self.lavori && basta.timeIntervalSinceNow > 0) [NSRunLoop.currentRunLoop runMode:NSDefaultRunLoopMode beforeDate:[NSDate dateWithTimeIntervalSinceNow:0.1]];
    __block atomic_bool finito; atomic_init(&finito, !tutte().count);
    if (!atomic_load(&finito)) dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{ for (Immagine *m in tutte()) smonta(m); atomic_store(&finito, true); });
    while (!atomic_load(&finito)) [NSRunLoop.currentRunLoop runMode:NSDefaultRunLoopMode beforeDate:[NSDate dateWithTimeIntervalSinceNow:0.1]];
    return NSTerminateNow;
}
@end

int main(int argc, const char **argv) { @autoreleasepool {
    signal(SIGPIPE, SIG_IGN);
    if (argc == 2 && !strcmp(argv[1], "--chi")) { printf("%s apre %s\n", attuale().path.UTF8String, tipo().identifier.UTF8String); return 0; }
    if (argc == 2 && (!strcmp(argv[1], "--predefinita") || !strcmp(argv[1], "--ripristina"))) {
        dispatch_semaphore_t s = dispatch_semaphore_create(0); __block int r = 0;
        predefinita(!strcmp(argv[1], "--ripristina") ? diApple() : NSBundle.mainBundle.bundleURL, ^(NSError *e) { if (e) { fprintf(stderr, "%s\n", e.description.UTF8String); r = 1; } dispatch_semaphore_signal(s); });
        if (dispatch_semaphore_wait(s, dispatch_time(DISPATCH_TIME_NOW, 20 * NSEC_PER_SEC))) { fprintf(stderr, "nessuna risposta\n"); return 2; }
        printf("%s apre %s\n", attuale().path.UTF8String, tipo().identifier.UTF8String); return r; }
    if (!accendi()) { fprintf(stderr, "il server non parte\n"); return 3; }
    if (argc == 3 && !strcmp(argv[1], "--prova")) {   // dal Terminale: password dall'ingresso, resta finché il disco è montato
        Immagine *m = prepara([NSURL fileURLWithPath:@(argv[2])]); if (!m) { printf("non si legge\n"); return 4; }
        printf("licenza: %s, password: %s\n", licenza(m) ? [licenza(m).string substringToIndex:MIN(40, licenza(m).length)].UTF8String : "no", cifrata(m) ? "si" : "no");
        char p[256] = ""; if (cifrata(m)) { if (!fgets(p, sizeof p, stdin)) return 4; p[strcspn(p, "\n")] = 0; }
        NSString *e = aggancia(m, cifrata(m) ? @(p) : nil); printf("%s\n", e ? e.UTF8String : [NSString stringWithFormat:@"montato %@ %@", m.disco, m.volume].UTF8String); fflush(stdout);
        if (e) return 5;
        while (montata(m)) sleep(1); printf("espulso\n"); return 0; }
    NSApplication *a = NSApplication.sharedApplication; App *d = [App new]; a.delegate = d; [a setActivationPolicy:NSApplicationActivationPolicyAccessory]; [a run];
    return 0;
} }
