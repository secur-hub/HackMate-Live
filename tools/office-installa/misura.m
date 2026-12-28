// La finestra è davvero disegnata? misura IMMAGINE LARGHEZZA_SCHERMO NOME X Y W H: solo numeri e parole corte, mai immagini.
// Con NOME «dove:parola» dice invece il punto dello schermo dove quella parola è scritta (serve al mouse).
//   clang -fobjc-arc -framework Foundation -framework ImageIO -framework CoreGraphics -framework Vision -o misura misura.m
#import <Foundation/Foundation.h>
#import <ImageIO/ImageIO.h>
#import <CoreGraphics/CoreGraphics.h>
#import <Vision/Vision.h>
int main(int c, char **v) { @autoreleasepool {
    if (c < 8) return 2;
    CGImageSourceRef s = CGImageSourceCreateWithURL((__bridge CFURLRef)[NSURL fileURLWithPath:@(v[1])], NULL);
    CGImageRef i = s ? CGImageSourceCreateImageAtIndex(s, 0, NULL) : NULL; if (!i) { puts("misura: nessuna immagine"); return 1; }
    double k = (double)CGImageGetWidth(i) / atof(v[2]);
    CGRect r = CGRectIntegral(CGRectIntersection(CGRectMake(atof(v[4]) * k, atof(v[5]) * k, atof(v[6]) * k, atof(v[7]) * k), CGRectMake(0, 0, CGImageGetWidth(i), CGImageGetHeight(i))));
    CGImageRef p = CGRectIsEmpty(r) ? NULL : CGImageCreateWithImageInRect(i, r); if (!p) { puts("misura: finestra fuori dallo schermo"); return 1; }
    if (!strncmp(v[3], "dove:", 5)) {
        VNRecognizeTextRequest *t = [VNRecognizeTextRequest new]; t.recognitionLanguages = @[@"it-IT", @"en-US"]; [[[VNImageRequestHandler alloc] initWithCGImage:p options:@{}] performRequests:@[t] error:NULL];
        for (VNRecognizedTextObservation *o in t.results) { VNRecognizedText *l = [o topCandidates:1].firstObject; NSRange g = [l.string.lowercaseString rangeOfString:@(v[3] + 5)];
            if (g.location == NSNotFound) continue;
            CGRect d = [l boundingBoxForRange:g error:NULL].boundingBox; if (CGRectIsEmpty(d)) d = o.boundingBox;
            printf("%.0f %.0f\n", (r.origin.x + CGRectGetMidX(d) * r.size.width) / k, (r.origin.y + (1 - CGRectGetMidY(d)) * r.size.height) / k); return 0; }
        return 1; }
    size_t w = CGImageGetWidth(p), h = CGImageGetHeight(p); uint32_t *b = calloc(w * h, 4), *n = calloc(1 << 24, 4);
    CGColorSpaceRef q = CGColorSpaceCreateDeviceRGB();
    CGContextRef x = CGBitmapContextCreate(b, w, h, 8, w * 4, q, kCGImageAlphaNoneSkipLast); CGContextDrawImage(x, CGRectMake(0, 0, w, h), p);
    size_t colori = 0, piu = 0; for (size_t j = 0; j < w * h; j++) { uint32_t *z = &n[b[j] & 0xffffff]; if (!(*z)++) colori++; if (*z > piu) piu = *z; }
    printf("misura %s: %zux%zu, colori %zu, punti diversi dal colore piu comune %.1f%%\n", v[3], w, h, colori, 100.0 * (w * h - piu) / (w * h));
    VNRecognizeTextRequest *t = [VNRecognizeTextRequest new]; t.recognitionLanguages = @[@"it-IT", @"en-US"]; NSError *e;
    [[[VNImageRequestHandler alloc] initWithCGImage:p options:@{}] performRequests:@[t] error:&e]; if (e) printf("  lettura: %s\n", e.localizedDescription.UTF8String);
    // Delle finestre di dialogo le scritte corte (servono le scelte che offre); delle altre solo le parole attese e le larghezze delle nostre righe
    BOOL dialogo = strstr(v[3], "NUIDialog") != NULL; NSMutableSet *viste = [NSMutableSet set]; int m = 0;
    for (VNRecognizedTextObservation *o in t.results) { NSString *l = [o topCandidates:1].firstObject.string; if (!l.length) continue;
        for (NSString *z in [l.lowercaseString componentsSeparatedByCharactersInSet:NSCharacterSet.alphanumericCharacterSet.invertedSet]) if (z.length) [viste addObject:z];
        if (dialogo && l.length <= 90 && m++ < 45) printf("  [%s]\n", l.UTF8String);
        if ([l hasPrefix:@"Modello"]) printf("  larga %.0f: %s\n", o.boundingBox.size.width * w / k, l.UTF8String); }
    NSArray *gruppi = @[@[@"schede", @"file home inserisci disegno progettazione layout riferimenti lettere revisione visualizza guida formule dati transizioni animazioni presentazione registra"],
                        @[@"documento", @"prova hackmate documento nostro modello misura larga nome numero uno due"],
                        @[@"accesso", @"accedi accesso account microsoft password posta elettronica telefono skype avanti crea opzioni"]];
    for (NSArray *g in gruppi) { int trovate = 0; NSMutableString *q2 = [NSMutableString string]; NSArray *p2 = [g[1] componentsSeparatedByString:@" "];
        for (NSString *z in p2) if ([viste containsObject:z]) { trovate++; [q2 appendFormat:@" %@", z]; }
        printf("  %s: %d parole su %lu:%s\n", [g[0] UTF8String], trovate, (unsigned long)p2.count, q2.UTF8String); }
    printf("  righe di testo lette: %lu\n", (unsigned long)t.results.count); return 0; } }
