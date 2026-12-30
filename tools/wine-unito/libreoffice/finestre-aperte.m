// Le finestre sullo schermo, una per riga: larghezza, altezza, programma. Solo numeri e nome del programma: niente titoli né immagini.
#import <Foundation/Foundation.h>
#import <CoreGraphics/CoreGraphics.h>
int main(void) {
    NSArray *f = CFBridgingRelease(CGWindowListCopyWindowInfo(kCGWindowListOptionOnScreenOnly | kCGWindowListExcludeDesktopElements, kCGNullWindowID));
    for (NSDictionary *w in f) {
        CGRect r = CGRectZero; CGRectMakeWithDictionaryRepresentation((__bridge CFDictionaryRef)w[(id)kCGWindowBounds], &r);
        if (![w[(id)kCGWindowLayer] intValue]) printf("%.0f %.0f %s\n", r.size.width, r.size.height, [w[(id)kCGWindowOwnerName] UTF8String] ?: "?");
    }
    return 0;
}
