"""Lingua di eventi, avvisi vocali e messaggi del programma.

Il codice scrive i testi in italiano; con la lingua inglese t() li traduce:
prima cerca la frase esatta, poi le frasi con numeri o nomi (REGOLE).
"""
import re

LINGUA = "it"          # "it" | "en": impostata da app.py all'avvio e quando cambi le impostazioni


def imposta(lingua):
    global LINGUA
    LINGUA = "en" if str(lingua).lower().startswith("en") else "it"


def en():
    return LINGUA == "en"


ESATTE = {
    # eventi della guida
    "Stella guida ritrovata": "Guide star found again",
    "Stella guida persa": "Guide star lost",
    "Dither": "Dither",
    "Assestamento completato": "Settling done",
    "Assestamento fallito": "Settling failed",
    "Calibrazione": "Calibration",
    "Calibrazione iniziata": "Calibration started",
    "Calibrazione completata": "Calibration complete",
    "Calibrazione fallita": "Calibration failed",
    "Attenzione, calibrazione fallita": "Warning, calibration failed",
    "Collegato alla guida ASIAIR": "Connected to ASIAIR guiding",
    "Autofocus in corso": "Autofocus running",
    "Messa a fuoco automatica in corso, avvisi sospesi": "Autofocus running, alerts paused",
    "Autofocus terminato": "Autofocus finished",
    "Fine messa a fuoco automatica": "Autofocus finished",
    "Messa a fuoco automatica non riuscita": "Autofocus failed",
    "Attenzione, la stella guida si sta indebolendo, controlla la condensa sull'obiettivo":
        "Warning, the guide star is getting fainter, check for dew on the objective",
    "E' ora del meridian flip": "It's time for the meridian flip",
    "Flip completato: monitoraggio ripreso": "Flip complete: monitoring resumed",
    "Flip completato, monitoraggio ripreso": "Flip complete, monitoring resumed",
    "Modalita' flip chiusa dopo 30 minuti": "Flip mode closed after 30 minutes",
    "Stella guida persa da troppo tempo": "Guide star lost for too long",
    "Guida ferma da troppo tempo": "Guiding stopped for too long",
    "Guida rientrata nella norma": "Guiding back to normal",
    "Monitoraggio in pausa": "Monitoring paused",
    "Monitoraggio ripreso": "Monitoring resumed",
    "Meridian flip manuale: avvisi sospesi": "Manual meridian flip: alerts paused",
    "Modalita' meridian flip, avvisi sospesi": "Meridian flip mode, alerts paused",
    "Modalita' flip chiusa a mano": "Flip mode closed manually",
    "Prova della voce. Guida a zero virgola cinque": "Voice test. Guiding at zero point five",
    "Prova voce: voce di Windows attiva": "Voice test: Windows voice active",
    "Impostazioni salvate": "Settings saved",
    # icona nell'area di notifica
    "Apri Guida Monitor": "Open Guida Monitor",
    "Termina sessione e crea il report": "End session and create the report",
    "Il monitoraggio e gli avvisi continuano. Clicca l'icona per riaprire la finestra.":
        "Monitoring and alerts continue. Click the icon to reopen the window.",
    # stati della guida (ASIAIR)
    "guida attiva": "guiding", "guida ferma": "guiding stopped", "calibrazione": "calibrating",
    "stella persa": "star lost", "solo esposizioni (guida non attiva)": "looping (not guiding)",
    "guida in pausa": "guiding paused", "stella selezionata": "star selected",
    # messaggi d'errore
    "Nome vuoto": "Empty name",
    "indirizzo non valido": "invalid address",
    "nessuna risposta (ASIAIR acceso? PC sulla stessa rete?)": "no answer (is the ASIAIR on? is the PC on the same network?)",
    "a quell'indirizzo non risponde un ASIAIR": "no ASIAIR answers at that address",
    "motore non avviato": "engine not started",
}

# (espressione italiana, traduzione inglese) — \1, \2... riportano numeri e nomi
REGOLE = [
    (r"Lato della montatura cambiato: (\w+) -> (\w+) \(flip\)", r"Mount side changed: \1 -> \2 (flip)"),
    (r"Calibrazione: dati insufficienti per il gioco DEC \((\d+) N, (\d+) S\)",
     r"Calibration: not enough data for DEC backlash (\1 N, \2 S)"),
    (r"Gioco DEC stimato: circa ([\d.]+) s \(([\d.]+) passi a vuoto, ritorno (\d+)%\) · (basso|medio|alto)",
     lambda m: f"Estimated DEC backlash: about {m[1]} s ({m[2]} lost steps, {m[3]}% return) · "
               + {"basso": "low", "medio": "medium", "alto": "high"}[m[4]]),
    (r"Gioco in declinazione circa (\d+),(\d) secondi", r"Declination backlash about \1 point \2 seconds"),
    (r"Stato guida: (.+)", lambda m: "Guiding state: " + t(m[1])),
    (r"Collegamento (guida|camera) tornato dopo (.+)",
     lambda m: f"{'Guiding' if m[1] == 'guida' else 'Camera'} connection back after {m[2]}"),
    (r"Collegamento (guida|camera) perso da oltre un minuto \(Wi-Fi\?\)",
     lambda m: f"{'Guiding' if m[1] == 'guida' else 'Camera'} connection lost for over a minute (Wi-Fi?)"),
    (r"Autofocus terminato \((.+?)\)(.*)", lambda m: f"Autofocus finished ({m[1]})" + t(m[2])),
    (r"Autofocus terminato · posizione (\d+), HFR ([\d.]+)", r"Autofocus finished · position \1, HFR \2"),
    (r" · posizione (\d+), HFR ([\d.]+)", r" · position \1, HFR \2"),
    (r"Errore interno: (.+)", r"Internal error: \1"),
    (r"Stella guida al (\d+)% della luminosita' iniziale da (\d+) minuti: (.*)",
     lambda m: f"Guide star at {m[1]}% of its starting brightness for {m[2]} minutes: possible dew"),
    (r"Voce non disponibile, solo segnali acustici: (.*)",
     lambda m: "Voice not available, beeps only: " + t(m[1])),
    (r"libreria mancante: (\S+) \(installa pywin32 e ricompila\)", r"missing library: \1 (install pywin32 and rebuild)"),
    (r"voce di Windows non disponibile: (.*)", r"Windows voice not available: \1"),
    (r"voce non riuscita: (.*)", r"voice failed: \1"),
    (r"Meridian flip tra (\d+) minuti", r"Meridian flip in \1 minutes"),
    (r"Attenzione, stella guida persa da (\d+) secondi", r"Warning, guide star lost for \1 seconds"),
    (r"Attenzione, la guida e' ferma da (\d+) minuti", r"Warning, guiding stopped for \1 minutes"),
    (r"Attenzione, guida a (\d+) virgola (\d+)(?:, problema in (declinazione|ascensione retta))?",
     lambda m: f"Warning, guiding at {m[1]} point {m[2]}"
               + ({"declinazione": ", problem in declination", "ascensione retta": ", problem in right ascension"}
                  .get(m[3], ""))),
    (r"Guida sopra soglia: ([\d.]+)\"", r'Guiding above threshold: \1"'),
    (r"Guida rientrata: ([\d.]+)\"", r'Guiding recovered: \1"'),
    (r"Oggetto: (.+)", r"Target: \1"),
    (r"Light sviluppato: (\d+) stelle(.*?)( - escluso dallo stack: (.*))?$",
     lambda m: f"Light processed: {m[1]} stars{m[2]}" + (f" - left out of the stack: {m[4]}" if m[3] else "")),
    (r"Report non creato: (.+)", r"Report not created: \1"),
    (r"Database non raggiungibile \((.+)\)\. Puoi scrivere le coordinate: (.+)",
     r"Database not reachable (\1). You can type coordinates: \2"),
    (r"'(.+)' non trovato", r"'\1' not found"),
    # report dai log ASIAIR (log_report.py)
    (r"Guida ferma (.+) \(flip / ripuntamento\)", r"Guiding stopped \1 (flip / re-pointing)"),
    (r"Guida ferma (.+) \(probabile autofocus\)", r"Guiding stopped \1 (probably autofocus)"),
    (r"Meridian flip: tubo da lato (\w+) a (\w+)", r"Meridian flip: tube from \1 side to \2"),
    (r"Guida avviata · lato (\w+) · angolo orario ([+-][\d.]+) h", r"Guiding started · \1 side · hour angle \2 h"),
    (r"Aggressivita' DEC cambiata: (\d+)% -> (\d+)%", r"DEC aggressiveness changed: \1% -> \2%"),
    # durate scritte da durata_txt()
    (r"^(\d+)h (\d+)m$", r"\1h \2m"),
]
_REGOLE = [(re.compile(a), b) for a, b in REGOLE]


def t(testo):
    """Traduce il testo nella lingua scelta (in italiano lo lascia com'e')."""
    if LINGUA != "en" or not testo:
        return testo
    if testo in ESATTE:
        return ESATTE[testo]
    for rx, sost in _REGOLE:
        m = rx.match(testo)
        if m:
            return rx.sub(sost, testo, count=1) if isinstance(sost, str) else sost(m) + testo[m.end():]
    return testo
