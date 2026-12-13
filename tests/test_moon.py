"""Offline tests for lunar separation. No device, voice or network is used."""
from datetime import datetime
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import astro
import webmonitor as wm


# NASA/JPL Horizons DE441 observer tables, Moon (301), airless apparent
# RA/Dec and local apparent sidereal time, quantities 2,4,7. All synthetic
# sites have longitude 0° and elevation 0 km. Times are UTC.
# https://ssd-api.jpl.nasa.gov/doc/horizons.html
# Date/time, latitude (deg), LST (hours), RA (deg), Dec (deg), altitude (deg).
REFERENCES = (
    ("2024-08-22T00:00", -60, 22.0529122524,   1.043578948,   0.580289677, 25.032048219),
    ("2025-03-17T06:00",  45, 17.6713318551, 205.616596903, -14.522208057,  9.821933469),
    ("2026-12-13T12:00",   0, 17.4793124004, 313.295862410, -19.038849840, 36.408099739),
    ("2026-12-13T00:00",   0,  5.4464570504, 305.937027058, -20.614596063, -42.109456172),
)


def utc(stamp):
    return datetime.fromisoformat(stamp + "+00:00").timestamp()


class MoonTests(unittest.TestCase):
    def test_apparent_position_matches_horizons_in_both_hemispheres(self):
        for stamp, lat, lst, ra, dec, alt in REFERENCES:
            with self.subTest(stamp=stamp):
                now = utc(stamp)
                a, d, _ = astro.moon_radec(now, lat=lat, lst=15 * lst)
                self.assertLess(astro.separation_deg(a, d, ra, dec), .03)
                elevation, _ = astro.hadec_to_altaz(15 * lst - a, d, lat)
                self.assertAlmostEqual(elevation, alt, delta=.03)
                # These cases need the observer correction even below the horizon.
                self.assertGreater(astro.separation_deg(*astro.moon_radec(now)[:2], ra, dec), .6)

    def test_great_circle_geometry(self):
        for a, d, b, e, angle in (
            (10, 32, 10, 32, 0), (359, 0, 1, 0, 2), (10, 32, 190, -32, 180),
            (0, 90, 120, 45, 45), (0, 60, 180, 60, 60), (13, 0, 13.000001, 0, .000001),
        ):
            with self.subTest(point=(a, d, b, e)):
                self.assertAlmostEqual(astro.separation_deg(a, d, b, e), angle, places=9)
                self.assertAlmostEqual(astro.separation_deg(b, e, a, d), angle, places=9)


class MoonSessionTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        stamp, self.lat, self.lst, self.ra, self.dec, self.alt = REFERENCES[1]
        self.now = utc(stamp)
        for p in (patch.object(wm.app, "BASE", root),
                  patch.object(wm.time, "time", return_value=self.now)):
            p.start()
            self.addCleanup(p.stop)
        clock = patch.object(wm.time, "monotonic", return_value=100)
        self.monotonic = clock.start()
        self.addCleanup(clock.stop)
        self.cfg = dict(wm.DEFAULTS, keep_awake=False, voce=False)
        self.session = wm.Session(root, self.cfg, Mock(), demo=False)

    def send(self, method, *values):
        self.session.ingest("guida", dict(jsonrpc="2.0", method=method, result=list(values)))

    def moon(self):
        return self.session.snapshot(0, 0)["luna"]

    def test_live_pointing_without_a_saved_observing_site(self):
        self.assertIsNone(self.moon()["separation_deg"])
        self.send("scope_get_ra_dec", self.ra / 15, self.dec, self.lst)
        self.assertIsNone(self.moon()["separation_deg"])
        # The telescope's LST already accounts for longitude. Other location
        # fields do not need to be saved or sent to a remote ephemeris.
        self.send("scope_get_location", self.lat, 15)
        self.send("scope_get_horiz_coord", 12, 220)
        self.assertLess(self.moon()["separation_deg"], .03)
        self.assertAlmostEqual(self.moon()["alt"], self.alt, delta=.03)
        self.assertFalse(self.cfg["location_set"])
        self.send("scope_get_ra_dec", self.ra / 15, self.dec + 40, self.lst)
        self.assertAlmostEqual(self.moon()["separation_deg"], 40, delta=.03)
        self.send("scope_get_ra_dec", 4, 90, self.lst)
        self.assertAlmostEqual(self.moon()["separation_deg"], 90 - self.dec, delta=.03)
        self.session.link("guida", False)
        self.assertIsNone(self.moon()["separation_deg"])

    def test_horizontal_fallback_requires_site_and_fresh_data(self):
        self.send("scope_get_horiz_coord", self.alt, 237.790211006)
        self.assertIsNone(self.moon()["separation_deg"])
        self.cfg.update(location_set=True, lat=self.lat, lon=0)
        self.assertLess(self.moon()["separation_deg"], .03)
        self.monotonic.return_value += 11
        self.assertIsNone(self.moon()["separation_deg"])

    def test_no_last_known_separation_when_equatorial_data_goes_stale(self):
        self.send("scope_get_location", self.lat, 0)
        self.send("scope_get_ra_dec", self.ra / 15, self.dec, self.lst)
        self.assertIsNotNone(self.moon()["separation_deg"])
        self.monotonic.return_value += 11
        self.assertIsNone(self.moon()["separation_deg"])


if __name__ == "__main__":
    unittest.main()
