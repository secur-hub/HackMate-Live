/*
 * HMLGraficaIntel: dà a una grafica Intel che i driver di Tahoe non conoscono l'identità di una sorella che conoscono,
 * come fa WhateverGreen con «device-id» (per esempio la HD 530 di Skylake, 8086:1912, come HD 630 di Kaby Lake,
 * 8086:5912). In macOS 27 con Anathema le device-properties del caricatore non arrivano al dispositivo PCI, quindi lo
 * si fa qui, in tre punti:
 *   - la proprietà «device-id» del dispositivo;
 *   - la copia dello spazio PCI con cui IOPCIFamily sceglie i driver (savedConfig);
 *   - le letture dello spazio PCI: i driver Intel rileggono l'identità dalla scheda (IntelAccelerator::probe va in
 *     panic con «Failed to map Device ID: 0x19128086 to GPU SKU»). Come WhateverGreen, che le intercetta con Lilu,
 *     qui il dispositivo riceve una copia della sua tabella dei metodi virtuali in cui configRead32/16/8 (quelli con
 *     l'indirizzo PCI, dove passano anche le extendedConfigRead* usate dai driver Intel; nell'SDK di macOS 27 le
 *     versioni con l'offset a 8 bit non ci sono più) rispondono con l'identità nuova ai byte 0-3; il resto è com'era.
 * Allo stesso modo la UHD 620 dei NUC8 della serie BE (Coffee Lake-U GT2, 8086:3EA9, che i driver di Tahoe non hanno
 * nell'elenco) si presenta come UHD 630 GT2 dei Mac mini 2018 (8086:3E9B): stessa generazione e stessi 24 EU, come fanno
 * WhateverGreen e Dortania per le UHD 620 dei Coffee Lake-U e dei Whiskey Lake (device-id 9B3E0000).
 * Per i NUC8 (hml-lspcon-pcon): il convertitore LSPCON dell'uscita HDMI (DisplayPort -> HDMI 2.0) va messo in modo
 * PCON prima che parta il driver dello schermo di Apple, che lo tratta come DisplayPort e non lo comanda (il driver di
 * Tahoe non gestisce più le uscite HDMI native: «System supports TypeC only»). È quello che fanno Linux (i915,
 * intel_lspcon.c) e WhateverGreen: scrittura I2C sopra il canale AUX dell'uscita, indirizzo 0x40, registro 0x40 = 1,
 * poi si rilegge il registro 0x41 finché vale 1.
 * Con l'argomento di avvio hml-cdclk=1 (o 675, o 540; spento se manca): il CDCLK, l'orologio del motore dello schermo,
 * va alzato prima che parta il driver dello schermo di Apple, che non lo cambia e tiene quello lasciato dal firmware
 * (spesso 450 MHz: «Pixel clock (594000000) is greater than max supported CD clock», e il 4K resta a 30 Hz). Sequenza
 * di Linux (i915, skl_set_cdclk, Skylake, Kaby Lake, Coffee Lake): richiesta al pcode (SKL_PCODE_CDCLK_CONTROL,
 * PREPARE_FOR_CHANGE) finché risponde pronto, CDCLK_CTL con il divisore in override (Display WA #1183), frequenza
 * nuova, override tolto, poi al pcode il livello di tensione. La VCO di DPLL0 (8100 o 8640 MHz) non cambia: con 8100
 * si arriva a 675 MHz, con 8640 a 617,14; 540 c'è con tutte e due.
 * Con l'argomento di avvio hml-ytile=1 (spento se manca): la proprietà «AAPL,GfxYTile» = 1, che la guida di WhateverGreen
 * consiglia per le schede Skylake con i driver Kaby Lake (difetti e sfarfallii, acidanthera/bugtracker 2088).
 * Compilato con HML_YTILE_DI_BASE=1 (di base 0) la mette senza argomento, e hml-ytile=0 la toglie: serve per una
 * collezione di prova di un avvio (xkc-try.bin), perché gli argomenti stanno in xargs.txt, che vale per tutti gli avvii.
 * Poi la ricerca dei driver riparte e quelli Intel trovano la scheda. Il driver resta attaccato (con una sua
 * categoria, senza togliere il posto a nessuno): le funzioni nuove stanno nel suo codice.
 */
#include <IOKit/IOService.h>
#include <IOKit/IOLib.h>
#include <IOKit/pci/IOPCIDevice.h>
#include <pexpert/pexpert.h>

#ifndef HML_YTILE_DI_BASE
#define HML_YTILE_DI_BASE 0
#endif

class HMLGraficaIntel : public IOService {
    OSDeclareDefaultStructors(HMLGraficaIntel)
public:
    IOService *probe(IOService *provider, SInt32 *score) override;
    bool start(IOService *provider) override;
};

OSDefineMetaClassAndStructors(HMLGraficaIntel, IOService)

namespace {

typedef UInt32 (*Read32S)(IOPCIDevice *, IOPCIAddressSpace, UInt8);
typedef UInt16 (*Read16S)(IOPCIDevice *, IOPCIAddressSpace, UInt8);
typedef UInt8 (*Read8S)(IOPCIDevice *, IOPCIAddressSpace, UInt8);

IOPCIDevice *gDev;          // un solo dispositivo grafico integrato
UInt32 gId;                 // vendor | device << 16, come lo leggono i driver
Read32S o32s; Read16S o16s; Read8S o8s;

// i byte 0-3 dello spazio PCI (vendor e device) con l'identità nuova, il resto com'è
UInt32 fix(UInt8 off, unsigned size, UInt32 v)
{
    // come l'hardware: una lettura a 32 (16) bit si allinea a 4 (2) byte. IntelAccelerator::probe legge
    // extendedConfigRead32(2) e si aspetta vendor | device << 16 (sulla scheda vera arriva la doppia parola 0)
    off &= ~(size - 1);
    for (unsigned i = 0; i < size; i++) {
        unsigned b = off + i;
        if (b < 4) {
            v = (v & ~(0xffu << (8 * i))) | (((gId >> (8 * b)) & 0xff) << (8 * i));
        }
    }
    return v;
}

bool mine(IOPCIDevice *d, IOPCIAddressSpace s)
{
    return d == gDev && s.s.busNum == d->space.s.busNum && s.s.deviceNum == d->space.s.deviceNum &&
           s.s.functionNum == d->space.s.functionNum && s.es.registerNumExtended == 0;
}

UInt32 r32s(IOPCIDevice *d, IOPCIAddressSpace s, UInt8 o) { UInt32 v = o32s(d, s, o); return mine(d, s) ? fix(o, 4, v) : v; }
UInt16 r16s(IOPCIDevice *d, IOPCIAddressSpace s, UInt8 o) { UInt16 v = o16s(d, s, o); return mine(d, s) ? fix(o, 2, v) : v; }
UInt8 r8s(IOPCIDevice *d, IOPCIAddressSpace s, UInt8 o) { UInt8 v = o8s(d, s, o); return mine(d, s) ? fix(o, 1, v) : v; }

// posizione di un metodo virtuale nella tabella (ABI Itanium: puntatore a membro virtuale = 1 + offset in byte)
template <typename T> long slot(T mp)
{
    union { T p; uintptr_t w[2]; } u;
    u.w[0] = u.w[1] = 0;
    u.p = mp;
    return (u.w[0] & 1) ? (long)((u.w[0] - 1) / sizeof(void *)) : -1;
}

bool hook(IOPCIDevice *d)
{
    long i32s = slot(static_cast<UInt32 (IOPCIDevice::*)(IOPCIAddressSpace, UInt8)>(&IOPCIDevice::configRead32));
    long i16s = slot(static_cast<UInt16 (IOPCIDevice::*)(IOPCIAddressSpace, UInt8)>(&IOPCIDevice::configRead16));
    long i8s = slot(static_cast<UInt8 (IOPCIDevice::*)(IOPCIAddressSpace, UInt8)>(&IOPCIDevice::configRead8));
    if (i32s < 0 || i16s < 0 || i8s < 0) {
        IOLog("HMLGraficaIntel: metodi di lettura non virtuali, niente da fare\n");
        return false;
    }
    uintptr_t *vt = *(uintptr_t **)d;
    // la tabella finisce dove comincia la prossima (intestazione a zero) o dove non ci sono più puntatori al codice
    long n = 0;
    while (n < 1024 && vt[n] >= 0xffffff8000000000ull) {
        n++;
    }
    long need = i32s > i16s ? i32s : i16s;
    need = need > i8s ? need : i8s;
    if (n <= need) {
        IOLog("HMLGraficaIntel: tabella dei metodi troppo corta (%ld voci)\n", n);
        return false;
    }
    uintptr_t *copy = (uintptr_t *)IOMalloc((n + 2) * sizeof(uintptr_t));    // mai liberata: il dispositivo la usa
    if (!copy) {
        return false;
    }
    copy[0] = vt[-2];
    copy[1] = vt[-1];
    for (long k = 0; k < n; k++) {
        copy[2 + k] = vt[k];
    }
    uintptr_t *nv = copy + 2;
    o32s = (Read32S)vt[i32s]; o16s = (Read16S)vt[i16s]; o8s = (Read8S)vt[i8s];
    nv[i32s] = (uintptr_t)&r32s; nv[i16s] = (uintptr_t)&r16s; nv[i8s] = (uintptr_t)&r8s;
    gDev = d;
    *(uintptr_t **)d = nv;
    IOLog("HMLGraficaIntel: letture dello spazio PCI intercettate (%ld metodi, voci %ld %ld %ld)\n", n, i32s, i16s,
          i8s);
    return true;
}

// --- convertitore LSPCON, attraverso il canale AUX dell'uscita (registri come in i915: DP_AUX_CH_CTL/DATA) ---
constexpr uint32_t AUX_BUSY = 1u << 31, AUX_DONE = 1u << 30, AUX_TIMEOUT = 1u << 28, AUX_RXERR = 1u << 25;

bool aux(volatile uint32_t *mmio, int port, const uint8_t *tx, int txlen, uint8_t *rx, int *rxlen)
{
    uint32_t ctl = (0x64010 + 0x100 * port) / 4, data = ctl + 1;
    for (int i = 0; i < 100 && (mmio[ctl] & AUX_BUSY); i++) {
        IODelay(100);
    }
    for (int i = 0; i < txlen; i += 4) {
        uint32_t v = 0;
        for (int j = 0; j < 4; j++) {
            v |= (uint32_t)(i + j < txlen ? tx[i + j] : 0) << (24 - 8 * j);
        }
        mmio[data + i / 4] = v;
    }
    // invio; tempo massimo 1,6 ms; impulsi di sincronia 32 (come i915 su Skylake e successivi)
    mmio[ctl] = AUX_BUSY | AUX_DONE | AUX_TIMEOUT | AUX_RXERR | (3u << 26) | ((uint32_t)txlen << 20) | (31u << 5) | 31u;
    uint32_t st = 0;
    for (int i = 0; i < 200; i++) {
        st = mmio[ctl];
        if (!(st & AUX_BUSY)) {
            break;
        }
        IODelay(50);
    }
    mmio[ctl] = st | AUX_DONE | AUX_TIMEOUT | AUX_RXERR;           // azzera lo stato
    if ((st & AUX_BUSY) || (st & (AUX_TIMEOUT | AUX_RXERR)) || !(st & AUX_DONE)) {
        return false;
    }
    int n = (st >> 20) & 0x1f;
    for (int i = 0; i < n && i < 20; i++) {
        rx[i] = (uint8_t)(mmio[data + i / 4] >> (24 - 8 * (i % 4)));
    }
    *rxlen = n;
    return n > 0 && (rx[0] & 0xf0) == 0;                             // AUX ACK e I2C ACK
}

// scrive (reg, valore) o, con val < 0, legge reg; indirizzo I2C 0x40 (registri DP++ / LSPCON)
int lspcon_reg(volatile uint32_t *mmio, int port, uint8_t reg, int val)
{
    uint8_t rx[20];
    int rxlen = 0;
    if (val >= 0) {
        const uint8_t tx[6] = { 0x00, 0x00, 0x40, 1, reg, (uint8_t)val };        // I2C write, poi STOP
        return aux(mmio, port, tx, 6, rx, &rxlen) ? 0 : -1;
    }
    const uint8_t wr[5] = { 0x40, 0x00, 0x40, 0, reg };                      // I2C write con MOT: il registro
    const uint8_t rd[4] = { 0x10, 0x00, 0x40, 0 };                           // I2C read di un byte, poi STOP
    if (!aux(mmio, port, wr, 5, rx, &rxlen) || !aux(mmio, port, rd, 4, rx, &rxlen) || rxlen < 2) {
        return -1;
    }
    return rx[1];
}

void lspcon_pcon(IOPCIDevice *pci, int port)
{
    pci->setMemoryEnable(true);
    IOMemoryMap *map = pci->mapDeviceMemoryWithRegister(kIOPCIConfigBaseAddress0);
    if (!map) {
        IOLog("HMLGraficaIntel: LSPCON: registri della scheda non accessibili\n");
        return;
    }
    volatile uint32_t *mmio = (volatile uint32_t *)map->getVirtualAddress();
    int mode = lspcon_reg(mmio, port, 0x41, -1);
    if (mode < 0) {
        IOLog("HMLGraficaIntel: LSPCON sull'uscita %c: non risponde (forse non c'è)\n", 'A' + port);
    } else if ((mode & 1) == 1) {
        IOLog("HMLGraficaIntel: LSPCON sull'uscita %c: già in PCON\n", 'A' + port);
    } else if (lspcon_reg(mmio, port, 0x40, 1) < 0) {
        IOLog("HMLGraficaIntel: LSPCON sull'uscita %c: cambio di modo rifiutato\n", 'A' + port);
    } else {
        for (int i = 0; i < 40 && (mode & 1) != 1; i++) {                    // fino a 200 ms, come i915
            IOSleep(5);
            mode = lspcon_reg(mmio, port, 0x41, -1);
        }
        IOLog("HMLGraficaIntel: LSPCON sull'uscita %c: %s\n", 'A' + port,
              (mode & 1) == 1 ? "ora in PCON (DisplayPort -> HDMI 2.0)" : "resta in LS");
    }
    map->release();
}

// --- CDCLK (hml-cdclk=): registri e numeri come in i915 (i915_reg.h, intel_cdclk.c) ---
constexpr uint32_t CDCLK_CTL = 0x46000, LCPLL1_CTL = 0x46010, DPLL_CTRL1 = 0x6C058;
constexpr uint32_t PCODE_MAILBOX = 0x138124, PCODE_DATA = 0x138128, PCODE_DATA1 = 0x13812C, PCODE_READY = 1u << 31;
constexpr uint32_t SKL_PCODE_CDCLK_CONTROL = 7, SKL_CDCLK_PREPARE_FOR_CHANGE = 3, SKL_CDCLK_READY_FOR_CHANGE = 1;
constexpr uint32_t CDCLK_FREQ_SEL_MASK = 3u << 26, CDCLK_DIVMUX_CD_OVERRIDE = 1u << 19, CDCLK_FREQ_DECIMAL_MASK = 0x7ff;

inline uint32_t rd(volatile uint32_t *mmio, uint32_t reg) { return mmio[reg / 4]; }
inline void wr(volatile uint32_t *mmio, uint32_t reg, uint32_t v) { mmio[reg / 4] = v; }

// una richiesta al pcode (snb_pcode_rw): 0 = risposta senza errori, *data = la risposta
int pcode(volatile uint32_t *mmio, uint32_t mbox, uint32_t *data)
{
    if (rd(mmio, PCODE_MAILBOX) & PCODE_READY) {
        return -1;                                                   // occupato da qualcun altro
    }
    wr(mmio, PCODE_DATA, *data);
    wr(mmio, PCODE_DATA1, 0);
    wr(mmio, PCODE_MAILBOX, PCODE_READY | mbox);
    for (int i = 0; i < 2000 && (rd(mmio, PCODE_MAILBOX) & PCODE_READY); i++) {     // fino a 20 ms, come i915
        IODelay(10);
    }
    uint32_t mb = rd(mmio, PCODE_MAILBOX);
    if (mb & PCODE_READY) {
        return -2;                                                   // nessuna risposta
    }
    *data = rd(mmio, PCODE_DATA);
    return (int)(mb & 0xff);                                         // GEN7_PCODE_*: 0 = a posto
}

uint32_t cdclk_khz(uint32_t ctl) { return (ctl & CDCLK_FREQ_DECIMAL_MASK) * 500 + 1000; }

// hml-cdclk=1/675 (il massimo con la VCO di DPLL0) o 540
void cdclk_raise(IOPCIDevice *pci, uint32_t want)
{
    pci->setMemoryEnable(true);
    IOMemoryMap *map = pci->mapDeviceMemoryWithRegister(kIOPCIConfigBaseAddress0);
    if (!map) {
        IOLog("HMLGraficaIntel: CDCLK: registri della scheda non accessibili\n");
        return;
    }
    volatile uint32_t *mmio = (volatile uint32_t *)map->getVirtualAddress();
    uint32_t ctl = rd(mmio, CDCLK_CTL), rate = (rd(mmio, DPLL_CTRL1) >> 1) & 7, now = cdclk_khz(ctl);
    bool vco8640 = rate >= 3;                                        // 1620, 1080, 2160 = 8640 MHz; 2700, 1350, 810 = 8100
    uint32_t khz = want == 540 ? 540000 : vco8640 ? 617143 : 675000;
    uint32_t sel = khz == 540000 ? 1u << 26 : 3u << 26;              // 540: 1; 617,14 e 675: 3
    uint32_t dec = (khz - 1000 + 250) / 500;                         // skl_cdclk_decimal
    uint32_t volt = khz > 540000 ? 3 : 2;                            // skl_calc_voltage_level
    uint32_t data = 0;
    int err = 0, tries = 0;
    if (!(rd(mmio, LCPLL1_CTL) & (1u << 31))) {
        IOLog("HMLGraficaIntel: CDCLK: DPLL0 spenta, non lo cambio (lo sceglierà il driver dello schermo)\n");
    } else if (now >= khz) {
        IOLog("HMLGraficaIntel: CDCLK: già a %u kHz (VCO %u), non serve cambiarlo\n", now, vco8640 ? 8640 : 8100);
    } else {
        // 1. richiesta al pcode finché risponde «pronto» (skl_pcode_request: 3 ms, poi ancora fino a 50 ms)
        do {
            data = SKL_CDCLK_PREPARE_FOR_CHANGE;
            err = pcode(mmio, SKL_PCODE_CDCLK_CONTROL, &data);
            if (err != 0 || (data & SKL_CDCLK_READY_FOR_CHANGE)) {
                break;                                               // pronto, o errore: come skl_pcode_try_request
            }
            IODelay(100);
        } while (++tries < 530);
        if (err != 0 || !(data & SKL_CDCLK_READY_FOR_CHANGE)) {
            IOLog("HMLGraficaIntel: CDCLK: il pcode non è pronto al cambio (errore %d, risposta 0x%x), resta a %u kHz\n",
                  err, data, now);
        } else {
            // 2. cambio (Display WA #1183: override del divisore durante il cambio)
            ctl |= CDCLK_DIVMUX_CD_OVERRIDE;
            wr(mmio, CDCLK_CTL, ctl);
            (void)rd(mmio, CDCLK_CTL);
            ctl &= ~(CDCLK_FREQ_SEL_MASK | CDCLK_FREQ_DECIMAL_MASK);
            wr(mmio, CDCLK_CTL, ctl);
            ctl |= sel | dec;
            wr(mmio, CDCLK_CTL, ctl);
            ctl &= ~CDCLK_DIVMUX_CD_OVERRIDE;
            wr(mmio, CDCLK_CTL, ctl);
            (void)rd(mmio, CDCLK_CTL);
            // 3. al pcode la tensione per la frequenza nuova
            data = volt;
            err = pcode(mmio, SKL_PCODE_CDCLK_CONTROL, &data);
            IOLog("HMLGraficaIntel: CDCLK: da %u a %u kHz (VCO %u, CDCLK_CTL 0x%08x, pcode pronto dopo %d tentativi, "
                  "tensione %u: %s)\n", now, cdclk_khz(rd(mmio, CDCLK_CTL)), vco8640 ? 8640 : 8100, rd(mmio, CDCLK_CTL),
                  tries + 1, volt, err == 0 ? "a posto" : "errore");
        }
    }
    map->release();
}

}  // namespace

// Il cambio d'identità avviene nella prova (probe): macOS prova tutti i candidati prima di avviarne uno, e questo
// driver, con la priorità più alta, è provato per primo. Così IONDRVFramebuffer (lo schermo di riserva del firmware),
// provato dopo, trova già «AAPL,iokit-ignore-ndrv» e lascia libero il posto dello schermo al driver Intel.
IOService *HMLGraficaIntel::probe(IOService *provider, SInt32 *score)
{
    IOPCIDevice *pci = OSDynamicCast(IOPCIDevice, provider);
    OSNumber *want = OSDynamicCast(OSNumber, getProperty("hml-device-id"));
    if (!pci || !IOService::probe(provider, score)) {
        return nullptr;
    }
    // Come sui Mac (e come aggiungono WhateverGreen/OpenCore): la grafica integrata è «built-in» e ha uno slot
    // «Built In». Il driver Metal Intel le cerca mentre crea il dispositivo.
    if (!pci->getProperty("built-in")) {
        static const uint8_t uno = 1;
        pci->setProperty("built-in", (void *)&uno, 1);
    }
    if (!pci->getProperty("AAPL,slot-name")) {
        pci->setProperty("AAPL,slot-name", (void *)"Built In", 9);
    }
    UInt32 ytile = HML_YTILE_DI_BASE;
    PE_parse_boot_argn("hml-ytile", &ytile, sizeof(ytile));
    if (ytile && !pci->getProperty("AAPL,GfxYTile")) {
        uint32_t uno = 1;                                           // un dato di 4 byte, 01 00 00 00, come con OpenCore
        pci->setProperty("AAPL,GfxYTile", &uno, sizeof(uno));
        IOLog("HMLGraficaIntel: AAPL,GfxYTile = 1\n");
    }
    if (!want || gDev) {
        return this;
    }
    uint32_t vendor = pci->configRead16(kIOPCIConfigVendorID), real = pci->configRead16(kIOPCIConfigDeviceID);
    uint32_t id = want->unsigned32BitValue() & 0xffff;
    gId = (id << 16) | vendor;
    if (!hook(pci)) {
        return nullptr;
    }
    uint32_t le = id;
    pci->setProperty("device-id", &le, sizeof(le));
    if (pci->savedConfig) {
        pci->savedConfig[kIOPCIConfigVendorID >> 2] = gId;
    }
    if (OSData *plat = OSDynamicCast(OSData, getProperty("hml-ig-platform-id"))) {
        pci->setProperty("AAPL,ig-platform-id", plat);
    }
    pci->setProperty("hml-identita-originale", real, 32);
    pci->setProperty("AAPL,iokit-ignore-ndrv", kOSBooleanTrue);     // IONDRVFramebuffer::probe, kIONDRVIgnoreKey
    IOLog("HMLGraficaIntel: %04x:%04x si presenta come %04x:%04x (letta: %04x)\n", vendor, real, vendor, id,
          pci->configRead16(kIOPCIConfigDeviceID));
    return this;
}

bool HMLGraficaIntel::start(IOService *provider)
{
    IOPCIDevice *pci = OSDynamicCast(IOPCIDevice, provider);
    OSNumber *lspcon = OSDynamicCast(OSNumber, getProperty("hml-lspcon-pcon"));
    UInt32 cdclk = 0;
    if (!pci || !IOService::start(provider)) {
        return false;
    }
    // hml-cdclk=: prima del driver dello schermo di Apple (parte dopo, nello stesso giro di avvii: priorità più bassa)
    if (PE_parse_boot_argn("hml-cdclk", &cdclk, sizeof(cdclk)) && cdclk) {
        cdclk_raise(pci, cdclk);
    }
    if (lspcon) {
        lspcon_pcon(pci, (int)lspcon->unsigned32BitValue());
    }
    if (gDev == pci) {
        IOLog("HMLGraficaIntel: nuova ricerca dei driver con l'identità nuova\n");
        pci->registerService();                  // i driver Intel ora corrispondono (savedConfig) e partono
    }
    return true;
}
