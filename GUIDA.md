# Guida d'uso · Guida Monitor

<sub><b>Italiano</b> · <a href="GUIDE.md">English</a> · <a href="README.md">← torna al README</a></sub>

- [1. Come si collega](#1-come-si-collega)
- [2. La schermata principale](#2-la-schermata-principale)
- [3. Leggere i numeri: RMS, pance, voto](#3-leggere-i-numeri-rms-pance-voto)
- [4. Gli avvisi a voce](#4-gli-avvisi-a-voce)
- [5. Avviso condensa](#5-avviso-condensa)
- [6. Oggetto e meridian flip](#6-oggetto-e-meridian-flip)
- [7. Pulsanti della barra in alto](#7-pulsanti-della-barra-in-alto)
- [8. Il report di fine notte](#8-il-report-di-fine-notte)
- [9. Impostazioni](#9-impostazioni)
- [10. File creati dal programma](#10-file-creati-dal-programma)
- [11. Simulatore e report dai log ASIAIR](#11-simulatore-e-report-dai-log-asiair)
- [Problemi comuni](#problemi-comuni)
- [Domande frequenti](#domande-frequenti)

---

## 1. Come si collega

Guida Monitor ascolta i messaggi che l'ASIAIR manda all'app sul telefono, sulla rete locale:

- **porta 4400**: la guida (frame, correzioni, dither, calibrazione, stella persa);
- **porta 4700**: la camera e l'Autorun (pose, autofocus, meridian flip, temperature).

Il programma **legge soltanto**: non manda comandi all'ASIAIR, non tocca la montatura e non cambia nulla nell'app. Puoi usare l'app ASIAIR sul telefono nello stesso momento.

PC e ASIAIR devono stare sulla stessa rete:

- **Wi-Fi dell'ASIAIR** (modalità punto di accesso): l'IP è di solito `10.0.0.1`;
- **rete di casa** (modalità stazione): l'IP lo trovi nell'app ASIAIR, nelle impostazioni Wi-Fi, oppure nel router.

In alto a sinistra i due pallini **Guida** e **Camera** diventano verdi quando le due connessioni sono attive. Se la rete cade, il programma si ricollega da solo.

## 2. La schermata principale

| Riquadro | Cosa mostra |
|---|---|
| **Indicatore RMS** | RMS totale degli ultimi 50 frame di guida. L'arco cambia colore man mano che ci si avvicina alla soglia. Sotto: stato della guida (in guida, dither, assestamento, autofocus, flip, calibrazione, ferma). |
| **RA / DEC / Soglia** | RMS separati di ascensione retta e declinazione, e la soglia di avviso impostata. |
| **Guida in diretta** | Grafico RA (blu) e DEC (rosa) in secondi d'arco, con le correzioni inviate alla montatura (barre) e i dither (linee viola). Finestra di 2, 5, 15 o 30 minuti. La scala si adatta da sola. |
| **Montatura** | Modello 3D che segue il puntamento: lato del pilastro, angolo orario, declinazione, altezza e azimut. Sopra il tubo compaiono le correzioni in diretta (es. `← W 48ms ↑ N 22ms`). Si può girare trascinandolo. |
| **Oggetto** | Ricerca dell'oggetto e informazioni su meridiano, flip e altezza (vedi [§6](#6-oggetto-e-meridian-flip)). |
| **Immagine** | Immagine di riferimento dell'oggetto (DSS2 a colori, da internet) con il riquadro del campo della tua camera. |
| **Cronologia** | Tutti gli eventi della serata: dither, autofocus, flip, avvisi, stella persa, calibrazioni. |
| **ASIAIR e camera** | Segnale Wi-Fi, potenza del raffreddamento, temperatura del computer ASIAIR e del sensore, avanzamento della posa. |

## 3. Leggere i numeri: RMS, pance, voto

**RMS** è la deviazione standard degli scostamenti della stella guida, in secondi d'arco: più è basso, più la guida è precisa. Il programma lo calcola sugli **ultimi 50 frame**, come l'app ASIAIR, e **esclude** i frame durante dither, assestamento, autofocus, flip e calibrazione, che non rappresentano la guida normale.

Come regola pratica, la guida va bene finché l'RMS totale resta **sotto circa metà della scala di ripresa**, cioè della scala in secondi d'arco per pixel della camera principale. La scala la vedi nelle impostazioni, sotto "Camera e focale".

**Pance in DEC.** Sono derive lente della declinazione: la stella si sposta piano da una parte per decine di secondi e poi rientra. Nell'RMS si notano poco, ma nelle pose lunghe allungano le stelle. Il programma calcola la **media della DEC su 30 secondi** e segna una pancia quando supera **±0,5"**. Di solito dipendono dal gioco meccanico in declinazione, e spesso migliorano sbilanciando leggermente la montatura in DEC.

**Voto della guida** nel report, in base all'RMS totale della notte:

| Voto | RMS totale |
|---|---|
| Ottima | sotto 0,70" |
| Buona | sotto 1,00" |
| Discreta | sotto la tua soglia |
| Da migliorare | sopra la tua soglia |

## 4. Gli avvisi a voce

| Avviso | Quando |
|---|---|
| *"Attenzione, guida a 1,4"* | L'RMS resta sopra soglia per il tempo di conferma (predefinito 20 s). Si ripete ogni 60 s finché non rientra, poi *"Guida rientrata nella norma"*. |
| *"Stella guida persa da N secondi"* (sirena) | La stella non torna entro il tempo impostato. Prima di un autofocus l'attesa si allunga da sola, perché lì la stella sparisce per qualche istante. |
| *"La guida è ferma da N minuti"* | Nessun frame di guida da più minuti di quelli impostati (non durante calibrazione, autofocus o flip). |
| *"Meridian flip tra N minuti"* / *"È ora del meridian flip"* | Calcolati dall'oggetto cercato e dalle impostazioni del flip. |
| *"Flip completato, monitoraggio ripreso"* | Quando la guida riparte dall'altro lato. |
| *"Messa a fuoco automatica in corso, avvisi sospesi"* | All'inizio e alla fine di ogni autofocus. |
| *"Calibrazione fallita"* | Se la calibrazione dell'ASIAIR non riesce. Dopo una calibrazione riuscita il programma stima anche il **gioco in declinazione**. |
| *"La stella guida si sta indebolendo, controlla la condensa"* | Vedi [§5](#5-avviso-condensa). |

**Avvisi sospesi automaticamente** durante: dither e assestamento, autofocus, meridian flip, calibrazione e il minuto successivo a ogni ripartenza. Così di notte non ti sveglia per niente.

Il pulsante **Pausa** sospende tutti gli avvisi finché non lo ripremi.

## 5. Avviso condensa

Quando sull'obiettivo si forma condensa, la stella guida perde luminosità in modo lento e costante. Il programma:

1. registra la luminosità della stella guida nei **primi 10 minuti** di ogni tratto di guida (questo è il 100%);
2. ogni **15 minuti** confronta la luminosità recente con quella iniziale;
3. se per **due controlli di fila** è sotto il **70%**, ti avvisa.

Soglia e intervallo si cambiano in **Impostazioni → Avviso condensa**, dove puoi anche spegnerlo. Anche nuvole sottili o foschia fanno calare la luminosità: l'avviso dice di *controllare*, la conferma la dà un'occhiata all'obiettivo o all'ultimo frame.

## 6. Oggetto e meridian flip

Scrivi l'oggetto che stai fotografando nel riquadro **Oggetto**: un nome (M33, NGC 7000, IC 1396, Bolla…) oppure le coordinate nel formato `01 33 50.9 +30 39 36`. La ricerca per nome usa internet; le coordinate funzionano anche senza. Il programma calcola:

- l'ora del **passaggio al meridiano** e quanto manca al **flip** (meridiano + i minuti impostati);
- l'**altezza** attuale e le ore in cui l'oggetto resta sopra l'**altezza minima**;
- l'**immagine di riferimento** con il campo della tua camera.

Il pulsante **Meridian Flip** nella barra in alto serve se fai il flip a mano: sospende gli avvisi finché la guida non riparte. Con l'Autorun il programma riconosce il flip da solo.

## 7. Pulsanti della barra in alto

| Pulsante | Cosa fa |
|---|---|
| **Meridian Flip** | Modalità flip manuale: avvisi sospesi fino alla ripartenza della guida. |
| **Pausa** | Sospende o riprende tutti gli avvisi. |
| **Nuova versione** | Compare solo se su GitHub c'è una versione più nuova: apre la pagina di download. |
| **Termina sessione** | Ferma il monitoraggio, crea il report della notte, lo apre nel browser e chiude il programma. |
| 📊 **Report** | Crea il report fino a questo momento, senza fermare nulla. |
| 🌙 **Notte rossa** | Tutta l'interfaccia in rosso, per non perdere l'adattamento al buio. |
| ⚙ **Impostazioni** | Vedi [§9](#9-impostazioni). |

**Chiudere la finestra con la X non ferma il programma**: resta nell'area di notifica, accanto all'orologio, e gli avvisi a voce continuano. Clicca l'icona per riaprire la finestra; con il tasto destro trovi anche **Termina sessione e crea il report**. Se non vedi l'icona, premi la freccia `^` vicino all'orologio.

## 8. Il report di fine notte

Il report è una pagina HTML salvata in `sessioni\`, che si apre con qualsiasi browser e si può condividere. Contiene:

- **riepilogo**: voto, RMS totale/RA/DEC, percentuale di tempo sopra soglia, numero di pance, dither e frame;
- **la notte**: grafico dell'RMS di tutta la sessione con i periodi sopra soglia in rosso, la media DEC su 30 s con le pance, i dither, gli autofocus e le pause;
- **luminosità della stella guida**, con la linea della soglia condensa e il punto in cui è scattato l'avviso;
- **la montatura durante la notte**: riproduzione animata con velocità ×600, ×1800, ×5400. Cliccando sul grafico salti a quell'ora;
- **tratti di guida**: ogni tratto tra un'interruzione e l'altra, con durata, lato e RMS;
- **eventi** e **pance in DEC**, con orario: sono i sub da controllare;
- **confronto con le altre serate**, per capire se una modifica a bilanciamento o montatura ha davvero migliorato qualcosa.

## 9. Impostazioni

| Voce | Predefinito | Note |
|---|---|---|
| Lingua | Italiano | Italiano o inglese: interfaccia, avvisi vocali e report. |
| Avvisami sopra | 1,00" | Unica soglia di avviso, sull'RMS totale. |
| Voce / Volume | attiva / 100% | **Prova la voce** dice anche quale motore vocale è in uso. |
| Avviso condensa | attivo, 70%, 15 min | Vedi [§5](#5-avviso-condensa). |
| Camera e focale | ASI585MC, 700 mm | 12 camere ZWO già pronte o "Altra camera". Usa la **focale effettiva**, con riduttore o spianatore. |
| Montatura / Tubo | Sky-Watcher / rifrattore | Solo per il disegno 3D. |
| **Avanzate** → Conferma | 20 s | Tempo sopra soglia prima di avvisare. |
| Ripeti | 60 s | Ogni quanto ripetere l'avviso. |
| Flip dopo meridiano | 5 min | Come impostato nell'Autorun dell'ASIAIR. |
| Avviso flip | 5 min prima | |
| Altezza minima | 30° | Per le ore utili dell'oggetto. |
| Guida ferma: avviso | 5 min | |
| Stella persa: avviso dopo | 30 s | |
| Latitudine / Longitudine / IP | | Gli stessi della configurazione guidata. |

## 10. File creati dal programma

Tutto resta sul tuo PC, nella cartella del programma:

| File | Contenuto |
|---|---|
| `impostazioni.json` | Le tue impostazioni (IP, posizione, soglie…). |
| `sessioni\sessione_AAAAMMGG_HHMMSS.csv` | Ogni frame di guida della serata, separato da `;`. |
| `sessioni\report_AAAAMMGG_HHMMSS.html` | Il report della serata. |
| `sessioni\riassunti.json` | Un riassunto per ogni notte, usato per il confronto tra serate. |
| `eventi_4700.txt` | Eventi della camera non ancora riconosciuti, utili per migliorare il programma. |

Nessun dato viene inviato da nessuna parte. Le uniche richieste a internet sono l'immagine di riferimento (servizio hips2fits del CDS di Strasburgo), la ricerca dei nomi degli oggetti (servizio Sesame del CDS) e il controllo aggiornamenti su GitHub.

## 11. Simulatore e report dai log ASIAIR

**Simulatore.** Doppio clic su `Prova con il simulatore.bat` (oppure `GuidaMonitor.exe --sim`, o dal codice doppio clic su `simulatore.py`) avvia un ASIAIR finto sul PC, con guida, dither, autofocus e qualche deriva in DEC. Utile per provare il programma di giorno o per vedere le impostazioni senza telescopio.

**Report dai log ASIAIR.** Se una notte il programma non era acceso, puoi creare il report dal log di guida dell'ASIAIR (`PHD2_GuideLog_*.txt`, che si scarica dall'app):

```bat
python log_report.py PHD2_GuideLog_2026-12-01_183600.txt "Bolla (NGC 7635)"
```

> [!TIP]
> L'ASIAIR salva il log completo solo se chiudi l'Autorun normalmente. Se stacchi la corrente, l'ultima parte della notte può mancare.

## Problemi comuni

<details>
<summary><b>Windows dice "PC protetto da Windows" e non lo apre</b></summary>

È SmartScreen: il programma non è firmato digitalmente. Clicca **Ulteriori informazioni** e poi **Esegui comunque**. Succede solo la prima volta.
</details>

<details>
<summary><b>I pallini Guida e Camera restano rossi</b></summary>

- Controlla l'IP in **Impostazioni** o con **Rifai la configurazione guidata → Prova la connessione**.
- PC e ASIAIR devono stare sulla stessa rete. Se il PC è collegato a un'altra rete (per esempio quella di casa mentre l'ASIAIR è in modalità punto di accesso), non si vedono.
- La prima volta Windows può chiedere il permesso del **firewall**: consenti l'accesso alle reti private.
- L'ASIAIR deve essere acceso e l'app ASIAIR deve aver completato l'avvio.
</details>

<details>
<summary><b>Sento solo dei bip, nessuna voce</b></summary>

Premi **Impostazioni → Prova la voce** e guarda la riga in cronologia:

- *"voce di Windows attiva"*: controlla il volume del PC e il cursore **Volume** nelle impostazioni;
- *"libreria mancante"*: succede solo compilando dal codice senza `pywin32`. Esegui `python -m pip install -r requirements.txt` e ricompila con `build.bat`.

Gli avvisi usano la voce di Windows della lingua del programma. Se manca (per esempio il programma in inglese su un Windows italiano), la cronologia lo segnala: aggiungila da **Impostazioni di Windows → Ora e lingua → Voce → Aggiungi voci**.
</details>

<details>
<summary><b>L'immagine di riferimento non compare o la ricerca per nome non trova l'oggetto</b></summary>

Entrambe servono internet: con le coordinate (es. `01 33 50.9 +30 39 36`) la ricerca funziona anche senza. Se il PC è collegato al solo Wi-Fi dell'ASIAIR, internet non c'è: il resto del programma funziona lo stesso.
</details>

<details>
<summary><b>Il meridian flip è annunciato all'ora sbagliata</b></summary>

Controlla latitudine e longitudine (est e nord positivi) e che **Flip dopo meridiano** corrisponda a quanto impostato nell'Autorun dell'ASIAIR. Controlla anche che l'oggetto cercato sia quello che stai fotografando.
</details>

<details>
<summary><b>Ricevo l'avviso condensa ma l'obiettivo è pulito</b></summary>

Velature, foschia o un oggetto che scende verso l'orizzonte fanno calare la luminosità della stella guida. Abbassa la soglia (es. 60%) o allunga l'intervallo in **Impostazioni → Avviso condensa**.
</details>

## Domande frequenti

**Funziona con l'ASIAIR Plus, Mini o Pro?**
Dovrebbe: usano lo stesso sistema di comunicazione. Finora però è stato provato solo con ASIAIR integrato in una camera Air. Se lo provi, fammi sapere com'è andata.

**Rallenta l'ASIAIR o le riprese?**
No. Legge solo i messaggi che l'ASIAIR manda già all'app e non scarica immagini dall'ASIAIR, così il Wi-Fi resta libero.

**Posso usare l'app ASIAIR sul telefono nello stesso momento?**
Sì.

**Funziona con PHD2 su PC, NINA o altri programmi?**
No, solo con l'ASIAIR.

**Su Mac o Linux?**
Per ora solo Windows. Il codice è in Python e la parte principale funzionerebbe anche altrove, ma voce, finestra ed exe sono pensati per Windows.

**I dati restano sul mio PC?**
Sì, tutti. Vedi [§10](#10-file-creati-dal-programma).

**Come aggiorno?**
Quando esce una nuova versione compare il pulsante verde **Nuova versione** in alto. Scarica lo zip e sostituisci l'exe: `impostazioni.json` e `sessioni\` restano.
