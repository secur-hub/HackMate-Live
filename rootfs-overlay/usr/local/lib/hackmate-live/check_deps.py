#!/usr/bin/env python3
"""Verifica le dipendenze Python dichiarate da HackMate.

HackMate elenca le dipendenze in setup.py (lista DEPENDENCIES di coppie
(nome, specifica pip)). Questo script legge la lista SENZA eseguire setup.py
e stampa, una per riga, le specifiche non soddisfatte dai pacchetti installati.
Usato alla build e, dopo ogni aggiornamento automatico di HackMate, all'avvio.
"""
import ast
import re
import sys
from importlib import metadata


def parse_deps(path):
    tree = ast.parse(open(path, encoding="utf-8").read())
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "DEPENDENCIES" for t in node.targets
        ):
            return [spec for _name, spec in ast.literal_eval(node.value)]
    return []


def vtuple(version):
    return tuple(int(x) for x in re.findall(r"\d+", version)[:4])


def satisfied(spec):
    m = re.match(r"\s*([A-Za-z0-9_.\-]+)\s*(.*)", spec)
    if not m:
        return False
    name, rest = m.group(1), m.group(2)
    try:
        have = vtuple(metadata.version(name))
    except metadata.PackageNotFoundError:
        return False
    for cons in filter(None, (c.strip() for c in rest.split(","))):
        cm = re.match(r"(>=|<=|==|!=|~=|>|<)\s*([\w.]+)", cons)
        if not cm:
            return False
        op, want = cm.group(1), vtuple(cm.group(2))
        ok = {
            ">=": have >= want,
            "<=": have <= want,
            "==": have == want,
            "!=": have != want,
            ">": have > want,
            "<": have < want,
            "~=": have >= want and have[: len(want) - 1] == want[: len(want) - 1],
        }[op]
        if not ok:
            return False
    return True


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "/opt/hackmate/setup.py"
    try:
        deps = parse_deps(path)
    except (OSError, SyntaxError, ValueError) as exc:
        print(f"check_deps: impossibile leggere {path}: {exc}", file=sys.stderr)
        return 2
    for spec in deps:
        if not satisfied(spec):
            print(spec)
    return 0


if __name__ == "__main__":
    sys.exit(main())
