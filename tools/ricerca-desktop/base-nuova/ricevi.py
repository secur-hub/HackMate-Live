"""Riceve dal macOS simulato i registri compressi (curl -T): ricevi.py CARTELLA. Solo su 127.0.0.1, solo nomi semplici, al massimo 40 MB l'uno.

La cartella «giro» in cui finiscono la decide l'host, scrivendola in CARTELLA/giro."""
import http.server
import re
import sys
from pathlib import Path

DOVE = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(".")
MASSIMO = 40 << 20


class Ricevi(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"      # curl aspetta il «100 Continue» prima di mandare un file grande

    def do_PUT(self) -> None:
        nome, n = self.path.lstrip("/"), int(self.headers.get("Content-Length") or -1)
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]{0,80}\.gz", nome) or not 0 <= n <= MASSIMO:
            self.send_error(400)
            return
        giro = (DOVE / "giro").read_text().strip() if (DOVE / "giro").exists() else "x"
        (DOVE / f"{giro}-{nome}").write_bytes(self.rfile.read(n))
        self.send_response(201)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, *_a) -> None:
        pass


if __name__ == "__main__":
    http.server.ThreadingHTTPServer(("127.0.0.1", 8097), Ricevi).serve_forever()
