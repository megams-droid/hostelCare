"""Automated tests for HostelCare AI – Smart Hostel Complaint Assistant."""

from __future__ import annotations

import json
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

from app.agent_engine import CATEGORIES, HostelCareAgent, classify_category
from app.server import create_server
from app.storage import ComplaintStore


class TestHostelCareAgent(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.store = ComplaintStore(data_dir=Path(self.tmpdir.name))
        self.agent = HostelCareAgent(self.store)

    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    def test_sample_mega_conversation(self) -> None:
        start = self.agent.start_session()
        sid = start["session_id"]
        self.assertIn("Welcome to HostelCare AI", start["reply"])

        r1 = self.agent.process_turn(sid, "I have a problem with the electricity in my room.")
        self.assertEqual(r1["collected"]["category"], "Electrical problems")
        self.assertIn("name", r1["reply"].lower())

        r2 = self.agent.process_turn(sid, "Mega.")
        self.assertEqual(r2["collected"]["student_name"], "Mega")
        self.assertIn("register number", r2["reply"].lower())

        r3 = self.agent.process_turn(sid, "Register number 711525BCS092, Block B, Room 204.")
        self.assertEqual(r3["collected"]["register_number"], "711525BCS092")
        self.assertEqual(r3["collected"]["hostel_block"], "Block B")
        self.assertEqual(r3["collected"]["room_number"], "204")
        self.assertIn("explain", r3["reply"].lower())

        r4 = self.agent.process_turn(sid, "The fan is not working.")
        self.assertEqual(r4["collected"]["issue_description"], "The fan is not working")
        self.assertIn("immediate safety concern", r4["reply"].lower())

        r5 = self.agent.process_turn(sid, "No.")
        self.assertEqual(r5["stage"], "confirming")
        self.assertIn("confirm", r5["reply"].lower())

        r6 = self.agent.process_turn(sid, "Yes.")
        self.assertTrue(r6["completed"])
        self.assertEqual(r6["complaint"]["complaint_id"], "HC1025")
        self.assertEqual(r6["complaint"]["priority"], "Medium")
        self.assertIn("12–24 hours", r6["reply"])
        self.assertIn("HC1025", r6["reply"])

    def test_all_nine_categories(self) -> None:
        samples = {
            "Electrical problems": "The tubelight in my room is flickering",
            "Water supply issues": "There is no drinking water in the water cooler",
            "Plumbing problems": "The washroom tap is leaking and the sink is clogged",
            "Wi-Fi and internet issues": "The hostel Wi-Fi router keeps disconnecting",
            "Room cleaning": "Our room is very dirty and needs sweeping and pest control",
            "Food and dining problems": "The mess dinner food was stale today",
            "Furniture damage": "My study chair and cupboard door hinge are broken",
            "Security concerns": "Someone stole a bag and the main gate CCTV is off",
        }
        for expected_cat, text in samples.items():
            self.assertEqual(classify_category(text), expected_cat)
        self.assertIsNone(classify_category("I need help with laundry token timing"))

    def test_critical_emergency_and_confirmation_edit(self) -> None:
        sid = self.agent.start_session()["session_id"]
        self.agent.process_turn(sid, "My switchboard is sparking right now")
        self.agent.process_turn(sid, "My name is Arjun")
        self.agent.process_turn(sid, "Reg 22BCE1045, Block A, Room 101")
        r_confirm = self.agent.process_turn(sid, "No, room is 102")
        self.assertEqual(r_confirm["stage"], "confirming")
        self.assertEqual(r_confirm["collected"]["room_number"], "102")

        done = self.agent.process_turn(sid, "Yes")
        self.assertTrue(done["completed"])
        self.assertEqual(done["complaint"]["priority"], "Critical")
        self.assertIn("15–30 minutes", done["complaint"]["estimated_response_timeframe"])


class TestHostelCareHTTPServer(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.server = create_server(host="127.0.0.1", port=0, data_dir=Path(self.tmpdir.name))
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.tmpdir.cleanup()

    def _request(self, path: str, method: str = "GET", payload: dict | None = None) -> tuple[int, str]:
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        headers = {"Content-Type": "application/json"} if payload is not None else {}
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=data, headers=headers, method=method)
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.getcode(), resp.read().decode("utf-8")

    def test_end_to_end_api_and_n8n_workflow_valid(self) -> None:
        code, health_raw = self._request("/api/health")
        self.assertEqual(code, 200)
        health = json.loads(health_raw)
        self.assertEqual(health["categories"], CATEGORIES)

        # Serve index.html
        code, html_body = self._request("/")
        self.assertEqual(code, 200)
        self.assertIn("HostelCare AI", html_body)

        # n8n incoming-call flow
        _, s1 = self._request("/api/n8n/incoming-call", "POST", {"caller_phone": "+919999999999"})
        sid = json.loads(s1)["session_id"]
        for turn in [
            "Wi-Fi is not working in my room",
            "Karthik",
            "711525BCS011 Block C Room 310",
            "No",
            "Yes",
        ]:
            _, resp_raw = self._request("/api/n8n/incoming-call", "POST", {"session_id": sid, "transcript": turn})
        final = json.loads(resp_raw)
        self.assertTrue(final["completed"])
        cid = final["complaint"]["complaint_id"]

        # Update status via PATCH
        _, patched_raw = self._request(f"/api/complaints/{cid}", "PATCH", {"status": "In Progress"})
        self.assertEqual(json.loads(patched_raw)["complaint"]["status"], "In Progress")

        # Export CSV
        _, csv_raw = self._request("/api/complaints/export.csv")
        self.assertIn(cid, csv_raw)
        self.assertIn("Wi-Fi and internet issues", csv_raw)

        # Twilio TwiML check
        _, twiml = self._request("/api/twilio/voice", "POST", {"CallSid": "CA12345"})
        self.assertIn("<Gather", twiml)

        # Validate n8n workflow JSON download
        _, wf_raw = self._request("/api/downloads/n8n-workflow")
        wf = json.loads(wf_raw)
        self.assertGreaterEqual(len(wf["nodes"]), 7)


if __name__ == "__main__":
    unittest.main()

