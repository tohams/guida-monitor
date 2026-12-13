"""Passive ASIAIR capture progress. Only keep fields shown in the dashboard."""


_END = {"complete", "stopped", "failed"}
_STATES = {
    "start": "starting", "frame_start": "starting", "resume": "starting",
    "frame_complete": "between", "downloading": "downloading",
    "pause": "paused", "paused": "paused", "complete": "complete",
    "stop": "stopped", "stopped": "stopped", "cancel": "stopped",
    "abort": "stopped", "aborted": "stopped", "cancelled": "stopped", "canceled": "stopped",
    "fail": "failed", "failed": "failed", "error": "failed",
}
_MODES = {"autosave": "Autorun", "autorun": "Autorun", "plan": "Plan"}


def _obj(value):
    return value if isinstance(value, dict) else {}


def _text(value):
    return value.strip()[:128] if isinstance(value, str) else ""


def _num(value):
    if type(value) in (float, int) and 0 <= value <= 10**12:
        return value
    return None


def _count(*values, minimum=0):
    for value in values:
        if _num(value) is not None and minimum <= value <= 10**9 and int(value) == value:
            return int(value)
    return None


def _progress(summary, total, done, previous_frame, finished):
    """The wire index can already point at the next frame on frame_complete."""
    total = _count(summary.get("total"), total, minimum=1)
    done = _count(summary.get("complete_num"), done)
    if done is not None and total is not None and done > total:
        done = None
    index = _count(summary.get("current_index"), minimum=1)
    if finished:
        index = done or previous_frame or index
    elif index is None and done is not None:
        index = done + 1
    if index and total and index > total:
        index = total if done == total else None
    return index, total, done


class Capture:
    """One camera connection. Replace the instance on disconnect."""

    def __init__(self):
        self._data = None
        self._sequence = False
        self._ignore_exposure = False
        self._wheel = None

    def _new(self, mode, now):
        self._data = dict(mode=mode, target="", state="unknown", frame=None,
                          total=None, completed=None, group=None, groups=None,
                          group_frame=None, group_total=None, frame_type="",
                          started=None, duration=None, gain=None, filter_position=self._wheel,
                          run_started=now, updated=now)

    def restore(self, snapshot, now):
        """Resume a still-running exposure after the caller verifies the device."""
        data = _obj(snapshot)
        mode = data.get("mode")
        start, duration = _num(data.get("started")), _num(data.get("duration"))
        if (data.get("state") != "exposing" or mode not in ("Sequence", "Plan", "Autorun", "Exposure")
                or start is None or not duration or duration > 10**6
                or _num(now) is None or not start <= now < start + duration):
            return False
        self._new(mode, start)
        self._sequence = mode == "Sequence" or any(
            _count(data.get(k)) is not None for k in ("frame", "completed", "total", "group"))
        self._ignore_exposure = False
        d = self._data
        run = _num(data.get("run_started"))
        d.update(state="exposing", started=start, duration=duration,
                 run_started=run if run is not None and run <= start else start,
                 gain=_num(data.get("gain")), target=_text(data.get("target")),
                 frame_type=_text(data.get("frame_type")))
        for key in ("frame", "total", "group", "groups", "group_frame", "group_total"):
            d[key] = _count(data.get(key), minimum=1)
        for key in ("completed", "filter_position"):
            d[key] = _count(data.get(key))
        self._wheel = d["filter_position"]
        return True

    def ingest(self, event, now):
        if not isinstance(event, dict) or _num(now) is None:
            return
        kind = event.get("Event")
        action = _text(event.get("state")).lower()
        if kind == "WheelMove" and action == "complete":
            position = _count(event.get("position"))
            if position is not None:
                self._wheel = position
                if self._data:
                    self._data["filter_position"] = position
            return
        if kind == "SaveImage":
            if self._data and self._data["mode"] == "Sequence" and not self._ignore_exposure:
                path = event.get("fullname")
                if isinstance(path, str) and "/autorun/" in path.lower():
                    self._data.update(mode="Autorun", updated=now)
            return
        if kind not in ("Sequence", "Exposure"):
            return
        if action == "reset" and kind == "Sequence":
            self.__init__()
            return
        # Ignore progress keepalives and firmware-specific notices. Only a known
        # transition can end an exposure or supersede the current frame.
        if action not in _STATES:
            return
        state = _STATES[action]
        if kind == "Sequence":
            self._on_sequence(event, action, state, now)
        else:
            self._on_exposure(event, action, state, now)

    def _on_sequence(self, event, action, state, now):
        if (self._data is None or action == "start" or
                (action == "frame_start" and (not self._sequence or self._data["state"] in _END))):
            self._new("Sequence", now)
        elif self._data["mode"] == "Exposure":
            self._data["mode"] = "Sequence"
        self._sequence = True
        self._ignore_exposure = False
        d = self._data
        target = _obj(event.get("target"))
        seq = _obj(target.get("seq"))
        group = _obj(seq.get("frame"))
        summary = _obj(event.get("frame_summary"))
        progress = _obj(event.get("progress"))
        plan = _obj(progress.get("cur_plan"))
        current = _obj(progress.get("cur_target")) or _obj(event.get("cur_target"))
        name = _text(target.get("current_name")) or _text(current.get("target_name"))
        index = _count(seq.get("current_index"), minimum=1)
        if (name and name != d["target"]) or (index and index != d["group"]):
            d.update(group_frame=None, group_total=None, frame_type="", filter_position=self._wheel)
        if name:
            d["target"] = name
        d["group"] = index or d["group"]
        d["groups"] = _count(seq.get("total"), d["groups"], minimum=1)
        d["frame_type"] = (_text(seq.get("current_type")) or _text(event.get("frame_type"))
                           or _text(progress.get("frame_type")) or d["frame_type"])
        d["filter_position"] = _count(seq.get("filter_position"), event.get("filter_position"),
                                      seq.get("filter_pos"), d["filter_position"])
        finished = action in ("frame_complete", "complete")
        if summary or plan or "frame" in event or "total_frame" in event:
            total = _count(event.get("total_frame"), plan.get("total"), d["total"], minimum=1)
            done = _count(plan.get("lapse"), event.get("frame"), event.get("total_lapse_frame"))
            d["frame"], d["total"], d["completed"] = _progress(
                summary, total, done, d["frame"], finished)
        if group:
            d["group_frame"], d["group_total"], _ = _progress(
                group, d["group_total"], None, d["group_frame"], finished)
        if action == "frame_complete" and d["total"] and d["completed"] == d["total"]:
            state = "complete"
        d.update(state=state, updated=now, started=None)

    def _on_exposure(self, event, action, state, now):
        page = _text(event.get("page")).lower()
        tag = _text(event.get("tag")).lower().replace("_", "")
        # Subs used by focusing, solving and guiding are not science frames.
        if action == "start" or (page in _MODES and tag == "exposure"):
            self._ignore_exposure = False
        if (any(word in tag for word in ("focus", "solve", "guid", "preview", "polar", "goto"))
                or page in ("focus", "autofocus", "guide", "polar", "solve", "preview")):
            self._ignore_exposure = True
        if self._ignore_exposure:
            if state in _END:
                self._ignore_exposure = False
            return
        mode = _MODES.get(page)
        if (self._data is None or (action == "start" and
                (not self._sequence or self._data["state"] in _END))):
            self._sequence = False
            self._new(mode or "Exposure", now)
        d = self._data
        if mode:
            d["mode"] = mode
        if action == "start":
            micros = _num(event.get("exp_us"))
            d.update(started=now, duration=micros / 1_000_000 if micros else None,
                     gain=_num(event.get("gain")), state="exposing",
                     filter_position=_count(event.get("filter_position"), event.get("filter_pos"),
                                            d["filter_position"]))
        elif d["state"] not in _END and d["state"] != "paused":
            d["started"] = None
            d["state"] = "between" if self._sequence and action == "complete" else state
        d["updated"] = now

    def snapshot(self, now):
        if self._data is None:
            return None
        result = self._data.copy()
        if _num(now) is None:
            return result
        elapsed = now - result["updated"]
        if result["state"] == "exposing":
            elapsed = now - result["started"]
            duration = result["duration"]
            if duration and elapsed >= duration:
                result.update(state="downloading" if elapsed < duration + 90 else "unknown",
                              started=None)
            elif not duration and elapsed > 90:
                result.update(state="unknown", started=None)
        elif result["state"] in ("starting", "downloading") and elapsed >= 90:
            result["state"] = "unknown"
        return result
