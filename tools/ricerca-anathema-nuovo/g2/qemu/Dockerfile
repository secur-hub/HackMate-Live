# G2: come tools/ricerca-latitude/e5/qemu/Dockerfile (QEMU 11.1.4 di destinal/anthem-qemu, GPL-2.0-or-later, stesso
# commit), più tre ritocchi di prova (ritocchi.py): controller I2C Intel in modo ACPI INT3442-INT3447 (acpi-i2c) e un
# controller GPIO di nome INT344B senza driver (amd-gpio). Niente di QEMU va nel repository: si scarica e si compila
# nella prova.
#   docker build -t hml-qemu-g2 tools/ricerca-anathema-nuovo/g2/qemu
FROM alpine:3.25
ARG ANTHEM_QEMU=caafa7ff3c629266111725aa2bc30bacce69ab1c
RUN apk add --no-cache build-base python3 meson samurai pkgconf git bash perl flex bison linux-headers \
        glib-dev pixman-dev zlib-dev libslirp-dev ovmf qemu-img
COPY ritocchi.py /ritocchi.py
RUN git init -q /qemu && cd /qemu && git remote add origin https://github.com/destinal/anthem-qemu \
    && git fetch -q --depth 1 origin "$ANTHEM_QEMU" && git -c advice.detachedHead=false checkout -q FETCH_HEAD \
    && python3 -I /ritocchi.py /qemu \
    && mkdir b && cd b \
    && ../configure --target-list=x86_64-softmmu --prefix=/usr/local --disable-docs --disable-werror \
       --enable-kvm --enable-slirp >/dev/null \
    && ninja -j"$(nproc)" install >/dev/null \
    && /usr/local/bin/qemu-system-x86_64 -device help 2>&1 | grep -E 'intel-lpss-i2c|i2c-hid-touchpad|acpi-i2c|amd-gpio' \
    && rm -rf /qemu
ENV PATH=/usr/local/bin:$PATH
