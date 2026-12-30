"""Dentro la live: la guida vera (guide.py, con i dischi veri del PC finto) su uno schermo finto, con i tasti premuti da qui.
  pilota_guida.py guarda DISCO     che cosa la guida lascia scegliere (dischi, posti, partizioni); non sceglie niente
  pilota_guida.py installa DISCO   sceglie il disco, «Una partizione che c'è già», la partizione, l'ordine di avvio di adesso,
                                   scrive il nome del disco e conferma; poi resta aperta (la prova la uccide durante la copia)
Stampa una riga GUIDA {json}."""
import asyncio
import json
import sys

LIB = "/usr/local/lib/hackmate-live"
sys.path.insert(0, LIB)
import guide  # noqa: E402
import hmlanathema as hana  # noqa: E402
from textual.widgets import OptionList, Static  # noqa: E402

fai, dev = sys.argv[1], sys.argv[2]
visto = {"dischi": None, "posti": None, "partizioni": None, "testi": [], "lanciata": False}


def testi(s):
    out = []
    for w in s.query(Static):
        try:
            out.append(str(w.render()))
        except Exception:                       # noqa: BLE001 - un testo che non si disegna non ferma la prova
            pass
    return " ".join(" ".join(out).split())


async def aspetta(pilot, cosa, secondi=60):
    for _ in range(secondi * 4):
        await pilot.pause(0.25)
        if cosa():
            return True
    return False


async def scegli(pilot, app, chiave):
    lst = app.screen.query_one("#choices", OptionList)
    ids = [lst.get_option_at_index(i).id for i in range(lst.option_count)]
    lst.highlighted = ids.index(chiave)
    prima = app.screen
    await pilot.press("enter")
    await aspetta(pilot, lambda: app.screen is not prima, 60)


def opzioni(app):
    lst = app.screen.query_one("#choices", OptionList)
    return {lst.get_option_at_index(i).id: str(lst.get_option_at_index(i).prompt) for i in range(lst.option_count)}


async def giro():
    app = guide.Guide()
    async with app.run_test(size=(150, 60)) as pilot:
        await pilot.pause(2)
        app.push_screen(guide.AnathemaScreen())
        await pilot.pause(8)
        s = app.screen
        s._ask_disk({})
        scelta = await aspetta(pilot, lambda: isinstance(app.screen, guide.ChoiceModal), 20)
        visto["testi"].append(testi(app.screen)[-3000:])
        visto["dischi"] = opzioni(app) if scelta else {}
        if dev in visto["dischi"]:
            await scegli(pilot, app, dev)
            await aspetta(pilot, lambda: isinstance(app.screen, guide.ChoiceModal), 30)
            visto["testi"].append(testi(app.screen)[-3000:])
            visto["posti"] = opzioni(app)
            await scegli(pilot, app, "partizione")
            await aspetta(pilot, lambda: isinstance(app.screen, guide.ChoiceModal), 30)
            visto["testi"].append(testi(app.screen)[-3000:])
            visto["partizioni"] = opzioni(app)
            if fai == "installa" and len(visto["partizioni"]) == 1:
                await scegli(pilot, app, next(iter(visto["partizioni"])))
                await aspetta(pilot, lambda: isinstance(app.screen, guide.ConfirmModal), 30)
                visto["testi"].append(testi(app.screen)[-3000:])
                app.screen.query_one("#yes").press()
                await aspetta(pilot, lambda: isinstance(app.screen, guide.ChoiceModal), 30)
                await scegli(pilot, app, "tieni")
                await aspetta(pilot, lambda: isinstance(app.screen, guide.TypeModal), 30)
                visto["testi"].append(testi(app.screen)[-1500:])
                app.screen.query_one("#typed").value = dev.rsplit("/", 1)[-1]
                app.screen.query_one("#yes").press()
                visto["lanciata"] = await aspetta(pilot, hana.running, 60)
                visto["testi"].append(testi(app.screen)[-1500:])
        print("GUIDA " + json.dumps(visto, ensure_ascii=False), flush=True)
        if visto["lanciata"]:
            await asyncio.sleep(7200)

asyncio.run(giro())
