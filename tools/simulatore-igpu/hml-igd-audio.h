/*
 * hml-igd-audio.h: quello che il codec HDMI finto (hml-hda.c) chiede alla finta grafica (hml-igd.c, opzione audio=on).
 * Sui PC Intel veri il codec HDMI/DisplayPort sta sul collegamento HDA del chipset, ma presenza del monitor e ELD
 * (la descrizione del monitor) gliele dà la parte schermo della grafica, con i registri AUD_* (AUD_PIN_ELD_CP_VLD,
 * AUD_EDID_DATA, AUD_DIP_ELD_CTRL) che scrive il driver grafico. Licenza: GPL-2.0-or-later, come QEMU.
 */
#ifndef HML_IGD_AUDIO_H
#define HML_IGD_AUDIO_H

#define HML_ELD_BYTES 84                  /* buffer ELD della grafica: 21 parole da 32 bit, come dice i915 */

typedef struct HmlAudioSink {
    int trans;                            /* transcoder che usa l'uscita (0 = A), -1 nessuno */
    bool present;                         /* AUDIO_OUTPUT_ENABLE del transcoder: per il codec «monitor presente» */
    bool eld_valid;                       /* AUDIO_ELD_VALID del transcoder */
    bool audible;                         /* il monitor sentirebbe il suono (segnale video coerente e audio acceso) */
    uint8_t eld[HML_ELD_BYTES];
    char why[256];                        /* perché sì o perché no, per il registro */
} HmlAudioSink;

/* port: 1 = B, 2 = C, 3 = D (piedini 0x05, 0x06, 0x07 del codec); dev: -1 = il transcoder che usa l'uscita,
 * 0..2 = il transcoder dev (DisplayPort 1.2 acceso nel codec: una voce per pipe). Falso se non c'è una grafica con
 * audio=on: il codec allora non vede nessun monitor. */
bool hml_igd_audio_sink(int port, int dev, HmlAudioSink *out);
/* power well 2 della grafica (Gen9: il codec HDMI risponde solo con questo acceso) */
bool hml_igd_audio_power(void);
/* chiamata quando il driver grafico cambia presenza o ELD (per le risposte non richieste del codec) */
void hml_igd_audio_listen(void (*changed)(void *opaque), void *opaque);

#endif
