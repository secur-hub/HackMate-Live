"""Terminali di root per l'installatore grafico: una shell (bash -l) in uno pseudo-terminale (modulo pty) per finestra.

La pagina (web/terminale.js) legge l'uscita con richieste lunghe (long polling) e manda i tasti con POST, sempre con il
token del servizio (installatore_web.py). Qui niente rete: solo processi e descrittori.

- ogni terminale ha un numero casuale, un processo (gruppo a sé, sessione nuova, terminale di controllo il pty) e un
  registro dell'uscita: gli ultimi MAX_BUFFER byte con la loro posizione assoluta, così una lettura riprende da dove era;
- leggi(da) aspetta fino a ATTESA secondi che arrivi qualcosa dopo la posizione «da»;
- chiudi() manda SIGHUP al gruppo, poi SIGKILL se dopo 1 secondo è ancora vivo, e raccoglie il processo;
- al massimo MAX_TERMINALI insieme; chiudi_tutti() quando il servizio esce.
"""

from __future__ import annotations

import errno
import fcntl
import os
import pty
import secrets
import shutil
import signal
import struct
import subprocess
import termios
import threading
import time

MAX_TERMINALI = 4
MAX_BUFFER = 1 << 20          # 1 MB di uscita tenuta per terminale
ATTESA = 20.0                 # secondi di una lettura lunga senza novità
MAX_SCRITTURA = 64 * 1024


def _ambiente(cartella: str) -> dict:
    env = {k: v for k, v in os.environ.items() if not k.startswith(("HML_INSTALLATORE", "WAYLAND", "WEBKIT", "GDK", "XDG_"))}
    env.update({"TERM": "xterm-256color", "COLORTERM": "truecolor", "HOME": "/root", "USER": "root", "LOGNAME": "root",
                "SHELL": "/bin/bash", "LANG": env.get("LANG", "C.UTF-8") or "C.UTF-8", "HML_TERMINALE": "1",
                "PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin", "PWD": cartella})
    env.pop("LC_ALL", None) if env.get("LC_ALL") == "C" else None
    return env


class Terminale:
    def __init__(self, comando: list[str], righe: int, colonne: int, cartella: str = "/root"):
        self.id = secrets.token_hex(8)
        self.comando = comando
        self._buf = bytearray()
        self._base = 0                     # posizione assoluta del primo byte di _buf
        self._cond = threading.Condition()
        self.chiuso = False
        self.codice: int | None = None
        self.ultimo = time.monotonic()
        cartella = cartella if os.path.isdir(cartella) and os.access(cartella, os.X_OK) else "/"     # /root: solo da root
        env = _ambiente(cartella)
        setsid = shutil.which("setsid")
        if setsid:
            # il servizio ha più fili: niente fork() fatto in Python. subprocess avvia «setsid -c», che fa una sessione
            # nuova con il pty come terminale di controllo (serve a Ctrl+C e al controllo dei lavori di bash) e poi la shell
            fd, lato = pty.openpty()
            try:
                p = subprocess.Popen([setsid, "-c", *comando], stdin=lato, stdout=lato, stderr=lato, cwd=cartella, env=env,
                                     close_fds=True)
            finally:
                os.close(lato)
            pid = p.pid
            p.returncode = 0               # il processo lo raccoglie _raccogli con waitpid, non Popen
        else:
            pid, fd = pty.fork()
            if pid == 0:                   # figlio: il pty è già stdin/stdout/stderr e terminale di controllo
                try:
                    os.chdir(cartella)
                    os.execvpe(comando[0], comando, env)
                finally:
                    os._exit(127)
        self.pid, self.fd = pid, fd
        self.misura(righe, colonne)
        self._lettore = threading.Thread(target=self._leggi_pty, daemon=True, name=f"terminale-{self.id}")
        self._lettore.start()

    # -- dal processo ---------------------------------------------------------------------------
    def _leggi_pty(self) -> None:
        while True:
            try:
                dati = os.read(self.fd, 65536)
            except OSError as exc:
                if exc.errno == errno.EINTR:
                    continue
                dati = b""                 # EIO: il processo ha chiuso il terminale
            if not dati:
                break
            with self._cond:
                self._buf += dati
                if len(self._buf) > MAX_BUFFER:
                    via = len(self._buf) - MAX_BUFFER
                    del self._buf[:via]
                    self._base += via
                self._cond.notify_all()
        self._raccogli(attendi=True)
        self._chiudi_fd()

    def _chiudi_fd(self) -> None:
        with self._cond:
            fd, self.fd = self.fd, -1
        if fd >= 0:
            try:
                os.close(fd)
            except OSError:
                pass

    def _raccogli(self, attendi: bool = False) -> None:
        with self._cond:
            if self.codice is not None:
                return
        fine = time.monotonic() + (3 if attendi else 0)
        while True:
            try:
                pid, stato = os.waitpid(self.pid, 0 if attendi and time.monotonic() < fine else os.WNOHANG)
            except ChildProcessError:
                pid, stato = self.pid, 0
            if pid:
                with self._cond:
                    self.codice = os.waitstatus_to_exitcode(stato) if stato else 0
                    self.chiuso = True
                    self._cond.notify_all()
                return
            if not attendi or time.monotonic() >= fine:
                return
            time.sleep(0.05)

    # -- dalla pagina ---------------------------------------------------------------------------
    def leggi(self, da: int, attesa: float = ATTESA) -> dict:
        self.ultimo = time.monotonic()
        with self._cond:
            fine = time.monotonic() + max(0.0, attesa)
            while self._base + len(self._buf) <= da and not self.chiuso:
                resta = fine - time.monotonic()
                if resta <= 0:
                    break
                self._cond.wait(resta)
            perso = da < self._base
            inizio = max(da, self._base)
            fino = self._base + len(self._buf)
            if inizio > fino:              # la pagina chiede più avanti di quello che c'è (terminale nuovo dopo un ricarico)
                inizio = fino
            dati = bytes(self._buf[inizio - self._base:])
            return {"da": inizio, "fino": fino, "dati": dati, "perso": perso, "chiuso": self.chiuso, "codice": self.codice}

    def scrivi(self, dati: bytes) -> None:
        if self.chiuso:
            return
        self.ultimo = time.monotonic()
        vista = memoryview(dati)
        while vista:
            try:
                n = os.write(self.fd, vista)
            except OSError as exc:
                if exc.errno in (errno.EINTR, errno.EAGAIN):
                    time.sleep(0.01)
                    continue
                return
            vista = vista[n:]

    def misura(self, righe: int, colonne: int) -> None:
        righe, colonne = max(2, min(int(righe), 500)), max(10, min(int(colonne), 1000))
        try:
            fcntl.ioctl(self.fd, termios.TIOCSWINSZ, struct.pack("HHHH", righe, colonne, 0, 0))
        except OSError:
            pass
        self.righe, self.colonne = righe, colonne

    def chiudi(self) -> None:
        if self.codice is None:
            for sig, aspetta in ((signal.SIGHUP, 1.0), (signal.SIGKILL, 1.0)):
                try:
                    os.killpg(self.pid, sig)
                except (ProcessLookupError, PermissionError):
                    try:
                        os.kill(self.pid, sig)
                    except (ProcessLookupError, PermissionError):
                        pass
                fine = time.monotonic() + aspetta
                while time.monotonic() < fine:
                    self._raccogli()
                    if self.codice is not None:
                        break
                    time.sleep(0.05)
                if self.codice is not None:
                    break
        self._raccogli()
        self._lettore.join(1.0)
        if self._lettore.is_alive():      # un processo rimasto in giro tiene aperto il terminale: si chiude da qui
            self._chiudi_fd()
        with self._cond:
            self.chiuso = True
            self._cond.notify_all()


class Terminali:
    """L'insieme dei terminali aperti dalla pagina."""

    def __init__(self, comando: list[str] | None = None):
        # bash -l come chiede la pagina; se manca (una live costruita senza il pacchetto) la shell di busybox
        self.comando = comando or (["/bin/bash", "-l"] if os.access("/bin/bash", os.X_OK) else ["/bin/sh", "-l"])
        self._t: dict[str, Terminale] = {}
        self._lock = threading.Lock()

    def apri(self, righe: int = 24, colonne: int = 80, cartella: str = "/root") -> Terminale:
        with self._lock:
            for k in [k for k, t in self._t.items() if t.chiuso]:
                self._t.pop(k)
            if len(self._t) >= MAX_TERMINALI:
                raise OverflowError("troppi terminali")
            t = Terminale(self.comando, righe, colonne, cartella)
            self._t[t.id] = t
            return t

    def prendi(self, tid: str) -> Terminale | None:
        with self._lock:
            return self._t.get(str(tid))

    def chiudi(self, tid: str) -> bool:
        with self._lock:
            t = self._t.pop(str(tid), None)
        if t:
            t.chiudi()
        return bool(t)

    def elenco(self) -> list[dict]:
        with self._lock:
            return [{"id": t.id, "chiuso": t.chiuso, "righe": t.righe, "colonne": t.colonne} for t in self._t.values()]

    def chiudi_tutti(self) -> None:
        with self._lock:
            tutti, self._t = list(self._t.values()), {}
        fili = [threading.Thread(target=t.chiudi, daemon=True) for t in tutti]     # insieme: chi chiude aspetta poco
        for f in fili:
            f.start()
        for f in fili:
            f.join(3)
