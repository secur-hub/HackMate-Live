"""Guarded access to HackMate's own modules.

Policy decisions (which SMBIOS model fits a generation, which hardware is a
dead end) belong to HackMate.  Whenever its sources are importable they are
called instead of duplicating its tables.  HackMate updates itself on launch,
so every call is wrapped: if a helper has moved or changed shape the caller
gets ``None`` and leaves the corresponding field untouched.
"""

from __future__ import annotations

import importlib
import os
import sys

DEFAULT_SRC = "/opt/hackmate/src"
_src_dir = os.environ.get("HACKMATE_SRC", DEFAULT_SRC)
_cache: dict[tuple[str, str], object] = {}


def set_src(path: str | None) -> None:
    """Point the bridge at a HackMate checkout (its ``src`` directory)."""
    global _src_dir
    if path and path != _src_dir:
        _forget(_src_dir)
        _src_dir = path


def _forget(src: str) -> None:
    """Drop modules imported from ``src`` so another checkout can be loaded."""
    try:
        real = os.path.realpath(src).rstrip("/") + "/"
    except OSError:
        return
    for name, mod in list(sys.modules.items()):
        origin = getattr(mod, "__file__", None) or ""
        if origin and os.path.realpath(origin).startswith(real) and "hwprobe" not in name.split("."):
            del sys.modules[name]
    for key in [k for k in _cache if k[0] == src]:
        del _cache[key]
    if src in sys.path:
        sys.path.remove(src)


def get_src() -> str:
    return _src_dir


def _module(name: str, src: str | None = None):
    src = src or _src_dir
    key = (src, name)
    if key in _cache:
        return _cache[key]
    mod = None
    if src and os.path.isfile(os.path.join(src, f"{name}.py")):
        added = False
        try:
            if src not in sys.path:
                sys.path.insert(0, src)
                added = True
            importlib.invalidate_caches()
            mod = importlib.import_module(name)
            # Make sure we did not pick up an unrelated module of that name.
            origin = os.path.realpath(getattr(mod, "__file__", "") or "")
            if not origin.startswith(os.path.realpath(src).rstrip("/") + "/"):
                mod = None
        except Exception:  # noqa: BLE001 - any upstream breakage means "unavailable"
            mod = None
        finally:
            if added and mod is None:
                try:
                    sys.path.remove(src)
                except ValueError:
                    pass
    _cache[key] = mod
    return mod


def available(src: str | None = None) -> bool:
    return _module("hardware", src) is not None


def scan(src: str | None = None) -> dict | None:
    """HackMate's own hardware scan as a plain dict, or None."""
    hw = _module("hardware", src)
    if hw is None:
        return None
    try:
        return hw.profile_to_dict(hw.scan())
    except Exception:  # noqa: BLE001
        return None


def empty_profile(src: str | None = None) -> dict | None:
    hw = _module("hardware", src)
    if hw is None:
        return None
    try:
        return hw.profile_to_dict(hw.HardwareProfile())
    except Exception:  # noqa: BLE001
        return None


def smbios_for(profile: dict, src: str | None = None) -> str | None:
    """SMBIOS model HackMate would choose for this profile."""
    hw = _module("hardware", src)
    if hw is None:
        return None
    try:
        obj = hw.profile_from_dict(profile)
        hw.detect_smbios(obj)
        return obj.smbios_model or None
    except Exception:  # noqa: BLE001
        return None


def warnings_for(profile: dict, src: str | None = None) -> list[str] | None:
    """HackMate's hardware_warnings() for this profile (English), or None."""
    hw = _module("hardware", src)
    if hw is None:
        return None
    try:
        return list(hw.hardware_warnings(hw.profile_from_dict(profile)))
    except Exception:  # noqa: BLE001
        return None


def alc_supported(codec: str, src: str | None = None) -> bool | None:
    """Whether HackMate has an AppleALC layout for this codec string."""
    kexts = _module("kexts", src)
    if kexts is None:
        return None
    try:
        return bool(kexts.alc_layout_is_known(codec))
    except Exception:  # noqa: BLE001
        return None


def alc_layout(codec: str, src: str | None = None) -> int | None:
    kexts = _module("kexts", src)
    if kexts is None:
        return None
    try:
        return int(kexts.get_alc_layout(codec))
    except Exception:  # noqa: BLE001
        return None


def profile_fields(src: str | None = None) -> set[str] | None:
    hw = _module("hardware", src)
    if hw is None:
        return None
    try:
        return set(hw.HardwareProfile.__dataclass_fields__)
    except Exception:  # noqa: BLE001
        return None


def save_spec(profile: dict, path: str, src: str | None = None) -> bool:
    """Write the spec with HackMate's own writer.  False if unavailable."""
    hw = _module("hardware", src)
    if hw is None:
        return False
    try:
        hw.save_spec(hw.profile_from_dict(profile), path)
        return True
    except Exception:  # noqa: BLE001
        return False


def macos_versions(profile: dict, src: str | None = None) -> list[tuple[str, str]] | None:
    """The macOS versions HackMate will offer for this profile, newest first,
    as (version, name) pairs - exactly the list of its "Select macOS Version"
    screen.  None when HackMate cannot be asked."""
    recovery = _module("recovery", src)
    if recovery is None:
        return None
    try:
        versions = recovery.compatible_versions(
            int(profile.get("cpu_generation") or 0),
            str(profile.get("gpu_vendor") or ""),
            str(profile.get("cpu_vendor") or ""),
            str(profile.get("cpu_codename") or ""),
            str(profile.get("gpu_name") or ""),
            str(profile.get("cpu_name") or ""),
        )
        return [(str(v.version), str(v.name)) for v in versions]
    except Exception:  # noqa: BLE001
        return None


def selected_kexts(profile: dict, src: str | None = None) -> list[str] | None:
    """Names of the kexts HackMate selects for this profile (the ones it
    downloads itself), in its own order.  None when HackMate cannot be asked."""
    hw = _module("hardware", src)
    kexts = _module("kexts", src)
    if hw is None or kexts is None:
        return None
    try:
        chosen = kexts.select_kexts(hw.profile_from_dict(profile))
        return [str(k.name) for k in chosen if getattr(k, "repo", "")]
    except Exception:  # noqa: BLE001
        return None
