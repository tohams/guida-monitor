> **macOS web edition** · [Install and use Guida Monitor on a Mac](MAC.md) · [Open local dashboard](http://127.0.0.1:8765/)
>
> This fork adds background monitoring and Mac voice alerts. The original Windows instructions follow below.

<p align="center">
  <img src="docs/img/banner.png" alt="Guida Monitor" width="100%">
</p>

<p align="center">
  <a href="../../releases/latest"><img src="https://img.shields.io/github/v/release/dariop96/guida-monitor?include_prereleases&label=versione&color=22d3ee" alt="Versione"></a>
  <img src="https://img.shields.io/badge/Windows-10%20%7C%2011-0078D6?logo=windows&logoColor=white" alt="Windows 10 | 11">
  <img src="https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white" alt="Python 3.12">
  <img src="https://img.shields.io/badge/stato-beta-ff5d8f" alt="Beta">
  <a href="LICENSE"><img src="https://img.shields.io/badge/licenza-MIT-8b7bff" alt="Licenza MIT"></a>
</p>

<p align="center">
  <b>Italiano</b> · <a href="README.en.md">English</a>
</p>

---

**Guida Monitor** è un programma per Windows che si collega all'**ASIAIR** via Wi-Fi e segue la guida in tempo reale durante le sessioni di astrofotografia. Ti avvisa a voce quando qualcosa va storto, si accorge della condensa sull'ottica, sa quando arriva il meridian flip e a fine notte crea un report con tutto quello che è successo.

L'ho scritto per capire cosa faceva davvero la mia montatura durante la notte. I numeri mi hanno mostrato che una guida che sembrava ottima aveva comunque delle derive lente in declinazione: da lì è nato il resto.

> [!NOTE]
> Questa è una **versione beta**. Funziona ed è usata tutte le notti, ma finora è stata provata su un solo setup. Se qualcosa non va, [apri una segnalazione](../../issues): mi aiuta molto.

## Indice

- [Funzioni](#funzioni)
- [Schermate](#schermate)
- [Download e installazione](#download-e-installazione)
- [Primo avvio](#primo-avvio)
- [Requisiti](#requisiti)
- [Compilare dal codice](#compilare-dal-codice)
- [Guida d'uso completa](GUIDA.md)
- [Domande frequenti](GUIDA.md#domande-frequenti)
- [Licenza](#licenza)

## Funzioni

### Guida in tempo reale
- **RMS totale, RA e DEC** sugli ultimi 50 frame, calcolati come nell'app ASIAIR, con un indicatore che cambia colore avvicinandosi alla soglia.
- **Grafico della guida** a 2, 5, 15 o 30 minuti, con le correzioni RA/DEC e i dither segnati.
- **Correzioni in diretta** sulla montatura 3D: direzione e durata degli impulsi (E/W, N/S).

### Avvisi a voce
- RMS sopra soglia, stella guida persa, guida ferma da troppo tempo, meridian flip in arrivo, possibile condensa.
- **Niente falsi allarmi**: gli avvisi vengono sospesi da soli durante dither, assestamento, autofocus, meridian flip e calibrazione.
- Soglia unica e facile: *"avvisami sopra 1,00"*, con un tempo di conferma per ignorare il singolo frame storto.

### Condensa
- Controlla la **luminosità della stella guida** e la confronta con quella dei primi minuti. Se cala in modo costante, ti dice di controllare l'ottica.
- Soglia e intervallo dei controlli regolabili, oppure spegnibile.

### Montatura e oggetto
- **Modello 3D** della montatura che segue il puntamento reale: lato del pilastro, angolo orario, declinazione, altezza e azimut.
- Montature **Sky-Watcher**, **Celestron**, **ZWO AM3/AM5** e cinque tipi di tubo: rifrattore, rifrattore piccolo, Newton, Schmidt-Cassegrain, Ritchey-Chrétien.
- **Ricerca oggetto** (M33, NGC 7000, coordinate…): passaggio al meridiano, tempo al flip, altezza e immagine di riferimento con il **campo della tua camera** disegnato sopra.

### Camera e ASIAIR
- Avanzamento della posa, temperatura del sensore, potenza del raffreddamento, temperatura dell'ASIAIR e segnale Wi-Fi.

### Report di fine notte
- Grafico dell'RMS di tutta la sessione, tempo sopra soglia e **voto della guida**.
- **Derive lente in DEC** ("pance") con orario e ampiezza: sai subito quali sub controllare.
- Grafico della **luminosità della stella guida**, per vedere quando è arrivata la condensa.
- **Riproduzione della notte** con la montatura animata e **confronto con le serate precedenti**.

### E poi
- **Modalità notte rossa** per non perdere l'adattamento al buio.
- **Italiano e inglese**: interfaccia, avvisi vocali e report.
- **Configurazione guidata** al primo avvio, con i passi che si possono saltare.
- **Simulatore** integrato per provarlo di giorno, senza telescopio.
- Avviso quando esce una **nuova versione** (non scarica né installa nulla da solo).

## Schermate

<p align="center">
  <img src="docs/img/principale.png" alt="Schermata principale" width="100%">
  <br><sub>Schermata principale: RMS, grafico della guida con una deriva in DEC, montatura 3D con le correzioni in diretta</sub>
</p>

<table>
  <tr>
    <td width="50%"><img src="docs/img/report.png" alt="Report di fine notte"><br><sub>Report di fine notte (sessione reale su M33, 5 ore)</sub></td>
    <td width="50%"><img src="docs/img/notte-rossa.png" alt="Modalità notte rossa"><br><sub>Modalità notte rossa</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/img/configurazione-telescopio.png" alt="Configurazione guidata"><br><sub>Configurazione guidata: ogni passo dopo la lingua si può saltare</sub></td>
    <td width="50%"><img src="docs/img/montature-tubi.png" alt="Montature e tubi"><br><sub>Montature e tubi disponibili per il modello 3D</sub></td>
  </tr>
</table>

## Download e installazione

1. Vai su **[Releases](../../releases)** e scarica `GuidaMonitor-<versione>.zip`.
2. Estrai lo zip in una cartella, per esempio `Documenti\GuidaMonitor`.
3. Avvia `GuidaMonitor.exe`.

Non serve installare Python né altro: tutto è dentro l'exe.

> [!IMPORTANT]
> **Avviso di Windows SmartScreen.** Al primo avvio Windows può mostrare *"PC protetto da Windows"*, perché il programma non è firmato digitalmente (un certificato costa diverse centinaia di euro l'anno). Clicca **Ulteriori informazioni** e poi **Esegui comunque**. Il codice è tutto qui, se vuoi controllarlo o compilarlo da te.

> [!TIP]
> Il programma crea accanto a sé il file `impostazioni.json` e la cartella `sessioni\` con i dati e i report di ogni notte. Mettilo quindi in una cartella dove puoi scrivere, non in `Programmi`.

## Primo avvio

Al primo avvio si apre una **configurazione guidata** in sei passi:

1. lingua (italiano o inglese) e benvenuto
2. montatura
3. telescopio
4. camera e focale
5. posizione (latitudine e longitudine)
6. indirizzo IP dell'ASIAIR, con un pulsante per provare la connessione

Ogni passo dopo il primo si può **saltare** e cambiare dopo. Puoi rifarla quando vuoi da **Impostazioni → Rifai la configurazione guidata**.

Vuoi solo dare un'occhiata? Fai doppio clic su **`Prova con il simulatore.bat`** (è nello zip insieme all'exe): parte con un ASIAIR simulato e dati di guida finti.

## Requisiti

| | |
|---|---|
| **Sistema** | Windows 10 o 11 (64 bit), con Microsoft Edge (già presente) |
| **ASIAIR** | ASIAIR o camera ZWO "Air" con ASIAIR integrato |
| **Rete** | PC e ASIAIR sulla stessa rete: Wi-Fi dell'ASIAIR o rete di casa |
| **Lingua** | Italiano o inglese: interfaccia, avvisi vocali e report |
| **Voce** | Sintesi vocale di Windows, nella lingua del programma |
| **Internet** | Facoltativo: per cercare gli oggetti per nome, l'immagine di riferimento e il controllo aggiornamenti |

**Provato con:** ASI585MC Air (ASIAIR integrato) · Sky-Watcher HEQ5 Pro · Askar 103APO · guida OAG con ASI220MM Air. Se lo provi su un altro setup, fammi sapere com'è andata nelle [segnalazioni](https://github.com/dariop96/guida-monitor/issues) o nelle [discussioni](https://github.com/dariop96/guida-monitor/discussions).

## Compilare dal codice

```bat
git clone https://github.com/dariop96/guida-monitor.git
cd guida-monitor
python -m pip install -r requirements.txt
python app.py --sim        & rem prova con il simulatore (oppure doppio clic su simulatore.py)
build.bat                  & rem crea dist\GuidaMonitor.exe
```

`build.bat` controlla prima che ci siano tutte le librerie e, se ne manca qualcuna, ti dice quale.

## Come funziona

Guida Monitor **legge** gli stessi messaggi che l'ASIAIR invia all'app sul telefono (porte 4400 e 4700 della rete locale). Non modifica il firmware, non tocca l'app ASIAIR e non comanda la montatura: si limita ad ascoltare e a fare i conti. L'interfaccia è una pagina web locale, aperta in una finestra di Edge, servita dal programma stesso su `127.0.0.1`.

## Contribuire

Segnalazioni, idee e richieste sono benvenute nelle [Issues](../../issues). Se ti capita un problema, allega se puoi il file `sessioni\sessione_*.csv` della notte e la riga della cronologia che ti sembra strana.

## Licenza

Distribuito con licenza **MIT**: vedi il file [LICENSE](LICENSE).

Progetto indipendente e non ufficiale, **non affiliato a ZWO**. ASIAIR è un marchio dei rispettivi proprietari. Il programma è fornito così com'è, senza garanzie: usalo a tuo rischio.

<p align="center"><sub>Sviluppato in Python da <b>Dario Pastore</b></sub></p>
