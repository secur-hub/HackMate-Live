/*
 * HMLProvaGL — prova del renderer OpenGL accelerato Intel in macOS 27 (driver GL di Tahoe 26.7.3,
 * AppleIntelKBLGraphicsGLDriver ricostruito dalla cache). Lanciato da launchd (org.hackmate.provagl): aspetta che il
 * sistema sia partito, poi lancia se stesso una volta per ogni passo (un passo fermo o in crash non ferma gli altri)
 * e scrive tutto sulla console, una riga per fatto, che comincia con "HMLGL".
 *
 * Passi (argomento del programma):
 *   ambiente     versione, chiavi dell'acceleratore Intel nel registro di IOKit (IOGLBundleName...), file installati
 *   dlopen       dlopen di OpenGL, delle sue librerie, del driver GL di Tahoe, di libigdmd, di AppleMetalOpenGLRenderer
 *                (errori di dyld) e simboli d'ingresso dei driver
 *   renderer     CGLQueryRendererInfo su tutti gli schermi: ID, accelerato, in linea, memoria, versione GL
 *   schermo      lo schermo principale per OpenGL (CoreGraphics: CGMainDisplayID, maschera OpenGL)
 *   ctx NOME     CGLChoosePixelFormat con gli attributi NOME (sotto), CGLCreateContext, glGetString, disegno fuori
 *                schermo (FBO 64x64: glClear, un triangolo), glFinish, glReadPixels, con gli errori
 *
 * Framework presi con dlopen/dlsym: se manca un simbolo lo dice e va avanti. Nessun file Apple per costruirlo.
 */
#include <stdarg.h>
#include <stdint.h>
#include <stddef.h>

/* libSystem */
extern long write(int, const void *, size_t);
extern int close(int);
extern int open(const char *, int, ...);
extern unsigned int sleep(unsigned int);
extern int usleep(unsigned int);
extern void *dlopen(const char *, int);
extern void *dlsym(void *, const char *);
extern char *dlerror(void);
extern int vsnprintf(char *, size_t, const char *, va_list);
extern int snprintf(char *, size_t, const char *, ...);
extern int strcmp(const char *, const char *);
extern size_t strlen(const char *);
extern void *memset(void *, int, size_t);
extern int posix_spawn(int *, const char *, const void *, const void *, char *const[], char *const[]);
extern int waitpid(int, int *, int);
extern int kill(int, int);
extern int getpid(void);
extern char ***_NSGetEnviron(void);
extern int sysctlbyname(const char *, void *, size_t *, void *, size_t);
extern int access(const char *, int);
extern long time(long *);
struct tv { long s; int us; };
extern int gettimeofday(struct tv *, void *);

#define RTLD_NOW 2
#define RTLD_DEFAULT ((void *)-2)

static const char *passo = "principale";
static int fd = -1;

static void p(const char *fmt, ...)
{
	char riga[1400];
	int n = snprintf(riga, sizeof riga, "HMLGL[%d %s] ", getpid(), passo);
	va_list ap;
	va_start(ap, fmt);
	int m = vsnprintf(riga + n, sizeof riga - n - 2, fmt, ap);
	va_end(ap);
	if (m < 0) m = 0;
	n += m;
	if (n > (int)sizeof riga - 2) n = sizeof riga - 2;
	for (int i = 0; i < n; i++)
		if (riga[i] == '\n' || riga[i] == '\r') riga[i] = ' ';
	riga[n++] = '\n';
	/* la console si riapre per ogni riga: nel processo principale, aperta all'avvio, smette di scrivere dopo un po' */
	fd = open("/dev/console", 1 | 0x20000 | 4); /* O_WRONLY | O_NOCTTY | O_NONBLOCK */
	if (fd < 0 || write(fd, riga, n) < 0) write(1, riga, n);
	if (fd >= 0) close(fd);
}

static int strncmp_(const char *a, const char *b, size_t n)
{
	for (size_t i = 0; i < n; i++) {
		if (a[i] != b[i]) return (unsigned char)a[i] - (unsigned char)b[i];
		if (!a[i]) return 0;
	}
	return 0;
}

static const char *strstr_(const char *h, const char *a)
{
	size_t n = strlen(a);
	for (; *h; h++)
		if (!strncmp_(h, a, n)) return h;
	return 0;
}

static long ms(void)
{
	struct tv t;
	gettimeofday(&t, 0);
	return t.s * 1000 + t.us / 1000;
}

static void *apri(const char *path)
{
	void *h = dlopen(path, RTLD_NOW);
	if (!h) p("dlopen %s: ERRORE %s", path, dlerror());
	return h;
}

static void *sim(void *lib, const char *nome)
{
	void *f = lib ? dlsym(lib, nome) : 0;
	if (!f) f = dlsym(RTLD_DEFAULT, nome);
	if (!f) p("simbolo %s: MANCA", nome);
	return f;
}

/* ---------------------------------------------- CoreFoundation ---------------------------------------------- */
typedef const void *CFTypeRef;
#define UTF8 0x08000100u
static void *lib_cf, *lib_io, *lib_gl;
static CFTypeRef (*CFCopyDescription)(CFTypeRef);
static int (*CFStringGetCString)(CFTypeRef, char *, long, uint32_t);
static CFTypeRef (*CFStringCreateWithCString)(CFTypeRef, const char *, uint32_t);
static void (*CFRelease)(CFTypeRef);

static int carica_cf(void)
{
	lib_cf = apri("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation");
	CFCopyDescription = sim(lib_cf, "CFCopyDescription");
	CFStringGetCString = sim(lib_cf, "CFStringGetCString");
	CFStringCreateWithCString = sim(lib_cf, "CFStringCreateWithCString");
	CFRelease = sim(lib_cf, "CFRelease");
	return CFCopyDescription && CFStringGetCString && CFStringCreateWithCString && CFRelease;
}

static const char *descr(CFTypeRef o, char *buf, long n)
{
	if (!o) return "(nullo)";
	CFTypeRef s = CFCopyDescription(o);
	buf[0] = 0;
	if (s) {
		if (!CFStringGetCString(s, buf, n, UTF8)) snprintf(buf, n, "(descrizione troppo lunga)");
		CFRelease(s);
	}
	for (char *c = buf; *c; c++)
		if (*c == '\n' || *c == '\t') *c = ' ';
	return buf;
}

static void sysctl_testo(const char *nome)
{
	char v[300];
	size_t n = sizeof v - 1;
	if (sysctlbyname(nome, v, &n, 0, 0) == 0) {
		v[n] = 0;
		p("%s: %s", nome, v);
	} else {
		p("%s: (non leggibile)", nome);
	}
}

#define DRV_GL "/System/Library/Extensions/AppleIntelKBLGraphicsGLDriver.bundle/Contents/MacOS/AppleIntelKBLGraphicsGLDriver"
#define DRV_IGDMD "/System/Library/Extensions/AppleIntelKBLGraphicsGLDriver.bundle/Contents/MacOS/libigdmd.dylib"
#define DRV_MGL "/System/Library/Extensions/AppleMetalOpenGLRenderer.bundle/Contents/MacOS/AppleMetalOpenGLRenderer"
#define OGL "/System/Library/Frameworks/OpenGL.framework/Versions/A/"

/* ------------------------------------------------ ambiente ------------------------------------------------ */
static int ambiente(void)
{
	sysctl_testo("kern.osversion");
	sysctl_testo("kern.osproductversion");
	sysctl_testo("hw.model");
	sysctl_testo("machdep.cpu.brand_string");
	sysctl_testo("kern.bootargs");
	if (!carica_cf()) return 2;
	lib_io = apri("/System/Library/Frameworks/IOKit.framework/IOKit");
	CFTypeRef (*IOServiceMatching)(const char *) = sim(lib_io, "IOServiceMatching");
	int (*IOServiceGetMatchingServices)(uint32_t, CFTypeRef, uint32_t *) = sim(lib_io, "IOServiceGetMatchingServices");
	uint32_t (*IOIteratorNext)(uint32_t) = sim(lib_io, "IOIteratorNext");
	int (*IOObjectGetClass)(uint32_t, char *) = sim(lib_io, "IOObjectGetClass");
	CFTypeRef (*IORegistryEntryCreateCFProperty)(uint32_t, CFTypeRef, CFTypeRef, uint32_t) =
		sim(lib_io, "IORegistryEntryCreateCFProperty");
	int (*IOObjectRelease)(uint32_t) = sim(lib_io, "IOObjectRelease");
	if (!IOServiceMatching || !IOServiceGetMatchingServices || !IOIteratorNext || !IORegistryEntryCreateCFProperty)
		return 2;
	static const char *const CHIAVI[] = {"IOClass", "IOGLBundleName", "IOGLESBundleName", "MetalPluginName",
		"MetalPluginClassName", "IOAccelIndex", "IOAccelRevision", "IOAccelTypes", "IOSourceVersion",
		"IOVARendererID", "IODVDBundleName", "GpuCoreCount", "model", "PerformanceStatistics", 0};
	static const char *const CLASSI[] = {"IOAccelerator", "IOGraphicsAccelerator2", 0};
	for (int c = 0; CLASSI[c]; c++) {
		uint32_t it = 0, o;
		int kr = IOServiceGetMatchingServices(0, IOServiceMatching(CLASSI[c]), &it), n = 0;
		while (kr == 0 && (o = IOIteratorNext(it))) {
			char cl[128] = "?";
			IOObjectGetClass(o, cl);
			p("registro: %s numero %d, classe %s", CLASSI[c], n++, cl);
			for (int k = 0; CHIAVI[k]; k++) {
				CFTypeRef ks = CFStringCreateWithCString(0, CHIAVI[k], UTF8);
				CFTypeRef v = IORegistryEntryCreateCFProperty(o, ks, 0, 0);
				char b[1000];
				if (v) {
					p("  %s = %s", CHIAVI[k], descr(v, b, sizeof b));
					CFRelease(v);
				}
				CFRelease(ks);
			}
			IOObjectRelease(o);
		}
		p("registro: %s, %d servizi (kr %#x)", CLASSI[c], n, kr);
	}
	static const char *const FILE_[] = {DRV_GL, DRV_IGDMD, DRV_MGL,
		"/System/Library/Extensions/AppleIntelKBLGraphicsGLDriver.bundle/Contents/Info.plist",
		"/System/Library/Extensions/AppleIntelGraphicsShared.bundle/Contents/MacOS/libigc.dylib",
		"/System/Library/Extensions/AppleIntelKBLGraphicsMTLDriver.bundle/Contents/MacOS/AppleIntelKBLGraphicsMTLDriver",
		OGL "OpenGL", OGL "Libraries/libGL.dylib", OGL "Libraries/libGFXShared.dylib", OGL "Libraries/libGLImage.dylib",
		OGL "Libraries/libGLProgrammability.dylib", OGL "Libraries/libCoreVMClient.dylib", OGL "Libraries/CVMServer",
		OGL "Resources/GLEngine.bundle/GLEngine", OGL "Resources/GLRendererFloat.bundle/GLRendererFloat",
		"/System/Library/PrivateFrameworks/GPUSupport.framework/Versions/A/Libraries/libGPUSupportMercury.dylib",
		"/System/Library/LaunchDaemons/com.apple.cvmsServ.plist", 0};
	for (int i = 0; FILE_[i]; i++) p("file %s: %s", FILE_[i], access(FILE_[i], 0) == 0 ? "c'e" : "manca");
	return 0;
}

/* ------------------------------------------------- dlopen ------------------------------------------------- */
static int prova_dlopen(void)
{
	static const char *const LIB[] = {"/System/Library/Frameworks/OpenGL.framework/OpenGL", OGL "Libraries/libGL.dylib",
		OGL "Libraries/libGFXShared.dylib", OGL "Libraries/libGLImage.dylib", OGL "Libraries/libGLProgrammability.dylib",
		OGL "Libraries/libCoreVMClient.dylib",
		"/System/Library/PrivateFrameworks/GPUSupport.framework/Versions/A/Libraries/libGPUSupportMercury.dylib",
		OGL "Resources/GLEngine.bundle/GLEngine", OGL "Resources/GLRendererFloat.bundle/GLRendererFloat",
		DRV_IGDMD, DRV_GL, DRV_MGL, 0};
	static const char *const ING[] = {"gldGetVersion", "gldGetRendererInfo", "gldChoosePixelFormat",
		"gldDestroyPixelFormat", "gldCreateShared", "gldCreateContext", "gldInitDispatch", "gldAttachDrawable",
		"gldFinish", "gldFlush", 0};
	for (int i = 0; LIB[i]; i++) {
		long t0 = ms();
		void *h = dlopen(LIB[i], RTLD_NOW);
		if (!h) {
			p("dlopen %s: ERRORE %s", LIB[i], dlerror());
			continue;
		}
		p("dlopen %s: ok (%ld ms)", LIB[i], ms() - t0);
		if (i >= 8 && i != 9) { /* GLRendererFloat, driver GL Intel, AppleMetalOpenGLRenderer */
			char b[700];
			int n = 0;
			for (int k = 0; ING[k]; k++)
				n += snprintf(b + n, sizeof b - n, "%s %s; ", ING[k], dlsym(h, ING[k]) ? "si" : "no");
			p("  ingressi: %s", b);
			if (i == 10 && dlsym(h, "gldGetVersion")) {
				void (*v)(int *, int *, int *, int *) = (void (*)(int *, int *, int *, int *))dlsym(h, "gldGetVersion");
				int a = -1, bb = -1, c = -1, d = -1;
				v(&a, &bb, &c, &d);
				p("  gldGetVersion: %d %d %d %#x", a, bb, c, d);
			}
		}
	}
	return 0;
}

/* -------------------------------------------------- CGL -------------------------------------------------- */
typedef void *CGLPixelFormatObj, *CGLContextObj, *CGLRendererInfoObj;
typedef int CGLError;
static CGLError (*CGLQueryRendererInfo)(uint32_t, CGLRendererInfoObj *, int *);
static CGLError (*CGLDescribeRenderer)(CGLRendererInfoObj, int, int, int *);
static CGLError (*CGLDestroyRendererInfo)(CGLRendererInfoObj);
static CGLError (*CGLChoosePixelFormat)(const int *, CGLPixelFormatObj *, int *);
static CGLError (*CGLDescribePixelFormat)(CGLPixelFormatObj, int, int, int *);
static CGLError (*CGLDestroyPixelFormat)(CGLPixelFormatObj);
static CGLError (*CGLCreateContext)(CGLPixelFormatObj, CGLContextObj, CGLContextObj *);
static CGLError (*CGLDestroyContext)(CGLContextObj);
static CGLError (*CGLSetCurrentContext)(CGLContextObj);
static CGLError (*CGLGetParameter)(CGLContextObj, int, int *);
static CGLError (*CGLGetVirtualScreen)(CGLContextObj, int *);
static const char *(*CGLErrorString)(CGLError);
static void (*CGLGetVersion)(int *, int *);

static int carica_cgl(void)
{
	lib_gl = apri("/System/Library/Frameworks/OpenGL.framework/OpenGL");
	if (!lib_gl) return 0;
#define C(n) n = sim(lib_gl, #n)
	C(CGLQueryRendererInfo); C(CGLDescribeRenderer); C(CGLDestroyRendererInfo); C(CGLChoosePixelFormat);
	C(CGLDescribePixelFormat); C(CGLDestroyPixelFormat); C(CGLCreateContext); C(CGLDestroyContext);
	C(CGLSetCurrentContext); C(CGLGetParameter); C(CGLGetVirtualScreen); C(CGLErrorString); C(CGLGetVersion);
#undef C
	return CGLQueryRendererInfo && CGLDescribeRenderer && CGLChoosePixelFormat && CGLCreateContext &&
	       CGLSetCurrentContext && CGLDescribePixelFormat;
}

static const char *errore(CGLError e)
{
	static char b[200];
	snprintf(b, sizeof b, "%d (%s)", e, e == 0 ? "ok" : CGLErrorString ? CGLErrorString(e) : "?");
	return b;
}

/* proprietà dei renderer (CGLRendererProperty) */
enum { RP_OFFSCREEN = 53, RP_RENDERERID = 70, RP_ACCEL = 73, RP_WINDOW = 80, RP_DISPMASK = 84, RP_ONLINE = 129,
       RP_ACCELCOMPUTE = 130, RP_VRAM_MB = 131, RP_TEX_MB = 132, RP_GLMAJOR = 133, RP_REGLO = 140, RP_REGHI = 141 };
/* attributi dei formati (CGLPixelFormatAttribute) */
enum { PF_DOUBLE = 5, PF_COLOR = 8, PF_ALPHA = 11, PF_DEPTH = 12, PF_RENDERERID = 70, PF_NORECOVERY = 72, PF_ACCEL = 73,
       PF_OFFLINE = 96, PF_PROFILE = 99, PROF_LEGACY = 0x1000, PROF_41 = 0x4100 };

static int primo_accelerato;

static void elenca_renderer(uint32_t maschera)
{
	CGLRendererInfoObj ri = 0;
	int n = 0;
	long t0 = ms();
	CGLError e = CGLQueryRendererInfo(maschera, &ri, &n);
	p("CGLQueryRendererInfo(maschera %#x): %s, %d renderer (%ld ms)", maschera, errore(e), n, ms() - t0);
	for (int i = 0; !e && i < n; i++) {
		int v[12];
		static const int PR[12] = {RP_RENDERERID, RP_ACCEL, RP_ONLINE, RP_OFFSCREEN, RP_WINDOW, RP_DISPMASK,
			RP_ACCELCOMPUTE, RP_VRAM_MB, RP_TEX_MB, RP_GLMAJOR, RP_REGLO, RP_REGHI};
		for (int k = 0; k < 12; k++) {
			v[k] = -1;
			if (CGLDescribeRenderer(ri, i, PR[k], &v[k])) v[k] = -1;
		}
		p("  renderer %d: ID %#x, accelerato %d, in linea %d, fuori schermo %d, finestra %d, maschera %#x, calcolo %d, "
		  "VRAM %d MB, memoria texture %d MB, OpenGL %d, registro %#x%08x", i, v[0], v[1], v[2], v[3], v[4], v[5], v[6],
		  v[7], v[8], v[9], v[11], v[10]);
		if (v[1] == 1 && !primo_accelerato) primo_accelerato = v[0];
	}
	if (ri && CGLDestroyRendererInfo) CGLDestroyRendererInfo(ri);
}

static int renderer(void)
{
	if (!carica_cgl()) return 2;
	int a = 0, b = 0;
	if (CGLGetVersion) CGLGetVersion(&a, &b);
	p("CGLGetVersion: %d.%d", a, b);
	elenca_renderer(0xFFFFFFFF);
	elenca_renderer(1);
	return 0;
}

static int schermo(void)
{
	void *cg = apri("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics");
	if (!cg) return 2;
	uint32_t (*CGMainDisplayID)(void) = sim(cg, "CGMainDisplayID");
	uint32_t (*CGDisplayIDToOpenGLDisplayMask)(uint32_t) = sim(cg, "CGDisplayIDToOpenGLDisplayMask");
	int (*CGGetActiveDisplayList)(uint32_t, uint32_t *, uint32_t *) = sim(cg, "CGGetActiveDisplayList");
	if (!CGMainDisplayID || !CGDisplayIDToOpenGLDisplayMask) return 2;
	uint32_t d[8], n = 0;
	int e = CGGetActiveDisplayList ? CGGetActiveDisplayList(8, d, &n) : -1;
	p("CGGetActiveDisplayList: errore %d, %u schermi", e, n);
	for (uint32_t i = 0; i < n && i < 8; i++) p("  schermo %#x: maschera OpenGL %#x", d[i], CGDisplayIDToOpenGLDisplayMask(d[i]));
	uint32_t m = CGMainDisplayID();
	uint32_t mk = CGDisplayIDToOpenGLDisplayMask(m);
	p("CGMainDisplayID %#x, maschera OpenGL %#x", m, mk);
	if (mk && carica_cgl()) elenca_renderer(mk);
	return 0;
}

/* ----------------------------------------------- OpenGL ----------------------------------------------- */
typedef unsigned int GLenum, GLuint;
typedef int GLint, GLsizei;
#define G(r, n, a) static r(*n) a
G(const unsigned char *, glGetString, (GLenum));
G(GLenum, glGetError, (void));
G(void, glGetIntegerv, (GLenum, GLint *));
G(void, glViewport, (GLint, GLint, GLsizei, GLsizei));
G(void, glClearColor, (float, float, float, float));
G(void, glClear, (GLuint));
G(void, glReadPixels, (GLint, GLint, GLsizei, GLsizei, GLenum, GLenum, void *));
G(void, glFinish, (void));
G(void, glGenFramebuffers, (GLsizei, GLuint *));
G(void, glBindFramebuffer, (GLenum, GLuint));
G(void, glGenRenderbuffers, (GLsizei, GLuint *));
G(void, glBindRenderbuffer, (GLenum, GLuint));
G(void, glRenderbufferStorage, (GLenum, GLenum, GLsizei, GLsizei));
G(void, glFramebufferRenderbuffer, (GLenum, GLenum, GLenum, GLuint));
G(GLenum, glCheckFramebufferStatus, (GLenum));
G(GLuint, glCreateShader, (GLenum));
G(void, glShaderSource, (GLuint, GLsizei, const char *const *, const GLint *));
G(void, glCompileShader, (GLuint));
G(void, glGetShaderiv, (GLuint, GLenum, GLint *));
G(void, glGetShaderInfoLog, (GLuint, GLsizei, GLsizei *, char *));
G(GLuint, glCreateProgram, (void));
G(void, glAttachShader, (GLuint, GLuint));
G(void, glLinkProgram, (GLuint));
G(void, glGetProgramiv, (GLuint, GLenum, GLint *));
G(void, glGetProgramInfoLog, (GLuint, GLsizei, GLsizei *, char *));
G(void, glUseProgram, (GLuint));
G(void, glGenVertexArrays, (GLsizei, GLuint *));
G(void, glBindVertexArray, (GLuint));
G(void, glGenBuffers, (GLsizei, GLuint *));
G(void, glBindBuffer, (GLenum, GLuint));
G(void, glBufferData, (GLenum, long, const void *, GLenum));
G(void, glVertexAttribPointer, (GLuint, GLint, GLenum, unsigned char, GLsizei, const void *));
G(void, glEnableVertexAttribArray, (GLuint));
G(void, glDrawArrays, (GLenum, GLint, GLsizei));
G(void, glBegin, (GLenum));
G(void, glEnd, (void));
G(void, glVertex2f, (float, float));
G(void, glColor4f, (float, float, float, float));
#undef G

static int carica_gl(void)
{
#define L(n) n = sim(lib_gl, #n)
	L(glGetString); L(glGetError); L(glGetIntegerv); L(glViewport); L(glClearColor); L(glClear); L(glReadPixels);
	L(glFinish); L(glGenFramebuffers); L(glBindFramebuffer); L(glGenRenderbuffers); L(glBindRenderbuffer);
	L(glRenderbufferStorage); L(glFramebufferRenderbuffer); L(glCheckFramebufferStatus); L(glCreateShader);
	L(glShaderSource); L(glCompileShader); L(glGetShaderiv); L(glGetShaderInfoLog); L(glCreateProgram);
	L(glAttachShader); L(glLinkProgram); L(glGetProgramiv); L(glGetProgramInfoLog); L(glUseProgram);
	L(glGenVertexArrays); L(glBindVertexArray); L(glGenBuffers); L(glBindBuffer); L(glBufferData);
	L(glVertexAttribPointer); L(glEnableVertexAttribArray); L(glDrawArrays); L(glBegin); L(glEnd); L(glVertex2f);
	L(glColor4f);
#undef L
	return glGetString && glGetError && glClear && glReadPixels && glFinish && glGenFramebuffers && glBindFramebuffer &&
	       glGenRenderbuffers && glBindRenderbuffer && glRenderbufferStorage && glFramebufferRenderbuffer &&
	       glCheckFramebufferStatus && glClearColor && glViewport;
}

static void errori_gl(const char *dove)
{
	GLenum e, n = 0;
	while ((e = glGetError()) != 0 && n < 8) {
		p("  glGetError dopo %s: %#x", dove, e);
		n++;
	}
}

static GLuint shader(GLenum tipo, const char *src)
{
	GLuint s = glCreateShader(tipo);
	glShaderSource(s, 1, &src, 0);
	long t0 = ms();
	glCompileShader(s);
	GLint ok = 0;
	glGetShaderiv(s, 0x8B81 /* GL_COMPILE_STATUS */, &ok);
	char log[600];
	log[0] = 0;
	GLsizei n = 0;
	glGetShaderInfoLog(s, sizeof log - 1, &n, log);
	log[n > 0 && n < (GLsizei)sizeof log ? n : 0] = 0;
	p("  shader %s: compilato %d in %ld ms %s", tipo == 0x8B31 ? "dei vertici" : "dei frammenti", ok, ms() - t0, log);
	return ok ? s : 0;
}

#define LATO 64
static void leggi(const char *cosa, int x, int y, const unsigned char *atteso)
{
	unsigned char px[4] = {0x11, 0x22, 0x33, 0x44};
	glReadPixels(x, y, 1, 1, 0x1908 /* GL_RGBA */, 0x1401 /* GL_UNSIGNED_BYTE */, px);
	int uguale = 1;
	for (int i = 0; i < 4; i++)
		if (px[i] + 2 < atteso[i] || px[i] > atteso[i] + 2) uguale = 0;
	p("  punto %s (%d,%d): %d %d %d %d, atteso %d %d %d %d: %s", cosa, x, y, px[0], px[1], px[2], px[3], atteso[0],
	  atteso[1], atteso[2], atteso[3], uguale ? "UGUALE" : "DIVERSO");
}

static int contesto(const char *nome)
{
	if (!carica_cgl()) return 2;
	int a[24], k = 0, core = 0;
#define A(x) a[k++] = (x)
	if (!strcmp(nome, "sw")) {
		A(PF_RENDERERID); A(0x20400); A(PF_OFFLINE); A(PF_PROFILE); A(PROF_LEGACY);
	} else if (!strcmp(nome, "acc-id")) {
		elenca_renderer(0xFFFFFFFF);
		if (!primo_accelerato) {
			p("nessun renderer accelerato da chiedere per ID");
			return 3;
		}
		p("renderer chiesto: %#x", primo_accelerato);
		A(PF_RENDERERID); A(primo_accelerato); A(PF_OFFLINE); A(PF_PROFILE); A(PROF_41); core = 1;
	} else {
		core = !strncmp_(nome, "core", 4);
		A(PF_PROFILE); A(core ? PROF_41 : PROF_LEGACY);
		if (strstr_(nome, "-acc")) { A(PF_ACCEL); A(PF_NORECOVERY); }
		if (strstr_(nome, "offline")) A(PF_OFFLINE);
	}
	A(PF_COLOR); A(24); A(PF_ALPHA); A(8); A(PF_DEPTH); A(24); A(0);
#undef A
	char at[200];
	int n = 0;
	for (int i = 0; a[i]; i++) n += snprintf(at + n, sizeof at - n, "%d ", a[i]);
	CGLPixelFormatObj pf = 0;
	int npix = 0;
	long t0 = ms();
	CGLError e = CGLChoosePixelFormat(a, &pf, &npix);
	p("CGLChoosePixelFormat(%s): %s, schermi virtuali %d, formato %s (%ld ms)", at, errore(e), npix, pf ? "si" : "nullo",
	  ms() - t0);
	if (e || !pf) return 4;
	for (int i = 0; i < npix; i++) {
		int id = -1, acc = -1, nr = -1;
		CGLDescribePixelFormat(pf, i, PF_RENDERERID, &id);
		CGLDescribePixelFormat(pf, i, PF_ACCEL, &acc);
		CGLDescribePixelFormat(pf, i, PF_NORECOVERY, &nr);
		p("  schermo virtuale %d: renderer %#x, accelerato %d, senza ripiego %d", i, id, acc, nr);
	}
	CGLContextObj ctx = 0;
	t0 = ms();
	e = CGLCreateContext(pf, 0, &ctx);
	p("CGLCreateContext: %s, contesto %s (%ld ms)", errore(e), ctx ? "si" : "nullo", ms() - t0);
	if (CGLDestroyPixelFormat) CGLDestroyPixelFormat(pf);
	if (e || !ctx) return 5;
	e = CGLSetCurrentContext(ctx);
	p("CGLSetCurrentContext: %s", errore(e));
	int rid = -1, vs = -1, gpuv = -1, gpuf = -1;
	if (CGLGetParameter) {
		CGLGetParameter(ctx, 309 /* kCGLCPCurrentRendererID */, &rid);
		CGLGetParameter(ctx, 310 /* kCGLCPGPUVertexProcessing */, &gpuv);
		CGLGetParameter(ctx, 311 /* kCGLCPGPUFragmentProcessing */, &gpuf);
	}
	if (CGLGetVirtualScreen) CGLGetVirtualScreen(ctx, &vs);
	p("contesto: renderer attuale %#x, schermo virtuale %d, vertici sulla GPU %d, frammenti sulla GPU %d", rid, vs, gpuv, gpuf);
	if (!carica_gl()) {
		p("funzioni GL principali mancanti");
		return 6;
	}
	const unsigned char *s;
	s = glGetString(0x1F00); p("GL_VENDOR: %s", s ? (const char *)s : "(nullo)");
	s = glGetString(0x1F01); p("GL_RENDERER: %s", s ? (const char *)s : "(nullo)");
	s = glGetString(0x1F02); p("GL_VERSION: %s", s ? (const char *)s : "(nullo)");
	s = glGetString(0x8B8C); p("GL_SHADING_LANGUAGE_VERSION: %s", s ? (const char *)s : "(nullo)");
	if (!core) {
		s = glGetString(0x1F03);
		p("GL_EXTENSIONS: %zu caratteri: %.600s", s ? strlen((const char *)s) : 0, s ? (const char *)s : "(nullo)");
	} else if (glGetIntegerv) {
		GLint ne = -1;
		glGetIntegerv(0x821D /* GL_NUM_EXTENSIONS */, &ne);
		p("GL_NUM_EXTENSIONS: %d", ne);
	}
	if (glGetIntegerv) {
		GLint mt = -1;
		glGetIntegerv(0x0D33 /* GL_MAX_TEXTURE_SIZE */, &mt);
		p("GL_MAX_TEXTURE_SIZE: %d", mt);
	}
	errori_gl("glGetString");

	/* disegno fuori schermo: FBO 64x64 RGBA8 + profondità */
	GLuint fb = 0, rb[2] = {0, 0};
	glGenFramebuffers(1, &fb);
	glBindFramebuffer(0x8D40, fb);
	glGenRenderbuffers(2, rb);
	glBindRenderbuffer(0x8D41, rb[0]);
	glRenderbufferStorage(0x8D41, 0x8058 /* GL_RGBA8 */, LATO, LATO);
	glFramebufferRenderbuffer(0x8D40, 0x8CE0 /* COLOR_ATTACHMENT0 */, 0x8D41, rb[0]);
	glBindRenderbuffer(0x8D41, rb[1]);
	glRenderbufferStorage(0x8D41, 0x81A6 /* GL_DEPTH_COMPONENT24 */, LATO, LATO);
	glFramebufferRenderbuffer(0x8D40, 0x8D00 /* DEPTH_ATTACHMENT */, 0x8D41, rb[1]);
	GLenum st = glCheckFramebufferStatus(0x8D40);
	p("FBO %ux%u: stato %#x (%s)", LATO, LATO, st, st == 0x8CD5 ? "completo" : "NON completo");
	errori_gl("FBO");
	glViewport(0, 0, LATO, LATO);
	glClearColor(0.25f, 0.5f, 0.75f, 1.0f);
	glClear(0x4000 | 0x100); /* colore e profondità */
	errori_gl("glClear");
	int triangolo = 0;
	if (core && glCreateShader && glCreateProgram && glGenVertexArrays && glGenBuffers && glBufferData &&
	    glVertexAttribPointer && glDrawArrays) {
		GLuint vsh = shader(0x8B31, "#version 410\nlayout(location = 0) in vec2 p;\n"
					     "void main() { gl_Position = vec4(p, 0.0, 1.0); }\n");
		GLuint fsh = shader(0x8B30, "#version 410\nout vec4 c;\nvoid main() { c = vec4(1.0, 0.5, 0.25, 1.0); }\n");
		if (vsh && fsh) {
			GLuint pr = glCreateProgram();
			glAttachShader(pr, vsh);
			glAttachShader(pr, fsh);
			long t0 = ms();
			glLinkProgram(pr);
			GLint ok = 0;
			glGetProgramiv(pr, 0x8B82 /* GL_LINK_STATUS */, &ok);
			char log[600];
			log[0] = 0;
			GLsizei nl = 0;
			glGetProgramInfoLog(pr, sizeof log - 1, &nl, log);
			log[nl > 0 && nl < (GLsizei)sizeof log ? nl : 0] = 0;
			p("  programma: collegato %d in %ld ms %s", ok, ms() - t0, log);
			if (ok) {
				static const float V[6] = {-0.9f, -0.9f, 0.9f, -0.9f, 0.0f, 0.9f};
				GLuint vao = 0, vbo = 0;
				glGenVertexArrays(1, &vao);
				glBindVertexArray(vao);
				glGenBuffers(1, &vbo);
				glBindBuffer(0x8892 /* ARRAY_BUFFER */, vbo);
				glBufferData(0x8892, sizeof V, V, 0x88E4 /* STATIC_DRAW */);
				glVertexAttribPointer(0, 2, 0x1406 /* FLOAT */, 0, 0, 0);
				glEnableVertexAttribArray(0);
				glUseProgram(pr);
				glDrawArrays(4 /* TRIANGLES */, 0, 3);
				triangolo = 1;
			}
		}
	} else if (!core && glBegin && glEnd && glVertex2f && glColor4f) {
		glColor4f(1.0f, 0.5f, 0.25f, 1.0f);
		glBegin(4);
		glVertex2f(-0.9f, -0.9f);
		glVertex2f(0.9f, -0.9f);
		glVertex2f(0.0f, 0.9f);
		glEnd();
		triangolo = 1;
	}
	errori_gl("triangolo");
	t0 = ms();
	glFinish();
	p("glFinish: tornato in %ld ms", ms() - t0);
	errori_gl("glFinish");
	static const unsigned char FONDO[4] = {64, 128, 191, 255}, TRI[4] = {255, 128, 64, 255};
	leggi("angolo (fondo)", 1, LATO - 2, FONDO);
	if (triangolo) leggi("centro (triangolo)", LATO / 2, LATO / 3, TRI);
	errori_gl("glReadPixels");
	/* un secondo giro: 20 fotogrammi, per vedere se il lavoro va avanti (e i tempi) */
	t0 = ms();
	for (int i = 0; i < 20; i++) {
		glClearColor(i / 20.0f, 0.5f, 0.75f, 1.0f);
		glClear(0x4000 | 0x100);
		if (triangolo && core) glDrawArrays(4, 0, 3);
		else if (triangolo) {
			glBegin(4);
			glVertex2f(-0.9f, -0.9f);
			glVertex2f(0.9f, -0.9f);
			glVertex2f(0.0f, 0.9f);
			glEnd();
		}
		glFinish();
	}
	p("20 fotogrammi con glFinish: %ld ms", ms() - t0);
	errori_gl("20 fotogrammi");
	CGLSetCurrentContext(0);
	if (CGLDestroyContext) CGLDestroyContext(ctx);
	p("fine del contesto %s", nome);
	return 0;
}

/* ----------------------------------- principale: un processo per passo ----------------------------------- */
static void lancia(const char *self, char *const argv[], int limite, int giro)
{
	static char *amb[400];
	char **e = *_NSGetEnviron();
	int k = 0;
	for (; e && e[k] && k < 396; k++) amb[k] = e[k];
	amb[k++] = giro == 1 ? "HML_GLSONDA=1" : "HML_GLSONDA=2";
	amb[k] = 0;
	char nome[120];
	snprintf(nome, sizeof nome, "%s %s", argv[1], argv[2] ? argv[2] : "");
	int pid = 0;
	int r = posix_spawn(&pid, self, 0, 0, argv, amb);
	if (r) {
		p("passo [%s]: posix_spawn errore %d", nome, r);
		return;
	}
	long t0 = time(0);
	int st = 0, w = 0;
	while ((w = waitpid(pid, &st, 1 /* WNOHANG */)) == 0 && time(0) - t0 < limite) usleep(200000);
	if (w == 0) {
		p("passo [%s] (pid %d): FERMO dopo %d s, lo chiudo", nome, pid, limite);
		kill(pid, 9);
		waitpid(pid, &st, 0);
		return;
	}
	if ((st & 0x7f) == 0)
		p("passo [%s] (pid %d): finito in %ld s, uscita %d", nome, pid, time(0) - t0, (st >> 8) & 0xff);
	else
		p("passo [%s] (pid %d): CHIUSO DAL SEGNALE %d dopo %ld s", nome, pid, st & 0x7f, time(0) - t0);
}

int main(int argc, char **argv)
{
	if (argc >= 2) {
		passo = argv[1];
		int r = 1;
		if (!strcmp(argv[1], "ambiente")) r = ambiente();
		else if (!strcmp(argv[1], "dlopen")) r = prova_dlopen();
		else if (!strcmp(argv[1], "renderer")) r = renderer();
		else if (!strcmp(argv[1], "schermo")) r = schermo();
		else if (!strcmp(argv[1], "ctx") && argc >= 3) {
			passo = argv[2];
			r = contesto(argv[2]);
		} else p("passo sconosciuto");
		usleep(300000);
		return r;
	}
	const char *self = argv[0];
	p("inizio (pid %d); attendo 90 s che il sistema parta", getpid());
	sleep(90);
	static char *const PASSI[][3] = {
		{0, "ambiente", 0}, {0, "dlopen", 0}, {0, "renderer", 0}, {0, "schermo", 0},
		{0, "ctx", "sw"}, {0, "ctx", "core-acc"}, {0, "ctx", "legacy-acc"}, {0, "ctx", "core-acc-offline"},
		{0, "ctx", "legacy-acc-offline"}, {0, "ctx", "core-offline"}, {0, "ctx", "acc-id"},
	};
	for (int giro = 1; giro <= 2; giro++) {
		p("giro %d", giro);
		for (unsigned i = 0; i < sizeof PASSI / sizeof PASSI[0]; i++) {
			char *a[4];
			a[0] = (char *)self;
			for (int k = 1; k < 3; k++) a[k] = PASSI[i][k];
			a[3] = 0;
			lancia(self, a, 75, giro);
		}
		if (giro == 1) {
			p("fine del giro 1; il giro 2 fra 90 s");
			sleep(90);
		}
	}
	p("fine");
	return 0;
}
