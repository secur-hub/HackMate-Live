#!/usr/bin/env python3
"""Impacchetta un driver UEFI (PE, sottosistema 11) in una ROM di scheda PCI (come EfiRom di EDK2).
   crea-rom.py DRIVER.efi USCITA.rom [VENDOR DEVICE]"""
import struct, sys

def main():
    efi = open(sys.argv[1], "rb").read()
    out = sys.argv[2]
    vendor = int(sys.argv[3], 16) if len(sys.argv) > 3 else 0x8086
    device = int(sys.argv[4], 16) if len(sys.argv) > 4 else 0x3EA5
    pe = struct.unpack_from("<I", efi, 0x3C)[0]
    machine = struct.unpack_from("<H", efi, pe + 4)[0]
    subsystem = struct.unpack_from("<H", efi, pe + 24 + 68)[0]
    image_off = 0x40                       # intestazione ROM (0x1C) + PCIR (0x18), allineata
    total = image_off + len(efi)
    total = (total + 511) // 512 * 512
    rom = bytearray(total)
    struct.pack_into("<HHIHHH8xHH", rom, 0, 0xAA55, total // 512, 0x0EF1, subsystem, machine, 0, image_off, 0x1C)
    struct.pack_into("<4sHHHHB3sHHBBH", rom, 0x1C, b"PCIR", vendor, device, 0, 0x18, 3,
                     bytes([0x00, 0x00, 0x03]), total // 512, 0, 3, 0x80, 0)
    rom[image_off:image_off + len(efi)] = efi
    size = 1
    while size < len(rom):
        size <<= 1
    rom += b"\xff" * (size - len(rom))     # la BAR della ROM è una potenza di due
    open(out, "wb").write(rom)
    print(f"{out}: {len(rom)} byte, driver {len(efi)} byte, sottosistema {subsystem}, macchina {machine:#x}")

main()
