"""Modalità di prova dell'installatore grafico: tutto come davvero, ma senza macOS 27 e senza scrivere sui dischi.

Serve per vedere e fotografare l'installatore in una macchina virtuale con dischi finti (parametro di avvio
hml.installatore=prova, o HML_INSTALLATORE_PROVA=1). I dischi sono quelli veri del computer (install_targets,
disk_identity: le stesse funzioni), ma macOS 27 risulta «pronto» e «scrivi» fa solo finta: i passi avanzano da soli
in qualche decina di secondi e sul disco non si scrive niente. /api/stato ha "prova": true e la pagina lo dice.
"""

from __future__ import annotations

import threading
import time

import hmlanathema as hana
import hmlsys as hs

# i passi di «scrivi» come li conta il riepilogo di costruisci-in-alpine.sh, con la durata finta in secondi
STEPS = [("usb-controllo", 3), ("usb-disco", 12), ("usb-password", 3), ("usb-italiano", 3), ("usb-processori", 2),
         ("usb-disco-intero", 4), ("usb-installato", 2)]


class ProvaHana:
    """hana con macOS «pronto» e scritture finte. Tutto il resto passa a hmlanathema."""

    def __init__(self, real=hana, speed: float = 1.0):
        self._real = real
        self._speed = speed
        self._lock = threading.Lock()
        self._started = 0.0
        self._stopped = False
        self._dev = ""
        self.prova = True

    def __getattr__(self, name):
        return getattr(self._real, name)

    # macOS 27 «c'è»
    def _mounted(self, path) -> bool:
        return True if str(path) == str(self._real.area_mnt()) else self._real._mounted(path)

    def stick_copy_part(self) -> str:
        return ""

    def on_stick(self) -> bool:
        return True

    def built(self) -> bool:
        return True

    def requirements(self, online=None):
        return self._real.requirements(online=False if online is None else online)

    def intel_state(self) -> dict:
        return {}

    def intel_refused(self) -> str:
        return ""

    def drivers_space(self, *_a, **_k) -> str:
        return ""

    def assist_available(self) -> bool:
        return True

    def copy_login(self):
        return "hackmate", ""

    def macos_login(self):
        return ("hackmate",)

    def disk_login(self):
        return "hackmate", self._real.LOGIN_BASE, "base"

    def disk_whole(self) -> dict:
        return {"state": "ok", "free": 0} if self._finished() else {"state": "", "free": 0}

    def load_state(self) -> dict:
        return {"phase": "scrivi" if self._started else "", "stick": True}

    def written_drivers(self) -> dict:
        return {"disco": self._dev} if self._finished() else {}

    # scrittura finta
    def _elapsed(self) -> float:
        return (time.time() - self._started) * self._speed if self._started else 0.0

    def _finished(self) -> bool:
        return bool(self._started) and not self._stopped and self._elapsed() >= sum(s for _n, s in STEPS)

    def running(self) -> bool:
        return bool(self._started) and not self._stopped and not self._finished()

    def start(self, phase: str, *args: str, **kw) -> tuple[bool, str]:
        with self._lock:
            if self.running():
                return False, "Una costruzione è già in corso."
            if phase != "scrivi":
                return False, "Nella modalità di prova si prova solo l'installazione."
            self._dev, self._started, self._stopped = (args[0] if args else ""), time.time(), False
            extra = kw.get("extra") or {}
            hs.log(f"installatore prova: scrittura FINTA su {self._dev} (misura {extra.get('HML_DISCO_MISURA')}, "
                   f"processori {extra.get('HML_CPUS')}): sul disco non si scrive niente")
            return True, ""

    def start_intel(self, *_a, **_k) -> tuple[bool, str]:
        return False, "Nella modalità di prova i driver non si aggiungono."

    def remove_intel(self) -> tuple[bool, str]:
        return True, ""

    def stop(self) -> None:
        self._stopped = True

    def progress(self) -> dict:
        done, t, current = [], self._elapsed(), ""
        for name, secs in STEPS:
            if not self._started:
                break
            if t >= secs:
                done.append((name, "OK", max(1, secs // 3)))
                t -= secs
            else:
                current = name if not self._stopped else ""
                break
        failed = "usb-disco" if self._stopped and len(done) < len(STEPS) else ""
        tail = [f"=== [prova] {n}" for n, _r, _m in done] + ([f"=== [prova] {current}"] if current else [])
        if self._finished():
            tail.append("=== [prova] fatto: disco scritto (FINTO, modalità di prova)")
        return {"done": done, "current": current, "failed": failed, "tail": tail[-12:], "finished": self._finished(),
                "running": self.running()}
