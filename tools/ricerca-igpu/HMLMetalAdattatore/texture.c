/*
 * Incluso da adattatore.c (F41d). Le texture che macOS 27 chiede al driver Metal Intel di Tahoe.
 * Sul NUC8 BE WindowServer cade in CoreDisplay::DisplaySurface::GetMTLTexture (eccezione C++, chiamata da
 * MetalDevice::SurfaceColorFill) e Meteo (anche sul PC con HD 530) in -[MTLTextureDescriptorInternal validateWithDevice:]
 * chiamata dal driver (validateTextureDescriptor). Spento di base: si accende con HML_METAL_TEXTURE (ambiente) oppure
 * con il file /usr/local/hackmate/metal-texture, che contengono parole separate da virgole o spazi:
 *   registro  scrive (una volta per ogni descrittore diverso, i nil sempre, al massimo 120 righe) che texture si
 *             chiedono al driver: formato, tipo, misure, uso, memoria, opzioni, IOSurface (fourcc) e se il driver ha
 *             detto nil; le IOSurface create nel processo (fourcc); i metodi del descrittore di macOS 27 (solo i nomi)
 *   ripiego   prima di chiamare il driver corregge, su una copia del descrittore, le cose che un driver per Intel non può
 *             conoscere (tutte le regole qui sotto), e lo scrive la prima volta per ogni regola. Metal resta acceso.
 *             validazione: per le texture fatte da un MTLBuffer (Meteo: validateTextureDescriptor(desc, buffer, device)
 *             del driver chiama -[MTLTextureDescriptorInternal validateWithDevice:] di macOS 27) la memoria condivisa
 *             si fa vedere come gestita solo durante la validazione, poi si rimette com'era (il buffer resta condiviso)
 *   oppure solo alcune regole: validazione, memoria (senza memoria -> privata; condivisa -> gestita, solo texture senza IOSurface),
 *             uso (toglie i bit d'uso sconosciuti), compressione (con perdita -> senza), formato (formati solo Apple ->
 *             uno con gli stessi byte per punto)
 * Nessun file Apple: solo il runtime Objective-C e i nomi pubblici dei metodi di Metal.
 */
extern long read(int, void *, size_t);
extern uint32_t IOSurfaceGetPixelFormat(void *);
extern void *IOSurfaceCreate(void *);

static int tx_reg, tx_mem, tx_uso, tx_compr, tx_fmt, tx_val, tx_letto;
static __thread int tx_da_buffer; /* dentro newTextureWithDescriptor:offset:bytesPerRow: di un buffer, in questo filo */
static unsigned tx_righe;
#define TX_RIGHE 120

/* ---------- testo senza printf ---------- */
struct tx_buf { char b[400]; unsigned n; };
static void tx_s(struct tx_buf *t, const char *s)
{
	while (s && *s && t->n < sizeof t->b - 1) t->b[t->n++] = *s++;
	t->b[t->n] = 0;
}
static void tx_u(struct tx_buf *t, unsigned long v)
{
	char x[24], *p = x + 23;
	*p = 0;
	do { *--p = (char)('0' + v % 10); v /= 10; } while (v && p > x);
	tx_s(t, p);
}
static void tx_x(struct tx_buf *t, unsigned long v)
{
	char x[24], *p = x + 23;
	*p = 0;
	do { *--p = "0123456789abcdef"[v & 15]; v >>= 4; } while (v && p > x);
	tx_s(t, "0x");
	tx_s(t, p);
}
static void tx_cc(struct tx_buf *t, uint32_t f)
{
	char c[7] = {'\'', (char)(f >> 24), (char)(f >> 16), (char)(f >> 8), (char)f, '\'', 0};
	for (int i = 1; i < 5; i++)
		if (c[i] < 32 || c[i] > 126) { tx_x(t, f); return; }
	tx_s(t, c);
}

/* ---------- accensione ---------- */
static int tx_uguali(const char *a, const char *b, unsigned n)
{
	for (unsigned i = 0; i < n; i++)
		if (a[i] != b[i] || !a[i]) return 0;
	return 1;
}
static int tx_parola(const char *s, const char *w)
{
	unsigned n = (unsigned)strlen(w);
	for (const char *p = s; p && *p; p++) {
		if ((p == s || p[-1] == ',' || p[-1] == ' ' || p[-1] == '\n') && tx_uguali(p, w, n) &&
		    (!p[n] || p[n] == ',' || p[n] == ' ' || p[n] == '\n'))
			return 1;
	}
	return 0;
}
static void tx_leggi(void)
{
	if (tx_letto) return;
	tx_letto = 1;
	char f[200];
	const char *e = getenv("HML_METAL_TEXTURE");
	if (!e) {
		int fd = open("/usr/local/hackmate/metal-texture", 0);
		if (fd >= 0) {
			long n = read(fd, f, sizeof f - 1);
			close(fd);
			f[n > 0 ? n : 0] = 0;
			e = f;
		}
	}
	if (!e || !*e) return;
	int tutto = tx_parola(e, "ripiego");
	tx_reg = tx_parola(e, "registro");
	tx_mem = tutto || tx_parola(e, "memoria");
	tx_uso = tutto || tx_parola(e, "uso");
	tx_compr = tutto || tx_parola(e, "compressione");
	tx_fmt = tutto || tx_parola(e, "formato");
	tx_val = tutto || tx_parola(e, "validazione");
	if (tx_reg || tx_mem || tx_uso || tx_compr || tx_fmt || tx_val)
		scrivi("texture: ", tx_reg ? "registro, " : "", (tx_mem || tx_uso || tx_compr || tx_fmt || tx_val) ? "ripiego acceso" : "ripiego spento");
}

/* ---------- lettura del descrittore ---------- */
typedef unsigned long (*tx_g)(id, SEL);
static unsigned long tx_get(id d, const char *s, unsigned long se_manca)
{
	SEL sel = sel_registerName(s);
	if (!((int (*)(id, SEL, SEL))objc_msgSend)(d, sel_registerName("respondsToSelector:"), sel)) return se_manca;
	return ((tx_g)objc_msgSend)(d, sel);
}
static void tx_set(id d, const char *s, unsigned long v)
{
	SEL sel = sel_registerName(s);
	if (((int (*)(id, SEL, SEL))objc_msgSend)(d, sel_registerName("respondsToSelector:"), sel))
		((void (*)(id, SEL, unsigned long))objc_msgSend)(d, sel, v);
}
static void tx_descrivi(struct tx_buf *t, id d)
{
	unsigned long v;
	tx_s(t, "formato "); tx_u(t, tx_get(d, "pixelFormat", 999999));
	tx_s(t, " tipo "); tx_u(t, tx_get(d, "textureType", 99));
	tx_s(t, " "); tx_u(t, tx_get(d, "width", 0)); tx_s(t, "x"); tx_u(t, tx_get(d, "height", 0));
	if ((v = tx_get(d, "depth", 1)) != 1) { tx_s(t, "x"); tx_u(t, v); }
	if ((v = tx_get(d, "mipmapLevelCount", 1)) != 1) { tx_s(t, " livelli "); tx_u(t, v); }
	if ((v = tx_get(d, "sampleCount", 1)) != 1) { tx_s(t, " campioni "); tx_u(t, v); }
	if ((v = tx_get(d, "arrayLength", 1)) != 1) { tx_s(t, " strati "); tx_u(t, v); }
	tx_s(t, " uso "); tx_x(t, tx_get(d, "usage", 0));
	tx_s(t, " memoria "); tx_u(t, tx_get(d, "storageMode", 9));
	tx_s(t, " opzioni "); tx_x(t, tx_get(d, "resourceOptions", 0));
	if ((v = tx_get(d, "hazardTrackingMode", 0))) { tx_s(t, " traccia "); tx_u(t, v); }
	if ((v = tx_get(d, "compressionType", 0))) { tx_s(t, " compressione "); tx_u(t, v); }
	if (!(tx_get(d, "allowGPUOptimizedContents", 1) & 0xff)) tx_s(t, " gpuopt NO");
	if ((v = tx_get(d, "swizzle", 0x05040302) & 0xffffffff) != 0x05040302) { tx_s(t, " canali "); tx_x(t, v); }
}

/* righe già scritte: un'impronta semplice */
static unsigned long tx_visti[TX_RIGHE];
static unsigned tx_nvisti;
static int tx_nuovo(const char *s)
{
	unsigned long h = 1469598103934665603ul;
	for (; *s; s++) h = (h ^ (unsigned char)*s) * 1099511628211ul;
	for (unsigned i = 0; i < tx_nvisti; i++)
		if (tx_visti[i] == h) return 0;
	if (tx_nvisti < TX_RIGHE) tx_visti[tx_nvisti++] = h;
	return 1;
}
static void tx_metodi_descrittore(id d)
{
	static int fatto;
	if (fatto || !tx_reg || !d) return;
	fatto = 1;
	unsigned n = 0;
	void **ml = class_copyMethodList(object_getClass(d), &n);
	struct tx_buf t = {{0}, 0};
	tx_s(&t, "texture: metodi del descrittore ");
	tx_u(&t, n);
	tx_s(&t, ":");
	for (unsigned i = 0; ml && i < n; i++) {
		const char *s = sel_getName(method_getName(ml[i]));
		if (t.n + strlen(s) + 2 >= sizeof t.b) { scrivi(t.b, "", ""); t.n = 0; tx_s(&t, "texture:   ..."); }
		tx_s(&t, " ");
		tx_s(&t, s);
	}
	if (ml) free(ml);
	scrivi(t.b, "", "");
}

/* ---------- regole del ripiego ---------- */
static unsigned tx_dette;
static void tx_detta(int bit, const char *cosa, unsigned long prima, unsigned long dopo)
{
	if (tx_dette & (1u << bit)) return;
	tx_dette |= 1u << bit;
	struct tx_buf t = {{0}, 0};
	tx_s(&t, "texture: ripiego ");
	tx_s(&t, cosa);
	tx_s(&t, " ");
	tx_u(&t, prima);
	tx_s(&t, " -> ");
	tx_u(&t, dopo);
	tx_s(&t, " (scritto solo la prima volta)");
	scrivi(t.b, "", "");
}
/* formati che solo le GPU Apple hanno, e uno con gli stessi byte per punto che il driver Intel conosce */
static unsigned long tx_formato_intel(unsigned long f)
{
	switch (f) {
	case 554: case 555: return 94;   /* BGR10_XR(_sRGB) -> BGR10A2Unorm (32 bit) */
	case 552: case 553: return 115;  /* BGRA10_XR(_sRGB) -> RGBA16Float (64 bit) */
	case 11: return 10;              /* R8Unorm_sRGB -> R8Unorm */
	case 31: return 30;              /* RG8Unorm_sRGB -> RG8Unorm */
	case 40: case 41: case 42: case 43: return 30; /* B5G6R5, A1BGR5, ABGR4, BGR5A1 (16 bit) -> RG8Unorm */
	default: return f;
	}
}
static int tx_ripiego(void) { return tx_mem || tx_uso || tx_compr || tx_fmt || tx_val; }
/* una copia corretta del descrittore (da rilasciare), oppure 0 se non c'è niente da cambiare */
static id tx_ripara(id d, int su_superficie)
{
	if (!(tx_mem || tx_uso || tx_compr || tx_fmt) || !d) return 0;
	unsigned long mem = tx_get(d, "storageMode", 2), uso = tx_get(d, "usage", 0), co = tx_get(d, "compressionType", 0);
	unsigned long f = tx_get(d, "pixelFormat", 0);
	unsigned long nmem = mem, nuso = uso, nco = co, nf = f;
	if (tx_mem && mem == 3) nmem = 2;
	if (tx_mem && mem == 0 && !su_superficie) nmem = 1;
	if (tx_uso && (uso & ~0x37ul)) nuso = uso & 0x37ul;
	if (tx_compr && co == 1) nco = 0;
	if (tx_fmt) nf = tx_formato_intel(f);
	if (nmem == mem && nuso == uso && nco == co && nf == f) return 0;
	id c = ((id (*)(id, SEL))objc_msgSend)(d, sel_registerName("copy"));
	if (!c) return 0;
	if (nmem != mem) {
		/* le opzioni ripetono il modo di memoria nei bit 4-7: prima le opzioni, poi il modo */
		unsigned long o = tx_get(c, "resourceOptions", 0);
		tx_set(c, "setResourceOptions:", (o & ~0xf0ul) | (nmem << 4));
		tx_set(c, "setStorageMode:", nmem);
		tx_detta(mem == 3 ? 0 : 1, "memoria", mem, nmem);
	}
	if (nuso != uso) { tx_set(c, "setUsage:", nuso); tx_detta(2, "uso", uso, nuso); }
	if (nco != co) { tx_set(c, "setCompressionType:", nco); tx_detta(3, "compressione", co, nco); }
	if (nf != f) { tx_set(c, "setPixelFormat:", nf); tx_detta(4 + (int)(f & 15), "formato", f, nf); }
	return c;
}

static void tx_scrivi(const char *dove, id d, void *surf, id r, int riparato)
{
	if (!tx_reg || tx_righe >= TX_RIGHE || !d) return;
	struct tx_buf t = {{0}, 0};
	tx_s(&t, "texture: ");
	tx_s(&t, dove);
	tx_s(&t, " ");
	tx_descrivi(&t, d);
	if (surf) { tx_s(&t, " superficie "); tx_cc(&t, IOSurfaceGetPixelFormat(surf)); }
	if (riparato) tx_s(&t, " (corretto)");
	tx_s(&t, r ? " -> texture" : " -> NIL");
	if (tx_nuovo(t.b) || !r) {
		tx_righe++;
		scrivi(t.b, "", "");
	}
}

/* ---------- trappole: una funzione per posto, l'originale nel suo posto ---------- */
#define TX_POSTI 10
static IMP tx_orig[TX_POSTI];
static const char *tx_dove[TX_POSTI];
typedef unsigned long u64_;
static void tx_rilascia(id c) { if (c) ((void (*)(id, SEL))objc_msgSend)(c, sel_registerName("release")); }

/* prima della chiamata una riga «chiedo» (se il driver fa cadere il processo, l'ultima riga dice con che cosa) */
static void tx_prima(const char *dove, id d)
{
	if (!tx_reg || tx_righe >= TX_RIGHE || !d) return;
	struct tx_buf t = {{0}, 0};
	tx_s(&t, "texture: chiedo ");
	tx_s(&t, dove);
	tx_s(&t, " ");
	tx_descrivi(&t, d);
	if (tx_nuovo(t.b)) { tx_righe++; scrivi(t.b, "", ""); }
}
#define TX_A(i) static id tx_a##i(id self, SEL s, id d) { \
	tx_metodi_descrittore(d); id c = tx_ripara(d, 0); tx_prima(tx_dove[i], c ? c : d); \
	id r = ((id (*)(id, SEL, id))tx_orig[i])(self, s, c ? c : d); \
	tx_scrivi(tx_dove[i], c ? c : d, 0, r, c != 0); tx_rilascia(c); return r; }
#define TX_B(i) static id tx_b##i(id self, SEL s, id d, void *surf, u64_ plane) { \
	tx_metodi_descrittore(d); id c = tx_ripara(d, 1); tx_prima(tx_dove[i], c ? c : d); \
	id r = ((id (*)(id, SEL, id, void *, u64_))tx_orig[i])(self, s, c ? c : d, surf, plane); \
	tx_scrivi(tx_dove[i], c ? c : d, surf, r, c != 0); tx_rilascia(c); return r; }
#define TX_C(i) static id tx_c##i(id self, SEL s, id d, u64_ a, u64_ b) { \
	tx_metodi_descrittore(d); id c = tx_ripara(d, 0); tx_prima(tx_dove[i], c ? c : d); \
	id r = ((id (*)(id, SEL, id, u64_, u64_))tx_orig[i])(self, s, c ? c : d, a, b); \
	tx_scrivi(tx_dove[i], c ? c : d, 0, r, c != 0); tx_rilascia(c); return r; }
#define TX_D(i) static id tx_d##i(id self, SEL s, id d, u64_ a, u64_ b) { \
	tx_metodi_descrittore(d); id c = tx_ripara(d, 1); tx_prima(tx_dove[i], c ? c : d); \
	tx_da_buffer++; id r = ((id (*)(id, SEL, id, u64_, u64_))tx_orig[i])(self, s, c ? c : d, a, b); tx_da_buffer--; \
	tx_scrivi(tx_dove[i], c ? c : d, 0, r, c != 0); tx_rilascia(c); return r; }
/* viste: il formato e poi fino a 6 parole (tipo, livelli, strati, canali) passate così come arrivano */
#define TX_V(i) static id tx_v##i(id self, SEL s, u64_ f, u64_ a, u64_ b, u64_ c, u64_ d, u64_ e, u64_ g) { \
	u64_ nf = tx_fmt ? tx_formato_intel(f) : f; if (nf != f) tx_detta(20, "formato della vista", f, nf); \
	id r = ((id (*)(id, SEL, u64_, u64_, u64_, u64_, u64_, u64_, u64_))tx_orig[i])(self, s, nf, a, b, c, d, e, g); \
	if (tx_reg && tx_righe < TX_RIGHE) { struct tx_buf t = {{0}, 0}; tx_s(&t, "texture: "); tx_s(&t, tx_dove[i]); \
		tx_s(&t, " formato "); tx_u(&t, f); if (nf != f) { tx_s(&t, " (corretto "); tx_u(&t, nf); tx_s(&t, ")"); } \
		tx_s(&t, " della texture formato "); tx_u(&t, tx_get(self, "pixelFormat", 999999)); tx_s(&t, " uso "); \
		tx_x(&t, tx_get(self, "usage", 0)); tx_s(&t, r ? " -> vista" : " -> NIL"); \
		if (tx_nuovo(t.b) || !r) { tx_righe++; scrivi(t.b, "", ""); } } \
	return r; }
TX_A(0) TX_A(1) TX_A(2) TX_B(3) TX_C(4) TX_D(5) TX_V(6) TX_V(7) TX_V(8)

/* -[MTLTextureDescriptorInternal validateWithDevice:] di macOS 27, chiamata dal driver: per una texture da buffer con
   memoria condivisa (che Metal rifiuta alle texture su un dispositivo che non le sa fare, ma che il driver Intel per le
   texture lineari usa da sempre) la validazione vede «gestita»; il descrittore torna subito com'era */
static IMP tx_val_orig;
static u64_ tx_valida(id self, SEL s, id dev)
{
	unsigned long mem = 99, opz = 0;
	int cambiato = 0;
	if (tx_da_buffer) {
		mem = tx_get(self, "storageMode", 99);
		opz = tx_get(self, "resourceOptions", 0);
		if (tx_val && mem == 0) {
			tx_set(self, "setResourceOptions:", (opz & ~0xf0ul) | 0x10ul);
			tx_set(self, "setStorageMode:", 1);
			cambiato = 1;
			tx_detta(21, "validazione della texture da buffer: memoria", 0, 1);
		}
	}
	u64_ r = ((u64_ (*)(id, SEL, id))tx_val_orig)(self, s, dev);
	if (cambiato) {
		tx_set(self, "setResourceOptions:", opz);
		tx_set(self, "setStorageMode:", mem);
	}
	return r;
}

static void *tx_presi[TX_POSTI];
static void tx_trappola(const char *classe, const char *sel, int posto, IMP nuova, const char *dove)
{
	Class c = objc_getClass(classe);
	if (!c) return;
	void *m = class_getInstanceMethod(c, sel_registerName(sel));
	if (!m) return;
	for (int i = 0; i < TX_POSTI; i++)
		if (tx_presi[i] == m) return; /* lo stesso metodo, ereditato: già preso */
	tx_presi[posto] = m;
	tx_dove[posto] = dove;
	tx_orig[posto] = method_getImplementation(m);
	method_setImplementation(m, nuova);
}

static void tx_installa(void)
{
	static int fatto;
	if (fatto) return;
	tx_leggi();
	if (!tx_reg && !tx_ripiego()) { fatto = 1; return; }
	if (!objc_getClass("MTLIGAccelDevice")) return; /* il driver non è ancora caricato */
	fatto = 1;
	tx_trappola("MTLIGAccelDevice", "newTextureWithDescriptor:", 0, (IMP)tx_a0, "dispositivo");
	tx_trappola("MTLIGAccelDevice", "newSharedTextureWithDescriptor:", 1, (IMP)tx_a1, "dispositivo condivisa");
	tx_trappola("MTLIGAccelHeap", "newTextureWithDescriptor:", 2, (IMP)tx_a2, "heap");
	tx_trappola("MTLIGAccelDevice", "newTextureWithDescriptor:iosurface:plane:", 3, (IMP)tx_b3, "dispositivo iosurface");
	tx_trappola("MTLIGAccelHeap", "newTextureWithDescriptor:offset:", 4, (IMP)tx_c4, "heap offset");
	tx_trappola("MTLIGAccelBuffer", "newTextureWithDescriptor:offset:bytesPerRow:", 5, (IMP)tx_d5, "buffer");
	Class vd = objc_getClass("MTLTextureDescriptorInternal");
	void *vm = vd ? class_getInstanceMethod(vd, sel_registerName("validateWithDevice:")) : 0;
	if (vm && tx_val) {
		tx_val_orig = method_getImplementation(vm);
		method_setImplementation(vm, (IMP)tx_valida);
		scrivi("texture: validateWithDevice: di MTLTextureDescriptorInternal presa (validazione)", "", "");
	} else if (tx_val)
		scrivi("texture: validateWithDevice: di MTLTextureDescriptorInternal NON trovata", "", "");
	tx_trappola("MTLIGAccelTexture", "newTextureViewWithPixelFormat:", 6, (IMP)tx_v6, "vista");
	tx_trappola("MTLIGAccelTexture", "newTextureViewWithPixelFormat:textureType:levels:slices:", 7, (IMP)tx_v7, "vista completa");
	tx_trappola("MTLIGAccelTexture", "newTextureViewWithPixelFormat:textureType:levels:slices:swizzle:", 8, (IMP)tx_v8, "vista con canali");
	int n = 0;
	struct tx_buf t = {{0}, 0};
	for (int i = 0; i < TX_POSTI; i++)
		if (tx_orig[i]) { n++; tx_s(&t, " "); tx_s(&t, tx_dove[i]); }
	char b1[12];
	scrivi("texture: trappole sulle texture del driver Intel: ", numero(n, b1), t.b);
}

/* le IOSurface create nel processo: con quale fourcc (solo con «registro») */
static void *my_IOSurfaceCreate(void *props)
{
	void *s = IOSurfaceCreate(props);
	if (!tx_letto) tx_leggi();
	if (tx_reg && tx_righe < TX_RIGHE) {
		struct tx_buf t = {{0}, 0};
		tx_s(&t, "texture: IOSurfaceCreate fourcc ");
		if (s) tx_cc(&t, IOSurfaceGetPixelFormat(s)); else tx_s(&t, "(non creata)");
		if (tx_nuovo(t.b) || !s) { tx_righe++; scrivi(t.b, "", ""); }
	}
	return s;
}
INTERPONI(my_IOSurfaceCreate, IOSurfaceCreate)
