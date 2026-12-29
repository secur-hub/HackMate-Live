/* Solo per le prove. Segna in che ordine Cocoa cambia, ridisegna e riempie la superficie OpenGL di Wine, e prova due rimedi senza ricompilare
 * winemac.so. Si carica con DYLD_INSERT_LIBRARIES; HMF_SPIA=1 scrive gli eventi, HMF_R=1..9 sceglie il rimedio. Nessun file di Apple serve per compilarla.
 *   V setView  C clearDrawable  U update  F/f presenta, inizio e fine  S misura della vista  N da ridisegnare  W viewWillDraw  L updateLayer  H nascosta  B ritaglio, vista o buffer rimessi
 *   Z misura della vista azzerata  T vista tolta  q/Q disegno messo da parte, rimesso  O altro contenuto della finestra (quello di GDI) */
#include <dlfcn.h>
#include <execinfo.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
typedef void *id; typedef const char *SEL; typedef void (*IMP)(void);
typedef struct { double w, h; } Misura; typedef struct { double x, y, w, h; } Riquadro;
static id (*classe)(const char *); static SEL (*sel)(const char *); static id (*msg)(void);
static void *(*metodo)(id, SEL); static IMP (*codice)(void *); static const char *(*tipo)(void *);
static IMP (*metti)(id, SEL, IMP, const char *); static void *(*ivar)(id, const char *, void **);
static int spia, rimedio;
#define M0(r, o, s) ((r (*)(id, SEL))msg)(o, sel(s))
static void segna(char c)
{
    char b[48]; struct timespec t; if (!spia) return; clock_gettime(CLOCK_MONOTONIC, &t);
    write(2, b, snprintf(b, sizeof(b), "HMLV %.1f %c %c\n", t.tv_sec % 100000 * 1e3 + t.tv_nsec / 1e6, c, pthread_main_np() ? 'p' : 'd'));
}
static int cliente(id v) { id w = M0(id, v, "window"); return !w || M0(id, w, "contentView") != v; }   /* la vista di OpenGL, non quella di tutta la finestra */
static IMP i_zero, i_tolta, i_gdi, i_view, i_clear, i_update, i_flush, i_size, i_need, i_will, i_layer, i_hide, i_init, i_back;
static volatile int cambiata;
static void n_view(id s, SEL c, id v) { segna('V'); cambiata = 1; ((void (*)(id, SEL, id))i_view)(s, c, v); }
static void n_clear(id s, SEL c) { segna('C'); ((void (*)(id, SEL))i_clear)(s, c); }
static void n_update(id s, SEL c) { segna('U'); ((void (*)(id, SEL))i_update)(s, c); }
static __thread int salta; static void riprendi(id);
static void n_flush(id s, SEL c) { riprendi(s); if (salta) { salta = 0; segna('x'); return; } segna('F'); ((void (*)(id, SEL))i_flush)(s, c); segna('f'); }
static void n_size(id s, SEL c, Misura m) { if (cliente(s)) segna('S'); ((void (*)(id, SEL, Misura))i_size)(s, c, m); }
static void n_zero(id s, SEL c, const int *m) { if (!m[0]) segna('Z'); ((void (*)(id, SEL, const int *))i_zero)(s, c, m); }
static void n_tolta(id s, SEL c) { if (cliente(s)) segna('T'); ((void (*)(id, SEL))i_tolta)(s, c); }
static void n_gdi(id s, SEL c, id v) { segna('O'); ((void (*)(id, SEL, id))i_gdi)(s, c, v); }
static void n_will(id s, SEL c) { if (cliente(s)) segna('W'); ((void (*)(id, SEL))i_will)(s, c); }
static void n_layer(id s, SEL c) { if (cliente(s)) segna('L'); ((void (*)(id, SEL))i_layer)(s, c); }
static void n_hide(id s, SEL c, signed char h) { if (cliente(s)) segna(h ? 'H' : 'h'); ((void (*)(id, SEL, signed char))i_hide)(s, c, h); }
static void n_need(id s, SEL c, signed char y)
{
    /* rimedio 1: una vista già disegnata da OpenGL non ha niente di suo da ridisegnare */
    if (rimedio == 1 && y && cliente(s) && M0(signed char, s, "everHadGLContext"))
    {
        void *attesa = NULL; ivar(s, "pendingGlContexts", &attesa);
        if (!attesa || !M0(unsigned long, attesa, "count")) { segna('n'); return; }
    }
    if (cliente(s)) segna('N'); ((void (*)(id, SEL, signed char))i_need)(s, c, y);
}
static id n_init(id s, SEL c, Riquadro r)
{
    id v = ((id (*)(id, SEL, Riquadro))i_init)(s, c, r);
    if (rimedio == 1 && v) ((void (*)(id, SEL, long))msg)(v, sel("setLayerContentsRedrawPolicy:"), 1);   /* solo quando lo si chiede, non a ogni cambio di misura */
    return v;
}
static __thread int salvato, r_prima[4], v_prima[4];
/* rimedio 9: 3 e 8, e se allo scambio la superficie va rifatta il disegno si copia da parte e si rimette in quella nuova (idea dell'agente «copia») */
static int chiama(const char *);
static __thread int q_fbo, q_rb, q_w, q_h;     /* un disegno da parte per ogni filo che disegna */
#define DISEGNATO (chiama("macdrv_surface_swap") || chiama("macdrv_surface_flush"))     /* la misura cambiata si applica prima ancora dello scambio, da wglSwapBuffers */
static void quadro(id s, int rimetti)
{
#define G(r, n, ...) static r (*n)(__VA_ARGS__); if (!n) n = (r (*)(__VA_ARGS__))dlsym(RTLD_DEFAULT, #n)
    G(void, glGetIntegerv, unsigned, int *); G(void, glBindFramebuffer, unsigned, unsigned); G(void, glGenFramebuffers, int, int *); G(void, glDeleteFramebuffers, int, int *); G(void, glGenRenderbuffers, int, int *);
    G(void, glDeleteRenderbuffers, int, int *); G(void, glBindRenderbuffer, unsigned, unsigned); G(void, glRenderbufferStorage, unsigned, unsigned, int, int); G(void, glFramebufferRenderbuffer, unsigned, unsigned, unsigned, unsigned);
    G(void, glBlitFramebuffer, int, int, int, int, int, int, int, int, unsigned, unsigned); G(void, glReadBuffer, unsigned); G(void, glDrawBuffer, unsigned); G(void, glEnable, unsigned); G(void, glDisable, unsigned);
    G(unsigned char, glIsEnabled, unsigned); G(void, glFlush, void); G(unsigned, glGetError, void); G(unsigned, glCheckFramebufferStatus, unsigned);
    int rb, rfb, dfb, buf, multi = 0, b[2]; void *t = NULL; unsigned stato = 0, errore; static int righe;
    unsigned char ritaglio = glIsEnabled(0x0C11), srgb = glIsEnabled(0x8DB9);
    glGetIntegerv(0x8CA7, &rb); glGetIntegerv(0x8CAA, &rfb); glGetIntegerv(0x8CA6, &dfb); glBindFramebuffer(0x8D40, 0); glGetIntegerv(0x80A9, &multi);
    if (ritaglio) glDisable(0x0C11);
    if (srgb) glDisable(0x8DB9);
    if (!rimetti && !multi)
    {
        ivar(s, "backing_size", &t); memcpy(b, &t, sizeof(b)); q_w = b[0]; q_h = b[1];
        if (q_w && q_h)
        {
            glGenRenderbuffers(1, &q_rb); glBindRenderbuffer(0x8D41, q_rb); glRenderbufferStorage(0x8D41, 0x8058, q_w, q_h);
            glGenFramebuffers(1, &q_fbo); glBindFramebuffer(0x8CA9, q_fbo); glFramebufferRenderbuffer(0x8CA9, 0x8CE0, 0x8D41, q_rb); stato = glCheckFramebufferStatus(0x8CA9);
            glGetIntegerv(0x0C02, &buf); glReadBuffer(0x0405); glBlitFramebuffer(0, 0, q_w, q_h, 0, 0, q_w, q_h, 0x4000, 0x2600); glReadBuffer(buf); segna('q');
        }
    }
    else if (rimetti && q_fbo)
    {
        glBindFramebuffer(0x8CA8, q_fbo); glGetIntegerv(0x0C01, &buf); glDrawBuffer(0x0405); glBlitFramebuffer(0, 0, q_w, q_h, 0, 0, q_w, q_h, 0x4000, 0x2600); glDrawBuffer(buf);
        glDeleteFramebuffers(1, &q_fbo); glDeleteRenderbuffers(1, &q_rb); q_fbo = 0; segna('Q');
    }
    if (ritaglio) glEnable(0x0C11);
    if (srgb) glEnable(0x8DB9);
    glBindRenderbuffer(0x8D41, rb); glBindFramebuffer(0x8CA8, rfb); glBindFramebuffer(0x8CA9, dfb); glFlush(); errore = glGetError();
    if (righe++ < 20 || errore) fprintf(stderr, "HMLV misure: disegno %s %dx%d stato %x errore %x\n", rimetti ? "rimesso" : "da parte", q_w, q_h, stato, errore);
}
static void salva(void)     /* rimedio 8: ritaglio e vista com'erano prima del cambio di superficie; dopo, macOS li ha già portati alla misura della finestra */
{
    static void (*prendi)(unsigned, int *); static void *(*corrente)(void);
    if (rimedio < 8 || pthread_main_np() || cambiata) return;
    if (!prendi) { corrente = dlsym(RTLD_DEFAULT, "CGLGetCurrentContext"); prendi = dlsym(RTLD_DEFAULT, "glGetIntegerv"); }
    if (corrente()) { prendi(0x0C10, r_prima); prendi(0x0BA2, v_prima); salvato = 1; }
}
static void n_back(id s, SEL c, const void *m)
{
    if (m && M0(id, s, "view") && M0(id, M0(id, s, "class"), "dummyView") != M0(id, s, "view")) salva();     /* al primo aggancio non c'è ancora niente da conservare */
    if (m && rimedio == 9 && !pthread_main_np() && !cambiata && !q_fbo && M0(id, s, "view"))
    {
        void *t = NULL; int b[2]; const Misura *z = m; ivar(s, "backing_size", &t); memcpy(b, &t, sizeof(b));
        if ((b[0] != (int)z->w || b[1] != (int)z->h || M0(signed char, s, "needsReattach")) && z->w > 0 && z->h > 0 && DISEGNATO) quadro(s, 0);
    }
    ((void (*)(id, SEL, const void *))i_back)(s, c, m);
    /* rimedio 2: chiudi il ridisegno della finestra prima di lasciar disegnare l'altro filo */
    if (rimedio == 2 && m && pthread_main_np() && M0(id, s, "view"))
    {
        id w = M0(id, M0(id, s, "view"), "window"); if (w) M0(void, w, "displayIfNeeded");
        M0(void, classe("CATransaction"), "flush"); segna('R');
    }
}
/* rimedio 3: il riaggancio dimentica la misura della superficie e la presentazione dopo la ricrea vuota; qui la rimette, come farà la patch.
 * rimedio 4: in più, se il riaggancio arriva fra il disegno e la presentazione, prima presenta e poi riaggancia. */
static IMP i_leave; static __thread int salta;
static int chiama(const char *nome)
{
    void *p[24]; Dl_info d; int n = backtrace(p, 24);
    for (int i = 1; i < n; i++) if (dladdr(p[i], &d) && d.dli_sname && strstr(d.dli_sname, nome)) return 1;
    return 0;
}
static void n_leave(id s, SEL c)
{
    int riaggancio = rimedio >= 3 && chiama("macdrv_update_opengl_context"); void *t = NULL; int b[2]; Misura m;
    ivar(s, "backing_size", &t); memcpy(b, &t, sizeof(b)); m.w = b[0]; m.h = b[1]; segna(riaggancio ? 'A' : 'D');
    if (riaggancio && rimedio >= 4 && rimedio != 9 && chiama("macdrv_surface_swap")) { M0(void, s, "flushBuffer"); salta = 1; }
    if (riaggancio && rimedio == 9 && !pthread_main_np() && !q_fbo && DISEGNATO) { salva(); quadro(s, 0); }     /* arrivato tardi: si rimette in n_flush */
    ((void (*)(id, SEL))i_leave)(s, c);
    if (riaggancio) ((void (*)(id, SEL, const void *))msg)(s, sel("wine_updateBackingSize:"), &m);
}
/* rimedi 5, 6 e 7: come il 4, e quando la superficie è cambiata mentre si disegna in un altro buffer, OpenGL ritaglia il primo disegno alla
 * misura della finestra. Prima di disegnare: 5 riattacca il buffer, 6 rimette ritaglio e vista, 7 tutti e due;
 * nessuno basta, perché quei valori sono già sbagliati: l'8 li legge prima del cambio e li rimette dopo */
static IMP i_make; static volatile int cambiata;
static void riprendi(id s)
{
    static void (*taglia)(int, int, int, int), (*vista)(int, int, int, int);
    if (rimedio != 9 || pthread_main_np()) return;
    if (q_fbo) quadro(s, 1);
    if (!salvato || !cambiata) return;
    if (!taglia) { vista = dlsym(RTLD_DEFAULT, "glViewport"); taglia = dlsym(RTLD_DEFAULT, "glScissor"); }
    taglia(r_prima[0], r_prima[1], r_prima[2], r_prima[3]); vista(v_prima[0], v_prima[1], v_prima[2], v_prima[3]); salvato = 0; cambiata = 0; segna('B');
}
static void n_make(id s, SEL c)
{
    static void (*prendi)(unsigned, int *), (*attacca)(unsigned, unsigned), (*taglia)(int, int, int, int), (*vista)(int, int, int, int); static int righe; int b = 0, t[4] = {0}, v[4] = {0};
    ((void (*)(id, SEL))i_make)(s, c);
    if (pthread_main_np()) return;
    if (!cambiata && !q_fbo) { salvato = 0; return; }
    cambiata = 0;
    if (!prendi) { attacca = dlsym(RTLD_DEFAULT, "glBindFramebuffer"); taglia = dlsym(RTLD_DEFAULT, "glScissor"); vista = dlsym(RTLD_DEFAULT, "glViewport"); prendi = dlsym(RTLD_DEFAULT, "glGetIntegerv"); }
    prendi(0x8CA6, &b); prendi(0x0C10, t); prendi(0x0BA2, v);
    if (righe++ < 40) fprintf(stderr, "HMLV misure: buffer %d, ritaglio %d %d %d %d, vista %d %d %d %d\n", b, t[0], t[1], t[2], t[3], v[0], v[1], v[2], v[3]);
    if (q_fbo) quadro(s, 1);
    if (rimedio >= 8 && salvato) { if (righe < 40) fprintf(stderr, "HMLV misure: prima ritaglio %d %d %d %d, vista %d %d %d %d\n", r_prima[0], r_prima[1], r_prima[2], r_prima[3], v_prima[0], v_prima[1], v_prima[2], v_prima[3]);
        taglia(r_prima[0], r_prima[1], r_prima[2], r_prima[3]); vista(v_prima[0], v_prima[1], v_prima[2], v_prima[3]); segna('B'); }
    salvato = 0;
    if (rimedio < 5 || rimedio >= 8 || !b) return;
    if (rimedio != 6) { attacca(0x8CA9, 0); attacca(0x8CA9, b); }
    if (rimedio != 5) { taglia(0, 0, 1, 1); taglia(t[0], t[1], t[2], t[3]); vista(0, 0, 1, 1); vista(v[0], v[1], v[2], v[3]); }
    segna('B');
}
static IMP cambia(id k, const char *n, void *nuovo)
{
    void *m = metodo(k, sel(n)); IMP v; if (!m) { fprintf(stderr, "HMLV manca %s\n", n); return NULL; }
    v = codice(m); metti(k, sel(n), (IMP)nuovo, tipo(m)); return v;
}
static void *cerca(void *x)
{
    id k, g, v; (void)x;
    for (;;) { usleep(2000); if ((classe = dlsym(RTLD_DEFAULT, "objc_getClass")) && (k = classe("WineOpenGLContext")) && (v = classe("WineContentView")) && (g = classe("NSOpenGLContext"))) break; }
    sel = dlsym(RTLD_DEFAULT, "sel_registerName"); msg = dlsym(RTLD_DEFAULT, "objc_msgSend"); metodo = dlsym(RTLD_DEFAULT, "class_getInstanceMethod");
    codice = dlsym(RTLD_DEFAULT, "method_getImplementation"); tipo = dlsym(RTLD_DEFAULT, "method_getTypeEncoding"); metti = dlsym(RTLD_DEFAULT, "class_replaceMethod"); ivar = dlsym(RTLD_DEFAULT, "object_getInstanceVariable");
#define X(i, k, n, f) i = codice(metodo(k, sel(n))); cambia(k, n, f)
    X(i_view, g, "setView:", n_view); X(i_clear, g, "clearDrawable", n_clear); X(i_update, g, "update", n_update); X(i_flush, g, "flushBuffer", n_flush);
    X(i_size, v, "setFrameSize:", n_size); X(i_need, v, "setNeedsDisplay:", n_need); X(i_will, v, "viewWillDraw", n_will); X(i_layer, v, "updateLayer", n_layer);
    X(i_hide, v, "setHidden:", n_hide); X(i_init, v, "initWithFrame:", n_init); X(i_back, k, "wine_updateBackingSize:", n_back); X(i_leave, k, "clearDrawableLeavingSurfaceOnScreen", n_leave);
    X(i_zero, v, "wine_setBackingSize:", n_zero); X(i_tolta, v, "removeFromSuperview", n_tolta); X(i_gdi, v, "setIOSurface:", n_gdi);
    X(i_make, g, "makeCurrentContext", n_make);
    fprintf(stderr, "HMLV pronta, rimedio %d\n", rimedio); return NULL;
}
__attribute__((constructor)) static void avvia(void)
{
    pthread_t t; spia = getenv("HMF_SPIA") != NULL; rimedio = getenv("HMF_R") ? atoi(getenv("HMF_R")) : 0;
    if (spia || rimedio) { pthread_create(&t, NULL, cerca, NULL); pthread_detach(t); }
}
