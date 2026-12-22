// Driver finto, scritto da noi, per provare metal-analisi.py: un init che controlla più cose, con esito noto.
typedef signed char BOOL; typedef unsigned int u32; typedef const void *CFTypeRef; typedef struct objc_selector *SEL;
__attribute__((objc_root_class)) @interface Base { Class isa; } - (BOOL)initializeDevice:(void*)d sharedRef:(void*)s; - (id)coda; + (id)alloc; @end
@interface Finto : Base { @public u32 famiglia; void *mem; id q; } - (BOOL)pronta; - (int)scelta:(int)n; @end
extern CFTypeRef IORegistryEntryCreateCFProperty(u32 e, CFTypeRef k, CFTypeRef a, u32 o); extern CFTypeRef CFBundleGetBundleWithIdentifier(CFTypeRef);
extern int gpu_bundle_is_path_trusted(const char*); extern void CFRelease(CFTypeRef); extern void *malloc(unsigned long); extern void registra(const char*);
extern void chiama(void (^b)(void));
static __attribute__((noinline)) int controlla(u32 dev, void *s) { registra("inizio del controllo con una frase"); if (dev < 0x5900) return 0; if (gpu_bundle_is_path_trusted("/System/Library/x") != 0) return 0; return *(int*)((char*)s+0x40) + 1; }
@implementation Finto
- (BOOL)pronta { return mem != 0; }
- (int)scelta:(int)n { switch (n) { case 0: return 7; case 1: registra("a"); return 0; case 2: return 9; case 3: return 11; case 4: registra("b"); return 13; case 5: return 2; } return 0; }
- (BOOL)initializeDevice:(void*)d sharedRef:(void*)s {
  if (![super initializeDevice:d sharedRef:s]) return 0;
  CFTypeRef b = CFBundleGetBundleWithIdentifier((CFTypeRef)"com.finto.driver");
  if (!b) return 0;
  famiglia = *(u32*)((char*)d+0x18);
  if (!controlla(famiglia, s)) { registra("no"); return 0; }
  mem = malloc(4096); if (!mem) goto male;
  if (![self pronta]) goto male;
  chiama(^{ registra("blocco"); });
  q = [self coda]; if ([self scelta:famiglia] == 7) goto male;
  if (!(famiglia & 0x10)) return 0;
  return 1;
male: CFRelease(b); return 0; }
@end
