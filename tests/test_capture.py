"""Fictitious camera messages. No network, files or clock needed."""
import json
import unittest

from capture import Capture


def sequence(action, completed, in_group, group=2):
    return dict(Event="Sequence", state=action, frame=completed, total_frame=15,
                target=dict(current_name="Example Nebula",
                            seq=dict(current_type="light", current_index=group, total=3,
                                     frame=dict(current_index=in_group + 1,
                                                complete_num=in_group, total=5))),
                frame_summary=dict(current_index=completed + 1, complete_num=completed, total=15))


class CaptureTest(unittest.TestCase):
    def setUp(self):
        self.capture = Capture()
        self.send = self.capture.ingest
        self.read = self.capture.snapshot

    def test_frame_lifecycle(self):
        self.assertIsNone(self.read(100))
        self.send(dict(Event="Sequence", state="start"), 100)
        self.send(dict(Event="WheelMove", state="complete", position=0), 101)
        self.send(sequence("frame_start", 6, 1), 102)
        d = self.read(102)
        self.assertEqual((d["mode"], d["target"], d["state"]),
                         ("Sequence", "Example Nebula", "starting"))
        self.assertEqual((d["frame"], d["total"], d["completed"]), (7, 15, 6))
        self.assertEqual((d["group"], d["groups"], d["group_frame"], d["group_total"]),
                         (2, 3, 2, 5))
        self.assertEqual(d["frame_type"], "light")
        self.assertEqual(d["filter_position"], 0)
        self.send(dict(Event="Exposure", state="start", exp_us=12_500_000,
                       gain=0, page="autosave"), 103)
        d = self.read(104)
        self.assertEqual((d["mode"], d["started"], d["duration"], d["gain"]),
                         ("Autorun", 103, 12.5, 0))
        self.assertEqual((d["run_started"], d["updated"]), (100, 103))
        self.send(dict(Event="Exposure", state="downloading"), 116)
        self.assertEqual(self.read(117)["state"], "downloading")
        self.send(dict(Event="Exposure", state="complete"), 118)
        self.assertEqual(self.read(118)["state"], "between")
        self.send(sequence("frame_complete", 7, 2), 119)
        d = self.read(120)
        self.assertEqual((d["frame"], d["completed"], d["group_frame"]), (7, 7, 2))
        self.assertIsNone(d["started"])
        self.send(sequence("frame_start", 7, 2), 121)
        self.assertEqual(self.read(121)["frame"], 8)
        self.assertEqual(self.read(121)["mode"], "Autorun")
        self.send(sequence("frame_complete", 15, 5, 3), 800)
        d = self.read(801)
        self.assertEqual((d["state"], d["frame"], d["group_frame"]), ("complete", 15, 5))

    def test_timeouts_follow_exposure_start_and_never_assume_success(self):
        self.send(sequence("frame_start", 6, 1), 14)
        self.send(dict(Event="Exposure", state="start", exp_us=30_000_000), 15)
        self.send(dict(Event="WheelMove", state="complete", position=4), 20)
        self.send(dict(Event="Exposure", state="working"), 23)
        self.send(dict(Event="SaveImage", state="complete",
                       fullname="/tmp/Autorun/Light/Private.fit"), 35)
        d = self.read(44)
        self.assertEqual((d["state"], d["started"], d["mode"]), ("exposing", 15, "Autorun"))
        self.assertNotIn("Private", json.dumps(d))
        self.assertEqual(self.read(45)["state"], "downloading")
        self.assertEqual(self.read(155)["state"], "unknown")
        self.assertEqual(self.read(155)["completed"], 6)

    def test_focus_and_solving_are_not_science_frames(self):
        for tag in ["AutoFocus", "PlateSolve", "guide"]:
            self.send(dict(Event="Exposure", state="start", tag=tag, exp_us=4_000_000), 10)
            self.send(dict(Event="Exposure", state="complete"), 14)
            self.assertIsNone(self.read(15))
        self.send(sequence("frame_complete", 8, 3), 20)
        previous = self.read(20)
        self.send(dict(Event="Exposure", state="start", tag="AutoFocus", page="autosave"), 23)
        self.send(dict(Event="Exposure", state="downloading"), 25)
        self.send(dict(Event="Exposure", state="complete"), 26)
        self.assertEqual(self.read(27), previous)
        self.send(dict(Event="Exposure", state="start", page="plan", exp_us=30_000_000), 31)
        d = self.read(33)
        self.assertEqual((d["mode"], d["state"], d["completed"]), ("Plan", "exposing", 8))

    def test_join_in_progress_and_ignore_nontransitions(self):
        self.send(dict(Event="Exposure", state="start", page="autosave", exp_us=30_000_000), 7)
        previous = self.read(7)
        for kind, action in (("Sequence", "update"), ("Exposure", "working"),
                             ("Autofocus", "complete"), ("SaveImage", "start"),
                             ("Dither", "complete"), ("Sequence", "step")):
            self.send(dict(Event=kind, state=action), 12)
        self.assertEqual(self.read(14), previous)
        self.send(dict(Event="Exposure", state="complete"), 37)
        self.send(sequence("frame_complete", 6, 1), 38)
        d = self.read(39)
        self.assertEqual((d["mode"], d["state"], d["completed"], d["duration"]),
                         ("Autorun", "between", 6, 30))

    def test_pause_stop_reset_and_new_shot(self):
        self.send(sequence("frame_start", 9, 4), 1)
        for action, expected in [("pause", "paused"), ("resume", "starting"), ("stop", "stopped")]:
            self.send(dict(Event="Sequence", state=action), 2)
            self.assertEqual(self.read(2)["state"], expected)
        self.send(dict(Event="Exposure", state="start", page="other", exp_us=1_000_000), 3)
        d = self.read(3)
        self.assertEqual((d["mode"], d["target"], d["frame"]), ("Exposure", "", None))
        self.send(dict(Event="Exposure", state="fail"), 4)
        self.assertEqual(self.read(5)["state"], "failed")
        self.send(dict(Event="Sequence", state="reset"), 6)
        self.assertIsNone(self.read(7))

    def test_old_plan_payload(self):
        self.send(dict(Event="Sequence", state="frame_start", frame_type="flat",
                       progress=dict(cur_plan=dict(total=40, lapse=3),
                                     cur_target=dict(target_name="Sky panel"))), 50)
        self.send(dict(Event="Exposure", state="start", page="plan"), 51)
        d = self.read(52)
        self.assertEqual((d["mode"], d["total"], d["frame"], d["target"], d["frame_type"]),
                         ("Plan", 40, 4, "Sky panel", "flat"))

    def test_malformed_and_unrelated_events(self):
        for event in [None, {}, "bad", dict(Event="Station", sig_lev=-80),
                      dict(Event="Exposure", state=[]), dict(Event="WheelMove", state="complete")]:
            self.send(event, 1)
        self.assertIsNone(self.read(1))
        self.send(dict(Event="Sequence", state="frame_start", target=3, progress=False,
                       frame_summary={"current_index": True}, total_frame=-10), 3)
        self.send(dict(Event="Exposure", state="start", exp_us=float("inf"), gain=[]), 4)
        d = self.read(4)
        self.assertEqual((d["duration"], d["frame"], d["total"], d["gain"]), (None,) * 4)
        json.dumps(d, allow_nan=False)
        self.assertEqual(self.read(100)["state"], "unknown")

    def test_restore_only_live_exposures(self):
        self.send(sequence("frame_start", 6, 1), 199)
        self.send(dict(Event="Exposure", state="start", exp_us=600_000_000,
                       page="autosave", gain=123), 200)
        d = self.read(210)
        other = Capture()
        for when in [199, 800, 801]:
            self.assertFalse(other.restore(d, when))
        for bad in [None, {}, dict(d, state="stopped"), dict(d, duration=float("nan"))]:
            self.assertFalse(other.restore(bad, 212))
        self.assertIsNone(other.snapshot(212))
        self.assertTrue(other.restore(dict(d, extra="ignore"), 212))
        self.assertEqual(other.snapshot(213), d)
        other.ingest(dict(Event="Exposure", state="complete"), 800)
        self.assertEqual(other.snapshot(801)["state"], "between")


if __name__ == "__main__":
    unittest.main()
