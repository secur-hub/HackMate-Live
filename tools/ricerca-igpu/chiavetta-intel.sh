#!/bin/bash
# Rifà solo la chiavetta di Anathema (passo 70-stick: caricatore, kernel e insieme dei driver) per una copia già
# costruita, con in più i driver grafici Intel di Tahoe (AppleIntelCFLGraphicsFramebuffer o, per Skylake,
# AppleIntelKBLGraphicsFramebuffer con HMLGraficaIntel; e AppleIntelKBLGraphics).
# Il sistema (il disco con macOS 27) non cambia. Si esegue come root in alpine:3.25, con:
#   /hml       rootfs-overlay/usr/local/lib/hackmate-live/anathema (le nostre patch al codice ufficiale)
#   /ricerca   tools/ricerca-igpu (HML_RICERCA: un'altra cartella con HMLGraficaIntel e memoria-kbl.py; nella live è /hml/intel)
#   /work/m27  la copia aperta (costruisci-in-alpine.sh importa): stick/stick.img e target_uuid
# LICENZE_APPLE=AGREE: si scaricano i KDK e le intestazioni del kernel dall'SDK di Apple.
# La usano la prova nel simulatore (prova-igpu-macos.yml) e la live (costruisci-in-alpine.sh intel). Si può fermare e
# rilanciare: quello che è già scaricato per intero non si riscarica, e la chiavetta si sostituisce solo alla fine.
# Risultato: /work/m27/stick/stick.img sostituita (la vecchia resta in stick.img.originale) e /work/kcbuild-intel.log.
set -euo pipefail
REV=${ANATHEMA_REV:?serve ANATHEMA_REV}
[ "${LICENZE_APPLE:-}" = AGREE ] || { echo "serve LICENZE_APPLE=AGREE"; exit 3; }
W=/work/kci
RICERCA=${HML_RICERCA:-/ricerca}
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
cd "$W/src"

log "Rust"
command -v cargo >/dev/null || { rustup-init -y --profile minimal --default-toolchain none >/dev/null; }
. "$HOME/.cargo/env"
rustup toolchain install >/dev/null
cargo build -q --release --locked -p anathema-media -p anathema-kc
AM=$W/src/target/release/anathema-media

log "intestazioni del kernel (SDK di Apple)"
if [ ! -f "$W/.fatto-sdk" ]; then     # senza il segno: mai scaricate, o scaricate a metà
	rm -rf "$W/sdk"
	python3 -I tools/m27/kext/fetch_kernel_headers.py --accept-license --dest "$W/sdk"
	: >"$W/.fatto-sdk"
fi

# il KDK del kernel della copia (builds.conf della versione di Anathema; prima di quel file la beta 26C5056a)
K27=$(sed -n 's/^M27_KDK_BUILD=//p' tools/m27/r273/pipeline/builds.conf 2>/dev/null); K27=${K27:-26C5056a}
log "KDK di macOS 27.3 ($K27) e di Tahoe (25G342)"
for b in $K27 25G342; do
	if [ ! -f "$W/.fatto-kdk-$b" ]; then
		mkdir -p "$W/kdk"
		rm -rf "$W/kdk/k_$b"
		# dopo una costruzione completa nella live il KDK di macOS 27 c'è già
		if [ "$b" = "$K27" ] && [ -f /work/m27/.fatto-kdk ] && [ -d "/work/m27/kdk/k_$b/kdk_files/System" ]; then
			ln -s "/work/m27/kdk/k_$b" "$W/kdk/k_$b"
			: >"$W/.fatto-kdk-$b"
			continue
		fi
		rm -f "$W/kdk"/*"_$b.dmg"
		"$AM" kdk fetch "$b" --out "$W/kdk" | tail -1
		dmg=$(ls "$W/kdk"/*"_$b.dmg")
		"$AM" kdk extract "$dmg" "$W/kdk/k_$b/kdk_files" | tail -1
		rm -f "$dmg"
		: >"$W/.fatto-kdk-$b"
	fi
done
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
# 19 MB di «stolen» e, se si può scrivere, 9 di «fbmem» invece di 34 e 0 (memoria-kbl.py). Vuota: il driver resta com'è.
# La live la sceglie da sola (hwprobe/igpu.py driver_memory). Se la correzione non riesce ci si ferma qui.
if [ -n "${HML_MEMORIA:-}" ]; then
	[ "$MODELLO" = skl ] && [ "${HML_IGPU:-}" = 59160000 ] || { echo "HML_MEMORIA vale solo con HML_MODELLO=skl e HML_IGPU=59160000"; exit 3; }
	log "meno memoria riservata per la grafica"
	apk add -q --no-cache py3-capstone >/dev/null
	python3 -I "$RICERCA/memoria-kbl.py" "$W/intel/AppleIntelKBLGraphicsFramebuffer.kext/Contents/MacOS/AppleIntelKBLGraphicsFramebuffer" \
		--stolen "${HML_MEMORIA%,*}" --fbmem "${HML_MEMORIA#*,}" 2>&1 | tee /work/memoria-kbl.txt
fi
# HMLGraficaIntel: per Skylake l'identità Kaby Lake, per i NUC8 il convertitore LSPCON in PCON (HDMI 2.0)
if [ "${HML_GRAFICA_INTEL:-1}" = 1 ]; then
	log "HMLGraficaIntel"
	rm -rf "$W/hmlgi" && cp -R "$RICERCA/HMLGraficaIntel" "$W/hmlgi"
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
# HML_RETE=1: la rete Ethernet di Anathema (M27_NET=1: IONetworkingFamily e AnathemaGbE, che guida le Intel I217,
# I218, I219 e la 82574L), sperimentale e spenta in partenza
[ "${HML_RETE:-0}" = 1 ] && { export M27_NET=1; log "rete Ethernet accesa (M27_NET=1)"; }
# Anathema dal main d7a1104 in poi (il passo 70 conosce M27_TRUST_CACHE). Il caricatore nuovo:
# - non avvia una collezione la cui AnathemaAMFI non prende il controllo dell'interfaccia AMFI (40633931): la nostra
#   collezione si fa con l'AnathemaAMFI della stessa versione, e il passo 70 stesso controlla che ci sia;
# - controlla prima del kernel la lista dei programmi di sistema dentro la collezione (f6249666, merge #468): se manca,
#   è vuota o è rovinata si ferma. Qui la lista si riprende dalla copia (trustcache.bin, se c'è, oppure dalla collezione
#   della sua chiavetta) e il passo 70 la rimette in AnathemaAMFI. Una copia fatta senza lista (M27_TRUST_CACHE=0)
#   resta senza: il passo 70 aggiunge allora anx_no_trust_list=1 agli argomenti.
# Il caricatore resta quello della copia: deve essere della stessa versione del passo 70, altrimenti ci si ferma.
# Con le versioni di prima (fino all'installer 0.1.2 a8b20fb) non cambia nulla.
caricatore_nuovo=0; grep -aq 'anx_no_trust_list' "$W/BOOTX64.EFI" && caricatore_nuovo=1
rm -f "$M/trustcache.bin"
if grep -q 'M27_TRUST_CACHE' "$P/70-stick-portable.sh"; then
	[ "$caricatore_nuovo" = 1 ] || { echo "il caricatore della copia è di una versione di Anathema più vecchia di $REV:" \
		"con la collezione nuova non va. Serve una copia fatta con la stessa versione"; exit 6; }
	if [ -s /work/m27/trustcache.bin ]; then
		cp /work/m27/trustcache.bin "$M/trustcache.bin"
		log "lista dei programmi di sistema dalla copia (trustcache.bin)"
	else
		mcopy -n -i /work/m27/stick/stick.img ::/anathema/xkc.bin "$W/xkc-copia.bin"
		esito=0
		python3 -I "$RICERCA/lista-fiducia.py" "$W/xkc-copia.bin" "$M/trustcache.bin" --uuid "$(cat "$M/target_uuid")" \
			|| esito=$?
		rm -f "$W/xkc-copia.bin"
		case $esito in
		0) log "lista dei programmi di sistema ripresa dalla collezione della copia" ;;
		2) export M27_TRUST_CACHE=0; rm -f "$M/trustcache.bin"
		   log "la copia non ha la lista dei programmi di sistema: chiavetta senza (M27_TRUST_CACHE=0, anx_no_trust_list=1)" ;;
		*) echo "la lista dei programmi di sistema della copia non si può usare: il caricatore rifiuterebbe la chiavetta"; exit 6 ;;
		esac
	fi
elif [ "$caricatore_nuovo" = 1 ]; then
	echo "il caricatore della copia è di una versione di Anathema più nuova di $REV: rifiuterebbe questa collezione." \
		"Serve una copia fatta con la stessa versione"; exit 6
fi
export WORK=$M DEB=local DEBDIR=$M/deb KDK_DIR=$W/kdk M27_KEXT_LINUX=1 SDK=$W/sdk/MacOSX.sdk \
	LOADER_EFI=$W/BOOTX64.EFI INTEL_EXT=$W/intel ANATHEMA_MEDIA=$AM
(cd "$P" && ./70-stick-portable.sh)
cp "$M/stick/kcbuild.log" /work/kcbuild-intel.log
grep -c AppleIntel "$M/stick/xkc_raw.bin.map" | sed 's/^/driver Intel nella collezione: /'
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
# copia e poi cambio di nome: se ci si ferma qui a metà, non resta mai una chiavetta incompleta
if [ ! -f /work/m27/stick/stick.img.originale ]; then
	cp /work/m27/stick/stick.img /work/m27/stick/originale.tmp
	mv /work/m27/stick/originale.tmp /work/m27/stick/stick.img.originale
fi
cp "$M/stick/stick.img" /work/m27/stick/nuova.tmp
mv /work/m27/stick/nuova.tmp /work/m27/stick/stick.img
log "fatto: chiavetta con i driver Intel in /work/m27/stick/stick.img"
