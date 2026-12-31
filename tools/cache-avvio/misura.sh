#!/bin/bash
# Dove va il tempo quando si apre un programma Windows nel nostro Wine, e che cosa cambia con le cache.   misura.sh MOTORE ELENCO USCITA
#   MOTORE   cartella del motore wine-unito (quella con motore/bin/wine)
#   ELENCO   tools/programmi-windows/prove/freeware/elenco.tsv (indirizzi e impronte fissati)
#   USCITA   qui finiscono risultati.tsv, sommario.txt e i registri (solo testo)
# Variabili: PROGRAMMI (id separati da spazi), GIRI (ripetizioni, 3), MODI (spento purge acceso anticipato), DOTNET (si/no),
#            DIAGNOSI (si/no: caratteri, file letti, registro), CACHE_CARATTERI (si: accende la cache dei caratteri del motore
#            per tutto; confronto: ogni misura senza e con le cache dei caratteri e dei certificati; separate: senza, solo
#            caratteri, solo certificati).
# Modi: spento   = Wine spento prima di ogni avvio (come oggi quando non c'è niente aperto da più di 3 secondi)
#       purge    = come spento, più la cache dei dischi di macOS svuotata (somiglia al primo avvio dopo l'accensione del Mac)
#       acceso   = Wine resta acceso fra un avvio e l'altro (wineserver -p): servizi, explorer e caratteri già pronti
#       anticipato = Wine spento, poi acceso in anticipo con un programmino invisibile (rundll32) prima di aprire il programma
set -uo pipefail
MOT=$(cd "$1/motore" && pwd); L=$(cd "$(dirname "$2")" && pwd)/$(basename "$2"); O=$(mkdir -p "$3" && cd "$3" && pwd)
Q=$(cd "$(dirname "$0")" && pwd); T=$(mktemp -d); C=$T/cronometro
GIRI=${GIRI:-3}; MODI=${MODI:-spento purge acceso anticipato}; PROGRAMMI=${PROGRAMMI:-notepad notepadpp 7zip sumatra libreoffice}
export WINEPREFIX=$T/prefisso WINEMSYNC=1 WINEDLLOVERRIDES="winemenubuilder.exe=d" WINEDEBUG=fixme-all WINEDLLPATH_FIRST=$MOT/lib/wine-wined3d DOTNET_DISABLE_GUI_ERRORS=1
[ "${CACHE_CARATTERI:-}" = si ] && export WINE_CACHE_CARATTERI=1
WINE=$MOT/bin/wine WS=$MOT/bin/wineserver
R=$O/risultati.tsv; S=$O/sommario.txt; : > "$S"; [ -f "$R" ] || printf 'programma\tmodo\tvariante\tgiro\tms\n' > "$R"
say() { echo "$*" | tee -a "$S"; }
entro() { perl -e 'alarm shift; exec @ARGV or exit 127' "$@"; }
ms() { perl -MTime::HiRes=time -e 'printf "%.0f\n", time*1000'; }
spegni() { "$WS" -k 2>/dev/null; "$WS" -w 2>/dev/null; sleep 1; }
SISTEMA='services.exe|explorer.exe|winedevice.exe|plugplay.exe|svchost.exe|rpcss.exe|wineboot.exe|conhost.exe|lsass.exe|start.exe|rundll32.exe'
# chiude il programma ma lascia acceso Wine: tutti i processi .exe che non sono di Wine stesso
chiudi() { local p; for i in 1 2 3; do p=$(ps -axo pid=,command= | grep -iE '\.exe|\.bin' | grep -viE "$SISTEMA|grep|cronometro" | awk '{print $1}'); [ -n "$p" ] || break; kill -9 $p 2>/dev/null; sleep 1; done; sleep 1; }
sw_vers | tr '\n' ' ' | tee -a "$S"; sysctl -n machdep.cpu.brand_string hw.ncpu hw.memsize | tr '\n' ' ' | tee -a "$S"; echo | tee -a "$S"
cat "$MOT/versione.txt" 2>/dev/null | tee -a "$S"; uname -m | tee -a "$S"
clang -fobjc-arc -O2 -o "$C" "$Q/cronometro.m" -framework Cocoa || exit 1

say "== ambiente nuovo"
t=$(ms); entro 900 "$WINE" wineboot --init > "$O/wineboot.log" 2>&1; spegni; say "wineboot --init: $(( $(ms) - t )) ms"

# programmi: scaricati dal sito ufficiale con l'impronta di elenco.tsv, installati senza domande; mai negli artifact
riga() { awk -F'\t' -v i="$1" '$1 == i' "$L"; }
installa() {
  local id=$1 tipo url sha arg f; IFS=$'\t' read -r _ _ _ tipo _ _ url sha arg _ <<< "$(riga "$id")"
  [ -n "$url" ] || { say "$id: non in elenco"; return 1; }; [ "$arg" != - ] || arg=""
  f=$T/scaricati/$(basename "${url%%\?*}"); mkdir -p "$T/scaricati"
  for i in 1 2 3; do curl -sSfL --retry 3 -o "$f" "$url" && break; sleep 10; done
  [ "$(shasum -a 256 "$f" | cut -d' ' -f1)" = "$sha" ] || { say "$id: impronta sbagliata"; return 1; }
  local t; t=$(ms)
  case $tipo in
    exe) entro 900 "$WINE" "$f" $arg ;;
    msi) entro 1800 "$WINE" msiexec /i "$f" $arg ;;
    zipexe:*) mkdir -p "$T/z-$id"; ditto -x -k "$f" "$T/z-$id"; f=$(find "$T/z-$id" -iname '*.exe' | head -1); entro 900 "$WINE" "$f" $arg ;;
  esac >> "$O/installa-$id.log" 2>&1; local c=$?
  say "$id installato in $(( $(ms) - t )) ms (codice $c)"; spegni
}
# Paint.NET portatile (come nel banco di F40a): l'installatore in Wine dice che i file sono danneggiati
portatile() {
  local f=$T/scaricati/pdn.zip; mkdir -p "$T/scaricati" "$T/portatili/paintnet"
  for i in 1 2 3; do curl -sSfL --retry 3 -o "$f" https://github.com/paintdotnet/release/releases/download/v5.2.1/paint.net.5.2.1.portable.x64.zip && break; sleep 10; done
  [ "$(shasum -a 256 "$f" | cut -d' ' -f1)" = 1796ca08747513530982f6f6a8bca05327f399268253557604abbe56f80abb40 ] || { say "paintnetp: impronta sbagliata"; return 1; }
  ditto -x -k "$f" "$T/portatili/paintnet"; say "paintnetp: $(find "$T/portatili/paintnet" -iname paintdotnet.exe | head -1 | sed "s|$T/||")"
}
exe() { case $1 in
  paintnetp) find "$T/portatili/paintnet" -iname paintdotnet.exe 2>/dev/null | head -1 ;;
  notepad) echo "$WINEPREFIX/drive_c/windows/system32/notepad.exe" ;;
  notepadpp) echo "$WINEPREFIX/drive_c/Program Files/Notepad++/notepad++.exe" ;;
  7zip) echo "$WINEPREFIX/drive_c/Program Files/7-Zip/7zFM.exe" ;;
  paintnet) echo "$WINEPREFIX/drive_c/Program Files/paint.net/paintdotnet.exe" ;;
  libreoffice) echo "$WINEPREFIX/drive_c/Program Files/LibreOffice/program/soffice.exe" ;;
  sumatra) echo "$WINEPREFIX/drive_c/Program Files/SumatraPDF/SumatraPDF.exe" ;;
esac; }
for p in $PROGRAMMI; do [ $p != paintnetp ] || portatile; [ $p = notepad ] || [ -f "$(exe $p)" ] || installa $p; [ -f "$(exe $p)" ] || say "$p: manca $(exe $p)"; done
say "registro: system.reg $(stat -f %z "$WINEPREFIX/system.reg") byte, user.reg $(stat -f %z "$WINEPREFIX/user.reg") byte, userdef.reg $(stat -f %z "$WINEPREFIX/userdef.reg") byte"
say "caratteri in C:\\windows\\Fonts: $(ls "$WINEPREFIX/drive_c/windows/Fonts" | wc -l | tr -d ' ')"

# un avvio: stampa i millisecondi fino alla prima finestra (o «niente»)
avvio() { local x; x=$(entro 200 "$C" 180 env "$@" "$WINE" "$E" 2>>"$O/avvii.log" | tail -1); echo "${x:-niente}"; }
prepara() { case $1 in
  spento) spegni ;;
  purge) spegni; sudo purge; sleep 2 ;;
  acceso) chiudi ;;
  anticipato) spegni; "$WS" -p; "$WINE" rundll32.exe user32.dll,GetDesktopWindow > /dev/null 2>&1; sleep 2 ;;
esac; }
misura() {   # programma modo variante [variabili...]
  local p=$1 m=$2 v=$3 x; shift 3; E=$(exe $p); [ -f "$E" ] || return
  [ $m != acceso ] || { spegni; "$WS" -p; avvio "$@" > /dev/null; ps -axo pid=,command= | grep -iE 'wine|\.exe|\.bin' | grep -v grep | sed "s|$HOME|~|g" > "$O/processi-$p.txt"; chiudi; }     # il primo avvio accende Wine, non si conta
  for g in $(seq "$GIRI"); do
    prepara $m; x=$(avvio "$@")
    printf '%s\t%s\t%s\t%s\t%s\n' "$p" "$m" "$v" "$g" "$(echo "$x" | awk '$1 == "finestra" {print $2; next} {print "niente"}')" >> "$R"
    [ $m = acceso ] && chiudi || spegni
  done
}
say "== primo avvio dopo l'installazione (Wine spento)"
for p in $PROGRAMMI; do E=$(exe $p); [ -f "$E" ] || continue; spegni; x=$(avvio); say "$p primo avvio: $x"; printf '%s\tprimo\tbase\t1\t%s\n' "$p" "$(echo "$x" | awk '$1 == "finestra" {print $2; next} {print "niente"}')" >> "$R"; spegni; done
say "== avvii, $GIRI giri per modo"
# CACHE_CARATTERI=confronto: ogni misura due volte, senza e con la cache dei caratteri del motore, una dopo l'altra sullo stesso Mac
for p in $PROGRAMMI; do for m in $MODI; do
  misura $p $m base; [ "${CACHE_CARATTERI:-}" != confronto ] || misura $p $m cache WINE_CACHE_CARATTERI=1 WINE_CACHE_CERTIFICATI=1
  # separate: quale delle due cache fa che cosa
  if [ "${CACHE_CARATTERI:-}" = separate ]; then misura $p $m caratteri WINE_CACHE_CARATTERI=1; misura $p $m certificati WINE_CACHE_CERTIFICATI=1; fi
done; done
[ "${CACHE_CARATTERI:-}" != confronto ] || say "cache dei caratteri: $(stat -f %z "$WINEPREFIX/drive_c/windows/fontfiles.dat" 2>/dev/null || echo 0) byte in C:\\windows\\fontfiles.dat"
spegni

if [ "${DOTNET:-si}" = si ] && [ -f "$(exe paintnet)" ]; then
  say "== .NET (Paint.NET): variabili del motore .NET, Wine spento"
  misura paintnet spento tieredpgo0 DOTNET_TieredPGO=0
  misura paintnet spento r2r0 DOTNET_ReadyToRun=0
  misura paintnet spento quickjitloops0 DOTNET_TC_QuickJitForLoops=0
  misura paintnet spento tc0 DOTNET_TieredCompilation=0
  misura paintnet acceso tieredpgo0 DOTNET_TieredPGO=0
fi

if [ "${DIAGNOSI:-si}" = si ]; then
  say "== caratteri: quanto costa l'elenco a ogni processo (fuori da Wine, stesso lavoro)"
  clang -O2 -Wno-deprecated-declarations -o "$T/caratteri-costo" "$Q/caratteri-costo.c" -framework CoreText -framework CoreFoundation || true
  FT=$(find "$MOT/lib" -name 'libfreetype*.dylib' | head -1); say "freetype: ${FT#$MOT/}"
  if [ -n "$FT" ] && [ -x "$T/caratteri-costo" ]; then
    sudo purge; sleep 2; say "dopo purge: $(arch -x86_64 "$T/caratteri-costo" "$FT" "$WINEPREFIX/drive_c/windows/Fonts" "$MOT/share/wine/fonts" | tr '\n' ' ')"
    for i in 1 2 3; do say "a caldo $i: $(arch -x86_64 "$T/caratteri-costo" "$FT" "$WINEPREFIX/drive_c/windows/Fonts" "$MOT/share/wine/fonts" | tr '\n' ' ')"; done
  fi
  say "== caratteri dentro Wine: quali processi rifanno l'elenco a un avvio di Notepad++ con Wine spento"
  E=$(exe notepadpp); [ -f "$E" ] || E=$(exe notepad); spegni
  entro 200 "$C" 120 env WINEDEBUG=+pid,+timestamp,trace+font,fixme-all "$WINE" "$E" 2> "$T/font.log" > /dev/null; spegni
  python3 -I - "$T/font.log" <<'PY' | tee -a "$S"
import sys, re, collections
pid = collections.defaultdict(list); nomi = {}
for r in open(sys.argv[1], errors="replace"):
    m = re.match(r"\s*(\d+\.\d+):([0-9a-f]+):[0-9a-f]+:trace:font:(\w+)", r)
    if not m: continue
    t, p, f = float(m.group(1)), m.group(2), m.group(3)
    if f in ("add_unix_face", "load_mac_font_callback"): pid[p].append(t)
for p, l in pid.items(): print(f"processo {p}: {len(l)} righe di caricamento, da {l[0]:.3f} a {l[-1]:.3f} = {1000*(l[-1]-l[0]):.0f} ms (con le tracce accese)")
print(f"processi che caricano i caratteri: {len(pid)}")
PY
  say "== file letti all'avvio di Notepad++ con Wine spento (fs_usage)"
  spegni; sudo purge; sleep 2
  # shellcheck disable=SC2024
  sudo fs_usage -w -f filesys 2>/dev/null > "$T/fs.log" & FS=$!; sleep 2
  entro 200 "$C" 120 "$WINE" "$E" > /dev/null 2>&1; sleep 2; sudo kill -INT $FS; sleep 2; spegni
  python3 -I - "$T/fs.log" "$HOME" <<'PY' | tee -a "$S"
import sys, re, collections
aperti = collections.Counter(); letti = collections.Counter(); stat_ = collections.Counter(); proc = collections.Counter()
for r in open(sys.argv[1], errors="replace"):
    p = r.rstrip().split()
    if len(p) < 3: continue
    nome = p[-1]
    if not re.search(r"wine|\.exe|preloader", nome, re.I): continue
    proc[nome.rsplit(".", 1)[0]] += 1
    m = re.search(r"(/\S+)", r); f = m.group(1).replace(sys.argv[2], "~") if m else None
    op = p[1]
    if op.startswith("open") and f: aperti[f] += 1
    if op in ("stat64", "lstat64", "getattrlist", "access") and f: stat_[f] += 1
    b = re.search(r"B=0x([0-9a-f]+)", r)
    if op in ("read", "pread", "RdData[A]", "RdData") and b: letti[f or "?"] += int(b.group(1), 16)
print("chiamate per processo:", ", ".join(f"{k} {v}" for k, v in proc.most_common(12)))
print(f"file aperti {sum(aperti.values())} volte ({len(aperti)} diversi), stat {sum(stat_.values())}")
def cart(f): return re.sub(r"/[^/]+$", "/*", f)
c = collections.Counter()
for f, n in aperti.items(): c[cart(f)] += n
print("cartelle con più aperture:"); [print(f"  {n:6} {k}") for k, n in c.most_common(15)]
print("file aperti più volte:"); [print(f"  {n:6} {k}") for k, n in aperti.most_common(15)]
PY
  say "== registro: salvataggio e caricamento"
  spegni; "$WINE" cmd /c exit > /dev/null 2>&1; t=$(ms); "$WS" -k; "$WS" -w; say "wineserver -k con salvataggio: $(( $(ms) - t )) ms"
  for i in 1 2 3; do spegni; t=$(ms); "$WINE" cmd /c exit > /dev/null 2>&1; a=$(( $(ms) - t )); t=$(ms); "$WINE" cmd /c exit > /dev/null 2>&1; say "cmd /c exit con Wine spento $a ms, subito dopo (acceso) $(( $(ms) - t )) ms"; done
  spegni
fi

say "== mediane (ms fino alla prima finestra)"
python3 -I - "$R" <<'PY' | tee -a "$S"
import sys, csv, statistics, collections
v = collections.defaultdict(list); n = collections.Counter()
for r in csv.DictReader(open(sys.argv[1]), delimiter="\t"):
    k = (r["programma"], r["modo"], r["variante"])
    if r["ms"].isdigit(): v[k].append(int(r["ms"]))
    else: n[k] += 1
for k in sorted(set(v) | set(n)):
    l = v.get(k, [])
    print(f"{k[0]:12} {k[1]:10} {k[2]:15} mediana {statistics.median(l) if l else 0:7.0f}  min {min(l) if l else 0:6}  max {max(l) if l else 0:6}  giri {len(l)}  senza finestra {n[k]}")
PY
find "$O" -type f -exec env LC_ALL=C sed -i '' "s|$HOME|~|g" {} + 2>/dev/null
rm -f "$C"; exit 0
