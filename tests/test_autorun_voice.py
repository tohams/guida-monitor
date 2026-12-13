"""Exercise Autorun notifications with synthetic camera events and a silent voice."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import webmonitor as wm


class AutorunVoiceTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.voice = Mock(muted=False)
        cfg = dict(wm.DEFAULTS, keep_awake=False, voce=True)
        # Construct the session without starting any workers or device connections.
        with patch.object(wm.app, "BASE", root):
            self.session = wm.Session(root, cfg, self.voice, demo=False)

    def send(self, kind, state, **fields):
        self.session.ingest("camera", dict(Event=kind, state=state, **fields))

    def begin(self, page="autosave", frame=6):
        self.send("Sequence", "start")
        self.send("Sequence", "frame_start",
                  frame_summary=dict(current_index=frame, complete_num=frame - 1, total=6))
        self.send("Exposure", "start", page=page, exp_us=120_000_000, gain=80)

    def finish(self, action="frame_complete", count=6):
        # ASIAIR may already point to the following index at completion.
        self.send("Sequence", action, frame_summary=dict(
            current_index=count + 1, complete_num=count, total=6))

    def assert_announcements(self, expected):
        spoken = [call.args[0] for call in self.voice.di.call_args_list]
        messages = [message for message in spoken if "autorun complete" in message.casefold()]
        self.assertEqual(len(messages), expected, spoken)

    def test_final_frame_then_repeated_sequence_complete(self):
        self.begin()
        self.send("Exposure", "complete", page="autosave")
        self.assert_announcements(0)
        self.finish()
        self.assert_announcements(1)
        self.send("Sequence", "complete")
        self.send("Sequence", "complete")
        self.finish()
        self.assert_announcements(1)

    def test_sequence_complete_first_then_final_frame_and_new_run(self):
        self.begin()
        self.finish("complete")
        self.assert_announcements(1)
        self.finish()
        self.finish("complete")
        self.assert_announcements(1)
        self.begin()
        self.assert_announcements(1)
        self.finish()
        self.assert_announcements(2)

    def test_individual_exposure_or_filter_group_is_not_the_whole_run(self):
        # Joining mid-run can produce an exposure complete before any sequence metadata.
        self.send("Exposure", "start", page="autosave", exp_us=120_000_000)
        self.send("Exposure", "complete", page="autosave")
        self.assert_announcements(0)
        self.begin(frame=3)
        self.send("Exposure", "complete", page="autosave")
        self.send("Sequence", "frame_complete",
                  frame_summary=dict(current_index=4, complete_num=3, total=6),
                  target=dict(seq=dict(current_index=1, total=2,
                                       frame=dict(current_index=4, complete_num=3, total=3))))
        self.assert_announcements(0)

    def test_partial_or_interrupted_run(self):
        for action in ("frame_complete", "complete", "paused", "aborted", "stopped", "failed"):
            with self.subTest(action=action):
                self.begin(frame=2)
                self.finish(action, count=2)
                self.send("Sequence", "complete")
                self.assert_announcements(0)

    def test_cancelled_run_ignores_late_final_counts(self):
        for action in ("paused", "aborted", "stopped", "failed", "reset"):
            with self.subTest(action=action):
                self.begin()
                self.send("Sequence", action)
                self.finish()
                self.send("Sequence", "complete")
                self.assert_announcements(0)

    def test_run_wide_counters_take_precedence_over_frame_index(self):
        self.begin()
        self.send("Sequence", "frame_complete", frame=6, total_lapse_frame=5, total_frame=6)
        self.assert_announcements(0)
        self.send("Sequence", "frame_complete", total_lapse_frame=6)
        self.assert_announcements(1)

    def test_autosave_without_a_sequence_is_not_a_finished_autorun(self):
        self.send("Exposure", "start", page="autosave")
        self.send("Exposure", "complete", page="autosave")
        self.send("SaveImage", "complete", filter_name="H")
        self.assert_announcements(0)

    def test_late_autorun_identification(self):
        self.begin(page="")
        self.finish()
        self.assert_announcements(0)
        self.send("SaveImage", "complete", fullname="/Autorun/Light/image.fit")
        self.send("Sequence", "complete")
        self.assert_announcements(1)

    def test_completed_plan_is_not_autorun(self):
        self.begin(page="plan")
        self.send("Exposure", "complete", page="plan")
        self.finish()
        self.finish("complete")
        self.assert_announcements(0)

    def spoken(self):
        return [call.args[0] for call in self.voice.di.call_args_list]

    def test_filter_change_waits_for_name_and_ignores_late_previous_group_save(self):
        self.send("Sequence", "start")
        self.send("WheelMove", "complete", position=6)
        self.send("Sequence", "frame_start", target=dict(seq=dict(current_index=1, total=2)))
        self.send("Exposure", "start", page="autosave", filter_name="O")
        self.send("Exposure", "complete")
        self.finish(count=3)
        self.send("WheelMove", "start", position=0)
        self.send("WheelMove", "complete", position=0)
        self.send("WheelMove", "complete", position=0)
        self.assertEqual(self.spoken(), [])
        self.send("Sequence", "frame_start",
                  target=dict(seq=dict(current_index=2, total=2, filter_name="H")))
        self.send("Exposure", "start", page="autosave", filter_position=0, filter_name="Ha")
        self.send("SaveImage", "complete", filter_name="O")
        self.send("WheelMove", "complete", position=0)
        self.finish()
        self.send("Sequence", "complete")
        self.assertEqual(self.spoken(), ["Filter changed to hydrogen alpha.", "Autorun complete."])
        log = [e["testo"] for e in self.session.state.tutti_eventi]
        self.assertEqual(log[-2:], ["Filter changed to Ha", "Autorun complete"])

    def test_unnamed_move_announced_once_even_when_filename_arrives_late(self):
        with patch.object(wm.time, "time", return_value=100):
            self.send("WheelMove", "complete", position=0)
            self.begin()
            self.send("WheelMove", "complete", position=2)
            self.session.capture_alerts(102)
            self.assertEqual(self.spoken(), [])
            self.session.capture_alerts(104)
            self.session.capture_alerts(105)
        self.send("SaveImage", "complete", filename="Light_Test_60s_Bin1_533MM_O_gain90_0001.fit")
        self.send("WheelMove", "complete", position=2, filter_name="OIII")
        self.assertEqual(self.spoken(), ["Filter changed."])

    def test_wheel_moves_before_old_frame_finishes_saving(self):
        self.send("WheelMove", "complete", position=6, filter_name="O")
        self.begin(frame=3)
        self.send("Exposure", "complete")
        self.send("WheelMove", "complete", position=3)
        self.finish(count=3)
        self.send("SaveImage", "complete", filter_name="O")
        self.assertEqual(self.spoken(), [])
        self.send("Sequence", "frame_start", target=dict(seq=dict(current_index=2, total=2)))
        self.send("Exposure", "start", page="autosave", filter_name="H")
        self.assertEqual(self.spoken(), ["Filter changed to hydrogen alpha."])

    def test_confirmed_filter_overrides_restored_schedule(self):
        run = dict(mode="Autorun", state="exposing", started=100, duration=300, frame=3,
                   total=6, completed=2, group=1, groups=2, filter_position=6,
                   filter_name="O", group_filters={"1": "O", "2": "H"})
        self.assertTrue(self.session.capture.restore(run, 120))
        self.send("WheelMove", "complete", position=3, filter_name="S")
        self.send("Sequence", "frame_start", target=dict(seq=dict(current_index=2, total=2)))
        self.send("Exposure", "start", page="autosave")
        self.assertEqual(self.spoken(), ["Filter changed to sulfur two."])
        self.assertEqual(self.session.capture.snapshot(wm.time.time())["filter_name"], "SII")

    def test_filter_labels_without_positions_and_reconnect(self):
        for name in ("O", "OIII", "S", "L", "R", "G", "B", "H", "O"):
            self.send("Exposure", "start", page="autosave", filter_name=name)
            self.send("Exposure", "start", page="focus", filter_name="H")
            self.send("Exposure", "complete", page="focus")
            self.send("Exposure", "complete", page="autosave")
        self.session.link("camera", False)
        self.send("Exposure", "start", page="autosave", filter_name="B")
        self.assertEqual(self.spoken(), [f"Filter changed to {name}." for name in (
            "sulfur two", "luminance", "red", "green", "blue", "hydrogen alpha", "oxygen three")])

    def test_paused_or_disabled_alerts_do_not_replay(self):
        state = self.session.state
        for paused, enabled in ((True, True), (False, False)):
            with self.subTest(paused=paused, enabled=enabled):
                state.pausa = paused
                state.cfg["voce"] = enabled
                self.begin()
                self.send("WheelMove", "complete", position=1, filter_name="O")
                self.send("WheelMove", "complete", position=2)
                self.finish()
                state.pausa = False
                state.cfg["voce"] = True
                self.send("WheelMove", "complete", position=2, filter_name="H")
                self.send("Sequence", "complete")
                self.session.capture_alerts(wm.time.time() + 10)
                self.assertEqual(self.spoken(), [])


if __name__ == "__main__":
    unittest.main()
