/*
 * HMLVideoSonda.dylib — si carica in HMLProvaVideo con DYLD_INSERT_LIBRARIES (servizio di launchd) e, quando
 * HML_SONDA=1 (2: anche i messaggi di debug e info), scrive sulla console cosa fanno i framework video nel processo: messaggi di sistema (os_log, anche
 * con i valori), dlopen, apertura dei servizi di IOKit e chiamate ai loro metodi, proprietà del
 * registro lette, sysctl. Ogni riga comincia con «HMLSONDA[pid programma]». Al massimo HML_SONDA_RIGHE righe per processo
 * (predefinite 500). Solo testo ASCII.
 * HML_SONDA_FINTO=MODELLO:BOARD-ID (solo per le prove): ai framework del processo dà quel modello in hw.model e hw.product
 * (sysctlbyname e sysctl CTL_HW/HW_MODEL) e nel «model» della piattaforma (IOPlatformExpertDevice), e quel board-id quando
 * lo cercano nel registro e non c'è (per vedere se AppleGVA sceglie l'hardware per modello). MODELLO «-» = il modello
 * resta quello vero (solo il board-id); BOARD-ID «-» o vuoto = nessun board-id.
 * HML_SONDA=3 (per WindowServer): solo l'identità chiesta (con il chiamante) e le chiamate ai client del framebuffer
 * (selettore, argomenti, risposta, durata; la riga «inizio» prima del cambio di modo, selettore 4), niente os_log.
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
extern int sysctl(int *, unsigned, void *, size_t *, void *, size_t);
struct hml_tempo { long s; int us; int pad; };
extern int gettimeofday(struct hml_tempo *, void *);
typedef struct { const char *dli_fname; void *dli_fbase; const char *dli_sname; void *dli_saddr; } hml_dl_info;
extern int dladdr(const void *, hml_dl_info *);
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
extern int IOConnectCallScalarMethod(io_t, uint32_t, const uint64_t *, uint32_t, uint64_t *, uint32_t *) DEBOLE;
extern int IOConnectCallStructMethod(io_t, uint32_t, const void *, size_t, void *, size_t *) DEBOLE;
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
extern char *strstr(const char *, const char *);
extern void *memcpy(void *, const void *, size_t);

static int attiva = -1, righe, limite = 500, fd = -1, dentro;
static char finto_modello[64], finto_board[64];
static int finto = -1;
static struct hml_tempo t0;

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
			/* «-» = quella parte resta vera */
			if (!strcmp(finto_modello, "-")) finto_modello[0] = 0;
			if (!strcmp(finto_board, "-")) finto_board[0] = 0;
			finto = finto_modello[0] || finto_board[0];
		}
	}
	return finto;
}
static int finto_mod(void) { return carica_finto() && finto_modello[0]; }

static void riga(const char *fmt, ...);
static int acceso(void)
{
	if (attiva < 0) {
		const char *e = getenv("HML_SONDA");
		attiva = e ? atoi(e) : 0; /* 1: os_log normali ed errori; 2: anche debug e info */
		const char *l = getenv("HML_SONDA_RIGHE");
		if (l) limite = atoi(l);
		gettimeofday(&t0, 0);
		if (attiva == 3) {
			/* per mettere in fila i processi: da quanto è acceso il sistema */
			struct hml_tempo avvio = {0, 0, 0};
			size_t n = sizeof avvio;
			if (sysctlbyname("kern.boottime", &avvio, &n, 0, 0) == 0 && avvio.s)
				riga("sonda attiva: %ld s dall'avvio del sistema", t0.s - avvio.s);
		}
	}
	return attiva && righe < limite;
}
/* HML_SONDA=3: solo identità e framebuffer */
static int generale(void) { return acceso() && attiva != 3; }
static long ms(void)
{
	struct hml_tempo t;
	gettimeofday(&t, 0);
	return (t.s - t0.s) * 1000 + (t.us - t0.us) / 1000;
}
/* nome del chiamante: immagine:simbolo+distanza (simboli esportati più vicini) */
static void chiamante(const void *ra, char *b, size_t n)
{
	hml_dl_info d;
	if (!ra || !dladdr(ra, &d) || !d.dli_fname) {
		snprintf(b, n, "%p", ra);
		return;
	}
	const char *f = d.dli_fname, *t = f;
	for (; *t; t++)
		if (*t == '/') f = t + 1;
	if (d.dli_sname && d.dli_saddr)
		snprintf(b, n, "%s:%s+0x%lx", f, d.dli_sname, (unsigned long)((const char *)ra - (const char *)d.dli_saddr));
	else
		snprintf(b, n, "%s+0x%lx", f, (unsigned long)((const char *)ra - (const char *)d.dli_fbase));
}

static void riga(const char *fmt, ...)
{
	char b[900];
	int n = attiva == 3 ? snprintf(b, sizeof b, "HMLSONDA[%d %s] %ld ms: ", getpid(), getprogname(), ms())
			    : snprintf(b, sizeof b, "HMLSONDA[%d %s] ", getpid(), getprogname());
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
		char f[] = "HMLSONDA: limite di righe raggiunto\n";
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
	if (!fmt || dentro || !generale()) return;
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
	if (generale()) riga("dlopen %s: %s", p ? p : "(null)", h ? "ok" : "NO");
	return h;
}

static int finto_sysctl(const char *nome, void *old, size_t *oldn, int r, const void *ra)
{
	if (r != 0 || !oldn || !finto_mod()) return 0;
	size_t l = strlen(finto_modello) + 1;
	if (old && *oldn >= l) memcpy(old, finto_modello, l);
	*oldn = l;
	if (acceso()) {
		char c[200];
		chiamante(ra, c, sizeof c);
		riga("identita: %s FINTO %s (chiamante %s)", nome, finto_modello, c);
	}
	return 1;
}

static int my_sysctlbyname(const char *nome, void *old, size_t *oldn, void *nuovo, size_t nn)
{
	int r = sysctlbyname(nome, old, oldn, nuovo, nn);
	int id = nome && (!strcmp(nome, "hw.model") || !strcmp(nome, "hw.product"));
	if (id && finto_sysctl(nome, old, oldn, r, __builtin_return_address(0)))
		return 0;
	if (id && attiva == 3 && acceso()) {
		char c[200];
		chiamante(__builtin_return_address(0), c, sizeof c);
		riga("identita: sysctlbyname %s = %s (chiamante %s)", nome, r == 0 && old ? (char *)old : "?", c);
		return r;
	}
	if (generale() && nome) {
		if (r == 0 && old && oldn && *oldn == 4) riga("sysctlbyname %s = %d", nome, *(int *)old);
		else if (r == 0 && old && oldn && *oldn == 8) riga("sysctlbyname %s = %lld", nome, *(long long *)old);
		else if (r == 0 && old && oldn && *oldn > 0 && *oldn < 200 && ((char *)old)[*oldn - 1] == 0)
			riga("sysctlbyname %s = %s", nome, (char *)old);
		else riga("sysctlbyname %s: %s", nome, r == 0 ? "ok" : "NO");
	}
	return r;
}

/* sysctl con i numeri: CTL_HW (6), HW_MODEL (2), come fa CoreDisplay in isSkylakeMacBook */
static int my_sysctl(int *mib, unsigned n, void *old, size_t *oldn, void *nuovo, size_t nn)
{
	int r = sysctl(mib, n, old, oldn, nuovo, nn);
	if (mib && n >= 2 && mib[0] == 6 && mib[1] == 2) {
		if (finto_sysctl("sysctl CTL_HW.HW_MODEL", old, oldn, r, __builtin_return_address(0)))
			return 0;
		if (acceso()) {
			char c[200];
			chiamante(__builtin_return_address(0), c, sizeof c);
			riga("identita: sysctl CTL_HW.HW_MODEL = %s (chiamante %s)", r == 0 && old ? (char *)old : "?", c);
		}
	}
	return r;
}

static void nome_cf(const void *k, char *b, long n);

/* connessioni aperte: di quale classe sono (per seguire quelle del framebuffer) */
#define NCONN 256
static struct { io_t c; char fb; char cl[40]; } conn[NCONN];
static int nconn, fb_righe, fb_cursore;
static int conn_fb(io_t c)
{
	for (int i = 0; i < nconn && i < NCONN; i++)
		if (conn[i].c == c) return conn[i].fb;
	return 0;
}

static int my_IOServiceOpen(io_t s, uint32_t task, uint32_t tipo, io_t *c)
{
	int kr = IOServiceOpen(s, task, tipo, c);
	char cl[128] = "?";
	if (IOObjectGetClass) IOObjectGetClass(s, cl);
	if (kr == 0 && c) {
		int i = __atomic_fetch_add(&nconn, 1, __ATOMIC_RELAXED);
		if (i < NCONN) {
			conn[i].c = *c;
			conn[i].fb = strstr(cl, "Framebuffer") != 0 && !strstr(cl, "Client");
			size_t j = 0;
			for (; cl[j] && j < sizeof conn[i].cl - 1; j++) conn[i].cl[j] = cl[j];
			conn[i].cl[j] = 0;
		}
	}
	if (generale() || (attiva == 3 && acceso() && strstr(cl, "Framebuffer")))
		riga("IOServiceOpen %s tipo %u: kr %#x, connessione %u", cl, tipo, kr, c ? *c : 0);
	return kr;
}

static void quattro(char *b, uint64_t v)
{
	/* un attributo di IOFramebuffer è un codice di 4 lettere: lo si scrive anche così */
	b[0] = 0;
	if (v >> 32) return;
	char t[5];
	for (int i = 0; i < 4; i++) {
		char c = (char)(v >> (24 - 8 * i));
		if (c < 32 || c > 126) return;
		t[i] = c;
	}
	t[4] = 0;
	snprintf(b, 12, " '%s'", t);
}

static void fb_traccia(int fase, io_t c, uint32_t sel, const uint64_t *in, uint32_t nin, const void *sin, size_t nsin,
		       const uint64_t *out, const uint32_t *nout, const void *sout, const size_t *nsout, int kr, long dur)
{
	if (!acceso()) return;
	/* il cursore (selettori 0xc e 0xd) lo chiamano centinaia di volte: solo il conteggio */
	if (sel == 0xc || sel == 0xd) {
		int k = __atomic_add_fetch(&fb_cursore, 1, __ATOMIC_RELAXED);
		if (fase && (k == 1 || k % 500 == 0)) riga("fb %u: cursore (selettori 0xc/0xd): %d chiamate", c, k);
		return;
	}
	if (__atomic_fetch_add(&fb_righe, 1, __ATOMIC_RELAXED) > 700) return;
	char a[200], x[12];
	int n = 0;
	a[0] = 0;
	for (uint32_t i = 0; i < nin && i < 4 && n < (int)sizeof a - 40; i++) {
		quattro(x, in[i]);
		n += snprintf(a + n, sizeof a - n, "%s0x%llx%s", i ? " " : "", (unsigned long long)in[i], x);
	}
	if (fase == 0) {
		riga("fb %u: selettore %u INIZIO, ingresso [%s] + %zu byte", c, sel, a, nsin);
		return;
	}
	char o[300];
	int m = 0;
	o[0] = 0;
	if (nout)
		for (uint32_t i = 0; i < *nout && i < 4 && m < (int)sizeof o - 40; i++) {
			quattro(x, out[i]);
			m += snprintf(o + m, sizeof o - m, "%s0x%llx%s", i ? " " : "", (unsigned long long)out[i], x);
		}
	/* strutture: le prime parole (modo: larghezza, altezza, frequenza 16.16, profondità, opzioni; tempi dettagliati:
	   si vedono larghezza e altezza attive e scalate) */
	const uint32_t *w = (const uint32_t *)(sout ? sout : sin);
	size_t nw = (sout && nsout ? *nsout : (!sout ? nsin : 0)) / 4;
	if (kr == 0 && w && nw)
		for (size_t i = 0; i < nw && i < 24 && m < (int)sizeof o - 16; i++)
			m += snprintf(o + m, sizeof o - m, "%s%u", i ? "," : (m ? " | parole " : "parole "), w[i]);
	riga("fb %u: selettore %u [%s] + %zu byte -> kr %#x, %ld ms, uscita [%s]", c, sel, a, nsin, kr, dur, o);
}

static int my_IOConnectCallMethod(io_t c, uint32_t sel, const uint64_t *in, uint32_t nin, const void *sin, size_t nsin,
				  uint64_t *out, uint32_t *nout, void *sout, size_t *nsout)
{
	int fb = conn_fb(c);
	long t = 0;
	if (fb) {
		t = ms();
		if (sel == 4) fb_traccia(0, c, sel, in, nin, sin, nsin, 0, 0, 0, 0, 0, 0);
	}
	int kr = IOConnectCallMethod(c, sel, in, nin, sin, nsin, out, nout, sout, nsout);
	if (fb) fb_traccia(1, c, sel, in, nin, sin, nsin, out, nout, sout, nsout, kr, ms() - t);
	else if (generale())
		riga("IOConnectCallMethod connessione %u selettore %u (in %u+%zu byte): kr %#x, out %u+%zu byte", c, sel, nin,
		     nsin, kr, nout ? *nout : 0, nsout ? *nsout : 0);
	return kr;
}
static int my_IOConnectCallScalarMethod(io_t c, uint32_t sel, const uint64_t *in, uint32_t nin, uint64_t *out, uint32_t *nout)
{
	int fb = conn_fb(c);
	long t = fb ? ms() : 0;
	if (fb && sel == 4) fb_traccia(0, c, sel, in, nin, 0, 0, 0, 0, 0, 0, 0, 0);
	int kr = IOConnectCallScalarMethod(c, sel, in, nin, out, nout);
	if (fb) fb_traccia(1, c, sel, in, nin, 0, 0, out, nout, 0, 0, kr, ms() - t);
	return kr;
}
static int my_IOConnectCallStructMethod(io_t c, uint32_t sel, const void *sin, size_t nsin, void *sout, size_t *nsout)
{
	int fb = conn_fb(c);
	long t = fb ? ms() : 0;
	if (fb && sel == 4) fb_traccia(0, c, sel, 0, 0, sin, nsin, 0, 0, 0, 0, 0, 0);
	int kr = IOConnectCallStructMethod(c, sel, sin, nsin, sout, nsout);
	if (fb) fb_traccia(1, c, sel, 0, 0, sin, nsin, 0, 0, sout, nsout, kr, ms() - t);
	return kr;
}

static void nome_cf(const void *k, char *b, long n)
{
	b[0] = 0;
	if (!k || !CFStringGetCString || !CFStringGetCString(k, b, n, 0x08000100u)) snprintf(b, n, "?");
}

/* board-id quando manca, «model» della piattaforma; v = la risposta vera */
static const void *finta_proprieta(io_t e, const void *k, const void *v, const char *come, const void *ra)
{
	if (!carica_finto() || !CFDataCreate || !k) return v;
	char kb[40], cl[128] = "?";
	nome_cf(k, kb, sizeof kb);
	const char *val = 0;
	if (!v && finto_board[0] && !strcmp(kb, "board-id")) val = finto_board;
	if (v && finto_modello[0] && !strcmp(kb, "model")) {
		if (IOObjectGetClass) IOObjectGetClass(e, cl);
		if (strstr(cl, "PlatformExpert")) val = finto_modello;
	}
	if (!val) return v;
	if (v && CFRelease) CFRelease(v);
	if (acceso()) {
		char c[200];
		chiamante(ra, c, sizeof c);
		riga("identita: %s %s FINTO %s (chiamante %s)", come, kb, val, c);
	}
	return CFDataCreate(0, (const unsigned char *)val, (long)strlen(val) + 1);
}
static int id_chiave(const void *k)
{
	char kb[40];
	nome_cf(k, kb, sizeof kb);
	return !strcmp(kb, "board-id") || !strcmp(kb, "model") || !strcmp(kb, "target-type") || !strcmp(kb, "compatible");
}

static const void *my_IORegistryEntryCreateCFProperty(io_t e, const void *k, const void *a, uint32_t o)
{
	const void *v = IORegistryEntryCreateCFProperty(e, k, a, o);
	const void *f = finta_proprieta(e, k, v, "proprieta", __builtin_return_address(0));
	if (f != v || !acceso()) return f;
	if (generale() || id_chiave(k)) {
		char b[120], cl[128] = "?", c[200] = "";
		nome_cf(k, b, sizeof b);
		if (IOObjectGetClass) IOObjectGetClass(e, cl);
		if (attiva == 3) chiamante(__builtin_return_address(0), c, sizeof c);
		riga("%sIORegistryEntryCreateCFProperty %s.%s: %s%s%s%s", attiva == 3 ? "identita: " : "", cl, b,
		     v ? "c'e" : "manca", c[0] ? " (chiamante " : "", c, c[0] ? ")" : "");
	}
	return v;
}

static const void *my_IORegistryEntrySearchCFProperty(io_t e, const char *piano, const void *k, const void *a, uint32_t o)
{
	const void *v = IORegistryEntrySearchCFProperty(e, piano, k, a, o);
	const void *f = finta_proprieta(e, k, v, "proprieta cercata", __builtin_return_address(0));
	if (f != v || !acceso()) return f;
	if (generale() || id_chiave(k)) {
		char b[120], cl[128] = "?";
		nome_cf(k, b, sizeof b);
		if (IOObjectGetClass) IOObjectGetClass(e, cl);
		riga("%sIORegistryEntrySearchCFProperty %s.%s (%s, %#x): %s", attiva == 3 ? "identita: " : "", cl, b,
		     piano ? piano : "-", o, v ? "c'e" : "manca");
	}
	return v;
}

static void *my_IOServiceMatching(const char *n)
{
	if (generale()) riga("IOServiceMatching %s", n ? n : "(null)");
	return IOServiceMatching(n);
}
static void *my_IOServiceNameMatching(const char *n)
{
	if (generale()) riga("IOServiceNameMatching %s", n ? n : "(null)");
	return IOServiceNameMatching(n);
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
INTERPONI(my_sysctl, sysctl)
INTERPONI(my_IOServiceOpen, IOServiceOpen)
INTERPONI(my_IOConnectCallMethod, IOConnectCallMethod)
INTERPONI(my_IOConnectCallScalarMethod, IOConnectCallScalarMethod)
INTERPONI(my_IOConnectCallStructMethod, IOConnectCallStructMethod)
INTERPONI(my_IORegistryEntryCreateCFProperty, IORegistryEntryCreateCFProperty)
INTERPONI(my_IORegistryEntrySearchCFProperty, IORegistryEntrySearchCFProperty)
INTERPONI(my_IOServiceMatching, IOServiceMatching)
INTERPONI(my_IOServiceNameMatching, IOServiceNameMatching)
