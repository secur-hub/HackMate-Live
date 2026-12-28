#!/bin/bash
# Mette le librerie per Office in un motore Wine 11.23 (quello di Arrack o quello di Gcenx) già pronto e spento.
#   monta-office.sh MOTORE WINE_ORIGINALE [--dxmt] [PREFISSO...]
# MOTORE          cartella con bin/wine e lib/wine (per Arrack: engine/run)
# WINE_ORIGINALE  .../Wine Devel.app/Contents/Resources/wine, da cui si riprende il Direct3D di Wine
# --dxmt          tiene il Direct3D di DXMT. Senza, si usa quello di Wine (wined3d), la strada pensata per Office.
# PREFISSO        cartelle Windows già create da aggiornare, oltre a MOTORE/template
set -euo pipefail
qui=$(cd "$(dirname "$0")" && pwd); motore=$(cd "$1" && pwd); orig=$(cd "$2" && pwd); shift 2
dxmt=0; [ "${1:-}" != --dxmt ] || { dxmt=1; shift; }
pref=("$@"); [ ! -d "$motore/template" ] || pref+=("$motore/template")
metti() { cp "$1" "$2.nuovo"; mv -f "$2.nuovo" "$2"; }
n=0
for c in x86_64 i386; do
    [ $c = x86_64 ] && s=system32 || s=syswow64
    f=("$qui/lib/wine/$c-windows"/*.{dll,exe})
    [ $dxmt = 1 ] || f+=("$orig/lib/wine/$c-windows"/{d3d11,d3d10core}.dll "$qui/wined3d/lib/wine/$c-windows"/{dxgi,wined3d}.dll)
    for d in "${f[@]}"; do
        metti "$d" "$motore/lib/wine/$c-windows/$(basename "$d")"; n=$((n+1))
        for p in ${pref[@]+"${pref[@]}"}; do [ ! -d "$p/drive_c/windows/$s" ] || metti "$d" "$p/drive_c/windows/$s/$(basename "$d")"; done
    done
done
echo "montate $n librerie, Direct3D: $([ $dxmt = 1 ] && echo DXMT || echo wined3d)"
