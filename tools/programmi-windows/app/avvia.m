// L'avviatore dentro ogni piccola app: trova Programmi Windows e gli passa la mano. Cambia il meno possibile, perché resta quello
// anche quando Programmi Windows viene aggiornato o spostato.
#import <AppKit/AppKit.h>
#include <dlfcn.h>
int main(void) { @autoreleasepool {
    NSFileManager *f = NSFileManager.defaultManager; NSMutableArray<NSString *> *posti = [NSMutableArray array];
    NSString *scritto = [NSString stringWithContentsOfFile:[@"~/Library/Application Support/Programmi Windows/app.txt" stringByExpandingTildeInPath] encoding:NSUTF8StringEncoding error:NULL];
    NSString *prima = [NSBundle.mainBundle objectForInfoDictionaryKey:@"HMLApp"], *id = @"org.hackmate.programmi-windows";
    if (scritto) [posti addObject:[scritto stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceAndNewlineCharacterSet]];
    if (prima) [posti addObject:prima];
    [posti addObjectsFromArray:@[@"/Applications/Programmi Windows.app", [@"~/Applications/Programmi Windows.app" stringByExpandingTildeInPath]]];
    for (NSURL *u in [NSWorkspace.sharedWorkspace URLsForApplicationsWithBundleIdentifier:id]) if (![u.path containsString:@"/.Trash"]) [posti addObject:u.path];
    for (NSString *p in posti) {
        NSString *l = [p stringByAppendingPathComponent:@"Contents/Frameworks/libProgrammi.dylib"];
        if (![f fileExistsAtPath:l]) continue;
        void *h = dlopen(l.fileSystemRepresentation, RTLD_NOW); int (*avvia)(void) = h ? (int (*)(void))dlsym(h, "pw_avviatore") : NULL;
        if (avvia) return avvia();
        NSLog(@"%s", dlerror());
    }
    [NSApplication sharedApplication]; NSAlert *a = [NSAlert new];
    a.messageText = [NSString stringWithFormat:@"«%@» non può partire: manca Programmi Windows", [NSBundle.mainBundle objectForInfoDictionaryKey:@"CFBundleName"]];
    a.informativeText = @"Rimetti l'app Programmi Windows nella cartella Applicazioni e riprova. I programmi installati e i documenti sono ancora al loro posto.";
    [NSApp activateIgnoringOtherApps:YES]; [a runModal]; return 1;
} }
