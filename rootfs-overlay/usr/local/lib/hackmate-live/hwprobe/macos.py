"""Which macOS suits this computer best (the OpenCore route, up to macOS 26).

HackMate lets the user pick any version its own rules allow and shows the
newest one first.  The newest is not always the best choice: a version can be
installable and still leave a part of this very computer without a driver.
``advise()`` starts from HackMate's list - asked to HackMate itself when its
sources are importable, mirrored here otherwise - and lowers the suggestion
to the newest version on which everything that was detected works without
changes after the installation.

Every limit comes from the Dortania guides (OpenCore Install Guide, "Hardware
Limitations" and "macOS 26: Tahoe"; GPU Buyers Guide):

* SSE4.2 is required from macOS 10.14, AVX2 from macOS 13;
* Intel graphics: no driver from 10.14 (Sandy Bridge and older), from 12
  (Ivy Bridge), from 13 (Haswell, Broadwell);
* AMD Radeon HD 7000/8000 and R7/R9 200-300: highest supported 12;
* macOS 26 has no AppleHDA, so AppleALC (analog audio) does not work there.

``advise(facts, profile, checks)`` returns::

    {"status": "ok" | "compromise" | "blocked" | "none",
     "recommended": {"version": "15", "name": "macOS Sequoia (15)"} | None,
     "position": 2,                      # row in HackMate's list, 1 = first
     "available": [{"version", "name"}, ...],          # newest first
     "source": "hackmate" | "hwprobe",
     "reasons": [{"id", "max", "title", "detail"}, ...],   # why not newer
     "notes": [{"id", "title", "detail"}, ...]}

``ok``          the suggestion avoids every known limit
``compromise``  no version HackMate offers avoids them all: the closest one
``blocked``     the pre-flight checks found a blocker: no suggestion
``none``        HackMate offers no version for this hardware
"""

from __future__ import annotations

import re

from . import upstream
from .i18n import _, ordinal
from .reconcile import reconcile

STATUSES = ("ok", "compromise", "blocked", "none")
NEWEST = "26"

# (version, name as HackMate shows it, minimum Intel generation): the table of
# HackMate's recovery.MACOS_VERSIONS, newest first.  Used only when HackMate
# itself cannot be asked.
VERSIONS = (
    ("26", "macOS Tahoe (26)", 7),
    ("15", "macOS Sequoia (15)", 7),
    ("14", "macOS Sonoma (14)", 7),
    ("13", "macOS Ventura (13)", 6),
    ("12", "macOS Monterey (12)", 2),
    ("11", "macOS Big Sur (11)", 4),
    ("10.15", "macOS Catalina (10.15)", 4),
    ("10.14", "macOS Mojave (10.14)", 3),
    ("10.13", "macOS High Sierra (10.13)", 2),
    ("10.12", "macOS Sierra (10.12)", 2),
    ("10.11", "macOS El Capitan (10.11)", 2),
    ("10.10", "macOS Yosemite (10.10)", 2),
)
NAMES = {version: name for version, name, _gen in VERSIONS}

# Checks that mean "no graphics acceleration whatever the version".
_NO_GPU_CHECKS = {"gpu-unsupported", "igpu-xe-laptop", "igpu-needs-amd"}

# AMD cards whose driver ends with macOS 12: GCN 1-3 (pci.ids names).
_AMD_LEGACY = re.compile(r"Radeon (HD [78]\d{3}|R[579] M?[23]\d{2}|R9 (FURY|Nano))", re.I)


def version_key(version: str) -> tuple[int, ...]:
    """'10.15' -> (10, 15); anything unreadable sorts first."""
    try:
        return tuple(int(part) for part in str(version).split("."))
    except ValueError:
        return (0,)


def name_of(version: str) -> str:
    return NAMES.get(version, f"macOS {version}")


# --------------------------------------------------------------------------
# HackMate's list, mirrored
# --------------------------------------------------------------------------
def _minimum(generation: int, vendor: str, codename: str) -> str:
    if vendor == "amd":
        codename = codename.lower()
        for needle, version in (("zen 5", "15"), ("zen 4", "13"), ("zen 3", "11"), ("zen 2", "10.15")):
            if needle in codename:
                return version
        for gen, version in ((12, "13"), (11, "11"), (10, "10.15")):
            if generation >= gen:
                return version
        return "10.13"
    for gen, version in ((11, "11"), (10, "10.15"), (8, "10.13"), (7, "10.12"), (6, "10.11")):
        if generation >= gen:
            return version
    return "10.10"


def _nvidia_maximum(name: str) -> str | None:
    """Newest macOS with a driver for an NVIDIA card (None: no ceiling in HackMate's list)."""
    name = name.lower()
    if "titan rtx" in name or re.search(r"\brtx\s*[2345]\d{2,3}\b", name) or re.search(r"\bgtx\s*16\d{2}\b", name):
        return None
    if (re.search(r"\bgtx\s*(?:10\d{2}|9\d{2}|7(?:45|50)(?:\s*ti)?)\b", name)
            or re.search(r"\bgt\s*10(?:10|30)\b", name)
            or re.search(r"\bquadro\s+[pm]\d{3,4}\b", name)
            or re.search(r"\bquadro\s+k(?:620|1200|2200)\b", name)
            or "titan x" in name):
        return "10.13"
    if (re.search(r"\bgtx\s*(?:6(?:60|70|80|90)|7(?:60|70|80)(?:\s*ti)?)\b", name)
            or (re.search(r"\b(?:gtx\s+)?titan(?:\s+(?:black|z))?\b", name) and "titan x" not in name)
            or (re.search(r"\bquadro\s+k\d{3,4}\b", name)
                and not re.search(r"\bquadro\s+k(?:620|1200|2200)\b", name))):
        return "11"
    return "10.13"


def mirror_versions(profile: dict) -> list[tuple[str, str]]:
    """What HackMate's recovery.compatible_versions() answers, without HackMate."""
    generation = int(profile.get("cpu_generation") or 0)
    vendor = str(profile.get("cpu_vendor") or "")
    minimum = version_key(_minimum(generation, vendor, str(profile.get("cpu_codename") or "")))
    ceilings = []
    if profile.get("gpu_vendor") == "nvidia":
        ceilings.append(_nvidia_maximum(str(profile.get("gpu_name") or "")))
    cpu_name = str(profile.get("cpu_name") or "").lower()
    if "pentium" in cpu_name or "celeron" in cpu_name:
        ceilings.append("12")
    out = []
    for version, name, min_gen in VERSIONS:
        key = version_key(version)
        if key < minimum or any(c and key > version_key(c) for c in ceilings):
            continue
        if vendor != "amd" and generation < min_gen:
            continue
        out.append((version, name))
    return out


# --------------------------------------------------------------------------
# Limits of this hardware
# --------------------------------------------------------------------------
def _limit(cid: str, maximum: str, title: str, detail: str) -> dict:
    return {"id": f"macos-{cid}", "max": maximum, "title": title, "detail": detail}


def _note(cid: str, title: str, detail: str) -> dict:
    return {"id": f"macos-{cid}", "title": title, "detail": detail}


def limits(facts: dict, profile: dict) -> list[dict]:
    """Newest macOS on which each detected part still works unmodified."""
    out: list[dict] = []
    cpu = facts.get("cpu") or {}
    flags = cpu.get("flags") or {}
    if flags.get("sse4_2") is False:
        out.append(_limit("sse42", "10.13", _("Processore senza istruzioni SSE4.2"),
                          _("Da macOS Mojave (10.14) Apple richiede le istruzioni SSE4.2, che questo processore "
                            "non ha.")))
    elif flags.get("avx2") is False:
        out.append(_limit("avx2", "12", _("Processore senza istruzioni AVX2"),
                          _("Da macOS Ventura (13) Apple richiede le istruzioni AVX2: su questo processore le "
                            "versioni più recenti hanno bisogno di componenti aggiuntivi e si aggiornano con "
                            "più fatica.")))

    gpus = [g for g in facts.get("gpus") or [] if g.get("role") != "virtual"]
    laptop = profile.get("platform") == "laptop"
    amd_cards = [g for g in gpus if g.get("vendor") == "amd" and g.get("role") == "dgpu"]
    generation = int(profile.get("cpu_generation") or 0)
    igpu = next((g for g in gpus if g.get("role") == "igpu" and g.get("vendor") == "intel"), None)
    if igpu and profile.get("cpu_vendor") == "intel" and 1 <= generation <= 5 and (laptop or not amd_cards):
        last = "10.13" if generation <= 2 else "11" if generation == 3 else "12"
        out.append(_limit(
            "igpu", last, _("Grafica integrata Intel di {ordinal} generazione").format(ordinal=ordinal(generation)),
            _("{name}: Apple ha tolto il suo driver dopo {last}. Con le versioni successive lo schermo funziona "
              "senza accelerazione grafica, lento e a scatti.").format(
                  name=igpu.get("device_name") or igpu.get("name") or "Intel", last=name_of(last))))
    if not laptop:
        old = next((g for g in amd_cards if _AMD_LEGACY.search(f"{g.get('device_name', '')} {g.get('name', '')}")),
                   None)
        if old:
            out.append(_limit(
                "gpu-amd", "12", _("Scheda video AMD di vecchia generazione"),
                _("{name}: le Radeon HD 7000/8000 e R7/R9 serie 200 e 300 hanno il driver solo fino a macOS "
                  "Monterey (12).").format(name=old.get("device_name") or old.get("name") or "AMD")))

    audio = facts.get("audio") or {}
    codec = audio.get("onboard")
    if codec:
        chip = profile.get("audio_codec") or f"{codec.get('vendor', '')} {codec.get('model', '')}".strip()
        out.append(_limit(
            "audio", "15", _("Audio integrato: in macOS Tahoe (26) resta muto"),
            _("{name}: in macOS Tahoe Apple ha tolto il driver audio (AppleHDA) su cui si appoggia AppleALC, "
              "quindi con la configurazione di HackMate casse, cuffie e microfono del computer restano muti; "
              "funzionano invece l'audio via HDMI/DisplayPort e le periferiche audio USB. Esiste un driver "
              "nuovo, IOAudioHDA, che su alcuni PC li fa funzionare anche in Tahoe: è sperimentale, e a fine "
              "lavoro posso provarlo sulla chiavetta.").format(name=chip or _("Chip audio"))))
    return out


# Polaris ids no macOS driver takes (see checks.py): they do not lift any limit.
_AMD_NO_DRIVER = {"6fdf", "699f", "6987", "6981", "6985", "6995"}


def _usable_amd(facts: dict) -> str:
    """Name of a dedicated AMD card with a driver up to macOS 26, or ''."""
    for g in facts.get("gpus") or []:
        if g.get("vendor") != "amd" or g.get("role") != "dgpu":
            continue
        label = f"{g.get('device_name', '')} {g.get('name', '')}"
        if _AMD_LEGACY.search(label) or str(g.get("ids", "")).lower().partition(":")[2] in _AMD_NO_DRIVER:
            continue
        return g.get("device_name") or g.get("name") or "AMD"
    return ""


def _notes(facts: dict, recommended: dict | None, available: list[dict], check_ids: set[str],
           profile: dict | None = None) -> list[dict]:
    out: list[dict] = []
    profile = profile or {}
    offered = {v["version"] for v in available}
    generation = int(profile.get("cpu_generation") or 0)
    card = _usable_amd(facts)
    if (card and profile.get("cpu_vendor") == "intel" and profile.get("platform") == "desktop"
            and 4 <= generation <= 6 and "13" in offered and "14" not in offered):
        out.append(_note(
            "hackmate-amd", _("Con la scheda AMD l'hardware andrebbe oltre {name}").format(name=name_of("13")),
            _("HackMate decide le versioni guardando solo il processore ({ordinal} generazione), ma il limite di "
              "Apple riguarda la grafica integrata, che qui non disegna lo schermo: i driver della {card} ci sono "
              "anche in macOS Sequoia (15) e Tahoe (26). HackMate però non prepara quelle versioni per questo "
              "computer, quindi per ora la scelta è {name}.").format(
                  ordinal=ordinal(generation), card=card, name=name_of("13"))))
    if _NO_GPU_CHECKS & check_ids:
        out.append(_note("no-gpu", _("Nessuna versione avrà l'accelerazione grafica"),
                         _("Su questo computer manca una scheda video con driver macOS (vedi gli avvisi): "
                           "cambiare versione non toglie questo limite.")))
    if not recommended:
        return out
    key = version_key(recommended["version"])
    wifi = ((facts.get("network") or {}).get("wifi") or [{}])[0]
    if wifi.get("chipset") == "broadcom" and wifi.get("broadcom_native") and key > (13,) and "13" in offered:
        out.append(_note(
            "wifi-broadcom", _("Wi-Fi Broadcom {model}").format(model=wifi["broadcom_native"]),
            _("Con {name} il Wi-Fi richiede una modifica dopo l'installazione; fino a macOS Ventura (13) "
              "funziona da solo. Se il Wi-Fi integrato ti serve subito, scegli Ventura.").format(
                  name=recommended["name"])))
    elif wifi.get("chipset") == "intel" and key >= (15,):
        out.append(_note(
            "wifi-intel", _("Wi-Fi Intel"),
            _("Con {name} il Wi-Fi si gestisce con la piccola applicazione HeliPort. Solo fino a macOS Sonoma "
              "(14) può comparire nel menu Wi-Fi come su un Mac.").format(name=recommended["name"])))
    return out


# --------------------------------------------------------------------------
def advise(facts: dict, profile: dict | None = None, checks: list | None = None) -> dict:
    """The macOS version to pick in HackMate for this computer.  Never raises."""
    facts = facts if isinstance(facts, dict) else {}
    if profile is None:
        try:
            profile, _corrections = reconcile({}, facts)
        except Exception:  # noqa: BLE001
            profile = {}
    result = {"status": "none", "recommended": None, "position": 0, "available": [], "source": "hwprobe",
              "reasons": [], "notes": []}
    try:
        _advise(facts, profile, checks or [], result)
    except Exception:  # noqa: BLE001 - advice is optional: never take the probe down with it
        result.update(status="none", recommended=None, position=0, reasons=[], notes=[])
    return result


def _advise(facts: dict, profile: dict, checks: list, result: dict) -> None:
    listed = upstream.macos_versions(profile)
    if listed is None:
        listed = mirror_versions(profile)
    else:
        result["source"] = "hackmate"
    available = [{"version": version, "name": name} for version, name in listed]
    result["available"] = available
    check_ids = {str(c.get("id")) for c in checks if isinstance(c, dict)}
    if any(isinstance(c, dict) and c.get("level") == "block" for c in checks):
        result["status"] = "blocked"
        return
    if not available:
        result["notes"] = _notes(facts, None, available, check_ids, profile)
        return

    found = sorted(limits(facts, profile), key=lambda item: version_key(item["max"]))
    newest = version_key(available[0]["version"])
    ceiling = version_key(found[0]["max"]) if found else version_key(NEWEST)
    fitting = [v for v in available if version_key(v["version"]) <= ceiling]
    if fitting:
        recommended = fitting[0]
        result["status"] = "ok"
    else:
        # every version HackMate offers is newer than something here can take
        recommended = available[-1]
        result["status"] = "compromise"
    result["recommended"] = recommended
    result["position"] = available.index(recommended) + 1

    # Why not something newer: the limits at or below the newest version on
    # offer, or - when none of them explains it - HackMate's own ceiling.
    reasons = [item for item in found if version_key(item["max"]) <= newest and item["max"] != NEWEST]
    if not reasons and newest < version_key(NEWEST):
        reasons.append(_limit(
            "hackmate", available[0]["version"], _("Limite di HackMate per questo hardware"),
            _("Per questo processore e questa scheda video HackMate propone al massimo {name}.").format(
                name=available[0]["name"])))
    result["reasons"] = reasons
    result["notes"] = _notes(facts, recommended, available, check_ids, profile)


def headline(result: dict) -> str:
    """One sentence for the suggestion, in the current language."""
    status = result.get("status")
    recommended = result.get("recommended") or {}
    if status == "blocked":
        return _("nessuna: prima vanno risolti gli ostacoli segnalati")
    if status == "ok" and recommended:
        return recommended.get("name", "")
    if status == "compromise" and recommended:
        return _("{name} (con dei limiti)").format(name=recommended.get("name", ""))
    return _("HackMate non propone alcuna versione per questo hardware")
