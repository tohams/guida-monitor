"""Passive ASIAIR capture progress and one-shot notifications."""
from collections import deque
import re
from statistics import median

from run_eta import estimate_finish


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
_FILTERS = {"O": "OIII", "H": "Ha", "S": "SII", "HA": "Ha", "OIII": "OIII", "SII": "SII",
            "L": "L", "R": "R", "G": "G", "B": "B"}


def _filter_label(value):
    if not isinstance(value, str):
        return None
    value = value.strip()
    if (not value or len(value) > 40 or value.isnumeric() or not value.isprintable()
            or "/" in value or "\\" in value or value.lower() in ("unknown", "none", "null", "-")):
        return None
    return _FILTERS.get(value.upper(), value)


def _explicit_label(*parts):
    for obj in parts:
        for key in ("filter_name", "filter_label", "filterName", "filter"):
            label = _filter_label(obj.get(key))
            if label:
                return label
    return None


def _saved_label(event):
    # ASIAIR puts the filter after the camera model and before the gain.
    # Limit inference to known labels in that exact location. Never keep the path.
    filename = event.get("filename") or event.get("fullname")
    if isinstance(filename, str):
        base = filename.replace("\\", "/").rsplit("/", 1)[-1]
        match = re.search(r"_Bin\d+_[^_]+_([A-Za-z]+)_gain\d+_", base, re.I)
        if match:
            return _FILTERS.get(match[1].upper())
    return None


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
        self._active = (None, None)
        self._filter_names = {}
        self._wheel_moved = False
        self._last_filter = (None, None)
        self._filter_due = None
        self._labels = {}
        self._group_labels = {}
        self._pending_save = None
        self._gaps = deque(maxlen=7)
        self._last_shot = None

    def active_filter(self):
        """Current zero-based wheel slot and label, independent of the last run."""
        return self._active

    def _slot_name(self, position):
        return self._labels.get(position) or self._filter_names.get(position)

    def initial_filter(self, label):
        """Baseline the next alert from an app reading, separate from exposure data."""
        slots = [slot for slot in self._filter_names if self._slot_name(slot) == label]
        position = slots[0] if len(slots) == 1 else None
        self._last_filter = position, label
        return position

    def forget_wheel(self):
        """The wheel connection ended. Keep any recorded exposure history."""
        self._active = self._last_filter = (None, None)
        self._labels.clear()
        self._filter_due = None
        self._wheel_moved = False

    def set_filter_names(self, names):
        """Replace the slot-name table without moving the wheel or starting a run."""
        if not isinstance(names, list):
            return False
        self._filter_names = {i: _filter_label(value) for i, value in enumerate(names)}
        position, _ = self._active
        if position is not None:
            self._active = position, self._slot_name(position)
            if self._data and self._data["state"] not in _END:
                self._data["filter_name"] = self._active[1]
        return True

    def observe_filter(self, position, name=None):
        """Accept a confirmed wheel reading. An unchanged poll is not a move."""
        label = _filter_label(name)
        slot = _count(position)
        if slot is None and (position is not None or not label):
            return False
        old_slot, old_name = self._active
        if label and slot is not None:
            self._labels[slot] = label
        label = label or self._slot_name(slot)
        if slot is not None and slot == old_slot:
            label = label or old_name
        if (slot, label) == self._active:
            return True
        if (slot is None or (old_slot is not None and slot != old_slot)
                or (old_slot is None and old_name and old_name != label)):
            self._wheel_moved = True
        self._active = slot, label
        if self._data and self._data["state"] not in _END:
            self._data.update(filter_position=slot, filter_name=label)
        return True

    def _new(self, mode, now):
        self._reported_complete = False
        self._gaps.clear()
        self._last_shot = self._shot_identity = self._pending_save = None
        self._group_labels.clear()
        # A label learned from a previous file alone does not identify a new
        # exposure. Keep a confirmed wheel move that preceded this run.
        if self._active[0] is None and not self._wheel_moved:
            self._active = None, None
        self._data = dict(mode=mode, target="", state="unknown", frame=None,
                          total=None, completed=None, group=None, groups=None,
                          group_frame=None, group_total=None, frame_type="",
                          started=None, duration=None, gain=None, filter_position=self._active[0],
                          filter_name=self._active[1], run_started=now, updated=now)

    def _label(self, label):
        d = self._data
        if label:
            d["filter_name"] = label
            if d["filter_position"] is not None:
                self._labels[d["filter_position"]] = label
            if d["group"] is not None:
                self._group_labels[str(d["group"])] = label
        self._active = d["filter_position"], d["filter_name"]

    def _record_start(self, now):
        d = self._data
        # A wheel move can arrive even before the previous frame_complete.
        self._shot_identity = (d["target"], d["group"], d["filter_position"])
        if d["frame"] and d["duration"]:
            if self._last_shot:
                frame, end = self._last_shot
                gap = now - end
                # Skip missed frames and long pauses. A median limits the
                # effect of occasional delays such as dithering and focusing.
                if frame + 1 == d["frame"] and 0 <= gap < 90:
                    self._gaps.append(gap)
            self._last_shot = (d["frame"], now + d["duration"])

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
        d["filter_name"] = self._slot_name(d["filter_position"])
        self._group_labels = {k: _filter_label(v) for k, v in _obj(data.get("group_filters")).items()
                              if isinstance(k, str) and k.isdigit() and _filter_label(v)}
        self._label(_explicit_label(data) or self._group_labels.get(str(d["group"])))
        self._last_filter = self._active
        gap = _num(data.get("frame_gap"))
        if gap is not None and gap < 90:
            self._gaps.append(gap)
        self._record_start(start)
        return True

    def ingest(self, event, now):
        if not isinstance(event, dict) or _num(now) is None:
            return
        kind = event.get("Event")
        action = _text(event.get("state")).lower()
        if kind == "WheelMove" and action == "complete":
            self.observe_filter(event.get("position"), _explicit_label(event))
            return
        if kind == "SaveImage":
            d = self._data
            if self._ignore_exposure or action != "complete":
                return
            label = _explicit_label(event) or _saved_label(event)
            if not d:
                # Joined between frames. A filename can identify the filter but
                # cannot supersede a more recent wheel reading.
                if label and not self._wheel_moved:
                    if self._active[0] is None:
                        self._active = None, label
                    elif not self._active[1]:
                        self.observe_filter(self._active[0], label)
                return
            path = event.get("fullname")
            if d["mode"] == "Sequence" and isinstance(path, str) and "/autorun/" in path.lower():
                d["mode"] = "Autorun"
            # A save often arrives after the following exposure has started.
            # Do not carry the preceding wheel slot or target into the next group.
            prior, self._pending_save = self._pending_save, None
            if (self._wheel_moved or self._active[0] != d["filter_position"]
                    or (prior and prior != (d["target"], d["group"], d["filter_position"]))):
                return
            if not d["filter_name"]:
                self._label(label)
            return
        if kind not in ("Sequence", "Exposure"):
            return
        if action == "reset" and kind == "Sequence":
            names = self._filter_names
            self.__init__()
            self._filter_names = names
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
        # Delayed end messages must not turn a cancelled or paused run into a success.
        if (action in ("complete", "frame_complete") and self._data
                and self._data["state"] in ("stopped", "failed", "paused")):
            return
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
        new_target = name and d["target"] and name != d["target"]
        if new_target:
            self._group_labels.clear()
        changed = new_target or (index and d["group"] and index != d["group"])
        position, label = self._active
        if changed and not self._wheel_moved:
            # A dropped wheel event must not associate a new filter with the old slot.
            position = label = None
        if (name and name != d["target"]) or (index and index != d["group"]):
            d.update(group_frame=None, group_total=None, frame_type="")
        if name:
            d["target"] = name
        d["group"] = index or d["group"]
        d["groups"] = _count(seq.get("total"), d["groups"], minimum=1)
        d["frame_type"] = (_text(seq.get("current_type")) or _text(event.get("frame_type"))
                           or _text(progress.get("frame_type")) or d["frame_type"])
        # A late completion may describe the old slot after the wheel has moved.
        if d["state"] not in _END and not (self._wheel_moved and action in ("frame_complete", "complete")):
            slot = _count(seq.get("filter_position"), event.get("filter_position"),
                          seq.get("filter_pos"), position)
            d["filter_position"] = slot
            d["filter_name"] = label if slot == position else self._slot_name(slot)
            if not d["filter_name"] and (changed or not self._wheel_moved):
                d["filter_name"] = self._group_labels.get(str(d["group"]))
            self._label(_explicit_label(seq, group, target, event))
        if action == "frame_complete":
            self._pending_save = self._shot_identity or (d["target"], d["group"], d["filter_position"])
        if state in ("paused", "failed", "stopped"):
            self._last_shot = None
        finished = action in ("frame_complete", "complete")
        if summary or plan or "frame" in event or "total_frame" in event or "total_lapse_frame" in event:
            total = _count(event.get("total_frame"), plan.get("total"), d["total"], minimum=1)
            done = _count(plan.get("lapse"), event.get("total_lapse_frame"), event.get("frame"))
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
            old_position = d["filter_position"]
            d.update(started=now, duration=micros / 1_000_000 if micros else None,
                     gain=_num(event.get("gain")), state="exposing",
                     filter_position=_count(event.get("filter_position"), event.get("filter_pos"),
                                            d["filter_position"]))
            if d["filter_position"] != old_position:
                d["filter_name"] = (self._slot_name(d["filter_position"])
                                    or (d["filter_name"] if old_position is None else None))
            self._wheel_moved = False
            self._label(_explicit_label(event))
            self._record_start(now)
        elif d["state"] not in _END and d["state"] != "paused":
            if action == "complete":
                self._pending_save = self._shot_identity
            d["started"] = None
            d["state"] = "between" if self._sequence and action == "complete" else state
        d["updated"] = now

    def take_filter_changes(self, now, wait_for_name=True):
        """Consume confirmed changes. A wheel move can precede its label by a few events."""
        position, name = self._active
        old_position, old_name = self._last_filter
        moved = position is not None and old_position is not None and position != old_position
        different = (name and old_name and name.casefold() != old_name.casefold()
                     and (position is None or old_position is None))
        changes = []
        if moved:
            if self._filter_due is not None:
                changes.append(None)  # Another move before the previous label arrived.
            self._filter_due = now + 3
            self._last_filter = position, name
        elif name or position is not None:
            # Learning the first label or slot is silent, including after reconnect.
            self._last_filter = position, name or old_name
        if self._filter_due is not None:
            if name or now >= self._filter_due or not wait_for_name:
                changes.append(name)
                self._filter_due = None
        elif different:
            changes.append(name)
        return changes

    def take_autorun_complete(self):
        """Only a successful sequence can finish an Autorun, once per run."""
        d = self._data
        if (not self._sequence or d["mode"] != "Autorun" or self._reported_complete
                or d["state"] != "complete"):
            return False
        if d["total"] is not None:
            if d["completed"] != d["total"]:
                return False
        elif d["groups"] and d["group"] != d["groups"]:
            return False
        self._reported_complete = True
        return True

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
                              started=None, updated=result["started"] + duration)
            elif not duration and elapsed > 90:
                result.update(state="unknown", started=None)
        elif result["state"] in ("starting", "downloading") and elapsed >= 90:
            result["state"] = "unknown"
        if self._group_labels:
            result["group_filters"] = self._group_labels.copy()
        result["frame_gap"] = median(self._gaps) if self._gaps else None
        result["estimated_finish"] = estimate_finish(result, now, result["frame_gap"])
        return result
