/*
 * giudice: il controllo dei diritti di AnathemaAMFI (main d7a1104, policy.c anx_vnode_check_signature e
 * anx_platform_keys_attach) fatto sul computer, con il codice vero di Anathema: devid.c e trustcache.c si compilano
 * anche fuori dal kernel (lo fanno i loro tests/run.sh). Lo usa diritti-amfi.py --giudice.
 *
 *     giudice FIRMA LISTA|- [CDHASH_ESADECIMALE...]
 *
 * FIRMA è il superblob della firma (i byte a cui punta LC_CODE_SIGNATURE), LISTA la lista di fiducia ANTC (o «-»), i
 * CDHASH quelli delle code directory della firma. Si suppone il segno di piattaforma acceso (anx_tc_platform non 0 e una
 * lista integra): è il caso del main nuovo, e l'unico in cui il controllo agisce.
 * Scrive una riga «esito<TAB>chiave»: lista, nessuno, ammessi, rifiutato. Esce con 1 se rifiutato.
 *
 * Si compila così (A = cartella di Anathema; da installer-v0.1.3 con -DHML_ENTS_CHECK, come fa controlla.sh):
 *     cc -O1 -I$A/tools/m27/kext/AnathemaAMFI -o giudice giudice.c $A/tools/m27/kext/AnathemaAMFI/devid.c \
 *        $A/tools/m27/kext/AnathemaAMFI/trustcache.c
 */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "devid.h"
#include "trustcache.h"

static uint8_t *leggi(const char *p, size_t *n)
{
	FILE *f = fopen(p, "rb");
	uint8_t *b = 0;
	long l;
	if (!f) return 0;
	if (fseek(f, 0, SEEK_END) == 0 && (l = ftell(f)) >= 0 && fseek(f, 0, SEEK_SET) == 0 && (b = malloc(l ? l : 1)))
		if (fread(b, 1, l, f) != (size_t)l) { free(b); b = 0; }
	*n = b ? (size_t)l : 0;
	fclose(f);
	return b;
}

static int esa(const char *s, uint8_t h[20])
{
	for (int i = 0; i < 20; i++) {
		unsigned v;
		if (sscanf(s + 2 * i, "%2x", &v) != 1) return -1;
		h[i] = (uint8_t)v;
	}
	return strlen(s) == 40 ? 0 : -1;
}

int main(int argc, char **argv)
{
	size_t n, ln = 0;
	uint8_t *sb, *lb = 0, h[20];
	struct anx_tc tc;
	char chiave[64];
	void *w;
	int v;
	if (argc < 3 || !(sb = leggi(argv[1], &n))) {
		fprintf(stderr, "uso: giudice FIRMA LISTA|- [CDHASH...]\n");
		return 2;
	}
	memset(&tc, 0, sizeof tc);
	if (strcmp(argv[2], "-")) {
		if (!(lb = leggi(argv[2], &ln)) || anx_tc_load(&tc, lb, ln) != ANX_TC_OK) {
			fprintf(stderr, "giudice: la lista %s non si carica (%s)\n", argv[2], anx_tc_reason(tc.status));
			return 2;
		}
	}
	/* anx_vnode_check_signature: un CDHash segnato in lista non passa dal controllo dei diritti */
	for (int i = 3; i < argc; i++) {
		uint32_t f = 0;
		if (esa(argv[i], h)) { fprintf(stderr, "giudice: CDHash %s non valido\n", argv[i]); return 2; }
		if (tc.count && anx_tc_platform_mark(&tc, ANX_CPU_TYPE_X86_64, h, &f)) { printf("lista\t\n"); return 0; }
	}
	/* anx_platform_keys_attach */
	if (!anx_devid_has_ents(sb, n)) { printf("nessuno\t\n"); return 0; }
	if (!(w = malloc(anx_devid_work_size()))) return 2;
#ifdef HML_ENTS_CHECK      /* da installer-v0.1.3 (anx_other_code_attach): rifiutati anche gli altri diritti riservati, tranne con
                          * un certificato di sviluppatore che li permette: i nostri pezzi non ne hanno, si suppone di no */
	v = anx_ents_check(sb, n, w, chiave);
#else
	v = anx_ents_platform_check(sb, n, w, chiave);
#endif
	if (v == ANX_DV_OK) { printf("ammessi\t\n"); return 0; }
	printf("rifiutato\t%s\n", v == ANX_DV_ENT_PLATFORM || v == ANX_DV_ENT_PROFILE ? chiave : anx_devid_reason(v));
	return 1;
}
