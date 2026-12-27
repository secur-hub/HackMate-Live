#!/bin/sh
# Il piccolo sistema Linux per tarare il simulatore: il kernel lts di Alpine, busybox e i moduli del driver i915.
#   crea-sistema-prova.sh CARTELLA        (servono curl, kmod (depmod, modprobe), cpio, gzip e un busybox statico; con gcc e le
#                                         intestazioni del kernel ci mette anche prove/gpu-prova.c)
# Scrive CARTELLA/vmlinuz e CARTELLA/initramfs-prova.gz.
set -eu
GPU=$(cd "$(dirname "$0")" && pwd)/prove/gpu-prova.c
D=${1:?serve una cartella}; mkdir -p "$D"; cd "$D"
R=https://dl-cdn.alpinelinux.org/alpine/v3.25/main/x86_64
curl -fsSL "$R/APKINDEX.tar.gz" | tar xzO APKINDEX > idx
V=$(awk '/^P:linux-lts$/{f=1} f&&/^V:/{print substr($0,3); exit}' idx)
curl -fsSL -o lts.apk "$R/linux-lts-$V.apk"
rm -rf root && mkdir root && tar xzf lts.apk -C root 2>/dev/null || true
K=$(ls root/lib/modules); find "root/lib/modules/$K" -name '*.ko.gz' -exec gunzip -q {} +
depmod -a -b "$PWD/root" "$K"
modprobe -d "$PWD/root" -S "$K" --show-depends i915 | awk '/^insmod/{print $2}' > deps.txt
rm -rf ir && mkdir -p ir/bin ir/mods ir/proc ir/sys ir/dev ir/tmp && cp "$(command -v busybox)" ir/bin/
n=0; for m in $(cat deps.txt); do n=$((n+1)); cp "$m" "ir/mods/$(printf %02d $n)-$(basename "$m")"; done
if command -v gcc >/dev/null && gcc -O2 -static -o ir/bin/gpu-prova "$GPU"; then echo "gpu-prova: inclusa"
else rm -f ir/bin/gpu-prova; echo "gpu-prova: non inclusa (serve gcc con la libc statica)"; fi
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
