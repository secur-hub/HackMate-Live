#!/usr/bin/env python3
"""Prova di hml-amd senza macOS e senza nessun file di Apple: parla con QEMU attraverso qtest (nessun processore che gira).

  prova-qtest.py [QEMU]          (predefinito qemu-system-x86_64, costruito con applica.sh)

Controlla, sulla finta Polaris impostata come la scheda da imitare (ASUS RX 570 da 8 GB, 1043:0519, revisione EF):
  - identità PCI e registri fissi (CONFIG_MEMSIZE, SMC, numero del chip in PCIE 0x150FFF3);
  - DC_GPIO_HPD_Y con e senza monitor, DENTIST_DISPCLK_CNTL con i cambi finiti;
  - la linea DDC: alta a riposo, bassa quando il driver la tira giù, poi l'EDID intero letto muovendo i pin come fa il
    controller di Apple (I2C «a mano»), con le somme di controllo; nessuna risposta dove il monitor non c'è;
e che la finta Navi 21 risponda come prima (nessuna linea DDC, stessi valori fissi). Esce con 1 se un controllo fallisce.
"""
import subprocess
import sys
import tempfile

QEMU = sys.argv[1] if len(sys.argv) > 1 else "qemu-system-x86_64"
BAR5 = 0xE0000000
DDC1, HPD_Y, DENTIST = 0x4868 * 4, 0x488F * 4, 0x124 * 4
esiti = []


def ok(nome, vero, extra=""):
    esiti.append(bool(vero))
    print(("ok     " if vero else "ERRORE ") + nome + (" (%s)" % extra if extra else ""), flush=True)


class Scheda:
    def __init__(self, opzioni):
        self.reg = tempfile.TemporaryFile("w+")         # il registro di hml-amd (su file: una pipe piena bloccherebbe QEMU)
        self.p = subprocess.Popen([QEMU, "-machine", "q35,accel=qtest", "-display", "none", "-nodefaults", "-qtest", "stdio",
                                   "-qtest-log", "/dev/null",   # se no QEMU ricopia su stderr i comandi, valori compresi
                                   "-device", "hml-amd,addr=05.0,bar64=off," + opzioni],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.reg, text=True)
        self.pci_w(0x24, BAR5)
        self.pci_w(0x04, 0x2)

    def registro(self):
        self.reg.seek(0)
        return self.reg.read()

    def cmd(self, c):
        self.p.stdin.write(c + "\n")
        self.p.stdin.flush()
        while True:
            r = self.p.stdout.readline()
            if not r:
                sys.exit("QEMU si è fermato:\n" + self.registro()[-3000:])
            if r.startswith("OK"):
                return int(r.split()[1], 16) if len(r.split()) > 1 else 0
            if not r.startswith("IRQ"):
                sys.exit("risposta di qtest inattesa: " + r)

    def pci_w(self, reg, v):
        self.cmd("outl 0xcf8 %#x" % (0x80000000 | 5 << 11 | reg))
        self.cmd("outl 0xcfc %#x" % v)

    def pci_r(self, reg):
        self.cmd("outl 0xcf8 %#x" % (0x80000000 | 5 << 11 | reg))
        return self.cmd("inl 0xcfc")

    def r(self, a):
        return self.cmd("readl %#x" % (BAR5 + a))

    def w(self, a, v):
        self.cmd("writel %#x %#x" % (BAR5 + a, v))

    def chiudi(self):
        self.p.terminate()
        self.p.wait()
        return self.registro()


class DDC:
    """I2C a mano sui pin della linea n (da 0): si tira giù con EN = 1 e A = 0, si lascia andare con EN = 0."""

    def __init__(self, s, n=0):
        self.s, self.b = s, DDC1 + 16 * n
        self.en = 0
        s.w(self.b + 8, 0)
        s.w(self.b + 4, 0)
        s.w(self.b, 0x101)

    def pin(self, bit, alto):
        self.en = self.en & ~bit if alto else self.en | bit
        self.s.w(self.b + 8, self.en)

    def scl(self, v):
        self.pin(1, v)

    def sda(self, v):
        self.pin(0x100, v)

    def start(self):
        self.sda(1), self.scl(1), self.sda(0), self.scl(0)

    def stop(self):
        self.sda(0), self.scl(1), self.sda(1)

    def bit_fuori(self, v):
        self.sda(v), self.scl(1), self.scl(0)

    def bit_dentro(self):
        self.sda(1), self.scl(1)
        v = self.s.r(self.b + 12) >> 8 & 1
        self.scl(0)
        return v

    def scrivi(self, byte):
        for i in range(7, -1, -1):
            self.bit_fuori(byte >> i & 1)
        return self.bit_dentro() == 0           # True = il dispositivo ha risposto (ACK)

    def edid(self, quanti, dev=0x50):
        self.start()
        if not self.scrivi(dev << 1) or not self.scrivi(0):
            self.stop()
            return None
        self.start()                            # start ripetuto, poi la lettura
        if not self.scrivi(dev << 1 | 1):
            self.stop()
            return None
        out = bytearray()
        for i in range(quanti):
            v = 0
            for _ in range(8):
                v = v << 1 | self.bit_dentro()
            out.append(v)
            self.bit_fuori(1 if i == quanti - 1 else 0)
        self.stop()
        return bytes(out)


s = Scheda("modello=rx570,memsize-mb=8192,monitor=1,sub-vendor=0x1043,sub-id=0x0519")
ok("identità 1002:67DF", s.pci_r(0) == 0x67DF1002, "%#x" % s.pci_r(0))
ok("revisione EF, classe VGA", s.pci_r(8) == 0x030000EF, "%#x" % s.pci_r(8))
ok("sottosistema 1043:0519", s.pci_r(0x2C) == 0x05191043, "%#x" % s.pci_r(0x2C))
ok("CONFIG_MEMSIZE 8192 MB", s.r(0x150A * 4) == 8192)
ok("CONFIG_APER_SIZE = BAR0 in MB", s.r(0x150C * 4) == 256, "%d" % s.r(0x150C * 4))
ok("CONFIG_REG_APER_SIZE = BAR dei registri in byte", s.r(0x150D * 4) == 256 * 1024, "%#x" % s.r(0x150D * 4))
s.w(0x38, 0x150FFF3)
v = s.r(0x3C)
ok("numero del chip in PCIE 0x150FFF3", (v >> 4) & 0xFFFF == 0x67DF and v >> 28 == 0, "%#x" % v)
s.w(0x1AC * 4, 0x80000370)
ok("SMC in funzione (0x20500-0x206FF)", 0x20500 <= s.r(0x1AD * 4) <= 0x206FF)
for nome, st in (("DCLK", 0xC05000A0), ("VCLK", 0xC05000A8), ("ECLK", 0xC05000B0)):
    s.w(0x1AC * 4, st)
    prima = s.r(0x1AD * 4)
    s.w(0x1AC * 4, st - 4)
    s.w(0x1AD * 4, 0x300)
    cntl = s.r(0x1AD * 4)
    s.w(0x1AC * 4, st)
    ok("orologio %s stabile, CNTL scrivibile" % nome, (prima, cntl, s.r(0x1AD * 4)) == (1, 0x300, 3))
ok("HPD1 acceso, gli altri spenti", s.r(HPD_Y) == 1, "%#x" % s.r(HPD_Y))
ok("DENTIST: cambi finiti", s.r(DENTIST) & 0x180000 == 0x180000, "%#x" % s.r(DENTIST))
s.w(DENTIST, 0x10)
ok("DENTIST: finiti anche dopo una scrittura", s.r(DENTIST) == 0x180010, "%#x" % s.r(DENTIST))

s.w(0xEC05 * 4, 3)
ok("RLC_SAFE_MODE: il comando torna 0", s.r(0xEC05 * 4) == 2, "%#x" % s.r(0xEC05 * 4))
ok("RLC_GPM_STAT: GFX accesa, RLC ferma", s.r(0xEC40 * 4) == 6)
for crtc, base in ((0, 0x1B9C), (3, 0x419C)):
    fermo = (s.r((base + 12) * 4), s.r((base + 10) * 4))
    s.w(base * 4, 1)
    s.cmd("clock_step 20000000")
    a = (s.r((base + 12) * 4), s.r((base + 10) * 4))
    s.cmd("clock_step 17000000")
    b = (s.r((base + 12) * 4), s.r((base + 10) * 4))
    ok("CRTC%d: fermo da spento, conta da acceso" % crtc, fermo == (0, 0) and a[0] != b[0] and b[1] > a[1], "%s %s" % (a, b))
    s.w(base * 4, 0)


def vram(alto, basso, v=None):
    s.w(0x18, alto)
    s.w(0, 0x80000000 | basso)
    if v is None:
        return s.r(4)
    s.w(4, v)


vram(3, 0x7FF84F2C, 0x12345678)
vram(0, 0x1000, 0xCAFE)
ok("VRAM con MM_INDEX: cima degli 8 GB e BAR0 distinti", (vram(3, 0x7FF84F2C), vram(0, 0x1000), vram(3, 0x7FF84F30)) ==
   (0x12345678, 0xCAFE, 0))
ok("DDC1 alta a riposo", s.r(DDC1 + 12) == 0x101, "%#x" % s.r(DDC1 + 12))
d = DDC(s)
ok("DDC1 alta con i pin presi dal driver", s.r(DDC1 + 12) == 0x101, "%#x" % s.r(DDC1 + 12))
d.scl(0)
ok("SCL giù se il driver la tira giù", s.r(DDC1 + 12) == 0x100, "%#x" % s.r(DDC1 + 12))
d.scl(1)
ok("indirizzo 0x51: nessuna risposta", d.edid(1, 0x51) is None)
e = d.edid(256)
ok("EDID letto muovendo i pin", e is not None)
if e:
    ok("firma dell'EDID", e[:8] == b"\x00\xff\xff\xff\xff\xff\xff\x00")
    ok("somme di controllo dei due blocchi", sum(e[:128]) % 256 == 0 and sum(e[128:]) % 256 == 0)
    marca = e[8] << 8 | e[9]
    ok("marca HML", "".join(chr(64 + (marca >> k & 31)) for k in (10, 5, 0)) == "HML")
    t = e[54:72]
    ha, hb = t[2] | (t[4] >> 4) << 8, t[3] | (t[4] & 15) << 8
    va, vb = t[5] | (t[7] >> 4) << 8, t[6] | (t[7] & 15) << 8
    hz = (t[0] | t[1] << 8) * 10000 / ((ha + hb) * (va + vb))
    ok("1920x1080 a 60 Hz", (ha, va, round(hz, 2)) == (1920, 1080, 60.0), "%dx%d %.2f Hz" % (ha, va, hz))
    ok("descrittori nome, limiti e vuoto", (e[75], e[93], e[111]) == (0xFC, 0xFD, 0x10) and b"HML FINTO\n" in e)
    ok("estensione CEA con blocco HDMI", e[126] == 1 and e[128:130] == b"\x02\x03" and b"\x65\x03\x0c\x00" in e[132:142])
    ok("EDID uguale alla seconda lettura", d.edid(128) == e[:128])
ok("DDC1 di nuovo alta alla fine", s.r(DDC1 + 12) == 0x101)
ok("DDC2 senza monitor: alta, nessuna risposta", s.r(DDC1 + 16 + 12) == 0x101 and DDC(s, 1).edid(1) is None)
reg = s.chiudi()
ok("lettura dell'EDID scritta nel registro", "monitor DDC1: EDID letto, 256 byte da 0" in reg)
n = reg.count(" DC_GPIO_DDCn")
ok("accessi alle linee DDC non riempiono il registro", 0 < n <= 100, "%d volte" % n)

s = Scheda("modello=rx570")
ok("senza monitor: HPD spento", s.r(HPD_Y) == 0)
ok("senza monitor: DDC1 alta, nessuna risposta", s.r(DDC1 + 12) == 0x101 and DDC(s).edid(1) is None)
s.chiudi()

s = Scheda("modello=rx580,monitor=5")
ok("monitor=5: HPD1 e HPD3", s.r(HPD_Y) == 0x10001, "%#x" % s.r(HPD_Y))
ok("monitor=5: EDID su DDC3, non su DDC2", DDC(s, 2).edid(8) is not None and DDC(s, 1).edid(8) is None)
s.chiudi()

# come la scheda vera: monitor sulla seconda HDMI, HPD4 e linea DDC3, letto con il motore I2C (dce_i2c_hw di amdgpu)
s = Scheda("modello=rx570,memsize-mb=8192,monitor=8,monitor-ddc=4,rom-privata=on")
ok("monitor=8 con monitor-ddc=4: HPD4, EDID su DDC3 e non su DDC4", s.r(HPD_Y) == 1 << 24 and
   DDC(s, 2).edid(8) is not None and DDC(s, 3).edid(8) is None, "%#x" % s.r(HPD_Y))
CTL, ARB, SW, TR0, DAT = (x * 4 for x in (0x16D4, 0x16D5, 0x16D7, 0x16EA, 0x16EE))


def motore(linea, *trans):
    """trans: (indirizzo a 8 bit, byte da scrivere) o (indirizzo | 1, quanti byte leggere); torna (stato, byte letti)"""
    s.w(ARB, 0x100000)
    primo, pos = 0x80000000, 0
    for i, (ind, x) in enumerate(trans):
        dati = b"" if ind & 1 else x
        s.w(TR0 + 4 * i, (ind & 1) | 0x100 | 0x1000 | (0x2000 if i == len(trans) - 1 else 0) |
            (x if ind & 1 else len(x)) << 16)
        for b in bytes([ind]) + dati:
            s.w(DAT, primo | b << 8)
            primo = 0
            pos += 1
    s.w(CTL, linea << 8 | (len(trans) - 1) << 20 | 1)
    st, letti = s.r(SW), b""
    if trans[-1][0] & 1:
        s.w(DAT, 0x80000001 | pos << 16)
        letti = bytes(s.r(DAT) >> 8 & 0xFF for _ in range(trans[-1][1]))
    s.w(ARB, 0x200000)
    return st, letti


st, e = motore(2, (0xA0, b"\0"), (0xA1, 128))
ok("motore I2C: EDID da DDC3", st & 0x1FF == 4 and e[:8] == b"\x00\xff\xff\xff\xff\xff\xff\x00" and sum(e) % 256 == 0, "%#x" % st)
ok("motore I2C: arbitraggio libero alla fine", s.r(ARB) & 0x30000C == 0)
ok("motore I2C: nessuno a 0x54 (SCDC): finito, con NACK", motore(2, (0xA8, b"\x01"))[0] & 0x1104 == 0x1104)
ok("motore I2C: DDC1 vuota", motore(0, (0xA0, b"\0"))[0] & 0x1104 == 0x1104)


def smc(a, v=None):
    s.w(0x1AC * 4, a)
    if v is None:
        return s.r(0x1AD * 4)
    s.w(0x1AD * 4, v)


def msg(m):
    s.w(0x94 * 4, m)
    return s.r(0x95 * 4)


prima = smc(0x3F010)
ok("SMC: FEATURE_STATUS segue i messaggi", prima == 0 and msg(0x109) == 1 and msg(0x14E) == 1 and smc(0x3F010) == 0x2001 and
   msg(0x14F) == 1 and smc(0x3F010) == 0x2000)
ok("SMC: orologi SAMU/ACLK stabili, DMIF assegnato", smc(0xC05000E8) & 1 and smc(0xC05000E0) & 1 and s.r(0x321 * 4) & 0x10)
# stati che le tabelle di comando di un VBIOS vero aspettano: il bit di stato segue quello di comando


def scrivi_leggi(reg, v):
    s.w(reg * 4, v)
    return s.r(reg * 4)


ok("PLL dell'UNIPHY1 (0x4960): acceso e spento", scrivi_leggi(0x4982, 0x1400) & 0x2000 and
   not scrivi_leggi(0x4982, 0x400) & 0x2000 and s.r(0x4980 * 4) & 0x100 and scrivi_leggi(0x49FF, 0x4000) & 0x2000)
ok("CRTC: stato acceso e oscurato", scrivi_leggi(0x1D9C, 1) == 0x10001 and scrivi_leggi(0x1D9C, 0x10000) == 0 and
   scrivi_leggi(0x1B9D, 0x100) == 0x101 and scrivi_leggi(0x1A7F, 1) == 3)
# interruzioni: anello IH a 1 MB (4 KB, copia del puntatore a 2 MB), CRTC2 acceso, vblank e cambio di superficie
s.pci_w(0x04, 0x6)
for reg, v in ((0xE31, 0x100000 >> 8), (0xE34, 0), (0xE35, 0x200000), (0xE32, 0), (0xE33, 0), (0xE30, 0x20115),
               (0x1D9C, 1), (0x1CC8, 1), (0x1C17, 1), (0x1C04, 0x1000)):
    s.w(reg * 4, v)
s.cmd("clock_step 40000000")
iv = [s.cmd("readl %#x" % (0x100000 + 16 * i)) & 0xFF for i in range(2)]
ok("interruzioni: vblank (2) e cambio di superficie (10) del CRTC2 nell'anello", iv == [2, 10], str(iv))
wptr = s.r(0xE33 * 4)
ok("interruzioni: puntatore anche in memoria", wptr >= 32 and s.cmd("readl 0x200000") & 0xFFFFFFFF == wptr, "%#x" % wptr)
s.w(0x1D9C * 4, 0)
s.w(0xE30 * 4, 0)
ok("ferma: GRBM_STATUS2 = 8, HDP svuotata", s.r(0x2002 * 4) == 8 and scrivi_leggi(0x1537, 0x401) == 0x401 and
   s.r(0x1538 * 4) == 0x401)
s.w(0x3247 * 4, 1)
s.w(0x325D * 4, 1)
ok("coda di calcolo tolta: CP_HQD_ACTIVE torna 0", s.r(0x3247 * 4) == 0)
# motori: tabella del contesto 0 nella VRAM a 64 KB; pagine 0x100 e 0x102 nella memoria del PC (4 MB, 4 MB + 8 KB),
# 0x101 nella VRAM a 128 KB
for i, voce in enumerate((0x400003, 0x20001, 0x402003)):
    vram(0, 0x10000 + 8 * i, voce)
for reg, v in ((0x54F, 0xF400010), (0x557, 0x100), (0x55F, 0x102), (0x504, 1),
               (0xE32, 0), (0xE33, 0), (0xE30, 0x20115), (0x306A, 0x04000000), (0x3404, 1)):
    s.w(reg * 4, v)


def anello(dove, *parole):
    for i, v in enumerate(parole):
        s.cmd("writel %#x %#x" % (dove + 4 * i, v))


anello(0x400000, 5, 0x101010, 0, 0xABCD, 1, 4, 0, 0x101010, 0, 0x100800, 0, 6, 0)    # fence, copia, interruzione
for reg, v in ((0x3481, 0x1000), (0x3482, 0), (0x3483, 0), (0x3480, 1 | 10 << 1), (0x3484, 13 * 4)):
    s.w(reg * 4, v)
ok("SDMA0: fence in VRAM e copia in memoria attraverso la GART", s.cmd("readl 0x400800") == 0xABCD and
   vram(0, 0x20010) == 0xABCD and s.r(0x3483 * 4) == 52, "%#x" % s.r(0x3483 * 4))
anello(0x402000, 0xC0033700, 0x500, 0x100804, 0, 0x55, 0xC0044700, 0x514, 0x100808, 0x22000000, 0x77, 0,
       0xC0053C00, 0x13, 0x10080C, 0, 1, 0xFFFFFFFF, 10, 0xC0033700, 0, 0xC040, 0, 0x99)
for reg, v in ((0x3041, 0x08000009), (0x3040, 0x1020), (0x30B1, 0), (0x3045, 23)):
    s.w(reg * 4, v)
ok("CP: scrittura e fence, poi fermo sull'attesa", s.cmd("readl 0x400804") == 0x55 and s.cmd("readl 0x400808") == 0x77 and
   s.r(0x21C0 * 4) == 11, "%#x" % s.r(0x21C0 * 4))
iv = [s.cmd("readl %#x" % (0x100000 + 16 * i)) & 0xFF for i in range(2)]
ok("interruzioni dei motori: SDMA (224) e fine lavoro del CP (181)", iv == [224, 181], str(iv))
s.cmd("writel 0x40080c 1")
s.cmd("clock_step 40000000")
ok("CP: attesa finita, registro scritto dal motore", s.r(0x21C0 * 4) == 23 and s.r(0xC040 * 4) == 0x99,
   "%#x" % s.r(0x21C0 * 4))
# code di calcolo: la KIQ (ME1, canale 3, coda 0, doorbell 0) mette la coda 1.1.0 (doorbell 3) letta dalla sua descrizione,
# come fanno il driver di macOS e gfx_v8_0_kiq_kcq_enable di Linux; poi la toglie. Pagine 0x103-0x107 nella memoria del PC
for i in range(3, 8):
    vram(0, 0x10000 + 8 * i, 0x400003 + i * 0x1000)
KIQ, MQD, CALC, DATI = 0x403000, 0x404000, 0x405000, 0x406000
s.pci_w(0x18, 0xE0200000)
for reg, v in ((0x55F, 0x107), (0xE30, 0), (0xE32, 0), (0xE33, 0), (0xE30, 0x20115), (0x3088, 0x04000000), (0x3086, 0x04000000),
               (0x391, 7), (0x324D, 0x1030), (0x324E, 0), (0x324F, 0), (0x3250, 0x106080), (0x3251, 0), (0x3254, 0x40000000),
               (0x3255, 0), (0x3256, 9), (0x3248, 0), (0x3247, 1), (0x391, 0)):
    s.w(reg * 4, v)
ok("MEC: i registri di una coda si vedono solo scegliendola", s.r(0x3247 * 4) == 0 and
   (s.w(0x391 * 4, 7), s.r(0x3247 * 4), s.r(0x324D * 4), s.w(0x391 * 4, 0))[1:3] == (1, 0x1030))


def descrivi(reg, v):
    s.cmd("writel %#x %#x" % (MQD + (128 + reg - 0x3245) * 4, v))


def doorbell(dove, v):
    s.cmd("writel %#x %#x" % (0xE0200000 + dove, v))


def mem(a):
    return s.cmd("readl %#x" % a) & 0xFFFFFFFF


for reg in range(0x3245, 0x327B):
    descrivi(reg, 0)
for reg, v in ((0x3245, 0x104000), (0x324D, 0x1050), (0x3250, 0x106084), (0x3254, 0x4000000C), (0x3256, 9)):
    descrivi(reg, v)
for i in range(0, 0x200, 4):
    s.cmd("writel %#x 0" % (DATI + i))
anello(KIQ, 0xC006A000, 0, 0xFF, 0, 0, 0, 0, 0, 0xC005A200, 0x20000000, 0x2000000C, 0x104000, 0, 0x106100, 0,
       0xC0054900, 0x514, 0x22000000, 0x106000, 0, 0x88, 0)
doorbell(0, 22)
ok("KIQ: fence scritta, puntatore copiato in memoria", (mem(DATI), mem(DATI + 0x80)) == (0x88, 22), "%#x %d" % (mem(DATI), mem(DATI + 0x80)))
anello(CALC, 0xC0032200, 0x106180, 0, 0, 5, 0xC0033700, 0x500, 0x106008, 0, 0xBAD,         # condizione 0: scrittura saltata
       0xC0031500, 1, 1, 1, 1, 0xC0033700, 0x500, 0x10600C, 0, 0x66, 0xC0054900, 0x514, 0x22000000, 0x106004, 0, 0x99, 0)
doorbell(0xC, 27)
ok("coda 1.1.0: fence, scrittura e COND_EXEC", [mem(DATI + a) for a in (4, 8, 12, 0x84)] == [0x99, 0, 0x66, 27],
   " ".join("%#x" % mem(DATI + a) for a in (4, 8, 12, 0x84)))
iv = [(mem(0x100000 + 16 * i) & 0xFF, mem(0x100008 + 16 * i) & 0xFF) for i in range(2)]
ok("MEC: interruzioni di fine lavoro con ME, canale e coda", iv == [(181, 7), (181, 5)], str(iv))
anello(KIQ + 22 * 4, 0xC004A300, 0x20000001, 0xC, 0, 0, 0, 0xC0033700, 0x500, 0x106010, 0, 0x77)
doorbell(0, 33)
s.w(0x391 * 4, 5)
spenta = s.r(0x3247 * 4)
s.w(0x391 * 4, 0)
doorbell(0xC, 5)
ok("KIQ: coda tolta, puntatori nella descrizione, doorbell senza effetto", (spenta, mem(DATI + 16), mem(MQD + 138 * 4),
   mem(DATI + 0x84)) == (0, 0x77, 27, 27))
# copia a finestra: 3x2 elementi di 4 byte da (1,1) con passo 8 a (2,1) con passo 16; la fence dopo prova la lunghezza
for i in range(64):
    s.cmd("writel %#x %#x" % (DATI + 0x400 + 4 * i, 0x1000 + i))
    s.cmd("writel %#x 0xEE" % (0x407000 + 4 * i))
anello(0x400000, 0x40000401, 0x106400, 0, 1 | 1 << 16, 7 << 16, 63, 0x107000, 0, 2 | 1 << 16, 15 << 16, 255, 2 | 1 << 16, 0,
       5, 0x106014, 0, 0x5D)
for reg, v in ((0x3480, 0), (0x3483, 0), (0x3484, 0), (0x3480, 1 | 10 << 1), (0x3484, 17 * 4)):
    s.w(reg * 4, v)
attese = {18: 0x1009, 19: 0x100A, 20: 0x100B, 34: 0x1011, 35: 0x1012, 36: 0x1013}
ok("SDMA0: copia a finestra lineare, solo i punti giusti", mem(DATI + 0x14) == 0x5D and
   all(mem(0x407000 + 4 * i) == attese.get(i, 0xEE) for i in range(64)))
ok("TLB: richiesta finita, risposta con i bit chiesti", scrivi_leggi(0x51E, 3) == 0 and s.r(0x51F * 4) == 3)
smc(0x30000, 0x12345678)
ok("rom-privata: la RAM della SMC si rilegge", smc(0x30000) == 0x12345678)
reg = s.chiudi()
ok("rom-privata: il valore non è nel registro", "12345678" not in reg and "030000 cacacaca" in reg,
   "; ".join([r for r in reg.splitlines() if "12345678" in r or " 030000 " in r][:4]))

s = Scheda("modello=navi21")
ok("Navi 21 come prima", s.pci_r(0) == 0x73BF1002 and s.r(0x378C) == 16384 and s.r(0x5818C) == 0x80000000
   and s.r(0x58244) == 1 and s.r(DDC1 + 12) == 0)
s.chiudi()

print("%d controlli su %d riusciti" % (sum(esiti), len(esiti)))
sys.exit(0 if all(esiti) else 1)
