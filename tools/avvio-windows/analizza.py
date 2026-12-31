#!/usr/bin/env python3
"""Conti del banco di prova dell'avvio (tools/avvio-windows). Formato dei file in LEGGIMI.md.

  analizza.py unisci FILE JSON chiave=valore...   aggiunge a FILE (JSON Lines) la riga JSON con le chiavi in più
                                                   (valore «@file» = righe «CIAO nome=numero» lette da quel file)
  analizza.py breve                               da una riga di misure.jsonl (sull'entrata) una riga corta da leggere
  analizza.py meta FILE chiave=valore...          scrive meta.json
  analizza.py loaddll REGISTRO                    tempi delle DLL caricate (WINEDEBUG=+timestamp,+loaddll,+process)
  analizza.py campione FILE                       le funzioni in cima alla pila in un'uscita di sample
  analizza.py riassunto CARTELLA                  da misure.jsonl, scomposizione.jsonl e meta.json: risultati.json e riassunto.md
  analizza.py confronta PRIMA.json DOPO.json      tabella Markdown delle mediane, prima e dopo
"""
import json
import re
import statistics
import sys
from pathlib import Path

FORMATO = "avvio-windows/1"
CAMPI = ["finestra_ms", "grande_ms", "disegnata_ms", "quieta_ms", "cpu_ms"]
SCENARI = {"a": "a: primo avvio", "b": "b: server acceso", "c": "c: server spento", "d": "d: dopo purge"}
DLL_NOTE = ["winemac.drv", "user32.dll", "gdi32.dll", "win32u.dll", "comctl32.dll", "shell32.dll", "ole32.dll", "combase.dll",
            "rpcrt4.dll", "oleaut32.dll", "uxtheme.dll", "dwrite.dll", "d2d1.dll", "d3d11.dll", "d3d9.dll", "dxgi.dll", "wined3d.dll",
            "opengl32.dll", "windowscodecs.dll", "mscoree.dll", "hostfxr.dll", "hostpolicy.dll", "coreclr.dll", "clrjit.dll",
            "mshtml.dll", "msi.dll", "crypt32.dll", "wintrust.dll", "msxml3.dll", "msxml6.dll", "vcruntime140.dll", "ucrtbase.dll"]


def valore(v):
    if v in ("true", "false"):
        return v == "true"
    if re.fullmatch(r"-?\d+", v):
        return int(v)
    if re.fullmatch(r"-?\d+\.\d+", v):
        return float(v)
    return v


def leggi_ciao(f):
    d = {}
    for r in Path(f).read_text(errors="replace").splitlines():
        m = re.match(r"\s*CIAO (\w+)=(-?[\d.]+)", r)
        if m:
            d.setdefault(m.group(1), float(m.group(2)))
    return d


ATTESE = re.compile(r"^(__ulock_wait2?|mach_msg2?_trap|__workq_kernreturn|__psynch_cvwait|__psynch_mutexwait|__semwait_signal|kevent\w*|__select|poll|read|__recvfrom|__recvmsg|__sigsuspend|semaphore_\w*_trap|__wait4\w*) ")


def campione(f, n=15):
    """Da un'uscita di sample: le funzioni in cima alla pila con più campioni («Sort by top of stack»)."""
    r, dentro = [], False
    for x in Path(f).read_text(errors="replace").splitlines():
        if x.startswith("Sort by top of stack"):
            dentro = True
            continue
        if dentro:
            m = re.match(r"^\s+(.+?)\s+(\d+)\s*$", x)
            if not m:
                if r:
                    break
                continue
            f = re.sub(r"\s+", " ", m.group(1))
            if not ATTESE.search(f):   # i fili fermi ad aspettare non dicono dove va il processore
                r.append([int(m.group(2)), f])
    return r[:n]


def unisci(argv):
    f, j = argv[0], argv[1]
    try:
        d = json.loads(j)
    except ValueError:
        d = {"esito": "riga non leggibile", "grezzo": j[:300]}
    for kv in argv[2:]:
        k, _, v = kv.partition("=")
        if v.startswith("@@"):
            d[k] = campione(v[2:]) if Path(v[2:]).exists() else None
        elif v.startswith("@"):
            d[k] = leggi_ciao(v[1:])
        else:
            d[k] = valore(v)
    with open(f, "a") as o:
        o.write(json.dumps(d, sort_keys=True, ensure_ascii=False) + "\n")


def s(ms):
    return "-" if ms is None else f"{ms / 1000:.1f}"


def breve():
    d = json.loads(sys.stdin.read().strip().splitlines()[-1])
    x = f"{d.get('esito')}: finestra {s(d.get('finestra_ms'))} s, disegnata {s(d.get('disegnata_ms'))} s, quieta {s(d.get('quieta_ms'))} s"
    x += f", cpu {s(d.get('cpu_ms'))} s, scritte {d.get('scritte_max')}"
    if d.get("server_acceso_prima"):
        x += ", server già acceso"
    c = d.get("ciao")
    if c:
        x += " | dentro: " + ", ".join(f"{k} {v:.0f}" for k, v in c.items() if k in ("caricatore", "user32", "registro_200_letture", "primo_carattere", "caratteri_elenco", "dipinta"))
    print(x)


def meta(argv):
    d = {"formato": FORMATO}
    for kv in argv[1:]:
        k, _, v = kv.partition("=")
        d[k] = valore(v)
    Path(argv[0]).write_text(json.dumps(d, indent=1, sort_keys=True, ensure_ascii=False) + "\n")


# Wine: «secondi.millesimi:» con +timestamp, «pid:» solo con +pid, poi «tid:classe:canale:funzione messaggio»
RIGA = re.compile(r"^\s*(\d+)\.(\d+):(?:([0-9a-f]{4,8}):)?([0-9a-f]{4,8}):(\w+):(\w+):(\S+)\s?(.*)$")


def loaddll(f):
    righe, prime, dll, processi = 0, None, [], {}
    for r in Path(f).read_text(errors="replace").splitlines():
        m = RIGA.match(r)
        if not m:
            continue
        righe += 1
        t = int(m.group(1)) * 1000 + int(m.group(2))
        pid = m.group(3) or m.group(4)
        if prime is None:
            prime = t
        processi.setdefault(pid, {"pid": pid, "inizio_ms": t - prime, "dll": 0, "nome": None})
        if m.group(6) == "loaddll" and "Loaded" in m.group(8):
            n = re.search(r'Loaded L"([^"]+)" at \S+: (\w+)', m.group(8))
            if n:
                nome = n.group(1).replace("\\\\", "\\").rsplit("\\", 1)[-1].lower()
                dll.append({"t_ms": t - prime, "pid": pid, "dll": nome, "tipo": n.group(2)})
                processi[pid]["dll"] += 1
                if nome.endswith(".exe") and not processi[pid]["nome"]:
                    processi[pid]["nome"] = nome
    if prime is None:
        return {"righe": 0}
    buchi = []
    for a, b in zip(dll, dll[1:]):
        if a["pid"] == b["pid"]:
            buchi.append({"ms": b["t_ms"] - a["t_ms"], "dopo": a["dll"], "prima_di": b["dll"], "t_ms": a["t_ms"], "pid": a["pid"]})
    buchi.sort(key=lambda x: -x["ms"])
    principale = max(processi.values(), key=lambda p: p["dll"]) if processi else None
    note = {}
    for x in dll:
        if x["dll"] in DLL_NOTE and x["dll"] not in note and (principale is None or x["pid"] == principale["pid"]):
            note[x["dll"]] = x["t_ms"]
    tipi = {}
    for x in dll:
        tipi[x["tipo"]] = tipi.get(x["tipo"], 0) + 1
    return {"righe": righe, "dll": len(dll), "dll_per_tipo": tipi, "durata_registro_ms": max(x["t_ms"] for x in dll) if dll else 0,
            "processi": sorted(processi.values(), key=lambda p: p["inizio_ms"]),
            "principale": principale and {"nome": principale["nome"], "pid": principale["pid"], "inizio_ms": principale["inizio_ms"],
                                           "dll": principale["dll"],
                                           "ultima_dll_ms": max((x["t_ms"] for x in dll if x["pid"] == principale["pid"]), default=None)},
            "dll_note_ms": note, "buchi_piu_lunghi": buchi[:12]}


def mediana(l):
    l = [x for x in l if x is not None]
    return round(statistics.median(l)) if l else None


def raccogli(misure):
    g = {}
    for m in misure:
        if m.get("scenario") in (None, "-", "analisi", "innesco") or m.get("giro", 1) == 0:
            continue
        g.setdefault((m["programma"], m["scenario"], m["modo"]), []).append(m)
    out = []
    for (p, sc, mo), l in sorted(g.items()):
        ok = [m for m in l if m.get("esito") == "ok"]
        r = {"programma": p, "scenario": sc, "modo": mo, "n": len(l), "ok": len(ok)}
        for c in CAMPI:
            r[c] = mediana([m.get(c) for m in ok])
            v = [m.get(c) for m in ok if m.get(c) is not None]
            if len(v) > 1:
                r[c.replace("_ms", "_min_ms")], r[c.replace("_ms", "_max_ms")] = min(v), max(v)
        if p == "ciao":
            dentro = {}
            for m in ok:
                for k, v in (m.get("ciao") or {}).items():
                    dentro.setdefault(k, []).append(v)
            if dentro:
                r["ciao"] = {k: round(statistics.median(v), 1) for k, v in dentro.items()}
        if sc == "a" and len(ok) > 1:
            r["primo_giro_finestra_ms"] = next((m.get("finestra_ms") for m in ok if m.get("giro") == 1), None)
        out.append(r)
    return out


def cella(r):
    if not r:
        return ""
    if not r["ok"]:
        return f"no ({r['n']})"
    x = f"{s(r['finestra_ms'])} / {s(r['disegnata_ms'])} / {s(r['quieta_ms'])}"
    return x + ("" if r["ok"] == r["n"] else f" ({r['ok']}/{r['n']})")


def tabella(mediane, titolo=""):
    righe = [titolo] if titolo else []
    righe += ["| programma | modo | " + " | ".join(SCENARI.values()) + " |", "|---|---|" + "---|" * len(SCENARI)]
    chiavi = sorted({(r["programma"], r["modo"]) for r in mediane}, key=lambda k: (k[0] != "ciao", k[0], k[1]))
    for p, mo in chiavi:
        c = [cella(next((r for r in mediane if r["programma"] == p and r["modo"] == mo and r["scenario"] == sc), None)) for sc in SCENARI]
        righe.append(f"| {p} | {mo} | " + " | ".join(c) + " |")
    return righe


def riassunto(d):
    d = Path(d)
    misure = [json.loads(r) for r in (d / "misure.jsonl").read_text().splitlines() if r.strip()] if (d / "misure.jsonl").exists() else []
    scomp = [json.loads(r) for r in (d / "scomposizione.jsonl").read_text().splitlines() if r.strip()] if (d / "scomposizione.jsonl").exists() else []
    m = json.loads((d / "meta.json").read_text()) if (d / "meta.json").exists() else {"formato": FORMATO}
    med = raccogli(misure)
    pre = [x for x in scomp if x.get("tipo") == "prefisso"]
    sc = {"primo_eseguibile": next((x for x in scomp if x.get("tipo") == "primo_eseguibile"), None),
          "prefisso": {k: mediana([x.get(k) for x in pre]) for k in ("wineboot_ms", "winecfg_ms", "regedit_ms", "server_chiuso_ms", "prefisso_mb")} if pre else None,
          "programmi": {x["programma"]: x for x in scomp if x.get("tipo") == "programma"}}
    altro = [x for x in misure if x.get("scenario") in ("-", "innesco", "analisi") or x.get("giro") == 0]
    res = {**m, "formato": FORMATO, "mediane": med, "scomposizione": sc, "altre_misure": altro, "misure": len(misure)}
    (d / "risultati.json").write_text(json.dumps(res, indent=1, sort_keys=True, ensure_ascii=False) + "\n")

    r = [f"### Avvio dei programmi Windows: Mac {m.get('mac', '?')} ({m.get('modello', '?')}, macOS {m.get('macos', '?')}), giro «{m.get('giro', '?')}»", "",
         f"Motore `{m.get('motore', '?')}`, app della run `{m.get('app_da') or '-'}`, motore della run `{m.get('unito_da') or '-'}`, "
         f"ripetizioni {m.get('ripetizioni')}, variabili `{m.get('variabili') or '-'}`, preparazione `{m.get('preparazione') or '-'}`, etichetta `{m.get('etichetta') or '-'}`.", "",
         "Mediane in secondi: **finestra / disegnata / quieta** (finestra: la prima finestra sullo schermo, regola dell'app; disegnata: "
         "si leggono le scritte; quieta: il prefisso smette di usare il processore). Tra parentesi le riuscite se non tutte.", ""]
    r += tabella(med)
    pe = sc["primo_eseguibile"]
    r += ["", "**Scomposizione**", ""]
    if pe:
        r.append(f"- primo eseguibile ({pe.get('mac')}): `wine --version` {pe.get('wine_version_1_ms')} ms la prima volta, {pe.get('wine_version_2_ms')} ms la seconda; "
                 f"`wineserver --version` {pe.get('wineserver_version_1_ms')} / {pe.get('wineserver_version_2_ms')} ms")
    if sc["prefisso"]:
        p = sc["prefisso"]
        r.append(f"- prefisso nuovo (come l'app): wineboot --init {s(p['wineboot_ms'])} s, winecfg -v win11 {s(p['winecfg_ms'])} s, "
                 f"regedit office.reg {s(p['regedit_ms'])} s, chiusura del server {s(p['server_chiuso_ms'])} s, {p['prefisso_mb']} MB")
    ciao = [x for x in med if x["programma"] == "ciao" and x.get("ciao")]
    for x in ciao:
        c = x["ciao"]
        r.append(f"- ciao, {SCENARI.get(x['scenario'], x['scenario'])}, {x['modo']}: caricatore {c.get('caricatore', 0):.0f} ms, user32+gdi32 {c.get('user32', 0):.0f} ms, "
                 f"200 letture del registro {c.get('registro_200_letture', 0):.0f} ms, primo carattere {c.get('primo_carattere', 0):.0f} ms, "
                 f"elenco dei caratteri {c.get('caratteri_elenco', 0):.0f} ms ({c.get('caratteri_famiglie', 0):.0f} famiglie), "
                 f"finestra fino al disegno {c.get('finestra_fino_al_disegno', 0):.0f} ms, dipinta a {c.get('dipinta', 0):.0f} ms da wmain")
    if sc["programmi"]:
        r += ["", "| programma | registro (system/user KB) | prefisso MB | cmd /c exit freddo / caldo | DLL caricate | processo principale | ultima DLL | buco più lungo |",
              "|---|---|---|---|---|---|---|---|"]
        for p, x in sc["programmi"].items():
            pr = x.get("principale") or {}
            b = (x.get("buchi_piu_lunghi") or [{}])[0]
            r.append(f"| {p} | {x.get('system_reg_kb')}/{x.get('user_reg_kb')} | {x.get('prefisso_mb')} | {s(x.get('cmd_freddo_ms'))} / {s(x.get('cmd_caldo_ms'))} s | "
                     f"{x.get('dll', '-')} {x.get('dll_per_tipo', '')} | {pr.get('nome')} da {s(pr.get('inizio_ms'))} s | {s(pr.get('ultima_dll_ms'))} s | "
                     f"{s(b.get('ms'))} s dopo {b.get('dopo', '-')} |")
    if altro:
        r += ["", "Altre righe: " + "; ".join(f"{x.get('programma')} {x.get('scenario')}: {x.get('esito')} {x.get('nota', '')}".strip() for x in altro)]
    (d / "riassunto.md").write_text("\n".join(r) + "\n")


def confronta(a, b):
    A, B = json.loads(Path(a).read_text()), json.loads(Path(b).read_text())
    print(f"| programma | scenario | modo | finestra prima → dopo | disegnata prima → dopo | quieta prima → dopo |")
    print("|---|---|---|---|---|---|")
    for x in B["mediane"]:
        y = next((r for r in A["mediane"] if (r["programma"], r["scenario"], r["modo"]) == (x["programma"], x["scenario"], x["modo"])), None)
        if not y:
            continue
        def d(c):
            p, q = y.get(c), x.get(c)
            if p is None or q is None:
                return f"{s(p)} → {s(q)}"
            return f"{s(p)} → {s(q)} ({(q - p) / p * 100:+.0f}%)" if p else f"{s(p)} → {s(q)}"
        print(f"| {x['programma']} | {x['scenario']} | {x['modo']} | {d('finestra_ms')} | {d('disegnata_ms')} | {d('quieta_ms')} |")


if __name__ == "__main__":
    c, a = sys.argv[1], sys.argv[2:]
    if c == "unisci":
        unisci(a)
    elif c == "breve":
        breve()
    elif c == "meta":
        meta(a)
    elif c == "loaddll":
        print(json.dumps(loaddll(a[0]), sort_keys=True))
    elif c == "racconta":   # l'ultima riga di scomposizione.jsonl, da leggere nel registro della run
        d = json.loads(Path(a[0]).read_text().splitlines()[-1])
        print(f"  registro {d.get('system_reg_kb')}/{d.get('user_reg_kb')} KB, prefisso {d.get('prefisso_mb')} MB, cmd /c exit freddo {d.get('cmd_freddo_ms')} ms, caldo {d.get('cmd_caldo_ms')} ms")
        print(f"  DLL {d.get('dll')} {d.get('dll_per_tipo')}, principale {d.get('principale')}")
        print("  processi: " + ", ".join(f"{p['nome'] or p['pid']} a {p['inizio_ms']} ms ({p['dll']} DLL)" for p in d.get("processi", [])))
        print("  DLL importanti (ms): " + ", ".join(f"{k} {v}" for k, v in sorted((d.get("dll_note_ms") or {}).items(), key=lambda x: x[1])))
        for b in (d.get("buchi_piu_lunghi") or [])[:6]:
            print(f"  buco di {b['ms']} ms a {b['t_ms']} ms (processo {b['pid']}): dopo {b['dopo']}, prima di {b['prima_di']}")
        for n, f in (d.get("campione") or [])[:10]:
            print(f"  sample {n:6} {f}")
    elif c == "campione":
        for n, f in campione(a[0], 25):
            print(f"{n:6} {f}")
    elif c == "riassunto":
        riassunto(a[0])
    elif c == "confronta":
        confronta(a[0], a[1])
    else:
        sys.exit(__doc__)
