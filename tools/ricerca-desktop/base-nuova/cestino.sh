# Parte di prova.sh, letta da lì: il Cestino del Finder, con la tastiera e il mouse finti (cestino.py, dalla parte dell'host).
# Senza rimedio (52539757147) da ogni cartella il Finder chiedeva di eliminare subito. Qui il rimedio vero (nel-disco/cestino): messo
# dalla live, oppure, su un disco d7a1104, lanciato a mano con dei file già finiti nel posto sbagliato. Tre avvii: il primo account
# butta da ogni cartella, rimette a posto e svuota, poi lascia due cose; un secondo account; di nuovo il primo.
# Il nome dell'account non esce mai. Negli ESITO che si controllano niente lettere accentate: la seriale le cambia.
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
  come /usr/bin/osascript -l JavaScript -e 'ObjC.import("CoreGraphics"); ObjC.import("AppKit"); var o = []; var a = ObjC.deepUnwrap(ObjC.castRefToObject($.CGWindowListCopyWindowInfo(17, 0)));
    a.forEach(function (w) { var b = w.kCGWindowBounds; if (w.kCGWindowOwnerName == "Finder" && b.Width < 1900) o.push(b.Width + "x" + b.Height + " livello " + w.kCGWindowLayer) }); "Finder: " + o.join(", ") + "; davanti " + ObjC.unwrap($.NSWorkspace.sharedWorkspace.frontmostApplication.localizedName)' 2>&1 | p "$1"; }
cartella_di() { case $1 in HMLdesk*) c=$casa/Desktop ;; HMLdocu*) c=$casa/Documents ;; HMLdown*) c=$casa/Downloads ;; HMLapp*) c=/Applications ;; HMLcasa*) c=$casa ;; HMLcomu*) c=/Users/Shared ;; HMLradi*) c=/ ;; HMLusb*|HMLprov*) c=$U ;; esac; command echo "$c"; }
FILE="HMLdesk.txt HMLdocu.txt HMLdown.dmg HMLappl.app HMLcasa.txt HMLcomu.txt HMLradi.txt HMLusbf.txt"; CARTELLE="HMLdeskc HMLdeskv HMLdocuc HMLdownc HMLapp2c HMLcasac HMLusbc"      # v = vuota
prepara() { # un file e una cartella in ogni posto, dell'account normale
  for x in $FILE $CARTELLE; do o="$(cartella_di $x)/$x"; rm -rf "$o"
    case $x in *.app) /bin/cp -R /System/Applications/Calculator.app "$o" ;; *.dmg) /bin/dd if=/dev/urandom of="$o" bs=1048576 count=300 2>/dev/null ;;
    *.txt) command echo testo >"$o" ;; *v) mkdir "$o" ;; *) mkdir -p "$o/dentro"; for y in 1 2 dentro/3; do command echo "$y" >"$o/$y"; done ;; esac
    [ -e "$o" ] || echo "HMLBN $x: non creato"; case $x in HMLusb*) ;; *) /usr/sbin/chown -R "$u:staff" "$o" ;; esac; done 2>&1 | pulito | p prepara; }
lettere() { # il testo in nomi di tasti, con la tastiera di adesso
  printf '%s' "$1" | /usr/bin/fold -w 1 | while read -r y || [ -n "$y" ]; do case $y in [A-Z]) command echo "shift-$y" | tr 'A-Z' 'a-z' ;; .) command echo dot ;; /) [ "$NOME_CESTINO" = 'c e s t' ] && command echo shift-7 || command echo slash ;; *) command echo "$y" ;; esac; done | tr '\n' ' '; }
SCELTA=apri      # con l'Anathema della 1.12, nel simulatore, «open -R» non mostra niente nel Finder (52559944989): allora si fa tutto coi tasti
scegli() { # scegli GIRO PERCORSO: la finestra della cartella, con quella cosa scelta
  if [ $SCELTA = apri ]; then come /usr/bin/open -R "$2" 2>&1 | p "$1"; sleep 5; return; fi
  come /usr/bin/open -a Finder; sleep 2; host TASTI 'esc meta_l-alt-w meta_l-n'; sleep 3; y=${2%/*}
  case $y in $casa/Desktop) k=meta_l-shift-d ;; $casa/Documents) k=meta_l-shift-o ;; $casa/Downloads) k=meta_l-alt-l ;; $casa) k=meta_l-shift-h ;; /Applications) k=meta_l-shift-a ;; *) k="meta_l-shift-g $(lettere "${y:-/}")ret" ;; esac
  host TASTI "$k"; sleep 5; host TASTI "$(lettere "${2##*/}" | sed 's/ $//')"; sleep 9; }
butta() { # butta GIRO NOME: lo si seleziona nel Finder e Cmd-Backspace; se chiede qualcosa si legge e si risponde di no
  o="$(cartella_di "$2")/$2"; c_era "$o" || return; [ "$(restano)" = 0 ] && z=vuoto || z=pieno
  scegli "$1" "$o"; host TASTI meta_l-backspace
  i=0; while [ $i -lt 12 ] && c_era "$o"; do sleep 2; i=$((i + 2)); done; sleep 1; w=$(dove "$2")
  if ! c_era "$o"; then [ -n "$w" ] && echo "HMLBN ESITO $1: $2 nel Cestino SI, sta in $w(era $z)" || echo "HMLBN ESITO $1: $2 nel Cestino NO, SPARITO (era $z)"
  else echo "HMLBN ESITO $1: $2 nel Cestino NO, è ancora al suo posto (era $z)"; finestre_ora "$1 $2"; host LEGGI "$1-$2"; sleep 20; host TASTI esc; sleep 2; fi; }
apri_cestino() { host TASTI "ctrl-f3 $NOME_CESTINO ret"; sleep 12; }      # dal Dock, con la tastiera
rimetti() { # rimetti GIRO NOME TASTI: nella finestra del Cestino si sceglie scrivendone il nome, e di nuovo Cmd-Backspace
  [ -n "$(dove "$2")" ] || { echo "HMLBN ESITO $1: $2 rimesso a posto NO, non era nel Cestino"; return; }
  apri_cestino; finestre_ora "$1 Cestino aperto"; host TASTI "shift-h shift-m shift-l $3"; sleep 4; host TASTI meta_l-backspace; o="$(cartella_di "$2")/$2"
  i=0; while [ $i -lt 20 ] && ! c_era "$o"; do sleep 2; i=$((i + 2)); done
  if c_era "$o" && [ -z "$(dove "$2")" ]; then echo "HMLBN ESITO $1: $2 rimesso a posto SI"; else echo "HMLBN ESITO $1: $2 rimesso a posto NO, sta in $(dove "$2")"; finestre_ora "$1 rimetti"; host LEGGI "$1-rimetti"; sleep 25; host TASTI esc; fi; }
disco_fermo() { # disco_fermo GIRO: due letture a 30 s con meno di 10 MB di differenza, al massimo 5 minuti; un account nuovo scrive ancora
  s0=$(spazio); for giri in 1 2 3 4 5 6 7 8 9 10; do sleep 30; s1=$(spazio); x=$((s1 - s0)); s0=$s1; [ ${x#-} -ge 10 ] || { echo "HMLBN $1: disco fermo dopo $((giri * 30)) s, liberi $s1 MB"; return 0; }; done
  echo "HMLBN $1: disco NON fermo in 5 minuti, l'ultima differenza è $x MB"; return 1; }
pesi() { # pesi NOME: chi altro occupa posto, in MB: così si vede chi scrive mentre si svuota
  x=; for w in /System/Volumes/VM /private/var /.Spotlight-V100 $V "$casa/Library"; do y=$(fermo 60 /usr/bin/du -skx "$w" 2>/dev/null | awk 'END {print int($1 / 1024)}'); x="$x ${w##*/}=${y:-?}"; done; echo "HMLBN $1 occupano:$x"; }
tolti_aperti() { fermo 90 /usr/sbin/lsof -nP +L1 2>/dev/null; }      # i file tolti che un programma tiene ancora aperti: il loro spazio non torna
lsof_vede() { # la prova che lsof li vede davvero, con un file nostro
  command echo x >/Users/Shared/HMLaperto; y=$(/usr/bin/stat -f %i /Users/Shared/HMLaperto); /usr/bin/tail -f /Users/Shared/HMLaperto >/dev/null 2>&1 & coda=$!; sleep 2; rm /Users/Shared/HMLaperto
  tolti_aperti | awk -v n="$y" '$9 == n {si = 1} END {exit !si}' && x=SI || x=NO; kill $coda; echo "HMLBN ESITO $1: lsof vede un file tolto e ancora aperto $x"; }
svuota() { # svuota GIRO: a disco fermo, Cmd-Maiusc-Backspace, poi l'avviso si legge e si conferma col mouse; se resta, con Invio
  grande=; for w in $POSTI; do [ ! -e "$w/HMLdown.dmg" ] || grande=$(/usr/bin/stat -f %i "$w/HMLdown.dmg"); done
  lsof_vede "$1"; pesi "$1 prima"; disco_fermo "$1"; quante=$(restano); come /usr/bin/open -a Finder; sleep 4; [ "$(altro)" = 0 ] && x=SI || x=NO; echo "HMLBN ESITO $1: nel Cestino solo cose della prova $x"
  prima=$(spazio); host TASTI meta_l-shift-backspace; sleep 6; finestre_ora "$1 avviso"; host LEGGI "$1-avviso"; sleep 20
  host PREMI 'Empty|Svuota|Vuota'; con=mouse; vuoto || { con=Invio; host TASTI ret; vuoto; }; /bin/sync; da=$(dall)
  r=$(restano); [ "$quante" != 0 ] && [ "$r" = 0 ] && echo "HMLBN ESITO $1: svuotato SI ($quante cose, $con)" || { echo "HMLBN ESITO $1: svuotato NO, restano $r cose su $quante"; dentro | tr '\n' ' ' | p "$1 restano"; finestre_ora "$1 dopo"; }
  # il file da 300 MB: non è più in nessun Cestino (nemmeno in quelli messi da parte o di altri) e nessuno lo tiene aperto
  if [ -n "$grande" ]; then
    x=$(for w in /.Trashes $V/.Trashes* /Users/*/.Trash $U/.Trashes; do [ -L "$w" ] || /usr/bin/find -x "$w" -inum "$grande" 2>/dev/null; done | wc -l | tr -d ' '); [ "$x" = 0 ] && x=SI || x="NO ($x)"; echo "HMLBN ESITO $1: il file da 300 MB non sta in nessun Cestino $x"
    tolti_aperti >$Q/aperti; x=$(awk -v n="$grande" '$9 == n {print $1}' $Q/aperti | sort | uniq -c | tr '\n' ' '); [ -z "$x" ] && echo "HMLBN ESITO $1: nessun programma lo tiene aperto SI" || echo "HMLBN ESITO $1: nessun programma lo tiene aperto NO: $x"
    echo "HMLBN $1: tutti i file tolti e ancora aperti pesano $(awk '$5 == "REG" {t += $7} END {print int(t / 1048576)}' $Q/aperti) MB"; rm -f $Q/aperti
  fi
  k=NO; lette=; for giri in 0 1 2 3 4 5 6 7 8 9 10 11 12; do x=$(($(spazio) - prima)); lette="$lette $x"; [ $x -lt 250 ] || { k=SI; break; }; sleep 15; done; echo "HMLBN $1: MB liberati ogni 15 s:$lette"
  if [ $k = NO ]; then disco_fermo "$1"; x=$(($(spazio) - prima)); [ $x -lt 250 ] || k=SI; pesi "$1 dopo"
    /bin/dd if=/dev/urandom of=/Users/Shared/HMLcontrollo bs=1048576 count=300 2>/dev/null; /bin/sync; sleep 20; y=$(spazio); rm /Users/Shared/HMLcontrollo; /bin/sync; sleep 60; echo "HMLBN $1: 300 MB tolti con rm ne liberano $(($(spazio) - y))"; fi
  echo "HMLBN ESITO $1: spazio liberato $k ($x MB, dopo $(($(dall) - da)) s)"; host TASTI esc; }
segni() { # dove il Finder si segna da dove veniva ogni cosa, per «Ripristina»: quanti segni ci sono, senza nomi
  for c in $POSTI; do [ ! -e "$c/.DS_Store" ] || echo "$c: $(/usr/bin/stat -f %z "$c/.DS_Store") byte, posti segnati $(LC_ALL=C /usr/bin/grep -ao ptbL "$c/.DS_Store" | wc -l | tr -d ' ')"; done | pulito | p "$1 segni"; }
vuoto() { x=0; while [ $x -lt 24 ]; do [ "$(restano)" != 0 ] || return 0; sleep 2; x=$((x + 2)); done; return 1; }
risponde() { # risponde GIRO: il Finder deve prima buttare un file di controllo dalla chiavetta, che funziona anche senza rimedio
  for j in 1 2 3; do command echo prova >$U/HMLprov.txt; scegli "$1" $U/HMLprov.txt; host TASTI meta_l-backspace
    x=0; while [ $x -lt 20 ] && [ -e $U/HMLprov.txt ]; do sleep 2; x=$((x + 2)); done
    if [ ! -e $U/HMLprov.txt ] && [ -e $U/.Trashes/$n/HMLprov.txt ]; then rm $U/.Trashes/$n/HMLprov.txt; echo "HMLBN ESITO $1: il Finder risponde SI (tentativo $j, $SCELTA)"; return 0; fi
    finestre_ora "$1 controllo $j"; host LEGGI "$1-controllo"; sleep 20; /bin/ps -axo stat=,etime=,comm= | awk '/Finder$|WindowManager$|loginwindow$/' | p "$1"; host TASTI esc; sleep 5; SCELTA=tasti; done
  echo "HMLBN ESITO $1: il Finder risponde NO, prova non valida"; return 1; }
altro() { for c in $POSTI; do /bin/ls -A "$c/" 2>/dev/null; done | sort -u | grep -v -e '^HML' -e '^\.DS_Store$' -e '^\._' -e '^Cestino di prima' | wc -l | tr -d ' '; }      # quello che non è della prova
giro() { # giro NOME
  riapri; g=$1; echo "HMLBN giro $g a $(dall) s"; risponde "$g" || return; prepara; cartelle "$g inizio"
  for x in $FILE $CARTELLE; do butta "$g" $x; done; cartelle "$g buttati"
  rimetti "$g" HMLcasa.txt 'c a s a dot'; rimetti "$g" HMLdownc 'd o w n c'; butta "$g" HMLcasa.txt; butta "$g" HMLdownc
  svuota "$g"; }
cerca() { # Spotlight: un file nuovo si trova per nome?
  f=HMLspot$1.txt; command echo "$1" >"$casa/$f"; /usr/sbin/chown "$u" "$casa/$f"; i=0; while [ $i -lt 60 ] && ! come /usr/bin/mdfind -name $f 2>/dev/null | grep -q $f; do sleep 5; i=$((i + 5)); done
  [ $i -lt 60 ] && echo "HMLBN ESITO Spotlight $1: trova un file nuovo SI" || { echo "HMLBN ESITO Spotlight $1: trova un file nuovo NO"; /usr/bin/mdutil -s / 2>&1 | p Spotlight; }; vivo mds || echo "HMLBN Spotlight $1: mds non c'è"; }

collegato() { [ "$(readlink $V/.Trashes)" = /.Trashes ] && echo "HMLBN ESITO $1: collegamento SI" || { echo "HMLBN ESITO $1: collegamento NO"; cartelle "$1"; }; p "$1 servizio" </Library/Logs/HackMate/cestino.log; }
tocca() { # l'account di adesso, senza diventare amministratore, può spostare il collegamento o guardare dove non deve?
  x=NO; for k in "/bin/ln -sfn /private/tmp $V/.Trashes" "/bin/rm $V/.Trashes" "/bin/mv $V/.Trashes $V/HMLx" "/bin/mv /.Trashes /HMLx" "/bin/mkdir $V/HMLx"; do come $k >/dev/null 2>&1 && { x=SI; echo "HMLBN $1: ha potuto fare: $k"; }; done
  echo "HMLBN ESITO $1: un utente cambia il collegamento $x"; collegato "$1 dopo i tentativi"; }
entra() { # entra NOME PAROLA|-: al prossimo avvio entra questo account; con «-» torna quello di prima
  [ -e $Q/kc-prima ] || { cp -p /etc/kcpassword $Q/kc-prima; chmod 600 $Q/kc-prima; }
  if [ "$2" = - ]; then cp -p $Q/kc-prima /etc/kcpassword
  else printf '%s' "$2" | /usr/bin/perl -e 'my @k = (0x7d, 0x89, 0x52, 0x23, 0xd2, 0xbc, 0xdd, 0xea, 0xa3, 0xb9, 0x1f); local $/; my $p = <STDIN>; $p .= "\0" x (12 - length($p) % 12); my $i = 0; print chr(ord($_) ^ $k[$i++ % 11]) for split //, $p' >/etc/kcpassword; fi; chmod 600 /etc/kcpassword
  /usr/bin/defaults write /Library/Preferences/com.apple.loginwindow autoLoginUser "$1"; }
secondo_account() { # un account normale, solo in questo disco finto: la password è pubblica
  fermo 90 /usr/sbin/sysadminctl -addUser hmldue -fullName hmldue -password prova-due 2>&1 | grep -v -i guid | p account; /usr/bin/id hmldue 2>&1 | p account
  /usr/sbin/createhomedir -c -u hmldue >/dev/null 2>&1; h=/Users/hmldue; mkdir -p $h/Library/Preferences $h/Desktop $h/Documents $h/Downloads      # niente benvenuto al primo ingresso: come il primo account
  for x in com.apple.SetupAssistant .GlobalPreferences; do [ ! -f "$casa/Library/Preferences/$x.plist" ] || cp "$casa/Library/Preferences/$x.plist" $h/Library/Preferences/; done; /usr/sbin/chown -R hmldue:staff $h
  /usr/bin/id hmldue >/dev/null 2>&1 && [ -d $h/Library ] && echo "HMLBN ESITO secondo account pronto SI" || echo "HMLBN ESITO secondo account pronto NO"; }

[ -e /Library/LaunchDaemons/org.hackmate.cestino.plist ] && x=1 || x=0; AVVIO=$(cat $Q/cestino-avvio 2>/dev/null || command echo $x); command echo $((AVVIO + 1)) >$Q/cestino-avvio
/usr/bin/sudo -u "$u" /usr/bin/defaults -currentHost write com.apple.screensaver idleTime -int 0; /usr/bin/pmset -a displaysleep 0 sleep 0 2>&1 | p energia
/usr/bin/caffeinate -dimsu -t 20000 >/dev/null 2>&1 &
l=$(come /usr/bin/osascript -l JavaScript -e 'ObjC.import("Foundation"); $.NSLocale.preferredLanguages.objectAtIndex(0).js' 2>/dev/null | head -1 | cut -c1-5); case $l in it*) NOME_CESTINO='c e s t' ;; *) NOME_CESTINO='t r a s' ;; esac; echo "HMLBN lingua ${l:-?}"
/sbin/mount | grep -E ' on (/|/System/Volumes/Data) ' | pulito | p volumi; /bin/ls -lden $V / | p volumi
echo "HMLBN Finder partito da $(/bin/ps -axo etime=,comm= | awk '/Finder$/ {print $1; exit}'), macOS da $(dall) s, adesso $(/bin/date +%H:%M:%S)"
echo "HMLBN cestino avvio $AVVIO, account $n"
due_volte 'METTI HMLFAT 1'; aspetta 60 montato HMLFAT || echo "HMLBN la chiavetta non si è aperta"
case $AVVIO in
0)    # disco già installato: due cose nel posto sbagliato, lo script a mano, e si riavvia
    [ -d $V/.Trashes ] || { mkdir -m 1311 $V/.Trashes; }; [ -d $V/.Trashes/$n ] || { mkdir -m 700 $V/.Trashes/$n; /usr/sbin/chown "$u:staff" $V/.Trashes/$n; }
    mkdir $V/.Trashes/$n/HMLvecc; for x in HMLvecc/uno.txt HMLvecc.txt; do command echo "vecchio" >"$V/.Trashes/$n/$x"; done; /usr/sbin/chown -R "$u:staff" $V/.Trashes/$n/HMLvecc*; cartelle 'a mano prima'
    /bin/sh $Q/rimedio.sh 2>&1 | p 'a mano'; x=$(/usr/bin/find /.Trashes/$n -name 'HMLvecc*' -o -name uno.txt | wc -l | tr -d ' '); [ "$x" = 3 ] && echo "HMLBN ESITO a mano: le cose di prima sono nel Cestino SI" || echo "HMLBN ESITO a mano: le cose di prima sono nel Cestino NO ($x)"
    /usr/bin/find /.Trashes/$n -name 'HMLvecc*' -exec /bin/ls -ldn {} \; | p 'a mano'; collegato mano ;;
1)
  collegato primo; grep -q "Finder era già aperto" /Library/Logs/HackMate/cestino.log && x=NO || x=SI; echo "HMLBN ESITO primo: collegamento fatto prima del Finder $x"
  cerca prima; giro primo; tocca primo
  for x in /.Trashes/$n/Cestino*; do [ -e "$x" ] && echo "HMLBN ESITO a mano: svuotate anche le cose di prima NO"; done
  FILE="HMLdesk.txt HMLdown.dmg HMLusbf.txt"; CARTELLE=; prepara; for x in $FILE; do butta lasciati $x; done; segni lasciati; secondo_account; entra hmldue prova-due; cerca dopo; segni primo-fine
  command echo "$u" >$Q/primo; command echo "$n" >$Q/primo-n; chmod 600 $Q/primo ;;
2)
  a=$(cat $Q/primo-n); [ "$n" != "$a" ] && echo "HMLBN ESITO secondo account entrato SI" || echo "HMLBN ESITO secondo account entrato NO"
  collegato secondo; for x in /.Trashes /.Trashes/$a $V/.Trashes/$a /.Trashes/$a/HMLdesk.txt; do come /bin/ls "$x" >/dev/null 2>&1 && echo "HMLBN ESITO secondo: legge $x SI" || echo "HMLBN ESITO secondo: legge $x NO"; done
  come /bin/rm -rf /.Trashes/$a/HMLdesk.txt >/dev/null 2>&1; apri_cestino; host LEGGI secondo-cestino; sleep 20; finestre_ora 'secondo Cestino aperto'
  FILE="HMLdesk.txt HMLdocu.txt HMLdown.dmg HMLcasa.txt"; CARTELLE="HMLdeskv HMLdocuc HMLdownc"; giro secondo; tocca secondo
  [ -e /.Trashes/$a/HMLdesk.txt ] && [ -e /.Trashes/$a/HMLdown.dmg ] && echo "HMLBN ESITO secondo: le cose del primo sono rimaste SI" || echo "HMLBN ESITO secondo: le cose del primo sono rimaste NO"
  entra "$(cat $Q/primo)" - ;;
*)
  [ "$n" = "$(cat $Q/primo-n)" ] && echo "HMLBN ESITO terzo: di nuovo il primo account SI" || echo "HMLBN ESITO terzo: di nuovo il primo account NO"
  collegato terzo; [ "$(dentro | tr '\n' ' ')" = 'HMLdesk.txt HMLdown.dmg HMLusbf.txt ' ] && echo "HMLBN ESITO terzo: dopo il riavvio tutto ancora nel Cestino SI" || { echo "HMLBN ESITO terzo: dopo il riavvio tutto ancora nel Cestino NO"; cartelle terzo; }
  # la cosa buttata dalla chiavetta non passa dal rimedio: se «Ripristina» non va nemmeno per quella, non dipende da lui
  segni terzo; if risponde terzo; then rimetti terzo HMLdesk.txt 'd e s k dot'; rimetti terzo HMLusbf.txt 'u s b f'; butta terzo HMLdesk.txt; svuota terzo; fi; cerca terzo ;;
esac
