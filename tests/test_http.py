"""Local HTTP boundary and browser-independent monitoring."""
import http.client
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import webmonitor as wm


class LocalDashboard(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.addCleanup(setattr, wm.app, "BASE", wm.app.BASE)
        self.addCleanup(wm.lingua.imposta, wm.lingua.LINGUA)
        self.server = wm.LocalHTTP(0)
        self.addCleanup(self.server.server_close)
        with patch("mac_voice._voices", return_value={"en": "Test"}):
            self.monitor = self.server.monitor = wm.Monitor(Path(temp.name), Path(temp.name)/"audio")
        self.addCleanup(self.monitor.close)
        self.monitor.command("settings", {"keep_awake": False, "voce": False})
        threading.Thread(target=self.server.serve_forever, args=(.02,), daemon=True).start()
        self.addCleanup(self.server.shutdown)

    def get(self, path, data=None, **headers):
        conn = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=3)
        try:
            if data is not None:
                conn.request("POST", path, json.dumps(data), {"Content-Type":"application/json", **headers})
            else:
                conn.request("GET", path, headers=headers)
            resp = conn.getresponse()
            raw = resp.read()
            if resp.getheader("Content-Type") == "application/json":
                raw = json.loads(raw)
            return resp.status, raw
        finally:
            conn.close()

    def post(self, path, data):
        return self.get(path, data, **{"X-Guida": "1"})

    def test_local_origin_and_static_assets(self):
        self.assertEqual(self.server.server_address[0], "127.0.0.1")
        for file in wm.Handler.assets:
            status, data = self.get(file)
            self.assertEqual(status, 200)
            self.assertTrue(data)
        self.assertEqual(self.get("/api/health")[1]["app"], wm.APP_ID)
        self.assertEqual(self.get("/api/state", Host="example.org")[0], 403)
        self.assertEqual(self.get("/api/state", Origin="https://example.org")[0], 403)
        self.assertEqual(self.get("/api/voice", {})[0], 403)
        self.assertEqual(self.get("/api/voice", {}, Origin="null", **{"X-Guida":"1"})[0], 403)
        self.assertEqual(self.get("/settings.json")[0], 404)
        self.assertEqual(self.get("/reports/../settings.json")[0], 404)
        self.assertEqual(self.get("/app.py")[0], 404)
        self.assertEqual(self.post("/api/start", {"ip":"127.0.0.1"})[0], 400)

    def test_tab_independent_lifetime(self):
        _, start = self.post("/api/start", {"demo":True})
        args = {"session": start["id"]}
        self.assertEqual(self.post("/api/finestra_chiusa", args)[0], 400)
        self.assertEqual(self.post("/api/focus", args)[0], 200)
        time.sleep(1.2)  # No HTTP clients open while the monitor runs.
        state = self.get("/api/state")[1]["session"]
        self.assertGreaterEqual(state["n"], 2)
        self.assertTrue(state["af_da"])
        self.assertEqual(self.post("/api/pause",args)[0], 200)
        self.assertEqual(self.get("/api/state")[1]["session"]["monitor"],"pausa")
        _, result = self.post("/api/end", args)
        self.assertIn(b"Guiding report", self.get(result["url"])[1])
        self.assertIsNone(self.get("/api/state")[1]["session"])
        self.assertFalse(self.get("/api/health")[1]["active"])

    def test_never_guided_remains_armed_without_stall_warning(self):
        with patch.object(wm.Stream, "start", return_value=None):
            self.monitor.start(False, "192.168.1.2")
        session = self.monitor.session
        s = session.state
        with s.lock:
            session.ingest("guida", {"jsonrpc":"2.0","method":"get_app_state","result":"Stopped"})
            s.passo()
            self.assertEqual(s.stato_monitor(time.time()+3600), "waiting")
            self.assertIsNone(s.ferma_da)
            session.ingest("guida", {"Event":"GuideStep"})
            self.assertEqual(s.stato_monitor(time.time()+3600), "ferma")
