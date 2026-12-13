"""Exercise the monitor with timestamped data only. No sockets or audio."""

import unittest
from collections import deque
from types import SimpleNamespace

import lingua
from flip_watch import FlipWatch


class FlipWatchTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(lingua.imposta, lingua.LINGUA)
        lingua.imposta("en")
        self.events = []
        self.voice = []
        self.s = SimpleNamespace(
            pier="East", connesso_guida=True, connesso_camera=True, giu={},
            pausa=False, flip_manuale=None, app_state="Guiding", lost=False,
            af=None, calib_da=None, frame=deque(maxlen=900),
            evento=lambda text, kind: self.events.append((kind, text)),
            voce=SimpleNamespace(di=lambda text, sound: self.voice.append((text, sound))),
        )
        self.watch = FlipWatch()
        self.tick(0)

    def tick(self, now, **updates):
        vars(self.s).update(updates)
        self.watch.tick(self.s, now)

    def samples(self, start, stop, **flags):
        for t in range(start, stop + 1, 2):
            self.s.frame.append(dict(t=t, **flags))
            self.tick(t)

    def kinds(self):
        return [kind for kind, _ in self.events]

    def test_change_and_confirm_once_after_thirty_seconds_of_samples(self):
        self.samples(0, 30)
        self.tick(31, pier="West")
        self.samples(32, 60)
        self.tick(61)
        self.assertEqual(self.kinds(), ["flip"])
        self.assertIn("Possible", self.voice[0][0])
        self.samples(62, 124)
        self.assertEqual(self.kinds(), ["flip", "ok"])
        self.assertEqual([text for text, _ in self.voice],
                         [text for _, text in self.events])
        self.tick(125, pier="East")
        self.assertEqual(self.kinds(), ["flip", "ok", "flip"])

    def test_unknown_is_not_a_side_and_a_gap_needs_new_samples(self):
        self.tick(1, pier="Unknown")
        self.tick(2, pier="East")
        self.assertFalse(self.voice)
        self.tick(3, pier="West")
        self.samples(4, 26)
        self.tick(40)  # The last frame is stale.
        self.samples(42, 70)
        self.assertEqual(self.kinds(), ["flip"])
        self.samples(72, 72)
        self.assertEqual(self.kinds(), ["flip", "ok"])

    def test_interruptions_restart_the_confirmation_window(self):
        self.tick(1, pier="West")
        self.samples(2, 30)
        self.tick(31, lost=True)
        self.tick(32, lost=False)
        self.samples(32, 60)
        self.tick(61, af=61)
        self.tick(62, af=None)
        self.samples(62, 90)
        self.tick(91, calib_da=91)
        self.tick(92, calib_da=None)
        self.samples(92, 120)
        self.tick(121, app_state="Paused")
        self.tick(122, app_state="Guiding")
        self.samples(122, 150)
        self.samples(152, 152, settle=1)
        self.samples(154, 182)
        self.samples(184, 184, dither=1)
        self.samples(186, 214)
        self.assertEqual(self.kinds(), ["flip"])
        self.samples(216, 216)
        self.assertEqual(self.kinds(), ["flip", "ok"])

    def test_manual_and_paused_sessions_do_not_duplicate_or_replay(self):
        self.tick(1, flip_manuale={}, pier="West")
        self.tick(2, flip_manuale=None)
        self.tick(3, pausa=True, pier="East")
        self.tick(4, pausa=False)
        self.samples(5, 65)
        self.assertFalse(self.voice)
        self.tick(66, pier="West")
        self.tick(67, flip_manuale={})
        self.tick(68, flip_manuale=None)
        self.samples(69, 129)
        self.assertEqual(self.kinds(), ["flip"])

    def test_disconnect_cancels_pending_and_reconnect_sets_baseline(self):
        self.tick(1, pier="West")
        self.tick(2, connesso_guida=False, giu={"guida": [2, False]})
        self.tick(6, connesso_guida=True, giu={}, pier=None)
        self.tick(7, pier="East")
        self.samples(8, 68)
        self.assertEqual(self.kinds(), ["flip"])
        self.assertEqual(len(self.voice), 1)

    def test_timeout_warns_once_and_does_not_claim_success(self):
        self.tick(1, pier="West", app_state="Stopped")
        self.tick(600)
        self.assertEqual(self.kinds(), ["flip"])
        self.tick(601)
        self.tick(602, app_state="Guiding")
        self.samples(604, 640)
        self.assertEqual(self.kinds(), ["flip", "warn"])
        self.assertEqual(self.voice[-1][1], "bip")

    def test_only_established_links_warn_and_short_outages_stay_quiet(self):
        self.tick(1, connesso_guida=False, connesso_camera=False)
        self.tick(200)
        self.tick(201, connesso_guida=True, connesso_camera=True)
        self.tick(202, connesso_camera=False, giu={"camera": [202, False]})
        self.tick(261)
        self.tick(262, connesso_camera=True, giu={})
        self.assertFalse(self.voice)

    def test_simultaneous_outages_then_independent_recoveries(self):
        outages = {"guida": [1, False], "camera": [1, False]}
        self.tick(1, connesso_guida=False, connesso_camera=False, giu=outages)
        self.tick(60)
        self.assertFalse(self.voice)
        self.tick(61)
        self.tick(120)
        self.assertEqual(len(self.voice), 1)
        self.assertIn("Guiding", self.voice[0][0])
        self.assertIn("Camera", self.voice[0][0])
        self.assertEqual(outages, {"guida": [1, False], "camera": [1, False]})
        self.tick(121, connesso_camera=True, giu={"guida": [1, True]})
        self.tick(122, connesso_guida=True, giu={})
        self.tick(123)
        self.assertEqual(len(self.voice), 3)
        self.assertIn("Camera connection restored", self.voice[1][0])
        self.assertIn("Guiding connection restored", self.voice[2][0])
        self.assertFalse(self.events)  # The original connection logger owns these.

    def test_outage_during_pause_and_italian_voice(self):
        lingua.imposta("it")
        self.tick(1, pausa=True, connesso_camera=False, giu={"camera": [1, False]})
        self.tick(65)
        self.assertFalse(self.voice)
        self.tick(66, pausa=False)
        self.assertIn("Collegamento camera", self.voice[0][0])
        self.tick(67, connesso_camera=True, giu={})
        self.assertIn("ripristinato", self.voice[1][0])
        self.tick(68, pier="West")
        self.assertIn("montatura", self.voice[2][0])


if __name__ == "__main__":
    unittest.main()
