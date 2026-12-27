// Elenco delle finestre sullo schermo (solo programma e misure): dice se macOS vede la finestra di Wine.
#import <Cocoa/Cocoa.h>
int main(void) { @autoreleasepool {
    NSArray *l = CFBridgingRelease(CGWindowListCopyWindowInfo(kCGWindowListOptionOnScreenOnly, kCGNullWindowID));
    printf("finestre %lu\n", (unsigned long)l.count);
    for (NSDictionary *w in l) { CGRect r; CGRectMakeWithDictionaryRepresentation((__bridge CFDictionaryRef)w[(id)kCGWindowBounds], &r);
        printf("%s livello %d %.0fx%.0f\n", [w[(id)kCGWindowOwnerName] UTF8String] ?: "?", [w[(id)kCGWindowLayer] intValue], r.size.width, r.size.height); }
} return 0; }
