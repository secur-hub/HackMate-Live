# HackMate (F41d): letto da prova.sh nella parte suono quando nel disco c'è HMLProvaTexture (parti suono-...-tex).
# Lancia il programma di prova delle texture come l'utente, una volta con l'adattatore in «registro» e una con
# «registro,ripiego», e scrive su quale texture il driver Metal Intel dice nil o fa cadere il processo. Le righe
# dell'adattatore che non hanno la console (processo dell'utente) finiscono sullo stderr, che qui si legge.
# Prima delle prove: che cosa dice il file che accende l'adattatore in WindowServer (/usr/local/hackmate/metal-texture).
echo "HMLBN texture: in WindowServer «$(cat /usr/local/hackmate/metal-texture 2>/dev/null || echo spento)»"

# parti -mac: ripara-meteo-mac.sh dentro macOS come lo lancia la persona (root, come con sudo), con i riavvii:
# fase 1 applica e si spegne (la prova riaccende); 2 controlla che WindowServer usi l'adattatore nuovo, ripristina e riavvia; 3 controlla che sia
# tornato l'originale, applica e riavvia; 4 controlla di nuovo e va avanti con pannelli e Meteo (con la correzione).
# L'adattatore nuovo in WindowServer si riconosce dalle righe «texture:» nel suo registro (quello di prima non le scrive).
if [ -f $Q/ripara-meteo-mac.sh ]; then
  L=/private/var/tmp/HMLMetal.log; f=$(cat $Q/fase-mac 2>/dev/null || echo 1)
  nuovo_in_ws() { tail -c +$(($(cat $Q/segno-mac 2>/dev/null || echo 0) + 1)) $L 2>/dev/null | grep -aq 'HMLMetal\[WindowServer\]: texture:'; }
  prog() { fermo 600 /bin/launchctl asuser "$n" /usr/bin/sudo -u "$u" /usr/bin/env HML_METAL_REGISTRO=/dev/stderr $Q/HMLProvaTexture 2>&1 | grep -aE 'riassunto|texture: (ripiego acceso|validateWith)' | awk '!v[$0]++' | p "mac-$1"; }
  # dopo ogni fase macOS si spegne e la prova lo riaccende da freddo (un riavvio a caldo nel simulatore a volte si ferma
  # nel kernel, prova 163691852777, prima ancora che l'adattatore conti)
  segna() { wc -c < $L 2>/dev/null | tr -d ' ' > $Q/segno-mac; echo "$1" > $Q/fase-mac; /bin/sync; echo "HMLBN RIACCENDIMI (fase $1) a $(dall) s"; /sbin/shutdown -h now; sleep 900; }
  echo "HMLBN mac fase $f, $(/usr/bin/csrutil status 2>&1 | head -1)"
  case $f in
  1) /sbin/mount -uw / 2>&1 | p mac-mount; touch /usr/lib/.hml-prova-scrittura 2>&1 | p mac-scrittura
     [ -f /usr/lib/.hml-prova-scrittura ] && { echo "HMLBN ESITO mac: scrittura in /usr/lib da root SI"; rm -f /usr/lib/.hml-prova-scrittura; } || echo "HMLBN ESITO mac: scrittura in /usr/lib da root NO"
     /sbin/mount | grep ' on / ' | p mac-mount
     prog prima; sh $Q/ripara-meteo-mac.sh 2>&1 | p mac-applica; prog dopo-applica
     segna 2 ;;
  2) nuovo_in_ws && echo "HMLBN ESITO mac: dopo il riavvio WindowServer usa l'adattatore nuovo SI" || echo "HMLBN ESITO mac: dopo il riavvio WindowServer usa l'adattatore nuovo NO"
     prog fase2; sh $Q/ripara-meteo-mac.sh ripristina 2>&1 | p mac-ripristina; segna 3 ;;
  3) nuovo_in_ws && echo "HMLBN ESITO mac: dopo ripristina e riavvio torna l'originale NO" || echo "HMLBN ESITO mac: dopo ripristina e riavvio torna l'originale SI"
     prog fase3; sh $Q/ripara-meteo-mac.sh 2>&1 | p mac-applica2; segna 4 ;;
  *) nuovo_in_ws && echo "HMLBN ESITO mac: di nuovo applicato, WindowServer usa l'adattatore nuovo SI" || echo "HMLBN ESITO mac: di nuovo applicato, WindowServer usa l'adattatore nuovo NO"
     sh $Q/ripara-meteo-mac.sh stato 2>&1 | p mac-stato ;;
  esac
fi
# «di-base»: senza HML_METAL_TEXTURE, cioè con le regole del file o quelle accese di base nell'adattatore (kit, chiavetta)
for m in di-base registro registro,validazione registro,ripiego; do riapri
  e=HML_METAL_TEXTURE=$m; [ $m != di-base ] || e=HML_NIENTE=1
  fermo 900 /bin/launchctl asuser "$n" /usr/bin/sudo -u "$u" /usr/bin/env $e HML_METAL_REGISTRO=/dev/stderr DYLD_INSERT_LIBRARIES=/usr/lib/HMLMetalAdattatore.dylib \
    $Q/HMLProvaTexture 2>&1 | grep -v '^$' | awk '!v[$0]++' \
    | grep -aE 'HMLTEX|assertion|Validation|invalid|must be|not a supported|unknown bits|does not support|validazione|ripiego [a-z]|trappole' | grep -av 'riempi: stato 4' | p "tex-$m"
  w=$(/usr/bin/pgrep -x WindowServer)
  echo "HMLBN ESITO texture $m: WindowServer $([ -n "$w" ] && echo acceso || echo spento)"
done
# i rapporti d'arresto del programma: il messaggio di Metal è nell'«asi»
for f in /Library/Logs/DiagnosticReports/HMLProvaTexture*.ips /Users/*/Library/Logs/DiagnosticReports/HMLProvaTexture*.ips; do [ -f "$f" ] || continue
  fermo 60 /usr/bin/osascript -l JavaScript $Q/arresto.js "$f" 2>&1 | grep -E '^(asi|eccezione)|  [0-9] ' | head -14 | p tex-arresto
  /bin/rm -f "$f"; done
# il registro di sistema del programma: i messaggi di Metal (failed assertion, Texture Descriptor Validation)
fermo 120 /usr/bin/log show --last 20m --style compact --predicate 'process == "HMLProvaTexture" AND (messageType == error OR messageType == fault)' 2>/dev/null \
  | cut -c25- | sed -E 's/0x[0-9a-f]+/N/g' | sort | uniq -c | sort -rn | head -30 | p tex-registro
