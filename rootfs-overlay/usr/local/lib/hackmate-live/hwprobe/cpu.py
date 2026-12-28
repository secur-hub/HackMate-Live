"""CPU identification from CPUID family/model/stepping.

HackMate derives the CPU generation from the iGPU PCI id and, failing that,
from the marketing name ("i5-8350U").  That misses every CPU whose name has no
iN-NNNN pattern (Pentium, Celeron, Core m, "Core 7 150U", engineering samples).
The CPUID signature is what the silicon itself reports and maps to a
micro-architecture without guessing.

The model tables follow arch/x86/include/asm/intel-family.h and
arch/x86/kernel/cpu/amd.c of the Linux kernel.  The (generation, codename,
oc_platform) triples use HackMate's own vocabulary (hardware.py), because they
are written back into its profile.
"""

from __future__ import annotations

import re
import struct

from .i18n import F_, N_, _
from .util import Tree, parse_int

# --------------------------------------------------------------------------
# Intel family 6
# --------------------------------------------------------------------------
# class: "client"  mainstream desktop/laptop parts - generation can be filled in
#        "hedt"    HEDT / server parts - HackMate has its own naming policy for
#                  these, never override
#        "atom"    Atom-class cores (no macOS support worth the name)
#        "legacy"  pre-Nehalem
_SNB = (2, "Sandy Bridge", "Sandy Bridge")
_IVB = (3, "Ivy Bridge", "Ivy Bridge")
_HSW = (4, "Haswell", "Haswell")
_BDW = (5, "Broadwell", "Broadwell")
_SKL = (6, "Skylake", "Skylake")
_KBL = (7, "Kaby Lake", "Kaby Lake")
_KBLR = (8, "Kaby Lake-R", "Kaby Lake-R")
_CFL = (8, "Coffee Lake", "Coffee Lake")
_WHL = (8, "Whiskey Lake", "Whiskey Lake")
_CFLR = (9, "Coffee Lake Refresh", "Coffee Lake")
_CML = (10, "Comet Lake", "Comet Lake")
_ICL = (10, "Ice Lake", "Ice Lake")
_TGL = (11, "Tiger Lake", "Tiger Lake")
_RKL = (11, "Rocket Lake", "Rocket Lake")
_ADL = (12, "Alder Lake", "Alder Lake")
_RPL = (13, "Raptor Lake", "Raptor Lake")
_RPLR = (14, "Raptor Lake Refresh", "Raptor Lake")
_MTL = (14, "Meteor Lake", "Meteor Lake")
_ARL = (15, "Arrow Lake", "Arrow Lake")
_NHM = (1, "Nehalem/Westmere", "Nehalem/Westmere")

# model -> (microarchitecture label, class, candidates)
_INTEL_FAM6: dict[int, tuple[str, str, tuple]] = {
    0x0F: ("Core 2 (Merom)", "legacy", ()),
    0x16: ("Core 2 (Merom-L)", "legacy", ()),
    0x17: ("Core 2 (Penryn)", "legacy", ()),
    0x1D: ("Core 2 (Dunnington)", "legacy", ()),
    0x1A: ("Nehalem (Bloomfield/EP)", "client", (_NHM,)),
    0x1E: ("Nehalem (Lynnfield/Clarksfield)", "client", (_NHM,)),
    0x1F: ("Nehalem (Auburndale/Havendale)", "client", (_NHM,)),
    0x2E: ("Nehalem-EX", "hedt", (_NHM,)),
    0x25: ("Westmere (Arrandale/Clarkdale)", "client", (_NHM,)),
    0x2C: ("Westmere (Gulftown/EP)", "client", (_NHM,)),
    0x2F: ("Westmere-EX", "hedt", (_NHM,)),
    0x2A: ("Sandy Bridge", "client", (_SNB,)),
    0x2D: ("Sandy Bridge-E/EP", "hedt", (_SNB,)),
    0x3A: ("Ivy Bridge", "client", (_IVB,)),
    0x3E: ("Ivy Bridge-E/EP", "hedt", (_IVB,)),
    0x3C: ("Haswell", "client", (_HSW,)),
    0x45: ("Haswell-ULT", "client", (_HSW,)),
    0x46: ("Haswell (Crystal Well)", "client", (_HSW,)),
    0x3F: ("Haswell-E/EP", "hedt", (_HSW,)),
    0x3D: ("Broadwell-U/Y", "client", (_BDW,)),
    0x47: ("Broadwell-H/DT", "client", (_BDW,)),
    0x4F: ("Broadwell-E/EP", "hedt", (_BDW,)),
    0x56: ("Broadwell-DE", "hedt", (_BDW,)),
    0x4E: ("Skylake-U/Y", "client", (_SKL,)),
    0x5E: ("Skylake-S/H", "client", (_SKL,)),
    0x55: ("Skylake-X / Cascade Lake-X", "hedt", (_SKL,)),
    0x66: ("Cannon Lake", "hedt", ()),          # too rare/odd to auto-fill
    0xA5: ("Comet Lake-S/H", "client", (_CML,)),
    0xA6: ("Comet Lake-U", "client", (_CML,)),
    0x7E: ("Ice Lake-U/Y", "client", (_ICL,)),
    0x7D: ("Ice Lake", "client", (_ICL,)),
    0x6A: ("Ice Lake-SP", "hedt", ()),
    0x6C: ("Ice Lake-D", "hedt", ()),
    0x8C: ("Tiger Lake-U", "client", (_TGL,)),
    0x8D: ("Tiger Lake-H", "client", (_TGL,)),
    0xA7: ("Rocket Lake-S", "client", (_RKL,)),
    0xA8: ("Rocket Lake", "client", (_RKL,)),
    0x8A: ("Lakefield", "atom", ()),
    0x97: ("Alder Lake-S", "client", (_ADL,)),
    0x9A: ("Alder Lake-P/H/U", "client", (_ADL,)),
    0xB7: ("Raptor Lake-S", "client", (_RPL, _RPLR)),
    0xBA: ("Raptor Lake-P/H/U", "client", (_RPL, _RPLR)),
    0xBF: ("Raptor Lake-S/HX", "client", (_RPL, _RPLR)),
    0xAA: ("Meteor Lake-H/U", "client", (_MTL,)),
    0xAC: ("Meteor Lake", "client", (_MTL,)),
    0xC5: ("Arrow Lake-H", "client", (_ARL,)),
    0xC6: ("Arrow Lake-S", "client", (_ARL,)),
    0xB5: ("Arrow Lake-U", "client", (_ARL,)),
    0xBD: ("Lunar Lake", "client", (_ARL,)),    # HackMate files Core Ultra 200V under gen 15
    0x8F: ("Sapphire Rapids", "hedt", ()),
    0xCF: ("Emerald Rapids", "hedt", ()),
    0xAD: ("Granite Rapids", "hedt", ()),
    0xAE: ("Granite Rapids-D", "hedt", ()),
    # Atom-class cores
    0x1C: ("Atom (Bonnell)", "atom", ()),
    0x26: ("Atom (Bonnell, Lincroft)", "atom", ()),
    0x27: ("Atom (Saltwell, Penwell)", "atom", ()),
    0x35: ("Atom (Saltwell, Cloverview)", "atom", ()),
    0x36: ("Atom (Saltwell, Cedarview)", "atom", ()),
    0x37: ("Atom (Silvermont, Bay Trail)", "atom", ()),
    0x4A: ("Atom (Silvermont, Merrifield)", "atom", ()),
    0x4D: ("Atom (Silvermont, Avoton)", "atom", ()),
    0x5A: ("Atom (Airmont, Moorefield)", "atom", ()),
    0x5D: ("Atom (SoFIA)", "atom", ()),
    0x4C: ("Atom (Airmont, Braswell/Cherry Trail)", "atom", ()),
    0x5C: ("Atom (Goldmont, Apollo Lake)", "atom", ()),
    0x5F: ("Atom (Goldmont, Denverton)", "atom", ()),
    0x7A: ("Atom (Goldmont Plus, Gemini Lake)", "atom", ()),
    0x86: ("Atom (Tremont, Snow Ridge)", "atom", ()),
    0x96: ("Atom (Tremont, Elkhart Lake)", "atom", ()),
    0x9C: ("Atom (Tremont, Jasper Lake)", "atom", ()),
    0xBE: ("Alder Lake-N (Gracemont)", "atom", ()),
}

# oc_platform values that are a plausible description of the same silicon.
# reconcile() only rewrites oc_platform when HackMate's value is outside this
# set (e.g. a Comet Lake CPU labelled "Ice Lake").
_OC_ACCEPT_8E = ("Kaby Lake", "Kaby Lake-R", "Coffee Lake", "Whiskey Lake", "Comet Lake")


def _intel_fam6(model: int, stepping: int | None) -> tuple[str, str, tuple, tuple]:
    """Return (microarch, class, candidates, accepted oc_platform values)."""
    if model == 0x8E:
        # One model number, five product families, split by stepping.
        if stepping == 9:
            return F_("Kaby Lake-U/Y (o Amber Lake-Y)"), "client", (_KBL, _KBLR), ("Kaby Lake", "Kaby Lake-R")
        if stepping == 10:
            return "Kaby Lake-R / Coffee Lake-U", "client", (_KBLR, _CFL), ("Kaby Lake-R", "Coffee Lake", "Whiskey Lake")
        if stepping == 11:
            return "Whiskey Lake-U", "client", (_WHL,), ("Whiskey Lake", "Coffee Lake", "Kaby Lake-R")
        if stepping == 12:
            return ("Whiskey Lake-U / Comet Lake-U", "client", (_WHL, _CML),
                    ("Whiskey Lake", "Coffee Lake", "Kaby Lake-R", "Comet Lake"))
        return F_("Kaby Lake / Coffee Lake (mobile, stepping sconosciuto)"), "client", (), _OC_ACCEPT_8E
    if model == 0x9E:
        if stepping == 9:
            return "Kaby Lake-S/H", "client", (_KBL,), ("Kaby Lake",)
        if stepping in (10, 11):
            return "Coffee Lake-S/H", "client", (_CFL, _CFLR), ("Coffee Lake",)
        if stepping in (12, 13):
            return "Coffee Lake Refresh", "client", (_CFLR, _CFL), ("Coffee Lake",)
        return F_("Kaby Lake / Coffee Lake (desktop, stepping sconosciuto)"), "client", (), ("Kaby Lake", "Coffee Lake")
    entry = _INTEL_FAM6.get(model)
    if not entry:
        return "", "unknown", (), ()
    name, klass, cands = entry
    accept = tuple(sorted({c[2] for c in cands}))
    return name, klass, cands, accept


# --------------------------------------------------------------------------
# AMD
# --------------------------------------------------------------------------
# HackMate's (generation, codename) pairs for AMD, see hardware._detect_amd_gen
AMD_GEN = {"Zen": 8, "Zen+": 8, "Zen 2": 10, "Zen 3": 11, "Zen 3+": 11, "Zen 4": 12, "Zen 5": 12}
AMD_PRE_ZEN = (0, "Pre-Zen (unsupported vanilla)")


def _amd(family: int, model: int) -> tuple[str, str, bool]:
    """Return (microarch label, zen level or "pre-zen"/"", is_apu)."""
    if family < 0x17:
        names = {0x0F: "K8", 0x10: "K10", 0x11: "K8/K10 (Turion X2)", 0x12: "K10 (Llano)", 0x14: "Bobcat",
                 0x15: "Bulldozer/Piledriver/Steamroller/Excavator", 0x16: "Jaguar/Puma"}
        return (names.get(family, F_("famiglia {family}").format(family=f"{family:#x}")), "pre-zen",
                family in (0x12, 0x14, 0x16))
    if family == 0x17:
        if model == 0x08:
            return "Zen+ (Pinnacle Ridge / Colfax)", "Zen+", False
        if model <= 0x0F:
            return "Zen (Summit Ridge / Whitehaven / Naples)", "Zen", False
        if model == 0x18:
            return "Zen+ (Picasso)", "Zen+", True
        if 0x10 <= model <= 0x1F:
            return "Zen (Raven Ridge)", "Zen", True
        if 0x20 <= model <= 0x2F:
            return "Zen (Dali / Raven2)", "Zen", True
        if 0x30 <= model <= 0x3F:
            return "Zen 2 (Castle Peak / Rome)", "Zen 2", False
        if 0x60 <= model <= 0x6F:
            return "Zen 2 (Renoir / Lucienne)", "Zen 2", True
        if 0x70 <= model <= 0x7F:
            return "Zen 2 (Matisse)", "Zen 2", False
        if 0x90 <= model <= 0x9F:
            return "Zen 2 (Van Gogh)", "Zen 2", True
        if 0xA0 <= model <= 0xAF:
            return "Zen 2 (Mendocino)", "Zen 2", True
        return F_("Zen/Zen 2 (modello {model})").format(model=f"{model:#x}"), "", False
    if family == 0x19:
        if model <= 0x0F:
            return "Zen 3 (Milan / Chagall)", "Zen 3", False
        if 0x10 <= model <= 0x1F:
            return "Zen 4 (Genoa / Storm Peak)", "Zen 4", False
        if 0x20 <= model <= 0x2F:
            return "Zen 3 (Vermeer)", "Zen 3", False
        if 0x40 <= model <= 0x4F:
            return "Zen 3+ (Rembrandt)", "Zen 3+", True
        if 0x50 <= model <= 0x5F:
            return "Zen 3 (Cezanne / Barcelo)", "Zen 3", True
        if 0x60 <= model <= 0x6F:
            return "Zen 4 (Raphael)", "Zen 4", False
        if 0x70 <= model <= 0x7F:
            return "Zen 4 (Phoenix / Hawk Point)", "Zen 4", True
        if 0xA0 <= model <= 0xAF:
            return "Zen 4c (Bergamo / Siena)", "Zen 4", False
        return F_("Zen 3/Zen 4 (modello {model})").format(model=f"{model:#x}"), "", False
    if family == 0x1A:
        if model <= 0x7F:
            apu = 0x20 <= model <= 0x2F or 0x60 <= model <= 0x7F
            return "Zen 5", "Zen 5", apu
        return F_("Zen 5 o successivo (modello {model})").format(model=f"{model:#x}"), "", False
    return F_("famiglia {family}").format(family=f"{family:#x}"), "", False


# --------------------------------------------------------------------------
# Readers
# --------------------------------------------------------------------------
def signature_from_eax(eax: int) -> tuple[int, int, int]:
    """Decode CPUID.1:EAX into (display family, display model, stepping)."""
    stepping = eax & 0xF
    model = (eax >> 4) & 0xF
    family = (eax >> 8) & 0xF
    ext_model = (eax >> 16) & 0xF
    ext_family = (eax >> 20) & 0xFF
    if family == 0xF:
        family += ext_family
    if (eax >> 8) & 0xF in (0x6, 0xF):
        model |= ext_model << 4
    return family, model, stepping


def _read_cpuid_device(tree: Tree) -> dict:
    """CPUID through /dev/cpu/0/cpuid (needs the cpuid module; optional)."""
    out: dict = {}
    leaf0 = tree.pread("/dev/cpu/0/cpuid", 16, 0)
    leaf1 = tree.pread("/dev/cpu/0/cpuid", 16, 1)
    if not leaf0 or not leaf1:
        return out
    _eax, ebx, ecx, edx = struct.unpack("<IIII", leaf0)
    out["vendor_id"] = struct.pack("<III", ebx, edx, ecx).decode("ascii", errors="replace")
    eax = struct.unpack("<IIII", leaf1)[0]
    out["eax"] = eax
    out["family"], out["model"], out["stepping"] = signature_from_eax(eax)
    leaf7 = tree.pread("/dev/cpu/0/cpuid", 16, 7) if _eax >= 7 else None
    if leaf7:
        out["hybrid"] = bool(struct.unpack("<IIII", leaf7)[3] >> 15 & 1)
    return out


# Intel models sold with two kinds of cores (and, for the same number, sometimes without E-cores: i5-12400):
# Lakefield, Alder Lake, Raptor Lake, Meteor Lake, Arrow Lake, Lunar Lake, Panther Lake
_HYBRID_FAM6 = {0x8A, 0x97, 0x9A, 0xB7, 0xBA, 0xBF, 0xAA, 0xAC, 0xB5, 0xC5, 0xC6, 0xBD, 0xCC}


def is_hybrid(tree: Tree, dev: dict, vendor: str, family: int | None, model: int | None, cores: int,
              threads: int) -> bool | None:
    """P and E cores together?  /proc/cpuinfo never says it: the kernel keeps X86_FEATURE_HYBRID_CPU out of the flags
    line (cpufeatures.h).  What says it: the processors listed by the E-cores' performance unit, /sys/devices/cpu_atom/cpus
    (the directory goes by the model: an i5-12400 can have it, empty), then CPUID 7 EDX bit 15, then, for the models that
    have E-cores, fewer than two threads per core with hyper-threading on.  None: nothing to tell from."""
    if vendor != "intel":
        return False if vendor else None
    atom = tree.read_bytes("/sys/devices/cpu_atom/cpus")
    if atom is not None:
        return bool(atom.strip())
    if "hybrid" in dev:
        return dev["hybrid"]
    if family == 6 and model in _HYBRID_FAM6:
        if cores < threads < 2 * cores:
            return True
        return False if tree.isdir("/sys/devices/cpu") else None
    return False if model is not None else None


def _parse_cpuinfo(text: str) -> dict:
    """First processor block of /proc/cpuinfo plus the topology of all blocks."""
    first: dict[str, str] = {}
    cores: set[tuple[str, str]] = set()
    sockets: set[str] = set()
    threads = 0
    block: dict[str, str] = {}

    def flush():
        nonlocal threads
        if not block:
            return
        if "processor" in block:
            threads += 1
            phys = block.get("physical id", "0")
            sockets.add(phys)
            cores.add((phys, block.get("core id", block.get("processor", "0"))))
        if not first:
            first.update(block)

    for line in text.splitlines():
        if not line.strip():
            flush()
            block = {}
            continue
        key, sep, value = line.partition(":")
        if sep:
            block[key.strip()] = value.strip()
    flush()
    return {"first": first, "threads": threads, "cores": len(cores), "sockets": len(sockets) or (1 if threads else 0)}


def collect_cpu(tree: Tree) -> dict:
    info = _parse_cpuinfo(tree.read_text("/proc/cpuinfo"))
    first = info["first"]
    vendor_id = first.get("vendor_id", "")
    family = parse_int(first.get("cpu family"), 10)
    model = parse_int(first.get("model"), 10)
    stepping = parse_int(first.get("stepping"), 10)
    source = "/proc/cpuinfo"

    dev = _read_cpuid_device(tree)
    if dev:
        # The device is the same data without the kernel in between; prefer it
        # only to fill gaps, and record a disagreement if one ever shows up.
        if family is None or model is None:
            family, model, stepping = dev["family"], dev["model"], dev["stepping"]
            vendor_id = vendor_id or dev.get("vendor_id", "")
            source = "/dev/cpu/0/cpuid"
        elif (family, model, stepping) == (dev["family"], dev["model"], dev["stepping"]):
            source = "/proc/cpuinfo + /dev/cpu/0/cpuid"

    vid = vendor_id.lower()
    if "intel" in vid:
        vendor = "intel"
    elif "amd" in vid or "hygon" in vid:
        vendor = "amd"
    elif vid:
        vendor = "other"
    else:
        vendor = ""

    has_flags = bool(first.get("flags"))
    flags = set((first.get("flags") or "").split())

    def flag(name: str) -> bool | None:
        # None = /proc/cpuinfo had no flags line: unknown, not "absent"
        return (name in flags) if has_flags else None
    cpu: dict = {
        "vendor": vendor,
        "vendor_id": vendor_id,
        "name": re.sub(r"\s+", " ", first.get("model name", "")).strip(),
        "family": family,
        "model": model,
        "stepping": stepping,
        "microcode": first.get("microcode", ""),
        "signature": "",
        "microarch": "",
        "class": "unknown",
        "candidates": [],
        "oc_accept": [],
        "amd_zen": "",
        "apu": False,
        "cores": info["cores"],
        "threads": info["threads"],
        "sockets": info["sockets"],
        "flags": {
            "avx": flag("avx"),
            "avx2": flag("avx2"),
            "sse4_2": flag("sse4_2"),
            # the rest of x86-64-v2, and AVX-512: asked for by Stambha
            "ssse3": flag("ssse3"),
            "sse4_1": flag("sse4_1"),
            "popcnt": flag("popcnt"),
            "cx16": flag("cx16"),
            "lahf_lm": flag("lahf_lm"),
            "avx512f": flag("avx512f"),
            "vmx": flag("vmx"),
            "svm": flag("svm"),
            "ht": flag("ht"),
            "hypervisor": flag("hypervisor"),
            "hybrid": is_hybrid(tree, dev, vendor, family, model, info["cores"], info["threads"]),
            # a time stamp counter that ticks at one rate in every state: what macOS 27 wants from every core
            "constant_tsc": flag("constant_tsc"),
            "nonstop_tsc": flag("nonstop_tsc"),
        },
        "source": source,
    }
    if family is None or model is None:
        return cpu
    cpu["signature"] = f"{family:02X}_{model:02X}H stepping {stepping if stepping is not None else '?'}"

    if vendor == "intel":
        if family == 6:
            name, klass, cands, accept = _intel_fam6(model, stepping)
            cpu["microarch"] = name
            cpu["class"] = klass
            cpu["candidates"] = [
                {"generation": g, "codename": c, "oc_platform": o} for (g, c, o) in cands
            ]
            cpu["oc_accept"] = list(accept)
        elif family == 15:
            cpu["microarch"] = "NetBurst (Pentium 4/D)"
            cpu["class"] = "legacy"
    elif vendor == "amd":
        name, zen, apu = _amd(family, model)
        cpu["microarch"] = name
        cpu["amd_zen"] = zen
        cpu["apu"] = apu
        cpu["class"] = "legacy" if zen == "pre-zen" else ("client" if zen else "unknown")
    return cpu


_INTEL_NAME_RE = re.compile(r"i[3579]-(\d{4,5})", re.IGNORECASE)


def generation_hint_from_name(name: str) -> int:
    """Marketing generation from an iN-NNNN model number, 0 if absent.

    Only used to choose between candidates that share one CPUID model
    (e.g. Whiskey Lake vs Comet Lake, Raptor Lake vs its refresh).
    """
    m = _INTEL_NAME_RE.search(name or "")
    if not m:
        return 0
    num = m.group(1)
    gen = int(num[:2]) if (len(num) == 5 or num[0] == "1") else int(num[0])
    return gen if 2 <= gen <= 15 else 0


def pick_candidate(cpu: dict, name: str = "") -> dict | None:
    """Choose the candidate matching the marketing name, else the first one."""
    cands = cpu.get("candidates") or []
    if not cands:
        return None
    hint = generation_hint_from_name(name or cpu.get("name", ""))
    for cand in cands:
        if cand["generation"] == hint:
            return cand
    return cands[0]


# Pentium/Celeron parts that share CPUID 06_8E stepping 12 across two
# generations and carry no iN-NNNN number to tell them apart.
_WHL_LOWEND_RE = re.compile(r"\b(5405U|4205U|4305U)\b", re.IGNORECASE)
_CML_LOWEND_RE = re.compile(r"\b(6405U|5205U|5305U)\b", re.IGNORECASE)


def decide_candidate(cpu: dict, name: str = "") -> dict | None:
    """Candidate to *write into a profile*, or None when it would be a guess.

    Everywhere but 06_8E stepping 12 the first candidate is the silicon's own
    family, so pick_candidate() is safe.  That one signature covers both
    Whiskey Lake-U (8th gen) and Comet Lake-U (10th gen), which need different
    OpenCore platforms: there the marketing name has to settle it.
    """
    cands = cpu.get("candidates") or []
    if not cands:
        return None
    if not (cpu.get("model") == 0x8E and cpu.get("stepping") == 12):
        return pick_candidate(cpu, name)
    name = name or cpu.get("name", "")
    hint = generation_hint_from_name(name)
    for cand in cands:
        if cand["generation"] == hint:
            return cand
    if _WHL_LOWEND_RE.search(name):
        return next((c for c in cands if c["codename"] == "Whiskey Lake"), None)
    if _CML_LOWEND_RE.search(name):
        return next((c for c in cands if c["codename"] == "Comet Lake"), None)
    return None


# --------------------------------------------------------------------------
# macOS 27 with Anathema: how many processors to start
# --------------------------------------------------------------------------
# Step 70 of Anathema's pipeline puts cpus=1 (one thread) in \anathema\xargs.txt; the live offers all of them when it
# writes the disk ("default", the user can still pick one) and can go back to one later.  Anathema's authors reached the
# desktop with all the cores on Haswell (Dell OptiPlex 9020, XPS 8700 4C/8T), Coffee Lake and a Ryzen 5 5500, their
# installer no longer sets cpus=1 (22ba390a), and a friend's i5-6600 runs with 4 of them.  Every fix for several
# processors they published is in the revision we use (since d7a1104): also 7d2d31f9, for the time stamp counters some AMD
# firmware leaves apart, and the longer time-outs for virtual machines (60717e8e, 90943735).  One processor is proposed
# only where there is a reason: a hybrid processor (a Raptor Lake stalled at "cpu 1" with cpus=4 or more) and a TSC that
# is not invariant (XNU panics with "Non-monotonic time" when the counters drift apart, and 7d2d31f9 only aligns them at
# boot).  What was never tried starts with all of them.
MACOS27_CPUS_WHY = {
    "one": N_("c'è un solo thread"),
    "virtual": N_("computer virtuale: il blocco IPI timeout visto sotto un hypervisor è corretto nella versione che usiamo"),
    "sockets": N_("più processori fisici: mai provato"),
    "hybrid": N_("processore ibrido (core P ed E): su un PC così, con 4 o più processori, a volte l'avvio si è bloccato"),
    "tsc": N_("il contatore del tempo (TSC) non è invariante: con più processori macOS può fermarsi"),
    "old": N_("su un processore così non è mai stato provato"),
    "intel": N_("Intel Haswell o più recente con TSC invariante: come i PC su cui gli autori di Anathema arrivano "
                "alla scrivania con tutti i core"),
    "amd": N_("AMD Ryzen con TSC invariante: gli autori di Anathema arrivano alla scrivania con tutti i core"),
}


# The processors that reached the desktop with several cores, by CPUID (family, model): only these are "recommended",
# the others are proposed and said to be never tried.
_MACOS27_TRIED = {
    ("intel", 6, 0x3C),     # Haswell: XPS 8700 and OptiPlex 9020 of Anathema's authors
    ("intel", 6, 0x5E),     # Skylake: a friend's i5-6600
    ("intel", 6, 0x9E),     # Coffee Lake (i9-9900K), stepping 10 and later; before that it is Kaby Lake, never tried
    ("amd", 0x19, 0x50),    # Ryzen 5 5500
}
# The same, by name: the CPUID of this one (6, 0x8E, 10) is also that of many Kaby Lake R laptops, never tried.
_MACOS27_TRIED_NAMES = ("i7-8560U",)    # a real NUC8, 4 cores and 8 threads: the screen lasted over 15 minutes


def macos27_cpus(cpu: dict, virtual: bool = False) -> dict:
    """{"sockets", "cores", "threads", "default": "tutti" or "1", "try": bool, "tried": bool, "why": key of
    MACOS27_CPUS_WHY}.  try: all of them are the proposal (default "tutti"); tried: seen working on this very model."""
    cpu = cpu if isinstance(cpu, dict) else {}
    flags = cpu.get("flags") or {}
    out = {"sockets": cpu.get("sockets") or 0, "cores": cpu.get("cores") or 0, "threads": cpu.get("threads") or 0,
           "default": "tutti", "try": True, "why": "old",
           "tried": (cpu.get("vendor"), cpu.get("family"), cpu.get("model")) in _MACOS27_TRIED
           and not (cpu.get("model") == 0x9E and (cpu.get("stepping") or 0) < 10)
           or any(n in (cpu.get("name") or "") for n in _MACOS27_TRIED_NAMES)}
    if out["threads"] == 1:
        out["why"] = "one"
    elif virtual or flags.get("hypervisor"):
        out["why"] = "virtual"
    elif out["sockets"] > 1:
        out["why"] = "sockets"
    elif flags.get("hybrid"):
        out["why"] = "hybrid"
    elif flags.get("constant_tsc") is False or flags.get("nonstop_tsc") is False:
        out["why"] = "tsc"
    elif cpu.get("vendor") == "intel" and cpu.get("class") == "client" and \
            max((c["generation"] for c in cpu.get("candidates") or []), default=0) >= 4:
        out["why"] = "intel"
    elif cpu.get("vendor") == "amd" and cpu.get("amd_zen") not in ("", "pre-zen", None):
        out["why"] = "amd"
    if out["why"] in ("one", "hybrid", "tsc"):
        out["default"], out["try"] = "1", False
    if out["why"] not in ("intel", "amd"):
        out["tried"] = False
    return out


def macos27_cpus_line(advice: dict) -> str:
    """One line for the reports: processors, cores, threads, and how many are proposed when installing."""
    why = MACOS27_CPUS_WHY.get(advice.get("why"), MACOS27_CPUS_WHY["old"])
    why = _(why)
    if advice.get("why") in ("intel", "amd") and not advice.get("tried"):
        why += _("; mai provato su questo modello")
    return _("Processori per macOS 27: {sockets} processore, {cores} core, {threads} thread; "
             "all'installazione si propone: {verdict} ({why}).").format(
        sockets=advice.get("sockets") or "?", cores=advice.get("cores") or "?", threads=advice.get("threads") or "?",
        verdict=_("tutti") if advice.get("try") else _("uno solo (cpus=1)"),
        why=why)
