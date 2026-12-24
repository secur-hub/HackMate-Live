/*
 * HMLGraficaIntel, argomento di avvio hml_piano (spento se manca o vale 0): i piani dello schermo, per capire perché
 * senza Metal un secondo schermo (o il pannello dopo un collegamento a caldo) resta nero con la pipe accesa (A27).
 *
 *   hml_piano=1  ogni mezzo secondo legge pipe, transcoder e piano 1 delle pipe A, B e C e scrive nel registro del
 *                kernel una riga «HMLGraficaIntel: piani ...» quando cambia qualcosa. Solo letture: si può usare anche
 *                sul PC vero (le pipe B e C stanno nel «power well 2»: da spento i registri si leggono a zero).
 *   hml_piano=2  come 1, e in più riaccende il piano 1 di una pipe accesa che era già stato acceso (dal firmware o dal
 *                driver) e che il driver di Apple, dopo un cambio di modo (per esempio un monitor collegato a caldo), ha
 *                lasciato preparato (formato, dimensioni, passo, posto nel buffer dei dati) ma spento da almeno 1,5 s:
 *                bit 31 di PLANE_CTL e PLANE_SURF riscritto uguale (arma i registri doppi). Serve al pannello senza Metal.
 *   hml_piano=3  come 2, ma accende anche un piano mai acceso prima (il monitor esterno senza Metal); se il livello 0
 *                dei watermark è spento lo accende con un quarto del posto nel buffer.
 * 2 e 3 sono prove, non correzioni: il piano lo spegne il driver di Apple e lo si riaccende alle sue spalle. Al massimo
 * 20 volte per pipe.
 *
 * Registri (PRM Skylake/Kaby Lake, volume 2c; gli stessi nomi di i915): PIPECONF e TRANS_DDI_FUNC_CTL dei transcoder
 * A, B, C ed EDP, PIPESRC, PLANE_CTL/STRIDE/SIZE/SURF/SURFLIVE del piano 1, PLANE_WM_1 livello 0, PLANE_BUF_CFG.
 * In un file a parte dal resto del driver: si chiama solo da start() con l'argomento acceso.
 */
#include <IOKit/IOService.h>
#include <IOKit/IOLib.h>
#include <IOKit/IOWorkLoop.h>
#include <IOKit/IOTimerEventSource.h>
#include <IOKit/pci/IOPCIDevice.h>
#include <pexpert/pexpert.h>

void hml_piani_avvia(IOService *owner, IOPCIDevice *pci);

namespace {

constexpr uint32_t ON = 1u << 31;
constexpr int PASSO_MS = 500, STABILE = 3, MAX_RIGHE = 400, MAX_ACCESI = 20;

uint32_t pipeconf(int t) { return t == 3 ? 0x7F008 : 0x70008 + 0x1000 * t; }      // t = 3: transcoder EDP
uint32_t trans_ddi(int t) { return t == 3 ? 0x6F400 : 0x60400 + 0x1000 * t; }
uint32_t pipesrc(int p) { return 0x6001C + 0x1000 * p; }
uint32_t plane(int p, uint32_t r) { return 0x70000 + 0x1000 * p + r; }
constexpr uint32_t CTL = 0x180, STRIDE = 0x188, SIZE = 0x190, SURF = 0x19C, LIVE = 0x1AC, WM0 = 0x240, BUF = 0x27C;

struct Pipe {
    uint32_t conf, ddi, src, ctl, stride, size, surf, live, wm0, buf;
    bool on;
    char via;                        // transcoder che la usa: A, B, C, E (EDP) o '-'
};

struct Stato {
    volatile uint32_t *mmio;
    IOMemoryMap *map;
    IOWorkLoop *wl;
    IOTimerEventSource *timer;
    uint32_t modo, giri, righe;
    Pipe ultimo[3];
    bool primo;
    uint32_t pronto[3], accesi[3];
    bool visto[3];                   // piano visto acceso almeno una volta (dal firmware o dal driver)
} g;

uint32_t rd(uint32_t off) { return g.mmio[off / 4]; }
void wr(uint32_t off, uint32_t v) { g.mmio[off / 4] = v; (void)g.mmio[off / 4]; }

void leggi(Pipe *pp)
{
    for (int p = 0; p < 3; p++) {
        Pipe &x = pp[p];
        x.on = false;
        x.via = '-';
        x.conf = x.ddi = 0;
        for (int t = 0; t < 4; t++) {
            uint32_t f = rd(trans_ddi(t)), c = rd(pipeconf(t));
            // EDP: ingresso dai bit 14:12 (0 e 4 = pipe A, 5 = B, 6 = C); A, B, C: transcoder e pipe hanno lo stesso numero
            int da = t < 3 ? t : (((f >> 12) & 7) == 5 ? 1 : ((f >> 12) & 7) == 6 ? 2 : 0);
            if (da == p && (f & ON) && (c & ON)) {
                x.on = true;
                x.via = t < 3 ? (char)('A' + t) : 'E';
                x.conf = c;
                x.ddi = f;
                break;
            }
        }
        x.src = rd(pipesrc(p));
        x.ctl = rd(plane(p, CTL));
        x.stride = rd(plane(p, STRIDE));
        x.size = rd(plane(p, SIZE));
        x.surf = rd(plane(p, SURF));
        x.live = rd(plane(p, LIVE));
        x.wm0 = rd(plane(p, WM0));
        x.buf = rd(plane(p, BUF));
    }
}

// cambia qualcosa che conta? L'indirizzo dell'immagine solo se passa da zero a non zero (con Metal cambia sempre)
bool diverso(const Pipe &a, const Pipe &b)
{
    return a.on != b.on || a.via != b.via || a.ddi != b.ddi || a.src != b.src || a.ctl != b.ctl ||
           a.stride != b.stride || a.size != b.size || a.wm0 != b.wm0 || a.buf != b.buf || (!a.surf) != (!b.surf);
}

void scrivi(const Pipe *pp, const char *perche)
{
    if (g.righe >= MAX_RIGHE) {
        return;
    }
    g.righe++;
    char riga[600];
    int o = snprintf(riga, sizeof(riga), "HMLGraficaIntel: piani %u.%u s%s:", g.giri * PASSO_MS / 1000,
                     (g.giri * PASSO_MS % 1000) / 100, perche);
    for (int p = 0; p < 3 && o < (int)sizeof(riga); p++) {
        const Pipe &x = pp[p];
        o += snprintf(riga + o, sizeof(riga) - o,
                      " %c[pipe%c%c src=%08x piano%s ctl=%08x surf=%08x live=%08x size=%08x stride=%x wm0=%08x buf=%08x]",
                      'A' + p, x.on ? '+' : '-', x.via, x.src, (x.ctl & ON) ? "+" : "-", x.ctl, x.surf, x.live, x.size,
                      x.stride, x.wm0, x.buf);
    }
    IOLog("%s\n", riga);
}

// hml_piano=2: il piano è pronto (preparato dal driver ma spento, sulla pipe accesa)?
bool pronto(int p, const Pipe &x)
{
    uint32_t inizio = x.buf & 0x3ff, fine = (x.buf >> 16) & 0x3ff;
    return x.on && !(x.ctl & ON) && x.ctl && x.size && (x.stride & 0x3ff) && fine > inizio &&
           (g.modo >= 3 || g.visto[p]);
}

void accendi(int p, const Pipe &x)
{
    uint32_t inizio = x.buf & 0x3ff, fine = (x.buf >> 16) & 0x3ff, blocchi = fine - inizio;
    uint32_t wm0 = x.wm0;
    if (!(wm0 & ON) && g.modo >= 3) {
        // livello 0 spento: un quarto del posto nel buffer (almeno 8 blocchi), 0 righe
        uint32_t b = blocchi / 4 < 8 ? 8 : blocchi / 4;
        wm0 = ON | (b > blocchi ? blocchi : b);
        wr(plane(p, WM0), wm0);
    }
    wr(plane(p, CTL), x.ctl | ON);
    wr(plane(p, SURF), x.surf);
    g.accesi[p]++;
    IOLog("HMLGraficaIntel: piani %u.%u s: accendo io il piano 1 della pipe %c (volta %u): ctl %08x -> %08x, "
          "surf %08x, wm0 %08x -> %08x, buf %08x\n", g.giri * PASSO_MS / 1000, (g.giri * PASSO_MS % 1000) / 100,
          'A' + p, g.accesi[p], x.ctl, x.ctl | ON, x.surf, x.wm0, wm0, x.buf);
}

void giro(OSObject *, IOTimerEventSource *t)
{
    Pipe ora[3];
    leggi(ora);
    bool cambio = g.primo;
    for (int p = 0; p < 3; p++) {
        cambio = cambio || diverso(ora[p], g.ultimo[p]);
    }
    if (cambio) {
        scrivi(ora, g.primo ? " (all'inizio)" : "");
    }
    for (int p = 0; p < 3; p++) {
        g.visto[p] = g.visto[p] || (ora[p].on && (ora[p].ctl & ON));
    }
    if (g.modo >= 2) {
        bool fatto = false;
        for (int p = 0; p < 3; p++) {
            bool uguale = !g.primo && ora[p].ctl == g.ultimo[p].ctl && ora[p].surf == g.ultimo[p].surf &&
                          ora[p].size == g.ultimo[p].size;
            bool ok = pronto(p, ora[p]);
            g.pronto[p] = ok && uguale ? g.pronto[p] + 1 : ok ? 1 : 0;
            if (g.pronto[p] >= STABILE && g.accesi[p] < MAX_ACCESI) {
                accendi(p, ora[p]);
                g.pronto[p] = 0;
                fatto = true;
            }
        }
        if (fatto) {
            leggi(ora);
            scrivi(ora, " (dopo)");
        }
    }
    for (int p = 0; p < 3; p++) {
        g.ultimo[p] = ora[p];
    }
    g.primo = false;
    g.giri++;
    t->setTimeoutMS(PASSO_MS);
}

}  // namespace

void hml_piani_avvia(IOService *owner, IOPCIDevice *pci)
{
    uint32_t modo = 0;
    if (!PE_parse_boot_argn("hml_piano", &modo, sizeof(modo)) || !modo || g.mmio) {
        return;
    }
    pci->setMemoryEnable(true);
    g.map = pci->mapDeviceMemoryWithRegister(kIOPCIConfigBaseAddress0);
    if (!g.map) {
        IOLog("HMLGraficaIntel: piani: registri della scheda non accessibili\n");
        return;
    }
    g.mmio = (volatile uint32_t *)g.map->getVirtualAddress();
    g.modo = modo;
    g.primo = true;
    g.wl = IOWorkLoop::workLoop();
    g.timer = IOTimerEventSource::timerEventSource(owner, &giro);
    if (!g.wl || !g.timer || g.wl->addEventSource(g.timer) != kIOReturnSuccess) {
        IOLog("HMLGraficaIntel: piani: niente orologio\n");
        return;
    }
    IOLog("HMLGraficaIntel: piani: hml_piano=%u, %s, ogni %d ms\n", modo,
          modo >= 3 ? "guardo e accendo ogni piano preparato ma spento (solo prove)" :
          modo == 2 ? "guardo e riaccendo i piani spenti dopo un cambio di modo (solo prove)" : "guardo soltanto", PASSO_MS);
    g.timer->setTimeoutMS(PASSO_MS);
}
