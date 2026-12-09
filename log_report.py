"""Report di una serata partendo dal log di guida dell'ASIAIR (PHD2_GuideLog_*.txt).

    python log_report.py PHD2_GuideLog_2026-12-01_183600.txt  "Bolla (NGC 7635)"

Crea in sessioni\\ il CSV della serata e il report HTML (stesso formato di Guida Monitor),
con in piu' la ricostruzione animata della montatura per tutta la notte.
"""
import re, sys, time, math, datetime as dt
from pathlib import Path
import lingua
import report

BASE = Path(__file__).resolve().parent


def _cfg():
    """Impostazioni del programma (impostazioni.json accanto al programma): latitudine, lingua, disegno 3D."""
    import json
    for f in (Path(sys.argv[0]).resolve().parent / "impostazioni.json", Path(__file__).resolve().parent / "impostazioni.json"):
        try:
            return json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


CFG = _cfg()
LAT = float(CFG.get("lat") or 45.0)
lingua.imposta(CFG.get("lingua", "it"))


class Sessione:
    pass


def leggi_log(path):
    righe = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    scala = 1.0
    frames, eventi, replay = [], [], []
    sez = None                  # {"t0", "tipo", "pier", "ha", "dec", ...}
    settling = False
    dither = False
    ultimo_pier = None
    ultima_fine = None
    ultima_agg = None

    def ev(t, testo, tipo):
        eventi.append({"t": t, "testo": lingua.t(testo), "tipo": tipo})

    for l in righe:
        m = re.match(r"(Guiding|Calibration) Begins at (.+)", l)
        if m:
            t0 = dt.datetime.strptime(m.group(2).strip(), "%Y-%m-%d %H:%M:%S").timestamp()
            sez = {"t0": t0, "tipo": m.group(1), "pier": None, "ha": None, "dec": None, "ultimo": t0}
            settling = False
            if ultima_fine is not None and 90 <= t0 - ultima_fine <= 1200:
                buco = t0 - ultima_fine
                if m.group(1) == "Calibration":
                    ev(ultima_fine, f"Guida ferma {report.dur(buco)} (flip / ripuntamento)", "ferma")
                else:
                    ev(ultima_fine, f"Guida ferma {report.dur(buco)} (probabile autofocus)", "af")
            if m.group(1) == "Calibration":
                ev(t0, "Calibrazione", "calib")
            ultima_fine = None
            continue
        if sez is None:
            continue
        m = re.match(r"Pixel scale = ([\d.]+)", l)
        if m:
            scala = float(m.group(1))
        m = re.search(r"Dec = ([-\d.]+) deg, Hour angle = ([-\d.]+) hr, Pier side = (\w+)", l)
        if m and sez["pier"] is None:
            sez["dec"], sez["ha"], sez["pier"] = float(m.group(1)), float(m.group(2)), m.group(3)
            if sez["tipo"] == "Guiding":
                if ultimo_pier and sez["pier"] != ultimo_pier:
                    ev(sez["t0"] - 1, f"Meridian flip: tubo da lato {ultimo_pier} a {sez['pier']}", "flip")
                ev(sez["t0"], f"Guida avviata · lato {sez['pier']} · angolo orario {sez['ha']:+.2f} h", "info")
                ultimo_pier = sez["pier"]
        m = re.search(r"Y guide algorithm = .*Aggression = (\d+)%", l)
        if m and sez["tipo"] == "Guiding":
            if ultima_agg and m.group(1) != ultima_agg:
                ev(sez["t0"], f"Aggressivita' DEC cambiata: {ultima_agg}% -> {m.group(1)}%", "info")
            ultima_agg = m.group(1)
        if l.startswith("INFO: DITHER"):
            dither = True
        if "Settling started" in l:
            settling = True
        elif "Settling complete" in l or "Settling failed" in l:
            settling = False
        if l.startswith("Calibration complete"):
            ultima_fine = None
        if l.startswith("Guiding Ends"):
            ultima_fine = sez["ultimo"]
            sez = None
            continue
        if sez["tipo"] == "Guiding" and re.match(r"^\d+,", l):
            p = l.split(",")
            try:
                t = sez["t0"] + float(p[1])
                err = int(p[17] or 0)
                if err:
                    ev(t, "Stella guida persa", "lost")
                    continue
                f = {"t": t, "ra": float(p[5]) * scala, "dec": float(p[6]) * scala,
                     "ram": int(p[9] or 0), "rad": p[10][:1], "decm": int(p[11] or 0), "decd": p[12][:1],
                     "snr": p[16], "massa": p[15], "settle": int(settling), "dither": int(dither)}
                dither = False
            except (ValueError, IndexError):
                continue
            sez["ultimo"] = t
            frames.append(f)
            if sez["ha"] is not None and (not replay or t - replay[-1][0] >= 20 or replay[-1][3] != sez["pier"]):
                ha = sez["ha"] + (t - sez["t0"]) / 3600 * 1.0027
                replay.append([t, ha, sez["dec"], sez["pier"]])
            f["lato"] = sez["pier"] or ""
    return frames, eventi, replay


def main():
    if len(sys.argv) < 2:
        print(__doc__); return
    log = Path(sys.argv[1])
    oggetto = sys.argv[2] if len(sys.argv) > 2 else "—"
    frames, eventi, replay = leggi_log(log)
    if not frames:
        print("Nessun frame di guida nel log."); return
    cart = BASE / "sessioni"; cart.mkdir(exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S", time.localtime(frames[0]["t"]))
    csv = cart / f"sessione_{stamp}_log.csv"
    with open(csv, "w", encoding="utf-8") as fh:
        fh.write("ora;ra;dec;ra_ms;ra_dir;dec_ms;dec_dir;snr;settle;dither;stato;ts;lato;monitor;massa\n")
        for f in frames:
            fh.write(";".join(str(x) for x in (time.strftime("%H:%M:%S", time.localtime(f["t"])),
                     round(f["ra"], 3), round(f["dec"], 3), f["ram"], f["rad"], f["decm"], f["decd"], f["snr"],
                     f["settle"], f["dither"], "Guiding", round(f["t"], 3), f["lato"],
                     "assest" if f["settle"] else "guida", f["massa"])) + "\n")
    S = Sessione()
    S.csv, S.tutti_eventi, S.inizio = str(csv), sorted(eventi, key=lambda e: e["t"]), frames[0]["t"]
    S.cfg = {"soglia": float(CFG.get("soglia", 1.3)), "lat": LAT,
             "montatura": CFG.get("montatura", "skywatcher"), "tubo": CFG.get("tubo", "rifrattore")}
    S.oggetto = {"nome": oggetto}
    S.replay = replay
    out = report.crea(S, None)
    print(f"{len(frames)} frame, {len(eventi)} eventi -> {out}")
    try:
        import os; os.startfile(out)
    except Exception:
        pass


if __name__ == "__main__":
    main()
