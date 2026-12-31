#!/bin/bash
# Le prove di Vulkan con il Wine 11.23 di WineHQ su Linux e la scheda finta di Mesa (lavapipe): dicono se i programmi di prova sono giusti.   linux.sh PROGRAMMI REGISTRI
set -u; P=$(cd "$1" && pwd); mkdir -p "$2"; R=$(cd "$2" && pwd); export WINEPREFIX="$PWD/pfx" WINEDEBUG=-all WINEDLLOVERRIDES='winemenubuilder.exe=d;mscoree,mshtml='; e=0
entro() { timeout -k 5 "$@"; }
wineboot -i > /dev/null 2>&1; wineserver -w
[ -z "${SOLO_QUAKE:-}" ] && for b in 64 32; do
    echo "== $b bit"; entro 300 wine "$P/prova-vulkan$b.exe" "Z:$R/prova-vulkan$b.txt" > /dev/null 2> "$R/prova-vulkan$b.log"; r=$?; cat "$R/prova-vulkan$b.txt"; [ $r = 0 ] || { echo "uscita $r"; e=1; }
    entro 90 wine "$P/vulkaninfo$b.exe" -o "Z:$R/vulkaninfo$b.txt" > "$R/vulkaninfo$b.log" 2>&1; r=$?; echo "vulkaninfo $b: uscita $r, $(wc -l < "$R/vulkaninfo$b.txt") righe, $(grep -cE '^\s*VK_[A-Z]+_' "$R/vulkaninfo$b.txt") estensioni, $(grep -m1 -oE 'driverInfo .*' "$R/vulkaninfo$b.txt")"; [ $r = 0 ] || { tail -5 "$R/vulkaninfo$b.txt"; e=1; }
    entro 90 wine "$P/vkcube$b.exe" --c 200 --suppress_popups > "$R/vkcube$b.txt" 2>&1; r=$?; echo "vkcube $b, 200 fotogrammi: uscita $r"; [ $r = 0 ] || { head -5 "$R/vkcube$b.txt"; e=1; }
done
for b in 64 32; do entro 60 wine "$P/dodici$b.exe" 2> /dev/null; done
echo "== vkQuake con LibreQuake"; cd "$P/vkquake" || exit 1; i=0; f=""; t=$(date +%s); U="$WINEPREFIX/drive_c/users"; openbox > /dev/null 2>&1 & ob=$!
sleep 2
( WINEDEBUG=err+all,fixme-all entro 330 wine vkQuake.exe -condebug -nosound -window -width 640 -height 480 +vid_vsync 0 +timedemo demo1 > "$R/vkquake.txt" 2>&1; echo "vkQuake finisce con $? dopo $(($(date +%s) - t)) s" ) &
until [ -n "$f" ] || [ $i -ge 300 ] || { [ $i -ge 30 ] && ! pgrep -f 'vkQuake.exe -condebug' > /dev/null; }; do sleep 5; i=$((i + 5)); f=$(find "$U" -name qconsole.log -exec cat {} + | tr -d '\r' | grep -aE 'frames .*seconds .*fps' | tail -1)
    case $i in 20|60|120|200) xwd -root -silent | convert xwd:- "$R/vkquake-$i.png"; echo "$i s: colori diversi $(identify -format %k "$R/vkquake-$i.png"), processore $(ps -eo pcpu,args | grep '[v]kQuake.exe' | sort -rn | head -1 | cut -c1-6)"; xdotool search --name -- . getwindowname 2>/dev/null | sort | uniq -c | head -5; xdotool mousemove 400 300 click 1 ;; esac; done
[ -n "$f" ] || { pid=$(pgrep -f 'vkQuake.exe' | tail -1); sudo timeout 60 gdb -batch -p "$pid" -ex 'thread apply all bt 12' > "$R/fili.txt" 2>&1; }
[ -n "$f" ]; r=$?; echo "vkQuake: ${f:-non finisce} ($(($(date +%s) - t)) s, uscita $r)"; [ $r = 0 ] || e=1; find "$U" -name qconsole.log -exec cat {} \; | sed -n '1,6p;45,120p'; wineserver -k; kill $ob; wait; grep -n 'code=c0000005\|code=80000003\|code=c0000[0-9a]*[1-9]' "$R/vkquake.txt" | head; echo ...; tail -40 "$R/vkquake.txt" | cut -c1-200
# dove cade: gdb attaccato al gioco, si ferma quando il processore salta a zero
if [ $e = 1 ] && [ -n "${SOLO_QUAKE:-}" ]; then
    cat > "$R/../g.py" <<'P'
import gdb, time
for c in ("set pagination off", "handle all nostop noprint pass", "handle SIGSEGV stop print pass"): gdb.execute(c)
gdb.execute("continue")
for n in range(4000):
    if not gdb.selected_inferior().pid: break
    f = gdb.newest_frame()
    if f.pc() < 0x10000:
        print("== caduto, filo", gdb.selected_thread().name); gdb.execute("info registers rip rsp rax rdi rsi rdx"); sp = int(f.read_register("rsp"))
        gdb.execute("x/2a $rsp"); gdb.execute("set $rip = *(long*)$rsp"); gdb.execute("set $rsp = $rsp + 8"); gdb.execute("bt 14"); gdb.execute("x/12i $rip-40"); break
    gdb.execute("continue")
P
    cd "$P/vkquake" || exit 1; export DEBUGINFOD_URLS=https://debuginfod.ubuntu.com; openbox > /dev/null 2>&1 & ob=$!
    entro 280 wine vkQuake.exe -nosound -window -width 640 -height 480 +vid_vsync 0 +timedemo demo1 > /dev/null 2>&1 &
    sleep 6; pid=$(pgrep -f 'vkQuake.exe -nosound' | tail -1); sudo -E timeout -k 5 250 gdb -batch -iex "set debuginfod enabled on" -p "$pid" -x "$R/../g.py" > "$R/gdb.txt" 2>&1; sed -n '/^== caduto/,$p' "$R/gdb.txt" | cut -c1-240 | head -60; tail -3 "$R/gdb.txt"; wineserver -k; kill $ob
fi
# lo stesso gioco per Linux, senza Wine: se cade anche lui è la scheda finta di Mesa, non Wine
curl -fsSL --retry 4 -o "$R/../vkq.AppImage" https://github.com/Novum/vkQuake/releases/download/1.38.0/vkQuake-1.38.0-x86_64.AppImage; echo "e034e35a4252773beddba048b85694b5029ec824338480aadc2bb54d57b9e8bd  $R/../vkq.AppImage" | sha256sum -c - || exit 1
chmod +x "$R/../vkq.AppImage"; openbox > /dev/null 2>&1 & ob=$!; mkdir -p "$R/../casa"; HOME=$(cd "$R/../casa" && pwd) APPIMAGE_EXTRACT_AND_RUN=1 entro 100 "$R/../vkq.AppImage" -basedir "$P/vkquake" -nosound -window -width 640 -height 480 +vid_vsync 0 +timedemo demo1 > "$R/vkquake-linux.txt" 2>&1 & p=$!
sleep 15; xwd -root -silent | convert xwd:- "$R/vkquake-linux.png"; echo "senza Wine, 15 s: colori diversi $(identify -format %k "$R/vkquake-linux.png")"; wait $p; r=$?; echo "vkQuake per Linux, senza Wine: uscita $r"; tail -8 "$R/vkquake-linux.txt"; kill $ob
exit $e
