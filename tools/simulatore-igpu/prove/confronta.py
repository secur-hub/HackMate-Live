#!/usr/bin/env python3
"""Legge i registri di una prova del simulatore con Linux (prova-linux.sh con HML_SOLO=1) e ne ricava i fatti: uscite e
   modi, che cosa vede il monitor finto, errori e avvisi di i915, motori, «PROVA GPU OK».
     confronta.py fatti  DIR         elenca i fatti
     confronta.py uguali DIR1 DIR2   confronta due prove            esce con 0 uguali, 1 diverse, 2 una non è finita
     confronta.py kbl    DIR         pannello eDP 1920x1280 acceso?  esce con 0 sì, 1 no, 3 il modello non c'è ancora
   DIR contiene serial.log (Linux), igd.log (stderr di QEMU, righe «hml-igd: ...») ed esito. La prima riga scritta è
   sempre il riassunto. Tempi, indirizzi e contatori, che cambiano da una volta all'altra, non entrano nei fatti."""
import hashlib, os, re, sys

PANNELLO = "1920x1280"
INFORMATIVI = ("notizie",)            # si mostrano ma non si confrontano: dipendono da quando si è guardato

ERRORE = re.compile(r"\*ERROR\*|WARNING:|\bBUG:|\bOops\b|Call Trace|general protection|Kernel panic|GPU HANG|"
                    r"soft lockup|hard LOCKUP|rcu.*stall|blocked for more than|WARN_ON|UBSAN|KASAN|^RIP: 0010|"
                    r"insmod \S+ fallito")


def normalizza(r):
    """Toglie da una riga del kernel quello che cambia da un avvio all'altro (i registri a 32 bit restano)."""
    r = r.strip()
    r = re.sub(r"^(<\d+>)?\[\s*\d+\.\d+\]\s*(\[\s*[TC]\d+\]\s*)?", "", r)
    r = re.sub(r"\+0x[0-9a-f]+/0x[0-9a-f]+", "", r)
    r = re.sub(r"\b0x[0-9a-f]{9,16}\b|\b[0-9a-f]{16}\b", "INDIRIZZO", r)
    r = re.sub(r"\bkworker/[\w:+.-]+", "kworker", r)
    r = re.sub(r",? ?CPU[:#]\s*\d+", "", r)
    r = re.sub(r"\s*\b(PID|UID): ?\d+", "", r)
    r = re.sub(r"\b(insmod|gpu-prova|kworker|swapper)([/\[])\d+", r"\1\2N", r)
    r = re.sub(r"\b\d+(\.\d+)?\s?(ns|us|usecs?|ms|msecs?|secs?|seconds?|jiffies|s)\b", r"N \2", r)
    r = re.sub(r"\b(seqno|frame|count|start|end|scanline)([ =:]+)\d+", r"\1\2N", r)
    return re.sub(r"\s+", " ", r).strip()


def righe(cartella, nome):
    try:
        with open(os.path.join(cartella, nome), encoding="utf-8", errors="replace") as f:
            return [r.rstrip("\r") for r in f.read().split("\n")]
    except OSError:
        return []


def leggi_edid(esa):
    try:
        b = bytes.fromhex(esa)
    except ValueError:
        return "illeggibile"
    if len(b) < 128 or b[:8] != b"\x00\xff\xff\xff\xff\xff\xff\x00":
        return f"{len(b)} byte, intestazione non valida"
    w, h = b[56] | (b[58] & 0xF0) << 4, b[59] | (b[61] & 0xF0) << 4
    somma = "" if all(sum(b[i:i + 128]) % 256 == 0 for i in range(0, len(b), 128)) else ", somma di controllo sbagliata"
    return f"{len(b)} byte, modo preferito {w}x{h}, impronta {hashlib.sha256(b).hexdigest()[:12]}{somma}"


class Prova:
    def __init__(self, cartella):
        self.nome = os.path.basename(os.path.normpath(cartella))
        self.fatti = {}
        self.uscite = {}               # nome -> (stato, acceso, [modi])
        self.immagine = ""             # l'ultima riga di stato del monitor finto
        self.misura = ""               # WxH dell'ultima immagine
        self.nera = True
        self.luce = ""                # l'ultima riga «pannello: retroilluminazione ...» (solo kbl)
        self.finita = False
        self.manca_modello = False
        self._linux(righe(cartella, "serial.log"))
        self._scheda(righe(cartella, "igd.log"))
        esito = " ".join(righe(cartella, "esito")).split()
        self.secondi = esito[1] if len(esito) > 1 else "?"
        self.perche = ""
        if not self.finita:
            self.perche = ("il modello non c'è ancora" if self.manca_modello else
                           {"tempo": "tempo scaduto", "fermo": "QEMU si è fermato prima della fine"}.get(
                               esito[0] if esito else "", "manca «=== prova: fine»"))
        self.metti("prova", "arrivata in fondo" if self.finita else "NON finita: " + self.perche)

    def metti(self, gruppo, fatto):
        g = self.fatti.setdefault(gruppo, [])
        if fatto not in g:
            g.append(fatto)

    # --- il registro di Linux
    def _linux(self, tutte):
        dove, testa = "avvio", ""
        for r in tutte:
            m = re.search(r"=== prova: (.*)", r)
            if m:
                dove = m.group(1).strip()
                self.finita |= dove == "fine"
                continue
            if dove == "uscite" and not re.match(r"\[\s*\d+\.\d+\]", r):
                testa = self._uscite(r, testa)
                continue
            if dove == "gpu" and not re.match(r"\[\s*\d+\.\d+\]", r):
                self._gpu(r)
                continue
            self._kernel(r)

    def _uscite(self, r, testa):
        m = re.match(r"\S*/card\d+-(\S+) (connected|disconnected|unknown)\s*(enabled|disabled)?\s*(.*)", r)
        if m:
            nome, stato, acceso, modi = m.group(1), m.group(2), m.group(3) or "?", m.group(4).split()
            self.uscite[nome] = (stato, acceso, modi)
            self.metti("uscite", f"{nome}: {stato}, {acceso}")
            if modi:
                self.metti("uscite", f"{nome}: modi {' '.join(dict.fromkeys(modi))}")
            return testa
        m = re.match(r"edid \S*/card\d+-(\S+) ([0-9a-f]+)$", r)
        if m:
            self.metti("uscite", f"{m.group(1)}: EDID {leggi_edid(m.group(2))}")
            return testa
        m = re.match(r"retroilluminazione \S*/(\S+) (\d+) (\d+)", r)
        if m:
            self.metti("uscite", f"retroilluminazione {m.group(1)}: {m.group(2)} su {m.group(3)}")
            return testa
        m = re.match(r"motori \S+ (.*)", r)
        if m:
            for x in m.group(1).split():
                self.metti("motori", x)
            return testa
        # i915_display_info: ogni riga con davanti l'oggetto a cui appartiene; i numeri dei framebuffer cambiano
        s = re.sub(r"\bFB:\d+", "FB:N", re.sub(r"\s+", " ", r).strip())
        if not s or set(s) == {"-"}:
            return testa
        m = re.match(r"\[(CRTC|CONNECTOR|PLANE|ENCODER):[^\]]*\]", s)
        if m and not (m.group(1) == "CONNECTOR" and "status" not in s):
            testa = m.group(0)
            self.metti("i915_display_info", s)
        else:
            self.metti("i915_display_info", f"{testa} {s}".strip())
        return testa

    def _gpu(self, r):
        m = re.search(r"PROVA GPU \w+|gpu-prova non inclusa|niente /dev/dri", r)
        if m:
            self.metti("gpu", m.group(0))
        elif re.match(r"(execbuffer|attesa) ", r):
            self.metti("gpu", r.strip())

    def _kernel(self, r):
        if "[drm:" in r and "*ERROR*" not in r:
            return                                       # righe di drm.debug
        n = normalizza(r)
        if n.startswith("Call Trace"):
            self.metti("errori", "Call Trace")
        elif ERRORE.search(n):
            self.metti("errori", n)
        elif ("i915" in n or "[drm]" in n) and "+0x" not in r and not re.match(r"Modules linked|Kernel command|Command line", n):
            self.metti("messaggi di i915", n)

    # --- il registro della finta scheda
    def _scheda(self, tutte):
        stato, viste = "", []
        for r in tutte:
            if "modello sconosciuto" in r:
                self.manca_modello = True
            m = re.match(r"hml-igd: (.*)", r)
            if not m:
                continue
            t = m.group(1).strip()
            if t.startswith("monitor: contenuto"):
                m = re.match(r"monitor: contenuto (\d+x\d+) da \S+ \(tiling (\d+)\): (\d+)%", t)
                if m:
                    self.misura, self.nera = m.group(1), m.group(3) == "0"
                    tiling = m.group(2)
            elif t.startswith("monitor: "):
                self.immagine = t[9:]
                viste.append(self.immagine)
            elif t.startswith("pannello: retroilluminazione "):
                self.luce = t[len("pannello: retroilluminazione "):]
            elif t.startswith("stato "):
                stato = t.split(": ", 1)[-1]
            elif t.startswith("firmware: "):
                self.metti("firmware", re.sub(r"\b0x[0-9a-f]+", "INDIRIZZO", t[10:]))
            elif t.startswith("LSPCON: "):
                self.metti("LSPCON", t[8:])
            elif re.match(r"8086:[0-9A-Fa-f]{4} pronta", t):
                m = re.search(r"sull'uscita (\w+)", t)
                self.metti("scheda", t[:9] + (f", monitor sull'uscita {m.group(1)}" if m else ""))
            elif re.match(r"gt: (letture|lavori)|gt (letture|lavori|[RW] )|[RW] |AUX|GMBUS", t):
                continue
            elif t.startswith("gt: "):
                self.metti("motore finto", re.sub(r"\b\d+ comandi", "N comandi", re.sub(r"\b0x[0-9a-f]+", "N", t[4:])))
        self.metti("monitor", self.immagine or "nessuno lo ha guardato (serve screendump: HML_SOLO=1)")
        if self.immagine.startswith("IMMAGINE") and self.misura:
            self.metti("monitor", f"immagine {self.misura}, tiling {tiling}, {'NERA' if self.nera else 'con qualcosa di acceso'}")
        for v in viste[:-1]:
            self.metti("notizie", f"durante l'avvio il monitor ha detto: {v}")
        if self.luce:
            self.metti("monitor", f"retroilluminazione {self.luce}")
        self._stato(stato)

    def _stato(self, st):
        """«TA:DP ->B pipe+ piano+ TB:- pipe- piano- ... | DDI B+ C- | DPLL_CTRL2 x | LSPCON y»: solo quello che è acceso,
           così un modello che aggiunge un'uscita spenta alla riga non risulta diverso."""
        parti = [p.strip() for p in st.split("|")]
        acceso, uno = [], None
        for x in parti[0].split():
            m = re.match(r"T(\w+):(.+)", x)
            if m:
                uno = [m.group(1), m.group(2), "", "-", "-"]
                acceso.append(uno)
            elif uno and x.startswith("->"):
                uno[2] = x[2:]
            elif uno and x.startswith("pipe"):
                uno[3] = x[4:]
            elif uno and x.startswith("piano"):
                uno[4] = x[5:]
        for t, modo, porta, pipe, piano in acceso:
            if modo != "-" or "+" in pipe or "+" in piano:
                self.metti("stato finale", f"transcoder {t}: {modo}{' sull' + chr(39) + 'uscita ' + porta if porta else ''}, "
                                           f"pipe{pipe} piano{piano}")
        for p in parti[1:]:
            if p.startswith("DDI"):
                for x in p.split()[1:]:
                    if x.endswith("+"):
                        self.metti("stato finale", f"buffer DDI {x[:-1]} acceso")
            elif p:
                self.metti("stato finale", p)

    # --- riassunto
    def riassunto(self):
        if not self.finita:
            return f"NON finita ({self.perche})"
        vive = [f"{n} {m[0] if m else 'senza modi'}{'' if a == 'enabled' else ' (spenta)'}"
                for n, (s, a, m) in self.uscite.items() if s == "connected"]
        gpu = next((g for g in self.fatti.get("gpu", []) if "GPU" in g or "gpu" in g or "/dev" in g), "PROVA GPU assente")
        return "; ".join([", ".join(vive) or "nessuna uscita collegata", self.immagine or "monitor non guardato", gpu,
                          f"{len(self.fatti.get('motori', []))} motori", f"{len(self.fatti.get('errori', []))} errori o avvisi"])


def differenze(a, b):
    """[(gruppo, solo nella prima, solo nella seconda)]"""
    fuori = []
    for g in list(dict.fromkeys([*a.fatti, *b.fatti])):
        x, y = a.fatti.get(g, []), b.fatti.get(g, [])
        if g not in INFORMATIVI and set(x) != set(y):
            fuori.append((g, [f for f in x if f not in y], [f for f in y if f not in x]))
    return fuori


def mancanze_kbl(p):
    """Che cosa manca perché il pannello del portatile sia acceso da i915 (elenco vuoto = tutto a posto)."""
    if not p.finita:
        return [f"la prova non è finita: {p.perche}"]
    edp = {n: u for n, u in p.uscite.items() if n.startswith("eDP")}
    no = []
    if not edp:
        no.append("i915 non ha creato nessuna uscita eDP")
    elif not any(s == "connected" for s, _, _ in edp.values()):
        no.append("il pannello eDP non risulta collegato")
    else:
        if not any(s == "connected" and PANNELLO in m for s, _, m in edp.values()):
            no.append(f"il pannello eDP non ha il modo {PANNELLO}")
        if not any(s == "connected" and a == "enabled" for s, a, _ in edp.values()):
            no.append("i915 non ha acceso il pannello eDP")
    if not p.immagine.startswith("IMMAGINE"):
        no.append(f"niente immagine sul monitor finto ({p.immagine or 'nessuno lo ha guardato'})")
    elif p.misura != PANNELLO:
        no.append(f"l'immagine è {p.misura or 'di misura ignota'}, non {PANNELLO}")
    elif p.nera:
        no.append("l'immagine è tutta nera")
    if not p.luce.startswith("accesa"):
        no.append(f"la retroilluminazione non è accesa ({p.luce or 'la scheda non ne parla'})")
    return no


def elenco(p):
    for g, ff in p.fatti.items():
        print(f"{g}:")
        for f in ff:
            print(f"  {f}")


def main(arg):
    if len(arg) == 2 and arg[0] == "fatti":
        p = Prova(arg[1])
        print(p.riassunto())
        elenco(p)
        return 0
    if len(arg) == 3 and arg[0] == "uguali":
        a, b = Prova(arg[1]), Prova(arg[2])
        ferme = [p for p in (a, b) if not p.finita]
        if ferme:
            print("NON CONFRONTABILI: " + "; ".join(f"{p.nome} non finita ({p.perche})" for p in ferme))
            return 2
        d = differenze(a, b)
        quanti = sum(len(f) for g, f in a.fatti.items() if g not in INFORMATIVI)
        if not d:
            print(f"UGUALI: {quanti} fatti su {quanti}")
            return 0
        print(f"DIVERSE: {sum(len(x) + len(y) for _, x, y in d)} fatti ({', '.join(g for g, _, _ in d)})")
        for g, x, y in d:
            print(f"{g}:")
            for f in x:
                print(f"  solo {a.nome}: {f}")
            for f in y:
                print(f"  solo {b.nome}: {f}")
        return 1
    if len(arg) == 2 and arg[0] == "kbl":
        p = Prova(arg[1])
        if p.manca_modello:
            print("NON C'È ANCORA: questo hml-igd non conosce modello=kbl")
            return 3
        no = mancanze_kbl(p)
        fw = p.fatti.get("firmware", [])
        print(f"PANNELLO ACCESO: {p.riassunto()}" if not no else f"NIENTE PANNELLO: {'; '.join(no)}")
        print("firmware: " + ("; ".join(fw) if fw else "non ha acceso niente"))
        return 1 if no else 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    for flusso in (sys.stdout, sys.stderr):
        flusso.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
