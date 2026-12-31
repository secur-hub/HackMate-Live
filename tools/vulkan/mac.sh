#!/bin/bash
# Le prove di Vulkan su un Mac con il nostro motore.   mac.sh MOTORE PROGRAMMI REGISTRI NOME [GIRI]
# MOTORE: cartella con bin/wine e template. Le variabili sono quelle dell'ambiente Giochi dell'app. Esce con 1 se una prova non riesce.
# Con SOLO_CONTROLLO=1 (il motore di prima) si guarda soltanto se Vulkan risponde.
set -u; M=$(cd "$1" && pwd); P=$(cd "$2" && pwd); mkdir -p "$3/foto"; R=$(cd "$3" && pwd); N=$4; e=0; q=$(cd "$(dirname "$0")" && pwd)
[ -x "$R/../colori" ] || clang -arch x86_64 -fobjc-arc -O2 -Wno-deprecated-declarations -o "$R/../colori" "$q/colori.m" -framework Cocoa || exit 1
K="$R/../colori"; export WINEPREFIX="$PWD/pfx-$N" WINEMSYNC=1 WINEDEBUG="${WINEDEBUG:-err+all,fixme-all}" WINEDLLOVERRIDES='winemenubuilder.exe=d;mscoree,mshtml=' DXMT_LOG_PATH=none
[ -d "$WINEPREFIX" ] || cp -cR "$M/template" "$WINEPREFIX"
entro() { perl -e 'alarm shift; exec @ARGV' "$@"; }
W() { local s=$1; shift; if [ -f "$M/lib/winbridge.dylib" ]; then DYLD_INSERT_LIBRARIES="$M/lib/winbridge.dylib" entro "$s" "$M/bin/wine" "$@"; else entro "$s" "$M/bin/wine" "$@"; fi; }
spegni() { "$M/bin/wineserver" -k; "$M/bin/wineserver" -w; } 2>/dev/null
esito() { if [ "$1" = 0 ]; then echo "ok  $N $2"; else echo "NO  $N $2"; e=1; fi; }
righe() { LC_ALL=C grep -aE 'err:|Assert|assert|mvk-error|SPIR|Metal' "$1" | sed -E 's/0x[0-9a-fA-F]+/0x/g; s/^[0-9a-f]{4}://' | cut -c1-220 | sort | uniq -c | sort -rn | head -"${2:-8}"; }
echo "== $N, scheda di MoltenVK: $(cat "$M/lib/wine/x86_64-unix/vulkan/icd.d/MoltenVK_icd.json" 2>/dev/null | tr -d ' \n')"
if [ -n "${SOLO_CONTROLLO:-}" ]; then for b in 64 32; do W 90 "$P/prova-vulkan$b.exe" "Z:$R/$N-$b.txt" -solo-scheda > /dev/null 2>&1 < /dev/null; cat "$R/$N-$b.txt"; W 60 "$P/dodici$b.exe" 2> /dev/null | tr -d '\r'; done; spegni; exit 0; fi
W 90 "$P/prova-vulkan64.exe" "Z:$R/$N-prima.txt" -solo-scheda > /dev/null 2> "$R/$N-prima.log" < /dev/null; u=$?; [ $u = 0 ] || { cat "$R/$N-prima.txt"; righe "$R/$N-prima.log"; esito 1 "Vulkan non risponde (uscita $u): il resto non si prova"; spegni
    for w in "" "$M/lib/winbridge.dylib"; do echo "-- lldb${w:+, con winbridge}"; CROLLO="$M/bin/wine $P/prova-vulkan64.exe Z:$R/$N-lldb.txt -solo-scheda" CROLLO_INSERISCI=$w entro 240 lldb -b -o "command script import $q/crollo.py" < /dev/null > "$R/$N-lldb${w:+-winbridge}.txt" 2>&1; grep -v 'VK_' "$R/$N-lldb${w:+-winbridge}.txt" | cut -c1-200 | head -150; spegni; done; exit 1; }
for b in 64 32; do
    for g in $(seq "${5:-1}"); do
        echo "-- prova-vulkan, $b bit, giro $g"; T="$R/$N-$b-$g.txt"; rm -f "$T"
        ( W 300 "$P/prova-vulkan$b.exe" "Z:$T" -tieni 9 > /dev/null 2> "$R/$N-$b-$g.log" < /dev/null; echo $? > "$R/uscita" ) & p=$!
        for c in 'cubo fermo' 'schermo intero fermo'; do
            i=0; until grep -q "^    $c" "$T" 2>/dev/null || ! kill -0 $p 2>/dev/null || [ $i -ge 240 ]; do sleep 1; i=$((i + 1)); done; sleep 3
            v=$("$K" "$R/foto" "$N-$b-$g-${c%% *}" | sort -t' ' -k2 | grep -a 'Prova Vulkan' | head -1); echo "  da fuori, $c: $v"
            echo "$v" | awk '{split($2, a, "="); split($3, b, "="); split($4, c, "="); exit !(a[2] > 10 && b[2] > 8 && c[2] > 35)}'; esito $? "$b bit, da fuori: $c, il cubo si vede con i colori giusti"
        done; wait $p; cat "$T"; u=$(cat "$R/uscita"); esito "$u" "$b bit, prova-vulkan (uscita $u)"; righe "$R/$N-$b-$g.log"; spegni
    done
    W 90 "$P/vulkaninfo$b.exe" -o "Z:$R/$N-vulkaninfo$b.txt" > "$R/$N-vulkaninfo$b.log" 2>&1 < /dev/null; u=$?; esito $u "$b bit, vulkaninfo: $(wc -l < "$R/$N-vulkaninfo$b.txt" | tr -d ' ') righe, $(grep -cE '^[[:space:]]+VK_[A-Z]+_.*extension revision' "$R/$N-vulkaninfo$b.txt") estensioni, $(tr -d '\r' < "$R/$N-vulkaninfo$b.txt" | grep -m1 driverInfo | tr -s ' ')"
    W 120 "$P/vkcube$b.exe" --c 400 --suppress_popups > /dev/null 2> "$R/$N-vkcube$b.log" < /dev/null & p=$!; sleep 6; "$K" "$R/foto" "$N-vkcube$b" | sed 's/^/  vkcube: /'; wait $p; u=$?; esito $u "$b bit, vkcube di Khronos, 400 fotogrammi (uscita $u)"; [ $u = 0 ] || righe "$R/$N-vkcube$b.log"
    W 60 "$P/dodici$b.exe" 2> /dev/null < /dev/null | tr -d '\r'; spegni
done
for modo in "-window -width 800 -height 600" "-fullscreen"; do
    echo "-- vkQuake con LibreQuake ($modo)"; U="$WINEPREFIX/drive_c/users"; find "$U" -name qconsole.log -delete; cd "$P/vkquake" || exit 1
    # shellcheck disable=SC2086
    W 240 vkQuake.exe -condebug -nosound $modo +vid_vsync 0 +timedemo demo1 > "$R/$N-vkquake.txt" 2>&1 < /dev/null & p=$!; cd - > /dev/null || exit 1
    i=0; visto=""; f=""; until [ -n "$f" ] || ! kill -0 $p 2>/dev/null || [ $i -ge 200 ]; do sleep 2; i=$((i + 2)); v=$("$K" "$R/foto" "$N-vkquake${modo%% *}" | sort -t= -k6 -n | tail -1); [ "$v" = "nessuna finestra" ] || visto=$v; f=$(find "$U" -name qconsole.log -exec cat {} + | tr -d '\r' | grep -aE 'frames .*seconds .*fps' | tail -1); done
    echo "  finestra: $visto"; [ -n "$f" ]; esito $? "vkQuake ${modo%% *}, una partita registrata: ${f:-non finisce} ($i s)"
    find "$U" -name qconsole.log -exec cat {} + | tr -d '\r' > "$R/$N-vkquake${modo%% *}-qconsole.txt"; [ -n "$f" ] || { tail -12 "$R/$N-vkquake${modo%% *}-qconsole.txt"; righe "$R/$N-vkquake.txt"; }
    kill $p 2>/dev/null; spegni; wait $p 2>/dev/null
done
exit $e
