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
#
# HML_AUDIO (spento se vuoto, 0 o no): chi guida il controller audio HDA del chipset. Un solo driver per volta, perché
# sullo stesso controller stanno sia il codec analogico (Realtek, all'indirizzo 0) sia quello HDMI della grafica Intel.
#   ioaudiohda          IOAudioHDA 2.0.0 (chris1111, GPL-3.0) compilato qui dal sorgente con la correzione
#                       ioaudiohda-grafica.patch (ioaudiohda-compila.sh, stessa cartella /work/kci e stesso SDK), più
#                       IOAudioFamily nella collezione: analogico e HDMI insieme. Il kext resta nella chiavetta, non si
#                       pubblica. HML_IOAUDIOHDA_KEXT=CARTELLA usa invece un IOAudioHDA.kext già pronto (solo prove).
#   1 o anathemahda     AnathemaHDA di Anathema (M27_HDA=1): solo l'analogico, l'HDMI resta muto.
#   gfxhda              solo prove: AppleGFXHDA di Tahoe (audio HDMI/DP dei Mac), con IOAudioFamily di macOS 27.
# HML_AUDIO_ANALISI=1 (solo prove): prima l'analisi a tavolino dei driver di Tahoe sull'audio (audio-hdmi.py, nomi e numeri).
#
# HML_PORTATILE: i driver da portatile di Anathema, M27_LAPTOP=1 del passo 70 (AnathemaPlatform: batteria, alimentatore,
# coperchio, retroilluminazione ed EC, con anacpi_events=1 negli argomenti; AnathemaCPPC, che sugli Intel non parte).
# Tastiera e touchpad PS/2 e I2C (AnathemaPS2, AnathemaI2CHID): dal main d7a1104 il passo 70 li mette già in ogni
# chiavetta fatta dai sorgenti (M27_INPUT=1 di base); nelle versioni di prima (beta1, installer 0.1.0) solo con
# M27_LAPTOP=1. Vuoto = da solo: acceso con la piattaforma 59160000, che la guida sceglie solo sui
# portatili (hwprobe/igpu.py tahoe_driver); 1 acceso, 0 spento.
#
# HML_RETE=anawifi: la rete Ethernet di Anathema (M27_NET=1) più il loro driver Wi-Fi AnathemaWiFi (M27_WIFI=intel del
# passo 70) per le Intel Wireless-AC 9260, 9560 (quella dei NUC8, CNVi 8086:9df0), 9462, 9461, AX200, AX201, AX101,
# AX203, AX210 e AX211 (hwprobe/igpu.py WIFI_ANATHEMA). Il firmware Intel lo scarica il passo 70 da linux-firmware al
# momento della costruzione (drivers/wifi/fetch_firmware.py, impronte fissate da Anathema) e finisce dentro il driver:
# mai nel repository. La licenza di Intel va nella chiavetta, \anathema\LICENCE.iwlwifi_firmware. Per macOS è una
# scheda Ethernet: la rete si mette dopo, sul disco scritto, negli argomenti di avvio (wifi-anathema.py disco). Strada
# separata da HML_RETE=wifi (itlwm, schede più vecchie): le due non si mescolano.
set -euo pipefail
REV=${ANATHEMA_REV:?serve ANATHEMA_REV}
[ "${LICENZE_APPLE:-}" = AGREE ] || { echo "serve LICENZE_APPLE=AGREE"; exit 3; }
W=/work/kci
RICERCA=${HML_RICERCA:-/ricerca}
log() { echo "=== [$(date +%H:%M:%S)] $*"; }
# il driver audio, controllato subito: due driver per lo stesso controller non vanno
AUDIO=
AUDIO_CHIESTO=${HML_AUDIO:-}     # la live non lo passa quando non c'è audio: con set -u serve il valore vuoto
for a in ${AUDIO_CHIESTO//,/ }; do
	case $a in
		0|no) ;;
		ioaudiohda|gfxhda) AUDIO="$AUDIO $a" ;;
		1|anathemahda) AUDIO="$AUDIO anathemahda" ;;
		*) echo "HML_AUDIO sconosciuto: $a (ioaudiohda, anathemahda o 1, oppure vuoto)"; exit 3 ;;
	esac
done
[ "${M27_HDA:-0}" != 1 ] || AUDIO="$AUDIO anathemahda"
AUDIO=$(printf '%s\n' $AUDIO | sort -u | tr '\n' ' ' | sed 's/ $//')
case $AUDIO in
	*" "*) echo "HML_AUDIO: un solo driver audio per volta, non «$AUDIO». IOAudioHDA e AnathemaHDA vogliono tutti e due"
	       echo "il controller HDA del chipset (codec analogico e codec HDMI sono sullo stesso controller): scegline uno."
	       exit 3 ;;
esac
unset M27_HDA
case ${HML_RETE:-0} in 0|1|re|alc|wifi|anawifi) ;; *) echo "HML_RETE sconosciuto: $HML_RETE (0, 1, re, alc, wifi o anawifi)"; exit 3 ;; esac
case ${HML_PORTATILE:-} in
	'') PORTATILE=0; [ "${HML_IGPU:-}" != 59160000 ] || PORTATILE=1 ;;
	0|1) PORTATILE=$HML_PORTATILE ;;
	*) echo "HML_PORTATILE sconosciuto: $HML_PORTATILE (vuoto, 0 o 1)"; exit 3 ;;
esac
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
[ ! -f /hml/sottomodulo.sh ] || sh /hml/sottomodulo.sh "$W/src" pulito     # i driver di Anathema (da installer-v0.1.3 un sottomodulo)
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
if [ -n "$AUDIO" ] && [ "${HML_AUDIO_ANALISI:-0}" = 1 ]; then
	log "audio HDMI: cosa c'è nei KDK e cosa fanno i driver dello schermo di Tahoe (solo nomi e numeri)"
	apk add -q --no-cache py3-capstone llvm >/dev/null || true
	{ python3 -I "$RICERCA/audio-hdmi.py" kext "$W/kdk/k_25G342/kdk_files/System/Library/Extensions" \
		"$W/kdk/k_$K27/kdk_files/System/Library/Extensions"
	  for fbk in AppleIntelCFLGraphicsFramebuffer AppleIntelKBLGraphicsFramebuffer; do
		python3 -I "$RICERCA/audio-hdmi.py" fb "$W/kdk/k_25G342/kdk_files/System/Library/Extensions/$fbk.kext/Contents/MacOS/$fbk"
	  done
	  # AppleGFXHDA c'è nel KDK di Tahoe e non in quello di macOS 27: che cosa prende e che cosa chiede
	  G=$W/kdk/k_25G342/kdk_files/System/Library/Extensions/AppleGFXHDA.kext
	  python3 -I "$RICERCA/audio-hdmi.py" plist "$G" "--c'è" "$W/kdk/k_$K27/kdk_files/System/Library/Extensions" \
		"$W/kdk/k_25G342/kdk_files/System/Library/Extensions"
	  python3 -I "$RICERCA/audio-hdmi.py" fb --cerca 'Intel|AGDC|ELD|Eld|Framebuffer|8086|HDMI|Hdmi|DisplayPort|Codec' "$G/Contents/MacOS/AppleGFXHDA"
	  for fbk in AppleIntelCFLGraphicsFramebuffer AppleIntelKBLGraphicsFramebuffer; do
		python3 -I "$RICERCA/audio-hdmi.py" plist "$W/kdk/k_25G342/kdk_files/System/Library/Extensions/$fbk.kext" | grep -v personalità
	  done; } > /work/audio-statico.txt 2>&1 || true
	echo "analisi a tavolino: $(wc -l < /work/audio-statico.txt) righe in /work/audio-statico.txt"
fi
# IOAudioHDA dal sorgente con la correzione della grafica: qui ci sono già Anathema (anathema-kextld) e l'SDK con
# Kernel.framework, che servono a compilarlo. Il sorgente si scarica da GitHub a un commit fissato.
if [ "$AUDIO" = ioaudiohda ]; then
	if [ -n "${HML_IOAUDIOHDA_KEXT:-}" ]; then
		[ -f "$HML_IOAUDIOHDA_KEXT/Contents/MacOS/IOAudioHDA" ] || { echo "manca $HML_IOAUDIOHDA_KEXT"; exit 3; }
		log "IOAudioHDA già pronto: $HML_IOAUDIOHDA_KEXT"
	else
		HML_RICERCA=$RICERCA bash "$RICERCA/ioaudiohda-compila.sh"
	fi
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
# 19 MB di «stolen» e, se si può scrivere, 9 di «fbmem» invece di 34 e 0 (memoria-kbl.py). Vuota: il driver resta com'è.
# La live la sceglie da sola (hwprobe/igpu.py driver_memory). Se la correzione non riesce ci si ferma qui.
if [ -n "${HML_MEMORIA:-}" ]; then
	[ "$MODELLO" = skl ] && [ "${HML_IGPU:-}" = 59160000 ] || { echo "HML_MEMORIA vale solo con HML_MODELLO=skl e HML_IGPU=59160000"; exit 3; }
	log "meno memoria riservata per la grafica"
	apk add -q --no-cache py3-capstone >/dev/null
	python3 -I "$RICERCA/memoria-kbl.py" "$W/intel/AppleIntelKBLGraphicsFramebuffer.kext/Contents/MacOS/AppleIntelKBLGraphicsFramebuffer" \
		--stolen "${HML_MEMORIA%,*}" --fbmem "${HML_MEMORIA#*,}" 2>&1 | tee /work/memoria-kbl.txt
fi
# HML_DUE_MONITOR=1 (spento se manca: ancora da provare su un PC vero): con due monitor insieme ogni schermo si riaccende da capo
# (due-monitor.py). Solo i PC fissi con il driver dello schermo KBL. Se il driver non è quello atteso ci si ferma.
if [ "${HML_DUE_MONITOR:-0}" = 1 ]; then
	[ "$MODELLO" = skl ] && [ "$PORTATILE" = 0 ] && [ "${HML_IGPU:-}" != 59160000 ] \
		|| { echo "HML_DUE_MONITOR vale solo con HML_MODELLO=skl su un PC fisso"; exit 3; }
	log "due monitor insieme"
	python3 -I "$RICERCA/due-monitor.py" correggi "$W/intel/$FB.kext/Contents/MacOS/$FB"
fi
# HMLGraficaIntel: per Skylake l'identità Kaby Lake, per i NUC8 il convertitore LSPCON in PCON (HDMI 2.0)
if [ "${HML_GRAFICA_INTEL:-1}" = 1 ]; then
	log "HMLGraficaIntel"
	rm -rf "$W/hmlgi" && cp -R "$RICERCA/HMLGraficaIntel" "$W/hmlgi"
	# HML_YTILE_DI_BASE=1 (spento se manca): AAPL,GfxYTile senza argomento di avvio, solo per la collezione di prova di un
	# avvio (due-monitor-file.yml)
	if [ "${HML_YTILE_DI_BASE:-0}" = 1 ]; then
		grep -qx '#ifndef HML_YTILE_DI_BASE' "$W/hmlgi/HMLGraficaIntel.cpp" || { echo "HMLGraficaIntel senza HML_YTILE_DI_BASE"; exit 3; }
		sed -i '1i #define HML_YTILE_DI_BASE 1' "$W/hmlgi/HMLGraficaIntel.cpp"
		log "HMLGraficaIntel: AAPL,GfxYTile accesa di base"
	fi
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

# HML_RETE=wifi: anche il Wi-Fi Intel dalla 7260 alla 8265, che Anathema non guida, con itlwm (OpenIntelWireless, GPL-2.0;
# per macOS è una scheda Ethernet). La rete a cui collegarsi si mette dopo, sul disco scritto (wifi-rete.py disco).
if [ "${HML_RETE:-0}" = wifi ]; then
	log "Wi-Fi Intel (itlwm 2.3.0)"
	IT=$W/itlwm-2.3.0.zip; IT_SHA=31ed2e5b4bca92645bfab0a397a1f50212c72a04ea15591c061fe74233e4f82b
	echo "$IT_SHA  $IT" | sha256sum -c - >/dev/null 2>&1 || curl -fsSL --retry 3 --max-time 300 -o "$IT" \
		https://github.com/OpenIntelWireless/itlwm/releases/download/v2.3.0/itlwm_v2.3.0_stable.kext.zip
	echo "$IT_SHA  $IT" | sha256sum -c - >/dev/null || { echo "itlwm scaricato non è quello atteso"; rm -f "$IT"; exit 5; }
	python3 -I -m zipfile -e "$IT" "$W/intel/"
	python3 -I /hml/wifi-rete.py prepara "$W/intel/itlwm.kext"
	ROOTS="$ROOTS com.zxystd.itlwm"
fi

log "passo 70 con i driver Intel"
M=$W/m27
mkdir -p "$M/deb"
cp /work/m27/target_uuid "$M/target_uuid"
# Caricatore: di solito quello della copia (HML_CARICATORE=copia). Con una versione di Anathema diversa da quella della
# copia (solo prove, come in prova/a28) si costruisce quello della versione (HML_CARICATORE=nuovo): dal loro main di
# dicembre caricatore e AnathemaAMFI vanno in coppia (il caricatore rifiuta una collezione in cui AnathemaAMFI non prende
# il controllo dell'interfaccia AMFI), quindi un caricatore 0.1.0 con una collezione del main non è una coppia provata.
CARICATORE=
if [ "${HML_CARICATORE:-copia}" = copia ]; then
	mcopy -n -i /work/m27/stick/stick.img ::/EFI/BOOT/BOOTX64.EFI "$W/BOOTX64.EFI"
	CARICATORE=$W/BOOTX64.EFI
else
	log "caricatore costruito da Anathema $REV (non quello della copia)"
fi
P=tools/m27/r273/pipeline
sed -i -e 's|--ext "$S/ext_ana" --ext "$KDK273/Extensions"|--ext "$S/ext_ana" --ext "$INTEL_EXT" --ext "$KDK273/Extensions"|' \
	-e "s|com.apple.AppleGraphicsDeviceControl net.summyt.anathema.accel|com.apple.AppleGraphicsDeviceControl $ROOTS net.summyt.anathema.accel|" \
	"$P/70-stick-portable.sh"
grep -q 'INTEL_EXT' "$P/70-stick-portable.sh" && grep -q 'AppleIntelKBLGraphics' "$P/70-stick-portable.sh" \
	|| { echo "il passo 70 di questa versione non ha la riga di kcbuild attesa"; exit 4; }
# Portatili e Wi-Fi (HML_PORTATILE=1, HML_RETE=wifi o anawifi): con i driver Intel, l'audio, gli adattatori USB, itlwm e i driver
# da portatile l'elenco dei driver nella collezione (il plist del prelink) supera i 512 KB che kcbuild.py gli riserva
# («plist larger than the reserved 0x80000 bytes», prova 52045601756 di F24). Si porta la riserva a 1 MB: il caricatore
# trova elenco e pagine di riserva dall'intestazione della collezione (plist_off, plist_len, blob_len) e kcbuild mette il
# sostituto di AMFI alla stessa distanza dalla fine, quindi lo spazio in più è solo zeri. Per gli altri non cambia niente.
if [ "$PORTATILE" = 1 ] || [ "${HML_RETE:-0}" = wifi ] || [ "${HML_RETE:-0}" = anawifi ]; then
	grep -qx '    PLIST_RESERVE = 0x80000' tools/kcbuild.py \
		&& grep -qx '    STUB_VA\[0\] = cur + PLIST_RESERVE + 0x1000 + 0x800' tools/kcbuild.py \
		|| { echo "kcbuild.py di questa versione non ha la riserva dell'elenco attesa"; exit 4; }
	sed -i 's/^    PLIST_RESERVE = 0x80000$/    PLIST_RESERVE = 0x100000/' tools/kcbuild.py
	log "riserva per l'elenco dei driver portata a 1 MB (kcbuild.py)"
fi
# fw_pins.py: da installer-v0.1.5 la costruzione di AnathemaWiFi ne ha bisogno, e cerca firmware.json quattro cartelle sopra
# di sé. Il passo 70 però compila in una copia (kext_build: $WORK/stick/shared), dove lì sopra non c'è: la costruzione si
# ferma con FileNotFoundError (chiavetta 52465445570). Si scrive il percorso intero.
PINS=tools/m27/kext/shared/fw_pins.py
if [ "${HML_RETE:-0}" = anawifi ] && [ -f "$PINS" ]; then
	sed -i "s|\"../../../../crates/anathema-core/data/firmware.json\"|\"$PWD/crates/anathema-core/data/firmware.json\"|" "$PINS"
	grep -qF "\"$PWD/crates/anathema-core/data/firmware.json\"" "$PINS" && [ -f crates/anathema-core/data/firmware.json ] \
		|| { echo "fw_pins.py di questa versione non cerca firmware.json dove atteso"; exit 4; }
	log "elenco del firmware (firmware.json) trovato anche dalla copia in cui si compila il Wi-Fi"
fi
# HML_AUDIO=ioaudiohda (o gfxhda): IOAudioHDA e IOAudioFamily (anche fra le radici: IOAudioHDA la aspetta in memoria)
# con IOAudioFamily corretta per l'entitlement, come chiavetta-e4.sh. HML_AUDIO=anathemahda: M27_HDA=1, lo fa il passo 70.
case $AUDIO in
	ioaudiohda|gfxhda)
		TERZI_EXT=$W/terzi; rm -rf "$TERZI_EXT"; mkdir -p "$TERZI_EXT"
		if [ "$AUDIO" = gfxhda ]; then
			cp -R "$W/kdk/k_25G342/kdk_files/System/Library/Extensions/AppleGFXHDA.kext" "$TERZI_EXT/"; AUD=com.apple.driver.AppleGFXHDA
		else
			cp -R "${HML_IOAUDIOHDA_KEXT:-/work/terzi/IOAudioHDA.kext}" "$TERZI_EXT/IOAudioHDA.kext"; AUD=com.chris1111.IOAudioHDA
		fi
		sed -i -e 's|--ext "$INTEL_EXT"|--ext "$INTEL_EXT" --ext "$TERZI_EXT"|' \
			-e "s|$ROOTS net.summyt.anathema.accel|$ROOTS com.apple.iokit.IOAudioFamily $AUD net.summyt.anathema.accel|" \
			-e 's|$NET_OVR \\|$NET_OVR --override com.apple.iokit.IOAudioFamily=$S/ext_ovr/IOAudioFamily.kext \\|' \
			"$P/70-stick-portable.sh"
		grep -q 'TERZI_EXT' "$P/70-stick-portable.sh" && grep -q "$AUD" "$P/70-stick-portable.sh" &&
			grep -q 'IOAudioFamily=$S/ext_ovr' "$P/70-stick-portable.sh" || { echo "driver audio non messo nel passo 70"; exit 4; }
		export TERZI_EXT
		log "audio: $AUD e IOAudioFamily nella collezione" ;;
	anathemahda) export M27_HDA=1; log "audio: AnathemaHDA (M27_HDA=1), solo l'analogico" ;;
esac
# HML_RETE: la rete Ethernet di Anathema, sperimentale e spenta in partenza. 1 = M27_NET=1 (IONetworkingFamily e
# AnathemaEM, che guida le Intel I217, I218, I219, 82574L...); re = in più AnathemaRE (M27_NET_RE=1: Realtek
# RTL8111/8168, 8136...); alc = in più AnathemaALC (M27_NET_ALC=1: Killer E2200/E2400/E2500, Atheros AR816x/817x).
# wifi = M27_NET=1 più gli adattatori Ethernet USB (M27_NET_URE=1: Realtek RTL8153/8156 con i driver di Apple;
# M27_NET_AXEN=1: ASIX AX88179 con AnathemaAXEN, sperimentale) e il Wi-Fi Intel con itlwm (sopra); per i portatili.
# anawifi = M27_NET=1 (anche AnathemaEM, la Ethernet Intel dei NUC8) e M27_WIFI=intel: il Wi-Fi Intel con il driver di
# Anathema (in cima). La guida della live lo sceglie dagli ID PCI (hwprobe/igpu.py ethernet_anathema, wifi_itlwm,
# wifi_anathema).
unset M27_WIFI
case ${HML_RETE:-0} in
	0) ;;
	1) export M27_NET=1; log "rete Ethernet accesa (M27_NET=1)" ;;
	re) export M27_NET=1 M27_NET_RE=1; log "rete Ethernet Realtek accesa (M27_NET=1 M27_NET_RE=1)" ;;
	alc) export M27_NET=1 M27_NET_ALC=1; log "rete Ethernet Killer/Atheros accesa (M27_NET=1 M27_NET_ALC=1)" ;;
	wifi) export M27_NET=1 M27_NET_URE=1 M27_NET_AXEN=1; log "rete accesa: Ethernet, adattatori USB e Wi-Fi Intel" ;;
	anawifi) export M27_NET=1 M27_WIFI=intel; unset IWL_FW
		log "rete accesa: Ethernet e Wi-Fi Intel con il driver di Anathema (M27_NET=1 M27_WIFI=intel)" ;;
	*) echo "HML_RETE sconosciuto: $HML_RETE"; exit 3 ;;
esac
if [ "$PORTATILE" = 1 ]; then
	export M27_LAPTOP=1; log "driver da portatile accesi (M27_LAPTOP=1: batteria, alimentatore, coperchio, EC)"
else
	unset M27_LAPTOP
fi
# HML_CPUS: quanti processori usa macOS. Vuoto o 1 = come sempre (il passo 70 mette cpus=1: un solo thread); 0 o tutti
# = niente cpus= (M27_CPUS=0 del passo 70: partono tutti i processori); un numero N = cpus=N (al massimo N processori).
# Gli stessi valori di costruisci-in-alpine.sh (cpu_valore). Il kernel prende la prima occorrenza di cpus=, quindi non
# basta aggiungerlo in HML_XARGS: si toglie quello del passo 70.
case "${HML_CPUS:-}" in tutti|all) HML_CPUS=0 ;; 1) HML_CPUS= ;; esac
case "${HML_CPUS:-}" in
	'') ;;
	*[!0-9]*) echo "HML_CPUS deve essere vuoto, 1, 0, tutti o un numero (non «$HML_CPUS»)"; exit 3 ;;
	*) export M27_CPUS=0; log "processori: $([ "$HML_CPUS" = 0 ] && echo "tutti (niente cpus=)" || echo "cpus=$HML_CPUS") (M27_CPUS=0)" ;;
esac
# Anathema dal main d7a1104 in poi (084301ec, 6f737459, 9c4f920b): la collezione porta dentro AnathemaAMFI la lista dei
# programmi di sistema (trust cache) del disco installato, e il caricatore nuovo non avvia una collezione con il posto
# per la lista vuoto. Il passo 70 la prende da $WORK/trustcache.bin. Come `anathema-core collection --installed-xkc`,
# la si prende dalla collezione della copia (stick.img); se lì non c'è, da /work/m27/trustcache.bin (passo 81 o 83).
# Una copia fatta con una versione di prima non ha lista: allora M27_TRUST_CACHE=0 (anx_no_trust_list=1 in xargs.txt),
# come per una costruzione senza lista voluta. Le versioni di prima non hanno stick_list_args e restano come prima.
NUOVA=0; CON_LISTA=0; STESSA=0
grep -q 'stick_list_args' "$P/70-stick-portable.sh" && NUOVA=1
# Caricatore e collezione in coppia (come prova/f2): il caricatore della copia deve essere della stessa generazione del
# passo 70. Quello nuovo (d7a1104 in poi) conosce anx_no_trust_list e rifiuta una collezione senza lista; quello di
# prima non sa niente della lista. Una coppia mista non è mai stata provata: ci si ferma prima di scrivere.
if [ -n "$CARICATORE" ]; then
	caricatore_nuovo=0; grep -aq 'anx_no_trust_list' "$CARICATORE" && caricatore_nuovo=1
	if [ $NUOVA = 1 ] && [ $caricatore_nuovo = 0 ]; then
		echo "il caricatore della copia è di una versione di Anathema più vecchia di $REV: con la collezione nuova non va." \
			"Serve una copia fatta con la stessa versione"; exit 6
	fi
	if [ $NUOVA = 0 ] && [ $caricatore_nuovo = 1 ]; then
		echo "il caricatore della copia è di una versione di Anathema più nuova di $REV: rifiuterebbe questa collezione." \
			"Serve una copia fatta con la stessa versione"; exit 6
	fi
fi
if [ $NUOVA = 1 ]; then
	log "lista dei programmi di sistema (Anathema nuovo)"
	ORIG=/work/m27/stick/stick.img
	[ -f /work/m27/stick/stick.img.originale ] && ORIG=/work/m27/stick/stick.img.originale
	mcopy -n -i "$ORIG" ::/anathema/xkc.bin "$W/installata.bin"
	rm -f "$M/trustcache.bin"
	rc=0; python3 -I "$RICERCA/collezione-anathema.py" lista "$W/installata.bin" "$M/trustcache.bin" || rc=$?
	[ $rc = 0 ] && STESSA=1     # la collezione della copia è di questa generazione (ha la lista)
	if [ $rc = 2 ] && [ -s /work/m27/trustcache.bin ]; then
		cp /work/m27/trustcache.bin "$M/trustcache.bin"; rc=0
		echo "lista presa da /work/m27/trustcache.bin"
	fi
	case $rc in
		0) "$AM" trust-cache-info "$M/trustcache.bin" --uuid "$(head -n1 "$M/target_uuid" | tr -d '[:space:]')" \
				|| { echo "la lista non è di questo disco (target_uuid): ci si ferma"; exit 6; }
			CON_LISTA=1 ;;
		2) echo "la copia è di una versione di prima, senza lista: chiavetta senza lista (M27_TRUST_CACHE=0)"
			export M27_TRUST_CACHE=0 ;;
		*) echo "la lista della copia è vuota o rovinata: macOS si fermerebbe alla schermata di accesso, ci si ferma"; exit 6 ;;
	esac
fi
export WORK=$M DEB=local DEBDIR=$M/deb KDK_DIR=$W/kdk M27_KEXT_LINUX=1 SDK=$W/sdk/MacOSX.sdk \
	INTEL_EXT=$W/intel ANATHEMA_MEDIA=$AM
if [ -n "$CARICATORE" ]; then export LOADER_EFI=$CARICATORE; else unset LOADER_EFI; fi
# il passo 70 di un driver non riuscito stampa solo le righe con «error»: qui il suo registro, com'è
passo70=0; : >"$W/prima70"; (cd "$P" && ./70-stick-portable.sh) || passo70=$?
if [ $passo70 != 0 ]; then
	reg=$(find "$M/stick" -maxdepth 1 \( -name '*_build.log' -o -name kcbuild.log \) -newer "$W/prima70" -exec ls -t {} + | head -n 1) || true
	[ -z "$reg" ] || { echo "--- ultime 80 righe di $(basename "$reg")"; tail -n 80 "$reg"; echo "---"; }
	echo "passo 70 non riuscito ($passo70)"; exit $passo70
fi
cp "$M/stick/kcbuild.log" /work/kcbuild-intel.log
grep -c AppleIntel "$M/stick/xkc_raw.bin.map" | sed 's/^/driver Intel nella collezione: /'
python3 -I -c 'import struct, sys; h = struct.unpack("<8Q", open(sys.argv[1], "rb").read(64))
print(f"collezione: {h[7] >> 20} MB, elenco dei driver {h[4] >> 10} KB")' "$M/stick/xkc.bin" || true
if [ -n "$AUDIO" ]; then
	grep -i -E 'audio|hda' "$M/stick/xkc_raw.bin.map" | awk '{print "audio nella collezione: " $1, $2, $3}' | sort -u | head -20 || true
	if grep -A200 '^UNRESOLVED' /work/kcbuild-intel.log | grep -qiE 'IOAudioHDA|AnathemaHDA|AppleGFXHDA'; then
		echo "simboli non risolti nel driver audio"; exit 5
	fi
fi
if grep -A200 '^UNRESOLVED' /work/kcbuild-intel.log | grep -q AppleIntel; then
	echo "simboli non risolti nei driver Intel"; exit 5
fi
# Anathema nuovo: la regola di 61b2b397 (anathema-core collection rifiuta un insieme di driver a cui manca un kext che il
# sistema installato usa; senza il kext della sandbox launchd riavvia il PC). Il passo 70 non la applica, la si controlla
# qui: ogni kext della collezione della copia deve esserci anche nella nostra, quelli di Apple nella stessa versione.
# Con una collezione della copia della stessa generazione (con la lista) è un errore; con una di prima solo un avviso.
if [ $NUOVA = 1 ]; then
	rc=0; python3 -I "$RICERCA/collezione-anathema.py" confronta "$W/installata.bin" "$M/stick/xkc.bin" || rc=$?
	if [ $rc != 0 ]; then
		[ $STESSA = 1 ] && { echo "alla collezione con i driver Intel mancano kext della copia: ci si ferma"; exit 7; }
		echo "attenzione: la copia è di un'altra versione di Anathema, i kext che mancano sono attesi"
	fi
	if [ $CON_LISTA = 1 ]; then
		python3 -I "$RICERCA/collezione-anathema.py" lista "$M/stick/xkc.bin" "$W/lista-nuova.bin" >/dev/null &&
			cmp -s "$W/lista-nuova.bin" "$M/trustcache.bin" ||
			{ echo "la lista dei programmi di sistema non è arrivata intera nella collezione nuova"; exit 7; }
		echo "la lista dei programmi di sistema della copia è nella collezione nuova"
	fi
fi
if [ "${HML_RETE:-0}" = wifi ]; then
	if grep -A200 '^UNRESOLVED' /work/kcbuild-intel.log | grep -q itlwm; then echo "simboli non risolti in itlwm"; exit 5; fi
	python3 -I /hml/wifi-rete.py controlla "$M/stick/xkc.bin"
fi
# anawifi: il driver e il firmware della 9560 nella collezione, niente simboli non risolti, e la licenza di Intel nella
# chiavetta (il passo 70 la mette solo accanto all'immagine, $M/stick)
if [ "${HML_RETE:-0}" = anawifi ]; then
	if grep -A200 '^UNRESOLVED' /work/kcbuild-intel.log | grep -q AnathemaWiFi; then echo "simboli non risolti in AnathemaWiFi"; exit 5; fi
	python3 -I /hml/wifi-anathema.py controlla "$M/stick/xkc.bin"
	[ -s "$M/stick/LICENCE.iwlwifi_firmware" ] || { echo "manca la licenza del firmware Intel"; exit 5; }
	mcopy -o -i "$M/stick/stick.img" "$M/stick/LICENCE.iwlwifi_firmware" ::/anathema/LICENCE.iwlwifi_firmware
	echo "licenza del firmware Intel nella chiavetta: \\anathema\\LICENCE.iwlwifi_firmware"
fi
if [ "$PORTATILE" = 1 ]; then
	mcopy -n -i "$M/stick/stick.img" ::/anathema/xargs.txt - | grep -qw 'anacpi_events=1' \
		|| { echo "M27_LAPTOP=1 non è arrivato al passo 70 (manca anacpi_events=1 negli argomenti)"; exit 5; }
	echo "driver da portatile nella collezione (anacpi_events=1)"
fi
# argomenti di avvio in più per macOS (prove: per esempio io=0x7 per il registro dell'avvio dei driver)
if [ -n "${HML_XARGS:-}" ] || [ -n "${HML_CPUS:-}" ]; then
	cur=$(mcopy -n -i "$M/stick/stick.img" ::/anathema/xargs.txt -)
	# HML_CPUS: ogni cpus= rimasto si toglie (anche con un passo 70 che non conosce M27_CPUS), poi cpus=N se N > 0
	if [ -n "${HML_CPUS:-}" ]; then
		cur=$(printf '%s' "$cur" | tr ' ' '\n' | { grep -v '^cpus=' || true; } | tr '\n' ' ' | sed 's/ *$//')
		[ "$HML_CPUS" = 0 ] || cur="$cur cpus=$HML_CPUS"
	fi
	printf '%s%s' "$cur" "${HML_XARGS:+ $HML_XARGS}" > "$W/xargs.txt"
	mcopy -o -i "$M/stick/stick.img" "$W/xargs.txt" ::/anathema/xargs.txt
	echo "xargs.txt: $(mcopy -n -i "$M/stick/stick.img" ::/anathema/xargs.txt -)"
fi
# identità della piattaforma per il driver dello schermo (AAPL,ig-platform-id), letta dal caricatore in \anathema\xigpu
if [ -n "${HML_IGPU:-}" ]; then
	printf '%s' "$HML_IGPU" > "$W/xigpu"
	mcopy -o -i "$M/stick/stick.img" "$W/xigpu" ::/anathema/xigpu
	echo "xigpu: $(mcopy -n -i "$M/stick/stick.img" ::/anathema/xigpu -)"
fi
# L'attesa di 10 s di IOAcceleratorFamily2, che ferma lo schermo quando si apre un programma (attesa_grafica.py). È l'ultima
# cosa e si rilegge dalla chiavetta: ogni collezione con la grafica Intel passa di qui, anche quelle per aggiornare un disco.
# Se il punto non è quello di macOS 27.3 (26C62) la collezione resta com'era e lo si dice: sul PC l'installazione prosegue;
# con HML_ATTESA_OBBLIGATORIA=1 (chiavetta completa e prove) ci si ferma. L'interruttore è ACCESA in attesa_grafica.py.
if [ "$(python3 -I /hml/attesa_grafica.py voluta)" = originale ]; then
	log "attesa della grafica: lasciata a 10 secondi (correzione spenta)"
else
	S27=$(sed -n 's/^M27_BUILD=//p' tools/m27/r273/pipeline/builds.conf 2>/dev/null) || true      # il sistema; il KDK è 26C60, stesso kernel
	rc=4; [ "$S27" != 26C62 ] || { rc=0; python3 -I /hml/attesa_grafica.py immagine correggi "$M/stick/stick.img" || rc=$?; }
	case $rc in
		0) log "attesa della grafica: corretta nella collezione finale" ;;
		4) log "ATTENZIONE: attesa della grafica NON corretta (macOS ${S27:-?}): aprendo un programma lo schermo può fermarsi 10 secondi"
			[ "${HML_ATTESA_OBBLIGATORIA:-0}" != 1 ] || { echo "qui la correzione è obbligatoria: ci si ferma"; exit 8; } ;;
		*) echo "collezione non riscritta nella chiavetta"; exit 5 ;;
	esac
fi
# copia e poi cambio di nome: se ci si ferma qui a metà, non resta mai una chiavetta incompleta
if [ ! -f /work/m27/stick/stick.img.originale ]; then
	cp /work/m27/stick/stick.img /work/m27/stick/originale.tmp
	mv /work/m27/stick/originale.tmp /work/m27/stick/stick.img.originale
fi
cp "$M/stick/stick.img" /work/m27/stick/nuova.tmp
mv /work/m27/stick/nuova.tmp /work/m27/stick/stick.img
log "fatto: chiavetta con i driver Intel in /work/m27/stick/stick.img"
