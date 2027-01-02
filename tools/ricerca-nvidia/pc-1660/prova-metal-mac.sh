#!/bin/sh
# Solo nel simulatore: servizio di launchd che fa da persona al PC nella fase di Metal. Aspetta la Scrivania, chiede la chiavetta,
# lancia PROVA-METAL.command come nel foglio e spegne. Sulla seriale; in pubblico escono solo le righe ESITO (simulatore_metal.py).
exec >/dev/console 2>&1
M=/Volumes/HML-PROVA/metal; B=/System/Library/Extensions/AnathemaMetal.bundle
e() { echo "HMLMETAL ESITO $*"; }
r() { while IFS= read -r l; do echo "HMLMETAL   $l"; done; }
dischi() { /bin/ls /dev | grep -E '^disk[0-9]+(s[0-9]+)?$' | sort; }
chiudi() { /usr/sbin/ioreg -l -w0 -n Root -d 1 2>/dev/null | grep -q '"IOConsoleLocked" = Yes' && echo bloccato || echo aperto; }
# come nel foglio: la chiavetta si infila alla Scrivania; se non compare in 2 minuti, tolta e rimessa in un'altra presa, una volta
infila() {
	dischi >/tmp/hml-prima
	for k in 1 2; do
		echo "HMLMETAL NOTA giro $k, schermo $(chiudi)"; echo "HMLMETAL METTI $k"; sleep 1; echo "HMLMETAL METTI $k"; i=0
		while [ $i -lt 24 ] && [ ! -f $M/i ]; do sleep 5; i=$((i + 1)); done
		n=$(dischi | grep -vxFf /tmp/hml-prima | tr '\n' ' '); echo "HMLMETAL NOTA giro $k, dischi nuovi: ${n:-nessuno}"
		[ ! -f $M/i ] || { e "chiavetta aperta da macOS SI"; return 0; }
		# perché no: la partizione c'è? macOS la riconosce? si apre a mano (sola lettura, per non aiutare la prova)?
		for d in $n; do t=$(/usr/sbin/diskutil info $d 2>/dev/null | grep -cE 'HML-PROVA|MS-DOS|FAT32'); [ "$t" = 0 ] || echo "HMLMETAL NOTA $d: righe di diskutil con il nostro nome o FAT $t"
			[ "$t" = 0 ] || { mkdir -p /tmp/hm; /sbin/mount -t msdos -o rdonly /dev/$d /tmp/hm >/dev/null 2>&1; [ -f /tmp/hm/metal/i ] && echo "HMLMETAL NOTA $d: a mano si apre"; /sbin/umount /tmp/hm >/dev/null 2>&1; }; done
		/usr/bin/log show --last 4m --info --debug --style compact --predicate 'process == "diskarbitrationd"' 2>/dev/null \
			| grep -E 'created disk|removed disk|probed disk|mounted|unable|error|eject|reject|lock' | tail -40 | cut -c1-200 | r
		echo "HMLMETAL TOGLI $k"; sleep 1; echo "HMLMETAL TOGLI $k"; sleep 20
	done
	e "chiavetta aperta da macOS NO"; return 1
}
i=0; while [ $i -lt 240 ] && ! /usr/bin/pgrep -x Finder >/dev/null; do sleep 10; i=$((i + 1)); done
/usr/bin/pgrep -x Finder >/dev/null && e scrivania SI || e scrivania NO
sleep 60
if /usr/sbin/sysctl -n kern.bootargs | tr ' ' '\n' | grep -qx anametal=1; then
	infila
	env METAL_GPU=llvmpipe sh /Volumes/HML-PROVA/PROVA-METAL.command 2>&1 | r
	sh $M/i check | grep -q "all files are right" && e installato SI || e installato NO
	e prove finite SI
else
	# partenza normale: con o senza i file, nessun programma deve avere un dispositivo Metal da qui
	[ -d $B ] && e "file di Metal nel disco SI" || e "file di Metal nel disco NO"
	[ -d /private/var/db/anathema-metal ] && e "elenco di Metal nel disco SI" || e "elenco di Metal nel disco NO"
	/usr/sbin/ioreg -r -c AnathemaMetalNub -d 1 | grep -q MetalPluginName && e "AnathemaMetalNub acceso SI" || e "AnathemaMetalNub acceso NO"
	# il simulatore la dà solo dove serve: con i file di Metal nel disco
	[ ! -d $B ] || infila
	if [ -f $M/bin/mtldevs ]; then
		u=$(stat -f %Su /dev/console); cp -X $M/bin/mtldevs /private/tmp/md; chmod 755 /private/tmp/md
		launchctl asuser "$(id -u "$u")" sudo -u "$u" env ANATHEMA_METAL=1 /private/tmp/md >/tmp/d.txt 2>&1; r </tmp/d.txt
		grep -q '^MTLCreateSystemDefaultDevice -> nil' /tmp/d.txt && e "nessun Metal nella partenza normale SI" || e "nessun Metal nella partenza normale NO"; fi
fi
w=$(/usr/bin/pgrep -x WindowServer | wc -l | tr -d ' '); [ "$w" -ge 1 ] && e "WindowServer vivo SI" || e "WindowServer vivo NO"
echo "HMLMETAL FINE"; sync; sleep 5; /sbin/shutdown -h now
