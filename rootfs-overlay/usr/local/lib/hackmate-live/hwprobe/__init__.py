"""hwprobe - low-level hardware probe for HackMate-Live.

Reads the kernel's raw interfaces (CPUID, PCI config space, SMBIOS, ACPI
namespace, HDA codec ids, EFI variables, MSRs) instead of scraping the text
output of lspci/dmesg, and uses the result to

* correct the hardware profile HackMate builds on Linux (``reconcile``),
* tell the user in plain words what has to be fixed first (``run_checks``),
* show and save what was found (``summary``, ``write_report``).

Standard library only.  Typical use::

    import hwprobe
    facts = hwprobe.collect()
    profile, corrections = hwprobe.reconcile(hackmate_profile_dict, facts)
    checks = hwprobe.run_checks(facts, profile)
    stambha = hwprobe.assess_stambha(facts, profile)      # macOS 27, a different route
    macos = hwprobe.advise_macos(facts, profile, checks)  # which version to pick in HackMate
    kexts = hwprobe.expected_kexts(facts, profile)        # what the finished stick should carry

Every text for the user exists in Italian and in English.  The language is
``$HML_LANG`` (``it`` or ``en``, Italian otherwise) until
``hwprobe.set_language("en")`` changes it, and it is read each time a text is
produced.  ``facts`` itself, check ids and levels, profile fields and the
names of the report files do not depend on it.

Command line: ``python3 -m hwprobe --help``.
"""

from __future__ import annotations

from .checks import LEVELS, run_checks, worst_level
from .collect import FACTS_VERSION, collect
from .i18n import get_language, set_language
from .kexts import expected as expected_kexts, missing as missing_kexts
from .macos import advise as advise_macos
from .reconcile import reconcile, reconcile_full
from .report import render_text, summary, write_report
from .stambha import assess as assess_stambha
from .upstream import set_src as set_hackmate_src

__all__ = [
    "FACTS_VERSION",
    "LEVELS",
    "advise_macos",
    "assess_stambha",
    "collect",
    "expected_kexts",
    "get_language",
    "missing_kexts",
    "reconcile",
    "reconcile_full",
    "render_text",
    "run_checks",
    "set_hackmate_src",
    "set_language",
    "summary",
    "worst_level",
    "write_report",
]
