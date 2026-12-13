"""
Guida Monitor - ASIAIR
----------------------
Legge in diretta dall'ASIAIR:
  porta 4400  server della guida (formato PHD2): ogni frame RA/DEC, correzioni,
              dither, stella persa, stato della guida, coordinate e lato della montatura
  porta 4700  eventi della camera: temperatura, cooler, Wi-Fi, ed eventi (autofocus...)
Interfaccia: pagina web locale (http://127.0.0.1:8765), aperta in una finestra di Edge.

Avvio:   python app.py            (usa l'IP nelle impostazioni)
         python app.py --sim      (simulatore: prova senza camera)
Exe:     python -m PyInstaller --onefile --noconsole --name GuidaMonitor --icon icona.ico
             --add-data "ui;ui" --add-data "icona.ico;." app.py
Pacchetti: pip install pywin32   (voce e icona nell'area di notifica; senza, il resto funziona)
"""
import json, math, os, queue, re, socket, subprocess, sys, threading, time, urllib.parse, urllib.request
import webbrowser
from collections import deque
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path

import astro
import lingua
import tray

# ------------------------------------------------------------------ percorsi
if getattr(sys, "frozen", False):
    BASE = Path(sys.executable).parent
    RISORSE = Path(getattr(sys, "_MEIPASS", BASE))
else:
    BASE = RISORSE = Path(__file__).parent
UI_DIR = RISORSE / "ui"
CFG_FILE = BASE / "impostazioni.json"
DATI_DIR = BASE / "sessioni"
PORTA_WEB = 8765

DEFAULT = {
    "lingua": "it",           # it | en
    "wizard_fatto": False,    # configurazione guidata completata o saltata
    "ip": "",                 # IP dell'ASIAIR: si imposta al primo avvio
    "soglia": 1.0,            # unico valore di avviso (Tot in arcosecondi)
    "conferma_s": 20,         # quanto deve restare sopra soglia prima di avvisare
    "ripeti_s": 60,
    "voce": True,
    "volume": 100,
    "lat": 0.0, "lon": 0.0,   # posizione dell'osservatore: si imposta al primo avvio
    "flip_min": 5,            # minuti dopo il meridiano
    "avviso_flip_min": 5,     # avviso vocale prima del flip
    "alt_min": 30,
    "ferma_avviso_min": 5,    # guida ferma da tanto -> avviso
    "lost_conferma_s": 30,    # stella persa: avviso solo se dura almeno cosi'
    "cal_step_ms": 650,       # passo di calibrazione impostato nell'ASIAIR (stima del gioco DEC)
    "frame_rms": 50,
    "assest_s": 60,           # dopo pausa / flip / ripartenza: niente avvisi
    "oggetto": None,
    "scala_ripresa": 0.855,     # "/px, ricalcolata da camera e focale
    "cam_modello": "ASI585MC",  # modello (solo per l'interfaccia)
    "cam_px": 2.9,              # dimensione pixel in micron
    "cam_w": 3840, "cam_h": 2160,
    "focale": 700,              # focale effettiva in mm (con riduttore/spianatore)
    "montatura": "skywatcher",  # disegno 3D: skywatcher | celestron | zwo
    "tubo": "rifrattore",       # disegno 3D: rifrattore | piccolo | newton | sct | rc
    "condensa_on": True,        # avviso condensa (luminosita' stella guida)
    "condensa_soglia": 70,      # % della luminosita' iniziale sotto cui avvisare
    "condensa_min": 15,         # ogni quanti minuti controllare
}

ALIAS = {   # nomi italiani comuni -> designazione cercabile
    "bolla": "NGC 7635", "pacman": "NGC 281", "andromeda": "M31", "triangolo": "M33",
    "orione": "M42", "pleiadi": "M45", "cuore": "IC 1805", "anima": "IC 1848",
    "california": "NGC 1499", "testa di cavallo": "B33", "rosetta": "NGC 2237",
    "girini": "IC 410", "fiamma": "NGC 2024", "cono": "NGC 2264", "albero di natale": "NGC 2264",
    "proboscide": "IC 1396", "proboscide d'elefante": "IC 1396", "velo": "NGC 6960",
    "nord america": "NGC 7000", "nordamerica": "NGC 7000", "pellicano": "IC 5070",
    "testa di scimmia": "NGC 2174", "medusa": "IC 443", "vortice": "M51", "sigaro": "M82",
    "bode": "M81", "girandola": "M101", "laguna": "M8", "aquila": "M16", "omega": "M17",
    "trifida": "M20", "manubrio": "M27", "anello": "M57", "iris": "NGC 7023", "iride": "NGC 7023",
    "grotta": "Sh2-155", "crescente": "NGC 6888", "elica": "NGC 7293", "granchio": "M1",
    "stella fiammeggiante": "IC 405", "flaming star": "IC 405", "occhio di gatto": "NGC 6543",
    "doppio ammasso": "NGC 869", "girasole": "M63", "sombrero": "M104", "fantasma di cassiopea": "IC 63",
}


def durata_txt(s):
    s = int(s); m, x = divmod(s, 60); h, m = divmod(m, 60)
    return f"{h}h {m:02d}m" if h else f"{m}m {x:02d}s" if m else f"{x}s"


VERSIONE = "0.9.0-beta"
GITHUB = "dariop96/guida-monitor"     # utente/repository su GitHub: per il controllo aggiornamenti
AGGIORNAMENTO = {}                       # {"versione": "0.9.1", "url": "..."} se ne esiste una piu' nuova


def _ver(t):
    """'v0.9.1-beta' -> (0, 9, 1, 0); le beta valgono meno della versione finale."""
    m = re.match(r"v?(\d+)\.(\d+)(?:\.(\d+))?(.*)", str(t).strip())
    if not m:
        return (0,)
    return (int(m.group(1)), int(m.group(2)), int(m.group(3) or 0), 0 if m.group(4) else 1)


def controlla_aggiornamenti():
    """Una sola richiesta all'avvio verso le release GitHub. Non scarica e non installa nulla."""
    if "TUO-UTENTE" in GITHUB:
        return
    try:
        req = urllib.request.Request(f"https://api.github.com/repos/{GITHUB}/releases?per_page=5",
                                     headers={"User-Agent": "GuidaMonitor/" + VERSIONE, "Accept": "application/vnd.github+json"})
        rel = json.loads(urllib.request.urlopen(req, timeout=8).read())
        rel = [r for r in rel if not r.get("draft")]
        if rel:
            u = max(rel, key=lambda r: _ver(r.get("tag_name", "")))
            if _ver(u["tag_name"]) > _ver(VERSIONE):
                AGGIORNAMENTO.update(versione=u["tag_name"].lstrip("v"), url=u.get("html_url", ""))
    except Exception:
        pass   # niente internet: nessun avviso


def campo(c):
    """Scala ("/px) e campo inquadrato (gradi) da pixel, sensore e focale."""
    try:
        scala = 206.265 * float(c["cam_px"]) / float(c["focale"])
        return scala, int(c["cam_w"]) * scala / 3600, int(c["cam_h"]) * scala / 3600
    except Exception:
        return 0.855, 0.912, 0.513


def carica_cfg():
    c = dict(DEFAULT)
    try:
        c.update(json.loads(CFG_FILE.read_text(encoding="utf-8")))
    except Exception:
        pass
    c["scala_ripresa"] = round(campo(c)[0], 4)
    lingua.imposta(c.get("lingua", "it"))
    return c


CFG_VERE = {}   # solo nel simulatore: valori veri da rimettere nel file al posto di quelli di prova


def salva_cfg(c):
    try:
        c = {**c, **CFG_VERE}
        CFG_FILE.write_text(json.dumps(c, indent=2, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


# ------------------------------------------------------------------ voce
class Voce(threading.Thread):
    def __init__(self, cfg):
        super().__init__(daemon=True)
        self.cfg, self.q = cfg, queue.Queue()
        self.start()

    motore = None           # "sapi" se la voce di Windows funziona, "nessuno" se manca pywin32
    _voce_lingua = None

    def _scegli_voce(self, v):
        """Voce di Windows nella lingua del programma (italiana o inglese), se installata."""
        if Voce._voce_lingua == lingua.LINGUA:
            return
        cerca = ("english", "en-") if lingua.en() else ("ital", "it-")
        try:
            for tok in v.GetVoices():
                d = tok.GetDescription().lower()
                if any(c in d for c in cerca):
                    v.Voice = tok
                    break
            else:
                Voce.errore = ("no English voice installed in Windows" if lingua.en()
                               else "voce italiana non installata in Windows")
        except Exception:
            pass
        Voce._voce_lingua = lingua.LINGUA
    errore = None

    def run(self):
        v = None
        try:
            import pythoncom, win32com.client
            pythoncom.CoInitialize()
            v = win32com.client.Dispatch("SAPI.SpVoice")
            Voce.motore = "sapi"
        except ImportError as e:
            Voce.motore, Voce.errore = "nessuno", f"libreria mancante: {e.name} (installa pywin32 e ricompila)"
        except Exception as e:
            Voce.motore, Voce.errore = "nessuno", f"voce di Windows non disponibile: {e}"
        try:
            import winsound
        except Exception:
            winsound = None
        while True:
            testo, suono = self.q.get()
            if not self.cfg.get("voce", True):
                continue
            try:
                if winsound and suono == "sirena":
                    for _ in range(3):
                        winsound.Beep(1000, 160); winsound.Beep(1700, 160)
                elif winsound and suono == "bip":
                    for _ in range(2):
                        winsound.Beep(1800, 200)
                elif winsound and suono == "ding":
                    winsound.Beep(1320, 120); winsound.Beep(1760, 160)
            except Exception:
                pass
            try:
                if v:
                    self._scegli_voce(v)
                    v.Volume = int(self.cfg.get("volume", 100))
                    v.Speak(testo)
            except Exception as e:
                Voce.errore = f"voce non riuscita: {e}"

    def di(self, testo, suono=None):
        while True:            # conta solo l'ultimo messaggio
            try:
                self.q.get_nowait()
            except queue.Empty:
                break
        self.q.put((lingua.t(testo), suono))


# ------------------------------------------------------------------ connessioni ASIAIR
class Guida(threading.Thread):
    """Porta 4400: eventi di guida + richieste di stato (app_state, coordinate, lato)."""

    def __init__(self, stato, cfg, porta=4400):
        super().__init__(daemon=True)
        self.S, self.cfg, self.porta = stato, cfg, porta
        self.sock = None
        self.id = 0
        self.start()

    def invia(self, metodo):
        s = self.sock
        if not s:
            return
        self.id += 1
        try:
            s.sendall((json.dumps({"method": metodo, "id": self.id}) + "\r\n").encode())
        except Exception:
            pass

    def poll(self):
        while True:
            if self.sock:
                for m in ("get_app_state", "scope_get_horiz_coord", "scope_get_pierside"):
                    self.invia(m)
                    time.sleep(0.15)
            time.sleep(2)

    def run(self):
        threading.Thread(target=self.poll, daemon=True).start()
        while True:
            try:
                s = socket.create_connection((self.cfg["ip"], self.porta), timeout=5)
                s.settimeout(3)
                s.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
                self.sock = s
                ultimo_dato = time.time()
                self.S.connesso_guida = True
                self.S.conn_su("guida")
                buf = b""
                while True:
                    try:
                        d = s.recv(65536)
                    except socket.timeout:
                        if time.time() - ultimo_dato > 20:   # nessuna risposta nemmeno al poll
                            break
                        continue
                    if not d:
                        break
                    ultimo_dato = time.time()
                    buf += d
                    while b"\n" in buf:
                        r, buf = buf.split(b"\n", 1)
                        try:
                            self.S.da_guida(json.loads(r.decode("utf-8", "replace")))
                        except ValueError:
                            pass
            except Exception:
                pass
            try:
                s.close()
            except Exception:
                pass
            if self.S.connesso_guida:
                self.S.conn_giu("guida")
            self.sock = None
            self.S.connesso_guida = False
            time.sleep(3)


class Camera(threading.Thread):
    """Porta 4700: eventi della camera. Gli eventi sconosciuti finiscono in eventi_4700.txt."""
    NOTI = {"Version", "Station", "PiStatus", "CoolerPower", "Temperature", "Exposure", "Dither",
            "Settle", "stacking", "Stack", "FocuserMove"}

    def __init__(self, stato, cfg, porta=4700):
        super().__init__(daemon=True)
        self.S, self.cfg, self.porta = stato, cfg, porta
        self.start()

    def run(self):
        while True:
            try:
                s = socket.create_connection((self.cfg["ip"], self.porta), timeout=5)
                s.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
                s.settimeout(60)            # la camera manda la temperatura ogni pochi secondi:
                self.S.connesso_camera = True   # 60 s di silenzio = collegamento morto -> riconnetto
                self.S.conn_su("camera")
                buf = b""
                while True:
                    d = s.recv(65536)       # timeout -> eccezione -> riconnessione
                    if not d:
                        break
                    buf += d
                    while b"\n" in buf:
                        r, buf = buf.split(b"\n", 1)
                        try:
                            self.S.da_camera(json.loads(r.decode("utf-8", "replace")), r)
                        except ValueError:
                            pass
            except Exception:
                pass
            try:
                s.close()
            except Exception:
                pass
            if self.S.connesso_camera:
                self.S.conn_giu("camera")
            self.S.connesso_camera = False
            time.sleep(5)


# ------------------------------------------------------------------ stato e logica
class Stato:
    def __init__(self, cfg, voce, *, session_path=None):
        self.cfg, self.voce = cfg, voce
        self.lock = threading.RLock()
        self.connesso_guida = self.connesso_camera = False
        # scollegamenti Wi-Fi: si contano, ma in cronologia solo quelli che durano > 60 s
        self.wifi = {"scollegamenti": 0, "offline_s": 0.0}
        self.giu = {}                           # nome -> [da quando, gia' segnalato]
        self.mai_collegato = {"guida": True, "camera": True}
        self.frame = deque(maxlen=900)          # ultimi ~30 min
        self.n = 0
        self.app_state = "?"
        self.alt = self.az = None
        self.pier = None
        self.pos_storia = deque(maxlen=10)
        self.camera = {}
        self.eventi = deque(maxlen=80)
        self.ne = 0
        self.lost = False
        self.ultimo_frame = 0.0
        self.pausa = False
        self.flip_manuale = None                # None oppure dict con stato del flip
        self.af = None                          # inizio autofocus (da 4700)
        self.af_ultimo = 0.0
        self.cal_passi = []
        self.gioco_dec = []                    # ultimo evento "focus" ricevuto
        self.lost_da = None                     # da quando la stella e' persa
        self.luce, self.luce_base, self.luce_bassi = [], None, 0   # controllo condensa
        self.luce_controllo = 0.0
        self.assest_fino = 0.0
        self.sopra_da = None
        self.ultimo_avviso = 0.0
        self.ultimo_lost = 0.0
        self.ferma_da = None
        self.ultimo_ferma = 0.0
        self.calib_da = None        # calibrazione in corso (da StartCalibration a Complete/Failed)
        self.flip_avvisato = None
        self.oggetto = cfg.get("oggetto")
        self.notte = None
        self.notte_t = 0
        self.livello = 0
        self.csv = session_path or DATI_DIR / time.strftime("sessione_%Y%m%d_%H%M%S.csv")
        self.csv.parent.mkdir(exist_ok=True)
        self.tutti_eventi = []
        self.inizio = time.time()
        self.csv.write_text("ora;ra;dec;ra_ms;ra_dir;dec_ms;dec_dir;snr;settle;dither;stato;ts;lato;monitor;massa\n",
                            encoding="utf-8")
        self.log4700 = BASE / "eventi_4700.txt"

    # ---- eventi per la timeline
    def evento(self, testo, tipo="info"):
        with self.lock:
            self.ne += 1
            e = {"id": self.ne, "t": time.time(), "testo": lingua.t(testo), "tipo": tipo}
            self.eventi.append(e)
            self.tutti_eventi.append(e)

    # ---- dati dalla guida
    def da_guida(self, e):
        now = time.time()
        nome = e.get("Event")
        if "jsonrpc" in e:
            m, r = e.get("method"), e.get("result")
            with self.lock:
                if m == "get_app_state" and r:
                    if r != self.app_state:
                        self.cambio_app_state(self.app_state, r)
                    self.app_state = r
                elif m == "scope_get_horiz_coord" and isinstance(r, list) and len(r) == 2:
                    self.alt, self.az = float(r[0]), float(r[1])
                    self.pos_storia.append((now, self.alt, self.az))
                elif m == "scope_get_pierside" and r:
                    p = "West" if "west" in r.lower() else "East" if "east" in r.lower() else r
                    if self.pier and p != self.pier:
                        if not hasattr(self, "flip_watch") or self.flip_manuale is not None:
                            self.evento(f"Lato della montatura cambiato: {self.pier} -> {p} (flip)", "flip")
                        if self.flip_manuale is not None:
                            self.flip_manuale["lato_cambiato"] = now
                    self.pier = p
            return
        with self.lock:
            if nome == "GuideStep":
                f = {"i": self.n, "t": now,
                     "ra": round(float(e.get("RADistanceRaw", 0)), 3),
                     "dec": round(float(e.get("DECDistanceRaw", 0)), 3),
                     "ram": int(e.get("RADuration", 0) or 0), "rad": (e.get("RADirection") or "")[:1],
                     "decm": int(e.get("DECDuration", 0) or 0), "decd": (e.get("DECDirection") or "")[:1],
                     "snr": e.get("SNR"), "settle": int(e.get("IsSettle", 0) or 0),
                     "dither": int(e.get("IsDither", 0) or 0),
                     "massa": e.get("StarMass")}
                self.n += 1
                self.frame.append(f)
                self.ultimo_frame = now
                self.calib_da = None           # arrivano frame di guida: la calibrazione e' finita
                if self.lost:
                    self.lost = False
                    self.evento("Stella guida ritrovata", "ok")
                    self.voce.di("Stella guida ritrovata")
                    self.assest_fino = max(self.assest_fino, now + 30)
                try:
                    with open(self.csv, "a", encoding="utf-8") as fh:
                        fh.write(";".join(str(x).replace(".", ",") for x in (
                            time.strftime("%H:%M:%S"), f["ra"], f["dec"], f["ram"], f["rad"],
                            f["decm"], f["decd"], f["snr"], f["settle"], f["dither"], self.app_state,
                            round(now, 2), self.pier or "", self.stato_monitor(now), f["massa"] or "")) + "\n")
                except Exception:
                    pass
                try:
                    m = f["massa"] or f["snr"]
                    if m and not f["settle"] and not f["dither"] and self.stato_monitor(now) == "guida":
                        if self.luce and now - self.luce[-1][0] > 60:   # nuovo tratto di guida
                            self.luce, self.luce_base, self.luce_bassi = [], None, 0
                        self.luce.append((now, float(m)))
                except Exception:
                    pass
            elif nome == "StarLost":
                if self.af or self.flip_manuale is not None or time.time() < self.assest_fino:
                    return
                if not self.lost and not self.pausa:
                    self.evento("Stella guida persa", "err")
                self.lost = True
            elif nome in ("GuidingDithered",):
                self.evento("Dither", "dither")
            elif nome == "SettleDone":
                ok = e.get("Status", 0) == 0
                self.evento("Assestamento completato" if ok else "Assestamento fallito",
                            "ok" if ok else "warn")
            elif nome in ("StartCalibration",):
                self.evento("Calibrazione iniziata", "calib")
                self.cal_passi = []
                self.calib_da = time.time()
            elif nome == "Calibrating":
                if self.calib_da is None:
                    self.calib_da = time.time()
                # PHD2: {"Direction":"North","Step":n,"dx":..,"dy":..}
                try:
                    self.cal_passi.append((str(e.get("Direction", ""))[:1].upper(), int(e.get("Step", 0)),
                                           float(e.get("dx", 0)), float(e.get("dy", 0))))
                except (TypeError, ValueError):
                    pass
            elif nome in ("CalibrationComplete",):
                self.evento("Calibrazione completata", "ok")
                self.calib_da = None
                self.ferma_da = None
                self.analizza_calibrazione()
            elif nome not in ("GuideStep", "Dither", "SettleDone", "StarLost", "LockPositionSet", "Paused",
                              "Resumed", "SettleBegin", "Settling", "GuidingStopped", "AppState",
                              "LoopingExposures", "LoopingExposuresStopped", "StartGuiding", "Version",
                              "GuidingDithered", "Alert", "CalibrationFailed"):
                try:
                    with open(BASE / "eventi_4400.txt", "a", encoding="utf-8") as fh:
                        fh.write(time.strftime("%Y-%m-%d %H:%M:%S ") + json.dumps(e) + "\n")
                except Exception:
                    pass
            if nome in ("CalibrationFailed",):
                self.calib_da = None
                self.evento("Calibrazione fallita", "err")
                self.voce.di("Attenzione, calibrazione fallita", "bip")

    def analizza_calibrazione(self):
        """Stima del gioco DEC: passi verso sud che non riportano indietro la stella."""
        import math
        N = [(dx, dy) for d, n, dx, dy in self.cal_passi if d == "N"]
        S = [(dx, dy) for d, n, dx, dy in self.cal_passi if d == "S"]
        if len(N) < 4 or len(S) < 4:
            if self.cal_passi:
                self.evento(f"Calibrazione: dati insufficienti per il gioco DEC ({len(N)} N, {len(S)} S)", "info")
            return
        x0, y0 = N[0]; x1, y1 = N[-1]
        L = math.hypot(x1 - x0, y1 - y0) or 1
        ux, uy = (x1 - x0) / L, (y1 - y0) / L
        pn = [(x - x0) * ux + (y - y0) * uy for x, y in N]
        k = len(pn) // 3
        rate = (pn[-1] - pn[k]) / max(1, len(pn) - 1 - k)
        ps = [(x - x0) * ux + (y - y0) * uy for x, y in S]
        tornata = ps[0] - ps[-1]
        if rate <= 0:
            return
        persi = max(0.0, (len(ps) - 1) - tornata / rate)
        step = self.cfg.get("cal_step_ms", 650)
        ms = persi * step
        rit = tornata / max(1e-6, (len(ps) - 1) * rate) * 100
        self.gioco_dec.append({"t": time.time(), "passi": round(persi, 1), "ms": round(ms), "ritorno": round(rit)})
        giudizio = "basso" if ms < 300 else "medio" if ms < 1000 else "alto"
        self.evento(f"Gioco DEC stimato: circa {ms / 1000:.1f} s ({persi:.1f} passi a vuoto, ritorno {rit:.0f}%) · {giudizio}",
                    "ok" if ms < 300 else "warn")
        self.voce.di(f"Gioco in declinazione circa {ms / 1000:.1f} secondi".replace(".", ","), "ding")

    def cambio_app_state(self, prima, dopo):
        nomi = {"Guiding": "guida attiva", "Stopped": "guida ferma", "Calibrating": "calibrazione",
                "LostLock": "stella persa", "Looping": "solo esposizioni (guida non attiva)",
                "Paused": "guida in pausa", "Selected": "stella selezionata"}
        self.evento(f"Stato guida: {nomi.get(dopo, dopo)}", "info" if dopo == "Guiding" else "state")
        if dopo == "Guiding" and prima not in ("?", "Guiding"):
            self.assest_fino = max(self.assest_fino, time.time() + self.cfg["assest_s"])

    # ---- collegamenti
    NOMI_CONN = {"guida": "guida", "camera": "camera"}

    def conn_su(self, nome):
        if self.mai_collegato.get(nome):
            self.mai_collegato[nome] = False
            if nome == "guida":
                self.evento("Collegato alla guida ASIAIR", "info")
            return
        g = self.giu.pop(nome, None)
        if g:
            durata = time.time() - g[0]
            self.wifi["offline_s"] += durata
            if g[1]:
                self.evento(f"Collegamento {nome} tornato dopo {durata_txt(durata)}", "ok")

    def conn_giu(self, nome):
        if nome not in self.giu:
            self.giu[nome] = [time.time(), False]
            self.wifi["scollegamenti"] += 1

    def controlla_conn(self, now):
        for nome, g in self.giu.items():
            if not g[1] and now - g[0] > 60:
                g[1] = True
                self.evento(f"Collegamento {nome} perso da oltre un minuto (Wi-Fi?)", "warn")

    # ---- dati dalla camera
    def da_camera(self, e, grezzo):
        nome = e.get("Event", "")
        with self.lock:
            if nome == "Station":
                self.camera["wifi"] = e.get("sig_lev")
            elif nome == "PiStatus":
                self.camera["temp_air"] = e.get("temp")
                self.camera["undervolt"] = e.get("is_undervolt")
                self.camera["overtemp"] = e.get("is_overtemp")
            elif nome == "CoolerPower":
                self.camera["cooler"] = e.get("value")
            elif nome == "Temperature":
                self.camera["temp_sensore"] = round(float(e.get("value", 0)), 1)
            elif nome == "Exposure":
                st = e.get("state")
                if st == "start":
                    self.camera["posa_inizio"] = time.time()
                    self.camera["posa_s"] = (e.get("exp_us") or 0) / 1e6
                    self.camera["gain"] = e.get("gain")
                elif st == "complete":
                    self.camera["posa_inizio"] = None
            elif nome == "Stack" and e.get("frame_type") == "light":
                self.camera["stack_n"] = e.get("stacked_frame")
                self.camera["stack_scarti"] = e.get("dropped_frame")
            elif nome == "Version":
                self.camera["firmware"] = e.get("firmware_ver_string")
            for k in ("temperature", "temp_sensor", "sensor_temp"):
                if k in e and nome not in ("PiStatus",):
                    self.camera["temp_sensore"] = e[k]
            # autofocus ASIAIR (porta 4700):
            #   {"Event":"AutoFocus","state":"start"|"working"|<fine>, "result":{"points":[[pos,hfr]...]}}
            #   {"Event":"FocuserMove","state":"working"|"complete"}  -> ogni singolo spostamento,
            #   NON e' la fine dell'autofocus (solo segno di vita)
            if nome == "AutoFocus":
                st = str(e.get("state", "")).lower()
                self.af_ultimo = time.time()
                r = e.get("result") or {}
                if r.get("points"):
                    pts = r["points"]
                    self.camera["af_punti"] = len(pts)
                    self.camera["af_hfr"] = round(min(p[1] for p in pts), 2)
                if st in ("start", "working"):
                    if not self.af:
                        self.af = time.time()
                        self.lost = False
                        self.camera["af_punti"] = 0
                        self.evento("Autofocus in corso", "af")
                        self.voce.di("Messa a fuoco automatica in corso, avvisi sospesi", "ding")
                elif self.af:                       # complete / fail / stop / cancel / ...
                    ok = not any(k in st for k in ("fail", "error", "cancel", "stop", "abort"))
                    lp = r.get("last_point") or [None, None]
                    pos = lp[0]
                    if lp[1] is not None:
                        self.camera["af_hfr"] = round(float(lp[1]), 2)
                    self.af = None
                    self.lost = False
                    self.evento("Autofocus terminato" + ("" if ok else f" ({st})") +
                                (f" · posizione {pos}, HFR {self.camera['af_hfr']}" if pos else ""), "ok" if ok else "warn")
                    self.voce.di("Fine messa a fuoco automatica" if ok else "Messa a fuoco automatica non riuscita",
                                 "ding")
                    self.assest_fino = max(self.assest_fino, time.time() + 90)
            elif nome == "FocuserMove" and self.af:
                self.af_ultimo = time.time()
            if nome not in Camera.NOTI:
                try:
                    with open(self.log4700, "a", encoding="utf-8") as fh:
                        fh.write(time.strftime("%Y-%m-%d %H:%M:%S ") +
                                 grezzo.decode("utf-8", "replace").strip() + "\n")
                except Exception:
                    pass

    # ---- calcoli
    def rms(self):
        n = self.cfg["frame_rms"]
        # solo il tratto di guida continuo piu' recente: dopo un buco (>15 s: scollegamento,
        # autofocus, goto...) si riparte da zero, cosi' i dati vecchi non restano appesi
        tratto, dopo = [], None
        for f in reversed(self.frame):
            if dopo is not None and dopo - f["t"] > 15:
                break
            tratto.append(f); dopo = f["t"]
            if len(tratto) >= n:
                break
        if not tratto or time.time() - tratto[0]["t"] > 15:
            return None                         # nessun dato fresco: niente valore vecchio
        fr = [f for f in tratto if not f["dither"] and not f["settle"]]
        if len(fr) < 5:
            return None
        # come PHD2 / ASIAIR: deviazione standard (si toglie la media di ciascun asse)
        def sd(k):
            m = sum(f[k] for f in fr) / len(fr)
            return math.sqrt(sum((f[k] - m) ** 2 for f in fr) / len(fr)), m
        ra, mra = sd("ra")
        de, mde = sd("dec")
        return {"ra": ra, "dec": de, "tot": math.hypot(ra, de), "n": len(fr),
                "media_ra": mra, "media_dec": mde}

    def pos_eq(self):
        if self.alt is None:
            return None
        ha, dec = astro.altaz_to_hadec(self.alt, self.az, self.cfg["lat"])
        ra = (astro.lst_deg(time.time(), self.cfg["lon"]) - ha) % 360
        moto = "fermo"
        if len(self.pos_storia) >= 2:
            (t1, a1, z1), (t2, a2, z2) = self.pos_storia[-2], self.pos_storia[-1]
            v = math.hypot(a2 - a1, astro.wrap180(z2 - z1) * math.cos(math.radians(a2))) / max(t2 - t1, 0.1)
            moto = "puntamento" if v > 0.05 else "inseguimento"
        return {"ha": ha, "dec": dec, "ra": ra, "moto": moto}

    def oggetto_info(self, now):
        o = self.oggetto
        if not o:
            return None
        cfg = self.cfg
        alt, az = astro.radec_to_altaz(o["ra"], o["dec"], now, cfg["lat"], cfg["lon"])
        tr = astro.transit_time(o["ra"], now, cfg["lon"])
        ha = astro.wrap180(astro.lst_deg(now, cfg["lon"]) - o["ra"])
        if ha > 0:                          # gia' passato: il prossimo e' domani
            prossimo = tr + 86164
        else:
            prossimo = tr
        flip = tr + cfg["flip_min"] * 60 if ha < cfg["flip_min"] / 4 + 0.1 else None
        alt_tr, _ = astro.radec_to_altaz(o["ra"], o["dec"], tr, cfg["lat"], cfg["lon"])
        if now - self.notte_t > 300 or not self.notte or self.notte.get("_ogg") != o["nome"]:
            self.notte = astro.night_info(now, cfg["lat"], cfg["lon"], o["ra"], o["dec"], cfg["alt_min"])
            self.notte["_ogg"] = o["nome"]
            self.notte_t = now
        return {"nome": o["nome"], "id": o.get("id"), "tipo": o.get("tipo"), "ra": o["ra"], "dec": o["dec"],
                "alt": alt, "az": az, "ha_h": ha / 15, "transito": tr if ha <= 0 else None,
                "transito_passato": tr if ha > 0 else None, "prossimo_transito": prossimo,
                "alt_transito": alt_tr, "flip": flip,
                "sopra_min_da": self.notte.get("sopra_min_da"), "sotto_min_alle": self.notte.get("sotto_min_alle")}

    # ---- ciclo degli avvisi (ogni secondo)
    def ciclo(self):
        while True:
            try:
                with self.lock:
                    self.passo()
            except Exception as ex:
                self.evento(f"Errore interno: {ex}", "err")
            time.sleep(1)

    def stato_monitor(self, now):
        if self.pausa:
            return "pausa"
        if self.flip_manuale is not None:
            return "flip"
        if self.af:
            return "af"
        if not self.connesso_guida:
            return "scollegato"
        if now < self.assest_fino:          # dopo autofocus/flip/pausa: niente allarmi,
            return "assest"                 # nemmeno "stella persa" (la guida sta ripartendo)
        if self.lost or self.app_state == "LostLock":
            return "lost"
        if self.app_state == "Calibrating":
            return "calib"
        if self.calib_da is not None:
            if now - self.calib_da < 900:   # i passi di calibrazione non sono frame di guida
                return "calib"
            self.calib_da = None
        if not self.n and hasattr(self, "flip_watch"):
            return "waiting"
        if now - self.ultimo_frame > 15:
            return "ferma"
        return "guida"

    def controlla_condensa(self, now):
        """Ogni N minuti (impostazioni) confronta la luminosita' della stella guida con quella dei primi
        10 minuti del tratto di guida. Due controlli di fila sotto la soglia -> avviso."""
        if not self.cfg.get("condensa_on", True):
            self.luce_bassi = 0
            return
        intervallo = max(5, int(self.cfg.get("condensa_min", 15))) * 60
        soglia = float(self.cfg.get("condensa_soglia", 70))
        if now - self.luce_controllo < intervallo or len(self.luce) < 60:
            return
        self.luce_controllo = now
        t0 = self.luce[0][0]
        if self.luce_base is None:
            base = [m for t, m in self.luce if t - t0 < 600]
            if now - t0 < 600 or len(base) < 60:
                return
            self.luce_base = sorted(base)[len(base) // 2]
        rec = [m for t, m in self.luce if now - t < intervallo]
        if len(rec) < 60 or not self.luce_base:
            return
        p = sorted(rec)[len(rec) // 2] / self.luce_base * 100
        self.luce_ult = round(p)
        self.luce = [x for x in self.luce if now - x[0] < 1800 or x[0] - t0 < 600]
        if p < soglia:
            self.luce_bassi += 1
            if self.luce_bassi == 2 or (self.luce_bassi > 2 and self.luce_bassi % 4 == 0):
                self.evento(f"Stella guida al {p:.0f}% della luminosita' iniziale da "
                            f"{2 * intervallo // 60} minuti: "
                            "possibile condensa o velatura", "warn")
                self.voce.di("Attenzione, la stella guida si sta indebolendo, controlla la condensa sull'obiettivo",
                             "sirena")
        else:
            self.luce_bassi = 0

    def passo(self):
        now, cfg = time.time(), self.cfg
        if not getattr(self, "voce_controllata", False) and Voce.motore is not None:
            self.voce_controllata = True
            if Voce.motore != "sapi" and self.cfg.get("ip") != "127.0.0.1":   # nel simulatore non serve
                self.evento("Voce non disponibile, solo segnali acustici: " + (Voce.errore or ""), "err")
        self.controlla_conn(now)
        self.controlla_condensa(now)
        st = self.stato_monitor(now)

        # avviso flip in arrivo
        oi = self.oggetto_info(now) if self.oggetto else None
        if oi and oi["flip"] and not self.pausa and self.flip_manuale is None:
            mancano = oi["flip"] - now
            if 0 < mancano <= cfg["avviso_flip_min"] * 60 and self.flip_avvisato != ("pre", round(oi["flip"])):
                self.flip_avvisato = ("pre", round(oi["flip"]))
                self.voce.di(f"Meridian flip tra {max(1, round(mancano / 60))} minuti", "ding")
                self.evento(f"Meridian flip tra {max(1, round(mancano / 60))} minuti", "flip")
            elif -120 < mancano <= 0 and self.flip_avvisato != ("ora", round(oi["flip"])):
                self.flip_avvisato = ("ora", round(oi["flip"]))
                self.voce.di("E' ora del meridian flip", "ding")
                self.evento("E' ora del meridian flip", "flip")

        # flip manuale: fine automatica
        fm = self.flip_manuale
        if fm is not None:
            pronto = (fm.get("lato_cambiato") and self.app_state == "Guiding"
                      and now - self.ultimo_frame < 10 and now - fm["inizio"] > 20)
            if not (pronto and self.connesso_guida and not self.lost and not self.af
                    and self.pier and self.pier != fm.get("lato_iniziale") and self.frame
                    and not self.frame[-1]["settle"] and not self.frame[-1]["dither"]):
                fm.pop("guida_da", None)
            elif not fm.get("guida_da"):
                fm["guida_da"] = now
            if fm.get("guida_da") and now - fm["guida_da"] > 30:
                self.flip_manuale = None
                self.assest_fino = now + cfg["assest_s"]
                self.evento("Flip completato: monitoraggio ripreso", "ok")
                self.voce.di("Flip completato, monitoraggio ripreso", "ding")
            elif now - fm["inizio"] > 1800:
                self.flip_manuale = None
                self.evento("Modalita' flip chiusa dopo 30 minuti", "warn")
            return

        if st in ("pausa", "af", "calib", "assest", "scollegato", "waiting"):
            self.sopra_da = None
            self.lost_da = None
            self.livello = 0
            if st != "ferma":
                self.ferma_da = None
            if st == "af" and self.af and (now - self.af > 900 or (
                    now - self.af_ultimo > 60 and self.app_state == "Guiding" and now - self.ultimo_frame < 5)):
                self.af = None
                self.lost = False
                self.assest_fino = now + 90
                notice = ("Autofocus status unknown. Check the camera." if lingua.en()
                          else "Stato autofocus sconosciuto. Controlla la camera.")
                self.evento(notice, "warn")
                self.voce.di(notice, "bip")
            return

        if st == "lost":
            if self.lost_da is None:
                self.lost_da = now
            durata = now - self.lost_da
            # Prima dell'autofocus l'ASIAIR chiude la posa e ferma la guida: la stella risulta
            # "persa" qualche decina di secondi prima che arrivi l'evento AutoFocus.
            # Se la camera non sta esponendo, aspetto di piu' prima di dare l'allarme.
            conf = cfg.get("lost_conferma_s", 30)
            if self.camera.get("posa_inizio") is None:
                conf = max(conf, 150)
            if durata >= conf and now - self.ultimo_lost >= cfg["ripeti_s"]:
                self.voce.di(f"Attenzione, stella guida persa da {int(durata)} secondi", "sirena")
                self.evento("Stella guida persa da troppo tempo", "err")
                self.ultimo_lost = now
            self.livello = 2 if durata >= conf else 1
            return
        self.lost_da = None

        if st == "ferma":
            if self.ferma_da is None:
                self.ferma_da = now
                self.sopra_da = None
            lim = cfg["ferma_avviso_min"] * 60
            if now - self.ferma_da > lim and now - self.ultimo_ferma > 120:
                self.voce.di(f"Attenzione, la guida e' ferma da {int((now - self.ferma_da) // 60)} minuti", "bip")
                self.evento("Guida ferma da troppo tempo", "warn")
                self.ultimo_ferma = now
            self.livello = 1 if now - self.ferma_da > lim else 0
            return

        if self.ferma_da is not None:
            if now - self.ferma_da > 20:
                self.assest_fino = now + cfg["assest_s"]
            self.ferma_da = None
            return

        r = self.rms()
        if not r:
            return
        if r["tot"] > cfg["soglia"]:
            if self.sopra_da is None:
                self.sopra_da = now
            if now - self.sopra_da >= cfg["conferma_s"]:
                if self.livello == 0 or now - self.ultimo_avviso >= cfg["ripeti_s"]:
                    v = f"{r['tot']:.2f}".replace(".", " virgola ")
                    peggio = "declinazione" if r["dec"] > r["ra"] * 1.3 else \
                             "ascensione retta" if r["ra"] > r["dec"] * 1.3 else None
                    self.voce.di(f"Attenzione, guida a {v}" + (f", problema in {peggio}" if peggio else ""), "bip")
                    if self.livello == 0:
                        self.evento(f"Guida sopra soglia: {r['tot']:.2f}\"", "warn")
                    self.ultimo_avviso = now
                self.livello = 1
        else:
            if self.livello and now - (self.sopra_da or now) >= 0:
                self.evento(f"Guida rientrata: {r['tot']:.2f}\"", "ok")
                self.voce.di("Guida rientrata nella norma")
            self.sopra_da = None
            self.livello = 0

    # ---- comandi dall'interfaccia
    def comando(self, c, dati):
        with self.lock:
            now = time.time()
            if c == "pausa":
                self.pausa = not self.pausa
                if self.pausa:
                    self.evento("Monitoraggio in pausa", "pausa")
                    self.voce.di("Monitoraggio in pausa")
                else:
                    self.assest_fino = now + self.cfg["assest_s"]
                    self.evento("Monitoraggio ripreso", "ok")
                    self.voce.di("Monitoraggio ripreso")
            elif c == "flip":
                if self.flip_manuale is None:
                    self.flip_manuale = {"inizio": now, "lato_iniziale": self.pier}
                    self.evento("Meridian flip manuale: avvisi sospesi", "flip")
                    self.voce.di("Modalita' meridian flip, avvisi sospesi", "ding")
                else:
                    self.flip_manuale = None
                    self.assest_fino = now + self.cfg["assest_s"]
                    self.evento("Modalita' flip chiusa a mano", "ok")
                    self.voce.di("Monitoraggio ripreso")
            elif c == "prova_voce":
                self.voce.di("Prova della voce. Guida a zero virgola cinque", "ding")
                if Voce.motore == "sapi" and not Voce.errore:
                    self.evento("Prova voce: voce di Windows attiva", "info")
                else:
                    self.evento("Voce non disponibile, solo segnali acustici: " + (Voce.errore or "motore non avviato"), "err")
            elif c == "oggetto":
                self.oggetto = dati or None
                self.cfg["oggetto"] = self.oggetto
                salva_cfg(self.cfg)
                self.flip_avvisato = None
                self.notte = None
                if self.oggetto:
                    self.evento(f"Oggetto: {self.oggetto['nome']}", "info")
            elif c == "impostazioni":
                for k, v in (dati or {}).items():
                    if k in DEFAULT and k != "oggetto":
                        self.cfg[k] = type(DEFAULT[k])(v) if DEFAULT[k] is not None else v
                self.cfg["scala_ripresa"] = round(campo(self.cfg)[0], 4)
                lingua.imposta(self.cfg.get("lingua", "it"))
                salva_cfg(self.cfg)
                self.evento("Impostazioni salvate", "info")

    # ---- fotografia dello stato per l'interfaccia
    def snapshot(self, da_frame, da_evento):
        now = time.time()
        with self.lock:
            r = self.rms()
            pe = self.pos_eq()
            oi = self.oggetto_info(now) if self.oggetto else None
            notte = None
            if self.notte:
                notte = {k: v for k, v in self.notte.items() if k != "_ogg"}
            elif now - self.notte_t > 300 or self.notte is None:
                self.notte = astro.night_info(now, self.cfg["lat"], self.cfg["lon"])
                self.notte["_ogg"] = None
                self.notte_t = now
                notte = {k: v for k, v in self.notte.items() if k != "_ogg"}
            mi, cresc = astro.moon_illum(now)
            mra, mdec, _ = astro.moon_radec(now)
            malt, _ = astro.radec_to_altaz(mra, mdec, now, self.cfg["lat"], self.cfg["lon"])
            fm = self.flip_manuale
            return {
                "t": now,
                "conn": {"guida": self.connesso_guida, "camera": self.connesso_camera},
                "monitor": self.stato_monitor(now), "livello": self.livello,
                "app_state": self.app_state,
                "rms": r, "soglia": self.cfg["soglia"],
                "sopra_da": self.sopra_da,
                "frame": [f for f in self.frame if f["i"] >= da_frame][-600:],
                "n": self.n,
                "eventi": [e for e in self.eventi if e["id"] > da_evento],
                "mount": {"alt": self.alt, "az": self.az, "pier": self.pier, **(pe or {})},
                "camera": self.camera,
                "oggetto": oi, "notte": notte,
                "luna": {"illum": mi, "crescente": cresc, "alt": malt},
                "flip": None if fm is None else {"inizio": fm["inizio"], "lato_cambiato": bool(fm.get("lato_cambiato")),
                                                  "guida_da": fm.get("guida_da")},
                "assest_fino": self.assest_fino, "ferma_da": self.ferma_da, "af_da": self.af,
                "cfg": {k: v for k, v in self.cfg.items() if k != "oggetto"},
                "versione": VERSIONE, "aggiornamento": AGGIORNAMENTO or None,
            }


# ------------------------------------------------------------------ ricerca oggetti
def cerca_oggetto(nome):
    q = nome.strip()
    if not q:
        return None, "Nome vuoto"
    m = re.match(r"^\s*(\d{1,2})[h:\s](\d{1,2})[m:\s]([\d.]+)s?\s+([+-]?\d{1,2})[d°:\s](\d{1,2})['m:\s]([\d.]+)", q)
    if m:   # coordinate scritte a mano: 01 33 50.9 +30 39 36
        h, mi, s, d, dm, ds = m.groups()
        segno = -1 if d.startswith("-") else 1
        ra = (int(h) + int(mi) / 60 + float(s) / 3600) * 15
        dec = segno * (abs(int(d)) + int(dm) / 60 + float(ds) / 3600)
        return {"nome": q, "id": "coordinate", "ra": ra, "dec": dec, "tipo": ""}, None
    cerca = ALIAS.get(q.lower(), q)
    percorso = "/cgi-bin/nph-sesame/-oI/SNV?" + urllib.parse.quote(cerca)
    txt, errore = None, None
    # https (con certifi se c'e'), poi http: sono dati pubblici, e su alcuni PC Windows
    # Python non trova i certificati
    tentativi = []
    try:
        import ssl, certifi
        tentativi.append(("https://cds.unistra.fr" + percorso, ssl.create_default_context(cafile=certifi.where())))
    except Exception:
        pass
    tentativi += [("https://cds.unistra.fr" + percorso, None), ("http://cds.unistra.fr" + percorso, None),
                  ("http://vizier.cfa.harvard.edu/viz-bin/nph-sesame/-oI/SNV?" + urllib.parse.quote(cerca), None)]
    try:    # ultima risorsa: certificato non verificato (dati pubblici in sola lettura)
        import ssl
        tentativi.append(("https://cds.unistra.fr" + percorso, ssl._create_unverified_context()))
    except Exception:
        pass
    for url, ctx in tentativi:
        try:
            with urllib.request.urlopen(url, timeout=10, context=ctx) as r:
                txt = r.read().decode("utf-8", "replace")
            break
        except Exception as e:
            errore = e
    if txt is None:
        return None, f"Database non raggiungibile ({errore}). Puoi scrivere le coordinate: 01 33 50 +30 39 36"
    m = re.search(r"%J\s+([\d.]+)\s+([+-][\d.]+)", txt)
    if not m:
        return None, f"'{nome}' non trovato"
    ident = re.search(r"%I\.0\s+(.+)", txt)
    tipo = re.search(r"%C\.0\s+(\S+)", txt)
    nome_bello = nome.strip() if cerca == q else f"{nome.strip().title()} ({cerca})"
    return {"nome": nome_bello, "id": ident.group(1).strip() if ident else cerca,
            "ra": float(m.group(1)), "dec": float(m.group(2)),
            "tipo": tipo.group(1) if tipo else ""}, None



# ------------------------------------------------------------------ immagini (miniature dell'ASIAIR via rete)
class Immagini(threading.Thread):
    """Ogni 30 s guarda in EMMC Images\\Autorun la cartella dell'oggetto piu' recente e scarica
    le miniature JPG dello stack live (Stacked*_thn.jpg) e dell'ultimo light (Light*_thn.jpg)."""
    ESCLUSE = {"flat", "dark", "bias"}
    RE_NOME = re.compile(r"^(Stacked(\d+)|Light)_(.+?)_([\d.]+)s_Bin\d_(\d{8}-\d{6})")

    def __init__(self, stato, cfg):
        super().__init__(daemon=True)
        self.S, self.cfg = stato, cfg
        self.img = {}          # tipo -> (bytes, info)
        self.errore = None
        self.fit_ok = False
        self.stack = None
        self.pausa_s = 30
        self.start()

    def sviluppa(self, smbclient, base, nome):
        """Scarica un FIT nuovo per volta, lo sviluppa e lo aggiunge allo stack live."""
        try:
            import stacker
        except Exception as e:
            self.errore = f"Per lo stack serve: pip install numpy pillow ({e})"
            return
        self.fit_ok = True
        if self.stack is None:
            self.stack = stacker.Stack()
        if self.stack.nome != nome:
            self.stack.reset(nome)
        limite = time.time() - 14 * 3600           # solo i light di questa notte
        fits = sorted((f.stat().st_mtime, f.name) for f in smbclient.scandir(base + "\\" + nome)
                      if f.name.startswith("Light_") and f.name.lower().endswith((".fit", ".fits")))
        nuovi = [x for x in fits if x[0] > limite and x[1] not in self.stack.file]
        self.pausa_s = 3 if len(nuovi) > 1 else 30
        if not nuovi:
            return
        mt, fn = nuovi[0]
        if time.time() - mt < 5:                    # appena scritto: aspetta che sia completo
            return
        with smbclient.open_file(base + "\\" + nome + "\\" + fn, mode="rb") as fh:
            dati = fh.read()
        a, h = stacker.leggi_fit(dati)
        rgb = stacker.debayer(a, h.get("BAYERPAT", "RGGB"))
        stelle, fwhm = stacker.stelle_hfr(rgb)
        scala = 2 * float(self.cfg.get("scala_ripresa", 0.855))
        ok, nota = self.stack.aggiungi(rgb)
        self.stack.file.add(fn)
        m = self.RE_NOME.match(fn)
        esp = float(m.group(4)) if m else None
        self.img["light"] = (stacker.stretch(rgb), {"file": fn, "cartella": nome, "t": mt, "esp": esp,
                            "n_light": len([x for x in fits if x[0] > limite]), "stelle": stelle,
                            "fwhm": None if fwhm is None else fwhm * scala, "temp": h.get("CCD-TEMP")})
        if ok:
            self.img["stack"] = (stacker.stretch(self.stack.immagine()),
                                 {"file": fn, "cartella": nome, "t": mt, "n": self.stack.n, "esp": esp,
                                  "scartati": self.stack.scartati})
        t = h.get("CCD-TEMP")
        if t is not None:
            try:
                self.S.camera["temp_sensore"] = float(t)
            except ValueError:
                pass
        fw = f", FWHM {fwhm * scala:.1f}\"".replace(".", ",") if fwhm else ""
        self.S.evento(f"Light sviluppato: {stelle} stelle{fw}" + ("" if ok else f" - escluso dallo stack: {nota}"),
                      "info" if ok else "warn")

    def run(self):
        try:
            import smbclient
            smbclient.ClientConfig(require_secure_negotiate=False)
        except Exception:
            self.errore = "Per le immagini serve: pip install smbprotocol"
            return
        sess = None
        while True:
            try:
                ip = self.cfg["ip"]
                if sess != ip:
                    smbclient.register_session(ip, username="guest", password="", require_signing=False)
                    sess = ip
                base = rf"\\{ip}\EMMC Images\Autorun"
                cartelle = []
                for d in smbclient.scandir(base):
                    if d.is_dir() and d.name.lower() not in self.ESCLUSE:
                        cartelle.append((d.stat().st_mtime, d.name))
                if cartelle:
                    _, nome = max(cartelle)
                    files = [(f.stat().st_mtime, f.name) for f in smbclient.scandir(base + "\\" + nome)
                             if f.name.endswith("_thn.jpg")]
                    for tipo, pref in (("stack", "Stacked"), ("light", "Light")):
                        cand = sorted(x for x in files if x[1].startswith(pref))
                        if not cand:
                            continue
                        mt, fn = cand[-1]
                        if tipo == "light" and self.fit_ok:
                            continue                # il light lo sviluppiamo dal FIT
                        if self.img.get("stack_asiair" if tipo == "stack" else tipo, (None, {}))[1].get("file") == fn:
                            continue
                        with smbclient.open_file(base + "\\" + nome + "\\" + fn, mode="rb") as fh:
                            dati = fh.read()
                        m = self.RE_NOME.match(fn)
                        info = {"file": fn, "cartella": nome, "t": mt, "n": None, "esp": None}
                        if m:
                            info["n"] = int(m.group(2)) if m.group(2) else None
                            info["esp"] = float(m.group(4))
                        if tipo == "light":
                            info["n_light"] = sum(1 for x in files if x[1].startswith("Light"))
                        self.img[tipo] = (dati, info)
                        if tipo == "stack":     # stack dell'ASIAIR, se attivo nell'Autorun
                            self.img["stack_asiair"] = self.img.pop("stack")
                    self.sviluppa(smbclient, base, nome)
                self.errore = None
            except Exception as e:
                self.errore = f"Immagini non disponibili: {e}"
                sess = None
            time.sleep(self.pausa_s)

    def info(self):
        return {k: v[1] for k, v in self.img.items()}, self.errore


def immagine_riferimento(ra, dec, fov=1.3, w=800, h=450):
    """Immagine DSS a colori centrata sull'oggetto (CDS hips2fits)."""
    q = urllib.parse.urlencode({"hips": "CDS/P/DSS2/color", "width": w, "height": h, "fov": fov,
                                "projection": "TAN", "ra": ra, "dec": dec, "format": "jpg"})
    return scarica(["https://alasky.cds.unistra.fr/hips-image-services/hips2fits?" + q,
                    "http://alasky.cds.unistra.fr/hips-image-services/hips2fits?" + q])


def scarica(urls):
    import ssl
    ctxs = []
    try:
        import certifi
        ctxs.append(ssl.create_default_context(cafile=certifi.where()))
    except Exception:
        pass
    ctxs += [None, ssl._create_unverified_context()]
    errore = None
    for url in urls:
        for ctx in (ctxs if url.startswith("https") else [None]):
            try:
                with urllib.request.urlopen(url, timeout=20, context=ctx) as r:
                    return r.read(), None
            except Exception as e:
                errore = e
    return None, errore

# ------------------------------------------------------------------ server web
class Handler(BaseHTTPRequestHandler):
    S = None
    IMG = None
    RIF = (None, None)
    ULTIMO_POLL = 0.0       # ultima richiesta di stato: dice se c'e' ancora una finestra aperta
    ATTESA_CHIUSURA = 4     # secondi per capire se la finestra e' chiusa o solo ricaricata
    TRAY = None             # icona nell'area di notifica

    @staticmethod
    def finestra_chiusa(t0):
        """La pagina avvisa quando si chiude (X) ma anche quando si ricarica: conta come chiusa solo se
        nel frattempo nessuna finestra ha ripreso a chiedere lo stato. Il programma continua
        nell'area di notifica; se l'icona non c'e' esce, per non restare acceso di nascosto."""
        time.sleep(Handler.ATTESA_CHIUSURA)
        if Handler.ULTIMO_POLL > t0 + 1.5:     # ricaricata, oppure c'e' un'altra finestra
            return
        if Handler.TRAY and Handler.TRAY.attiva():
            Handler.TRAY.avviso("Il monitoraggio e gli avvisi continuano. Clicca l'icona per riaprire la finestra.")
            return
        Handler.esci()

    @staticmethod
    def chiudi():
        if Handler.TRAY:
            Handler.TRAY.togli()
        os._exit(0)

    @staticmethod
    def esci():
        """Salva il report ed esce."""
        try:
            import report
            report.crea(Handler.S, Handler.IMG)
        except Exception:
            pass
        Handler.chiudi()

    @staticmethod
    def termina():
        """Crea il report e lo apre nel browser; restituisce il percorso (None se non riuscito)."""
        path = None
        try:
            import report
            path = report.crea(Handler.S, Handler.IMG)
        except Exception as e:
            Handler.S.evento(f"Report non creato: {e}", "err")
        if path:
            try:
                os.startfile(str(path))                     # Windows: browser predefinito
            except Exception:
                try:
                    webbrowser.open(Path(path).resolve().as_uri())
                except Exception:
                    pass
        return path

    @staticmethod
    def termina_da_icona():
        Handler.termina()
        time.sleep(1.5)
        Handler.chiudi()

    def log_message(self, *a):
        pass

    def _json(self, obj, code=200):
        if isinstance(obj, dict) and isinstance(obj.get("errore"), str):
            obj = dict(obj, errore=lingua.t(obj["errore"]))
        b = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        if u.path == "/api/stato":
            Handler.ULTIMO_POLL = time.time()
            self._json(self.S.snapshot(int(q.get("f", ["0"])[0]), int(q.get("e", ["0"])[0])))
        elif u.path == "/api/report":
            try:
                import report
                path = report.crea(self.S, self.IMG)
                self._json({"ok": True, "url": "/report/" + path.name, "file": str(path)})
            except Exception as e:
                self._json({"ok": False, "errore": str(e)})
        elif u.path.startswith("/report/"):
            f = (DATI_DIR / u.path.split("/", 2)[2]).resolve()
            if f.parent != DATI_DIR.resolve() or not f.is_file():
                self.send_error(404); return
            b = f.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)
        elif u.path == "/api/immagini":
            info, err = self.IMG.info()
            self._json({"info": info, "errore": err})
        elif u.path.startswith("/api/img/"):
            tipo = u.path.rsplit("/", 1)[-1]
            if tipo == "rif":
                o = self.S.oggetto
                if not o:
                    self.send_error(404); return
                _, fw, fh = campo(self.S.cfg)
                ampio = round(max(0.5, min(20.0, max(fw, fh * 16 / 9) * 1.4)), 2)   # campo dell'immagine: 40% piu' largo
                chiave = (round(o["ra"], 4), round(o["dec"], 4), ampio)
                if Handler.RIF[0] != chiave:
                    dati, err = immagine_riferimento(o["ra"], o["dec"], fov=ampio)
                    if not dati:
                        self.send_error(502, str(err)); return
                    Handler.RIF = (chiave, dati)
                dati = Handler.RIF[1]
            else:
                x = self.IMG.img.get(tipo)
                if not x:
                    self.send_error(404); return
                dati = x[0]
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(dati)))
            self.end_headers()
            self.wfile.write(dati)
        elif u.path == "/api/prova_ip":
            ip = q.get("ip", [""])[0].strip()
            if not re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}", ip):
                self._json({"ok": False, "errore": "indirizzo non valido"}); return
            try:
                socket.create_connection((ip, 4400), timeout=3).close()
                self._json({"ok": True})
            except OSError as e:
                self._json({"ok": False, "errore": "nessuna risposta (ASIAIR acceso? PC sulla stessa rete?)"
                            if isinstance(e, (socket.timeout, TimeoutError)) else
                            "a quell'indirizzo non risponde un ASIAIR" if isinstance(e, ConnectionRefusedError) else str(e)})
        elif u.path == "/api/cerca":
            ogg, err = cerca_oggetto(q.get("q", [""])[0])
            self._json({"oggetto": ogg, "errore": err})
        else:
            p = "index.html" if u.path in ("/", "") else u.path.lstrip("/")
            f = (UI_DIR / p).resolve()
            if not str(f).startswith(str(UI_DIR.resolve())) or not f.is_file():
                self.send_error(404)
                return
            tipo = {".html": "text/html", ".js": "application/javascript", ".css": "text/css",
                    ".svg": "image/svg+xml", ".png": "image/png"}.get(f.suffix, "application/octet-stream")
            b = f.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", tipo + "; charset=utf-8")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0) or 0)
        try:
            dati = json.loads(self.rfile.read(n) or b"{}")
        except ValueError:
            dati = {}
        c = urllib.parse.urlparse(self.path).path.rsplit("/", 1)[-1]
        if c == "termina":
            path = Handler.termina()
            self._json({"ok": True, "file": str(path) if path else None})
            threading.Timer(1.5, Handler.chiudi).start()
            return
        if c == "finestra_chiusa":
            threading.Thread(target=Handler.finestra_chiusa, args=(time.time(),), daemon=True).start()
            self._json({"ok": True})
            return
        if c == "esci":
            self._json({"ok": True})
            threading.Timer(0.5, Handler.esci).start()
            return
        self.S.comando(c, dati.get("dati"))
        self._json({"ok": True})


def apri_finestra(url):
    for exe in (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
                r"C:\Program Files\Google\Chrome\Application\chrome.exe"):
        if os.path.exists(exe):
            try:
                subprocess.Popen([exe, f"--app={url}", "--window-size=1500,920"])
                return
            except Exception:
                pass
    webbrowser.open(url)


class Server(ThreadingHTTPServer):
    allow_reuse_address = False     # su Windows SO_REUSEADDR farebbe partire due copie sulla stessa porta


def main():
    try:                # prima di tutto il resto: una seconda copia non deve collegarsi all'ASIAIR
        srv = Server(("127.0.0.1", PORTA_WEB), Handler)
    except OSError:     # gia' in esecuzione: apri solo la finestra
        apri_finestra(f"http://127.0.0.1:{PORTA_WEB}/")
        return
    cfg = carica_cfg()
    sim = "--sim" in sys.argv
    porte = (4400, 4700)
    if sim:
        import simulatore
        CFG_VERE.update({k: cfg[k] for k in ("ip", "lat", "lon", "oggetto", "wizard_fatto")})
        cfg = dict(cfg, ip="127.0.0.1")
        if not cfg.get("lat") and not cfg.get("lon"):        # simulatore: posizione di prova
            cfg.update(lat=simulatore.LAT, lon=simulatore.LON)
        porte = simulatore.avvia()
    voce = Voce(cfg)
    S = Stato(cfg, voce)
    Handler.S = S
    Guida(S, cfg, porte[0])
    Camera(S, cfg, porte[1])
    # niente download di FIT/miniature dall'ASIAIR: non carichiamo il Wi-Fi della camera
    Handler.IMG = type("X", (), {"img": {}, "info": lambda self: ({}, None)})()
    threading.Thread(target=S.ciclo, daemon=True).start()
    threading.Thread(target=controlla_aggiornamenti, daemon=True).start()
    url = f"http://127.0.0.1:{PORTA_WEB}/"
    Handler.TRAY = tray.Tray(RISORSE / "icona.ico", lambda: apri_finestra(url), Handler.termina_da_icona)
    if "--no-browser" not in sys.argv:
        threading.Timer(0.8, apri_finestra, args=(url,)).start()
    print(f"Guida Monitor su http://127.0.0.1:{PORTA_WEB}/  (Ctrl+C per uscire)")
    srv.serve_forever()


if __name__ == "__main__":
    main()
