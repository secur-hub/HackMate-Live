// Guarda da fuori le finestre di certi processi e misura se sono disegnate davvero.
//   vista metal x                 le schede con Metal che vede questo Mac
//   vista finestre PID,PID...     numero pid LxA x,y nome, una riga per finestra sullo schermo più grande di 40x40
//   vista misura NUMERO [FOTO]    LxA colori=N comune=% neri=% bordi=%   (colori: quanti diversi, a 6 bit per canale; comune: quanto pesa il più usato;
//                                 neri: punti quasi neri; bordi: punti diversi dal loro vicino, cioè scritte e contorni)
//   vista leggi FOTO              le scritte che si leggono in una foto, una per riga
#import <Cocoa/Cocoa.h>
#import <Metal/Metal.h>
#import <Vision/Vision.h>
static NSBitmapImageRep *foto(unsigned n, NSString *f) {
    NSTask *p = [NSTask new]; p.executableURL = [NSURL fileURLWithPath:@"/usr/sbin/screencapture"]; p.arguments = @[@"-x", @"-o", [NSString stringWithFormat:@"-l%u", n], f]; [p launchAndReturnError:NULL]; [p waitUntilExit];
    return [NSBitmapImageRep imageRepWithData:[NSData dataWithContentsOfFile:f] ?: NSData.data];
}
int main(int n, char **v) { @autoreleasepool {
    if (n < 3) return 2;
    NSString *c = @(v[1]), *a = @(v[2]);
    if ([c isEqual:@"metal"]) { NSArray *d = MTLCopyAllDevices(); if (!d.count) puts("nessuna scheda con Metal"); for (id<MTLDevice> x in d) printf("%s metal3=%d\n", x.name.UTF8String, [x supportsFamily:MTLGPUFamilyMetal3]); return 0; }
    if ([c isEqual:@"finestre"]) {
        NSSet *miei = [NSSet setWithArray:[a componentsSeparatedByString:@","]];
        for (NSDictionary *w in CFBridgingRelease(CGWindowListCopyWindowInfo(kCGWindowListOptionOnScreenOnly | kCGWindowListExcludeDesktopElements, kCGNullWindowID))) {
            CGRect r; CGRectMakeWithDictionaryRepresentation((CFDictionaryRef)w[(id)kCGWindowBounds], &r); NSString *pid = [w[(id)kCGWindowOwnerPID] stringValue];
            if ([miei containsObject:pid] && r.size.width > 40 && r.size.height > 40) printf("%d %s %.0fx%.0f %.0f,%.0f %s\n", [w[(id)kCGWindowNumber] intValue], pid.UTF8String, r.size.width, r.size.height, r.origin.x, r.origin.y, [w[(id)kCGWindowOwnerName] UTF8String] ?: "?");
        } return 0; }
    if ([c isEqual:@"leggi"]) {
        VNRecognizeTextRequest *t = [VNRecognizeTextRequest new]; t.recognitionLanguages = @[@"it-IT", @"en-US"]; [[[VNImageRequestHandler alloc] initWithURL:[NSURL fileURLWithPath:a] options:@{}] performRequests:@[t] error:NULL];
        for (VNRecognizedTextObservation *o in t.results) puts([o topCandidates:1].firstObject.string.UTF8String); return 0; }
    if ([c isEqual:@"misura"]) {
        NSString *f = n > 3 ? @(v[3]) : [NSTemporaryDirectory() stringByAppendingPathComponent:[NSString stringWithFormat:@"vista-%d.png", getpid()]];
        NSBitmapImageRep *b = foto((unsigned)atoi(v[2]), f); if (n < 4) [NSFileManager.defaultManager removeItemAtPath:f error:NULL]; if (!b) { puts("non leggibile"); return 1; }
        size_t W = b.pixelsWide, H = b.pixelsHigh; uint32_t *m = calloc(W * H, 4); CGColorSpaceRef s = CGColorSpaceCreateDeviceRGB();
        CGContextRef g = CGBitmapContextCreate(m, W, H, 8, W * 4, s, kCGImageAlphaPremultipliedLast); CGContextDrawImage(g, CGRectMake(0, 0, W, H), b.CGImage);
        unsigned *k = calloc(1 << 18, sizeof *k); size_t neri = 0, bordi = 0, colori = 0, piu = 0;
        for (size_t i = 0; i < W * H; i++) { uint32_t p = m[i]; int R = p & 255, G = p >> 8 & 255, B = p >> 16 & 255; k[(R >> 2) << 12 | (G >> 2) << 6 | B >> 2]++; if (R < 8 && G < 8 && B < 8) neri++;
            if (i % W) { uint32_t q = m[i - 1]; if (abs(R - (int)(q & 255)) + abs(G - (int)(q >> 8 & 255)) + abs(B - (int)(q >> 16 & 255)) > 40) bordi++; } }
        for (int i = 0; i < 1 << 18; i++) if (k[i]) { colori++; if (k[i] > piu) piu = k[i]; }
        double t = W * H / 100.0; printf("%zux%zu colori=%zu comune=%.1f neri=%.1f bordi=%.2f\n", W, H, colori, piu / t, neri / t, bordi / t); return 0; }
    return 2;
} }
