#!/bin/bash
# Velocità delle finestre normali (due.exe V), a turno fra i motori, con le mediane.   finestre-velocita.sh GIRI BUILD nome=motore...
set -u; giri=$1 b=$2; shift 2; export WINEMSYNC=1 WINEDEBUG=-all WINEDLLOVERRIDES='winemenubuilder.exe=d;mscoree,mshtml='
for g in $(seq "$giri"); do
    [ $((g % 2)) = 1 ] && l=("$@") || l=($(printf '%s\n' "$@" | tail -r))
    for x in "${l[@]}"; do m=${x#*=}
        DYLD_INSERT_LIBRARIES="$b/opengl-processore.dylib" WINEPREFIX="$m-pfx" "$m/bin/wine" "$b/due-x86_64.exe" V x 2>/dev/null < /dev/null | tr -d '\r' | sed "s/HMLR normale/${x%%=*}/"
        WINEPREFIX="$m-pfx" "$m/bin/wineserver" -k 2>/dev/null; WINEPREFIX="$m-pfx" "$m/bin/wineserver" -w 2>/dev/null
    done
done | python3 -c '
import sys, statistics as s
v = {}
for r in sys.stdin:
    p = r.split()
    if p[-1].isdigit(): v.setdefault(" ".join(p[1:-1]), {}).setdefault(p[0], []).append(int(p[-1]))
for k, m in v.items():
    print(k)
    for n, l in m.items(): print(f"  {n:8} mediana {s.median(l):7.0f}  minimo {min(l):6}  massimo {max(l):6}  giri {len(l)}")
'
