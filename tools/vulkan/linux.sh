#!/bin/bash
# Le prove di Vulkan con il Wine 11.23 di WineHQ su Linux e la scheda finta di Mesa (lavapipe): dicono se i programmi di prova sono giusti.   linux.sh PROGRAMMI REGISTRI
set -u; P=$(cd "$1" && pwd); mkdir -p "$2"; R=$(cd "$2" && pwd); export WINEPREFIX="$PWD/pfx" WINEDEBUG=-all WINEDLLOVERRIDES='winemenubuilder.exe=d;mscoree,mshtml='; e=0
entro() { timeout -k 5 "$@"; }
wineboot -i > /dev/null 2>&1; wineserver -w
for b in 64 32; do
    echo "== $b bit"; entro 300 wine "$P/prova-vulkan$b.exe" "Z:$R/prova-vulkan$b.txt" > /dev/null 2> "$R/prova-vulkan$b.log"; r=$?; cat "$R/prova-vulkan$b.txt"; [ $r = 0 ] || { echo "uscita $r"; e=1; }
    entro 90 wine "$P/vulkaninfo$b.exe" > "$R/vulkaninfo$b.txt" 2>&1; r=$?; echo "vulkaninfo $b: uscita $r, $(wc -l < "$R/vulkaninfo$b.txt") righe, $(grep -cE '^\s*VK_[A-Z]+_' "$R/vulkaninfo$b.txt") estensioni, $(grep -m1 -oE 'driverInfo .*' "$R/vulkaninfo$b.txt")"; [ $r = 0 ] || { tail -5 "$R/vulkaninfo$b.txt"; e=1; }
    entro 90 wine "$P/vkcube$b.exe" --c 200 --suppress_popups > "$R/vkcube$b.txt" 2>&1; r=$?; echo "vkcube $b, 200 fotogrammi: uscita $r"; [ $r = 0 ] || { head -5 "$R/vkcube$b.txt"; e=1; }
done
echo "== vkQuake con LibreQuake"; cd "$P/vkquake" || exit 1
entro 150 wine vkQuake.exe -nosound -condebug -window -width 640 -height 480 +timedemo demo1 > "$R/vkquake.txt" 2>&1 & sleep 100; xwd -root -silent | convert xwd:- "$R/vkquake.png" 2>/dev/null; wineserver -k; wait
find . -newer "$R/vkcube32.txt" -type f; cat ./qconsole.log id1/qconsole.log 2>/dev/null | tail -40; tail -5 "$R/vkquake.txt"; exit $e
