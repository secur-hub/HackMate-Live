#!/bin/sh
# Servizio di launchd (org.hackmate.salva-registri), per le prove con i kext AMD sul PC: a ogni avvio di macOS copia dalla
# partizione EFI i registri del caricatore di Anathema, che lui riscrive alla partenza dopo, in una cartella con la data:
#   /Library/Logs/HackMate/avvii/AAAA-MM-GG_OO-MM-SS/{kernel-prev.log,report.txt,boot.log,elenco.txt}
# kernel-prev.log è il registro dell'avvio PRECEDENTE: dopo una prova andata male lo salva il primo avvio stabile, senza che
# nessuno tocchi niente. La partizione EFI si apre in sola lettura, come fa HackMate Assistenza. Restano le ultime 20.
# kernel-prev.log è grezzo (può avere seriali e indirizzi): cartella leggibile solo dall'amministratore. Quello ripulito
# dal caricatore, da mandare a chi aiuta, è report.txt.
PATH=/usr/sbin:/usr/bin:/sbin:/bin; export PATH
BASE=/Library/Logs/HackMate/avvii
dico() { echo "$(date '+%F %T') $*"; echo "HMLREG $*" 2>/dev/null >/dev/console; }
umask 077; mkdir -p "$BASE" || exit 1
# all'avvio i servizi dei dischi arrivano dopo launchd: si aspetta al massimo cinque minuti
i=0; until diskutil info / >/dev/null 2>&1 || [ $i -ge 60 ]; do sleep 5; i=$((i + 1)); done
p=$(diskutil info / 2>/dev/null | awk -F: '/APFS Physical Store/ {gsub(/ /, "", $2); print $2; exit}')
[ -n "$p" ] || { dico "non trovo il disco di macOS: registri non salvati"; exit 1; }
m=$(mktemp -d /private/tmp/hml-efi.XXXXXX) || exit 1
i=0; until mount -t msdos -o rdonly,nobrowse "/dev/${p%s[0-9]*}s1" "$m" 2>/dev/null; do
	i=$((i + 1)); [ $i -lt 12 ] || { dico "la partizione EFI non si apre: registri non salvati"; rmdir "$m"; exit 1; }; sleep 5; done
c=$BASE/$(date '+%Y-%m-%d_%H-%M-%S'); r=0; t=
if [ -d "$m/anathema" ] && mkdir "$c"; then
	ls -l "$m/anathema" >"$c/elenco.txt" 2>&1
	for f in kernel-prev.log report.txt boot.log boot-try.log; do
		[ -f "$m/anathema/$f" ] || continue
		if cp "$m/anathema/$f" "$c/$f" && cmp -s "$m/anathema/$f" "$c/$f"; then t="$t $f=$(stat -f %z "$c/$f")"; else r=1; t="$t $f=NON COPIATO"; fi
	done
	sync; dico "salvati in $c:$t"
else r=1; dico "nella partizione EFI non c'è il caricatore: registri non salvati"; fi
umount "$m" && rmdir "$m"
# le più vecchie oltre le ultime 20: solo cartelle con il nostro nome di data
ls "$BASE" | grep -E '^[0-9]{4}-[0-9]{2}-[0-9]{2}_[0-9]{2}-[0-9]{2}-[0-9]{2}$' | sort -r | tail -n +21 | while IFS= read -r v; do rm -rf "${BASE:?}/$v"; done
exit $r
