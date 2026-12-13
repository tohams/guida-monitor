"""Exercise install and uninstall with an isolated home and no real launchctl jobs."""
import contextlib
import io
import plistlib
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import mac_install as installer


class InstallTests(unittest.TestCase):
    def setUp(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        tmp = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.app = installer.Installer(tmp / "test account")
        self.source = tmp / "test source"
        (self.source / "ui").mkdir(parents=True)
        for name in installer.WEB_ASSETS:
            (self.source / "ui" / name).write_text("test")
        (self.source / "impostazioni.json").write_text("personal")
        for name in installer.RUNTIME:
            (self.source / name).write_text("# original")
        self.running = False
        stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        stack.enter_context(patch.object(installer, "SOURCE", self.source))
        stack.enter_context(patch.object(installer, "launchctl", side_effect=self.launchctl))
        stack.enter_context(patch.object(installer, "port_available", return_value=True))
        stack.enter_context(patch.object(installer, "healthy", side_effect=lambda: self.running))

    def launchctl(self, action, target, *paths, check=True):
        if action == "bootstrap":
            self.assertEqual(target, self.app.domain)
            self.assertEqual(paths, (str(self.app.agent),))
            self.running = True
        elif action == "bootout":
            self.assertEqual(target, self.app.target)
            self.running = False
        elif action == "print":
            self.assertEqual(target, self.app.target)
            self.assertFalse(check)
            return subprocess.CompletedProcess([], int(not self.running), f"path = {self.app.agent}")
        else:
            self.fail(action)

    def test_lifecycle_and_allowed_files(self):
        self.app.install()
        self.assertEqual(self.app.status(), 0)
        self.assertEqual(plistlib.loads(self.app.link.read_bytes())["URL"], installer.URL)
        agent = plistlib.loads(self.app.agent.read_bytes())
        self.assertEqual(agent["KeepAlive"], {"SuccessfulExit": False})
        self.assertEqual(agent["ProgramArguments"][-4:],
                         ["--data-dir", str(self.app.data), "--port", "8765"])
        self.assertTrue((self.app.service / "ui/mac.html").is_file())
        self.assertFalse((self.app.service / "impostazioni.json").exists())
        report = self.app.data / "session.html"
        report.write_text("retained")
        self.app.stop()
        self.assertEqual(self.app.status(), 1)
        self.app.start()
        self.assertTrue(self.running)
        self.app.install()
        self.app.uninstall()
        self.app.uninstall()
        self.assertFalse(self.running)
        self.assertFalse(self.app.service.exists())
        self.assertFalse(self.app.agent.exists())
        self.assertFalse(self.app.link.exists())
        self.assertEqual(report.read_text(), "retained")

    def test_upgrade_failure_restores_previous_service(self):
        self.app.install()
        old = self.app.agent.read_bytes()
        (self.source / "webmonitor.py").write_text("# new")
        with patch.object(installer, "healthy", side_effect=[RuntimeError("startup failed"), True]):
            with self.assertRaisesRegex(RuntimeError, "startup failed"):
                self.app.install()
        self.assertTrue(self.running)
        self.assertEqual((self.app.service / "webmonitor.py").read_text(), "# original")
        self.assertEqual(self.app.agent.read_bytes(), old)

    def test_bad_source_does_not_stop_active_agent(self):
        self.app.install()
        (self.source / "webmonitor.py").write_text("invalid !")
        with self.assertRaises(SyntaxError):
            self.app.install()
        self.assertTrue(self.running)
        self.assertEqual((self.app.service / "webmonitor.py").read_text(), "# original")

    def test_missing_ui_files_do_not_stop_active_agent(self):
        self.app.install()
        for name in installer.WEB_ASSETS:
            path = self.source / "ui" / name
            path.unlink()
            with self.assertRaisesRegex(RuntimeError, "dashboard file"):
                self.app.install()
            self.assertTrue(self.running)
            path.write_text("test")

    def test_failed_first_install_removes_broken_agent(self):
        with patch.object(installer, "healthy", side_effect=RuntimeError("startup failed")):
            with self.assertRaisesRegex(RuntimeError, "startup failed"):
                self.app.install()
        self.assertFalse(self.running)
        self.assertFalse(self.app.agent.exists())
        self.assertFalse(self.app.service.exists())
        self.assertFalse(self.app.link.exists())

    def test_other_launch_agent_untouched(self):
        self.app.agent.parent.mkdir(parents=True)
        other = plistlib.dumps({"Label": "some.other.agent"})
        self.app.agent.write_bytes(other)
        for action in (self.app.install, self.app.uninstall, self.app.stop):
            with self.assertRaisesRegex(RuntimeError, "Unrecognized"):
                action()
        self.assertEqual(self.app.agent.read_bytes(), other)

    def test_existing_app_files_untouched(self):
        self.app.service.mkdir(parents=True)
        other = self.app.service / "user-file"
        other.write_text("unrelated")
        with self.assertRaisesRegex(RuntimeError, "Unrecognized"):
            self.app.install()
        with self.assertRaisesRegex(RuntimeError, "Unrecognized"):
            self.app.uninstall()
        self.assertEqual(other.read_text(), "unrelated")

    def test_shortcut_collision(self):
        self.app.link.parent.mkdir(parents=True)
        self.app.link.write_text("unrelated")
        with self.assertRaisesRegex(RuntimeError, "shortcut"):
            self.app.install()
        self.assertEqual(self.app.link.read_text(), "unrelated")
        self.assertFalse(self.running)

    def test_port_collision(self):
        with patch.object(installer, "port_available", return_value=False):
            with self.assertRaisesRegex(RuntimeError, "occupied"):
                self.app.install()
        self.assertFalse(self.running)
        self.assertFalse(self.app.agent.exists())


if __name__ == "__main__":
    unittest.main()
