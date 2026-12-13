"""Spoken telemetry alerts. Call tick under Stato.lock, once a second.

A pier-side change may be a slew. It does not prove the mount completed a
meridian flip. This observer never changes the monitor's normal alarm state.
"""

import lingua


def _text(en, it):
    return en if lingua.en() else it


class FlipWatch:
    STABLE_SECONDS = 30
    MAX_FRAME_GAP = 10
    TIMEOUT_SECONDS = 600
    DISCONNECT_SECONDS = 60

    def __init__(self):
        self.reset_side()
        self._spoken_outages = {}

    def reset_side(self):
        """Forget the previous connection's pier side and any pending check."""
        self._side = None
        self._changed_at = None
        self._eligible_from = None

    def tick(self, s, now):
        notices = self._connections(s, now)
        change = self._mount(s, now)
        if change:
            kind, message = change
            s.evento(message, kind)
            notices.append(change)
        if notices:
            # One utterance even when both streams go offline on the same tick.
            sound = "bip" if any(kind == "warn" for kind, _ in notices) else "ding"
            s.voce.di(" ".join(message for _, message in notices), sound)

    def _connections(self, s, now):
        # Stato records an outage only after an established connection drops.
        # It owns the event log, so we only supply the spoken notifications.
        notices = []
        for key, name, connected in (
            ("guida", "Guiding", s.connesso_guida),
            ("camera", "Camera", s.connesso_camera),
        ):
            outage = s.giu.get(key)
            if connected and not outage:
                if self._spoken_outages.pop(key, None) is not None and not s.pausa:
                    notices.append(("ok", _text(
                        f"{name} connection restored.",
                        f"Collegamento {key} ripristinato.")))
            elif outage and not connected and not s.pausa:
                start = outage[0]
                if (now - start >= self.DISCONNECT_SECONDS
                        and self._spoken_outages.get(key) != start):
                    self._spoken_outages[key] = start
                    notices.append(("warn", _text(
                        f"{name} disconnected for a minute.",
                        f"Collegamento {key} assente da un minuto.")))
        return notices

    def _mount(self, s, now):
        if (not s.connesso_guida or "guida" in s.giu or s.pausa
                or s.flip_manuale is not None):
            self.reset_side()
            return

        side = s.pier if s.pier in ("East", "West") else None
        if side and side != self._side:
            previous, self._side = self._side, side
            if previous is None:
                return  # Initial observation, including after reconnect.
            self._changed_at = self._eligible_from = now
            return "flip", _text(
                "Mount changed sides. Possible meridian flip or slew.",
                "La montatura ha cambiato lato. Possibile meridian flip o ripuntamento.")

        if self._changed_at is None:
            return
        if (side is None or s.app_state != "Guiding" or s.lost
                or s.af is not None or s.calib_da is not None):
            self._eligible_from = now
        elif self._continuous_frames(s.frame, now):
            self._changed_at = None
            return "ok", _text(
                "Guiding confirmed for 30 seconds after the side change.",
                "Guida confermata per 30 secondi dopo il cambio di lato.")

        if now - self._changed_at >= self.TIMEOUT_SECONDS:
            self._changed_at = None
            return "warn", _text(
                "Check guiding. Ten minutes since the side change without confirmed guiding.",
                "Controlla la guida. Dieci minuti dal cambio di lato senza conferma della guida.")

    def _continuous_frames(self, frames, now):
        # Measure the span of real, consecutive GuideStep samples. A single
        # cached frame or a timer firing after sleep cannot confirm recovery.
        newest = None
        next_time = now
        for frame in reversed(frames):
            t = frame["t"]
            if (t < self._eligible_from or not 0 <= next_time - t <= self.MAX_FRAME_GAP
                    or frame.get("dither") or frame.get("settle")):
                return False
            if newest is None:
                newest = t
            if newest - t >= self.STABLE_SECONDS:
                return True
            next_time = t
        return False
