#!/bin/bash
# La prova del nome del computer, sorvegliata: con il DNS muto GitHub non sente più il Mac, e se la prova si ferma lì si perdono i registri.
#   nome-guardia.sh MINUTI_MUTO MINUTI_IN_TUTTO REGISTRO COMANDO...
# Oltre il tempo scrive che cosa era in corso e dove stavano i programmi di Wine, li ferma, rimette nome e DNS, ed esce con 3.
set -u
muto=$(($1 * 60)); tutto=$(($2 * 60)); reg=$3; shift 3
nome=$(hostname); s=$(networksetup -listallnetworkservices | tail -n +2 | head -1); d=$(networksetup -getdnsservers "$s" | grep -E '^[0-9]' | tr '\n' ' ')
echo "servizio di rete: $s; DNS di prima: ${d:-nessuno scritto a mano}"
"$@" > "$reg" 2>&1 & p=$!
inizio=$(date +%s); zitto=0; righe=0
mostra() { local n; n=$(wc -l < "$reg" | tr -d ' '); [ "$n" = "$righe" ] || { tail -n +$((righe + 1)) "$reg" | head -n $((n - righe)) | sed "s/^/$(date +%T) /"; righe=$n; }; }
while kill -0 $p 2> /dev/null; do
    sleep 5; mostra; ora=$(date +%s); perche=
    if networksetup -getdnsservers "$s" | grep -qx 127.0.0.1; then [ $zitto != 0 ] || zitto=$ora; else zitto=0; fi
    [ $zitto = 0 ] || [ $((ora - zitto)) -lt $muto ] || perche="il DNS è muto da $((ora - zitto)) s"
    [ $((ora - inizio)) -lt $tutto ] || perche="la prova dura da $((ora - inizio)) s"
    [ -n "$perche" ] || continue
    echo "GUARDIA: $perche; nome $(hostname)"; ps -axo pid,etime,state,command | grep -E 'wine|\.exe|prova-nome|dns' | grep -v grep | cut -c1-160
    for q in $(pgrep -f '\.exe|wineserver' | head -8); do
        echo "PILA $q $(ps -p "$q" -o command= | cut -c1-90)"; sudo sample "$q" 1 -mayDie 2> /dev/null | awk '/^Call graph/{v=1;next} /^Total number/{v=0} v' | cut -c1-150 | head -40
    done
    # prima la rete; poi si fermano le prove, non questa guardia, che ha «prova-nome.sh» fra i suoi argomenti
    sudo networksetup -setdnsservers "$s" ${d:-Empty}; sudo hostname "$nome"
    kill $p; pkill -9 -f 'prova-nome\.sh dentro'; pkill -9 -f '\.exe|wineserver'; sleep 5; mostra; exit 3
done
wait $p; e=$?; mostra; exit $e
