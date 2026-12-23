"""Lingua dell'interfaccia di HackMate-Live: italiano o inglese.

Le lingue sono due e i testi stanno direttamente nel punto in cui vengono
usati, uno accanto all'altro:

    L("Avanti", "Next")

Così non esiste un catalogo separato che possa restare indietro: chi cambia
una frase vede subito anche l'altra. La lingua scelta è salvata in
/run/hml/lang (la leggono anche gli script di shell) e può arrivare dal
parametro di avvio hml.lang=it|en.

Solo libreria standard.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import TypeVar

T = TypeVar("T")

RUN = Path(os.environ.get("HML_RUN", "/run/hml"))
LANG_FILE = RUN / "lang"

# (codice, nome nella propria lingua)
LANGS = [("it", "Italiano"), ("en", "English")]
_CODES = {code for code, _ in LANGS}
DEFAULT = "it"

_current: str | None = None


def _stored() -> str:
    try:
        code = LANG_FILE.read_text(encoding="utf-8").strip()
    except OSError:
        code = ""
    return code if code in _CODES else ""


def lang_chosen() -> bool:
    """True se la lingua è già stata scelta (dall'utente o da hml.lang=)."""
    return bool(_stored())


def get_lang() -> str:
    global _current
    if _current is None:
        code = _stored() or os.environ.get("HML_LANG", "")
        _current = code if code in _CODES else DEFAULT
    return _current


def set_lang(code: str) -> str:
    """Imposta e salva la lingua; un codice sconosciuto vale italiano."""
    global _current
    _current = code if code in _CODES else DEFAULT
    os.environ["HML_LANG"] = _current
    try:
        LANG_FILE.parent.mkdir(parents=True, exist_ok=True)
        LANG_FILE.write_text(_current + "\n", encoding="utf-8")
    except OSError:
        pass
    return _current


def lang_name(code: str | None = None) -> str:
    return dict(LANGS).get(code or get_lang(), "Italiano")


def L(it: T, en: T) -> T:
    """Il testo (o l'elenco di righe) nella lingua corrente."""
    return en if get_lang() == "en" else it
