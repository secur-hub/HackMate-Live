#!/usr/bin/env python3
"""Prova a tavolino, parte Metal: il driver Metal Intel di Tahoe (Coffee Lake / Kaby Lake: AppleIntelKBLGraphics...)
trova in macOS 27 quello che gli serve? Confronta il driver di Tahoe con le librerie x86_64 di macOS 27 (la cache
Rosetta, quella che usa Anathema). Scrive solo testo: nomi di file, di simboli, di classi e di metodi.

  analizza-metal.py --ipsw BIN --tahoe-sys DIR --tahoe-x86 DIR --m27 DIR --work DIR

  --tahoe-sys  i file di sistema di Tahoe estratti (almeno System/Library/Extensions)
  --tahoe-x86  la cryptex x86_64 di Tahoe (System/Library/dyld/dyld_shared_cache_x86_64*)
  --m27        la cryptex Rosetta di macOS 27.3 (System/Library/dyld/dyld_shared_cache_x86_64*)
"""
import argparse, json, os, plistlib, re, struct, subprocess, sys
from collections import defaultdict

A = None
MACHO = {b"\xcf\xfa\xed\xfe", b"\xca\xfe\xba\xbe", b"\xbe\xba\xfe\xca"}


def run(cmd, timeout=1800):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return r.returncode, r.stdout + (("\n" + r.stderr) if r.returncode else "")
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, str(e)


def say(*a):
    print(*a, flush=True)


def is_macho(p):
    try:
        with open(p, "rb") as f:
            return f.read(4) in MACHO
    except OSError:
        return False


def cache(root):
    """La cache x86_64 (in Tahoe per i processori dalla generazione Haswell si chiama dyld_shared_cache_x86_64h)."""
    for n in ("dyld_shared_cache_x86_64", "dyld_shared_cache_x86_64h"):
        p = os.path.join(root, "System/Library/dyld", n)
        if os.path.exists(p):
            return p
    return None


IMAGES = {}


def images(dsc):
    """Le immagini (percorsi) della cache."""
    if dsc in IMAGES:
        return IMAGES[dsc]
    rc, out = run([A.ipsw, "dyld", "info", "--dylibs", dsc])
    paths = sorted(set(re.findall(r"(/(?:System|usr)/[^\s]+)", out)))
    IMAGES[dsc] = paths
    return paths


def extract(dsc, image, tag):
    """Estrae un'immagine dalla cache in un file Mach-O e ne restituisce il percorso ("" se non riesce)."""
    out = os.path.join(A.work, tag, image.strip("/").replace("/", "_"))
    os.makedirs(out, exist_ok=True)
    found = [os.path.join(d, f) for d, _, fs in os.walk(out) for f in fs if is_macho(os.path.join(d, f))]
    if not found:
        for flags in (["--output", out], ["-o", out]):
            rc, log = run([A.ipsw, "dyld", "extract", dsc, image, *flags, "--force"])
            if rc != 0:
                rc, log = run([A.ipsw, "dyld", "extract", dsc, image, *flags])
            found = [os.path.join(d, f) for d, _, fs in os.walk(out) for f in fs if is_macho(os.path.join(d, f))]
            if found:
                break
        if not found:
            say(f"      (estrazione non riuscita di {image}: {log.strip().splitlines()[-1] if log.strip() else '?'})")
            return ""
    return found[0]


ARCH = {}


def arch(path):
    """L'architettura da leggere: x86_64 oppure x86_64h (in Tahoe le librerie della cache sono x86_64h)."""
    if path not in ARCH:
        ARCH[path] = "x86_64"
        for a in ("x86_64", "x86_64h"):
            rc, out = run(["llvm-objdump", "--macho", f"--arch={a}", "--private-headers", path])
            if rc == 0 and "cmd LC_" in out:
                ARCH[path] = a
                break
    return ARCH[path]


def nm(path, *flags):
    rc, out = run(["llvm-nm", f"--arch={arch(path)}", *flags, path])
    return out if rc == 0 else ""


def dylib_id(path):
    rc, out = run(["llvm-objdump", "--macho", f"--arch={arch(path)}", "--dylib-id", path])
    lines = [l.strip() for l in out.splitlines()[1:] if l.strip()]
    return lines[0] if lines else ""


def dylibs_used(path):
    """Le librerie che carica (senza il suo stesso nome, che per una libreria llvm-objdump elenca per primo)."""
    rc, out = run(["llvm-objdump", "--macho", f"--arch={arch(path)}", "--dylibs-used", path])
    own = dylib_id(path)
    return [x for x in (l.strip().split(" (")[0] for l in out.splitlines()[1:] if l.strip().startswith("/")) if x != own]


def reexports(path):
    rc, out = run(["llvm-objdump", "--macho", f"--arch={arch(path)}", "--private-headers", path])
    res, cur = [], None
    for line in out.splitlines():
        s = line.strip()
        if s.startswith("cmd "):
            cur = s.split()[1]
        elif s.startswith("name ") and cur == "LC_REEXPORT_DYLIB":
            res.append(s.split()[1])
    return res


EXPORTS = {}


def exports(dsc, image, tag, depth=0):
    """Simboli definiti da un'immagine della cache, comprese le librerie che ri-esporta (due livelli)."""
    key = (dsc, image)
    if key in EXPORTS:
        return EXPORTS[key]
    p = extract(dsc, image, tag)
    syms = set()
    if p:
        syms = set(nm(p, "-g", "--defined-only", "-j").split())
        if depth < 2:
            for r in reexports(p):
                syms |= exports(dsc, r, tag, depth + 1)
    EXPORTS[key] = syms
    return syms


def undefined_by_lib(path):
    """{libreria: [simboli]} dai simboli non definiti (nome della libreria dal two-level namespace)."""
    libs = defaultdict(list)
    for line in nm(path, "-u", "-m").splitlines():
        m = re.search(r"external (\S+)(?: \(from (\S+)\))?", line)
        if m:
            libs[m.group(2) or "?"].append(m.group(1))
    return libs


def lib_path(short, used):
    """Il percorso completo di una libreria dal suo nome breve (come lo stampa llvm-nm -m)."""
    for u in used:
        base = os.path.basename(u)
        if base == short or base.split(".")[0] == short or f"/{short}.framework/" in u:
            return u
    return None


SHOWN = set()


def class_dump(dsc, image, tag):
    """{classe: (superclasse, {metodi})} da ipsw class-dump (vuoto se non riesce)."""
    os.makedirs(os.path.join(A.work, tag), exist_ok=True)
    out_file = os.path.join(A.work, tag, "classdump_" + image.strip("/").replace("/", "_")[-150:] + ".h")
    if not os.path.exists(out_file):
        rc, text = run([A.ipsw, "class-dump", dsc, image]) if dsc else run([A.ipsw, "class-dump", image])
        if rc != 0 or "@interface" not in text:
            say(f"      (class-dump di {os.path.basename(image)}: rc={rc}, {text.strip().splitlines()[-1][:200] if text.strip() else 'nessun testo'})")
        with open(out_file, "w") as f:
            f.write(text if rc == 0 else "")
    text = open(out_file).read()
    if text and out_file not in SHOWN and len(SHOWN) < 2:
        SHOWN.add(out_file)
        sample = [l for l in text.splitlines() if l.strip()][:12]
        say("      (esempio di class-dump, " + os.path.basename(image) + "):")
        for l in sample:
            say("         | " + l[:160])
    res, cur = {}, None
    for line in text.splitlines():
        m = re.match(r"@interface (\w+)\s*:\s*(\w+)", line)
        if m:
            cur = m.group(1)
            res[cur] = (m.group(2), set())
            continue
        m = re.match(r"@interface (\w+)\b", line)
        if m:
            cur = m.group(1)
            res.setdefault(cur, ("", set()))
            continue
        if line.startswith("@end"):
            cur = None
            continue
        m = re.match(r"\s*([-+])\[(\w+)(?:\(\w*\))? ([^\]]+)\]", line)   # formato di ipsw: -[Classe metodo:]
        if m:
            owner = cur if cur in res and not line.lstrip().startswith(("-[" + m.group(2), "+[" + m.group(2))) else m.group(2)
            if owner == m.group(2) and owner not in res:
                res[owner] = ("", set())
            if owner in res:
                res[owner][1].add(m.group(1) + m.group(3).strip())
            continue
        m = re.search(r"(?:^|[\s*/])([-+])\s*\(([^)]*(?:\([^)]*\))?[^)]*)\)\s*([A-Za-z_][^;{]*)", line)
        if cur and m:
            rest = re.sub(r"\([^()]*(?:\([^()]*\)[^()]*)*\)", " ", m.group(3))   # via i tipi degli argomenti
            parts = re.findall(r"([A-Za-z_]\w*):", rest)
            sel = "".join(p + ":" for p in parts) if parts else rest.split()[0]
            res[cur][1].add(m.group(1) + sel)
    return res


def main():
    global A
    ap = argparse.ArgumentParser()
    for o in ("ipsw", "tahoe-sys", "tahoe-x86", "m27", "work"):
        ap.add_argument("--" + o, required=True)
    A = ap.parse_args()
    os.makedirs(A.work, exist_ok=True)
    d26, d27 = cache(A.tahoe_x86), cache(A.m27)
    say(f"cache x86_64 di Tahoe:   {'sì' if d26 else 'NON TROVATA'}")
    say(f"cache x86_64 di macOS 27: {'sì' if d27 else 'NON TROVATA'}")
    if not d27:
        sys.exit(2)

    # 1. cosa c'è di Intel (Kaby Lake / Coffee Lake) nei file di Tahoe e nella sua cache
    ext = os.path.join(A.tahoe_sys, "System/Library/Extensions")
    say("\n== 1. Driver grafici Intel KBL/CFL di Tahoe (file di sistema)")
    bundles = sorted(n for n in (os.listdir(ext) if os.path.isdir(ext) else []) if re.match(r"AppleIntel(KBL|CFL)Graphics|AppleIntelGraphicsShared", n))
    on_disk = {}
    for b in bundles:
        exe = []
        for d, _, fs in os.walk(os.path.join(ext, b)):
            for f in fs:
                p = os.path.join(d, f)
                if is_macho(p):
                    exe.append(p)
                    on_disk[os.path.relpath(p, A.tahoe_sys)] = p
        say(f"   {b}: {len(exe)} programmi Mach-O sul disco" + (f" ({', '.join(os.path.basename(e) for e in exe)})" if exe else ""))
    kbl = os.path.join(ext, "AppleIntelKBLGraphics.kext/Contents/Info.plist")
    if os.path.exists(kbl):
        for n, v in (plistlib.load(open(kbl, "rb")).get("IOKitPersonalities") or {}).items():
            keys = {k: v[k] for k in v if re.search(r"Metal|GL|Plugin|VA", k) and isinstance(v[k], (str, int))}
            if keys:
                say(f"   AppleIntelKBLGraphics.kext, personalità {n}: {keys}")
    in_cache = [i for i in images(d26) if re.search(r"AppleIntel(KBL|CFL)|AppleIntelGraphicsShared|libigc|IntelGraphics", i)] if d26 else []
    say(f"   immagini Intel nella cache di Tahoe: {len(in_cache)}")
    for i in in_cache:
        say(f"      {i}")

    # 2. i programmi da controllare: il driver Metal (e quello che carica) dal disco o dalla cache di Tahoe
    targets = {}
    for rel, p in on_disk.items():
        if re.search(r"MTLDriver|Shared|libigc|IGC", rel):
            targets["/" + rel] = p
    for i in in_cache:
        if re.search(r"MTLDriver|Shared|libigc|IGC", i) and i not in targets:
            p = extract(d26, i, "tahoe")
            if p:
                targets[i] = p
    say(f"\n== 2. Programmi del driver Metal Intel da controllare: {len(targets)}")
    for t in targets:
        say(f"   {t}")
    if not targets:
        say("   nessuno: il driver Metal Intel non è stato trovato in Tahoe")
        return

    imgs27 = set(images(d27))
    intel_own = set(targets) | set(in_cache)
    total_missing = 0
    for t, p in targets.items():
        say(f"\n== 3. {t}")
        used = dylibs_used(p)
        say(f"   librerie usate: {len(used)}")
        absent = [u for u in used if u not in imgs27 and u not in intel_own and not os.path.exists(os.path.join(A.m27, u.strip('/')))]
        for u in absent:
            say(f"   MANCA in macOS 27: {u}")
        by_lib = undefined_by_lib(p)
        missing = defaultdict(list)
        for short, syms in sorted(by_lib.items()):
            full = lib_path(short, used)
            if not full or full in intel_own:
                continue
            if full not in imgs27:
                missing[full] += syms
                continue
            have = exports(d27, full, "m27")
            for s in syms:
                if s not in have:
                    missing[full].append(s)
        n = sum(len(v) for v in missing.values())
        total_missing += n
        say(f"   simboli importati: {sum(len(v) for v in by_lib.values())}; mancanti in macOS 27: {n}")
        for lib, syms in sorted(missing.items(), key=lambda x: -len(x[1])):
            say(f"      {len(syms):4d} da {lib}")
            for s in syms[:25]:
                say(f"           {s}")
            if len(syms) > 25:
                say(f"           ... e altri {len(syms) - 25}")

    # 4. Objective-C: le classi di Metal, IOGPU... che il driver usa o da cui deriva hanno ancora i metodi di Tahoe?
    say("\n== 4. Classi Objective-C esterne usate dal driver (metodi in Tahoe -> macOS 27)")
    from_cache = set(in_cache)
    for t, p in targets.items():
        by_lib = undefined_by_lib(p)
        used = dylibs_used(p)
        ext_classes = sorted((s[len("_OBJC_CLASS_$_"):], lib) for lib, ss in by_lib.items() for s in ss
                             if s.startswith("_OBJC_CLASS_$_"))
        if not ext_classes:
            continue
        own = class_dump(d26, t, "tahoe") if t in from_cache else class_dump(None, p, "tahoe")
        supers = {sup for sup, _ in own.values()}
        say(f"   {os.path.basename(t)}: {len(own)} classi proprie, {len(ext_classes)} classi esterne")
        for cls, lib in ext_classes:
            full = lib_path(lib, used)
            if not full:
                say(f"      {cls}: libreria {lib} non trovata"); continue
            old, new = class_dump(d26, full, "tahoe"), class_dump(d27, full, "m27")
            def chain(d, c):
                ms, seen = set(), set()
                while c in d and c not in seen:
                    seen.add(c); ms |= d[c][1]; c = d[c][0]
                return ms
            a, b = chain(old, cls), chain(new, cls)
            role = "madre" if cls in supers else "usata"
            if not old or not new:
                say(f"      {cls} ({role}, {os.path.basename(full)}): class-dump non riuscito ({'Tahoe' if not old else 'macOS 27'})")
                continue
            gone, added = sorted(a - b), sorted(b - a)
            mark = "uguale" if not gone and not added else f"tolti {len(gone)}, aggiunti {len(added)}"
            say(f"      {cls} ({role}, {os.path.basename(full)}): {len(a)} -> {len(b)} metodi, {mark}")
            for m in gone[:15]:
                say(f"         - {m}")
            for m in added[:15]:
                say(f"         + {m}")
    say(f"\nRiepilogo: simboli mancanti in macOS 27 per il driver Metal Intel: {total_missing}")


if __name__ == "__main__":
    main()
