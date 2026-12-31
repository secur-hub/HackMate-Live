#!/bin/sh
# HackMate, solo per il NUC8 BE (UHD 620 / Iris Plus 655 con l'uscita HDMI dietro il convertitore LSPCON): prova delle
# opzioni che le configurazioni dei NUC8 con OpenCore mettono con WhateverGreen (A53, tools/ricerca-igpu/a53/RISULTATI.md).
# Si lancia dalla shell della live (F9 -> shell, già root), con fb-nuc.py nella stessa cartella:
#     sh prova-nuc.sh stato                    che cosa c'è adesso
#     sh prova-nuc.sh online                   lo schermo resta «acceso» per macOS (come force-online)
#     sh prova-nuc.sh online,p3ea50009         in più la piattaforma da NUC 0x3EA50009 (come la configurazione di Lorys89)
#     sh prova-nuc.sh togli                    rimette i byte di Apple (com'era dopo l'installazione)
# Cambia pochi byte del driver dello schermo nella collezione dei driver (\anathema\xkc.bin nella partizione EFI del disco
# di macOS), al loro posto. La prima volta la collezione com'era si salva anche nella chiavetta (partizione HML-MACOS27).
set -u
ok() { echo; echo "$*"; exit 0; }
no() { echo; echo "NON FATTO: $*"; exit 1; }
[ "$(id -u)" = 0 ] || no "lancialo dalla shell della live (F9), che è già root."
cosa=${1:-stato}
case $cosa in stato|togli|online|p3ea50004|p3ea50009|online,p3ea50004|online,p3ea50009) ;; *) no "uso: sh $0 stato|online|online,p3ea50009|togli" ;; esac
FB=$(cd "$(dirname "$0")" && pwd)/fb-nuc.py
[ -f "$FB" ] || no "manca fb-nuc.py accanto a questo file."
T=/mnt/hml-prova-nuc; mkdir -p $T
: > /tmp/hml-prova-nuc.lista
for p in $(lsblk -lnpo NAME,FSTYPE 2>/dev/null | awk '$2 == "vfat" {print $1}'); do
	mount -o ro "$p" $T 2>/dev/null || continue
	[ -f $T/anathema/xkc.bin ] && [ -f $T/anathema/hackmate-installato.json ] && echo "$p" >> /tmp/hml-prova-nuc.lista
	umount $T
done
n=$(wc -l < /tmp/hml-prova-nuc.lista | tr -d ' ')
[ "$n" != 0 ] || no "non trovo la partizione EFI di un macOS 27 installato da HackMate."
if [ "$n" = 1 ]; then p=$(cat /tmp/hml-prova-nuc.lista)
else
	echo "Ho trovato più dischi con macOS 27:"; i=0
	while read -r x; do i=$((i + 1)); echo "  $i) $x  $(lsblk -dno SIZE,MODEL "/dev/$(lsblk -no PKNAME "$x" | head -1)" 2>/dev/null | tr -s ' ')"; done < /tmp/hml-prova-nuc.lista
	printf "Scrivi il numero e premi Invio: "; read -r k < /dev/tty
	p=$(sed -n "${k}p" /tmp/hml-prova-nuc.lista); [ -n "$p" ] || no "numero non valido."
fi
echo "partizione EFI: $p"
if [ "$cosa" = stato ]; then
	mount -o ro "$p" $T || no "non riesco ad aprire la partizione EFI."
	s=$(python3 -I "$FB" stato $T/anathema/xkc.bin); umount $T; ok "Adesso: $s"
fi
mount "$p" $T || no "non riesco ad aprire la partizione EFI."
trap 'umount $T 2>/dev/null' EXIT
# la collezione com'era, una volta sola, sulla chiavetta (se c'è posto)
C=$(blkid -L HML-MACOS27 2>/dev/null || true)
if [ -n "$C" ] && [ "$(python3 -I "$FB" stato $T/anathema/xkc.bin)" = nessuna ]; then
	R=$(awk -v d="$C" '$1 == d {print $2; exit}' /proc/mounts)
	if [ -z "$R" ]; then R=/mnt/hml-prova-nuc-chiavetta; mkdir -p $R; mount "$C" $R 2>/dev/null || R=; fi
	if [ -n "$R" ] && [ ! -f "$R/hackmate-nuc/xkc.bin.apple" ]; then
		mkdir -p "$R/hackmate-nuc" && cp $T/anathema/xkc.bin "$R/hackmate-nuc/xkc.bin.apple" && echo "copia della collezione com'era: HML-MACOS27/hackmate-nuc/xkc.bin.apple"
	fi
fi
v=$cosa; [ "$cosa" != togli ] || v=nessuna
python3 -I "$FB" metti "$v" $T/anathema/xkc.bin || no "il driver non è quello atteso: non ho scritto niente."
sync
ok "Fatto. Riavvia macOS; per tornare indietro: sh $0 togli"
