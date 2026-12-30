#!/bin/bash
# Un avvio nel simulatore (finta HD 530, un monitor) del disco scritto dalla chiavetta del PC, Metal compreso, con uno dei due
# xkc-try.bin. Dice solo «si avvia, nessun panic»: la scheda finta non disegna e non ha due monitor. Niente da Apple.
#   $1 = xkc-try.bin, oppure «pc»: la collezione del PC com'è, come termine di paragone. HML_CONFRONTO=1: un panic si conta e
#   non è un errore. MINUTI, ANATHEMA_REV, HML_HDMI, HML_RETE, HML_AUDIO; già fatti apri-chiavetta.sh e l'immagine docker hml-qemu-igd
set -euo pipefail
PROVA=${1:?serve xkc-try.bin}; Q=$(cd "$(dirname "$0")" && pwd); E=/work/disco.raw@@20480
export MTOOLS_SKIP_CHECK=1
no() { echo "::error::$*"; exit 1; }
sudo docker run --rm --privileged --network none -v /dev:/dev -v /work:/work -e ANATHEMA_REV="$ANATHEMA_REV" -e HML_HDMI="$HML_HDMI" -e HML_RETE="$HML_RETE" -e HML_AUDIO="$HML_AUDIO" alpine:3.25 sh -c '
	set -e
	A=/work/ch/alpine; M=$A/work/m27; cp -R /work/hml "$A/hml"
	mount --rbind /dev "$A/dev"; mount -t proc proc "$A/proc"
	fase() { chroot "$A" /usr/bin/env "$@" > /work/fase.txt 2>&1 || { tail -40 /work/fase.txt; exit 1; }; tail -2 /work/fase.txt; }
	fase HML_MODELLO=skl HML_IGPU=59120000 HML_HDMI=$HML_HDMI HML_MEMORIA= HML_RETE=$HML_RETE HML_AUDIO=$HML_AUDIO HML_METAL=1 bash /hml/costruisci-in-alpine.sh intel
	grep "caricatore già pronto" "$A/work/logs/intel-driver.log"; grep -x metal=1 "$M/intel.txt"
	truncate -s 48G /work/disco.raw; L=$(losetup -f); losetup "$L" /work/disco.raw
	trap "losetup -d $L" EXIT
	fase bash /hml/costruisci-in-alpine.sh scrivi "$L"
	umount "$A/proc"; umount -l "$A/dev"'
sudo chmod a+rw /work/disco.raw
bash "$Q/chiudi-chiavetta.sh"
# il disco com'è sul PC: la collezione corretta, poi la prova accanto
python3 -I /work/attesa_grafica.py immagine correggi "$E"
stabile=$(mcopy -n -i "$E" ::/anathema/xkc.bin - | sha256sum | cut -d' ' -f1); 
if [ "$PROVA" = pc ]; then PROVA=/work/pc.bin; NORMALE=1; mcopy -n -i "$E" ::/anathema/xkc.bin $PROVA; else NORMALE=0; fi
prova=$(sha256sum < "$PROVA" | cut -d' ' -f1)
[ -z "${XKC_ATTESO:-}" ] || [[ $stabile = "$XKC_ATTESO"* ]] || no "il disco scritto non ha la collezione del PC"
mcopy -o -i "$E" "$PROVA" ::/anathema/xkc-try.bin
cd /work
sudo docker run --rm -v /work:/work hml-qemu-igd cp /usr/share/OVMF/OVMF_VARS.fd /work/vars.fd
t0=$(date +%s)
( while sleep 60; do
	echo "[$(date -u +%H:%M)] seriale $(sudo wc -l < /work/serial.log 2>/dev/null || echo 0) righe; $(sudo grep -a 'monitor: formato' /work/igd.log 2>/dev/null | tail -1 | cut -c10-190)"
	echo "screendump /work/igd.ppm igd" | sudo socat - UNIX-CONNECT:/work/mon.sock >/dev/null 2>&1 || true
done ) & guarda=$!
sudo docker run --rm --privileged --network none --device /dev/kvm -v /work:/work -w /work hml-qemu-igd \
	timeout $((MINUTI * 60)) qemu-system-x86_64 -machine q35,accel=kvm,smm=on -cpu EPYC-Rome,kvm=on -display none -no-reboot \
	-global driver=cfi.pflash01,property=secure,value=on \
	-drive if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE.fd -drive if=pflash,format=raw,file=vars.fd \
	-device "hml-igd,id=igd,addr=02.0,modello=skl,monitor=C,romfile=/work/hml-gop.rom" \
	-monitor unix:/work/mon.sock,server,nowait -device qemu-xhci,id=xhci \
	-m 8G -smp 1 -vga none -serial file:/work/serial.log -nic none \
	-device usb-kbd,bus=xhci.0,port=3 -device usb-mouse,bus=xhci.0,port=4 \
	-drive file=disco.raw,format=raw,if=none,id=usb -device usb-storage,bus=xhci.0,port=1,drive=usb,bootindex=0 \
	2> /work/igd.log || true
kill $guarda 2>/dev/null || true
durata=$(($(date +%s) - t0)); sudo chmod a+r serial.log igd.log; rm -f igd.ppm
bad=0
dice() { local r=NO; if eval "$2"; then r=SI; else bad=1; fi; echo "AVVIO: $1: $r"; }
mcopy -o -n -i "$E" ::/anathema/boot.log /work/boot.log 2>/dev/null || : > /work/boot.log      # resta sul runner
echo "acceso $((durata / 60)) min $((durata % 60)) s, seriale $(wc -l < serial.log) righe"
dice "il caricatore ha usato la prova, una volta" 'grep -aq "TEST BOOT: .*xkc-try.bin .* used once" boot.log'
dice "xkc-try.bin non c'è più, xkc-tried.bin è la prova" '! mdir -b -i "$E" ::/anathema/xkc-try.bin >/dev/null 2>&1 && [ "$(mcopy -n -i "$E" ::/anathema/xkc-tried.bin - | sha256sum | cut -d" " -f1)" = "$prova" ]'
dice "xkc.bin non è cambiata" '[ "$(mcopy -n -i "$E" ::/anathema/xkc.bin - | sha256sum | cut -d" " -f1)" = "$stabile" ]'
if [ $NORMALE = 1 ]; then dice "AAPL,GfxYTile non c'è" '! grep -aq "AAPL,GfxYTile = 1" serial.log'
else dice "HMLGraficaIntel ha messo AAPL,GfxYTile" 'grep -aq "HMLGraficaIntel: AAPL,GfxYTile = 1" serial.log'; fi
dice "WindowServer è partito" 'grep -aq WindowServer serial.log'
dice "nessun panic" '! grep -aqE "panic\(cpu" serial.log'
dice "acceso fino alla fine" '[ $durata -ge $((MINUTI * 60 - 5)) ]'
echo "panic: $(grep -aE "panic\(cpu" serial.log | cut -c1-160 | head -1)"
echo "lavoro della scheda finta: $(grep -a "disegni saltati" igd.log | tail -1 | grep -o "disegni saltati.*" | cut -c1-160)"
grep -a "troppi comandi" igd.log | sort | uniq -c | head -3 || true
echo "formato dell'immagine (0xc4... = Y): $(grep -ao 'monitor: formato PLANE_CTL 0x[0-9a-f]*' igd.log | awk '{print $NF}' | uniq | tr '\n' ' ')"
grep -a HMLGraficaIntel serial.log | cut -c1-200 | awk '!s[$0]++' | head -12
[ "${HML_CONFRONTO:-0}" != 1 ] || exit 0
[ $bad = 0 ] || { echo "== errori"; grep -aiE "panic|backtrace|assert" serial.log | cut -c1-220 | head -40; echo "== ultime righe"; tail -n 40 serial.log | grep -aviE "serial.?number|uuid" | cut -c1-220; no "avvio non riuscito"; }
