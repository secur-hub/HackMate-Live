#!/bin/bash
# Su un Mac Intel: perché LibreOffice per Windows cade nel nostro Wine, e che cosa lo fa partire senza cambiare il motore.
#   prova.sh MOTORE VERSIONE URL NOSTRI [VARIANTI...]
#     MOTORE   unito (il motore dell'app «Programmi Windows», già in /Applications) | gcenx (Wine 11.23 originale, in ./gcenx)
#     URL      l'MSI a 64 bit dal sito ufficiale: si scarica qui, si installa e si cancella; nei registri solo testo
#     NOSTRI   cartella con finestre.exe (elenca le finestre da dentro Wine)
# Ogni variante: conversione in PDF senza finestre (--headless --convert-to pdf) di un nostro .odt, con un profilo nuovo.
set -uo pipefail
M=$1 VER=$2 URL=$3 N=$(cd "$4" && pwd); shift 4; VAR=("$@")
Q=$(cd "$(dirname "$0")" && pwd); R=$PWD/registri; mkdir -p "$R"; T=$(mktemp -d); RIS=$R/risultati.tsv; : > "$RIS"
case $M in
  unito) MO="/Applications/Programmi Windows.app/Contents/Resources/motore"; PRIMO="$MO/lib/wine-wined3d" ;;
  gcenx) MO="$PWD/gcenx"; PRIMO="" ;;
  *) echo "motore: unito | gcenx"; exit 2 ;;
esac
WINE=$MO/bin/wine; export WINEPREFIX=$T/pfx WINEDEBUG=fixme-all WINEMSYNC=1
[ -z "$PRIMO" ] || export WINEDLLPATH_FIRST=$PRIMO
UA="Mozilla/5.0 (Windows NT 10.0; Win64; x64)"
entro() { perl -e 'alarm shift; exec @ARGV or exit 127' "$@"; }
win() { echo "Z:$1" | tr / '\\'; }
spegni() { "$MO/bin/wineserver" -k 2>/dev/null; sleep 2; }
RT="vcruntime140 vcruntime140_1 msvcp140 msvcp140_1 msvcp140_2 msvcp140_atomic_wait msvcp140_codecvt_ids concrt140 vcomp140"
ov() { local x="" d; for d in $RT; do x+="$d,"; done; echo "${x%,}=$1"; }
fine() { spegni; { echo "### LibreOffice $VER, motore $M ($(sw_vers -productVersion))"; echo; echo '| variante | esito | PDF | secondi | uscita | già tolte | cadute |'; echo '|---|---|---|---|---|---|---|'
  awk -F'\t' '{printf "| %s | %s | %s | %s | %s | %s | %s |\n", $1, $2, $3, $4, $5, $6, $7}' "$RIS"; } >> "${GITHUB_STEP_SUMMARY:-/dev/null}"
  find "$R" -type f -exec env LC_ALL=C sed -i '' "s|$HOME|~|g" {} + 2>/dev/null; echo "== risultati"; cat "$RIS"; }
trap fine EXIT

sw_vers | tr '\n' ' '; sysctl -n machdep.cpu.brand_string; "$WINE" --version
echo "== ambiente Windows nuovo"
t=$(date +%s); WINEDLLOVERRIDES="mscoree,mshtml=;winemenubuilder.exe=d" entro 600 "$WINE" wineboot -i > "$R/wineboot.txt" 2>&1; spegni; echo "pronto in $(( $(date +%s) - t )) s"
"$WINE" reg add 'HKCU\Software\Wine\WineDbg' /v ShowCrashDialog /t REG_DWORD /d 0 /f > /dev/null 2>&1
python3 -I "$Q/documenti.py" "$T/doc"; mkdir -p "$T/uscite"

echo "== LibreOffice $VER: scarico e installo"
f=$T/$(basename "$URL")
curl -fsSL --retry 4 -A "$UA" -o "$f" "$URL" || { echo "NO scaricamento"; exit 1; }
mio=$(shasum -a 256 "$f" | cut -c1-64); uff=$(curl -fsSL -A "$UA" "$URL.sha256" 2>/dev/null | grep -oE '^[0-9a-f]{64}' || true)
echo "sha256 $mio (sito: ${uff:-non pubblicata}), $(du -m "$f" | cut -f1) MB"
[ -z "$uff" ] || [ "$uff" = "$mio" ] || { echo "NO impronta diversa da quella del sito"; rm -f "$f"; exit 1; }
t=$(date +%s); WINEDLLOVERRIDES="winemenubuilder.exe=d" entro 1500 "$WINE" msiexec /i "$(win "$f")" /qn ${MSI_IN_PIU:-} /l*v "$(win "$R/msi.txt")" > "$R/msiexec.txt" 2>&1; c=$?; spegni; rm -f "$f"
echo "msiexec uscita $c in $(( $(date +%s) - t )) s"; iconv -f UTF-16LE -t UTF-8 "$R/msi.txt" > "$R/msi8.txt" 2>/dev/null && mv "$R/msi8.txt" "$R/msi.txt"
grep -aE 'Installation success|Installazione|completed successfully|Product: .*--' "$R/msi.txt" | tail -3 | tr -d '\r'
PR="$WINEPREFIX/drive_c/Program Files/LibreOffice/program"; [ -f "$PR/soffice.exe" ] || { echo "NO soffice.exe non c'è"; tail -40 "$R/msi.txt"; exit 1; }
echo "== librerie di sistema di Visual C++ dopo l'installazione (Wine = di Wine, altro = portata dall'installatore)"
for d in $RT ucrtbase; do for c in "$WINEPREFIX/drive_c/windows/system32" "$PR"; do x="$c/$d.dll"; [ -f "$x" ] || continue
  if LC_ALL=C grep -aq 'Wine builtin DLL\|Wine placeholder DLL' "$x"; then k=Wine; else k=altro; fi
  echo "  ${c##*/drive_c/}/$d.dll  $k  $(stat -f %z "$x") byte"; done; done
ls "$PR" | grep -iE '^(api-ms|ucrt|vcrun|msvc|concrt|vcomp)' | sed 's/^/  in program: /' | head -20

prova() {  # prova NOME [ENV=...] -- [argomenti in più]
  local n=$1; shift; local e=() a=(); while [ $# -gt 0 ] && [ "$1" != -- ]; do e+=("$1"); shift; done; [ "${1:-}" != -- ] || shift; a=("$@")
  local o=$T/uscite/$n doc=${DOC:-prova.odt}; mkdir -p "$o"; local l=$R/$n.txt t c pdf=no es
  t=$(date +%s)
  entro "${TEMPO:-240}" env ${e[@]+"${e[@]}"} WINEDLLOVERRIDES="winemenubuilder.exe=d${OV:+;$OV}" "$WINE" "C:\\Program Files\\LibreOffice\\program\\soffice.exe" \
    "-env:UserInstallation=file:///C:/profili/${PROF:-$n}" --headless --norestore --nolockcheck ${a[@]+"${a[@]}"} \
    --convert-to pdf --outdir "$(win "$o")" "$(win "$T/doc/$doc")" > "$l" 2>&1; c=$?; t=$(( $(date +%s) - t ))
  spegni
  [ -s "$o/${doc%.*}.pdf" ] && pdf="si ($(stat -f %z "$o/${doc%.*}.pdf") byte)"
  local g; g=$(grep -c 'already unregistered' "$l"); local u; u=$(grep -cE 'Unhandled|page fault' "$l")
  if [ "$pdf" != no ]; then es=VA; elif [ $c = 142 ]; then es="fermo (tempo scaduto)"; else es=cade; fi
  printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$n" "$es" "$pdf" "$t" "$c" "$g" "$u" >> "$RIS"
  echo "RISULTATO $n: $es, pdf $pdf, $t s, uscita $c, già tolte $g, cadute $u"
  grep -E 'Unhandled|page fault|^=>|^  [0-9]+ 0x|Backtrace|Modules:|err:seh|err:module|err:msvcrt|err:ole' "$l" | grep -v 'Wine-dbg' | head -40 | sed 's/^/    /'
  if [ "$es" != VA ]; then echo "    ultime righe:"; grep -v 'already unregistered' "$l" | tail -12 | cut -c1-220 | sed 's/^/      /'
    entro 30 env WINEDEBUG=-all "$WINE" tasklist 2>/dev/null | tr -d '\r' | awk 'NR>3 {print $1}' | sort -u | tr '\n' ' ' | sed 's/^/    processi rimasti: /'; echo; spegni; fi
}

for v in "${VAR[@]}"; do
  echo; echo "== variante $v"
  case $v in
    base)        prova base ;;
    base-2)      PROF=base prova base-2 ;;
    nativo)      OV=$(ov n,b) prova nativo ;;
    nativo-ucrt) OV="$(ov n,b);ucrtbase=n,b" prova nativo-ucrt ;;
    builtin)     OV=$(ov b) prova builtin ;;
    win7|win81|win10|win11)
                 "$WINE" reg add 'HKCU\Software\Wine' /v Version /t REG_SZ /d $v /f > /dev/null 2>&1; spegni
                 prova $v; "$WINE" reg delete 'HKCU\Software\Wine' /v Version /f > /dev/null 2>&1; spegni ;;
    sal)         prova sal SAL_DISABLEGL=1 SAL_SKIA=raster SAL_DISABLESKIA=1 SAL_DISABLE_JAVA=1 -- --nologo --nodefault --nofirststartwizard ;;
    soloun-filo) prova soloun-filo SAL_NO_WORKER_THREADS=1 SAL_DISABLE_WATCHDOG=1 SAL_DISABLE_OPENCL=1 ;;
    docx)        DOC=prova.docx prova docx ;;
    html)        DOC=prova.html prova html ;;
    nativo-docx) DOC=prova.docx OV=$(ov n,b) prova nativo-docx ;;
    traccia|traccia-nativo)
                 if [ $v = traccia ]; then TEMPO=300 prova $v WINEDEBUG=+seh,+loaddll,fixme-all; else OV=$(ov n,b) TEMPO=300 prova $v WINEDEBUG=+seh,+loaddll,fixme-all; fi
                 l=$R/$v.txt
                 echo "  moduli e indirizzi:"; grep -E 'Loaded .*(vcruntime|msvcp|ucrtbase|concrt|soffice|sal3|cppu|mergedlo)' "$l" | sed -E 's/^[0-9a-f]+:trace:loaddll:[a-z_]+ //' | sort -u | head -30 | sed 's/^/    /'
                 c1=$(grep -n -m1 -E 'code=c0000005|already unregistered|Unhandled' "$l" | cut -d: -f1)
                 if [ -n "$c1" ]; then fi1=$(sed -n "${c1}p" "$l" | cut -d: -f1)
                   echo "  storia delle eccezioni C++ del filo $fi1 fino alla prima caduta (riga $c1):"
                   head -n "$((c1 + 3))" "$l" | grep "^$fi1:" | grep -E 'Register|Unregister|FindAndUnlink|CreateFrameInfo|call_catch|find_catch_block|RtlUnwindEx code|RtlUnwindEx calling|dispatch_exception code|detect rethrow|handler returned|matched type|name=' | tail -90 | cut -c1-230 | sed 's/^/    /'; fi
                 ;;
    solo-vcrt)   OV="vcruntime140=n,b" prova solo-vcrt ;;
    solo-concrt) OV="concrt140=n,b" prova solo-concrt ;;
    solo-msvcp)  OV="msvcp140_1,msvcp140_atomic_wait,msvcp140_codecvt_ids=n,b" prova solo-msvcp ;;
    nativo-html) DOC=prova.html OV=$(ov n,b) prova nativo-html ;;
    nativo-csv)  DOC=prova.csv OV=$(ov n,b) prova nativo-csv ;;
    nativo-2)    PROF=nativo OV=$(ov n,b) prova nativo-2 ;;
    regola)      # la regola nel registro dell'ambiente, solo per soffice.bin: niente variabili, come farebbe l'app
                 for p in soffice.bin soffice.exe; do for d in $RT; do "$WINE" reg add "HKCU\\Software\\Wine\\AppDefaults\\$p\\DllOverrides" /v $d /t REG_SZ /d native,builtin /f > /dev/null 2>&1; done; done; spegni
                 prova regola; DOC=prova.docx prova regola-docx ;;
    finestra|finestra-nativo)
                 x=""; [ $v = finestra ] || x=$(ov n,b)
                 cp "$T/doc/prova.odt" "$T/doc/prova-$v.odt"    # un documento per prova: niente «Document in Use» dal giro prima
                 echo "  apro Writer con il documento, aspetto 120 s"
                 WINEDLLOVERRIDES="winemenubuilder.exe=d${x:+;$x}" "$WINE" "C:\\Program Files\\LibreOffice\\program\\soffice.exe" "-env:UserInstallation=file:///C:/profili/$v" \
                   --norestore --nologo "$(win "$T/doc/prova-$v.odt")" > "$R/$v.txt" 2>&1 &
                 sleep 120; entro 60 env WINEDEBUG=-all "$WINE" "$N/finestre.exe" 2>/dev/null | tr -d '\r' | grep -v '|finestre.exe|' | cut -c1-300 | sed 's/^/    aperta: /'
                 entro 60 env WINEDEBUG=-all "$WINE" tasklist 2>/dev/null | tr -d '\r' | grep -viE '^(Image|=|$)' | awk '{print $1}' | sort -u | tr '\n' ' ' | sed 's/^/    processi: /'; echo
                 grep -E 'Unhandled|page fault|already unregistered' "$R/$v.txt" | sort | uniq -c | head | sed 's/^/    /'; spegni; kill %1 2>/dev/null ;;
    *) echo "variante sconosciuta $v" ;;
  esac
done
