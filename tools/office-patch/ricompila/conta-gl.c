// Solo per le prove: conta i programmi OpenGL che Wine compila e collega, con un'impronta del sorgente per riconoscere quelli uguali.
// Scrive sull'uscita degli errori:  HMLG C impronta lunghezza ms   (compilato)   HMLG L ms   (collegato)   HMLG X   (contesto nuovo)
//   clang -arch x86_64 -dynamiclib -O1 -framework OpenGL -o conta-gl.dylib conta-gl.c      (si usa con DYLD_INSERT_LIBRARIES)
#define GL_SILENCE_DEPRECATION
#include <OpenGL/OpenGL.h>
#include <OpenGL/gl3.h>
#include <dlfcn.h>
#include <mach/mach_time.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
static struct { uint32_t f; int n; } visti[1 << 16];
static double ms(uint64_t da) { static mach_timebase_info_data_t b; if (!b.denom) mach_timebase_info(&b); return (mach_absolute_time() - da) * 1e-6 * b.numer / b.denom; }
static void sorgente(GLuint s, GLsizei n, const GLchar *const *t, const GLint *l) {
    uint32_t f = 2166136261u; int tot = 0; for (int i = 0; i < n; i++) { int k = l && l[i] >= 0 ? l[i] : (int)strlen(t[i]); for (int j = 0; j < k; j++) f = (f ^ (unsigned char)t[i][j]) * 16777619u; tot += k; }
    visti[s & 65535].f = f; visti[s & 65535].n = tot; glShaderSource(s, n, t, l);
}
static void compila(GLuint s) { uint64_t a = mach_absolute_time(); glCompileShader(s); double d = ms(a); dprintf(2, "HMLG C %08x %d %.1f\n", visti[s & 65535].f, visti[s & 65535].n, d); }
static void collega(GLuint p) { uint64_t a = mach_absolute_time(); glLinkProgram(p); double d = ms(a); dprintf(2, "HMLG L %.1f\n", d); }
static CGLError contesto(CGLPixelFormatObj p, CGLContextObj c, CGLContextObj *n) { dprintf(2, "HMLG X\n"); return CGLCreateContext(p, c, n); }
static void *cerca(void *m, const char *n) {      // Wine chiede le funzioni di OpenGL per nome; per tutte le altre chi chiama resta lo stesso
    if (n && n[0] == 'g' && n[1] == 'l') { if (!strcmp(n, "glShaderSource")) return (void *)sorgente; if (!strcmp(n, "glCompileShader")) return (void *)compila; if (!strcmp(n, "glLinkProgram")) return (void *)collega; }
    __attribute__((musttail)) return dlsym(m, n);
}
__attribute__((used, section("__DATA,__interpose"))) static const struct { const void *n, *v; } cambi[] = {{(const void *)cerca, (const void *)dlsym}, {(const void *)contesto, (const void *)CGLCreateContext}};
