#!/usr/bin/env python3
"""Scrive dati.h per HMLProvaVideo: tre fotogrammi 640x480 (immagine di prova «testsrc» di ffmpeg, nessun file Apple)
in H.264 (main, x264) e in HEVC (main, x265), divisi in insiemi di parametri e fotogrammi con la lunghezza di 4 byte
davanti (come vogliono CoreMedia e VideoToolbox), più la somma dei campioni di luminanza del primo fotogramma decodificato
da ffmpeg (per vedere se la decodifica di macOS dà gli stessi punti).

    genera-dati.py USCITA.h        (serve ffmpeg con libx264 e libx265)
"""
import os
import subprocess
import sys
import tempfile

L, A = 640, 480


def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *args], check=True)


def nal_annexb(d):
    """le unità NAL di un flusso Annex B (senza i codici d'inizio)"""
    pos, out = [], []
    i = 0
    while i + 3 <= len(d):
        if d[i:i + 3] == b"\0\0\1":
            pos.append(i + 3)
            i += 3
        else:
            i += 1
    for k, p in enumerate(pos):
        fine = pos[k + 1] - 3 if k + 1 < len(pos) else len(d)
        nal = d[p:fine]
        while nal.endswith(b"\0"):
            nal = nal[:-1]
        out.append(nal)
    return out


def carray(nome, b):
    righe = [", ".join(f"0x{x:02x}" for x in b[i:i + 16]) for i in range(0, len(b), 16)]
    return f"static const unsigned char {nome}[{len(b)}] = {{\n\t" + ",\n\t".join(righe) + "\n};\n"


def main():
    out, = sys.argv[1:]
    t = tempfile.mkdtemp()
    src = ["-f", "lavfi", "-i", f"testsrc=size={L}x{A}:rate=30", "-frames:v", "3", "-pix_fmt", "yuv420p"]
    ffmpeg(*src, "-c:v", "libx264", "-profile:v", "main", "-bf", "0", "-qp", "42",
           "-x264-params", "aud=0:sliced-threads=0:threads=1", "-bsf:v", "filter_units=remove_types=6", f"{t}/v.264")
    ffmpeg(*src, "-c:v", "libx265", "-profile:v", "main", "-x265-params",
           "qp=42:bframes=0:info=0:frame-threads=1:pools=1:log-level=error",
           "-bsf:v", "filter_units=remove_types=39", f"{t}/v.265")
    testo = ["/* Generato da genera-dati.py: immagine di prova di ffmpeg (testsrc), nessun file Apple. */\n",
             f"#define LARGHEZZA {L}\n#define ALTEZZA {A}\n"]
    for cod, est, ps_tipi, tipo in (("h264", "264", (7, 8), lambda n: n[0] & 0x1F),
                                    ("hevc", "265", (32, 33, 34), lambda n: (n[0] >> 1) & 0x3F)):
        nals = nal_annexb(open(f"{t}/v.{est}", "rb").read())
        ps = {k: None for k in ps_tipi}
        fot = []
        for n in nals:
            ty = tipo(n)
            if ty in ps:
                ps[ty] = ps[ty] or n
            elif (cod == "h264" and ty in (1, 5)) or (cod == "hevc" and ty < 32):
                fot.append(len(n).to_bytes(4, "big") + n)
        for k, n in ps.items():
            testo.append(carray(f"{cod}_ps{k}", n))
        for i, f in enumerate(fot):
            testo.append(carray(f"{cod}_f{i}", f))
        testo.append(f"#define {cod.upper()}_FOTOGRAMMI {len(fot)}\n")
        testo.append(f"static const unsigned char *const {cod}_f[] = {{ " + ", ".join(f"{cod}_f{i}" for i in range(len(fot))) + " };\n")
        testo.append(f"static const unsigned long {cod}_fl[] = {{ " + ", ".join(str(len(f)) for f in fot) + " };\n")
        # somma della luminanza del primo fotogramma, decodificato da ffmpeg
        ffmpeg("-i", f"{t}/v.{est}", "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "yuv420p", f"{t}/{cod}.yuv")
        y = open(f"{t}/{cod}.yuv", "rb").read()[:L * A]
        testo.append(f"#define {cod.upper()}_SOMMA_Y {sum(y)}UL\n#define {cod.upper()}_SOMMA_RIGA0 {sum(y[:L])}UL\n")
    open(out, "w").write("".join(testo))
    print(f"{out}: {os.path.getsize(out)} byte")


if __name__ == "__main__":
    sys.exit(main())
