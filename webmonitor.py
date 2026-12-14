"""Guida Monitor's macOS background service. Browser windows are only clients."""
import argparse
import ipaddress
import json
import logging
import math
import os
from pathlib import Path
import random
import re
import signal
import socket
import subprocess
import tempfile
import threading
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

import app
import astro
import lingua
import report
from capture import Capture, filter_label
from flip_watch import FlipWatch
from mac_voice import MacVoice
from optics import Optics, steps

UI = Path(__file__).resolve().parent / "ui"
APP_READER = UI.parent / "Red Snake Reader.app"
APP_ID = "guida-monitor-mac"
SPOKEN_FILTERS = {"OIII": "oxygen three", "Ha": "hydrogen alpha", "SII": "sulfur two",
                  "L": "luminance", "R": "red", "G": "green", "B": "blue"}
DEMO_FILTERS = ("L", "OIII", "Ha", "SII")
DEMO_WHEEL = ("L", "R", "G", "B", "SII", "Ha", "OIII")
DEMO_PER_FILTER = 2
DEMO_SECONDS = 4
DEMO_DITHER_SECONDS = 2


def read_asiair_app(*, request=False):
    """Launch the signed reader with its own macOS permissions, independently of the browser."""
    try:
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "result"
            output.touch(mode=0o600)
            cmd = ["/usr/bin/open", "-n", "-g", "-j", "-W", "--stdout", str(output), str(APP_READER)]
            if request:
                cmd.extend(["--args", "--request"])
            subprocess.run(cmd, check=True, timeout=8, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            with output.open("rb") as stream:
                result = json.loads(stream.read(1024))
            if isinstance(result, dict):
                return result
    except (OSError, subprocess.SubprocessError, ValueError):
        pass
    return {"status": "unavailable"}


def demo_schedule():
    """Durations in seconds, including guider and camera operations."""
    for group in range(len(DEMO_FILTERS)):
        if group == len(DEMO_FILTERS) // 2:
            yield "flip", 4
            yield "settling", 3
        if group:
            yield "filter", 3
            yield "autofocus", 4
        for sub in range(DEMO_PER_FILTER):
            # Dither after any flip and focus, just before the next light.
            if group or sub:
                yield "dither", DEMO_DITHER_SECONDS
                yield "dither_settling", 2
            yield "exposing", DEMO_SECONDS


DEMO_SCHEDULE = tuple(demo_schedule())
DEMO_DURATION = sum(seconds for _, seconds in DEMO_SCHEDULE)
DEFAULTS = dict(app.DEFAULT, lingua="en", volume=80, keep_awake=True, location_set=False, filter_order="",
                support="tripod", counterweight="none")
LIMITS = {
    "volume": (5, 100), "soglia": (0.1, 10), "conferma_s": (0, 600), "ripeti_s": (10, 3600),
    "lost_conferma_s": (5, 600), "ferma_avviso_min": (1, 120), "flip_min": (0, 60),
    "avviso_flip_min": (0, 60), "lat": (-90, 90), "lon": (-180, 180),
    "condensa_soglia": (10, 99), "condensa_min": (1, 120)
}
OPTIONS = {
    "montatura": ("skywatcher", "celestron", "zwo", "am5"),
    "tubo": ("rifrattore", "piccolo", "newton", "sct", "rc", "cat91", "cat91red", "cat91grey"),
    "support": ("tripod", "pier90"),
    "counterweight": ("none", "black5"),
}
SWITCHES = {"voce", "condensa_on", "keep_awake", "location_set"}
KEYS = set(LIMITS) | set(OPTIONS) | SWITCHES | {"ip", "filter_order"}
NETWORKS = [ipaddress.ip_network(n) for n in
            ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16")]


def address(value):
    try:
        ip = ipaddress.IPv4Address(str(value).strip())
        if any(ip in network for network in NETWORKS):
            return str(ip)
    except ValueError:
        pass
    raise ValueError("Enter the ASIAIR’s local IPv4 address from its Wi-Fi settings.")


def validate(values):
    if not isinstance(values, dict) or set(values) - KEYS:
        raise ValueError("Unknown setting.")
    clean = {}
    for k, v in values.items():
        if k in SWITCHES and isinstance(v, bool):
            clean[k] = v
        elif k == "ip" and isinstance(v, str):
            clean[k] = address(v) if v else ""
        elif k == "filter_order" and isinstance(v, str):
            order = re.sub(r"[,\s]", "", v).upper()
            if not re.fullmatch("[LRGBSHO]{0,12}", order):
                raise ValueError("Use L, R, G, B, S, H or O in wheel order.")
            clean[k] = order
        elif k in OPTIONS and v in OPTIONS[k]:
            clean[k] = v
        elif k in LIMITS and type(v) in (int, float) and LIMITS[k][0] <= v <= LIMITS[k][1]:
            if isinstance(DEFAULTS[k], int) and v != int(v):
                raise ValueError(f"Use a whole number for {k}.")
            clean[k] = type(DEFAULTS[k])(v)
        else:
            raise ValueError(f"Invalid value for {k}.")
    return clean


def atomic_json(path, obj):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, indent=2, allow_nan=False), encoding="utf8")
    tmp.replace(path)


def parse_line(line):
    def number(raw):
        val = float(raw)
        if not math.isfinite(val):
            raise ValueError("Non-finite value")
        return val
    obj = json.loads(line, parse_float=number, parse_constant=number)
    if not isinstance(obj, dict):
        raise ValueError("Expected an event")
    return obj


class Stream(threading.Thread):
    """One cancellable, reconnecting ASIAIR feed per service port."""
    def __init__(self, session, name, port):
        super().__init__(daemon=True, name=name)
        self.run_state, self.port = session, port
        self.conn = None
        self.error = ''

    def stop(self):
        conn = self.conn
        if conn:
            try:
                conn.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def run(self):
        session = self.run_state
        while not session.done.is_set():
            try:
                with socket.create_connection((session.state.cfg["ip"], self.port), 5) as conn:
                    self.conn = conn
                    conn.settimeout(1)
                    conn.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
                    self.read(conn)
            except (OSError, ValueError) as exc:
                if str(exc) != self.error and not session.done.is_set():
                    logging.warning("%s connection: %s", self.name, exc)
                    self.error = str(exc)
            finally:
                self.conn = None
                session.link(self.name, False)
            session.done.wait(3 if self.port == 4400 else 5)

    def read(self, conn):
        pending, request_id, next_poll = b"", 0, 0
        last = time.monotonic()
        guide = self.name == "guida"
        heartbeat = last + 8
        next_location = 0
        # Only continue polling getters that actually reply. Event-only firmware
        # receives one initial read per getter and the usual connection checks.
        queries, supported = {}, set()
        checked_optics = False

        def ask(method):
            nonlocal request_id
            request_id += 1
            queries[request_id] = (method, time.time())
            conn.sendall((json.dumps(dict(method=method, params=[], id=request_id)) + "\r\n").encode())

        while not self.run_state.done.is_set():
            now = time.monotonic()
            if now - last > (20 if guide else 60):
                return
            if guide and now >= next_poll:
                # Read-only queries. Prefer RA/Dec with the mount's sidereal time.
                methods = ["get_app_state", "scope_get_ra_dec", "scope_get_horiz_coord", "scope_get_pierside"]
                if now >= next_location:
                    methods.insert(0, "scope_get_location")
                    next_location = now + 60
                for method in methods:
                    request_id += 1
                    line = json.dumps({"method": method, "id": request_id}) + "\r\n"
                    conn.sendall(line.encode())
                next_poll = now + 2.5
            if not guide and now >= heartbeat:
                # A passive port 4700 listener gets evicted by some firmware.
                request_id += 1
                line = json.dumps({"method": "test_connection", "id": request_id}) + "\r\n"
                conn.sendall(line.encode())
                queries.clear()
                for method in sorted(supported):
                    ask(method)
                supported.clear()
                heartbeat = now + 8
            try:
                block = conn.recv(65536)
            except socket.timeout:
                continue
            if not block:
                return
            pending += block
            if len(pending) > 2**20:
                return
            while b"\n" in pending:
                raw, pending = pending.split(b"\n", 1)
                try:
                    event = parse_line(raw)
                    # A keepalive reply is not telemetry or proof of a fresh camera feed.
                    if not guide and "Event" not in event:
                        query = queries.pop(event.get("id"), None)
                        if (query and event.get("method", query[0]) == query[0]
                                and not event.get("error") and event.get("code", 0) == 0
                                and self.run_state.optics_reply(query[0], event.get("result"), query[1])):
                            if query[0] in ("get_focuser_info", "get_wheel_position"):
                                supported.add(query[0])
                        continue
                    if not ("Event" in event or "jsonrpc" in event):
                        continue
                    self.run_state.ingest(self.name, event, raw)
                    if not guide and not checked_optics and event.get("Event") == "Version":
                        checked_optics = True
                        ask("get_focuser_info")
                        if not self.run_state.state.cfg.get("filter_order"):
                            ask("get_wheel_setting")
                        ask("get_wheel_position")
                    self.error = ""
                    last = time.monotonic()
                except (ValueError, KeyError, TypeError, AttributeError, IndexError, OverflowError, RecursionError):
                    continue


class MountState(app.Stato):
    """Use live equatorial coordinates when available. Keep fallback data separate."""
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.reset_mount()

    def reset_mount(self):
        self.pier = self.alt = self.az = None
        self.pos_storia.clear()
        self.scope_lat = self.eq = self.horizontal = self.projected = None
        self.eq_time = self.horizontal_time = 0

    @property
    def mount_lat(self):
        return self.cfg["lat"] if self.cfg["location_set"] else self.scope_lat

    @property
    def pole(self):
        dec = self.projected["dec"] if self.projected else 0
        if abs(dec) >= 89.999:
            return "north" if dec > 0 else "south"
        return None

    def da_guida(self, event):
        method = event.get("method")
        if method not in ("scope_get_location", "scope_get_ra_dec", "scope_get_horiz_coord"):
            return super().da_guida(event)
        result = event.get("result")
        count = 3 if method == "scope_get_ra_dec" else 2
        if (not isinstance(result, list) or len(result) < count or
                not all(type(v) in (float, int) and math.isfinite(v) for v in result[:count])):
            return
        now = time.monotonic()
        if method == "scope_get_location":
            if not -90 <= result[0] <= 90:
                return
            self.scope_lat = result[0]  # Use latitude for the mount without changing personal settings.
        elif method == "scope_get_ra_dec":
            ra, dec, lst = result[:3]
            if not (0 <= ra <= 24 and -90 <= dec <= 90 and 0 <= lst <= 24):
                return
            self.eq = dict(ra=ra * 15 % 360, dec=dec, ha=astro.wrap180((lst - ra) * 15))
            self.eq_time = now
        else:
            alt, az = result[:2]
            if not (-90 <= alt <= 90 and -360 <= az <= 360):
                return
            self.horizontal = (alt, az % 360)
            self.horizontal_time = now
        self.resolve_mount()

    def resolve_mount(self):
        now = time.monotonic()
        lat = self.mount_lat
        if self.eq and now - self.eq_time < 10 and lat is not None:
            self.projected = self.eq
            alt, az = astro.hadec_to_altaz(self.eq["ha"], self.eq["dec"], lat)
        elif self.horizontal and now - self.horizontal_time < 10:
            self.projected = None
            alt, az = self.horizontal
        else:
            self.alt = self.az = self.projected = None
            self.pos_storia.clear()
            return
        if self.alt != alt or self.az != az or not self.pos_storia or time.time() - self.pos_storia[-1][0] > 2:
            self.pos_storia.append((time.time(), alt, az))
        self.alt, self.az = alt, az

    def pos_eq(self):
        if self.projected:
            return dict(self.projected)
        if self.alt is None or not self.cfg["location_set"]:
            return None
        return super().pos_eq()


class Session:
    def __init__(self, root, cfg, voice, demo):
        self.demo, self.done, self.feeds = demo, threading.Event(), []
        self.id = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        self.dir = root / ("demo" if demo else "sessions")
        self.awake = None
        self.resumed_frame = False
        self.next_replay = self.next_frame = self.focus_end = 0
        self.demo_next_at = None
        self.demo_frame = 0
        self.demo_phase = self.demo_phase_start = None
        self.demo_flipped = False
        self.side = "West"
        self.startup_alerted = set()
        if demo:
            cfg = dict(cfg, ip="", lat=45., lon=10., location_set=True)
        self.state = s = MountState(cfg, voice, session_path=self.dir / f"sessione_{self.id}.csv")
        self.reset_camera()
        if demo:
            self.optics.focus(5940, time.time(), "focuser")
            self.capture.observe_filter(0, "L")
            self.optics.filter_at = time.time()
            self.optics.filter_source = "wheel"
        s.replay = []
        s.flip_watch = FlipWatch()
        s.voce_controllata = True
        s.evento("Simulator started" if demo else "Listening for ASIAIR data")
        if not demo:
            self.feeds = [Stream(self, "guida", 4400), Stream(self, "camera", 4700)]
        self.worker = threading.Thread(target=self.loop, name="alerts", daemon=True)

    def start(self):
        for feed in self.feeds:
            feed.start()
        self.worker.start()

    def power(self, enable):
        if self.awake and self.awake.poll() is not None:
            self.awake = None
        if enable and not self.awake:
            try:
                self.awake = subprocess.Popen(["/usr/bin/caffeinate", "-i", "-w", str(os.getpid())],
                                              stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
            except OSError:
                logging.exception("Idle sleep assertion unavailable")
        elif not enable and self.awake:
            self.awake.terminate()
            try:
                self.awake.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self.awake.kill()
                self.awake.wait()
            self.awake = None

    def reset_camera(self):
        self.capture = Capture()
        self.optics = Optics()
        self.capture.set_filter_names(list(DEMO_WHEEL if self.demo else self.state.cfg.get("filter_order", "")))

    def start_app_read(self, *, request=False):
        """Start once per camera connection or on an explicit retry, under the session lock."""
        s, o = self.state, self.optics
        if self.demo or not s.connesso_camera or self.done.is_set() or o.reader == "reading":
            return
        if not APP_READER.is_dir():
            return
        o.reader = "reading"
        o.reader_skip.clear()

        def read():
            result = read_asiair_app(request=True) if request else read_asiair_app()
            with s.lock:
                if self.done.is_set() or self.optics is not o or not s.connesso_camera:
                    return
                status = result.get("status")
                if status != "ok":
                    o.reader = status if status in ("permission", "closed", "ambiguous") else "unavailable"
                    return
                position, label = steps(result.get("position")), filter_label(result.get("filter"))
                if label not in DEMO_WHEEL:
                    label = None
                # A device event or manual entry may have arrived during the read.
                if (o.focus_source is not None or o.focus_moving or s.af or "focus" in o.reader_skip):
                    position = None
                if o.filter_source is not None or o.filter_moving or "wheel" in o.reader_skip:
                    label = None
                self.apply_readings(position, label, "asiair")
                known = int(o.focus_source is not None) + int(o.filter_source is not None)
                o.reader = ("unavailable", "partial", "ok")[known]

        threading.Thread(target=read, name="asiair-reader", daemon=True).start()

    def optics_reply(self, method, result, requested_at):
        """A matched status reply never establishes the camera connection by itself."""
        with self.state.lock:
            if self.done.is_set() or not self.state.connesso_camera:
                return False
            o, now = self.optics, time.time()
            if method == "get_focuser_info" and isinstance(result, dict):
                if o.focus_source not in ("app", "asiair") and o.focus_at and o.focus_at > requested_at:
                    return True
                if result.get("state") in ("close", "closed", "disconnected"):
                    o.focuser_event(dict(Event="CloseEAF", state="complete"), now)
                    return False
                if o.focus(result.get("position"), now, "focuser"):
                    o.focus_moving = result.get("state") == "moving"
                    return True
            if method == "get_wheel_setting" and isinstance(result, dict):
                if not self.state.cfg.get("filter_order"):
                    self.capture.set_filter_names(result.get("names"))
            if method == "get_wheel_position":
                if o.filter_moving or (o.filter_source not in ("app", "asiair") and
                                       o.filter_at and o.filter_at > requested_at):
                    return True
                if self.capture.observe_filter(result):
                    o.filter_at, o.filter_source, o.app_filter = now, "wheel", None
                    self.capture_alerts(now)
                    return True
            return False

    def note_readings(self, args):
        """Record an initial reading from the ASIAIR display, without generating device events."""
        position, label = args.get("position"), args.get("filter")
        if (self.demo or not self.state.connesso_camera or
                (position is None and label is None) or
                (position is not None and steps(position) is None) or
                (label is not None and label not in DEMO_WHEEL)):
            raise ValueError("Check the ASIAIR connection and readings.")
        o = self.optics
        if (position is not None and (o.focus_source not in (None, "app", "asiair") or o.focus_moving or self.state.af)
                or label is not None and (o.filter_source not in (None, "app", "asiair") or o.filter_moving)):
            raise ValueError("New hardware data arrived. Check the latest readings.")
        self.apply_readings(position, label, "app")

    def apply_readings(self, position, label, source):
        o, now = self.optics, time.time()
        if position is not None:
            o.focus(position, now, source)
        if label is not None:
            o.app_filter = (self.capture.initial_filter(label), label)
            o.filter_at, o.filter_source = now, source

    def link(self, name, connected):
        s = self.state
        with s.lock:
            key = "connesso_" + name
            if getattr(s, key) == connected or self.done.is_set():
                return
            setattr(s, key, connected)
            if connected:
                s.conn_su(name)
                if name == "camera":
                    self.start_app_read()
            else:
                s.conn_giu(name)
                if name == "guida":
                    s.reset_mount()
                    s.flip_watch.reset_side()
                    s.app_state = "?"
                    if s.flip_manuale:
                        s.flip_manuale.pop("guida_da", None)
                        s.flip_manuale.pop("lato_cambiato", None)
                else:
                    s.camera.clear()
                    self.reset_camera()
                    self.resumed_frame = False

    def ingest(self, name, event, raw=b"", *, at=None):
        s = self.state
        with s.lock:
            if self.done.is_set():
                return
            self.link(name, True)
            if name == "guida":
                if event.get("method") == "scope_get_pierside":
                    side = str(event.get("result")).lower()
                    if "east" not in side and "west" not in side:
                        s.pier = None
                        return
                s.da_guida(event)
            else:
                kind = event.get("Event")
                now = time.time() if at is None else at
                event = self.optics.focuser_event(event, now)
                if kind in ("CloseEFW", "OpenEFW") and event.get("state") == "complete":
                    self.capture.forget_wheel()
                    self.optics.clear_filter()
                if kind in ("Sequence", "Exposure", "SaveImage", "WheelMove"):
                    before = self.capture.active_filter()
                    self.capture.ingest(event, now)
                    self.optics.filter_event(event, before, self.capture.active_filter(), now)
                    if kind in ("Sequence", "Exposure"):
                        self.sync_exposure(now)
                    self.capture_alerts(now)
                    # Do not write target and file paths to the unknown-event log.
                    return
                s.da_camera(event, raw or json.dumps(event).encode())

    def capture_alerts(self, now):
        # Called under the session lock by camera events and the background clock.
        # Consume changes even while muted so resuming cannot replay old alerts.
        s = self.state
        speak = s.cfg["voce"] and not s.pausa
        for name in self.capture.take_filter_changes(now, wait_for_name=speak):
            s.evento(f"Filter changed to {name}" if name else "Filter changed", "state")
            if speak:
                label = SPOKEN_FILTERS.get(name, name)
                s.voce.di(f"Filter changed to {label}." if label else "Filter changed.", "ding")
        if self.capture.take_autorun_complete():
            s.evento("Autorun complete", "ok")
            if speak:
                s.voce.di("Autorun complete.", "ding")

    def sync_exposure(self, now):
        # Feed the same science exposure to the dashboard and lost-star timer.
        # A preview, plate solve or autofocus sub must not reset that timer.
        run, camera = self.capture.snapshot(now), self.state.camera
        started = run["started"] if run else None
        if camera.get("posa_inizio") != started:
            self.resumed_frame = False
            camera["posa_inizio"] = started
            if started is not None:
                camera.update(posa_s=run["duration"], gain=run["gain"])

    def restore_frame(self, saved):
        """Allow a short service update to preserve an in-progress exposure."""
        now = time.time()
        if (not self.demo and isinstance(saved, dict)
                and saved.get("ip") == self.state.cfg["ip"]
                and type(saved.get("time")) in (int, float)
                and 0 <= now - saved["time"] < 20
                and self.capture.restore(saved.get("run"), now)):
            run = self.capture.snapshot(now)
            if run["filter_name"] or run["filter_position"] is not None:
                self.optics.filter_at, self.optics.filter_source = (run["started"], "camera")
            self.state.camera.update(posa_inizio=run["started"], posa_s=run["duration"], gain=run["gain"])
            self.resumed_frame = True

    def simulate_filter(self, name):
        """Replay a wheel change, including when previewing the same label again."""
        filters = DEMO_WHEEL
        if name not in filters:
            raise ValueError("Choose a simulator filter.")
        self.demo_frame = 0
        slot = filters.index(name)
        # Each preview has its own silent starting position. The second event
        # follows the normal change detector and speech path.
        self.ingest("camera", dict(Event="Sequence", state="reset"))
        for index in ((slot - 1) % len(filters), slot):
            self.ingest("camera", dict(Event="WheelMove", state="complete",
                                       position=index, filter_name=filters[index]))

    def simulate_autorun(self):
        """Fast-forward an independent example to the last frame, with no timer."""
        self.demo_frame = 0
        self.ingest("camera", dict(Event="Sequence", state="start"))
        self.ingest("camera", dict(Event="Sequence", state="frame_start", frame_type="light",
                                   target={"current_name": "Simulated field"},
                                   frame_summary={"current_index": 6, "complete_num": 5, "total": 6}))
        self.ingest("camera", dict(Event="Exposure", state="start", page="autosave", exp_us=60000000))
        self.ingest("camera", dict(Event="Exposure", state="complete", page="autosave"))
        self.ingest("camera", dict(Event="Sequence", state="frame_complete",
                                   frame_summary={"complete_num": 6, "total": 6}))
        self.ingest("camera", dict(Event="Sequence", state="complete"))

    def start_demo_run(self):
        if self.state.af or self.state.flip_manuale is not None:
            raise ValueError("Finish autofocus or exit manual flip mode first.")
        now = time.time()
        self.demo_frame = 0
        self.demo_steps = iter(DEMO_SCHEDULE)
        self.demo_flipped = False
        self.demo_finish_at = now + DEMO_DURATION
        self.demo_next_at = now
        self.state.flip_watch.reset_side()
        self.state.assest_fino = now
        # A fresh wheel baseline keeps the first filter silent, including on replay.
        self.ingest("camera", dict(Event="Sequence", state="reset"), at=now)
        self.ingest("camera", dict(Event="Sequence", state="start"), at=now)
        self.state.evento("Simulated Autorun started", "state")
        self.advance_demo_run(now)

    def stop_demo_run(self):
        if self.demo_next_at is None:
            raise ValueError("No simulated Autorun is running.")
        # Discard the scheduled transitions. Cancelling an example must not
        # generate a false focus failure or change the pier side later.
        if self.demo_phase == "autofocus":
            self.state.af = None
            self.optics.focus_moving = False
            self.state.evento("Simulated autofocus cancelled", "af")
        self.demo_next_at = self.demo_phase = self.demo_phase_start = None
        self.ingest("guida", dict(jsonrpc="2.0", method="get_app_state", result="Guiding"))
        self.state.assest_fino = time.time()
        self.ingest("camera", dict(Event="Sequence", state="stop"))
        self.state.evento("Simulated Autorun stopped", "state")

    def demo_progress(self, finished):
        group, offset = divmod(self.demo_frame - 1, DEMO_PER_FILTER)
        group_frame = dict(current_index=offset + 1, complete_num=offset + int(finished),
                           total=DEMO_PER_FILTER)
        seq = dict(current_index=group + 1, total=len(DEMO_FILTERS), current_type="light",
                   frame=group_frame)
        summary = dict(current_index=self.demo_frame, complete_num=self.demo_frame if finished else self.demo_frame - 1,
                       total=len(DEMO_FILTERS) * DEMO_PER_FILTER)
        return dict(Event="Sequence", state="frame_complete" if finished else "frame_start",
                    target=dict(current_name="Simulated field", seq=seq), frame_summary=summary)

    def demo_flip_notice(self, message):
        s = self.state
        s.evento(message, "flip")
        if not s.pausa and s.cfg["voce"]:
            s.voce.di(message, "ding")

    def begin_demo_phase(self, phase, at, duration):
        s = self.state
        self.demo_phase, self.demo_phase_start = phase, at
        self.demo_next_at = at + duration
        # Real worker ticks can drift a few ms past the one-second guide cadence.
        # Always sample the new phase immediately, even for short settling steps.
        self.next_frame = at
        if phase == "filter" or (phase == "exposing" and not self.demo_frame):
            label = DEMO_FILTERS[self.demo_frame // DEMO_PER_FILTER]
            self.ingest("camera", dict(Event="WheelMove", state="complete",
                                       position=DEMO_WHEEL.index(label), filter_name=label), at=at)
        if phase == "exposing":
            self.demo_frame += 1
            self.ingest("camera", self.demo_progress(finished=False), at=at)
            self.ingest("camera", dict(Event="Exposure", state="start", page="autosave",
                                       exp_us=duration * 1_000_000, gain=100), at=at)
        elif phase in ("dither", "dither_settling"):
            if phase == "dither":
                self.ingest("guida", dict(Event="GuidingDithered"))
            s.assest_fino = self.demo_next_at
        elif phase in ("autofocus", "flip"):
            self.ingest("guida", dict(jsonrpc="2.0", method="get_app_state", result="Paused"))
            if phase == "autofocus":
                self.focus_best = 5940 + 11 * (self.demo_frame // DEMO_PER_FILTER)
                self.ingest("camera", dict(Event="AutoFocus", state="start"))
            else:
                self.demo_flip_notice("Meridian flip started.")
        elif phase == "settling":
            # This is a known simulated flip. Avoid a second, speculative
            # side-change notification from the live mount observer.
            self.side = "East" if self.side == "West" else "West"
            self.demo_flipped = True
            s.flip_watch.reset_side()
            self.ingest("guida", dict(jsonrpc="2.0", method="scope_get_pierside", result=self.side))
            self.ingest("guida", dict(jsonrpc="2.0", method="get_app_state", result="Guiding"))
            s.assest_fino = self.demo_next_at
            self.demo_flip_notice("Meridian flip complete.")

    def advance_demo_run(self, now):
        # Schedule from each boundary, not from the tick that noticed it.
        while self.demo_next_at is not None and now >= self.demo_next_at:
            at = self.demo_next_at
            if self.demo_phase == "exposing":
                self.ingest("camera", dict(Event="Exposure", state="complete", page="autosave"), at=at)
                self.ingest("camera", self.demo_progress(finished=True), at=at)
            elif self.demo_phase == "dither_settling":
                self.ingest("guida", dict(Event="SettleDone", Status=0))
            elif self.demo_phase == "autofocus":
                self.finish_demo_focus(at)
                self.ingest("guida", dict(jsonrpc="2.0", method="get_app_state", result="Guiding"))
                # Skip the live camera's long recovery interval in this accelerated example.
                self.state.assest_fino = at
            phase, duration = next(self.demo_steps, (None, 0))
            if phase is None:
                self.demo_next_at = self.demo_phase = self.demo_phase_start = None
                self.ingest("camera", dict(Event="Sequence", state="complete"), at=at)
                return
            self.begin_demo_phase(phase, at, duration)

    def finish_demo_focus(self, now):
        self.ingest("camera", dict(Event="AutoFocus", state="complete",
                                   result={"last_point": [self.focus_best, 1.6]}), at=now)

    def simulate(self, now):
        """Exercise the real event handlers without network access or telescope control."""
        self.advance_demo_run(now)
        if self.focus_end and now >= self.focus_end:
            self.finish_demo_focus(now)
            self.focus_end = 0
        if now < self.next_frame:
            return
        self.next_frame = now + 1
        if self.demo_phase == "autofocus" or self.focus_end:
            began = self.demo_phase_start if self.demo_phase == "autofocus" else self.focus_end - 7
            offset = (90, 45, 0, -45, -90, -45, -12)[min(6, max(0, int(now - began)))]
            self.ingest("camera", dict(Event="FocuserMove", state="working",
                                       current=self.focus_best + offset), at=now)
        paused = self.demo_phase in ("autofocus", "flip")
        for method, result in (("get_app_state", "Paused" if paused else "Guiding"), ("scope_get_pierside", self.side),
                               ("scope_get_horiz_coord", [52 + 0.003 * self.state.n % 12, 180.2])):
            self.ingest("guida", dict(jsonrpc="2.0", method=method, result=result))
        if not paused:
            ra, dec = random.gauss(0, .39), random.gauss(0, .28)
            if self.demo_phase in ("dither", "dither_settling"):
                # Change direction each time and let the guide error decay back to normal.
                age = now - self.demo_phase_start
                if self.demo_phase == "dither_settling":
                    age += DEMO_DITHER_SECONDS
                angle = self.demo_frame * math.radians(137.5)
                offset = 2.4 * math.exp(-.85 * age)
                ra += offset * math.cos(angle)
                dec += offset * math.sin(angle)
            self.ingest("guida", dict(Event="GuideStep", RADistanceRaw=ra, DECDistanceRaw=dec,
                                     SNR=35, StarMass=1600, IsDither=self.demo_phase == "dither",
                                     IsSettle=self.demo_phase in ("settling", "dither_settling")))
        for event in [dict(Event="PiStatus", temp=32.5), dict(Event="Station", sig_lev=-56),
                      dict(Event="Temperature", value=-10), dict(Event="CoolerPower", value=48)]:
            self.ingest("camera", event)

    def loop(self):
        s = self.state
        while not self.done.is_set():
            try:
                with s.lock:
                    now = time.time()
                    self.power(s.cfg["keep_awake"])
                    if self.demo:
                        self.simulate(now)
                    if not s.pausa and now - s.inizio >= 75:
                        missing = [key for key, first in s.mai_collegato.items()
                                   if first and key not in self.startup_alerted]
                        if missing:
                            self.startup_alerted.update(missing)
                            what = " and ".join("guiding" if k == "guida" else k for k in missing)
                            warning = f"No {what} data yet. Check the ASIAIR connection."
                            s.evento(warning, "warn")
                            s.voce.di(warning, "bip")
                    s.resolve_mount()
                    self.sync_exposure(now)
                    self.capture_alerts(now)
                    s.flip_watch.tick(s, now)
                    s.passo()
                    if s.pier and s.alt is not None and now >= self.next_replay:
                        pos = s.pos_eq()
                        if pos:
                            # The standalone report consumes hour angle in hours.
                            s.replay.append((now, pos["ha"] / 15, pos["dec"], s.pier))
                            self.next_replay = now + 10
            except Exception:
                logging.exception("Monitor tick failed")
                s.evento("A monitoring update failed. Check the service log.", "err")
            boundary = self.demo_next_at
            self.done.wait(1 if boundary is None else min(1, max(.05, boundary - time.time())))

    def snapshot(self, frame, event):
        s = self.state
        with s.lock:
            s.resolve_mount()  # Expire old coordinates even between monitoring ticks.
            data = s.snapshot(frame, event)
            data["run"] = self.capture.snapshot(data["t"]) if s.connesso_camera else None
            data["optics"] = self.optics.snapshot(self.capture)
            if self.demo:
                data["demo_running"] = self.demo_next_at is not None
                data.update(demo_phase=self.demo_phase, demo_phase_start=self.demo_phase_start,
                            demo_phase_end=self.demo_next_at)
                data["demo_plan"] = dict(filters=DEMO_FILTERS, per_filter=DEMO_PER_FILTER,
                                         seconds=DEMO_SECONDS, total_seconds=DEMO_DURATION,
                                         started=bool(self.demo_frame), flipped=self.demo_flipped)
                if data["demo_running"] and data["run"]:
                    data["run"]["estimated_finish"] = self.demo_finish_at
            if data["run"]:
                data["run"]["resumed"] = self.resumed_frame
            data.pop("notte", None)
            data["mount"].update(latitude=s.mount_lat, pole=s.pole,
                                 source="equatorial" if s.projected else "horizontal" if s.alt is not None else None)
            mount, moon = data["mount"], data["luna"]
            moon["separation_deg"] = None
            if s.connesso_guida and s.mount_lat is not None and "ra" in mount:
                # HA + RA recovers the mount's local sidereal angle. The
                # horizontal fallback is usable only with a configured site.
                lst = (mount["ra"] + mount["ha"]) % 360
                ra, dec, _ = astro.moon_radec(data["t"], lat=s.mount_lat, lst=lst)
                moon["separation_deg"] = astro.separation_deg(mount["ra"], mount["dec"], ra, dec)
                moon["alt"], _ = astro.hadec_to_altaz(lst - ra, dec, s.mount_lat)
            data["errors"] = [feed.error for feed in self.feeds if feed.error]
            data.update(id=self.id, started=s.inizio, demo=self.demo,
                        awake=bool(self.awake and self.awake.poll() is None))
            return data

    def save_report(self):
        with self.state.lock:
            path = report.crea(self.state)
        return f"/reports/{self.dir.name}/{path.name}"

    def stop(self):
        self.done.set()
        for feed in self.feeds:
            feed.stop()
        self.worker.join(timeout=3)
        with self.state.lock:
            self.power(False)
            self.state.voce.muted = True
            self.state.evento("Session ended")
            return self.save_report()


class Monitor:
    def __init__(self, root, capture=None):
        self.root = Path(root).resolve()
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        app.BASE = self.root
        self.lock = threading.RLock()
        self.config = self.root / "settings.json"
        self.handoff = self.root / "inflight.json"
        self.cfg = dict(DEFAULTS)
        self.session = None
        saved = json.loads(self.config.read_text()) if self.config.exists() else {}
        self.cfg.update(validate(saved.get("settings", {})))
        lingua.imposta("en")
        self.voice = MacVoice(self.cfg, capture_dir=capture)
        frame = None
        if self.handoff.is_file():
            try:
                frame = json.loads(self.handoff.read_text())
                self.handoff.unlink()
            except (OSError, ValueError, RecursionError):
                logging.warning("Could not read last exposure. Waiting for a new camera event.")
        if saved.get("resume") and self.cfg["ip"]:
            self.start(False, self.cfg["ip"], frame)

    def persist(self, resume):
        atomic_json(self.config, {"settings": {k: self.cfg[k] for k in sorted(KEYS)}, "resume": resume})

    def start(self, demo, ip, frame=None):
        if self.session:
            raise ValueError("End the current session first.")
        if not demo:
            self.cfg["ip"] = address(ip)
        session = Session(self.root, self.cfg, self.voice, demo)
        if frame is not None:
            session.restore_frame(frame)
        self.persist(not demo)
        self.session = session
        self.voice.muted = not self.cfg["voce"]
        session.start()
        return {"id": session.id}

    def snapshot(self, frame, event, current):
        with self.lock:
            result = dict(settings={k: self.cfg[k] for k in KEYS}, voice=self.voice.status(), session=None)
            if self.session:
                if current != self.session.id:
                    frame = event = 0
                result["session"] = self.session.snapshot(frame, event)
            return result

    def configure(self, data):
        clean = validate(data)
        session = self.session
        if session and "ip" in clean and clean["ip"] != self.cfg["ip"]:
            raise ValueError("End the current session before changing devices.")
        with session.state.lock if session else self.lock:
            self.cfg.update(clean)
            if session:
                s = session.state
                if session.demo:
                    s.cfg.update({k: v for k, v in clean.items() if k not in ("lat", "lon", "ip", "location_set")})
                elif "filter_order" in clean:
                    session.capture.set_filter_names(list(clean["filter_order"]))
                    if session.optics.app_filter:
                        label = session.optics.app_filter[1]
                        session.optics.app_filter = session.capture.initial_filter(label), label
                if not s.cfg["location_set"]:
                    s.oggetto = None
                s.notte = None
                s.resolve_mount()
            self.voice.muted = not self.cfg["voce"] or bool(session and session.state.pausa)
            self.persist(bool(session and not session.demo))

    def command(self, action, args):
        with self.lock:
            if action == "start":
                return self.start(args.get("demo") is True, args.get("ip", ""))
            if action == "settings":
                self.configure(args)
                return {}
            if action == "voice":
                volume = validate({"volume": args.get("volume", self.cfg["volume"])})["volume"]
                if not self.voice.test(volume):
                    raise ValueError(self.voice.status()["error"] or "Could not queue the voice test.")
                return {}
            session = self.session
            if not session or args.get("session") != session.id:
                raise ValueError("Session changed. Refresh the dashboard.")
            s = session.state
            if action == "end":
                self.persist(False)
                self.session = None
                return {"url": session.stop()}
            if action == "report":
                return {"url": session.save_report()}
            with s.lock:
                if (session.demo and session.demo_next_at is not None
                        and action in ("focus", "side", "flip", "filter", "autorun", "run")):
                    raise ValueError("Stop the simulated Autorun first.")
                if action == "readings":
                    session.note_readings(args)
                elif action == "readapp":
                    session.start_app_read(request=session.optics.reader == "permission")
                elif action == "pause":
                    s.pausa = not s.pausa
                    self.voice.muted = s.pausa or not s.cfg["voce"]
                    s.evento("Alerts paused" if s.pausa else "Alerts resumed", "pausa" if s.pausa else "ok")
                elif action == "flip":
                    s.comando("flip", None)
                elif action == "target":
                    if args.get("clear"):
                        s.oggetto = None
                    else:
                        if not s.cfg["location_set"]:
                            raise ValueError("Save your observing location in Settings first.")
                        if s.alt is None or not s.connesso_guida:
                            raise ValueError("Waiting for the mount position.")
                        pos = s.pos_eq()
                        if pos is None or abs(pos["dec"]) >= 89.999:
                            raise ValueError("Point at an imaging target before setting a flip forecast.")
                        s.oggetto = dict(nome="Mount position", ra=pos["ra"], dec=pos["dec"])
                    s.notte = s.flip_avvisato = None
                    s.evento("Flip forecast cleared" if not s.oggetto else "Flip forecast set from the current pointing")
                elif action == "focus" and session.demo:
                    session.focus_best = session.optics.focus_position + 4
                    session.ingest("camera", dict(Event="AutoFocus", state="start"))
                    session.focus_end = time.time() + 7
                elif action == "side" and session.demo:
                    session.side = "East" if session.side == "West" else "West"
                elif session.demo and action == "stoprun":
                    session.stop_demo_run()
                elif action == "run" and session.demo:
                    session.start_demo_run()
                elif action == "filter" and session.demo:
                    session.simulate_filter(args.get("filter"))
                elif action == "autorun" and session.demo:
                    session.simulate_autorun()
                else:
                    raise ValueError("Unknown command.")
            return {}

    def history(self):
        files = [path for folder in ("sessions", "demo")
                 for path in (self.root / folder).glob("report_*.html")]
        return [{"url": f"/reports/{f.parent.name}/{f.name}", "demo": f.parent.name == "demo",
                 "date": datetime.strptime(f.stem, "report_%Y%m%d_%H%M%S_%f").timestamp()}
                for f in sorted(files, key=lambda p: p.name, reverse=True)[:100]
                if re.fullmatch(r"report_\d{8}_\d{6}_\d{6}", f.stem)]

    def close(self):
        with self.lock:
            try:
                if self.session:
                    # Only an automatic restart can resume an in-flight frame.
                    # An explicit End session clears self.session first.
                    s = self.session.state
                    with s.lock:
                        now = time.time()
                        run = self.session.capture.snapshot(now)
                        if (not self.session.demo and s.connesso_camera and run
                                and run["state"] == "exposing" and run["duration"]):
                            try:
                                atomic_json(self.handoff, dict(ip=self.cfg["ip"], time=now, run=run))
                            except OSError:
                                logging.warning("Could not save the exposure for a service update.")
                    self.session.stop()
            finally:
                self.voice.close()


class LocalHTTP(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, port):
        super().__init__(("127.0.0.1", port), Handler)
        self.hosts = {f"{h}:{self.server_port}" for h in ("127.0.0.1", "localhost")}

    def get_request(self):
        client, addr = super().get_request()
        client.settimeout(8)
        return client, addr


class Handler(BaseHTTPRequestHandler):
    server_version = "Guida"
    sys_version = ""
    assets = {
        "/": ("mac.html", "text/html; charset=utf-8"),
        "/mac.css": ("mac.css", "text/css; charset=utf-8"),
        "/mac.js": ("mac.js", "text/javascript; charset=utf-8"),
        "/mount3d.js": ("mount3d.js", "text/javascript; charset=utf-8"),
        "/red-snake.png": ("red-snake.png", "image/png"),
        "/icona.png": ("icona.png", "image/png")
    }

    def log_message(self, *args):
        pass

    def send_bytes(self, body, mime, code=200, is_report=False):
        self.send_response(code)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        csp = ("default-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'; "
               "style-src 'self' 'unsafe-inline'; img-src 'self' data:; ")
        if is_report:
            csp += "sandbox allow-scripts; script-src 'unsafe-inline'"
        else:
            csp += "connect-src 'self'; script-src 'self'"
        self.send_header("Content-Security-Policy", csp)
        self.end_headers()
        self.wfile.write(body)

    def json(self, data, code=200):
        self.send_bytes(json.dumps(data, allow_nan=False).encode(), "application/json", code)

    def allowed(self):
        host = self.headers.get("Host", "")
        origin = self.headers.get("Origin", "http://" + host)
        if self.command == "GET" and self.path == "/" and self.headers.get("Sec-Fetch-Mode") == "navigate":
            return host in self.server.hosts
        return (host in self.server.hosts and origin == "http://" + host and
                self.headers.get("Sec-Fetch-Site") in (None, "none", "same-origin"))

    def do_GET(self):
        self.request_api(False)

    def do_POST(self):
        self.request_api(True)

    def request_api(self, post):
        try:
            if not self.allowed():
                return self.json({"error": "Use the local dashboard."}, 403)
            parsed = urlsplit(self.path)
            path, monitor = parsed.path, self.server.monitor
            if post:
                # Same-origin JS must set a custom header. No cross-origin preflight support.
                if self.headers.get("X-Guida") != "1" or self.headers.get_content_type() != "application/json":
                    return self.json({"error": "Use the local dashboard."}, 403)
                length = int(self.headers.get("Content-Length", "0"))
                if length not in range(2, 8193) or not re.fullmatch(r"/api/[a-z]+", path):
                    raise ValueError("Invalid request.")
                return self.json(monitor.command(path[5:], parse_line(self.rfile.read(length))))
            if path in self.assets:
                file, mime = self.assets[path]
                return self.send_bytes((UI / file).read_bytes(), mime)
            if path == "/api/health":
                return self.json({"app": APP_ID, "active": bool(monitor.session)})
            if path == "/api/state":
                query = parse_qs(parsed.query, max_num_fields=5)
                return self.json(monitor.snapshot(int(query.get("f", [0])[0]), int(query.get("e", [0])[0]),
                                                  query.get("id", [""])[0]))
            if path == "/api/history":
                return self.json(monitor.history())
            if re.fullmatch(r"/reports/(sessions|demo)/report_\d{8}_\d{6}_\d{6}\.html", path):
                file = monitor.root / path[len("/reports/"):]
                if file.is_file() and file.resolve().is_relative_to(monitor.root):
                    return self.send_bytes(file.read_bytes(), "text/html; charset=utf-8", is_report=True)
            self.json({"error": "Not found."}, 404)
        except (BrokenPipeError, ConnectionResetError, socket.timeout):
            pass
        except (ValueError, TypeError, UnicodeError, OverflowError, RecursionError) as exc:
            self.json({"error": str(exc)[:180]}, 400)
        except Exception:
            logging.exception("Dashboard request failed")
            self.json({"error": "Operation failed. Check the service log."}, 500)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path,
                        default=Path.home() / "Library/Application Support/Guida Monitor/data")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--capture-dir", type=Path, help="Silent testing only. Render speech to files.")
    args = parser.parse_args()
    os.umask(0o077)
    logging.basicConfig(format="%(asctime)s %(levelname)s %(message)s")
    with LocalHTTP(args.port) as server:
        server.monitor = Monitor(args.data_dir, args.capture_dir)

        def shutdown(*_):
            threading.Thread(target=server.shutdown, daemon=True).start()

        signal.signal(signal.SIGTERM, shutdown)
        signal.signal(signal.SIGINT, shutdown)
        print(f"Guida Monitor ready at http://127.0.0.1:{server.server_port}/", flush=True)
        try:
            server.serve_forever(poll_interval=.25)
        finally:
            server.monitor.close()


if __name__ == "__main__":
    main()
