"""Italian / English text for hwprobe (self-contained, standard library only).

Italian is the source language.  The Italian literals stay in the code that
uses them and English lives in ``i18n_en.py``, keyed by the Italian template,
so a missing entry simply shows the Italian text instead of raising.

Three markers, in the gettext tradition:

``_("testo {x}")``
    translate now, into the language current *at the time of the call*.
    Interpolate afterwards with ``.format(x=...)`` so the key is a literal.
``N_("testo")``
    no-op mark for a literal stored in a table at import time and passed to
    ``_()`` later, when it is shown.
``F_("testo {x}")``
    no-op mark for a string that goes into the *facts* dictionary.  Facts are
    data: they are written exactly as before (the Italian text is their stable
    form, also in facts.json) whatever the language.  The code that shows
    such a string to the user passes it through ``localize()``, which
    recognises it again - also in facts loaded from a file - and returns the
    English wording.

The language is ``HML_LANG`` from the environment (``it`` or ``en``, anything
else means ``it``) until ``set_language()`` says otherwise.
"""

from __future__ import annotations

import os
import re
import string

from .i18n_en import EN, EN_FACTS

LANGUAGES = ("it", "en")
DEFAULT_LANGUAGE = "it"
ENV_VAR = "HML_LANG"

_CATALOGUES: dict[str, dict[str, str]] = {"en": EN}
_FACT_CATALOGUES: dict[str, dict[str, str]] = {"en": EN_FACTS}


def _normalise(code) -> str:
    code = code.strip().lower() if isinstance(code, str) else ""
    return code if code in LANGUAGES else DEFAULT_LANGUAGE


_language = _normalise(os.environ.get(ENV_VAR))


def set_language(code) -> str:
    """Select ``"it"`` or ``"en"``; anything else selects Italian.  Returns the code in effect."""
    global _language
    _language = _normalise(code)
    return _language


def get_language() -> str:
    """The language code in effect: ``"it"`` or ``"en"``."""
    return _language


def _(text: str) -> str:
    """``text`` (an Italian template) in the current language."""
    if _language == DEFAULT_LANGUAGE:
        return text
    return _CATALOGUES.get(_language, {}).get(text, text)


def N_(text: str) -> str:
    """Mark ``text`` for a later ``_()``; returns it unchanged."""
    return text


def F_(text: str) -> str:
    """Mark ``text`` as a facts string for a later ``localize()``; returns it unchanged."""
    return text


def ordinal(number) -> str:
    """``8`` -> ``"8ª"`` (feminine, as in "8ª generazione") or ``"8th"``."""
    if _language == "en":
        try:
            n = abs(int(number))
        except (TypeError, ValueError):
            return f"{number}th"
        suffix = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
        return f"{number}{suffix}"
    return f"{number}ª"


# --------------------------------------------------------------------------
# Facts strings
# --------------------------------------------------------------------------
_fact_patterns: dict[str, list[tuple[re.Pattern, str]]] = {}


def template_fields(template: str) -> list[str]:
    """Names of the ``{placeholders}`` of a template, in order of appearance."""
    return [part[1] for part in string.Formatter().parse(template) if part[1] is not None]


def _patterns(lang: str) -> list[tuple[re.Pattern, str]]:
    cached = _fact_patterns.get(lang)
    if cached is None:
        ranked = []
        for source, target in _FACT_CATALOGUES.get(lang, {}).items():
            parts = list(string.Formatter().parse(source))
            if not any(part[1] for part in parts):
                continue
            regex = "".join(re.escape(part[0]) + (f"(?P<{part[1]}>.+?)" if part[1] else "") for part in parts)
            literal_len = sum(len(part[0]) for part in parts)
            ranked.append((literal_len, re.compile(regex, re.DOTALL), target))
        # most specific (longest fixed text) first
        ranked.sort(key=lambda item: -item[0])
        cached = _fact_patterns[lang] = [item[1:] for item in ranked]
    return cached


def localize(text):
    """A string taken from the facts dictionary, in the current language.

    Italian, unknown strings and non-strings come back unchanged.  Never raises.
    """
    if _language == DEFAULT_LANGUAGE or not isinstance(text, str) or not text:
        return text
    catalogue = _FACT_CATALOGUES.get(_language, {})
    hit = catalogue.get(text)
    if hit is not None:
        return hit
    try:
        for regex, target in _patterns(_language):
            m = regex.fullmatch(text)
            if m:
                return target.format(**{k: catalogue.get(v, v) for k, v in m.groupdict().items()})
    except (KeyError, IndexError, ValueError):
        pass
    return text
