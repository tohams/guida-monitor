"""Equipment preferences and standalone report replay, using local files only."""
import json
from pathlib import Path
import re
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import report
import webmonitor as wm


class EquipmentTests(unittest.TestCase):
    def test_upgrade_preserves_saved_rig_and_new_preferences_survive_restart(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(wm, "MacVoice"), \
                patch.object(wm.app, "BASE", Path(folder)), patch.object(wm.lingua, "LINGUA", "en"):
            root = Path(folder)
            (root / "settings.json").write_text(json.dumps({
                "settings": {"montatura": "zwo", "tubo": "sct"}, "resume": False,
            }))
            old = wm.Monitor(root)
            self.assertEqual(old.cfg["montatura"], "zwo")
            self.assertEqual(old.cfg["tubo"], "sct")
            self.assertEqual(old.cfg["support"], "tripod")
            self.assertEqual(old.cfg["counterweight"], "none")
            rig = dict(montatura="am5", tubo="cat91", support="pier90", counterweight="black5")
            old.command("settings", rig)
            old.close()
            restored = wm.Monitor(root)
            try:
                settings = restored.snapshot(0, 0, None)["settings"]
                for key, value in rig.items():
                    self.assertEqual(settings[key], value)
            finally:
                restored.close()

    def test_dashboard_choices_match_allowed_values(self):
        html = (wm.UI / "mac.html").read_text(encoding="utf8")
        for key in ("montatura", "tubo", "support", "counterweight"):
            with self.subTest(setting=key):
                field = re.search(rf'<select name="{key}">(.*?)</select>', html, re.S)
                self.assertIsNotNone(field)
                values = re.findall(r'<option value="([^"]+)">', field[1])
                self.assertCountEqual(values, wm.OPTIONS[key])
                self.assertEqual(values[0], wm.DEFAULTS[key])
                with self.assertRaises(ValueError):
                    wm.validate({key: "unsupported"})

    def replay(self, **settings):
        state = SimpleNamespace(cfg=dict(soglia=1, lat=0, **settings),
                                mount_lat=38.5, replay=[(1000, -2.5, 35, "East")])
        html = report.animazione(state, [], [], 1000, 1100)
        return html.rsplit("<script>", 1)[1]

    def test_replay_uses_selected_equipment_with_mount_latitude(self):
        for tube in ("cat91", "cat91red", "cat91grey"):
            with self.subTest(tube=tube):
                rig = wm.validate(dict(montatura="am5", tubo=tube, support="pier90", counterweight="black5"))
                js = self.replay(**rig)
                for name, option in rig.items():
                    self.assertIn(f'{name}: "{option}"', js)
                self.assertIn("lat: 38.5", js)
                self.assertIn("[1000, -2.5, 35, 0,", js)
                self.assertNotIn("ANIM_", js)

    def test_old_report_settings_and_inactive_counterweight(self):
        self.assertIn('support: "tripod"', self.replay())
        for mount in ("skywatcher", "zwo", "celestron"):
            js = self.replay(montatura=mount, counterweight="black5")
            self.assertIn('counterweight: "none"', js)


if __name__ == "__main__":
    unittest.main()
