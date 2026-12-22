/*
 * HMLMetalAdattatore — rimette in macOS 27 i 12 metodi Objective-C che il driver Metal Intel di Tahoe usa e che
 * il Metal di macOS 27 ha tolto:
 *   _MTLRenderPipelineState  set{Vertex,Fragment,Tile,Object,Mesh}GlobalConstants{Base,Size}:
 *   _MTLComputePipelineState setGlobalConstants{Base,Size}:
 * Si carica nel processo (per esempio con DYLD_INSERT_LIBRARIES nella lista di WindowServer) e, appena le classi
 * esistono, aggiunge i metodi che mancano. Ogni metodo scrive il valore nella variabile d'istanza con lo stesso
 * nome (_vertexGlobalConstantsBase, ...) se la classe ce l'ha; altrimenti lo conserva in una tabellina nostra e
 * lo dice una volta sullo stderr. Non tocca i metodi che esistono già.
 * Nessun file Apple: solo l'interfaccia pubblica del runtime Objective-C.
 */
/* Niente intestazioni di sistema: si compila su Linux per macOS. */
typedef __UINT64_TYPE__ uint64_t;
typedef __INTPTR_TYPE__ intptr_t;
typedef __PTRDIFF_TYPE__ ptrdiff_t;
typedef __SIZE_TYPE__ size_t;
extern size_t strlen(const char *);
extern void *memcpy(void *, const void *, size_t);
extern long write(int, const void *, size_t);

static void scrivi(const char *a, const char *b, const char *c)
{
	write(2, "HMLMetalAdattatore: ", 20);
	write(2, a, strlen(a));
	if (b) write(2, b, strlen(b));
	if (c) write(2, c, strlen(c));
	write(2, "\n", 1);
}

static const char *numero(int v, char *buf)
{
	char *p = buf + 11;
	*p = 0;
	do { *--p = (char)('0' + v % 10); v /= 10; } while (v && p > buf);
	return p;
}

typedef struct objc_class *Class;
typedef struct objc_object *id;
typedef struct objc_selector *SEL;
typedef struct objc_ivar *Ivar;
typedef void (*IMP)(void);

extern Class objc_getClass(const char *);
extern Class object_getClass(id);
extern SEL sel_registerName(const char *);
extern const char *sel_getName(SEL);
extern void *class_getInstanceMethod(Class, SEL);
extern int class_addMethod(Class, SEL, IMP, const char *);
extern Ivar class_getInstanceVariable(Class, const char *);
extern ptrdiff_t ivar_getOffset(Ivar);
extern void _dyld_register_func_for_add_image(void (*)(const void *, intptr_t));

static const char *const RENDER[] = {
	"setVertexGlobalConstantsBase:", "setVertexGlobalConstantsSize:",
	"setFragmentGlobalConstantsBase:", "setFragmentGlobalConstantsSize:",
	"setTileGlobalConstantsBase:", "setTileGlobalConstantsSize:",
	"setObjectGlobalConstantsBase:", "setObjectGlobalConstantsSize:",
	"setMeshGlobalConstantsBase:", "setMeshGlobalConstantsSize:",
};
static const char *const COMPUTE[] = {"setGlobalConstantsBase:", "setGlobalConstantsSize:"};

/* Valori senza variabile d'istanza: pochi oggetti per volta, basta una tabellina circolare. */
#define POSTI 256
static struct { id obj; SEL sel; uint64_t val; } tabella[POSTI];
static unsigned prossimo, detto;

static void ivar_da_selettore(SEL sel, char *out, size_t n)
{
	/* "setVertexGlobalConstantsBase:" -> "_vertexGlobalConstantsBase" */
	const char *s = sel_getName(sel) + 3;
	size_t l = strlen(s);
	if (l < 2 || l + 2 > n) { out[0] = 0; return; }
	out[0] = '_';
	out[1] = (char)(s[0] >= 'A' && s[0] <= 'Z' ? s[0] + 32 : s[0]);
	memcpy(out + 2, s + 1, l - 2);
	out[l] = 0;
}

static void imposta(id self, SEL sel, uint64_t val)
{
	char nome[64];
	ivar_da_selettore(sel, nome, sizeof nome);
	Ivar iv = nome[0] ? class_getInstanceVariable(object_getClass(self), nome) : 0;
	if (iv) {
		*(uint64_t *)((char *)self + ivar_getOffset(iv)) = val;
		return;
	}
	unsigned i = prossimo++ % POSTI;
	tabella[i].obj = self, tabella[i].sel = sel, tabella[i].val = val;
	if (!detto) {
		detto = 1;
		scrivi(sel_getName(sel), " senza variabile d'istanza: valore tenuto a parte; cercata ", nome);
	}
}

static int aggiungi(const char *classe, const char *const *nomi, int n)
{
	Class c = objc_getClass(classe);
	if (!c)
		return -1;
	int fatti = 0;
	for (int i = 0; i < n; i++) {
		SEL s = sel_registerName(nomi[i]);
		if (!class_getInstanceMethod(c, s) && class_addMethod(c, s, (IMP)imposta, "v24@0:8Q16"))
			fatti++;
	}
	return fatti;
}

static int pronto;

static void prova(const void *mh, intptr_t slide)
{
	(void)mh, (void)slide;
	if (pronto)
		return;
	int r = aggiungi("_MTLRenderPipelineState", RENDER, 10);
	int c = aggiungi("_MTLComputePipelineState", COMPUTE, 2);
	if (r < 0 || c < 0)
		return; /* Metal non è ancora caricato: si riprova alla prossima libreria */
	pronto = 1;
	char b1[12], b2[12];
	scrivi("metodi aggiunti: _MTLRenderPipelineState ", numero(r, b1), "");
	scrivi("metodi aggiunti: _MTLComputePipelineState ", numero(c, b2), "");
}

__attribute__((constructor)) static void avvio(void)
{
	/* Chiamata subito per ogni libreria già caricata, poi per ogni nuova. */
	_dyld_register_func_for_add_image(prova);
}
