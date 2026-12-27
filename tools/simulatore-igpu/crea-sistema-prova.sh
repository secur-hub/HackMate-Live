#!/bin/sh
# Il piccolo sistema Linux per tarare il simulatore: il kernel lts di Alpine, busybox e i moduli del driver i915.
#   crea-sistema-prova.sh CARTELLA        (servono curl, kmod (depmod, modprobe), cpio, gzip e un busybox statico; con gcc e le
#                                         intestazioni del kernel ci mette anche prove/gpu-prova.c)
# Scrive CARTELLA/vmlinuz e CARTELLA/initramfs-prova.gz.
# HML_AUDIO=1: anche l'audio (snd_hda_intel e il codec HDMI Intel) e prove/audio-prova.c, per hml-igd con audio=on e
#              hml-hda-hdmi; il sistema scrive allora anche «=== prova: audio» (schede, codec, ELD, il tono suonato).
#              Ci sono anche i moduli dei codec Realtek (alc662, alc882; alc269 per l'ALC235 del NUC8): se
#              all'indirizzo 0 c'è un codec Realtek (hml-hda-realtek.c) il tono si suona anche sull'uscita analogica
#              (audio-prova -a).
set -eu
GPU=$(cd "$(dirname "$0")" && pwd)/prove/gpu-prova.c
AUDIO=$(cd "$(dirname "$0")" && pwd)/prove/audio-prova.c
D=${1:?serve una cartella}; mkdir -p "$D"; cd "$D"
R=https://dl-cdn.alpinelinux.org/alpine/v3.25/main/x86_64
curl -fsSL "$R/APKINDEX.tar.gz" | tar xzO APKINDEX > idx
V=$(awk '/^P:linux-lts$/{f=1} f&&/^V:/{print substr($0,3); exit}' idx)
curl -fsSL -o lts.apk "$R/linux-lts-$V.apk"
rm -rf root && mkdir root && tar xzf lts.apk -C root 2>/dev/null || true
K=$(ls root/lib/modules); find "root/lib/modules/$K" -name '*.ko.gz' -exec gunzip -q {} +
depmod -a -b "$PWD/root" "$K"
modprobe -d "$PWD/root" -S "$K" --show-depends i915 | awk '/^insmod/{print $2}' > deps.txt
if [ "${HML_AUDIO:-0}" = 1 ]; then                 # dopo i915: il codec HDMI Intel prima del controller
	for m in snd_hda_codec_intelhdmi snd_hda_codec_hdmi snd_hda_codec_alc662 snd_hda_codec_alc882 snd_hda_codec_alc269 \
		snd_hda_codec_realtek \
		snd_hda_intel; do
		modprobe -d "$PWD/root" -S "$K" --show-depends "$m" 2>/dev/null | awk '/^insmod/{print $2}'
	done | awk '!s[$0]++' | grep -vxF -f deps.txt >> deps.txt || true
	grep -q snd-hda-intel deps.txt || grep -q snd_hda_intel deps.txt || { echo "moduli audio non trovati"; exit 1; }
fi
rm -rf ir && mkdir -p ir/bin ir/mods ir/proc ir/sys ir/dev ir/tmp && cp "$(command -v busybox)" ir/bin/
n=0; for m in $(cat deps.txt); do n=$((n+1)); cp "$m" "ir/mods/$(printf %02d $n)-$(basename "$m")"; done
if command -v gcc >/dev/null && gcc -O2 -static -o ir/bin/gpu-prova "$GPU"; then echo "gpu-prova: inclusa"
else rm -f ir/bin/gpu-prova; echo "gpu-prova: non inclusa (serve gcc con la libc statica)"; fi
if [ "${HML_AUDIO:-0}" = 1 ]; then
	gcc -O2 -static -o ir/bin/audio-prova "$AUDIO" -lm && echo "audio-prova: inclusa" || { echo "audio-prova non compilata"; exit 1; }
fi
cat > ir/init <<'INITEND'
#!/bin/busybox sh
/bin/busybox --install -s /bin
mount -t proc proc /proc; mount -t sysfs sys /sys; mount -t devtmpfs dev /dev; mount -t debugfs dbg /sys/kernel/debug
echo "=== prova: carico i moduli" > /dev/ttyS0
for m in /mods/*.ko; do
	case $m in *i915.ko) insmod $m enable_guc=0 enable_fbc=0 enable_psr=0 ;; *) insmod $m ;; esac || echo "insmod $m fallito" > /dev/ttyS0
done
sleep 40
# prima si raccoglie tutto con il kernel che parla ancora (gli errori provocati da gpu-prova restano nel registro)...
[ -x /bin/gpu-prova ] && timeout 120 gpu-prova > /tmp/gpu 2>&1
[ -x /bin/audio-prova ] && timeout 60 audio-prova > /tmp/audio 2>&1
grep -qs Realtek "/proc/asound/card0/codec#0" && timeout 60 audio-prova -a >> /tmp/audio 2>&1
cat /sys/kernel/debug/dri/*/i915_display_info > /tmp/info 2>&1
# ...poi lo si zittisce mentre si scrive, altrimenti le sue righe si infilano a metà delle nostre
IL=/sys/module/printk/parameters/ignore_loglevel
cat /proc/sys/kernel/printk > /tmp/printk; cat $IL > /tmp/il
echo N > $IL; echo 1 > /proc/sys/kernel/printk; sleep 2
{
	echo
	echo "=== prova: uscite"
	for c in /sys/class/drm/card*-*; do echo "$c $(cat $c/status) $(cat $c/enabled 2>/dev/null) $(head -c 2000 $c/modes | tr '\n' ' ')"; done
	for c in /sys/class/drm/card*-*; do e=$(hexdump -v -e '/1 "%02x"' $c/edid 2>/dev/null); [ -z "$e" ] || echo "edid $c $e"; done
	for b in /sys/class/backlight/*; do [ ! -e $b/brightness ] || echo "retroilluminazione $b $(cat $b/brightness) $(cat $b/max_brightness)"; done
	for g in /sys/class/drm/card*/engine; do [ ! -d $g ] || echo "motori $g $(ls $g | tr '\n' ' ')"; done
	cat /tmp/info
	echo "=== prova: gpu"
	if [ -f /tmp/gpu ]; then cat /tmp/gpu; else echo "gpu-prova non inclusa"; fi
	if [ -x /bin/audio-prova ]; then
		echo "=== prova: audio"
		cat /proc/asound/cards /proc/asound/pcm 2>&1
		for f in /proc/asound/card*/codec#* /proc/asound/card*/eld#*; do [ -e "$f" ] && { echo "--- $f"; cat "$f"; }; done
		cat /tmp/audio 2>&1
	fi
	echo "=== prova: fine"
} > /dev/ttyS0
cat /tmp/il > $IL; cat /tmp/printk > /proc/sys/kernel/printk
# hml_spegni=1 (prova-linux.sh con HML_SOLO=1): di norma QEMU viene spento da fuori; se non succede si riavvia di colpo,
# e con -no-reboot QEMU esce. Non poweroff: i915 spegnerebbe le uscite e l'ultimo stato non sarebbe più quello a regime.
if grep -q hml_spegni=1 /proc/cmdline; then sleep 120; echo b > /proc/sysrq-trigger; sleep 5; reboot -f; fi
while true; do sleep 3600; done
INITEND
chmod +x ir/init
(cd ir && find . | cpio -o -H newc 2>/dev/null | gzip -1) > initramfs-prova.gz
cp root/boot/vmlinuz-lts vmlinuz
echo "pronto: $D/vmlinuz $D/initramfs-prova.gz (kernel $K)"
