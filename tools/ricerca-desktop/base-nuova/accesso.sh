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
