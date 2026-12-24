#!/bin/sh
# Prova di salva-vbios.sh senza il PC vero: un /sys finto con due schede AMD finte e una ROM scritta da zero
# (solo intestazioni: 0x55AA, PCIR, «ATOM», un numero di parte inventato; nessun byte di una VBIOS vera).
#   scheda 0000:01:00.0  1002:67DF rev E7 (come una RX 580): file rom leggibile
#   scheda 0000:02:00.0  1002:67DF rev EF (come una RX 570): senza file rom, la VBIOS solo nella tabella VFCT finta
#   scheda 0000:03:00.0  1002:6FDF rev EF (come una 2048SP): rom con somma sbagliata, copia di amdgpu in debugfs
# Controlla: file cifrati, che si riaprono uguali con la chiave, nessun file in chiaro rimasto in /dev/shm,
# rifiuto di una chiave corta. Uso: prova-finta.sh (serve python3 e openssl).
set -eu
QUI=$(cd "$(dirname "$0")" && pwd)
W=$(mktemp -d)
trap 'rm -rf "$W"' EXIT

python3 -I - "$W" <<'PY'
import os, struct, sys
W = sys.argv[1]

def rom(dev, rev_ok=True, somma_giusta=True):
    leg = bytearray(0x76 * 512)                    # prima immagine, x86 (60416 byte)
    leg[0:3] = b"\x55\xaa\x76"
    leg[3] = 0xCB                                  # retf: nessun codice
    struct.pack_into("<H", leg, 0x18, 0x180)       # puntatore alla PCIR
    struct.pack_into("<H", leg, 0x48, 0x200)       # puntatore all'intestazione ATOM
    leg[0x30:0x3A] = b" 761295520"
    leg[0x80:0x8F] = b"113-FINTO-A33\x00\x00"
    p = 0x180
    leg[p:p + 4] = b"PCIR"
    struct.pack_into("<HHHHBBBBHHBB", leg, p + 4, 0x1002, dev, 0, 0x18, 0, 0, 0, 3, 0x76, 1, 0, 0)
    leg[0x204:0x208] = b"ATOM"
    leg[-1] = (-sum(leg[:-1])) & 0xFF
    if not somma_giusta:
        leg[-1] ^= 0x5A
    efi = bytearray(0x40 * 512)                    # seconda immagine, EFI, ultima
    efi[0:2] = b"\x55\xaa"
    struct.pack_into("<H", efi, 0x18, 0x40)
    efi[0x40:0x44] = b"PCIR"
    struct.pack_into("<HHHHBBBBHHBB", efi, 0x44, 0x1002, dev, 0, 0x18, 0, 0, 0, 3, 0x40, 1, 3, 0x80)
    r = bytes(leg + efi)
    return r + b"\xff" * (0x20000 - len(r))        # 128 KB, come il BAR della ROM di una RX 580

def scheda(bdf, dev, rev, ssv, ssd, r=None):
    d = os.path.join(W, "sys/bus/pci/devices", bdf)
    os.makedirs(d)
    for n, v in (("vendor", "0x1002"), ("device", "0x%04x" % dev), ("class", "0x030000"), ("revision", "0x%02x" % rev),
                 ("subsystem_vendor", "0x%04x" % ssv), ("subsystem_device", "0x%04x" % ssd)):
        open(os.path.join(d, n), "w").write(v + "\n")
    if r is not None:
        open(os.path.join(d, "rom"), "wb").write(r)

scheda("0000:01:00.0", 0x67DF, 0xE7, 0x1DA2, 0xE366, rom(0x67DF))
scheda("0000:02:00.0", 0x67DF, 0xEF, 0x1458, 0x22FC)
scheda("0000:03:00.0", 0x6FDF, 0xEF, 0x1682, 0x9570, rom(0x6FDF, somma_giusta=False))
# un dispositivo non AMD, da saltare
os.makedirs(os.path.join(W, "sys/bus/pci/devices/0000:00:02.0"))
for n, v in (("vendor", "0x8086"), ("device", "0x1912"), ("class", "0x030000")):
    open(os.path.join(W, "sys/bus/pci/devices/0000:00:02.0", n), "w").write(v + "\n")
# VFCT finta: intestazione ACPI (36) + UUID (16) + offset + lib1 + riservati, poi un'immagine per 02:00.0
img = rom(0x67DF)[:0x76 * 512 + 0x40 * 512]
h = struct.pack("<IIIHHHHII", 2, 0, 0, 0x1002, 0x67DF, 0x1458, 0x22FC, 0xEF, len(img))
corpo = bytearray(0x4C) + h + img
corpo[0:4] = b"VFCT"
struct.pack_into("<I", corpo, 4, len(corpo))
struct.pack_into("<I", corpo, 0x34, 0x4C)
os.makedirs(os.path.join(W, "sys/firmware/acpi/tables"))
open(os.path.join(W, "sys/firmware/acpi/tables/VFCT"), "wb").write(corpo)
# debugfs finto: copia di amdgpu per 03:00.0 (con la somma giusta)
os.makedirs(os.path.join(W, "dbg/dri/1"))
open(os.path.join(W, "dbg/dri/1/name"), "w").write("amdgpu dev=0000:03:00.0 unique=0000:03:00.0\n")
open(os.path.join(W, "dbg/dri/1/amdgpu_vbios"), "wb").write(rom(0x6FDF)[:0x76 * 512 + 0x40 * 512])
PY

export HML_SYSFS="$W/sys" HML_DEBUGFS="$W/dbg"
errori=0
controlla() { if eval "$2"; then echo "OK   $1"; else echo "NO   $1"; errori=$((errori + 1)); fi; }

echo "--- chiave corta"
r=0; HML_CHIAVE=corta sh "$QUI/salva-vbios.sh" -o "$W/out" </dev/null >"$W/corta.txt" 2>&1 || r=$?
controlla "chiave corta rifiutata" '[ $r = 2 ] && grep -q "troppo corta" "$W/corta.txt" && [ -z "$(ls "$W/out" 2>/dev/null)" ]'

echo "--- tutte le schede"
prima=$(ls /dev/shm 2>/dev/null | grep -c hml-vbios || true)
HML_CHIAVE=chiave-di-prova-finta-123 sh "$QUI/salva-vbios.sh" -o "$W/out" </dev/null | tee "$W/tutte.txt"
dopo=$(ls /dev/shm 2>/dev/null | grep -c hml-vbios || true)
controlla "tre file cifrati" '[ $(ls "$W/out" | grep -c "^PERSONALE-cifrato-vbios-.*\.rom\.aes$") = 3 ]'
controlla "la Intel 8086:1912 saltata" '! grep -q 1912 "$W/tutte.txt"'
controlla "01:00.0 dal file rom" '[ -f "$W/out/PERSONALE-cifrato-vbios-1002-67df-e7-1da2-e366-rom.rom.aes" ]'
controlla "02:00.0 dalla VFCT" '[ -f "$W/out/PERSONALE-cifrato-vbios-1002-67df-ef-1458-22fc-vfct.rom.aes" ]'
controlla "03:00.0 dal file rom (somma sbagliata ma ATOM)" '[ -f "$W/out/PERSONALE-cifrato-vbios-1002-6fdf-ef-1682-9570-rom.rom.aes" ]'
controlla "verdetto macOS: accettata per 01:00.0" 'grep -q "la accetta" "$W/tutte.txt"'
controlla "verdetto macOS: rifiutata per 03:00.0" 'grep -q "la RIFIUTA" "$W/tutte.txt"'
controlla "numero di parte letto" 'grep -q "113-FINTO-A33" "$W/tutte.txt"'
controlla "nessun file in chiaro rimasto in /dev/shm" '[ "$prima" = "$dopo" ]'
controlla "nessun file in chiaro nella cartella d'uscita" '! grep -rlq "ATOM" "$W/out"'
f="$W/out/PERSONALE-cifrato-vbios-1002-67df-e7-1da2-e366-rom.rom.aes"
a=$(HML_CHIAVE=chiave-di-prova-finta-123 openssl enc -d -aes-256-cbc -pbkdf2 -iter 200000 -pass env:HML_CHIAVE -in "$f" | sha256sum | cut -d' ' -f1)
b=$(sha256sum < "$W/sys/bus/pci/devices/0000:01:00.0/rom" | cut -d' ' -f1)
controlla "si riapre uguale con la chiave" '[ "$a" = "$b" ]'
r=0; HML_CHIAVE=chiave-sbagliata-456789 openssl enc -d -aes-256-cbc -pbkdf2 -iter 200000 -pass env:HML_CHIAVE -in "$f" -out /dev/null 2>/dev/null || r=$?
controlla "con la chiave sbagliata non si apre" '[ $r != 0 ]'

echo "--- solo debugfs, una scheda"
rm -rf "$W/out2"
HML_CHIAVE=chiave-di-prova-finta-123 sh "$QUI/salva-vbios.sh" -o "$W/out2" -f debugfs 0000:03:00.0 </dev/null | tee "$W/dbg.txt"
controlla "03:00.0 da debugfs, accettata" '[ -f "$W/out2/PERSONALE-cifrato-vbios-1002-6fdf-ef-1682-9570-debugfs.rom.aes" ] && grep -q "la accetta" "$W/dbg.txt"'
controlla "avviso sulla 6FDF assente (VBIOS e scheda uguali)" '! grep -q ATTENZIONE "$W/dbg.txt"'

echo "--- errori: $errori"
[ "$errori" = 0 ]
