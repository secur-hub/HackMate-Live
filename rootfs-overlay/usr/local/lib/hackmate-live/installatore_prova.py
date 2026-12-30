"""Modalità di prova dell'installatore grafico: tutto come davvero, ma senza macOS 27 e senza scrivere sui dischi.

Serve per vedere e fotografare l'installatore in una macchina virtuale con dischi finti (parametro di avvio
hml.installatore=prova, o HML_INSTALLATORE_PROVA=1). I dischi sono quelli veri del computer (install_targets,
disk_identity: le stesse funzioni), ma macOS 27 risulta «pronto» e «scrivi» fa solo finta: i passi avanzano da soli
in qualche decina di secondi e sul disco non si scrive niente. /api/stato ha "prova": true e la pagina lo dice.
"""

from __future__ import annotations

import tempfile
import threading
import time
from pathlib import Path

import hmlanathema as hana
import hmlsys as hs

SECONDS_PER_MINUTE = 3       # un «minuto» dei passi previsti dura 3 secondi

# Solo per le prove in macchina virtuale, che non ha una grafica Intel: con hml.prova_pc=nuc8 (HML_INSTALLATORE_PROVA_PC)
# la modalità di prova fa finta che la grafica, la rete, il Wi-Fi e l'audio siano quelli di un NUC8 (lo stesso intel_plan()
# che la guida darebbe lì), così il percorso automatico arriva fino a «Impostazioni installazione». La pagina lo dice
# (/api/stato «prova»); dischi, rete vera della live e rapporto restano quelli della macchina virtuale.
PROVA_PC = {
    "nuc8": {"model": "cfl", "platform": "", "hdmi": "no", "name": "Iris Plus 655", "laptop": False, "simulated": True,
             "metal": "desktop", "memory": "", "needs_mb": 0, "stolen_mb": 64, "network": "anawifi",
             "network_id": "8086:15be", "wifi": "9df0", "wifi_driver": "anathema", "audio": "ioaudiohda",
             "audio_codec": "Realtek ALC233", "opengl": True},
}


class ProvaHana:
    """hana con macOS «pronto» e scritture finte. Tutto il resto passa a hmlanathema."""

    def __init__(self, real=hana, speed: float = 1.0, pc: str = ""):
        self._real = real
        self._pc = dict(PROVA_PC.get(pc) or {})
        self._speed = speed
        self._lock = threading.Lock()
        self._started = 0.0
        self._stopped = False
        self._dev = ""
        self._steps: list[tuple[str, int]] = []
        self._phase = ""
        self._on: dict = {}
        self._history: list[tuple[str, str, int]] = []      # i passi delle fasi finte di prima (driver, poi scrittura)
        self._work = Path(tempfile.mkdtemp(prefix="hml-prova-"))
        (self._work / "logs").mkdir()
        self.prova = True

    def __getattr__(self, name):
        return getattr(self._real, name)

    # macOS 27 «c'è»
    def work_dir(self) -> Path:
        return self._work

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
        if self._phase == "intel" and self._finished():
            return dict(self._on)
        return dict(self._on) if self._phase == "scrivi" else {}

    def intel_plan(self) -> dict:
        return dict(self._pc) if self._pc else self._real.intel_plan()

    def opengl_space(self, *_a, **_k) -> str:
        return "" if self._pc else self._real.opengl_space(*_a, **_k)

    def intel_ready(self, *_a, **_k) -> bool:
        return True      # come sulla chiavetta completa: i driver di questa scheda sono pronti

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
        return {"phase": self._phase, "stick": True}

    def written_drivers(self) -> dict:
        return {"disco": self._dev} if self._finished() else {}

    # scrittura finta
    def _elapsed(self) -> float:
        return (time.time() - self._started) * self._speed if self._started else 0.0

    def _finished(self) -> bool:
        return bool(self._started) and not self._stopped and self._elapsed() >= sum(s for _n, s in self._steps)

    def running(self) -> bool:
        return bool(self._started) and not self._stopped and not self._finished()

    def _begin(self, phase: str, steps: list[tuple[str, int]]) -> None:
        if self._started and self._finished():
            self._history += self.progress()["done"]
        self._phase, self._steps, self._started, self._stopped = phase, steps, time.time(), False

    def start(self, phase: str, *args: str, **kw) -> tuple[bool, str]:
        with self._lock:
            if self.running():
                return False, "Una costruzione è già in corso."
            if phase != "scrivi":
                return False, "Nella modalità di prova si prova solo l'installazione."
            extra = kw.get("extra") or {}
            from installatore_web import planned_steps
            plan = planned_steps(extra.get("HML_DOVE") or "intero", {"metal": self._on.get("metal") == "1"},
                                 "HML_WIFI_SSID" in extra, "HML_NEL_DISCO" in extra)
            self._dev = args[0] if args else ""
            self._begin("scrivi", [(name, minutes * SECONDS_PER_MINUTE) for name, minutes in plan
                                   if not name.startswith(("intel-", "metal-"))])
            hs.log(f"installatore prova: scrittura FINTA su {self._dev} (misura {extra.get('HML_DISCO_MISURA')}, "
                   f"processori {extra.get('HML_CPUS')}): sul disco non si scrive niente")
            return True, ""

    def start_intel(self, plan: dict, network="0", licenses: bool = False, metal: bool = False, audio: str = "",
                    opengl: bool = False, laptop=None) -> tuple[bool, str]:
        with self._lock:
            if self.running():
                return False, "Una costruzione è già in corso."
            self._on = {"modello": plan.get("model", ""), "piattaforma": plan.get("platform", ""),
                        "rete": str(network), "audio": audio, "metal": "1" if metal else "0",
                        "opengl": "1" if opengl else "0", "portatile": "0" if laptop == "0" else ""}
            steps = [("intel-driver", (5 if licenses else 2) * SECONDS_PER_MINUTE)] \
                + ([("metal-pezzi", 2 * SECONDS_PER_MINUTE)] if metal else []) \
                + ([("intel-opengl", 3 * SECONDS_PER_MINUTE)] if opengl else [])
            self._licenses = licenses
            self._begin("intel", steps)
            hs.log("installatore prova: driver FINTI (prova)")
            return True, ""

    def remove_intel(self) -> tuple[bool, str]:
        return True, ""

    def release_disk(self, disk: dict) -> tuple[bool, str]:
        hs.log(f"installatore prova: partizioni aperte di {disk.get('dev')} NON chiuse (prova)")
        return True, ""

    def open_stick_copy(self, part: str = "") -> tuple[bool, str]:
        return True, ""

    # le altre scritture della pagina completa (F36): solo finte
    def _finto(self, what: str) -> tuple[bool, str]:
        hs.log(f"installatore prova: {what} NON fatto (prova)")
        return True, "(prova: niente scritto)"

    def open_area(self, dev: str, fstype: str) -> tuple[bool, str]:
        return self._finto(f"area di lavoro su {dev}")

    def bootstrap(self) -> tuple[bool, str]:
        return True, ""

    def source(self) -> tuple[bool, str]:
        return True, ""

    def start_import(self, copy: dict, password: str) -> tuple[bool, str]:
        return self._finto("importazione della copia")

    def start_import_url(self, url: str, kind: str, password: str) -> tuple[bool, str]:
        return self._finto("importazione della copia")

    def cpu_try(self, dev: str, value: str = "tutti") -> tuple[bool, str]:
        return self._finto(f"processori su {dev}")

    def cpu_keep(self, dev: str, value: str = "tutti") -> tuple[bool, str]:
        return self._finto(f"processori su {dev}")

    def cpu_cancel(self, dev: str) -> tuple[bool, str]:
        return self._finto(f"processori su {dev}")

    def cpu_back(self, dev: str) -> tuple[bool, str]:
        return self._finto(f"processori su {dev}")

    def copy_assist(self, part: str, fstype: str = "vfat") -> tuple[bool, str]:
        return self._finto(f"HackMate Assistenza su {part}")

    def wait_set(self, dev: str, want: str) -> tuple[bool, str]:
        return self._finto(f"pause dello schermo su {dev}")

    def stop(self) -> None:
        self._stopped = True

    def progress(self) -> dict:
        done, t, current = [], self._elapsed(), ""
        for name, secs in self._steps:
            if not self._started:
                break
            if t >= secs:
                done.append((name, "OK", max(1, secs // 3)))
                t -= secs
            else:
                current = name if not self._stopped else ""
                break
        failed = ""
        # il riepilogo finto, come lo scrive costruisci-in-alpine.sh: il servizio lo usa per contare i passi nuovi
        hs.write(self._work / "logs/riepilogo.txt", "".join(f"{n:<28} {r}  {m:4d} min\n"
                                                            for n, r, m in self._history + done))
        done = self._history + done
        tail = [f"=== [prova] {n}" for n, _r, _m in done] + ([f"=== [prova] {current}"] if current else [])
        if current == "intel-driver" and getattr(self, "_licenses", False):
            # come chiavetta-intel.sh: i titoli rientrati, prima gli scaricamenti da Apple (finti), poi il resto
            tail += ["  intestazioni del kernel (SDK di Apple) (prova: niente scaricato)", "  KDK di macOS 27.3 (prova)"]
            if t > self._steps[0][1] / 2:
                tail.append("  HMLGraficaIntel (prova)")
        finished = self._finished()
        if finished and self._phase == "scrivi":
            tail.append("=== [prova] fatto: disco scritto (FINTO, modalità di prova)")
        elif finished:
            tail.append("=== [prova] fatto: driver Intel (FINTI, modalità di prova)")
        return {"done": done, "current": current, "failed": failed, "tail": tail[-12:], "finished": finished,
                "running": self.running()}
