# HostelCare AI – Smart Hostel Complaint Assistant

AI-powered voice assistant that handles hostel student complaint calls naturally, classifies across 9 hostel categories, assesses urgency and SLA timeframes, assigns a unique `HCxxxx` tracking ID, syncs to Google Sheets / n8n, and provides a Warden & Maintenance Dashboard.

## Quick Start

```bash
python3 -m app.server
```

Open: **http://127.0.0.1:8765**

## Features
- **Voice Call Studio**: Browser Speech-to-Text (`SpeechRecognition`) + Text-to-Speech (`speechSynthesis`) + text fallback + one-click **Run Sample Call (Mega)**.
- **9 Supported Categories**: Electrical problems, Water supply issues, Plumbing problems, Wi-Fi and internet issues, Room cleaning, Food and dining problems, Furniture damage, Security concerns, Other hostel-related issues.
- **Priority & SLA Timeframes**:
  - **Critical**: Within 15–30 minutes (Emergency Dispatch)
  - **High**: Within 2–4 hours
  - **Medium**: Within 12–24 hours
  - **Low**: Within 24–48 hours
- **Warden & Maintenance Dashboard**: Filterable register, status updates (`Open`, `In Progress`, `Resolved`), and CSV export for Google Sheets.
- **n8n & Twilio Integration**:
  - `n8n/hostelcare-n8n-workflow.json` — importable n8n workflow (Webhook -> Speech-to-Text -> Gemini 3.8 Flash AI Agent -> Complaint ID & SLA -> Google Sheets -> Webhook Response).
  - `POST /api/n8n/incoming-call` — direct n8n bridge endpoint.
  - `POST /api/twilio/voice` & `POST /api/twilio/gather` — real phone call TwiML endpoints.
  - `google-sheets/Code.gs` — zero-auth Google Apps Script Web App to append rows directly to any Google Sheet.

