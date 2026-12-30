#!/bin/sh
# HackMate Assistenza dentro macOS 27 simulato. Servizio di launchd messo SOLO nel disco della prova: il programma vero non ne
# ha. Tutto sulla console (seriale), righe HMLASSIST; dall'altra parte c'è ospite.py, con il portalino finto e la console finta.
exec >/dev/console 2>&1
# il kernel scrive sulla stessa console e può spezzare una riga: gli esiti si ripetono tutti alla fine
d() { exec >/dev/console 2>&1; echo "HMLASSIST $*"; case $* in "ESITO "*) echo "HMLASSIST $*" >>/var/tmp/hml-esiti ;; esac; }
p() { while IFS= read -r l || [ -n "$l" ]; do printf 'HMLASSIST %s %.230s\n' "$1" "$l"; done; }
vivo() { /bin/ps -axo comm 2>/dev/null | grep -q "/$1\$"; }
conta() { /bin/ps -axo args= | grep -c "$1"; }
R="/Applications/HackMate Assistenza.app/Contents/Resources"; T=/usr/local/hml-prova
i=0; while ! vivo Finder && [ $i -lt 240 ]; do sleep 10; i=$((i + 1)); done
vivo Finder && d "ESITO scrivania SI" || d "ESITO scrivania NO"
sleep 40; exec >/dev/console 2>&1
u=$(/usr/bin/stat -f %Su /dev/console); n=$(/usr/bin/id -u "$u")
# nessuno tocca mouse e tastiera per molti minuti: lo schermo non deve spegnersi (nella run 52377085773 è successo)
/usr/bin/pmset -a displaysleep 0 sleep 0 | p energia; /usr/bin/caffeinate -dimsu -t 20000 >/dev/null 2>&1 &
utente() { /bin/launchctl asuser "$n" /usr/bin/sudo -u "$u" -H "$@" 2>&1; }
/usr/bin/sw_vers | p sistema
if [ "$(cat $T/parti)" = tutto ]; then
/usr/bin/perl -v | sed -n 2p | p perl
for m in Compress::Raw::Zlib Digest::SHA JSON::PP MIME::Base64 Time::HiRes Encode; do /usr/bin/perl -M$m -e 'printf "%s %s\n", $ARGV[0], $ARGV[0]->VERSION' $m 2>&1 | p modulo; done
for x in /usr/bin/python3 /usr/bin/osascript /usr/bin/curl /usr/sbin/ioreg /usr/sbin/system_profiler /usr/bin/log /usr/sbin/kextstat /usr/bin/security; do [ -x $x ] && echo "$x si" || echo "$x NO"; done | p programma
/bin/ls -lR "/Applications/HackMate Assistenza.app" | p app
/bin/ls -l /private/var/log/com.apple.xpc.launchd/ /private/var/tmp/HMLMetal.log 2>&1 | p registri
/usr/bin/grep -aE 'exited (due to|with|abn)|BOOT_TIME' /private/var/log/com.apple.xpc.launchd/launchd.log | /usr/bin/awk '{k=$0; sub(/^[^(]*/,"",k); gsub(/[0-9]+/,"N",k)} !v[k]++' | head -40 | p launchd-forma
/bin/launchctl list | grep -i hackmate | p residente

# --- rapporto senza rete
d "passo rapporto senza rete"
for x in en0 en1; do /sbin/ifconfig $x down 2>/dev/null; done; sleep 3
t0=$(date +%s); utente /usr/bin/perl "$R/motore.pl" --rapporto > /tmp/hml-dove; f=$(tail -1 /tmp/hml-dove)
d "rapporto in $(( $(date +%s) - t0 )) s: $f, $(/usr/bin/stat -f '%z byte, di %Su, %Sp' "$f")"
/usr/bin/grep -qE 'END OF THE REPORT|FINE DEL RAPPORTO' "$f" && d "ESITO rapporto-senza-rete SI" || d "ESITO rapporto-senza-rete NO"
s=$(/usr/sbin/ioreg -rd1 -c IOPlatformExpertDevice | sed -n 's/.*IOPlatformSerialNumber" = "\(.*\)"/\1/p'); h=$(/usr/sbin/ioreg -rd1 -c IOPlatformExpertDevice | sed -n 's/.*IOPlatformUUID" = "\(.*\)"/\1/p'); m=$(/sbin/ifconfig en0 | awk '/ether/{print $2}')
no=; for x in "$s" "$h" "$m"; do [ -n "$x" ] && [ ${#x} -gt 3 ] && /usr/bin/grep -qiF -- "$x" "$f" && no=1; done; [ -z "$no" ] && d "ESITO niente-privati SI" || d "ESITO niente-privati NO"
/usr/bin/cut -c1-200 "$f" | /usr/bin/awk '/^####/{n=0} n++<45' | p rapporto
for x in en0 en1; do /sbin/ifconfig $x up 2>/dev/null; done
i=0; while [ $i -lt 60 ] && ! /sbin/ifconfig en0 | grep -q 'inet '; do sleep 2; i=$((i + 1)); done

d "passo motore"
export CURL_CA_BUNDLE=$T/ca.pem
utente env CURL_CA_BUNDLE=$T/ca.pem /usr/bin/perl $T/persona.pl "$R/motore.pl" > /tmp/hml-persona & q=$!
/usr/bin/tail -f /tmp/hml-persona 2>/dev/null | p A & z=$!
i=0; while kill -0 $q 2>/dev/null && [ $i -lt 1800 ]; do sleep 1; i=$((i + 1)); done; kill $q 2>/dev/null; sleep 2; kill $z 2>/dev/null
[ "$(conta '[m]otore.pl')" = 0 ] && d "ESITO motore-finito SI" || d "ESITO motore-finito NO"

else d "solo la finestra: il resto è nella run 52377085773"; fi

# in due macchine insieme: «ingresso» finisce prima della caduta, «caduta» entra con la tastiera e arriva subito lì
parte=$(cat $T/parti); d "parte $parte"
if [ "$parte" != caduta ]; then
d "passo chiavette e copia in Applicazioni"
# uno sfondo tutto uguale: sulla fotografia i nomi delle icone non si leggono (run 52554812438)
echo iVBORw0KGgoAAAANSUhEUgAAAEAAAAAoCAIAAADBrGu+AAAAOklEQVR42u3PMQ0AAAwDoPpXWDnVsHMJOCB9LgICAgICAgICAgICAgICAgICAgICAgICAgICAgICFwO8aFF41UJbNgAAAABJRU5ErkJggg== | /usr/bin/base64 -D >/Users/Shared/hml-sfondo.png; chmod 644 /Users/Shared/hml-sfondo.png
utente /usr/bin/osascript -l JavaScript -e 'ObjC.import("AppKit"); const w = $.NSWorkspace.sharedWorkspace; "messo: " + $.NSScreen.screens.js.map(s => w.setDesktopImageURLForScreenOptionsError($.NSURL.fileURLWithPath("/Users/Shared/hml-sfondo.png"), s, $({}), null)).join()' | p sfondo
# la chiavetta già inserita all'accensione ogni tanto non si apre (52554812438): si salva che cosa dice macOS, poi si toglie e si rimette
montata() { /sbin/mount | grep -q /Volumes/CHIAVETTA; }
aperta() { i=0; while [ $i -lt "$1" ] && ! montata; do sleep 5; i=$((i + 5)); done; montata; }
anonimo() { sed -E "s/$u/[utente]/g; s/[0-9A-Fa-f]{8}-[0-9A-Fa-f-]{27}/[id]/g; s/([Ss]erial[^:=]*[:=]).*/\1 [tolto]/"; }
if aperta 90; then d "ESITO chiavetta-dall-accensione-aperta-da-sola SI"
else d "ESITO chiavetta-dall-accensione-aperta-da-sola NO"
  /sbin/mount | anonimo | p nonaperta-mount; /usr/sbin/ioreg -n Root -d 1 | grep IOConsoleLocked | p nonaperta-schermo
  x=$(/usr/sbin/diskutil list external | awk '/ CHIAVETTA / {print $NF; exit}'); /usr/sbin/diskutil info "${x:-CHIAVETTA}" 2>&1 | grep -v '^ *$' | anonimo | p nonaperta-info
  /usr/bin/perl -e 'alarm 150; exec @ARGV' /usr/bin/log show --last boot --style compact --predicate '(process == "diskarbitrationd" OR process BEGINSWITH "fskit" OR process == "com.apple.fskit.msdos" OR subsystem BEGINSWITH "com.apple.FSKit" OR (process == "loginwindow" AND (eventMessage CONTAINS[c] "lock" OR eventMessage CONTAINS[c] "disk" OR eventMessage CONTAINS[c] "volume")))' 2>&1 | anonimo >/var/tmp/hml-nonaperta
  wc -l </var/tmp/hml-nonaperta | p nonaperta-righe; grep -E "${x:-disk}|CHIAVETTA|DiskArb|console user|[Ll]ocked|error|timed out" /var/tmp/hml-nonaperta | head -90 | p nonaperta
  d RIMETTI; sleep 2; d RIMETTI; sleep 20
  if aperta 60; then d "ESITO chiavetta-tolta-e-rimessa SI"
  else d "ESITO chiavetta-tolta-e-rimessa NO"; x=$(/usr/sbin/diskutil list external | awk '/ CHIAVETTA / {print $NF; exit}'); /usr/sbin/diskutil mount "${x:-CHIAVETTA}" 2>&1 | p "montata a mano"; fi; fi
/sbin/mount | grep -v 'disk1s\|devfs\|autofs\|map ' | p montati
/usr/sbin/diskutil list external | p dischi
usb() { utente /usr/bin/perl -e 'require shift; my @r = controllo_usb(); print byte("$r[0] $r[1]\n$r[2]")' "$R/motore.pl" | head -"$1" | p usb; }
usb 40
APP="HackMate Assistenza.app"; vero=$T/vero.app; mv "/Applications/$APP" $vero; mv /usr/local/hackmate/assistenza.conf $T/   # come un macOS 27 installato prima
uguale() { /usr/bin/diff -r -x assistenza.conf $vero "$1" 2>&1 | head -5 | p diverso; /usr/bin/diff -rq -x assistenza.conf $vero "$1" >/dev/null 2>&1; }
v=$(ls -d /Volumes/*/"$APP" 2>/dev/null | head -1); [ -n "$v" ] && d "ESITO iso-letta-da-macOS SI $v" || d "ESITO iso-letta-da-macOS NO"
[ -z "$v" ] || { uguale "$v" && d "ESITO iso-uguale SI" || d "ESITO iso-uguale NO"; /bin/ls -l "$v/Contents/MacOS" | p iso; }
utente /bin/sh -c 'cd /private/tmp && /usr/bin/curl -fsSL http://10.0.2.2:8080/prova.tar.gz | /usr/bin/tar -xz --strip-components 11 "*/nel-disco/assistenza/radice/Applications/HackMate Assistenza.app"' | p tar
uguale "/private/tmp/$APP" && d "ESITO scaricata-con-curl SI" || d "ESITO scaricata-con-curl NO"
f=$(ls -d /Volumes/*/HackMate-macOS/"$APP" 2>/dev/null | head -1)
utente /bin/cp -R "${f:-/manca}" /Applications/ | p copia
if uguale "/Applications/$APP"; then d "ESITO copiata-dalla-chiavetta SI"
else d "ESITO copiata-dalla-chiavetta NO"; rm -rf "/Applications/$APP"; cp -R $vero "/Applications/$APP"; mv $T/assistenza.conf /usr/local/hackmate/; fi
/bin/ls -lR "/Applications/$APP" | p app
/usr/bin/xattr -lr "/Applications/$APP" | p attributi

d "passo chiavetta a caldo"
d ATTACCA; sleep 75
/sbin/mount | grep -q /Volumes/CALDA && d "ESITO a-caldo-montata-da-sola SI" || d "ESITO a-caldo-montata-da-sola NO"
ls /dev/disk* | tr '\n' ' ' | p dev; /usr/sbin/diskutil list external | p dischi; usb 8
fi

# la password pubblica: il programma la prova con dscl da utente normale. opendirectoryd con Anathema risponde come su un Mac?
pubblica() { utente /usr/bin/perl -e 'require shift; print password_pubblica()' "$R/motore.pl"; }
# senza la password di prima dscl la chiede sulla console e non torna più (run 52414182617): sempre tutte e due, e un limite
cambia() { utente /usr/bin/perl -e 'alarm 60; exec @ARGV' /usr/bin/dscl . -passwd "/Users/$u" "$1" "$2" < /dev/null | p cambio; }
provo() { utente /usr/bin/dscl . -authonly "$u" "$1" | sed "s/$u/[utente]/g" | p "dscl-$2"; utente /usr/bin/perl -e 'exit(system("/usr/bin/dscl", ".", "-authonly", @ARGV) ? 1 : 0)' "$u" "$1" >/dev/null && d "dscl-$2: apre" || d "dscl-$2: non apre"; }
base=$(sed -n "s/^my \$PUBBLICA = '\([^']*\)'.*/\1/p" "$R/motore.pl"); p accesso < /usr/local/hackmate/accesso.conf
/usr/bin/dscl . -read /Groups/admin GroupMembership | sed "s/$u/[utente]/g" | p amministratori
vecchia=$(/usr/bin/perl -e 'my @k = (0x7d, 0x89, 0x52, 0x23, 0xd2, 0xbc, 0xdd, 0xea, 0xa3, 0xb9, 0x1f); my $i = 0; local $/; for (unpack "C*", <STDIN>) { my $c = $_ ^ $k[$i++ % 11]; last unless $c; print chr $c }' < /etc/kcpassword)
if [ "$parte" = caduta ]; then           # con la password della copia, che non è pubblica, il controllo completo si accende subito
  nuova=$vecchia; [ "$vecchia" = "$base" ] && { nuova="prova-$(/usr/bin/uuidgen)"; cambia "$vecchia" "$nuova"; sleep 3; }
elif [ "$vecchia" != "$base" ]; then      # la copia ha la sua: sbagliata per il programma; poi ci si mette quella pubblica
  provo "$vecchia" vera; provo "$base" sbagliata; [ "$(pubblica)" = 0 ] && d "ESITO password-della-copia-non-e-pubblica SI" || d "ESITO password-della-copia-non-e-pubblica NO"
  cambia "$vecchia" "$base"; vecchia=$base; sleep 3
fi
[ "$parte" = caduta ] || { provo "$base" pubblica; [ "$(pubblica)" = 1 ] && d "ESITO password-pubblica-riconosciuta SI" || d "ESITO password-pubblica-riconosciuta NO"; }

d "passo finestra"
# il codice serve esatto alla console finta: un modulo della prova, caricato dal perl della finestra, lo scrive in un file
mkdir -p /usr/local/hackmate; [ "$parte" = caduta ] || cp "/Applications/HackMate Assistenza.app/Contents/Resources/assistenza.conf" /usr/local/hackmate/
printf '%s\n' 'package HmlProva; INIT { no warnings; my $v = \&main::nuovo_codice; *main::nuovo_codice = sub { my $c = $v->(); open my $f, ">", "/private/tmp/hml-codice"; print $f $c; close $f; $c } } 1;' > $T/HmlProva.pm; chmod 644 $T/HmlProva.pm
/bin/launchctl asuser "$n" /bin/launchctl setenv PERL5OPT "-I$T -MHmlProva"
/usr/sbin/ioreg -n Root -d 1 | grep IOConsoleLocked | p schermo; /usr/sbin/ioreg -r -d 1 -w0 -c IOHIDSystem | grep -o '"HIDIdleTime" = [0-9]*' | p mouse
/bin/launchctl asuser "$n" /bin/launchctl setenv CURL_CA_BUNDLE $T/ca.pem
# nella finestra di Applicazioni i nomi non si leggono (run 52396080747): un collegamento sulla Scrivania, dove si leggono
utente /bin/sh -c 'ln -s "/Applications/HackMate Assistenza.app" "$HOME/Desktop/HackMate Assistenza"' | p scrivania; sleep 15; d FINDER
[ "$parte" != caduta ] || { utente /usr/bin/open -a "HackMate Assistenza" | p open; }
i=0; while [ "$(conta '[m]otore.pl')" = 0 ] && [ $i -lt 420 ]; do sleep 1; i=$((i + 1)); done
if [ "$(conta '[m]otore.pl')" != 0 ]; then d "ESITO doppio-clic SI, dopo $i s"
else d "ESITO doppio-clic NO"; utente /usr/bin/open -a "HackMate Assistenza" | p open; sleep 30; [ "$(conta '[m]otore.pl')" != 0 ] && d "ESITO open SI" || d "ESITO open NO"; fi
/bin/ps -axo pid,ppid,user,rss,args | grep -E '[m]otore.pl|[f]inestra.js' | p processi
# chi è davanti e dov'è il puntatore secondo macOS, a ogni cambio; anche mentre la finestra è chiusa: poi si riapre
( v=; a=; while [ ! -e $T/fine-finestra ]; do
    [ "$(conta '[m]otore.pl')" = 0 ] && b=chiusa || b=aperta; [ "$a" = $b ] || { a=$b; d "finestra $b"; }
    k=$(utente /usr/bin/osascript -l JavaScript -e 'ObjC.import("AppKit"); const p = $.NSEvent.mouseLocation, a = $.NSWorkspace.sharedWorkspace.frontmostApplication, s = $.NSScreen.mainScreen.frame.size.height; `${a.localizedName.js} ${Math.round(p.x)},${Math.round(s - p.y)}`' | tail -1)
    [ "$k" = "$v" ] || { v=$k; d "davanti $k"; }; sleep 3; done ) &
d "FINESTRA pronta"
cod=; i=0; while [ $i -lt 2400 ]; do
  # chi prova da fuori si è fermato: inutile aspettare
  [ $((i % 10)) = 9 ] && /usr/bin/curl -fs -m 5 -o /dev/null http://10.0.2.2:8080/basta && { d "da fuori hanno finito"; break; }
  c=$(cat /private/tmp/hml-codice 2>/dev/null)
  [ -n "$c" ] && [ "$c" != "$cod" ] && { cod=$c; d "CODICE-B $c"; }
  /bin/ps -axo comm= | grep -q SecurityAgent && [ -z "$sa" ] && { sa=1; d "ESITO finestra-password VISTA"; }
  # il programma ha rifiutato il controllo completo: l'utente cambia la password, come direbbe la finestra
  if [ -z "$nuova" ] && /usr/bin/grep -qE 'Full control refused|Controllo completo rifiutato' "$(eval echo "~$u")/Library/Logs/HackMate/assistenza.log" 2>/dev/null; then
    nuova="prova-$(/usr/bin/uuidgen)"; sleep 30; cambia "$vecchia" "$nuova"; sleep 3; provo "$base" dopo-il-cambio
    if [ "$(pubblica)" = 0 ]; then d "ESITO cambio-della-password-visto SI"
    else d "ESITO cambio-della-password-visto NO"; fi
    d "PASSWORD cambiata"
  fi
  [ "$(conta '[s]leep 555')" != 0 ] && { sleep 8; break; }
  sleep 1; i=$((i + 1)); done
[ "$parte" = ingresso ] || { [ "$(conta '[s]leep 555')" != 0 ] && { cade=1; d "ESITO comando-in-corso-alla-caduta SI"; } || d "ESITO comando-in-corso-alla-caduta NO"; }
/bin/ps -axo rss=,args= | grep '[f]inestra.js' | p memoria
chiuso() { while IFS= read -r l; do printf '\n%s\n' "$l"; done </var/tmp/hml-esiti; sleep 1; d CHIUSO; sync; sleep 10; /sbin/shutdown -h now; exit; }
[ "$parte" != ingresso ] || { touch $T/fine-finestra; chiuso; }
touch $T/fine-finestra; d "ora cade WindowServer, processi: motore $(conta '[m]otore.pl'), comando $(conta '[s]leep 555')"
kill -SEGV $(/usr/bin/pgrep -x WindowServer); sleep 25; exec >/dev/console 2>&1
[ -n "$cade" ] && [ "$(conta '[m]otore.pl')" = 0 ] && [ "$(conta '[s]leep 555')" = 0 ] && d "ESITO caduta-ferma-tutto SI" || { d "ESITO caduta-ferma-tutto NO"; /bin/ps -axo pid,ppid,args | grep -E '[m]otore.pl|[s]leep 555' | p rimasto; }
f=$(ls -t /Users/Shared/HackMate/rapporto-mac-*.txt | head -1); /usr/bin/grep -qE 'END OF THE REPORT|FINE DEL RAPPORTO' "$f" && d "ESITO rapporto-resta SI $f" || d "ESITO rapporto-resta NO"
H=$(eval echo "~$u"); /usr/bin/tail -25 "$H/Library/Logs/HackMate/assistenza.log" | p diario
sleep 20; /usr/bin/sudo -u "$u" -H /usr/bin/perl -e 'require shift; my @r = controllo_uscite(); print "$r[0] $r[1]\n$r[2]"' "$R/motore.pl" 2>&1 | head -60 | p uscite
# dopo la caduta c'è la schermata di accesso: si rimette la password pubblica e si entra scrivendola sulla tastiera
cambia "$nuova" "$base"; sleep 5
for t in 1 2 3 4; do
  vivo Finder && break
  d "ACCEDI $t"; i=0; while [ $i -lt 24 ] && ! vivo Finder; do sleep 5; i=$((i + 1)); done; done
exec >/dev/console 2>&1; vivo Finder && d "ESITO entrato-dalla-tastiera SI" || d "ESITO entrato-dalla-tastiera NO"; sleep 20
vivo Finder && [ "$(pubblica)" = 1 ] && d "ESITO dopo-l-accesso-ancora-pubblica SI" || d "ESITO dopo-l-accesso-ancora-pubblica NO"
chiuso
