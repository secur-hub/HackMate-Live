// Driver del kernel finto, scritto da noi, per provare kernel-campo.py: una struttura di 92 byte con il campo +0x14
// riempito in tre modi diversi (copia intera, campo per campo, passando dalla pila), e la sua origine nota.
typedef unsigned int u32; typedef unsigned long u64;
extern "C" void *memcpy(void *, const void *, u64);
extern "C" u32 popcount32(u32);
struct Caps { u32 v[23]; };
class Scheda {
public:
	virtual u32 leggi(u32 registro);
	void prepara(); void accendi(u32 n); int dammi(Caps *out, u64 *quanti); int perCampi(Caps *out); int dallaPila(Caps *out); void info(); void unita(); void somma(u32 quanti); void maschera(); void conta(u64 quanti);
	char spazio[0x1000]; u32 banchi; u32 altro; char spazio2[0x200]; Caps caps;
};
u32 Scheda::leggi(u32 r) { return ((volatile u32 *)spazio)[r / 4]; }
// l'origine: banchi viene dal registro 0x9120
__attribute__((noinline)) void Scheda::accendi(u32 n) { banchi = popcount32(leggi(0x9120)) * n; altro = 7; }
__attribute__((noinline)) void Scheda::prepara() {
	caps.v[0] = 1; caps.v[2] = 0x3ea58086; caps.v[4] = 2; caps.v[5] = banchi; caps.v[6] = altro;
	for (int i = 7; i < 11; i++) caps.v[i] = 336 + i * i;
	caps.v[14] = 6; caps.v[15] = 2; }
__attribute__((noinline)) int Scheda::dammi(Caps *out, u64 *q) { if (*q != 92) return 1; memcpy(out, &caps, 92); return 0; }
__attribute__((noinline)) int Scheda::perCampi(Caps *o) {
	for (int i = 0; i < 23; i++) ((volatile u32 *)o->v)[i] = 0;
	volatile u32 *v = o->v; v[0] = 1; v[1] = altro; v[2] = 3; v[3] = 4; v[4] = 5; v[5] = banchi; v[6] = 6; v[7] = 7; v[8] = 8; v[9] = 9;
	v[10] = 1; v[11] = 1; v[12] = 1; v[13] = 1; v[14] = 1; v[15] = 1; return 0; }
extern "C" void usa(void *);
__attribute__((noinline)) int Scheda::dallaPila(Caps *o) {
	volatile Caps c; for (int i = 0; i < 23; i++) c.v[i] = 0;
	c.v[0] = 1; c.v[1] = 9; c.v[2] = 3; c.v[3] = 4; c.v[4] = 5; c.v[5] = banchi; c.v[6] = 6;
	memcpy(o, (const void *)&c, 92); return 0; }
// come nel driver vero: un registro letto direttamente, contato con un ciclo, e una tabella
extern const unsigned char bit[16]; extern const unsigned char bit[16] = {0,1,1,2,1,2,2,3,1,2,2,3,2,3,3,4};
__attribute__((noinline)) void Scheda::info() {
	volatile u32 *r = *(volatile u32 **)(spazio + 0x100); u32 f = r[0x9120 / 4]; usa(this);
	banchi = bit[(f >> 25) & 7] * bit[(f >> 20) & 15]; }
// tante strade diverse per lo stesso valore, poi una moltiplicazione
__attribute__((noinline)) void Scheda::unita() {
	u32 n; volatile u32 *r = *(volatile u32 **)(spazio + 0x100);
	switch (caps.v[4]) { case 0: n = leggi(1); break; case 1: n = popcount32(2); break; case 2: n = r[0x2000]; break;
	case 3: n = r[0x3000]; break; case 4: n = altro; break; default: n = 0; }
	usa(this); if (altro != 9) n = n * 8 + 1;
	usa(this); banchi = n; }
// come getGPUInfo: i registri finiscono in un vettore nella pila, poi un ciclo li somma
__attribute__((noinline)) void Scheda::somma(u32 quanti) {
	volatile u32 *r = *(volatile u32 **)(spazio + 0x100); volatile u32 v[3];
	v[0] = r[0xa260 / 4]; v[1] = (r[0xa264 / 4] >> 9) & 0x3f; v[2] = r[0xa268 / 4]; usa(this);
	u32 n = 0; for (u32 i = 0; i < quanti; i++) n += v[i] & 0xff;
	banchi = n; }
// la stessa maschera per tre registri: sta in un registro del processore, non nell'istruzione
__attribute__((noinline)) void Scheda::maschera() {
	volatile u32 *r = *(volatile u32 **)(spazio + 0x100); volatile u32 v[3]; u32 m;
	__asm__ volatile("movl $0x1f, %k0; movl 0xa260(%1), %%ecx; andl %k0, %%ecx; movl %%ecx, %2" : "=&r"(m) : "r"(r), "m"(v[0]) : "ecx");
	usa(this); banchi = v[0]; }
// conta i bit a 1 di un vettore nella pila, letto con un indice
__attribute__((noinline)) void Scheda::conta(u64 quanti) {
	volatile u32 v[3]; v[0] = altro; v[1] = altro; v[2] = altro; usa(this); u32 n = 0, x;
	for (u64 i = 0; i < quanti; i++) { __asm__ volatile("popcntl (%1,%2,4), %0" : "=r"(x) : "r"(v), "r"(i)); n += x; }
	banchi = n; }
struct Voce { void *chi; int (Scheda::*f)(Caps *, u64 *); u64 tipo, entra, esce; };
extern const Voce tabella[2]; extern const Voce tabella[2] = {{0, 0, 0, 0, 0}, {0, &Scheda::dammi, 4, 0, 92}};
