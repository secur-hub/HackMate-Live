"""Elenco delle correzioni con origine e licenza, dalle intestazioni delle patch.   elenco.py CARTELLA"""
import pathlib, re, sys
sys.stdout.reconfigure(encoding="utf-8")
NOTE = {
    "wine-11.23-darwin-msync": ("https://github.com/idiazraz/arrack (cdfc9b1)", "LGPL-2.1 o successiva"),
    "wine-11.23-display-lock": ("https://github.com/idiazraz/arrack (cdfc9b1)", "LGPL-2.1 o successiva"),
    "veloce": ("https://github.com/secur-hub/HackMate-Live, tools/arrack-velocita, scritta da noi", "LGPL-2.1 o successiva"),
    "wine-11.23-foreign-windows": ("https://github.com/secur-hub/HackMate-Live, tools/wine-finestre, scritta da noi", "LGPL-2.1 o successiva"),
    "wined3d-misura-prima-della-copia": ("https://github.com/secur-hub/HackMate-Live, tools/disegno-wined3d, scritta da noi", "LGPL-2.1 o successiva"),
}
print("Correzioni a Wine 11.23, nell'ordine in cui si applicano (file | origine | licenza)\n")
for p in sorted(pathlib.Path(sys.argv[1]).glob("*.patch")):
    testa = p.read_text(encoding="utf-8", errors="replace").split("\ndiff ")[0]
    campo = {k: v.strip() for k, v in re.findall(r"^(Origine|Licenza): *(.*)$", testa, re.M)}
    o, l = NOTE.get(p.stem[3:], (campo.get("Origine"), campo.get("Licenza")))
    if not o or not l:
        sys.exit(f"{p.name}: manca l'origine o la licenza")
    print(f"{p.name} | {o} | {l}")
print("\nDXMT 0.81 (https://github.com/3Shain/dxmt) con dxmt-0.81-split-tessellation.patch di Arrack | LGPL-2.1 o successiva")
print("MoltenVK 1.4.2 (https://github.com/KhronosGroup/MoltenVK, pubblicato da Khronos, non cambiato) | Apache-2.0")
