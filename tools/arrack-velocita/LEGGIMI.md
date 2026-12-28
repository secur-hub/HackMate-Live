# Wine 11.23 di Arrack più veloce su macOS Intel

`veloce.patch` si applica sopra le due patch di Arrack (`wine-11.23-darwin-msync`, `wine-11.23-display-lock`) e cambia solo quattro
pezzi: `ntdll.so`, `win32u.so`, `dnsapi.so`, `wineserver`. Ogni modifica ha un interruttore del compilatore. Il motore finale
(`nostro` in `prova-arrack-velocita.yml`) usa solo quelle con un guadagno misurato e ripetuto.

| Interruttore | Che cosa fa | Tenuta |
|---|---|---|
| `V_SEGNALI`, `V_PAUSA` | msync non chiede più al kernel di bloccare i segnali a ogni operazione: il segnale di sospensione si rimanda di pochi istanti | sì |
| `V_ATTESA` | prima di dormire su un oggetto si aspetta un attimo svegli, solo se di solito serve | sì |
| `V_UNO`, `V_ABB` | si svegliano solo i fili che possono prendere l'oggetto; la fine di un filo non tocca i mutex degli altri | sì |
| `V_CORSIA` | su macOS Intel ogni chiamata di sistema di Windows costa due chiamate al kernel in più (registro GS): eventi, semafori, mutex, attese già pronte e contatore preciso rispondono senza | sì |
| `V_SLEEP` | `Sleep` fino a 50 ms: macOS accorpa i risvegli di `nanosleep` e `Sleep(1)` durava da 2 a 6 ms | sì |
| `V_NOME` | `dnsapi` chiedeva alla rete il nome di questo Mac: 5 secondi in ogni programma che la carica, quando nessuno risponde | sì |
| `V_FONT` | i caratteri di macOS si leggono una volta per sessione, poi da `C:\windows\macfonts.dat`, se file e cartelle non sono cambiati | sì |

Provate e tolte (le varianti si trovano nel commit 9f7287f): attese brevi per i thread di Windows e in wineserver, priorità più alta
a wineserver, `-flto`: nessun guadagno chiaro, o qualche perdita. `-O3` con una seconda copia per processori AVX2 (parola `h` in
`wine-varianti.sh`) non aggiunge niente di chiaro e rallenta il testo disegnato in memoria (x 0,79): il motore finale resta `-O2`.
La PGO non è stata provata: nel profilo wineserver sta quasi sempre nel kernel, non nel suo codice.

Le modifiche sono scritte da noi e hanno la licenza di Wine (LGPL 2.1 o successiva); `darwin_msync.c` viene da Arrack (GPL 3.0).
Delle patch di wine-staging non si usa niente: quelle per la velocità (`gdiplus-Performance-Improvements`, `dsound-Fast_Mixer`,
`ntdll-APC_Performance`) toccano parti che queste misure non indicano come lente.

Misure ripetute nei run 52221119716 e 52230743814 (due Mac ciascuno) e, in macOS 27 nel simulatore, 52223605361 e 52234711564.

Limiti: `V_FONT` si accorge al prossimo avvio di wineserver di un carattere attivato o spento senza toccare le sue cartelle.
La velocità di DirectX non è misurata: i Mac di GitHub non hanno una scheda con Metal 3.

`misure.c` e `banco.py` misurano, `profilo.sh` e `avvio.sh` cercano dove va il tempo, `prova-msync.sh` è la prova dura di msync,
`m27/` porta le stesse misure in macOS 27 nel simulatore.
