/*
 * HMLProvaPolaris — prova dello spazio utente grafico e video di Polaris (RX 470/480/570/580) di Tahoe 26.7.3 in
 * macOS 27: AMDMTLBronzeDriver (Metal), AMDRadeonX4000GLDriver (OpenGL), AMDRadeonVADriver e AMDRadeonVADriver2
 * (video), AMDShared, preparati da polaris-pezzi.sh. Lanciato da launchd (org.hackmate.provapolaris): aspetta che il
 * sistema sia partito, poi lancia se stesso una volta per ogni passo (un passo fermo o in crash non ferma gli altri) e
 * scrive sulla console una riga per fatto, che comincia con "HMLPOL".
 *
 * Passi:
 *   ambiente   versione; servizi di IOKit: acceleratori (con MetalPluginName, IOGLBundleName, IODVDBundleName,
 *              IOVARendererID...), dispositivi PCI AMD (vendor 1002), framebuffer; file dei pezzi installati
 *   dlopen     dlopen di ogni Mach-O dei pacchetti AMD (errori di dyld: architettura, dipendenze, firma, simboli), con
 *              le classi Objective-C che ogni immagine registra e gli ingressi gld* dei driver OpenGL
 *   metal      MTLCopyAllDevices e MTLCreateSystemDefaultDevice: quanti dispositivi, nome, classe, registryID
 *   lavoro     cinque lavori veri sul dispositivo AMD, uno alla volta, e per ognuno due fatti distinti: come finisce il
 *              command buffer e quanti byte sono giusti a rileggerli. Riempimento e copia di un buffer (blit), colore di
 *              fondo di una trama, un calcolo, un triangolo (gli ultimi due compilano uno shader). «Finito» con i byte
 *              sbagliati vuol dire che la scheda ha risposto ma non ha eseguito: è l'atteso, nel simulatore, dove
 *              servono gli shader
 *   renderer   CGLQueryRendererInfo: ID dei renderer (AMD X4000 = 0x21Bxx), accelerato, memoria
 *   video      VTIsHardwareDecodeSupported (H.264, HEVC, VP9), codificatori di VideoToolbox (hardware sì/no)
 *
 * Framework presi con dlopen/dlsym: se manca un simbolo lo dice e va avanti. Nessun file Apple per costruirlo.
 */
#include <stdarg.h>
#include <stdint.h>
#include <stddef.h>

extern long write(int, const void *, size_t);
extern long read(int, void *, size_t);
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
struct voce { uint64_t ino, seekoff; uint16_t reclen, namlen; uint8_t tipo; char nome[1024]; };
extern void *opendir(const char *) __asm("_opendir$INODE64");
extern struct voce *readdir(void *) __asm("_readdir$INODE64");
extern int closedir(void *);

#define RTLD_NOW 2
#define RTLD_DEFAULT ((void *)-2)

static const char *passo = "principale";

static void p(const char *fmt, ...)
{
	char riga[1400];
	int n = snprintf(riga, sizeof riga, "HMLPOL[%d %s] ", getpid(), passo);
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
	int fd = open("/dev/console", 1 | 0x20000 | 4); /* O_WRONLY | O_NOCTTY | O_NONBLOCK */
	if (fd < 0 || write(fd, riga, n) < 0) write(1, riga, n);
	if (fd >= 0) close(fd);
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

static int contiene(const char *h, const char *a)
{
	size_t n = strlen(a);
	for (; *h; h++) {
		size_t i = 0;
		while (i < n && h[i] == a[i]) i++;
		if (i == n) return 1;
	}
	return 0;
}

/* ---------------------------------------------- CoreFoundation ---------------------------------------------- */
typedef const void *CFTypeRef;
#define UTF8 0x08000100u
static void *lib_cf, *lib_io;
static CFTypeRef (*CFCopyDescription)(CFTypeRef);
static int (*CFStringGetCString)(CFTypeRef, char *, long, uint32_t);
static CFTypeRef (*CFStringCreateWithCString)(CFTypeRef, const char *, uint32_t);
static void (*CFRelease)(CFTypeRef);
static long (*CFArrayGetCount)(CFTypeRef);
static CFTypeRef (*CFArrayGetValueAtIndex)(CFTypeRef, long);
static CFTypeRef (*CFDictionaryGetValue)(CFTypeRef, CFTypeRef);
static const uint8_t *(*CFDataGetBytePtr)(CFTypeRef);
static long (*CFDataGetLength)(CFTypeRef);

static int carica_cf(void)
{
	if (lib_cf) return 1;
	lib_cf = apri("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation");
#define C(n) n = sim(lib_cf, #n)
	C(CFCopyDescription); C(CFStringGetCString); C(CFStringCreateWithCString); C(CFRelease); C(CFArrayGetCount);
	C(CFArrayGetValueAtIndex); C(CFDictionaryGetValue); C(CFDataGetBytePtr); C(CFDataGetLength);
#undef C
	return CFCopyDescription && CFStringGetCString && CFStringCreateWithCString && CFRelease && CFArrayGetCount;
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

static CFTypeRef chiave(void *lib, const char *nome)
{
	CFTypeRef *k = lib ? dlsym(lib, nome) : 0;
	if (!k) {
		p("costante %s: MANCA", nome);
		return 0;
	}
	return *k;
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

#define EXT "/System/Library/Extensions/"
static const char *const PACCHETTI[] = {"AMDShared.bundle", "AMDMTLBronzeDriver.bundle", "AMDRadeonX4000GLDriver.bundle",
	"AMDRadeonVADriver.bundle", "AMDRadeonVADriver2.bundle", 0};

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
		"MetalPluginClassName", "MetalStatisticsName", "IOAccelIndex", "IOAccelRevision", "IOVARendererID",
		"IOVARendererSubID", "IODVDBundleName", "IOGVACodec", "IOGVAScaler", "IOGVAHEVCDecode", "IOGVAHEVCEncode",
		"vendor-id", "device-id", "revision-id", "subsystem-id", "model", "ATY,EFIVersion", "IOName", 0};
	static const char *const CLASSI[] = {"IOAccelerator", "IOGraphicsAccelerator2", "IOFramebuffer", "IOPCIDevice", 0};
	for (int c = 0; CLASSI[c]; c++) {
		uint32_t it = 0, o;
		int kr = IOServiceGetMatchingServices(0, IOServiceMatching(CLASSI[c]), &it), n = 0, amd = 0;
		while (kr == 0 && (o = IOIteratorNext(it))) {
			char cl[128] = "?";
			IOObjectGetClass(o, cl);
			n++;
			int pci = !strcmp(CLASSI[c], "IOPCIDevice");
			if (pci) {
				CFTypeRef ks = CFStringCreateWithCString(0, "vendor-id", UTF8);
				CFTypeRef v = IORegistryEntryCreateCFProperty(o, ks, 0, 0);
				int ven = 0;
				if (v && CFDataGetLength(v) >= 2) ven = CFDataGetBytePtr(v)[0] | CFDataGetBytePtr(v)[1] << 8;
				if (v) CFRelease(v);
				CFRelease(ks);
				if (ven != 0x1002) {
					IOObjectRelease(o);
					continue;
				}
				amd++;
			}
			p("registro: %s numero %d, classe %s", CLASSI[c], n - 1, cl);
			for (int k = 0; CHIAVI[k]; k++) {
				CFTypeRef ks = CFStringCreateWithCString(0, CHIAVI[k], UTF8);
				CFTypeRef v = IORegistryEntryCreateCFProperty(o, ks, 0, 0);
				char b[600];
				if (v) {
					p("  %s = %s", CHIAVI[k], descr(v, b, sizeof b));
					CFRelease(v);
				}
				CFRelease(ks);
			}
			IOObjectRelease(o);
		}
		p("registro: %s, %d servizi%s (kr %#x)", CLASSI[c], n, !strcmp(CLASSI[c], "IOPCIDevice") ? "" : "", kr);
		if (!strcmp(CLASSI[c], "IOPCIDevice")) p("registro: dispositivi PCI AMD (vendor 1002): %d", amd);
	}
	for (int i = 0; PACCHETTI[i]; i++) {
		char b[300];
		snprintf(b, sizeof b, EXT "%s/Contents/Info.plist", PACCHETTI[i]);
		p("pacchetto %s: %s", PACCHETTI[i], access(b, 0) == 0 ? "installato" : "manca");
	}
	return 0;
}

/* ------------------------------------------------- dlopen ------------------------------------------------- */
static void *lib_objc;
static void *msg;
static void *(*sel_registerName)(const char *);
static const char *(*object_getClassName)(void *);

static int carica_objc(void)
{
	if (lib_objc) return 1;
	lib_objc = apri("/usr/lib/libobjc.A.dylib");
	msg = sim(lib_objc, "objc_msgSend");
	sel_registerName = sim(lib_objc, "sel_registerName");
	object_getClassName = sim(lib_objc, "object_getClassName");
	return msg && sel_registerName && object_getClassName;
}

static int macho(const char *f)
{
	int fd = open(f, 0);
	if (fd < 0) return 0;
	unsigned char m[4] = {0};
	long n = read(fd, m, 4);
	close(fd);
	return n == 4 && ((m[0] == 0xcf && m[1] == 0xfa && m[2] == 0xed && m[3] == 0xfe) ||
			  (m[0] == 0xca && m[1] == 0xfe && m[2] == 0xba && m[3] == 0xbe));
}

static int aperti, falliti;

static void prova_file(const char *f)
{
	long t0 = ms();
	void *h = dlopen(f, RTLD_NOW);
	if (!h) {
		falliti++;
		p("dlopen %s: ERRORE %s", f, dlerror());
		return;
	}
	aperti++;
	p("dlopen %s: ok (%ld ms)", f, ms() - t0);
	const char **(*nomi)(const char *, unsigned *) = lib_objc ? dlsym(lib_objc, "objc_copyClassNamesForImage") : 0;
	if (nomi) {
		unsigned n = 0;
		const char **c = nomi(f, &n);
		char b[900];
		int k = 0;
		b[0] = 0;
		for (unsigned i = 0; c && i < n && k < (int)sizeof b - 80; i++) k += snprintf(b + k, sizeof b - k, "%s ", c[i]);
		p("  classi Objective-C: %u%s%s", n, n ? ": " : "", b);
	}
	static const char *const ING[] = {"gldGetVersion", "gldGetRendererInfo", "gldChoosePixelFormat", "gldCreateContext",
		"gldInitDispatch", "gldFinish", 0};
	char b[500];
	int k = 0, si = 0;
	for (int i = 0; ING[i]; i++) {
		int c = dlsym(h, ING[i]) != 0;
		si += c;
		k += snprintf(b + k, sizeof b - k, "%s %s; ", ING[i], c ? "si" : "no");
	}
	if (si) p("  ingressi OpenGL: %s", b);
	if (dlsym(h, "gldGetVersion")) {
		void (*v)(int *, int *, int *, int *) = (void (*)(int *, int *, int *, int *))dlsym(h, "gldGetVersion");
		int a = -1, bb = -1, c = -1, d = -1;
		v(&a, &bb, &c, &d);
		p("  gldGetVersion: %d %d %d %#x", a, bb, c, d);
	}
}

static void cammina(const char *dir, int prof)
{
	if (prof > 6) return;
	void *d = opendir(dir);
	if (!d) return;
	struct voce *e;
	char figli[64][300];
	int nf = 0;
	while ((e = readdir(d))) {
		if (e->nome[0] == '.') continue;
		if (!strcmp(e->nome, "Resources") || !strcmp(e->nome, "_CodeSignature")) continue;
		char f[300];
		snprintf(f, sizeof f, "%s/%s", dir, e->nome);
		if (e->tipo == 4) {
			if (nf < 64) snprintf(figli[nf++], 300, "%s", f);
		} else if (e->tipo == 8 && macho(f)) {
			prova_file(f);
		}
	}
	closedir(d);
	for (int i = 0; i < nf; i++) cammina(figli[i], prof + 1);
}

static int prova_dlopen(void)
{
	carica_objc();
	static const char *const SIS[] = {"/System/Library/Frameworks/Metal.framework/Metal",
		"/System/Library/Frameworks/OpenGL.framework/OpenGL",
		"/System/Library/PrivateFrameworks/GPUSupport.framework/Versions/A/Libraries/libGPUSupportMercury.dylib",
		"/System/Library/PrivateFrameworks/IOAccelerator.framework/IOAccelerator",
		"/System/Library/PrivateFrameworks/AppleGVA.framework/AppleGVA",
		"/System/Library/PrivateFrameworks/AppleGVACore.framework/AppleGVACore",
		"/System/Library/Frameworks/VideoToolbox.framework/VideoToolbox", 0};
	for (int i = 0; SIS[i]; i++) {
		long t0 = ms();
		void *h = dlopen(SIS[i], RTLD_NOW);
		p("dlopen %s: %s (%ld ms)", SIS[i], h ? "ok" : dlerror(), ms() - t0);
	}
	for (int i = 0; PACCHETTI[i]; i++) {
		char b[300];
		snprintf(b, sizeof b, EXT "%s/Contents", PACCHETTI[i]);
		p("pacchetto %s", PACCHETTI[i]);
		cammina(b, 0);
	}
	p("dlopen in tutto: %d riusciti, %d falliti", aperti, falliti);
	return falliti ? 3 : 0;
}

/* -------------------------------------------------- Metal -------------------------------------------------- */
static void descrivi_dispositivo(void *dev, const char *come)
{
	char b[300];
	b[0] = '?';
	b[1] = 0;
	void *(*m0)(void *, void *) = msg;
	uint64_t (*m64)(void *, void *) = msg;
	void *nome = m0(dev, sel_registerName("name"));
	if (nome) CFStringGetCString(nome, b, sizeof b, UTF8);
	p("  %s: «%s», classe %s, registryID %#llx, a basso consumo %d, staccabile %d", come, b, object_getClassName(dev),
	  (unsigned long long)m64(dev, sel_registerName("registryID")), (int)(m64(dev, sel_registerName("isLowPower")) & 1),
	  (int)(m64(dev, sel_registerName("isRemovable")) & 1));
}

static int metal(void)
{
	if (!carica_cf() || !carica_objc()) return 2;
	void *lib = apri("/System/Library/Frameworks/Metal.framework/Metal");
	if (!lib) return 2;
	CFTypeRef (*MTLCopyAllDevices)(void) = sim(lib, "MTLCopyAllDevices");
	void *(*MTLCreateSystemDefaultDevice)(void) = sim(lib, "MTLCreateSystemDefaultDevice");
	if (MTLCopyAllDevices) {
		long t0 = ms();
		CFTypeRef a = MTLCopyAllDevices();
		long n = a ? CFArrayGetCount(a) : 0;
		p("MTLCopyAllDevices: %ld dispositivi (%ld ms)", n, ms() - t0);
		for (long i = 0; i < n; i++) descrivi_dispositivo((void *)CFArrayGetValueAtIndex(a, i), "dispositivo");
		if (a) CFRelease(a);
	}
	if (MTLCreateSystemDefaultDevice) {
		void *d = MTLCreateSystemDefaultDevice();
		p("MTLCreateSystemDefaultDevice: %s", d ? "un dispositivo" : "nullo");
		if (d) descrivi_dispositivo(d, "predefinito");
	}
	/* i 12 metodi che macOS 27 ha tolto e che il driver Bronze chiama (polaris-inventario.py, sezione 15): li rimette
	   HMLMetalAdattatore, se caricato con DYLD_INSERT_LIBRARIES */
	void *(*cls)(const char *) = sim(lib_objc, "objc_getClass");
	void *(*metodo)(void *, void *) = sim(lib_objc, "class_getInstanceMethod");
	if (cls && metodo) {
		static const char *const SEL[] = {"setVertexGlobalConstantsBase:", "setVertexGlobalConstantsSize:",
			"setFragmentGlobalConstantsBase:", "setFragmentGlobalConstantsSize:", "setTileGlobalConstantsBase:",
			"setTileGlobalConstantsSize:", "setObjectGlobalConstantsBase:", "setObjectGlobalConstantsSize:",
			"setMeshGlobalConstantsBase:", "setMeshGlobalConstantsSize:", 0};
		for (int giro = 0; giro < 2; giro++) {
			int n = 0;
			void *r = cls("_MTLRenderPipelineState"), *c = cls("_MTLComputePipelineState");
			for (int i = 0; SEL[i] && r; i++) n += metodo(r, sel_registerName(SEL[i])) != 0;
			if (c) n += (metodo(c, sel_registerName("setGlobalConstantsBase:")) != 0) +
				    (metodo(c, sel_registerName("setGlobalConstantsSize:")) != 0);
			p("metodi set*GlobalConstants* presenti in _MTLRenderPipelineState/_MTLComputePipelineState: %d su 12%s", n,
			  giro ? " (dopo 3 s)" : "");
			if (n == 12) break;
			sleep(3);
		}
	}
	/* le classi del driver Bronze ci sono nel processo dopo il dlopen? (senza dispositivo il Metal non lo carica) */
	void *(*objc_getClass)(const char *) = sim(lib_objc, "objc_getClass");
	void *bronze = apri(EXT "AMDMTLBronzeDriver.bundle/Contents/MacOS/AMDMTLBronzeDriver");
	if (bronze && objc_getClass) {
		static const char *const CL[] = {"BronzeMtlDevice", "BronzeMtlCommandQueue", "BronzeMtlRenderPipelineState",
			"BronzeMtlComputePipelineState", "MTLIGAccelDevice", "_MTLDevice", "_MTLRenderPipelineState", 0};
		for (int i = 0; CL[i]; i++) p("classe %s: %s", CL[i], objc_getClass(CL[i]) ? "c'e" : "no");
	}
	return 0;
}

/* -------------------------------------------------- lavoro -------------------------------------------------- */
typedef unsigned long ul;
typedef struct { ul x, y, z; } terna;
typedef struct { ul da, quanti; } tratto;
typedef struct { double r, g, b, a; } colore;
extern void *memset(void *, int, size_t);
#define S(n) sel_registerName(n)
#define M0(o, s) ((void *(*)(void *, void *))msg)(o, S(s))
#define M1(o, s, a) ((void *(*)(void *, void *, void *))msg)(o, S(s), (void *)(a))
#define MU(o, s) ((ul (*)(void *, void *))msg)(o, S(s))
#define V1(o, s, a) ((void (*)(void *, void *, ul))msg)(o, S(s), (ul)(a))
#define LATO 64
#define DIM (LATO * LATO * 4)

static void *classe(const char *nome)
{
	void *(*f)(const char *) = dlsym(lib_objc, "objc_getClass");
	return f ? f(nome) : 0;
}

static const char *perche(void *err, char *b, long n)
{
	void *d = err ? M0(err, "localizedDescription") : 0;
	b[0] = 0;
	if (d) CFStringGetCString(d, b, n, UTF8);
	return b[0] ? b : "(nessun motivo)";
}

/* manda il command buffer e aspetta fino a 15 s guardando lo stato: 4 = finito, 5 = errore, altro = fermo */
static int manda(const char *che, void *cb)
{
	char b[400];
	long t0 = ms();
	ul st = 0;
	M0(cb, "commit");
	while ((st = MU(cb, "status")) < 4 && ms() - t0 < 15000) usleep(20000);
	if (st == 4) p("%s: command buffer FINITO in %ld ms", che, ms() - t0);
	else if (st == 5) p("%s: command buffer in ERRORE dopo %ld ms: %s", che, ms() - t0, perche(M0(cb, "error"), b, sizeof b));
	else p("%s: command buffer FERMO allo stato %lu dopo %ld ms", che, st, ms() - t0);
	return st == 4;
}

static void giusti(const char *che, void *buf, uint32_t atteso)
{
	const volatile uint32_t *v = (const volatile uint32_t *)M0(buf, "contents");
	int n = 0;
	if (!v) {
		p("%s: contenuto non leggibile, parole giuste 0", che);
		return;
	}
	for (int i = 0; i < DIM / 4; i++) n += v[i] == atteso;
	p("%s: parole giuste %d su %d (attesa %#x; lette, la prima %#x, una di mezzo %#x)", che, n, DIM / 4, atteso, v[0], v[DIM / 8 + LATO / 2]);
}

/* prima di mandare il lavoro: il buffer d'arrivo deve essere tutto diverso dal valore atteso, se no non prova niente */
static int partenza(const char *che, void *buf, uint32_t byte, uint32_t atteso)
{
	volatile uint32_t *v = (volatile uint32_t *)M0(buf, "contents");
	int n = 0;
	if (!v) return 0;
	memset((void *)v, (int)byte, DIM);
	for (int i = 0; i < DIM / 4; i++) n += v[i] == atteso;
	p("%s: buffer d'arrivo riempito con %#x, parole gia' uguali all'attesa %d", che, v[0], n);
	return n == 0;
}

static void *nuovo_buf(void *dev, int byte)
{
	void *b = ((void *(*)(void *, void *, ul, ul))msg)(dev, S("newBufferWithLength:options:"), DIM, 0);
	if (b && M0(b, "contents")) memset(M0(b, "contents"), byte, DIM);
	return b;
}

static const char SORGENTE[] =
	"#include <metal_stdlib>\nusing namespace metal;\n"
	"kernel void calcolo(device uint *o [[buffer(0)]], uint i [[thread_position_in_grid]]) { o[i] = 0xC0DE0001u; }\n"
	"vertex float4 vertice(uint i [[vertex_id]]) { float2 q[3] = {float2(-1, -1), float2(3, -1), float2(-1, 3)};"
	" return float4(q[i], 0, 1); }\n"
	"fragment float4 punto() { return float4(1, 0, 0, 1); }\n";

/* un passo di disegno su una trama di 64x64 RGBA8, poi copiata in un buffer: senza pipeline solo il colore di fondo */
static void disegna(const char *che, void *dev, void *coda, void *pipeline, colore fondo, uint32_t atteso)
{
	void *td = ((void *(*)(void *, void *, ul, ul, ul, signed char))msg)(classe("MTLTextureDescriptor"),
		S("texture2DDescriptorWithPixelFormat:width:height:mipmapped:"), 70 /* RGBA8Unorm */, LATO, LATO, 0);
	V1(td, "setStorageMode:", 2);           /* Private */
	V1(td, "setUsage:", 4);                 /* RenderTarget */
	void *tex = M1(dev, "newTextureWithDescriptor:", td), *buf = nuovo_buf(dev, 0x11), *cb = M0(coda, "commandBuffer");
	if (!tex || !buf || !cb) {
		p("%s: trama %s, buffer %s, command buffer %s", che, tex ? "si" : "NO", buf ? "si" : "NO", cb ? "si" : "NO");
		return;
	}
	void *rp = M0(classe("MTLRenderPassDescriptor"), "renderPassDescriptor");
	void *ca = M1(M0(rp, "colorAttachments"), "objectAtIndexedSubscript:", 0);
	V1(ca, "setTexture:", tex);
	V1(ca, "setLoadAction:", 2);            /* Clear */
	V1(ca, "setStoreAction:", 1);           /* Store */
	((void (*)(void *, void *, colore))msg)(ca, S("setClearColor:"), fondo);
	void *e = M1(cb, "renderCommandEncoderWithDescriptor:", rp);
	if (!e) {
		p("%s: nessun encoder di disegno", che);
		return;
	}
	if (pipeline) {
		V1(e, "setRenderPipelineState:", pipeline);
		((void (*)(void *, void *, ul, ul, ul))msg)(e, S("drawPrimitives:vertexStart:vertexCount:"), 3, 0, 3);
	}
	M0(e, "endEncoding");
	e = M0(cb, "blitCommandEncoder");
	terna zero = {0, 0, 0}, tutto = {LATO, LATO, 1};
	((void (*)(void *, void *, void *, ul, ul, terna, terna, void *, ul, ul, ul))msg)(e,
		S("copyFromTexture:sourceSlice:sourceLevel:sourceOrigin:sourceSize:toBuffer:destinationOffset:"
		  "destinationBytesPerRow:destinationBytesPerImage:"), tex, 0, 0, zero, tutto, buf, 0, LATO * 4, DIM);
	M0(e, "endEncoding");
	if (manda(che, cb)) giusti(che, buf, atteso);
}

static int lavoro(void)
{
	char b[900];
	if (!carica_cf() || !carica_objc()) return 2;
	void *lib = apri("/System/Library/Frameworks/Metal.framework/Metal");
	CFTypeRef (*tutti)(void) = sim(lib, "MTLCopyAllDevices");
	void *(*pozza)(void) = sim(lib_objc, "objc_autoreleasePoolPush");
	if (!tutti || !pozza) return 2;
	pozza();
	CFTypeRef a = tutti();
	void *dev = 0;
	for (long i = 0; a && i < CFArrayGetCount(a); i++) {
		void *d = (void *)CFArrayGetValueAtIndex(a, i);
		if (contiene(object_getClassName(d), "Bronze")) dev = d;
	}
	if (!dev) {
		p("nessun dispositivo Bronze: nessun lavoro mandato");
		return 4;
	}
	void *coda = M0(dev, "newCommandQueue"), *a1 = nuovo_buf(dev, 0x11), *a2 = nuovo_buf(dev, 0x22);
	p("coda %s, buffer %s", coda ? "si" : "NO", a1 && a2 ? "si" : "NO");
	if (!coda || !a1 || !a2) return 5;

	partenza("riempimento", a1, 0x11, 0x5A5A5A5A);
	void *cb = M0(coda, "commandBuffer"), *e = M0(cb, "blitCommandEncoder");
	((void (*)(void *, void *, void *, tratto, unsigned char))msg)(e, S("fillBuffer:range:value:"), a1, (tratto){0, DIM}, 0x5A);
	M0(e, "endEncoding");
	if (manda("riempimento", cb)) giusti("riempimento", a1, 0x5A5A5A5A);

	/* la sorgente la scrive il processore: la copia si giudica anche se il riempimento non è riuscito */
	memset(M0(a1, "contents"), 0x3C, DIM);
	partenza("copia", a2, 0x22, 0x3C3C3C3C);
	cb = M0(coda, "commandBuffer");
	e = M0(cb, "blitCommandEncoder");
	((void (*)(void *, void *, void *, ul, void *, ul, ul))msg)(e,
		S("copyFromBuffer:sourceOffset:toBuffer:destinationOffset:size:"), a1, 0, a2, 0, DIM);
	M0(e, "endEncoding");
	if (manda("copia", cb)) giusti("copia", a2, 0x3C3C3C3C);

	disegna("fondo", dev, coda, 0, (colore){0, 1, 0, 1}, 0xFF00FF00);

	void *err = 0, *src = (void *)CFStringCreateWithCString(0, SORGENTE, UTF8);
	long t0 = ms();
	void *l = ((void *(*)(void *, void *, void *, void *, void **))msg)(dev, S("newLibraryWithSource:options:error:"), src, 0, &err);
	p("shader compilati dal sorgente: %s (%ld ms)%s%s", l ? "si" : "NO", ms() - t0, l ? "" : ": ", l ? "" : perche(err, b, sizeof b));
	if (!l) return 6;
#define FUNZ(n) M1(l, "newFunctionWithName:", CFStringCreateWithCString(0, n, UTF8))
	err = 0;
	t0 = ms();
	void *cp = ((void *(*)(void *, void *, void *, void **))msg)(dev, S("newComputePipelineStateWithFunction:error:"), FUNZ("calcolo"), &err);
	p("pipeline di calcolo: %s (%ld ms)%s%s", cp ? "si" : "NO", ms() - t0, cp ? "" : ": ", cp ? "" : perche(err, b, sizeof b));
	if (cp) {
		void *o = nuovo_buf(dev, 0x11);
		cb = M0(coda, "commandBuffer");
		e = M0(cb, "computeCommandEncoder");
		V1(e, "setComputePipelineState:", cp);
		((void (*)(void *, void *, void *, ul, ul))msg)(e, S("setBuffer:offset:atIndex:"), o, 0, 0);
		((void (*)(void *, void *, terna, terna))msg)(e, S("dispatchThreadgroups:threadsPerThreadgroup:"),
			(terna){DIM / 4 / 64, 1, 1}, (terna){64, 1, 1});
		M0(e, "endEncoding");
		if (manda("calcolo", cb)) giusti("calcolo", o, 0xC0DE0001);
	}
	void *pd = M0(M0(classe("MTLRenderPipelineDescriptor"), "alloc"), "init");
	V1(pd, "setVertexFunction:", FUNZ("vertice"));
	V1(pd, "setFragmentFunction:", FUNZ("punto"));
	V1(M1(M0(pd, "colorAttachments"), "objectAtIndexedSubscript:", 0), "setPixelFormat:", 70);
	err = 0;
	t0 = ms();
	void *rps = ((void *(*)(void *, void *, void *, void **))msg)(dev, S("newRenderPipelineStateWithDescriptor:error:"), pd, &err);
	p("pipeline di disegno: %s (%ld ms)%s%s", rps ? "si" : "NO", ms() - t0, rps ? "" : ": ", rps ? "" : perche(err, b, sizeof b));
	if (rps) disegna("triangolo", dev, coda, rps, (colore){0, 0, 1, 1}, 0xFF0000FF);
	return 0;
}

/* -------------------------------------------------- CGL -------------------------------------------------- */
static int renderer(void)
{
	void *gl = apri("/System/Library/Frameworks/OpenGL.framework/OpenGL");
	if (!gl) return 2;
	int (*CGLQueryRendererInfo)(uint32_t, void **, int *) = sim(gl, "CGLQueryRendererInfo");
	int (*CGLDescribeRenderer)(void *, int, int, int *) = sim(gl, "CGLDescribeRenderer");
	if (!CGLQueryRendererInfo || !CGLDescribeRenderer) return 2;
	void *ri = 0;
	int n = 0, amd = 0;
	long t0 = ms();
	int e = CGLQueryRendererInfo(0xFFFFFFFF, &ri, &n);
	p("CGLQueryRendererInfo: errore %d, %d renderer (%ld ms)", e, n, ms() - t0);
	for (int i = 0; !e && i < n; i++) {
		int id = -1, acc = -1, on = -1, vram = -1, glv = -1;
		CGLDescribeRenderer(ri, i, 70, &id);
		CGLDescribeRenderer(ri, i, 73, &acc);
		CGLDescribeRenderer(ri, i, 129, &on);
		CGLDescribeRenderer(ri, i, 131, &vram);
		CGLDescribeRenderer(ri, i, 133, &glv);
		int a = (id & 0xFFFFF00) == 0x21B00 || (id & 0xFF000) == 0x21000;
		amd += a;
		p("  renderer %d: ID %#x%s, accelerato %d, in linea %d, VRAM %d MB, OpenGL %d", i, id, a ? " (AMD)" : "", acc,
		  on, vram, glv);
	}
	p("renderer AMD: %d", amd);
	return 0;
}

/* -------------------------------------------------- video -------------------------------------------------- */
#define FCC(a, b, c, d) ((uint32_t)(a) << 24 | (uint32_t)(b) << 16 | (uint32_t)(c) << 8 | (uint32_t)(d))
static int video(void)
{
	if (!carica_cf()) return 2;
	void *vt = apri("/System/Library/Frameworks/VideoToolbox.framework/VideoToolbox");
	if (!vt) return 2;
	unsigned char (*VTIsHardwareDecodeSupported)(uint32_t) = sim(vt, "VTIsHardwareDecodeSupported");
	if (VTIsHardwareDecodeSupported) {
		p("VTIsHardwareDecodeSupported: H.264 %d, HEVC %d, VP9 %d, AV1 %d", VTIsHardwareDecodeSupported(FCC('a', 'v', 'c', '1')),
		  VTIsHardwareDecodeSupported(FCC('h', 'v', 'c', '1')), VTIsHardwareDecodeSupported(FCC('v', 'p', '0', '9')),
		  VTIsHardwareDecodeSupported(FCC('a', 'v', '0', '1')));
	}
	int (*VTCopyVideoEncoderList)(CFTypeRef, CFTypeRef *) = sim(vt, "VTCopyVideoEncoderList");
	if (!VTCopyVideoEncoderList) return 2;
	CFTypeRef a = 0;
	int st = VTCopyVideoEncoderList(0, &a);
	long n = a ? CFArrayGetCount(a) : 0;
	p("VTCopyVideoEncoderList: stato %d, %ld codificatori", st, n);
	CFTypeRef kid = chiave(vt, "kVTVideoEncoderList_EncoderID");
	CFTypeRef khw = chiave(vt, "kVTVideoEncoderList_IsHardwareAccelerated");
	for (long i = 0; i < n; i++) {
		CFTypeRef d = CFArrayGetValueAtIndex(a, i);
		char b1[200], b2[60];
		descr(kid ? CFDictionaryGetValue(d, kid) : 0, b1, sizeof b1);
		descr(khw ? CFDictionaryGetValue(d, khw) : 0, b2, sizeof b2);
		if (contiene(b1, "AMD") || contiene(b1, "amd") || contiene(b2, "true") || contiene(b2, "1"))
			p("  codificatore %ld: %s, hardware %s", i, b1, b2);
	}
	if (a) CFRelease(a);
	return 0;
}

/* ----------------------------------- principale: un processo per passo ----------------------------------- */
static void lancia(const char *self, char *const argv[], int limite)
{
	int pid = 0;
	int r = posix_spawn(&pid, self, 0, 0, argv, *_NSGetEnviron());
	if (r) {
		p("passo [%s]: posix_spawn errore %d", argv[1], r);
		return;
	}
	long t0 = time(0);
	int st = 0, w = 0;
	while ((w = waitpid(pid, &st, 1 /* WNOHANG */)) == 0 && time(0) - t0 < limite) usleep(200000);
	if (w == 0) {
		p("passo [%s] (pid %d): FERMO dopo %d s, lo chiudo", argv[1], pid, limite);
		kill(pid, 9);
		waitpid(pid, &st, 0);
		return;
	}
	if ((st & 0x7f) == 0)
		p("passo [%s] (pid %d): finito in %ld s, uscita %d", argv[1], pid, time(0) - t0, (st >> 8) & 0xff);
	else
		p("passo [%s] (pid %d): CHIUSO DAL SEGNALE %d dopo %ld s", argv[1], pid, st & 0x7f, time(0) - t0);
}

int main(int argc, char **argv)
{
	if (argc >= 2) {
		passo = argv[1];
		int r = 1;
		if (!strcmp(argv[1], "ambiente")) r = ambiente();
		else if (!strcmp(argv[1], "dlopen")) r = prova_dlopen();
		else if (!strcmp(argv[1], "metal")) r = metal();
		else if (!strcmp(argv[1], "lavoro")) r = lavoro();
		else if (!strcmp(argv[1], "renderer")) r = renderer();
		else if (!strcmp(argv[1], "video")) r = video();
		else p("passo sconosciuto");
		usleep(300000);
		return r;
	}
	p("inizio (pid %d); attendo 90 s che il sistema parta", getpid());
	sleep(90);
	static char *const PASSI[] = {"ambiente", "dlopen", "metal", "lavoro", "renderer", "video"};
	for (int giro = 1; giro <= 2; giro++) {
		p("giro %d", giro);
		for (unsigned i = 0; i < sizeof PASSI / sizeof PASSI[0]; i++) {
			char *a[3] = {argv[0], PASSI[i], 0};
			lancia(argv[0], a, 90);
		}
		if (giro == 1) sleep(120);
	}
	p("fine");
	return 0;
}
