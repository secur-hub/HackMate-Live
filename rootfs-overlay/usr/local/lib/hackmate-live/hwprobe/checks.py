"""Pre-flight checks for the guided wizard (Italian or English, plain language).

Levels:
  ok     nothing to do
  info   worth knowing, no action required
  warn   needs an action or brings a real limitation
  block  macOS cannot run on this hardware as it is

Hardware verdicts that HackMate already expresses (hardware_warnings) are
taken from HackMate itself when its sources are importable and only
translated here, so the wizard never contradicts the tool it drives.  The
same six rules are mirrored locally for the case where HackMate cannot be
imported.
"""

from __future__ import annotations

from . import upstream
from .i18n import N_, _, localize, ordinal
from .reconcile import reconcile

LEVELS = ("block", "warn", "info", "ok")

# Thresholds (MiB).  "4 GB" machines report ~3.7-3.9 GiB usable.
RAM_MIN_MACOS_MB = 3500
RAM_MIN_LIVE_MB = 2800

# id -> (needle in HackMate's English warning, level, title, detail, fix)
# The three texts are translated when a check is built, not here.
_UPSTREAM = {
    "amd-laptop": (
        "AMD laptop CPUs", "block",
        N_("Portatile con processore AMD"),
        N_("I processori AMD dei portatili (Ryzen serie U/H/HS) non sono coperti dalle patch AMD usate da HackMate: "
           "la chiavetta creata non si avvierebbe."),
        N_("Non c'è una modifica da fare: usa un altro computer (Intel dalla 2ª alla 10ª generazione o un fisso AMD Ryzen)."),
    ),
    "cpu-lowend-laptop": (
        "Mobile Atom/Celeron/Pentium", "block",
        N_("Processore Atom/Celeron/Pentium su portatile"),
        N_("macOS non supporta i processori Atom, Celeron e Pentium dei portatili: la chiavetta creata non si avvierebbe."),
        N_("Non c'è una modifica da fare: serve un portatile con processore Intel Core."),
    ),
    "igpu-xe-laptop": (
        "Tiger Lake and newer Intel Xe", "warn",
        N_("Grafica integrata Intel senza driver per macOS"),
        N_("Dall'11ª generazione (Tiger Lake e successive) la grafica Intel Xe non ha driver macOS. Su un portatile lo "
           "schermo interno dipende da quella scheda: macOS partirebbe senza accelerazione grafica, lento e a scatti."),
        N_("Sconsigliato proseguire su questo portatile: non esiste una correzione software."),
    ),
    "igpu-needs-amd": (
        "a supported AMD discrete GPU is required", "warn",
        N_("Serve una scheda video AMD"),
        N_("Dall'11ª generazione (Rocket Lake e successive) la grafica integrata Intel non ha driver macOS e qui non "
           "c'è una scheda AMD dedicata."),
        N_("Monta una scheda video AMD supportata (per esempio Radeon RX 570/580, RX 5500/5600/5700, RX 6600/6800/6900) "
           "e collega il monitor a quella."),
    ),
    "igpu-unused": (
        "will be left unconfigured", "info",
        N_("La grafica integrata Intel non verrà usata"),
        N_("La grafica integrata di questo processore non ha driver macOS: lavorerà solo la scheda AMD dedicata."),
        N_("Collega tutti i monitor alla scheda AMD e, se possibile, disattiva la grafica integrata nel BIOS."),
    ),
    "gpu-unsupported": (
        "no macOS-supported GPU", "warn",
        N_("Nessuna scheda video supportata da macOS"),
        N_("Nessuna delle schede video rilevate ha un driver macOS (le NVIDIA recenti, per esempio, non ne hanno). "
           "L'installazione è possibile ma senza accelerazione grafica: immagine lenta, niente trasparenze, "
           "molte applicazioni inutilizzabili."),
        N_("Per un uso normale serve una scheda AMD supportata o un processore Intel (2ª-10ª generazione) con grafica "
           "integrata. In alternativa, finita l'installazione, attiva Condivisione schermo e usa il Mac da remoto."),
    ),
    "wifi-atheros": (
        "Atheros WiFi", "info",
        N_("Wi-Fi Atheros: solo macOS vecchi"),
        N_("Le schede Wi-Fi Atheros funzionano solo fino a macOS High Sierra (10.13)."),
        N_("Per installare usa il cavo di rete. Per il Wi-Fi su macOS recenti serve un'altra scheda o un adattatore USB."),
    ),
    "wifi-intel": (
        "AirportItlwm", "info",
        N_("Wi-Fi Intel: funziona, con qualche limite"),
        N_("Il Wi-Fi Intel funziona con driver della comunità. Fino a macOS Sonoma compare nella barra dei menu come su "
           "un Mac; da Sequoia in poi si gestisce con la piccola applicazione HeliPort."),
        N_("Nessuna azione necessaria. Durante l'installazione è comunque più comodo il cavo di rete."),
    ),
}


def _check(cid: str, level: str, title: str, detail: str, fix: str = "") -> dict:
    return {"id": cid, "level": level, "title": title, "detail": detail, "fix": fix}


def worst_level(checks: list[dict]) -> str:
    """Most severe level present ('ok' for an empty list)."""
    for level in LEVELS:
        if any(c.get("level") == level for c in checks):
            return level
    return "ok"


def run_checks(facts: dict, profile: dict | None = None) -> list[dict]:
    """Pre-flight checks, most severe first.  Never raises."""
    facts = facts if isinstance(facts, dict) else {}
    if profile is None:
        # No HackMate profile: derive the handful of fields the rules need
        # from the raw facts alone.
        try:
            profile, _corrections = reconcile({}, facts)
        except Exception:  # noqa: BLE001
            profile = {}
    out: list[dict] = []
    for step in (_virtual, _cpu, _hackmate_verdicts, _graphics_extra, _polaris_extra, _storage_mode, _disks,
                 _firmware, _memory, _network, _audio, _platform, _probe_errors):
        try:
            step(facts, profile, out)
        except Exception as exc:  # noqa: BLE001 - a broken check must not hide the others
            name = step.__name__.lstrip("_")
            out.append(_check(f"errore-{name}", "info", _("Un controllo non è stato eseguito"),
                              _("Errore interno nel controllo '{name}': {error}").format(
                                  name=name, error=f"{type(exc).__name__}: {exc}"),
                              _("Puoi proseguire; allega il rapporto hardware se chiedi assistenza.")))
    seen, unique = set(), []
    for c in out:
        if c["id"] not in seen:
            seen.add(c["id"])
            unique.append(c)
    unique.sort(key=lambda c: LEVELS.index(c["level"]) if c["level"] in LEVELS else len(LEVELS))
    return unique


# --------------------------------------------------------------------------
def _virtual(facts, profile, out):
    vm = (facts.get("firmware") or {}).get("virtual_machine") or {}
    if vm.get("value"):
        out.append(_check(
            "macchina-virtuale", "info", _("Stai usando una macchina virtuale"),
            _("L'hardware rilevato è quello simulato dalla macchina virtuale, non quello del computer vero."),
            _("Per preparare la chiavetta per un PC reale avvia HackMate-Live direttamente su quel PC.")))


def _cpu(facts, profile, out):
    cpu = facts.get("cpu") or {}
    vendor = cpu.get("vendor", "")
    flags = cpu.get("flags") or {}
    name = cpu.get("name") or profile.get("cpu_name") or _("processore")
    klass = cpu.get("class", "")
    arch = localize(cpu.get("microarch", ""))
    if not vendor:
        return
    if vendor == "other":
        out.append(_check(
            "cpu-non-x86", "block", _("Processore non compatibile"),
            _("{name}: macOS per PC richiede un processore Intel o AMD a 64 bit.").format(name=name),
            _("Non c'è una modifica da fare: serve un altro computer.")))
        return
    if vendor == "intel":
        gen = profile.get("cpu_generation") or 0
        code = localize(profile.get("cpu_codename") or arch)
        if klass == "atom":
            out.append(_check(
                "cpu-atom", "warn", _("Processore di classe Atom"),
                _("{name} ({arch}): i processori Intel della famiglia Atom (compresi molti Celeron e Pentium serie "
                  "N e J) non sono supportati da macOS; di norma il sistema non si avvia.").format(name=name, arch=arch),
                _("Sconsigliato proseguire: serve un computer con processore Intel Core.")))
        elif klass == "legacy" or (klass == "client" and gen == 1):
            out.append(_check(
                "cpu-vecchio", "warn", _("Processore molto vecchio"),
                _("{name} ({arch}): può far girare solo versioni vecchie di macOS e richiede regolazioni manuali "
                  "che la procedura guidata non copre.").format(name=name, arch=arch),
                _("Sconsigliato per chi è alle prime armi: meglio un computer con processore Intel dal 2011 in "
                  "poi.")))
        elif klass == "hedt":
            out.append(_check(
                "cpu-hedt", "info", _("Processore per workstation/server"),
                _("{name} ({arch}): piattaforma Xeon/Core X. Funziona con macOS ma spesso richiede regolazioni "
                  "manuali del BIOS e della configurazione.").format(name=name, arch=arch),
                _("Prosegui pure; se macOS non parte, chiedi aiuto allegando il rapporto hardware.")))
        elif klass == "client" and gen:
            out.append(_check("cpu", "ok", _("Processore riconosciuto"),
                              _("{name}: Intel di {ordinal} generazione ({code}).").format(
                                  name=name, ordinal=ordinal(gen), code=code), ""))
    elif vendor == "amd":
        zen = cpu.get("amd_zen", "")
        if zen == "pre-zen":
            out.append(_check(
                "cpu-amd-vecchio", "warn", _("Processore AMD precedente a Ryzen"),
                _("{name} ({arch}): HackMate non ha una configurazione pronta per i processori AMD prima di "
                  "Ryzen.").format(name=name, arch=arch),
                _("Sconsigliato proseguire con la procedura guidata.")))
        elif zen:
            out.append(_check("cpu", "ok", _("Processore riconosciuto"), f"{name}: AMD {arch}.", ""))
    if flags and vendor in ("intel", "amd"):
        if flags.get("sse4_2") is False:
            out.append(_check(
                "cpu-sse42", "warn", _("Processore senza istruzioni SSE4.2"),
                _("Le versioni di macOS da Mojave (10.14) in poi richiedono SSE4.2."),
                _("Si possono installare solo versioni vecchie di macOS.")))
        elif flags.get("avx2") is False:
            out.append(_check(
                "cpu-avx2", "info", _("Processore senza istruzioni AVX2"),
                _("Da macOS 13 Ventura in poi Apple richiede AVX2: su questo processore le versioni recenti hanno "
                  "bisogno di componenti aggiuntivi e possono essere meno stabili."),
                _("Scegli macOS 12 Monterey o precedente per un risultato più affidabile.")))


def _mirror_hackmate(profile: dict) -> list[str]:
    """Ids of HackMate's hardware_warnings() rules, evaluated locally."""
    ids = []
    vendor = profile.get("cpu_vendor", "")
    platform = profile.get("platform", "")
    gen = profile.get("cpu_generation") or 0
    name = (profile.get("cpu_name") or "").lower()
    gpu, dgpu = profile.get("gpu_vendor", ""), profile.get("dgpu_vendor", "")
    if vendor == "amd" and platform == "laptop":
        ids.append("amd-laptop")
    if platform == "laptop" and any(k in name for k in ("atom", "celeron", "pentium")):
        ids.append("cpu-lowend-laptop")
    if vendor == "intel" and gen >= 11 and gpu == "intel":
        if platform == "laptop":
            ids.append("igpu-xe-laptop")
        elif dgpu != "amd":
            ids.append("igpu-needs-amd")
        else:
            ids.append("igpu-unused")
    if not ((gpu == "intel" and gen < 11) or "amd" in (gpu, dgpu)):
        ids.append("gpu-unsupported")
    if profile.get("wifi_chipset") == "atheros":
        ids.append("wifi-atheros")
    if profile.get("wifi_chipset") == "intel":
        ids.append("wifi-intel")
    return ids


def _hackmate_verdicts(facts, profile, out):
    warnings = upstream.warnings_for(profile) if profile else None
    if warnings is None:
        ids = _mirror_hackmate(profile)
        if not (facts.get("gpus") or profile.get("gpu_vendor")) and "gpu-unsupported" in ids:
            # No GPU information at all: say nothing rather than guess.
            ids.remove("gpu-unsupported")
        if {"igpu-xe-laptop", "igpu-needs-amd"} & set(ids) and "gpu-unsupported" in ids:
            ids.remove("gpu-unsupported")
        for cid in ids:
            _needle, level, title, detail, fix = _UPSTREAM[cid]
            out.append(_check(cid, level, _(title), _(detail), _(fix)))
        return
    # HackMate reports the missing iGPU driver twice (the specific rule and
    # the generic "no supported GPU" one): keep the specific explanation.
    specific = ("Tiger Lake and newer Intel Xe", "a supported AMD discrete GPU is required")
    if any(any(k in w for k in specific) for w in warnings):
        warnings = [w for w in warnings if _UPSTREAM["gpu-unsupported"][0] not in w]
    n = 0
    for text in warnings:
        for cid, (needle, level, title, detail, fix) in _UPSTREAM.items():
            if needle in text:
                out.append(_check(cid, level, _(title), _(detail), _(fix)))
                break
        else:
            # A rule added upstream after this file was written: pass it on
            # untranslated rather than drop it.
            n += 1
            level = "block" if "will not boot" in text else "warn"
            out.append(_check(f"hackmate-{n}", level, _("Avviso di HackMate"),
                              _("HackMate segnala (in inglese): {text}").format(text=text),
                              _("Leggi l'avviso prima di proseguire.")))


def _graphics_extra(facts, profile, out):
    gpus = [g for g in facts.get("gpus") or [] if g.get("role") != "virtual"]
    if not gpus:
        return
    igpu = next((g for g in gpus if g.get("role") == "igpu"), None)
    nvidia = next((g for g in gpus if g.get("vendor") == "nvidia"), None)
    platform = profile.get("platform") or (facts.get("platform") or {}).get("form_factor", "")
    if igpu and igpu.get("vendor") == "amd" and not any(g.get("role") == "dgpu" and g.get("vendor") == "amd"
                                                         for g in gpus):
        out.append(_check(
            "gpu-amd-integrata", "warn", _("Grafica integrata AMD (APU)"),
            _("{name}: Apple non ha mai fornito un driver per la grafica "
              "integrata dei processori AMD. L'accelerazione è possibile solo con un driver della comunità "
              "(NootedRed) che HackMate potrebbe non configurare.").format(
                  name=igpu.get("name", _("La grafica integrata AMD"))),
            _("Per un risultato affidabile serve una scheda video AMD dedicata supportata.")))
    if igpu and igpu.get("vendor") == "intel" and nvidia and platform == "laptop":
        out.append(_check(
            "gpu-nvidia-spenta", "info", _("La scheda NVIDIA resterà spenta"),
            _("{name}: macOS userà solo la grafica Intel integrata. Le uscite "
              "video collegate alla scheda NVIDIA (spesso HDMI o DisplayPort) potrebbero non funzionare.").format(
                  name=nvidia.get("name", _("La scheda NVIDIA"))),
            _("Nessuna azione necessaria.")))


# AMD cards that no macOS driver takes, checked on the IOPCIMatch lists of Tahoe 26.7.3 (25G342):
# AMD9500Controller, AMDRadeonX4000 and X4000HWServices take 67C0-67CF, 67D0, 67DF, 67E0-67EF and 67FF.
_AMD_6FDF = {"6fdf"}                                     # RX 580 2048SP, RX 590 GME (Polaris 20 XL)
_AMD_LEXA = {"699f", "6987", "6981", "6985", "6995"}     # RX 540/550/550X/640, WX 2100/3100/3200 (Polaris 12/23)


def _amd_device_id(gpu: dict) -> str:
    return str(gpu.get("ids", "")).lower().partition(":")[2]


def _polaris_extra(facts, profile, out):
    gpus = [g for g in facts.get("gpus") or [] if g.get("role") == "dgpu" and g.get("vendor") == "amd"]
    for gpu in gpus:
        did = _amd_device_id(gpu)
        name = gpu.get("device_name") or gpu.get("name") or "AMD"
        where = gpu.get("oc_path") or _("la scheda video")
        if did in _AMD_6FDF:
            out.append(_check(
                "gpu-amd-6fdf", "warn", _("Radeon RX 580 2048SP: macOS non ha il driver"),
                _("{name} (id {ids}): è una versione ridotta della RX 580 (o una RX 590 GME). I driver AMD di "
                  "macOS, fino a Tahoe (26), prendono le RX 570/580/590 con id 67DF ma non questa: macOS "
                  "partirebbe senza accelerazione grafica, lento e a scatti.").format(name=name, ids=gpu.get("ids")),
                _("La strada sicura è una RX 570, 580 o 590 normale (id 67DF). Per provare comunque, dopo "
                  "HackMate aggiungi nel config.plist, in DeviceProperties > Add > {where}, la voce device-id "
                  "(Data) DF670000: è solo un esperimento, perché il driver rilegge il numero del chip dalla "
                  "scheda e la comunità riferisce successi soprattutto dopo aver cambiato la VBIOS.").format(
                      where=where)))
        elif did in _AMD_LEXA:
            out.append(_check(
                "gpu-amd-lexa", "warn", _("Radeon RX 550/540 «Lexa»: serve un cambio di identità"),
                _("{name} (id {ids}): macOS ha il driver solo per la versione «Baffin» di questa scheda (id 67FF). "
                  "HackMate non fa il cambio di identità: senza, macOS parte senza accelerazione grafica.").format(
                      name=name, ids=gpu.get("ids")),
                _("Dopo HackMate aggiungi nel config.plist, in DeviceProperties > Add > {where}, la voce "
                  "device-id (Data) FF670000 (cambio provato dalla comunità sulla RX 550).").format(where=where)))
    igpu = next((g for g in facts.get("gpus") or [] if g.get("role") == "igpu" and g.get("vendor") == "intel"), None)
    usable = [g for g in gpus if _amd_device_id(g) not in _AMD_6FDF | _AMD_LEXA]
    gen = int(profile.get("cpu_generation") or 0)
    if igpu and usable and profile.get("platform") == "desktop" and 6 <= gen <= 10:
        out.append(_check(
            "igpu-senza-schermo", "info", _("La grafica integrata resterà senza schermo"),
            _("{igpu}: con la scheda {card} per i monitor, HackMate configura la grafica integrata «senza "
              "schermo»: in macOS aiuta solo con i video, e le uscite video della scheda madre restano "
              "spente.").format(igpu=igpu.get("device_name") or igpu.get("name") or "Intel",
                                card=usable[0].get("device_name") or usable[0].get("name") or "AMD"),
            _("Collega i monitor alla scheda AMD. Nel BIOS metti come grafica principale la scheda PCIe (PEG); "
              "la grafica integrata può restare attiva (voce «iGPU Multi-Monitor») o essere spenta.")))


def _storage_mode(facts, profile, out):
    ctrls = (facts.get("storage") or {}).get("controllers") or []
    vmd = [c for c in ctrls if c.get("kind") == "vmd"]
    raid = [c for c in ctrls if c.get("kind") == "raid"]
    caveat = " " + _("Attenzione: se sul computer c'è Windows, cambiare questa impostazione senza preparazione gli "
                     "impedisce di avviarsi (prima va avviato una volta in modalità provvisoria, oppure rimetti "
                     "l'impostazione com'era per tornare a Windows).")
    if vmd:
        out.append(_check(
            "vmd", "warn", _("Intel VMD attivo: macOS non vede i dischi"),
            _("Il controller Intel VMD ({ids}) è attivo: i dischi NVMe sono nascosti dietro questo "
              "controller e macOS non ha un driver per raggiungerli.").format(ids=vmd[0].get("ids", "")),
            _("Nel BIOS disattiva «VMD Controller» (a volte «Intel RST/VMD» o «Intel Rapid Storage Technology») e "
              "scegli la modalità AHCI/NVMe.") + caveat))
    if raid:
        intel = any(c.get("intel_rst") for c in raid)
        if intel:
            detail = _("Il controller dei dischi ({ids}) lavora in modalità RAID (Intel RST, con o senza Optane): "
                       "macOS non vede i dischi collegati in questa modalità.")
        else:
            detail = _("Il controller dei dischi ({ids}) lavora in modalità RAID: "
                       "macOS non vede i dischi collegati in questa modalità.")
        out.append(_check(
            "sata-raid", "warn",
            _("Controller dischi in modalità RAID") + (" / Intel RST" if intel else ""),
            detail.format(ids=raid[0].get("ids", "")),
            _("Nel BIOS imposta «SATA Mode» / «SATA Operation» su AHCI.") + caveat))


def _disks(facts, profile, out):
    storage = facts.get("storage") or {}
    disks = storage.get("disks") or []
    ctrls = storage.get("controllers") or []
    internal = [d for d in disks if d.get("internal")]
    hidden = any(c.get("kind") in ("vmd", "raid") for c in ctrls)
    for d in disks:
        problem = d.get("problem")
        if problem:
            out.append(_check(
                f"disco-{d.get('name', '')}", problem.get("level", "info"), _("Disco NVMe con problemi noti"),
                f"{d.get('model', d.get('name', ''))}: {localize(problem.get('note', ''))}.",
                _("Se possibile installa macOS su un altro disco (un SSD SATA o un NVMe diverso). "
                  "Se macOS si blocca durante l'installazione, la causa più probabile è questo disco.")))
    if not disks and not ctrls:
        return  # nothing enumerable (fixture without storage, restricted container)
    if not internal:
        if hidden:
            detail = _("Nessun disco interno visibile: sono quasi certamente nascosti dalla modalità RAID/VMD "
                       "segnalata sopra.")
            fix = _("Correggi prima l'impostazione del controller dischi nel BIOS.")
        else:
            detail = _("Non è stato trovato alcun disco interno. La chiavetta di installazione si può creare lo "
                       "stesso, ma macOS andrà installato su un disco che in questo momento non si vede.")
            fix = _("Controlla che il disco sia collegato e riconosciuto dal BIOS, oppure usa un disco esterno.")
        out.append(_check("nessun-disco", "warn", _("Nessun disco interno rilevato"), detail, fix))
        return
    if all(d.get("transport") == "emmc" for d in internal):
        out.append(_check(
            "solo-emmc", "warn", _("Solo memoria eMMC"),
            _("L'unica memoria interna è di tipo eMMC (saldata, tipica dei portatili economici): macOS non ha un "
              "driver per usarla come disco di sistema."),
            _("macOS andrebbe installato su un disco esterno USB o su un SSD aggiunto, se il computer ha lo "
              "spazio.")))
    elif all(d.get("size_bytes", 0) < 60 * 10**9 for d in internal):
        out.append(_check(
            "disco-piccolo", "info", _("Disco interno piccolo"),
            _("Il disco interno più grande ha meno di 60 GB: le versioni recenti di macOS occupano circa 40-50 GB "
              "già appena installate."),
            _("Valuta un disco più capiente.")))


def _firmware(facts, profile, out):
    fw = facts.get("firmware") or {}
    vm = (fw.get("virtual_machine") or {}).get("value")
    boot = (fw.get("boot_mode") or {}).get("value")
    if boot == "legacy":
        out.append(_check(
            "avvio-legacy", "info" if vm else "warn", _("Avvio in modalità Legacy (CSM)"),
            _("Questo sistema è stato avviato in modalità Legacy/BIOS e non UEFI. La chiavetta creata da HackMate "
              "si avvia solo in modalità UEFI."),
            _("Nel BIOS disattiva «CSM» / «Legacy Boot» (o scegli «UEFI only»), poi riavvia la chiavetta scegliendo "
              "la voce che inizia con «UEFI:». Se il BIOS non ha alcuna opzione UEFI, il computer è troppo vecchio "
              "per questa procedura.")))
    elif boot == "uefi":
        if fw.get("efi_bits") == 32:
            out.append(_check(
                "uefi-32bit", "warn", _("Firmware UEFI a 32 bit"),
                _("Il firmware di questo computer è UEFI a 32 bit (tipico di tablet e mini-PC con Atom): "
                  "OpenCore per macOS recenti richiede UEFI a 64 bit."),
                _("Non c'è un'impostazione da cambiare.")))
        else:
            out.append(_check("avvio-uefi", "ok", _("Avvio UEFI"), _("Il computer è avviato in modalità UEFI."), ""))
    sb = (fw.get("secure_boot") or {}).get("value")
    if sb is True:
        out.append(_check(
            "secure-boot", "warn", _("Secure Boot attivo"),
            _("Con Secure Boot attivo il computer rifiuta di avviare la chiavetta di macOS creata da HackMate."),
            _("Nel BIOS, sezione «Security» o «Boot», imposta «Secure Boot» su Disabled. Si può riattivare in ogni "
              "momento; Windows continua a funzionare (se usi BitLocker tieni a portata di mano la chiave di "
              "ripristino).")))
    elif sb is False and boot == "uefi":
        out.append(_check("secure-boot", "ok", _("Secure Boot disattivato"), _("Secure Boot non è attivo."), ""))
    cfg = fw.get("cfg_lock") or {}
    if cfg.get("value") is True:
        out.append(_check(
            "cfg-lock", "info", _("CFG Lock attivo"),
            _("Il BIOS blocca il registro MSR 0xE2 (CFG Lock). Non impedisce l'installazione: OpenCore lo aggira "
              "con un'opzione apposita, che HackMate imposta."),
            _("Facoltativo: se il BIOS ha la voce «CFG Lock» (di solito in Advanced > CPU / Power Management), "
              "mettila su Disabled per una gestione dell'energia migliore.")))
    elif cfg.get("value") is False:
        out.append(_check("cfg-lock", "ok", _("CFG Lock disattivato"),
                          _("Il registro MSR 0xE2 non è bloccato dal BIOS."), ""))
    vtd = fw.get("vt_d") or {}
    if vtd.get("value") is True:
        amd = "IVRS" in (vtd.get("source") or "")
        out.append(_check(
            "vt-d", "info",
            _("Virtualizzazione dell'I/O attiva ({name})").format(name="AMD-Vi" if amd else "VT-d"),
            _("Di norma non dà problemi: OpenCore la nasconde a macOS con l'opzione DisableIoMapper."),
            _("Nessuna azione necessaria. Solo se macOS si blocca all'avvio, prova a disattivare "
              "{setting} nel BIOS.").format(setting=_("«IOMMU» / «AMD-Vi»") if amd else _("«VT-d»"))))


def _memory(facts, profile, out):
    mem = facts.get("memory") or {}
    usable = mem.get("usable_mb")
    installed = mem.get("installed_mb") or usable
    if not installed:
        return
    if installed < RAM_MIN_MACOS_MB:
        out.append(_check(
            "ram", "warn", _("Poca memoria RAM"),
            _("Memoria rilevata: circa {gb} GB. macOS richiede almeno 4 GB (8 GB per le versioni "
              "recenti): con meno l'installazione è lentissima o si interrompe.").format(gb=f"{installed / 1024:.1f}"),
            _("Aggiungi memoria RAM se il computer lo permette, oppure scegli una versione vecchia di macOS.")))
    elif installed < 7000:
        out.append(_check(
            "ram", "info", _("Memoria RAM appena sufficiente"),
            _("Memoria rilevata: circa {gb} GB. macOS funziona, ma le versioni recenti sono "
              "pensate per almeno 8 GB.").format(gb=f"{installed / 1024:.1f}"),
            _("Nessuna azione necessaria.")))
    else:
        out.append(_check("ram", "ok", _("Memoria RAM sufficiente"),
                          _("Memoria rilevata: circa {gb} GB.").format(gb=f"{installed / 1024:.0f}"), ""))
    if usable and usable < RAM_MIN_LIVE_MB:
        out.append(_check(
            "ram-live", "warn", _("Poca memoria per questa sessione"),
            _("HackMate-Live lavora interamente in memoria e ne ha a disposizione solo {mb} MB: lo scaricamento "
              "e la preparazione di macOS possono interrompersi.").format(mb=usable),
            _("Chiudi i programmi non necessari e non scollegare la chiavetta; se l'operazione fallisce, ripeti su "
              "un computer con almeno 4 GB di RAM.")))


def _network(facts, profile, out):
    if not facts.get("pci"):
        return
    net = facts.get("network") or {}
    usb = facts.get("usb") or {}
    eth = [e for e in net.get("ethernet") or [] if not e.get("virtual")]
    wifi = net.get("wifi") or []
    vm = ((facts.get("firmware") or {}).get("virtual_machine") or {}).get("value")
    supported_eth = [e for e in eth if e.get("chipset")]
    if eth and not supported_eth:
        out.append(_check(
            "ethernet", "info", _("Scheda di rete cablata non riconosciuta"),
            _("{name} ({ids}): non è tra i modelli per "
              "cui HackMate ha un driver macOS.").format(name=eth[0].get("label") or eth[0].get("name", ""),
                                                         ids=eth[0].get("ids", "")),
            _("Durante l'installazione di macOS serve Internet: tieni pronto un adattatore USB-Ethernet compatibile "
              "con il Mac o il tethering USB del telefono.")))
    elif supported_eth:
        out.append(_check("ethernet", "ok", _("Rete cablata supportata"),
                          f"{supported_eth[0].get('label', '')} ({supported_eth[0].get('ids', '')}).", ""))
    if wifi:
        w = wifi[0]
        chipset = w.get("chipset", "")
        label = f"{w.get('name') or w.get('vendor_label', '')} ({w.get('ids', '')})"
        if not chipset:
            if "vendor_label" in w:
                detail = _("{label}: per le schede {vendor} non esiste alcun driver "
                           "macOS.").format(label=label, vendor=w["vendor_label"])
            else:
                detail = _("{label}: per le schede di questo produttore non esiste alcun driver "
                           "macOS.").format(label=label)
            out.append(_check(
                "wifi", "info", _("Wi-Fi non supportato da macOS"), detail,
                _("Usa il cavo di rete. Per avere il Wi-Fi in macOS serve sostituire la scheda (Intel o Broadcom "
                  "compatibile) o un adattatore USB supportato.")))
        elif chipset == "realtek":
            out.append(_check(
                "wifi", "info", _("Wi-Fi Realtek non supportato da macOS"),
                _("{label}: le schede Wi-Fi Realtek interne non hanno driver macOS; HackMate la "
                  "disattiva.").format(label=label),
                _("Usa il cavo di rete, oppure sostituisci la scheda con una Intel o Broadcom compatibile.")))
        elif chipset == "broadcom":
            native = w.get("broadcom_native")
            if native:
                out.append(_check(
                    "wifi", "info", _("Wi-Fi Broadcom {model}").format(model=native),
                    _("{label}: fino a macOS Ventura funziona con i driver di sistema; da macOS Sonoma richiede una "
                      "modifica dopo l'installazione (OpenCore Legacy Patcher).").format(label=label),
                    _("Per l'installazione usa il cavo di rete.")))
            else:
                out.append(_check(
                    "wifi", "info", _("Wi-Fi Broadcom: modello non verificato"),
                    _("{label}: solo alcuni chip Broadcom (BCM4360, BCM4352, BCM43602 e pochi altri) hanno un "
                      "driver macOS, e questo non è tra quelli noti.").format(label=label),
                    _("Per l'installazione usa il cavo di rete; il Wi-Fi potrebbe non funzionare in macOS.")))
        # intel / atheros: covered by HackMate's own verdicts
    elif not vm and not any(e for e in usb.get("network") or []):
        if not eth:
            out.append(_check(
                "rete", "warn", _("Nessuna scheda di rete rilevata"),
                _("Non è stata trovata alcuna scheda di rete, né cablata né Wi-Fi."),
                _("Per scaricare macOS serve Internet: collega un adattatore USB-Ethernet o usa il tethering USB "
                  "del telefono.")))
        else:
            out.append(_check("wifi", "info", _("Nessuna scheda Wi-Fi interna"),
                              _("Non è stata rilevata alcuna scheda Wi-Fi: macOS userà la rete cablata."),
                              _("Nessuna azione necessaria.")))


def _audio(facts, profile, out):
    audio = facts.get("audio") or {}
    codec = audio.get("onboard")
    if not codec:
        if audio.get("note") and audio.get("controllers"):
            out.append(_check(
                "audio", "info", _("Chip audio non identificato"),
                _("Il chip audio non è leggibile da questo sistema ({note}).").format(note=localize(audio["note"])),
                _("Puoi proseguire: se in macOS l'audio non funziona, si corregge dopo l'installazione.")))
        return
    name = profile.get("audio_codec") or f"{codec.get('vendor', '')} {codec.get('model', '')}".strip()
    known = upstream.alc_supported(name)
    if known is False:
        out.append(_check(
            "audio", "info", _("Chip audio senza configurazione pronta"),
            _("{name}: HackMate non ha una configurazione audio pronta per questo chip.").format(name=name),
            _("Puoi proseguire: l'audio potrebbe non funzionare subito e si sistema dopo l'installazione "
              "(layout di AppleALC). In alternativa funzionano cuffie o casse USB.")))
    elif known is True:
        out.append(_check("audio", "ok", _("Chip audio supportato"), f"{name}.", ""))


def _platform(facts, profile, out):
    plat = facts.get("platform") or {}
    if plat.get("conflict"):
        out.append(_check(
            "tipo-computer", "info", _("Tipo di computer incerto"),
            _("Indizi in contrasto: {reason}. Viene tenuta la valutazione di HackMate "
              "({kind}).").format(reason=localize(plat.get("reason", "")),
                                  kind=_("portatile") if profile.get("platform") == "laptop" else _("fisso")),
            _("Se HackMate ti chiede se è un portatile o un fisso, rispondi tu: è l'unica cosa che sai meglio di "
              "lui.")))


def _probe_errors(facts, profile, out):
    errors = facts.get("errors") or []
    if errors:
        sections = ", ".join(sorted({str(e.get("section", "?")) for e in errors if isinstance(e, dict)}))
        out.append(_check(
            "rilevazione-parziale", "info", _("Rilevazione hardware incompleta"),
            _("Alcune letture a basso livello non sono riuscite ({sections}); per quelle parti vale ciò che ha "
              "rilevato HackMate.").format(sections=sections),
            _("Puoi proseguire; allega il rapporto hardware se chiedi assistenza.")))
