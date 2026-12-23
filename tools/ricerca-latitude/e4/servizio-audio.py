"""E4, audio del Latitude 5285 sotto macOS 27/Anathema: prova in QEMU.

  servizio-audio.py radice CARTELLA    prepara i file da mettere nel disco di macOS 27 (apfs-edit put):
                                       /usr/local/hml-audio/prova.sh, /usr/local/hml-audio/tono.wav (un tono di 1000 Hz
                                       fatto qui, non un file di Apple) e /Library/LaunchDaemons/org.hackmate.audio.plist
  servizio-audio.py rapporto SERIALE   righe HMLAUDIO e del driver dalla seriale, in breve
  servizio-audio.py wav USCITA.WAV     cosa è arrivato all'uscita audio di QEMU (-audiodev wav): durata, livello,
                                       frequenza del tono; solo numeri

Il servizio di launchd (come in tools/ricerca-igpu/sottotipo-cpu.py) scrive tutto sulla console, che va sulla seriale:
driver caricati (kextstat), oggetti audio nel registro di IOKit (ioreg), dispositivi visti da Core Audio
(system_profiler SPAudioDataType) e l'esito di afplay sul tono.
"""
import math
import os
import plistlib
import re
import struct
import sys
import wave

CARTELLA = "usr/local/hml-audio"
FREQ = 1000

SCRIPT = r"""#!/bin/sh
# HackMate, ricerca E4: audio sotto macOS 27 (tools/ricerca-latitude/e4/servizio-audio.py). Tutto sulla console.
exec >/dev/console 2>&1
D=/usr/local/hml-audio
p() { while IFS= read -r l; do echo "HMLAUDIO $1 $l"; done; }
# guardia T COMANDO...: lo ferma dopo T secondi, dice quanto è durato e come è uscito
guardia() {
  t=$1; shift; t0=$(date +%s)
  "$@" & pid=$!; i=0
  while kill -0 $pid 2>/dev/null; do
    sleep 1; i=$((i + 1))
    if [ $i -ge $t ]; then kill -9 $pid 2>/dev/null; echo "FERMATO dopo $t s"; break; fi
  done
  wait $pid 2>/dev/null; rc=$?
  echo "uscita $rc dopo $(( $(date +%s) - t0 )) s"
}
echo "HMLAUDIO inizio (pid $$)"
sleep 45
for giro in 1 2 3; do
  echo "HMLAUDIO giro $giro, $(date -u +%H:%M:%S)"
  /usr/sbin/kextstat -l 2>&1 | grep -i -E 'audio|hda|voodoo|lilu|alc' | p kext
  /usr/sbin/ioreg -w0 -p IOService 2>&1 | grep -i -E 'hda|audio|voodoo|alc|lilu' | p ioreg
  /usr/sbin/ioreg -w0 -r -l -c IOAudioEngine 2>&1 | grep -E 'IOAudioEngine(State|Description|NumActiveUserClients|NumSampleFramesPerBuffer)"|IOAudioSampleRate"|IOAudioStreamFormat|IOAudioDeviceName"|"IOClass"' | p motore
  /bin/ps ax -o pid,comm 2>&1 | grep -i -E 'coreaudiod|audio|afplay' | grep -v grep | p processi
  guardia 120 /usr/sbin/system_profiler -detailLevel full SPAudioDataType 2>&1 | p profiler
  # il tono (3 s): la prima volta, in Anathema, afplay ha aspettato quasi due minuti prima di partire
  guardia 240 /usr/bin/afplay -d "$D/tono.wav" 2>&1 | p afplay
  /usr/sbin/ioreg -w0 -r -l -c IOAudioEngine 2>&1 | grep -E 'IOAudioEngineState"|IOAudioEngineNumActiveUserClients"' | p dopo
  sleep 30
done
echo "HMLAUDIO fine"
"""


def servizio():
    return {"Label": "org.hackmate.audio", "ProgramArguments": ["/bin/sh", "/" + CARTELLA + "/prova.sh"],
            "RunAtLoad": True, "KeepAlive": False, "StandardOutPath": "/dev/console", "StandardErrorPath": "/dev/console"}


def tono(path, secondi=3, rate=48000):
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(rate)
        fr = bytearray()
        for i in range(secondi * rate):
            v = int(16000 * math.sin(2 * math.pi * FREQ * i / rate))
            fr += struct.pack("<hh", v, v)
        w.writeframes(bytes(fr))


def radice(argv):
    r, = argv
    c = os.path.join(r, CARTELLA)
    os.makedirs(c, exist_ok=True)
    with open(os.path.join(c, "prova.sh"), "w") as f:
        f.write(SCRIPT)
    os.chmod(os.path.join(c, "prova.sh"), 0o755)
    tono(os.path.join(c, "tono.wav"))
    os.makedirs(os.path.join(r, "Library/LaunchDaemons"), exist_ok=True)
    with open(os.path.join(r, "Library/LaunchDaemons/org.hackmate.audio.plist"), "wb") as f:
        plistlib.dump(servizio(), f, fmt=plistlib.FMT_XML)
    for d, _, fs in os.walk(r):
        for x in sorted(fs):
            print("   " + os.path.relpath(os.path.join(d, x), r))
    return 0


def rapporto(argv):
    s, = argv
    righe = [x.rstrip("\n") for x in open(s, encoding="utf-8", errors="replace")]
    mie = [x[x.index("HMLAUDIO"):] for x in righe if "HMLAUDIO" in x]
    print(f"== righe HMLAUDIO: {len(mie)} (uguali tolte)")
    vista = set()
    for x in mie:
        chiave = re.sub(r"\d+ s$", "", x)
        if x.startswith("HMLAUDIO giro") or chiave not in vista:
            vista.add(chiave)
            print("   " + x[:260])
    drv = [x for x in righe if re.search(r"AnathemaHDA|VoodooHDA|IOAudioHDA|Lilu|AppleALC|hda:|IOAudio", x)]
    print(f"== righe del kernel sui driver audio: {len(drv)} (prime 120, uguali tolte)")
    for x in list(dict.fromkeys(drv))[:120]:
        print("   " + x[:240])
    return 0


def wav(argv):
    f, = argv
    if not os.path.exists(f):
        print("== uscita audio di QEMU: nessun file")
        return 0
    n = os.path.getsize(f)
    # QEMU scrive le grandezze nell'intestazione solo alla fine: se è stato fermato male valgono 0, quindi i campioni si
    # contano dalla grandezza del file (intestazione di 44 byte, come la scrive QEMU)
    d = open(f, "rb").read()
    if len(d) < 44 or d[:4] != b"RIFF":
        print(f"== uscita audio di QEMU: {n} byte, non è un WAV")
        return 0
    ch, rate, bits = struct.unpack_from("<H", d, 22)[0], struct.unpack_from("<I", d, 24)[0], struct.unpack_from("<H", d, 34)[0]
    ch, rate = max(ch, 1), max(rate, 1)
    pcm = d[44:]
    fr = len(pcm) // (ch * 2)
    print(f"== uscita audio di QEMU: {n} byte, {ch} canali, {bits} bit, {rate} Hz, {fr} campioni ({fr / rate:.1f} s)")
    if bits != 16 or fr == 0:
        return 0
    v_all = struct.unpack("<%dh" % (fr * ch), pcm[:fr * ch * 2])[::ch]
    # a pezzi di un secondo: livello massimo e frequenza dagli attraversamenti dello zero (canale sinistro)
    sonori = 0
    picco = 0
    pezzi = []
    for k in range(0, fr, rate):
        v = v_all[k:k + rate]
        m = max((abs(x) for x in v), default=0)
        picco = max(picco, m)
        if m > 300:
            sonori += 1
            z = sum(1 for i in range(1, len(v)) if (v[i - 1] < 0) != (v[i] < 0))
            pezzi.append((k // rate, m, z * rate / (2 * len(v))))
    print(f"   picco {picco} (tono scritto: 16000), secondi con suono: {sonori}")
    for t, m, hz in pezzi[:20]:
        print(f"   al secondo {t}: picco {m}, frequenza circa {hz:.0f} Hz (tono: {FREQ} Hz)")
    return 0


if __name__ == "__main__":
    cmd = {"radice": radice, "rapporto": rapporto, "wav": wav}
    if len(sys.argv) < 2 or sys.argv[1] not in cmd:
        sys.exit(__doc__)
    sys.exit(cmd[sys.argv[1]](sys.argv[2:]))
