#!/bin/bash
# Di quali file della base si fida il motore nuovo, cioè quali monta.sh non porta, e in che cosa la base è diversa da Wine di Gcenx.
#   confronta.sh GCENX NUOVO NOME=BASE...       (su un Mac; prima di montare)
set -u
g=$(cd "$1" && pwd); n=$(cd "$2/motore" && pwd); shift 2
for x in "$@"; do
    m=${x%%=*}; b=$(cd "${x#*=}" && pwd); t=$(mktemp -d); echo "== $m, contro Wine di Gcenx"
    (cd "$b" && find . -type f -not -path './template/*' | sort) | while read -r f; do
        if [ -f "$n/$f" ]; then s=portato; else s=NON-portato; fi
        if [ ! -f "$g/$f" ]; then echo "$s in-piu $f"; elif ! cmp -s "$g/$f" "$b/$f"; then echo "$s diverso $f"; fi
    done > "$t/confronto"
    cut -d' ' -f1,2 "$t/confronto" | sort | uniq -c
    grep '^NON-portato' "$t/confronto" | while read -r s c f; do echo "$c $f $(shasum -a 256 "$b/$f" | cut -c1-12)"; done | head -120
    (cd "$g" && find . -type f | sort) | while read -r f; do [ -f "$b/$f" ] || echo "manca $f"; done | head -40
    echo "-- simboli che i pezzi del Mac chiedono e la base montata non dà"
    mkdir "$t/u"; cp -R "$b/lib/wine/x86_64-unix/." "$t/u/"; cp "$n/lib/wine/x86_64-unix/"*.so "$t/u/"
    for l in ntdll win32u; do
        nm -gU "$t/u/$l.so" | awk '{print $NF}' | sort -u > "$t/$l.dati"
        for s in "$t/u"/*.so; do nm -mu "$s" | grep "(from $l)" | sed -E 's/.*external ([^ ]+) .*/\1/' | sort -u | comm -23 - "$t/$l.dati" | sed "s/^/MANCA in $l, lo vuole $(basename "$s"): /"; done
    done
    for s in "$n/lib/wine/x86_64-unix/"*.so; do otool -L "$s" | awk 'NR>1{print $1}' | grep '^@' | sort -u | while read -r q; do [ -e "$t/u/$(basename "$q")" ] || [ -e "$b/lib/$(basename "$q")" ] || echo "MANCA $q, lo vuole $(basename "$s")"; done; done
    rm -r "${t:?}"
done
