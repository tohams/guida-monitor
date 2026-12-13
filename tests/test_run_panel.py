"""Synthetic ASIAIR traffic through the Mac session, with no external devices or audio."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import webmonitor as wm


class RunPanelTests(unittest.TestCase):
    ip = "192.168.42.23"

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.mock(wm.app, "BASE", self.root)
        self.mock(wm.lingua, "LINGUA", "en")
        self.mock(wm, "MacVoice")
        self.mock(wm.Stream, "start")  # No network readers.
        self.mock(wm.Session, "loop", lambda session: None)  # Drive alert ticks ourselves.
        self.clock = self.mock(wm.time, "time", return_value=1800000000.)
        self.monitor = wm.Monitor(self.root)
        self.addCleanup(lambda: self.monitor.close())
        self.monitor.command("settings", {"keep_awake": False, "lost_conferma_s": 5})
        self.monitor.command("start", {"ip": self.ip})

    def mock(self, *args, **kwargs):
        p = patch.object(*args, **kwargs)
        self.addCleanup(p.stop)
        return p.start()

    def camera(self, kind, **fields):
        self.monitor.session.ingest("camera", dict(Event=kind, **fields))

    def snap(self):
        return self.monitor.session.snapshot(0, 0)

    def expose(self):
        self.camera("Sequence", state="start", target={"current_name": "Test field"})
        self.camera("Sequence", state="frame_start",
                    frame_summary={"current_index": 4, "complete_num": 3, "total": 18})
        self.camera("Exposure", state="start", page="autosave", exp_us=120000000, gain=80)
        return self.snap()["run"]

    def test_looping_and_guide_frames_do_not_advance_autorun_or_suppress_alerts(self):
        session = self.monitor.session
        session.ingest("guida", dict(jsonrpc="2.0", method="get_app_state", result="Looping"))
        self.assertIsNone(self.snap()["run"])
        run = self.expose()
        self.assertEqual(self.snap()["app_state"], "Looping")
        self.assertEqual(run["mode"], "Autorun")
        self.assertEqual((run["state"], run["duration"], run["gain"]), ("exposing", 120, 80))
        self.assertEqual((run["frame"], run["completed"], run["total"]), (4, 3, 18))
        for _ in range(8):
            session.ingest("guida", dict(Event="GuideStep", RADistanceRaw=.2))
        self.assertEqual(self.snap()["n"], 8)
        self.assertEqual(self.snap()["run"], run)
        self.monitor.voice.di.assert_not_called()
        session.ingest("guida", dict(Event="StarLost"))
        session.state.passo()
        self.clock.return_value += 6
        session.state.passo()
        self.assertEqual(self.monitor.voice.di.call_args.args[-1], "sirena")
        self.assertEqual(self.snap()["run"], run)
        session.link("guida", False)
        self.assertEqual(self.snap()["run"], run)

    def test_camera_reconnect_needs_new_progress(self):
        self.expose()
        self.monitor.session.link("camera", False)
        self.assertIsNone(self.snap()["run"])
        self.assertFalse(self.snap()["camera"])
        self.camera("Temperature", value=-10)
        self.assertTrue(self.snap()["conn"]["camera"])
        self.assertIsNone(self.snap()["run"])

    def test_demo_never_hands_off_its_exposure_to_a_live_session(self):
        self.monitor.command("end", {"session": self.monitor.session.id})
        self.monitor.command("start", {"demo": True})
        self.expose()
        self.monitor.close()
        self.assertFalse(self.monitor.handoff.exists())
        self.monitor = wm.Monitor(self.root)
        self.assertIsNone(self.monitor.session)

    def test_ignore_unrelated_exposures_and_keep_lost_star_timing(self):
        run = self.expose()
        for fields in ({"page": "preview"}, {"page": "focus"}, {"tag": "plate_solve"},
                       {"page": "guide"}):
            with self.subTest(**fields):
                self.clock.return_value += 2
                self.camera("Exposure", state="start", exp_us=500000, gain=15, **fields)
                self.assertEqual(self.snap()["run"], run)
                self.camera("Exposure", state="complete", **fields)
                self.assertEqual(self.snap()["run"], run)
                self.assertEqual(self.snap()["camera"]["posa_inizio"], run["started"])
        self.camera("Exposure", state="complete", page="autosave")
        self.assertEqual(self.snap()["run"]["state"], "between")
        self.assertIsNone(self.snap()["camera"]["posa_inizio"])

    def restart(self, delay, *, change_ip=False):
        self.monitor.close()
        self.assertTrue(self.monitor.handoff.exists())
        if change_ip:
            settings = json.loads(self.monitor.config.read_text())
            settings["settings"]["ip"] = "192.168.42.24"
            wm.atomic_json(self.monitor.config, settings)
        self.clock.return_value += delay
        self.monitor = wm.Monitor(self.root)
        self.assertFalse(self.monitor.handoff.exists())
        self.assertIsNone(self.snap()["run"])  # Wait for this camera to reconnect.
        self.camera("Temperature", value=-9)
        return self.snap()["run"]

    def test_recent_same_device_handoff_preserves_original_start_and_counts(self):
        before = self.expose()
        self.clock.return_value += 52
        after = self.restart(19)
        self.assertTrue(after["resumed"])
        for field in ("started", "run_started", "duration", "gain", "mode", "state", "target",
                      "frame", "completed", "total"):
            self.assertEqual(after[field], before[field], field)
        self.assertEqual(self.snap()["camera"]["posa_inizio"], before["started"])
        self.camera("Sequence", state="frame_complete",
                    frame_summary={"current_index": 5, "complete_num": 4, "total": 18})
        self.assertFalse(self.snap()["run"]["resumed"])
        self.assertEqual(self.snap()["run"]["completed"], 4)

    def test_new_device_cannot_inherit_previous_exposure(self):
        self.expose()
        self.assertIsNone(self.restart(1, change_ip=True))

    def test_handoff_expires_at_twenty_seconds(self):
        self.expose()
        self.assertIsNone(self.restart(20))

    def test_exposure_ending_during_restart_is_not_replayed(self):
        self.expose()
        self.clock.return_value += 118
        self.assertIsNone(self.restart(3))

    def test_explicit_end_session_does_not_resume(self):
        self.expose()
        self.monitor.command("end", {"session": self.monitor.session.id})
        self.monitor.close()
        self.assertFalse(self.monitor.handoff.exists())
        self.monitor = wm.Monitor(self.root)
        self.assertIsNone(self.monitor.session)


if __name__ == "__main__":
    unittest.main()
