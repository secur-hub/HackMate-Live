#!/bin/bash
# Fa girare prove64.exe una prova per volta e blocco.exe un modo per volta; se qualcosa si ferma prende le pile dei fili.
#   gira.sh CARTELLA REGISTRI [modi di blocco.exe]      CARTELLA contiene motore/, prove64.exe, blocco.exe, opengl-processore.dylib
# Le pile dal lato Mac le prende aiuto.sh, che gira come root. Serve lo stesso su macOS 15 e 27, per confrontare i tempi.
set -u
W=$(cd "$1" && pwd); mkdir -p "$2"; R=$(cd "$2" && pwd); shift 2; modi="$*"; mkdir -p "$W/chiedi"
export WINEPREFIX="$W/pfx" WINEDLLOVERRIDES='winemenubuilder.exe=d;mscoree,mshtml=' WINEDEBUG=err+all,fixme-all
w() { "$W/motore/bin/wine" "$@"; }
adesso() { date +%s; }
[ -d "$WINEPREFIX" ] || cp -R "$W/motore/template" "$WINEPREFIX"
w reg add 'HKCU\Software\Wine\Mac Driver' /v AllowSoftwareRendering /d y /f > /dev/null 2>&1
"$W/motore/bin/wineserver" -p60
# un comando con un tempo massimo: macOS non ha «timeout»
entro() { local t=$1 p i=0; shift; "$@" & p=$!; while kill -0 $p 2>/dev/null; do sleep 1; i=$((i + 1)); [ $i -lt "$t" ] || { kill -9 $p 2>/dev/null; break; }; done; wait $p 2>/dev/null; }
pile() { # NOME PROGRAMMA
    local pid n; pid=$(ps -axo pid=,command= | grep -F "$2" | grep -vE 'grep|bash|/bin/sh|sudo' | awk '{print $1}' | tail -1)
    [ -n "$pid" ] || { echo "PILE $1: processo non trovato"; return; }
    for n in 1 2; do
        echo "PILE $1: processo $pid, processore $(ps -o %cpu= -p "$pid" | tr -d ' ')%, tempo $(ps -o time= -p "$pid" | tr -d ' ')"
        echo "$pid" > "$W/chiedi/$1-$n.nuovo"; mv "$W/chiedi/$1-$n.nuovo" "$W/chiedi/$1-$n.pid"
        for _ in $(seq 60); do [ -f "$W/chiedi/$1-$n.fatto" ] && break; sleep 1; done
        [ -f "$W/chiedi/$1-$n.txt" ] && cp "$W/chiedi/$1-$n.txt" "$R/pila-$1-$n.txt"; sleep 8
    done
    printf 'info process\nquit\n' > "$W/c.txt"; entro 40 w winedbg --file "Z:$W/c.txt" > "$W/processi.txt" 2>/dev/null < /dev/null
    n=$(tr -d '\r' < "$W/processi.txt" | grep -F "$2" | grep -oE '[0-9a-f]{8}' | head -1)
    [ -n "$n" ] || { echo "PILE $1: winedbg non lo trova"; return; }
    printf 'attach 0x%s\ninfo share\nbt all\ndetach\nquit\n' "$n" > "$W/c.txt"; entro 90 w winedbg --file "Z:$W/c.txt" > "$R/winedbg-$1.txt" 2>&1 < /dev/null
    # che cosa stanno facendo i fili, in breve
    sed -n '/Backtrace\|^=>\|^  *[0-9]* 0x/p' "$R/winedbg-$1.txt" | tr -d '\r' | cut -c1-150 | awk '/Backtrace/{n=0} n++<9' | head -120 | sed 's/^/DBG /'
    [ ! -f "$R/pila-$1-1.txt" ] || head -170 "$R/pila-$1-1.txt" | sed 's/^/MAC /'
}
una() { # NOME PROGRAMMA ARGOMENTO SECONDI_PRIMA_DELLE_PILE MASSIMO [variabile]
    local f="$R/$1.txt" p t0 s prese= e; t0=$(adesso); : > "$f"
    env DYLD_INSERT_LIBRARIES="$W/opengl-processore.dylib" ${6:+"$6"} "$W/motore/bin/wine" "$W/$2" "$3" > "$f" 2> "$R/$1.log" < /dev/null & p=$!
    while kill -0 $p 2>/dev/null; do
        sleep 1; s=$(($(adesso) - t0))
        if [ -z "$prese" ] && { grep -q '^FERMO' "$f" || [ $s -ge "$4" ]; }; then prese=1; echo "FERMA $1 a $s s: $(tr -d '\r' < "$f" | tail -1 | cut -c1-300)"; pile "$1" "$2"; fi
        [ $s -lt "$5" ] || { echo "CHIUSA $1 dopo $s s"; "$W/motore/bin/wineserver" -k; sleep 2; kill -9 $p 2>/dev/null; break; }
    done
    wait $p 2>/dev/null; e=$?; echo "ESITO $1 uscita $e in $(($(adesso) - t0)) s${prese:+, pile prese}"
    tr -d '\r' < "$f" | grep -E '^(TEMPI|FERMO|RIPRESO|SCADUTO|FINE|ERRORE|Present)|     .*(ms|riga)' | cut -c1-260
    grep -aE 'err:' "$R/$1.log" | sed -E 's/^[0-9a-f]+://; s/0x[0-9a-f]+|[0-9A-F]{8,}/#/g' | sort | uniq -c | sort -rn | cut -c1-190 | head -4
    [ -z "$prese" ]
}
if [ -z "$modi" ]; then
    for n in $(cat "$W/prove.txt"); do una "$n" prove64.exe "$n" 60 150; done
    modi=$(w "$W/blocco.exe" 2>/dev/null < /dev/null | tr -d '\r')
fi
for m in $modi; do
    una "blocco-$m" blocco.exe "$m" 260 280 || una "blocco-$m-csmt0" blocco.exe "$m" 260 280 WINED3D_CONFIG=csmt=0 || true
done
"$W/motore/bin/wineserver" -k; echo "GIRI FINITI"
