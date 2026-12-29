// monta-dmg FILE.dmg: aggancia un'immagine disco con DiskImages2 di macOS e lascia che macOS la monti.
#import <Foundation/Foundation.h>
#import <objc/message.h>
#import <objc/runtime.h>
extern int hml_quarantena_presente(void);
@interface NSObject (DI2)
- (id)initWithURL:(NSURL *)u error:(NSError **)e;
- (void)setAutoMount:(BOOL)x;
- (NSString *)BSDName;
+ (BOOL)attachWithParams:(id)p handle:(id *)h error:(NSError **)e;
@end
int main(int argc, char **argv) { @autoreleasepool {
    if (argc != 2 || !hml_quarantena_presente()) { fprintf(stderr, "uso: monta-dmg FILE.dmg\n"); return 2; }
    if (![[NSBundle bundleWithPath:@"/System/Library/PrivateFrameworks/DiskImages2.framework"] load]) { fprintf(stderr, "manca DiskImages2\n"); return 3; }
    Class P = NSClassFromString(@"DIAttachParams"), D = NSClassFromString(@"DiskImages2");
    if (getenv("HML_ELENCO")) for (Class c in @[P, class_getSuperclass(P)]) { unsigned n; Method *m = class_copyMethodList(c, &n);
        for (unsigned i = 0; i < n; i++) printf("%s -%s\n", class_getName(c), sel_getName(method_getName(m[i]))); }
    NSError *e = nil; id h = nil;
    id p = [[P alloc] initWithURL:[NSURL fileURLWithPath:@(argv[1])] error:&e];
    if (!p) { fprintf(stderr, "non si apre: %s\n", e.description.UTF8String); return 4; }
    [p setAutoMount:YES];
    if (![D attachWithParams:p handle:&h error:&e]) { fprintf(stderr, "non si aggancia: %s\n", e.description.UTF8String); return 5; }
    printf("agganciato: %s\n", [h BSDName].UTF8String);
    return 0;
} }
