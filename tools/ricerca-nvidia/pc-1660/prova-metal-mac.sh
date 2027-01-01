#!/bin/sh
# Solo nel simulatore: servizio di launchd che fa da persona al PC nella fase di Metal. Aspetta la Scrivania, trova la chiavetta,
# lancia PROVA-METAL.command come nel foglio e spegne. Sulla seriale; in pubblico escono solo le righe ESITO (simulatore_metal.py).
exec >/dev/console 2>&1
M=/Volumes/HML-PROVA/metal; B=/System/Library/Extensions/AnathemaMetal.bundle
e() { echo "HMLMETAL ESITO $*"; }
r() { while IFS= read -r l; do echo "HMLMETAL   $l"; done; }
i=0; while [ $i -lt 240 ] && ! /usr/bin/pgrep -x Finder >/dev/null; do sleep 10; i=$((i + 1)); done
/usr/bin/pgrep -x Finder >/dev/null && e scrivania SI || e scrivania NO
sleep 60
if /usr/sbin/sysctl -n kern.bootargs | tr ' ' '\n' | grep -qx anametal=1; then
	i=0; while [ $i -lt 30 ] && [ ! -f $M/i ]; do sleep 10; i=$((i + 1)); done
	[ -f $M/i ] && e "chiavetta aperta da macOS SI" || e "chiavetta aperta da macOS NO"
	env METAL_GPU=llvmpipe sh /Volumes/HML-PROVA/PROVA-METAL.command 2>&1 | r
	sh $M/i check | grep -q "all files are right" && e installato SI || e installato NO
	e prove finite SI
else
	# partenza normale: con o senza i file, nessun programma deve avere un dispositivo Metal da qui
	[ -d $B ] && e "file di Metal nel disco SI" || e "file di Metal nel disco NO"
	[ -d /private/var/db/anathema-metal ] && e "elenco di Metal nel disco SI" || e "elenco di Metal nel disco NO"
	/usr/sbin/ioreg -r -c AnathemaMetalNub -d 1 | grep -q MetalPluginName && e "AnathemaMetalNub acceso SI" || e "AnathemaMetalNub acceso NO"
	if [ -f $M/bin/mtldevs ]; then
		u=$(stat -f %Su /dev/console); cp -X $M/bin/mtldevs /private/tmp/md; chmod 755 /private/tmp/md
		launchctl asuser "$(id -u "$u")" sudo -u "$u" env ANATHEMA_METAL=1 /private/tmp/md >/tmp/d.txt 2>&1; r </tmp/d.txt
		grep -q '^MTLCreateSystemDefaultDevice -> nil' /tmp/d.txt && e "nessun Metal nella partenza normale SI" || e "nessun Metal nella partenza normale NO"; fi
fi
w=$(/usr/bin/pgrep -x WindowServer | wc -l | tr -d ' '); [ "$w" -ge 1 ] && e "WindowServer vivo SI" || e "WindowServer vivo NO"
echo "HMLMETAL FINE"; sync; sleep 5; /sbin/shutdown -h now
