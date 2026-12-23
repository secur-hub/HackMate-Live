#!/bin/bash
# Il pezzo di chiavetta-intel.sh che chiama memoria-kbl.py, preso dallo script com'è e provato con un driver finto e con
# i file dove li mette la live (/hml/intel, non /ricerca). Come root in alpine:3.25; niente di Apple.
set -euo pipefail
QUI=$(cd "$(dirname "$0")" && pwd)
mkdir -p /hml/intel /work/kci
cp "$QUI/../memoria-kbl.py" /hml/intel/
sed -n '/^if \[ -n "${HML_MEMORIA:-}" \]/,/^fi$/p' "$QUI/../chiavetta-intel.sh" >/tmp/pezzo
[ "$(wc -l </tmp/pezzo)" -ge 6 ] || { echo "pezzo non trovato"; exit 1; }
F=/work/kci/intel/AppleIntelKBLGraphicsFramebuffer.kext/Contents/MacOS
mkdir -p "$F"
driver() {  # driver MB: un driver finto la cui 0x59160000 chiede MB di «stolen»
	clang -target x86_64-apple-macos13 -O2 -fno-stack-protector "-DSTOLEN=$(($1 << 20))u" -c "$QUI/finto.c" -o /tmp/f.o
	lld -flavor darwin -arch x86_64 -dylib -platform_version macos 13.0 13.0 -no_fixup_chains \
		-o "$F/AppleIntelKBLGraphicsFramebuffer" /tmp/f.o "$QUI/../prova-kernel-campo/finta.tbd"
}
pezzo() {  # pezzo MODELLO PIATTAFORMA MEMORIA
	(cd / && env MODELLO="$1" HML_IGPU="$2" HML_MEMORIA="$3" RICERCA=/hml/intel W=/work/kci \
		bash -c 'set -euo pipefail; log() { echo "=== $*"; }; . /tmp/pezzo; echo dopo')
}
somma() { sha256sum "$F/AppleIntelKBLGraphicsFramebuffer" | cut -c1-64; }

driver 34; prima=$(somma)
echo "-- vuota: il driver non cambia"
pezzo skl 59160000 "" | grep -qx dopo; [ "$(somma)" = "$prima" ]
echo "-- piattaforma o modello diversi: ci si ferma"
! pezzo skl 59120000 19,9; ! pezzo cfl 59160000 19,9; [ "$(somma)" = "$prima" ]
echo "-- 19,9: corretto"
pezzo skl 59160000 19,9 | tee /tmp/esito; grep -qx dopo /tmp/esito; [ "$(somma)" != "$prima" ]
grep -q "stolen: da 34 a 19 MB" /work/memoria-kbl.txt
echo "-- un driver con altri numeri: ci si ferma prima di toccarlo"
driver 40; prima=$(somma)
if pezzo skl 59160000 19,9 >/tmp/esito 2>&1; then cat /tmp/esito; echo "doveva fermarsi"; exit 1; fi
cat /tmp/esito; ! grep -qx dopo /tmp/esito; [ "$(somma)" = "$prima" ]
echo "tutto bene"
