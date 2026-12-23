#!/usr/bin/env python3
"""Prove di confronta.py con registri piccoli inventati:  python3 test_confronta.py"""
import contextlib, io, os, tempfile, unittest

import confronta


def edid(w, h):
    b = bytearray(128)
    b[:8] = b"\x00\xff\xff\xff\xff\xff\xff\x00"
    b[56], b[58], b[59], b[61] = w & 0xFF, (w >> 8) << 4, h & 0xFF, (h >> 8) << 4
    b[127] = -sum(b) % 256
    return b.hex()


def linux(uscita="DP-1", modo="1920x1080", t=3.0, extra="", gpu="PROVA GPU OK", fine=True, stato="connected enabled", fb=91):
    return f"""\
[    {t:.6f}] i915 0000:00:02.0: [drm:intel_dp_detect [i915]] [CONNECTOR:107:{uscita}] timed out {t}
[    {t + 0.1:.6f}] i915 0000:00:02.0: [drm] Found coffeelake (device ID 3ea5) integrated display version 9.00
[    {t + 0.2:.6f}] i915 0000:00:02.0: [drm] *ERROR* attesa finita dopo {int(t * 10)} ms, registro 0x7145003f
{extra}
=== prova: uscite
/sys/class/drm/card0-{uscita} {stato} {modo} 1024x768 {modo} \r
/sys/class/drm/card0-DP-2 disconnected disabled \r
edid /sys/class/drm/card0-{uscita} {edid(*map(int, modo.split("x")))}
motori /sys/class/drm/card0/engine bcs0 rcs0 vcs0 vecs0 \r
CRTC info
---------
[CRTC:82:pipe A]:
\tuapi: enable=yes, active=yes, mode="{modo}": 60 148500
\t[PLANE:32:plane 1A]: type=PRI
\t\tuapi: [FB:{fb}] XR24 little-endian (0x34325258),0x0,{modo}
[CONNECTOR:107:{uscita}]: status: connected
=== prova: gpu
execbuffer render: 0 \r
attesa render: 0 (finito)
memoria: c0ffee01 00000000 c0ffee02 00000000 c0ffee03 -> {gpu}
{"=== prova: fine" if fine else ""}
"""


def scheda(ident="3EA5", porta="B", misura="1920x1080", finale=None, ind="0x1000", pct=6, ddi="B+ C- D-", tr="TA:DP ->B pipe+ piano+ ", s=9):
    finale = finale or f"IMMAGINE: uscita {porta}, DisplayPort, pipe A"
    return f"""\
qemu-system-x86_64: warning: TCG doesn't support requested feature
hml-igd: 8086:{ident} pronta (finta): monitor sull'uscita {porta}, LSPCON in LS all'avvio (MegaChips)
hml-igd: stato 0s: TA:- pipe- piano- TB:- pipe- piano- | DDI B- C- D- | DPLL_CTRL2 00000000 | LSPCON LS
hml-igd: monitor: uscita {porta}: nessun transcoder la usa
hml-igd: LSPCON: ora in modo PCON
hml-igd: gt: primo lavoro sul motore rcs (contesto {ind})
hml-igd: stato {s}s: {tr}TB:- pipe- piano- | DDI {ddi} | DPLL_CTRL2 00000048 | LSPCON PCON
hml-igd: monitor: {finale}
hml-igd: monitor: contenuto {misura} da {ind} (tiling 1): {pct}% di punti accesi, cambiato {s} volte
"""


class Confronta(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.base = t.name

    def prova(self, nome, serial, igd, esito="fine 90"):
        d = os.path.join(self.base, nome)
        os.mkdir(d)
        for f, testo in (("serial.log", serial), ("igd.log", igd), ("esito", esito + "\n")):
            if testo is not None:
                with open(os.path.join(d, f), "w", encoding="utf-8", newline="") as o:
                    o.write(testo)
        return d

    def chiama(self, *arg):
        o = io.StringIO()
        with contextlib.redirect_stdout(o), contextlib.redirect_stderr(o):
            r = confronta.main(list(arg))
        return r, o.getvalue()

    def test_fatti(self):
        r, t = self.chiama("fatti", self.prova("a", linux(), scheda()))
        self.assertEqual(r, 0)
        prima = t.split("\n")[0]
        for x in ("DP-1 1920x1080", "IMMAGINE: uscita B", "PROVA GPU OK", "4 motori", "1 errori"):
            self.assertIn(x, prima)
        self.assertIn("DP-1: modi 1920x1080 1024x768\n", t)
        self.assertIn("modo preferito 1920x1080", t)
        self.assertNotIn("somma di controllo", t)
        self.assertIn("transcoder A: DP sull'uscita B, pipe+ piano+", t)
        self.assertIn("8086:3EA5, monitor sull'uscita B", t)
        self.assertNotIn("timed out", t)                      # riga di drm.debug, non un errore

    def test_uguali_con_tempi_e_indirizzi_diversi(self):
        a = self.prova("rif", linux(t=3.0, fb=91), scheda(ind="0x1000", pct=6, s=9))
        b = self.prova("ramo", linux(t=17.5, fb=104), scheda(ind="0x2f000", pct=8, s=31), "fine 140")
        r, t = self.chiama("uguali", a, b)
        self.assertEqual(r, 0, t)
        self.assertTrue(t.startswith("UGUALI"))

    def test_avvisi_del_kernel_normalizzati(self):
        def avviso(cpu, pid, ind, riga="123"):
            return (f"[    4.100000] WARNING: CPU: {cpu} PID: {pid} at drivers/gpu/drm/i915/intel_x.c:{riga} intel_x+0x{ind}/0x90 [i915]\n"
                    f"[    4.200000] RIP: 0010:intel_x+0x{ind}/0x90 [i915]\n[    4.300000] Call Trace:\n"
                    f"[    4.400000]  intel_y+0x{ind}/0x40 [i915]")
        a = self.prova("rif", linux(extra=avviso(0, 85, "12")), scheda())
        b = self.prova("ramo", linux(extra=avviso(1, 91, "12")), scheda())
        c = self.prova("altro", linux(extra=avviso(1, 91, "12", "200")), scheda())
        self.assertEqual(self.chiama("uguali", a, b)[0], 0)
        r, t = self.chiama("uguali", a, c)
        self.assertEqual(r, 1)
        self.assertIn("solo altro: WARNING: at drivers/gpu/drm/i915/intel_x.c:200 intel_x [i915]", t)
        self.assertNotIn("intel_y", self.chiama("fatti", a)[1])

    def test_diverse_dice_quali_fatti(self):
        a = self.prova("rif", linux(), scheda())
        b = self.prova("ramo", linux(gpu="PROVA GPU FALLITA"),
                       scheda(finale="NESSUN SEGNALE: collegamento DisplayPort non addestrato"))
        r, t = self.chiama("uguali", a, b)
        self.assertEqual(r, 1)
        self.assertIn("DIVERSE", t.split("\n")[0])
        self.assertIn("solo rif: PROVA GPU OK", t)
        self.assertIn("solo ramo: PROVA GPU FALLITA", t)
        self.assertIn("solo ramo: NESSUN SEGNALE: collegamento DisplayPort non addestrato", t)
        self.assertNotIn("DP-1: connected", t)

    def test_registro_diverso_non_e_un_errore_perso(self):
        """i registri a 32 bit negli errori restano: un valore diverso è un fatto diverso"""
        a = self.prova("rif", linux(), scheda())
        b = self.prova("ramo", linux().replace("0x7145003f", "0x00000000"), scheda())
        self.assertEqual(self.chiama("uguali", a, b)[0], 1)

    def test_uscita_spenta_aggiunta_alla_riga_di_stato(self):
        a = self.prova("rif", linux(), scheda())
        b = self.prova("ramo", linux(), scheda(ddi="A- B+ C- D-").replace("TB:-", "TEDP:- pipe- piano- TB:-"))
        self.assertEqual(self.chiama("uguali", a, b)[0], 0)

    def test_non_finita_non_vale_come_uguale(self):
        a = self.prova("rif", linux(fine=False), scheda(), "tempo 900")
        b = self.prova("ramo", linux(fine=False), scheda(), "tempo 900")
        r, t = self.chiama("uguali", a, b)
        self.assertEqual(r, 2)
        self.assertIn("tempo scaduto", t)
        self.assertEqual(self.chiama("uguali", os.path.join(self.base, "niente"), a)[0], 2)

    def kbl(self, nome, **k):
        s = dict(ident="5916", porta="A", misura="1920x1280", ddi="A+ B- C-", tr="TEDP:DP ->A pipeA+ piano+ ")
        u = {x: k.pop(x) for x in ("modo", "uscita", "stato") if x in k}
        s.update(k)
        luce = s.pop("luce", "accesa (100%)")
        return self.prova(nome, linux(**{"uscita": "eDP-1", "modo": "1920x1280", **u}),
                          scheda(**s) + (f"hml-igd: pannello: retroilluminazione {luce}\n" if luce else ""))

    def test_kbl_acceso(self):
        d = self.kbl("kbl")
        r, t = self.chiama("kbl", d)
        self.assertEqual(r, 0, t)
        self.assertIn("firmware: non ha acceso niente", t)
        self.assertIn("transcoder EDP: DP sull'uscita A, pipeA+ piano+", self.chiama("fatti", d)[1])

    def test_kbl_con_la_rom(self):
        d = self.kbl("kbl")
        with open(os.path.join(d, "igd.log"), "a", encoding="utf-8") as f:
            f.write("hml-igd: firmware: uscita A accesa 1920x1280 (DisplayPort), immagine all'inizio dell'apertura 0x80000000\n")
        r, t = self.chiama("kbl", d)
        self.assertEqual(r, 0)
        self.assertIn("firmware: uscita A accesa 1920x1280 (DisplayPort), immagine all'inizio dell'apertura INDIRIZZO", t)

    def test_kbl_no(self):
        for nome, k, atteso in (
                ("modo", dict(modo="1920x1080"), "non ha il modo 1920x1280"),
                ("edp", dict(uscita="DP-1"), "nessuna uscita eDP"),
                ("buio", dict(luce="SPENTA: sul PC vero lo schermo sarebbe nero"), "retroilluminazione non è accesa (SPENTA"),
                ("muto", dict(luce=""), "la scheda non ne parla"),
                ("staccato", dict(stato="disconnected disabled"), "non risulta collegato"),
                ("spento", dict(stato="connected disabled"), "non ha acceso il pannello"),
                ("nero", dict(pct=0), "tutta nera"),
                ("misura", dict(misura="1920x1080"), "l'immagine è 1920x1080"),
                ("segnale", dict(finale="NESSUN SEGNALE: x"), "NESSUN SEGNALE: x")):
            with self.subTest(nome):
                r, t = self.chiama("kbl", self.kbl(nome, **k))
                self.assertEqual(r, 1)
                self.assertIn(atteso, t)

    def test_kbl_non_c_e_ancora(self):
        d = self.prova("kbl", None, "qemu-system-x86_64: -device hml-igd,modello=kbl: hml-igd: modello sconosciuto: kbl (cfl o skl)\n", "fermo 1")
        self.assertEqual(self.chiama("kbl", d)[0], 3)

    def test_kbl_non_finita(self):
        d = self.prova("kbl", "[    1.000000] Kernel panic - not syncing\n", scheda(), "tempo 900")
        r, t = self.chiama("kbl", d)
        self.assertEqual(r, 1)
        self.assertIn("tempo scaduto", t)

    def test_uso_sbagliato(self):
        self.assertEqual(self.chiama("uguali", "solo-una")[0], 2)


if __name__ == "__main__":
    unittest.main()
