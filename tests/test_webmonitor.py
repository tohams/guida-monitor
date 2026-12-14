"""Offline service tests. All data stays in a temporary directory."""
import json
from pathlib import Path
import socket
import tempfile
import time
import unittest
from unittest.mock import MagicMock, Mock, call, patch

import webmonitor as wm


class RecordingVoice:
    """Record the messages that would reach the speaker, without invoking macOS."""
    def __init__(self, cfg, *, capture_dir=None):
        self.muted = False
        self.messages = []

    def di(self, text, sound=None):
        if not self.muted:
            self.messages.append((wm.lingua.t(text), sound))

    def status(self):
        return {"muted": self.muted}

    def close(self):
        self.muted = True


class WebMonitorTests(unittest.TestCase):
    ip = "192.168.4.11"

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.addCleanup(wm.lingua.imposta, wm.lingua.LINGUA)
        self.replace(wm.app, "BASE", self.root)
        self.replace(wm, "MacVoice", RecordingVoice)
        self.replace(wm.Stream, "start", lambda feed: None)
        for module, name in [(socket, "create_connection"),
                             (wm.subprocess, "Popen"),
                             (wm.app.urllib.request, "urlopen")]:
            blocked = Mock(side_effect=AssertionError(f"{name} forbidden in offline tests"))
            self.replace(module, name, blocked)
            self.addCleanup(blocked.assert_not_called)
        self.monitor = wm.Monitor(self.root)
        self.addCleanup(lambda: self.monitor.close())
        self.monitor.command("settings", {"keep_awake": False})

    def replace(self, module, name, value):
        p = patch.object(module, name, value)
        p.start()
        self.addCleanup(p.stop)

    def start(self, demo=False):
        result = self.monitor.command("start", {"ip": self.ip, "demo": demo})
        session = self.monitor.session
        self.assertEqual(result["id"], session.id)
        self.assertFalse(session.state.cfg["keep_awake"])
        return session

    def command(self, name, **kwargs):
        return self.monitor.command(name, dict(session=self.monitor.session.id, **kwargs))

    def restart(self):
        self.monitor.close()
        self.monitor = wm.Monitor(self.root)

    def test_settings_validation_is_atomic_and_local_only(self):
        for ip in ("10.0.0.1", "172.31.255.5", self.ip, "169.254.33.2"):
            self.assertEqual(wm.address(" " + ip + " "), ip)
        for value in ("public.example", "8.8.8.8", "127.0.0.1", "::1", "172.32.0.1",
                      "192.168.1.999", "192.168.1.1:4400"):
            with self.subTest(ip=value), self.assertRaises(ValueError):
                self.monitor.command("start", {"ip": value})
        self.assertIsNone(self.monitor.session)
        original = self.monitor.config.read_bytes()
        for values in ({"volume": 101}, {"voce": 1}, {"lat": float("nan")},
                       {"soglia": True}, {"flip_min": 2.5}, {"tubo": "other"},
                       {"lat": 42, "lon": 181}, {"location_set": True, "unknown": 1}):
            with self.subTest(values=values), self.assertRaises(ValueError):
                self.monitor.command("settings", values)
            self.assertEqual(self.monitor.config.read_bytes(), original)
            self.assertEqual(self.monitor.cfg["lat"], 0)
        self.assertFalse(self.monitor.config.with_suffix(".tmp").exists())

    def test_stream_handles_fragmented_lines_and_ignores_bad_packets(self):
        session = self.start()
        guide, camera = session.feeds
        incoming = Mock()
        incoming.recv.side_effect = [
            b'broken\n[]\n{}\n{"Event":"GuideStep","RADistanceRaw":NaN}\n',
            b'{"Event":"GuideStep","RADistanceRaw":1e400}\n{"Event":"Guide',
            socket.timeout(),
            b'Step","RADistanceRaw":0.7}\r\n{"Event":"GuideStep","SNR":7}\n',
            b'{"Event":"GuideStep"', b'']
        guide.read(incoming)
        polls = [json.loads(call.args[0]) for call in incoming.sendall.call_args_list]
        self.assertEqual([q["method"] for q in polls], [
            "scope_get_location", "get_app_state", "scope_get_ra_dec", "scope_get_horiz_coord", "scope_get_pierside"])
        self.assertEqual([q["id"] for q in polls], [1, 2, 3, 4, 5])
        self.assertEqual(session.state.n, 2)
        self.assertEqual(session.state.frame[0]["ra"], .7)
        self.assertEqual(session.state.frame[1]["snr"], 7)
        feed = Mock()
        feed.recv.side_effect = [b'{"Event":"Temperature","value":-10}\n', b""]
        camera.read(feed)
        self.assertEqual(session.state.camera["temp_sensore"], -10)
        feed.sendall.assert_not_called()

    def test_camera_keepalive_does_not_fake_telemetry(self):
        session = self.start()
        feed = Mock()
        feed.recv.side_effect = [b'{"jsonrpc":"2.0","method":"test_connection","result":"server connected!"}\n', b'']
        with patch.object(wm.time, "monotonic", side_effect=[0, 9, 12]):
            session.feeds[1].read(feed)
        self.assertEqual(json.loads(feed.sendall.call_args.args[0]), {"method":"test_connection", "id":1})
        self.assertFalse(session.state.connesso_camera)
        self.assertFalse(session.state.log4700.exists())

    def test_stream_reconnects_after_eof_and_stops_without_retry(self):
        # Drive the real reconnect loop synchronously, without sockets or sleep.
        cfg = dict(self.monitor.cfg, ip=self.ip)
        session = wm.Session(self.root, cfg, self.monitor.voice, False)
        camera = session.feeds[1]
        sockets = [MagicMock(), MagicMock()]
        for conn, temp in zip(sockets, (-12, -8)):
            conn.__enter__.return_value = conn
            conn.recv.side_effect = [json.dumps(dict(Event="Temperature", value=temp)).encode()
                                     + b"\n", b""]
        waits = []

        def wait_for_retry(seconds):
            waits.append(seconds)
            if len(waits) == 1:
                self.assertIn("camera", session.state.giu)
                self.assertEqual(session.state.camera, {})
            else:
                session.done.set()

        with patch.object(session.done, "wait", wait_for_retry), \
                patch.object(socket, "create_connection", side_effect=sockets) as connect:
            camera.run()
        self.assertEqual(connect.call_args_list, [call((self.ip, 4700), 5)] * 2)
        self.assertEqual(session.state.wifi["scollegamenti"], 2)
        self.assertIsNone(camera.conn)
        for conn in sockets:
            conn.sendall.assert_not_called()
            conn.__exit__.assert_called_once()

    def test_star_loss_alarm_recovery_and_autofocus(self):
        self.monitor.command("settings", {"lost_conferma_s": 5})
        session = self.start()
        s, messages = session.state, self.monitor.voice.messages
        with s.lock:
            session.ingest("guida", dict(jsonrpc="2.0", method="get_app_state", result="Guiding"))
            session.ingest("guida", dict(Event="GuideStep"))
            session.ingest("camera", dict(Event="Exposure", state="start", exp_us=120000000))
            session.ingest("guida", dict(Event="StarLost"))
            s.passo()
            self.assertEqual(s.livello, 1)
            self.assertFalse(messages)
            s.lost_da -= 6
            s.passo()
            s.passo()
            self.assertEqual([tone for _, tone in messages], ["sirena"])
            session.ingest("guida", dict(Event="GuideStep"))
            self.assertIn("found again", messages[-1][0])
            self.assertFalse(s.lost)
            session.ingest("camera", dict(Event="AutoFocus", state="start"))
            session.ingest("camera", dict(Event="AutoFocus", state="working"))
            session.ingest("camera", dict(Event="FocuserMove", state="complete"))
            session.ingest("guida", dict(Event="StarLost"))
            self.assertIsNotNone(s.af)
            self.assertFalse(s.lost)
            session.ingest("camera", dict(Event="AutoFocus", state="complete",
                                          result={"last_point": [2391, 1.6]}))
            self.assertIsNone(s.af)
            self.assertEqual(s.camera["af_hfr"], 1.6)
            self.assertEqual([m for m, _ in messages if "Autofocus" in m],
                             ["Autofocus running, alerts paused", "Autofocus finished"])
            session.ingest("camera", dict(Event="AutoFocus", state="start"))
            session.ingest("camera", dict(Event="AutoFocus", state="fail"))
            self.assertEqual(messages[-1][0], "Autofocus failed")

    def test_optics_uses_current_focus_position_and_preserves_valid_zero(self):
        self.replace(wm.Session, "loop", lambda session: None)
        session = self.start()

        def move(state, **fields):
            session.ingest("camera", dict(Event="FocuserMove", state=state, **fields))
            return session.snapshot(0, 0)["optics"]

        with patch.object(wm.time, "time", return_value=1_800_000_000.) as clock:
            moving = move("working", current=3172, target=3200)
            self.assertEqual(moving["focus_position"], 3172)
            self.assertTrue(moving["focus_moving"])
            self.assertEqual(moving["focus_at"], clock.return_value)
            clock.return_value += 1
            finished = move("complete", current=3199, target=3200)
            self.assertEqual(finished["focus_position"], 3199)
            self.assertFalse(finished["focus_moving"])
            self.assertEqual(finished["focus_at"], clock.return_value)
            self.assertEqual(move("complete", position=3210)["focus_position"], 3210)
            clock.return_value += 1
            for invalid in (None, True, -1, 3.5, "bad", [], {}):
                with self.subTest(current=invalid):
                    reading = move("complete", current=invalid, target=3600)
                    self.assertEqual(reading["focus_position"], 3210)
                    self.assertEqual(reading["focus_at"], clock.return_value - 1)
            self.assertEqual(move("complete", current=0, target=50)["focus_position"], 0)

    def test_optics_uses_latest_autofocus_sample_then_final_position(self):
        self.replace(wm.Session, "loop", lambda session: None)
        session = self.start()
        session.ingest("camera", dict(Event="AutoFocus", state="start"))
        # The lowest HFR belongs to the first sample, not the most recent one.
        points = [[2610, 1.2], [2650, 1.7], [2690, 2.5]]
        session.ingest("camera", dict(Event="AutoFocus", state="working", result=dict(points=points)))
        self.assertEqual(session.snapshot(0, 0)["optics"]["focus_position"], 2690)
        session.ingest("camera", dict(Event="AutoFocus", state="complete",
                                      result=dict(points=points, last_point=[2624, 1.1])))
        final = session.snapshot(0, 0)
        self.assertEqual(final["optics"]["focus_position"], 2624)
        self.assertFalse(final["optics"]["focus_moving"])
        self.assertIsNone(final["af_da"])

    def test_optics_without_a_run_and_camera_disconnect(self):
        self.replace(wm.Session, "loop", lambda session: None)
        session = self.start()
        session.ingest("camera", dict(Event="WheelMove", state="working", target=0))
        self.assertTrue(session.snapshot(0, 0)["optics"]["filter_moving"])
        session.ingest("camera", dict(Event="WheelMove", state="complete", position=0, filter_name="H"))
        session.ingest("camera", dict(Event="FocuserMove", state="working", current=4280, target=4310))
        snap = session.snapshot(0, 0)
        self.assertIsNone(snap["run"])
        optics = snap["optics"]
        self.assertEqual((optics["filter_position"], optics["filter_name"]), (0, "Ha"))
        self.assertFalse(optics["filter_moving"])
        self.assertIsNotNone(optics["filter_at"])
        self.assertEqual(optics["focus_position"], 4280)
        session.link("camera", False)
        for connected in (False, True):
            if connected:
                session.ingest("camera", dict(Event="Temperature", value=-12))
            cleared = session.snapshot(0, 0)["optics"]
            for key in ("focus_position", "focus_at", "filter_position", "filter_name", "filter_at"):
                self.assertIsNone(cleared[key], key)
            self.assertFalse(cleared["focus_moving"])
            self.assertFalse(cleared["filter_moving"])

    def test_optics_polls_are_read_only_and_matched_by_request(self):
        self.replace(wm.Session, "loop", lambda session: None)
        session = self.start()
        wire = Mock()
        events = [
            dict(Event="Version", firmware_ver_string="15.71"),
            dict(id=99, method="get_wheel_position", result=6),
            dict(id=1, method="get_focuser_info", code=0, result=dict(position=5081, state="idle")),
            dict(id=2, method="get_wheel_setting", result=dict(names=list("LRGBSHO"))),
            dict(id=3, method="get_wheel_position", result=5),
            dict(id=3, method="get_wheel_position", result=4),
        ]
        wire.recv.side_effect = [b"".join(json.dumps(e).encode() + b"\n" for e in events), b""]
        session.feeds[1].read(wire)
        self.assertEqual([json.loads(sent.args[0])["method"] for sent in wire.sendall.call_args_list],
                         ["get_focuser_info", "get_wheel_setting", "get_wheel_position"])
        o = session.snapshot(0, 0)["optics"]
        self.assertEqual((o["focus_position"], o["filter_name"]), (5081, "Ha"))
        self.assertIsNone(session.snapshot(0, 0)["run"])
        self.assertFalse(self.monitor.voice.messages)
        session.ingest("camera", dict(Event="WheelMove", state="complete", position=6))
        session.optics_reply("get_wheel_position", 3, o["filter_at"] - 1)
        self.assertEqual(session.snapshot(0, 0)["optics"]["filter_name"], "OIII")
        self.assertEqual(len(self.monitor.voice.messages), 1)

    def test_optics_recorded_readings_yield_to_hardware_and_never_move_devices(self):
        self.replace(wm.Session, "loop", lambda session: None)
        self.monitor.command("settings", dict(filter_order="l,r,g,b,s,h,o"))
        self.assertEqual(self.monitor.cfg["filter_order"], "LRGBSHO")
        with self.assertRaises(ValueError):
            self.monitor.command("settings", dict(filter_order="1,2,3"))
        session = self.start()
        session.ingest("camera", dict(Event="Temperature", value=-5))
        self.command("readings", position=0, filter="Ha")
        o = session.snapshot(0, 0)["optics"]
        self.assertEqual((o["filter_position"], o["filter_name"], o["filter_source"]), (5, "Ha", "app"))
        self.assertEqual((o["focus_position"], o["focus_source"]), (0, "app"))
        self.assertFalse(self.monitor.voice.messages)
        self.assertIsNone(session.snapshot(0, 0)["run"])
        session.ingest("camera", dict(Event="WheelMove", state="complete", position=4))
        session.ingest("camera", dict(Event="FocuserMove", state="complete", current=5002))
        o = session.snapshot(0, 0)["optics"]
        self.assertEqual((o["focus_position"], o["filter_name"]), (5002, "SII"))
        self.assertEqual(self.monitor.voice.messages, [("Filter changed to sulfur two.", "ding")])
        with self.assertRaises(ValueError):
            self.command("readings", position=421, filter="L")
        for kind in ("CloseEAF", "CloseEFW"):
            session.ingest("camera", dict(Event=kind, state="complete"))
        cleared = session.snapshot(0, 0)["optics"]
        self.assertIsNone(cleared["filter_name"])
        self.assertIsNone(cleared["focus_position"])

    def test_lost_connections_invalidate_telemetry_and_rebaseline_pier(self):
        session = self.start()
        s = session.state
        with s.lock:
            for method, result in (("scope_get_pierside", "pier_east"),
                                   ("scope_get_horiz_coord", [58, 135])):
                session.ingest("guida", dict(jsonrpc="2.0", method=method, result=result))
            session.ingest("camera", dict(Event="Temperature", value=-14))
            s.flip_watch.tick(s, time.time())
            for key in ("guida", "camera"):
                session.link(key, False)
                session.link(key, False)
                s.giu[key][0] -= 65
            self.assertEqual(s.wifi["scollegamenti"], 2)
            self.assertIsNone(s.pier)
            self.assertIsNone(s.pos_eq())
            self.assertFalse(s.camera)
            s.flip_watch.tick(s, time.time())
            s.passo()
            self.assertEqual(self.monitor.voice.messages[-1][1], "bip")
            session.ingest("guida", dict(jsonrpc="2.0", method="scope_get_pierside", result="pier_west"))
            session.ingest("camera", dict(Event="Temperature", value=-12))
            s.flip_watch.tick(s, time.time())
            self.assertIn("restored", self.monitor.voice.messages[-1][0])
            self.assertFalse(s.giu)
            self.assertFalse(any(e["tipo"] == "flip" for e in s.eventi))
            self.assertGreaterEqual(s.wifi["offline_s"], 130)

    def test_live_resume_end_reports_and_stale_commands(self):
        old = self.start()
        with self.assertRaises(ValueError):
            self.start()
        with self.assertRaises(ValueError):
            self.monitor.command("settings", {"ip": "10.0.0.15"})
        with self.assertRaises(ValueError):
            self.command("focus")
        self.command("pause")
        self.assertTrue(self.monitor.voice.muted)
        self.command("pause")
        self.assertFalse(self.monitor.voice.muted)
        self.restart()
        self.assertTrue(old.done.is_set())
        self.assertFalse(old.worker.is_alive())
        current = self.monitor.session
        self.assertNotEqual(current.id, old.id)
        self.assertEqual(current.state.cfg["ip"], self.ip)
        self.assertFalse(current.state.cfg["keep_awake"])
        with self.assertRaises(ValueError):
            self.monitor.command("end", {"session": old.id})
        for i in range(6):
            current.ingest("guida", dict(Event="GuideStep", RADistanceRaw=i / 10))
        snap = self.monitor.snapshot(100, 100, old.id)["session"]
        self.assertEqual(len(snap["frame"]), 6)
        self.assertTrue(snap["eventi"])
        self.assertFalse(self.monitor.snapshot(6, 100, current.id)["session"]["frame"])
        url = self.command("report")["url"]
        self.assertEqual(self.command("end")["url"], url)
        self.assertEqual(url, f"/reports/sessions/report_{current.id}.html")
        self.assertIsNone(self.monitor.session)
        current.ingest("guida", dict(Event="GuideStep"))
        self.assertEqual(current.state.n, 6)
        report = current.dir / Path(url).name
        self.assertIn("Guiding report", report.read_text(encoding="utf8"))
        self.assertIn(current.state.csv.name, report.read_text(encoding="utf8"))
        self.restart()
        self.assertIsNone(self.monitor.session)
        self.assertEqual({e["url"] for e in self.monitor.history()},
                         {url, f"/reports/sessions/report_{old.id}.html"})

    def test_simulator_filter_preview_speaks_each_request_even_for_same_filter(self):
        session = self.start(demo=True)
        choices = [("Ha", "hydrogen alpha"), ("Ha", "hydrogen alpha"),
                   ("OIII", "oxygen three"), ("SII", "sulfur two"), ("L", "luminance"),
                   ("R", "red"), ("G", "green"), ("B", "blue")]
        with session.state.lock:
            for label, spoken in choices:
                self.command("filter", filter=label)
                self.assertEqual(self.monitor.voice.messages[-1], (f"Filter changed to {spoken}.", "ding"))
            session.capture_alerts(time.time() + 10)
            self.assertEqual(self.monitor.voice.messages,
                             [(f"Filter changed to {name}.", "ding") for _, name in choices])
            timeline = [e["testo"] for e in session.state.tutti_eventi]
            self.assertEqual(timeline[-len(choices):], [f"Filter changed to {label}" for label, _ in choices])

    def test_simulator_autorun_and_filter_previews_play_independently(self):
        session = self.start(demo=True)
        with session.state.lock:
            self.command("autorun")
            self.command("autorun")
            self.command("filter", filter="Ha")
            self.command("autorun")
            session.capture_alerts(time.time() + 10)
            done = ("Autorun complete.", "ding")
            self.assertEqual(self.monitor.voice.messages,
                             [done, done, ("Filter changed to hydrogen alpha.", "ding"), done])
            timeline = [e["testo"] for e in session.state.tutti_eventi]
            self.assertEqual(timeline[-4:], ["Autorun complete", "Autorun complete",
                                            "Filter changed to Ha", "Autorun complete"])
            run = session.snapshot(0, 0)["run"]
            self.assertEqual((run["mode"], run["state"]), ("Autorun", "complete"))
            self.assertGreater(run["total"], 0)
            self.assertEqual(run["completed"], run["total"])

    def test_simulator_previews_log_while_paused_or_muted_without_replaying(self):
        session = self.start(demo=True)

        def preview_both():
            self.assertTrue(self.monitor.voice.muted)
            self.command("filter", filter="OIII")
            self.command("autorun")
            timeline = [e["testo"] for e in session.state.tutti_eventi]
            self.assertEqual(timeline[-2:], ["Filter changed to OIII", "Autorun complete"])
            self.assertFalse(self.monitor.voice.messages)

        with session.state.lock:
            self.command("pause")
            preview_both()
            self.command("pause")
            session.capture_alerts(time.time() + 10)
            self.assertFalse(self.monitor.voice.messages)
            self.monitor.command("settings", {"voce": False})
            preview_both()
            self.monitor.command("settings", {"voce": True})
            session.capture_alerts(time.time() + 10)
            self.assertFalse(self.monitor.voice.messages)
            self.command("autorun")
            self.assertEqual(self.monitor.voice.messages, [("Autorun complete.", "ding")])

    def test_simulator_rejects_missing_or_invalid_filter_names(self):
        session = self.start(demo=True)
        with session.state.lock:
            before = session.state.ne
            for fields in ({}, {"filter": ""}, {"filter": "unsupported"}, {"filter": None},
                           {"filter": 1}, {"filter": []}, {"filter": {}}):
                with self.subTest(fields=fields), self.assertRaises(ValueError):
                    self.command("filter", **fields)
            self.assertEqual(session.state.ne, before)
            self.assertFalse(self.monitor.voice.messages)

    def test_filter_and_autorun_previews_cannot_inject_live_events(self):
        self.replace(wm.Session, "loop", lambda session: None)
        session = self.start()
        with session.state.lock:
            before = session.state.ne
            for name, args in (("filter", {"filter": "Ha"}), ("autorun", {}), ("run", {}), ("stoprun", {})):
                with self.subTest(name=name), self.assertRaises(ValueError):
                    self.command(name, **args)
            self.assertEqual(session.state.ne, before)
            self.assertIsNone(session.snapshot(0, 0)["run"])
            self.assertFalse(self.monitor.voice.messages)

    def timed_demo(self):
        """Step the simulator and camera event clock together without sleeping."""
        self.replace(wm.Session, "loop", lambda session: None)
        clock = Mock(return_value=1_800_000_000.0)
        self.replace(wm.time, "time", clock)
        session = self.start(demo=True)

        def tick(seconds=1):
            clock.return_value += seconds
            now = clock.return_value
            with session.state.lock:
                session.simulate(now)
                session.sync_exposure(now)
                session.capture_alerts(now)
                session.state.flip_watch.tick(session.state, now)
                return session.snapshot(0, 0)

        return tick

    def test_simulator_optics_visible_before_a_run_and_after_filter_preview(self):
        tick = self.timed_demo()
        initial = tick(0)["optics"]
        self.assertIsInstance(initial["focus_position"], int)
        self.assertEqual(initial["filter_name"], "L")
        self.assertIsNotNone(initial["filter_position"])
        self.command("filter", filter="SII")
        preview = tick()
        self.assertIsNone(preview["run"])
        self.assertEqual(preview["optics"]["filter_name"], "SII")
        self.assertNotEqual(preview["optics"]["filter_position"], initial["filter_position"])
        self.assertEqual(preview["optics"]["focus_position"], initial["focus_position"])

    def test_timed_demo_updates_focus_position_under_the_active_filter(self):
        tick = self.timed_demo()
        self.command("run")
        tick(14)
        positions = set()
        for _ in range(4):
            snap = tick()
            self.assertEqual(snap["demo_phase"], "autofocus")
            optics = snap["optics"]
            self.assertEqual(optics["filter_name"], "OIII")
            self.assertIsInstance(optics["focus_position"], int)
            positions.add(optics["focus_position"])
        self.assertGreater(len(positions), 1)
        finished = tick()
        self.assertIsNone(finished["af_da"])
        self.assertFalse(finished["optics"]["focus_moving"])
        self.assertEqual(finished["optics"]["filter_name"], "OIII")

    def test_timed_demo_repeats_all_phases_and_announces_each_change_once(self):
        tick = self.timed_demo()
        starts = (0, 8, 23, 31, 53, 61, 76, 84)
        transitions = {t: "exposing" for t in starts}
        for t in starts[1:]:
            transitions[t - 4], transitions[t - 2] = "dither", "dither_settling"
        transitions.update({12: "filter", 15: "autofocus", 35: "flip", 39: "settling",
                            42: "filter", 45: "autofocus", 65: "filter", 68: "autofocus", 88: None})
        focus, focused = "Autofocus running, alerts paused", "Autofocus finished"
        speech = {
            12: "Filter changed to oxygen three.", 15: focus, 19: focused,
            35: "Meridian flip started.", 39: "Meridian flip complete.",
            42: "Filter changed to hydrogen alpha.", 45: focus, 49: focused,
            65: "Filter changed to sulfur two.", 68: focus, 72: focused,
            88: "Autorun complete.",
        }
        messages = self.monitor.voice.messages
        for _ in range(2):
            messages.clear()
            self.command("run")
            start, phase = time.time(), None
            for elapsed in range(90):
                snapshot = tick(0 if elapsed == 0 else 1)
                run = snapshot["run"]
                phase = transitions.get(elapsed, phase)
                self.assertEqual(snapshot["demo_phase"], phase, elapsed)
                self.assertEqual(snapshot["demo_running"], elapsed < 88)
                self.assertEqual([text for text, _ in messages],
                                 [notice for t, notice in speech.items() if t <= elapsed], elapsed)
                if elapsed == 0:
                    original = snapshot["mount"]["pier"]
                    self.assertIn(original, ("East", "West"))
                self.assertEqual(snapshot["mount"]["pier"] == original, elapsed < 39)
                self.assertEqual(snapshot["af_da"] is not None, phase == "autofocus")
                if elapsed < 88:
                    self.assertEqual(run["estimated_finish"], start + 88)
                index = sum(elapsed >= t for t in starts)
                self.assertEqual((run["frame"], run["completed"], run["total"]),
                                 (index, index - int(phase == "exposing"), 8), elapsed)
                if phase == "exposing":
                    self.assertEqual((run["state"], run["duration"]), ("exposing", 4))
                    self.assertEqual(run["filter_name"], ("L", "OIII", "Ha", "SII")[(index - 1) // 2])
                    sample = snapshot["frame"][-1]
                    self.assertFalse(sample["dither"] or sample["settle"], elapsed)
                elif phase in ("dither", "dither_settling"):
                    sample = snapshot["frame"][-1]
                    self.assertEqual(sample["t"], start + elapsed)
                    self.assertTrue(sample["dither" if phase == "dither" else "settle"])
            self.assertEqual(run["state"], "complete")
            samples = snapshot["frame"][-snapshot["cfg"]["frame_rms"]:]
            usable = sum(not (f["dither"] or f["settle"]) for f in samples)
            self.assertLess(usable, len(samples))
            self.assertEqual(snapshot["rms"]["n"], usable)
            events = [e for e in snapshot["eventi"] if e["t"] >= start]
            self.assertEqual([e["t"] - start for e in events if e["tipo"] == "dither"],
                             [t - 4 for t in starts[1:]])
            self.assertEqual([e["t"] - start for e in events if e["testo"] == "Settling done"],
                             list(starts[1:]))

    def test_dither_samples_follow_phase_boundaries_even_when_guide_ticks_drift(self):
        tick = self.timed_demo()
        self.command("run")
        tick(0)
        tick(4.01)
        self.assertTrue(tick(1)["frame"][-1]["dither"])
        # The phase changes 10 ms before the next guide tick is due.
        # Publish the first settling sample at the boundary.
        settled = tick(.99)
        self.assertEqual(settled["demo_phase"], "dither_settling")
        self.assertTrue(settled["frame"][-1]["settle"])
        tick(1.01)
        exposing = tick(.99)
        self.assertEqual(exposing["demo_phase"], "exposing")
        self.assertFalse(exposing["frame"][-1]["settle"])

    def test_timed_demo_rejects_overlapping_previews_and_stops_without_delayed_events(self):
        tick = self.timed_demo()
        for when, phase in ((5, "dither"), (7, "dither_settling"), (16, "autofocus"), (37, "flip")):
            self.command("run")
            first = tick(0)
            for action in ("run", "filter", "autorun", "focus", "side"):
                with self.subTest(action=action), self.assertRaises(ValueError):
                    self.command(action, **({"filter": "Ha"} if action == "filter" else {}))
            self.assertEqual(tick(when)["demo_phase"], phase)
            self.command("stoprun")
            stopped = tick(0)
            self.assertIsNone(stopped["demo_phase"])
            self.assertIsNone(stopped["af_da"])
            self.assertFalse(stopped["demo_running"])
            self.assertEqual(stopped["run"]["state"], "stopped")
            messages = list(self.monitor.voice.messages)
            later = tick(95)
            self.assertEqual(later["id"], first["id"])
            self.assertEqual(later["mount"]["pier"], first["mount"]["pier"])
            self.assertEqual(later["run"]["state"], "stopped")
            self.assertFalse(later["frame"][-1]["dither"] or later["frame"][-1]["settle"])
            self.assertEqual(later["eventi"], stopped["eventi"])
            self.assertEqual(self.monitor.voice.messages, messages)
            self.assertNotIn(("Autorun complete.", "ding"), messages)

    def test_timed_demo_recovers_after_a_late_tick_without_shifting_the_finish(self):
        tick = self.timed_demo()
        self.command("run")
        first = tick(0)
        self.assertEqual(tick(59.5)["demo_phase"], "dither_settling")
        run = tick(2)["run"]
        self.assertEqual((run["frame"], run["completed"], run["total"]), (6, 5, 8))
        self.assertEqual((run["group"], run["groups"], run["group_frame"], run["group_total"]),
                         (3, 4, 2, 2))
        self.assertEqual(run["estimated_finish"], first["t"] + 88)
        self.assertEqual(run["started"], first["t"] + 61)
        finished = tick(27)
        self.assertEqual(finished["run"]["state"], "complete")
        self.assertEqual(sum(e["tipo"] == "dither" for e in finished["eventi"]), 7)
        self.assertEqual(sum(e["testo"] == "Settling done" for e in finished["eventi"]), 7)
        self.assertEqual(len(self.monitor.voice.messages), 12)

    def test_timed_demo_pausing_alerts_does_not_pause_frames_or_replay_speech(self):
        tick = self.timed_demo()
        self.command("run")
        self.command("pause")
        for _ in range(88):
            snapshot = tick()
        self.assertFalse(snapshot["demo_running"])
        self.assertEqual((snapshot["run"]["state"], snapshot["run"]["completed"]), ("complete", 8))
        self.command("pause")
        tick()
        self.assertEqual(self.monitor.voice.messages, [])

    def test_simulation_never_persists_demo_coordinates_or_auto_resumes(self):
        self.monitor.command("settings", {"ip": self.ip, "lat": 39.5, "lon": -90.2,
                                          "location_set": True})
        session = self.start(demo=True)
        self.assertFalse(session.feeds)
        with session.state.lock:
            session.simulate(time.time())
            self.assertTrue(session.state.n)
            self.assertFalse(session.state.cfg["ip"])
            self.command("focus")
            session.simulate(session.focus_end + .5)
            self.assertIsNone(session.state.af)
            self.command("target")
            self.assertTrue(session.state.oggetto)
            self.command("target", clear=True)
            self.assertIsNone(session.state.oggetto)
        self.restart()
        self.assertIsNone(self.monitor.session)
        self.assertEqual(self.monitor.cfg["ip"], self.ip)
        self.assertEqual(self.monitor.cfg["lat"], 39.5)
        self.assertEqual(self.monitor.cfg["lon"], -90.2)
        self.assertTrue(self.monitor.history()[0]["demo"])


if __name__ == "__main__":
    unittest.main()
