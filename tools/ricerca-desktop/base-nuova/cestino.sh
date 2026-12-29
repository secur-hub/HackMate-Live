# Parte di prova.sh, letta da lì: il Cestino del Finder, con la tastiera e il mouse finti (cestino.py, dalla parte dell'host).
# Su un PC vero un .dmg buttato è finito in /System/Volumes/Data/.Trashes (il volume finto AnxData), il Finder poi lo cercava in
# /.Trashes e non lo svuotava; una cartella invece è stata eliminata subito, dopo una domanda. Qui, da ogni cartella: va nel
# Cestino, chiede di eliminare subito, o altro? E dove finisce? Com'è oggi e con tre rimedi. Il nome dell'account non esce mai.
u=$(/usr/bin/stat -f %Su /dev/console); n=$(/usr/bin/id -u "$u"); casa=$(eval command echo "~$u"); V=/System/Volumes/Data; K=0; U=/Volumes/HMLFAT
POSTI="$V/.Trashes/$n /.Trashes/$n $casa/.Trash $U/.Trashes/$n"
come() { fermo 60 /bin/launchctl asuser "$n" /usr/bin/sudo -u "$u" "$@"; }
due_volte() { echo "HMLBN $1"; sleep 1; echo "HMLBN $1"; }
host() { K=$((K + 1)); due_volte "$1 $K $2 ."; }      # TASTI, PREMI (una parola sullo schermo) o LEGGI: l'host obbedisce una volta per numero
pulito() { sed -E "s/$u/UTENTE/g; s/[0-9A-F]{8}-[0-9A-F-]{27}/ID/g; s/0x[0-9a-f]+/N/g"; }
c_era() { [ -e "$1" ] || [ -L "$1" ]; }
dove() { for c in $POSTI; do c_era "$c/$1" && command echo "$c"; done | pulito | tr '\n' ' '; }
cartelle() { for c in $V/.Trashes $V/.Trashes/$n /.Trashes /.Trashes/$n "$casa/.Trash"; do /bin/ls -lden "$c" 2>&1; done | pulito | p "$1"; }
dentro() { for c in $POSTI; do /bin/ls -A "$c/" 2>/dev/null; done | grep '^HML' | sort -u; }
restano() { dentro | wc -l | tr -d ' '; }
spazio() { /bin/df -k / | awk 'END {print int($4 / 1024)}'; }
finestre_ora() { # quante finestre ha il Finder e dove: un avviso si vede qui anche senza leggerlo
  come /usr/bin/osascript -l JavaScript -e 'ObjC.import("CoreGraphics"); ObjC.import("Foundation"); var o = []; var a = ObjC.deepUnwrap(ObjC.castRefToObject($.CGWindowListCopyWindowInfo(17, 0)));
    a.forEach(function (w) { var b = w.kCGWindowBounds; if (w.kCGWindowOwnerName == "Finder" && b.Width < 1900) o.push(b.Width + "x" + b.Height + " livello " + w.kCGWindowLayer) }); "Finder: " + o.join(", ")' 2>&1 | p "$1"; }
finder() { /usr/bin/pkill -x Finder; sleep 8; i=0; while [ $i -lt 60 ] && ! vivo Finder; do sleep 2; i=$((i + 2)); done; sleep 10; }
cartella_di() { case $1 in HMLdesk*) c=$casa/Desktop ;; HMLdocu*) c=$casa/Documents ;; HMLdown*) c=$casa/Downloads ;; HMLappl*) c=/Applications ;; HMLcasa*) c=$casa ;; HMLcomu*) c=/Users/Shared ;; HMLradi*) c=/ ;; HMLusb*) c=$U ;; esac; command echo "$c"; }
FILE="HMLdesk.txt HMLdocu.txt HMLdown.dmg HMLappl.app HMLcasa.txt HMLcomu.txt HMLradi.txt HMLusbf.txt"; CARTELLE="HMLdeskc HMLdeskv HMLdocuc HMLdownc HMLapplc HMLcasac HMLusbc"      # v = vuota
prepara() { # un file e una cartella in ogni posto, dell'account normale
  for x in $FILE $CARTELLE; do o="$(cartella_di $x)/$x"; rm -rf "$o"
    case $x in *.app) /bin/cp -R /System/Applications/Calculator.app "$o" ;; *.dmg) /bin/dd if=/dev/urandom of="$o" bs=1048576 count=300 2>/dev/null ;;
    *.txt) command echo testo >"$o" ;; *v) mkdir "$o" ;; *) mkdir -p "$o/dentro"; for y in 1 2 dentro/3; do command echo "$y" >"$o/$y"; done ;; esac
    [ -e "$o" ] || echo "HMLBN $x: non creato"; case $x in HMLusb*) ;; *) /usr/sbin/chown -R "$u:staff" "$o" ;; esac; done 2>&1 | pulito | p prepara; }
butta() { # butta GIRO NOME: lo si seleziona nel Finder e Cmd-Backspace; se chiede qualcosa si legge e si risponde di no
  o="$(cartella_di "$2")/$2"; c_era "$o" || return; [ "$(restano)" = 0 ] && z=vuoto || z=pieno
  come /usr/bin/open -R "$o" 2>&1 | p "$1"; sleep 5; host TASTI meta_l-backspace
  i=0; while [ $i -lt 12 ] && c_era "$o"; do sleep 2; i=$((i + 2)); done; sleep 1; w=$(dove "$2")
  if ! c_era "$o"; then [ -n "$w" ] && echo "HMLBN ESITO $1: $2 nel Cestino SI, sta in $w(era $z)" || echo "HMLBN ESITO $1: $2 nel Cestino NO, SPARITO (era $z)"
  else echo "HMLBN ESITO $1: $2 nel Cestino NO, è ancora al suo posto (era $z)"; finestre_ora "$1 $2"; host LEGGI "$1-$2"; sleep 25; host TASTI esc; sleep 2; fi; }
apri_cestino() { host TASTI "ctrl-f3 $NOME_CESTINO ret"; sleep 12; }      # dal Dock, con la tastiera
rimetti() { # rimetti GIRO NOME TASTI: nella finestra del Cestino si sceglie scrivendone il nome, e di nuovo Cmd-Backspace
  [ -n "$(dove "$2")" ] || { echo "HMLBN ESITO $1: $2 rimesso a posto NO, non era nel Cestino"; return; }
  apri_cestino; finestre_ora "$1 Cestino aperto"; host TASTI "shift-h shift-m shift-l $3"; sleep 4; host TASTI meta_l-backspace; o="$(cartella_di "$2")/$2"
  i=0; while [ $i -lt 20 ] && ! c_era "$o"; do sleep 2; i=$((i + 2)); done
  if c_era "$o" && [ -z "$(dove "$2")" ]; then echo "HMLBN ESITO $1: $2 rimesso a posto SI"; else echo "HMLBN ESITO $1: $2 rimesso a posto NO, sta in $(dove "$2")"; finestre_ora "$1 rimetti"; host LEGGI "$1-rimetti"; sleep 25; host TASTI esc; fi; }
svuota() { # svuota GIRO [PREMI]: Cmd-Maiusc-Backspace, poi l'avviso si conferma con Invio o premendo il pulsante
  a=$(spazio); q=$(restano); come /usr/bin/open -a Finder; sleep 4; finestre_ora "$1 prima"; host TASTI meta_l-shift-backspace; sleep 6; finestre_ora "$1 avviso"; host LEGGI "$1-avviso"; sleep 30
  if [ "${2:-}" = PREMI ]; then host PREMI 'Empty|Svuota'; sleep 20; else host TASTI ret; fi
  i=0; while [ $i -lt 40 ] && [ "$(restano)" != 0 ]; do sleep 2; i=$((i + 2)); done; sleep 5; finestre_ora "$1 dopo"; host LEGGI "$1-dopo"; sleep 30; /bin/sync
  r=$(restano); [ "$q" != 0 ] && [ "$r" = 0 ] && echo "HMLBN ESITO $1: svuotato SI ($q cose, ${2:-Invio})" || { echo "HMLBN ESITO $1: svuotato NO, restano $r cose su $q (${2:-Invio})"; dentro | tr '\n' ' ' | p "$1 restano"; }
  echo "HMLBN $1: MB liberi prima $a, dopo $(spazio)"; host TASTI esc; }
giro() { # giro NOME [PREMI]
  riapri; g=$1; echo "HMLBN giro $g a $(dall) s"; t=$(/bin/date '+%Y-%m-%d %H:%M:%S'); prepara; cartelle "$g inizio"
  # la prima cosa trova il Cestino vuoto: nel primo giro una cartella, come sul PC vero, negli altri un file
  [ "$g" != difetto ] || butta "$g" HMLdeskv
  for x in $FILE $CARTELLE; do butta "$g" $x; done; cartelle "$g buttati"
  rimetti "$g" HMLcasa.txt 'c a s a dot'; rimetti "$g" HMLdownc 'd o w n c'; butta "$g" HMLcasa.txt; butta "$g" HMLdownc
  svuota "$g" "${2:-}"
  fermo 120 /usr/bin/log show --start "$t" --style compact --predicate '(process == "Finder" OR process == "DesktopServicesHelper" OR process == "tccd" OR process == "sandboxd") AND (messageType == error OR messageType == fault OR eventMessage CONTAINS[c] "trash")' 2>/dev/null \
    | cut -c25- | pulito | sed -E 's/\[[0-9a-f:]+\]//; s/[0-9]{3,}/N/g' | sort | uniq -c | sort -rn | head -14 | p "$g registro"; }
via() { rm -rf ${V:?}/.Trashes/$n/HML* /.Trashes/$n/HML* "$casa/.Trash"/HML* ${U:?}/.Trashes/$n/HML*; }      # solo le cose di questa prova
cerca() { # Spotlight: un file nuovo si trova per nome?
  f=HMLspot$1.txt; command echo "$1" >"$casa/$f"; /usr/sbin/chown "$u" "$casa/$f"; i=0; while [ $i -lt 60 ] && ! come /usr/bin/mdfind -name $f 2>/dev/null | grep -q $f; do sleep 5; i=$((i + 5)); done
  [ $i -lt 60 ] && echo "HMLBN ESITO Spotlight $1: trova un file nuovo SI" || { echo "HMLBN ESITO Spotlight $1: trova un file nuovo NO"; /usr/bin/mdutil -s / 2>&1 | p Spotlight; }; vivo mds || echo "HMLBN Spotlight $1: mds non c'è"; }

/usr/bin/sudo -u "$u" /usr/bin/defaults -currentHost write com.apple.screensaver idleTime -int 0; /usr/bin/pmset -a displaysleep 0 sleep 0 2>&1 | p energia
/usr/bin/caffeinate -dimsu -t 20000 >/dev/null 2>&1 &
l=$(come /usr/bin/defaults read -g AppleLanguages 2>/dev/null | tr -d ' "()\n' | cut -c1-5); case $l in it*) NOME_CESTINO='c e s t' ;; *) NOME_CESTINO='t r a s' ;; esac; echo "HMLBN lingua ${l:-?}"
/sbin/mount | grep -E ' on (/|/System/Volumes/Data) ' | pulito | p volumi
due_volte 'METTI HMLFAT 1'; aspetta 60 montato HMLFAT || echo "HMLBN la chiavetta non si è aperta"
cerca prima; giro difetto
# 1: la cartella del Cestino nella propria cartella, già pronta
via; mkdir -p "$casa/.Trash"; /usr/sbin/chown "$u:staff" "$casa/.Trash"; chmod 700 "$casa/.Trash"; finder; giro casa
# 2: il Cestino di un utente nel volume finto diventa un collegamento a quello vero
via; [ -d /.Trashes/$n ] || { mkdir -p /.Trashes; chmod 1333 /.Trashes; mkdir /.Trashes/$n; /usr/sbin/chown "$u:staff" /.Trashes/$n; chmod 700 /.Trashes/$n; }
rm -f "$casa/.Trash/.DS_Store"; rmdir "$casa/.Trash" 2>/dev/null; rm -rf ${V:?}/.Trashes/$n; mkdir -p $V/.Trashes; ln -s /.Trashes/$n $V/.Trashes/$n; finder; giro utente PREMI
# 3: tutta la cartella dei Cestini, un collegamento solo, che può fare solo root
via; rm -rf ${V:?}/.Trashes; ln -s /.Trashes $V/.Trashes; finder; giro tutti PREMI
cerca dopo
