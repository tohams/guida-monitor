"""Local estimates from ASIAIR capture snapshots. All times are seconds."""


def _number(value, maximum=10**12):
    # Match the parser's bounds. Exclude bools, strings, NaN and infinities.
    return type(value) in (int, float) and 0 <= value <= maximum


def _count(value):
    return _number(value, 10**9) and int(value) == value


def estimate_finish(run, now, overhead=None):
    """Estimate the Unix time of the last exposure's end, or None if unknown.

    Assume all remaining frames use the current duration and a fixed gap
    between exposures. Future changes of target, filter or duration are unknown.
    """
    if not isinstance(run, dict) or not _number(now):
        return None
    state, duration, total = run.get("state"), run.get("duration"), run.get("total")
    if state not in ("exposing", "starting", "downloading", "between"):
        return None
    gap = 0 if overhead is None else overhead
    if not _number(duration, 10**6) or not duration or not _number(gap, 10**6):
        return None
    if not _count(total) or not total:
        return None

    # Only the run-wide frame counters describe how many exposures remain.
    frame, done = run.get("frame"), run.get("completed")
    if done is not None and (not _count(done) or done >= total):
        return None
    if frame is None and done is not None:
        frame = done if state == "between" else done + 1
    if not _count(frame) or not 1 <= frame <= total:
        return None
    # Exposure complete can precede the sequence's completed-count update.
    if done is not None and frame != done + 1 and not (state == "between" and frame == done):
        return None

    later = total - frame
    if state == "exposing":
        start = run.get("started")
        if not _number(start) or not start <= now < start + duration:
            return None
        # Anchor to the exposure's original start, including after a reconnect.
        finish = start + duration + later * (duration + gap)
    else:
        updated = run.get("updated")
        if not _number(updated) or not 0 <= now - updated < 90:
            return None
        if state == "starting":
            finish = now + duration + later * (duration + gap)
        elif later:
            # This exposure has finished. Only the unspent part of its gap remains.
            finish = max(now, updated + gap) + later * duration + (later - 1) * gap
        else:
            return None
    return float(finish) if now < finish <= 10**12 else None
