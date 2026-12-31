#!/bin/bash
# Quanto ci mette ad aprirsi un programma piccolo con una finestra, da Wine spento e da Wine acceso, un motore dopo l'altro.   avvii.sh PROGRAMMA.exe GIRI NOME=MOTORE...
# Adesso win32u chiede le schede anche a Vulkan: qui si vede se costa.
set -u; X=$1; n=$2; shift 2; export WINEMSYNC=1 WINEDEBUG=-all WINEDLLOVERRIDES='winemenubuilder.exe=d;mscoree,mshtml='
for a in "$@"; do m=${a#*=}; [ -d "pfx-a-${a%%=*}" ] || cp -cR "$m/template" "pfx-a-${a%%=*}"; done
for g in $(seq 0 "$n"); do for a in "$@"; do m=${a#*=}; export WINEPREFIX="$PWD/pfx-a-${a%%=*}"
    for c in spento acceso acceso acceso; do t=$(perl -MTime::HiRes=time,alarm -e '$t = time; $p = fork; if (!$p) { open STDOUT, ">/dev/null"; open STDERR, ">/dev/null"; exec @ARGV } $SIG{ALRM} = sub { kill 9, $p }; alarm 60; waitpid $p, 0; printf "%.0f", (time - $t) * 1000' "$m/bin/wine" "$X" -finestra); [ "$g" = 0 ] || echo "${a%%=*} $c $t"; done
    "$m/bin/wineserver" -k 2>/dev/null; "$m/bin/wineserver" -w; done; done | python3 -c "
import sys, statistics as s; d = {}
for r in sys.stdin: a, b, c = r.split(); d.setdefault((b, a), []).append(int(c))
for k, v in sorted(d.items()): print('%s, motore %s: mediana %d ms, da %d a %d, %d volte' % (*k, s.median(v), min(v), max(v), len(v)))"
