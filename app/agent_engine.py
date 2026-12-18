"""Conversational AI engine for HostelCare AI – Smart Hostel Complaint Assistant."""

from __future__ import annotations

import json
import re
import threading
import urllib.error
import urllib.request
import uuid
from typing import Any

from .storage import PRIORITY_TIMEFRAMES, ComplaintStore


CATEGORIES = [
    "Electrical problems",
    "Water supply issues",
    "Plumbing problems",
    "Wi-Fi and internet issues",
    "Room cleaning",
    "Food and dining problems",
    "Furniture damage",
    "Security concerns",
    "Other hostel-related issues",
]

CATEGORY_SHORT_LABELS = {
    "Electrical problems": "electrical",
    "Water supply issues": "water supply",
    "Plumbing problems": "plumbing",
    "Wi-Fi and internet issues": "Wi-Fi and internet",
    "Room cleaning": "room cleaning",
    "Food and dining problems": "food and dining",
    "Furniture damage": "furniture damage",
    "Security concerns": "security",
    "Other hostel-related issues": "hostel maintenance",
}

CATEGORY_KEYWORDS: list[tuple[str, tuple[str, ...]]] = [
    (
        "Security concerns",
        (
            "security",
            "theft",
            "stolen",
            "steal",
            "intruder",
            "stranger",
            "cctv",
            "camera",
            "guard",
            "harass",
            "unsafe",
            "break in",
            "break-in",
            "trespass",
            "main gate",
            "padlock broken",
        ),
    ),
    (
        "Electrical problems",
        (
            "electric",
            "electricity",
            "power",
            "fan",
            "light",
            "bulb",
            "tube",
            "tubelight",
            "switch",
            "socket",
            "plug",
            "ac ",
            "air conditioner",
            "geyser",
            "heater",
            "short circuit",
            "spark",
            "mcb",
            "trip",
            "voltage",
            "wiring",
            "shock",
            "blackout",
            "outage",
        ),
    ),
    (
        "Plumbing problems",
        (
            "plumbing",
            "plumber",
            "leak",
            "leaking",
            "pipe",
            "drain",
            "clog",
            "clogged",
            "blocked",
            "sink",
            "toilet",
            "flush",
            "commode",
            "tap leaking",
            "faucet",
            "shower",
            "sewage",
            "overflow",
            "washroom",
            "bathroom",
        ),
    ),
    (
        "Water supply issues",
        (
            "water supply",
            "no water",
            "water is not coming",
            "water not coming",
            "water shortage",
            "water cooler",
            "drinking water",
            "ro ",
            "purifier",
            "overhead tank",
            "tank empty",
            "dry tap",
            "hot water",
            "water pressure",
            "water",
        ),
    ),
    (
        "Wi-Fi and internet issues",
        (
            "wifi",
            "wi-fi",
            "internet",
            "network",
            "router",
            "broadband",
            "lan",
            "ethernet",
            "signal",
            "slow connection",
            "disconnecting",
            "no connection",
        ),
    ),
    (
        "Room cleaning",
        (
            "clean",
            "cleaning",
            "dirty",
            "dust",
            "sweep",
            "mop",
            "housekeeping",
            "garbage",
            "trash",
            "waste",
            "pest",
            "cockroach",
            "mosquito",
            "rat",
            "bedbug",
            "sanitation",
            "smell",
        ),
    ),
    (
        "Food and dining problems",
        (
            "food",
            "mess",
            "dining",
            "canteen",
            "meal",
            "breakfast",
            "lunch",
            "dinner",
            "tiffin",
            "stale",
            "undercooked",
            "quality",
            "hygiene",
            "menu",
            "plate",
        ),
    ),
    (
        "Furniture damage",
        (
            "furniture",
            "bed",
            "cot",
            "chair",
            "table",
            "desk",
            "cupboard",
            "wardrobe",
            "almirah",
            "locker",
            "door",
            "window",
            "hinge",
            "mattress",
            "shelf",
            "broken",
            "wood",
        ),
    ),
]

CRITICAL_KEYWORDS = (
    "fire",
    "smoke",
    "spark",
    "sparks",
    "sparking",
    "short circuit",
    "electric shock",
    "shock",
    "burning",
    "gas leak",
    "flood",
    "flooding",
    "burst pipe",
    "intruder",
    "break-in",
    "break in",
    "emergency",
    "danger",
    "dangerous",
    "immediate",
    "collapse",
    "falling",
)

HIGH_URGENCY_KEYWORDS = (
    "no water",
    "no power",
    "blackout",
    "outage",
    "security",
    "theft",
    "stolen",
    "lock broken",
    "broken lock",
    "leaking badly",
    "heavy leak",
    "overflow",
    "sewage",
    "clogged toilet",
    "urgent",
)

LOW_URGENCY_KEYWORDS = (
    "cleaning",
    "sweep",
    "mop",
    "dust",
    "chair",
    "table",
    "mattress",
    "paint",
    "minor",
    "routine",
)

GENERIC_ISSUE_PHRASES = {
    "i have a problem",
    "problem with the electricity in my room",
    "electricity problem",
    "electrical problem",
    "electrical issue",
    "water issue",
    "water problem",
    "plumbing issue",
    "wifi issue",
    "wi-fi issue",
    "cleaning issue",
    "food issue",
    "furniture issue",
    "security issue",
    "hostel issue",
    "complaint",
    "register a complaint",
}

GREETING_TEXT = "Hello! Welcome to HostelCare AI. How can I help you today?"

YES_WORDS = {"yes", "yeah", "yep", "yup", "correct", "right", "confirm", "confirmed", "sure", "ok", "okay", "proceed", "go ahead", "that's right", "thats right", "all good"}
NO_WORDS = {"no", "nope", "nah", "not really", "incorrect", "wrong", "change", "edit", "fix"}


def classify_category(text: str) -> str | None:
    lowered = f" {text.lower()} "
    for category, keywords in CATEGORY_KEYWORDS:
        for kw in keywords:
            if kw in lowered:
                return category
    return None


def is_generic_problem_statement(text: str) -> bool:
    cleaned = re.sub(r"[^a-z0-9\s-]", "", text.lower()).strip()
    if cleaned in GENERIC_ISSUE_PHRASES:
        return True
    # E.g. "I have a problem with the electricity in my room" -> has no specific appliance/symptom
    specific_nouns = (
        "fan", "light", "bulb", "tube", "switch", "socket", "ac", "geyser", "spark",
        "leak", "pipe", "tap", "toilet", "flush", "sink", "drain", "router", "speed",
        "disconnect", "bed", "chair", "table", "door", "window", "cupboard", "lock",
        "cockroach", "mosquito", "garbage", "stale", "cold", "stolen", "cctv", "guard",
        "not working", "broken", "tripping", "flickering", "clogged", "blocked", "slow",
    )
    if any(tok in cleaned for tok in specific_nouns):
        return False
    if re.search(r"\b(problem|issue|help|complaint)\b", cleaned) and len(cleaned.split()) <= 12:
        return True
    return False


def extract_register_number(text: str) -> str | None:
    # Matches patterns like 711525BCS092, 22BCE1045, REG2024001, CS21B014, or 8+ alphanumeric IDs containing digits
    explicit = re.search(
        r"(?:register\s*(?:no|number|num)?|reg\s*(?:no|number)?|roll\s*(?:no|number)?|id)\s*(?:is|:)?\s*([A-Za-z0-9-]{6,18})",
        text,
        re.IGNORECASE,
    )
    if explicit:
        candidate = explicit.group(1).strip().upper()
        if any(ch.isdigit() for ch in candidate):
            return candidate

    for token in re.findall(r"\b[A-Za-z0-9]{6,16}\b", text):
        has_digit = any(c.isdigit() for c in token)
        has_alpha = any(c.isalpha() for c in token)
        if has_digit and has_alpha and not re.match(r"^(?:block|room)\d+$", token, re.IGNORECASE):
            return token.upper()
        if token.isdigit() and len(token) >= 7:
            return token
    return None


def extract_block_and_room(text: str) -> tuple[str | None, str | None]:
    block = None
    room = None

    block_match = re.search(
        r"\b(?:block|hostel\s*block|wing|tower)\s*(?:(?:no|number)\s*)?(?:is\s*)?[-:]?\s*([A-Za-z0-9]{1,8})\b",
        text,
        re.IGNORECASE,
    )
    if not block_match:
        block_match = re.search(r"\b([A-Za-z])\s+block\b", text, re.IGNORECASE)
    if block_match:
        val = block_match.group(1).strip().upper()
        block = f"Block {val}"

    room_match = re.search(
        r"\b(?:room|rm)\s*(?:(?:no|number)\s*)?(?:is\s*)?[-:]?\s*([A-Za-z]?\d{1,5}[A-Za-z]?)\b",
        text,
        re.IGNORECASE,
    )
    if room_match:
        room = room_match.group(1).strip().upper()

    return block, room


def extract_name(text: str, expecting_name: bool = False) -> str | None:
    patterns = [
        r"(?:my name is|i am|i'm|this is|name is|call me)\s+([A-Za-z][A-Za-z\s.'-]{1,35})",
    ]
    for pat in patterns:
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            raw = m.group(1).strip()
            raw = re.split(r"\b(?:and|from|register|reg|block|room|my|i have)\b", raw, maxsplit=1, flags=re.IGNORECASE)[0]
            cleaned = re.sub(r"[^A-Za-z\s.'-]", "", raw).strip(" .,-")
            if cleaned and len(cleaned.split()) <= 4:
                return cleaned.title()

    if expecting_name:
        # Remove punctuation and check if user just replied with their name (e.g. "Mega." or "Mega Sree")
        stripped = re.sub(r"[^A-Za-z\s'-]", " ", text).strip(" .,-")
        words = [w for w in stripped.split() if w]
        stop = {"hi", "hello", "hey", "yes", "no", "ok", "okay", "block", "room", "register", "number"}
        if 1 <= len(words) <= 3 and not any(w.lower() in stop for w in words):
            return " ".join(words).title()
    return None


def parse_yes_no(text: str) -> bool | None:
    cleaned = re.sub(r"[^a-z\s']", "", text.lower()).strip()
    tokens = cleaned.split()
    if not cleaned:
        return None
    if cleaned in YES_WORDS or (tokens and tokens[0] in {"yes", "yeah", "yep", "yup", "correct", "confirm"}):
        return True
    if cleaned in NO_WORDS or (tokens and tokens[0] in {"no", "nope", "nah"}):
        return False
    if "no immediate" in cleaned or "not urgent" in cleaned or "not dangerous" in cleaned or "no safety" in cleaned:
        return False
    if "immediate" in cleaned or "safety concern" in cleaned or "urgent" in cleaned or "dangerous" in cleaned:
        return True
    return None


def compute_priority(
    category: str | None,
    issue_description: str | None,
    immediate_safety: bool | None,
) -> tuple[str, str]:
    text = f"{category or ''} {issue_description or ''}".lower()
    if immediate_safety is True or any(kw in text for kw in CRITICAL_KEYWORDS):
        priority = "Critical"
    elif category == "Security concerns" or any(kw in text for kw in HIGH_URGENCY_KEYWORDS):
        priority = "High"
    elif any(kw in text for kw in LOW_URGENCY_KEYWORDS):
        priority = "Low"
    else:
        priority = "Medium"
    return priority, PRIORITY_TIMEFRAMES[priority]


class HostelCareAgent:
    """Manages multi-turn voice call sessions for HostelCare AI."""

    def __init__(self, store: ComplaintStore) -> None:
        self.store = store
        self._sessions: dict[str, dict[str, Any]] = {}
        self._lock = threading.Lock()

    def start_session(self, session_id: str | None = None, caller_phone: str | None = None) -> dict[str, Any]:
        sid = session_id or uuid.uuid4().hex[:12]
        session = {
            "session_id": sid,
            "caller_phone": caller_phone or "",
            "stage": "awaiting_intent",
            "expected_field": None,
            "data": {
                "student_name": "",
                "register_number": "",
                "hostel_block": "",
                "room_number": "",
                "category": "",
                "issue_description": "",
                "immediate_safety_concern": None,
                "priority": "Medium",
                "estimated_response_timeframe": PRIORITY_TIMEFRAMES["Medium"],
            },
            "history": [{"role": "agent", "text": GREETING_TEXT}],
            "completed": False,
            "complaint": None,
        }
        with self._lock:
            self._sessions[sid] = session
        return {
            "session_id": sid,
            "reply": GREETING_TEXT,
            "stage": session["stage"],
            "collected": dict(session["data"]),
            "completed": False,
            "complaint": None,
        }

    def get_session(self, session_id: str) -> dict[str, Any] | None:
        with self._lock:
            sess = self._sessions.get(session_id)
            return json.loads(json.dumps(sess)) if sess else None

    def process_turn(self, session_id: str, user_text: str) -> dict[str, Any]:
        text = (user_text or "").strip()
        if not text:
            return {
                "session_id": session_id,
                "reply": "I didn't catch that. Could you please repeat?",
                "stage": "awaiting_input",
                "collected": {},
                "completed": False,
                "complaint": None,
            }

        with self._lock:
            session = self._sessions.get(session_id)
            if session is None:
                session = {
                    "session_id": session_id,
                    "caller_phone": "",
                    "stage": "awaiting_intent",
                    "expected_field": None,
                    "data": {
                        "student_name": "",
                        "register_number": "",
                        "hostel_block": "",
                        "room_number": "",
                        "category": "",
                        "issue_description": "",
                        "immediate_safety_concern": None,
                        "priority": "Medium",
                        "estimated_response_timeframe": PRIORITY_TIMEFRAMES["Medium"],
                    },
                    "history": [{"role": "agent", "text": GREETING_TEXT}],
                    "completed": False,
                    "complaint": None,
                }
                self._sessions[session_id] = session

            if session["completed"]:
                reply = (
                    f"Your complaint {session['complaint']['complaint_id']} is already registered. "
                    "You can start a new call if you'd like to report another issue."
                )
                return {
                    "session_id": session_id,
                    "reply": reply,
                    "stage": "completed",
                    "collected": dict(session["data"]),
                    "completed": True,
                    "complaint": session["complaint"],
                }

            session["history"].append({"role": "student", "text": text})
            data = session["data"]
            expected = session.get("expected_field")
            stage = session.get("stage")

            # Optional Gemini LLM extraction when API key is configured
            llm_extracted = self._optional_gemini_extract(text, data, expected)
            if llm_extracted:
                self._merge_extracted(data, llm_extracted)

            before_data = dict(data)
            # Deterministic NLP extraction (always runs as primary/reinforcement)
            self._deterministic_extract(text, data, expected, stage)

            # Recompute priority & SLA whenever fields update
            priority, timeframe = compute_priority(
                data.get("category"),
                data.get("issue_description"),
                data.get("immediate_safety_concern"),
            )
            data["priority"] = priority
            data["estimated_response_timeframe"] = timeframe

            # Handle confirmation stage
            if stage == "confirming":
                yn = parse_yes_no(text)
                # Confirm only if student said yes AND didn't simultaneously supply a field change
                if yn is True and data == before_data:
                    complaint_record = self.store.create_complaint(data)
                    session["completed"] = True
                    session["stage"] = "completed"
                    session["complaint"] = complaint_record
                    reply = (
                        f"Your complaint has been successfully registered. "
                        f"Your complaint ID is {complaint_record['complaint_id']}. "
                        f"Based on {complaint_record['priority']} priority, our estimated response timeframe is "
                        f"{complaint_record['estimated_response_timeframe']}. "
                        f"The hostel maintenance team will be notified. Thank you for contacting HostelCare AI!"
                    )
                    session["history"].append({"role": "agent", "text": reply})
                    return {
                        "session_id": session_id,
                        "reply": reply,
                        "stage": "completed",
                        "collected": dict(data),
                        "completed": True,
                        "complaint": complaint_record,
                    }

                # If student simply said No without providing a correction
                if yn is False and data == before_data:
                    session["stage"] = "editing"
                    session["expected_field"] = "correction"
                    reply = (
                        "No problem. What detail should I update — your name, register number, "
                        "hostel block and room number, issue description, or safety urgency?"
                    )
                    session["history"].append({"role": "agent", "text": reply})
                    return {
                        "session_id": session_id,
                        "reply": reply,
                        "stage": "editing",
                        "collected": dict(data),
                        "completed": False,
                        "complaint": None,
                    }

            # Determine next missing field and generate polite voice response
            reply, next_stage, next_expected = self._next_prompt(data, stage)
            session["stage"] = next_stage
            session["expected_field"] = next_expected
            session["history"].append({"role": "agent", "text": reply})

            return {
                "session_id": session_id,
                "reply": reply,
                "stage": next_stage,
                "collected": dict(data),
                "completed": False,
                "complaint": None,
            }

    def _deterministic_extract(
        self,
        text: str,
        data: dict[str, Any],
        expected: str | None,
        stage: str | None,
    ) -> None:
        # 1. Register number
        reg = extract_register_number(text)
        if reg:
            data["register_number"] = reg

        # 2. Block & room
        block, room = extract_block_and_room(text)
        if block:
            data["hostel_block"] = block
        if room:
            data["room_number"] = room

        # 3. Student name
        name = extract_name(text, expecting_name=(expected == "student_name"))
        if name:
            data["student_name"] = name

        # 4. Category classification
        cat = classify_category(text)
        if cat:
            data["category"] = cat

        # 5. Immediate safety concern
        if expected == "immediate_safety_concern":
            yn = parse_yes_no(text)
            if yn is not None:
                data["immediate_safety_concern"] = yn
        elif any(kw in text.lower() for kw in CRITICAL_KEYWORDS):
            data["immediate_safety_concern"] = True

        # 6. Issue description
        if expected == "issue_description":
            data["issue_description"] = text.strip().rstrip(".")
            if not data.get("category"):
                data["category"] = classify_category(text) or "Other hostel-related issues"
        elif stage in ("awaiting_intent", "editing") and not data.get("issue_description"):
            if not is_generic_problem_statement(text) and (
                cat is not None or len(text.split()) >= 4
            ):
                # Strip intro boilerplate if possible while keeping clarity
                data["issue_description"] = text.strip().rstrip(".")
                if not data.get("category"):
                    data["category"] = "Other hostel-related issues"

        # If in editing/confirming mode and user gave a short descriptive correction
        if stage in ("confirming", "editing") and not reg and not block and not room and not name:
            yn = parse_yes_no(text)
            if yn is None and len(text.split()) >= 3:
                data["issue_description"] = text.strip().rstrip(".")
                if cat:
                    data["category"] = cat

    def _next_prompt(self, data: dict[str, Any], prev_stage: str | None) -> tuple[str, str, str]:
        prefix = "I'm sorry about that. " if prev_stage == "awaiting_intent" else ""

        if not data.get("student_name"):
            return (f"{prefix}May I know your name?", "collecting", "student_name")

        has_reg = bool(data.get("register_number"))
        has_loc = bool(data.get("hostel_block") and data.get("room_number"))

        if not has_reg and not has_loc:
            return (
                "Thank you. Please provide your register number and hostel block and room number.",
                "collecting",
                "reg_and_room",
            )
        if not has_reg:
            return (
                "Thank you. Could you please provide your student register number?",
                "collecting",
                "register_number",
            )
        if not data.get("hostel_block") and not data.get("room_number"):
            return (
                "Thank you. Which hostel block and room number are you in?",
                "collecting",
                "block_and_room",
            )
        if not data.get("hostel_block"):
            return (
                f"Got it, Room {data['room_number']}. Which hostel block is that in?",
                "collecting",
                "hostel_block",
            )
        if not data.get("room_number"):
            return (
                f"Got it, {data['hostel_block']}. What is your room number?",
                "collecting",
                "room_number",
            )

        if not data.get("issue_description"):
            cat = data.get("category") or "Other hostel-related issues"
            short = CATEGORY_SHORT_LABELS.get(cat, "hostel")
            return (
                f"Could you briefly explain the {short} issue?",
                "collecting",
                "issue_description",
            )

        if not data.get("category"):
            data["category"] = classify_category(data["issue_description"]) or "Other hostel-related issues"

        if data.get("immediate_safety_concern") is None:
            cat = data["category"]
            short = CATEGORY_SHORT_LABELS.get(cat, "hostel")
            article = "an" if short[0].lower() in "aeiou" else "a"
            return (
                f"Understood. I'll register this as {article} {short} complaint. "
                "Is this issue creating an immediate safety concern?",
                "collecting",
                "immediate_safety_concern",
            )

        # All details collected -> Confirmation
        safety_note = "marked as an immediate safety concern" if data["immediate_safety_concern"] else "no immediate safety concern"
        summary = (
            f"Thank you. Let me confirm your details. "
            f"Name: {data['student_name']}, Register Number: {data['register_number']}, "
            f"Location: {data['hostel_block']}, Room {data['room_number']}. "
            f"Category: {data['category']}. "
            f"Issue: {data['issue_description']} ({safety_note}, {data['priority']} priority). "
            f"Is everything correct?"
        )
        return (summary, "confirming", "confirmation")

    def _merge_extracted(self, data: dict[str, Any], extracted: dict[str, Any]) -> None:
        for key in ("student_name", "register_number", "hostel_block", "room_number", "issue_description"):
            val = extracted.get(key)
            if isinstance(val, str) and val.strip():
                data[key] = val.strip()
        cat = extracted.get("category")
        if cat in CATEGORIES:
            data["category"] = cat
        safety = extracted.get("immediate_safety_concern")
        if isinstance(safety, bool):
            data["immediate_safety_concern"] = safety

    def _optional_gemini_extract(
        self,
        user_text: str,
        current_data: dict[str, Any],
        expected_field: str | None,
    ) -> dict[str, Any] | None:
        cfg = self.store.get_config(mask_secrets=False)
        api_key = cfg.get("gemini_api_key", "")
        if not api_key:
            return None

        system_prompt = (
            "You extract structured hostel complaint fields from a student's voice transcript. "
            f"Valid categories: {json.dumps(CATEGORIES)}. "
            "Return ONLY valid JSON with keys: student_name, register_number, hostel_block, "
            "room_number, category, issue_description, immediate_safety_concern (boolean or null). "
            "Leave unknown fields as null or empty string."
        )
        payload = {
            "model": "gemini-3.8-flash",
            "system_instruction": system_prompt,
            "input": (
                f"Expected field: {expected_field}\n"
                f"Current collected data: {json.dumps(current_data)}\n"
                f"Student said: {user_text}"
            ),
            "generation_config": {"temperature": 0.1},
        }
        req = urllib.request.Request(
            "https://generativelanguage.googleapis.com/v1beta/interactions",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "x-goog-api-key": api_key,
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=6) as resp:
                result = json.loads(resp.read().decode("utf-8"))
            outputs = result.get("outputs") or []
            text_out = ""
            for out in reversed(outputs):
                if isinstance(out, dict) and out.get("type") == "text":
                    text_out = out.get("text", "")
                    break
            match = re.search(r"\{.*\}", text_out, re.DOTALL)
            if match:
                return json.loads(match.group(0))
        except Exception:
            return None
        return None
