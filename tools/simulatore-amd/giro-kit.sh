#!/bin/bash
# Il giro del kit RX570-correzione.command nel simulatore, sopra il disco USB di C per il «PC B85» (rx570-b85.img, uguale a
# quello che ha chi sta al PC): accesso automatico, il kit sulla Scrivania, giro-kit-ospite.sh fa la persona. Avvio normale
# (il kit prepara la prova), avvio di prova con i driver AMD e la correzione (scheda finta 570-vera con la ROM vera,
# monitor sulla seconda HDMI), il guardiano dopo 20 minuti, avvio normale (zip, stato, ripristina). Poi a macOS spento si
# leggono la partizione EFI e lo zip. Lo lancia prova-rx570-kit.yml, come root, da /work, con:
#   usb.raw          il disco di C;  privata/rom  la ROM vera;  kit/RX570-correzione.command;  credenziali/{user,password}
#   anathema-media   per apfs-edit;  VARIANTE (1 o 2), CPU (per QEMU)
# Esce con 0 se il giro è arrivato in fondo; gli esiti sono le righe «GIRO».
set -u
cd /work; export MTOOLS_SKIP_CHECK=1
E=usb.raw@@20480; AM=/work/anathema-media; CPU=${CPU:?}; VARIANTE=${VARIANTE:-1}; mkdir -p giro tmp; : > giro/esiti.txt
mon() { echo "$1" | socat - UNIX-CONNECT:/work/mon.sock >/dev/null 2>&1; }
dico() { echo "GIRO $*" | tee -a giro/esiti.txt; }
se() { local n=$1 t=$2; shift 2; if "$@" >/dev/null 2>&1; then dico "$n: $t SI"; else dico "$n: $t NO"; fi; }
partenze() { grep -ao 'anathema-xboot: start' giro/kit.seriale 2>/dev/null | wc -l; }
volume() { local n; for n in 1 2 3 4 5; do "$AM" apfs-edit "usb.raw@p$n" 2>&1 | grep -a editable | grep -q M27 && { echo "usb.raw@p$n"; return 0; }; done; return 1; }
am() { "$AM" apfs-edit "$DOVE" --volume M27 "$@"; }
metti() { local r=$1 d f ops=() modo
	while IFS= read -r d; do d=${d#"$r"}; [ -n "$d" ] || continue; am stat "$d" >/dev/null 2>&1 || ops+=(mkdir "$d" --mode 755 --owner 0:0); done < <(find "$r" -type d | sort)
	while IFS= read -r f; do modo=644; [ ! -x "$f" ] || modo=755; case $f in */kcpassword) modo=600 ;; esac
		ops+=(put "${f#"$r"}" --from "$f" --mode $modo --owner 0:0); done < <(find "$r" -type f | sort)
	am "${ops[@]}" | tail -2; }

[ -s usb.raw ] && [ -s privata/rom ] && [ -s kit/RX570-correzione.command ] || { echo "::error::mancano disco, ROM o kit"; exit 1; }
DOVE=$(volume) || { echo "::error::nessun volume M27 modificabile"; exit 1; }
U=$(cat credenziali/user); S=$(mcopy -n -i $E ::/anathema/xkc.bin - | sha256sum)
dico "disco: $(mdir -i $E ::/anathema | tail -1 | tr -s ' ')"
H=/work/ospite; rm -rf $H; mkdir -p $H/usr/local/hml-b85 $H/Library/LaunchDaemons $H/Library/Preferences $H/etc
cp /work/giro-kit-ospite.sh $H/usr/local/hml-b85/prova.sh; chmod 755 $H/usr/local/hml-b85/prova.sh
echo "$U" > $H/usr/local/hml-b85/utente; echo "$VARIANTE" > $H/usr/local/hml-b85/variante
cp /work/org.hackmate.b85.plist $H/Library/LaunchDaemons/
L=/Library/Preferences/com.apple.loginwindow.plist; v=-; am get $L --out tmp/vecchio.plist >/dev/null 2>&1 && v=tmp/vecchio.plist
python3 -I /work/accesso.py credenziali $v $H/etc/kcpassword $H$L || exit 1
metti $H || exit 1
# il kit sulla Scrivania dell'utente, suo (uid del suo /Users)
uid=$(am stat "/Users/$U" 2>/dev/null | grep -aoE 'uid[ =:]+[0-9]+' | grep -oE '[0-9]+$' | head -1); uid=${uid:-501}
am stat "/Users/$U/Desktop" >/dev/null 2>&1 || am mkdir "/Users/$U/Desktop" --mode 700 --owner "$uid:20" >/dev/null
am put "/Users/$U/Desktop/RX570-correzione.command" --from kit/RX570-correzione.command --mode 755 --owner "$uid:20" | tail -1
am stat "/Users/$U/Desktop/RX570-correzione.command" >/dev/null 2>&1 || { echo "::error::il kit non è sulla Scrivania"; exit 1; }
docker run --rm -v /work:/work hml-qemu-amd cp /usr/share/OVMF/OVMF_VARS.fd /work/vars.fd

rm -f mon.sock; : > giro/kit.seriale; t0=$(date +%s)
docker run --rm --privileged --device /dev/kvm -e TMPDIR=/work/tmp -v /work:/work -w /work hml-qemu-amd timeout $((110 * 60)) qemu-system-x86_64 \
	-machine q35,accel=kvm,smm=on -cpu "$CPU" -display none -global driver=cfi.pflash01,property=secure,value=on \
	-drive if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE.fd -drive if=pflash,format=raw,file=vars.fd \
	-monitor unix:/work/mon.sock,server,nowait -device qemu-xhci,id=xhci -m 8G -smp 1 -vga std -serial file:/work/giro/kit.seriale -nic none \
	-device usb-kbd,bus=xhci.0,port=3 -device usb-mouse,bus=xhci.0,port=4 \
	-drive file=usb.raw,format=raw,if=none,id=usb -device usb-storage,bus=xhci.0,port=1,drive=usb,bootindex=0 \
	-device "hml-amd,id=amd,addr=05.0,bar64=off,modello=rx570,vbios=/work/privata/rom,rom-privata=on,memsize-mb=8192,sub-vendor=0x1043,sub-id=0x0519,revisione=0xEF,monitor=8,monitor-ddc=4,righe=4000" \
	2> giro/kit.scheda & q=$!
tc=0; while kill -0 $q 2>/dev/null; do
	sleep 10
	if grep -aq 'HMLBN CHIUSO' giro/kit.seriale; then tc=$((tc + 10)); [ $tc -lt 150 ] || mon quit; fi
	[ "$(partenze)" -lt 6 ] || { echo "::error::sei partenze di fila, fermo"; mon quit; sleep 5; }
done
wait $q; chmod a+r giro/*; echo "acceso $(($(date +%s) - t0)) s, partenze $(partenze)"
awk -v b="giro/kit." 'BEGIN{k=0} /anathema-xboot: start/{k++} {print > (b k)}' giro/kit.seriale

se kit "primo avvio normale, scrivania" grep -aq 'HMLBN ESITO scrivania SI' giro/kit.1
se kit "il kit prepara la prova da dentro macOS" grep -aq 'HMLBN kit.*Prova pronta' giro/kit.1
se kit "il secondo avvio è quello di prova" grep -aq 'TEST BOOT: .*xkc-try.bin' giro/kit.2
se kit "nell'avvio di prova la diagnosi parte" grep -aq 'HMLKIT avvio di prova' giro/kit.2
for t in 3 8 15; do se kit "fotografia a $t minuti salvata nella EFI" grep -aq "HMLKIT salvata nella EFI: prova-rx570/1/${t}min" giro/kit.2; done
se kit "il guardiano riavvia" grep -aq 'anathema watchdog' giro/kit.2
se kit "terzo avvio normale, scrivania" sh -c "grep -aq 'HMLBN ESITO scrivania SI' giro/kit.3 && ! grep -aq 'TEST BOOT' giro/kit.3"
se kit "lo zip si fa sulla Scrivania" grep -aq 'HMLBN kit : Fatto: sulla Scrivania' giro/kit.3
se kit "ripristina toglie tutto" grep -aq 'HMLBN ESITO ripristina SI' giro/kit.3
se kit "la collezione stabile non è cambiata" [ "$S" = "$(mcopy -n -i $E ::/anathema/xkc.bin - | sha256sum)" ]
se kit "nessun panic oltre al guardiano" sh -c "! grep -a 'panic(' giro/kit.seriale | grep -av 'anathema watchdog' | grep -q ."
se kit "dopo ripristina nella EFI non resta niente della prova" sh -c "! mdir -b -i $E ::/anathema | grep -qiE 'xkc-try.bin|prova-rx570'"
grep -a 'panic(' giro/kit.seriale | grep -av 'anathema watchdog' | head -3 | cut -c1-240

# lo zip, letto a macOS spento: si guarda che cosa c'è; si mostrano solo righe scelte, dopo il controllo della ROM
rm -rf zip; mkdir zip; am get "/Users/$U/Desktop/RX570-risultati.zip" --out zip/r.zip >/dev/null 2>&1 && (cd zip && unzip -q r.zip); [ -d zip/RX570-risultati ] || { mkdir -p zip/RX570-risultati && (cd zip/RX570-risultati && unzip -q ../r.zip); }
se kit "zip letto" [ -d zip/RX570-risultati ]
R=zip/RX570-risultati; D=$(ls -d $R/efi-prova-rx570/1 2>/dev/null)
echo "== file nello zip"; (cd zip && find RX570-risultati -type f -printf '%s %p\n' | sort -k2 | sed 's/^/   /' | head -80)
for t in 3min 8min 15min; do
	se kit "nello zip: $t con ioreg della scheda, dmesg e schermi" sh -c "[ -s $D/$t/ioreg-scheda.txt ] && [ -s $D/$t/dmesg.txt ] && [ -s $D/$t/schermi.txt ]"
	dico "kit: $t cattura dello schermo: $(stat -c %s $D/$t/schermo.png 2>/dev/null || echo 0) byte ($(head -c 200 $D/$t/schermo-errore.txt 2>/dev/null | tr '\n' ' '))"; done
find zip -type f ! -name '*.png' ! -name '*.zip' -print0 | xargs -0 python3 -I /work/controlla-privata.py privata/rom > tmp/controllo.txt; c=$?
se kit "nei file dello zip nessun pezzo della ROM" [ $c = 0 ]
if [ $c = 0 ]; then
	echo "== VBIOS letta dal driver (8 minuti)"; cat $D/8min/vbios-letta.txt 2>/dev/null | sed 's/^/   /'
	echo "== system_profiler (8 minuti)"; grep -E 'Chipset|Kernel Extension|Metal|Resolution|Display Type|Connection|Online|Main' $D/8min/schermi.txt 2>/dev/null | sed 's/^/   /' | head -20
	echo "== uscite nell'ioreg della scheda (8 minuti)"; grep -aE '\+-o|connector|Connector|display-type|IODisplayConnect|AAPL,boot-display|ATY,|online|DisplayPort|HDMI' $D/8min/ioreg-scheda.txt 2>/dev/null \
		| grep -av 'EDID' | cut -c1-200 | head -80 | sed 's/^/   /'
	echo "== kext AMD caricati (8 minuti)"; grep -aE 'AMD|ATI' $D/8min/kext.txt 2>/dev/null | awk '{print $NF, $(NF-1)}' | cut -c1-120 | head -12 | sed 's/^/   /'
	echo "== kernel (dall'inizio, righe AMD scelte)"; grep -aiE 'VBIOS|bin_image|connector|HDMI|AtiFb|Clamshell|framebuffer|accel|ATOM|PPLIB|CAIL' $D/8min/kernel-amd.txt $D/8min/dmesg.txt 2>/dev/null | cut -c1-220 | awk '!s[substr($0, 30)]++' | head -60 | sed 's/^/   /'
	echo "== kernel-amd: $(wc -c < $D/8min/kernel-amd.txt 2>/dev/null) byte, dmesg: $(wc -c < $D/8min/dmesg.txt 2>/dev/null) byte; errori di log show:"; head -c 300 $D/8min/log-errore.txt 2>/dev/null; echo
	echo "== diagnosi.log"; cat $R/disco-rx570-kit/diagnosi.log 2>/dev/null | sed 's/^/   /'
fi
echo "== scheda finta: uscite accese"; grep -aE 'hml-amd: (monitor|schermo|CRTC|uscita|DIG|HDMI|EDID)' giro/kit.scheda | awk '!s[$0]++' | cut -c1-200 | head -40
grep -ahE 'HMLBN|HMLKIT' giro/kit.[1-9] | grep -v 'ancora acceso' | cut -c1-200 | awk '!s[$0]++' | head -120 | sed 's/^/   /'
rm -rf zip tmp/vecchio.plist
echo "== esiti"; cat giro/esiti.txt
! grep -q ' NO$' giro/esiti.txt || { echo "::error::controlli del giro non superati"; exit 1; }
