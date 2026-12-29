#!/usr/bin/env python3
"""Inventario dello spazio utente grafico e video AMD di Tahoe 26.7.3 per Polaris (RX 470/480/570/580, acceleratore
AMDRadeonX4000), come inventario-intel.py di A11 per Intel: driver Metal (AMDMTLBronzeDriver), OpenGL
(AMDRadeonX4000GLDriver e le sue librerie ATIRadeonX4000SCLib), video (AMDRadeonVADriver, AMDRadeonVADriver2),
AMDShared e quello che caricano.

Riusa tools/ricerca-igpu/inventario-intel.py (stesse sezioni, stesso controllo delle dipendenze e dei simboli in
macOS 27), con i nomi AMD al posto di quelli Intel, e aggiunge:
  14. le chiavi dei kext AMD che scelgono i pezzi dello spazio utente (MetalPluginName, IOGLBundleName, IODVDBundleName,
      IOVARendererID...) per le personalità che prendono Polaris;
  15. metodi Objective-C: i selettori che il driver Metal chiama e che le classi di Tahoe hanno ma quelle di macOS 27 non
      più (come i 12 set*GlobalConstants* del driver Intel, che fa da controllo);
  16. i cinque pezzi di Polaris in breve: dove stanno e quanto pesano.

    polaris-inventario.py --hao DIR --tahoe-sys DIR --tahoe-dyld DIR --m27-dyld DIR [--am BIN --disco IMMAGINE]
                          --tmp DIR [--tutti]

  --tutti  tutti i pezzi AMD (anche Vega e Navi: X5000, X6000), non solo quelli di Polaris

Rapporto solo testo: nomi di file, librerie, simboli e selettori, architetture e numeri. Nessun codice di Apple.
"""
import argparse
import importlib.util
import os
import plistlib
import re
import shutil
import struct
import sys
from pathlib import Path

QUI = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("inventario_intel", QUI.parent.parent / "ricerca-igpu/inventario-intel.py")
inv = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(inv)
say = inv.say

# i cinque pezzi chiesti per Polaris (pacchetti in System/Library/Extensions)
POLARIS = ("AMDMTLBronzeDriver", "AMDRadeonX4000GLDriver", "AMDRadeonVADriver", "AMDRadeonVADriver2", "AMDShared")
SOLO_POLARIS = re.compile(r"/(AMDMTLBronzeDriver|AMDRadeonX4000GLDriver|AMDRadeonVADriver2?|AMDShared|AMDRadeonX4000"
                          r"[A-Za-z0-9]*)\.bundle/|ATIRadeonX4000|AMDRadeonX4000", re.I)
TUTTI_AMD = re.compile(r"/(AMD|ATI)[^/]*\.bundle/|/libAMD|/libamd|/ATIRadeon", re.I)
# i nomi Intel di inventario-intel.py diventano quelli AMD
inv.PACCHETTO_INTEL = re.compile(r"^(AMD|ATI)[^/]*\.bundle$")
inv.IMMAGINE_INTEL = TUTTI_AMD
inv.PAROLE = re.compile(rb"AMD[A-Za-z0-9_]*(?:Driver|Shared|SCLib|Compiler|VA[A-Za-z0-9_]*)|ATIRadeon[A-Za-z0-9_]+"
                        rb"|IOGLBundleName|IOGLESBundleName|IOVARendererID|IOVARendererSubID|IOGVA[A-Za-z0-9_]+"
                        rb"|MetalPluginName|MetalPluginClassName|MetalStatisticsName|AppleMetalOpenGLRenderer"
                        rb"|[A-Za-z0-9_]*VADriver[A-Za-z0-9_]*|AppleGVA[A-Za-z0-9_]*|IOVA[A-Z][A-Za-z0-9_]*|IODVDBundleName")
inv.CHIAVI_CACHE = (b"IODVDBundleName", b"IOVARendererID", b"IOGLBundleName", b"MetalPluginName", b"VADriver",
                    b"AMDRadeon", b"AMDMTL", b"ATIRadeon", b"Bronze")
inv.NOMI = re.compile(rb"[A-Za-z0-9_+-]+(?:\.[A-Za-z0-9_+-]+)*\.(?:bundle|dylib|framework|plugin|kext|xpc)(?![A-Za-z0-9])"
                      rb"|AMD[A-Za-z0-9_]+(?:Driver|Shared|Compiler|SCLib)|ATIRadeon[A-Za-z0-9_]+"
                      rb"|IO[A-Z][A-Za-z]*(?:BundleName|RendererID|RendererSubID)|IOGVA[A-Za-z0-9_]+")

# --- Objective-C nelle cache (objc4: class_t, class_ro_t, method_list_t, category_t) -----------------------------
FAST_DATA_MASK = 0x00007FFFFFFFFFF8
REL, DIRSEL = 0x80000000, 0x40000000


def _liste(c, campo):
    """Le liste di metodi di un campo di class_ro_t/category_t: una lista, o una lista di liste (bit basso acceso)."""
    v = c.pointer(campo)
    if not v:
        return []
    if v & 1:
        base = v - 1
        ent, n = struct.unpack("<II", c.read(base, 8))
        out = []
        for i in range(n):
            e = base + 8 + i * 8
            packed, = struct.unpack("<q", c.read(e, 8))
            out.append(e + (packed >> 16))
        return out
    return [v]


def _metodi(c, lista):
    out = set()
    fe, n = struct.unpack("<II", c.read(lista, 8))
    ent = fe & 0xFFFC
    if n > 100000:
        return out
    if fe & REL:
        for i in range(n):
            e = lista + 8 + i * 12
            off, = struct.unpack("<i", c.read(e, 4))
            try:
                if fe & DIRSEL and c.selector_base:
                    out.add(c.cstring(c.selector_base + off).decode("utf-8", "replace"))
                else:
                    out.add(c.cstring(c.pointer(e + off)).decode("utf-8", "replace"))
            except Exception:  # noqa: BLE001
                pass
    elif ent == 24:
        for i in range(n):
            try:
                out.add(c.cstring(c.pointer(lista + 8 + i * 24)).decode("utf-8", "replace"))
            except Exception:  # noqa: BLE001
                pass
    return out


def _nome_classe(c, cls):
    ro = c.pointer(cls + 32) & FAST_DATA_MASK
    return c.cstring(c.pointer(ro + 24)).decode("utf-8", "replace"), ro


def classi(c, img):
    """{nome della classe: {'-sel', '+sel'}} delle classi e delle categorie di un'immagine della cache."""
    out = {}
    s = img.section("__objc_classlist")
    if s:
        for i in range(s.size // 8):
            try:
                cls = c.pointer(s.addr + 8 * i)
                nome, ro = _nome_classe(c, cls)
                m = out.setdefault(nome, set())
                for l in _liste(c, ro + 32):
                    m |= {"-" + x for x in _metodi(c, l)}
                meta = c.pointer(cls)
                if meta:
                    mro = c.pointer(meta + 32) & FAST_DATA_MASK
                    for l in _liste(c, mro + 32):
                        m |= {"+" + x for x in _metodi(c, l)}
            except Exception:  # noqa: BLE001
                continue
    s = img.section("__objc_catlist")
    if s:
        for i in range(s.size // 8):
            try:
                cat = c.pointer(s.addr + 8 * i)
                cls = c.pointer(cat + 8)
                nome = _nome_classe(c, cls)[0] if cls else "(categoria di classe esterna)"
                m = out.setdefault(nome, set())
                for campo, seg in ((16, "-"), (24, "+")):
                    for l in _liste(c, cat + campo):
                        m |= {seg + x for x in _metodi(c, l)}
            except Exception:  # noqa: BLE001
                continue
    return out


def selettori_usati(c, img):
    s = img.section("__objc_selrefs")
    out = set()
    if s:
        for i in range(s.size // 8):
            try:
                out.add(c.cstring(c.pointer(s.addr + 8 * i)).decode("utf-8", "replace"))
            except Exception:  # noqa: BLE001
                pass
    return out


def superclassi(c, img):
    """{classe del driver: nome della classe madre} (anche quando la madre sta in un'altra immagine)."""
    out = {}
    s = img.section("__objc_classlist")
    if not s:
        return out
    for i in range(s.size // 8):
        try:
            cls = c.pointer(s.addr + 8 * i)
            nome, _ = _nome_classe(c, cls)
            sup = c.pointer(cls + 8)
            out[nome] = _nome_classe(c, sup)[0] if sup else "(nessuna o legata per nome)"
        except Exception:  # noqa: BLE001
            continue
    return out


class InventarioPolaris(inv.Inventario):
    def __init__(self, A):
        super().__init__(A)
        self.filtro = TUTTI_AMD if A.tutti else SOLO_POLARIS

    def aggiungi(self, p, motivo):
        # dai pacchetti e dalle cache si prendono solo i pezzi del filtro; le dipendenze seguite a catena sempre
        if ("pacchetto" in motivo or "immagine Intel" in motivo) and not self.filtro.search(p):
            return
        super().aggiungi(p, motivo.replace("immagine Intel", "immagine AMD"))

    def kext(self):
        say("\n== 3. Kext grafici AMD di Tahoe: chiavi che scelgono i pezzi dello spazio utente")
        ext = self.tsys / "System/Library/Extensions"
        for k in sorted(ext.glob("AMD*.kext")) + sorted(ext.glob("ATI*.kext")):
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
                    if inv.CHIAVI_KEXT.search(chiave) and isinstance(val, (str, int, bool)) and chiave not in (
                            "CFBundleIdentifier", "IOClass", "IOProviderClass", "IOMatchCategory"):
                        trovati.setdefault(f"{chiave} = {val}", set()).add(nome)
            if trovati:
                say(f"  {k.name}:")
            for t, pers in sorted(trovati.items()):
                say(f"    {t}  ({len(pers)} personalità: {', '.join(sorted(pers)[:4])})")

    def kext_me(self):
        """Al posto della ME Intel: le personalità di AMDRadeonX4000 per Polaris, con tutte le chiavi dello spazio utente."""
        say("\n== 14. AMDRadeonX4000 (Polaris): personalità e chiavi dello spazio utente, una per una")
        k = self.tsys / "System/Library/Extensions/AMDRadeonX4000.kext/Contents/Info.plist"
        if not k.is_file():
            say("  AMDRadeonX4000.kext non trovato")
            return
        info = plistlib.loads(k.read_bytes())
        for nome, pers in sorted((info.get("IOKitPersonalities") or {}).items()):
            if not isinstance(pers, dict):
                continue
            match = pers.get("IOPCIMatch") or pers.get("IOPCIPrimaryMatch") or pers.get("IOPropertyMatch") or ""
            say(f"  {nome}: IOClass {pers.get('IOClass')}, provider {pers.get('IOProviderClass')}, match {str(match)[:300]}")
            for chiave, val in sorted(pers.items()):
                if isinstance(val, (str, int, bool)) and re.search(
                        r"Bundle|Plugin|Metal|GL|VA|GVA|Renderer|Codec|Encode|Decode|HEVC|AVC|Video|Accel|Compiler", chiave):
                    say(f"    {chiave} = {val}")
                elif isinstance(val, dict) and re.search(r"Accel|Perf|GVA|VA|Config", chiave):
                    say(f"    {chiave} = dizionario con {len(val)} chiavi: {', '.join(sorted(map(str, val))[:30])}")

    def nomi_pezzi(self):
        super().nomi_pezzi()
        try:
            self.metodi_objc()
        except Exception as e:  # noqa: BLE001
            say(f"  sezione 15 non riuscita: {type(e).__name__}: {str(e)[:300]}")
        try:
            self.polaris()
        except Exception as e:  # noqa: BLE001
            say(f"  sezione 16 non riuscita: {type(e).__name__}: {str(e)[:300]}")

    # --- 15. selettori ---------------------------------------------------------------------------------------
    def _unione(self, cache, percorsi):
        tutti, per_classe = set(), {}
        for p in percorsi:
            q = cache.trova(p)
            if not q:
                continue
            for cl, m in classi(cache.c, cache.c.image(q)).items():
                per_classe.setdefault(cl, set()).update(m)
                tutti |= {x[1:] for x in m}
        return tutti, per_classe

    def metodi_objc(self):
        say("\n== 15. Metodi Objective-C: selettori che il driver usa, presenti nelle classi di Tahoe e tolti in macOS 27")
        if not (self.th.ok and self.m27.ok):
            say("  cache mancanti")
            return
        driver = [p for p in self.th.percorsi if re.search(r"/(AMD|ATI)[^/]*\.bundle/", p)]
        driver += [p for p in self.th.percorsi if p.endswith("/AppleIntelKBLGraphicsMTLDriver")]  # controllo
        for p in sorted(driver):
            img = self.th.c.image(p)
            usati = selettori_usati(self.th.c, img)
            if not usati:
                continue
            propri = classi(self.th.c, img)
            definiti = {x[1:] for m in propri.values() for x in m}
            libs = [d for _, d in img.dylibs]
            libs = [d for d in libs if d.startswith("/System/") and "/Extensions/" not in d]
            libs.append("/System/Library/Frameworks/Metal.framework/Versions/A/Metal")
            libs = list(dict.fromkeys(libs))
            th_sel, th_cl = self._unione(self.th, libs)
            m27_sel, m27_cl = self._unione(self.m27, libs)
            tolti = sorted(s for s in usati & th_sel if s not in m27_sel and s not in definiti)
            say(f"\n  {p}" + ("  (controllo: driver Metal Intel)" if "AppleIntel" in p else ""))
            say(f"    selettori usati {len(usati)}, definiti dal driver {len(definiti)} in {len(propri)} classi;"
                f" librerie di sistema guardate {len(libs)}: classi Tahoe {len(th_cl)}, macOS 27 {len(m27_cl)}")
            sup = superclassi(self.th.c, img)
            esterne = sorted({v for v in sup.values() if v not in propri})
            say(f"    classi madri fuori dal driver: {', '.join(esterne[:30]) or 'nessuna'}")
            for cl in esterne:
                if cl in th_cl and cl not in m27_cl:
                    say(f"      classe madre {cl}: c'è in Tahoe, NON in macOS 27")
                elif cl in th_cl:
                    meno = sorted(th_cl[cl] - m27_cl.get(cl, set()))
                    say(f"      classe madre {cl}: metodi che macOS 27 non ha più: {len(meno)}"
                        + (": " + ", ".join(meno[:40]) if meno else ""))
            say(f"    selettori usati dal driver che in Tahoe esistono nelle librerie e in macOS 27 non più: {len(tolti)}")
            for s in tolti[:80]:
                dove = sorted(cl for cl, m in th_cl.items() if ("-" + s) in m or ("+" + s) in m)
                say(f"      {s}  (in Tahoe: {', '.join(dove[:5])})")

    # --- 16. i cinque pezzi --------------------------------------------------------------------------------------
    def polaris(self):
        say("\n== 16. Polaris: i pezzi chiesti, dove stanno e quanto pesano")
        ext = self.tsys / "System/Library/Extensions"
        for nome in POLARIS + ("AMDRadeonX4000HWServices", "AMDRadeonX4000"):
            b = ext / f"{nome}.bundle"
            if not b.is_dir():
                b = ext / f"{nome}.kext"
                if nome in POLARIS or not b.is_dir():
                    say(f"  {nome}: pacchetto NON presente in Tahoe")
                    continue
            file_ = [f for f in b.rglob("*") if f.is_file() and not f.is_symlink()]
            byte = sum(f.stat().st_size for f in file_)
            info = {}
            try:
                info = plistlib.loads((b / "Contents/Info.plist").read_bytes())
            except Exception:  # noqa: BLE001
                pass
            exe = info.get("CFBundleExecutable")
            riga = (f"  {b.name}: id {info.get('CFBundleIdentifier', '?')}, versione "
                    f"{info.get('CFBundleShortVersionString', '?')}; sul disco {len(file_)} file, {byte / 2**20:.1f} MB")
            say(riga)
            if exe:
                rel = f"/System/Library/Extensions/{b.name}/Contents/MacOS/{exe}"
                f = self.file_tahoe(rel)
                if f:
                    say(f"    eseguibile {exe}: sul disco, {', '.join(inv.archs(f.read_bytes()))}, {f.stat().st_size} byte")
                else:
                    q = self.th.trova(rel)
                    if q:
                        img = self.th.c.image(q)
                        vm = sum(s.vmsize for s in img.segments if s.name != "__LINKEDIT")
                        say(f"    eseguibile {exe}: solo nella cache x86_64h ({inv.nome_arch(img.cputype, img.subtype)}),"
                            f" {vm / 2**20:.1f} MB di segmenti; {self.pezzi.get(rel, {}).get('taglio', 'taglio non provato')}")
                    else:
                        say(f"    eseguibile {exe}: non trovato (né disco né cache)")
            altri = sorted(str(f.relative_to(b)) for f in file_ if f.read_bytes()[:4] in
                           (b"\xca\xfe\xba\xbe", b"\xcf\xfa\xed\xfe") and not str(f).endswith(f"/MacOS/{exe}"))
            for a in altri:
                d = (b / a).read_bytes()
                say(f"    altro Mach-O sul disco: {a} ({', '.join(inv.archs(d))}, {len(d)} byte)")
            grandi = sorted(((f.stat().st_size, str(f.relative_to(b))) for f in file_), reverse=True)[:6]
            say("    file più grandi: " + ", ".join(f"{n} {s / 2**20:.1f} MB" for s, n in grandi))
            nella_cache = sorted(p for p in self.th.percorsi if f"/{b.name}/" in p)
            if nella_cache:
                say(f"    immagini nella cache x86_64h: {', '.join(nella_cache)}")
            if self.disco.ok:
                c27 = self.disco.ls(f"/System/Library/Extensions/{b.name}")
                say("    in macOS 27: " + ("c'è già" if c27 else "non c'è"))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for k in ("--hao", "--tahoe-sys", "--tahoe-dyld", "--m27-dyld", "--tmp"):
        ap.add_argument(k, required=True)
    ap.add_argument("--am")
    ap.add_argument("--disco")
    ap.add_argument("--tutti", action="store_true")
    A = ap.parse_args()
    try:
        InventarioPolaris(A).esegui()
    finally:
        shutil.rmtree(Path(A.tmp) / "m27", ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
