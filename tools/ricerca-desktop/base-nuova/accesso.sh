# Parte di prova.sh, letta da lì: entrare in macOS con la password messa da «Installa su un disco». «parola» e «utente» stanno nel disco
# di prova e valgono solo lì. La password la scrive l'host con la tastiera, come farebbe una persona.
UT=$(cat $Q/utente); PW=$(cat $Q/parola); KC=/Users/$UT/Library/Keychains
/bin/ls $KC 2>/dev/null | grep -q . && echo "HMLBN ESITO nessun portachiavi prima di entrare NO" || echo "HMLBN ESITO nessun portachiavi prima di entrare SI"
[ -e /etc/kcpassword ] && echo "HMLBN ESITO nessun accesso automatico NO" || echo "HMLBN ESITO nessun accesso automatico SI"
i=0; while [ $i -lt 90 ] && ! vivo SecurityAgent && ! vivo Finder; do sleep 10; i=$((i + 1)); riapri; done
vivo SecurityAgent && echo "HMLBN ESITO schermata di accesso SI a $(dall) s" || echo "HMLBN ESITO schermata di accesso NO dopo $(dall) s"
vivo Finder && echo "HMLBN ESITO è entrato da solo NO: Finder c'è già"
sleep 40; riapri
/usr/bin/dscl . -authonly "$UT" "$PW" >/dev/null 2>&1 && echo "HMLBN ESITO password giusta accettata SI" || echo "HMLBN ESITO password giusta accettata NO"
/usr/bin/dscl . -authonly "$UT" "${PW}x" >/dev/null 2>&1 && echo "HMLBN ESITO password sbagliata rifiutata NO" || echo "HMLBN ESITO password sbagliata rifiutata SI"
for f in /Library/Preferences/com.apple.HIToolbox /var/root/Library/Preferences/com.apple.HIToolbox; do
  /usr/bin/defaults read $f 2>/dev/null | grep -E 'KeyboardLayout (Name|ID)|InputSourceID' | sort -u | p tastiera; done
for t in 1 2 3 4; do
  echo "HMLBN PRONTO ACCESSO$t"; i=0; while [ $i -lt 24 ] && ! vivo Finder; do sleep 5; i=$((i + 1)); done
  vivo Finder && { echo "HMLBN ESITO entrato con la password scritta sulla tastiera SI (tentativo $t)"; break; }; riapri; done
vivo Finder || echo "HMLBN ESITO entrato con la password scritta sulla tastiera NO"
dopo_accesso() {
  aspetta 60 test -e $KC/login.keychain-db && echo "HMLBN ESITO portachiavi nato al primo accesso SI" || echo "HMLBN ESITO portachiavi nato al primo accesso NO"
  /usr/bin/sudo -u "$UT" /usr/bin/security unlock-keychain -p "$PW" $KC/login.keychain-db >/dev/null 2>&1 \
    && echo "HMLBN ESITO portachiavi aperto dalla stessa password SI" || echo "HMLBN ESITO portachiavi aperto dalla stessa password NO"
  /usr/bin/sudo -u "$UT" /usr/bin/sudo -n /usr/bin/true >/dev/null 2>&1 && echo "HMLBN ESITO sudo chiede la password NO" || echo "HMLBN ESITO sudo chiede la password SI"; }
# macOS in italiano, o com'esce dalla copia: quello che vede l'utente appena entrato
da_utente() { fermo 60 /bin/launchctl asuser "$n" /usr/bin/sudo -u "$UT" "$@"; }
uguale() { [ "$2" = "$3" ] && echo "HMLBN ESITO $1 SI ($2)" || echo "HMLBN ESITO $1 NO: «$2» invece di «$3»"; }
lingua() {
  n=$(/usr/bin/id -u "$UT")
  da_utente /usr/bin/osascript -l JavaScript -e 'ObjC.import("AppKit"); ObjC.import("Carbon");
    const s = x => String(ObjC.unwrap(x)), L = $.NSLocale.currentLocale;
    const F = $.NSBundle.bundleWithPath("/System/Library/CoreServices/Finder.app").preferredLocalizations;
    "Finder=" + s(F.objectAtIndex(0)) + " paese=" + s(L.localeIdentifier) + " fuso=" + s($.NSTimeZone.localTimeZone.name)' >$Q/lingua 2>&1
  p visto <$Q/lingua; v() { sed -n "s/.*$1=\([^ ]*\).*/\1/p" $Q/lingua | head -1; }
  da_utente /usr/bin/defaults read com.apple.HIToolbox 2>&1 | grep -E 'Name|ID' | p tastiere-utente
  t=$(/usr/bin/defaults read /Library/Preferences/com.apple.HIToolbox AppleEnabledInputSources 2>/dev/null | sed -n 's/.*KeyboardLayout Name" = "*\([^";]*\).*/\1/p' | tr '\n' ' ')
  c=$(/usr/bin/defaults read /Library/Preferences/com.apple.HIToolbox AppleCurrentKeyboardLayoutInputSourceID 2>/dev/null)
  /bin/cat /Library/Logs/HackMate/fuso-orario.log 2>/dev/null | p fuso; /bin/ls -l /etc/localtime 2>&1 | sed 's/.*localtime/localtime/' | p fuso
  if [ "$MODO" = accesso-italiano ]; then
    uguale lingua "$(v Finder)" it; uguale paese "$(v paese)" it_IT; uguale 'fuso orario' "$(v fuso)" Europe/Rome
    uguale 'elenco delle tastiere' "$t" 'Italian - Pro ABC '; uguale 'tastiera scelta' "$c" com.apple.keylayout.Italian-Pro; a='èòà@-'
  else
    uguale lingua "$(v Finder)" en; case $(v paese) in it*) echo "HMLBN ESITO paese NO" ;; *) echo "HMLBN ESITO paese SI ($(v paese))" ;; esac
    [ "$(v fuso)" = Europe/Rome ] && echo "HMLBN ESITO fuso orario NO" || echo "HMLBN ESITO fuso orario SI ($(v fuso))"
    case $t in *Italian*) echo "HMLBN ESITO elenco delle tastiere NO" ;; *) echo "HMLBN ESITO elenco delle tastiere SI ($t)" ;; esac
    case $c in *Italian*) echo "HMLBN ESITO tastiera scelta NO" ;; *) echo "HMLBN ESITO tastiera scelta SI ($c)" ;; esac; a="[;'"
  fi
  # una finestra che chiede un testo: lo scrive l'host, tasto per tasto
  ( sleep 6; echo "HMLBN PRONTO TASTI" ) &
  fermo 90 /bin/launchctl asuser "$n" /usr/bin/sudo -u "$UT" /usr/bin/osascript -e 'activate' -e 'text returned of (display dialog "HackMate" default answer "" giving up after 60)' >$Q/tasti 2>&1
  p tasti <$Q/tasti; case $(cat $Q/tasti) in "$a"*) echo "HMLBN ESITO tasti scritti nella finestra SI" ;; *) echo "HMLBN ESITO tasti scritti nella finestra NO" ;; esac; }
