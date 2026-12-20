/*
 * HMLGraficaIntel: dà a una grafica Intel che i driver di Tahoe non conoscono l'identità di una sorella che conoscono,
 * come fa WhateverGreen con «device-id» (per esempio la HD 530 di Skylake, 8086:1912, come HD 630 di Kaby Lake,
 * 8086:5912). In macOS 27 con Anathema le device-properties del caricatore non arrivano al dispositivo PCI, quindi lo
 * si fa qui, in tre punti:
 *   - la proprietà «device-id» del dispositivo;
 *   - la copia dello spazio PCI con cui IOPCIFamily sceglie i driver (savedConfig);
 *   - le letture dello spazio PCI: i driver Intel rileggono l'identità dalla scheda (IntelAccelerator::probe va in
 *     panic con «Failed to map Device ID: 0x19128086 to GPU SKU»). Come WhateverGreen, che le intercetta con Lilu,
 *     qui il dispositivo riceve una copia della sua tabella dei metodi virtuali in cui configRead32/16/8 rispondono
 *     con l'identità nuova ai byte 0-3; tutto il resto va alle funzioni originali.
 * Poi la ricerca dei driver riparte e quelli Intel trovano la scheda. Il driver resta attaccato (con una sua
 * categoria, senza togliere il posto a nessuno): le funzioni nuove stanno nel suo codice.
 */
#include <IOKit/IOService.h>
#include <IOKit/IOLib.h>
#include <IOKit/pci/IOPCIDevice.h>

class HMLGraficaIntel : public IOService {
    OSDeclareDefaultStructors(HMLGraficaIntel)
public:
    bool start(IOService *provider) override;
};

OSDefineMetaClassAndStructors(HMLGraficaIntel, IOService)

namespace {

typedef UInt32 (*Read32S)(IOPCIDevice *, IOPCIAddressSpace, UInt8);
typedef UInt16 (*Read16S)(IOPCIDevice *, IOPCIAddressSpace, UInt8);
typedef UInt8 (*Read8S)(IOPCIDevice *, IOPCIAddressSpace, UInt8);
typedef UInt32 (*Read32)(IOPCIDevice *, UInt8);
typedef UInt16 (*Read16)(IOPCIDevice *, UInt8);
typedef UInt8 (*Read8)(IOPCIDevice *, UInt8);

IOPCIDevice *gDev;          // un solo dispositivo grafico integrato
UInt32 gId;                 // vendor | device << 16, come lo leggono i driver
Read32S o32s; Read16S o16s; Read8S o8s; Read32 o32; Read16 o16; Read8 o8;

// i byte 0-3 dello spazio PCI (vendor e device) con l'identità nuova, il resto com'è
UInt32 fix(UInt8 off, unsigned size, UInt32 v)
{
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
UInt32 r32(IOPCIDevice *d, UInt8 o) { UInt32 v = o32(d, o); return d == gDev ? fix(o, 4, v) : v; }
UInt16 r16(IOPCIDevice *d, UInt8 o) { UInt16 v = o16(d, o); return d == gDev ? fix(o, 2, v) : v; }
UInt8 r8(IOPCIDevice *d, UInt8 o) { UInt8 v = o8(d, o); return d == gDev ? fix(o, 1, v) : v; }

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
    long i32 = slot(static_cast<UInt32 (IOPCIDevice::*)(UInt8)>(&IOPCIDevice::configRead32));
    long i16 = slot(static_cast<UInt16 (IOPCIDevice::*)(UInt8)>(&IOPCIDevice::configRead16));
    long i8 = slot(static_cast<UInt8 (IOPCIDevice::*)(UInt8)>(&IOPCIDevice::configRead8));
    if (i32s < 0 || i16s < 0 || i8s < 0 || i32 < 0 || i16 < 0 || i8 < 0) {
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
    need = need > i8s ? need : i8s; need = need > i32 ? need : i32; need = need > i16 ? need : i16;
    need = need > i8 ? need : i8;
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
    o32 = (Read32)vt[i32]; o16 = (Read16)vt[i16]; o8 = (Read8)vt[i8];
    nv[i32s] = (uintptr_t)&r32s; nv[i16s] = (uintptr_t)&r16s; nv[i8s] = (uintptr_t)&r8s;
    nv[i32] = (uintptr_t)&r32; nv[i16] = (uintptr_t)&r16; nv[i8] = (uintptr_t)&r8;
    gDev = d;
    *(uintptr_t **)d = nv;
    IOLog("HMLGraficaIntel: letture dello spazio PCI intercettate (%ld metodi, voci %ld %ld %ld %ld %ld %ld)\n", n,
          i32s, i16s, i8s, i32, i16, i8);
    return true;
}

}  // namespace

bool HMLGraficaIntel::start(IOService *provider)
{
    IOPCIDevice *pci = OSDynamicCast(IOPCIDevice, provider);
    OSNumber *want = OSDynamicCast(OSNumber, getProperty("hml-device-id"));
    if (!pci || !want || gDev || !IOService::start(provider)) {
        return false;
    }
    uint32_t vendor = pci->configRead16(kIOPCIConfigVendorID), real = pci->configRead16(kIOPCIConfigDeviceID);
    uint32_t id = want->unsigned32BitValue() & 0xffff;
    gId = (id << 16) | vendor;
    if (!hook(pci)) {
        return false;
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
    IOLog("HMLGraficaIntel: %04x:%04x si presenta come %04x:%04x (letta: %04x), nuova ricerca dei driver\n", vendor,
          real, vendor, id, pci->configRead16(kIOPCIConfigDeviceID));
    pci->registerService();
    return true;
}
