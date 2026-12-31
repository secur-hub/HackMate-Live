#!/bin/bash
# Metal come lo aggiunge la live, provato in Alpine senza nessun file di Apple (prova-metal-live.yml):
#   1. gli attrezzi si compilano davvero (metal-pezzi.sh, HML_SOLO_STRUMENTI=1) alla versione di Anathema della live;
#   2. «scrivi» su un disco vero (loop) con dentro un macOS finto: un volume APFS M27 fatto da Anathema, i due file di
#      configurazione che si cambiano e la cache finta di prova-metal-iop. Alla fine si rilegge il disco.
# Come root in alpine:3.25 --privileged, con /dev del computer, /hml = la cartella anathema della live con dentro intel/
# (come la prepara scripts/03-configure-autostart.sh), /repo = il repository (sola lettura), ANATHEMA_REV.
set -euo pipefail
: "${ANATHEMA_REV:?serve ANATHEMA_REV}"
W=/work; M=$W/m27; mkdir -p "$W"
apk add -q --no-cache bash coreutils util-linux findutils grep sed gawk python3 gcc clang lld llvm git make zstd xz tar \
	mtools dosfstools curl musl-dev openssl-dev pkgconf rustup file sgdisk qemu-img efibootmgr >/dev/null
rustup-init -y --profile minimal --default-toolchain none >/dev/null 2>&1; . "$HOME/.cargo/env"

echo "=== attrezzi"
HML_SOLO_STRUMENTI=1 HML_RICERCA=/hml/intel W=$W bash /hml/intel/metal-pezzi.sh 2>&1 | grep -vE '^(warning|info| )' || true
AM=$W/metal/anathema-media
[ -x "$AM" ] && [ -s "$W/metal/solo-strumenti/HMLMetalAdattatore.dylib" ] && [ -x "$W/metal/aot-target/release/m27aot" ]
"$W/metal/aot-target/release/m27aot" --sign "$W/metal/solo-strumenti/HMLMetalAdattatore.dylib" --ident prova.adattatore

echo "=== macOS finto"
python3 -I - "$W/albero" <<'PY'
import importlib.util, pathlib, plistlib, sys
s = importlib.util.spec_from_file_location("p", "/repo/tools/ricerca-igpu/prova-metal-iop/prova.py")
p = importlib.util.module_from_spec(s); s.loader.exec_module(p)
r = pathlib.Path(sys.argv[1])
def metti(nome, dati):
    f = r / nome; f.parent.mkdir(parents=True, exist_ok=True); f.write_bytes(dati)
for n, b in p.cache().items():
    metti("System/Library/dyld/" + n, b)
ca = {v: "1" for v in ("CA_DISABLE_OCCLUSION_CULLING", "CA_ALWAYS_RENDER")}
metti("System/Library/LaunchDaemons/com.apple.WindowServer.plist", plistlib.dumps({"Label": "finto", "EnvironmentVariables": ca}))
metti("Library/Preferences/com.apple.CoreDisplay.plist", plistlib.dumps({"useIOP": False, "useIOP_onIG": False}))
metti("usr/lib/vuoto", b"x"); metti("System/Library/Extensions/vuoto", b"x")
PY
mkdir -p "$M/deb" "$M/stick" "$W/metal/radice/usr/lib"
D=$W/finto.raw; BLOCCHI=131072
truncate -s $((409640 * 512 + BLOCCHI * 4096 + (1 << 20))) "$D"
sgdisk -a 8 -n 1:40:409639 -t 1:EF00 -n 2:409640:$((409640 + BLOCCHI * 8 - 1)) -t 2:AF0A "$D" >/dev/null
"$AM" apfs-mkfs "$W/contenitore.img" --name M27 --blocks $BLOCCHI --from-dir "$W/albero"
dd if="$W/contenitore.img" of="$D" bs=512 seek=409640 conv=notrunc,sparse status=none
mformat -i "$D@@20480" -F -T 409600 -h 64 -s 32 ::
qemu-img convert -O qcow2 "$D" "$M/deb/pipe273.target.qcow2"
printf '%s\n' "$ANATHEMA_REV" >"$M/copia-rev"
truncate -s 64M "$M/stick/stick.img"; mformat -i "$M/stick/stick.img" -F ::
mmd -i "$M/stick/stick.img" ::/EFI ::/EFI/BOOT ::/anathema
echo caricatore >"$W/c"; mcopy -i "$M/stick/stick.img" "$W/c" ::/EFI/BOOT/BOOTX64.EFI; mcopy -i "$M/stick/stick.img" "$W/c" ::/anathema/x
# una collezione finta come la scrive kcbuild.py, con l'attesa di 10 s di IOAcceleratorFamily2 ancora di Apple: la live la
# accorcia (attesa_grafica.py, dalla 1.13) quando scrive il disco e quando fa il corredo
python3 -I - "$W/xkc-copia.bin" <<'PY'
import importlib.util, plistlib, struct, sys
s = importlib.util.spec_from_file_location("ag", "/hml/attesa_grafica.py"); ag = importlib.util.module_from_spec(s); s.loader.exec_module(ag)
base = 0xFFFFFF8002000000
accel = (b"\x90" * 40 + ag._istruzioni(ag.APPLE) + b"\x01\x02\x03\x04").ljust(256, b"\0")
info = [{"CFBundleIdentifier": ag.KEXT, "_PrelinkExecutableLoadAddr": base, "_PrelinkExecutableSize": 256}]
elenco = plistlib.dumps({"_PrelinkInfoDictionary": info}) + b"\0"
blob = accel + elenco + bytes(64)
xkc = struct.pack("<8Q", ag.MAGIC, base, 256, 256, len(elenco), 0, 0, len(blob)) + blob
assert ag.stato(xkc) == "originale"
open(sys.argv[1], "wb").write(xkc)
PY
mcopy -i "$M/stick/stick.img" "$W/xkc-copia.bin" ::/anathema/xkc.bin
cp "$W/metal/solo-strumenti/HMLMetalAdattatore.dylib" "$W/metal/radice/usr/lib/"
mkdir -p "$W/metal/radice/System/Library/Extensions/AppleIntelKBLGraphicsMTLDriver.bundle/Contents/MacOS"
echo finto >"$W/metal/radice/System/Library/Extensions/AppleIntelKBLGraphicsMTLDriver.bundle/Contents/MacOS/AppleIntelKBLGraphicsMTLDriver"

truncate -s 1200M "$W/disco"; LOOP=$(losetup --find --show "$W/disco"); trap 'losetup -d "$LOOP"' EXIT
scrivi() { bash /hml/costruisci-in-alpine.sh scrivi "$LOOP" >"$W/scrivi.txt" 2>&1; }
prendi() { "$AM" apfs-edit "$LOOP@p2" --volume M27 get "$1" --out "$2" >/dev/null; }
controlla() {  # controlla si|no: che cosa c'è nel disco
	prendi /System/Library/LaunchDaemons/com.apple.WindowServer.plist "$W/ws"; prendi /Library/Preferences/com.apple.CoreDisplay.plist "$W/cd"
	python3 -I - "$1" "$W/ws" "$W/cd" <<'PY'
import plistlib, sys
con = sys.argv[1] == "si"
env, cd = plistlib.load(open(sys.argv[2], "rb"))["EnvironmentVariables"], plistlib.load(open(sys.argv[3], "rb"))
atteso = {"CA_DISABLE_OCCLUSION_CULLING": "1", "DYLD_INSERT_LIBRARIES": "/usr/lib/HMLMetalAdattatore.dylib",
          "HML_METAL_TRACCIA": "1", "HML_METAL_REGISTRO": "/private/var/tmp/HMLMetal.log"} if con else \
         {"CA_DISABLE_OCCLUSION_CULLING": "1", "CA_ALWAYS_RENDER": "1"}
assert env == atteso, env
assert cd == {"useIOP": con, "useIOP_onIG": con}, cd
PY
	local rc=0; python3 -I /hml/intel/metal-iop.py --am "$AM" --img "$LOOP" --verifica >"$W/iop.txt" || rc=$?
	[ "$rc" = "$([ "$1" = si ] && echo 0 || echo 3)" ] || { cat "$W/iop.txt"; return 1; }
	if [ "$1" = si ]; then
		prendi /usr/lib/HMLMetalAdattatore.dylib "$W/ad"; cmp "$W/ad" "$W/metal/radice/usr/lib/HMLMetalAdattatore.dylib"
	fi
}
esito() { echo "ok: $*"; }
caricatore_letto() { MTOOLS_SKIP_CHECK=1 mcopy -n -i "$M/stick/stick.img" ::/EFI/BOOT/BOOTX64.EFI - | sha256sum | cut -c1-16; }
errore() { echo "MALE: $*"; tail -40 "$W/scrivi.txt"; tail -20 "$W/logs/usb-metal.log" 2>/dev/null; exit 1; }

echo "=== senza Metal"
echo metal=0 >"$M/intel.txt"; scrivi || errore "scrittura senza Metal"
controlla no || errore "il disco senza Metal è cambiato"; esito "senza Metal il disco resta com'è"
echo "=== con Metal"
echo metal=1 >"$M/intel.txt"; echo x >"$W/metal/.pronto"
scrivi || errore "scrittura con Metal"
controlla si || errore "il disco con Metal non è come atteso"
mdir -b -i "$LOOP@@20480" ::/EFI/BOOT | grep -q BOOTX64 || errore "manca il caricatore"; esito "Metal nel disco, riletto"
scrivi && controlla si || errore "seconda scrittura"; esito "riscritto da capo, stesso risultato"
echo "=== pezzi mancanti"
rm "$W/metal/.pronto"; rc=0; scrivi || rc=$?
[ $rc = 6 ] || errore "uscita $rc invece di 6"
controlla no || errore "il disco è stato toccato"; esito "senza i pezzi si ferma e non tocca macOS"
grep -E '^usb-metal' "$W/logs/riepilogo.txt"
echo "=== corredo della chiavetta completa (caricatori finti)"
H=$W/hml; cp -R /hml "$H"
cat >"$H/intel/chiavetta-intel.sh" <<'FINE'
set -e; s=/work/m27/stick; [ "$LICENZE_APPLE" = AGREE ]
[ -f $s/stick.img.originale ] || cp $s/stick.img $s/stick.img.originale
cp $s/stick.img.originale $s/n; printf '%s' "$HML_MODELLO $HML_IGPU $HML_HDMI $HML_MEMORIA $HML_RETE" >/work/q
mcopy -o -i $s/n /work/q ::/anathema/scheda; mv $s/n $s/stick.img
FINE
echo 'echo "== finti"' >"$H/intel/metal-pezzi.sh"
echo UUID >"$M/target_uuid"; rm "$M/intel.txt"; prima=$(sha256sum <"$M/stick/stick.img")
LICENZE_APPLE=AGREE bash "$H/costruisci-in-alpine.sh" corredo >"$W/scrivi.txt" 2>&1 || errore corredo
# 12 varianti (cfl, cfl della UHD 630 da fisso, Latitude con e senza i 32 MB, 8 HD 530 con HDMI), rete 0 e 1, Wi-Fi solo
# per i portatili: 26 caricatori (corredo_varianti in costruisci-in-alpine.sh)
attesi=$(bash -c '. <(sed -n "/^corredo_varianti() {/,/^}/p" "$1"); corredo_varianti' _ "$H/costruisci-in-alpine.sh" |
	awk -F'|' '{n += ($2 == "59160000") ? 3 : 2} END {print n}')
[ "$attesi" = 26 ] || errore "varianti del corredo: $attesi caricatori attesi invece di 26"
# la copia resta senza driver (niente «scheda» dei caricatori finti); il suo caricatore può cambiare: se le nostre patch
# toccano il caricatore (dalla 1.13, porte USB) il corredo lo ricompila e lo mette anche nella copia (corredo-uguali)
[ "$(ls "$M/corredo" | grep -c zst)" = "$attesi" ] || errore "corredo incompleto"
! MTOOLS_SKIP_CHECK=1 mcopy -n -i "$M/stick/stick.img" ::/anathema/scheda - >/dev/null 2>&1 || errore "la copia ha preso un driver"
[ "$prima" = "$(sha256sum <"$M/stick/stick.img")" ] || echo "copia cambiata dal corredo: caricatore $(caricatore_letto)"
prima=$(sha256sum <"$M/stick/stick.img")
[ "$(python3 -I /hml/attesa_grafica.py immagine stato "$M/stick/stick.img")" = corretta ] || errore "attesa della grafica nella copia"
esito "$(tail -1 "$W/scrivi.txt")"
intel() { env -u LICENZE_APPLE HML_MODELLO=skl HML_IGPU=59160000 HML_HDMI=no HML_MEMORIA=19,9 HML_RETE=1 HML_METAL=1 \
	unshare -n bash "$H/costruisci-in-alpine.sh" intel >"$W/scrivi.txt" 2>&1; }      # la stessa cartella del corredo: il
# corredo vale solo con lo stesso chiavetta-intel.sh (patch_impronta), e qui quello è finto
intel || errore "fase intel senza rete"
[ "$(mcopy -n -i "$M/stick/stick.img" ::/anathema/scheda -)" = "skl 59160000 no 19,9 1" ] || errore "caricatore sbagliato"
[ "$prima" = "$(sha256sum <"$M/stick/stick.img.originale")" ] && grep -qx metal=1 "$M/intel.txt" || errore "stato dei driver"
scrivi && controlla si || errore "scrittura dal corredo"; esito "driver giusto dal corredo, senza rete e senza scaricare"
echo "=== rete Wi-Fi solo nel disco"
python3 -I - "$W/xkc.bin" <<'PY'
import importlib.util, plistlib, sys
s = importlib.util.spec_from_file_location("w", "/hml/wifi-rete.py"); w = importlib.util.module_from_spec(s); s.loader.exec_module(w)
rete = {"WiFi_1": {"ssid": w.NESSUNA, "password": "", "hml": w.POSTO}}
open(sys.argv[1], "wb").write(b"\0" * (3 << 20) + plistlib.dumps({"WiFiConfig": rete}) + b"\0" * (1 << 20))
PY
mcopy -o -i "$M/stick/stick.img" "$W/xkc.bin" ::/anathema/xkc.bin; python3 -I /hml/wifi-rete.py controlla "$W/xkc.bin"
export HML_WIFI_SSID='Casa & prova' HML_WIFI_CHIAVE=parolafinta; scrivi || errore "scrittura con il Wi-Fi"
unset HML_WIFI_SSID HML_WIFI_CHIAVE; controlla si || errore "disco con Metal e Wi-Fi"
mcopy -n -i "$LOOP@@20480" ::/anathema/xkc.bin - >"$W/letto"; [ "$(stat -c %s "$W/letto")" = "$(stat -c %s "$W/xkc.bin")" ] || errore grandezza
grep -aq '<string>Casa &amp; prova</string><key>password</key><string>parolafinta</string>' "$W/letto" || errore "rete non scritta"
rm "$W/letto"; ! grep -rlaF parolafinta "$W/m27" "$W/esp" "$W/logs" "$W/scrivi.txt" || errore "la password è rimasta nell'area di lavoro"
scrivi || errore "scrittura senza Wi-Fi"; mcopy -n -i "$LOOP@@20480" ::/anathema/xkc.bin - >"$W/letto"
cmp "$W/letto" "$W/xkc.bin" || errore "rete di prima rimasta"
esito "rete nel disco, niente nell'area di lavoro"
echo ALTRO >"$M/target_uuid"; rc=0; intel || rc=$?
[ $rc = 3 ] || errore "copia diversa: uscita $rc invece di 3"; esito "corredo di un'altra copia: rifiutato"
echo "TUTTO OK"
