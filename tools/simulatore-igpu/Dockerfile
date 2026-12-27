# QEMU 11.1.4 (la versione di Alpine 3.25 con cui macOS 27 parte) con la finta grafica Intel hml-igd.
#   docker build -t hml-qemu-igd tools/simulatore-igpu
FROM alpine:3.25
RUN apk add --no-cache build-base python3 meson samurai pkgconf git bash perl flex bison linux-headers \
        glib-dev pixman-dev zlib-dev libslirp-dev ovmf qemu-img
RUN git clone -q --depth 1 --branch v11.1.4 https://gitlab.com/qemu-project/qemu.git /qemu
COPY hml-igd.c hml-igd-kbl.h hml-igd-3d.h hml-igd-inv.h hml-igd-eu.h hml-igd-sw.h applica.sh /igd/
RUN sh /igd/applica.sh /qemu && mkdir /qemu/b && cd /qemu/b \
    && ../configure --target-list=x86_64-softmmu --prefix=/usr/local --disable-docs --disable-werror \
       --enable-kvm --enable-slirp >/dev/null \
    && ninja -j"$(nproc)" install >/dev/null \
    && /usr/local/bin/qemu-system-x86_64 -device help 2>&1 | grep -q hml-igd \
    && rm -rf /qemu
ENV PATH=/usr/local/bin:$PATH
