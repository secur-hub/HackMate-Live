"""Metal per i singoli programmi sulla scheda NVIDIA (fase 7 di hmlnvidia.py), dalla parte della chiavetta.

I file li mette in macOS 27 chi è al PC, con l'installatore di NVClean (tools/metal/install.sh, sulla chiavetta «metal/i»), e le
prove le fa «metal/m». Qui: la cartella sulla chiavetta è intera? i file sono nel disco? si tolgono anche senza avviare macOS; e i
registri metal-*.txt in poche parole. Togliere ripete «i undo» passo per passo, ma in una sola transazione di apfs-edit: o è tutto
com'era, o non è cambiato niente. Il macOS normale non usa quei file: la sua collezione non ha AnathemaMetalNub.
"""
from __future__ import annotations

import hashlib
import os
import posixpath
import re
from pathlib import Path

import hmlnvidia as nv
import hmlsys as hs

CARTELLA = "metal"                                          # nella parte HML-PROVA
K = "/private/var/db/anathema-metal"                        # dove «i» tiene l'elenco, e quello che c'era prima
COLLEGAMENTO = "/Library/Anathema/Vulkan/lib/libvulkan.1.dylib"
NOSTRO = "libvulkan.1.4.363.dylib"
POSTI = ("/Library/Anathema/Vulkan/", "/usr/local/share/vulkan/", "/System/Library/Extensions/AnathemaMetal.bundle/")
REGISTRO = re.compile(r"metal-\d{4}-\d{6}\.txt")
MEMORIA = 640                                               # MB: la libreria più grande si legge intera
SE_NO = f"Si può togliere anche da macOS 27, nel Terminale: sudo sh {K}/i undo"

# le parti di «m», nell'ordine, con quante prove hanno fatto passare la GTX 1650 dell'autore (150 in tutto)
PARTI = {
    "state": ("file e servizi al loro posto", 4), "gate": ("la scheda risponde a chi la chiede", 2), "compute": ("calcoli", 39),
    "runtime": ("memoria, eventi, errori", 43), "render": ("disegno", 54), "picture": ("un'immagine disegnata e riletta", 1),
    "window": ("una finestra per 10 secondi", 1), "speed": ("velocità", 2), "ending": ("programmi finiti male", 2),
    "desktop": ("la scrivania non è stata toccata", 2),
}


# -- la cartella sulla chiavetta
def controlla_cartella(m: Path) -> int:
    """I byte che «i» metterà in macOS; Errore se la cartella non c'è o non è intera."""
    c = m / CARTELLA
    if not (c / "SHA256").is_file():
        raise nv.Errore(f"Nella parte {nv.ETICHETTA_PROVA} della chiavetta manca la cartella «{CARTELLA}»: per questa fase serve la chiavetta "
                        "con Metal. Non ho scritto niente.")
    righe = [r.split(None, 1) for r in nv._leggi(c / "SHA256").splitlines() if r.strip()]
    nomi = [r[1].removeprefix("*").removeprefix("./") for r in righe if len(r) == 2]
    try:
        intera = {"i", "m", "sums"} <= set(nomi) and len(nomi) == len(righe) and not any(".." in n or n.startswith("/") for n in nomi) \
            and all(nv._sha(c / n) == r[0] for n, r in zip(nomi, righe))
        byte = sum((c / n).stat().st_size for n in nomi if n.startswith("files/")) if intera else 0
    except OSError:
        intera = False
    if not intera or not byte:
        raise nv.Errore(f"La cartella «{CARTELLA}» della chiavetta è rovinata o copiata a metà: la chiavetta va rifatta. Non ho scritto niente.")
    return byte


def pronta(d: dict) -> None:
    """Prima di preparare la fase di Metal: la cartella c'è ed è intera, e in macOS c'è posto (una copia nuova e quella di prima)."""
    dev = nv.partizione_prova()
    if not dev:
        raise nv.Errore(f"Non trovo la parte {nv.ETICHETTA_PROVA} della chiavetta. Non ho scritto niente.")
    with nv.montata(dev, "vfat") as m:
        if m is None:
            raise nv.Errore(f"La parte {nv.ETICHETTA_PROVA} della chiavetta non si apre. Non ho scritto niente.")
        serve = 2 * controlla_cartella(m) + nv.MARGINE_APFS
    libero = nv.contenitore(d)
    if libero < serve:
        raise nv.Errore(f"Sul disco di macOS 27 non c'è posto per Metal: servono {hs.human_size(serve)}, ce ne sono {hs.human_size(libero)}. "
                        "Non ho scritto niente.")


# -- i file nel disco di macOS 27
class Volume:
    """Il volume M27 in sola lettura: gli elenchi delle cartelle si leggono una volta sola."""

    def __init__(self, d: dict):
        self.d, self._visti = d, {}

    def elenco(self, cartella: str) -> dict[str, str] | None:
        """{nome: «d», «-» o «l»}, None se la cartella non c'è."""
        if cartella not in self._visti:
            rc, out = nv.am("apfs-edit", self.d["volume"], "--volume", "M27", "ls", cartella)
            if rc != 0 and "not found" not in out:
                hs.log(f"nvidia metal ls: {out.strip()[-300:]}")
                raise nv.Errore("Il disco di macOS 27 non si legge bene. Non ho cambiato niente.")
            self._visti[cartella] = {m[2]: m[1] for m in re.finditer(r"^([-dl?]) +\d+ (.+)$", out, re.M)} if rc == 0 else None
        return self._visti[cartella]

    def tipo(self, p: str) -> str:
        return (self.elenco(posixpath.dirname(p)) or {}).get(posixpath.basename(p), "")

    def leggi(self, p: str, dentro: str, qui: Path) -> bytes:
        b = nv.estrai(self.d, p, dentro, qui)
        if b is None:
            raise nv.Errore(f"Non riesco a leggere {p} dal disco di macOS 27. Non ho cambiato niente.")
        return b


def _nostri(testo: str) -> list[tuple[str, str]]:
    """[(impronta, dove va)] dal «sums» che «i» ha lasciato nel disco. Solo nei tre posti che conosciamo."""
    out = []
    for r in testo.splitlines():
        p = r.split()
        if len(p) != 3 or not re.fullmatch(r"[0-9a-f]{64}", p[0]) or not p[2].startswith(POSTI) or posixpath.normpath(p[2]) != p[2]:
            raise nv.Errore("L'elenco dei file di Metal nel disco non è quello che mi aspetto. Non ho cambiato niente. " + SE_NO)
        out.append((p[0], p[2]))
    return out


def stato(d: dict) -> str:
    """«no», «sì», «a metà» (installazione o ritorno interrotti), «cambiati»: i file di Metal nel disco di macOS 27."""
    v = Volume(d)
    if not v.tipo(K):
        return "no"
    if v.tipo(f"{K}/old") != "d" or not v.tipo(f"{K}/sums"):
        return "a metà"
    with nv.in_memoria(MEMORIA) as (qui, dentro):
        elenco = _nostri(v.leggi(f"{K}/sums", dentro, qui).decode("utf-8", "replace"))
        ci = [(s, t) for s, t in elenco if v.tipo(t)]
        if len(ci) != len(elenco) or not v.tipo(COLLEGAMENTO) or any(v.tipo(f"{t}.new") for _, t in elenco):
            return "a metà"
        return "sì" if all(hashlib.sha256(v.leggi(t, dentro, qui)).hexdigest() == s for s, t in ci) else "cambiati"


def _albero(v: Volume, cartella: str) -> list[str]:
    """I comandi per togliere una cartella con tutto quello che c'è dentro."""
    ops = []
    for n, tipo in (v.elenco(cartella) or {}).items():
        ops += _albero(v, f"{cartella}/{n}") if tipo == "d" else ["rm", f"{cartella}/{n}"]
    return [*ops, "rm", cartella]


def togli(d: dict) -> list[str] | None:
    """Rimette il disco com'era prima di «i», come farebbe «i undo». None se Metal non c'era; altrimenti i file lasciati stare
    perché qualcuno li ha cambiati dopo."""
    nv.contenitore(d)                                       # se macOS non è stato spento bene, non si tocca niente
    v = Volume(d)
    if not v.tipo(K):
        return None
    with nv.in_memoria(MEMORIA) as (qui, dentro):
        ops, via, lasciati, rimessi = [], set(), [], {}
        # senza «old» l'installatore non aveva ancora toccato niente; con «old» ma senza «sums» un ritorno era già finito
        if v.tipo(f"{K}/old") == "d" and v.tipo(f"{K}/sums"):
            elenco = _nostri(v.leggi(f"{K}/sums", dentro, qui).decode("utf-8", "replace"))

            def rm(p: str) -> None:
                ops.extend(("rm", p))
                via.add(p)
            for p in (f"{COLLEGAMENTO}.new", *(f"{t}.new" for _, t in elenco)):
                if v.tipo(p):
                    rm(p)
            for i, (s, t) in enumerate(elenco):
                era = f"{K}/old/{t.replace('/', '_')}"
                if v.tipo(era):
                    b = v.leggi(era, dentro, qui)
                    (qui / f"era{i}").write_bytes(b)
                    modo = "755" if t.endswith(".dylib") or "/MacOS/" in t else "644"
                    ops += ["put", t, "--from", f"{dentro}/era{i}", "--mode", modo, "--owner", "0:0"]
                    rimessi[t] = hashlib.sha256(b).hexdigest()
                elif v.tipo(t):
                    if hashlib.sha256(v.leggi(t, dentro, qui)).hexdigest() == s:
                        rm(t)
                    else:
                        lasciati.append(t)
            if v.tipo(f"{K}/link"):
                era = v.leggi(f"{K}/link", dentro, qui).decode("utf-8", "replace").strip()
                if era not in ("", NOSTRO):                 # apfs-edit non sa fare i collegamenti
                    raise nv.Errore("Prima di Metal c'era un altro Vulkan, e da qui non so rimetterne il collegamento. Non ho cambiato niente. " + SE_NO)
                if not era and v.tipo(COLLEGAMENTO) == "l":
                    rm(COLLEGAMENTO)
            nuove = v.leggi(f"{K}/dirs", dentro, qui).decode("utf-8", "replace").split("\n") if v.tipo(f"{K}/dirs") else []
            for c in sorted({c for c in nuove if c and any(t.startswith(c + "/") for _, t in elenco)}, reverse=True):
                dentro_c = v.elenco(c)
                if dentro_c is not None and all(f"{c}/{n}" in via for n in dentro_c):
                    rm(c)
        ops += _albero(v, K)
        with nv.scrivibile(d):
            rc, out = nv.am("apfs-edit", d["volume"], "--volume", "M27", *ops)
            os.sync()
        for dev in (d["disco"], d["apfs"]):                 # si rilegge dal disco, non dalla memoria
            hs.run(["blockdev", "--flushbufs", dev], timeout=60)
        if rc != 0:
            hs.log(f"nvidia metal: {out.strip()[-600:]}")
            raise nv.Errore("Non sono riuscito a togliere Metal: il disco è rimasto com'era. Il macOS normale non usa quei file. " + SE_NO)
        v = Volume(d)
        if v.tipo(K) or any(v.tipo(p) for p in via) or any(hashlib.sha256(v.leggi(t, dentro, qui)).hexdigest() != s for t, s in rimessi.items()):
            raise nv.Errore("Ho tolto Metal, ma riletto il disco non è come dovrebbe: può essere rovinato. Non fare altre prove.")
    return lasciati


# -- i registri metal-*.txt
def registri(d: dict, tranne=()) -> dict[str, bytes]:
    """I registri di «m» che non c'erano già: sulla chiavetta, o in macOS quando la chiavetta non si poteva scrivere."""
    out: dict[str, bytes] = {}
    with nv.montata(nv.partizione_prova(), "vfat") as m:
        for f in sorted((m / CARTELLA).glob("metal-*.txt")) if m else ():
            if REGISTRO.fullmatch(f.name) and f.name not in tranne:
                with open(f, "rb") as fh:
                    out[f.name] = fh.read(4 << 20)
    casa = "/private/var/root"
    with nv.in_memoria() as (qui, dentro):
        for n in sorted(Volume(d).elenco(casa) or {}):
            if REGISTRO.fullmatch(n) and n not in tranne and n not in out and (b := nv.estrai(d, f"{casa}/{n}", dentro, qui)):
                out[n] = b
    return dict(sorted(out.items()))


def leggi(file: dict[str, bytes]) -> dict:
    """{'parti': {nome: (esito, passate, sbagliate, [quali])}, 'scheda', 'mac', 'xid', 'morta'}. Con più registri vale l'ultimo di
    ogni parte; morta: la parte in cui il PC si è fermato, se l'ultimo registro non ha la riga RESULT."""
    out: dict = {"parti": {}, "scheda": "", "mac": "", "xid": [], "morta": ""}
    for b in file.values():
        t, corre = b.decode("utf-8", "replace"), ""
        for r in t.splitlines():
            if x := re.match(r"===== (\w+): (.*)", r):
                p, che = x[1], x[2]
                if p not in PARTI:
                    continue
                if che.startswith("RUNNING"):
                    corre = p
                    out["parti"][p] = ("interrotta", 0, 0, [])
                elif e := re.match(r"(PASS|FAIL)  (\d+) passed, (\d+) failed(?::([^(;]*))?", che):
                    corre = ""
                    quali = [q for q in (e[4] or "").split() if re.fullmatch(r"[\w-]{1,40}", q)][:12]
                    out["parti"][p] = ("riuscita" if e[1] == "PASS" else "non riuscita", int(e[2]), int(e[3]), quali)
                    if p == "gate" and (s := re.search(r"\(([\w .,()/-]{3,80}?)\)(?:;|$)", che)):
                        out["scheda"] = nv.pulita(s[1])
            elif x := re.match(r"Metal on NVK.* macOS (\w{4,12}),", r):
                out["mac"] = x[1]
        out["xid"] += [n for n in re.findall(r"\bXid\b\D{0,40}?(\d{1,3})\b", re.sub(r"\([^)]*\)", "", t)) if n not in out["xid"]]
        out["morta"] = "" if re.search(r"^RESULT (PASS|FAIL)", t, re.M) else corre or "inizio"
    return out


def giudizio(m: dict) -> tuple[str, str]:
    parti = m["parti"]
    if not parti and not m["morta"]:
        return nv.NON_CHIARA, "sulla chiavetta non c'è un registro nuovo di Metal: i comandi del foglio non sono stati dati, o non sono partiti"
    if m["morta"]:
        return nv.FALLITA, f"le prove di Metal si sono fermate a metà, nella parte «{PARTI.get(m['morta'], ('iniziale',))[0]}»"
    male = [PARTI[p][0] for p in PARTI if p in parti and parti[p][0] != "riuscita"]
    if male:
        return nv.FALLITA, "prove di Metal non riuscite: " + ", ".join(male)
    if mancano := [PARTI[p][0] for p in PARTI if p not in parti]:
        return nv.NON_CHIARA, "mancano delle prove di Metal: " + ", ".join(mancano)
    return nv.RIUSCITA, f"tutte le prove di Metal sono riuscite ({sum(p[1] for p in parti.values())})"


def righe(m: dict) -> list[str]:
    """Per il riassunto che si può mandare: solo nomi nostri, numeri e i nomi delle prove. Niente righe copiate dal registro."""
    if not m["parti"] and not m["morta"]:
        return ["Metal: nessun registro nuovo"]
    out = [f"Metal, scheda trovata dai programmi: {m['scheda'] or 'nessuna'}" + (f", macOS {m['mac']}" if m["mac"] else "")]
    for p, (nome, attese) in PARTI.items():
        if p not in m["parti"]:
            out.append(f"  {p}, {nome}: non fatta")
            continue
        esito, si, no, quali = m["parti"][p]
        out.append(f"  {p}, {nome}: {esito.upper() if esito != 'riuscita' else esito}" + (f", {si} su {max(si + no, attese)}" if esito != "interrotta" else "")
                   + (f" (sbagliate: {' '.join(quali)})" if quali else ""))
    fatte = sum(x[1] for x in m["parti"].values())
    return [*out, f"Metal, in tutto: {fatte} prove riuscite su {sum(a for _, a in PARTI.values())}",
            "Errori della scheda durante le prove (Xid): " + (", ".join(m["xid"][:8]) or "nessuno")]
