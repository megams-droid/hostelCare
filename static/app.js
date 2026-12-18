const CATEGORIES = [
  "Electrical problems",
  "Water supply issues",
  "Plumbing problems",
  "Wi-Fi and internet issues",
  "Room cleaning",
  "Food and dining problems",
  "Furniture damage",
  "Security concerns",
  "Other hostel-related issues",
];

const DEMO_SCRIPT = [
  "I have a problem with the electricity in my room.",
  "Mega.",
  "Register number 711525BCS092, Block B, Room 204.",
  "The fan is not working.",
  "No.",
  "Yes.",
];

const state = {
  sessionId: null,
  activeCall: false,
  demoRunning: false,
  recognition: null,
  listening: false,
};

const el = (id) => document.getElementById(id);

function initTabs() {
  document.querySelectorAll(".tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".tab").forEach((b) => b.classList.remove("active"));
      document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
      btn.classList.add("active");
      el(`tab-${btn.dataset.tab}`).classList.add("active");
      if (btn.dataset.tab === "dashboard") loadComplaints();
      if (btn.dataset.tab === "automation") loadConfig();
    });
  });
}

function initCategories() {
  const chips = el("category-chips");
  const filterCat = el("filter-category");
  CATEGORIES.forEach((cat) => {
    const span = document.createElement("span");
    span.className = "cat-chip";
    span.textContent = cat;
    span.dataset.cat = cat;
    chips.appendChild(span);

    const opt = document.createElement("option");
    opt.value = cat;
    opt.textContent = cat;
    filterCat.appendChild(opt);
  });
}

function setOrbState(mode, caption) {
  const orb = el("call-btn");
  orb.className = `orb-btn ${mode}`;
  el("orb-caption").textContent = caption;
}

function appendMessage(role, text) {
  const box = el("transcript-box");
  const empty = box.querySelector(".empty-state");
  if (empty) empty.remove();

  const div = document.createElement("div");
  div.className = `msg ${role}`;
  const who = document.createElement("span");
  who.className = "who";
  who.textContent = role === "agent" ? "HostelCare AI" : "Student";
  const body = document.createElement("div");
  body.textContent = text;
  div.appendChild(who);
  div.appendChild(body);
  box.appendChild(div);
  box.scrollTop = box.scrollHeight;
}

function updateTicketPreview(collected = {}, complaint = null) {
  const setVal = (id, val, placeholder = "Waiting…") => {
    const node = el(id);
    if (val) {
      node.textContent = val;
      node.classList.remove("empty-val");
    } else {
      node.textContent = placeholder;
      node.classList.add("empty-val");
    }
  };

  setVal("f-name", collected.student_name);
  setVal("f-reg", collected.register_number);
  const loc = [collected.hostel_block, collected.room_number ? `Room ${collected.room_number}` : ""]
    .filter(Boolean)
    .join(", ");
  setVal("f-loc", loc);
  setVal("f-cat", collected.category);
  setVal("f-issue", collected.issue_description);

  if (collected.immediate_safety_concern === true) {
    setVal("f-safety", "Yes — Immediate safety concern");
  } else if (collected.immediate_safety_concern === false) {
    setVal("f-safety", "No");
  } else {
    setVal("f-safety", "");
  }

  const slaText = `${collected.priority || "Medium"} (${collected.estimated_response_timeframe || "Within 12–24 hours"})`;
  setVal("f-sla", slaText);

  document.querySelectorAll(".cat-chip").forEach((c) => {
    c.classList.toggle("matched", c.dataset.cat === collected.category);
  });

  const badge = el("ticket-id-badge");
  if (complaint && complaint.complaint_id) {
    badge.textContent = complaint.complaint_id;
    badge.className = `badge ${(complaint.priority || "medium").toLowerCase()}`;
    setVal("f-sync", complaint.sheet_sync_status || "Saved");
  } else {
    badge.textContent = "Pending ID";
    badge.className = "badge neutral";
    setVal("f-sync", "On confirmation");
  }
}

function speakText(text, onDone) {
  if (!el("tts-toggle").checked || !("speechSynthesis" in window)) {
    if (onDone) onDone();
    return;
  }
  window.speechSynthesis.cancel();
  const utter = new SpeechSynthesisUtterance(text);
  utter.lang = "en-IN";
  utter.rate = 1.02;
  setOrbState("speaking", "HostelCare AI is speaking…");
  utter.onend = () => {
    if (onDone) onDone();
  };
  utter.onerror = () => {
    if (onDone) onDone();
  };
  window.speechSynthesis.speak(utter);
}

function setupSpeechRecognition() {
  const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SpeechRec) return null;
  const rec = new SpeechRec();
  rec.lang = "en-IN";
  rec.interimResults = false;
  rec.maxAlternatives = 1;

  rec.onstart = () => {
    state.listening = true;
    setOrbState("listening", "Listening… speak now");
  };
  rec.onresult = (event) => {
    const transcript = event.results[0][0].transcript;
    state.listening = false;
    sendStudentTurn(transcript);
  };
  rec.onerror = () => {
    state.listening = false;
    if (state.activeCall) setOrbState("idle", "Click 'Speak Now' or type below");
  };
  rec.onend = () => {
    state.listening = false;
    if (state.activeCall && !window.speechSynthesis?.speaking) {
      setOrbState("idle", "Ready for your response");
    }
  };
  return rec;
}

function startListeningIfSupported() {
  if (!state.activeCall || state.demoRunning) return;
  if (!state.recognition) state.recognition = setupSpeechRecognition();
  if (!state.recognition) {
    setOrbState("idle", "Mic STT unsupported in this browser — type below");
    return;
  }
  try {
    state.recognition.start();
  } catch {
    // Ignore already-started errors
  }
}

async function startCall() {
  const res = await fetch("/api/call/start", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({}),
  });
  const data = await res.json();
  state.sessionId = data.session_id;
  state.activeCall = true;
  el("transcript-box").innerHTML = "";
  el("text-turn-input").disabled = false;
  el("text-send-btn").disabled = false;
  el("end-call-btn").disabled = false;
  el("mic-ptt-btn").disabled = false;
  el("call-status-text").textContent = `Active session: ${data.session_id}`;
  updateTicketPreview(data.collected, null);
  appendMessage("agent", data.reply);

  speakText(data.reply, () => {
    if (state.activeCall && el("handsfree-toggle").checked && !state.demoRunning) {
      startListeningIfSupported();
    } else if (state.activeCall) {
      setOrbState("idle", "Click 'Speak Now' or type below");
    }
  });
}

function endCall(statusText = "Call ended") {
  state.activeCall = false;
  state.demoRunning = false;
  if (state.recognition && state.listening) {
    try { state.recognition.stop(); } catch {}
  }
  if ("speechSynthesis" in window) window.speechSynthesis.cancel();
  el("text-turn-input").disabled = true;
  el("text-send-btn").disabled = true;
  el("end-call-btn").disabled = true;
  el("mic-ptt-btn").disabled = true;
  el("call-status-text").textContent = statusText;
  setOrbState("idle", "Click to Start Call");
}

async function sendStudentTurn(text) {
  const clean = (text || "").trim();
  if (!clean || !state.sessionId) return;
  appendMessage("student", clean);
  setOrbState("idle", "Processing…");

  const res = await fetch("/api/call/message", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ session_id: state.sessionId, text: clean }),
  });
  const data = await res.json();
  updateTicketPreview(data.collected, data.complaint);
  appendMessage("agent", data.reply);

  if (data.completed) {
    loadComplaints();
    speakText(data.reply, () => {
      endCall(`Registered ${data.complaint?.complaint_id || ""}`);
    });
    return;
  }

  speakText(data.reply, () => {
    if (state.activeCall && el("handsfree-toggle").checked && !state.demoRunning) {
      startListeningIfSupported();
    } else if (state.activeCall) {
      setOrbState("idle", "Click 'Speak Now' or type below");
    }
  });
}

async function runDemoConversation() {
  if (state.demoRunning) return;
  state.demoRunning = true;
  await startCall();
  for (const line of DEMO_SCRIPT) {
    if (!state.demoRunning || !state.activeCall) break;
    await new Promise((r) => setTimeout(r, 900));
    if (!state.demoRunning) break;
    await sendStudentTurn(line);
  }
  state.demoRunning = false;
}

async function loadComplaints() {
  const params = new URLSearchParams();
  const s = el("filter-status").value;
  const p = el("filter-priority").value;
  const c = el("filter-category").value;
  if (s) params.set("status", s);
  if (p) params.set("priority", p);
  if (c) params.set("category", c);

  const res = await fetch(`/api/complaints?${params.toString()}`);
  const data = await res.json();
  const items = data.complaints || [];

  // KPI counts from unfiltered endpoint
  const allRes = await fetch("/api/complaints");
  const allItems = (await allRes.json()).complaints || [];
  const openCount = allItems.filter((x) => x.status !== "Resolved").length;
  const urgentCount = allItems.filter((x) => x.priority === "Critical" || x.priority === "High").length;
  const resolvedCount = allItems.filter((x) => x.status === "Resolved").length;

  el("kpi-total").textContent = allItems.length;
  el("kpi-open").textContent = openCount;
  el("kpi-urgent").textContent = urgentCount;
  el("kpi-resolved").textContent = resolvedCount;
  el("badge-open").textContent = openCount;

  const tbody = el("complaints-tbody");
  if (!items.length) {
    tbody.innerHTML = '<tr><td colspan="8" class="empty-cell">No matching complaints found.</td></tr>';
    return;
  }

  tbody.innerHTML = "";
  items.forEach((item) => {
    const tr = document.createElement("tr");
    const prioClass = (item.priority || "medium").toLowerCase();
    tr.innerHTML = `
      <td><strong>${escapeHtml(item.complaint_id)}</strong><br><small class="muted">${escapeHtml(item.timestamp || "")}</small></td>
      <td>${escapeHtml(item.student_name)}<br><small class="muted">${escapeHtml(item.register_number)}</small></td>
      <td>${escapeHtml(item.hostel_block)}<br><small class="muted">Room ${escapeHtml(item.room_number)}</small></td>
      <td>${escapeHtml(item.category)}</td>
      <td>${escapeHtml(item.issue_description)}</td>
      <td><span class="badge ${prioClass}">${escapeHtml(item.priority)}</span><br><small class="muted">${escapeHtml(item.estimated_response_timeframe)}</small></td>
      <td><small>${escapeHtml(item.sheet_sync_status || "Local")}</small></td>
      <td></td>
    `;
    const select = document.createElement("select");
    select.className = "status-select";
    ["Open", "In Progress", "Resolved"].forEach((st) => {
      const opt = document.createElement("option");
      opt.value = st;
      opt.textContent = st;
      opt.selected = item.status === st;
      select.appendChild(opt);
    });
    select.addEventListener("change", async () => {
      await fetch(`/api/complaints/${encodeURIComponent(item.complaint_id)}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status: select.value }),
      });
      loadComplaints();
    });
    tr.lastElementChild.appendChild(select);
    tbody.appendChild(tr);
  });
}

function escapeHtml(str) {
  return String(str || "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function renderLiveUrls() {
  const origin = window.location.origin;
  el("live-url-label").textContent = origin;
  const endpoints = [
    ["Voice Agent Web App URL", `${origin}/`],
    ["n8n Incoming Voice Call Webhook", `${origin}/api/n8n/incoming-call`],
    ["Twilio Voice TwiML Webhook", `${origin}/api/twilio/voice`],
    ["Google Sheets Live CSV Feed", `${origin}/api/complaints/export.csv`],
  ];
  const list = el("url-list");
  list.innerHTML = "";
  endpoints.forEach(([label, url]) => {
    const row = document.createElement("div");
    row.className = "url-item";
    row.innerHTML = `<div><strong>${label}</strong><br><code>${escapeHtml(url)}</code></div>`;
    const copyBtn = document.createElement("button");
    copyBtn.className = "btn secondary";
    copyBtn.type = "button";
    copyBtn.textContent = "Copy URL";
    copyBtn.addEventListener("click", async () => {
      await navigator.clipboard.writeText(url);
      copyBtn.textContent = "Copied!";
      setTimeout(() => (copyBtn.textContent = "Copy URL"), 1400);
    });
    row.appendChild(copyBtn);
    list.appendChild(row);
  });
}

async function loadConfig() {
  const res = await fetch("/api/config");
  const cfg = await res.json();
  el("cfg-gs-url").value = cfg.google_sheets_webhook_url || "";
  el("cfg-n8n-url").value = cfg.n8n_webhook_url || "";
  el("cfg-gemini-status").textContent = cfg.gemini_api_key_configured
    ? `Gemini API key configured (${cfg.gemini_api_key_masked})`
    : "Using built-in zero-dependency NLU (no API key needed)";
}

function initEvents() {
  el("call-btn").addEventListener("click", () => {
    if (!state.activeCall) {
      startCall();
    } else {
      startListeningIfSupported();
    }
  });
  el("mic-ptt-btn").addEventListener("click", startListeningIfSupported);
  el("demo-btn").addEventListener("click", runDemoConversation);
  el("end-call-btn").addEventListener("click", () => endCall("Call ended by user"));

  el("text-turn-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const input = el("text-turn-input");
    const val = input.value.trim();
    if (!val) return;
    input.value = "";
    sendStudentTurn(val);
  });

  ["filter-status", "filter-priority", "filter-category"].forEach((id) => {
    el(id).addEventListener("change", loadComplaints);
  });

  el("config-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const payload = {
      google_sheets_webhook_url: el("cfg-gs-url").value.trim(),
      n8n_webhook_url: el("cfg-n8n-url").value.trim(),
    };
    const keyVal = el("cfg-gemini-key").value.trim();
    if (keyVal) payload.gemini_api_key = keyVal;

    const res = await fetch("/api/config", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (res.ok) {
      el("cfg-gemini-key").value = "";
      el("cfg-save-msg").textContent = "Saved! Future complaints will sync automatically.";
      loadConfig();
    }
  });
}

document.addEventListener("DOMContentLoaded", () => {
  initTabs();
  initCategories();
  initEvents();
  renderLiveUrls();
  loadComplaints();
});

