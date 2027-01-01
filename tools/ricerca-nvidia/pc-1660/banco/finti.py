#!/usr/bin/env python3
"""I file inventati del banco: un «pacchetto NVIDIA» grande come quello vero e un macOS 27 che non è macOS.

  finti.py CARTELLA [NVCLEAN]     Python 3 con il programma zstd; scrive CARTELLA/{pacchetto.run,finti.json,xkc.bin,xkc-nvclean.bin,mac/,metal/}
                                  NVCLEAN: la cartella tools/metal di NVClean, per «i» e «m» veri nella cartella metal finta

Il pacchetto finto ha le misure di quello vero (due firmware da 16,7 e 12,5 MB, finestra zstd da 128 MB, il secondo quasi in
fondo a un tar da oltre 1 GB): così memoria e tempo misurati nell'Alpine della live valgono anche per il vero, che non esce mai dal PC
del proprietario.
"""
import hashlib
import io
import json
import os
import random
import subprocess
import sys
import tarfile
from pathlib import Path

W = Path(sys.argv[1])
UUID = "11111111-2222-4333-8444-555555555555"
GPT = "16601660-AAAA-4BBB-8CCC-166016601660"      # il codice del disco della prova: banco.py lo mette nella sua GPT
ANATHEMA = os.environ["ANATHEMA_REV"]
R = random.Random(1660)
MB = 1 << 20


def sha(p: Path) -> str:
    with open(p, "rb") as fh:
        return hashlib.file_digest(fh, "sha256").hexdigest()


def misto(n: int) -> bytes:
    """Byte che si comprimono circa a metà, come un driver."""
    caso = R.randbytes(n // 2 + 1)
    pezzi = [caso[i:i + 4096] + bytes(2048) + caso[max(i - 65536, 0):max(i - 65536, 0) + 2048] for i in range(0, len(caso), 4096)]
    return b"".join(pezzi)[:n]


fw = {"gsp_tu10x.bin": misto(16_692_112), "ucodes_tu10x.bin": misto(12_532_480)}
lic = b"Licenza inventata per il banco: qui NVIDIA e' solo un nome.\n" + b"".join(b"%3d. Una riga di prova della licenza, lunga abbastanza da andare a capo sullo schermo piccolo della live.\n" % i for i in range(400)) + b"FINE DELLA LICENZA\n"
testa = b"#!/bin/sh\nskip=1019\n" + b"echo 'questo script non va mai eseguito'; exit 99\n" * 1016
W.mkdir(exist_ok=True)
with open(W / "pacchetto.run", "wb") as fh:
    fh.write(testa)
    fh.flush()
    z = subprocess.Popen(["zstd", "-q", "-3", "--long=27", "-T0", "-c"], stdin=subprocess.PIPE, stdout=fh)
    with tarfile.open(fileobj=z.stdin, mode="w|") as t:
        def metti(n, b):
            i = tarfile.TarInfo(n)
            i.size = len(b)
            t.addfile(i, io.BytesIO(b))
        metti("./firmware/gsp_ga10x.bin", misto(18 * MB))
        metti("./firmware/gsp_tu10x.bin", fw["gsp_tu10x.bin"])
        for k in range(8):
            metti(f"./libreria{k}.so", misto(60 * MB))
        metti("./LICENSE", lic)
        for k in range(8, 16):
            metti(f"./libreria{k}.so", misto(60 * MB))
        metti("./firmware/ucodes_tu10x.bin", fw["ucodes_tu10x.bin"])
        metti("./coda.so", misto(5 * MB))
    z.stdin.close()
    assert z.wait() == 0

(W / "xkc.bin").write_bytes(R.randbytes(30 * MB))
(W / "xkc-nvclean.bin").write_bytes(R.randbytes(46_406_000))       # quella vera, con NVClean, è circa 44,3 MiB
mac = W / "mac"
(mac / "private/var/db").mkdir(parents=True)
(mac / "Users/prova").mkdir(parents=True)
(mac / "private/var/db/altro.txt").write_text("un file di macOS che non deve cambiare\n")
(mac / "Users/prova/documento.bin").write_bytes(R.randbytes(8 * MB))
for n in ("Library/altro.txt", "System/Library/Extensions/Altro.kext/Contents/Info.plist", "usr/local/share/man/man1/x.1", "private/var/root/.profilo"):
    (mac / n).parent.mkdir(parents=True, exist_ok=True)
    (mac / n).write_text("un file di macOS che non deve cambiare\n")
# la cartella «metal», con i nomi, i posti e le misure di quella vera (tools/metal/build.sh); dentro non c'è niente che funzioni
if len(sys.argv) > 2:
    P, X = "/Library/Anathema/Vulkan", "/System/Library/Extensions/AnathemaMetal.bundle/Contents"
    me = W / "metal"
    (me / "files").mkdir(parents=True)
    (me / "bin").mkdir()
    sums = []
    for n, dove, grande in (("libvulkan.1.4.363.dylib", f"{P}/lib/libvulkan.1.4.363.dylib", 700_000), ("libvulkan_nouveau.dylib", f"{P}/lib/libvulkan_nouveau.dylib", 20 * MB),
                            ("nvk-icd.json", "/usr/local/share/vulkan/icd.d/anathema_nvk_icd.x86_64.json", 200), ("lic-loader.txt", f"{P}/LICENSES/Vulkan-Loader-LICENSE.txt", 11_000),
                            ("lic-mesa.rst", f"{P}/LICENSES/mesa-license.rst", 5_000), ("lic-llvm.txt", f"{X}/Resources/LICENSES/LLVM-LICENSE.TXT", 15_000),
                            ("lic-spirv.txt", f"{X}/Resources/LICENSES/SPIRV-Headers-LICENSE", 1_500), ("Info.plist", f"{X}/Info.plist", 800),
                            ("libanametal.dylib", f"{X}/Frameworks/libanametal.dylib", 60 * MB), ("AnathemaMetal", f"{X}/MacOS/AnathemaMetal", 60_000)):
        (me / "files" / n).write_bytes(misto(grande))
        sums.append(f"{sha(me / 'files' / n)}  files/{n} {dove}\n")
    (me / "sums").write_text("".join(sums))
    for n in ("mtldevs", "mtltest", "rttest"):
        (me / "bin" / n).write_bytes(misto(90_000))
    (me / "cases.tgz").write_bytes(misto(50_000))
    for n, da in (("i", "install.sh"), ("m", "run.sh")):
        (me / n).write_bytes((Path(sys.argv[2]) / da).read_bytes())
    (me / "SHA256").write_text("".join(f"{sha(f)}  ./{f.relative_to(me).as_posix()}\n" for f in sorted(me.rglob("*")) if f.is_file()))
for i in range(300):
    (mac / f"private/var/db/riempi{i:03d}").write_bytes(R.randbytes(700 * (i % 9 + 1)))
b = (W / "pacchetto.run").stat().st_size
print("pacchetto finto:", b, "byte")
(W / "finti.json").write_text(json.dumps({
    "pacchetto": ["NVIDIA-Linux-x86_64-620.70.06.run", b, sha(W / "pacchetto.run")], "licenza": hashlib.sha256(lic).hexdigest(),
    "firmware": {k: [len(v), hashlib.sha256(v).hexdigest()] for k, v in fw.items()}}))
(W / "manifesto.json").write_text(json.dumps({
    "formato": 1, "anathema": ANATHEMA, "uuid": UUID, "gpt": GPT, "stabili": [sha(W / "xkc.bin")],
    "collezione": {"file": "xkc-nvclean.bin", "byte": (W / "xkc-nvclean.bin").stat().st_size, "sha256": sha(W / "xkc-nvclean.bin")}}))
(W / "xargs.txt").write_text(f"-v keepsyms=1 debug=0x14e cpus=1 rd=uuid boot-uuid={UUID} serial=3 anxlog=1")
(W / "hackmate-installato.json").write_text(json.dumps({"formato": 1, "anathema": {"commit": ANATHEMA}}))
