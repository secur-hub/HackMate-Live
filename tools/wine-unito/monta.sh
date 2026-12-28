#!/bin/bash
# Mette il motore unito sopra un Wine 11.23 di Gcenx o un motore di Arrack, spento.
#   monta.sh MOTORE [PREFISSO...]      MOTORE: cartella con bin/wine e lib/wine; PREFISSO: cartelle Windows già create da aggiornare
set -euo pipefail
qui=$(cd "$(dirname "$0")" && pwd)/motore; motore=$(cd "$1" && pwd); shift
[ -x "$motore/bin/wine" ] || { echo "in $motore non c'è bin/wine"; exit 1; }
pref=("$@"); [ ! -d "$motore/template" ] || pref+=("$motore/template")
# sempre un file nuovo: macOS ricorda la firma di quello vecchio
metti() { mkdir -p "$(dirname "$2")"; cp "$1" "$2.nuovo"; chmod "$3" "$2.nuovo"; mv -f "$2.nuovo" "$2"; }
n=0
while read -r f; do
    case $f in ./bin/*|*.so) d=755;; *) d=644;; esac
    metti "$qui/$f" "$motore/$f" $d; n=$((n+1))
    case $f in ./lib/wine/x86_64-windows/*) s=system32;; ./lib/wine/i386-windows/*) s=syswow64;; *) continue;; esac
    for p in ${pref[@]+"${pref[@]}"}; do [ ! -d "$p/drive_c/windows/$s" ] || metti "$qui/$f" "$p/drive_c/windows/$s/$(basename "$f")" 644; done
done < <(cd "$qui" && find . -type f)
echo "montati $n file in $motore"
