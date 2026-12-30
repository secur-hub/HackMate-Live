"""Schede NVIDIA Turing (10de:1e00-21ff, per esempio la GTX 1660) e NVClean in macOS 27: su quale uscita è il monitor.

NVClean (anathema-drivers, NVClean/src/nvos/kms.c) accende il «modo preferito» del primo monitor collegato. Con
l'HDMI quel modo può volere più di 340 MHz, cioè lo «scrambling» dell'HDMI 2.0, mai provato dagli autori (solo
DisplayPort): l'argomento di avvio ``nvc_60hz=1`` fa accendere invece 1920x1080 a 60 Hz (148,5 MHz, CTA-861 n. 16).
Con DisplayPort non serve: lì abbassa solo la risoluzione a 1920x1080.

Da dove si capisce l'uscita, in ordine:

1. «kms»: con un driver video nativo (nouveau) le prese sono in /sys/class/drm/cardN-HDMI-A-1, -DP-1, -DVI-D-1 con
   ``status`` e ``edid``. Sicuro.
2. «registri»: con «nomodeset» (avvio normale della live) le prese DRM non ci sono, ma il motore video della scheda
   ricorda come il firmware (GOP) ha acceso lo schermo: lo stato «armed» del canale core, SOR_SET_CONTROL(i) a
   0x680000 + 0x8000 + 0x300 + i*0x20 della BAR0 (open-gpu-kernel-modules: disp/v03_00/dev_disp.h
   NV_UDISP_FE_CHN_ARMED_BASEADR_CORE, class/clc57d.h NVC57D_SOR_SET_CONTROL; nouveau legge lo stesso). Il protocollo
   dice TMDS (HDMI, o DVI, o un adattatore passivo DisplayPort -> HDMI) o DisplayPort. Solo lettura, come
   igpu.panel_registers; sicuro se il valore è plausibile. Da confermare sul PC vero.
3. «dcb»: la tabella delle uscite della VBIOS (DCB 4.x e tabella dei connettori, puntatore a 0x36 dell'immagine PCI),
   letta dalla ROM della scheda solo in memoria: mai salvata, mai copiata nei rapporti. Dice quali prese ha la scheda,
   non quale è usata: decide solo se le prese sono di un tipo solo.
4. «edid»: l'EDID dello schermo di avvio passato dal firmware (boot_params, solo il blocco base): con EDID 1.4 il
   monitor dice se l'ingresso è HDMI, DVI o DisplayPort. Un indizio.

Se nessuna basta l'uscita è «sconosciuto» e ``question()`` dà la domanda semplice per la guida, con la risposta
dedotta proposta per prima. Mai eccezioni.

Per gli script di prova: ``args_with_nvclean()`` aggiunge gli argomenti a una riga di xargs, ``add_to_xargs()`` li
scrive in \\anathema\\xargs-try.txt; da riga di comando ``python3 -m hwprobe.nvidia --aggiungi FILE``.
"""
from __future__ import annotations

import argparse
import json
import mmap
import os
import struct
import sys

from .i18n import _
from .igpu import boot_edid

TURING_FIRST, TURING_LAST = 0x1E00, 0x21FF
NVC_60HZ = "nvc_60hz=1"
HDMI14_MAX_KHZ = 340000                    # oltre, l'HDMI vuole lo scrambling dell'HDMI 2.0

# BAR0: stato «armed» del canale core del motore video (Volta/Turing, NVDisplay 3.0)
ARMED_CORE = 0x680000 + 0x8000
SOR_SET_CONTROL = 0x300
SOR_STRIDE = 0x20
SOR_MAX = 8
SOR_FIELDS = 0x00310FFF                    # OWNER_MASK 7:0, PROTOCOL 11:8, DE_SYNC_POLARITY 16, PIXEL_REPLICATE 21:20
SOR_PROTOCOL = {0: "lvds", 1: "tmds", 2: "tmds", 5: "tmds_dual", 8: "dp", 9: "dp", 0xA: "dsi", 0xC: "frl"}
BAR0_NEEDED = ARMED_CORE + SOR_SET_CONTROL + SOR_MAX * SOR_STRIDE

# VBIOS: DCB 4.x (nouveau, nvkm/subdev/bios/dcb.c e conn.c; open-gpu-kernel-modules rom_nvswitch.h)
DCB_POINTER = 0x36
DCB_SIGNATURE = 0x4EDCBDCB
DCB_CONNECTORS = 0x14
DCB_TYPES = {0x0: "analog", 0x1: "tv", 0x2: "tmds", 0x3: "lvds", 0x6: "dp", 0x8: "wfd"}
DCB_EOL, DCB_UNUSED = 0xE, 0xF
CONNECTOR_TYPES = {0x00: "vga", 0x30: "dvi", 0x31: "dvi", 0x38: "dvi", 0x39: "dvi", 0x40: "lvds", 0x41: "lvds",
                   0x46: "dp", 0x47: "edp", 0x48: "dp", 0x60: "hdmi", 0x61: "hdmi", 0x63: "hdmi", 0x64: "dp",
                   0x65: "dp", 0x71: "usb-c"}
ROM_MAX = 2 * 1024 * 1024

# prese DRM (nome del connettore di Linux) -> tipo
KMS_KINDS = (("HDMI-A-", "hdmi"), ("HDMI-B-", "hdmi"), ("DP-", "dp"), ("eDP-", "edp"), ("DVI-D-", "dvi"),
             ("DVI-I-", "dvi"), ("VGA-", "vga"), ("USB-C-", "usb-c"))
EDID_HEADER = b"\x00\xff\xff\xff\xff\xff\xff\x00"
EDID_INTERFACE = {1: "dvi", 2: "hdmi", 3: "hdmi", 5: "dp"}
OUI_HDMI, OUI_HDMI_FORUM = 0x000C03, 0xC45DD8

OUTPUTS = ("hdmi", "dp", "dvi", "tmds", "nessuno", "sconosciuto")


# --------------------------------------------------------------------------
def _read(path: str, size: int = -1) -> bytes:
    try:
        with open(path, "rb") as fh:
            return fh.read(size)
    except OSError:
        return b""


def _text(root: str, *parts: str) -> str:
    return _read(os.path.join(root, *parts)).decode("ascii", "replace").strip()


def is_turing(device) -> bool:
    """Vero per gli identificativi PCI delle Turing che NVClean riconosce (10de:1e00-21ff; GTX 1660 = 2184)."""
    try:
        dev = int(str(device), 16) if isinstance(device, str) else int(device)
    except ValueError:
        return False
    return TURING_FIRST <= dev <= TURING_LAST


def find_turing(root: str = "/") -> dict | None:
    """La prima scheda video NVIDIA Turing sotto ``root``, None se non c'è."""
    base = os.path.join(root, "sys/bus/pci/devices")
    try:
        names = sorted(os.listdir(base))
    except OSError:
        return None
    for dev in names:
        rd = lambda name: _text(base, dev, name).lower()  # noqa: E731
        if rd("vendor") == "0x10de" and rd("class").startswith("0x03") and is_turing(rd("device")):
            return {"bdf": dev, "device": rd("device"), "subsystem_vendor": rd("subsystem_vendor"),
                    "subsystem_device": rd("subsystem_device"), "boot_vga": rd("boot_vga") == "1"}
    return None


# --------------------------------------------------------------------------
# EDID
def edid_info(edid: bytes) -> dict:
    """Cosa dice l'EDID sull'ingresso e sul modo preferito, senza numero di serie né nome. {} se non è un EDID.

    {'interface': 'hdmi'|'dvi'|'dp'|'' (solo EDID 1.4), 'hdmi': blocco HDMI nell'estensione CTA, 'hdmi20': blocco
     dell'HDMI Forum (HDMI 2.0), 'max_tmds_mhz', 'preferred': {'width', 'height', 'hz', 'pclk_khz'}}"""
    if len(edid) < 128 or edid[:8] != EDID_HEADER:
        return {}
    out: dict = {"interface": "", "hdmi": False, "hdmi20": False, "max_tmds_mhz": 0, "preferred": {}}
    if edid[18] == 1 and edid[19] >= 4 and edid[20] & 0x80:
        out["interface"] = EDID_INTERFACE.get(edid[20] & 0x0F, "")
    d = edid[54:72]
    pclk = struct.unpack_from("<H", d, 0)[0] * 10
    if pclk:
        ha, hb = d[2] | (d[4] & 0xF0) << 4, d[3] | (d[4] & 0x0F) << 8
        va, vb = d[5] | (d[7] & 0xF0) << 4, d[6] | (d[7] & 0x0F) << 8
        total = (ha + hb) * (va + vb)
        out["preferred"] = {"width": ha, "height": va, "pclk_khz": pclk,
                            "hz": round(pclk * 1000 / total, 2) if total else 0}
    for n in range(1, min(edid[126], (len(edid) - 128) // 128) + 1):
        ext = edid[n * 128:(n + 1) * 128]
        if ext[0] != 0x02 or ext[2] < 4:
            continue
        i, end = 4, min(ext[2], 127)
        while i < end:
            tag, size = ext[i] >> 5, ext[i] & 0x1F
            block = ext[i + 1:i + 1 + size]
            if tag == 3 and size >= 3:
                oui = block[0] | block[1] << 8 | block[2] << 16
                if oui == OUI_HDMI:
                    out["hdmi"] = True
                elif oui == OUI_HDMI_FORUM:
                    out["hdmi20"] = True
                    if size >= 5:
                        out["max_tmds_mhz"] = block[4] * 5
            i += 1 + size
    return out


# --------------------------------------------------------------------------
# 1. prese DRM (driver video nativo)
def kms_connectors(root: str, bdf: str) -> list[dict]:
    """Le prese DRM della scheda ``bdf``: [{'name', 'kind', 'connected', 'edid': edid_info()}]. [] senza driver."""
    base = os.path.join(root, "sys/class/drm")
    try:
        names = sorted(os.listdir(base))
    except OSError:
        return []
    out = []
    for name in names:
        card, sep, conn = name.partition("-")
        if not sep or not card.startswith("card"):
            continue
        dev = os.path.realpath(os.path.join(base, card, "device"))
        if os.path.basename(dev) != bdf:
            continue
        kind = next((k for prefix, k in KMS_KINDS if conn.startswith(prefix)), "other")
        status = _text(base, name, "status")
        info = edid_info(_read(os.path.join(base, name, "edid"), 32768))
        out.append({"name": conn, "kind": kind, "connected": status == "connected", "edid": info})
    return out


# --------------------------------------------------------------------------
# 2. registri del motore video (stato lasciato dal firmware)
def sor_states(root: str, bdf: str) -> list[dict] | None:
    """Le uscite (SOR) accese, dallo stato «armed» del canale core: [{'sor', 'heads', 'protocol', 'raw'}].
    [] se nessuna è accesa, None se i registri non si leggono o i valori non sono plausibili. Solo lettura."""
    dev = os.path.join(root, "sys/bus/pci/devices", bdf)
    cfg = _read(os.path.join(dev, "config"), 64)
    if len(cfg) < 6 or not cfg[4] & 2:                    # PCI_COMMAND: la memoria della scheda non risponde
        return None
    if _text(dev, "power_state") not in ("", "D0", "unknown"):
        return None
    try:
        with open(os.path.join(dev, "resource0"), "rb") as fh:
            if os.fstat(fh.fileno()).st_size < BAR0_NEEDED:
                return None
            with mmap.mmap(fh.fileno(), BAR0_NEEDED, access=mmap.ACCESS_READ) as area:
                with memoryview(area) as view, view.cast("I") as words:      # parole intere, come le vuole la scheda
                    raw = [words[(ARMED_CORE + SOR_SET_CONTROL + i * SOR_STRIDE) // 4] for i in range(SOR_MAX)]
    except (OSError, ValueError):
        return None
    out = []
    for i, value in enumerate(raw):
        if value & ~SOR_FIELDS:                           # 0xbadf...., 0xffffffff: errore del bus della scheda
            return None
        heads = value & 0xFF
        if not heads:
            continue
        protocol = SOR_PROTOCOL.get((value >> 8) & 0xF)
        if protocol is None:
            return None
        out.append({"sor": i, "heads": heads, "protocol": protocol, "raw": f"0x{value:08x}"})
    return out


# --------------------------------------------------------------------------
# 3. tabella delle uscite della VBIOS (DCB), solo in memoria
def read_rom(root: str, bdf: str) -> bytes:
    """La ROM della scheda, solo in memoria (mai scritta su disco). Su un PC vero il file «rom» va acceso un momento
    (echo 1 / echo 0, come hml-salva-vbios); in un albero di prova si legge e basta. b"" se non si legge."""
    path = os.path.join(root, "sys/bus/pci/devices", bdf, "rom")
    data = _read(path, ROM_MAX)
    if data or os.path.realpath(root) != "/":
        return data
    try:
        with open(path, "w", encoding="ascii") as fh:
            fh.write("1")
    except OSError:
        return b""
    try:
        return _read(path, ROM_MAX)
    finally:
        try:
            with open(path, "w", encoding="ascii") as fh:
                fh.write("0")
        except OSError:
            pass


def _pci_image(rom: bytes) -> bytes:
    """L'immagine PCI NVIDIA (55 AA, struttura PCIR con fornitore 10de) dentro la ROM; b"" se non c'è."""
    for off in range(0, max(len(rom) - 0x1C, 0), 512):
        if rom[off:off + 2] != b"\x55\xaa":
            continue
        p = off + struct.unpack_from("<H", rom, off + 0x18)[0]
        if rom[p:p + 4] == b"PCIR" and struct.unpack_from("<H", rom, p + 4)[0] == 0x10DE:
            return rom[off:]
    return b""


def parse_dcb(rom: bytes) -> dict:
    """Le uscite della scheda dalla DCB della VBIOS: {'version', 'outputs': [{'type', 'connector', 'kind'}],
    'kinds': tipi di presa ('hdmi', 'dp', 'dvi', ...)}. Mai eccezioni: {'error': ...} se non si legge."""
    img = _pci_image(rom)
    if not img:
        return {"error": "no PCI image"}

    def u8(o):
        return img[o] if 0 <= o < len(img) else 0

    def u16(o):
        return struct.unpack_from("<H", img, o)[0] if 0 <= o <= len(img) - 2 else 0

    def u32(o):
        return struct.unpack_from("<I", img, o)[0] if 0 <= o <= len(img) - 4 else 0

    dcb = u16(DCB_POINTER)
    ver = u8(dcb)
    if not dcb or not 0x30 <= ver < 0x42 or u32(dcb + 6) != DCB_SIGNATURE:
        return {"error": "no DCB"}
    hdr, cnt, size = u8(dcb + 1), u8(dcb + 2), u8(dcb + 3)
    conn = u16(dcb + DCB_CONNECTORS)
    ctypes: list[int] = []
    if conn and u8(conn) in (0x30, 0x40):
        chdr, ccnt, csize = u8(conn + 1), u8(conn + 2), u8(conn + 3)
        ctypes = [u8(conn + chdr + n * csize) for n in range(ccnt)] if csize else []
    out = {"version": f"{ver >> 4}.{ver & 0xF}", "outputs": [], "kinds": []}
    for n in range(cnt if size >= 8 else 0):
        word = u32(dcb + hdr + n * size)
        otype = word & 0xF
        if otype == DCB_EOL:
            break
        if otype == DCB_UNUSED:
            continue
        index = (word >> 12) & 0xF
        ctype = ctypes[index] if index < len(ctypes) else 0xFF
        kind = CONNECTOR_TYPES.get(ctype, "" if ctype == 0xFF else f"0x{ctype:02x}")
        out["outputs"].append({"type": DCB_TYPES.get(otype, f"0x{otype:x}"), "connector": index, "kind": kind})
    out["kinds"] = sorted({o["kind"] for o in out["outputs"] if o["kind"]})
    return out


# --------------------------------------------------------------------------
def _from_kinds(kinds: set) -> str:
    """Un'uscita sola fra tante prese collegate: con un HDMI vince l'HDMI (NVClean prende il primo monitor)."""
    for kind in ("hdmi", "tmds", "dvi", "dp"):
        if kind in kinds:
            return kind
    return "sconosciuto"


def nvclean_for(output: str) -> str | None:
    """Gli argomenti di NVClean per un'uscita: "nvc_60hz=1" (HDMI, o TMDS senza sapere se HDMI o DVI), "" (niente:
    DisplayPort, DVI, nessun monitor), None se l'uscita non si sa."""
    if output in ("hdmi", "tmds"):
        return NVC_60HZ
    if output in ("dp", "dvi", "nessuno"):
        return ""
    return None


def display_output(root: str = "/", registers: bool = True, rom: bool = True) -> dict:
    """Su quale uscita della Turing è il monitor e cosa dare a NVClean. {} senza una Turing. Mai eccezioni.

    {'gpu', 'output': 'hdmi'|'dp'|'dvi'|'tmds' (HDMI o DVI)|'nessuno'|'sconosciuto', 'source': 'kms'|'registri'|
     'dcb'|'edid'|'', 'certain', 'monitors', 'nvclean': "nvc_60hz=1"|""|None (non si sa), 'proposal': 'hdmi'|'dp',
     'preferred': modo preferito dall'EDID, 'connectors', 'sors', 'dcb_kinds', 'edid_interface'}"""
    try:
        return _display_output(root, registers, rom)
    except Exception as exc:  # noqa: BLE001 - un rapporto senza questa riga, mai un errore
        return {"output": "sconosciuto", "source": "", "certain": False, "nvclean": None, "proposal": "hdmi",
                "error": f"{type(exc).__name__}: {exc}"}


def _display_output(root: str, registers: bool, rom: bool) -> dict:
    gpu = find_turing(root)
    if not gpu:
        return {}
    doc: dict = {"gpu": gpu, "output": "sconosciuto", "source": "", "certain": False, "monitors": 0,
                 "preferred": {}, "connectors": [], "sors": None, "dcb_kinds": [], "edid_interface": ""}
    boot = edid_info(boot_edid(root))
    doc["edid_interface"] = boot.get("interface", "")
    doc["preferred"] = boot.get("preferred", {})

    conns = kms_connectors(root, gpu["bdf"])
    doc["connectors"] = [{"name": c["name"], "kind": c["kind"], "connected": c["connected"]} for c in conns]
    on = [c for c in conns if c["connected"]]
    if conns:                                             # driver video nativo: le prese dicono tutto
        kinds = set()
        for c in on:
            kind = c["kind"]
            if kind == "dp" and (c["edid"].get("hdmi") or c["edid"].get("interface") == "hdmi"):
                kind = "hdmi"                             # adattatore passivo DisplayPort -> HDMI: è HDMI
            kinds.add(kind)
        if on and on[0]["edid"].get("preferred"):
            doc["preferred"] = on[0]["edid"]["preferred"]
        output = _from_kinds(kinds) if on else "nessuno"
        doc.update(output=output, source="kms", certain=output != "sconosciuto", monitors=len(on))
    elif registers:
        doc["sors"] = sor_states(root, gpu["bdf"])
    iface = doc["edid_interface"]

    def card_kinds() -> set:
        """Le prese della scheda dalla VBIOS, lette una volta sola e solo se servono."""
        if rom and "dcb_read" not in doc:
            doc["dcb_read"] = True
            doc["dcb_kinds"] = parse_dcb(read_rom(root, gpu["bdf"])).get("kinds", [])
        return set(doc["dcb_kinds"])

    sors = doc["sors"]
    # nessuna uscita accesa su una scheda che ha mostrato l'avvio: i registri non dicono il vero, non si usano
    if not doc["certain"] and sors is not None and (sors or not gpu["boot_vga"]):
        kinds = set()
        for s in sors:
            if s["protocol"] == "dp":
                kinds.add("dp")
            elif s["protocol"] == "tmds_dual":
                kinds.add("dvi")                          # due canali TMDS: solo il DVI dual link
            elif s["protocol"] in ("tmds", "frl"):
                # HDMI o DVI: lo dice l'EDID, o la scheda senza prese DVI (un adattatore DisplayPort -> HDMI è HDMI)
                if iface in ("hdmi", "dvi"):
                    kinds.add(iface)
                else:
                    has = card_kinds()
                    kinds.add("hdmi" if has and "dvi" not in has else "tmds")
        output = _from_kinds(kinds) if sors else "nessuno"
        doc.update(output=output, source="registri", certain=output != "sconosciuto", monitors=len(sors))
    if not doc["certain"]:
        has = card_kinds()
        screens = has & {"hdmi", "dp", "dvi"}
        if len(screens) == 1 and (not iface or iface in screens):
            doc.update(output=next(iter(screens)), source="dcb")
        elif iface and (not screens or iface in screens):
            doc.update(output=iface, source="edid")
    doc.pop("dcb_read", None)
    doc["nvclean"] = nvclean_for(doc["output"])
    doc["proposal"] = "dp" if doc["output"] == "dp" else "hdmi"
    return doc


# --------------------------------------------------------------------------
# Per gli script di prova
def nvclean_args(doc: dict, unknown_as_hdmi: bool = True) -> list[str]:
    """Gli argomenti di avvio di NVClean da aggiungere per questo monitor: ["nvc_60hz=1"] o [].

    Se l'uscita non è sicura (sconosciuta, o solo dedotta da VBIOS o EDID) e ``unknown_as_hdmi`` è vero (il default)
    si mette ``nvc_60hz=1``: con DisplayPort costa solo la risoluzione (1920x1080), con HDMI evita lo scrambling
    mai provato. Con ``unknown_as_hdmi`` falso vale la deduzione, e niente se non c'è. Senza Turing ({}): []."""
    if not doc:                                           # nessuna Turing: niente NVClean
        return []
    value = doc.get("nvclean")
    if unknown_as_hdmi and not doc.get("certain"):
        return [NVC_60HZ]
    return [value] if value else []


def args_with_nvclean(args: str, extra: list[str]) -> str:
    """La riga di xargs con gli argomenti di NVClean in ``extra`` (per esempio ["nvc_60hz=1"]): un argomento con lo
    stesso nome già nella riga viene sostituito, gli altri restano nello stesso ordine. Con extra [] torna uguale."""
    names = {e.split("=", 1)[0] for e in extra}
    kept = [t for t in args.split() if t.split("=", 1)[0] not in names]
    return " ".join(kept + list(extra))


def add_to_xargs(path: str, extra: list[str] | None = None, root: str = "/") -> str:
    """Aggiunge gli argomenti di NVClean al file ``path`` (di solito ...\\anathema\\xargs-try.txt, la partenza
    unica): se il file non c'è parte dalla riga di xargs.txt nella stessa cartella. ``extra`` None = quelli
    consigliati per questo PC (nvclean_args(display_output(root))). Scrive un file temporaneo, lo rinomina e
    rilegge; restituisce la riga scritta. OSError se non si può scrivere o se la riga riletta è diversa."""
    if extra is None:
        extra = nvclean_args(display_output(root))
    folder = os.path.dirname(os.path.abspath(path))
    current = _read(path).decode("utf-8", "replace").strip()
    if not current and not os.path.exists(path):
        current = _read(os.path.join(folder, "xargs.txt")).decode("utf-8", "replace").strip()
    line = args_with_nvclean(current, extra)
    tmp = os.path.join(folder, "xargs-nvc.tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(line + "\n")
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)
    if _read(path).decode("utf-8", "replace").strip() != line:
        raise OSError(f"{os.path.basename(path)}: reread differs")
    return line


# --------------------------------------------------------------------------
# Testi
def _output_name(output: str) -> str:
    return {"hdmi": "HDMI", "dp": "DisplayPort", "dvi": "DVI", "tmds": _("HDMI o DVI"),
            "nessuno": _("nessun monitor"), "sconosciuto": _("non determinata")}.get(output, output)


def _source_name(source: str) -> str:
    return {"kms": _("prese del driver video"), "registri": _("registri della scheda"),
            "dcb": _("prese della scheda nella VBIOS"), "edid": _("EDID del monitor")}.get(source, source)


def summary_value(doc: dict) -> str:
    """Il valore della riga «Monitor sulla NVIDIA» del rapporto hardware, "" senza una Turing."""
    if not doc or "output" not in doc:
        return ""
    out = doc["output"]
    text = _output_name(out)
    if doc.get("source"):
        sure = _("sicuro") if doc.get("certain") else _("probabile")
        text += f" ({_source_name(doc['source'])}, {sure})"
    p = doc.get("preferred") or {}
    if p.get("width"):
        text += " — " + _("modo preferito {w}x{h} a {hz} Hz, {mhz} MHz").format(
            w=p["width"], h=p["height"], hz=round(p.get("hz") or 0), mhz=round(p["pclk_khz"] / 1000, 1))
    value = doc.get("nvclean")
    if value is None:
        text += " — " + _("per NVClean: da chiedere (HDMI: {arg})").format(arg=NVC_60HZ)
    elif value:
        text += " — " + _("per NVClean: {args}").format(args=value)
    elif out != "nessuno":
        text += " — " + _("per NVClean: nessun argomento")
    else:
        text += " — " + _("collega il monitor alla scheda NVIDIA")
    return text


def question(doc: dict) -> dict:
    """La domanda per la guida quando l'uscita non è sicura: {'text', 'choices': [(codice, testo)], 'proposal'},
    con la risposta dedotta per prima. {} se l'uscita è già sicura."""
    if not doc or doc.get("certain"):
        return {}
    proposal = doc.get("proposal") or "hdmi"
    choices = [("hdmi", "HDMI"), ("dp", "DisplayPort")]
    if proposal == "dp":
        choices.reverse()
    choices.append(("non_so", _("Non lo so")))
    return {"text": _("Il monitor è collegato alla scheda NVIDIA con un cavo HDMI o DisplayPort?"),
            "choices": choices, "proposal": proposal}


def answer_args(answer: str) -> list[str]:
    """Gli argomenti di NVClean per la risposta alla domanda: "hdmi" e "non_so" -> ["nvc_60hz=1"], "dp" -> []."""
    return [] if answer == "dp" else [NVC_60HZ]


# --------------------------------------------------------------------------
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python3 -m hwprobe.nvidia",
                                 description=_("Uscita della scheda NVIDIA Turing e argomenti di NVClean."))
    ap.add_argument("--root", default="/", help=_("albero da leggere (prove)"))
    ap.add_argument("--json", action="store_true", help=_("risultato completo in JSON"))
    ap.add_argument("--aggiungi", metavar="FILE", help=_("aggiunge gli argomenti consigliati a FILE (xargs-try.txt)"))
    ap.add_argument("--sconosciuto", choices=("hdmi", "niente"), default="hdmi",
                    help=_("cosa fare se l'uscita non si sa (default: come HDMI)"))
    args = ap.parse_args(argv)
    doc = display_output(args.root)
    extra = nvclean_args(doc, args.sconosciuto == "hdmi") if doc else []
    if args.json:
        json.dump({**doc, "args": extra}, sys.stdout, indent=2, ensure_ascii=False)
        print()
    else:
        print(summary_value(doc) or _("Nessuna scheda NVIDIA Turing."))
    if args.aggiungi:
        if not doc:
            return 1
        line = add_to_xargs(args.aggiungi, extra, args.root)
        print(line, file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())


__all__ = ["add_to_xargs", "answer_args", "args_with_nvclean", "display_output", "edid_info", "find_turing",
           "is_turing", "kms_connectors", "nvclean_args", "nvclean_for", "parse_dcb", "question", "read_rom",
           "sor_states", "summary_value"]
