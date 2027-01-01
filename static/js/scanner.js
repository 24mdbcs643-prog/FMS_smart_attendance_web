// Browser Camera QR Scanner + Manual Roll Number Attendance Marking
let html5QrCode = null;
let scannerRunning = false;
let lastCode = "";
let lastScanAt = 0;

function showScanResult(type, title, detail) {
  const box = document.getElementById("scan-result");
  if (!box) return;
  box.className = "scan-result show alert alert-" + type;
  box.innerHTML = `<div>${title}</div>` + (detail ? `<div style="font-weight:400;margin-top:4px;font-size:0.86rem;">${detail}</div>` : "");
}

function prependRecentRow(data) {
  const tbody = document.getElementById("recent-scans-body");
  if (!tbody || !data.student) return;
  const emptyRow = document.getElementById("no-scans-row");
  if (emptyRow) emptyRow.remove();

  const tr = document.createElement("tr");
  tr.innerHTML = `
    <td>${escapeHtml(data.student.roll_number)}</td>
    <td><strong>${escapeHtml(data.student.full_name)}</strong></td>
    <td>${escapeHtml(data.student.class_name)} (${escapeHtml(data.student.section)})</td>
    <td><span class="badge badge-${escapeHtml(data.status)}">${escapeHtml(data.status)}</span></td>
    <td>${escapeHtml(data.time || "")}</td>
    <td>${escapeHtml(data.sms_status || "-")}</td>
  `;
  tbody.prepend(tr);
}

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

async function submitAttendance(code, method) {
  const trimmed = (code || "").trim();
  if (!trimmed) {
    showScanResult("warning", "Please enter a roll number or scan a QR code.");
    return;
  }

  try {
    const resp = await fetch("/attendance/api/mark", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-Requested-With": "XMLHttpRequest",
      },
      body: JSON.stringify({ code: trimmed, method }),
    });
    const data = await resp.json();

    if (data.status === "present") {
      showScanResult(
        "success",
        `✔ ${data.message}`,
        `${data.student.class_name} (${data.student.section}) • SMS: ${data.sms_status || "queued"}`
      );
      prependRecentRow(data);
    } else if (data.status === "late") {
      showScanResult(
        "warning",
        `⏰ ${data.message}`,
        `${data.student.class_name} (${data.student.section}) • SMS: ${data.sms_status || "queued"}`
      );
      prependRecentRow(data);
    } else if (data.status === "already_marked") {
      showScanResult("info", `ℹ ${data.message}`, "One student can only be marked once per day.");
    } else {
      showScanResult("danger", `✖ ${data.message || data.error || "Could not mark attendance."}`);
    }
  } catch (err) {
    showScanResult("danger", "Network error while marking attendance.", err.message);
  }
}

async function startScanner() {
  if (scannerRunning) return;
  if (typeof Html5Qrcode === "undefined") {
    showScanResult("danger", "QR scanner library failed to load. Check internet connection or use manual roll number input.");
    return;
  }
  const startBtn = document.getElementById("btn-start-scan");
  const stopBtn = document.getElementById("btn-stop-scan");

  html5QrCode = new Html5Qrcode("qr-reader");
  try {
    await html5QrCode.start(
      { facingMode: "environment" },
      { fps: 10, qrbox: { width: 230, height: 230 } },
      (decodedText) => {
        const now = Date.now();
        // Cooldown to avoid duplicate rapid scans of the same card
        if (decodedText === lastCode && now - lastScanAt < 4000) return;
        lastCode = decodedText;
        lastScanAt = now;
        submitAttendance(decodedText, "qr");
      },
      () => {}
    );
    scannerRunning = true;
    if (startBtn) startBtn.style.display = "none";
    if (stopBtn) stopBtn.style.display = "inline-flex";
  } catch (err) {
    showScanResult(
      "danger",
      "Could not start phone camera.",
      "Camera access requires HTTPS (or localhost) and camera permission in the browser."
    );
  }
}

async function stopScanner() {
  if (!html5QrCode || !scannerRunning) return;
  try {
    await html5QrCode.stop();
    await html5QrCode.clear();
  } catch (_) {}
  scannerRunning = false;
  const startBtn = document.getElementById("btn-start-scan");
  const stopBtn = document.getElementById("btn-stop-scan");
  if (startBtn) startBtn.style.display = "inline-flex";
  if (stopBtn) stopBtn.style.display = "none";
}

document.addEventListener("DOMContentLoaded", () => {
  const form = document.getElementById("manual-mark-form");
  const input = document.getElementById("manual-code");
  if (form && input) {
    form.addEventListener("submit", (e) => {
      e.preventDefault();
      submitAttendance(input.value, "manual");
      input.value = "";
      input.focus();
    });
  }
});
