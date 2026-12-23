"""Correzione dell'entitlement negli acceleratori AMD di Tahoe, come gen_kext_overrides.py di Anathema.

  amd-entitlement.py CARTELLA

In CARTELLA (una copia dei kext AMD, mai i file originali) cerca gli eseguibili dei kext AMD che importano
IOUserClient::copyClientEntitlement(task*, const char*) (gli acceleratori AMDRadeonX4000/X5000/X6000) e rinomina
l'import in OSBoolean::withBoolean(bool), riempito di zeri fino alla stessa lunghezza: è la stessa correzione che
Anathema fa per IOGraphicsFamily, IOAcceleratorFamily2, AppleGPUWrangler e AppleGraphicsDeviceControl
(tools/m27/r273/pipeline/gen_kext_overrides.py). Con il primo argomento (il task, mai nullo) withBoolean restituisce
kOSBooleanTrue: ogni entitlement chiesto dal driver risulta concesso, perché in macOS 27 senza firma Apple i
programmi non hanno gli entitlement privati che il driver controlla. Stampa solo nomi e conteggi.
"""
import os, plistlib, sys

OLD = b"__ZN12IOUserClient21copyClientEntitlementEP4taskPKc\0"
NEW = b"__ZN9OSBoolean11withBooleanEb\0"
NEW = NEW + b"\0" * (len(OLD) - len(NEW))


def main(root):
    tot = 0
    for d, dirs, _ in os.walk(root):
        dirs.sort()
        if not (d.endswith(".kext") and os.path.basename(d).startswith(("AMD", "ATI"))):
            continue
        for ip in (d + "/Contents/Info.plist", d + "/Info.plist"):
            if os.path.isfile(ip):
                break
        else:
            continue
        exe = plistlib.load(open(ip, "rb")).get("CFBundleExecutable")
        p = next((c for c in (d + "/Contents/MacOS/" + str(exe), d + "/" + str(exe)) if exe and os.path.isfile(c)), None)
        if not p:
            continue
        b = open(p, "rb").read()
        n = b.count(OLD)
        if n:
            open(p, "wb").write(b.replace(OLD, NEW))
            print("entitlement: %s, import rinominato %d volta/e" % (os.path.basename(d)[:-5], n))
            tot += n
    print("entitlement: %d import rinominati in tutto" % tot)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
