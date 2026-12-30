"""Il piano dell'installazione automatica: le scelte per questo computer, gli interruttori e i pezzi visti (it/en).

Usato dall'installatore grafico (installatore_web.py, GET /api/piano, /api/impostazioni, /api/pezzi). Non decide niente
di nuovo: mette insieme quello che la guida testuale già sa e lo accende di base.
- quale sistema: macOS 27 se è pronto sulla chiavetta e la grafica Intel ha i suoi driver (intel_plan), altrimenti
  macOS Tahoe 26 (HackMate e OpenCore) se il rapporto di hwprobe lo consiglia (doc["macos"]);
- acceso di base tutto quello che vale per questo PC: driver grafici Intel, Metal dove la guida lo considera adatto
  (METAL_TESTED «desktop» di hwprobe.igpu, lo stesso valore che la guida usa per proporlo), OpenGL solo dove la guida lo
  propone (plan["opengl"] e spazio nell'area: opengl_space vuoto), rete e Wi-Fi, audio, tutti i processori dove hwprobe
  non ha una prova contraria (cpu_advice), l'attesa della grafica accorciata (anathema/attesa_grafica.py), l'assistenza;
- disco: di base tutto il disco, ma mai scelto da solo se ce n'è più d'uno adatto o se contiene altri sistemi o dati;
- da chiedere sempre: il disco (nome scritto a mano), la password; le licenze Apple con un clic solo se i driver vanno
  scaricati.

piano(dati) è una funzione pura (i test la provano con profili finti); raccogli() legge i dati dal computer con le stesse
funzioni della guida; installa_da(piano, valori) fa il corpo di POST /api/installa dallo stato degli interruttori.
"""

from __future__ import annotations

from hmli18n import L

WIFI_NETWORKS = ("wifi", "anawifi")         # come hmlanathema.WIFI_NETWORKS
WIRED = ("1", "re", "alc")
NETWORK_CARD = {"1": "Intel", "re": "Realtek", "alc": "Killer/Atheros"}
MACOS27, TAHOE = "macOS 27 Golden Gate (Anatema)", "macOS Tahoe 26"     # i nomi da mostrare


def nome_hackmate(name: str) -> str:
    """Il nome della versione che HackMate installa davvero, come lo consiglia hwprobe (doc["macos"]["recommended"]):
    «macOS Sequoia (15)» → «macOS Sequoia 15», «macOS Ventura (13)» → «macOS Ventura 13». «macOS Tahoe 26» solo se è
    davvero quella; senza consiglio, TAHOE (il massimo che HackMate prepara)."""
    import re
    name = " ".join(str(name or "").split())
    if not name:
        return TAHOE
    name = re.sub(r"\s*\((\d+(?:\.\d+)?)\)$", r" \1", name)
    return name if name.startswith("macOS") else f"macOS {name}"

_CPU_WHY = {
    "one": ("c'è un solo thread", "there is only one thread"),
    "virtual": ("computer virtuale", "virtual machine"),
    "sockets": ("più processori fisici: mai provato con tutti", "several physical processors: never tried with all"),
    "hybrid": ("processore ibrido (core P ed E): con tutti a volte l'avvio si blocca",
               "hybrid processor (P and E cores): with all of them the start sometimes hangs"),
    "tsc": ("il contatore del tempo non è invariante: con più processori macOS può fermarsi",
            "the time counter is not invariant: with more processors macOS may stop"),
    "old": ("su un processore così non è mai stato provato con tutti", "never tried with all on a processor like this"),
    "intel": ("Intel recente con contatore del tempo invariante: macOS 27 Golden Gate (Anatema) parte con tutti i core",
              "recent Intel with an invariant time counter: macOS 27 Golden Gate (Anatema) starts with all cores"),
    "amd": ("AMD Ryzen con contatore del tempo invariante: macOS 27 Golden Gate (Anatema) parte con tutti i core",
            "AMD Ryzen with an invariant time counter: macOS 27 Golden Gate (Anatema) starts with all cores"),
}


def intel_usable(plan: dict) -> bool:
    """I driver Intel di questo computer si possono mettere (come _ask_write della guida: c'è un piano, nessun conflitto,
    la memoria del BIOS basta) e la grafica Intel c'è davvero."""
    return bool(plan) and not plan.get("clash") and not plan.get("needs_mb") and not plan.get("without_intel")


def metal_on(plan: dict) -> bool:
    """Metal acceso di base: dove METAL_TESTED dice «desktop» (la scrivania con Metal è stata vista: HD 530, HD 620 dei
    portatili, Iris Plus 655 e UHD 620 dei NUC8, UHD 630 dei fissi dalla 1.14) e il processore ha AVX2."""
    return intel_usable(plan) and plan.get("metal") == "desktop"


def metal_possible(plan: dict) -> bool:
    """La guida offre Metal (anche se non acceso di base): processore con AVX2."""
    return intel_usable(plan) and plan.get("metal", "no") != "no"


def opengl_on(plan: dict, room: str) -> bool:
    """OpenGL acceso solo dove la guida lo propone: la live lo sa fare e nell'area c'è posto (_ask_intel, opengl_space)."""
    return intel_usable(plan) and bool(plan.get("opengl")) and not room


def _rete_text(plan: dict) -> str:
    net, wifi_id = plan.get("network") or "", plan.get("wifi") or ""
    if net == "anawifi":
        cable = L(" e la rete Intel via cavo", " and the Intel wired network") if plan.get("network_id") else ""
        return L(f"Wi-Fi Intel {wifi_id}{cable}.", f"Intel Wi-Fi {wifi_id}{cable}.")
    if net == "wifi" and wifi_id:
        return L(f"Wi-Fi Intel {wifi_id}, più gli adattatori USB-Ethernet.", f"Intel Wi-Fi {wifi_id}, plus USB-Ethernet adapters.")
    if net == "wifi":
        return L("Adattatori USB-Ethernet (Realtek, ASIX): collegane uno prima di accendere.",
                 "USB-Ethernet adapters (Realtek, ASIX): plug one in before power-on.")
    if net:
        ids = f" ({plan['network_id']})" if plan.get("network_id") else ""
        return L(f"Scheda Ethernet {NETWORK_CARD.get(net, 'Intel')}{ids}: collega il cavo di rete.",
                 f"{NETWORK_CARD.get(net, 'Intel')} Ethernet card{ids}: plug in the network cable.")
    return L("Nessuna rete che macOS 27 Golden Gate (Anatema) sappia guidare.", "No network that macOS 27 Golden Gate (Anatema) can drive.")


def _has_system(d: dict) -> bool:
    return bool(d.get("windows") or d.get("macos") or d.get("boots") or d.get("unknown"))


def _best_free(places: dict | None) -> dict | None:
    if not places or not places.get("gpt"):
        return None
    free = [f for f in places.get("free") or [] if f.get("ok")]
    return max(free, key=lambda f: f.get("size") or 0) if free else None


def scegli_disco(dischi: list[dict]) -> dict:
    """Il disco proposto, di base tutto il disco. 'deciso' è vero solo con un solo disco adatto, vuoto (niente sistemi né
    dati); 'libero' dice lo spazio libero più grande, se c'è, per chi spegne «Usa tutto il disco»."""
    ok = [d for d in dischi or [] if d.get("ok")]
    out = {"dev": "", "modo": "", "inizio": None, "fine": None, "partizione": None, "deciso": False, "perche": "",
           "libero": None}
    if not ok:
        out["perche"] = L("Nessun disco adatto: collega un SSD o un disco di almeno 37 GB.",
                          "No suitable disk: connect an SSD or a disk of at least 37 GB.")
        return out

    def rank(d: dict) -> tuple:
        # prima i dischi interni, poi quelli vuoti, poi quelli senza altri sistemi, poi i più grandi
        return (bool(d.get("usb")), not d.get("empty"), _has_system(d), -(d.get("size") or 0))

    d = sorted(ok, key=rank)[0]
    free = _best_free(d.get("places"))
    out.update(dev=d.get("dev", ""), modo="intero")
    if free:
        out["libero"] = {"inizio": free.get("start"), "fine": free.get("end"), "misura": free.get("size")}
    if len(ok) > 1:
        out["perche"] = L(f"Ci sono {len(ok)} dischi adatti: scegli tu su quale installare.",
                          f"There are {len(ok)} suitable disks: you choose where to install.")
    elif _has_system(d):
        out["perche"] = L("Su questo disco c'è già un altro sistema: con «tutto il disco» si cancella. Scegli tu"
                          + (" (c'è anche dello spazio libero, che non cancella niente)." if free else "."),
                          "This disk already has another system: \"whole disk\" erases it. You choose"
                          + (" (there is free space too, which erases nothing)." if free else "."))
    elif not d.get("empty"):
        out["perche"] = L("Su questo disco ci sono dei dati: con «tutto il disco» si cancellano. Guarda bene.",
                          "This disk holds data: \"whole disk\" erases them. Check carefully.")
    else:
        out["deciso"] = True
        out["perche"] = L("È l'unico disco adatto ed è vuoto.", "It is the only suitable disk and it is empty.")
    return out


def _switch(sid: str, title: tuple[str, str], on: bool, can: bool, info: str) -> dict:
    return {"id": sid, "titolo": L(*title), "acceso": bool(on), "modificabile": bool(can), "info": info}


def impostazioni(plan: dict, cpu: dict, room: str, assist: bool, disco: dict, italiano: bool = True) -> list[dict]:
    """Gli interruttori della schermata «Impostazioni installazione» per macOS 27, accesi come vale per questo PC.
    italiano: macOS in italiano di base (macos_italian della guida: segue la lingua scelta nella guida)."""
    usable = intel_usable(plan)
    out = []
    if usable:
        out.append(_switch("driver_intel", ("Driver grafici Intel", "Intel graphics drivers"), True, True, L(
            f"Fanno funzionare la grafica Intel {plan.get('name', '')} con la risoluzione giusta e senza scatti. "
            + ("Su questo modello sono stati provati nel simulatore."
               if plan.get("simulated") else "Su questo modello non sono mai stati provati: lo schermo potrebbe restare nero.")
            + " Se qualcosa non va, si spengono e si reinstalla.",
            f"They make the Intel {plan.get('name', '')} graphics work at the right resolution and smoothly. "
            + ("On this model they were tested in the simulator."
               if plan.get("simulated") else "On this model they were never tested: the screen may stay black.")
            + " If something goes wrong, switch them off and install again.")))
        metal_info = {
            "desktop": L("Accelerazione grafica: finestre, video e programmi più veloci. Su questa grafica la scrivania con "
                         "Metal è stata vista (su un PC fisso con HD 530 e sul NUC8 funziona anche sul computer vero). "
                         "Se lo schermo resta nero o è sbagliato, spegnilo e reinstalla.",
                         "Graphics acceleration: faster windows, video and programs. On this graphics the desktop with "
                         "Metal has been seen (on a desktop PC with an HD 530 and on the NUC8 it also works on the real "
                         "computer). If the screen stays black or looks wrong, switch it off and install again."),
            "shaders": L("Accelerazione grafica. Su questa grafica il driver parte, ma la scrivania non è ancora stata vista: "
                         "lo schermo potrebbe restare nero.",
                         "Graphics acceleration. On this graphics the driver starts, but the desktop has not been seen yet: "
                         "the screen may stay black."),
            "never": L("Accelerazione grafica. Su questa grafica non è mai stata provata: lo schermo potrebbe restare nero.",
                       "Graphics acceleration. It was never tested on this graphics: the screen may stay black."),
        }.get(plan.get("metal"), L("Accelerazione grafica: qui non c'è, vuole un processore con AVX2.",
                                   "Graphics acceleration: not available here, it needs a processor with AVX2."))
        out.append(_switch("metal", ("Metal (accelerazione grafica)", "Metal (graphics acceleration)"), metal_on(plan),
                           metal_possible(plan), metal_info))
        gl_info = L("I programmi che usano OpenGL disegnano con la grafica Intel invece che con il processore. Il driver è "
                    "quello di macOS Tahoe 26, adattato, e si scarica da Apple (circa 1,7 GB, con la sua licenza). "
                    "Provato solo nel simulatore, mai insieme a Metal su un computer vero.",
                    "Programs that use OpenGL draw with the Intel graphics instead of the processor. The driver is the "
                    "macOS Tahoe 26 one, adapted, downloaded from Apple (about 1.7 GB, under its license). Tested only in "
                    "the simulator, never together with Metal on a real computer.")
        if not plan.get("opengl"):
            gl_info = L("OpenGL accelerato: questa chiavetta non lo sa aggiungere.",
                        "Accelerated OpenGL: this stick cannot add it.")
        elif room:
            gl_info += " " + room
        out.append(_switch("opengl", ("OpenGL accelerato", "Accelerated OpenGL"), opengl_on(plan, room),
                           opengl_on(plan, room), gl_info))
        if plan.get("network"):
            wifi = plan.get("network") in WIFI_NETWORKS and plan.get("wifi")
            out.append(_switch("rete", ("Rete e Wi-Fi" if wifi else "Rete", "Network and Wi-Fi" if wifi else "Network"),
                               True, True, _rete_text(plan) + " " + L(
                                   "Il driver di rete e quello Wi-Fi sono stati provati nel simulatore.",
                                   "The network and Wi-Fi drivers were tested in the simulator.")))
        if plan.get("audio"):
            out.append(_switch("audio", ("Audio", "Sound"), True, True, L(
                f"Audio {plan.get('audio_codec') or ''}: altoparlanti, cuffie e l'uscita video. Provato nel simulatore.",
                f"{plan.get('audio_codec') or ''} sound: speakers, headphones and the video output. Tested in the "
                "simulator.")))
        if plan.get("laptop"):
            # come la guida: i driver da portatile vanno con i driver Intel; spenti, come la scelta «solo» (HML_PORTATILE=0)
            out.append(_switch("portatile", ("Driver del portatile", "Laptop drivers"), True, True, L(
                "Batteria, alimentatore, coperchio, tastiera e touchpad con i driver di Anathema. Provati solo nel "
                "simulatore: se macOS si comporta male, spegnili e reinstalla.",
                "Battery, charger, lid, keyboard and touchpad with Anathema's drivers. Tested only in the simulator: if "
                "macOS misbehaves, switch them off and install again.")))
    all_cpu = str(cpu.get("default") or "1") == "tutti"
    why = L(*_CPU_WHY.get(cpu.get("why"), _CPU_WHY["old"]))
    out.append(_switch("processori", ("Tutti i processori", "All processors"), all_cpu, True, L(
        f"macOS 27 Golden Gate (Anatema) usa tutti i core: molto più veloce. Qui: {why}. Se non parte, dalla live si torna a un processore "
        "(menu F9 della guida).",
        f"macOS 27 Golden Gate (Anatema) uses all cores: much faster. Here: {why}. If it does not start, the live goes back to one processor "
        "(guide's F9 menu).")))
    out.append(_switch("attesa", ("Attesa della grafica accorciata", "Shorter graphics wait"), True, True, L(
        "Senza, aprendo un programma lo schermo può fermarsi 10 secondi. La correzione accorcia solo quell'attesa "
        "(vista su un PC vero). Si toglie anche dopo, dal menu F9 della guida.",
        "Without it, opening a program may freeze the screen for 10 seconds. The fix only shortens that wait (seen on a "
        "real PC). It can also be removed later, from the guide's F9 menu.")))
    out.append(_switch("lingua_mac", ("macOS in italiano", "macOS in Italian"), italiano, True, L(
        "Lingua italiana, paese Italia, fuso orario di Roma e, se in questa live usi la tastiera italiana, anche quella. "
        "Spento: macOS in inglese, come esce dalla copia. Si cambia anche dopo, in Impostazioni di Sistema.",
        "Italian language, Italy as region, Rome time zone and, if this live uses the Italian keyboard, that keyboard "
        "too. Off: macOS in English, as it comes from the copy. It can also be changed later, in System Settings.")))
    if assist:
        out.append(_switch("assistenza", ("Assistenza a distanza", "Remote assistance"), True, True, L(
            "Se macOS 27 Golden Gate (Anatema) avrà problemi, potrai farti seguire a distanza anche da lì. Non parte da sola: resta spenta "
            "finché non la apri tu.",
            "If macOS 27 Golden Gate (Anatema) has trouble, you can get remote help from there too. It does not start by itself: it stays off "
            "until you open it.")))
    if disco.get("dev"):
        out.append(_switch("disco_intero", ("Usa tutto il disco", "Use the whole disk"), True, True, L(
            "macOS 27 Golden Gate (Anatema) prende tutto il disco scelto: quello che c'è sopra si cancella (lo confermi scrivendo il nome del "
            "disco). Spento, scegli lo spazio libero o una partizione, e gli altri sistemi restano.",
            "macOS 27 Golden Gate (Anatema) takes the whole chosen disk: what is on it is erased (you confirm by typing the disk's name). "
            "Switched off, you choose the free space or a partition, and the other systems stay.")))
    return out


def _piece(tipo: str, nome: str, cosa: str, stato: str, motivo: str = "", interruttore: str = "") -> dict:
    return {"tipo": tipo, "nome": nome, "cosa": cosa, "stato": stato, "motivo": motivo, "interruttore": interruttore}


def pezzi(out: dict, plan: dict, nomi: dict, dischi: list[dict]) -> list[dict]:
    """Ogni pezzo visto e che cosa si installa o accende per lui (stato «si», «no», «da_scegliere»), con l'interruttore."""
    route, on = out.get("strada"), {s["id"]: s["acceso"] for s in out.get("impostazioni") or []}
    res = []
    gname = nomi.get("grafica") or (f"Intel {plan['name']}" if plan.get("name") else "")
    if route == "hackmate":
        nome = out.get("sistema") or TAHOE
        tahoe = L(f"lo prepara HackMate per {nome}", f"HackMate prepares it for {nome}")
        for tipo, name in (("processore", nomi.get("processore")), ("grafica", gname), ("rete", nomi.get("rete")),
                           ("wifi", nomi.get("wifi")), ("audio", nomi.get("audio") or plan.get("audio_codec"))):
            if name:
                res.append(_piece(tipo, name, tahoe, "si"))
    elif route == "anathema":
        res.append(_piece("processore", nomi.get("processore") or L("Processore", "Processor"),
                          L("tutti i processori", "all processors") if on.get("processori") else
                          L("un processore", "one processor"), "si", "", "processori"))
        if intel_usable(plan):
            res.append(_piece("grafica", gname, L("driver grafici con Metal", "graphics drivers with Metal")
                              if on.get("metal") else L("driver grafici", "graphics drivers"),
                              "si" if on.get("driver_intel") else "no", "", "driver_intel"))
        elif gname or plan.get("intel_gpu"):
            why = plan.get("needs_mb") and L("il BIOS riserva troppa poca memoria alla grafica",
                                              "the BIOS reserves too little memory for the graphics") or \
                L("macOS 27 Golden Gate (Anatema) non ha un driver per questa scheda", "macOS 27 Golden Gate (Anatema) has no driver for this card")
            res.append(_piece("grafica", gname or L("Scheda grafica", "Graphics card"), L("niente", "nothing"), "no", why))
        net = plan.get("network") or ""
        wired = net in WIRED or (net == "anawifi" and plan.get("network_id"))
        if nomi.get("rete") or wired:
            res.append(_piece("rete", nomi.get("rete") or plan.get("network_id") or L("Rete", "Network"),
                              L("driver di rete", "network driver") if wired else L("niente", "nothing"),
                              "si" if wired and on.get("rete") else "no",
                              "" if wired else L("macOS 27 Golden Gate (Anatema) non ha un driver per questa scheda",
                                                 "macOS 27 Golden Gate (Anatema) has no driver for this card"), "rete" if wired else ""))
        wifi = net in WIFI_NETWORKS and plan.get("wifi")
        if nomi.get("wifi") or wifi:
            res.append(_piece("wifi", nomi.get("wifi") or f"Wi-Fi Intel {plan.get('wifi')}",
                              L("driver Wi-Fi", "Wi-Fi driver") if wifi else L("niente", "nothing"),
                              "si" if wifi and on.get("rete") else "no",
                              "" if wifi else L("macOS 27 Golden Gate (Anatema) non ha un driver per questa scheda Wi-Fi",
                                                "macOS 27 Golden Gate (Anatema) has no driver for this Wi-Fi card"), "rete" if wifi else ""))
        if intel_usable(plan) and plan.get("laptop"):
            res.append(_piece("portatile", L("Batteria, coperchio, tastiera e touchpad", "Battery, lid, keyboard and touchpad"),
                              L("driver del portatile", "laptop drivers"),
                              "si" if on.get("portatile") and on.get("driver_intel") else "no",
                              "" if on.get("portatile") and on.get("driver_intel") else
                              L("spento nelle impostazioni", "turned off in the settings"), "portatile"))
        aname = nomi.get("audio") or plan.get("audio_codec")
        if aname or plan.get("audio"):
            res.append(_piece("audio", aname or L("Audio", "Sound"),
                              L("driver audio", "sound driver") if plan.get("audio") else L("niente", "nothing"),
                              "si" if plan.get("audio") and on.get("audio") else "no",
                              "" if plan.get("audio") else L("macOS 27 Golden Gate (Anatema) non ha un driver per questo audio",
                                                             "macOS 27 Golden Gate (Anatema) has no driver for this sound"),
                              "audio" if plan.get("audio") else ""))
    disk = out.get("disco") or {}
    for d in dischi or []:
        name = " ".join(x for x in (d.get("model") or d.get("name") or "", d.get("dev", "")) if x)
        if route != "anathema":
            continue
        if not d.get("ok"):
            res.append(_piece("disco", name, L("niente", "nothing"), "no", d.get("why") or ""))
        elif disk.get("deciso") and d.get("dev") == disk.get("dev"):
            res.append(_piece("disco", name, L("macOS 27 Golden Gate (Anatema) su tutto il disco", "macOS 27 Golden Gate (Anatema) on the whole disk"), "si", "",
                              "disco_intero"))
        else:
            res.append(_piece("disco", name, L("si può installare qui", "it can be installed here"), "da_scegliere", "",
                              "disco_intero"))
    return res


def piano(dati: dict) -> dict:
    """Le scelte per questo computer. dati: {'plan': intel_plan(), 'cpu': cpu_advice(), 'doc': rapporto di hwprobe,
    'pronto': macOS 27 pronto da copiare, 'uefi', 'dischi': come GET /api/dischi, 'pronti': {scelta: driver già sulla
    chiavetta}, 'opengl_spazio': opengl_space(), 'assistenza': assist_available(), 'nomi': {processore, grafica, rete,
    wifi, audio} dal riepilogo di hwprobe}."""
    plan = dict(dati.get("plan") or {})
    doc = dati.get("doc") or {}
    nomi = dati.get("nomi") or {}
    advice = doc.get("macos") or {}
    tahoe = (advice.get("recommended") or {}).get("name") or ""
    hackmate = nome_hackmate(tahoe)            # la versione che HackMate installa su questo PC (non sempre Tahoe)
    tahoe_ok = advice.get("status") in ("ok", "compromise") and bool(tahoe) and doc.get("worst_level") != "block"
    pronto, uefi = bool(dati.get("pronto")), dati.get("uefi", True)
    intel_ok = intel_usable(plan)
    room = str(dati.get("opengl_spazio") or "")
    avvisi: list[str] = []
    out: dict = {"adatto": True, "esito": "ok", "strada": "", "sistema": "", "strada_perche": "", "driver": {},
                 "rete": {}, "audio": {}, "processori": {}, "disco": {}, "assistenza": bool(dati.get("assistenza")),
                 "chiedi": [], "avvisi": avvisi, "esperti": [], "installa": {}, "macos_tahoe": hackmate,
                 "impostazioni": [], "pezzi": []}

    # -- il sistema --------------------------------------------------------------------------------
    if pronto and uefi and intel_ok:
        out.update(strada="anathema", sistema=MACOS27)
        out["strada_perche"] = L(f"macOS 27 Golden Gate (Anatema) è pronto su questa chiavetta e la grafica Intel {plan.get('name', '')} ha i "
                                 "suoi driver.",
                                 f"macOS 27 Golden Gate (Anatema) is ready on this stick and the Intel {plan.get('name', '')} graphics has its "
                                 "drivers.")
        if tahoe_ok:
            out["esperti"].append(hackmate)
    elif tahoe_ok:
        out.update(strada="hackmate", sistema=hackmate)
        if plan.get("needs_mb"):
            why = L("per macOS 27 Golden Gate (Anatema) il BIOS dovrebbe riservare più memoria alla grafica",
                    "for macOS 27 Golden Gate (Anatema) the BIOS should reserve more memory for the graphics")
        elif not intel_ok:
            why = L("macOS 27 Golden Gate (Anatema) non ha driver per questa scheda grafica", "macOS 27 Golden Gate (Anatema) has no drivers for this graphics card")
        elif not uefi:
            why = L("il computer non è partito in UEFI", "the computer did not start in UEFI mode")
        else:
            why = L("macOS 27 Golden Gate (Anatema) non è pronto su questa chiavetta", "macOS 27 Golden Gate (Anatema) is not ready on this stick")
        out["strada_perche"] = L(f"Consiglio {hackmate}: {why}.", f"I recommend {hackmate}: {why}.")
        if pronto and uefi and not plan.get("clash") and not intel_ok:
            out["esperti"].append(MACOS27)
    else:
        out.update(adatto=False, esito="non_adatto")
        blocks = [c.get("title", "") for c in doc.get("checks") or [] if c.get("level") == "block"]
        detail = ("; ".join(b for b in blocks if b)) or (
            L("nessuna versione di macOS adatta a questo hardware", "no macOS version suits this hardware"))
        out["strada_perche"] = L(f"Questo computer non è adatto all'installazione automatica: {detail}.",
                                 f"This computer is not suitable for the automatic installation: {detail}.")
        out["pezzi"] = pezzi(out, plan, nomi, [])
        return out

    if out["strada"] == "hackmate":
        out["chiedi"] = ["chiavetta"]
        if doc.get("worst_level") == "warn":
            out["esito"] = "avvisi"
            avvisi += [c.get("title", "") for c in doc.get("checks") or [] if c.get("level") == "warn" and c.get("title")]
        out["pezzi"] = pezzi(out, plan, nomi, [])
        return out

    # -- macOS 27 ----------------------------------------------------------------------------------
    cpu = dati.get("cpu") or {}
    out["disco"] = scegli_disco(dati.get("dischi") or [])
    out["impostazioni"] = impostazioni(plan, cpu, room, out["assistenza"], out["disco"], dati.get("italiano", True))
    if not plan.get("simulated"):
        avvisi.append(L("I driver di questa grafica non sono mai stati provati: lo schermo potrebbe restare nero.",
                        "The drivers for this graphics were never tested: the screen may stay black."))
    if plan.get("hdmi_native"):
        avvisi.append(L("Collega il monitor a una DisplayPort: le prese HDMI di questa scheda madre restano spente con macOS 27 Golden Gate (Anatema).",
                        "Connect the monitor to a DisplayPort: this motherboard's HDMI ports stay off with macOS 27 Golden Gate (Anatema)."))
    if plan.get("memory"):
        avvisi.append(L(f"Il BIOS riserva alla grafica solo {plan.get('stolen_mb')} MB: un monitor esterno arriva al massimo "
                        "a 2560x1440.",
                        f"The BIOS reserves only {plan.get('stolen_mb')} MB for the graphics: an external monitor goes up to "
                        "2560x1440 at most."))
    if not out["disco"]["dev"]:
        out.update(adatto=False, esito="non_adatto", strada_perche=out["disco"]["perche"])
    if avvisi and out["esito"] == "ok":
        out["esito"] = "avvisi"
    net = plan.get("network") or ""
    wifi_card = net in WIFI_NETWORKS and bool(plan.get("wifi"))
    # la rete Wi-Fi della live, se macOS avrà il Wi-Fi: la stessa si può dare a macOS senza riscriverla (POST /api/installa
    # «wifi»: {"stessa_della_live": true}); il nome e la password li prende il servizio, non passano dalla pagina
    out["rete"] = {"tipo": net, "wifi": wifi_card, "wifi_driver": plan.get("wifi_driver", ""), "perche": _rete_text(plan),
                   "wifi_live": str(dati.get("wifi_live") or "") if wifi_card else ""}
    codec = plan.get("audio_codec") or ""
    out["audio"] = {"driver": plan.get("audio", ""), "perche": L(f"Audio {codec}.", f"{codec} sound.")
                    if plan.get("audio") else L("Nessun audio che macOS 27 Golden Gate (Anatema) sappia guidare.", "No sound that macOS 27 Golden Gate (Anatema) can drive.")}
    why = L(*_CPU_WHY.get(cpu.get("why"), _CPU_WHY["old"]))
    out["processori"] = {"perche": why[:1].upper() + why[1:] + "."}
    out["pronti"] = dati.get("pronti") or {}
    out.update(installa_da(out, {}))
    out["pezzi"] = pezzi(out, plan, nomi, dati.get("dischi") or [])
    return out


def installa_da(out: dict, valori: dict) -> dict:
    """Dallo stato degli interruttori (quelli di base di out['impostazioni'], cambiati da valori {id: bool} solo dove sono
    modificabili): driver, rete, audio, processori, chiedi e il corpo di POST /api/installa."""
    state = {s["id"]: (bool(valori[s["id"]]) if s["modificabile"] and s["id"] in valori else s["acceso"])
             for s in out.get("impostazioni") or []}
    intel = state.get("driver_intel", False)
    metal, opengl = intel and state.get("metal", False), intel and state.get("opengl", False)
    rete, audio = intel and state.get("rete", False), intel and state.get("audio", False)
    procs = "tutti" if state.get("processori") else "1"
    ready = bool((out.get("pronti") or {}).get("metal" if metal else "schermo")) and not opengl
    disk = out.get("disco") or {}
    whole = state.get("disco_intero", True)
    body = {"disco": disk.get("dev", ""), "modo": "intero" if whole else "", "processori": procs,
            "driver": {"intel": intel, "metal": metal, "opengl": opengl}, "rete": rete, "audio": audio,
            "attesa": state.get("attesa", True), "assistenza": state.get("assistenza", False)}
    if "portatile" in state:
        body["portatile"] = intel and state["portatile"]
    if "lingua_mac" in state:
        body["lingua_mac"] = state["lingua_mac"]
    wifi_card = (out.get("rete") or {}).get("wifi")
    chiedi = ["disco", "password"] + (["licenze"] if intel and not ready else []) + \
        (["wifi"] if rete and wifi_card else []) + ([] if whole else ["posto"])
    return {"installa": body, "chiedi": chiedi, "valori": state,
            "licenze_voci": licenze_voci(metal, opengl) if "licenze" in chiedi else [],
            "driver": {"intel": intel, "metal": metal, "opengl": opengl, "pronti": ready,
                       "scelta": ("metal" if metal else "schermo") if intel else ""},
            "processori": dict(out.get("processori") or {}, valore=procs)}


def licenze_voci(metal: bool, opengl: bool) -> list[dict]:
    """I file gratuiti che si scaricano da Apple per preparare i driver (anathema/intel/chiavetta-intel.sh e, per Metal e
    OpenGL, i pezzi di macOS Tahoe 26), per «Maggiori informazioni» delle licenze. La misura solo dove la sappiamo."""
    out = [{"nome": L("Intestazioni del kernel dall'SDK di macOS", "Kernel headers from the macOS SDK"), "dimensione": 0},
           {"nome": L("Kit di sviluppo del kernel (KDK) di macOS 27", "macOS 27 Kernel Debug Kit (KDK)"), "dimensione": 0},
           {"nome": L("Kit di sviluppo del kernel (KDK) di macOS Tahoe 26", "macOS Tahoe 26 Kernel Debug Kit (KDK)"),
            "dimensione": 0}]
    if metal:
        out.append({"nome": L("Pezzi del driver Metal da macOS Tahoe 26", "Metal driver parts from macOS Tahoe 26"),
                    "dimensione": 0})
    if opengl:
        out.append({"nome": L("Programma di installazione di macOS Tahoe 26 (a pezzi, per il driver OpenGL)",
                              "macOS Tahoe 26 installer (in pieces, for the OpenGL driver)"), "dimensione": 1_700_000_000})
    return out


def raccogli(hana, hs, dischi: list[dict] | None = None, nomi: dict | None = None) -> dict:
    """I dati di piano() letti dal computer, con le funzioni della guida (hana = hmlanathema, hs = hmlsys)."""
    plan = dict(hana.intel_plan() or {})
    # l'avvio UEFI come lo controlla la guida (requirements, senza la prova di Internet)
    uefi = next((bool(r.get("ok")) for r in hana.requirements(True) if r.get("id") == "uefi"), True)
    pronti, room = {}, ""
    if intel_usable(plan):
        net, audio = plan.get("network") or "0", plan.get("audio", "")
        pronti = {"metal": bool(hana.intel_ready(plan, net, True, audio)) if plan.get("metal", "no") != "no" else False,
                  "schermo": bool(hana.intel_ready(plan, net, False, audio))}
        on = hana.intel_state() if hana.built() else {}
        if on and not hana.loader_for_other_pc(plan, on):      # già nel caricatore, per questo computer
            pronti["schermo"] = True
            pronti["metal"] = pronti["metal"] or on.get("metal") == "1"
        if plan.get("opengl"):
            room = hana.opengl_space(plan, net, plan.get("metal", "no") != "no", audio)
    return {"plan": plan, "cpu": hana.cpu_advice(), "doc": hs.cached_hardware() or {},
            "pronto": bool(hana.built()), "uefi": uefi, "dischi": dischi if dischi is not None else [],
            "pronti": pronti, "opengl_spazio": room, "assistenza": bool(hana.assist_available()), "nomi": nomi or {},
            "italiano": (hana.macos_italian() or {}).get("HML_MACOS_LINGUA", "it") == "it",
            "wifi_live": live_ssid(hs)}


def live_ssid(hs) -> str:
    """La rete Wi-Fi della live (hs.live_wifi), se si può dare a macOS 27: WPA/WPA2 con password o aperta (le stesse che
    la guida chiede a mano, _ask_wifi_then_disk); '' altrimenti."""
    live = hs.live_wifi() if hasattr(hs, "live_wifi") else {}
    return str(live.get("ssid") or "") if live.get("security") in ("psk", "open") else ""
