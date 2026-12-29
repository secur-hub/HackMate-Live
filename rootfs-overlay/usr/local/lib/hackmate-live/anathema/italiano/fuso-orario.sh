#!/bin/sh
# HackMate-Live: il fuso orario italiano. Servizio di launchd che la live mette nel disco quando lo scrive
# (anathema/italiano-macos.py): in macOS il fuso è un collegamento, /etc/localtime, e apfs-edit da Linux non sa farne.
# Parte una volta sola, al primo avvio, e si toglie. Registro: /Library/Logs/HackMate/fuso-orario.log
# (HML_RADICE e HML_ATTESA servono solo alle prove automatiche della live: tests/test_italiano_macos.py)
PATH=/usr/bin:/bin:/usr/sbin:/sbin
export PATH
R=${HML_RADICE:-}
FUSO=Europe/Rome
ZONE=/var/db/timezone/zoneinfo
REG=$R/Library/Logs/HackMate/fuso-orario.log
mkdir -p "$R/Library/Logs/HackMate"
scrivi() { echo "$(date '+%Y-%m-%d %H:%M:%S') $*" >>"$REG"; }
# l'elenco dei fusi può arrivare qualche secondo dopo l'avvio
i=0; while [ ! -e "$R$ZONE/$FUSO" ] && [ $i -lt 30 ]; do sleep "${HML_ATTESA:-2}"; i=$((i + 1)); done
if [ -e "$R$ZONE/$FUSO" ] && rm -f "$R/private/etc/localtime" && ln -s "$ZONE/$FUSO" "$R/private/etc/localtime"; then
	[ -n "$R" ] || notifyutil -p com.apple.system.timezone >/dev/null 2>&1 || true      # chi è già acceso rilegge il fuso
	scrivi "fuso orario $FUSO"
else
	scrivi "fuso orario non messo: si sceglie in Impostazioni di Sistema > Generali > Data e ora"
fi
rm -f "$R/Library/LaunchDaemons/org.hackmate.fuso-orario.plist" "$R/usr/local/hackmate/fuso-orario.sh"
rmdir "$R/usr/local/hackmate" 2>/dev/null || true
exit 0
