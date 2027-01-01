# Metal sulla GTX 1660: che cosa fare davanti al PC

**Questo foglio si usa solo quando le 4 fasi dello schermo sono riuscite** (foglio «PER CHI STA AL PC»). Se una non è
riuscita, fermati lì: questo non serve ancora.

Fin qui la scheda ha solo acceso lo schermo. Adesso deve lavorare: prima da sola (fasi 5 e 6), poi con **Metal**, per i
singoli programmi (fase 7). La Scrivania resta disegnata dal processore: è giusto così. Può andare male: il macOS 27
normale non cambia, e si torna indietro sempre.

Servono la **chiavetta nuova, quella con Metal**, e lo stesso disco di macOS 27. Cavi, BIOS e monitor restano come nelle 4
fasi. Valgono le stesse regole: **Windows e l'altro macOS staccati**, telefono vicino, niente Internet. Una prova alla volta: se
stai provando altro sulla RX 570, prima finisci.

La prima volta con la chiavetta nuova: F9, «Prova della scheda NVIDIA con macOS 27», scrivi **1**. Le fasi da 1 a 4 devono
essere «riuscita».

## Fasi 5 e 6: la scheda lavora da sola

Circa 20 minuti l'una. Si fanno come le altre:

1. Chiavetta, F9, stessa voce, **3**, poi **PREPARA**. Aspetta «Pronta», scrivi 0, spegni, togli la chiavetta.
2. Accendi dal disco di macOS 27 e segna l'ora. Entra con la password.
3. Arrivato alla Scrivania **aspetta 5 minuti** senza fare niente: la prova parte da sola e non si vede. Guarda solo se
   l'immagine cambia o si blocca.
4. Spegni dal menu Apple. Dopo 20 minuti il PC si riavvia comunque da solo.
5. Accendi ancora una volta macOS 27 (è quello normale), aspetta un minuto alla Scrivania e spegni dal menu Apple.
6. Chiavetta, F9, stessa voce, **4**, e rispondi alle domande.

La fase 6 fa fare apposta un errore alla scheda, per vedere se si riprende: «Xid 31» nel riassunto è previsto.
Se il PC si blocca durante la prova: aspetta che si riavvii da solo, leggi i registri, e **fermati**: manda il riassunto
prima di ripetere.

## Fase 7: Metal

Hai **45 minuti** da quando accendi, poi il PC si riavvia da solo. Bastano, se leggi tutto prima.

1. Chiavetta, F9, stessa voce, **3**, poi **PREPARA**. Scrivi 0, spegni, togli la chiavetta.
2. Accendi dal disco di macOS 27. **Segna l'ora.** Entra con la password.
3. Alla Scrivania aspetta un minuto, poi **rimetti la chiavetta**. Compare il disco **HML-PROVA** (sulla Scrivania, o nel
   Finder a sinistra). Se macOS dice che un disco non è leggibile, premi **Ignora**: sono le altre parti della chiavetta. Non
   scegliere mai «Inizializza».
4. Apri HML-PROVA e fai **due clic su PROVA-METAL.command**. Si apre il Terminale e chiede la password di macOS: scrivila
   (non si vede niente) e premi Invio.
5. Aspetta circa 5 minuti senza toccare niente. Ogni riga è una prova: `PASS` va bene, `FAIL` no. A un certo punto si apre
   per 10 secondi **una finestra con un triangolo che gira**: guarda se è intero e con i colori giusti, e se puoi fai un video.
6. Quando dice **FINITO**, foto dello schermo intero. Trascina HML-PROVA nel Cestino e togli la chiavetta.
7. Spegni dal **menu Apple**. Poi i punti 5 e 6 di prima: una partenza normale, e la voce **4** della chiavetta.

Se con i due clic non succede niente, apri il Terminale (tasto Windows e Spazio, scrivi `Terminal`, Invio) e scrivi, una
riga alla volta:

```
sh /Volumes/HML-PROVA/PROVA-METAL.command
```

| Che cosa vedi | Che cosa fai |
|---|---|
| HML-PROVA non compare in 2 minuti | Togli e rimetti la chiavetta in un'altra presa, una volta sola. Se non basta, foto, e spegni dal menu Apple |
| «FERMATI», in qualunque punto | Foto, e spegni dal menu Apple. Non riprovare da solo |
| Lo schermo si blocca, o diventa nero | Foto. Non toccare niente fino a **50 minuti** da quando hai acceso: si riavvia da solo |
| Dopo 50 minuti è ancora bloccato | Una volta il tasto di **reset**, come nell'altro foglio |
| Il PC si riavvia da solo | Lascia partire macOS normale, poi la voce 4 della chiavetta: dice in quale prova si è fermato |

I risultati sono già sulla chiavetta. Manda solo **riassunto.txt** (HML-PROVA, cartella Registri), la foto e il video. I file
`metal-….txt` interi e la cartella «privati» hanno dati del PC: solo a chi ti aiuta, mai in gruppi o siti.

## Se qualcuno ti aiuta a distanza

Serve la rete su macOS 27 (per esempio il telefono in tethering USB, se funziona); se non c'è, si fa tutto come sopra. Chi aiuta entra
nel Terminale con il sistema «Aiuto a distanza», e può scrivere lui la riga del comando. La **password la scrivi
sempre tu**, nella tua finestra. Quando il PC si riavvia il collegamento cade. La chiavetta (voci 3, 4 e 5) la usi comunque tu.

## Tornare indietro

- La fase 7 vale **una partenza**. Dopo, i file di Metal restano nel disco ma il macOS normale non li usa.
- Per toglierli: chiavetta, F9, stessa voce, **5**, scrivi **TOGLI**, poi **S** quando chiede dei file di Metal. Funziona anche se
  macOS si era bloccato mentre li metteva: se dice che macOS non è stato spento bene, avvialo, spegnilo dal menu Apple e riprova.
- Da macOS si può anche con due clic su **TOGLI-METAL.command**.
- Alla fine di tutto: cavi, RX 570 e BIOS com'erano, come nell'altro foglio.
