"""Confronta, tra Tahoe e macOS 27, le classi C++ che i driver Intel ereditano o usano:
versione dei driver da cui dipendono e grandezza delle tabelle dei metodi (vtable)."""
import os, re, subprocess, sys, plistlib, json
sys.path.insert(0, os.path.dirname(__file__))
from kernel_simboli import macho_files, nm   # noqa

def table(path):
    """{simbolo: (indirizzo, grandezza)} per le vtable definite, grandezza = distanza dal simbolo successivo."""
    r = subprocess.run(["llvm-nm", "--arch=x86_64", "-n", "--defined-only", path], capture_output=True, text=True)
    rows = []
    for line in r.stdout.splitlines():
        parts = line.split()
        if len(parts) == 3:
            try:
                rows.append((int(parts[0], 16), parts[1], parts[2]))
            except ValueError:
                pass
    out = {}
    for i, (a, t, n) in enumerate(rows):
        if n.startswith("__ZTV"):
            nxt = next((b for b, _, _ in rows[i + 1:] if b > a), None)
            out[n] = (a, (nxt - a) if nxt else None)
    return out

def providers(root):
    res = {}
    for p in macho_files(root):
        name = "kernel" if p.endswith("/kernel") else \
            os.path.basename(p.split("/Contents/MacOS/")[0] if "/Contents/MacOS/" in p else os.path.dirname(p))
        res[name] = p
    return res

def version(binp):
    d = binp.split("/Contents/MacOS/")[0] if "/Contents/MacOS/" in binp else os.path.dirname(binp)
    for info in (os.path.join(d, "Contents/Info.plist"), os.path.join(d, "Info.plist")):
        if os.path.isfile(info):
            return plistlib.load(open(info, "rb")).get("CFBundleVersion")
    return ""

def main():
    tahoe, m27 = sys.argv[1], sys.argv[2]
    p26, p27 = providers(tahoe), providers(m27)
    classes = set()
    for k in ("AppleIntelCFLGraphicsFramebuffer", "AppleIntelKBLGraphics"):
        und = nm(f"{tahoe}/System/Library/Extensions/{k}.kext/Contents/MacOS/{k}", "-u")
        for s in und:
            m = re.match(r"__ZN?K?(\d+)(\w+)", s.replace("__ZNK", "__ZN"))
            if s.startswith(("__ZN", "__ZNK", "__ZTV")):
                m = re.match(r"__Z(?:NK?|TV)(\d+)", s)
                if m:
                    n = int(m.group(1)); start = m.end()
                    classes.add(s[start:start + n])
    deps = ["kernel", "IOGraphicsFamily.kext", "IOAcceleratorFamily2.kext", "IOSurface.kext", "IOPCIFamily.kext",
            "IOACPIFamily.kext", "IOReportFamily.kext", "AppleGraphicsDeviceControl.kext"]
    print("Versioni (Tahoe -> macOS 27):")
    for d in deps:
        a, b = p26.get(d), p27.get(d)
        print(f"  {d:36s} {version(a) if a else '-':>12s} -> {version(b) if b else 'MANCA':>12s}")
    diffs, same, missing = [], 0, []
    for d in deps:
        if d not in p26 or d not in p27:
            continue
        t26, t27 = table(p26[d]), table(p27[d])
        for sym, (_, size) in t26.items():
            cls = re.match(r"__ZTV(\d+)", sym)
            if not cls:
                continue
            name = sym[cls.end():cls.end() + int(cls.group(1))]
            if name not in classes:
                continue
            if sym not in t27:
                missing.append((d, name)); continue
            s27 = t27[sym][1]
            if size == s27:
                same += 1
            else:
                diffs.append((d, name, size, s27))
    print(f"\nClassi usate dai driver Intel: {len(classes)}; vtable confrontate uguali: {same}; diverse: {len(diffs)}; "
          f"assenti in 27: {len(missing)}")
    for d, n, a, b in sorted(diffs):
        print(f"  DIVERSA  {n:40s} {a} -> {b} byte  ({d})")
    for d, n in missing:
        print(f"  ASSENTE  {n} ({d})")


if __name__ == "__main__":
    main()
