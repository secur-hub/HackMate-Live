#!/usr/bin/env python3
"""Ethernet via USB per il Latitude 5285 (E3, sessione E): adattatori USB-C sotto macOS 27 con Anathema.

    rete-usb.py kdk CARTELLA_EXTENSIONS [MAPPA]
        dai kext di macOS 27 (KDK, cartella Extensions) le personalità USB dei driver di rete: chi prende quali
        vendor:product, classi e configurazioni, punteggio, IOMatchDefer (che sotto Anathema va tolto: nessun
        passaggio a DriverKit). Con MAPPA (bundle id, indirizzo, grandezza: mappa di kcbuild) dice anche se il kext è
        nella collezione costruita. Solo nomi e numeri, nessun file di Apple copiato.
    rete-usb.py radice CARTELLA
        scrive in CARTELLA (percorsi come nel disco) un servizio di launchd che dopo l'avvio manda sulla console
        (quindi nel registro seriale) cosa vede macOS: interfacce, porte di rete, albero USB con i driver presi,
        DHCP, DNS e prove di collegamento per ogni interfaccia. Ogni riga comincia con HMLRETE. Gli indirizzi MAC
        non vengono stampati.
    rete-usb.py rapporto SERIALE
        le righe HMLRETE del registro seriale, senza doppioni.
"""
import os
import plistlib
import sys

PROVIDER_USB = ("IOUSBHostDevice", "IOUSBHostInterface", "IOUSBDevice", "IOUSBInterface")
PAROLE = ("cdc", "ethernet", "realtek", "8153", "ncm", "ecm", "asix", "rndis", "ax88", "usbnet", "eem")
CHIAVI = ("idVendor", "idProduct", "idProductArray", "bcdDevice", "bDeviceClass", "bDeviceSubClass", "bDeviceProtocol",
          "bInterfaceClass", "bInterfaceSubClass", "bInterfaceProtocol", "bConfigurationValue", "bInterfaceNumber",
          "IOProbeScore", "IOMatchCategory", "kUSBPreferredConfiguration")


def kext_in(root):
    """(percorso, Info.plist) di ogni kext, compresi i PlugIns."""
    for d, dirs, _ in os.walk(root):
        for x in sorted(dirs):
            if x.endswith(".kext"):
                p = os.path.join(d, x)
                for ip in (os.path.join(p, "Contents", "Info.plist"), os.path.join(p, "Info.plist")):
                    if os.path.isfile(ip):
                        try:
                            yield p, plistlib.load(open(ip, "rb"))
                        except Exception as e:  # plist rovinato: lo si dice e si va avanti
                            print(f"   (plist illeggibile: {p}: {e})")
                        break


def fmt(k, v):
    if k in ("idVendor", "idProduct", "bcdDevice") and isinstance(v, int):
        return f"{k}={v:04x}"
    if k == "idProductArray" and isinstance(v, list):
        return f"{k}=[{','.join('%04x' % x for x in v if isinstance(x, int))}]"
    return f"{k}={v}"


def kdk(argv):
    ext = argv[0]
    nella = set()
    if len(argv) > 1 and os.path.isfile(argv[1]):
        nella = {r.split()[0] for r in open(argv[1]) if r.strip()}
    trovati = 0
    for p, info in sorted(kext_in(ext), key=lambda t: t[1].get("CFBundleIdentifier", "")):
        bid = info.get("CFBundleIdentifier", "?")
        libs = info.get("OSBundleLibraries", {}) or {}
        pers = info.get("IOKitPersonalities", {}) or {}
        rete = "com.apple.iokit.IONetworkingFamily" in libs or any(w in bid.lower() for w in PAROLE)
        usb = [(n, d) for n, d in pers.items() if isinstance(d, dict) and d.get("IOProviderClass") in PROVIDER_USB]
        if not (rete and (usb or any(w in bid.lower() for w in PAROLE))):
            continue
        if "usb" not in bid.lower() and not usb:
            continue
        trovati += 1
        stato = "" if not nella else ("  [nella collezione]" if bid in nella else "  [NON nella collezione]")
        print(f"== {bid} {info.get('CFBundleVersion', '?')} ({os.path.relpath(p, ext)}){stato}")
        print("   librerie: " + ", ".join(f"{k} {v}" for k, v in sorted(libs.items())))
        eseg = info.get("CFBundleExecutable")
        if eseg:
            print(f"   eseguibile: {eseg}")
        for n, d in sorted(usb):
            campi = [fmt(k, d[k]) for k in CHIAVI if k in d]
            extra = []
            if "IOMatchDefer" in d:
                extra.append("IOMatchDefer")
            if "IOPropertyMatch" in d:
                extra.append("IOPropertyMatch=" + str(d["IOPropertyMatch"])[:120])
            print(f"   - {n}: {d.get('IOClass', '?')} su {d.get('IOProviderClass')}: " + " ".join(campi + extra))
        altre = [n for n, d in pers.items() if (n, d) not in usb]
        if altre:
            print("   altre personalità: " + ", ".join(sorted(altre))[:400])
    print(f"== kext USB di rete trovati: {trovati}")
    return 0


SCRIPT = r"""#!/bin/sh
# HackMate, ricerca E3: rete via USB (tools/ricerca-latitude/e3/rete-usb.py). Tutto sulla console, niente MAC.
exec >/dev/console 2>&1
p() { while IFS= read -r l; do echo "HMLRETE $1 $l"; done; }
senza_mac() { grep -v -E '(ether|Ethernet Address|lladdr|IOMACAddress|USB Serial Number|kUSBSerialNumberString|iSerialNumber)' ; }
sleep 60
for giro in 1 2 3 4; do
  echo "HMLRETE inizio giro $giro (pid $$, $(date -u +%H:%M:%S))"
  /sbin/ifconfig -a 2>&1 | senza_mac | p ifconfig
  /usr/sbin/networksetup -listallhardwareports 2>&1 | senza_mac | p porte
  /usr/sbin/scutil --nwi 2>&1 | p nwi
  /usr/sbin/ioreg -w0 -r -c IOUSBHostDevice 2>&1 | grep -v -E 'IOUSBHostHIDDevice|AppleUSBHostHID|IOHIDInterface|IOHIDEvent|IOHIDSystem|AppleUserHIDEventDriver|IOUSBMassStorage|IOSCSI|IOBlockStorage|IOMedia|IOApplePartition|IOGUIDPartition|AppleAPFS|IOStorage' | senza_mac | cut -c1-200 | p usb
  /usr/sbin/ioreg -w0 -l -r -c IOUSBHostDevice 2>&1 | grep -E '"(idVendor|idProduct|bcdDevice|USB Product Name|kUSBCurrentConfiguration|kUSBPreferredConfiguration|Device Speed|bDeviceClass)"' | cut -c1-160 | p usbprop
  /usr/sbin/ioreg -w0 -l -r -c IONetworkController 2>&1 | grep -E '"(IOClass|IOLinkSpeed|IOLinkStatus|IOActiveMedium|IOVendor|IOModel|IOMaxPacketSize|IOProviderClass)"|\+-o' | senza_mac | cut -c1-160 | p netctl
  for i in $(/sbin/ifconfig -l); do
    case $i in en*) ;; *) continue ;; esac
    a=$(/usr/sbin/ipconfig getifaddr "$i" 2>/dev/null)
    echo "$i: indirizzo ${a:-nessuno}; $(/sbin/ifconfig "$i" 2>/dev/null | grep -E 'status|media' | tr '\n' ' ')" | p if
    [ -n "$a" ] || continue
    echo "$(/usr/sbin/ipconfig getpacket "$i" 2>/dev/null | grep -E '^(yiaddr|siaddr|router|domain_name_server|lease_time|server_identifier)' | tr '\n' ' ')" | p "dhcp $i"
    g=$(echo "$a" | sed 's/\.[0-9]*$/.2/')
    echo "$(/sbin/ping -c 3 -t 6 -b "$i" "$g" 2>&1 | tail -2 | tr '\n' ' ')" | p "ping $i"
    out=$(/usr/bin/curl -sS --max-time 60 --interface "$i" -o /tmp/hmlrete.bin -w '%{http_code} %{size_download} %{speed_download} %{time_total}' "http://$g:8080/prova16" 2>&1)
    echo "host: $out sha256 $(/usr/bin/shasum -a 256 /tmp/hmlrete.bin 2>/dev/null | cut -c1-16)" | p "scarica $i"
    rm -f /tmp/hmlrete.bin
    for u in https://github.com/ https://www.apple.com/ http://example.com/; do
      out=$(/usr/bin/curl -sS --max-time 30 --interface "$i" -o /dev/null -w '%{http_code} %{remote_ip} %{time_namelookup} %{time_total}' "$u" 2>&1)
      echo "$u $out" | p "web $i"
    done
  done
  /usr/sbin/scutil --dns 2>&1 | grep -E 'nameserver|if_index|reach' | sort | uniq -c | p dns
  /usr/bin/dscacheutil -q host -a name github.com 2>&1 | grep -E 'ip_address' | head -2 | p dnsq
  /usr/sbin/netstat -rn -f inet 2>&1 | grep -E '^default|^10\.' | head -12 | p rotte
  /usr/sbin/netstat -i -n 2>&1 | grep -E '^en' | awk '{print $1, $2, "Ipkts", $(NF-4), "Ierrs", $(NF-3), "Opkts", $(NF-2), "Oerrs", $(NF-1)}' | p netstat
  sleep 100
done
echo "HMLRETE fine"
"""


def radice(argv):
    r, = argv
    c = os.path.join(r, "usr/local/hml-rete")
    os.makedirs(c, exist_ok=True)
    with open(os.path.join(c, "prova.sh"), "w") as f:
        f.write(SCRIPT)
    os.chmod(os.path.join(c, "prova.sh"), 0o755)
    os.makedirs(os.path.join(r, "Library/LaunchDaemons"), exist_ok=True)
    with open(os.path.join(r, "Library/LaunchDaemons/org.hackmate.rete-usb.plist"), "wb") as f:
        plistlib.dump({"Label": "org.hackmate.rete-usb", "ProgramArguments": ["/bin/sh", "/usr/local/hml-rete/prova.sh"],
                       "RunAtLoad": True, "KeepAlive": False,
                       "StandardOutPath": "/dev/console", "StandardErrorPath": "/dev/console"}, f, fmt=plistlib.FMT_XML)
    for d, _, fs in os.walk(r):
        for x in sorted(fs):
            print("   " + os.path.relpath(os.path.join(d, x), r))
    return 0


def rapporto(argv):
    s, = argv
    vista = set()
    n = 0
    for x in open(s, encoding="utf-8", errors="replace"):
        if "HMLRETE" not in x:
            continue
        x = x[x.index("HMLRETE"):].rstrip()
        n += 1
        if x not in vista:
            vista.add(x)
            print("   " + x[:260])
    print(f"== righe HMLRETE: {n} ({len(vista)} diverse)")
    return 0


def main():
    cmd, argv = sys.argv[1], sys.argv[2:]
    return {"kdk": kdk, "radice": radice, "rapporto": rapporto}[cmd](argv)


sys.exit(main())
