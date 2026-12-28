#!/bin/bash
# Lancia prove64.exe e prove32.exe su un motore.   prova.sh MOTORE NOME CARTELLA_REGISTRI
set -u
motore=$(cd "$1" && pwd); nome=$2; mkdir -p "$3"; reg=$(cd "$3" && pwd); qui=$(cd "$(dirname "$0")" && pwd)
export WINEPREFIX="$reg/pfx-$nome" WINEDEBUG=err+all,fixme-all WINEDLLOVERRIDES='winemenubuilder.exe=d;mscoree,mshtml='
cp -R "$motore/template" "$WINEPREFIX"
# I Mac di GitHub hanno solo l'OpenGL fatto dal processore: va bene lo stesso, con l'aiuto di opengl-processore.c.
grafica=${GRAFICA:-}      # percorso di opengl-processore.dylib, o niente
"$motore/bin/wine" reg add 'HKCU\Software\Wine\Mac Driver' /v AllowSoftwareRendering /d y /f > /dev/null 2>&1
for b in 64 32; do
    # I registri di Wine vanno a parte, così il riepilogo si legge.
    ${grafica:+env DYLD_INSERT_LIBRARIES="$grafica"} "$motore/bin/wine" "$qui/../../uscita-prove/prove$b.exe" > "$reg/$nome-$b.txt" 2> "$reg/$nome-$b.log" < /dev/null
    echo "== $nome, $b bit"; tr -d '\r' < "$reg/$nome-$b.txt"
done
"$motore/bin/wineserver" -k; "$motore/bin/wineserver" -w; true
