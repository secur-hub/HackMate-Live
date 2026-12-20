/*
 * HMLGraficaIntel: dà a una grafica Intel che i driver di Tahoe non conoscono l'identità di una sorella che conoscono,
 * come fa WhateverGreen con «device-id» (per esempio la HD 530 di Skylake, 8086:1912, come HD 630 di Kaby Lake,
 * 8086:5912). In macOS 27 con Anathema le device-properties del caricatore non arrivano al dispositivo PCI, quindi lo
 * si fa qui: la scelta dei driver confronta la copia dello spazio PCI (savedConfig) e i driver leggono «device-id».
 * Poi la ricerca dei driver riparte e quelli Intel trovano la scheda. Il driver non resta attaccato.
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

bool HMLGraficaIntel::start(IOService *provider)
{
    IOPCIDevice *pci = OSDynamicCast(IOPCIDevice, provider);
    OSNumber *want = OSDynamicCast(OSNumber, getProperty("hml-device-id"));
    if (!pci || !want || pci->getProperty("hml-identita-cambiata")) {
        return false;
    }
    uint32_t vendor = pci->configRead16(kIOPCIConfigVendorID), real = pci->configRead16(kIOPCIConfigDeviceID);
    uint32_t id = want->unsigned32BitValue() & 0xffff;
    uint32_t le = id;
    pci->setProperty("device-id", &le, sizeof(le));
    if (pci->savedConfig) {
        pci->savedConfig[kIOPCIConfigVendorID >> 2] = (id << 16) | vendor;
    }
    if (OSData *plat = OSDynamicCast(OSData, getProperty("hml-ig-platform-id"))) {
        pci->setProperty("AAPL,ig-platform-id", plat);
    }
    pci->setProperty("hml-identita-cambiata", real, 32);
    IOLog("HMLGraficaIntel: %04x:%04x si presenta come %04x:%04x, nuova ricerca dei driver\n", vendor, real, vendor, id);
    pci->registerService();
    return false;
}
