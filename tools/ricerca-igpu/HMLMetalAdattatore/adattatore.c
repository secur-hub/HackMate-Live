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
typedef __UINTPTR_TYPE__ uintptr_t_;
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
static int traccia;
static unsigned riaperture;
extern int *__error(void);
extern int close(int);
extern char *getenv(const char *);
extern int open(const char *, int, ...);
/* HML_METAL_REGISTRO=FILE (la live: sul PC vero la console non la legge nessuno): le stesse righe in coda a quel file, al
   massimo 4 MB per ogni avvio di WindowServer; se il file non si apre si torna alla console. */
#define REGISTRO_MASSIMO (4u << 20)
static int su_file;
static unsigned scritti;
static int apri_registro(void)
{
	const char *f = getenv("HML_METAL_REGISTRO");
	int fd = f && f[0] == '/' ? open(f, 1 | 8 | 0x200 | 0x20000, 0644) : -1; /* O_WRONLY | O_APPEND | O_CREAT | O_NOCTTY */
	su_file = fd >= 0;
	return fd;
}
static void scrivi(const char *a, const char *b, const char *c)
{
	if (su_file && scritti > REGISTRO_MASSIMO) return;
	if (fd_console < 0) fd_console = apri_registro();
	if (fd_console < 0) {
		/* con la traccia anche O_NONBLOCK: meglio perdere una riga che fermare WindowServer su una console piena */
		fd_console = open("/dev/console", 1 | 0x20000 | (traccia ? 4 : 0)); /* O_WRONLY | O_NOCTTY */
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
	if (su_file) {
		scritti += (unsigned)n;
		write(fd_console, riga, n);
		return;
	}
	/* la console si può revocare (al cambio di sessione, dopo 2-3 minuti): da lì in poi le scritture falliscono e
	   le righe non arrivano più al registro seriale. Si riapre (come fa m27aot); EAGAIN (console piena) no */
	if (write(fd_console, riga, n) < 0 && fd_console > 2 && *__error() != 35) {
		int nuovo = open("/dev/console", 1 | 0x20000 | (traccia ? 4 : 0));
		if (nuovo > 2) {
			int vecchio = fd_console;
			fd_console = nuovo;
			close(vecchio);
			if (write(fd_console, riga, n) >= 0 && riaperture++ < 3)
				write(fd_console, "HMLMetal: console riaperta\n", 28);
		}
	}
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
/* il nome del programma comincia con... (MTLCompilerService, anche «MTLCompilerService.originale» del lanciatore) */
static int inizia_con(const char *a, const char *pre)
{
	while (*pre && *a == *pre) a++, pre++;
	return !*pre;
}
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
/* per la traccia: quante creazioni riuscite, fallite e ancora in corso (una chiamata ferma) per ogni metodo */
static const char *trap_breve[MAXT];
static unsigned trap_ok[MAXT], trap_ko[MAXT], trap_corso[MAXT];
static int trap_indice(SEL s)
{
	for (int i = 0; i < trap_n; i++)
		if (trap_sel[i] == s)
			return i;
	return -1;
}
static void trap_entra(SEL s)
{
	int i = trap_indice(s);
	if (i >= 0) __atomic_fetch_add(&trap_corso[i], 1, __ATOMIC_RELAXED);
}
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
	int i = trap_indice(s);
	if (i >= 0) {
		__atomic_fetch_sub(&trap_corso[i], 1, __ATOMIC_RELAXED);
		__atomic_fetch_add(r ? &trap_ok[i] : &trap_ko[i], 1, __ATOMIC_RELAXED);
	}
	if (r || trap_righe > 40)
		return;
	trap_righe++;
	scrivi("FALLITO ", sel_getName(s), err && *err ? testo_ns(*err) : " (senza errore)");
}
static id t1(id self, SEL s, id a, id *err)
{
	trap_entra(s);
	id r = ((id (*)(id, SEL, id, id *))originale(s))(self, s, a, err);
	riporta(s, r, err);
	return r;
}
static id t3(id self, SEL s, id a, uint64_t b, id c, id *err)
{
	trap_entra(s);
	id r = ((id (*)(id, SEL, id, uint64_t, id, id *))originale(s))(self, s, a, b, c, err);
	riporta(s, r, err);
	return r;
}
/* versioni asincrone (con il blocco di completamento): si contano solo le chiamate */
static void ta2(id self, SEL s, id a, id blocco)
{
	int i = trap_indice(s);
	if (i >= 0) __atomic_fetch_add(&trap_ok[i], 1, __ATOMIC_RELAXED);
	((void (*)(id, SEL, id, id))originale(s))(self, s, a, blocco);
}
static void ta3(id self, SEL s, id a, uint64_t b, id blocco)
{
	int i = trap_indice(s);
	if (i >= 0) __atomic_fetch_add(&trap_ok[i], 1, __ATOMIC_RELAXED);
	((void (*)(id, SEL, id, uint64_t, id))originale(s))(self, s, a, b, blocco);
}
static void trappola(Class c, const char *nome, IMP nuova, const char *breve)
{
	SEL s = sel_registerName(nome);
	void *m = class_getInstanceMethod(c, s);
	if (!m || trap_n >= MAXT || originale(s))
		return;
	trap_sel[trap_n] = s;
	trap_breve[trap_n] = breve;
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
	trappola(c, "newRenderPipelineStateWithDescriptor:error:", (IMP)t1, "disegno");
	trappola(c, "newComputePipelineStateWithFunction:error:", (IMP)t1, "calcolo");
	trappola(c, "newLibraryWithData:error:", (IMP)t1, "lib-dati");
	trappola(c, "newLibraryWithURL:error:", (IMP)t1, "lib-url");
	trappola(c, "newDefaultLibraryWithBundle:error:", (IMP)t1, "lib-pacchetto");
	trappola(c, "newRenderPipelineStateWithDescriptor:options:reflection:error:", (IMP)t3, "disegno-opz");
	trappola(c, "newComputePipelineStateWithFunction:options:reflection:error:", (IMP)t3, "calcolo-opz");
	trappola(c, "newRenderPipelineStateWithDescriptor:completionHandler:", (IMP)ta2, "disegno-asinc");
	trappola(c, "newRenderPipelineStateWithDescriptor:options:completionHandler:", (IMP)ta3, "disegno-opz-asinc");
	char b1[12];
	scrivi("trappole su librerie e pipeline di MTLIGAccelDevice: ", numero(trap_n, b1), "");
}

static int pronto;

extern int dladdr(const void *, void *);
static void tx_installa(void); /* texture.c (F41d), spento di base */
static void tx_immagine(const void *);
static void fl_immagine(const void *); /* filtro.c (F45d): il salto a 0 di QuartzCore in WindowServer */
static void fl_installa(void);
static void prova(const void *mh, intptr_t slide)
{
	(void)slide;
	if (ascolto && mh && fd_console >= 0) {
		struct { const char *fname; void *fbase; const char *sname; void *saddr; } info;
		const char *nome = getprogname();
		if (nome && inizia_con(nome, "MTLCompilerService") && dladdr(mh, &info) && info.fname &&
		    (strstr(info.fname, "Intel") || strstr(info.fname, "igc") || strstr(info.fname, "MTLCompiler") ||
		     strstr(info.fname, "GPUCompiler") || strstr(info.fname, "LLVM") || strstr(info.fname, "llvm")))
			scrivi("  caricata nel compilatore: ", info.fname, "");
	}
	trappole();
	tx_immagine(mh);
	tx_installa();
	fl_immagine(mh);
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

/* traccia leggera per tutta la vita del processo (HML_METAL_TRACCIA): definita più sotto */
static void tr_apertura(unsigned int servizio, unsigned int tipo, unsigned int conn, kern_return_t kr);
static int tr_entra(unsigned int conn, unsigned int sel, int async);
static void tr_esce(int k, unsigned int sel, kern_return_t kr);
/* HML_METAL_COMPOSIZIONE=1 (metal=si-ca con hml_comp=1): chi chiama i client dell'acceleratore (pila del chiamante,
   dimensioni degli argomenti), definita più sotto */
static int composizione;
static void comp_chiamata(int k, unsigned int sel, unsigned nin, size_t nins, unsigned nout, size_t nouts, int trap);

static kern_return_t my_IOServiceOpen(unsigned int s, unsigned int t, unsigned int tipo, unsigned int *c)
{
	kern_return_t kr = IOServiceOpen(s, t, tipo, c);
	nota("IOServiceOpen tipo", tipo, c ? *c : 0, kr);
	if (traccia)
		tr_apertura(s, tipo, c && kr == 0 ? *c : 0, kr);
	return kr;
}
static kern_return_t my_IOConnectCallMethod(unsigned int c, unsigned int sel, const uint64_t *in, unsigned int nin,
					    const void *ins, size_t nins, uint64_t *out, unsigned int *nout, void *outs,
					    size_t *nouts)
{
	int k = traccia ? tr_entra(c, sel, 0) : -1;
	if (composizione && k >= 0)
		comp_chiamata(k, sel, nin, nins, nout ? *nout : 0, nouts ? *nouts : 0, 0);
	kern_return_t kr = IOConnectCallMethod(c, sel, in, nin, ins, nins, out, nout, outs, nouts);
	tr_esce(k, sel, kr);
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
	int k = traccia ? tr_entra(c, sel, 0) : -1;
	if (composizione && k >= 0)
		comp_chiamata(k, sel, nin, 0, nout ? *nout : 0, 0, 0);
	kern_return_t kr = IOConnectCallScalarMethod(c, sel, in, nin, out, nout);
	tr_esce(k, sel, kr);
	nota("CallScalarMethod selettore", sel, nin, kr);
	byte_esa("    entrata scalari ", in, nin * 8);
	byte_esa("    uscita scalari ", out, nout ? *nout * 8 : 0);
	return kr;
}
static kern_return_t my_IOConnectCallStructMethod(unsigned int c, unsigned int sel, const void *ins, size_t nins, void *outs,
						  size_t *nouts)
{
	int k = traccia ? tr_entra(c, sel, 0) : -1;
	if (composizione && k >= 0)
		comp_chiamata(k, sel, 0, nins, 0, nouts ? *nouts : 0, 0);
	kern_return_t kr = IOConnectCallStructMethod(c, sel, ins, nins, outs, nouts);
	tr_esce(k, sel, kr);
	nota("CallStructMethod selettore", sel, nins, kr);
	byte_esa("    entrata struttura ", ins, nins);
	byte_esa("    uscita struttura ", outs, nouts ? *nouts : 0);
	return kr;
}
static const char *testo_cf(void *cf, char *buf, int n);
/* identità della macchina chiesta dai framework (con HML_METAL_CAPACITA=1): chi chiede che cosa; con
   HML_METAL_IDENTITA=MODELLO:BOARD-ID, solo per le prove, quel modello in hw.model/hw.product e nel «model» della
   piattaforma, e quel board-id quando manca (come la sonda del video di A12) */
static void id_nota(const char *cosa, const char *nome, const char *esito, void *ra);
static void *id_finta_proprieta(unsigned int e, void *k, void *v);
static int id_finto_sysctl(const char *nome, void *old, size_t *oldn, int r);
static int capacita;
static void *my_IORegistryEntryCreateCFProperty(unsigned int e, void *k, void *a, unsigned int o)
{
	void *v = IORegistryEntryCreateCFProperty(e, k, a, o);
	if (ascolto && righe_ascolto <= 200) {
		char buf[128];
		righe_ascolto++;
		scrivi("  IOKit proprietà ", testo_cf(k, buf, sizeof buf), v ? " trovata" : " NON trovata");
	}
	if (capacita) {
		char buf[128];
		void *f = id_finta_proprieta(e, k, v);
		id_nota("proprietà", testo_cf(k, buf, sizeof buf), f != v ? "FINTA" : v ? "trovata" : "manca", __builtin_return_address(0));
		v = f;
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
	if (capacita) {
		char buf[128];
		void *f = id_finta_proprieta(e, k, v);
		id_nota("proprietà cercata", testo_cf(k, buf, sizeof buf), f != v ? "FINTA" : v ? "trovata" : "manca", __builtin_return_address(0));
		v = f;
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
	if (capacita && nome) {
		int f = id_finto_sysctl(nome, old, oldn, r);
		id_nota("sysctlbyname", nome, f ? "FINTO" : r == 0 ? (old && oldn && *oldn && *oldn < 64 && ((char *)old)[0] >= ' ' ? (char *)old : "ok") : "NO",
			__builtin_return_address(0));
	}
	return r;
}
static int my_sysctl(int *mib, unsigned int n, void *old, size_t *oldn, void *nuovo, size_t nn)
{
	int r = sysctl(mib, n, old, oldn, nuovo, nn);
	if (capacita && n >= 2 && mib[0] == 6 && mib[1] == 2) { /* CTL_HW, HW_MODEL */
		int f = id_finto_sysctl("hw.model", old, oldn, r);
		id_nota("sysctl", "hw.model (CTL_HW, HW_MODEL)", f ? "FINTO" : r == 0 ? "ok" : "NO", __builtin_return_address(0));
	}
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
static void pf_copia(void *k, void *app, void *r, void *ra); /* preferenze.c (metal=si-sw, hml_pref=1) */
static void *my_CFPreferencesCopyAppValue(void *k, void *app)
{
	void *r = CFPreferencesCopyAppValue(k, app);
	pf_copia(k, app, r, __builtin_return_address(0));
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

/* ---- Traccia leggera (HML_METAL_TRACCIA=1: solo questa; =2: anche la diagnosi) -------------------------------
 * Per tutta la vita del processo, a basso volume, sulla console con righe «traccia ...»:
 *  - ogni IOServiceOpen (classe del servizio, tipo del client, esito) e IOServiceClose;
 *  - le chiamate IOConnectCall*Method contate per client (classe e tipo) e selettore, ogni 30 s le nuove;
 *    ogni 10 s le chiamate ancora in corso (un thread fermo nel kernel);
 *  - IOConnectMapMemory64 e IOConnectSetNotificationPort (le prime righe);
 *  - i command buffer di Metal: commit (e gli altri commit... senza argomenti), programmati, finiti, in attesa,
 *    waitUntil*, eventi; ogni 10 s una riga; i nomi dei metodi di commit/submit/attesa delle classi di Metal;
 *  - a 45, 150, 300, 600 e 1200 s le pile di tutti i thread (dove WindowServer aspetta).
 * Nessuna creazione di dispositivi a mano. */
extern Class class_getSuperclass(Class);
extern const char *class_getName(Class);
extern int getpid(void);
extern kern_return_t IOObjectGetClass(unsigned int, char *);
extern kern_return_t IOServiceClose(unsigned int);
extern kern_return_t IOConnectCallAsyncMethod(unsigned int, unsigned int, unsigned int, uint64_t *, unsigned int,
					      const uint64_t *, unsigned int, const void *, size_t, uint64_t *, unsigned int *,
					      void *, size_t *);
extern kern_return_t IOConnectCallAsyncScalarMethod(unsigned int, unsigned int, unsigned int, uint64_t *, unsigned int,
						    const uint64_t *, unsigned int, uint64_t *, unsigned int *);
extern kern_return_t IOConnectCallAsyncStructMethod(unsigned int, unsigned int, unsigned int, uint64_t *, unsigned int,
						    const void *, size_t, void *, size_t *);
extern kern_return_t IOConnectMapMemory64(unsigned int, unsigned int, unsigned int, uint64_t *, uint64_t *, unsigned int);
extern kern_return_t IOConnectSetNotificationPort(unsigned int, unsigned int, unsigned int, uintptr_t_);

static volatile unsigned secondi; /* contati dal thread della traccia */
static int servizio; /* 1 dentro MTLCompilerService */
static int sonda;    /* HML_METAL_SONDA=1 in WindowServer: il compilatore degli shader visto da fuori */

/* una riga che si allunga a pezzi */
typedef struct { char b[440]; unsigned n; } linea;
static void ag(linea *l, const char *t)
{
	for (; t && *t && l->n < sizeof l->b - 1; t++) l->b[l->n++] = *t;
	l->b[l->n] = 0;
}
static void agn(linea *l, uint64_t v)
{
	char buf[24], *p = buf + 23;
	*p = 0;
	do { *--p = (char)('0' + v % 10); v /= 10; } while (v);
	ag(l, p);
}
static void agx(linea *l, uint64_t v)
{
	char buf[20];
	ag(l, esa(v, buf));
}
static void manda(linea *l)
{
	scrivi("traccia ", l->b, "");
	l->n = 0;
	l->b[0] = 0;
}

static volatile int chiave_tr;
static void blocca(volatile int *c) { while (__atomic_exchange_n(c, 1, __ATOMIC_ACQUIRE)) ; }
static void sblocca(volatile int *c) { __atomic_store_n(c, 0, __ATOMIC_RELEASE); }

/* tipi di client: classe del servizio + tipo */
#define TIPI 24
#define NSEL 256
static struct {
	char classe[48];
	unsigned tipo, aperti, chiusi;
	unsigned chiamate[NSEL], errori[NSEL], in_corso[NSEL], async[NSEL], dette[NSEL];
	int ultimo_errore[NSEL];
} tipi[TIPI];
static int n_tipi;
#define CONN 256
static struct { unsigned conn; int tipo; } conns[CONN];
static unsigned righe_aperture, righe_mappe, righe_notifiche, chiamate_ignote;

/* composizione: i selettori da 0xff in su contati con il loro numero vero (nella tabella sopra stanno tutti in 0xff) */
#define GRANDI 16
static struct { unsigned sel, n, err, visti; } grandi[TIPI][GRANDI];
static volatile int chiave_grandi;
static void grande(int k, unsigned sel, int errore)
{
	blocca(&chiave_grandi);
	for (int i = 0; i < GRANDI; i++) {
		if (grandi[k][i].n && grandi[k][i].sel != sel)
			continue;
		grandi[k][i].sel = sel;
		if (errore)
			grandi[k][i].err++;
		else
			grandi[k][i].n++;
		break;
	}
	sblocca(&chiave_grandi);
}

static int tipo_di(const char *classe, unsigned tipo)
{
	for (int i = 0; i < n_tipi; i++)
		if (tipi[i].tipo == tipo && nome_uguale(tipi[i].classe, classe))
			return i;
	if (n_tipi >= TIPI)
		return TIPI - 1;
	int i = n_tipi;
	size_t j = 0;
	for (; classe[j] && j < sizeof tipi[i].classe - 1; j++) tipi[i].classe[j] = classe[j];
	tipi[i].classe[j] = 0;
	tipi[i].tipo = tipo;
	n_tipi++;
	return i;
}

static void tr_apertura(unsigned int servizio, unsigned int tipo, unsigned int conn, kern_return_t kr)
{
	char classe[128];
	classe[0] = 0;
	if (IOObjectGetClass(servizio, classe) != 0)
		classe[0] = '?', classe[1] = 0;
	blocca(&chiave_tr);
	int k = tipo_di(classe, tipo);
	tipi[k].aperti++;
	if (conn && kr == 0) {
		int libero = -1;
		for (int i = 0; i < CONN; i++) {
			if (conns[i].conn == conn) { libero = i; break; }
			if (libero < 0 && !conns[i].conn) libero = i;
		}
		if (libero >= 0) {
			conns[libero].tipo = k;
			__atomic_store_n(&conns[libero].conn, conn, __ATOMIC_RELEASE);
		}
	}
	unsigned r = righe_aperture++;
	sblocca(&chiave_tr);
	if (r < 80) {
		linea l; l.n = 0; l.b[0] = 0;
		ag(&l, "IOServiceOpen ");
		ag(&l, classe);
		ag(&l, " tipo ");
		agn(&l, tipo);
		ag(&l, " -> ");
		agx(&l, (uint64_t)(unsigned)kr);
		ag(&l, " connessione ");
		agx(&l, conn);
		if (composizione && conn && kr == 0) {
			char cc[128];
			cc[0] = 0;
			kern_return_t kc = IOObjectGetClass(conn, cc);
			ag(&l, " client ");
			if (kc == 0)
				ag(&l, cc);
			else {
				ag(&l, "? ");
				agx(&l, (uint64_t)(unsigned)kc);
			}
		}
		ag(&l, " a ");
		agn(&l, secondi);
		ag(&l, " s");
		manda(&l);
	}
}
static int tr_tipo(unsigned int conn)
{
	for (int i = 0; i < CONN; i++)
		if (__atomic_load_n(&conns[i].conn, __ATOMIC_ACQUIRE) == conn)
			return conns[i].tipo;
	return -1;
}
static int tr_entra(unsigned int conn, unsigned int sel, int async)
{
	int k = tr_tipo(conn);
	if (k < 0) {
		__atomic_fetch_add(&chiamate_ignote, 1, __ATOMIC_RELAXED);
		return -1;
	}
	unsigned s = sel < NSEL ? sel : NSEL - 1;
	if (composizione && sel >= NSEL - 1)
		grande(k, sel, 0);
	__atomic_fetch_add(&tipi[k].chiamate[s], 1, __ATOMIC_RELAXED);
	__atomic_fetch_add(&tipi[k].in_corso[s], 1, __ATOMIC_RELAXED);
	if (async)
		__atomic_fetch_add(&tipi[k].async[s], 1, __ATOMIC_RELAXED);
	return k;
}
static void tr_esce(int k, unsigned int sel, kern_return_t kr)
{
	if (k < 0)
		return;
	unsigned s = sel < NSEL ? sel : NSEL - 1;
	__atomic_fetch_sub(&tipi[k].in_corso[s], 1, __ATOMIC_RELAXED);
	if (kr) {
		__atomic_fetch_add(&tipi[k].errori[s], 1, __ATOMIC_RELAXED);
		tipi[k].ultimo_errore[s] = kr;
		if (composizione && sel >= NSEL - 1)
			grande(k, sel, 1);
	}
}

static kern_return_t my_IOServiceClose(unsigned int c)
{
	if (traccia) {
		int k = tr_tipo(c);
		if (k >= 0) {
			__atomic_fetch_add(&tipi[k].chiusi, 1, __ATOMIC_RELAXED);
			for (int i = 0; i < CONN; i++)
				if (conns[i].conn == c)
					__atomic_store_n(&conns[i].conn, 0, __ATOMIC_RELEASE);
		}
	}
	return IOServiceClose(c);
}
static kern_return_t my_IOConnectCallAsyncMethod(unsigned int c, unsigned int sel, unsigned int porta, uint64_t *ref,
						 unsigned int nref, const uint64_t *in, unsigned int nin, const void *ins,
						 size_t nins, uint64_t *out, unsigned int *nout, void *outs, size_t *nouts)
{
	int k = traccia ? tr_entra(c, sel, 1) : -1;
	if (composizione && k >= 0)
		comp_chiamata(k, sel, nin, nins, nout ? *nout : 0, nouts ? *nouts : 0, 0);
	kern_return_t kr = IOConnectCallAsyncMethod(c, sel, porta, ref, nref, in, nin, ins, nins, out, nout, outs, nouts);
	tr_esce(k, sel, kr);
	return kr;
}
static kern_return_t my_IOConnectCallAsyncScalarMethod(unsigned int c, unsigned int sel, unsigned int porta, uint64_t *ref,
						       unsigned int nref, const uint64_t *in, unsigned int nin, uint64_t *out,
						       unsigned int *nout)
{
	int k = traccia ? tr_entra(c, sel, 1) : -1;
	if (composizione && k >= 0)
		comp_chiamata(k, sel, nin, 0, nout ? *nout : 0, 0, 0);
	kern_return_t kr = IOConnectCallAsyncScalarMethod(c, sel, porta, ref, nref, in, nin, out, nout);
	tr_esce(k, sel, kr);
	return kr;
}
static kern_return_t my_IOConnectCallAsyncStructMethod(unsigned int c, unsigned int sel, unsigned int porta, uint64_t *ref,
						       unsigned int nref, const void *ins, size_t nins, void *outs, size_t *nouts)
{
	int k = traccia ? tr_entra(c, sel, 1) : -1;
	if (composizione && k >= 0)
		comp_chiamata(k, sel, 0, nins, 0, nouts ? *nouts : 0, 0);
	kern_return_t kr = IOConnectCallAsyncStructMethod(c, sel, porta, ref, nref, ins, nins, outs, nouts);
	tr_esce(k, sel, kr);
	return kr;
}
static void riga_client(const char *cosa, unsigned int c, uint64_t a, uint64_t b, kern_return_t kr)
{
	int k = tr_tipo(c);
	linea l; l.n = 0; l.b[0] = 0;
	ag(&l, cosa);
	ag(&l, k >= 0 ? tipi[k].classe : "?");
	ag(&l, " tipo ");
	agn(&l, k >= 0 ? tipi[k].tipo : 0);
	ag(&l, ": ");
	agx(&l, a);
	ag(&l, " ");
	agx(&l, b);
	ag(&l, " -> ");
	agx(&l, (uint64_t)(unsigned)kr);
	manda(&l);
}
static kern_return_t my_IOConnectMapMemory64(unsigned int c, unsigned int tipo, unsigned int task, uint64_t *ind,
					     uint64_t *dim, unsigned int op)
{
	kern_return_t kr = IOConnectMapMemory64(c, tipo, task, ind, dim, op);
	if (traccia && __atomic_fetch_add(&righe_mappe, 1, __ATOMIC_RELAXED) < 40)
		riga_client("IOConnectMapMemory64 ", c, tipo, dim ? *dim : 0, kr);
	return kr;
}
static kern_return_t my_IOConnectSetNotificationPort(unsigned int c, unsigned int tipo, unsigned int porta, uintptr_t_ ref)
{
	kern_return_t kr = IOConnectSetNotificationPort(c, tipo, porta, ref);
	if (traccia && __atomic_fetch_add(&righe_notifiche, 1, __ATOMIC_RELAXED) < 40)
		riga_client("IOConnectSetNotificationPort ", c, tipo, porta, kr);
	return kr;
}

/* ---- command buffer di Metal ---- */
static unsigned cb_mandati, cb_programmati, cb_finiti, cb_errori, cb_attese, cb_attese_in_corso, cb_fuori;
static unsigned ev_segnali, ev_attese;
static uint64_t ev_ultimo_segnale, ev_ultima_attesa;
#define VOLO 512
static struct { id cb; unsigned quando, numero; } volo[VOLO];
static volatile int chiave_volo;

/* chiamate annidate (la classe figlia che chiama quella madre): si conta solo la più esterna */
#define DENTRO 32
static struct { id obj; int cosa; } dentro[DENTRO];
static volatile int chiave_dentro;
static int entra_ogg(id o, int cosa)
{
	int esterna = 1, libero = -1;
	blocca(&chiave_dentro);
	for (int i = 0; i < DENTRO; i++) {
		if (dentro[i].obj == o && dentro[i].cosa == cosa) { esterna = 0; break; }
		if (libero < 0 && !dentro[i].obj) libero = i;
	}
	if (esterna && libero >= 0)
		dentro[libero].obj = o, dentro[libero].cosa = cosa;
	sblocca(&chiave_dentro);
	return esterna;
}
static void esci_ogg(id o, int cosa)
{
	blocca(&chiave_dentro);
	for (int i = 0; i < DENTRO; i++)
		if (dentro[i].obj == o && dentro[i].cosa == cosa) { dentro[i].obj = 0; break; }
	sblocca(&chiave_dentro);
}

static void cb_finito(id cb)
{
	__atomic_fetch_add(&cb_finiti, 1, __ATOMIC_RELAXED);
	unsigned long st = ((msgul)objc_msgSend)(cb, sel_registerName("status"));
	if (st == 5)
		__atomic_fetch_add(&cb_errori, 1, __ATOMIC_RELAXED);
	int trovato = 0;
	blocca(&chiave_volo);
	for (int i = 0; i < VOLO; i++)
		if (volo[i].cb == cb) { volo[i].cb = 0; trovato = 1; break; }
	sblocca(&chiave_volo);
	if (trovato)
		((msg0)objc_msgSend)(cb, sel_registerName("release"));
	static unsigned errori_detti;
	if (st == 5 && errori_detti++ < 10) {
		id e = ((msg0)objc_msgSend)(cb, sel_registerName("error"));
		scrivi("traccia command buffer finito con errore: ", testo_ns(e), "");
	}
}
static void cb_programmato(id cb)
{
	(void)cb;
	__atomic_fetch_add(&cb_programmati, 1, __ATOMIC_RELAXED);
}
static void (^blocco_finito)(id) = ^(id cb) { cb_finito(cb); };
static void (^blocco_programmato)(id) = ^(id cb) { cb_programmato(cb); };

static unsigned cb_gia;
static void cb_prima_del_commit(id self)
{
	/* i gestori vanno aggiunti prima del commit: se il buffer è già mandato (stato >= 2) non si tocca */
	if (((msgul)objc_msgSend)(self, sel_registerName("status")) >= 2) {
		__atomic_fetch_add(&cb_gia, 1, __ATOMIC_RELAXED);
		return;
	}
	unsigned n = __atomic_add_fetch(&cb_mandati, 1, __ATOMIC_RELAXED);
	((void (*)(id, SEL, id))objc_msgSend)(self, sel_registerName("addScheduledHandler:"), (id)(void *)blocco_programmato);
	((void (*)(id, SEL, id))objc_msgSend)(self, sel_registerName("addCompletedHandler:"), (id)(void *)blocco_finito);
	int posto = -1;
	blocca(&chiave_volo);
	for (int i = 0; i < VOLO; i++)
		if (!volo[i].cb) { posto = i; volo[i].cb = self; volo[i].quando = secondi; volo[i].numero = n; break; }
	sblocca(&chiave_volo);
	if (posto >= 0)
		((msg0)objc_msgSend)(self, sel_registerName("retain"));
	else
		__atomic_fetch_add(&cb_fuori, 1, __ATOMIC_RELAXED);
}

/* avvolgimenti per livello di classe: 0 = più vicina al driver */
#define LIV 3
static const char *const CLASSI_CB[LIV] = {"MTLIGAccelCommandBuffer", "MTLIOAccelCommandBuffer", "_MTLCommandBuffer"};
enum { M_COMMIT, M_WAITC, M_WAITS, M_SEGNALE, M_ATTESA, M_N };
static const char *const NOMI_M[M_N] = {"commit", "waitUntilCompleted", "waitUntilScheduled", "encodeSignalEvent:value:",
					"encodeWaitForEvent:value:"};
static IMP orig_m[M_N][LIV];
static int agganciato[M_N][LIV];

#define AVV0(m, i) \
	static void m##_##i(id self, SEL s) \
	{ \
		int e = entra_ogg(self, m); \
		if (e) m##_prima(self); \
		((void (*)(id, SEL))orig_m[m][i])(self, s); \
		if (e) { m##_dopo(self); esci_ogg(self, m); } \
	}
#define AVV2(m, i) \
	static void m##_##i(id self, SEL s, id ev, uint64_t v) \
	{ \
		int e = entra_ogg(self, m); \
		if (e) m##_prima(self, ev, v); \
		((void (*)(id, SEL, id, uint64_t))orig_m[m][i])(self, s, ev, v); \
		if (e) esci_ogg(self, m); \
	}
static void M_COMMIT_prima(id o) { cb_prima_del_commit(o); }
static void M_COMMIT_dopo(id o) { (void)o; }
static void M_WAITC_prima(id o) { (void)o; __atomic_fetch_add(&cb_attese, 1, __ATOMIC_RELAXED); __atomic_fetch_add(&cb_attese_in_corso, 1, __ATOMIC_RELAXED); }
static void M_WAITC_dopo(id o) { (void)o; __atomic_fetch_sub(&cb_attese_in_corso, 1, __ATOMIC_RELAXED); }
#define M_WAITS_prima M_WAITC_prima
#define M_WAITS_dopo M_WAITC_dopo
static void M_SEGNALE_prima(id o, id ev, uint64_t v) { (void)o; (void)ev; __atomic_fetch_add(&ev_segnali, 1, __ATOMIC_RELAXED); ev_ultimo_segnale = v; }
static void M_ATTESA_prima(id o, id ev, uint64_t v) { (void)o; (void)ev; __atomic_fetch_add(&ev_attese, 1, __ATOMIC_RELAXED); ev_ultima_attesa = v; }
AVV0(M_COMMIT, 0) AVV0(M_COMMIT, 1) AVV0(M_COMMIT, 2)
AVV0(M_WAITC, 0) AVV0(M_WAITC, 1) AVV0(M_WAITC, 2)
AVV0(M_WAITS, 0) AVV0(M_WAITS, 1) AVV0(M_WAITS, 2)
AVV2(M_SEGNALE, 0) AVV2(M_SEGNALE, 1) AVV2(M_SEGNALE, 2)
AVV2(M_ATTESA, 0) AVV2(M_ATTESA, 1) AVV2(M_ATTESA, 2)
static const IMP NUOVE_M[M_N][LIV] = {
	{(IMP)M_COMMIT_0, (IMP)M_COMMIT_1, (IMP)M_COMMIT_2},
	{(IMP)M_WAITC_0, (IMP)M_WAITC_1, (IMP)M_WAITC_2},
	{(IMP)M_WAITS_0, (IMP)M_WAITS_1, (IMP)M_WAITS_2},
	{(IMP)M_SEGNALE_0, (IMP)M_SEGNALE_1, (IMP)M_SEGNALE_2},
	{(IMP)M_ATTESA_0, (IMP)M_ATTESA_1, (IMP)M_ATTESA_2},
};
static int nostra(IMP imp)
{
	for (int m = 0; m < M_N; m++)
		for (int i = 0; i < LIV; i++)
			if (NUOVE_M[m][i] == imp)
				return 1;
	return 0;
}
static volatile int chiave_aggancio;
static void elenca_classi(void);
/* solo dal thread della traccia, mai dentro la callback di dyld (che tiene il suo lock) */
static void aggancia_metal(void)
{
	static int fatti;
	if (!traccia)
		return;
	elenca_classi();
	if (fatti == M_N * LIV)
		return;
	blocca(&chiave_aggancio);
	for (int i = 0; i < LIV; i++) {
		Class c = objc_getClass(CLASSI_CB[i]);
		if (!c)
			continue;
		for (int m = 0; m < M_N; m++) {
			if (agganciato[m][i])
				continue;
			agganciato[m][i] = 1;
			fatti++;
			SEL s = sel_registerName(NOMI_M[m]);
			void *met = class_getInstanceMethod(c, s);
			if (!met)
				continue;
			IMP imp = method_getImplementation(met);
			Class madre = class_getSuperclass(c);
			void *mm = madre ? class_getInstanceMethod(madre, s) : 0;
			if (nostra(imp) || (mm && method_getImplementation(mm) == imp))
				continue; /* ereditato: lo avvolge il livello della classe madre */
			orig_m[m][i] = imp;
			method_setImplementation(met, NUOVE_M[m][i]);
			linea l; l.n = 0; l.b[0] = 0;
			ag(&l, "avvolto -[");
			ag(&l, CLASSI_CB[i]);
			ag(&l, " ");
			ag(&l, NOMI_M[m]);
			ag(&l, "] a ");
			agn(&l, secondi);
			ag(&l, " s");
			manda(&l);
		}
	}
	sblocca(&chiave_aggancio);
}

/* altri metodi «commit...» senza argomenti dei command buffer (per esempio commitAndWaitUntilSubmitted): avvolti con
   un posto ciascuno, contati, e con gli stessi gestori di «mandato» e «finito» se sono la chiamata più esterna */
extern void free(void *);
extern void **class_copyMethodList(Class, unsigned int *);
extern SEL method_getName(void *);
extern const char *method_getTypeEncoding(void *);
#define GS 12
static IMP gs_orig[GS];
static const char *gs_nome[GS];
static const char *gs_classe[GS];
static unsigned gs_conta[GS];
static int gs_n;
#define GEN(k) \
	static uint64_t gen_##k(id self, SEL s) \
	{ \
		__atomic_fetch_add(&gs_conta[k], 1, __ATOMIC_RELAXED); \
		int e = entra_ogg(self, M_COMMIT); \
		if (e) cb_prima_del_commit(self); \
		uint64_t r = ((uint64_t (*)(id, SEL))gs_orig[k])(self, s); \
		if (e) esci_ogg(self, M_COMMIT); \
		return r; \
	}
GEN(0) GEN(1) GEN(2) GEN(3) GEN(4) GEN(5) GEN(6) GEN(7) GEN(8) GEN(9) GEN(10) GEN(11)
static const IMP GEN_IMP[GS] = {(IMP)gen_0, (IMP)gen_1, (IMP)gen_2, (IMP)gen_3, (IMP)gen_4, (IMP)gen_5,
				(IMP)gen_6, (IMP)gen_7, (IMP)gen_8, (IMP)gen_9, (IMP)gen_10, (IMP)gen_11};
static int interessante(const char *n)
{
	return strstr(n, "ommit") || strstr(n, "ubmit") || strstr(n, "nqueue") || strstr(n, "omplet") || strstr(n, "chedul") ||
	       strstr(n, "tamp") || strstr(n, "ait");
}
/* nomi dei metodi propri della classe che parlano di commit, submit, attese, stamp (solo nomi); se avvolgi, avvolge
   i commit... senza argomenti che non sono già avvolti */
static void elenca_metodi(Class c, int avvolgi)
{
	unsigned n = 0;
	void **ml = class_copyMethodList(c, &n);
	linea l; l.n = 0; l.b[0] = 0;
	ag(&l, "metodi di ");
	ag(&l, class_getName(c));
	ag(&l, ":");
	for (unsigned i = 0; ml && i < n; i++) {
		const char *nome = sel_getName(method_getName(ml[i]));
		if (!nome || !interessante(nome))
			continue;
		if (l.n + strlen(nome) > sizeof l.b - 8) { manda(&l); ag(&l, "  ..."); }
		ag(&l, " ");
		ag(&l, nome);
		if (!avvolgi || nome[0] != 'c' || !strstr(nome, "commit") || strstr(nome, ":") || nome_uguale(nome, "commit"))
			continue;
		const char *t = method_getTypeEncoding(ml[i]);
		IMP imp = method_getImplementation(ml[i]);
		/* solo ritorno semplice e nessun argomento: «v16@0:8», «B16@0:8», «c16@0:8», «Q16@0:8», «@16@0:8» */
		if (!t || !strstr(t, "16@0:8") || t[strlen(t) - 1] != '8' || !(t[0] == 'v' || t[0] == 'B' || t[0] == 'c' ||
		    t[0] == 'Q' || t[0] == 'q' || t[0] == 'i' || t[0] == 'I' || t[0] == '@'))
			continue;
		if (gs_n >= GS)
			continue;
		int k = gs_n++;
		gs_orig[k] = imp;
		gs_nome[k] = nome;
		gs_classe[k] = class_getName(c);
		method_setImplementation(ml[i], GEN_IMP[k]);
		ag(&l, "(avvolto)");
	}
	manda(&l);
	if (ml)
		free(ml);
}
static const char *const CLASSI_CODA[3] = {"MTLIGAccelCommandQueue", "MTLIOAccelCommandQueue", "_MTLCommandQueue"};
static void elenca_classi(void)
{
	static int visto_cb[LIV], visto_coda[3];
	for (int i = 0; i < LIV; i++) {
		Class c = visto_cb[i] ? 0 : objc_getClass(CLASSI_CB[i]);
		if (c) { visto_cb[i] = 1; elenca_metodi(c, 1); }
	}
	for (int i = 0; i < 3; i++) {
		Class c = visto_coda[i] ? 0 : objc_getClass(CLASSI_CODA[i]);
		if (c) { visto_coda[i] = 1; elenca_metodi(c, 0); }
	}
}

/* ---- dove sono fermi i thread del processo: pile prese con il thread fermo, simboli dopo averlo ripreso ---- */
typedef unsigned int mach_port_t_;
extern mach_port_t_ mach_task_self_;
extern int task_threads(mach_port_t_, mach_port_t_ **, unsigned *);
extern int thread_suspend(mach_port_t_);
extern int thread_resume(mach_port_t_);
extern int thread_get_state(mach_port_t_, int, unsigned *, unsigned *);
extern mach_port_t_ mach_thread_self(void);
extern int mach_vm_read_overwrite(mach_port_t_, uint64_t, uint64_t, uint64_t, uint64_t *);
extern int mach_port_deallocate(mach_port_t_, mach_port_t_);
extern int vm_deallocate(mach_port_t_, uintptr_t_, uintptr_t_);
extern void *pthread_from_mach_thread_np(mach_port_t_);
extern int pthread_getname_np(void *, char *, size_t);
#define FILI 96
#define QUADRI 14
static uint64_t pile_pc[FILI][QUADRI];
static int pile_n[FILI];
static mach_port_t_ pile_filo[FILI];
static int pile_kernel[FILI];
extern int thread_info(mach_port_t_, int, int *, unsigned *);
extern int usleep(unsigned);
static uint64_t leggi64(uint64_t a, int *ok)
{
	uint64_t v = 0, letti = 0;
	*ok = a > 4096 && !(a & 7) && mach_vm_read_overwrite(mach_task_self_, a, 8, (uint64_t)(uintptr_t_)&v, &letti) == 0 && letti == 8;
	return v;
}
static void simbolo(linea *l, uint64_t pc)
{
	struct { const char *fname; void *fbase; const char *sname; void *saddr; } info;
	if (!dladdr((const void *)(uintptr_t_)pc, &info) || !info.fname) {
		agx(l, pc);
		return;
	}
	const char *b = info.fname;
	for (const char *p = info.fname; *p; p++)
		if (*p == '/') b = p + 1;
	ag(l, b);
	if (info.sname && info.saddr) {
		ag(l, ":");
		char corto[48];
		size_t j = 0;
		for (const char *p = info.sname; *p && j < sizeof corto - 1; p++) corto[j++] = *p;
		corto[j] = 0;
		ag(l, corto);
		ag(l, "+");
		agx(l, pc - (uint64_t)(uintptr_t_)info.saddr);
	} else {
		ag(l, "+");
		agx(l, pc - (uint64_t)(uintptr_t_)info.fbase);
	}
}
static void pile(void)
{
	mach_port_t_ *fili = 0, io = mach_thread_self();
	unsigned nf = 0;
	if (task_threads(mach_task_self_, &fili, &nf) != 0)
		return;
	int m = 0;
	for (unsigned i = 0; i < nf && m < FILI; i++) {
		if (fili[i] == io)
			continue;
		uint64_t st[21];
		unsigned cnt = 42;
		if (thread_suspend(fili[i]) != 0)
			continue;
		/* thread_get_state aspetta che il thread si fermi: uno che gira dentro il kernel (un ciclo di attesa di un
		   driver) non si ferma mai. Si legge la pila solo se, sospeso, risulta fermo entro 100 ms. */
		int fermo = 0;
		for (int k = 0; k < 20 && !fermo; k++) {
			int inf[10];
			unsigned ci = 10;
			if (thread_info(fili[i], 3 /* THREAD_BASIC_INFO */, inf, &ci) != 0)
				break;
			if (inf[6] != 1 /* TH_STATE_RUNNING */)
				fermo = 1;
			else
				usleep(5000);
		}
		int n = 0;
		pile_kernel[m] = !fermo;
		if (fermo && thread_get_state(fili[i], 4 /* x86_THREAD_STATE64 */, (unsigned *)st, &cnt) == 0) {
			uint64_t rip = st[16], rbp = st[6], rsp = st[7];
			int ok;
			pile_pc[m][n++] = rip;
			uint64_t r = leggi64(rsp, &ok); /* ritorno di una funzione foglia (chiamate al kernel) */
			if (ok && r > 4096)
				pile_pc[m][n++] = r;
			for (int k = 0; k < 40 && n < QUADRI && rbp; k++) {
				uint64_t fp = leggi64(rbp, &ok);
				if (!ok) break;
				uint64_t ret = leggi64(rbp + 8, &ok);
				if (!ok || ret < 4096) break;
				pile_pc[m][n++] = ret;
				if (fp <= rbp) break;
				rbp = fp;
			}
		}
		thread_resume(fili[i]);
		pile_n[m] = n;
		pile_filo[m] = fili[i];
		m++;
	}
	linea l; l.n = 0; l.b[0] = 0;
	ag(&l, "pile a ");
	agn(&l, secondi);
	ag(&l, " s: thread ");
	agn(&l, nf);
	manda(&l);
	for (int a = 0; a < m; a++) {
		if (pile_n[a] < 0)
			continue;
		int uguali = 1;
		for (int b = a + 1; b < m; b++) {
			if (pile_n[b] != pile_n[a] || pile_kernel[b] != pile_kernel[a])
				continue;
			int k = 0;
			while (k < pile_n[a] && pile_pc[a][k] == pile_pc[b][k]) k++;
			if (k == pile_n[a]) { uguali++; pile_n[b] = -1; }
		}
		char nome[64];
		nome[0] = 0;
		void *pt = pthread_from_mach_thread_np(pile_filo[a]);
		if (pt)
			pthread_getname_np(pt, nome, sizeof nome);
		ag(&l, "  pila [");
		ag(&l, nome[0] ? nome : "-");
		ag(&l, "] x");
		agn(&l, (uint64_t)uguali);
		ag(&l, pile_kernel[a] ? ": in esecuzione nel kernel, pila non letta" : ":");
		for (int k = 0; k < pile_n[a]; k++) {
			if (l.n > sizeof l.b - 80) { manda(&l); ag(&l, "    ..."); }
			ag(&l, k ? " < " : " ");
			simbolo(&l, pile_pc[a][k]);
		}
		manda(&l);
	}
	for (unsigned i = 0; i < nf; i++)
		mach_port_deallocate(mach_task_self_, fili[i]);
	mach_port_deallocate(mach_task_self_, io);
	vm_deallocate(mach_task_self_, (uintptr_t_)fili, nf * sizeof *fili);
}

/* ---- Composizione (HML_METAL_COMPOSIZIONE=1, metal=si-ca con hml_comp=1) -------------------------------------
 * Per dire con che cosa compone WindowServer:
 *  - per le chiamate ai client di IOKit (non IOHID): le prime 2 di ogni client e selettore, e la prima dopo 150 e dopo
 *    600 s, con la pila del chiamante (nomi delle funzioni) e le dimensioni degli argomenti; i selettori da 0xff in su
 *    contati con il loro numero; anche IOConnectTrap*;
 *  - il nome della classe del client nel kernel (IOObjectGetClass sulla connessione) e, a 60 e 300 s, i client figli
 *    dell'acceleratore nel registro di IOKit (classe e creatore);
 *  - ogni metodo d'istanza (con argomenti solo interi o puntatori, al più 4) delle classi del driver Metal Intel
 *    (MTLIGAccel*) e delle code e dei command buffer di Metal (MTLIOAccelCommand*, _MTLCommand*) contato; ogni 30 s
 *    i più chiamati. Solo nomi e numeri. */
#define DETTE 160
static struct { int k; unsigned sel, n, tardi; } dette_c[DETTE];
static volatile int chiave_dette;
static unsigned righe_chiamanti;
static void comp_chiamata(int k, unsigned int sel, unsigned nin, size_t nins, unsigned nout, size_t nouts, int trap)
{
	if (k < 0 || inizia_con(tipi[k].classe, "IOHID") || righe_chiamanti > 220)
		return;
	unsigned n = 0, quando = secondi;
	int dire = 0;
	blocca(&chiave_dette);
	for (int i = 0; i < DETTE; i++) {
		if (dette_c[i].n && (dette_c[i].k != k || dette_c[i].sel != (sel | (trap ? 0x80000000u : 0))))
			continue;
		dette_c[i].k = k;
		dette_c[i].sel = sel | (trap ? 0x80000000u : 0);
		n = ++dette_c[i].n;
		unsigned t = quando >= 600 ? 2 : quando >= 150 ? 1 : 0;
		if (n <= 2) dire = 1;
		else if (t > dette_c[i].tardi) { dette_c[i].tardi = t; dire = 1; }
		if (n <= 2 && t > dette_c[i].tardi) dette_c[i].tardi = t;
		break;
	}
	sblocca(&chiave_dette);
	if (!dire)
		return;
	__atomic_fetch_add(&righe_chiamanti, 1, __ATOMIC_RELAXED);
	linea l; l.n = 0; l.b[0] = 0;
	ag(&l, "chiamante ");
	ag(&l, tipi[k].classe);
	ag(&l, " tipo ");
	agn(&l, tipi[k].tipo);
	ag(&l, trap ? " trappola " : " sel ");
	agx(&l, sel);
	ag(&l, " (n. ");
	agn(&l, n);
	ag(&l, ", a ");
	agn(&l, quando);
	ag(&l, " s; scalari ");
	agn(&l, nin);
	ag(&l, "/");
	agn(&l, nout);
	ag(&l, ", struttura ");
	agn(&l, nins);
	ag(&l, "/");
	agn(&l, nouts);
	ag(&l, "):");
	/* la pila di questo thread, dai puntatori di cornice; la prima cornice è la nostra funzione (si salta) */
	uint64_t fp = (uint64_t)(uintptr_t_)__builtin_frame_address(0);
	int ok, m = 0;
	for (int i = 0; i < 16 && fp; i++) {
		uint64_t su = leggi64(fp, &ok);
		if (!ok) break;
		uint64_t ret = leggi64(fp + 8, &ok);
		if (!ok || ret < 4096) break;
		if (i >= 1) {
			if (l.n > sizeof l.b - 80) { manda(&l); ag(&l, "    ..."); }
			ag(&l, m++ ? " < " : " ");
			simbolo(&l, ret);
		}
		if (su <= fp) break;
		fp = su;
	}
	manda(&l);
}

/* IOConnectTrap0..6 */
__attribute__((weak_import)) extern kern_return_t IOConnectTrap0(unsigned int, unsigned int);
__attribute__((weak_import)) extern kern_return_t IOConnectTrap1(unsigned int, unsigned int, uintptr_t_);
__attribute__((weak_import)) extern kern_return_t IOConnectTrap2(unsigned int, unsigned int, uintptr_t_, uintptr_t_);
__attribute__((weak_import)) extern kern_return_t IOConnectTrap3(unsigned int, unsigned int, uintptr_t_, uintptr_t_, uintptr_t_);
__attribute__((weak_import)) extern kern_return_t IOConnectTrap4(unsigned int, unsigned int, uintptr_t_, uintptr_t_, uintptr_t_, uintptr_t_);
__attribute__((weak_import)) extern kern_return_t IOConnectTrap5(unsigned int, unsigned int, uintptr_t_, uintptr_t_, uintptr_t_, uintptr_t_, uintptr_t_);
__attribute__((weak_import)) extern kern_return_t IOConnectTrap6(unsigned int, unsigned int, uintptr_t_, uintptr_t_, uintptr_t_, uintptr_t_, uintptr_t_,
				    uintptr_t_);
#define TRAPPE 8
static unsigned trappe_n[TIPI][TRAPPE], trappe_visti[TIPI][TRAPPE], trappe_ignote;
static void conta_trappa(unsigned int c, unsigned int indice)
{
	if (!traccia || !composizione)
		return;
	int k = tr_tipo(c);
	if (k < 0) { __atomic_fetch_add(&trappe_ignote, 1, __ATOMIC_RELAXED); return; }
	__atomic_fetch_add(&trappe_n[k][indice < TRAPPE ? indice : TRAPPE - 1], 1, __ATOMIC_RELAXED);
	comp_chiamata(k, indice, 0, 0, 0, 0, 1);
}
static kern_return_t my_IOConnectTrap0(unsigned int c, unsigned int i)
{ conta_trappa(c, i); return IOConnectTrap0(c, i); }
static kern_return_t my_IOConnectTrap1(unsigned int c, unsigned int i, uintptr_t_ a)
{ conta_trappa(c, i); return IOConnectTrap1(c, i, a); }
static kern_return_t my_IOConnectTrap2(unsigned int c, unsigned int i, uintptr_t_ a, uintptr_t_ b)
{ conta_trappa(c, i); return IOConnectTrap2(c, i, a, b); }
static kern_return_t my_IOConnectTrap3(unsigned int c, unsigned int i, uintptr_t_ a, uintptr_t_ b, uintptr_t_ d)
{ conta_trappa(c, i); return IOConnectTrap3(c, i, a, b, d); }
static kern_return_t my_IOConnectTrap4(unsigned int c, unsigned int i, uintptr_t_ a, uintptr_t_ b, uintptr_t_ d, uintptr_t_ e)
{ conta_trappa(c, i); return IOConnectTrap4(c, i, a, b, d, e); }
static kern_return_t my_IOConnectTrap5(unsigned int c, unsigned int i, uintptr_t_ a, uintptr_t_ b, uintptr_t_ d, uintptr_t_ e,
				       uintptr_t_ f)
{ conta_trappa(c, i); return IOConnectTrap5(c, i, a, b, d, e, f); }
static kern_return_t my_IOConnectTrap6(unsigned int c, unsigned int i, uintptr_t_ a, uintptr_t_ b, uintptr_t_ d, uintptr_t_ e,
				       uintptr_t_ f, uintptr_t_ g)
{ conta_trappa(c, i); return IOConnectTrap6(c, i, a, b, d, e, f, g); }

/* client figli dell'acceleratore nel registro (classe, creatore) */
__attribute__((weak_import)) extern void *IOServiceMatching(const char *);
__attribute__((weak_import)) extern unsigned int IOServiceGetMatchingService(unsigned int, void *);
__attribute__((weak_import)) extern kern_return_t IORegistryEntryGetChildIterator(unsigned int, const char *, unsigned int *);
__attribute__((weak_import)) extern unsigned int IOIteratorNext(unsigned int);
__attribute__((weak_import)) extern kern_return_t IOObjectRelease(unsigned int);
__attribute__((weak_import)) extern void *CFStringCreateWithCString(void *, const char *, unsigned int);
__attribute__((weak_import)) extern void CFRelease(const void *);
static void figli_acceleratore(void)
{
	if (!IOServiceGetMatchingService || !IOServiceMatching || !IORegistryEntryGetChildIterator || !IOIteratorNext ||
	    !IOObjectRelease || !CFStringCreateWithCString || !CFRelease)
		return;
	unsigned int acc = IOServiceGetMatchingService(0, IOServiceMatching("IntelAccelerator"));
	if (!acc) { scrivi("traccia ", "acceleratore: IntelAccelerator non trovato nel registro", ""); return; }
	unsigned int it = 0;
	if (IORegistryEntryGetChildIterator(acc, "IOService", &it) != 0) { IOObjectRelease(acc); return; }
	void *chiave = CFStringCreateWithCString(0, "IOUserClientCreator", 0x08000100 /* UTF-8 */);
	linea l; l.n = 0; l.b[0] = 0;
	ag(&l, "client figli dell'acceleratore a ");
	agn(&l, secondi);
	ag(&l, " s:");
	unsigned int f;
	int n = 0;
	while ((f = IOIteratorNext(it)) && n < 120) {
		char cl[128], cr[96];
		cl[0] = 0;
		IOObjectGetClass(f, cl);
		void *v = chiave ? IORegistryEntryCreateCFProperty(f, chiave, 0, 0) : 0;
		const char *t = v ? testo_cf(v, cr, sizeof cr) : "";
		if (v) CFRelease(v);
		if (l.n > sizeof l.b - 90) { manda(&l); ag(&l, "  ..."); }
		ag(&l, " ");
		ag(&l, cl);
		if (t && t[0]) { ag(&l, " ("); ag(&l, t); ag(&l, ")"); }
		ag(&l, ";");
		IOObjectRelease(f);
		n++;
	}
	manda(&l);
	if (chiave) CFRelease(chiave);
	IOObjectRelease(it);
	IOObjectRelease(acc);
}

/* metodi Objective-C contati: un posto per metodo (la funzione sa quale originale chiamare); i 6 registri degli
   interi passano tali e quali e la chiamata all'originale è l'ultima cosa (il valore di ritorno resta quello) */
#define OS 1200
static IMP os_orig[OS];
static const char *os_classe[OS], *os_nome[OS];
static unsigned os_conta[OS], os_visti[OS], os_primo[OS];
static int os_n, os_saltati, os_classi;
typedef u128 (*f6)(uint64_t, uint64_t, uint64_t, uint64_t, uint64_t, uint64_t);
#define OSF(nome, i) \
	static u128 osf_##nome(uint64_t a, uint64_t b, uint64_t c, uint64_t d, uint64_t e, uint64_t f) \
	{ \
		if (!__atomic_fetch_add(&os_conta[i], 1, __ATOMIC_RELAXED)) os_primo[i] = secondi; \
		return ((f6)os_orig[i])(a, b, c, d, e, f); \
	}
#define OSF10(p, b) OSF(p##0, (b) + 0) OSF(p##1, (b) + 1) OSF(p##2, (b) + 2) OSF(p##3, (b) + 3) OSF(p##4, (b) + 4) \
	OSF(p##5, (b) + 5) OSF(p##6, (b) + 6) OSF(p##7, (b) + 7) OSF(p##8, (b) + 8) OSF(p##9, (b) + 9)
#define OSF100(p, b) OSF10(p##0, (b) + 0) OSF10(p##1, (b) + 10) OSF10(p##2, (b) + 20) OSF10(p##3, (b) + 30) \
	OSF10(p##4, (b) + 40) OSF10(p##5, (b) + 50) OSF10(p##6, (b) + 60) OSF10(p##7, (b) + 70) OSF10(p##8, (b) + 80) \
	OSF10(p##9, (b) + 90)
#define OSF1000(p, b) OSF100(p##0, (b) + 0) OSF100(p##1, (b) + 100) OSF100(p##2, (b) + 200) OSF100(p##3, (b) + 300) \
	OSF100(p##4, (b) + 400) OSF100(p##5, (b) + 500) OSF100(p##6, (b) + 600) OSF100(p##7, (b) + 700) \
	OSF100(p##8, (b) + 800) OSF100(p##9, (b) + 900)
OSF1000(a, 0) OSF100(b, 1000) OSF100(c, 1100)
#define OST(nome) (IMP)osf_##nome,
#define OST10(p) OST(p##0) OST(p##1) OST(p##2) OST(p##3) OST(p##4) OST(p##5) OST(p##6) OST(p##7) OST(p##8) OST(p##9)
#define OST100(p) OST10(p##0) OST10(p##1) OST10(p##2) OST10(p##3) OST10(p##4) OST10(p##5) OST10(p##6) OST10(p##7) \
	OST10(p##8) OST10(p##9)
#define OST1000(p) OST100(p##0) OST100(p##1) OST100(p##2) OST100(p##3) OST100(p##4) OST100(p##5) OST100(p##6) \
	OST100(p##7) OST100(p##8) OST100(p##9)
static const IMP OS_IMP[OS] = {OST1000(a) OST100(b) OST100(c)};

/* salta un tipo nella codifica di Objective-C; *ok = 0 se non passa in un registro degli interi */
static const char *salta_tipo(const char *t, int *ok)
{
	while (*t == 'r' || *t == 'n' || *t == 'N' || *t == 'o' || *t == 'O' || *t == 'R' || *t == 'V' || *t == 'A')
		t++;
	char c = *t;
	if (!c) { *ok = 0; return t; }
	if (c == '^') { int x = 1; return salta_tipo(t + 1, &x); }
	if (c == '{' || c == '(' || c == '[') {
		*ok = 0;
		int d = 0;
		do {
			if (*t == '{' || *t == '(' || *t == '[') d++;
			else if (*t == '}' || *t == ')' || *t == ']') d--;
			t++;
		} while (*t && d);
		return t;
	}
	if (c == '@') {
		t++;
		if (*t == '?') t++;
		else if (*t == '"') { t++; while (*t && *t != '"') t++; if (*t) t++; }
		return t;
	}
	if (strstr("cCsSiIlLqQB#:*v", (char[]){c, 0}))
		return t + 1;
	*ok = 0;
	return t + 1;
}
static int firma_buona(const char *t)
{
	if (!t) return 0;
	int ok = 1, n = 0;
	t = salta_tipo(t, &ok);
	while (*t >= '0' && *t <= '9') t++;
	while (*t && ok) {
		t = salta_tipo(t, &ok);
		while (*t >= '0' && *t <= '9') t++;
		n++;
	}
	return ok && n >= 2 && n <= 6;
}
static int da_saltare(const char *n)
{
	static const char *const no[] = {"dealloc", ".cxx_destruct", ".cxx_construct", "retain", "release", "autorelease",
		"retainCount", "_tryRetain", "_isDeallocating", "allowsWeakReference", "retainWeakReference", "class",
		"isKindOfClass:", "respondsToSelector:", "conformsToProtocol:", "hash", "isEqual:", "description",
		"debugDescription", "methodSignatureForSelector:", "forwardInvocation:", "forwardingTargetForSelector:",
		"isProxy", "zone", "self"};
	for (unsigned i = 0; i < sizeof no / sizeof *no; i++)
		if (nome_uguale(n, no[i])) return 1;
	return 0;
}
static int e_cp(IMP);
static void conta_metodi_di(Class c)
{
	struct { const char *fname; void *fbase; const char *sname; void *saddr; } noi, lui;
	dladdr((const void *)&conta_metodi_di, &noi);
	unsigned n = 0;
	void **ml = class_copyMethodList(c, &n);
	for (unsigned i = 0; ml && i < n; i++) {
		const char *nome = sel_getName(method_getName(ml[i]));
		IMP imp = method_getImplementation(ml[i]);
		if (!nome || da_saltare(nome) || !firma_buona(method_getTypeEncoding(ml[i])) ||
		    (dladdr((const void *)imp, &lui) && lui.fbase == noi.fbase && !e_cp(imp))) {
			os_saltati++;
			continue;
		}
		if (os_n >= OS) { os_saltati++; continue; }
		int k = os_n;
		os_orig[k] = imp;
		os_classe[k] = class_getName(c);
		os_nome[k] = nome;
		__atomic_store_n(&os_n, k + 1, __ATOMIC_RELEASE);
		method_setImplementation(ml[i], OS_IMP[k]);
	}
	if (ml) free(ml);
	os_classi++;
}
static void conta_metodi(void)
{
	static int metal_fatto, driver_fatto;
	static const char *const METAL[] = {"MTLIOAccelCommandQueue", "MTLIOAccelCommandBuffer", "_MTLCommandQueue",
		"_MTLCommandBuffer"};
	if (!metal_fatto && objc_getClass(METAL[0])) {
		metal_fatto = 1;
		for (unsigned i = 0; i < sizeof METAL / sizeof *METAL; i++) {
			Class c = objc_getClass(METAL[i]);
			if (c) conta_metodi_di(c);
		}
		linea l; l.n = 0; l.b[0] = 0;
		ag(&l, "composizione: metodi di Metal contati a "); agn(&l, secondi); ag(&l, " s: "); agn(&l, (uint64_t)os_n);
		manda(&l);
	}
	if (driver_fatto)
		return;
	for (unsigned i = 0; i < _dyld_image_count(); i++) {
		const char *p = _dyld_get_image_name(i);
		if (!p || !strstr(p, "MTLDriver"))
			continue;
		unsigned nc = 0;
		const char **nomi = objc_copyClassNamesForImage(p, &nc);
		int prima = os_n;
		for (unsigned j = 0; nomi && j < nc; j++)
			if (inizia_con(nomi[j], "MTLIGAccel")) {
				Class c = objc_getClass(nomi[j]);
				if (c) conta_metodi_di(c);
			}
		if (nomi) free(nomi);
		driver_fatto = 1;
		linea l; l.n = 0; l.b[0] = 0;
		ag(&l, "composizione: metodi del driver Intel contati a "); agn(&l, secondi); ag(&l, " s: ");
		agn(&l, (uint64_t)(os_n - prima)); ag(&l, " (in tutto "); agn(&l, (uint64_t)os_n); ag(&l, " metodi di ");
		agn(&l, (uint64_t)os_classi); ag(&l, " classi, saltati "); agn(&l, (uint64_t)os_saltati); ag(&l, ")");
		manda(&l);
	}
}
static void riassunto_metodi(void)
{
	static unsigned scelto[OS];
	int n = __atomic_load_n(&os_n, __ATOMIC_ACQUIRE);
	unsigned nuove_tot = 0, metodi = 0;
	for (int i = 0; i < n; i++) {
		scelto[i] = os_conta[i] - os_visti[i];
		if (scelto[i]) { nuove_tot += scelto[i]; metodi++; }
	}
	linea l; l.n = 0; l.b[0] = 0;
	ag(&l, "ObjC a "); agn(&l, secondi); ag(&l, " s: "); agn(&l, nuove_tot); ag(&l, " chiamate nuove in ");
	agn(&l, metodi); ag(&l, " metodi; i più chiamati, nuove(totale, prima a s):");
	manda(&l);
	ag(&l, " ");
	for (int r = 0; r < 40; r++) {
		int best = -1;
		for (int i = 0; i < n; i++)
			if (scelto[i] && (best < 0 || scelto[i] > scelto[best])) best = i;
		if (best < 0) break;
		if (l.n > sizeof l.b - 100) { manda(&l); ag(&l, " "); }
		ag(&l, " -["); ag(&l, os_classe[best]); ag(&l, " "); ag(&l, os_nome[best]); ag(&l, "] ");
		agn(&l, scelto[best]); ag(&l, "("); agn(&l, os_conta[best]); ag(&l, ", "); agn(&l, os_primo[best]); ag(&l, ")");
		scelto[best] = 0;
	}
	if (l.n > 1) manda(&l);
	for (int i = 0; i < n; i++) os_visti[i] = os_conta[i];
	/* trappole di IOKit */
	l.n = 0; l.b[0] = 0;
	for (int k = 0; k < n_tipi; k++)
		for (int t = 0; t < TRAPPE; t++)
			if (trappe_n[k][t] != trappe_visti[k][t]) {
				if (!l.n) ag(&l, "IOConnectTrap nuove(totale):");
				if (l.n > sizeof l.b - 60) { manda(&l); ag(&l, "  ..."); }
				ag(&l, " "); ag(&l, tipi[k].classe); ag(&l, " tipo "); agn(&l, tipi[k].tipo); ag(&l, " indice ");
				agn(&l, (uint64_t)t); ag(&l, " x"); agn(&l, trappe_n[k][t] - trappe_visti[k][t]); ag(&l, "(");
				agn(&l, trappe_n[k][t]); ag(&l, ")");
				trappe_visti[k][t] = trappe_n[k][t];
			}
	if (trappe_ignote) { if (!l.n) ag(&l, "IOConnectTrap:"); ag(&l, " su connessioni non aperte qui "); agn(&l, trappe_ignote); }
	if (l.n) manda(&l);
}

/* ---- Capacità (HML_METAL_CAPACITA=1, metal=si-ca con hml_cap=1) -------------------------------------------------
 * Le domande che WindowServer (Core Animation, SkyLight, CoreDisplay) fa al dispositivo Metal, con la risposta:
 *  - ogni metodo d'istanza delle classi del dispositivo (dalla classe vera fino a NSObject esclusa: MTLIGAccelDevice,
 *    MTLIOAccelDevice, _MTLDevice) con argomenti solo interi o puntatori (al più 4) e un ritorno che non sia void,
 *    avvolto (un posto per metodo); per ogni metodo le prime risposte diverse (argomenti, risposta, chiamante per nome),
 *    poi solo il numero delle chiamate;
 *  - respondsToSelector: sul dispositivo (selettore, risposta, chiamante), la prima volta per selettore.
 * Le classi di Metal si avvolgono appena esistono (thread della traccia); quella del driver appena un init... di una
 * classe già avvolta restituisce il dispositivo, cioè prima che chiunque altro lo riceva. Solo nomi e numeri. */
#define CP 1600
#define CPV 6
static IMP cp_orig[CP];
static const char *cp_classe[CP], *cp_nome[CP];
static char cp_ritorno[CP];
static unsigned char cp_arg[CP];
static unsigned cp_conta[CP], cp_visti[CP], cp_primo[CP], cp_nv[CP];
static struct { uint64_t a1, a2, v; } cp_valori[CP][CPV];
static int cp_n, cp_saltati;
static unsigned cp_righe;
static volatile int chiave_cp, chiave_cp_agg;
static void cp_nota(int k, uint64_t a1, uint64_t a2, u128 r, void *ra);
/* HML_METAL_FINTA=sel/arg/valore,...: solo per le prove, la risposta di un metodo del dispositivo sostituita (arg «-» =
   qualunque primo argomento; numeri decimali o 0x...). La riga della capacità dice la risposta vera e quella finta. */
#define FINTE 16
static struct { char sel[96]; int con_arg; uint64_t arg, val; } finte[FINTE];
static int n_finte;
static signed char cp_finta[CP]; /* -1 nessuna, altrimenti l'indice in finte */
static unsigned cp_finte_date;
static uint64_t numero_di(const char *t, const char *fine)
{
	uint64_t v = 0;
	int base = 10;
	if (t + 1 < fine && t[0] == '0' && (t[1] == 'x' || t[1] == 'X')) { base = 16; t += 2; }
	for (; t < fine; t++) {
		int d = *t >= '0' && *t <= '9' ? *t - '0' : *t >= 'a' && *t <= 'f' ? *t - 'a' + 10 :
			*t >= 'A' && *t <= 'F' ? *t - 'A' + 10 : -1;
		if (d < 0 || d >= base) break;
		v = v * (uint64_t)base + (uint64_t)d;
	}
	return v;
}
static void leggi_finte(const char *e)
{
	while (e && *e && n_finte < FINTE) {
		const char *fine = e;
		while (*fine && *fine != ',') fine++;
		const char *b1 = e, *b2;
		while (b1 < fine && *b1 != '/') b1++;
		b2 = b1 < fine ? b1 + 1 : fine;
		while (b2 < fine && *b2 != '/') b2++;
		if (b1 < fine && b2 < fine && (size_t)(b1 - e) < sizeof finte[0].sel) {
			memcpy(finte[n_finte].sel, e, (size_t)(b1 - e));
			finte[n_finte].sel[b1 - e] = 0;
			finte[n_finte].con_arg = !(b1[1] == '-' && b1 + 2 == b2);
			finte[n_finte].arg = numero_di(b1 + 1, b2);
			finte[n_finte].val = numero_di(b2 + 1, fine);
			n_finte++;
		}
		e = *fine ? fine + 1 : fine;
	}
}
__attribute__((noinline)) static u128 cp_cambia(int k, uint64_t a1, u128 r)
{
	int f = cp_finta[k];
	for (; f < n_finte; f++) {
		if (!nome_uguale(finte[f].sel, cp_nome[k])) continue;
		if (finte[f].con_arg && finte[f].arg != a1) continue;
		__atomic_fetch_add(&cp_finte_date, 1, __ATOMIC_RELAXED);
		return (u128)finte[f].val;
	}
	return r;
}
#define CPF(nome, i) \
	static u128 cpf_##nome(uint64_t a, uint64_t b, uint64_t c, uint64_t d, uint64_t e, uint64_t f) \
	{ \
		u128 r = ((f6)cp_orig[i])(a, b, c, d, e, f); \
		cp_nota(i, c, d, r, __builtin_return_address(0)); \
		return cp_finta[i] >= 0 ? cp_cambia(i, c, r) : r; \
	}
#define CPF10(p, b) CPF(p##0, (b) + 0) CPF(p##1, (b) + 1) CPF(p##2, (b) + 2) CPF(p##3, (b) + 3) CPF(p##4, (b) + 4) \
	CPF(p##5, (b) + 5) CPF(p##6, (b) + 6) CPF(p##7, (b) + 7) CPF(p##8, (b) + 8) CPF(p##9, (b) + 9)
#define CPF100(p, b) CPF10(p##0, (b) + 0) CPF10(p##1, (b) + 10) CPF10(p##2, (b) + 20) CPF10(p##3, (b) + 30) \
	CPF10(p##4, (b) + 40) CPF10(p##5, (b) + 50) CPF10(p##6, (b) + 60) CPF10(p##7, (b) + 70) CPF10(p##8, (b) + 80) \
	CPF10(p##9, (b) + 90)
CPF100(a0, 0) CPF100(a1, 100) CPF100(a2, 200) CPF100(a3, 300) CPF100(a4, 400) CPF100(a5, 500) CPF100(a6, 600)
CPF100(a7, 700) CPF100(a8, 800) CPF100(a9, 900) CPF100(b0, 1000) CPF100(b1, 1100) CPF100(b2, 1200) CPF100(b3, 1300)
CPF100(b4, 1400) CPF100(b5, 1500)
#define CPT(nome) (IMP)cpf_##nome,
#define CPT10(p) CPT(p##0) CPT(p##1) CPT(p##2) CPT(p##3) CPT(p##4) CPT(p##5) CPT(p##6) CPT(p##7) CPT(p##8) CPT(p##9)
#define CPT100(p) CPT10(p##0) CPT10(p##1) CPT10(p##2) CPT10(p##3) CPT10(p##4) CPT10(p##5) CPT10(p##6) CPT10(p##7) \
	CPT10(p##8) CPT10(p##9)
static const IMP CP_IMP[CP] = {CPT100(a0) CPT100(a1) CPT100(a2) CPT100(a3) CPT100(a4) CPT100(a5) CPT100(a6) CPT100(a7)
			       CPT100(a8) CPT100(a9) CPT100(b0) CPT100(b1) CPT100(b2) CPT100(b3) CPT100(b4) CPT100(b5)};
static int e_cp(IMP imp)
{
	for (int i = 0; i < CP; i++)
		if (CP_IMP[i] == imp) return 1;
	return 0;
}
static int e_os(IMP imp)
{
	for (int i = 0; i < OS; i++)
		if (OS_IMP[i] == imp) return 1;
	return 0;
}
static void cp_aggancia_da(Class c);
/* le righe della capacità vanno in una coda e le scrive il thread della traccia, aspettando la console se è piena (una
   raffica di centinaia di righe alla nascita del dispositivo, con la console non bloccante, andrebbe in parte persa) */
#define CPQ 1700
static char cp_coda[CPQ][448];
static unsigned cp_messe, cp_scritte, cp_perse;
static void cp_metti(linea *l)
{
	blocca(&chiave_cp);
	if (cp_messe - cp_scritte < CPQ) {
		char *d = cp_coda[cp_messe % CPQ];
		memcpy(d, l->b, l->n + 1);
		cp_messe++;
	} else
		cp_perse++;
	sblocca(&chiave_cp);
	l->n = 0;
	l->b[0] = 0;
}
static void cp_svuota(void)
{
	for (;;) {
		blocca(&chiave_cp);
		if (cp_scritte == cp_messe) { sblocca(&chiave_cp); break; }
		char riga[520];
		size_t n = 0;
		const char *parti[] = {"HMLMetal[", getprogname(), "]: traccia ", cp_coda[cp_scritte % CPQ], "\n"};
		for (int i = 0; i < 5; i++)
			for (const char *t = parti[i]; t && *t && n < sizeof riga - 2; t++) riga[n++] = *t;
		if (riga[n - 1] != '\n') riga[n++] = '\n';
		cp_scritte++;
		sblocca(&chiave_cp);
		if (fd_console < 0) scrivi("traccia ", "capacità: console aperta", "");
		int prove = 0;
		while (write(fd_console, riga, n) < 0 && *__error() == 35 && prove++ < 200)
			usleep(20000);
	}
	if (cp_perse) {
		linea l; l.n = 0; l.b[0] = 0;
		ag(&l, "capacità: righe perse (coda piena) "); agn(&l, cp_perse);
		cp_metti(&l);
		cp_perse = 0;
	}
}
static char id_modello[64], id_board[64];
static int id_finto;
#define IDN 160
static char id_visti[IDN][72];
static int id_n;
static void id_nota(const char *cosa, const char *nome, const char *esito, void *ra)
{
	char chiave[72];
	size_t j = 0;
	for (const char *t = cosa; *t && j < 20; t++) chiave[j++] = *t;
	chiave[j++] = '|';
	for (const char *t = nome ? nome : "?"; *t && j < sizeof chiave - 1; t++) chiave[j++] = *t;
	chiave[j] = 0;
	int nuovo = 0;
	blocca(&chiave_cp);
	int c = 0;
	for (int i = 0; i < id_n && !c; i++) c = nome_uguale(id_visti[i], chiave);
	if (!c && id_n < IDN) { memcpy(id_visti[id_n++], chiave, j + 1); nuovo = 1; }
	sblocca(&chiave_cp);
	if (!nuovo)
		return;
	linea l; l.n = 0; l.b[0] = 0;
	ag(&l, "capacità identità: "); ag(&l, cosa); ag(&l, " "); ag(&l, nome ? nome : "?"); ag(&l, ": "); ag(&l, esito);
	ag(&l, " (a "); agn(&l, secondi); ag(&l, " s; chiamante ");
	simbolo(&l, (uint64_t)(uintptr_t_)ra);
	ag(&l, ")");
	cp_metti(&l);
}
static void id_leggi(const char *e)
{
	if (!e || !*e) return;
	size_t i = 0, j = 0;
	while (e[i] && e[i] != ':' && i < sizeof id_modello - 1) { id_modello[i] = e[i]; i++; }
	id_modello[i] = 0;
	if (e[i] == ':') i++;
	while (e[i] && j < sizeof id_board - 1) id_board[j++] = e[i++];
	id_board[j] = 0;
	id_finto = id_modello[0] != 0;
}
static int id_finto_sysctl(const char *nome, void *old, size_t *oldn, int r)
{
	if (!id_finto || r != 0 || !oldn || !(nome_uguale(nome, "hw.model") || nome_uguale(nome, "hw.product")))
		return 0;
	size_t l = strlen(id_modello) + 1;
	if (old && *oldn >= l) memcpy(old, id_modello, l);
	*oldn = l;
	return 1;
}
typedef void *(*fdati)(void *, const unsigned char *, long);
static void *id_finta_proprieta(unsigned int e, void *k, void *v)
{
	if (!id_finto || !k)
		return v;
	char kb[64];
	const char *t = testo_cf(k, kb, sizeof kb);
	int board = nome_uguale(t, "board-id") && !v && id_board[0];
	int modello = 0;
	if (nome_uguale(t, "model") && v) {
		char cl[128];
		cl[0] = 0;
		IOObjectGetClass(e, cl);
		modello = strstr(cl, "PlatformExpert") != 0;
	}
	if (!board && !modello)
		return v;
	static fdati CFDataCreate;
	if (!CFDataCreate) CFDataCreate = (fdati)dlsym(RTLD_DEFAULT, "CFDataCreate");
	if (!CFDataCreate) return v;
	const char *val = board ? id_board : id_modello;
	return CFDataCreate(0, (const unsigned char *)val, (long)strlen(val) + 1);
}
static void cp_nota(int k, uint64_t a1, uint64_t a2, u128 r, void *ra)
{
	unsigned n = __atomic_fetch_add(&cp_conta[k], 1, __ATOMIC_RELAXED);
	if (!n) cp_primo[k] = secondi;
	uint64_t v = (uint64_t)r;
	char t = cp_ritorno[k];
	if (t == 'c' || t == 'C' || t == 'B') v &= 0xff;
	else if (t == 's' || t == 'S') v &= 0xffff;
	else if (t == 'i' || t == 'I') v &= 0xffffffffu;
	else if (t == '@' || t == '#') v = v ? (uint64_t)(uintptr_t_)object_getClass((id)(uintptr_t_)v) : 0;
	else if (t == '^' || t == '*' || t == ':') v = v != 0;
	if (cp_arg[k] < 1) a1 = 0;
	if (cp_arg[k] < 2) a2 = 0;
	int nuovo = 0;
	blocca(&chiave_cp);
	unsigned nv = cp_nv[k];
	int c = 0;
	for (unsigned i = 0; i < nv && i < CPV; i++)
		c |= cp_valori[k][i].a1 == a1 && cp_valori[k][i].a2 == a2 && cp_valori[k][i].v == v;
	if (!c && nv < CPV) {
		cp_valori[k][nv].a1 = a1; cp_valori[k][nv].a2 = a2; cp_valori[k][nv].v = v;
		cp_nv[k] = nv + 1;
		nuovo = cp_righe < 1500;
		if (nuovo) cp_righe++;
	}
	sblocca(&chiave_cp);
	/* il dispositivo appena creato da un init... di una classe già avvolta: si avvolge la sua classe (il driver) */
	if (t == '@' && v && inizia_con(cp_nome[k], "init"))
		cp_aggancia_da((Class)(uintptr_t_)v);
	if (!nuovo)
		return;
	linea l; l.n = 0; l.b[0] = 0;
	ag(&l, "capacità -["); ag(&l, cp_classe[k]); ag(&l, " "); ag(&l, cp_nome[k]); ag(&l, "]");
	if (cp_arg[k]) {
		ag(&l, "("); agx(&l, a1);
		if (cp_arg[k] > 1) { ag(&l, ", "); agx(&l, a2); }
		if (cp_arg[k] > 2) ag(&l, ", ...");
		ag(&l, ")");
	}
	ag(&l, " = ");
	if (t == '@' || t == '#') {
		if (!v) ag(&l, "nil");
		else {
			const char *cn = class_getName((Class)(uintptr_t_)v);
			ag(&l, "oggetto "); ag(&l, cn);
			if (cn && strstr(cn, "String") && (uint64_t)r) {
				char breve[64];
				const char *s = testo_ns((id)(uintptr_t_)(uint64_t)r);
				size_t j = 0;
				for (; s && s[j] && j < sizeof breve - 1; j++) breve[j] = s[j];
				breve[j] = 0;
				ag(&l, " \""); ag(&l, breve); ag(&l, "\"");
			}
		}
	} else if (t == '^' || t == '*' || t == ':')
		ag(&l, v ? "non nullo" : "NULLO");
	else
		agx(&l, v);
	if (cp_finta[k] >= 0) {
		u128 f = cp_cambia(k, a1, r);
		if (f != r) { ag(&l, " -> FINTA "); agx(&l, (uint64_t)f); }
	}
	ag(&l, " (a "); agn(&l, secondi); ag(&l, " s, n. "); agn(&l, n + 1); ag(&l, "; chiamante ");
	simbolo(&l, (uint64_t)(uintptr_t_)ra);
	ag(&l, ")");
	cp_metti(&l);
}
/* respondsToSelector: del dispositivo */
#define RSN 600
static SEL rs_visti[RSN];
static int rs_n;
static IMP rs_super;
static Class rs_classe;
static signed char rs_imp(id self, SEL s, SEL q)
{
	signed char r = ((signed char (*)(id, SEL, SEL))rs_super)(self, s, q);
	int nuovo = 0;
	blocca(&chiave_cp);
	int c = 0;
	for (int i = 0; i < rs_n; i++) c |= rs_visti[i] == q;
	if (!c && rs_n < RSN) { rs_visti[rs_n++] = q; nuovo = cp_righe < 1500; if (nuovo) cp_righe++; }
	sblocca(&chiave_cp);
	if (nuovo) {
		linea l; l.n = 0; l.b[0] = 0;
		ag(&l, "capacità risponde a "); ag(&l, q ? sel_getName(q) : "(nullo)"); ag(&l, "? ");
		ag(&l, r ? "sì" : "no"); ag(&l, " ("); ag(&l, class_getName(object_getClass(self))); ag(&l, ", a ");
		agn(&l, secondi); ag(&l, " s; chiamante ");
		simbolo(&l, (uint64_t)(uintptr_t_)__builtin_return_address(0));
		ag(&l, ")");
		cp_metti(&l);
	}
	return r;
}
#define CPCL 16
static Class cp_fatte[CPCL];
static int cp_nfatte;
static void cp_avvolgi_classe(Class c)
{
	struct { const char *fname; void *fbase; const char *sname; void *saddr; } noi, lui;
	dladdr((const void *)&cp_avvolgi_classe, &noi);
	unsigned n = 0, fatti = 0, prima = (unsigned)cp_saltati;
	void **ml = class_copyMethodList(c, &n);
	for (unsigned i = 0; ml && i < n; i++) {
		const char *nome = sel_getName(method_getName(ml[i]));
		const char *t = method_getTypeEncoding(ml[i]);
		IMP imp = method_getImplementation(ml[i]);
		const char *p = t;
		while (p && (*p == 'r' || *p == 'n' || *p == 'N' || *p == 'o' || *p == 'O' || *p == 'R' || *p == 'V' || *p == 'A')) p++;
		if (!nome || da_saltare(nome) || !firma_buona(t) || *p == 'v' || e_cp(imp) ||
		    (dladdr((const void *)imp, &lui) && lui.fbase == noi.fbase && !e_os(imp))) {
			cp_saltati++;
			continue;
		}
		if (cp_n >= CP) { cp_saltati++; continue; }
		int k = cp_n;
		cp_orig[k] = imp;
		cp_classe[k] = class_getName(c);
		cp_nome[k] = nome;
		/* ritorno (primo carattere dopo i qualificatori) e numero degli argomenti dopo self e _cmd */
		cp_ritorno[k] = *p;
		unsigned due = 0;
		for (const char *q = nome; *q; q++) due += *q == ':';
		cp_arg[k] = (unsigned char)due;
		cp_finta[k] = -1;
		for (int f = 0; f < n_finte; f++)
			if (nome_uguale(finte[f].sel, nome) && strstr("cCsSiIlLqQB", (char[]){*p, 0})) { cp_finta[k] = (signed char)f; break; }
		if (cp_finta[k] >= 0) {
			linea lf; lf.n = 0; lf.b[0] = 0;
			ag(&lf, "capacità: risposta FINTA per -["); ag(&lf, class_getName(c)); ag(&lf, " "); ag(&lf, nome); ag(&lf, "]");
			cp_metti(&lf);
		}
		__atomic_store_n(&cp_n, k + 1, __ATOMIC_RELEASE);
		method_setImplementation(ml[i], CP_IMP[k]);
		fatti++;
	}
	if (ml) free(ml);
	linea l; l.n = 0; l.b[0] = 0;
	ag(&l, "capacità: avvolti "); agn(&l, fatti); ag(&l, " metodi di "); ag(&l, class_getName(c)); ag(&l, " (saltati ");
	agn(&l, (uint64_t)cp_saltati - prima); ag(&l, ") a "); agn(&l, secondi); ag(&l, " s");
	cp_metti(&l);
}
static void cp_aggancia_da(Class c)
{
	if (!capacita || !c)
		return;
	blocca(&chiave_cp_agg);
	Class vera = c;
	for (; c; c = class_getSuperclass(c)) {
		const char *n = class_getName(c);
		if (!n || nome_uguale(n, "NSObject"))
			break;
		int gia = 0;
		for (int i = 0; i < cp_nfatte; i++) gia |= cp_fatte[i] == c;
		if (gia || cp_nfatte >= CPCL)
			continue;
		cp_fatte[cp_nfatte++] = c;
		cp_avvolgi_classe(c);
	}
	/* respondsToSelector: sulla classe del driver (la prima che non è di Metal) */
	const char *nv = class_getName(vera);
	if (!rs_classe && nv && inizia_con(nv, "MTLIG")) {
		SEL s = sel_registerName("respondsToSelector:");
		void *mio = 0;
		unsigned n = 0;
		void **ml = class_copyMethodList(vera, &n);
		for (unsigned i = 0; ml && i < n; i++)
			if (method_getName(ml[i]) == s) mio = ml[i];
		if (ml) free(ml);
		if (mio) {
			rs_super = method_getImplementation(mio);
			method_setImplementation(mio, (IMP)rs_imp);
		} else {
			void *su = class_getInstanceMethod(class_getSuperclass(vera), s);
			rs_super = su ? method_getImplementation(su) : 0;
			if (rs_super) class_addMethod(vera, s, (IMP)rs_imp, "c24@0:8:16");
		}
		rs_classe = vera;
		{ linea l; l.n = 0; l.b[0] = 0; ag(&l, "capacità: respondsToSelector: avvolto su "); ag(&l, nv); cp_metti(&l); }
	}
	sblocca(&chiave_cp_agg);
}
static void cp_cerca(void)
{
	static const char *const CLASSI[] = {"MTLIOAccelDevice", "MTLIGAccelDevice"};
	for (unsigned i = 0; i < sizeof CLASSI / sizeof *CLASSI; i++) {
		Class c = objc_getClass(CLASSI[i]);
		if (c) cp_aggancia_da(c);
	}
}
static void cp_riassunto(void)
{
	int n = __atomic_load_n(&cp_n, __ATOMIC_ACQUIRE);
	linea l; l.n = 0; l.b[0] = 0;
	unsigned tot = 0, metodi = 0;
	for (int i = 0; i < n; i++)
		if (cp_conta[i] != cp_visti[i]) { tot += cp_conta[i] - cp_visti[i]; metodi++; }
	ag(&l, "capacità a "); agn(&l, secondi); ag(&l, " s: "); agn(&l, tot); ag(&l, " chiamate nuove in "); agn(&l, metodi);
	ag(&l, " metodi; nuove(totale, prima a s):");
	if (n_finte) { ag(&l, " [risposte finte date: "); agn(&l, cp_finte_date); ag(&l, "]"); }
	cp_metti(&l);
	ag(&l, "capacità  ");
	for (int i = 0; i < n; i++) {
		if (cp_conta[i] == cp_visti[i]) continue;
		if (l.n > sizeof l.b - 100) { cp_metti(&l); ag(&l, "capacità  "); }
		ag(&l, " -["); ag(&l, cp_classe[i]); ag(&l, " "); ag(&l, cp_nome[i]); ag(&l, "] ");
		agn(&l, cp_conta[i] - cp_visti[i]); ag(&l, "("); agn(&l, cp_conta[i]); ag(&l, ", "); agn(&l, cp_primo[i]); ag(&l, ")");
		cp_visti[i] = cp_conta[i];
	}
	if (l.n > 12) cp_metti(&l);
}

/* interi delle variabili d'istanza di un oggetto (per il command buffer più vecchio ancora in attesa) */
extern Ivar *class_copyIvarList(Class, unsigned int *);
extern const char *ivar_getName(Ivar);
extern const char *ivar_getTypeEncoding(Ivar);
static void interi_di(id o, const char *chi)
{
	for (Class c = object_getClass(o); c; c = class_getSuperclass(c)) {
		unsigned n = 0;
		Ivar *iv = class_copyIvarList(c, &n);
		linea l; l.n = 0; l.b[0] = 0;
		ag(&l, chi);
		ag(&l, " ");
		ag(&l, class_getName(c));
		ag(&l, ":");
		int scritti = 0;
		for (unsigned i = 0; iv && i < n; i++) {
			const char *t = ivar_getTypeEncoding(iv[i]);
			if (!t || t[1])
				continue;
			uint64_t v;
			char *p = (char *)o + ivar_getOffset(iv[i]);
			switch (t[0]) {
			case 'c': case 'C': case 'B': v = *(unsigned char *)p; break;
			case 's': case 'S': v = *(unsigned short *)p; break;
			case 'i': case 'I': v = *(unsigned int *)p; break;
			case 'l': case 'L': case 'q': case 'Q': v = *(uint64_t *)p; break;
			default: continue;
			}
			if (l.n > sizeof l.b - 60) { manda(&l); ag(&l, chi); ag(&l, "  ..."); }
			ag(&l, " ");
			ag(&l, ivar_getName(iv[i]));
			ag(&l, "=");
			agx(&l, v);
			scritti++;
		}
		if (scritti)
			manda(&l);
		if (iv)
			free(iv);
		if (nome_uguale(class_getName(c), "NSObject"))
			break;
	}
}

static void riassunto_metal(int sempre)
{
	static unsigned ultimo_m, ultimo_f, ultimo_v;
	static id ultimo_vecchio;
	static int dumps;
	unsigned m = cb_mandati, f = cb_finiti;
	/* il più vecchio ancora in attesa */
	id vecchio = 0;
	unsigned quando = 0, numero_v = 0, in_volo = 0;
	blocca(&chiave_volo);
	for (int i = 0; i < VOLO; i++)
		if (volo[i].cb) {
			in_volo++;
			if (!vecchio || volo[i].numero < numero_v)
				vecchio = volo[i].cb, quando = volo[i].quando, numero_v = volo[i].numero;
		}
	if (vecchio)
		((msg0)objc_msgSend)(vecchio, sel_registerName("retain"));
	sblocca(&chiave_volo);
	if (!sempre && m == ultimo_m && f == ultimo_f && in_volo == ultimo_v && !cb_attese_in_corso) {
		if (vecchio)
			((msg0)objc_msgSend)(vecchio, sel_registerName("release"));
		return;
	}
	ultimo_m = m, ultimo_f = f, ultimo_v = in_volo;
	linea l; l.n = 0; l.b[0] = 0;
	ag(&l, "Metal a "); agn(&l, secondi);
	ag(&l, " s: mandati "); agn(&l, m);
	ag(&l, ", programmati "); agn(&l, cb_programmati);
	ag(&l, ", finiti "); agn(&l, f);
	ag(&l, " (errori "); agn(&l, cb_errori);
	ag(&l, "), in attesa "); agn(&l, in_volo);
	if (cb_fuori) { ag(&l, " (+"); agn(&l, cb_fuori); ag(&l, " fuori tabella)"); }
	if (cb_gia) { ag(&l, "; commit su buffer già mandati "); agn(&l, cb_gia); }
	ag(&l, "; waitUntil* "); agn(&l, cb_attese);
	ag(&l, " (in corso "); agn(&l, cb_attese_in_corso);
	ag(&l, "); eventi: segnali "); agn(&l, ev_segnali);
	ag(&l, " (ultimo "); agn(&l, ev_ultimo_segnale);
	ag(&l, "), attese "); agn(&l, ev_attese);
	ag(&l, " (ultima "); agn(&l, ev_ultima_attesa);
	ag(&l, ")");
	for (int k = 0; k < gs_n; k++) {
		ag(&l, "; ");
		ag(&l, gs_nome[k]);
		ag(&l, " ");
		agn(&l, gs_conta[k]);
	}
	manda(&l);
	if (vecchio) {
		unsigned long st = ((msgul)objc_msgSend)(vecchio, sel_registerName("status"));
		id et = ((msg0)objc_msgSend)(vecchio, sel_registerName("label"));
		const char *t = et ? ((msgstr)objc_msgSend)(et, sel_registerName("UTF8String")) : 0;
		ag(&l, "  il più vecchio in attesa: n. "); agn(&l, numero_v);
		ag(&l, ", da "); agn(&l, secondi - quando);
		ag(&l, " s, stato "); agn(&l, st);
		ag(&l, ", classe "); ag(&l, class_getName(object_getClass(vecchio)));
		ag(&l, ", etichetta "); ag(&l, t ? t : "(nessuna)");
		manda(&l);
		/* una volta per buffer (al massimo 4): i suoi interi e quelli della sua coda, se è fermo da 20 s */
		if (vecchio != ultimo_vecchio && secondi - quando >= 20 && dumps < 4) {
			ultimo_vecchio = vecchio;
			dumps++;
			interi_di(vecchio, "  buffer");
			id coda = ((msg0)objc_msgSend)(vecchio, sel_registerName("commandQueue"));
			if (coda)
				interi_di(coda, "  coda");
		}
		((msg0)objc_msgSend)(vecchio, sel_registerName("release"));
	}
}

static void riassunto_iokit(int ogni30)
{
	static unsigned visti[TIPI][NSEL];
	for (int k = 0; k < n_tipi; k++) {
		linea l; l.n = 0; l.b[0] = 0;
		int nuovi = 0, corso = 0;
		if (ogni30) {
			ag(&l, "IOKit ");
			ag(&l, tipi[k].classe);
			ag(&l, " tipo ");
			agn(&l, tipi[k].tipo);
			ag(&l, " (aperti ");
			agn(&l, tipi[k].aperti);
			ag(&l, ", chiusi ");
			agn(&l, tipi[k].chiusi);
			ag(&l, ") selettore x nuove(totale):");
			for (int s = 0; s < NSEL; s++) {
				unsigned c = tipi[k].chiamate[s];
				if (c == visti[k][s])
					continue;
				if (l.n > sizeof l.b - 40) { manda(&l); ag(&l, "  ..."); }
				ag(&l, " ");
				agx(&l, (uint64_t)s);
				ag(&l, "x");
				agn(&l, c - visti[k][s]);
				ag(&l, "(");
				agn(&l, c);
				ag(&l, ")");
				if (tipi[k].errori[s]) {
					ag(&l, "[err ");
					agn(&l, tipi[k].errori[s]);
					ag(&l, " ");
					agx(&l, (uint64_t)(unsigned)tipi[k].ultimo_errore[s]);
					ag(&l, "]");
				}
				if (tipi[k].async[s]) {
					ag(&l, "[async ");
					agn(&l, tipi[k].async[s]);
					ag(&l, "]");
				}
				visti[k][s] = c;
				nuovi++;
			}
			for (int i = 0; composizione && i < GRANDI && grandi[k][i].n; i++) {
				unsigned c = grandi[k][i].n;
				if (c == grandi[k][i].visti)
					continue;
				if (l.n > sizeof l.b - 40) { manda(&l); ag(&l, "  ..."); }
				ag(&l, " [sel ");
				agx(&l, grandi[k][i].sel);
				ag(&l, " x");
				agn(&l, c - grandi[k][i].visti);
				ag(&l, "(");
				agn(&l, c);
				ag(&l, ")");
				if (grandi[k][i].err) { ag(&l, " err "); agn(&l, grandi[k][i].err); }
				ag(&l, "]");
				grandi[k][i].visti = c;
				nuovi++;
			}
			if (nuovi)
				manda(&l);
			l.n = 0;
		}
		for (int s = 0; s < NSEL; s++)
			if (tipi[k].in_corso[s]) {
				if (!corso) {
					ag(&l, "IOKit in corso adesso: ");
					ag(&l, tipi[k].classe);
					ag(&l, " tipo ");
					agn(&l, tipi[k].tipo);
					ag(&l, ":");
				}
				corso++;
				ag(&l, " selettore ");
				agx(&l, (uint64_t)s);
				ag(&l, " x");
				agn(&l, tipi[k].in_corso[s]);
			}
		if (corso)
			manda(&l);
	}
	if (ogni30 && chiamate_ignote) {
		linea l; l.n = 0; l.b[0] = 0;
		ag(&l, "IOKit chiamate su connessioni non aperte qui: ");
		agn(&l, chiamate_ignote);
		manda(&l);
	}
}

/* ---- Il compilatore degli shader visto da fuori (da WindowServer, senza entrarci) --------------------------
 * Solo con HML_METAL_SONDA=1 (metal=si-compilatore-interno e si-servizio). Ogni 2 s l'elenco dei processi
 * «MTLCompiler...»: quando ne nasce o ne finisce uno, una riga. A 20, 30, 45, 60, 90,
 * 120, 150, 180 s e poi ogni 120 s, per ognuno: stato, padre, utente, tempo di processore, messaggi Mach mandati e
 * ricevuti, chiamate al sistema, thread (nome, stato, tempo) e, dagli argomenti del processo, il percorso
 * dell'eseguibile e le variabili DYLD_*, HML_*, MTL_*, XPC_SERVICE_NAME: così si vede se è vivo, se lavora o aspetta,
 * e se l'ambiente messo nel suo Info.plist gli arriva. Le letture valgono solo per i processi dello stesso utente. */
extern int proc_listallpids(void *, int);
extern unsigned int getuid(void);
extern int proc_pidinfo(int, int, uint64_t, void *, int);
#define SC_MAX 8
static int sc_pid[SC_MAX], sc_n;
static uint32_t u32(const unsigned char *p) { uint32_t v; memcpy(&v, p, 4); return v; }
static uint64_t u64(const unsigned char *p) { uint64_t v; memcpy(&v, p, 8); return v; }
static void sc_dettagli(int pid)
{
	static unsigned char t[232];
	static unsigned char args[16384];
	linea l; l.n = 0; l.b[0] = 0;
	ag(&l, "compilatore "); agn(&l, (uint64_t)pid);
	/* PROC_PIDT_SHORTBSDINFO (si legge per tutti): padre, stato, utente; e il percorso */
	unsigned char sb[64];
	static char via[4096];
	if (proc_pidinfo(pid, 13 /* PROC_PIDT_SHORTBSDINFO */, 0, sb, sizeof sb) == (int)sizeof sb) {
		ag(&l, ": padre "); agn(&l, u32(sb + 4)); ag(&l, ", stato "); agn(&l, u32(sb + 12));
		ag(&l, ", utente "); agn(&l, u32(sb + 36)); ag(&l, " (WindowServer "); agn(&l, (uint64_t)getuid()); ag(&l, ")");
	}
	if (proc_pidinfo(pid, 11 /* PROC_PIDPATHINFO */, 0, via, sizeof via) > 0) { via[sizeof via - 1] = 0; ag(&l, ", "); ag(&l, via); }
	manda(&l);
	ag(&l, "compilatore "); agn(&l, (uint64_t)pid);
	int r = proc_pidinfo(pid, 2 /* PROC_PIDTASKALLINFO */, 0, t, sizeof t);
	if (r != (int)sizeof t) {
		ag(&l, ": informazioni non leggibili ("); agn(&l, (uint64_t)(r < 0 ? 0 : r)); ag(&l, ")");
		manda(&l);
	} else {
		const unsigned char *ti = t + 136;
		static const char *const stati[] = {"?", "nascita", "attivo", "dorme", "fermato", "zombie"};
		uint32_t st = u32(t + 4);
		ag(&l, ": stato "); ag(&l, st < 6 ? stati[st] : "?");
		ag(&l, ", padre "); agn(&l, u32(t + 16));
		ag(&l, ", utente "); agn(&l, u32(t + 20));
		ag(&l, ", tempo utente "); agn(&l, u64(ti + 16) / 1000000); ag(&l, " ms, sistema "); agn(&l, u64(ti + 24) / 1000000);
		ag(&l, " ms; messaggi Mach mandati "); agn(&l, u32(ti + 64)); ag(&l, ", ricevuti "); agn(&l, u32(ti + 68));
		ag(&l, "; chiamate Mach "); agn(&l, u32(ti + 72)); ag(&l, ", Unix "); agn(&l, u32(ti + 76));
		ag(&l, "; cambi di contesto "); agn(&l, u32(ti + 80));
		ag(&l, "; thread "); agn(&l, u32(ti + 84)); ag(&l, " ("); agn(&l, u32(ti + 88)); ag(&l, " in esecuzione)");
		ag(&l, "; memoria "); agn(&l, u64(ti + 8) >> 20); ag(&l, " MB");
		manda(&l);
	}
	/* thread: nome, stato, tempo */
	uint64_t fili[48];
	r = proc_pidinfo(pid, 6 /* PROC_PIDLISTTHREADS */, 0, fili, sizeof fili);
	if (r > 0) {
		static const char *const st[] = {"?", "esegue", "fermato", "aspetta", "aspetta-non-interr", "finito"};
		ag(&l, "  thread:");
		for (int i = 0; i < r / 8; i++) {
			unsigned char th[112];
			if (proc_pidinfo(pid, 5 /* PROC_PIDTHREADINFO */, fili[i], th, sizeof th) != (int)sizeof th)
				continue;
			if (l.n > sizeof l.b - 90) { manda(&l); ag(&l, "  thread:"); }
			th[111] = 0;
			uint32_t rs = u32(th + 24);
			ag(&l, " ["); ag(&l, th[48] ? (const char *)th + 48 : "-"); ag(&l, "] ");
			ag(&l, rs < 6 ? st[rs] : "?"); ag(&l, " ");
			agn(&l, (u64(th) + u64(th + 8)) / 1000000); ag(&l, " ms;");
		}
		manda(&l);
	} else {
		ag(&l, "  thread: non leggibili"); manda(&l);
	}
	/* argomenti e ambiente (KERN_PROCARGS2) */
	int mib[3] = {1 /* CTL_KERN */, 49 /* KERN_PROCARGS2 */, pid};
	size_t n = sizeof args;
	if (sysctl(mib, 3, args, &n, 0, 0) != 0 || n < 8) {
		ag(&l, "  ambiente: non leggibile"); manda(&l);
		return;
	}
	args[n - 1] = 0;
	int argc = (int)u32(args);
	size_t p = 4;
	ag(&l, "  eseguibile "); ag(&l, (const char *)args + p);
	p += strlen((const char *)args + p);
	while (p < n && !args[p]) p++;
	ag(&l, "; argv:");
	for (int a = 0; a < argc && p < n; a++) {
		ag(&l, " "); ag(&l, (const char *)args + p);
		p += strlen((const char *)args + p) + 1;
	}
	manda(&l);
	ag(&l, "  ambiente:");
	int trovate = 0;
	while (p < n) {
		const char *e = (const char *)args + p;
		size_t le = strlen(e);
		if (!le) { p++; continue; }
		if ((e[0] == 'D' && e[1] == 'Y' && e[2] == 'L' && e[3] == 'D' && e[4] == '_') ||
		    (e[0] == 'H' && e[1] == 'M' && e[2] == 'L' && e[3] == '_') ||
		    (e[0] == 'M' && e[1] == 'T' && e[2] == 'L' && e[3] == '_') || strstr(e, "XPC_SERVICE_NAME=") == e) {
			if (l.n > sizeof l.b - 100) { manda(&l); ag(&l, "  ambiente:"); }
			ag(&l, " "); ag(&l, e);
			trovate++;
		}
		p += le + 1;
	}
	if (!trovate) ag(&l, " nessuna variabile DYLD_/HML_/MTL_/XPC_SERVICE_NAME");
	manda(&l);
}
static void sonda_compilatore(void)
{
	static int pids[4096];
	int n = proc_listallpids(pids, sizeof pids);
	if (n <= 0)
		return;
	if (n > 4096) n = 4096;
	int visti[SC_MAX], nv = 0;
	for (int i = 0; i < n && nv < SC_MAX; i++) {
		static char via[4096];
		/* PROC_PIDPATHINFO: si legge anche per i processi di un altro utente (proc_name no) */
		if (pids[i] <= 0 || proc_pidinfo(pids[i], 11 /* PROC_PIDPATHINFO */, 0, via, sizeof via) <= 0)
			continue;
		via[sizeof via - 1] = 0;
		if (strstr(via, "/MTLCompiler"))
			visti[nv++] = pids[i];
	}
	linea l; l.n = 0; l.b[0] = 0;
	for (int a = 0; a < sc_n; a++) {
		int c = 0;
		for (int b = 0; b < nv; b++) c |= sc_pid[a] == visti[b];
		if (!c) { ag(&l, "compilatore "); agn(&l, (uint64_t)sc_pid[a]); ag(&l, " finito a "); agn(&l, secondi); ag(&l, " s"); manda(&l); }
	}
	int dettagli = secondi == 20 || secondi == 30 || secondi == 45 || secondi == 60 || secondi == 90 ||
		       secondi == 120 || secondi == 150 || secondi == 180 || (secondi > 180 && secondi % 120 == 0);
	for (int b = 0; b < nv; b++) {
		int c = 0;
		for (int a = 0; a < sc_n; a++) c |= sc_pid[a] == visti[b];
		if (!c) { ag(&l, "compilatore "); agn(&l, (uint64_t)visti[b]); ag(&l, " nato (visto a "); agn(&l, secondi); ag(&l, " s)"); manda(&l); }
		if (!c || dettagli)
			sc_dettagli(visti[b]);
	}
	if (dettagli && !nv) { ag(&l, "compilatore: nessun processo a "); agn(&l, secondi); ag(&l, " s"); manda(&l); }
	memcpy(sc_pid, visti, sizeof visti);
	sc_n = nv;
}

/* creazioni di librerie e pipeline (trappole su MTLIGAccelDevice): riuscite/fallite/in corso; asincrone: chiamate */
static void riassunto_pipeline(int sempre)
{
	static unsigned ultimo;
	unsigned somma = 0;
	for (int k = 0; k < trap_n; k++)
		somma += trap_ok[k] * 7 + trap_ko[k] * 3 + trap_corso[k];
	if (!trap_n || (!sempre && somma == ultimo))
		return;
	ultimo = somma;
	linea l; l.n = 0; l.b[0] = 0;
	ag(&l, "pipeline a "); agn(&l, secondi); ag(&l, " s (riuscite/fallite/in corso):");
	int vuoto = 1;
	for (int k = 0; k < trap_n; k++) {
		if (!trap_ok[k] && !trap_ko[k] && !trap_corso[k])
			continue;
		vuoto = 0;
		ag(&l, " "); ag(&l, trap_breve[k] ? trap_breve[k] : "?"); ag(&l, " ");
		if (strstr(trap_breve[k] ? trap_breve[k] : "", "asinc")) {
			agn(&l, trap_ok[k]); ag(&l, " chiamate;");
			continue;
		}
		agn(&l, trap_ok[k]); ag(&l, "/"); agn(&l, trap_ko[k]); ag(&l, "/"); agn(&l, trap_corso[k]); ag(&l, ";");
	}
	if (vuoto)
		ag(&l, " nessuna chiamata");
	manda(&l);
}

static void pf_ogni_secondo(void); /* preferenze.c */
static void *filo_traccia(void *x)
{
	(void)x;
	linea l; l.n = 0; l.b[0] = 0;
	ag(&l, "attiva (processo ");
	agn(&l, (uint64_t)getpid());
	ag(&l, ")");
	manda(&l);
	for (;;) {
		sleep(1);
		secondi++;
		pf_ogni_secondo();
		if (secondi < 180 || secondi % 10 == 0) {
			if (capacita)
				cp_cerca();
			aggancia_metal();
			if (composizione)
				conta_metodi();
		}
		if (capacita && (secondi == 30 || secondi == 60 || secondi == 120 || secondi == 180 || secondi == 300 ||
				 secondi == 600 || secondi == 1200))
			cp_riassunto();
		if (capacita)
			cp_svuota();
		if (composizione && (secondi == 60 || secondi == 300))
			figli_acceleratore();
		if (composizione && secondi % 30 == 0)
			riassunto_metodi();
		if (servizio ? (secondi == 15 || secondi == 40 || secondi == 90 || secondi == 200 || secondi == 400)
			     : (secondi == 45 || secondi == 150 || secondi == 300 || secondi == 600 || secondi == 1200))
			pile();
		if (sonda && secondi % 2 == 0)
			sonda_compilatore();
		if (secondi % 10 == 0) {
			riassunto_metal(secondi % 60 == 0);
			riassunto_iokit(secondi % 30 == 0);
			riassunto_pipeline(secondi % 60 == 0);
		}
	}
	return 0;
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
INTERPONI(my_IOServiceClose, IOServiceClose)
INTERPONI(my_IOConnectCallAsyncMethod, IOConnectCallAsyncMethod)
INTERPONI(my_IOConnectCallAsyncScalarMethod, IOConnectCallAsyncScalarMethod)
INTERPONI(my_IOConnectCallAsyncStructMethod, IOConnectCallAsyncStructMethod)
INTERPONI(my_IOConnectMapMemory64, IOConnectMapMemory64)
INTERPONI(my_IOConnectSetNotificationPort, IOConnectSetNotificationPort)
INTERPONI(my_IOConnectTrap0, IOConnectTrap0)
INTERPONI(my_IOConnectTrap1, IOConnectTrap1)
INTERPONI(my_IOConnectTrap2, IOConnectTrap2)
INTERPONI(my_IOConnectTrap3, IOConnectTrap3)
INTERPONI(my_IOConnectTrap4, IOConnectTrap4)
INTERPONI(my_IOConnectTrap5, IOConnectTrap5)
INTERPONI(my_IOConnectTrap6, IOConnectTrap6)

#include "preferenze.c" /* metal=si-sw con hml_pref=1: preferenze lette e stato di CoreDisplay (A18) */
#include "texture.c" /* F41d: texture chieste al driver Intel (registro) e ripiego, spenti di base */
#include "filtro.c" /* F45d: WindowServer non cade più con il filtro colorInvertDisplayAware (acceso di base) */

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

extern void schermo_avvia(void); /* schermo.c: HML_SCHERMO=1, lo schermo ha l'acceleratore? chi compone? */

__attribute__((constructor)) static void avvio(void)
{
	char t[16];
	const char *nome = getprogname();
	if (nome && inizia_con(nome, "MTLCompilerService")) {
		char b1[12];
		scrivi("adattatore caricato nel compilatore degli shader, processo ", numero(getpid(), b1), "");
		scrivi("  eseguibile ", _dyld_get_image_name(0), "");
		int segnali[] = {4, 5, 6, 8, 10, 11, 12};
		for (int i = 0; i < 7; i++)
			signal(segnali[i], caduta);
		righe_ascolto = 0;
		ascolto = 1; /* qui si registra tutto, dall'inizio */
		/* con HML_METAL_TRACCIA anche la traccia leggera (pile dei thread a 15, 40, 90, 200, 400 s) */
		const char *tr = getenv("HML_METAL_TRACCIA");
		if (tr && (tr[0] == '1' || tr[0] == '2')) {
			servizio = traccia = 1;
			char t2[16];
			pthread_create(t2, 0, filo_traccia, 0);
		}
		_dyld_register_func_for_add_image(prova);
		return;
	}
	if (!nome || !nome_uguale(nome, "WindowServer")) {
		_dyld_register_func_for_add_image(prova);
		return;
	}
	fl_installa(); /* prima di tutto: il salto a 0 del filtro 0x71 può arrivare al primo disegno */
	schermo_avvia();
	/* HML_METAL_TRACCIA=1: solo la traccia leggera (metal=si); =2: traccia e diagnosi; assente: solo la diagnosi */
	const char *tr = getenv("HML_METAL_TRACCIA");
	traccia = tr && (tr[0] == '1' || tr[0] == '2');
	const char *so = getenv("HML_METAL_SONDA");
	sonda = so && so[0] == '1';
	const char *co = getenv("HML_METAL_COMPOSIZIONE");
	composizione = traccia && co && co[0] == '1';
	const char *ca = getenv("HML_METAL_CAPACITA");
	capacita = traccia && ca && ca[0] == '1';
	pf_leggi_ambiente();
	if (capacita) {
		leggi_finte(getenv("HML_METAL_FINTA"));
		id_leggi(getenv("HML_METAL_IDENTITA"));
	}
	if (traccia) {
		char t2[16];
		pthread_create(t2, 0, filo_traccia, 0);
	}
	if (!traccia || tr[0] == '2')
		pthread_create(t, 0, diagnosi, 0);
	/* Chiamata subito per ogni libreria già caricata, poi per ogni nuova. */
	_dyld_register_func_for_add_image(prova);
}
