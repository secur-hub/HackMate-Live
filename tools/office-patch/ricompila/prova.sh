#!/bin/bash
# Che cosa fa lavorare il compilatore OpenGL di Apple quando una finestra Direct2D cambia misura: programmi creati da noi o lavoro suo?
#   prova.sh CARTELLA REGISTRI "varianti di d2d1" "modi" GIRI      CARTELLA: motore/, ridisegna.exe, conta-gl.dylib, opengl-processore.dylib, d2d1-VARIANTE.dll
set -u
W=$(cd "$1" && pwd); mkdir -p "$2"; R=$(cd "$2" && pwd); M="$W/motore"; G=${5:-10}
export WINEPREFIX="$W/pfx" WINEDLLOVERRIDES='winemenubuilder.exe=d;mscoree,mshtml=' WINEDEBUG=err+all,fixme-all WINEMSYNC=1 WINEDLLPATH_FIRST="$M/lib/wine-wined3d"
cpu() { ps -axo time=,comm= | awk '/CVMCompiler$/{split($1,a,":"); s+=a[1]*60+a[2]} END{printf "%.2f", s}'; }
calmo() { local a b n=0; a=$(cpu); for _ in $(seq 60); do sleep 1; b=$(cpu); [ "$a" = "$b" ] && n=$((n + 1)) || n=0; a=$b; [ $n -lt 2 ] || break; done; echo "$a"; }     # fermo da due secondi, o un minuto al massimo
monta() { local d; for d in "$M/lib/wine/x86_64-windows" "$WINEPREFIX/drive_c/windows/system32"; do cp "$W/d2d1-$1.dll" "$d/d2d1.nuovo" && mv -f "$d/d2d1.nuovo" "$d/d2d1.dll" && cmp -s "$W/d2d1-$1.dll" "$d/d2d1.dll" || echo "ERRORE: d2d1 $1 non montata"; done; }
[ -d "$WINEPREFIX" ] || cp -R "$M/template" "$WINEPREFIX"
"$M/bin/wine" reg add 'HKCU\Software\Wine\Mac Driver' /v AllowSoftwareRendering /d y /f > /dev/null 2>&1; "$M/bin/wineserver" -p900
una() { # VARIANTE MODO
    local n="$2-$1" v p g a b t f; v="$W/via-$n"; mkdir -p "$v"; f="$R/$n.txt"; : > "$f"; a=$(calmo); t=
    DYLD_INSERT_LIBRARIES="$W/opengl-processore.dylib:$W/conta-gl.dylib" "$M/bin/wine" "$W/ridisegna.exe" "$2" "$G" "Z:$v" > "$f" 2> "$R/$n.log" < /dev/null & p=$!
    for g in $(seq 0 $((G - 1))); do
        for _ in $(seq ${ATTESA:-600}); do grep -q "^GIRO $g " "$f" && break; kill -0 $p 2>/dev/null || break; sleep 0.2; done
        grep -q "^GIRO $g " "$f" || { kill -0 $p 2>/dev/null && { echo "FERMO $n al giro $g"; "$M/bin/wineserver" -k; "$M/bin/wineserver" -p900; }; break; }
        b=$(calmo); t="$t $(awk "BEGIN{printf \"%.1f\", $b - $a}")"; a=$b; : > "$v/via-$g"
    done
    wait $p; echo "== $2, d2d1 $1, uscita $?"
    echo "   ms a giro:             $(tr -d '\r' < "$f" | awk '/^GIRO/{printf " %s", $3}')"
    echo "   compilatore Apple, s:  $t"
    # per ogni giro: compilati, di cui con un sorgente mai visto prima, e collegati
    tr -d '\r' < "$R/$n.log" | awk '/^GIRO/{if(g!="")r=r" "c"/"u"/"l; g=$2; c=u=l=0} /^HMLG C/{c++; tc++; tm+=$5; if(!($3 in v)){v[$3]=1; u++; tu++}} /^HMLG L/{l++; tl++; tn+=$3} /^HMLG X/{x++} /^HMLG D/{d++} END{print "   compilati/nuovi/collegati:" r; printf "   totale: %d disegni, %d compilati (%.0f ms), %d sorgenti diversi, %d collegati (%.0f ms), %d contesti\n", d, tc, tm, tu, tl, tn, x}'
    tr -d '\r' < "$f" | grep -E '^ERRORE'; grep -aE 'err:' "$R/$n.log" | sed -E 's/^[0-9a-f]+://; s/0x[0-9a-f]+/#/g' | sort | uniq -c | sort -rn | head -3 | cut -c1-200
}
# con SORGENTI si salvano gli shader scritti da wined3d; con CHIAMATE l'elenco delle chiamate OpenGL di un fotogramma
[ -z "${SORGENTI:-}" ] || { mkdir -p "$SORGENTI"; HML_SORGENTI=$(cd "$SORGENTI" && pwd); export HML_SORGENTI; }
# con CPU=segna-cpu si guarda disegno per disegno quale stato nuovo fa ripartire il compilatore di Apple
if [ -n "${CPU:-}" ]; then "$CPU" "$W/cpu" & CP=$!; trap "kill $CP" EXIT; sleep 2; export HML_CPU="$W/cpu"; fi
for m in $4; do for v in $3; do monta "$v"; una "$v" "$m"; done; done
if [ -n "${CHIAMATE:-}" ]; then
    mkdir -p "$W/via-c"; : > "$W/via-c/via-0"; : > "$W/via-c/via-1"
    DYLD_INSERT_LIBRARIES="$W/opengl-processore.dylib" WINEDEBUG=+opengl "$M/bin/wine" "$W/ridisegna.exe" fermo 2 "Z:$W/via-c" > /dev/null 2> "$R/chiamate.grezze" < /dev/null
    tr -d '\r' < "$R/chiamate.grezze" | awk '/^GIRO 1/{v=1} /^GIRO fine/{v=0} v' | grep -aE 'trace:opengl:gl|GIRO' | sed -E 's/^[0-9a-f]+:trace:opengl://' > "$R/chiamate.txt"; rm "$R/chiamate.grezze"
    echo "== chiamate OpenGL nel secondo giro"; awk '{print $1}' "$R/chiamate.txt" | sort | uniq -c | sort -rn | head -70
    echo "== fra gli ultimi disegni"; tail -400 "$R/chiamate.txt" | cut -c1-170
fi
"$M/bin/wineserver" -k; echo "PROVE FINITE"
