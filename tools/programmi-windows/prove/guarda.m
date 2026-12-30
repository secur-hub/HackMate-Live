// Guarda da fuori, per le prove. Le fotografie servono solo a contare i colori e si cancellano subito.
//   guarda colore RRGGBB          parte (da 0 a 100) della finestra che ha più di quel colore
//   guarda finestre PROGRAMMA     quante finestre ha sullo schermo chi si chiama così
//   guarda elenco x              chi ha finestre sullo schermo, a che livello e quanto grandi; mai i titoli
//   guarda leggi X,Y,W,H          che cosa c'è scritto in quella parte dello schermo: «x y testo», una riga per scritta, con il punto al centro
//   guarda icona FILE.icns        colore al centro, RRGGBB
//   guarda predefinita EST        l'app che apre di norma quel tipo di file
//   guarda imposta EST APP      come «Apri sempre con» del Finder: da adesso quel tipo di file si apre con quell'app
//   guarda apri-con EST           tutte le app che lo possono aprire
#import <Cocoa/Cocoa.h>
#import <UniformTypeIdentifiers/UniformTypeIdentifiers.h>
#import <Vision/Vision.h>
// I colori delle prove hanno solo 0 e 255: il profilo dello schermo li sposta un po', così basta sapere da che parte stanno.
static int netto(double x) { return x > .6 ? 255 : x < .5 ? 0 : (int)(x * 255); }
static double quanto(CGWindowID n, int R, int G, int B) {
    NSString *png = [NSTemporaryDirectory() stringByAppendingPathComponent:[NSString stringWithFormat:@"guarda-%d.png", getpid()]]; double q = 0;
    NSTask *p = [NSTask new]; p.executableURL = [NSURL fileURLWithPath:@"/usr/sbin/screencapture"]; p.arguments = @[@"-x", @"-o", [NSString stringWithFormat:@"-l%u", n], png]; [p launchAndReturnError:NULL]; [p waitUntilExit];
    NSBitmapImageRep *b = [NSBitmapImageRep imageRepWithData:[NSData dataWithContentsOfFile:png] ?: NSData.data]; [NSFileManager.defaultManager removeItemAtPath:png error:NULL];
    if (!b) return 0;
    long k = 0, t = 0;
    for (NSInteger y = 3; y < b.pixelsHigh; y += 7) for (NSInteger x = 3; x < b.pixelsWide; x += 7) {
        NSColor *c = [[b colorAtX:x y:y] colorUsingColorSpace:NSColorSpace.sRGBColorSpace]; t++;
        if (netto(c.redComponent) == R && netto(c.greenComponent) == G && netto(c.blueComponent) == B) k++; }
    q = t ? 100.0 * k / t : 0; return q;
}
int main(int n, char **v) { @autoreleasepool {
    if (n < 3) return 2;
    NSString *c = @(v[1]), *a = @(v[2]);
    NSArray *l = CFBridgingRelease(CGWindowListCopyWindowInfo(kCGWindowListOptionOnScreenOnly | kCGWindowListExcludeDesktopElements, kCGNullWindowID));
    if ([c isEqual:@"colore"]) {
        unsigned x = (unsigned)strtoul(v[2], NULL, 16); double m = 0;
        for (NSDictionary *w in l) { CGRect r; CGRectMakeWithDictionaryRepresentation((CFDictionaryRef)w[(id)kCGWindowBounds], &r); if (r.size.width < 300 || r.size.height < 200) continue; m = fmax(m, quanto([w[(id)kCGWindowNumber] unsignedIntValue], x >> 16, x >> 8 & 255, x & 255)); }
        printf("%.0f\n", m);
    } else if ([c isEqual:@"finestre"]) { int k = 0; for (NSDictionary *w in l) if ([w[(id)kCGWindowOwnerName] isEqual:a] && [w[(id)kCGWindowLayer] intValue] < 25) k++; printf("%d\n", k); }
    else if ([c isEqual:@"leggi"]) {
        NSString *png = [NSTemporaryDirectory() stringByAppendingPathComponent:[NSString stringWithFormat:@"leggi-%d.png", getpid()]]; double r[4] = {0}; sscanf(v[2], "%lf,%lf,%lf,%lf", r, r + 1, r + 2, r + 3);
        NSTask *p = [NSTask new]; p.executableURL = [NSURL fileURLWithPath:@"/usr/sbin/screencapture"]; p.arguments = @[@"-x", @"-R", a, png]; [p launchAndReturnError:NULL]; [p waitUntilExit];
        NSData *d = [NSData dataWithContentsOfFile:png]; [NSFileManager.defaultManager removeItemAtPath:png error:NULL]; if (!d) { puts("schermo non leggibile"); return 1; }
        VNRecognizeTextRequest *t = [VNRecognizeTextRequest new]; t.recognitionLanguages = @[@"it-IT", @"en-US"]; [[[VNImageRequestHandler alloc] initWithData:d options:@{}] performRequests:@[t] error:NULL];
        for (VNRecognizedTextObservation *o in t.results) { CGRect b = o.boundingBox; printf("%.0f %.0f %s\n", r[0] + CGRectGetMidX(b) * r[2], r[1] + (1 - CGRectGetMidY(b)) * r[3], [o topCandidates:1].firstObject.string.UTF8String); }
    }
    else if ([c isEqual:@"elenco"]) for (NSDictionary *w in l) { CGRect r; CGRectMakeWithDictionaryRepresentation((CFDictionaryRef)w[(id)kCGWindowBounds], &r); printf("%s livello %d %.0fx%.0f\n", [w[(id)kCGWindowOwnerName] UTF8String], [w[(id)kCGWindowLayer] intValue], r.size.width, r.size.height); }
    else if ([c isEqual:@"icona"]) {
        CGImageSourceRef s = CGImageSourceCreateWithURL((CFURLRef)[NSURL fileURLWithPath:a], NULL); CGImageRef i = s ? CGImageSourceCreateImageAtIndex(s, 0, NULL) : NULL; if (!i) { puts("niente"); return 1; }
        NSColor *q = [[[[NSBitmapImageRep alloc] initWithCGImage:i] colorAtX:CGImageGetWidth(i) / 2 y:CGImageGetHeight(i) / 2] colorUsingColorSpace:NSColorSpace.sRGBColorSpace];
        printf("%02x%02x%02x %zu\n", netto(q.redComponent), netto(q.greenComponent), netto(q.blueComponent), CGImageGetWidth(i));
    } else { UTType *t = [UTType typeWithFilenameExtension:a]; NSWorkspace *w = NSWorkspace.sharedWorkspace;
        if ([c isEqual:@"imposta"] && n > 3) { __block int fatto = 0; [w setDefaultApplicationAtURL:[NSURL fileURLWithPath:@(v[3])] toOpenContentType:t completionHandler:^(NSError *e) { if (e) puts(e.localizedDescription.UTF8String); fatto = e ? 2 : 1; }];
            for (int i = 0; i < 100 && !fatto; i++) [NSRunLoop.mainRunLoop runUntilDate:[NSDate dateWithTimeIntervalSinceNow:.2]]; return fatto != 1; }
        if ([c isEqual:@"predefinita"]) printf("%s\n", [w URLForApplicationToOpenContentType:t].lastPathComponent.UTF8String ?: "nessuna"); else for (NSURL *u in [w URLsForApplicationsToOpenContentType:t]) printf("%s\n", u.lastPathComponent.UTF8String); }
} return 0; }
