#!/usr/bin/env python3
"""Avvia uno strumento a tutto schermo e, intanto, tiene in un file di testo quello che si vede.

    python3 hmlschermo.py FILE COMANDO [ARGOMENTI...]

Serve alla modalità assistita: HackMate e Stambha non scrivono un registro di ciò che mostrano. Lo strumento gira in un
terminale finto: tasti, colori, mouse e dimensioni passano tali e quali, il codice di uscita è il suo. Se qualcosa non
va prima di partire, lo strumento viene avviato direttamente, senza copia.

Schermo interpreta solo i comandi che servono a sapere quale carattere sta dove; colori e stili si ignorano.
"""

from __future__ import annotations

import codecs
import os
import re
import select
import signal
import sys
import time
import unicodedata

_SEQUENZA = re.compile(r"\x1b(?:\[([0-?]*)[ -/]*([@-~])|[\]PX^_][^\x07\x1b]*(?:\x07|\x1b\\)|[ -/]+[0-~]|([0-Z\\^-~]))")
_INCOMPLETA = re.compile(r"\x1b(?:\[[0-?]*[ -/]*|[\]PX^_][^\x07\x1b]*\x1b?|[ -/]*)?\Z")


class Schermo:
    def __init__(self, righe: int = 24, colonne: int = 80) -> None:
        self.resto = ""
        self.salvato = (0, 0)
        self.righe, self.colonne = max(1, righe), max(1, colonne)
        self._pulito()

    def _pulito(self) -> None:
        self.celle = [[" "] * self.colonne for _ in range(self.righe)]
        self.r = self.c = 0
        self.alto, self.basso = 0, self.righe - 1

    def ridimensiona(self, righe: int, colonne: int) -> None:
        if righe > 0 and colonne > 0 and (righe, colonne) != (self.righe, self.colonne):
            vecchie = self.celle
            self.righe, self.colonne = righe, colonne
            r, c = self.r, self.c
            self._pulito()
            for i, riga in enumerate(vecchie[:righe]):
                self.celle[i][:len(riga[:colonne])] = riga[:colonne]
            self.r, self.c = min(r, righe - 1), min(c, colonne - 1)

    def testo(self) -> str:
        return "\n".join("".join(riga).rstrip() for riga in self.celle).rstrip()

    def scrivi(self, dati: str) -> None:
        dati = self.resto + dati
        self.resto = ""
        i = 0
        while i < len(dati):
            ch = dati[i]
            if ch == "\x1b":
                m = _SEQUENZA.match(dati, i)
                if m:
                    if m.group(2):
                        self._csi(m.group(1), m.group(2))
                    elif m.group(3):
                        self._esc(m.group(3))
                    i = m.end()
                    continue
                if len(dati) - i < 4096 and _INCOMPLETA.match(dati, i):
                    self.resto = dati[i:]       # il seguito arriva con la prossima lettura
                    return
                i += 1
                continue
            i += 1
            if ch == "\n" or ch in "\x0b\x0c":
                self._giu()
            elif ch == "\r":
                self.c = 0
            elif ch == "\b":
                self.c = max(0, min(self.c, self.colonne) - 1)
            elif ch == "\t":
                self.c = min(self.colonne - 1, (self.c // 8 + 1) * 8)
            elif ch >= " " and ch != "\x7f":
                self._metti(ch)

    def _metti(self, ch: str) -> None:
        if unicodedata.combining(ch) or ch in "\u200d\ufe0e\ufe0f":
            return
        largo = 2 if unicodedata.east_asian_width(ch) in "WF" else 1
        if self.c + largo > self.colonne:
            self.c = 0
            self._giu()
        riga = self.celle[self.r]
        riga[self.c] = ch
        if largo == 2 and self.c + 1 < self.colonne:
            riga[self.c + 1] = ""
        self.c += largo                 # può valere «colonne»: si va a capo solo col carattere dopo

    def _giu(self) -> None:
        if self.r == self.basso:
            self._scorri(self.alto, 1)
        elif self.r < self.righe - 1:
            self.r += 1

    def _scorri(self, da: int, quante: int) -> None:
        """Righe da «da» al fondo della zona: in su se quante > 0, in giù se < 0."""
        for _ in range(min(abs(quante), self.righe)):
            if quante > 0:
                del self.celle[da]
                self.celle.insert(self.basso, [" "] * self.colonne)
            else:
                del self.celle[self.basso]
                self.celle.insert(da, [" "] * self.colonne)

    def _esc(self, cosa: str) -> None:
        if cosa == "c":
            self._pulito()
        elif cosa == "7":
            self.salvato = (self.r, self.c)
        elif cosa == "8":
            self._vai(*self.salvato)
        elif cosa == "D":
            self._giu()
        elif cosa == "E":
            self.c = 0
            self._giu()
        elif cosa == "M":
            if self.r == self.alto:
                self._scorri(self.alto, -1)
            else:
                self.r = max(0, self.r - 1)

    def _vai(self, r: int, c: int) -> None:
        self.r, self.c = max(0, min(r, self.righe - 1)), max(0, min(c, self.colonne - 1))

    def _csi(self, argomenti: str, cosa: str) -> None:
        if argomenti[:1] in ("?", "<", ">", "="):
            if argomenti in ("?1049", "?47", "?1047") and cosa in "hl":
                self._pulito()          # schermo alternativo: si riparte da vuoto
            return
        numeri = [int(x) if x.isdigit() else 0 for x in argomenti.split(";")]
        n = min(max(1, numeri[0]), 9999)
        c = min(self.c, self.colonne - 1)
        riga = self.celle[self.r]
        if cosa in "Hf":
            self._vai(n - 1, (numeri[1] if len(numeri) > 1 else 1) - 1)
        elif cosa == "A":
            self._vai(self.r - n, c)
        elif cosa in "Be":
            self._vai(self.r + n, c)
        elif cosa in "Ca":
            self._vai(self.r, c + n)
        elif cosa == "D":
            self._vai(self.r, c - n)
        elif cosa == "E":
            self._vai(self.r + n, 0)
        elif cosa == "F":
            self._vai(self.r - n, 0)
        elif cosa in "G`":
            self._vai(self.r, n - 1)
        elif cosa == "d":
            self._vai(n - 1, c)
        elif cosa == "K":
            da, a = {0: (c, self.colonne), 1: (0, c + 1)}.get(numeri[0], (0, self.colonne))
            riga[da:a] = [" "] * (a - da)
        elif cosa == "J":
            self._csi(argomenti, "K") if numeri[0] in (0, 1) else None
            quali = {0: range(self.r + 1, self.righe), 1: range(self.r)}.get(numeri[0], range(self.righe))
            for i in quali:
                self.celle[i] = [" "] * self.colonne
        elif cosa == "X":
            a = min(self.colonne, c + n)
            riga[c:a] = [" "] * (a - c)
        elif cosa == "P":
            a = min(self.colonne, c + n)
            del riga[c:a]
            riga += [" "] * (a - c)
        elif cosa == "@":
            riga[c:c] = [" "] * min(n, self.colonne - c)
            del riga[self.colonne:]
        elif cosa == "S":
            self._scorri(self.alto, n)
        elif cosa == "T":
            self._scorri(self.alto, -n)
        elif cosa in "LM" and self.alto <= self.r <= self.basso:
            self._scorri(self.r, n if cosa == "M" else -n)
        elif cosa == "r":
            alto, basso = n - 1, min((numeri[1] if len(numeri) > 1 else 0) or self.righe, self.righe) - 1
            if alto < basso:
                self.alto, self.basso = alto, basso
                self._vai(0, 0)
        elif cosa == "s":
            self.salvato = (self.r, self.c)
        elif cosa == "u":
            self._vai(*self.salvato)


def _salva(file: str, testo: str) -> None:
    try:
        with open(file + ".nuovo", "w", encoding="utf-8") as fh:
            fh.write(testo)
        os.replace(file + ".nuovo", file)
    except OSError:
        pass                            # la copia è un di più: lo strumento va avanti


def _tutto(fd: int, dati: bytes) -> None:
    while dati:
        dati = dati[os.write(fd, dati):]


def avvia(file: str, comando: list[str], ogni: float = 2.0) -> int:
    import fcntl
    import pty
    import struct
    import termios
    import tty

    prima = termios.tcgetattr(0)
    misura = fcntl.ioctl(0, termios.TIOCGWINSZ, b"\0" * 8)
    righe, colonne = struct.unpack("HHHH", misura)[:2]
    schermo = Schermo(righe or 24, colonne or 80)

    pid, capo = pty.fork()
    if pid == 0:
        try:
            fcntl.ioctl(0, termios.TIOCSWINSZ, misura)
            os.execvp(comando[0], comando)
        finally:
            os._exit(127)

    cambiata = [False]

    def dimensioni(_segnale, _quadro) -> None:
        cambiata[0] = True

    signal.signal(signal.SIGWINCH, dimensioni)
    decodifica = codecs.getincrementaldecoder("utf-8")("replace")
    leggi_da, ultimo, mostrato = [0, capo], 0.0, None
    try:
        tty.setraw(0)
        while True:
            if cambiata[0]:
                cambiata[0] = False
                nuova = fcntl.ioctl(0, termios.TIOCGWINSZ, b"\0" * 8)
                fcntl.ioctl(capo, termios.TIOCSWINSZ, nuova)
                schermo.ridimensiona(*struct.unpack("HHHH", nuova)[:2])
            pronti = select.select(leggi_da, [], [], 0.5)[0]
            if capo in pronti:
                try:
                    dati = os.read(capo, 65536)
                except OSError:         # EIO: lo strumento si è chiuso
                    dati = b""
                if not dati:
                    break
                _tutto(1, dati)
                try:
                    schermo.scrivi(decodifica.decode(dati))
                except Exception:  # noqa: BLE001 - una sequenza mai vista non deve chiudere HackMate
                    schermo.resto = ""
            if 0 in pronti:
                dati = os.read(0, 4096)
                if dati:
                    _tutto(capo, dati)
                else:
                    leggi_da.remove(0)
            if time.monotonic() - ultimo >= ogni:
                ultimo = time.monotonic()
                ora = schermo.testo()
                if ora != mostrato:
                    mostrato = ora
                    _salva(file, ora)
    finally:
        termios.tcsetattr(0, termios.TCSAFLUSH, prima)
        _salva(file, schermo.testo() or mostrato or "")
        os.close(capo)
    esito = os.waitpid(pid, 0)[1]
    return os.waitstatus_to_exitcode(esito) if os.WIFEXITED(esito) else 128 + os.WTERMSIG(esito)


def main() -> int:
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    try:
        import termios
        termios.tcgetattr(0)
    except Exception:  # noqa: BLE001 - nessun terminale: niente copia
        os.execvp(sys.argv[2], sys.argv[2:])
    return avvia(sys.argv[1], sys.argv[2:])


if __name__ == "__main__":
    sys.exit(main())
