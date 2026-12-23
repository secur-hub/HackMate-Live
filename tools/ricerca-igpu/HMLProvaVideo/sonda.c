/*
 * HMLVideoSonda.dylib — si carica in HMLProvaVideo con DYLD_INSERT_LIBRARIES (servizio di launchd) e, quando
 * HML_SONDA=1 (2: anche i messaggi di debug e info), scrive sulla console cosa fanno i framework video nel processo: messaggi di sistema (os_log, anche
 * con i valori), dlopen, apertura dei servizi di IOKit e chiamate ai loro metodi, proprietà del
 * registro lette, sysctl. Ogni riga comincia con «HMLSONDA[pid programma]». Al massimo HML_SONDA_RIGHE righe per processo
 * (predefinite 500). Solo testo ASCII.
 * HML_SONDA_FINTO=MODELLO:BOARD-ID (solo per le prove): ai framework del processo dà quel modello in hw.model e hw.product e
 * quel board-id quando lo cercano nel registro e non c'è (per vedere se AppleGVA sceglie l'hardware per modello).
 * Pile dei thread (solo prove): se c'è /usr/local/hml-video/pile.txt («SECONDI SECONDI ...»), nei servizi
 * VTEncoderXPCService e nei passi «cod» di HMLProvaVideo un thread scrive a quei secondi dall'avvio la pila di ogni thread
 * (immagine+scostamento e simbolo esportato più vicino, con dladdr) e le chiamate a IOKit ancora in corso; in più scrive
 * anche le varianti IOConnectCallStruct/Scalar/Async e IOConnectMapMemory64. Righe «HMLPILA[pid programma]».
 * Nessun file Apple: solo l'interfaccia pubblica di libSystem e IOKit.
 */
#include <stdarg.h>
#include <stdint.h>
#include <stddef.h>

extern long write(int, const void *, size_t);
extern int open(const char *, int, ...);
extern int vsnprintf(char *, size_t, const char *, va_list);
extern int snprintf(char *, size_t, const char *, ...);
extern int getpid(void);
extern const char *getprogname(void);
extern char *getenv(const char *);
extern int atoi(const char *);
extern void *dlopen(const char *, int);
extern void *dlsym(void *, const char *);
extern int sysctlbyname(const char *, void *, size_t *, void *, size_t);
#define DEBOLE __attribute__((weak_import))
extern void _os_log_impl(void *, void *, unsigned char, const char *, unsigned char *, unsigned int) DEBOLE;
extern void _os_log_error_impl(void *, void *, unsigned char, const char *, unsigned char *, unsigned int) DEBOLE;
extern void _os_log_fault_impl(void *, void *, unsigned char, const char *, unsigned char *, unsigned int) DEBOLE;
extern void _os_log_debug_impl(void *, void *, unsigned char, const char *, unsigned char *, unsigned int) DEBOLE;
extern _Bool os_log_type_enabled(void *, unsigned char) DEBOLE;
typedef uint32_t io_t;
extern int IOServiceOpen(io_t, uint32_t, uint32_t, io_t *) DEBOLE;
extern int IOConnectCallMethod(io_t, uint32_t, const uint64_t *, uint32_t, const void *, size_t, uint64_t *, uint32_t *,
			       void *, size_t *) DEBOLE;
extern int IOObjectGetClass(io_t, char *) DEBOLE;
extern const void *IORegistryEntryCreateCFProperty(io_t, const void *, const void *, uint32_t) DEBOLE;
extern const void *IORegistryEntrySearchCFProperty(io_t, const char *, const void *, const void *, uint32_t) DEBOLE;
extern void *IOServiceMatching(const char *) DEBOLE;
extern void *IOServiceNameMatching(const char *) DEBOLE;
extern int CFStringGetCString(const void *, char *, long, uint32_t) DEBOLE;
extern const void *CFCopyDescription(const void *) DEBOLE;
extern void CFRelease(const void *) DEBOLE;
extern const void *CFDataCreate(const void *, const unsigned char *, long) DEBOLE;
extern int strcmp(const char *, const char *);
extern size_t strlen(const char *);
extern void *memcpy(void *, const void *, size_t);

static int attiva = -1, righe, limite = 500, fd = -1, dentro;
static char finto_modello[64], finto_board[64];
static int finto = -1;

static int carica_finto(void)
{
	if (finto < 0) {
		finto = 0;
		const char *e = getenv("HML_SONDA_FINTO");
		if (e && *e) {
			size_t i = 0, j = 0;
			while (e[i] && e[i] != ':' && i < sizeof finto_modello - 1) finto_modello[i] = e[i], i++;
			finto_modello[i] = 0;
			if (e[i] == ':') i++;
			while (e[i] && j < sizeof finto_board - 1) finto_board[j++] = e[i++];
			finto_board[j] = 0;
			finto = finto_modello[0] != 0;
		}
	}
	return finto;
}

static int acceso(void)
{
	if (attiva < 0) {
		const char *e = getenv("HML_SONDA");
		attiva = e ? atoi(e) : 0; /* 1: os_log normali ed errori; 2: anche debug e info */
		const char *l = getenv("HML_SONDA_RIGHE");
		if (l) limite = atoi(l);
	}
	return attiva && righe < limite;
}

static void vriga(const char *pre, const char *fmt, va_list ap);
static void riga(const char *fmt, ...)
{
	va_list ap;
	va_start(ap, fmt);
	vriga("HMLSONDA", fmt, ap);
	va_end(ap);
	if (++righe == limite) {
		char f[] = "HMLSONDA: limite di righe raggiunto\n";
		write(fd, f, sizeof f - 1);
	}
}

/* righe delle pile: fuori dal limite di righe */
static void riga_pila(const char *fmt, ...)
{
	va_list ap;
	va_start(ap, fmt);
	vriga("HMLPILA", fmt, ap);
	va_end(ap);
}

static void vriga(const char *pre, const char *fmt, va_list ap)
{
	char b[900];
	int n = snprintf(b, sizeof b, "%s[%d %s] ", pre, getpid(), getprogname());
	int m = vsnprintf(b + n, sizeof b - n - 2, fmt, ap);
	if (m < 0) m = 0;
	n += m;
	if (n > (int)sizeof b - 2) n = sizeof b - 2;
	for (int i = 0; i < n; i++)
		if ((unsigned char)b[i] < 32 || (unsigned char)b[i] > 126) b[i] = b[i] == '\n' ? '|' : '?';
	b[n++] = '\n';
	if (fd < 0) {
		fd = open("/dev/console", 1 | 0x20000 | 4); /* O_WRONLY | O_NOCTTY | O_NONBLOCK */
		if (fd < 0) fd = 2;
	}
	write(fd, b, n);
}

/* il messaggio di os_log con i valori: buffer {riassunto, numero, [descrittore, misura, dati]...} */
static void formatta(char *out, size_t max, const char *fmt, const unsigned char *buf, unsigned size)
{
	size_t o = 0;
	unsigned pos = 2, n = size >= 2 ? buf[1] : 0, usati = 0;
#define METTI(c) do { if (o + 1 < max) out[o++] = (c); } while (0)
	for (const char *f = fmt; *f && o + 1 < max; f++) {
		if (*f != '%') {
			METTI(*f);
			continue;
		}
		if (f[1] == '%') {
			METTI('%');
			f++;
			continue;
		}
		/* fino alla conversione */
		const char *s = f + 1;
		int graffe = 0;
		while (*s && (graffe || !((*s >= 'a' && *s <= 'z' && *s != 'l' && *s != 'h' && *s != 'q' && *s != 'j' && *s != 'z' &&
					     *s != 't') || (*s >= 'A' && *s <= 'Z' && *s != 'L') || *s == '@'))) {
			if (*s == '{') graffe = 1;
			else if (*s == '}') graffe = 0;
			s++;
		}
		char conv = *s;
		if (!conv) break;
		f = s;
		/* argomenti: quelli di tipo «conteggio» (precisione) vanno saltati */
		const unsigned char *d = 0;
		unsigned tipo = 0, misura = 0;
		while (usati < n && pos + 2 <= size) {
			tipo = buf[pos] >> 4;
			misura = buf[pos + 1];
			d = buf + pos + 2;
			pos += 2 + misura;
			usati++;
			if (tipo != 1) break;
			d = 0;
		}
		char v[300];
		v[0] = 0;
		if (!d || pos > size) {
			snprintf(v, sizeof v, "<?>");
		} else if (tipo == 0 || tipo == 6) { /* numero, errno */
			int64_t x = 0;
			if (misura == 1) x = *(const int8_t *)d;
			else if (misura == 2) x = *(const int16_t *)d;
			else if (misura == 4) x = *(const int32_t *)d;
			else if (misura == 8) x = *(const int64_t *)d;
			if (conv == 'x' || conv == 'X' || conv == 'p') snprintf(v, sizeof v, "0x%llx", (unsigned long long)x);
			else if (conv == 'u') snprintf(v, sizeof v, "%llu", (unsigned long long)(misura == 4 ? (uint32_t)x : (uint64_t)x));
			else if (conv == 'c') snprintf(v, sizeof v, "%c", (char)x);
			else if (conv == 'f' || conv == 'g' || conv == 'e') snprintf(v, sizeof v, "<num>");
			else snprintf(v, sizeof v, "%lld", (long long)x);
		} else if (tipo == 2 && misura == 8) { /* stringa C */
			const char *p = *(const char *const *)d;
			snprintf(v, sizeof v, "%.200s", p ? p : "(null)");
		} else if (tipo == 4 && misura == 8) { /* oggetto */
			const void *ob = *(const void *const *)d;
			if (ob && !dentro && CFCopyDescription && CFStringGetCString) {
				dentro = 1;
				const void *ds = CFCopyDescription(ob);
				if (ds) {
					if (!CFStringGetCString(ds, v, sizeof v, 0x08000100u)) snprintf(v, sizeof v, "<oggetto>");
					CFRelease(ds);
				}
				dentro = 0;
			} else {
				snprintf(v, sizeof v, ob ? "<oggetto>" : "(null)");
			}
		} else {
			snprintf(v, sizeof v, "<tipo %u, %u byte>", tipo, misura);
		}
		for (const char *c = v; *c; c++) METTI(*c);
	}
	out[o] = 0;
#undef METTI
}

static void log_(const char *tipo, const char *fmt, unsigned char *buf, unsigned size)
{
	if (!fmt || dentro || !acceso()) return;
	char m[700];
	formatta(m, sizeof m, fmt, buf, size);
	riga("os_log %s%s", tipo, m);
}
static const char *nome_tipo(unsigned char t)
{
	return t == 0x10 ? "(errore) " : t == 0x11 ? "(guasto) " : t == 2 ? "(debug) " : t == 1 ? "(info) " : "";
}
static void my_os_log_impl(void *d, void *l, unsigned char t, const char *f, unsigned char *b, unsigned int n)
{
	log_(nome_tipo(t), f, b, n);
	_os_log_impl(d, l, t, f, b, n);
}
static void my_os_log_error_impl(void *d, void *l, unsigned char t, const char *f, unsigned char *b, unsigned int n)
{
	log_("(errore) ", f, b, n);
	_os_log_error_impl(d, l, t, f, b, n);
}
static void my_os_log_fault_impl(void *d, void *l, unsigned char t, const char *f, unsigned char *b, unsigned int n)
{
	log_("(guasto) ", f, b, n);
	_os_log_fault_impl(d, l, t, f, b, n);
}
static void my_os_log_debug_impl(void *d, void *l, unsigned char t, const char *f, unsigned char *b, unsigned int n)
{
	log_("(debug) ", f, b, n);
	_os_log_debug_impl(d, l, t, f, b, n);
}
/* anche i messaggi di debug e info arrivano a _os_log_impl */
static _Bool my_os_log_type_enabled(void *l, unsigned char t)
{
	if (attiva == 2 && acceso()) return 1;
	return os_log_type_enabled(l, t);
}

static void *my_dlopen(const char *p, int m)
{
	void *h = dlopen(p, m);
	if (acceso()) riga("dlopen %s: %s", p ? p : "(null)", h ? "ok" : "NO");
	return h;
}

static int my_sysctlbyname(const char *nome, void *old, size_t *oldn, void *nuovo, size_t nn)
{
	int r = sysctlbyname(nome, old, oldn, nuovo, nn);
	if (r == 0 && nome && oldn && carica_finto() && (!strcmp(nome, "hw.model") || !strcmp(nome, "hw.product"))) {
		size_t l = strlen(finto_modello) + 1;
		if (old && *oldn >= l) memcpy(old, finto_modello, l);
		*oldn = l;
		if (acceso()) riga("sysctlbyname %s: FINTO %s", nome, finto_modello);
		return 0;
	}
	if (acceso() && nome) {
		if (r == 0 && old && oldn && *oldn == 4) riga("sysctlbyname %s = %d", nome, *(int *)old);
		else if (r == 0 && old && oldn && *oldn == 8) riga("sysctlbyname %s = %lld", nome, *(long long *)old);
		else if (r == 0 && old && oldn && *oldn > 0 && *oldn < 200 && ((char *)old)[*oldn - 1] == 0)
			riga("sysctlbyname %s = %s", nome, (char *)old);
		else riga("sysctlbyname %s: %s", nome, r == 0 ? "ok" : "NO");
	}
	return r;
}

static void nome_cf(const void *k, char *b, long n);

static int my_IOServiceOpen(io_t s, uint32_t task, uint32_t tipo, io_t *c)
{
	int kr = IOServiceOpen(s, task, tipo, c);
	if (acceso()) {
		char cl[128] = "?";
		if (IOObjectGetClass) IOObjectGetClass(s, cl);
		riga("IOServiceOpen %s tipo %u: kr %#x, connessione %u", cl, tipo, kr, c ? *c : 0);
	}
	return kr;
}

/* chiamate a IOKit in corso (per le pile): thread, connessione, selettore, da quando */
typedef unsigned int mporta;
extern mporta mach_thread_self(void);
extern int mach_port_deallocate(mporta, mporta);
extern mporta mach_task_self_;
extern long time(long *);
static struct { volatile mporta th; const char *cosa; uint32_t c, sel; long t0; } in_corso[32];
static int pile_on = -1; /* 1: c'è /usr/local/hml-video/pile.txt */
static void chiamante(const char *cosa, uint32_t c, uint32_t sel, void *ra);

static int in_corso_inizio(const char *cosa, uint32_t c, uint32_t sel)
{
	if (pile_on <= 0) return -1;
	mporta th = mach_thread_self();
	mach_port_deallocate(mach_task_self_, th);
	for (int i = 0; i < 32; i++)
		if (!in_corso[i].th && __sync_bool_compare_and_swap(&in_corso[i].th, 0, th)) {
			in_corso[i].cosa = cosa, in_corso[i].c = c, in_corso[i].sel = sel, in_corso[i].t0 = time(0);
			return i;
		}
	return -1;
}
static void in_corso_fine(int i)
{
	if (i >= 0) in_corso[i].th = 0;
}

static int my_IOConnectCallMethod(io_t c, uint32_t sel, const uint64_t *in, uint32_t nin, const void *sin, size_t nsin,
				  uint64_t *out, uint32_t *nout, void *sout, size_t *nsout)
{
	if (pile_on > 0 && acceso()) chiamante("IOConnectCallMethod", c, sel, __builtin_return_address(0));
	int slot = in_corso_inizio("CallMethod", c, sel);
	int kr = IOConnectCallMethod(c, sel, in, nin, sin, nsin, out, nout, sout, nsout);
	in_corso_fine(slot);
	if (acceso())
		riga("IOConnectCallMethod connessione %u selettore %u (in %u+%zu byte): kr %#x, out %u+%zu byte", c, sel, nin,
		     nsin, kr, nout ? *nout : 0, nsout ? *nsout : 0);
	return kr;
}

static void nome_cf(const void *k, char *b, long n)
{
	b[0] = 0;
	if (!k || !CFStringGetCString || !CFStringGetCString(k, b, n, 0x08000100u)) snprintf(b, n, "?");
}

static const void *my_IORegistryEntryCreateCFProperty(io_t e, const void *k, const void *a, uint32_t o)
{
	const void *v = IORegistryEntryCreateCFProperty(e, k, a, o);
	char kb[40];
	if (!v && carica_finto() && finto_board[0] && CFDataCreate) {
		nome_cf(k, kb, sizeof kb);
		if (!strcmp(kb, "board-id")) {
			v = CFDataCreate(0, (const unsigned char *)finto_board, (long)strlen(finto_board) + 1);
			if (acceso()) riga("IORegistryEntryCreateCFProperty board-id: FINTO %s", finto_board);
			return v;
		}
	}
	if (acceso()) {
		char b[120], cl[128] = "?";
		nome_cf(k, b, sizeof b);
		if (IOObjectGetClass) IOObjectGetClass(e, cl);
		riga("IORegistryEntryCreateCFProperty %s.%s: %s", cl, b, v ? "c'e" : "manca");
	}
	return v;
}

static const void *my_IORegistryEntrySearchCFProperty(io_t e, const char *piano, const void *k, const void *a, uint32_t o)
{
	const void *v = IORegistryEntrySearchCFProperty(e, piano, k, a, o);
	char kb[40];
	if (!v && carica_finto() && finto_board[0] && CFDataCreate) {
		nome_cf(k, kb, sizeof kb);
		if (!strcmp(kb, "board-id")) {
			v = CFDataCreate(0, (const unsigned char *)finto_board, (long)strlen(finto_board) + 1);
			if (acceso()) riga("IORegistryEntrySearchCFProperty board-id: FINTO %s", finto_board);
			return v;
		}
	}
	if (acceso()) {
		char b[120], cl[128] = "?";
		nome_cf(k, b, sizeof b);
		if (IOObjectGetClass) IOObjectGetClass(e, cl);
		riga("IORegistryEntrySearchCFProperty %s.%s (%s, %#x): %s", cl, b, piano ? piano : "-", o, v ? "c'e" : "manca");
	}
	return v;
}

static void *my_IOServiceMatching(const char *n)
{
	if (acceso()) riga("IOServiceMatching %s", n ? n : "(null)");
	return IOServiceMatching(n);
}
static void *my_IOServiceNameMatching(const char *n)
{
	if (acceso()) riga("IOServiceNameMatching %s", n ? n : "(null)");
	return IOServiceNameMatching(n);
}

/* ------------------------------ varianti di IOConnectCall e pile dei thread ------------------------------ */
extern int IOConnectCallStructMethod(io_t, uint32_t, const void *, size_t, void *, size_t *) DEBOLE;
extern int IOConnectCallScalarMethod(io_t, uint32_t, const uint64_t *, uint32_t, uint64_t *, uint32_t *) DEBOLE;
extern int IOConnectCallAsyncMethod(io_t, uint32_t, mporta, uint64_t *, uint32_t, const uint64_t *, uint32_t, const void *,
				    size_t, uint64_t *, uint32_t *, void *, size_t *) DEBOLE;
extern int IOConnectCallAsyncStructMethod(io_t, uint32_t, mporta, uint64_t *, uint32_t, const void *, size_t, void *,
					  size_t *) DEBOLE;
extern int IOConnectCallAsyncScalarMethod(io_t, uint32_t, mporta, uint64_t *, uint32_t, const uint64_t *, uint32_t,
					  uint64_t *, uint32_t *) DEBOLE;
extern int IOConnectMapMemory64(io_t, uint32_t, mporta, uint64_t *, uint64_t *, uint32_t) DEBOLE;

static int dettagli(void)
{
	return pile_on > 0 && acceso();
}

/* chi chiama (immagine+scostamento, simbolo esportato): una riga la prima volta per ogni connessione e selettore */
static void nome_ind(uint64_t a, char *b, size_t n);
static void chiamante(const char *cosa, uint32_t c, uint32_t sel, void *ra)
{
	static uint64_t visti[64];
	static int nvisti;
	uint64_t k = (uint64_t)c << 32 | sel;
	for (int i = 0; i < nvisti; i++)
		if (visti[i] == k) return;
	if (nvisti < 64) visti[nvisti++] = k;
	char b[200];
	nome_ind((uint64_t)ra, b, sizeof b);
	riga("%s connessione %u selettore %u: chiamato da %s", cosa, c, sel, b);
}

static int my_IOConnectCallStructMethod(io_t c, uint32_t sel, const void *in, size_t nin, void *out, size_t *nout)
{
	if (dettagli()) chiamante("IOConnectCallStructMethod", c, sel, __builtin_return_address(0));
	int slot = in_corso_inizio("CallStructMethod", c, sel);
	int kr = IOConnectCallStructMethod(c, sel, in, nin, out, nout);
	in_corso_fine(slot);
	if (dettagli())
		riga("IOConnectCallStructMethod connessione %u selettore %u (in %zu byte): kr %#x, out %zu byte", c, sel, nin, kr,
		     nout ? *nout : 0);
	return kr;
}
static int my_IOConnectCallScalarMethod(io_t c, uint32_t sel, const uint64_t *in, uint32_t nin, uint64_t *out, uint32_t *nout)
{
	if (dettagli()) chiamante("IOConnectCallScalarMethod", c, sel, __builtin_return_address(0));
	int slot = in_corso_inizio("CallScalarMethod", c, sel);
	int kr = IOConnectCallScalarMethod(c, sel, in, nin, out, nout);
	in_corso_fine(slot);
	if (dettagli())
		riga("IOConnectCallScalarMethod connessione %u selettore %u (in %u): kr %#x, out %u", c, sel, nin, kr, nout ? *nout : 0);
	return kr;
}
static int my_IOConnectCallAsyncMethod(io_t c, uint32_t sel, mporta w, uint64_t *ref, uint32_t nref, const uint64_t *in,
				       uint32_t nin, const void *sin, size_t nsin, uint64_t *out, uint32_t *nout, void *sout,
				       size_t *nsout)
{
	if (dettagli()) chiamante("IOConnectCallAsyncMethod", c, sel, __builtin_return_address(0));
	int slot = in_corso_inizio("CallAsyncMethod", c, sel);
	int kr = IOConnectCallAsyncMethod(c, sel, w, ref, nref, in, nin, sin, nsin, out, nout, sout, nsout);
	in_corso_fine(slot);
	if (dettagli()) riga("IOConnectCallAsyncMethod connessione %u selettore %u (in %u+%zu byte): kr %#x", c, sel, nin, nsin, kr);
	return kr;
}
static int my_IOConnectCallAsyncStructMethod(io_t c, uint32_t sel, mporta w, uint64_t *ref, uint32_t nref, const void *in,
					     size_t nin, void *out, size_t *nout)
{
	if (dettagli()) chiamante("IOConnectCallAsyncStructMethod", c, sel, __builtin_return_address(0));
	int slot = in_corso_inizio("CallAsyncStructMethod", c, sel);
	int kr = IOConnectCallAsyncStructMethod(c, sel, w, ref, nref, in, nin, out, nout);
	in_corso_fine(slot);
	if (dettagli()) riga("IOConnectCallAsyncStructMethod connessione %u selettore %u (in %zu byte): kr %#x", c, sel, nin, kr);
	return kr;
}
static int my_IOConnectCallAsyncScalarMethod(io_t c, uint32_t sel, mporta w, uint64_t *ref, uint32_t nref,
					     const uint64_t *in, uint32_t nin, uint64_t *out, uint32_t *nout)
{
	if (dettagli()) chiamante("IOConnectCallAsyncScalarMethod", c, sel, __builtin_return_address(0));
	int slot = in_corso_inizio("CallAsyncScalarMethod", c, sel);
	int kr = IOConnectCallAsyncScalarMethod(c, sel, w, ref, nref, in, nin, out, nout);
	in_corso_fine(slot);
	if (dettagli()) riga("IOConnectCallAsyncScalarMethod connessione %u selettore %u (in %u): kr %#x", c, sel, nin, kr);
	return kr;
}
static int my_IOConnectMapMemory64(io_t c, uint32_t tipo, mporta t, uint64_t *ind, uint64_t *mis, uint32_t op)
{
	int kr = IOConnectMapMemory64(c, tipo, t, ind, mis, op);
	if (dettagli())
		riga("IOConnectMapMemory64 connessione %u tipo %u: kr %#x, %llu byte", c, tipo, kr,
		     mis ? (unsigned long long)*mis : 0ULL);
	return kr;
}

typedef struct { const char *dli_fname; void *dli_fbase; const char *dli_sname; void *dli_saddr; } dl_info_t;
extern int dladdr(const void *, dl_info_t *);
extern int task_threads(mporta, mporta **, unsigned *);
extern int thread_get_state(mporta, int, unsigned *, unsigned *);
extern int vm_read_overwrite(mporta, uint64_t, uint64_t, uint64_t, uint64_t *);
extern int vm_deallocate(mporta, uint64_t, uint64_t);
extern int pthread_create(void **, const void *, void *(*)(void *), void *);
extern int pthread_detach(void *);
extern void *pthread_from_mach_thread_np(mporta);
extern int pthread_getname_np(void *, char *, size_t);
extern unsigned int sleep(unsigned int);
extern long read(int, void *, size_t);
extern int close(int);

static void nome_ind(uint64_t a, char *b, size_t n)
{
	dl_info_t i;
	if (a && dladdr((const void *)a, &i) && i.dli_fname) {
		const char *f = i.dli_fname;
		for (const char *c = f; *c; c++)
			if (*c == '/') f = c + 1;
		uint64_t base = (uint64_t)i.dli_fbase;
		if (i.dli_sname && i.dli_saddr)
			snprintf(b, n, "%s+%#llx (%s+%#llx)", f, (unsigned long long)(a - base), i.dli_sname,
				 (unsigned long long)(a - (uint64_t)i.dli_saddr));
		else
			snprintf(b, n, "%s+%#llx", f, (unsigned long long)(a - base));
	} else {
		snprintf(b, n, "%#llx", (unsigned long long)a);
	}
}

static int leggi8(uint64_t a, uint64_t *v)
{
	uint64_t n = 0;
	return a && !(a & 7) && vm_read_overwrite(mach_task_self_, a, 8, (uint64_t)v, &n) == 0 && n == 8;
}

static void pile(int giro)
{
	mporta *th = 0, io = mach_thread_self();
	unsigned nth = 0;
	mach_port_deallocate(mach_task_self_, io);
	if (task_threads(mach_task_self_, &th, &nth)) return;
	riga_pila("--- pile, giro %d: %u thread ---", giro, nth);
	for (int i = 0; i < 32; i++)
		if (in_corso[i].th)
			riga_pila("in corso: thread %#x IOConnect%s connessione %u selettore %u da %ld s", in_corso[i].th,
				  in_corso[i].cosa, in_corso[i].c, in_corso[i].sel, time(0) - in_corso[i].t0);
	for (unsigned t = 0; t < nth; t++) {
		if (th[t] == io) {
			mach_port_deallocate(mach_task_self_, th[t]);
			continue;
		}
		unsigned st[42], n = 42; /* x86_THREAD_STATE64 */
		char nome[64] = "";
		void *pt = pthread_from_mach_thread_np(th[t]);
		if (pt) pthread_getname_np(pt, nome, sizeof nome);
		if (thread_get_state(th[t], 4, st, &n) == 0) {
			uint64_t r[21], ret = 0;
			memcpy(r, st, sizeof r);
			uint64_t rip = r[16], rbp = r[6], rsp = r[7];
			char b[200];
			nome_ind(rip, b, sizeof b);
			riga_pila("thread %u %#x <%s>: rip %s", t, th[t], nome, b);
			if (leggi8(rsp, &ret)) {
				nome_ind(ret, b, sizeof b);
				riga_pila("   [rsp] %s", b);
			}
			for (int k = 0; k < 18 && rbp; k++) {
				uint64_t su = 0, prec = 0;
				if (!leggi8(rbp + 8, &su) || !leggi8(rbp, &prec) || !su) break;
				nome_ind(su, b, sizeof b);
				riga_pila("   #%d %s", k, b);
				if (prec <= rbp) break;
				rbp = prec;
			}
		}
		mach_port_deallocate(mach_task_self_, th[t]);
	}
	vm_deallocate(mach_task_self_, (uint64_t)th, nth * sizeof(mporta));
}

static unsigned pile_secondi[8];
static void *pile_thread(void *a)
{
	(void)a;
	unsigned fatto = 0;
	for (int i = 0; i < 8 && pile_secondi[i]; i++) {
		if (pile_secondi[i] > fatto) sleep(pile_secondi[i] - fatto);
		fatto = pile_secondi[i];
		pile(i + 1);
	}
	return 0;
}

static int finisce(const char *s, const char *coda)
{
	size_t a = strlen(s), b = strlen(coda);
	return a >= b && !strcmp(s + a - b, coda);
}

__attribute__((constructor)) static void pile_avvio(int argc, char **argv)
{
	pile_on = 0;
	int f = open("/usr/local/hml-video/pile.txt", 0);
	if (f < 0) return;
	char b[128];
	long n = read(f, b, sizeof b - 1);
	close(f);
	if (n <= 0) return;
	b[n] = 0;
	pile_on = 1;
	const char *pr = getprogname();
	int enc = finisce(pr, "VTEncoderXPCService") || finisce(pr, "VTEncoderXPCService.originale");
	int cod = !strcmp(pr, "HMLProvaVideo") && argc >= 2 && !strcmp(argv[1], "cod");
	if (!enc && !cod) return;
	int k = 0;
	for (char *c = b; *c && k < 8;) {
		while (*c == ' ' || *c == '\n') c++;
		if (!*c) break;
		pile_secondi[k++] = (unsigned)atoi(c);
		while (*c && *c != ' ' && *c != '\n') c++;
	}
	void *t = 0;
	if (k && pthread_create(&t, 0, pile_thread, 0) == 0) pthread_detach(t);
}

#define INTERPONI(nuova, vecchia) \
	__attribute__((used)) static const struct { const void *n, *v; } interponi_##vecchia \
		__attribute__((section("__DATA,__interpose"))) = {(const void *)&nuova, (const void *)&vecchia};
INTERPONI(my_os_log_impl, _os_log_impl)
INTERPONI(my_os_log_error_impl, _os_log_error_impl)
INTERPONI(my_os_log_fault_impl, _os_log_fault_impl)
INTERPONI(my_os_log_debug_impl, _os_log_debug_impl)
INTERPONI(my_os_log_type_enabled, os_log_type_enabled)
INTERPONI(my_dlopen, dlopen)
INTERPONI(my_sysctlbyname, sysctlbyname)
INTERPONI(my_IOServiceOpen, IOServiceOpen)
INTERPONI(my_IOConnectCallMethod, IOConnectCallMethod)
INTERPONI(my_IORegistryEntryCreateCFProperty, IORegistryEntryCreateCFProperty)
INTERPONI(my_IORegistryEntrySearchCFProperty, IORegistryEntrySearchCFProperty)
INTERPONI(my_IOServiceMatching, IOServiceMatching)
INTERPONI(my_IOServiceNameMatching, IOServiceNameMatching)
INTERPONI(my_IOConnectCallStructMethod, IOConnectCallStructMethod)
INTERPONI(my_IOConnectCallScalarMethod, IOConnectCallScalarMethod)
INTERPONI(my_IOConnectCallAsyncMethod, IOConnectCallAsyncMethod)
INTERPONI(my_IOConnectCallAsyncStructMethod, IOConnectCallAsyncStructMethod)
INTERPONI(my_IOConnectCallAsyncScalarMethod, IOConnectCallAsyncScalarMethod)
INTERPONI(my_IOConnectMapMemory64, IOConnectMapMemory64)
