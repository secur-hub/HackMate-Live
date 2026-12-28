// Quanto ci mette OpenGL ad aprirsi fuori da Wine, con la stessa richiesta di init_context in winemac.drv.
//   sonda-gl          una riga con i tempi in millisecondi, poi esce
//   sonda-gl tieni    apre un contesto e resta lì finché non lo si ferma
//   clang -arch x86_64 -framework OpenGL -framework CoreGraphics -o sonda-gl sonda-gl.c
#define GL_SILENCE_DEPRECATION
#include <CoreGraphics/CoreGraphics.h>
#include <OpenGL/OpenGL.h>
#include <OpenGL/gl.h>
#include <stdio.h>
#include <time.h>
#include <unistd.h>
static double ora(void) { return clock_gettime_nsec_np(CLOCK_UPTIME_RAW) / 1e6; }
int main(int n, char **a) {
    (void)a;
    CGLPixelFormatAttribute con[] = {kCGLPFADisplayMask, CGDisplayIDToOpenGLDisplayMask(CGMainDisplayID()), kCGLPFAAccelerated, kCGLPFAOpenGLProfile,
                                     (CGLPixelFormatAttribute)kCGLOGLPVersion_Legacy, 0};
    CGLPixelFormatAttribute senza[] = {con[0], con[1], kCGLPFAOpenGLProfile, (CGLPixelFormatAttribute)kCGLOGLPVersion_Legacy, 0};
    CGLPixelFormatObj p = 0; CGLContextObj c = 0; GLint quanti = 0; CGLError e1, e2, e3 = 0;
    double t0 = ora(); e1 = CGLChoosePixelFormat(con, &p, &quanti);
    double t1 = ora(); e2 = p ? e1 : CGLChoosePixelFormat(senza, &p, &quanti);
    double t2 = ora(); if (p) e3 = CGLCreateContext(p, 0, &c); if (c) CGLSetCurrentContext(c);
    double t3 = ora();
    printf("accelerata %.0f ms (errore %d), senza %.0f ms (errore %d), contesto %.0f ms (errore %d), %s\n", t1 - t0, e1, t2 - t1, e2, t3 - t2, e3,
           c ? (const char *)glGetString(GL_RENDERER) : "nessun contesto");
    fflush(stdout);
    if (n > 1) for (;;) pause();
    return !c;
}
