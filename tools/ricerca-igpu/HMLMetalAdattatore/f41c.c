/*
 * F41c (incluso da adattatore.c): ripieghi per i metodi di Metal che macOS 27 chiama sugli oggetti del driver Metal
 * Intel di Tahoe e che né il driver né le classi madri di macOS 27 hanno (elenco da tools/ricerca-igpu/metal-mancanti.py,
 * prova prova-metal-analisi sul ramo prova/f41c). Spenti di base: si accendono con la variabile d'ambiente
 * HMLMetalAdattatoreF41c=1 nell'ambiente di WindowServer, oppure costruendo con HML_F41C=1 (build.sh), solo per le prove.
 * Con HMLMetalAdattatoreF41c=0 restano spenti anche nella costruzione di prova.
 *
 * Per ogni voce: se la classe (o una sua madre) non risponde già al selettore, si aggiunge un metodo che
 *   ZERO     restituisce 0 / NO / nil (anche le strutture di 16 byte, in rax:rdx), senza toccare nulla;
 *   ERRORE   restituisce nil e, se il puntatore all'errore (ultimo argomento) non è nullo, ci mette un NSError
 *            (dominio «HMLMetalAdattatore», codice 1: «non supportato»);
 *   INOLTRA  chiama sullo stesso oggetto un altro selettore (equivalente più vecchio) con gli stessi argomenti interi;
 *   UNO      restituisce 1 (YES);
 *   PROPRIO  un'implementazione scritta qui (f41c-propri.c: texture da byte, maxTotalThreadsPerThreadgroup, ...).
 * Ogni ripiego scrive una riga la prima volta che viene chiamato (e il totale ogni 2^k chiamate), così nel registro si vede
 * quale metodo mancante macOS 27 usa davvero.
 */
enum { F41C_ZERO, F41C_ERRORE, F41C_INOLTRA, F41C_UNO, F41C_PROPRIO };
struct f41c_voce {
	const char *classe, *sel, *tipi;
	int modo;
	const char *destinazione; /* per INOLTRA */
	int argomenti;            /* argomenti dopo _cmd (per ERRORE: l'errore è l'ultimo) */
	IMP proprio;              /* per PROPRIO */
	int anche_se_c_e;         /* PROPRIO: 1 si mette anche sopra un metodo ereditato (non sopra uno della classe stessa);
	                             2 anche sopra quello della classe stessa (sostituito; l'originale resta per f41c_originale) */
};
static void f41c_conta(SEL s);
#include "f41c-propri.c"
#include "f41c-voci.h"
#define F41C_N (int)(sizeof F41C_VOCI / sizeof *F41C_VOCI)

typedef struct { uint64_t a, b; } f41c_due;
static SEL f41c_sel[F41C_N], f41c_dest[F41C_N];
static IMP f41c_orig[F41C_N];
static IMP f41c_originale(SEL s)
{
	for (int i = 0; i < F41C_N; i++)
		if (f41c_sel[i] == s && f41c_orig[i])
			return f41c_orig[i];
	return 0;
}
static unsigned f41c_chiamate[F41C_N];
static int f41c_acceso = -1, f41c_fatte[F41C_N];

static int f41c_indice(SEL s)
{
	for (int i = 0; i < F41C_N; i++)
		if (f41c_sel[i] == s)
			return i;
	return -1;
}
static void f41c_conta(SEL s)
{
	int i = f41c_indice(s);
	if (i < 0) return;
	unsigned n = __atomic_add_fetch(&f41c_chiamate[i], 1, __ATOMIC_RELAXED);
	if ((n & (n - 1)) == 0) {
		char b[12];
		scrivi("F41c: ripiego chiamato ", F41C_VOCI[i].sel, "");
		scrivi("F41c:   volte ", numero((int)n, b), F41C_VOCI[i].modo == F41C_ZERO ? " (risposta 0)" :
		       F41C_VOCI[i].modo == F41C_ERRORE ? " (nil con errore)" : F41C_VOCI[i].modo == F41C_UNO ? " (risposta 1)" : " (inoltrato)");
	}
}
static f41c_due f41c_zero(id self, SEL cmd)
{
	(void)self;
	f41c_conta(cmd);
	f41c_due r = {0, 0};
	return r;
}
static uint64_t f41c_uno(id self, SEL cmd)
{
	(void)self;
	f41c_conta(cmd);
	return 1;
}
extern id objc_msgSend(id, SEL, ...);
static id f41c_nserrore(void)
{
	id s = ((id (*)(id, SEL, const char *))objc_msgSend)((id)objc_getClass("NSString"), sel_registerName("stringWithUTF8String:"),
	                                                    "HMLMetalAdattatore");
	return ((id (*)(id, SEL, id, long, id))objc_msgSend)((id)objc_getClass("NSError"),
	                                                    sel_registerName("errorWithDomain:code:userInfo:"), s, 1, (id)0);
}
static void f41c_metti_errore(SEL cmd, uint64_t *v, int n)
{
	int i = f41c_indice(cmd);
	f41c_conta(cmd);
	if (i < 0) return;
	int k = F41C_VOCI[i].argomenti;
	if (k < 1 || k > n) return;
	id *err = (id *)v[k - 1];
	if (err) *err = f41c_nserrore();
}
static id f41c_errore(id self, SEL cmd, uint64_t a, uint64_t b, uint64_t c, uint64_t d)
{
	(void)self;
	uint64_t v[4] = {a, b, c, d};
	f41c_metti_errore(cmd, v, 4);
	return 0;
}
static f41c_due f41c_inoltra(id self, SEL cmd, uint64_t a, uint64_t b, uint64_t c, uint64_t d)
{
	int i = f41c_indice(cmd);
	f41c_conta(cmd);
	if (i < 0 || !f41c_dest[i]) {
		f41c_due r = {0, 0};
		return r;
	}
	return ((f41c_due (*)(id, SEL, uint64_t, uint64_t, uint64_t, uint64_t))objc_msgSend)(self, f41c_dest[i], a, b, c, d);
}

extern Class class_getSuperclass(Class);
extern void **class_copyMethodList(Class, unsigned int *);
extern SEL method_getName(void *);
extern void free(void *);
/* la classe stessa (non una madre) ha il metodo? */
static int metodo_proprio(Class c, SEL s)
{
	unsigned n = 0;
	void **ml = class_copyMethodList(c, &n);
	int si = 0;
	for (unsigned i = 0; ml && i < n; i++)
		if (method_getName(ml[i]) == s) si = 1;
	if (ml) free(ml);
	return si;
}
static int f41c_accendi(void)
{
	if (f41c_acceso >= 0) return f41c_acceso;
	const char *e = getenv("HMLMetalAdattatoreF41c");
#ifdef HML_F41C
	f41c_acceso = !(e && e[0] == '0');
#else
	f41c_acceso = e && e[0] == '1';
#endif
	if (f41c_acceso) {
		char b[12];
		scrivi("F41c: ripieghi accesi, voci ", numero(F41C_N, b), "");
	}
	return f41c_acceso;
}

/* chiamata a ogni libreria caricata: aggiunge le voci delle classi che esistono, una volta sola */
static void f41c_aggiungi(void)
{
	if (!f41c_accendi()) return;
	for (int i = 0; i < F41C_N; i++) {
		if (f41c_fatte[i]) continue;
		const struct f41c_voce *v = &F41C_VOCI[i];
		Class c = objc_getClass(v->classe);
		if (!c) continue;
		f41c_fatte[i] = 1;
		SEL s = sel_registerName(v->sel);
		f41c_sel[i] = s;
		if (v->destinazione) f41c_dest[i] = sel_registerName(v->destinazione);
		if (v->modo == F41C_PROPRIO && v->anche_se_c_e == 2 && metodo_proprio(c, s)) {
			void *m = class_getInstanceMethod(c, s);
			f41c_orig[i] = method_getImplementation(m);
			method_setImplementation(m, v->proprio);
			scrivi("F41c: sostituito -[", v->classe, v->sel);
			continue;
		}
		if (class_getInstanceMethod(c, s) && !(v->anche_se_c_e && !metodo_proprio(c, s))) {
			scrivi("F41c: c'è già -[", v->classe, v->sel);
			continue;
		}
		if (v->modo == F41C_INOLTRA && !class_getInstanceMethod(c, f41c_dest[i])) {
			scrivi("F41c: manca anche la destinazione, risposta 0 per ", v->sel, "");
		}
		IMP imp = v->modo == F41C_ZERO ? (IMP)f41c_zero : v->modo == F41C_UNO ? (IMP)f41c_uno :
		          v->modo == F41C_ERRORE ? (IMP)f41c_errore : v->modo == F41C_PROPRIO ? v->proprio : (IMP)f41c_inoltra;
		if (class_addMethod(c, s, imp, v->tipi))
			scrivi("F41c: aggiunto -[", v->classe, v->sel);
	}
}
