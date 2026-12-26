#!/usr/bin/env python3
"""A22: audio via HDMI/DisplayPort con la grafica Intel sotto macOS 27 (driver di Tahoe, simulatore hml-igd con audio=on).

  audio-hdmi.py fb BINARIO...        driver dello schermo Intel (Mach-O x86_64, dal KDK): simboli che parlano di audio,
                                     funzioni che usano i registri audio della grafica (0x65000-0x65FFF) e con quali
                                     numeri, testi sull'audio. Solo nomi e numeri.
  audio-hdmi.py kext CARTELLA...     i kext delle cartelle Extensions con un nome da audio (solo nomi e versioni)
  audio-hdmi.py plist KEXT...        di un kext: identità, librerie che chiede e personalità (chi prende), solo nomi e
                                     numeri; con --c'è CARTELLA... dice se le librerie ci sono (nei KDK)
  audio-hdmi.py radice CARTELLA      i file da mettere nel disco di macOS 27: servizio di launchd che scrive sulla
                                     console driver, registro di IOKit (IOAudioHDA e AppleIntelFramebuffer), dispositivi
                                     di Core Audio e afplay di un tono di 1000 Hz fatto qui
  audio-hdmi.py rapporto SERIALE     righe HMLHDMI e dei driver audio, in breve
  audio-hdmi.py wav USCITA.WAV       cosa è arrivato all'uscita audio di QEMU: durata, livello, frequenza; solo numeri
"""
import math
import os
import plistlib
import re
import shutil
import struct
import subprocess
import sys
import wave

AUDIO_REG = (0x65000, 0x66000)
NOMI_REG = {0x65000: "AUD_CONFIG A", 0x65100: "AUD_CONFIG B", 0x65200: "AUD_CONFIG C", 0x65010: "AUD_MISC_CTRL A",
            0x65028: "AUD_M_CTS_ENABLE A", 0x65050: "AUD_EDID_DATA A", 0x65150: "AUD_EDID_DATA B",
            0x65250: "AUD_EDID_DATA C", 0x6507C: "AUD_PIPE_CONV_CFG", 0x65080: "AUD_DIG_CNVT A",
            0x650B4: "AUD_DIP_ELD_CTRL A", 0x651B4: "AUD_DIP_ELD_CTRL B", 0x652B4: "AUD_DIP_ELD_CTRL C",
            0x650C0: "AUD_PIN_ELD_CP_VLD", 0x65F10: "AUD_CHICKENBIT", 0x65900: "AUD_FREQ_CNTRL"}
PAROLA = re.compile(r"[Aa]udio|AUDIO|\bELD|ELD[A-Z_]|Eld[A-Z]|[Hh]da|HDA|[Cc]odec")


# --- fb: il driver dello schermo -------------------------------------------------------------------------------------
def macho(d):
    """(sezioni, simboli) di un Mach-O x86_64 (anche dentro un file «fat»)"""
    if struct.unpack_from(">I", d)[0] == 0xCAFEBABE:
        for k in range(struct.unpack_from(">I", d, 4)[0]):
            cpu, _, off, size, _ = struct.unpack_from(">5I", d, 8 + 20 * k)
            if cpu == 0x01000007:
                return macho(d[off:off + size])
        raise ValueError("nessuna parte x86_64")
    if struct.unpack_from("<II", d) != (0xFEEDFACF, 0x01000007):
        raise ValueError("non è un Mach-O x86_64")
    sezioni, simboli = [], []
    p = 32
    for _ in range(struct.unpack_from("<I", d, 16)[0]):
        cmd, size = struct.unpack_from("<II", d, p)
        if cmd == 0x19:
            for k in range(struct.unpack_from("<I", d, p + 64)[0]):
                s = p + 72 + k * 80
                nome = d[s:s + 16].rstrip(b"\0").decode()
                seg = d[s + 16:s + 32].rstrip(b"\0").decode()
                a, n = struct.unpack_from("<QQ", d, s + 32)
                f, _, _, _, fl = struct.unpack_from("<5I", d, s + 48)
                sezioni.append((seg, nome, a, n, f, fl))
        elif cmd == 0x2:
            so, n, st, _ = struct.unpack_from("<4I", d, p + 8)
            for k in range(n):
                sx, t, sect, _, v = struct.unpack_from("<IBBHQ", d, so + k * 16)
                if t & 0xE0:
                    continue
                e = d.index(b"\0", st + sx)
                simboli.append((v, t & 0x0E == 0x0E and sect != 0, d[st + sx:e].decode(errors="replace")))
        p += size
    return d, sezioni, simboli


def demangle(nomi):
    for prog in ("llvm-cxxfilt", "c++filt"):
        if shutil.which(prog):
            r = subprocess.run([prog], input="\n".join(nomi), capture_output=True, text=True)
            out = r.stdout.splitlines()
            if len(out) == len(nomi):
                return out
    return list(nomi)


def fb(argv):
    import capstone
    from capstone import x86 as X
    global PAROLA
    if argv[:1] == ["--cerca"]:                         # un'altra espressione per i nomi da elencare
        PAROLA = re.compile(argv[1])
        argv = argv[2:]
    for f in argv:
        print(f"== {os.path.basename(f)}")
        try:
            d, sezioni, simboli = macho(open(f, "rb").read())
        except (OSError, ValueError) as e:
            print(f"   non letto: {e}")
            continue
        nomi = demangle([s[2] for s in simboli])
        funz = sorted((v, n) for (v, def_, _), n in zip(simboli, nomi) if def_)
        audio = sorted({n for n in nomi if PAROLA.search(n) and not n.startswith("__ZTV")})
        print(f"   simboli: {len(simboli)}; con «audio», «ELD», «HDA», «codec» nel nome: {len(audio)}")
        for n in audio[:150]:
            print("     " + n[:200])
        # funzioni che usano un numero del blocco audio della grafica (di solito l'indirizzo del registro passato alla
        # funzione che lo legge o lo scrive)
        import bisect
        inizi = [v for v, _ in funz]
        uso = {}
        md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
        md.detail = True
        md.skipdata = True
        for seg, nome, a, n, off, fl in sezioni:
            if not fl & 0x80000400 or not n:
                continue
            for i in md.disasm(d[off:off + n], a):
                try:
                    ops = i.operands
                except capstone.CsError:                     # dati in mezzo al codice
                    continue
                for o in ops:
                    v = o.imm if o.type == X.X86_OP_IMM else o.mem.disp if o.type == X.X86_OP_MEM else None
                    if v is not None and AUDIO_REG[0] <= v < AUDIO_REG[1]:
                        k = bisect.bisect_right(inizi, i.address) - 1
                        chi = funz[k][1] if k >= 0 else "?"
                        uso.setdefault(chi, set()).add(v)
        print(f"   funzioni che usano numeri da 0x65000 a 0x65FFF (registri audio della grafica): {len(uso)}")
        for chi in sorted(uso, key=lambda c: min(uso[c])):
            regs = ", ".join(f"{v:#x}" + (f" ({NOMI_REG[v]})" if v in NOMI_REG else "") for v in sorted(uso[chi]))
            print(f"     {chi[:150]}: {regs}")
        testi = set()
        for seg, nome, a, n, off, fl in sezioni:
            if nome in ("__cstring", "__const") and off:
                for m in re.finditer(rb"[\x20-\x7e]{4,}", d[off:off + n]):
                    t = m.group().decode()
                    if PAROLA.search(t):
                        testi.add(t)
        print(f"   testi con «audio», «ELD», «HDA», «codec»: {len(testi)}")
        for t in sorted(testi)[:80]:
            print("     " + t[:160])
    return 0


def kext(argv):
    for c in argv:
        print(f"== {c}")
        trovati = []
        for root, dirs, _ in os.walk(c):
            for x in list(dirs):
                if x.endswith(".kext"):
                    if re.search(r"audio|hda|alc|gfx", x, re.I):
                        info = os.path.join(root, x, "Contents", "Info.plist")
                        ver = "?"
                        try:
                            ver = plistlib.load(open(info, "rb")).get("CFBundleVersion", "?")
                        except Exception:
                            pass
                        trovati.append(f"{os.path.relpath(os.path.join(root, x), c)} {ver}")
        for t in sorted(trovati):
            print("   " + t)
        if not trovati:
            print("   nessuno")
    return 0


def plist(argv):
    kexts, dove = [], []
    lista = kexts
    for a in argv:
        if a == "--c'è":
            lista = dove
        else:
            lista.append(a)
    noti = {}
    for c in dove:
        for root, dirs, _ in os.walk(c):
            for x in dirs:
                if x.endswith(".kext"):
                    try:
                        i = plistlib.load(open(os.path.join(root, x, "Contents", "Info.plist"), "rb"))
                        noti.setdefault(i.get("CFBundleIdentifier"), []).append(f"{os.path.basename(c.rstrip('/'))}")
                    except Exception:
                        pass
    for k in kexts:
        print(f"== {os.path.basename(k)}")
        try:
            i = plistlib.load(open(os.path.join(k, "Contents", "Info.plist"), "rb"))
        except Exception as e:
            print(f"   Info.plist non letto: {e}")
            continue
        print(f"   {i.get('CFBundleIdentifier')} {i.get('CFBundleVersion')}, OSBundleRequired {i.get('OSBundleRequired')}")
        for lib, ver in sorted((i.get("OSBundleLibraries") or {}).items()):
            c = "" if not dove else (" (c'è)" if lib in noti or lib.startswith("com.apple.kpi.") else " (MANCA)")
            print(f"   libreria {lib} {ver}{c}")
        for nome, p in sorted((i.get("IOKitPersonalities") or {}).items()):
            chiavi = {x: p[x] for x in ("IOClass", "IOProviderClass", "IOPCIMatch", "IOPCIPrimaryMatch", "IOPCIClassMatch",
                                        "IONameMatch", "IOPropertyMatch", "IOProbeScore", "IOMatchCategory") if x in p}
            print(f"   personalità {nome}: {chiavi}"[:400])
            altre = {x: v for x, v in p.items() if x not in chiavi and x != "CFBundleIdentifier"}
            for x, v in sorted(altre.items()):
                print(f"     {x} = {v!r}"[:300])
    return 0


# --- radice: il servizio di prova dentro macOS -------------------------------------------------------------------------
CARTELLA = "usr/local/hml-hdmi"
FREQ = 1000
SCRIPT = r"""#!/bin/sh
# HackMate, ricerca A22: audio HDMI sotto macOS 27 (tools/ricerca-igpu/audio-hdmi.py). Tutto sulla console.
exec >/dev/console 2>&1
D=/usr/local/hml-hdmi
p() { while IFS= read -r l; do echo "HMLHDMI $1 $l"; done; }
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
echo "HMLHDMI inizio (pid $$)"
sleep 60
for giro in 1 2 3; do
  echo "HMLHDMI giro $giro, $(date -u +%H:%M:%S)"
  /usr/sbin/kextstat -l 2>&1 | grep -i -E 'audio|hda' | p kext
  /usr/sbin/ioreg -w0 -r -l -c IOAudioHDAController 2>&1 | grep -E '"IOAudioHDA(HDMI|HDMIMirrors|IntelHDMI|DisplayAudio|GraphicsWait|DisplayPowerWait|State|ExtraOutputs|LineOutPath|MonitorName)"|"IOAudioHDACodecs"' | cut -c1-600 | p hda
  /usr/sbin/ioreg -w0 -r -l -c AnathemaHDADevice 2>&1 | grep -E '\+-o |"IOAudioDevice(Name|ModelName|ShortName)"|"IOAudioEngine(Description|State)"|"IOAudioSelectorControlSelectionValue' | cut -c1-300 | p anathemahda
  /usr/sbin/ioreg -w0 -r -l -c AppleGFXHDAController 2>&1 | grep -E '\+-o |"[A-Za-z0-9_ -]*" = ' | grep -v -E '"IOPowerManagement"|"IOGeneralInterest"' | head -60 | cut -c1-300 | p gfxhda
  /usr/sbin/ioreg -w0 -r -l -c AppleIntelFramebuffer 2>&1 | grep -E '\+-o AppleIntelFramebuffer|"audio-codec-info"|"connector-type"|"av-signal-type"|"IOFBCurrentPixelCount"|"hda-gfx"|"AAPL,ig-platform-id"|"IOFBAVSignalType"|"display-' | cut -c1-300 | p fb
  [ $giro = 1 ] && /usr/sbin/ioreg -w0 -r -l -c IOPCIDevice 2>&1 | grep -E '\+-o |"(vendor-id|device-id|class-code)" = <' | cut -c1-200 | p pci
  /usr/sbin/ioreg -w0 -r -l -c IOAudioEngine 2>&1 | grep -E 'IOAudioEngine(State|Description|NumActiveUserClients)"|IOAudioSampleRate"|"IOClass"' | p motore
  guardia 120 /usr/sbin/system_profiler -detailLevel full SPAudioDataType 2>&1 | p profiler
  if [ -x "$D/hml-uscita" ]; then
    # H3: il tono su ogni uscita, una per volta (afplay suona sempre sull'uscita in uso)
    "$D/hml-uscita" 2>&1 | p uscite
    for u in $("$D/hml-uscita" 2>/dev/null | awk '/^uscita /{print $2}'); do
      "$D/hml-uscita" "$u" 2>&1 | p uscite
      guardia 240 /usr/bin/afplay -d "$D/tono.wav" 2>&1 | p "afplay-$u"
      sleep 5
    done
  else
    guardia 240 /usr/bin/afplay -d "$D/tono.wav" 2>&1 | p afplay
  fi
  sleep 30
done
echo "HMLHDMI fine"
"""


def tono(path, secondi=3, rate=48000):
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"".join(struct.pack("<hh", v, v) for v in
                               (int(16000 * math.sin(2 * math.pi * FREQ * i / rate)) for i in range(secondi * rate))))


def radice(argv):
    """radice CARTELLA [HML-USCITA]: il servizio di prova; con HML-USCITA (hml-uscita/build.sh) il tono su ogni uscita."""
    r, uscita = argv[0], (argv[1] if len(argv) > 1 else "")
    c = os.path.join(r, CARTELLA)
    os.makedirs(c, exist_ok=True)
    with open(os.path.join(c, "prova.sh"), "w") as f:
        f.write(SCRIPT)
    os.chmod(os.path.join(c, "prova.sh"), 0o755)
    tono(os.path.join(c, "tono.wav"))
    if uscita:
        shutil.copy(uscita, os.path.join(c, "hml-uscita"))
        os.chmod(os.path.join(c, "hml-uscita"), 0o755)
    os.makedirs(os.path.join(r, "Library/LaunchDaemons"), exist_ok=True)
    with open(os.path.join(r, "Library/LaunchDaemons/org.hackmate.hdmi.plist"), "wb") as f:
        plistlib.dump({"Label": "org.hackmate.hdmi", "ProgramArguments": ["/bin/sh", "/" + CARTELLA + "/prova.sh"],
                       "RunAtLoad": True, "KeepAlive": False, "StandardOutPath": "/dev/console",
                       "StandardErrorPath": "/dev/console"}, f, fmt=plistlib.FMT_XML)
    for d, _, fs in os.walk(r):
        for x in sorted(fs):
            print("   " + os.path.relpath(os.path.join(d, x), r))
    return 0


def rapporto(argv):
    s, = argv
    righe = [x.rstrip("\n") for x in open(s, encoding="utf-8", errors="replace")]
    mie = [x[x.index("HMLHDMI"):] for x in righe if "HMLHDMI" in x]
    print(f"== righe HMLHDMI: {len(mie)} (uguali tolte)")
    vista = set()
    for x in mie:
        k = re.sub(r"\d+ s$", "", x)
        if x.startswith("HMLHDMI giro") or k not in vista:
            vista.add(k)
            print("   " + x[:400])
    # in che ordine partono driver audio e driver dello schermo (numero di riga della seriale)
    segni = [("IOAudioHDA: primo messaggio", r"IOAudioHDA:"), ("IOAudioHDA: attesa della grafica", r"IOAudioHDA.*graphics wait|GraphicsWait"),
             ("IOAudioHDA: codec letti", r"IOAudioHDA: codec #"), ("IOAudioHDA: uscite decise", r"IOAudioHDA: (no output path|audio engines active|IOAudioHDAHDMI)"),
             ("schermo Intel: primo messaggio", r"AppleIntelFramebuffer|\[IGFB\]|IGFB|AppleIntelKBL|AppleIntelCFL"),
             ("schermo Intel: «[IGPU]»", r"\[IGPU\]"), ("servizio HMLHDMI", r"HMLHDMI inizio")]
    print("== ordine (riga della seriale del primo messaggio)")
    for nome, rx in segni:
        n = next((k + 1 for k, x in enumerate(righe) if re.search(rx, x)), None)
        print(f"   {nome}: {n if n else 'mai'}")
    drv = [x for x in righe if re.search(r"IOAudioHDA|AnathemaHDA|IOAudioFamily|AppleHDA|AppleGFXHDA|HDMI|hda-gfx|audio-codec", x)
           and "HMLHDMI" not in x]
    print(f"== righe del kernel sui driver audio: {len(drv)} (prime 150, uguali tolte)")
    for x in list(dict.fromkeys(drv))[:150]:
        print("   " + x[:300])
    return 0


def wav(argv):
    f, = argv
    if not os.path.exists(f):
        print("== uscita audio di QEMU: nessun file")
        return 0
    d = open(f, "rb").read()
    if len(d) < 44 or d[:4] != b"RIFF":
        print(f"== uscita audio di QEMU: {len(d)} byte, non è un WAV")
        return 0
    ch, rate, bits = struct.unpack_from("<H", d, 22)[0], struct.unpack_from("<I", d, 24)[0], struct.unpack_from("<H", d, 34)[0]
    ch, rate = max(ch, 1), max(rate, 1)
    pcm = d[44:]
    fr = len(pcm) // (ch * 2)
    print(f"== uscita audio di QEMU: {len(d)} byte, {ch} canali, {bits} bit, {rate} Hz, {fr} campioni ({fr / rate:.1f} s)")
    if bits != 16 or not fr:
        return 0
    v_all = struct.unpack("<%dh" % (fr * ch), pcm[:fr * ch * 2])[::ch]
    sonori, picco, pezzi = 0, 0, []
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
    # A25: il tono è intero? Pezzi di suono separati da più di 0,2 s di silenzio; dentro ogni pezzo i buchi (più di 2 ms
    # quasi a zero: un seno di 1000 Hz a 16000 resta sotto 200 per meno di 0,01 ms) e la frequenza contata solo sul suono
    soglia, buco_min, stacco = 200, max(1, rate // 500), rate // 5
    pezzi_t, i, n = [], 0, len(v_all)
    while i < n:
        while i < n and abs(v_all[i]) < soglia:
            i += 1
        if i >= n:
            break
        inizio, ultimo, buchi, zitto, corsa = i, i, [], 0, 0
        while i < n:
            if abs(v_all[i]) >= soglia:
                if corsa >= buco_min:
                    buchi.append(corsa)
                corsa, ultimo = 0, i
            else:
                corsa += 1
                if corsa > stacco:
                    break
            i += 1
        seg = v_all[inizio:ultimo + 1]
        z = sum(1 for k in range(1, len(seg)) if (seg[k - 1] < 0) != (seg[k] < 0))
        dur = len(seg) / rate
        suono = max(dur - sum(buchi) / rate, 1e-9)
        pezzi_t.append((inizio / rate, dur, len(buchi), sum(buchi) * 1000 / rate, z / (2 * suono)))
    for t, dur, nb, ms, hz in pezzi_t[:12]:
        esito = "intero" if nb == 0 and abs(hz - FREQ) < 20 else ("con buchi" if nb else "frequenza diversa")
        print(f"   tono dal secondo {t:.2f}: {dur:.3f} s, {nb} buchi ({ms:.0f} ms in tutto), {hz:.0f} Hz: {esito}")
    return 0


if __name__ == "__main__":
    cmd = {"fb": fb, "kext": kext, "plist": plist, "radice": radice, "rapporto": rapporto, "wav": wav}
    if len(sys.argv) < 2 or sys.argv[1] not in cmd:
        sys.exit(__doc__)
    sys.exit(cmd[sys.argv[1]](sys.argv[2:]))
