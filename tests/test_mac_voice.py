"""Run with python3 -B -m unittest discover -s tests. No speaker output."""
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch

import lingua
import mac_voice
from mac_voice import MacVoice


class MacVoiceTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(lingua.imposta, lingua.LINGUA)
        lingua.imposta("en")
        self.cfg = dict(lingua="en", volume=40, voce=True)
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)

    def voice(self):
        with patch.object(mac_voice, "_voices", return_value={"en": "Sam", "it": "Alice"}):
            voice = MacVoice(self.cfg, capture_dir=self.directory)
        self.addCleanup(voice.close)
        return voice

    def wait(self, voice, timeout=4):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            status = voice.status()
            if not status["queued"] and not status["speaking"]:
                return status
            time.sleep(0.01)
        self.fail(f"Speech worker did not finish: {voice.status()}")

    def test_translation_order_and_volume(self):
        voice = self.voice()
        voice._speak = Mock()
        self.assertTrue(voice.di("Messa a fuoco automatica in corso, avvisi sospesi", "ding"))
        self.assertTrue(voice.di("Fine messa a fuoco automatica"))
        self.assertTrue(voice.di("Meridian flip tra 5 minuti", "bip"))
        self.assertEqual(self.wait(voice)["completed"], 3)
        self.assertEqual([c.args for c in voice._speak.call_args_list], [
            ("Autofocus running, alerts paused", "ding", "Sam", .4),
            ("Autofocus finished", None, "Sam", .4),
            ("Meridian flip in 5 minutes", "bip", "Sam", .4),
        ])

    def test_explicit_test_while_paused(self):
        voice = self.voice()
        voice._speak = Mock()
        voice.muted = True
        self.assertFalse(voice.di("Stella guida persa"))
        self.cfg.update(lingua="it", volume=25, voce=False)
        self.assertTrue(voice.test())
        self.assertEqual(self.wait(voice)["completed"], 1)
        voice._speak.assert_called_once_with("Prova della voce. Guida a zero virgola cinque.",
                                             "ding", "Alice", .25)
        voice.muted = False
        self.assertFalse(voice.di("Dither"))
        self.cfg["volume"] = 0
        self.assertFalse(voice.test())

    def test_queue_is_bounded_and_pause_cancels(self):
        voice = self.voice()
        started, release = threading.Event(), threading.Event()
        self.addCleanup(release.set)

        def hold(*args):
            started.set()
            release.wait(3)

        voice._speak = hold
        voice.di("Dither")
        self.assertTrue(started.wait(2))
        for i in range(voice.MAX_PENDING):
            self.assertTrue(voice.di(str(i)))
        self.assertFalse(voice.di("overflow"))
        self.assertEqual(voice.status()["dropped"], 1)
        voice.muted = True
        release.set()
        self.assertEqual(self.wait(voice)["completed"], 0)
        voice.close()
        self.assertFalse(voice.test())

    def test_audio_failure_recovers(self):
        voice = self.voice()
        voice._speak = Mock(side_effect=[OSError("speaker unavailable"), None])
        voice.test()
        self.assertIn("speaker unavailable", self.wait(voice)["error"])
        voice.test()
        self.assertEqual(self.wait(voice)["error"], "")
        self.assertEqual(voice.status()["completed"], 1)

    def test_player_uses_per_alert_volume_and_removes_temp_file(self):
        voice = self.voice()
        voice._capture = None
        calls = []

        def command(args, data=None):
            calls.append((args, data))
            if args[0] == mac_voice.SAY:
                Path(args[args.index("-o") + 1]).write_bytes(b"FORM" + bytes(128))

        voice._command = command
        voice.di("-o sample")
        self.assertEqual(self.wait(voice)["completed"], 1)
        self.assertEqual(calls[0][1], b"-o sample")
        self.assertNotIn("-o sample", calls[0][0])
        self.assertEqual(calls[1][0][:3], [mac_voice.PLAYER, "-v", "0.4"])
        self.assertFalse(Path(calls[1][0][3]).exists())

    def test_close_kills_active_command(self):
        voice = self.voice()
        started, killed = threading.Event(), threading.Event()
        proc = Mock(returncode=-9)

        def communicate(*args, **kwargs):
            started.set()
            killed.wait(3)
            return None, b""

        proc.communicate.side_effect = communicate
        proc.kill.side_effect = killed.set
        with patch.object(mac_voice.subprocess, "Popen", return_value=proc):
            voice.test()
            self.assertTrue(started.wait(2))
            voice.close()
        self.assertTrue(killed.is_set())
        self.assertFalse(voice.status()["speaking"])
        self.assertEqual(list(self.directory.iterdir()), [])

    @unittest.skipUnless(sys.platform == "darwin", "Uses the macOS speech synthesizer")
    def test_real_silent_render(self):
        voice = MacVoice(self.cfg, capture_dir=self.directory)
        self.addCleanup(voice.close)
        self.assertTrue(voice.test(), voice.status())
        self.assertEqual(self.wait(voice, 30)["completed"], 1, voice.status())
        files = list(self.directory.glob("*.aiff"))
        self.assertEqual(len(files), 1)
        self.assertEqual(files[0].read_bytes()[:4], b"FORM")
        self.assertGreater(files[0].stat().st_size, 1024)
        self.assertEqual(files[0].stat().st_mode & 0o077, 0)


if __name__ == "__main__":
    unittest.main()
