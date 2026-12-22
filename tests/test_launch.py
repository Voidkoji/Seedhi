"""Exercise the desktop entry point with site packages disabled."""

import csv
import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import unittest
import urllib.request
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class DesktopTest(unittest.TestCase):
    def test_no_npm_or_pip_required(self):
        with tempfile.TemporaryDirectory() as temp:
            with socket.socket() as listener:
                listener.bind(("127.0.0.1", 0))
                port = listener.getsockname()[1]
            env = dict(
                os.environ,
                SEEDHI_DB=str(Path(temp) / "test.db"),
                GEMINI_API_KEY="",
                SEEDHI_ADMIN_TOKEN="",
                SEEDHI_PORT=str(port),
            )
            cmd = [sys.executable, "-I", "-S", "backend/main.py"]
            p = subprocess.Popen(cmd, cwd=ROOT, stdout=subprocess.PIPE, env=env, text=True)
            try:
                base = "http://127.0.0.1:" + str(port)
                self.assertIn("Local mode", p.stdout.readline())
                self.assertIn(base, p.stdout.readline())
                client = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                for path in [
                    "/",
                    "/app.js",
                    "/pdf.js",
                    "/vendor/pdf.worker.min.mjs",
                    "/style.css",
                    "/health",
                ]:
                    with client.open(base + path, timeout=5) as resp:
                        self.assertEqual(resp.status, 200)
                        self.assertEqual(resp.headers.get("X-Content-Type-Options"), "nosniff")
                        self.assertTrue(resp.read())
                headers = {
                    "Content-Type": "application/json",
                    "Origin": base,
                    "Authorization": "Bearer " + secrets.token_hex(32),
                    "X-Session-ID": str(uuid.uuid4()),
                }

                def api(path, data=None):
                    body = json.dumps(data).encode() if data is not None else None
                    req = urllib.request.Request(base + "/api/" + path, data=body, headers=headers)
                    with client.open(req, timeout=5) as resp:
                        return json.load(resp)

                api("session", {"ai_acknowledged": True})
                self.assertFalse(api("state")["ai_enabled"])
                api("pilot/enroll", {"consent": True})
                self.assertEqual(len(api("state")["pilot"]), 2)
            finally:
                p.terminate()
                p.wait(timeout=5)
                p.stdout.close()
            subprocess.run(
                cmd + ["--export"], cwd=ROOT, env=env, check=True, capture_output=True, timeout=10
            )
            exported = next((Path(temp) / "exports").glob("*.csv"))
            with exported.open(encoding="utf-8-sig", newline="") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), 2)
            self.assertEqual({r["topic"] for r in rows}, {"series", "parallel"})
