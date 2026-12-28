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
    for n in 1; do
        echo "PILE $1: processo $pid, processore $(ps -o %cpu= -p "$pid" | tr -d ' ')%, tempo $(ps -o time= -p "$pid" | tr -d ' ')"
        echo "$pid" > "$W/chiedi/$1-$n.nuovo"; mv "$W/chiedi/$1-$n.nuovo" "$W/chiedi/$1-$n.pid"
        for _ in $(seq 170); do [ -f "$W/chiedi/$1-$n.fatto" ] && break; sleep 1; done
        [ -f "$W/chiedi/$1-$n.txt" ] && cp "$W/chiedi/$1-$n.txt" "$R/pila-$1-$n.txt"
    done
    [ ! -f "$R/pila-$1-1.txt" ] || head -230 "$R/pila-$1-1.txt" | sed 's/^/MAC /'
}
una() { # NOME PROGRAMMA ARGOMENTO SECONDI_PRIMA_DELLE_PILE MASSIMO [variabili...]
    local n=$1 g=$2 a=$3 prima=$4 max=$5 f="$R/$1.txt" p t0 s prese= e; shift 5; t0=$(adesso); : > "$f"
    env DYLD_INSERT_LIBRARIES="$W/opengl-processore.dylib$TR" ${1:+"$@"} "$W/motore/bin/wine" "$W/$g" "$a" > "$f" 2> "$R/$n.log" < /dev/null & p=$!
    while kill -0 $p 2>/dev/null; do
        sleep 1; s=$(($(adesso) - t0))
        if [ -n "$PILE" ] && [ -z "$prese" ] && { grep -q '^FERMO' "$f" || [ $s -ge "$prima" ]; }; then prese=1; echo "FERMA $n a $s s: $(tr -d '\r' < "$f" | tail -1 | cut -c1-300)"; pile "$n" "$g"; fi
        [ $s -lt "$max" ] || { echo "CHIUSA $n dopo $s s"; "$W/motore/bin/wineserver" -k; sleep 2; kill -9 $p 2>/dev/null; break; }
    done
    wait $p 2>/dev/null; e=$?; echo "ESITO $n uscita $e in $(($(adesso) - t0)) s${prese:+, pile prese}"
    tr -d '\r' < "$f" | grep -E '^(TEMPI|FERMO|RIPRESO|SCADUTO|ERRORE|Present)|     .*(ms|riga)' | cut -c1-260
    grep -aE 'err:' "$R/$n.log" | sed -E 's/^[0-9a-f]+://; s/0x[0-9a-f]+|[0-9A-F]{8,}/#/g' | sort | uniq -c | sort -rn | cut -c1-190 | head -4
    grep -a '^HMLT' "$R/$n.log" | head -45
}
# Ogni modo si puo' scrivere MODO:VARIANTI:VOLTE. Le varianti, separate da virgole, sono i numeri delle winemac-N.so (0 = senza patch nostre)
# e si alternano a ogni volta, cosi' girano nelle stesse condizioni. Senza varianti si usa l'ultima. Con «p» davanti, se si ferma si prendono le pile.
ultima=$(ls "$W" | sed -n 's/^winemac-\([0-9]*\)\.so$/\1/p' | sort -n | tail -1); montata=
monta() { [ "$montata" = "$1" ] || { local d="$W/motore/lib/wine/x86_64-unix/winemac.so"; cp "$W/winemac-$1.so" "$d.nuovo" && mv -f "$d.nuovo" "$d" && montata=$1; }; }
monta "$ultima"; echo "winemac.so: varianti $(cd "$W" && ls winemac-*.so | tr '\n' ' '), di norma la $ultima"
# traccia.dylib si usa solo se con lei il programma parte ancora
TR=":$W/traccia.dylib"; DYLD_INSERT_LIBRARIES="$W/opengl-processore.dylib$TR" w "$W/blocco.exe" 2>/dev/null < /dev/null | grep -q muove || TR=; echo "traccia: ${TR:-no}"
PILE=1
case " $modi " in *" prove "*|"  ") for n in $(cat "$W/prove.txt"); do una "$n" prove64.exe "$n" 60 150; done; modi=${modi/prove/} ;; esac
if [ -z "${modi// /}" ]; then
    modi=$(w "$W/blocco.exe" 2>/dev/null < /dev/null | tr -d '\r')
fi
for v in $modi; do
    IFS=: read -r m r q <<< "$v"; r=${r:-p$ultima}
    # «b32=NOME» o «b64=NOME»: una prova di prove32.exe o prove64.exe da sola, con le pile se dopo 20 s non ha finito
    case $m in b32=*|b64=*)
        for i in $(seq "${q:-1}"); do for x in ${r//,/ }; do
            PILE=1; monta "$x"; o=$(una "${m/=/-}-$x-$i" "prove${m:1:2}.exe" "${m#*=}" 20 230); prese=$(grep -c '^FERMA' <<< "$o")
            e=$(sed -n 's/^ESITO .* uscita \([0-9]*\) in .*/\1/p' <<< "$o"); [ "$prese" = 0 ] || e=FERMA; case $e in 0) e=ok ;; FERMA) ;; *) e="NO-$e" ;; esac
            echo "${m/=/-} winemac-$x $e" >> "$R/conta-prove.txt"; [ $e = ok ] || echo "$o"
        done; done; continue ;;
    esac
    for i in $(seq "${q:-1}"); do for x in ${r//,/ }; do
        PILE=; subito=1; ferma=8; max=100; case $x in p*) PILE=1; subito=; ferma=20; max=280 ;; esac
        monta "${x#p}"; una "blocco-$m-$x-$i" blocco.exe "$m" 260 "$((max + 40))" HML_FERMO=$ferma HML_MAX=$max ${subito:+HML_SUBITO=1}
    done; done
done
"$W/motore/bin/wineserver" -k; 
# quante volte e' arrivato in fondo ogni modo con ogni rimedio
for f in "$R"/[0-9b]*.txt; do n=$(basename "$f" .txt); case $n in blocco-*) ;; *) continue ;; esac; if grep -aq 'in system thread' "${f%.txt}.log"; then e=CADUTO; elif grep -q '^FINE' "$f"; then e=ok; elif grep -q '^SCADUTO' "$f"; then e=FERMO; else e=CHIUSO; fi; echo "${n%-*} $e"; done | sort | uniq -c | sed 's/^/CONTA/'
[ ! -f "$R/conta-prove.txt" ] || sort "$R/conta-prove.txt" | uniq -c | sed 's/^/CONTA/'
echo "GIRI FINITI"
