#!/usr/bin/env python3
"""Solo per le prove lunghe (prova-base-nuova.yml): aggiunge alla riga «gt lavori schermo» della scheda Intel finta lo stato delle
interruzioni della pipe A. Dice se la fine di un'immagine è rimasta mascherata, in attesa di macOS, o tolta da macOS.

  conta-interruzioni.py hml-igd.c        cambia il file al suo posto; si ferma se il sorgente non è quello atteso
"""
import sys

CAMBI = (
    ("static uint32_t pending_master(HmlIgd *s)\n",
     "static uint32_t c_ultima, c_vbl, c_msi, c_tolte_flip, c_tolte_vbl, c_mascherate;\nstatic uint32_t pending_master(HmlIgd *s)\n"),
    ("            msi_notify(pd, 0);\n", "            c_msi++;\n            msi_notify(pd, 0);\n"),
    ("        W(s, isr + 8, R(s, isr + 8) | bit);\n    }\n    update_irq(s);\n",
     "        W(s, isr + 8, R(s, isr + 8) | bit);\n        c_vbl += isr == DE_PIPE_ISR(0) && bit == PIPE_VBLANK;\n    }\n    update_irq(s);\n"),
    ("        s->flip_irq++;\n        raise_event(s, isr, bit);\n",
     "        s->flip_irq++;\n        c_mascherate += !(R(s, MASTER_IRQ) & MASTER_ENABLE);\n        raise_event(s, isr, bit);\n"),
    ("        uint32_t k = ++s->flip_moved;\n", "        uint32_t k = ++s->flip_moved;\n        c_ultima = s->ticks;\n"),
    ("        if (off == DE_PIPE_ISR(p) + 8) {\n            W(s, off, R(s, off) & ~val);\n",
     "        if (off == DE_PIPE_ISR(p) + 8) {\n            c_tolte_flip += p == 0 && (R(s, off) & val & PIPE_FLIP_DONE(0));\n"
     "            c_tolte_vbl += p == 0 && (R(s, off) & val & PIPE_VBLANK);\n            W(s, off, R(s, off) & ~val);\n"),
    ("    if ((s->ticks + 1) % (60 * 30) == 0 && flips != s->flip_said) {\n        s->flip_said = flips;\n",
     "    if ((s->ticks + 1) % (60 * 30) == 0 && (flips != s->flip_said || pipe_on(s, 0))) {\n        s->flip_said = flips;\n"
     "        uint32_t i = DE_PIPE_ISR(0);\n"
     "        SAY(\"gt stato interruzioni %us: IIR %08x IMR %08x IER %08x principale %08x, in attesa del vblank %x; vblank alzati %u tolti %u, \"\n"
     "            \"fine immagine tolte %u, alzate con la principale spenta %u, MSI %u, lavori del motore 3D %\" PRIu64 \", ultima immagine nuova a %u.%u s\", (s->ticks + 1) / 60, R(s, i + 8), R(s, i + 4),\n"
     "            R(s, i + 0xC), R(s, MASTER_IRQ), s->flip_pending[0], c_vbl, c_tolte_vbl, c_tolte_flip, c_mascherate, c_msi, (uint64_t)s->eng[0].runs, c_ultima / 60, c_ultima % 60 / 6);\n"),
)
f = sys.argv[1]
t = open(f, encoding="utf-8").read()
for prima, dopo in CAMBI:
    if t.count(prima) != 1:
        sys.exit(f"{f}: punto non riconosciuto ({t.count(prima)} volte): {prima[:60]!r}")
    t = t.replace(prima, dopo)
open(f, "w", encoding="utf-8").write(t)
print("scheda finta: conteggio delle interruzioni aggiunto")
