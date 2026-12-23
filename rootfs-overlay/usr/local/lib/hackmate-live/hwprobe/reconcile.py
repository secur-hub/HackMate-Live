"""Correct HackMate's hardware profile with the low-level facts.

Rules of engagement:

* A field is rewritten only when the raw evidence is solid; otherwise
  HackMate's value stays and, if the two disagree, a *note* is recorded.
* Values use HackMate's own vocabulary and types, because config_gen.py,
  kexts.py and smbios.py consume them verbatim.
* Policy (SMBIOS model per generation, ...) is recomputed with HackMate's own
  helpers when its sources are importable; if they are not, the dependent
  field is left alone and a note says so.

Every applied change is returned as
``{"field", "old", "new", "reason"}`` (reason in the language current when
reconcile() runs, see i18n.py).
"""

from __future__ import annotations

import copy
import re

from . import cpu as cpu_mod
from . import upstream
from .i18n import N_, _, localize

_PCI_IDS_RE = re.compile(r"^[0-9a-f]{4}:[0-9a-f]{4}$", re.I)
_DISPLAY_AUDIO_HINTS = ("hdmi", "displayport", "display audio", "nvidia", "radeon", "dp audio")


class _Session:
    def __init__(self, profile: dict, facts: dict, src: str | None):
        self.p = copy.deepcopy(profile) if profile else {}
        self.facts = facts or {}
        self.src = src
        self.corrections: list[dict] = []
        self.notes: list[dict] = []
        self.changed: set[str] = set()

    def get(self, field: str, default=None):
        return self.p.get(field, default)

    def set(self, field: str, new, reason: str) -> bool:
        old = self.p.get(field)
        if old == new:
            return False
        self.p[field] = new
        self.corrections.append({"field": field, "old": old, "new": new, "reason": reason})
        self.changed.add(field)
        return True

    def note(self, field: str, suggested, reason: str) -> None:
        self.notes.append({"field": field, "current": self.p.get(field), "suggested": suggested, "reason": reason})


def reconcile(profile: dict, facts: dict, hackmate_src: str | None = None) -> tuple[dict, list[dict]]:
    """Return (corrected profile, list of applied corrections)."""
    result = reconcile_full(profile, facts, hackmate_src)
    return result["profile"], result["corrections"]


def reconcile_full(profile: dict, facts: dict, hackmate_src: str | None = None) -> dict:
    """Like reconcile(), plus the disagreements that were *not* applied."""
    s = _Session(profile, facts, hackmate_src)
    steps = (
        _cpu_vendor, _platform, _cpu_generation, _gpu, _audio, _ethernet, _wifi, _nvme,
        _thunderbolt, _touchpad, _board, _counts, _rebar, _smbios,
    )
    for step in steps:
        try:
            step(s)
        except Exception as exc:  # noqa: BLE001 - never lose HackMate's profile over a probe bug
            s.notes.append({"field": step.__name__.lstrip("_"), "current": None, "suggested": None,
                            "reason": _("controllo saltato per un errore interno: {error}").format(
                                error=f"{type(exc).__name__}: {exc}")})
    return {"profile": s.p, "corrections": s.corrections, "notes": s.notes}


# --------------------------------------------------------------------------
def _cpu_vendor(s: _Session) -> None:
    cpu = s.facts.get("cpu", {})
    current = str(s.get("cpu_vendor", "") or "").lower()
    target = cpu.get("vendor", "")
    if target not in ("intel", "amd"):
        # No CPUID data: still normalise the raw vendor string.
        if "intel" in current:
            target = "intel"
        elif "amd" in current:
            target = "amd"
        else:
            return
    if current != target:
        s.set("cpu_vendor", target,
              _("su Linux HackMate lascia il vendor grezzo del CPUID (es. 'genuineintel'), ma il resto del "
                "programma confronta con '{target}' come su Windows: senza questo valore salta SSDT e quirk "
                "specifici della piattaforma").format(target=target))


def _platform(s: _Session) -> None:
    plat = s.facts.get("platform", {})
    form = plat.get("form_factor", "")
    conf = plat.get("confidence", "")
    current = s.get("platform", "")
    reason = localize(plat.get("reason", ""))
    if plat.get("conflict"):
        s.note("platform", None, reason)
        return
    if not form or form == current:
        return
    apply = conf == "alta" or (form == "laptop" and conf == "media") or not current
    if not apply:
        s.note("platform", form, reason)
        return
    s.set("platform", form, reason)
    if form == "desktop":
        s.set("has_touchpad", False, _("computer fisso: nessun touchpad integrato"))
        s.set("touchpad_type", "n/a", _("computer fisso: nessun touchpad integrato"))


def _cpu_generation(s: _Session) -> None:
    cpu = s.facts.get("cpu", {})
    vendor = cpu.get("vendor")
    if not s.get("cpu_name") and cpu.get("name"):
        s.set("cpu_name", cpu["name"], _("nome del processore letto da /proc/cpuinfo"))
    if vendor == "intel":
        _cpu_intel(s, cpu)
    elif vendor == "amd":
        _cpu_amd(s, cpu)


def _cpu_intel(s: _Session, cpu: dict) -> None:
    cands = cpu.get("candidates") or []
    klass = cpu.get("class")
    sig = cpu.get("signature", "")
    arch = localize(cpu.get("microarch", ""))
    up_gen = s.get("cpu_generation", 0) or 0
    identifies = _("CPUID {sig} identifica {arch}").format(sig=sig, arch=arch)
    if klass != "client" or not cands:
        if klass in ("hedt", "atom", "legacy") and arch:
            s.note("cpu_generation", None,
                   _("CPUID {sig}: {arch}. Per questa classe di processori si lascia la valutazione di "
                     "HackMate").format(sig=sig, arch=arch))
        return
    gens = {c["generation"] for c in cands}
    gen_changed = False
    if up_gen not in gens:
        chosen = cpu_mod.decide_candidate(cpu, s.get("cpu_name", "") or cpu.get("name", ""))
        if chosen is None:
            s.note("cpu_generation", None,
                   _("CPUID {sig}: {arch}. La stessa firma copre due generazioni e il nome del processore non "
                     "permette di scegliere: generazione non modificata").format(sig=sig, arch=arch))
            return
        if not up_gen:
            why = _("CPUID {sig} identifica {arch} (HackMate non era riuscito a ricavare la generazione dal "
                    "nome)").format(sig=sig, arch=arch)
        else:
            why = _("CPUID {sig} identifica {arch} (HackMate indicava la generazione "
                    "{generation})").format(sig=sig, arch=arch, generation=up_gen)
        s.set("cpu_generation", chosen["generation"], why)
        s.set("cpu_codename", chosen["codename"], why)
        gen_changed = True
        matched = chosen
    else:
        same_gen = [c for c in cands if c["generation"] == up_gen]
        codename = s.get("cpu_codename", "") or ""
        matched = next((c for c in same_gen if c["codename"] == codename), same_gen[0])
        if codename in ("", "Unknown"):
            s.set("cpu_codename", matched["codename"], identifies)

    gen = s.get("cpu_generation", 0) or 0
    current_oc = s.get("oc_platform", "") or ""
    if gen == 11:
        # HackMate's own rule: Tiger Lake is laptop-only, Rocket Lake desktop-only.
        if gen_changed or "platform" in s.changed or current_oc in ("", "Unknown"):
            target = "Rocket Lake" if s.get("platform") == "desktop" else "Tiger Lake"
            s.set("oc_platform", target,
                  _("piattaforma OpenCore ricalcolata con la regola di HackMate per l'11ª generazione"))
    elif gen >= 12:
        if current_oc in ("", "Unknown"):
            s.set("oc_platform", matched["oc_platform"], identifies)
    else:
        accept = cpu.get("oc_accept") or []
        if accept and current_oc not in accept:
            s.set("oc_platform", matched["oc_platform"],
                  _("CPUID {sig} identifica {arch}: '{current}' indicherebbe un'altra famiglia "
                    "di processori (framebuffer grafico e quirk sbagliati)").format(
                        sig=sig, arch=arch, current=current_oc or _("vuoto")))


_ZEN_RE = re.compile(r"zen\s*(\d)?\s*(\+)?")


def _zen_level(codename: str) -> str | None:
    low = (codename or "").lower()
    if "pre-zen" in low:
        return "pre"
    m = _ZEN_RE.search(low)
    if not m:
        return None
    return f"{m.group(1) or '1'}{m.group(2) or ''}"


def _cpu_amd(s: _Session, cpu: dict) -> None:
    zen = cpu.get("amd_zen", "")
    sig = cpu.get("signature", "")
    arch = localize(cpu.get("microarch", ""))
    if not zen:
        return
    if zen == "pre-zen":
        gen, codename = cpu_mod.AMD_PRE_ZEN
    else:
        gen, codename = cpu_mod.AMD_GEN[zen], zen
    if _zen_level(s.get("cpu_codename", "")) != _zen_level(codename):
        s.set("cpu_codename", codename, _("CPUID {sig} identifica {arch}").format(sig=sig, arch=arch))
        s.set("cpu_generation", gen,
              _("CPUID {sig} identifica {arch} (numerazione interna di HackMate per AMD)").format(sig=sig, arch=arch))
    if not s.get("oc_platform"):
        s.set("oc_platform", "Ryzen", _("piattaforma OpenCore usata da HackMate per tutti i processori AMD"))


# --------------------------------------------------------------------------
def _gpu(s: _Session) -> None:
    gpus = s.facts.get("gpus") or []
    real = [g for g in gpus if g.get("role") != "virtual"]
    if not real:
        return
    if any(g.get("role") == "unknown" for g in real):
        s.note("gpu_vendor", None,
               _("una scheda video non è classificabile con certezza: lasciata la scelta di HackMate"))
        return
    if any(g["vendor"] == "intel" and g["role"] == "dgpu" for g in real):
        s.note("gpu_vendor", None, _("scheda Intel dedicata (Arc): HackMate non ha un ruolo per questo caso"))
        return
    igpu = next((g for g in real if g["role"] == "igpu"), None)
    nvidia = next((g for g in real if g["role"] == "dgpu" and g["vendor"] == "nvidia"), None)
    amd_d = next((g for g in real if g["role"] == "dgpu" and g["vendor"] == "amd"), None)

    # Same assignment HackMate's _classify_gpus() makes, fed with solid roles.
    if igpu:
        main, secondary = igpu, (nvidia or amd_d)
    elif amd_d and nvidia:
        main, secondary = amd_d, nvidia
    else:
        main, secondary = (nvidia or amd_d), None
    if not main:
        return

    def same(field_vendor: str, field_id: str, gpu: dict | None) -> bool:
        if gpu is None:
            return not s.get(field_vendor) and not s.get(field_id)
        return (s.get(field_vendor) == gpu["vendor"]
                and str(s.get(field_id, "") or "").lower() == gpu["ids"].lower())

    if same("gpu_vendor", "gpu_device_id", main) and same("dgpu_vendor", "dgpu_device_id", secondary):
        return

    # Reuse the name HackMate already produced for the same card, so the
    # strings its framebuffer logic greps for stay exactly as it expects.
    known_names = {}
    for nfield, ifield in (("gpu_name", "gpu_device_id"), ("dgpu_name", "dgpu_device_id")):
        ids = str(s.get(ifield, "") or "").lower()
        if ids and s.get(nfield):
            known_names[ids] = s.get(nfield)

    def name_of(gpu: dict) -> str:
        return known_names.get(gpu["ids"].lower()) or gpu["name"]

    def where(gpu: dict) -> str:
        return _("{ids} a {address}: {reason}").format(ids=gpu["ids"], address=gpu["address"],
                                                       reason=localize(gpu["role_reason"]))

    why_main = where(main)
    s.set("gpu_name", name_of(main), why_main)
    s.set("gpu_vendor", main["vendor"], why_main)
    s.set("gpu_device_id", main["ids"], why_main)
    if secondary:
        why = where(secondary)
        s.set("dgpu_name", name_of(secondary), why)
        s.set("dgpu_vendor", secondary["vendor"], why)
        s.set("dgpu_device_id", secondary["ids"], why)
    else:
        why = _("nessuna seconda scheda video presente sul bus PCI")
        s.set("dgpu_name", "", why)
        s.set("dgpu_vendor", "", why)
        s.set("dgpu_device_id", "", why)


# --------------------------------------------------------------------------
def _audio(s: _Session) -> None:
    audio = s.facts.get("audio") or {}
    codec = audio.get("onboard")
    current = str(s.get("audio_codec", "") or "")
    if not codec:
        if audio.get("note"):
            s.note("audio_codec", None, localize(audio["note"]))
        return
    vendor, model = codec.get("vendor", ""), codec.get("model", "")
    if not model:
        return
    ids = {"vendor_id": codec["vendor_id"], "card": codec["card"]}
    where = _("codec {vendor_id} sulla scheda audio {card}")
    if vendor == "Realtek" and model.startswith("ALC"):
        needle = model
        if model == "ALCS1220A":
            # Codec id 10ec:1168.  Linux itself prints it as "ALC1220", and
            # that is the key HackMate's layout table has (AppleALC ships
            # layout 1 for both): keep "ALC1220" in the string.
            desired, needle = "Realtek ALCS1220A (ALC1220)", "ALC1220"
        else:
            desired = f"Realtek {model}"
        if needle.lower() not in current.lower():
            if any(h in current.lower() for h in _DISPLAY_AUDIO_HINTS):
                why = _("codec {vendor_id} sulla scheda audio {card}; HackMate aveva letto il codec "
                        "HDMI/DisplayPort della scheda video")
            elif _PCI_IDS_RE.match(current):
                why = _("codec {vendor_id} sulla scheda audio {card}; HackMate aveva solo gli id PCI del controller")
            elif codec.get("renamed_by_linux"):
                why = _("codec {vendor_id} sulla scheda audio {card}; Linux lo chiama {linux_name} "
                        "(nome commerciale OEM)")
            elif codec["card"] != 0 or codec["codec_address"] != 0:
                why = _("codec {vendor_id} sulla scheda audio {card}; non è il primo codec della prima scheda, "
                        "l'unico che HackMate legge")
            else:
                why = where
            s.set("audio_codec", desired, why.format(linux_name=codec.get("linux_name"), **ids))
    else:
        looks_wrong = (not current or _PCI_IDS_RE.match(current)
                       or any(h in current.lower() for h in _DISPLAY_AUDIO_HINTS))
        desired = " ".join(f"{vendor} {model}".split())
        if looks_wrong and desired and desired.lower() != current.lower():
            s.set("audio_codec", desired, where.format(**ids))

    if codec.get("controller_on_root_bus"):
        dev, fn = codec.get("controller_pci_device"), codec.get("controller_pci_function")
        if dev is not None and (s.get("audio_pci_device") != dev or s.get("audio_pci_function") != fn):
            why = _("controller del codec integrato: {controller} ({ids})").format(
                controller=codec.get("controller"), ids=codec.get("controller_ids", ""))
            s.set("audio_pci_device", dev, why)
            s.set("audio_pci_function", fn, why)


# --------------------------------------------------------------------------
_OFF_ROOT_REASON = N_("il dispositivo è dietro un bridge PCIe ({addr}): i soli numeri device/funzione "
                      "indicherebbero un altro dispositivo del bus 0; con -1 HackMate usa il suo percorso predefinito")


def _set_pci_address(s: _Session, prefix: str, dev: dict) -> None:
    if dev.get("on_root_bus"):
        want = (dev["pci_device"], dev["pci_function"])
        why = _("indirizzo PCI reale {address}").format(address=dev["address"])
    else:
        want = (-1, -1)
        why = _(_OFF_ROOT_REASON).format(addr=dev["address"])
        if dev.get("oc_path"):
            # The profile cannot carry a path through a bridge; keep the exact
            # one available to whoever post-processes the generated config.
            s.note(f"{prefix}_pci_device", dev["oc_path"],
                   _("percorso OpenCore reale del dispositivo: {path}").format(path=dev["oc_path"]))
    if (s.get(f"{prefix}_pci_device"), s.get(f"{prefix}_pci_function")) != want:
        s.set(f"{prefix}_pci_device", want[0], why)
        s.set(f"{prefix}_pci_function", want[1], why)


def _section_failed(s: _Session, *sections: str) -> bool:
    errors = s.facts.get("errors") or []
    return any(isinstance(e, dict) and e.get("section") in sections for e in errors)


def _ethernet(s: _Session) -> None:
    if not s.facts.get("pci") or _section_failed(s, "pci", "network"):
        return  # PCI enumeration unavailable or incomplete: nothing solid to say
    net = s.facts.get("network") or {}
    eth_all = net.get("ethernet") or []
    eth = [e for e in eth_all if not e.get("virtual")]
    current = s.get("ethernet_chipset", "") or ""
    if not eth_all:
        if s.get("ethernet_name") or current:
            why = _("nessun controller Ethernet (classe PCI 0200) presente: la voce letta da HackMate "
                    "apparteneva a un altro dispositivo di rete")
            s.set("ethernet_name", "", why)
            s.set("ethernet_chipset", "", why)
            s.set("ethernet_pci_device", -1, why)
            s.set("ethernet_pci_function", -1, why)
        return
    if not eth:
        return  # only virtual NICs (VM): leave HackMate's view
    # Keep HackMate's pick when it names one of the real NICs.
    target = next((e for e in eth if e["chipset"] and e["chipset"] == current), None) or eth[0]
    where = {"ids": target["ids"], "address": target["address"], "label": target["label"]}
    pci_id = _("id PCI {ids} a {address} ({label})").format(**where)
    if target["chipset"]:
        if current != target["chipset"]:
            s.set("ethernet_chipset", target["chipset"], pci_id)
            s.set("ethernet_name", target["name"], pci_id)
    else:
        if current:
            # HackMate matched some name; our id table has no macOS driver key
            # for this NIC.  Do not overrule a name-based hit with "nothing".
            s.note("ethernet_chipset", "", _("{ids} a {address} ({label}): id non presente nella tabella dei "
                                             "controller con driver macOS").format(**where))
        if not s.get("ethernet_name"):
            s.set("ethernet_name", target["name"], pci_id)
    if not s.get("ethernet_name"):
        s.set("ethernet_name", target["name"], pci_id)
    _set_pci_address(s, "ethernet", target)


def _wifi(s: _Session) -> None:
    if not s.facts.get("pci") or _section_failed(s, "pci", "network"):
        return
    wifi = (s.facts.get("network") or {}).get("wifi") or []
    if not wifi:
        return
    target = wifi[0]
    where = {"ids": target["ids"], "address": target["address"], "vendor": target["vendor_label"]}
    current = s.get("wifi_chipset", "") or ""
    if target["chipset"]:
        if current != target["chipset"]:
            s.set("wifi_chipset", target["chipset"],
                  _("classe PCI rete senza fili, produttore dall'id {ids} a {address} ({vendor})").format(**where))
    elif current:
        s.note("wifi_chipset", "",
               _("{ids} a {address} ({vendor}): nessun driver macOS per questo produttore").format(**where))
    if not s.get("wifi_name"):
        s.set("wifi_name", target["name"], _("scheda Wi-Fi {ids} a {address} ({vendor})").format(**where))
    _set_pci_address(s, "wifi", target)


def _nvme(s: _Session) -> None:
    ctrls = [c for c in (s.facts.get("storage") or {}).get("controllers", []) if c.get("kind") == "nvme"]
    visible = [c for c in ctrls if not c.get("behind_vmd")]
    if not visible:
        return
    if not s.get("nvme_present"):
        s.set("nvme_present", True,
              _("controller NVMe (classe PCI 0108) a {address}").format(address=visible[0]["address"]))
    _set_pci_address(s, "nvme", visible[0])


def _thunderbolt(s: _Session) -> None:
    tb = s.facts.get("thunderbolt") or {}
    if tb.get("present") and not s.get("has_thunderbolt"):
        s.set("has_thunderbolt", True, _("controller Thunderbolt/USB4: {sources}").format(
            sources=", ".join(localize(src) for src in tb.get("sources", []))))


def _touchpad(s: _Session) -> None:
    if s.get("platform") != "laptop":
        return
    tp = (s.facts.get("input") or {}).get("touchpad")
    current = s.get("touchpad_type", "")
    if tp and tp.get("type"):
        solid = tp.get("confidence") == "alta"
        detail = localize(tp.get("detail", ""))
        if solid or current in ("", "n/a", "none"):
            if current != tp["type"]:
                s.set("touchpad_type", tp["type"], f"touchpad: {detail}")
            if not s.get("has_touchpad"):
                s.set("has_touchpad", True, f"touchpad: {detail}")
        elif current != tp["type"]:
            s.note("touchpad_type", tp["type"], _("touchpad: {detail} (indizio non conclusivo)").format(detail=detail))
    elif current in ("", "n/a"):
        # Platform was just corrected to laptop and nothing is known about
        # the touchpad: fall back on HackMate's own default.
        s.set("touchpad_type", "ps2", _("portatile senza touchpad identificato: valore predefinito di HackMate"))


def _board(s: _Session) -> None:
    dmi = s.facts.get("dmi") or {}
    if not s.get("board_vendor"):
        value = dmi.get("board_vendor") or dmi.get("system_vendor")
        if value:
            s.set("board_vendor", value.lower(), _("SMBIOS (produttore della scheda madre)"))
    if not s.get("board_name"):
        value = dmi.get("board_name") or dmi.get("product_name")
        if value:
            s.set("board_name", value.lower(), _("SMBIOS (modello della scheda madre)"))
    chip = s.facts.get("chipset") or {}
    model = chip.get("model", "")
    if model and s.get("cpu_vendor") == "intel":
        current = str(s.get("chipset", "") or "")
        if not current:
            s.set("chipset", model,
                  f"{localize(chip.get('source', ''))}: {chip.get('lpc_ids', '')} = {chip.get('lpc_name', '')}")
        elif current.upper() != model:
            s.note("chipset", model,
                   _("il controller LPC {ids} indica {model}; HackMate ha ricavato "
                     "{current} dal nome della scheda madre").format(ids=chip.get("lpc_ids", ""), model=model,
                                                                     current=current))


def _counts(s: _Session) -> None:
    cpu = s.facts.get("cpu") or {}
    if not s.get("core_count") and cpu.get("cores"):
        s.set("core_count", cpu["cores"], _("topologia dei core da /proc/cpuinfo"))
    if not s.get("thread_count") and cpu.get("threads"):
        s.set("thread_count", cpu["threads"], _("numero di processori logici da /proc/cpuinfo"))


def _rebar(s: _Session) -> None:
    if s.get("resizable_bar"):
        return
    for gpu in s.facts.get("gpus") or []:
        rebar = gpu.get("rebar")
        if rebar and rebar.get("current_size_mb", 0) > 256:
            # A false positive is harmless (ResizeAppleGpuBars=0 on a BAR that
            # is already minimal is a no-op); a miss leaves macOS with BARs it
            # cannot map.
            s.set("resizable_bar", True,
                  _("Resizable BAR in uso sulla scheda {ids}: BAR di {mb} MB "
                    "(registro di controllo della capability PCIe)").format(ids=gpu["ids"],
                                                                            mb=rebar["current_size_mb"]))
            return


def _smbios(s: _Session) -> None:
    if not ({"cpu_generation", "platform", "cpu_vendor"} & s.changed) and s.get("smbios_model"):
        return
    model = upstream.smbios_for(s.p, s.src)
    if model is None:
        if {"cpu_generation", "platform"} & s.changed or ("cpu_vendor" in s.changed and s.get("cpu_vendor") == "amd"):
            s.note("smbios_model", None,
                   _("processore o tipo di computer corretti, ma i sorgenti di HackMate non sono importabili: "
                     "modello SMBIOS non ricalcolato"))
        return
    s.set("smbios_model", model, _("modello Mac ricalcolato da HackMate dopo le correzioni"))
