"""Offline pointing tests using synthetic ASIAIR replies and a controlled clock."""
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import astro
import webmonitor as wm


class MountTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        base = patch.object(wm.app, "BASE", self.root)
        base.start()
        self.addCleanup(base.stop)
        clock = patch.object(wm, "time", wraps=time)
        self.clock = clock.start()
        self.addCleanup(clock.stop)
        self.clock.monotonic.return_value = 100.
        self.cfg = dict(wm.DEFAULTS, keep_awake=False, voce=False)
        # Construct the state without starting a network reader or voice worker.
        self.session = wm.Session(self.root, self.cfg, Mock(), demo=False)
        self.state = self.session.state

    def reply(self, method, result):
        self.session.ingest("guida", {"jsonrpc": "2.0", "method": method, "result": result})

    def mount(self):
        return self.session.snapshot(0, 0)["mount"]

    def test_north_home_overrides_south_facing_horizontal_reply(self):
        self.reply("scope_get_location", [30, 15])
        self.reply("scope_get_horiz_coord", [30, 180])
        self.reply("scope_get_ra_dec", [7, 90, 18])
        # A horizontal reply can also arrive after the RA/Dec reply in a poll.
        self.reply("scope_get_horiz_coord", [30, 180])
        mount = self.mount()
        self.assertEqual((mount["alt"], mount["az"]), (30, 0))
        self.assertEqual(mount["pole"], "north")
        self.assertEqual(mount["source"], "equatorial")
        self.assertEqual(mount["latitude"], 30)
        self.assertEqual(self.state.pos_eq()["ra"], 105)
        self.assertFalse(self.cfg["location_set"])
        self.assertEqual(self.cfg["lat"], 0)
        self.assertEqual(self.cfg["lon"], 0)

    def test_location_can_arrive_last_and_zero_latitude_is_valid(self):
        self.reply("scope_get_ra_dec", [1, -90, 6])
        self.assertIsNone(self.state.alt)
        self.reply("scope_get_location", [-32, 20])
        self.assertEqual((self.state.alt, self.state.az, self.state.pole), (32, 180, "south"))
        self.cfg.update(location_set=True, lat=0, lon=0)
        self.state.resolve_mount()
        self.assertEqual((self.state.mount_lat, self.state.alt), (0, 0))
        self.assertEqual(self.state.az, 180)

    def test_hour_angle_wraps_midnight_and_increases_westward(self):
        self.reply("scope_get_location", [35, 12])
        # An equatorial target six sidereal hours from transit is on the horizon.
        for ra, lst, ha, az in ((3, 21, -90, 90), (21, 3, 90, 270)):
            with self.subTest(ra=ra, lst=lst):
                self.reply("scope_get_ra_dec", [ra, 0, lst])
                mount = self.mount()
                self.assertEqual(mount["ha"], ha)
                self.assertEqual(mount["ra"], 15 * ra)
                self.assertAlmostEqual(mount["alt"], 0)
                self.assertAlmostEqual(mount["az"], az)
                self.assertIsNone(mount["pole"])
        self.reply("scope_get_ra_dec", [4, 0, 4])
        self.assertAlmostEqual(self.state.alt, 55)
        self.assertAlmostEqual(self.state.az, 180)

    def test_stale_equatorial_reply_falls_back_then_expires(self):
        self.reply("scope_get_location", [35, 12])
        self.reply("scope_get_ra_dec", [1, 90, 8])
        self.clock.monotonic.return_value = 108
        self.reply("scope_get_horiz_coord", [48, -15])
        self.assertEqual(self.state.pole, "north")
        self.clock.monotonic.return_value = 111
        self.state.resolve_mount()
        mount = self.mount()
        self.assertEqual((mount["alt"], mount["az"]), (48, 345))
        self.assertEqual(mount["source"], "horizontal")
        self.assertIsNone(mount["pole"])
        self.assertIsNone(self.state.pos_eq())
        self.clock.monotonic.return_value = 119
        self.state.resolve_mount()
        mount = self.mount()
        self.assertIsNone(mount["source"])
        self.assertIsNone(mount["alt"])
        self.assertIsNone(mount["az"])
        self.assertFalse(self.state.pos_storia)

    def test_reset_clears_both_sources_and_disconnect_forgets_site(self):
        for reset in (self.state.reset_mount, lambda: self.session.link("guida", False)):
            self.reply("scope_get_location", [41, 23])
            self.reply("scope_get_pierside", "pier_west")
            self.reply("scope_get_horiz_coord", [34, 128])
            self.reply("scope_get_ra_dec", [4, 90, 22])
            self.assertTrue(self.state.pos_storia)
            reset()
            self.state.resolve_mount()
            for name in ("pier", "mount_lat", "alt", "az", "horizontal", "eq", "projected", "pole"):
                self.assertIsNone(getattr(self.state, name), name)
            self.assertFalse(self.state.pos_storia)
            self.assertIsNone(self.state.pos_eq())
            self.reply("scope_get_location", [15, 3])
            self.assertIsNone(self.state.alt)  # Never project an old target at a new site.

    def test_invalid_packets_cannot_replace_or_refresh_valid_pointing(self):
        self.reply("scope_get_location", [36, 20])
        self.reply("scope_get_ra_dec", [4, 90, 13])
        self.clock.monotonic.return_value = 108
        self.reply("scope_get_location", [95, 30])
        for args in ([9, 10], [1, 91, 8], [25, 0, 2], [False, 0, 0],
                     [2, 0, -1], [1, float("nan"), 8], None):
            self.reply("scope_get_ra_dec", args)
        self.reply("scope_get_horiz_coord", [111, 180])
        self.assertEqual((self.state.alt, self.state.pole), (36, "north"))
        self.clock.monotonic.return_value = 111
        self.state.resolve_mount()
        self.assertIsNone(self.state.alt)

    def test_unknown_side_at_home_clears_previous_side(self):
        self.reply("scope_get_pierside", "pier_west")
        self.reply("scope_get_location", [30, 15])
        self.reply("scope_get_ra_dec", [7, 90, 18])
        self.reply("scope_get_pierside", "pier_unknown")
        self.assertIsNone(self.mount()["pier"])
        self.assertEqual(self.mount()["pole"], "north")

    def test_demo_retains_horizontal_pointing(self):
        demo = wm.Session(self.root, self.cfg, Mock(), demo=True)
        demo.simulate(time.time())
        mount = demo.snapshot(0, 0)["mount"]
        self.assertEqual(mount["source"], "horizontal")
        self.assertIsNone(mount["pole"])
        self.assertEqual((mount["alt"], mount["az"]), (52, 180.2))
        self.assertEqual(mount["latitude"], 45)
        alt, az = astro.hadec_to_altaz(mount["ha"], mount["dec"], mount["latitude"])
        self.assertAlmostEqual(alt, mount["alt"])
        self.assertAlmostEqual(az, mount["az"])

    def test_report_replay_uses_hours_while_dashboard_uses_degrees(self):
        self.reply("scope_get_location", [35, 10])
        self.reply("scope_get_pierside", "pier_east")
        self.reply("scope_get_ra_dec", [23, 22, 2])
        with patch.object(self.session.done, "wait", side_effect=lambda _: self.session.done.set()):
            self.session.loop()  # One synchronous tick without starting any feeds.
        self.assertEqual(self.mount()["ha"], 45)
        self.assertEqual(self.state.replay[0][1:], (3, 22, "East"))

    @unittest.skipUnless(shutil.which("node"), "Node.js is required for the canvas geometry tests")
    def test_mount_axes(self):
        subprocess.run(["node", str(Path(__file__).with_name("mount_axes.cjs"))],
                       check=True, timeout=10)


if __name__ == "__main__":
    unittest.main()
