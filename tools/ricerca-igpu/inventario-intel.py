#!/usr/bin/env python3
"""Inventario dello spazio utente grafico e video Intel di Tahoe 26.7.3 che servirebbe sotto macOS 27 (KBL/CFL, SKL
presentato come KBL, ICL): driver OpenGL, Metal, VA (decodifica video, VideoToolbox) e VAME (codifica),
AppleIntelGraphicsShared (compilatore degli shader) e le librerie che caricano.

Per ogni pezzo: dove sta l'eseguibile (file sul disco o solo nella cache delle librerie x86_64h di Tahoe), per quale
processore è compilato (x86_64 o x86_64h), da che cosa dipende (LC_LOAD_DYLIB e simili) e se quelle librerie e i
simboli usati ci sono in macOS 27 (cache x86_64 di Rosetta della copia, o file nel disco della copia). Le dipendenze
che in macOS 27 mancano si seguono a catena.

    inventario-intel.py --hao DIR --tahoe-sys DIR --tahoe-dyld DIR --m27-dyld DIR [--am BIN --disco IMMAGINE] --tmp DIR

  --hao         cartella release/host-tools/cache-dylib di hao (dsc.py e cache_dylib.py)
  --tahoe-sys   radice del volume di sistema di Tahoe estratto (almeno System/Library/Extensions)
  --tahoe-dyld  cartella con dyld_shared_cache_x86_64h (e x86_64) di Tahoe
  --m27-dyld    cartella con dyld_shared_cache_x86_64 di macOS 27 (dalla copia)
  --am, --disco anathema-media e l'immagine del disco della copia (con @pN): per leggere file del volume M27
  --tmp         cartella di lavoro (vi finiscono file di Apple: va cancellata, mai pubblicata)

Rapporto solo testo: nomi di file, di librerie e di simboli, architetture e numeri. Nessun codice di Apple.
"""
import argparse
import importlib.util
import os
import plistlib
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path

CPU_X86_64 = 0x01000007
SOTTO = {3: "x86_64", 8: "x86_64h"}
REQ = 0x80000000
DYLIB = {0xC: "", 0x18 | REQ: "debole", 0x1F | REQ: "ri-esportata", 0x23 | REQ: "verso l'alto", 0x20: "pigra"}
LC_ID_DYLIB, LC_RPATH, LC_CODE_SIGNATURE = 0xD, 0x1C | REQ, 0x1D
LC_DYLD_INFO, LC_DYLD_INFO_ONLY = 0x22, 0x22 | REQ
LC_EXPORTS_TRIE, LC_CHAINED_FIXUPS, LC_BUILD_VERSION = 0x33 | REQ, 0x34 | REQ, 0x32
TIPI = {1: "oggetto", 2: "programma", 6: "libreria", 8: "bundle"}

# i pacchetti dello spazio utente grafico e video Intel
PACCHETTO_INTEL = re.compile(r"^AppleIntel.*\.bundle$")
# le immagini Intel nelle cache
IMMAGINE_INTEL = re.compile(r"/AppleIntel[^/]*\.bundle/|/IntelGraphics|/libigd|/libigc|/libIG", re.I)
# le librerie di contorno (OpenGL, Metal, video) da confrontare tra Tahoe e macOS 27
CONTORNO = re.compile(
    r"/(OpenGL|GLEngine|libGL|libGLU|libGLImage|libGLProgrammability|libCVMSPluginSupport|libCoreVMClient|libGFXShared"
    r"|GPUSupport|libGPUSupport\w*|IOAccelerator|IOGPU|IOSurface|Metal|MTLCompiler|GPUCompiler|OpenCL|libCL\w*"
    r"|AppleGVA|AppleGVACore|VideoToolbox|MediaToolbox|AppleMetalOpenGLRenderer|AppleVPA|ParavirtualizedGraphics"
    r"|CoreVideo|IOPresentment|AppleGPUWrangler|GPUWrangler|AppleGraphicsControl)(\.dylib)?$")
# le parole da cercare nel testo delle librerie di contorno (solo nomi: chiavi di IOKit, nomi di pacchetti)
PAROLE = re.compile(rb"AppleIntel[A-Za-z0-9_]+|IOGLBundleName|IOGLESBundleName|IOVARendererID|IOVARendererSubID"
                    rb"|IOGVA[A-Za-z0-9_]+|MetalPluginName|MetalPluginClassName|MetalStatisticsName"
                    rb"|AppleMetalOpenGLRenderer|[A-Za-z0-9_]*VADriver[A-Za-z0-9_]*|[A-Za-z0-9_]*VAME[A-Za-z0-9_]*"
                    rb"|AppleGVA[A-Za-z0-9_]*|IOVA[A-Z][A-Za-z0-9_]*|IOAVD[A-Za-z0-9_]*|AppleAVD[A-Za-z0-9_]*|IODVDBundleName")
# le chiavi da cercare in tutte le immagini delle cache: chi porta ai pezzi Intel
CHIAVI_CACHE = (b"IODVDBundleName", b"IOVARendererID", b"IOGLBundleName", b"MetalPluginName", b"VADriver", b"VAME",
                b"IOGVACodec", b"AppleIntel")
# i nomi (di file, pacchetti, chiavi) dentro i pezzi Intel: chi caricano a mano (dlopen, CFBundle)
NOMI = re.compile(rb"[A-Za-z0-9_+-]+(?:\.[A-Za-z0-9_+-]+)*\.(?:bundle|dylib|framework|plugin|kext|xpc)(?![A-Za-z0-9])"
                  rb"|AppleIntel[A-Za-z0-9_]+|IO[A-Z][A-Za-z]*(?:BundleName|RendererID|RendererSubID)|IOGVA[A-Za-z0-9_]+")
CHIAVI_KEXT = re.compile(r"GL|Metal|VA|GVA|VAME|CL|Bundle|Plugin|Renderer|Codec|Encode|Decode|HEVC|AVC|Video|Media", re.I)


def say(*a):
    print(*a, flush=True)


def uleb(d, i):
    v = s = 0
    while True:
        b = d[i]; i += 1
        v |= (b & 0x7F) << s; s += 7
        if not b & 0x80:
            return v, i


def sleb(d, i):
    v = s = 0
    while True:
        b = d[i]; i += 1
        v |= (b & 0x7F) << s; s += 7
        if not b & 0x80:
            if b & 0x40:
                v -= 1 << s
            return v, i


def cstr(d, i):
    j = d.index(b"\0", i)
    return d[i:j].decode("utf-8", "replace"), j + 1


def fette(d):
    """(cputype, sottotipo completo, byte) per ogni parte Mach-O a 64 bit; anche dei contenitori universali."""
    m = d[:4]
    if m in (b"\xca\xfe\xba\xbe", b"\xca\xfe\xba\xbf"):
        n = struct.unpack(">I", d[4:8])[0]
        if n > 40:  # un file Java, non un Mach-O universale
            return
        largo = m == b"\xca\xfe\xba\xbf"
        for i in range(n):
            if largo:
                t, s, o, k = struct.unpack(">IIQQ", d[8 + 32 * i:8 + 32 * i + 24])
            else:
                t, s, o, k = struct.unpack(">IIII", d[8 + 20 * i:8 + 20 * i + 16])
            yield t, s, d[o:o + k]
    elif m == b"\xcf\xfa\xed\xfe":
        t, s = struct.unpack_from("<II", d, 4)
        yield t, s, d


def nome_arch(t, s):
    if t == CPU_X86_64:
        return SOTTO.get(s & 0xFFFFFF, f"x86_64 sottotipo {s & 0xFFFFFF}")
    if t == 0x0100000C:
        return {0: "arm64", 1: "arm64v8", 2: "arm64e"}.get(s & 0xFFFFFF, f"arm64 sottotipo {s & 0xFFFFFF}")
    return f"cpu {t:#x}"


class MachO:
    """Un Mach-O a 64 bit sul disco (una parte): comandi, dipendenze, simboli importati ed esportati."""

    def __init__(self, d):
        self.d = d
        _, self.cpu, self.sotto, self.tipo, ncmds, _, self.flags, _ = struct.unpack_from("<IIIIIIII", d, 0)
        self.dylibs, self.rpaths, self.id, self.build, self.firma = [], [], None, None, "nessuna"
        self.cmds = []
        off = 32
        for _ in range(ncmds):
            cmd, size = struct.unpack_from("<II", d, off)
            body = d[off:off + size]
            self.cmds.append((cmd, body))
            if cmd in DYLIB:
                o = struct.unpack_from("<I", body, 8)[0]
                self.dylibs.append((cmd, body[o:].split(b"\0")[0].decode()))
            elif cmd == LC_ID_DYLIB:
                o = struct.unpack_from("<I", body, 8)[0]
                self.id = body[o:].split(b"\0")[0].decode()
            elif cmd == LC_RPATH:
                o = struct.unpack_from("<I", body, 8)[0]
                self.rpaths.append(body[o:].split(b"\0")[0].decode())
            elif cmd == LC_BUILD_VERSION:
                piatt, minos, sdk = struct.unpack_from("<III", body, 8)
                v = lambda x: f"{x >> 16}.{(x >> 8) & 0xFF}" + (f".{x & 0xFF}" if x & 0xFF else "")
                self.build = f"piattaforma {piatt}, minimo {v(minos)}, sdk {v(sdk)}"
            elif cmd == LC_CODE_SIGNATURE:
                o, k = struct.unpack_from("<II", body, 8)
                blob = d[o:o + k]
                self.firma = "Apple (con certificato)" if b"\xfa\xde\x0b\x01" in blob and b"Apple" in blob else "ad hoc"
            off += size

    def comando(self, c):
        return next((b for k, b in self.cmds if k == c), None)

    def importati(self):
        """[(ordinale della libreria, nome)] dai chained fixups o dalle tabelle bind/lazy-bind di LC_DYLD_INFO."""
        out = set()
        cf = self.comando(LC_CHAINED_FIXUPS)
        if cf:
            o, _ = struct.unpack_from("<II", cf, 8)
            _, _, imp_off, sym_off, n, fmt, _ = struct.unpack_from("<7I", self.d, o)
            base, symb = o + imp_off, o + sym_off
            for i in range(n):
                if fmt == 1:
                    v = struct.unpack_from("<I", self.d, base + 4 * i)[0]
                    lib, nome = v & 0xFF, v >> 9
                    lib = lib - 256 if lib >= 0xF0 else lib
                elif fmt == 2:
                    v = struct.unpack_from("<I", self.d, base + 8 * i)[0]
                    lib, nome = v & 0xFF, v >> 9
                    lib = lib - 256 if lib >= 0xF0 else lib
                else:
                    v = struct.unpack_from("<Q", self.d, base + 16 * i)[0]
                    lib, nome = v & 0xFFFF, v >> 32
                    lib = lib - 65536 if lib >= 0xFFF0 else lib
                out.add((lib, cstr(self.d, symb + nome)[0]))
            return sorted(out)
        di = self.comando(LC_DYLD_INFO_ONLY) or self.comando(LC_DYLD_INFO)
        if not di:
            return []
        for co, pigra in ((16, False), (32, True)):
            off, size = struct.unpack_from("<II", di, co)
            i, fine, lib, nome = off, off + size, 0, ""
            while i < fine:
                b = self.d[i]; i += 1
                op, imm = b & 0xF0, b & 0x0F
                if op == 0x00:
                    if not pigra:
                        break
                elif op == 0x10:
                    lib = imm
                elif op == 0x20:
                    lib, i = uleb(self.d, i)
                elif op == 0x30:
                    lib = imm - 16 if imm else 0
                elif op == 0x40:
                    nome, i = cstr(self.d, i)
                elif op in (0x50, 0x90, 0xB0):
                    if op != 0x50:
                        out.add((lib, nome))
                elif op == 0x60:
                    _, i = sleb(self.d, i)
                elif op in (0x70, 0x80):
                    _, i = uleb(self.d, i)
                elif op == 0xA0:
                    out.add((lib, nome)); _, i = uleb(self.d, i)
                elif op == 0xC0:
                    out.add((lib, nome)); _, i = uleb(self.d, i); _, i = uleb(self.d, i)
                elif op == 0xD0:
                    if imm == 0:
                        _, i = uleb(self.d, i)
                    else:
                        out.add((lib, nome))
                else:
                    break
        return sorted(out)

    def esportati(self, dsc):
        b = self.comando(LC_EXPORTS_TRIE)
        if b:
            o, k = struct.unpack_from("<II", b, 8)
        else:
            b = self.comando(LC_DYLD_INFO_ONLY) or self.comando(LC_DYLD_INFO)
            o, k = struct.unpack_from("<II", b, 40) if b else (0, 0)
        return set(dsc.parse_trie(self.d[o:o + k])) if k else set()


def varianti(p):
    """Lo stesso percorso scritto nei modi in cui lo può avere una cache (Versions/Current, A, corto)."""
    out = [p, p.replace("/Versions/Current/", "/Versions/A/")]
    m = re.match(r"(.*/([^/]+)\.framework)/([^/]+)$", p)
    if m and m[2] == m[3]:
        out.append(f"{m[1]}/Versions/A/{m[3]}")
    m = re.match(r"(.*/([^/]+)\.framework)/Versions/[^/]+/([^/]+)$", p)
    if m and m[2] == m[3]:
        out.append(f"{m[1]}/{m[3]}")
    return list(dict.fromkeys(out))


class Cache:
    def __init__(self, dsc, cartella, arch):
        self.arch, self.ok = arch, False
        self.c, self.percorsi = None, {}
        if (Path(cartella) / f"dyld_shared_cache_{arch}").is_file():
            self.c = dsc.Cache(cartella, arch)
            self.percorsi = {p: a for a, p in self.c.image_list}
            self.ok = True

    def trova(self, p):
        if not self.ok:
            return None
        return next((v for v in varianti(p) if v in self.percorsi), None)


class Esportazioni:
    """I simboli che una libreria di una cache offre, comprese le ri-esportate (come metal-taglio.py)."""

    def __init__(self, dsc, cache):
        self.dsc, self.cache, self.memo = dsc, cache, {}

    def di(self, p, visti=None):
        p = self.cache.trova(p) or p
        if p in self.memo:
            return self.memo[p]
        visti = visti or set()
        if p in visti or not self.cache.ok:
            return set()
        visti.add(p)
        try:
            img = self.cache.c.image(p)
        except LookupError:
            self.memo[p] = None
            return None
        nomi = set(img.exports())
        for cmd, figlio in img.dylibs:
            if cmd == self.dsc.LC_REEXPORT_DYLIB:
                nomi |= self.di(figlio, visti) or set()
        self.memo[p] = nomi
        return nomi


class Disco27:
    """File del volume M27 della copia, letti con anathema-media apfs-edit."""

    def __init__(self, am, disco, tmp):
        self.am, self.disco, self.tmp, self.memo = am, disco, Path(tmp) / "m27", {}
        self.tmp.mkdir(parents=True, exist_ok=True)
        self.ok = bool(am and disco)

    def prendi(self, p):
        if not self.ok:
            return None
        if p in self.memo:
            return self.memo[p]
        f = self.tmp / re.sub(r"[^A-Za-z0-9._-]", "_", p)
        r = subprocess.run([self.am, "apfs-edit", self.disco, "--volume", "M27", "get", p, "--out", str(f)],
                           capture_output=True, text=True, timeout=600)
        d = f.read_bytes() if r.returncode == 0 and f.is_file() else None
        if f.exists():
            f.unlink()
        self.memo[p] = d
        return d

    def ls(self, p):
        if not self.ok:
            return None
        r = subprocess.run([self.am, "apfs-edit", self.disco, "--volume", "M27", "ls", p],
                           capture_output=True, text=True, timeout=600)
        if r.returncode:
            return None
        return [l.split(None, 2)[2] for l in r.stdout.splitlines() if len(l.split(None, 2)) == 3]


def archs(d):
    return [nome_arch(t, s) for t, s, _ in fette(d)] if d else []


def x86(d, preferito=3):
    """La parte x86_64 di un file (quella che il dyld di macOS 27 sceglierebbe), altrimenti la x86_64h."""
    parti = [(s & 0xFFFFFF, p) for t, s, p in fette(d) if t == CPU_X86_64 and p[:4] == b"\xcf\xfa\xed\xfe"]
    for s, p in sorted(parti, key=lambda x: x[0] != preferito):
        return s, p
    return None, None


class Inventario:
    def __init__(self, A):
        self.A = A
        sys.path.insert(0, A.hao)
        spec = importlib.util.spec_from_file_location("cache_dylib", Path(A.hao) / "cache_dylib.py")
        self.cd = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.cd)
        self.dsc = sys.modules["dsc"]
        self.tsys = Path(A.tahoe_sys)
        self.th = Cache(self.dsc, A.tahoe_dyld, "x86_64h")
        self.t64 = Cache(self.dsc, A.tahoe_dyld, "x86_64")
        self.m27 = Cache(self.dsc, A.m27_dyld, "x86_64")
        self.m27h = Cache(self.dsc, A.m27_dyld, "x86_64h")
        self.esp27 = Esportazioni(self.dsc, self.m27)
        self.disco = Disco27(A.am, A.disco, A.tmp)
        self.tmp = Path(A.tmp)
        self.tmp.mkdir(parents=True, exist_ok=True)
        self.pezzi = {}      # percorso -> dati del pezzo
        self.coda = []
        self.stato27 = {}

    # --- dove sta un percorso ---------------------------------------------------------------------------------
    def file_tahoe(self, p):
        f = self.tsys / p.lstrip("/")
        for _ in range(8):
            if f.is_symlink():
                t = os.readlink(f)
                f = (self.tsys / t.lstrip("/")) if t.startswith("/") else (f.parent / t)
            else:
                break
        return f if f.is_file() else None

    def dove_tahoe(self, p):
        out = []
        if self.file_tahoe(p):
            out.append("disco")
        if self.t64.trova(p):
            out.append("cache x86_64")
        if self.th.trova(p):
            out.append("cache x86_64h")
        return out

    def in27(self, p):
        """('cache', percorso) | ('disco', archs, dati) | ('manca',)"""
        if p in self.stato27:
            return self.stato27[p]
        q = self.m27.trova(p)
        if q:
            r = ("cache", q)
        elif self.m27h.trova(p):
            r = ("cache x86_64h", self.m27h.trova(p))
        else:
            d = None
            for v in varianti(p):
                d = self.disco.prendi(v)
                if d:
                    break
            r = ("disco", archs(d), d) if d else ("manca",) if self.disco.ok else ("?",)
        self.stato27[p] = r
        return r

    def testo27(self, p):
        s = self.in27(p)
        if s[0] == "cache":
            return "nel 27 (cache x86_64)"
        if s[0] == "cache x86_64h":
            return "nel 27 (solo cache x86_64h!)"
        if s[0] == "disco":
            a = s[1]
            return "nel 27 sul disco (" + (", ".join(a) or "non Mach-O") + ")" + \
                ("" if "x86_64" in a else ": NESSUNA parte x86_64, per un processo x86_64 è come se mancasse")
        if s[0] == "manca":
            return "MANCA nel 27"
        return "nel 27: non controllato (disco della copia non dato)"

    def utile27(self, p):
        s = self.in27(p)
        return s[0] == "cache" or (s[0] == "disco" and "x86_64" in s[1])

    def risolvi(self, dep, dove, rpaths):
        """Percorso assoluto di una dipendenza (@rpath, @loader_path) vista da DOVE (percorso del pezzo)."""
        base = os.path.dirname(dove)
        if dep.startswith("@loader_path/"):
            return [os.path.normpath(os.path.join(base, dep[13:]))]
        if dep.startswith("@executable_path/"):
            return [dep]
        if dep.startswith("@rpath/"):
            out = []
            for r in rpaths:
                r = r.replace("@loader_path", base) if r.startswith("@loader_path") else r
                out.append(os.path.normpath(os.path.join(r, dep[7:])))
            out.append(os.path.normpath(os.path.join(base, dep[7:])))
            return out
        return [dep]

    # --- i pezzi -----------------------------------------------------------------------------------------------
    def aggiungi(self, p, motivo):
        if p not in self.pezzi and p not in self.coda:
            self.coda.append(p)
            self.pezzi[p] = {"motivo": motivo}

    def esamina(self, p):
        z = self.pezzi[p]
        z["tahoe"] = self.dove_tahoe(p)
        z["dipendenze"], z["mancanti"], z["simboli_mancanti"] = [], [], 0
        f = self.file_tahoe(p)
        usati = {}
        if f:
            d = f.read_bytes()
            z["archs"] = archs(d)
            s, part = x86(d)
            if part is None:
                z["nota"] = "nessuna parte x86_64"
                return
            m = MachO(part)
            z["tipo"], z["build"], z["firma"] = TIPI.get(m.tipo, m.tipo), m.build, m.firma
            z["dimensione"] = len(d)
            deps = m.dylibs
            for ordn, nome in m.importati():
                if 1 <= ordn <= len(deps):
                    usati.setdefault(deps[ordn - 1][1], set()).add(nome)
                else:
                    usati.setdefault({0: "(se stesso)", -1: "(programma principale)", -2: "(ricerca piatta)",
                                      -3: "(debole)"}.get(ordn, f"(ordinale {ordn})"), set()).add(nome)
            rpaths = m.rpaths
        else:
            cache = self.th if self.th.trova(p) else self.t64
            q = cache.trova(p)
            if not q:
                z["nota"] = "non trovato né sul disco di Tahoe estratto né nelle sue cache"
                return
            img = cache.c.image(q)
            z["archs"] = [f"{nome_arch(img.cputype, img.subtype)} (nella cache {cache.arch})"]
            z["tipo"] = TIPI.get(img.filetype, img.filetype)
            deps = img.dylibs
            rpaths = []
            out = self.tmp / "taglio.dylib"
            try:
                rec = self.cd.extract(self.A.tahoe_dyld, cache.arch, q, str(out))
                st = rec["stats"]
                z["taglio"] = (f"ricostruibile con hao ({out.stat().st_size} byte, esce x86_64; "
                               + ", ".join(f"{k} {v}" for k, v in sorted(st.items()) if isinstance(v, int)) + ")")
                usati = {k: set(v) for k, v in rec["binds"].items()}
            except Exception as e:  # noqa: BLE001
                z["taglio"] = f"NON ricostruibile con hao: {type(e).__name__}: {str(e)[:200]}"
            finally:
                if out.exists():
                    out.unlink()
        for cmd, dep in deps:
            cand = self.risolvi(dep, p, rpaths)
            vero = next((c for c in cand if self.dove_tahoe(c) or self.utile27(c)), cand[0])
            simboli = usati.get(dep, set()) | usati.get(vero, set())
            riga = {"dep": dep, "vero": vero, "tipo": DYLIB[cmd] if cmd in DYLIB else "", "n": len(simboli),
                    "tahoe": self.dove_tahoe(vero), "27": self.testo27(vero), "mancano": []}
            if self.utile27(vero):
                s = self.in27(vero)
                if s[0] == "cache":
                    offerti = self.esp27.di(s[1]) or set()
                else:
                    _, part = x86(s[2])
                    offerti = MachO(part).esportati(self.dsc) if part else set()
                riga["mancano"] = sorted(x for x in simboli if x not in offerti)
                z["simboli_mancanti"] += len(riga["mancano"])
            else:
                if riga["tipo"] != "debole":
                    z["mancanti"].append(vero)
                if riga["tahoe"]:
                    self.aggiungi(vero, f"dipendenza di {os.path.basename(p)} che nel 27 non c'è")
            z["dipendenze"].append(riga)
        for k in ("(ricerca piatta)", "(programma principale)"):
            if k in usati:
                z.setdefault("altri", []).append(f"{k}: {len(usati[k])} simboli")

    def scrivi(self, p):
        z = self.pezzi[p]
        say(f"\n  -- {p}")
        say(f"     perché: {z['motivo']}")
        say(f"     in Tahoe: {', '.join(z.get('tahoe') or ['non trovato'])}; architetture: {', '.join(z.get('archs') or ['-'])}")
        for k, t in (("tipo", "tipo"), ("build", "compilato per"), ("firma", "firma"), ("taglio", "taglio"),
                     ("nota", "nota")):
            if z.get(k):
                say(f"     {t}: {z[k]}")
        say(f"     in macOS 27: {self.testo27(p)}")
        for r in z.get("dipendenze", []):
            via = f" (= {r['vero']})" if r["vero"] != r["dep"] else ""
            tipo = f" [{r['tipo']}]" if r["tipo"] else ""
            t = "/".join(r["tahoe"]) or "-"
            say(f"       dipende da {r['dep']}{via}{tipo}: simboli usati {r['n']}; Tahoe {t}; {r['27']}"
                + (f"; simboli mancanti nel 27: {len(r['mancano'])}" if r["mancano"] else ""))
            for x in r["mancano"][:20]:
                say(f"         manca: {x}")
            if len(r["mancano"]) > 20:
                say(f"         ... e altri {len(r['mancano']) - 20}")
        for x in z.get("altri", []):
            say(f"       {x}")

    # --- sezioni del rapporto ----------------------------------------------------------------------------------
    def cache(self):
        say("== 1. Cache delle librerie")
        for nome, c in (("Tahoe x86_64h", self.th), ("Tahoe x86_64", self.t64), ("macOS 27 x86_64", self.m27),
                        ("macOS 27 x86_64h", self.m27h)):
            say(f"  {nome}: " + (f"{len(c.percorsi)} immagini" if c.ok else "assente"))
        if not (self.th.ok and self.t64.ok):
            return
        solo_h = sorted(set(self.th.percorsi) - set(self.t64.percorsi))
        solo_64 = sorted(set(self.t64.percorsi) - set(self.th.percorsi))
        say(f"\n== 2. Immagini che in Tahoe stanno SOLO nella cache x86_64h: {len(solo_h)}"
            f" (solo nella x86_64: {len(solo_64)})")
        for p in solo_h[:400]:
            say(f"  {p}  -> {self.testo27(p)}")
        if len(solo_h) > 400:
            say(f"  ... e altre {len(solo_h) - 400}")
        for p in solo_64[:60]:
            say(f"  (solo x86_64) {p}")

    def kext(self):
        say("\n== 3. Kext grafici Intel di Tahoe: chiavi che scelgono i pezzi dello spazio utente")
        ext = self.tsys / "System/Library/Extensions"
        for k in sorted(ext.glob("AppleIntel*Graphics*.kext")) + sorted(ext.glob("AppleIntel*VA*.kext")):
            pl = k / "Contents/Info.plist"
            if not pl.is_file():
                continue
            try:
                info = plistlib.loads(pl.read_bytes())
            except Exception as e:  # noqa: BLE001
                say(f"  {k.name}: Info.plist illeggibile ({type(e).__name__})")
                continue
            trovati = {}
            for nome, pers in (info.get("IOKitPersonalities") or {}).items():
                for chiave, val in pers.items():
                    if CHIAVI_KEXT.search(chiave) and isinstance(val, (str, int, bool)) and chiave not in (
                            "CFBundleIdentifier", "IOClass", "IOProviderClass", "IOMatchCategory"):
                        trovati.setdefault(f"{chiave} = {val}", set()).add(nome)
            say(f"  {k.name}: " + ("nessuna chiave" if not trovati else ""))
            for t, pers in sorted(trovati.items()):
                say(f"    {t}  ({len(pers)} personalità)")

    def pacchetti(self):
        say("\n== 4. Pacchetti Intel dello spazio utente in Tahoe (System/Library/Extensions)")
        ext = self.tsys / "System/Library/Extensions"
        for b in sorted(x for x in ext.iterdir() if PACCHETTO_INTEL.match(x.name)):
            info = {}
            pl = b / "Contents/Info.plist"
            if pl.is_file():
                try:
                    info = plistlib.loads(pl.read_bytes())
                except Exception:  # noqa: BLE001
                    pass
            exe = info.get("CFBundleExecutable", "?")
            rel = f"/System/Library/Extensions/{b.name}/Contents/MacOS/{exe}"
            dove = self.dove_tahoe(rel) if exe != "?" else []
            say(f"  {b.name}: eseguibile {exe} -> {', '.join(dove) or 'non trovato'}; "
                f"id {info.get('CFBundleIdentifier', '?')}, versione {info.get('CFBundleShortVersionString', '?')}")
            if exe != "?" and dove:
                self.aggiungi(rel, f"eseguibile del pacchetto {b.name}")
            for f in sorted(b.rglob("*")):
                if f.is_file() and not f.is_symlink():
                    d = f.read_bytes()[:8]
                    if d[:4] in (b"\xca\xfe\xba\xbe", b"\xca\xfe\xba\xbf", b"\xcf\xfa\xed\xfe"):
                        r = "/" + str(f.relative_to(self.tsys))
                        if r != rel:
                            say(f"    altro Mach-O: {f.relative_to(b)}")
                            self.aggiungi(r, f"file Mach-O del pacchetto {b.name}")
                    elif f.suffix in (".split", ".bc", ".metallib", ".bin", ".a"):
                        say(f"    dato: {f.relative_to(b)} ({f.stat().st_size} byte)")
        for c in (self.th, self.t64):
            for p in sorted(c.percorsi):
                if IMMAGINE_INTEL.search(p):
                    self.aggiungi(p, f"immagine Intel nella cache {c.arch} di Tahoe")

    def contorno(self):
        say("\n== 6. Librerie di contorno (OpenGL, Metal, video): Tahoe x86_64h | Tahoe x86_64 | macOS 27 x86_64")
        tutti = sorted({p for c in (self.th, self.t64, self.m27) for p in c.percorsi if CONTORNO.search(p)})
        for p in tutti:
            v = lambda c: "sì" if c.trova(p) else "no"
            say(f"  {p}: {v(self.th)} | {v(self.t64)} | {v(self.m27)}")
        say("\n== 7. Parole nelle librerie di contorno (nomi di pacchetti e chiavi di IOKit che cercano)")
        cerca = re.compile(r"/(AppleGVA|AppleGVACore|GLEngine|OpenGL|libGPUSupportMercury\.dylib|VideoToolbox|MediaToolbox"
                           r"|IOAccelerator|Metal|AppleMetalOpenGLRenderer|libCVMSPluginSupport\.dylib|libGFXShared\.dylib)$")
        for nome, c in (("Tahoe x86_64h", self.th), ("macOS 27 x86_64", self.m27)):
            if not c.ok:
                continue
            for p in sorted(x for x in c.percorsi if cerca.search(x)):
                img = c.c.image(p)
                parole = set()
                for seg in img.segments:
                    if seg.name == "__TEXT":
                        try:
                            parole |= {m.decode() for m in PAROLE.findall(c.c.read(seg.vmaddr, seg.vmsize))}
                        except Exception as e:  # noqa: BLE001
                            parole.add(f"(lettura non riuscita: {type(e).__name__})")
                say(f"  [{nome}] {p}: {len(parole)} parole" + (": " + ", ".join(sorted(parole)[:60]) if parole else ""))

    def disco27(self):
        say("\n== 8. Disco della copia di macOS 27 (volume M27)")
        if not self.disco.ok:
            say("  non dato")
            return
        rx = re.compile(r"Intel|GL|MTL|Metal|VA|GVA|Renderer|AVD|Video|Graphics|GPU|Paravirt", re.I)
        for cart in ("/System/Library/Extensions", "/System/Library/Video/Plug-Ins",
                     "/System/Library/Frameworks/OpenGL.framework/Versions/A/Resources",
                     "/System/Library/Frameworks/OpenGL.framework/Versions/A/Libraries",
                     "/System/Library/PrivateFrameworks/AppleGVA.framework/Versions/A",
                     "/System/Library/Frameworks/VideoToolbox.framework/Versions/A/XPCServices"):
            nomi = self.disco.ls(cart)
            if nomi is None:
                say(f"  {cart}: assente o illeggibile")
                continue
            scelti = [n for n in nomi if cart != "/System/Library/Extensions" or (rx.search(n) and not n.endswith(".kext"))]
            say(f"  {cart}: {len(nomi)} voci" + (", tra cui: " + ", ".join(sorted(scelti)[:80]) if scelti else ""))
        say("  eseguibili di contorno nel disco del 27 (architetture):")
        for p in ("/System/Library/Extensions/AppleMetalOpenGLRenderer.bundle/Contents/MacOS/AppleMetalOpenGLRenderer",
                  "/System/Library/Frameworks/OpenGL.framework/Versions/A/Resources/GLEngine.bundle/GLEngine",
                  "/System/Library/Frameworks/VideoToolbox.framework/Versions/A/XPCServices/VTDecoderXPCService.xpc/Contents/MacOS/VTDecoderXPCService",
                  "/System/Library/Frameworks/VideoToolbox.framework/Versions/A/XPCServices/VTEncoderXPCService.xpc/Contents/MacOS/VTEncoderXPCService",
                  "/System/Library/Frameworks/Metal.framework/Versions/A/XPCServices/MTLCompilerService.xpc/Contents/MacOS/MTLCompilerService"):
            say(f"    {p}: {self.testo27(p)}")

    def esegui(self):
        self.cache()
        self.kext()
        self.pacchetti()
        say("\n== 5. Pezzi, uno per uno (dipendenze seguite a catena quando nel 27 mancano)")
        i = 0
        while i < len(self.coda):
            p = self.coda[i]; i += 1
            try:
                self.esamina(p)
            except Exception as e:  # noqa: BLE001
                self.pezzi[p]["nota"] = f"esame non riuscito: {type(e).__name__}: {str(e)[:200]}"
            self.scrivi(p)
        self.contorno()
        self.disco27()
        self.riassunto()
        for f in (self.kext_me, self.nomi_pezzi, self.plugin_video, self.chi_cerca):
            try:
                f()
            except Exception as e:  # noqa: BLE001
                say(f"  sezione non riuscita: {type(e).__name__}: {str(e)[:300]}")

    def kext_me(self):
        """I servizi del kernel che VAME apre per nome (AppleIntelMEClientController, AppleIntelMEVA): chi li dà."""
        say("\n== 13. Kext della ME Intel (li cerca VAME) e altri kext Intel non grafici: Tahoe e macOS 27")
        rx = re.compile(r"ME|HECI|PAVP|HDCP|Intel", re.I)
        ext = self.tsys / "System/Library/Extensions"
        for k in sorted(x for x in ext.iterdir() if x.name.endswith(".kext") and rx.search(x.name)
                        and "Graphics" not in x.name):
            info = {}
            pl = k / "Contents/Info.plist"
            try:
                info = plistlib.loads(pl.read_bytes()) if pl.is_file() else {}
            except Exception:  # noqa: BLE001
                pass
            exe = info.get("CFBundleExecutable")
            f = self.file_tahoe(f"/System/Library/Extensions/{k.name}/Contents/MacOS/{exe}") if exe else None
            classi = sorted({f"{v.get('IOClass')}<{v.get('IOProviderClass')}" + (f" {v.get('IOPCIMatch') or v.get('IOPCIPrimaryMatch') or v.get('IONameMatch') or ''}")
                             for v in (info.get("IOKitPersonalities") or {}).values() if isinstance(v, dict)})
            say(f"  [Tahoe] {k.name}: eseguibile " + (", ".join(archs(f.read_bytes())) if f else "assente")
                + ("; " + "; ".join(str(c) for c in classi[:6]) if classi else ""))
        if self.disco.ok:
            nomi = [n for n in (self.disco.ls("/System/Library/Extensions") or []) if n.endswith(".kext") and rx.search(n)
                    and "Graphics" not in n]
            say(f"  [27] kext con ME/HECI/Intel nel nome: {len(nomi)}: " + ", ".join(sorted(nomi)))

    def testo_cache(self, c, p):
        img = c.c.image(c.trova(p))
        return b"".join(c.c.read(g.vmaddr, g.vmsize) for g in img.segments if g.name in ("__TEXT", "__DATA_CONST"))

    def nomi_pezzi(self):
        say("\n== 10. Nomi dentro i pezzi Intel (file, pacchetti e chiavi che caricano o cercano da sé)")
        for p in self.coda:
            f = self.file_tahoe(p)
            if f:
                _, d = x86(f.read_bytes())
            elif self.th.trova(p):
                d = self.testo_cache(self.th, p)
            else:
                continue
            nomi = sorted({m.decode() for m in NOMI.findall(d or b"")})
            say(f"  {os.path.basename(p)}: {len(nomi)}" + (": " + ", ".join(nomi[:90]) if nomi else ""))

    def info_exe(self, info):
        try:
            return plistlib.loads(info).get("CFBundleExecutable") if info else None
        except Exception:  # noqa: BLE001
            return None

    def plugin_video(self):
        say("\n== 11. Plug-in video e pacchetti grafici di Apple: eseguibile e architetture, Tahoe e macOS 27")
        for cart in ("/System/Library/Video/Plug-Ins", "/System/Library/Extensions"):
            base = self.tsys / cart.lstrip("/")
            nomi = sorted(x.name for x in base.iterdir()) if base.is_dir() else []
            if cart.endswith("Extensions"):
                nomi = [n for n in nomi if n.endswith(".bundle") and not n.startswith("AppleIntel")]
            for n in nomi:
                pl = base / n / "Contents/Info.plist"
                exe = self.info_exe(pl.read_bytes() if pl.is_file() else None)
                if not exe:
                    say(f"  [Tahoe] {cart}/{n}: eseguibile non dichiarato")
                    continue
                p = f"{cart}/{n}/Contents/MacOS/{exe}"
                f = self.file_tahoe(p)
                dove = ("disco " + ",".join(archs(f.read_bytes()))) if f else ("cache x86_64h" if self.th.trova(p) else "non trovato")
                say(f"  [Tahoe] {cart}/{n}: {dove}")
        if not self.disco.ok:
            return
        rx = re.compile(r"VA|GVA|Video|Renderer|Paravirt|AVD|AVE|GL", re.I)
        for cart in ("/System/Library/Video/Plug-Ins", "/System/Library/Extensions"):
            nomi = sorted(self.disco.ls(cart) or [])
            if cart.endswith("Extensions"):
                nomi = [n for n in nomi if n.endswith(".bundle") and rx.search(n)]
            for n in nomi:
                exe = self.info_exe(self.disco.prendi(f"{cart}/{n}/Contents/Info.plist"))
                if not exe:
                    say(f"  [27] {cart}/{n}: eseguibile non dichiarato o Info.plist illeggibile")
                    continue
                say(f"  [27] {cart}/{n}: {self.testo27(f'{cart}/{n}/Contents/MacOS/{exe}')}")
        for nome, c in (("Tahoe x86_64h", self.th), ("macOS 27 x86_64", self.m27)):
            l = sorted(p for p in c.percorsi if p.startswith(("/System/Library/Extensions/", "/System/Library/Video/")))
            say(f"  [{nome}] immagini della cache in Extensions e Video: {len(l)}: " + ", ".join(
                re.sub(r"^/System/Library/", "", x) for x in l[:120]))

    def chi_cerca(self):
        say("\n== 12. Immagini delle cache che contengono le chiavi che portano ai pezzi Intel")
        for nome, c in (("Tahoe x86_64h", self.th), ("macOS 27 x86_64", self.m27)):
            if not c.ok:
                continue
            trovate = {k: [] for k in CHIAVI_CACHE}
            for p in sorted(c.percorsi):
                if IMMAGINE_INTEL.search(p):
                    continue
                try:
                    t = self.testo_cache(c, p)
                except Exception:  # noqa: BLE001
                    continue
                for k in CHIAVI_CACHE:
                    if k in t:
                        trovate[k].append(p)
            for k, l in trovate.items():
                say(f"  [{nome}] {k.decode()}: {len(l)} immagini" + (": " + ", ".join(l[:30]) if l else ""))

    def riassunto(self):
        say("\n== 9. Riassunto: pezzo | dove in Tahoe | architetture | nel 27 | dipendenze mancanti nel 27 | "
            "simboli mancanti | cosa serve")
        for p in self.coda:
            z = self.pezzi[p]
            a = " ".join(z.get("archs") or ["-"])
            t = z.get("tahoe") or []
            if self.utile27(p):
                fare = "c'è già nel 27"
            elif "disco" in t:
                if "x86_64" in (z.get("archs") or []):
                    fare = "copiare (ha la parte x86_64)"
                elif "x86_64h" in (z.get("archs") or []):
                    fare = "copiare, sottotipo 8 -> 3 e firma ad hoc"
                else:
                    fare = "?"
            elif t:
                fare = "tagliare dalla cache con hao (esce x86_64) e firmare ad hoc"
            else:
                fare = "non trovato"
            mancanti = [os.path.basename(x) for x in z.get("mancanti", [])]
            say(f"  {p} | {'+'.join(t) or '-'} | {a} | {'sì' if self.utile27(p) else 'no'} | "
                f"{len(mancanti)}{(' (' + ', '.join(mancanti[:8]) + ')') if mancanti else ''} | "
                f"{z.get('simboli_mancanti', 0)} | {fare}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--hao", required=True)
    ap.add_argument("--tahoe-sys", required=True)
    ap.add_argument("--tahoe-dyld", required=True)
    ap.add_argument("--m27-dyld", required=True)
    ap.add_argument("--am")
    ap.add_argument("--disco")
    ap.add_argument("--tmp", required=True)
    A = ap.parse_args()
    try:
        Inventario(A).esegui()
    finally:
        shutil.rmtree(Path(A.tmp) / "m27", ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
