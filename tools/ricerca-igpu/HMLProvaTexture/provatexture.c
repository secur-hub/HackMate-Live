/*
 * HMLProvaTexture — quali texture il driver Metal Intel di Tahoe (AppleIntelKBLGraphicsMTLDriver) accetta in macOS 27.
 * Sul NUC8 BE WindowServer cade in CoreDisplay::DisplaySurface::GetMTLTexture (eccezione C++) e Meteo in
 * -[MTLTextureDescriptorInternal validateWithDevice:] chiamata dal driver (validateTextureDescriptor): qui si creano,
 * una per volta, texture e texture su IOSurface con i formati, gli usi, i modi di memoria e le opzioni che macOS 27
 * usa per le superfici dello schermo e per i filtri, e si scrive quali il driver rifiuta.
 *
 * Senza argomenti lancia se stesso una volta per ogni caso («HMLProvaTexture caso N»): se un caso fa cadere il
 * processo (MTLReportFailure chiama abort, il messaggio va sullo stderr) gli altri vanno avanti. Una riga per caso:
 *   HMLTEX N nome: SI (classe) | NIL | CADUTO segnale S | FERMO
 * «HMLProvaTexture ambiente»: il dispositivo e che cosa dice di saper fare. Tutto con dlopen/dlsym e objc_msgSend:
 * nessun file Apple per costruirlo.
 */
#include <stdarg.h>
#include <stdint.h>
#include <stddef.h>

extern long write(int, const void *, size_t);
extern unsigned int sleep(unsigned int);
extern int usleep(unsigned int);
extern void *dlopen(const char *, int);
extern void *dlsym(void *, const char *);
extern char *dlerror(void);
extern int vsnprintf(char *, size_t, const char *, va_list);
extern int snprintf(char *, size_t, const char *, ...);
extern int strcmp(const char *, const char *);
extern int atoi(const char *);
extern void exit(int);
extern int posix_spawn(int *, const char *, const void *, const void *, char *const[], char *const[]);
extern int waitpid(int, int *, int);
extern int kill(int, int);
extern int getpid(void);
extern char ***_NSGetEnviron(void);
extern int _NSGetExecutablePath(char *, uint32_t *);

#define RTLD_NOW 2
#define RTLD_DEFAULT ((void *)-2)
typedef void *id;
typedef void *SEL;
typedef const void *CFTypeRef;

static const char *passo = "principale";

static void p(const char *fmt, ...)
{
	char riga[1000];
	int n = snprintf(riga, sizeof riga, "HMLTEX ");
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
	write(1, riga, n);
}

/* ---------- objc, Metal, CF, IOSurface con dlsym ---------- */
static id (*msg)(id, SEL, ...);
static SEL (*sel_registerName)(const char *);
static id (*objc_getClass)(const char *);
static const char *(*object_getClassName)(id);
static id (*MTLCreateSystemDefaultDevice)(void);
static CFTypeRef (*CFNumberCreate)(CFTypeRef, long, const void *);
static CFTypeRef (*CFStringCreateWithCString)(CFTypeRef, const char *, uint32_t);
static CFTypeRef (*CFDictionaryCreateMutable)(CFTypeRef, long, const void *, const void *);
static void (*CFDictionarySetValue)(CFTypeRef, CFTypeRef, CFTypeRef);
static int (*CFStringGetCString)(CFTypeRef, char *, long, uint32_t);
static const void *kKeyCB, *kValCB;
static id (*IOSurfaceCreate)(CFTypeRef);

static void *sim(const char *nome)
{
	void *f = dlsym(RTLD_DEFAULT, nome);
	if (!f) p("%s: simbolo %s MANCA", passo, nome);
	return f;
}

static int carica(void)
{
	const char *libs[] = {"/usr/lib/libobjc.A.dylib", "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation",
			      "/System/Library/Frameworks/IOSurface.framework/IOSurface", "/System/Library/Frameworks/Metal.framework/Metal",
			      "/System/Library/Frameworks/Foundation.framework/Foundation"};
	for (unsigned i = 0; i < sizeof libs / sizeof *libs; i++)
		if (!dlopen(libs[i], RTLD_NOW)) p("%s: dlopen %s: ERRORE %s", passo, libs[i], dlerror());
	msg = sim("objc_msgSend");
	sel_registerName = sim("sel_registerName");
	objc_getClass = sim("objc_getClass");
	object_getClassName = sim("object_getClassName");
	MTLCreateSystemDefaultDevice = sim("MTLCreateSystemDefaultDevice");
	CFNumberCreate = sim("CFNumberCreate");
	CFStringCreateWithCString = sim("CFStringCreateWithCString");
	CFDictionaryCreateMutable = sim("CFDictionaryCreateMutable");
	CFDictionarySetValue = sim("CFDictionarySetValue");
	CFStringGetCString = sim("CFStringGetCString");
	kKeyCB = sim("kCFTypeDictionaryKeyCallBacks");
	kValCB = sim("kCFTypeDictionaryValueCallBacks");
	IOSurfaceCreate = sim("IOSurfaceCreate");
	return msg && sel_registerName && objc_getClass && MTLCreateSystemDefaultDevice;
}

#define S(x) sel_registerName(x)
static int risponde(id o, const char *s)
{
	return o && ((int (*)(id, SEL, SEL))msg)(o, S("respondsToSelector:"), S(s));
}
static void imposta(id o, const char *s, unsigned long v)
{
	if (risponde(o, s)) ((void (*)(id, SEL, unsigned long))msg)(o, S(s), v);
	else p("%s: il descrittore non ha %s", passo, s);
}
static const char *testo(id o, char *b, int n)
{
	if (!o) return "(nil)";
	id d = msg(o, S("description"));
	if (!d || !CFStringGetCString || !CFStringGetCString(d, b, n, 0x08000100u)) return "(?)";
	for (char *c = b; *c; c++) if (*c == '\n') *c = ' ';
	return b;
}

/* ---------- i casi ---------- */
enum { PRIV = 2, MAN = 1, CONDIV = 0, SENZAMEM = 3 };
#define FCC(a, b, c, d) (((uint32_t)(a) << 24) | ((uint32_t)(b) << 16) | ((uint32_t)(c) << 8) | (uint32_t)(d))
struct caso {
	const char *nome;
	unsigned fmt, uso;
	int mem, tipo, w, h, prof, strati, campioni, mip;
	int compr;       /* -1 lascia com'è; 0 senza perdita, 1 con perdita */
	int gpuopt;      /* -1 lascia; 0 o 1 */
	unsigned swz;    /* 0 lascia; altrimenti r | g<<8 | b<<16 | a<<24 (2..5 = rosso..alfa) */
	int traccia;     /* -1 lascia; hazardTrackingMode */
	uint32_t surf;   /* fourcc dell'IOSurface, 0 nessuna */
	int bpe;         /* byte per elemento dell'IOSurface */
	unsigned vista;  /* formato di una vista (newTextureViewWithPixelFormat:), 0 nessuna */
	int riempi;      /* un passaggio di disegno che pulisce la texture con un colore (come SurfaceColorFill) */
	int condivisa;   /* newSharedTextureWithDescriptor: */
	int bpr;         /* texture da un MTLBuffer (newTextureWithDescriptor:offset:bytesPerRow:): byte per riga, 0 nessuno */
	int boff;        /* offset nel buffer */
	int bmem;        /* modo di memoria del buffer */
};
#define T2D 2
#define BASE(n, f, u, m) {n, f, u, m, T2D, 64, 64, 1, 1, 1, 1, -1, -1, 0, -1, 0, 0, 0, 0, 0}
#define BUF(n, f, u, m, w, r, o, bm) {n, f, u, m, T2D, w, 64, 1, 1, 1, 1, -1, -1, 0, -1, 0, 0, 0, 0, 0, r, o, bm}
#define SURF(n, f, u, m, cc, b, r) {n, f, u, m, T2D, 1600, 900, 1, 1, 1, 1, -1, -1, 0, -1, cc, b, 0, r, 0}
static const struct caso CASI[] = {
	/* formati, memoria privata, uso disegno e lettura */
	{"BGRA8Unorm", 80, 5, PRIV, T2D, 64, 64, 1, 1, 1, 1, -1, -1, 0, -1, 0, 0, 0, 1, 0},
	{"BGRA8Unorm_sRGB", 81, 5, PRIV, T2D, 64, 64, 1, 1, 1, 1, -1, -1, 0, -1, 0, 0, 0, 1, 0},
	{"RGBA8Unorm", 70, 5, PRIV, T2D, 64, 64, 1, 1, 1, 1, -1, -1, 0, -1, 0, 0, 0, 1, 0},
	BASE("RGBA8Unorm_sRGB", 71, 5, PRIV),
	{"RGB10A2Unorm", 90, 5, PRIV, T2D, 64, 64, 1, 1, 1, 1, -1, -1, 0, -1, 0, 0, 0, 1, 0},
	{"BGR10A2Unorm", 94, 5, PRIV, T2D, 64, 64, 1, 1, 1, 1, -1, -1, 0, -1, 0, 0, 0, 1, 0},
	{"RGBA16Float", 115, 5, PRIV, T2D, 64, 64, 1, 1, 1, 1, -1, -1, 0, -1, 0, 0, 0, 1, 0},
	BASE("RG11B10Float", 92, 5, PRIV),
	BASE("RGB9E5Float lettura", 93, 1, PRIV),
	BASE("RGBA16Unorm", 110, 5, PRIV),
	BASE("RGBA32Float", 125, 5, PRIV),
	BASE("R8Unorm", 10, 5, PRIV),
	BASE("R16Float", 25, 5, PRIV),
	BASE("A8Unorm lettura", 1, 1, PRIV),
	BASE("R32Uint atomico", 53, 0x23, PRIV),
	{"BGR10_XR", 554, 5, PRIV, T2D, 64, 64, 1, 1, 1, 1, -1, -1, 0, -1, 0, 0, 0, 1, 0},
	{"BGR10_XR_sRGB", 555, 5, PRIV, T2D, 64, 64, 1, 1, 1, 1, -1, -1, 0, -1, 0, 0, 0, 1, 0},
	{"BGRA10_XR", 552, 5, PRIV, T2D, 64, 64, 1, 1, 1, 1, -1, -1, 0, -1, 0, 0, 0, 1, 0},
	{"BGRA10_XR_sRGB", 553, 5, PRIV, T2D, 64, 64, 1, 1, 1, 1, -1, -1, 0, -1, 0, 0, 0, 1, 0},
	BASE("B5G6R5Unorm lettura", 40, 1, PRIV),
	BASE("A1BGR5Unorm lettura", 41, 1, PRIV),
	BASE("ABGR4Unorm lettura", 42, 1, PRIV),
	BASE("R8Unorm_sRGB lettura", 11, 1, PRIV),
	BASE("BC1_RGBA lettura", 130, 1, PRIV),
	BASE("BC7_RGBAUnorm lettura", 152, 1, PRIV),
	BASE("ASTC_4x4_LDR lettura", 204, 1, PRIV),
	BASE("GBGR422 lettura", 240, 1, PRIV),
	BASE("Depth32Float", 252, 4, PRIV),
	BASE("Stencil8", 253, 4, PRIV),
	BASE("Depth24Unorm_Stencil8", 255, 4, PRIV),
	BASE("Depth32Float_Stencil8", 260, 4, PRIV),
	BASE("Depth16Unorm", 250, 4, PRIV),
	/* memoria e uso, BGRA8Unorm */
	{"BGRA8 condivisa", 80, 5, CONDIV, T2D, 64, 64, 1, 1, 1, 1, -1, -1, 0, -1, 0, 0, 0, 1, 0},
	{"BGRA8 gestita", 80, 5, MAN, T2D, 64, 64, 1, 1, 1, 1, -1, -1, 0, -1, 0, 0, 0, 1, 0},
	BASE("BGRA8 senza memoria", 80, 4, SENZAMEM),
	BASE("BGRA8 uso 0 (sconosciuto)", 80, 0, PRIV),
	BASE("BGRA8 uso 0x17 (con viste)", 80, 0x17, PRIV),
	BASE("BGRA8 uso 0x40", 80, 0x45, PRIV),
	BASE("BGRA8 uso 0x80", 80, 0x85, PRIV),
	BASE("BGRA8 uso 0x100", 80, 0x105, PRIV),
	BASE("BGRA8 uso 0x200", 80, 0x205, PRIV),
	{"BGRA8 compressione con perdita", 80, 5, PRIV, T2D, 64, 64, 1, 1, 1, 1, 1, -1, 0, -1, 0, 0, 0, 1, 0},
	{"BGRA8 compressione senza perdita", 80, 5, PRIV, T2D, 64, 64, 1, 1, 1, 1, 0, -1, 0, -1, 0, 0, 0, 0, 0},
	{"BGRA8 allowGPUOptimizedContents NO", 80, 5, PRIV, T2D, 64, 64, 1, 1, 1, 1, -1, 0, 0, -1, 0, 0, 0, 0, 0},
	{"BGRA8 scambio dei canali BGRA", 80, 1, PRIV, T2D, 64, 64, 1, 1, 1, 1, -1, -1, 0x05020304, -1, 0, 0, 0, 0, 0},
	{"BGRA8 traccia non seguita", 80, 5, PRIV, T2D, 64, 64, 1, 1, 1, 1, -1, -1, 0, 1, 0, 0, 0, 0, 0},
	{"BGRA8 4 campioni", 80, 4, PRIV, 4, 64, 64, 1, 1, 4, 1, -1, -1, 0, -1, 0, 0, 0, 1, 0},
	{"BGRA8 4 strati", 80, 5, PRIV, 3, 64, 64, 1, 4, 1, 1, -1, -1, 0, -1, 0, 0, 0, 0, 0},
	{"BGRA8 3D", 80, 5, PRIV, 7, 64, 64, 4, 1, 1, 1, -1, -1, 0, -1, 0, 0, 0, 0, 0},
	{"BGRA8 cubo", 80, 5, PRIV, 5, 64, 64, 1, 1, 1, 1, -1, -1, 0, -1, 0, 0, 0, 0, 0},
	{"BGRA8 7 livelli", 80, 5, PRIV, T2D, 64, 64, 1, 1, 1, 7, -1, -1, 0, -1, 0, 0, 0, 0, 0},
	{"BGRA8 1600x900 condivisa", 80, 5, CONDIV, T2D, 1600, 900, 1, 1, 1, 1, -1, -1, 0, -1, 0, 0, 0, 1, 0},
	{"BGRA8 condivisa fra processi", 80, 5, PRIV, T2D, 64, 64, 1, 1, 1, 1, -1, -1, 0, -1, 0, 0, 0, 0, 1},
	/* viste */
	{"vista BGRA8 -> sRGB con uso viste", 80, 0x15, PRIV, T2D, 64, 64, 1, 1, 1, 1, -1, -1, 0, -1, 0, 0, 81, 0, 0},
	{"vista BGRA8 -> sRGB senza uso viste", 80, 5, PRIV, T2D, 64, 64, 1, 1, 1, 1, -1, -1, 0, -1, 0, 0, 81, 0, 0},
	{"vista RGBA16Float -> RGBA16Uint", 115, 0x15, PRIV, T2D, 64, 64, 1, 1, 1, 1, -1, -1, 0, -1, 0, 0, 113, 0, 0},
	/* IOSurface 1600x900, come le superfici dello schermo */
	SURF("IOSurface BGRA condivisa", 80, 5, CONDIV, FCC('B', 'G', 'R', 'A'), 4, 1),
	SURF("IOSurface BGRA gestita", 80, 5, MAN, FCC('B', 'G', 'R', 'A'), 4, 1),
	SURF("IOSurface BGRA privata", 80, 5, PRIV, FCC('B', 'G', 'R', 'A'), 4, 0),
	SURF("IOSurface BGRA come sRGB", 81, 5, CONDIV, FCC('B', 'G', 'R', 'A'), 4, 1),
	SURF("IOSurface BGRA uso 0x17", 80, 0x17, CONDIV, FCC('B', 'G', 'R', 'A'), 4, 1),
	SURF("IOSurface BGRA solo disegno", 80, 4, CONDIV, FCC('B', 'G', 'R', 'A'), 4, 1),
	{"IOSurface BGRA compressione con perdita", 80, 5, CONDIV, T2D, 1600, 900, 1, 1, 1, 1, 1, -1, 0, -1, FCC('B', 'G', 'R', 'A'), 4, 0, 1, 0},
	{"IOSurface BGRA vista sRGB", 80, 0x15, CONDIV, T2D, 1600, 900, 1, 1, 1, 1, -1, -1, 0, -1, FCC('B', 'G', 'R', 'A'), 4, 81, 0, 0},
	SURF("IOSurface l10r BGR10A2", 94, 5, CONDIV, FCC('l', '1', '0', 'r'), 4, 1),
	SURF("IOSurface l10r gestita", 94, 5, MAN, FCC('l', '1', '0', 'r'), 4, 1),
	SURF("IOSurface RGhA RGBA16Float", 115, 5, CONDIV, FCC('R', 'G', 'h', 'A'), 8, 1),
	SURF("IOSurface RGhA gestita", 115, 5, MAN, FCC('R', 'G', 'h', 'A'), 8, 1),
	SURF("IOSurface w30r BGR10_XR", 554, 5, CONDIV, FCC('w', '3', '0', 'r'), 4, 1),
	SURF("IOSurface w40a BGRA10_XR", 552, 5, CONDIV, FCC('w', '4', '0', 'a'), 8, 1),
	SURF("IOSurface RGBA RGBA8", 70, 5, CONDIV, FCC('R', 'G', 'B', 'A'), 4, 1),
	SURF("IOSurface ar30 RGB10A2", 90, 5, CONDIV, FCC('a', 'r', '3', '0'), 4, 1),
	/* texture da un MTLBuffer (Meteo, WeatherMaps: validateTextureDescriptor(desc, buffer, device) del driver) */
	BUF("buffer R8Unorm", 10, 1, CONDIV, 64, 256, 0, CONDIV),
	BUF("buffer RGBA8Unorm", 70, 1, CONDIV, 64, 256, 0, CONDIV),
	BUF("buffer BGRA8Unorm", 80, 1, CONDIV, 64, 256, 0, CONDIV),
	BUF("buffer R16Float", 25, 1, CONDIV, 64, 256, 0, CONDIV),
	BUF("buffer R32Float", 55, 1, CONDIV, 64, 256, 0, CONDIV),
	BUF("buffer RG16Float", 65, 1, CONDIV, 64, 256, 0, CONDIV),
	BUF("buffer RGBA16Float", 115, 1, CONDIV, 64, 512, 0, CONDIV),
	BUF("buffer RGBA32Float", 125, 1, CONDIV, 64, 1024, 0, CONDIV),
	BUF("buffer RGBA8 memoria non scelta", 70, 1, -1, 64, 256, 0, CONDIV),
	BUF("buffer RGBA8 gestita su buffer gestito", 70, 1, MAN, 64, 256, 0, MAN),
	BUF("buffer RGBA8 privata su buffer privato", 70, 1, PRIV, 64, 256, 0, PRIV),
	BUF("buffer RGBA8 gestita su buffer condiviso", 70, 1, MAN, 64, 256, 0, CONDIV),
	BUF("buffer RGBA8 lettura e scrittura", 70, 3, CONDIV, 64, 256, 0, CONDIV),
	BUF("buffer RGBA8 disegno", 70, 5, CONDIV, 64, 256, 0, CONDIV),
	BUF("buffer RGBA8 riga 400 (100 punti)", 70, 1, CONDIV, 100, 400, 0, CONDIV),
	BUF("buffer RGBA8 riga 512 (100 punti)", 70, 1, CONDIV, 100, 512, 0, CONDIV),
	BUF("buffer RGBA8 offset 16", 70, 1, CONDIV, 64, 256, 16, CONDIV),
	BUF("buffer RGBA8 offset 256", 70, 1, CONDIV, 64, 256, 256, CONDIV),
	BUF("buffer R8 riga 1000", 10, 1, CONDIV, 1000, 1000, 0, CONDIV),
	BUF("buffer R8 riga 1024 (1000 punti)", 10, 1, CONDIV, 1000, 1024, 0, CONDIV),
	/* descrittori che la validazione di Metal rifiuta di sicuro: senza il ripiego «validazione» abort, con il ripiego no */
	BUF("buffer RGBA8 riga 260 (non allineata)", 70, 1, CONDIV, 64, 260, 0, CONDIV),
	{"buffer RGBA8 2D con 4 campioni (sbagliato)", 70, 1, CONDIV, T2D, 64, 64, 1, 1, 4, 1, -1, -1, 0, -1, 0, 0, 0, 0, 0, 256, 0, CONDIV},
	{"BGRA8 2D con 4 campioni (sbagliato)", 80, 5, PRIV, T2D, 64, 64, 1, 1, 4, 1, -1, -1, 0, -1, 0, 0, 0, 0, 0},
	{"BGRA8 2D larga 0 (sbagliato)", 80, 5, PRIV, T2D, 0, 64, 1, 1, 1, 1, -1, -1, 0, -1, 0, 0, 0, 0, 0},
	{"buffer RGBA8 tipo TextureBuffer", 70, 1, CONDIV, 9, 4096, 1, 1, 1, 1, 1, -1, -1, 0, -1, 0, 0, 0, 0, 0, 16384, 0, CONDIV},
	{"buffer RGBA8 tipo TextureBuffer memoria non scelta", 70, 1, -1, 9, 4096, 1, 1, 1, 1, 1, -1, -1, 0, -1, 0, 0, 0, 0, 0, 16384, 0, CONDIV},
};
#define NCASI ((int)(sizeof CASI / sizeof *CASI))

static id superficie(const struct caso *c)
{
	if (!IOSurfaceCreate || !CFDictionaryCreateMutable) return 0;
	CFTypeRef d = CFDictionaryCreateMutable(0, 0, kKeyCB, kValCB);
	int bpr = c->w * c->bpe;
	bpr = (bpr + 63) & ~63;
	struct { const char *k; long v; } kv[] = {
		{"IOSurfaceWidth", c->w}, {"IOSurfaceHeight", c->h}, {"IOSurfaceBytesPerElement", c->bpe},
		{"IOSurfaceBytesPerRow", bpr}, {"IOSurfaceAllocSize", (long)bpr * c->h}, {"IOSurfacePixelFormat", (long)c->surf},
	};
	for (unsigned i = 0; i < sizeof kv / sizeof *kv; i++)
		CFDictionarySetValue(d, CFStringCreateWithCString(0, kv[i].k, 0x08000100u), CFNumberCreate(0, 4 /* kCFNumberSInt64Type */, &kv[i].v));
	return IOSurfaceCreate(d);
}

typedef struct { double r, g, b, a; } Colore;

static void riempi(id dev, id tex)
{
	id coda = msg(dev, S("newCommandQueue"));
	id rp = msg(objc_getClass("MTLRenderPassDescriptor"), S("renderPassDescriptor"));
	id att = ((id (*)(id, SEL, unsigned long))msg)(msg(rp, S("colorAttachments")), S("objectAtIndexedSubscript:"), 0);
	((void (*)(id, SEL, id))msg)(att, S("setTexture:"), tex);
	((void (*)(id, SEL, unsigned long))msg)(att, S("setLoadAction:"), 2);
	((void (*)(id, SEL, unsigned long))msg)(att, S("setStoreAction:"), 1);
	Colore col = {0.2, 0.4, 0.6, 1.0};
	((void (*)(id, SEL, Colore))msg)(att, S("setClearColor:"), col);
	id cb = msg(coda, S("commandBuffer"));
	id enc = ((id (*)(id, SEL, id))msg)(cb, S("renderCommandEncoderWithDescriptor:"), rp);
	if (!enc) { p("%s: riempi: encoder nil", passo); return; }
	msg(enc, S("endEncoding"));
	msg(cb, S("commit"));
	msg(cb, S("waitUntilCompleted"));
	char b[300];
	long st = ((long (*)(id, SEL))msg)(cb, S("status"));
	p("%s: riempi: stato %ld (4 = finito) %s", passo, st, st == 4 ? "" : testo(msg(cb, S("error")), b, sizeof b));
}

static int un_caso(int n)
{
	const struct caso *c = &CASI[n];
	passo = c->nome;
	if (!carica()) return 3;
	id dev = MTLCreateSystemDefaultDevice();
	if (!dev) { p("%d %s: nessun dispositivo Metal", n, c->nome); return 4; }
	id d = msg(objc_getClass("MTLTextureDescriptor"), S("new"));
	imposta(d, "setTextureType:", c->tipo);
	imposta(d, "setPixelFormat:", c->fmt);
	imposta(d, "setWidth:", c->w);
	imposta(d, "setHeight:", c->h);
	if (c->prof > 1) imposta(d, "setDepth:", c->prof);
	if (c->strati > 1) imposta(d, "setArrayLength:", c->strati);
	if (c->campioni > 1) imposta(d, "setSampleCount:", c->campioni);
	if (c->mip > 1) imposta(d, "setMipmapLevelCount:", c->mip);
	imposta(d, "setUsage:", c->uso);
	if (c->mem >= 0) imposta(d, "setStorageMode:", c->mem);
	else p("%s: memoria non scelta, il descrittore dice %lu", passo, ((unsigned long (*)(id, SEL))msg)(d, S("storageMode")));
	if (c->compr >= 0) imposta(d, "setCompressionType:", c->compr);
	if (c->gpuopt >= 0) imposta(d, "setAllowGPUOptimizedContents:", c->gpuopt);
	if (c->traccia >= 0) imposta(d, "setHazardTrackingMode:", c->traccia);
	if (c->swz) {
		if (risponde(d, "setSwizzle:")) ((void (*)(id, SEL, uint32_t))msg)(d, S("setSwizzle:"), c->swz);
		else p("%s: il descrittore non ha setSwizzle:", passo);
	}
	id t;
	if (c->bpr) {
		unsigned long lun = (unsigned long)c->boff + (unsigned long)c->bpr * (unsigned long)c->h + 4096;
		id b = ((id (*)(id, SEL, unsigned long, unsigned long))msg)(dev, S("newBufferWithLength:options:"), lun, (unsigned long)c->bmem << 4);
		if (!b) { p("%d %s: buffer NON creato", n, c->nome); return 5; }
		if (risponde(dev, "minimumLinearTextureAlignmentForPixelFormat:"))
			p("%s: allineamento minimo per il formato %u: %lu", passo, c->fmt,
			  ((unsigned long (*)(id, SEL, unsigned long))msg)(dev, S("minimumLinearTextureAlignmentForPixelFormat:"), c->fmt));
		t = ((id (*)(id, SEL, id, unsigned long, unsigned long))msg)(b, S("newTextureWithDescriptor:offset:bytesPerRow:"), d, (unsigned long)c->boff, (unsigned long)c->bpr);
	} else if (c->surf) {
		id s = superficie(c);
		if (!s) { p("%d %s: IOSurface NON creata", n, c->nome); return 5; }
		t = ((id (*)(id, SEL, id, id, unsigned long))msg)(dev, S("newTextureWithDescriptor:iosurface:plane:"), d, s, 0);
	} else if (c->condivisa) {
		t = risponde(dev, "newSharedTextureWithDescriptor:") ? ((id (*)(id, SEL, id))msg)(dev, S("newSharedTextureWithDescriptor:"), d) : 0;
	} else {
		t = ((id (*)(id, SEL, id))msg)(dev, S("newTextureWithDescriptor:"), d);
	}
	if (!t) { p("%d %s: NIL", n, c->nome); return 1; }
	const char *cl = object_getClassName ? object_getClassName(t) : "?";
	if (c->vista) {
		id v = ((id (*)(id, SEL, unsigned long))msg)(t, S("newTextureViewWithPixelFormat:"), c->vista);
		if (!v) { p("%d %s: vista NIL (texture %s)", n, c->nome, cl); return 1; }
		cl = object_getClassName ? object_getClassName(v) : "?";
	}
	if (c->riempi) riempi(dev, t);
	p("%d %s: SI (%s, formato %lu)", n, c->nome, cl, ((unsigned long (*)(id, SEL))msg)(t, S("pixelFormat")));
	return 0;
}

static void ambiente(void)
{
	passo = "ambiente";
	if (!carica()) return;
	id dev = MTLCreateSystemDefaultDevice();
	char b[400];
	p("ambiente: dispositivo %s, classe %s", dev ? testo(msg(dev, S("name")), b, sizeof b) : "NESSUNO", dev && object_getClassName ? object_getClassName(dev) : "-");
	if (!dev) return;
	long fam[] = {1001, 1002, 1003, 1004, 1005, 1006, 1007, 1008, 1009, 2001, 2002, 3001, 3002, 3003, 5001, 5002};
	char riga[400];
	int k = 0;
	for (unsigned i = 0; i < sizeof fam / sizeof *fam; i++)
		if (risponde(dev, "supportsFamily:") && ((int (*)(id, SEL, long))msg)(dev, S("supportsFamily:"), fam[i]))
			k += snprintf(riga + k, sizeof riga - k, " %ld", fam[i]);
	riga[k] = 0;
	p("ambiente: famiglie%s", k ? riga : " nessuna");
	const char *si[] = {"supportsBCTextureCompression", "supports32BitFloatFiltering", "supportsQueryTextureLOD",
			    "supportsShaderBarycentricCoordinates", "supportsPullModelInterpolation", "isDepth24Stencil8PixelFormatSupported",
			    "hasUnifiedMemory", "supportsRaytracing", "supportsDynamicLibraries", "supportsRenderDynamicLibraries",
			    "areRasterOrderGroupsSupported", "areProgrammableSamplePositionsSupported", "isLowPower", "isHeadless"};
	for (unsigned i = 0; i < sizeof si / sizeof *si; i++)
		p("ambiente: %s = %s", si[i], risponde(dev, si[i]) ? (((int (*)(id, SEL))msg)(dev, S(si[i])) ? "sì" : "no") : "non risponde");
	id d0 = msg(objc_getClass("MTLTextureDescriptor"), S("new"));
	p("ambiente: descrittore nuovo: classe %s, memoria %lu, uso %lu, opzioni %lu", object_getClassName ? object_getClassName(d0) : "?",
	  ((unsigned long (*)(id, SEL))msg)(d0, S("storageMode")), ((unsigned long (*)(id, SEL))msg)(d0, S("usage")),
	  ((unsigned long (*)(id, SEL))msg)(d0, S("resourceOptions")));
	if (risponde(dev, "readWriteTextureSupport"))
		p("ambiente: readWriteTextureSupport = %ld", ((long (*)(id, SEL))msg)(dev, S("readWriteTextureSupport")));
	for (int s = 2; s <= 8; s *= 2)
		p("ambiente: campioni %d = %s", s, ((int (*)(id, SEL, unsigned long))msg)(dev, S("supportsTextureSampleCount:"), s) ? "sì" : "no");
}

int main(int argc, char **argv)
{
	if (argc >= 3 && !strcmp(argv[1], "caso")) {
		int n = atoi(argv[2]);
		if (n < 0 || n >= NCASI) return 2;
		return un_caso(n);
	}
	if (argc >= 2 && !strcmp(argv[1], "ambiente")) { ambiente(); return 0; }
	char exe[1024];
	uint32_t sz = sizeof exe;
	if (_NSGetExecutablePath(exe, &sz)) return 2;
	char *amb[] = {exe, "ambiente", 0};
	int pid, st;
	if (!posix_spawn(&pid, exe, 0, 0, amb, *_NSGetEnviron())) waitpid(pid, &st, 0);
	int si = 0, nil = 0, caduti = 0, fermi = 0;
	for (int n = 0; n < NCASI; n++) {
		char num[12];
		snprintf(num, sizeof num, "%d", n);
		char *args[] = {exe, "caso", num, 0};
		if (posix_spawn(&pid, exe, 0, 0, args, *_NSGetEnviron())) { p("%d: posix_spawn non riuscito", n); continue; }
		int i = 0, r = 0;
		while ((r = waitpid(pid, &st, 1 /* WNOHANG */)) == 0 && i < 300) { usleep(100000); i++; }
		if (r == 0) { kill(pid, 9); waitpid(pid, &st, 0); p("%d %s: FERMO dopo 30 s", n, CASI[n].nome); fermi++; continue; }
		if ((st & 0x7f) != 0) { p("%d %s: CADUTO segnale %d", n, CASI[n].nome, st & 0x7f); caduti++; }
		else if (((st >> 8) & 0xff) == 0) si++;
		else if (((st >> 8) & 0xff) == 1) nil++;
		else p("%d %s: uscita %d", n, CASI[n].nome, (st >> 8) & 0xff);
	}
	p("riassunto: %d casi, SI %d, NIL %d, CADUTI %d, FERMI %d", NCASI, si, nil, caduti, fermi);
	return 0;
}
