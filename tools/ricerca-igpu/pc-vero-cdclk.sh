#!/bin/sh
# Per la live Linux (proposta, non è nella live): legge sul PC vero, in sola lettura, il CDCLK della grafica Intel
# (l'orologio del motore dello schermo) e la memoria riservata alla grafica dal BIOS. Scrive solo numeri.
#
# Perché: il driver dello schermo di Apple (Kaby Lake e Coffee Lake di Tahoe sotto macOS 27) non alza il CDCLK, tiene
# quello che trova. Un monitor 4K a 60 Hz chiede 594 MHz: con il CDCLK a 450 o 540 MHz macOS lo accende a 30 Hz. Con
# 32 MB riservati l'immagine 4K (31,6 MiB) e quello che chiede la piattaforma non ci stanno insieme.
#
# Uso: sudo sh pc-vero-cdclk.sh            (Skylake, Kaby Lake, Coffee Lake: grafica 0000:00:02.0)
#
# Da dove viene il CDCLK:
#   - registro CDCLK_CTL (0x46000) nella BAR0 della grafica, letto da /sys/bus/pci/devices/0000:00:02.0/resource0 con
#     una mappatura in sola lettura. Se i915 NON è caricato è il valore lasciato dal BIOS (o dal driver UEFI dello
#     schermo). Se i915 è caricato è la frequenza che i915 usa adesso: i915 la cambia quando accende un modo che ne
#     chiede di più (o la rifà se quella del BIOS non è valida), quindi può essere diversa da quella del BIOS;
#   - /sys/kernel/debug/dri/0/i915_cdclk_info (solo con i915 e debugfs): anche questa è la frequenza attuale di i915.
#   Per avere quella del BIOS: avviare la live senza i915 (argomento di avvio modprobe.blacklist=i915) e lanciare questo
#   script prima di caricare i915.
# La memoria riservata: registro GGC (0x50) e BDSM (0x5C) dello spazio PCI della grafica (formula di i915,
# gen9_get_stolen_size), più la riga «Graphics Stolen Memory» di /proc/iomem se c'è.
set -eu
DEV=${HML_DEV:-0000:00:02.0}
D=/sys/bus/pci/devices/$DEV
[ -d "$D" ] || { echo "nessuna grafica in $DEV"; exit 1; }
[ "$(cat "$D/vendor")" = 0x8086 ] || { echo "$DEV non è una grafica Intel (vendor $(cat "$D/vendor"))"; exit 1; }
[ "$(id -u)" = 0 ] || { echo "serve root (sudo): lo spazio PCI oltre i primi 64 byte e la BAR0 sono solo per root"; exit 1; }
drv=$(basename "$(readlink "$D/driver" 2>/dev/null)" 2>/dev/null || true)
echo "grafica: $DEV, 8086:$(cut -c3- "$D/device"), driver: ${drv:-nessuno}"

python3 -I - "$D" "${drv:-}" <<'PYEND'
import mmap, os, struct, sys

d, drv = sys.argv[1], sys.argv[2]
cfg = open(os.path.join(d, "config"), "rb").read()
ggc = struct.unpack_from("<H", cfg, 0x50)[0] if len(cfg) >= 0x52 else None
bdsm = struct.unpack_from("<I", cfg, 0x5C)[0] if len(cfg) >= 0x60 else None
if ggc is None:
    print("memoria riservata: spazio PCI non leggibile")
else:
    gms = (ggc >> 8) & 0xFF                          # Gen8 e successive (gen9_get_stolen_size)
    mb = gms * 32 if gms < 0xF0 else (gms - 0xF0 + 1) * 4
    gtt = {0: 0, 1: 2, 2: 4, 3: 8}[(ggc >> 6) & 3]
    print(f"memoria riservata: GGC 0x{ggc:04x} -> {mb} MB per la grafica (GMS 0x{gms:02x}), {gtt} MB per la GTT")
    if bdsm is not None:
        print(f"memoria riservata: BDSM 0x{bdsm & 0xFFF00000:08x} (inizio)")
try:
    for line in open("/proc/iomem"):
        if "Graphics Stolen Memory" in line:
            a, b = line.split(":")[0].strip().split("-")
            print(f"memoria riservata: /proc/iomem {(int(b, 16) - int(a, 16) + 1) >> 20} MB")
except OSError:
    pass

def decode(ctl, dpll1, lcpll1):
    khz = (ctl & 0x7FF) * 500 + 1000                 # skl_get_cdclk: decimale x 0,5 + 1 MHz
    rate = (dpll1 >> 1) & 7                          # DPLL_CTRL1, DPLL0: 2700/1350/810 -> VCO 8100; 1620/1080/2160 -> 8640
    vco = 8640 if rate in (3, 4, 5) else 8100
    sel = (ctl >> 26) & 3
    print(f"CDCLK_CTL 0x{ctl:08x}: {khz} kHz (selettore {sel}); DPLL0 {'accesa' if lcpll1 >> 31 else 'SPENTA'}, "
          f"VCO {vco} MHz (DPLL_CTRL1 0x{dpll1:08x})")
    top = 675000 if vco == 8100 else 617143
    print(f"4K a 60 Hz (594000 kHz): {'basta' if khz >= 594000 else 'NON basta: macOS 27 accende i 30 Hz, se non lo alza HMLGraficaIntel (hml-cdclk=1)'}; "
          f"il massimo con questa VCO è {top} kHz")
    return khz

regs = {}
try:
    fd = os.open(os.path.join(d, "resource0"), os.O_RDONLY | os.O_SYNC)
    m = mmap.mmap(fd, 0x80000, mmap.MAP_SHARED, mmap.PROT_READ)
    for name, off in (("ctl", 0x46000), ("lcpll1", 0x46010), ("dpll1", 0x6C058)):
        regs[name] = struct.unpack("<I", m[off:off + 4])[0]
    pipes = []
    for p in range(3):
        conf = struct.unpack("<I", m[0x70008 + 0x1000 * p:0x7000C + 0x1000 * p])[0]
        if conf >> 31:
            src = struct.unpack("<I", m[0x6001C + 0x1000 * p:0x60020 + 0x1000 * p])[0]
            pipes.append(f"{'ABC'[p]} {((src >> 16) & 0x1FFF) + 1}x{(src & 0x1FFF) + 1}")
    m.close()
    os.close(fd)
except (OSError, ValueError) as e:
    print(f"BAR0: non leggibile ({e.__class__.__name__}); provo debugfs")
if regs:
    if regs["ctl"] in (0, 0xFFFFFFFF):
        print(f"CDCLK_CTL 0x{regs['ctl']:08x}: lettura non valida (grafica spenta o in risparmio?)")
    else:
        print("fonte: registro 0x46000 " + ("(i915 caricato: frequenza ATTUALE di i915, non per forza quella del BIOS)"
                                           if drv == "i915" else "(i915 non caricato: quella lasciata dal BIOS)"))
        decode(regs["ctl"], regs["dpll1"], regs["lcpll1"])
        print("pipe accese: " + (", ".join(pipes) if pipes else "nessuna"))
info = "/sys/kernel/debug/dri/0/i915_cdclk_info"
try:
    for line in open(info):
        if "cdclk" in line.lower() or "vco" in line.lower() or "voltage" in line.lower():
            print("i915_cdclk_info: " + line.strip())
except OSError:
    if drv == "i915":
        print("i915_cdclk_info: non leggibile (debugfs non montato? mount -t debugfs none /sys/kernel/debug)")
PYEND
