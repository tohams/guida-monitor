"""Read-only focuser and wheel observations for one camera connection."""


def steps(value):
    if type(value) in (float, int) and 0 <= value < 2**31 and int(value) == value:
        return int(value)
    return None


def focus_point(point):
    return (isinstance(point, (list, tuple)) and len(point) >= 2
            and steps(point[0]) is not None and type(point[1]) in (float, int)
            and 0 <= point[1] < 1e6)


class Optics:
    def __init__(self):
        self.reader = None
        self.reader_skip = set()
        self.focus_position = self.focus_at = self.focus_source = None
        self.clear_filter()
        self.focus_moving = False

    def clear_filter(self):
        if self.reader == "reading":
            self.reader_skip.add("wheel")
        self.filter_at = self.filter_source = None
        self.filter_moving = False
        self.app_filter = None

    def focus(self, value, now, source):
        if steps(value) is None:
            return False
        self.focus_position, self.focus_at, self.focus_source = int(value), now, source
        return True

    def focuser_event(self, event, now):
        kind, state = event.get("Event"), event.get("state")
        if kind == "FocuserMove":
            self.focus_moving = state in ("start", "working", "moving")
            # The reported target can differ from the actual motor position.
            self.focus(event.get("current", event.get("position")), now, "focuser")
        elif kind == "AutoFocus":
            result = event.get("result")
            result = result if isinstance(result, dict) else {}
            points = result.get("points")
            valid = [p for p in points if focus_point(p)] if isinstance(points, list) else []
            last = result.get("last_point")
            # Provide only well-formed measurement pairs to the shared AF handler.
            result = dict(result, points=valid, last_point=last if focus_point(last) else None)
            if state in ("start", "working"):
                if valid:
                    self.focus(valid[-1][0], now, "sample")
            else:
                self.focus_moving = False
                if state in ("complete", "success", "finished") and isinstance(last, (list, tuple)) and last:
                    self.focus(last[0], now, "autofocus")
            return dict(event, result=result)
        elif kind in ("CloseEAF", "OpenEAF") and state == "complete":
            if self.reader == "reading":
                self.reader_skip.add("focus")
            self.focus_position = self.focus_at = self.focus_source = None
            self.focus_moving = False
        elif kind in ("Exposure", "SaveImage"):
            self.focus(event.get("focuser_position", event.get("focus_position")), now, "camera")
        return event

    def filter_event(self, event, before, after, now):
        kind, state = event.get("Event"), event.get("state")
        if kind == "WheelMove" and state in ("start", "working", "moving"):
            self.filter_moving = True
            self.app_filter = None
            return
        if kind == "WheelMove" or before != after:
            self.filter_moving = False
        if before != after or (kind == "WheelMove" and state == "complete"):
            self.app_filter = None
            if after == (None, None):
                self.filter_at = self.filter_source = None
            else:
                self.filter_at, self.filter_source = now, "wheel" if kind == "WheelMove" else "camera"

    def snapshot(self, capture):
        position, label = self.app_filter or capture.active_filter()
        return dict(focus_position=self.focus_position, focus_at=self.focus_at, focus_source=self.focus_source,
                    focus_moving=self.focus_moving, filter_moving=self.filter_moving,
                    filter_name=None if self.filter_moving else label,
                    filter_position=None if self.filter_moving else position,
                    filter_at=self.filter_at, filter_source=self.filter_source, reader=self.reader)
