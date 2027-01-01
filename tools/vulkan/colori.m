// Guarda da fuori le finestre dei programmi Windows, come le vede chi sta davanti al Mac. LGPL-2.1 o successiva.
//   colori [CARTELLA_FOTO NOME]   una riga per finestra più grande di 100x100: LxA magenta=% neri=% fondo=% altri=% diversi=N titolo
// magenta, neri e fondo sono i colori del cubo fermo di prova-vulkan.exe (anche con il profilo di colore dello schermo).
#import <Cocoa/Cocoa.h>
int main(int n, char **v) { @autoreleasepool {
    int viste = 0;
    for (NSDictionary *w in CFBridgingRelease(CGWindowListCopyWindowInfo(kCGWindowListOptionOnScreenOnly | kCGWindowListExcludeDesktopElements, kCGNullWindowID))) {
        CGRect r; CGRectMakeWithDictionaryRepresentation((CFDictionaryRef)w[(id)kCGWindowBounds], &r); NSString *di = w[(id)kCGWindowOwnerName] ?: @"";
        if (r.size.width < 100 || r.size.height < 100 || !([di.lowercaseString containsString:@"wine"] || [di.lowercaseString hasSuffix:@".exe"])) continue;
        NSString *f = n > 2 ? [NSString stringWithFormat:@"%s/%s-%d.png", v[1], v[2], viste] : [NSTemporaryDirectory() stringByAppendingPathComponent:@"colori.png"];
        NSTask *p = [NSTask new]; p.executableURL = [NSURL fileURLWithPath:@"/usr/sbin/screencapture"]; p.arguments = @[@"-x", @"-o", [NSString stringWithFormat:@"-l%d", [w[(id)kCGWindowNumber] intValue]], f]; [p launchAndReturnError:NULL]; [p waitUntilExit];
        NSBitmapImageRep *b = [NSBitmapImageRep imageRepWithData:[NSData dataWithContentsOfFile:f] ?: NSData.data]; if (!b) { printf("%.0fx%.0f non leggibile\n", r.size.width, r.size.height); continue; }
        size_t W = b.pixelsWide, H = b.pixelsHigh, m = 0, k = 0, s = 0, d = 0; uint32_t *q = calloc(W * H, 4); CGColorSpaceRef cs = CGColorSpaceCreateDeviceRGB();
        CGContextRef g = CGBitmapContextCreate(q, W, H, 8, W * 4, cs, kCGImageAlphaPremultipliedLast); CGContextDrawImage(g, CGRectMake(0, 0, W, H), b.CGImage); char *visto = calloc(1 << 15, 1);
        for (size_t i = 0; i < W * H; i++) { int R = q[i] & 255, G = q[i] >> 8 & 255, B = q[i] >> 16 & 255; if (R > 200 && G < 90 && B > 200) m++; else if (R < 14 && G < 14 && B < 14) k++; else if (R < 60 && G > 30 && G < 75 && B > 80 && B < 125) s++;
            char *x = visto + ((R >> 3) << 10 | (G >> 3) << 5 | B >> 3); if (!*x) { *x = 1; d++; } }
        double t = W * H / 100.0; printf("%zux%zu magenta=%.1f neri=%.1f fondo=%.1f altri=%.1f diversi=%zu %s\n", W, H, m / t, k / t, s / t, 100 - (m + k + s) / t, d, [w[(id)kCGWindowName] UTF8String] ?: "-"); viste++; free(q); free(visto);
    }
    if (!viste) puts("nessuna finestra"); return !viste;
} }
