"""Local, queued speech for Guida Monitor. No system audio settings are changed."""
from collections import deque
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import threading

import lingua


SAY = "/usr/bin/say"
PLAYER = "/usr/bin/afplay"
TONES = {"ding": "Tink", "bip": "Pop", "sirena": "Ping"}


def _voices():
    result = subprocess.run([SAY, "-v", "?"], capture_output=True, text=True,
                            errors="replace", timeout=6, check=True)
    names = {"en": [], "it": []}
    for line in result.stdout.splitlines():
        match = re.match(r"^(.+?)\s+(en|it)[_-]\w+\s+", line)
        if match:
            names[match[2]].append(match[1].strip())
    preferred = {"en": ("Samantha", "Alex", "Daniel", "Karen"), "it": ("Alice", "Luca")}
    return {lang: next((v for v in preferred[lang] if v in options), options[0])
            for lang, options in names.items() if options}


class MacVoice:
    """Play in FIFO order on a background thread. capture_dir disables all playback."""
    MAX_PENDING = 32

    def __init__(self, cfg, *, capture_dir=None):
        self.cfg = cfg
        self._capture = Path(capture_dir) if capture_dir is not None else None
        self._cv = threading.Condition()
        self._pending = deque()
        self._closed = self._muted = self._cancel = self._speaking = False
        self._completed = self._dropped = 0
        self._proc = None
        self._error = self._setup_error = ""
        self._voices = {}
        try:
            if self._capture is None and not os.access(PLAYER, os.X_OK):
                raise OSError("macOS afplay is unavailable")
            self._voices = _voices()
        except (OSError, subprocess.SubprocessError) as exc:
            self._setup_error = str(exc)
        self._thread = threading.Thread(target=self._worker, name="MacVoice", daemon=True)
        self._thread.start()

    def _lang(self):
        return "en" if str(self.cfg.get("lingua", lingua.LINGUA)).startswith("en") else "it"

    def status(self):
        with self._cv:
            lang = self._lang()
            voice = self._voices.get(lang, "")
            error = self._setup_error or (self._error if voice else f"No macOS voice for {lang}")
            return dict(available=bool(voice) and not self._closed, error=error,
                        speaking=self._speaking, muted=self._muted, voice=voice,
                        queued=len(self._pending), completed=self._completed, dropped=self._dropped)

    @property
    def muted(self):
        with self._cv:
            return self._muted

    @muted.setter
    def muted(self, value):
        with self._cv:
            if value and not self._muted:
                self._stop_locked()
            self._muted = bool(value)

    def _stop_locked(self):
        self._pending.clear()
        self._cancel = True
        if self._proc is not None:
            self._proc.kill()
        self._cv.notify_all()

    def close(self):
        with self._cv:
            self._closed = True
            self._stop_locked()
        self._thread.join(timeout=3)

    def di(self, testo, suono=None):
        return self._enqueue(lingua.t(testo), suono)

    def test(self, volume=None):
        """Return whether a test was queued. An explicit test works while paused."""
        message = ("Voice test. Guiding at zero point five." if self._lang() == "en"
                   else "Prova della voce. Guida a zero virgola cinque.")
        return self._enqueue(message, "ding", test=True, volume=volume)

    def _enqueue(self, text, tone, test=False, volume=None):
        with self._cv:
            if self._closed or not text or (not test and (self._muted or not self.cfg.get("voce", True))):
                return False
            voice = self._voices.get(self._lang())
            volume = min(100, max(0, int(self.cfg.get("volume", 100) if volume is None else volume)))
            if not voice or not volume:
                return False
            if len(self._pending) >= self.MAX_PENDING:
                self._dropped += 1
                return False
            self._pending.append((text, tone, voice, volume / 100, test))
            self._cv.notify()
            return True

    def _command(self, args, data=None):
        with self._cv:
            if self._cancel:
                return
            self._proc = p = subprocess.Popen(args, stdin=subprocess.PIPE,
                                              stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        try:
            _, err = p.communicate(data, timeout=25)
            if p.returncode:
                raise OSError(err.decode("utf-8", "replace").strip()[:180] or f"{args[0]} failed")
        except subprocess.TimeoutExpired:
            p.kill()
            p.communicate()
            raise OSError(f"{args[0]} timed out") from None
        finally:
            with self._cv:
                self._proc = None

    def _speak(self, text, tone, voice, volume):
        with tempfile.TemporaryDirectory(prefix="guida-voice-") as folder:
            audio = Path(folder) / "alert.aiff"
            # Only fixed options are passed on the command line. Text is sent through stdin.
            self._command([SAY, "-v", voice, "-o", str(audio), "-f", "-"], text.encode("utf-8"))
            if self._cancel:
                return
            if audio.stat().st_size < 64:
                raise OSError("macOS generated an empty alert")
            if self._capture is not None:
                self._capture.mkdir(mode=0o700, parents=True, exist_ok=True)
                with tempfile.NamedTemporaryFile(dir=self._capture, prefix="alert-", suffix=".aiff",
                                                 delete=False) as dest, audio.open("rb") as src:
                    shutil.copyfileobj(src, dest)
                return
            if tone in TONES:
                path = Path("/System/Library/Sounds") / (TONES[tone] + ".aiff")
                if path.is_file():
                    try:
                        self._command([PLAYER, "-v", str(0.55 * volume), str(path)])
                    except OSError:
                        pass  # Optional chimes must never suppress the spoken message.
            self._command([PLAYER, "-v", str(volume), str(audio)])

    def _worker(self):
        while True:
            with self._cv:
                self._cv.wait_for(lambda: self._pending or self._closed)
                if self._closed:
                    return
                text, tone, voice, volume, test = self._pending.popleft()
                if not test and not self.cfg.get("voce", True):
                    continue
                self._speaking, self._cancel = True, False
            error = ""
            try:
                self._speak(text, tone, voice, volume)
            except Exception as exc:
                error = str(exc)  # One bad audio device must not kill overnight monitoring.
            with self._cv:
                if not self._cancel:
                    self._error = error
                    if not error:
                        self._completed += 1
                self._speaking = False
