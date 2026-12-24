/*
 * HMLGLSonda.dylib — copia della sonda di HMLProvaVideo per la prova OpenGL. Si carica in HMLProvaGL con
 * DYLD_INSERT_LIBRARIES (servizio di launchd) e, quando HML_GLSONDA=1 (2: anche i messaggi di debug e info), scrive
 * sulla console cosa fanno OpenGL e il driver GL nel processo: messaggi di sistema (os_log, anche con i valori), dlopen,
 * apertura dei servizi di IOKit e chiamate ai loro metodi (anche Struct e Scalar), proprietà del registro lette,
 * sysctl. Ogni riga comincia con «HMLGLSONDA[pid programma]». Al massimo HML_GLSONDA_RIGHE righe per processo
 * (predefinite 500). Solo testo ASCII.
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
extern int IOConnectCallStructMethod(io_t, uint32_t, const void *, size_t, void *, size_t *) DEBOLE;
extern int IOConnectCallScalarMethod(io_t, uint32_t, const uint64_t *, uint32_t, uint64_t *, uint32_t *) DEBOLE;
extern int IOObjectGetClass(io_t, char *) DEBOLE;
extern const void *IORegistryEntryCreateCFProperty(io_t, const void *, const void *, uint32_t) DEBOLE;
extern const void *IORegistryEntrySearchCFProperty(io_t, const char *, const void *, const void *, uint32_t) DEBOLE;
extern void *IOServiceMatching(const char *) DEBOLE;
extern void *IOServiceNameMatching(const char *) DEBOLE;
extern int CFStringGetCString(const void *, char *, long, uint32_t) DEBOLE;
extern const void *CFCopyDescription(const void *) DEBOLE;
extern void CFRelease(const void *) DEBOLE;

static int attiva = -1, righe, limite = 500, fd = -1, dentro;
struct tv_ { long s; int us; };
extern int gettimeofday(struct tv_ *, void *);
static long t_inizio = -1;

/* millisecondi dalla prima riga del processo (per vedere dove si perde il tempo) */
static long ms_(void)
{
	struct tv_ t;
	gettimeofday(&t, 0);
	long m = t.s * 1000 + t.us / 1000;
	if (t_inizio < 0) t_inizio = m;
	return m - t_inizio;
}

static int acceso(void)
{
	if (attiva < 0) {
		const char *e = getenv("HML_GLSONDA");
		attiva = e ? atoi(e) : 0; /* 1: os_log normali ed errori; 2: anche debug e info */
		const char *l = getenv("HML_GLSONDA_RIGHE");
		if (l) limite = atoi(l);
	}
	return attiva && righe < limite;
}

static void riga(const char *fmt, ...)
{
	char b[900];
	int n = snprintf(b, sizeof b, "HMLGLSONDA[%d %s] +%ld ms ", getpid(), getprogname(), ms_());
	va_list ap;
	va_start(ap, fmt);
	int m = vsnprintf(b + n, sizeof b - n - 2, fmt, ap);
	va_end(ap);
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
	if (++righe == limite) {
		char f[] = "HMLGLSONDA: limite di righe raggiunto\n";
		write(fd, f, sizeof f - 1);
	}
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
	if (acceso() && nome) {
		if (r == 0 && old && oldn && *oldn == 4) riga("sysctlbyname %s = %d", nome, *(int *)old);
		else if (r == 0 && old && oldn && *oldn == 8) riga("sysctlbyname %s = %lld", nome, *(long long *)old);
		else if (r == 0 && old && oldn && *oldn > 0 && *oldn < 200 && ((char *)old)[*oldn - 1] == 0)
			riga("sysctlbyname %s = %s", nome, (char *)old);
		else riga("sysctlbyname %s: %s", nome, r == 0 ? "ok" : "NO");
	}
	return r;
}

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

static uint32_t ult_n;
static int ripetuta(io_t c, uint32_t sel, int kr);

static int my_IOConnectCallMethod(io_t c, uint32_t sel, const uint64_t *in, uint32_t nin, const void *sin, size_t nsin,
				  uint64_t *out, uint32_t *nout, void *sout, size_t *nsout)
{
	int kr = IOConnectCallMethod(c, sel, in, nin, sin, nsin, out, nout, sout, nsout);
	if (acceso() && !ripetuta(c, sel, kr))
		riga("IOConnectCallMethod connessione %u selettore %u (in %u+%zu byte): kr %#x, out %u+%zu byte (volta %u)", c,
		     sel, nin, nsin, kr, nout ? *nout : 0, nsout ? *nsout : 0, ult_n);
	return kr;
}

/* il driver GL e IOAccelerator chiamano il kernel soprattutto cosi': si contano le ripetizioni uguali */
static uint32_t ult_c, ult_sel;
static int ult_kr;
static int ripetuta(io_t c, uint32_t sel, int kr)
{
	if (c == ult_c && sel == ult_sel && kr == ult_kr) {
		ult_n++;
		return ult_n > 3 && (ult_n & (ult_n - 1)); /* mostra la 1a, 2a, 3a, 4a, 8a, 16a... */
	}
	ult_c = c, ult_sel = sel, ult_kr = kr, ult_n = 1;
	return 0;
}

static int my_IOConnectCallStructMethod(io_t c, uint32_t sel, const void *in, size_t nin, void *out, size_t *nout)
{
	int kr = IOConnectCallStructMethod(c, sel, in, nin, out, nout);
	if (acceso() && !ripetuta(c, sel, kr))
		riga("IOConnectCallStructMethod connessione %u selettore %u (in %zu byte): kr %#x, out %zu byte (volta %u)", c,
		     sel, nin, kr, nout ? *nout : 0, ult_n);
	return kr;
}

static int my_IOConnectCallScalarMethod(io_t c, uint32_t sel, const uint64_t *in, uint32_t nin, uint64_t *out,
					uint32_t *nout)
{
	int kr = IOConnectCallScalarMethod(c, sel, in, nin, out, nout);
	if (acceso() && !ripetuta(c, sel, kr))
		riga("IOConnectCallScalarMethod connessione %u selettore %u (in %u): kr %#x, out %u (volta %u)", c, sel, nin,
		     kr, nout ? *nout : 0, ult_n);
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

/* quali servizi di launchd cercano OpenGL e il driver (per esempio il compilatore com.apple.cvmsServ) */
extern void *xpc_connection_create_mach_service(const char *, void *, uint64_t) DEBOLE;
extern int bootstrap_look_up(uint32_t, const char *, uint32_t *) DEBOLE;
static void *my_xpc_connection_create_mach_service(const char *n, void *q, uint64_t f)
{
	void *c = xpc_connection_create_mach_service(n, q, f);
	if (acceso()) riga("xpc_connection_create_mach_service %s (opzioni %#llx): %s", n ? n : "(null)",
			   (unsigned long long)f, c ? "ok" : "NO");
	return c;
}
static int my_bootstrap_look_up(uint32_t bp, const char *n, uint32_t *sp)
{
	int kr = bootstrap_look_up(bp, n, sp);
	if (acceso()) riga("bootstrap_look_up %s: kr %#x", n ? n : "(null)", kr);
	return kr;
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
INTERPONI(my_IOConnectCallStructMethod, IOConnectCallStructMethod)
INTERPONI(my_IOConnectCallScalarMethod, IOConnectCallScalarMethod)
INTERPONI(my_IORegistryEntryCreateCFProperty, IORegistryEntryCreateCFProperty)
INTERPONI(my_IORegistryEntrySearchCFProperty, IORegistryEntrySearchCFProperty)
INTERPONI(my_IOServiceMatching, IOServiceMatching)
INTERPONI(my_xpc_connection_create_mach_service, xpc_connection_create_mach_service)
INTERPONI(my_bootstrap_look_up, bootstrap_look_up)
INTERPONI(my_IOServiceNameMatching, IOServiceNameMatching)
