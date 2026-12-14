"""Offline tests for the optional initial ASIAIR app readings."""
from contextlib import ExitStack
from pathlib import Path
import socket
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

import webmonitor as wm


class AppReaderTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.root = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.cfg = dict(wm.DEFAULTS, filter_order="LRGBSHO", keep_awake=False, voce=True)
        self.voice = Mock(muted=False)
        self.addCleanup(self.voice.di.assert_not_called)
        stack.enter_context(patch.object(wm.app, "BASE", self.root))
        stack.enter_context(patch.object(wm, "APP_READER", self.root))
        self.read = stack.enter_context(patch.object(
            wm, "read_asiair_app", return_value=dict(status="ok", position=6000, filter="H")))
        for module, name in ((socket, "create_connection"), (wm.subprocess, "Popen"),
                             (wm.app.urllib.request, "urlopen")):
            blocked = stack.enter_context(patch.object(module, name, side_effect=AssertionError(name)))
            self.addCleanup(blocked.assert_not_called)

        # Defer just this module's workers. Running callbacks by hand lets a
        # camera reconnect or a hardware reading race the helper deterministically.
        self.pending = pending = []

        class DeferredThread(threading.Thread):
            def start(self):
                pending.append(self.run)

        stack.enter_context(patch.object(wm, "threading", Mock(wraps=threading, Thread=DeferredThread)))
        stack.enter_context(patch.object(wm, "Stream", return_value=Mock(error="")))
        self.session = wm.Session(self.root, self.cfg, self.voice, demo=False)

    def optics(self):
        return self.session.snapshot(0, 0)["optics"]

    def finish_read(self):
        self.assertEqual(len(self.pending), 1)
        self.pending.pop()()
        return self.optics()

    def test_camera_ingest_schedules_one_silent_read_per_connection(self):
        self.session.link("guida", True)
        self.assertFalse(self.pending)
        self.session.ingest("camera", dict(Event="Temperature", value=-8))
        self.session.ingest("camera", dict(Event="Temperature", value=-9))
        self.session.link("camera", True)
        self.read.assert_not_called()
        o = self.finish_read()
        self.read.assert_called_once_with()
        self.assertEqual(o["reader"], "ok")
        self.assertEqual((o["focus_position"], o["focus_source"]), (6000, "asiair"))
        self.assertEqual((o["filter_name"], o["filter_position"], o["filter_source"]),
                         ("Ha", 5, "asiair"))
        self.assertIsNone(self.session.snapshot(0, 0)["run"])
        self.session.ingest("camera", dict(Event="Temperature", value=-10))
        self.assertFalse(self.pending)

    def test_partial_readings_leave_the_other_value_unknown(self):
        for fields, position, name in ((dict(position=0), 0, None), (dict(filter="H"), None, "Ha")):
            with self.subTest(fields=fields):
                self.read.return_value = dict(status="ok", **fields)
                self.session.link("camera", True)
                o = self.finish_read()
                self.assertEqual(o["reader"], "partial")
                self.assertEqual((o["focus_position"], o["filter_name"]), (position, name))
                self.assertEqual(o["focus_source"], "asiair" if position is not None else None)
                self.assertEqual(o["filter_source"], "asiair" if name else None)
                self.session.link("camera", False)

    def test_unavailable_readings_do_not_invent_positions(self):
        for status in ("permission", "unavailable", "closed"):
            with self.subTest(status=status):
                self.read.return_value = dict(status=status)
                self.session.link("camera", True)
                o = self.finish_read()
                self.assertEqual(o["reader"], status)
                for key in ("focus_position", "filter_position", "filter_name"):
                    self.assertIsNone(o[key])
                self.session.link("camera", False)

    def test_old_result_cannot_overwrite_reconnected_camera(self):
        def old_result():
            self.session.link("camera", False)
            self.session.link("camera", True)
            self.read.side_effect = None
            self.finish_read()
            return dict(status="ok", position=4110, filter="O")

        self.read.side_effect = old_result
        self.session.link("camera", True)
        o = self.finish_read()
        self.assertEqual(self.read.call_count, 2)
        self.assertEqual((o["focus_position"], o["filter_name"]), (6000, "Ha"))

    def test_focuser_move_wins_while_app_supplies_only_missing_filter(self):
        self.session.ingest("camera", dict(Event="FocuserMove", state="complete", current=4123))
        o = self.finish_read()
        self.assertEqual((o["focus_position"], o["focus_source"]), (4123, "focuser"))
        self.assertEqual((o["filter_name"], o["filter_source"]), ("Ha", "asiair"))

    def test_wheel_move_wins_while_app_supplies_only_missing_position(self):
        self.session.ingest("camera", dict(Event="WheelMove", state="complete", position=0))
        o = self.finish_read()
        self.assertEqual((o["filter_name"], o["filter_position"], o["filter_source"]),
                         ("L", 0, "wheel"))
        self.assertEqual((o["focus_position"], o["focus_source"]), (6000, "asiair"))

    def test_pending_read_respects_manually_recorded_values(self):
        self.session.link("camera", True)
        self.session.note_readings(dict(position=5321, filter="SII"))
        o = self.finish_read()
        self.assertEqual((o["focus_position"], o["focus_source"]), (5321, "app"))
        self.assertEqual((o["filter_name"], o["filter_position"], o["filter_source"]),
                         ("SII", 4, "app"))

    def test_initial_hardware_query_takes_precedence_even_when_requested_before_app_read(self):
        self.session.link("camera", True)
        requested = self.finish_read()["focus_at"] - 1
        self.session.optics_reply("get_focuser_info", {"position": 5522}, requested)
        self.session.optics_reply("get_wheel_position", 5, requested)
        o = self.optics()
        self.assertEqual((o["focus_position"], o["focus_source"]), (5522, "focuser"))
        self.assertEqual((o["filter_name"], o["filter_source"]), ("Ha", "wheel"))

    def test_explicit_retry_fills_only_unknown_values_and_coalesces_clicks(self):
        self.read.return_value = dict(status="permission")
        self.session.link("camera", True)
        self.assertEqual(self.finish_read()["reader"], "permission")
        self.session.note_readings({"filter": "R"})
        self.read.return_value = dict(status="ok", position=4450, filter="L")
        self.session.start_app_read(request=True)
        self.session.start_app_read(request=True)
        o = self.finish_read()
        self.read.assert_called_with(request=True)
        self.assertEqual((o["reader"], o["focus_position"], o["filter_name"]), ("ok", 4450, "R"))

    def test_device_closures_invalidate_pending_readings(self):
        self.session.ingest("camera", dict(Event="CloseEAF", state="complete"))
        self.session.ingest("camera", dict(Event="CloseEFW", state="complete"))
        o = self.finish_read()
        self.assertIsNone(o["focus_position"])
        self.assertIsNone(o["filter_name"])

    def test_invalid_values_and_ended_sessions_are_ignored(self):
        self.read.return_value = dict(status="ok", position=False, filter="Focus")
        self.session.link("camera", True)
        self.assertEqual(self.finish_read()["reader"], "unavailable")
        self.read.return_value = dict(status="ok", position=6732, filter="H")
        self.session.start_app_read()
        self.session.done.set()
        o = self.finish_read()
        self.assertIsNone(o["focus_position"])
        self.assertIsNone(o["filter_name"])

    def test_no_worker_for_simulator_or_missing_helper(self):
        demo = wm.Session(self.root, self.cfg, self.voice, demo=True)
        demo.ingest("camera", dict(Event="Temperature", value=-7))
        with patch.object(wm, "APP_READER", self.root / "absent.app"):
            self.session.link("camera", True)
        self.assertFalse(self.pending)
        self.read.assert_not_called()


class ReaderLaunchTests(unittest.TestCase):
    def test_prompt_only_on_request_and_transient_output_cleaned(self):
        paths = []

        def launch(args, **kwargs):
            self.assertEqual(args[0], "/usr/bin/open")
            self.assertIn("-W", args)
            self.assertIn("-g", args)
            self.assertIn(str(wm.APP_READER), args)
            self.assertLessEqual(kwargs["timeout"], 10)
            result = Path(args[args.index("--stdout") + 1])
            paths.append(result)
            self.assertEqual(result.stat().st_mode & 0o077, 0)
            result.write_text('{"status":"closed"}')

        with patch.object(wm.subprocess, "run", side_effect=launch) as run:
            self.assertEqual(wm.read_asiair_app(), {"status": "closed"})
            self.assertNotIn("--request", run.call_args.args[0])
            self.assertEqual(wm.read_asiair_app(request=True), {"status": "closed"})
            self.assertEqual(run.call_args.args[0][-2:], ["--args", "--request"])
        self.assertTrue(all(not p.exists() for p in paths))

    def test_unavailable_reader_or_empty_output_is_nonfatal(self):
        for error in (None, FileNotFoundError(), wm.subprocess.TimeoutExpired("open", 8)):
            with patch.object(wm.subprocess, "run", side_effect=error):
                self.assertEqual(wm.read_asiair_app(), {"status": "unavailable"})


if __name__ == "__main__":
    unittest.main()
