#!/bin/bash
# Cronometro semplice dell'avvio dei programmi Windows con uno o più motori, a turno sullo stesso Mac.
#   misura.sh LAVORO GIRI PROGRAMMI VARIANTE...
#     LAVORO     cartella di lavoro (prefisso, installatori, registri)
#     GIRI       quante volte ogni misura (si tiene la mediana)
#     PROGRAMMI  id di tools/programmi-windows/prove/freeware/elenco.tsv separati da virgole (es. notepadpp,7zip,sumatra)
#     VARIANTE   nome=CARTELLA_WINE[,VAR=VALORE...]  la prima è quella di base; tutte le variabili di Wine non dette sono
#                quelle dell'app per l'ambiente Programmi (WINEMSYNC=1, WINEDEBUG=fixme-all, WINEDLLPATH_FIRST=.../wine-wined3d)
# A freddo: wineserver spento e cache dei file di macOS svuotata (purge). A caldo: wineserver acceso, programma appena chiuso.
# Il tempo è quello fino alla prima finestra nuova sullo schermo (conta-finestra, visto da fuori come lo vede chi usa il Mac).
# Con PROFILO=1, per ogni programma e variante, un avvio a freddo in più con i campioni di sample (programma e wineserver),
# le librerie caricate e le loro misure. Nei registri vanno solo numeri e nomi di funzioni.
set -uo pipefail
qui=$(cd "$(dirname "$0")" && pwd); L=$(mkdir -p "$1" && cd "$1" && pwd); GIRI=$2; IFS=, read -ra PROG <<< "$3"; shift 3
EL="$qui/../../programmi-windows/prove/freeware/elenco.tsv"; R="$L/registri"; mkdir -p "$R" "$L/scaricati"
CONTA="$L/conta-finestra"; MODULI="$L/moduli.exe"
entro() { perl -e 'alarm shift; exec @ARGV or exit 127' "$@"; }
# niente array associativi: il bash di macOS è il 3.2
put() { printf -v "$1_$2" %s "$3"; }; get() { local v="$1_$2"; echo "${!v:-}"; }
NOMI=()
for v in "$@"; do n=${v%%=*}; r=${v#*=}; NOMI+=("$n"); put DIR "$n" "${r%%,*}"; put VAR "$n" "$([ "$r" = "${r#*,}" ] || echo "${r#*,}" | tr , ' ')"; done
B=${NOMI[0]}
amb() { # variabili di una variante, come le mette l'app
    local d; d=$(get DIR $1); echo "WINEPREFIX=$L/pfx-$1 WINEMSYNC=1 WINEDLLOVERRIDES=winemenubuilder.exe=d WINEDEBUG=fixme-all DOTNET_DISABLE_GUI_ERRORS=1"
    [ ! -d "$d/lib/wine-wined3d" ] || echo "WINEDLLPATH_FIRST=$d/lib/wine-wined3d"; echo "$(get VAR $1)"; }
vino() { local n=$1; shift; env $(amb "$n" | tr '\n' ' ') "$(get DIR $n)/bin/wine" "$@"; }
spegni() { env $(amb "$1" | tr '\n' ' ') "$(get DIR $1)/bin/wineserver" -k 2>/dev/null; env $(amb "$1" | tr '\n' ' ') "$(get DIR $1)/bin/wineserver" -w 2>/dev/null; pkill -9 -f 'wine.*\.exe' 2>/dev/null; sleep 1; }
campo() { awk -F'\t' -v id="$1" -v c="$2" '$1==id {print $c}' "$EL"; }

sw_vers | tr '\n' ' '; sysctl -n machdep.cpu.brand_string hw.ncpu hw.memsize | tr '\n' ' '; uname -m; echo
for n in "${NOMI[@]}"; do echo "variante $n: $(get DIR $n) $(cat "$(get DIR $n)/versione.txt" 2>/dev/null) $(get VAR $n)"; done

for u in http://secure.globalsign.com/cacert/codesigningrootr45.crt http://secure.globalsign.com/cacert/gscodesigner2023.crt; do echo "intestazioni di $u:"; curl -sI --max-time 15 "$u" | grep -iE "^(HTTP|expires|cache-control|last-modified)" | sed "s/^/   /"; done
echo "== prefisso come lo crea l'app, con la variante $B, e programmi installati"
t=$(date +%s); vino $B wineboot --init > "$R/prefisso.txt" 2>&1; vino $B winecfg -v win11 >> "$R/prefisso.txt" 2>&1
[ ! -f "${OFFICE_REG:-}" ] || vino $B regedit /S "$OFFICE_REG" >> "$R/prefisso.txt" 2>&1
spegni $B; echo "prefisso nuovo: $(( $(date +%s) - t )) s"
for p in "${PROG[@]}"; do
    url=$(campo "$p" 7); sha=$(campo "$p" 8); tipo=$(campo "$p" 4); arg=$(campo "$p" 9); exe=$(campo "$p" 10); f="$L/scaricati/${url##*/}"
    [ -n "$url" ] && [ "$url" != - ] || { echo "$p: non è nell'elenco"; continue; }
    [ -f "$f" ] || curl -fsSL --retry 3 -o "$f" "$url"; echo "$sha  $f" | shasum -a 256 -c - > /dev/null || { echo "$p: impronta diversa"; continue; }
    t=$(date +%s)
    case $tipo in
        exe) entro 900 env $(amb $B | tr '\n' ' ') "$(get DIR $B)/bin/wine" "$f" $arg ;;
        msi) entro 1200 env $(amb $B | tr '\n' ' ') "$(get DIR $B)/bin/wine" msiexec /i "$f" $arg ;;
        zip) mkdir -p "$L/pfx-$B/drive_c/portatili/$p"; ditto -x -k "$f" "$L/pfx-$B/drive_c/portatili/$p" ;;
        file) mkdir -p "$L/pfx-$B/drive_c/portatili/$p"; cp "$f" "$L/pfx-$B/drive_c/portatili/$p/" ;;
    esac > "$R/installa-$p.txt" 2>&1
    spegni $B
    x=$(find "$L/pfx-$B/drive_c" -iname "${exe//\*/*}" -not -path '*/windows/*' | head -1)
    case $p in 7zip) x=$(dirname "$x")/7zFM.exe;; esac
    [ -f "$x" ] && put EXE $p "${x#$L/pfx-$B/}" && echo "$p installato in $(( $(date +%s) - t )) s: $(get EXE $p)" || echo "$p: non installato ($(tail -3 "$R/installa-$p.txt" | tr '\n' ' '))"
done
for n in "${NOMI[@]:1}"; do cp -cRp "$L/pfx-$B" "$L/pfx-$n"; done
# le copie delle librerie nel prefisso devono essere quelle del motore della variante
for n in "${NOMI[@]}"; do d=$(get DIR $n)
    for c in x86_64:system32 i386:syswow64; do for f in "$d/lib/wine/${c%:*}-windows"/*; do g="$L/pfx-$n/drive_c/windows/${c#*:}/$(basename "$f")"; [ ! -f "$g" ] || cmp -s "$f" "$g" || cp "$f" "$g"; done; done
done

if [ "${RIPOSO:-0}" = 1 ]; then
    echo "== Wine a riposo (variante $B)"; cp -cRp "$L/pfx-$B" "$L/pfx-riposo"
    bash "$qui/riposo.sh" "$(get DIR $B)" "$L/pfx-riposo" "$R/riposo"
    # e con il primo programma aperto e fermo (nel prefisso copiato il percorso è lo stesso)
    p0=${PROG[0]}; [ -z "$(get EXE $p0)" ] || bash "$qui/riposo.sh" "$(get DIR $B)" "$L/pfx-riposo" "$R/riposo-$p0" "C:\\$(get EXE $p0 | sed 's#^drive_c/##' | tr / '\\\\')"
    rm -rf "$L/pfx-riposo"
fi

if [ "${CERTIFICATI:-0}" = 1 ]; then
    echo "== certificati scaricati per le firme e radici, per variante (un processo nuovo ogni volta)"
    for n in "${NOMI[@]}"; do spegni $n; vino $n cmd /c ver > /dev/null 2>&1
        for u in http://secure.globalsign.com/cacert/codesigningrootr45.crt; do
            echo "   $n: $(vino $n "$L/certificati.exe" "$u" 2>/dev/null | tr -d '\r'); poi $(vino $n "$L/certificati.exe" "$u" solo-cache 2>/dev/null | tr -d '\r'); di nuovo $(vino $n "$L/certificati.exe" "$u" 2>/dev/null | tr -d '\r')"
        done
        for i in 1 2 3; do echo "   $n, radici: $(vino $n "$L/radici.exe" 2>/dev/null | tr -d '\r')"; done
        spegni $n
    done
fi

# Un avvio: stampa i secondi fino alla prima finestra (o NIENTE) e lascia il programma acceso
avvio() { # variante programma
    local x; x=$(entro 200 env $(amb "$1" | tr '\n' ' ') "$CONTA" 120 200 100 "$(get DIR $1)/bin/wine" "C:\\$(echo "$(get EXE $2 | sed "s#^drive_c/##")" | tr / '\\')" 2>/dev/null | tail -1)
    echo "${x:-NIENTE}"; }
esc() { basename "$1" | sed 's/[][\.*^$+?(){}|]/\\&/g'; }   # il nome del programma come espressione per pgrep
chiudi() { local e; e=$(esc "$(get EXE $1)"); pkill -f "$e" 2>/dev/null; sleep 2; pkill -9 -f "$e" 2>/dev/null; sleep 1; }

# Modi: caldo = wineserver acceso (-p) e programma appena chiuso; freddo = wineserver spento, file nella cache del Mac;
# purge = come freddo, con la cache dei file del Mac svuotata (come dopo un riavvio).
prepara_modo() { # variante modo programma
    case $2 in
        caldo) chiudi $3; env $(amb "$1" | tr '\n' ' ') "$(get DIR $1)/bin/wineserver" -p 60 ;;
        freddo) spegni $1 ;;
        purge) spegni $1; sync; sudo -n purge 2>/dev/null ;;
    esac; }
MODI=${MODI:-caldo freddo purge}
echo "== misure: $GIRI giri, modi $MODI, varianti a turno (secondi fino alla prima finestra)"
: > "$L/tempi.tsv"
for p in "${PROG[@]}"; do [ -n "$(get EXE $p)" ] || continue
    for n in "${NOMI[@]}"; do spegni $n; avvio $n $p > /dev/null; sleep 3; spegni $n; done   # primo avvio dopo l'installazione: non si conta
    for g in $(seq "$GIRI"); do for n in "${NOMI[@]}"; do
        spegni $n; avvio $n $p > /dev/null; sleep 3   # il caldo vuole il programma già partito una volta con questo wineserver
        for m in $MODI; do prepara_modo $n $m $p; r=$(avvio $n $p); echo -e "$p\t$n\t$m\t$g\t$r" >> "$L/tempi.tsv"; sleep 3; done
        spegni $n
    done; done
done
python3 - "$L/tempi.tsv" "$B" <<'P' | tee "$R/tabella.txt"
import sys, statistics, collections
d = collections.defaultdict(list); base = sys.argv[2]
for l in open(sys.argv[1]):
    p, n, m, g, r = l.rstrip('\n').split('\t', 4)
    d[p, n, m].append(float(r.split()[1]) if r.startswith('FINESTRA') else None)
print(f"{'programma':12s} {'variante':12s} {'modo':7s} {'mediana':>8s} {'rispetto a ' + base:>16s}  tempi")
for (p, n, m), v in sorted(d.items()):
    ok = [x for x in v if x is not None]; med = statistics.median(ok) if ok else None
    b = [x for x in d[p, base, m] if x is not None]; bm = statistics.median(b) if b else None
    rel = f"x{med / bm:.2f}" if med and bm else '-'
    print(f"{p:12s} {n:12s} {m:7s} {med if med else 0:8.2f} {rel:>16s}  {' '.join('%.2f' % x if x is not None else 'NIENTE' for x in v)}")
P

[ "${PROFILO:-0}" = 1 ] || exit 0
PV=${PROFILO_VARIANTI:-$B}; PM=${PROFILO_MODI:-caldo freddo}
echo "== dove va il tempo: varianti $PV, modi $PM"
for p in "${PROG[@]}"; do [ -n "$(get EXE $p)" ] || continue; b=$(basename "$(get EXE $p)")
    case $p in libreoffice) b=soffice.bin;; esac   # soffice.exe lancia soffice.bin, che fa il lavoro
    e=$(esc "$b"); for n in $PV; do for m in $PM; do
    o="$R/profilo-$p-$n-$m"; mkdir -p "$o"; spegni $n; avvio $n $p > /dev/null; sleep 3; prepara_modo $n $m $p
    ( for i in $(seq 400); do q=$(ps -axo pid=,command= | grep -E "$e" | grep -vE 'conta-finestra|perl|grep|sample|env ' | awk 'END{print $1}'); [ -n "$q" ] && break; sleep 0.02; done
      [ -n "$q" ] && sudo -n sample "$q" "${SECONDI_PROFILO:-8}" 1 -mayDie -file "$o/programma.txt" > /dev/null 2>&1 ) &
    ( for i in $(seq 400); do s=$(pgrep -n wineserver); [ -n "$s" ] && break; sleep 0.02; done
      [ -n "$s" ] && sudo -n sample "$s" "${SECONDI_PROFILO:-8}" 1 -mayDie -file "$o/wineserver.txt" > /dev/null 2>&1 ) &
    r=$(avvio $n $p); wait
    vino $n "$MODULI" "$b" > "$o/moduli.txt" 2>/dev/null
    echo "-- $p, $n, $m: $r; $(wc -l < "$o/moduli.txt" | tr -d ' ') librerie"
    python3 "$qui/profilo.py" "$o/programma.txt" "$o/moduli.txt" "$(get DIR $n)" 2>&1 | head -70 | tee "$o/riassunto.txt"
    echo "   wineserver:"; python3 "$qui/profilo.py" "$o/wineserver.txt" 2>&1 | sed -n '/funzioni Unix/,$p' | head -12
    # chi parte, che cosa carica e chi aspetta chi: i silenzi più lunghi, con le righe prima e dopo
    case ",${SILENZI:-}," in *",$p,"*)
        spegni $n; avvio $n $p > /dev/null; sleep 3; prepara_modo $n $m $p; rm -f "$o/traccia.txt"
        env $(amb "$n" | tr '\n' ' ') WINEDEBUG=${TRACCIA:-+timestamp,+pid,+process,+loaddll,+server} CONTA_USCITA="$o/traccia.txt" "$CONTA" 120 200 100 "$(get DIR $n)/bin/wine" "C:\\$(echo "$(get EXE $p | sed "s#^drive_c/##")" | tr / '\\')" | sed 's/^/   con la traccia: /'
        sleep ${TRACCIA_DOPO:-25}; python3 "$qui/silenzi.py" "$o/traccia.txt" 0.15 | head -150; spegni $n ;;
    esac
done; done; done
exit 0
