// Solo per i Mac senza scheda grafica, come quelli di GitHub: lì OpenGL lo fa il processore, ma Wine all'avvio lo chiede
// «accelerato» e senza rinuncia del tutto. Se una richiesta fallisce, qui la si ripete senza quella pretesa.
// Su un Mac vero non serve e non cambia niente. Si usa con DYLD_INSERT_LIBRARIES e con la chiave
// HKCU\Software\Wine\Mac Driver, AllowSoftwareRendering = y.
//   clang -arch x86_64 -dynamiclib -framework OpenGL -o opengl-processore.dylib opengl-processore.c
#define GL_SILENCE_DEPRECATION
#include <OpenGL/OpenGL.h>
static int ha_valore(int a) {
    return a == kCGLPFAAuxBuffers || a == kCGLPFAColorSize || a == kCGLPFAAlphaSize || a == kCGLPFADepthSize || a == kCGLPFAStencilSize || a == kCGLPFAAccumSize ||
        a == kCGLPFASampleBuffers || a == kCGLPFASamples || a == kCGLPFARendererID || a == kCGLPFADisplayMask || a == kCGLPFAOpenGLProfile || a == kCGLPFAVirtualScreenCount;
}
static CGLError scegli(const CGLPixelFormatAttribute *a, CGLPixelFormatObj *p, GLint *n) {
    CGLError e = CGLChoosePixelFormat(a, p, n); CGLPixelFormatAttribute b[128];
    for (int giro = 0; (e || !*p) && giro < 2; giro++) {
        int j = 0;
        for (int i = 0; a[i] && j < 125; i++) {
            int v = ha_valore(a[i]), via = a[i] == kCGLPFAAccelerated || a[i] == kCGLPFANoRecovery || (giro && a[i] == kCGLPFADisplayMask);
            if (!via) { b[j++] = a[i]; if (v) b[j++] = a[i + 1]; }
            i += v;
        }
        b[j] = 0; e = CGLChoosePixelFormat(b, p, n);
    }
    return e;
}
__attribute__((used, section("__DATA,__interpose"))) static const struct { const void *nuovo, *vecchio; } cambio = {(const void *)scegli, (const void *)CGLChoosePixelFormat};
