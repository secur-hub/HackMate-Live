#!/usr/bin/env python3
"""Riempie in anticipo la cache di HackMate (~/.hackmate/cache) con i kext e
OpenCore, usando le funzioni di HackMate stesso, così il layout è identico.

Uso: semina-kext.py <cartella src di HackMate>

Si lancia durante la build, dentro il rootfs, con HOME=/root: la cache finisce
in /root/.hackmate/cache della chiavetta. All'avvio HackMate chiede comunque a
GitHub l'ultima versione; se la rete manca o GitHub risponde "rate limit",
ripiega da solo sulle informazioni e sui file messi qui. Gli errori non
fermano la build: un kext che manca verrà scaricato all'uso come prima.
"""
import shutil
import sys
import tempfile
from pathlib import Path


def dimensione(p: Path) -> int:
    return sum(f.stat().st_size for f in p.rglob("*") if f.is_file())


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__.strip().splitlines()[2], file=sys.stderr)
        return 2
    sys.path.insert(0, sys.argv[1])
    import kexts as K  # noqa: E402  (modulo di HackMate)

    cache = K._CACHE_ROOT
    # Prova di rete: senza GitHub ogni kext aspetterebbe i suoi tempi massimi.
    try:
        prova = K._get_latest_release("acidanthera/Lilu")
    except RuntimeError as e:
        prova, motivo = None, str(e)
    else:
        motivo = "nessuna risposta (rete o DNS)"
    if not prova:
        print(f"  GitHub non raggiungibile: {motivo}. Niente cache dei kext in questa build.")
        return 0
    tmp = Path(tempfile.mkdtemp(prefix="hml-semina-"))
    errori = []
    try:
        voci = [k for k in K.DB.values() if k.repo and k.name != "AirportItlwm"]
        ris = K.download_kexts(voci, tmp / "k")
        # AirportItlwm ha una build diversa per ogni versione di macOS.
        if "AirportItlwm" in K.DB:
            for ver in K._AIRPORTITLWM_KEYWORDS:
                r = K.download_kexts([K.DB["AirportItlwm"]], tmp / ("a" + ver), macos_version=ver)
                ris[f"AirportItlwm ({ver})"] = r.get("AirportItlwm", "?")
        for nome, esito in sorted(ris.items()):
            if not esito.startswith("OK"):
                errori.append(f"{nome}: {esito}")
        try:
            oc = K.fetch_opencore(tmp)
            print(f"  OpenCore: {oc.name}")
        except Exception as e:  # noqa: BLE001
            errori.append(f"OpenCore: {e}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    ok = sum(1 for e in ris.values() if e.startswith("OK"))
    print(f"  kext pronti: {ok} su {len(ris)}")
    for e in errori:
        print(f"  non scaricato: {e}")
    if cache.is_dir():
        mb = dimensione(cache / "kexts") + dimensione(cache / "opencore") + dimensione(cache / "gh_release")
        print(f"  cache: {mb / 1048576:.1f} MiB in {cache}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
