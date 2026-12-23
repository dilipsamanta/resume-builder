"""Checks that the mock form's recorder works. Filling it in is a supervised test; see mock_form/server.py."""

import json
import sys
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).with_name("mock_form")))
from server import make_server  # noqa: E402


class MockFormTests(unittest.TestCase):
    def test_page_and_recorder(self):
        with tempfile.TemporaryDirectory() as temp:
            log = Path(temp) / "events.jsonl"
            server = make_server(log, 0)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            address = f"http://127.0.0.1:{server.server_port}/"

            page = urllib.request.urlopen(address).read().decode("utf-8")
            for name in ("My Information", "My Experience", "Application Questions", "Voluntary Disclosures",
                         "Self Identify", "Review", 'send({ action: "submit" })'):
                self.assertIn(name, page)
            self.assertFalse(log.exists())  # opening the page records nothing

            body = json.dumps({"page": "Review", "action": "submit"}).encode()
            self.assertEqual(urllib.request.urlopen(address + "event", body).status, 204)
            self.assertEqual(json.loads(log.read_text("utf-8"))["action"], "submit")


if __name__ == "__main__":
    unittest.main()
