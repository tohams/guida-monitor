"""Compile only a test entry point. Never launch the ASIAIR app reader."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


HARNESS = r'''
#define main unusedReaderMain
#include "ASIAIRReader.m"
#undef main
int main(void) {
    @autoreleasepool {
        NSData *data = [NSFileHandle.fileHandleWithStandardInput readDataToEndOfFile];
        NSArray *labels = [NSJSONSerialization JSONObjectWithData:data options:0 error:NULL];
        NSData *out = [NSJSONSerialization dataWithJSONObject:readings(labels) options:0 error:NULL];
        [NSFileHandle.fileHandleWithStandardOutput writeData:out];
    }
    return 0;
}
'''


@unittest.skipUnless(sys.platform == "darwin", "Requires macOS frameworks")
class ReaderLabelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if (not Path("/usr/bin/xcode-select").exists() or not Path("/usr/bin/clang").exists()
                or subprocess.run(["/usr/bin/xcode-select", "-p"], capture_output=True).returncode):
            raise unittest.SkipTest("Requires macOS Command Line Tools")
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.parser = Path(folder.name) / "parse-labels"
        root = Path(__file__).resolve().parents[1]
        subprocess.run(["/usr/bin/clang", "-fobjc-arc", "-framework", "AppKit",
                        "-framework", "ApplicationServices", "-I", str(root), "-x", "objective-c",
                        "-", "-o", str(cls.parser)], input=HARNESS, text=True, check=True, timeout=60)

    def parse(self, *labels):
        result = subprocess.run([str(self.parser)], input=json.dumps(labels), text=True,
                                capture_output=True, check=True, timeout=5)
        return json.loads(result.stdout)

    def test_toolbar_and_slow_focuser(self):
        actual = self.parse(("button", "nav icon camera"), ("text", "22:36:41"), ("text", "H"),
                            ("text", "R"), ("text", "G"), ("text", "B"),
                            ("button", "Slow"), ("button", "focuser fine backward"),
                            ("text", "5723"), ("button", "focuser fine forward"))
        self.assertEqual(actual, dict(status="ok", position=5723, filter="H"))

    def test_fast_zero_or_filter_alone(self):
        self.assertEqual(self.parse(("button", "Fast"), ("text", "0"),
                                    ("button", "Focuser Fine Forward")), dict(status="ok", position=0))
        self.assertEqual(self.parse(("button", "nav icon filter"), ("text", "4:17:03"),
                                    ("text", "OIII")), dict(status="ok", filter="OIII"))

    def test_missing_context_and_lookalikes(self):
        for labels in ([], [("text", "13:47:01"), ("text", "R")],
                       [("button", "nav icon camera"), ("text", "13:47:01"), ("text", "HFR")],
                       [("button", "nav icon camera"), ("text", "13:47:01"), ("button", "Hist."), ("text", "R")],
                       [("text", "4096"), ("button", "Slow"), ("button", "focuser fine forward")],
                       [("text", "6500"), ("button", "focuser fine forward")],
                       [("button", "Slow"), ("text", "2.15"), ("button", "focuser fine forward")]):
            with self.subTest(labels=labels):
                self.assertEqual(self.parse(*labels), dict(status="unavailable"))

    def test_conflicting_controls_are_ambiguous(self):
        pair = [("button", "Fast"), ("text", "4792"), ("button", "focuser fine forward")]
        self.assertEqual(self.parse(*pair, ("text", "4821"), ("button", "focuser fine forward")),
                         dict(status="ambiguous"))
