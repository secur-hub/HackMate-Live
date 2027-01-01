# QEMU 11.1.4 di destinal/anthem-qemu (ramo anthem/v11.1.4, GPL-2.0-or-later, fissato al commit qui sotto): la QEMU
# ufficiale 11.1.4 (la stessa di Alpine 3.25 con cui macOS 27 parte nelle altre prove) più i dispositivi da portatile
# usati da Anathema per provare i suoi driver: intel-lpss-i2c (8086:9d60, Sunrise Point-LP I2C0, come il Latitude
# 5285) e i2c-hid-touchpad (touchpad HID su I2C, ACPI QEMU0050 / PNP0C50). Niente di questo va nel repository: si
# scarica e si compila nella prova.
#   docker build -t hml-qemu-e5 tools/ricerca-latitude/e5/qemu
FROM alpine:3.25
ARG ANTHEM_QEMU=caafa7ff3c629266111725aa2bc30bacce69ab1c
RUN apk add --no-cache build-base python3 meson samurai pkgconf git bash perl flex bison linux-headers \
        glib-dev pixman-dev zlib-dev libslirp-dev ovmf qemu-img
RUN git init -q /qemu && cd /qemu && git remote add origin https://github.com/destinal/anthem-qemu \
    && git fetch -q --depth 1 origin "$ANTHEM_QEMU" && git -c advice.detachedHead=false checkout -q FETCH_HEAD \
    && mkdir b && cd b \
    && ../configure --target-list=x86_64-softmmu --prefix=/usr/local --disable-docs --disable-werror \
       --enable-kvm --enable-slirp >/dev/null \
    && ninja -j"$(nproc)" install >/dev/null \
    && /usr/local/bin/qemu-system-x86_64 -device help 2>&1 | grep -E 'intel-lpss-i2c|i2c-hid-touchpad' \
    && rm -rf /qemu
ENV PATH=/usr/local/bin:$PATH
