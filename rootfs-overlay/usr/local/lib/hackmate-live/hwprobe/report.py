"""Human-readable summary (Italian or English) and the on-disk hardware report."""

from __future__ import annotations

import json
import os
import re

from .checks import run_checks
from .macos import advise as advise_macos, headline as macos_headline
from .stambha import assess as assess_stambha, headline as stambha_headline, speed_lines as stambha_speed
from .i18n import N_, _, localize, ordinal
from .util import Tree
from . import anathema

ACPI_TABLES = "/sys/firmware/acpi/tables"
_MAX_TABLE_BYTES = 16 * 1024 * 1024
_SAFE_NAME_RE = re.compile(r"^[A-Za-z0-9_.\-]{1,64}$")
# ACPI tables that are never copied into the report: MSDM holds the PC's Windows product key in plain text,
# SLIC the manufacturer's Windows activation data.  The raw SMBIOS table (DMI) is not copied either: it holds
# the serial number, the UUID and the asset tag, and facts.json already has the fields the guide uses.
_PRIVATE_TABLES = ("MSDM", "SLIC")

# Translated when the report is rendered.  The file names of the report
# bundle are the same in every language.
_LEVEL_LABEL = {"block": N_("BLOCCO"), "warn": N_("ATTENZIONE"), "info": N_("NOTA"), "ok": N_("OK")}


def _cpu_name(name: str) -> str:
    name = re.sub(r"\((R|TM|tm|r)\)", "", name or "")
    name = re.sub(r"\s+CPU\b", "", name)
    name = re.sub(r"\s+@\s*[\d.]+\s*GHz", "", name)
    name = re.sub(r"\s+\d+-Core Processor\b", "", name)
    return " ".join(name.split())


def _yes_no(value, yes: str, no: str, unknown: str) -> str:
    if value is True:
        return yes
    if value is False:
        return no
    return unknown


def _model(facts: dict) -> str:
    dmi = facts.get("dmi") or {}
    vendor = dmi.get("system_vendor", "")
    product = dmi.get("product_name", "")
    version = dmi.get("product_version", "")
    if vendor.upper().startswith("LENOVO") and version:
        # Lenovo stores the machine type in product_name ("20L7CTO1WW") and
        # the commercial name in product_version ("ThinkPad T480s").
        product = f"{version} ({product})" if product else version
    if vendor or product:
        text = " ".join(f"{vendor} {product}".split())
    else:
        text = ""
    board = " ".join(f"{dmi.get('board_vendor', '')} {dmi.get('board_name', '')}".split())
    if not product and board:
        text = _("scheda madre {board}").format(board=board)
    elif board and dmi.get("board_name") and dmi.get("board_name") not in text and \
            (facts.get("platform") or {}).get("form_factor") == "desktop":
        text = _("{model} (scheda madre {board})").format(model=text, board=board)
    return text or _("non dichiarato dal produttore")


def _processor(facts: dict, profile: dict | None) -> str:
    cpu = facts.get("cpu") or {}
    name = _cpu_name(cpu.get("name") or (profile or {}).get("cpu_name", ""))
    if not name:
        return _("non rilevato")
    parts = []
    gen = (profile or {}).get("cpu_generation") or 0
    code = (profile or {}).get("cpu_codename") or ""
    if cpu.get("vendor") == "intel":
        if not gen and cpu.get("class") == "client" and cpu.get("candidates"):
            from .cpu import pick_candidate
            cand = pick_candidate(cpu)
            gen, code = cand["generation"], cand["codename"]
        if gen and cpu.get("class", "client") == "client":
            parts.append(_("{ordinal} generazione").format(ordinal=ordinal(gen))
                         + (f" ({code})" if code and code != "Unknown" else ""))
        elif cpu.get("microarch"):
            parts.append(localize(cpu["microarch"]))
    elif cpu.get("microarch"):
        parts.append(localize(cpu["microarch"]))
    cores, threads = cpu.get("cores") or 0, cpu.get("threads") or 0
    if cores and threads:
        parts.append(_("{cores} core / {threads} thread").format(cores=cores, threads=threads))
    return name + (" — " + ", ".join(parts) if parts else "")


def _gpu_rows(facts: dict) -> list[tuple[str, str]]:
    gpus = facts.get("gpus") or []
    if not gpus:
        return [(_("Scheda grafica"), _("non rilevata"))]
    role_label = {"igpu": _("integrata"), "dgpu": _("dedicata"), "virtual": _("virtuale"),
                  "unknown": _("tipo non determinato")}
    ordered = sorted(gpus, key=lambda g: {"igpu": 0, "dgpu": 1}.get(g.get("role"), 2))
    rows = []
    for i, g in enumerate(ordered):
        label = _("Scheda grafica") if i == 0 else _("Scheda grafica {n}").format(n=i + 1)
        rows.append((label, f"{g.get('name', '')} [{g.get('ids', '')}] — {role_label.get(g.get('role'), '')}"))
    return rows


def _nvidia(facts: dict) -> str:
    """Su quale uscita della NVIDIA Turing è il monitor e cosa dare a NVClean (macOS 27); "" senza la scheda."""
    from . import nvidia                    # qui, come in collect.py: «python3 -m hwprobe.nvidia» lo carica da sé
    return nvidia.summary_value(facts.get("nvidia") or {})


def _audio(facts: dict) -> str:
    audio = facts.get("audio") or {}
    codec = audio.get("onboard")
    if codec:
        text = " ".join(f"{codec.get('vendor', '')} {codec.get('model', '')}".split())
        if codec.get("renamed_by_linux"):
            text = _("{codec} (per Linux: {linux_name})").format(codec=text, linux_name=codec.get("linux_name"))
        return text or codec.get("vendor_id", "")
    if audio.get("controllers"):
        return _("presente, chip non identificato")
    return _("non rilevato")


def _ethernet(facts: dict) -> str:
    eth = (facts.get("network") or {}).get("ethernet") or []
    if not eth:
        usb_net = (facts.get("usb") or {}).get("network") or []
        if usb_net:
            return _("adattatore USB: {name}").format(name=usb_net[0].get("name", ""))
        return _("non presente")
    return "; ".join(f"{e.get('label') or e.get('name', '')} [{e.get('ids', '')}]" for e in eth[:3])


def _wifi(facts: dict) -> str:
    wifi = (facts.get("network") or {}).get("wifi") or []
    if not wifi:
        return _("non presente")
    return "; ".join(f"{w.get('name') or w.get('vendor_label', '')} [{w.get('ids', '')}]" for w in wifi[:2])


def _bluetooth(facts: dict) -> str:
    bt = (facts.get("usb") or {}).get("bluetooth") or []
    if not bt:
        return _("non rilevato")
    return "; ".join(f"{b.get('vendor_label', '')} [{b.get('ids', '')}]" for b in bt[:2])


def _disks(facts: dict) -> str:
    disks = (facts.get("storage") or {}).get("disks") or []
    if not disks:
        ctrls = (facts.get("storage") or {}).get("controllers") or []
        if any(c.get("kind") in ("vmd", "raid") for c in ctrls):
            return _("nessuno visibile (controller in modalità RAID/VMD)")
        return _("nessuno rilevato")
    kind = {"nvme": "NVMe", "sata": "SATA", "usb": "USB", "emmc": "eMMC", "sd": _("scheda SD"),
            "virtio": _("virtuale"), "scsi": "SCSI/SAS", "other": ""}
    parts = []
    for d in disks:
        t = kind.get(d.get("transport", ""), "")
        if d.get("transport") == "sata":
            t = _("SATA, disco meccanico") if d.get("rotational") else "SATA SSD"
        if d.get("transport") == "usb":
            t = _("USB, rimovibile") if d.get("removable") else "USB"
        parts.append(f"{d.get('model') or d.get('name', '')} {d.get('size', '')}" + (f" ({t})" if t else ""))
    return "; ".join(parts)


def _memory(facts: dict) -> str:
    mem = facts.get("memory") or {}
    installed, usable = mem.get("installed_mb"), mem.get("usable_mb")
    if installed:
        text = f"{installed / 1024:.0f} GB"
        modules = mem.get("modules") or []
        if modules:
            kinds = sorted({m.get("type", "") for m in modules if m.get("type")})
            one = len(modules) == 1
            if kinds:
                template = _("{size} ({n} modulo {kinds})") if one else _("{size} ({n} moduli {kinds})")
            else:
                template = _("{size} ({n} modulo)") if one else _("{size} ({n} moduli)")
            text = template.format(size=text, n=len(modules), kinds="/".join(localize(k) for k in kinds))
        return text
    if usable:
        return _("circa {gb} GB utilizzabili").format(gb=f"{usable / 1024:.1f}")
    return _("non rilevata")


def _type(facts: dict, profile: dict | None) -> str:
    plat = facts.get("platform") or {}
    form = (profile or {}).get("platform") or plat.get("form_factor", "")
    chassis = (facts.get("dmi") or {}).get("chassis_name", "")
    label = {"laptop": _("portatile"), "desktop": _("fisso")}.get(form, _("non determinato"))
    return label + (f" (chassis: {chassis})" if chassis else "")


def _firmware(facts: dict) -> str:
    fw = facts.get("firmware") or {}
    boot = (fw.get("boot_mode") or {}).get("value")
    parts = [{"uefi": "UEFI", "legacy": "Legacy (BIOS/CSM)"}.get(boot, _("modalità di avvio non determinabile"))]
    if boot == "uefi":
        parts.append(_yes_no((fw.get("secure_boot") or {}).get("value"), _("Secure Boot attivo"),
                             _("Secure Boot disattivato"), _("Secure Boot non determinabile")))
    dmi = facts.get("dmi") or {}
    bios = " ".join(f"{dmi.get('bios_vendor', '')} {dmi.get('bios_version', '')}".split())
    if bios:
        if dmi.get("bios_date"):
            parts.append(_("BIOS {bios} del {date}").format(bios=bios, date=dmi["bios_date"]))
        else:
            parts.append(f"BIOS {bios}")
    return ", ".join(parts)


def summary(facts: dict, profile: dict | None = None) -> list[tuple[str, str]]:
    """Ordered (label, value) rows in the current language.  Never raises."""
    facts = facts if isinstance(facts, dict) else {}
    rows: list[tuple[str, str]] = []

    def add(label: str, func) -> None:
        try:
            value = func()
        except Exception:  # noqa: BLE001
            value = _("non determinabile")
        if isinstance(value, list):
            rows.extend(value)
        elif value:
            rows.append((label, value))

    add(_("Modello"), lambda: _model(facts))
    add(_("Processore"), lambda: _processor(facts, profile))
    add(_("Scheda grafica"), lambda: _gpu_rows(facts))
    add(_("Monitor sulla NVIDIA"), lambda: _nvidia(facts))
    add(_("Audio"), lambda: _audio(facts))
    add(_("Rete cablata"), lambda: _ethernet(facts))
    add("Wi-Fi", lambda: _wifi(facts))
    add("Bluetooth", lambda: _bluetooth(facts))
    add(_("Dischi"), lambda: _disks(facts))
    add(_("Memoria"), lambda: _memory(facts))
    add(_("Tipo"), lambda: _type(facts, profile))
    add("Firmware", lambda: _firmware(facts))

    def chipset() -> str:
        chip = facts.get("chipset") or {}
        return chip.get("model") or (profile or {}).get("chipset", "")

    def touchpad() -> str:
        form = (profile or {}).get("platform") or (facts.get("platform") or {}).get("form_factor", "")
        tp = (facts.get("input") or {}).get("touchpad")
        if form != "laptop":
            return ""
        return localize(tp.get("detail", "")) if tp else _("non identificato")

    def cfg_lock() -> str:
        cfg = (facts.get("firmware") or {}).get("cfg_lock") or {}
        if (facts.get("cpu") or {}).get("vendor") != "intel":
            return ""
        return _yes_no(cfg.get("value"), _("attivo"), _("disattivato"),
                       _("non verificabile ({source})").format(source=localize(cfg.get("source", ""))))

    def thunderbolt() -> str:
        return _("presente") if (facts.get("thunderbolt") or {}).get("present") else ""

    def mac_model() -> str:
        return (profile or {}).get("smbios_model", "")

    add("Chipset", chipset)
    add("Touchpad", touchpad)
    add("Thunderbolt", thunderbolt)
    add("CFG Lock", cfg_lock)
    add(_("Mac di riferimento"), mac_model)
    return rows


# --------------------------------------------------------------------------
def _usb_ports(facts: dict) -> list[str]:
    """Every xHCI port: macOS 27 creates 15 at most, and which ones have a socket only the firmware knows."""
    ids = {d.get("address"): f"{d.get('vendor_id', '')}:{d.get('device_id', '')}" for d in facts.get("pci") or []
           if d.get("prog_if") == 0x30}
    hubs = [h for h in (facts.get("usb") or {}).get("root_hubs") or [] if h.get("controller") in ids and h.get("port_list")]
    if not hubs:
        return []
    board = (facts.get("dmi") or {}).get("board_name") or "?"
    lines = ["", _("Porte USB (scheda madre: {board}):").format(board=board),
             "  " + _("(+ = occupata; hotplug = presa, hardwired = collegata dentro, not used = senza presa)")]
    for h in sorted(hubs, key=lambda h: (h["controller"], float(h.get("speed_mbps") or 0))):
        ports = ", ".join(f"{p['port']}{'+' if p['in_use'] else ''} {p['type']}" for p in h["port_list"])
        lines.append(f"  xHCI {h['controller']} {ids[h['controller']]}  {h.get('speed_mbps') or '?'} Mb/s: {ports}")
    return lines


def render_text(facts: dict, profile: dict | None = None, corrections: list | None = None,
                checks: list | None = None) -> str:
    """The plain-text report, in the current language."""
    def section(title: str) -> list[str]:
        return ["", title, "-" * len(title)]

    title = _("RAPPORTO HARDWARE — HackMate-Live")
    lines = [title, "=" * (len(title) + 1), ""]
    lines.append(_("Raccolto il: {when}").format(when=facts.get("collected_at", "")))
    if facts.get("root") not in (None, "/"):
        lines.append(_("Albero analizzato: {root}").format(root=facts.get("root")))
    lines += section(_("RIEPILOGO"))
    rows = summary(facts, profile)
    width = max((len(label) for label, _value in rows), default=0)
    for label, value in rows:
        lines.append(f"{label + ':':<{width + 1}} {value}")

    if checks is None:
        checks = run_checks(facts, profile)
    lines += section(_("CONTROLLI PRIMA DI INIZIARE"))
    for c in checks:
        level = _LEVEL_LABEL.get(c.get("level"))
        lines.append(f"[{_(level) if level else '?'}] {c.get('title', '')}")
        if c.get("detail"):
            lines.append(f"    {c['detail']}")
        if c.get("fix"):
            lines.append("    " + _("Cosa fare: {fix}").format(fix=c["fix"]))
    if not checks:
        lines.append(_("(nessuno)"))

    advice = advise_macos(facts, profile, checks)
    lines += section(_("QUALE macOS SCEGLIERE IN HACKMATE"))
    lines.append(_("Consigliato per questo computer: {name}").format(name=macos_headline(advice)))
    for item in advice.get("reasons") or []:
        lines.append(_("Perché non una versione più recente: {title}").format(title=item["title"]))
        lines.append(f"    {item['detail']}")
    level = _LEVEL_LABEL["info"]
    for item in advice.get("notes") or []:
        lines.append(f"[{_(level)}] {item['title']}")
        lines.append(f"    {item['detail']}")
    offered = advice.get("available") or []
    if offered:
        lines.append(_("HackMate propone: da {oldest} a {newest}").format(
            oldest=offered[-1]["name"], newest=offered[0]["name"]))

    # A different route to macOS (27, Apple-silicon build translated): its own requirements.
    result = assess_stambha(facts, profile)
    lines += section(_("macOS 27 CON STAMBHA (SPERIMENTALE)"))
    lines.append(_("Esito: {verdict} — requisiti di Stambha {version}").format(
        verdict=stambha_headline(result), version=result.get("version", "")))
    for c in result.get("items") or []:
        level = _LEVEL_LABEL.get(c.get("level"))
        lines.append(f"[{_(level) if level else '?'}] {c.get('title', '')}")
        if c.get("detail"):
            lines.append(f"    {c['detail']}")
        if c.get("fix"):
            lines.append("    " + _("Cosa fare: {fix}").format(fix=c["fix"]))
    lines += stambha_speed(result)

    if corrections is not None:
        lines += section(_("CORREZIONI AL PROFILO DI HACKMATE"))
        if not corrections:
            lines.append(_("Nessuna: la rilevazione di HackMate coincide con le letture a basso livello."))
        for c in corrections:
            lines.append(f"{c.get('field')}: {c.get('old')!r} -> {c.get('new')!r}")
            lines.append("    " + _("Motivo: {reason}").format(reason=c.get("reason", "")))

    lines += section(_("DETTAGLI TECNICI"))
    cpu = facts.get("cpu") or {}
    fw = facts.get("firmware") or {}
    lines.append(_("CPUID: {signature} — {microarch} (fonte: {source})").format(
        signature=cpu.get("signature", "?"), microarch=localize(cpu.get("microarch", "?")),
        source=localize(cpu.get("source", ""))))
    for key, label in (("boot_mode", _("Avvio")), ("secure_boot", "Secure Boot"), ("cfg_lock", "CFG Lock"),
                       ("vt_d", "VT-d / AMD-Vi"), ("tpm", "TPM")):
        item = fw.get(key) or {}
        lines.append(_("{label}: {value} (fonte: {source})").format(
            label=label, value=repr(item.get("value")), source=localize(item.get("source", ""))))
    plat = facts.get("platform") or {}
    lines.append(_("Tipo di computer: {form} — {reason}").format(
        form=plat.get("form_factor") or "?", reason=localize(plat.get("reason", ""))))
    tp = (facts.get("input") or {}).get("touchpad")
    if tp:
        lines.append(_("Touchpad: {name} — {detail} (attendibilità {confidence})").format(
            name=tp.get("name", ""), detail=localize(tp.get("detail", "")),
            confidence=localize(tp.get("confidence", ""))))
    lines.append("")
    lines.append(_("Dispositivi PCI (indirizzo, id, classe, percorso OpenCore, nome):"))
    for dev in facts.get("pci") or []:
        name = " ".join(f"{dev.get('vendor_name', '')} {dev.get('device_name', '')}".split())
        lines.append(f"  {dev.get('address', '')}  {dev.get('vendor_id', '')}:{dev.get('device_id', '')}  "
                     f"[{dev.get('class', '')}]  {dev.get('oc_path', '')}  {name}")
    lines += _usb_ports(facts)
    codecs = (facts.get("audio") or {}).get("codecs") or []
    if codecs:
        lines += ["", _("Codec audio HDA:")]
        for c in codecs:
            lines.append("  " + _("scheda {card} codec {address}:").format(card=c.get("card"),
                                                                          address=c.get("codec_address"))
                         + f" {c.get('vendor_id', '')} {c.get('vendor', '')} {c.get('model', '')}"
                         + (" (HDMI/DisplayPort)" if c.get("display_audio") else ""))
    acpi = facts.get("acpi") or {}
    if acpi.get("tables"):
        lines += ["", _("Tabelle ACPI: {tables}").format(tables=" ".join(acpi["tables"]))]
    if facts.get("errors"):
        lines += ["", _("Letture non riuscite:")]
        for e in facts["errors"]:
            lines.append(f"  {e.get('section', '?')}: {e.get('error', '')}")
    lines += section(_("NOTA SULLA RISERVATEZZA"))
    lines += [
        _("facts.json e questo rapporto non contengono numeri di serie né indirizzi MAC."),
        _("Le tabelle con la chiave di Windows (MSDM, SLIC) e la tabella SMBIOS grezza (numero di serie, UUID)"),
        _("non vengono copiate nel rapporto."),
        "",
    ]
    return "\n".join(lines)


def _write(path: str, data: bytes) -> bool:
    try:
        with open(path, "wb") as fh:
            fh.write(data)
        return True
    except OSError:
        return False


def _copy_dir(tree: Tree, rel: str, dest: str, written: list[str], suffix: str, change=None) -> None:
    for name in tree.listdir(rel):
        if not _SAFE_NAME_RE.match(name) or name.upper().startswith(_PRIVATE_TABLES):
            continue
        src_rel = f"{rel}/{name}"
        if tree.isdir(src_rel):
            continue
        data = tree.read_bytes(src_rel, limit=_MAX_TABLE_BYTES)
        if data and change is not None:
            data = change(data)
        if not data:
            continue
        os.makedirs(dest, exist_ok=True)
        target = os.path.join(dest, name if "." in name else name + suffix)
        if _write(target, data):
            written.append(target)


def write_report(facts: dict, outdir: str, profile: dict | None = None, corrections: list | None = None) -> list[str]:
    """Write the report bundle to ``outdir`` and return the written paths.

    facts.json, rapporto-hardware.txt, profilo-hackmate.json (if a profile is
    given), acpi/*.aml (+ acpi/dynamic/), without MSDM and SLIC (Windows key and activation data) and
    without the raw SMBIOS table (serial number, UUID).  Raw tables are read
    from the same root the facts were collected from.  Files that cannot be
    read (not root, table absent) are skipped silently.

    The file names and the layout are the same in every language; only the
    text inside rapporto-hardware.txt follows the current language.
    """
    written: list[str] = []
    os.makedirs(outdir, exist_ok=True)
    tree = Tree((facts or {}).get("root") or "/")

    path = os.path.join(outdir, "facts.json")
    if _write(path, json.dumps(facts, indent=2, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")):
        written.append(path)

    try:
        text = render_text(facts, profile, corrections)
    except Exception as exc:  # noqa: BLE001
        text = _("Rapporto non generato per un errore interno: {error}").format(
            error=f"{type(exc).__name__}: {exc}") + "\n"
    path = os.path.join(outdir, "rapporto-hardware.txt")
    if _write(path, text.encode("utf-8")):
        written.append(path)

    if profile is not None:
        payload = {"profile": profile, "corrections": corrections or []}
        path = os.path.join(outdir, "profilo-hackmate.json")
        if _write(path, json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")):
            written.append(path)

    try:
        acpi_dir = os.path.join(outdir, "acpi")
        _copy_dir(tree, ACPI_TABLES, acpi_dir, written, ".aml")
        _copy_dir(tree, f"{ACPI_TABLES}/dynamic", os.path.join(acpi_dir, "dynamic"), written, ".aml")
    except Exception:  # noqa: BLE001 - raw dumps are best effort
        pass
    try:
        _copy_extra(tree, facts or {}, outdir, written)
    except Exception:  # noqa: BLE001 - best effort too
        pass
    return written


def _copy_extra(tree: Tree, facts: dict, outdir: str, written: list[str]) -> None:
    """What driver work asks for and facts.json cannot hold: the whole text of each HD Audio codec (pins, verbs:
    what AnathemaHDA or a layout is built from), the HID report descriptors (touchpad, touchscreen, keyboard cover)
    and the inventory in Anathema's own format.  None of them holds a serial number."""
    for card in tree.listdir("/proc/asound"):
        if not re.match(r"^card\d+$", card):
            continue
        for name in tree.listdir(f"/proc/asound/{card}"):
            m = re.match(r"^codec#(\d+)$", name)
            data = tree.read_bytes(f"/proc/asound/{card}/{name}", limit=4 * 1024 * 1024) if m else None
            if data:
                os.makedirs(os.path.join(outdir, "audio"), exist_ok=True)
                path = os.path.join(outdir, "audio", f"{card}-codec{m.group(1)}.txt")
                if _write(path, data):
                    written.append(path)
    for name in tree.listdir("/sys/bus/hid/devices"):
        data = tree.read_bytes(f"/sys/bus/hid/devices/{name}/report_descriptor", limit=65536)
        if data and _SAFE_NAME_RE.match(name.replace(":", "_")):
            os.makedirs(os.path.join(outdir, "hid"), exist_ok=True)
            path = os.path.join(outdir, "hid", name.replace(":", "_") + ".bin")
            if _write(path, data):
                written.append(path)
    if facts.get("pci"):
        path = os.path.join(outdir, anathema.INVENTORY_NAME)
        if _write(path, anathema.inventory_text(facts).encode("utf-8")):
            written.append(path)
