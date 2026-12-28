# A39 (sessione A): il QEMU 11.1.4 di Anthem (lo stesso di E3 e A34: destinal/anthem-qemu, commit fissato come in
# tools/ricerca-latitude/e3/Dockerfile), che ha i modelli delle schede di rete da PC fisso (rtl8168 = Realtek RTL8111,
# ar8171 = Killer E2400) e il controller HDA con l'ID scelto (intel-hda,device-id=0xa2f0 = chipset serie 200), con in
# più la finta grafica Intel, il codec HDMI e il codec Realtek finti di tools/simulatore-igpu (applica.sh, invariati).
# Serve a provare il PC di un amico (Z270, HD 530, RTL8111, ALC887) in un solo simulatore. Licenza di QEMU e delle
# modifiche: GPL-2.0-or-later. Si costruisce nella run, niente binari nel repository. Dalla cartella tools/:
#   docker build -t hml-qemu-igd -f tools/ricerca-desktop/a39/Dockerfile tools
FROM alpine:3.25
ARG QEMU_COMMIT=caafa7ff3c629266111725aa2bc30bacce69ab1c
RUN apk add --no-cache build-base python3 meson samurai pkgconf git bash perl flex bison linux-headers \
        glib-dev pixman-dev zlib-dev libslirp-dev ovmf qemu-img
RUN git init -q /qemu && cd /qemu && git fetch -q --depth 1 https://github.com/destinal/anthem-qemu.git "$QEMU_COMMIT" \
    && git checkout -q FETCH_HEAD && test "$(git rev-parse HEAD)" = "$QEMU_COMMIT"
COPY simulatore-igpu/hml-igd.c simulatore-igpu/hml-igd-kbl.h simulatore-igpu/hml-igd-audio.h simulatore-igpu/hml-hda.c \
     simulatore-igpu/hml-hda-realtek.c simulatore-igpu/applica.sh simulatore-igpu/iwl-9000-itlwm.sh \
     simulatore-igpu/iwl-9000-itlwm.patch /igd/
# F27b, solo con --build-arg HML_IWL_ITLWM=1 (rete=wifi9560 di prova-igpu-macos): la Wi-Fi 9000 finta come il firmware
# vero in due cose che contano per itlwm (iwm di OpenBSD): comandi nel gruppo 0, calibrazione non istantanea
ARG HML_IWL_ITLWM=0
RUN if [ "$HML_IWL_ITLWM" = 1 ]; then sh /igd/iwl-9000-itlwm.sh /qemu; fi
RUN sh /igd/applica.sh /qemu && mkdir /qemu/b && cd /qemu/b \
    && ../configure --target-list=x86_64-softmmu --prefix=/usr/local --disable-docs --disable-werror \
       --enable-kvm --enable-slirp >/dev/null \
    && ninja -j"$(nproc)" install >/dev/null \
    && for d in hml-igd hml-hda-hdmi hml-hda-realtek rtl8168 ar8171 intel-hda pcie-root-port; do \
         /usr/local/bin/qemu-system-x86_64 -device help 2>&1 | grep -q "name \"$d\"" || { echo "manca $d"; exit 1; }; done \
    && /usr/local/bin/qemu-system-x86_64 -device intel-hda,help 2>&1 | grep -q device-id \
    && rm -rf /qemu
ENV PATH=/usr/local/bin:$PATH
