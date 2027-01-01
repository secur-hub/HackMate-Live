#!/bin/bash
# Su un Mac: vulkan.tar.gz per la cartella «Prova giochi HackMate».   pacco.sh MOTORE PROGRAMMI MOLTENVK UNITO USCITA
# lib/winsteam sono i sostituti che Arrack compila da sé: a Vulkan non servono e qui non devono esserci.
# MOTORE: con bin/wine e template; MOLTENVK: il libMoltenVK.dylib di Gcenx (1.4.0), per confronto; UNITO: l'artifact wine-unito, per licenze e correzioni.
set -euo pipefail
q=$(cd "$(dirname "$0")" && pwd); M=$1; G=$2; K=$3; N=$4; mkdir -p "$5"; U=$(cd "$5" && pwd); P=$(mktemp -d)/p; mkdir -p "$P/moltenvk" "$P/licenze"
cp -cR "$M" "$P/run"; rm -rf "$P/run/include" "$P/run/share/man" "$P/run/share/wine/mono" "$P/run/share/wine/gecko" "$P/run/lib/winsteam"; find "$P/run/lib" -name '*.a' -delete; rm -f "$P/run/template/drive_c/windows/macfonts.dat"
if find "$P" -iname '*steam*' | grep .; then echo "::error::c'è qualcosa di Steam"; exit 1; fi
[ -f "$P/run/lib/winbridge.dylib" ]; cp "$P/run/lib/libMoltenVK.dylib" "$P/moltenvk/motore.dylib"; cp "$K" "$P/moltenvk/gcenx.dylib"
cp "$G"/{prova-vulkan64,prova-vulkan32,dodici64}.exe "$P/"; cp -R "$G/vkquake" "$P/"; clang -arch x86_64 -mmacosx-version-min=15.0 -O2 -fobjc-arc -o "$P/metal" "$q/metal.m" -framework Metal -framework Foundation -framework CoreGraphics
cp "$N"/licenze/* "$G/PROVENIENZA.txt" "$P/licenze/"; cp "$N/PATCH.txt" "$P/licenze/correzioni-di-Wine.txt"; cp -R "$N/patches" "$P/licenze/correzioni"
echo "Versione: pacchetto Vulkan del $(date +%d/%m/%Y), motore unito HackMate su Wine 11.23" | tee "$P/versione.txt"
cp "$q"/pacchetto/* "$U/"; sed -i '' "s|^@VERSIONE@$|$(cat "$P/versione.txt")|" "$U/LEGGIMI-VULKAN.txt"; 
# di nuovo a pacchetto fatto, e anche dentro i file: il ponte lsteamclient non deve esserci nemmeno con un altro nome
if find "$P" "$U" -iname '*steam*' | grep . || LC_ALL=C grep -rlaE 'lsteamclient|(cpp|win)ISteam|ISteamClient_SteamClient' "$P"; then echo "::error::c'è qualcosa di Steam"; exit 1; fi; echo "niente di Steam in $(find "$P" -type f | wc -l | tr -d ' ') file"
COPYFILE_DISABLE=1 tar czf "$U/vulkan.tar.gz" --uid 0 --gid 0 --uname root --gname wheel -C "$P" .; ls -l "$U"
