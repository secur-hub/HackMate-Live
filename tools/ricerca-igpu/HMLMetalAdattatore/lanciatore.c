/*
 * HMLLanciatoreCompilatore — prende il posto dell'eseguibile di MTLCompilerService (il compilatore degli shader di
 * Metal, un servizio XPC) solo nelle prove `metal=si-servizio`; l'originale resta accanto, con il nome
 * «MTLCompilerService.originale». Quando launchd avvia il servizio:
 *   - manda lo stderr sulla console (finisce nel registro seriale della prova): così si vedono i messaggi di dyld e
 *     quelli che il servizio scrive sullo stderr;
 *   - scrive su una riga processo, padre, argomenti e le variabili DYLD_*, HML_*, MTL_* e XPC_SERVICE_NAME che ha
 *     ricevuto (si vede se l'ambiente messo nell'Info.plist del servizio arriva davvero);
 *   - aggiunge DYLD_INSERT_LIBRARIES=/usr/lib/HMLMetalAdattatore.dylib e HML_METAL_TRACCIA=1 e passa all'originale
 *     con execve, nello stesso processo (stesso pid e stesse porte di launchd, quindi il servizio XPC funziona come
 *     prima). argv[0] resta quello del servizio: il programma si chiama ancora MTLCompilerService.
 * Che dyld carichi davvero l'adattatore nell'originale (un programma di piattaforma) dipende dalla politica di dyld
 * del sistema, non da qui. Nessun file Apple: si compila su Linux come l'adattatore.
 */
typedef __SIZE_TYPE__ size_t;
extern long write(int, const void *, size_t);
extern int open(const char *, int, ...);
extern int dup2(int, int);
extern int getpid(void);
extern int getppid(void);
extern int execve(const char *, char *const[], char *const[]);
extern int *__error(void);
extern void _exit(int);

static const char ORIGINALE[] =
	"/System/Library/Frameworks/Metal.framework/Versions/A/XPCServices/MTLCompilerService.xpc/Contents/MacOS/"
	"MTLCompilerService.originale";
static const char INSERISCI[] = "DYLD_INSERT_LIBRARIES=/usr/lib/HMLMetalAdattatore.dylib";
static const char TRACCIA[] = "HML_METAL_TRACCIA=1";

static char riga[2048];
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
	write(fd, riga, n);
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
	if (fd >= 0)
		dup2(fd, 2);
	ag("HMLMetal[MTLCompilerService]: lanciatore: processo "); agn(getpid());
	ag(", padre "); agn(getppid());
	ag("; argv:");
	for (int i = 0; i < argc && i < 8; i++) { ag(" "); ag(argv[i]); }
	ag("; ambiente ricevuto:");
	int quante = 0, trovate = 0;
	for (char **e = envp; *e; e++) {
		quante++;
		if (inizia(*e, "DYLD_") || inizia(*e, "HML_") || inizia(*e, "MTL_") || inizia(*e, "XPC_SERVICE_NAME=")) {
			ag(" "); ag(*e);
			trovate++;
		}
	}
	if (!trovate) ag(" nessuna variabile DYLD_/HML_/MTL_/XPC_SERVICE_NAME");
	ag(" ("); agn(quante); ag(" variabili)");
	if (fd >= 0) manda(fd);

	/* ambiente nuovo: quello ricevuto, senza DYLD_INSERT_LIBRARIES e HML_METAL_TRACCIA, più i nostri */
	static char *nuovo[512];
	int k = 0;
	for (char **e = envp; *e && k < 508; e++)
		if (!inizia(*e, "DYLD_INSERT_LIBRARIES=") && !inizia(*e, "HML_METAL_TRACCIA="))
			nuovo[k++] = *e;
	nuovo[k++] = (char *)INSERISCI;
	nuovo[k++] = (char *)TRACCIA;
	nuovo[k] = 0;
	execve(ORIGINALE, argv, nuovo);
	ag("HMLMetal[MTLCompilerService]: lanciatore: execve dell'originale NON riuscito, errore "); agn(*__error());
	if (fd >= 0) manda(fd);
	_exit(127);
	return 127;
}
