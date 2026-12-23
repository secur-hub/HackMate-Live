/*
 * Lo schermo ha l'acceleratore? E chi compone la scrivania? Diagnosi dentro WindowServer, solo per le prove, accesa da
 * una variabile d'ambiente (senza, qui non parte niente):
 *   HML_SCHERMO=1  a 25, 45 e 120 s dall'avvio scrive sulla console (righe «HMLMetal[WindowServer]: schermo ...»):
 *                  i primi byte di UseIOPresentment, le risposte di UseIOPresentment, EnableWSAA e
 *                  WSMetalCompositorEnabled; per ogni schermo di CoreDisplay i byte che update_gl_acceleration guarda,
 *                  l'acceleratore e il compositore scelto; le variabili globali della scelta; le proprietà del registro
 *                  che legano framebuffer e acceleratore. La riga che conta è «ESITO». Uguale con fix40 o senza.
 *   HML_SCHERMO=2  come 1; in più, prima che CoreDisplay parta, toglie in memoria (copia privata della pagina) i 3 byte
 *                  di fix40 di Anathema, se ci sono. Prima lo prova in un processo figlio.
 *
 * Per non far cadere WindowServer:
 *   - la memoria si legge solo con mach_vm_read_overwrite (un indirizzo sbagliato dà un errore, non una caduta);
 *   - le funzioni di CoreDisplay e SkyLight si chiamano solo in un processo figlio (fork): se cade o si blocca, cade il
 *     figlio, che si ferma dopo 10 s; i segnali del figlio si prendono qui, così non nasce un rapporto di crash;
 *   - una funzione si chiama solo se la sua firma è certa (nome C++, o istruzioni riconosciute); se no lo si dice;
 *   - tutto gira in un thread suo; la console si apre senza attesa.
 * I nomi non esportati si trovano nella tabella dei simboli (LC_SYMTAB) delle immagini nella cache, che è in memoria:
 * la stessa che usa gen_cache.py di Anathema. Le distanze dentro le funzioni vengono dal racconto di metal-sw.py e si
 * ricontrollano sui byte prima di usarle. Rapporto solo testo: nomi, indirizzi e numeri.
 */
typedef __UINT64_TYPE__ uint64_t;
typedef __INT64_TYPE__ int64_t;
typedef __UINT32_TYPE__ uint32_t;
typedef __INT32_TYPE__ int32_t;
typedef __SIZE_TYPE__ size_t;
typedef __UINTPTR_TYPE__ indirizzo;
typedef unsigned char byte;

extern void *memcpy(void *, const void *, size_t);
extern size_t strlen(const char *);
extern char *strstr(const char *, const char *);
extern char *getenv(const char *);
extern long write(int, const void *, size_t);
extern long read(int, void *, size_t);
extern int open(const char *, int, ...);
extern int close(int);
extern int pipe(int *);
extern int *__error(void);
extern unsigned int sleep(unsigned int);
extern int usleep(unsigned);
extern int fork(void);
extern void _exit(int);
extern int waitpid(int, int *, int);
extern int kill(int, int);
extern void *signal(int, void (*)(int));
extern void *dlsym(void *, const char *);
extern int pthread_create(void *, const void *, void *(*)(void *), void *);
extern unsigned int _dyld_image_count(void);
extern const char *_dyld_get_image_name(unsigned int);
extern const void *_dyld_get_image_header(unsigned int);
extern unsigned int mach_task_self_;
extern int mach_vm_read_overwrite(unsigned int, uint64_t, uint64_t, uint64_t, uint64_t *);
extern int mach_vm_protect(unsigned int, uint64_t, uint64_t, int, int);
extern void *IOServiceMatching(const char *);
extern int IOServiceGetMatchingServices(unsigned int, void *, unsigned int *);
extern unsigned int IOIteratorNext(unsigned int);
extern int IOObjectRelease(unsigned int);
extern int IOObjectGetClass(unsigned int, char *);
extern unsigned int IORegistryEntryFromPath(unsigned int, const char *);
extern int IORegistryEntryGetRegistryEntryID(unsigned int, uint64_t *);
extern void *IORegistryEntryCreateCFProperty(unsigned int, void *, void *, unsigned int);
extern void *CFStringCreateWithCString(void *, const char *, unsigned int);
extern void CFRelease(const void *);

/* ---- righe sulla console ------------------------------------------------------------------------------------- */
typedef struct { char b[420]; unsigned n; } riga;
static int console = -1;
static unsigned istante; /* secondi dall'avvio del thread */

static void t(riga *r, const char *s)
{
	for (; s && *s && r->n < sizeof r->b - 2; s++) r->b[r->n++] = *s;
	r->b[r->n] = 0;
}
static void num(riga *r, uint64_t v)
{
	char b[24], *p = b + 23;
	*p = 0;
	do { *--p = (char)('0' + v % 10); v /= 10; } while (v);
	t(r, p);
}
static void esa(riga *r, uint64_t v)
{
	char b[20], *p = b + 19;
	*p = 0;
	do { *--p = "0123456789abcdef"[v & 15]; v >>= 4; } while (v);
	t(r, "0x");
	t(r, p);
}
static void inizio(riga *r)
{
	r->n = 0;
	r->b[0] = 0;
	t(r, "HMLMetal[WindowServer]: schermo ");
	num(r, istante);
	t(r, "s ");
}
static void fine(riga *r)
{
	r->b[r->n++] = '\n';
	for (int k = 0; k < 50; k++) {
		if (console < 0)
			console = open("/dev/console", 1 | 0x20000 | 4); /* O_WRONLY | O_NOCTTY | O_NONBLOCK */
		if (console >= 0 && write(console, r->b, r->n) >= 0)
			break;
		/* console piena: si riprova per un secondo al massimo; console revocata (cambio di sessione): si riapre */
		if (console >= 0 && *__error() != 35 /* EAGAIN */) {
			close(console);
			console = -1;
		}
		usleep(20000);
	}
	r->n = 0;
}
static void dillo(const char *a, const char *b)
{
	riga r;
	inizio(&r);
	t(&r, a);
	t(&r, b);
	fine(&r);
}
static const char *sino(int v) { return v < 0 ? "?" : v ? "si" : "no"; }

/* ---- memoria ------------------------------------------------------------------------------------------------- */
static int leggi(uint64_t a, void *dove, size_t n)
{
	uint64_t letti = 0;
	return a > 4096 && mach_vm_read_overwrite(mach_task_self_, a, n, (uint64_t)(indirizzo)dove, &letti) == 0 && letti == n;
}
static uint64_t parola(uint64_t a, int *ok)
{
	uint64_t v = 0;
	*ok = !(a & 7) && leggi(a, &v, 8);
	return *ok ? v : 0;
}
static uint32_t u32(const byte *p) { uint32_t v; memcpy(&v, p, 4); return v; }
static uint64_t u64(const byte *p) { uint64_t v; memcpy(&v, p, 8); return v; }

/* ---- immagini della cache e simboli -------------------------------------------------------------------------- */
#define DATI 6
typedef struct {
	uint64_t scarto, simboli, nomi;
	uint32_t n_simboli;
	int n_dati;
	struct { uint64_t da, a; } dati[DATI]; /* segmenti scrivibili */
} immagine;

static int uguale(const char *a, const char *b)
{
	while (*a && *a == *b) a++, b++;
	return *a == *b;
}
static int comincia(const char *a, const char *pre)
{
	while (*pre && *a == *pre) a++, pre++;
	return !*pre;
}

static int leggi_immagine(uint64_t testa, immagine *im)
{
	static byte com[32768];
	byte h[32];
	uint64_t link_va = 0, link_off = 0, testo_va = 0, testo_n = 0;
	uint32_t symoff = 0, stroff = 0;
	im->n_dati = 0;
	im->n_simboli = 0;
	if (!leggi(testa, h, 32) || u32(h) != 0xfeedfacf) return 0;
	uint32_t n = u32(h + 16), tot = u32(h + 20);
	if (tot > sizeof com || !leggi(testa + 32, com, tot)) return 0;
	for (uint32_t i = 0, p = 0; i < n && p + 8 <= tot; i++) {
		const byte *c = com + p;
		uint32_t cmd = u32(c), lun = u32(c + 4);
		if (lun < 8 || lun > tot - p) return 0;
		if (cmd == 0x19 /* LC_SEGMENT_64 */ && lun >= 72) {
			char nome[17];
			memcpy(nome, c + 8, 16);
			nome[16] = 0;
			uint64_t va = u64(c + 24), dim = u64(c + 32);
			if (uguale(nome, "__TEXT")) testo_va = va, testo_n = dim;
			else if (uguale(nome, "__LINKEDIT")) link_va = va, link_off = u64(c + 40);
			else if (comincia(nome, "__DATA") && !uguale(nome, "__DATA_CONST") && im->n_dati < DATI) {
				im->dati[im->n_dati].da = va;
				im->dati[im->n_dati++].a = va + dim;
			}
		} else if (cmd == 2 /* LC_SYMTAB */ && lun >= 24) {
			symoff = u32(c + 8);
			im->n_simboli = u32(c + 12);
			stroff = u32(c + 16);
		}
		p += lun;
	}
	if (!testo_n || !link_va || !im->n_simboli) return 0;
	im->scarto = testa - testo_va;
	im->simboli = link_va + im->scarto + symoff - link_off;
	im->nomi = link_va + im->scarto + stroff - link_off;
	for (int i = 0; i < im->n_dati; i++) im->dati[i].da += im->scarto, im->dati[i].a += im->scarto;
	return 1;
}
static int trova_immagine(const char *coda, immagine *im)
{
	size_t lc = strlen(coda);
	for (unsigned i = 0, n = _dyld_image_count(); i < n; i++) {
		const char *nome = _dyld_get_image_name(i);
		size_t l = nome ? strlen(nome) : 0;
		if (l > lc && uguale(nome + l - lc, coda))
			return leggi_immagine((uint64_t)(indirizzo)_dyld_get_image_header(i), im);
	}
	return 0;
}

/* un nome della tabella, a blocchi (i nomi di un'immagine stanno vicini: poche letture) */
static int leggi_nome(uint64_t a, char *out, int n)
{
	static byte blocco[2048];
	static uint64_t base = 1;
	for (int i = 0; i < n; i++, a++) {
		uint64_t b = a & ~(uint64_t)2047;
		if (b != base) {
			base = 1;
			if (!leggi(b, blocco, sizeof blocco)) return 0;
			base = b;
		}
		out[i] = (char)blocco[a & 2047];
		if (!out[i]) return 1;
	}
	out[n - 1] = 0;
	return 1;
}

/* nome con «*» davanti: basta che il simbolo C++ contenga il resto (funzioni statiche: _ZL..., _ZN11CoreDisplayL...) */
typedef struct { const char *nome; uint64_t dove; } simbolo;
static void cerca_simboli(const immagine *im, simbolo *s, int n)
{
	static byte voci[128 * 16];
	char nome[200];
	for (int k = 0; k < n; k++) s[k].dove = 0;
	for (uint32_t i = 0; i < im->n_simboli; i += 128) {
		uint32_t q = im->n_simboli - i < 128 ? im->n_simboli - i : 128;
		if (!leggi(im->simboli + (uint64_t)i * 16, voci, q * 16)) return;
		for (uint32_t j = 0; j < q; j++) {
			const byte *v = voci + j * 16;
			if ((v[4] & 0xee) != 0x0e) continue; /* definito in una sezione, non di debug */
			if (!leggi_nome(im->nomi + u32(v), nome, sizeof nome)) continue;
			for (int k = 0; k < n; k++)
				if (!s[k].dove && (s[k].nome[0] == '*' ? comincia(nome, "__Z") && strstr(nome, s[k].nome + 1) != 0
								      : uguale(nome, s[k].nome)))
					s[k].dove = u64(v + 8) + im->scarto;
		}
	}
}

enum { UIOP, WSAA, ACC, SETGL, UPDGL, MPACC, VFBACC, AGGIUNGI, STATO, N_CD };
static simbolo cd[N_CD] = {
	{"__ZN11CoreDisplay16UseIOPresentmentEv", 0}, {"__ZN11CoreDisplay10EnableWSAAEv", 0},
	{"_CGXAcceleratorForDisplayDevice", 0}, {"_CGXSetOpenGLAcceleration", 0},
	{"*22update_gl_accelerationP16CGXDisplayDevicePKc", 0},
	{"*29MPAcceleratorForDisplayDevicePK16CGXDisplayDeviceiPjS", 0},
	{"*30VFBAcceleratorForDisplayDevicePK16CGXDisplayDeviceiPjS", 0},
	{"_AddCGXDisplayDeviceToDeviceList", 0}, {"*37CreateCoreDisplayStateDictWithOptionsEj", 0},
};
enum { GLACC, WSMETAL, COMP, HAMETAL, VT_SW, VT_METAL, N_SL };
static simbolo sl[N_SL] = {
	{"_CGXGLDisplayDeviceAccelerator", 0}, {"_WSMetalCompositorEnabled", 0}, {"_WSGetCompositorForAccelerator", 0},
	{"_HaveMetalCompositorForAccelerator", 0}, {"__ZTV12CompositorSW", 0}, {"__ZTV15CompositorMetal", 0},
};
static immagine im_cd, im_sl;
static int c_e_cd, c_e_sl;

/* ---- variabili globali lette da un'istruzione ([rip + distanza]), dopo aver riconosciuto l'istruzione --------- */
static uint64_t globale(uint64_t f, int dist, int o1, int o2, int lunga)
{
	byte b[8];
	if (!f || !leggi(f + (uint64_t)dist, b, 6) || b[0] != o1 || b[1] != o2) return 0;
	return f + (uint64_t)dist + (uint64_t)lunga + (uint64_t)(int64_t)(int32_t)u32(b + 2);
}
static void dici_globale(riga *r, const char *nome, uint64_t a, int n)
{
	uint32_t v = 0;
	t(r, nome);
	if (!a) t(r, "=(istruzione non riconosciuta)");
	else if (!leggi(a, &v, (size_t)n)) t(r, "=(non leggibile)");
	else { t(r, "="); num(r, v); }
	t(r, "; ");
}

/* ---- schermi di CoreDisplay (CGXDisplayDevice) ---------------------------------------------------------------- */
/* CGXAcceleratorForDisplayDevice salta a una funzione scritta nel dispositivo: qui le distanze lette dalle istruzioni
   (mov rax,[rdi+a]; mov rax,[rax+b]; jmp). Se la funzione a cui si arriva è MPAcceleratorForDisplayDevice o
   VFBAcceleratorForDisplayDevice, l'indirizzo è davvero uno schermo e la firma è quella del loro nome C++. */
static int32_t catena[4];
static int n_catena;     /* 0: istruzioni non riconosciute */
static int stato_a = -1; /* distanza, nel dispositivo, del puntatore allo stato con +0x128, +0x12e, +0x133 */
static int segni_a = -1; /* distanza dei segni che update_gl_acceleration confronta con 0x280 */
#define SCHERMI 4
static uint64_t schermi[SCHERMI];
static int n_schermi;

static void leggi_distanze(void)
{
	byte b[32];
	n_catena = 0;
	/* il ramo con il dispositivo nullo comincia a +0x17: le istruzioni buone sono tra +0x9 e +0x17 */
	if (cd[ACC].dove && leggi(cd[ACC].dove, b, 0x1e)) {
		int p = 9, n = 0, primo = 7 /* rdi */;
		while (p < 0x14 && n < 3 && b[p] == 0x48 && b[p + 1] == 0x8b && (b[p + 2] & 0x38) == 0 && (b[p + 2] & 7) == primo) {
			int modo = b[p + 2] >> 6;
			if (modo == 1) { catena[n++] = (signed char)b[p + 3]; p += 4; }
			else if (modo == 2) { catena[n++] = (int32_t)u32(b + p + 3); p += 7; }
			else if (modo == 0) { catena[n++] = 0; p += 3; }
			else break;
			primo = 0 /* rax */;
		}
		if (n && b[p] == 0x5d) p++;
		if (n && b[p] == 0xff && b[p + 1] == 0xe0) n_catena = n;
		else if (n && b[p] == 0xff && b[p + 1] == 0x60) { catena[n] = (signed char)b[p + 2]; n_catena = n + 1; }
		else if (n && b[p] == 0xff && b[p + 1] == 0xa0) { catena[n] = (int32_t)u32(b + p + 2); n_catena = n + 1; }
	}
	/* CGXSetOpenGLAcceleration: mov rax,[rdi+d] e confronto del byte +0x133 */
	stato_a = -1;
	if (cd[SETGL].dove && leggi(cd[SETGL].dove, b, 16) && b[4] == 0x48 && b[5] == 0x8b && b[6] == 0x47 && b[8] == 0x40 &&
	    b[9] == 0x38 && u32(b + 11) == 0x133)
		stato_a = b[7];
	/* update_gl_acceleration: mov ecx,[dispositivo+d], poi a +0x28 il confronto con 0x280 */
	segni_a = -1;
	if (cd[UPDGL].dove && leggi(cd[UPDGL].dove + 0x24, b, 12) && b[0] == 0x41 && b[1] == 0x8b && (b[2] & 0xf8) == 0x48 &&
	    (b[2] & 7) != 4 && b[4] == 0xf7 && b[5] == 0xc1 && u32(b + 6) == 0x280)
		segni_a = b[3];
}

static uint64_t funzione_acceleratore(uint64_t disp)
{
	int ok = 1;
	uint64_t v = disp;
	if (!n_catena) return 0;
	for (int i = 0; i < n_catena; i++) {
		if (v <= 4096) return 0;
		v = parola(v + (uint64_t)(int64_t)catena[i], &ok);
		if (!ok) return 0;
	}
	return v;
}
/* un dato che può stare nello heap: allineato e fuori dalla cache condivisa */
static int nello_heap(uint64_t v) { return !(v & 7) && v > 0x100000000ull && v < 0x7ff800000000ull; }
static void prova_schermo(uint64_t d)
{
	if (!nello_heap(d) || n_schermi >= SCHERMI) return;
	for (int i = 0; i < n_schermi; i++)
		if (schermi[i] == d) return;
	uint64_t f = funzione_acceleratore(d);
	if (f && (f == cd[MPACC].dove || f == cd[VFBACC].dove)) schermi[n_schermi++] = d;
}
/* V può essere lo schermo, o un elenco (o un nodo) che comincia con puntatori a schermi */
static void prova_valore(uint64_t v, int voci)
{
	int ok;
	if (!nello_heap(v)) return;
	prova_schermo(v);
	for (int i = 0; i < voci; i++) {
		uint64_t w = parola(v + (uint64_t)i * 8, &ok);
		if (!ok) return;
		prova_schermo(w);
	}
}
static const char *come = "";
static void cerca_schermi(void)
{
	static byte b[2048];
	int ok;
	n_schermi = 0;
	if (!n_catena) return;
	/* 1. le variabili che usa AddCGXDisplayDeviceToDeviceList (l'elenco degli schermi) */
	if (cd[AGGIUNGI].dove && leggi(cd[AGGIUNGI].dove, b, 0x300)) {
		come = "dall'elenco di AddCGXDisplayDeviceToDeviceList";
		for (int i = 0; i + 7 < 0x300; i++) {
			if ((b[i] & 0xf8) != 0x48 || (b[i + 2] & 0xc7) != 5 ||
			    (b[i + 1] != 0x8b && b[i + 1] != 0x89 && b[i + 1] != 0x8d && b[i + 1] != 0x3b && b[i + 1] != 0x39))
				continue;
			uint64_t g = cd[AGGIUNGI].dove + (uint64_t)i + 7 + (uint64_t)(int64_t)(int32_t)u32(b + i + 3);
			for (int k = 0; k < im_cd.n_dati; k++)
				if (g >= im_cd.dati[k].da && g + 8 <= im_cd.dati[k].a)
					prova_valore(parola(g, &ok), 16);
		}
		if (n_schermi) return;
	}
	/* 2. altrimenti tutti i dati scrivibili di CoreDisplay */
	come = "dai dati di CoreDisplay";
	for (int k = 0; k < im_cd.n_dati; k++)
		for (uint64_t a = (im_cd.dati[k].da + 7) & ~7ull; a < im_cd.dati[k].a; a += sizeof b) {
			size_t n = im_cd.dati[k].a - a < sizeof b ? (size_t)(im_cd.dati[k].a - a) & ~(size_t)7 : sizeof b;
			if (!n || !leggi(a, b, n)) continue;
			for (size_t i = 0; i < n; i += 8) prova_valore(u64(b + i), 4);
		}
}

/* ---- il processo figlio --------------------------------------------------------------------------------------- */
/* passo: quante tappe ha finito il figlio (4 per le domande, poi 5 per ogni schermo) */
typedef struct {
	int passo, iop, wsaa, wsm;
	struct { int errore, errore_mp, ha_metal; uint32_t acc, indice, mp, gl; uint64_t classe_gl, classe_sw; } s[SCHERMI];
} esito;

static void caduta_figlio(int sig) { _exit(100 + sig); }
static void figlio_pronto(void)
{
	static const int segnali[] = {4, 5, 6, 8, 10, 11, 12, 13};
	for (unsigned i = 0; i < sizeof segnali / sizeof *segnali; i++) signal(segnali[i], caduta_figlio);
}
/* aspetta il figlio al massimo DECIMI decimi di secondo: lo stato di waitpid, -1 se fermato, -2 se fork fallita */
static int aspetta(int pid, int decimi)
{
	int st = 0;
	if (pid < 0) return -2;
	for (int i = 0; i < decimi; i++) {
		if (waitpid(pid, &st, 1 /* WNOHANG */) == pid) return st;
		usleep(100000);
	}
	kill(pid, 9);
	waitpid(pid, &st, 0);
	return -1;
}
static void dici_figlio(const char *quale, int st)
{
	riga r;
	if (st == 0) return;
	inizio(&r);
	t(&r, quale);
	if (st == -1) t(&r, ": il figlio non ha finito in tempo (fermato)");
	else if (st == -2) t(&r, ": fork non riuscita");
	else if (st & 0x7f) { t(&r, ": figlio ucciso dal segnale "); num(&r, (uint64_t)(st & 0x7f)); }
	else if (((st >> 8) & 0xff) > 100) { t(&r, ": figlio caduto, segnale "); num(&r, (uint64_t)(((st >> 8) & 0xff) - 100)); }
	else { t(&r, ": figlio finito con codice "); num(&r, (uint64_t)((st >> 8) & 0xff)); }
	fine(&r);
}

typedef byte (*f_domanda)(void);                 /* CoreDisplay::UseIOPresentment() e simili: solo al */
typedef byte (*f_ha)(uint32_t);                  /* HaveMetalCompositorForAccelerator */
typedef uint32_t (*f_gl)(uint64_t);              /* CGXGLDisplayDeviceAccelerator(schermo) */
typedef uint64_t (*f_comp)(uint32_t);            /* WSGetCompositorForAccelerator(acceleratore) -> Compositor * */
typedef int (*f_acc)(uint64_t, int, uint32_t *, uint32_t *); /* MPAcceleratorForDisplayDevice */
#define F(tipo, s) ((tipo)(indirizzo)(s).dove)

/* la tabella virtuale del compositore: dice se è CompositorSW o CompositorMetal */
static uint64_t classe_di(uint64_t c)
{
	int ok;
	return c ? parola(c, &ok) : 0;
}
static void avanti(int fd, esito *e)
{
	e->passo++;
	write(fd, e, sizeof *e);
}
static void chiamate_figlio(int fd)
{
	static esito e;
	figlio_pronto();
	e.iop = e.wsaa = e.wsm = -1;
	avanti(fd, &e);
	if (cd[UIOP].dove) e.iop = F(f_domanda, cd[UIOP])() != 0;
	avanti(fd, &e);
	if (cd[WSAA].dove) e.wsaa = F(f_domanda, cd[WSAA])() != 0;
	avanti(fd, &e);
	if (sl[WSMETAL].dove) e.wsm = F(f_domanda, sl[WSMETAL])() != 0;
	avanti(fd, &e);
	for (int i = 0; i < n_schermi; i++) {
		e.s[i].errore = F(f_acc, cd[ACC])(schermi[i], 0, &e.s[i].acc, &e.s[i].indice);
		avanti(fd, &e);
		uint32_t indice = 0;
		if (funzione_acceleratore(schermi[i]) == cd[MPACC].dove)
			e.s[i].errore_mp = F(f_acc, cd[MPACC])(schermi[i], 0, &e.s[i].mp, &indice);
		avanti(fd, &e);
		if (sl[GLACC].dove) e.s[i].gl = F(f_gl, sl[GLACC])(schermi[i]);
		avanti(fd, &e);
		/* un compositore Metal che non c'è ancora non si crea qui: nel figlio le porte di IOKit non ci sono e la
		   risposta sarebbe falsa */
		e.s[i].ha_metal = e.s[i].gl && sl[HAMETAL].dove ? F(f_ha, sl[HAMETAL])(e.s[i].gl) != 0 : 0;
		avanti(fd, &e);
		if (sl[COMP].dove) {
			e.s[i].classe_sw = classe_di(F(f_comp, sl[COMP])(0));
			if (!e.s[i].gl) e.s[i].classe_gl = sl[GLACC].dove ? e.s[i].classe_sw : 0;
			else if (e.s[i].ha_metal) e.s[i].classe_gl = classe_di(F(f_comp, sl[COMP])(e.s[i].gl));
		}
		avanti(fd, &e);
	}
	_exit(0);
}

/* ---- valori di CoreFoundation in poche parole ------------------------------------------------------------------ */
static uint64_t (*cf_tipo)(const void *), (*cf_t_str)(void), (*cf_t_boo)(void), (*cf_t_num)(void), (*cf_t_diz)(void),
	(*cf_t_arr)(void), (*cf_t_dat)(void);
static byte (*cf_testo)(const void *, char *, long, uint32_t), (*cf_si)(const void *), (*cf_num)(const void *, long, void *);
static long (*cf_quanti)(const void *), (*cf_lung)(const void *), (*cf_n_dati)(const void *);
static void (*cf_voci)(const void *, const void **, const void **);
static const void *(*cf_elem)(const void *, long);
static const byte *(*cf_byte)(const void *);
#define PRENDI(v, nome) (*(void **)&(v) = dlsym((void *)-2 /* RTLD_DEFAULT */, nome))
static int prendi_cf(void)
{
	return PRENDI(cf_tipo, "CFGetTypeID") && PRENDI(cf_t_str, "CFStringGetTypeID") && PRENDI(cf_t_boo, "CFBooleanGetTypeID") &&
	       PRENDI(cf_t_num, "CFNumberGetTypeID") && PRENDI(cf_t_diz, "CFDictionaryGetTypeID") &&
	       PRENDI(cf_t_arr, "CFArrayGetTypeID") && PRENDI(cf_t_dat, "CFDataGetTypeID") &&
	       PRENDI(cf_testo, "CFStringGetCString") && PRENDI(cf_si, "CFBooleanGetValue") && PRENDI(cf_num, "CFNumberGetValue") &&
	       PRENDI(cf_quanti, "CFDictionaryGetCount") && PRENDI(cf_lung, "CFArrayGetCount") &&
	       PRENDI(cf_n_dati, "CFDataGetLength") && PRENDI(cf_voci, "CFDictionaryGetKeysAndValues") &&
	       PRENDI(cf_elem, "CFArrayGetValueAtIndex") && PRENDI(cf_byte, "CFDataGetBytePtr");
}
static void dici_cf(riga *r, const void *v)
{
	char b[200];
	if (!v) { t(r, "(assente)"); return; }
	uint64_t k = cf_tipo(v);
	if (k == cf_t_str()) t(r, cf_testo(v, b, sizeof b, 0x08000100) ? b : "(testo lungo)");
	else if (k == cf_t_boo()) t(r, cf_si(v) ? "si" : "no");
	else if (k == cf_t_num()) { uint64_t x = 0; cf_num(v, 4 /* SInt64 */, &x); esa(r, x); }
	else if (k == cf_t_dat()) {
		long n = cf_n_dati(v);
		const byte *p = cf_byte(v);
		t(r, "dati di "); num(r, (uint64_t)n); t(r, " byte");
		if (p && (n == 4 || n == 8)) { t(r, " = "); esa(r, n == 4 ? u32(p) : u64(p)); }
	}
	else if (k == cf_t_diz()) { t(r, "(dizionario di "); num(r, (uint64_t)cf_quanti(v)); t(r, ")"); }
	else if (k == cf_t_arr()) { t(r, "(elenco di "); num(r, (uint64_t)cf_lung(v)); t(r, ")"); }
	else t(r, "(altro tipo)");
}
/* le voci di un dizionario, anche dentro altri: tutte, o solo quelle che parlano di acceleratore e composizione */
static int righe_voci;
static void gira(const void *v, const char *dove, int fondo, int tutte)
{
	static const char *const PAROLE[] = {"ccel", "OpenGL", "GLWindow", "IOP", "Presentment", "WSAA", "Metal", "isEnabled", "isplayID"};
	static const void *k[6][256], *x[6][256];
	if (!v || fondo >= 6 || righe_voci > 90) return;
	uint64_t tipo = cf_tipo(v);
	if (tipo == cf_t_arr()) {
		long n = cf_lung(v);
		for (long i = 0; i < n && i < 16; i++) {
			riga r; r.n = 0;
			t(&r, dove); t(&r, "["); num(&r, (uint64_t)i); t(&r, "]");
			gira(cf_elem(v, i), r.b, fondo + 1, tutte);
		}
		return;
	}
	if (tipo != cf_t_diz() || cf_quanti(v) > 256) return;
	long n = cf_quanti(v);
	cf_voci(v, k[fondo], x[fondo]);
	for (long i = 0; i < n; i++) {
		char nome[80];
		if (cf_tipo(k[fondo][i]) != cf_t_str() || !cf_testo(k[fondo][i], nome, sizeof nome, 0x08000100)) continue;
		riga r; r.n = 0;
		t(&r, dove); t(&r, "/"); t(&r, nome);
		int interessa = tutte;
		for (unsigned p = 0; p < sizeof PAROLE / sizeof *PAROLE; p++) interessa |= strstr(nome, PAROLE[p]) != 0;
		if (interessa && righe_voci++ <= 90) {
			riga q;
			inizio(&q);
			t(&q, r.b); t(&q, " = "); dici_cf(&q, x[fondo][i]);
			fine(&q);
		}
		uint64_t kt = cf_tipo(x[fondo][i]);
		if (kt == cf_t_diz() || kt == cf_t_arr()) gira(x[fondo][i], r.b, fondo + 1, tutte);
	}
}

/* ---- il dizionario di stato di CoreDisplay (CreateCoreDisplayStateDictWithOptions), nel figlio ----------------- */
static int convenzione; /* 1: le opzioni sono il primo argomento; 2: prima c'è il posto del risultato; 0: non si sa */
static void leggi_convenzione(void)
{
	/* il tipo restituito non sta nel nome C++: si ricava dal registro da cui la funzione salva le opzioni a
	   [rbp-0x35c] (edi: primo argomento; esi: il primo è il posto dove scrivere il risultato) */
	byte b[256];
	convenzione = 0;
	if (!cd[STATO].dove || !leggi(cd[STATO].dove, b, sizeof b)) return;
	for (int i = 1; i + 6 <= (int)sizeof b; i++)
		if (b[i] == 0x89 && u32(b + i + 2) == 0xfffffca4u && (b[i + 1] == 0xbd || b[i + 1] == 0xb5) && (b[i - 1] & 0xf0) != 0x40) {
			convenzione = b[i + 1] == 0xbd ? 1 : 2;
			return;
		}
}
static void stato_figlio(void)
{
	void *posto = 0;
	figlio_pronto();
	if (convenzione == 1) posto = ((void *(*)(uint32_t))(indirizzo)cd[STATO].dove)(0xffffffffu);
	else ((void *(*)(void **, uint32_t))(indirizzo)cd[STATO].dove)(&posto, 0xffffffffu);
	righe_voci = 0;
	if (!posto) dillo("stato di CoreDisplay: nullo", "");
	else gira(posto, "stato", 0, 0);
	_exit(0);
}

/* ---- registro di sistema: framebuffer e acceleratore ---------------------------------------------------------- */
static void dici_servizio(riga *r, unsigned s)
{
	char cl[128];
	uint64_t id = 0;
	cl[0] = 0;
	if (IOObjectGetClass(s, cl) != 0) { t(r, "(porta "); esa(r, s); t(r, " non valida)"); return; }
	IORegistryEntryGetRegistryEntryID(s, &id);
	t(r, cl); t(r, " id "); esa(r, id);
}
static void registro(const char *classe)
{
	static const char *const CHIAVI[] = {"IOAccelTypes", "IOAccelIndex", "IOAccelRevision", "IOFBDependentID",
					     "IOFBDependentIndex", "AccelCaps", "IOAccelDisplayPipeCapabilities"};
	unsigned it = 0, s;
	int trovati = 0;
	void *cerca = IOServiceMatching(classe);
	if (!cerca || IOServiceGetMatchingServices(0, cerca, &it) != 0) it = 0;
	while (it && (s = IOIteratorNext(it))) {
		trovati++;
		for (unsigned i = 0; i < sizeof CHIAVI / sizeof *CHIAVI; i++) {
			void *k = CFStringCreateWithCString(0, CHIAVI[i], 0x08000100);
			void *v = k ? IORegistryEntryCreateCFProperty(s, k, 0, 0) : 0;
			riga r;
			inizio(&r);
			t(&r, "registro, "); t(&r, classe); t(&r, " "); dici_servizio(&r, s);
			t(&r, ": "); t(&r, CHIAVI[i]); t(&r, " = "); dici_cf(&r, v);
			/* IOAccelTypes è il percorso dell'acceleratore: porta a un servizio che esiste? */
			char via[512];
			if (!i && v && cf_tipo(v) == cf_t_str() && cf_testo(v, via, sizeof via, 0x08000100)) {
				unsigned a = IORegistryEntryFromPath(0, via);
				t(&r, " -> ");
				if (a) { dici_servizio(&r, a); IOObjectRelease(a); } else t(&r, "percorso che non esiste");
			}
			fine(&r);
			if (v) {
				righe_voci = 60; /* al massimo una trentina di righe */
				gira(v, CHIAVI[i], 0, 1);
				CFRelease(v);
			}
			if (k) CFRelease(k);
		}
		IOObjectRelease(s);
	}
	if (it) IOObjectRelease(it);
	if (!trovati) dillo("registro: nessun servizio ", classe);
}

/* ---- un giro della diagnosi ------------------------------------------------------------------------------------ */
static const char *nome_classe(uint64_t v)
{
	if (!v) return "?";
	if (sl[VT_SW].dove && v == sl[VT_SW].dove + 16) return "CompositorSW (processore)";
	if (sl[VT_METAL].dove && v == sl[VT_METAL].dove + 16) return "CompositorMetal";
	return "di una classe non riconosciuta";
}
static void un_dispositivo(int i, const esito *e, int tipo_ok, uint32_t tipo, int puo_ok, int puo)
{
	riga r;
	uint64_t d = schermi[i], s = 0;
	uint32_t segni = 0, bit = 0;
	byte q[0x20];
	int ok = 0, bit_ok = leggi(d + 0x64, &bit, 4), segni_ok = segni_a >= 0 && leggi(d + (uint64_t)segni_a, &segni, 4);
	if (stato_a >= 0) s = parola(d + (uint64_t)stato_a, &ok);
	ok = ok && leggi(s + 0x120, q, sizeof q);
	inizio(&r);
	t(&r, "dispositivo "); num(&r, (uint64_t)i + 1); t(&r, " di "); num(&r, (uint64_t)n_schermi);
	t(&r, funzione_acceleratore(d) == cd[MPACC].dove ? " (framebuffer vero" : " (framebuffer virtuale");
	t(&r, ", trovato "); t(&r, come); t(&r, "): ");
	if (ok) {
		t(&r, "stato +0x128="); num(&r, q[8]); t(&r, " +0x129="); num(&r, q[9]);
		t(&r, " +0x12e="); num(&r, q[0xe]); t(&r, " +0x133="); num(&r, q[0x13]);
	} else t(&r, "stato non leggibile");
	if (bit_ok) { t(&r, "; +0x64="); esa(&r, bit); t(&r, bit & 0x10 ? " (bit 0x10 acceso)" : " (bit 0x10 spento)"); }
	if (segni_ok) { t(&r, "; segni & 0x280 = "); esa(&r, segni & 0x280); }
	fine(&r);
	if (ok) {
		/* le condizioni di update_gl_acceleration rifatte sui valori di adesso */
		inizio(&r);
		t(&r, "update_gl_acceleration con questi valori: ");
		if (!q[8] && !segni_ok) t(&r, "non si sa (+0x128 = 0, segni 0x280 non letti)");
		else if (!q[8] && !(segni & 0x280)) t(&r, "si ferma a +0x2e (+0x128 = 0 e segni 0x280 spenti)");
		else if (q[9] != 1) t(&r, "si ferma a +0x3b (+0x129 non e' 1)");
		else if (q[0xe] == 1 && e->iop < 0) t(&r, "non si sa (UseIOPresentment senza risposta)");
		else if (q[0xe] == 1 && !e->iop) t(&r, "si ferma a +0x51 (+0x12e = 1 e UseIOPresentment = no)");
		else t(&r, "passa i primi controlli e chiede l'acceleratore");
		fine(&r);
	}
	int fatte = e->passo - 4 - 5 * i; /* tappe finite per questo schermo */
	if (fatte < 5) {
		inizio(&r);
		t(&r, "attenzione: il figlio ha finito "); num(&r, (uint64_t)(fatte > 0 ? fatte : 0)); t(&r, " tappe su 5 per questo schermo");
		fine(&r);
	}
	if (fatte >= 1) {
		inizio(&r);
		t(&r, "CGXAcceleratorForDisplayDevice="); esa(&r, e->s[i].acc);
		t(&r, " (errore "); num(&r, (uint32_t)e->s[i].errore); t(&r, ", indice "); num(&r, e->s[i].indice); t(&r, ")");
		if (fatte >= 2) {
			t(&r, " MPAcceleratorForDisplayDevice="); esa(&r, e->s[i].mp);
			t(&r, " (errore "); num(&r, (uint32_t)e->s[i].errore_mp); t(&r, ")");
		}
		if (fatte >= 3) { t(&r, " CGXGLDisplayDeviceAccelerator="); esa(&r, e->s[i].gl); }
		uint32_t porta = e->s[i].gl ? e->s[i].gl : e->s[i].acc;
		if (porta) { t(&r, "; e' "); dici_servizio(&r, porta); }
		fine(&r);
	}
	inizio(&r);
	t(&r, "ESITO schermo "); num(&r, (uint64_t)i + 1); t(&r, ": acceleratore ");
	int gl_ok = fatte >= 3 && sl[GLACC].dove;
	t(&r, !gl_ok ? "?" : e->s[i].gl ? "SI" : "NO"); t(&r, "; compositore scelto: ");
	if (fatte >= 5 && e->s[i].classe_gl) t(&r, nome_classe(e->s[i].classe_gl));
	else if (gl_ok && fatte >= 4 && sl[HAMETAL].dove && e->s[i].gl && !e->s[i].ha_metal && tipo_ok && puo_ok)
		t(&r, tipo != 0 && tipo != 2 ? "CompositorSW (scelta forzata)" :
		      puo ? "Metal, ma il compositore per questo acceleratore non e' ancora nato" : "CompositorSW (Metal non possibile)");
	else t(&r, "?");
	/* CGXDisplayDeviceHasAccelerator e device_composite_windows chiedono l'acceleratore solo con questo bit */
	if (gl_ok && e->s[i].gl && bit_ok && !(bit & 0x10)) t(&r, "; attenzione: bit 0x10 di +0x64 spento, device_composite_windows usa il compositore senza acceleratore");
	fine(&r);
}
static void giro(int con_stato)
{
	static esito e;
	riga r;
	byte b[8];
	uint32_t tipo = 0;
	byte puo = 0;

	if (cd[UIOP].dove && leggi(cd[UIOP].dove, b, 8)) {
		inizio(&r);
		t(&r, "primi 3 byte di UseIOPresentment:");
		for (int i = 0; i < 3; i++) { t(&r, " "); esa(&r, b[i]); }
		t(&r, b[0] == 0x31 && b[1] == 0xc0 && b[2] == 0xc3 ? " (fix40 presente)" :
		      b[0] == 0x80 && b[1] == 0x3d && b[2] == 0x16 ? " (originali, fix40 assente)" : " (non riconosciuti)");
		fine(&r);
	}

	/* variabili globali della scelta */
	uint64_t gl = sl[GLACC].dove, g2 = 0;
	uint64_t g_tipo = globale(sl[COMP].dove, 0x12, 0x8b, 0x05, 6), g_puo = globale(sl[COMP].dove, 0x38, 0xf6, 0x05, 7);
	for (int i = 0x25; !g2 && i <= 0x2c; i++) { /* quella confrontata a +0x32, letta (o scambiata) subito prima */
		g2 = globale(gl, i, 0x8a, 0x05, 6);
		if (!g2) g2 = globale(gl, i, 0x86, 0x05, 6);
	}
	inizio(&r);
	t(&r, "globali: CGXGLDisplayDeviceAccelerator +0x1c");
	dici_globale(&r, "", globale(gl, 0x1c, 0x80, 0x3d, 7), 1);
	dici_globale(&r, "+0x32", g2, 1);
	dici_globale(&r, "WSMetalCompositorEnabled +0x0", globale(sl[WSMETAL].dove, 0, 0x83, 0x3d, 7), 4);
	dici_globale(&r, "WSGetCompositorForAccelerator +0x18 (0: scelta automatica)", g_tipo, 4);
	dici_globale(&r, "+0x38 (1: Metal possibile)", g_puo, 1);
	fine(&r);
	int tipo_ok = g_tipo && leggi(g_tipo, &tipo, 4), puo_ok = g_puo && leggi(g_puo, &puo, 1);

	/* le domande, nel figlio */
	cerca_schermi();
	int fd[2], st = -2;
	memcpy(&e, &(esito){0}, sizeof e);
	e.iop = e.wsaa = e.wsm = -1;
	if (pipe(fd) == 0) {
		static esito x;
		int pid = fork();
		if (pid == 0) { close(fd[0]); chiamate_figlio(fd[1]); }
		close(fd[1]);
		st = aspetta(pid, 100);
		while (read(fd[0], &x, sizeof x) == (long)sizeof x) memcpy(&e, &x, sizeof e);
		close(fd[0]);
	}
	dici_figlio("domande a CoreDisplay e SkyLight", st);
	inizio(&r);
	t(&r, "UseIOPresentment="); t(&r, sino(e.iop));
	t(&r, " EnableWSAA="); t(&r, sino(e.wsaa));
	t(&r, " WSMetalCompositorEnabled="); t(&r, sino(e.wsm));
	fine(&r);

	if (!n_schermi)
		dillo("ESITO: schermi di CoreDisplay non trovati: ",
		      !n_catena ? "istruzioni di CGXAcceleratorForDisplayDevice non riconosciute" :
		      !cd[MPACC].dove ? "MPAcceleratorForDisplayDevice non trovata" : "nessun indirizzo porta alla funzione dell'acceleratore");
	for (int i = 0; i < n_schermi; i++) un_dispositivo(i, &e, tipo_ok, tipo, puo_ok, puo & 1);

	if (!prendi_cf()) return;
	registro("IOFramebuffer");
	registro("IOAccelerator");
	if (!con_stato) return;
	leggi_convenzione();
	if (!convenzione) {
		dillo("stato di CoreDisplay non chiesto: ", cd[STATO].dove ? "firma non ricavabile dai byte" : "funzione non trovata");
		return;
	}
	int pid = fork();
	if (pid == 0) stato_figlio();
	dici_figlio("stato di CoreDisplay", aspetta(pid, 100));
}

/* ---- HML_SCHERMO=2: via fix40 dalla memoria -------------------------------------------------------------------- */
/* fix40 (gen_cache.py di Anathema) scrive 31 c0 c3 al posto di 80 3d 16 all'inizio di UseIOPresentment. 0 = riuscito */
static int rimetti_byte(uint64_t f)
{
	static const byte ORIGINALE[3] = {0x80, 0x3d, 0x16};
	byte b[3];
	uint64_t pag = f & ~4095ull;
	/* con VM_PROT_COPY la pagina diventa una copia privata: il file e gli altri processi restano come sono */
	if (mach_vm_protect(mach_task_self_, pag, 4096, 0, 1 | 2 | 0x10 /* lettura, scrittura, copia */) != 0) return 1;
	memcpy((void *)(indirizzo)f, ORIGINALE, 3);
	if (mach_vm_protect(mach_task_self_, pag, 4096, 0, 1 | 4 /* lettura, esecuzione */) != 0) return 2;
	return leggi(f, b, 3) && b[0] == 0x80 && b[1] == 0x3d && b[2] == 0x16 ? 0 : 3;
}
static void togli_fix40(void)
{
	uint64_t f = cd[UIOP].dove;
	byte b[8];
	if (!f || !leggi(f, b, 8)) { dillo("fix40: UseIOPresentment non trovata, non si tocca niente", ""); return; }
	if (b[0] == 0x80 && b[1] == 0x3d && b[2] == 0x16) { dillo("fix40: gia' assente, niente da togliere", ""); return; }
	/* dopo i 3 byte resta la coda dell'istruzione originale: confronto con 1 e salto condizionato */
	if (b[0] != 0x31 || b[1] != 0xc0 || b[2] != 0xc3 || b[6] != 1 || b[7] != 0x75 || (f & 4095) > 4096 - 8) {
		dillo("fix40: byte inattesi, non si tocca niente", "");
		return;
	}
	/* prima in un figlio: scrive, rimette i permessi e chiama la funzione. Se il kernel rifiuta la pagina cambiata (firma
	   del codice), muore il figlio e WindowServer resta com'era */
	int pid = fork();
	if (pid == 0) {
		figlio_pronto();
		int no = rimetti_byte(f);
		_exit(no ? no : 40 + (F(f_domanda, cd[UIOP])() != 0));
	}
	int st = aspetta(pid, 50), codice = st >= 0 && !(st & 0x7f) ? (st >> 8) & 0xff : -1;
	if (codice != 40 && codice != 41) {
		dici_figlio("fix40: prova nel figlio NON riuscita, WindowServer non toccato", st);
		return;
	}
	int no = rimetti_byte(f);
	dillo("fix40: ", !no ? "tolta dalla memoria di WindowServer (prova nel figlio riuscita)" :
	      no == 1 ? "permessi della pagina rifiutati" : "scrittura NON riuscita");
}

static void *filo(void *x)
{
	static const unsigned QUANDO[] = {25, 45, 120};
	(void)x;
	for (unsigned i = 0; i < sizeof QUANDO / sizeof *QUANDO; i++) {
		while (istante < QUANDO[i]) { sleep(1); istante++; }
		if (!c_e_cd && (c_e_cd = trova_immagine("/CoreDisplay", &im_cd))) cerca_simboli(&im_cd, cd, N_CD);
		if (!c_e_sl && (c_e_sl = trova_immagine("/SkyLight", &im_sl))) cerca_simboli(&im_sl, sl, N_SL);
		if (!c_e_cd || !c_e_sl) { dillo("CoreDisplay o SkyLight non caricate o senza simboli", ""); continue; }
		riga r;
		inizio(&r);
		t(&r, "nomi non trovati:");
		int mancano = 0;
		for (int k = 0; k < N_CD; k++) if (!cd[k].dove) { mancano++; t(&r, " "); t(&r, cd[k].nome); }
		for (int k = 0; k < N_SL; k++) if (!sl[k].dove) { mancano++; t(&r, " "); t(&r, sl[k].nome); }
		if (!mancano) t(&r, " nessuno");
		fine(&r);
		leggi_distanze();
		giro(i > 0);
	}
	dillo("fine della diagnosi", "");
	return 0;
}

/* dal costruttore dell'adattatore, solo in WindowServer */
__attribute__((visibility("hidden"))) void schermo_avvia(void)
{
	const char *v = getenv("HML_SCHERMO");
	if (!v || (v[0] != '1' && v[0] != '2') || v[1]) return;
	dillo("diagnosi attiva, HML_SCHERMO=", v);
	if (v[0] == '2') {
		if ((c_e_cd = trova_immagine("/CoreDisplay", &im_cd))) {
			cerca_simboli(&im_cd, cd, N_CD);
			togli_fix40();
		} else dillo("fix40: CoreDisplay non ancora caricata, non si tocca niente", "");
	}
	void *filo_id[2];
	pthread_create(filo_id, 0, filo, 0);
}
