"""Offline tests for run-wide completion estimates."""
import unittest

from capture import Capture
from run_eta import estimate_finish


class RunEtaTests(unittest.TestCase):
    def setUp(self):
        self.run = dict(state="exposing", started=100., duration=120., frame=4,
                        completed=3, total=10, group_frame=2, group_total=2)

    def test_uses_all_frames_and_only_gaps_between_exposures(self):
        # Seven 120 s exposures starting at 100, six 3.5 s gaps.
        for clock in (100, 150, 219.9):
            self.assertEqual(estimate_finish(self.run, clock, 3.5), 961.)
            self.assertEqual(estimate_finish(self.run, clock), 940.)
        final = dict(self.run, total=4)
        self.assertEqual(estimate_finish(final, 205, 8), 220.)
        self.assertIsInstance(estimate_finish(final, 205), float)

    def test_real_capture_transitions_do_not_double_count_finished_frame(self):
        cap = Capture()
        def frame(action, done, when):
            cap.ingest(dict(Event="Sequence", state=action,
                            frame_summary=dict(complete_num=done, current_index=done+1, total=10)), when)
        frame("frame_start", 3, 98)
        self.assertIsNone(estimate_finish(cap.snapshot(99), 99))  # No duration yet.
        cap.ingest(dict(Event="Exposure", state="start", exp_us=120000000, page="autosave"), 100)
        self.assertEqual(estimate_finish(cap.snapshot(200), 200, 5), 970.)
        cap.ingest(dict(Event="Exposure", state="downloading"), 220)
        self.assertEqual(estimate_finish(cap.snapshot(222), 222, 5), 970.)
        cap.ingest(dict(Event="Exposure", state="complete"), 223)
        self.assertEqual(estimate_finish(cap.snapshot(223), 223), 943.)
        frame("frame_complete", 4, 224)
        self.assertEqual(estimate_finish(cap.snapshot(224), 224), 944.)
        frame("frame_start", 4, 225)
        self.assertEqual(estimate_finish(cap.snapshot(225), 225, 5), 970.)

    def test_incomplete_counters_and_stale_progress(self):
        self.assertEqual(estimate_finish(dict(self.run, frame=None), 150), 940.)
        self.assertEqual(estimate_finish(dict(self.run, completed=None), 150), 940.)
        self.assertIsNone(estimate_finish(dict(self.run, frame=None, completed=None), 150))
        for state in ("starting", "downloading", "between"):
            run = dict(self.run, state=state, started=None, updated=220)
            self.assertIsNone(estimate_finish(run, 310))
            self.assertIsNone(estimate_finish(run, 219))
            self.assertIsNone(estimate_finish(dict(run, updated=None), 221))
        for state in ("between", "downloading"):
            run = dict(self.run, state=state, started=None, updated=220)
            self.assertEqual(estimate_finish(run, 230, 5), 975.)
            self.assertIsNone(estimate_finish(dict(run, total=4), 221, 5))

    def test_does_not_project_stalled_or_ended_runs(self):
        self.assertIsNone(estimate_finish(self.run, 99))
        self.assertIsNone(estimate_finish(self.run, 220))
        self.assertIsNone(estimate_finish(self.run, 1200))
        for state in ("paused", "complete", "stopped", "failed", "unknown", None, []):
            self.assertIsNone(estimate_finish(dict(self.run, state=state), 150))

    def test_capture_learns_gaps_and_uses_the_entire_run(self):
        camera = Capture()
        for frame, start in enumerate([100., 162., 224., 308.], 1):
            camera.ingest(dict(Event="Sequence", state="frame_start",
                               frame_summary=dict(current_index=frame, total=10, complete_num=frame-1)), start)
            camera.ingest(dict(Event="Exposure", state="start", exp_us=60000000), start)
        data = camera.snapshot(310)
        self.assertEqual(data["frame_gap"], 2)
        self.assertEqual(data["estimated_finish"], 308+60+6*62)
        self.assertEqual(camera.snapshot(365)["estimated_finish"], data["estimated_finish"])
        restored = Capture()
        self.assertTrue(restored.restore(data, 320))
        self.assertEqual(restored.snapshot(321)["estimated_finish"], data["estimated_finish"])
        restored.ingest(dict(Event="Sequence", state="pause"), 322)
        self.assertIsNone(restored.snapshot(323)["estimated_finish"])

    def test_invalid_numbers_missing_fields_and_conflicting_progress(self):
        for run in (None, [], {}, dict(self.run, frame=0), dict(self.run, duration=0),
                    dict(self.run, total=3), dict(self.run, completed=4), dict(self.run, frame=4.2)):
            self.assertIsNone(estimate_finish(run, 150))
        for value in (-1, True, "3", [], float("nan"), float("inf"), 10**400):
            self.assertIsNone(estimate_finish(self.run, value))
            self.assertIsNone(estimate_finish(self.run, 150, value))
            for key in ("frame", "completed", "total", "started", "duration"):
                self.assertIsNone(estimate_finish(dict(self.run, **{key: value}), 150))
        for key in ("state", "total", "started", "duration"):
            run = self.run.copy()
            del run[key]
            self.assertIsNone(estimate_finish(run, 150))


if __name__ == "__main__":
    unittest.main()
