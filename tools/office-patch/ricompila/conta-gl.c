// Solo per le prove: conta i programmi OpenGL che Wine compila e collega, con un'impronta del sorgente per riconoscere quelli uguali.
// Scrive sull'uscita degli errori:  HMLG C impronta lunghezza ms   (compilato)   HMLG L ms   (collegato)   HMLG X   (contesto nuovo)   HMLG D   (disegno)
// Con HML_SORGENTI=CARTELLA salva anche i sorgenti, scritti da wined3d, e le coppie collegate insieme (servono a stati.c).
//   clang -arch x86_64 -dynamiclib -O1 -framework OpenGL -o conta-gl.dylib conta-gl.c      (si usa con DYLD_INSERT_LIBRARIES)
// Con HML_CPU=FILE (tenuto da segna-cpu) dopo ogni disegno aspetta che il compilatore di Apple abbia finito e scrive quanto ha lavorato e tutto lo stato:
//   HMLG S centesimi chiave=valore ...      così si vede quale valore nuovo lo fa ripartire
#define GL_SILENCE_DEPRECATION
#include <OpenGL/OpenGL.h>
#include <OpenGL/gl3.h>
#include <dlfcn.h>
#include <fcntl.h>
#include <mach/mach_time.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>
static struct { uint32_t f; int n; } visti[1 << 16];
static double ms(uint64_t da) { static mach_timebase_info_data_t b; if (!b.denom) mach_timebase_info(&b); return (mach_absolute_time() - da) * 1e-6 * b.numer / b.denom; }
static void sorgente(GLuint s, GLsizei n, const GLchar *const *t, const GLint *l) {
    uint32_t f = 2166136261u; int tot = 0; for (int i = 0; i < n; i++) { int k = l && l[i] >= 0 ? l[i] : (int)strlen(t[i]); for (int j = 0; j < k; j++) f = (f ^ (unsigned char)t[i][j]) * 16777619u; tot += k; }
    visti[s & 65535].f = f; visti[s & 65535].n = tot; glShaderSource(s, n, t, l);
    const char *d = getenv("HML_SORGENTI"); if (d) { char p[600]; GLint tipo; glGetShaderiv(s, GL_SHADER_TYPE, &tipo); snprintf(p, sizeof p, "%s/%08x.%s", d, f, tipo == GL_VERTEX_SHADER ? "vert" : tipo == GL_FRAGMENT_SHADER ? "frag" : "altro"); FILE *o = fopen(p, "wb"); if (o) { for (int i = 0; i < n; i++) fwrite(t[i], 1, l && l[i] >= 0 ? l[i] : strlen(t[i]), o); fclose(o); } }
}
static void compila(GLuint s) { uint64_t a = mach_absolute_time(); glCompileShader(s); double d = ms(a); dprintf(2, "HMLG C %08x %d %.1f\n", visti[s & 65535].f, visti[s & 65535].n, d); }
static void collega(GLuint p) { uint64_t a = mach_absolute_time(); glLinkProgram(p); double d = ms(a); dprintf(2, "HMLG L %.1f\n", d);
    const char *c = getenv("HML_SORGENTI"); if (c) { char q[600]; GLuint s[6]; GLsizei n = 0; GLint tipo; uint32_t v = 0, f = 0; glGetAttachedShaders(p, 6, &n, s); for (int i = 0; i < n; i++) { glGetShaderiv(s[i], GL_SHADER_TYPE, &tipo); if (tipo == GL_VERTEX_SHADER) v = visti[s[i] & 65535].f; if (tipo == GL_FRAGMENT_SHADER) f = visti[s[i] & 65535].f; }
        snprintf(q, sizeof q, "%s/coppie.txt", c); FILE *o = fopen(q, "a"); if (o) { if (v && f) fprintf(o, "%08x %08x\n", v, f); fclose(o); } } }
static volatile uint64_t *orologio(void) { static volatile uint64_t *m; static int fatto; if (!fatto) { fatto = 1; const char *n = getenv("HML_CPU"); int f = n ? open(n, O_RDONLY) : -1; if (f >= 0) { void *q = mmap(NULL, 16, PROT_READ, MAP_SHARED, f, 0); if (q != MAP_FAILED) m = q; } } return m; }
static uint64_t dopo_letture(volatile uint64_t *m, int n) { uint64_t da = m[0]; for (int i = 0; i < 2000 && m[0] < da + n; i++) usleep(2000); return m[1]; }
static int intero(GLenum q) { GLint v[4] = {0}; glGetIntegerv(q, v); return v[0]; }
#define P(...) do { if (k < (int)sizeof r - 400) k += snprintf(r + k, sizeof r - k, __VA_ARGS__); } while (0)
static void stato(GLenum m, GLsizei n, GLenum t) {
    volatile uint64_t *o = orologio(); if (!o) return; static __thread uint64_t prima; static char r[12000]; int k = 0; GLint v[16]; GLfloat f[4];
    glFinish(); uint64_t a = dopo_letture(o, 3), b; for (int i = 0; i < 300 && (b = dopo_letture(o, 6)) != a; i++) a = b;      // finché il compilatore non si ferma
    uint64_t speso = prima ? a - prima : 0; prima = a;
    CGLContextObj c = CGLGetCurrentContext(); static CGLContextObj cc[64]; int ci = 0; while (ci < 63 && cc[ci] && cc[ci] != c) ci++; cc[ci] = c;
    int prog = intero(GL_CURRENT_PROGRAM); P("contesto=%d prog=%d modo=%x n=%d indici=%x", ci, prog, m, n, t);
    GLint l = prog ? glGetUniformLocation(prog, "pos_fixup") : -1; if (l >= 0) { glGetUniformfv(prog, l, f); P(" fixup=%.9g,%.9g,%.9g,%.9g", f[0], f[1], f[2], f[3]); }
    P(" fusione=%d", glIsEnabled(GL_BLEND)); if (glIsEnabled(GL_BLEND)) P(":%x,%x,%x,%x,%x,%x", intero(GL_BLEND_SRC_RGB), intero(GL_BLEND_DST_RGB), intero(GL_BLEND_SRC_ALPHA), intero(GL_BLEND_DST_ALPHA), intero(GL_BLEND_EQUATION_RGB), intero(GL_BLEND_EQUATION_ALPHA));
    glGetFloatv(GL_BLEND_COLOR, f); P(" colorefusione=%g,%g,%g,%g", f[0], f[1], f[2], f[3]); GLboolean w[4]; glGetBooleanv(GL_COLOR_WRITEMASK, w); P(" maschera=%d%d%d%d", w[0], w[1], w[2], w[3]);
    static const struct { const char *n; GLenum e; } si[] = {{"profondita", GL_DEPTH_TEST}, {"stencil", GL_STENCIL_TEST}, {"ritaglio", GL_SCISSOR_TEST}, {"facce", GL_CULL_FACE}, {"srgb", GL_FRAMEBUFFER_SRGB}, {"campioni", GL_MULTISAMPLE}, {"copertura", GL_SAMPLE_ALPHA_TO_COVERAGE}, {"spinta", GL_POLYGON_OFFSET_FILL}, {"blocco", GL_DEPTH_CLAMP}, {"taglio0", GL_CLIP_DISTANCE0}, {"scarta", GL_RASTERIZER_DISCARD}, {"riparti", GL_PRIMITIVE_RESTART}, {"dither", GL_DITHER}, {"logica", GL_COLOR_LOGIC_OP}};
    for (int i = 0; i < (int)(sizeof si / sizeof *si); i++) P(" %s=%d", si[i].n, glIsEnabled(si[i].e));
    P(" fronte=%x", intero(GL_FRONT_FACE)); glGetIntegerv(GL_VIEWPORT, v); P(" zona=%d,%d,%d,%d", v[0], v[1], v[2], v[3]); glGetIntegerv(GL_SCISSOR_BOX, v); P(" forbice=%d,%d,%d,%d", v[0], v[1], v[2], v[3]);
    int unita = intero(GL_ACTIVE_TEXTURE), tl = intero(GL_DRAW_FRAMEBUFFER_BINDING), rl = intero(GL_READ_FRAMEBUFFER_BINDING); P(" tela=%d bersagli=%x,%x", tl, intero(GL_DRAW_BUFFER0), intero(GL_DRAW_BUFFER1));
    if (tl) { glGetFramebufferAttachmentParameteriv(GL_DRAW_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_FRAMEBUFFER_ATTACHMENT_OBJECT_TYPE, v); if (v[0] == GL_TEXTURE) { glGetFramebufferAttachmentParameteriv(GL_DRAW_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_FRAMEBUFFER_ATTACHMENT_OBJECT_NAME, v); glActiveTexture(GL_TEXTURE0 + 15); int s = intero(GL_TEXTURE_BINDING_2D); glBindTexture(GL_TEXTURE_2D, v[0]); GLint q[3]; glGetTexLevelParameteriv(GL_TEXTURE_2D, 0, GL_TEXTURE_INTERNAL_FORMAT, q); glGetTexLevelParameteriv(GL_TEXTURE_2D, 0, GL_TEXTURE_WIDTH, q + 1); glGetTexLevelParameteriv(GL_TEXTURE_2D, 0, GL_TEXTURE_HEIGHT, q + 2); glBindTexture(GL_TEXTURE_2D, s); P(" formatotela=%x misuratela=%dx%d", q[0], q[1], q[2]); } glGetFramebufferAttachmentParameteriv(GL_DRAW_FRAMEBUFFER, GL_DEPTH_ATTACHMENT, GL_FRAMEBUFFER_ATTACHMENT_OBJECT_TYPE, v); P(" conprofondita=%x", v[0]); }
    for (int i = 0; i < 5; i++) { glActiveTexture(GL_TEXTURE0 + i); int x = intero(GL_TEXTURE_BINDING_2D), y = intero(GL_SAMPLER_BINDING); P(" t%d=%d", i, x != 0); if (x) {
            GLint q[8]; glGetTexLevelParameteriv(GL_TEXTURE_2D, 0, GL_TEXTURE_INTERNAL_FORMAT, q); glGetTexLevelParameteriv(GL_TEXTURE_2D, 0, GL_TEXTURE_WIDTH, q + 1); glGetTexLevelParameteriv(GL_TEXTURE_2D, 0, GL_TEXTURE_HEIGHT, q + 2); glGetTexParameteriv(GL_TEXTURE_2D, GL_TEXTURE_SWIZZLE_RGBA, v); glGetTexParameteriv(GL_TEXTURE_2D, GL_TEXTURE_MAX_LEVEL, q + 3); glGetTexParameteriv(GL_TEXTURE_2D, GL_TEXTURE_BASE_LEVEL, q + 4); glGetTexParameteriv(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, q + 5);
            P(" t%dformato=%x t%dmisura=%dx%d t%dscambio=%x,%x,%x,%x t%dlivelli=%d-%d t%dfiltro=%x", i, q[0], i, q[1], q[2], i, v[0], v[1], v[2], v[3], i, q[4], q[3], i, q[5]); }
        P(" c%d=%d", i, y != 0); if (y) { GLint q[7]; static const GLenum e[] = {GL_TEXTURE_MIN_FILTER, GL_TEXTURE_MAG_FILTER, GL_TEXTURE_WRAP_S, GL_TEXTURE_WRAP_T, GL_TEXTURE_WRAP_R, GL_TEXTURE_COMPARE_MODE, GL_TEXTURE_COMPARE_FUNC}; for (int j = 0; j < 7; j++) glGetSamplerParameteriv(y, e[j], q + j); glGetSamplerParameterfv(y, GL_TEXTURE_BORDER_COLOR, f); P(" c%dvalori=%x,%x,%x,%x,%x,%x,%x c%dbordo=%g,%g,%g,%g", i, q[0], q[1], q[2], q[3], q[4], q[5], q[6], i, f[0], f[1], f[2], f[3]); } }
    glActiveTexture(unita); int blocchi = 0; if (prog) glGetProgramiv(prog, GL_ACTIVE_UNIFORM_BLOCKS, &blocchi); int cb = intero(GL_COPY_READ_BUFFER);
    for (int i = 0; i < blocchi && i < 6; i++) { GLint pt, bb; GLint64 da, lu; char nome[64]; GLfloat u[36] = {0}; glGetActiveUniformBlockName(prog, i, 64, NULL, nome); glGetActiveUniformBlockiv(prog, i, GL_UNIFORM_BLOCK_BINDING, &pt); glGetIntegeri_v(GL_UNIFORM_BUFFER_BINDING, pt, &bb); glGetInteger64i_v(GL_UNIFORM_BUFFER_START, pt, &da); glGetInteger64i_v(GL_UNIFORM_BUFFER_SIZE, pt, &lu); if (!bb) continue;
        glBindBuffer(GL_COPY_READ_BUFFER, bb); GLint64 tot = 0; glGetBufferParameteri64v(GL_COPY_READ_BUFFER, GL_BUFFER_SIZE, &tot); GLint64 z = lu ? lu : tot - da; if (z > (GLint64)sizeof u) z = sizeof u; if (z > 0) glGetBufferSubData(GL_COPY_READ_BUFFER, da, z, u);
        P(" %s-dove=%lld,%lld %s=", nome, (long long)da, (long long)lu, nome); for (int j = 0; j < (int)(z / 4); j++) { uint32_t g; memcpy(&g, u + j, 4); if (g && g < 65536) P("%si%u", j ? "," : "", g); else P("%s%.4g", j ? "," : "", u[j]); } }
    glBindBuffer(GL_COPY_READ_BUFFER, cb);
    for (int i = 0; i < 8; i++) { GLint q[7]; glGetVertexAttribiv(i, GL_VERTEX_ATTRIB_ARRAY_ENABLED, q); if (!q[0]) continue; static const GLenum e[] = {GL_VERTEX_ATTRIB_ARRAY_SIZE, GL_VERTEX_ATTRIB_ARRAY_TYPE, GL_VERTEX_ATTRIB_ARRAY_STRIDE, GL_VERTEX_ATTRIB_ARRAY_NORMALIZED, GL_VERTEX_ATTRIB_ARRAY_DIVISOR}; for (int j = 0; j < 5; j++) glGetVertexAttribiv(i, e[j], q + 1 + j); void *pp; glGetVertexAttribPointerv(i, GL_VERTEX_ATTRIB_ARRAY_POINTER, &pp); P(" v%d=%d,%x,%d,%d,%d,%lu", i, q[1], q[2], q[3], q[4], q[5], (unsigned long)pp); }
    (void)rl; int er = 0; while (glGetError() && er < 20) er++; dprintf(2, "HMLG S %llu %s errori=%d\n", (unsigned long long)speso, r, er);
}
static void d1(GLenum m, GLint a, GLsizei n) { dprintf(2, "HMLG D\n"); glDrawArrays(m, a, n); stato(m, n, 0); }
static void d2(GLenum m, GLsizei n, GLenum t, const void *i) { dprintf(2, "HMLG D\n"); glDrawElements(m, n, t, i); stato(m, n, t); }
static void d3(GLenum m, GLsizei n, GLenum t, const void *i, GLint b) { dprintf(2, "HMLG D\n"); glDrawElementsBaseVertex(m, n, t, i, b); stato(m, n, t); }
static CGLError contesto(CGLPixelFormatObj p, CGLContextObj c, CGLContextObj *n) { dprintf(2, "HMLG X\n"); return CGLCreateContext(p, c, n); }
static void *cerca(void *m, const char *n) {      // Wine chiede le funzioni di OpenGL per nome; per tutte le altre chi chiama resta lo stesso
    if (n && n[0] == 'g' && n[1] == 'l') { if (!strcmp(n, "glShaderSource")) return (void *)sorgente; if (!strcmp(n, "glCompileShader")) return (void *)compila; if (!strcmp(n, "glLinkProgram")) return (void *)collega;
        if (!strcmp(n, "glDrawArrays")) return (void *)d1; if (!strcmp(n, "glDrawElements")) return (void *)d2; if (!strcmp(n, "glDrawElementsBaseVertex")) return (void *)d3; }
    __attribute__((musttail)) return dlsym(m, n);
}
__attribute__((used, section("__DATA,__interpose"))) static const struct { const void *n, *v; } cambi[] = {{(const void *)cerca, (const void *)dlsym}, {(const void *)contesto, (const void *)CGLCreateContext}};
