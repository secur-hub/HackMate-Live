"""Hardware report for Anathema, in the format its developers ask for.

Anathema (https://github.com/summythq/anathema) boots macOS 27 on PCs with its
own UEFI loader, without OpenCore.  It is research: in its developers' words
nobody has booted 27.3 on a real PC yet, and they ask for hardware reports.
This module prepares one from the facts the probe already read.  It changes
nothing and decides nothing about the other two routes.

The verdicts come from anathema-hwdb (MIT, https://github.com/summythq/anathema-hwdb):
``compat.json`` is the file Anathema's own installers read.  A dated copy
ships in ``data/anathema-compat.json`` (``SNAPSHOT``); a fresher file can be
passed in.  The lookup and the issue body are a port of
``crates/anathema-hwdb/src/compat.rs`` at ``SNAPSHOT["commit"]``: same order
(exact id with subsystem, exact id, most specific class rule, otherwise
unsupported), same issue template, same 7000-character limit for the link.

The report never carries serial numbers, UUIDs, MAC addresses or user names:
the probe does not read the first three, and the user name is not asked.

``report(facts, compat_path=None)`` returns::

    {"source": {"kind": "online" | "snapshot", "kdk", "commit", "date"},
     "virtual": bool,
     "machine": {"machine", "board"},
     "parts": [{"id", "kind": "cpu" | "pci" | "usb", "name", "verdict", "kext", "note", "detail"}],
     "counts": {"supported": n, "partial": n, "untested": n, "unsupported": n},
     "title", "body", "url",            # the GitHub issue, in English like the template
     "devices": "<vvvv:dddd class=cccccc lines>"}   # every PCI device, for `hwdb check`
"""

from __future__ import annotations

import html
import json
import os

from .cpu import macos27_cpus, macos27_cpus_line
from .i18n import _

REPO_URL = "https://github.com/summythq/anathema-hwdb"
PROJECT_URL = "https://github.com/summythq/anathema"
COMPAT_URL = "https://raw.githubusercontent.com/summythq/anathema-hwdb/main/data/compat.json"
SNAPSHOT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "anathema-compat.json")
# Where the copy comes from: the compatibility file is not on hwdb's main branch yet (pull request #5).
SNAPSHOT = {"commit": "248655e", "date": "2026-12-13", "branch": "agent/hwdb-rust"}

VERDICTS = ("supported", "partial", "untested", "unsupported")
_RANK = {"supported": 3, "partial": 2, "untested": 1, "unsupported": 0}
MAX_BODY_PARTS = 40
MAX_URL = 7000

# The device classes Anathema's own `check` reports (crates/anathema-core/src/check.rs).
REPORTED_CLASSES = {
    0x0101: "storage", 0x0104: "storage", 0x0106: "storage", 0x0108: "storage",
    0x0200: "network", 0x0280: "network",
    0x0300: "gpu", 0x0302: "gpu", 0x0380: "gpu",
    0x0403: "audio",
    0x0C03: "usb",
}

# DMI strings that board makers leave in place of a real name.
_PLACEHOLDERS = ("to be filled", "default string", "system product name", "system manufacturer",
                 "not applicable", "not specified", "o.e.m.", "oem", "none", "unknown", "x.x")


def file_names() -> tuple[str, str, str]:
    """The three saved files, named in the current language: text, page with the link, device list."""
    return (_("anathema-segnalazione.txt"), _("anathema-segnalazione.html"), _("anathema-dispositivi.txt"))


# --------------------------------------------------------------------------
# compat.json
def valid_compat(doc) -> bool:
    """The shape hwdb's installers rely on (schema 1)."""
    return (isinstance(doc, dict) and (doc.get("meta") or {}).get("schema") == 1
            and isinstance(doc.get("pci"), dict) and isinstance(doc.get("usb"), dict)
            and isinstance(doc.get("classes"), list) and isinstance(doc.get("cpu"), list))


def load_compat(path: str | None = None) -> tuple[dict, dict]:
    """(compat, source).  A given file that is missing or malformed falls back to the shipped copy."""
    if path:
        try:
            with open(path, encoding="utf-8") as fh:
                doc = json.load(fh)
            if valid_compat(doc):
                return doc, {"kind": "online", "kdk": doc["meta"].get("kdk", ""), "commit": "", "date": ""}
        except (OSError, ValueError):
            pass
    with open(SNAPSHOT_PATH, encoding="utf-8") as fh:
        doc = json.load(fh)
    return doc, {"kind": "snapshot", "kdk": doc["meta"].get("kdk", ""), **SNAPSHOT}


# --------------------------------------------------------------------------
# Verdicts (port of Compat::verdict)
def _part(pid, kind, name, entry, verdict=None, detail=None) -> dict:
    return {"id": pid, "kind": kind, "name": name or "", "kext": entry.get("kext"),
            "note": entry.get("note", ""), "detail": entry.get("detail", "") if detail is None else detail,
            "verdict": verdict or entry.get("v") or entry.get("verdict") or "unsupported"}


def _best_class(rules: list[dict]) -> dict | None:
    if not rules:
        return None
    longest = max(len(r["class"]) for r in rules)
    same = [r for r in rules if len(r["class"]) == longest]
    # max_by_key keeps the last of equal keys, as Rust's Iterator::max_by_key does
    best = None
    for r in same:
        key = (_RANK.get(r.get("v"), 0), not r.get("detail", "").startswith("generic class match"))
        if best is None or key >= best[0]:
            best = (key, r)
    return best[1]


def _class_rule(compat: dict, klass: str) -> dict | None:
    klass = klass.lower()
    rules = [r for r in compat["classes"] if isinstance(r, dict) and isinstance(r.get("class"), str)]
    hit = _best_class([r for r in rules if klass.startswith(r["class"])])
    if hit is None and klass:
        # only 2 or 4 digits known and the rule needs more: it may apply
        hit = _best_class([r for r in rules if r["class"].startswith(klass)])
    return hit


def verdict_pci(compat: dict, vendor: int, device: int, subsys: int | None = None,
                klass: str | None = None, name: str = "") -> dict:
    pid = f"{vendor & 0xFFFF:04x}:{device & 0xFFFF:04x}"
    pci = compat["pci"]
    hit = None
    if subsys is not None:
        hit = pci.get(f"{pid}:{subsys & 0xFFFF:04x}:{(subsys >> 16) & 0xFFFF:04x}")
    hit = hit or pci.get(pid)
    if isinstance(hit, dict):
        return _part(pid, "pci", name, hit)
    rule = _class_rule(compat, klass) if klass else None
    if rule is not None:
        detail = rule.get("detail", "")
        if len(klass) < len(rule["class"]):
            detail += " (class code only partly known, may not apply)"
        return _part(pid, "pci", name, rule, detail=detail)
    return {"id": pid, "kind": "pci", "name": name or "", "kext": None, "note": "Not supported yet",
            "detail": "no kext in Anathema's kernel collection matches this device", "verdict": "unsupported"}


def verdict_usb(compat: dict, vid: int, pid_: int, name: str = "") -> dict:
    pid = f"{vid & 0xFFFF:04x}:{pid_ & 0xFFFF:04x}"
    hit = compat["usb"].get(pid)
    if isinstance(hit, dict):
        return _part(pid, "usb", name, hit)
    return {"id": pid, "kind": "usb", "name": name or "", "kext": None,
            "note": "Basic USB devices such as keyboards, mice and sticks usually work",
            "detail": "no vid:pid entry; the class drivers in the collection (HID, hub, mass storage) may still bind it",
            "verdict": "untested"}


def _norm_vendor(v: str) -> str:
    low = (v or "").lower()
    if "intel" in low:
        return "intel"
    if "amd" in low:
        return "amd"
    return "other"


def verdict_cpu(compat: dict, vendor: str, family: int, model: int, name: str = "") -> dict:
    pid = f"{_norm_vendor(vendor)}:{family}:0x{model:x}"
    for r in compat["cpu"]:
        if not isinstance(r, dict):
            continue
        models = r.get("models") or []
        if _norm_vendor(r.get("vendor", "")) == _norm_vendor(vendor) and r.get("family") == family \
                and (not models or model in models):
            return {"id": pid, "kind": "cpu", "name": name or r.get("name", ""), "kext": None,
                    "note": r.get("note", ""), "detail": r.get("detail", ""),
                    "verdict": r.get("verdict") or "untested"}
    return {"id": pid, "kind": "cpu", "name": name or "", "kext": None, "note": "Not tested yet",
            "detail": "this cpu family and model are not in the database", "verdict": "untested"}


# --------------------------------------------------------------------------
# From the probe's facts
def _int(value, base=16):
    try:
        return int(str(value), base)
    except (TypeError, ValueError):
        return None


def _real(text) -> str:
    """A DMI string, or "" when it is one of the makers' placeholders."""
    text = " ".join(str(text or "").split())
    low = text.lower()
    if not text or any(low.startswith(p) for p in _PLACEHOLDERS):
        return ""
    return text


def machine(facts: dict) -> dict:
    dmi = facts.get("dmi") or {}
    vendor, product = _real(dmi.get("system_vendor")), _real(dmi.get("product_name"))
    if vendor and product.lower().startswith(vendor.lower()):
        vendor = ""
    name = " ".join(x for x in (vendor, product) if x)
    board = " ".join(x for x in (_real(dmi.get("board_vendor")), _real(dmi.get("board_name"))) if x)
    bios = " ".join(x for x in (_real(dmi.get("bios_vendor")), _real(dmi.get("bios_version"))) if x)
    date = _real(dmi.get("bios_date"))
    if bios and date:
        bios += f" ({date})"
    board_line = ", ".join(x for x in (board, f"BIOS/UEFI {bios}" if bios else "") if x)
    return {"machine": name, "board": board_line}


def _pci_name(dev: dict) -> str:
    vendor, device = dev.get("vendor_name") or "", dev.get("device_name") or ""
    return " ".join(f"{vendor} {device}".split())


def detected(facts: dict) -> list[dict]:
    """The parts to report, as hwdb's ``Detected``: the processor, the PCI devices of the classes
    Anathema's own check reports, and the USB Bluetooth and network adapters."""
    out: list[dict] = []
    cpu = facts.get("cpu") or {}
    vendor_id = {"intel": "GenuineIntel", "amd": "AuthenticAMD"}.get(cpu.get("vendor"), cpu.get("vendor") or "")
    if cpu.get("family") is not None and cpu.get("model") is not None:
        out.append({"kind": "cpu", "vendor": vendor_id, "family": int(cpu["family"]), "model": int(cpu["model"]),
                    "name": cpu.get("name") or ""})
    for dev in facts.get("pci") or []:
        if not isinstance(dev, dict) or dev.get("class_code") not in REPORTED_CLASSES:
            continue
        vendor, device = _int(dev.get("vendor_id")), _int(dev.get("device_id"))
        if vendor is None or device is None:
            continue
        sv, sd = _int(dev.get("subsystem_vendor_id")), _int(dev.get("subsystem_device_id"))
        out.append({"kind": "pci", "vendor": vendor, "device": device,
                    "subsys": (sd << 16 | sv) if sv is not None and sd is not None else None,
                    "class": (dev.get("class") or "").lower() or None, "name": _pci_name(dev),
                    "area": REPORTED_CLASSES[dev["class_code"]]})
    usb = facts.get("usb") or {}
    for group in ("bluetooth", "network"):
        for dev in usb.get(group) or []:
            vid, _sep, pid = (dev.get("ids") or "").partition(":")
            if _int(vid) is None or _int(pid) is None:
                continue
            out.append({"kind": "usb", "vid": _int(vid), "pid": _int(pid), "name": dev.get("name") or ""})
    return out


def verdicts(compat: dict, parts: list[dict]) -> list[dict]:
    out = []
    for p in parts:
        if p["kind"] == "cpu":
            out.append(verdict_cpu(compat, p["vendor"], p["family"], p["model"], p.get("name", "")))
        elif p["kind"] == "pci":
            v = verdict_pci(compat, p["vendor"], p["device"], p.get("subsys"), p.get("class"), p.get("name", ""))
            v["area"] = p.get("area", "")
            out.append(v)
        elif p["kind"] == "usb":
            out.append(verdict_usb(compat, p["vid"], p["pid"], p.get("name", "")))
    return out


def device_list(facts: dict) -> str:
    """Every PCI device, one ``vvvv:dddd class=cccccc`` line each: the plain format ``hwdb check`` reads."""
    lines = []
    for dev in sorted(facts.get("pci") or [], key=lambda d: d.get("address", "") if isinstance(d, dict) else ""):
        if not isinstance(dev, dict) or not dev.get("vendor_id") or not dev.get("device_id"):
            continue
        klass = dev.get("class") or ""
        lines.append(f"{dev['vendor_id']}:{dev['device_id']}" + (f" class={klass}" if klass else ""))
    return "\n".join(lines) + ("\n" if lines else "")


# --------------------------------------------------------------------------
# Anathema's own inventory format ("# anathema hwprobe 1", docs/driver-coverage.md in their repository): the text
# their tools/hwprobe/hwprobe.sh and the loader's \\anathema\\hwdump.txt are written in, and what their
# `anathema-drvcov` reads to list, per device, the driver a boot image would start, or MISSING.  Written here from
# the facts, so no second probe is needed: same sections and keys, values cleaned like theirs (one line, at most
# 80 characters; the facts hold no serial numbers, UUIDs or MAC addresses).
INVENTORY_NAME = "anathema-hwprobe.txt"
_USB_KINDS = {0x00: "uhci", 0x10: "ohci", 0x20: "ehci", 0x30: "xhci", 0x40: "usb4"}


def _line(value) -> str:
    text = " ".join(str(value if value is not None else "").split())
    return text[:80]


def inventory_text(facts: dict) -> str:
    facts = facts if isinstance(facts, dict) else {}
    out = ["# anathema hwprobe 1", "# source: linux",
           "# no serial numbers, UUIDs or network addresses are collected",
           "# note: written by HackMate-Live hwprobe from its facts.json"]

    def section(head: str, pairs) -> None:
        out.append("")
        out.append(f"[{head}]")
        for key, value in pairs:
            value = _line(value)
            if value != "":
                out.append(f"{key}={value}")

    cpu, dmi = facts.get("cpu") or {}, facts.get("dmi") or {}
    mem = (facts.get("memory") or {}).get("usable_mb")
    boot = ((facts.get("firmware") or {}).get("boot_mode") or {}).get("value")
    section("system", [("source", "linux"), ("cpu", cpu.get("name")), ("cpus", cpu.get("threads") or ""),
                       ("memory_kib", mem * 1024 if isinstance(mem, int) else ""),
                       ("sys_vendor", dmi.get("system_vendor")), ("product_name", dmi.get("product_name")),
                       ("product_version", dmi.get("product_version")), ("product_family", dmi.get("product_family")),
                       ("board_vendor", dmi.get("board_vendor")), ("board_name", dmi.get("board_name")),
                       ("bios_vendor", dmi.get("bios_vendor")), ("bios_version", dmi.get("bios_version")),
                       ("bios_date", dmi.get("bios_date")), ("chassis_type", dmi.get("chassis_type")),
                       ("firmware", {"uefi": "uefi", "legacy": "bios"}.get(boot, ""))])
    pci_by_addr = {}
    for dev in facts.get("pci") or []:
        if not isinstance(dev, dict) or not dev.get("address"):
            continue
        pci_by_addr[dev["address"]] = dev
        caps = dev.get("caps") or {}
        section(f"pci {dev['address']}", [
            ("vendor", dev.get("vendor_id")), ("device", dev.get("device_id")),
            ("subsystem_vendor", dev.get("subsystem_vendor_id")), ("subsystem_device", dev.get("subsystem_device_id")),
            ("class", dev.get("class")), ("revision", dev.get("revision")),
            ("header_type", f"{caps['header_type']:02x}" if isinstance(caps.get("header_type"), int) else ""),
            ("acpi_path", dev.get("acpi_path")), ("driver", dev.get("driver"))])
    usb = facts.get("usb") or {}
    hubs: dict[str, list] = {}
    for hub in usb.get("root_hubs") or []:
        if isinstance(hub, dict) and hub.get("controller"):
            hubs.setdefault(hub["controller"], []).append(hub)
    for ctrl in sorted(hubs):
        prog_if = (pci_by_addr.get(ctrl) or {}).get("prog_if")
        total = sum(int(h.get("ports") or 0) for h in hubs[ctrl])
        layout = " ".join(f"{h.get('bus_port')}:usb{str(h.get('usb_version') or '').split('.')[0]}:"
                          f"{int(h.get('ports') or 0)}" for h in hubs[ctrl])
        section(f"usbhc {ctrl}", [("kind", _USB_KINDS.get(prog_if, "other")), ("ports", total),
                                   ("roothubs", layout)])
    for dev in usb.get("devices") or []:
        if not isinstance(dev, dict) or ":" not in str(dev.get("ids", "")):
            continue
        det = dev.get("detail") or {}
        vid, _sep, pid = dev["ids"].partition(":")
        klass = (str(det.get("class") or "").split("/") + ["", "", ""])[:3]
        ver = str(det.get("usb_version") or "")
        major, _dot, minor = ver.partition(".")
        bcd_usb = f"{int(major):02d}{int(minor or 0):02d}" if major.isdigit() and (minor or "0").isdigit() else ""
        ifaces = [i for i in det.get("interfaces") or [] if isinstance(i, dict)]
        section(f"usb {dev.get('bus_port')}", [
            ("controller", dev.get("controller")), ("port", str(dev.get("bus_port", "")).partition("-")[2]),
            ("vendor", vid), ("product", pid), ("bcd_device", det.get("bcd_device")), ("bcd_usb", bcd_usb),
            ("class", klass[0]), ("subclass", klass[1]), ("protocol", klass[2]), ("speed", dev.get("speed_mbps")),
            ("product_name", dev.get("name")),
            ("interfaces", " ".join(f"{i.get('number')}:{i.get('class')}" for i in ifaces)),
            ("drivers", " ".join(f"{i.get('number')}:{i.get('driver')}" for i in ifaces if i.get("driver")))])
    for codec in (facts.get("audio") or {}).get("codecs") or []:
        if not isinstance(codec, dict):
            continue
        hexid = lambda v: str(v or "").lower().removeprefix("0x")  # noqa: E731
        section(f"hda hwC{codec.get('card')}D{codec.get('codec_address')}", [
            ("controller", codec.get("controller")), ("vendor_id", hexid(codec.get("vendor_id"))),
            ("subsystem_id", hexid(codec.get("subsystem_id"))), ("revision_id", hexid(codec.get("revision_id"))),
            ("name", codec.get("linux_name") or codec.get("model"))])
    acpi = facts.get("acpi") or {}
    for name, head in sorted((acpi.get("table_headers") or {}).items()):
        if isinstance(head, dict):
            section(f"acpi {name}", [(k, head.get(k)) for k in ("signature", "length", "revision", "oem_id",
                                                                "oem_table_id", "oem_revision", "creator_id",
                                                                "creator_revision")])
    for dev in acpi.get("devices") or []:
        if not isinstance(dev, dict) or not dev.get("hid") or dev.get("status") == "0":
            continue
        section(f"acpidev {dev.get('name')}", [("hid", dev.get("hid")),
                                               ("cids", " ".join(i for i in dev.get("ids") or [] if i != dev["hid"])),
                                               ("path", dev.get("path")), ("status", dev.get("status"))])
    return "\n".join(out) + "\n"


# --------------------------------------------------------------------------
# The GitHub issue (port of issue_url / body)
def url_encode(text: str) -> str:
    out = []
    for b in text.encode("utf-8"):
        c = chr(b)
        out.append(c if (c.isascii() and c.isalnum()) or c in "-_.~" else f"%{b:02X}")
    return "".join(out)


def issue_title(parts: list[dict]) -> str:
    rest = [p for p in parts if p["kind"] != "cpu"]
    focus = next((p for p in rest if p["verdict"] != "supported"), rest[0] if rest else None)
    if focus is None:
        return "[hw] <vendor:device> <name>: works / partial / fails"
    return f"[hw] {focus['id']}{(' ' + focus['name']) if focus['name'] else ''}: works / partial / fails"


def issue_body(info: dict, parts: list[dict], n: int, footer: str = "") -> str:
    cpu = next((p for p in parts if p["kind"] == "cpu"), None)
    cpu_text = (cpu["name"] or cpu["id"]) if cpu else ""
    lines = ""
    for p in parts[:n]:
        kext = f" ({p['kext']})" if p.get("kext") else ""
        name = f" {p['name']}" if p["name"] else ""
        lines += f"{p['kind']} {p['id']}{name}: hwdb says {p['verdict']}{kext}\n"
    if len(parts) > n:
        lines += f"(+{len(parts) - n} more not listed)\n"
    return (
        f"**Machine** (make and model, or \"custom build\"):\n{info.get('machine', '')}\n\n"
        f"**Board and BIOS/UEFI version**:\n{info.get('board', '')}\n\n"
        f"**CPU**:\n{cpu_text}\n\n"
        "**Device and ids** (output of `lspci -nn` / `lspci -nnv`, or the Windows Hardware Ids):\n\n"
        f"```\n{lines}```\n"
        f"{footer}\n"
        "**What you tested** (for example: detected, link up, DHCP, sustained transfer, sleep):\n\n"
        "**Result** (works / partly works / does not work / not tried), with the Anathema version or commit:\n\n"
        "**Logs** (boot log, `ioreg -l` excerpt, `kextstat`, serial output):\n\n"
        "```\n```\n"
    )


def build_url(title: str, body: str) -> str:
    return (f"{REPO_URL}/issues/new?template=hardware-report.md&labels=hardware-report"
            f"&title={url_encode(title)}&body={url_encode(body)}")


def issue(info: dict, parts: list[dict], footer: str = "") -> tuple[str, str, str]:
    """(title, body, url), the body trimmed by five parts at a time until the link fits."""
    title = issue_title(parts)
    n = min(MAX_BODY_PARTS, len(parts))
    while True:
        body = issue_body(info, parts, n, footer)
        url = build_url(title, body)
        if len(url) <= MAX_URL or n == 0:
            return title, body, url
        n = max(0, n - 5)


# --------------------------------------------------------------------------
def _live_version(root: str = "/") -> str:
    try:
        with open(os.path.join(root, "etc/hackmate-live/release"), encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("HML_VERSION="):
                    return line.split("=", 1)[1].strip().strip("'\"")
    except OSError:
        pass
    return ""


def footer(source: dict, version: str = "") -> str:
    where = (f"anathema-hwdb {source['commit']} ({source['date']})" if source.get("kind") == "snapshot"
             else "anathema-hwdb main")
    tool = f"HackMate-Live {version}".strip()
    return (f"_Ids read by {tool} from /sys on the running PC (no serial numbers, UUIDs or MAC addresses); "
            f"verdicts from {where}, KDK {source.get('kdk', '')}._\n")


def report(facts: dict, compat_path: str | None = None, version: str | None = None) -> dict:
    """The whole report.  Never raises on odd facts: missing parts are left out, not guessed."""
    facts = facts if isinstance(facts, dict) else {}
    compat, source = load_compat(compat_path)
    try:
        parts = verdicts(compat, detected(facts))
    except Exception:  # noqa: BLE001 - one odd device must not lose the report
        parts = []
    info = machine(facts)
    version = _live_version() if version is None else version
    title, body, url = issue(info, parts, footer(source, version))
    counts = {v: sum(1 for p in parts if p["kind"] != "cpu" and p["verdict"] == v) for v in VERDICTS}
    fw = facts.get("firmware") or {}
    virtual = bool((fw.get("virtual_machine") or {}).get("value"))
    try:
        cpus = macos27_cpus(facts.get("cpu") or {}, virtual)
    except Exception:  # noqa: BLE001 - the advice is a nicety, the report must come out
        cpus = {}
    return {"source": source, "virtual": virtual,
            "machine": info, "parts": parts, "counts": counts, "cpus": cpus,
            "title": title, "body": body, "url": url, "devices": device_list(facts)}


# --------------------------------------------------------------------------
# Words for people (the issue itself stays in English, like the template)
def verdict_label(verdict: str, kind: str = "pci") -> str:
    if kind == "cpu":
        return {"supported": _("supportato (provato su un PC reale)"),
                "partial": _("supportato in parte"),
                "untested": _("non ancora provato"),
                "unsupported": _("non supportato")}.get(verdict, verdict)
    return {"supported": _("funziona (provato su un PC reale)"),
            "partial": _("in parte, o provato su un solo PC"),
            "untested": _("c'è un driver, ma nessuno l'ha provato"),
            "unsupported": _("nessun driver")}.get(verdict, verdict)


def source_line(source: dict) -> str:
    if source.get("kind") == "online":
        return _("Giudizi dal database di Anathema scaricato adesso.")
    return _("Giudizi dalla copia del database di Anathema inclusa in HackMate-Live ({date}): "
             "senza Internet non posso aggiornarla.").format(date=source.get("date", ""))


def render_text(rep: dict) -> str:
    """The report for the terminal and for the text file, in the current language."""
    out = [_("RAPPORTO HARDWARE PER ANATHEMA (macOS 27, progetto di ricerca)"), ""]
    out.append(_("Anathema è un progetto separato, ancora sperimentale: nessuno ha ancora avviato macOS 27.3 "
                 "su un PC reale. Questo rapporto serve ai suoi sviluppatori e non installa nulla."))
    if rep.get("virtual"):
        out.append(_("Attenzione: questo è un computer virtuale. Agli sviluppatori servono rapporti da PC reali."))
    out.append(source_line(rep.get("source") or {}))
    out.append("")
    info = rep.get("machine") or {}
    if info.get("machine"):
        out.append(_("Computer: {name}").format(name=info["machine"]))
    if info.get("board"):
        out.append(_("Scheda madre: {name}").format(name=info["board"]))
    for p in rep.get("parts") or []:
        out.append(f"- {p['kind']} {p['id']} {p['name']}".rstrip() + f": {verdict_label(p['verdict'], p['kind'])}")
        if p.get("note"):
            out.append(f"    {p['note']}")
    if rep.get("cpus"):
        out.append(macos27_cpus_line(rep["cpus"]))
    counts = rep.get("counts") or {}
    out.append("")
    out.append(_("Dispositivi: {s} funzionano, {p} in parte, {u} da provare, {n} senza driver.").format(
        s=counts.get("supported", 0), p=counts.get("partial", 0), u=counts.get("untested", 0),
        n=counts.get("unsupported", 0)))
    return "\n".join(out) + "\n"


def instructions() -> str:
    return _("Come inviarlo: da un computer con Internet apri il file «{page}» e premi il collegamento: si "
             "apre su GitHub la segnalazione già compilata (serve un account GitHub). Completa le ultime tre "
             "voci, che restano a te: che cosa hai provato, il risultato e i log. Se non hai provato Anathema, "
             "scrivi «not tried». In alternativa copia il testo qui sotto in una nuova segnalazione su "
             "{repo}/issues.").format(page=file_names()[1], repo=REPO_URL)


def write_files(rep: dict, out_dir: str) -> list[str]:
    """The three files the guide saves on a USB stick."""
    os.makedirs(out_dir, exist_ok=True)
    names = file_names()
    txt = os.path.join(out_dir, names[0])
    with open(txt, "w", encoding="utf-8") as fh:
        fh.write(render_text(rep) + "\n" + instructions() + "\n\n")
        fh.write(_("Collegamento alla segnalazione già compilata:") + "\n" + rep["url"] + "\n\n")
        fh.write("Title: " + rep["title"] + "\n\n" + rep["body"])
    page = os.path.join(out_dir, names[1])
    with open(page, "w", encoding="utf-8") as fh:
        fh.write("<!DOCTYPE html>\n<html><head><meta charset=\"utf-8\">"
                 "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\"><title>"
                 + html.escape(_("Rapporto hardware per Anathema")) + "</title>\n<style>"
                 "body{font-family:sans-serif;max-width:60em;margin:1em auto;padding:0 1em;line-height:1.45}"
                 "pre{white-space:pre-wrap;word-break:break-word;background:#f6f8fa;padding:.8em;border-radius:6px}"
                 "a{display:inline-block;background:#1f6feb;color:#fff;padding:.6em 1.1em;border-radius:6px;"
                 "text-decoration:none;font-weight:bold}"
                 "</style></head><body>\n"
                 + "<h1>" + html.escape(_("Rapporto hardware per Anathema")) + "</h1>\n"
                 + "<p>" + html.escape(instructions()) + "</p>\n"
                 + f"<p><a href=\"{html.escape(rep['url'], quote=True)}\">"
                 + html.escape(_("Apri la segnalazione già compilata su GitHub")) + "</a></p>\n"
                 + "<pre>" + html.escape(render_text(rep)) + "</pre>\n"
                 + "<h2>" + html.escape(rep["title"]) + "</h2>\n<pre>" + html.escape(rep["body"]) + "</pre>\n"
                 + "</body></html>\n")
    devices = os.path.join(out_dir, names[2])
    with open(devices, "w", encoding="utf-8") as fh:
        fh.write(rep.get("devices") or "")
    return [txt, page, devices]


__all__ = ["COMPAT_URL", "MAX_URL", "PROJECT_URL", "REPO_URL", "SNAPSHOT", "SNAPSHOT_PATH", "VERDICTS",
           "INVENTORY_NAME", "detected", "device_list", "file_names", "inventory_text", "instructions", "issue", "load_compat", "machine", "render_text", "report",
           "source_line", "url_encode", "valid_compat", "verdict_cpu", "verdict_label", "verdict_pci",
           "verdict_usb", "write_files"]
