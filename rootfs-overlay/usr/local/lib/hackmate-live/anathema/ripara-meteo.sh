#!/bin/sh
# HackMate: ripara Meteo (e il suo widget, WeatherIntents) e la grafica Intel con Metal su un macOS 27 già installato
# (1.12, 1.13 o 1.14), senza reinstallare. Fa due cose, tutte e due prese da questa chiavetta:
#  1. A14: i programmi di Weather.app tradotti di nuovo (vedi sotto);
#  2. l'adattatore Metal della chiavetta (/usr/lib/HMLMetalAdattatore.dylib: Meteo F41d, filtro e allineamento F45d, come
#     il kit della grafica Intel), se quel macOS è stato installato con Metal.
# Meteo e WeatherIntents cadono a 0xfffffffffffffff9 per il problema A14 del traduttore m27aot di Anathema: il runtime
# del traduttore è dentro ogni programma tradotto, quindi servono i programmi di Meteo tradotti di nuovo. Questa chiavetta
# li ha già, nella sua copia di macOS fatta con la correzione (patches/070cf06/08-aot-optional-a14.patch): qui si copiano
# nel disco installato i programmi di Weather.app e si aggiungono i loro codici alla lista di fiducia del caricatore
# (\anathema\xkc.bin nella partizione EFI), senza toccare niente altro (documenti, impostazioni, utenti restano).
# Dalla shell della live della chiavetta completa nuova (F9 -> shell), che è già root:
#     ripara-meteo              applica tutte e due
#     ripara-meteo stato        dice che cosa c'è adesso
#     ripara-meteo ripristina   rimette i programmi di prima e il caricatore di prima
# Quello che c'era prima (programmi, caricatore, adattatore) si salva nella chiavetta (partizione HML-MACOS27, cartella hackmate-meteo/a14-<volume>).
# Variabile per le prove: HML_RIPARA_DISCO=/dev/xxx@pN (il volume di macOS, se ce n'è più d'uno; altrimenti si chiede).
set -u
ok() { echo; echo "$*"; exit 0; }
no() { echo; echo "NON FATTO: $*"; exit 1; }
[ "$(id -u)" = 0 ] || no "lancialo dalla shell della live (F9), che è già root."
cosa=${1:-applica}
case $cosa in applica|ripristina|stato) ;; *) no "uso: ripara-meteo [stato|ripristina]" ;; esac
QUI=$(cd "$(dirname "$0")" && pwd)
echo "== Ripara Meteo (A14 di m27aot): $cosa"
# i programmi tradotti di Weather.app (aot_targets.txt di Anathema 070cf06): il runtime di m27aot è in ognuno
PROGRAMMI="System/Applications/Weather.app/Contents/MacOS/Weather
System/Applications/Weather.app/Contents/PlugIns/WeatherIntents.appex/Contents/MacOS/WeatherIntents
System/Applications/Weather.app/Contents/PlugIns/WeatherWidget.appex/Contents/MacOS/WeatherWidget
System/Applications/Weather.app/Contents/PlugIns/AppKitPlugin.bundle/Contents/MacOS/AppKitPlugin
System/Applications/Weather.app/Contents/PlugIns/WeatherDiagnosticExtension.appex/Contents/MacOS/WeatherDiagnosticExtension
System/Applications/Weather.app/Contents/Extensions/WeatherAppIntents.appex/Contents/MacOS/WeatherAppIntents
System/Applications/Weather.app/Contents/Library/LoginItems/WeatherMenu.app/Contents/MacOS/WeatherMenu
System/Applications/Weather.app/Contents/Library/LoginItems/WeatherMenu.app/Contents/PlugIns/WeatherMenuAppKitPlugin.bundle/Contents/MacOS/WeatherMenuAppKitPlugin"
P2=209735680      # la partizione APFS del disco della copia: LBA 409640 (passo 82 di Anathema, come diskutil)

P=$(blkid -L HML-MACOS27 2>/dev/null || findfs LABEL=HML-MACOS27 2>/dev/null || true)
[ -n "$P" ] || no "non trovo la partizione HML-MACOS27: avvia la live dalla chiavetta completa nuova."
R=$(awk -v p="$P" '$1 == p {print $2; exit}' /proc/mounts)
if [ -z "$R" ]; then R=/mnt/hml-ripara-meteo; mkdir -p $R; mount -t ext4 "$P" $R || no "non riesco ad aprire la partizione HML-MACOS27."; fi
A=$R/alpine; M=$A/work/m27
[ -x $A/work/metal/anathema-media ] || no "nella chiavetta manca anathema-media (è una chiavetta completa con Metal?)."
[ -s $M/deb/pipe273.target.qcow2 ] && [ -s $M/trustcache.bin ] || no "nella chiavetta manca la copia di macOS o la sua lista di fiducia."
grep -q '08-aot-optional-a14' $M/patch 2>/dev/null || no "la copia di macOS di questa chiavetta non ha la correzione di Meteo (A14): serve la chiavetta nuova."
case $(head -c 7 $M/copia-rev 2>/dev/null) in 070cf06) ;; *) no "la copia di macOS di questa chiavetta non è di Anathema 070cf06." ;; esac
grep -q " $A/dev " /proc/mounts || mount --rbind /dev $A/dev
dentro() { env -i PATH=/usr/sbin:/usr/bin:/sbin:/bin chroot "$A" "$@"; }
am() { dentro /work/metal/anathema-media apfs-edit "$@"; }
dentro sh -c 'command -v qemu-nbd && command -v mcopy' >/dev/null || no "nella chiavetta mancano qemu-nbd o mtools."
T=$A/work/.ripara-meteo; t=/work/.ripara-meteo; rm -rf "$T"; mkdir -p "$T/nuovo" "$T/adesso"; NBD=
fine() { [ -z "$NBD" ] || kill "$NBD" 2>/dev/null; rm -rf "$T"; }
trap fine EXIT INT TERM

# il disco di macOS installato (come il kit della grafica Intel)
if [ -n "${HML_RIPARA_DISCO:-}" ]; then dove=$HML_RIPARA_DISCO
else
	: > "$T/lista"; : > "$T/rotti"
	for d in $(lsblk -dnpo NAME,TYPE 2>/dev/null | awk '$2 == "disk" || $2 == "loop" {print $1}'); do
		for n in 1 2 3 4 5 6; do
			r=$(am "$d@p$n" 2>&1) || continue
			echo "$r" | grep -q M27 || continue
			if echo "$r" | grep -q 'not editable'; then echo "$d" >> "$T/rotti"; else echo "$d@p$n" >> "$T/lista"; fi
		done
	done
	n=$(wc -l < "$T/lista" | tr -d ' ')
	if [ "$n" = 0 ]; then
		[ -s "$T/rotti" ] && no "macOS c'è ($(tr '\n' ' ' < "$T/rotti")) ma non è stato spento bene: avvia macOS, poi Mela > Spegni, e rilancia."
		no "non trovo nessun disco con macOS 27 installato da HackMate."
	fi
	if [ "$n" = 1 ]; then dove=$(cat "$T/lista")
	else
		echo "Ho trovato macOS 27 su più dischi:"; i=0
		while read -r x; do i=$((i + 1)); d=${x%@*}; echo "  $i) $d  $(lsblk -dno SIZE,MODEL "$d" 2>/dev/null | tr -s ' ')"; done < "$T/lista"
		printf "Scrivi il numero del disco e premi Invio: "; read -r k < /dev/tty
		dove=$(sed -n "${k}p" "$T/lista" 2>/dev/null); [ -n "$dove" ] || no "numero non valido."
	fi
fi
D=${dove%@*}
echo "disco di macOS: $D"
# la partizione EFI del caricatore di quel disco: quella con \anathema\xkc.bin
efi=
for p in $(lsblk -lnpo NAME,TYPE "$D" 2>/dev/null | awk '$2 == "part" {print $1}'); do
	dentro env MTOOLS_SKIP_CHECK=1 mcopy -n -i "$p" ::/anathema/xkc.bin $t/xkc.bin >/dev/null 2>&1 && { efi=$p; break; }
done
[ -n "$efi" ] || no "non trovo il caricatore di Anathema (\\anathema\\xkc.bin) su $D."
echo "caricatore: $efi"
python3 -I "$QUI/trustcache.py" info "$T/xkc.bin" > "$T/lista-adesso" || no "la lista di fiducia del caricatore non si legge."
cat "$T/lista-adesso"
U=$(sed -n 's/.* build \([0-9A-F-]*\) .*/\1/p' "$T/lista-adesso")
B=$R/hackmate-meteo/a14-${U:-disco}; mkdir -p "$B"

# i programmi adesso nel disco e quelli corretti della copia della chiavetta
i=0
echo "$PROGRAMMI" | while read -r f; do
	i=$((i + 1))
	am "$dove" --volume M27 get "/$f" --out $t/adesso/$i >/dev/null 2>&1 || { echo "manca /$f"; exit 1; }
done || no "in questo macOS mancano programmi di Meteo."
dentro sh -c 'qemu-nbd --read-only --persistent --shared=4 --format=qcow2 --socket=$0/nbd /work/m27/deb/pipe273.target.qcow2 & echo $! > $0/nbd.pid; wait' $t &
for _ in $(seq 100); do [ -S "$T/nbd" ] && break; sleep 0.1; done
NBD=$(cat "$T/nbd.pid" 2>/dev/null)
[ -S "$T/nbd" ] || no "la copia di macOS della chiavetta non si apre (qemu-nbd)."
i=0
echo "$PROGRAMMI" | while read -r f; do
	i=$((i + 1))
	dentro /work/metal/anathema-media extract "nbd:$t/nbd@$P2" "/$f" --snapshot live --out $t/nuovo/$i >/dev/null 2>&1 || { echo "manca /$f nella copia"; exit 1; }
done || no "nella copia della chiavetta mancano programmi di Meteo."
uguali() { i=0; r=0; echo "$PROGRAMMI" | { while read -r f; do i=$((i + 1)); cmp -s "$T/adesso/$i" "$1/$i" || r=1; done; exit $r; }; }
quanti_nuovi() { i=0; c=0; echo "$PROGRAMMI" | { while read -r f; do i=$((i + 1)); cmp -s "$T/adesso/$i" "$T/nuovo/$i" && c=$((c + 1)); done; echo $c; }; }
scrivi() {  # scrivi CARTELLA: i suoi programmi nel disco, riletti
	i=0
	echo "$PROGRAMMI" | while read -r f; do
		i=$((i + 1)); [ "$1" = "$T/nuovo" ] && s=$t/nuovo/$i || { cp "$1/$i" "$T/da-scrivere"; s=$t/da-scrivere; }
		am "$dove" --volume M27 put "/$f" --from $s --mode 755 --owner 0:0 >/dev/null 2>&1 || exit 1
		am "$dove" --volume M27 get "/$f" --out $t/riletto >/dev/null 2>&1 && cmp -s "$T/riletto" "$1/$i" || exit 1
	done
}
metti_xkc() {  # metti_xkc FILE: nella EFI, riletto
	cp "$1" "$T/xkc-da-scrivere"
	dentro env MTOOLS_SKIP_CHECK=1 mcopy -o -i "$efi" $t/xkc-da-scrivere ::/anathema/xkc.bin >/dev/null 2>&1 || return 1
	dentro env MTOOLS_SKIP_CHECK=1 mcopy -n -i "$efi" ::/anathema/xkc.bin $t/xkc-riletto >/dev/null 2>&1 && cmp -s "$T/xkc-riletto" "$1"
}
n=$(quanti_nuovi); tot=$(echo "$PROGRAMMI" | wc -l | tr -d ' ')
# l'adattatore Metal: quello della chiavetta (pezzi Metal della chiavetta completa) e quello nel disco, se c'è
AD=/usr/lib/HMLMetalAdattatore.dylib; ADN=$A/work/metal/radice$AD; ad=
if am "$dove" --volume M27 get $AD --out $t/ad-adesso >/dev/null 2>&1; then
	[ -s "$ADN" ] || no "nella chiavetta manca l'adattatore Metal ($ADN)."
	ad=$(sha256sum < "$T/ad-adesso" | cut -c1-64); adn=$(sha256sum < "$ADN" | cut -c1-64)
	echo "adattatore Metal: nel disco $(echo "$ad" | cut -c1-16), della chiavetta $(echo "$adn" | cut -c1-16)"
else echo "adattatore Metal: non c'è (macOS installato senza Metal): si correggono solo i programmi di Meteo"; fi
ad_ok() { [ -z "$ad" ] || [ "$ad" = "$adn" ]; }
metti_ad() {  # metti_ad FILE: nel disco, riletto
	cp "$1" "$T/ad-da-scrivere"
	am "$dove" --volume M27 put $AD --from $t/ad-da-scrivere --mode 755 --owner 0:0 >/dev/null 2>&1 || return 1
	am "$dove" --volume M27 get $AD --out $t/ad-riletto >/dev/null 2>&1 && cmp -s "$T/ad-riletto" "$1"
}
ad_testo() { if [ -z "$ad" ]; then echo "adattatore Metal: non c'è"; elif ad_ok; then echo "adattatore Metal: quello della chiavetta"; else echo "adattatore Metal: un altro"; fi; }
lista_ok() { python3 -I "$QUI/trustcache.py" contiene "$T/xkc.bin" $M/trustcache.bin >/dev/null 2>&1; }
case $cosa in
stato)
	echo "$(ad_testo)"
	if [ "$n" = "$tot" ] && lista_ok; then ok "La correzione di Meteo c'è ($n programmi su $tot, lista di fiducia aggiornata)."; fi
	[ "$n" = 0 ] && ok "La correzione di Meteo non c'è (0 programmi su $tot)."
	ok "La correzione di Meteo c'è solo in parte ($n programmi su $tot; lista di fiducia $(lista_ok && echo aggiornata || echo vecchia)): rilancia ripara-meteo." ;;
applica)
	[ "$n" = "$tot" ] && lista_ok && ad_ok && ok "Fatto (c'era già): riavvia macOS."
	# quello di prima, una volta sola: i programmi e il caricatore
	if [ ! -f "$B/xkc.bin" ]; then
		i=0; echo "$PROGRAMMI" | while read -r f; do i=$((i + 1)); cp "$T/adesso/$i" "$B/$i.nuovo" && mv "$B/$i.nuovo" "$B/$i"; done
		{ [ -z "$ad" ] || { cp "$T/ad-adesso" "$B/ad.nuovo" && mv "$B/ad.nuovo" "$B/adattatore.dylib"; }; } &&
			cp "$T/xkc.bin" "$B/xkc.nuovo" && mv "$B/xkc.nuovo" "$B/xkc.bin" || no "non riesco a salvare quello di prima nella chiavetta."
	fi
	ad_ok || metti_ad "$ADN" || no "la scrittura dell'adattatore Metal non è riuscita. Rilancia lo stesso comando; se non va: ripara-meteo ripristina"
	# prima la lista di fiducia (vale anche per i programmi di prima), poi i programmi
	if ! lista_ok; then
		python3 -I "$QUI/trustcache.py" unisci "$T/xkc.bin" $M/trustcache.bin "$T/lista-nuova" || no "la lista di fiducia nuova non si fa."
		cp "$T/xkc.bin" "$T/xkc-nuovo"
		dentro /work/metal/anathema-media trust-cache-info $t/lista-nuova >/dev/null 2>&1 &&
			dentro /work/metal/anathema-media trust-cache-embed $t/xkc-nuovo $t/lista-nuova >/dev/null 2>&1 &&
			python3 -I "$QUI/trustcache.py" contiene "$T/xkc-nuovo" $M/trustcache.bin >/dev/null || no "la lista di fiducia nuova non passa i controlli di anathema-media."
		metti_xkc "$T/xkc-nuovo" || no "la scrittura del caricatore non è riuscita. Rilancia lo stesso comando; se non va: ripara-meteo ripristina"
		cp "$T/xkc-nuovo" "$T/xkc.bin"
	fi
	scrivi "$T/nuovo" || no "la scrittura dei programmi non è riuscita. Rilancia lo stesso comando; se non va: ripara-meteo ripristina"
	ok "Fatto: $tot programmi di Meteo corretti, lista di fiducia aggiornata, $(ad_testo). Riavvia macOS." ;;
ripristina)
	[ -f "$B/xkc.bin" ] || no "non c'è niente di prima salvato su questa chiavetta per questo disco."
	if ! uguali "$B"; then scrivi "$B" || no "la scrittura dei programmi non è riuscita."; fi
	cmp -s "$T/xkc.bin" "$B/xkc.bin" || metti_xkc "$B/xkc.bin" || no "la scrittura del caricatore non è riuscita."
	[ -z "$ad" ] || [ ! -f "$B/adattatore.dylib" ] || cmp -s "$T/ad-adesso" "$B/adattatore.dylib" || metti_ad "$B/adattatore.dylib" || no "la scrittura dell'adattatore Metal non è riuscita."
	ok "Fatto: rimesso com'era prima. Riavvia macOS." ;;
esac
exit 0
