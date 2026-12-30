"""Ogni caricatore pronto di una chiavetta completa, e quello di base: solo numeri, niente contenuti.

    chiavetta-letta.py CARTELLA_M27 IMPRONTA_DEL_CARICATORE CARTELLA_CON_attesa_grafica.py

Per ognuno: il caricatore è quello atteso (con la 07)? L'elenco dei driver sta nel posto riservato (512 KB, 1 MB per portatili
e Wi-Fi)? L'attesa della grafica è corretta? Quanto resta libero nella EFI? Uscita 1 se una delle prime tre non va.
"""
import hashlib
import os
import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

MAGIA = 0x434B58414E41


def misure(xkc: bytes) -> tuple[int, int]:
    """(lunghezza dell'elenco dei driver, posto riservato) dalla testa della collezione, come la scrive kcbuild.py."""
    magia, _base, _total, dove, lungo, _cc, _kmod, tutto = struct.unpack("<8Q", xkc[:64])
    if magia != MAGIA or tutto != len(xkc) - 64:
        raise ValueError("testa della collezione inattesa")
    return lungo, tutto - dove - 0x2000      # in fondo due pagine di riserva


def _esegui(*comando: str) -> bytes:
    return subprocess.run(comando, capture_output=True, check=True, env=dict(os.environ, MTOOLS_SKIP_CHECK="1", LC_ALL="C")).stdout


def main(m27: Path, atteso: str, attesa: Path) -> int:
    sys.path.insert(0, str(attesa))
    import attesa_grafica
    male, margini, liberi, quante = 0, [], [], 0
    pronti = sorted((m27 / "corredo").glob("*.img.zst"))
    with tempfile.TemporaryDirectory(dir="/work") as t:
        img = f"{t}/c.img"
        for f in [m27 / "stick/stick.img", *pronti]:
            if f.suffix == ".zst":
                _esegui("zstd", "-dqf", str(f), "-o", img)
            else:
                _esegui("cp", str(f), img)
            quante += 1
            xkc = _esegui("mcopy", "-n", "-i", img, "::/anathema/xkc.bin", "-")
            loader = hashlib.sha256(_esegui("mcopy", "-n", "-i", img, "::/EFI/BOOT/BOOTX64.EFI", "-")).hexdigest()
            libero = re.search(rb"([0-9 ]+) bytes free", _esegui("mdir", "-i", img, "::/"))
            libero = int(libero[1].replace(b" ", b"")) if libero else -1
            lungo, posto = misure(xkc)
            com = attesa_grafica.stato(xkc)
            va = loader == atteso and lungo <= posto and com == "corretta"
            male += not va
            margini.append((posto - lungo, f.name))
            liberi.append((libero, f.name))
            print(f"{'SI' if va else 'NO'} {f.name}: caricatore {loader[:16]}, elenco {lungo / 1024:.1f} KB su {posto // 1024}, "
                  f"collezione {len(xkc) / 1048576:.1f} MB, attesa {com}, libero nella EFI {libero / 1048576:.1f} MB")
    print(f"ESITO caricatori letti {quante} ({len(pronti)} pronti e quello di base), non giusti {male}")
    print("ESITO margine più piccolo nell'elenco dei driver: %.1f KB (%s)" % (min(margini)[0] / 1024, min(margini)[1]))
    print("ESITO spazio libero più piccolo nella EFI: %.1f MB (%s)" % (min(liberi)[0] / 1048576, min(liberi)[1]))
    return 1 if male or not pronti else 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])))
