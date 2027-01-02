#!/bin/bash
# Quante volte si blocca un motore quando più fili muovono le finestre insieme.
#   prova.sh REGISTRI GIRI SECONDI "MODI" NOME=MOTORE [NOME=MOTORE...]      i motori si provano a turno, giro per giro; poi le forme, viste da fuori
# MOTORE: cartella con bin/wine e template. Scrive una riga «CONTA» per motore, modo e bit. Non decide se va bene: lo fa chi la chiama.
set -u; mkdir -p "$1"; R=$(cd "$1" && pwd); G=$2; T=$3; modi=$4; shift 4; q=$(cd "$(dirname "$0")" && pwd); P="$PWD/programmi"
export WINEMSYNC=1 WINEDEBUG=-all WINEDLLOVERRIDES='winemenubuilder.exe=d;mscoree,mshtml='
entro() { perl -e 'alarm shift; exec @ARGV' "$@"; }
pile() { # che cosa fanno i fili fermi: una volta sola per motore e modo
    local p; for p in $(pgrep -f "serrature(64|32)\.exe"); do sample "$p" 1 -mayDie -file "$R/$1-$p.txt" > /dev/null 2>&1
    grep -q win32u "$R/$1-$p.txt" 2>/dev/null || continue; echo "  -- pile, processo $p"
    grep -E 'Thread_|mutex|in win32u.so|in winemac.so' "$R/$1-$p.txt" | sed -E 's/load address 0x[0-9a-f]+ *//; s/^ +//' | cut -c1-120 | head -60; done; }
una() { # nome motore bit modo secondi
    local f="$R/$1-$4-$3-$n.txt" p i=0; WINEPREFIX="$PWD/pfx-$1" entro $(($5 + 90)) "$2/bin/wine" "$P/serrature$3.exe" "$4" "$5" > "$f" 2> "$f.log" < /dev/null & p=$!
    while kill -0 $p 2>/dev/null; do sleep 1; i=$((i + 1)); if grep -q BLOCCATO "$f" && [ ! -e "$R/pile-$1-$4-$3" ]; then : > "$R/pile-$1-$4-$3"; pile "$1-$4-$3"; fi; done; wait $p 2>/dev/null
    r=$(tr -d '\r' < "$f" | grep -E 'BLOCCATO|FINITO' | head -1); [ -n "$r" ] || r="CADUTO $4 ($(tail -1 "$f.log" | cut -c1-100))"
    echo "$1: $r"; echo "$1 $4 $3 $r" >> "$R/tutti.txt"; WINEPREFIX="$PWD/pfx-$1" "$2/bin/wineserver" -k 2>/dev/null; WINEPREFIX="$PWD/pfx-$1" "$2/bin/wineserver" -w; }
for x in "$@"; do [ -d "pfx-${x%%=*}" ] || cp -cR "${x#*=}/template" "pfx-${x%%=*}"; WINEPREFIX="$PWD/pfx-${x%%=*}" "${x#*=}/bin/wine" reg add 'HKCU\Software\Wine\Mac Driver' /v AllowSoftwareRendering /d y /f > /dev/null 2>&1; done     # qui OpenGL lo fa il processore
for n in $(seq "$G"); do for m in $modi; do for b in 64 32; do for x in "$@"; do una "${x%%=*}" "${x#*=}" $b "$m" "$T"; done; done; done; done
[ -z "${FORME:-}" ] || for x in "$@"; do for b in 64 32; do
    N=${x%%=*}; rm -f visto-*; f="$R/$N-forma-$b.txt"; WINEPREFIX="$PWD/pfx-$N" entro 900 "${x#*=}/bin/wine" "$P/serrature$b.exe" forma "$FORME" > "$f" 2>/dev/null < /dev/null & p=$!; k=1; ok=0; no=0
    while kill -0 $p 2>/dev/null; do
        v=$(tr -d '\r' < "$f" | awk -v k=$k '$1=="FORMA" && $2==k {print $3}'); [ -n "$v" ] || { sleep 0.2; continue; }
        screencapture -x -R 250,250,400,300 forma.png; sips -s format bmp forma.png --out forma.bmp > /dev/null
        if python3 "$q/forma.py" forma.bmp "$v"; then ok=$((ok + 1)); else no=$((no + 1)); [ $no -gt 3 ] || cp forma.png "$R/$N-$b-$k-$v.png"; fi; : > "visto-$k"; k=$((k + 1))
    done; grep -a BLOCCATO "$f"; echo "CONTA $N forma $b: giuste $ok, sbagliate $no, su $FORME"; WINEPREFIX="$PWD/pfx-$N" "${x#*=}/bin/wineserver" -k 2>/dev/null; WINEPREFIX="$PWD/pfx-$N" "${x#*=}/bin/wineserver" -w
done; done | tee "$R/forme.txt"
awk '{k=$1" "$2" "$3; if(!(k in v)) o[++n]=k; v[k]++; if($4=="BLOCCATO") b[k]++; if($4=="CADUTO") c[k]++; for(i=5;i<NF;i++) if($(i+1) ~ /^giri/) g[k]+=$i} END{for(i=1;i<=n;i++) print "CONTA "o[i]": prove "v[o[i]]", bloccate "b[o[i]]+0", cadute "c[o[i]]+0", giri "g[o[i]]+0}' "$R/tutti.txt" | tee "$R/conta.txt"
