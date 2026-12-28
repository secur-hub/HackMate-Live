#!/bin/bash
# Prepara un motore di prova: Wine di Gcenx (con il suo Direct3D su OpenGL, non DXMT) più i pezzi corretti dati.
#   motore.sh CARTELLA_ARRACK MOTORE PEZZI...     ogni PEZZI è una cartella con lib/ e bin/
set -euo pipefail
arrack=$(cd "$1" && pwd); m=$2; shift 2
o=$(ls -d "$arrack"/engine/wine/*/Contents/Resources/wine)
cp -cR "$o" "$m" 2>/dev/null || cp -R "$o" "$m"
for p in "$@"; do
    (cd "$p" && find . -type f) | while read -r f; do
        # sempre un file nuovo: macOS ricorda la firma di quello vecchio
        cp "$p/$f" "$m/$f.nuovo"; case $f in ./bin/*|*.so) chmod 755 "$m/$f.nuovo";; esac; mv -f "$m/$f.nuovo" "$m/$f"
    done
done
WINEPREFIX="$m-pfx" WINEDEBUG=-all WINEDLLOVERRIDES='winemenubuilder.exe=d;mscoree,mshtml=' "$m/bin/wine" wineboot --init > "$m-avvio.log" 2>&1
# I computer di prova non hanno una scheda video vera: senza questo Wine rifiuta l'OpenGL fatto dal processore
WINEPREFIX="$m-pfx" WINEDEBUG=-all "$m/bin/wine" reg add 'HKCU\Software\Wine\Mac Driver' /v AllowSoftwareRendering /d y /f > /dev/null
WINEPREFIX="$m-pfx" "$m/bin/wineserver" -w
[ -d "$m-pfx/drive_c/windows/syswow64" ] || { tail -20 "$m-avvio.log"; exit 1; }
