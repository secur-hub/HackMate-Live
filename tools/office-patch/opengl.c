// Dice quale grafica offre questo Mac: schede, versione di OpenGL ed estensioni che servono al Direct3D di Wine.
//   clang -framework OpenGL -framework CoreGraphics opengl.c
#define GL_SILENCE_DEPRECATION
#include <CoreGraphics/CoreGraphics.h>
#include <OpenGL/OpenGL.h>
#include <OpenGL/CGLRenderers.h>
#include <OpenGL/gl3.h>
#include <stdio.h>
#include <string.h>
static void prova(const char *n, CGLPixelFormatAttribute *a, int tutte) {
    CGLPixelFormatObj p = NULL; CGLContextObj c = NULL; GLint q = 0, k = 0; CGLError e = CGLChoosePixelFormat(a, &p, &q);
    if (e || !p) { printf("%-34s nessun formato (%s)\n", n, CGLErrorString(e)); return; }
    e = CGLCreateContext(p, NULL, &c); if (e || !c) { printf("%-34s nessun contesto (%s)\n", n, CGLErrorString(e)); return; }
    CGLSetCurrentContext(c); printf("%-34s OpenGL %s, %s\n", n, glGetString(GL_VERSION), glGetString(GL_RENDERER)); if (!tutte) return;
    static const char *serve[] = {"GL_EXT_shader_integer_mix", "GL_ARB_polygon_offset_clamp", "GL_EXT_polygon_offset_clamp", "GL_ARB_shader_bit_encoding", "GL_ARB_texture_swizzle", "GL_ARB_sampler_objects",
        "GL_ARB_texture_cube_map_array", "GL_ARB_draw_buffers_blend", "GL_ARB_compute_shader", "GL_ARB_texture_compression_bptc"};
    glGetIntegerv(GL_NUM_EXTENSIONS, &k); for (int i = 0; i < 10; i++) { int s = 0; for (int j = 0; j < k; j++) s |= !strcmp((const char *)glGetStringi(GL_EXTENSIONS, j), serve[i]); printf("     %-34s %s\n", serve[i], s ? "si" : "NO"); }
    for (int j = 0; j < k; j++) printf("%s ", glGetStringi(GL_EXTENSIONS, j)); puts("");
    // Texture fatte con un buffer, come quelle delle sfumature di Direct2D: dopo ognuna il contesto deve ancora funzionare.
    static const struct { const char *n; GLenum f; int o, usa; } t[] = {{"RGBA8", GL_RGBA8, 0, 0}, {"RGBA32F", GL_RGBA32F, 0, 0}, {"RGBA32F, mappato", GL_RGBA32F, 1, 0}, {"RGBA32F, 64 byte", GL_RGBA32F, 0, 64}, {"RGBA32F, mappato, 64 byte", GL_RGBA32F, 1, 64}};
    for (int i = 0; i < 5; i++) {
        GLuint bo = 0, tx = 0, dopo = 0; int g = t[i].usa ? t[i].usa : 4096; static float z[1024]; glGenBuffers(1, &bo); glBindBuffer(GL_TEXTURE_BUFFER, bo); glBufferData(GL_TEXTURE_BUFFER, g, t[i].o ? NULL : z, GL_STATIC_DRAW);
        if (t[i].o) { void *m = glMapBufferRange(GL_TEXTURE_BUFFER, 0, g, GL_MAP_WRITE_BIT | GL_MAP_FLUSH_EXPLICIT_BIT); if (m) { memcpy(m, z, g); glFlushMappedBufferRange(GL_TEXTURE_BUFFER, 0, g); glUnmapBuffer(GL_TEXTURE_BUFFER); } else printf("     mappa nulla\n"); }
        glGenTextures(1, &tx); glBindTexture(GL_TEXTURE_BUFFER, tx); glTexBuffer(GL_TEXTURE_BUFFER, t[i].f, bo); GLenum er = glGetError(); glGenTextures(1, &dopo);
        printf("     buffer come texture, %-26s buffer %u, texture %u, errore %x, dopo %u\n", t[i].n, bo, tx, er, dopo);
    }
}
int main(void) {
    CGOpenGLDisplayMask m = CGDisplayIDToOpenGLDisplayMask(CGMainDisplayID()); CGLRendererInfoObj r; GLint n = 0, id, ac, v; printf("schermo %u, maschera %x\n", CGMainDisplayID(), m);
    if (!CGLQueryRendererInfo(0xffffffff, &r, &n)) for (int i = 0; i < n; i++) { CGLDescribeRenderer(r, i, kCGLRPRendererID, &id); CGLDescribeRenderer(r, i, kCGLRPAccelerated, &ac); CGLDescribeRenderer(r, i, kCGLRPMajorGLVersion, &v); printf("scheda %d: %08x, accelerata %d, OpenGL %d\n", i, id, ac, v); }
    CGLPixelFormatAttribute a[] = {kCGLPFADisplayMask, m, kCGLPFAAccelerated, kCGLPFAOpenGLProfile, (CGLPixelFormatAttribute)kCGLOGLPVersion_GL4_Core, 0};
    CGLPixelFormatAttribute b[] = {kCGLPFARendererID, kCGLRendererGenericFloatID, kCGLPFAOpenGLProfile, (CGLPixelFormatAttribute)kCGLOGLPVersion_GL4_Core, 0};
    CGLPixelFormatAttribute c[] = {kCGLPFAMinimumPolicy, kCGLPFAClosestPolicy, kCGLPFARendererID, kCGLRendererGenericFloatID, kCGLPFADoubleBuffer, kCGLPFAColorSize, 32, kCGLPFAAlphaSize, 8, kCGLPFADepthSize, 24, kCGLPFAStencilSize, 8, kCGLPFAOpenGLProfile, (CGLPixelFormatAttribute)kCGLOGLPVersion_GL4_Core, 0};
    CGLPixelFormatAttribute d[] = {kCGLPFAOpenGLProfile, (CGLPixelFormatAttribute)kCGLOGLPVersion_GL4_Core, 0};
    prova("accelerata, come Wine all'avvio", a, 1); prova("fatta dal processore", b, 1); prova("dal processore, come Wine", c, 0); prova("senza richieste", d, 1); return 0;
}
