"""Persistent storage, CSV export, and Google Sheets / n8n webhook sync for HostelCare AI."""

from __future__ import annotations

import csv
import io
import json
import os
import threading
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
COMPLAINTS_FILE = DATA_DIR / "complaints.json"
CSV_FILE = DATA_DIR / "complaints.csv"
CONFIG_FILE = DATA_DIR / "config.json"

CSV_HEADERS = [
    "Complaint ID",
    "Timestamp",
    "Student Name",
    "Register Number",
    "Hostel Block",
    "Room Number",
    "Category",
    "Issue Description",
    "Immediate Safety Concern",
    "Priority",
    "Estimated Response Timeframe",
    "Status",
    "Sheet Sync Status",
]

PRIORITY_TIMEFRAMES = {
    "Critical": "Within 15–30 minutes (Emergency Dispatch)",
    "High": "Within 2–4 hours",
    "Medium": "Within 12–24 hours",
    "Low": "Within 24–48 hours",
}


class ComplaintStore:
    """Thread-safe complaint repository with JSON/CSV persistence and webhook sync."""

    def __init__(self, data_dir: Path | None = None) -> None:
        self.data_dir = data_dir or DATA_DIR
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.complaints_file = self.data_dir / "complaints.json"
        self.csv_file = self.data_dir / "complaints.csv"
        self.config_file = self.data_dir / "config.json"
        self._lock = threading.Lock()
        self._ensure_files()

    def _ensure_files(self) -> None:
        if not self.complaints_file.exists():
            self.complaints_file.write_text("[]", encoding="utf-8")
        if not self.config_file.exists():
            default_cfg = {
                "n8n_webhook_url": os.environ.get("N8N_WEBHOOK_URL", ""),
                "google_sheets_webhook_url": os.environ.get("GOOGLE_SHEETS_WEBHOOK_URL", ""),
                "gemini_api_key": os.environ.get("GEMINI_API_KEY", ""),
            }
            self.config_file.write_text(json.dumps(default_cfg, indent=2), encoding="utf-8")
        self._rewrite_csv(self._read_all_unlocked())

    def _read_all_unlocked(self) -> list[dict[str, Any]]:
        try:
            raw = self.complaints_file.read_text(encoding="utf-8")
            data = json.loads(raw)
            return data if isinstance(data, list) else []
        except (OSError, json.JSONDecodeError):
            return []

    def _write_all_unlocked(self, items: list[dict[str, Any]]) -> None:
        self.complaints_file.write_text(json.dumps(items, indent=2), encoding="utf-8")
        self._rewrite_csv(items)

    def _rewrite_csv(self, items: list[dict[str, Any]]) -> None:
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(CSV_HEADERS)
        for item in items:
            writer.writerow([
                item.get("complaint_id", ""),
                item.get("timestamp", ""),
                item.get("student_name", ""),
                item.get("register_number", ""),
                item.get("hostel_block", ""),
                item.get("room_number", ""),
                item.get("category", ""),
                item.get("issue_description", ""),
                "Yes" if item.get("immediate_safety_concern") else "No",
                item.get("priority", ""),
                item.get("estimated_response_timeframe", ""),
                item.get("status", "Open"),
                item.get("sheet_sync_status", "Local Only"),
            ])
        self.csv_file.write_text(output.getvalue(), encoding="utf-8")

    def get_config(self, mask_secrets: bool = True) -> dict[str, Any]:
        with self._lock:
            try:
                cfg = json.loads(self.config_file.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                cfg = {}
        # Environment variables override empty file values
        n8n_url = cfg.get("n8n_webhook_url") or os.environ.get("N8N_WEBHOOK_URL", "")
        gs_url = cfg.get("google_sheets_webhook_url") or os.environ.get("GOOGLE_SHEETS_WEBHOOK_URL", "")
        gemini_key = cfg.get("gemini_api_key") or os.environ.get("GEMINI_API_KEY", "")
        if mask_secrets:
            masked_key = f"...{gemini_key[-4:]}" if len(gemini_key) >= 4 else ("configured" if gemini_key else "")
            return {
                "n8n_webhook_url": n8n_url,
                "google_sheets_webhook_url": gs_url,
                "gemini_api_key_configured": bool(gemini_key),
                "gemini_api_key_masked": masked_key,
            }
        return {
            "n8n_webhook_url": n8n_url,
            "google_sheets_webhook_url": gs_url,
            "gemini_api_key": gemini_key,
        }

    def update_config(self, updates: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            try:
                cfg = json.loads(self.config_file.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                cfg = {}
            for key in ("n8n_webhook_url", "google_sheets_webhook_url", "gemini_api_key"):
                if key in updates and updates[key] is not None:
                    cfg[key] = str(updates[key]).strip()
            self.config_file.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
        return self.get_config(mask_secrets=True)

    def next_complaint_id(self) -> str:
        with self._lock:
            items = self._read_all_unlocked()
            max_num = 1024
            for item in items:
                cid = str(item.get("complaint_id", ""))
                if cid.startswith("HC") and cid[2:].isdigit():
                    max_num = max(max_num, int(cid[2:]))
            return f"HC{max_num + 1}"

    def list_complaints(
        self,
        status: str | None = None,
        priority: str | None = None,
        category: str | None = None,
        block: str | None = None,
    ) -> list[dict[str, Any]]:
        with self._lock:
            items = self._read_all_unlocked()
        filtered = []
        for item in reversed(items):
            if status and item.get("status", "").lower() != status.lower():
                continue
            if priority and item.get("priority", "").lower() != priority.lower():
                continue
            if category and item.get("category", "").lower() != category.lower():
                continue
            if block and block.lower() not in item.get("hostel_block", "").lower():
                continue
            filtered.append(item)
        return filtered

    def create_complaint(self, payload: dict[str, Any]) -> dict[str, Any]:
        priority = payload.get("priority", "Medium")
        timeframe = payload.get("estimated_response_timeframe") or PRIORITY_TIMEFRAMES.get(
            priority, PRIORITY_TIMEFRAMES["Medium"]
        )
        with self._lock:
            items = self._read_all_unlocked()
            max_num = 1024
            for item in items:
                cid = str(item.get("complaint_id", ""))
                if cid.startswith("HC") and cid[2:].isdigit():
                    max_num = max(max_num, int(cid[2:]))
            complaint_id = payload.get("complaint_id") or f"HC{max_num + 1}"
            record = {
                "complaint_id": complaint_id,
                "timestamp": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
                "student_name": payload.get("student_name", "").strip(),
                "register_number": payload.get("register_number", "").strip().upper(),
                "hostel_block": payload.get("hostel_block", "").strip(),
                "room_number": payload.get("room_number", "").strip(),
                "category": payload.get("category", "Other hostel-related issues").strip(),
                "issue_description": payload.get("issue_description", "").strip(),
                "immediate_safety_concern": bool(payload.get("immediate_safety_concern", False)),
                "priority": priority,
                "estimated_response_timeframe": timeframe,
                "status": "Open",
                "sheet_sync_status": "Pending",
                "sync_details": "",
            }
            items.append(record)
            self._write_all_unlocked(items)

        # Attempt live sync to Google Sheets Apps Script / n8n Webhook outside the lock
        sync_status, sync_details = self._sync_external(record)
        with self._lock:
            items = self._read_all_unlocked()
            for item in items:
                if item.get("complaint_id") == complaint_id:
                    item["sheet_sync_status"] = sync_status
                    item["sync_details"] = sync_details
                    record = dict(item)
                    break
            self._write_all_unlocked(items)
        return record

    def update_status(self, complaint_id: str, status: str) -> dict[str, Any] | None:
        allowed = {"Open", "In Progress", "Resolved"}
        normalized = next((s for s in allowed if s.lower() == status.lower()), None)
        if not normalized:
            raise ValueError(f"Invalid status '{status}'. Must be one of {sorted(allowed)}.")
        with self._lock:
            items = self._read_all_unlocked()
            updated = None
            for item in items:
                if item.get("complaint_id") == complaint_id:
                    item["status"] = normalized
                    item["updated_at"] = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
                    updated = dict(item)
                    break
            if updated is not None:
                self._write_all_unlocked(items)
            return updated

    def export_csv_text(self) -> str:
        with self._lock:
            return self.csv_file.read_text(encoding="utf-8")

    def _sync_external(self, record: dict[str, Any]) -> tuple[str, str]:
        cfg = self.get_config(mask_secrets=False)
        targets = []
        if cfg.get("google_sheets_webhook_url"):
            targets.append(("Google Sheets", cfg["google_sheets_webhook_url"]))
        if cfg.get("n8n_webhook_url"):
            targets.append(("n8n", cfg["n8n_webhook_url"]))

        if not targets:
            return "Local Saved (Sheet Webhook Not Set)", "Configure Google Sheets Apps Script or n8n Webhook URL in Integrations to auto-append live rows."

        results = []
        all_ok = True
        body = json.dumps(record).encode("utf-8")
        for label, url in targets:
            req = urllib.request.Request(
                url,
                data=body,
                headers={"Content-Type": "application/json", "User-Agent": "HostelCare-AI/1.0"},
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=8) as resp:
                    code = resp.getcode()
                    results.append(f"{label}: HTTP {code}")
            except (urllib.error.URLError, TimeoutError, ValueError) as exc:
                all_ok = False
                results.append(f"{label} failed: {exc}")

        status = "Synced to Google Sheets" if all_ok else "Partial / Sync Error"
        return status, "; ".join(results)

