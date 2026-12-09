"""Calcoli astronomici leggeri (precisione di qualche arcominuto: basta per pianificare)."""
import math, time

def jd(t=None):
    return (time.time() if t is None else t) / 86400.0 + 2440587.5

def lst_deg(t, lon):
    d = jd(t) - 2451545.0
    return (280.46061837 + 360.98564736629 * d + lon) % 360.0

def wrap180(x):
    return (x + 180.0) % 360.0 - 180.0

def radec_to_altaz(ra, dec, t, lat, lon):
    H = math.radians(lst_deg(t, lon) - ra)
    d, f = math.radians(dec), math.radians(lat)
    alt = math.asin(math.sin(f) * math.sin(d) + math.cos(f) * math.cos(d) * math.cos(H))
    az = math.atan2(-math.sin(H) * math.cos(d),
                    math.cos(f) * math.sin(d) - math.sin(f) * math.cos(d) * math.cos(H))
    return math.degrees(alt), math.degrees(az) % 360.0

def altaz_to_hadec(alt, az, lat):
    a, A, f = map(math.radians, (alt, az, lat))
    dec = math.asin(math.sin(f) * math.sin(a) + math.cos(f) * math.cos(a) * math.cos(A))
    H = math.atan2(-math.sin(A) * math.cos(a),
                   math.cos(f) * math.sin(a) - math.sin(f) * math.cos(a) * math.cos(A))
    return wrap180(math.degrees(H)), math.degrees(dec)

def sun_radec(t):
    d = jd(t) - 2451545.0
    g = math.radians((357.529 + 0.98560028 * d) % 360)
    q = (280.459 + 0.98564736 * d) % 360
    L = math.radians(q + 1.915 * math.sin(g) + 0.020 * math.sin(2 * g))
    e = math.radians(23.439 - 0.00000036 * d)
    ra = math.degrees(math.atan2(math.cos(e) * math.sin(L), math.cos(L))) % 360
    dec = math.degrees(math.asin(math.sin(e) * math.sin(L)))
    return ra, dec, math.degrees(L) % 360

def moon_radec(t):
    d = jd(t) - 2451545.0
    L = 218.316 + 13.176396 * d
    M = math.radians(134.963 + 13.064993 * d)
    F = math.radians(93.272 + 13.229350 * d)
    lon = math.radians((L + 6.289 * math.sin(M)) % 360)
    lat = math.radians(5.128 * math.sin(F))
    e = math.radians(23.439)
    ra = math.degrees(math.atan2(math.sin(lon) * math.cos(e) - math.tan(lat) * math.sin(e),
                                 math.cos(lon))) % 360
    dec = math.degrees(math.asin(math.sin(lat) * math.cos(e) +
                                 math.cos(lat) * math.sin(e) * math.sin(lon)))
    return ra, dec, math.degrees(lon) % 360

def moon_illum(t):
    _, _, ls = sun_radec(t)
    _, _, lm = moon_radec(t)
    el = math.radians((lm - ls) % 360)
    return (1 - math.cos(el)) / 2, (lm - ls) % 360 < 180   # frazione illuminata, crescente

def transit_time(ra, t, lon):
    """Prossimo passaggio al meridiano (o quello appena avvenuto se entro 6 h)."""
    dh = wrap180(ra - lst_deg(t, lon))          # gradi di angolo orario mancanti
    return t + dh / 15.041068 * 3600.0

def night_info(t, lat, lon, ra=None, dec=None, min_alt=30.0):
    """Curva della notte (dalle 16 alle 8), crepuscoli, Luna e oggetto."""
    lt = time.localtime(t)
    base = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, 16, 0, 0, 0, 0, -1))
    if lt.tm_hour < 12:
        base -= 86400
    pts = []
    for i in range(0, 16 * 12 + 1):
        tt = base + i * 300
        sra, sdec, _ = sun_radec(tt)
        salt, _ = radec_to_altaz(sra, sdec, tt, lat, lon)
        mra, mdec, _ = moon_radec(tt)
        malt, _ = radec_to_altaz(mra, mdec, tt, lat, lon)
        oalt = radec_to_altaz(ra, dec, tt, lat, lon)[0] if ra is not None else None
        pts.append((tt, round(salt, 1), round(malt, 1), None if oalt is None else round(oalt, 1)))
    def cross(idx, lim, down=True):
        for a, b in zip(pts, pts[1:]):
            if down and a[idx] is not None and a[idx] >= lim > b[idx]:
                return b[0]
            if not down and a[idx] is not None and a[idx] < lim <= b[idx]:
                return b[0]
        return None
    info = {"curve": pts,
            "dusk": cross(1, -18), "dawn": cross(1, -18, down=False),
            "sunset": cross(1, -0.8), "sunrise": cross(1, -0.8, down=False)}
    if ra is not None:
        info["sopra_min_da"] = cross(3, min_alt, down=False)
        info["sotto_min_alle"] = cross(3, min_alt, down=True)
    return info
