// Guarda da fuori, per le prove. Le fotografie servono solo a contare i colori e si cancellano subito.
//   guarda colore RRGGBB          parte (da 0 a 100) della finestra che ha più di quel colore
//   guarda finestre PROGRAMMA     quante finestre ha sullo schermo chi si chiama così
//   guarda elenco x              chi ha finestre sullo schermo, a che livello e quanto grandi; mai i titoli
//   guarda icona FILE.icns        colore al centro, RRGGBB
//   guarda predefinita EST        l'app che apre di norma quel tipo di file
//   guarda apri-con EST           tutte le app che lo possono aprire
#import <Cocoa/Cocoa.h>
#import <UniformTypeIdentifiers/UniformTypeIdentifiers.h>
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
    else if ([c isEqual:@"elenco"]) for (NSDictionary *w in l) { CGRect r; CGRectMakeWithDictionaryRepresentation((CFDictionaryRef)w[(id)kCGWindowBounds], &r); printf("%s livello %d %.0fx%.0f\n", [w[(id)kCGWindowOwnerName] UTF8String], [w[(id)kCGWindowLayer] intValue], r.size.width, r.size.height); }
    else if ([c isEqual:@"icona"]) {
        CGImageSourceRef s = CGImageSourceCreateWithURL((CFURLRef)[NSURL fileURLWithPath:a], NULL); CGImageRef i = s ? CGImageSourceCreateImageAtIndex(s, 0, NULL) : NULL; if (!i) { puts("niente"); return 1; }
        NSColor *q = [[[[NSBitmapImageRep alloc] initWithCGImage:i] colorAtX:CGImageGetWidth(i) / 2 y:CGImageGetHeight(i) / 2] colorUsingColorSpace:NSColorSpace.sRGBColorSpace];
        printf("%02x%02x%02x %zu\n", netto(q.redComponent), netto(q.greenComponent), netto(q.blueComponent), CGImageGetWidth(i));
    } else { UTType *t = [UTType typeWithFilenameExtension:a]; NSWorkspace *w = NSWorkspace.sharedWorkspace;
        if ([c isEqual:@"predefinita"]) printf("%s\n", [w URLForApplicationToOpenContentType:t].lastPathComponent.UTF8String ?: "nessuna"); else for (NSURL *u in [w URLsForApplicationsToOpenContentType:t]) printf("%s\n", u.lastPathComponent.UTF8String); }
} return 0; }
