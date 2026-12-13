"""Calcoli astronomici leggeri (precisione di qualche arcominuto: basta per pianificare)."""
import math, time
from functools import lru_cache

def jd(t=None):
    return (time.time() if t is None else t) / 86400.0 + 2440587.5

def lst_deg(t, lon):
    d = jd(t) - 2451545.0
    return (280.46061837 + 360.98564736629 * d + lon) % 360.0

def wrap180(x):
    return (x + 180.0) % 360.0 - 180.0

def radec_to_altaz(ra, dec, t, lat, lon):
    return hadec_to_altaz(lst_deg(t, lon) - ra, dec, lat)

def hadec_to_altaz(ha, dec, lat):
    """Degrees. Positive hour angles point west, azimuth runs north through east."""
    if abs(dec) == 90:
        return (lat, 0.0) if dec > 0 else (-lat, 180.0)
    H = math.radians(ha)
    d, f = math.radians(dec), math.radians(lat)
    alt = math.asin(max(-1, min(1, math.sin(f) * math.sin(d) + math.cos(f) * math.cos(d) * math.cos(H))))
    az = math.atan2(-math.sin(H) * math.cos(d),
                    math.cos(f) * math.sin(d) - math.sin(f) * math.cos(d) * math.cos(H))
    return math.degrees(alt), math.degrees(az) % 360.0

def altaz_to_hadec(alt, az, lat):
    a, A, f = map(math.radians, (alt, az, lat))
    dec = math.asin(max(-1, min(1, math.sin(f) * math.sin(a) + math.cos(f) * math.cos(a) * math.cos(A))))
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

@lru_cache(maxsize=1)
def _moon_vector(t):
    """Equatorial vector of date in km and ecliptic longitude in degrees.

    Truncated lunar series from Meeus, Astronomical Algorithms, ch. 47.
    Keep the largest perturbations in longitude, latitude and distance.
    The fixed TT−UTC offset is a planning approximation for modern dates.
    """
    rad, sin, cos = math.radians, math.sin, math.cos
    T = (jd(t + 69.184) - 2451545.0) / 36525
    L = rad((218.316448 + 481267.881234*T - .001579*T*T) % 360)
    D = rad((297.850192 + 445267.111403*T - .001882*T*T) % 360)
    M = rad((357.529109 + 35999.050291*T - .000154*T*T) % 360)  # solar anomaly
    m = rad((134.963396 + 477198.867506*T + .008741*T*T) % 360)  # lunar anomaly
    F = rad((93.272095 + 483202.017523*T - .003654*T*T) % 360)
    E = 1 - .002516*T - .0000074*T*T
    node = rad(125.045 - 1934.136*T)
    lon = L + rad(
        6.288774*sin(m) + 1.274027*sin(2*D-m) + .658314*sin(2*D) + .213618*sin(2*m)
        - .185116*E*sin(M) - .114332*sin(2*F) + .058793*sin(2*D-2*m)
        + .057066*E*sin(2*D-M-m) + .053322*sin(2*D+m) + .045758*E*sin(2*D-M)
        - .040923*E*sin(M-m) - .034720*sin(D) - .030383*E*sin(M+m)
        + .015327*sin(2*D-2*F) - .012528*sin(m+2*F) + .010980*sin(m-2*F)
        + .010675*sin(4*D-m) + .010034*sin(3*m) + .008548*sin(4*D-2*m)
        - .007888*E*sin(2*D+M-m) - .006766*E*sin(2*D+M) - .005163*sin(D-m)
        + .004987*E*sin(D+M) + .004036*E*sin(2*D-M+m) + .003994*sin(2*D+2*m)
        + .003861*sin(4*D) + .003665*sin(2*D-3*m) - .002689*E*sin(M-2*m)
        - .002602*sin(2*D-m+2*F) + .002390*E*sin(2*D-M-2*m)
        + .003958*sin(rad(119.75 + 131.849*T)) + .001962*sin(L-F) - .00478*sin(node))
    lat = rad(
        5.128122*sin(F) + .280602*sin(m+F) + .277693*sin(m-F) + .173237*sin(2*D-F)
        + .055413*sin(2*D-m+F) + .046271*sin(2*D-m-F) + .032573*sin(2*D+F)
        + .017198*sin(2*m+F) + .009266*sin(2*D+m-F) + .008822*sin(2*m-F)
        + .008216*E*sin(2*D-M-F) + .004324*sin(2*D-2*m-F) + .004200*sin(2*D+m+F)
        - .003359*E*sin(2*D+M-F) + .002463*E*sin(2*D-M-m+F) + .002211*E*sin(2*D-M+F)
        + .002065*E*sin(2*D-M-m-F) - .001870*E*sin(M-m-F) - .002235*sin(L))
    distance = (385000.56 - 20905*cos(m) - 3699*cos(2*D-m) - 2956*cos(2*D)
                - 570*cos(2*m) + 246*cos(2*D-2*m) - 205*cos(2*D-M) - 171*cos(2*D+m)
                - 152*cos(2*D-M-m) - 130*cos(M-m) + 109*cos(D) + 105*cos(M+m))
    eps = rad(23.439291 - .013004*T + .00256*cos(node))
    x = distance*cos(lat)*cos(lon)
    y = distance*cos(lat)*sin(lon)
    z = distance*sin(lat)
    return x, y*cos(eps) - z*sin(eps), y*sin(eps) + z*cos(eps), math.degrees(lon) % 360


def moon_radec(t, *, lat=None, lst=None):
    """RA, Dec and geocentric ecliptic longitude, all in degrees.

    Supply geodetic latitude and local sidereal angle (degrees) for the
    topocentric RA and Dec of the Moon's center, without refraction.
    """
    x, y, z, lon = _moon_vector(t)
    if lat is not None and lst is not None:
        # Subtract the observer's WGS84 position at sea level. Parallax can
        # approach a degree near the horizon, large enough to matter here.
        phi, theta = math.radians(lat), math.radians(lst)
        e2 = .00669437999014
        n = 6378.137 / math.sqrt(1 - e2 * math.sin(phi)**2)
        x -= n * math.cos(phi) * math.cos(theta)
        y -= n * math.cos(phi) * math.sin(theta)
        z -= n * (1 - e2) * math.sin(phi)
    return math.degrees(math.atan2(y, x)) % 360, math.degrees(math.atan2(z, math.hypot(x, y))), lon


def separation_deg(ra1, dec1, ra2, dec2):
    """Great-circle angle in degrees, stable near coincidence and antipodes."""
    a, b, delta = map(math.radians, (dec1, dec2, ra2 - ra1))
    east = math.cos(b) * math.sin(delta)
    north = math.cos(a) * math.sin(b) - math.sin(a) * math.cos(b) * math.cos(delta)
    along = math.sin(a) * math.sin(b) + math.cos(a) * math.cos(b) * math.cos(delta)
    return math.degrees(math.atan2(math.hypot(east, north), along))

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
