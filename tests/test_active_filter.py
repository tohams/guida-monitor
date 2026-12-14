"""Offline wheel status, capture and voice transitions for one camera connection."""
import unittest

from capture import Capture


def saved(label):
    return dict(Event="SaveImage", state="complete",
                filename=f"Light_Field_4s_Bin1_533MM_{label}_gain80_0001.fit")


class ActiveFilterTests(unittest.TestCase):
    def setUp(self):
        self.c = Capture()

    def test_idle_poll_zero_repeats_and_invalid_positions(self):
        self.assertEqual(self.c.active_filter(), (None, None))
        self.assertTrue(self.c.set_filter_names(list("LRGBSHO")))
        self.assertTrue(self.c.observe_filter(0))
        self.assertEqual(self.c.active_filter(), (0, "L"))
        self.assertEqual(self.c.take_filter_changes(1), [])
        for bad in (False, True, -1, 0.5, float("nan"), float("inf"), 10**15, "1", [], {}):
            with self.subTest(position=bad):
                self.assertFalse(self.c.observe_filter(bad, "O"))
                self.assertEqual(self.c.active_filter(), (0, "L"))
        self.assertTrue(self.c.observe_filter(6))
        self.assertEqual(self.c.take_filter_changes(2), ["OIII"])
        self.c.ingest(dict(Event="WheelMove", state="complete", position=6, filter_name="O"), 3)
        self.c.observe_filter(6)
        self.assertEqual(self.c.take_filter_changes(7), [])
        self.assertIsNone(self.c.snapshot(8))

    def test_settings_can_resolve_pending_move_or_be_cleared_silently(self):
        self.c.observe_filter(4)
        self.c.take_filter_changes(1)
        self.c.observe_filter(0)
        self.assertEqual(self.c.take_filter_changes(2), [])
        self.assertFalse(self.c.set_filter_names("LRGB"))
        self.c.set_filter_names([" H ", "unknown", "3", False, None, "O", "S"])
        self.assertEqual(self.c.active_filter(), (0, "Ha"))
        self.assertEqual(self.c.take_filter_changes(3), ["Ha"])
        self.c.set_filter_names(["Dual Band"])
        self.assertEqual(self.c.active_filter(), (0, "Dual Band"))
        self.assertEqual(self.c.take_filter_changes(4), [])
        self.c.set_filter_names([])
        self.assertEqual(self.c.active_filter(), (0, None))
        self.assertEqual(self.c.take_filter_changes(9), [])
        self.assertIsNone(self.c.snapshot(9))

    def test_late_label_does_not_repeat_generic_change(self):
        self.c.observe_filter(0)
        self.c.take_filter_changes(1)
        self.c.observe_filter(1)
        self.assertEqual(self.c.take_filter_changes(2), [])
        self.c.observe_filter(1)
        self.assertEqual(self.c.take_filter_changes(5), [None])
        self.c.set_filter_names(["R", "O"])
        self.assertEqual(self.c.active_filter(), (1, "OIII"))
        self.assertEqual(self.c.take_filter_changes(6), [])

    def test_name_only_and_idle_file_never_create_a_run(self):
        self.c.ingest(saved("O"), 1)
        self.assertEqual(self.c.active_filter(), (None, "OIII"))
        self.assertEqual(self.c.take_filter_changes(1), [])
        self.c.ingest(saved("H"), 2)
        self.assertEqual(self.c.take_filter_changes(2), ["Ha"])
        self.c.ingest(dict(Event="WheelMove", state="complete", filter_name="S"), 3)
        self.assertEqual(self.c.take_filter_changes(3), ["SII"])
        self.c.ingest(saved("H"), 4)
        self.assertEqual(self.c.active_filter(), (None, "SII"))
        self.assertEqual(self.c.take_filter_changes(8), [])
        self.assertIsNone(self.c.snapshot(8))

    def test_standalone_exposures_take_the_latest_saved_label(self):
        for t, raw, expected in ((0, "O", "OIII"), (10, "H", "Ha")):
            self.c.ingest(dict(Event="Exposure", state="start", exp_us=4_000_000), t)
            self.c.ingest(dict(Event="Exposure", state="complete"), t + 4)
            self.c.ingest(saved(raw), t + 5)
            self.assertEqual(self.c.active_filter(), (None, expected))
            self.assertEqual(self.c.take_filter_changes(t + 5), [expected] if t else [])

    def test_a_late_save_cannot_name_the_next_slot(self):
        self.c.observe_filter(0, "O")
        self.c.ingest(dict(Event="Exposure", state="start", exp_us=4_000_000), 0)
        self.c.ingest(dict(Event="Exposure", state="complete"), 4)
        self.c.observe_filter(1)
        self.c.ingest(saved("O"), 5)
        self.assertEqual(self.c.active_filter(), (1, None))
        self.c.set_filter_names(["O", "H"])
        self.assertEqual(self.c.active_filter(), (1, "Ha"))

    def test_passive_poll_does_not_mask_missing_move_or_touch_the_shot(self):
        self.c.set_filter_names(["O", "H"])
        self.c.ingest(dict(Event="Sequence", state="frame_start",
                           target={"seq": {"current_index": 1, "filter_position": 0}}), 1)
        self.c.ingest(dict(Event="Exposure", state="start", exp_us=4_000_000), 2)
        before = self.c.snapshot(3)
        self.assertEqual(before["filter_name"], "OIII")
        self.c.observe_filter(0)
        self.assertEqual(self.c.snapshot(3), before)
        self.c.ingest(dict(Event="Sequence", state="frame_complete"), 6)
        self.c.ingest(dict(Event="Sequence", state="frame_start",
                           target={"seq": {"current_index": 2}}), 7)
        self.assertIsNone(self.c.snapshot(7)["filter_name"])
        self.c.ingest(dict(Event="Exposure", state="start", filter_position=1), 8)
        self.c.ingest(saved("O"), 9)
        self.assertEqual(self.c.active_filter(), (1, "Ha"))
        self.assertEqual(self.c.snapshot(9)["filter_name"], "Ha")

    def test_finished_run_retains_its_own_filter_after_a_move_and_late_save(self):
        self.c.set_filter_names(["S", "H"])
        self.c.ingest(dict(Event="Sequence", state="start"), 1)
        self.c.ingest(dict(Event="Exposure", state="start", page="autosave", filter_pos=0), 2)
        self.c.ingest(dict(Event="Sequence", state="complete"), 3)
        self.assertEqual(self.c.take_filter_changes(3), [])
        self.c.observe_filter(1)
        self.assertEqual(self.c.take_filter_changes(4), ["Ha"])
        self.c.ingest(dict(Event="Sequence", state="complete", filter_position=0), 5)
        self.c.ingest(saved("S"), 6)
        self.assertEqual(self.c.active_filter(), (1, "Ha"))
        run = self.c.snapshot(7)
        self.assertEqual((run["state"], run["filter_position"], run["filter_name"]),
                         ("complete", 0, "SII"))
        self.assertEqual(self.c.take_filter_changes(8), [])

    def test_reset_drops_pending_announcement_and_keeps_slot_configuration(self):
        self.c.set_filter_names(["H"])
        self.c.observe_filter(0)
        self.c.take_filter_changes(1)
        self.c.observe_filter(2)
        self.assertEqual(self.c.take_filter_changes(2), [])
        self.c.ingest(dict(Event="Sequence", state="reset"), 3)
        self.assertEqual(self.c.active_filter(), (None, None))
        self.c.observe_filter(0)
        self.assertEqual(self.c.active_filter(), (0, "Ha"))
        self.assertEqual(self.c.take_filter_changes(9), [])


if __name__ == "__main__":
    unittest.main()
