// La finestra è davvero disegnata? misura IMMAGINE LARGHEZZA_SCHERMO NOME X Y W H: solo numeri e parole corte, mai immagini.
// Con NOME «dove:parola» dice invece il punto dello schermo dove quella parola è scritta (serve al mouse) e
// dove comincia la riga; «dove:^parola» vuole la riga che comincia così. Fra più righe vince la più corta, che di solito è il pulsante.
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
        NSString *cerca = @(v[3] + 5); BOOL inizio = [cerca hasPrefix:@"^"]; if (inizio) cerca = [cerca substringFromIndex:1];
        VNRecognizedTextObservation *scelta = nil; NSUInteger corta = NSUIntegerMax;
        for (VNRecognizedTextObservation *o in t.results) { NSString *l = [o topCandidates:1].firstObject.string.lowercaseString; if (!l) continue;
            if ((inizio ? [l hasPrefix:cerca] : [l containsString:cerca]) && l.length < corta) { scelta = o; corta = l.length; } }
        if (!scelta) return 1;
        VNRecognizedText *l = [scelta topCandidates:1].firstObject; CGRect d = [l boundingBoxForRange:[l.string.lowercaseString rangeOfString:cerca] error:NULL].boundingBox; if (CGRectIsEmpty(d)) d = scelta.boundingBox;
        printf("%.0f %.0f %.0f\n", (r.origin.x + CGRectGetMidX(d) * r.size.width) / k, (r.origin.y + (1 - CGRectGetMidY(d)) * r.size.height) / k, (r.origin.x + CGRectGetMinX(scelta.boundingBox) * r.size.width) / k); return 0; }
    if (!strncmp(v[3], "confronta:", 10)) {     // due foto della stessa finestra: quanto cambiano barra, documento e riga in basso. Solo numeri
        CGImageSourceRef s2 = CGImageSourceCreateWithURL((__bridge CFURLRef)[NSURL fileURLWithPath:@(v[3] + 10)], NULL); CGImageRef i2 = s2 ? CGImageSourceCreateImageAtIndex(s2, 0, NULL) : NULL, p2 = i2 ? CGImageCreateWithImageInRect(i2, r) : NULL;
        if (!p2) { puts("confronto: manca la seconda foto"); return 1; }
        size_t W = CGImageGetWidth(p), H = CGImageGetHeight(p); uint8_t *f[2]; CGImageRef im[2] = { p, p2 }; CGColorSpaceRef cs = CGColorSpaceCreateDeviceRGB();
        for (int j = 0; j < 2; j++) { f[j] = calloc(W * H, 4); CGContextDrawImage(CGBitmapContextCreate(f[j], W, H, 8, W * 4, cs, kCGImageAlphaNoneSkipLast), CGRectMake(0, 0, W, H), im[j]); }
        size_t alto[4] = { 0, MIN(H, (size_t)(190 * k)), H > 30 * k ? H - (size_t)(30 * k) : H, H }; const char *nomi[] = { "barra", "documento", "riga in basso" };
        for (int z = 0; z < 3; z++) { if (alto[z + 1] <= alto[z]) continue;
            double n = 0, lievi = 0, forti = 0, media[2][3] = {{0}}; int massimo = 0; NSMutableSet *colori[2] = { [NSMutableSet set], [NSMutableSet set] };
            for (size_t y = alto[z]; y < alto[z + 1]; y++) for (size_t x = 0; x < W; x++) { const uint8_t *a = f[0] + 4 * (y * W + x), *b = f[1] + 4 * (y * W + x); int d = 0;
                for (int q = 0; q < 3; q++) { d = MAX(d, abs(a[q] - b[q])); media[0][q] += a[q]; media[1][q] += b[q]; } n++; lievi += d > 16; forti += d > 64; massimo = MAX(massimo, d);
                for (int j = 0; j < 2; j++) { const uint8_t *g = j ? b : a; [colori[j] addObject:@((g[0] >> 3) << 10 | (g[1] >> 3) << 5 | g[2] >> 3)]; } }
            // riquadri di 25x19 punti: se da una parte c'è un disegno e dall'altra una tinta unita, lì manca un pezzo
            size_t lx = (size_t)(25 * k), ly = (size_t)(19 * k); int riquadri = 0, manca[2] = { 0, 0 }, diversi = 0, scritti = 0; NSMutableString *dove = [NSMutableString string];
            for (size_t y = alto[z]; y + ly <= alto[z + 1]; y += ly) for (size_t x = 0; x + lx <= W; x += lx) { int lo[2] = { 255 * 3, 255 * 3 }, hi[2] = { 0, 0 }; double nd = 0; riquadri++;
                for (size_t yy = y; yy < y + ly; yy++) for (size_t xx = x; xx < x + lx; xx++) { int d = 0; for (int j = 0; j < 2; j++) { const uint8_t *g = f[j] + 4 * (yy * W + xx); int t = g[0] + g[1] + g[2]; lo[j] = MIN(lo[j], t); hi[j] = MAX(hi[j], t); }
                    for (int q = 0; q < 3; q++) d = MAX(d, abs(f[0][4 * (yy * W + xx) + q] - f[1][4 * (yy * W + xx) + q])); nd += d > 32; }
                BOOL piatto[2] = { hi[0] - lo[0] < 24, hi[1] - lo[1] < 24 }, vivo[2] = { hi[0] - lo[0] > 120, hi[1] - lo[1] > 120 };
                BOOL m0 = piatto[0] && vivo[1], m1 = piatto[1] && vivo[0], dd = nd > 0.1 * lx * ly; manca[0] += m0; manca[1] += m1; diversi += dd;
                if ((m0 || m1 || dd) && scritti++ < 40) [dove appendFormat:@" %.0f,%.0f", x / k, y / k]; }
            printf("  %s: punti diversi %.2f%%, molto diversi %.2f%%, scarto massimo %d; colori %lu e %lu; tinta media %.1f,%.1f,%.1f e %.1f,%.1f,%.1f; riquadri %d, diversi %d, vuoti solo nella prima %d, solo nella seconda %d;%s\n", nomi[z], 100 * lievi / n, 100 * forti / n, massimo,
                (unsigned long)colori[0].count, (unsigned long)colori[1].count, media[0][0] / n, media[0][1] / n, media[0][2] / n, media[1][0] / n, media[1][1] / n, media[1][2] / n, riquadri, diversi, manca[0], manca[1], dove.UTF8String); }
        return 0; }
    size_t w = CGImageGetWidth(p), h = CGImageGetHeight(p); uint32_t *b = calloc(w * h, 4), *n = calloc(1 << 24, 4);
    CGColorSpaceRef q = CGColorSpaceCreateDeviceRGB();
    CGContextRef x = CGBitmapContextCreate(b, w, h, 8, w * 4, q, kCGImageAlphaNoneSkipLast); CGContextDrawImage(x, CGRectMake(0, 0, w, h), p);
    size_t colori = 0, piu = 0; for (size_t j = 0; j < w * h; j++) { uint32_t *z = &n[b[j] & 0xffffff]; if (!(*z)++) colori++; if (*z > piu) piu = *z; }
    printf("misura %s: %zux%zu, colori %zu, punti diversi dal colore piu comune %.1f%%\n", v[3], w, h, colori, 100.0 * (w * h - piu) / (w * h));
    VNRecognizeTextRequest *t = [VNRecognizeTextRequest new]; t.recognitionLanguages = @[@"it-IT", @"en-US"]; NSError *e;
    [[[VNImageRequestHandler alloc] initWithCGImage:p options:@{}] performRequests:@[t] error:&e]; if (e) printf("  lettura: %s\n", e.localizedDescription.UTF8String);
    // Delle finestre di dialogo le scritte corte (servono le scelte che offre); delle altre solo le parole attese e le larghezze delle nostre righe
    const char *scritte = getenv("SCRITTE") ?: ""; BOOL dialogo = strstr(v[3], "NUIDialog") || !strcmp(scritte, "tutte"), cornice = !strcmp(scritte, "cornice");   // cornice: schede, avvisi e la colonna del menu File, mai il documento
    NSMutableSet *viste = [NSMutableSet set]; int m = 0;
    for (VNRecognizedTextObservation *o in t.results) { NSString *l = [o topCandidates:1].firstObject.string; if (!l.length) continue;
        for (NSString *z in [l.lowercaseString componentsSeparatedByCharactersInSet:NSCharacterSet.alphanumericCharacterSet.invertedSet]) if (z.length) [viste addObject:z];
        CGRect d = o.boundingBox; BOOL bordo = cornice && (d.origin.x * w / k < 230 || (1 - d.origin.y - d.size.height) * h / k < 190);
        if ((dialogo || bordo) && l.length <= 90 && m++ < 45) printf("  [%s]\n", l.UTF8String);
        if ([l hasPrefix:@"Modello"]) printf("  larga %.0f: %s\n", o.boundingBox.size.width * w / k, l.UTF8String); }
    NSArray *gruppi = @[@[@"schede", @"file home inserisci disegno progettazione layout riferimenti lettere revisione visualizza guida formule dati transizioni animazioni presentazione registra"],
                        @[@"documento", @"prova hackmate documento nostro modello misura larga nome numero uno due"],
                        @[@"accesso", @"accedi accesso account microsoft password posta elettronica telefono skype avanti crea opzioni"]];
    for (NSArray *g in gruppi) { int trovate = 0; NSMutableString *q2 = [NSMutableString string]; NSArray *p2 = [g[1] componentsSeparatedByString:@" "];
        for (NSString *z in p2) if ([viste containsObject:z]) { trovate++; [q2 appendFormat:@" %@", z]; }
        printf("  %s: %d parole su %lu:%s\n", [g[0] UTF8String], trovate, (unsigned long)p2.count, q2.UTF8String); }
    printf("  righe di testo lette: %lu\n", (unsigned long)t.results.count); return 0; } }
