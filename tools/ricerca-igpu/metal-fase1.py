#!/usr/bin/env python3
"""Metal, fase 1 (a tavolino): i pezzi Metal Intel di Tahoe si possono portare in macOS 27?

  metal-fase1.py --ipsw BIN --tahoe-sys DIR --tahoe-x86 DIR --m27 DIR --out DIR

  --tahoe-sys  i file di sistema di Tahoe estratti (almeno System/Library/Extensions)
  --tahoe-x86  la cryptex x86_64 di Tahoe (System/Library/dyld/dyld_shared_cache_x86_64h)
  --m27        la cryptex Rosetta di macOS 27.3 (System/Library/dyld/dyld_shared_cache_x86_64)
  --out        dove mettere i pezzi estratti (per la fase 2: il flusso li cifra, non si pubblicano)

Scrive solo testo: nomi di file, di librerie, di simboli e di metodi.
"""
import argparse, os, re, shutil, subprocess

A = None
DRIVER = "AppleIntelKBLGraphicsMTLDriver"
BUNDLES = ("AppleIntelKBLGraphicsMTLDriver.bundle", "AppleIntelGraphicsShared.bundle",
           "AppleIntelKBLGraphicsVADriver.bundle", "AppleIntelKBLGraphicsGLDriver.bundle")
# i metodi che macOS 27 ha tolto a _MTLRenderPipelineState / _MTLComputePipelineState (prova a tavolino)
GONE = re.compile(r"set(?:Vertex|Fragment|Tile|Object|Mesh)?GlobalConstants(?:Base|Size):")


def run(cmd, timeout=3600):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return r.returncode, r.stdout + ("\n" + r.stderr if r.stderr else "")
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, str(e)


def say(*a):
    print(*a, flush=True)


def cache(root):
    for n in ("dyld_shared_cache_x86_64h", "dyld_shared_cache_x86_64"):
        p = os.path.join(root, "System/Library/dyld", n)
        if os.path.exists(p):
            return p
    return None


def macho_kind(p):
    try:
        with open(p, "rb") as f:
            m = f.read(16)
    except OSError:
        return ""
    if m[:4] == b"\xcf\xfa\xed\xfe":
        ft = int.from_bytes(m[12:16], "little")
        return {2: "programma", 6: "libreria", 8: "bundle"}.get(ft, f"Mach-O tipo {ft}")
    if m[:4] in (b"\xca\xfe\xba\xbe", b"\xbe\xba\xfe\xca"):
        return "Mach-O universale"
    return ""


def bundles():
    say("== 1. I pacchetti Metal/GL/VA Intel nel sistema di Tahoe (System/Library/Extensions)")
    ext = os.path.join(A.tahoe_sys, "System/Library/Extensions")
    for b in BUNDLES:
        root = os.path.join(ext, b)
        if not os.path.isdir(root):
            say(f"  {b}: assente")
            continue
        say(f"  {b}:")
        for d, _, files in os.walk(root):
            for f in sorted(files):
                p = os.path.join(d, f)
                rel = os.path.relpath(p, ext)
                k = macho_kind(p)
                if k or f in ("Info.plist",) or rel.count("/") <= 3:
                    say(f"    {rel}  {os.path.getsize(p)} byte{('  [' + k + ']') if k else ''}")
        dest = os.path.join(A.out, "Extensions", b)
        shutil.copytree(root, dest, symlinks=True, dirs_exist_ok=True)
    exe = os.path.join(ext, "AppleIntelKBLGraphicsMTLDriver.bundle/Contents/MacOS", DRIVER)
    say(f"  eseguibile del driver Metal nel pacchetto: {'presente' if os.path.exists(exe) else 'assente (sta nella cache)'}")


def extract():
    say(f"\n== 2. {DRIVER} estratto dalla cache x86_64h di Tahoe")
    dsc = cache(A.tahoe_x86)
    if not dsc:
        say("  cache di Tahoe non trovata")
        return None
    work = os.path.join(A.out, "estratto")
    os.makedirs(work, exist_ok=True)
    rc, out = run([A.ipsw, "dyld", "extract", "--help"])
    flags = [f for f in ("--objc", "--stubs", "--slide") if f in out]
    say(f"  opzioni di ipsw dyld extract usate: {' '.join(flags) or '(nessuna)'}")
    rc, out = run([A.ipsw, "dyld", "extract", dsc, DRIVER, "--output", work] + flags)
    if rc:
        say("  estrazione con le opzioni non riuscita, riprovo senza:", out.strip().splitlines()[-1:] or "")
        rc, out = run([A.ipsw, "dyld", "extract", dsc, DRIVER, "--output", work])
    found = [os.path.join(d, f) for d, _, fs in os.walk(work) for f in fs if macho_kind(os.path.join(d, f))]
    if rc or not found:
        say("  estrazione non riuscita:", "\n    ".join(out.strip().splitlines()[-6:]))
        return None
    p = found[0]
    say(f"  {os.path.relpath(p, A.out)}: {os.path.getsize(p)} byte, {macho_kind(p)}")
    return p


def check_binary(p):
    say("\n== 3. Il file estratto: comandi di caricamento e librerie")
    rc, out = run(["llvm-objdump", "--macho", "--private-headers", p])
    cmds = re.findall(r"cmd (LC_\w+)", out)
    seen = {}
    for c in cmds:
        seen[c] = seen.get(c, 0) + 1
    say("  comandi:", ", ".join(f"{c}" + (f" x{n}" if n > 1 else "") for c, n in seen.items()))
    for need in ("LC_ID_DYLIB", "LC_SYMTAB", "LC_DYSYMTAB"):
        if need not in seen:
            say(f"  ATTENZIONE: manca {need}")
    if "LC_DYLD_INFO_ONLY" not in seen and "LC_DYLD_CHAINED_FIXUPS" not in seen and "LC_DYLD_EXPORTS_TRIE" not in seen:
        say("  ATTENZIONE: nessuna informazione di collegamento (DYLD_INFO o CHAINED_FIXUPS): dyld non saprebbe caricarlo")
    libs = re.findall(r"name (/\S+) \(offset", out)
    say(f"  librerie richieste ({len(libs)}):")
    m27 = cache(A.m27)
    rc, info = run([A.ipsw, "dyld", "info", "--dylibs", m27]) if m27 else (1, "")
    have = set(re.findall(r"(/(?:System|usr)/\S+)", info))
    missing = [l for l in libs if l not in have and not l.startswith("@")]
    for l in libs:
        say(f"    {l}{'' if l in have or l.startswith('@') else '   <- non nella cache x86_64 di macOS 27'}")
    say(f"  non trovate nella cache di macOS 27: {len(missing)}")
    rc, out = run(["llvm-objdump", "--macho", "--section-headers", p])
    secs = sorted(set(re.findall(r"(__objc_\w+|__text|__stubs|__auth_stubs|__got|__la_symbol_ptr)", out)))
    say("  sezioni utili:", ", ".join(secs))
    rc, nm = run(["llvm-nm", "-u", p])
    und = [l.split()[-1] for l in nm.splitlines() if l.strip()]
    say(f"  simboli importati: {len(und)}")


def gone_methods(p):
    say("\n== 4. I 12 metodi tolti in macOS 27 (set*GlobalConstantsBase:/Size:)")
    try:
        data = open(p, "rb").read()
    except OSError:
        data = b""
    names = sorted(set(m.decode() for m in re.findall(rb"set(?:Vertex|Fragment|Tile|Object|Mesh)?GlobalConstants(?:Base|Size):", data)))
    say(f"  nomi presenti nel file estratto: {len(names)}" + (": " + ", ".join(names) if names else ""))
    dsc = cache(A.tahoe_x86)
    hdr = os.path.join(A.out, "headers")
    rc, out = run([A.ipsw, "class-dump", dsc, DRIVER, "--headers", "--output", hdr])
    impl = {}
    for d, _, fs in os.walk(hdr):
        for f in fs:
            try:
                txt = open(os.path.join(d, f), errors="replace").read()
            except OSError:
                continue
            cls = re.findall(r"@interface (\w+)", txt)
            for m in GONE.findall(txt):
                impl.setdefault(m, set()).update(cls[:1])
    if impl:
        for m, cls in sorted(impl.items()):
            say(f"  {m} definito dal driver Intel in: {', '.join(sorted(cls))}")
        say("  -> il driver li fornisce da sé nelle sue classi: non servono alla classe madre di macOS 27")
    else:
        say("  il driver non definisce questi metodi" + ("; li nomina, quindi li chiama: serve un adattatore" if names else
            " e non li nomina: nessun problema"))
    shutil.rmtree(hdr, ignore_errors=True)


def metal_loader():
    say("\n== 5. Il Metal x86_64 di macOS 27 sa ancora caricare un driver esterno?")
    m27 = cache(A.m27)
    for s in ("MetalPluginName", "MetalPluginClassName", "/System/Library/Extensions/", "IOAccelerator"):
        rc, out = run([A.ipsw, "dyld", "str", m27, s], timeout=1800)
        imgs = sorted(set(re.findall(r"(/System/Library/(?:Private)?Frameworks/[\w.]+\.framework)", out)))
        say(f"  «{s}»: {'in ' + ', '.join(i.split('/')[-1] for i in imgs[:8]) if imgs else ('trovata' if s in out else 'non trovata')}")


def main():
    global A
    ap = argparse.ArgumentParser()
    for k in ("--ipsw", "--tahoe-sys", "--tahoe-x86", "--m27", "--out"):
        ap.add_argument(k, required=True)
    A = ap.parse_args()
    os.makedirs(A.out, exist_ok=True)
    bundles()
    p = extract()
    if p:
        check_binary(p)
        gone_methods(p)
    metal_loader()


main()
