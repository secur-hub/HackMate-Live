"""HD Audio codec detection.

HackMate reads /proc/asound/card0/codec#0 and trusts whatever is there.  On
many machines card 0 is the HDMI/DP audio of the GPU, and Linux renames some
OEM codecs (a Dell "ALC3246" is an ALC256), so the layout lookup fails and no
audio driver is injected.

Here every codec on every card is listed with its numeric vendor id, the
onboard analog codec is chosen by excluding display-audio vendors, and the
canonical model name is derived from the id.
"""

from __future__ import annotations

import re

from . import pci, tables
from .i18n import F_
from .util import Tree, parse_int

_HWDEP_RE = re.compile(r"^hwC(\d+)D(\d+)$")
_HDAUDIO_RE = re.compile(r"^hdaudioC(\d+)D(\d+)$")
_PROC_CODEC_RE = re.compile(r"^codec#(\d+)$")


def canonical_codec_name(vendor_id: int, linux_name: str = "") -> tuple[str, str]:
    """Return (vendor name, model) for a 32-bit HDA codec vendor id.

    For Realtek the model is the hex device part of the id (0x10ec0256 ->
    ALC256), with a short exception table; that is the id AppleALC matches on.
    For other vendors Linux's name is kept: there is no id->name rule.
    """
    vendor = (vendor_id >> 16) & 0xFFFF
    device = vendor_id & 0xFFFF
    vendor_name = tables.HDA_VENDOR_NAMES.get(vendor, "")
    if vendor == 0x10EC:
        model = tables.REALTEK_CODEC_NAMES.get(device)
        if not model:
            text = f"{device:04x}".lstrip("0")
            model = f"ALC{text}" if text and text.isdigit() else ""
        if model:
            return vendor_name, model
    return vendor_name, linux_name.strip()


def _controller_of(tree: Tree, sysfs_path: str) -> str:
    """PCI address of the controller a sound device hangs off."""
    real = tree.realpath(sysfs_path)
    if not real:
        return ""
    found = ""
    for comp in real.split("/"):
        if pci.parse_address(comp):
            found = comp.lower()
    return found


def collect_audio(tree: Tree, devices: list[dict]) -> dict:
    by_addr = {d["address"]: d for d in devices}
    codecs: dict[tuple[int, int], dict] = {}

    def add(card: int, addr: int, vendor_id: int | None, source: str, **extra):
        if vendor_id is None:
            return
        entry = codecs.setdefault((card, addr), {"card": card, "codec_address": addr, "sources": []})
        entry.setdefault("vendor_id", f"0x{vendor_id:08x}")
        entry["sources"].append(source)
        for key, value in extra.items():
            if value and not entry.get(key):
                entry[key] = value

    # 1) the hdaudio bus: present whenever a codec was enumerated
    for name in tree.listdir("/sys/bus/hdaudio/devices"):
        m = _HDAUDIO_RE.match(name)
        if not m:
            continue
        base = f"/sys/bus/hdaudio/devices/{name}"
        add(int(m.group(1)), int(m.group(2)), tree.read_hex(f"{base}/vendor_id"), "/sys/bus/hdaudio",
            subsystem_id=_fmt8(tree.read_hex(f"{base}/subsystem_id")),
            revision_id=_fmt8(tree.read_hex(f"{base}/revision_id")),
            linux_name=tree.read_text(f"{base}/chip_name"),
            linux_vendor=tree.read_text(f"{base}/vendor_name"),
            controller=_controller_of(tree, base))

    # 2) hwdep nodes of the legacy HDA driver
    for name in tree.listdir("/sys/class/sound"):
        m = _HWDEP_RE.match(name)
        if not m:
            continue
        base = f"/sys/class/sound/{name}"
        add(int(m.group(1)), int(m.group(2)), tree.read_hex(f"{base}/vendor_id"), "/sys/class/sound/hwC*D*",
            subsystem_id=_fmt8(tree.read_hex(f"{base}/subsystem_id")),
            revision_id=_fmt8(tree.read_hex(f"{base}/revision_id")),
            linux_name=tree.read_text(f"{base}/chip_name"),
            linux_vendor=tree.read_text(f"{base}/vendor_name"),
            controller=_controller_of(tree, base))

    # 3) /proc/asound, every card and every codec (not just card0/codec#0)
    for card_dir in tree.listdir("/proc/asound"):
        m = re.match(r"^card(\d+)$", card_dir)
        if not m:
            continue
        card = int(m.group(1))
        for fname in tree.listdir(f"/proc/asound/{card_dir}"):
            cm = _PROC_CODEC_RE.match(fname)
            if not cm:
                continue
            text = tree.read_text(f"/proc/asound/{card_dir}/{fname}")
            fields = {}
            for line in text.splitlines()[:12]:
                key, sep, value = line.partition(":")
                if sep:
                    fields[key.strip()] = value.strip()
            vendor_id = parse_int(fields.get("Vendor Id", ""), 16)
            codec_name = fields.get("Codec", "")
            linux_vendor, _, linux_model = codec_name.partition(" ")
            add(card, int(cm.group(1)), vendor_id, "/proc/asound",
                subsystem_id=_fmt8(parse_int(fields.get("Subsystem Id", ""), 16)),
                revision_id=_fmt8(parse_int(fields.get("Revision Id", ""), 16)),
                linux_name=linux_model or codec_name,
                linux_vendor=linux_vendor if linux_model else "",
                controller=_controller_of(tree, f"/sys/class/sound/card{card}/device"))

    result = []
    for key in sorted(codecs):
        entry = codecs[key]
        vendor_id = int(entry["vendor_id"], 16)
        vendor_name, model = canonical_codec_name(vendor_id, entry.get("linux_name", ""))
        entry["vendor"] = vendor_name or entry.get("linux_vendor", "")
        entry["model"] = model
        linux_name = entry.get("linux_name", "")
        entry["renamed_by_linux"] = bool(model and linux_name and model.lower() != linux_name.lower())
        codec_vendor = (vendor_id >> 16) & 0xFFFF
        entry["display_audio"] = (
            codec_vendor in tables.HDA_DISPLAY_AUDIO_VENDORS
            or "hdmi" in linux_name.lower()
            or "displayport" in linux_name.lower()
        )
        ctrl = by_addr.get(entry.get("controller", ""))
        if ctrl:
            entry["controller_ids"] = f"{ctrl['vendor_id']}:{ctrl['device_id']}"
            entry["controller_on_root_bus"] = pci.on_root_bus(ctrl)
            entry["controller_pci_device"] = ctrl["device"]
            entry["controller_pci_function"] = ctrl["function"]
            entry["controller_oc_path"] = ctrl.get("oc_path", "")
        entry["sources"] = sorted(set(entry["sources"]))
        result.append(entry)

    controllers = []
    for dev in devices:
        if dev["class_code"] in (pci.CLASS_HDA, pci.CLASS_AUDIO):
            controllers.append({
                "address": dev["address"],
                "ids": f"{dev['vendor_id']}:{dev['device_id']}",
                "name": pci.display_name(dev),
                "driver": dev.get("driver", ""),
                "oc_path": dev.get("oc_path", ""),
                "on_root_bus": pci.on_root_bus(dev),
            })

    analog = [c for c in result if not c["display_audio"]]
    onboard = None
    if analog:
        # Prefer a codec on the chipset's own controller (root bus), then the
        # lowest card/codec number.
        analog.sort(key=lambda c: (not c.get("controller_on_root_bus", False), c["card"], c["codec_address"]))
        onboard = analog[0]

    note = ""
    if not result and controllers:
        drivers = {c["driver"] for c in controllers}
        if drivers & {"sof-audio-pci-intel-tgl", "sof-audio-pci-intel-cnl", "sof-audio-pci-intel-icl",
                      "sof-audio-pci-intel-apl", "sof-audio-pci-intel-skl", "sof-audio-pci-intel-mtl",
                      "sof-audio-pci-intel-lnl", "snd_soc_avs", "snd_soc_skl"}:
            note = F_("controller gestito dal driver DSP (SOF/AVS): codec non enumerato dal driver HDA classico")
        elif not any(drivers):
            note = F_("nessun driver audio caricato: codec non leggibile")
        else:
            note = F_("nessun codec HDA enumerato")
    return {"controllers": controllers, "codecs": result, "onboard": onboard, "note": note}


def _fmt8(value: int | None) -> str:
    return "" if value is None else f"0x{value:08x}"


# --------------------------------------------------------------------------
# Audio per macOS 27 con Anathema (HML_AUDIO di chiavetta-intel.sh, strada della chiavetta con i driver Intel).
# Sullo stesso controller HDA del chipset stanno il codec analogico (le prese della scheda madre) e quello HDMI della
# grafica Intel: IOAudioHDA 2.0.0 corretto (H3, tools/ricerca-audio/h3 sul ramo prova/h3) li fa tutti e due e prende
# ogni controller di classe 0x0403 (IOPCIClassMatch), quindi anche quelli delle serie 100 e 200 (a170, a2f0...).
M27_AUDIO_DRIVER = "ioaudiohda"


def m27_audio(root: str = "/") -> dict:
    """Il driver audio da mettere con i driver Intel, {} se non serve. Solo se c'è un codec analogico (non HDMI/DP) su
    un controller HDA Intel del chipset: {'driver': 'ioaudiohda', 'codec': 'Realtek ALC887', 'codec_id': '0x10ec0887',
    'controller': '8086:a2f0'}. Mai eccezioni."""
    try:
        from .pciids import IdDatabase
        tree = Tree(root)
        doc = collect_audio(tree, pci.collect_pci(tree, IdDatabase(tree, ())))
    except Exception:  # noqa: BLE001 - la guida va avanti senza audio
        return {}
    analog = [c for c in doc.get("codecs") or []
              if not c.get("display_audio") and c.get("controller_ids", "").startswith("8086:")]
    if not analog:
        return {}
    analog.sort(key=lambda c: (not c.get("controller_on_root_bus", False), c["card"], c["codec_address"]))
    a = analog[0]
    name = " ".join(f"{a.get('vendor', '')} {a.get('model', '')}".split()) or a["vendor_id"]
    return {"driver": M27_AUDIO_DRIVER, "codec": name, "codec_id": a["vendor_id"], "controller": a["controller_ids"]}
