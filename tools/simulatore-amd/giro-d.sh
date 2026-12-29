#!/bin/sh
# Servizio di launchd della parte D di giro.sh (al posto di prova.sh): fa quello che farà la persona davanti al «PC B85».
# Primo avvio, stabile: lancia prova-rx570.sh, che prepara la prova dalla partizione EFI e riavvia. Secondo, con i driver AMD:
# dice che cosa sta girando e aspetta il guardiano. Terzo, di nuovo stabile: lo ridice e spegne. Righe HMLBN sulla console.
riapri() { exec >/dev/console 2>&1; }
riapri; F=/usr/local/hml-b85/passo; n=$(($(cat $F 2>/dev/null || echo 0) + 1)); echo $n >$F; /bin/sync
P=/usr/local/hackmate/prova-rx570.sh
echo "HMLBN inizio D$n"
i=0; while [ $i -lt 120 ] && ! /bin/ps -axo comm | grep -q '/Finder$'; do sleep 10; i=$((i + 1)); riapri; done
/bin/ps -axo comm | grep -q '/Finder$' && echo "HMLBN ESITO scrivania SI" || echo "HMLBN ESITO scrivania NO"
sleep 40; riapri; /bin/sh $P stato 2>&1 | sed 's/^/HMLBN stato: /'
case $n in
1) # «annulla» senza niente da togliere: deve dire che parte macOS normale; poi la prova vera
	/bin/sh $P annulla 2>&1 | sed 's/^/HMLBN annulla: /'; sleep 5; /bin/sh $P adesso 2>&1 | sed 's/^/HMLBN prova: /' ;;
2) i=0; while [ $i -lt 60 ]; do sleep 60; i=$((i + 1)); riapri; echo "HMLBN ancora acceso con i driver AMD ($i min)"; done ;;
*) sleep 60; riapri; echo "HMLBN CHIUSO"; sleep 5; /sbin/shutdown -h now ;;
esac
