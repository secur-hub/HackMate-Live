// Conta i colori nella finestra della prova due.exe, da fuori: è quello che vede chi guarda lo schermo.
//   conta CARTELLA SECONDI     per ogni fase-N.txt fotografa solo quella finestra, stampa i numeri e scrive visto-N.txt
// La fotografia si cancella subito: restano solo i numeri.
#import <Foundation/Foundation.h>
#import <CoreGraphics/CoreGraphics.h>
#import <ImageIO/ImageIO.h>

static CGWindowID cerca(int w, int h) {
    CGWindowID trovata = 0;
    NSArray *l = CFBridgingRelease(CGWindowListCopyWindowInfo(kCGWindowListOptionOnScreenOnly, kCGNullWindowID));
    for (NSDictionary *d in l) {
        CGRect r; CGRectMakeWithDictionaryRepresentation((CFDictionaryRef)d[(id)kCGWindowBounds], &r);
        if (fabs(r.size.width - w) < 3 && fabs(r.size.height - h) < 3) { trovata = [d[(id)kCGWindowNumber] unsignedIntValue]; break; }
    }
    return trovata;
}

int main(int c, char **v) { @autoreleasepool {
    NSString *dir = @(v[1]); NSFileManager *fm = NSFileManager.defaultManager; int bene = 0, male = 0, n = 1;
    NSDate *fine = [NSDate dateWithTimeIntervalSinceNow:atof(v[2])];
    while (fine.timeIntervalSinceNow > 0) { @autoreleasepool {
        NSString *f = [dir stringByAppendingPathComponent:[NSString stringWithFormat:@"fase-%d.txt", n]];
        NSString *t = [NSString stringWithContentsOfFile:f encoding:NSUTF8StringEncoding error:nil];
        if (!t) { if ([fm fileExistsAtPath:[dir stringByAppendingPathComponent:@"fine.txt"]]) break; usleep(100000); continue; }
        char m[64] = "", nome[64] = ""; int w = 0, h = 0, am = 0, ab = 0, ag = 0;
        sscanf(t.UTF8String, "%63s %63s %d %d %d %d %d", m, nome, &w, &h, &am, &ab, &ag);
        CGWindowID id = cerca(w, h);
        long k[5] = {0}; int x0 = 1 << 20, y0 = 1 << 20, x1 = -1, y1 = -1; double scala = 1;
        if (id) {
            NSString *png = [dir stringByAppendingPathComponent:@"foto.png"];
            NSTask *p = [NSTask new]; p.launchPath = @"/usr/sbin/screencapture";
            p.arguments = @[@"-x", @"-o", [NSString stringWithFormat:@"-l%u", id], png]; [p launch]; [p waitUntilExit];
            CGImageSourceRef s = CGImageSourceCreateWithURL((CFURLRef)[NSURL fileURLWithPath:png], NULL);
            CGImageRef i = s ? CGImageSourceCreateImageAtIndex(s, 0, NULL) : NULL;
            if (i) {
                size_t iw = CGImageGetWidth(i), ih = CGImageGetHeight(i); unsigned char *b = calloc(iw * ih, 4); scala = (double)iw / w;
                CGContextRef g = CGBitmapContextCreate(b, iw, ih, 8, iw * 4, CGImageGetColorSpace(i), kCGImageAlphaPremultipliedLast);
                CGContextDrawImage(g, CGRectMake(0, 0, iw, ih), i); CGContextRelease(g);
                for (size_t y = 0; y < ih; y++) for (size_t x = 0; x < iw; x++) {
                    unsigned char *q = b + (y * iw + x) * 4; int R = q[0] > 170, G = q[1] > 120, B = q[2] > 170;
                    int z = R && !G && B ? 0 : !R && !G && B ? 1 : R && G && !B ? 2 : !R && G && !B ? 3 : 4;
                    k[z]++;
                    if (z < 2) { if ((int)x < x0) x0 = (int)x; if ((int)y < y0) y0 = (int)y; if ((int)x > x1) x1 = (int)x; if ((int)y > y1) y1 = (int)y; }
                }
                free(b); CGImageRelease(i);
            }
            if (s) CFRelease(s);
            [fm removeItemAtPath:png error:nil];
        }
        double a = scala * scala; long at[3] = {am, ab, ag}; int ok = id && k[3] + k[0] + k[1] > 0;
        for (int j = 0; j < 3; j++) if (labs((long)(k[j] / a) - at[j]) > at[j] / 100 + 50) ok = 0;
        if (k[4] / a > 50) ok = 0;   // punti che nessuno ha disegnato
        ok ? bene++ : male++;
        printf("%-4s %-11s %-12s magenta %6.0f/%d blu %6.0f/%d giallo %5.0f/%d verde %6.0f altro %6.0f riquadro %d,%d-%d,%d%s\n", ok ? "SI" : "NO", m, nome,
               k[0] / a, am, k[1] / a, ab, k[2] / a, ag, k[3] / a, k[4] / a, x1 < 0 ? 0 : x0, x1 < 0 ? 0 : y0, x1 + 1, y1 + 1, id ? "" : " (finestra non trovata)");
        fflush(stdout);
        [@"" writeToFile:[dir stringByAppendingPathComponent:[NSString stringWithFormat:@"visto-%d.txt", n]] atomically:YES encoding:NSUTF8StringEncoding error:nil];
        n++;
    } }
    printf("CONTA giuste %d sbagliate %d\n", bene, male);
    return 0;
} }
