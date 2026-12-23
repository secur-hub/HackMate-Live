// HMLAcpiPath (HackMate, ricerca E5): mette la proprietà "acpi-path" sui controller I2C Intel LPSS in PCI, come fa
// AppleACPIPlatform sui Mac Intel e come AnathemaACPIPlatform non fa. VoodooI2C (VoodooI2CPCIController) la legge per
// trovare il nodo ACPI del controller e, senza, non parte. Il nodo è il figlio della radice PCI (PNP0A08/PNP0A03) nel
// piano IOACPIPlane con lo stesso _ADR (dispositivo << 16 | funzione), come lo cerca AnathemaI2CHID.
// Solo probe: punteggio più alto di VoodooI2C (9999) e di AnathemaI2CHID (1000), così gira prima di loro; non si
// aggancia mai (probe restituisce nullptr) e non tocca l'hardware.
#include <IOKit/IOService.h>
#include <IOKit/IOLib.h>
#include <IOKit/acpi/IOACPIPlatformDevice.h>
#include <IOKit/pci/IOPCIDevice.h>

class HMLAcpiPath : public IOService {
    OSDeclareDefaultStructors(HMLAcpiPath)
public:
    IOService *probe(IOService *provider, SInt32 *score) override;
};
OSDefineMetaClassAndStructors(HMLAcpiPath, IOService)

static IORegistryEntry *acpiNode(IOPCIDevice *pci, const IORegistryPlane *plane) {
    if (pci->getBusNumber()) return nullptr;            // i controller LPSS stanno sul bus 0
    uint64_t address = (uint64_t)pci->getDeviceNumber() << 16 | pci->getFunctionNumber();
    IORegistryIterator *it = IORegistryIterator::iterateOver(plane, kIORegistryIterateRecursively);
    IORegistryEntry *found = nullptr;
    while (IORegistryEntry *e = it && !found ? it->getNextObject() : nullptr) {
        OSNumber *adr = OSDynamicCast(OSNumber, e->getProperty("_ADR"));
        if (!adr || adr->unsigned64BitValue() != address) continue;
        IORegistryEntry *parent = e->copyParentEntry(plane);
        IOACPIPlatformDevice *root = OSDynamicCast(IOACPIPlatformDevice, parent);
        OSString *hid = root ? OSDynamicCast(OSString, root->getProperty("_HID")) : nullptr;
        if (hid && (hid->isEqualTo("PNP0A08") || hid->isEqualTo("PNP0A03"))) { e->retain(); found = e; }
        OSSafeReleaseNULL(parent);
    }
    OSSafeReleaseNULL(it);
    return found;
}

IOService *HMLAcpiPath::probe(IOService *provider, SInt32 *) {
    IOPCIDevice *pci = OSDynamicCast(IOPCIDevice, provider);
    if (!pci || pci->getProperty("acpi-path")) return nullptr;
    // il piano ACPI è completo quando la piattaforma pubblica la risorsa "ACPI" (come in AnathemaI2CHID)
    OSDictionary *m = resourceMatching("ACPI");
    IOService *acpi = m ? waitForMatchingService(m, 10ULL * 1000 * 1000 * 1000) : nullptr;
    OSSafeReleaseNULL(acpi);
    OSSafeReleaseNULL(m);
    const IORegistryPlane *plane = IORegistryEntry::getPlane("IOACPIPlane");
    IORegistryEntry *node = plane ? acpiNode(pci, plane) : nullptr;
    if (!node) {
        IOLog("HMLAcpiPath: %02x.%x: nessun nodo ACPI con questo _ADR\n", pci->getDeviceNumber(), pci->getFunctionNumber());
        return nullptr;
    }
    char path[256];
    int len = sizeof(path);
    if (node->getPath(path, &len, plane)) {
        pci->setProperty("acpi-path", path);
        IOLog("HMLAcpiPath: %02x.%x: acpi-path %s\n", pci->getDeviceNumber(), pci->getFunctionNumber(), path);
    }
    node->release();
    return nullptr;
}
