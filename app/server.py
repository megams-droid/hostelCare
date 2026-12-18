"""HTTP server for HostelCare AI – Smart Hostel Complaint Assistant."""

from __future__ import annotations

import html
import json
import mimetypes
import os
import sys
import urllib.parse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from .agent_engine import CATEGORIES, HostelCareAgent
from .storage import PRIORITY_TIMEFRAMES, ComplaintStore


BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"
N8N_WORKFLOW_PATH = BASE_DIR / "n8n" / "hostelcare-n8n-workflow.json"
GAS_PATH = BASE_DIR / "google-sheets" / "Code.gs"


def build_twiml(say_text: str, gather_action: str | None = None) -> str:
    escaped = html.escape(say_text, quote=True)
    if gather_action:
        action_escaped = html.escape(gather_action, quote=True)
        return (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            "<Response>\n"
            f'  <Gather input="speech" action="{action_escaped}" method="POST" speechTimeout="auto" language="en-IN">\n'
            f"    <Say voice=\"Polly.Aditi\">{escaped}</Say>\n"
            "  </Gather>\n"
            '  <Say voice="Polly.Aditi">I did not hear anything. Please call back if you still need assistance. Goodbye!</Say>\n'
            "</Response>"
        )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        "<Response>\n"
        f'  <Say voice="Polly.Aditi">{escaped}</Say>\n'
        "  <Hangup/>\n"
        "</Response>"
    )


class HostelCareHandler(BaseHTTPRequestHandler):
    """REST + Static + TwiML request handler."""

    server_version = "HostelCareAI/1.0"

    @property
    def store(self) -> ComplaintStore:
        return self.server.store  # type: ignore[attr-defined]

    @property
    def agent(self) -> HostelCareAgent:
        return self.server.agent  # type: ignore[attr-defined]

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        sys.stderr.write(f"[HostelCare] {self.address_string()} - {format % args}\n")

    def _send_json(self, status: int, payload: Any) -> None:
        raw = json.dumps(payload, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(raw)

    def _send_text(
        self,
        status: int,
        text: str,
        content_type: str = "text/plain; charset=utf-8",
        download_filename: str | None = None,
    ) -> None:
        raw = text.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Access-Control-Allow-Origin", "*")
        if download_filename:
            self.send_header("Content-Disposition", f'attachment; filename="{download_filename}"')
        self.end_headers()
        self.wfile.write(raw)

    def _read_body_dict(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length") or "0")
        raw = self.rfile.read(length) if length > 0 else b""
        if not raw:
            return {}
        content_type = (self.headers.get("Content-Type") or "").lower()
        text = raw.decode("utf-8", errors="replace")
        if "application/x-www-form-urlencoded" in content_type:
            parsed = urllib.parse.parse_qs(text, keep_blank_values=True)
            return {k: v[0] if len(v) == 1 else v for k, v in parsed.items()}
        try:
            data = json.loads(text)
            return data if isinstance(data, dict) else {}
        except json.JSONDecodeError:
            return {"raw": text}

    def do_OPTIONS(self) -> None:
        self.send_response(HTTPStatus.NO_CONTENT)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PATCH, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.end_headers()

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)

        if path == "/api/health":
            self._send_json(200, {
                "status": "ok",
                "service": "HostelCare AI – Smart Hostel Complaint Assistant",
                "categories": CATEGORIES,
                "priority_timeframes": PRIORITY_TIMEFRAMES,
            })
            return

        if path == "/api/complaints":
            items = self.store.list_complaints(
                status=qs.get("status", [None])[0],
                priority=qs.get("priority", [None])[0],
                category=qs.get("category", [None])[0],
                block=qs.get("block", [None])[0],
            )
            self._send_json(200, {"complaints": items, "count": len(items)})
            return

        if path == "/api/complaints/export.csv":
            csv_text = self.store.export_csv_text()
            self._send_text(
                200,
                csv_text,
                content_type="text/csv; charset=utf-8",
                download_filename="hostelcare_complaints.csv",
            )
            return

        if path == "/api/config":
            self._send_json(200, self.store.get_config(mask_secrets=True))
            return

        if path == "/api/downloads/n8n-workflow":
            if N8N_WORKFLOW_PATH.exists():
                self._send_text(
                    200,
                    N8N_WORKFLOW_PATH.read_text(encoding="utf-8"),
                    content_type="application/json; charset=utf-8",
                    download_filename="hostelcare-n8n-workflow.json",
                )
            else:
                self._send_json(404, {"error": "n8n workflow file not found"})
            return

        if path == "/api/downloads/google-apps-script":
            if GAS_PATH.exists():
                self._send_text(
                    200,
                    GAS_PATH.read_text(encoding="utf-8"),
                    content_type="text/plain; charset=utf-8",
                    download_filename="Code.gs",
                )
            else:
                self._send_json(404, {"error": "Google Apps Script file not found"})
            return

        # Serve static frontend
        target = "index.html" if path in ("/", "") else path.lstrip("/")
        static_root = STATIC_DIR.resolve()
        file_path = (static_root / target).resolve()
        if not str(file_path).startswith(str(static_root)) or not file_path.is_file():
            self._send_json(404, {"error": f"Not found: {path}"})
            return

        mime, _ = mimetypes.guess_type(str(file_path))
        content_type = mime or "application/octet-stream"
        if content_type.startswith("text/") or content_type in ("application/javascript", "application/json"):
            content_type += "; charset=utf-8"
        raw = file_path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)
        body = self._read_body_dict()

        if path == "/api/call/start":
            res = self.agent.start_session(
                session_id=body.get("session_id"),
                caller_phone=body.get("caller_phone"),
            )
            self._send_json(200, res)
            return

        if path == "/api/call/message":
            session_id = str(body.get("session_id") or "").strip()
            text = str(body.get("text") or body.get("transcript") or "").strip()
            if not session_id:
                started = self.agent.start_session()
                session_id = started["session_id"]
            res = self.agent.process_turn(session_id, text)
            self._send_json(200, res)
            return

        if path == "/api/config":
            updated = self.store.update_config(body)
            self._send_json(200, updated)
            return

        if path == "/api/n8n/incoming-call":
            session_id = str(body.get("session_id") or body.get("CallSid") or "").strip()
            transcript = str(
                body.get("transcript") or body.get("text") or body.get("SpeechResult") or ""
            ).strip()
            caller_phone = str(body.get("caller_phone") or body.get("From") or "").strip()

            if not transcript:
                started = self.agent.start_session(session_id=session_id or None, caller_phone=caller_phone)
                started["twiml"] = build_twiml(
                    started["reply"],
                    f"/api/twilio/gather?session_id={urllib.parse.quote(started['session_id'])}",
                )
                self._send_json(200, started)
                return

            if not session_id:
                session_id = self.agent.start_session(caller_phone=caller_phone)["session_id"]
            res = self.agent.process_turn(session_id, transcript)
            next_action = (
                None
                if res["completed"]
                else f"/api/twilio/gather?session_id={urllib.parse.quote(res['session_id'])}"
            )
            res["twiml"] = build_twiml(res["reply"], next_action)
            self._send_json(200, res)
            return

        if path == "/api/twilio/voice":
            call_sid = str(body.get("CallSid") or "").strip() or None
            caller = str(body.get("From") or "").strip()
            started = self.agent.start_session(session_id=call_sid, caller_phone=caller)
            twiml = build_twiml(
                started["reply"],
                f"/api/twilio/gather?session_id={urllib.parse.quote(started['session_id'])}",
            )
            self._send_text(200, twiml, content_type="application/xml; charset=utf-8")
            return

        if path == "/api/twilio/gather":
            session_id = (
                qs.get("session_id", [None])[0]
                or str(body.get("CallSid") or "").strip()
                or self.agent.start_session()["session_id"]
            )
            speech = str(body.get("SpeechResult") or body.get("transcript") or body.get("text") or "").strip()
            res = self.agent.process_turn(session_id, speech)
            next_action = (
                None
                if res["completed"]
                else f"/api/twilio/gather?session_id={urllib.parse.quote(session_id)}"
            )
            twiml = build_twiml(res["reply"], next_action)
            self._send_text(200, twiml, content_type="application/xml; charset=utf-8")
            return

        self._send_json(404, {"error": f"Unknown endpoint: {path}"})

    def do_PATCH(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        if path.startswith("/api/complaints/"):
            complaint_id = path.split("/api/complaints/", 1)[1].strip("/")
            body = self._read_body_dict()
            status = str(body.get("status") or "").strip()
            if not status:
                self._send_json(400, {"error": "Missing 'status' field."})
                return
            try:
                updated = self.store.update_status(complaint_id, status)
            except ValueError as exc:
                self._send_json(400, {"error": str(exc)})
                return
            if updated is None:
                self._send_json(404, {"error": f"Complaint '{complaint_id}' not found."})
                return
            self._send_json(200, {"complaint": updated})
            return

        self._send_json(404, {"error": f"Unknown endpoint: {path}"})


def create_server(host: str = "127.0.0.1", port: int = 8765, data_dir: Path | None = None) -> ThreadingHTTPServer:
    store = ComplaintStore(data_dir=data_dir)
    agent = HostelCareAgent(store=store)
    httpd = ThreadingHTTPServer((host, port), HostelCareHandler)
    httpd.store = store  # type: ignore[attr-defined]
    httpd.agent = agent  # type: ignore[attr-defined]
    return httpd


def main() -> None:
    host = os.environ.get("HOSTELCARE_HOST", "127.0.0.1")
    port = int(os.environ.get("HOSTELCARE_PORT", "8765"))
    httpd = create_server(host=host, port=port)
    print(f"HostelCare AI running at http://{host}:{port}", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()

