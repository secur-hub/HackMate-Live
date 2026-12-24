#!/usr/bin/env python3
"""ROM d'espansione minima per la finta Navi 21 (hml-amd), scritta da zero: NON è un VBIOS AMD e non contiene codice (solo un «retf» dove
un BIOS vecchio la chiamerebbe).

Ha solo le strutture che un driver legge per riconoscere un VBIOS ATOM (come amdgpu di Linux: amdgpu_bios.c e
atom.c): firma 0x55AA, struttura PCIR con 1002:73BF, la stringa « 761295520» a 0x30, l'intestazione ATOM («ATOM») e le
due tabelle principali (comandi e dati) con tutte le voci a 0, cioè «tabella assente». Serve a vedere cosa cerca il
driver nel VBIOS dopo averlo trovato. Uso: crea-rom.py USCITA.rom [DEVICE_ID_ESADECIMALE] [--senza-tabelle]

Tabelle di dati inventate (A14, contro «populateMemoryConfig() Invalid Memory Type from VBIOS: 0»), con la forma di
atomfirmware.h di amdgpu (MIT) e valori da RX 6800 XT, nessun byte di un VBIOS vero:
  - firmwareinfo (voce 4), v3.3: frequenze e tensioni d'avvio, mem_module_id 0;
  - umc_info (voce 24), v3.3: vram_type GDDR6 (0x70);
  - vram_info (voce 28), v2.5 con un modulo: memory_type GDDR6 (0x70), 16 canali da 16 bit, 16 GB. Il tipo è scritto sia
    dove lo cerca il modulo v11 (byte 13) sia dove lo cercano v9/v10 (byte 29): non sappiamo quale legge il driver di Apple.

Con --polaris (A31, per la finta RX 580/570, hml-amd modello=polaris; dispositivo predefinito 67DF): ROM nel formato
ATOM «vecchio» di atombios.h (quello di Polaris, non atomfirmware.h): ATOM_ROM_HEADER v1.1 con sottosistema 1DA2:E366,
tabella principale dei comandi con 81 voci e dei dati con 35 voci (ATOM_MASTER_LIST_OF_*), tutte a 0, e le stringhe del
BIOS (numero a 0x2F, puntatore a 0x6E, come le legge atom.c di amdgpu: numero di parte, chip, bus, memoria, poi il nome).
Nessuna tabella di dati: serve a vedere che cosa chiede per primo il parser di AMDSupport. Nessun byte di un VBIOS vero.
"""
import struct
import sys

SIZE = 64 * 1024
HDR = 0x200          # intestazione ATOM
PCIR = 0x180
MCMD = 0x300         # tabella principale dei comandi
MDATA = 0x400        # tabella principale dei dati
FWINFO = 0x800       # firmwareinfo
UMCINFO = 0x900      # umc_info
VRAMINFO = 0xA00     # vram_info
GDDR6 = 0x70         # ATOM_DGPU_VRAM_TYPE_GDDR6


def tabelle(rom):
    """firmwareinfo, umc_info e vram_info inventate, e le loro voci nella tabella principale dei dati."""
    voce = lambda i, off: struct.pack_into("<H", rom, MDATA + 4 + 2 * i, off)
    # atom_firmware_info_v3_3 (80 byte)
    fw = bytearray(80)
    struct.pack_into("<HBB", fw, 0, len(fw), 3, 3)
    struct.pack_into("<IIIIII", fw, 4, 0x00020001, 250000, 200000, 0, 0, 0)   # sclk 2500 MHz, mclk 2000 MHz
    struct.pack_into("<HHHH", fw, 28, 1150, 850, 1350, 1150)               # vddc, vddci, mvddc, vddgfx (mV)
    rom[FWINFO:FWINFO + len(fw)] = fw
    voce(4, FWINFO)
    # atom_umc_info_v3_3: vram_type al byte 26
    umc = bytearray(64)
    struct.pack_into("<HBB", umc, 0, len(umc), 3, 3)
    umc[26] = GDDR6
    struct.pack_into("<I", umc, 28, 1600)                                  # mem_refclk_10khz (16 MHz)
    rom[UMCINFO:UMCINFO + len(umc)] = umc
    voce(24, UMCINFO)
    # atom_vram_info_header_v2_5: 8 campi a 16 bit, vram_module_num, umcip min/max, mc_phy_tile_num, poi i moduli
    mod = bytearray(64)
    struct.pack_into("<IIHH", mod, 0, 16384, 0xFFFF, 1350, len(mod))       # v11: memoria (MB), canali, mV, grandezza
    mod[13], mod[14], mod[15] = GDDR6, 16, 4                               # v11: tipo, canali, larghezza (log2: x16)
    struct.pack_into("<H", mod, 26, len(mod))                              # v9/v10: grandezza del modulo
    mod[29], mod[30], mod[31] = GDDR6, 16, 4                               # v9/v10: tipo, canali, larghezza
    vi = bytearray(24) + mod
    struct.pack_into("<HBB", vi, 0, len(vi), 2, 5)
    vi[20], vi[21], vi[22], vi[23] = 1, 8, 8, 0                            # un modulo; UMC 8
    rom[VRAMINFO:VRAMINFO + len(vi)] = vi
    voce(28, VRAMINFO)


def polaris(out, dev):
    """ROM ATOM per Polaris (atombios.h): intestazione v1.1, tabelle principali vuote, stringhe del BIOS."""
    rom = bytearray(SIZE)
    rom[0:2] = b"\x55\xaa"
    rom[2] = SIZE // 512
    rom[3] = 0xCB                                         # punto d'ingresso per un BIOS vecchio: solo «retf»
    struct.pack_into("<H", rom, 0x18, PCIR)
    rom[0x30:0x3A] = b" 761295520"
    struct.pack_into("<H", rom, 0x48, HDR)
    rom[0x50:0x60] = b"HML-AMD-FINTA\x00\x00\x00"
    # stringhe del BIOS: numero a 0x2F (OFFSET_TO_GET_ATOMBIOS_STRINGS_NUMBER), puntatore a 0x6E (..._STRINGS_START)
    STR = 0x100
    stringhe = [b"113-HMLFINTA-P20", b"POLARIS20", b"PCI_EXPRESS", b"GDDR5"]
    rom[0x2F] = len(stringhe)
    struct.pack_into("<H", rom, 0x6E, STR)
    blob = b"".join(x + b"\x00" for x in stringhe) + b"\r\n" + b"HML FINTA RX 580, NON E UN VBIOS AMD\x00"
    assert STR + len(blob) < PCIR
    rom[STR:STR + len(blob)] = blob
    struct.pack_into("<4sHHHHB3sHHBBH", rom, PCIR, b"PCIR", 0x1002, dev, 0, 0x18, 3, b"\x00\x00\x03",
                     SIZE // 512, 0x0001, 0, 0x80, 0)
    # ATOM_ROM_HEADER (v1.1): intestazione comune, «ATOM», 13 campi a 16 bit, ucExtendedFunctionCode, ucReserved
    fields = [0] * 13
    fields[5] = STR                                       # usBIOS_BootupMessageOffset (le stringhe)
    fields[8] = 0x1DA2                                    # usSubsystemVendorID (Sapphire, come hml-amd)
    fields[9] = 0xE366                                    # usSubsystemID (Nitro+ RX 580, valore d'esempio)
    fields[10] = PCIR                                     # usPCI_InfoOffset
    fields[11] = MCMD                                     # usMasterCommandTableOffset
    fields[12] = MDATA                                    # usMasterDataTableOffset
    hdr = struct.pack("<HBB4s13HBB", 0, 1, 1, b"ATOM", *fields, 0, 0)
    hdr = struct.pack("<H", len(hdr)) + hdr[2:]
    rom[HDR:HDR + len(hdr)] = hdr
    struct.pack_into("<HBB", rom, MCMD, 4 + 2 * 81, 1, 1)
    struct.pack_into("<HBB", rom, MDATA, 4 + 2 * 35, 1, 1)
    rom[SIZE - 1] = (-sum(rom[:SIZE - 1])) & 0xFF
    open(out, "wb").write(rom)
    print("ROM minima Polaris %s: %d byte, 1002:%04X, ATOM v1.1 a %#x, tabelle vuote, %d stringhe del BIOS" %
          (out, SIZE, dev, HDR, len(stringhe)))


def main():
    out = sys.argv[1]
    arg = [a for a in sys.argv[2:] if not a.startswith("--")]
    if "--polaris" in sys.argv:
        return polaris(out, int(arg[0], 16) if arg else 0x67DF)
    dev = int(arg[0], 16) if arg else 0x73BF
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
    vuote = "--senza-tabelle" in sys.argv
    if not vuote:
        tabelle(rom)
    rom[SIZE - 1] = (-sum(rom[:SIZE - 1])) & 0xFF         # somma di controllo dell'immagine
    open(out, "wb").write(rom)
    print("ROM minima %s: %d byte, 1002:%04X, ATOM a %#x, %s" % (out, SIZE, dev, HDR,
          "tabelle vuote" if vuote else "firmwareinfo, umc_info e vram_info (GDDR6) inventate"))


if __name__ == "__main__":
    main()
