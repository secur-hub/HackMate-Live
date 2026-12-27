"""Can this computer run macOS 27 with Stambha?

Stambha (https://github.com/garvitsurana271/stambha, built on Stela) boots
the Apple-silicon build of macOS on x86-64 PCs by translating its code.  It
has nothing in common with an OpenCore install, so its requirements are
checked here on their own, against the same low-level facts.

The rules mirror what Stambha itself publishes for the version named in
``REQUIREMENTS_VERSION``: the requirements table of its README and the device
tables of its sources (``recipes::nvidia_chip`` for the NVIDIA chips, the
Wi-Fi identity tables).  Stambha moves fast: when in doubt the wording says
"according to Stambha" rather than promising a result.

``assess(facts)`` returns::

    {"version": "0.6.7",
     "verdict": "ok" | "experimental" | "no" | "unknown",
     "todo": <number of things to fix first>,
     "items": [{"id", "level", "title", "detail", "fix"}, ...],
     "speed": None | {"level": "good" | "fair" | "slow", "title", "note",
                      "brakes": [{"id", "weight": "strong" | "mild", "text"}],
                      "helps": [<short text>, ...]}}

``speed`` is what the parts suggest about how fast the translated macOS will
feel.  It is an estimate from documented factors (AVX2, cores, memory, kind of
graphics and of disk), never a measurement, and it is only given when the
requirements are met.

``ok``            every published requirement is met (after the fixes listed)
``experimental``  it can start, but only on graphics Stambha calls experimental
                  (built-in Intel and Ryzen graphics, since 0.6.7)
``no``            a requirement that cannot be fixed by a setting is not met
``unknown``       the hardware could not be read

Levels are those of the pre-flight checks (block, warn, info, ok).
"""

from __future__ import annotations

import re

from .i18n import _
from .reconcile import reconcile

REQUIREMENTS_VERSION = "0.6.7"
VERDICTS = ("ok", "experimental", "no", "unknown")
LEVELS = ("block", "warn", "info", "ok")
SPEEDS = ("good", "fair", "slow")
CORES_FEW = 2                # at most this many cores: a strong brake
CORES_MODEST = 4             # at most this many: a mild one

RAM_MIN_MB = 7200            # "8 GB" machines report 7.4-7.9 GiB usable
RAM_IGPU_MIN_MB = 11200      # built-in graphics borrow RAM: 12 GB
RAM_GOOD_MB = 15000          # 16 GB recommended
FREE_SPACE_BYTES = 60 * 10**9
STICK_MIN_BYTES = 7_500_000_000   # "8 GB" sticks

# x86-64-v2, as /proc/cpuinfo names its parts
_V2_FLAGS = (("ssse3", "SSSE3"), ("sse4_1", "SSE4.1"), ("sse4_2", "SSE4.2"), ("popcnt", "POPCNT"),
             ("cx16", "CMPXCHG16B"), ("lahf_lm", "LAHF/SAHF"))

# NVIDIA device-id ranges of the chips Stambha's driver starts (Turing,
# Ampere, Ada, Blackwell): recipes::nvidia_chip in Stambha's sources.
_NVIDIA_CHIPS = (
    (0x1e00, 0x1fff), (0x2180, 0x21ff),                     # Turing: RTX 20, GTX 16
    (0x2200, 0x223f), (0x2400, 0x25ff),                     # Ampere: RTX 30
    (0x2680, 0x28ff),                                       # Ada: RTX 40
    (0x2b80, 0x2bff), (0x2c00, 0x2cff), (0x2d00, 0x2dff), (0x2f00, 0x2f7f),   # Blackwell: RTX 50
)

# Radeon RX 6000, 7000 and 9000 (RDNA 2, 3 and 4): "work" since 0.6.7, where
# 0.6.6 called RX 6000/7000 experimental and RX 9000 in testing.
_AMD_LISTED = re.compile(r"Navi\s?(2[1-4]|3[1-3]|4[48])\b|RX\s?[679]\d{3}", re.I)

# Wi-Fi, "vendor:device" -> chip.  WORKS: macOS's own Wi-Fi menu works
# according to the README.  EXPERIMENTAL: listed there as experimental.
_WIFI_WORKS = {
    "10ec:c852": "Realtek RTL8852CE",
    "14c3:7922": "MediaTek MT7922", "14c3:0616": "MediaTek MT7922", "0b48:7922": "MediaTek MT7922",
    # working since 0.6.7 (experimental in 0.6.6)
    "14c3:7961": "MediaTek MT7921", "14c3:0608": "MediaTek MT7921",
}
_WIFI_EXPERIMENTAL = {
    "8086:2723": "Intel AX200", "8086:2725": "Intel AX210",
    "8086:a840": "Intel BE201", "8086:7740": "Intel BE201", "8086:4d40": "Intel BE201",
    "14c3:7925": "MediaTek MT7925", "14c3:0717": "MediaTek MT7925", "14c3:7902": "MediaTek MT7902",
    "10ec:c822": "Realtek RTL8822CE", "10ec:c82f": "Realtek RTL8822CE",
    # new in 0.6.6
    "14c3:7920": "MediaTek MT7920", "10ec:c821": "Realtek RTL8821CE",
    "10ec:b852": "Realtek RTL8852BE", "10ec:b85b": "Realtek RTL8852BE",
    "14e4:43a3": "Broadcom BCM4350 (DW1820A)",
    # new in 0.6.7
    "8086:272b": "Intel BE200",
}
# Cards Stambha drives only with a boot option of its own (0.6.7):
# "vendor:device" -> (chip, option).
_WIFI_OPTION = {
    "8086:3166": ("Intel Wireless-AC 3165", "--intel-wifi-7000"),
}
# Intel built-in graphics with a known problem in the release notes of the
# version above: the GPU starts but the desktop can stay black (Lunar Lake),
# or the GPU does not start (Arrow Lake).
_INTEL_GPU_LUNAR_LAKE = {0x6420, 0x64a0, 0x64b0}
_INTEL_GPU_ARROW_LAKE = {0x7d41, 0x7d51, 0x7d67, 0x7dd1}
# Intel radios built into the chipset (CNVi): the PCI id names the chipset,
# the radio module (AX201, AX211 or an unsupported 9560/9462) only shows in
# the name.
_INTEL_CNVI = {"02f0", "06f0", "34f0", "3df0", "4df0", "43f0", "a0f0",
               "51f0", "51f1", "54f0", "7a70", "7af0", "7f70", "7e40", "2729"}
_INTEL_OLD_RADIO = re.compile(r"\b(9560|9462|9461|9260|8265|8260|7265|3168|3165|Wireless-AC)\b", re.I)

_ETHERNET_VENDORS = {"8086": "Intel", "10ec": "Realtek", "14e4": "Broadcom", "1d6a": "Aquantia",
                     "1969": "Qualcomm Atheros"}


def _item(cid: str, level: str, title: str, detail: str, fix: str = "") -> dict:
    return {"id": f"stambha-{cid}", "level": level, "title": title, "detail": detail, "fix": fix}


def _device_id(ids: str) -> int | None:
    try:
        return int(ids.split(":")[1], 16)
    except (IndexError, ValueError, AttributeError):
        return None


def gpu_class(gpu: dict, cpu_generation: int = 0) -> str:
    """'ok', 'experimental' or 'no' for one entry of ``facts["gpus"]``."""
    vendor = gpu.get("vendor")
    name = f"{gpu.get('device_name', '')} {gpu.get('name', '')}"
    if vendor == "nvidia":
        device = _device_id(gpu.get("ids", ""))
        if device is not None and any(low <= device <= high for low, high in _NVIDIA_CHIPS):
            return "ok"
        return "no"
    if vendor == "amd":
        if gpu.get("role") == "dgpu":
            return "ok" if _AMD_LISTED.search(name) else "no"
        # Ryzen built-in graphics: experimental since 0.6.7
        return "experimental" if gpu.get("role") == "igpu" else "no"
    if vendor == "intel":
        # "from 6th generation Core processors on" in Stambha's sources; the
        # README names Iris Xe and UHD.
        if cpu_generation >= 6 or re.search(r"Iris Xe|UHD", name, re.I):
            return "experimental"
        return "no"
    return "no"


def wifi_class(card: dict) -> tuple[str, str]:
    """('works' | 'experimental' | 'option' | 'depends' | 'no', chip name) for one Wi-Fi card."""
    ids = (card.get("ids") or "").lower()
    name = card.get("device_name") or card.get("name") or ids
    if ids in _WIFI_OPTION:
        return "option", _WIFI_OPTION[ids][0]
    if ids in _WIFI_WORKS:
        return "works", _WIFI_WORKS[ids]
    if ids in _WIFI_EXPERIMENTAL:
        return "experimental", _WIFI_EXPERIMENTAL[ids]
    vendor, _sep, device = ids.partition(":")
    if vendor == "8086":
        if _INTEL_OLD_RADIO.search(name):
            return "no", f"Intel {name}"
        if re.search(r"AX2[01]1", name):
            return "works", f"Intel {name}"
        if device in _INTEL_CNVI:
            return "depends", f"Intel {name}"
    return "no", name


# --------------------------------------------------------------------------
def _cpu(facts, ctx, out):
    cpu = facts.get("cpu") or {}
    flags = cpu.get("flags") or {}
    name = cpu.get("name") or _("questo processore")
    if cpu.get("vendor") not in ("intel", "amd"):
        out.append(_item("cpu", "block", _("Processore non adatto a Stambha"),
                         _("Stambha funziona solo su processori Intel e AMD a 64 bit."),
                         _("Non c'è una modifica da fare: serve un altro computer.")))
        return
    missing = [label for key, label in _V2_FLAGS if flags.get(key) is False]
    unknown = [label for key, label in _V2_FLAGS if flags.get(key) is None]
    if missing:
        out.append(_item(
            "cpu", "block", _("Processore troppo vecchio per Stambha"),
            _("{name}: Stambha richiede un processore di livello x86-64-v2 (Intel dal 2008, AMD dal 2011) e a "
              "questo mancano le istruzioni {missing}.").format(name=name, missing=", ".join(missing)),
            _("Non c'è una modifica da fare: serve un computer più recente.")))
    elif unknown:
        out.append(_item("cpu", "info", _("Processore: istruzioni non leggibili"),
                         _("Non ho potuto verificare se il processore è di livello x86-64-v2, richiesto da Stambha."),
                         _("Nessuna azione necessaria: Stambha lo verifica da sé all'avvio.")))
    elif flags.get("avx2"):
        extra = _("AVX2 e AVX-512") if flags.get("avx512f") else "AVX2"
        out.append(_item("cpu", "ok", _("Processore adatto"),
                         _("{name}: ha anche {extra}, che Stambha usa per tradurre più in fretta.").format(
                             name=name, extra=extra)))
    else:
        out.append(_item("cpu", "info", _("Processore adatto, ma senza AVX2"),
                         _("{name}: è sufficiente, ma senza le istruzioni AVX2 la traduzione di macOS sarà più "
                           "lenta.").format(name=name),
                         _("Nessuna azione necessaria.")))


def _graphics(facts, ctx, out):
    gpus = [g for g in facts.get("gpus") or [] if g.get("role") != "virtual"]
    gen = ctx["generation"]
    classes = [(gpu_class(g, gen), g) for g in gpus]
    best = next((c for c in ("ok", "experimental") if any(k == c for k, _g in classes)), "no")
    ctx["gpu"] = best
    ctx["igpu_only"] = best == "experimental" and not any(
        k == "experimental" and g.get("role") == "dgpu" for k, g in classes)
    chosen = next((g for k, g in classes if k == best), None)
    label = (chosen or {}).get("device_name") or (chosen or {}).get("name") or ""
    ctx["gpu_vendor"] = (chosen or {}).get("vendor")
    if best == "ok" and chosen.get("vendor") == "amd":
        out.append(_item("gpu", "ok", _("Scheda video supportata"),
                         _("{name}: secondo Stambha le Radeon RX 6000, 7000 e 9000 funzionano, anche se "
                           "qualche app può disegnare male.").format(name=label)))
        return
    if best == "ok":
        out.append(_item("gpu", "ok", _("Scheda video supportata"),
                         _("{name}: è tra le NVIDIA che Stambha accelera (GTX 16, RTX 20/30/40/50).").format(
                             name=label)))
        if ctx["laptop"] and any(g.get("role") == "igpu" for g in gpus):
            out.append(_item(
                "gpu-mux", "info", _("Portatile con due schede video"),
                _("Stambha disegna con la scheda NVIDIA. Se lo schermo interno è collegato alla grafica "
                  "integrata, l'immagine viene copiata da una scheda all'altra ed è più lenta."),
                _("Se il BIOS o il programma del produttore ha un selettore della grafica (MUX), scegli la "
                  "modalità «solo scheda dedicata» (dGPU only).")))
        return
    if best == "experimental":
        if chosen.get("vendor") == "amd":
            detail = _("{name}: Stambha dichiara la grafica integrata dei Ryzen capace di arrivare alla "
                       "scrivania di macOS su alcuni PC, ma ancora sperimentale.").format(name=label)
        else:
            detail = _("{name}: Stambha dichiara la grafica integrata Intel (Iris Xe, UHD) capace di arrivare "
                       "alla scrivania di macOS, ma ancora sperimentale.").format(name=label)
        out.append(_item("gpu", "warn", _("Scheda video: supporto sperimentale"), detail,
                         _("Si può provare, mettendo in conto blocchi e lentezza. Il supporto pieno oggi è per "
                           "le NVIDIA GTX 16 e RTX 20/30/40/50 e le Radeon RX 6000/7000/9000.")))
        if chosen.get("vendor") == "intel":
            _intel_known_issue(chosen, label, out)
        return
    if not gpus:
        if ctx["vm"]:
            detail = _("Questa è una macchina virtuale: Stambha ha bisogno della scheda video di un PC reale.")
        else:
            detail = _("Non ho riconosciuto alcuna scheda video.")
    else:
        names = ", ".join((g.get("device_name") or g.get("name") or "?") for g in gpus)
        detail = _("{names}: non è tra le schede che Stambha sa usare. Le NVIDIA GTX 10 e precedenti, le AMD "
                   "fino alla serie RX 5000 e le grafiche Intel più vecchie non sono previste.").format(names=names)
    out.append(_item("gpu", "block", _("Scheda video non supportata da Stambha"), detail,
                     _("Serve una NVIDIA GeForce GTX 16 o RTX 20/30/40/50 oppure una Radeon RX 6000/7000/9000 "
                       "(in via sperimentale: grafica integrata Intel recente o dei Ryzen).")))


def _intel_known_issue(gpu: dict, label: str, out: list) -> None:
    device = _device_id(gpu.get("ids", ""))
    if device in _INTEL_GPU_ARROW_LAKE:
        out.append(_item("gpu-noto", "warn", _("Grafica Arrow Lake: problema noto"),
                         _("{name}: secondo Stambha, su questa grafica (Arrow Lake) la scheda video non parte ancora "
                           "e non c'è una correzione conosciuta.").format(name=label),
                         _("Conviene aspettare una versione di Stambha che la segnali come risolta.")))
    elif device in _INTEL_GPU_LUNAR_LAKE:
        out.append(_item("gpu-noto", "warn", _("Grafica Lunar Lake: problema noto"),
                         _("{name}: secondo Stambha la grafica Lunar Lake ora si avvia, ma la scrivania di macOS può "
                           "restare nera con il solo puntatore.").format(name=label),
                         _("Si può provare, ma è probabile che non si arrivi alla scrivania.")))


def _memory(facts, ctx, out):
    mem = facts.get("memory") or {}
    installed = mem.get("installed_mb") or mem.get("usable_mb")
    if not installed:
        return
    gb = f"{installed / 1024:.0f}"
    if installed < RAM_MIN_MB:
        out.append(_item("ram", "block", _("Poca memoria per Stambha"),
                         _("Memoria rilevata: circa {gb} GB. Stambha ne richiede almeno 8 (16 consigliati).").format(
                             gb=f"{installed / 1024:.1f}"),
                         _("Aggiungi memoria RAM, se il computer lo permette.")))
    elif ctx.get("igpu_only") and installed < RAM_IGPU_MIN_MB:
        out.append(_item("ram", "warn", _("Memoria scarsa per la grafica integrata"),
                         _("Memoria rilevata: circa {gb} GB. La grafica integrata prende in prestito parte della "
                           "RAM: in questo caso Stambha ne consiglia almeno 12. Con 8 GB ora si può provare, in "
                           "via sperimentale.").format(gb=gb),
                         _("Aggiungi memoria RAM, oppure usa una scheda video dedicata supportata (NVIDIA o Radeon).")))
    elif installed < RAM_GOOD_MB:
        out.append(_item("ram", "ok", _("Memoria sufficiente"),
                         _("Memoria rilevata: circa {gb} GB. Bastano, ma Stambha ne consiglia 16.").format(gb=gb)))
    else:
        out.append(_item("ram", "ok", _("Memoria sufficiente"),
                         _("Memoria rilevata: circa {gb} GB.").format(gb=gb)))


def _firmware(facts, ctx, out):
    fw = facts.get("firmware") or {}
    boot = (fw.get("boot_mode") or {}).get("value")
    if boot == "legacy":
        out.append(_item(
            "uefi", "warn", _("Avvio in modalità Legacy (CSM)"),
            _("Stambha si avvia solo su firmware UEFI a 64 bit e questo sistema è partito in modalità Legacy."),
            _("Nel BIOS disattiva «CSM» / «Legacy Boot» e avvia la chiavetta dalla voce che inizia con «UEFI:». "
              "Se il BIOS non ha alcuna opzione UEFI, il computer è troppo vecchio.")))
    elif boot == "uefi" and fw.get("efi_bits") == 32:
        out.append(_item("uefi", "block", _("Firmware UEFI a 32 bit"),
                         _("Stambha richiede un firmware UEFI a 64 bit; quello di questo computer è a 32 bit."),
                         _("Non c'è un'impostazione da cambiare.")))
    elif boot == "uefi":
        out.append(_item("uefi", "ok", _("Firmware UEFI a 64 bit"), _("È quello che Stambha richiede.")))
    if (fw.get("secure_boot") or {}).get("value") is True:
        out.append(_item(
            "secure-boot", "warn", _("Secure Boot attivo"),
            _("Con Secure Boot attivo il computer rifiuta di avviare la chiavetta di Stambha."),
            _("Nel BIOS, sezione «Security» o «Boot», imposta «Secure Boot» su Disabled (se usi BitLocker tieni a "
              "portata di mano la chiave di ripristino).")))


def _disk(facts, ctx, out):
    storage = facts.get("storage") or {}
    disks = storage.get("disks") or []
    ctrls = storage.get("controllers") or []
    if not disks and not ctrls:
        return
    if any(c.get("kind") == "raid" for c in ctrls):
        out.append(_item(
            "sata-raid", "warn", _("Controller dischi in modalità RAID"),
            _("Stambha usa i dischi NVMe e i dischi SATA solo in modalità AHCI."),
            _("Nel BIOS imposta «SATA Mode» su AHCI. Attenzione: se c'è Windows, cambiare questa impostazione "
              "senza preparazione gli impedisce di avviarsi.")))
    usable = [d for d in disks if d.get("internal") and d.get("transport") in ("nvme", "sata")]
    if not usable:
        out.append(_item(
            "disco", "warn", _("Nessun disco adatto a Stambha"),
            _("Stambha installa macOS su un disco interno NVMe o SATA (AHCI): qui non ne vedo."),
            _("Controlla che il disco sia collegato e che il controller non sia in modalità RAID.")))
        return
    known = [d for d in usable if isinstance(d.get("unallocated_bytes"), int)]
    if not known:
        out.append(_item(
            "spazio", "info", _("Spazio libero sul disco: non verificato"),
            _("Stambha installa macOS solo in spazio non allocato: ne servono almeno 60 GB."),
            _("Controlla da Windows (Gestione disco) che ci siano 60 GB non allocati.")))
        return
    best = max(known, key=lambda d: d["unallocated_bytes"])
    free_gb = best["unallocated_bytes"] / 1e9
    where = f"{best.get('model') or best.get('name')} ({best.get('name')})"
    if best["unallocated_bytes"] >= FREE_SPACE_BYTES:
        out.append(_item("spazio", "ok", _("Spazio non allocato sufficiente"),
                         _("{gb} GB non allocati su {disk}: Stambha installerà macOS lì, senza toccare le "
                           "partizioni esistenti.").format(gb=f"{free_gb:.0f}", disk=where)))
    else:
        out.append(_item(
            "spazio", "warn", _("Serve spazio vuoto sul disco"),
            _("Stambha installa macOS solo in spazio non allocato, cioè fuori da ogni partizione: ne servono "
              "almeno 60 GB e il tratto più grande che trovo è di {gb} GB (su {disk}).").format(
                  gb=f"{free_gb:.0f}", disk=where),
            _("Da Windows apri «Gestione disco», clic destro sulla partizione più grande, «Riduci volume» di "
              "almeno 60 GB e lascia lo spazio «non allocato», senza crearci una partizione. Prima fai una copia "
              "dei tuoi dati.")))


def _network(facts, ctx, out):
    if not facts.get("pci"):
        return
    net = facts.get("network") or {}
    eth = [e for e in net.get("ethernet") or [] if not e.get("virtual")]
    known_eth = [e for e in eth if (e.get("ids") or "")[:4].lower() in _ETHERNET_VENDORS]
    cards = [(wifi_class(w), w) for w in net.get("wifi") or []]
    good = [chip for (kind, chip), _w in cards if kind == "works"]
    maybe = [chip for (kind, chip), _w in cards if kind in ("experimental", "option", "depends")]
    bad = [chip for (kind, chip), _w in cards if kind == "no"]
    if known_eth:
        e = known_eth[0]
        out.append(_item("ethernet", "ok", _("Rete cablata adatta"),
                         _("{name}: Stambha la usa durante l'installazione.").format(
                             name=e.get("label") or e.get("device_name") or e.get("name", ""))))
    if good:
        out.append(_item("wifi", "ok", _("Wi-Fi supportato"),
                         _("{name}: secondo Stambha funziona dal menu Wi-Fi di macOS.").format(name=good[0])))
    elif maybe:
        kinds = {kind for (kind, _chip), _w in cards}
        option = next((_WIFI_OPTION[(w.get("ids") or "").lower()][1] for (kind, _c), w in cards
                       if kind == "option"), "")
        if "experimental" in kinds:
            detail = _("{name}: Stambha lo indica come sperimentale.").format(name=maybe[0])
        elif option:
            detail = _("{name}: Stambha lo usa solo con l'opzione di avvio {option} (per il Bluetooth serve "
                       "anche --intel-bluetooth-rom).").format(name=maybe[0], option=option)
        else:
            detail = _("{name}: funziona se il modulo radio è un AX201 o un AX211; i più vecchi (9560, 9462) "
                       "non sono supportati.").format(name=maybe[0])
        out.append(_item("wifi", "info", _("Wi-Fi: potrebbe funzionare"), detail,
                         _("Per l'installazione è più sicuro il cavo di rete.")))
    elif bad:
        out.append(_item("wifi", "info", _("Wi-Fi non supportato da Stambha"),
                         _("{name}: Stambha non ha un driver per questa scheda.").format(name=bad[0]),
                         _("Usa il cavo di rete.")))
    if not known_eth and not good:
        out.append(_item(
            "rete", "warn" if not maybe else "info", _("Rete per l'installazione da verificare"),
            _("L'installazione scarica macOS da Internet: serve una rete che Stambha sappia usare, e qui non "
              "ne vedo una sicura."),
            _("Collega un adattatore Ethernet USB comune, oppure un telefono in tethering USB.")))


def _brake(cid: str, weight: str, text: str) -> dict:
    return {"id": f"stambha-speed-{cid}", "weight": weight, "text": text}


def speed(facts: dict, ctx: dict) -> dict:
    """What the hardware suggests about speed.  An estimate, not a measurement."""
    brakes: list[dict] = []
    helps: list[str] = []
    cpu = facts.get("cpu") or {}
    flags = cpu.get("flags") or {}
    if flags.get("avx2") is False:
        brakes.append(_brake("avx2", "strong", _(
            "Il processore non ha le istruzioni AVX2, che Stambha usa per tradurre più in fretta.")))
    elif flags.get("avx2"):
        helps.append(_("processore con AVX2 e AVX-512") if flags.get("avx512f") else _("processore con AVX2"))
    try:
        cores = int(cpu.get("cores") or 0)
    except (TypeError, ValueError):
        cores = 0
    if 0 < cores <= CORES_MODEST:
        brakes.append(_brake("core", "strong" if cores <= CORES_FEW else "mild", _(
            "Il processore ha {n} core: pochi per tradurre un intero sistema mentre gira.").format(n=cores)))
    elif cores:
        helps.append(_("{n} core").format(n=cores))

    mem = facts.get("memory") or {}
    installed = mem.get("installed_mb") or mem.get("usable_mb") or 0
    gb = f"{installed / 1024:.0f}"
    if installed and ctx.get("igpu_only") and installed < RAM_IGPU_MIN_MB:
        brakes.append(_brake("ram", "strong", _(
            "Memoria: circa {gb} GB, e la grafica integrata ne prende in prestito una parte.").format(gb=gb)))
    elif installed and installed < RAM_GOOD_MB:
        brakes.append(_brake("ram", "mild", _("Memoria: circa {gb} GB. Stambha ne consiglia 16.").format(gb=gb)))
    elif installed:
        helps.append(_("circa {gb} GB di memoria").format(gb=gb))

    if ctx.get("igpu_only"):
        brakes.append(_brake("grafica", "mild", _(
            "Grafica integrata: è meno potente di una scheda dedicata e usa la memoria del computer.")))
    elif ctx.get("gpu") == "ok" and ctx.get("gpu_vendor") == "amd":
        helps.append(_("scheda video Radeon supportata"))
    elif ctx.get("gpu") == "ok":
        helps.append(_("scheda video NVIDIA supportata"))

    disks = [d for d in (facts.get("storage") or {}).get("disks") or []
             if d.get("internal") and d.get("transport") in ("nvme", "sata")]
    if any(d.get("transport") == "nvme" for d in disks):
        helps.append(_("disco NVMe"))
    elif disks and all(d.get("rotational") for d in disks):
        brakes.append(_brake("disco", "strong", _(
            "Disco meccanico (HDD): macOS si avvia e apre i programmi molto lentamente. Meglio un SSD.")))
    elif disks:
        helps.append(_("disco SSD"))

    if any(b["weight"] == "strong" for b in brakes):
        level, title = "slow", _("Velocità attesa: bassa")
    elif brakes:
        level, title = "fair", _("Velocità attesa: discreta, con qualche freno")
    else:
        level, title = "good", _("Velocità attesa: buona, per Stambha")
    brakes.sort(key=lambda b: b["weight"] != "strong")
    return {"level": level, "title": title, "brakes": brakes, "helps": helps,
            "note": _("È una stima dai componenti, non una misura: in ogni caso macOS con Stambha è più lento "
                      "che su un vero Mac.")}


def assess(facts: dict, profile: dict | None = None) -> dict:
    """Stambha's requirements against ``facts``.  Never raises."""
    facts = facts if isinstance(facts, dict) else {}
    result = {"version": REQUIREMENTS_VERSION, "verdict": "unknown", "todo": 0, "items": [], "speed": None}
    if not facts.get("cpu") and not facts.get("pci"):
        return result
    if profile is None:
        try:
            profile, _corrections = reconcile({}, facts)
        except Exception:  # noqa: BLE001
            profile = {}
    try:
        generation = int(profile.get("cpu_generation") or 0)
    except (TypeError, ValueError):
        generation = 0
    fw = facts.get("firmware") or {}
    ctx = {
        "generation": generation if (facts.get("cpu") or {}).get("vendor") == "intel" else 0,
        "laptop": (profile.get("platform") or (facts.get("platform") or {}).get("form_factor")) == "laptop",
        "vm": bool((fw.get("virtual_machine") or {}).get("value")),
        "gpu": "no", "gpu_vendor": None, "igpu_only": False,
    }
    out: list[dict] = []
    for step in (_cpu, _graphics, _memory, _firmware, _disk, _network):
        try:
            step(facts, ctx, out)
        except Exception as exc:  # noqa: BLE001 - one broken rule must not hide the others
            name = step.__name__.lstrip("_")
            out.append(_item(f"errore-{name}", "info", _("Un controllo non è stato eseguito"),
                             _("Errore interno nel controllo '{name}': {error}").format(
                                 name=name, error=f"{type(exc).__name__}: {exc}"),
                             _("Puoi proseguire; allega il rapporto hardware se chiedi assistenza.")))
    out.sort(key=lambda c: LEVELS.index(c["level"]) if c["level"] in LEVELS else len(LEVELS))
    if any(c["level"] == "block" for c in out):
        verdict = "no"
    elif ctx["gpu"] == "experimental":
        verdict = "experimental"
    else:
        verdict = "ok"
    # the experimental-graphics notice is part of the verdict, not a thing to fix
    todo = sum(1 for c in out if c["level"] == "warn" and c["id"] != "stambha-gpu")
    result.update(verdict=verdict, todo=todo, items=out)
    if verdict != "no":
        try:
            result["speed"] = speed(facts, ctx)
        except Exception:  # noqa: BLE001 - the estimate is optional
            result["speed"] = None
    return result


def speed_lines(result: dict) -> list[str]:
    """The speed estimate as plain lines, for the report and the terminal."""
    sp = (result or {}).get("speed")
    if not isinstance(sp, dict):
        return []
    lines = [sp.get("title", "")]
    lines += [f"  - {b.get('text', '')}" for b in sp.get("brakes") or []]
    if sp.get("helps"):
        lines.append("  " + _("A favore: {list}.").format(list=", ".join(sp["helps"])))
    if sp.get("note"):
        lines.append("  " + sp["note"])
    return lines


def headline(result: dict) -> str:
    """One line for reports: the verdict in words."""
    verdict = (result or {}).get("verdict")
    todo = (result or {}).get("todo") or 0
    if verdict == "ok":
        text = _("requisiti soddisfatti")
    elif verdict == "experimental":
        text = _("possibile solo con grafica sperimentale")
    elif verdict == "no":
        text = _("requisiti non soddisfatti")
    else:
        return _("non verificabile")
    if todo and verdict != "no":
        text += " " + _("({n} da sistemare prima)").format(n=todo)
    return text


__all__ = ["REQUIREMENTS_VERSION", "SPEEDS", "STICK_MIN_BYTES", "VERDICTS", "assess", "gpu_class", "headline",
           "speed", "speed_lines", "wifi_class"]
