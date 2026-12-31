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

# F41f (parti -anteprime): sul PC con HD 530 qualcosa si chiude quando il Finder fa le anteprime delle immagini. Una
# cartella con PNG, JPEG, HEIC (anche a 16 bit), un PDF e un video piccolo, aperta nel Finder a icone grandi e in Galleria,
# poi qlmanage -t (miniature) e -p (anteprima). Si contano i rapporti d'arresto nuovi e si dice di chi sono; i rapporti in
# testo li scrive prova.sh alla fine (quelli di Finder, Quick Look e miniature per intero).
if [ -f $Q/anteprime ]; then
  A=/Users/$u/Desktop/Anteprime; rm -rf "$A"; mkdir -p "$A"
  s=$(ls /System/Library/Desktop\ Pictures/*.heic /Library/Desktop\ Pictures/*.heic /System/Library/Desktop\ Pictures/*.jpg 2>/dev/null | head -1)
  [ -n "$s" ] || s=$(find /System/Library -name '*.png' -size +200k 2>/dev/null | head -1)
  echo "HMLBN anteprime: immagine di partenza ${s##*/}"
  sips -s format png "$s" --out "$A/prova.png" >/dev/null 2>&1
  sips -s format jpeg "$A/prova.png" --out "$A/prova.jpg" >/dev/null 2>&1
  sips -s format heic "$A/prova.png" --out "$A/prova.heic" >/dev/null 2>&1
  sips -s format tiff -s bitsPerSample 16 "$A/prova.png" --out "$A/prova16.tiff" >/dev/null 2>&1
  sips -s format heic "$A/prova16.tiff" --out "$A/prova16.heic" >/dev/null 2>&1
  sips -s format pdf "$A/prova.png" --out "$A/prova.pdf" >/dev/null 2>&1
  v=$(find /System/Library /Library -name '*.mov' -size -20M 2>/dev/null | head -1); [ -z "$v" ] || cp "$v" "$A/prova.mov"
  chown -R "$u" "$A"
  for f in "$A"/*; do echo "${f##*/} $(wc -c < "$f" | tr -d ' ') byte, $(sips -g bitsPerSample -g format "$f" 2>/dev/null | awk 'NR > 1 {printf "%s ", $2}')"; done | p anteprime
  conta() { /bin/ls /Library/Logs/DiagnosticReports /Users/*/Library/Logs/DiagnosticReports 2>/dev/null | grep -c '\.ips$'; }
  nuovi() { /bin/ls -t /Library/Logs/DiagnosticReports /Users/*/Library/Logs/DiagnosticReports 2>/dev/null | grep '\.ips$' | head -$(($(conta) - $1)) | sed -E 's/-[0-9]{4}-.*//' | sort | uniq -c | tr '\n' ' '; }
  prova() { # prova NOME COMANDO...: lo lancia come l'utente, aspetta, e dice chi è caduto
    c0=$(conta); w=$(/usr/bin/pgrep -x WindowServer); f0=$(/usr/bin/pgrep -x Finder)
    nome=$1; shift; fermo 120 /bin/launchctl asuser "$n" /usr/bin/sudo -u "$u" "$@" 2>&1 | tail -5 | p "ql-$nome"; sleep 25
    c1=$(conta); echo "HMLBN ESITO anteprime $nome: rapporti nuovi $((c1 - c0)) $( [ $c1 -gt $c0 ] && nuovi $c0 ), WindowServer $([ "$(/usr/bin/pgrep -x WindowServer)" = "$w" ] && echo uguale || echo CAMBIATO), Finder $([ "$(/usr/bin/pgrep -x Finder)" = "$f0" ] && echo uguale || echo CAMBIATO)"; }
  prova finder-apre /usr/bin/open "$A"
  prova finder-icone /usr/bin/osascript -e "tell application \"Finder\" to set current view of front window to icon view" -e "tell application \"Finder\" to set icon size of icon view options of front window to 256"
  prova finder-galleria /usr/bin/osascript -e "tell application \"Finder\" to set current view of front window to flow view"
  prova qlmanage-t /usr/bin/qlmanage -t -s 512 -o /tmp "$A/prova.png" "$A/prova.jpg" "$A/prova.heic" "$A/prova16.heic" "$A/prova.pdf" "$A/prova.mov"
  ( sleep 20; /usr/bin/pkill -x qlmanage ) & prova qlmanage-p /usr/bin/qlmanage -p "$A/prova.heic"
  /bin/ps -axo comm 2>/dev/null | grep -iE 'quicklook|thumbnail|qlmanage' | sed 's|.*/||' | sort | uniq -c | tr '\n' ';' | p anteprime-processi; echo
  fermo 120 /usr/bin/log show --last 10m --style compact --predicate '(process CONTAINS[c] "quicklook" OR process CONTAINS[c] "thumbnail" OR process == "Finder" OR process == "qlmanage") AND (messageType == error OR messageType == fault) AND (eventMessage CONTAINS "MTL" OR eventMessage CONTAINS[c] "metal" OR eventMessage CONTAINS[c] "crash" OR eventMessage CONTAINS[c] "texture" OR eventMessage CONTAINS[c] "assert")' 2>/dev/null \
    | cut -c25- | sed -E 's/0x[0-9a-f]+/N/g' | sort | uniq -c | sort -rn | head -30 | p anteprime-registro
  /usr/bin/pkill -x qlmanage; true
fi
