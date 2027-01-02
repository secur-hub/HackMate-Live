/*
 * Incluso da adattatore.c (F45d). La caduta di WindowServer del NUC8 BE aprendo Suono (anche Telegram), con Metal acceso.
 *
 * In QuartzCore, CA::OGL::prepare_one_filter per il filtro kCAFilterColorInvertDisplayAware (l'inversione dei colori «che
 * guarda lo schermo», atomo 0x71) chiede al display se inverte già i colori: una chiamata virtuale `call [reg+0x3f0]`
 * (posto 126) su un oggetto preso dal contesto del disegno. Con il compositore Metal di WindowServer sulla grafica Intel in
 * quella casella c'è 0: il processo salta a 0 e cade (SIGSEGV a 0, prepare_one_filter+2040). Sempre, al primo livello con
 * quel filtro (F45a).
 * Diagnosi F45d: la «vtable» usata è `quartzcore_vtable` di SkyLight, una tabella di 14 funzioni di QuartzCore; la
 * casella 126 sta molto oltre la sua fine, nei dati di SkyLight, dove c'è 0.
 *
 * Qui, solo in WindowServer: un gestore di SIGSEGV che riconosce proprio quel salto (indirizzo 0, indirizzo di ritorno
 * dentro QuartzCore subito dopo un'istruzione `call [registro+0x3f0]`) e fa come se la funzione avesse risposto 0 («lo
 * schermo non inverte i colori»): rax = 0 e si torna a QuartzCore. È la stessa risposta della casella 126 del display di
 * Core Animation (f_103376, xor eax,eax; ret). Con Inverti colori spento il filtro non cambia niente e il livello si disegna;
 * con Inverti colori acceso quei livelli (immagini, video) si invertono come il resto. Metal resta acceso. Qualunque altra
 * caduta va al gestore di prima o a quello di sistema, come se questo non ci fosse. Non si scrive niente nella memoria di
 * QuartzCore né nella casella (dopo la vtable corta potrebbe esserci la vtable di un'altra classe).
 *
 * Diagnosi (una volta sola, da un filo a parte, mai dal gestore): oggetto, vtable, a quale immagine e simbolo
 * appartengono, le caselle intorno alla 126 e dove finisce la vtable.
 *
 * Acceso di base. Si spegne con HML_METAL_FILTRO=0 oppure con una di queste parole nel file /usr/local/hackmate/metal-texture
 * (lo stesso dei ripieghi delle texture): «spento» (spegne tutto) o «nofiltro» (solo questo).
 * Nessun file Apple: solo interfacce pubbliche (sigaction, dyld, dladdr, mach_vm_read_overwrite).
 */
struct fl_sigaction { void *fn; uint32_t mask; int flags; };
extern int sigaction(int, const struct fl_sigaction *, struct fl_sigaction *);
extern const void *_dyld_get_image_header(unsigned int);
extern int task_get_exception_ports(mach_port_t_, unsigned, unsigned *, unsigned *, mach_port_t_ *, int *, int *);
#define FL_SA_SIGINFO 0x40
#define FL_SA_ONSTACK 0x1

static volatile uint64_t fl_qc_lo, fl_qc_hi;   /* __TEXT di QuartzCore */
static struct fl_sigaction fl_prima;           /* il gestore di SIGSEGV che c'era prima del nostro */
static volatile unsigned long fl_volte;        /* quante volte si è risposto 0 */
static volatile uint64_t fl_vt, fl_this, fl_rit; /* la prima volta: vtable, oggetto, indirizzo di ritorno */
static volatile int fl_reg, fl_acceso, fl_installato;

static void fl_gestore(int sig, void *info, void *ctx)
{
	/* ucontext_t di macOS x86_64: uc_mcontext a +48; __darwin_mcontext64: __es (16 byte) e poi __ss:
	   rax rbx rcx rdx rdi rsi rbp rsp r8..r15 rip rflags */
	uint64_t *ss = ctx ? (uint64_t *)(*(char **)((char *)ctx + 48) + 16) : 0;
	if (ss && fl_acceso && ss[16] < 0x1000 && fl_qc_lo) {
		uint64_t rsp = ss[7];
		uint64_t r = rsp && !(rsp & 7) ? *(volatile uint64_t *)rsp : 0;
		if (r >= fl_qc_lo + 7 && r < fl_qc_hi) {
			const unsigned char *c = (const unsigned char *)(uintptr_t_)r - 6;
			/* ff /2 con [registro+disp32]: ff 90..97 (non 94, che vorrebbe il SIB), disp32 = 0x3f0 */
			if (c[0] == 0xff && (c[1] & 0xf8) == 0x90 && c[1] != 0x94 && c[2] == 0xf0 && c[3] == 0x03 && c[4] == 0 &&
			    c[5] == 0) {
				if (!fl_volte) {
					static const int ordine[8] = {0, 2, 3, 1, 7, 6, 5, 4}; /* rax rcx rdx rbx rsp rbp rsi rdi -> __ss */
					int rm = (c[1] & 7) + ((c[-1] & 0xf1) == 0x41 ? 8 : 0);        /* REX.B: r8..r15 */
					fl_reg = rm;
					fl_vt = rm < 8 ? ss[ordine[rm]] : ss[rm];
					fl_this = ss[4];
					fl_rit = r;
				}
				fl_volte++;
				ss[0] = 0;        /* risposta: 0 (false) */
				ss[16] = r;       /* si torna dopo la chiamata */
				ss[7] = rsp + 8;  /* come un ret */
				return;
			}
		}
	}
	/* non è il nostro salto: al gestore di prima, oppure quello di sistema (la caduta si ripete e va com'è sempre andata) */
	void *f = fl_prima.fn;
	if (f && f != (void *)1 && f != (void *)fl_gestore) {
		if (fl_prima.flags & FL_SA_SIGINFO)
			((void (*)(int, void *, void *))f)(sig, info, ctx);
		else
			((void (*)(int))f)(sig);
		return;
	}
	struct fl_sigaction d = {0, 0, 0};
	sigaction(sig, &d, 0);
}

static int fl_nome_finisce(const char *n, const char *coda)
{
	size_t a = strlen(n), b = strlen(coda);
	return a >= b && nome_uguale(n + a - b, coda);
}
/* la parte __TEXT di un'immagine (mh è il suo inizio) */
static uint64_t fl_testo(const void *mh)
{
	const unsigned char *h = mh;
	if (!h || *(const uint32_t *)h != 0xfeedfacfu) return 0;
	uint32_t n = *(const uint32_t *)(h + 16);
	const unsigned char *lc = h + 32;
	for (uint32_t i = 0; i < n && i < 512; i++) {
		uint32_t cmd = *(const uint32_t *)lc, sz = *(const uint32_t *)(lc + 4);
		if (cmd == 0x19 && nome_uguale((const char *)lc + 8, "__TEXT")) return *(const uint64_t *)(lc + 32);
		if (sz < 8) break;
		lc += sz;
	}
	return 0;
}
static void fl_immagine(const void *mh)
{
	if (fl_qc_lo || !mh || !fl_installato) return;
	struct { const char *fname; void *fbase; const char *sname; void *saddr; } info;
	if (!dladdr(mh, &info) || !info.fname || !fl_nome_finisce(info.fname, "/QuartzCore")) return;
	uint64_t t = fl_testo(mh);
	if (!t) return;
	fl_qc_hi = (uint64_t)(uintptr_t_)mh + t;
	fl_qc_lo = (uint64_t)(uintptr_t_)mh;
}

static void fl_nome(struct tx_buf *t, uint64_t a)
{
	struct { const char *fname; void *fbase; const char *sname; void *saddr; } info;
	tx_x(t, a);
	if (a < 4096 || !dladdr((const void *)(uintptr_t_)a, &info) || !info.fname) return;
	const char *f = info.fname, *p;
	for (p = f; *p; p++) if (*p == '/') f = p + 1;
	tx_s(t, " ");
	tx_s(t, f);
	tx_s(t, "+");
	tx_x(t, a - (uint64_t)(uintptr_t_)info.fbase);
	if (info.sname) { tx_s(t, " "); tx_s(t, info.sname); if (info.saddr && a != (uint64_t)(uintptr_t_)info.saddr) { tx_s(t, "+"); tx_x(t, a - (uint64_t)(uintptr_t_)info.saddr); } }
}
static void fl_riga(struct tx_buf *t) { scrivi("filtro: ", t->b, ""); t->n = 0; t->b[0] = 0; }

/* chi riceve le eccezioni di memoria prima dei segnali (se una porta di task le prende, il gestore non arriva mai) */
static void fl_porte(void)
{
	unsigned masks[16], n = 16;
	mach_port_t_ porte[16];
	int comp[16], sapori[16];
	struct tx_buf t = {{0}, 0};
	tx_s(&t, "porte di eccezione del task per EXC_BAD_ACCESS: ");
	if (task_get_exception_ports(mach_task_self_, 1u << 1, masks, &n, porte, comp, sapori) != 0) { tx_s(&t, "non lette"); fl_riga(&t); return; }
	unsigned vive = 0;
	for (unsigned i = 0; i < n; i++) if (porte[i]) vive++;
	tx_u(&t, vive);
	tx_s(&t, vive ? " (c'è chi le prende prima del segnale)" : " (nessuna: arriva il segnale)");
	fl_riga(&t);
}

static void fl_diagnosi(void)
{
	struct tx_buf t = {{0}, 0};
	static const char *const nomi[16] = {"rax", "rcx", "rdx", "rbx", "rsp", "rbp", "rsi", "rdi", "r8", "r9", "r10", "r11", "r12", "r13", "r14", "r15"};
	tx_s(&t, "salto a 0 da ");
	fl_nome(&t, fl_rit);
	tx_s(&t, " (QuartzCore+");
	tx_x(&t, fl_rit - fl_qc_lo);
	tx_s(&t, "), call [");
	tx_s(&t, nomi[fl_reg & 15]);
	tx_s(&t, "+0x3f0]: risposto 0 (lo schermo non inverte), WindowServer resta acceso");
	fl_riga(&t);
	int ok;
	uint64_t vt0 = leggi64(fl_this, &ok);
	tx_s(&t, "oggetto ");
	tx_x(&t, fl_this);
	tx_s(&t, ", sua vtable ");
	if (ok) fl_nome(&t, vt0); else tx_s(&t, "(illeggibile)");
	tx_s(&t, vt0 == fl_vt ? " (= quella della chiamata)" : ", vtable della chiamata ");
	if (vt0 != fl_vt) fl_nome(&t, fl_vt);
	fl_riga(&t);
	/* prima della vtable: offset_to_top e RTTI (typeinfo); il nome della classe è nella typeinfo a +8 */
	uint64_t top = leggi64(fl_vt - 16, &ok), rtti = leggi64(fl_vt - 8, &ok);
	tx_s(&t, "vtable-16 (offset_to_top) ");
	tx_x(&t, top);
	tx_s(&t, ", vtable-8 (typeinfo) ");
	fl_nome(&t, rtti);
	uint64_t nome = ok ? leggi64(rtti + 8, &ok) : 0;
	if (ok && nome > 4096) {
		char c[120];
		uint64_t letti = 0;
		if (mach_vm_read_overwrite(mach_task_self_, nome & 0x7fffffffffffffffull, sizeof c - 1, (uint64_t)(uintptr_t_)c, &letti) == 0) {
			c[sizeof c - 1] = 0;
			for (unsigned i = 0; i < sizeof c - 1 && c[i]; i++) if (c[i] < 32 || c[i] > 126) { c[i] = 0; break; }
			tx_s(&t, ", classe ");
			tx_s(&t, c);
		}
	}
	fl_riga(&t);
	/* dove finisce la vtable: la prima casella che non porta dentro un'immagine caricata */
	int fine = -1;
	for (int i = 0; i < 300 && fine < 0; i++) {
		uint64_t v = leggi64(fl_vt + 8u * (unsigned)i, &ok);
		struct { const char *fname; void *fbase; const char *sname; void *saddr; } info;
		if (!ok || v < 4096 || !dladdr((const void *)(uintptr_t_)v, &info) || !info.fname) fine = i;
	}
	tx_s(&t, "caselle della vtable che puntano a codice: ");
	tx_u(&t, fine < 0 ? 300u : (unsigned)fine);
	tx_s(&t, fine >= 0 && fine <= 126 ? " (la 126 è già oltre la fine: vtable di una classe con meno metodi)" : "");
	fl_riga(&t);
	static const int posti[] = {0, 1, 2, 123, 124, 125, 126, 127, 128, 129};
	for (unsigned i = 0; i < sizeof posti / sizeof *posti; i++) {
		uint64_t v = leggi64(fl_vt + 8u * (unsigned)posti[i], &ok);
		tx_s(&t, "  casella ");
		tx_u(&t, (unsigned)posti[i]);
		tx_s(&t, " (+");
		tx_x(&t, 8u * (unsigned)posti[i]);
		tx_s(&t, ") = ");
		if (ok) fl_nome(&t, v); else tx_s(&t, "(illeggibile)");
		fl_riga(&t);
	}
	if (fine >= 0 && fine < 126) {
		uint64_t a = leggi64(fl_vt + 8u * (unsigned)fine + 8, &ok);
		tx_s(&t, "  dopo la fine: ");
		tx_x(&t, leggi64(fl_vt + 8u * (unsigned)fine, &ok));
		tx_s(&t, ", ");
		fl_nome(&t, a);
		fl_riga(&t);
	}
	for (int i = 1; i < 4; i++) {
		tx_s(&t, "  oggetto+");
		tx_x(&t, 8u * (unsigned)i);
		tx_s(&t, " = ");
		fl_nome(&t, leggi64(fl_this + 8u * (unsigned)i, &ok));
		fl_riga(&t);
	}
}

/* filo di controllo: se qualcuno (SkyLight, WindowServer) mette un suo gestore di SIGSEGV, si rimette il nostro davanti e
   il suo diventa «quello di prima»; scrive la diagnosi la prima volta e quante volte si è risposto */
static int fl_metti(void)
{
	struct fl_sigaction ora, nostro = {(void *)fl_gestore, 0, FL_SA_SIGINFO | FL_SA_ONSTACK};
	if (sigaction(11, 0, &ora) != 0) return -1;
	if (ora.fn == (void *)fl_gestore) return 0;
	fl_prima = ora;
	if (sigaction(11, &nostro, 0) != 0) return -1;
	return 1;
}
static void *fl_filo(void *x)
{
	(void)x;
	unsigned long detti = 0, soglia = 1;
	int diag = 0, qc = 0;
	for (unsigned giro = 0; ; giro++) {
		int r = fl_metti();
		if (r > 0 && giro) {
			struct tx_buf t = {{0}, 0};
			tx_s(&t, "un altro gestore di SIGSEGV (");
			fl_nome(&t, (uint64_t)(uintptr_t_)fl_prima.fn);
			tx_s(&t, "): rimesso il nostro davanti, l'altro resta dietro");
			fl_riga(&t);
		}
		if (!qc && fl_qc_lo) {
			qc = 1;
			struct tx_buf t = {{0}, 0};
			tx_s(&t, "QuartzCore trovato, __TEXT ");
			tx_x(&t, fl_qc_hi - fl_qc_lo);
			tx_s(&t, " byte: il salto a 0 del filtro colorInvertDisplayAware avrà risposta 0");
			fl_riga(&t);
		}
		if (fl_volte && !diag) { diag = 1; fl_diagnosi(); }
		unsigned long v = fl_volte;
		if (v >= soglia && v != detti) {
			struct tx_buf t = {{0}, 0};
			tx_s(&t, "risposto 0 al salto del filtro ");
			tx_u(&t, v);
			tx_s(&t, " volte");
			fl_riga(&t);
			detti = v;
			while (soglia <= v) soglia *= 10;
		}
		usleep(giro < 300 ? 200000 : 5000000); /* 1 minuto 5 volte al secondo, poi ogni 5 secondi */
	}
	return 0;
}

static void fl_installa(void)
{
	const char *e = getenv("HML_METAL_FILTRO");
	int acceso = 1;
	if (e) acceso = e[0] != '0';
	else {
		char f[200];
		int fd = open("/usr/local/hackmate/metal-texture", 0);
		if (fd >= 0) {
			long n = read(fd, f, sizeof f - 1);
			close(fd);
			f[n > 0 ? n : 0] = 0;
			if (tx_parola(f, "spento") || tx_parola(f, "nofiltro")) acceso = 0;
		}
	}
	if (!acceso) {
		scrivi("filtro: spento (HML_METAL_FILTRO=0 o «spento»/«nofiltro» in /usr/local/hackmate/metal-texture)", "", "");
		return;
	}
	fl_acceso = 1;
	fl_installato = 1;
	for (unsigned i = 0; i < _dyld_image_count() && !fl_qc_lo; i++) fl_immagine(_dyld_get_image_header(i));
	int r = fl_metti();
	scrivi(r >= 0 ? "filtro: gestore del salto a 0 di colorInvertDisplayAware (QuartzCore, posto 126) messo"
		      : "filtro: sigaction non riuscita", "", "");
	fl_porte();
	char t[16];
	pthread_create(t, 0, fl_filo, 0);
}
