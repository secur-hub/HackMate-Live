"""Grandezza degli oggetti di ogni classe C++ (l'argomento che il costruttore della MetaClass passa a OSMetaClass),
letta dal codice disassemblato, in Tahoe e in macOS 27, per le classi madri dei driver Intel."""
import os, re, subprocess, sys
sys.path.insert(0, os.path.dirname(__file__))
from kernel_simboli import nm   # noqa

def sizes(binp):
    r = subprocess.run(["llvm-objdump", "--macho", "--arch=x86_64", "-d", "--no-show-raw-insn", binp],
                       capture_output=True, text=True)
    out, name, imm = {}, None, None
    for line in r.stdout.splitlines():
        m = re.search(r'literal pool for: "([A-Za-z_][\w]*)"', line)
        if m:
            name = m.group(1)
        m = re.search(r"movl\s+\$0x([0-9a-f]+), %ecx", line)
        if m:
            imm = int(m.group(1), 16)
        if "OSMetaClassC2EPKcPKS_j" in line and "call" in line:
            if name and imm is not None:
                out.setdefault(name, imm)
            name, imm = None, None
    return out

def binary(root, kext):
    if kext == "kernel":
        return f"{root}/System/Library/Kernels/kernel"
    for c in (f"{root}/System/Library/Extensions/{kext}.kext/Contents/MacOS/{kext}",
              f"{root}/System/Library/Extensions/{kext}.kext/{kext}"):
        if os.path.isfile(c):
            return c
    for d, _, fs in os.walk(f"{root}/System/Library/Extensions"):
        if d.endswith(f"/{kext}.kext/Contents/MacOS") or d.endswith(f"/{kext}.kext"):
            if kext in fs:
                return os.path.join(d, kext)
    return None

def parents(kext):
    out = set()
    for s in nm(kext, "-u"):
        if s.endswith("C2EPK11OSMetaClass"):
            m = re.match(r"__ZN(\d+)", s)
            out.add(s[m.end():m.end() + int(m.group(1))])
    return sorted(out)

tahoe, m27 = sys.argv[1], sys.argv[2]
provs = ["kernel", "IOGraphicsFamily", "IOAcceleratorFamily2", "IOSurface", "AppleGraphicsDeviceControl", "IOPCIFamily"]
s26 = {p: sizes(binary(tahoe, p)) for p in provs if binary(tahoe, p)}
s27 = {p: sizes(binary(m27, p)) for p in provs if binary(m27, p)}
bad = 0
for k in ("AppleIntelCFLGraphicsFramebuffer", "AppleIntelKBLGraphics"):
    print(f"== {k}: classi madri (grandezza dell'oggetto, Tahoe -> macOS 27)")
    for cls in parents(f"{tahoe}/System/Library/Extensions/{k}.kext/Contents/MacOS/{k}"):
        prov = next((p for p in s26 if cls in s26[p]), None)
        a = s26[prov].get(cls) if prov else None
        b = s27.get(prov, {}).get(cls) if prov else None
        flag = "uguale" if a is not None and a == b else ("DIVERSA" if a is not None and b is not None else "non letta")
        bad += flag != "uguale"
        print(f"   {cls:34s} {str(a):>6s} -> {str(b):>6s}  {flag}  ({prov})")
print("\nclassi madri diverse o non lette:", bad)
