#!/bin/sh
# HackMate: servizio di launchd messo solo nel disco delle prove con una base nuova di Anathema (prova-base-nuova.yml).
# Il file «modo» accanto dice che cosa fare: breve (scrivania, TextEdit, Safari, processori), usb (chiavette finte), metal
# (come breve, più la grafica Intel), attesa (cinque programmi, i blocchi dello schermo e otto minuti di carico), calda, accesa e dmg (dischi.sh), accesso (niente accesso
# automatico: la password la scrive l'host sulla tastiera finta), suono (F41: Impostazioni di Sistema, pannelli Monitor, Sfondo,
# Salvaschermo e Suono, e chi cade; i rapporti d'arresto riassunti in testo da arresto.js). Tutto sulla console (seriale), righe HMLBN. Niente numeri di serie, UUID o indirizzi.
riapri() { exec >/dev/console 2>&1; }
riapri
# il kernel scrive sulla stessa console e può spezzare una riga: gli esiti si ripetono tutti alla fine
echo() { command echo "$@"; case $1 in "HMLBN ESITO "*|"HMLBN IMPRONTA "*) command echo "$1" >>$Q/esiti ;; esac; }
p() { while IFS= read -r l || [ -n "$l" ]; do printf 'HMLBN %s %.230s\n' "$1" "$l"; done; }
dall() { /bin/ps -o etime= -p 1 2>/dev/null | awk -F'[-:]' '{n=NF; s=$n+60*$(n-1); if (n>=3) s+=3600*$(n-2); print s}'; }
fermo() { # fermo SECONDI COMANDO...: un comando che resta appeso non ferma la prova
  t=$1; shift; "$@" & q=$!; i=0
  while kill -0 $q 2>/dev/null; do sleep 1; i=$((i + 1)); [ $i -lt "$t" ] || { kill -9 $q; echo "FERMATO dopo $t s"; break; }; done
  wait $q 2>/dev/null; r=$?; [ $r = 0 ] || echo "uscita $r dopo $i s"; return $r; }
vivo() { /bin/ps -axo comm 2>/dev/null | grep -q "/$1\$"; }
impronta() { /usr/bin/shasum -a 256 "$1" 2>&1 | cut -c1-64; }
Q=/usr/local/hml-b85; MODO=$(cat $Q/modo); rm -f $Q/esiti
DURA=480; case $MODO in attesa-lunga) MODO=attesa DURA=3600 ;; attesa-media) MODO=attesa DURA=1500 ;; pause) MODO=attesa DURA=0 ;; esac
echo "HMLBN inizio $MODO a $(dall) s"
case $MODO in accesso*) . $Q/accesso.sh ;; esac
i=0; while [ $i -lt 180 ] && ! vivo Finder; do sleep 10; i=$((i + 1)); riapri; done
if vivo Finder; then echo "HMLBN ESITO scrivania SI a $(dall) s"; else echo "HMLBN ESITO scrivania NO dopo $(dall) s"; fi
case $MODO in calda*) ;; *) sleep 40 ;; esac      # «calda» vuole la chiavetta appena c'è la Scrivania
riapri

parte_di() { /usr/sbin/diskutil list 2>/dev/null | awk -v n="$1" '{for (i = 1; i < NF; i++) if ($i == n) {print $NF; exit}}'; }
montato() { /sbin/mount | grep -q " on /Volumes/$1 "; }
aspetta() { # aspetta SECONDI COMANDO...
  t=$1; shift; i=0; while [ $i -lt "$t" ]; do "$@" && return 0; sleep 2; i=$((i + 2)); done; return 1; }
c_e() { [ -n "$(parte_di "$1")" ]; }
smontato() { ! montato "$1"; }

chiavetta() { # chiavetta NOME: la infila l'host quando legge PRONTO
  n=$1; v=/Volumes/$n; echo "HMLBN PRONTO $n"
  aspetta 90 c_e "$n" || { echo "HMLBN ESITO $n vista NO"; /usr/sbin/diskutil list external 2>&1 | grep -v -i uuid | p "$n"; return; }
  d=$(parte_di "$n"); echo "HMLBN ESITO $n vista SI ($d)"
  if aspetta 40 montato "$n"; then echo "HMLBN ESITO $n aperta da sola SI"
  else echo "HMLBN ESITO $n aperta da sola NO"; fermo 60 /usr/sbin/diskutil mount "$d" 2>&1 | p "$n"; fi
  montato "$n" || { echo "HMLBN ESITO $n aperta NO"; return; }
  /sbin/mount | grep " on $v " | sed 's/^[^(]*//' | p "$n"
  a=$(awk -v n="$n" '$1 == n {print $2}' $Q/attese)
  if [ -n "$a" ]; then
    [ "$(impronta $v/leggi.bin)" = "$a" ] && echo "HMLBN ESITO $n lettura SI" || { echo "HMLBN ESITO $n lettura NO"; /bin/ls -l $v 2>&1 | p "$n"; }
  else echo "HMLBN ESITO $n lettura (nessun file di partenza)"; fi
  fermo 120 /bin/dd if=/dev/urandom of=$v/scritto.bin bs=1048576 count=16 2>&1 | p "$n"; /bin/sync; h=$(impronta $v/scritto.bin)
  fermo 60 /usr/sbin/diskutil unmount "$d" 2>&1 | p "$n"; aspetta 20 smontato "$n" || echo "HMLBN $n non si chiude"
  fermo 60 /usr/sbin/diskutil mount "$d" 2>&1 | p "$n"
  if [ ${#h} = 64 ] && montato "$n" && [ "$(impronta $v/scritto.bin)" = "$h" ]; then echo "HMLBN ESITO $n scrittura SI"; echo "HMLBN IMPRONTA $n $h"
  else echo "HMLBN ESITO $n scrittura NO"; fi
  fermo 60 /usr/sbin/diskutil eject "$d" 2>&1 | p "$n"; }

finestre() {
  u=$(/usr/bin/stat -f %Su /dev/console); n=$(/usr/bin/id -u "$u" 2>/dev/null)
  for x in TextEdit Safari; do
    /bin/launchctl asuser "$n" /usr/bin/sudo -u "$u" /usr/bin/open -a $x 2>&1 | p "$x"; sleep 45
    vivo $x && echo "HMLBN ESITO $x SI" || echo "HMLBN ESITO $x NO"; done; }

quanti() { /bin/ps -axo comm 2>/dev/null | grep -c "/$1\$"; }
webkit() { # una pagina di prova servita da qui: WebKit la carica e la disegna (con la 3D) nei suoi processi in sandbox?
  f=/tmp/hml-web; rm -rf $f; mkdir -p $f; : >$f/richieste
  cat >$f/pagina <<'PAGINA'
<!doctype html><meta charset=utf-8><title>prova</title><canvas id=c width=600 height=400></canvas><p id=t>prova</p><script>
var g=c.getContext('webgl'),n=0,ok='no',s='nessuna',t0=performance.now();
if(g){var e=g.getExtension('WEBGL_debug_renderer_info');s=g.getParameter(e?e.UNMASKED_RENDERER_WEBGL:g.RENDERER)}
function f(){n++;t.textContent='fotogramma '+n;if(g){g.clearColor(0,1,(n%50)/50,1);g.clear(g.COLOR_BUFFER_BIT);
if(n==2){var b=new Uint8Array(4);g.readPixels(9,9,1,1,g.RGBA,g.UNSIGNED_BYTE,b);ok=b[0]==0&&b[1]==255?'si':'sbagliata'}}
if(performance.now()-t0<150000&&n<600)requestAnimationFrame(f);else fetch('/esito?webgl='+ok+'&fotogrammi='+n+'&secondi='+Math.round((performance.now()-t0)/1000)+'&scheda='+encodeURIComponent(s))}
f()</script>
PAGINA
  # un processo per connessione: Safari ne apre anche di vuote, in anticipo, e con «nc», una alla volta, la pagina poteva perdersi
  cat >$f/server.pl <<'SERVER'
use IO::Socket::INET; $SIG{CHLD} = 'IGNORE'; my $f = shift; $| = 1;
open(P, '<', "$f/pagina"); my $p = join('', <P>); close P;
my $s = IO::Socket::INET->new(LocalAddr => '127.0.0.1', LocalPort => 8099, Listen => 20, ReuseAddr => 1) or die "porta occupata: $!";
while (1) { my $c = $s->accept or next; if (fork) { close $c; next }
  my $r = eval { local $SIG{ALRM} = sub { die }; alarm 30; my $l = <$c>; while (defined(my $x = <$c>)) { last if $x =~ /^\r?\n$/ } $l };
  $r = "connessione vuota\n" unless defined $r; open(L, '>>', "$f/richieste"); syswrite L, $r; close L;
  print $c "HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nContent-Length: " . length($p) . "\r\nConnection: close\r\n\r\n$p" if $r =~ /^GET/; close $c; exit }
SERVER
  /usr/bin/perl $f/server.pl $f 2>&1 | p server & sleep 2
  /usr/bin/curl -s -m 10 -o /dev/null http://127.0.0.1:8099/controllo && echo "HMLBN il server della pagina risponde" || echo "HMLBN il server della pagina NON risponde"
  k=0; while [ $k -lt 3 ] && ! grep -q 'GET / ' $f/richieste; do k=$((k + 1))
    /bin/launchctl asuser "$n" /usr/bin/sudo -u "$u" /usr/bin/open -a Safari http://127.0.0.1:8099/ 2>&1 | p WebKit
    i=0; while [ $i -lt 90 ] && ! grep -q 'GET / ' $f/richieste; do sleep 5; i=$((i + 5)); done; done
  i=0; while [ $i -lt 240 ] && grep -q 'GET / ' $f/richieste && ! grep -q 'GET /esito' $f/richieste; do sleep 5; i=$((i + 5)); done
  sort $f/richieste | tr -d '\r' | cut -c1-60 | uniq -c | p richieste
  grep -q 'GET / ' $f/richieste && echo "HMLBN ESITO WebKit pagina SI (apertura $k)" || { echo "HMLBN ESITO WebKit pagina NO"
    fermo 120 /usr/bin/log show --last 6m --style compact --predicate '(process == "Safari" OR process BEGINSWITH "com.apple.WebKit") AND (messageType == error OR messageType == fault)' 2>/dev/null \
      | cut -c25- | sed -E 's/0x[0-9a-f]+/N/g; s/[0-9]+/N/g' | sort | uniq -c | sort -rn | head -20 | p WebKit; }
  grep -m1 'GET /esito' $f/richieste | tr -d '\r' | p WebKit
  grep -q 'webgl=si' $f/richieste && echo "HMLBN ESITO WebKit WebGL SI" || echo "HMLBN ESITO WebKit WebGL NO"
  for x in WebContent GPU Networking; do a=$(quanti "com.apple.WebKit.$x"); [ "$a" -gt 0 ] && echo "HMLBN ESITO WebKit $x SI ($a)" || echo "HMLBN ESITO WebKit $x NO"; done
  /usr/bin/pkill -f $f/server.pl; }

quale() { /usr/sbin/ioreg -w0 -r -c IOUSBHostDevice -d 1 2>/dev/null | grep -- '+-o' | sed 's/.*+-o //; s/  <.*//'; }
blocchi() { # blocchi NOME DA_QUANDO...: le volte che WindowServer dice di essere rimasto fermo da un secondo in su
  c=$1; shift; fermo 600 /usr/bin/log show "$@" --style compact --predicate 'process == "WindowServer"' >/tmp/hml-ws 2>/dev/null; riapri
  echo "HMLBN righe di WindowServer nel registro $(wc -l </tmp/hml-ws | tr -d ' ')"
  grep -o 'callback delayed by [0-9.]*' /tmp/hml-ws | awk '$4 >= 1' >/tmp/hml-b
  echo "HMLBN ESITO $c $(wc -l </tmp/hml-b | tr -d ' ')"
  # un blocco solo lascia molte righe, una per ogni lavoro rimasto in coda, scritte insieme quando finisce: dura quanto la più lunga.
  # L'attesa di Apple è di 10 secondi (anche due o tre di fila): da 9 in su si contano a parte dagli altri ritardi
  awk '/callback delayed by [0-9]/ {split($2, o, ":"); t = o[1] * 3600 + o[2] * 60 + o[3]; d = $0; sub(/.*callback delayed by /, "", d); d += 0; if (d < 1) next
    if (!n || t - u > 1 || t < u) {if (n) print m, q, n; m = 0; n = 0; q = substr($2, 1, 8)} n++; u = t; if (d > m) m = d} END {if (n) print m, q, n}' /tmp/hml-ws >/tmp/hml-g
  sort -rn /tmp/hml-g | head -12 | awk '{print "fermo " $1 " s, finito alle " $2 ", righe " $3}' | p "$c"
  echo "HMLBN ESITO $c, attese da 10 secondi $(awk '$1 >= 9' /tmp/hml-g | wc -l | tr -d ' ')"
  echo "HMLBN ESITO $c, altri ritardi $(awk '$1 < 9' /tmp/hml-g | wc -l | tr -d ' ')"; }
memoria() { # una riga: MB del sistema, della grafica e del programma più grosso, e le immagini nuove arrivate allo schermo finto (le conta l'host)
  v=$(/usr/bin/vm_stat | awk '/page size of/ {k = $8 / 1048576} /^Pages free/ {l = $3} /^Pages speculative/ {l += $3} /^Pages wired/ {w = $4} /occupied by compressor/ {c = $5} /^Anonymous pages/ {a = $3} END {printf "libera %d fissa %d programmi %d compressa %d", l * k, w * k, a * k, c * k}')
  g=$(/usr/sbin/ioreg -w0 -r -c IOAccelerator -d 1 2>/dev/null | grep -o '"[A-Za-z ]*system memory[A-Za-z ()]*"=[0-9]*' | awk -F= '{gsub(/"/, "", $1); printf " %s %d", $1, $2 / 1048576}')
  z=$(/usr/sbin/sysctl -n vm.swapusage | awk '{print $6}'); r=$(/bin/ps -axo rss=,comm= | sort -rn | head -3 | awk '{n = split($0, x, "/"); printf " %s=%d", (n > 1 ? x[n] : $2), $1 / 1024}')
  i=$(/usr/bin/curl -s -m 5 $s/schermo); echo "HMLBN memoria $(dall) s: $v scambio $z livello $(/usr/sbin/sysctl -n kern.memorystatus_vm_pressure_level) |$g |$r | schermo ${i:-?}"; }
schermo_fermo() { # una volta sola: che cosa sta aspettando WindowServer quando allo schermo non arriva più niente
  echo "HMLBN schermo fermo da due minuti a $(dall) s"; fermo 60 /usr/bin/sample WindowServer 2 -mayDie -file /tmp/hml-s >/dev/null 2>&1
  # di ogni filo il nome e le tre chiamate più interne: dice che cosa aspetta
  sed -n '/Call graph/,/Total number/p' /tmp/hml-s | awk '/ Thread_/ {f(); print; n = 0; next} NF {r[n++ % 3] = $0} END {f()} function f(j, i) {for (j = 0; j < 3 && j < n; j++) {i = r[(n - (n < 3 ? n : 3) + j) % 3]; sub(/^[ +!:|]*/, "    ", i); print i}}' | cut -c1-150 | head -90 | p campione
  fermo 120 /usr/bin/log show --last 3m --style compact --predicate 'process == "WindowServer" AND (messageType == error OR messageType == fault)' 2>/dev/null \
    | cut -c25- | sed -E 's/0x[0-9a-f]+/N/g; s/[0-9]+/N/g' | sort | uniq -c | sort -rn | head -12 | p campione; }
carico() { # otto minuti, un'ora con attesa-lunga: video e disegno in Safari, rete senza sosta e finestre aperte e chiuse, tutto insieme
  s=http://10.0.2.2:8099; f=/tmp/hml-c; rm -rf $f; mkdir -p $f; t0=$(dall)
  fermo 60 /usr/bin/curl -sf -m 50 -o /dev/null $s/ && echo "HMLBN ESITO carico rete SI" || echo "HMLBN ESITO carico rete NO"
  ( a=$(/bin/date +%s); while [ ! -e $f/basta ]; do sleep 1; b=$(/bin/date +%s); [ $((b - a)) -lt 5 ] || echo "tutto fermo $((b - a)) s" >>$f/fermi; a=$b; done ) &
  # rete sempre alla stessa velocità, se no chi ha la macchina più svelta ha anche più carico; e una riga di memoria al minuto
  ( j=; q=0; while [ ! -e $f/basta ]; do memoria; if [ -n "$i" ] && [ "$i" = "$j" ]; then q=$((q + 1)); else q=0; fi; j=$i; [ $q != 2 ] || [ -e $f/visto ] || { touch $f/visto; schermo_fermo; }; sleep 60; done ) &
  ( while [ ! -e $f/basta ]; do /usr/bin/curl -s -m 60 --limit-rate 5M -o /dev/null -w '%{size_download}\n' $s/dati >>$f/rete || sleep 2; done ) 2>/dev/null &
  /bin/launchctl asuser "$n" /usr/bin/sudo -u "$u" /usr/bin/open -a Safari $s/ 2>&1 | p carico; g=0
  while [ $(($(dall) - t0)) -lt $DURA ]; do
    for x in TextEdit Calculator 'System Information' Terminal; do /usr/bin/pkill -x "$x"; sleep 2; fermo 60 /bin/launchctl asuser "$n" /usr/bin/sudo -u "$u" /usr/bin/open -a "$x" 2>&1 | p carico; sleep 6; done
    g=$((g + 1)); riapri; echo "HMLBN carico: giro $g a $(dall) s"; done
  touch $f/basta; sleep 3; : >>$f/fermi; p carico <$f/fermi
  echo "HMLBN ESITO carico finito SI ($g giri, $(awk '{n += $1} END {printf "%d", n / 1048576}' $f/rete) MB dalla rete, fermo $(wc -l <$f/fermi | tr -d ' ') volte)"
  vivo Safari && echo "HMLBN ESITO Safari dopo il carico SI" || echo "HMLBN ESITO Safari dopo il carico NO"; }

case $MODO in
porte)      # la presa 12: la chiavetta c'è già dall'accensione, o la infila l'host adesso
  quale | p collegati; quale | grep -qi keyboard && echo "HMLBN ESITO tastiera SI" || echo "HMLBN ESITO tastiera NO"
  quale | grep -qi mouse && echo "HMLBN ESITO mouse SI" || echo "HMLBN ESITO mouse NO"
  if [ -s $Q/attese ]; then
    n=HMLFAT; come='dal principio'; aspetta 20 c_e $n || { come='a caldo'; echo "HMLBN METTI $n 1"; aspetta 90 c_e $n; }
    if c_e $n; then
      echo "HMLBN ESITO presa vista SI ($come)"; aspetta 40 montato $n && echo "HMLBN ESITO $n aperta da sola SI" || echo "HMLBN ESITO $n aperta da sola NO"
      montato $n || fermo 60 /usr/sbin/diskutil mount "$(parte_di $n)" 2>&1 | p $n
      [ "$(impronta /Volumes/$n/leggi.bin)" = "$(awk -v n=$n '$1 == n {print $2}' $Q/attese)" ] && echo "HMLBN ESITO $n lettura SI" || echo "HMLBN ESITO $n lettura NO"
      fermo 60 /usr/sbin/diskutil eject "$(parte_di $n)" 2>&1 | p $n
    else echo "HMLBN ESITO presa vista NO ($come)"; quale | p collegati; fi
  fi ;;
calda|calda-sveglia|accesa|dmg) . $Q/dischi.sh ;;
cestino) . $Q/cestino.sh ;;
suono)
  # F41: il NUC8 BE vero perde WindowServer aprendo Impostazioni di Sistema -> Suono. Si aprono i pannelli come li apre
  # l'amico (prima Monitor, Sfondo e Salvaschermo, poi Suono) e si conta chi cade; i rapporti d'arresto in testo (arresto.js)
  u=$(/usr/bin/stat -f %Su /dev/console); n=$(/usr/bin/id -u "$u" 2>/dev/null)
  /usr/bin/sudo -u "$u" /usr/bin/defaults -currentHost write com.apple.screensaver idleTime -int 0; /usr/bin/pmset -a displaysleep 0 sleep 0 | p energia
  /usr/bin/caffeinate -dimsu -t 20000 >/dev/null 2>&1 &
  ws_rapporti() { /bin/ls /Library/Logs/DiagnosticReports 2>/dev/null | grep -c '^WindowServer.*\.ips$'; }
  /usr/sbin/system_profiler SPAudioDataType 2>/dev/null | grep -vE 'Serial|UUID' | sed 's/^ *//' | grep -v '^$' | head -40 | p audio
  for c in IOAudioHDAController IOAudioHDAHDMI IOAudioEngine AppleIntelFramebuffer IntelAccelerator HMLGraficaIntel IODisplayConnect AppleHDAController; do echo "$c: $(/usr/sbin/ioreg -w0 -r -c $c 2>/dev/null | grep -c -- '+-o')"; done | p istanze
  /usr/sbin/sysctl -n kern.bootargs 2>/dev/null | tr ' ' '\n' | grep -E '^-iahda|^cpus=|^-v$' | tr '\n' ' ' | p argomenti; echo
  [ ! -x $Q/HMLProvaTexture ] || . $Q/texture.sh      # F41d (parti -tex): le texture che il driver Metal Intel rifiuta
  # che cosa risponde il dispositivo Metal (per confrontare 3E9B e 1912), come l'utente
  fermo 120 /bin/launchctl asuser "$n" /usr/bin/sudo -u "$u" /usr/bin/osascript -l JavaScript $Q/metal-caps.js 2>&1 | p metal-caps
  /usr/sbin/system_profiler SPDisplaysDataType 2>/dev/null | grep -vE 'Serial|UUID|ID:' | sed 's/^ *//' | grep -v '^$' | head -30 | p schermi
  # il registro unificato: logd acceso? log show stampa qualcosa? (sul NUC vero con la 1.13 è vuoto)
  echo "logd: $(/usr/bin/pgrep -x logd >/dev/null && echo acceso || echo spento); diagnosticd: $(/usr/bin/pgrep -x diagnosticd >/dev/null && echo acceso || echo spento)" | p registro
  echo "righe di log show --last 5m: $(fermo 120 /usr/bin/log show --last 5m --style compact 2>&1 | wc -l | tr -d ' ')" | p registro
  /usr/bin/log show --last 5m --style compact 2>&1 | head -3 | cut -c1-160 | p registro
  /bin/ls -la /private/var/db/diagnostics 2>&1 | head -12 | p registro; /usr/bin/du -sh /private/var/db/diagnostics /private/var/db/uuidtext 2>&1 | p registro
  fermo 30 /usr/bin/log config --status 2>&1 | head -5 | p registro
  /bin/launchctl print system/com.apple.logd 2>&1 | grep -E 'state|pid|last exit' | head -5 | p registro
  # F41e: strade che ricreano il display di CA senza effetti visibili, ognuna seguita da Suono (vibrancy nella barra laterale)
  st=$(cat $Q/stress 2>/dev/null)
  # F45b: il simulatore fa perdere il segnale all'uscita per un attimo (perdita=N), a caso; qui per 35 minuti si apre e chiude
  # Suono (barra laterale con vibrancy), ogni tanto Monitor, senza fermarsi se WindowServer cade: si contano le cadute e si
  # guarda se il display di CoreGraphics e il nodo IODisplayConnect restano gli stessi o si ricreano
  if [ "$st" = perdita ] && [ -f $Q/inverti ]; then      # F45b/F45c: Accessibilità -> Inverti colori (il filtro 0x71 «display aware»)
    u=$(/usr/bin/stat -f %Su /dev/console); n=$(/usr/bin/id -u "$u" 2>/dev/null)
    /usr/bin/sudo -u "$u" /usr/bin/defaults write com.apple.universalaccess whiteOnBlack -bool true 2>&1 | p inverti
    fermo 30 /bin/launchctl asuser "$n" /usr/bin/sudo -u "$u" /usr/bin/osascript -l JavaScript -e 'ObjC.import("CoreGraphics"); var r = [];
      try { ObjC.bindFunction("CGDisplaySetInvertedPolarity", ["int", ["bool"]]); r.push("imposta " + $.CGDisplaySetInvertedPolarity(true)); } catch (e) { r.push("imposta: " + e); }
      try { ObjC.bindFunction("CGDisplayUsesInvertedPolarity", ["bool", []]); r.push("ora " + $.CGDisplayUsesInvertedPolarity()); } catch (e) { r.push("lettura: " + e); }
      r.join(", ")' 2>&1 | tail -2 | p inverti
    /usr/bin/killall -u "$u" universalaccessd 2>/dev/null; sleep 5
    echo "HMLBN ESITO inverti colori: $(/usr/bin/sudo -u "$u" /usr/bin/defaults read com.apple.universalaccess whiteOnBlack 2>&1 | head -1)"
  fi
  if [ "$st" = perdita ]; then
    schermo() { # l'ID del display principale e quelli in linea, come l'utente (una riga)
      u=$(/usr/bin/stat -f %Su /dev/console); n=$(/usr/bin/id -u "$u" 2>/dev/null); [ "$u" != root ] && [ -n "$n" ] || { command echo "nessuno"; return; }
      fermo 20 /bin/launchctl asuser "$n" /usr/bin/sudo -u "$u" /usr/bin/osascript -l JavaScript -e 'ObjC.import("CoreGraphics"); ObjC.bindFunction("CGMainDisplayID", ["unsigned int", []]); ObjC.bindFunction("CGDisplayIsOnline", ["int", ["unsigned int"]]); ObjC.bindFunction("CGDisplayPixelsWide", ["unsigned long", ["unsigned int"]]); var d = $.CGMainDisplayID(); "cg " + d + " online " + $.CGDisplayIsOnline(d) + " largo " + $.CGDisplayPixelsWide(d)' 2>&1 | tail -1; }
    nodi() { /usr/sbin/ioreg -w0 -r -c IODisplayConnect -d 1 2>/dev/null | grep -o 'id 0x[0-9a-f]*' | tr '\n' ' '; }
    t0=$(dall); fine=$((t0 + 2100)); i=0; cadute=0; w=$(/usr/bin/pgrep -x WindowServer); c0=$(ws_rapporti)
    s0=$(schermo); n0=$(nodi); cambi_s=0; cambi_n=0; echo "HMLBN perdita inizio a $t0 s: $s0; IODisplayConnect $n0"
    while [ "$(dall)" -lt $fine ]; do riapri; i=$((i + 1))
      u=$(/usr/bin/stat -f %Su /dev/console); n=$(/usr/bin/id -u "$u" 2>/dev/null)
      if [ "$u" != root ] && [ -n "$n" ]; then
        case $((i % 4)) in 0) x=Displays ;; *) x=Sound ;; esac
        fermo 60 /bin/launchctl asuser "$n" /usr/bin/sudo -u "$u" /usr/bin/open "x-apple.systempreferences:com.apple.$x-Settings.extension" 2>&1 | p perdita
        sleep $((8 + $(od -An -N1 -tu1 /dev/urandom | tr -d ' ') % 25)); /usr/bin/pkill -x 'System Settings'; sleep $((2 + i % 5))
      else sleep 20; fi
      w1=$(/usr/bin/pgrep -x WindowServer); c1=$(ws_rapporti)
      if [ "$w1" != "$w" ] || [ "$c1" -gt "$c0" ]; then cadute=$((cadute + 1)); echo "HMLBN perdita giro $i a $(dall) s: WindowServer CADUTO (rapporti $c1)"; w=$w1; c0=$c1; sleep 30; fi
      s1=$(schermo); n1=$(nodi)
      [ "$s1" = "$s0" ] || { cambi_s=$((cambi_s + 1)); echo "HMLBN perdita giro $i a $(dall) s: display da «$s0» a «$s1»"; s0=$s1; }
      [ "$n1" = "$n0" ] || { cambi_n=$((cambi_n + 1)); echo "HMLBN perdita giro $i a $(dall) s: IODisplayConnect da «$n0» a «$n1»"; n0=$n1; }
    done
    echo "HMLBN ESITO perdita: $i giri in $(($(dall) - t0)) s, WindowServer caduto $cadute volte, rapporti di WindowServer $(ws_rapporti), display di CG cambiato $cambi_s volte, IODisplayConnect cambiato $cambi_n volte"
    fermo 120 /usr/bin/log show --last 40m --style compact --predicate '(process == "WindowServer" OR sender == "CoreDisplay" OR sender == "SkyLight") AND (eventMessage CONTAINS[c] "display" OR eventMessage CONTAINS[c] "hotplug" OR eventMessage CONTAINS[c] "reconfig")' 2>/dev/null \
      | cut -c25- | sed -E 's/0x[0-9a-f]+/N/g; s/[0-9]+/N/g' | sort | uniq -c | sort -rn | head -40 | p perdita-registro
    fermo 120 /usr/bin/log show --last 40m --style compact --predicate 'sender == "AppleIntelCFLGraphicsFramebuffer" OR sender == "AppleIntelSKLGraphicsFramebuffer" OR sender == "IOGraphicsFamily"' 2>/dev/null \
      | cut -c25- | sed -E 's/0x[0-9a-f]+/N/g; s/[0-9]+/N/g' | sort | uniq -c | sort -rn | head -40 | p perdita-kernel
    st=
  fi
  if [ -n "$st" ]; then
    for i in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20; do riapri
      u=$(/usr/bin/stat -f %Su /dev/console); n=$(/usr/bin/id -u "$u" 2>/dev/null)
      [ "$u" != root ] && [ -n "$n" ] || { echo "HMLBN ESITO stress $st giro $i: nessuno alla scrivania"; break; }
      c0=$(ws_rapporti); w=$(/usr/bin/pgrep -x WindowServer)
      case $st in
      dormi) /usr/bin/pmset displaysleepnow 2>&1 | p dormi; sleep 10; /usr/bin/caffeinate -u -t 3 >/dev/null 2>&1; sleep 6 ;;
      modo) fermo 60 /bin/launchctl asuser "$n" /usr/bin/sudo -u "$u" /usr/bin/osascript -l JavaScript $Q/modo-schermo.js 1 2>&1 | p modo ;;
      esac
      fermo 60 /bin/launchctl asuser "$n" /usr/bin/sudo -u "$u" /usr/bin/open "x-apple.systempreferences:com.apple.Sound-Settings.extension" 2>&1 | p stress
      sleep 25; /usr/bin/pkill -x 'System Settings'; sleep 5
      if [ "$(ws_rapporti)" -gt "$c0" ] || [ "$(/usr/bin/pgrep -x WindowServer)" != "$w" ]; then echo "HMLBN ESITO stress $st giro $i: WindowServer caduto SI"; break; fi
      echo "HMLBN stress $st giro $i: WindowServer acceso"
    done
    echo "HMLBN ESITO stress $st: rapporti di WindowServer $(ws_rapporti)"
  fi
  # basta aprire un'uscita Core Audio? afplay e say come l'utente, prima dei pannelli (anche Telegram è caduto sul NUC vero)
  for x in "afplay /System/Library/Sounds/Ping.aiff" "say prova" "afplay /System/Library/Sounds/Glass.aiff"; do riapri
    c0=$(ws_rapporti); w=$(/usr/bin/pgrep -x WindowServer); k=$(/bin/ls /Library/Logs/DiagnosticReports /Users/*/Library/Logs/DiagnosticReports 2>/dev/null | grep -c '\.ips$')
    fermo 60 /bin/launchctl asuser "$n" /usr/bin/sudo -u "$u" /usr/bin/$x 2>&1 | p "${x%% *}"; sleep 8
    k1=$(/bin/ls /Library/Logs/DiagnosticReports /Users/*/Library/Logs/DiagnosticReports 2>/dev/null | grep -c '\.ips$')
    echo "HMLBN ESITO audio ${x%% *} ${x##*/}: WindowServer caduto $([ "$(ws_rapporti)" -gt "$c0" ] || [ "$(/usr/bin/pgrep -x WindowServer)" != "$w" ] && echo SI || echo NO), rapporti nuovi $((k1 - k))"; done
  w0=$(/usr/bin/pgrep -x WindowServer); echo "HMLBN WindowServer prima dei pannelli: $([ -n "$w0" ] && echo acceso || echo spento), rapporti $(ws_rapporti)"
  for x in $(cat $Q/pannelli 2>/dev/null || echo "Displays Wallpaper ScreenSaver Sound"); do riapri
    u=$(/usr/bin/stat -f %Su /dev/console); n=$(/usr/bin/id -u "$u" 2>/dev/null)
    if [ "$u" = root ] || [ -z "$n" ]; then echo "HMLBN ESITO pannello $x non provato: nessuno alla scrivania"; continue; fi
    c0=$(ws_rapporti); w=$(/usr/bin/pgrep -x WindowServer); t=$(dall)
    fermo 90 /bin/launchctl asuser "$n" /usr/bin/sudo -u "$u" /usr/bin/open "x-apple.systempreferences:com.apple.$x-Settings.extension" 2>&1 | p "$x"
    i=0; while [ $i -lt 120 ]; do sleep 5; i=$((i + 5)); [ "$(ws_rapporti)" -gt "$c0" ] && break; [ "$(/usr/bin/pgrep -x WindowServer)" = "$w" ] || break; done
    sleep 10; c1=$(ws_rapporti); w1=$(/usr/bin/pgrep -x WindowServer)
    /bin/ps -axo comm 2>/dev/null | grep -iE 'Settings|Sound|Audio|coreaudiod' | sed 's|.*/||' | sort | uniq -c | tr '\n' ';' | p "$x"; echo
    if [ "$c1" -gt "$c0" ] || [ "$w1" != "$w" ]; then echo "HMLBN ESITO pannello $x: WindowServer caduto SI (rapporti nuovi $((c1 - c0)), dopo $(($(dall) - t)) s)"
    else echo "HMLBN ESITO pannello $x: WindowServer caduto NO ($(vivo 'System Settings' && echo 'Impostazioni aperte' || echo 'Impostazioni non aperte'))"; fi
    /usr/bin/pkill -x 'System Settings'; sleep 15
  done
  # Meteo (sul NUC vero cade con MTLReportFailure nel driver KBL): anche lui come l'utente
  riapri; u=$(/usr/bin/stat -f %Su /dev/console); n=$(/usr/bin/id -u "$u" 2>/dev/null)
  if [ "$u" != root ] && [ -n "$n" ]; then c0=$(ws_rapporti); w=$(/usr/bin/pgrep -x WindowServer)
    fermo 90 /bin/launchctl asuser "$n" /usr/bin/sudo -u "$u" /usr/bin/open -a Weather 2>&1 | p Meteo; sleep $([ -x $Q/HMLProvaTexture ] && echo 300 || echo 90)      # F41d: 5 minuti
    echo "HMLBN ESITO Meteo: WindowServer caduto $([ "$(ws_rapporti)" -gt "$c0" ] || [ "$(/usr/bin/pgrep -x WindowServer)" != "$w" ] && echo SI || echo NO), Meteo $(vivo Weather && echo acceso || echo spento)"
    /usr/bin/pkill -x Weather
    # F41d: le righe dell'adattatore di Meteo (registro nella sua cartella temporanea) e i messaggi di Metal nel registro
    for f in /Users/*/Library/Containers/*/Data/tmp/HMLMetal.log /Users/*/Library/Containers/*/Data/HMLMetal.log; do [ -f "$f" ] || continue; echo "HMLBN registro dell'adattatore in ${f#/Users/*/Library/Containers/}"; tail -60 "$f" | p meteo-adattatore; done
    fermo 120 /usr/bin/log show --last 15m --style compact --predicate 'process BEGINSWITH "Weather" AND (eventMessage CONTAINS[c] "assert" OR eventMessage CONTAINS "Validation" OR eventMessage CONTAINS "MTL" OR eventMessage CONTAINS "HMLMetal")' 2>/dev/null | cut -c25- | grep -av 'BackgroundTask\|RBAssertion\|runningboard\|xpc:connection\|Geocode' | tail -60 | p meteo-registro; fi
  riapri; sleep 20
  for f in /Library/Logs/DiagnosticReports/WindowServer*.ips; do [ -f "$f" ] || continue
    echo "HMLBN rapporto ${f##*/}" | sed -E 's/-[0-9]{4}-[0-9-]{11,}/-DATA/'
    fermo 60 /usr/bin/osascript -l JavaScript $Q/arresto.js "$f" 2>&1 | p ws-arresto; done
  for f in /Library/Logs/DiagnosticReports/*.ips /Users/*/Library/Logs/DiagnosticReports/*.ips; do [ -f "$f" ] || continue; case ${f##*/} in WindowServer*|JetsamEvent*) continue ;; esac
    echo "HMLBN altro rapporto ${f##*/}" | sed -E 's/-[0-9]{4}-[0-9-]{11,}/-DATA/'; r=30; case ${f##*/} in Weather-*|Finder*|*QuickLook*|*uicklook*|*humbnail*|qlmanage*) r=160 ;; esac      # di Meteo anche il filo caduto (dentro $() il case non va con il bash di macOS)
    fermo 60 /usr/bin/osascript -l JavaScript $Q/arresto.js "$f" 2>&1 | head -$r | p altro-arresto; done
  fermo 120 /usr/bin/log show --last 30m --style compact --predicate '(process == "WindowServer" AND (messageType == error OR messageType == fault)) OR (process == "coreaudiod" AND messageType == fault) OR (sender == "IOAudioHDA")' 2>/dev/null \
    | cut -c25- | sed -E 's/0x[0-9a-f]+/N/g; s/[0-9]+/N/g' | sort | uniq -c | sort -rn | head -40 | p ws-registro
  /usr/bin/log show --last boot --style compact --predicate 'senderImagePath CONTAINS "IOAudioHDA"' 2>/dev/null | cut -c25- | head -60 | p ioaudiohda ;;
accesso) dopo_accesso ;;
accesso-italiano|accesso-inglese) dopo_accesso; lingua ;;
breve) finestre; webkit ;;
attesa)
  # quanto resta fermo lo schermo aprendo i programmi: lo scrive WindowServer nel registro di sistema
  u=$(/usr/bin/stat -f %Su /dev/console); n=$(/usr/bin/id -u "$u" 2>/dev/null); w=$(/usr/bin/pgrep -x WindowServer)
  # nessuno tocca il mouse: senza questo dopo 20 minuti parte il salvaschermo, la sessione si blocca e il carico non si disegna più
  /usr/bin/sudo -u "$u" /usr/bin/defaults -currentHost write com.apple.screensaver idleTime -int 0; /usr/bin/pmset -a displaysleep 0 sleep 0 | p energia
  /usr/bin/caffeinate -dimsu -t 20000 >/dev/null 2>&1 &
  for x in TextEdit Calculator Safari 'System Information' Terminal; do riapri; t=$(dall)
    fermo 90 /bin/launchctl asuser "$n" /usr/bin/sudo -u "$u" /usr/bin/open -a "$x" 2>&1 | p "$x"; echo "HMLBN $x: open torna dopo $(($(dall) - t)) s"; sleep 40
    vivo "$x" && echo "HMLBN ESITO $x SI" || echo "HMLBN ESITO $x NO"; done
  [ -n "$w" ] && [ "$w" = "$(/usr/bin/pgrep -x WindowServer)" ] && echo "HMLBN ESITO WindowServer sempre lo stesso SI" || echo "HMLBN ESITO WindowServer sempre lo stesso NO"
  blocchi 'blocchi dello schermo' --last boot
  da=$(/bin/date '+%Y-%m-%d %H:%M:%S'); carico
  [ -n "$w" ] && [ "$w" = "$(/usr/bin/pgrep -x WindowServer)" ] && echo "HMLBN ESITO WindowServer dopo il carico SI" || echo "HMLBN ESITO WindowServer dopo il carico NO"
  blocchi 'blocchi sotto carico' --start "$da"
  for c in AppleIntelFramebuffer IntelAccelerator IOAccelerator; do echo "$c: $(/usr/sbin/ioreg -w0 -r -c $c 2>/dev/null | grep -c -- '+-o')"; done | p istanze ;;
usb)
  for n in HMLFAT HMLEXFAT HMLHFS; do riapri; chiavetta $n; done
  # NTFS: macOS può non aprirla o aprirla in sola lettura; conta che il resto continui a rispondere
  riapri; n=HMLNTFS; echo "HMLBN PRONTO $n"; aspetta 90 c_e $n && echo "HMLBN $n vista" || echo "HMLBN $n non vista per nome"
  sleep 40; /sbin/mount | grep " on /Volumes/$n " | sed 's/^[^(]*//' | p $n
  fermo 60 /usr/sbin/diskutil list >/tmp/hml-l 2>&1 && fermo 30 /bin/ls /Volumes >/dev/null 2>&1 && vivo Finder && vivo WindowServer \
    && echo "HMLBN ESITO $n non blocca niente SI" || echo "HMLBN ESITO $n non blocca niente NO"
  grep -v -i uuid /tmp/hml-l | p dischi ;;
metal)
  finestre; webkit
  for c in AppleIntelFramebuffer IntelAccelerator HMLGraficaIntel IOAccelerator; do echo "$c: $(/usr/sbin/ioreg -w0 -r -c $c 2>/dev/null | grep -c -- '+-o')"; done | p istanze
  sleep 60; /bin/sync ;;
esac
riapri
/bin/ls /Library/Logs/DiagnosticReports /Users/*/Library/Logs/DiagnosticReports 2>/dev/null | grep -E '\.(ips|panic)$' | sed -E 's/-[0-9]{4}.*//' | sort | uniq -c | p arresti
# chi è stato chiuso per la memoria, e perché
for x in /Library/Logs/DiagnosticReports/JetsamEvent*.ips; do [ -f "$x" ] || continue
  { grep -oE -m1 '"timestamp" ?: ?"[0-9: .-]*' "$x"; grep -m1 -o '"largestProcess" *: *"[^"]*"' "$x"; tr -d '\n' <"$x" | awk 'BEGIN {RS = "}"} /"reason"/ {print}' | grep -oE '"(name|reason|rpages|lifetimeMax)" *: *("[^"]*"|[0-9]+)' | head -40; } | tr '\n' ' ' | cut -c1-1500 | fold -w 210 | p memoria-finita; done
# il servizio che allarga macOS a tutto il disco: finché non dice com'è finita non si spegne
D=/Library/Logs/HackMate/allarga-disco.log; i=0
while ! grep -qE 'Il servizio si toglie|riprovo al prossimo avvio' $D 2>/dev/null && [ $i -lt 60 ]; do sleep 10; i=$((i + 1)); done
grep -q 'Fatto: macOS ora usa tutto il disco' $D 2>/dev/null && echo "HMLBN ESITO disco allargato SI" || echo "HMLBN ESITO disco allargato NO"
echo "HMLBN ESITO processori $(/usr/sbin/sysctl -n hw.activecpu)"
sleep 2; while IFS= read -r l; do printf '\n%s\n' "$l"; done <$Q/esiti; rm -f $Q/esiti
echo "HMLBN CHIUSO a $(dall) s"
sleep 15; /sbin/shutdown -h now
