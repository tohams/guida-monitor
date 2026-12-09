"""Sviluppo dei light (FIT) e stack live: debayer superpixel, allineamento per correlazione di fase,
somma, stretch automatico. Serve: pip install numpy pillow"""
import io
import numpy as np
from PIL import Image


def leggi_fit(dati):
    """FITS semplice a 16 bit (come lo salva l'ASIAIR). Restituisce (immagine, header)."""
    h, pos = {}, 0
    while True:
        blocco = dati[pos:pos + 2880].decode("ascii", "replace")
        pos += 2880
        fine = False
        for i in range(0, 2880, 80):
            card = blocco[i:i + 80]
            k = card[:8].strip()
            if k == "END":
                fine = True
                break
            if card[8:10] == "= ":
                v = card[10:].split("/")[0].strip().strip("'").strip()
                h[k] = v
        if fine:
            break
    w, hh, bp = int(h["NAXIS1"]), int(h["NAXIS2"]), int(h["BITPIX"])
    tipo = {16: ">i2", 8: "u1", 32: ">i4", -32: ">f4"}[bp]
    n = w * hh
    a = np.frombuffer(dati, dtype=tipo, count=n, offset=pos).astype(np.float32).reshape(hh, w)
    a = a * float(h.get("BSCALE", 1)) + float(h.get("BZERO", 0))
    return a, h


def debayer(a, pattern="RGGB"):
    """Superpixel 2x2 -> RGB a meta' risoluzione (veloce e senza artefatti)."""
    p = (pattern or "RGGB").upper()[:4]
    hh, w = a.shape[0] // 2 * 2, a.shape[1] // 2 * 2
    a = a[:hh, :w]
    q = {(0, 0): a[0::2, 0::2], (0, 1): a[0::2, 1::2], (1, 0): a[1::2, 0::2], (1, 1): a[1::2, 1::2]}
    pos = [(0, 0), (0, 1), (1, 0), (1, 1)]
    r = next(q[x] for c, x in zip(p, pos) if c == "R")
    b = next(q[x] for c, x in zip(p, pos) if c == "B")
    gs = [q[x] for c, x in zip(p, pos) if c == "G"]
    g = (gs[0] + gs[1]) / 2 if len(gs) == 2 else gs[0]
    return np.stack([r, g, b], axis=-1)


def _lum_ridotta(rgb, f=1):
    l = rgb.mean(axis=-1)
    hh, w = l.shape[0] // f * f, l.shape[1] // f * f
    l = l[:hh, :w].reshape(hh // f, f, w // f, f).mean(axis=(1, 3))
    l = l - np.median(l)
    s = np.percentile(l, 99.5)
    return np.clip(l, 0, s if s > 0 else 1)          # solo le stelle, senza il fondo


def spostamento(ref, img):
    """Correlazione di fase: (dy, dx, qualita'). Prova anche l'immagine ruotata di 180 (dopo il flip)."""
    F1 = np.fft.rfft2(ref)
    best = None
    for rot in (False, True):
        b = img[::-1, ::-1] if rot else img
        F2 = np.fft.rfft2(b)
        R = F1 * np.conj(F2)
        R /= np.abs(R) + 1e-9
        c = np.fft.irfft2(R, s=ref.shape)
        i = np.unravel_index(np.argmax(c), c.shape)
        picco = c[i] / (c.std() + 1e-9)
        dy, dx = i[0], i[1]
        if dy > ref.shape[0] // 2:
            dy -= ref.shape[0]
        if dx > ref.shape[1] // 2:
            dx -= ref.shape[1]
        if best is None or picco > best[2]:
            best = (dy, dx, picco, rot)
    return best


def trasla(a, dy, dx):
    out = np.zeros_like(a)
    H, W = a.shape[:2]
    ys, yd = (slice(0, H - dy), slice(dy, H)) if dy >= 0 else (slice(-dy, H), slice(0, H + dy))
    xs, xd = (slice(0, W - dx), slice(dx, W)) if dx >= 0 else (slice(-dx, W), slice(0, W + dx))
    out[yd, xd] = a[ys, xs]
    return out


def stretch(rgb, larghezza=1600):
    """Stretch automatico tipo STF: fondo neutro, mediana portata a ~0,2."""
    x = rgb.astype(np.float32)
    out = np.empty_like(x)
    for c in range(3):
        ch = x[..., c]
        sub = ch[::4, ::4]
        med = np.median(sub)
        mad = np.median(np.abs(sub - med)) * 1.4826 + 1e-6
        lo = med - 2.8 * mad
        hi = np.percentile(sub, 99.95)
        v = np.clip((ch - lo) / max(hi - lo, 1e-6), 0, 1)
        mv = np.clip((med - lo) / max(hi - lo, 1e-6), 1e-4, 0.99)
        t = 0.2   # funzione di trasferimento dei mezzitoni: mv -> t
        m = mv * (t - 1) / (2 * t * mv - t - mv)
        out[..., c] = (m - 1) * v / ((2 * m - 1) * v - m)
    img = Image.fromarray((np.clip(out, 0, 1) * 255).astype(np.uint8))
    if img.width > larghezza:
        img = img.resize((larghezza, round(img.height * larghezza / img.width)), Image.LANCZOS)
    b = io.BytesIO()
    img.save(b, "JPEG", quality=88)
    return b.getvalue()


def stelle_hfr(rgb):
    """Stima veloce: numero di stelle e FWHM mediana (pixel del superpixel)."""
    l = rgb.mean(axis=-1)
    med = np.median(l[::4, ::4])
    mad = np.median(np.abs(l[::4, ::4] - med)) * 1.4826 + 1e-6
    soglia = med + 8 * mad
    picchi = (l > soglia)
    # massimi locali 5x5
    from numpy.lib.stride_tricks import sliding_window_view
    pad = np.pad(l, 2, mode="edge")
    mx = sliding_window_view(pad, (5, 5)).max(axis=(2, 3))
    ys, xs = np.nonzero(picchi & (l == mx))
    if len(ys) == 0:
        return 0, None
    ordine = np.argsort(-l[ys, xs])[:300]
    fwhm = []
    for y, x in zip(ys[ordine], xs[ordine]):
        if 6 <= y < l.shape[0] - 6 and 6 <= x < l.shape[1] - 6:
            cut = l[y - 6:y + 7, x - 6:x + 7] - med
            if cut.max() + med > 0.95 * 65535:
                continue    # satura
            mezzo = cut.max() / 2
            area = (cut > mezzo).sum()
            fwhm.append(2 * np.sqrt(area / np.pi))
    return len(ys), (float(np.median(fwhm)) if fwhm else None)


class Stack:
    def __init__(self):
        self.reset(None)

    def reset(self, nome):
        self.nome = nome
        self.somma = None
        self.ref = None
        self.n = 0
        self.scartati = 0
        self.file = set()

    def aggiungi(self, rgb):
        """Restituisce (accettato, info)."""
        lum = _lum_ridotta(rgb)
        if self.somma is None:
            self.somma, self.ref, self.n = rgb.astype(np.float32), lum, 1
            return True, "primo frame"
        dy, dx, q, rot = spostamento(self.ref, lum)
        if q < 8:
            self.scartati += 1
            return False, f"non allineabile (qualita' {q:.1f})"
        if rot:
            rgb = rgb[::-1, ::-1]
        rgb = trasla(rgb, int(dy), int(dx))
        self.somma += rgb
        self.n += 1
        return True, f"spostamento {dx:+d},{dy:+d} px" + (" (ruotato 180, dopo il flip)" if rot else "")

    def immagine(self):
        return None if self.somma is None else self.somma / self.n
