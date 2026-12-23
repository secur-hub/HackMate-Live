/*
 * HMLProvaVideo — prova della decodifica e della codifica video hardware Intel in macOS 27 (driver video di Tahoe:
 * AppleIntelKBLGraphicsVADriver e la VAME del modello). Lanciato da launchd (org.hackmate.provavideo): aspetta che il
 * sistema sia partito, poi lancia se stesso una volta per ogni passo (così un passo fermo o in crash non ferma gli
 * altri) e scrive tutto sulla console, una riga per fatto, che comincia con "HMLVIDEO".
 *
 * Passi (argomento del programma):
 *   ambiente            modello, versione, chiavi video dell'acceleratore Intel nel registro di IOKit, file installati
 *   dlopen              dlopen dei framework video e dei pacchetti di Tahoe installati (errori di dyld)
 *   dec CODEC MODO      decodifica di 3 fotogrammi 640x480 (dati.h); CODEC h264|hevc; MODO hw = solo hardware
 *                       (RequireHardwareAcceleratedVideoDecoder), sw = solo software, auto = come sceglie VideoToolbox
 *   cod CODEC MODO      codifica di 3 fotogrammi 640x480; hw = RequireHardwareAcceleratedVideoEncoder; hw6n = 6
 *                       fotogrammi, un'immagine nuova per ognuno; hwrt = 4 fotogrammi, immagini nuove, tempo reale,
 *                       nessun riordino, nessun ritardo (MaxFrameDelayCount 0) e CompleteFrames dopo ognuno
 *   elenco              VTCopyVideoEncoderList
 *
 * Framework presi con dlopen/dlsym: se manca un simbolo lo dice e va avanti. Nessun file Apple per costruirlo.
 */
#include <stdarg.h>
#include <stdint.h>
#include <stddef.h>
#include "dati.h"

/* libSystem */
extern long write(int, const void *, size_t);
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
extern void exit(int);
extern int posix_spawn(int *, const char *, const void *, const void *, char *const[], char *const[]);
extern int waitpid(int, int *, int);
extern int kill(int, int);
extern int getpid(void);
extern char ***_NSGetEnviron(void);
extern int sysctlbyname(const char *, void *, size_t *, void *, size_t);
extern int access(const char *, int);
extern long time(long *);
extern long read(int, void *, size_t);
extern int close(int);

#define RTLD_NOW 2
#define RTLD_DEFAULT ((void *)-2)

static const char *passo = "principale";
static int fd = -1;

static void p(const char *fmt, ...)
{
	char riga[1200];
	int n = snprintf(riga, sizeof riga, "HMLVIDEO[%d %s] ", getpid(), passo);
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
	if (fd < 0) {
		fd = open("/dev/console", 1 | 0x20000); /* O_WRONLY | O_NOCTTY */
		if (fd < 0) fd = 1;
	}
	write(fd, riga, n);
}

/* ---------- tipi di CoreFoundation, CoreMedia, CoreVideo, VideoToolbox, IOKit (solo quello che serve) ---------- */
typedef const void *CFTypeRef;
typedef int32_t OSStatus;
typedef struct { int64_t value; int32_t timescale; uint32_t flags; int64_t epoch; } CMTime;
typedef struct { CMTime duration, pts, dts; } CMSampleTimingInfo;
typedef void (*DecCb)(void *, void *, OSStatus, uint32_t, CFTypeRef, CMTime, CMTime);
typedef struct { DecCb cb; void *refcon; } DecCbRecord;
typedef void (*CodCb)(void *, void *, OSStatus, uint32_t, CFTypeRef);
#define UTF8 0x08000100u
#define FCC(a, b, c, d) (((uint32_t)(a) << 24) | ((uint32_t)(b) << 16) | ((uint32_t)(c) << 8) | (uint32_t)(d))

static void *lib_cf, *lib_cm, *lib_cv, *lib_vt, *lib_io;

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
#define S(lib, tipo, nome) static __typeof__(tipo) nome; nome = (__typeof__(tipo))sim(lib, #nome)

/* CF */
static CFTypeRef (*CFCopyDescription)(CFTypeRef);
static int (*CFStringGetCString)(CFTypeRef, char *, long, uint32_t);
static CFTypeRef (*CFStringCreateWithCString)(CFTypeRef, const char *, uint32_t);
static void (*CFRelease)(CFTypeRef);
static CFTypeRef (*CFDictionaryCreate)(CFTypeRef, const void **, const void **, long, const void *, const void *);
static CFTypeRef (*CFDictionaryGetValue)(CFTypeRef, CFTypeRef);
static long (*CFArrayGetCount)(CFTypeRef);
static CFTypeRef (*CFArrayGetValueAtIndex)(CFTypeRef, long);
static const void *kCFTypeDictionaryKeyCallBacks_, *kCFTypeDictionaryValueCallBacks_;
static CFTypeRef cf_true, cf_false, cf_null_alloc;

static int carica_cf(void)
{
	lib_cf = apri("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation");
	CFCopyDescription = sim(lib_cf, "CFCopyDescription");
	CFStringGetCString = sim(lib_cf, "CFStringGetCString");
	CFStringCreateWithCString = sim(lib_cf, "CFStringCreateWithCString");
	CFRelease = sim(lib_cf, "CFRelease");
	CFDictionaryCreate = sim(lib_cf, "CFDictionaryCreate");
	CFDictionaryGetValue = sim(lib_cf, "CFDictionaryGetValue");
	CFArrayGetCount = sim(lib_cf, "CFArrayGetCount");
	CFArrayGetValueAtIndex = sim(lib_cf, "CFArrayGetValueAtIndex");
	kCFTypeDictionaryKeyCallBacks_ = sim(lib_cf, "kCFTypeDictionaryKeyCallBacks");
	kCFTypeDictionaryValueCallBacks_ = sim(lib_cf, "kCFTypeDictionaryValueCallBacks");
	CFTypeRef *t = sim(lib_cf, "kCFBooleanTrue"), *f = sim(lib_cf, "kCFBooleanFalse"), *n = sim(lib_cf, "kCFAllocatorNull");
	cf_true = t ? *t : 0;
	cf_false = f ? *f : 0;
	cf_null_alloc = n ? *n : 0;
	return CFCopyDescription && CFStringGetCString && CFRelease && CFDictionaryCreate && cf_true && cf_false &&
	       kCFTypeDictionaryKeyCallBacks_ && kCFTypeDictionaryValueCallBacks_;
}

/* descrizione di un oggetto CF su una riga, al massimo n caratteri */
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
	CFTypeRef *k = sim(lib, nome);
	return k ? *k : 0;
}

static CFTypeRef dizionario1(CFTypeRef k, CFTypeRef v)
{
	if (!k) return 0;
	const void *ks[1] = {k}, *vs[1] = {v};
	return CFDictionaryCreate(0, ks, vs, 1, kCFTypeDictionaryKeyCallBacks_, kCFTypeDictionaryValueCallBacks_);
}

/* ------------------------------------------------ ambiente ------------------------------------------------ */
static void sysctl_testo(const char *nome)
{
	char v[256];
	size_t n = sizeof v - 1;
	if (sysctlbyname(nome, v, &n, 0, 0) == 0) {
		v[n] = 0;
		p("%s: %s", nome, v);
	} else {
		p("%s: (non leggibile)", nome);
	}
}

static const char *const PEZZI[] = {
	"/System/Library/Extensions/AppleIntelKBLGraphicsVADriver.bundle/Contents/MacOS/AppleIntelKBLGraphicsVADriver",
	"/System/Library/Extensions/AppleIntelCFLGraphicsVAME.bundle/Contents/MacOS/AppleIntelCFLGraphicsVAME",
	"/System/Library/Extensions/AppleIntelKBLGraphicsVAME.bundle/Contents/MacOS/AppleIntelKBLGraphicsVAME",
	0};

static int ambiente(void)
{
	sysctl_testo("kern.osversion");
	sysctl_testo("kern.osproductversion");
	sysctl_testo("hw.model");
	sysctl_testo("machdep.cpu.brand_string");
	if (!carica_cf()) return 2;
	lib_io = apri("/System/Library/Frameworks/IOKit.framework/IOKit");
	S(lib_io, CFTypeRef (*)(const char *), IOServiceMatching);
	S(lib_io, int (*)(uint32_t, CFTypeRef, uint32_t *), IOServiceGetMatchingServices);
	S(lib_io, uint32_t (*)(uint32_t), IOIteratorNext);
	S(lib_io, int (*)(uint32_t, char *), IOObjectGetClass);
	S(lib_io, CFTypeRef (*)(uint32_t, CFTypeRef, CFTypeRef, uint32_t), IORegistryEntryCreateCFProperty);
	S(lib_io, int (*)(uint32_t), IOObjectRelease);
	if (!IOServiceMatching || !IOServiceGetMatchingServices || !IOIteratorNext || !IORegistryEntryCreateCFProperty)
		return 2;
	static const char *const CHIAVI[] = {"IODVDBundleName", "IOVARendererID", "IOVARendererSubID", "IOGVACodec",
		"IOGVAScaler", "IOGVABGRAEnc", "IOGVAHEVCDecode", "IOGVAHEVCEncode", "IOGVAXDecode", "IOGVAVTCapabilities",
		"IOGVAEncoderRestricted", "MetalPluginName", "IOGLBundleName", "IOClass", 0};
	static const char *const CLASSI[] = {"IOAccelerator", "IOGraphicsAccelerator2", 0};
	for (int c = 0; CLASSI[c]; c++) {
		uint32_t it = 0;
		int kr = IOServiceGetMatchingServices(0, IOServiceMatching(CLASSI[c]), &it);
		int n = 0;
		uint32_t o;
		while (kr == 0 && (o = IOIteratorNext(it))) {
			char cl[128] = "?";
			IOObjectGetClass(o, cl);
			p("registro: %s numero %d, classe %s", CLASSI[c], n++, cl);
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
		p("registro: %s, %d servizi (kr %#x)", CLASSI[c], n, kr);
	}
	/* identita' della macchina come la vede chi sceglie le funzioni video per modello (board-id) */
	S(lib_io, uint32_t (*)(uint32_t, const char *), IORegistryEntryFromPath);
	if (IORegistryEntryFromPath) {
		uint32_t radice = IORegistryEntryFromPath(0, "IODeviceTree:/");
		static const char *const RAD[] = {"board-id", "model", "compatible", "target-type", 0};
		for (int k = 0; radice && RAD[k]; k++) {
			CFTypeRef ks = CFStringCreateWithCString(0, RAD[k], UTF8);
			CFTypeRef v = IORegistryEntryCreateCFProperty(radice, ks, 0, 0);
			char b[400];
			p("IODeviceTree:/ %s = %s", RAD[k], descr(v, b, sizeof b));
			if (v) CFRelease(v);
			CFRelease(ks);
		}
	}
	sysctl_testo("hw.target");
	sysctl_testo("hw.product");
	sysctl_testo("kern.bootargs");
	for (int i = 0; PEZZI[i]; i++) p("file %s: %s", PEZZI[i], access(PEZZI[i], 0) == 0 ? "c'e" : "manca");
	static const char *const ALTRI[] = {
		"/System/Library/Frameworks/VideoToolbox.framework/Versions/A/XPCServices/VTDecoderXPCService.xpc",
		"/System/Library/Frameworks/VideoToolbox.framework/Versions/A/XPCServices/VTEncoderXPCService.xpc",
		"/System/Library/PrivateFrameworks/AppleGVA.framework", "/System/Library/PrivateFrameworks/AppleGVACore.framework",
		"/System/Library/PrivateFrameworks/AppleVA.framework", "/System/Library/PrivateFrameworks/AppleVPA.framework",
		"/System/Library/Video/Plug-Ins/AppleGVAHEVCDecoder.bundle", "/System/Library/Video/Plug-Ins/AppleGVAHEVCEncoder.bundle",
		"/System/Library/Video/Plug-Ins/AppleGVAVPXDecoder.bundle", "/System/Library/Video/Plug-Ins/AppleVADriver.bundle",
		"/System/Library/Video/Plug-Ins/AppleH264HWEncoder.bundle", "/System/Library/Video/Plug-Ins/AppleProResHWDecoder.bundle",
		0};
	for (int i = 0; ALTRI[i]; i++) p("file %s: %s", ALTRI[i], access(ALTRI[i], 0) == 0 ? "c'e" : "manca");
	return 0;
}

/* ------------------------------------------------- dlopen ------------------------------------------------- */
static int prova_dlopen(void)
{
	static const char *const LIB[] = {
		"/System/Library/Frameworks/VideoToolbox.framework/VideoToolbox",
		"/System/Library/Frameworks/CoreMedia.framework/CoreMedia",
		"/System/Library/PrivateFrameworks/AppleGVA.framework/AppleGVA",
		"/System/Library/PrivateFrameworks/AppleGVACore.framework/AppleGVACore",
		"/System/Library/PrivateFrameworks/AppleVA.framework/AppleVA",
		"/System/Library/PrivateFrameworks/AppleVPA.framework/AppleVPA",
		0};
	for (int i = 0; LIB[i]; i++) {
		void *h = dlopen(LIB[i], RTLD_NOW);
		p("dlopen %s: %s", LIB[i], h ? "riuscito" : dlerror());
	}
	for (int i = 0; PEZZI[i]; i++) {
		if (access(PEZZI[i], 0)) {
			p("dlopen %s: file assente, saltato", PEZZI[i]);
			continue;
		}
		p("dlopen %s ...", PEZZI[i]);
		void *h = dlopen(PEZZI[i], RTLD_NOW);
		p("dlopen %s: %s", PEZZI[i], h ? "riuscito" : dlerror());
	}
	return 0;
}

/* ------------------------------------------- VideoToolbox: comune ------------------------------------------ */
static int carica_vt(void)
{
	if (!carica_cf()) return 0;
	lib_cm = apri("/System/Library/Frameworks/CoreMedia.framework/CoreMedia");
	lib_cv = apri("/System/Library/Frameworks/CoreVideo.framework/CoreVideo");
	lib_vt = apri("/System/Library/Frameworks/VideoToolbox.framework/VideoToolbox");
	return lib_vt && lib_cm && lib_cv;
}

static void proprieta(CFTypeRef sess, const char *nome)
{
	S(lib_vt, OSStatus (*)(CFTypeRef, CFTypeRef, CFTypeRef, void *), VTSessionCopyProperty);
	CFTypeRef k = chiave(lib_vt, nome);
	if (!k || !VTSessionCopyProperty) return;
	CFTypeRef v = 0;
	OSStatus st = VTSessionCopyProperty(sess, k, 0, &v);
	char b[400];
	p("proprieta' %s: stato %d, valore %s", nome, (int)st, descr(v, b, sizeof b));
	if (v) CFRelease(v);
}

static size_t (*CVPixelBufferGetWidth)(CFTypeRef), (*CVPixelBufferGetHeight)(CFTypeRef);
static uint32_t (*CVPixelBufferGetPixelFormatType)(CFTypeRef);
static int32_t (*CVPixelBufferLockBaseAddress)(CFTypeRef, uint64_t), (*CVPixelBufferUnlockBaseAddress)(CFTypeRef, uint64_t);
static void *(*CVPixelBufferGetBaseAddressOfPlane)(CFTypeRef, size_t);
static size_t (*CVPixelBufferGetBytesPerRowOfPlane)(CFTypeRef, size_t), (*CVPixelBufferGetHeightOfPlane)(CFTypeRef, size_t);
static size_t (*CVPixelBufferGetWidthOfPlane)(CFTypeRef, size_t), (*CVPixelBufferGetPlaneCount)(CFTypeRef);
static CFTypeRef (*CVPixelBufferGetIOSurface)(CFTypeRef);

static void carica_cv(void)
{
	CVPixelBufferGetWidth = sim(lib_cv, "CVPixelBufferGetWidth");
	CVPixelBufferGetHeight = sim(lib_cv, "CVPixelBufferGetHeight");
	CVPixelBufferGetPixelFormatType = sim(lib_cv, "CVPixelBufferGetPixelFormatType");
	CVPixelBufferLockBaseAddress = sim(lib_cv, "CVPixelBufferLockBaseAddress");
	CVPixelBufferUnlockBaseAddress = sim(lib_cv, "CVPixelBufferUnlockBaseAddress");
	CVPixelBufferGetBaseAddressOfPlane = sim(lib_cv, "CVPixelBufferGetBaseAddressOfPlane");
	CVPixelBufferGetBytesPerRowOfPlane = sim(lib_cv, "CVPixelBufferGetBytesPerRowOfPlane");
	CVPixelBufferGetHeightOfPlane = sim(lib_cv, "CVPixelBufferGetHeightOfPlane");
	CVPixelBufferGetWidthOfPlane = sim(lib_cv, "CVPixelBufferGetWidthOfPlane");
	CVPixelBufferGetPlaneCount = sim(lib_cv, "CVPixelBufferGetPlaneCount");
	CVPixelBufferGetIOSurface = sim(lib_cv, "CVPixelBufferGetIOSurface");
}

static const char *fcc(uint32_t v, char *b)
{
	for (int i = 0; i < 4; i++) {
		char c = (char)(v >> (24 - 8 * i));
		b[i] = (c >= 32 && c < 127) ? c : '?';
	}
	b[4] = 0;
	return b;
}

/* --------------------------------------------- decodifica --------------------------------------------- */
static int dec_uscite;
static unsigned long somma_attesa, riga0_attesa;

static void dec_cb(void *refcon, void *fot, OSStatus st, uint32_t flag, CFTypeRef img, CMTime pts, CMTime dur)
{
	(void)refcon;
	(void)dur;
	dec_uscite++;
	char f4[5];
	if (!img) {
		p("uscita fotogramma %ld: stato %d, flag %#x, nessuna immagine", (long)fot, (int)st, flag);
		return;
	}
	size_t w = CVPixelBufferGetWidth(img), h = CVPixelBufferGetHeight(img);
	uint32_t pf = CVPixelBufferGetPixelFormatType(img);
	size_t piani = CVPixelBufferGetPlaneCount ? CVPixelBufferGetPlaneCount(img) : 0;
	int ios = CVPixelBufferGetIOSurface && CVPixelBufferGetIOSurface(img) != 0;
	unsigned long somma = 0, riga0 = 0, nonzero = 0;
	if (CVPixelBufferLockBaseAddress(img, 1) == 0) {
		const unsigned char *y = CVPixelBufferGetBaseAddressOfPlane(img, 0);
		size_t bpr = CVPixelBufferGetBytesPerRowOfPlane(img, 0);
		size_t yh = CVPixelBufferGetHeightOfPlane(img, 0), yw = CVPixelBufferGetWidthOfPlane(img, 0);
		if (y && piani >= 1) {
			for (size_t r = 0; r < yh; r++)
				for (size_t c = 0; c < yw; c++) {
					unsigned v = y[r * bpr + c];
					somma += v;
					nonzero += v != 0;
					if (r == 0) riga0 += v;
				}
		}
		CVPixelBufferUnlockBaseAddress(img, 1);
	}
	p("uscita fotogramma %ld: stato %d, flag %#x, %zux%zu %s, %zu piani, IOSurface %s, pts %lld/%d; luminanza: somma %lu "
	  "(attesa nel fotogramma 0: %lu), riga 0 %lu (attesa %lu), punti non nulli %lu",
	  (long)fot, (int)st, flag, w, h, fcc(pf, f4), piani, ios ? "si" : "no", (long long)pts.value, pts.timescale, somma,
	  somma_attesa, riga0, riga0_attesa, nonzero);
	if ((long)fot == 0)
		p("fotogramma 0 %s", somma == somma_attesa ? "UGUALE a quello di ffmpeg (decodifica vera)" : "DIVERSO da quello di ffmpeg");
}

static int dec(const char *codec, const char *modo)
{
	if (!carica_vt()) return 2;
	carica_cv();
	int hevc = strcmp(codec, "hevc") == 0;
	uint32_t tipo = hevc ? FCC('h', 'v', 'c', '1') : FCC('a', 'v', 'c', '1');
	somma_attesa = hevc ? HEVC_SOMMA_Y : H264_SOMMA_Y;
	riga0_attesa = hevc ? HEVC_SOMMA_RIGA0 : H264_SOMMA_RIGA0;
	S(lib_vt, unsigned char (*)(uint32_t), VTIsHardwareDecodeSupported);
	if (VTIsHardwareDecodeSupported) p("VTIsHardwareDecodeSupported(%s) = %d", codec, VTIsHardwareDecodeSupported(tipo));

	CFTypeRef fmt = 0;
	OSStatus st;
	if (hevc) {
		S(lib_cm, OSStatus (*)(CFTypeRef, size_t, const uint8_t *const *, const size_t *, int, CFTypeRef, CFTypeRef *),
		  CMVideoFormatDescriptionCreateFromHEVCParameterSets);
		if (!CMVideoFormatDescriptionCreateFromHEVCParameterSets) return 2;
		const uint8_t *ps[3] = {hevc_ps32, hevc_ps33, hevc_ps34};
		size_t sz[3] = {sizeof hevc_ps32, sizeof hevc_ps33, sizeof hevc_ps34};
		st = CMVideoFormatDescriptionCreateFromHEVCParameterSets(0, 3, ps, sz, 4, 0, &fmt);
	} else {
		S(lib_cm, OSStatus (*)(CFTypeRef, size_t, const uint8_t *const *, const size_t *, int, CFTypeRef *),
		  CMVideoFormatDescriptionCreateFromH264ParameterSets);
		if (!CMVideoFormatDescriptionCreateFromH264ParameterSets) return 2;
		const uint8_t *ps[2] = {h264_ps7, h264_ps8};
		size_t sz[2] = {sizeof h264_ps7, sizeof h264_ps8};
		st = CMVideoFormatDescriptionCreateFromH264ParameterSets(0, 2, ps, sz, 4, &fmt);
	}
	p("formato %s dai parametri: stato %d", codec, (int)st);
	if (st || !fmt) return 3;

	CFTypeRef spec = 0;
	if (!strcmp(modo, "hw"))
		spec = dizionario1(chiave(lib_vt, "kVTVideoDecoderSpecification_RequireHardwareAcceleratedVideoDecoder"), cf_true);
	else if (!strcmp(modo, "sw"))
		spec = dizionario1(chiave(lib_vt, "kVTVideoDecoderSpecification_EnableHardwareAcceleratedVideoDecoder"), cf_false);
	char b[600];
	p("specifica del decodificatore (%s): %s", modo, descr(spec, b, sizeof b));

	S(lib_vt, OSStatus (*)(CFTypeRef, CFTypeRef, CFTypeRef, CFTypeRef, const DecCbRecord *, CFTypeRef *), VTDecompressionSessionCreate);
	S(lib_vt, OSStatus (*)(CFTypeRef, CFTypeRef, uint32_t, void *, uint32_t *), VTDecompressionSessionDecodeFrame);
	S(lib_vt, OSStatus (*)(CFTypeRef), VTDecompressionSessionWaitForAsynchronousFrames);
	S(lib_vt, void (*)(CFTypeRef), VTDecompressionSessionInvalidate);
	S(lib_cm, OSStatus (*)(CFTypeRef, void *, size_t, CFTypeRef, const void *, size_t, size_t, uint32_t, CFTypeRef *),
	  CMBlockBufferCreateWithMemoryBlock);
	S(lib_cm, OSStatus (*)(CFTypeRef, CFTypeRef, CFTypeRef, long, long, const CMSampleTimingInfo *, long, const size_t *, CFTypeRef *),
	  CMSampleBufferCreateReady);
	if (!VTDecompressionSessionCreate || !VTDecompressionSessionDecodeFrame || !CMBlockBufferCreateWithMemoryBlock ||
	    !CMSampleBufferCreateReady)
		return 2;

	DecCbRecord cb = {dec_cb, 0};
	CFTypeRef sess = 0;
	p("VTDecompressionSessionCreate ...");
	st = VTDecompressionSessionCreate(0, fmt, spec, 0, &cb, &sess);
	p("VTDecompressionSessionCreate(%s, %s): stato %d, sessione %s", codec, modo, (int)st, sess ? "si" : "no");
	if (st || !sess) return 4;
	proprieta(sess, "kVTDecompressionPropertyKey_UsingHardwareAcceleratedVideoDecoder");
	proprieta(sess, "kVTDecompressionPropertyKey_UsingGPURegistryID");

	int n = hevc ? HEVC_FOTOGRAMMI : H264_FOTOGRAMMI;
	for (long i = 0; i < n; i++) {
		const unsigned char *d = hevc ? hevc_f[i] : h264_f[i];
		size_t len = hevc ? hevc_fl[i] : h264_fl[i];
		CFTypeRef bb = 0, sb = 0;
		st = CMBlockBufferCreateWithMemoryBlock(0, (void *)d, len, cf_null_alloc, 0, 0, len, 0, &bb);
		if (st) {
			p("blocco %ld: stato %d", i, (int)st);
			break;
		}
		CMSampleTimingInfo t = {{1, 30, 1, 0}, {i, 30, 1, 0}, {i, 30, 1, 0}};
		st = CMSampleBufferCreateReady(0, bb, fmt, 1, 1, &t, 1, &len, &sb);
		if (st) {
			p("campione %ld: stato %d", i, (int)st);
			break;
		}
		uint32_t info = 0;
		p("decodifica fotogramma %ld (%zu byte) ...", i, len);
		st = VTDecompressionSessionDecodeFrame(sess, sb, 0, (void *)i, &info);
		p("decodifica fotogramma %ld: stato %d, info %#x", i, (int)st, info);
		CFRelease(sb);
		CFRelease(bb);
	}
	if (VTDecompressionSessionWaitForAsynchronousFrames) {
		st = VTDecompressionSessionWaitForAsynchronousFrames(sess);
		p("attesa dei fotogrammi: stato %d; uscite ricevute %d su %d", (int)st, dec_uscite, n);
	}
	if (VTDecompressionSessionInvalidate) VTDecompressionSessionInvalidate(sess);
	CFRelease(sess);
	return 0;
}

/* ---------------------------------------------- codifica ---------------------------------------------- */
static int cod_uscite;
static void cod_cb(void *refcon, void *fot, OSStatus st, uint32_t flag, CFTypeRef sb)
{
	(void)refcon;
	cod_uscite++;
	S(lib_cm, size_t (*)(CFTypeRef), CMSampleBufferGetTotalSampleSize);
	p("uscita codifica fotogramma %ld: stato %d, flag %#x, %zu byte", (long)fot, (int)st, flag,
	  sb && CMSampleBufferGetTotalSampleSize ? CMSampleBufferGetTotalSampleSize(sb) : (size_t)0);
}

static int ha(const char *s, const char *pezzo)
{
	for (; *s; s++) {
		const char *a = s, *b = pezzo;
		while (*a && *b && *a == *b) a++, b++;
		if (!*b) return 1;
	}
	return 0;
}

/* una proprietà della sessione di codifica (CF): stato nella console */
static void imposta(CFTypeRef sess, const char *nome, CFTypeRef v)
{
	S(lib_vt, OSStatus (*)(CFTypeRef, CFTypeRef, CFTypeRef), VTSessionSetProperty);
	CFTypeRef k = chiave(lib_vt, nome);
	if (!k || !VTSessionSetProperty || !v) {
		p("imposta %s: chiave o funzione mancante", nome);
		return;
	}
	p("imposta %s: stato %d", nome, (int)VTSessionSetProperty(sess, k, v));
}

static int cod(const char *codec, const char *modo)
{
	if (!carica_vt()) return 2;
	carica_cv();
	/* hw6n: 6 fotogrammi con un'immagine nuova ciascuno; hwrt: anche tempo reale, nessun ritardo e CompleteFrames dopo
	   ogni fotogramma. Per capire se la codifica si ferma al terzo fotogramma per l'immagine riusata (ancora in uso dai
	   fotogrammi 0 e 1) o per una coda di due fotogrammi che aspetta il primo finito dal motore video. */
	int nuovi = ha(modo, "6n") || ha(modo, "rt"), rt = ha(modo, "rt");
	long quanti = ha(modo, "6n") ? 6 : rt ? 4 : 3;
	int hevc = strcmp(codec, "hevc") == 0;
	uint32_t tipo = hevc ? FCC('h', 'v', 'c', '1') : FCC('a', 'v', 'c', '1');
	CFTypeRef spec = 0;
	if (!strcmp(modo, "hw") || nuovi)
		spec = dizionario1(chiave(lib_vt, "kVTVideoEncoderSpecification_RequireHardwareAcceleratedVideoEncoder"), cf_true);
	else if (!strcmp(modo, "sw"))
		spec = dizionario1(chiave(lib_vt, "kVTVideoEncoderSpecification_EnableHardwareAcceleratedVideoEncoder"), cf_false);
	char b[600];
	p("specifica del codificatore (%s): %s", modo, descr(spec, b, sizeof b));
	S(lib_vt, OSStatus (*)(CFTypeRef, int32_t, int32_t, uint32_t, CFTypeRef, CFTypeRef, CFTypeRef, CodCb, void *, CFTypeRef *),
	  VTCompressionSessionCreate);
	S(lib_vt, OSStatus (*)(CFTypeRef), VTCompressionSessionPrepareToEncodeFrames);
	S(lib_vt, CFTypeRef (*)(CFTypeRef), VTCompressionSessionGetPixelBufferPool);
	S(lib_vt, OSStatus (*)(CFTypeRef, CFTypeRef, CMTime, CMTime, CFTypeRef, void *, uint32_t *), VTCompressionSessionEncodeFrame);
	S(lib_vt, OSStatus (*)(CFTypeRef, CMTime), VTCompressionSessionCompleteFrames);
	S(lib_vt, void (*)(CFTypeRef), VTCompressionSessionInvalidate);
	S(lib_cv, int32_t (*)(CFTypeRef, CFTypeRef, CFTypeRef *), CVPixelBufferPoolCreatePixelBuffer);
	S(lib_cv, int32_t (*)(CFTypeRef, size_t, size_t, uint32_t, CFTypeRef, CFTypeRef *), CVPixelBufferCreate);
	if (!VTCompressionSessionCreate || !VTCompressionSessionEncodeFrame) return 2;
	CFTypeRef sess = 0;
	p("VTCompressionSessionCreate ...");
	OSStatus st = VTCompressionSessionCreate(0, LARGHEZZA, ALTEZZA, tipo, spec, 0, 0, cod_cb, 0, &sess);
	p("VTCompressionSessionCreate(%s, %s): stato %d, sessione %s", codec, modo, (int)st, sess ? "si" : "no");
	if (st || !sess) return 4;
	proprieta(sess, "kVTCompressionPropertyKey_UsingHardwareAcceleratedVideoEncoder");
	proprieta(sess, "kVTCompressionPropertyKey_EncoderID");
	proprieta(sess, "kVTCompressionPropertyKey_UsingGPURegistryID");
	if (rt) {
		S(lib_cf, CFTypeRef (*)(CFTypeRef, long, const void *), CFNumberCreate);
		int32_t zero = 0;
		CFTypeRef n0 = CFNumberCreate ? CFNumberCreate(0, 3 /* kCFNumberSInt32Type */, &zero) : 0;
		imposta(sess, "kVTCompressionPropertyKey_RealTime", cf_true);
		imposta(sess, "kVTCompressionPropertyKey_AllowFrameReordering", cf_false);
		imposta(sess, "kVTCompressionPropertyKey_MaxFrameDelayCount", n0);
		if (n0) CFRelease(n0);
	}
	proprieta(sess, "kVTCompressionPropertyKey_MaxFrameDelayCount");
	proprieta(sess, "kVTCompressionPropertyKey_AllowFrameReordering");
	proprieta(sess, "kVTCompressionPropertyKey_RealTime");
	if (VTCompressionSessionPrepareToEncodeFrames)
		p("VTCompressionSessionPrepareToEncodeFrames: stato %d", (int)VTCompressionSessionPrepareToEncodeFrames(sess));
	CFTypeRef pool = VTCompressionSessionGetPixelBufferPool ? VTCompressionSessionGetPixelBufferPool(sess) : 0;
	CFTypeRef pb = 0;
	int32_t r;
	if (pool && CVPixelBufferPoolCreatePixelBuffer) {
		r = CVPixelBufferPoolCreatePixelBuffer(0, pool, &pb);
		p("immagine dalla riserva della sessione: stato %d", (int)r);
	}
	if (!pb && CVPixelBufferCreate) {
		r = CVPixelBufferCreate(0, LARGHEZZA, ALTEZZA, FCC('4', '2', '0', 'v'), 0, &pb);
		p("immagine con CVPixelBufferCreate: stato %d", (int)r);
	}
	if (!pb) return 5;
	char f4[5];
	p("immagine: %zux%zu %s, IOSurface %s", CVPixelBufferGetWidth(pb), CVPixelBufferGetHeight(pb),
	  fcc(CVPixelBufferGetPixelFormatType(pb), f4), CVPixelBufferGetIOSurface && CVPixelBufferGetIOSurface(pb) ? "si" : "no");
	long t0 = time(0);
	for (long i = 0; i < quanti; i++) {
		if (nuovi && i > 0) {
			CFTypeRef nb = 0;
			r = pool && CVPixelBufferPoolCreatePixelBuffer ? CVPixelBufferPoolCreatePixelBuffer(0, pool, &nb) : -1;
			if (!nb && CVPixelBufferCreate) r = CVPixelBufferCreate(0, LARGHEZZA, ALTEZZA, FCC('4', '2', '0', 'v'), 0, &nb);
			p("immagine nuova per il fotogramma %ld: stato %d", i, (int)r);
			if (nb) {
				CFRelease(pb);
				pb = nb;
			}
		}
		if (CVPixelBufferLockBaseAddress(pb, 0) == 0) {
			size_t piani = CVPixelBufferGetPlaneCount(pb);
			for (size_t k = 0; k < (piani ? piani : 1); k++) {
				unsigned char *d = CVPixelBufferGetBaseAddressOfPlane(pb, k);
				size_t bpr = CVPixelBufferGetBytesPerRowOfPlane(pb, k), h = CVPixelBufferGetHeightOfPlane(pb, k);
				for (size_t y = 0; d && y < h; y++)
					for (size_t x = 0; x < bpr; x++) d[y * bpr + x] = k ? 128 : (unsigned char)(16 + ((x + y + 8 * i) & 0x7F));
			}
			CVPixelBufferUnlockBaseAddress(pb, 0);
		}
		uint32_t info = 0;
		p("codifica fotogramma %ld ... (a %ld s, uscite finora %d)", i, time(0) - t0, cod_uscite);
		st = VTCompressionSessionEncodeFrame(sess, pb, (CMTime){i, 30, 1, 0}, (CMTime){1, 30, 1, 0}, 0, (void *)i, &info);
		p("codifica fotogramma %ld: stato %d, info %#x (a %ld s)", i, (int)st, info, time(0) - t0);
		if (rt && VTCompressionSessionCompleteFrames) {
			st = VTCompressionSessionCompleteFrames(sess, (CMTime){i, 30, 1, 0});
			p("CompleteFrames fino al fotogramma %ld: stato %d, uscite %d (a %ld s)", i, (int)st, cod_uscite, time(0) - t0);
		}
	}
	if (VTCompressionSessionCompleteFrames) {
		st = VTCompressionSessionCompleteFrames(sess, (CMTime){0, 0, 0, 0});
		p("fine della codifica: stato %d; uscite ricevute %d su %ld", (int)st, cod_uscite, quanti);
	}
	if (VTCompressionSessionInvalidate) VTCompressionSessionInvalidate(sess);
	CFRelease(pb);
	CFRelease(sess);
	return 0;
}

static int elenco(void)
{
	if (!carica_vt()) return 2;
	S(lib_vt, OSStatus (*)(CFTypeRef, CFTypeRef *), VTCopyVideoEncoderList);
	if (!VTCopyVideoEncoderList) return 2;
	CFTypeRef a = 0;
	OSStatus st = VTCopyVideoEncoderList(0, &a);
	long n = a ? CFArrayGetCount(a) : 0;
	p("VTCopyVideoEncoderList: stato %d, %ld codificatori", (int)st, n);
	CFTypeRef kid = chiave(lib_vt, "kVTVideoEncoderList_EncoderID");
	CFTypeRef khw = chiave(lib_vt, "kVTVideoEncoderList_IsHardwareAccelerated");
	CFTypeRef kcod = chiave(lib_vt, "kVTVideoEncoderList_CodecType");
	for (long i = 0; i < n; i++) {
		CFTypeRef d = CFArrayGetValueAtIndex(a, i);
		char b1[200], b2[200], b3[200];
		p("  codificatore %ld: %s, codec %s, hardware %s", i, descr(kid ? CFDictionaryGetValue(d, kid) : 0, b1, sizeof b1),
		  descr(kcod ? CFDictionaryGetValue(d, kcod) : 0, b2, sizeof b2),
		  descr(khw ? CFDictionaryGetValue(d, khw) : 0, b3, sizeof b3));
	}
	if (a) CFRelease(a);
	return 0;
}

/* ----------------------------------- principale: un processo per passo ----------------------------------- */
static void lancia(const char *self, char *const argv[], int limite, int giro)
{
	/* la sonda (HMLVideoSonda.dylib, se caricata): giro 1 os_log normali, giro 2 anche debug e info */
	static char *amb[400];
	char **e = *_NSGetEnviron();
	int k = 0;
	for (; e && e[k] && k < 396; k++) amb[k] = e[k];
	amb[k++] = giro == 1 ? "HML_SONDA=1" : "HML_SONDA=2";
	amb[k] = 0;
	char nome[120];
	snprintf(nome, sizeof nome, "%s %s %s", argv[1], argv[2] ? argv[2] : "", argv[2] && argv[3] ? argv[3] : "");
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
		else if (!strcmp(argv[1], "elenco")) r = elenco();
		else if (!strcmp(argv[1], "dec") && argc >= 4) r = dec(argv[2], argv[3]);
		else if (!strcmp(argv[1], "cod") && argc >= 4) r = cod(argv[2], argv[3]);
		else p("passo sconosciuto");
		usleep(300000);
		return r;
	}
	const char *self = argv[0];
	p("inizio (pid %d); attendo 75 s che il sistema parta", getpid());
	sleep(75);
	static char *const PASSI[][5] = {
		{0, "ambiente", 0}, {0, "dlopen", 0}, {0, "elenco", 0},
		{0, "dec", "h264", "hw", 0}, {0, "dec", "h264", "auto", 0}, {0, "dec", "h264", "sw", 0},
		{0, "dec", "hevc", "hw", 0}, {0, "dec", "hevc", "auto", 0},
		{0, "cod", "h264", "hwrt", 0}, {0, "cod", "h264", "hw", 0}, {0, "cod", "h264", "hw6n", 0},
		{0, "cod", "h264", "auto", 0}, {0, "cod", "hevc", "hw", 0},
	};
	/* hwrt e hw6n solo nelle prove con pile.txt (A21); senza, i passi di sempre (come A12) */
	/* «senzacod» in pile.txt (solo prove): niente codifica, che nel simulatore finisce in un panic del motore video;
	   «codtardi»: la codifica solo nel giro 2 (prima si guarda il resto del sistema) */
	int senza_cod = 0, cod_tardi = 0, varianti = 0;
	{
		char b[128] = {0};
		int f = open("/usr/local/hml-video/pile.txt", 0);
		if (f >= 0) {
			varianti = 1;
			long n = read(f, b, sizeof b - 1);
			close(f);
			if (n > 0) senza_cod = ha(b, "senzacod"), cod_tardi = ha(b, "codtardi");
		}
		if (senza_cod) p("pile.txt: passi di codifica saltati (senzacod)");
		if (cod_tardi) p("pile.txt: passi di codifica solo nel giro 2 (codtardi)");
	}
	for (int giro = 1; giro <= 2; giro++) {
		p("giro %d", giro);
		for (unsigned i = 0; i < sizeof PASSI / sizeof PASSI[0]; i++) {
			if ((senza_cod || (cod_tardi && giro == 1)) && !strcmp(PASSI[i][1], "cod")) continue;
			if (!varianti && PASSI[i][3] && (!strcmp(PASSI[i][3], "hwrt") || !strcmp(PASSI[i][3], "hw6n"))) continue;
			char *a[5];
			a[0] = (char *)self;
			for (int k = 1; k < 5; k++) a[k] = PASSI[i][k];
			lancia(self, a, 90, giro);
		}
		if (giro == 1) {
			p("fine del giro 1; il giro 2 fra 120 s");
			sleep(120);
		}
	}
	p("fine");
	return 0;
}
