// Lingua dell'interfaccia. Il codice scrive in italiano; in inglese:
//  - T('testo')     traduce una frase fissa
//  - L(it, en)      sceglie tra due versioni (frasi con numeri o nomi)
//  - traduciDom()   traduce le scritte fisse della pagina, anche quelle aggiunte dopo
let LANG = 'it';
const T = s => LANG === 'en' && Object.prototype.hasOwnProperty.call(EN, s) ? EN[s] : s;
const L = (it, en) => LANG === 'en' ? en : it;
const tr = s => T(s);   // stesso di T, per le funzioni che usano T o L come nomi di variabili locali
const LOCALE = () => LANG === 'en' ? 'en-GB' : 'it-IT';

const EN = {
  // barra in alto e stato
  'Guida': 'Guiding', 'Camera': 'Camera', 'Meridian Flip': 'Meridian Flip', 'Pausa': 'Pause', 'Riprendi': 'Resume',
  'Flip in corso…': 'Flip in progress…', 'Termina sessione': 'End session',
  'Sospende gli avvisi durante il flip manuale e riprende da solo': 'Pauses alerts during a manual flip and resumes by itself',
  'Crea il report della serata e chiude il programma': "Creates tonight's report and closes the program",
  'Report della serata': "Tonight's report", 'Modalità notte rossa': 'Red night mode', 'Impostazioni': 'Settings',
  'Apri la pagina di download su GitHub': 'Open the download page on GitHub',
  'RMS totale': 'Total RMS', 'In attesa': 'Waiting', "Collegamento all'ASIAIR…": 'Connecting to the ASIAIR…',
  'Soglia avviso': 'Alert threshold',
  'In guida': 'Guiding', 'Assestamento': 'Settling', 'In pausa': 'Paused', 'Meridian flip': 'Meridian flip',
  'Autofocus': 'Autofocus', 'Stella guida persa': 'Guide star lost', 'Calibrazione': 'Calibrating', 'Guida ferma': 'Guiding stopped',
  'Non collegato': 'Not connected', 'Guida attiva': 'Guiding active', 'Stella persa': 'Star lost', 'Solo esposizioni': 'Looping',
  'Stella selezionata': 'Star selected', 'Sopra soglia': 'Above threshold', 'Sopra soglia, verifico…': 'Above threshold, checking…',
  'Raccolgo i primi frame…': 'Collecting the first frames…',
  'Monitoraggio fermo: premi Riprendi quando hai sistemato': 'Monitoring paused: press Resume when you are done',
  'Lato cambiato · guida ripartita, controllo la stabilità…': 'Side changed · guiding restarted, checking stability…',
  'Lato cambiato · aspetto che la guida riparta': 'Side changed · waiting for guiding to restart',
  'Controlla nuvole, rugiada o ostacoli': 'Check for clouds, dew or obstacles',
  'La guida si sta calibrando': 'Guiding is calibrating',
  // grafico
  'Guida in diretta': 'Live guiding', 'correzioni RA': 'RA corrections', 'correzioni DEC': 'DEC corrections', 'dither': 'dither',
  'Nessun frame di guida in questo intervallo': 'No guide frames in this interval', 'scala': 'scale',
  // cronologia e camera
  'Cronologia': 'History', 'ASIAIR e camera': 'ASIAIR and camera', 'Cooler': 'Cooler',
  'Temp. computer ASIAIR': 'ASIAIR computer temp.', 'Sensore': 'Sensor', 'Posa in corso · stack': 'Current exposure · stack',
  'Luna': 'Moon', 'tramontata': 'set',
  // montatura
  'Montatura': 'Mount', 'Lato': 'Pier side', 'Angolo orario': 'Hour angle', 'Declinazione': 'Declination',
  'Altezza / Azimut': 'Altitude / Azimuth', 'Ovest (tubo a ovest)': 'West (tube to the west)', 'Est (tubo a est)': 'East (tube to the east)',
  '● Puntamento in corso': '● Slewing', '● Inseguimento siderale': '● Sidereal tracking',
  // oggetto
  'Oggetto': 'Target', 'Cerca': 'Search', 'M33, Bolla, NGC 7000, IC 1396… o coordinate': 'M33, Bubble, NGC 7000, IC 1396… or coordinates',
  'Usa dove punta ora il telescopio': 'Use where the telescope is pointing now',
  "Scrivi l'oggetto che stai fotografando: calcolo meridiano, flip e altezza.": "Type the target you're imaging: I'll work out meridian, flip and altitude.",
  'Posizione del telescopio non disponibile': 'Telescope position not available', 'Posizione attuale': 'Current position', 'coordinate': 'coordinates', 'telescopio': 'telescope',
  'Altezza ora': 'Altitude now', 'Al meridiano': 'At meridian', 'mai': 'never', 'Flip': 'Flip', 'Ora!': 'Now!',
  'in corso: avvisi sospesi fino alla ripartenza della guida': 'in progress: alerts paused until guiding restarts',
  'Flip fatto o non necessario': 'Flip done or not needed',
  // immagine
  'Immagine': 'Image', 'Riferimento': 'Reference', 'Campo della camera': 'Camera field',
  "In attesa della prima immagine dall'ASIAIR…": 'Waiting for the first image from the ASIAIR…',
  "Cerca un oggetto per vedere l'immagine di riferimento": 'Search for a target to see the reference image',
  'Nessun light ancora': 'No light frames yet', 'Carico…': 'Loading…',
  'Immagine di riferimento non disponibile (serve internet)': 'Reference image not available (internet needed)',
  'Immagine non disponibile': 'Image not available',
  // finestre
  'Terminare la sessione?': 'End the session?',
  'Il monitoraggio si ferma, viene salvato il report della serata e si apre nel browser. Il programma poi si chiude.':
    "Monitoring stops, tonight's report is saved and opens in the browser. Then the program closes.",
  'Annulla': 'Cancel', 'Termina': 'End', 'Creo il report…': 'Creating the report…',
  'Programma chiuso o non raggiungibile': 'Program closed or not reachable', 'Riavvia Guida Monitor': 'Restart Guida Monitor',
  // impostazioni
  'Un solo valore decide quando vieni avvisato.': 'A single value decides when you get alerted.',
  'Primo avvio': 'First start',
  "Inserisci l'IP dell'ASIAIR e la tua latitudine e longitudine (in Avanzate), poi Salva.": 'Enter the ASIAIR IP address and your latitude and longitude (in Advanced), then Save.', 'Avvisami sopra': 'Alert me above',
  "RMS totale sugli ultimi 50 frame di guida, come nell'app ASIAIR.": 'Total RMS over the last 50 guide frames, as in the ASIAIR app.',
  'Voce': 'Voice', 'Avvisi parlati e segnali acustici': 'Spoken alerts and beeps', 'Volume': 'Volume', '▶ Prova la voce': '▶ Test the voice',
  'Avviso condensa': 'Dew warning', 'Controlla la condensa': 'Watch for dew',
  'Avvisa se la stella guida perde luminosità': 'Warns if the guide star loses brightness',
  'Avvisa sotto (%)': 'Warn below (%)', 'della luminosità iniziale': 'of the starting brightness',
  'Controllo ogni (min)': 'Check every (min)', 'serve 2 volte di fila': 'needed twice in a row',
  'Camera e focale': 'Camera and focal length', 'Disegno 3D': '3D drawing', 'Tubo': 'Tube',
  'Sky-Watcher (HEQ5, EQ6, EQ8)': 'Sky-Watcher (HEQ5, EQ6, EQ8)', 'Rifrattore (80–130 mm)': 'Refractor (80–130 mm)',
  'Rifrattore piccolo (50–60 mm)': 'Small refractor (50–60 mm)', 'Newton': 'Newtonian',
  'Rifai la configurazione guidata': 'Run the setup wizard again', 'Avanzate': 'Advanced',
  'Conferma (s)': 'Confirm (s)', "Tempo sopra soglia prima dell'avviso": 'Time above threshold before alerting',
  'Ripeti (s)': 'Repeat (s)', 'Flip dopo meridiano (min)': 'Flip after meridian (min)', 'Avviso flip (min prima)': 'Flip alert (min before)',
  'Altezza minima (°)': 'Minimum altitude (°)', 'Guida ferma: avviso (min)': 'Guiding stopped: alert (min)',
  'Stella persa: avviso dopo (s)': 'Star lost: alert after (s)', 'Latitudine': 'Latitude', 'Longitudine': 'Longitude',
  "IP dell'ASIAIR": 'ASIAIR IP address', 'Cambia IP: riavvia il programma.': 'After changing the IP, restart the program.',
  'Salva': 'Save', 'Chiudi': 'Close', 'Esci dal programma': 'Quit the program', 'Lingua': 'Language',
  'Impostazioni salvate': 'Settings saved', 'Configurazione salvata': 'Settings saved',
  'Chiudere Guida Monitor? Il monitoraggio si ferma e viene salvato il report della serata.':
    "Close Guida Monitor? Monitoring stops and tonight's report is saved.",
  'Sessione terminata. Il report è aperto nel browser.': 'Session ended. The report is open in your browser.',
  // camera e campo
  'Camera di ripresa': 'Imaging camera', 'Focale effettiva (mm)': 'Effective focal length (mm)',
  'con riduttore o spianatore, se lo usi': 'with reducer or flattener, if you use one',
  'Pixel (µm)': 'Pixel (µm)', 'Larghezza (px)': 'Width (px)', 'Altezza (px)': 'Height (px)',
  'Altra camera (inserisci i dati)': 'Other camera (enter its data)',
  // configurazione guidata
  'Configurazione iniziale': 'Initial setup', 'Indietro': 'Back', 'Avanti': 'Next', 'Salta': 'Skip', 'Iniziamo': "Let's start",
  'Salva e inizia': 'Save and start',
  'Che montatura usi?': 'Which mount do you use?', 'Serve per il disegno 3D che segue il telescopio durante la notte.':
    'Used for the 3D drawing that follows the telescope during the night.',
  'E il telescopio?': 'And the telescope?', 'Scegli il tipo più simile al tuo.': 'Pick the type closest to yours.',
  'Rifrattore': 'Refractor', 'Rifrattore piccolo': 'Small refractor', 'riflettore': 'reflector', 'tipo C8': 'C8 type', 'tipo RC 8"': 'RC 8" type',
  'Da dove osservi?': 'Where do you observe from?', '◎ Usa la posizione di questo PC': '◎ Use this PC\'s location',
  'Cerco la posizione…': 'Looking up the location…', 'Non disponibile: inseriscile a mano.': 'Not available: enter them by hand.',
  'Posizione trovata. Controllala prima di proseguire.': 'Location found. Check it before going on.',
  'Posizione non disponibile: inseriscile a mano.': 'Location not available: enter them by hand.',
  "Indirizzo dell'ASIAIR": 'ASIAIR address', 'Prova la connessione': 'Test the connection', 'Provo…': 'Testing…',
  'ASIAIR raggiunto.': 'ASIAIR reached.', 'Errore nella prova': 'Test failed',
  'Controlla focale e dati della camera.': 'Check the focal length and camera data.',
  'Inserisci una latitudine (−90…90) e una longitudine (−180…180) valide.': 'Enter a valid latitude (−90…90) and longitude (−180…180).',
  'Scrivi un indirizzo come 192.168.1.50': 'Type an address like 192.168.1.50',
  'es. 192.168.1.50 oppure 10.0.0.1': 'e.g. 192.168.1.50 or 10.0.0.1', 'es. 45.4642': 'e.g. 45.4642', 'es. 9.1900': 'e.g. 9.1900',
  "10.0.0.1 è l'indirizzo dell'ASIAIR quando ti colleghi direttamente al suo Wi-Fi.":
    "10.0.0.1 is the ASIAIR's address when you connect straight to its Wi-Fi.",
};

// traduce testi e attributi già presenti nella pagina, e quelli aggiunti dopo
function traduciNodo(n) {
  if (LANG !== 'en') return;
  if (n.nodeType === 3) {
    const v = n.nodeValue, k = v.trim();
    if (k && Object.prototype.hasOwnProperty.call(EN, k)) { const nv = v.replace(k, EN[k]); if (nv !== v) n.nodeValue = nv; }
    return;
  }
  if (n.nodeType !== 1 || n.tagName === 'SCRIPT' || n.tagName === 'STYLE') return;
  for (const a of ['title', 'placeholder']) { const v = n.getAttribute && n.getAttribute(a); if (v && EN[v]) n.setAttribute(a, EN[v]); }
  for (const c of n.childNodes) traduciNodo(c);
}
function traduciDom() {
  document.documentElement.lang = LANG;
  traduciNodo(document.body);
  if (!traduciDom.oss) {
    traduciDom.oss = new MutationObserver(ms => { if (LANG !== 'en') return;
      for (const m of ms) { if (m.type === 'characterData') traduciNodo(m.target); else m.addedNodes.forEach(traduciNodo); } });
    traduciDom.oss.observe(document.body, {childList: true, subtree: true, characterData: true});
  }
}
