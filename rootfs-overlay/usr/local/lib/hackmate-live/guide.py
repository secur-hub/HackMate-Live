#!/usr/bin/env python3
"""Procedura guidata di HackMate-Live.

Accompagna l'utente, in italiano o in inglese e un passo alla volta, fino all'avvio di
HackMate: cosa serve, Internet (anche Wi-Fi), riconoscimento del computer,
scelta della chiavetta da preparare, istruzioni per le schermate (in inglese)
di HackMate. Dopo HackMate spiega cosa fare con la chiavetta appena creata.

Dal passo "Il tuo computer" le strade sono due: HackMate (OpenCore, fino a
macOS Tahoe 26) oppure Stambha (macOS 27, sperimentale). La guida dice quale
delle due questo computer può percorrere e accompagna in entrambe.
Chi ha già macOS sul computer può anche preparare solo la cartella EFI di
OpenCore, o controllare in sola lettura una EFI esistente (SoloEfiScreen,
hmlsoloefi.py).

Comunica con /usr/local/bin/hml-session tramite il codice di uscita:
    0 avvia HackMate      42 riavvia il terminale (cambio tastiera)
   43 shell di root       44 riavvia il computer      45 spegni il computer
   46 avvia Stambha

Funziona sia nel terminale grafico (foot) sia nella console di Linux, dove
usa soltanto caratteri e colori disponibili ovunque.
"""

from __future__ import annotations

import functools
import os
import subprocess
import sys
import traceback
from pathlib import Path

from textual import work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.css.query import NoMatches
from textual.screen import ModalScreen, Screen
from textual.widgets import Button, Input, LoadingIndicator, OptionList, Static
from textual.widgets.option_list import Option

import hmlaggiorna as hagg
import hmlanathema as hana
import hmlassist as hassist
import hmlaudio
import hmlcorrezioni
import hmlsoloefi as hse
import hmlsys as hs
from hmli18n import LANGS, L, get_lang, lang_chosen, lang_name, set_lang


def escape(text: str) -> str:
    """Rende innocuo un testo qualsiasi (nomi di reti, modelli...) dentro il
    markup di Textual: senza questo, «[Casa]» verrebbe letto come un comando."""
    out = str(text).replace("[", "\\[")
    return out + " " if out.endswith("\\") else out


EXIT_HACKMATE, EXIT_RESTART, EXIT_SHELL, EXIT_REBOOT, EXIT_POWEROFF = 0, 42, 43, 44, 45
EXIT_STAMBHA = 46
STAMBHA_URL = "github.com/garvitsurana271/stambha"


def route_of(app) -> str:
    """La strada scelta: 'hackmate' (predefinita) oppure 'stambha'."""
    route = getattr(app, "state", {}).get("route")
    return route if route in hs.ROUTES else "hackmate"


def tool_of(app) -> str:
    return "Stambha" if route_of(app) == "stambha" else "HackMate"

C_OK, C_WARN, C_BAD, C_ACC, C_DIM = "#3fb950", "#d29922", "#ff7b72", "#58a6ff", "#8b949e"
C_SEL = "#1f6feb"


def use_console_palette() -> None:
    """La console di Linux ha 16 colori fissi: quelli "eleganti" del terminale
    grafico verrebbero approssimati con tinte scure, poco leggibili sul nero.
    Qui si scelgono direttamente i colori chiari della tavolozza standard."""
    global C_OK, C_WARN, C_BAD, C_ACC, C_DIM, C_SEL
    C_OK, C_WARN, C_BAD, C_ACC, C_DIM = "#55ff55", "#ffff55", "#ff5555", "#55ffff", "#aaaaaa"
    C_SEL = "#0000aa"


def step_names() -> list[str]:
    return [L("Benvenuto", "Welcome"), "Internet", L("Il tuo computer", "Your computer"),
            L("Chiavetta", "USB stick"), L("Si parte", "Ready")]


class Sym:
    """Simboli: belli nel terminale grafico, solo ASCII nella console."""

    def __init__(self, ascii_only: bool) -> None:
        if ascii_only:
            self.ok, self.bad, self.warn, self.wait = "[OK]", "[NO]", "[!!]", "[..]"
            self.info, self.todo, self.arrow, self.back, self.bullet = "[i]", "[  ]", "->", "<-", "-"
            self.sep, self.bar_on, self.bar_off = ">", "#", "."
        else:
            self.ok, self.bad, self.warn, self.wait = "✔", "✘", "⚠", "…"
            self.info, self.todo, self.arrow, self.back, self.bullet = "●", "○", "→", "←", "•"
            self.sep, self.bar_on, self.bar_off = "─", "█", "░"

    def badge(self, level: str) -> str:
        """Marcatore colorato (già in markup) per un livello ok/info/warn/block/wait/todo."""
        table = {
            "ok": (C_OK, self.ok), "info": (C_ACC, self.info), "warn": (C_WARN, self.warn),
            "block": (C_BAD, self.bad), "wait": (C_DIM, self.wait), "todo": (C_DIM, self.todo),
        }
        color, mark = table.get(level, (C_DIM, self.todo))
        return f"[{color}]{escape(mark)}[/]"


CSS = """
Screen { background: #0d1117; color: #e6edf3; }
#trail { height: 1; padding: 0 2; background: #161b22; color: #8b949e; }
#heading { height: auto; padding: 1 2 0 2; color: #58a6ff; text-style: bold; }
#body { padding: 0 2; height: 1fr; scrollbar-size-vertical: 1; }
#actions { height: auto; padding: 0 2; background: #0d1117; }
#actions Button { margin: 0 2 0 0; min-width: 14; }
#hint { height: 1; padding: 0 2; background: #161b22; color: #8b949e; }
.lead { margin: 1 0 0 0; }
.section { margin: 1 0 0 0; color: #58a6ff; text-style: bold; }
.req { margin: 0 0 0 1; }
.note { margin: 1 0 0 0; color: #8b949e; }
.card { border: round #30363d; padding: 0 1; margin: 1 0 0 0; height: auto; }
.banner { padding: 0 1; margin: 1 0 0 0; height: auto; border: round #30363d; }
.banner.ok { border: round #3fb950; }
.banner.warn { border: round #d29922; }
.banner.block { border: round #ff7b72; }
OptionList { height: auto; max-height: 12; margin: 1 0 0 0; border: round #30363d; background: #0d1117; }
OptionList:focus { border: round #58a6ff; }
LoadingIndicator { height: 3; }
Button { background: #21262d; color: #c9d1d9; border: tall #30363d; }
Button.-primary { background: #0d419d; color: #ffffff; border: tall #1f6feb; }
Button.-error { background: #8e1519; color: #ffffff; border: tall #da3633; }
Button:focus { background: #1f6feb; color: #ffffff; border: tall #79c0ff; text-style: bold; }
Button.-error:focus { background: #da3633; border: tall #ffa198; }
Button:disabled { background: #161b22; color: #484f58; border: tall #21262d; }
.textmode Button { height: 1; min-width: 0; border: none; padding: 0 2; margin: 1 1 0 0;
                   background: #0000aa; color: #ffffff; }
.textmode Button:focus { border: none; background: #aaaaaa; color: #000000; text-style: bold; }
.textmode Button:disabled { border: none; background: #000000; color: #555555; }
.textmode #heading, .textmode .section, .textmode .dialog-title { color: #55ffff; }
.textmode #trail, .textmode #hint { color: #aaaaaa; background: #000000; }
.textmode .note, .textmode .row .k { color: #aaaaaa; }
.textmode .card, .textmode .banner, .textmode OptionList { border: solid #aaaaaa; }
.textmode .banner.ok { border: solid #55ff55; }
.textmode .banner.warn { border: solid #ffff55; }
.textmode .banner.block { border: solid #ff5555; }
.textmode OptionList:focus { border: solid #55ffff; }
.textmode .dialog { border: solid #55ffff; background: #000000; }
.textmode { background: #000000; color: #ffffff; }
#hw-summary, #hw-checks, #hw-macos, #hw-stambha, #post-audio, #post-fix { height: auto; }
#se-progress, #se-result { height: auto; margin: 1 0 0 0; }
#post-audio Button, #post-fix Button { margin: 1 0 0 2; }
.row { height: auto; }
.row .k { width: 22; color: #8b949e; }
.row .v { width: 1fr; }
.check { margin: 0; }
.indent { margin: 0 0 0 2; }
.textmode .indent { margin: 0 0 0 5; }
.hidden { display: none; }
#lang-wrap { height: 1fr; align: center middle; }
#lang-box { width: 72; max-width: 96%; height: auto; padding: 1 2; border: round #58a6ff; background: #161b22; }
#lang-box OptionList { max-height: 6; }
.textmode #lang-box { border: solid #55ffff; background: #000000; }

ModalScreen { align: center middle; background: #010409 70%; }
.dialog { width: 76; max-width: 96%; height: auto; max-height: 90%; padding: 1 2;
          border: round #58a6ff; background: #161b22; }
.dialog VerticalScroll { height: auto; max-height: 18; }
.dialog-title { color: #58a6ff; text-style: bold; margin: 0 0 1 0; }
.dialog-actions { height: auto; margin: 1 0 0 0; }
.dialog-actions Button { margin: 0 2 0 0; }
#ana-box { width: 110; height: 90%; }
#hana-list { max-height: 10; }
#cmd-box { width: 96%; height: 94%; padding: 0 2; background: #161b22; border: thick #d29922; }
#cmd-scroll { height: 1fr; background: #0d1117; padding: 0 1; }
.textmode #cmd-box { border: solid #ffff55; background: #000000; }
.textmode #cmd-scroll { background: #000000; }
#cmd-more, #ask-more { height: 1; color: #d29922; }
.dialog #ask-text { max-height: 24vh; background: #0d1117; padding: 0 1; }
.textmode .dialog #ask-text { background: #000000; }
#hana-agree { margin: 1 0 0 0; width: 40; }
#hana-log { margin: 1 0 0 0; color: #8b949e; }
#ana-box VerticalScroll { height: 1fr; max-height: 100%; }
.dialog Input { margin: 1 0 0 0; }
#as-code { padding: 1 2; }
"""


# --------------------------------------------------------------------------
# Finestre di dialogo
# --------------------------------------------------------------------------

class ConfirmModal(ModalScreen[bool]):
    """Domanda con due risposte; Esc = no."""

    BINDINGS = [Binding("escape", "no", show=False)]

    def __init__(self, title: str, text: str, yes: str, no: str = "", danger: bool = False) -> None:
        super().__init__()
        no = no or L("Annulla", "Cancel")
        self._title, self._text, self._yes, self._no, self._danger = title, text, yes, no, danger

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog"):
            yield Static(self._title, classes="dialog-title")
            with VerticalScroll():
                yield Static(self._text)
            with Horizontal(classes="dialog-actions"):
                yield Button(self._no, id="no")
                yield Button(self._yes, id="yes", variant="error" if self._danger else "primary")

    def on_mount(self) -> None:
        # Per le azioni distruttive il fuoco parte dal pulsante prudente.
        self.query_one("#no" if self._danger else "#yes", Button).focus()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.dismiss(event.button.id == "yes")

    def action_no(self) -> None:
        self.dismiss(False)

    def on_key(self, event) -> None:
        if event.key in ("left", "up"):
            self.focus_previous()
        elif event.key in ("right", "down"):
            self.focus_next()


class ChoiceModal(ModalScreen[str]):
    """Elenco di scelte; restituisce l'id scelto oppure ''."""

    BINDINGS = [Binding("escape", "cancel", show=False)]

    def __init__(self, title: str, choices: list[tuple[str, str]], text: str = "", current: str = "") -> None:
        super().__init__()
        self._title, self._choices, self._text, self._current = title, choices, text, current

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog"):
            yield Static(self._title, classes="dialog-title")
            if self._text:
                yield Static(self._text)
            yield OptionList(*[Option(escape(label), id=key) for key, label in self._choices], id="choices")
            yield Static(L("Frecce per scegliere, Invio per confermare, Esc per annullare.",
                           "Arrow keys to choose, Enter to confirm, Esc to cancel."), classes="note")

    def on_mount(self) -> None:
        lst = self.query_one("#choices", OptionList)
        for i, (key, _) in enumerate(self._choices):
            if key == self._current:
                lst.highlighted = i
        lst.focus()

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        self.dismiss(event.option.id or "")

    def action_cancel(self) -> None:
        self.dismiss("")


class SaveTargetModal(ModalScreen[dict]):
    """Su quale chiavetta salvo? Compaiono tutte le chiavette collegate, anche quelle che non si possono usare (con il
    motivo e cosa fare); l'elenco si aggiorna da solo quando se ne inserisce o se ne toglie una. Restituisce la
    destinazione scelta (una voce di hs.save_candidates()) oppure {}."""

    BINDINGS = [Binding("escape", "cancel", show=False)]

    def __init__(self, title: str, text: str = "") -> None:
        super().__init__()
        self._title, self._text = title, text
        self._items: list[dict] = []
        self._signature: list | None = None

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog"):
            yield Static(self._title, classes="dialog-title")
            if self._text:
                yield Static(self._text)
            yield OptionList(id="save-list")
            yield Static("", id="save-detail", classes="note")
            yield Static(L("Frecce per scegliere, Invio per confermare, Esc per annullare. Se inserisci una chiavetta "
                           "adesso, compare qui da sola.",
                           "Arrow keys to choose, Enter to confirm, Esc to cancel. If you plug in a stick now, it "
                           "shows up here by itself."), classes="note")

    def on_mount(self) -> None:
        self.query_one("#save-list", OptionList).focus()
        self.poll()
        self.set_interval(1.5, self.poll)

    @work(thread=True, exclusive=True, group="save-targets")
    def poll(self) -> None:
        items = hs.save_candidates()
        self.app.call_from_thread(self._show, items)

    def _show(self, items: list[dict]) -> None:
        try:
            lst = self.query_one("#save-list", OptionList)
        except NoMatches:
            return
        signature = [(t.get("part"), t.get("disk"), t.get("ok", True), t.get("why"), t.get("size")) for t in items]
        if signature == self._signature:
            return
        self._signature = signature
        previous = None
        if lst.highlighted is not None and lst.highlighted < len(self._items):
            previous = self._items[lst.highlighted].get("part") or self._items[lst.highlighted].get("disk")
        self._items = list(items)
        lst.clear_options()
        for i, t in enumerate(self._items):
            lst.add_option(Option(self._label(t), id=f"t{i}"))
        if not self._items:
            self.query_one("#save-detail", Static).update(L(
                "Nessuna chiavetta collegata. Inseriscine una (FAT32, exFAT o NTFS): non viene cancellato nulla.",
                "No stick plugged in. Plug one in (FAT32, exFAT or NTFS): nothing is erased."))
            return
        index = next((i for i, t in enumerate(self._items) if t.get("ok", True)), 0)
        for i, t in enumerate(self._items):      # resta dov'era, se lì si può salvare (o se non c'è niente di meglio)
            if previous and (t.get("part") or t.get("disk")) == previous and (
                    t.get("ok", True) or not self._items[index].get("ok", True)):
                index = i
        lst.highlighted = index
        self._detail(index)

    def _label(self, t: dict) -> str:
        kind = hs.SAVE_FS.get(t.get("fstype") or "", t.get("fstype") or "")
        name = t.get("label") or t.get("model") or ""
        size = hs.human_size(int(t.get("size") or 0))
        if t.get("ok", True):
            extra = f"  [{C_DIM}]" + L("(chiavetta di HackMate-Live)", "(HackMate-Live stick)") + "[/]" if t.get("live") else ""
            return f"{escape(t['part'])}  {escape(name)}  {kind}  ({size}){extra}"
        dev = f"/dev/{t.get('disk', '')}"
        return f"[{C_DIM}]{escape(dev)}  {escape(t.get('model') or '')}  ({size})[/]  [{C_BAD}]" + L(
            "(non si può usare)", "(cannot be used)") + "[/]"

    def _detail(self, index: int) -> None:
        if not 0 <= index < len(self._items):
            return
        t = self._items[index]
        if t.get("ok", True):
            text = L("Ci scrivo una cartella nuova; il resto della chiavetta non si tocca.",
                     "I write a new folder there; the rest of the stick is not touched.")
        else:
            text = L(f"Non si può usare: {t.get('why', '')}.", f"Cannot be used: {t.get('why', '')}.")
            if t.get("todo"):
                text += " " + t["todo"]
        self.query_one("#save-detail", Static).update(escape(text))

    def on_option_list_option_highlighted(self, event: OptionList.OptionHighlighted) -> None:
        self._detail(event.option_index)

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        index = event.option_index
        if 0 <= index < len(self._items) and self._items[index].get("ok", True):
            self.dismiss(dict(self._items[index]))
        else:
            self._detail(index)

    def action_cancel(self) -> None:
        self.dismiss({})


class WifiPasswordModal(ModalScreen[str]):
    """Chiede la password del Wi-Fi; restituisce '' se annullato."""

    BINDINGS = [Binding("escape", "cancel", show=False)]

    def __init__(self, ssid: str, keymap_label: str, yes: str = "") -> None:
        super().__init__()
        self._ssid, self._keymap, self._yes = ssid, keymap_label, yes

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog"):
            ssid, kbd = escape(self._ssid), escape(self._keymap)
            yield Static(L(f"Password della rete «{ssid}»", f'Password for the network "{ssid}"'),
                         classes="dialog-title")
            yield Static(L("Scrivi la password del Wi-Fi e premi Invio.", "Type the Wi-Fi password and press Enter."))
            yield Input(placeholder=L("password del Wi-Fi", "Wi-Fi password"), id="pw")
            yield Static(
                L("La password resta visibile, così puoi controllare di non aver sbagliato.\n"
                  f"Tastiera attuale: {kbd}. Se i simboli escono diversi da quelli che premi, "
                  "annulla e cambia tastiera con F2.",
                  "The password stays visible, so you can check you typed it right.\n"
                  f"Current keyboard: {kbd}. If the symbols that appear differ from the keys you press, "
                  "cancel and change keyboard with F2."),
                classes="note",
            )
            with Horizontal(classes="dialog-actions"):
                yield Button(L("Annulla", "Cancel"), id="cancel")
                yield Button(self._yes or L("Collega", "Connect"), id="ok", variant="primary")

    def on_mount(self) -> None:
        self.query_one("#pw", Input).focus()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        self.dismiss(event.value)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.dismiss(self.query_one("#pw", Input).value if event.button.id == "ok" else "")

    def action_cancel(self) -> None:
        self.dismiss("")


def pick_save_target(app, title: str, then, text: str = "", ask: bool = False) -> None:
    """Sceglie dove salvare: con una sola chiavetta utilizzabile (e nessun'altra collegata) la usa senza chiedere,
    altrimenti mostra l'elenco di tutte, che si aggiorna da solo."""
    items = hs.save_candidates()
    if not ask and len(items) == 1 and items[0].get("ok", True):
        then(items[0])
        return
    app.push_screen(SaveTargetModal(title, text), lambda t: then(t) if t else None)


class AnathemaModal(ModalScreen[None]):
    """Rapporto hardware per Anathema (macOS 27, progetto di ricerca): lo
    prepara la sonda, si legge qui e si salva su una chiavetta USB per inviarlo
    da un altro computer. Non installa e non modifica nulla."""

    BINDINGS = [Binding("escape", "close", show=False)]

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog", id="ana-box"):
            yield Static(L("Rapporto hardware per Anathema", "Hardware report for Anathema"), classes="dialog-title")
            with VerticalScroll(id="ana-scroll"):
                yield Static(L("Preparo il rapporto: provo anche a scaricare il database aggiornato di Anathema...",
                               "Preparing the report: I am also trying to download Anathema's updated database..."),
                             id="ana-text")
            yield Static("", id="ana-msg")
            with Horizontal(classes="dialog-actions"):
                yield Button(L("Salva su chiavetta USB", "Save to a USB stick"), id="save", disabled=True)
                yield Button(L("Chiudi", "Close"), id="close", variant="primary")

    def on_mount(self) -> None:
        self._files: list[str] = []
        self.query_one("#close", Button).focus()
        self.prepare()

    @work(thread=True, exclusive=True, group="anathema")
    def prepare(self) -> None:
        doc = hs.anathema_report()
        self.app.call_from_thread(self._show, doc)

    def _show(self, doc: dict) -> None:
        if doc.get("error"):
            self.query_one("#ana-text", Static).update(f"{self.app.sym.badge('warn')} {escape(doc['error'])}")
            return
        intro = L("Anathema è un altro progetto per macOS 27 sui PC: usa un proprio programma di avvio, senza "
                  "OpenCore. È ricerca, non una strada per installare: i suoi sviluppatori chiedono rapporti "
                  "sull'hardware per capire su quali PC lavorare. Questo rapporto contiene solo modelli e codici "
                  "dei componenti: niente numeri di serie, indirizzi di rete o nomi utente.",
                  "Anathema is another project for macOS 27 on PCs: it uses its own boot loader, without "
                  "OpenCore. It is research, not a route to install: its developers ask for hardware reports to "
                  "know which PCs to work on. This report holds only models and component codes: no serial "
                  "numbers, network addresses or user names.")
        text = "\n".join([intro, "", escape(doc.get("text", "")).rstrip(), "", escape(doc.get("instructions", ""))])
        self.query_one("#ana-text", Static).update(text)
        self._files = [f for f in doc.get("files") or [] if isinstance(f, str)]
        self.query_one("#save", Button).disabled = not self._files

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "save":
            self.choose_target()
        else:
            self.dismiss(None)

    def choose_target(self) -> None:
        pick_save_target(self.app, L("Su quale chiavetta salvo?", "Which stick should I save to?"),
                         lambda t: self.save(t["part"], t.get("fstype") or "vfat"))

    @work(thread=True, exclusive=True, group="anathema-save")
    def save(self, part: str, fstype: str = "vfat") -> None:
        self.app.call_from_thread(self.query_one("#ana-msg", Static).update,
                                  f"{self.app.sym.badge('wait')} " + L("Salvo...", "Saving..."))
        ok, msg = hs.copy_files_to_partition(part, self._files, L("Anathema-Rapporto", "Anathema-Report"), fstype)
        self.app.call_from_thread(self.query_one("#ana-msg", Static).update,
                                  f"{self.app.sym.badge('ok' if ok else 'warn')} {escape(msg)}")

    def action_close(self) -> None:
        self.dismiss(None)

    def on_key(self, event) -> None:
        if event.key in ("left", "right") and isinstance(self.focused, Button):
            (self.focus_previous if event.key == "left" else self.focus_next)()


# --------------------------------------------------------------------------
# Base comune dei passi
# --------------------------------------------------------------------------

class StepScreen(Screen):
    INDEX = 0

    def heading(self) -> str:
        return ""

    def hint(self) -> str:
        return L("Frecce: sposta/scorri  Invio: conferma  F2: tastiera  F9: menu (spegni...)",
                 "Arrows: move/scroll  Enter: confirm  F2: keyboard  F9: menu (power off...)")

    def compose(self) -> ComposeResult:
        yield Static(self._trail(), id="trail")
        yield Static(self.heading(), id="heading")
        with VerticalScroll(id="body", can_focus=False):
            yield from self.body()
        with Horizontal(id="actions"):
            yield from self.actions()
        yield Static(self.hint(), id="hint")

    def body(self) -> ComposeResult:
        yield from ()

    def actions(self) -> ComposeResult:
        yield from ()

    @property
    def sym(self) -> Sym:
        return self.app.sym  # type: ignore[attr-defined]

    def _trail(self) -> str:
        if self.INDEX < 0:
            return "[b]HackMate-Live[/b]"
        parts = []
        for i, name in enumerate(step_names()):
            label = f"{i + 1} {name}"
            if i < self.INDEX:
                parts.append(f"[{C_OK}]{label}[/]")
            elif i == self.INDEX:
                parts.append(f"[b #ffffff on {C_SEL}] {label} [/]")
            else:
                parts.append(f"[{C_DIM}]{label}[/]")
        return f" [{C_DIM}]{self.sym.sep}[/] ".join(parts)

    def set_text(self, selector: str, text: str) -> None:
        """Aggiorna un testo; ignora la chiamata se lo schermo non c'è più."""
        try:
            self.query_one(selector, Static).update(text)
        except NoMatches:
            pass

    def focus_primary(self) -> None:
        try:
            btn = self.query_one("#primary", Button)
        except NoMatches:
            return
        if not btn.disabled:
            btn.focus()

    def on_mount(self) -> None:
        self.focus_primary()

    def on_key(self, event) -> None:
        """Le frecce bastano per muoversi: non serve conoscere il tasto Tab."""
        focused = self.focused
        if not isinstance(focused, Button):
            return
        if event.key == "right":
            self.focus_next()
        elif event.key == "left":
            self.focus_previous()
        elif event.key in ("down", "up", "pagedown", "pageup"):
            body = self.query_one("#body", VerticalScroll)
            if body.max_scroll_y > 0:
                page = max(3, body.size.height - 2)
                step = {"down": 2, "up": -2, "pagedown": page, "pageup": -page}[event.key]
                body.scroll_relative(y=step, animate=False)
            elif event.key == "down":
                self.focus_next()
            elif event.key == "up":
                self.focus_previous()
        else:
            return
        event.stop()

    def goto(self, index: int) -> None:
        self.app.goto(index)  # type: ignore[attr-defined]


class TypeModal(ModalScreen[bool]):
    """Conferma che chiede di riscrivere un testo (per esempio il nome di un disco da cancellare)."""

    BINDINGS = [Binding("escape", "cancel", show=False)]

    def __init__(self, title: str, text: str, expected: str, yes: str) -> None:
        super().__init__()
        self._title, self._text, self._expected, self._yes = title, text, expected, yes
        self.typed = ""         # quello che è stato scritto davvero

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog"):
            yield Static(self._title, classes="dialog-title")
            yield Static(self._text)
            yield Input(placeholder=self._expected, id="typed")
            with Horizontal(classes="dialog-actions"):
                yield Button(L("Annulla", "Cancel"), id="no")
                yield Button(self._yes, id="yes", variant="error")

    def on_mount(self) -> None:
        self.query_one("#typed", Input).focus()

    def _value_ok(self) -> bool:
        self.typed = self.query_one("#typed", Input).value.strip()
        return self.typed == self._expected

    def on_input_submitted(self, event: Input.Submitted) -> None:
        self.dismiss(self._value_ok())

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.dismiss(event.button.id == "yes" and self._value_ok())

    def action_cancel(self) -> None:
        self.dismiss(False)


class PasswordModal(ModalScreen[str]):
    """Chiede un testo: una password (scritta nascosta) o, con hidden=False, un indirizzo.
    Restituisce "" se si annulla."""

    BINDINGS = [Binding("escape", "cancel", show=False)]

    def __init__(self, title: str, text: str, yes: str, hidden: bool = True, placeholder: str = "",
                 value: str = "") -> None:
        super().__init__()
        self._title, self._text, self._yes, self._value = title, text, yes, value
        self._hidden, self._placeholder = hidden, placeholder

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog"):
            yield Static(self._title, classes="dialog-title")
            yield Static(self._text)
            yield Input(self._value, password=self._hidden, placeholder=self._placeholder, id="secret")
            with Horizontal(classes="dialog-actions"):
                yield Button(L("Annulla", "Cancel"), id="no")
                yield Button(self._yes, id="yes", variant="primary")

    def on_mount(self) -> None:
        self.query_one("#secret", Input).focus()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        self.dismiss(event.value)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.dismiss(self.query_one("#secret", Input).value if event.button.id == "yes" else "")

    def action_cancel(self) -> None:
        self.dismiss("")


GRAPHIC_INSTALLER = "/usr/local/bin/hml-installatore-grafico"


def graphic_installer_available() -> bool:
    """La live ha l'installatore grafico (lo script e il motore web)? Con «Solo testo» non si propone."""
    if (hs.RUN / "text-mode").exists() and not Path("/dev/dri").is_dir():
        return False
    return os.access(GRAPHIC_INSTALLER, os.X_OK)


GRAPHIC_SIMPLE = "semplice.html"           # l'installatore semplice (solo macOS 27), nella stessa finestra


def open_graphic_installer(app, page: str = "") -> int:
    """Apre l'installatore grafico e aspetta che si chiuda. 0 se si è visto; altrimenti la guida resta com'era.
    page: GRAPHIC_SIMPLE per l'installatore semplice; di base la pagina completa."""
    hs.log("guida: apro l'installatore grafico" + (" semplice" if page else ""))
    env = dict(os.environ, HML_INSTALLATORE_PAGINA=page) if page == GRAPHIC_SIMPLE else None
    try:
        with app.suspend():
            rc = subprocess.call([GRAPHIC_INSTALLER], env=env)
    except Exception as exc:  # noqa: BLE001 - senza grafica (o senza sospensione del terminale) si resta nella guida
        hs.log(f"guida: installatore grafico: {type(exc).__name__}: {exc}")
        return 1
    hs.log(f"guida: installatore grafico chiuso ({rc})")
    return rc


GRAPHIC_REQUEST = "installatore-uscita"     # installatore_web.py, POST /api/esci {"verso": ...}
GRAPHIC_WAYS = ("guida", "hackmate", "stambha", "soloefi", "anathema", "riavvia", "spegni")


def graphic_request() -> str:
    """Dove va la persona dopo l'installatore grafico (POST /api/esci): una volta sola, poi il file si toglie."""
    path = hs.RUN / GRAPHIC_REQUEST
    way = hs.read(path).strip()
    try:
        path.unlink(missing_ok=True)
    except OSError:
        pass
    return way if way in GRAPHIC_WAYS else ""


def apply_graphic_request(app, way: str) -> None:
    """Quello che la pagina ha chiesto chiudendosi: avvia HackMate o Stambha con la chiavetta scelta nella pagina, apre
    una schermata della guida, riavvia o spegne (con la domanda della guida). «guida» o niente: si resta dove si era."""
    if not way or way == "guida":
        return
    hs.log(f"guida: dopo l'installatore grafico: {way}")
    app.state = hs.load_state()             # la pagina può aver scelto strada e chiavetta (stesso file di stato)
    if way in ("hackmate", "stambha"):
        app.start_tool(way)
    elif way == "soloefi":
        app.push_screen(SoloEfiScreen())
    elif way == "anathema":
        app.push_screen(AnathemaScreen())
    elif way == "riavvia":
        app.ask_power(EXIT_REBOOT)
    elif way == "spegni":
        app.ask_power(EXIT_POWEROFF)


class _Btn:
    """Descrizione di un pulsante (testo, attivo, visibile): la schermata lo ricrea se cambia."""

    def __init__(self) -> None:
        self.label, self.disabled, self.hidden = "...", False, True


def assist_mac_name() -> str:
    """La voce del menu F9 che copia il programma di assistenza per un macOS 27 già installato."""
    return L("Assistenza per un macOS 27 già installato: copiala su una chiavetta",
             "Assistance for an installed macOS 27: copy it to a stick")


def cpu_rescue_name() -> str:
    """La voce del menu F9 che riporta a un processore il macOS 27 di un disco."""
    return L("macOS 27 non parte? Torna a un processore", "macOS 27 does not start? Go back to one processor")


def wait_name() -> str:
    """La voce del menu F9 che toglie o rimette la correzione delle pause dello schermo sul macOS 27 di un disco."""
    return L("macOS 27: lo schermo si ferma? Togli o rimetti la correzione delle pause",
             "macOS 27: does the screen stop? Remove or put back the fix for the pauses")


def update_name() -> str:
    """La voce del menu F9 che porta driver e correzioni nuovi a un macOS 27 già installato. Non dice «aggiorna Anathema»: se
    cambia la versione di Anathema si rifiuta (hmlaggiorna.controlla_scheda)."""
    return L("Aggiorna le correzioni di un macOS 27 già installato", "Update the fixes of an installed macOS 27")


class AnathemaScreen(StepScreen):
    """macOS 27 con Anathema, costruito dalla live su un'area di lavoro nel disco fisso (hmlanathema).
    Lo stato si legge dal disco: si può uscire e rientrare, la costruzione continua da sola."""

    INDEX = -1
    STEP_NAMES = {
        "pacchetti": ("strumenti di Alpine", "Alpine tools"), "rust": ("Rust", "Rust"),
        "media-kextld": ("strumenti di Anathema", "Anathema tools"), "loader-uefi": ("caricatore UEFI", "UEFI loader"),
        "m27aot": ("ricompilatore", "recompiler"), "liblzraven": ("decompressore", "decompressor"),
        "m27src": ("estrattore", "extractor"), "libcxx": ("intestazioni C++", "C++ headers"),
        "runtime": ("runtime del ricompilatore", "recompiler runtime"),
        "sdk-intestazioni": ("intestazioni dell'SDK Apple", "Apple SDK headers"),
        "kdk": ("kernel di macOS 27.3 (KDK)", "macOS 27.3 kernel (KDK)"),
        "05-src": ("download ed estrazione di macOS 27.3", "macOS 27.3 download and extraction"),
        "20-exports": ("analisi delle librerie", "library analysis"), "30-root": ("sistema di base", "base system"),
        "40-aot": ("ricompilazione dei programmi (la più lunga)", "recompiling programs (the longest)"),
        "50-payload": ("correzioni al sistema", "system fixes"), "81-install": ("volume APFS", "APFS volume"),
        "82-disk": ("disco completo", "complete disk"), "70-stick": ("caricatore e driver", "loader and drivers"),
        "usb-controllo": ("controllo del disco scelto", "check of the chosen disk"),
        "usb-disco": ("scrittura di macOS 27 sul disco", "writing macOS 27 to the disk"),
        "usb-gpt": ("tabella delle partizioni", "partition table"),
        "usb-caricatore": ("caricatore di Anathema sul disco", "Anathema's loader on the disk"),
        "usb-wifi": ("rete Wi-Fi sul disco", "Wi-Fi network on the disk"),
        "usb-pacchetti": ("strumenti per la scrittura", "writing tools"),
        "importa-pacchetti": ("strumenti per aprire la copia", "tools to open the copy"),
        "importa-copia": ("apertura della tua copia", "opening your copy"),
        "importa-download": ("download della tua copia", "downloading your copy"),
        "copia-versione": ("versione di Anathema della copia", "Anathema version of the copy"),
        "intel-driver": ("caricatore con i driver grafici Intel", "loader with the Intel graphics drivers"),
        "metal-pezzi": ("driver Metal per la grafica Intel", "Metal driver for the Intel graphics"),
        "usb-metal": ("driver Metal sul disco", "Metal driver on the disk"),
        "usb-password": ("password per entrare in macOS", "password to log in to macOS"),
        "usb-italiano": ("lingua, fuso orario e tastiera italiani", "Italian language, time zone and keyboard"),
        "usb-processori": ("processori di macOS 27 sul disco", "macOS 27 processors on the disk"),
        "usb-disco-intero": ("macOS a tutto il disco (finisce al primo avvio)",
                             "macOS on the whole disk (finished at first start)"),
        "usb-installato": ("scheda di che cosa c'è sul disco", "record of what is on the disk"),
        "70-processori": ("processori di macOS 27 nel caricatore", "macOS 27 processors in the loader"),
        "intel-opengl": ("OpenGL accelerato Intel (sperimentale)", "accelerated Intel OpenGL (experimental)"),
        "usb-opengl": ("OpenGL accelerato Intel nel disco", "accelerated Intel OpenGL on the disk"),
    }

    def heading(self) -> str:
        if hana.on_stick() or hana.stick_copy_part():
            return L("macOS 27 con Anathema: installazione dalla chiavetta (ricerca)",
                     "macOS 27 with Anathema: install from the stick (research)")
        return L("macOS 27 con Anathema: costruzione sul disco fisso (ricerca)",
                 "macOS 27 with Anathema: build on the hard disk (research)")

    def body(self) -> ComposeResult:
        yield Static(f"{self.sym.badge('wait')} " + L("Controllo il computer e i dischi...",
                                                      "Checking the computer and the disks..."), id="hana-state")
        yield OptionList(id="hana-list", classes="hidden")
        yield Input(placeholder="AGREE", id="hana-agree", classes="hidden")
        yield Static("", id="hana-cpu")
        yield Static("", id="hana-msg")
        yield Static("", id="hana-log")

    def actions(self) -> ComposeResult:
        yield Button(L("← Torna alla guida", "← Back to the guide"), id="back")
        yield Button("...", id="primary", variant="primary", disabled=True)

    def on_mount(self) -> None:
        self._buttons: tuple = ()
        self._mode = ""
        self._cands: list[dict] = []
        self._reqs: list[dict] | None = None
        self._stick_tried = False
        self._plan: dict | None = None       # driver grafici Intel adatti a questo computer (hana.intel_plan)
        self._intel_on: dict = {}            # quelli che ci sono già nel caricatore
        self._login_pw = ""                  # la password per entrare in macOS, dalla domanda a «scrivi»
        self._intel_ready = False            # chiavetta completa: i driver di questa scheda sono già lì
        self._room: dict[str, str] = {}      # le scelte dei driver: perché non c'è posto per prepararle ('' = si può)
        self._intel_offered = False
        self._opencore: list[str] = []       # dischi con una EFI di OpenCore o Clover (hana.opencore_disks)
        self._cpu_disks: list[dict] = []     # dischi con il caricatore di Anathema (hana.cpu_disks)
        self._cpu_advice: dict | None = None  # il consiglio di hwprobe sui processori
        self.refresh_state()
        self.set_interval(5, self._tick)

    def _tick(self) -> None:
        if self._mode == "running":
            self.refresh_state(light=True)

    @work(thread=True, exclusive=True, group="hana-state")
    def refresh_state(self, light: bool = False) -> None:
        if not light and not self._stick_tried and not hana._mounted(hana.area_mnt()):
            # la «chiavetta completa»: macOS 27 è già sulla chiavetta, si apre da solo (niente Internet né disco fisso)
            self._stick_tried = True
            if hana.stick_copy_part():
                ok, why = hana.open_stick_copy()
                if not ok:
                    self.app.call_from_thread(self._say, "warn", why)
        st = {"open": hana._mounted(hana.area_mnt()), "running": hana.running()}
        st["stick"] = st["open"] and hana.on_stick()
        st["progress"] = hana.progress() if st["open"] else {}
        st["built"] = st["open"] and hana.built()
        st["phase"] = hana.load_state().get("phase", "")
        if st["built"]:
            if self._plan is None:
                self._plan = hana.intel_plan()
            self._intel_on = hana.intel_state()
            plan = self._plan or {}       # con la rete e l'audio che la guida mette da sola
            self._intel_ready = hana.intel_ready(self._plan, plan.get("network") or "0", False, plan.get("audio", ""))
            self._room = {k: hana.drivers_space(plan, *v) for k, v in self._driver_choices().items()}
        if not light:
            if not st["running"]:    # mai mentre si scrive un disco: la sua partizione EFI non si tocca
                self._cpu_disks = hana.cpu_disks()
                self._opencore = hana.opencore_disks()
                if self._cpu_advice is None:
                    self._cpu_advice = hana.cpu_advice()
            if self._reqs is None:
                self._reqs = hana.requirements()
            if not st["open"]:
                self._cands = hana.candidates()
        self.app.call_from_thread(self._show_state, st)

    # -- disegno ---------------------------------------------------------------------------------
    def _steps_text(self, prog: dict) -> str:
        s = self.sym
        lines = []
        last = {}
        for name, outcome, minutes in prog.get("done") or []:   # di un passo riprovato conta l'ultimo esito
            last.pop(name, None)
            last[name] = (outcome, minutes)
        for name, (outcome, minutes) in last.items():
            label = self.STEP_NAMES.get(name, (name, name))[0 if get_lang() == "it" else 1]
            badge = s.badge("ok" if outcome == "OK" else ("info" if name == "00-preflight" else "block"))
            lines.append(f" {badge} {escape(label)}  [{C_DIM}]{minutes} min[/]")
        if prog.get("current") and prog.get("running"):
            cur = prog["current"]
            label = self.STEP_NAMES.get(cur, (cur, cur))[0 if get_lang() == "it" else 1]
            lines.append(f" {s.badge('wait')} [b]{escape(label)}[/b]")
        if not prog.get("running") and last.get("copia-versione", ("OK",))[0] != "OK":
            lines.append(L("[b]La copia di macOS 27 è di un'altra versione di Anathema, o non si sa di quale:[/b] con i "
                           "driver di questa live non va. Elimina l'area di lavoro e rifai la copia, oppure scarica di "
                           "nuovo quella giusta senza cambiarle nome. Non è stato cambiato niente.",
                           "[b]The macOS 27 copy is from another version of Anathema, or from an unknown one:[/b] it does "
                           "not work with this live's drivers. Delete the work area and build the copy again, or download "
                           "the right one again and keep its name. Nothing was changed."))
        return "\n".join(lines)

    def _show_state(self, st: dict) -> None:
        primary, second, third, cpu, gfx = _Btn(), _Btn(), _Btn(), _Btn(), _Btn()
        self._draw(st, primary, second, third)
        if self._cpu_disks and not st.get("running"):
            cpu.label, cpu.hidden = L("Processori", "Processors"), False
        if st.get("built") and graphic_installer_available():
            # la stessa installazione in una finestra grafica (installatore_web.py): mentre scrive mostra l'avanzamento
            gfx.label, gfx.hidden = L("Installatore grafico", "Graphical installer"), False
        self.set_text("#hana-cpu", "" if st.get("running") else self._cpu_lines())
        other = hana.loader_for_other_pc(self._plan or {}, self._intel_on)
        if (st.get("stick") and self._intel_ready and (other or not self._intel_on) and not st.get("running")
                and not self._intel_offered and self.app.screen is self):
            self._intel_offered = True       # la prima volta la scelta del driver si apre da sola
            self.call_later(self._ask_intel)
        spec = (str(primary.label), primary.disabled, None if second.hidden else str(second.label),
                None if third.hidden else str(third.label), None if cpu.hidden else str(cpu.label),
                None if gfx.hidden else str(gfx.label))
        if spec != self._buttons:
            self._buttons = spec
            # pulsanti nuovi invece di cambiare scritta: così la larghezza segue sempre il testo
            self.call_later(self._remount_buttons, spec)

    async def _remount_buttons(self, spec: tuple) -> None:
        try:
            bar = self.query_one("#actions", Horizontal)
        except NoMatches:
            return
        for bid in ("#primary", "#second", "#third", "#cpu", "#grafico"):
            for old in bar.query(bid):
                await old.remove()
        label, disabled, second, third, cpu, gfx = spec
        new = [Button(label, id="primary", variant="primary", disabled=disabled)]
        if third is not None:
            new.append(Button(third, id="third"))
        if cpu is not None:
            new.append(Button(cpu, id="cpu"))
        if gfx is not None:
            new.append(Button(gfx, id="grafico"))
        if second is not None:
            new.append(Button(second, id="second"))
        await bar.mount(*new)
        if self.focused is None and not disabled:
            new[0].focus()       # Invio funziona subito, senza Tab

    def _draw(self, st: dict, primary: "_Btn", second: "_Btn", third: "_Btn") -> None:
        try:
            lst = self.query_one("#hana-list", OptionList)
            agree = self.query_one("#hana-agree", Input)
        except NoMatches:
            return
        s = self.sym
        prog = st.get("progress") or {}
        lst.add_class("hidden")
        agree.add_class("hidden")
        tail = "\n".join(escape(x) for x in (prog.get("tail") or [])[-8:])
        self.set_text("#hana-log", tail if st["open"] else "")
        if st["running"]:
            self._mode = "running"
            writing = st.get("phase") == "scrivi"
            importing = st.get("phase") == "importa"
            intel = st.get("phase") == "intel"
            self.set_text("#hana-state", "\n".join([
                f"{s.badge('wait')} " + (L("[b]Installo macOS 27 sul disco.[/b] Non spegnere il computer e non "
                                           "togliere chiavette o dischi.",
                                           "[b]Installing macOS 27 on the disk.[/b] Do not power off the "
                                           "computer or unplug sticks or disks.") if writing else
                                         L("[b]Scarico e apro la tua copia.[/b] Il download dipende dalla "
                                           "connessione (circa 15–20 GB); se si interrompe riprende da dove era.",
                                           "[b]Downloading and opening your copy.[/b] The download depends on the "
                                           "connection (about 15–20 GB); if it stops it resumes where it was.")
                                         if importing else
                                         L("[b]Aggiungo la rete e l'audio al caricatore.[/b] Se sono già sulla chiavetta "
                                           "bastano pochi minuti, altrimenti li scarico (di solito meno di un'ora).",
                                           "[b]Adding networking and sound to the loader.[/b] If they are already on the "
                                           "stick it takes a few minutes, otherwise I download them (usually under an "
                                           "hour).")
                                         if intel and self._no_intel() else
                                         L("[b]Aggiungo i driver grafici Intel al caricatore.[/b] Scarico i driver da "
                                           "Apple e li preparo: di solito meno di un'ora (con OpenGL accelerato "
                                           "qualche minuto in più), dipende dalla connessione.",
                                           "[b]Adding the Intel graphics drivers to the loader.[/b] I download the "
                                           "drivers from Apple and prepare them: usually under an hour (a few more "
                                           "minutes with accelerated OpenGL), it depends on the connection.")
                                         if intel else
                                         L("[b]Costruzione in corso.[/b] Ci vogliono ore: puoi tornare alla guida, "
                                           "continua da sola. Non spegnere il computer.",
                                           "[b]Build running.[/b] It takes hours: you can go back to the guide, it "
                                           "carries on by itself. Do not power off the computer.")),
                "", self._steps_text(prog)]))
            primary.label = L("Ferma", "Stop")
            return
        if st["built"] and st.get("phase") == "scrivi" and prog.get("finished") \
                and prog.get("failed") not in ("usb-metal", "usb-wifi", "usb-controllo", "usb-disco") \
                and (prog.get("failed") != "usb-password" or hana.written_drivers()):
            self._mode = "written"
            self.set_text("#hana-state", "\n".join([
                f"{s.badge('ok')} " + L("[b]macOS 27 è sul disco.[/b]", "[b]macOS 27 is on the disk.[/b]"),
                L("Riavvia e, con Secure Boot disattivato, scegli nel menu di avvio la voce «macOS 27 Golden Gate» "
                  "(su un disco interno) o la voce UEFI del disco USB. È una prova di ricerca: annota fin dove "
                  "arriva e se tastiera e mouse rispondono, e manda il rapporto (menu F9 → Rapporto hardware per "
                  "Anathema).",
                  "Restart and, with Secure Boot off, pick «macOS 27 Golden Gate» in the boot menu (internal disk) "
                  "or the USB disk's UEFI entry. It is a research test: note how far it gets and whether keyboard "
                  "and mouse respond, and send the report (F9 menu → Hardware report for Anathema)."),
                *self._written_lines(),
                self._privacy_line(),
                *self._after_install_lines(),
                *self._disk_whole_lines(),
                *self._login_lines(),
                *self._refused_lines(),
                *self._intel_lines(st),
                *([] if st.get("stick") else
                  ["", L("Quando hai finito, elimina l'area di lavoro per liberare lo spazio sul disco.",
                         "When you are done, delete the work area to free the space on the disk.")])]))
            primary.label = L("Installa su un altro disco", "Install on another disk")
            self._intel_button(third)
            second.label = L("Elimina l'area di lavoro", "Delete the work area")
            second.hidden = bool(st.get("stick"))
            return
        if st["built"]:
            self._mode = "built"
            self.set_text("#hana-state", "\n".join([
                f"{s.badge('ok')} " + (L("[b]macOS 27 è già su questa chiavetta, pronto da installare.[/b] "
                                         "Non servono Internet né spazio sul disco fisso.",
                                         "[b]macOS 27 is already on this stick, ready to install.[/b] Neither "
                                         "the Internet nor space on the hard disk is needed.")
                                       if st.get("stick") else
                                       L("[b]La tua copia è pronta.[/b]", "[b]Your copy is ready.[/b]")
                                       if st.get("phase") == "importa" else
                                       L("[b]Costruzione finita.[/b]", "[b]Build finished.[/b]")),
                self._steps_text(prog), "",
                L(f"Ora macOS 27 va installato su un disco da almeno {hs.human_size(hana.TARGET_BYTES)}: un SSD o "
                  "un disco interno libero, oppure una chiavetta da 64 GB o un disco esterno. Il disco scelto viene "
                  "cancellato tutto e ci vanno macOS 27 e il caricatore di Anathema. Se il disco è più grande, "
                  "macOS prende da solo tutto lo spazio al primo avvio.",
                  f"Now macOS 27 goes onto a disk of at least {hs.human_size(hana.TARGET_BYTES)}: a free SSD or "
                  "internal disk, or a 64 GB stick or external disk. The chosen disk is erased completely and gets "
                  "macOS 27 and Anathema's loader. If the disk is larger, macOS takes all the space by itself at "
                  "the first start."),
                *self._login_later(),
                *self._refused_lines(),
                *self._intel_lines(st)]))
            primary.label = L("Installa su un disco", "Install on a disk")
            self._intel_button(third)
            second.label = L("Elimina l'area di lavoro", "Delete the work area")
            second.hidden = bool(st.get("stick"))
            return
        if st["open"]:
            self._mode = "open"
            failed = prog.get("failed")
            lines = []
            if failed == "importa-download":
                lines += [f"{s.badge('block')} " + L("[b]Il download della tua copia non è riuscito:[/b] controlla "
                                                    "l'indirizzo e la rete. Riprovando riprende da dove era.",
                                                    "[b]Downloading your copy failed:[/b] check the address and "
                                                    "the network. Trying again resumes where it was."), ""]
                failed = ""
            if failed in ("importa-copia", "importa-pacchetti"):
                lines += [f"{s.badge('block')} " + L("[b]La tua copia non si è aperta:[/b] password sbagliata, "
                                                    "file incompleto o rete assente. Puoi riprovare.",
                                                    "[b]Your copy did not open:[/b] wrong password, incomplete "
                                                    "file or no network. You can try again."), ""]
                failed = ""
            if hana.has_programs_copy():
                lines += [f"{s.badge('ok')} " + L("[b]Programmi ricompilati dalla tua copia pronti:[/b] la "
                                                 "costruzione salterà il passo più lungo.",
                                                 "[b]Recompiled programs from your copy ready:[/b] the build "
                                                 "will skip the longest step."), ""]
            if failed:
                label = self.STEP_NAMES.get(failed, (failed, failed))[0 if get_lang() == "it" else 1]
                lines += [f"{s.badge('block')} " + L(f"[b]La costruzione si è fermata a: {escape(label)}.[/b] "
                                                    "Puoi riprovare: riparte da lì.",
                                                    f"[b]The build stopped at: {escape(label)}.[/b] "
                                                    "You can try again: it resumes from there."),
                          self._steps_text(prog), ""]
            lines += [
                f"{s.badge('ok')} " + L("[b]Area di lavoro pronta.[/b]", "[b]Work area ready.[/b]"),
                L("La costruzione scarica da Apple macOS 27.3 (circa 19 GB) e le intestazioni dell'SDK di "
                  "macOS. Le loro licenze le devi accettare tu: quella della beta chiede riservatezza, quella "
                  "dell'SDK di norma ne consente l'uso solo su computer Apple. Se le hai lette e le accetti, "
                  "scrivi AGREE qui sotto.",
                  "The build downloads from Apple macOS 27.3 (about 19 GB) and the macOS SDK headers. You "
                  "must accept their licenses yourself: the beta's asks for confidentiality, the SDK's normally "
                  "allows its use on Apple computers only. If you have read and accept them, type AGREE below."),
                L("Poi ci vogliono ore. Il computer deve restare acceso e collegato a Internet.",
                  "Then it takes hours. The computer must stay on and connected to the Internet.")]
            can_build = hana.enough_memory_to_build()
            if not can_build:
                lines += ["", f"{s.badge('warn')} " + L(
                    "[b]Per costruire servono almeno 16 GB di memoria[/b] e questo computer ne ha meno: puoi usare "
                    "una tua copia già pronta («Usa la mia copia»).",
                    "[b]Building needs at least 16 GB of memory[/b] and this computer has less: you can use a ready "
                    "copy of yours (\"Use my copy\").")]
            self.set_text("#hana-state", "\n".join(lines))
            if can_build:
                agree.remove_class("hidden")
            primary.disabled = not can_build
            primary.label = L("Avvia la costruzione", "Start the build") if not failed else L("Riprova", "Try again")
            second.label = L("Chiudi l'area di lavoro", "Close the work area")
            second.hidden = False
            third.label = L("Usa la mia copia", "Use my copy")
            third.hidden = False
            return
        self._mode = "start"
        reqs = self._reqs or []
        lines = [L("Anathema avvia macOS 27 sui PC con un proprio caricatore, senza OpenCore. È un progetto di "
                   "ricerca: su PC reali è arrivato alla scrivania solo in pochi casi. La costruzione richiede ore e "
                   "molto spazio, quindi si fa sul disco fisso: su una partizione con almeno "
                   f"{hs.human_size(hana.MIN_FREE)} liberi creo un solo file (cartella {hana.AREA_DIR}). Non "
                   "formatto e non ridimensiono nulla; alla fine quel file si elimina e lo spazio torna libero.",
                   "Anathema boots macOS 27 on PCs with its own loader, without OpenCore. It is a research "
                   "project: on real PCs it has reached the desktop only in a few cases. The build takes hours and "
                   "a lot of space, so it is done on the hard disk: on a partition with at least "
                   f"{hs.human_size(hana.MIN_FREE)} free I create a single file (folder {hana.AREA_DIR}). Nothing "
                   "is formatted or resized; at the end that file is deleted and the space is free again."), "",
                 self._privacy_line(), ""]
        lines += [f" {s.badge('ok' if r['ok'] else 'block')} {escape(r['text'])}" for r in reqs]
        usable = [c for c in self._cands if c["ok"] or c["has_area"]]
        lines += ["", L("[b]Dove lavorare:[/b]", "[b]Where to work:[/b]")]
        if not any(c["fstype"] in hana.FS_OK for c in self._cands):
            lines.append(L("   Non trovo partizioni adatte (NTFS, exFAT o Linux) su un disco del computer.",
                           "   No suitable partitions (NTFS, exFAT or Linux) found on the computer's disks."))
        for c in self._cands:      # anche i dischi vuoti, le FAT32, quelli di un Mac: si vede perché non vanno
            if not (c["ok"] or c["has_area"]):
                what = " ".join(x for x in (hana.fs_name(c["fstype"]), c["label"], c["model"],
                                            hs.human_size(c["size"]) if c.get("size") else "") if x)
                lines.append(f"   [{C_DIM}]{escape(c['dev'])} {escape(what)}: {escape(c['why'])}[/]")
        self.set_text("#hana-state", "\n".join(lines))
        lst.clear_options()
        for i, c in enumerate(usable):
            where = " ".join(x for x in (c["label"], c["model"]) if x)
            extra = L("area già presente: riprendi", "work area already there: resume") if c["has_area"] else \
                L(f"{hs.human_size(c['free'])} liberi", f"{hs.human_size(c['free'])} free")
            lst.add_option(Option(escape(f"{c['dev']}  {hana.FS_NAMES.get(c['fstype'], c['fstype'])}  {where}  "
                                         f"({extra})"), id=str(i)))
        self._usable = usable
        if usable:
            lst.remove_class("hidden")
            lst.highlighted = 0
        # la memoria serve per costruire, non per aprire l'area e usare una propria copia: lì basta la rete
        ready = all(r["ok"] for r in reqs if r["id"] == "rete") and bool(usable)
        primary.label = L("Prepara l'area di lavoro", "Prepare the work area")
        primary.disabled = not ready
        if any(c["has_area"] for c in usable):
            second.label = L("Elimina l'area di lavoro", "Delete the work area")
            second.hidden = False

    # -- azioni ----------------------------------------------------------------------------------
    def _say(self, badge: str, text: str) -> None:
        self.set_text("#hana-msg", f"{self.sym.badge(badge)} {escape(text)}" if text else "")

    def _selected(self) -> dict | None:
        lst = self.query_one("#hana-list", OptionList)
        usable = getattr(self, "_usable", [])
        if lst.highlighted is None or lst.highlighted >= len(usable):
            return None
        return usable[lst.highlighted]

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id
        if bid == "back":
            self.app.pop_screen()
        elif bid == "primary":
            {"start": self._ask_open, "open": self._start_build, "running": self._ask_stop,
             "built": self._ask_write, "written": self._ask_write}.get(self._mode, lambda: None)()
        elif bid == "third":
            if self._mode == "open":
                self._ask_copy_source()
            else:
                self._ask_intel()
        elif bid == "second":
            if self._mode == "open":
                self._close()
            else:
                self._ask_remove()
        elif bid == "cpu":
            self._ask_cpu()
        elif bid == "grafico":
            self._open_graphic()

    def _open_graphic(self) -> None:
        """L'installatore grafico: le stesse funzioni e le stesse conferme, in una finestra. Se la grafica non parte si resta
        qui, con un avviso: tutto si può fare anche da questa guida."""
        rc = open_graphic_installer(self.app)
        way = graphic_request()
        if way and way != "guida":
            apply_graphic_request(self.app, way)
            return
        if rc != 0:
            self._say("warn", L("L'installatore grafico non è partito su questo schermo: continua da qui, è la stessa "
                                "installazione.",
                                "The graphical installer did not start on this screen: carry on from here, it is the "
                                "same installation."))
        self.refresh_state()

    def _ask_open(self) -> None:
        c = self._selected()
        if not c:
            return
        text = L(f"Su {c['dev']} creo la cartella {hana.AREA_DIR} con un file di lavoro da "
                 f"{hs.human_size(hana.AREA_BYTES)} (occupa spazio solo man mano che serve). Non cancello e non "
                 "sposto nulla di ciò che c'è già. Poi scarico i pacchetti di Alpine e il codice di Anathema.",
                 f"On {c['dev']} I create the {hana.AREA_DIR} folder with a {hs.human_size(hana.AREA_BYTES)} work "
                 "file (it takes space only as needed). I delete and move nothing that is already there. Then I "
                 "download Alpine's packages and Anathema's source.")
        self.app.push_screen(ConfirmModal(L("Preparare l'area di lavoro?", "Prepare the work area?"), text,
                                          L("Prepara", "Prepare")),
                             lambda ok: self._open(c) if ok else None)

    @work(thread=True, exclusive=True, group="hana-do")
    def _open(self, c: dict) -> None:
        say = lambda b, m: self.app.call_from_thread(self._say, b, m)  # noqa: E731
        say("wait", L("Preparo l'area di lavoro...", "Preparing the work area..."))
        for fn, msg in ((lambda: hana.open_area(c["dev"], c["fstype"]), ""),
                        (hana.bootstrap, L("Scarico i pacchetti di Alpine...", "Downloading Alpine's packages...")),
                        (hana.source, L("Scarico il codice di Anathema...", "Downloading Anathema's source..."))):
            if msg:
                say("wait", msg)
            ok, why = fn()
            if not ok:
                say("warn", why)
                self.refresh_state()
                return
        say("", "")
        self.refresh_state()

    def _start_build(self) -> None:
        if self.query_one("#hana-agree", Input).value.strip() != "AGREE":
            self._say("warn", L("Per avviare scrivi AGREE: vuol dire che accetti le licenze Apple.",
                                "To start, type AGREE: it means you accept Apple's licenses."))
            return
        ok, why = hana.start("completa", licenses=True)
        self._say("ok" if ok else "warn", "" if ok else why)
        self.refresh_state(light=True)

    @staticmethod
    def _privacy_line() -> str:
        """Gli avvisi di sicurezza degli autori di Anathema (ARCHITECTURE.md, «Security limitations»)."""
        return f"[{C_WARN}]" + L(
            "Attenzione: in questo macOS le protezioni di sicurezza e i permessi della privacy non funzionano ancora "
            "davvero. Un programma può leggere i tuoi dati senza chiedere. Usalo solo per prova: niente password vere, "
            "account Apple personale o documenti importanti.",
            "Warning: in this macOS the security protections and privacy permissions do not really work yet. A "
            "program can read your data without asking. Use it only for testing: no real passwords, personal Apple "
            "account or important documents.") + "[/]"

    def _disk_whole_lines(self) -> list[str]:
        """Dopo la scrittura: macOS si allarga da solo a tutto il disco al primo avvio (o perché no)."""
        s = self.sym
        whole = hana.disk_whole()
        side = hana.side_written()
        lines = []
        if side.get("tabella"):
            table = side["tabella"].replace("/work/", str(hana.work_dir()) + "/", 1)
            lines = ["", f"{s.badge('ok')} " + L(
                f"[b]Accanto agli altri sistemi:[/b] macOS 27 è nella partizione {side.get('apfs', '?')} e il caricatore "
                f"nella partizione EFI {side.get('esp', '?')} ({escape(side.get('caricatore', ''))}); le altre partizioni "
                "sono rimaste identiche. All'accensione scegli «macOS 27 Golden Gate» dal menu di avvio del PC. La tabella "
                f"delle partizioni di prima è salvata in {escape(table)} (e in \\anathema\\tabella-prima.gpt nella EFI): per "
                f"rimetterla, dalla live, «sgdisk --load-backup=FILE DISCO».",
                f"[b]Next to the other systems:[/b] macOS 27 is in partition {side.get('apfs', '?')} and the loader in "
                f"EFI partition {side.get('esp', '?')} ({escape(side.get('caricatore', ''))}); the other partitions are "
                "unchanged. At power-on choose «macOS 27 Golden Gate» from the PC's boot menu. The previous partition "
                f"table is saved in {escape(table)} (and in \\anathema\\tabella-prima.gpt on the EFI): to put it back, "
                "from the live, «sgdisk --load-backup=FILE DISK».")]
        if whole["state"] == "ok" and side.get("tabella"):
            return lines + ["", f"{s.badge('ok')} " + L(
                f"[b]Lo spazio scelto per macOS:[/b] al primo avvio macOS si allarga da solo e prende anche i "
                f"{hs.human_size(whole['free'])} che seguono la sua partizione, senza toccare le altre. Com'è andata è "
                "scritto in /Library/Logs/HackMate/allarga-disco.log.",
                f"[b]The chosen space for macOS:[/b] at the first start macOS grows by itself and also takes the "
                f"{hs.human_size(whole['free'])} after its partition, without touching the others. How it went is "
                "written in /Library/Logs/HackMate/allarga-disco.log.")]
        if whole["state"] == "ok":
            return lines + ["", f"{s.badge('ok')} " + L(
                f"[b]Tutto il disco per macOS:[/b] al primo avvio macOS si allarga da solo e prende anche i "
                f"{hs.human_size(whole['free'])} rimasti liberi (il sistema scritto ne occupa circa 36). Ci vuole "
                "qualche minuto dopo l'accensione; poi in Impostazioni di Sistema → Generali → Archiviazione si vede "
                "tutto il disco. Com'è andata è scritto in /Library/Logs/HackMate/allarga-disco.log.",
                f"[b]The whole disk for macOS:[/b] at the first start macOS grows by itself and also takes the "
                f"{hs.human_size(whole['free'])} left free (the written system takes about 36). It takes a few "
                "minutes after power-on; then System Settings → General → Storage shows the whole disk. How it went "
                "is written in /Library/Logs/HackMate/allarga-disco.log.")]
        if whole["state"] == "failed":
            return lines + ["", f"{s.badge('warn')} " + L(
                "[b]macOS userà solo circa 36 GB del disco:[/b] l'allargamento automatico non si è potuto preparare. "
                "macOS funziona lo stesso; per prendere il resto, in macOS apri il Terminale e scrivi "
                "«diskutil list», poi «sudo diskutil apfs resizeContainer diskXsY 0» con la partizione «Apple_APFS» "
                "del disco (di solito disk0s2).",
                "[b]macOS will use only about 36 GB of the disk:[/b] the automatic enlargement could not be prepared. "
                "macOS works anyway; to take the rest, open Terminal in macOS and type «diskutil list», then "
                "«sudo diskutil apfs resizeContainer diskXsY 0» with the disk's «Apple_APFS» partition (usually "
                "disk0s2).")]
        return lines

    def _written_lines(self) -> list[str]:
        """Dopo l'installazione: che cosa è finito davvero sul disco (hana.written_drivers), anche quando non c'è niente."""
        on = hana.written_drivers()
        if not on:
            return []
        yes, no = L("sì", "yes"), "no"
        net = {"1": "Ethernet Intel", "re": "Ethernet Realtek", "alc": "Ethernet Killer/Atheros",
               "wifi": L("Wi-Fi Intel e adattatori USB", "Intel Wi-Fi and USB adapters"),
               "anawifi": L("Wi-Fi Intel con il driver di Anathema", "Intel Wi-Fi with Anathema's driver")
               }.get(on.get("rete", "0"), "")
        graphics = bool(on.get("modello")) and on.get("senza_intel") != "1"
        found = [(L("grafica Intel", "Intel graphics"), yes if graphics else no),
                 (L("Metal", "Metal"), yes if on.get("metal") == "1" else no),
                 (L("rete", "networking"), f"{yes} ({net})" if net else no),
                 (L("audio", "sound"), yes if on.get("audio") else no)]
        if on.get("opengl") == "1":
            found.append((L("OpenGL accelerato", "accelerated OpenGL"), yes))
        nothing = not (graphics or net or on.get("audio"))
        line = L("[b]Driver su questo disco:[/b] ", "[b]Drivers on this disk:[/b] ") + ", ".join(f"{k} {v}" for k, v in found)
        if nothing:
            line += L(". È il caricatore di base: per averli aggiungili e installa di nuovo.",
                      ". This is the basic loader: to have them, add them and install again.")
        lines = [f"{self.sym.badge('warn' if nothing else 'ok')} {line}"]
        if on.get("lingua") == "it":
            keys = on.get("tastiera") == "it"
            lines.append(f"{self.sym.badge('ok')} " + L(
                "[b]macOS 27 in italiano:[/b] lingua, paese e ora italiani" + (", tastiera italiana." if keys else "."),
                "[b]macOS 27 in Italian:[/b] Italian language, country and time" + (", Italian keyboard." if keys else ".")))
        elif any(step == "usb-italiano" for step, _r, _m in hana.progress().get("done", [])):
            lines.append(f"{self.sym.badge('warn')} " + L(
                "Lingua e tastiera italiane non si sono potute mettere: macOS 27 parte in inglese, con la tastiera "
                "americana. Si cambiano in Impostazioni di Sistema (System Settings › General › Language & Region, e Keyboard).",
                "The Italian language and keyboard could not be set: macOS 27 starts in English, with the American keyboard. "
                "Change them in System Settings › General › Language & Region, and Keyboard."))
        if on.get("attesa", "corretta") != "corretta":
            lines.append(f"{self.sym.badge('warn')} " + L(
                "La correzione per le pause dello schermo non è su questo disco: aprendo un programma può fermarsi 10 secondi.",
                "The fix for the screen pauses is not on this disk: opening a program may freeze it for 10 seconds."))
        if on.get("caricatore") == "copia":
            lines.append(f"{self.sym.badge('warn')} " + L(
                "La correzione delle prese USB non è su questo disco: una chiavetta può non comparire in qualche presa.",
                "The USB port fix is not on this disk: a stick may not show up in some ports."))
        if hana.ASSIST in on.get("aggiunte", "").split(","):
            lines.append(f"{self.sym.badge('ok')} " + L(
                "[b]Assistenza a distanza:[/b] installata, spenta finché non la apri.",
                "[b]Remote assistance:[/b] installed, off until you open it."))
        elif "aggiunte" in on and hana.assist_available():
            lines.append(f"{self.sym.badge('info')} " + L("[b]Assistenza a distanza:[/b] non installata.",
                                                          "[b]Remote assistance:[/b] not installed."))
        if on.get("installato") == "0":
            lines.append(f"{self.sym.badge('warn')} " + L(
                "macOS 27 è a posto, ma non sono riuscito a scrivere sul disco la scheda che dice che cosa c'è installato.",
                "macOS 27 is fine, but the record of what is installed could not be written to the disk."))
        return lines

    def _refused_lines(self) -> list[str]:
        """L'ultima richiesta di driver non è partita: il motivo resta finché non si riprova o si tolgono."""
        why = hana.intel_refused()
        return ["", f"{self.sym.badge('block')} " + L("[b]I driver non sono stati aggiunti:[/b] ",
                                                      "[b]The drivers were not added:[/b] ") + escape(why)] if why else []

    def _after_install_lines(self) -> list[str]:
        """Dopo l'installazione: una vecchia EFI di OpenCore da non scegliere, e come accendere tutti i processori."""
        s, lines = self.sym, []
        if self._opencore:
            where = escape(", ".join(self._opencore))
            lines += ["", f"{s.badge('warn')} " + L(
                f"[b]C'è anche un altro caricatore (OpenCore o Clover) su {where}.[/b] Non avvia macOS 27: all'accensione "
                "scegli «macOS 27 Golden Gate», non quello. Se è su una chiavetta, toglila.",
                f"[b]There is another loader (OpenCore or Clover) on {where}.[/b] It does not start macOS 27: at power-on "
                "pick «macOS 27 Golden Gate», not that one. If it is on a stick, unplug it.")]
        cpus = hana.written_drivers().get("processori", "")
        if cpus and cpus != "1":
            lines += ["", f"{s.badge('warn')} " + L(
                "[b]macOS 27 parte con tutti i processori:[/b] su alcuni computer può bloccarsi. Se lo schermo "
                "resta nero o fermo per più di 5 minuti, o il computer si riavvia da solo: spegni, avvia da questa chiavetta, "
                f"premi F9 e scegli «{cpu_rescue_name()}». Non serve reinstallare.",
                "[b]macOS 27 starts with all the processors:[/b] on some computers it may hang. If the "
                "screen stays black or frozen for more than 5 minutes, or the computer restarts by itself: power off, start "
                f"from this stick, press F9 and pick \"{cpu_rescue_name()}\". No need to reinstall.")]
        elif (self._cpu_advice or {}).get("why") != "one" and any(
                d.get("cpus") == "1" and not d.get("try") and not d.get("tried") for d in self._cpu_disks):
            lines += ["", f"{s.badge('info')} " + L(
                "macOS 27 parte con un solo processore, il modo più prudente ma lento. Quando la scrivania funziona, torna qui "
                "con la chiavetta e premi «Processori» per provarli tutti.",
                "macOS 27 starts with one processor, the most careful way but slow. Once the desktop works, come back here "
                "with the stick and press \"Processors\" to try all of them.")]
        lines += ["", f"{s.badge('info')} " + L(
            "[b]Chiavette e dischi USB in macOS 27:[/b] usa FAT32 o exFAT. NTFS, dischi Mac cifrati di vecchio tipo e la parte "
            "Linux di questa chiavetta non si aprono, e macOS non avvisa. Non premere mai «Inizializza»: cancella tutto. "
            "Con lo schermo bloccato macOS rifiuta le chiavette nuove: sbloccalo prima di infilarle. Se l'avevi già "
            "infilata, toglila e rimettila.",
            "[b]USB sticks and disks in macOS 27:[/b] use FAT32 or exFAT. NTFS, old-style encrypted Mac disks and the Linux "
            "part of this stick do not open, and macOS does not say so. Never press \"Initialize\": it erases everything. "
            "While the screen is locked macOS refuses new sticks: unlock it before plugging them in. If yours was "
            "already in, unplug it and plug it in again.")]
        return lines

    def _login_lines(self) -> list[str]:
        """Dopo la scrittura: utente e password di quel disco."""
        user, password, kind = hana.disk_login()
        if not user or not (password or kind in ("scelta", "incerta")):
            return []
        if kind == "incerta":
            copy = hana.copy_login()[1]
            chosen = f"[b]{escape(password)}[/b]" if password else L("quella che hai scelto", "the one you chose")
            return ["", f"{self.sym.badge('warn')} " + L(
                f"Per entrare in macOS 27: utente [b]{escape(user)}[/b]. [b]Le password da provare sono due[/b], non si è "
                f"potuto controllare quale vale: {chosen} oppure [b]{escape(copy)}[/b] (annotale). Se non va nessuna delle "
                "due installa di nuovo.",
                f"To log in to macOS 27: user [b]{escape(user)}[/b]. [b]There are two passwords to try[/b], it could not be "
                f"checked which one is valid: {chosen} or [b]{escape(copy)}[/b] (write them down). If neither works install "
                "again.")]
        if not password:
            return ["", L(f"Per entrare in macOS 27: utente [b]{escape(user)}[/b], password quella che hai scelto prima di "
                          "installare (qui non è più scritta).",
                          f"To log in to macOS 27: user [b]{escape(user)}[/b], password the one you chose before installing "
                          "(it is no longer written here).")]
        lines = ["", L(f"Per entrare in macOS 27: utente [b]{escape(user)}[/b], password [b]{escape(password)}[/b] "
                       "(annotala).",
                       f"To log in to macOS 27: user [b]{escape(user)}[/b], password [b]{escape(password)}[/b] "
                       "(write it down).")]
        if kind == "base":
            lines.append(L("È quella proposta, scritta in un progetto pubblico: la conoscono tutti. Se nel Mac metti dati "
                           "veri cambiala in Impostazioni di Sistema › Utenti e gruppi.",
                           "It is the suggested one, written in a public project: everybody knows it. If the Mac holds real "
                           "data change it in System Settings › Users & Groups."))
        elif kind == "copia" and hana.password_refused():
            lines.append(f"{self.sym.badge('warn')} " + L(
                "[b]La password scelta non si è potuta mettere su questo disco:[/b] vale quella qui sopra, della copia.",
                "[b]The password you chose could not be put on this disk:[/b] the one above, from the copy, is valid."))
        if hana.written_drivers().get("tastiera") != "it" and hana.login_moving_keys(password):
            lines.append(f"{self.sym.badge('warn')} " + L(
                "Nella schermata di accesso macOS usa la tastiera americana: alcuni segni di questa password stanno su altri tasti.",
                "At the login window macOS uses the American keyboard: some signs of this password may be on other keys."))
        return lines

    def _login_later(self) -> list[str]:
        """Prima della scrittura: la password si sceglie installando."""
        user = hana.copy_login()[0]
        return ["", L(f"Per entrare in macOS 27: utente [b]{escape(user)}[/b]; la password la scegli installando.",
                      f"To log in to macOS 27: user [b]{escape(user)}[/b]; you choose the password when installing.")
                ] if user else []

    # -- driver grafici Intel --------------------------------------------------------------------
    def _no_intel(self) -> bool:
        """PC senza grafica Intel: dal caricatore servono solo la rete e l'audio (hana.plan_without_intel)."""
        return bool((self._plan or {}).get("without_intel"))

    def _driver_choices(self) -> dict[str, tuple]:
        """Le scelte dei driver per questo computer: id -> (rete, Metal, audio, portatile) per hana.start_intel. Nessuna
        se qui i driver non si possono mettere (memoria riservata, 'clash')."""
        plan = self._plan or {}
        if not plan or plan.get("clash") or plan.get("needs_mb"):
            return {}
        net, audio = plan.get("network") or "0", plan.get("audio", "")
        if self._no_intel():
            both = audio and (plan.get("network_id") or plan.get("wifi"))
            return {"tutto": (net, False, audio, None), **({"rete": (net, False, "", None)} if both else {})}
        # «solo»: senza rete, audio e driver da portatile, per tornare indietro se uno non va sul PC vero
        return {**({"metal": (net, True, audio, None)} if plan.get("metal", "no") != "no" else {}),
                "schermo": (net, False, audio, None),
                **({"solo": ("0", False, "", "0")} if net != "0" or audio or plan.get("laptop") else {})}

    def _main_room(self) -> str:
        """Perché non c'è posto per tutti i driver (senza contare Metal); '' se c'è."""
        return self._room.get("tutto" if self._no_intel() else "schermo", "")

    def _no_room(self) -> str:
        """Perché nessuna scelta dei driver si può preparare qui; '' se almeno una si può."""
        return self._main_room() if self._room and all(self._room.values()) else ""

    def _intel_button(self, btn: "_Btn") -> None:
        if self._no_intel():
            btn.label = L("Rete e audio", "Network and sound")
            btn.hidden = bool((self._plan or {}).get("clash") and not self._intel_on)   # niente da scegliere
        elif self._plan or self._intel_on:
            btn.label, btn.hidden = L("Driver Intel", "Intel drivers"), False

    def _intel_lines(self, st: dict) -> list[str]:
        """Lo stato dei driver Intel; niente se il computer non ha una grafica Intel conosciuta."""
        s, plan, on = self.sym, self._plan or {}, self._intel_on
        lines = []
        prog = st.get("progress") or {}
        if hana.loader_for_other_pc(plan, on):
            return ["", f"{s.badge('warn')} " + self._other_pc_text()]
        if self._no_intel():
            return ["", *self._network_sound_lines(st)]
        if st.get("phase") == "intel" and prog.get("failed") == "intel-driver":
            lines.append(f"{s.badge('block')} " + L(
                "[b]I driver Intel non sono stati aggiunti:[/b] il caricatore è quello di prima. Controlla Internet e "
                "riprova.",
                "[b]The Intel drivers were not added:[/b] the loader is the previous one. Check the Internet and try "
                "again."))
        if st.get("phase") == "intel" and prog.get("failed") == "metal-pezzi":
            lines.append(f"{s.badge('warn')} " + L(
                "[b]Metal non è pronto:[/b] i driver dello schermo ci sono, l'accelerazione grafica no. Controlla Internet e "
                "riprova da «Driver Intel».",
                "[b]Metal is not ready:[/b] the display drivers are there, graphics acceleration is not. Check the Internet "
                "and try again from \"Intel drivers\"."))
        if st.get("phase") == "scrivi" and prog.get("failed") == "usb-wifi":
            lines.append(f"{s.badge('block')} " + L(
                "[b]Il Wi-Fi non è stato aggiunto al disco, che non è completo.[/b] Installa di nuovo; se succede ancora, "
                "scegli «Nessuna: installa senza Wi-Fi».",
                "[b]The Wi-Fi was not added to the disk, which is not complete.[/b] Install again; if it happens again, "
                "choose \"None: install without Wi-Fi\"."))
        if st.get("phase") == "scrivi" and prog.get("failed") == "usb-metal":
            lines.append(f"{s.badge('block')} " + L(
                "[b]Metal non è stato aggiunto al disco, che non va usato così.[/b] Installa di nuovo; se succede ancora, "
                "rifai i driver senza Metal da «Driver Intel» e poi installa.",
                "[b]Metal was not added to the disk, which must not be used as it is.[/b] Install again; if it happens "
                "again, redo the drivers without Metal from \"Intel drivers\" and then install."))
        if prog.get("failed") == "intel-opengl" and on:
            lines.append(f"{s.badge('warn')} " + L(
                "[b]L'OpenGL accelerato non è stato preparato:[/b] i driver Intel nel caricatore ci sono lo stesso. "
                "Puoi riprovare da «Driver Intel».",
                "[b]Accelerated OpenGL was not prepared:[/b] the Intel drivers are in the loader all the same. You can "
                "try again from \"Intel drivers\"."))
        if prog.get("failed") == "usb-opengl" and st.get("phase") == "scrivi":
            lines.append(f"{s.badge('warn')} " + L(
                "[b]L'OpenGL accelerato non è stato copiato sul disco:[/b] macOS 27 parte lo stesso, senza. Puoi "
                "reinstallare per riprovare.",
                "[b]Accelerated OpenGL was not copied to the disk:[/b] macOS 27 starts all the same, without it. You "
                "can install again to retry."))
        if on and plan.get("needs_mb"):
            lines.append(f"{s.badge('warn')} " + escape(hana.intel_memory_text(plan)))
        elif on:
            net_on, audio_on = on.get("rete", "0") not in ("", "0"), bool(on.get("audio"))
            gl_on = on.get("opengl") == "1"
            extra_it = ["i driver grafici Intel"] + [t for t, yes in (("Metal", on.get("metal") == "1"),
                                         ("l'OpenGL accelerato (sperimentale)", gl_on),
                                         ("la rete Ethernet", net_on and on.get("rete") != "wifi"),
                                         ("il Wi-Fi Intel con gli adattatori Ethernet USB", on.get("rete") == "wifi"),
                                         ("il Wi-Fi Intel con il driver di Anathema", on.get("rete") == "anawifi"),
                                         ("i driver da portatile", on.get("portatile") == "1"), ("l'audio", audio_on)) if yes]
            extra_en = ["The Intel graphics drivers"] + [t for t, yes in (("Metal", on.get("metal") == "1"),
                                         ("accelerated OpenGL (experimental)", gl_on),
                                         ("Ethernet networking", net_on and on.get("rete") != "wifi"),
                                         ("Intel Wi-Fi with USB Ethernet adapters", on.get("rete") == "wifi"),
                                         ("Intel Wi-Fi with Anathema's driver", on.get("rete") == "anawifi"),
                                         ("the laptop drivers", on.get("portatile") == "1"), ("sound", audio_on)) if yes]
            lines.append(f"{s.badge('ok')} " + L(
                "[b]Sono pronti " + " e ".join(", ".join(extra_it).rsplit(", ", 1)) + ".[/b] Valgono "
                "per i dischi installati da ora in poi.",
                "[b]" + " and ".join(", ".join(extra_en).rsplit(", ", 1)) + " are ready.[/b] They "
                "apply to disks installed from now on."))
        elif plan.get("needs_mb"):
            name = escape(plan["name"])
            lines.append(f"{s.badge('warn')} [b]Intel {name}:[/b] " + escape(hana.intel_memory_text(plan)))
        elif plan and self._no_room():
            lines.append(f"{s.badge('warn')} [b]Intel {escape(plan['name'])}:[/b] " + escape(self._no_room()))
        elif plan:
            name = escape(plan["name"])
            lines.append(f"{s.badge('info')} " + L(
                f"[b]Grafica Intel {name}:[/b] prima di installare puoi aggiungere i suoi driver con «Driver Intel» "
                "(sperimentale, facoltativo).",
                f"[b]Intel {name} graphics:[/b] before installing you can add its drivers with \"Intel drivers\" "
                "(experimental, optional).") + (L(" Sono già sulla chiavetta.", " They are already on the stick.")
                                                if self._intel_ready else ""))
        return ["", *lines] if lines else []

    def _other_pc_text(self) -> str:
        button = L("Rete e audio", "Network and sound") if self._no_intel() else L("Driver Intel", "Intel drivers")
        return L("[b]Il caricatore è preparato per un altro computer[/b] (l'ultimo su cui hai usato questa chiavetta): qui lo "
                 f"schermo potrebbe restare nero. Prima di installare rifai la scelta da «{button}».",
                 "[b]The loader is prepared for another computer[/b] (the last one this stick was used on): here the screen "
                 f"may stay black. Before installing choose again from \"{button}\".")

    def _kit_lines(self) -> list[str]:
        """I caricatori pronti della chiavetta sono di una versione di prima: perché adesso si scarica."""
        if self._intel_ready or not hana.kit_outdated():
            return []
        no_room = self._no_room()
        return [L("I caricatori già sulla chiavetta sono di una versione precedente e non si usano più (i driver sono stati "
                  "corretti): " + ("bisogna rifare la chiavetta completa." if no_room else
                                   "conviene rifare la chiavetta completa, oppure si scaricano da Apple."),
                  "The loaders already on the stick are from an earlier version and are no longer used (the drivers were "
                  "fixed): " + ("the complete stick must be made again." if no_room else
                                "it is best to make the complete stick again, or they are downloaded from Apple."))]

    def _network_sound_lines(self, st: dict) -> list[str]:
        """Senza grafica Intel: niente driver grafici né Metal, solo la rete e l'audio."""
        s, plan, on = self.sym, self._plan or {}, self._intel_on
        if plan.get("clash"):
            return [f"{s.badge('warn')} " + L("[b]Scrivania senza accelerazione.[/b] ",
                                              "[b]Desktop without acceleration.[/b] ") + escape(hana.clash_text(plan))]
        lines = []
        if st.get("phase") == "intel" and (st.get("progress") or {}).get("failed") == "intel-driver":
            lines.append(f"{s.badge('block')} " + L(
                "[b]La rete e l'audio non sono stati aggiunti:[/b] il caricatore è quello di prima. Riprova.",
                "[b]Networking and sound were not added:[/b] the loader is the previous one. Try again."))
        net, sound = on.get("rete", "0") not in ("", "0"), bool(on.get("audio"))
        if on:
            it = " e ".join(t for t, yes in (("la rete", net), ("l'audio", sound)) if yes)
            en = " and ".join(t for t, yes in (("networking", net), ("sound", sound)) if yes)
            lines.append(f"{s.badge('ok')} " + L(
                f"[b]Nel caricatore ci sono {it}.[/b] Valgono per i dischi installati da ora in poi.",
                f"[b]The loader has {en}.[/b] They apply to disks installed from now on."))
        elif self._no_room():
            lines.append(f"{s.badge('warn')} " + L("[b]Il caricatore non ha la rete e l'audio di questo computer.[/b] ",
                                                   "[b]The loader does not have this computer's networking and sound.[/b] ")
                         + escape(self._no_room()))
        else:
            lines.append(f"{s.badge('warn')} " + L(
                "[b]Il caricatore non ha ancora la rete e l'audio di questo computer.[/b] Aggiungili da «Rete e audio» prima "
                "di installare.",
                "[b]The loader does not have this computer's networking and sound yet.[/b] Add them from \"Network and "
                "sound\" before installing."))
        if plan.get("intel_gpu"):
            gpu = escape(plan["intel_gpu"])
            lines.append(f"{s.badge('info')} " + L(
                f"[b]Scrivania senza accelerazione:[/b] per la grafica Intel di questo computer (8086:{gpu}) non ci sono "
                "driver. macOS 27 disegna con il processore (niente Metal): la scrivania funziona, ma animazioni e video sono "
                "lenti.",
                f"[b]Desktop without acceleration:[/b] there are no drivers for this computer's Intel graphics (8086:{gpu}). "
                "macOS 27 draws with the processor (no Metal): the desktop works, but animations and videos are slow."))
            return lines
        lines.append(f"{s.badge('info')} " + L(
            "Questo computer non ha una grafica Intel accesa: macOS 27 disegna con il processore, senza accelerazione "
            "grafica (niente Metal). La scrivania funziona, ma animazioni e video sono lenti.",
            "This computer has no active Intel graphics: macOS 27 draws with the processor, without graphics acceleration "
            "(no Metal). The desktop works, but animations and videos are slow."))
        return lines

    def _ask_network_sound(self) -> None:
        plan, on = self._plan or {}, self._intel_on
        if plan.get("clash"):
            if on:
                self.app.push_screen(ChoiceModal(
                    L("Rete e audio per macOS 27", "Networking and sound for macOS 27"),
                    [("via", L("Rimetti il caricatore di base (consigliato)", "Restore the basic loader (recommended)"))],
                    self._other_pc_text() + "\n" + escape(hana.clash_text(plan))),
                    lambda key: self._intel_remove() if key == "via" else None)
            return
        other = hana.loader_for_other_pc(plan, on)
        found = []
        if plan.get("wifi"):
            found.append(L(f"Rete: Wi-Fi Intel ({plan['wifi']}) con il driver di Anathema.",
                           f"Network: Intel Wi-Fi ({plan['wifi']}) with Anathema's driver."))
        if plan.get("network_id"):
            card = {"re": "Realtek", "alc": "Killer/Atheros"}.get(plan["network"], "Intel")
            found.append(L(f"Rete: scheda Ethernet {card} ({plan['network_id']}). Collega il cavo di rete.",
                           f"Network: {card} Ethernet card ({plan['network_id']}). Plug in the network cable."))
        if not found:
            found.append(L("Rete: non ho trovato una scheda che macOS 27 sappia guidare.",
                           "Network: I found no card that macOS 27 can drive."))
        if plan.get("audio"):
            codec = escape(plan.get("audio_codec") or L("audio", "audio"))
            found.append(L(f"Audio: {codec}, per le prese della scheda madre. L'audio nel monitor (HDMI) di norma non va.",
                           f"Sound: {codec}, for the motherboard's jacks. Sound in the monitor (HDMI) normally does not "
                           "work."))
        net_only = bool(plan.get("audio") and (plan.get("network_id") or plan.get("wifi")))
        choices = [("tutto", L("Aggiungi la rete e l'audio", "Add networking and sound") if net_only else
                    L("Aggiungi l'audio", "Add sound") if plan.get("audio") else L("Aggiungi la rete", "Add networking"))]
        if net_only:
            choices.append(("rete", L("Solo la rete (se con l'audio qualcosa non va)",
                                      "Only networking (if something goes wrong with sound)")))
        choices = [c for c in choices if not self._room.get(c[0])]
        if not choices and not on:
            self._say("warn", self._no_room())
            return
        if on:
            choices.append(("via", L("Togli tutto: il caricatore di base, senza rete né audio",
                                     "Remove everything: the basic loader, without networking or sound")))
        else:
            choices.append(("nessuno", L("Niente: installa macOS 27 senza rete né audio",
                                         "Nothing: install macOS 27 without networking or sound")))
        note = "\n".join(([self._other_pc_text()] if other else []) + found + [
            L("Scrivania senza accelerazione: per la grafica di questo computer Metal e OpenGL accelerato non ci sono.",
              "Desktop without acceleration: there is no Metal or accelerated OpenGL for this computer's graphics.")]
            + ([escape(self._main_room())] if self._main_room() else []) + self._kit_lines() + ([L("È già tutto sulla chiavetta: non serve Internet.",
                  "Everything is already on the stick: no Internet needed.")] if self._intel_ready else []))

        def chosen(key: str) -> None:
            if key == "via":
                self._intel_remove()
            if key not in ("tutto", "rete"):
                return
            net, audio = plan["network"], plan.get("audio", "") if key == "tutto" else ""
            add = functools.partial(self._intel_add, net, False, audio=audio)
            # senza posto start_intel rifiuta e lo scrive nei registri: prima di far accettare le licenze
            if hana.intel_ready(plan, net, False, audio) or hana.drivers_space(plan, net, False, audio):
                add(licenses=False)
                return
            self.app.push_screen(TypeModal(
                L("Licenze Apple", "Apple's licenses"),
                L("Questo caricatore non è sulla chiavetta: per farlo scarico da Apple i kit di sviluppo del kernel di macOS "
                  "26 e 27 e le intestazioni dell'SDK, che di norma si può usare solo su computer Apple. Se hai letto le "
                  "licenze e le accetti, scrivi AGREE.",
                  "This loader is not on the stick: to make it I download from Apple the macOS 26 and 27 Kernel Debug Kits "
                  "and the SDK headers, which may normally be used on Apple computers only. If you have read the licenses "
                  "and accept them, type AGREE."),
                "AGREE", L("Aggiungi", "Add")),
                lambda ok: add() if ok else self._say("warn", L(
                    "Rete e audio non aggiunti: serve AGREE.", "Networking and sound not added: AGREE is needed.")))
        self.app.push_screen(ChoiceModal(L("Rete e audio per macOS 27", "Networking and sound for macOS 27"),
                                         choices, note), chosen)

    def _ask_intel(self) -> None:
        if self._no_intel():
            self._ask_network_sound()
            return
        plan, on = self._plan or {}, self._intel_on
        choices, note = [], ""
        if plan.get("needs_mb"):
            note = hana.intel_memory_text(plan)
            if not on:
                self._say("warn", note)
                return
        elif plan:
            metal = plan.get("metal", "no")
            # rete e audio: li ha trovati la live (intel_plan) e vanno da soli con i driver, senza domande in più
            with_it = " e ".join(t for t, yes in (("la rete", plan.get("network")), ("l'audio", plan.get("audio"))) if yes)
            with_en = " and ".join(t for t, yes in (("networking", plan.get("network")), ("sound", plan.get("audio")))
                                   if yes)
            if metal != "no":
                choices.append(("metal", L(f"Aggiungi i driver grafici Intel con Metal{', ' + with_it if with_it else ''} "
                                           "(prova)",
                                           f"Add the Intel graphics drivers with Metal{', ' + with_en if with_en else ''} "
                                           "(trial)")))
            choices.append(("schermo", L(f"Aggiungi i driver grafici Intel{', ' + with_it if with_it else ''}, senza Metal",
                                         f"Add the Intel graphics drivers{', ' + with_en if with_en else ''}, "
                                         "without Metal")))
            if with_it or plan.get("laptop"):
                choices.append(("solo", L("Solo i driver grafici Intel, senza altro (se qualcosa non va)",
                                          "Only the Intel graphics drivers, nothing else (if something goes wrong)")))
            choices = [c for c in choices if not self._room.get(c[0])]      # solo quelle che si possono preparare qui
            if not choices and not on:
                self._say("warn", self._no_room())
                return
            left_out = self._main_room() or self._room.get("metal", "")
            tested = L("Su questo modello sono stati provati solo in un simulatore, mai su un computer vero.",
                       "On this model they were tested only in a simulator, never on a real computer.") \
                if plan["simulated"] else \
                L("ATTENZIONE: su questo modello non sono mai stati provati, nemmeno nel simulatore. Lo schermo potrebbe "
                  "restare nero.",
                  "WARNING: on this model they were never tested, not even in the simulator. The screen may stay black.")
            where = L("Vale lo schermo del portatile; le uscite esterne HDMI potrebbero non funzionare.",
                      "This is for the laptop's own screen; external HDMI outputs may not work.") if plan["laptop"] else \
                L("Il monitor va collegato all'uscita video della scheda madre.",
                  "The monitor must be connected to the motherboard's video output.")
            memory = [L(f"Il BIOS riserva alla grafica solo {plan['stolen_mb']} MB: il driver viene adattato perché gli "
                        "bastino. Un monitor esterno arriva al massimo a 2560x1440 o 2560x1600 (anche 3440x1440): macOS "
                        "scarta da solo i modi più grandi. Il 4K si ha solo con 64 MB riservati, se il BIOS lo permette.",
                        f"The BIOS reserves only {plan['stolen_mb']} MB for the graphics: the driver is adapted to fit. "
                        "An external monitor goes up to 2560x1440 or 2560x1600 at most (3440x1440 too): macOS drops "
                        "the bigger modes by itself. 4K only comes with 64 MB reserved, if the BIOS allows it.")] \
                if plan.get("memory") else []
            accel = {
                "desktop": L("Metal (accelerazione grafica): su questo modello macOS lo usa per la scrivania nel simulatore, "
                             "che però non mostra l'immagine. Su un computer vero, finora, solo su un PC fisso con HD 530: "
                             "lo schermo potrebbe restare nero o sbagliato.",
                             "Metal (graphics acceleration): on this model macOS uses it for the desktop in the simulator, "
                             "which does not show the picture. On real computers, so far, only on a desktop PC with an HD "
                             "530: the screen may stay black or look wrong."),
                "shaders": L("Metal (accelerazione grafica): su questo modello il driver parte nel simulatore, ma la scrivania "
                             "non è ancora stata provata. Lo schermo potrebbe restare nero.",
                             "Metal (graphics acceleration): on this model the driver starts in the simulator, but the desktop "
                             "has not been tested yet. The screen may stay black."),
                "never": L("Metal (accelerazione grafica): su questo modello non è mai stato provato. Lo schermo potrebbe "
                           "restare nero.",
                           "Metal (graphics acceleration): on this model it was never tested. The screen may stay black."),
            }.get(metal, L("Metal (accelerazione grafica) non c'è: vuole un processore con AVX2.",
                           "Metal (graphics acceleration) is not available: it needs a processor with AVX2."))
            found = []
            if plan.get("hdmi_native"):
                # F30: il driver dello schermo CFL di Tahoe non accende le prese HDMI native (UHD 630 dei PC fissi)
                ports = plan["hdmi_native"]
                which_it = ("le prese HDMI, se ci sono, probabilmente restano spente" if ports == "BCD" else
                            f"la presa HDMI (uscita {', '.join(ports)}) probabilmente resta spenta")
                which_en = ("the HDMI sockets, if any, will probably stay dark" if ports == "BCD" else
                            f"the HDMI socket (output {', '.join(ports)}) will probably stay dark")
                found.append(L(f"Schermo: con questi driver macOS usa solo le uscite DisplayPort, {which_it}. Collega il "
                               "monitor a una presa DisplayPort: un monitor HDMI con un adattatore da DisplayPort "
                               "a HDMI è a rischio.",
                               f"Display: with these drivers macOS uses only the DisplayPort outputs, {which_en}. Connect "
                               "the monitor to a DisplayPort socket: an HDMI monitor through a DisplayPort to HDMI "
                               "adapter is at risk."))
            if plan.get("network") == "wifi" and not plan.get("wifi"):
                found.append(L("Rete: non ho trovato una scheda Ethernet che macOS 27 sappia guidare. Aggiungo da solo gli "
                               "adattatori da USB a Ethernet con chip Realtek (RTL8153, RTL8156) o ASIX (AX88179): "
                               "collegane uno prima di accendere. Alla domanda sul Wi-Fi scegli «Nessuna».",
                               "Network: I found no Ethernet card that macOS 27 can drive. I add by myself USB to Ethernet "
                               "adapters with Realtek (RTL8153, RTL8156) or ASIX (AX88179) chips: plug one in before "
                               "power-on. When asked about Wi-Fi, choose \"None\"."))
            elif plan.get("network") == "wifi":
                ids = f" ({plan['wifi']})" if plan.get("wifi") else ""
                found.append(L(f"Rete: ho trovato il Wi-Fi Intel{ids} e lo aggiungo da solo con itlwm, mai provato su macOS 27 "
                               "con una scheda vera; la rete Wi-Fi si sceglie quando installi. Vanno anche gli adattatori da "
                               "USB a Ethernet con chip Realtek (RTL8153, RTL8156) o ASIX (AX88179), collegati prima di "
                               "accendere.",
                               f"Network: I found the Intel Wi-Fi{ids} and add it by myself with itlwm, never tested on "
                               "macOS 27 with a real card; the Wi-Fi network is chosen when you install. USB to Ethernet "
                               "adapters with Realtek (RTL8153, RTL8156) or ASIX (AX88179) chips work too, plugged in before "
                               "power-on."))
            elif plan.get("network") == "anawifi":
                ids = f" ({plan['wifi']})" if plan.get("wifi") else ""
                cable = L(" e la scheda Ethernet Intel", " and the Intel Ethernet card") if plan.get("network_id") else ""
                found.append(L(f"Rete: ho trovato il Wi-Fi Intel{ids}{cable} e li aggiungo da solo; il Wi-Fi con il driver "
                               "di Anathema, mai provato su macOS 27 con una scheda vera (solo schede finte in un "
                               "simulatore). La rete Wi-Fi si sceglie quando installi.",
                               f"Network: I found the Intel Wi-Fi{ids}{cable} and add them by myself; the Wi-Fi with "
                               "Anathema's driver, never tested on macOS 27 with a real card (only emulated cards in a "
                               "simulator). The Wi-Fi network is chosen when you install."))
            elif plan.get("network"):
                card = {"re": "Realtek", "alc": "Killer/Atheros"}.get(plan["network"], "Intel")
                ids = f" ({plan['network_id']})" if plan.get("network_id") else ""
                found.append(L(f"Rete: ho trovato la scheda Ethernet {card}{ids} e la aggiungo da sola. Collega il cavo "
                               "di rete.",
                               f"Network: I found the {card} Ethernet card{ids} and add it by myself. Plug in the "
                               "network cable."))
            if plan.get("audio"):
                codec = escape(plan.get("audio_codec") or L("audio", "audio"))
                found.append(L(f"Audio: ho trovato {codec} e lo aggiungo da solo, per altoparlanti, cuffie e l'uscita "
                               "video esterna.",
                               f"Sound: I found {codec} and add it by myself, for speakers, headphones and the external "
                               "video output.") if plan.get("laptop") else
                             L(f"Audio: ho trovato {codec} e lo aggiungo da solo, per le prese della scheda madre e "
                               "l'HDMI del monitor.",
                               f"Sound: I found {codec} and add it by myself, for the motherboard's jacks and the "
                               "monitor's HDMI."))
            if plan.get("laptop"):
                found.append(L("Portatile: aggiungo da solo i driver di Anathema per batteria, alimentatore, coperchio, "
                               "tastiera e touchpad (anche quelli I2C); provati solo in un simulatore.",
                               "Laptop: I add by myself Anathema's drivers for battery, charger, lid, keyboard and "
                               "touchpad (I2C ones too); tested only in a simulator."))
            if plan.get("network") and plan.get("audio"):
                found.append(L("Anche rete e audio sono stati provati solo in un simulatore.",
                               "Networking and sound too were tested only in a simulator."))
            elif plan.get("network") or plan.get("audio"):
                found.append(L("Anche la rete è stata provata solo in un simulatore.",
                               "Networking too was tested only in a simulator.") if plan.get("network") else
                             L("Anche l'audio è stato provato solo in un simulatore.",
                               "Sound too was tested only in a simulator."))
            again = L("Se qualcosa non va, da qui si rifanno i driver senza Metal, o solo quelli grafici, o si tolgono, e "
                      "si reinstalla.",
                      "If something goes wrong, redo the drivers here without Metal, or only the graphics ones, or remove "
                      "them, and install again.") if found else \
                L("Se qualcosa non va, da qui si rifanno i driver senza Metal, o si tolgono, e si reinstalla.",
                  "If something goes wrong, redo the drivers without Metal here, or remove them, and install again.")
            no_gl = hana.opengl_space(plan, plan.get("network") or "0", metal != "no", plan.get("audio", "")) \
                if plan.get("opengl") else ""
            note = "\n".join([f"Intel {plan['name']}", *self._kit_lines(), tested, accel, *([left_out] if left_out else []),
                              *([no_gl] if no_gl else []), *memory, where, *found, again])
        if self._intel_ready:
            note += "\n" + L("I driver sono già sulla chiavetta: non serve Internet.",
                             "The drivers are already on the stick: no Internet needed.")
            if not on:
                choices.append(("nessuno", L("Nessun driver: installa macOS 27 senza", "No drivers: install macOS 27 without")))
        if on:
            choices.append(("via", L("Togli i driver Intel dal caricatore", "Remove the Intel drivers from the loader")))
        if not choices:
            return

        def chosen(key: str) -> None:
            if key in ("metal", "schermo", "solo"):
                net, _metal, audio, laptop = self._driver_choices()[key]
                add = functools.partial(self._intel_add, net, key == "metal", audio=audio, laptop=laptop)
            if key == "via":
                self._intel_remove()
            elif key == "nessuno":
                return
            elif key and plan.get("opengl") and not hana.opengl_space(plan, net, key == "metal", audio, laptop):
                self._ask_opengl(lambda gl: go(add, net, key == "metal", audio, gl, laptop))
            elif key:
                go(add, net, key == "metal", audio, False, laptop)

        def go(add, net: str, metal: bool, audio: str, opengl: bool, laptop: str | None = None) -> None:
            if not opengl and hana.intel_ready(plan, net, metal, audio, laptop):
                add(licenses=False)
                return
            if hana.drivers_space(plan, net, metal, audio, laptop, opengl):
                add(licenses=False, opengl=opengl)      # start_intel rifiuta e lo scrive: prima di far accettare le licenze
                return
            tahoe = L(" Per l'OpenGL accelerato scarico in più, a pezzi, il programma di installazione di macOS 26 "
                      "(Tahoe 26.7.3), con la sua licenza, e ne uso il driver OpenGL Intel.",
                      " For accelerated OpenGL I also download, in pieces, the macOS 26 installer (Tahoe 26.7.3), "
                      "under its license, and use its Intel OpenGL driver.") if opengl else ""
            self.app.push_screen(TypeModal(
                L("Licenze Apple", "Apple's licenses"),
                L("I driver arrivano dai kit di sviluppo del kernel di macOS 26 e 27, dalle intestazioni dell'SDK e, per "
                  "Metal, da macOS 26: li scarico da Apple." + tahoe + " L'SDK di norma si può usare solo su computer "
                  "Apple. Se hai letto le licenze e le accetti, scrivi AGREE.",
                  "The drivers come from the macOS 26 and 27 Kernel Debug Kits, from the SDK headers and, for Metal, "
                  "from macOS 26: I download them from Apple." + tahoe + " The SDK may normally be used on Apple "
                  "computers only. If you have read the licenses and accept them, type AGREE."),
                "AGREE", L("Aggiungi", "Add")),
                lambda ok: add(opengl=opengl) if ok else self._say("warn", L(
                    "Driver Intel non aggiunti: serve AGREE.", "Intel drivers not added: AGREE is needed.")))
        self.app.push_screen(ChoiceModal(L("Driver grafici Intel (sperimentali)", "Intel graphics drivers (experimental)"),
                                         choices, note), chosen)

    def _ask_opengl(self, then) -> None:
        """La parte facoltativa dei driver Intel: il driver OpenGL accelerato di Tahoe nel sistema di macOS 27."""
        note = "\n".join([
            f"[{C_WARN}]" + L("SPERIMENTALE: provato solo in un simulatore, mai su un computer vero.",
                              "EXPERIMENTAL: tested only in a simulator, never on a real computer.") + "[/]",
            L("I programmi che usano OpenGL possono disegnare con la grafica Intel invece che con il processore. Il "
              "driver è quello di macOS 26 (Tahoe), adattato: va nel sistema di macOS 27 quando lo installi su un "
              "disco. Insieme a Metal non è ancora stato provato.",
              "Programs that use OpenGL can draw with the Intel graphics instead of the processor. The driver is the "
              "macOS 26 (Tahoe) one, adapted: it goes into the macOS 27 system when you install it on a disk. It has "
              "not been tested together with Metal yet."),
            L("Serve Internet, anche con la chiavetta completa: circa 1,7 GB da Apple e "
              f"{hs.human_size(hana.GL_FREE)} in più liberi nell'area di lavoro. Se qualcosa va storto, togli i driver "
              "Intel e reinstalla.",
              "It needs the Internet, even with the complete stick: about 1.7 GB from Apple and "
              f"{hs.human_size(hana.GL_FREE)} more free in the work area. If something goes wrong, remove the Intel "
              "drivers and install again.")])
        choices = [("no", L("No, solo i driver", "No, only the drivers")),
                   ("gl", L("Sì, anche l'OpenGL accelerato (sperimentale)",
                            "Yes, accelerated OpenGL too (experimental)"))]
        self.app.push_screen(ChoiceModal(L("OpenGL accelerato Intel?", "Accelerated Intel OpenGL?"), choices, note),
                             lambda key: then(key == "gl") if key else None)

    def _intel_add(self, network: str, metal: bool = False, licenses: bool = True, audio: str = "",
                   opengl: bool = False, laptop: str | None = None) -> None:
        ok, why = hana.start_intel(self._plan or {}, network, licenses=licenses, metal=metal, audio=audio,
                                   opengl=opengl, laptop=laptop)
        self._say("ok" if ok else "warn", "" if ok else why)
        self.refresh_state(light=True)

    def _intel_remove(self) -> None:
        ok, msg = hana.remove_intel()
        self._say("ok" if ok else "warn", msg)
        self.refresh_state(light=True)

    # -- processori di macOS 27 (sperimentale) ----------------------------------------------------
    @staticmethod
    def _cpu_now(d: dict) -> str:
        value = d.get("cpus")
        if value == "1":
            return L("parte con un solo processore", "starts with one processor")
        if value == "tutti":
            return L("parte con tutti i processori", "starts with all the processors")
        return L(f"parte con {value} processori", f"starts with {value} processors")

    def _cpu_lines(self) -> str:
        """Una riga per disco quando c'è qualcosa da dire: tutti i processori, una prova pronta o appena fatta."""
        s, lines = self.sym, []
        for d in self._cpu_disks:
            where = escape(d["dev"])
            if d.get("try"):
                lines.append(f"{s.badge('info')} " + L(
                    f"[b]Processori ({where}):[/b] alla prossima accensione macOS 27 parte una volta con tutti.",
                    f"[b]Processors ({where}):[/b] at the next start macOS 27 boots once with all of them."))
            elif d.get("tried") and d.get("tried") != d.get("cpus"):
                lines.append(f"{s.badge('info')} " + L(
                    f"[b]Processori ({where}):[/b] la prova è stata fatta. Se macOS 27 è arrivato alla scrivania e "
                    "andava bene, rendila fissa da «Processori».",
                    f"[b]Processors ({where}):[/b] the test was done. If macOS 27 reached the desktop and worked "
                    "well, make it permanent from \"Processors\"."))
            elif d.get("cpus") != "1" and self._mode != "written":       # dopo l'installazione lo dice già il riassunto
                lines.append(f"{s.badge('info')} " + L(
                    f"[b]Processori ({where}):[/b] macOS 27 {self._cpu_now(d)}. Se non parte o si blocca: F9 → "
                    f"«{cpu_rescue_name()}».",
                    f"[b]Processors ({where}):[/b] macOS 27 {self._cpu_now(d)}. If it does not start or hangs: F9 → "
                    f"\"{cpu_rescue_name()}\"."))
        return "\n".join(lines)

    def _ask_cpu(self) -> None:
        disks = self._cpu_disks
        if len(disks) == 1:
            self._cpu_menu(disks[0])
            return
        if not disks:
            return
        choices = [(str(i), f"{d['dev']}  {d.get('model') or ''}  {hs.human_size(int(d.get('size') or 0))}: "
                            f"{self._cpu_now(d)}") for i, d in enumerate(disks)]
        self.app.push_screen(ChoiceModal(L("Processori: quale disco?", "Processors: which disk?"), choices,
                                         L("Su questi dischi c'è macOS 27 con il caricatore di Anathema.",
                                           "These disks have macOS 27 with Anathema's loader.")),
                             lambda key: self._cpu_menu(disks[int(key)]) if key else None)

    def _cpu_menu(self, d: dict) -> None:
        adv = self._cpu_advice or {}
        choices = []
        if d.get("try"):
            choices.append(("annulla", L("Togli la prova non ancora fatta", "Remove the test not yet done")))
        elif d.get("cpus") != "tutti":
            choices.append(("prova", L("Prova con tutti i processori (una sola partenza)",
                                       "Try with all the processors (one start only)")))
        if d.get("cpus") != "tutti" and d.get("tried") == "tutti":
            choices.append(("fisso", L("Usa sempre tutti i processori", "Always use all the processors")))
        if d.get("cpus") != "1":
            choices.append(("uno", L("Torna a un solo processore", "Go back to one processor")))
        name = " ".join(x for x in (d["dev"], d.get("model") or "") if x)
        note = [L(f"{name}: oggi macOS 27 {self._cpu_now(d)}.", f"{name}: today macOS 27 {self._cpu_now(d)}.")]
        if d.get("tried") and not d.get("try"):
            note.append(L("La prova è stata fatta. Se macOS è arrivato alla scrivania e andava bene, puoi renderla fissa.",
                          "The test was done. If macOS reached the desktop and worked well, you can make it permanent."))
        if adv.get("threads"):
            note.append(L(f"Questo computer ha {adv.get('cores') or '?'} core e {adv['threads']} thread.",
                          f"This computer has {adv.get('cores') or '?'} cores and {adv['threads']} threads.")
                        + " " + (L("La prova è consigliata.", "The test is advised.") if adv.get("tried") else
                                 L("Su questo modello nessuno l'ha ancora provato: la prova si può fare.",
                                   "Nobody has tried it on this model yet: the test can be done.") if adv.get("try") else
                                 L("La prova non è consigliata qui, ma si può fare.",
                                   "The test is not advised here, but it can be done.")))
        note.append(L("Come funziona: il caricatore usa la prova una volta sola, poi torna da solo a come prima. Se macOS "
                      "si blocca, spegni e riaccendi. È sperimentale.",
                      "How it works: the loader uses the test once only, then goes back by itself to how it was. If "
                      "macOS hangs, power off and on again. It is experimental."))
        note.append(hana.repair_note())
        actions = {"prova": hana.cpu_try, "annulla": hana.cpu_cancel, "fisso": hana.cpu_keep, "uno": hana.cpu_back}
        self.app.push_screen(ChoiceModal(L("Processori di macOS 27 (sperimentale)", "macOS 27 processors (experimental)"),
                                         choices, "\n".join(note)),
                             lambda key: self._cpu_do(actions[key], d["dev"]) if key in actions else None)

    @work(thread=True, exclusive=True, group="hana-do")
    def _cpu_do(self, fn, dev: str) -> None:
        ok, msg = fn(dev)
        self.app.call_from_thread(self._say, "ok" if ok else "warn", msg)
        self.refresh_state()

    def _ask_copy_source(self) -> None:
        choices = [("internet", L("Da Internet: il tuo spazio personale (indirizzo https://...)",
                                  "From the Internet: your personal space (https://... address)")),
                   ("disco", L("Da un disco USB o dalla partizione dell'area di lavoro",
                               "From a USB disk or the work area's partition"))]

        def chosen(key: str) -> None:
            if key == "internet":
                self.app.push_screen(PasswordModal(
                    L("Indirizzo della copia", "Address of the copy"),
                    L("L'indirizzo che scarica direttamente il file (.zip o .aes) dal tuo spazio personale, "
                      "oppure il link di condivisione di Google Drive (condiviso con «Chiunque abbia il link»). Va bene "
                      "anche un link accorciato (tinyurl.com, is.gd...).",
                      "The address that downloads the file (.zip or .aes) directly from your personal space, "
                      "or the Google Drive share link (shared with \"Anyone with the link\"). A shortened link "
                      "(tinyurl.com, is.gd...) works too."),
                    L("Avanti", "Next"), hidden=False, placeholder="https://"), self._url_given)
            elif key == "disco":
                self._find_copies()
        self.app.push_screen(ChoiceModal(L("Da dove prendo la tua copia?", "Where do I take your copy from?"),
                                         choices), chosen)

    def _url_given(self, url: str) -> None:
        url = (url or "").strip()
        if not url:
            return
        kind = hana.url_kind(url)
        if kind:
            self._ask_password(lambda pw: self._import_url(url, kind, pw))
            return
        choices = [("risultato", L("Risultato finale (disco e chiavetta pronti)", "Final result (disk and stick ready)")),
                   ("programmi", L("Programmi ricompilati", "Recompiled programs"))]
        self.app.push_screen(ChoiceModal(L("Che copia è?", "Which copy is it?"), choices),
                             lambda k: self._ask_password(lambda pw: self._import_url(url, k, pw)) if k else None)

    def _ask_password(self, then) -> None:
        self.app.push_screen(PasswordModal(
            L("Password della copia", "The copy's password"),
            L("La password che hai messo nel segreto CHIAVE_PERSONALE su GitHub. Non viene salvata.",
              "The password you put in the CHIAVE_PERSONALE secret on GitHub. It is not saved."),
            L("Apri", "Open")),
            lambda pw: then(pw) if pw else None)

    @work(thread=True, exclusive=True, group="hana-do")
    def _import_url(self, url: str, kind: str, password: str) -> None:
        ok, why = hana.start_import_url(url, kind, password)
        self.app.call_from_thread(self._say, "ok" if ok else "warn", "" if ok else why)
        self.refresh_state(light=True)

    @work(thread=True, exclusive=True, group="hana-do")
    def _find_copies(self) -> None:
        say = lambda b, m: self.app.call_from_thread(self._say, b, m)  # noqa: E731
        say("wait", L("Cerco la tua copia sui dischi...", "Looking for your copy on the disks..."))
        copies = hana.personal_copies()
        if not copies:
            say("warn", L("Non trovo copie. Metti il file scaricato da GitHub (PERSONALE-cifrato-anathema-....zip) "
                          "su un disco USB in exFAT o NTFS, oppure nella partizione dell'area di lavoro, e riprova.",
                          "No copies found. Put the file downloaded from GitHub (PERSONALE-cifrato-anathema-....zip) "
                          "on a USB disk in exFAT or NTFS, or on the work area's partition, and try again."))
            return
        say("", "")
        self.app.call_from_thread(self._choose_copy, copies)

    def _choose_copy(self, copies: list[dict]) -> None:
        kinds = {"risultato": L("risultato finale: si installa subito su un disco",
                                "final result: installed straight onto a disk"),
                 "programmi": L("programmi ricompilati: la costruzione salta il passo più lungo",
                                "recompiled programs: the build skips the longest step")}
        choices = [(str(i), f"{c['path']}  ({hs.human_size(c['size'])}, {c['dev']})  —  {kinds[c['kind']]}")
                   for i, c in enumerate(copies)]

        def chosen(key: str) -> None:
            if not key:
                return
            copy = copies[int(key)]
            self._ask_password(lambda pw: self._import(copy, pw))
        self.app.push_screen(ChoiceModal(L("Quale copia?", "Which copy?"), choices), chosen)

    @work(thread=True, exclusive=True, group="hana-do")
    def _import(self, copy: dict, password: str) -> None:
        ok, why = hana.start_import(copy, password)
        self.app.call_from_thread(self._say, "ok" if ok else "warn", "" if ok else why)
        self.refresh_state(light=True)

    def _ask_stop(self) -> None:
        self.app.push_screen(ConfirmModal(L("Fermare?", "Stop?"),
                                          L("Il lavoro fatto resta: riprovando riparte dal passo interrotto.",
                                            "The work done stays: trying again resumes from the interrupted step."),
                                          L("Ferma", "Stop"), danger=True),
                             lambda ok: (hana.stop(), self.refresh_state(light=True)) if ok else None)

    def _ask_write(self) -> None:
        """Prima di cancellare un disco: mai in silenzio senza i driver che questo computer può avere, né con il caricatore
        preparato per un altro computer. Poi il Wi-Fi, se c'è nel caricatore, e il disco."""
        plan, on = self._plan or {}, self._intel_on
        other = hana.loader_for_other_pc(plan, on)
        memory = hana.intel_memory_text(plan) if plan.get("needs_mb") else ""     # nemmeno con i driver già messi
        if not other and not memory and (on or not plan or plan.get("clash")):
            self._ask_wifi_then_disk()
            return
        blocked = memory or self._no_room()
        can = bool(plan) and not plan.get("clash") and not blocked
        choices = [("senza", L("Installa senza driver", "Install without drivers"))]
        if can:
            choices.insert(0, ("driver", L("Metti prima i driver (consigliato)", "Add the drivers first (recommended)")))
        elif blocked:
            choices.insert(0, ("indietro", L("Torna indietro: prima cambio il BIOS (consigliato)",
                                             "Go back: I change the BIOS first (recommended)") if memory else
                               L("Torna indietro: prima aggiorno la chiavetta (consigliato)",
                                 "Go back: I update the stick first (recommended)")))
        parts = [(L("l'accelerazione grafica", "graphics acceleration"), not plan.get("without_intel")),
                 (L("la rete", "networking"), plan.get("network")), (L("l'audio", "sound"), plan.get("audio"))]
        missing = ", ".join(t for t, yes in parts if yes)
        lines = [self._other_pc_text()] if other else [] if on else [L(
            f"[b]Nel caricatore non ci sono i driver di questo computer.[/b] Se installi adesso mancheranno: {missing}. Per "
            "averli dopo bisogna installare di nuovo.",
            f"[b]The loader does not have this computer's drivers.[/b] If you install now you will lack: {missing}. To have "
            "them later you must install again.")]
        if blocked:
            lines.append(escape(blocked))
        refused = hana.intel_refused()
        if refused and can:
            lines.append(L("L'ultima volta non sono stati aggiunti: ", "Last time they were not added: ") + escape(refused))
        if can:
            lines.append(L("I driver sono già sulla chiavetta: ci vogliono pochi minuti, senza Internet.",
                           "The drivers are already on the stick: it takes a few minutes, without the Internet.")
                         if self._intel_ready else
                         L("Qui si può aggiungere solo una parte dei driver, che scegli nella prossima schermata. ",
                           "Only some of the drivers can be added here; you choose them on the next screen. ")
                         + escape(self._main_room()) if self._main_room() else
                         L("I driver non sono pronti sulla chiavetta: si scaricano da Apple (serve Internet).",
                           "The drivers are not ready on the stick: they are downloaded from Apple (Internet needed)."))
        elif on:
            lines.append(L("«Installa senza driver» rimette prima il caricatore di base.",
                           "\"Install without drivers\" first restores the basic loader."))

        def chosen(key: str) -> None:
            if key == "driver":
                self._ask_intel()
            elif key == "senza":
                if on:                      # i driver di un altro computer, o senza memoria: si tolgono
                    ok, why = hana.remove_intel()
                    if not ok:
                        self._say("warn", why)
                        return
                    self._intel_on = {}
                self._ask_wifi_then_disk()
        self.app.push_screen(ChoiceModal(L("Installare macOS 27 senza i driver?", "Install macOS 27 without the drivers?"),
                                         choices, "\n".join(lines), current=choices[0][0]), chosen)

    def _missing(self) -> list[str]:
        """Che cosa non avrà il macOS che si sta per installare, dal caricatore di adesso."""
        on = self._intel_on
        return [t for t, there in (
            (L("Metal (l'accelerazione grafica)", "Metal (graphics acceleration)"), on.get("metal") == "1"),
            (L("la rete", "networking"), on.get("rete", "0") not in ("", "0")),
            (L("l'audio", "sound"), on.get("audio"))) if not there]

    def _ask_start(self, extra: dict | None = None) -> None:
        """L'ultimo avviso prima di scegliere il disco: che cosa mancherà, e con quanti processori parte macOS 27."""
        adv = self._cpu_advice or {}
        missing, lines = self._missing(), []
        if missing:
            what = ", ".join(missing)
            lines.append(L(f"[b]Nel macOS che stai per installare mancheranno: {what}.[/b] Per averli dopo bisogna "
                           "installare di nuovo.",
                           f"[b]The macOS you are about to install will lack: {what}.[/b] To have them later you must "
                           "install again."))
        else:
            lines.append(L("Nel macOS che stai per installare ci sono Metal, rete e audio.",
                           "The macOS you are about to install has Metal, networking and sound."))
        if adv.get("why") == "one":
            choices = [("1", L("Continua", "Continue"))]
        else:
            lines += ["", L(
                "[b]Processori.[/b] Con tutti i processori macOS 27 usa tutto il computer, ma su alcuni modelli può bloccarsi: "
                "schermo nero, immagine ferma o riavvii da solo. Se succede non serve reinstallare: aspetta 5 minuti, spegni, "
                f"avvia da questa chiavetta, premi F9 e scegli «{cpu_rescue_name()}».",
                "[b]Processors.[/b] With all the processors macOS 27 uses the whole computer, but on some models it may hang: "
                "black screen, frozen picture or restarts by itself. If that happens there is no need to reinstall: wait 5 "
                f"minutes, power off, start from this stick, press F9 and pick \"{cpu_rescue_name()}\".")]
            if adv.get("try", True):
                choices = [("tutti", L("Tutti i processori (consigliato)", "All the processors (recommended)")
                            if adv.get("tried") else L("Tutti i processori (proposto: mai provato su questo modello)",
                                                       "All the processors (proposed: never tried on this model)")),
                           ("1", L("Un solo processore: più lento, più prudente", "Only one processor: slower, safer"))]
            else:
                lines.append({
                    "hybrid": L("Qui è consigliato uno solo: su un processore ibrido come questo (core P ed E), con 4 o più "
                                "processori, l'avvio a volte si è bloccato.",
                                "Only one is recommended here: on a hybrid processor like this (P and E cores), with 4 or "
                                "more processors, the start sometimes hung."),
                    "tsc": L("Qui è consigliato uno solo: il contatore del tempo di questo processore non è costante, e con "
                             "più processori macOS può fermarsi.",
                             "Only one is recommended here: this processor's time counter is not constant, and with "
                             "several processors macOS may stop."),
                }.get(adv.get("why"), L("Qui è consigliato uno solo.", "Only one is recommended here.")))
                choices = [("1", L("Un solo processore (consigliato qui)", "Only one processor (recommended here)")),
                           ("tutti", L("Tutti i processori: può bloccarsi",
                                       "All the processors: may hang"))]
        self.app.push_screen(ChoiceModal(L("Prima di installare macOS 27", "Before installing macOS 27"), choices,
                                         "\n".join(lines), current=choices[0][0]),
                             lambda key: self._ask_login(dict(extra or {}, HML_CPUS=key)) if key else None)

    def _ask_login(self, extra: dict, value: str = "", why: str = "") -> None:
        """La password per entrare in macOS 27: quella proposta si accetta con Invio. Si vede mentre la si scrive."""
        def go(password: str) -> None:
            self._login_pw = password        # non in «extra»: quelle diventano variabili dello script
            self._ask_disk(extra)

        def typed(password: str) -> None:
            if not password:
                return
            wrong = hana.login_error(password)
            if wrong:
                self._ask_login(extra, password, wrong)
                return
            italian = hana.macos_italian()["HML_MACOS_TASTIERA"] == "it"
            moving = " ".join(hana.login_moving_keys(password, italian).replace(" ", ""))
            if not moving:
                go(password)
                return
            if italian:      # la guida è in italiano e la tastiera pure: questo testo in inglese non serve
                self.app.push_screen(ConfirmModal(
                    "Questi segni possono cambiare posto",
                    "macOS 27 parte con la tastiera italiana, ma nella schermata di accesso questi segni possono stare su "
                    f"altri tasti: {escape(moving)} . Potresti non riuscire a scriverli. Tutti gli altri vanno bene.",
                    "Usala lo stesso"),
                    lambda ok: go(password) if ok else self._ask_login(extra, password))
                return
            self.app.push_screen(ConfirmModal(
                L("Questi segni cambiano posto", "These signs change place"),
                L(f"Nella schermata di accesso macOS usa di partenza la tastiera americana. Con una tastiera italiana questi "
                  f"segni stanno su altri tasti: {escape(moving)} . Potresti non riuscire a scriverli. Vanno bene "
                  "ovunque lettere, cifre e ! $ % , .",
                  "At the login window macOS starts with the American keyboard. On other keyboards these signs are on "
                  f"different keys: {escape(moving)} . You may be unable to type them. Letters, digits and ! $ % , . are safe "
                  "on the Italian keyboard."),
                L("Usala lo stesso", "Use it anyway")),
                lambda ok: go(password) if ok else self._ask_login(extra, password))
        text = L("Premi Invio per usare quella proposta, oppure scrivine una tua (da 8 a 64 caratteri). È anche la password di "
                 "amministratore.\n[b]Quella proposta è scritta in un progetto pubblico: la conoscono tutti.[/b] Se nel Mac "
                 "metterai dati veri cambiala, qui o dopo in Impostazioni di Sistema › Utenti e gruppi, e non usarla altrove.",
                 "Press Enter to use the suggested one, or type your own (8 to 64 characters). It is the administrator "
                 "password too.\n[b]The suggested one is written in a public project: everybody knows it.[/b] If the Mac will "
                 "hold real data change it, here or later in System Settings › Users & Groups, and do not use it "
                 "elsewhere.")
        self.app.push_screen(PasswordModal(
            L("Password per entrare in macOS", "Password to log in to macOS"), (f"[b]{why}[/b]\n" if why else "") + text,
            L("Continua", "Continue"), hidden=False, value=value or hana.LOGIN_BASE), typed)

    def _ask_assist(self, extra: dict | None = None) -> None:
        """L'assistenza a distanza dentro il macOS installato: di base sì, ma spenta finché non la si apre."""
        if not hana.assist_available():
            self._ask_start(extra)
            return
        self.app.push_screen(ChoiceModal(
            L("Assistenza a distanza in macOS 27", "Remote assistance in macOS 27"), [
                ("si", L("Installala, spenta (consigliato)", "Install it, switched off (recommended)")),
                ("no", L("Non installarla", "Do not install it"))],
            L("Se macOS 27 avrà problemi, potrai farti seguire a distanza anche da lì. Non parte da sola: resta spenta finché "
              "non la apri tu.",
              "If macOS 27 has trouble, you can get remote help from there too. It does not start by itself: it stays off "
              "until you open it.")),
            lambda key: self._ask_start(dict(extra or {}, **({"HML_NEL_DISCO": hana.ASSIST} if key == "si" else {})))
            if key else None)

    def _ask_wifi_then_disk(self) -> None:
        """Se nel caricatore c'è il Wi-Fi, prima la rete a cui si collegherà macOS 27; poi le ultime scelte e il disco."""
        rete = self._intel_on.get("rete")
        if rete not in hana.WIFI_NETWORKS:
            self._ask_assist()
            return

        def go(ssid: str, key: str) -> None:
            why = hana.wifi_error(ssid, key)
            if why:
                self._say("warn", why)
            else:
                self._ask_assist({"HML_WIFI_SSID": ssid, "HML_WIFI_CHIAVE": key})

        def named(ssid: str, is_open: bool) -> None:
            if ssid and is_open:
                go(ssid, "")
            elif ssid:
                self.app.push_screen(
                    WifiPasswordModal(ssid, self.app.keymap_label(), L("Continua", "Continue")),  # type: ignore[attr-defined]
                    lambda key: go(ssid, key) if key else None)

        # la stessa rete a cui è collegata la live (hmlsys.live_wifi, ricordata solo in memoria): niente da riscrivere
        live = hs.live_wifi()
        live = live if live.get("security") in ("psk", "open") and not hana.wifi_error(
            live.get("ssid", ""), live.get("password", "") if live.get("security") == "psk" else "") else {}

        def chosen(kind: str) -> None:
            if kind == "senza":
                self._ask_assist()
            elif kind == "live":
                go(live["ssid"], live.get("password", "") if live.get("security") == "psk" else "")
            elif kind:
                self.app.push_screen(PasswordModal(
                    L("Nome della rete Wi-Fi", "Wi-Fi network name"),
                    L("Scrivilo come lo vedi sul telefono, con le stesse maiuscole e minuscole.",
                      "Type it as you see it on your phone, with the same upper and lower case."),
                    L("Continua", "Continue"), hidden=False, placeholder=L("nome della rete", "network name")),
                    lambda ssid: named(ssid, kind == "aperta"))
        self.app.push_screen(ChoiceModal(L("A quale Wi-Fi si collega macOS 27?", "Which Wi-Fi should macOS 27 join?"), [
            *([("live", L(f"La stessa rete della live: «{escape(live['ssid'])}»",
                          f"The same network as the live: «{escape(live['ssid'])}»"))] if live else []),
            ("password", L("Una rete con password (WPA o WPA2)", "A network with a password (WPA or WPA2)")),
            ("aperta", L("Una rete aperta, senza password", "An open network, no password")),
            ("senza", L("Nessuna: installa senza Wi-Fi", "None: install without Wi-Fi"))],
            L("In macOS 27 questo Wi-Fi si vede come una scheda Ethernet e la rete si sceglie qui. Nome e password restano "
              "scritti in chiaro sul disco di macOS 27, non su questa chiavetta. Per cambiarli si installa di nuovo.",
              "macOS 27 sees this Wi-Fi as an Ethernet card, so the network is chosen here. Name and password stay in "
              "plain text on the macOS 27 disk, not on this stick. To change them, install again.") if rete == "wifi" else
            L("In macOS 27 questo Wi-Fi si vede come una scheda Ethernet e la rete si sceglie qui. Nome e password restano "
              "scritti in chiaro sul disco di macOS 27 (negli argomenti di avvio), non su questa chiavetta. Per cambiarli: "
              "installa di nuovo, oppure nel Terminale di macOS sudo sysctl -w net.anxwifi.ssid=\"NOME\" "
              "net.anxwifi.psk=\"PASSWORD\" (vale fino al riavvio).",
              "macOS 27 sees this Wi-Fi as an Ethernet card, so the network is chosen here. Name and password stay in "
              "plain text on the macOS 27 disk (in the boot arguments), not on this stick. To change them: install "
              "again, or in the macOS Terminal sudo sysctl -w net.anxwifi.ssid=\"NAME\" net.anxwifi.psk=\"PASSWORD\" "
              "(lasts until restart).")), chosen)

    MISSING_DISK = ("Manca un disco? Se è dentro il computer e non compare, nel BIOS è probabilmente attivo Intel RST o "
                    "VMD (modalità RAID): metti i dischi in modalità AHCI e disattiva VMD. Un disco USB appena "
                    "collegato si vede tornando indietro e scegliendo di nuovo «Installa su un disco».",
                    "A disk missing? If it is inside the computer and does not show, Intel RST or VMD (RAID mode) is "
                    "probably on in the BIOS: set the disks to AHCI mode and turn VMD off. A USB disk just plugged "
                    "in shows up after going back and choosing \"Install on a disk\" again.")

    def _ask_disk(self, extra: dict | None = None) -> None:
        disks = hana.install_targets()
        # anche i dischi che non si possono cancellare ma dove macOS 27 può andare accanto (area di lavoro, partizione aperta)
        usable = [d for d in disks if d["ok"] or d.get("side_only")]
        if not usable:
            others = "; ".join(f"{d['dev']} {d['model']}: {d['why']}" for d in disks) or \
                L("non vedo nessun disco.", "I see no disk at all.")
            self._say("warn", L(f"Nessun disco adatto: serve un SSD, un disco interno o una chiavetta da almeno "
                                f"{hs.human_size(hana.TARGET_BYTES)}, diverso da quello di HackMate-Live e da quello "
                                f"dell'area di lavoro. {others} ",
                                f"No suitable disk: an SSD, internal disk or stick of at least "
                                f"{hs.human_size(hana.TARGET_BYTES)} is needed, other than HackMate-Live's and the work "
                                f"area's. {others} ") + L(*self.MISSING_DISK))
            return
        kinds = {"usb": L("USB", "USB"), "nvme": L("interno NVMe", "internal NVMe"),
                 "sata": L("interno SATA", "internal SATA"), "mmc": L("scheda SD o eMMC", "SD card or eMMC")}

        def label(d: dict) -> str:
            text = f"{d['dev']}  {d['model']}  ({hs.human_size(d['size'])}, {kinds.get(d['kind'], d['kind'])})"
            if d.get("side_only"):
                return text + L(f"  —  solo accanto agli altri sistemi: {d['why']}",
                                f"  —  only next to the other systems: {d['why']}")
            if d.get("empty"):
                text += L("  —  vuoto", "  —  empty")
            if d.get("open"):
                text += L("  —  ha partizioni aperte: le chiudo io", "  —  has open partitions: I close them")
            if d.get("boots"):
                names = ", ".join(d["boots"])
                text += L(f"  —  ATTENZIONE: da qui si avvia {names}", f"  —  WARNING: {names} starts from here")
            elif d["windows"]:
                text += L("  —  ATTENZIONE: contiene Windows o dati di Windows", "  —  WARNING: holds Windows or its data")
            elif d.get("unknown"):
                text += L("  —  ATTENZIONE: ha una partizione di avvio che non riesco a leggere",
                          "  —  WARNING: it has a boot partition I cannot read")
            return text

        def lost(d: dict) -> str:
            """Che cosa non si avvia più cancellando il disco: gli altri dischi possono dipendere dalla sua partizione EFI."""
            if d.get("boots"):
                names = ", ".join(d["boots"])
                return L(f"ATTENZIONE: da questo disco si avvia {names}. Cancellandolo NON partirà più, anche se il suo "
                         "sistema sta su un altro disco: la partizione di avvio (EFI) è qui. Se vuoi tenerlo, scegli un "
                         "altro disco.",
                         f"WARNING: {names} starts from this disk. If you erase it, it will NOT start any more, even if its "
                         "system is on another disk: the boot partition (EFI) is here. To keep it, choose another disk.")
            if d.get("unknown"):
                return L("ATTENZIONE: su questo disco c'è una partizione di avvio (EFI) che non riesco a leggere: potrebbe "
                         "servire a un altro sistema.",
                         "WARNING: this disk has a boot partition (EFI) I cannot read: another system may need it.")
            return ""
        choices = [(d["dev"], label(d)) for d in usable]
        # i dischi che non si possono usare restano visibili sotto l'elenco, con il motivo
        excluded = "\n".join(f"{d['dev']} {d['model']}: {d['why']}" for d in disks if not d["ok"] and not d.get("side_only"))
        note = L("Si può scegliere anche un disco pieno, con Windows o con macOS: su un disco GPT macOS 27 può andare "
                 "nello spazio libero o in una partizione, lasciando le altre come sono; altrimenti il disco viene "
                 "cancellato dopo una conferma.",
                 "A full disk, or one with Windows or macOS, can be chosen too: on a GPT disk macOS 27 can go into free "
                 "space or into one partition, leaving the others as they are; otherwise the disk is erased after a "
                 "confirmation.")
        if excluded:
            note += "\n" + L("Non disponibili:", "Not available:") + "\n" + excluded
        note += "\n" + L(*self.MISSING_DISK)

        def type_name(d: dict) -> None:
            identity = hana.disk_identity(d)     # il disco mostrato: lo script lo ricontrolla subito prima di scrivere
            self.app.push_screen(TypeModal(
                L(f"Cancellare {d['dev']}?", f"Erase {d['dev']}?"),
                (lost(d) + "\n" if lost(d) else "") +
                L(f"Tutto il contenuto di {d['dev']} verrà cancellato. Per confermare scrivi il suo nome: {d['name']}",
                  f"Everything on {d['dev']} will be erased. To confirm, type its name: {d['name']}"),
                d["name"], L("Cancella e installa", "Erase and install")),
                lambda ok: self._write(d["dev"], dict(extra or {}, **identity)) if ok else None)

        def release(d: dict) -> None:
            ok, why = hana.release_disk(d)
            if not ok:
                self._say("warn", why)
                return
            go(d)

        def chosen(dev: str) -> None:
            d = next((x for x in usable if x["dev"] == dev), None)
            if not d:
                return
            if d.get("open"):
                # partizioni aperte (montate a mano, o la swap): prima si chiudono, con un sì; non si scrive niente
                opened = ", ".join(d["open"])
                self.app.push_screen(ConfirmModal(
                    L("Chiudere le partizioni aperte?", "Close the open partitions?"),
                    L(f"Su {d['dev']} ci sono partizioni aperte ({opened}). Per installarci macOS 27 le chiudo (non "
                      "cancello niente: se qualche programma le sta usando, chiudilo prima).",
                      f"{d['dev']} has open partitions ({opened}). To install macOS 27 on it I close them (nothing "
                      "is erased: if some program is using them, close it first)."),
                    L("Chiudi e continua", "Close and continue")),
                    lambda ok: release(d) if ok else None)
                return
            go(d)

        def go(d: dict) -> None:
            places = hana.install_places(d)
            free = [f for f in places["free"] if f["ok"]]
            parts = [p for p in places["parts"] if p["ok"]]
            if d.get("side_only") and not free and not parts:
                self._say("warn", L(f"Su {d['dev']} non si può: {d['why']}; e non c'è spazio libero né una partizione "
                                    f"adatta per metterci macOS 27 accanto. {places.get('why') or ''}",
                                    f"Not possible on {d['dev']}: {d['why']}; and there is no free space or suitable "
                                    f"partition for macOS 27 next to the others. {places.get('why') or ''}"))
                return
            if not free and not parts:
                whole(d, places)
                return
            options = [] if d.get("side_only") else [("intero", L("Tutto il disco (si cancella tutto quello che c'è)",
                                                                  "The whole disk (everything on it is erased)"))]
            options += [(f"libero:{i}", L(f"Spazio libero di {hs.human_size(f['size'])} (non si cancella niente)",
                                          f"Free space of {hs.human_size(f['size'])} (nothing is erased)"))
                        for i, f in enumerate(free)]
            if parts:
                options.append(("partizione", L("Una partizione che c'è già (si cancella solo quella)",
                                                "An existing partition (only that one is erased)")))
            now = "\n".join(f"   {escape(hana.place_text(p))}" for p in places["parts"])
            info = L(f"{d['dev']} ({escape(d['model'])}, {hs.human_size(d['size'])}) ora contiene:\n{now}\n"
                     f"macOS 27 può andare accanto agli altri sistemi: le altre partizioni restano come sono e all'avvio "
                     f"del PC si sceglie quale sistema far partire.",
                     f"{d['dev']} ({escape(d['model'])}, {hs.human_size(d['size'])}) now holds:\n{now}\n"
                     f"macOS 27 can go next to the other systems: the other partitions stay as they are and you choose "
                     f"which system to start when the PC starts.")
            small = [f for f in places["free"] if not f["ok"]]
            if small:
                info += "\n" + L("Spazio libero troppo piccolo: ", "Free space too small: ") + \
                    "; ".join(f"{hs.human_size(f['size'])} ({f['why']})" for f in small)

            def where(key: str) -> None:
                if key == "intero":
                    whole(d, places)
                elif key.startswith("libero:"):
                    f = free[int(key.split(":")[1])]
                    side(d, places, {"kind": "libero", "start": f["start"], "end": f["end"], "size": f["size"]})
                elif key == "partizione":
                    pick_part(d, places, parts)
            self.app.push_screen(ChoiceModal(L(f"Dove mettere macOS 27 su {d['dev']}?",
                                               f"Where should macOS 27 go on {d['dev']}?"), options, info), where)

        def pick_part(d: dict, places: dict, parts: list[dict]) -> None:
            note = L("Si cancella SOLO la partizione scelta; le altre restano come sono.",
                     "ONLY the chosen partition is erased; the others stay as they are.")
            other = [p for p in places["parts"] if not p["ok"]]
            if other:
                note += "\n" + L("Non si possono scegliere:", "Cannot be chosen:") + "\n" + \
                    "\n".join(f"{escape(hana.place_text(p))}: {p['why']}" for p in other)

            def picked(key: str) -> None:
                p = next((x for x in parts if str(x["n"]) == key), None)
                if p:
                    side(d, places, {"kind": "partizione", "n": p["n"], "part": p, "size": p["size"]})
            self.app.push_screen(ChoiceModal(L("Quale partizione cancellare per macOS 27?",
                                               "Which partition should be erased for macOS 27?"),
                                             [(str(p["n"]), hana.place_text(p)) for p in parts], note), picked)

        def side(d: dict, places: dict, choice: dict) -> None:
            """Accanto agli altri sistemi: che cosa resta, che cosa si cancella, poi l'ordine di avvio e il nome del disco."""
            erased = choice.get("part")
            keep = [p for p in places["parts"] if not erased or p["n"] != erased["n"]]
            if erased:
                gone = L(f"SI CANCELLA la partizione {escape(hana.place_text(erased))}, con tutto quello che contiene.",
                         f"The partition {escape(hana.place_text(erased))} IS ERASED, with everything on it.")
                where_txt = L(f"nella partizione {erased['dev']}", f"in the partition {erased['dev']}")
            else:
                gone = L("Non si cancella niente: si usa solo lo spazio libero.", "Nothing is erased: only free space is used.")
                where_txt = L(f"nello spazio libero di {hs.human_size(choice['size'])}",
                              f"in the free space of {hs.human_size(choice['size'])}")
            text = L(f"macOS 27 va su {d['dev']} ({escape(d['model'])}), {where_txt}.\n",
                     f"macOS 27 goes on {d['dev']} ({escape(d['model'])}), {where_txt}.\n") + gone + "\n" + \
                L("Restano come sono:", "These stay as they are:") + "\n" + \
                "\n".join(f"   {escape(hana.place_text(p))}" for p in keep) + "\n" + \
                L(f"Nuovo: una partizione «macOS 27» (circa {hs.human_size(hana.CONTAINER_BYTES)}; al primo avvio macOS "
                  f"prende da solo tutto lo spazio scelto, {hs.human_size(choice['size'])}). ",
                  f"New: a «macOS 27» partition (about {hs.human_size(hana.CONTAINER_BYTES)}; at the first start macOS "
                  f"takes all of the chosen space by itself, {hs.human_size(choice['size'])}). ") + \
                escape(places["esp_why"]) + ".\n" + \
                L("Prima di cambiare la tabella delle partizioni se ne fa una copia nell'area di lavoro, per poterla "
                  "rimettere.", "Before the partition table is changed a copy of it is saved in the work area, so it "
                  "can be put back.")
            if choice["size"] < hana.ROOMY:
                text += "\n" + L(f"Lo spazio è poco: macOS 27 parte, ma per i programmi ne consiglio almeno "
                                 f"{hs.human_size(hana.ROOMY)}.", f"The space is small: macOS 27 starts, but at least "
                                 f"{hs.human_size(hana.ROOMY)} are advised for programs.")
            if places["bitlocker"]:
                text += "\n" + L("ATTENZIONE: su questo disco c'è BitLocker. Windows potrebbe chiedere la chiave di "
                                 "ripristino al prossimo avvio (cambia la partizione di avvio): tienila a portata di "
                                 "mano (account Microsoft, aka.ms/myrecoverykey) prima di continuare.",
                                 "WARNING: this disk uses BitLocker. Windows may ask for the recovery key at the next "
                                 "start (the boot partition changes): have it at hand (Microsoft account, "
                                 "aka.ms/myrecoverykey) before going on.")

            def order(key: str) -> None:
                if key in ("tieni", "primo"):
                    confirm(d, places, dict(choice, first=key == "primo"), gone)
            self.app.push_screen(ConfirmModal(L("Installare accanto agli altri sistemi?", "Install next to the other systems?"),
                                              text, L("Continua", "Continue"), danger=bool(erased)),
                                 lambda ok: self.app.push_screen(ChoiceModal(
                                     L("Che cosa parte quando accendi il PC?", "What starts when you turn on the PC?"),
                                     [("tieni", L("Quello di adesso (macOS 27 si sceglie dal menu di avvio del PC)",
                                                  "What starts now (macOS 27 is chosen from the PC's boot menu)")),
                                      ("primo", L("macOS 27 (gli altri si scelgono dal menu di avvio del PC)",
                                                  "macOS 27 (the others are chosen from the PC's boot menu)"))],
                                     L("Nel menu di avvio del PC (di solito F12, F11, F8 o Esc all'accensione) compare "
                                       "«macOS 27 Golden Gate». L'ordine di avvio si cambia solo se lo scegli qui.",
                                       "The PC's boot menu (usually F12, F11, F8 or Esc at power-on) shows «macOS 27 "
                                       "Golden Gate». The boot order changes only if you choose so here.")), order)
                                 if ok else None)

        def confirm(d: dict, places: dict, choice: dict, gone: str) -> None:
            extra_side = hana.place_extra(d, places, choice)
            self.app.push_screen(TypeModal(
                L(f"Scrivere su {d['dev']}?", f"Write to {d['dev']}?"),
                gone + "\n" + L(f"Per confermare scrivi il nome del disco: {d['name']}",
                                 f"To confirm, type the disk's name: {d['name']}"),
                d["name"], L("Installa accanto", "Install alongside")),
                lambda ok: self._write(d["dev"], dict(extra or {}, **extra_side)) if ok else None)

        def whole(d: dict, places: dict) -> None:
            if places.get("why") and places.get("gpt") is False and "MBR" in places["why"]:
                self._say("warn", L("Su questo disco si può solo cancellare tutto: ", "On this disk everything can only be "
                                    "erased: ") + places["why"] + ".")
            if d["usb"]:
                type_name(d)
                return
            # un disco interno: prima si dice chiaramente cosa c'è sopra e cosa succede
            now = ", ".join(d["contents"]) or L("nessuna partizione", "no partitions")
            text = L(f"{d['dev']} ({d['model']}, {hs.human_size(d['size'])}) è un disco DENTRO il computer.\n"
                     f"Ora contiene: {now}.\n"
                     "Verrà cancellato TUTTO e ci andranno macOS 27 e il caricatore di Anathema; nel menu di avvio "
                     "comparirà «macOS 27 Golden Gate», al primo posto. Gli altri dischi non vengono toccati.",
                     f"{d['dev']} ({d['model']}, {hs.human_size(d['size'])}) is a disk INSIDE the computer.\n"
                     f"It now holds: {now}.\n"
                     "EVERYTHING on it will be erased and macOS 27 with Anathema's loader written to it; the boot "
                     "menu will show «macOS 27 Golden Gate», in first place. The other disks are not touched.")
            if lost(d):
                text += "\n" + lost(d)
            if d.get("macos") and "macOS" not in d.get("boots", []):
                text += "\n" + L("ATTENZIONE: qui c'è macOS (un volume APFS o HFS+): verrà cancellato.",
                                 "WARNING: macOS is here (an APFS or HFS+ volume): it will be erased.")
            if d["windows"] and "Windows" not in d.get("boots", []):
                text += "\n" + L("ATTENZIONE: su questo disco c'è Windows o ci sono dati di Windows. Se è il disco da cui "
                                 "avvii Windows, Windows non partirà più.",
                                 "WARNING: this disk holds Windows or Windows data. If it is the disk Windows starts "
                                 "from, Windows will no longer start.")
            self.app.push_screen(ConfirmModal(L("Installare su un disco interno?", "Install on an internal disk?"),
                                              text, L("Continua", "Continue"), danger=True),
                                 lambda ok: type_name(d) if ok else None)
        self.app.push_screen(ChoiceModal(L("Su quale disco installare macOS 27?", "Which disk should macOS 27 go on?"),
                                         choices, note), chosen)

    def _write(self, dev: str, extra: dict | None = None) -> None:
        password, self._login_pw = self._login_pw, ""
        ok, why = hana.start("scrivi", dev, password=password, **({"extra": extra} if extra else {}))
        self._say("ok" if ok else "warn", "" if ok else why)
        self.refresh_state(light=True)

    @work(thread=True, exclusive=True, group="hana-do")
    def _close(self) -> None:
        hana.close_area()
        self.refresh_state()

    def _ask_remove(self) -> None:
        st = hana.load_state()
        dev, fstype = st.get("dev", ""), st.get("fstype", "")
        if not dev:
            c = next((c for c in getattr(self, "_usable", []) if c["has_area"]), None)
            dev, fstype = (c["dev"], c["fstype"]) if c else ("", "")
        if not dev:
            return
        self.app.push_screen(ConfirmModal(
            L("Eliminare l'area di lavoro?", "Delete the work area?"),
            L(f"Cancello {hana.AREA_DIR} su {dev}: tutto il lavoro fatto si perde e lo spazio torna libero. Il "
              "disco USB già scritto non viene toccato.",
              f"I delete {hana.AREA_DIR} on {dev}: all the work done is lost and the space is free again. The "
              "USB disk already written is not touched."),
            L("Elimina", "Delete"), danger=True),
            lambda ok: self._remove(dev, fstype) if ok else None)

    @work(thread=True, exclusive=True, group="hana-do")
    def _remove(self, dev: str, fstype: str) -> None:
        ok, msg = hana.remove_area(dev, fstype)
        self.app.call_from_thread(self._say, "ok" if ok else "warn", msg)
        self.refresh_state()


# --------------------------------------------------------------------------
# Solo la cartella EFI (per chi ha già macOS) e controllo di una EFI esistente
# --------------------------------------------------------------------------

class SoloEfiScreen(StepScreen):
    """Prepara solo la cartella EFI di OpenCore con HackMate (hmlsoloefi), senza Recovery e senza cancellare
    nulla; oppure controlla in sola lettura una EFI che c'è già, anche quella del disco interno."""

    INDEX = -1

    def heading(self) -> str:
        return L("Solo la cartella EFI di OpenCore", "Only the OpenCore EFI folder")

    def body(self) -> ComposeResult:
        yield Static(L(
            "Qui preparo [b]solo la cartella EFI[/b] di OpenCore per questo computer, con HackMate e con il "
            "riconoscimento di precisione della guida. Non scarico l'installazione di macOS (Recovery) e "
            "[b]non cancello niente[/b]: la EFI va su una chiavetta che hai già, accanto ai file che ci sono.\n"
            "Serve a chi ha già macOS su questo computer (per esempio un portatile con Tahoe) e vuole una EFI "
            "nuova o aggiornata. La provi avviando dalla chiavetta: il disco del computer non viene toccato.\n"
            "Con «Controlla una EFI» guardo, senza scrivere nulla, una EFI che hai già, anche quella del "
            "disco interno.",
            "Here I prepare [b]only the OpenCore EFI folder[/b] for this computer, with HackMate and with the "
            "guide's precise detection. I do not download the macOS installer (Recovery) and [b]I erase "
            "nothing[/b]: the EFI goes on a stick you already have, next to the files already there.\n"
            "It is for people who already have macOS on this computer (for example a laptop with Tahoe) and "
            "want a new or updated EFI. You try it by booting from the stick: the computer's disk is not touched.\n"
            "With \"Check an EFI\" I look, without writing anything, at an EFI you already have, the internal "
            "disk's one included."), classes="lead", id="se-intro")
        yield Static("", id="se-state", classes="banner hidden")
        yield Static("", id="se-progress")
        yield Static("", id="se-result")

    def actions(self) -> ComposeResult:
        yield Button(L("← Torna alla guida", "← Back to the guide"), id="back")
        yield Button(L("Prepara la EFI", "Prepare the EFI"), id="primary", variant="primary")
        yield Button(L("Controlla una EFI", "Check an EFI"), id="check")

    def on_mount(self) -> None:
        self._bridge = None
        self._info: dict = {}
        self._answers: dict = {}
        self._kind = ""
        self._target: dict = {}
        self._log: list[str] = []
        self._pct = 0
        self._status = ""
        super().on_mount()

    def on_unmount(self) -> None:
        self._close_bridge()

    def _close_bridge(self) -> None:
        bridge, self._bridge = getattr(self, "_bridge", None), None
        if bridge is not None:
            bridge.close()

    # -- utilità -----------------------------------------------------------------------------------
    def _busy(self, busy: bool) -> None:
        for bid in ("back", "primary", "check"):
            try:
                self.query_one(f"#{bid}", Button).disabled = busy
            except NoMatches:
                pass
        if not busy:
            self.focus_primary()

    def _say(self, level: str, text: str) -> None:
        try:
            box = self.query_one("#se-state", Static)
        except NoMatches:
            return
        box.remove_class("hidden", "ok", "warn", "block")
        if level in ("ok", "warn", "block"):
            box.add_class(level)
        box.update(f"{self.sym.badge(level)} {text}")

    def _stop(self, level: str, text: str) -> None:
        """Un lavoro si è fermato: lo dico e rimetto a posto i pulsanti."""
        self._close_bridge()
        self.set_text("#se-progress", "")
        self._say(level, escape(text))
        self._busy(False)

    def _kext_lines(self, kc: dict, where_it: str, where_en: str) -> list[str]:
        """Il controllo dei kext della guida (hs.check_kexts) in parole."""
        s = self.sym
        b, a = escape(s.bullet), escape(s.arrow)
        if not kc.get("checked"):
            return [f" {s.badge('info')} " + L(
                "Driver (kext): non posso confrontarli con questo computer (manca la rilevazione dell'hardware).",
                "Drivers (kexts): I cannot compare them with this computer (the hardware detection is missing).")]
        n = kc.get("count", 0)
        items, others = kc.get("items") or [], kc.get("others") or []
        if not items and not others:
            return [f" {s.badge('ok')} " + L(
                f"Driver (kext): {n} {where_it}; ci sono tutti quelli che servono all'hardware riconosciuto.",
                f"Drivers (kexts): {n} {where_en}; all those the detected hardware needs are there.")]
        lines = [f" {s.badge(kc.get('level', 'info'))} " + L(
            f"[b]Driver (kext): {n} {where_it}, ma ne manca qualcuno[/b] che questo computer richiede:",
            f"[b]Drivers (kexts): {n} {where_en}, but some are missing[/b] that this computer needs:")]
        for item in items:
            names = L(" oppure ", " or ").join(str(x) for x in item.get("any_of") or [])
            lines.append(f"     {b} [b]{escape(str(item.get('what', '')))}[/b] {a} " + L(
                f"manca {escape(names)}", f"{escape(names)} is missing"))
            if item.get("effect"):
                lines.append(f"       [{C_DIM}]{escape(str(item['effect']))}[/]")
        if others:
            lines.append(f"     {b} " + L("altri che HackMate di solito include: ",
                                          "others that HackMate usually includes: ")
                         + escape(", ".join(str(x) for x in others)))
        return lines

    def _doctor_lines(self, doc: dict) -> list[str]:
        """Il controllo di HackMate (--doctor): conteggi in italiano, voci in inglese come le scrive HackMate."""
        s = self.sym
        if not doc.get("ran"):
            return [f" {s.badge('info')} " + L("Il controllo di HackMate (--doctor) non è riuscito a partire.",
                                               "HackMate's check (--doctor) could not run.")]
        c = doc.get("counts") or {}
        level = "block" if c.get("critical") else "warn" if c.get("warn") else "ok"
        lines = [f" {s.badge(level)} " + L(
            f"Controllo di HackMate (in inglese): {c.get('critical', 0)} gravi, {c.get('warn', 0)} avvisi, "
            f"{c.get('info', 0)} note, {c.get('ok', 0)} controlli superati.",
            f"HackMate's check: {c.get('critical', 0)} critical, {c.get('warn', 0)} warnings, "
            f"{c.get('info', 0)} notes, {c.get('ok', 0)} checks passed.")]
        badge = {"critical": "block", "warn": "warn", "info": "info"}
        for lvl, title, detail in doc.get("items") or []:
            if lvl == "ok":
                continue
            lines.append(f"     {s.badge(badge.get(lvl, 'info'))} {escape(str(title))}")
            if detail:
                lines.append(f"       [{C_DIM}]{escape(str(detail))}[/]")
        return lines

    # -- prepara: le domande ----------------------------------------------------------------------
    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id
        if bid == "back":
            self.app.pop_screen()
        elif bid == "primary":
            self._ask_kind()
        elif bid == "check":
            self._busy(True)
            self._say("wait", L("Cerco le partizioni EFI...", "Looking for EFI partitions..."))
            self._list_check()

    def _ask_kind(self) -> None:
        backup = f"{hse.BACKUP_PREFIX}{hse.today()}"
        choices = [
            ("efi", L("Nella cartella principale di una chiavetta FAT32: si avvia, per provarla (consigliato)",
                      "In the main folder of a FAT32 stick: it boots, to try it (recommended)")),
            ("folder", L("In una cartella nuova su una chiavetta FAT32 o exFAT: solo da copiare, non si avvia",
                         "In a new folder on a FAT32 or exFAT stick: only to copy, it does not boot")),
        ]
        text = L(
            "In nessuno dei due casi cancello qualcosa. Se sulla chiavetta c'è già una cartella EFI, "
            f"la rinomino in [b]{backup}[/b], così puoi sempre tornare indietro.\n"
            "Il disco interno qui non si può scegliere: una EFI nuova si prova prima dalla chiavetta.",
            "In neither case do I erase anything. If the stick already has an EFI folder, "
            f"I rename it to [b]{backup}[/b], so you can always go back.\n"
            "The internal disk cannot be chosen here: a new EFI is tried from the stick first.")

        def chosen(key: str | None) -> None:
            if key in hse.KINDS:
                self._kind = key
                self._busy(True)
                self._say("wait", L("Cerco le chiavette...", "Looking for sticks..."))
                self._list_targets(key)

        self.app.push_screen(ChoiceModal(L("Dove metto la EFI?", "Where do I put the EFI?"), choices, text), chosen)

    @work(thread=True, exclusive=True, group="se-list")
    def _list_targets(self, kind: str) -> None:
        targets = hse.write_targets(kind)
        self.app.call_from_thread(self._ask_target, kind, targets)

    def _ask_target(self, kind: str, targets: list[dict]) -> None:
        if not targets:
            self._stop("warn", L(
                "Non trovo chiavette con una partizione FAT32. Inserisci una chiavetta (anche quella che usi di "
                "solito: non la cancello) e riprova. Se la tua chiavetta è exFAT, scegli «In una cartella nuova»; "
                "se è NTFS, usane un'altra." if kind == "efi" else
                "Non trovo chiavette con una partizione FAT32 o exFAT. Inserisci una chiavetta (non la cancello) "
                "e riprova.",
                "I cannot find sticks with a FAT32 partition. Plug in a stick (even the one you use every day: "
                "I do not erase it) and try again. If your stick is exFAT, choose \"In a new folder\"; "
                "if it is NTFS, use another one." if kind == "efi" else
                "I cannot find sticks with a FAT32 or exFAT partition. Plug in a stick (I do not erase it) "
                "and try again."))
            return
        self._say("info", L("Scegli la chiavetta.", "Choose the stick."))
        by_part = {t["part"]: t for t in targets}

        def chosen(key: str | None) -> None:
            if key not in by_part:
                self._stop("info", L("Nessuna chiavetta scelta.", "No stick chosen."))
                return
            self._target = by_part[key]
            self._say("wait", L("Aggiorno HackMate e leggo i dati del computer (può volerci un minuto)...",
                                "Updating HackMate and reading the computer's data (it can take a minute)..."))
            self._gather()

        self.app.push_screen(ChoiceModal(
            L("Su quale chiavetta?", "On which stick?"), [(t["part"], hse.describe(t)) for t in targets],
            L("Controlla il nome e la dimensione: ci scrivo solo la cartella EFI, il resto non lo tocco.",
              "Check the name and the size: I only write the EFI folder there, the rest is left alone.")), chosen)

    @work(thread=True, exclusive=True, group="se-gather")
    def _gather(self) -> None:
        hse.update_hackmate()
        try:
            self._close_bridge()
            self._bridge = hse.Bridge()
            info = hse.gather(self._bridge)
        except hse.BridgeError as exc:
            self.app.call_from_thread(self._stop, "warn", L(f"HackMate non risponde: {exc}",
                                                            f"HackMate does not answer: {exc}"))
            return
        if not info.get("versions"):
            self.app.call_from_thread(self._stop, "warn", L(
                "HackMate non trova versioni di macOS adatte a questo computer: la EFI non si può preparare.",
                "HackMate finds no macOS version suited to this computer: the EFI cannot be prepared."))
            return
        self.app.call_from_thread(self._ask_macos, info)

    def _ask_macos(self, info: dict) -> None:
        self._info = info
        self._answers = {}
        vers = info["versions"]
        advice = (hs.cached_hardware() or {}).get("macos") or {}
        best = str((advice.get("recommended") or {}).get("version") or "")
        current = ""
        choices = []
        for i, v in enumerate(vers):
            label = str(v.get("name", "?"))
            if v.get("notes"):
                label += f"  ({v['notes']})"
            if best and str(v.get("version", "")) == best and not current:
                current = str(i)
                label += L("  - consigliato qui", "  - recommended here")
            choices.append((str(i), label))
        self._say("info", L("Rispondi alle domande: sono le stesse che fa HackMate, in italiano.",
                            "Answer the questions: they are the same ones HackMate asks."))

        def chosen(key: str | None) -> None:
            if not key:
                self._stop("info", L("Preparazione annullata.", "Preparation cancelled."))
                return
            self._answers["version"] = int(key)
            self._ask_wifi()

        self.app.push_screen(ChoiceModal(
            L("Per quale macOS?", "For which macOS?"), choices,
            L("Scegli il macOS che c'è su questo computer, oppure quello che installerai. I driver (kext) e la "
              "configurazione cambiano un po' da una versione all'altra.",
              "Pick the macOS that is on this computer, or the one you will install. The drivers (kexts) and the "
              "configuration change a little from one version to another."), current), chosen)

    def _ask_wifi(self) -> None:
        chip = str(self._info["profile"].get("wifi_chipset") or "")
        if not chip:
            self._answers["wifi"] = "itlwm"           # come HackMate: senza Wi-Fi riconosciuto non chiede
            self._ask_dgpu()
            return
        if chip == "intel":
            choices = [
                ("itlwm", L("Standard: itlwm con HeliPort (va con tutte le versioni, Tahoe compreso)",
                            "Standard: itlwm with HeliPort (works with every version, Tahoe included)")),
                ("AirportItlwm", L("Nativo: AirportItlwm (solo fino a Sonoma)", "Native: AirportItlwm (Sonoma or older only)")),
                ("none", L("Nessuno: non toccare il Wi-Fi integrato", "None: leave the built-in Wi-Fi alone")),
            ]
        else:
            choices = [
                ("itlwm", L("Tieni il Wi-Fi e il Bluetooth integrati", "Keep the built-in Wi-Fi and Bluetooth")),
                ("none", L("Nessuno: non toccare il Wi-Fi integrato", "None: leave the built-in Wi-Fi alone")),
            ]

        def chosen(key: str | None) -> None:
            if not key:
                self._stop("info", L("Preparazione annullata.", "Preparation cancelled."))
                return
            self._answers["wifi"] = key
            self._ask_dgpu()

        self.app.push_screen(ChoiceModal(
            "Wi-Fi / Bluetooth", choices,
            L("«Nessuno» serve se usi un'altra scheda o una chiavetta Wi-Fi. Se non sai, lascia la prima.",
              "\"None\" is for when you use another card or a Wi-Fi dongle. If unsure, keep the first.")), chosen)

    def _ask_dgpu(self) -> None:
        if not self._info.get("dgpu"):
            self._answers["dgpu"] = False
            self._ask_dual()
            return
        p = self._info["profile"]
        gpu, dgpu = escape(str(p.get("gpu_name") or "GPU 1")), escape(str(p.get("dgpu_name") or "GPU 2"))
        choices = [("yes", L(f"Usa {gpu} e spegni {dgpu} per macOS (consigliato)",
                             f"Use {gpu} and switch {dgpu} off for macOS (recommended)")),
                   ("no", L(f"Non spegnere {dgpu}: me ne occupo io", f"Do not switch {dgpu} off: I handle it"))]

        def chosen(key: str | None) -> None:
            if not key:
                self._stop("info", L("Preparazione annullata.", "Preparation cancelled."))
                return
            self._answers["dgpu"] = key == "yes"
            self._ask_dual()

        self.app.push_screen(ChoiceModal(
            L("Due schede video", "Two graphics cards"), choices,
            L("macOS non sa usare la seconda scheda video di questo computer: di solito si spegne, "
              "e lo schermo va collegato a quella supportata.",
              "macOS cannot use this computer's second graphics card: it is usually switched off, "
              "and the screen goes on the supported one.")), chosen)

    def _ask_dual(self) -> None:
        choices = [("none", L("No, solo macOS", "No, only macOS")), ("windows", L("Sì, Windows", "Yes, Windows")),
                   ("linux", L("Sì, Linux", "Yes, Linux")), ("both", L("Sì, Windows e Linux", "Yes, Windows and Linux"))]

        def chosen(key: str | None) -> None:
            if not key:
                self._stop("info", L("Preparazione annullata.", "Preparation cancelled."))
                return
            self._answers["dual"] = "" if key == "none" else key
            self._confirm()

        self.app.push_screen(ChoiceModal(
            L("Sullo stesso computer c'è anche Windows o Linux?", "Is Windows or Linux on the same computer too?"),
            choices, L("OpenCore li mostrerà nel suo menu di avvio (per Linux aggiungo OpenLinuxBoot).",
                       "OpenCore will show them in its boot menu (for Linux I add OpenLinuxBoot).")), chosen)

    def _confirm(self) -> None:
        version = escape(str(self._info["versions"][self._answers["version"]].get("name", "")))
        where = escape(hse.describe(self._target))
        day = hse.today()
        if self._kind == "efi":
            text = L(
                f"Preparo la EFI per [b]{version}[/b] e la scrivo su:\n  {where}\n"
                "nella cartella principale, come cartella [b]EFI[/b].\n"
                f"Se lì c'è già una cartella EFI la rinomino in [b]{hse.BACKUP_PREFIX}{day}[/b]: non la cancello.\n"
                "Non formatto e non tocco gli altri file. Servono Internet e qualche minuto.",
                f"I prepare the EFI for [b]{version}[/b] and write it to:\n  {where}\n"
                "in the main folder, as the [b]EFI[/b] folder.\n"
                f"If there is already an EFI folder I rename it to [b]{hse.BACKUP_PREFIX}{day}[/b]: I do not delete it.\n"
                "I do not format and I leave the other files alone. It needs the Internet and a few minutes.")
        else:
            text = L(
                f"Preparo la EFI per [b]{version}[/b] e la scrivo su:\n  {where}\n"
                f"in una cartella nuova, [b]{hse.FOLDER_PREFIX}{day}[/b].\n"
                "Non formatto e non tocco gli altri file. Servono Internet e qualche minuto.",
                f"I prepare the EFI for [b]{version}[/b] and write it to:\n  {where}\n"
                f"in a new folder, [b]{hse.FOLDER_PREFIX}{day}[/b].\n"
                "I do not format and I leave the other files alone. It needs the Internet and a few minutes.")

        def answer(yes: bool | None) -> None:
            if yes:
                self._log, self._pct, self._status = [], 0, ""
                self._say("wait", L("HackMate prepara la EFI: non togliere la chiavetta.",
                                    "HackMate is preparing the EFI: do not unplug the stick."))
                self._build()
            else:
                self._stop("info", L("Preparazione annullata.", "Preparation cancelled."))

        self.app.push_screen(ConfirmModal(L("Preparo la EFI?", "Prepare the EFI?"), text,
                                          L("Prepara", "Prepare")), answer)

    # -- prepara: il lavoro -----------------------------------------------------------------------
    def _event(self, method: str, data: dict) -> None:
        if method == "progress":
            try:
                self._pct = int(data.get("pct", self._pct))
            except (TypeError, ValueError):
                pass
            self._status = str(data.get("message") or self._status)
        elif method == "log":
            msg = str(data.get("message") or "").rstrip()
            if msg.strip():
                self._log = (self._log + [msg])[-8:]
        s = self.sym
        width = 30
        done = max(0, min(width, self._pct * width // 100))
        bar = escape(s.bar_on * done + s.bar_off * (width - done))
        text = f"{bar} {self._pct}%  {escape(self._status)}\n[{C_DIM}]" + "\n".join(escape(x) for x in self._log) + "[/]"
        self.app.call_from_thread(self.set_text, "#se-progress", text)

    @work(thread=True, exclusive=True, group="se-build")
    def _build(self) -> None:
        bridge = self._bridge
        if bridge is None:
            self.app.call_from_thread(self._stop, "warn", L("HackMate non è pronto: riprova.",
                                                            "HackMate is not ready: try again."))
            return
        built = hse.build(bridge, self._info, self._answers, self._event)
        self._close_bridge()
        if not built["ok"]:
            self.app.call_from_thread(self._stop, "warn", L(
                f"La EFI non è stata preparata: {built['error']}\nSulla chiavetta non ho scritto nulla. "
                "Controlla Internet e riprova.",
                f"The EFI was not prepared: {built['error']}\nI wrote nothing on the stick. "
                "Check the Internet and try again."))
            return
        self._event("progress", {"pct": 99, "message": L("Scrivo la EFI sulla chiavetta...",
                                                         "Writing the EFI to the stick...")})
        macos = str(self._info["versions"][self._answers["version"]].get("name", ""))
        fix = None
        if not hmlcorrezioni.spente():
            try:
                pc, rete = hmlcorrezioni.computer(), hmlcorrezioni.rete_aperta()
                fix = lambda oc: hmlcorrezioni.correggi_cartella(oc, pc, hs._version_key(macos), rete)  # noqa: E731
            except Exception as exc:  # noqa: BLE001 - le correzioni sono un aiuto in più
                hs.log(f"solo EFI, correzioni: {type(exc).__name__}: {exc}")
        res = hse.write_to(self._target, self._kind, built["efi"], macos, self._answers.get("wifi", "itlwm"), fix=fix)
        res["manual_ssdts"] = (built.get("result") or {}).get("needs_manual_ssdts") or []
        res["macos"] = macos
        self.app.call_from_thread(self._show_written, res)

    def _show_written(self, res: dict) -> None:
        s = self.sym
        b, a = escape(s.bullet), escape(s.arrow)
        self.set_text("#se-progress", "")
        self._busy(False)
        if not res.get("ok"):
            self._say("warn", escape(res.get("error") or L("Scrittura non riuscita.", "Writing failed.")))
            return
        part, dest, backup = escape(res["part"]), escape(res["dest"]), escape(res.get("backup") or "")
        kc = res.get("kext_check") or {}
        doc = res.get("doctor") or {}
        bad = (kc.get("checked") and kc.get("level") == "warn") or (doc.get("counts") or {}).get("critical")
        if bad:
            self._say("warn", L(f"[b]La EFI è scritta su {part}[/b], ma i controlli qui sotto segnalano un problema: "
                                "leggili prima di provarla.",
                                f"[b]The EFI is written to {part}[/b], but the checks below report a problem: "
                                "read them before trying it."))
        else:
            self._say("ok", L(f"[b]La EFI è pronta su {part}[/b], nella cartella {dest}.",
                              f"[b]The EFI is ready on {part}[/b], in the {dest} folder."))
        lines = [f"[b {C_ACC}]" + L("COSA HO FATTO", "WHAT I DID") + "[/]"]
        lines.append(f" {s.badge('ok')} " + L(
            f"EFI per {escape(res.get('macos', ''))}: OpenCore, config.plist, {len(res.get('kexts') or [])} driver "
            f"(kext), {res.get('acpi', 0)} tabelle ACPI. Niente Recovery.",
            f"EFI for {escape(res.get('macos', ''))}: OpenCore, config.plist, {len(res.get('kexts') or [])} drivers "
            f"(kexts), {res.get('acpi', 0)} ACPI tables. No Recovery."))
        if backup:
            lines.append(f" {s.badge('ok')} " + L(
                f"La EFI che c'era è al sicuro: l'ho rinominata [b]{backup}[/b], sulla stessa chiavetta.",
                f"The EFI that was there is safe: I renamed it [b]{backup}[/b], on the same stick."))
        ident = res.get("identity") or {}
        if ident.get("state") == "kept":
            lines.append(f" {s.badge('ok')} " + L(
                f"Ho tenuto il numero di serie della EFI di prima ({escape(ident.get('new_model', ''))}): per macOS "
                "resta lo stesso computer (iCloud e iMessage non cambiano).",
                f"I kept the serial number of the old EFI ({escape(ident.get('new_model', ''))}): for macOS it stays "
                "the same computer (iCloud and iMessage do not change)."))
        elif ident.get("state") == "different":
            lines.append(f" {s.badge('info')} " + L(
                f"La EFI di prima era per un altro modello di Mac ({escape(ident.get('old_model', ''))}, ora "
                f"{escape(ident.get('new_model', ''))}): il numero di serie è nuovo, iCloud e iMessage potrebbero "
                "chiederti di accedere di nuovo.",
                f"The old EFI was for another Mac model ({escape(ident.get('old_model', ''))}, now "
                f"{escape(ident.get('new_model', ''))}): the serial number is new, iCloud and iMessage may ask you "
                "to sign in again."))
        fixes = res.get("fixes") or {}
        if fixes.get("fatte"):
            model = str(fixes.get("scheda") or "")
            lines.append(f" {s.badge('ok')} " + L("Correzioni automatiche della guida:", "The guide's automatic fixes:"))
            lines += [f"     {b} {escape(hmlcorrezioni.descrivi(x, model))}" for x in fixes["fatte"]]
        if res.get("manual_ssdts"):
            lines.append(f" {s.badge('warn')} " + L(
                f"Tabelle ACPI da aggiungere a mano: {escape(', '.join(res['manual_ssdts']))} "
                "(vedi EFI/OC/ACPI/README_MANUAL_SSDTS.txt).",
                f"ACPI tables to add by hand: {escape(', '.join(res['manual_ssdts']))} "
                "(see EFI/OC/ACPI/README_MANUAL_SSDTS.txt)."))
        lines += ["", f"[b {C_ACC}]" + L("CONTROLLI SULLA EFI SCRITTA", "CHECKS ON THE WRITTEN EFI") + "[/]"]
        lines += self._kext_lines(kc, "nella EFI", "in the EFI")
        lines += self._doctor_lines(doc)
        lines.append("")
        if self._kind == "efi":
            lines += L([
                f"[b {C_ACC}]COME PROVARLA SENZA RISCHI[/]",
                "   1. Lascia la chiavetta inserita e riavvia. All'accensione apri il menu di avvio (F12, F11, F8",
                "      o Esc, dipende dalla marca) e scegli la voce [b]UEFI[/b] con il nome della chiavetta.",
                f"   2. Compare OpenCore {a} scegli il tuo disco con macOS. Il disco del computer non viene",
                "      toccato: se qualcosa non va, spegni, togli la chiavetta e il PC riparte come prima.",
                "   3. Prova tutto: video, Wi-Fi, audio, porte USB, sospensione e batteria.",
                "",
                f"[b {C_ACC}]SE VA TUTTO BENE: METTERLA NEL DISCO DEL COMPUTER[/]",
                f"   {b} Da macOS monta la partizione EFI del disco interno (per esempio con",
                "     [b]sudo diskutil mount disk0s1[/b]; il numero giusto lo dice [b]diskutil list[/b]).",
                f"   {b} Rinomina la sua cartella EFI in [b]EFI-vecchia[/b], poi copia lì la cartella EFI della chiavetta.",
                f"   {b} Tieni la chiavetta come scorta: se il disco non parte più, avvii da lì.",
                "",
                f"[b {C_ACC}]COME TORNARE INDIETRO[/]",
                (f"   {b} Sulla chiavetta: cancella la cartella EFI e rinomina [b]{backup}[/b] in [b]EFI[/b]."
                 if backup else f"   {b} Sulla chiavetta: basta cancellare la cartella EFI."),
                f"   {b} Sul disco interno: avvia dalla chiavetta, cancella la EFI nuova e rinomina [b]EFI-vecchia[/b] in [b]EFI[/b].",
            ], [
                f"[b {C_ACC}]HOW TO TRY IT SAFELY[/]",
                "   1. Leave the stick plugged in and restart. At power-on open the boot menu (F12, F11, F8",
                "      or Esc, depends on the brand) and pick the [b]UEFI[/b] entry with the name of the stick.",
                f"   2. OpenCore appears {a} pick your disk with macOS. The computer's disk is not",
                "      touched: if something is wrong, power off, unplug the stick and the PC boots as before.",
                "   3. Try everything: display, Wi-Fi, audio, USB ports, sleep and battery.",
                "",
                f"[b {C_ACC}]IF ALL IS WELL: PUT IT ON THE COMPUTER'S DISK[/]",
                f"   {b} From macOS mount the internal disk's EFI partition (for example with",
                "     [b]sudo diskutil mount disk0s1[/b]; [b]diskutil list[/b] tells the right number).",
                f"   {b} Rename its EFI folder to [b]EFI-old[/b], then copy the stick's EFI folder there.",
                f"   {b} Keep the stick as a spare: if the disk no longer boots, you boot from there.",
                "",
                f"[b {C_ACC}]HOW TO GO BACK[/]",
                (f"   {b} On the stick: delete the EFI folder and rename [b]{backup}[/b] to [b]EFI[/b]."
                 if backup else f"   {b} On the stick: just delete the EFI folder."),
                f"   {b} On the internal disk: boot from the stick, delete the new EFI and rename [b]EFI-old[/b] to [b]EFI[/b].",
            ])
        else:
            lines += L([
                f"[b {C_ACC}]COME USARLA[/]",
                f"   {b} La cartella [b]{dest}[/b] è una copia da portare dove serve: così com'è non si avvia.",
                f"   {b} Per provarla copia la cartella EFI nella cartella principale di una chiavetta FAT32 e",
                "     avvia da lì (menu di avvio del PC, voce UEFI): il disco del computer non viene toccato.",
                f"   {b} Se va tutto bene, da macOS copiala nella partizione EFI del disco interno, dopo aver",
                "     rinominato in [b]EFI-vecchia[/b] la EFI che c'è: è quella che rimetti per tornare indietro.",
            ], [
                f"[b {C_ACC}]HOW TO USE IT[/]",
                f"   {b} The [b]{dest}[/b] folder is a copy to take where it is needed: as it is, it does not boot.",
                f"   {b} To try it copy the EFI folder to the main folder of a FAT32 stick and boot from there",
                "     (the PC's boot menu, UEFI entry): the computer's disk is not touched.",
                f"   {b} If all is well, from macOS copy it to the internal disk's EFI partition, after renaming",
                "     the EFI already there to [b]EFI-old[/b]: that is the one you put back to go back.",
            ])
        lines += ["", f"[b {C_ACC}]" + L("DA SAPERE", "GOOD TO KNOW") + "[/]"]
        lines += L([
            f"   {b} La mappa delle porte USB (UTBMap) è quella automatica di HackMate: per una mappa precisa",
            "     usa USBToolBox da Windows (è in EFI/HackMate-Extras) e rifai la mappa.",
            f"   {b} La cartella EFI/HackMate-Extras contiene programmi da aprire in macOS (HeliPort, USBToolBox):",
            "     non serve copiarla nel disco interno, dove la partizione EFI spesso è piccola (100-200 MB).",
            f"   {b} Le tabelle ACPI (SSDT) sono fatte con SSDTTime sulle tabelle di questo computer: vanno bene",
            "     solo qui. Una EFI fatta su misura a mano può contenere correzioni che HackMate non conosce:",
            "     se la tua vecchia EFI aveva cose particolari, confronta i due config.plist prima di cambiare.",
        ], [
            f"   {b} The USB port map (UTBMap) is HackMate's automatic one: for a precise map use",
            "     USBToolBox from Windows (it is in EFI/HackMate-Extras) and redo the map.",
            f"   {b} The EFI/HackMate-Extras folder holds apps to open in macOS (HeliPort, USBToolBox): no need",
            "     to copy it to the internal disk, whose EFI partition is often small (100-200 MB).",
            f"   {b} The ACPI tables (SSDTs) are made by SSDTTime from this computer's tables: they only fit",
            "     here. A hand-tailored EFI may hold fixes HackMate does not know about: if your old EFI",
            "     had special things, compare the two config.plist files before switching.",
        ])
        self.set_text("#se-result", "\n".join(lines))

    # -- controlla una EFI esistente ---------------------------------------------------------------
    @work(thread=True, exclusive=True, group="se-list")
    def _list_check(self) -> None:
        targets = hse.check_targets()
        self.app.call_from_thread(self._ask_check, targets)

    def _ask_check(self, targets: list[dict]) -> None:
        if not targets:
            self._stop("warn", L("Non trovo partizioni FAT32 su nessun disco: non c'è una EFI da controllare.",
                                 "I cannot find FAT32 partitions on any disk: there is no EFI to check."))
            return
        self._say("info", L("Scegli la partizione da controllare.", "Choose the partition to check."))
        by_part = {t["part"]: t for t in targets}

        def chosen(key: str | None) -> None:
            if key not in by_part:
                self._stop("info", L("Nessuna partizione scelta.", "No partition chosen."))
                return
            self._say("wait", L("Controllo la EFI (in sola lettura)...", "Checking the EFI (read-only)..."))
            self.set_text("#se-result", "")
            self._check(key)

        self.app.push_screen(ChoiceModal(
            L("Quale EFI controllo?", "Which EFI do I check?"), [(t["part"], hse.describe(t)) for t in targets],
            L("Leggo soltanto: la partizione si apre in sola lettura e non scrivo niente, neanche sul disco interno.",
              "I only read: the partition is opened read-only and I write nothing, not even on the internal disk.")),
            chosen)

    @work(thread=True, exclusive=True, group="se-check")
    def _check(self, part: str) -> None:
        res = hse.check_existing(part)
        self.app.call_from_thread(self._show_check, res)

    def _show_check(self, res: dict) -> None:
        s = self.sym
        self._busy(False)
        part = escape(res.get("part", ""))
        ro = L(f"Non ho scritto nulla su {part}.", f"I wrote nothing on {part}.")
        if not res.get("ok"):
            self._say("warn" if not res.get("efi") else "info", escape(res.get("error") or "") + "\n" + ro)
            other = res.get("other") or []
            self.set_text("#se-result", (L("Nella cartella EFI ci sono: ", "The EFI folder holds: ")
                                         + escape(", ".join(other))) if other else "")
            return
        kc = res.get("kext_check") or {}
        doc = res.get("doctor") or {}
        c = doc.get("counts") or {}
        if c.get("critical"):
            self._say("block", L(f"[b]La EFI di {part} ha problemi[/b] che secondo HackMate ne impediscono l'avvio.",
                                 f"[b]The EFI on {part} has problems[/b] that, according to HackMate, stop it booting."))
        elif c.get("warn") or (kc.get("checked") and kc.get("level") == "warn"):
            self._say("warn", L(f"[b]La EFI di {part} c'è[/b], con qualche avviso: leggi qui sotto.",
                                f"[b]The EFI on {part} is there[/b], with some warnings: read below."))
        else:
            self._say("ok", L(f"[b]La EFI di {part} sembra in ordine.[/b]", f"[b]The EFI on {part} looks fine.[/b]"))
        lines = [f"[b {C_ACC}]" + L("CONTROLLO DELLA EFI", "EFI CHECK") + "[/]"]
        model = escape(res.get("model") or "")
        lines.append(f" {s.badge('info')} " + L(
            f"OpenCore in {escape(res.get('efi', ''))}" + (f", configurata come {model}." if model else "."),
            f"OpenCore in {escape(res.get('efi', ''))}" + (f", set up as {model}." if model else ".")))
        if res.get("other"):
            lines.append(f" {s.badge('info')} " + L("Nella stessa cartella EFI: ", "In the same EFI folder: ")
                         + escape(", ".join(res["other"])))
        lines += self._kext_lines(kc, "nella EFI", "in the EFI")
        lines += self._doctor_lines(doc)
        lines += ["", f" {s.badge('ok')} {ro}"]
        if c.get("critical") or c.get("warn") or (kc.get("checked") and kc.get("level") == "warn"):
            lines.append("   " + L("Per una EFI nuova per questo computer usa «Prepara la EFI»: quella di prima resta, "
                                   "rinominata.",
                                   "For a new EFI for this computer use \"Prepare the EFI\": the old one stays, renamed."))
        self.set_text("#se-result", "\n".join(lines))


# --------------------------------------------------------------------------
# Passo 1 — Benvenuto
# --------------------------------------------------------------------------

class WelcomeScreen(StepScreen):
    INDEX = 0

    def heading(self) -> str:
        return L("Prepariamo la chiavetta per installare macOS su questo computer",
                 "Let's prepare the USB stick to install macOS on this computer")

    def body(self) -> ComposeResult:
        yield Static(
            L("Ti guido un passo alla volta. Alla fine avrai una chiavetta USB avviabile con "
              "OpenCore e l'installazione di macOS, fatta su misura per questo computer.",
              "I will guide you one step at a time. At the end you will have a bootable USB stick with "
              "OpenCore and the macOS installer, tailored to this computer."),
            classes="lead",
        )
        yield Static(L("COSA TI SERVE", "WHAT YOU NEED"), classes="section")
        yield Static(f"{self.sym.badge('wait')} " + L("Controllo Internet...", "Checking the Internet..."),
                     id="req-net", classes="req")
        yield Static(f"{self.sym.badge('wait')} " + L("Cerco le chiavette USB...", "Looking for USB sticks..."),
                     id="req-usb", classes="req")
        yield Static("", id="req-power", classes="req hidden")
        yield Static(
            f"{self.sym.badge('info')} "
            + L("Circa 20-40 minuti: quasi tutto il tempo è il download di macOS (circa 700 MB).",
                "About 20-40 minutes: nearly all of it is the macOS download (about 700 MB)."),
            classes="req",
        )
        yield Static(L("COSA SUCCEDE ADESSO", "WHAT HAPPENS NOW"), classes="section")
        a = escape(self.sym.arrow)
        yield Static(L(
            f" 1  Internet        {a} controllo la connessione (cavo o Wi-Fi)\n"
            f" 2  Il tuo computer {a} riconosco l'hardware e ti dico quale macOS può installare\n"
            f" 3  Chiavetta       {a} scegli quale chiavetta USB preparare\n"
            f" 4  HackMate        {a} scarica macOS e OpenCore e li scrive sulla chiavetta\n"
            f" 5  Fine            {a} ti spiego come avviare l'installazione di macOS",
            f" 1  Internet        {a} I check the connection (cable or Wi-Fi)\n"
            f" 2  Your computer   {a} I identify the hardware and tell you which macOS it can run\n"
            f" 3  USB stick       {a} you choose which USB stick to prepare\n"
            f" 4  HackMate        {a} downloads macOS and OpenCore, then writes the stick\n"
            f" 5  Done            {a} I explain how to start the macOS installation",
        ))
        yield Static(
            L("Il disco interno del computer non viene toccato: si scrive solo sulla chiavetta che scegli tu.\n"
              "Fino a macOS Tahoe (26) si usa HackMate; per macOS 27 c'è la strada sperimentale con Stambha: "
              "la scegli al passo 2.",
              "The computer's internal disk is not touched: only the stick you choose is written.\n"
              "Up to macOS Tahoe (26) HackMate is used; for macOS 27 there is the experimental Stambha route: "
              "you choose it at step 2."),
            classes="note",
        )

    def actions(self) -> ComposeResult:
        yield Button(L("Inizia", "Start") + f" {self.sym.arrow}", id="primary", variant="primary")
        yield Button(self._keyboard_label(), id="kbd")
        yield Button(L("Lingua", "Language") + f": {lang_name()}", id="lang")
        if not self.app.text_mode:  # type: ignore[attr-defined]
            # A 80 colonne quattro pulsanti non ci stanno: il menu resta su F9,
            # come ricorda l'ultima riga dello schermo.
            yield Button("Menu (F9)", id="menu")

    def on_mount(self) -> None:
        super().on_mount()
        self._label_keyboard()
        self.refresh_requirements()
        self.set_interval(2.5, self.refresh_requirements)
        self.look_for_full_stick()

    @work(thread=True, exclusive=True, group="full-stick")
    def look_for_full_stick(self) -> None:
        """Sulla «chiavetta completa» c'è già macOS 27: la prima volta si va dritti all'installazione."""
        flag = hs.RUN / "chiavetta-completa-vista"
        if flag.exists() or not hana.stick_copy_part():
            return
        hs.write(flag, "1")
        self.app.call_from_thread(self.app.push_screen, AnathemaScreen())

    def _label_keyboard(self) -> None:
        btn = self.query_one("#kbd", Button)
        btn.label = self._keyboard_label()
        btn.refresh(layout=True)        # la larghezza segue la nuova etichetta

    def _keyboard_label(self) -> str:
        return L("Tastiera", "Keyboard") + f": {self.app.keymap_label()}"  # type: ignore[attr-defined]

    @work(thread=True, exclusive=True, group="req")
    def refresh_requirements(self) -> None:
        ifs = hs.interfaces()
        disks = hs.usb_disks()
        power = hs.on_battery()
        mode = hs.live_mode()
        self.app.call_from_thread(self._show_requirements, ifs, disks, power, mode)

    def _show_requirements(self, ifs: list, disks: list, power: dict, mode: str) -> None:
        s = self.sym
        wired = [i for i in ifs if not i["wifi"]]
        wifi = [i for i in ifs if i["wifi"]]
        if any(i["ip"] for i in ifs):
            via = "Wi-Fi" if any(i["ip"] and i["wifi"] for i in ifs) and not any(
                i["ip"] and not i["wifi"] for i in ifs) else L("cavo", "cable")
            net = f"{s.badge('ok')} " + L(
                f"Internet: collegato alla rete ({via}). Lo verifico al prossimo passo.",
                f"Internet: connected to the network ({via}). I will verify it at the next step.")
        elif any(i["carrier"] for i in wired):
            net = f"{s.badge('wait')} " + L("Internet: cavo collegato, attendo l'indirizzo dal router...",
                                            "Internet: cable plugged in, waiting for an address from the router...")
        elif wifi:
            net = f"{s.badge('todo')} " + L(
                "Internet: nessun cavo collegato. Va bene anche il Wi-Fi: lo configuriamo al prossimo passo.",
                "Internet: no cable plugged in. Wi-Fi is fine too: we set it up at the next step.")
        elif wired:
            net = f"{s.badge('warn')} " + L(
                "Internet: collega un cavo di rete al router (nessuna scheda Wi-Fi riconosciuta).",
                "Internet: plug a network cable into the router (no Wi-Fi adapter detected).")
        else:
            net = f"{s.badge('warn')} " + L(
                "Internet: nessuna scheda di rete riconosciuta. Al prossimo passo ti spiego le alternative.",
                "Internet: no network adapter detected. At the next step I explain the alternatives.")
        self.set_text("#req-net", net)

        others = [d for d in disks if not d["boot"] and d.get("usb", True)]     # le schede SD interne no
        boot_is_usb = any(d["boot"] for d in disks)
        if others:
            d = others[0]
            more = len(others) - 1
            extra = "" if more == 0 else L(" (e un'altra)", " (and one more)") if more == 1 else L(
                f" (e altre {more})", f" (and {more} more)")
            model, size = escape(d["model"]), hs.human_size(d["size"])
            usb = f"{s.badge('ok')} " + L(
                f"Chiavetta da preparare: trovata «{model}», {size}{extra}. "
                "[b]Verrà cancellata[/b]: la scegli al passo 3.",
                f'USB stick to prepare: found "{model}", {size}{extra}. '
                "[b]It will be erased[/b]: you choose it at step 3.")
        elif boot_is_usb and mode == "ram":
            usb = f"{s.badge('todo')} " + L(
                "Una chiavetta USB da 4 GB o più, che [b]verrà cancellata[/b].\n"
                "     Puoi inserirne una seconda (consigliato) oppure riusare quella da cui hai avviato:\n"
                "     HackMate-Live ormai è in memoria e non ne ha più bisogno.",
                "A USB stick of 4 GB or more, which [b]will be erased[/b].\n"
                "     You can plug in a second one (recommended) or reuse the one you booted from:\n"
                "     HackMate-Live is now in memory and no longer needs it.")
        elif boot_is_usb:
            usb = f"{s.badge('warn')} " + L(
                "Serve una [b]seconda[/b] chiavetta USB da 4 GB o più, che verrà cancellata.\n"
                "     Quella da cui hai avviato è in uso e deve restare inserita. Inserisci l'altra adesso.",
                "You need a [b]second[/b] USB stick of 4 GB or more, which will be erased.\n"
                "     The one you booted from is in use and must stay plugged in. Plug in the other one now.")
        else:
            usb = f"{s.badge('todo')} " + L(
                "Una chiavetta USB da 4 GB o più, che [b]verrà cancellata[/b]. Inseriscila adesso.",
                "A USB stick of 4 GB or more, which [b]will be erased[/b]. Plug it in now.")
        self.set_text("#req-usb", usb)

        try:
            row = self.query_one("#req-power", Static)
        except NoMatches:
            return
        if power["laptop"] and power["ac"] is False:
            pct = ""
            if power["percent"] is not None:
                pct = L(f" (batteria al {power['percent']}%)", f" (battery at {power['percent']}%)")
            row.update(f"{s.badge('warn')} " + L(
                f"Collega l'alimentatore{pct}: se il portatile si spegne a metà lavoro, la chiavetta resta incompleta.",
                f"Plug in the charger{pct}: if the laptop turns off halfway, the stick is left incomplete."))
            row.remove_class("hidden")
        else:
            row.add_class("hidden")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "primary":
            self.goto(1)
        elif event.button.id == "kbd":
            self.app.action_keyboard()  # type: ignore[attr-defined]
        elif event.button.id == "lang":
            self.app.action_language()  # type: ignore[attr-defined]
        elif event.button.id == "menu":
            self.app.action_menu()  # type: ignore[attr-defined]


# --------------------------------------------------------------------------
# Passo 2 — Internet
# --------------------------------------------------------------------------

class NetScreen(StepScreen):
    INDEX = 1

    def heading(self) -> str:
        return L("Internet: serve per scaricare macOS e OpenCore",
                 "Internet: needed to download macOS and OpenCore")

    def __init__(self) -> None:
        super().__init__()
        self._ok = False
        self._busy = False          # collegamento Wi-Fi in corso
        self._scanned = False
        self._nets: list[dict] = []
        self._wifi_iface = ""

    def body(self) -> ComposeResult:
        yield Static(f"{self.sym.badge('wait')} " + L("Controllo la connessione...", "Checking the connection..."),
                     id="net-status", classes="banner")
        yield Static("", id="net-help")
        with Vertical(id="wifi-box", classes="hidden"):
            yield Static(L("RETI WI-FI", "WI-FI NETWORKS"), classes="section")
            yield Static("", id="wifi-msg")
            yield OptionList(id="wifi-list")

    def actions(self) -> ComposeResult:
        yield Button(f"{self.sym.back} " + L("Indietro", "Back"), id="back")
        yield Button(L("Cerca reti Wi-Fi", "Scan for Wi-Fi"), id="scan", classes="hidden")
        yield Button(L("Avanti", "Next") + f" {self.sym.arrow}", id="primary", variant="primary", disabled=True)
        yield Button(L("Salta", "Skip"), id="skip")
        yield Button(L("Assistenza", "Assistance"), id="assist", classes="hidden")

    def on_mount(self) -> None:
        self.query_one("#back", Button).focus()
        self.check()
        self.set_interval(4, self._tick)

    def _tick(self) -> None:
        if not self._ok and not self._busy:
            self.check()

    @work(thread=True, exclusive=True, group="netcheck")
    def check(self) -> None:
        res = hs.check_internet()
        ifs = hs.interfaces()
        rf = hs.rfkill_state()
        self.app.call_from_thread(self._show, res, ifs, rf)

    def _show(self, res: dict, ifs: list, rf: dict) -> None:
        s = self.sym
        try:
            banner = self.query_one("#net-status", Static)
        except NoMatches:
            return
        wifi = [i for i in ifs if i["wifi"]]
        wired = [i for i in ifs if not i["wifi"]]
        self._wifi_iface = wifi[0]["name"] if wifi else ""
        banner.remove_class("ok", "warn", "block")
        if res["ok"]:
            self._ok = True
            active = next((i for i in ifs if i["ip"]), None)
            via = "Wi-Fi" if active and active["wifi"] else L("cavo di rete", "network cable")
            lines = [f"{s.badge('ok')} " + L(f"[b]Internet funziona[/b] ({via}). Puoi andare avanti.",
                                             f"[b]The Internet works[/b] ({via}). You can go on.")]
            if res["clock_fixed"]:
                lines.append(f"{s.badge('info')} " + L(
                    "L'orologio del computer era sbagliato: l'ho corretto "
                    "(succede quando la batteria della scheda madre è scarica).",
                    "The computer's clock was wrong: I fixed it "
                    "(it happens when the motherboard battery is flat)."))
            if not res["apple"]:
                lines.append(f"{s.badge('warn')} " + L(
                    "I server Apple non rispondono in questo momento: se il download "
                    "di macOS non parte, riprova tra qualche minuto.",
                    "Apple's servers are not answering right now: if the macOS download "
                    "does not start, try again in a few minutes."))
            banner.update("\n".join(lines))
            banner.add_class("ok")
            self.set_text("#net-help", "")
            primary = self.query_one("#primary", Button)
            was_disabled = primary.disabled
            primary.disabled = False
            self.query_one("#skip", Button).add_class("hidden")
            self.query_one("#assist", Button).remove_class("hidden")
            if was_disabled and not isinstance(self.app.screen, ModalScreen):
                primary.focus()
            return

        self._ok = False
        self.query_one("#primary", Button).disabled = True
        waiting = res["stage"] == "noip"
        banner.update(f"{s.badge('wait' if waiting else 'warn')} [b]"
                      + L("Non sei ancora collegato a Internet", "You are not connected to the Internet yet")
                      + f"[/b]\n{escape(res['message'])}")
        banner.add_class("warn")

        b = escape(s.bullet)
        tips = []
        if res["stage"] in ("nolink", "noip"):
            if wired:
                tips.append(f"{b} " + L(
                    "[b]Cavo (la via più semplice):[/b] collega un cavo di rete dal computer al router. "
                    "Si attiva da solo in pochi secondi.",
                    "[b]Cable (the easiest way):[/b] plug a network cable from the computer into the router. "
                    "It comes up by itself within seconds."))
            if wifi and rf["hard"]:
                tips.append(f"{b} " + L(
                    "[b]Wi-Fi spento:[/b] la scheda è disattivata da un interruttore o da un tasto "
                    "(Fn + tasto con l'antenna). Riattivala e attendi.",
                    "[b]Wi-Fi off:[/b] the adapter is turned off by a switch or a key "
                    "(Fn + the key with the antenna). Turn it back on and wait."))
            elif wifi:
                tips.append(f"{b} " + L(
                    "[b]Wi-Fi:[/b] scegli la tua rete dall'elenco qui sotto e scrivi la password.",
                    "[b]Wi-Fi:[/b] pick your network from the list below and type the password."))
            else:
                tips.append(f"{b} " + L(
                    "[b]Wi-Fi:[/b] nessuna scheda Wi-Fi riconosciuta (alcune schede Broadcom e Realtek "
                    "non hanno driver liberi).",
                    "[b]Wi-Fi:[/b] no Wi-Fi adapter detected (some Broadcom and Realtek adapters "
                    "have no free drivers)."))
            tips.append(f"{b} " + L(
                "[b]Telefono Android:[/b] collegalo con il cavo USB e attiva "
                "Impostazioni > Hotspot e tethering > Tethering USB.",
                "[b]Android phone:[/b] connect it with the USB cable and turn on "
                "Settings > Hotspot & tethering > USB tethering."))
        tips.append(f"[{C_DIM}]" + L(
            "Ricontrollo da solo ogni pochi secondi: appena Internet funziona potrai andare avanti.",
            "I check again every few seconds: as soon as the Internet works you can go on.") + "[/]")
        self.set_text("#net-help", "\n".join(tips))

        box = self.query_one("#wifi-box")
        scan_btn = self.query_one("#scan", Button)
        if wifi and not rf["hard"]:
            box.remove_class("hidden")
            scan_btn.remove_class("hidden")
            if not self._scanned and not any(i["carrier"] for i in wired):
                self.scan()
        else:
            box.add_class("hidden")
            scan_btn.add_class("hidden")

    # -- Wi-Fi ---------------------------------------------------------------

    @work(thread=True, exclusive=True, group="wifi")
    def scan(self) -> None:
        iface = self._wifi_iface
        if not iface:
            return
        self._scanned = True
        self.app.call_from_thread(self.set_text, "#wifi-msg", f"{self.sym.badge('wait')} " + L("Cerco le reti Wi-Fi...", "Scanning for Wi-Fi networks..."))
        nets = hs.wifi_scan(iface)
        self.app.call_from_thread(self._show_nets, nets)

    def _bars(self, dbm: int) -> str:
        n = hs.signal_bars(dbm)
        return self.sym.bar_on * n + self.sym.bar_off * (4 - n)

    def _show_nets(self, nets: list[dict]) -> None:
        try:
            lst = self.query_one("#wifi-list", OptionList)
        except NoMatches:
            return
        self._nets = nets
        lst.clear_options()
        kinds = {"open": L("aperta", "open"), "psk": L("con password", "password"),
                 "sae": L("con password (WPA3)", "password (WPA3)"), "wep": L("con password (WEP)", "password (WEP)"),
                 "eap": L("aziendale - non supportata", "enterprise - not supported"),
                 "owe": L("aperta cifrata", "open, encrypted")}
        for i, n in enumerate(nets[:30]):
            band = "5 GHz" if n["freq"] > 4000 else L("2,4 GHz", "2.4 GHz")
            lst.add_option(Option(
                f"{escape(self._bars(n['signal']))}  {escape(n['ssid'])}  "
                f"[{C_DIM}]{kinds.get(n['security'], '')}, {band}[/]", id=f"net{i}"))
        if nets:
            self.set_text("#wifi-msg", L("Scegli la tua rete con le frecce e premi Invio.",
                                         "Pick your network with the arrow keys and press Enter."))
            if not self._ok and not isinstance(self.app.screen, ModalScreen):
                lst.highlighted = 0
                lst.focus()
        else:
            self.set_text("#wifi-msg", f"{self.sym.badge('warn')} " + L(
                "Nessuna rete trovata. Avvicinati al router e premi «Cerca reti Wi-Fi».",
                'No network found. Move closer to the router and press "Scan for Wi-Fi".'))

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        if event.option_list.id != "wifi-list" or self._busy:
            return
        try:
            net = self._nets[int((event.option.id or "net0")[3:])]
        except (ValueError, IndexError):
            return
        if net["security"] in ("psk", "sae", "wep"):
            def got(password: str | None) -> None:
                if password:
                    self.connect(net, password)
            self.app.push_screen(WifiPasswordModal(net["ssid"], self.app.keymap_label()), got)  # type: ignore[attr-defined]
        else:
            self.connect(net, "")

    @work(thread=True, exclusive=True, group="wifi")
    def connect(self, net: dict, password: str) -> None:
        self._busy = True
        s = self.sym
        self.app.call_from_thread(
            self.set_text, "#wifi-msg",
            f"{s.badge('wait')} " + L(f"Mi collego a «{escape(net['ssid'])}»... (fino a 30 secondi)",
                                      f'Connecting to "{escape(net["ssid"])}"... (up to 30 seconds)'))
        try:
            ok, msg = hs.wifi_connect(self._wifi_iface, net["ssid"], password, net["security"])
        finally:
            self._busy = False
        self.app.call_from_thread(self.set_text, "#wifi-msg", f"{s.badge('ok' if ok else 'bad')} {escape(msg)}")
        if ok:
            self.app.call_from_thread(self.check)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id
        if bid == "back":
            self.goto(0)
        elif bid == "scan":
            self.scan()
        elif bid == "assist":
            self.app.push_screen(AssistScreen())
        elif bid == "primary":
            self.goto(2)
        elif bid == "skip":
            def answer(yes: bool | None) -> None:
                if yes:
                    self.goto(2)
            self.app.push_screen(ConfirmModal(
                L("Continuare senza Internet?", "Continue without the Internet?"),
                L("Senza Internet HackMate non può scaricare macOS né OpenCore: la chiavetta non verrà creata.\n"
                  "Ha senso continuare solo per dare un'occhiata al riconoscimento del computer.",
                  "Without the Internet HackMate cannot download macOS or OpenCore: the stick will not be made.\n"
                  "Going on only makes sense to have a look at what is detected on this computer."),
                L("Continua comunque", "Continue anyway"), L("Resto qui", "Stay here")), answer)


# --------------------------------------------------------------------------
# Passo 3 — Il tuo computer
# --------------------------------------------------------------------------

LEVEL_ORDER = {"block": 0, "warn": 1, "info": 2, "ok": 3}


class HwScreen(StepScreen):
    INDEX = 2

    def heading(self) -> str:
        return L("Il tuo computer: cosa ho riconosciuto",
                 "Your computer: what I detected")

    def body(self) -> ComposeResult:
        yield LoadingIndicator(id="hw-wait")
        yield Static(L("Sto esaminando il computer componente per componente (10-30 secondi)...",
                       "Examining the computer one component at a time (10-30 seconds)..."), id="hw-status")
        yield Static("", id="hw-verdict", classes="banner hidden")
        yield Vertical(id="hw-summary", classes="card hidden")
        yield Vertical(id="hw-checks", classes="hidden")
        yield Vertical(id="hw-macos", classes="hidden")
        yield Static("", id="hw-corr", classes="note hidden")
        yield Vertical(id="hw-stambha", classes="hidden")

    def actions(self) -> ComposeResult:
        yield Button(f"{self.sym.back} " + L("Indietro", "Back"), id="back")
        yield Button(L("Ripeti", "Run again"), id="again", disabled=True)
        yield Button(L("Avanti", "Next") + f" {self.sym.arrow}", id="primary", variant="primary", disabled=True)

    def on_mount(self) -> None:
        self.query_one("#back", Button).focus()
        cached = hs.cached_hardware()
        if cached:
            self._show(cached)
        else:
            self.probe()

    @work(thread=True, exclusive=True, group="hw")
    def probe(self) -> None:
        doc = hs.probe_hardware()
        self.app.call_from_thread(self._show, doc)

    def _show(self, doc: dict) -> None:
        s = self.sym
        try:
            self.query_one("#hw-wait").add_class("hidden")
            verdict = self.query_one("#hw-verdict", Static)
        except NoMatches:
            return
        self.set_text("#hw-status", "")
        self.query_one("#hw-status").add_class("hidden")
        verdict.remove_class("hidden", "ok", "warn", "block")
        self.query_one("#again", Button).disabled = False
        primary = self.query_one("#primary", Button)
        primary.disabled = False

        if doc.get("error"):
            verdict.update(f"{s.badge('warn')} [b]{escape(doc['error'])}[/b]\n" + L(
                "Puoi andare avanti lo stesso: HackMate farà il proprio riconoscimento.",
                "You can go on anyway: HackMate will run its own detection."))
            verdict.add_class("warn")
            primary.focus()
            return

        checks = sorted(doc.get("checks") or [], key=lambda c: LEVEL_ORDER.get(c.get("level"), 9))
        worst = doc.get("worst_level") or "ok"
        blocks = [c for c in checks if c.get("level") == "block"]
        warns = [c for c in checks if c.get("level") == "warn"]
        if worst == "block":
            verdict.update(f"{s.badge('block')} " + L(
                "[b]C'è un ostacolo serio[/b]: con questa configurazione macOS "
                "molto probabilmente non si avvia. Leggi qui sotto cosa fare.",
                "[b]There is a serious obstacle[/b]: with this configuration macOS "
                "will most likely not boot. Read below what to do."))
            verdict.add_class("block")
            primary.label = L("Continua comunque", "Continue anyway") + f" {s.arrow}"
        elif worst == "warn":
            n = len(warns)
            verdict.update(f"{s.badge('warn')} " + L(
                f"[b]Si può fare[/b], con {n} {'punto' if n == 1 else 'punti'} da sistemare o da sapere: "
                "leggi gli avvisi qui sotto.",
                f"[b]It can be done[/b], with {n} {'point' if n == 1 else 'points'} to fix or to know about: "
                "read the notices below."))
            verdict.add_class("warn")
        else:
            verdict.update(f"{s.badge('ok')} " + L(
                "[b]Questo computer sembra adatto.[/b] Nessun problema rilevato.",
                "[b]This computer looks suitable.[/b] No problems found."))
            verdict.add_class("ok")

        rows = doc.get("summary") or []
        if rows:
            summary = self.query_one("#hw-summary", Vertical)
            summary.mount(*[
                Horizontal(Static(escape(str(label)), classes="k"), Static(escape(str(value)), classes="v"),
                           classes="row")
                for label, value in rows])
            summary.remove_class("hidden")

        widgets: list[Static] = []
        shown = [c for c in checks if c.get("level") in ("block", "warn", "info")]
        if shown:
            widgets.append(Static(L("DA SAPERE", "GOOD TO KNOW"), classes="section"))
        for c in shown:
            widgets.append(Static(f"{s.badge(c['level'])} [b]{escape(str(c.get('title', '')))}[/b]", classes="check"))
            if c.get("detail"):
                widgets.append(Static(escape(str(c["detail"])), classes="indent"))
            if c.get("fix"):
                widgets.append(Static(f"[{C_ACC}]" + L("Cosa fare:", "What to do:") + f"[/] {escape(str(c['fix']))}", classes="indent"))
        oks = [c for c in checks if c.get("level") == "ok"]
        if oks:
            widgets.append(Static(L("A POSTO", "ALL GOOD"), classes="section"))
            widgets += [Static(f"{s.badge('ok')} {escape(str(c.get('title', '')))}", classes="check") for c in oks]
        if widgets:
            box = self.query_one("#hw-checks", Vertical)
            box.mount(*widgets)
            box.remove_class("hidden")

        advice = doc.get("macos")
        if isinstance(advice, dict) and advice.get("status"):
            box = self.query_one("#hw-macos", Vertical)
            box.mount(*self._macos_widgets(advice))
            box.remove_class("hidden")

        corr = doc.get("corrections") or []
        note = self.query_one("#hw-corr", Static)
        if corr:
            fields = ", ".join(sorted({str(c.get("field", "")) for c in corr})[:8])
            note.update(L(
                f"Riconoscimento di precisione: ho letto i dati direttamente dall'hardware e corretto {len(corr)} "
                f"{'dettaglio' if len(corr) == 1 else 'dettagli'} che il riconoscimento standard di HackMate "
                f"sbaglia ({escape(fields)}). HackMate userà i dati corretti.\n"
                "Il rapporto completo verrà salvato anche sulla chiavetta, a fine lavoro.",
                f"Precision detection: I read the data straight from the hardware and corrected {len(corr)} "
                f"{'detail' if len(corr) == 1 else 'details'} that HackMate's standard detection gets wrong "
                f"({escape(fields)}). HackMate will use the corrected data.\n"
                "The full report will also be saved on the stick when the work is done."))
        else:
            note.update(L("Riconoscimento di precisione: i dati letti direttamente dall'hardware coincidono con "
                          "quelli di HackMate. Nessuna correzione necessaria.",
                          "Precision detection: the data read straight from the hardware match "
                          "HackMate's. No correction needed."))
        note.remove_class("hidden")
        stambha = doc.get("stambha")
        if isinstance(stambha, dict) and stambha.get("verdict"):
            box = self.query_one("#hw-stambha", Vertical)
            box.mount(*self._stambha_widgets(stambha))
            box.remove_class("hidden")
        if not blocks:
            primary.focus()

    def _macos_widgets(self, advice: dict) -> list[Static]:
        """Quale versione di macOS scegliere in HackMate per questo computer."""
        s = self.sym
        b = escape(s.bullet)
        status = advice.get("status")
        name = escape(str((advice.get("recommended") or {}).get("name") or ""))
        available = advice.get("available") or []
        reasons = advice.get("reasons") or []
        widgets = [Static(L("QUALE MACOS SCEGLIERE (FINO A TAHOE 26, CON HACKMATE)",
                            "WHICH MACOS TO PICK (UP TO TAHOE 26, WITH HACKMATE)"), classes="section")]
        if status == "ok" and name:
            widgets.append(Static(f"{s.badge('ok')} " + L(
                f"Consigliato per questo computer: [b]{name}[/b]",
                f"Recommended for this computer: [b]{name}[/b]"), classes="check"))
            if reasons:
                widgets.append(Static(L(
                    "È la versione più recente che non toglie nulla a ciò che ho riconosciuto: con le "
                    "successive qualcosa in più smette di funzionare.",
                    "It is the newest version that takes nothing away from what I detected: with later "
                    "ones something more stops working."), classes="indent"))
            else:
                widgets.append(Static(L(
                    "È anche la più recente che esista per i PC: per questo hardware non conosco limiti che "
                    "consiglino una versione precedente.",
                    "It is also the newest one that exists for PCs: for this hardware I know of no limit "
                    "that calls for an earlier version."), classes="indent"))
        elif status == "compromise" and name:
            widgets.append(Static(f"{s.badge('warn')} " + L(
                f"La più adatta tra quelle che HackMate propone: [b]{name}[/b]",
                f"The best fit among those HackMate offers: [b]{name}[/b]"), classes="check"))
            widgets.append(Static(L(
                "Nessuna delle versioni proposte evita tutti i limiti elencati qui sotto.",
                "None of the versions on offer avoids all the limits listed below."), classes="indent"))
        elif status == "blocked":
            widgets.append(Static(f"{s.badge('info')} " + L(
                "Nessun consiglio finché restano gli ostacoli segnalati qui sopra.",
                "No recommendation while the obstacles reported above remain."), classes="check"))
            return widgets
        else:
            widgets.append(Static(f"{s.badge('info')} " + L(
                "HackMate non propone alcuna versione per questo hardware.",
                "HackMate offers no version for this hardware."), classes="check"))
        if reasons:
            widgets.append(Static(L("[b]Perché non una più recente:[/b]", "[b]Why not a newer one:[/b]"),
                                  classes="indent"))
        for r in reasons:
            widgets.append(Static(f"{b} {escape(str(r.get('title', '')))}", classes="indent"))
            if r.get("detail"):
                widgets.append(Static(f"  {escape(str(r['detail']))}", classes="indent"))
        if len(available) > 1 and name:
            oldest, newest = (escape(str(available[i].get("name", ""))) for i in (-1, 0))
            more = ""
            if status == "ok" and advice.get("position", 1) > 1:
                more = L(" Quelle più recenti della consigliata si possono installare, con i limiti scritti "
                         "qui sopra.",
                         " Those newer than the recommended one can be installed, with the limits written "
                         "above.")
            widgets.append(Static(L(
                f"HackMate ti farà scegliere tra {len(available)} versioni, da {oldest} a {newest}.{more} "
                "Al momento della scelta ti ricordo quale riga prendere.",
                f"HackMate will let you choose among {len(available)} versions, from {oldest} to {newest}.{more} "
                "When it is time to choose I remind you which row to take."), classes="indent"))
        for n in advice.get("notes") or []:
            widgets.append(Static(f"{s.badge('info')} [b]{escape(str(n.get('title', '')))}[/b]", classes="check"))
            if n.get("detail"):
                widgets.append(Static(escape(str(n["detail"])), classes="indent"))
        return widgets

    def _stambha_widgets(self, st: dict) -> list[Static]:
        """La seconda strada: macOS 27 con Stambha, con i suoi requisiti."""
        s = self.sym
        verdict = st.get("verdict")
        todo = st.get("todo") or 0
        if verdict == "ok":
            badge, text = "ok", L("[b]Questo computer ha i requisiti di Stambha.[/b]",
                                  "[b]This computer meets Stambha's requirements.[/b]")
        elif verdict == "experimental":
            badge, text = "warn", L(
                "[b]Si può provare[/b], ma solo con una scheda video che Stambha chiama sperimentale.",
                "[b]You can try[/b], but only on graphics that Stambha calls experimental.")
        elif verdict == "no":
            badge, text = "block", L("[b]Questo computer non ha i requisiti di Stambha.[/b]",
                                     "[b]This computer does not meet Stambha's requirements.[/b]")
        else:
            badge, text = "info", L("Non ho potuto verificare i requisiti di Stambha.",
                                    "I could not check Stambha's requirements.")
        if todo and verdict in ("ok", "experimental"):
            text += " " + L(f"Prima {'va sistemato 1 punto' if todo == 1 else f'vanno sistemati {todo} punti'}.",
                            f"First {'1 point has' if todo == 1 else f'{todo} points have'} to be fixed.")
        widgets = [
            Static(L("MACOS 27 CON STAMBHA (STRADA SPERIMENTALE)", "MACOS 27 WITH STAMBHA (EXPERIMENTAL ROUTE)"),
                   classes="section"),
            Static(L(
                "macOS 27 non esiste più per i processori dei PC. Stambha avvia la versione per i Mac con Apple "
                "Silicon traducendola mentre gira: non usa OpenCore, è più lento di un vero Mac e i suoi stessi "
                f"autori lo dichiarano sperimentale. Requisiti controllati: quelli di Stambha {st.get('version', '')}.",
                "macOS 27 no longer exists for PC processors. Stambha boots the version made for Apple Silicon "
                "Macs and translates it as it runs: it does not use OpenCore, it is slower than a real Mac and its "
                f"own authors call it experimental. Requirements checked: those of Stambha {st.get('version', '')}."),
                classes="indent"),
            Static(f"{s.badge(badge)} {text}", classes="check"),
        ]
        items = st.get("items") or []
        for c in items:
            if c.get("level") not in ("block", "warn", "info"):
                continue
            widgets.append(Static(f"{s.badge(c['level'])} [b]{escape(str(c.get('title', '')))}[/b]", classes="check"))
            if c.get("detail"):
                widgets.append(Static(escape(str(c["detail"])), classes="indent"))
            if c.get("fix"):
                widgets.append(Static(f"[{C_ACC}]" + L("Cosa fare:", "What to do:") + f"[/] {escape(str(c['fix']))}",
                                      classes="indent"))
        oks = [escape(str(c.get("title", ""))) for c in items if c.get("level") == "ok"]
        if oks:
            widgets.append(Static(f"{s.badge('ok')} " + ", ".join(oks), classes="check"))
        speed = st.get("speed")
        if isinstance(speed, dict) and speed.get("title"):
            badge = {"good": "ok", "fair": "info", "slow": "warn"}.get(speed.get("level"), "info")
            widgets.append(Static(f"{s.badge(badge)} [b]{escape(str(speed['title']))}[/b]", classes="check"))
            for b in speed.get("brakes") or []:
                widgets.append(Static("• " + escape(str(b.get("text", ""))), classes="indent"))
            helps = [escape(str(h)) for h in speed.get("helps") or []]
            if helps:
                widgets.append(Static(L("A favore: ", "In its favour: ") + ", ".join(helps) + ".", classes="indent"))
            if speed.get("note"):
                widgets.append(Static(f"[{C_DIM}]{escape(str(speed['note']))}[/]", classes="indent"))
        widgets.append(Static(f"[{C_DIM}]" + L(
            "Segui anche Anathema, un altro progetto di ricerca per macOS 27? Dal menu F9 puoi preparare un "
            "rapporto hardware per i suoi sviluppatori.",
            "Do you also follow Anathema, another research project for macOS 27? From the F9 menu you can "
            "prepare a hardware report for its developers.") + "[/]", classes="note"))
        return widgets

    def _choose_route(self) -> None:
        """Avanti: quale macOS? Le due strade, con l'esito per questo computer."""
        doc = hs.cached_hardware() or {}
        verdict = (doc.get("stambha") or {}).get("verdict") or "unknown"
        tag = {
            "ok": L("requisiti soddisfatti", "requirements met"),
            "experimental": L("grafica sperimentale", "experimental graphics"),
            "no": L("questo computer non ha i requisiti", "this computer does not qualify"),
        }.get(verdict, L("requisiti non verificati", "requirements not checked"))
        choices = [
            ("hackmate", L("Fino a macOS Tahoe 26 - HackMate e OpenCore (collaudato)",
                           "Up to macOS Tahoe 26 - HackMate and OpenCore (proven)")),
            ("stambha", L(f"macOS 27 - Stambha, sperimentale ({tag})",
                          f"macOS 27 - Stambha, experimental ({tag})")),
            ("anathema", L("macOS 27 - Anathema, ricerca (costruzione sul disco fisso o una tua copia)",
                           "macOS 27 - Anathema, research (built on the hard disk, or a copy of yours)")),
            ("soloefi", L("Ho già macOS qui: solo la cartella EFI di OpenCore, oppure controlla una EFI",
                          "I already have macOS here: only the OpenCore EFI folder, or check an EFI")),
        ]
        text = L(
            "Sono strade diverse.\n"
            "La prima è quella classica: una chiavetta OpenCore fatta su misura per questo computer.\n"
            "La seconda avvia il macOS dei Mac con Apple Silicon traducendolo: è nuova, più lenta e non "
            "sempre si avvia.\n"
            "La terza, Anathema, è un progetto di ricerca: costruisce macOS 27 sul disco fisso (ore di lavoro) "
            "oppure usa una tua copia già pronta, e lo installa su un SSD o un disco che scegli.\n"
            "L'ultima è per chi ha già macOS su questo computer: prepara solo la cartella EFI di OpenCore "
            "(niente installazione, niente cancellato), oppure controlla una EFI che hai già.",
            "These are different routes.\n"
            "The first is the classic one: an OpenCore stick tailored to this computer.\n"
            "The second boots the macOS of Apple Silicon Macs by translating it: it is new, slower and "
            "does not always boot.\n"
            "The third, Anathema, is a research project: it builds macOS 27 on the hard disk (hours of work) "
            "or uses a ready copy of yours, and installs it on an SSD or disk of your choice.\n"
            "The last one is for people who already have macOS on this computer: it only prepares the OpenCore "
            "EFI folder (no installer, nothing erased), or checks an EFI you already have.")
        advice = doc.get("macos") or {}
        best = escape(str((advice.get("recommended") or {}).get("name") or ""))
        if best and advice.get("status") in ("ok", "compromise"):
            text += "\n" + L(f"Con la prima strada, per questo computer consiglio {best}.",
                             f"On the first route, for this computer I recommend {best}.")

        def chosen(key: str | None) -> None:
            if key == "anathema":
                self.app.push_screen(AnathemaScreen())
                return
            if key == "soloefi":
                self.app.push_screen(SoloEfiScreen())
                return
            if key == "stambha" and verdict == "no":
                def answer(yes: bool | None) -> None:
                    if yes:
                        self._set_route("stambha")
                self.app.push_screen(ConfirmModal(
                    L("Questo computer non ha i requisiti", "This computer does not qualify"),
                    L("Stambha qui non si avvierebbe: i motivi sono nell'elenco del passo precedente.\n"
                      "La chiavetta di Stambha però non è legata a questo computer: ha senso prepararla "
                      "solo se la userai su un altro PC che ha i requisiti.",
                      "Stambha would not boot here: the reasons are listed on the previous step.\n"
                      "A Stambha stick, however, is not tied to this computer: preparing it makes sense "
                      "only if you will use it on another PC that qualifies."),
                    L("Prepara lo stesso", "Prepare it anyway"), L("Torno indietro", "Go back")), answer)
            elif key in hs.ROUTES:
                self._set_route(key)

        self.app.push_screen(ChoiceModal(
            L("Quale macOS vuoi installare?", "Which macOS do you want to install?"),
            choices, text, route_of(self.app)), chosen)

    def _set_route(self, route: str) -> None:
        state = self.app.state  # type: ignore[attr-defined]
        if state.get("route", "hackmate") != route:
            state.pop("target", None)      # la chiavetta adatta non è la stessa
        state["route"] = route
        hs.log(f"strada scelta: {route}")
        self.goto(3)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id
        if bid == "back":
            self.goto(1)
        elif bid == "primary":
            self._choose_route()
        elif bid == "again":
            hs.HW_CACHE.unlink(missing_ok=True)
            self.goto(2)


# --------------------------------------------------------------------------
# Passo 4 — Chiavetta di destinazione
# --------------------------------------------------------------------------

class UsbScreen(StepScreen):
    INDEX = 3

    def heading(self) -> str:
        return L("Quale chiavetta preparo?",
                 "Which USB stick shall I prepare?")

    def __init__(self) -> None:
        super().__init__()
        self._disks: list[dict] = []
        self._signature = None

    def body(self) -> ComposeResult:
        yield Static(
            L("La chiavetta scelta [b]verrà cancellata completamente[/b] e diventerà la chiavetta di installazione "
              "di macOS. Se contiene qualcosa che ti serve, toglila e usane un'altra.",
              "The stick you choose [b]will be completely erased[/b] and become the macOS installation stick. "
              "If it holds anything you need, unplug it and use another one."),
            classes="lead",
        )
        yield Static("", id="usb-mode", classes="note")
        yield OptionList(id="usb-list")
        yield Static("", id="usb-detail", classes="card")

    def actions(self) -> ComposeResult:
        yield Button(f"{self.sym.back} " + L("Indietro", "Back"), id="back")
        yield Button(L("Usa questa chiavetta", "Use this stick") + f" {self.sym.arrow}", id="primary",
                     variant="primary", disabled=True)

    def on_mount(self) -> None:
        mode = hs.live_mode()
        if mode == "ram":
            self.set_text("#usb-mode", L(
                "HackMate-Live sta funzionando dalla memoria: la chiavetta da cui hai avviato "
                "è libera. Puoi toglierla, oppure riusarla come destinazione.",
                "HackMate-Live is running from memory: the stick you booted from "
                "is free. You can unplug it, or reuse it as the target."))
        else:
            self.set_text("#usb-mode", L(
                "HackMate-Live sta funzionando dalla chiavetta di avvio (poca memoria): "
                "non toglierla. Serve una seconda chiavetta come destinazione.",
                "HackMate-Live is running from the boot stick (low memory): "
                "do not unplug it. A second stick is needed as the target."))
        self.query_one("#usb-list", OptionList).focus()
        self.poll()
        self.set_interval(1.5, self.poll)

    @work(thread=True, exclusive=True, group="usb")
    def poll(self) -> None:
        disks = hs.usb_disks()
        self.app.call_from_thread(self._show, disks)

    def _usable(self, d: dict) -> tuple[bool, str]:
        if d["boot"] and hs.live_mode() != "ram":
            return False, L("è la chiavetta da cui sta funzionando HackMate-Live: non si può cancellare",
                            "it is the stick HackMate-Live is running from: it cannot be erased")
        if d.get("live") and not d["boot"] and hs.live_mode() != "ram" and not hs.boot_disk():
            # Il sistema legge ancora dalla chiavetta, ma non la ritrova per nome (staccata e riattaccata da sola?):
            # una chiavetta con HackMate-Live potrebbe essere proprio lei.
            return False, L("contiene HackMate-Live e potrebbe essere la chiavetta da cui sta funzionando: non la "
                            "propongo. Se è un'altra copia, riavvia con quella che vuoi tenere",
                            "it holds HackMate-Live and may be the stick it is running from: I do not offer it. "
                            "If it is another copy, restart from the one you want to keep")
        if not d.get("usb", True):
            return False, L(f"è una scheda SD nel lettore del computer, e {tool_of(self.app)} lavora solo con "
                            "dispositivi USB: usa una chiavetta o un lettore di schede USB",
                            f"it is an SD card in the computer's reader, and {tool_of(self.app)} only works with "
                            "USB devices: use a USB stick or a USB card reader")
        route = route_of(self.app)
        if d["size"] < hs.min_usb_bytes(route):
            gb = 8 if route == "stambha" else 4
            return False, L(f"è troppo piccola: servono almeno {gb} GB",
                            f"it is too small: at least {gb} GB are needed")
        return True, ""

    def _show(self, disks: list[dict]) -> None:
        try:
            lst = self.query_one("#usb-list", OptionList)
        except NoMatches:
            return
        signature = [(d["name"], d["size"], d["boot"], d.get("live"), d.get("fstype"),
                      tuple((p.get("name"), p.get("fstype"), p.get("label")) for p in d["parts"])) for d in disks]
        if signature == self._signature:
            return
        self._signature = signature
        previous = None
        if lst.highlighted is not None and lst.highlighted < len(self._disks):
            previous = self._disks[lst.highlighted]["name"]
        # Prima le chiavette utilizzabili, per ultima quella di avvio.
        self._disks = sorted(disks, key=lambda d: (not self._usable(d)[0], d["boot"], d["name"]))
        lst.clear_options()
        for d in self._disks:
            usable, _ = self._usable(d)
            tag = ""
            if d["boot"]:
                tag = f"  [{C_WARN}]" + L("(chiavetta di avvio)", "(boot stick)") + "[/]"
            elif not usable and d.get("live"):
                tag = f"  [{C_BAD}]" + L("(HackMate-Live)", "(HackMate-Live)") + "[/]"
            elif not usable and not d.get("usb", True):
                tag = f"  [{C_BAD}]" + L("(scheda SD, non USB)", "(SD card, not USB)") + "[/]"
            elif not usable:
                tag = f"  [{C_BAD}]" + L("(troppo piccola)", "(too small)") + "[/]"
            elif d.get("live"):
                tag = f"  [{C_WARN}]" + L("(contiene HackMate-Live)", "(holds HackMate-Live)") + "[/]"
            lst.add_option(Option(
                f"{escape(d['model'])}   {hs.human_size(d['size'])}   [{C_DIM}]{d['dev']}[/]{tag}", id=d["name"]))
        if not self._disks:
            self.set_text("#usb-detail", f"{self.sym.badge('wait')} " + L(
                "[b]Nessuna chiavetta USB rilevata.[/b]\n"
                "Inseriscila adesso: comparirà qui da sola in un paio di secondi.\n"
                f"[{C_DIM}]Le schede SD nei lettori interni non sono utilizzabili: "
                f"{tool_of(self.app)} lavora solo con dispositivi USB.[/]",
                "[b]No USB stick detected.[/b]\n"
                "Plug it in now: it will show up here by itself in a couple of seconds.\n"
                f"[{C_DIM}]SD cards in built-in readers cannot be used: "
                f"{tool_of(self.app)} only works with USB devices.[/]"))
            self.query_one("#primary", Button).disabled = True
            return
        index = 0
        for i, d in enumerate(self._disks):
            if d["name"] == previous:
                index = i
        lst.highlighted = index
        self._detail(index)

    def on_option_list_option_highlighted(self, event: OptionList.OptionHighlighted) -> None:
        if event.option_list.id == "usb-list":
            self._detail(event.option_index)

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        if event.option_list.id == "usb-list":
            self._detail(event.option_index)
            if not self.query_one("#primary", Button).disabled:
                self._confirm()

    def _detail(self, index: int) -> None:
        if not 0 <= index < len(self._disks):
            return
        s = self.sym
        d = self._disks[index]
        usable, why = self._usable(d)
        lines = [f"[b]{escape(d['model'])}[/b]  {hs.human_size(d['size'])}  ({d['dev']})",
                 escape(hs.describe_contents(d))]
        if not usable:
            lines.append(f"{s.badge('block')} " + L(f"Non utilizzabile: {why}.", f"Cannot be used: {why}."))
        elif d.get("live") and not d["boot"]:
            lines.append(f"{s.badge('warn')} " + L(
                "Contiene un'altra copia di HackMate-Live: se la scegli, verrà cancellata.",
                "It holds another copy of HackMate-Live: if you choose it, it will be erased."))
        elif d["boot"]:
            lines.append(f"{s.badge('warn')} " + L(
                "Se la scegli, HackMate-Live verrà cancellato dalla chiavetta. Continuerà "
                "a funzionare fino allo spegnimento, perché è in memoria.",
                "If you choose it, HackMate-Live will be erased from the stick. It keeps "
                "working until you power off, because it is in memory."))
        else:
            lines.append(f"{s.badge('ok')} " + L(
                "Va bene. Premi Invio per usarla: tutto il suo contenuto verrà cancellato.",
                "This one is fine. Press Enter to use it: everything on it will be erased."))
        self.set_text("#usb-detail", "\n".join(lines))
        self.query_one("#primary", Button).disabled = not usable

    def _selected(self) -> dict | None:
        lst = self.query_one("#usb-list", OptionList)
        if lst.highlighted is None or not 0 <= lst.highlighted < len(self._disks):
            return None
        return self._disks[lst.highlighted]

    def _confirm(self) -> None:
        d = self._selected()
        if not d or not self._usable(d)[0]:
            return
        b = self.sym.bullet
        others = [o for o in self._disks if o["name"] != d["name"] and not o["boot"]]
        text = (L("Chiavetta scelta:", "Chosen stick:")
                + f"\n\n   [b]{escape(d['model'])}[/b]  {hs.human_size(d['size'])}  ({d['dev']})\n"
                f"   {escape(hs.describe_contents(d))}\n\n"
                + L(f"Tutto quello che contiene verrà cancellato quando, in {tool_of(self.app)}, darai la "
                    "conferma finale.",
                    f"Everything on it will be erased when you give the final confirmation in {tool_of(self.app)}."))
        if d["boot"]:
            text += "\n\n" + L(
                "[b]È la chiavetta di avvio:[/b] dopo la scrittura non conterrà più HackMate-Live. "
                "Se qualcosa va storto dovrai ricrearla da un altro computer.",
                "[b]This is the boot stick:[/b] after writing it will no longer contain HackMate-Live. "
                "If something goes wrong you will have to recreate it from another computer.")
        if others:
            names = "\n".join(f"   {b} {escape(o['model'])}  {hs.human_size(o['size'])}  ({o['dev']})"
                              for o in others)
            text += (f"\n\n[{C_WARN}]" + L("Sono collegati anche altri dischi USB:",
                                            "Other USB disks are plugged in too:") + f"[/]\n{names}\n"
                     + L("Per non rischiare di cancellarli per sbaglio, [b]scollegali adesso[/b] prima di continuare.",
                         "To avoid erasing them by mistake, [b]unplug them now[/b] before going on."))

        def answer(yes: bool | None) -> None:
            if yes:
                self._accept(d)

        self.app.push_screen(ConfirmModal(
            L("Confermi la chiavetta?", "Use this stick?"), text,
            L("Sì, usa questa", "Yes, use this one"), L("No, torno indietro", "No, go back")), answer)

    def _accept(self, d: dict) -> None:
        state = self.app.state  # type: ignore[attr-defined]
        # HackMate elenca le partizioni (/dev/sdb1), Stambha i dischi interi.
        target = f"/dev/{d['parts'][0]['name']}" if d["parts"] else d["dev"]
        if route_of(self.app) == "stambha":
            target = d["dev"]
        state["target"] = {"name": d["name"], "dev": d["dev"], "model": d["model"],
                           "size": hs.human_size(d["size"]), "bytes": d["size"], "listed": target,
                           "boot": d["boot"]}
        # La chiavetta di avvio, se non è la destinazione e non serve più, viene
        # scollegata: così in HackMate non può essere scelta per errore.
        state["boot_detached"] = False
        boot = hs.boot_disk()
        if hs.live_mode() == "ram" and not d["boot"] and any(o["boot"] for o in self._disks):
            state["boot_detached"] = hs.detach_disk(boot)
        self.goto(4)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "back":
            self.goto(2)
        elif event.button.id == "primary":
            self._confirm()


# --------------------------------------------------------------------------
# Passo 5 — Istruzioni e avvio di HackMate
# --------------------------------------------------------------------------

class GoScreen(StepScreen):
    INDEX = 4

    def heading(self) -> str:
        tool = tool_of(self.app)
        return L(f"Tutto pronto: ora parte {tool}", f"All set: {tool} starts now")

    def _body_stambha(self) -> ComposeResult:
        s = self.sym
        a = escape(s.arrow)
        state = self.app.state  # type: ignore[attr-defined]
        t = state.get("target") or {}
        model = escape(t.get("model") or L("la tua chiavetta", "your stick"))
        size = hs.human_size(t["bytes"]) if isinstance(t.get("bytes"), int) else t.get("size", "")
        dev = t.get("dev", "/dev/sdX")
        # La dimensione come la mostra (e la accetta) Stambha: GB decimali, una cifra.
        typed = f"{t['bytes'] / 1e9:.1f}GB" if isinstance(t.get("bytes"), int) and t["bytes"] else "32.0GB"
        typed_sp = typed.replace("GB", " GB")
        dev_name = escape(str(dev).rsplit("/", 1)[-1])
        yield Static(
            L("Scarico l'ultima versione di Stambha (se c'è una beta più nuova, scegli tu) e la avvio sulla chiavetta "
              f"([b]{model} {size}[/b], {dev}). Stambha è in [b]inglese[/b]: qui sotto c'è cosa ti chiede. "
              "Ci si muove con le frecce, si conferma con Invio.",
              "I download the latest Stambha (if there is a newer beta, you choose) and start it on the stick "
              f"([b]{model} {size}[/b], {dev}). Below is what it asks. "
              "Move with the arrow keys, confirm with Enter."),
            classes="lead",
        )
        yield Static(f"{s.badge('warn')} " + L(
            "Stambha è sperimentale: può non avviarsi sul tuo computer ed è più lento di un vero Mac. "
            "macOS verrà installato dopo, dalla chiavetta, nello spazio non allocato del disco interno "
            "(ne servono 60 GB).",
            "Stambha is experimental: it may not boot on your computer and it is slower than a real Mac. "
            "macOS is installed later, from the stick, into the unallocated space of the internal disk "
            "(60 GB are needed)."), classes="req")
        if state.get("boot_detached"):
            yield Static(f"{s.badge('ok')} " + L(
                "Ho scollegato la chiavetta di avvio: puoi toglierla.",
                "I disconnected the boot stick: you can unplug it."), classes="req")
        yield Static(L(
            f"[b {C_ACC}]COSA TI CHIEDE STAMBHA[/]\n"
            f" 1  Erase {dev_name} ({model}, {typed_sp})? Everything on it is deleted.\n"
            f"      {a} controlla che sia la tua chiavetta. La risposta parte da «No»:\n"
            f"        premi la freccia [b]su[/b] per passare a [b]Yes[/b], poi Invio.\n"
            f" 2  Type its model or size to erase it  (solo con alcuni dischi USB)\n"
            f"      {a} è una sicurezza in più di Stambha: scrivi la dimensione,  [b]{typed}[/b] , e premi Invio.\n"
            f" 3  Download e scrittura (circa mezzo GB, pochi minuti)\n"
            f"      {a} aspetta la fine senza togliere la chiavetta né spegnere.\n"
            f"Il programma di installazione è quello «Online»: piccolo e veloce da creare, macOS si scarica\n"
            f"durante l'installazione. Per installare via Wi-Fi invece che con il cavo, la rete si sceglie\n"
            f"dopo, nel menu di avvio di Stambha (tasto [b]W[/b]).",
            f"[b {C_ACC}]WHAT STAMBHA ASKS[/]\n"
            f" 1  Erase {dev_name} ({model}, {typed_sp})? Everything on it is deleted.\n"
            f"      {a} check that it is your stick. The answer starts on \"No\":\n"
            f"        press the [b]up[/b] arrow to move to [b]Yes[/b], then Enter.\n"
            f" 2  Type its model or size to erase it  (only with some USB disks)\n"
            f"      {a} an extra safety check by Stambha: type the size,  [b]{typed}[/b] , and press Enter.\n"
            f" 3  Download and writing (about half a GB, a few minutes)\n"
            f"      {a} wait until the end without unplugging the stick or powering off.\n"
            f"The installer is the \"Online\" one: small and quick to make, macOS is downloaded during the\n"
            f"installation. To install over Wi-Fi instead of a cable, you pick the network later, in\n"
            f"Stambha's boot menu ([b]W[/b] key).",
        ))
        yield Static(
            L("Per rinunciare: rispondi [b]No[/b] oppure premi Esc o Ctrl+C. "
              "Tornerai a questa guida, che ti dirà cosa fare con la chiavetta.",
              "To give up: answer [b]No[/b] or press Esc or Ctrl+C. "
              "You come back to this guide, which tells you what to do with the stick."),
            classes="note",
        )

    def body(self) -> ComposeResult:
        if route_of(self.app) == "stambha":
            yield from self._body_stambha()
            return
        s = self.sym
        a = escape(s.arrow)
        state = self.app.state  # type: ignore[attr-defined]
        t = state.get("target") or {}
        dev = t.get("dev", "/dev/sdX")
        listed = t.get("listed", dev)
        model = escape(t.get("model") or L("la tua chiavetta", "your stick"))
        size = hs.human_size(t["bytes"]) if isinstance(t.get("bytes"), int) else t.get("size", "")
        yield Static(
            L("HackMate è in [b]inglese[/b]. Niente paura: qui sotto c'è cosa scegliere in ogni schermata. "
              "Ci si muove con Tab o con il mouse, si conferma con Invio.",
              "HackMate has several screens: below is what to choose on each one. "
              "Move with Tab or the mouse, confirm with Enter."),
            classes="lead",
        )
        if state.get("boot_detached"):
            yield Static(f"{s.badge('ok')} " + L(
                "Ho scollegato la chiavetta di avvio: puoi toglierla. In HackMate vedrai "
                "solo la chiavetta da preparare.",
                "I disconnected the boot stick: you can unplug it. In HackMate you will only see "
                "the stick to prepare."), classes="req")
        pick_it = f"      {a} lascia la versione proposta, poi [b]Continue {a} Select USB[/b]"
        pick_en = f"      {a} keep the suggested version, then [b]Continue {a} Select USB[/b]"
        advice = (hs.cached_hardware() or {}).get("macos") or {}
        best = escape(str((advice.get("recommended") or {}).get("name") or ""))
        row = advice.get("position") or 0
        if best and row and advice.get("status") in ("ok", "compromise"):
            if row == 1:
                pick_it = (f"      {a} lascia la prima riga, [b]{best}[/b]: è quella consigliata per questo computer\n"
                           f"      {a} poi [b]Continue {a} Select USB[/b]")
                pick_en = (f"      {a} keep the first row, [b]{best}[/b]: it is the one recommended for this computer\n"
                           f"      {a} then [b]Continue {a} Select USB[/b]")
            else:
                first = escape(str((advice.get("available") or [{}])[0].get("name") or ""))
                pick_it = (f"      {a} scendi con la freccia giù fino a [b]{best}[/b] (riga {row} dell'elenco):\n"
                           f"        è quella consigliata per questo computer. La prima riga, {first},\n"
                           f"        è più recente ma qui ha i limiti che ti ho scritto nel passo «Il tuo computer».\n"
                           f"      {a} poi [b]Continue {a} Select USB[/b]")
                pick_en = (f"      {a} go down with the arrow key to [b]{best}[/b] (row {row} of the list):\n"
                           f"        it is the one recommended for this computer. The first row, {first},\n"
                           f"        is newer but here it has the limits I listed on the \"Your computer\" step.\n"
                           f"      {a} then [b]Continue {a} Select USB[/b]")
        slash = ""
        if self.app.keymap_code() == "it":  # type: ignore[attr-defined]
            slash = "\n      " + L("Sulla tastiera italiana la barra  /  si scrive con  Maiusc + 7.",
                                   "On the Italian keyboard the slash  /  is typed with  Shift + 7.")
        yield Static(L(
            f"[b {C_ACC}]SCHERMATA PER SCHERMATA[/]\n"
            f" 1  Avvisi iniziali (condivisione dati, Discord)\n"
            f"      {a} scegli come preferisci: «No, don't share anything» e «Maybe later» vanno benissimo.\n"
            f" 2  Menu principale\n"
            f"      {a} [b]Build EFI[/b]\n"
            f" 3  Scanning Hardware  (riepilogo del computer)\n"
            f"      {a} [b]Continue {a} Select macOS[/b]\n"
            f" 4  Scelta di macOS\n"
            f"{pick_it}\n"
            f" 5  Select Target USB Drive\n"
            f"      {a} scegli la riga che inizia con [b]{listed}[/b]  ({model} {size})\n"
            f"      {a} poi [b]Build & Install EFI[/b]\n"
            f" 6  Domande successive (tipo di build, scheda video, Wi-Fi)\n"
            f"      {a} [b]Full Build[/b]; per le altre lascia la prima risposta proposta.\n"
            f" 7  Confirm  (ultima conferma prima di cancellare la chiavetta)\n"
            f"      {a} scrivi esattamente la frase indicata, cioè  [b]WRITE {listed}[/b]  poi [b]Proceed[/b].{slash}\n"
            f" 8  Download e scrittura (10-30 minuti)\n"
            f"      {a} aspetta la fine senza togliere la chiavetta né spegnere.\n"
            f" 9  BIOS checklist\n"
            f"      {a} [b]Got it[/b]: te la rispiego io in italiano subito dopo.",
            f"[b {C_ACC}]SCREEN BY SCREEN[/]\n"
            f" 1  First notices (data sharing, Discord)\n"
            f"      {a} answer as you like: \"No, don't share anything\" and \"Maybe later\" are perfectly fine.\n"
            f" 2  Main menu\n"
            f"      {a} [b]Build EFI[/b]\n"
            f" 3  Scanning Hardware  (summary of the computer)\n"
            f"      {a} [b]Continue {a} Select macOS[/b]\n"
            f" 4  macOS version\n"
            f"{pick_en}\n"
            f" 5  Select Target USB Drive\n"
            f"      {a} pick the row that starts with [b]{listed}[/b]  ({model} {size})\n"
            f"      {a} then [b]Build & Install EFI[/b]\n"
            f" 6  Further questions (build type, graphics card, Wi-Fi)\n"
            f"      {a} [b]Full Build[/b]; for the others keep the first suggested answer.\n"
            f" 7  Confirm  (last confirmation before the stick is erased)\n"
            f"      {a} type exactly the phrase shown, that is  [b]WRITE {listed}[/b]  then [b]Proceed[/b].{slash}\n"
            f" 8  Download and writing (10-30 minutes)\n"
            f"      {a} wait until the end without unplugging the stick or powering off.\n"
            f" 9  BIOS checklist\n"
            f"      {a} [b]Got it[/b]: I go through it again right afterwards.",
        ))
        yield Static(
            L("Per uscire da HackMate in qualsiasi momento: [b]Quit[/b] nel menu principale oppure Ctrl+Q. "
              "Tornerai a questa guida, che ti dirà cosa fare con la chiavetta.",
              "To leave HackMate at any time: [b]Quit[/b] in the main menu or Ctrl+Q. "
              "You come back to this guide, which tells you what to do with the stick."),
            classes="note",
        )

    def actions(self) -> ComposeResult:
        yield Button(f"{self.sym.back} " + L("Indietro", "Back"), id="back")
        tool = tool_of(self.app)
        yield Button(L(f"Avvia {tool}", f"Start {tool}"), id="primary", variant="primary")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "back":
            self.goto(3)
        elif event.button.id == "primary":
            self.app.start_tool()  # type: ignore[attr-defined]


# --------------------------------------------------------------------------
# Dopo HackMate
# --------------------------------------------------------------------------

def bios_generic() -> list[tuple[str, str]]:
    return [
        ("Secure Boot", L("Disattivato (Disabled)", "Disabled")),
        ("Fast Boot", L("Disattivato", "Disabled")),
        ("CSM / Legacy Boot", L("Disattivato: avvio solo UEFI", "Disabled: UEFI boot only")),
        ("SATA Mode", L("AHCI (non RAID, non Intel RST/Optane)", "AHCI (not RAID, not Intel RST/Optane)")),
        ("CFG Lock", L("Disattivato, se la voce esiste", "Disabled, if the option exists")),
        ("VT-d", L("Disattivato (se non c'è la voce, va bene lo stesso)",
                   "Disabled (if the option is missing, that is fine)")),
        ("Above 4G Decoding", L("Attivato", "Enabled")),
        ("XHCI Hand-off", L("Attivato", "Enabled")),
        ("Intel SGX, TPM / Platform Trust", L("Disattivati", "Disabled")),
        (L("DVMT Pre-Allocated (grafica integrata Intel)", "DVMT Pre-Allocated (Intel integrated graphics)"),
         L("64 MB o più", "64 MB or more")),
    ]


class PostScreen(StepScreen):
    INDEX = -1

    def heading(self) -> str:
        tool = tool_of(self.app)
        return L(f"{tool} si è chiuso: ecco cosa fare adesso",
                 f"{tool} has closed: here is what to do next")

    def body(self) -> ComposeResult:
        yield Static(f"{self.sym.badge('wait')} " + L("Controllo la chiavetta...", "Checking the stick..."),
                     id="post-verdict", classes="banner")
        yield Static("", id="post-checks")
        yield Vertical(id="post-fix", classes="hidden")
        yield Vertical(id="post-audio", classes="hidden")
        yield Static("", id="post-steps")
        yield Static("", id="post-msg", classes="note")

    def actions(self) -> ComposeResult:
        yield Button(L("Salva rapporto", "Save report"), id="report", disabled=True)
        tool = tool_of(self.app)
        yield Button(L(f"Riapri {tool}", f"Reopen {tool}"), id="hackmate")
        yield Button(L("Ricomincia", "Start over"), id="restart")
        yield Button(L("Spegni", "Power off"), id="primary", variant="primary")
        yield Button(L("Riavvia", "Reboot"), id="reboot")

    def on_mount(self) -> None:
        self.verify()

    @work(thread=True, exclusive=True, group="verify")
    def verify(self) -> None:
        if route_of(self.app) == "stambha":
            target = self.app.state.get("target") or {}  # type: ignore[attr-defined]
            res = hs.verify_stambha_stick(str(target.get("name") or ""))
            self.app.call_from_thread(self._show_stambha, res)
            return
        res = hs.verify_stick()
        build = hs.last_build()
        if all(res.get(k) for k in ("found", "opencore", "config", "recovery")):
            fixes = hmlcorrezioni.correggi(res["part"], (build or {}).get("macos", ""))
            if fixes["fatte"]:
                res = hs.verify_stick()          # con i driver appena corretti
            res["fixes"] = fixes
        res["kext_check"] = hs.check_kexts(res.get("kexts"), build=build)
        res["macos_check"] = hs.compare_macos(build)
        res["audio_offer"] = hmlaudio.offer(res, (build or {}).get("macos", ""),
                                            (hs.cached_hardware() or {}).get("macos") or {})
        self.app.call_from_thread(self._show, res)

    def _show_stambha(self, res: dict) -> None:
        s = self.sym
        try:
            verdict = self.query_one("#post-verdict", Static)
        except NoMatches:
            return
        verdict.remove_class("ok", "warn", "block")
        self._report_part = res.get("part", "")
        if res["found"] and res["boot"] and res["config"]:
            verdict.update(f"{s.badge('ok')} " + L(
                "[b]La chiavetta è pronta.[/b] Contiene Stambha e la sua configurazione: "
                "macOS 27 si installa avviando il computer da questa chiavetta.",
                "[b]The stick is ready.[/b] It holds Stambha and its configuration: "
                "macOS 27 is installed by booting the computer from this stick."))
            verdict.add_class("ok")
            self.query_one("#report", Button).disabled = False
            self._steps_stambha()
            self.query_one("#primary", Button).focus()
            return
        if res["found"]:
            verdict.update(f"{s.badge('warn')} " + L(
                "[b]La chiavetta non è completa.[/b]\n"
                "Probabilmente Stambha è stato chiuso prima della fine o un download è fallito. "
                "Scegli «Riapri Stambha»: riprende da dove si era fermato.",
                "[b]The stick is not complete.[/b]\n"
                "Stambha was probably closed before the end, or a download failed. "
                'Choose "Reopen Stambha": it picks up where it stopped.'))
        else:
            verdict.update(f"{s.badge('warn')} " + L(
                "[b]Non trovo una chiavetta preparata da Stambha.[/b]\n"
                "Se hai solo dato un'occhiata, scegli «Riapri Stambha» o «Ricomincia». "
                "Se invece Stambha ha segnalato un errore, controlla Internet e riprova.",
                "[b]I cannot find a stick prepared by Stambha.[/b]\n"
                'If you were only having a look, choose "Reopen Stambha" or "Start over". '
                "If Stambha reported an error instead, check the Internet and try again."))
        verdict.add_class("warn")
        self.query_one("#report", Button).disabled = False
        self.set_text("#post-steps", "")
        self.set_text("#post-checks", "")
        self._audio_section({})
        self.query_one("#hackmate", Button).focus()

    def _steps_stambha(self) -> None:
        s = self.sym
        a = escape(s.arrow)
        b = escape(s.bullet)
        doc = hs.cached_hardware() or {}
        items = (doc.get("stambha") or {}).get("items") or []
        todo = [c for c in items if c.get("level") in ("block", "warn") and c.get("fix")
                and c.get("id") != "stambha-gpu"]
        lines = [f"[b {C_ACC}]" + L("1. PRIMA DI INSTALLARE", "1. BEFORE INSTALLING") + "[/]"]
        if todo:
            lines.append(L("   [b]Per il tuo computer in particolare:[/b]", "   [b]For your computer in particular:[/b]"))
            lines += [f"   {b} {escape(str(c['title']))}: {escape(str(c['fix']))}" for c in todo]
            lines.append(L("   [b]In generale:[/b]", "   [b]In general:[/b]"))
        lines += L([
            f"   {b} Sul disco interno servono [b]60 GB non allocati[/b] (fuori da ogni partizione): Stambha",
            "     installa macOS solo lì e non tocca Windows o Linux. Fai comunque una copia dei tuoi dati.",
            "     Un disco tutto occupato da partizioni [b]non compare[/b] nell'installazione: non serve",
            "     cancellarlo, basta ridurre una partizione da Windows (Gestione disco, «Riduci volume»).",
            f"   {b} Nel BIOS: Secure Boot {a} Disabled, avvio solo UEFI (CSM disattivato), SATA Mode {a} AHCI.",
            f"   {b} Portatile con due schede video e selettore (MUX): modalità «solo scheda dedicata».",
            "",
            f"[b {C_ACC}]2. AVVIA DALLA CHIAVETTA[/]",
            "   Lascia inserita la chiavetta appena preparata e, all'accensione, apri il menu di avvio",
            "   (F12, F11, F8 o Esc). Scegli la voce [b]UEFI[/b] con il nome della chiavetta.",
            f"   Compare il menu di Stambha {a} [b]Install macOS[/b].",
            "",
            f"[b {C_ACC}]3. INSTALLA macOS 27[/]",
            f"   {b} Serve Internet: il [b]cavo di rete[/b], oppure il Wi-Fi scelto prima (nel menu di",
            "     Stambha la pagina Wi-Fi si apre con il tasto W).",
            f"   {b} Il primo avvio è lento: Stambha traduce macOS mentre lo esegue. È normale.",
            "",
            f"[b {C_ACC}]4. SE NON PARTE[/]",
            "   Stambha è sperimentale: su alcuni computer non si avvia. Il registro di avvio resta sulla",
            "   chiavetta (EFI/stela/boot.log): è quello che gli autori chiedono per dare una mano.",
            f"   Aiuto e novità: {STAMBHA_URL} (Discord e Issues).",
        ], [
            f"   {b} The internal disk needs [b]60 GB of unallocated space[/b] (outside every partition): Stambha",
            "     installs macOS only there and does not touch Windows or Linux. Back up your data anyway.",
            "     A disk fully taken by partitions [b]does not show up[/b] in the installation: no need to",
            "     erase it, just shrink a partition from Windows (Disk Management, \"Shrink Volume\").",
            f"   {b} In the BIOS: Secure Boot {a} Disabled, UEFI boot only (CSM off), SATA Mode {a} AHCI.",
            f"   {b} Laptop with two graphics cards and a switch (MUX): \"discrete graphics only\" mode.",
            "",
            f"[b {C_ACC}]2. BOOT FROM THE STICK[/]",
            "   Leave the stick you just prepared plugged in and, at power-on, open the boot menu",
            "   (F12, F11, F8 or Esc). Pick the [b]UEFI[/b] entry with the name of the stick.",
            f"   Stambha's menu appears {a} [b]Install macOS[/b].",
            "",
            f"[b {C_ACC}]3. INSTALL macOS 27[/]",
            f"   {b} The Internet is needed: a [b]network cable[/b], or the Wi-Fi chosen earlier (in",
            "     Stambha's menu the W key opens the Wi-Fi page).",
            f"   {b} The first boot is slow: Stambha translates macOS as it runs it. That is normal.",
            "",
            f"[b {C_ACC}]4. IF IT DOES NOT START[/]",
            "   Stambha is experimental: on some computers it does not boot. The boot log stays on the",
            "   stick (EFI/stela/boot.log): it is what the authors ask for in order to help.",
            f"   Help and news: {STAMBHA_URL} (Discord and Issues).",
        ])
        self.set_text("#post-steps", "\n".join(lines))

    def _show(self, res: dict) -> None:
        s = self.sym
        try:
            verdict = self.query_one("#post-verdict", Static)
        except NoMatches:
            return
        verdict.remove_class("ok", "warn", "block")
        complete = res["found"] and res["opencore"] and res["config"] and res["recovery"]
        kexts = res.get("kext_check") or {}
        if complete and kexts.get("checked") and kexts.get("level") == "warn":
            verdict.update(f"{s.badge('warn')} " + L(
                "[b]La chiavetta è scritta, ma le manca un driver importante[/b] per questo computer: "
                "leggi qui sotto prima di usarla.",
                "[b]The stick is written, but an important driver is missing[/b] for this computer: "
                "read below before using it."))
            verdict.add_class("warn")
            self.query_one("#report", Button).disabled = False
            self._steps_done(res)
            self.query_one("#hackmate", Button).focus()
        elif complete:
            verdict.update(f"{s.badge('ok')} " + L(
                "[b]La chiavetta è pronta.[/b] Contiene OpenCore, la configurazione per "
                "questo computer e l'installazione di macOS.",
                "[b]The stick is ready.[/b] It holds OpenCore, the configuration for "
                "this computer and the macOS installer."))
            verdict.add_class("ok")
            self.query_one("#report", Button).disabled = False
            self._steps_done(res)
            self.query_one("#primary", Button).focus()
        elif res["found"]:
            missing = [name for key, name in (
                ("opencore", "OpenCore"),
                ("config", L("la configurazione (config.plist)", "the configuration (config.plist)")),
                ("recovery", L("l'installazione di macOS (Recovery)", "the macOS installer (Recovery)")),
            ) if not res[key]]
            verdict.update(f"{s.badge('warn')} " + L(
                f"[b]La chiavetta non è completa[/b]: manca {', '.join(missing)}.\n"
                "Probabilmente HackMate è stato chiuso prima della fine o un download è fallito. "
                "Scegli «Riapri HackMate» e ripeti la preparazione.",
                f"[b]The stick is not complete[/b]: missing {', '.join(missing)}.\n"
                "HackMate was probably closed before the end, or a download failed. "
                'Choose "Reopen HackMate" and run the preparation again.'))
            verdict.add_class("warn")
            self.query_one("#report", Button).disabled = False
            self.set_text("#post-steps", "")
            self.set_text("#post-checks", "")
            self._audio_section({})
            self.query_one("#hackmate", Button).focus()
        else:
            verdict.update(f"{s.badge('warn')} " + L(
                "[b]Non trovo una chiavetta preparata da HackMate.[/b]\n"
                "Se hai solo dato un'occhiata, scegli «Riapri HackMate» o «Ricomincia». "
                "Se invece HackMate ha segnalato un errore, controlla Internet e riprova.",
                "[b]I cannot find a stick prepared by HackMate.[/b]\n"
                'If you were only having a look, choose "Reopen HackMate" or "Start over". '
                "If HackMate reported an error instead, check the Internet and try again."))
            verdict.add_class("warn")
            self.query_one("#report", Button).disabled = False      # il rapporto si salva su un'altra chiavetta
            self._report_part = ""
            self.set_text("#post-steps", "")
            self.set_text("#post-checks", "")
            self._audio_section({})
            self.query_one("#hackmate", Button).focus()

    async def _render_fixes(self, fixes: dict) -> None:
        """Ciò che la guida ha corretto da sola sulla chiavetta (hmlcorrezioni), con il modo per tornare indietro."""
        try:
            box = self.query_one("#post-fix", Vertical)
        except NoMatches:
            return
        await box.remove_children()
        done, missed = fixes.get("fatte") or [], fixes.get("mancate") or []
        if not (done or missed or fixes.get("errore") or fixes.get("annullate")):
            box.add_class("hidden")
            return
        s = self.sym
        b = escape(s.bullet)
        model = str(fixes.get("scheda") or "")
        lines = []
        if done:
            lines.append(f"{s.badge('ok')} " + (L(
                f"[b]Ho riconosciuto il computer ({escape(model)})[/b] e ho corretto la chiavetta:",
                f"[b]I recognised the computer ({escape(model)})[/b] and fixed the stick:") if model else L(
                "[b]Ho corretto la chiavetta[/b] preparata da HackMate:",
                "[b]I fixed the stick[/b] prepared by HackMate:")))
            lines += [f"   {b} {escape(hmlcorrezioni.descrivi(x, model))}" for x in done]
        if fixes.get("errore"):
            lines.append(f"{s.badge('warn')} {escape(str(fixes['errore']))}")
        if missed:
            lines.append(f"{s.badge('warn')} " + L("Da correggere, ma non ci sono riuscito:",
                                                   "To be fixed, but I could not do it:"))
            lines += [f"   {b} {escape(hmlcorrezioni.descrivi(x, model))}" for x in missed]
        if fixes.get("annullate"):
            lines.append(f"{s.badge('info')} " + L(
                "Le correzioni automatiche sono state tolte: la chiavetta è come l'ha preparata HackMate.",
                "The automatic fixes were removed: the stick is as HackMate prepared it."))
        widgets: list = [Static(L("CORREZIONI AUTOMATICHE", "AUTOMATIC FIXES"), classes="section"),
                         Static("\n".join(lines), classes="check")]
        if fixes.get("annullabile"):
            widgets.append(Button(L("Togli le correzioni", "Remove the fixes"), id="fix-revert"))
        await box.mount(*widgets)
        box.remove_class("hidden")

    def ask_fix_revert(self) -> None:
        self.app.push_screen(ConfirmModal(
            L("Togliere le correzioni?", "Remove the fixes?"),
            L("Rimetto la chiavetta come l'ha preparata HackMate. Fallo solo se macOS non parte e vuoi provare senza.",
              "I put the stick back as HackMate prepared it. Do it only if macOS does not boot and you want to try "
              "without them."),
            L("Togli le correzioni", "Remove the fixes"), danger=True),
            lambda ok: self.revert_fixes() if ok else None)

    @work(thread=True, exclusive=True, group="audio")
    def revert_fixes(self) -> None:
        ok, msg = hmlcorrezioni.ripristina(getattr(self, "_report_part", ""))
        self.app.call_from_thread(self.set_text, "#post-msg", f"{self.sym.badge('ok' if ok else 'warn')} {escape(msg)}")
        if ok:
            self.verify()

    def _audio_section(self, res: dict) -> None:
        """Audio integrato in Tahoe: proposta di IOAudioHDA (sperimentale), o
        come tornare alla configurazione di HackMate se è già sulla chiavetta."""
        self._report_part = res.get("part", "") or getattr(self, "_report_part", "")
        # i vecchi pulsanti vanno tolti del tutto prima di montare i nuovi (stessi id)
        self.call_later(self._render_fixes, dict(res.get("fixes") or {}))
        self.call_later(self._render_audio, dict(res))

    async def _render_audio(self, res: dict) -> None:
        try:
            box = self.query_one("#post-audio", Vertical)
        except NoMatches:
            return
        await box.remove_children()
        offer = res.get("audio_offer") or "none"
        if offer == "none":
            box.add_class("hidden")
            return
        s = self.sym
        widgets: list = [Static(L("AUDIO INTEGRATO IN TAHOE (SPERIMENTALE)", "BUILT-IN AUDIO IN TAHOE (EXPERIMENTAL)"),
                                classes="section")]
        if offer == "applied":
            backup = ((res.get("audio") or {}).get("backup"))
            widgets.append(Static(f"{s.badge('info')} " + L(
                f"Sulla chiavetta c'è [b]IOAudioHDA {hmlaudio.VERSION}[/b] al posto di AppleALC. Se macOS non parte "
                "o l'audio non funziona, rimetti la configurazione audio di HackMate.",
                f"The stick has [b]IOAudioHDA {hmlaudio.VERSION}[/b] instead of AppleALC. If macOS does not boot "
                "or the audio does not work, put HackMate's audio configuration back."), classes="check"))
            if backup:
                widgets.append(Button(L("Rimetti AppleALC (configurazione di HackMate)",
                                        "Put AppleALC back (HackMate's configuration)"), id="audio-revert"))
        else:
            widgets.append(Static(f"{s.badge('info')} " + L(
                "Hai scelto macOS Tahoe: con AppleALC casse, cuffie e microfono del computer restano muti, perché "
                "Apple ha tolto il driver su cui si appoggia. [b]IOAudioHDA[/b] è un driver nuovo che comanda "
                "direttamente il chip audio e su alcuni PC li fa funzionare. È sperimentale: provato dal suo "
                "autore su pochi computer.",
                "You chose macOS Tahoe: with AppleALC the computer's speakers, headphones and microphone stay "
                "silent, because Apple removed the driver it builds on. [b]IOAudioHDA[/b] is a new driver that "
                "drives the audio chip directly and makes them work on some PCs. It is experimental: tried by its "
                "author on a few computers."), classes="check"))
            widgets.append(Button(L(f"Prova IOAudioHDA {hmlaudio.VERSION}", f"Try IOAudioHDA {hmlaudio.VERSION}"),
                                  id="audio-apply"))
        await box.mount(*widgets)
        box.remove_class("hidden")

    def ask_audio(self, apply: bool) -> None:
        if apply:
            b = escape(self.sym.bullet)
            title = L(f"Provare IOAudioHDA {hmlaudio.VERSION}?", f"Try IOAudioHDA {hmlaudio.VERSION}?")
            text = L(
                f"IOAudioHDA è un driver audio nuovo (di chris1111, {hmlaudio.PROJECT}), provato dal suo autore su "
                "pochi computer. Sulla chiavetta:\n"
                f" {b} lo scarico dalla pagina ufficiale e ne controllo l'impronta;\n"
                f" {b} lo aggiungo e disattivo AppleALC (non lo cancello);\n"
                f" {b} tolgo il layout audio (layout-id e alcid), che con IOAudioHDA non serve;\n"
                f" {b} prima salvo una copia della configurazione di HackMate.\n\n"
                "Se poi macOS non parte o l'audio non va, riavvia con HackMate-Live e scegli «Rimetti AppleALC»: "
                "la chiavetta torna com'era. Serve Internet.",
                f"IOAudioHDA is a new audio driver (by chris1111, {hmlaudio.PROJECT}), tried by its author on a few "
                "computers. On the stick I:\n"
                f" {b} download it from the official page and check its checksum;\n"
                f" {b} add it and switch AppleALC off (without deleting it);\n"
                f" {b} remove the audio layout (layout-id and alcid), which IOAudioHDA does not need;\n"
                f" {b} save a copy of HackMate's configuration first.\n\n"
                "If macOS then does not boot or the audio does not work, boot HackMate-Live again and choose "
                "\"Put AppleALC back\": the stick goes back to how it was. The Internet is needed.")
            yes = L("Prova IOAudioHDA", "Try IOAudioHDA")
        else:
            title = L("Rimettere AppleALC?", "Put AppleALC back?")
            text = L("Rimetto sulla chiavetta la configurazione audio preparata da HackMate (AppleALC) e tolgo "
                     "IOAudioHDA.",
                     "I put the audio configuration prepared by HackMate (AppleALC) back on the stick and remove "
                     "IOAudioHDA.")
            yes = L("Rimetti AppleALC", "Put AppleALC back")
        self.app.push_screen(ConfirmModal(title, text, yes, danger=apply),
                             lambda ok: self.change_audio(apply) if ok else None)

    @work(thread=True, exclusive=True, group="audio")
    def change_audio(self, apply: bool) -> None:
        part = getattr(self, "_report_part", "")
        say = lambda badge, msg: self.app.call_from_thread(  # noqa: E731
            self.set_text, "#post-msg", f"{self.sym.badge(badge)} {escape(msg)}")
        if apply:
            say("wait", L("Scarico IOAudioHDA e controllo l'impronta...", "Downloading IOAudioHDA and checking it..."))
            kext, why = hmlaudio.fetch()
            if kext is None:
                say("warn", why)
                return
            say("wait", L("Scrivo sulla chiavetta...", "Writing to the stick..."))
            ok, msg = hmlaudio.apply(part, kext)
        else:
            ok, msg = hmlaudio.revert(part)
        say("ok" if ok else "warn", msg)
        if ok:
            self.verify()

    def _stick_checks(self, res: dict) -> list[str]:
        """Driver (kext) presenti sulla chiavetta e versione di macOS scelta,
        rispetto a ciò che serve a questo computer. Solo segnalazioni."""
        s = self.sym
        b = escape(s.bullet)
        a = escape(s.arrow)
        lines: list[str] = []
        kexts = res.get("kext_check") or {}
        if kexts.get("checked"):
            n = kexts.get("count", 0)
            items, others = kexts.get("items") or [], kexts.get("others") or []
            if not items and not others:
                lines.append(f" {s.badge('ok')} " + L(
                    f"Driver (kext): {n} sulla chiavetta; ci sono tutti quelli che servono all'hardware riconosciuto.",
                    f"Drivers (kexts): {n} on the stick; all those the detected hardware needs are there."))
            else:
                lines.append(f" {s.badge(kexts.get('level', 'info'))} " + L(
                    f"[b]Driver (kext): {n} sulla chiavetta, ma ne manca qualcuno[/b] che questo computer richiede:",
                    f"[b]Drivers (kexts): {n} on the stick, but some are missing[/b] that this computer needs:"))
                for item in items:
                    names = L(" oppure ", " or ").join(str(x) for x in item.get("any_of") or [])
                    lines.append(f"     {b} [b]{escape(str(item.get('what', '')))}[/b] {a} " + L(
                        f"manca {escape(names)}", f"{escape(names)} is missing"))
                    if item.get("effect"):
                        lines.append(f"       [{C_DIM}]{escape(str(item['effect']))}[/]")
                if others:
                    lines.append(f"     {b} " + L("altri che HackMate di solito include: ",
                                                  "others that HackMate usually includes: ")
                                 + escape(", ".join(str(x) for x in others)))
                extra = hs.kext_extra()
                wanted = [str(x) for it in items for x in (it.get("any_of") or [])] + [str(x) for x in others]
                trovati = sorted({(k, extra[k]) for k in wanted if k in extra})
                if trovati:
                    lines.append("     " + L(
                        "Questi non si scaricano più da nessuna parte, ma una copia è nella cartella [b]kext-extra[/b] "
                        "della chiavetta HackMate-Live (leggi LEGGIMI.txt): copiali a mano in EFI/OC/Kexts e aggiungili "
                        "al config.plist.",
                        "These can no longer be downloaded anywhere, but a copy is in the [b]kext-extra[/b] folder of the "
                        "HackMate-Live stick (read README.txt): copy them by hand to EFI/OC/Kexts and add them to "
                        "config.plist."))
                    for k, f in trovati:
                        lines.append(f"       {b} {escape(k)} {a} {escape(f)}")
                lines.append("     " + L(
                    "Di solito è un download non riuscito: scegli «Riapri HackMate» e ripeti la preparazione.",
                    'It is usually a failed download: choose "Reopen HackMate" and run the preparation again.'))
                lines.append("     " + L(
                    "Se manca ancora, «Salva rapporto» e segnalalo agli autori di HackMate: questo non posso correggerlo io.",
                    'If it is still missing, "Save report" and tell HackMate\'s authors: I cannot fix this one myself.'))
        macos = res.get("macos_check") or {}
        chosen, best = escape(str(macos.get("chosen", ""))), escape(str(macos.get("recommended", "")))
        relation = macos.get("relation")
        if relation == "same":
            lines.append(f" {s.badge('ok')} " + L(
                f"macOS scelto: {chosen}, la versione consigliata per questo computer.",
                f"macOS chosen: {chosen}, the version recommended for this computer."))
        elif relation == "newer":
            lines.append(f" {s.badge('warn' if macos.get('reasons') else 'info')} " + L(
                f"[b]macOS scelto: {chosen}.[/b] Per questo computer consigliavo {best}:",
                f"[b]macOS chosen: {chosen}.[/b] For this computer I recommended {best}:"))
            audio_swapped = bool((res.get("audio") or {}).get("applied"))
            for r in macos.get("reasons") or []:
                if r.get("id") == "macos-audio" and audio_swapped:
                    lines.append(f"     {b} " + L(
                        "Audio integrato: sulla chiavetta c'è IOAudioHDA al posto di AppleALC (sperimentale, "
                        "vedi sotto)",
                        "Built-in audio: the stick has IOAudioHDA instead of AppleALC (experimental, see below)"))
                    continue
                lines.append(f"     {b} {escape(str(r.get('title', '')))}")
            lines.append("     " + L(
                "Puoi tenerla sapendolo, oppure «Riapri HackMate» e scegliere l'altra versione.",
                'You can keep it knowing this, or "Reopen HackMate" and pick the other version.'))
        elif relation == "older":
            lines.append(f" {s.badge('info')} " + L(
                f"macOS scelto: {chosen}, più vecchio di quello consigliato ({best}). Va bene lo stesso.",
                f"macOS chosen: {chosen}, older than the recommended one ({best}). That is fine too."))
        if lines:
            lines.insert(0, f"[b {C_ACC}]" + L("CONTROLLI SULLA CHIAVETTA", "CHECKS ON THE STICK") + "[/]")
            lines.append("")
        return lines

    def _steps_done(self, res: dict | None = None) -> None:
        s = self.sym
        a = escape(s.arrow)
        b = escape(s.bullet)
        doc = hs.cached_hardware() or {}
        todo = [c for c in doc.get("checks") or [] if c.get("level") in ("block", "warn") and c.get("fix")]
        bios = bios_generic()
        self.set_text("#post-checks", "\n".join(self._stick_checks(res or {})).rstrip("\n"))
        self._audio_section(res or {})
        lines = [""]
        lines += [f"[b {C_ACC}]" + L("1. IMPOSTA IL BIOS DI QUESTO COMPUTER", "1. SET UP THIS COMPUTER'S BIOS") + "[/]",
                 L("   Riavvia e premi subito Canc, F2, F10 o Esc (dipende dalla marca) per entrare nel BIOS.",
                   "   Restart and immediately press Del, F2, F10 or Esc (depends on the brand) to enter the BIOS.")]
        if todo:
            lines.append(L("   [b]Per il tuo computer in particolare:[/b]", "   [b]For your computer in particular:[/b]"))
            lines += [f"   {b} {escape(str(c['title']))}: {escape(str(c['fix']))}" for c in todo]
            lines.append(L("   [b]In generale:[/b]", "   [b]In general:[/b]"))
        width = max(len(k) for k, _ in bios)
        lines += [f"   {b} {escape(k):<{width}}  {a} {escape(v)}" for k, v in bios]
        lines.append(f"   [{C_DIM}]" + L("Non tutte le voci esistono in ogni BIOS: imposta quelle che trovi.",
                                         "Not every option exists in every BIOS: set the ones you find.") + "[/]")
        lines += L([
            "",
            f"[b {C_ACC}]2. AVVIA DALLA CHIAVETTA[/]",
            "   Lascia inserita la chiavetta appena preparata e, all'accensione, apri il menu di avvio",
            "   (F12, F11, F8 o Esc). Scegli la voce [b]UEFI[/b] con il nome della chiavetta.",
            f"   Compare OpenCore {a} scegli la voce di macOS (Base System / Install macOS).",
            "",
            f"[b {C_ACC}]3. INSTALLA macOS[/]",
            f"   {b} Utility Disco {a} Vista {a} Mostra tutti i dispositivi {a} seleziona il disco intero",
            "     e inizializzalo come [b]APFS[/b] con schema [b]Mappa partizioni GUID[/b].",
            f"     [{C_WARN}]Attenzione: questo cancella il disco scelto (Windows compreso).[/]",
            f"   {b} Poi «Reinstalla macOS»: serve Internet con il [b]cavo di rete[/b]. Il computer si",
            "     riavvia più volte: ogni volta riparti dalla chiavetta e scegli il disco appena creato.",
            "",
            f"[b {C_ACC}]4. A INSTALLAZIONE FINITA[/]",
            "   Per avviare macOS senza chiavetta va copiata la cartella EFI sul disco interno:",
            "   è spiegato, con la mappatura delle porte USB, nel file POST_INSTALL.md di HackMate",
            "   (github.com/hackmatelabs/hackmate).",
        ], [
            "",
            f"[b {C_ACC}]2. BOOT FROM THE STICK[/]",
            "   Leave the stick you just prepared plugged in and, at power-on, open the boot menu",
            "   (F12, F11, F8 or Esc). Pick the [b]UEFI[/b] entry with the name of the stick.",
            f"   OpenCore appears {a} pick the macOS entry (Base System / Install macOS).",
            "",
            f"[b {C_ACC}]3. INSTALL macOS[/]",
            f"   {b} Disk Utility {a} View {a} Show All Devices {a} select the whole disk",
            "     and erase it as [b]APFS[/b] with the [b]GUID Partition Map[/b] scheme.",
            f"     [{C_WARN}]Warning: this erases the chosen disk (Windows included).[/]",
            f"   {b} Then \"Reinstall macOS\": it needs the Internet over a [b]network cable[/b]. The computer",
            "     restarts several times: each time boot from the stick again and pick the new disk.",
            "",
            f"[b {C_ACC}]4. WHEN THE INSTALLATION IS DONE[/]",
            "   To boot macOS without the stick, the EFI folder must be copied to the internal disk:",
            "   this is explained, together with USB port mapping, in HackMate's POST_INSTALL.md file",
            "   (github.com/hackmatelabs/hackmate).",
        ])
        self.set_text("#post-steps", "\n".join(lines))

    @work(thread=True, exclusive=True, group="report")
    def save_report(self, part: str = "", fstype: str = "vfat") -> None:
        self.app.call_from_thread(self.set_text, "#post-msg", f"{self.sym.badge('wait')} " + L("Salvo il rapporto...", "Saving the report..."))
        if not hs.REPORT_DIR.is_dir():
            hs.probe_hardware()
        if part:
            ok, msg = hs.copy_report_to_stick(hs.REPORT_DIR, part, fstype)
        else:
            ok, msg = hs.copy_report_to_stick(hs.REPORT_DIR, getattr(self, "_report_part", ""))
        self.app.call_from_thread(self.set_text, "#post-msg",
                                  f"{self.sym.badge('ok' if ok else 'warn')} {escape(msg)}")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id
        app = self.app
        if bid == "report":
            if getattr(self, "_report_part", ""):
                self.save_report()          # sulla chiavetta appena preparata
            else:                           # nessuna chiavetta preparata: una qualsiasi, scelta da chi usa la live
                pick_save_target(app, L("Su quale chiavetta salvo il rapporto?", "Which stick should I save the report to?"),
                                 lambda t: self.save_report(t["part"], t.get("fstype") or "vfat"))
        elif bid == "fix-revert":
            self.ask_fix_revert()
        elif bid in ("audio-apply", "audio-revert"):
            self.ask_audio(bid == "audio-apply")
        elif bid == "hackmate":
            app.start_tool()  # type: ignore[attr-defined]
        elif bid == "restart":
            hs.write(hs.RUN / "guide-stage", "")
            self.goto(0)
        elif bid == "primary":
            app.ask_power(EXIT_POWEROFF)  # type: ignore[attr-defined]
        elif bid == "reboot":
            app.ask_power(EXIT_REBOOT)  # type: ignore[attr-defined]


class AssistScreen(StepScreen):
    """Modalità assistita: una persona di fiducia segue questo computer dalla sua console (vedi hmlassist.py)."""

    INDEX = -1
    BINDINGS = [Binding("escape", "back", show=False)]

    def heading(self) -> str:
        return L("Modalità assistita: una persona di fiducia ti segue a distanza",
                 "Assisted mode: someone you trust follows you remotely")

    def body(self) -> ComposeResult:
        yield Static("", id="as-status", classes="banner")
        yield Static("", id="as-code", classes="card hidden")
        yield Static("", id="as-text", classes="lead")

    def actions(self) -> ComposeResult:
        yield Button(f"{self.sym.back} " + L("Torna alla guida", "Back to the guide"), id="back")
        yield Button(L("Avvia l'assistenza", "Start assisted mode"), id="primary", variant="primary")
        yield Button(L("Indirizzo", "Address"), id="address")
        yield Button(L("Interrompi", "Stop"), id="stop", variant="error", classes="hidden")

    def on_mount(self) -> None:
        self._busy = ""
        self.show()
        super().on_mount()
        self.set_interval(1, self.show)

    def show(self) -> None:
        s, st = self.sym, hassist.stato()
        b = escape(s.bullet)
        on = bool(st)
        try:
            banner, code = self.query_one("#as-status", Static), self.query_one("#as-code", Static)
            for bid, hidden in (("#primary", on), ("#address", on), ("#stop", not on)):
                btn = self.query_one(bid, Button)
                btn.set_class(hidden, "hidden")
                btn.disabled = bool(self._busy)
        except NoMatches:
            return
        banner.remove_class("ok", "warn", "block")
        code.set_class(st.get("fase") != "attesa", "hidden")
        if self._busy:
            banner.update(f"{s.badge('wait')} {escape(self._busy)}")
            return
        if not on:
            where = hassist.indirizzo()
            banner.update(f"{s.badge('todo')} " + L("L'assistenza è spenta. Portalino: ", "Assisted mode is off. Portal: ")
                          + (escape(where) if where else L("da indicare", "not set")))
            self.set_text("#as-text", "\n".join(L([
                "Usala solo con una persona che conosci e con cui stai parlando adesso.",
                "",
                f"{b} Ti do un codice nuovo: lo detti a chi ti aiuta, che lo scrive nella sua console.",
                f"{b} Vede il rapporto dell'hardware, i dischi (nomi e dimensioni), i registri e gli errori, e lo",
                "  schermo di HackMate e di Stambha. Non può leggere i tuoi documenti.",
                f"{b} Può chiederti di aprire un passo o uno strumento: ogni volta decidi tu, da qui.",
                f"{b} Cancellare dischi, password e licenze restano a te, con questa tastiera. Solo se accetti",
                "  il controllo completo, con una domanda a parte, può eseguire comandi da solo.",
                f"{b} Numeri di serie, indirizzi di rete e nome del Wi-Fi vengono tolti prima di partire.",
                f"{b} Con F10 interrompi in qualsiasi momento. Se hai acceso il controllo completo, l'unica interruzione",
                "  sicura è spegnere il computer o staccare la rete.",
            ], [
                "Use it only with someone you know and are talking to right now.",
                "",
                f"{b} You get a new code: read it out to your helper, who types it in their console.",
                f"{b} They see the hardware report, the disks (names and sizes), logs and errors, and the",
                "  HackMate and Stambha screens. They cannot read your documents.",
                f"{b} They can ask you to open a step or a tool: you decide each time, from here.",
                f"{b} Erasing disks, passwords and licences stay with you, on this keyboard. Only if you",
                "  accept full control, with a separate question, can they run commands themselves.",
                f"{b} Serial numbers, network addresses and the Wi-Fi name are removed before sending.",
                f"{b} Press F10 to stop at any time. If you turned full control on, the only safe way to stop is to",
                "  power off the computer or unplug the network.",
            ])))
            return
        who = escape(st.get("chi") or "")
        if st.get("errore"):
            banner.update(f"{s.badge('warn')} " + L("Il portalino non risponde: riprovo da solo.",
                                                    "The portal is not answering: I keep trying.")
                          + f"\n{escape(st['errore'])}")
            banner.add_class("warn")
        elif st.get("fase") == "collegato":
            banner.update(f"{s.badge('ok')} " + L(f"[b]{who}[/b] ti sta seguendo.", f"[b]{who}[/b] is following you."))
            banner.add_class("ok")
        else:
            banner.update(f"{s.badge('wait')} " + L("Aspetto che la persona si colleghi...",
                                                    "Waiting for the person to connect..."))
        code.update(L("Detta questo codice a chi ti aiuta:", "Read this code out to your helper:")
                    + f"\n\n    [b]{escape(st.get('codice', ''))}[/b]\n\n"
                    + L("Vale solo per questa volta. Non darlo a nessun altro.",
                        "It works only this time. Do not give it to anyone else."))
        lines = []
        if st.get("messaggi"):
            lines += [f"[b]{L('MESSAGGI', 'MESSAGES')}[/b]"] + [escape(m.get("testo", "")) for m in st["messaggi"][-5:]] + [""]
        if st.get("fatti"):
            lines += [f"[b]{L('CHE COSA HA CHIESTO', 'WHAT THEY ASKED FOR')}[/b]"] + [escape(x) for x in st["fatti"][-12:]]
        self.set_text("#as-text", "\n".join(lines))

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id
        if bid == "back":
            self.action_back()
        elif bid == "address":
            self.ask_address()
        elif bid == "stop":
            self.app.action_assist_stop()  # type: ignore[attr-defined]
        elif bid == "primary":
            if hassist.indirizzo():
                self.start()
            else:
                self.ask_address(then_start=True)

    def ask_address(self, then_start: bool = False) -> None:
        def got(text: str | None) -> None:
            if not text or not text.strip():
                return
            if not hassist.imposta_indirizzo(text):
                self.app.notify(L("L'indirizzo non è valido: serve https://...", "The address is not valid: https://... is needed"),
                                severity="warning")
                return
            self.show()
            if then_start:
                self.start()

        self.app.push_screen(PasswordModal(
            L("Indirizzo del portalino", "Portal address"),
            L("Scrivi l'indirizzo che ti ha dato chi ti aiuta.", "Type the address your helper gave you."),
            L("Usa questo", "Use this"), hidden=False, placeholder="https://"), got)

    @work(thread=True, exclusive=True, group="assist")
    def start(self) -> None:
        self._busy = L("Preparo il codice...", "Preparing the code...")
        self.app.call_from_thread(self.show)
        ok, msg = hassist.avvia()
        self._busy = ""
        self.app.call_from_thread(self._started, ok, msg)

    def _started(self, ok: bool, msg: str) -> None:
        self.show()
        if not ok:
            self.app.notify(msg, severity="error", timeout=10, markup=False)
        elif self.is_current:
            self.query_one("#back", Button).focus()

    def action_back(self) -> None:
        if len(self.app.screen_stack) > 2:
            self.app.pop_screen()
        else:
            self.goto(0)


def numbered(text: str) -> str:
    """Un comando di più righe con il numero davanti: una riga che va a capo non si confonde con una riga nuova."""
    lines = text.expandtabs(4).split("\n")
    return text.expandtabs(4) if len(lines) == 1 else "\n".join(f"{i:>3}  {line}" for i, line in enumerate(lines, 1))


def how_long(text: str) -> str:
    n = text.count("\n") + 1
    return L(f"{n} {'riga' if n == 1 else 'righe'}, {len(text)} caratteri", f"{n} line{'s' * (n > 1)}, {len(text)} characters")


class AssistCommandModal(ModalScreen[bool]):
    """Il sì a un comando: «Esegui» si accende solo quando si è visto fino all'ultima riga. Esc = no."""

    BINDINGS = [Binding("escape", "no", show=False),
                Binding("up", "scroll(-1)", show=False, priority=True), Binding("down", "scroll(1)", show=False, priority=True),
                Binding("pageup", "scroll(-5)", show=False, priority=True),
                Binding("pagedown", "scroll(5)", show=False, priority=True),
                Binding("left", "app.focus_previous", show=False), Binding("right", "app.focus_next", show=False)]

    def __init__(self, who: str, text: str) -> None:
        super().__init__()
        self._who, self._text = who, text

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog"):
            yield Static(L("Un comando che aspetta il tuo sì", "A command waiting for your yes"), classes="dialog-title")
            yield Static(L(f"«{self._who}» vuole eseguire ({how_long(self._text)}):",
                           f'"{self._who}" wants to run ({how_long(self._text)}):'), markup=False)
            with VerticalScroll(id="ask-text", can_focus=False):
                yield Static(numbered(self._text), markup=False)
            yield Static("", id="ask-more")
            yield Static(L("Può toccare dischi o dati. Fatti spiegare a voce che cosa fa, su quale disco e se cancella "
                           "qualcosa.",
                           "It may touch disks or data. Ask them to explain what it does, on which disk and whether it "
                           "erases anything."))
            with Horizontal(classes="dialog-actions"):
                yield Button("No", id="no")
                yield Button(L("Esegui", "Run it"), id="yes", variant="error", disabled=True)

    def on_mount(self) -> None:
        self.query_one("#no", Button).focus()
        self.set_interval(0.2, self._look)

    def _look(self) -> None:
        box = self.query_one("#ask-text", VerticalScroll)
        if not box.size.height:
            return
        left = round(box.max_scroll_y - box.scroll_y)
        self.query_one("#ask-more", Static).update(
            L(f"↓ continua: altre {left} righe. Scorri con ↓ fino in fondo.",
              f"↓ continues: {left} more lines. Scroll with ↓ to the end.") if left > 0 else
            L("Fine del comando.", "End of the command."))
        if left <= 0:
            self.query_one("#yes", Button).disabled = False

    def action_scroll(self, lines: int) -> None:
        self.query_one("#ask-text", VerticalScroll).scroll_relative(y=lines, animate=False)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.dismiss(event.button.id == "yes")

    def action_no(self) -> None:
        self.dismiss(False)


class AssistCommandsScreen(ModalScreen[None]):
    """Il controllo completo è acceso: qui si vede ogni comando di chi assiste. I comandi partono solo finché questo
    riquadro è sullo schermo (hmlassist.mostra), quindi per usare la guida il controllo si toglie."""

    BINDINGS = [Binding("up", "scroll(-3)", show=False), Binding("down", "scroll(3)", show=False),
                Binding("pageup", "scroll(-15)", show=False), Binding("pagedown", "scroll(15)", show=False)]

    def __init__(self) -> None:
        super().__init__()
        self._shown = ""

    def compose(self) -> ComposeResult:
        with Vertical(id="cmd-box"):
            yield Static("", id="cmd-title", classes="dialog-title")
            with VerticalScroll(id="cmd-scroll", can_focus=False):
                yield Static("", id="cmd-text")
            yield Static("", id="cmd-more", markup=False)
            yield Static(L("Interruzione sicura: spegni il computer o stacca la rete.",
                           "Safe way to stop: power off the computer or unplug the network."))
            with Horizontal(classes="dialog-actions"):
                yield Button(L("Togli il controllo completo", "Withdraw full control"), id="off", variant="error")
                yield Button(L("Interrompi (F10)", "Stop (F10)"), id="stop")

    def on_mount(self) -> None:
        self.set_interval(0.3, self._look)

    def show(self, st: dict) -> None:
        who = escape(st.get("chi") or "?")
        lines = []
        for v in (st.get("comandi") or {}).get("voci") or []:
            text = v.get("testo", "")
            head = f"({how_long(text)})\n" if "\n" in text else ""
            lines.append(f"[b]{escape(v.get('ora', ''))}  $ {head}{escape(numbered(text))} [/b]")
            if v.get("uscita"):             # la barra: una risposta non può sembrare un comando
                lines += ["│ " + escape(r) for r in v["uscita"].rstrip().split("\n")]
            lines += [f"[{C_WARN}]" + (escape(v["esito"]) if v.get("esito") else L("in corso...", "running...")) + "[/]", ""]
        text = "\n".join(lines) or L("Ancora nessun comando.", "No command yet.")
        try:
            self.query_one("#cmd-title", Static).update(
                L(f"CONTROLLO COMPLETO ACCESO: «{who}» può eseguire comandi su questo computer",
                  f'FULL CONTROL ON: "{who}" can run commands on this computer'))
            if text != self._shown:
                box = self.query_one("#cmd-scroll", VerticalScroll)
                follow = not self._shown or box.scroll_y >= box.max_scroll_y - 1    # chi sta rileggendo resta dov'è
                self._shown = text
                self.query_one("#cmd-text", Static).update(text)
                if follow:
                    box.scroll_end(animate=False)
        except NoMatches:
            return

    def _look(self) -> None:
        box = self.query_one("#cmd-scroll", VerticalScroll)
        up, down = round(box.scroll_y), round(box.max_scroll_y - box.scroll_y)
        self.query_one("#cmd-more", Static).update("   ".join(
            [L(f"↑ continua sopra: {up} righe", f"↑ continues above: {up} lines")] * (up > 0)
            + [L(f"↓ continua sotto: {down} righe", f"↓ continues below: {down} lines")] * (down > 0)))

    def action_scroll(self, lines: int) -> None:
        self.query_one("#cmd-scroll", VerticalScroll).scroll_relative(y=lines, animate=False)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "stop":
            self.app.action_assist_stop()  # type: ignore[attr-defined]
        else:
            event.button.disabled = True        # il riquadro si chiude quando l'agente ha spento davvero
            hassist.rispondi(tipo="comandi-fine")


# --------------------------------------------------------------------------
# Applicazione
# --------------------------------------------------------------------------

class LanguageScreen(Screen):
    """La primissima schermata: Italiano o English. È l'unica scritta in
    entrambe le lingue, perché ancora non si sa quale parla l'utente."""

    def compose(self) -> ComposeResult:
        yield Static("[b]HackMate-Live[/b]", id="trail")
        with Vertical(id="lang-wrap"):
            with Vertical(id="lang-box"):
                yield Static("Lingua  /  Language", classes="dialog-title")
                yield Static("Scegli la lingua con le frecce e premi Invio.\n"
                             "Choose your language with the arrow keys and press Enter.")
                yield OptionList(*[Option(name, id=code) for code, name in LANGS], id="lang-list")
                yield Static("Si può cambiare anche dopo.  /  You can change it later.", classes="note")
        yield Static("Frecce + Invio   /   Arrow keys + Enter", id="hint")

    def on_mount(self) -> None:
        lst = self.query_one("#lang-list", OptionList)
        lst.highlighted = 0
        lst.focus()

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        self.app.language_picked(event.option.id or "it")  # type: ignore[attr-defined]


SCREENS = [WelcomeScreen, NetScreen, HwScreen, UsbScreen, GoScreen]


class Guide(App):
    CSS = CSS
    ENABLE_COMMAND_PALETTE = False
    BINDINGS = [
        Binding("f2", "keyboard", "Keyboard", priority=True),
        Binding("f9", "menu", "Menu", priority=True),
        Binding("ctrl+q", "menu", "Menu", show=False, priority=True),
        Binding("f10", "assist_stop", "Stop assistance", show=False, priority=True),
    ]

    def __init__(self) -> None:
        super().__init__()
        self.text_mode = hs.text_mode()
        if self.text_mode:
            use_console_palette()
        self.sym = Sym(self.text_mode)
        self.state = hs.load_state()
        self._assist_seen: set = set()      # richieste già mostrate (il 'rid' dato dall'agente)
        self._assist_dialog: tuple[str, ModalScreen] | None = None      # la domanda aperta adesso, e di quale richiesta è
        self._assist_msg: int | None = None  # numero dell'ultimo messaggio mostrato
        self._assist_on = False
        self._assist_loose = False         # e i comandi non erano in un cgroup
        self._assist_control = False        # il controllo completo è stato acceso, in questo collegamento o prima

    # -- utilità -------------------------------------------------------------

    def keymap_code(self) -> str:
        return hs.current_keymap()

    def keymap_label(self) -> str:
        code = hs.current_keymap()
        return dict(hs.KEYMAPS).get(code, code)

    def goto(self, index: int) -> None:
        index = max(0, min(index, len(SCREENS) - 1))
        self.state["step"] = index
        hs.save_state(self.state)
        self.switch_screen(SCREENS[index]())

    def finish(self, code: int) -> None:
        hs.save_state(self.state)
        self.exit(result=code)

    def start_tool(self, route: str = "") -> None:
        """Chiude la guida per avviare lo strumento della strada scelta."""
        if route in hs.ROUTES:
            self.state["route"] = route
        if route_of(self) != "stambha":
            self.finish(EXIT_HACKMATE)
            return
        # hml-run-stambha legge da qui la chiavetta scelta; senza, la chiede Stambha.
        target = self.state.get("target") or {}
        hs.write(hs.STAMBHA_TARGET, str(target.get("dev") or "") + "\n")
        self.finish(EXIT_STAMBHA)

    def on_mount(self) -> None:
        if self.text_mode:
            self.screen.add_class("textmode")
        if lang_chosen():
            self.push_screen(self._first_screen())
        else:
            self.push_screen(LanguageScreen())
        self.set_interval(1, self.assist_tick)
        # aperta dopo l'installatore grafico della voce di avvio (hml-session): quello che la pagina ha chiesto chiudendosi
        way = graphic_request()
        if way and way != "guida":
            self.set_timer(0.3, lambda: apply_graphic_request(self, way))

    def _first_screen(self) -> Screen:
        if hs.read(hs.RUN / "guide-stage") == "post":
            # Quale strumento è appena stato chiuso lo dice hml-session: vale
            # anche quando è partito dal menu di recupero, senza passare di qui.
            last = hs.read(hs.RUN / "last-tool").strip()
            if last in hs.ROUTES:
                self.state["route"] = last
            return PostScreen()
        step = self.state.get("step", 0)
        if not isinstance(step, int) or not 0 <= step < len(SCREENS):
            step = 0
        # Dopo un riavvio del terminale si riparte dal passo in corso, ma mai
        # direttamente dalle istruzioni finali senza una chiavetta scelta.
        if step == 4 and not self.state.get("target"):
            step = 3
        return SCREENS[step]()

    # -- lingua --------------------------------------------------------------

    def language_picked(self, code: str) -> None:
        """Scelta iniziale della lingua (dalla LanguageScreen)."""
        set_lang(code)
        hs.log(f"lingua scelta: {get_lang()}")
        self.switch_screen(self._first_screen())
        if get_lang() == "en" and hs.current_keymap() == "it":
            # Chi sceglie l'inglese raramente ha una tastiera italiana: meglio
            # chiederlo subito che scoprirlo scrivendo la password del Wi-Fi.
            self.set_timer(0.3, lambda: self.action_keyboard(suggest="us"))

    def action_language(self) -> None:
        if isinstance(self.screen, (ModalScreen, LanguageScreen)):
            return
        current = get_lang()

        def chosen(code: str | None) -> None:
            if not code or code == current:
                return
            set_lang(code)
            hs.log(f"lingua cambiata: {get_lang()}")
            # Si ridisegna il passo in corso nella nuova lingua.
            if isinstance(self.screen, PostScreen):
                self.switch_screen(PostScreen())
            else:
                self.goto(self.state.get("step", 0) if isinstance(self.state.get("step"), int) else 0)

        self.push_screen(ChoiceModal("Lingua  /  Language", list(LANGS), current=current), chosen)

    def push_screen(self, screen, *args, **kwargs):  # type: ignore[override]
        if self.text_mode:
            screen.add_class("textmode")
        return super().push_screen(screen, *args, **kwargs)

    def switch_screen(self, screen):  # type: ignore[override]
        if self.text_mode and not isinstance(screen, str):
            screen.add_class("textmode")
        return super().switch_screen(screen)

    # -- azioni globali ------------------------------------------------------

    def action_keyboard(self, suggest: str = "") -> None:
        if isinstance(self.screen, (ModalScreen, LanguageScreen)):
            return
        current = hs.current_keymap()

        def chosen(code: str | None) -> None:
            if not code or code == current:
                return
            hs.set_keymap(code)
            if self.text_mode:
                self.notify(L("Tastiera", "Keyboard") + f": {self.keymap_label()}", timeout=3)
                if isinstance(self.screen, WelcomeScreen):
                    self.screen._label_keyboard()
            else:
                # Nel terminale grafico la tastiera si cambia riavviandolo:
                # la guida riparte dallo stesso passo.
                self.finish(EXIT_RESTART)

        self.push_screen(ChoiceModal(
            L("Che tastiera stai usando?", "Which keyboard are you using?"), list(hs.KEYMAPS),
            L("Serve per scrivere correttamente la password del Wi-Fi e i simboli come  /  e  -",
              "Needed to type the Wi-Fi password and symbols such as  /  and  -  correctly"),
            suggest or current), chosen)

    def action_menu(self) -> None:
        if isinstance(self.screen, (ModalScreen, LanguageScreen)):
            return
        choices = [
            ("stay", L("Torna alla guida", "Back to the guide")),
            ("un-processore", cpu_rescue_name()),
            ("pause", wait_name()),
            ("first", L("Ricomincia la guida dal primo passo", "Restart the guide from the first step")),
            ("lang", "Lingua / Language: " + lang_name()),
            ("hackmate", L("Avvia subito HackMate (salta la guida)", "Start HackMate now (skip the guide)")),
            ("stambha", L("Avvia subito Stambha, per macOS 27 (salta la guida)",
                          "Start Stambha now, for macOS 27 (skip the guide)")),
            ("anathema", L("Rapporto hardware per Anathema (macOS 27, ricerca)",
                           "Hardware report for Anathema (macOS 27, research)")),
            ("anathema-build", L("Anathema: costruisci macOS 27 sul disco fisso (ricerca)",
                                 "Anathema: build macOS 27 on the hard disk (research)")),
            ("shell", L("Apri una shell di root (per esperti)", "Open a root shell (for experts)")),
            ("assist", L("Modalità assistita: fatti seguire a distanza", "Assisted mode: get remote help")),
            ("reboot", L("Riavvia il computer", "Reboot the computer")),
            ("poweroff", L("Spegni il computer", "Power off the computer")),
            ("soloefi", L("Solo la cartella EFI di OpenCore, o controlla una EFI (per chi ha già macOS)",
                          "Only the OpenCore EFI folder, or check an EFI (if you already have macOS)")),
            ("macos-disco", L("Apri il disco di macOS in sola lettura (poi la shell di root)",
                              "Open the macOS disk read-only (then the root shell)")),
            ("aggiorna-m27", update_name()),
        ]
        if graphic_installer_available():
            choices.insert(1, ("grafica", L("Grafica completa: tutta la guida nell'installatore grafico",
                                            "Full graphics: the whole guide in the graphical installer")))
            choices.insert(2, ("grafica-semplice", L("Installatore semplice di macOS 27 Golden Gate (Anatema), in grafica",
                                                     "Simple installer of macOS 27 Golden Gate (Anatema), graphical")))
        if hana.assist_available():
            choices.append(("assist-mac", assist_mac_name()))

        def chosen(key: str | None) -> None:
            if key == "first":
                hs.write(hs.RUN / "guide-stage", "")
                self.goto(0)
            elif key == "assist":
                if not isinstance(self.screen, AssistScreen):
                    self.set_timer(0.1, lambda: self.push_screen(AssistScreen()))
            elif key == "lang":
                self.set_timer(0.1, self.action_language)
            elif key in ("hackmate", "stambha"):
                if key != route_of(self):
                    self.state.pop("target", None)
                self.start_tool(key)
            elif key == "anathema":
                self.set_timer(0.1, lambda: self.push_screen(AnathemaModal()))
            elif key == "assist-mac":
                self.set_timer(0.1, self.assist_mac)
            elif key == "un-processore":
                self.notify(L("Cerco i dischi con macOS 27…", "Looking for disks with macOS 27…"), timeout=5)
                self.cpu_rescue()
            elif key == "macos-disco":
                self.notify(L("Cerco macOS sui dischi…", "Looking for macOS on the disks…"), timeout=5)
                self.macos_disk()
            elif key == "pause":
                self.notify(L("Cerco i dischi con macOS 27…", "Looking for disks with macOS 27…"), timeout=5)
                self.wait_choice()
            elif key == "aggiorna-m27":
                self.notify(L("Cerco i dischi con macOS 27…", "Looking for disks with macOS 27…"), timeout=5)
                self.update_scan()
            elif key == "anathema-build":
                self.set_timer(0.1, lambda: self.push_screen(AnathemaScreen()))
            elif key == "soloefi":
                if not isinstance(self.screen, SoloEfiScreen):
                    self.set_timer(0.1, lambda: self.push_screen(SoloEfiScreen()))
            elif key == "grafica":
                self.set_timer(0.1, self.open_graphic)
            elif key == "grafica-semplice":
                self.set_timer(0.1, lambda: self.open_graphic(GRAPHIC_SIMPLE))
            elif key == "shell":
                self.finish(EXIT_SHELL)
            elif key == "reboot":
                self.ask_power(EXIT_REBOOT)
            elif key == "poweroff":
                self.ask_power(EXIT_POWEROFF)

        self.push_screen(ChoiceModal("Menu", choices), chosen)

    def open_graphic(self, page: str = "") -> None:
        """«Grafica completa» del menu F9: l'installatore grafico per tutto (lingua, rete, computer, strade, installazione,
        dopo, assistenza); con page=GRAPHIC_SIMPLE l'installatore semplice di macOS 27. Quando si chiude si torna qui, o
        si fa quello che la pagina ha chiesto."""
        rc = open_graphic_installer(self, page)
        way = graphic_request()
        if way and way != "guida":
            apply_graphic_request(self, way)
        elif rc != 0:
            self.notify(L("L'installatore grafico non è partito su questo schermo: continua da qui.",
                          "The graphical installer did not start on this screen: carry on from here."), timeout=8)

    # -- assistenza a distanza per un macOS 27 già installato ---------------------

    def assist_mac(self) -> None:
        """Copia HackMate Assistenza su una chiavetta FAT32/exFAT: dal macOS 27 che c'è già si trascina in Applicazioni.
        Si potrebbe scrivere direttamente in quel disco, ma toccarlo mentre ha i dati di qualcuno è un rischio inutile."""
        title = assist_mac_name()
        pick_save_target(self, title, lambda t: self._assist_mac_copy(t["part"], t.get("fstype") or "vfat"), L(
            f"Ci metto HackMate Assistenza, nella cartella «{hana.ASSIST_FOLDER}». Poi, da macOS 27, trascinala in Applicazioni "
            "e aprila con un doppio clic. Sulla chiavetta non viene cancellato nulla.",
            f'HackMate Assistenza goes in the "{hana.ASSIST_FOLDER}" folder. Then, from macOS 27, drag it into Applications and '
            "double-click it. Nothing on the stick is erased."), ask=True)

    @work(thread=True, exclusive=True, group="assist-mac")
    def _assist_mac_copy(self, part: str, fstype: str) -> None:
        ok, msg = hana.copy_assist(part, fstype)
        self.call_from_thread(self.notify, msg, timeout=15, severity="information" if ok else "error")

    # -- il disco di macOS installato, in sola lettura (come «Apri il disco di macOS» nel terminale della grafica) --

    @work(thread=True, exclusive=True, group="macos-disco")
    def macos_disk(self) -> None:
        import hmlmacosdisco
        r = hmlmacosdisco.Disco().apri()
        self.call_from_thread(self._macos_disk_say, r, hmlmacosdisco.spiegazione(r))

    def _macos_disk_say(self, r: dict, text: str) -> None:
        title = L("Il disco di macOS", "The macOS disk")
        if not r.get("ok"):
            self.push_screen(ChoiceModal(title, [("ok", L("Ho capito", "OK"))], escape(text)))
            return
        text += "\n\n" + L(f"Per entrarci: «Apri la shell di root», poi  cd {r['cartella']}\nResta aperto fino al riavvio.",
                            f"To go in: «Open the root shell», then  cd {r['cartella']}\nIt stays open until the reboot.")

        def chosen(key: str | None) -> None:
            if key == "shell":
                self.finish(EXIT_SHELL)
        self.push_screen(ChoiceModal(title, [("shell", L("Apri la shell di root", "Open the root shell")),
                                             ("ok", L("Torna alla guida", "Back to the guide"))], escape(text)), chosen)

    # -- macOS 27 non parte? torna a un processore -------------------------------

    @work(thread=True, exclusive=True, group="cpu-uno")
    def cpu_rescue(self) -> None:
        """Cerca i dischi con macOS 27 (anche installati con la 1.12) e, dopo una conferma, li riporta a un processore."""
        busy = hana.running()
        disks = [] if busy else hana.cpu_disks()
        self.call_from_thread(self._cpu_rescue_ask, disks, busy, [] if busy else hana.cpu_damaged())

    def _cpu_rescue_ask(self, disks: list[dict], busy: bool, damaged: list[dict] | None = None) -> None:
        title = cpu_rescue_name()
        ok = L("Ho capito", "OK")

        def name(d: dict) -> str:
            return escape(" ".join(x for x in (d["dev"], d.get("model") or "", f"({hs.human_size(int(d['size']))})"
                                               if d.get("size") else "") if x))

        def say(text: str) -> None:
            self.push_screen(ChoiceModal(title, [("ok", ok)], text))

        def go(d: dict) -> None:
            if "sure" in d:             # la partizione di avvio non si apre: prima la riparazione, detta per nome
                self.push_screen(ConfirmModal(title, L(
                    f"La partizione di avvio (EFI) su {name(d)} è rovinata: può succedere dopo un blocco.\n\n",
                    f"The boot partition (EFI) on {name(d)} is damaged: it can happen after a hang.\n\n") + L(
                    "Dentro ho trovato il caricatore di macOS 27. Prima ne salvo una copia su questa chiavetta: senza la copia "
                    "non tocco niente. Poi la riparo: rimetto io i pezzi di cui sono certo (settore di avvio, tabella dei "
                    "file), il resto lo fa fsck.fat, che può togliere pezzi già persi del caricatore. Scrivo solo su quella "
                    "partizione, non sui tuoi file. Alla fine macOS 27 parte con un solo processore. Non serve Internet.",
                    "Inside I found macOS 27's loader. First I save a copy of it on this stick: without the copy I touch "
                    "nothing. Then I repair it: I put back the pieces I am certain of (boot sector, file table) and fsck.fat "
                    "does the rest; it may drop pieces of the loader already lost. I write only on that partition, not on "
                    "your files. At the end macOS 27 starts with one processor. No Internet needed."),
                    L("Ripara e torna a un processore", "Repair and go back to one processor")),
                    lambda yes: self.cpu_rescue_do(d["dev"]) if yes else None)
                return
            self.push_screen(ConfirmModal(title, L(
                f"Il macOS 27 su {name(d)} partirà con un solo processore: più lento, ma più prudente.\n\nCambio soltanto "
                "questa scelta nella partizione di avvio: i tuoi file, i programmi e i driver restano come sono. Non serve "
                "Internet.",
                f"The macOS 27 on {name(d)} will start with one processor: slower, but more careful.\n\nI change only this "
                "choice in the boot partition: your files, programs and drivers stay as they are. No Internet needed.")
                + "\n\n" + hana.repair_note(),
                L("Torna a un processore", "Go back to one processor")),
                lambda yes: self.cpu_rescue_do(d["dev"]) if yes else None)
        slow = [d for d in disks if d.get("cpus") == "1" and not d.get("try")]
        fast = [d for d in disks if d not in slow] + [d for d in damaged or [] if d["sure"]]
        unread = [d for d in damaged or [] if not d["sure"]]
        if busy:
            say(L("Una costruzione o un'installazione è in corso: aspetta che finisca.",
                  "A build or an installation is running: wait until it is done."))
        elif len(fast) == 1:
            go(fast[0])
        elif fast:
            self.push_screen(ChoiceModal(title, [(str(i), name(d) + (L(": partizione di avvio rovinata",
                                                                       ": damaged boot partition") if "sure" in d else ""))
                                                 for i, d in enumerate(fast)],
                                         L("Su quale disco?", "On which disk?")),
                             lambda key: go(fast[int(key)]) if key else None)
        elif unread:
            say(L(f"La partizione di avvio (EFI) su {', '.join(name(d) for d in unread)} è rovinata e non è certo com'era. Può "
                  "essere quella di macOS 27, ma anche di un altro macOS: non la tocco. Fatti seguire a distanza (F9 → Modalità "
                  "assistita) o installa di nuovo macOS 27.",
                  f"The boot partition (EFI) on {', '.join(name(d) for d in unread)} is damaged and it is not certain how it "
                  "was. It may be macOS 27's, but also another macOS's: I leave it alone. Get remote help (F9 → Assisted mode) or install macOS 27 again."))
        elif slow:
            say(L(f"macOS 27 parte già con un solo processore ({', '.join(name(d) for d in slow)}): il problema è un altro. "
                  "Fatti seguire a distanza (F9 → Modalità assistita) o prova a installare di nuovo.",
                  f"macOS 27 already starts with one processor ({', '.join(name(d) for d in slow)}): the problem is "
                  "something else. Get remote help (F9 → Assisted mode) or try installing again."))
        else:
            say(L("Non trovo dischi con macOS 27 e il caricatore di Anathema. Collega il disco e riprova.",
                  "I find no disks with macOS 27 and Anathema's loader. Connect the disk and try again."))

    @work(thread=True, exclusive=True, group="cpu-uno")
    def cpu_rescue_do(self, dev: str) -> None:
        done, msg = hana.cpu_back(dev)
        if done:
            msg += " " + L("Ora riavvia (F9 → Riavvia il computer) e togli la chiavetta.",
                           "Now restart (F9 → Reboot the computer) and unplug the stick.")
        self.call_from_thread(self.push_screen, ChoiceModal(cpu_rescue_name(), [("ok", L("Ho capito", "OK"))], escape(msg)))

    # -- la correzione delle pause dello schermo, tolta o rimessa ----------------

    @work(thread=True, exclusive=True, group="cpu-uno")
    def wait_choice(self) -> None:
        busy = hana.running()
        self.call_from_thread(self._wait_ask, [] if busy else hana.wait_disks(), busy)

    def _wait_ask(self, disks: list[dict], busy: bool) -> None:
        title, known = wait_name(), [d for d in disks if d.get("attesa") in ("corretta", "originale")]

        def name(d: dict) -> str:
            return escape(" ".join(x for x in (d["dev"], d.get("model") or "", f"({hs.human_size(int(d['size']))})"
                                               if d.get("size") else "") if x))

        def go(d: dict) -> None:
            off = d["attesa"] == "corretta"
            text = L(
                f"Il macOS 27 su {name(d)} ha la nostra correzione, che toglie le pause di 10 secondi quando apri un programma.\n\n"
                "Se con più processori lo schermo si ferma e non riparte, torna prima a un processore (è la voce qui sopra nel menu F9). "
                "Togliere la correzione si può provare dopo: non è detto che basti, e le pause torneranno. Puoi rimetterla da qui quando vuoi.",
                f"The macOS 27 on {name(d)} has our fix, which removes the 10-second pauses when you open a program.\n\n"
                "If with more than one processor the screen stops and does not come back, first go back to one processor (the entry above "
                "in the F9 menu). Removing the fix can be tried after that: it may not be enough, and the pauses will return. You can put it back from here at any time.") if off else L(
                f"Il macOS 27 su {name(d)} non ha la nostra correzione: aprendo un programma lo schermo può fermarsi 10 secondi. "
                "La rimetto?",
                f"The macOS 27 on {name(d)} does not have our fix: opening a program may freeze the screen for 10 seconds. "
                "Shall I put it back?")
            text += "\n\n" + L("Cambio soltanto questo nella partizione di avvio: i tuoi file restano come sono. Non serve Internet.",
                               "I change only this in the boot partition: your files stay as they are. No Internet needed.")
            self.push_screen(ConfirmModal(title, text + "\n\n" + hana.repair_note(),
                                          L("Togli la correzione", "Remove the fix") if off else L("Rimetti la correzione", "Put the fix back")),
                             lambda yes: self.wait_do(d["dev"], "originale" if off else "corretta") if yes else None)
        if len(known) == 1:
            go(known[0])
        elif known:
            self.push_screen(ChoiceModal(title, [(str(i), name(d)) for i, d in enumerate(known)], L("Su quale disco?", "On which disk?")),
                             lambda key: go(known[int(key)]) if key else None)
        else:
            self.push_screen(ChoiceModal(title, [("ok", L("Ho capito", "OK"))], L(
                "Una costruzione o un'installazione è in corso: aspetta che finisca.",
                "A build or an installation is running: wait until it is done.") if busy else L(
                "Non trovo un macOS 27 con questa correzione da togliere o da rimettere. Non ho cambiato niente.",
                "I find no macOS 27 with this fix to remove or to put back. I changed nothing.")))

    @work(thread=True, exclusive=True, group="cpu-uno")
    def wait_do(self, dev: str, want: str) -> None:
        done, msg = hana.wait_set(dev, want)
        if done:
            msg += " " + L("Ora riavvia (F9 → Riavvia il computer) e togli la chiavetta.",
                           "Now restart (F9 → Reboot the computer) and unplug the stick.")
        self.call_from_thread(self.push_screen, ChoiceModal(wait_name(), [("ok", L("Ho capito", "OK"))], escape(msg)))

    # -- aggiornare un macOS 27 già installato (hmlaggiorna) ---------------------

    def _update_say(self, text: str) -> None:
        self.push_screen(ChoiceModal(update_name(), [("ok", L("Ho capito", "OK"))], escape(text)))

    @work(thread=True, exclusive=True, group="aggiorna")
    def update_scan(self) -> None:
        busy = hana.running()
        self.call_from_thread(self._update_ask, [] if busy else hagg.dischi(), busy)

    def _update_ask(self, disks: list[dict], busy: bool) -> None:
        def name(d: dict) -> str:
            return " ".join(x for x in (d["dev"], d.get("model") or "", f"({hs.human_size(int(d['size']))})" if d.get("size") else "",
                                        f"– HackMate-Live {d['installato']}" if d.get("installato") else "") if x)
        if busy:
            self._update_say(L("Una costruzione o un'installazione è in corso: aspetta che finisca.",
                               "A build or an installation is running: wait until it is done."))
        elif not disks:
            self._update_say(L("Non trovo dischi con macOS 27 e il caricatore di Anathema. Collega il disco e riprova.",
                               "I find no disks with macOS 27 and Anathema's loader. Connect the disk and try again."))
        elif len(disks) == 1:
            self._update_look(disks[0], name(disks[0]))
        else:
            self.push_screen(ChoiceModal(update_name(), [(str(i), name(d)) for i, d in enumerate(disks)],
                                         L("Quale disco?", "Which disk?")),
                             lambda key: self._update_look(disks[int(key)], name(disks[int(key)])) if key else None)

    def _update_look(self, d: dict, name: str) -> None:
        """Secondo lo stato del disco: che cosa si può fare. Solo per aggiornare si prepara prima l'anteprima."""
        back = ("indietro", L("Torna alla versione di prima", "Go back to the previous version"))
        new, old = d.get("dopo") or "?", d.get("prima") or "?"
        if d["stato"] == "altra":
            self._update_say(L("Su quel disco c'è un aggiornamento in corso fatto da un altro programma: non lo tocco.",
                               "An update made by another program is under way on that disk: I leave it alone."))
        elif d["stato"] == "meta":
            self._update_menu(d, name, L("Un aggiornamento è rimasto a metà. Si può rimettere tutto com'era prima; se non fai niente ci "
                                         "pensa il caricatore alla prossima accensione.",
                                         "An update was left half done. Everything can be put back as it was; if you do nothing the "
                                         "loader does it at the next start."), [back])
        elif d["stato"] == "pronta":
            self._update_menu(d, name, L(f"L'aggiornamento a {new} è pronto, ma la prova non è ancora stata fatta: riavvia e fai "
                                         "partire macOS 27 da quel disco.",
                                         f"The update to {new} is ready, but the test has not been done yet: restart and start macOS 27 "
                                         "from that disk."),
                              [("indietro", L("Togli l'aggiornamento", "Remove the update"))])
        elif d["stato"] == "provata":
            self._update_menu(d, name, L(f"La partenza di prova con {new} c'è stata. macOS 27 è arrivato alla scrivania, e grafica, rete e "
                                         f"audio andavano bene? Se non scegli niente, alla prossima partenza torna {old}.",
                                         f"The test start with {new} was done. Did macOS 27 reach the desktop, and did graphics, network "
                                         f"and sound work? If you choose nothing, {old} comes back at the next start."),
                              [("tieni", L("Sì, tieni la versione nuova", "Yes, keep the new version")), back])
        else:
            self.notify(L("Preparo i file nuovi: può volerci un minuto…", "Preparing the new files: it may take a minute…"), timeout=20)
            self.update_preview(d, name)

    @work(thread=True, exclusive=True, group="aggiorna")
    def update_preview(self, d: dict, name: str) -> None:
        ok, text = hagg.anteprima(d)
        self.call_from_thread(self._update_offer, d, name, ok, text)

    def _update_offer(self, d: dict, name: str, ok: bool, text: str) -> None:
        choices = []
        if ok:
            choices.append(("prova", L("Aggiorna, con una partenza di prova", "Update, with one test start")))
            if d["stato"] == "tornata":
                choices.append(("subito", L("La prova era già andata bene: aggiorna e tieni", "The test already went well: update and keep")))
            text += "\n\n" + L(
                "Aggiorno driver e correzioni di HackMate-Live, non la versione di Anathema né macOS. I tuoi file, i programmi, le scelte e il Wi-Fi restano. Prima salvo una copia sulla "
                "chiavetta; se la corrente manca, macOS 27 torna com'era.",
                "I update HackMate-Live's drivers and fixes, not the Anathema version nor macOS. Your files, programs, choices and Wi-Fi stay. First I save a copy on the stick; if "
                "the power goes, macOS 27 goes back to how it was.")
        if d["stato"] == "confermata":
            choices.append(("indietro", L("Torna alla versione di prima", "Go back to the previous version") + f": {d.get('prima') or '?'}"))
        if not choices:
            self._update_say(text)
            return
        self._update_menu(d, name, text, choices)

    def _update_menu(self, d: dict, name: str, text: str, choices: list[tuple[str, str]]) -> None:
        do = {"prova": hagg.aggiorna, "subito": lambda disk: hagg.aggiorna(disk, prova=False), "tieni": hagg.tieni,
              "indietro": hagg.indietro}

        def chosen(key: str) -> None:
            if key in do:
                self.notify(L("Ci lavoro: non spegnere e non staccare niente…", "Working: do not power off or unplug anything…"),
                            timeout=30)
                self.update_do(do[key], d)
        self.push_screen(ChoiceModal(update_name(), choices, escape(f"{name}\n\n{text}")), chosen)

    @work(thread=True, exclusive=True, group="aggiorna")
    def update_do(self, fn, d: dict) -> None:
        _ok, msg = fn(d)
        self.call_from_thread(self._update_say, msg)

    # -- modalità assistita ----------------------------------------------------

    def assist_tick(self) -> None:
        """Una volta al secondo: avviso sullo schermo, richieste di chi assiste, messaggi."""
        st = hassist.stato()
        screen = self.screen
        if st or self._assist_on:
            for step in (s for s in self.screen_stack if isinstance(s, StepScreen)):
                who = escape(st.get("chi") or "")
                step.set_text("#hint", f"[b {C_WARN}]" + L("ASSISTENZA ATTIVA", "ASSISTED MODE ON") + (f" ({who})" if who else "")
                              + "[/]  " + L("F10: interrompi  F9: menu", "F10: stop  F9: menu") if st else step.hint())
        self._assist_on = bool(st)
        screen = self._assist_panel(st)
        self._assist_drop(st)
        screen = self.screen
        if not st:
            return
        messages = st.get("messaggi") or []
        last = messages[-1].get("n", 0) if messages else 0
        if self._assist_msg is not None:
            for m in messages:
                if m.get("n", 0) > self._assist_msg:
                    self.notify(m.get("testo", ""), title=L("Messaggio da chi ti assiste", "Message from your helper"),
                                timeout=20, markup=False)
        self._assist_msg = last
        if isinstance(screen, (ModalScreen, LanguageScreen)) and not isinstance(screen, AssistCommandsScreen):
            return                          # una domanda alla volta: questa aspetta
        guest, req = st.get("ospite") or {}, st.get("richiesta") or {}
        if guest.get("rid") and guest["rid"] not in self._assist_seen:
            self._assist_seen.add(guest["rid"])
            self._assist_ask_access(dict(guest))
        elif req.get("rid") and req["rid"] not in self._assist_seen:
            self._assist_seen.add(req["rid"])
            self._assist_ask_step(dict(req), st.get("chi") or "?")

    @staticmethod
    def _assist_waiting(st: dict) -> set:
        """Le richieste che l'agente sta aspettando adesso."""
        return {(st.get(k) or {}).get("rid") for k in ("ospite", "richiesta")} - {None, ""}

    def _assist_drop(self, st: dict) -> None:
        """Toglie dallo schermo la domanda di una richiesta scaduta, cambiata o ritirata: nessuno la può più accettare."""
        if not self._assist_dialog:
            return
        rid, modal = self._assist_dialog
        if modal not in self.screen_stack:
            self._assist_dialog = None
        elif rid not in self._assist_waiting(st) and self.screen is modal:
            self._assist_dialog = None
            self.pop_screen()               # senza risposta: l'agente ha già chiuso la richiesta
            if st:
                self.notify(L("La richiesta di chi ti assiste è scaduta o è stata ritirata.",
                              "Your helper's request expired or was withdrawn."), timeout=8)

    def _assist_ask(self, rid: str, modal: ModalScreen, answer) -> None:
        """Mostra la domanda. answer(sì) solo se la richiesta è ancora quella: lo ricontrolla comunque l'agente."""
        def done(yes: bool | None) -> None:
            self._assist_dialog = None
            if rid in self._assist_waiting(hassist.stato()):
                answer(yes is True)
        self._assist_dialog = (rid, modal)
        self.push_screen(modal, done)

    def _assist_asking(self) -> bool:
        """In cima c'è la domanda dell'assistenza aperta adesso, e nient'altro: il riquadro dei comandi sotto vale ancora."""
        return self._assist_dialog is not None and self.screen is self._assist_dialog[1]

    def _assist_panel(self, st: dict) -> Screen:
        """Il riquadro dei comandi c'è se e solo se il controllo completo è acceso. Restituisce la schermata in cima."""
        on = bool((st.get("comandi") or {}).get("attivo"))
        panel = next((s for s in self.screen_stack if isinstance(s, AssistCommandsScreen)), None)
        self._assist_control = self._assist_control or on
        self._assist_loose = self._assist_loose or on and st["comandi"].get("gruppo") is False
        if panel and not on:
            while panel in self.screen_stack:           # anche la domanda su un comando, che non vale più
                self.pop_screen()
        elif on and not panel and not isinstance(self.screen, (ModalScreen, LanguageScreen)):
            panel = AssistCommandsScreen()
            self.push_screen(panel)
        if on and panel and (self.screen is panel or self.screen_stack[-2] is panel and self._assist_asking()):
            panel.show(st)
            if panel.is_mounted:
                hassist.mostra()
        return self.screen

    def _assist_ask_access(self, guest: dict) -> None:
        def answer(yes: bool) -> None:
            hassist.rispondi(tipo="accesso", ok=yes, rid=guest["rid"],
                             impronta=hassist.impronta(guest["rid"], guest["cid"], guest["nome"]))

        name = escape(guest.get("nome") or "?")
        self._assist_ask(guest["rid"], ConfirmModal(
            L("Qualcuno chiede di assisterti", "Someone asks to assist you"),
            L(f"Si presenta come «{name}» e conosce il tuo codice.\n\n"
              "Accetta solo se è la persona con cui stai parlando in questo momento.",
              f'They call themselves "{name}" and know your code.\n\n'
              "Accept only if it is the person you are talking to right now."),
            L("Accetta", "Accept"), L("Rifiuta", "Refuse"), danger=True), answer)

    def _assist_ask_step(self, req: dict, who: str) -> None:
        step, name = req.get("passo"), dict(hassist.passi()).get(req.get("passo"), "?")

        def tell(yes: bool, **more) -> None:
            hassist.rispondi(tipo="passo", ok=yes, rid=req["rid"], **more,
                             impronta=hassist.impronta(req["rid"], step, req.get("testo", "")))

        def answer(yes: bool) -> None:
            if yes and step == "vai-pronti" and not self.state.get("target"):
                tell(False, motivo=L("Prima va scelta la chiavetta", "The stick must be chosen first"))
                return
            tell(yes)
            if yes:
                self._assist_do(step)

        if step == "comandi":
            self._assist_ask_control(who, req["rid"], tell)
            return
        if step == "comando":
            self._assist_ask(req["rid"], AssistCommandModal(who, req.get("testo", "")), tell)
            return
        extra = {
            "riavvia": L("Alla riaccensione il collegamento sarà chiuso: per riaverlo serve un codice nuovo.",
                         "After the restart the connection is closed: a new code is needed to get it back."),
            "hackmate": L("La guida lascia il posto a HackMate, che ti farà le sue domande.",
                          "The guide makes way for HackMate, which will ask its own questions."),
            "stambha": L("La guida lascia il posto a Stambha, che ti farà le sue domande.",
                         "The guide makes way for Stambha, which will ask its own questions."),
        }.get(step, L("Si apre solo la schermata: le domande restano a te.",
                      "Only the screen opens: the questions stay with you."))
        self._assist_ask(req["rid"], ConfirmModal(
            L("Richiesta di chi ti assiste", "Request from your helper"),
            L(f"«{escape(who)}» chiede: ", f'"{escape(who)}" asks: ') + f"[b]{escape(name)}[/b]\n\n{extra}",
            L("Sì, fallo", "Yes, do it"), "No", danger=step == "riavvia"), answer)

    def _assist_ask_control(self, who: str, rid: str, tell) -> None:
        word = L(*hassist.PAROLE)
        b = escape(self.sym.bullet)
        modal = TypeModal(
            L(f"«{escape(who)}» chiede il controllo completo", f'"{escape(who)}" asks for full control'),
            "\n".join(L([
                "Potrà eseguire [b]qualsiasi comando[/b] come amministratore: copiare i tuoi file, cambiare impostazioni, "
                "cancellare dischi. Un errore può farti perdere i dati.",
                f"{b} Vedi qui ogni comando. Per quelli che riconosco come pericolosi ti chiedo ancora, ma non li "
                "riconosco tutti.",
                f"{b} F10 chiede di smettere, ma un programma può resistere: [b]l'unica interruzione sicura è spegnere il "
                "computer o staccare la rete[/b].",
                "Accetta solo se hai una copia dei dati e ti fidi di questa persona.",
                f"Per accettare scrivi  [b]{word}[/b]  e premi Invio. Esc rifiuta.",
            ], [
                "They can run [b]any command[/b] as administrator: copy your files, change settings, erase disks. A "
                "mistake can make you lose data.",
                f"{b} You see every command here. For those I recognise as dangerous I ask again, but I cannot "
                "recognise them all.",
                f"{b} F10 asks to stop, but a program can resist: [b]the only safe way to stop is to power off the "
                "computer or unplug the network[/b].",
                "Accept only if you have a copy of your data and you trust this person.",
                f"To accept, type  [b]{word}[/b]  and press Enter. Esc refuses.",
            ])), word, L("Accetta", "Accept"))
        self._assist_ask(rid, modal, lambda yes: tell(yes, **({"parola": modal.typed} if yes else {})))

    def _assist_do(self, step: str) -> None:
        if step in ("hackmate", "stambha"):
            if step != route_of(self):
                self.state.pop("target", None)
            self.start_tool(step)
            return
        if step == "riavvia":
            self.finish(EXIT_REBOOT)
            return
        while len(self.screen_stack) > 2:   # le schermate aperte sopra il passo in corso
            self.pop_screen()
        if step == "schermata-anathema":
            self.push_screen(AnathemaScreen())
        else:
            self.goto({"vai-internet": 1, "vai-computer": 2, "vai-chiavetta": 3, "vai-pronti": 4}[step])

    def action_assist_stop(self) -> None:
        if hassist.stato():
            self._assist_stop()

    @work(thread=True, exclusive=True, group="assist-stop")
    def _assist_stop(self) -> None:
        hassist.ferma()
        self.call_from_thread(self.notify, L(
            "Assistenza interrotta. Il controllo completo era stato acceso: per essere sicuro che non resti niente in "
            "funzione spegni il computer o stacca la rete.",
            "Assisted mode stopped. Full control had been on: to be sure nothing is left running, power off the computer or "
            "unplug the network.")
            + (L(" Qui i comandi non si possono fermare tutti insieme (cgroup non disponibile): qualcuno può essere ancora "
                 "in funzione.",
                 " Here commands cannot be stopped all together (cgroup not available): some may still be running.")
               if self._assist_loose else "") if self._assist_control else L(
            "Assistenza interrotta: nessuno è più collegato.",
            "Assisted mode stopped: nobody is connected any more."), timeout=20 if self._assist_control else 6)

    def ask_power(self, code: int) -> None:
        off = code == EXIT_POWEROFF
        title = (L("Spegnere il computer?", "Power off the computer?") if off
                 else L("Riavviare il computer?", "Reboot the computer?"))
        text = L("HackMate-Live non salva nulla sul computer: allo spegnimento sparisce dalla memoria.\n"
                 "La chiavetta preparata resta com'è.",
                 "HackMate-Live saves nothing on the computer: at power-off it vanishes from memory.\n"
                 "The prepared stick stays as it is.")

        def answer(yes: bool | None) -> None:
            if yes:
                self.finish(code)

        self.push_screen(ConfirmModal(title, text, L("Spegni", "Power off") if off else L("Riavvia", "Reboot")),
                         answer)


def main() -> int:
    try:
        result = Guide().run()
    except Exception:  # noqa: BLE001 - qualunque errore finisce nel registro
        hs.log("errore non gestito:\n" + traceback.format_exc())
        return 1
    if isinstance(result, int):
        return result
    hs.log(f"la guida si è chiusa senza un codice valido: {result!r}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
