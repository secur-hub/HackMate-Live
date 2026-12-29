# Parte di prova.sh, letta da lì: il Cestino del Finder, con la tastiera e il mouse finti (cestino.py, dalla parte dell'host).
# Su un PC vero i file buttati finiscono in /System/Volumes/Data/.Trashes (il volume finto AnxData) e il Finder poi li cerca in
# /.Trashes: non si svuota. Qui lo stesso giro com'è oggi e con tre rimedi, uno alla volta. Il nome dell'account non esce mai.
u=$(/usr/bin/stat -f %Su /dev/console); n=$(/usr/bin/id -u "$u"); casa=$(eval command echo "~$u"); V=/System/Volumes/Data; K=0
come() { fermo 60 /bin/launchctl asuser "$n" /usr/bin/sudo -u "$u" "$@"; }
due_volte() { echo "HMLBN $1"; sleep 1; echo "HMLBN $1"; }
host() { K=$((K + 1)); due_volte "$1 $K $2 ."; }      # TASTI, PREMI (una parola sullo schermo) o LEGGI: l'host obbedisce una volta per numero
pulito() { sed -E "s/$u/UTENTE/g; s/[0-9A-F]{8}-[0-9A-F-]{27}/ID/g; s/0x[0-9a-f]+/N/g"; }
dove() { for c in $V/.Trashes/$n /.Trashes/$n "$casa/.Trash"; do { [ -e "$c/$1" ] || [ -L "$c/$1" ]; } && command echo "$c"; done | pulito | tr '\n' ' '; }
cartelle() { for c in $V/.Trashes $V/.Trashes/$n /.Trashes /.Trashes/$n "$casa/.Trash"; do /bin/ls -lden "$c" 2>&1; done | pulito | p "$1"; }
restano() { for c in $V/.Trashes/$n /.Trashes/$n "$casa/.Trash"; do /bin/ls -A "$c/" 2>/dev/null; done | grep '^HML' | sort -u | wc -l | tr -d ' '; }
spazio() { /bin/df -k / | awk 'END {print int($4 / 1024)}'; }
finestre_ora() { # quante finestre ha il Finder e dove: un avviso si vede qui anche senza leggerlo
  come /usr/bin/osascript -l JavaScript -e 'ObjC.import("CoreGraphics"); ObjC.import("Foundation"); var o = []; var a = ObjC.deepUnwrap(ObjC.castRefToObject($.CGWindowListCopyWindowInfo(17, 0)));
    a.forEach(function (w) { var b = w.kCGWindowBounds; if (w.kCGWindowOwnerName == "Finder" && b.Width < 1900) o.push(b.Width + "x" + b.Height + " livello " + w.kCGWindowLayer) }); "Finder: " + o.join(", ")' 2>&1 | p "$1"; }
finder() { /usr/bin/pkill -x Finder; sleep 8; i=0; while [ $i -lt 60 ] && ! vivo Finder; do sleep 2; i=$((i + 2)); done; sleep 10; }
prepara() { # quattro cose da buttare, dell'account normale
  d=$casa/HMLprova; rm -rf "$d"; mkdir -p "$d/HMLc/dentro"; for x in 1 2 3; do command echo "$x" >"$d/HMLc/file$x"; done; command echo sotto >"$d/HMLc/dentro/file"
  command echo testo >"$d/HMLt.txt"; /bin/cp -R /System/Applications/Calculator.app "$d/HMLa.app"; /bin/dd if=/dev/urandom of="$d/HMLd.dmg" bs=1048576 count=300 2>/dev/null
  /usr/sbin/chown -R "$u:staff" "$d"; }
butta() { # butta GIRO NOME: lo si seleziona nel Finder e Cmd-Backspace
  come /usr/bin/open -R "$casa/HMLprova/$2" 2>&1 | p "$1"; sleep 6; host TASTI meta_l-backspace
  i=0; while [ $i -lt 40 ] && [ -e "$casa/HMLprova/$2" ]; do sleep 2; i=$((i + 2)); done; sleep 1
  [ ! -e "$casa/HMLprova/$2" ] && echo "HMLBN ESITO $1: buttato $2 SI, sta in $(dove "$2")" || echo "HMLBN ESITO $1: buttato $2 NO"; }
apri_cestino() { host TASTI 'ctrl-f3 t r a s ret'; sleep 12; }      # dal Dock, con la tastiera
svuota() { # svuota GIRO [PREMI]: Cmd-Maiusc-Backspace, poi l'avviso si conferma con Invio o premendo il pulsante
  a=$(spazio); come /usr/bin/open -a Finder; sleep 4; finestre_ora "$1 prima"; host TASTI meta_l-shift-backspace; sleep 6; finestre_ora "$1 avviso"; host LEGGI avviso; sleep 30
  if [ "${2:-}" = PREMI ]; then host PREMI 'Empty|Svuota'; sleep 20; else host TASTI ret; fi
  i=0; while [ $i -lt 40 ] && [ "$(restano)" != 0 ]; do sleep 2; i=$((i + 2)); done; sleep 5; finestre_ora "$1 dopo"; host LEGGI dopo; sleep 30; /bin/sync
  r=$(restano); [ "$r" = 0 ] && echo "HMLBN ESITO $1: svuotato SI (${2:-Invio})" || echo "HMLBN ESITO $1: svuotato NO, restano $r cose su 4 (${2:-Invio})"
  echo "HMLBN $1: MB liberi prima $a, dopo $(spazio)"; host TASTI esc; }
giro() { # giro NOME [PREMI]
  riapri; g=$1; echo "HMLBN giro $g a $(dall) s"; t=$(/bin/date '+%Y-%m-%d %H:%M:%S'); prepara; cartelle "$g inizio"
  for x in HMLt.txt HMLc HMLa.app HMLd.dmg; do butta "$g" $x; done; cartelle "$g buttati"
  apri_cestino; finestre_ora "$g Cestino aperto"; host LEGGI cestino; sleep 25; host TASTI 'shift-h shift-m shift-l t'; sleep 3; host TASTI meta_l-backspace
  i=0; while [ $i -lt 30 ] && [ ! -e "$casa/HMLprova/HMLt.txt" ]; do sleep 2; i=$((i + 2)); done
  if [ -e "$casa/HMLprova/HMLt.txt" ]; then echo "HMLBN ESITO $g: rimesso a posto SI"; butta "$g" HMLt.txt; else echo "HMLBN ESITO $g: rimesso a posto NO, sta in $(dove HMLt.txt)"; finestre_ora "$g rimetti"; host LEGGI rimetti; sleep 25; host TASTI esc; fi
  svuota "$g" "${2:-}"
  fermo 120 /usr/bin/log show --start "$t" --style compact --predicate '(process == "Finder" OR process == "DesktopServicesHelper" OR process == "tccd" OR process == "sandboxd") AND (messageType == error OR messageType == fault OR eventMessage CONTAINS[c] "trash")' 2>/dev/null \
    | cut -c25- | pulito | sed -E 's/\[[0-9a-f:]+\]//; s/[0-9]{3,}/N/g' | sort | uniq -c | sort -rn | head -14 | p "$g registro"; }
via() { rm -rf ${V:?}/.Trashes/$n/HML* /.Trashes/$n/HML* "$casa/.Trash"/HML*; }      # solo le cose di questa prova
cerca() { # Spotlight: un file nuovo si trova per nome?
  f=HMLspot$1.txt; command echo "$1" >"$casa/$f"; /usr/sbin/chown "$u" "$casa/$f"; i=0; while [ $i -lt 60 ] && ! come /usr/bin/mdfind -name $f 2>/dev/null | grep -q $f; do sleep 5; i=$((i + 5)); done
  [ $i -lt 60 ] && echo "HMLBN ESITO Spotlight $1: trova un file nuovo SI" || { echo "HMLBN ESITO Spotlight $1: trova un file nuovo NO"; /usr/bin/mdutil -s / 2>&1 | p Spotlight; }; vivo mds || echo "HMLBN Spotlight $1: mds non c'è"; }

/usr/bin/sudo -u "$u" /usr/bin/defaults -currentHost write com.apple.screensaver idleTime -int 0; /usr/bin/pmset -a displaysleep 0 sleep 0 2>&1 | p energia
/usr/bin/caffeinate -dimsu -t 20000 >/dev/null 2>&1 &
/sbin/mount | grep -E ' on (/|/System/Volumes/Data) ' | pulito | p volumi
cerca prima; giro difetto
# 1: la cartella del Cestino nella propria cartella, già pronta
via; mkdir -p "$casa/.Trash"; /usr/sbin/chown "$u:staff" "$casa/.Trash"; chmod 700 "$casa/.Trash"; finder; giro casa
# 2: il Cestino di un utente nel volume finto diventa un collegamento a quello vero
via; [ -d /.Trashes/$n ] || { mkdir -p /.Trashes; chmod 1333 /.Trashes; mkdir /.Trashes/$n; /usr/sbin/chown "$u:staff" /.Trashes/$n; chmod 700 /.Trashes/$n; }
rmdir "$casa/.Trash" 2>/dev/null; rm -rf ${V:?}/.Trashes/$n; ln -s /.Trashes/$n $V/.Trashes/$n; finder; giro utente PREMI
# 3: tutta la cartella dei Cestini, un collegamento solo, che può fare solo root
via; rm -rf ${V:?}/.Trashes; ln -s /.Trashes $V/.Trashes; finder; giro tutti PREMI
cerca dopo
