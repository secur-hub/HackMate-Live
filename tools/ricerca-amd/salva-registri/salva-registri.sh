#!/bin/sh
# Servizio di launchd (org.hackmate.salva-registri), per le prove con i kext AMD sul PC: a ogni avvio di macOS copia dalla
# partizione EFI i registri del caricatore di Anathema, che lui riscrive alla partenza dopo, in una cartella con la data:
#   /Library/Logs/HackMate/avvii/AAAA-MM-GG_OO-MM-SS/{kernel-prev.log,report.txt,boot.log,elenco.txt}
# kernel-prev.log è il registro dell'avvio PRECEDENTE: dopo una prova andata male lo salva il primo avvio stabile, senza che
# nessuno tocchi niente. La partizione EFI si apre in sola lettura, come fa HackMate Assistenza.
# kernel-prev.log e boot.log sono grezzi (possono avere seriali e indirizzi): la cartella è di root, chiusa agli altri (un
# amministratore la apre con sudo) e niente parte da sola. Quello ripulito dal caricatore, da mandare a chi aiuta, è
# report.txt. Limiti: ultime 20 cartelle, 64 MB in tutto, 8 MB per file (la parte finale), e almeno 1 GB libero sul disco.
# Sta solo nella chiavetta separata per la RX 570.
PATH=/usr/sbin:/usr/bin:/sbin:/bin; export PATH
BASE=/Library/Logs/HackMate/avvii
dico() { echo "$(date '+%F %T') $*"; echo "HMLREG $*" 2>/dev/null >/dev/console; }
umask 077; mkdir -p "$BASE" && chown root:wheel "$BASE" && chmod 700 "$BASE" || exit 1
MAX_KB=65536; MAX_FILE=8388608
# all'avvio i servizi dei dischi arrivano dopo launchd: si aspetta al massimo cinque minuti
i=0; until diskutil info / >/dev/null 2>&1 || [ $i -ge 60 ]; do sleep 5; i=$((i + 1)); done
p=$(diskutil info / 2>/dev/null | awk -F: '/APFS Physical Store/ {gsub(/ /, "", $2); print $2; exit}')
[ -n "$p" ] || { dico "non trovo il disco di macOS: registri non salvati"; exit 1; }
m=$(mktemp -d /private/tmp/hml-efi.XXXXXX) || exit 1
i=0; until mount -t msdos -o rdonly,nobrowse "/dev/${p%s[0-9]*}s1" "$m" 2>/dev/null; do
	i=$((i + 1)); [ $i -lt 12 ] || { dico "la partizione EFI non si apre: registri non salvati"; rmdir "$m"; exit 1; }; sleep 5; done
c=$BASE/$(date '+%Y-%m-%d_%H-%M-%S'); r=0; t=
libero=$(df -k "$BASE" | awk 'NR == 2 {print $4}')
if [ "${libero:-0}" -lt 1048576 ]; then r=1; dico "meno di 1 GB libero: registri non salvati"
elif [ -d "$m/anathema" ] && mkdir "$c"; then
	ls -l "$m/anathema" >"$c/elenco.txt" 2>&1
	for f in kernel-prev.log report.txt boot.log boot-try.log; do
		[ -f "$m/anathema/$f" ] || continue
		if [ "$(stat -f %z "$m/anathema/$f")" -gt $MAX_FILE ]; then
			if tail -c $MAX_FILE "$m/anathema/$f" >"$c/$f"; then t="$t $f=ultimi 8 MB"; else r=1; t="$t $f=NON COPIATO"; fi
		elif cp "$m/anathema/$f" "$c/$f" && cmp -s "$m/anathema/$f" "$c/$f"; then t="$t $f=$(stat -f %z "$c/$f")"; else r=1; t="$t $f=NON COPIATO"; fi
	done
	# senza corrente la RAM si perde e il caricatore lascia il report.txt di una volta prima: uguale a quello già salvato = vecchio
	u=$(ls "$BASE" | grep -E '^[0-9]{4}-' | sort | grep -v "^${c##*/}$" | tail -1)
	if [ -n "$u" ] && [ -s "$c/report.txt" ]; then for x in "$BASE/$u/report.txt" "$BASE/$u/report-VECCHIO.txt"; do
		[ ! -f "$x" ] || ! cmp -s "$x" "$c/report.txt" || { mv "$c/report.txt" "$c/report-VECCHIO.txt"; t="$t report.txt=VECCHIO,non-di-questo-avvio"; break; }; done; fi
	sync; dico "salvati in $c:$t"
else r=1; dico "nella partizione EFI non c'è il caricatore: registri non salvati"; fi
umount "$m" && rmdir "$m"
# via le più vecchie, oltre le ultime 20 e oltre 64 MB in tutto (la più nuova resta): solo cartelle con il nostro nome di data
date_nostre() { ls "$BASE" | grep -E '^[0-9]{4}-[0-9]{2}-[0-9]{2}_[0-9]{2}-[0-9]{2}-[0-9]{2}$' | sort; }
while n=$(date_nostre | wc -l); [ "$n" -gt 1 ] && { [ "$n" -gt 20 ] || [ "$(du -sk "$BASE" | cut -f1)" -gt $MAX_KB ]; }; do
	v=$(date_nostre | head -1); [ -n "$v" ] && rm -rf "${BASE:?}/$v" || break
done
exit $r
