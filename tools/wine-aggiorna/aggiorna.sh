#!/bin/bash
# Il motore nuovo sopra uno che c'è già, come fa chi aggiorna, con un prefisso già usato.
#   aggiorna.sh BASE NUOVO PROVE REGISTRI       BASE: cartella con bin/wine; NUOVO: il pacchetto con monta.sh; PROVE: prova-avvio64.exe e prova-avvio32.exe
# Prima si guarda se la base da sola apre finestre, poi si monta, si aggiorna il prefisso e si accende Wine più volte. Esce con 1 se una finestra non si apre.
set -u
base=$(cd "$1" && pwd); nuovo=$(cd "$2" && pwd); prove=$(cd "$3" && pwd); mkdir -p "$4"; reg=$(cd "$4" && pwd); e=0
export WINEPREFIX="$reg/pfx" WINEMSYNC=1 WINEDEBUG=err+all,fixme-all WINEDLLOVERRIDES='winemenubuilder.exe=d;mscoree,mshtml='
ws="$base/bin/wineserver"; aggiunta=""; com=0 comprima=0
entro() { local t=$1 p j=0; shift; "$@" & p=$!; while kill -0 $p 2> /dev/null && [ $j -lt "$t" ]; do sleep 1; j=$((j + 1)); done; kill -9 $p 2> /dev/null; wait $p 2> /dev/null; }
wine() { if [ -n "$aggiunta" ]; then DYLD_INSERT_LIBRARIES="$aggiunta" "$base/bin/wine" "$@"; else "$base/bin/wine" "$@"; fi; }
spegni() { "$ws" -k 2> /dev/null; sleep 2; }
guasto() { # che cosa sta facendo explorer
    local p; echo "   -- $1: programmi"; ps -axo pid,etime,args | grep -iE '\.exe|wineserver' | grep -v grep | cut -c1-120 | sed 's/^/   /'
    p=$(pgrep -f 'explorer.exe.*/desktop' | head -1); [ -z "$p" ] || { echo "   -- explorer"; sudo sample "$p" 1 -mayDie 2> /dev/null | awk '/^Call graph/{v=1;next} /^Total number/{v=0} v' | cut -c1-150 | head -60; }
    grep -hv winemenubuilder "$reg"/*.err | sort | uniq -c | sort -rn | cut -c1-220 | head -12; }
apri() { # NOME
    local b r; for b in 64 32; do entro 90 wine "$prove/prova-avvio$b.exe" "$1" > "$reg/uscita.txt" 2>> "$reg/$1.err" < /dev/null; r=$(tr -d '\r' < "$reg/uscita.txt"); echo "   ${r:-NO $1 $b bit: non ha scritto niente}"
        case $r in ok*) ;; *) e=1; guasto "$1-$b";; esac; done; }

rm -rf "${reg:?}/pfx"; if [ -d "$base/template" ]; then cp -cR "$base/template" "$WINEPREFIX"; else wine wineboot --init > "$reg/crea.err" 2>&1 < /dev/null; "$ws" -w; fi
echo "== la base da sola"; apri base
entro 60 wine "$prove/prova-avvio64.exe" metti > "$reg/uscita.txt" 2> /dev/null < /dev/null; tr -d '\r' < "$reg/uscita.txt"
acceso() { # NOME: le finestre dei programmi, poi quella e la classe COM del servizio automatico
    local i f s; apri "$1"; for i in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15; do [ ! -s "$WINEPREFIX/drive_c/hml-com.txt" ] || [ ! -s "$WINEPREFIX/drive_c/hml-servizio.txt" ] || break; sleep 2; done
    for f in servizio com; do s=$(tr -d '\r' < "$WINEPREFIX/drive_c/hml-$f.txt" 2> /dev/null); echo "   ${s:-NO $f: non ha scritto niente}"; case $s in ok*) ;; *) [ $f$comprima = com1 ] || { e=1; guasto "$f-$1"; }; [ $f != com ] || com=1;; esac; done
    grep -hE 'RpcSs|1722|nodrv|explorer process' "$reg/$1.err" | sort | uniq -c | cut -c1-160; }
daccapo() { spegni; rm -f "$WINEPREFIX/drive_c/hml-servizio.txt" "$WINEPREFIX/drive_c/hml-com.txt"; }
daccapo; echo "== la base da sola, con il servizio"; acceso base-servizio
e=0; comprima=$com      # se la base non va, si vede; il giudizio è sul motore nuovo, e la classe COM conta solo se con la base andava
spegni; echo "== motore nuovo"; bash "$nuovo/monta.sh" "$base" "$WINEPREFIX" || exit 1
entro 60 wine regedit /S "$nuovo/office.reg" 2> /dev/null
for modo in giochi office; do
    if [ $modo = office ]; then export WINEDLLPATH_FIRST="$base/lib/wine-wined3d"; [ ! -f "$base/lib/winbridge.dylib" ] || aggiunta="$base/lib/winbridge.dylib"; fi
    for g in 1 2 3; do
        daccapo; echo "== $modo, accensione $g"
        [ $g != 3 ] || entro 60 wine net start SamSs > /dev/null 2>&1 < /dev/null      # la terza volta parte per primo un programma senza finestre
        acceso "$modo-$g"
    done
done
spegni; echo "== esito: $([ $e = 0 ] && echo tutto bene || echo da guardare)"; exit $e
