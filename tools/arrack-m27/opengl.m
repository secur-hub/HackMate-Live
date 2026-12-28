// Che OpenGL offre questo macOS (il DirectX 9 di Wine passa da lì).
#define GL_SILENCE_DEPRECATION
#import <OpenGL/OpenGL.h>
#import <OpenGL/gl.h>
#include <stdio.h>
int main(void) {
    CGLPixelFormatAttribute a[2][4] = {{kCGLPFAAccelerated, kCGLPFAOpenGLProfile, (CGLPixelFormatAttribute)kCGLOGLPVersion_GL4_Core, 0}, {kCGLPFAAllowOfflineRenderers, 0}}; int trovati = 0;
    for (int i = 0; i < 2; i++) {
        CGLPixelFormatObj p = NULL; GLint n = 0; CGLContextObj c = NULL; CGLError e = CGLChoosePixelFormat(a[i], &p, &n);
        if (!e && p && !CGLCreateContext(p, NULL, &c) && c) { CGLSetCurrentContext(c); trovati++; printf("OpenGL %s: %s | %s\n", i ? "di base" : "accelerato 4", glGetString(GL_RENDERER), glGetString(GL_VERSION)); }
        else printf("OpenGL %s: no (%s)\n", i ? "di base" : "accelerato 4", CGLErrorString(e));
    }
    return !trovati;
}
