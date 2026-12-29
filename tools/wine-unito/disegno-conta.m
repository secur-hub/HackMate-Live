// Quanta parte della finestra larga L e alta H ha ognuno dei colori delle prove, vista da fuori: lo usa disegno.py.
//   disegno-conta L H      scrive «PUNTI totale magenta blu giallo verde», oppure «NIENTE» se la finestra non si trova
// Fotografa solo quella finestra e cancella subito la fotografia. Lo stesso metodo di conta.m del ramo prova/wine-finestre.
#import <Foundation/Foundation.h>
#import <CoreGraphics/CoreGraphics.h>
#import <ImageIO/ImageIO.h>

int main(int c, char **v) { @autoreleasepool {
    if (c != 3) return 2;
    int w = atoi(v[1]), h = atoi(v[2]); CGWindowID trovata = 0; long k[5] = {0}, tutti = 0;
    NSArray *l = CFBridgingRelease(CGWindowListCopyWindowInfo(kCGWindowListOptionOnScreenOnly, kCGNullWindowID));
    for (NSDictionary *d in l) {
        CGRect r; CGRectMakeWithDictionaryRepresentation((CFDictionaryRef)d[(id)kCGWindowBounds], &r);
        if (fabs(r.size.width - w) < 1 && fabs(r.size.height - h) < 1) { trovata = [d[(id)kCGWindowNumber] unsignedIntValue]; break; }
    }
    if (!trovata) { puts("NIENTE"); return 0; }
    NSString *png = [NSTemporaryDirectory() stringByAppendingPathComponent:[NSString stringWithFormat:@"disegno-%d.png", getpid()]];
    NSTask *p = [NSTask new]; p.launchPath = @"/usr/sbin/screencapture"; p.arguments = @[@"-x", @"-o", [NSString stringWithFormat:@"-l%u", trovata], png]; [p launch]; [p waitUntilExit];
    CGImageSourceRef s = CGImageSourceCreateWithURL((CFURLRef)[NSURL fileURLWithPath:png], NULL); CGImageRef i = s ? CGImageSourceCreateImageAtIndex(s, 0, NULL) : NULL;
    if (i) {
        size_t iw = CGImageGetWidth(i), ih = CGImageGetHeight(i); unsigned char *b = calloc(iw * ih, 4);
        CGContextRef g = CGBitmapContextCreate(b, iw, ih, 8, iw * 4, CGImageGetColorSpace(i), kCGImageAlphaPremultipliedLast);
        CGContextDrawImage(g, CGRectMake(0, 0, iw, ih), i); CGContextRelease(g);
        for (size_t y = 2; y + 2 < ih; y++) for (size_t x = 2; x + 2 < iw; x++) {
            unsigned char *q = b + (y * iw + x) * 4; int R = q[0] > 170, G = q[1] > 120, B = q[2] > 170;
            k[R && !G && B ? 0 : !R && !G && B ? 1 : R && G && !B ? 2 : !R && G && !B ? 3 : 4]++; tutti++;
        }
        free(b); CGImageRelease(i);
    }
    if (s) CFRelease(s);
    [NSFileManager.defaultManager removeItemAtPath:png error:nil];
    if (tutti) printf("PUNTI %ld %ld %ld %ld %ld\n", tutti, k[0], k[1], k[2], k[3]); else puts("NIENTE");
    return 0;
} }
