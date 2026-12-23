#!/usr/bin/env python3
"""ROM d'espansione minima per la finta Navi 21 (hml-amd), scritta da zero: NON è un VBIOS AMD e non contiene codice (solo un «retf» dove
un BIOS vecchio la chiamerebbe).

Ha solo le strutture che un driver legge per riconoscere un VBIOS ATOM (come amdgpu di Linux: amdgpu_bios.c e
atom.c): firma 0x55AA, struttura PCIR con 1002:73BF, la stringa « 761295520» a 0x30, l'intestazione ATOM («ATOM») e le
due tabelle principali (comandi e dati) con tutte le voci a 0, cioè «tabella assente». Serve a vedere cosa cerca il
driver nel VBIOS dopo averlo trovato. Uso: crea-rom.py USCITA.rom [DEVICE_ID_ESADECIMALE]
"""
import struct
import sys

SIZE = 64 * 1024
HDR = 0x200          # intestazione ATOM
PCIR = 0x180
MCMD = 0x300         # tabella principale dei comandi
MDATA = 0x400        # tabella principale dei dati


def main():
    out = sys.argv[1]
    dev = int(sys.argv[2], 16) if len(sys.argv) > 2 else 0x73BF
    rom = bytearray(SIZE)
    rom[0:2] = b"\x55\xaa"
    rom[2] = SIZE // 512
    rom[3] = 0xCB                                         # punto d'ingresso per un BIOS vecchio: solo «retf»
    struct.pack_into("<H", rom, 0x18, PCIR)
    rom[0x30:0x3A] = b" 761295520"                       # firma AMD che amdgpu cerca a 0x30
    struct.pack_into("<H", rom, 0x48, HDR)               # puntatore all'intestazione ATOM
    rom[0x50:0x60] = b"HML-AMD-FINTA\x00\x00\x00"          # nome della parte (atom_rom_header ... part number)
    # PCIR 3.0: fornitore, dispositivo, classe VGA, immagine x86 (tipo 0) unica e ultima
    struct.pack_into("<4sHHHHB3sHHBBH", rom, PCIR, b"PCIR", 0x1002, dev, 0, 0x18, 3, b"\x00\x00\x03",
                     SIZE // 512, 0x0001, 0, 0x80, 0)
    # atom_rom_header_v2_2: intestazione comune, «ATOM», 13 campi a 16 bit, riservati
    fields = [0] * 13
    fields[8] = 0x1DA2                                    # subsystem_vendor_id (Sapphire, come hml-amd)
    fields[9] = 0xE438                                    # subsystem_id
    fields[10] = PCIR                                     # pci_info_offset
    fields[11] = MCMD                                     # masterhwfunction_offset
    fields[12] = MDATA                                    # masterdatatable_offset
    hdr = struct.pack("<HBB4s13HHI", 0, 2, 2, b"ATOM", *fields, 0, 0)
    hdr = struct.pack("<H", len(hdr)) + hdr[2:]
    rom[HDR:HDR + len(hdr)] = hdr
    # tabelle principali: intestazione comune e voci a 0 (nessuna tabella)
    struct.pack_into("<HBB", rom, MCMD, 4 + 2 * 81, 2, 1)
    struct.pack_into("<HBB", rom, MDATA, 4 + 2 * 37, 2, 1)
    rom[SIZE - 1] = (-sum(rom[:SIZE - 1])) & 0xFF         # somma di controllo dell'immagine
    open(out, "wb").write(rom)
    print("ROM minima %s: %d byte, 1002:%04X, ATOM a %#x, tabelle vuote" % (out, SIZE, dev, HDR))


if __name__ == "__main__":
    main()
