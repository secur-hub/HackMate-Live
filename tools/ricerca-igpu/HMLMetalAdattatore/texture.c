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
 *             validazione: il driver Intel, a ogni texture, chiama -[MTLTextureDescriptorInternal validateWithDevice:]
 *             di macOS 27 (validateTextureDescriptor) e restituisce nil se dice no; ma per un descrittore che la GPU
 *             Intel non sa fare Metal 27 non dice no, chiude il programma (abort: Meteo). Qui, quando la chiama il driver
 *             (indirizzo di ritorno dentro AppleIntelKBLGraphicsMTLDriver), validateWithDevice: dice sì senza
 *             controllare, come se non ci fosse; per tutti gli altri chiamanti resta com'è
 *             buffer: per le texture fatte da un MTLBuffer la memoria condivisa si fa vedere come gestita solo durante la
 *             validazione, poi si rimette com'era (il buffer resta condiviso)
 *   allineamento  (F45d) una texture da MTLBuffer con riga o inizio non allineati come chiede il dispositivo: nil
 *             invece della chiusura del programma (Metal 27 lo controlla sempre)
 *   oppure solo alcune regole: validazione, buffer, allineamento, memoria (senza memoria -> privata),
 *             uso (toglie i bit d'uso sconosciuti), compressione (con perdita -> senza), formato (formati solo Apple ->
 *             uno con gli stessi byte per punto: XR10 a 32 bit 554/555 -> BGR10A2Unorm, XR10 a 64 bit 552/553 ->
 *             RGBA16Float, R8/RG8 sRGB -> senza sRGB, Depth24Stencil8 -> Depth32Float_Stencil8), formato16 (anche i
 *             formati a 16 bit B5G6R5, A1BGR5, ABGR4, BGR5A1 -> RG8Unorm: non si cade ma i colori sono sbagliati)
 * Nessun file Apple: solo il runtime Objective-C e i nomi pubblici dei metodi di Metal.
 */
extern long read(int, void *, size_t);
extern uint32_t IOSurfaceGetPixelFormat(void *);
extern void *IOSurfaceCreate(void *);

/* le regole accese quando non ci sono né HML_METAL_TEXTURE né il file /usr/local/hackmate/metal-texture (che con
   «spento» le spegne tutte). Meteo cadeva (MTLReportFailure in validateTextureDescriptor del driver, sulla HD 530 e sul
   NUC8 BE, con la copia d7a1104 e con la 0.1.5) per una texture BGR10_XR: «formato» la fa diventare BGR10A2Unorm,
   «validazione» toglie l'abort per tutto il resto; le altre tre non cambiano il disegno */
#ifndef TX_PREDEFINITO
#define TX_PREDEFINITO "validazione,formato,memoria,compressione,uso,allineamento"
#endif
static int tx_reg, tx_mem, tx_uso, tx_compr, tx_fmt, tx_fmt16, tx_val, tx_buf, tx_all, tx_letto;
static __thread int tx_da_buffer; /* dentro newTextureWithDescriptor:offset:bytesPerRow: di un buffer, in questo filo */
static unsigned tx_righe;
static const void *tx_drv_mh; /* l'immagine del driver Intel, quando è arrivata */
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

/* ---------- registro di sistema (anche dalle app in sandbox, come Meteo) ---------- */
extern void syslog(int, const char *, ...);
extern int fcntl(int, int, ...);
extern int pipe(int *);
extern int dup2(int, int);
extern void *signal(int, void (*)(int));
extern int raise(int);
static int tx_sys; /* «registro» in un processo senza console né file: le righe vanno anche nel registro di sistema */
static void tx_syslog(const char *t)
{
	if (tx_sys) syslog(3, "HMLMetal %s", t); /* LOG_ERR */
}
/* lo stderr del processo in una pipe: Metal ci scrive «failed assertion ...» subito prima di abort(), e il gestore di
   SIGABRT lo rilegge e lo passa al registro di sistema prima di lasciar cadere il processo */
static int tx_pipe_r = -1;
/* il testo arriva anche nel rapporto d'arresto (.ips, «asi»): ReportCrash legge la sezione __DATA,__crash_info di ogni
   immagine caricata (crashreporter_annotations_t, versione 5: message, message2) */
static struct { uint64_t version, message, signature, backtrace, message2, thread, dialog_mode, abort_cause; } tx_crash
	__attribute__((section("__DATA,__crash_info"), used)) = {5, 0, 0, 0, 0, 0, 0, 0};
static char tx_ultima_pipeline[1400];
static void tx_abort(int sig)
{
	/* si legge tutta la pipe e si tengono gli ultimi 3000 byte: il messaggio di Metal è in fondo */
	static char b[3001], tmp[4096];
	long n = 0, k;
	while (tx_pipe_r >= 0 && (k = read(tx_pipe_r, tmp, sizeof tmp)) > 0) {
		if (k >= 3000) { memcpy(b, tmp + k - 3000, 3000); n = 3000; continue; }
		if (n + k > 3000) { long via = n + k - 3000; for (long i = via; i < n; i++) b[i - via] = b[i]; n -= via; }
		memcpy(b + n, tmp, (size_t)k);
		n += k;
	}
	if (n > 0) {
		b[n] = 0;
		static char copia[3001];
		memcpy(copia, b, (size_t)n + 1);
		tx_crash.message = (uint64_t)(uintptr_t_)copia;
		char *r = b;
		for (char *c = b; ; c++) {
			if (*c == '\n' || !*c) {
				int fine = !*c;
				*c = 0;
				if (*r) syslog(3, "HMLMetal stderr: %s", r);
				if (fine) break;
				r = c + 1;
			}
		}
	}
	if (tx_ultima_pipeline[0]) tx_crash.message2 = (uint64_t)(uintptr_t_)tx_ultima_pipeline;
	signal(sig, (void (*)(int))0); /* SIG_DFL */
	raise(sig);
}
static void tx_stderr_al_registro(void)
{
	int p[2];
	if (tx_pipe_r >= 0 || pipe(p)) return;
	fcntl(p[0], 4, 4); /* F_SETFL, O_NONBLOCK */
	fcntl(p[1], 4, 4);
	dup2(p[1], 2);
	tx_pipe_r = p[0];
	signal(6, tx_abort); /* SIGABRT */
	syslog(3, "HMLMetal %s: registro di sistema acceso (stderr e pipeline)", getprogname());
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
	if (!e) e = TX_PREDEFINITO; /* né ambiente né file: le regole accese di base («spento» nel file le spegne tutte) */
	if (!*e) return;
	int tutto = tx_parola(e, "ripiego");
	tx_reg = tx_parola(e, "registro");
	tx_mem = tutto || tx_parola(e, "memoria");
	tx_uso = tutto || tx_parola(e, "uso");
	tx_compr = tutto || tx_parola(e, "compressione");
	tx_fmt16 = tutto || tx_parola(e, "formato16");
	tx_fmt = tx_fmt16 || tutto || tx_parola(e, "formato");
	tx_val = tutto || tx_parola(e, "validazione");
	tx_buf = tutto || tx_parola(e, "buffer");
	tx_all = tutto || tx_parola(e, "allineamento");
	/* «registro» in un programma senza console (le app in sandbox, come Meteo): le righe nella cartella temporanea
	   del programma ($TMPDIR/HMLMetal.log, dentro il suo contenitore), dove la prova le va a leggere */
	/* (fd_console può già essere lo stderr, 2: lo apre scrivi() quando la console non si apre) */
	if (tx_reg && fd_console <= 2 && !getenv("HML_METAL_REGISTRO") && !nome_uguale(getprogname(), "WindowServer")) {
		if (fd_console == 2) fd_console = -1;
		/* TMPDIR, altrimenti la cartella di casa (nelle app in sandbox è quella del contenitore) e la sua tmp */
		const char *basi[3] = {getenv("TMPDIR"), getenv("HOME"), getenv("HOME")};
		const char *code[3] = {"/HMLMetal.log", "/tmp/HMLMetal.log", "/HMLMetal.log"};
		for (int b = 0; b < 3 && fd_console < 0; b++) {
			char per[600];
			unsigned k = 0;
			for (const char *q = basi[b]; q && *q && k < 560; q++) per[k++] = *q;
			if (!k) continue;
			for (const char *q = code[b]; *q; q++) per[k++] = *q;
			per[k] = 0;
			int fd = open(per, 1 | 8 | 0x200, 0644); /* O_WRONLY | O_APPEND | O_CREAT */
			if (fd >= 0) { fd_console = fd; su_file = 1; }
		}
		/* senza file le righe dell'adattatore non vanno nello stderr (che diventa la pipe qui sotto) ma a /dev/null:
		   quelle che contano passano comunque da syslog */
		if (fd_console < 0) { fd_console = open("/dev/null", 1); su_file = 1; }
		tx_sys = 1;
		tx_stderr_al_registro();
	}
	if (tx_reg || tx_mem || tx_uso || tx_compr || tx_fmt || tx_val || tx_buf || tx_all)
		scrivi("texture: ", tx_reg ? "registro, " : "", (tx_mem || tx_uso || tx_compr || tx_fmt || tx_val || tx_buf || tx_all) ? "ripiego acceso" : "ripiego spento");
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
	tx_syslog(t.b);
}
/* formati che solo le GPU Apple hanno, e uno con gli stessi byte per punto che il driver Intel conosce */
static unsigned long tx_formato_intel(unsigned long f)
{
	switch (f) {
	case 554: case 555: return 94;   /* BGR10_XR(_sRGB) -> BGR10A2Unorm (32 bit) */
	case 552: case 553: return 115;  /* BGRA10_XR(_sRGB) -> RGBA16Float (64 bit) */
	case 11: return 10;              /* R8Unorm_sRGB -> R8Unorm */
	case 31: return 30;              /* RG8Unorm_sRGB -> RG8Unorm */
	case 40: case 41: case 42: case 43: return tx_fmt16 ? 30 : f; /* B5G6R5, A1BGR5, ABGR4, BGR5A1 (16 bit) -> RG8Unorm: solo con «formato16», cambia i colori */
	case 255: return 260;            /* Depth24Unorm_Stencil8 (isDepth24Stencil8PixelFormatSupported = no) -> Depth32Float_Stencil8 */
	default: return f;
	}
}
static int tx_ripiego(void) { return tx_mem || tx_uso || tx_compr || tx_fmt || tx_val || tx_buf || tx_all; }
/* una copia corretta del descrittore (da rilasciare), oppure 0 se non c'è niente da cambiare */
static id tx_ripara(id d, int su_superficie)
{
	if (!(tx_mem || tx_uso || tx_compr || tx_fmt) || !d) return 0;
	unsigned long mem = tx_get(d, "storageMode", 2), uso = tx_get(d, "usage", 0), co = tx_get(d, "compressionType", 0);
	unsigned long f = tx_get(d, "pixelFormat", 0);
	unsigned long nmem = mem, nuso = uso, nco = co, nf = f;
	if (tx_mem && mem == 3) nmem = 2;
	(void)su_superficie; /* la memoria condivisa il driver Intel la accetta (prova 52815522310): si lascia */
	/* bit d'uso che Metal dice sconosciuti (0x8, 0x40-0x8000); quelli alti (0x10000, usato da WindowServer) restano */
	if (tx_uso && (uso & 0xffc8ul)) nuso = uso & ~0xffc8ul;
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
/* «allineamento»: una texture da un MTLBuffer con la riga (bytesPerRow) o l'inizio (indirizzo del buffer + offset) non
   multipli dell'allineamento che il dispositivo Intel dichiara (minimumLinearTextureAlignmentForPixelFormat:, 256):
   Metal 27 chiude il programma (_mtlValidateStrideTextureParameters, «Linear texture: bytesPerRow (400) must be aligned
   to 256 bytes»); qui invece la texture non si fa (nil, come fa il driver per quello che non sa fare) */
static int tx_disallineata(id buf, id d, u64_ off, u64_ riga)
{
	if (!tx_all || !buf || !d) return 0;
	u64_ f = tx_get(d, "pixelFormat", 0);
	id dev = ((id (*)(id, SEL))objc_msgSend)(buf, sel_registerName("device"));
	SEL sa = sel_registerName("minimumLinearTextureAlignmentForPixelFormat:");
	if (!dev || !((int (*)(id, SEL, SEL))objc_msgSend)(dev, sel_registerName("respondsToSelector:"), sa)) return 0;
	u64_ al = ((u64_ (*)(id, SEL, u64_))objc_msgSend)(dev, sa, f);
	if (al < 2 || (al & (al - 1)) || al > 65536) return 0;
	u64_ base = tx_get(buf, "contents", 0);
	if ((riga & (al - 1)) == 0 && ((base + off) & (al - 1)) == 0) return 0;
	if (riga & (al - 1)) tx_detta(21, "allineamento: texture da buffer non fatta, riga", riga, al);
	else tx_detta(22, "allineamento: texture da buffer non fatta, offset", off, al);
	return 1;
}
#define TX_D(i) static id tx_d##i(id self, SEL s, id d, u64_ a, u64_ b) { \
	tx_metodi_descrittore(d); id c = tx_ripara(d, 1); tx_prima(tx_dove[i], c ? c : d); \
	if (tx_disallineata(self, c ? c : d, a, b)) { tx_rilascia(c); return 0; } \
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
/* newTextureWithSurface:buffer: (CoreDisplay, superfici IOAccel): il numero del buffer, e se nil */
static id tx_s9(id self, SEL s, u64_ sup, u64_ buf)
{
	id r = ((id (*)(id, SEL, u64_, u64_))tx_orig[9])(self, s, sup, buf);
	if (tx_reg && tx_righe < TX_RIGHE) {
		struct tx_buf t = {{0}, 0};
		tx_s(&t, "texture: superficie IOAccel buffer ");
		tx_u(&t, buf & 0xffffffff);
		tx_s(&t, r ? " -> texture" : " -> NIL");
		if (tx_nuovo(t.b) || !r) { tx_righe++; scrivi(t.b, "", ""); }
	}
	return r;
}

/* -[MTLTextureDescriptorInternal validateWithDevice:] di macOS 27, chiamata dal driver: per una texture da buffer con
   memoria condivisa (che Metal rifiuta alle texture su un dispositivo che non le sa fare, ma che il driver Intel per le
   texture lineari usa da sempre) la validazione vede «gestita»; il descrittore torna subito com'era */
static IMP tx_val_orig;
static unsigned tx_saltate;
static int tx_dal_driver(const void *rit)
{
	struct { const char *fname; void *fbase; const char *sname; void *saddr; } info;
	return tx_drv_mh && dladdr(rit, &info) && info.fbase == tx_drv_mh;
}
static u64_ tx_valida(id self, SEL s, id dev)
{
	if (tx_val && tx_dal_driver(__builtin_return_address(0))) {
		if (tx_saltate++ == 0) scrivi("texture: ripiego validazione: validateWithDevice: chiamata dal driver Intel, detto sì senza controllare (scritto solo la prima volta)", "", "");
		return 1;
	}
	unsigned long mem = 99, opz = 0;
	int cambiato = 0;
	if (tx_da_buffer) {
		mem = tx_get(self, "storageMode", 99);
		opz = tx_get(self, "resourceOptions", 0);
		if (tx_buf && mem == 0) {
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

/* «formato» anche dove il formato si sceglie: i descrittori delle texture, gli attacchi di colore delle pipeline e
   CAMetalLayer. Così la texture, la pipeline che ci disegna e lo strato hanno tutti lo stesso formato Intel */
static IMP tx_set_orig[3];
static const char *const TX_SET_CLASSI[3] = {"MTLTextureDescriptorInternal", "MTLRenderPipelineColorAttachmentDescriptorInternal", "CAMetalLayer"};
#define TX_SETF(i) static void tx_setf##i(id self, SEL s, u64_ f) { \
	u64_ nf = tx_fmt ? tx_formato_intel(f) : f; if (nf != f) tx_detta(22 + i, TX_SET_CLASSI[i], f, nf); \
	((void (*)(id, SEL, u64_))tx_set_orig[i])(self, s, nf); }
TX_SETF(0) TX_SETF(1) TX_SETF(2)
static void tx_setter(void)
{
	static const IMP nuove[3] = {(IMP)tx_setf0, (IMP)tx_setf1, (IMP)tx_setf2};
	struct tx_buf t = {{0}, 0};
	for (int i = 0; i < 3; i++) {
		if (tx_set_orig[i]) continue;
		Class c = objc_getClass(TX_SET_CLASSI[i]);
		void *m = c ? class_getInstanceMethod(c, sel_registerName("setPixelFormat:")) : 0;
		if (!m) continue;
		tx_set_orig[i] = method_getImplementation(m);
		method_setImplementation(m, nuove[i]);
		tx_s(&t, " ");
		tx_s(&t, TX_SET_CLASSI[i]);
	}
	if (t.n) scrivi("texture: formato: setPixelFormat: preso in", t.b, "");
}
static void tx_val_installa(void);
static void *tx_attesa(void *x);
static void tx_installa(void)
{
	static int fatto, attesa;
	if (fatto) return;
	tx_leggi();
	if (!tx_reg && !tx_ripiego()) { fatto = 1; return; }
	if (!objc_getClass("MTLIGAccelDevice")) {
		/* il driver non c'è ancora, o c'è ma le sue classi non sono ancora registrate (l'adattatore arriva con il driver):
		   un filo riprova ogni 5 ms per 10 s, perché dopo il driver un programma può non caricare più niente */
		if (!attesa && tx_drv_mh) {
			attesa = 1;
			char t[16];
			pthread_create(t, 0, tx_attesa, 0);
		}
		return;
	}
	fatto = 1;
	if (tx_fmt) tx_setter();
	tx_trappola("MTLIGAccelDevice", "newTextureWithDescriptor:", 0, (IMP)tx_a0, "dispositivo");
	tx_trappola("MTLIGAccelDevice", "newSharedTextureWithDescriptor:", 1, (IMP)tx_a1, "dispositivo condivisa");
	tx_trappola("MTLIGAccelHeap", "newTextureWithDescriptor:", 2, (IMP)tx_a2, "heap");
	tx_trappola("MTLIGAccelDevice", "newTextureWithDescriptor:iosurface:plane:", 3, (IMP)tx_b3, "dispositivo iosurface");
	tx_trappola("MTLIGAccelHeap", "newTextureWithDescriptor:offset:", 4, (IMP)tx_c4, "heap offset");
	tx_trappola("MTLIGAccelBuffer", "newTextureWithDescriptor:offset:bytesPerRow:", 5, (IMP)tx_d5, "buffer");
	tx_val_installa();
	tx_trappola("MTLIGAccelDevice", "newTextureWithSurface:buffer:", 9, (IMP)tx_s9, "superficie IOAccel");
	scrivi("texture: MTLIGAccelDevice ", tx_orig[9] ? "ha" : "NON ha", " newTextureWithSurface:buffer: (la strada IOAccel di CoreDisplay)");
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

/* -[MTLRenderPipelineDescriptorInternal validateWithDevice:error:]: con «registro» prima della validazione si scrive il
   descrittore (la sua description, a pezzi): se Metal poi chiude il programma, l'ultima riga dice che cosa aveva chiesto */
static IMP tx_pval_orig;
static void tx_pvalida_scrivi(id self)
{

		char b[1600];
		id d = ((id (*)(id, SEL))objc_msgSend)(self, sel_registerName("description"));
		typedef int (*cstr)(void *, char *, long, unsigned int);
		cstr CFStringGetCString = (cstr)dlsym(RTLD_DEFAULT, "CFStringGetCString");
		if (d && CFStringGetCString && CFStringGetCString(d, b, sizeof b, 0x08000100)) {
			for (char *c = b; *c; c++) if (*c == '\n' || *c == '\t') *c = ' ';
			memcpy(tx_ultima_pipeline, b, sizeof tx_ultima_pipeline - 1);
			struct tx_buf t = {{0}, 0};
			tx_s(&t, "texture: pipeline da validare: ");
			unsigned i = 0, n = (unsigned)strlen(b);
			while (i < n) {
				while (i < n && t.n < sizeof t.b - 2) t.b[t.n++] = b[i++];
				t.b[t.n] = 0;
				if (tx_nuovo(t.b)) { scrivi(t.b, "", ""); tx_syslog(t.b); }
				t.n = 0; tx_s(&t, "texture:   ... ");
			}
		}
	}
static u64_ tx_pvalida(id self, SEL s, id dev, void *err)
{
	if (tx_reg) tx_pvalida_scrivi(self);
	/* «validazione» anche per le pipeline di disegno: sul dispositivo Intel Metal 27 non le controlla più (chiudeva Meteo,
	   prova 163675749951); se il driver non sa fare la pipeline, la creazione restituisce nil con l'errore */
	if (tx_val && dev) {
		const char *cn = class_getName(object_getClass(dev));
		if (cn && strstr(cn, "MTLIG")) {
			static unsigned dette;
			if (dette++ == 0) scrivi("texture: ripiego validazione: pipeline di disegno sul dispositivo Intel non controllata da Metal (scritto solo la prima volta)", "", "");
			return 1;
		}
	}
	return ((u64_ (*)(id, SEL, id, void *))tx_pval_orig)(self, s, dev, err);
}
/* -[MTLRenderPipelineDescriptorInternal validateWithDevice:] (un argomento): la chiama il driver Intel prima di fare
   la pipeline (driver +0x3310b..+0x33126: [descrittore validateWithDevice:dispositivo], risultato non usato, poi
   MTLIGRenderPipelineState initWithDevice:pipelineStateDescriptor:...). Con una pipeline che Metal 27 non accetta sulla
   GPU Intel chiude il programma (Meteo, prova 163736639834). Con «validazione», quando la chiama il driver, non si
   controlla (il driver non guarda il risultato); con «registro» prima si scrive la pipeline */
static IMP tx_pval1_orig;
static u64_ tx_pvalida1(id self, SEL s, id dev)
{
	if (tx_reg) tx_pvalida_scrivi(self);
	if (tx_val && tx_dal_driver(__builtin_return_address(0))) {
		static unsigned dette;
		if (dette++ == 0) {
			scrivi("texture: ripiego validazione: pipeline chiesta dal driver Intel non controllata da Metal (scritto solo la prima volta)", "", "");
			tx_syslog("texture: ripiego validazione: pipeline chiesta dal driver Intel non controllata da Metal");
		}
		return 0;
	}
	return ((u64_ (*)(id, SEL, id))tx_pval1_orig)(self, s, dev);
}
/* validateWithDevice: presa una volta (validazione o buffer); Metal c'è già quando arriva il driver */
static void tx_val_installa(void)
{
	if ((tx_reg || tx_val) && !tx_pval_orig) {
		Class pd = objc_getClass("MTLRenderPipelineDescriptorInternal");
		void *pm = pd ? class_getInstanceMethod(pd, sel_registerName("validateWithDevice:error:")) : 0;
		if (pm) { tx_pval_orig = method_getImplementation(pm); method_setImplementation(pm, (IMP)tx_pvalida); }
		void *pm1 = pd ? class_getInstanceMethod(pd, sel_registerName("validateWithDevice:")) : 0;
		if (pm1) { tx_pval1_orig = method_getImplementation(pm1); method_setImplementation(pm1, (IMP)tx_pvalida1); }
		scrivi("texture: validateWithDevice: delle pipeline ", pm1 ? "presa" : "NON trovata", pm ? " (anche validateWithDevice:error:)" : "");
	}
	if (tx_val_orig || !(tx_val || tx_buf)) return;
	Class vd = objc_getClass("MTLTextureDescriptorInternal");
	void *vm = vd ? class_getInstanceMethod(vd, sel_registerName("validateWithDevice:")) : 0;
	if (!vm) { scrivi("texture: validateWithDevice: di MTLTextureDescriptorInternal NON trovata: «validazione» non agisce", "", ""); return; }
	tx_val_orig = method_getImplementation(vm);
	method_setImplementation(vm, (IMP)tx_valida);
	scrivi("texture: validateWithDevice: di MTLTextureDescriptorInternal presa (", tx_val ? "validazione" : "buffer", ")");
}
/* chiamata da prova() per ogni immagine caricata: quando arriva il driver Intel (prima che qualcuno possa creare un
   dispositivo) si prende subito validateWithDevice:, senza aspettare le classi del driver */
static void tx_immagine(const void *mh)
{
	/* le classi che si scelgono il formato possono arrivare dopo il driver (QuartzCore, CAMetalLayer) */
	if (tx_letto && tx_fmt && tx_drv_mh && (!tx_set_orig[0] || !tx_set_orig[1] || !tx_set_orig[2])) tx_setter();
	if (tx_drv_mh || !mh) return;
	struct { const char *fname; void *fbase; const char *sname; void *saddr; } info;
	if (!dladdr(mh, &info) || !info.fname || !strstr(info.fname, "AppleIntelKBLGraphicsMTLDriver")) return;
	tx_drv_mh = mh;
	tx_leggi();
	tx_val_installa();
}
static void *tx_attesa(void *x)
{
	(void)x;
	for (int i = 0; i < 2000 && !objc_getClass("MTLIGAccelDevice"); i++) usleep(5000);
	tx_installa();
	return 0;
}
