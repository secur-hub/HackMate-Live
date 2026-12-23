#!/usr/bin/env python3
"""Metal (metal=si-sw): chi sceglie di disegnare lo schermo in software in WindowServer, dalla cache delle librerie
x86_64 di macOS 27 della copia. Con metal=si-ca e la sola CA_DISABLE_OCCLUSION_CULLING Core Animation disegna lo
schermo con CA::OGL::SWContext; le pile dicono che quel disegno passa da SkyLight (layer_blit_entry -> layer_blit_byte
-> CGLayerKitFetch -> CARenderOGLRender) e che lo schermo si presenta con CoreDisplay (present_update ->
CGXReleaseDisplayDeviceSurface, sincronizzazione 2D). Qui si guarda chi sceglie quella strada e con quali domande.

    metal-sw.py --hao DIR --cache DIR [--righe N]

  --hao    cartella release/host-tools/cache-dylib di hao (dsc.py)
  --cache  cartella con dyld_shared_cache_x86_64 (e le sue parti) di macOS 27
  --righe  quante righe al massimo per ogni racconto (predefinito 140)

Per SkyLight, CoreDisplay e QuartzCore: funzioni con un nome che parla di software, blit, composizione, Metal o
acceleratore; chi chiama le funzioni della strada vista nelle pile e chi ne prende l'indirizzo (blocchi di dispatch);
il racconto (chiamate, selettori, confronti e salti condizionati) delle funzioni che scelgono; le chiavi di preferenze,
ambiente e varianti lette vicino a queste scelte; le stringhe senza spazi che parlano di queste cose, con chi le usa.
Rapporto solo testo, a parole: nomi, distanze e numeri. Nessun byte e nessuna riga di codice di Apple. Serve capstone.
"""
import argparse
import importlib.util
import re
import struct
import sys
import time
from pathlib import Path


def carica_modulo(percorso, nome):
    spec = importlib.util.spec_from_file_location(nome, percorso)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


roi = carica_modulo(Path(__file__).with_name("metal-roi.py"), "metal_roi")

IMMAGINI = [("SkyLight", "/System/Library/PrivateFrameworks/SkyLight.framework/Versions/A/SkyLight"),
            ("CoreDisplay", "/System/Library/Frameworks/CoreDisplay.framework/Versions/A/CoreDisplay"),
            ("QuartzCore", "/System/Library/Frameworks/QuartzCore.framework/Versions/A/QuartzCore"),
            ("IOPresentment", "/System/Library/PrivateFrameworks/IOPresentment.framework/Versions/A/IOPresentment")]
# nomi di funzione da elencare, per immagine
PAROLE = {
    "SkyLight": r"(?i)layer_blit|layerkit|software|_sw_|\bsw_|SWCompos|CompositorSW|CompositorGL|CompositorCPU|"
                r"compositor_(type|kind|for)|new_compositor|WSGetCompositor|uses?_?metal|can_?use_?metal|metal_(enabled|"
                r"capable|supported|allowed)|IsMetal|ShouldUseMetal|accelerat|present_update|DisplayDeviceSurface|"
                r"blit_entry|CGXUpdateDisplay\b|composite_windows|ca_window_prep|prepare_coreanimation|CARenderer|"
                r"CanComposite|CompositeWith|WSSystem[A-Za-z]*Metal|Metal[A-Za-z]*(Enabled|Allowed|Disabled|Supported)|"
                r"SoftwareComposit|WSCompositor|ShouldComposite|Compositor::|compositor_for|GetCompositor",
    "CoreDisplay": r"(?i)DisplayDeviceSurface|software|accelerat|IsMetal|metal_?device|MTLDevice|uses?_?metal|"
                   r"IOPresentment|present|BlitEngine|MPHWSync|IOAccelerator2D|framebuffer_?surface|swap",
    "QuartzCore": r"SWContext::SWContext|new_sw_context|new_metal_context|MetalContext::MetalContext|^CARender|"
                  r"CA::OGL::new_|create_context|Renderer::Renderer|occlusion|Occlusion",
    "IOPresentment": r"Capabilit|IOPresentmentCreateForRegistryID|CreateAssociationMap|IsSupported|Supported",
}
# chi chiama queste funzioni e chi ne prende l'indirizzo (regex sul nome leggibile)
CHIAMATE = {
    "SkyLight": r"layer_blit_entry|layer_blit_byte|CGLayerKitFetch|CGLayerKit|^CARender|WSGetCompositorMetal|"
                r"CompositorMetal::new_compositor|CompositorMetal::composite|MetalCompositeLayers?\b|"
                r"CGXGetDisplayDeviceSurface|CGXReleaseDisplayDeviceSurface|present_update|"
                r"composite_windows_to_destination|CompositeLayersToDestination|layer_blit|CanCompositeWithMetal|"
                r"WSSystem[A-Za-z]*Metal|GetCompositor|is_accelerated|set_acceleration_state|WSMetalCompositorEnabled|"
                r"HaveMetalCompositorForAccelerator|CoreDisplay_UseIOPresentment|CompositorSW|wants_software_rendering|"
                r"CGXDisplayDeviceHasAccelerator|initialize_accelerated_compositing|CoreDisplay_CopyCurrentState",
    "CoreDisplay": r"CGXGetDisplayDeviceSurface|CGXReleaseDisplayDeviceSurface|MPHWSync|IOPSAllocateBlitEngine|"
                   r"IOFBBlitSurfaceCopy|IOPresentmentCreateForRegistryID|MTLCreateSystemDefaultDevice|MTLCopyAllDevices|"
                   r"UseIOPresentment|EnableWSAA|get_acceleration_flags|CreateMetalDevice",
    "QuartzCore": r"SWContext::SWContext|new_sw_context|new_metal_context|MetalContext::MetalContext|"
                  r"CA::OGL::new_",
    "IOPresentment": r"IOAccelDisplayPipeCopyCapabilities|IOConnectCall|IORegistryEntryCreateCFProperty|"
                     r"IOPresentmentCapabilities.*Create|__gatherCapabil",
}
# funzioni raccontate per intero (se piccole) o attorno ai punti interessanti (se grandi)
RACCONTA = {
    "SkyLight": r"layer_blit_entry\(|WSGetCompositorMetal|"
                r"CDDisplay::present_update|CGLayerKitCreate|CGLayerKitNew|"
                r"CanCompositeWithMetal|WSSystem[A-Za-z]*Metal|GetCompositor[A-Za-z]*$|CDDisplay::is_accelerated|"
                r"CDDisplay::set_acceleration_state|initialize_accelerated_compositing|WSMetalCompositorEnabled|"
                r"HaveMetalCompositorForAccelerator|CGXDisplayDeviceHasAccelerator|DumpWSCDIOPWSAA|"
                r"SLSServerMightHaveAcceleration_block|CDDisplay::accelerator\(|debug_set_acceleration|"
                r"CGXWindow::wants_software_rendering|device_composite_windows|CGXGLDisplayDeviceAccelerator|"
                r"CGXInitializeGL|WSCompositorActivateDefault|iop_supported",
    "CoreDisplay": r"UseIOPresentment|EnableWSAA|get_acceleration_flags|UpdateAcceleratorForMetal|"
                   r"FindAcceleratorWithMTLDevice|CoreDisplay_CopyCurrentState|MPAcceleratorForDisplayDevice|"
                   r"UpdateDisplayAccelerators|IsMetalProtectionEnabled|CGXAcceleratorForDisplayDevice|"
                   r"CreateMetalDevice|InitializeMPPrivAccelerator|CGXSetOpenGLAcceleration|update_gl_acceleration",
    "QuartzCore": r"^CARender[A-Za-z]*(New|Create|Set|Update|Begin)|new_sw_context|new_metal_context",
    "IOPresentment": r"IOPresentmentCapabilities.*(Create|__gatherCapabil)|IOPresentmentCopyCapabilities|"
                     r"IOPresentmentDisplayPipeCopyCapabilities|IOPresentmentCreateForRegistryID$",
}
# stringhe senza spazi che parlano di queste cose
STRINGHE = re.compile(r"(?i)metal|software|accel|layerkit|blit|occlusion|composit|opengl|^gl|cpu|iopresent|swap|"
                      r"^CA_|^WS[A-Z]|^CG[A-Z].*(Enable|Disable|Force|Use)|force|disable|enable")
# funzioni esterne che leggono preferenze, ambiente, varianti o domande al sistema: la chiave è la stringa vicina
CHIAVI = re.compile(r"getenv|CFPreferences|_CFPreferences|os_variant|MGGet|MGCopy|sysctlbyname|"
                    r"CFDictionaryGetValue|IORegistryEntry(Create|Search)CFProperty|NSUserDefaults|boolForKey|"
                    r"objectForKey|integerForKey|CFBundleGetValueForInfoDictionaryKey|_os_feature_enabled")


class Immagine(roi.Campi):
    """i simboli e una passata su tutto il testo di un'immagine della cache (chiamate, indirizzi, stringhe)"""

    def __init__(self, c, img, corto):
        super().__init__(c, img, 0, 0, [], None, None)
        self.corto = corto
        self.cfstring = [s for s in img.sections() if s.name == "__cfstring"]
        self.cstring = [s for s in img.sections() if s.name in ("__cstring", "__objc_methname", "__oslogstring")]
        self._risolti = {}

    def leggibile(self, n, lungo=150):
        f = roi.Campi.leggibile(self, n, 100000)
        if f.startswith("_") and not f.startswith("__"):
            f = f[1:]
        return f if len(f) <= lungo else f[:lungo] + "..."

    def nome_funzione(self, ini):
        n = self.nomi.get(ini)
        return self.leggibile(n) if n else f"{self.corto}+{ini - self.img.address:#x} (senza nome)"

    def risolvi(self, dest):
        """segue gli stub (jmp [rip+x] e jmp diretti) fino alla funzione vera"""
        if dest in self._risolti:
            return self._risolti[dest]
        d = dest
        for _ in range(3):
            if not self.e_stub(d):
                break
            try:
                ins = next(self.md.disasm_lite(self.c.read(d, 16), d), None)
            except Exception:  # noqa: BLE001
                break
            if ins is None or ins[2] != "jmp":
                break
            nuovo = self.dest_grezza(ins[0], ins[1], ins[3])
            if nuovo is None or nuovo == d:
                break
            d = nuovo
        self._risolti[dest] = d
        return d

    def e_stub(self, a):
        """vero se A è in una sezione di stub di un'immagine (non quelli di objc_msgSend) o fuori dalle immagini"""
        im = self.c.image_at(a)
        if im is None:
            return self.c.mapped(a)
        for s in im.sections():
            if s.addr <= a < s.end:
                return s.name in ("__stubs", "__auth_stubs", "__stub_helper")
        return False

    def dest_grezza(self, ia, isz, op):
        return roi.Campi.dest_chiamata(self, ia, isz, op)

    def dest_chiamata(self, ia, isz, op):
        d = self.dest_grezza(ia, isz, op)
        if d is None:
            return None
        if self.testo.addr <= d < self.testo.end and d in self.inizi:
            return d
        return self.risolvi(d)

    def stringa_a(self, a):
        """la stringa C o CFString a un indirizzo preso con lea, o None"""
        for s in self.cfstring:
            if s.addr <= a < s.end:
                try:
                    p = self.c.pointer(a + 0x10)
                    t = self.c.cstring(p, 300)
                    return t.decode("utf-8", "replace")
                except Exception:  # noqa: BLE001
                    return None
        for s in self.cstring:
            if s.addr <= a < s.end:
                try:
                    return self.c.cstring(a, 300).decode("utf-8", "replace")
                except Exception:  # noqa: BLE001
                    return None
        return None

    def passa(self):
        t = self.testo
        t0 = time.time()
        dati = self.c.read(t.addr, t.size)
        self.dati = dati
        self.chiamate = {}     # funzione -> [(indirizzo, nome)]
        self.chiamanti = {}    # nome -> {funzione: [indirizzi]}
        self.presi = {}        # nome (codice) -> {funzione: [indirizzi]} (lea dell'indirizzo di una funzione)
        self.usi_stringa = {}  # stringa -> {funzione: [indirizzi]}
        self.chiavi = []       # (funzione, indirizzo, chiamata, stringa vicina)
        self.selettori = {}    # funzione -> {selettore: n}
        nomi_dest = {}
        n_ins = 0
        for k, ini in enumerate(self.ordinati):
            fine = self.ordinati[k + 1] if k + 1 < len(self.ordinati) else t.end
            ultimo_sel = None
            ultima_str = (None, 0)
            for (ia, isz, mn, op) in self.md.disasm_lite(dati[ini - t.addr:fine - t.addr], ini):
                n_ins += 1
                if mn == "lea" and "rip" in op:
                    m = re.search(r"\[rip ([+-]) (0x[0-9a-f]+)\]", op)
                    if not m:
                        continue
                    a = ia + isz + int(m.group(2), 16) * (1 if m.group(1) == "+" else -1)
                    if op.startswith("rsi, "):
                        ultimo_sel = self.selettore_a(a, True)
                    if t.addr <= a < t.end:
                        if a in self.nomi:
                            n = self.leggibile(self.nomi[a], 200)
                            self.presi.setdefault(n, {}).setdefault(ini, []).append(ia)
                        continue
                    s = self.stringa_a(a)
                    if s is not None:
                        self.usi_stringa.setdefault(s, {}).setdefault(ini, []).append(ia)
                        ultima_str = (s, ia)
                    continue
                if op.startswith("rsi, ") and "rip" in op and mn == "mov":
                    m = re.match(r"rsi, qword ptr \[rip ([+-]) (0x[0-9a-f]+)\]", op)
                    if m:
                        d = int(m.group(2), 16) * (1 if m.group(1) == "+" else -1)
                        ultimo_sel = self.selettore_a(ia + isz + d, False)
                    continue
                if mn == "call" or (mn == "jmp" and ("rip" in op or re.fullmatch(r"0x[0-9a-f]+", op))):
                    if mn == "jmp" and re.fullmatch(r"0x[0-9a-f]+", op) and ini <= int(op, 16) < fine:
                        continue
                    dest = self.dest_chiamata(ia, isz, op)
                    if dest is None:
                        ultimo_sel = None
                        continue
                    if dest not in nomi_dest:
                        nomi_dest[dest] = self.nome_di(dest)
                    nd = nomi_dest[dest]
                    sel = None
                    if self.stub_objc and self.stub_objc.addr <= dest < self.stub_objc.end:
                        sel = self.selettore_stub(dest)
                    elif ultimo_sel and "objc_msgSend" in nd:
                        sel = ultimo_sel
                    if sel:
                        d = self.selettori.setdefault(ini, {})
                        d[sel] = d.get(sel, 0) + 1
                        nd = f"objc_msgSend [{sel}]"
                    self.chiamate.setdefault(ini, []).append((ia, nd))
                    self.chiamanti.setdefault(nd, {}).setdefault(ini, []).append(ia)
                    if CHIAVI.search(nd) or (sel and CHIAVI.search(sel)):
                        s, dove = ultima_str
                        self.chiavi.append((ini, ia, nd, s if s is not None and ia - dove < 0x60 else None))
                    ultimo_sel = None
        print(f"  {self.corto}: {n_ins} istruzioni, {len(self.chiamanti)} destinazioni di chiamata, "
              f"{len(self.usi_stringa)} stringhe usate ({time.time() - t0:.0f} s)")

    # -- rapporti --
    def elenca(self, parole, quanti=140):
        r = re.compile(parole)
        trovati = sorted({self.leggibile(n, 160) for n in self.nomi.values() if r.search(self.leggibile(n, 400))})
        print(f"== {self.corto}: funzioni con un nome che corrisponde ({len(trovati)})")
        for n in trovati[:quanti]:
            print(f"  {n}")
        if len(trovati) > quanti:
            print(f"  ... e altre {len(trovati) - quanti}")

    def chi_chiama(self, parole, quanti=30):
        r = re.compile(parole)
        for etichetta, tab in (("chiamata", self.chiamanti), ("indirizzo preso (lea)", self.presi)):
            nomi = sorted(n for n in tab if r.search(n))
            for n in nomi[:60]:
                fs = tab[n]
                print(f"== {self.corto}: {etichetta} di {n[:150]}: {sum(len(v) for v in fs.values())} volte in "
                      f"{len(fs)} funzioni")
                for f, dove in sorted(fs.items())[:quanti]:
                    print(f"  {self.nome_funzione(f)} a " + ", ".join(f"+{a - f:#x}" for a in dove[:8]))

    def punti(self, parole):
        """i punti (funzione, indirizzo) in cui si chiama o si prende l'indirizzo di una funzione che corrisponde"""
        r = re.compile(parole)
        out = []
        for tab in (self.chiamanti, self.presi):
            for n, fs in tab.items():
                if r.search(n):
                    for f, dove in fs.items():
                        out.extend((f, a, n) for a in dove)
        return sorted(set(out))

    def racconto_intero(self, ini, righe_max):
        _, fine = self.funzione_di(ini)
        righe = self.racconta(ini, fine, fine, fine - ini, 0)
        print(f"== {self.corto}: racconto intero di {self.nome_funzione(ini)} ({fine - ini:#x} byte, {len(righe)} righe)")
        for r in righe[:righe_max]:
            print(r)
        if len(righe) > righe_max:
            print(f"      ... altre {len(righe) - righe_max} righe")

    def racconto_attorno(self, f, a, perche, prima=0xa0, dopo=0x30):
        _, fine = self.funzione_di(a)
        print(f"== {self.corto}: attorno a +{a - f:#x} di {self.nome_funzione(f)} ({perche[:100]})")
        for r in self.racconta(f, a, fine, prima, dopo):
            print(r)

    def nome_di(self, a):
        if a is not None and self.img.contains(a) and not (self.testo.addr <= a < self.testo.end) and not (
                self.stub_objc and self.stub_objc.addr <= a < self.stub_objc.end):
            return f"{self.corto}+{a - self.img.address:#x} (fuori dal testo)"
        return roi.Campi.nome_di(self, a)

    def parole(self, ia, isz, mn, op):
        if mn == "jmp" and re.fullmatch(r"0x[0-9a-f]+", op):
            ini, fine = self.funzione_di(self.ini_cor)
            if ini is not None and not (ini <= int(op, 16) < fine):
                dest = self.dest_chiamata(ia, isz, op)
                return f"salto finale a {self.nome_di(dest)}"
            return None
        if mn == "call" or (mn == "jmp" and ("rip" in op)):
            dest = self.dest_chiamata(ia, isz, op)
            cosa = "chiamata" if mn == "call" else "salto finale"
            return f"{cosa} a {self.nome_di(dest)}" if dest is not None else f"{cosa} indiretta ({op.split(',')[0]})"
        if mn == "lea" and "rip" in op:
            m = re.search(r"\[rip ([+-]) (0x[0-9a-f]+)\]", op)
            if m:
                a = ia + isz + int(m.group(2), 16) * (1 if m.group(1) == "+" else -1)
                if a in self.nomi:
                    return f"indirizzo di {self.leggibile(self.nomi[a], 110)}"
                s = self.stringa_a(a)
                if s is not None and not op.startswith("rsi, "):
                    return f"stringa «{s[:80]}»"
            return None
        return roi.Campi.parole(self, ia, isz, mn, op)

    def racconta_scelte(self, parole, righe_max, grande=0x1800):
        r = re.compile(parole)
        fatte = 0
        for ini in self.ordinati:
            n = self.nomi.get(ini)
            if not n or not r.search(self.leggibile(n, 400)):
                continue
            _, fine = self.funzione_di(ini)
            if fine - ini <= grande:
                self.racconto_intero(ini, righe_max)
            else:
                print(f"== {self.corto}: {self.nome_funzione(ini)} è grande ({fine - ini:#x} byte): solo le chiamate")
                cs = self.chiamate.get(ini, [])
                riga = "  "
                for a, nd in cs[:300]:
                    pezzo = f" +{a - ini:#x} {nd[:70]};"
                    if len(riga) + len(pezzo) > 280:
                        print(riga)
                        riga = "  "
                    riga += pezzo
                print(riga)
            fatte += 1
            if fatte >= 40:
                print("  ... (altre funzioni non raccontate)")
                break

    def blocchi(self, parole):
        """i blocchi (dispatch_once e simili) delle funzioni che corrispondono: il letterale del blocco preso con lea
        fuori dal testo, la funzione del blocco a +0x10; racconto intero di quella funzione"""
        r = re.compile(parole)
        visti = set()
        for ini in self.ordinati:
            n = self.nomi.get(ini)
            if not n or not r.search(self.leggibile(n, 400)):
                continue
            _, fine = self.funzione_di(ini)
            for (ia, isz, mn, op) in self.md.disasm_lite(self.dati[ini - self.testo.addr:fine - self.testo.addr], ini):
                if mn != "lea" or "rip" not in op:
                    continue
                m = re.search(r"\[rip ([+-]) (0x[0-9a-f]+)\]", op)
                if not m:
                    continue
                a = ia + isz + int(m.group(2), 16) * (1 if m.group(1) == "+" else -1)
                if self.testo.addr <= a < self.testo.end or self.stringa_a(a) is not None:
                    continue
                try:
                    f = self.c.pointer(a + 0x10)
                except Exception:  # noqa: BLE001
                    continue
                if not (self.testo.addr <= f < self.testo.end) or f in visti:
                    continue
                visti.add(f)
                print(f"== {self.corto}: blocco preso da {self.nome_funzione(ini)} a +{ia - ini:#x}: {self.nome_funzione(f)}")
                self.racconto_intero(f, 120)

    def mostra_chiavi(self, quanti=120):
        print(f"== {self.corto}: preferenze, ambiente, varianti e proprietà lette (chiamata e stringa vicina): "
              f"{len(self.chiavi)}")
        viste = {}
        for f, a, nd, s in self.chiavi:
            viste.setdefault((nd[:60], s), []).append((f, a))
        righe = sorted(viste.items(), key=lambda kv: (kv[0][1] is None, str(kv[0][1])))
        for (nd, s), dove in righe[:quanti]:
            print(f"  {nd} «{(s or '?')[:70]}»: " + "; ".join(f"{self.nome_funzione(f)[:70]}+{a - f:#x}" for f, a in dove[:3]))

    def mostra_stringhe(self, quanti=160):
        scelte = sorted(s for s in self.usi_stringa if " " not in s and 3 <= len(s) <= 80 and STRINGHE.search(s))
        print(f"== {self.corto}: stringhe senza spazi su software, Metal, composizione e simili: {len(scelte)}")
        for s in scelte[:quanti]:
            fs = sorted(self.usi_stringa[s])
            print(f"  «{s}»: " + "; ".join(self.nome_funzione(f)[:80] for f in fs[:3]) + (" ..." if len(fs) > 3 else ""))
        if len(scelte) > quanti:
            print(f"  ... e altre {len(scelte) - quanti}")


def trova_immagine(c, corto, percorso):
    try:
        return c.image(percorso)
    except Exception:  # noqa: BLE001
        for _, p in c.image_list:
            if p.endswith("/" + corto):
                return c.image(p)
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--hao", required=True)
    ap.add_argument("--cache", required=True)
    ap.add_argument("--righe", type=int, default=140)
    A = ap.parse_args()
    dsc = roi.carica_dsc(A.hao)
    c = dsc.Cache(A.cache, "x86_64")
    print(f"== cache x86_64 di macOS 27: {len(c.mappings)} zone, {len(c.image_list)} immagini")
    analisi = {}
    for corto, percorso in IMMAGINI:
        img = trova_immagine(c, corto, percorso)
        if img is None:
            print(f"  {corto}: non trovata nella cache")
            continue
        print(f"== {corto}: {img.path} a {img.address:#x}")
        try:
            a = Immagine(c, img, corto)
            a.carica_simboli()
            a.passa()
            analisi[corto] = a
        except Exception as e:  # noqa: BLE001
            print(f"  {corto}: analisi non riuscita: {type(e).__name__}: {e}")
    for corto, a in analisi.items():
        for passo, fare in (("elenco", lambda: a.elenca(PAROLE[corto])),
                            ("chiamanti", lambda: a.chi_chiama(CHIAMATE[corto])),
                            ("racconti", lambda: a.racconta_scelte(RACCONTA[corto], A.righe)),
                            ("chiavi", a.mostra_chiavi),
                            ("stringhe", a.mostra_stringhe)):
            try:
                fare()
            except Exception as e:  # noqa: BLE001
                print(f"  {corto}, {passo}: non riuscito: {type(e).__name__}: {e}")
    sky = analisi.get("SkyLight")
    if sky:
        try:
            # dove SkyLight manda il lavoro alla strada in software e dove usa il compositore Metal: il racconto
            # attorno a ogni punto (al più 40 punti)
            visti = set()
            n = 0
            for f, a, nome in sky.punti(r"CanCompositeWithMetal|WSSystem[A-Za-z]*Metal|"
                                        r"layer_blit_entry|CGLayerKitFetch|WSGetCompositorMetal|"
                                        r"CompositorMetal::composite|MetalCompositeLayers\b|present_update|"
                                        r"CGXGetDisplayDeviceSurface|CGXReleaseDisplayDeviceSurface|"
                                        r"WSGetCompositorForAccelerator|is_accelerated|set_acceleration_state|"
                                        r"WSMetalCompositorEnabled|CoreDisplay_UseIOPresentment|CompositorSW::Composite"):
                if (f, a) in visti or n >= 60:
                    continue
                visti.add((f, a))
                n += 1
                sky.racconto_attorno(f, a, nome)
            # le funzioni di QuartzCore chiamate da SkyLight (C, CARender*/CA*): quali e quante volte
            nomi = sorted(x for x in sky.chiamanti if re.match(r"^(CARender|CA[A-Z]|CA::)", x))
            print(f"== SkyLight: funzioni di Core Animation chiamate ({len(nomi)})")
            for x in nomi[:120]:
                fs = sky.chiamanti[x]
                print(f"  {x[:110]}: " + "; ".join(sky.nome_funzione(f)[:60] for f in sorted(fs)[:4]) +
                      (" ..." if len(fs) > 4 else ""))
            # i selettori di Objective-C delle funzioni della scelta in SkyLight (domande al dispositivo Metal)
            r = re.compile(RACCONTA["SkyLight"] + r"|CompositorMetal|MetalContext::Init|CDDisplay")
            per_sel = {}
            for f, d in sky.selettori.items():
                if r.search(sky.leggibile(sky.nomi.get(f, ""), 400)):
                    for s in d:
                        per_sel.setdefault(s, set()).add(f)
            print(f"== SkyLight: selettori usati dalle funzioni del compositore e della strada in software ({len(per_sel)})")
            for s in sorted(per_sel)[:200]:
                fs = sorted(per_sel[s])
                print(f"  {s}: " + "; ".join(sky.nome_funzione(f)[:60] for f in fs[:3]) + (" ..." if len(fs) > 3 else ""))
        except Exception as e:  # noqa: BLE001
            print(f"  SkyLight, punti: non riuscito: {type(e).__name__}: {e}")
    # i blocchi di dispatch_once delle scelte (il valore calcolato una volta sola)
    for corto, parole in (("CoreDisplay", r"UseIOPresentment\(\)|EnableWSAA\(\)"),
                          ("SkyLight", r"WSMetalCompositorEnabled|CGXGLDisplayDeviceAccelerator|WSGetCompositorForAccelerator|"
                                       r"WSSystemCanCompositeWithMetal$|HaveMetalCompositorForAccelerator")):
        a = analisi.get(corto)
        if a:
            try:
                a.blocchi(parole)
            except Exception as e:  # noqa: BLE001
                print(f"  {corto}, blocchi: non riuscito: {type(e).__name__}: {e}")
    # attorno alle stringhe delle scelte (preferenze di CoreDisplay e simili)
    for corto, parole in (("CoreDisplay", r"(?i)^(useIOP|enableWSAA|-disable_ws_acceleration$|IOAccelerator$|AccelCaps$|"
                                          r"IOAccelTypes$|disableIOP|forceIOP|SupportsIOPresentment$|WSAA$)"),
                          ("SkyLight", r"(?i)^(BootToMetalCompositor|WSAA|useIOP|enableWSAA|ForceSoftware|"
                                       r"Metal_|disable_ws)"),
                          ("IOPresentment", r"(?i)Unable to acquire capabilities|Valid ADGC|presentment object type|"
                                            r"unsupported|not supported")):
        a = analisi.get(corto)
        if not a:
            continue
        try:
            r = re.compile(parole)
            scelte = sorted(x for x in a.usi_stringa if r.search(x))
            print(f"== {corto}: stringhe delle scelte: {', '.join(scelte)[:250]}")
            n = 0
            for x in scelte:
                for f, dove in sorted(a.usi_stringa[x].items()):
                    for ia in dove[:3]:
                        if n < 40:
                            a.racconto_attorno(f, ia, f"stringa «{x}»", 0x80, 0x80)
                            n += 1
        except Exception as e:  # noqa: BLE001
            print(f"  {corto}, stringhe: non riuscito: {type(e).__name__}: {e}")
    qc = analisi.get("QuartzCore")
    if qc:
        try:
            for f, a, nome in qc.punti(r"SWContext::SWContext|new_sw_context|new_metal_context|"
                                       r"MetalContext::MetalContext")[:30]:
                qc.racconto_attorno(f, a, nome, 0xc0, 0x30)
        except Exception as e:  # noqa: BLE001
            print(f"  QuartzCore, punti: non riuscito: {type(e).__name__}: {e}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
