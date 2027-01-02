# HackMate (F45h): Google Chrome nel simulatore, letto da prova.sh (modo suono, parti -chrome). Sul PC con HD 530 (1.12)
# Chrome appena installato mostra l'icona nel Dock ma nessuna finestra. Anathema dice che con fix273m (d7a1104) i processi
# aiutanti della GPU e della rete cadono (SIGTRAP, codice 5) quando sandbox_check dice «senza sandbox» dopo che
# sandbox_init ha risposto 0; dalla 0.1.5 (070cf06) fix273m non c'è più e risponde AnathemaSandbox.
# Qui: Chrome (scaricato dall'host, nel disco a pezzi) in /Applications, poi aperto come lo apre la persona (open -a),
# poi dal Terminale con i suoi messaggi (stderr), poi con --disable-gpu-sandbox e con --no-sandbox, solo per confronto.
# Ogni volta: finestre di Chrome (CGWindowList, senza titoli), processi aiutanti (GPU, rete, pagina), la pagina di prova
# servita da qui, rapporti d'arresto nuovi in testo, righe del registro con sandbox. Solo testo: niente immagini, niente
# file di Apple o di Google nei registri.
C="/Applications/Google Chrome.app"; CB="$C/Contents/MacOS/Google Chrome"
cr_conta() { /bin/ls /Library/Logs/DiagnosticReports /Users/*/Library/Logs/DiagnosticReports 2>/dev/null | grep -c -E '^(Google Chrome|chrome_crashpad)'; }
cr_nomi() { /bin/ls /Library/Logs/DiagnosticReports /Users/*/Library/Logs/DiagnosticReports 2>/dev/null | grep -E '^(Google Chrome|chrome_crashpad)' | sed -E 's/-[0-9]{4}-[0-9-]{11,}.*//' | sort | uniq -c | tr '\n' ';'; }
cr_finestre() { fermo 60 /bin/launchctl asuser "$n" /usr/bin/sudo -u "$u" /usr/bin/osascript -l JavaScript $Q/chrome-finestre.js 2>&1 | tail -1; }
# pid, padre, tempo, stato, nome e tipo di ogni processo di Chrome (niente percorsi lunghi, niente argomenti personali)
cr_processi() { /bin/ps -axww -o pid=,ppid=,etime=,stat=,args= 2>/dev/null | /usr/bin/perl -ne 'next unless m{Google Chrome|chrome_crashpad}; next if m{perl|grep|osascript}; my ($p,$pp,$e,$s,$a) = /^\s*(\d+)\s+(\d+)\s+(\S+)\s+(\S+)\s+(.*)$/ or next; my ($nome) = $a =~ m{/([^/]+?)(?= --|$)}; my ($t) = $a =~ /--type=(\S+)/; $t = "crashpad" if ($nome // "") =~ /crashpad/; my ($u) = $a =~ /--utility-sub-type=(\S+)/; print "$p $pp $e $s ", ($nome // "?"), " ", ($t // "browser"), ($u ? " $u" : ""), ($a =~ /--no-sandbox/ ? " no-sandbox" : ""), "\n"'; }
cr_tipo() { cr_processi | grep -c -- " $1"; }
cr_via() { /usr/bin/pkill -x "Google Chrome" 2>/dev/null; sleep 12; /usr/bin/pkill -9 -f "Google Chrome.app" 2>/dev/null; /usr/bin/pkill -9 -f chrome_crashpad 2>/dev/null; sleep 4; }
# i nuovi rapporti di Chrome, il primo di ogni processo in testo (eccezione, filo caduto, cornici)
cr_rapporti() { /bin/ls -t /Library/Logs/DiagnosticReports/*.ips /Users/*/Library/Logs/DiagnosticReports/*.ips 2>/dev/null | while IFS= read -r f; do
    b=${f##*/}; case $b in "Google Chrome"*|chrome_crashpad*) ;; *) continue ;; esac
    k=$(echo "$b" | sed -E 's/-[0-9]{4}-[0-9-]{11,}.*//'); grep -qxF "$k" /tmp/hml-cr-visti 2>/dev/null && continue; echo "$k" >> /tmp/hml-cr-visti
    echo "HMLBN chrome-rapporto $1: $b" | sed -E 's/-[0-9]{4}-[0-9-]{11,}/-DATA/'
    fermo 60 /usr/bin/osascript -l JavaScript $Q/arresto.js "$f" 2>&1 | head -28 | p "chrome-arresto $1"; done; }
cr_registro() { # cr_registro PROVA MINUTI: le righe del registro di Chrome con sandbox, errori e guasti, e del kernel sulla sandbox
  fermo 150 /usr/bin/log show --last "${2}m" --style compact --predicate '((process BEGINSWITH "Google Chrome" OR process == "chrome_crashpad_handler") AND (eventMessage CONTAINS[c] "sandbox" OR eventMessage CONTAINS[c] "seatbelt" OR messageType == fault OR messageType == error)) OR (process == "kernel" AND (eventMessage CONTAINS[c] "sandbox" OR eventMessage CONTAINS "AMFI") AND eventMessage CONTAINS "Chrome")' 2>/dev/null \
    | cut -c25- | sed -E 's/\[[0-9]+\]/[N]/g; s/\([0-9]+\)/(N)/g; s/0x[0-9a-f]+/N/g' | sort | uniq -c | sort -rn | head -30 | p "chrome-registro $1"; }
cr_pagina() { grep -q "GET /$1 " $W/richieste && echo SI || echo NO; }
cr_esito() { grep -m1 "GET /esito-$1" $W/richieste | tr -d '\r' | sed 's/^GET //; s/ HTTP.*//' | cut -c1-200; }
# cr_guarda PROVA SECONDI: aspetta, poi finestre, processi, pagina, rapporti; una riga ESITO
cr_guarda() {
  i=0; v=
  while [ $i -lt "$2" ]; do sleep 15; i=$((i + 15)); riapri; f=$(cr_finestre); v="$v ${i}s:$(echo "$f" | sed 's/^visibili \([0-9]*\).*/\1/')"
    echo "HMLBN chrome $1 a $i s: $f; browser $(cr_tipo browser), GPU $(cr_tipo gpu-process), rete $(cr_tipo network.mojom.NetworkService), pagine $(cr_tipo renderer)"; done
  cr_processi | p "chrome-processi $1"
  f=$(cr_finestre); w=$(echo "$f" | sed 's/^visibili \([0-9]*\).*/\1/')
  echo "HMLBN ESITO chrome $1: finestre $([ "${w:-0}" -gt 0 ] 2>/dev/null && echo SI || echo NO) ($w; nel tempo$v), browser $(cr_tipo browser), GPU $(cr_tipo gpu-process), rete $(cr_tipo network.mojom.NetworkService), pagine $(cr_tipo renderer), pagina $(cr_pagina "$1"), rapporti nuovi $(($(cr_conta) - r0))"
  e=$(cr_esito "$1"); [ -z "$e" ] || echo "HMLBN ESITO chrome $1 pagina: $e"
  echo "HMLBN chrome $1 rapporti: $(cr_nomi)"; cr_rapporti "$1"; }
# cr_terminale PROVA ARGOMENTI...: Chrome lanciato dal Terminale come l'utente, con i suoi messaggi in un file
cr_terminale() { k=$1; shift; r0=$(cr_conta); L=/tmp/hml-cr-$k.log; : > $L; chmod 666 $L; rm -rf /tmp/hml-cr-prof-$k
  echo "HMLBN chrome $k: Google Chrome $* (dal Terminale, profilo nuovo)"
  /bin/launchctl asuser "$n" /usr/bin/sudo -u "$u" /bin/sh -c 'exec "$0" --user-data-dir=/tmp/hml-cr-prof-'"$k"' --enable-logging=stderr --no-first-run --no-default-browser-check --use-mock-keychain "$@" >>'"$L"' 2>&1' "$CB" "$@" "http://127.0.0.1:8099/$k" &
  cr_guarda "$k" 120
  echo "HMLBN chrome $k messaggi: $(wc -l < $L | tr -d ' ') righe"
  grep -aE 'exit_code|exited|crash|Crash|sandbox|Sandbox|seatbelt|FATAL|Check failed|GPU process|Network service|gpu_process_host|SwiftShader|ANGLE|Metal|GL_' $L | sed -E 's/^\[[0-9:\/.]+:/[/; s/[0-9]{3,}/N/g' | sort | uniq -c | sort -rn | head -40 | p "chrome-stderr $k"
  head -12 $L | sed -E 's/^\[[0-9:\/.]+:/[/' | p "chrome-stderr-inizio $k"
  cr_registro "$k" 4; cr_via; }

riapri; u=$(/usr/bin/stat -f %Su /dev/console); n=$(/usr/bin/id -u "$u" 2>/dev/null)
if [ "$u" = root ] || [ -z "$n" ]; then echo "HMLBN ESITO chrome: nessuno alla scrivania"
else
  # 1) Chrome nel disco: i pezzi messi dall'host, aperti in /Applications come dopo averlo trascinato dal .dmg
  t=$(dall); mkdir -p /Applications; rm -rf "$C"
  if cat $Q/chrome.tgz.* | /usr/bin/tar -xzf - -C /Applications 2>&1 | head -5 | p chrome-installa && [ -x "$CB" ]; then
    /usr/sbin/chown -R "$u":admin "$C"; rm -f $Q/chrome.tgz.*
    echo "HMLBN ESITO chrome installato SI (in $(($(dall) - t)) s, $(/usr/bin/du -sm "$C" | cut -f1) MB, versione $(/usr/bin/defaults read "$C/Contents/Info" CFBundleShortVersionString 2>&1))"
  else echo "HMLBN ESITO chrome installato NO"; fi
fi
if [ -x "$CB" ] && [ "$u" != root ] && [ -n "$n" ]; then
  /usr/bin/lipo -archs "$CB" 2>&1 | p chrome-firma
  fermo 60 /usr/bin/codesign -dv "$C" 2>&1 | grep -E '^(Identifier|Format|TeamIdentifier|Authority|Runtime Version|Signature size)' | p chrome-firma
  r=$(fermo 600 /usr/bin/codesign --verify --deep --strict "$C" 2>&1 | tail -3 | tr '\n' ' '); echo "HMLBN ESITO chrome firma intera: $([ -z "$r" ] && echo SI || echo "NO ($r)")"
  fermo 120 /usr/sbin/spctl --assess -vv "$C" 2>&1 | head -4 | p chrome-firma
  # la sandbox di questo sistema: i kext che rispondono, gli argomenti di avvio, che cosa dice AnathemaSandbox
  { /usr/bin/kmutil showloaded 2>/dev/null || /usr/sbin/kextstat 2>/dev/null; } | grep -iE 'sandbox|quarantine|AMFI|anathema' | awk '{print $6, $7}' | p chrome-sistema
  /usr/sbin/sysctl -n kern.bootargs 2>/dev/null | tr ' ' '\n' | grep -E '^(ansb_|anx_|amfi|-v$|cpus=)' | tr '\n' ' ' | p chrome-sistema; echo
  /usr/sbin/sysctl security.mac.sandbox.eval 2>&1 | cut -c1-400 | p chrome-sistema
  /usr/sbin/sysctl -a 2>/dev/null | grep -E '^security\.mac\.' | cut -d: -f1 | tr '\n' ' ' | cut -c1-600 | p chrome-sistema; echo
  fermo 120 /usr/bin/log show --last boot --style compact --predicate 'process == "kernel" AND (eventMessage CONTAINS "AnathemaSandbox" OR eventMessage CONTAINS "policy \"Sandbox\"")' 2>/dev/null | cut -c25- | awk '!v[$0]++' | head -8 | p chrome-sistema
  # la pagina di prova: la carica? la rete della pagina arriva fuori (example.com)? WebGL e con che cosa disegna?
  W=/tmp/hml-cr-web; rm -rf $W /tmp/hml-cr-visti; mkdir -p $W; : > $W/richieste
  cat >$W/pagina <<'PAGINA'
<!doctype html><meta charset=utf-8><title>HML prova</title><p id=t>prova</p><script>
var k=location.pathname.slice(1),g=document.createElement('canvas').getContext('webgl'),s='nessuna';
if(g){var e=g.getExtension('WEBGL_debug_renderer_info');s=g.getParameter(e?e.UNMASKED_RENDERER_WEBGL:g.RENDERER)}
function fine(r){fetch('/esito-'+k+'?webgl='+(g?'si':'no')+'&rete='+r+'&titolo='+encodeURIComponent(document.title)+'&scheda='+encodeURIComponent(s))}
var c=new AbortController();setTimeout(function(){c.abort()},20000);
fetch('https://example.com/',{mode:'no-cors',signal:c.signal}).then(function(){fine('si')},function(){fine('no')});
</script>
PAGINA
  cat >$W/server.pl <<'SERVER'
use IO::Socket::INET; $SIG{CHLD} = 'IGNORE'; my $f = shift; $| = 1;
open(P, '<', "$f/pagina"); my $p = join('', <P>); close P;
my $s = IO::Socket::INET->new(LocalAddr => '127.0.0.1', LocalPort => 8099, Listen => 20, ReuseAddr => 1) or die "porta occupata: $!";
while (1) { my $c = $s->accept or next; if (fork) { close $c; next }
  my $r = eval { local $SIG{ALRM} = sub { die }; alarm 30; my $l = <$c>; while (defined(my $x = <$c>)) { last if $x =~ /^\r?\n$/ } $l };
  $r = "connessione vuota\n" unless defined $r; open(L, '>>', "$f/richieste"); syswrite L, $r; close L;
  print $c "HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nContent-Length: " . length($p) . "\r\nConnection: close\r\n\r\n$p" if $r =~ /^GET/; close $c; exit }
SERVER
  /usr/bin/perl $W/server.pl $W 2>&1 | p chrome-server & sleep 2
  /usr/bin/curl -s -m 10 -o /dev/null http://127.0.0.1:8099/controllo && echo "HMLBN chrome: il server della pagina risponde" || echo "HMLBN chrome: il server della pagina NON risponde"
  r=$(fermo 40 /usr/bin/curl -s -o /dev/null -m 25 -w '%{http_code}' https://example.com/ 2>/dev/null | tail -1); echo "HMLBN chrome: example.com da curl ${r:-nessuna risposta}"
  # 2) come la persona: doppio clic (open), primo avvio, nessun argomento; poi una pagina nello stesso Chrome
  r0=$(cr_conta); t=$(dall)
  # subito dopo la copia LaunchServices può non conoscerlo ancora («Unable to find application»): si registra e si apre per percorso, come il doppio clic
  fermo 60 /bin/launchctl asuser "$n" /usr/bin/sudo -u "$u" /System/Library/Frameworks/CoreServices.framework/Versions/A/Frameworks/LaunchServices.framework/Versions/A/Support/lsregister -f "$C" 2>&1 | p chrome-open
  fermo 90 /bin/launchctl asuser "$n" /usr/bin/sudo -u "$u" /usr/bin/open "$C" 2>&1 | p chrome-open
  cr_guarda open 90
  fermo 90 /bin/launchctl asuser "$n" /usr/bin/sudo -u "$u" /usr/bin/open -a "$C" http://127.0.0.1:8099/open2 2>&1 | p chrome-open
  cr_guarda open2 60
  cr_registro open 5; cr_via
  # 3) dal Terminale, con i messaggi; 4) la sola GPU senza sandbox; 5) tutto senza sandbox (solo per confronto)
  cr_terminale terminale
  cr_terminale senzagpusandbox --disable-gpu-sandbox
  cr_terminale nosandbox --no-sandbox
  # AnathemaSandbox (0.1.5): che cosa avrebbe negato o ha negato ai processi di Chrome (solo root, righe con i conti)
  /usr/sbin/sysctl security.mac.sandbox.denies 2>/dev/null | tr ';' '\n' | grep -i 'chrome' | sed -E 's/[0-9]{3,}/N/g' | awk '!v[$0]++' | head -40 | p chrome-negato
  /usr/sbin/sysctl security.mac.sandbox.eval 2>&1 | cut -c1-400 | p chrome-sistema
  /usr/bin/pkill -f $W/server.pl
  echo "HMLBN ESITO chrome rapporti alla fine: $(cr_nomi)"
fi
