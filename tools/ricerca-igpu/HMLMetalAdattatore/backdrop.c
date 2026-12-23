/*
 * Incluso da adattatore.c (in fondo). Solo metal=si-ca con hml_bd=1 (HML_METAL_BACKDROP=1), in WindowServer, solo per
 * le prove: punti di arresto (int3) all'inizio di alcune funzioni interne di QuartzCore, per leggere i campi di
 * CA::Render::Update che il crash di CA::OGL::prepare_layers_roi+0x125 trova incoerenti:
 *   +0x218 (4 byte)  quanti backdrop ha l'aggiornamento (lo scrive Updater::prepare_layer)
 *   +0x248 (8 byte)  la tabella delle loro invalidazioni (la crea solo Update::finalize_backdrop_invalidations)
 *   +0x56b (1 byte)  bit 4: finalize_backdrop_invalidations fatta (prima di fix63 di Anathema, prepare_layers_roi
 *                    si fermava con un assert se il bit era spento; fix63 ha tolto quel salto)
 * Le funzioni si trovano per nome nella tabella dei simboli di QuartzCore (LC_SYMTAB nella cache, già in memoria).
 * Il punto di arresto si mette solo su funzioni che cominciano con «push rbp» (0x55): nel gestore di SIGTRAP si fa
 * la push a mano e si va avanti, senza togliere il punto. Le scritture nel testo della cache usano VM_PROT_COPY
 * (copia privata della pagina): se il kernel non lo permette, la riga lo dice e non si fa niente.
 * Con hml_bd=2 anche una correzione solo per le prove: all'ingresso di prepare_layers_roi, se il bit 4 è spento e
 * la tabella non c'è, si chiama finalize_backdrop_invalidations(false) sull'aggiornamento (come avrebbe dovuto fare
 * chi lo prepara); con hml_bd=3 invece il conteggio +0x218 si mette a 0 (nessun backdrop per il calcolo delle regioni).
 * Nessun byte di Apple nel rapporto: nomi, distanze e numeri.
 */
extern int sigaction(int, const void *, void *);
extern int mach_vm_protect(mach_port_t_, uint64_t, uint64_t, int, int);
extern const void *_dyld_get_image_header(unsigned int);
extern intptr_t _dyld_get_image_vmaddr_slide(unsigned int);

static int bd_modo; /* 0 spento, 1 traccia, 2 traccia + finalize forzata, 3 traccia + conteggio a 0 */
enum { BD_ROI, BD_FIN, BD_ADD, BD_ALL, BD_PREP, BD_REM, BD_UPD1, BD_UPD2, BD_INV, BD_ALTRO1, BD_ALTRO2, BD_ALTRO3, BD_N };
static const char *const BD_PREFISSO[BD_N] = {
	"__ZN2CA3OGL18prepare_layers_roiE",
	"__ZN2CA6Render6Update31finalize_backdrop_invalidationsE",
	"__ZN2CA6Render6Update26add_backdrop_invalidationsE",
	"__ZN2CA6Render6Update18added_all_contextsE",
	"__ZN2CA6Render7Updater13prepare_layerE",
	"__CARenderUpdateRemoveContextNode",
	"__ZN2CA6Render6UpdateC1E",
	"__ZN2CA6Render6UpdateC2E",
	"__ZN2CA6Render6Update26invalidate_backdrop_shapesE",
	0, 0, 0, /* dall'ambiente: HML_METAL_BACKDROP_ALTRE=prefisso,prefisso,prefisso */
};
static const char *const BD_BREVE[BD_N] = {"roi", "finalize", "add_bd", "added_all", "prepare_layer", "remove_node",
					   "Update()", "Update()2", "inv_shapes", "altra1", "altra2", "altra3"};
static uint64_t bd_ind[BD_N];      /* indirizzo della funzione in memoria */
static int bd_armato[BD_N];
static unsigned bd_colpi[BD_N], bd_righe[BD_N], bd_righe_tot;
static uint64_t bd_qc;             /* inizio di QuartzCore in memoria */
static uint64_t bd_ultimo_upd;     /* l'ultimo CA::Render::Update costruito */
static uint64_t bd_ultimo_roi;     /* l'ultimo aggiornamento visto da prepare_layers_roi */
static unsigned bd_stato_ult[BD_N];
static unsigned bd_corretti, bd_roi_senza_bit, bd_roi_con_bit, bd_roi_null;
static char bd_altre[3][120];
typedef void (*bd_azione)(int, void *, void *);
static struct { bd_azione h; unsigned mask; int flags; } bd_vecchia, bd_nostra;
static void (*bd_finalize)(uint64_t, int);

static int bd_leggi(uint64_t a, void *out, uint64_t n)
{
	uint64_t got = 0;
	if (a < 0x100000 || a > 0x7fffffffffffull)
		return 0;
	return mach_vm_read_overwrite(mach_task_self_, a, n, (uint64_t)(uintptr_t_)out, &got) == 0 && got == n;
}

/* lo stato di un aggiornamento, in poche cifre: conteggio, tabella sì/no, bit 4 */
static unsigned bd_stato(uint64_t u, unsigned *n, uint64_t *t, unsigned char *b)
{
	*n = 0; *t = 0; *b = 0;
	if (!bd_leggi(u + 0x218, n, 4) || !bd_leggi(u + 0x248, t, 8) || !bd_leggi(u + 0x56b, b, 1))
		return 0xffffffff;
	return (*n ? 1 : 0) | (*t ? 2 : 0) | ((*b & 4) ? 4 : 0) | 8;
}

static void bd_riga(int k, uint64_t u, uint64_t ritorno, const char *nota)
{
	unsigned n; uint64_t t; unsigned char b;
	unsigned s = u ? bd_stato(u, &n, &t, &b) : 0;
	/* le prime 25 per funzione, poi solo i cambiamenti di stato; in tutto al massimo 700 righe */
	if (bd_righe_tot >= 700 || (bd_righe[k] >= 25 && s == bd_stato_ult[k] && !nota))
		return;
	bd_stato_ult[k] = s;
	bd_righe[k]++;
	bd_righe_tot++;
	linea l; l.n = 0; l.b[0] = 0;
	ag(&l, "bd ");
	agn(&l, secondi);
	ag(&l, "s ");
	ag(&l, BD_BREVE[k]);
	ag(&l, " n.");
	agn(&l, bd_colpi[k]);
	if (u) {
		ag(&l, " upd ");
		agx(&l, u);
		if (s == 0xffffffff)
			ag(&l, " (non leggibile)");
		else {
			ag(&l, " +218=");
			agn(&l, n);
			ag(&l, " +248=");
			agx(&l, t);
			ag(&l, " +56b=");
			agx(&l, b);
		}
	}
	if (ritorno >= bd_qc && ritorno < bd_qc + 0x10000000ull) {
		ag(&l, " da QC+");
		agx(&l, ritorno - bd_qc);
	} else {
		ag(&l, " da ");
		agx(&l, ritorno);
	}
	if (nota) {
		ag(&l, " ");
		ag(&l, nota);
	}
	manda(&l);
}

/* registri nel contesto del segnale (macOS x86_64): uc_mcontext a +48, __ss dopo __es (16 byte) */
#define R_RDI 32
#define R_RSI 40
#define R_RBP 48
#define R_RSP 56
#define R_RIP 128
static void bd_trappola(int sig, void *info, void *uc)
{
	uint64_t *ss = (uint64_t *)(*(char **)((char *)uc + 48) + 16);
	uint64_t rip = ss[R_RIP / 8] - 1;
	int k;
	for (k = 0; k < BD_N; k++)
		if (bd_armato[k] && bd_ind[k] == rip)
			break;
	if (k == BD_N) {
		/* non è nostro: al gestore di prima (m27aot), come se noi non ci fossimo */
		if (bd_vecchia.h && (uintptr_t_)bd_vecchia.h > 1) {
			if (bd_vecchia.flags & 0x40)
				bd_vecchia.h(sig, info, uc);
			else
				((void (*)(int))bd_vecchia.h)(sig);
		} else {
			sigaction(5, &bd_vecchia, 0);
		}
		return;
	}
	uint64_t rdi = ss[R_RDI / 8], rsp = ss[R_RSP / 8];
	uint64_t ritorno = *(uint64_t *)rsp;
	/* la «push rbp» che il punto di arresto ha preso il posto */
	rsp -= 8;
	*(uint64_t *)rsp = ss[R_RBP / 8];
	ss[R_RSP / 8] = rsp;
	ss[R_RIP / 8] = rip + 1;
	bd_colpi[k]++;
	switch (k) {
	case BD_ROI: {
		uint64_t u = 0;
		if (!bd_leggi(rdi + 8, &u, 8))
			break;
		if (u == bd_ultimo_roi)
			break; /* è ricorsiva: una riga per aggiornamento */
		bd_ultimo_roi = u;
		unsigned n; uint64_t t; unsigned char b;
		unsigned s = bd_stato(u, &n, &t, &b);
		if (s != 0xffffffff) {
			if (b & 4) bd_roi_con_bit++; else bd_roi_senza_bit++;
			if (n && !t) bd_roi_null++;
		}
		const char *nota = 0;
		if (s != 0xffffffff && !(b & 4) && n && !t) {
			if (bd_modo == 2 && bd_finalize) {
				bd_finalize(u, 0);
				bd_corretti++;
				nota = "CORRETTO: finalize_backdrop_invalidations(false) chiamata qui";
			} else if (bd_modo == 3) {
				unsigned zero = 0;
				memcpy((void *)(uintptr_t_)(u + 0x218), &zero, 4);
				bd_corretti++;
				nota = "CORRETTO: conteggio +0x218 messo a 0";
			}
		}
		bd_riga(k, u, ritorno, nota);
		if (nota)
			bd_riga(k, u, ritorno, "(dopo la correzione)");
		break;
	}
	case BD_UPD1: case BD_UPD2:
		bd_ultimo_upd = rdi;
		bd_riga(k, 0, ritorno, 0);
		break;
	case BD_PREP: {
		/* il primo argomento è GlobalState&: l'aggiornamento non si sa dove sia, si usa l'ultimo costruito */
		bd_riga(k, bd_ultimo_upd, ritorno, 0);
		break;
	}
	case BD_FIN: case BD_ADD: case BD_ALL: case BD_REM: case BD_INV:
		bd_riga(k, rdi, ritorno, 0);
		break;
	default: {
		linea l; l.n = 0; l.b[0] = 0;
		ag(&l, "rdi ");
		agx(&l, rdi);
		ag(&l, " rsi ");
		agx(&l, ss[R_RSI / 8]);
		bd_riga(k, bd_ultimo_upd, ritorno, l.b);
		break;
	}
	}
}

/* il gestore di SIGTRAP: nostro, con quello di prima (m27aot) per i casi non nostri. m27aot può metterne uno suo
   dopo di noi: si controlla ogni secondo e si rimette */
static int bd_gestore(void)
{
	struct { bd_azione h; unsigned mask; int flags; } ora;
	if (sigaction(5, 0, &ora) != 0)
		return 0;
	if (ora.h == bd_trappola)
		return 1;
	bd_vecchia.h = ora.h; bd_vecchia.mask = ora.mask; bd_vecchia.flags = ora.flags;
	bd_nostra.h = bd_trappola; bd_nostra.mask = 0; bd_nostra.flags = 0x40 | 0x10; /* SA_SIGINFO | SA_NODEFER: la finalize chiamata dal gestore ha il suo punto */
	return sigaction(5, &bd_nostra, 0) == 0;
}

static int bd_inizia(const char *nome, const char *pre)
{
	while (*pre && *nome == *pre) nome++, pre++;
	return !*pre;
}

/* gli indirizzi delle funzioni, dalla tabella dei simboli di QuartzCore */
static int bd_cerca(void)
{
	unsigned i, n = _dyld_image_count();
	for (i = 0; i < n; i++) {
		const char *p = _dyld_get_image_name(i);
		if (p && strstr(p, "/QuartzCore.framework/"))
			break;
	}
	if (i == n)
		return 0;
	const unsigned char *h = _dyld_get_image_header(i);
	intptr_t slide = _dyld_get_image_vmaddr_slide(i);
	bd_qc = (uint64_t)(uintptr_t_)h;
	uint32_t ncmds = *(const uint32_t *)(h + 16);
	const unsigned char *c = h + 32;
	uint64_t le_vm = 0, le_off = 0;
	uint32_t symoff = 0, nsyms = 0, stroff = 0;
	for (uint32_t k = 0; k < ncmds; k++) {
		uint32_t cmd = *(const uint32_t *)c, size = *(const uint32_t *)(c + 4);
		if (cmd == 0x19 && bd_inizia((const char *)c + 8, "__LINKEDIT")) {
			le_vm = *(const uint64_t *)(c + 24);
			le_off = *(const uint64_t *)(c + 40);
		} else if (cmd == 2) {
			symoff = *(const uint32_t *)(c + 8);
			nsyms = *(const uint32_t *)(c + 12);
			stroff = *(const uint32_t *)(c + 16);
		}
		c += size;
	}
	if (!le_vm || !nsyms) {
		scrivi("traccia bd: QuartzCore senza LC_SYMTAB o __LINKEDIT", "", "");
		return -1;
	}
	uint64_t base = le_vm + (uint64_t)slide - le_off;
	const unsigned char *tab = (const unsigned char *)(uintptr_t_)(base + symoff);
	const char *str = (const char *)(uintptr_t_)(base + stroff);
	unsigned char prova_b;
	if (!bd_leggi((uint64_t)(uintptr_t_)tab, &prova_b, 1) || !bd_leggi((uint64_t)(uintptr_t_)str, &prova_b, 1)) {
		scrivi("traccia bd: la tabella dei simboli di QuartzCore non è in memoria", "", "");
		return -1;
	}
	unsigned trovati = 0;
	for (uint32_t s = 0; s < nsyms; s++) {
		const unsigned char *e = tab + 16 * s;
		uint32_t strx = *(const uint32_t *)e;
		unsigned char tipo = e[4];
		if ((tipo & 0xe0) || (tipo & 0x0e) != 0x0e)
			continue;
		const char *nm = str + strx;
		if (nm[0] != '_')
			continue;
		for (int k = 0; k < BD_N; k++) {
			const char *pre = BD_PREFISSO[k] ? BD_PREFISSO[k] : (k >= BD_ALTRO1 ? bd_altre[k - BD_ALTRO1] : 0);
			if (bd_ind[k] || !pre || !*pre)
				continue;
			if (bd_inizia(nm, pre)) {
				bd_ind[k] = *(const uint64_t *)(e + 8) + (uint64_t)slide;
				trovati++;
			}
		}
		if (bd_inizia(nm, "__ZN2CA6Render6Update31finalize_backdrop_invalidationsEb"))
			bd_finalize = (void (*)(uint64_t, int))(uintptr_t_)(*(const uint64_t *)(e + 8) + (uint64_t)slide);
	}
	linea l; l.n = 0; l.b[0] = 0;
	ag(&l, "bd: QuartzCore a ");
	agx(&l, bd_qc);
	ag(&l, ", simboli ");
	agn(&l, nsyms);
	ag(&l, ", funzioni trovate ");
	agn(&l, trovati);
	ag(&l, ":");
	for (int k = 0; k < BD_N; k++)
		if (bd_ind[k]) {
			ag(&l, " ");
			ag(&l, BD_BREVE[k]);
			ag(&l, "=QC+");
			agx(&l, bd_ind[k] - bd_qc);
		}
	manda(&l);
	return 1;
}

static void bd_arma(void)
{
	for (int k = 0; k < BD_N; k++) {
		if (!bd_ind[k] || bd_armato[k])
			continue;
		unsigned char primo = 0;
		linea l; l.n = 0; l.b[0] = 0;
		ag(&l, "bd: ");
		ag(&l, BD_BREVE[k]);
		if (!bd_leggi(bd_ind[k], &primo, 1) || primo != 0x55) {
			ag(&l, " non comincia con push rbp (primo byte ");
			agx(&l, primo);
			ag(&l, "): niente punto di arresto");
			manda(&l);
			bd_armato[k] = -1;
			continue;
		}
		uint64_t pag = bd_ind[k] & ~0xfffull;
		int kr = mach_vm_protect(mach_task_self_, pag, 0x2000, 0, 1 | 2 | 0x10); /* READ|WRITE|COPY */
		if (kr) {
			ag(&l, " mach_vm_protect (scrittura) ");
			agx(&l, (uint64_t)(unsigned)kr);
			ag(&l, ": niente punto di arresto");
			manda(&l);
			bd_armato[k] = -1;
			continue;
		}
		bd_armato[k] = 1; /* prima di scrivere: il gestore deve riconoscerlo subito */
		*(volatile unsigned char *)(uintptr_t_)bd_ind[k] = 0xcc;
		kr = mach_vm_protect(mach_task_self_, pag, 0x2000, 0, 1 | 4); /* READ|EXECUTE */
		ag(&l, " punto di arresto messo");
		if (kr) {
			ag(&l, " (protezione di nuovo r-x: ");
			agx(&l, (uint64_t)(unsigned)kr);
			ag(&l, ")");
		}
		manda(&l);
	}
}

/* dal thread della traccia, una volta al secondo */
static void bd_ogni_secondo(void)
{
	static int cercato, gestore_ok;
	if (!bd_modo)
		return;
	if (!cercato && secondi >= 1) {
		int r = bd_cerca();
		if (r)
			cercato = 1;
		if (r < 0)
			bd_modo = 0;
		return;
	}
	if (!cercato)
		return;
	int g = bd_gestore();
	if (g != gestore_ok) {
		gestore_ok = g;
		scrivi("traccia bd: gestore di SIGTRAP ", g ? "nostro (quello di prima tenuto per gli altri casi)" : "NON messo", "");
	}
	if (g && secondi >= 3)
		bd_arma();
	if (secondi % 30 == 0) {
		linea l; l.n = 0; l.b[0] = 0;
		ag(&l, "bd conti a ");
		agn(&l, secondi);
		ag(&l, "s:");
		for (int k = 0; k < BD_N; k++)
			if (bd_armato[k] == 1) {
				ag(&l, " ");
				ag(&l, BD_BREVE[k]);
				ag(&l, "=");
				agn(&l, bd_colpi[k]);
			}
		ag(&l, "; roi con il bit 4 ");
		agn(&l, bd_roi_con_bit);
		ag(&l, ", senza ");
		agn(&l, bd_roi_senza_bit);
		ag(&l, ", conteggio senza tabella ");
		agn(&l, bd_roi_null);
		ag(&l, ", corretti ");
		agn(&l, bd_corretti);
		manda(&l);
	}
}

static void bd_leggi_ambiente(void)
{
	const char *v = getenv("HML_METAL_BACKDROP");
	if (!v || v[0] < '1' || v[0] > '3')
		return;
	bd_modo = v[0] - '0';
	const char *a = getenv("HML_METAL_BACKDROP_ALTRE");
	for (int k = 0; a && *a && k < 3; k++) {
		unsigned n = 0;
		while (*a && *a != ',' && n < sizeof bd_altre[k] - 1)
			bd_altre[k][n++] = *a++;
		bd_altre[k][n] = 0;
		if (*a == ',')
			a++;
	}
	scrivi("traccia bd: punti di arresto in QuartzCore attivi, modo ", v, "");
}
