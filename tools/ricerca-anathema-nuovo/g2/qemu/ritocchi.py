"""G2: tre ritocchi di prova al QEMU di destinal/anthem-qemu (GPL-2.0-or-later), solo nella copia compilata nella prova.
  1. acpi-i2c accetta anche INT3442-INT3447 (controller I2C Intel LPSS in modo ACPI di Skylake e Kaby Lake, come
     l'I2C4 del Latitude 5285, INT3446), trattati come quelli Intel già presenti;
  2. per questi il «clock gate» a 0x800 è aperto all'accensione (come per Haswell: su Skylake non esiste);
  3. amd-gpio accetta anche hid=INT344B: un controller GPIO che si chiama come quello Intel del Sunrise Point-LP, per
     cui Anathema non ha driver. Il touchpad con gpio=N ha allora un GpioInt verso un controller senza driver, come
     sul Latitude: AnathemaI2CHID deve leggerlo a tempo (polled).
Uso: python3 ritocchi.py CARTELLA_DI_QEMU
"""
import sys

q = sys.argv[1]


def cambia(rel, vecchio, nuovo):
    p = q + "/" + rel
    t = open(p).read()
    if t.count(vecchio) != 1:
        sys.exit("%s: testo atteso non trovato (%d volte): %r" % (rel, t.count(vecchio), vecchio))
    open(p, "w").write(t.replace(vecchio, nuovo))
    print("ritocco:", rel)


cambia("hw/i2c/acpi_i2c.c", '!strcmp(s->hid, "INT3432") || !strcmp(s->hid, "INT3433")) {',
       '!strcmp(s->hid, "INT3432") || !strcmp(s->hid, "INT3433") ||\n               (!strncmp(s->hid, "INT344", 6) && strlen(s->hid) == 7 && s->hid[6] >= \'2\' && s->hid[6] <= \'7\')) {')
cambia("hw/i2c/acpi_i2c.c", 'return !s->intel || !strncmp(s->hid, "INT33C", 6);',
       'return !s->intel || !strncmp(s->hid, "INT33C", 6) || !strncmp(s->hid, "INT344", 6);')
cambia("hw/gpio/amd_gpio.c", 'strcmp(s->hid, "AMDI0031")) {', 'strcmp(s->hid, "AMDI0031") && strcmp(s->hid, "INT344B")) {')
