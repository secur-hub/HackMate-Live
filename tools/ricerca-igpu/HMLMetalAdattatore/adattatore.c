/*
 * HMLMetalAdattatore — rimette in macOS 27 i 12 metodi Objective-C che il driver Metal Intel di Tahoe usa e che
 * il Metal di macOS 27 ha tolto:
 *   _MTLRenderPipelineState  set{Vertex,Fragment,Tile,Object,Mesh}GlobalConstants{Base,Size}:
 *   _MTLComputePipelineState setGlobalConstants{Base,Size}:
 * Si carica nel processo (per esempio con DYLD_INSERT_LIBRARIES nella lista di WindowServer) e, appena le classi
 * esistono, aggiunge i metodi che mancano. Ogni metodo scrive il valore nella variabile d'istanza con lo stesso
 * nome (_vertexGlobalConstantsBase, ...) se la classe ce l'ha; altrimenti lo conserva in una tabellina nostra e
 * lo dice una volta sullo stderr. Non tocca i metodi che esistono già.
 * Nessun file Apple: solo l'interfaccia pubblica del runtime Objective-C.
 */
/* Niente intestazioni di sistema: si compila su Linux per macOS. */
typedef __UINT64_TYPE__ uint64_t;
typedef __UINT32_TYPE__ uint32_t;
typedef __INTPTR_TYPE__ intptr_t;
typedef __PTRDIFF_TYPE__ ptrdiff_t;
typedef __SIZE_TYPE__ size_t;
extern size_t strlen(const char *);
extern char *strstr(const char *, const char *);
extern void *memcpy(void *, const void *, size_t);
extern long write(int, const void *, size_t);
extern int open(const char *, int, ...);
extern unsigned int sleep(unsigned int);
extern const char *getprogname(void);
extern void *dlopen(const char *, int);
extern void *dlsym(void *, const char *);
extern char *dlerror(void);
typedef struct { long _[8]; } *pthread_t_;
extern int pthread_create(void *, const void *, void *(*)(void *), void *);

/* Sulla console (finisce nel registro seriale della prova), altrimenti sullo stderr. */
static int fd_console = -1;
static void scrivi(const char *a, const char *b, const char *c)
{
	if (fd_console < 0) {
		fd_console = open("/dev/console", 1 | 0x20000); /* O_WRONLY | O_NOCTTY */
		if (fd_console < 0) fd_console = 2;
	}
	char riga[512];
	size_t n = 0;
	const char *parti[] = {"HMLMetal[", getprogname(), "]: ", a, b, c, "\n"};
	for (int i = 0; i < 7; i++) {
		const char *t = parti[i];
		if (!t) continue;
		for (; *t && n < sizeof riga - 2; t++) riga[n++] = *t;
	}
	if (riga[n - 1] != '\n') riga[n++] = '\n';
	write(fd_console, riga, n);
}

static const char *numero(int v, char *buf)
{
	char *p = buf + 11;
	*p = 0;
	do { *--p = (char)('0' + v % 10); v /= 10; } while (v && p > buf);
	return p;
}

typedef struct objc_class *Class;
typedef struct objc_object *id;
typedef struct objc_selector *SEL;
typedef struct objc_ivar *Ivar;
typedef void (*IMP)(void);

extern Class objc_getClass(const char *);
extern Class object_getClass(id);
extern SEL sel_registerName(const char *);
extern const char *sel_getName(SEL);
extern void *class_getInstanceMethod(Class, SEL);
extern int class_addMethod(Class, SEL, IMP, const char *);
extern Ivar class_getInstanceVariable(Class, const char *);
extern ptrdiff_t ivar_getOffset(Ivar);
extern void _dyld_register_func_for_add_image(void (*)(const void *, intptr_t));
extern IMP method_getImplementation(void *);
extern IMP method_setImplementation(void *, IMP);
static int ascolto, righe_ascolto;
static int nome_uguale(const char *, const char *);
static int fd_console;

static const char *const RENDER[] = {
	"setVertexGlobalConstantsBase:", "setVertexGlobalConstantsSize:",
	"setFragmentGlobalConstantsBase:", "setFragmentGlobalConstantsSize:",
	"setTileGlobalConstantsBase:", "setTileGlobalConstantsSize:",
	"setObjectGlobalConstantsBase:", "setObjectGlobalConstantsSize:",
	"setMeshGlobalConstantsBase:", "setMeshGlobalConstantsSize:",
};
static const char *const COMPUTE[] = {"setGlobalConstantsBase:", "setGlobalConstantsSize:"};

/* Valori senza variabile d'istanza: pochi oggetti per volta, basta una tabellina circolare. */
#define POSTI 256
static struct { id obj; SEL sel; uint64_t val; } tabella[POSTI];
static unsigned prossimo, detto;

static void ivar_da_selettore(SEL sel, char *out, size_t n)
{
	/* "setVertexGlobalConstantsBase:" -> "_vertexGlobalConstantsBase" */
	const char *s = sel_getName(sel) + 3;
	size_t l = strlen(s);
	if (l < 2 || l + 2 > n) { out[0] = 0; return; }
	out[0] = '_';
	out[1] = (char)(s[0] >= 'A' && s[0] <= 'Z' ? s[0] + 32 : s[0]);
	memcpy(out + 2, s + 1, l - 2);
	out[l] = 0;
}

static void imposta(id self, SEL sel, uint64_t val)
{
	char nome[64];
	ivar_da_selettore(sel, nome, sizeof nome);
	Ivar iv = nome[0] ? class_getInstanceVariable(object_getClass(self), nome) : 0;
	if (iv) {
		*(uint64_t *)((char *)self + ivar_getOffset(iv)) = val;
		return;
	}
	unsigned i = prossimo++ % POSTI;
	tabella[i].obj = self, tabella[i].sel = sel, tabella[i].val = val;
	if (!detto) {
		detto = 1;
		scrivi(sel_getName(sel), " senza variabile d'istanza: valore tenuto a parte; cercata ", nome);
	}
}

static int aggiungi(const char *classe, const char *const *nomi, int n)
{
	Class c = objc_getClass(classe);
	if (!c)
		return -1;
	int fatti = 0;
	for (int i = 0; i < n; i++) {
		SEL s = sel_registerName(nomi[i]);
		if (!class_getInstanceMethod(c, s) && class_addMethod(c, s, (IMP)imposta, "v24@0:8Q16"))
			fatti++;
	}
	return fatti;
}

/* ---- Trappola sui metodi di Metal che creano librerie e pipeline: se falliscono, l'errore di Metal ------------ */
#define MAXT 12
static SEL trap_sel[MAXT];
static IMP trap_imp[MAXT];
static int trap_n, trap_righe;
static IMP originale(SEL s)
{
	for (int i = 0; i < trap_n; i++)
		if (trap_sel[i] == s)
			return trap_imp[i];
	return 0;
}
static const char *testo_ns(id o);
static void riporta(SEL s, id r, id *err)
{
	if (r || trap_righe > 40)
		return;
	trap_righe++;
	scrivi("FALLITO ", sel_getName(s), err && *err ? testo_ns(*err) : " (senza errore)");
}
static id t1(id self, SEL s, id a, id *err)
{
	id r = ((id (*)(id, SEL, id, id *))originale(s))(self, s, a, err);
	riporta(s, r, err);
	return r;
}
static id t3(id self, SEL s, id a, uint64_t b, id c, id *err)
{
	id r = ((id (*)(id, SEL, id, uint64_t, id, id *))originale(s))(self, s, a, b, c, err);
	riporta(s, r, err);
	return r;
}
static void trappola(Class c, const char *nome, IMP nuova)
{
	SEL s = sel_registerName(nome);
	void *m = class_getInstanceMethod(c, s);
	if (!m || trap_n >= MAXT || originale(s))
		return;
	trap_sel[trap_n] = s;
	trap_imp[trap_n] = method_getImplementation(m);
	trap_n++;
	method_setImplementation(m, nuova);
}
static void trappole(void)
{
	static int fatto;
	Class c = objc_getClass("MTLIGAccelDevice");
	if (fatto || !c)
		return;
	fatto = 1;
	trappola(c, "newRenderPipelineStateWithDescriptor:error:", (IMP)t1);
	trappola(c, "newComputePipelineStateWithFunction:error:", (IMP)t1);
	trappola(c, "newLibraryWithData:error:", (IMP)t1);
	trappola(c, "newLibraryWithURL:error:", (IMP)t1);
	trappola(c, "newDefaultLibraryWithBundle:error:", (IMP)t1);
	trappola(c, "newRenderPipelineStateWithDescriptor:options:reflection:error:", (IMP)t3);
	trappola(c, "newComputePipelineStateWithFunction:options:reflection:error:", (IMP)t3);
	char b1[12];
	scrivi("trappole su librerie e pipeline di MTLIGAccelDevice: ", numero(trap_n, b1), "");
}

static int pronto;

extern int dladdr(const void *, void *);
static void prova(const void *mh, intptr_t slide)
{
	(void)slide;
	if (ascolto && mh && fd_console >= 0) {
		struct { const char *fname; void *fbase; const char *sname; void *saddr; } info;
		const char *nome = getprogname();
		if (nome && nome_uguale(nome, "MTLCompilerService") && dladdr(mh, &info) && info.fname &&
		    (strstr(info.fname, "Intel") || strstr(info.fname, "igc") || strstr(info.fname, "MTLCompiler") ||
		     strstr(info.fname, "GPUCompiler") || strstr(info.fname, "LLVM") || strstr(info.fname, "llvm")))
			scrivi("  caricata nel compilatore: ", info.fname, "");
	}
	trappole();
	if (pronto)
		return;
	int r = aggiungi("_MTLRenderPipelineState", RENDER, 10);
	int c = aggiungi("_MTLComputePipelineState", COMPUTE, 2);
	if (r < 0 || c < 0)
		return; /* Metal non è ancora caricato: si riprova alla prossima libreria */
	pronto = 1;
	char b1[12], b2[12];
	scrivi("metodi aggiunti: _MTLRenderPipelineState ", numero(r, b1), "");
	scrivi("metodi aggiunti: _MTLComputePipelineState ", numero(c, b2), "");
}

/* Diagnosi, una volta sola, qualche secondo dopo l'avvio (non dentro la callback di dyld, che tiene un lock). */
#define RTLD_DEFAULT ((void *)-2)
typedef id (*msg0)(id, SEL);
typedef unsigned long (*msgul)(id, SEL);
typedef const char *(*msgstr)(id, SEL);

static const char *DRIVER = "/System/Library/Extensions/AppleIntelKBLGraphicsMTLDriver.bundle/Contents/MacOS/AppleIntelKBLGraphicsMTLDriver";

static const char *testo_cf(void *cf, char *buf, int n)
{
	if (!cf) return "(assente)";
	typedef unsigned long (*tid)(void *);
	typedef int (*cstr)(void *, char *, long, unsigned int);
	tid CFGetTypeID = (tid)dlsym(RTLD_DEFAULT, "CFGetTypeID");
	tid CFStringGetTypeID0 = (tid)dlsym(RTLD_DEFAULT, "CFStringGetTypeID");
	cstr CFStringGetCString = (cstr)dlsym(RTLD_DEFAULT, "CFStringGetCString");
	if (!CFGetTypeID || !CFStringGetTypeID0 || !CFStringGetCString) return "(CF assente)";
	if (CFGetTypeID(cf) != ((unsigned long (*)(void))CFStringGetTypeID0)()) return "(non è un testo)";
	return CFStringGetCString(cf, buf, n, 0x08000100) ? buf : "(testo illeggibile)";
}

extern const char **objc_copyClassNamesForImage(const char *, unsigned int *);
extern id objc_msgSend(id, SEL, ...);

static unsigned int porta_acceleratore(void)
{
	typedef void *(*fmatch)(const char *);
	typedef unsigned int (*fget)(unsigned int, void *);
	fmatch IOServiceMatching = (fmatch)dlsym(RTLD_DEFAULT, "IOServiceMatching");
	fget IOServiceGetMatchingService = (fget)dlsym(RTLD_DEFAULT, "IOServiceGetMatchingService");
	return IOServiceMatching && IOServiceGetMatchingService ? IOServiceGetMatchingService(0, IOServiceMatching("IOAccelerator")) : 0;
}

/* ---- Ascolto delle chiamate a IOKit (solo durante la creazione a mano del dispositivo) ---------------------- */
typedef int kern_return_t;
extern kern_return_t IOServiceOpen(unsigned int, unsigned int, unsigned int, unsigned int *);
extern kern_return_t IOConnectCallMethod(unsigned int, unsigned int, const uint64_t *, unsigned int, const void *, size_t,
					 uint64_t *, unsigned int *, void *, size_t *);
extern kern_return_t IOConnectCallScalarMethod(unsigned int, unsigned int, const uint64_t *, unsigned int, uint64_t *,
					       unsigned int *);
extern kern_return_t IOConnectCallStructMethod(unsigned int, unsigned int, const void *, size_t, void *, size_t *);
extern void *IORegistryEntryCreateCFProperty(unsigned int, void *, void *, unsigned int);
extern void *IORegistryEntrySearchCFProperty(unsigned int, const char *, void *, void *, unsigned int);


static const char *esa(uint64_t v, char *buf)
{
	const char *h = "0123456789abcdef";
	char *p = buf + 18;
	*p = 0;
	do { *--p = h[v & 15]; v >>= 4; } while (v && p > buf + 2);
	*--p = 'x'; *--p = '0';
	return p;
}

static void nota(const char *cosa, uint64_t a, uint64_t b, kern_return_t kr)
{
	if (!ascolto || righe_ascolto > 200)
		return;
	righe_ascolto++;
	char b1[20], b2[20], b3[20], riga[96];
	const char *pa = esa(a, b1), *pb = esa(b, b2), *pk = esa((uint64_t)(unsigned int)kr, b3);
	size_t n = 0;
	const char *parti[] = {" ", pa, " ", pb, " -> ", pk};
	for (int i = 0; i < 6; i++)
		for (const char *t = parti[i]; *t && n < sizeof riga - 1; t++) riga[n++] = *t;
	riga[n] = 0;
	scrivi("  IOKit ", cosa, riga);
}

/* i primi byte di un blocco, in esadecimale */
static void byte_esa(const char *cosa, const void *p, size_t n)
{
	if (!ascolto || righe_ascolto > 200 || !p || !n)
		return;
	righe_ascolto++;
	char riga[3 * 64 + 24], b1[12];
	const char *h = "0123456789abcdef";
	size_t m = n < 64 ? n : 64, k = 0;
	for (size_t i = 0; i < m; i++) {
		unsigned char c = ((const unsigned char *)p)[i];
		riga[k++] = h[c >> 4];
		riga[k++] = h[c & 15];
		if (i % 4 == 3)
			riga[k++] = ' ';
	}
	riga[k] = 0;
	scrivi(cosa, numero((int)n, b1), riga[0] ? " byte: " : "");
	scrivi("      ", riga, "");
}

static kern_return_t my_IOServiceOpen(unsigned int s, unsigned int t, unsigned int tipo, unsigned int *c)
{
	kern_return_t kr = IOServiceOpen(s, t, tipo, c);
	nota("IOServiceOpen tipo", tipo, c ? *c : 0, kr);
	return kr;
}
static kern_return_t my_IOConnectCallMethod(unsigned int c, unsigned int sel, const uint64_t *in, unsigned int nin,
					    const void *ins, size_t nins, uint64_t *out, unsigned int *nout, void *outs,
					    size_t *nouts)
{
	kern_return_t kr = IOConnectCallMethod(c, sel, in, nin, ins, nins, out, nout, outs, nouts);
	nota("CallMethod selettore", sel, nins, kr);
	byte_esa("    entrata scalari ", in, nin * 8);
	byte_esa("    entrata struttura ", ins, nins);
	byte_esa("    uscita scalari ", out, nout ? *nout * 8 : 0);
	byte_esa("    uscita struttura ", outs, nouts ? *nouts : 0);
	return kr;
}
static kern_return_t my_IOConnectCallScalarMethod(unsigned int c, unsigned int sel, const uint64_t *in, unsigned int nin,
						  uint64_t *out, unsigned int *nout)
{
	kern_return_t kr = IOConnectCallScalarMethod(c, sel, in, nin, out, nout);
	nota("CallScalarMethod selettore", sel, nin, kr);
	byte_esa("    entrata scalari ", in, nin * 8);
	byte_esa("    uscita scalari ", out, nout ? *nout * 8 : 0);
	return kr;
}
static kern_return_t my_IOConnectCallStructMethod(unsigned int c, unsigned int sel, const void *ins, size_t nins, void *outs,
						  size_t *nouts)
{
	kern_return_t kr = IOConnectCallStructMethod(c, sel, ins, nins, outs, nouts);
	nota("CallStructMethod selettore", sel, nins, kr);
	byte_esa("    entrata struttura ", ins, nins);
	byte_esa("    uscita struttura ", outs, nouts ? *nouts : 0);
	return kr;
}
static const char *testo_cf(void *cf, char *buf, int n);
static void *my_IORegistryEntryCreateCFProperty(unsigned int e, void *k, void *a, unsigned int o)
{
	void *v = IORegistryEntryCreateCFProperty(e, k, a, o);
	if (ascolto && righe_ascolto <= 200) {
		char buf[128];
		righe_ascolto++;
		scrivi("  IOKit proprietà ", testo_cf(k, buf, sizeof buf), v ? " trovata" : " NON trovata");
	}
	return v;
}
static void *my_IORegistryEntrySearchCFProperty(unsigned int e, const char *piano, void *k, void *a, unsigned int o)
{
	void *v = IORegistryEntrySearchCFProperty(e, piano, k, a, o);
	if (ascolto && righe_ascolto <= 200) {
		char buf[128];
		righe_ascolto++;
		scrivi("  IOKit cerca proprietà ", testo_cf(k, buf, sizeof buf), v ? " trovata" : " NON trovata");
	}
	return v;
}

/* caricamenti di librerie, funzioni cercate e file aperti: solo i fallimenti */
static void *my_dlopen(const char *path, int modo)
{
	void *h = dlopen(path, modo);
	if (ascolto && righe_ascolto <= 200) {
		righe_ascolto++;
		if (h)
			scrivi("  dlopen ", path ? path : "(processo)", " riuscito");
		else {
			const char *e = dlerror();
			scrivi("  dlopen NON riuscito: ", path ? path : "?", e ? e : "");
		}
	}
	return h;
}
static int compilando;
static void *my_dlsym(void *h, const char *nome)
{
	void *r = dlsym(h, nome);
	if (ascolto && (!r || compilando) && righe_ascolto <= 200) {
		righe_ascolto++;
		scrivi(r ? "  dlsym trovata: " : "  dlsym NON trovata: ", nome ? nome : "?", "");
	}
	return r;
}
extern int open(const char *, int, ...);
static int my_open(const char *path, int flag, int modo)
{
	int fd = open(path, flag, modo);
	if (ascolto && fd < 0 && righe_ascolto <= 200) {
		righe_ascolto++;
		scrivi("  open NON riuscito: ", path ? path : "?", "");
	}
	return fd;
}
extern unsigned int _dyld_image_count(void);
extern const char *_dyld_get_image_name(unsigned int);
static void librerie_intel(void)
{
	for (unsigned int i = 0; i < _dyld_image_count(); i++) {
		const char *n = _dyld_get_image_name(i);
		if (n && (strstr(n, "Intel") || strstr(n, "igdmd") || strstr(n, "igc") || strstr(n, "MTLCompiler") ||
			  strstr(n, "GPUCompiler") || strstr(n, "LLVM") || strstr(n, "IGC")))
			scrivi("  caricata: ", n, "");
	}
}

/* i messaggi di sistema (os_log): si scrive il testo del formato, senza i valori */
extern void _os_log_impl(void *, void *, unsigned char, const char *, unsigned char *, unsigned int);
extern void _os_log_error_impl(void *, void *, unsigned char, const char *, unsigned char *, unsigned int);
extern void _os_log_fault_impl(void *, void *, unsigned char, const char *, unsigned char *, unsigned int);
static void nota_log(const char *tipo, const char *fmt)
{
	if (ascolto && righe_ascolto <= 200 && fmt) {
		righe_ascolto++;
		scrivi("  os_log ", tipo, fmt);
	}
}
static void my_os_log_impl(void *d, void *l, unsigned char t, const char *f, unsigned char *b, unsigned int n)
{
	nota_log(t >= 0x10 ? "(errore) " : "", f);
	_os_log_impl(d, l, t, f, b, n);
}
static void my_os_log_error_impl(void *d, void *l, unsigned char t, const char *f, unsigned char *b, unsigned int n)
{
	nota_log("(errore) ", f);
	_os_log_error_impl(d, l, t, f, b, n);
}
static void my_os_log_fault_impl(void *d, void *l, unsigned char t, const char *f, unsigned char *b, unsigned int n)
{
	nota_log("(guasto) ", f);
	_os_log_fault_impl(d, l, t, f, b, n);
}

/* letture di sistema: sysctl e variabili d'ambiente */
extern int sysctlbyname(const char *, void *, size_t *, void *, size_t);
extern int sysctl(int *, unsigned int, void *, size_t *, void *, size_t);
extern char *getenv(const char *);
static int my_sysctlbyname(const char *nome, void *old, size_t *oldn, void *nuovo, size_t nn)
{
	int r = sysctlbyname(nome, old, oldn, nuovo, nn);
	if (ascolto && righe_ascolto <= 200) {
		righe_ascolto++;
		scrivi("  sysctlbyname ", nome ? nome : "?", r == 0 ? " ok" : " NON riuscito");
		if (r == 0 && old && oldn)
			byte_esa("    valore ", old, *oldn);
	}
	return r;
}
static int my_sysctl(int *mib, unsigned int n, void *old, size_t *oldn, void *nuovo, size_t nn)
{
	int r = sysctl(mib, n, old, oldn, nuovo, nn);
	if (ascolto && righe_ascolto <= 200) {
		char b1[12], b2[12];
		righe_ascolto++;
		scrivi("  sysctl ", numero(n > 0 ? mib[0] : -1, b1), numero(n > 1 ? mib[1] : -1, b2));
		if (r == 0 && old && oldn)
			byte_esa("    valore ", old, *oldn);
	}
	return r;
}
static char *my_getenv(const char *nome)
{
	char *v = getenv(nome);
	if (ascolto && righe_ascolto <= 200) {
		righe_ascolto++;
		scrivi("  getenv ", nome ? nome : "?", v ? " impostata" : " non impostata");
	}
	return v;
}

/* fiducia nei pacchetti grafici, pacchetti per identificativo, preferenze, letture del registro in blocco */
typedef unsigned __int128 u128;
extern u128 gpu_bundle_find_trusted(uint64_t, uint64_t, uint64_t, uint64_t, uint64_t, uint64_t);
extern u128 gpu_bundle_is_path_trusted(uint64_t, uint64_t, uint64_t, uint64_t, uint64_t, uint64_t);
static const char *forse_testo(uint64_t a)
{
	/* un indirizzo che sembra un testo del processo (heap o immagini da 4 GB in su) */
	if (a < 0x100000000ULL || (a >> 47))
		return "(non è un testo)";
	const char *t = (const char *)a;
	for (int i = 0; i < 200; i++) {
		if (!t[i])
			return i ? t : "(vuoto)";
		if ((unsigned char)t[i] < 0x20 || (unsigned char)t[i] > 0x7e)
			return "(non è un testo)";
	}
	return "(troppo lungo)";
}
static u128 my_gpu_bundle_find_trusted(uint64_t a, uint64_t b, uint64_t c, uint64_t d, uint64_t e, uint64_t f)
{
	u128 r = gpu_bundle_find_trusted(a, b, c, d, e, f);
	if (ascolto && righe_ascolto <= 200) {
		char b1[20], b2[20];
		righe_ascolto++;
		scrivi("  gpu_bundle_find_trusted ", forse_testo(a), "");
		scrivi("    secondo argomento ", forse_testo(b), "");
		scrivi("    risultato ", esa((uint64_t)r, b1), esa((uint64_t)(r >> 64), b2));
	}
	return r;
}
static u128 my_gpu_bundle_is_path_trusted(uint64_t a, uint64_t b, uint64_t c, uint64_t d, uint64_t e, uint64_t f)
{
	u128 r = gpu_bundle_is_path_trusted(a, b, c, d, e, f);
	if (ascolto && righe_ascolto <= 200) {
		char b1[20];
		righe_ascolto++;
		scrivi("  gpu_bundle_is_path_trusted ", forse_testo(a), "");
		scrivi("    risultato ", esa((uint64_t)r, b1), "");
	}
	return r;
}
extern kern_return_t IORegistryEntryCreateCFProperties(unsigned int, void **, void *, unsigned int);
extern unsigned int IORegistryEntryFromPath(unsigned int, const char *);
extern kern_return_t IOServiceGetMatchingServices(unsigned int, void *, unsigned int *);
extern void *CFBundleGetBundleWithIdentifier(void *);
extern void *CFPreferencesCopyAppValue(void *, void *);
static kern_return_t my_IORegistryEntryCreateCFProperties(unsigned int e, void **d, void *a, unsigned int o)
{
	kern_return_t kr = IORegistryEntryCreateCFProperties(e, d, a, o);
	if (ascolto && righe_ascolto <= 200) {
		typedef long (*fcount)(void *);
		fcount CFDictionaryGetCount = (fcount)dlsym(RTLD_DEFAULT, "CFDictionaryGetCount");
		char b1[12];
		righe_ascolto++;
		scrivi("  IORegistryEntryCreateCFProperties: chiavi ",
		       numero(kr == 0 && d && *d && CFDictionaryGetCount ? (int)CFDictionaryGetCount(*d) : -1, b1), "");
	}
	return kr;
}
static unsigned int my_IORegistryEntryFromPath(unsigned int m, const char *path)
{
	unsigned int r = IORegistryEntryFromPath(m, path);
	if (ascolto && righe_ascolto <= 200) {
		righe_ascolto++;
		scrivi("  IORegistryEntryFromPath ", path ? path : "?", r ? " trovato" : " NON trovato");
	}
	return r;
}
static kern_return_t my_IOServiceGetMatchingServices(unsigned int m, void *dict, unsigned int *it)
{
	kern_return_t kr = IOServiceGetMatchingServices(m, dict, it);
	if (ascolto && righe_ascolto <= 200) {
		char b1[20];
		righe_ascolto++;
		scrivi("  IOServiceGetMatchingServices -> ", esa((uint64_t)(unsigned int)kr, b1), "");
	}
	return kr;
}
static void *my_CFBundleGetBundleWithIdentifier(void *id_)
{
	void *r = CFBundleGetBundleWithIdentifier(id_);
	if (ascolto && righe_ascolto <= 200) {
		char buf[160];
		righe_ascolto++;
		scrivi("  CFBundleGetBundleWithIdentifier ", testo_cf(id_, buf, sizeof buf), r ? " trovato" : " NON trovato");
	}
	return r;
}
static void *my_CFPreferencesCopyAppValue(void *k, void *app)
{
	void *r = CFPreferencesCopyAppValue(k, app);
	if (ascolto && righe_ascolto <= 200) {
		char b1[160], b2[160];
		righe_ascolto++;
		scrivi("  CFPreferencesCopyAppValue ", testo_cf(k, b1, sizeof b1), r ? " impostata" : " non impostata");
		scrivi("    dominio ", testo_cf(app, b2, sizeof b2), "");
	}
	return r;
}

/* interruzioni con un motivo scritto (dyld, libobjc, Metal li usano) */
extern void abort_with_reason(uint32_t, uint64_t, const char *, uint64_t);
extern void abort_with_payload(uint32_t, uint64_t, void *, uint32_t, const char *, uint64_t);
static void my_abort_with_reason(uint32_t ns, uint64_t code, const char *motivo, uint64_t fl)
{
	char b1[20];
	scrivi("abort_with_reason ", esa(code, b1), motivo ? motivo : "");
	abort_with_reason(ns, code, motivo, fl);
}
static void my_abort_with_payload(uint32_t ns, uint64_t code, void *pl, uint32_t n, const char *motivo, uint64_t fl)
{
	char b1[20];
	scrivi("abort_with_payload ", esa(code, b1), motivo ? motivo : "");
	abort_with_payload(ns, code, pl, n, motivo, fl);
}

/* «Build interna»: con HML_METAL_INTERNO=1, per i sottosistemi di Metal e dei compilatori GPU si risponde sì, così
   Metal (con MTL_MONOLITHIC_COMPILER=1) compila gli shader nel processo invece che in MTLCompilerService */
extern int os_variant_has_internal_content(const char *);
extern int os_variant_has_internal_diagnostics(const char *);
extern int os_variant_allows_internal_security_policies(const char *);
static int variante_righe;
static int e_metal(const char *sub)
{
	return sub && (strstr(sub, "Metal") || strstr(sub, "metal") || strstr(sub, "GPU") || strstr(sub, "MTL") ||
		       strstr(sub, "Compiler"));
}
static int variante(const char *quale, const char *sub, int r)
{
	const char *e = getenv("HML_METAL_INTERNO");
	int forza = e && e[0] == '1' && e_metal(sub);
	if (variante_righe < 40) {
		variante_righe++;
		scrivi(quale, sub ? sub : "(nessuno)", forza ? " -> sì (forzato)" : (r ? " -> sì" : " -> no"));
	}
	return forza ? 1 : r;
}
static int my_os_variant_has_internal_content(const char *sub)
{
	return variante("os_variant_has_internal_content ", sub, os_variant_has_internal_content(sub));
}
static int my_os_variant_has_internal_diagnostics(const char *sub)
{
	return variante("os_variant_has_internal_diagnostics ", sub, os_variant_has_internal_diagnostics(sub));
}
static int my_os_variant_allows_internal_security_policies(const char *sub)
{
	return variante("os_variant_allows_internal_security_policies ", sub, os_variant_allows_internal_security_policies(sub));
}

#define INTERPONI(nuova, vecchia) \
	__attribute__((used)) static const struct { const void *n, *v; } interponi_##vecchia \
		__attribute__((section("__DATA,__interpose"))) = {(const void *)&nuova, (const void *)&vecchia};
INTERPONI(my_IOServiceOpen, IOServiceOpen)
INTERPONI(my_IOConnectCallMethod, IOConnectCallMethod)
INTERPONI(my_IOConnectCallScalarMethod, IOConnectCallScalarMethod)
INTERPONI(my_IOConnectCallStructMethod, IOConnectCallStructMethod)
INTERPONI(my_IORegistryEntryCreateCFProperty, IORegistryEntryCreateCFProperty)
INTERPONI(my_IORegistryEntrySearchCFProperty, IORegistryEntrySearchCFProperty)
INTERPONI(my_dlopen, dlopen)
INTERPONI(my_dlsym, dlsym)
INTERPONI(my_open, open)
INTERPONI(my_os_log_impl, _os_log_impl)
INTERPONI(my_os_log_error_impl, _os_log_error_impl)
INTERPONI(my_os_log_fault_impl, _os_log_fault_impl)
INTERPONI(my_sysctlbyname, sysctlbyname)
INTERPONI(my_sysctl, sysctl)
INTERPONI(my_getenv, getenv)
INTERPONI(my_gpu_bundle_find_trusted, gpu_bundle_find_trusted)
INTERPONI(my_gpu_bundle_is_path_trusted, gpu_bundle_is_path_trusted)
INTERPONI(my_IORegistryEntryCreateCFProperties, IORegistryEntryCreateCFProperties)
INTERPONI(my_IORegistryEntryFromPath, IORegistryEntryFromPath)
INTERPONI(my_IOServiceGetMatchingServices, IOServiceGetMatchingServices)
INTERPONI(my_CFBundleGetBundleWithIdentifier, CFBundleGetBundleWithIdentifier)
INTERPONI(my_CFPreferencesCopyAppValue, CFPreferencesCopyAppValue)
INTERPONI(my_abort_with_reason, abort_with_reason)
INTERPONI(my_abort_with_payload, abort_with_payload)
INTERPONI(my_os_variant_has_internal_content, os_variant_has_internal_content)
INTERPONI(my_os_variant_has_internal_diagnostics, os_variant_has_internal_diagnostics)
INTERPONI(my_os_variant_allows_internal_security_policies, os_variant_allows_internal_security_policies)

/* ---- Risultato di ogni livello di initWithAcceleratorPort: (driver Intel e classi di Metal sopra) ------------- */
extern Class class_getSuperclass(Class);
extern const char *class_getName(Class);
extern IMP method_getImplementation(void *);
extern IMP method_setImplementation(void *, IMP);
typedef id (*init_porta)(id, SEL, unsigned int);
static init_porta livelli_orig[4];
static const char *livelli_nome[4];
#define LIVELLO(i) \
	static id livello##i(id self, SEL s, unsigned int porta) \
	{ \
		id r = livelli_orig[i](self, s, porta); \
		scrivi("  initWithAcceleratorPort: di ", livelli_nome[i], r ? " -> oggetto" : " -> nil"); \
		return r; \
	}
LIVELLO(0)
LIVELLO(1)
LIVELLO(2)
LIVELLO(3)
static init_porta livelli_nuovi[4] = {livello0, livello1, livello2, livello3};

static void avvolgi_livelli(Class c)
{
	SEL init = sel_registerName("initWithAcceleratorPort:");
	IMP prima = 0;
	int n = 0;
	for (Class k = c; k && n < 4; k = class_getSuperclass(k)) {
		void *m = class_getInstanceMethod(k, init);
		if (!m)
			break;
		IMP imp = method_getImplementation(m);
		if (imp == prima)
			continue; /* ereditato, non suo */
		/* solo se il metodo è proprio della classe (non quello della madre) */
		Class madre = class_getSuperclass(k);
		void *mm = madre ? class_getInstanceMethod(madre, init) : 0;
		if (mm && method_getImplementation(mm) == imp)
			continue;
		livelli_nome[n] = class_getName(k);
		livelli_orig[n] = (init_porta)imp;
		method_setImplementation(m, (IMP)livelli_nuovi[n]);
		scrivi("  avvolto initWithAcceleratorPort: di ", class_getName(k), "");
		prima = imp;
		n++;
	}
	char b1[12];
	Class k = c;
	for (int i = 0; k && i < 6; i++, k = class_getSuperclass(k))
		scrivi("  catena delle classi: ", numero(i, b1), class_getName(k));
}

/* ---- Messaggi Objective-C mandati durante la creazione (instrumentObjcMessageSends di libobjc) --------------- */
extern int getpid(void);
extern long read(int, void *, size_t);
extern int close(int);
extern int unlink(const char *);
static void messaggi(int acceso)
{
	typedef void (*finst)(int);
	finst instr = (finst)dlsym(RTLD_DEFAULT, "instrumentObjcMessageSends");
	if (instr)
		instr(acceso);
	else if (acceso)
		scrivi("instrumentObjcMessageSends non disponibile", "", "");
}
static void copia_messaggi(void)
{
	char nome[64], b1[12];
	const char *base = "/tmp/msgSends-";
	size_t n = 0;
	for (const char *t = base; *t; t++) nome[n++] = *t;
	for (const char *t = numero(getpid(), b1); *t; t++) nome[n++] = *t;
	nome[n] = 0;
	int fd = open(nome, 0);
	if (fd < 0) {
		scrivi("nessun file dei messaggi: ", nome, "");
		return;
	}
	static char buf[1 << 18];
	long letti = 0, r;
	while (letti < (long)sizeof buf - 1 && (r = read(fd, buf + letti, sizeof buf - 1 - letti)) > 0)
		letti += r;
	close(fd);
	unlink(nome);
	buf[letti] = 0;
	/* una riga per messaggio: «+ Classe Classe selettore» o «- Classe ClasseDelMetodo selettore» */
	int righe = 0;
	char *riga = buf;
	for (char *q = buf; *q && righe < 400; q++) {
		if (*q != '\n')
			continue;
		*q = 0;
		if (strstr(riga, "MTLIG") || strstr(riga, "MTLIOAccel") || strstr(riga, "_MTLDevice") || strstr(riga, "IGAccel")) {
			scrivi("  msg", riga, "");
			righe++;
		}
		riga = q + 1;
	}
	scrivi("messaggi Objective-C copiati: ", numero(righe, b1), "");
}

/* ---- Compilazione di prova sul dispositivo Metal: dove si ferma, con l'errore di Metal ------------------------ */
static const char *testo_ns(id o)
{
	if (!o)
		return "(nessuno)";
	id d = ((msg0)objc_msgSend)(o, sel_registerName("description"));
	const char *t = d ? ((msgstr)objc_msgSend)(d, sel_registerName("UTF8String")) : 0;
	return t ? t : "(senza descrizione)";
}
static id ns(const char *t)
{
	return ((id (*)(id, SEL, const char *))objc_msgSend)((id)objc_getClass("NSString"), sel_registerName("stringWithUTF8String:"), t);
}
static void prova_compilazione(id dev)
{
	id nome = ((msg0)objc_msgSend)(dev, sel_registerName("name"));
	scrivi("dispositivo Metal: ", nome ? ((msgstr)objc_msgSend)(nome, sel_registerName("UTF8String")) : "?", "");
	const char *sorgente =
		"#include <metal_stdlib>\nusing namespace metal;\n"
		"kernel void doppio(device float *a [[buffer(0)]], uint i [[thread_position_in_grid]]) { a[i] = a[i] * 2.0f; }\n"
		"struct V { float4 p [[position]]; };\n"
		"vertex V vertice(uint v [[vertex_id]]) { V o; o.p = float4(float(v & 1), float(v >> 1), 0, 1); return o; }\n"
		"fragment float4 frammento() { return float4(1, 0, 0, 1); }\n";
	righe_ascolto = 0;
	ascolto = 1;
	compilando = 1;
	id err = 0;
	id lib = ((id (*)(id, SEL, id, id, id *))objc_msgSend)(dev, sel_registerName("newLibraryWithSource:options:error:"),
							     ns(sorgente), 0, &err);
	if (!lib) {
		ascolto = compilando = 0;
		scrivi("compilazione del sorgente NON riuscita: ", testo_ns(err), "");
		return;
	}
	scrivi("compilazione del sorgente (frontend): riuscita", "", "");
	id fk = ((id (*)(id, SEL, id))objc_msgSend)(lib, sel_registerName("newFunctionWithName:"), ns("doppio"));
	err = 0;
	id pc = fk ? ((id (*)(id, SEL, id, id *))objc_msgSend)(dev, sel_registerName("newComputePipelineStateWithFunction:error:"), fk, &err) : 0;
	ascolto = 0;
	compilando = 0;
	librerie_intel();
	scrivi("pipeline di calcolo (backend Intel): ", pc ? "riuscita" : "NON riuscita: ", pc ? "" : testo_ns(err));
	id fv = ((id (*)(id, SEL, id))objc_msgSend)(lib, sel_registerName("newFunctionWithName:"), ns("vertice"));
	id ff = ((id (*)(id, SEL, id))objc_msgSend)(lib, sel_registerName("newFunctionWithName:"), ns("frammento"));
	id desc = ((msg0)objc_msgSend)(((msg0)objc_msgSend)((id)objc_getClass("MTLRenderPipelineDescriptor"), sel_registerName("alloc")), sel_registerName("init"));
	if (!desc || !fv || !ff) {
		scrivi("pipeline di disegno: descrittore o funzioni mancanti", "", "");
		return;
	}
	((void (*)(id, SEL, id))objc_msgSend)(desc, sel_registerName("setVertexFunction:"), fv);
	((void (*)(id, SEL, id))objc_msgSend)(desc, sel_registerName("setFragmentFunction:"), ff);
	id att = ((id (*)(id, SEL, unsigned long))objc_msgSend)(((msg0)objc_msgSend)(desc, sel_registerName("colorAttachments")),
								sel_registerName("objectAtIndexedSubscript:"), 0);
	((void (*)(id, SEL, unsigned long))objc_msgSend)(att, sel_registerName("setPixelFormat:"), 80 /* BGRA8Unorm */);
	err = 0;
	id pr = ((id (*)(id, SEL, id, id *))objc_msgSend)(dev, sel_registerName("newRenderPipelineStateWithDescriptor:error:"), desc, &err);
	scrivi("pipeline di disegno (backend Intel): ", pr ? "riuscita" : "NON riuscita: ", pr ? "" : testo_ns(err));
}

/* Sul thread principale di WindowServer: Metal e SkyLight lo pretendono. */
static void diagnosi_principale(void *x)
{
	(void)x;
	char b1[12];
	typedef id (*fdev)(void);
	fdev MTLCopyAllDevices = (fdev)dlsym(RTLD_DEFAULT, "MTLCopyAllDevices");
	if (MTLCopyAllDevices) {
		id tutti = MTLCopyAllDevices();
		unsigned long n = tutti ? ((msgul)objc_msgSend)(tutti, sel_registerName("count")) : 0;
		scrivi("dispositivi Metal (MTLCopyAllDevices): ", numero((int)n, b1), "");
		if (n)
			prova_compilazione(((id (*)(id, SEL, unsigned long))objc_msgSend)(tutti, sel_registerName("objectAtIndex:"), 0));
	} else
		scrivi("Metal non caricato in questo processo", "", "");
	/* il dispositivo creato a mano, come fa Metal: classe del driver + initWithAcceleratorPort: */
	unsigned int porta = porta_acceleratore();
	unsigned int nc = 0;
	const char **classi = objc_copyClassNamesForImage(DRIVER, &nc);
	SEL init = sel_registerName("initWithAcceleratorPort:");
	for (unsigned int i = 0; classi && i < nc; i++) {
		Class c = objc_getClass(classi[i]);
		if (!c || !class_getInstanceMethod(c, init))
			continue;
		scrivi("classe con initWithAcceleratorPort: ", classi[i], porta ? " (porta dell'acceleratore trovata)" : " (porta NON trovata)");
		if (!porta)
			continue;
		static int avvolto;
		if (!avvolto && classi[i][0] == 'M') { avvolgi_livelli(c); avvolto = 1; }
		id o = ((msg0)objc_msgSend)((id)c, sel_registerName("alloc"));
		righe_ascolto = 0;
		ascolto = 1;
		messaggi(1);
		id d = o ? ((id (*)(id, SEL, unsigned int))objc_msgSend)(o, init, porta) : 0;
		messaggi(0);
		ascolto = 0;
		copia_messaggi();
		librerie_intel();
		if (!d) {
			scrivi("  initWithAcceleratorPort: ha restituito nil", "", "");
			continue;
		}
		id nome = class_getInstanceMethod(c, sel_registerName("name")) ? ((msg0)objc_msgSend)(d, sel_registerName("name")) : 0;
		const char *t = nome ? ((msgstr)objc_msgSend)(nome, sel_registerName("UTF8String")) : 0;
		scrivi("  dispositivo creato a mano: ", t ? t : "(senza nome)", "");
	}
	scrivi("fine della diagnosi", "", "");
}

static void *diagnosi(void *x)
{
	(void)x;
	char b1[12], buf[256];
	sleep(8);
	/* 1. il driver Metal Intel si carica? */
	void *h = dlopen(DRIVER, 2 /* RTLD_NOW */);
	if (h)
		scrivi("dlopen del driver Metal Intel: riuscito", "", "");
	else {
		const char *e = dlerror();
		scrivi("dlopen del driver Metal Intel NON riuscito: ", e ? e : "?", "");
	}
	/* 2. le classi Objective-C del driver */
	unsigned int nc = 0;
	const char **classi = objc_copyClassNamesForImage(DRIVER, &nc);
	scrivi("classi Objective-C del driver: ", numero((int)nc, b1), "");
	for (unsigned int i = 0; classi && i < nc; i++)
		scrivi("  classe ", classi[i], "");
	/* 3. il plugin Metal che annuncia l'acceleratore */
	typedef void *(*fprop)(unsigned int, void *, void *, unsigned int);
	typedef void *(*fstr)(void *, const char *, unsigned int);
	fprop IORegistryEntryCreateCFProperty = (fprop)dlsym(RTLD_DEFAULT, "IORegistryEntryCreateCFProperty");
	fstr CFStringCreateWithCString = (fstr)dlsym(RTLD_DEFAULT, "CFStringCreateWithCString");
	unsigned int svc = porta_acceleratore();
	scrivi("servizio IOAccelerator: ", svc ? "trovato" : "NON trovato", "");
	if (svc && IORegistryEntryCreateCFProperty && CFStringCreateWithCString) {
		const char *chiavi[] = {"MetalPluginName", "MetalPluginClassName", "IOGLBundleName", "IOClass"};
		for (int i = 0; i < 4; i++) {
			void *k = CFStringCreateWithCString(0, chiavi[i], 0x08000100);
			void *v = IORegistryEntryCreateCFProperty(svc, k, 0, 0);
			scrivi(chiavi[i], " = ", testo_cf(v, buf, sizeof buf));
		}
	}
	/* 4. il resto sul thread principale */
	typedef void (*fasync)(void *, void *, void (*)(void *));
	fasync dispatch_async_f = (fasync)dlsym(RTLD_DEFAULT, "dispatch_async_f");
	void *coda = dlsym(RTLD_DEFAULT, "_dispatch_main_q");
	if (dispatch_async_f && coda)
		dispatch_async_f(coda, 0, diagnosi_principale);
	else
		scrivi("coda principale non trovata: diagnosi di Metal saltata", "", "");
	return 0;
}

/* Nel compilatore degli shader: tutto quello che carica e, se cade, segnale e pila */
extern void *signal(int, void (*)(int));
extern int backtrace(void **, int);
extern void backtrace_symbols_fd(void *const *, int, int);
extern int raise(int);
static void caduta(int sig)
{
	char b1[12];
	void *pila[64];
	scrivi("SEGNALE ", numero(sig, b1), " nel processo: pila qui sotto");
	int n = backtrace(pila, 64);
	if (fd_console >= 0)
		backtrace_symbols_fd(pila, n, fd_console);
	signal(sig, 0);
	raise(sig);
}
static int nome_uguale(const char *a, const char *b)
{
	while (*a && *a == *b) a++, b++;
	return *a == *b;
}

__attribute__((constructor)) static void avvio(void)
{
	char t[16];
	const char *nome = getprogname();
	if (nome && nome_uguale(nome, "MTLCompilerService")) {
		scrivi("adattatore caricato nel compilatore degli shader", "", "");
		int segnali[] = {4, 5, 6, 8, 10, 11, 12};
		for (int i = 0; i < 7; i++)
			signal(segnali[i], caduta);
		righe_ascolto = 0;
		ascolto = 1; /* qui si registra tutto, dall'inizio */
		_dyld_register_func_for_add_image(prova);
		return;
	}
	if (!nome || !nome_uguale(nome, "WindowServer")) {
		_dyld_register_func_for_add_image(prova);
		return;
	}
	pthread_create(t, 0, diagnosi, 0);
	/* Chiamata subito per ogni libreria già caricata, poi per ogni nuova. */
	_dyld_register_func_for_add_image(prova);
}
