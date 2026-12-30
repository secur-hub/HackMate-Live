"""Il blocco per installare macOS 27 in una sola partizione (carica-accanto.sh, nella live 1.13 con i file di accanto).

  blocca.py blocca /dev/sdaN [ETICHETTA]   guarda la partizione e, se è quella giusta e chi sta al computer ne riscrive
                                           l'etichetta, scrive blocco.json: da lì in poi la guida e lo script accettano solo lei
  blocca.py salva-prima CARTELLA|chiavetta la tabella delle partizioni e tutta la EFI del disco bloccato, copiate su un
                                           altro disco («chiavetta» = la partizione HML-MACOS27) e rilette
  blocca.py confronta                      le altre partizioni sono come al momento del blocco? Sola lettura
  blocca.py rimetti-tabella                dopo un'installazione interrotta: la tabella delle partizioni di prima, se fuori
                                           dalla partizione bloccata non è cambiato niente

«blocca», «salva-prima» e «confronta» non scrivono niente sui dischi interni."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import hmlanathema as hana
import hmlsys as hs

acc = hana._accanto()
CASA = Path(os.environ.get("HML_CASA", "/root/hml-accanto"))
WINDOWS = {"windows", "windows.old", "program files", "program files (x86)", "programdata", "users", "bootmgr", "bootmgr.efi",
           "pagefile.sys", "hiberfil.sys", "swapfile.sys", "ntldr", "$windows.~bt", "$winreagent"}
GB, MIB = 1 << 30, 1 << 20


class No(Exception):
    pass


def disco_di(nome: str) -> tuple[str, int]:
    """(nome del disco, numero) di una partizione, da /sys."""
    qui = hs.SYS / "class/block" / nome
    try:
        n = int((qui / "partition").read_text())
        return qui.resolve().parent.name, n
    except (OSError, ValueError):
        raise No(f"/dev/{nome} non è una partizione") from None


def guarda(dev: str, tipo: str) -> tuple[list[str], list[str], int]:
    """(nomi in radice, nomi in \\EFI, byte usati), montando un momento in sola lettura."""
    m = hs.RUN / "accanto-guarda"
    m.mkdir(parents=True, exist_ok=True)
    rc, out = hs.run(["mount", "-t", tipo, "-o", "ro", dev, str(m)], timeout=30)
    if rc != 0:
        raise No(f"{dev} non si apre in sola lettura, quindi non so che cosa contiene ({out.strip()[-120:]})")
    try:
        nomi = sorted(p.name for p in m.iterdir())
        efi = [p.name for q in m.iterdir() if q.name.lower() == "efi" and q.is_dir() for p in q.iterdir()]
        st = os.statvfs(m)
        return nomi, efi, (st.f_blocks - st.f_bfree) * st.f_frsize
    finally:
        hs.run(["umount", str(m)], timeout=30)


def di_windows(nomi: list[str], efi: list[str]) -> str:
    trovati = [n for n in nomi if n.lower() in WINDOWS] + [f"EFI\\{n}" for n in efi if n.lower() == "microsoft"]
    return ", ".join(trovati)


def riga(p: dict, settore: int, disco: str) -> str:
    return (f"{acc.nodo(disco, p['n'])}  {(p['fine'] - p['inizio'] + 1) * settore / GB:.1f} GiB  settori {p['inizio']}-{p['fine']}  "
            f"{acc.TIPI.get(p['tipo'], p['tipo'])}  {acc.firma(disco, p['inizio'], settore) or 'non riconosciuta'}  «{p['nome']}»")


def scrivi_blocco(b: dict) -> None:
    for cartella in (Path(acc.FILE_BLOCCO).parent, hana.chroot_dir() / "hml"):
        if cartella.is_dir():
            t = cartella / "blocco.json.parte"
            t.write_text(json.dumps(b, indent=1), encoding="utf-8")
            os.replace(t, cartella / "blocco.json")
    os.sync()


def blocca(dev: str, scritta: str | None) -> int:
    nome = Path(dev).name
    disco_nome, n = disco_di(nome)
    disco = f"/dev/{disco_nome}"
    if disco_nome == hs.boot_disk():
        raise No(f"{dev} sta sulla chiavetta di HackMate-Live")
    s = hana._sector({"name": disco_nome})
    if s != 512:
        raise No(f"{disco} ha settori da {s} byte: qui non si installa accanto")
    tab = acc.leggi_tabella(disco, s)
    if tab["tipo"] != "gpt":
        raise No(f"{disco} non ha una tabella GPT")
    p = next((p for p in tab["parti"] if p["n"] == n), None)
    if not p:
        raise No(f"la partizione {n} non è nella tabella di {disco}")
    no = acc.divieto(disco, tab, p)
    if no:
        raise No(f"{dev} NON si può usare: {no}")
    dentro = acc.firma(disco, p["inizio"], s)
    byte = (p["fine"] - p["inizio"] + 1) * s
    if dentro not in ("FAT32", "FAT16", "exFAT", "APFS", "vuota"):
        raise No(f"{dev} NON si può usare: non riconosco che cosa contiene")
    if byte < hana.CONTAINER_BYTES + 2 * MIB:
        raise No(f"{dev} è troppo piccola: {byte / GB:.1f} GiB, ne servono {hana.CONTAINER_BYTES / GB + 0.1:.1f}")
    contiene = {"APFS": "un volume di macOS (APFS), che non so guardare dentro", "vuota": "niente (è vuota)"}.get(dentro, "")
    if not contiene:
        nomi, efi, usati = guarda(dev, "exfat" if dentro == "exFAT" else "vfat")
        w = di_windows(nomi, efi)
        if w:
            raise No(f"{dev} NON si può usare: contiene cartelle o file di Windows ({w})")
        contiene = f"{len(nomi)} voci in radice, {usati / MIB:.0f} MiB usati" + (": " + ", ".join(nomi[:20]) if nomi else "")
    etichetta = hs.run(["blkid", "-p", "-o", "value", "-s", "LABEL", dev], timeout=30)[1].strip().splitlines()
    etichetta = (etichetta[0].strip() if etichetta else "") or p["nome"].strip() or p["guid"][:8]
    print(f"Disco {disco}: {hs.read(str(hs.SYS / 'block' / disco_nome / 'device/model')).strip()}, {tab['settori'] * s / GB:.1f} GiB")
    print("\nVERRÀ CANCELLATA, quando si installerà dalla guida, SOLO questa partizione:")
    print("   " + riga(p, s, disco))
    print(f"   etichetta: {etichetta}\n   codice (PARTUUID): {p['guid']}\n   contiene: {contiene}")
    print("Non si toccano:")
    for q in tab["parti"]:
        if q["n"] != n:
            print("   " + riga(q, s, disco))
    if scritta is None and sys.stdin.isatty():
        scritta = input("\nPer confermare riscrivi l'etichetta della partizione da cancellare: ").strip()
    if scritta is None:
        print(f"\nNiente è stato bloccato. Per confermare, riscrivi l'etichetta: blocca {dev} ETICHETTA")
        return 3
    if scritta != etichetta:
        raise No(f"«{scritta}» non è l'etichetta di {dev}. Niente è stato bloccato")
    (CASA / "blocco").mkdir(parents=True, exist_ok=True)
    gpt = CASA / "blocco/prima.gpt"
    gpt.unlink(missing_ok=True)
    rc, out = hs.run(["sgdisk", f"--backup={gpt}", disco], timeout=60)
    if rc != 0 or not gpt.is_file():
        raise No(f"la copia della tabella non riesce: {out.strip()[-200:]}")
    b = {"disco": tab["guid"], "dev": disco, "n": n, "partuuid": p["guid"], "inizio": p["inizio"], "fine": p["fine"],
         "tipo": p["tipo"], "etichetta": etichetta, "tabella": acc.impronta(tab),
         "altre": acc.impronte_altre(disco, tab, p["inizio"], p["fine"])}
    scrivi_blocco(b)
    acc.controlla_blocco(disco, "partizione", n)
    print(f"\nBLOCCATO: da adesso la guida e lo script accettano solo {dev} «{etichetta}». Sul disco non è stato scritto niente.")
    print(f"Impronte prese di {len(b['altre'])} altre partizioni; copia della tabella in {gpt} (in memoria: fai anche «salva-prima»).")
    return 0


def il_blocco() -> tuple[dict, str, dict]:
    b = acc.leggi_blocco()
    if not b:
        raise No("prima serve «blocca /dev/sdaN»")
    for d in hana._lsblk():
        if d.get("type") == "disk":
            dev = d.get("path") or f"/dev/{d['name']}"
            try:
                tab = acc.leggi_tabella(dev)
            except OSError:
                continue
            if tab["tipo"] == "gpt" and tab["guid"] == b["disco"]:
                return b, dev, tab
    raise No("il disco bloccato non c'è")


def sha(f: Path) -> str:
    h = hashlib.sha256()
    with open(f, "rb") as x:
        while c := x.read(MIB):
            h.update(c)
    return h.hexdigest()


def salva_prima(dove: str) -> int:
    b, disco, tab = il_blocco()
    if dove == "chiavetta":
        ok, perche = hana.open_stick_copy()
        if not ok:
            raise No(f"la partizione HML-MACOS27 non si apre: {perche}")
        base = Path(hana.area_mnt())
    else:
        base = Path(dove)
    if not base.is_dir():
        raise No(f"{base} non è una cartella")
    st = os.stat(base).st_dev
    blocco = Path(f"/sys/dev/block/{os.major(st)}:{os.minor(st)}")
    if not blocco.exists():
        raise No(f"{base} è nella memoria della live: si perderebbe spegnendo. Serve una cartella su una chiavetta")
    vero = blocco.resolve()
    suo = vero.parent.name if (vero / "partition").exists() else vero.name
    if suo == Path(disco).name:
        raise No(f"{base} è sullo stesso disco: la copia deve stare fuori")
    fine = base / f"hackmate-prima-{time.strftime('%Y%m%d-%H%M%S')}"
    t = fine.with_name(fine.name + ".parte")
    t.mkdir()
    rc, out = hs.run(["sgdisk", f"--backup={t / 'tabella.gpt'}", disco], timeout=60)
    if rc != 0:
        raise No(f"sgdisk: {out.strip()[-200:]}")
    s, pezzi = tab["settore"], [("tabella-testa.bin", 0, tab["primo"]), ("tabella-coda.bin", tab["ultimo"] + 1, tab["settori"] - tab["ultimo"] - 1)]
    pezzi += [(f"efi-{p['n']}.img", p["inizio"], p["fine"] - p["inizio"] + 1) for p in tab["parti"] if p["tipo"] == acc.GPT_EFI]
    if shutil.disk_usage(t).free < sum(q for _f, _a, q in pezzi) * s + 32 * MIB:
        shutil.rmtree(t)
        raise No(f"in {base} non c'è abbastanza spazio")
    somme = {}
    for nome, a, quanti in pezzi:
        h = hashlib.sha256()
        with open(disco, "rb") as x, open(t / nome, "wb") as y:
            x.seek(a * s)
            resta = quanti * s
            while resta > 0:
                c = x.read(min(resta, MIB))
                if not c:
                    raise No("lettura incompleta")
                y.write(c)
                h.update(c)
                resta -= len(c)
            y.flush()
            os.fsync(y.fileno())
            os.posix_fadvise(y.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)
        somme[nome] = h.hexdigest()
    somme["tabella.gpt"] = sha(t / "tabella.gpt")
    (t / "blocco.json").write_text(json.dumps(b, indent=1), encoding="utf-8")
    (t / "SHA256SUMS").write_text("".join(f"{h}  {n}\n" for n, h in somme.items()), encoding="utf-8")
    comandi = [f"sgdisk --load-backup=tabella.gpt {disco}"] + \
        [f"dd if={n} of={acc.nodo(disco, int(re.sub(r'[^0-9]', '', n)))} bs=1M conv=fsync" for n in somme if n.startswith("efi-")]
    (t / "LEGGIMI.txt").write_text("Copia fatta prima di installare macOS 27, del disco " + disco + ".\nPer tornare alla tabella delle partizioni "
                                   "e alla EFI di prima (dalla live, da questa cartella, controllando prima che il disco si chiami ancora "
                                   "così):\n  " + "\n  ".join(comandi) + "\n", encoding="utf-8")
    os.sync()
    for nome, h in somme.items():
        if sha(t / nome) != h:
            raise No(f"{nome} riletto non è uguale: la copia non vale")
    os.rename(t, fine)
    os.sync()
    print(f"COPIA FATTA in {fine} (disco {suo}):")
    for nome, h in somme.items():
        print(f"   {nome}  {(fine / nome).stat().st_size} byte  {h[:16]}")
    return 0


def confronta() -> int:
    _b, disco, _tab = il_blocco()
    problemi = acc.confronta_altre(disco)
    for x in problemi:
        print("ATTENZIONE:", x)
    if not problemi:
        print("Le altre partizioni sono come al momento del blocco: posizione, tipo, codici, primi e ultimi 64 MiB, e tutti i file "
              "della EFI fuori da \\anathema.")
    return 1 if problemi else 0


def rimetti() -> int:
    b, disco, tab = il_blocco()
    if acc.impronta(tab) == b["tabella"]:
        print("La tabella è già quella di prima.")
        return 0
    problemi = acc.confronta_altre(disco)
    if problemi:
        raise No("fuori dalla partizione bloccata qualcosa è cambiato, non tocco niente: " + "; ".join(problemi))
    dentro = [p["n"] for p in tab["parti"] if b["inizio"] <= p["inizio"] and p["fine"] <= b["fine"]]
    for n in dentro:
        if acc.aperta(disco, n):
            raise No(f"{acc.nodo(disco, n)} è aperta")
    gpt = CASA / "blocco/prima.gpt"
    if not gpt.is_file():
        raise No(f"manca {gpt}")
    rc, out = hs.run(["sgdisk", f"--load-backup={gpt}", disco], timeout=60)
    hs.run(["partprobe", disco], timeout=60)
    if acc.impronta(acc.leggi_tabella(disco)) != b["tabella"]:
        raise No(f"la tabella riletta non è quella di prima (sgdisk {rc}: {out.strip()[-200:]})")
    print(f"Tabella di prima rimessa: {acc.nodo(disco, b['n'])} è di nuovo intera (il suo contenuto di prima non c'è più). Le altre non sono "
          "state toccate. Si può ricominciare dalla guida.")
    return 0


def main(a: list[str]) -> int:
    try:
        if len(a) in (2, 3) and a[0] == "blocca":
            return blocca(a[1], a[2] if len(a) == 3 else None)
        if len(a) == 2 and a[0] == "salva-prima":
            return salva_prima(a[1])
        if a == ["confronta"]:
            return confronta()
        if a == ["rimetti-tabella"]:
            return rimetti()
    except (No, acc.Errore, OSError) as exc:
        print(f"\nFERMO: {exc}.")
        return 1
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
