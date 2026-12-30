"""Finestra dell'installatore grafico: avvia il servizio (installatore_web.py) e mostra la sua pagina a tutto schermo.

Motore: WebKitGTK (webkit2gtk-4.1, pacchetto di Alpine) con GTK 3 su Wayland, dentro cage, lo stesso compositore della
guida. Disegno via software: va con il solo framebuffer del firmware (nomodeset) e senza driver proprietari.
La finestra apre solo l'indirizzo del servizio: ogni altro collegamento viene bloccato. Niente menu del tasto destro,
niente strumenti per sviluppatori.

Codici di uscita: 0 la pagina si è vista (e poi è stata chiusa); 3 la grafica o il servizio non sono partiti.
Il file /run/hml/installatore-mostrato compare quando la pagina è disegnata: lo guarda hml-installatore-grafico.
"""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

LIB = Path(__file__).resolve().parent
RUN = Path(os.environ.get("HML_RUN", "/run/hml"))
INFO = RUN / "installatore.json"
SHOWN = RUN / "installatore-mostrato"
LOG = Path(os.environ.get("HML_GUIDE_LOG", "/var/log/hml-guide.log"))

# disegno via software, sempre: niente GPU richiesta (WebKitGTK 2.4x)
for key, value in {"WEBKIT_DISABLE_COMPOSITING_MODE": "1", "WEBKIT_DISABLE_DMABUF_RENDERER": "1",
                   "WEBKIT_SKIA_ENABLE_CPU_RENDERING": "1", "LIBGL_ALWAYS_SOFTWARE": "1", "GDK_BACKEND": "wayland",
                   "GTK_A11Y": "none", "NO_AT_BRIDGE": "1"}.items():
    os.environ.setdefault(key, value)


def log(msg: str) -> None:
    try:
        with open(LOG, "a", encoding="utf-8") as fh:
            fh.write(f"{time.strftime('%H:%M:%S')} installatore finestra: {msg}\n")
    except OSError:
        pass


def start_service() -> tuple[subprocess.Popen, str] | None:
    try:
        INFO.unlink(missing_ok=True)
        SHOWN.unlink(missing_ok=True)
    except OSError:
        pass
    proc = subprocess.Popen([sys.executable, str(LIB / "installatore_web.py"), "--info", str(INFO)],
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(100):           # 10 secondi
        if proc.poll() is not None:
            log(f"il servizio si è chiuso subito ({proc.returncode})")
            return None
        try:
            url = json.loads(INFO.read_text(encoding="utf-8"))["url"]
            return proc, url
        except (OSError, ValueError, KeyError):
            time.sleep(0.1)
    proc.terminate()
    log("il servizio non risponde")
    return None


PAGES = ("semplice.html",)       # oltre alla pagina completa (index.html): l'installatore semplice di F35a


def first_page(cmdline: str | None = None) -> str:
    """La pagina da aprire: quella completa, oppure l'installatore semplice se lo chiede la guida (F9,
    HML_INSTALLATORE_PAGINA=semplice.html) o la riga di avvio (hml.installatore=semplice)."""
    page = os.environ.get("HML_INSTALLATORE_PAGINA", "")
    if page in PAGES:
        return page
    if cmdline is None:
        try:
            cmdline = Path("/proc/cmdline").read_text(encoding="utf-8")
        except OSError:
            cmdline = ""
    return "semplice.html" if "hml.installatore=semplice" in cmdline.split() else ""


def zoom_for(height: int, scale: int) -> float:
    """Pagina pensata per 768-900 righe: sugli schermi alti si ingrandisce (oltre il fattore intero di GTK)."""
    logical = height / max(scale, 1)
    return max(1.0, min(2.5, round(logical / 900 * 4) / 4))


def main() -> int:
    try:
        import gi
        gi.require_version("Gtk", "3.0")
        gi.require_version("WebKit2", "4.1")
        from gi.repository import GLib, Gtk, WebKit2
    except (ImportError, ValueError) as exc:
        log(f"motore web assente: {exc}")
        return 3
    if not Gtk.init_check(sys.argv)[0]:
        log("GTK non parte (nessuno schermo Wayland)")
        return 3
    started = start_service()
    if not started:
        return 3
    proc, url = started
    prefix = url.rstrip("/")
    shown = {"ok": False}

    win = Gtk.Window(title="HackMate-Live")
    win.set_decorated(False)
    ctx = WebKit2.WebContext.get_default()
    ctx.set_cache_model(WebKit2.CacheModel.DOCUMENT_VIEWER)
    view = WebKit2.WebView.new_with_context(ctx)
    auto = LIB / "installatore_autopilota.js"
    if os.environ.get("HML_INSTALLATORE_AUTO") == "1" and auto.is_file():
        # solo nelle prove in macchina virtuale (hml.installatore=auto): la pagina avanza da sola
        pilota = os.environ.get("HML_INSTALLATORE_PILOTA", "")
        prima = f'window.HML_PILOTA = "{pilota}";\n' if pilota in ("terminale",) else ""
        view.get_user_content_manager().add_script(WebKit2.UserScript.new(
            prima + auto.read_text(encoding="utf-8"), WebKit2.UserContentInjectedFrames.TOP_FRAME,
            WebKit2.UserScriptInjectionTime.END, None, None))
        log("pilota automatico acceso (prova)")
    st = view.get_settings()
    if os.environ.get("HML_INSTALLATORE_AUTO") == "1" and hasattr(st, "set_enable_write_console_messages_to_stdout"):
        st.set_enable_write_console_messages_to_stdout(True)     # le righe «[pilota]» nel registro (e sulla seriale)
    st.set_enable_developer_extras(False)
    st.set_enable_smooth_scrolling(True)
    st.set_hardware_acceleration_policy(WebKit2.HardwareAccelerationPolicy.NEVER)
    st.set_enable_webgl(False)
    st.set_enable_media(False) if hasattr(st, "set_enable_media") else None
    st.set_javascript_can_open_windows_automatically(False)
    view.connect("context-menu", lambda *a: True)

    def policy(_view, decision, kind) -> bool:
        if kind in (WebKit2.PolicyDecisionType.NAVIGATION_ACTION, WebKit2.PolicyDecisionType.NEW_WINDOW_ACTION):
            target = decision.get_navigation_action().get_request().get_uri() or ""
            if kind == WebKit2.PolicyDecisionType.NEW_WINDOW_ACTION or not (target == prefix or target.startswith(prefix + "/")):
                log("collegamento esterno bloccato")
                decision.ignore()
                return True
        return False
    view.connect("decide-policy", policy)

    def loaded(_view, event) -> None:
        if event == WebKit2.LoadEvent.FINISHED and not shown["ok"]:
            shown["ok"] = True
            try:
                SHOWN.write_text(str(time.time()))
            except OSError:
                pass
            log("pagina mostrata")
    view.connect("load-changed", loaded)

    def failed(_view, _event, uri, error) -> bool:
        log(f"pagina non caricata: {error.message if error else '?'}")
        return False
    view.connect("load-failed", failed)

    def size_changed(*_a) -> None:
        win_h = win.get_allocated_height() or 768
        view.set_zoom_level(zoom_for(win_h, win.get_scale_factor()))
    win.connect("size-allocate", size_changed)

    def watch() -> bool:
        if proc.poll() is not None:      # «Esci» nella pagina chiude il servizio: si chiude anche la finestra
            Gtk.main_quit()
            return False
        return True
    GLib.timeout_add(400, watch)
    win.connect("destroy", lambda *_a: Gtk.main_quit())
    win.add(view)
    win.fullscreen()
    win.show_all()
    page = first_page()
    if page:
        log(f"apro {page}")
    view.load_uri(url.rstrip("/") + "/" + page if page else url)
    signal.signal(signal.SIGTERM, lambda *_a: GLib.idle_add(Gtk.main_quit))
    try:
        Gtk.main()
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(5)
            except subprocess.TimeoutExpired:
                proc.kill()
    return 0 if shown["ok"] else 3


if __name__ == "__main__":
    sys.exit(main())
