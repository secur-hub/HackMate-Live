#!/bin/sh
# Servizio di launchd del giro del kit (giro-kit.sh), al posto di prova.sh: fa quello che farà la persona davanti al «PC B85»
# con RX570-correzione.command sulla Scrivania. Primo avvio (normale): lancia il kit, che prepara la prova e riavvia.
# Secondo (prova, driver AMD): dice che cosa sta girando e aspetta il guardiano. Terzo (normale): rilancia il kit, che fa lo
# zip, poi «stato» e «ripristina», e spegne. Righe HMLBN sulla console (la seriale).
riapri() { exec >/dev/console 2>&1; }
riapri; H=/usr/local/hml-b85; F=$H/passo; n=$(($(cat $F 2>/dev/null || echo 0) + 1)); echo $n >$F; /bin/sync
U=$(cat $H/utente); V=$(cat $H/variante 2>/dev/null || echo 1); KIT=/Users/$U/Desktop/RX570-correzione.command
kit() { SUDO_USER=$U HML_KIT_SI=1 /bin/sh "$KIT" "$@" 2>&1 | sed "s/^/HMLBN kit $*: /"; riapri; }
echo "HMLBN inizio K$n (variante $V)"
i=0; while [ $i -lt 120 ] && ! /bin/ps -axo comm | grep -q '/Finder$'; do sleep 10; i=$((i + 1)); riapri; done
/bin/ps -axo comm | grep -q '/Finder$' && echo "HMLBN ESITO scrivania SI" || echo "HMLBN ESITO scrivania NO"
case $n in
1) sleep 30; if [ "$V" = 1 ]; then kit; else kit variante "$V"; fi
	sleep 120; echo "HMLBN il kit non ha riavviato" ;;
2) sleep 60; kit stato
	i=0; while [ $i -lt 30 ]; do sleep 60; i=$((i + 1)); riapri; echo "HMLBN ancora acceso nell'avvio di prova ($i min)"
		[ $i != 10 ] || ls -lR /Library/Logs/HackMate/rx570-kit 2>&1 | sed 's/^/HMLBN diagnosi: /'; done ;;
*) sleep 90; kit
	Z=/Users/$U/Desktop/RX570-risultati.zip
	ls -l "$Z" 2>&1 | sed 's/^/HMLBN zip: /'; unzip -l "$Z" 2>&1 | sed 's/^/HMLBN zip: /'
	kit stato; kit ripristina
	[ -e /Library/LaunchDaemons/org.hackmate.rx570-diagnosi.plist ] && echo "HMLBN ESITO ripristina NO" || echo "HMLBN ESITO ripristina SI"
	kit stato; sleep 20; echo "HMLBN CHIUSO"; sleep 5; /sbin/shutdown -h now ;;
esac
