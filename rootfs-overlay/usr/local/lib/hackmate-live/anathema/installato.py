#!/usr/bin/env python3
"""Che cosa la live ha messo su questo disco: \\anathema\\hackmate-installato.json nella partizione EFI.

Serve a una versione futura di HackMate-Live per aggiornare Anathema senza reinstallare: dice da quale versione viene il
disco, con quali scelte è stato scritto, quali file della EFI sono nostri (con grandezza e SHA-256, così si vede se
qualcuno li ha cambiati dopo) e che cosa abbiamo messo o cambiato nel volume di macOS. «attesa_grafica» dice com'è la
collezione dei driver che c'è sul disco, letta da lì (attesa_grafica.stato), «caricatore» se quello scritto ha le nostre
correzioni (corretto), non le ha (copia) o non ce ne sono (base). «patch» e «patch_caricatore» sono le correzioni ad Anathema
usate davvero quando la collezione e il caricatore sono stati costruiti: null se non si sa (una copia fatta prima). Oggi lo si scrive soltanto.

  installato.py scrivi DEV@@INIZIO CARTELLA   DEV@@INIZIO: la partizione EFI, come per mtools; CARTELLA: m27, con
                                              scritto.txt, nel-volume.txt e corredo/ o copia-rev
  variabili: ANATHEMA_REV, HML_VERSIONE (versione della live), HML_CORREZIONI (patch_impronta, come nel corredo),
             HML_ESP (la cartella con i file copiati nella EFI, com'erano prima di mettere il Wi-Fi)

Il file può finire in una richiesta di assistenza: niente password, reti Wi-Fi, seriali, UUID né nomi. Per questo dei file
che possono contenerli (xargs*.txt: boot-uuid e Wi-Fi; xkc.bin quando la rete è itlwm: la password sta lì dentro) si
scrive solo che ci sono, «personale», senza grandezza né impronta; di quella collezione c'è «sha256_senza_rete», fatta con il
blocco della rete coperto di spazi (null se non si può): dice al massimo quanto è lungo, e non va in nessun rapporto. Gli argomenti di avvio («argomenti») si prendono dal file
di prima del Wi-Fi, mai da quello del disco, e solo quelli con un nome in ARGOMENTI. Dopo F9 «Processori» lo aggiorna hmlanathema.py.
"""
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))        # con python3 -I la cartella dello script non c'è
import attesa_grafica  # noqa: E402

NOME = "anathema/hackmate-installato.json"
FORMATO = 1
VERSIONI = {"070cf06ac279470e83da11e4fde85b65909a51d5": "0.1.5"}       # commit di Anathema -> nome della versione
MACOS = {"versione": "27.3", "build": "26C62"}      # quella che costruiscono tutte le versioni di Anathema usate dalla live
SCELTE = ("modello", "piattaforma", "hdmi", "memoria", "rete", "audio", "metal", "opengl", "portatile", "senza_intel",
          "processori", "aggiunte")
SI_NO = ("metal", "opengl", "portatile", "senza_intel")
# gli argomenti di avvio che scriviamo noi o il passo 70: tutto il resto (boot-uuid, anxwifi_*, parole mai viste) resta fuori
ARGOMENTI = frozenset("""-v keepsyms debug npci dart cpus kt_fixed_zones kt_var_heaps rd ipc_control_port_options serial anxlog dk
    m27aot_crash_detail anacpi_events anx_no_trust_list anxcsrint anx_apple_internal hml-cdclk hml-ytile io""".split())
IN_PIU = ("anathema/xargs-prima.txt", "anathema/usbmap.txt")        # li aggiunge «scrivi» dopo il caricatore
# li scrive il caricatore a ogni avvio: mai nella scheda, o il disco sembrerebbe cambiato da qualcuno
DEL_CARICATORE = ("anathema/boot.log", "anathema/usbseen.txt")


def coppie(testo: str) -> dict:
    return dict(r.split("=", 1) for r in testo.splitlines() if "=" in r)


def leggi(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""


def versione_copia(m27: Path, rev: str) -> tuple[str, bool]:
    """Il commit di Anathema con cui è fatto il disco, e se è certo: una copia personale può essere di un'altra versione."""
    trovata = leggi(m27 / "copia-rev").strip()
    uuid = leggi(m27 / "target_uuid").strip()
    if not trovata and uuid and leggi(m27 / "corredo/target_uuid").strip() == uuid:
        trovata = (leggi(m27 / "corredo/anathema").split() or [""])[0]
    if not re.fullmatch(r"[0-9a-f]{7,40}", trovata):
        return rev, False
    return (rev if rev.startswith(trovata) else trovata), True


def versione_driver(rev: str) -> str:
    """Il commit dei driver (sottomodulo) che sottomodulo.sh pretende per quella versione; "" se stanno nel codice."""
    m = re.search(rf"^{re.escape(rev)}\) NOSTRO=([0-9a-f]{{40}})", leggi(Path(__file__).with_name("sottomodulo.sh")), re.M)
    return m.group(1) if m else ""


def personale(nome: str, rete: str) -> bool:
    nome = nome.lower()
    return bool(re.fullmatch(r"anathema/xargs.*", nome)) or (rete == "wifi" and nome == "anathema/xkc.bin")


RETE = re.compile(rb"<key>WiFiConfig</key>\s*<dict>\s*<key>WiFi_1</key>\s*<dict>.*?</dict>\s*</dict>", re.S)      # wifi-rete.py, BLOCCO


def senza_rete(xkc: bytes):
    """SHA-256 della collezione con il blocco della rete coperto di spazi; None se non ce n'è esattamente uno."""
    blocchi = list(RETE.finditer(xkc))
    if len(blocchi) != 1 or xkc.count(b"<key>WiFiConfig</key>") != 1:
        return None
    a, b = blocchi[0].span()
    return hashlib.sha256(xkc[:a] + b" " * (b - a) + xkc[b:]).hexdigest()


def nomi(on: dict, chiave: str):
    """I nomi delle patch scritti da chi ha costruito, [] se nessuna, None se non si sa."""
    return sorted(n for n in on[chiave].split(",") if n) if chiave in on else None


def argomenti(riga: str, processori: str) -> list:
    """Le parole ammesse della riga, con cpus= come sul disco (stesso posto di xargs_cpu). Dalla prima parola del Wi-Fi in
    poi non si guarda più niente: una password scritta con spazi potrebbe imitare un argomento ammesso."""
    metti, out = ([f"cpus={processori}"] if processori.isdigit() else []), []
    for parola in riga.split():
        nome, _, valore = parola.partition("=")
        if nome.startswith("anxwifi"):
            break
        if nome == "cpus" or nome not in ARGOMENTI or not re.fullmatch(r"[0-9A-Za-z_.,-]{0,32}", valore):
            continue
        out.append(parola)
        if parola == "dart=0":
            out += metti
            metti = []
    return out + metti


def scheda(m27: Path, file_efi: list, legge, rev: str, live: str, correzioni: str = "",
           riga: str = "") -> dict:
    """legge(nome) -> byte del file nella EFI, None se non c'è. riga: gli argomenti di avvio prima del Wi-Fi."""
    on = coppie(leggi(m27 / "scritto.txt"))
    commit, certo = versione_copia(m27, rev)
    scelte = {k: on.get(k, "") for k in SCELTE}
    scelte.update({k: on.get(k) == "1" for k in SI_NO}, aggiunte=[a for a in on.get("aggiunte", "").split(",") if a])
    efi, attesa = [], "sconosciuta"
    for nome in sorted({n for n in file_efi if n.lower() not in DEL_CARICATORE} | set(IN_PIU)):
        dati = legge(nome)
        if dati is None:
            if nome in IN_PIU:
                continue
            raise SystemExit(f"{nome} non si legge dalla partizione EFI")
        if nome.lower() == "anathema/xkc.bin":
            attesa = attesa_grafica.stato(dati)
        rete = {"sha256_senza_rete": senza_rete(dati)} if nome.lower() == "anathema/xkc.bin" else {}
        efi.append({"file": nome, "personale": True, **rete} if personale(nome, scelte["rete"]) else
                   {"file": nome, "byte": len(dati), "sha256": hashlib.sha256(dati).hexdigest()})
    volume, visti = [], set()
    for voce in leggi(m27 / "nel-volume.txt").splitlines():      # pezzo, messo o cambiato, SHA-256, percorso
        pezzo, come, sha, percorso = voce.split("\t", 3)
        if percorso not in visti:
            visti.add(percorso)
            volume.append({"percorso": percorso, "pezzo": pezzo, "come": come, **({"sha256": sha} if sha else {})})
    return {"formato": FORMATO, "hackmate_live": live,
            "anathema": {"commit": commit, "certo": certo, "versione": VERSIONI.get(commit, ""),
                         "driver": versione_driver(commit), "correzioni": correzioni,
                         "patch": nomi(on, "patch"), "patch_caricatore": nomi(on, "patch_caricatore")},
            "attesa_grafica": attesa, "caricatore": on.get("caricatore", ""),
            "macos": dict(MACOS), "scelte": scelte,
            "argomenti": argomenti(riga, scelte["processori"]), "efi": efi, "volume": volume}


def main(argv: list) -> int:
    if len(argv) != 3 or argv[0] != "scrivi":
        print(__doc__, file=sys.stderr)
        return 2
    dev, m27, esp = argv[1], Path(argv[2]), Path(os.environ["HML_ESP"])
    env = dict(os.environ, MTOOLS_SKIP_CHECK="1")

    def legge(nome: str):
        r = subprocess.run(["mcopy", "-n", "-i", dev, "::/" + nome, "-"], env=env, capture_output=True)
        return r.stdout if r.returncode == 0 else None

    nostri = [p.relative_to(esp).as_posix() for p in esp.rglob("*") if p.is_file()]
    if not nostri:
        raise SystemExit(f"{esp} è vuota")
    dati = scheda(m27, nostri, legge, os.environ["ANATHEMA_REV"], os.environ.get("HML_VERSIONE", ""),
                  os.environ.get("HML_CORREZIONI", ""), leggi(esp / "anathema/xargs.txt"))
    testo = (json.dumps(dati, ensure_ascii=False, indent=1) + "\n").encode()
    r = subprocess.run(["mcopy", "-o", "-i", dev, "-", "::/" + NOME], env=env, input=testo, capture_output=True)
    if r.returncode or legge(NOME) != testo:
        raise SystemExit(f"{NOME} non scritto: {r.stderr.decode(errors='replace').strip()[:200]}")
    print(f"{NOME}: {len(dati['efi'])} file della EFI, {len(dati['volume'])} nel volume di macOS")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
