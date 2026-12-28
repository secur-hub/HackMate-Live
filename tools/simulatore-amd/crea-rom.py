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
Nessun byte di un VBIOS vero. Con --senza-tabelle le tabelle principali restano vuote (prima prova di A31); senza:
  - tabelle di comando: tutte le 81 voci puntano a tabelle che contengono solo l'istruzione di fine (EOT, 0x5B):
    l'interprete ATOM del driver (AtomBiosProxy) le esegue e torna subito; revisioni come quelle che amdgpu usa su DCE 11
    (SetPixelClock 1.7, DIGxEncoderControl 1.5, UNIPHYTransmitterControl 1.6, SetDCEClock 2.1, ...);
  - FirmwareInfo v2.2 (voce 4): frequenze d'avvio di una RX 580 (1340/2000 MHz), riferimento 27 MHz, PLL;
  - GPIO_I2C_Info (voce 10): una linea DDC1 (registri DC_GPIO_DDC1_* di dce_11_2_d.h);
  - Object_Header v1.3 (voce 22): GPU, un codificatore UNIPHY e un connettore DisplayPort con HPD1, la linea DDC1 e
    l'etichetta DFP1, un percorso di schermo (DFP1). Con --hdmi il connettore è un HDMI tipo A (come il monitor del PC
    da imitare: DDC a mano sui pin, niente canale AUX né link training); con --sottosistema=VVVV:SSSS quello della scheda;
  - GPIO_Pin_LUT (voce 12): il pin dell'HPD1; ASIC_InternalSS_Info v3.1 (voce 26) senza voci.
  - PowerPlayInfo (voce 15): tabella «Tonga» v7.1 minima (stati, sclk, mclk, tensioni, PCIe, limiti), funzione
    powerplay(), con ventola, PowerTune, MM e GPIO (C3). Niente VRAM_Info: vedi STATO § 3.3b (A31).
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


EOT = 0x5B                                                 # ATOM: fine della tabella di comando
# revisioni delle tabelle di comando (indice -> (frev, crev)), come le usa amdgpu su DCE 11; le altre 1.1
# (amd-funzioni.py, run 51589748361: AtiAsicInitInterface_V1 confronta 2, SetDceClock 2 e 1, EncoderControl 5 e 4,
# SelectCrtcSource 2 e 3, SetPixelClock 7, 6 e 5, TransmitterControl 6 e 5)
REV_CMD = {0: (2, 2), 4: (1, 5), 12: (1, 7), 17: (1, 3), 46: (2, 1), 49: (1, 3), 65: (1, 3), 74: (1, 5), 75: (1, 5),
           76: (1, 6), 77: (1, 6), 78: (1, 2), 42: (1, 3), 60: (1, 4), 67: (1, 3), 80: (1, 1)}
CMDS = 0x1000        # tabelle di comando (7 byte l'una)
P_FW = 0x1400        # FirmwareInfo v2.2
P_GPIO = 0x1480      # GPIO_I2C_Info
P_OBJ = 0x1500       # Object_Header v1.3
P_LUT = 0x1600       # GPIO_Pin_LUT
P_SS = 0x1640        # ASIC_InternalSS_Info v3.1 (vuota)
P_PP = 0x1800        # PowerPlayInfo «Tonga» v7.1 (pptable_v1_0.h)
HPD_GPIO_ID = 1      # id del pin dell'HPD1 nella GPIO_Pin_LUT, usato dal record HPD del connettore


def tabelle_polaris(rom):
    voce_c = lambda i, off: struct.pack_into("<H", rom, MCMD + 4 + 2 * i, off)
    voce_d = lambda i, off: struct.pack_into("<H", rom, MDATA + 4 + 2 * i, off)
    # tabelle di comando: intestazione (grandezza, frev, crev), spazio di lavoro 0, parametri 0, poi EOT
    for i in range(81):
        f, c = REV_CMD.get(i, (1, 1))
        o = CMDS + 8 * i
        struct.pack_into("<HBBBBB", rom, o, 7, f, c, 0, 0, EOT)
        voce_c(i, o)
    # ATOM_FIRMWARE_INFO_V2_2 (108 byte); clock in unità di 10 kHz
    fw = bytearray(108)
    struct.pack_into("<HBB", fw, 0, len(fw), 2, 2)
    struct.pack_into("<IIIII", fw, 4, 0x00010000, 134000, 200000, 0, 0)    # revisione, sclk 1340 MHz, mclk 2000 MHz
    struct.pack_into("<I", fw, 32, 1200000)                                 # ulMaxPixelClockPLL_Output (12 GHz)
    struct.pack_into("<I", fw, 40, 60000)                                   # ulDefaultDispEngineClkFreq (600 MHz)
    struct.pack_into("<H", fw, 46, 1150)                                    # usBootUpVDDCVoltage (mV)
    struct.pack_into("<I", fw, 56, 600000)                                  # ulMinPixelClockPLL_Output
    struct.pack_into("<HHH", fw, 74, 2700, 2700, 900)                       # PLL in min/max (27 MHz), VDDCI (mV)
    struct.pack_into("<HHHH", fw, 80, 0, 2700, 2700, 0)                     # capability, core e memory ref clock
    struct.pack_into("<HH", fw, 92, 1500, 1150)                             # MVDDC, VDDGFX (mV)
    rom[P_FW:P_FW + len(fw)] = fw
    voce_d(4, P_FW)
    # ATOM_GPIO_I2C_INFO con una ATOM_GPIO_I2C_ASSIGMENT (27 byte): DDC1, i2c id 0x90 (hw, linea 0... come VBIOS veri)
    g = bytearray(4 + 27)
    struct.pack_into("<HBB", g, 0, len(g), 1, 1)
    struct.pack_into("<8HB8BBB", g, 4, 0x4868, 0x486A, 0x486B, 0x4869, 0x4868, 0x486A, 0x486B, 0x4869,
                     0x90, 0, 0, 0, 0, 8, 8, 8, 8, 0, 0)
    rom[P_GPIO:P_GPIO + len(g)] = g
    voce_d(10, P_GPIO)
    # Object_Header v1.3: intestazione (18 byte), tabelle degli oggetti, percorso, record
    # GPU_ENUM_ID1, UNIPHY enum 1, DISPLAYPORT enum 1 (con --hdmi HDMI_TYPE_A enum 1; ObjectID.h di amdgpu)
    GPU, ENC, CONN = 0x1101, 0x211E, 0x310C if "--hdmi" in sys.argv else 0x3113
    DFP1 = 1 << 3                                      # ATOM_DEVICE_DFP1_SUPPORT
    o = bytearray(0x100)
    CONN_T, ENC_T, PATH_T, SD_C, SD_E, REC_C, REC_E = 0x20, 0x40, 0x60, 0x80, 0x88, 0x90, 0xB0
    struct.pack_into("<HBB7H", o, 0, 18, 1, 3, DFP1, CONN_T, 0, ENC_T, 0, PATH_T, 0)
    # tabella dei connettori: 1 oggetto (id, tabella sorgenti/destinazioni, record)
    # (gli spostamenti sono dall'inizio di Object_Header, come li legge amdgpu)
    struct.pack_into("<B3xHHHH", o, CONN_T, 1, CONN, SD_C, REC_C, 0)
    struct.pack_into("<B3xHHHH", o, ENC_T, 1, ENC, SD_E, REC_E, 0)
    # ATOM_SRC_DST_TABLE_FOR_ONE_OBJECT: 1 sorgente, 0 destinazioni (connettore <- codificatore; codificatore <- GPU)
    struct.pack_into("<BHB", o, SD_C, 1, ENC, 0)
    struct.pack_into("<BHB", o, SD_E, 1, GPU, 0)
    # record del connettore: ATOM_I2C_RECORD (tipo 1, 4 byte: id i2c 0x90 = hw, motore 1, linea 0; indirizzo 0xA0),
    # ATOM_HPD_INT_RECORD (tipo 2, 4 byte: gpio 0, stato del pin con il monitor 1); fine 0xFF
    struct.pack_into("<BBBB", o, REC_C, 1, 4, 0x90, 0xA0)
    struct.pack_into("<BBBB", o, REC_C + 4, 2, 4, HPD_GPIO_ID, 1)
    # ATOM_CONNECTOR_DEVICE_TAG_RECORD (tipo 4): un dispositivo, DFP1
    struct.pack_into("<BBBBIHH", o, REC_C + 8, 4, 12, 1, 0, 0, DFP1, 0)
    o[REC_C + 20] = 0xFF
    o[REC_E] = 0xFF
    # percorso: 1 percorso, versione 1; DFP1, grandezza 10, connettore, GPU, un oggetto grafico (il codificatore)
    struct.pack_into("<BBxxHHHHH", o, PATH_T, 1, 1, DFP1, 10, CONN, GPU, ENC)
    rom[P_OBJ:P_OBJ + len(o)] = o
    voce_d(22, P_OBJ)
    # GPIO_Pin_LUT (voce 12): ATOM_GPIO_PIN_ASSIGNMENT (registro A, bit, id): HPD1 = DC_GPIO_HPD_A (0x488D) bit 0
    lut = bytearray(4 + 4)
    struct.pack_into("<HBB", lut, 0, len(lut), 1, 1)
    struct.pack_into("<HBB", lut, 4, 0x488D, 0, HPD_GPIO_ID)
    rom[P_LUT:P_LUT + len(lut)] = lut
    voce_d(12, P_LUT)
    # ASIC_InternalSS_Info v3.1 (voce 26): solo l'intestazione, nessuna voce (niente spread spectrum)
    struct.pack_into("<HBB", rom, P_SS, 4, 3, 1)
    voce_d(26, P_SS)
    # PowerPlayInfo (voce 15): ATOM_Tonga_POWERPLAYTABLE v7.1 (A31, terzo giro: senza, «ASSERT(0 != powerPlayInfoOffset)»)
    pp = powerplay()
    rom[P_PP:P_PP + len(pp)] = pp
    voce_d(15, P_PP)


def powerplay():
    """Tabella PowerPlay minima nella forma di Polaris (ATOM_Tonga_POWERPLAYTABLE, pptable_v1_0.h di amdgpu, tutto
    impacchettato): due stati (avvio e prestazioni), due livelli di sclk (300/1340 MHz) e mclk (300/2000 MHz), due
    tensioni (800/1150 mV), PCIe gen1/gen3 x16, limiti, controllo termico interno. Valori da RX 580, inventati."""
    HDR_LEN = 77                                                    # grandezza dell'intestazione impacchettata
    sub = bytearray()
    off = {}
    def add(nome, b):
        off[nome] = HDR_LEN + len(sub)
        sub.extend(b)
    # ATOM_Tonga_State_Array: stati da 20 byte (indici sclk/mclk alto e basso, PCIe, classificazione, caps, ...)
    st = struct.pack("<BB", 1, 2)
    st += struct.pack("<8BHIH4x", 0, 0, 0, 0, 0, 0, 16, 16, 0x0008 | 3, 0, 0)    # avvio, UI «balanced»
    st += struct.pack("<8BHIH4x", 1, 0, 1, 0, 1, 2, 16, 16, 5, 0, 0)            # UI «performance»
    add("state", st)
    add("mclk", struct.pack("<BB", 0, 2) + struct.pack("<BHHHIH", 0, 900, 0, 1500, 30000, 0)
        + struct.pack("<BHHHIH", 1, 1000, 0, 1500, 200000, 0))
    add("sclk", struct.pack("<BB", 1, 2) + struct.pack("<BHIHBBI", 0, 0, 30000, 0, 0, 0, 0)
        + struct.pack("<BHIHBBI", 1, 0, 134000, 0, 0, 0, 0))
    add("vddc", struct.pack("<BB", 0, 2) + struct.pack("<4H", 800, 0, 0, 0) + struct.pack("<4H", 1150, 0, 0, 0))
    add("pcie", struct.pack("<BB", 1, 2) + struct.pack("<BB2xI", 0, 16, 30000) + struct.pack("<BB2xI", 2, 16, 134000))
    add("limit", struct.pack("<BB", 0, 1) + struct.pack("<IIHHH", 145000, 225000, 1200, 1000, 1200))
    # ATOM_PP_THERMALCONTROLLER_POLARIS10, 2 impulsi al giro, 1000-3000 giri: con il massimo a 0 macOS divide per zero
    # (PhwPolaris10_EnableDPMTasks, usFanRPMMax * 100 / ulMaxRPM; C3, run 52338484878 e 52344030040)
    add("thermal", struct.pack("<9B", 0, 23, 0, 0, 2, 10, 30, 0, 0))
    # Le tabelle che ogni VBIOS Polaris ha e che qui mancavano (C3, run 52331378964: con la PowerTune assente il PowerPlay
    # di macOS legge il campo 0xE da un puntatore nullo, e 0xE in phm_cac_tdp_table è usMaximumPowerDeliveryLimit).
    # Numeri inventati, dell'ordine di una RX 570.
    add("mm", struct.pack("<BB", 0, 2) + struct.pack("<Bh5I", 0, 0, 30000, 30000, 30000, 30000, 30000)
        + struct.pack("<Bh5I", 1, 0, 60000, 60000, 60000, 60000, 60000))    # UVD (DCLK, VCLK), VCE, ACP, SAMU
    add("fan", struct.pack("<BB7HBHHHIBB7H3BH", 9, 3, 4000, 6500, 8500, 2000, 4000, 7000, 10900, 0, 100, 4836, 3000,
                           90000, 75, 20, *[0] * 7, 0, 0, 0, 0))            # ATOM_Polaris_Fan_Table
    add("ptune", struct.pack("<B19H7BH3BH", 4, 120, 120, 100, 0, 0, 0, 0, 120, 90, 0, 0, 94, 0, 105, 0, 0, 115, 0, 0,
                             *[0] * 7, 0, 0, 0, 0, 0))                      # ATOM_Polaris_PowerTune_Table (W, A, gradi)
    add("gpio", struct.pack("<BB5x", 0, 0))
    total = HDR_LEN + len(sub)
    h = struct.pack("<HBB", total, 7, 1)
    h += struct.pack("<BH", 0, HDR_LEN)                             # ucTableRevision, usTableSize
    h += struct.pack("<IIH", 0x1000, 0x1, 0x0)                      # golden PPID e revisione, formato
    h += struct.pack("<HI", 150, 0)                                 # usVoltageTime, ulPlatformCaps
    h += struct.pack("<II", 145000, 225000)                         # overdrive sclk e mclk
    h += struct.pack("<HH", 0, 0)                                   # power control limit, ULV
    h += struct.pack("<4H", off["state"], off["fan"], off["thermal"], 0)    # stati, ventola, controllo termico, riservato
    h += struct.pack("<4H", off["mclk"], off["sclk"], off["vddc"], 0)
    # MM, VCE, PPM, PowerTune, limiti, PCIe, GPIO
    h += struct.pack("<7H", off["mm"], 0, 0, off["ptune"], off["limit"], off["pcie"], off["gpio"])
    h += bytes(12)
    assert len(h) == HDR_LEN, len(h)
    return h + sub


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
    sotto = [a.split("=", 1)[1] for a in sys.argv if a.startswith("--sottosistema=")] or ["1DA2:E366"]
    fields[8], fields[9] = (int(x, 16) for x in sotto[0].split(":"))   # usSubsystemVendorID, ID (di base Sapphire)
    fields[10] = PCIR                                     # usPCI_InfoOffset
    fields[11] = MCMD                                     # usMasterCommandTableOffset
    fields[12] = MDATA                                    # usMasterDataTableOffset
    hdr = struct.pack("<HBB4s13HBB", 0, 1, 1, b"ATOM", *fields, 0, 0)
    hdr = struct.pack("<H", len(hdr)) + hdr[2:]
    rom[HDR:HDR + len(hdr)] = hdr
    struct.pack_into("<HBB", rom, MCMD, 4 + 2 * 81, 1, 1)
    struct.pack_into("<HBB", rom, MDATA, 4 + 2 * 35, 1, 1)
    vuote = "--senza-tabelle" in sys.argv
    if not vuote:
        tabelle_polaris(rom)
    rom[SIZE - 1] = (-sum(rom[:SIZE - 1])) & 0xFF
    open(out, "wb").write(rom)
    print("ROM minima Polaris %s: %d byte, 1002:%04X, ATOM v1.1 a %#x, %s, %d stringhe del BIOS" %
          (out, SIZE, dev, HDR, "tabelle vuote" if vuote else
           "81 tabelle di comando vuote (EOT), FirmwareInfo 2.2, GPIO_I2C_Info, Object_Header 1.3 (un %s), " %
           ("HDMI" if "--hdmi" in sys.argv else "DisplayPort") +
           "PowerPlay 7.1",
           len(stringhe)))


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
