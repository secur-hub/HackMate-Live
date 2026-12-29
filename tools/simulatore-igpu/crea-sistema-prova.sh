#!/bin/sh
# Il piccolo sistema Linux per tarare il simulatore: il kernel lts di Alpine, busybox e i moduli del driver i915.
#   crea-sistema-prova.sh CARTELLA        (servono curl, kmod (depmod, modprobe), cpio, gzip e un busybox statico)
# Scrive CARTELLA/vmlinuz e CARTELLA/initramfs-prova.gz.
set -eu
D=${1:?serve una cartella}; mkdir -p "$D"; cd "$D"
R=https://dl-cdn.alpinelinux.org/alpine/v3.25/main/x86_64
curl -fsSL "$R/APKINDEX.tar.gz" | tar xzO APKINDEX > idx
V=$(awk '/^P:linux-lts$/{f=1} f&&/^V:/{print substr($0,3); exit}' idx)
curl -fsSL -o lts.apk "$R/linux-lts-$V.apk"
rm -rf root && mkdir root && tar xzf lts.apk -C root 2>/dev/null || true
K=$(ls root/lib/modules); find "root/lib/modules/$K" -name '*.ko.gz' -exec gunzip -q {} +
depmod -a -b "$PWD/root" "$K"
modprobe -d "$PWD/root" -S "$K" --show-depends i915 | awk '/^insmod/{print $2}' > deps.txt
rm -rf ir && mkdir -p ir/bin ir/mods ir/proc ir/sys ir/dev && cp "$(command -v busybox)" ir/bin/
n=0; for m in $(cat deps.txt); do n=$((n+1)); cp "$m" "ir/mods/$(printf %02d $n)-$(basename "$m")"; done
cat > ir/init <<'INITEND'
#!/bin/busybox sh
/bin/busybox --install -s /bin
mount -t proc proc /proc; mount -t sysfs sys /sys; mount -t devtmpfs dev /dev; mount -t debugfs dbg /sys/kernel/debug
echo "=== prova: carico i moduli" > /dev/ttyS0
for m in /mods/*.ko; do
	case $m in *i915.ko) insmod $m enable_guc=0 enable_fbc=0 enable_psr=0 ;; *) insmod $m ;; esac || echo "insmod $m fallito" > /dev/ttyS0
done
sleep 40
echo "=== prova: uscite" > /dev/ttyS0
for c in /sys/class/drm/card*-*; do echo "$c $(cat $c/status) $(cat $c/enabled 2>/dev/null) $(head -c 200 $c/modes | tr '\n' ' ')" > /dev/ttyS0; done
cat /sys/kernel/debug/dri/*/i915_display_info > /dev/ttyS0 2>&1
{ echo "=== prova: fb: $(cat /proc/fb) | $(ls -l /dev/fb0 2>&1) | vt: $(cat /sys/class/vtconsole/*/name | tr '\n' ' ')"
  dmesg | grep -iE 'fbdev|fbcon|frame buffer|Console: switching|i915.*(error|fail)|drm.*Initialized' | sed 's/^/=== prova: /'
  if [ -c /dev/fb0 ]; then dd if=/dev/urandom of=/dev/fb0 bs=64k 2>&1 | sed 's/^/=== prova: dd /'
    echo "=== prova: riletti dal framebuffer: $(dd if=/dev/fb0 bs=64k count=4 2>/dev/null | tr -d '\000' | wc -c) byte non zero su 262144"; fi
} > /dev/ttyS0 2>&1
echo "=== prova: fine" > /dev/ttyS0
while true; do sleep 3600; done
INITEND
chmod +x ir/init
(cd ir && find . | cpio -o -H newc 2>/dev/null | gzip -1) > initramfs-prova.gz
cp root/boot/vmlinuz-lts vmlinuz
echo "pronto: $D/vmlinuz $D/initramfs-prova.gz (kernel $K)"
