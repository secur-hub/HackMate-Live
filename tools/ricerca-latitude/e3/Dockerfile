# E3 (sessione E): QEMU 11.1.4 di Anthem (destinal/anthem-qemu, ramo anthem/v11.1.4, commit fissato come nel build.sh
# di destinal/anthem), con gli adattatori USB finti usb-rtl8153, usb-rtl8156 e usb-ax88179 e la correzione dell'xHCI
# (evento IOC dopo un pacchetto corto) senza la quale i driver di rete USB di macOS si bloccano in ricezione.
# Licenza di QEMU e delle modifiche: GPL-2.0-or-later. Si costruisce nella run, niente binari nel repository.
#   docker build -t hml-qemu-anthem tools/ricerca-latitude/e3
FROM alpine:3.25
ARG QEMU_COMMIT=caafa7ff3c629266111725aa2bc30bacce69ab1c
RUN apk add --no-cache build-base python3 meson samurai pkgconf git bash perl flex bison linux-headers \
        glib-dev pixman-dev zlib-dev libslirp-dev ovmf qemu-img
RUN git init -q /qemu && cd /qemu && git fetch -q --depth 1 https://github.com/destinal/anthem-qemu.git "$QEMU_COMMIT" \
    && git checkout -q FETCH_HEAD && test "$(git rev-parse HEAD)" = "$QEMU_COMMIT" \
    && mkdir /qemu/b && cd /qemu/b \
    && ../configure --target-list=x86_64-softmmu --prefix=/usr/local --disable-docs --disable-werror \
       --enable-kvm --enable-slirp >/dev/null \
    && ninja -j"$(nproc)" install >/dev/null \
    && /usr/local/bin/qemu-system-x86_64 -device help 2>&1 | grep -E 'usb-(rtl8153|rtl8156|ax88179|net)' \
    && rm -rf /qemu
ENV PATH=/usr/local/bin:$PATH
