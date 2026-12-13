"""Report di fine serata: pagina HTML autonoma in sessioni\\report_*.html"""
import base64, html, json, math, time
from pathlib import Path

import lingua


def _(it, en):
    """Testo nella lingua del programma."""
    return en if lingua.en() else it


def _f(x):
    try:
        return float(str(x).replace(",", "."))
    except ValueError:
        return None


def leggi_csv(path):
    righe = []
    with open(path, encoding="utf-8") as fh:
        intest = fh.readline().strip().split(";")
        for l in fh:
            p = l.rstrip("\n").split(";")
            d = dict(zip(intest, p))
            ts = _f(d.get("ts"))
            if ts is None:
                continue
            righe.append({"t": ts, "ra": _f(d["ra"]) or 0.0, "dec": _f(d["dec"]) or 0.0,
                          "ram": int(_f(d["ra_ms"]) or 0), "decm": int(_f(d["dec_ms"]) or 0),
                          "dither": d.get("dither") == "1", "settle": d.get("settle") == "1",
                          "lato": d.get("lato", ""), "mon": d.get("monitor", "guida"),
                          "massa": _f(d.get("massa")) or _f(d.get("snr"))})
    return righe


def sd(v):
    if len(v) < 2:
        return 0.0
    m = sum(v) / len(v)
    return math.sqrt(sum((x - m) ** 2 for x in v) / len(v))


def segmenti(fr):
    seg, cur = [], []
    for f in fr:
        if cur and (f["t"] - cur[-1]["t"] > 60 or f["lato"] != cur[-1]["lato"]):
            seg.append(cur); cur = []
        cur.append(f)
    if cur:
        seg.append(cur)
    out = []
    for s in seg:
        buoni = [f for f in s if not f["dither"] and not f["settle"] and f["mon"] == "guida"]
        if len(buoni) < 20:
            continue
        ra, de = sd([f["ra"] for f in buoni]), sd([f["dec"] for f in buoni])
        out.append({"da": s[0]["t"], "a": s[-1]["t"], "lato": s[0]["lato"] or "?", "n": len(buoni),
                    "ra": ra, "dec": de, "tot": math.hypot(ra, de)})
    return out


def pance(fr, soglia=1.0, min_s=20, fin=15):
    """Media mobile della DEC su ~30 s: tratti in cui resta oltre soglia per almeno min_s."""
    buoni = [f for f in fr if not f["dither"] and not f["settle"] and f["mon"] == "guida"]
    out, cur = [], None
    for i in range(len(buoni)):
        w = buoni[max(0, i - fin + 1):i + 1]
        if w[-1]["t"] - w[0]["t"] > fin * 4:
            m = 0
        else:
            m = sum(f["dec"] for f in w) / len(w)
        t = buoni[i]["t"]
        if abs(m) > soglia:
            if cur is None:
                cur = [t, t, abs(m), "N" if m < 0 else "S"]
            else:
                cur[1] = t; cur[2] = max(cur[2], abs(m))
        elif cur is not None:
            if cur[1] - cur[0] >= min_s:
                out.append(cur)
            cur = None
    if cur and cur[1] - cur[0] >= min_s:
        out.append(cur)
    return out


def rms_mobile(fr, n=50):
    out, buf = [], []
    for f in fr:
        if f["dither"] or f["settle"]:
            continue
        if buf and f["t"] - buf[-1]["t"] > 60:
            buf = []
            out.append(None)
        buf.append(f)
        buf = buf[-n:]
        if len(buf) >= 10:
            out.append((f["t"], math.hypot(sd([x["ra"] for x in buf]), sd([x["dec"] for x in buf])),
                        sum(x["dec"] for x in buf[-15:]) / len(buf[-15:])))
    return out


def hm(t, s=False):
    return time.strftime("%H:%M:%S" if s else "%H:%M", time.localtime(t))


def dur(s):
    s = int(round(s)); h, r = divmod(s, 3600); m, x = divmod(r, 60)
    return f"{h}h {m:02d}m" if h else f"{m}m {x:02d}s" if m else f"{x}s"


def n2(x, d=2):
    return "—" if x is None else f"{x:.{d}f}" if lingua.en() else f"{x:.{d}f}".replace(".", ",")


COL = {"flip": "#c58bff", "af": "#4fd1ff", "pausa": "#ffb547", "assest": "#8a94a8", "lost": "#ff5d5d",
       "ferma": "#5c667a", "calib": "#9aa6bb"}
NOMI = {"flip": "meridian flip", "af": "autofocus", "pausa": "pausa", "assest": "assestamento",
        "lost": "stella persa", "ferma": "guida ferma", "calib": "calibrazione"}
NOMI_EN = {"flip": "meridian flip", "af": "autofocus", "pausa": "pause", "assest": "settling",
           "lost": "star lost", "ferma": "guiding stopped", "calib": "calibration"}


def grafico(fr, rm, pz, eventi, soglia):
    """Due pannelli: sopra l'RMS (rosso dove supera la soglia), sotto la DEC media con le pance.
    Dither, flip e autofocus come piccoli segni sulla striscia in fondo."""
    if not fr:
        return "<p>" + _("Nessun dato di guida.", "No guiding data.") + "</p>"
    W, L, R = 1100, 44, 12
    T1, H1 = 22, 260            # pannello RMS
    T2, H2 = 300, 90            # pannello DEC
    TS = 404                    # striscia eventi
    H = 444
    t0, t1 = fr[0]["t"], fr[-1]["t"] + 1
    X = lambda t: L + (t - t0) / (t1 - t0) * (W - L - R)
    rmax = max(2.0, round(soglia * 1.6 * 2) / 2)   # scala fissa: i picchi oltre vengono tagliati e segnati
    Y1 = lambda v: T1 + (rmax - max(0, min(rmax, v))) / rmax * H1
    dmax = 3.0
    Y2 = lambda v: T2 + (dmax - max(-dmax, min(dmax, v))) / (2 * dmax) * H2
    o = [f'<svg viewBox="0 0 {W} {H}" xmlns="http://www.w3.org/2000/svg">']
    # fasce grigie dove la guida era ferma (flip, autofocus, calibrazione)
    for k in range(1, len(fr)):
        if fr[k]["t"] - fr[k - 1]["t"] > 60:
            a, b = X(fr[k - 1]["t"]), X(fr[k]["t"])
            o.append(f'<rect x="{a:.1f}" y="{T1}" width="{b - a:.1f}" height="{T2 + H2 - T1}" fill="#1a2030"/>')
    # griglie
    v = 0.0
    while v <= rmax + 1e-6:
        forte = abs(v * 2 - round(v * 2)) < 1e-6
        o.append(f'<line x1="{L}" x2="{W - R}" y1="{Y1(v):.1f}" y2="{Y1(v):.1f}" stroke="{"#2c3650" if forte else "#1c2333"}" stroke-dasharray="{"" if forte else "2 6"}"/>')
        if forte:
            o.append(f'<text x="{L - 6}" y="{Y1(v) + 4:.1f}" text-anchor="end">{n2(v, 1)}"</text>')
        v += 0.25
    for v in (-dmax, 0, dmax):
        o.append(f'<line x1="{L}" x2="{W - R}" y1="{Y2(v):.1f}" y2="{Y2(v):.1f}" stroke="#222a3a" stroke-dasharray="{"" if v == 0 else "3 5"}"/>'
                 f'<text x="{L - 6}" y="{Y2(v) + 4:.1f}" text-anchor="end">{n2(v, 0)}"</text>')
    o.append(f'<text x="{L + 4}" y="{T1 + 12}" fill="#3ddc97">{_("RMS totale", "Total RMS")}</text>'
             f'<text x="{L + 4}" y="{T2 + 12}" fill="#ff4f8b">{_("DEC media (pance)", "DEC average (drifts)")}</text>')
    # pance: fascia rosa nel pannello DEC
    for a, b, m, d in pz:
        o.append(f'<rect x="{X(a):.1f}" y="{T2}" width="{max(2, X(b) - X(a)):.1f}" height="{H2}" fill="#ff4f8b" opacity=".22"/>')
    # segmenti continui
    seg, cur = [], []
    for p in rm:
        if p is None:
            if len(cur) > 1: seg.append(cur)
            cur = []
        else:
            cur.append(p)
    if len(cur) > 1: seg.append(cur)
    ys = Y1(soglia)
    o.append(f'<defs><clipPath id="sopra"><rect x="0" y="0" width="{W}" height="{ys:.1f}"/></clipPath></defs>')
    for q in seg:
        pts = " ".join(f"{X(p[0]):.1f},{Y1(p[1]):.1f}" for p in q)
        area = f"{X(q[0][0]):.1f},{T1 + H1} {pts} {X(q[-1][0]):.1f},{T1 + H1}"
        o.append(f'<polygon points="{area}" fill="#3ddc97" opacity=".12"/>')
        o.append(f'<polygon points="{area}" fill="#ff5d5d" opacity=".55" clip-path="url(#sopra)"/>')
        o.append(f'<polyline points="{pts}" fill="none" stroke="#3ddc97" stroke-width="1.6"/>')
        o.append(f'<polyline points="{pts}" fill="none" stroke="#ff5d5d" stroke-width="2" clip-path="url(#sopra)"/>')
        dp = " ".join(f"{X(p[0]):.1f},{Y2(p[2]):.1f}" for p in q)
        o.append(f'<polyline points="{dp}" fill="none" stroke="#ff4f8b" stroke-width="1.1"/>')
    o.append(f'<line x1="{L}" x2="{W - R}" y1="{ys:.1f}" y2="{ys:.1f}" stroke="#ffb547" stroke-width="1.5" stroke-dasharray="6 4"/>'
             f'<text x="{W - R - 4}" y="{ys - 5:.1f}" text-anchor="end" fill="#ffb547">{_("soglia", "threshold")} {n2(soglia)}"</text>')
    # picchi fuori scala: triangolo e valore in cima
    for q in seg:
        k = 0
        while k < len(q):
            if q[k][1] > rmax:
                j = k
                while j < len(q) and q[j][1] > rmax: j += 1
                top = max(q[k:j], key=lambda p: p[1])
                x = X(top[0])
                o.append(f'<path d="M{x - 5:.1f},{T1 + 8} L{x + 5:.1f},{T1 + 8} L{x:.1f},{T1} Z" fill="#ff5d5d"/>'
                         f'<text x="{x:.1f}" y="{T1 - 4}" text-anchor="middle" fill="#ff5d5d" font-size="10">{n2(top[1], 1)}"</text>')
                k = j
            else:
                k += 1
    # striscia eventi
    o.append(f'<line x1="{L}" x2="{W - R}" y1="{TS}" y2="{TS}" stroke="#222a3a"/>')
    ultimo = -1e9
    for f in fr:
        if f["dither"] and f["t"] - ultimo > 30:
            o.append(f'<line x1="{X(f["t"]):.1f}" x2="{X(f["t"]):.1f}" y1="{TS - 5}" y2="{TS + 5}" stroke="#8f7bff" stroke-width="1.5"/>')
        if f["dither"]:
            ultimo = f["t"]
    for e in eventi:
        if e["tipo"] in ("flip", "af", "lost") and t0 - 120 <= e["t"] <= t1:
            c = {"flip": "#b48bff", "af": "#4fc3ff", "lost": "#ff5d5d"}[e["tipo"]]
            lab = {"flip": "flip", "af": "AF", "lost": _("persa", "lost")}[e["tipo"]]
            x = X(max(t0, e["t"]))
            o.append(f'<line x1="{x:.1f}" x2="{x:.1f}" y1="{T1}" y2="{TS + 7}" stroke="{c}" stroke-width="1" opacity=".5" stroke-dasharray="2 3"/>'
                     f'<text x="{x:.1f}" y="{TS - 8}" text-anchor="middle" fill="{c}" font-size="10">{lab}</text>')
    passo = 1800 if t1 - t0 > 3 * 3600 else 900 if t1 - t0 > 3600 else 300
    t = (int(t0) // passo + 1) * passo
    while t < t1:
        o.append(f'<text x="{X(t):.1f}" y="{H - 8}" text-anchor="middle">{hm(t)}</text>'); t += passo
    o.append(f'<line id="cursore" x1="-10" x2="-10" y1="{T1}" y2="{TS}" stroke="#ffffff" stroke-width="1.5" opacity=".8"/>')
    o.append("</svg>")
    return "".join(o)


ANIM_JS = r"""
(function(){
const D = ANIM_DATI, LAT = ANIM_LAT * Math.PI / 180, cv = document.getElementById('cAnim');
const G = {t0: ANIM_T0, t1: ANIM_T1, L: 44, W: 1100, R: 12};
const V = {add:(a,b)=>[a[0]+b[0],a[1]+b[1],a[2]+b[2]], sub:(a,b)=>[a[0]-b[0],a[1]-b[1],a[2]-b[2]], mul:(a,s)=>[a[0]*s,a[1]*s,a[2]*s],
  dot:(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2], cross:(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]],
  norm:a=>{const l=Math.hypot(...a)||1;return [a[0]/l,a[1]/l,a[2]/l];}};
const view = {yaw:-0.65, pitch:0.32}; let i = 0, play = false, vel = 30, drag = null;
const $ = id => document.getElementById(id);
const EN = ANIM_EN;
const hm = t => new Date(t*1000).toLocaleTimeString(EN ? 'en-GB' : 'it-IT',{hour:'2-digit',minute:'2-digit'});
const n2 = (v,d=2) => v==null ? '—' : EN ? v.toFixed(d) : v.toFixed(d).replace('.',',');
function altaz(ha, dec){ const H = ha*15*Math.PI/180, d = dec*Math.PI/180;
  const sa = Math.sin(d)*Math.sin(LAT)+Math.cos(d)*Math.cos(LAT)*Math.cos(H), a = Math.asin(sa);
  const az = Math.atan2(-Math.sin(H)*Math.cos(d), Math.sin(d)*Math.cos(LAT)-Math.cos(d)*Math.sin(LAT)*Math.cos(H));
  return [a*180/Math.PI, (az*180/Math.PI+360)%360]; }
function disegna(){
  const r = cv.getBoundingClientRect(), dpr = devicePixelRatio||1; cv.width = r.width*dpr; cv.height = r.height*dpr;
  const x = cv.getContext('2d'); x.setTransform(dpr,0,0,dpr,0,0); const w = r.width, h = r.height; x.clearRect(0,0,w,h);
  const k = D[i]; const [alt, az] = altaz(k[1], k[2]);
  const freccia = (k[6]||k[8]) ? [k[6]?(k[7]==='W'?'← W ':'E → ')+k[6]+'ms':'', k[8]?(k[9]==='N'?'↑ N ':'↓ S ')+k[8]+'ms':''].filter(Boolean).join('   ') : '';
  Montatura3D.disegna(x, w, h, {alt, az, pier: k[3] ? 'West' : 'East', lat: ANIM_LAT, view, freccia,
      montatura: ANIM_MONT, tubo: ANIM_TUBO, support: ANIM_SUPPORT, counterweight: ANIM_WEIGHT, ovest: EN ? 'W' : 'O'});
  // pannello
  $('aOra').textContent = hm(k[0]); $('aLato').textContent = k[3] ? (EN ? 'West (before the flip)' : 'Ovest (prima del flip)') : (EN ? 'East (after the flip)' : 'Est (dopo il flip)');
  $('aHa').textContent = (k[1]<0?'−':'+') + Math.floor(Math.abs(k[1])) + 'h ' + String(Math.round(Math.abs(k[1])%1*60)).padStart(2,'0') + 'm';
  $('aAlt').textContent = n2(alt,1)+'° / '+n2(az,1)+'°';
  $('aRms').textContent = k[4]==null ? '—' : n2(k[4])+'"'; $('aRms').style.color = k[4]==null?'':k[4]>ANIM_SOGLIA?'#ff5d5d':k[4]>ANIM_SOGLIA*.8?'#ffb547':'#3ddc97';
  $('aDec').textContent = k[5]==null ? '—' : n2(k[5])+'"';
  $('aSl').value = i;
  const cur = document.getElementById('cursore'); if (cur) { const X = G.L + (k[0]-G.t0)/(G.t1-G.t0)*(G.W-G.L-G.R); cur.setAttribute('x1',X); cur.setAttribute('x2',X); }
}
$('aSl').max = D.length-1; $('aSl').oninput = e => { i = +e.target.value; disegna(); };
$('aPlay').onclick = () => { play = !play; $('aPlay').textContent = play ? (EN ? '❚❚ Pause' : '❚❚ Pausa') : '▶ Play'; if (play && i >= D.length-1) i = 0; };
document.querySelectorAll('#aVel button').forEach(b => b.onclick = () => { vel = +b.dataset.v; document.querySelectorAll('#aVel button').forEach(z => z.classList.toggle('on', z===b)); });
cv.onpointerdown = e => { drag = [e.clientX, e.clientY, view.yaw, view.pitch]; cv.setPointerCapture(e.pointerId); };
cv.onpointermove = e => { if (!drag) return; view.yaw = drag[2] + (e.clientX-drag[0])*.01; view.pitch = Math.max(-.2, Math.min(1.2, drag[3] + (e.clientY-drag[1])*.01)); disegna(); };
cv.onpointerup = () => drag = null;
const svg = document.querySelector('svg'); svg.style.cursor = 'pointer';
svg.onclick = e => { const r = svg.getBoundingClientRect(), X = (e.clientX - r.left) / r.width * G.W; const t = G.t0 + (X-G.L)/(G.W-G.L-G.R)*(G.t1-G.t0);
  let b = 0; D.forEach((k,j) => { if (Math.abs(k[0]-t) < Math.abs(D[b][0]-t)) b = j; }); i = b; disegna(); };
let ult = performance.now(), acc = 0, ultDis = 0;
function loop(now){
  if (play && now - ultDis < 66) { requestAnimationFrame(loop); return; }   // max ~15 disegni al secondo
  const dt = (now-ult)/1000; ult = now;
  if (play) { ultDis = now; acc += dt*vel*60; while (acc > 0 && i < D.length-1) { acc -= D[i+1][0]-D[i][0]; i++; } if (i >= D.length-1) { play = false; $('aPlay').textContent = '▶ Play'; } disegna(); }
  else acc = 0;
  requestAnimationFrame(loop); }
addEventListener('resize', disegna); disegna(); requestAnimationFrame(loop);
})();
"""


def animazione(S, fr, rm, t0, t1):
    rp = getattr(S, "replay", None)
    if not rp:
        return ""
    import bisect
    tf = [f["t"] for f in fr]
    tr = [p[0] for p in rm if p]
    rmv = [p for p in rm if p]
    dati = []
    for t, ha, dec, pier in rp:
        j = bisect.bisect_left(tf, t)
        f = fr[min(j, len(fr) - 1)] if fr else {}
        k = bisect.bisect_right(tr, t) - 1
        r = rmv[k] if k >= 0 and t - rmv[k][0] < 60 else None
        dati.append([round(t), round(ha, 4), round(dec, 2), 1 if pier == "West" else 0,
                     round(r[1], 3) if r else None, round(r[2], 3) if r else None,
                     f.get("ram", 0), f.get("rad", ""), f.get("decm", 0), f.get("decd", "")])
    replay_lat = getattr(S, "mount_lat", S.cfg.get("lat"))
    mount = S.cfg.get("montatura", "skywatcher")
    weight = S.cfg.get("counterweight", "none") if mount == "am5" else "none"
    js = (ANIM_JS.replace("ANIM_DATI", json.dumps(dati)).replace("ANIM_LAT", str(45.0 if replay_lat is None else replay_lat))
          .replace("ANIM_T0", str(t0)).replace("ANIM_T1", str(t1 + 1)).replace("ANIM_SOGLIA", str(S.cfg["soglia"]))
          .replace("ANIM_MONT", json.dumps(mount))
          .replace("ANIM_TUBO", json.dumps(S.cfg.get("tubo", "rifrattore")))
          .replace("ANIM_SUPPORT", json.dumps(S.cfg.get("support", "tripod")))
          .replace("ANIM_WEIGHT", json.dumps(weight))
          .replace("ANIM_EN", "true" if lingua.en() else "false"))
    m3d = (Path(__file__).resolve().parent / "ui" / "mount3d.js").read_text(encoding="utf-8")
    return f"""<h2>{_("La montatura durante la notte", "The mount during the night")}</h2>
<div class="anim"><canvas id="cAnim"></canvas>
<div class="apan"><div><span>{_("Ora", "Time")}</span><b id="aOra">—</b></div><div><span>{_("Lato", "Pier side")}</span><b id="aLato">—</b></div>
<div><span>{_("Angolo orario", "Hour angle")}</span><b id="aHa">—</b></div><div><span>{_("Altezza / azimut", "Altitude / azimuth")}</span><b id="aAlt">—</b></div>
<div><span>{_("RMS totale", "Total RMS")}</span><b id="aRms">—</b></div><div><span>{_("DEC media", "DEC average")}</span><b id="aDec">—</b></div></div></div>
<div class="actl"><button id="aPlay">▶ Play</button><input type="range" id="aSl" min="0" value="0">
<div class="seg" id="aVel"><button data-v="10">×600</button><button data-v="30" class="on">×1800</button><button data-v="90">×5400</button></div></div>
<p class="nota">{_("Ricostruita dal log: angolo orario, declinazione e lato registrati dall'ASIAIR a ogni avvio della guida. Trascina il disegno per girarlo, clicca sul grafico della notte per saltare a quell'ora (la riga bianca segue l'animazione).", "Rebuilt from the log: hour angle, declination and pier side recorded by the ASIAIR at every guiding start. Drag the drawing to rotate it, click the night graph to jump to that time (the white line follows the animation).")}</p>
<script>{m3d}</script><script>{js}</script>"""


def luminosita(fr):
    """Luminosita' della stella guida in % rispetto ai primi 10 minuti di ogni tratto di guida.
    Ritorna (punti [(t, %)], primo calo sotto 70% per 30 min o None)."""
    pts, seg, ult = [], [], None
    for f in fr:
        if f.get("massa") is None or f["settle"] or f["dither"] or f["mon"] != "guida":
            continue
        if ult is not None and f["t"] - ult > 60:
            seg.append([]) if seg else None
        if not seg or (ult is not None and f["t"] - ult > 60):
            seg.append([])
        seg[-1].append(f)
        ult = f["t"]
    calo = None
    for s_ in seg:
        base = [f["massa"] for f in s_ if f["t"] - s_[0]["t"] < 600]
        if len(base) < 60:
            continue
        b = sorted(base)[len(base) // 2]
        if b <= 0:
            continue
        k = 0
        while k < len(s_):                  # mediana mobile a blocchi di 2 minuti
            blocco = [f for f in s_[k:k + 60]]
            v = sorted(f["massa"] for f in blocco)[len(blocco) // 2]
            pts.append((blocco[len(blocco) // 2]["t"], v / b * 100))
            k += 60
    sotto = None
    for t, p in pts:
        if p < 70:
            sotto = sotto or t
            if t - sotto >= 1800 and calo is None:
                calo = sotto
        else:
            sotto = None
    return pts, calo


def grafico_luce(fr):
    pts, calo = luminosita(fr)
    if len(pts) < 3:
        return ""
    W, L, R, T, H = 1100, 44, 12, 10, 110
    t0, t1 = fr[0]["t"], fr[-1]["t"] + 1
    X = lambda t: L + (t - t0) / (t1 - t0) * (W - L - R)
    vmax = 130
    Y = lambda v: T + (vmax - max(0, min(vmax, v))) / vmax * H
    o = [f'<svg viewBox="0 0 {W} {T + H + 24}" xmlns="http://www.w3.org/2000/svg">']
    for v in (0, 50, 70, 100):
        fill = ' fill="#ffb547"' if v == 70 else ''
        col = "#ffb547" if v == 70 else "#2c3650"
        o.append(f'<line x1="{L}" x2="{W - R}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" stroke="{col}" stroke-dasharray="{"6 4" if v == 70 else ""}"/>'
                 f'<text x="{L - 6}" y="{Y(v) + 4:.1f}" text-anchor="end"{fill}>{v}%</text>')
    d, prev = "", None
    for t, p in pts:
        d += ("M" if prev is None or t - prev > 300 else "L") + f"{X(t):.1f},{Y(p):.1f} "
        prev = t
    o.append(f'<path d="{d}" fill="none" stroke="#9ecbff" stroke-width="2"/>')
    if calo:
        o.append(f'<line x1="{X(calo):.1f}" x2="{X(calo):.1f}" y1="{T}" y2="{T + H}" stroke="#ff5d5d" stroke-dasharray="4 3"/>'
                 f'<text x="{X(calo) + 4:.1f}" y="{T + 12}" fill="#ff5d5d">{_("possibile condensa / velatura", "possible dew / haze")}</text>')
    h = int(t0 // 3600 + 1) * 3600
    while h < t1:
        o.append(f'<text x="{X(h):.1f}" y="{T + H + 18}" text-anchor="middle">{hm(h)}</text>')
        h += 3600
    o.append("</svg>")
    nota = (_("Calo lento e costante: tipico della condensa sull'obiettivo (o di una velatura uniforme).",
              "Slow, steady drop: typical of dew on the objective (or of uniform haze).")
            if calo else _("Nessun calo prolungato sotto il 70%: niente condensa rilevata.",
                           "No lasting drop below 70%: no dew detected."))
    return ('<h2>' + _("Luminosita' della stella guida", "Guide star brightness") + '</h2>' + "".join(o) +
            '<p class="nota">' + _("100% = luminosita' dei primi 10 minuti di ogni tratto di guida.",
                                   "100% = brightness during the first 10 minutes of each guiding stretch.") + f' {nota}</p>')


def crea(S, IMG=None):
    fr = leggi_csv(S.csv)
    eventi = list(S.tutti_eventi)
    soglia = S.cfg["soglia"]
    seg = segmenti(fr)
    pz = pance(fr, soglia)
    rm = rms_mobile(fr)
    buoni = [f for f in fr if not f["dither"] and not f["settle"] and f["mon"] == "guida"]
    ra, de = sd([f["ra"] for f in buoni]), sd([f["dec"] for f in buoni])
    tot = math.hypot(ra, de)
    vals = [p[1] for p in rm if p]
    sopra = sum(1 for v in vals if v > soglia) / len(vals) * 100 if vals else 0
    n_dither = sum(1 for e in eventi if e["tipo"] == "dither")
    if not n_dither:                     # dal CSV: inizio di ogni dither
        ult = -1e9
        for f in fr:
            if f["dither"]:
                if f["t"] - ult > 30:
                    n_dither += 1
                ult = f["t"]
    t0 = fr[0]["t"] if fr else S.inizio
    t1 = fr[-1]["t"] if fr else time.time()
    ogg = S.oggetto["nome"] if S.oggetto else "—"
    w = getattr(S, "wifi", None)
    wifi_card = (f'<div class="c"><span>Wi-Fi</span><b>{w["scollegamenti"]}</b>'
                 f'<span style="text-transform:none;letter-spacing:0">{_("scollegamenti", "disconnections")} · {dur(w["offline_s"])} offline</span></div>'
                 if w is not None else "")

    # stack
    stack_html = ""
    if IMG is not None and getattr(IMG, "img", None):
        for k, tit in (("stack", "Stack live"), ("light", _("Ultimo light", "Last light"))):
            x = IMG.img.get(k)
            if x:
                info = x[1]
                cap = (_(f"{info.get('n')} pose da {info.get('esp')}s · {dur((info.get('n') or 0) * (info.get('esp') or 0))} di integrazione",
                         f"{info.get('n')} subs of {info.get('esp')}s · {dur((info.get('n') or 0) * (info.get('esp') or 0))} integration")
                       if k == "stack" else f"FWHM {n2(info.get('fwhm'), 1)}\" · {info.get('stelle')} " + _("stelle", "stars"))
                stack_html = (f'<h2>{tit}</h2><img src="data:image/jpeg;base64,{base64.b64encode(x[0]).decode()}">'
                              f'<p class="nota">{html.escape(info.get("cartella", ""))} · {cap}</p>')
                break

    # riassunto per il confronto tra serate
    rias_file = Path(S.csv).parent / "riassunti.json"
    try:
        rias = json.loads(rias_file.read_text(encoding="utf-8"))
    except Exception:
        rias = {}
    if buoni:
        rias[Path(S.csv).stem] = {"data": time.strftime("%d/%m/%Y", time.localtime(t0)), "oggetto": ogg,
                                  "ore": round((t1 - t0) / 3600, 1), "ra": round(ra, 2), "dec": round(de, 2),
                                  "tot": round(tot, 2), "pance": len(pz), "sopra": round(sopra)}
        try:
            rias_file.write_text(json.dumps(rias, indent=1, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass

    giud = (_("Ottima", "Excellent"), "#3ddc97") if tot < 0.7 else (_("Buona", "Good"), "#8bd17c") if tot < 1.0 else \
           (_("Discreta", "Fair"), "#ffb547") if tot < soglia else (_("Da migliorare", "Needs work"), "#ff5d5d")
    if len(buoni) < 5:
        giud = (_("Dati insufficienti", "Insufficient guiding data"), "#8a94a8")
    rseg = "".join(
        f'<tr><td>{hm(s["da"])}–{hm(s["a"])}</td><td>{dur(s["a"] - s["da"])}</td><td>{s["lato"]}</td>'
        f'<td class="n">{n2(s["ra"])}"</td><td class="n">{n2(s["dec"])}"</td>'
        f'<td class="n" style="color:{"#ff5d5d" if s["tot"] > soglia else "#3ddc97"}">{n2(s["tot"])}"</td></tr>' for s in seg)
    rpz = "".join(f'<tr><td>{hm(a, True)}</td><td>{dur(b - a)}</td><td class="n">{n2(m)}"</td><td>{_("verso", "towards")} {d}</td></tr>'
                  for a, b, m, d in pz) or '<tr><td colspan="4">' + _("Nessuna pancia: ottimo.", "No drifts: excellent.") + '</td></tr>'
    rev = "".join(f'<tr><td>{hm(e["t"], True)}</td><td><i style="background:{COL.get(e["tipo"], "#647089")}"></i>'
                  f'{html.escape(e["testo"])}</td></tr>' for e in eventi if e["tipo"] not in ("dither", "info")
                  or e["testo"].startswith(("Oggetto", "Target")))
    rr = "".join(f'<tr{" class=oggi" if k == Path(S.csv).stem else ""}><td>{v["data"]}</td><td>{html.escape(v["oggetto"])}</td>'
                 f'<td class="n">{n2(v["ore"], 1)}h</td><td class="n">{n2(v["ra"])}"</td><td class="n">{n2(v["dec"])}"</td>'
                 f'<td class="n">{n2(v["tot"])}"</td><td class="n">{v["pance"]}</td><td class="n">{v["sopra"]}%</td></tr>'
                 for k, v in sorted(rias.items(), reverse=True)[:12])
    leg = "".join(f'<span><i style="background:{c};opacity:.5"></i>{(NOMI_EN if lingua.en() else NOMI)[k]}</span>' for k, c in COL.items())
    giorni = (["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"] if lingua.en() else
              ["lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica"])
    data = time.strftime("%d/%m/%Y", time.localtime(t0))

    doc = f"""<!doctype html><html lang="{_('it', 'en')}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{_("Report guida", "Guiding report")} {data}</title><style>
body{{background:#07090f;color:#e7ecf5;font:14px/1.45 "Segoe UI",system-ui,sans-serif;margin:0 auto;max-width:1140px;padding:24px 20px}}
h1{{margin:0;font-size:26px}} h2{{font-size:13px;text-transform:uppercase;letter-spacing:1.5px;color:#8a94a8;margin:34px 0 10px}}
.sub{{color:#8a94a8;margin:4px 0 20px}} .g{{display:inline-block;padding:5px 14px;border-radius:99px;font-weight:700;background:{giud[1]}22;color:{giud[1]};border:1px solid {giud[1]}55}}
.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin-top:16px}}
.c{{background:#10151f;border:1px solid #1f2737;border-radius:14px;padding:12px 14px}} .c span{{font-size:11px;color:#647089;text-transform:uppercase;letter-spacing:1px}}
.c b{{display:block;font-size:24px;margin-top:2px}} svg{{width:100%;background:#0c1019;border:1px solid #1f2737;border-radius:14px}}
svg text{{fill:#647089;font-size:11px}} table{{width:100%;border-collapse:collapse}} td,th{{padding:7px 9px;border-bottom:1px solid #1a2130;text-align:left}}
th{{color:#647089;font-weight:500;font-size:12px}} .n{{text-align:right;font-variant-numeric:tabular-nums}} tr.oggi td{{background:#8b7bff14}}
.leg{{display:flex;gap:14px;flex-wrap:wrap;color:#8a94a8;font-size:12px;margin-top:8px}} .leg i,td i{{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:6px}}
img{{width:100%;border-radius:14px;border:1px solid #1f2737}} .nota{{color:#647089;font-size:12.5px}} .two{{display:grid;grid-template-columns:1fr 1fr;gap:22px}}
@media(max-width:800px){{.two{{grid-template-columns:1fr}}}}
.anim{{display:grid;grid-template-columns:1fr 260px;gap:14px;background:#0c1019;border:1px solid #1f2737;border-radius:14px;padding:10px}}
#cAnim{{width:100%;height:380px;cursor:grab;touch-action:none}} .apan{{display:flex;flex-direction:column;gap:10px;justify-content:center}}
.apan span{{display:block;font-size:11px;color:#647089;text-transform:uppercase;letter-spacing:1px}} .apan b{{font-size:20px;font-variant-numeric:tabular-nums}}
.actl{{display:flex;gap:12px;align-items:center;margin-top:10px}} .actl input{{flex:1;accent-color:#8b7bff}}
button{{background:#161c2a;color:#e7ecf5;border:1px solid #26304a;border-radius:9px;padding:7px 14px;font:inherit;cursor:pointer}}
#aPlay{{background:#8b7bff;border-color:#8b7bff;font-weight:600;min-width:96px}} .seg{{display:flex;gap:4px}} .seg button.on{{background:#26304a}}
@media(max-width:800px){{.anim{{grid-template-columns:1fr}}}}
</style></head><body>
<h1>{_("Report guida", "Guiding report")} · {html.escape(ogg)}</h1>
<div class="sub">{giorni[time.localtime(t0).tm_wday]} {data} · {_("dalle", "from")} {hm(t0)} {_("alle", "to")} {hm(t1)} · {dur(t1 - t0)} · {_("soglia", "threshold")} {n2(soglia)}"</div>
<span class="g">{giud[0]}</span>
<div class="cards">
<div class="c"><span>{_("RMS totale", "Total RMS")}</span><b>{n2(tot)}"</b></div><div class="c"><span>RA</span><b>{n2(ra)}"</b></div>
<div class="c"><span>DEC</span><b>{n2(de)}"</b></div><div class="c"><span>{_("Tempo sopra soglia", "Time above threshold")}</span><b>{sopra:.0f}%</b></div>
<div class="c"><span>{_("Pance DEC", "DEC drifts")}</span><b>{len(pz)}</b></div><div class="c"><span>Dither</span><b>{n_dither}</b></div>
<div class="c"><span>{_("Frame di guida", "Guide frames")}</span><b>{len(fr)}</b></div>{wifi_card}</div>
<h2>{_("La notte", "The night")}</h2>{grafico(fr, rm, pz, eventi, soglia)}{grafico_luce(fr)}
<div class="leg"><span><i style="background:#3ddc97"></i>{_("RMS (ultimi 50 frame, come l'app)", "RMS (last 50 frames, like the app)")}</span><span><i style="background:#ff5d5d"></i>{_("sopra soglia", "above threshold")}</span>
<span><i style="background:#ff4f8b"></i>{_("DEC media 30 s", "30 s DEC average")}</span><span><i style="background:#ff4f8b;opacity:.35"></i>{_("pancia", "drift")}</span>
<span><i style="background:#8f7bff"></i>dither</span><span><i style="background:#1a2030"></i>{_("guida ferma", "guiding stopped")}</span></div>
{animazione(S, fr, rm, t0, t1)}
<div class="two"><div><h2>{_("Tratti di guida", "Guiding stretches")}</h2><table><tr><th>{_("Orario", "Time")}</th><th>{_("Durata", "Duration")}</th><th>{_("Lato", "Side")}</th><th class="n">RA</th><th class="n">DEC</th><th class="n">Tot</th></tr>{rseg}</table>
<h2>{_("Pance in DEC — sub da controllare", "DEC drifts — subs to check")}</h2><table><tr><th>{_("Dalle", "From")}</th><th>{_("Durata", "Duration")}</th><th class="n">{_("Spostamento max", "Max shift")}</th><th></th></tr>{rpz}</table>
<p class="nota">{_("Spostamento = di quanto la stella e' scivolata in DEC (media su 30 s) rispetto al punto di aggancio. Non e' l'RMS: l'RMS misura il tremolio attorno alla media, per questo una pancia lenta lo alza poco anche se sposta la stella di 2″.",
"Shift = how far the star slid in DEC (30 s average) from the lock position. It is not the RMS: the RMS measures the jitter around the average, which is why a slow drift barely raises it even when it moves the star by 2″.")}</p></div>
<div>{stack_html}<h2>{_("Eventi", "Events")}</h2><table>{rev}</table></div></div>
<h2>{_("Confronto con le altre serate", "Comparison with other nights")}</h2><table><tr><th>{_("Data", "Date")}</th><th>{_("Oggetto", "Target")}</th><th class="n">{_("Durata", "Duration")}</th><th class="n">RA</th><th class="n">DEC</th><th class="n">Tot</th><th class="n">{_("Pance", "Drifts")}</th><th class="n">{_("Sopra soglia", "Above threshold")}</th></tr>{rr}</table>
<p class="nota">{_("RMS calcolato come l'ASIAIR (deviazione standard), esclusi dither, assestamenti, pause, flip e autofocus. Righe viola sottili nel grafico = dither. Dati:", "RMS computed like the ASIAIR (standard deviation), excluding dithers, settling, pauses, flips and autofocus. Thin purple lines in the graph = dithers. Data:")} {html.escape(Path(S.csv).name)}</p>
</body></html>"""
    out = Path(S.csv).with_name(Path(S.csv).stem.replace("sessione", "report") + ".html")
    out.write_text(doc, encoding="utf-8")
    return out
