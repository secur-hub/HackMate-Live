#!/bin/bash
# disco.sh REV CARTELLA_SCRIPT MODO: /work/mac.raw scritto dalla live (quella della CARTELLA_SCRIPT) con la copia in /work/m27,
# più l'accesso automatico e il servizio di prova di tools/ricerca-desktop/base-nuova/prova.sh. Solo per il simulatore.
set -euo pipefail
Q=$(cd "$(dirname "$0")/../ricerca-desktop" && pwd); H=/work/servizio
truncate -s 64G /work/mac.raw; D=$(sudo losetup --find --show /work/mac.raw)
sudo docker run --rm --privileged -v /dev:/dev -v /work:/work -v "$2:/hml:ro" -e ANATHEMA_REV="$1" -e HML_CPUS=tutti -e HML_VERSIONE="${VERSIONE:-1.12}" alpine:3.25 \
	sh -c 'apk add -q --no-cache bash >/dev/null && exec bash /hml/costruisci-in-alpine.sh scrivi "$0"' "$D" > /work/scrivi.txt 2>&1 || { tail -40 /work/scrivi.txt; exit 1; }
tail -4 /work/scrivi.txt; sync; sudo losetup -d "$D"
am() { sudo docker run --rm -v /work:/work alpine:3.25 /work/strumenti/bin/anathema-media apfs-edit /work/mac.raw@p2 --volume M27 "$@"; }
mkdir -p $H; echo "$3" > $H/modo; cp "$Q/base-nuova/prova.sh" "$Q/b85/org.hackmate.b85.plist" $H/; cp "${SERVIZIO:-/dev/null}" $H/dentro.sh
L=/Library/Preferences/com.apple.loginwindow.plist; v=-
am get $L --out $H/vecchio.plist >/dev/null 2>&1 && v=$H/vecchio.plist
sudo python3 -I "$Q/b85/accesso.py" /work/m27/credentials $v $H/kc $H/nuovo.plist
u=(); am stat /usr/local >/dev/null 2>&1 || u=(mkdir /usr/local --mode 755 --owner 0:0)
P=(); [ "$3" != dentro ] || P=(put /usr/local/hml-b85/dentro.sh --from $H/dentro.sh --mode 755 --owner 0:0)
am "${u[@]}" put /etc/kcpassword --from $H/kc --mode 600 --owner 0:0 put $L --from $H/nuovo.plist --mode 644 --owner 0:0 \
	mkdir /usr/local/hml-b85 --mode 755 --owner 0:0 put /usr/local/hml-b85/prova.sh --from $H/prova.sh --mode 755 --owner 0:0 \
	put /usr/local/hml-b85/modo --from $H/modo --mode 644 --owner 0:0 "${P[@]}" \
	put /Library/LaunchDaemons/org.hackmate.b85.plist --from $H/org.hackmate.b85.plist --mode 644 --owner 0:0 | tail -2
sudo rm -rf $H /work/m27; df -h /work | tail -1
