#!/bin/sh
# Dentro la live, lanciato dalla shell della seriale: i file della live di questo ramo sopra quelli della ISO, la guida
# ferma (non deve toccare niente mentre si prova), poi pilota.py, poi si spegne.
P=/mnt/pilota
echo "PILOTA AVVIATO"
rc-service hackmate stop >/dev/null 2>&1 || true
sleep 3
if [ -d $P/lib ]; then cp -R $P/lib/. /usr/local/lib/hackmate-live/ && echo "PILOTA file della live del ramo copiati: $(cat $P/lib/.ramo 2>/dev/null)"; fi
cd $P && PYTHONPATH=$P python3 -u $P/pilota.py 2>&1
echo "PILOTA uscita $?"
sync; cd /; umount $P; sync
echo "PILOTA SPENGO"
poweroff -f
