"""G2: copia adattata di tools/ricerca-latitude/e5/servizio-input.py (E5). In più scrive lo stato che i driver d'input
del main di Anathema lasciano nel registro («AnathemaI2CHID state», «AnathemaPS2 state», «AnathemaAMDGPIO state») e i
nodi ACPI del controller I2C in modo ACPI (I2C0, INT344x) e del controller GPIO (GPIO, INT344B).
Uso e righe come in E5:
  servizio-input.py radice CARTELLA
      scrive in CARTELLA (percorsi come nel disco di macOS) lo script e due servizi di launchd che all'avvio mandano
      sulla console (quindi sulla seriale di QEMU) righe «HMLINPUT ...»: i dispositivi HID nel registro di IOKit, il
      piano ACPI di Anathema (il touchpad TPD0), i dispositivi PCI con o senza «acpi-path», e ogni 3 secondi il tempo
      dall'ultimo evento di input (HIDIdleTime), per vedere se gli eventi mandati da QEMU arrivano.
  servizio-input.py rapporto SERIAL.LOG FASI.TXT
      per ogni fase di invia.py (tastiera USB, touchpad I2C, tavoletta USB) dice se in quella finestra HIDIdleTime è
      tornato vicino a zero, cioè se macOS ha ricevuto l'evento.
"""
import os
import plistlib
import re
import sys

CARTELLA = "usr/local/hml-input"

SCRIPT = r"""#!/bin/sh
# HackMate, ricerca G2: input con i driver del main di Anathema (tools/ricerca-anathema-nuovo/g2/servizio-g2.py).
exec >/dev/console 2>&1
p() { while IFS= read -r l; do echo "HMLINPUT $1 $l"; done; }
I=/usr/sbin/ioreg
echo "HMLINPUT inizio $(/bin/date +%s)"
stato() {
  $I -w0 -r -c IOHIDInterface -l 2>&1 | /usr/bin/grep -E '\+-o|"(Transport|Product|Manufacturer|PrimaryUsagePage|PrimaryUsage|VendorID|ProductID|HIDDefaultBehavior)" =' | p "$1-interfacce"
  $I -w0 -r -c IOHIDInterface -d 2 2>&1 | /usr/bin/grep '+-o' | p "$1-driver"
  $I -w0 -r -c IOHIDDevice -d 1 2>&1 | /usr/bin/grep '+-o' | p "$1-dispositivi"
  /usr/bin/hidutil list 2>&1 | /usr/bin/head -40 | p "$1-hidutil"
}
/bin/sleep 30
stato primo
$I -w0 -p IOACPIPlane 2>&1 | /usr/bin/head -120 | p acpi-piano
$I -w0 -p IOACPIPlane -r -n TPD0 -l 2>&1 | /usr/bin/grep -E '\+-o|"(name|compatible|_HID|_UID|_ADR|IOInterruptSpecifiers|IOInterruptControllers)" =' | p acpi-tpd0
$I -w0 -r -c IOPCIDevice -l 2>&1 | /usr/bin/grep -E '\+-o|"acpi-path" =|"acpi-device" =' | p pci
$I -w0 -r -c AnathemaI2CHID -l 2>&1 | /usr/bin/grep -E '\+-o|"(Transport|Product|VendorID|ProductID|LocationID)" =' | p anathemai2chid
$I -w0 -p IOACPIPlane -r -n I2C0 -l 2>&1 | /usr/bin/grep -E '\+-o|"(name|compatible|_HID|_UID|IOInterruptSpecifiers|AnathemaI2CHID state)" =' | p acpi-i2c0
$I -w0 -p IOACPIPlane -r -n GPIO -l 2>&1 | /usr/bin/grep -E '\+-o|"(name|compatible|_HID|IOInterruptSpecifiers)" =' | p acpi-gpio
$I -l -w0 2>&1 | /usr/bin/grep -E '"Anathema(I2CHID|PS2|AMDGPIO) state" =' | /usr/bin/sort -u | p stato
echo "HMLINPUT pronto $(/bin/date +%s)"
n=0
while [ $n -lt 400 ]; do
  t=$($I -w0 -c IOHIDSystem -d 1 -r 2>/dev/null | /usr/bin/grep -o '"HIDIdleTime" = [0-9]*' | /usr/bin/head -1)
  [ -n "$t" ] || t="(HIDIdleTime non trovato)"
  echo "HMLINPUT inattivo $(/bin/date +%s) $t"
  /bin/sleep 3
  n=$((n + 1))
  # ogni 3 minuti circa i contatori dei driver (rapporti e interrupt), che crescono con gli eventi
  [ $((n % 60)) -eq 0 ] && $I -l -w0 2>&1 | /usr/bin/grep -E '"Anathema(I2CHID|PS2|AMDGPIO) state" =' | /usr/bin/sort -u | p "stato-$n"
done
stato ultimo
$I -l -w0 2>&1 | /usr/bin/grep -E '"Anathema(I2CHID|PS2|AMDGPIO) state" =' | /usr/bin/sort -u | p stato-fine
echo "HMLINPUT fine"
"""


def servizio(etichetta, argomenti):
    return {"Label": etichetta, "ProgramArguments": argomenti, "RunAtLoad": True, "KeepAlive": False,
            "StandardOutPath": "/dev/console", "StandardErrorPath": "/dev/console"}


def radice(argv):
    r, = argv
    c = os.path.join(r, CARTELLA)
    os.makedirs(c, exist_ok=True)
    with open(os.path.join(c, "prova.sh"), "w") as f:
        f.write(SCRIPT)
    os.chmod(os.path.join(c, "prova.sh"), 0o755)
    # come prova-sottotipo-cpu: uno con la shell (tutto), uno con ioreg da solo (se la shell mancasse)
    for base, nome, arg in (
            ("Library/LaunchDaemons", "org.hackmate.input", ["/bin/sh", "/" + CARTELLA + "/prova.sh"]),
            ("System/Library/LaunchDaemons", "org.hackmate.input-ioreg",
             ["/usr/sbin/ioreg", "-w0", "-r", "-c", "IOHIDInterface", "-d", "2"])):
        os.makedirs(os.path.join(r, base), exist_ok=True)
        with open(os.path.join(r, base, nome + ".plist"), "wb") as f:
            plistlib.dump(servizio(nome, arg), f, fmt=plistlib.FMT_XML)
    for d, _, fs in os.walk(r):
        for x in sorted(fs):
            print("   " + os.path.relpath(os.path.join(d, x), r))
    return 0


def rapporto(argv):
    serial, fasi = argv
    punti = []          # (ora del sistema ospite, secondi dall'ultimo evento)
    for riga in open(serial, errors="replace"):
        m = re.search(r"HMLINPUT inattivo (\d+) \"HIDIdleTime\" = (\d+)", riga)
        if m:
            punti.append((int(m.group(1)), int(m.group(2)) / 1e9))
    print("letture di HIDIdleTime: %d" % len(punti))
    if not punti:
        print("nessuna lettura: il servizio non è partito o HIDIdleTime non c'è")
        return 0
    # l'ultimo evento visto da macOS, secondo ogni lettura: ora - inattività (arrotondato al secondo)
    eventi = sorted({round(t - s) for t, s in punti if s < 2.5})
    print("letture con un evento negli ultimi 2,5 s: %d (ore: %s)" % (
        sum(1 for t, s in punti if s < 2.5), " ".join(str(e) for e in eventi[:60])))
    for riga in open(fasi):
        f = riga.split()
        if len(f) < 3 or not f[1].isdigit():
            print("   " + riga.strip())
            continue
        nome, inizio, fine = f[0], int(f[1]), int(f[2])
        dentro = [(t, s) for t, s in punti if inizio - 3 <= t <= fine + 8]
        visti = [t for t, s in dentro if s < 2.5]
        prima = [s for t, s in punti if inizio - 40 <= t < inizio - 3]
        print("   fase %-12s %d-%d: %d letture, %d con un evento recente -> %s (inattività prima: %s s)" % (
            nome, inizio, fine, len(dentro), len(visti), "ARRIVATO" if visti else "non arrivato",
            "%.0f" % min(prima) if prima else "?"))
    return 0


def main():
    cmd, argv = sys.argv[1], sys.argv[2:]
    return {"radice": radice, "rapporto": rapporto}[cmd](argv)


if __name__ == "__main__":
    sys.exit(main())
