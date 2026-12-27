#!/usr/bin/env python3
"""Procedura guidata di HackMate-Live.

Accompagna l'utente, in italiano o in inglese e un passo alla volta, fino all'avvio di
HackMate: cosa serve, Internet (anche Wi-Fi), riconoscimento del computer,
scelta della chiavetta da preparare, istruzioni per le schermate (in inglese)
di HackMate. Dopo HackMate spiega cosa fare con la chiavetta appena creata.

Dal passo "Il tuo computer" le strade sono due: HackMate (OpenCore, fino a
macOS Tahoe 26) oppure Stambha (macOS 27, sperimentale). La guida dice quale
delle due questo computer può percorrere e accompagna in entrambe.

Comunica con /usr/local/bin/hml-session tramite il codice di uscita:
    0 avvia HackMate      42 riavvia il terminale (cambio tastiera)
   43 shell di root       44 riavvia il computer      45 spegni il computer
   46 avvia Stambha

Funziona sia nel terminale grafico (foot) sia nella console di Linux, dove
usa soltanto caratteri e colori disponibili ovunque.
"""

from __future__ import annotations

import functools
import sys
import traceback

from textual import work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.css.query import NoMatches
from textual.screen import ModalScreen, Screen
from textual.widgets import Button, Input, LoadingIndicator, OptionList, Static
from textual.widgets.option_list import Option

import hmlanathema as hana
import hmlassist as hassist
import hmlaudio
import hmlcorrezioni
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
        targets = hs.save_targets()
        if not targets:
            self.query_one("#ana-msg", Static).update(f"{self.app.sym.badge('warn')} " + L(
                "Inserisci una chiavetta USB formattata FAT32 o exFAT (non quella di HackMate-Live) e premi di "
                "nuovo «Salva». Non viene cancellato nulla.",
                "Plug in a USB stick formatted FAT32 or exFAT (not the HackMate-Live one) and press \"Save\" "
                "again. Nothing is erased."))
            return
        kinds = {t["part"]: t.get("fstype") or "vfat" for t in targets}
        if len(targets) == 1:
            self.save(targets[0]["part"], kinds[targets[0]["part"]])
            return
        choices = [(t["part"], f"{t['part']}  {t['label'] or t['model']}  ({hs.human_size(t['size'])})")
                   for t in targets]
        self.app.push_screen(ChoiceModal(L("Su quale chiavetta salvo?", "Which stick should I save to?"), choices),
                             lambda part: self.save(part, kinds[part]) if part else None)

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
        return self.query_one("#typed", Input).value.strip() == self._expected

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

    def __init__(self, title: str, text: str, yes: str, hidden: bool = True, placeholder: str = "") -> None:
        super().__init__()
        self._title, self._text, self._yes = title, text, yes
        self._hidden, self._placeholder = hidden, placeholder

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog"):
            yield Static(self._title, classes="dialog-title")
            yield Static(self._text)
            yield Input(password=self._hidden, placeholder=self._placeholder, id="secret")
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


class _Btn:
    """Descrizione di un pulsante (testo, attivo, visibile): la schermata lo ricrea se cambia."""

    def __init__(self) -> None:
        self.label, self.disabled, self.hidden = "...", False, True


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
        "usb-disco": ("scrittura di macOS 27 sul disco", "writing macOS 27 to the disk"),
        "usb-gpt": ("tabella delle partizioni", "partition table"),
        "usb-caricatore": ("caricatore di Anathema sul disco", "Anathema's loader on the disk"),
        "usb-wifi": ("rete Wi-Fi sul disco", "Wi-Fi network on the disk"),
        "usb-pacchetti": ("strumenti per la scrittura", "writing tools"),
        "importa-pacchetti": ("strumenti per aprire la copia", "tools to open the copy"),
        "importa-copia": ("apertura della tua copia", "opening your copy"),
        "importa-download": ("download della tua copia", "downloading your copy"),
        "intel-driver": ("caricatore con i driver grafici Intel", "loader with the Intel graphics drivers"),
        "metal-pezzi": ("driver Metal per la grafica Intel", "Metal driver for the Intel graphics"),
        "usb-metal": ("driver Metal sul disco", "Metal driver on the disk"),
        "usb-processori": ("processori di macOS 27 sul disco", "macOS 27 processors on the disk"),
        "usb-disco-intero": ("macOS a tutto il disco (finisce al primo avvio)",
                             "macOS on the whole disk (finished at first start)"),
        "70-processori": ("processori di macOS 27 nel caricatore", "macOS 27 processors in the loader"),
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
        self._intel_ready = False            # chiavetta completa: i driver di questa scheda sono già lì
        self._intel_offered = False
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
        if not light:
            if not st["running"]:    # mai mentre si scrive un disco: la sua partizione EFI non si tocca
                self._cpu_disks = hana.cpu_disks()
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
        return "\n".join(lines)

    def _show_state(self, st: dict) -> None:
        primary, second, third, cpu = _Btn(), _Btn(), _Btn(), _Btn()
        self._draw(st, primary, second, third)
        if self._cpu_disks and not st.get("running"):
            cpu.label, cpu.hidden = L("Processori", "Processors"), False
        self.set_text("#hana-cpu", "" if st.get("running") else self._cpu_lines())
        if (st.get("stick") and self._intel_ready and not self._intel_on and not st.get("running")
                and not self._intel_offered and self.app.screen is self):
            self._intel_offered = True       # la prima volta la scelta del driver si apre da sola
            self.call_later(self._ask_intel)
        spec = (str(primary.label), primary.disabled, None if second.hidden else str(second.label),
                None if third.hidden else str(third.label), None if cpu.hidden else str(cpu.label))
        if spec != self._buttons:
            self._buttons = spec
            # pulsanti nuovi invece di cambiare scritta: così la larghezza segue sempre il testo
            self.call_later(self._remount_buttons, spec)

    async def _remount_buttons(self, spec: tuple) -> None:
        try:
            bar = self.query_one("#actions", Horizontal)
        except NoMatches:
            return
        for bid in ("#primary", "#second", "#third", "#cpu"):
            for old in bar.query(bid):
                await old.remove()
        label, disabled, second, third, cpu = spec
        new = [Button(label, id="primary", variant="primary", disabled=disabled)]
        if third is not None:
            new.append(Button(third, id="third"))
        if cpu is not None:
            new.append(Button(cpu, id="cpu"))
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
                                         L("[b]Aggiungo i driver grafici Intel al caricatore.[/b] Scarico i driver da "
                                           "Apple e li preparo: di solito meno di un'ora, dipende dalla connessione.",
                                           "[b]Adding the Intel graphics drivers to the loader.[/b] I download the "
                                           "drivers from Apple and prepare them: usually under an hour, it "
                                           "depends on the connection.")
                                         if intel else
                                         L("[b]Costruzione in corso.[/b] Ci vogliono ore: puoi tornare alla guida, "
                                           "continua da sola. Non spegnere il computer.",
                                           "[b]Build running.[/b] It takes hours: you can go back to the guide, it "
                                           "carries on by itself. Do not power off the computer.")),
                "", self._steps_text(prog)]))
            primary.label = L("Ferma", "Stop")
            return
        if st["built"] and st.get("phase") == "scrivi" and prog.get("finished") \
                and prog.get("failed") not in ("usb-metal", "usb-wifi"):
            self._mode = "written"
            self.set_text("#hana-state", "\n".join([
                f"{s.badge('ok')} " + L("[b]macOS 27 è sul disco.[/b]", "[b]macOS 27 is on the disk.[/b]"),
                L("Riavvia e, con Secure Boot disattivato, scegli nel menu di avvio la voce «macOS 27 (Anathema)» "
                  "(su un disco interno) o la voce UEFI del disco USB. È una prova di ricerca: annota fin dove "
                  "arriva e se tastiera e mouse rispondono, e manda il rapporto (menu F9 → Rapporto hardware per "
                  "Anathema).",
                  "Restart and, with Secure Boot off, pick «macOS 27 (Anathema)» in the boot menu (internal disk) "
                  "or the USB disk's UEFI entry. It is a research test: note how far it gets and whether keyboard "
                  "and mouse respond, and send the report (F9 menu → Hardware report for Anathema)."),
                self._privacy_line(),
                *self._disk_whole_lines(),
                *self._login_lines(),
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
                *self._login_lines(),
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
        if not self._cands:
            lines.append(L("   Non trovo partizioni adatte (NTFS, exFAT o Linux) su un disco del computer.",
                           "   No suitable partitions (NTFS, exFAT or Linux) found on the computer's disks."))
        for c in self._cands:
            if not (c["ok"] or c["has_area"]):
                lines.append(f"   [{C_DIM}]{escape(c['dev'])} {escape(hana.FS_NAMES.get(c['fstype'], c['fstype']))}"
                             f" {escape(c['label'])}: {escape(c['why'])}[/]")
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
        if whole["state"] == "ok":
            return ["", f"{s.badge('ok')} " + L(
                f"[b]Tutto il disco per macOS:[/b] al primo avvio macOS si allarga da solo e prende anche i "
                f"{hs.human_size(whole['free'])} rimasti liberi (il sistema scritto ne occupa circa 36). Ci vuole "
                "qualche minuto dopo l'accensione; poi in Impostazioni di Sistema → Generali → Archiviazione si vede "
                "tutto il disco. Com'è andata è scritto in /Library/Logs/HackMate/allarga-disco.log.",
                f"[b]The whole disk for macOS:[/b] at the first start macOS grows by itself and also takes the "
                f"{hs.human_size(whole['free'])} left free (the written system takes about 36). It takes a few "
                "minutes after power-on; then System Settings → General → Storage shows the whole disk. How it went "
                "is written in /Library/Logs/HackMate/allarga-disco.log.")]
        if whole["state"] == "failed":
            return ["", f"{s.badge('warn')} " + L(
                "[b]macOS userà solo circa 36 GB del disco:[/b] l'allargamento automatico non si è potuto preparare. "
                "macOS funziona lo stesso; per prendere il resto, in macOS apri il Terminale e scrivi "
                "«diskutil list», poi «sudo diskutil apfs resizeContainer diskXsY 0» con la partizione «Apple_APFS» "
                "del disco (di solito disk0s2).",
                "[b]macOS will use only about 36 GB of the disk:[/b] the automatic enlargement could not be prepared. "
                "macOS works anyway; to take the rest, open Terminal in macOS and type «diskutil list», then "
                "«sudo diskutil apfs resizeContainer diskXsY 0» with the disk's «Apple_APFS» partition (usually "
                "disk0s2).")]
        return []

    def _login_lines(self) -> list[str]:
        user, password = hana.macos_login()
        if not (user and password):
            return []
        return ["", L(f"Per entrare in macOS 27: utente [b]{escape(user)}[/b], password [b]{escape(password)}[/b] "
                      "(annotala).",
                      f"To log in to macOS 27: user [b]{escape(user)}[/b], password [b]{escape(password)}[/b] "
                      "(write it down).")]

    # -- driver grafici Intel --------------------------------------------------------------------
    def _intel_button(self, btn: "_Btn") -> None:
        if self._plan or self._intel_on:
            btn.label, btn.hidden = L("Driver Intel", "Intel drivers"), False

    def _intel_lines(self, st: dict) -> list[str]:
        """Lo stato dei driver Intel; niente se il computer non ha una grafica Intel conosciuta."""
        s, plan, on = self.sym, self._plan or {}, self._intel_on
        lines = []
        prog = st.get("progress") or {}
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
        if on:
            net_on, audio_on = on.get("rete", "0") not in ("", "0"), bool(on.get("audio"))
            extra_it = ["i driver grafici Intel"] + [t for t, yes in (("Metal", on.get("metal") == "1"),
                                         ("la rete Ethernet", net_on and on.get("rete") != "wifi"),
                                         ("il Wi-Fi Intel con gli adattatori Ethernet USB", on.get("rete") == "wifi"),
                                         ("i driver da portatile", on.get("portatile") == "1"), ("l'audio", audio_on)) if yes]
            extra_en = ["The Intel graphics drivers"] + [t for t, yes in (("Metal", on.get("metal") == "1"),
                                         ("Ethernet networking", net_on and on.get("rete") != "wifi"),
                                         ("Intel Wi-Fi with USB Ethernet adapters", on.get("rete") == "wifi"),
                                         ("the laptop drivers", on.get("portatile") == "1"), ("sound", audio_on)) if yes]
            lines.append(f"{s.badge('ok')} " + L(
                "[b]Sono pronti " + " e ".join(", ".join(extra_it).rsplit(", ", 1)) + ".[/b] Valgono "
                "per i dischi installati da ora in poi.",
                "[b]" + " and ".join(", ".join(extra_en).rsplit(", ", 1)) + " are ready.[/b] They "
                "apply to disks installed from now on."))
        elif plan.get("needs_mb"):
            name = escape(plan["name"])
            lines.append(f"{s.badge('warn')} [b]Intel {name}:[/b] " + escape(hana.intel_memory_text(plan)))
        elif plan:
            name = escape(plan["name"])
            lines.append(f"{s.badge('info')} " + L(
                f"[b]Grafica Intel {name}:[/b] prima di installare puoi aggiungere i suoi driver con «Driver Intel» "
                "(sperimentale, facoltativo).",
                f"[b]Intel {name} graphics:[/b] before installing you can add its drivers with \"Intel drivers\" "
                "(experimental, optional).") + (L(" Sono già sulla chiavetta.", " They are already on the stick.")
                                                if self._intel_ready else ""))
        return ["", *lines] if lines else []

    def _ask_intel(self) -> None:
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
                        "bastino.",
                        f"The BIOS reserves only {plan['stolen_mb']} MB for the graphics: the driver is adapted to fit.")] \
                if plan.get("memory") else []
            accel = {
                "desktop": L("Metal (accelerazione grafica): su questo modello macOS lo usa per la scrivania nel simulatore, "
                             "che però non mostra l'immagine. Mai provato su un computer vero: lo schermo potrebbe restare "
                             "nero o sbagliato.",
                             "Metal (graphics acceleration): on this model macOS uses it for the desktop in the simulator, "
                             "which does not show the picture. Never tested on a real computer: the screen may stay black or "
                             "look wrong."),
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
            note = "\n".join([f"Intel {plan['name']}", tested, accel, *memory, where, *found, again])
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
                # «solo»: senza rete, audio e driver da portatile, per tornare indietro se uno non va sul PC vero
                net, audio = ("0", "") if key == "solo" else (plan.get("network") or "0", plan.get("audio", ""))
                laptop = "0" if key == "solo" else None
                add = functools.partial(self._intel_add, net, key == "metal", audio=audio, laptop=laptop)
            if key == "via":
                self._intel_remove()
            elif key == "nessuno":
                return
            elif key and hana.intel_ready(plan, net, key == "metal", audio, laptop):
                add(licenses=False)
            elif key:
                self.app.push_screen(TypeModal(
                    L("Licenze Apple", "Apple's licenses"),
                    L("I driver arrivano dai kit di sviluppo del kernel di macOS 26 e 27, dalle intestazioni dell'SDK e, per "
                      "Metal, da macOS 26: li scarico da Apple. L'SDK di norma si può usare solo su computer Apple. Se hai letto le licenze "
                      "e le accetti, scrivi AGREE.",
                      "The drivers come from the macOS 26 and 27 Kernel Debug Kits, from the SDK headers and, for Metal, "
                      "from macOS 26: I download them from Apple. The SDK may normally be used on Apple computers only. If you have read the "
                      "licenses and accept them, type AGREE."),
                    "AGREE", L("Aggiungi", "Add")),
                    lambda ok: add() if ok else self._say("warn", L(
                        "Driver Intel non aggiunti: serve AGREE.", "Intel drivers not added: AGREE is needed.")))
        self.app.push_screen(ChoiceModal(L("Driver grafici Intel (sperimentali)", "Intel graphics drivers (experimental)"),
                                         choices, note), chosen)

    def _intel_add(self, network: str, metal: bool = False, licenses: bool = True, audio: str = "",
                   laptop: str | None = None) -> None:
        ok, why = hana.start_intel(self._plan or {}, network, licenses=licenses, metal=metal, audio=audio, laptop=laptop)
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
        """Una riga per disco quando c'è qualcosa da dire: una prova pronta o appena fatta."""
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
                        + " " + (L("La prova è consigliata.", "The test is advised.") if adv.get("try") else
                                 L("La prova non è consigliata qui, ma si può fare.",
                                   "The test is not advised here, but it can be done.")))
        note.append(L("Come funziona: il caricatore usa la prova una volta sola, poi torna da solo a come prima. Se macOS "
                      "si blocca, spegni e riaccendi. È sperimentale.",
                      "How it works: the loader uses the test once only, then goes back by itself to how it was. If "
                      "macOS hangs, power off and on again. It is experimental."))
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
        """Se nel caricatore c'è il Wi-Fi, prima la rete a cui si collegherà macOS 27; poi il disco."""
        if self._intel_on.get("rete") != "wifi":
            self._ask_disk()
            return

        def go(ssid: str, key: str) -> None:
            why = hana.wifi_error(ssid, key)
            if why:
                self._say("warn", why)
            else:
                self._ask_disk({"HML_WIFI_SSID": ssid, "HML_WIFI_CHIAVE": key})

        def named(ssid: str, is_open: bool) -> None:
            if ssid and is_open:
                go(ssid, "")
            elif ssid:
                self.app.push_screen(
                    WifiPasswordModal(ssid, self.app.keymap_label(), L("Continua", "Continue")),  # type: ignore[attr-defined]
                    lambda key: go(ssid, key) if key else None)

        def chosen(kind: str) -> None:
            if kind == "senza":
                self._ask_disk()
            elif kind:
                self.app.push_screen(PasswordModal(
                    L("Nome della rete Wi-Fi", "Wi-Fi network name"),
                    L("Scrivilo come lo vedi sul telefono, con le stesse maiuscole e minuscole.",
                      "Type it as you see it on your phone, with the same upper and lower case."),
                    L("Continua", "Continue"), hidden=False, placeholder=L("nome della rete", "network name")),
                    lambda ssid: named(ssid, kind == "aperta"))
        self.app.push_screen(ChoiceModal(L("A quale Wi-Fi si collega macOS 27?", "Which Wi-Fi should macOS 27 join?"), [
            ("password", L("Una rete con password (WPA o WPA2)", "A network with a password (WPA or WPA2)")),
            ("aperta", L("Una rete aperta, senza password", "An open network, no password")),
            ("senza", L("Nessuna: installa senza Wi-Fi", "None: install without Wi-Fi"))],
            L("In macOS 27 questo Wi-Fi si vede come una scheda Ethernet e la rete si sceglie qui. Nome e password restano "
              "scritti in chiaro sul disco di macOS 27, non su questa chiavetta. Per cambiarli si installa di nuovo.",
              "macOS 27 sees this Wi-Fi as an Ethernet card, so the network is chosen here. Name and password stay in "
              "plain text on the macOS 27 disk, not on this stick. To change them, install again.")), chosen)

    def _ask_disk(self, extra: dict | None = None) -> None:
        disks = hana.install_targets()
        usable = [d for d in disks if d["ok"]]
        if not usable:
            others = "; ".join(f"{d['dev']}: {d['why']}" for d in disks)
            self._say("warn", L(f"Nessun disco adatto: serve un SSD, un disco interno o una chiavetta da almeno "
                                f"{hs.human_size(hana.TARGET_BYTES)}, diverso da quello di HackMate-Live e da quello "
                                f"dell'area di lavoro. {others}",
                                f"No suitable disk: an SSD, internal disk or stick of at least "
                                f"{hs.human_size(hana.TARGET_BYTES)} is needed, other than HackMate-Live's and the work "
                                f"area's. {others}"))
            return
        kinds = {"usb": L("USB", "USB"), "nvme": L("interno NVMe", "internal NVMe"),
                 "sata": L("interno SATA", "internal SATA")}

        def label(d: dict) -> str:
            text = f"{d['dev']}  {d['model']}  ({hs.human_size(d['size'])}, {kinds[d['kind']]})"
            if d["windows"]:
                text += L("  —  ATTENZIONE: contiene Windows o dati NTFS", "  —  WARNING: holds Windows or NTFS data")
            return text
        choices = [(d["dev"], label(d)) for d in usable]
        # i dischi che non si possono usare restano visibili sotto l'elenco, con il motivo
        excluded = "\n".join(f"{d['dev']} {d['model']}: {d['why']}" for d in disks if not d["ok"])
        note = L("Si può scegliere anche un disco pieno o con Windows: viene cancellato dopo una conferma.",
                 "A full disk or one with Windows can be chosen too: it is erased after a confirmation.")
        if excluded:
            note += "\n" + L("Non disponibili:", "Not available:") + "\n" + excluded

        def type_name(d: dict) -> None:
            self.app.push_screen(TypeModal(
                L(f"Cancellare {d['dev']}?", f"Erase {d['dev']}?"),
                L(f"Tutto il contenuto di {d['dev']} verrà cancellato. Per confermare scrivi il suo nome: {d['name']}",
                  f"Everything on {d['dev']} will be erased. To confirm, type its name: {d['name']}"),
                d["name"], L("Cancella e installa", "Erase and install")),
                lambda ok: self._write(d["dev"], extra) if ok else None)

        def chosen(dev: str) -> None:
            d = next((x for x in usable if x["dev"] == dev), None)
            if not d:
                return
            if d["usb"]:
                type_name(d)
                return
            # un disco interno: prima si dice chiaramente cosa c'è sopra e cosa succede
            now = ", ".join(d["contents"]) or L("nessuna partizione", "no partitions")
            text = L(f"{d['dev']} ({d['model']}, {hs.human_size(d['size'])}) è un disco DENTRO il computer.\n"
                     f"Ora contiene: {now}.\n"
                     "Verrà cancellato TUTTO e ci andranno macOS 27 e il caricatore di Anathema; nel menu di avvio "
                     "comparirà «macOS 27 (Anathema)».",
                     f"{d['dev']} ({d['model']}, {hs.human_size(d['size'])}) is a disk INSIDE the computer.\n"
                     f"It now holds: {now}.\n"
                     "EVERYTHING on it will be erased and macOS 27 with Anathema's loader written to it; the boot "
                     "menu will show «macOS 27 (Anathema)».")
            if d["windows"]:
                text += "\n" + L("ATTENZIONE: su questo disco c'è Windows o ci sono dati NTFS. Se è il disco da cui "
                                 "avvii Windows, Windows non partirà più.",
                                 "WARNING: this disk holds Windows or NTFS data. If it is the disk Windows starts "
                                 "from, Windows will no longer start.")
            self.app.push_screen(ConfirmModal(L("Installare su un disco interno?", "Install on an internal disk?"),
                                              text, L("Continua", "Continue"), danger=True),
                                 lambda ok: type_name(d) if ok else None)
        self.app.push_screen(ChoiceModal(L("Su quale disco installare macOS 27?", "Which disk should macOS 27 go on?"),
                                         choices, note), chosen)

    def _write(self, dev: str, extra: dict | None = None) -> None:
        ok, why = hana.start("scrivi", dev, **({"extra": extra} if extra else {}))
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

        others = [d for d in disks if not d["boot"]]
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
        ]
        text = L(
            "Sono strade diverse.\n"
            "La prima è quella classica: una chiavetta OpenCore fatta su misura per questo computer.\n"
            "La seconda avvia il macOS dei Mac con Apple Silicon traducendolo: è nuova, più lenta e non "
            "sempre si avvia.\n"
            "La terza, Anathema, è un progetto di ricerca: costruisce macOS 27 sul disco fisso (ore di lavoro) "
            "oppure usa una tua copia già pronta, e lo installa su un SSD o un disco che scegli.",
            "These are different routes.\n"
            "The first is the classic one: an OpenCore stick tailored to this computer.\n"
            "The second boots the macOS of Apple Silicon Macs by translating it: it is new, slower and "
            "does not always boot.\n"
            "The third, Anathema, is a research project: it builds macOS 27 on the hard disk (hours of work) "
            "or uses a ready copy of yours, and installs it on an SSD or disk of your choice.")
        advice = doc.get("macos") or {}
        best = escape(str((advice.get("recommended") or {}).get("name") or ""))
        if best and advice.get("status") in ("ok", "compromise"):
            text += "\n" + L(f"Con la prima strada, per questo computer consiglio {best}.",
                             f"On the first route, for this computer I recommend {best}.")

        def chosen(key: str | None) -> None:
            if key == "anathema":
                self.app.push_screen(AnathemaScreen())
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
        signature = [(d["name"], d["size"], d["boot"], len(d["parts"])) for d in disks]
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
            elif not usable:
                tag = f"  [{C_BAD}]" + L("(troppo piccola)", "(too small)") + "[/]"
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
            "   (github.com/riftaway7-code/hackmate).",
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
            "   (github.com/riftaway7-code/hackmate).",
        ])
        self.set_text("#post-steps", "\n".join(lines))

    @work(thread=True, exclusive=True, group="report")
    def save_report(self) -> None:
        self.app.call_from_thread(self.set_text, "#post-msg", f"{self.sym.badge('wait')} " + L("Salvo il rapporto...", "Saving the report..."))
        if not hs.REPORT_DIR.is_dir():
            hs.probe_hardware()
        ok, msg = hs.copy_report_to_stick(hs.REPORT_DIR, getattr(self, "_report_part", ""))
        self.app.call_from_thread(self.set_text, "#post-msg",
                                  f"{self.sym.badge('ok' if ok else 'warn')} {escape(msg)}")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id
        app = self.app
        if bid == "report":
            self.save_report()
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
                f"{b} Con F10 interrompi in qualsiasi momento.",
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
                f"{b} Press F10 to stop at any time.",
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
            with Horizontal(classes="dialog-actions"):
                yield Button(L("Togli il controllo completo", "Withdraw full control"), id="off", variant="error")
                yield Button(L("Interrompi tutto (F10)", "Stop everything (F10)"), id="stop")

    def show(self, st: dict) -> None:
        who = escape(st.get("chi") or "?")
        lines = []
        for v in (st.get("comandi") or {}).get("voci") or []:
            lines.append(f"[b]{escape(v.get('ora', ''))}  $ {escape(v.get('testo', ''))}[/b]")
            if v.get("uscita"):
                lines.append(escape(v["uscita"].rstrip()))
            lines += [f"[{C_WARN}]" + (escape(v["esito"]) if v.get("esito") else L("in corso...", "running...")) + "[/]", ""]
        text = "\n".join(lines) or L("Ancora nessun comando.", "No command yet.")
        try:
            self.query_one("#cmd-title", Static).update(
                L(f"CONTROLLO COMPLETO ACCESO: «{who}» può eseguire comandi su questo computer",
                  f'FULL CONTROL ON: "{who}" can run commands on this computer'))
            if text != self._shown:
                self._shown = text
                self.query_one("#cmd-text", Static).update(text)
                self.query_one("#cmd-scroll", VerticalScroll).scroll_end(animate=False)
        except NoMatches:
            return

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
        self._assist_seen: set = set()      # richieste già mostrate
        self._assist_msg: int | None = None  # numero dell'ultimo messaggio mostrato
        self._assist_on = False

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
        ]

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
            elif key == "anathema-build":
                self.set_timer(0.1, lambda: self.push_screen(AnathemaScreen()))
            elif key == "shell":
                self.finish(EXIT_SHELL)
            elif key == "reboot":
                self.ask_power(EXIT_REBOOT)
            elif key == "poweroff":
                self.ask_power(EXIT_POWEROFF)

        self.push_screen(ChoiceModal("Menu", choices), chosen)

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
        if guest.get("cid") and guest["cid"] not in self._assist_seen:
            self._assist_seen.add(guest["cid"])
            self._assist_ask_access(guest)
        elif req.get("id") and req["id"] not in self._assist_seen:
            self._assist_seen.add(req["id"])
            self._assist_ask_step(req, st.get("chi") or "?")

    def _assist_panel(self, st: dict) -> Screen:
        """Il riquadro dei comandi c'è se e solo se il controllo completo è acceso. Restituisce la schermata in cima."""
        on = bool((st.get("comandi") or {}).get("attivo"))
        panel = next((s for s in self.screen_stack if isinstance(s, AssistCommandsScreen)), None)
        if panel and not on:
            while panel in self.screen_stack:           # anche la domanda su un comando, che non vale più
                self.pop_screen()
        elif on and not panel and not isinstance(self.screen, (ModalScreen, LanguageScreen)):
            panel = AssistCommandsScreen()
            self.push_screen(panel)
        if on and panel and (self.screen is panel or self.screen_stack[-2] is panel and isinstance(self.screen, ConfirmModal)):
            panel.show(st)
            if panel.is_mounted:
                hassist.mostra()
        return self.screen

    def _assist_ask_access(self, guest: dict) -> None:
        def answer(yes: bool | None) -> None:
            hassist.rispondi(tipo="accesso", ok=bool(yes), cid=guest["cid"])

        name = escape(guest.get("nome") or "?")
        self.push_screen(ConfirmModal(
            L("Qualcuno chiede di assisterti", "Someone asks to assist you"),
            L(f"Si presenta come «{name}» e conosce il tuo codice.\n\n"
              "Accetta solo se è la persona con cui stai parlando in questo momento.",
              f'They call themselves "{name}" and know your code.\n\n'
              "Accept only if it is the person you are talking to right now."),
            L("Accetta", "Accept"), L("Rifiuta", "Refuse"), danger=True), answer)

    def _assist_ask_step(self, req: dict, who: str) -> None:
        step, name = req.get("passo"), dict(hassist.passi()).get(req.get("passo"), "?")

        def answer(yes: bool | None) -> None:
            if not yes:
                hassist.rispondi(tipo="passo", ok=False, id=req["id"])
                return
            if step == "vai-pronti" and not self.state.get("target"):
                hassist.rispondi(tipo="passo", ok=False, id=req["id"],
                                 motivo=L("Prima va scelta la chiavetta", "The stick must be chosen first"))
                return
            hassist.rispondi(tipo="passo", ok=True, id=req["id"])
            self._assist_do(step)

        if step == "comandi":
            self._assist_ask_control(who, answer_to=req["id"])
            return
        if step == "comando":
            self.push_screen(ConfirmModal(
                L("Un comando che può toccare dischi o dati", "A command that may touch disks or data"),
                L(f"«{escape(who)}» vuole eseguire:", f'"{escape(who)}" wants to run:')
                + f"\n\n[b]{escape(req.get('testo', ''))}[/b]\n\n"
                + L("Fatti spiegare a voce che cosa fa, su quale disco e se cancella qualcosa.",
                    "Ask them to explain what it does, on which disk and whether it erases anything."),
                L("Esegui", "Run it"), "No", danger=True),
                lambda yes: hassist.rispondi(tipo="passo", ok=bool(yes), id=req["id"]))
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
        self.push_screen(ConfirmModal(
            L("Richiesta di chi ti assiste", "Request from your helper"),
            L(f"«{escape(who)}» chiede: ", f'"{escape(who)}" asks: ') + f"[b]{escape(name)}[/b]\n\n{extra}",
            L("Sì, fallo", "Yes, do it"), "No", danger=step == "riavvia"), answer)

    def _assist_ask_control(self, who: str, answer_to: str) -> None:
        word = L("ACCETTO", "ACCEPT")
        b = escape(self.sym.bullet)
        self.push_screen(TypeModal(
            L(f"«{escape(who)}» chiede il controllo completo", f'"{escape(who)}" asks for full control'),
            "\n".join(L([
                "Potrà eseguire [b]qualsiasi comando[/b] come amministratore: copiare i tuoi",
                "file, cambiare impostazioni, cancellare dischi. Un errore può farti perdere i dati.",
                f"{b} Vedi qui ogni comando e la risposta. F10 interrompe tutto.",
                f"{b} Se riconosco un comando pericoloso ti chiedo ancora, ma non li",
                "  riconosco tutti.",
                "Accetta solo se hai una copia dei tuoi dati e ti fidi di questa persona.",
                f"Per accettare scrivi  [b]{word}[/b]  e premi Invio. Esc rifiuta.",
            ], [
                "They can run [b]any command[/b] as administrator: copy your files, change",
                "settings, erase disks. A mistake can make you lose data.",
                f"{b} You see every command and its answer here. F10 stops everything.",
                f"{b} If I recognise a dangerous command I ask again, but I cannot",
                "  recognise them all.",
                "Accept only if you have a copy of your data and you trust this person.",
                f"To accept, type  [b]{word}[/b]  and press Enter. Esc refuses.",
            ])), word, L("Accetta", "Accept")),
            lambda yes: hassist.rispondi(tipo="passo", ok=bool(yes), id=answer_to))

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
        self.call_from_thread(self.notify, L("Assistenza interrotta: nessuno è più collegato.",
                                             "Assisted mode stopped: nobody is connected any more."), timeout=6)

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
