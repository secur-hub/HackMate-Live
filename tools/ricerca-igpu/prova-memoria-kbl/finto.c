/* Una tabella delle piattaforme finta, riempita al caricamento come fa il driver vero. Scritta da noi. */
typedef unsigned int u32;
typedef unsigned char u8;
struct porta { u32 numero, tipo, bandiere; };
struct voce {
	u32 id, vuoto;
	const char *nome;
	u8 portatile, pipe, uscite, immagini;
	u32 stolen, fbmem, vram, luce, luce_max;
	struct porta porte[4];
};
#ifndef STOLEN
#define STOLEN 0x02200000u
#endif
#ifndef FBMEM
#define FBMEM 0u
#endif
struct voce tabella[3];
static u32 quale(int i) { return i * 0x105u + 0x400u; }

__attribute__((constructor)) void riempi(void)
{
	tabella[0] = (struct voce){ 0x591B0000u, 0, "Halo", 1, 3, 3, 3, 0x02600000u, 0x01500000u, 0x60000000u, 1388, 1388,
		{ { 0, 2, 0x98 }, { 2, 0x800, 0x187 } } };
	tabella[1] = (struct voce){ 0x59160000u, 0, "ULT", 1, 3, 3, 3, STOLEN, FBMEM, 0x60000000u, 1389, 1390,
		{ { 0, 2, 0x98 }, { 1, 0x400, 0x187 } } };
	tabella[2] = (struct voce){ 0x59120000u, 0, "DT", 0, 3, 3, 3, 0x02600000u, 0, 0x60000000u, 1388, 1388,
		{ { 1, 0x400, 0x187 } } };
}

u32 predefinita(int i) { return i ? 0x59160000u : quale(i); }
