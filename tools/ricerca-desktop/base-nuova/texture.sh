# HackMate (F41d): letto da prova.sh nella parte suono quando nel disco c'è HMLProvaTexture (parti suono-...-tex).
# Lancia il programma di prova delle texture come l'utente, una volta con l'adattatore in «registro» e una con
# «registro,ripiego», e scrive su quale texture il driver Metal Intel dice nil o fa cadere il processo. Le righe
# dell'adattatore che non hanno la console (processo dell'utente) finiscono sullo stderr, che qui si legge.
# Prima delle prove: che cosa dice il file che accende l'adattatore in WindowServer (/usr/local/hackmate/metal-texture).
echo "HMLBN texture: in WindowServer «$(cat /usr/local/hackmate/metal-texture 2>/dev/null || echo spento)»"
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
