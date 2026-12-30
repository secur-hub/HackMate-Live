"""La console di chi assiste, senza pagina web: per i test e per le prove con il portalino finto."""

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "rootfs-overlay/usr/local/lib/hackmate-live"))
import hmlassist_rete as rete  # noqa: E402


class Console:
    def __init__(self, url: str, codice: str, cid: str = "c1") -> None:
        self.cifra = rete.Cifra(codice)
        self.rete = rete.Portalino(url, self.cifra.sessione)
        self.cid, self.da, self.numero, self.visti = cid, 0, int(time.time() * 1000), []

    def manda(self, **m) -> None:
        self.numero += 1
        testo = self.cifra.chiudi("c", self.numero, dict({"cid": self.cid}, **m))
        self.rete.scrivi("c", [testo, testo])               # ripetuto: deve valere una volta sola

    def entra(self, nome: str, secondi: float = 60) -> None:
        scade = time.time() + secondi
        while True:                                         # la casella nasce quando il motore si presenta
            try:
                return self.manda(t="ciao", nome=nome)
            except rete.ErroreRete:
                if time.time() > scade:
                    raise
                time.sleep(0.2)

    def leggi(self) -> None:
        righe, self.da = self.rete.leggi("a", self.da)
        self.visti.extend(self.cifra.apri("a", r)[1] for r in righe)

    def aspetta(self, cosa, secondi: float = 60) -> dict:
        scade = time.time() + secondi
        while time.time() < scade:
            self.leggi()
            for m in self.visti:
                if cosa(m):
                    return m
            time.sleep(0.2)
        raise AssertionError(f"non arrivato; ultimi: {json.dumps(self.visti[-5:], ensure_ascii=False)}"[:3000])

    def esito(self, id_: str, secondi: float = 60) -> dict:
        return self.aspetta(lambda m: m["t"] == "esito" and m["id"] == id_ and m["livello"] in ("ok", "errore", "avviso"), secondi)
