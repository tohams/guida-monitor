#!/usr/bin/env python3
"""Install Guida Monitor as a per-user macOS LaunchAgent, or manage an existing install."""

import argparse
import hashlib
import http.client
import json
import os
from pathlib import Path
import plistlib
import shutil
import socket
import subprocess
import sys
import tempfile
import time

LABEL = "local.guida.monitor"
PORT = 8765
URL = f"http://127.0.0.1:{PORT}/"
RUNTIME = ("webmonitor.py", "app.py", "capture.py", "optics.py", "flip_watch.py", "mac_voice.py", "astro.py",
           "report.py", "run_eta.py", "simulatore.py", "lingua.py", "tray.py", "LICENSE")
WEB_ASSETS = ("mac.html", "mac.css", "mac.js", "mount3d.js", "red-snake.png")
SOURCE = Path(__file__).resolve().parent
MARKER = ".guida-monitor-service"
READER = "Red Snake Reader"


def healthy():
    conn = http.client.HTTPConnection("127.0.0.1", PORT, timeout=0.6)
    try:
        conn.request("GET", "/api/health")
        response = conn.getresponse()
        if response.status != 200:
            return False
        result = json.loads(response.read(8192))
        return isinstance(result, dict) and result.get("app") == "guida-monitor-mac"
    except (OSError, http.client.HTTPException, ValueError):
        return False
    finally:
        conn.close()


def wait_until(check, failure, timeout=15):
    deadline = time.monotonic() + timeout
    while not check():
        if time.monotonic() >= deadline:
            raise RuntimeError(failure)
        time.sleep(0.2)


def port_available():
    with socket.socket() as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind(("127.0.0.1", PORT))
            sock.listen()
            return True
        except OSError:
            return False


def launchctl(*args, check=True):
    result = subprocess.run(["/bin/launchctl", *args], text=True, capture_output=True)
    if check and result.returncode:
        raise RuntimeError(result.stderr.strip() or f"launchctl {args[0]} failed")
    return result


def write_atomic(path, data):
    """Keep launchd and Finder from reading partially written plists."""
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        tmp = Path(out.name)
        try:
            out.write(data)
            out.flush()
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)


def stage_reader(staged, installed):
    """Preserve the helper's signed identity across dashboard-only updates."""
    source = SOURCE / "ASIAIRReader.m"
    metadata = plistlib.dumps({
        "CFBundleName": READER,
        "CFBundleExecutable": READER,
        "CFBundleIdentifier": "local.redsnake.observatory.reader",
        "CFBundlePackageType": "APPL",
        "CFBundleVersion": "1",
        "CFBundleShortVersionString": "1.0",
        "LSUIElement": True,
        "NSAccessibilityUsageDescription":
            "Read the displayed focuser position and active filter in ASIAIR when monitoring starts.",
        "ReaderSourceSHA256": hashlib.sha256(source.read_bytes()).hexdigest(),
    })
    bundle = staged / (READER + ".app")
    current = installed / bundle.name
    info = Path("Contents/Info.plist")
    binary = Path("Contents/MacOS") / READER
    verify = ["/usr/bin/codesign", "--verify", "--strict", str(bundle)]
    if (current.is_dir() and not current.is_symlink()
            and not any(path.is_symlink() for path in current.rglob("*"))
            and (current / info).is_file() and (current / info).read_bytes() == metadata
            and os.access(current / binary, os.X_OK)):
        shutil.copytree(current, bundle, symlinks=True)
        if subprocess.run(verify, capture_output=True).returncode == 0:
            return
        shutil.rmtree(bundle)

    # Check for a selected developer directory before invoking the clang shim,
    # which could otherwise prompt for installation of the Command Line Tools.
    try:
        tools = subprocess.run(["/usr/bin/xcode-select", "-p"], capture_output=True)
        available = tools.returncode == 0
    except FileNotFoundError:
        available = False
    if not available:
        print("Command Line Tools unavailable. Installing without Red Snake Reader. "
              "Automatic readings from the ASIAIR window will be unavailable.", file=sys.stderr)
        return

    (bundle / binary).parent.mkdir(parents=True)
    (bundle / info).write_bytes(metadata)
    commands = [
        ["/usr/bin/clang", "-fobjc-arc", "-framework", "AppKit", "-framework", "ApplicationServices",
         "-O2", str(source), "-o", str(bundle / binary)],
        ["/usr/bin/codesign", "--force", "--sign", "-", "--timestamp=none", str(bundle)],
        verify,
    ]
    for command in commands:
        result = subprocess.run(command, capture_output=True, text=True)
        if result.returncode:
            detail = result.stderr.strip() or result.stdout.strip()
            raise RuntimeError(f"Could not build {READER} with {command[0]}. {detail}")


class Installer:
    def __init__(self, home):
        self.domain = f"gui/{os.getuid()}"
        self.target = f"{self.domain}/{LABEL}"
        self.root = home / "Library/Application Support/Guida Monitor"
        self.service = self.root / "service"
        self.logs = self.root / "logs"
        self.data = self.root / "data"
        self.agent = home / "Library/LaunchAgents" / f"{LABEL}.plist"
        self.link = home / "Applications/Guida Monitor.webloc"

    def definition(self):
        return {
            "Label": LABEL,
            "ProgramArguments": [sys.executable, "-B", "-u", str(self.service / "webmonitor.py"),
                                 "--data-dir", str(self.data), "--port", str(PORT)],
            "WorkingDirectory": str(self.service),
            "RunAtLoad": True,
            "KeepAlive": {"SuccessfulExit": False},
            "ThrottleInterval": 10,
            "ExitTimeOut": 20,
            "Umask": 0o077,
            "StandardOutPath": str(self.logs / "stdout.log"),
            "StandardErrorPath": str(self.logs / "stderr.log"),
        }

    def check_paths(self):
        for path in (self.root, self.data, self.service, self.logs, self.agent,
                     self.logs / "stdout.log", self.logs / "stderr.log"):
            if path.is_symlink():
                raise RuntimeError(f"Refusing to follow a symbolic link at {path}")
        if self.service.exists():
            marker = self.service / MARKER
            if not marker.is_file() or marker.read_text() != LABEL:
                raise RuntimeError(f"Unrecognized service folder at {self.service}")
        if self.agent.exists():
            agent = plistlib.loads(self.agent.read_bytes())
            if (not isinstance(agent, dict) or agent.get("Label") != LABEL
                    or agent.get("WorkingDirectory") != str(self.service)):
                raise RuntimeError(f"Unrecognized LaunchAgent at {self.agent}")

    def loaded(self):
        result = launchctl("print", self.target, check=False)
        if result.returncode:
            return False
        if str(self.agent) not in result.stdout:
            raise RuntimeError(f"A different service is registered as {LABEL}.")
        return True

    def stop(self):
        self.check_paths()
        if self.loaded():
            launchctl("bootout", self.target)
            wait_until(lambda: not self.loaded(), "Timed out stopping Guida Monitor.", 25)

    def start(self):
        self.check_paths()
        if not self.agent.is_file() or not self.service.is_dir():
            raise RuntimeError("Run mac_install.py install first.")
        if self.loaded():
            if not healthy():
                launchctl("kickstart", self.target)
        else:
            wait_until(port_available, f"Port {PORT} is occupied. Stop the other server first.", 4)
            launchctl("bootstrap", self.domain, str(self.agent))
        wait_until(healthy, f"Dashboard unavailable. Check {self.logs / 'stderr.log'}")
        print(f"Guida Monitor is running at {URL}")

    def install(self):
        self.check_paths()
        shortcut = plistlib.dumps({"URL": URL})
        if self.link.is_symlink() or (self.link.exists() and self.link.read_bytes() != shortcut):
            raise RuntimeError(f"Another shortcut already exists at {self.link}")
        was_loaded = self.loaded()
        if not was_loaded and not port_available():
            raise RuntimeError(f"Port {PORT} is occupied. Stop the other server first.")
        for directory in (self.root, self.data, self.logs, self.link.parent, self.agent.parent):
            directory.mkdir(mode=0o700, parents=True, exist_ok=True)

        # Stage a complete release before stopping the running copy. Data stays outside it.
        old_plist = self.agent.read_bytes() if self.agent.exists() else None
        with tempfile.TemporaryDirectory(prefix=".install-", dir=self.root) as temp:
            staged, previous = Path(temp) / "new", Path(temp) / "old"
            staged.mkdir()
            for name in RUNTIME:
                source = SOURCE / name
                if name.endswith(".py"):
                    compile(source.read_bytes(), name, "exec")
                shutil.copyfile(source, staged / name)
            shutil.copytree(SOURCE / "ui", staged / "ui", ignore=shutil.ignore_patterns(".*"))
            for name in WEB_ASSETS:
                asset = staged / "ui" / name
                if not asset.is_file() or not asset.stat().st_size:
                    raise RuntimeError(f"Missing or empty dashboard file ui/{name}")
            stage_reader(staged, self.service)
            (staged / MARKER).write_text(LABEL)
            self.stop()
            if self.service.exists():
                self.service.rename(previous)
            try:
                staged.rename(self.service)
                write_atomic(self.agent, plistlib.dumps(self.definition()))
                self.start()
                write_atomic(self.link, shortcut)
            except BaseException:
                # Restore the previous executable and plist if startup failed.
                try:
                    self.stop()
                finally:
                    if self.service.exists():
                        self.service.rename(staged)
                    if previous.exists():
                        previous.rename(self.service)
                    if old_plist is None:
                        self.agent.unlink(missing_ok=True)
                    else:
                        write_atomic(self.agent, old_plist)
                    if was_loaded:
                        self.start()
                raise
        print(f"Open the dashboard from {self.link}")

    def status(self):
        self.check_paths()
        if not self.loaded():
            print("Stopped." if self.agent.exists() else "Not installed.")
            return 1
        if not healthy():
            raise RuntimeError(f"Agent loaded but dashboard unavailable. Check {self.logs}")
        print(f"Guida Monitor is running at {URL}")
        return 0

    def uninstall(self):
        self.stop()
        self.agent.unlink(missing_ok=True)
        if self.service.exists():
            shutil.rmtree(self.service)
        if (not self.link.is_symlink() and self.link.is_file()
                and self.link.read_bytes() == plistlib.dumps({"URL": URL})):
            self.link.unlink()
        print(f"Removed Guida Monitor. Settings, reports and logs remain in {self.root}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("install", "start", "stop", "status", "uninstall"))
    args = parser.parse_args()
    if sys.platform != "darwin" or sys.version_info < (3, 9) or os.getuid() == 0:
        parser.error("Use Python 3.9 or newer on macOS from your regular account, without sudo.")
    os.umask(0o077)
    try:
        return getattr(Installer(Path.home()), args.action)()
    except (RuntimeError, OSError, SyntaxError, plistlib.InvalidFileException) as exc:
        print(exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
