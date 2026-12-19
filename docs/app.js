// Optional: Paste a published Google Sheets CSV URL here if you prefer live Sheet reads
// instead of (or in addition to) data/certificates.json.
const GOOGLE_SHEET_CSV_URL = "";

const form = document.getElementById("verify-form");
const serialInput = document.getElementById("serial-input");
const statusBanner = document.getElementById("status-banner");
const resultCard = document.getElementById("result-card");
const copyLinkBtn = document.getElementById("copy-link-btn");

document.getElementById("year").textContent = new Date().getFullYear();

let cachedRecords = null;

function normalizeSerial(val) {
  return String(val || "").trim().toUpperCase();
}

function parseCsvLine(line) {
  const out = [];
  let cur = "";
  let inQuotes = false;
  for (let i = 0; i < line.length; i++) {
    const ch = line[i];
    if (ch === '"' && line[i + 1] === '"') {
      cur += '"';
      i++;
    } else if (ch === '"') {
      inQuotes = !inQuotes;
    } else if (ch === "," && !inQuotes) {
      out.push(cur.trim());
      cur = "";
    } else {
      cur += ch;
    }
  }
  out.push(cur.trim());
  return out;
}

async function loadFromCsv(url) {
  const res = await fetch(url, { cache: "no-store" });
  if (!res.ok) throw new Error("Failed to load Google Sheet CSV");
  const text = await res.text();
  const lines = text.split(/\r?\n/).filter((l) => l.trim());
  if (lines.length < 2) return [];
  const headers = parseCsvLine(lines[0]).map((h) => h.toLowerCase());
  const idx = (name) => headers.findIndex((h) => h.includes(name));
  return lines.slice(1).map((line) => {
    const cols = parseCsvLine(line);
    return {
      serial: cols[idx("serial")] || "",
      name: cols[idx("student")] || "",
      level: cols[idx("level")] || "",
      course: cols[idx("course name")] || cols[idx("course")] || "Arabic Grammar Course",
      grade: cols[idx("grade")] || "",
      issue_date: cols[idx("issue date")] || "",
      status: cols[idx("status")] || "Verified",
      pdf_url: cols[idx("pdf")] || "",
      teacher: idx("teacher") >= 0 ? cols[idx("teacher")] || "" : "",
    };
  });
}

async function loadRecords() {
  if (cachedRecords) return cachedRecords;
  if (GOOGLE_SHEET_CSV_URL) {
    try {
      cachedRecords = await loadFromCsv(GOOGLE_SHEET_CSV_URL);
      return cachedRecords;
    } catch (err) {
      console.warn("Falling back to local JSON:", err);
    }
  }
  const res = await fetch(`data/certificates.json?t=${Date.now()}`, { cache: "no-store" });
  if (!res.ok) throw new Error("Unable to load certificate registry.");
  const payload = await res.json();
  cachedRecords = Array.isArray(payload) ? payload : payload.certificates || [];
  return cachedRecords;
}

function showBanner(message, type) {
  statusBanner.textContent = message;
  statusBanner.className = `status-banner ${type}`;
  statusBanner.classList.remove("hidden");
}

function hideBanner() {
  statusBanner.classList.add("hidden");
}

function renderCertificate(record) {
  const ribbon = resultCard.querySelector(".verified-ribbon");
  const statusText = document.getElementById("result-status-text");
  const isRevoked = String(record.status || "").toLowerCase() === "revoked";

  ribbon.classList.toggle("revoked", isRevoked);
  statusText.textContent = isRevoked
    ? "CERTIFICATE REVOKED"
    : "AUTHENTIC & VERIFIED CERTIFICATE";

  document.getElementById("res-name").textContent = record.name || "—";
  document.getElementById("res-serial").textContent = record.serial || "—";
  document.getElementById("res-course").textContent = record.course || "Arabic Grammar Course";
  document.getElementById("res-grade").textContent = record.grade || "—";
  document.getElementById("res-date").textContent = record.issue_date || "—";
  const sigEl = document.getElementById("res-signatories");
  if (sigEl) {
    const teacherPart = record.teacher ? `, & ${record.teacher} (Teacher)` : "";
    sigEl.textContent = `Mohd Anas Azad (Founder), Gulnaz Fatima (Co-Founder)${teacherPart}`;
  }

  const levelEl = document.getElementById("res-level");
  const levelRaw = String(record.level || "Basic").trim();
  levelEl.textContent = `${levelRaw} Level`;
  levelEl.className = "level-pill";
  const l = levelRaw.toLowerCase();
  if (l.includes("adv")) levelEl.classList.add("level-advanced");
  else if (l.includes("int")) levelEl.classList.add("level-intermediate");
  else levelEl.classList.add("level-basic");

  const dlBtn = document.getElementById("download-btn");
  if (!isRevoked && record.pdf_url) {
    dlBtn.href = record.pdf_url;
    dlBtn.setAttribute("download", `${record.serial}.pdf`);
    dlBtn.classList.remove("hidden");
  } else {
    dlBtn.classList.add("hidden");
  }

  resultCard.classList.remove("hidden");
}

async function verifySerial(rawSerial) {
  const query = normalizeSerial(rawSerial);
  resultCard.classList.add("hidden");
  hideBanner();

  if (!query) {
    showBanner("Please enter a valid certificate serial number.", "error");
    return;
  }

  try {
    const records = await loadRecords();
    const match = records.find((r) => normalizeSerial(r.serial) === query);
    if (!match) {
      showBanner(
        `No authentic Arabic 360 certificate matches serial "${query}". Please verify the code printed on the certificate.`,
        "error"
      );
      return;
    }
    renderCertificate(match);
  } catch (err) {
    showBanner("Could not load the verification registry right now. Please try again shortly.", "error");
  }
}

form.addEventListener("submit", (e) => {
  e.preventDefault();
  const val = normalizeSerial(serialInput.value);
  const url = new URL(window.location.href);
  url.searchParams.set("id", val);
  window.history.replaceState({}, "", url);
  verifySerial(val);
});

copyLinkBtn.addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(window.location.href);
    copyLinkBtn.textContent = "Copied!";
    setTimeout(() => {
      copyLinkBtn.textContent = "Copy Verification Link";
    }, 1800);
  } catch {
    copyLinkBtn.textContent = "Copy failed";
  }
});

const params = new URLSearchParams(window.location.search);
const initialId = params.get("id") || params.get("serial");
if (initialId) {
  serialInput.value = normalizeSerial(initialId);
  verifySerial(initialId);
}

// Public directory rendering + live search/filter
const dirForm = document.getElementById("dir-form");
const dirSearch = document.getElementById("dir-search");
const dirLevel = document.getElementById("dir-level");
const dirTbody = document.getElementById("dir-tbody");
const dirCount = document.getElementById("dir-count");

function levelBadgeClass(levelRaw) {
  const l = String(levelRaw || "").toLowerCase();
  if (l.includes("adv")) return "level-advanced";
  if (l.includes("int")) return "level-intermediate";
  return "level-basic";
}

function renderDirectory(records) {
  if (!dirTbody) return;
  const q = String(dirSearch ? dirSearch.value : "").trim().toLowerCase();
  const lvl = dirLevel ? dirLevel.value : "all";

  const filtered = records.filter((r) => {
    if (String(r.status || "").toLowerCase() === "revoked") return false;
    if (lvl !== "all" && String(r.level || "").toLowerCase() !== lvl.toLowerCase()) {
      return false;
    }
    if (!q) return true;
    return (
      String(r.name || "").toLowerCase().includes(q) ||
      String(r.serial || "").toLowerCase().includes(q) ||
      String(r.grade || "").toLowerCase().includes(q)
    );
  });

  if (dirCount) {
    dirCount.textContent = `${filtered.length} Certificate${filtered.length === 1 ? "" : "s"}`;
  }

  if (!filtered.length) {
    dirTbody.innerHTML = '<tr><td colspan="6" class="dir-empty">No matching certificates found.</td></tr>';
    return;
  }

  dirTbody.innerHTML = "";
  filtered.forEach((rec, i) => {
    const tr = document.createElement("tr");

    const tdIdx = document.createElement("td");
    tdIdx.textContent = String(i + 1);

    const tdName = document.createElement("td");
    tdName.style.fontWeight = "600";
    tdName.textContent = rec.name || "—";

    const tdLevel = document.createElement("td");
    const pill = document.createElement("span");
    pill.className = `level-pill ${levelBadgeClass(rec.level)}`;
    pill.textContent = `${rec.level || "Basic"}`;
    tdLevel.appendChild(pill);

    const tdGrade = document.createElement("td");
    tdGrade.style.fontWeight = "700";
    tdGrade.style.color = "var(--amber-600)";
    tdGrade.textContent = rec.grade || "—";

    const tdSerial = document.createElement("td");
    tdSerial.className = "mono";
    tdSerial.textContent = rec.serial || "—";

    const tdActions = document.createElement("td");
    const actions = document.createElement("div");
    actions.className = "dir-actions";

    const verifyLink = document.createElement("a");
    verifyLink.className = "btn-mini verify";
    verifyLink.href = `?id=${encodeURIComponent(rec.serial || "")}`;
    verifyLink.textContent = "Verify";
    verifyLink.addEventListener("click", (e) => {
      e.preventDefault();
      const s = normalizeSerial(rec.serial);
      serialInput.value = s;
      const url = new URL(window.location.href);
      url.searchParams.set("id", s);
      window.history.replaceState({}, "", url);
      verifySerial(s);
      window.scrollTo({ top: 0, behavior: "smooth" });
    });

    actions.appendChild(verifyLink);

    if (rec.pdf_url) {
      const pdfLink = document.createElement("a");
      pdfLink.className = "btn-mini pdf";
      pdfLink.href = rec.pdf_url;
      pdfLink.setAttribute("download", `${rec.serial}.pdf`);
      pdfLink.textContent = "Download PDF";
      actions.appendChild(pdfLink);
    }

    tdActions.appendChild(actions);
    tr.append(tdIdx, tdName, tdLevel, tdGrade, tdSerial, tdActions);
    dirTbody.appendChild(tr);
  });
}

(async function initDirectory() {
  try {
    const records = await loadRecords();
    const refresh = () => renderDirectory(records);
    refresh();
    if (dirForm) {
      dirForm.addEventListener("submit", (e) => {
        e.preventDefault();
        refresh();
      });
    }
    if (dirSearch) {
      dirSearch.addEventListener("input", refresh);
      dirSearch.addEventListener("keyup", refresh);
      dirSearch.addEventListener("search", refresh);
    }
    if (dirLevel) dirLevel.addEventListener("change", refresh);
  } catch {
    if (dirTbody) {
      dirTbody.innerHTML = '<tr><td colspan="6" class="dir-empty">Could not load certificate directory.</td></tr>';
    }
  }
})();
