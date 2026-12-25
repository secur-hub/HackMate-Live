#!/bin/bash
# Rifà solo la chiavetta di Anathema (passo 70-stick: caricatore, kernel e insieme dei driver) per una copia già
# costruita, con in più i driver grafici Intel di Tahoe (AppleIntelCFLGraphicsFramebuffer o, per Skylake,
# AppleIntelKBLGraphicsFramebuffer con HMLGraficaIntel; e AppleIntelKBLGraphics).
# Il sistema (il disco con macOS 27) non cambia. Si esegue come root in alpine:3.25, con:
#   /hml       rootfs-overlay/usr/local/lib/hackmate-live/anathema (le nostre patch al codice ufficiale)
#   /ricerca   tools/ricerca-igpu
#   /work/m27  la copia aperta (costruisci-in-alpine.sh importa): stick/stick.img e target_uuid
# LICENZE_APPLE=AGREE: si scaricano i KDK e le intestazioni del kernel dall'SDK di Apple.
# Risultato: /work/m27/stick/stick.img sostituita (la vecchia resta in stick.img.originale) e /work/kcbuild-intel.log.
# HML_AUDIO=ioaudiohda (A22, audio HDMI): prima l'analisi a tavolino dei driver dello schermo di Tahoe sull'audio
# (audio-hdmi.py fb e kext: solo nomi e numeri), poi IOAudioHDA (da /work/terzi, scaricato e controllato dal workflow) e
# IOAudioFamily nella collezione, come in tools/ricerca-latitude/e4/chiavetta-e4.sh. HML_AUDIO=gfxhda: al posto di
# IOAudioHDA, AppleGFXHDA di Tahoe 25G342 (il driver di Apple per l'audio HDMI/DP delle grafiche Intel dei Mac: prende i
# controller 9DC8/A348, 9D71/34C8, 38C8), con IOAudioFamily di macOS 27.
# HML_AUDIO=anathemahda (H2, audio analogico): il driver audio di Anathema (M27_HDA=1: AnathemaHDA e IOAudioFamily);
# HML_HDA_PATCH=FILE in più applica quella correzione ad AnathemaHDA (tools/ricerca-audio/h2, montata in /audio).
set -euo pipefail
REV=${ANATHEMA_REV:?serve ANATHEMA_REV}
[ "${LICENZE_APPLE:-}" = AGREE ] || { echo "serve LICENZE_APPLE=AGREE"; exit 3; }
W=/work/kci
log() { echo "=== [$(date +%H:%M:%S)] $*"; }
mkdir -p "$W"

log "pacchetti"
apk add -q --no-cache bash coreutils util-linux findutils grep sed gawk python3 gcc clang lld llvm git make \
	zstd xz tar mtools dosfstools curl musl-dev openssl-dev pkgconf rustup file >/dev/null

log "Anathema $REV"
if [ ! -d "$W/src/.git" ]; then
	git init -q "$W/src"
	git -C "$W/src" remote add origin https://github.com/summythq/anathema
fi
git -C "$W/src" fetch -q --depth 1 origin "$REV"
git -C "$W/src" -c advice.detachedHead=false checkout -q -f FETCH_HEAD
for pt in /hml/patches/"${REV:0:7}"/*.patch; do
	[ -f "$pt" ] || continue
	git -C "$W/src" apply "$pt" && echo "patch: $(basename "$pt")"
done
if [ -n "${HML_HDA_PATCH:-}" ]; then
	git -C "$W/src" apply "$HML_HDA_PATCH" && echo "patch di AnathemaHDA: $(basename "$HML_HDA_PATCH")"
fi
cd "$W/src"

log "Rust"
command -v cargo >/dev/null || { rustup-init -y --profile minimal --default-toolchain none >/dev/null; }
. "$HOME/.cargo/env"
rustup toolchain install >/dev/null
cargo build -q --release --locked -p anathema-media -p anathema-kc
AM=$W/src/target/release/anathema-media

log "intestazioni del kernel (SDK di Apple)"
[ -d "$W/sdk/MacOSX.sdk" ] || python3 -I tools/m27/kext/fetch_kernel_headers.py --accept-license --dest "$W/sdk"

# il KDK del kernel della copia (builds.conf della versione di Anathema; prima di quel file la beta 26C5056a)
K27=$(sed -n 's/^M27_KDK_BUILD=//p' tools/m27/r273/pipeline/builds.conf 2>/dev/null); K27=${K27:-26C5056a}
log "KDK di macOS 27.3 ($K27) e di Tahoe (25G342)"
for b in $K27 25G342; do
	if [ ! -d "$W/kdk/k_$b/kdk_files/System" ]; then
		"$AM" kdk fetch "$b" --out "$W/kdk" | tail -1
		dmg=$(ls "$W/kdk"/*"_$b.dmg")
		rm -rf "$W/kdk/k_$b/kdk_files"
		"$AM" kdk extract "$dmg" "$W/kdk/k_$b/kdk_files" | tail -1
		rm -f "$dmg"
	fi
done
if [ -n "${HML_AUDIO:-}" ] && [ "$HML_AUDIO" != anathemahda ]; then
	log "audio HDMI: cosa c'è nei KDK e cosa fanno i driver dello schermo di Tahoe (solo nomi e numeri)"
	apk add -q --no-cache py3-capstone llvm >/dev/null || true
	{ python3 -I /ricerca/audio-hdmi.py kext "$W/kdk/k_25G342/kdk_files/System/Library/Extensions" \
		"$W/kdk/k_$K27/kdk_files/System/Library/Extensions"
	  for fbk in AppleIntelCFLGraphicsFramebuffer AppleIntelKBLGraphicsFramebuffer; do
		python3 -I /ricerca/audio-hdmi.py fb "$W/kdk/k_25G342/kdk_files/System/Library/Extensions/$fbk.kext/Contents/MacOS/$fbk"
	  done
	  # AppleGFXHDA c'è nel KDK di Tahoe e non in quello di macOS 27: che cosa prende e che cosa chiede
	  G=$W/kdk/k_25G342/kdk_files/System/Library/Extensions/AppleGFXHDA.kext
	  python3 -I /ricerca/audio-hdmi.py plist "$G" "--c'è" "$W/kdk/k_$K27/kdk_files/System/Library/Extensions" \
		"$W/kdk/k_25G342/kdk_files/System/Library/Extensions"
	  python3 -I /ricerca/audio-hdmi.py fb --cerca 'Intel|AGDC|ELD|Eld|Framebuffer|8086|HDMI|Hdmi|DisplayPort|Codec' "$G/Contents/MacOS/AppleGFXHDA"
	  for fbk in AppleIntelCFLGraphicsFramebuffer AppleIntelKBLGraphicsFramebuffer; do
		python3 -I /ricerca/audio-hdmi.py plist "$W/kdk/k_25G342/kdk_files/System/Library/Extensions/$fbk.kext" | grep -v personalità
	  done; } > /work/audio-statico.txt 2>&1 || true
	echo "analisi a tavolino: $(wc -l < /work/audio-statico.txt) righe in /work/audio-statico.txt"
fi
# HML_MODELLO: cfl (Coffee Lake, i NUC8: driver dello schermo CFL) oppure skl (Skylake, per esempio HD 530: driver
# dello schermo KBL). HML_GRAFICA_INTEL=0 lascia fuori HMLGraficaIntel (prove senza).
MODELLO=${HML_MODELLO:-cfl}
case $MODELLO in
	cfl) FB=AppleIntelCFLGraphicsFramebuffer ;;
	skl) FB=AppleIntelKBLGraphicsFramebuffer ;;
	*) echo "HML_MODELLO sconosciuto: $MODELLO"; exit 3 ;;
esac
rm -rf "$W/intel" && mkdir -p "$W/intel"
for k in $FB AppleIntelKBLGraphics; do
	cp -R "$W/kdk/k_25G342/kdk_files/System/Library/Extensions/$k.kext" "$W/intel/"
done
ROOTS="com.apple.driver.$FB com.apple.driver.AppleIntelKBLGraphics"
# Skylake (driver dello schermo KBL di Tahoe 25G342): piattaforma predefinita 0x59120000 (HD 630 da fisso, tre
# uscite DisplayPort: B busid 5, C busid 4, D busid 6) invece di 0x59160000 (portatile), e l'uscita con la presa HDMI
# della scheda madre dichiarata HDMI (come framebuffer-conN-type 00080000 con OpenCore). Il driver KBL, a differenza
# di quello CFL, gestisce ancora l'HDMI nativa. HML_HDMI: una o più lettere fra B, C e D (BCD = tutte; la live le
# ricava dalla tabella video del BIOS, hwprobe/igpu.py hdmi_outputs), oppure «no». Predefinita: B.
if [ "$MODELLO" = skl ]; then
	python3 -I - "$W/intel/AppleIntelKBLGraphicsFramebuffer.kext/Contents/MacOS/AppleIntelKBLGraphicsFramebuffer" \
		"${HML_IGPU:-59120000}" "${HML_HDMI:-B}" <<'PYEND'
import struct, sys
p, want, ports = sys.argv[1], int(sys.argv[2].strip().removeprefix("0x"), 16), sys.argv[3].upper()
ports = "BCD" if ports in ("TUTTE", "ALL") else ("" if ports == "NO" else ports)
d = bytearray(open(p, "rb").read())
def patch(old, new, what):
    old, new = bytes.fromhex(old), bytes.fromhex(new)
    if d.count(old) != 1:
        sys.exit(f"{what}: istruzione non trovata (driver diverso da Tahoe 25G342?)")
    i = d.find(old)
    d[i:i + len(new)] = new
    print(what)
# getPlatformID: mov eax, 0x59160000 (predefinita senza AAPL,ig-platform-id)
patch("b800001659e960ffffff", "b8" + struct.pack("<I", want).hex() + "e960ffffff",
      f"piattaforma predefinita del driver dello schermo KBL: {want:#010x}")
# 0x59120000: intestazione e tipo di ogni uscita in un mov a 64 bit (tipo 0x400 DisplayPort -> 0x800 HDMI)
conn = {"B": ("48ba0105090000040000488915100b0b00", "48ba0105090000080000488915100b0b00"),
        "C": ("48b80004000087010000488905420b0b00", "48b80008000087010000488905420b0b00"),
        "D": ("48ba03060a0000040000488915fc0a0b00", "48ba03060a0000080000488915fc0a0b00")}
for port in sorted(set(ports)):
    if port not in conn:
        sys.exit(f"uscita sconosciuta: {port} (B, C o D)")
    if port == "D":
        print("attenzione: per l'uscita D il registro è riusato dalla piattaforma che segue 0x59120000 nella tabella")
    patch(*conn[port], f"0x59120000: uscita {port} ora HDMI (0x800)")
open(p, "wb").write(d)
PYEND
fi
# HML_MEMORIA=19,9: per i portatili con solo 32 MB riservati alla grafica (molti Dell), la piattaforma 0x59160000 chiede
# 19 MB di «stolen» e 9 di «fbmem» invece di 34 e 0 (memoria-kbl.py). Vuota: il driver resta com'è.
if [ -n "${HML_MEMORIA:-}" ]; then
	[ "$MODELLO" = skl ] && [ "${HML_IGPU:-}" = 59160000 ] || { echo "HML_MEMORIA vale solo con HML_MODELLO=skl e HML_IGPU=59160000"; exit 3; }
	apk add -q --no-cache py3-capstone >/dev/null
	python3 -I /ricerca/memoria-kbl.py "$W/intel/AppleIntelKBLGraphicsFramebuffer.kext/Contents/MacOS/AppleIntelKBLGraphicsFramebuffer" \
		--stolen "${HML_MEMORIA%,*}" --fbmem "${HML_MEMORIA#*,}" 2>&1 | tee /work/memoria-kbl.txt
fi
# HMLGraficaIntel: per Skylake l'identità Kaby Lake, per i NUC8 il convertitore LSPCON in PCON (HDMI 2.0)
if [ "${HML_GRAFICA_INTEL:-1}" = 1 ]; then
	log "HMLGraficaIntel"
	rm -rf "$W/hmlgi" && cp -R /ricerca/HMLGraficaIntel "$W/hmlgi"
	SDK=$W/sdk/MacOSX.sdk KEXTLD=$W/src/target/release/anathema-kextld bash tools/m27/kext/portable/build.sh "$W/hmlgi"
	cp -R "$W/hmlgi/HMLGraficaIntel.kext" "$W/intel/"
	ROOTS="$ROOTS org.hackmate-live.grafica-intel"
fi
# Pianificatore della grafica: «Host Preemptive» (5) invece del firmware dei Mac (GuC). Senza, il driver vuole il
# firmware e si ferma con «Failed to wake the ME» (panic in IGGuC.cpp, visto nel simulatore). È quello che fa
# WhateverGreen sui PC da macOS 10.15 in poi (kern_igfx.cpp, applyDevelopmentPatches), qui scritto nel driver.
python3 -I - "$W/intel/AppleIntelKBLGraphics.kext/Contents/Info.plist" "${HML_SCHEDULER:-5}" <<'PYEND'
import plistlib, sys
path, sched = sys.argv[1], int(sys.argv[2])
p = plistlib.load(open(path, "rb"))
n = 0
for name, pers in p.get("IOKitPersonalities", {}).items():
    dev = pers.get("Development")
    if isinstance(dev, dict):
        dev["GraphicsSchedulerSelect"] = sched
        n += 1
plistlib.dump(p, open(path, "wb"))
print(f"GraphicsSchedulerSelect = {sched} in {n} personalità di AppleIntelKBLGraphics")
PYEND
# Piattaforma predefinita del driver dello schermo. Il caricatore mette AAPL,ig-platform-id nelle device-properties
# EFI, ma in macOS 27 nessuno le porta più al dispositivo PCI (lo faceva AppleACPIPlatform): il driver non la vede e
# usa la sua predefinita, 0x3EA50000 (getPlatformID: mov eax, 0x3ea50000). La si cambia lì.
if [ -n "${HML_IGPU:-}" ] && [ "$MODELLO" = cfl ]; then
	python3 -I - "$W/intel/AppleIntelCFLGraphicsFramebuffer.kext/Contents/MacOS/AppleIntelCFLGraphicsFramebuffer" "$HML_IGPU" <<'PYEND'
import struct, sys
p, want = sys.argv[1], int(sys.argv[2].strip().removeprefix("0x"), 16)
d = open(p, "rb").read()
old = bytes.fromhex("b80000a53ee960ffffff")
if d.count(old) != 1:
    sys.exit("getPlatformID: valore predefinito non trovato (driver diverso da Tahoe 25G342?)")
new = b"\xb8" + struct.pack("<I", want) + old[5:]
open(p, "wb").write(d.replace(old, new))
print(f"piattaforma predefinita del driver dello schermo: {want:#010x}")
PYEND
fi
# Uscita 1 della piattaforma 0x3EA50004 (busid 5, l'HDMI dei NUC8) come HDMI invece di DisplayPort, come la
# configurazione di mackonsti con OpenCore (framebuffer-con1-type 00080000): con il convertitore LSPCON in modo LS il
# segnale HDMI passa così com'è (HDMI 1.4). Una sola istruzione del driver di Tahoe 25G342 (mov rax, 0x3c700000400).
if [ "${HML_FB_HDMI:-0}" = 1 ]; then
	python3 -I - "$W/intel/AppleIntelCFLGraphicsFramebuffer.kext/Contents/MacOS/AppleIntelCFLGraphicsFramebuffer" <<'PYEND'
import sys
p = sys.argv[1]
d = open(p, "rb").read()
old = bytes.fromhex("48b800040000c703000048890599370b00")
new = bytes.fromhex("48b800080000c703000048890599370b00")
if d.count(old) != 1:
    sys.exit("istruzione dell'uscita 1 di 0x3EA50004 non trovata (driver diverso da Tahoe 25G342?)")
open(p, "wb").write(d.replace(old, new))
print("0x3EA50004: uscita 1 (busid 5) ora HDMI (0x800)")
PYEND
fi

log "passo 70 con i driver Intel"
M=$W/m27
mkdir -p "$M/deb"
cp /work/m27/target_uuid "$M/target_uuid"
mcopy -n -i /work/m27/stick/stick.img ::/EFI/BOOT/BOOTX64.EFI "$W/BOOTX64.EFI"
P=tools/m27/r273/pipeline
sed -i -e 's|--ext "$S/ext_ana" --ext "$KDK273/Extensions"|--ext "$S/ext_ana" --ext "$INTEL_EXT" --ext "$KDK273/Extensions"|' \
	-e "s|com.apple.AppleGraphicsDeviceControl net.summyt.anathema.accel|com.apple.AppleGraphicsDeviceControl $ROOTS net.summyt.anathema.accel|" \
	"$P/70-stick-portable.sh"
grep -q 'INTEL_EXT' "$P/70-stick-portable.sh" && grep -q 'AppleIntelKBLGraphics' "$P/70-stick-portable.sh" \
	|| { echo "il passo 70 di questa versione non ha la riga di kcbuild attesa"; exit 4; }
# HML_AUDIO=ioaudiohda: IOAudioHDA e IOAudioFamily (anche fra le radici: IOAudioHDA la aspetta in memoria) con
# IOAudioFamily corretta per l'entitlement, come chiavetta-e4.sh
if [ "${HML_AUDIO:-}" = ioaudiohda ] || [ "${HML_AUDIO:-}" = gfxhda ]; then
	TERZI_EXT=$W/terzi; rm -rf "$TERZI_EXT"; mkdir -p "$TERZI_EXT"
	if [ "$HML_AUDIO" = gfxhda ]; then
		cp -R "$W/kdk/k_25G342/kdk_files/System/Library/Extensions/AppleGFXHDA.kext" "$TERZI_EXT/"; AUD=com.apple.driver.AppleGFXHDA
	else
		cp -R /work/terzi/IOAudioHDA.kext "$TERZI_EXT/"; AUD=com.chris1111.IOAudioHDA
	fi
	sed -i -e 's|--ext "$INTEL_EXT"|--ext "$INTEL_EXT" --ext "$TERZI_EXT"|' \
		-e "s|$ROOTS net.summyt.anathema.accel|$ROOTS com.apple.iokit.IOAudioFamily $AUD net.summyt.anathema.accel|" \
		-e 's|$NET_OVR \\|$NET_OVR --override com.apple.iokit.IOAudioFamily=$S/ext_ovr/IOAudioFamily.kext \\|' \
		"$P/70-stick-portable.sh"
	grep -q 'TERZI_EXT' "$P/70-stick-portable.sh" && grep -q "$AUD" "$P/70-stick-portable.sh" &&
		grep -q 'IOAudioFamily=$S/ext_ovr' "$P/70-stick-portable.sh" || { echo "IOAudioHDA non messo nel passo 70"; exit 4; }
	export TERZI_EXT
	log "audio: $AUD e IOAudioFamily nella collezione"
fi
# HML_RETE=1: la rete Ethernet di Anathema (M27_NET=1: IONetworkingFamily e AnathemaGbE, che guida le Intel I217,
# I218, I219 e la 82574L), sperimentale e spenta in partenza
[ "${HML_RETE:-0}" = 1 ] && { export M27_NET=1; log "rete Ethernet accesa (M27_NET=1)"; }
# HML_AUDIO=anathemahda: l'audio di Anathema (AnathemaHDA, costruito dal sorgente; IOAudioFamily la mette il passo 70)
[ "${HML_AUDIO:-}" = anathemahda ] && { export M27_HDA=1; log "audio di Anathema acceso (M27_HDA=1)"; }
export WORK=$M DEB=local DEBDIR=$M/deb KDK_DIR=$W/kdk M27_KEXT_LINUX=1 SDK=$W/sdk/MacOSX.sdk \
	LOADER_EFI=$W/BOOTX64.EFI INTEL_EXT=$W/intel ANATHEMA_MEDIA=$AM
(cd "$P" && ./70-stick-portable.sh)
cp "$M/stick/kcbuild.log" /work/kcbuild-intel.log
grep -c AppleIntel "$M/stick/xkc_raw.bin.map" | sed 's/^/driver Intel nella collezione: /'
[ -z "${HML_AUDIO:-}" ] || grep -i -E 'audio|hda' "$M/stick/xkc_raw.bin.map" | awk '{print "audio nella collezione: " $1, $2, $3}' || true
[ "${HML_AUDIO:-}" != gfxhda ] || { grep -A200 '^UNRESOLVED' /work/kcbuild-intel.log | grep AppleGFXHDA | sed 's/^/AppleGFXHDA non risolto: /' | cut -c1-300 || echo "AppleGFXHDA: nessun simbolo non risolto"; }
if grep -A200 '^UNRESOLVED' /work/kcbuild-intel.log | grep -q AppleIntel; then
	echo "simboli non risolti nei driver Intel"; exit 5
fi
# argomenti di avvio in più per macOS (prove: per esempio io=0x7 per il registro dell'avvio dei driver)
if [ -n "${HML_XARGS:-}" ]; then
	cur=$(mcopy -n -i "$M/stick/stick.img" ::/anathema/xargs.txt -)
	printf '%s %s' "$cur" "$HML_XARGS" > "$W/xargs.txt"
	mcopy -o -i "$M/stick/stick.img" "$W/xargs.txt" ::/anathema/xargs.txt
	echo "xargs.txt: $(mcopy -n -i "$M/stick/stick.img" ::/anathema/xargs.txt -)"
fi
# identità della piattaforma per il driver dello schermo (AAPL,ig-platform-id), letta dal caricatore in \anathema\xigpu
if [ -n "${HML_IGPU:-}" ]; then
	printf '%s' "$HML_IGPU" > "$W/xigpu"
	mcopy -o -i "$M/stick/stick.img" "$W/xigpu" ::/anathema/xigpu
	echo "xigpu: $(mcopy -n -i "$M/stick/stick.img" ::/anathema/xigpu -)"
fi
[ -f /work/m27/stick/stick.img.originale ] || cp /work/m27/stick/stick.img /work/m27/stick/stick.img.originale
cp "$M/stick/stick.img" /work/m27/stick/stick.img
log "fatto: chiavetta con i driver Intel in /work/m27/stick/stick.img"
