/*
 * F41c (incluso da f41c.c): i ripieghi scritti a mano.
 */
typedef unsigned long f41c_ul;
#define F41C_MSG(tipo, ...) ((tipo)objc_msgSend)(__VA_ARGS__)
#define F41C_S(n) sel_registerName(n)
extern id objc_msgSend(id, SEL, ...);

/* -[MTLIGAccelDevice newTextureWithBytesNoCopy:length:descriptor:deallocator:] (MTLDeviceSPI di macOS 27, il driver di
   Tahoe non l'ha; QuartzCore lo chiama: senza, «unrecognized selector» e abort). Solo texture 2D: un buffer sugli stessi
   byte (se puntatore, lunghezza e righe sono allineati come vuole il driver) e una texture dal buffer; altrimenti una
   copia in un buffer nuovo con le righe allineate (il deallocatore allora non si chiama: i byte restano di chi li ha
   dati, non si liberano mai per sbaglio). Ogni altro caso: nil. */
static id f41c_texture_da_byte(id self, SEL cmd, void *byte, f41c_ul lunghezza, id desc, id deallocatore)
{
	f41c_conta(cmd);
	if (!desc || !byte || !lunghezza) return 0;
	f41c_ul tipo = F41C_MSG(f41c_ul (*)(id, SEL), desc, F41C_S("textureType"));
	f41c_ul alto = F41C_MSG(f41c_ul (*)(id, SEL), desc, F41C_S("height"));
	f41c_ul formato = F41C_MSG(f41c_ul (*)(id, SEL), desc, F41C_S("pixelFormat"));
	if (tipo != 2 || !alto || lunghezza % alto) { /* MTLTextureType2D */
		scrivi("F41c: newTextureWithBytesNoCopy: texture non 2D o righe irregolari, nil", "", "");
		return 0;
	}
	id d = F41C_MSG(id (*)(id, SEL), desc, F41C_S("copy"));
	if (!d) return 0;
	f41c_ul memoria = F41C_MSG(f41c_ul (*)(id, SEL), d, F41C_S("storageMode"));
	if (memoria == 2 || memoria == 3) /* privata o senza memoria: un buffer deve essere leggibile dalla CPU */
		F41C_MSG(void (*)(id, SEL, f41c_ul), d, F41C_S("setStorageMode:"), 0);
	f41c_ul opzioni = F41C_MSG(f41c_ul (*)(id, SEL), d, F41C_S("resourceOptions"));
	f41c_ul allineamento = F41C_MSG(f41c_ul (*)(id, SEL, f41c_ul), self, F41C_S("minimumLinearTextureAlignmentForPixelFormat:"), formato);
	if (!allineamento || (allineamento & (allineamento - 1))) allineamento = 256;
	f41c_ul riga = lunghezza / alto;
	id buf = 0;
	if (!((uintptr_t_)byte & 4095) && !(lunghezza & 4095) && !(riga & (allineamento - 1)))
		buf = F41C_MSG(id (*)(id, SEL, void *, f41c_ul, f41c_ul, id), self,
		               F41C_S("newBufferWithBytesNoCopy:length:options:deallocator:"), byte, lunghezza, opzioni, deallocatore);
	if (!buf) {
		f41c_ul nuova = (riga + allineamento - 1) & ~(allineamento - 1);
		buf = F41C_MSG(id (*)(id, SEL, f41c_ul, f41c_ul), self, F41C_S("newBufferWithLength:options:"), nuova * alto, opzioni);
		char *dst = buf ? F41C_MSG(char *(*)(id, SEL), buf, F41C_S("contents")) : 0;
		if (!dst) {
			if (buf) F41C_MSG(void (*)(id, SEL), buf, F41C_S("release"));
			F41C_MSG(void (*)(id, SEL), d, F41C_S("release"));
			scrivi("F41c: newTextureWithBytesNoCopy: buffer non creato, nil", "", "");
			return 0;
		}
		for (f41c_ul i = 0; i < alto; i++)
			memcpy(dst + i * nuova, (const char *)byte + i * riga, riga);
		riga = nuova;
		static int detto;
		if (!detto++) scrivi("F41c: newTextureWithBytesNoCopy: byte non allineati, texture su una copia", "", "");
	}
	id tex = F41C_MSG(id (*)(id, SEL, id, f41c_ul, f41c_ul), buf, F41C_S("newTextureWithDescriptor:offset:bytesPerRow:"), d, 0, riga);
	F41C_MSG(void (*)(id, SEL), buf, F41C_S("release")); /* la texture tiene il suo buffer */
	F41C_MSG(void (*)(id, SEL), d, F41C_S("release"));
	if (!tex) scrivi("F41c: newTextureWithBytesNoCopy: il driver non ha fatto la texture, nil", "", "");
	return tex;
}

/* -[MTLIGRenderPipelineState maxTotalThreadsPerThreadgroup]: il driver non lo ridefinisce e _MTLRenderPipelineState di
   macOS 27 risponde 0. Valore da HMLMetalAdattatoreF41cFili (numero), altrimenti 256. */
static f41c_ul f41c_fili_valore;
__attribute__((unused)) static f41c_ul f41c_fili(id self, SEL cmd)
{
	(void)self;
	f41c_conta(cmd);
	if (!f41c_fili_valore) {
		const char *e = getenv("HMLMetalAdattatoreF41cFili");
		f41c_ul v = 0;
		for (; e && *e >= '0' && *e <= '9'; e++) v = v * 10 + (f41c_ul)(*e - '0');
		f41c_fili_valore = v ? v : 256;
	}
	return f41c_fili_valore;
}

/* -[MTLIGAccelDevice minimumLinearTextureAlignmentForPixelFormat:]: in macOS 27 la risposta viene da _MTLDevice (tabelle
   di Metal), mentre il driver di Tahoe controlla le texture lineari con il suo minLinearTextureAlignmentForPixelFormat:.
   Se Metal dichiara un allineamento più piccolo, i programmi creano texture da buffer che il driver poi rifiuta (Meteo:
   abort in validateTextureDescriptor). Qui: il più grande dei due, e una riga per ogni formato in cui differiscono. */
__attribute__((unused)) static f41c_ul f41c_allineamento(id self, SEL cmd, f41c_ul formato)
{
	static IMP madre;
	static SEL vecchio;
	static unsigned righe;
	f41c_conta(cmd);
	if (!madre) {
		Class c = objc_getClass("MTLIGAccelDevice");
		void *m = c ? class_getInstanceMethod(class_getSuperclass(c), cmd) : 0;
		madre = m ? method_getImplementation(m) : 0;
		vecchio = F41C_S("minLinearTextureAlignmentForPixelFormat:");
	}
	f41c_ul a = madre ? ((f41c_ul (*)(id, SEL, f41c_ul))madre)(self, cmd, formato) : 0;
	f41c_ul b = class_getInstanceMethod(object_getClass(self), vecchio) ?
	            F41C_MSG(f41c_ul (*)(id, SEL, f41c_ul), self, vecchio, formato) : 0;
	if (a != b && righe < 24) {
		char b1[12], b2[12], b3[12];
		righe++;
		scrivi("F41c: allineamento lineare, formato ", numero((int)formato, b1), "");
		scrivi("F41c:   macOS 27 ", numero((int)a, b2), "");
		scrivi("F41c:   driver ", numero((int)b, b3), "");
	}
	return a > b ? a : b;
}

/* Domande di capacità senza argomenti sul dispositivo (supportsExtendedXR10Formats, ...): si chiede alla classe madre e
   si scrive la risposta vera la prima volta; con HMLMetalAdattatoreF41cNo=selettore,selettore (o «tutti») la risposta
   diventa NO per quei selettori, per tenere Core Animation lontano da un ramo che il driver di Tahoe non sa fare. */
static int f41c_no_per(const char *sel)
{
	const char *e = getenv("HMLMetalAdattatoreF41cNo");
#ifdef HML_F41C_NO
	if (!e) e = HML_F41C_NO; /* build.sh con HML_F41C_NO=..., solo per le prove */
#endif
	if (!e || !*e) return 0;
	if (nome_uguale(e, "tutti")) return 1;
	size_t n = strlen(sel);
	for (const char *p = e; *p;) {
		const char *q = p;
		while (*q && *q != ',') q++;
		if ((size_t)(q - p) == n) {
			size_t i = 0;
			while (i < n && p[i] == sel[i]) i++;
			if (i == n) return 1;
		}
		p = *q ? q + 1 : q;
	}
	return 0;
}
static IMP f41c_originale(SEL s);
static uint64_t f41c_domanda(id self, SEL cmd)
{
	enum { MAXD = 16 };
	static SEL visti[MAXD];
	static IMP madri[MAXD];
	static signed char no[MAXD];
	int k = 0;
	for (; k < MAXD && visti[k] && visti[k] != cmd; k++) {}
	if (k == MAXD) return 0;
	if (!visti[k]) {
		Class c = objc_getClass("MTLIGAccelDevice");
		IMP orig = f41c_originale(cmd); /* il metodo del driver stesso, se l'abbiamo sostituito */
		void *m = orig || !c ? 0 : class_getInstanceMethod(class_getSuperclass(c), cmd);
		madri[k] = orig ? orig : m ? method_getImplementation(m) : 0;
		no[k] = (signed char)f41c_no_per(sel_getName(cmd));
		visti[k] = cmd;
	}
	uint64_t v = madri[k] ? ((uint64_t (*)(id, SEL))madri[k])(self, cmd) & 0xff : 0;
	f41c_conta(cmd);
	static unsigned detti;
	if (!(detti & (1u << k))) {
		detti |= 1u << k;
		char b[12];
		scrivi("F41c: domanda ", sel_getName(cmd), "");
		scrivi("F41c:   risposta vera ", numero((int)v, b), no[k] ? ", data NO (HMLMetalAdattatoreF41cNo)" : "");
	}
	return no[k] ? 0 : v;
}
