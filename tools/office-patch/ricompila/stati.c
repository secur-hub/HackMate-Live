// Fuori da Wine: quale cambio di stato fa lavorare di nuovo il compilatore dell'OpenGL software di Apple, con gli shader veri di wined3d?
//   stati CARTELLA      CARTELLA: i sorgenti scritti da conta-gl.dylib (IMPRONTA.vert, IMPRONTA.frag) e coppie.txt
//   clang -arch x86_64 -O1 -framework OpenGL -o stati stati.c
// Per ogni caso: venti disegni con quel cambio in mezzo, quanto resta fermo chi disegna e quanti secondi di processore usa CVMCompiler.
#define GL_SILENCE_DEPRECATION
#include <OpenGL/OpenGL.h>
#include <OpenGL/gl3.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#define N 20
static double ora(void) { return clock_gettime_nsec_np(CLOCK_UPTIME_RAW) / 1e6; }
static double cpu(void) { double s = 0; FILE *f = popen("ps -axo time=,comm= | awk '/CVMCompiler$/{split($1,a,\":\"); s+=a[1]*60+a[2]} END{printf \"%.2f\", s}'", "r"); if (!f || fscanf(f, "%lf", &s) != 1) s = -1; if (f) pclose(f); return s; }
static double calmo(void) { double a = cpu(), b; int n = 0; for (int i = 0; i < 90 && n < 2; i++) { sleep(1); b = cpu(); n = b == a ? n + 1 : 0; a = b; } return a; }
static char *leggi(const char *d, const char *n) { char p[1024]; snprintf(p, sizeof p, "%s/%s", d, n); FILE *f = fopen(p, "rb"); if (!f) return NULL; fseek(f, 0, SEEK_END); long k = ftell(f); rewind(f); char *s = calloc(1, k + 1); if (fread(s, 1, k, f) != (size_t)k) s[0] = 0; fclose(f); return s; }
static GLuint ombra(GLenum t, const char *s) { GLuint o = glCreateShader(t); GLint ok; glShaderSource(o, 1, &s, NULL); glCompileShader(o); glGetShaderiv(o, GL_COMPILE_STATUS, &ok); if (!ok) { char b[500]; glGetShaderInfoLog(o, 500, NULL, b); printf("ERRORE shader: %s\n", b); exit(3); } return o; }
static GLuint programma(const char *v, const char *f) {
    GLuint p = glCreateProgram(), a = ombra(GL_VERTEX_SHADER, v), b = ombra(GL_FRAGMENT_SHADER, f); GLint ok, n; glAttachShader(p, a); glAttachShader(p, b);
    for (int i = 0; i < 8; i++) { char s[20]; snprintf(s, 20, "vs_in%d", i); glBindAttribLocation(p, i, s); }
    glLinkProgram(p); glGetProgramiv(p, GL_LINK_STATUS, &ok); if (!ok) { char l[500]; glGetProgramInfoLog(p, 500, NULL, l); printf("ERRORE collegamento: %s\n", l); exit(3); }
    glUseProgram(p); int unita = 0; glGetProgramiv(p, GL_ACTIVE_UNIFORMS, &n);
    for (int i = 0; i < n; i++) { char s[200]; GLint q; GLenum t; glGetActiveUniform(p, i, 200, NULL, &q, &t, s); GLint l = glGetUniformLocation(p, s); if (l >= 0 && (t == GL_SAMPLER_2D || t == GL_SAMPLER_2D_ARRAY || t == GL_SAMPLER_1D)) glUniform1i(l, unita++); }
    glGetProgramiv(p, GL_ACTIVE_UNIFORM_BLOCKS, &n); for (int i = 0; i < n; i++) glUniformBlockBinding(p, i, i); return p;
}
static float caso_f(int *s) { *s = *s * 1103515245 + 12345; return (*s >> 16 & 1023) / 512.f - 1; }
static void riempi(float *f, int n, int seme) { for (int i = 0; i < n; i++) f[i] = caso_f(&seme); }
static float dati[16384]; static int L = 512, H = 512;
static GLuint tessuto(int l, int h) { GLuint t; glGenTextures(1, &t); glBindTexture(GL_TEXTURE_2D, t); glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, l, h, 0, GL_BGRA, GL_UNSIGNED_INT_8_8_8_8_REV, dati); glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAX_LEVEL, 0); glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR); return t; }
static GLuint tela(int l, int h) { GLuint t = tessuto(l > 64 ? 64 : l, 64), f; glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, l, h, 0, GL_BGRA, GL_UNSIGNED_INT_8_8_8_8_REV, NULL); glGenFramebuffers(1, &f); glBindFramebuffer(GL_FRAMEBUFFER, f); glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, t, 0); return f; }
static GLuint ubo(int seme) { static float f[16384]; GLuint b; riempi(f, 16384, seme); glGenBuffers(1, &b); glBindBuffer(GL_UNIFORM_BUFFER, b); glBufferData(GL_UNIFORM_BUFFER, sizeof f, f, GL_STREAM_DRAW); return b; }
static void aggancia_ubo(GLuint b, int da) { for (int i = 0; i < 4; i++) glBindBufferRange(GL_UNIFORM_BUFFER, i, b, da + i * 8192, 8192); }
static void vertici(int seme) { static float f[2048]; GLuint b; riempi(f, 2048, seme); glGenBuffers(1, &b); glBindBuffer(GL_ARRAY_BUFFER, b); glBufferData(GL_ARRAY_BUFFER, sizeof f, f, GL_STREAM_DRAW); for (int i = 0; i < 8; i++) { glEnableVertexAttribArray(i); glVertexAttribPointer(i, 4, GL_FLOAT, 0, 32, (void *)(size_t)(i * 8)); } }
int main(int argc, char **argv) {
    setvbuf(stdout, NULL, _IONBF, 0); if (argc < 2) return 9; char *c = leggi(argv[1], "coppie.txt"), nv[64] = "", nf[64] = "", v1[64], f1[64]; size_t grande = 0; if (!c) { printf("ERRORE: manca coppie.txt\n"); return 2; }
    for (char *r = strtok(c, "\n"); r; r = strtok(NULL, "\n")) if (sscanf(r, "%40s %40s", v1, f1) == 2) { strcat(v1, ".vert"); strcat(f1, ".frag"); char *s = leggi(argv[1], f1); if (s && strlen(s) > grande) { grande = strlen(s); strcpy(nv, v1); strcpy(nf, f1); } }
    char *sv = leggi(argv[1], nv), *sf = leggi(argv[1], nf); if (!sv || !sf) { printf("ERRORE: nessuna coppia\n"); return 2; } printf("shader %s, %s (%zu caratteri)\n", nv, nf, grande);
    CGLPixelFormatAttribute a[] = {kCGLPFAOpenGLProfile, (CGLPixelFormatAttribute)kCGLOGLPVersion_GL4_Core, kCGLPFAColorSize, 24, 0}; CGLPixelFormatObj p; CGLContextObj x, y; GLint q; CGLError e = CGLChoosePixelFormat(a, &p, &q); if (e || !p) { a[1] = (CGLPixelFormatAttribute)kCGLOGLPVersion_3_2_Core; e = CGLChoosePixelFormat(a, &p, &q); } if (e || !p) { printf("ERRORE formato %d\n", e); return 2; }
    if (CGLCreateContext(p, NULL, &x) || CGLCreateContext(p, x, &y)) return 2; CGLSetCurrentContext(x); printf("%s, %s\n", glGetString(GL_RENDERER), glGetString(GL_VERSION));
    riempi(dati, 16384, 7); GLuint vao, P2 = programma(sv, sf), P = programma(sv, sf), F = tela(L, H), B = ubo(1), T; glGenVertexArrays(1, &vao); glBindVertexArray(vao); vertici(3); aggancia_ubo(B, 0); T = tessuto(64, 64); { GLint l = glGetUniformLocation(P, "pos_fixup"); if (l >= 0) glUniform4f(l, 1, -1, 0, 0); } for (int i = 7; i >= 0; i--) { glActiveTexture(GL_TEXTURE0 + i); glBindTexture(GL_TEXTURE_2D, T); }
    GLuint camp[2]; glGenSamplers(2, camp); for (int i = 0; i < 2; i++) { glSamplerParameteri(camp[i], GL_TEXTURE_MIN_FILTER, i ? GL_LINEAR : GL_NEAREST); glSamplerParameteri(camp[i], GL_TEXTURE_MAG_FILTER, i ? GL_LINEAR : GL_NEAREST); }
    static const char *casi[] = {"primo", "uguale", "uguale-finish", "ubo-dati", "ubo-nuovo", "ubo-posizione", "texture-nuova", "texture-dati", "texture-misura", "campionatore", "tela-nuova", "tela-misura", "fusione-costante", "fusione-2-stati", "ritaglio", "zona", "vertici-nuovi", "uniforme-stesso", "uniforme", "uniforme", "uniforme-nuovi", "formato", "formato", "scambio", "senza-texture", "ubo-mappato", "indici", "2-programmi", "programma-nuovo", "maschera", "altro-contesto", "uguale", "ubo-dati", "tutto-insieme", "uguale"};
    double prima = calmo();
    for (int k = 0; k < (int)(sizeof casi / sizeof *casi); k++) {
        const char *n = casi[k]; double t0 = ora(), max = 0; int giri = k ? N : 1, tutto = !strcmp(n, "tutto-insieme");
#define E(s) (tutto || !strcmp(n, s))
        for (int i = 0; i < giri; i++) {
            double t = ora(); static float f[2048];
            if (E("ubo-dati")) { riempi(f, 2048, 100 + i); glBindBuffer(GL_UNIFORM_BUFFER, B); glBufferSubData(GL_UNIFORM_BUFFER, 0, sizeof f, f); }
            if (!strcmp(n, "ubo-nuovo")) aggancia_ubo(ubo(200 + i), 0);
            if (E("ubo-posizione")) aggancia_ubo(B, i % 8 * 256);
            if (E("texture-nuova")) { glActiveTexture(GL_TEXTURE0); tessuto(64, 64); }
            if (E("texture-dati")) { glActiveTexture(GL_TEXTURE0); glTexSubImage2D(GL_TEXTURE_2D, 0, 0, 0, 32, 32, GL_BGRA, GL_UNSIGNED_INT_8_8_8_8_REV, dati + i); }
            if (E("texture-misura")) { glActiveTexture(GL_TEXTURE0); tessuto(20 + i * 5, 30 + i * 3); }
            if (E("campionatore")) glBindSampler(0, camp[i % 2]);
            if (E("tela-nuova")) { glActiveTexture(GL_TEXTURE9); tela(L, H); glViewport(0, 0, L, H); }
            if (E("tela-misura")) { glActiveTexture(GL_TEXTURE9); tela(300 + i * 13, 200 + i * 7); }
            if (E("fusione-costante")) { glEnable(GL_BLEND); glBlendFunc(GL_CONSTANT_COLOR, GL_ONE_MINUS_SRC_ALPHA); glBlendColor(i / 20.f, 0, 0, 1); }
            if (E("fusione-2-stati")) { if (i % 2) glEnable(GL_BLEND); else glDisable(GL_BLEND); glBlendFunc(GL_ONE, GL_ONE_MINUS_SRC_ALPHA); }
            if (E("ritaglio")) { glEnable(GL_SCISSOR_TEST); glScissor(i, i, 200 + i, 180 + i); }
            if (E("zona")) glViewport(0, 0, 300 + i, 280 + i);
            if (E("vertici-nuovi")) vertici(300 + i);
            if (E("uniforme")) { GLint l = glGetUniformLocation(P, "pos_fixup"); if (l < 0) l = glGetUniformLocation(P, "ycorrection"); if (!i) printf("   (uniforme %d)\n", l); if (l >= 0) glUniform4f(l, 1, i % 2 ? 1 : -1, 0, 0); }
            if (!strncmp(n, "uniforme-", 9)) { GLint l = glGetUniformLocation(P, "pos_fixup"); int j = n[9] == 'n' ? i / 4 + 1 : 0; if (l >= 0) glUniform4f(l, 1, -1, j / 700.f, j / 500.f); }
            if (!strcmp(n, "formato")) { static float z[16384]; glActiveTexture(GL_TEXTURE0); if (i % 2) { tessuto(64, 64); glTexImage2D(GL_TEXTURE_2D, 0, GL_R8, 64, 64, 0, GL_RED, GL_UNSIGNED_BYTE, z); } else tessuto(64, 64); }
            if (!strcmp(n, "scambio")) { GLint z[] = {GL_ZERO, GL_ZERO, GL_ZERO, GL_RED}; glActiveTexture(GL_TEXTURE0); tessuto(64, 64); if (i % 2) glTexParameteriv(GL_TEXTURE_2D, GL_TEXTURE_SWIZZLE_RGBA, z); }
            if (!strcmp(n, "senza-texture")) { glActiveTexture(GL_TEXTURE1); glBindTexture(GL_TEXTURE_2D, i % 2 ? 0 : T); }
            if (!strcmp(n, "ubo-mappato")) { static float f[2048]; riempi(f, 2048, 300 + i); glBindBuffer(GL_UNIFORM_BUFFER, B); void *q = glMapBufferRange(GL_UNIFORM_BUFFER, 0, sizeof f, GL_MAP_WRITE_BIT | GL_MAP_INVALIDATE_RANGE_BIT | GL_MAP_FLUSH_EXPLICIT_BIT); if (q) { memcpy(q, f, sizeof f); glFlushMappedBufferRange(GL_UNIFORM_BUFFER, 0, sizeof f); glUnmapBuffer(GL_UNIFORM_BUFFER); } }
            if (E("2-programmi")) glUseProgram(i % 2 ? P2 : P);
            if (!strcmp(n, "programma-nuovo")) programma(sv, sf);
            if (E("maschera")) glColorMask(1, 1, 1, i % 2);
            if (!strcmp(n, "altro-contesto") && !i) { CGLSetCurrentContext(y); GLuint w; glGenVertexArrays(1, &w); glBindVertexArray(w); vertici(3); tela(L, H); glViewport(0, 0, L, H); glUseProgram(P); aggancia_ubo(B, 0); for (int j = 7; j >= 0; j--) { glActiveTexture(GL_TEXTURE0 + j); glBindTexture(GL_TEXTURE_2D, T); } }
            if (!strcmp(n, "indici")) { static const unsigned short ix[6] = {0, 1, 2, 2, 1, 3}; GLuint z; glGenBuffers(1, &z); glBindBuffer(GL_ELEMENT_ARRAY_BUFFER, z); glBufferData(GL_ELEMENT_ARRAY_BUFFER, sizeof ix, ix, GL_STATIC_DRAW); glDrawElementsBaseVertex(GL_TRIANGLES, 6, GL_UNSIGNED_SHORT, NULL, 0); } else glDrawArrays(GL_TRIANGLES, 0, 60); if (strcmp(n, "uguale")) glFinish(); t = ora() - t; if (t > max) max = t;
        }
        glFinish(); double ms = ora() - t0; GLenum er = glGetError(), st = glCheckFramebufferStatus(GL_FRAMEBUFFER); double dopo = calmo();
        printf("STATO %-17s %2d disegni, %7.0f ms, il più lungo %6.0f, compilatore %6.2f s%s\n", n, giri, ms, max, dopo - prima, er ? " (errore GL)" : st != GL_FRAMEBUFFER_COMPLETE ? " (tela incompleta)" : ""); prima = dopo;
        // si torna allo stato di partenza, con gli stessi oggetti
        CGLSetCurrentContext(x); glDisable(GL_BLEND); glDisable(GL_SCISSOR_TEST); glColorMask(1, 1, 1, 1); glBindSampler(0, 0); glUseProgram(P); glBindFramebuffer(GL_FRAMEBUFFER, F); glViewport(0, 0, L, H); aggancia_ubo(B, 0); { GLint l = glGetUniformLocation(P, "pos_fixup"); if (l >= 0) glUniform4f(l, 1, -1, 0, 0); } glActiveTexture(GL_TEXTURE1); glBindTexture(GL_TEXTURE_2D, T); glActiveTexture(GL_TEXTURE0); glBindTexture(GL_TEXTURE_2D, T); (void)P2;
    }
    printf("STATI FINITI\n"); return 0;
}
