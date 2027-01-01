#!/bin/sh
# E4, audio del Latitude 5285: collegamento vero nella collezione dei driver di macOS 27.3 (KDK 26C60) con il kcbuild.py
# di Anathema, come tools/ricerca-amd/kc-con-amd.sh (A6), per i driver audio di terze parti. Nessun file di Apple esce
# di qui: nel registro solo nomi, versioni e simboli.
#   kc-audio.sh ANATHEMA KDK_27 TERZI CARTELLA
#     ANATHEMA  i sorgenti di Anathema (tools/kcbuild.py, tools/kc-roots.txt, tools/m27/r273/pipeline/gen_kext_overrides.py)
#     KDK_27    KDK di macOS 27 estratto (System/Library/Kernels, System/Library/Extensions)
#     TERZI     cartella con i kext di terze parti già scaricati e controllati (VoodooHDA, IOAudioHDA, Lilu, AppleALC)
#     CARTELLA  dove lasciare i registri (kcbuild-GRUPPO.log); le collezioni si cancellano
# Gruppi: base (solo le radici di Anathema e IOAudioFamily), poi uno per driver. Per ogni gruppo: uscita di kcbuild,
# simboli non risolti in più rispetto alla base, librerie chieste che mancano nel KDK.
set -u
A=$1; K=$2/System/Library; T=$3; W=$4
mkdir -p "$W"
echo "== kext audio nel KDK di macOS 27 (nome, versione, eseguibile x86_64 sì/no)"
python3 -I - "$K/Extensions" <<'PY'
import os, plistlib, re, sys
base = sys.argv[1]
for root, dirs, files in os.walk(base):
    for d in sorted(dirs):
        if not d.endswith(".kext") or not re.search(r"audio|hda|alc|sound|codec", d, re.I):
            continue
        p = os.path.join(root, d)
        try:
            inf = plistlib.load(open(os.path.join(p, "Contents", "Info.plist"), "rb"))
        except Exception as e:
            print("   %s: Info.plist illeggibile (%s)" % (os.path.relpath(p, base), e)); continue
        exe = inf.get("CFBundleExecutable")
        ok = "no"
        if exe and os.path.exists(os.path.join(p, "Contents", "MacOS", exe)):
            b = open(os.path.join(p, "Contents", "MacOS", exe), "rb").read(4096)
            ok = "sì" if (b[:4] == b"\xcf\xfa\xed\xfe" and b[4:8] == b"\x07\x00\x00\x01") or b[:4] == b"\xca\xfe\xba\xbe" else "?"
        pers = sorted(inf.get("IOKitPersonalities", {}))
        print("   %-60s %-12s %-14s eseguibile %s; personalità: %s" % (os.path.relpath(p, base), inf.get("CFBundleIdentifier"),
              inf.get("CFBundleVersion"), ok, ", ".join(pers)[:160]))
PY
echo "== AppleHDA, IOHDAFamily, AppleHDAController nel KDK: $(find "$K/Extensions" -maxdepth 3 -iname '*HDA*' 2>/dev/null | sed 's|.*/||' | tr '\n' ' ')"

G=$A/tools/m27/r273/pipeline/gen_kext_overrides.py
rm -rf "$W/ext_ovr" "$W/vuota"; mkdir -p "$W/vuota"
python3 -I "$G" "$W/ext_ovr" "$K/Extensions" "$K/Extensions" CoreAnalyticsFamily IOAudioFamily >/dev/null || { echo "gen_kext_overrides fallito"; exit 2; }
O=$W/ext_ovr

collega() {  # collega GRUPPO RADICI...
	g=$1; shift
	python3 -I "$(dirname "$0")/kcbuild-tutti.py" "$A/tools/kcbuild.py" --kernel "$K/Kernels/kernel" --ext "$W/vuota" --ext "$T" --ext "$K/Extensions" \
		--override com.apple.iokit.CoreAnalyticsFamily="$O/CoreAnalyticsFamily.kext" \
		--override com.apple.iokit.IOAudioFamily="$O/IOAudioFamily.kext" \
		--strip com.apple.security.AppleImage4:AppleSecurityExtension --strip com.apple.kext.CoreTrust:AppleSecurityExtension \
		--drop-lib com.apple.driver.AppleEFINVRAM --drop-lib com.apple.driver.AppleBusPowerController \
		--codeless com.apple.driver.AppleMobileFileIntegrity --base 0xffffff8002000000 --out "$W/xkc-$g.bin" \
		$(cat "$A/tools/kc-roots.txt") com.apple.iokit.IOAudioFamily "$@" > "$W/kcbuild-$g.log" 2>&1
	rc=$?
	n=0; [ -f "$W/xkc-$g.bin" ] && n=$(stat -c %s "$W/xkc-$g.bin")
	echo "== gruppo $g ($*): kcbuild esce con $rc, collezione di $n byte"
	for b in "$@"; do
		r=$(grep "^$b " "$W/xkc-$g.bin.map" 2>/dev/null | head -1 | python3 -I -c 'import sys
f = sys.stdin.read().split()
print("%s, %.0f KB" % (f[1], int(f[2], 16) / 1024) if len(f) >= 3 else "")')
		echo "   $b: ${r:-NON nella mappa}"
	done
	# simboli non risolti in più rispetto alla base
	grep -A100000 '^UNRESOLVED' "$W/kcbuild-$g.log" | grep -v '^UNRESOLVED' | sort > "$W/unres-$g.txt"
	if [ "$g" != base ]; then
		comm -13 "$W/unres-base.txt" "$W/unres-$g.txt" > "$W/unres-$g-nuovi.txt"
		echo "   simboli non risolti in più: $(wc -l < "$W/unres-$g-nuovi.txt")"
		cut -c1-400 "$W/unres-$g-nuovi.txt" | head -60 | sed 's/^/      /'
	else
		echo "   simboli non risolti della base: $(wc -l < "$W/unres-base.txt")"; cut -c1-300 "$W/unres-base.txt" | head -10 | sed 's/^/      /'
	fi
	[ "$rc" = 0 ] || { echo "   ultime righe di kcbuild:"; tail -12 "$W/kcbuild-$g.log" | cut -c1-300 | sed 's/^/      /'; }
	rm -f "$W/xkc-$g.bin"
}

echo "== librerie chieste dai kext di terze parti e versioni nel KDK"
python3 -I - "$T" "$K/Extensions" <<'PY'
import os, plistlib, sys
terzi, ext = sys.argv[1], sys.argv[2]
ver = {}
for root, dirs, files in os.walk(ext):
    if "Info.plist" in files and root.endswith("Contents"):
        try:
            inf = plistlib.load(open(os.path.join(root, "Info.plist"), "rb"))
            ver[inf.get("CFBundleIdentifier")] = (inf.get("CFBundleVersion"), inf.get("OSBundleCompatibleVersion"))
        except Exception:
            pass
for d in sorted(os.listdir(terzi)):
    if not d.endswith(".kext"):
        continue
    inf = plistlib.load(open(os.path.join(terzi, d, "Contents", "Info.plist"), "rb"))
    print("   %s (%s %s), OSBundleRequired %s" % (d, inf.get("CFBundleIdentifier"), inf.get("CFBundleVersion"), inf.get("OSBundleRequired")))
    libs = inf.get("OSBundleLibraries_x86_64") or inf.get("OSBundleLibraries") or {}
    for l, v in sorted(libs.items()):
        k = ver.get(l)
        print("      %-36s chiede %-10s nel KDK: %s" % (l, v, "versione %s, compatibile da %s" % k if k else ("(dai kext di terze parti)" if any(
            plistlib.load(open(os.path.join(terzi, x, "Contents", "Info.plist"), "rb")).get("CFBundleIdentifier") == l
            for x in os.listdir(terzi) if x.endswith(".kext")) else "MANCA")))
    for n, p in sorted(inf.get("IOKitPersonalities", {}).items()):
        print("      personalità %s: %s" % (n, {k: v for k, v in p.items() if k.startswith("IO") and k != "IOKitDebug"}))
PY

collega base
for x in "$T"/*.kext; do
	[ -d "$x" ] || continue
	bid=$(python3 -I -c 'import plistlib,sys; print(plistlib.load(open(sys.argv[1],"rb"))["CFBundleIdentifier"])' "$x/Contents/Info.plist")
	case $bid in
		as.vit9696.Lilu) ;;                                 # Lilu da solo è nel gruppo lilu, con AppleALC nel gruppo applealc
		as.vit9696.AppleALC) collega applealc as.vit9696.Lilu "$bid" ;;
		*) collega "$(basename "$x" .kext | tr 'A-Z' 'a-z')" "$bid" ;;
	esac
done
[ -d "$T/Lilu.kext" ] && collega lilu as.vit9696.Lilu
rm -rf "$W/ext_ovr" "$W/vuota"
exit 0
