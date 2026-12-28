// Due contesti OpenGL con le risorse in comune: il secondo vede anche i framebuffer del primo? (serve a win32u)
#include <OpenGL/OpenGL.h>
#include <OpenGL/gl3.h>
#include <stdio.h>
static void prova(const char *n, int profilo) {
    CGLPixelFormatAttribute a[] = {kCGLPFAOpenGLProfile, (CGLPixelFormatAttribute)profilo, kCGLPFAAllowOfflineRenderers, 0};
    CGLPixelFormatObj f; GLint k; CGLContextObj x, y; GLuint fb, t; unsigned p = 0;
    if (CGLChoosePixelFormat(a, &f, &k) || !f || CGLCreateContext(f, NULL, &x) || CGLCreateContext(f, x, &y)) { printf("FBO %s: contesto non creato\n", n); return; }
    CGLSetCurrentContext(x); printf("FBO %s: %s\n", n, glGetString(GL_RENDERER));
    glGenTextures(1, &t); glBindTexture(GL_TEXTURE_2D, t); glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, 16, 16, 0, GL_BGRA, GL_UNSIGNED_INT_8_8_8_8_REV, NULL);
    glGenFramebuffers(1, &fb); glBindFramebuffer(GL_FRAMEBUFFER, fb); glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, t, 0);
    glClearColor(1, 0, 1, 1); glClear(GL_COLOR_BUFFER_BIT); glFinish();
    CGLSetCurrentContext(y); while (glGetError()) {}
    int visto = glIsFramebuffer(fb); glBindFramebuffer(GL_FRAMEBUFFER, fb); unsigned e = glGetError(), s = glCheckFramebufferStatus(GL_FRAMEBUFFER);
    glReadPixels(3, 3, 1, 1, GL_BGRA, GL_UNSIGNED_INT_8_8_8_8_REV, &p);
    printf("FBO %s: visto %d errore %x stato %x punto %08x (giusto ffff00ff)\n", n, visto, e, s, p);
}
int main(void) { prova("legacy", (int)kCGLOGLPVersion_Legacy); prova("3.2", (int)kCGLOGLPVersion_3_2_Core); return 0; }
