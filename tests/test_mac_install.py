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
        self.reader_source = self.source / "ASIAIRReader.m"
        self.reader_source.write_text("// test reader")
        self.bundle = self.app.service / "Red Snake Reader.app"
        self.binary = self.bundle / "Contents/MacOS/Red Snake Reader"
        self.builds = 0
        self.no_tools = False
        self.fail_tool = None
        self.commands = []
        self.running = False
        stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        stack.enter_context(patch.object(installer, "SOURCE", self.source))
        stack.enter_context(patch.object(installer.subprocess, "run", side_effect=self.native))
        stack.enter_context(patch.object(installer, "launchctl", side_effect=self.launchctl))
        stack.enter_context(patch.object(installer, "port_available", return_value=True))
        stack.enter_context(patch.object(installer, "healthy", side_effect=lambda: self.running))

    def native(self, command, **kwargs):
        """Simulate compilation and signing without calling any system tools."""
        self.commands.append(command)
        if self.fail_tool in command:
            return subprocess.CompletedProcess(command, 1, "", "simulated failure")
        if command == ["/usr/bin/xcode-select", "-p"]:
            return subprocess.CompletedProcess(command, int(self.no_tools))
        if command[0] == "/usr/bin/clang":
            self.assertEqual(command[1:-1], ["-fobjc-arc", "-framework", "AppKit", "-framework",
                                            "ApplicationServices", "-O2", str(self.reader_source), "-o"])
            self.builds += 1
            output = Path(command[-1])
            output.write_bytes(f"mock build {self.builds}".encode())
            output.chmod(0o700)
        elif command[0] == "/usr/bin/codesign":
            contents = Path(command[-1]) / "Contents"
            binary = (contents / "MacOS/Red Snake Reader").read_bytes()
            seal = contents / "_CodeSignature/CodeResources"
            if "--verify" in command:
                self.assertIn("--strict", command)
                if not seal.exists() or seal.read_bytes() != binary:
                    return subprocess.CompletedProcess(command, 1, "", "invalid signature")
            else:
                self.assertEqual(command[command.index("--sign") + 1], "-")
                seal.parent.mkdir()
                seal.write_bytes(binary)
        else:
            self.fail(command)
        return subprocess.CompletedProcess(command, 0, "", "")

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
        self.assertFalse((self.app.service / self.reader_source.name).exists())
        info = plistlib.loads((self.bundle / "Contents/Info.plist").read_bytes())
        self.assertEqual(info["CFBundleIdentifier"], "local.redsnake.observatory.reader")
        self.assertEqual(info["CFBundleExecutable"], self.binary.name)
        self.assertEqual(info["CFBundlePackageType"], "APPL")
        self.assertIs(info["LSUIElement"], True)
        self.assertEqual(info["NSAccessibilityUsageDescription"],
                         "Read the displayed focuser position and active filter in ASIAIR when monitoring starts.")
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

    def test_reader_reused_after_verification_and_rebuilt_if_stale_or_tampered(self):
        def files():
            return {p.relative_to(self.bundle): p.read_bytes() for p in self.bundle.rglob("*") if p.is_file()}

        self.app.install()
        original = files()
        self.commands.clear()
        self.no_tools = True
        (self.source / "webmonitor.py").write_text("# dashboard change")
        self.app.install()
        self.assertEqual(len(self.commands), 1)
        self.assertIn("--verify", self.commands[0])
        self.assertEqual(original, files())
        self.no_tools = False
        self.reader_source.write_text("// changed")
        self.app.install()
        self.assertEqual(self.builds, 2)
        self.binary.write_text("tampered")
        self.app.install()
        self.assertEqual(self.binary.read_bytes(), b"mock build 3")

    def test_missing_tools_allows_install_without_reader(self):
        self.no_tools = True
        with contextlib.redirect_stderr(io.StringIO()) as warnings:
            self.app.install()
        self.assertIn("without Red Snake Reader", warnings.getvalue())
        self.assertTrue(self.running)
        self.assertFalse(self.bundle.exists())
        self.assertEqual(self.builds, 0)

    def test_reader_build_failure_keeps_existing_service_running(self):
        self.app.install()
        self.reader_source.write_text("// new")
        for failure in ("/usr/bin/clang", "--sign", "--verify"):
            self.fail_tool = failure
            with self.subTest(failure=failure), patch.object(self.app, "stop") as stop:
                with self.assertRaisesRegex(RuntimeError, "simulated failure"):
                    self.app.install()
                stop.assert_not_called()
                self.assertTrue(self.running)
                self.assertEqual(self.binary.read_bytes(), b"mock build 1")

    def test_upgrade_failure_restores_previous_service(self):
        self.app.install()
        old = self.app.agent.read_bytes()
        (self.source / "webmonitor.py").write_text("# new")
        self.reader_source.write_text("// changed")
        with patch.object(installer, "healthy", side_effect=[RuntimeError("startup failed"), True]):
            with self.assertRaisesRegex(RuntimeError, "startup failed"):
                self.app.install()
        self.assertTrue(self.running)
        self.assertEqual((self.app.service / "webmonitor.py").read_text(), "# original")
        self.assertEqual(self.binary.read_bytes(), b"mock build 1")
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
