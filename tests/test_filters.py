"""Synthetic ASIAIR messages for filter labels, wheel slots and delayed saves."""
import json
import unittest

from capture import Capture


def sequence(state, group, completed, **fields):
    """Two groups, three frames each. Completed is the count in this group."""
    overall = (group - 1) * 3 + completed
    seq = dict(current_type="light", current_index=group, total=2,
               frame=dict(current_index=completed + 1, complete_num=completed, total=3),
               **fields)
    return dict(Event="Sequence", state=state, id=group, frame=overall,
                total_lapse_frame=overall, total_frame=6,
                target=dict(current_name="TestField", seq=seq),
                frame_summary=dict(current_index=overall + 1, complete_num=overall, total=6))


def exposure(**fields):
    return dict(Event="Exposure", state="start", page="autosave",
                exp_us=45_000_000, gain=72, **fields)


def saved(label="S", number=1):
    return dict(Event="SaveImage", state="complete",
                filename=f"Light_TestField_45.0s_Bin1_533MM_{label}_gain72_20250203-221100_5.0C_{number:04d}.fit")


class CaptureFilterTests(unittest.TestCase):
    def test_exposure_labels_and_raw_slot(self):
        for raw, name in (("O", "OIII"), ("H", "Ha"), ("S", "SII"),
                          ("L", "L"), ("R", "R"), ("G", "G"), ("B", "B"),
                          ("Dual Band", "Dual Band")):
            with self.subTest(raw=raw):
                capture = Capture()
                capture.ingest(exposure(filter_name=raw, filter_position=0), 100)
                d = capture.snapshot(101)
                self.assertEqual(d["filter_name"], name)
                self.assertEqual(d["filter_position"], 0)

    def test_sequence_label_persists_when_exposure_omits_it(self):
        capture = Capture()
        capture.ingest(sequence("frame_start", 1, 0, filter_name="O"), 9)
        self.assertEqual(capture.snapshot(9)["filter_name"], "OIII")
        capture.ingest(exposure(), 10)
        self.assertEqual(capture.snapshot(11)["filter_name"], "OIII")

    def test_unknown_or_numeric_label_is_not_a_filter_name(self):
        for raw in (None, "", 0, 3, "2", "unknown", "None", [], {}):
            with self.subTest(raw=raw):
                capture = Capture()
                capture.ingest(exposure(filter_name=raw, filter_position=4), 100)
                d = capture.snapshot(101)
                self.assertIsNone(d["filter_name"])
                self.assertEqual(d["filter_position"], 4)

    def test_new_wheel_position_clears_label(self):
        capture = Capture()
        capture.ingest(dict(Event="WheelMove", state="complete", position=2), 9)
        capture.ingest(sequence("frame_start", 1, 0, filter_name="H"), 10)
        capture.ingest(exposure(), 11)
        self.assertEqual(capture.snapshot(12)["filter_name"], "Ha")
        capture.ingest(dict(Event="WheelMove", state="complete", position=5), 57)
        d = capture.snapshot(58)
        self.assertIsNone(d["filter_name"])
        self.assertEqual(d["filter_position"], 5)

    def test_delayed_save_in_same_group_can_identify_current_filter(self):
        capture = Capture()
        capture.ingest(sequence("frame_complete", 1, 1), 150)
        capture.ingest(sequence("frame_start", 1, 1), 151)
        capture.ingest(exposure(), 152)
        self.assertIsNone(capture.snapshot(153)["filter_name"])
        capture.ingest(saved(), 154)
        d = capture.snapshot(155)
        self.assertEqual(d["filter_name"], "SII")
        self.assertEqual((d["frame"], d["group"], d["state"], d["started"]),
                         (2, 1, "exposing", 152))

    def test_delayed_previous_group_save_does_not_label_next_group(self):
        for new_group, expected in (({}, None), ({"filter_name": "O"}, "OIII")):
            with self.subTest(new_group=new_group):
                capture = Capture()
                capture.ingest(sequence("frame_complete", 1, 3, filter_name="S"), 300)
                capture.ingest(sequence("frame_start", 2, 0, **new_group), 301)
                capture.ingest(exposure(), 302)
                self.assertEqual(capture.snapshot(302)["filter_name"], expected)
                capture.ingest(saved("S", 3), 303)
                d = capture.snapshot(304)
                self.assertEqual((d["frame"], d["group"], d["filter_name"]), (4, 2, expected))

    def test_filename_is_never_used_as_an_arbitrary_label(self):
        for name in ("PrivateObservation.fit", "PrivateObservation_S_Notes.fit",
                     saved("PrivateObservation")["filename"]):
            with self.subTest(filename=name):
                capture = Capture()
                capture.ingest(sequence("frame_complete", 1, 1), 200)
                capture.ingest(dict(Event="SaveImage", state="complete", filename=name), 201)
                d = capture.snapshot(202)
                self.assertIsNone(d["filter_name"])
                self.assertNotIn("PrivateObservation", json.dumps(d))

    def test_restore_preserves_resolved_label_and_position(self):
        for raw, expected in (("H", "Ha"), ("O", "OIII"), ("S", "SII"), ("G", "G")):
            with self.subTest(raw=raw):
                capture = Capture()
                capture.ingest(exposure(filter_name=raw, filter_position=3), 500)
                resumed = Capture()
                self.assertTrue(resumed.restore(capture.snapshot(504), 506))
                d = resumed.snapshot(507)
                self.assertEqual((d["filter_name"], d["filter_position"]), (expected, 3))


    def test_known_schedule_is_scoped_to_one_run(self):
        capture = Capture()
        capture.ingest(sequence("frame_start", 1, 2), 99)
        capture.ingest(exposure(filter_name="L"), 100)
        saved_run = dict(capture.snapshot(102), group_filters={"1": "L", "2": "H"})
        other = Capture()
        self.assertTrue(other.restore(saved_run, 103))
        other.ingest(sequence("frame_complete", 1, 3), 145)
        other.ingest(dict(Event="WheelMove", state="complete", position=1), 146)
        other.ingest(sequence("frame_start", 2, 0), 147)
        other.ingest(exposure(), 148)
        other.ingest(saved("L", 3), 149)
        self.assertEqual(other.snapshot(150)["filter_name"], "Ha")
        other.ingest(dict(Event="Sequence", state="start"), 210)
        other.ingest(dict(Event="WheelMove", state="complete", position=0), 211)
        other.ingest(sequence("frame_start", 1, 0), 212)
        self.assertIsNone(other.snapshot(213)["filter_name"])


if __name__ == "__main__":
    unittest.main()
