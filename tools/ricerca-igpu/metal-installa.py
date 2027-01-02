#!/usr/bin/env python3
"""Metal, fase 2b: mette i pezzi Metal Intel nel disco di macOS 27 della copia, senza ricostruirlo, con
`anathema-media apfs-edit` (Anathema v0.1.0-beta1), e toglie le due correzioni con cui Anathema fa disegnare
WindowServer senza scheda grafica.

    metal-installa.py --am ANATHEMA_MEDIA --img DISCO.raw --radice CARTELLA
                      [--togli-fix39] [--togli-fix65] [--inserisci /usr/lib/HMLMetalAdattatore.dylib] [--prova]

--radice  cartella che rispecchia i percorsi del disco (System/Library/Extensions/..., usr/lib/...): ogni cartella
          che manca viene creata, ogni file viene scritto (proprietario root:wheel, permessi del file locale).
--togli-fix39  toglie useIOP / useIOP_onIG = NO da Library/Preferences/com.apple.CoreDisplay.plist
--togli-fix65  toglie le variabili CA_* dall'ambiente di WindowServer (LaunchDaemons/com.apple.WindowServer.plist)
--tieni-ca NOME  con --togli-fix65: questa variabile CA_* resta (nome intero o la sua fine, per esempio DIRTY_REGIONS;
               si può ripetere; «tutte» le tiene tutte)
--coredisplay K=V  scrive K in Library/Preferences/com.apple.CoreDisplay.plist (YES/NO come sì/no, numeri come
               numeri; si può ripetere), solo per le prove (metal=si-sw, hml_cd=K=V,K=V)
--inserisci    aggiunge DYLD_INSERT_LIBRARIES all'ambiente di WindowServer (l'adattatore dei 12 metodi)
--ambiente K=V altre variabili per WindowServer (per esempio OS_ACTIVITY_DT_MODE=1: i messaggi di sistema anche
               sullo stderr)
--stderr-console  stdout e stderr di WindowServer sulla console (finiscono nel registro seriale della prova)
--xpc-ambiente PERCORSO:K=V  variabile nell'ambiente di un servizio XPC (Info.plist, XPCService.EnvironmentVariables)
--xpc-lanciatore ESEGUIBILE:LANCIATORE  mette il nostro lanciatore (file locale) al posto dell'eseguibile di un servizio
               XPC; l'originale resta accanto con il nome ESEGUIBILE.originale (transazione a parte: se apfs-edit
               rifiuta, il resto è già scritto e lo dice)
--base CARTELLA  lavora nella copia che prepara «Aggiorna Anathema» (stessi percorsi, dentro CARTELLA) e non nei file con cui
               macOS parte. Le preferenze di CoreDisplay non sono lì: restano quelle del disco
--prova        non scrive niente (apfs-edit --dry-run)

Tutte le modifiche sono una sola transazione di apfs-edit. Rapporto solo testo.
"""
import argparse
import os
import plistlib
import subprocess
import sys
import tempfile

WS = "System/Library/LaunchDaemons/com.apple.WindowServer.plist"
CD = "Library/Preferences/com.apple.CoreDisplay.plist"
CA = ("CA_DISABLE_DIRTY_REGIONS", "CA_DISABLE_BACKDROP_CACHE", "CA_DISABLE_WINDOW_FLATTENING",
      "CA_DISABLE_OCCLUSION_CULLING", "CA_ALWAYS_RENDER")


def parti_m27():
    """Le partizioni dove cercare il volume M27: quella detta dalla live (HML_M27_PARTE, macOS 27 accanto ad altri
    sistemi: mai cercarlo nelle loro) o, di base, le prime cinque."""
    n = os.environ.get("HML_M27_PARTE", "")
    return [int(n)] if n.isdigit() and 1 <= int(n) <= 128 else range(1, 6)


def ae(am, dove, *args, controlla=True):
    r = subprocess.run([am, "apfs-edit", dove, *args], capture_output=True, text=True)
    if controlla and r.returncode:
        sys.exit(f"apfs-edit {' '.join(args[:3])}: {r.stderr.strip() or r.stdout.strip()}")
    return r


def trova_volume(am, img):
    """IMAGE@pN della partizione con il volume di sistema modificabile (M27)."""
    for n in parti_m27():
        r = ae(am, f"{img}@p{n}", controlla=False)
        print(f"  partizione {n}: " + (r.stdout.strip().replace("\n", " | ") or r.stderr.strip()[:200]))
        if r.returncode == 0 and "editable" in r.stdout and "M27" in r.stdout:
            return f"{img}@p{n}"
    sys.exit("nessun volume M27 modificabile nel disco")


def esiste(am, dove, path):
    return ae(am, dove, "--volume", "M27", "stat", path, controlla=False).returncode == 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--am", required=True)
    ap.add_argument("--img", required=True)
    ap.add_argument("--radice", required=True)
    ap.add_argument("--togli-fix39", action="store_true")
    ap.add_argument("--togli-fix65", action="store_true")
    ap.add_argument("--tieni-ca", action="append", default=[], help="con --togli-fix65, variabile CA_* da lasciare")
    ap.add_argument("--coredisplay", action="append", default=[], help="K=V in com.apple.CoreDisplay.plist (prove)")
    ap.add_argument("--inserisci", default="")
    ap.add_argument("--prova", action="store_true")
    ap.add_argument("--base", default="")
    ap.add_argument("--ambiente", action="append", default=[], help="K=V in più nell'ambiente di WindowServer")
    ap.add_argument("--stderr-console", action="store_true", help="stdout e stderr di WindowServer su /dev/console")
    ap.add_argument("--xpc-ambiente", action="append", default=[],
                    help="PERCORSO_INFO_PLIST:K=V, variabile nell'ambiente di un servizio XPC (XPCService.EnvironmentVariables)")
    ap.add_argument("--xpc-lanciatore", action="append", default=[],
                    help="ESEGUIBILE_NEL_DISCO:LANCIATORE_LOCALE, il lanciatore al posto dell'eseguibile (originale in .originale)")
    A = ap.parse_args()
    base = A.base.rstrip("/")
    if base:
        A.togli_fix39, A.coredisplay = False, []

    print("== Metal fase 2b: pezzi Intel nel disco di macOS 27")
    dove = trova_volume(A.am, A.img)
    ops, cartelle, file_ = [], 0, 0
    for cart, dirs, files in os.walk(A.radice):
        dirs.sort()
        rel = os.path.relpath(cart, A.radice)
        if rel != "." and not esiste(A.am, dove, base + "/" + rel):
            ops += ["mkdir", base + "/" + rel, "--mode", "755", "--owner", "0:0"]
            cartelle += 1
        for f in sorted(files):
            loc = os.path.join(cart, f)
            if os.path.islink(loc):
                continue
            dest = base + "/" + os.path.normpath(os.path.join(rel, f))
            modo = "755" if os.stat(loc).st_mode & 0o111 else "644"
            ops += ["put", dest, "--from", loc, "--mode", modo, "--owner", "0:0"]
            file_ += 1
    print(f"  dalla cartella dei pezzi: {cartelle} cartelle nuove, {file_} file")

    tmp = tempfile.mkdtemp(prefix="hml-metal-")
    # WindowServer: le variabili d'ambiente
    ws = os.path.join(tmp, "ws.plist")
    ae(A.am, dove, "--volume", "M27", "get", base + "/" + WS, "--out", ws)
    with open(ws, "rb") as f:
        d = plistlib.load(f)
    env = d.get("EnvironmentVariables") or {}
    print(f"  WindowServer, ambiente prima: {', '.join(sorted(env)) or '(vuoto)'}")
    if A.togli_fix65:
        tieni = {v for v in CA for t in A.tieni_ca if t and (t == "tutte" or v == t or v.endswith("_" + t.lstrip("_")))}
        for t in A.tieni_ca:
            if t and t != "tutte" and not any(v == t or v.endswith("_" + t.lstrip("_")) for v in CA):
                print(f"  WindowServer: {t} non è una delle variabili di fix65 ({', '.join(CA)})")
        for v in CA:
            if v in tieni:
                print(f"  WindowServer: {v} resta" + (f" (= {env[v]})" if v in env else " (ma non c'era)"))
            else:
                env.pop(v, None)
    if A.inserisci:
        prima = env.get("DYLD_INSERT_LIBRARIES", "")
        env["DYLD_INSERT_LIBRARIES"] = A.inserisci if not prima else prima + ":" + A.inserisci
    for kv in A.ambiente:
        k, _, v = kv.partition("=")
        env[k] = v
    if A.stderr_console:
        d["StandardErrorPath"] = "/dev/console"
        d["StandardOutPath"] = "/dev/console"
        print("  WindowServer: stdout e stderr sulla console")
    if env:
        d["EnvironmentVariables"] = env
    else:
        d.pop("EnvironmentVariables", None)
    print(f"  WindowServer, ambiente dopo: {', '.join(sorted(env)) or '(vuoto)'}")
    with open(ws, "wb") as f:
        plistlib.dump(d, f, fmt=plistlib.FMT_XML)
    ops += ["put", base + "/" + WS, "--from", ws, "--mode", "644", "--owner", "0:0"]

    # servizi XPC (per esempio MTLCompilerService): variabili d'ambiente nel loro Info.plist
    for i, voce in enumerate(A.xpc_ambiente):
        percorso, _, kv = voce.partition(":")
        k, _, v = kv.partition("=")
        loc = os.path.join(tmp, f"xpc{i}.plist")
        if ae(A.am, dove, "--volume", "M27", "get", percorso, "--out", loc, controlla=False).returncode:
            print(f"  servizio XPC: {percorso} NON trovato")
            continue
        with open(loc, "rb") as f:
            d = plistlib.load(f)
        xs = d.setdefault("XPCService", {})
        amb = xs.setdefault("EnvironmentVariables", {})
        amb[k] = v
        with open(loc, "wb") as f:
            plistlib.dump(d, f, fmt=plistlib.FMT_XML)
        print(f"  servizio XPC {percorso.rsplit('/', 3)[-3]}: ambiente {', '.join(sorted(amb))}")
        ops += ["put", percorso, "--from", loc, "--mode", "644", "--owner", "0:0"]

    # CoreDisplay: useIOP
    if A.togli_fix39:
        cd = os.path.join(tmp, "cd.plist")
        if ae(A.am, dove, "--volume", "M27", "get", "/" + CD, "--out", cd, controlla=False).returncode == 0:
            with open(cd, "rb") as f:
                d = plistlib.load(f)
            via = [k for k in ("useIOP", "useIOP_onIG") if d.pop(k, None) is not None]
            print(f"  CoreDisplay: tolte {', '.join(via) or 'nessuna chiave'}; restano {', '.join(sorted(d)) or 'nessuna'}")
            with open(cd, "wb") as f:
                plistlib.dump(d, f, fmt=plistlib.FMT_XML)
            ops += ["put", "/" + CD, "--from", cd, "--mode", "644", "--owner", "0:0"]
        else:
            print("  CoreDisplay: nessuna preferenza (fix39 non c'era)")

    # CoreDisplay: chiavi scritte a mano (solo prove: per esempio useIOP, enableWSAA_onIG)
    if A.coredisplay:
        cd = os.path.join(tmp, "cd2.plist")
        d = {}
        if ae(A.am, dove, "--volume", "M27", "get", "/" + CD, "--out", cd, controlla=False).returncode == 0:
            with open(cd, "rb") as f:
                d = plistlib.load(f)
            if A.togli_fix39:
                for k in ("useIOP", "useIOP_onIG"):
                    d.pop(k, None)
        for kv in A.coredisplay:
            k, _, v = kv.partition("=")
            if v.upper() in ("YES", "TRUE", "SI"):
                d[k] = True
            elif v.upper() in ("NO", "FALSE"):
                d[k] = False
            elif v.lstrip("-").isdigit():
                d[k] = int(v)
            else:
                d[k] = v
        print("  CoreDisplay, chiavi scritte (prove): " + ", ".join(f"{k}={d[k]}" for k in sorted(d)))
        with open(cd, "wb") as f:
            plistlib.dump(d, f, fmt=plistlib.FMT_XML)
        # l'ultima put dello stesso file vale: si toglie quella di --togli-fix39
        i = 0
        while i < len(ops):
            if ops[i] == "put" and ops[i + 1] == "/" + CD:
                del ops[i:i + 8]
            else:
                i += 1
        ops += ["put", "/" + CD, "--from", cd, "--mode", "644", "--owner", "0:0"]

    r = ae(A.am, dove, "--volume", "M27", *(["--dry-run"] if A.prova else []), *ops)
    righe = r.stdout.strip().splitlines()
    print(f"  apfs-edit: {len(righe)} righe di esito" + (" (prova, niente scritto)" if A.prova else ""))
    for x in righe[-8:]:
        print("    " + x)
    # lanciatori al posto degli eseguibili dei servizi XPC: transazione a parte
    for i, voce in enumerate(A.xpc_lanciatore):
        eseg, _, lanc = voce.partition(":")
        orig = os.path.join(tmp, f"originale{i}")
        r = ae(A.am, dove, "--volume", "M27", "get", eseg, "--out", orig, controlla=False)
        if r.returncode or not os.path.isfile(orig):
            print(f"  lanciatore: {eseg} NON trovato: {(r.stderr or r.stdout).strip()[:200]}")
            continue
        print(f"  lanciatore: originale {eseg} ({os.path.getsize(orig)} byte) -> {eseg}.originale; "
              f"lanciatore {os.path.getsize(lanc)} byte")
        r = ae(A.am, dove, "--volume", "M27", *(["--dry-run"] if A.prova else []),
               "put", eseg + ".originale", "--from", orig, "--mode", "755", "--owner", "0:0",
               "put", eseg, "--from", lanc, "--mode", "755", "--owner", "0:0", controlla=False)
        if r.returncode:
            print(f"  lanciatore: apfs-edit NON riuscito: {(r.stderr or r.stdout).strip()[:300]}")
        else:
            for x in r.stdout.strip().splitlines()[-3:]:
                print("    " + x)
            for x in (eseg, eseg + ".originale"):
                s = ae(A.am, dove, "--volume", "M27", "stat", x, controlla=False)
                print(f"  {x}: " + ((s.stdout.strip().splitlines() or ["?"])[0][:150] if s.returncode == 0 else "MANCA"))

    # controllo: i file ci sono davvero
    for x in (base + "/System/Library/Extensions/AppleIntelKBLGraphicsMTLDriver.bundle/Contents/MacOS/AppleIntelKBLGraphicsMTLDriver",
              A.inserisci):
        if x and not A.prova:
            s = ae(A.am, dove, "--volume", "M27", "stat", x, controlla=False)
            print(f"  {x}: " + (s.stdout.strip().splitlines() or ["?"])[0][:150] if s.returncode == 0 else f"  {x}: MANCA")
    return 0


if __name__ == "__main__":
    sys.exit(main())
