"""Un portalino in Python con le stesse regole di api.php, per provare agente e console dove PHP non c'è.

A mano:  python3 tests/portalino_finto.py 8767   e poi http://127.0.0.1:8767/ apre la console.
"""

import json
import re
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs

PAGINE = Path(__file__).resolve().parent.parent / "tools/assistenza/portalino"
TIPI = {".html": "text/html; charset=utf-8", ".css": "text/css", ".js": "text/javascript"}


def crea(porta: int = 0) -> ThreadingHTTPServer:
    sessioni: dict[str, dict[str, str]] = {}
    lucchetto = threading.Lock()

    def azione(c: dict) -> dict:
        s, b = c.get("s", ""), c.get("b", "")
        if not re.fullmatch(r"[0-9a-f]{32}", s):
            return {"ok": False, "errore": "sessione-non-valida"}
        if c.get("a") == "apri":
            sessioni.setdefault(s, {"a": "", "c": ""})
            return {"ok": True}
        if s not in sessioni:
            return {"ok": False, "errore": "sessione-sconosciuta"}
        if c.get("a") == "chiudi":
            del sessioni[s]
            return {"ok": True}
        if b not in ("a", "c"):
            return {"ok": False, "errore": "casella-non-valida"}
        if c.get("a") == "scrivi":
            if not all(re.fullmatch(r"[A-Za-z0-9+/]+={0,2}", r) and len(r) <= 300_000 for r in c.get("m", "").split("\n")):
                return {"ok": False, "errore": "messaggio-non-valido"}
            sessioni[s][b] += c["m"] + "\n"
            return {"ok": True}
        if c.get("a") == "leggi":
            da = int(c.get("da") or 0)
            pezzo = sessioni[s][b][da:da + 600_000]
            fine = pezzo.rfind("\n") + 1
            return {"ok": True, "m": pezzo[:fine].split("\n")[:-1], "fine": da + fine,
                    "altro": da + fine < len(sessioni[s][b])}
        return {"ok": False, "errore": "azione-non-valida"}

    class Gestore(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _manda(self, tipo: str, dati: bytes, codice: int = 200) -> None:
            self.send_response(codice)
            self.send_header("Content-Type", tipo)
            self.send_header("Content-Length", str(len(dati)))
            self.end_headers()
            self.wfile.write(dati)

        def do_GET(self):
            f = PAGINE / (self.path.split("?")[0].strip("/") or "index.html")
            if f.parent == PAGINE and f.suffix in TIPI and f.is_file():
                self._manda(TIPI[f.suffix], f.read_bytes())
            else:
                self._manda("text/plain", b"no", 404)

        def do_POST(self):
            corpo = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode("ascii")
            with lucchetto:
                doc = azione({k: v[0] for k, v in parse_qs(corpo).items()})
            self._manda("application/json", json.dumps(doc).encode())

    server = ThreadingHTTPServer(("127.0.0.1", porta), Gestore)
    server.sessioni = sessioni
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


if __name__ == "__main__":
    s = crea(int(sys.argv[1]) if len(sys.argv) > 1 else 8767)
    print(f"http://127.0.0.1:{s.server_address[1]}/", flush=True)
    threading.Event().wait()
