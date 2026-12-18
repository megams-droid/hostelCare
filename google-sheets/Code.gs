/**
 * HostelCare AI – Google Sheets Webhook Receiver (Apps Script)
 *
 * Setup:
 * 1. Create a Google Sheet (e.g., "HostelCare AI Complaints").
 * 2. Open Extensions -> Apps Script.
 * 3. Paste this code and save.
 * 4. Click Deploy -> New deployment -> Web app.
 *    - Execute as: Me
 *    - Who has access: Anyone
 * 5. Copy the Web App URL (https://script.google.com/macros/s/.../exec)
 *    and paste it into HostelCare AI -> "n8n & Google Sheets" -> Integration Settings.
 */

const SHEET_NAME = "HostelComplaints";
const HEADERS = [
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
  "Status"
];

function doPost(e) {
  try {
    const payload = JSON.parse(e.postData.contents || "{}");
    const ss = SpreadsheetApp.getActiveSpreadsheet();
    let sheet = ss.getSheetByName(SHEET_NAME);
    if (!sheet) {
      sheet = ss.insertSheet(SHEET_NAME);
    }
    if (sheet.getLastRow() === 0) {
      sheet.appendRow(HEADERS);
      sheet.getRange(1, 1, 1, HEADERS.length).setFontWeight("bold");
    }

    sheet.appendRow([
      payload.complaint_id || "",
      payload.timestamp || new Date().toISOString(),
      payload.student_name || "",
      payload.register_number || "",
      payload.hostel_block || "",
      payload.room_number || "",
      payload.category || "",
      payload.issue_description || "",
      payload.immediate_safety_concern ? "Yes" : "No",
      payload.priority || "Medium",
      payload.estimated_response_timeframe || "Within 12–24 hours",
      payload.status || "Open"
    ]);

    return ContentService
      .createTextOutput(JSON.stringify({ ok: true, complaint_id: payload.complaint_id }))
      .setMimeType(ContentService.MimeType.JSON);
  } catch (err) {
    return ContentService
      .createTextOutput(JSON.stringify({ ok: false, error: String(err) }))
      .setMimeType(ContentService.MimeType.JSON);
  }
}

function doGet() {
  return ContentService
    .createTextOutput(JSON.stringify({ status: "HostelCare AI Google Sheets Webhook Active" }))
    .setMimeType(ContentService.MimeType.JSON);
}

