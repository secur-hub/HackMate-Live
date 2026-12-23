"""Command line interface: ``python3 -m hwprobe``.

Exit status: 0 whenever the probe itself worked - also when the checks report
blockers (read the levels instead).  1 on an internal failure, 2 on bad
arguments.

Texts are Italian or English: ``--lang it|en``, else ``$HML_LANG``, else
Italian.  The raw facts (``--json`` alone, facts.json) are the same in both.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import sys

from . import anathema, i18n, igpu, upstream
from .checks import run_checks, worst_level
from .collect import collect
from .i18n import N_, _
from .kexts import expected as expected_kexts
from .macos import advise as advise_macos, headline as macos_headline
from .reconcile import reconcile_full
from .report import summary, write_report
from .stambha import assess as assess_stambha, headline as stambha_headline, speed_lines as stambha_speed

# Translated when printed.
_LEVEL_MARK = {"block": N_("[BLOCCO]"), "warn": N_("[ATTENZIONE]"), "info": N_("[NOTA]"), "ok": N_("[OK]")}
SPEC_VERSION = 1


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="python3 -m hwprobe",
        description=_("Rilevazione hardware a basso livello per HackMate-Live."),
    )
    p.add_argument("--json", action="store_true",
                   help=_("output JSON. Da solo stampa i dati grezzi (facts); con --summary/--checks/--spec stampa "
                          "un oggetto con le sezioni richieste"))
    p.add_argument("--summary", action="store_true", help=_("riepilogo dell'hardware"))
    p.add_argument("--checks", action="store_true", help=_("controlli prima di iniziare"))
    p.add_argument("--report", metavar="DIR",
                   help=_("scrive il rapporto completo (facts.json, testo, tabelle ACPI/DMI)"))
    p.add_argument("--spec", metavar="OUT.json",
                   help=_("esegue la scansione di HackMate, la corregge e scrive il file per 'hackmate --spec'"))
    p.add_argument("--profile", metavar="IN.json",
                   help=_("profilo/spec HackMate già esistente da correggere (al posto della scansione)"))
    p.add_argument("--hackmate-src", metavar="DIR", default=None,
                   help=_("cartella src di HackMate (predefinita: $HACKMATE_SRC o {default})").format(
                       default=upstream.DEFAULT_SRC))
    p.add_argument("--root", metavar="DIR", default="/",
                   help=_("radice da cui leggere /sys, /proc e /dev (per alberi di prova)"))
    p.add_argument("--anathema", action="store_true",
                   help=_("rapporto hardware per Anathema (macOS 27, progetto di ricerca): solo questo, senza la "
                          "scansione di HackMate"))
    p.add_argument("--anathema-compat", metavar="FILE", default=None,
                   help=_("compat.json di anathema-hwdb più recente di quello incluso"))
    p.add_argument("--anathema-out", metavar="DIR", default=None,
                   help=_("con --anathema, scrive anche i file da inviare (testo, pagina con il collegamento, elenco "
                          "dei dispositivi)"))
    p.add_argument("--lang", metavar="it|en", default=None,
                   help=_("lingua dei testi: it (italiano) o en (inglese). Predefinita: $HML_LANG, altrimenti it"))
    return p


def _lang_from_argv(argv: list[str]) -> str | None:
    """Value of ``--lang``, read before the parser exists so that ``--help`` and usage errors follow it."""
    value = None
    for i, arg in enumerate(argv):
        if arg == "--":
            break
        if arg == "--lang" and i + 1 < len(argv):
            value = argv[i + 1]
        elif arg.startswith("--lang="):
            value = arg.split("=", 1)[1]
    return value


def _load_profile(path: str) -> dict:
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise ValueError(_("{path}: non è un oggetto JSON").format(path=path))
    profile = data.get("profile", data)
    if not isinstance(profile, dict):
        raise ValueError(_("{path}: campo 'profile' non valido").format(path=path))
    return profile


def _write_spec(profile: dict, path: str) -> str:
    """Write the spec; returns which writer was used."""
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    if upstream.save_spec(profile, path):
        return "hackmate"
    payload = {"hackmate_spec": SPEC_VERSION, "profile": profile}
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, sort_keys=True, default=str)
    return "hwprobe"


def _print_summary(rows) -> None:
    width = max((len(label) for label, _value in rows), default=0)
    for label, value in rows:
        print(f"{label + ':':<{width + 1}} {value}")


def _print_checks(checks) -> None:
    for c in checks:
        mark = _LEVEL_MARK.get(c["level"])
        print(f"{_(mark) if mark else '[?]'} {c['title']}")
        if c.get("detail"):
            print(f"    {c['detail']}")
        if c.get("fix"):
            print("    " + _("Cosa fare: {fix}").format(fix=c["fix"]))


def _print_macos(result) -> None:
    print(_("macOS consigliato per questo computer: {name}").format(name=macos_headline(result)))
    if result.get("reasons"):
        print("  " + _("Perché non una versione più recente:"))
    for item in result.get("reasons") or []:
        print(f"    - {item['title']}")
        print(f"      {item['detail']}")
    mark = _LEVEL_MARK["info"]
    for item in result.get("notes") or []:
        print(f"  {_(mark)} {item['title']}")
        print(f"      {item['detail']}")
    available = result.get("available") or []
    if available:
        print("  " + _("HackMate propone: da {oldest} a {newest}").format(
            oldest=available[-1]["name"], newest=available[0]["name"]))


def _print_stambha(result) -> None:
    print(_("macOS 27 con Stambha (sperimentale): {verdict}").format(verdict=stambha_headline(result)))
    _print_checks(result.get("items") or [])
    for line in stambha_speed(result):
        print("  " + line)


def _print_corrections(corrections, stream) -> None:
    if not corrections:
        print(_("Nessuna correzione al profilo di HackMate."), file=stream)
        return
    print(_("Correzioni al profilo di HackMate ({n}):").format(n=len(corrections)), file=stream)
    for c in corrections:
        print(f"  {c['field']}: {c['old']!r} -> {c['new']!r}", file=stream)
        print(f"      {c['reason']}", file=stream)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else list(argv)
    previous = i18n.get_language()
    early = _lang_from_argv(argv)
    if early is not None:
        i18n.set_language(early)
    try:
        args = _parser().parse_args(argv)
        if args.lang is not None:
            i18n.set_language(args.lang)
        return _run(args)
    finally:
        # --lang is for this run only: leave an in-process caller's language alone
        i18n.set_language(previous)


def _run_anathema(args: argparse.Namespace, facts: dict) -> int:
    """The Anathema report on its own: it needs no HackMate scan, so it is quick."""
    rep = anathema.report(facts, args.anathema_compat,
                          version=None if os.path.abspath(args.root) == "/" else "")
    # la grafica Intel (tabella video del BIOS, convertitore LSPCON) per la ricerca sui driver di Tahoe
    gfx = igpu.collect(args.root, os.path.join(args.root, "dev/mem"))
    if gfx:
        rep["igpu"] = {k: v for k, v in gfx.items() if k != "vbt_b64"}
    if args.anathema_out:
        rep["files"] = anathema.write_files(rep, args.anathema_out) + igpu.write_files(gfx, args.anathema_out)
    rep["text"] = anathema.render_text(rep) + ("\n\n" + igpu.render_text(gfx) if gfx else "")
    rep["instructions"] = anathema.instructions()
    if args.json:
        json.dump(rep, sys.stdout, indent=2, ensure_ascii=False)
        print()
        return 0
    print(rep["text"])
    print(anathema.instructions())
    print()
    print(_("Collegamento alla segnalazione già compilata:"))
    print(rep["url"])
    if rep.get("files"):
        print()
        print(_("File scritti in {path}").format(path=args.anathema_out))
    return 0


def _run(args: argparse.Namespace) -> int:
    if args.hackmate_src:
        upstream.set_src(args.hackmate_src)
    src = upstream.get_src()
    live = os.path.abspath(args.root) == "/"

    facts = collect(args.root, extra_pci_ids=(os.path.join(src, "assets", "data", "pci.ids"),))
    if args.anathema:
        return _run_anathema(args, facts)

    # HackMate's own view of the machine, when there is one to correct.
    profile = None
    origin = ""
    if args.profile:
        profile = _load_profile(args.profile)
        origin = args.profile
    elif live and (args.spec or args.report or args.summary or args.checks or not args.json):
        # HackMate's scan describes the running machine, so it is only
        # meaningful when the facts were read from "/" as well.
        with contextlib.redirect_stdout(sys.stderr):
            profile = upstream.scan()
        origin = _("scansione di HackMate") if profile is not None else ""
    scanned = profile is not None
    if profile is None and args.spec:
        profile = upstream.empty_profile() or {}
        print(_("hwprobe: sorgenti di HackMate non importabili da "
                "{src}: profilo costruito dalle sole letture a basso livello").format(src=src), file=sys.stderr)

    corrections, notes = None, []
    if profile is not None:
        result = reconcile_full(profile, facts)
        profile, corrections, notes = result["profile"], result["corrections"], result["notes"]

    checks = run_checks(facts, profile)
    stambha = assess_stambha(facts, profile)
    macos = advise_macos(facts, profile, checks)
    rows = summary(facts, profile)

    written, spec_writer = [], ""
    if args.spec:
        spec_writer = _write_spec(profile, args.spec)
    if args.report:
        written = write_report(facts, args.report, profile, corrections)

    sections = args.summary or args.checks or bool(args.spec)
    if args.json:
        if not sections and not args.report:
            json.dump(facts, sys.stdout, indent=2, ensure_ascii=False, default=str)
            print()
            return 0
        doc: dict = {"lang": i18n.get_language(), "worst_level": worst_level(checks)}
        if args.summary:
            doc["summary"] = [[label, value] for label, value in rows]
        if args.checks:
            doc["checks"] = checks
            doc["stambha"] = stambha
            doc["macos"] = macos
            doc["kexts"] = expected_kexts(facts, profile)
        if profile is not None:
            doc["profile"] = profile
            doc["profile_source"] = origin if scanned else "hwprobe"
            doc["corrections"] = corrections
            doc["notes"] = notes
        if args.spec:
            doc["spec"] = {"path": os.path.abspath(args.spec), "writer": spec_writer}
        if args.report:
            doc["report_files"] = written
        json.dump(doc, sys.stdout, indent=2, ensure_ascii=False, default=str)
        print()
        return 0

    show_summary = args.summary or not (args.checks or args.spec or args.report)
    show_checks = args.checks or not (args.summary or args.spec or args.report)
    if show_summary:
        _print_summary(rows)
    if show_checks:
        if show_summary:
            print()
        _print_checks(checks)
        print()
        _print_macos(macos)
        print()
        _print_stambha(stambha)
    if args.spec:
        _print_corrections(corrections or [], sys.stdout)
        for n in notes:
            if n.get("reason"):
                print("  " + _("nota ({field}): {reason}").format(field=n["field"], reason=n["reason"]))
        print(_("Spec scritto in {path}").format(path=args.spec))
    if args.report:
        print(_("Rapporto scritto in {path} ({n} file)").format(path=args.report, n=len(written)))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(0)
    except SystemExit:
        raise
    except Exception as exc:  # noqa: BLE001
        _early = _lang_from_argv(sys.argv[1:])
        if _early is not None:
            i18n.set_language(_early)
        print(_("hwprobe: errore interno: {error}").format(error=f"{type(exc).__name__}: {exc}"), file=sys.stderr)
        sys.exit(1)
