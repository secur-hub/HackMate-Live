"""Il piano dell'installazione automatica: le scelte consigliate per questo computer, con le ragioni (it/en).

Usato dall'installatore grafico (installatore_web.py, GET /api/piano). Non decide niente di nuovo: mette insieme quello
che la guida testuale già sa e propone come predefinito.
- quale strada: macOS 27 con Anathema se è pronto sulla chiavetta e la grafica Intel ha i suoi driver (intel_plan),
  altrimenti HackMate e OpenCore fino a Tahoe 26 se il rapporto di hwprobe lo consiglia (doc["macos"]);
- driver: quelli di intel_plan (rete, Wi-Fi, audio inclusi come nella guida); Metal solo dove è già stato provato su un
  computer vero (METAL_SICURO), OpenGL mai da solo: le altre scelte restano nel modo per esperti;
- processori: cpu_advice()["default"], lo stesso della guida (cpu_default);
- disco: mai scelto da solo se ce n'è più d'uno adatto o se contiene altri sistemi o dati: in quel caso lo si chiede;
- che cosa chiedere comunque alla persona: il disco (nome scritto a mano), utente e password, le licenze dei driver
  gratuiti se vanno scaricati da Apple.

piano(dati) è una funzione pura (i test la provano con profili finti); raccogli() legge i dati dal computer con le stesse
funzioni della guida.
"""

from __future__ import annotations

from hmli18n import L

# Metal provato su un computer vero (STATO-DEI-LAVORI.md § 3.5c, «PC vero di un amico»: i5-6600, HD 530, Metal 3, tutto
# a posto). Le altre schede con METAL_TESTED «desktop» sono state provate solo nel simulatore: Metal si sceglie nel modo per
# esperti. Quando un PC vero conferma un'altra scheda, basta aggiungerla qui.
METAL_SICURO = frozenset({"1912"})
WIFI_NETWORKS = ("wifi", "anawifi")         # come hmlanathema.WIFI_NETWORKS
NETWORK_CARD = {"1": "Intel", "re": "Realtek", "alc": "Killer/Atheros"}

_CPU_WHY = {
    "one": ("c'è un solo thread", "there is only one thread"),
    "virtual": ("computer virtuale", "virtual machine"),
    "sockets": ("più processori fisici: mai provato con tutti", "several physical processors: never tried with all"),
    "hybrid": ("processore ibrido (core P ed E): con tutti a volte l'avvio si blocca",
               "hybrid processor (P and E cores): with all of them the start sometimes hangs"),
    "tsc": ("il contatore del tempo non è invariante: con più processori macOS può fermarsi",
            "the time counter is not invariant: with more processors macOS may stop"),
    "old": ("su un processore così non è mai stato provato", "never tried on a processor like this"),
    "intel": ("Intel recente con contatore del tempo invariante: macOS 27 parte con tutti i core",
              "recent Intel with an invariant time counter: macOS 27 starts with all cores"),
    "amd": ("AMD Ryzen con contatore del tempo invariante: macOS 27 parte con tutti i core",
            "AMD Ryzen with an invariant time counter: macOS 27 starts with all cores"),
}


def _t(pair: tuple[str, str]) -> str:
    return L(*pair)


def intel_usable(plan: dict) -> bool:
    """I driver Intel di questo computer si possono mettere (come _ask_write della guida: c'è un piano, nessun conflitto,
    la memoria del BIOS basta) e la grafica Intel c'è davvero."""
    return bool(plan) and not plan.get("clash") and not plan.get("needs_mb") and not plan.get("without_intel")


def metal_auto(plan: dict, gpu: str) -> bool:
    """Metal nel modo automatico: solo se il processore lo permette (AVX2) e la scheda è in METAL_SICURO."""
    if not intel_usable(plan) or plan.get("metal", "no") in ("no", "never"):
        return False
    dev = (gpu or "").lower().removeprefix("0x")
    if dev:
        return dev in METAL_SICURO
    # senza l'ID: la HD 530 da fisso è l'unica variante «skl» non portatile con 59120000 e il nome «HD 530»
    return plan.get("name") == "HD 530" and not plan.get("laptop") and plan.get("platform") == "59120000"


def _rete(plan: dict) -> dict:
    net = plan.get("network") or ""
    wifi_id = plan.get("wifi") or ""
    out = {"tipo": net, "wifi": net in WIFI_NETWORKS and bool(wifi_id), "wifi_driver": plan.get("wifi_driver", ""),
           "perche": ""}
    if net == "anawifi":
        cable = L(" e la rete Intel via cavo", " and the Intel wired network") if plan.get("network_id") else ""
        out["perche"] = L(f"Wi-Fi Intel {wifi_id} con il driver Wi-Fi di Anathema{cable} (provato solo nel simulatore).",
                          f"Intel Wi-Fi {wifi_id} with Anathema's Wi-Fi driver{cable} (tested only in the simulator).")
    elif net == "wifi" and wifi_id:
        out["perche"] = L(f"Wi-Fi Intel {wifi_id} con itlwm (mai provato con una scheda vera), più gli adattatori USB-Ethernet.",
                          f"Intel Wi-Fi {wifi_id} with itlwm (never tested with a real card), plus USB-Ethernet adapters.")
    elif net == "wifi":
        out["perche"] = L("Nessuna scheda di rete guidabile: si aggiungono gli adattatori USB-Ethernet (Realtek, ASIX).",
                          "No drivable network card: USB-Ethernet adapters (Realtek, ASIX) are added.")
    elif net:
        card = NETWORK_CARD.get(net, "Intel")
        ids = f" ({plan['network_id']})" if plan.get("network_id") else ""
        out["perche"] = L(f"Scheda Ethernet {card}{ids}: collega il cavo di rete.",
                          f"{card} Ethernet card{ids}: plug in the network cable.")
    else:
        out["perche"] = L("Nessuna rete che macOS 27 sappia guidare.", "No network that macOS 27 can drive.")
    return out


def _has_system(d: dict) -> bool:
    return bool(d.get("windows") or d.get("macos") or d.get("boots") or d.get("unknown"))


def _best_free(places: dict | None) -> dict | None:
    if not places or not places.get("gpt"):
        return None
    free = [f for f in places.get("free") or [] if f.get("ok")]
    return max(free, key=lambda f: f.get("size") or 0) if free else None


def scegli_disco(dischi: list[dict]) -> dict:
    """Il disco proposto. 'deciso' è vero solo con un solo disco adatto, vuoto (niente sistemi né dati)."""
    ok = [d for d in dischi or [] if d.get("ok")]
    out = {"dev": "", "modo": "", "inizio": None, "fine": None, "partizione": None, "deciso": False, "perche": ""}
    if not ok:
        out["perche"] = L("Nessun disco adatto: collega un SSD o un disco di almeno 37 GB.",
                          "No suitable disk: connect an SSD or a disk of at least 37 GB.")
        return out

    def rank(d: dict) -> tuple:
        # prima i dischi interni, poi quelli vuoti, poi quelli con spazio libero accanto agli altri, poi i più grandi
        return (bool(d.get("usb")), not d.get("empty"), _best_free(d.get("places")) is None, -(d.get("size") or 0))

    d = sorted(ok, key=rank)[0]
    out["dev"] = d.get("dev", "")
    free = _best_free(d.get("places"))
    if d.get("empty"):
        out["modo"] = "intero"
    elif free:
        out.update(modo="libero", inizio=free.get("start"), fine=free.get("end"))
    else:
        out["modo"] = "intero"
    if len(ok) > 1:
        out["perche"] = L(f"Ci sono {len(ok)} dischi adatti: scegli tu su quale installare.",
                          f"There are {len(ok)} suitable disks: you choose where to install.")
    elif _has_system(d):
        out["perche"] = L("Su questo disco c'è già un altro sistema: scegli tu dove mettere macOS 27 "
                          + ("(di base nello spazio libero, senza cancellare niente)." if free else "(qui solo cancellando tutto)."),
                          "This disk already has another system: you choose where to put macOS 27 "
                          + ("(by default in the free space, erasing nothing)." if free else "(here only by erasing everything)."))
    elif not d.get("empty"):
        out["perche"] = L("Su questo disco ci sono dei dati: guarda bene che cosa si cancella.",
                          "This disk holds data: check carefully what gets erased.")
    else:
        out["deciso"] = True
        out["perche"] = L("È l'unico disco adatto ed è vuoto.", "It is the only suitable disk and it is empty.")
    return out


def piano(dati: dict) -> dict:
    """Le scelte consigliate. dati: {'plan': intel_plan(), 'gpu': ID della grafica Intel, 'cpu': cpu_advice(),
    'doc': rapporto di hwprobe, 'pronto': macOS 27 pronto da copiare, 'uefi', 'dischi': come GET /api/dischi,
    'pronti': {scelta: driver già sulla chiavetta}, 'assistenza': assist_available()}."""
    plan = dict(dati.get("plan") or {})
    doc = dati.get("doc") or {}
    advice = doc.get("macos") or {}
    tahoe = (advice.get("recommended") or {}).get("name") or ""
    tahoe_ok = advice.get("status") in ("ok", "compromise") and bool(tahoe) and doc.get("worst_level") != "block"
    pronto, uefi = bool(dati.get("pronto")), dati.get("uefi", True)
    intel_ok = intel_usable(plan)
    avvisi: list[str] = []
    esperti: list[str] = []
    out: dict = {"adatto": True, "esito": "ok", "strada": "", "strada_perche": "", "driver": {}, "rete": {}, "audio": {},
                 "processori": {}, "disco": {}, "assistenza": bool(dati.get("assistenza")), "chiedi": [], "avvisi": avvisi,
                 "esperti": esperti, "installa": {}, "macos_tahoe": tahoe}

    # -- la strada ---------------------------------------------------------------------------------
    if pronto and uefi and intel_ok:
        out["strada"] = "anathema"
        out["strada_perche"] = L(f"macOS 27 è già pronto su questa chiavetta e la grafica Intel {plan.get('name', '')} ha i "
                                 "suoi driver.",
                                 f"macOS 27 is already ready on this stick and the Intel {plan.get('name', '')} graphics "
                                 "has its drivers.")
        if tahoe_ok:
            esperti.append(L(f"Fino a Tahoe 26 con HackMate e OpenCore ({tahoe}), più collaudato.",
                             f"Up to Tahoe 26 with HackMate and OpenCore ({tahoe}), better proven."))
    elif tahoe_ok:
        out["strada"] = "hackmate"
        if plan.get("needs_mb"):
            why = L("i driver Intel di macOS 27 vogliono più memoria grafica nel BIOS",
                    "macOS 27's Intel drivers need more graphics memory in the BIOS")
        elif not intel_ok:
            why = L("per questa scheda grafica macOS 27 non ha driver (niente accelerazione)",
                    "macOS 27 has no drivers for this graphics card (no acceleration)")
        elif not uefi:
            why = L("il computer non è partito in UEFI", "the computer did not start in UEFI mode")
        else:
            why = L("macOS 27 non è pronto su questa chiavetta (si prepara in alcune ore dal modo per esperti)",
                    "macOS 27 is not ready on this stick (it is prepared in a few hours from the expert mode)")
        out["strada_perche"] = L(f"Consiglio {tahoe} con HackMate e OpenCore: {why}.",
                                 f"I recommend {tahoe} with HackMate and OpenCore: {why}.")
        if pronto and uefi and not plan.get("clash") and not intel_ok:
            esperti.append(L("macOS 27 senza driver grafici (lento, senza accelerazione).",
                             "macOS 27 without graphics drivers (slow, no acceleration)."))
    else:
        out.update(adatto=False, esito="non_adatto")
        blocks = [c.get("title", "") for c in doc.get("checks") or [] if c.get("level") == "block"]
        detail = ("; ".join(b for b in blocks if b)) or (
            L("nessuna versione di macOS adatta a questo hardware", "no macOS version suits this hardware"))
        out["strada_perche"] = L(f"Questo computer non è adatto all'installazione automatica: {detail}.",
                                 f"This computer is not suitable for the automatic installation: {detail}.")
        esperti.append(L("Nel modo per esperti puoi guardare i dettagli e provare lo stesso.",
                         "In the expert mode you can look at the details and try anyway."))
        return out

    if out["strada"] == "hackmate":
        out["chiedi"] = ["chiavetta"]
        if doc.get("worst_level") == "warn":
            out["esito"] = "avvisi"
            avvisi += [c.get("title", "") for c in doc.get("checks") or [] if c.get("level") == "warn" and c.get("title")]
        return out

    # -- macOS 27: driver, rete, audio, processori, disco --------------------------------------------
    metal = metal_auto(plan, dati.get("gpu", ""))
    scelta = "metal" if metal else "schermo"
    if metal:
        dperche = L("Metal è già stato provato su un computer vero con questa grafica.",
                    "Metal has already been tested on a real computer with this graphics.")
    elif plan.get("metal") in ("desktop", "shaders"):
        dperche = L("Metal su questa grafica è stato provato solo nel simulatore: si aggiunge solo nel modo per esperti.",
                    "Metal on this graphics was tested only in the simulator: it is added only in the expert mode.")
        esperti.append(L("Metal (provato solo nel simulatore).", "Metal (tested only in the simulator)."))
    elif plan.get("metal") == "never":
        dperche = L("Metal su questa grafica non è mai stato provato.", "Metal on this graphics was never tested.")
        esperti.append(L("Metal (mai provato su questa grafica).", "Metal (never tested on this graphics)."))
    else:
        dperche = L("Metal non c'è: vuole un processore con AVX2.", "Metal is not available: it needs a processor with AVX2.")
    if plan.get("opengl"):
        esperti.append(L("OpenGL accelerato (sperimentale, solo simulatore, scarica 1,7 GB da Apple).",
                         "Accelerated OpenGL (experimental, simulator only, downloads 1.7 GB from Apple)."))
    ready = (dati.get("pronti") or {}).get(scelta)
    out["driver"] = {"intel": True, "metal": metal, "opengl": False, "scelta": scelta, "pronti": bool(ready),
                     "perche": dperche}
    if not plan.get("simulated"):
        avvisi.append(L("I driver di questa grafica non sono mai stati provati, nemmeno nel simulatore: lo schermo potrebbe "
                        "restare nero.",
                        "The drivers for this graphics were never tested, not even in the simulator: the screen may stay "
                        "black."))
    if plan.get("hdmi_native"):
        avvisi.append(L("Collega il monitor a una DisplayPort: le prese HDMI di questa scheda madre restano spente con macOS 27.",
                        "Connect the monitor to a DisplayPort: this motherboard's HDMI ports stay off with macOS 27."))
    if plan.get("memory"):
        avvisi.append(L(f"Il BIOS riserva alla grafica solo {plan.get('stolen_mb')} MB: un monitor esterno arriva al massimo "
                        "a 2560x1440.",
                        f"The BIOS reserves only {plan.get('stolen_mb')} MB for the graphics: an external monitor goes up to "
                        "2560x1440 at most."))
    out["rete"] = _rete(plan)
    codec = plan.get("audio_codec") or ""
    out["audio"] = {"driver": plan.get("audio", ""), "perche": L(f"Audio {codec} con il driver di Anathema.",
                                                                 f"{codec} sound with Anathema's driver.")
                    if plan.get("audio") else L("Nessun audio che macOS 27 sappia guidare.",
                                                "No sound that macOS 27 can drive.")}
    cpu = dati.get("cpu") or {}
    value = str(cpu.get("default") or "1")
    value = value if value == "tutti" or value.isdigit() else "1"
    why = _t(_CPU_WHY.get(cpu.get("why"), _CPU_WHY["old"]))
    if cpu.get("why") in ("intel", "amd") and not cpu.get("tried"):
        why += L(" (mai provato su questo modello)", " (never tried on this model)")
    out["processori"] = {"valore": value, "perche": (L("Tutti i processori: ", "All processors: ") if value == "tutti"
                                                      else L("Un processore: ", "One processor: ")) + why + "."}
    out["disco"] = scegli_disco(dati.get("dischi") or [])
    if not out["disco"]["dev"]:
        out.update(adatto=False, esito="non_adatto", strada_perche=out["disco"]["perche"])
    out["chiedi"] = ["disco", "password"] + ([] if ready else ["licenze"]) + (["wifi"] if out["rete"]["wifi"] else [])
    if avvisi and out["esito"] == "ok":
        out["esito"] = "avvisi"
    d = out["disco"]
    body = {"disco": d["dev"], "modo": d["modo"] or "intero", "driver": {"intel": True, "metal": metal, "opengl": False},
            "processori": value, "assistenza": out["assistenza"]}
    if d["modo"] == "libero":
        body.update(inizio=d["inizio"], fine=d["fine"])
    out["installa"] = body
    return out


def raccogli(hana, hs, dischi: list[dict] | None = None) -> dict:
    """I dati di piano() letti dal computer, con le funzioni della guida (hana = hmlanathema, hs = hmlsys)."""
    plan = dict(hana.intel_plan() or {})
    # l'avvio UEFI come lo controlla la guida (requirements, senza la prova di Internet)
    uefi = next((bool(r.get("ok")) for r in hana.requirements(True) if r.get("id") == "uefi"), True)
    gpu = ""
    try:
        from hwprobe import igpu
        gpu = (igpu.find_gpu("/") or {}).get("device", "")
    except Exception:  # noqa: BLE001 - senza ID decide il nome della scheda (metal_auto)
        gpu = ""
    pronti = {}
    if intel_usable(plan):
        net, audio = plan.get("network") or "0", plan.get("audio", "")
        pronti = {"metal": bool(hana.intel_ready(plan, net, True, audio)) if plan.get("metal", "no") != "no" else False,
                  "schermo": bool(hana.intel_ready(plan, net, False, audio))}
        on = hana.intel_state() if hana.built() else {}
        if on and not hana.loader_for_other_pc(plan, on):      # già nel caricatore, per questo computer
            pronti["schermo"] = True
            pronti["metal"] = pronti["metal"] or on.get("metal") == "1"
    return {"plan": plan, "gpu": gpu, "cpu": hana.cpu_advice(), "doc": hs.cached_hardware() or {},
            "pronto": bool(hana.built()), "uefi": uefi,
            "dischi": dischi if dischi is not None else [], "pronti": pronti, "assistenza": bool(hana.assist_available())}
