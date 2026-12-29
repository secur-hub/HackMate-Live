"""Grafica integrata Intel, per la ricerca sui driver di Tahoe in macOS 27 (Anathema).

Legge la tabella video del BIOS (VBT) dalla OpRegion della scheda grafica: quali uscite ci sono, se sono HDMI o
DisplayPort, su quale canale AUX e se il BIOS indica un convertitore LSPCON (DisplayPort -> HDMI 2.0, come sui
NUC8). Più la memoria che il BIOS riserva alla scheda, l'EDID dello schermo di avvio e, su Skylake e Kaby Lake,
qualche registro dello schermo interno. Solo lettura: nessun registro della scheda viene scritto. La live parte con «nomodeset», quindi il driver
Intel di Linux non è caricato e il convertitore resta come lo ha lasciato il BIOS.

Formati dal driver i915 di Linux (intel_opregion.c, intel_vbt_defs.h, intel_bios.c).
"""
from __future__ import annotations

import base64
import hashlib
import json
import mmap
import os
import struct

from .i18n import _

OPREGION_SIGNATURE = b"IntelGraphicsMem"
OPREGION_SIZE = 8 * 1024
OPREGION_VBT_OFFSET = 0x400
ASLE_RVDA = 0x300 + 186          # struct opregion_asle: rvda (u64), poi rvds (u32)
ASLE_RVDS = 0x300 + 194
VBT_SIGNATURE = b"$VBT"
BDB_SIGNATURE = b"BIOS_DATA_BLOCK"
BDB_GENERAL_DEFINITIONS = 2
BDB_MIPI_SEQUENCE = 53

GGC = 0x50                       # Graphics Control, spazio di configurazione PCI
STOLEN_MIN_MB = 64               # sotto, la piattaforma 0x59160000 dei driver di Apple può non starci
EDID_HEADER = b"\x00\xff\xff\xff\xff\xff\xff\x00"
BOOT_PARAMS_EDID = 0x140         # struct boot_params di Linux x86: edid_info
REGISTERS_SIZE = 0xC9000
# Skylake/Kaby Lake (i915_reg.h): alimentazione del pannello, retroilluminazione e uscita dello schermo interno.
PANEL_REGISTERS = {"PP_STATUS": 0xC7200, "PP_CONTROL": 0xC7204, "PP_ON_DELAYS": 0xC7208, "PP_OFF_DELAYS": 0xC720C,
                   "PP_DIVISOR": 0xC7210, "BLC_PWM_CTL1": 0xC8250, "BLC_PWM_CTL2": 0xC8254, "DDI_BUF_CTL_A": 0x64000}

DVO_PORTS = {0: ("HDMI", "A"), 1: ("HDMI", "B"), 2: ("HDMI", "C"), 3: ("HDMI", "D"), 4: ("LVDS", ""),
             5: ("TV", ""), 6: ("VGA", ""), 7: ("DP", "B"), 8: ("DP", "C"), 9: ("DP", "D"), 10: ("DP", "A"),
             11: ("DP", "E"), 12: ("HDMI", "E"), 13: ("DP", "F"), 14: ("HDMI", "F")}
AUX = {0x40: "A", 0x10: "B", 0x20: "C", 0x30: "D", 0x50: "E", 0x60: "F"}
DEVICE_TYPE_DISPLAYPORT = 1 << 2
DEVICE_TYPE_TMDS = 1 << 4
DEVICE_TYPE_NOT_HDMI = 1 << 11
DEVICE_TYPE_INTERNAL = 1 << 12


def find_gpu(root: str = "/") -> dict | None:
    """La scheda grafica Intel (classe display, fornitore 8086) sotto ``root``."""
    base = os.path.join(root, "sys/bus/pci/devices")
    try:
        names = sorted(os.listdir(base))
    except OSError:
        return None

    def rd(dev: str, name: str) -> str:
        try:
            with open(os.path.join(base, dev, name), encoding="ascii") as fh:
                return fh.read().strip()
        except OSError:
            return ""

    for dev in names:
        if rd(dev, "vendor").lower() == "0x8086" and rd(dev, "class").lower().startswith("0x03"):
            return {"bdf": dev, "device": rd(dev, "device").lower(), "subsystem_vendor": rd(dev, "subsystem_vendor").lower(),
                    "subsystem_device": rd(dev, "subsystem_device").lower(), "revision": rd(dev, "revision").lower()}
    return None


def read_config(root: str, bdf: str) -> bytes:
    """Lo spazio di configurazione PCI della scheda (i primi 256 byte), b"" se non si legge."""
    try:
        with open(os.path.join(root, "sys/bus/pci/devices", bdf, "config"), "rb") as fh:
            return fh.read(256)
    except OSError:
        return b""


def read_asls(root: str, bdf: str) -> int:
    """L'indirizzo della OpRegion (registro ASLS, 0xFC dello spazio di configurazione PCI): 0 se non si legge."""
    cfg = read_config(root, bdf)
    return struct.unpack_from("<I", cfg, 0xFC)[0] if len(cfg) >= 0x100 else 0


def stolen_memory(cfg: bytes) -> dict:
    """Memoria riservata dal BIOS alla grafica (registro GGC, 0x50; Skylake e successivi, come intel-gtt di Linux)."""
    if len(cfg) < 0x52:
        return {}
    ggc = struct.unpack_from("<H", cfg, GGC)[0]
    gms = ggc >> 8
    return {"ggc": f"0x{ggc:04x}", "gms": f"0x{gms:02x}", "stolen_mb": gms * 32 if gms < 0xF0 else (gms - 0xF0 + 1) * 4}


def edid_without_serial(edid: bytes) -> bytes:
    """Il blocco principale dell'EDID senza numero di serie (campo e descrittore 0xFF); b"" se non è un EDID."""
    if len(edid) < 128 or edid[:8] != EDID_HEADER:
        return b""
    out = bytearray(edid[:128])
    out[12:16] = bytes(4)
    for i in (54, 72, 90, 108):
        if out[i:i + 3] == b"\0\0\0" and out[i + 3] == 0xFF:
            out[i + 5:i + 18] = b"\n" + b" " * 12
    out[126] = 0                                 # le estensioni non si copiano: potrebbero ripetere il numero di serie
    out[127] = -sum(out[:127]) & 0xFF
    return bytes(out)


def boot_edid(root: str = "/") -> bytes:
    """L'EDID dello schermo usato all'avvio, come il firmware lo ha passato a Linux (senza driver Intel non ce n'è un
    altro), già senza numero di serie. b"" se il firmware non l'ha dato."""
    try:
        with open(os.path.join(root, "sys/kernel/boot_params/data"), "rb") as fh:
            return edid_without_serial(fh.read(BOOT_PARAMS_EDID + 128)[BOOT_PARAMS_EDID:])
    except OSError:
        return b""


def panel_registers(root: str, bdf: str, cfg: bytes) -> dict:
    """I registri dello schermo interno lasciati dal BIOS, {} se la scheda è spenta o non si leggono."""
    if len(cfg) < 6 or not cfg[4] & 2:            # bit 1 di PCI_COMMAND: la memoria della scheda risponde
        return {}
    if _sysfs(root, "bus/pci/devices", bdf, "power_state") not in ("", "D0", "unknown"):
        return {}
    out = {}
    try:
        with open(os.path.join(root, "sys/bus/pci/devices", bdf, "resource0"), "rb") as fh:
            with mmap.mmap(fh.fileno(), REGISTERS_SIZE, access=mmap.ACCESS_READ) as area:
                with memoryview(area) as view, view.cast("I") as words:      # parole intere, come le vuole la scheda
                    for name, offset in PANEL_REGISTERS.items():
                        out[f"{name} 0x{offset:05X}"] = f"0x{words[offset // 4]:08x}"
    except (OSError, ValueError):
        return {}
    return {} if all(v == "0xffffffff" for v in out.values()) else out


def read_mem(path: str, addr: int, size: int) -> bytes:
    """Legge ``size`` byte all'indirizzo fisico ``addr`` (da /dev/mem, o da un file di prova). b"" se non si può."""
    try:
        fd = os.open(path, os.O_RDONLY)
    except OSError:
        return b""
    try:
        return os.pread(fd, size, addr)
    except OSError:
        return b""
    finally:
        os.close(fd)


def vbt_from_opregion(op: bytes, asls: int, mem: str) -> tuple[bytes, str]:
    """(VBT, da dove) dalla OpRegion: dalla zona RVDA (OpRegion 2.0+) o dalla casella 4."""
    if len(op) < OPREGION_SIZE or op[:16] != OPREGION_SIGNATURE:
        return b"", ""
    minor, major = op[22], op[23]
    rvda, rvds = struct.unpack_from("<QI", op, ASLE_RVDA)
    if major >= 2 and rvda and rvds:
        addr = asls + rvda if (major > 2 or minor >= 1) else rvda
        raw = read_mem(mem, addr, min(rvds, 64 * 1024))
        if raw[:4] == VBT_SIGNATURE:
            return raw, "RVDA"
    raw = op[OPREGION_VBT_OFFSET:]
    if raw[:4] == VBT_SIGNATURE:
        size = struct.unpack_from("<H", raw, 24)[0]
        return raw[:size] if 0 < size <= len(raw) else raw, "mailbox 4"
    return b"", ""


def _blocks(bdb: bytes, header_size: int, bdb_size: int):
    i = header_size
    end = min(bdb_size, len(bdb))
    while i + 3 <= end:
        bid = bdb[i]
        size = struct.unpack_from("<H", bdb, i + 1)[0]
        if bid == BDB_MIPI_SEQUENCE and i + 8 <= end and bdb[i + 3] >= 3:
            size = struct.unpack_from("<I", bdb, i + 4)[0]
        data = bdb[i + 3:i + 3 + size]
        yield bid, data
        if size == 0:
            break
        i += 3 + size


def parse_vbt(vbt: bytes) -> dict:
    """Versione della VBT e uscite (child device) del blocco 2. Mai eccezioni: {'error': ...} se non si legge."""
    if len(vbt) < 48 or vbt[:4] != VBT_SIGNATURE:
        return {"error": "no $VBT"}
    bdb_off = struct.unpack_from("<I", vbt, 28)[0]
    bdb = vbt[bdb_off:]
    if bdb[:15] != BDB_SIGNATURE:
        return {"error": "no BIOS_DATA_BLOCK"}
    version, header_size, bdb_size = struct.unpack_from("<HHH", bdb, 16)
    out = {"version": version, "children": []}
    for bid, data in _blocks(bdb, header_size, bdb_size):
        if bid != BDB_GENERAL_DEFINITIONS or len(data) < 5:
            continue
        csize = data[4]
        if csize < 27:
            out["error"] = f"child_dev_size {csize}"
            break
        for n in range((len(data) - 5) // csize):
            c = data[5 + n * csize:5 + (n + 1) * csize]
            dtype = struct.unpack_from("<H", c, 2)[0]
            if not dtype:
                continue
            kind, letter = DVO_PORTS.get(c[16], (f"DVO {c[16]}", ""))
            newer = version >= 158
            # come il driver i915: dal tipo di dispositivo (i bit di supporto del byte 24 spesso sono vuoti)
            hdmi = bool(dtype & DEVICE_TYPE_TMDS and not dtype & DEVICE_TYPE_NOT_HDMI) or (newer and bool(c[24] & 1))
            dp = bool(dtype & DEVICE_TYPE_DISPLAYPORT) or (newer and bool(c[24] & 2))
            out["children"].append({
                "handle": f"0x{struct.unpack_from('<H', c, 0)[0]:04x}", "device_type": f"0x{dtype:04x}",
                "port": f"{kind} {letter}".strip(), "letter": letter, "hdmi": hdmi, "dp": dp,
                "internal": bool(dtype & DEVICE_TYPE_INTERNAL),
                "lspcon": bool(c[23] & 4) if version >= 192 else False,
                "aux": AUX.get(c[25], f"0x{c[25]:02x}" if c[25] else ""),
                "ddc_pin": f"0x{c[19]:02x}", "hpd_invert": bool(c[23] & 16) if version >= 196 else False,
                "hdmi_level_shifter": (c[5] & 0x1F) if newer else None,
                "raw": c.hex()})
    return out


def hdmi_outputs(vbt: dict) -> str:
    """Le uscite da dichiarare HDMI nel driver dello schermo di Apple (Skylake/Kaby Lake), dalla tabella del BIOS:
    le prese solo HDMI (non DisplayPort, non interne, senza convertitore LSPCON) fra B, C e D. «BCD» (tutte) se la
    tabella non si legge, «no» se le prese HDMI non ci sono (solo DisplayPort: restano DisplayPort)."""
    kids = (vbt or {}).get("children")
    if not kids:
        return "BCD"
    pure = sorted({c["letter"] for c in kids
                   if c.get("hdmi") and not c.get("dp") and not c.get("internal") and not c.get("lspcon")
                   and c.get("letter") in ("B", "C", "D")})
    return "".join(pure) or "no"


# --------------------------------------------------------------------------
# Driver grafici Intel di Tahoe in macOS 27 (tools/ricerca-igpu): quale variante va su questo computer.
# Chassis SMBIOS dei portatili (portable, laptop, notebook, hand held, sub notebook, tablet, convertible, detachable).
LAPTOP_CHASSIS = {8, 9, 10, 11, 14, 30, 31, 32}
# Skylake e Kaby Lake da portatile: identificativo PCI -> nome. 5916 è già nell'elenco del driver di Tahoe, alle altre
# HMLGraficaIntel dà l'identità della sorella Kaby Lake (le stesse del suo Info.plist).
KBL_LAPTOP = {"5916": "HD 620", "1916": "HD 520", "191b": "HD 530", "191e": "HD 515", "1926": "Iris 540",
              "1927": "Iris 550"}
KBL_DESKTOP = {"1912": "HD 530", "5912": "HD 630"}
# Coffee Lake dei NUC8 della serie BE (stessa scheda madre, HDMI 2.0 con il convertitore LSPCON): la Iris Plus 655 (3EA5,
# GT3) c'è nell'elenco del driver di Tahoe; alla UHD 620 (3EA9, GT2, 24 EU) HMLGraficaIntel dà l'identità della UHD 630
# GT2 dei Mac mini 2018 (3E9B, gli stessi 24 EU), come fanno WhateverGreen e Dortania per le UHD 620 dei Coffee Lake-U.
CFL_NUC = {"3ea5": "Iris Plus 655", "3ea9": "UHD 620"}
# Coffee Lake e Coffee Lake Refresh dei PC fissi (F30): la UHD 630 GT2 (3E92 i5/i7 di 8ª e 9ª generazione, 3E98 i9/i7 di
# 9ª, 3E91 i3 di 8ª) è già nell'elenco dei driver di Tahoe (schermo CFL e acceleratore): nessuna identità finta. Niente
# LSPCON: le prese DisplayPort vanno dirette alla grafica. Piattaforma da fisso 0x3E9B0007 (Dortania e WhateverGreen per
# la UHD 630 da fisso che accende lo schermo): tre uscite DisplayPort, B (busid 5), C (4) e D (6), 58 MB riservati.
CFL_DESKTOP = {"3e92": "UHD 630", "3e98": "UHD 630", "3e91": "UHD 630"}
CFL_DESKTOP_PLATFORM = "3e9b0007"
# Memoria riservata dal BIOS che vuole ogni piattaforma dei driver di Tahoe, in MB («TOTAL STOLEN» di WhateverGreen,
# FAQ.IntelHD): se è meno, il driver dello schermo si ferma con un panic appena parte (visto nel simulatore, 0x59160000).
PLATFORM_MB = {"": 58, "59120000": 39, "59160000": 35, CFL_DESKTOP_PLATFORM: 58}
# Correzione del driver per la sola 0x59160000 (tools/ricerca-igpu/memoria-kbl.py): «stolen» e «fbmem» in MB, quelli di
# WhateverGreen e Dortania per i portatili con 32 MB fissi. Con il cursore fanno al massimo 29.
LESS_MEMORY = "19,9"
LESS_MEMORY_MB = 29
# Schede Ethernet Intel guidate da AnathemaEM (M27_NET=1): IOPCIMatch di tools/m27/kext/AnathemaEM/Info.plist alla
# versione di Anathema fissata nella live (hmlanathema.ANATHEMA_REV).
# Metal (tools/ricerca-igpu/metal-pezzi.sh): tutte queste schede usano lo stesso driver Metal di Tahoe, quello Kaby Lake.
# Fin dove è arrivato nel simulatore: «desktop» compone la scrivania (run 51424006639 per la 3ea5, 51638919697 e
# 51651022935 per la 1912, 52042621690 e 52042632778 per la 5916 con 32 MB riservati e il driver corretto,
# 52192661248 e 52192686715 per la 3ea9 presentata come 3e9b, con la copia d7a1104; 52576468624 e 52589770433 per la
# 3e92 dei PC fissi con la piattaforma 3e9b0007 e un monitor DisplayPort), «shaders» il dispositivo nasce e
# compila (run 51217972424); per le altre «never».
METAL_TESTED = {"3ea5": "desktop", "3ea9": "desktop", "3e92": "desktop", "1912": "desktop", "5916": "desktop"}
ETHERNET_EM = frozenset("""
    1533 1534 1535 157b 1539 1521 10c9 10e8 1526 150a 100e 10d3 10f6 10ea 10eb 10ef 10f0 1502 1503 153a 153b
    155a 1559 15a0 15a1 15a2 15a3 156f 1570 15b7 15b8 15b9 15d7 15d8 15e3 15d6 0d53 0d55 15bd 15be 15bb 15bc
    15df 15e0 15e1 15e2 0d4e 0d4f 0d4c 0d4d 15fb 15fc 15f9 15fa 15f4 15f5 1a1e 1a1f 1a1c 1a1d 0dc7 0dc8 0dc5
    0dc6 550a 550b 550c 550d 550e 550f 5510 5511 57a0 57a1 57b3 57b4 57b7 57b8
""".split())


# Altre schede Ethernet da PC fisso che Anathema sa guidare, con l'interruttore in più per il passo 70 (oltre a M27_NET=1):
# IOPCIMatch di tools/m27/kext/AnathemaRE/Info.plist (Realtek RTL8111/8168, 8136, 8169..., M27_NET_RE=1) e di
# AnathemaALC/Info.plist (Qualcomm Atheros AR816x/AR817x e Killer E2200/E2400/E2500, M27_NET_ALC=1), alla versione
# fissata nella live. Provate nel simulatore da A34 (RTL8111H e Killer E2400, tools/ricerca-desktop/a34 sul ramo prova/a34).
ETHERNET_RE = frozenset("""
    10ec:8168 10ec:8161 10ec:8136 10ec:8169 10ec:8167 10ec:2502 10ec:2600 1186:4300 1186:4302 1259:c107 16ec:0116
    0357:000a
""".split())
ETHERNET_ALC = frozenset("1969:1091 1969:1090 1969:10a1 1969:10a0 1969:e091 1969:e0a1 1969:e0b1".split())
# HML_RETE di chiavetta-intel.sh per ogni driver: "1" = M27_NET=1 (Intel), "re" e "alc" anche l'interruttore in più
NETWORK_RETE = {"em": "1", "re": "re", "alc": "alc"}
# Le Wi-Fi Intel che Anathema non guida e itlwm 2.3.0 sì (itlwm/hal_iwm/mac80211.cpp): 7260, 3160, 7265, 3165, 8260, 4165,
# 3168, 8265. Su macOS 27 nessuna è mai stata provata con la scheda vera.
WIFI_ITLWM = frozenset("08b1 08b2 08b3 08b4 095a 095b 3165 3166 24f3 24f4 24f5 24f6 24fb 24fd".split())
# Le Wi-Fi Intel che guida il driver Wi-Fi di Anathema (AnathemaWiFi, HML_RETE=anawifi): gli ID Intel dell'IOPCIMatch di
# tools/m27/kext/AnathemaWiFi/Info.plist alla versione fissata (installer-v0.1.5). Wireless-AC 9260 (2526 271b 271c), 9560/9462/
# 9461 integrate (9df0 Cannon Point, quella dei NUC8; a370 Cannon Lake; 30dc 31dc Gemini Lake), AX200 (2723), AX201/
# AX101/AX203 integrate (02f0 06f0 34f0 3df0 4df0 43f0 a0f0), AX210 (2725) e AX211 (51f0 51f1 54f0 7a70 7af0 7f70 7e40
# 2729). Gli autori le hanno provate solo su schede finte in QEMU, tranne un'AX201 vera passata a una macchina virtuale.
WIFI_ANATHEMA = frozenset("""
    2526 271b 271c 9df0 a370 30dc 31dc 2723 02f0 06f0 34f0 3df0 4df0 43f0 a0f0 2725 51f0 51f1 54f0 7a70 7af0 7f70
    7e40 2729
""".split())


def _sysfs(root: str, *parts: str) -> str:
    try:
        with open(os.path.join(root, "sys", *parts), encoding="ascii", errors="replace") as fh:
            return fh.read().strip()
    except OSError:
        return ""


def is_laptop(root: str = "/") -> bool:
    """Portatile o no, dal tipo di chassis del BIOS; se il BIOS non lo dice (altro, sconosciuto) decide la batteria."""
    try:
        chassis = int(_sysfs(root, "class/dmi/id/chassis_type"))
    except ValueError:
        chassis = 0
    if chassis > 2:
        return chassis in LAPTOP_CHASSIS
    try:
        supplies = os.listdir(os.path.join(root, "sys/class/power_supply"))
    except OSError:
        return False
    return any(s.startswith("BAT") for s in supplies)


def _intel_pci(root: str, known: frozenset, kind: str) -> str:
    """L'identificativo PCI della prima scheda Intel di known con la classe che comincia per kind, "" se non c'è."""
    try:
        names = sorted(os.listdir(os.path.join(root, "sys/bus/pci/devices")))
    except OSError:
        return ""
    for dev in names:
        base = ("bus/pci/devices", dev)
        device = _sysfs(root, *base, "device").lower().removeprefix("0x")
        if (_sysfs(root, *base, "vendor").lower() == "0x8086" and device in known
                and _sysfs(root, *base, "class").lower().startswith(kind)):
            return device
    return ""


def ethernet_em(root: str = "/") -> str:
    """L'identificativo PCI della scheda Ethernet Intel che la rete di Anathema sa guidare, "" se non c'è."""
    return _intel_pci(root, ETHERNET_EM, "0x0200")


def wifi_itlwm(root: str = "/") -> str:
    """L'identificativo PCI della scheda Wi-Fi Intel che su macOS 27 può guidare solo itlwm, "" se non c'è."""
    return _intel_pci(root, WIFI_ITLWM, "0x0280")


def wifi_anathema(root: str = "/") -> str:
    """L'identificativo PCI della scheda Wi-Fi Intel che guida il driver Wi-Fi di Anathema, "" se non c'è."""
    return _intel_pci(root, WIFI_ANATHEMA, "0x0280")


def ethernet_anathema(root: str = "/") -> dict:
    """La scheda Ethernet cablata che la rete di Anathema sa guidare, {} se non c'è.

    {'driver': 'em' (Intel, AnathemaEM) | 're' (Realtek, AnathemaRE) | 'alc' (Atheros/Killer, AnathemaALC),
     'rete': HML_RETE per chiavetta-intel.sh ("1", "re" o "alc"), 'id': 'vvvv:dddd'}. Con più schede vince la prima
    Intel, poi la prima delle altre (in ordine di indirizzo PCI)."""
    try:
        names = sorted(os.listdir(os.path.join(root, "sys/bus/pci/devices")))
    except OSError:
        return {}
    found = []
    for dev in names:
        base = ("bus/pci/devices", dev)
        if not _sysfs(root, *base, "class").lower().startswith("0x0200"):
            continue
        vendor = _sysfs(root, *base, "vendor").lower().removeprefix("0x")
        device = _sysfs(root, *base, "device").lower().removeprefix("0x")
        ids = f"{vendor}:{device}"
        driver = ("em" if vendor == "8086" and device in ETHERNET_EM else
                  "re" if ids in ETHERNET_RE else "alc" if ids in ETHERNET_ALC else "")
        if driver:
            found.append({"driver": driver, "rete": NETWORK_RETE[driver], "id": ids})
    found.sort(key=lambda n: n["driver"] != "em")
    return found[0] if found else {}


def driver_memory(platform: str, stolen_mb: int | None) -> dict:
    """La memoria riservata dal BIOS basta a questa piattaforma? {'memory': correzione da fare al driver ('' = nessuna),
    'needs_mb': MB che servirebbero se non basta nemmeno con la correzione, altrimenti 0, 'stolen_mb'}."""
    need = PLATFORM_MB[platform]
    if stolen_mb is None or stolen_mb >= need:
        return {"memory": "", "needs_mb": 0, "stolen_mb": stolen_mb}
    if platform == "59160000" and stolen_mb >= LESS_MEMORY_MB:
        return {"memory": LESS_MEMORY, "needs_mb": 0, "stolen_mb": stolen_mb}
    return {"memory": "", "needs_mb": need, "stolen_mb": stolen_mb}


def tahoe_driver(device: str, laptop: bool, hdmi: str = "BCD", stolen_mb: int | None = None) -> dict:
    """La variante dei driver di Tahoe per una grafica Intel, {} se non ce n'è una.

    {'model': 'cfl'|'skl', 'platform': ig-platform-id ('' = quella del driver), 'hdmi': uscite da dichiarare HDMI,
     'name', 'laptop', 'simulated': provata nel simulatore (STATO-DEI-LAVORI.md, 3.3), 'metal': METAL_TESTED}, più
    driver_memory(); per la UHD 630 dei PC fissi anche 'hdmi_native': le prese solo HDMI che restano spente ('' se
    nessuna). Nessuna su un PC vero."""
    dev = (device or "").lower().removeprefix("0x")
    metal = METAL_TESTED.get(dev, "never")
    if dev in CFL_NUC and not laptop:            # NUC8: l'HDMI passa dal convertitore LSPCON, niente da dichiarare
        return {"model": "cfl", "platform": "", "hdmi": "no", "name": CFL_NUC[dev], "laptop": False,
                "simulated": True, "metal": metal, **driver_memory("", stolen_mb)}
    if dev in CFL_DESKTOP and not laptop:
        # Il driver dello schermo CFL di Tahoe non accende più le prese HDMI native («System supports TypeC only»,
        # tools/ricerca-igpu/RISULTATI.md): le uscite restano DisplayPort e quelle solo HDMI della tabella del BIOS
        # ('hdmi_native', «BCD» se la tabella non si legge) vanno solo dette, perché il monitor va su una DisplayPort.
        return {"model": "cfl", "platform": CFL_DESKTOP_PLATFORM, "hdmi": "no", "name": CFL_DESKTOP[dev],
                "laptop": False, "simulated": dev == "3e92", "metal": metal,
                "hdmi_native": "" if hdmi == "no" else hdmi or "BCD", **driver_memory(CFL_DESKTOP_PLATFORM, stolen_mb)}
    if dev in KBL_DESKTOP and not laptop:
        return {"model": "skl", "platform": "59120000", "hdmi": hdmi or "BCD", "name": KBL_DESKTOP[dev],
                "laptop": False, "simulated": dev == "1912", "metal": metal, **driver_memory("59120000", stolen_mb)}
    if dev in KBL_LAPTOP and laptop:
        # 0x59160000: schermo interno (eDP) e uscite DisplayPort; le istruzioni che dichiarano HDMI un'uscita si
        # conoscono solo per 0x59120000, quindi qui non si toccano
        return {"model": "skl", "platform": "59160000", "hdmi": "no", "name": KBL_LAPTOP[dev], "laptop": True,
                "simulated": dev == "5916", "metal": metal, **driver_memory("59160000", stolen_mb)}
    return {}


def collect(root: str = "/", mem: str = "/dev/mem") -> dict:
    """Tutto quello che si sa della grafica Intel senza toccarla. Mai eccezioni."""
    gpu = find_gpu(root)
    if not gpu:
        return {}
    doc: dict = {"gpu": gpu, "errors": []}
    if gpu["device"].removeprefix("0x") in KBL_LAPTOP | KBL_DESKTOP | CFL_NUC | CFL_DESKTOP:
        cfg = read_config(root, gpu["bdf"])
        doc.update(stolen_memory(cfg))
        doc["registers"] = panel_registers(root, gpu["bdf"], cfg)
    edid = boot_edid(root)
    if edid:
        doc["edid_b64"] = base64.b64encode(edid).decode()
    asls = read_asls(root, gpu["bdf"])
    doc["asls"] = f"0x{asls:08x}"
    if not asls:
        doc["errors"].append("ASLS")
        return doc
    op = read_mem(mem, asls, OPREGION_SIZE)
    if op[:16] != OPREGION_SIGNATURE:
        doc["errors"].append("OpRegion")
        return doc
    doc["opregion_version"] = f"{op[23]}.{op[22]}"
    vbt, where = vbt_from_opregion(op, asls, mem)
    if not vbt:
        doc["errors"].append("VBT")
        return doc
    doc["vbt_source"] = where
    doc["vbt_b64"] = base64.b64encode(vbt).decode()
    doc["vbt_length"], doc["vbt_sha256"] = len(vbt), hashlib.sha256(vbt).hexdigest()
    doc["vbt"] = parse_vbt(vbt)
    doc["hdmi_outputs"] = hdmi_outputs(doc["vbt"])
    return doc


def render_text(doc: dict) -> str:
    if not doc:
        return ""
    g = doc["gpu"]
    lines = [_("GRAFICA INTEL (per la ricerca sui driver di Tahoe in macOS 27)"),
             _("Scheda: 8086:{dev} (sottosistema {sv}:{sd}, revisione {rev})").format(
                 dev=g["device"][2:], sv=g["subsystem_vendor"][2:], sd=g["subsystem_device"][2:], rev=g["revision"][2:])]
    if "stolen_mb" in doc:
        lines.append(_("Memoria riservata dal BIOS alla grafica: {mb} MB (GGC {ggc})").format(
            mb=doc["stolen_mb"], ggc=doc["ggc"]))
        if doc["stolen_mb"] < STOLEN_MIN_MB:
            lines.append(_("ATTENZIONE: sono meno di {mb} MB. Se il BIOS ha la voce DVMT, conviene alzarla: ai driver di "
                           "Apple può non bastare.").format(mb=STOLEN_MIN_MB))
    if "vbt" not in doc:
        lines.append(_("Tabella video del BIOS non letta: {what}").format(what=", ".join(doc.get("errors") or [])))
        return "\n".join(lines)
    v = doc["vbt"]
    lines.append(_("Tabella video del BIOS: versione {ver} (OpRegion {op}, {src})").format(
        ver=v.get("version", "?"), op=doc.get("opregion_version", "?"), src=doc.get("vbt_source", "")))
    for c in v.get("children") or []:
        kinds = "/".join(k for k, on in (("HDMI", c["hdmi"]), ("DisplayPort", c["dp"])) if on) or "-"
        extra = [_("canale AUX {aux}").format(aux=c["aux"])] if c["aux"] else []
        if c["lspcon"]:
            extra.append(_("convertitore LSPCON (DisplayPort -> HDMI 2.0)"))
        if c["internal"]:
            extra.append(_("schermo interno"))
        lines.append(f"  - {c['port']}: {kinds}" + (f" ({', '.join(extra)})" if extra else ""))
    hdmi = doc.get("hdmi_outputs") or hdmi_outputs(v)
    lines.append(_("Uscite da dichiarare HDMI per i driver di Apple (Skylake/Kaby Lake): {out}").format(
        out={"no": _("nessuna (solo DisplayPort)"), "BCD": _("B, C e D (tabella incompleta)")}.get(
            hdmi, ", ".join(hdmi))))
    if any(c["lspcon"] for c in v.get("children") or []):
        lines.append(_("Il BIOS indica un convertitore LSPCON: è l'uscita HDMI che con i driver di Apple ha bisogno di "
                       "una correzione."))
    return "\n".join(lines)


def _block(name: str, b64: str) -> list[str]:
    return [f"-----BEGIN {name}-----", *(b64[i:i + 76] for i in range(0, len(b64), 76)), f"-----END {name}-----"]


def render_data(doc: dict) -> str:
    """I dati grezzi per il simulatore, da ricopiare identici: registri, EDID e tabella video in base64."""
    lines = [f"{name} = {value}" for name, value in (doc.get("registers") or {}).items()]
    if doc.get("edid_b64"):
        lines += _block("EDID", doc["edid_b64"])
    if doc.get("vbt_b64"):
        lines += [f"VBT: {doc['vbt_length']} byte, sha256 {doc['vbt_sha256']}", *_block("VBT", doc["vbt_b64"])]
    return "\n".join(lines)


def write_files(doc: dict, out_dir: str) -> list[str]:
    """grafica-intel.txt (da leggere), grafica-intel.json (dati completi) e vbt.bin (la tabella così com'è)."""
    if not doc:
        return []
    os.makedirs(out_dir, exist_ok=True)
    files = []
    txt = os.path.join(out_dir, "grafica-intel.txt")
    with open(txt, "w", encoding="utf-8") as fh:
        fh.write("\n\n".join(t for t in (render_text(doc), render_data(doc)) if t) + "\n")
    files.append(txt)
    js = os.path.join(out_dir, "grafica-intel.json")
    with open(js, "w", encoding="utf-8") as fh:
        json.dump({k: v for k, v in doc.items() if k != "vbt_b64"}, fh, indent=2, ensure_ascii=False)
    files.append(js)
    if doc.get("vbt_b64"):
        vb = os.path.join(out_dir, "vbt.bin")
        with open(vb, "wb") as fh:
            fh.write(base64.b64decode(doc["vbt_b64"]))
        files.append(vb)
    return files


__all__ = ["collect", "driver_memory", "edid_without_serial", "ethernet_anathema", "ethernet_em", "find_gpu", "is_laptop", "parse_vbt", "render_data", "render_text", "tahoe_driver",
           "vbt_from_opregion", "wifi_anathema", "wifi_itlwm", "write_files"]
