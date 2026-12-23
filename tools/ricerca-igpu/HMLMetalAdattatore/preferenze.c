/*
 * Incluso da adattatore.c. Solo metal=si-sw con hml_pref=1 (HML_METAL_PREF=1), in WindowServer, solo per le prove:
 *   - le preferenze che CoreDisplay, SkyLight, QuartzCore, IOPresentment e Metal leggono con CFPreferences (chiave,
 *     dominio, valore e chiamante), per vedere con quali chiavi CoreDisplay sceglie IOPresentment e WSAA (la
 *     composizione accelerata) e se SkyLight sceglie il compositore in software;
 *   - i messaggi di os_log di CoreDisplay e SkyLight (solo il formato), l'acceleratore che CoreDisplay dà per lo
 *     schermo (CGXAcceleratorForDisplayDevice, chiamata da SkyLight) e la risposta di CoreDisplay_UseIOPresentment;
 *     con hml_pref=2, solo per le prove, se CoreDisplay dà acceleratore 0 si risponde con l'IOAccelerator (per vedere
 *     se SkyLight passa al compositore Metal);
 *   - a 45 e a 240 s lo stato che CoreDisplay dice di sé (CoreDisplay_CopyCurrentState: IsWSAAEnabled,
 *     IsIOPEnabled, IsMetalUsed, ...). La chiamata si fa in un processo figlio (fork): se cade o si blocca, cade il
 *     figlio e WindowServer non se ne accorge; dopo 10 s il figlio si ferma.
 * Rapporto solo testo: nomi delle chiavi e valori.
 */
extern unsigned char CFPreferencesGetAppBooleanValue(void *, void *, unsigned char *);
extern long CFPreferencesGetAppIntegerValue(void *, void *, unsigned char *);
extern void *CFPreferencesCopyValue(void *, void *, void *, void *);
extern int fork(void);
extern void _exit(int);
extern int waitpid(int, int *, int);
extern int kill(int, int);

static int pf_attivo; /* 0 spento, 1 traccia, 2 traccia + acceleratore dello schermo forzato */
static unsigned pf_righe, pf_righe_log, pf_acc_n, pf_acc_forzati, pf_iop_n;
static uint64_t pf_acc_ultimo = 0xffffffffffffffffull;
extern unsigned int CGXAcceleratorForDisplayDevice(void *) __attribute__((weak_import));
extern unsigned char CoreDisplay_UseIOPresentment(void) __attribute__((weak_import));

static void pf_leggi_ambiente(void)
{
	const char *e = getenv("HML_METAL_PREF");
	pf_attivo = traccia && e && (e[0] == '1' || e[0] == '2') ? e[0] - '0' : 0;
	if (pf_attivo)
		scrivi("traccia pref: preferenze lette e stato di CoreDisplay (hml_pref=1)", "", "");
}

/* il valore di un oggetto CF in poche parole: testo, sì/no, numero, altrimenti il tipo */
static const char *pf_valore(void *v, char *buf, int n)
{
	if (!v) return "(assente)";
	typedef unsigned long (*tid)(void *);
	typedef unsigned long (*tid0)(void);
	tid CFGetTypeID = (tid)dlsym(RTLD_DEFAULT, "CFGetTypeID");
	tid0 str = (tid0)dlsym(RTLD_DEFAULT, "CFStringGetTypeID");
	tid0 boo = (tid0)dlsym(RTLD_DEFAULT, "CFBooleanGetTypeID");
	tid0 num = (tid0)dlsym(RTLD_DEFAULT, "CFNumberGetTypeID");
	tid0 dic = (tid0)dlsym(RTLD_DEFAULT, "CFDictionaryGetTypeID");
	tid0 arr = (tid0)dlsym(RTLD_DEFAULT, "CFArrayGetTypeID");
	if (!CFGetTypeID || !str || !boo || !num) return "(CF assente)";
	unsigned long t = CFGetTypeID(v);
	if (t == str()) return testo_cf(v, buf, n);
	if (t == boo()) {
		unsigned char (*bv)(void *) = (unsigned char (*)(void *))dlsym(RTLD_DEFAULT, "CFBooleanGetValue");
		return bv && bv(v) ? "sì" : "no";
	}
	if (t == num()) {
		unsigned char (*nv)(void *, long, void *) = (unsigned char (*)(void *, long, void *))dlsym(RTLD_DEFAULT, "CFNumberGetValue");
		long long x = 0;
		if (nv && nv(v, 4 /* kCFNumberSInt64Type */, &x)) {
			char *p = buf + n - 1;
			int neg = x < 0;
			uint64_t u = neg ? (uint64_t)-x : (uint64_t)x;
			*p = 0;
			do { *--p = (char)('0' + u % 10); u /= 10; } while (u && p > buf + 1);
			if (neg) *--p = '-';
			return p;
		}
		return "(numero)";
	}
	if (dic && t == dic()) return "(dizionario)";
	if (arr && t == arr()) return "(elenco)";
	return "(altro tipo)";
}

/* vero se il chiamante è in una delle librerie della scelta */
static int pf_interessa(void *ra, linea *l)
{
	struct { const char *fname; void *fbase; const char *sname; void *saddr; } info;
	if (!dladdr(ra, &info) || !info.fname) return 0;
	const char *f = info.fname;
	static const char *const LIB[] = {"CoreDisplay", "SkyLight", "QuartzCore", "IOPresentment", "Metal.framework",
					  "IOAccelerator", "WindowServer"};
	for (unsigned i = 0; i < sizeof LIB / sizeof LIB[0]; i++) {
		const char *a = LIB[i];
		for (const char *p = f; *p; p++) {
			const char *x = p, *y = a;
			while (*x && *y && *x == *y) { x++; y++; }
			if (!*y) {
				simbolo(l, (uint64_t)(uintptr_t_)ra);
				return 1;
			}
		}
	}
	return 0;
}

static void pf_nota(const char *come, void *k, void *app, const char *valore, void *ra)
{
	if (!pf_attivo || pf_righe >= 400) return;
	linea chi; chi.n = 0; chi.b[0] = 0;
	if (!pf_interessa(ra, &chi)) return;
	pf_righe++;
	char b1[120], b2[120];
	linea l; l.n = 0; l.b[0] = 0;
	ag(&l, "pref ");
	agn(&l, secondi);
	ag(&l, "s ");
	ag(&l, come);
	ag(&l, " ");
	ag(&l, testo_cf(k, b1, sizeof b1));
	ag(&l, " (");
	ag(&l, app ? testo_cf(app, b2, sizeof b2) : "-");
	ag(&l, ") = ");
	ag(&l, valore);
	ag(&l, " da ");
	ag(&l, chi.b);
	manda(&l);
}

static void pf_copia(void *k, void *app, void *r, void *ra)
{
	if (!pf_attivo) return;
	char b[120];
	pf_nota("CopyAppValue", k, app, pf_valore(r, b, sizeof b), ra);
}

static unsigned char my_CFPreferencesGetAppBooleanValue(void *k, void *app, unsigned char *ok)
{
	unsigned char valido = 0;
	unsigned char r = CFPreferencesGetAppBooleanValue(k, app, &valido);
	if (ok) *ok = valido;
	pf_nota("GetAppBooleanValue", k, app, !valido ? "(non impostata)" : r ? "sì" : "no", __builtin_return_address(0));
	return r;
}
static long my_CFPreferencesGetAppIntegerValue(void *k, void *app, unsigned char *ok)
{
	unsigned char valido = 0;
	long r = CFPreferencesGetAppIntegerValue(k, app, &valido);
	if (ok) *ok = valido;
	char b[24];
	pf_nota("GetAppIntegerValue", k, app, !valido ? "(non impostata)" : numero((int)r, b), __builtin_return_address(0));
	return r;
}
static void *my_CFPreferencesCopyValue(void *k, void *app, void *user, void *host)
{
	void *r = CFPreferencesCopyValue(k, app, user, host);
	char b[120];
	pf_nota("CopyValue", k, app, pf_valore(r, b, sizeof b), __builtin_return_address(0));
	return r;
}
INTERPONI(my_CFPreferencesGetAppBooleanValue, CFPreferencesGetAppBooleanValue)
INTERPONI(my_CFPreferencesGetAppIntegerValue, CFPreferencesGetAppIntegerValue)
INTERPONI(my_CFPreferencesCopyValue, CFPreferencesCopyValue)

/* os_log di CoreDisplay e SkyLight: solo il formato */
static void pf_log(const char *tipo, const char *fmt, void *ra)
{
	if (!pf_attivo || !fmt || pf_righe_log >= 250) return;
	linea chi; chi.n = 0; chi.b[0] = 0;
	if (!pf_interessa(ra, &chi)) return;
	pf_righe_log++;
	linea l; l.n = 0; l.b[0] = 0;
	ag(&l, "pref log ");
	agn(&l, secondi);
	ag(&l, "s ");
	ag(&l, tipo);
	ag(&l, chi.b);
	ag(&l, ": ");
	ag(&l, fmt);
	manda(&l);
}

static unsigned int my_CGXAcceleratorForDisplayDevice(void *dev)
{
	unsigned int r = CGXAcceleratorForDisplayDevice(dev);
	unsigned int dato = r;
	if (pf_attivo == 2 && r == 0) {
		r = porta_acceleratore();
		pf_acc_forzati++;
	}
	pf_acc_n++;
	if (pf_attivo && (pf_acc_n <= 12 || dato != pf_acc_ultimo || (pf_acc_n % 2000) == 0)) {
		pf_acc_ultimo = dato;
		linea chi; chi.n = 0; chi.b[0] = 0;
		simbolo(&chi, (uint64_t)(uintptr_t_)__builtin_return_address(0));
		linea l; l.n = 0; l.b[0] = 0;
		ag(&l, "pref acceleratore dello schermo ");
		agn(&l, secondi);
		ag(&l, "s n.");
		agn(&l, pf_acc_n);
		ag(&l, ": CGXAcceleratorForDisplayDevice(");
		agx(&l, (uint64_t)(uintptr_t_)dev);
		ag(&l, ") = ");
		agx(&l, dato);
		if (r != dato) {
			ag(&l, " FORZATO a ");
			agx(&l, r);
			ag(&l, " (forzati ");
			agn(&l, pf_acc_forzati);
			ag(&l, ")");
		}
		ag(&l, " da ");
		ag(&l, chi.b);
		manda(&l);
	}
	return r;
}
static unsigned char my_CoreDisplay_UseIOPresentment(void)
{
	unsigned char r = CoreDisplay_UseIOPresentment();
	if (pf_attivo && pf_iop_n++ < 6) {
		linea chi; chi.n = 0; chi.b[0] = 0;
		simbolo(&chi, (uint64_t)(uintptr_t_)__builtin_return_address(0));
		linea l; l.n = 0; l.b[0] = 0;
		ag(&l, "pref CoreDisplay_UseIOPresentment = ");
		agn(&l, r);
		ag(&l, " da ");
		ag(&l, chi.b);
		manda(&l);
	}
	return r;
}
INTERPONI(my_CGXAcceleratorForDisplayDevice, CGXAcceleratorForDisplayDevice)
INTERPONI(my_CoreDisplay_UseIOPresentment, CoreDisplay_UseIOPresentment)

/* lo stato di CoreDisplay, nel figlio */
static void pf_stato_figlio(void)
{
	typedef void *(*copia)(unsigned long, unsigned long);
	copia f = (copia)dlsym(RTLD_DEFAULT, "CoreDisplay_CopyCurrentState");
	void *(*get)(void *, const void *) = (void *(*)(void *, const void *))dlsym(RTLD_DEFAULT, "CFDictionaryGetValue");
	long (*conta)(void *) = (long (*)(void *))dlsym(RTLD_DEFAULT, "CFDictionaryGetCount");
	void (*chiavi)(void *, const void **, const void **) =
		(void (*)(void *, const void **, const void **))dlsym(RTLD_DEFAULT, "CFDictionaryGetKeysAndValues");
	if (!f || !get || !conta || !chiavi) {
		scrivi("traccia pref: CoreDisplay_CopyCurrentState o CFDictionary non trovati", "", "");
		return;
	}
	static const char *const DOMANDE[] = {"WSMetalCompositorEnabled", "WSSystemCanCompositeWithMetal",
					       "CoreDisplay_UseIOPresentment", "SLSServerMightHaveAcceleration",
					       "SLDisplayUsesOpenGLAcceleration"};
	for (unsigned i = 0; i < sizeof DOMANDE / sizeof DOMANDE[0]; i++) {
		unsigned long (*q)(unsigned long) = (unsigned long (*)(unsigned long))dlsym(RTLD_DEFAULT, DOMANDE[i]);
		linea m; m.n = 0; m.b[0] = 0;
		ag(&m, "pref domanda ");
		ag(&m, DOMANDE[i]);
		if (!q) ag(&m, ": non esportata");
		else if (i == 4) {
			/* SLDisplayUsesOpenGLAcceleration(display): lo schermo principale */
			unsigned (*main_)(void) = (unsigned (*)(void))dlsym(RTLD_DEFAULT, "CGMainDisplayID");
			unsigned id = main_ ? main_() : 0;
			ag(&m, "(schermo ");
			agx(&m, id);
			ag(&m, ") = ");
			agx(&m, q(id) & 0xff);
		} else {
			ag(&m, " = ");
			agx(&m, q(0) & 0xff);
		}
		manda(&m);
	}
	void *d = f(0, 0);
	if (!d) {
		scrivi("traccia pref: CoreDisplay_CopyCurrentState -> nullo", "", "");
		return;
	}
	long n = conta(d);
	const void *k[160], *v[160];
	if (n > 160) n = 160;
	chiavi(d, k, v);
	linea l; l.n = 0; l.b[0] = 0;
	ag(&l, "pref stato di CoreDisplay: ");
	agn(&l, (uint64_t)n);
	ag(&l, " voci");
	manda(&l);
	for (long i = 0; i < n; i++) {
		char b1[100], b2[120];
		linea m; m.n = 0; m.b[0] = 0;
		ag(&m, "pref stato ");
		ag(&m, testo_cf((void *)k[i], b1, sizeof b1));
		ag(&m, " = ");
		ag(&m, pf_valore((void *)v[i], b2, sizeof b2));
		manda(&m);
	}
}

static void pf_stato(void)
{
	int pid = fork();
	if (pid == 0) {
		pf_stato_figlio();
		_exit(0);
	}
	if (pid < 0) {
		scrivi("traccia pref: fork non riuscita", "", "");
		return;
	}
	int st = 0;
	for (int i = 0; i < 100; i++) {
		if (waitpid(pid, &st, 1 /* WNOHANG */) == pid) {
			linea l; l.n = 0; l.b[0] = 0;
			ag(&l, "pref stato: figlio finito, codice ");
			agx(&l, (uint64_t)(unsigned)st);
			manda(&l);
			return;
		}
		usleep(100000);
	}
	kill(pid, 9);
	waitpid(pid, &st, 0);
	scrivi("traccia pref: stato di CoreDisplay, il figlio non ha finito in 10 s (fermato)", "", "");
}

static void pf_ogni_secondo(void)
{
	if (pf_attivo && (secondi == 45 || secondi == 240))
		pf_stato();
}
