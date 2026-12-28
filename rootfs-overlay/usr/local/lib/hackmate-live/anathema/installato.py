#!/usr/bin/env python3
"""Che cosa la live ha messo su questo disco: \\anathema\\hackmate-installato.json nella partizione EFI.

Serve a una versione futura di HackMate-Live per aggiornare Anathema senza reinstallare: dice da quale versione viene il
disco, con quali scelte è stato scritto, quali file della EFI sono nostri (con grandezza e SHA-256, così si vede se
qualcuno li ha cambiati dopo) e che cosa abbiamo messo o cambiato nel volume di macOS. Oggi lo si scrive soltanto.

  installato.py scrivi DEV@@INIZIO CARTELLA   DEV@@INIZIO: la partizione EFI, come per mtools; CARTELLA: m27, con
                                              scritto.txt, nel-volume.txt e corredo/ o copia-rev
  variabili: ANATHEMA_REV, HML_VERSIONE (versione della live), HML_ESP (la cartella con i file copiati nella EFI)

Il file può finire in una richiesta di assistenza: niente password, reti Wi-Fi, seriali, UUID né nomi. Per questo dei file
che possono contenerli (xargs*.txt: boot-uuid e Wi-Fi; xkc.bin quando la rete è itlwm: la password sta lì dentro) si
scrive solo che ci sono, «personale», senza grandezza né impronta. Dopo F9 «Processori» lo aggiorna hmlanathema.py.
"""
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

NOME = "anathema/hackmate-installato.json"
FORMATO = 1
MACOS = {"versione": "27.3", "build": "26C62"}      # quella che costruiscono tutte le versioni di Anathema usate dalla live
SCELTE = ("modello", "piattaforma", "hdmi", "memoria", "rete", "audio", "metal", "opengl", "portatile", "senza_intel",
          "processori", "aggiunte")
SI_NO = ("metal", "opengl", "portatile", "senza_intel")
IN_PIU = ("anathema/xargs-prima.txt", "anathema/usbmap.txt")        # li aggiunge «scrivi» dopo il caricatore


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


def scheda(m27: Path, file_efi: list, legge, rev: str, live: str) -> dict:
    """legge(nome) -> byte del file nella EFI, None se non c'è."""
    on = coppie(leggi(m27 / "scritto.txt"))
    commit, certo = versione_copia(m27, rev)
    scelte = {k: on.get(k, "") for k in SCELTE}
    scelte.update({k: on.get(k) == "1" for k in SI_NO}, aggiunte=[a for a in on.get("aggiunte", "").split(",") if a])
    efi = []
    for nome in sorted(set(file_efi) | set(IN_PIU)):
        dati = legge(nome)
        if dati is None:
            if nome in IN_PIU:
                continue
            raise SystemExit(f"{nome} non si legge dalla partizione EFI")
        efi.append({"file": nome, "personale": True} if personale(nome, scelte["rete"]) else
                   {"file": nome, "byte": len(dati), "sha256": hashlib.sha256(dati).hexdigest()})
    volume, visti = [], set()
    for riga in leggi(m27 / "nel-volume.txt").splitlines():      # pezzo, messo o cambiato, percorso
        pezzo, come, percorso = riga.split("\t", 2)
        if percorso not in visti:
            visti.add(percorso)
            volume.append({"percorso": percorso, "pezzo": pezzo, "come": come})
    return {"formato": FORMATO, "hackmate_live": live,
            "anathema": {"commit": commit, "certo": certo, "driver": versione_driver(commit)},
            "macos": dict(MACOS), "scelte": scelte, "efi": efi, "volume": volume}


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
    dati = scheda(m27, nostri, legge, os.environ["ANATHEMA_REV"], os.environ.get("HML_VERSIONE", ""))
    testo = (json.dumps(dati, ensure_ascii=False, indent=1) + "\n").encode()
    r = subprocess.run(["mcopy", "-o", "-i", dev, "-", "::/" + NOME], env=env, input=testo, capture_output=True)
    if r.returncode or legge(NOME) != testo:
        raise SystemExit(f"{NOME} non scritto: {r.stderr.decode(errors='replace').strip()[:200]}")
    print(f"{NOME}: {len(dati['efi'])} file della EFI, {len(dati['volume'])} nel volume di macOS")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
