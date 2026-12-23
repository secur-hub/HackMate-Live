/*
 * HMLLanciatoreVideo — prende il posto dell'eseguibile di un servizio XPC dei video (VTDecoderXPCService,
 * VTEncoderXPCService) solo nelle prove con servizi=si; l'originale resta accanto con il nome «<eseguibile>.originale».
 * Come il lanciatore di MTLCompilerService (HMLMetalAdattatore/lanciatore.c): manda lo stderr sulla console, scrive una
 * riga con processo e padre, aggiunge DYLD_INSERT_LIBRARIES=/usr/local/hml-video/HMLVideoSonda.dylib, HML_SONDA=1 e
 * HML_SONDA_RIGHE=1500 (e HML_SONDA_FINTO dal file /usr/local/hml-video/finto.txt, se c'è) e passa all'originale con execve nello stesso processo (stesse porte di launchd: il servizio
 * XPC funziona come prima). L'originale si trova dal percorso del lanciatore stesso, quindi lo stesso eseguibile vale
 * per tutti i servizi. Perché dyld carichi la sonda in un programma di piattaforma serve l'argomento di avvio
 * anx_dyld_flags=255 (solo per le prove). Nessun file Apple: si compila su Linux.
 */
typedef __SIZE_TYPE__ size_t;
typedef __UINT32_TYPE__ uint32_t;
extern long write(int, const void *, size_t);
extern int open(const char *, int, ...);
extern int dup2(int, int);
extern int getpid(void);
extern int getppid(void);
extern int execve(const char *, char *const[], char *const[]);
extern int *__error(void);
extern void _exit(int);
extern int _NSGetExecutablePath(char *, uint32_t *);
extern long read(int, void *, size_t);
extern int close(int);

static char riga[1400];
static size_t n;
static void ag(const char *t)
{
	for (; t && *t && n < sizeof riga - 2; t++) riga[n++] = *t;
}
static void agn(long v)
{
	char b[24], *p = b + 23;
	*p = 0;
	if (v < 0) { ag("-"); v = -v; }
	do { *--p = (char)('0' + v % 10); v /= 10; } while (v);
	ag(p);
}
static void manda(int fd)
{
	riga[n++] = '\n';
	if (fd >= 0) write(fd, riga, n);
	n = 0;
}
static int inizia(const char *s, const char *pre)
{
	while (*pre && *s == *pre) s++, pre++;
	return !*pre;
}

int main(int argc, char **argv, char **envp)
{
	int fd = open("/dev/console", 1 | 0x20000 | 4); /* O_WRONLY | O_NOCTTY | O_NONBLOCK */
	if (fd >= 0) dup2(fd, 2);
	static char io[1024], orig[1100];
	uint32_t m = sizeof io;
	if (_NSGetExecutablePath(io, &m)) io[0] = 0;
	size_t k = 0;
	for (const char *s = io; *s && k < sizeof orig - 12; s++) orig[k++] = *s;
	for (const char *s = ".originale"; *s; s++) orig[k++] = *s;
	orig[k] = 0;
	ag("HMLSONDA lanciatore: processo "); agn(getpid());
	ag(", padre "); agn(getppid());
	ag(", eseguibile "); ag(io);
	ag(", argc "); agn(argc);
	manda(fd);

	static char *nuovo[512];
	int j = 0;
	for (char **e = envp; *e && j < 500; e++)
		if (!inizia(*e, "DYLD_INSERT_LIBRARIES=") && !inizia(*e, "HML_SONDA")) nuovo[j++] = *e;
	nuovo[j++] = "DYLD_INSERT_LIBRARIES=/usr/local/hml-video/HMLVideoSonda.dylib";
	nuovo[j++] = "HML_SONDA=1";
	nuovo[j++] = "HML_SONDA_RIGHE=1500";
	/* identità finta per AppleGVA (solo prove): /usr/local/hml-video/finto.txt = MODELLO:BOARD-ID */
	static char finto[160] = "HML_SONDA_FINTO=";
	int ff = open("/usr/local/hml-video/finto.txt", 0);
	if (ff >= 0) {
		long r = read(ff, finto + 16, sizeof finto - 17);
		close(ff);
		if (r > 0) {
			finto[16 + r] = 0;
			for (long i = 16; finto[i]; i++)
				if (finto[i] == '\n') finto[i] = 0;
			nuovo[j++] = finto;
		}
	}
	nuovo[j] = 0;
	execve(orig, argv, nuovo);
	ag("HMLSONDA lanciatore: execve di "); ag(orig); ag(" NON riuscito, errno "); agn(*__error());
	manda(fd);
	_exit(1);
	return 1;
}
