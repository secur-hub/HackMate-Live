#!/bin/sh
# Dentro la live 1.13 originale, con la sua guida accesa, lanciato dalla shell della seriale: come nell'assistenza remota
# si scarica carica-accanto.sh e si lanciano «controlla», «applica» e «riavvia-guida». Poi si ferma la guida (non deve
# toccare niente mentre si prova), parte pilota.py con i file caricati, e alla fine si spegne.
P=/mnt/pilota
LIB=/usr/local/lib/hackmate-live
echo "PILOTA AVVIATO"
caso=$(cat $P/caso); S=/root/carica-accanto.sh
i=0; until curl -fsSL --max-time 60 -o $S "$(cat $P/carica.url)"; do i=$((i + 1)); [ $i -lt 40 ] || break; sleep 5; done
if [ "$(sha256sum <$S | cut -c1-64)" = "$(cat $P/carica.sha)" ]; then echo "PILOTA carica-accanto.sh scaricato dentro la live"
else echo "PILOTA ERRORE: carica-accanto.sh non scaricato"; sync; umount $P; poweroff -f; fi
fai() { echo "PILOTA ---- sh carica-accanto.sh $*"; sh $S "$@" 2>&1 | sed 's/^/PILOTA   /'; }
chi() { for p in /proc/[0-9]*; do [ "$(tr '\0' ' ' <$p/cmdline 2>/dev/null)" = "python3 $LIB/guide.py " ] && echo "${p#/proc/}"; done; }
i=0; while [ -z "$(chi)" ] && [ $i -lt 30 ]; do sleep 2; i=$((i + 1)); done
echo "PILOTA guida della 1.13 accesa: processo $(chi), $([ -e /run/hml/text-mode ] && echo testo || echo grafica)"
fai stato
[ -z "${caso%%G*}" ] || fai controlla /dev/sda
fai controlla
# con G la partizione della chiavetta è già aperta dalla 1.13, come se la guida avesse già preparato i driver
[ -n "${caso%%G*}" ] || PYTHONPATH=$LIB python3 -c 'import hmlanathema as h; print("PILOTA HML-MACOS27 aperta dalla 1.13:", h.open_stick_copy(), hasattr(h, "install_places"))'
fai applica
if [ -n "${caso%%G*}" ]; then fai torna-indietro; fai stato; fai applica; fi
fai stato
g=$(chi); fai riavvia-guida; sleep 15; n=$(chi)
if [ -n "$n" ] && [ "$n" != "$g" ]; then echo "PILOTA GUIDA RIAVVIATA: da $g a $n, $([ -e /run/hml/text-mode ] && echo testo || echo grafica)"; else echo "PILOTA ERRORE: guida non riavviata ($g, $n)"; fi
tail -n 3 /var/log/hml-guide.log 2>/dev/null | sed 's/^/PILOTA guida: /'
rc-service hackmate stop >/dev/null 2>&1 || true
sleep 3
cd $P && PYTHONPATH=$P python3 -u $P/pilota.py 2>&1
echo "PILOTA uscita $?"
sync; cd /; umount $P; sync
echo "PILOTA SPENGO"
poweroff -f
