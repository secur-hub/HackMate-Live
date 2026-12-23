"""Per ogni driver di Tahoe: quali simboli importa e se il kernel e i driver di macOS 27 (x86_64) li definiscono."""
import os, subprocess, sys, json
from collections import defaultdict

def macho_files(root):
    """Il kernel e l'eseguibile di ogni .kext (struttura Contents/MacOS o piatta), plug-in compresi."""
    import plistlib
    yield os.path.join(root, "System/Library/Kernels/kernel")
    for d, dirs, _ in os.walk(root):
        if not d.endswith(".kext"):
            continue
        for info in (os.path.join(d, "Contents/Info.plist"), os.path.join(d, "Info.plist")):
            if os.path.isfile(info):
                try:
                    exe = plistlib.load(open(info, "rb")).get("CFBundleExecutable")
                except Exception:
                    exe = None
                if exe:
                    for cand in (os.path.join(d, "Contents/MacOS", exe), os.path.join(d, exe)):
                        if os.path.isfile(cand):
                            yield cand
                break

def nm(path, *flags):
    r = subprocess.run(["llvm-nm", "--arch=x86_64", "-j", *flags, path], capture_output=True, text=True)
    return set(r.stdout.split()) if r.returncode == 0 else None

def defined(root):
    where = {}
    for p in macho_files(root):
        syms = nm(p, "-g", "--defined-only")
        if syms is None:
            continue
        name = os.path.basename(os.path.dirname(p) if not "/Contents/MacOS/" in p else p.split("/Contents/MacOS/")[0]) \
            if "/Extensions/" in p else "kernel"
        for s in syms:
            where.setdefault(s, name)
    return where

def main():
    tahoe, m27, out = sys.argv[1], sys.argv[2], sys.argv[3]
    d26, d27 = defined(tahoe), defined(m27)
    report = {}
    # 4° argomento facoltativo: i driver da controllare, separati da virgole (predefiniti: i due Intel)
    kexts = sys.argv[4].split(",") if len(sys.argv) > 4 else ["AppleIntelCFLGraphicsFramebuffer", "AppleIntelKBLGraphics"]
    for k in kexts:
        binp = f"{tahoe}/System/Library/Extensions/{k}.kext/Contents/MacOS/{k}"
        und = nm(binp, "-u")
        missing = defaultdict(list)
        for s in sorted(und):
            if s not in d27:
                missing[d26.get(s, "?")].append(s)
        report[k] = {"importati": len(und), "mancanti": sum(len(v) for v in missing.values()),
                     "per_fornitore": {p: v for p, v in sorted(missing.items())}}
        print(f"{k}: importa {len(und)} simboli, ne mancano in macOS 27: {report[k]['mancanti']}")
        for p, v in sorted(missing.items(), key=lambda x: -len(x[1])):
            print(f"   {len(v):4d}  da {p}")
    json.dump(report, open(out, "w"), indent=1)


if __name__ == "__main__":
    main()
