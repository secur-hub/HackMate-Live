#!/usr/bin/env python3
"""A34 (sessione A): PC fisso Skylake (i7-6700K, chipset Z170/H170) sotto macOS 27 con Anathema, tutto tranne la grafica.

    desktop.py radice CARTELLA
        scrive in CARTELLA (percorsi come nel disco di macOS) un servizio di launchd che dopo l'avvio manda sulla console
        (quindi sulla seriale) cosa vede macOS: processore e orologio, energia, porte e dispositivi USB, dischi (NVMe,
        SATA, USB) con una prova di scrittura sui due dischi vuoti di prova, rete per ogni interfaccia (DHCP, ping,
        scaricamento dal server della macchina di GitHub, siti web), audio (driver, Core Audio, due toni con afplay: il
        primo sull'uscita di linea, il secondo dopo che la macchina di GitHub ha «infilato» le cuffie). Ogni riga comincia
        con HMLDESK. Gli indirizzi MAC e i numeri di serie non vengono stampati. I toni (1000 Hz e 440 Hz) li fa questo
        programma: nessun file di Apple.
    desktop.py rapporto SERIALE
        le righe HMLDESK della seriale senza doppioni, poi le righe del caricatore e dei driver che interessano.
    desktop.py wav FILE...
        cosa è arrivato alle uscite audio di QEMU (audiodev wav a 16 bit, o le prese del codec a 32 bit float): durata,
        livello e frequenza a pezzi di un secondo. Solo numeri.
"""
import math
import os
import plistlib
import re
import struct
import sys
import wave

CARTELLA = "usr/local/hml-desk"
ETICHETTA = "org.hackmate.desktop-a34"

SCRIPT = r"""#!/bin/sh
# HackMate, ricerca A34: PC fisso Skylake sotto macOS 27 (tools/ricerca-desktop/a34/desktop.py). Tutto sulla console.
exec >/dev/console 2>&1
D=/usr/local/hml-desk
p() { while IFS= read -r l; do echo "HMLDESK $1 $l"; done; }
senza_mac() { grep -v -E '(ether |Ethernet Address|lladdr|IOMACAddress|Serial Number|SerialNumber|kUSBSerialNumberString|iSerialNumber|"IOPlatformUUID"|Volume UUID|Disk / Partition UUID)' ; }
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
rete() {
  /usr/sbin/networksetup -listallhardwareports 2>&1 | senza_mac | p porte
  /usr/sbin/ioreg -w0 -l -r -c IONetworkController 2>&1 | grep -E '"(IOClass|IOLinkSpeed|IOLinkStatus|IOActiveMedium|IOVendor|IOModel|IOPCIPrimaryMatch)"|\+-o' | senza_mac | cut -c1-160 | p netctl
  /usr/sbin/ioreg -w0 -l -r -c IOEthernetInterface 2>&1 | grep -E '"(BSD Name|IOInterfaceName|IOInterfaceUnit)"|\+-o' | cut -c1-160 | p netif
  for i in $(/sbin/ifconfig -l); do
    case $i in en*) ;; *) continue ;; esac
    a=$(/usr/sbin/ipconfig getifaddr "$i" 2>/dev/null)
    echo "$i: indirizzo ${a:-nessuno}; $(/sbin/ifconfig "$i" 2>/dev/null | grep -E 'status|media' | tr '\n' ' ')" | p if
    [ -n "$a" ] || continue
    g=$(echo "$a" | sed 's/\.[0-9]*$/.2/')
    echo "$(/sbin/ping -c 3 -t 6 -b "$i" "$g" 2>&1 | tail -2 | tr '\n' ' ')" | p "ping $i"
    out=$(/usr/bin/curl -sS --max-time 90 --interface "$i" -o /tmp/hmldesk.bin -w '%{http_code} %{size_download} %{speed_download} %{time_total}' "http://$g:8080/prova16" 2>&1)
    echo "host: $out sha256 $(/usr/bin/shasum -a 256 /tmp/hmldesk.bin 2>/dev/null | cut -c1-16)" | p "scarica $i"
    rm -f /tmp/hmldesk.bin
    for u in https://github.com/ http://example.com/; do
      out=$(/usr/bin/curl -sS --max-time 30 --interface "$i" -o /dev/null -w '%{http_code} %{remote_ip} %{time_total}' "$u" 2>&1)
      echo "$u $out" | p "web $i"
    done
  done
  /usr/sbin/netstat -i -n 2>&1 | grep -E '^en' | awk '{print $1, $2, "Ipkts", $(NF-4), "Ierrs", $(NF-3), "Opkts", $(NF-2), "Oerrs", $(NF-1)}' | p netstat
}
audio() {   # $1 = file del tono, $2 = nome della prova
  /usr/sbin/ioreg -w0 -r -l -c IOAudioEngine 2>&1 | grep -E 'IOAudioEngine(State|Description|NumActiveUserClients)"|IOAudioDeviceName"|IOAudioStreamFormat"|"IOClass"' | cut -c1-200 | p "motore $2"
  /usr/sbin/ioreg -w0 -r -l -c IOAudioSelectorControl 2>&1 | grep -E 'IOAudioSelectorControlSelection"|IOAudioControlSubType"' | cut -c1-200 | p "selettore $2"
  guardia 240 /usr/bin/afplay -d "$1" 2>&1 | p "afplay $2"
}
echo "HMLDESK inizio (pid $$, $(date -u +%H:%M:%S))"
sleep 60
echo "HMLDESK passo processore"
/usr/sbin/sysctl hw.ncpu hw.activecpu hw.physicalcpu hw.logicalcpu hw.memsize machdep.cpu.brand_string machdep.cpu.family machdep.cpu.model machdep.cpu.stepping machdep.cpu.core_count machdep.cpu.thread_count machdep.tsc.frequency hw.cpufrequency hw.cpufrequency_max hw.busfrequency machdep.xcpm.mode kern.hibernatemode kern.bootargs 2>&1 | p cpu
/usr/sbin/sysctl -a 2>/dev/null | grep -E '^machdep\.(xcpm|tsc)\.' | head -40 | p cpu
/usr/bin/pmset -g 2>&1 | p pmset
/usr/bin/pmset -g assertions 2>&1 | grep -E 'PreventSystemSleep|PreventUserIdleSystemSleep|Display|Sleep preventers|pid' | head -20 | p pmset
/usr/sbin/ioreg -w0 -r -c IOPMrootDomain -l 2>&1 | grep -E '"(SleepSupported|IOSleepSupported|System Capabilities|SleepWakeUUID|Supported Features)"' | cut -c1-200 | p energia
/usr/sbin/ioreg -w0 -p IOService 2>&1 | grep -E 'AnathemaCPU|AppleACPICPU|X86PlatformPlugin|AnathemaACPIPlatform|AnathemaPlatform|AppleSMC|AppleRTC|AppleHPET' | sed 's/<class.*//' | awk '!s[$0]++' | head -20 | p piattaforma
echo "HMLDESK passo rete 1"
rete
echo "HMLDESK passo usb"
/usr/sbin/ioreg -w0 -p IOService -l -r -c AppleUSBXHCI 2>&1 | grep -E '\+-o|"(locationID|port|UsbConnector|usb-port-number|usb-port-location|kUSBSleepPortCurrentLimit|Max Ports|IOPCIPrimaryMatch)"' | sed 's/<class[^>]*>//' | cut -c1-160 | p porte-usb
/usr/sbin/ioreg -w0 -p IOUSB -l 2>&1 | grep -E '\+-o|"(USB Product Name|locationID|PortNum|Device Speed|idVendor|idProduct)"' | senza_mac | sed 's/<class[^>]*>//' | cut -c1-160 | p usb
/usr/sbin/ioreg -w0 -p IOService 2>&1 | grep -i -E 'usbmap|AnathemaUSB' | sed 's/<class.*//' | head -6 | p usbmap
echo "HMLDESK passo dischi"
/usr/sbin/diskutil list 2>&1 | senza_mac | p diskutil
/usr/sbin/ioreg -w0 -p IOService 2>&1 | grep -E 'NVMe|NVMExpress|AHCI|IOAHCIBlockStorage|IOBlockStorageDriver|IOUSBMassStorage' | sed 's/<class.*//' | awk '!s[$0]++' | head -30 | p storage
radice=$(/bin/df / | awk 'NR==2{print $1}' | sed -E 's#/dev/(disk[0-9]+).*#\1#')
echo "disco di sistema: $radice ($(/bin/df / | awk 'NR==2{print $1}'))" | p dischi
for d in $(/usr/sbin/diskutil list 2>/dev/null | awk '/^\/dev\/disk[0-9]+ \(.*physical\)/{sub("/dev/","",$1); print $1}'); do
  inf=$(/usr/sbin/diskutil info "$d" 2>/dev/null)
  nome=$(echo "$inf" | sed -n 's/^ *Device \/ Media Name: *//p')
  prot=$(echo "$inf" | sed -n 's/^ *Protocol: *//p')
  ssd=$(echo "$inf" | sed -n 's/^ *Solid State: *//p')
  loc=$(echo "$inf" | sed -n 's/^ *Device Location: *//p')
  byte=$(echo "$inf" | sed -n 's/^ *Disk Size: .*(\([0-9]*\) Bytes).*/\1/p')
  echo "$d: \"$nome\", protocollo $prot, posto $loc, SSD $ssd, $byte byte" | p dischi
  [ "$d" = "$radice" ] && continue
  case "$byte" in ''|*[!0-9]*) continue ;; esac
  # solo i due dischi vuoti della prova (NVMe 2 GiB, SATA 3 GiB), mai quello di sistema né la chiavetta dei dati
  [ "$byte" -ge 2000000000 ] && [ "$byte" -le 3300000000 ] || continue
  t=$(echo "$prot" | tr -cd 'A-Za-z' | cut -c1-6 | tr a-z A-Z)
  echo "prova di scrittura su $d ($prot)" | p "scrivi $d"
  guardia 180 /usr/sbin/diskutil eraseDisk APFS "HML$t" GPT "$d" 2>&1 | tail -4 | p "scrivi $d"
  m=$(/usr/sbin/diskutil info "HML$t" 2>/dev/null | sed -n 's/^ *Mount Point: *//p')
  [ -n "$m" ] || { echo "nessun volume montato" | p "scrivi $d"; continue; }
  t0=$(date +%s)
  /bin/dd if=/dev/urandom of="$m/prova.bin" bs=1048576 count=256 2>&1 | tail -1 | p "scrivi $d"
  /bin/sync
  a=$(/usr/bin/shasum -a 256 "$m/prova.bin" | cut -c1-16)
  /usr/sbin/diskutil unmount "$m" 2>&1 | p "scrivi $d"; /usr/sbin/diskutil mount "HML$t" 2>&1 | p "scrivi $d"
  m=$(/usr/sbin/diskutil info "HML$t" 2>/dev/null | sed -n 's/^ *Mount Point: *//p')
  b=$(/usr/bin/shasum -a 256 "$m/prova.bin" 2>/dev/null | cut -c1-16)
  echo "256 MiB scritti e riletti dopo lo smontaggio in $(( $(date +%s) - t0 )) s: $( [ -n "$a" ] && [ "$a" = "$b" ] && echo UGUALI || echo "DIVERSI ($a / $b)")" | p "scrivi $d"
  /bin/dd if=/dev/r$d of=/dev/null bs=1048576 count=512 2>&1 | tail -1 | p "leggi $d"
done
echo "HMLDESK passo audio"
/usr/sbin/kextstat -l 2>&1 | grep -i -E 'audio|hda' | awk '{print $6, $7}' | p kext
/usr/sbin/ioreg -w0 -p IOService 2>&1 | grep -i -E 'hda|audio' | sed 's/<class.*//' | awk '!s[$0]++' | head -20 | p ioreg
guardia 150 /usr/sbin/system_profiler -detailLevel full SPAudioDataType 2>&1 | p profiler
audio "$D/tono1000.wav" linea
echo "HMLDESK cuffie-ora: infilare le cuffie (presa davanti)"
sleep 45
audio "$D/tono440.wav" cuffie
echo "HMLDESK passo rete 2"
rete
echo "HMLDESK passo processore 2"
/usr/sbin/sysctl hw.activecpu machdep.tsc.frequency kern.boottime 2>&1 | p cpu
/bin/date -u +%s | p orologio
echo "HMLDESK fine"
"""


def tono(path, freq, secondi=4, rate=48000):
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(rate)
        fr = bytearray()
        for i in range(secondi * rate):
            v = int(16000 * math.sin(2 * math.pi * freq * i / rate))
            fr += struct.pack("<hh", v, v)
        w.writeframes(bytes(fr))


def radice(argv):
    r, = argv
    c = os.path.join(r, CARTELLA)
    os.makedirs(c, exist_ok=True)
    with open(os.path.join(c, "prova.sh"), "w") as f:
        f.write(SCRIPT)
    os.chmod(os.path.join(c, "prova.sh"), 0o755)
    tono(os.path.join(c, "tono1000.wav"), 1000)
    tono(os.path.join(c, "tono440.wav"), 440)
    os.makedirs(os.path.join(r, "Library/LaunchDaemons"), exist_ok=True)
    with open(os.path.join(r, "Library/LaunchDaemons", ETICHETTA + ".plist"), "wb") as f:
        plistlib.dump({"Label": ETICHETTA, "ProgramArguments": ["/bin/sh", "/" + CARTELLA + "/prova.sh"],
                       "RunAtLoad": True, "KeepAlive": False,
                       "StandardOutPath": "/dev/console", "StandardErrorPath": "/dev/console"}, f, fmt=plistlib.FMT_XML)
    for d, _, fs in os.walk(r):
        for x in sorted(fs):
            print("   " + os.path.relpath(os.path.join(d, x), r))
    return 0


# righe del caricatore e dei driver da mostrare (oltre alle HMLDESK)
DRIVER = re.compile(r"usb map|xhci|AnathemaUSBMap|createPort|ports limit|Still waiting for root|AnathemaEM|AnathemaALC|"
                    r"AnathemaRE\b|AnathemaRE:|AnathemaHDA|em\d: |alc\d: |re\d: |IONVMe|AppleNVMe|NVMe|AppleAHCI|"
                    r"AppleIntelPchSeriesAHCI|IOAHCI|DMA memory|firmware has _S3|no _S3|tsc|TSC|FSB|cpus=|"
                    r"Unsynchronized|Non-monotonic")


def rapporto(argv):
    s, = argv
    righe = [x.rstrip("\n") for x in open(s, encoding="utf-8", errors="replace")]
    mie = [x[x.index("HMLDESK"):] for x in righe if "HMLDESK" in x]
    vista = set()
    print(f"== righe HMLDESK: {len(mie)} (uguali tolte)")
    for x in mie:
        chiave = re.sub(r"\d+ s$", "", x)
        if x.startswith("HMLDESK passo") or chiave not in vista:
            vista.add(chiave)
            print("   " + x[:260])
    drv = [x for x in righe if "HMLDESK" not in x and DRIVER.search(x)]
    drv = list(dict.fromkeys(re.sub(r"\s+", " ", x).strip() for x in drv))
    print(f"== righe del caricatore e dei driver (USB, rete, dischi, audio, orologio): {len(drv)} diverse, le prime 220")
    for x in drv[:220]:
        print("   " + x[:240])
    return 0


def apri_wav(fh):
    """(formato, canali, frequenza, byte per campione, inizio dei dati) o None; legge solo l'intestazione."""
    d = fh.read(4096)
    if len(d) < 44 or d[:4] != b"RIFF" or d[8:12] != b"WAVE":
        return None
    p, fmt, ch, rate, bits = 12, 1, 2, 48000, 16
    while p + 8 <= len(d):
        cid, n = d[p:p + 4], struct.unpack_from("<I", d, p + 4)[0]
        if cid == b"fmt ":
            fmt, ch, rate = struct.unpack_from("<HHI", d, p + 8)
            bits = struct.unpack_from("<H", d, p + 22)[0]
            if fmt == 0xFFFE and n >= 26:
                fmt = struct.unpack_from("<H", d, p + 32)[0]
        elif cid == b"data":
            # QEMU scrive la grandezza solo alla fine: si legge fino alla fine del file in ogni caso
            return fmt, max(ch, 1), max(rate, 1), bits // 8, p + 8
        p += 8 + n + (n & 1)
    return None


def secondi_wav(fh, fmt, ch, rate, larg):
    """un secondo alla volta: campioni del canale sinistro come float in -1..1 (il file può essere grande)."""
    passo = ch * larg
    while True:
        blocco = fh.read(rate * passo)
        n = len(blocco) // passo
        if n == 0:
            return
        if fmt == 3 and larg == 4:
            v = struct.unpack("<%df" % (n * ch), blocco[:n * passo])[::ch]
        elif larg == 2:
            v = [x / 32768 for x in struct.unpack("<%dh" % (n * ch), blocco[:n * passo])[::ch]]
        else:
            v = [x / 2147483648 for x in struct.unpack("<%di" % (n * ch), blocco[:n * passo])[::ch]]
        yield v


def wav(argv):
    for f in argv:
        if not os.path.exists(f):
            print(f"== {os.path.basename(f)}: nessun file")
            continue
        with open(f, "rb") as fh:
            r = apri_wav(fh)
            if r is None or r[3] not in (2, 4):
                print(f"== {os.path.basename(f)}: {os.path.getsize(f)} byte, non è un WAV che so leggere")
                continue
            fmt, ch, rate, larg, inizio = r
            fh.seek(inizio)
            sonori, picco, tot = [], 0.0, 0
            for t, pz in enumerate(secondi_wav(fh, fmt, ch, rate, larg)):
                tot += len(pz)
                m = max((abs(x) for x in pz), default=0.0)
                picco = max(picco, m)
                if m > 0.01:
                    z = sum(1 for i in range(1, len(pz)) if (pz[i - 1] < 0) != (pz[i] < 0))
                    sonori.append((t, m, z * rate / (2 * len(pz))))
        print(f"== {os.path.basename(f)}: {os.path.getsize(f)} byte, {ch} canali, {rate} Hz, {tot / rate:.1f} s")
        print(f"   picco {picco:.3f} (tono scritto: 0.488), secondi con suono: {len(sonori)}")
        for t, m, hz in sonori[:16]:
            print(f"   al secondo {t}: picco {m:.3f}, circa {hz:.0f} Hz")
    return 0


def main():
    cmd, argv = sys.argv[1], sys.argv[2:]
    return {"radice": radice, "rapporto": rapporto, "wav": wav}[cmd](argv)


if __name__ == "__main__":
    sys.exit(main())
