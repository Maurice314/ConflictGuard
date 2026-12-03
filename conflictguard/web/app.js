"use strict";
/* Conflict Guard UI. No inline handlers (blocked by the CSP); every button
   carries data-act and is handled by one delegated click listener. All text
   from the system is escaped with esc() before it reaches the page. */

// ---------------------------------------------------------------- basics
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const plural = (n, word, many) => `${n} ${n === 1 ? word : (many || word + "s")}`;
const fmtDate = (iso) => iso ? new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" }) : "";
const fmtDateTime = (iso) => iso ? new Date(iso).toLocaleString(undefined, { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" }) : "";
const REPO_URL = "https://github.com/Maurice314/ConflictGuard";

(function takeToken() {
  const m = location.hash.match(/token=([\w-]+)/);
  if (m) { sessionStorage.setItem("cg-token", m[1]); history.replaceState(null, "", location.pathname); }
})();

async function api(path, body) {
  const r = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-CG-Token": sessionStorage.getItem("cg-token") || "" },
    body: JSON.stringify(body || {}),
  });
  let data = {};
  try { data = await r.json(); } catch (e) { /* empty */ }
  if (!r.ok) throw new Error(data.error || `Request failed (${r.status})`);
  return data;
}
function toast(msg) { const t = $("toast"); t.textContent = msg; t.hidden = false; clearTimeout(t._h); t._h = setTimeout(() => (t.hidden = true), 4200); }
setInterval(() => api("/api/ping").catch(() => {}), 4000);
window.addEventListener("pagehide", () => {
  const blob = new Blob([JSON.stringify({ token: sessionStorage.getItem("cg-token") || "" })], { type: "application/json" });
  navigator.sendBeacon("/api/bye", blob);
});

// ---------------------------------------------------------------- state
const S = {
  page: "dashboard", scan: null, scanning: false, scanError: null, filter: "all", history: [],
  rgb: { connected: false, connecting: false, devices: [], color: "#ffffff", profiles: { profiles: [] }, error: null, results: {} },
  community: null, share: null, eye: null, modal: null,
};

// ---------------------------------------------------------------- icons
const I = {
  bolt: '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" aria-hidden="true"><path d="M13 2 L5 14 H12 L11 22 L19 10 H12 Z"/></svg>',
  check: '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" aria-hidden="true"><path d="M5 12 L10 17 L19 7"/></svg>',
  pulse: '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" aria-hidden="true"><path d="M3 12 H7 L10 4 L14 20 L17 12 H21"/></svg>',
  chip: '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><rect x="6" y="6" width="12" height="12" rx="2"/><path d="M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4"/></svg>',
  light: '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><circle cx="9" cy="9" r="5"/><circle cx="15" cy="9" r="5"/><circle cx="12" cy="15" r="5"/></svg>',
  ext: '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" aria-hidden="true"><path d="M14 4h6v6M20 4 11 13M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/></svg>',
};

// ---------------------------------------------------------------- navigation
function show(page) {
  S.page = page;
  document.querySelectorAll(".nav").forEach((b) => b.setAttribute("aria-current", b.dataset.page === page ? "page" : "false"));
  ["dashboard", "conflicts", "crashes", "rgb", "community"].forEach((p) => ($("page-" + p).hidden = p !== page));
  if (page === "rgb" && !S.rgb.connected && !S.rgb.connecting && !S.rgb.error) connectRGB();
  if (page === "community" && !S.community) loadCommunity();
  render();
  $("main").focus({ preventScroll: true });
  window.scrollTo(0, 0);
}

function render() {
  const fn = { dashboard: renderDashboard, conflicts: renderConflicts, crashes: renderCrashes, rgb: renderRGB, community: renderCommunity }[S.page];
  $("page-" + S.page).innerHTML = fn();
  const active = S.scan ? S.scan.findings.filter((f) => f.state === "active").length : 0;
  $("navConflictCount").hidden = !active;
  $("navConflictCount").textContent = active;
  renderModal();
}

function head(title, text, actions = "") {
  return `<div class="page-head"><div><h1>${esc(title)}</h1><p>${text}</p></div><div class="row">${actions}</div></div>`;
}
function scanButton(cls = "btn-line") {
  return `<button class="btn ${cls}" data-act="scan" ${S.scanning ? "disabled" : ""}>${S.scanning ? "Checking..." : "Check again"}</button>`;
}
function loadingCard(text) {
  return `<div class="card"><div class="row"><div class="skeleton" style="width:44px;height:44px"></div><div class="stack" style="flex:1;gap:8px"><div class="skeleton" style="height:16px;width:40%"></div><div class="skeleton" style="height:14px;width:70%"></div></div></div><p class="muted small">${esc(text)}</p></div>`;
}

// ---------------------------------------------------------------- scanning
async function runScan() {
  if (S.scanning) return;
  S.scanning = true; S.scanError = null; render();
  try {
    S.scan = await api("/api/scan");
    S.history = (await api("/api/actions/history")).history;
  } catch (e) { S.scanError = e.message; }
  S.scanning = false; render();
}

// ================================================================ DASHBOARD
function renderDashboard() {
  if (!S.scan) {
    return head("Dashboard", "Your PC at a glance.") + (S.scanError
      ? `<div class="note bad"><b>The check didn't finish.</b> ${esc(S.scanError)}</div>${scanButton("btn-primary")}`
      : `<div class="hero"><div class="txt"><span class="eyebrow">Checking your PC</span><h1>One moment...</h1><p>Reading running programs, installed software, drivers, hardware details and Windows' crash records. Nothing leaves this PC.</p></div><div class="ring"><svg width="196" height="196" viewBox="0 0 196 196" aria-hidden="true"><circle cx="98" cy="98" r="82" fill="none" stroke="rgba(255,255,255,.1)" stroke-width="14"/></svg><div class="num"><span class="spinner"></span></div></div></div>
         <div class="grid">${loadingCard("Looking for conflicts")}${loadingCard("Reading crash history")}${loadingCard("Collecting hardware details")}</div>`);
  }
  const s = S.scan, h = s.health, active = s.findings.filter((f) => f.state === "active");
  const score = h.score;
  const dash = score === null ? 0 : Math.round(score / 100 * 515);
  const hour = new Date().getHours();
  const greet = hour < 12 ? "Good morning." : hour < 18 ? "Good afternoon." : "Good evening.";
  let headline, sub;
  if (score === null) { headline = "Some checks couldn't run"; sub = h.explanation; }
  else if (active.length) { headline = `${h.label}. ${active.length === 1 ? "One thing to look at." : plural(active.length, "thing") + " to look at."}`; sub = `${active.map((f) => f.title).slice(0, 2).join("; ")}${active.length > 2 ? "; and more" : ""}.`; }
  else if (h.deductions.length) { headline = `${h.label}.`; sub = h.deductions.map((d) => d.reason).join("; ") + "."; }
  else { headline = `${h.label}. Nothing to fix.`; sub = "No documented conflicts are running, and there were no crashes in the last 30 days."; }

  const c30 = s.crash.last_30_days;
  const inv = s.inventory;
  const mem = inv.memory || [];
  const memTotal = mem.reduce((a, m) => a + (m.capacity_gb || 0), 0);
  const tiles = [
    ["Conflicts running now", active.length, active.length ? "warn" : "good", I.bolt, "conflicts"],
    ["Crashes (30 days)", s.crash.ok ? c30.crashes : "–", !s.crash.ok ? "neutral" : c30.crashes ? "bad" : "good", I.pulse, "crashes"],
    ["Graphics driver resets (30 days)", s.crash.ok ? c30.gpu_resets : "–", !s.crash.ok ? "neutral" : c30.gpu_resets ? "warn" : "good", I.chip, "crashes"],
    ["RGB parts connected", S.rgb.connected ? S.rgb.devices.length : "–", "neutral", I.light, "rgb"],
  ];
  const tone = { good: ["var(--good-bg)", "var(--good)"], warn: ["var(--warn-bg)", "var(--warn)"], bad: ["var(--bad-bg)", "var(--bad)"], neutral: ["var(--brand-soft)", "var(--brand-ink)"] };

  return head("Dashboard", "Your PC at a glance.", scanButton()) + `
  <div class="stack">
    <div class="hero">
      <div class="txt">
        <span class="eyebrow">${greet} Here's your PC today.</span>
        <h1>${esc(headline)}</h1>
        <p>${esc(sub)}</p>
        <div class="row" style="margin-top:6px">
          ${active.length ? `<button class="btn btn-light" data-act="go" data-page="conflicts">Review and fix</button>` : ""}
          <button class="btn btn-ghost-white" data-act="explain-score">How is this scored?</button>
        </div>
      </div>
      <div style="display:flex;flex-direction:column;align-items:center;gap:10px">
        <div class="ring">
          <svg width="196" height="196" viewBox="0 0 196 196" role="img" aria-label="${score === null ? "No score: some checks couldn't run" : `Health score ${score} out of 100`}">
            <defs><linearGradient id="cg-ring" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#a78bfa"/><stop offset=".55" stop-color="#60a5fa"/><stop offset="1" stop-color="#22d3ee"/></linearGradient></defs>
            <circle cx="98" cy="98" r="82" fill="none" stroke="rgba(255,255,255,.1)" stroke-width="14"/>
            <circle class="arc" cx="98" cy="98" r="82" fill="none" stroke="url(#cg-ring)" stroke-width="14" stroke-linecap="round" stroke-dasharray="${dash} 515" transform="rotate(-90 98 98)"/>
          </svg>
          <div class="num"><b>${score === null ? "–" : score}</b><small>${score === null ? "not scored" : "out of 100"}</small></div>
        </div>
        <span class="pill score-tag">PC health score</span>
      </div>
    </div>
    ${s.errors && Object.keys(s.errors).length ? `<details class="note neutral"><summary>${plural(Object.keys(s.errors).length, "check")} couldn't run</summary><ul class="bullets" style="margin-top:8px">${Object.entries(s.errors).map(([k, v]) => `<li><b>${esc(k)}</b>: ${esc(v)}</li>`).join("")}</ul></details>` : ""}
    <div class="grid-4">${tiles.map(([label, val, t, icon, page]) => `
      <button class="card" style="text-align:left" data-act="go" data-page="${page}">
        <div class="row between"><span class="icon-tile" style="background:${tone[t][0]};color:${tone[t][1]}">${icon}</span></div>
        <div class="stat"><b>${esc(val)}</b><span class="muted small">${esc(label)}</span></div>
      </button>`).join("")}</div>

    <div class="grid-2">
      <div class="card">
        <div class="row between"><h2>Your hardware</h2><span class="muted tiny">Read from Windows</span></div>
        <dl class="kv">
          ${(inv.cpu || []).map((c) => `<dt>Processor</dt><dd>${esc(c.name)}${c.cores ? ` <span class="muted small">(${c.cores} cores, ${c.threads} threads)</span>` : ""}</dd>`).join("") || `<dt>Processor</dt><dd class="muted">Couldn't read</dd>`}
          ${(inv.gpus || []).map((g) => `<dt>Graphics</dt><dd>${esc(g.name)} <span class="pill ${g.type === "discrete" ? "brand" : "neutral"}">${esc(g.type)}</span><br><span class="muted small">Driver ${esc(g.driver_version || "unknown")}${g.driver_date ? ` from ${esc(fmtDate(g.driver_date))}` : ""}</span></dd>`).join("") || `<dt>Graphics</dt><dd class="muted">Couldn't read</dd>`}
          <dt>Motherboard</dt><dd>${inv.board && inv.board.product ? `${esc(inv.board.manufacturer)} ${esc(inv.board.product)}<br><span class="muted small">BIOS ${esc(inv.board.bios_version || "unknown")}${inv.board.bios_date ? ` from ${esc(fmtDate(inv.board.bios_date))}` : ""}</span>` : `<span class="muted">Couldn't read</span>`}</dd>
          <dt>Memory</dt><dd>${mem.length ? `${memTotal} GB in ${plural(mem.length, "stick")}<br><span class="muted small">${esc([...new Set(mem.map((m) => `${m.manufacturer || ""} ${m.part || ""}`.trim()))].join(", "))}${mem[0] && mem[0].speed ? ` · ${esc(mem[0].speed)} MT/s` : ""}</span>` : `<span class="muted">Couldn't read</span>`}</dd>
          <dt>Storage</dt><dd>${(inv.storage || []).map((d) => `${esc(d.name)} <span class="muted small">${esc(d.size_gb)} GB ${esc(d.media || "")}</span> ${d.health && d.health !== "Healthy" && d.health !== "OK" ? `<span class="pill warn">${esc(d.health)}</span>` : ""}`).join("<br>") || `<span class="muted">Couldn't read</span>`}</dd>
          <dt>Windows</dt><dd>${inv.os ? `${esc(inv.os.caption)} <span class="muted small">build ${esc(inv.os.build)}</span>` : `<span class="muted">Couldn't read</span>`}</dd>
        </dl>
        <details><summary>Connected USB devices (${(inv.usb_devices || []).length})</summary>
          <ul class="clean small" style="margin-top:10px">${(inv.usb_devices || []).map((d) => `<li><span class="muted">•</span><span>${esc(d.name)} ${d.vid ? `<span class="muted tiny">VID ${esc(d.vid)} PID ${esc(d.pid)}</span>` : ""}</span></li>`).join("") || "<li class='muted'>None read</li>"}</ul></details>
        <details><summary>Driver versions (${(inv.drivers || []).length})</summary>
          <div class="scroll-x" style="margin-top:10px"><table class="table"><thead><tr><th>Device</th><th>Version</th><th>Date</th></tr></thead><tbody>${(inv.drivers || []).map((d) => `<tr><td>${esc(d.device)}<br><span class="muted tiny">${esc(d.provider || "")}</span></td><td>${esc(d.version)}</td><td>${esc(d.date || "")}</td></tr>`).join("")}</tbody></table></div></details>
      </div>
      <div class="stack">
        <div class="card">
          <h2>Hardware software found</h2>
          <ul class="clean">${Object.values(s.products).map((p) => `<li><span class="dot" style="background:${p.running ? "var(--good)" : "var(--ink-3)"}"></span><span><b>${esc(p.name)}</b> <span class="muted small">${p.running ? "running" : "installed, not running"}</span>${p.running_services.length ? `<br><span class="muted tiny">Services: ${esc(p.running_services.join(", "))}</span>` : ""}</span></li>`).join("") || "<li class='muted'>None of the programs Conflict Guard knows about.</li>"}</ul>
        </div>
        <div class="card">
          <h2>Low-level hardware drivers</h2>
          <p class="muted small">These let programs talk directly to hardware. Having them isn't a problem by itself; listed so you know what's installed.</p>
          ${s.drivers === null ? `<p class="muted">Couldn't read the driver list.</p>` : s.drivers.length ? `<ul class="clean">${s.drivers.map((d) => `<li><span class="muted">•</span><span><b>${esc(d.label)}</b> <span class="muted small">${esc(d.why)}</span></span></li>`).join("")}</ul>` : `<p class="muted">None found.</p>`}
        </div>
      </div>
    </div>
    <p class="muted tiny">Last checked ${esc(fmtDateTime(s.scanned_at))} in ${esc(s.duration_s)} s. A plain-text report is saved in your Conflict Guard data folder.</p>
  </div>`;
}

function scoreModal() {
  const h = S.scan.health;
  return `<h2 id="modalTitle">How the score works</h2>
    <p>${esc(h.explanation)}</p>
    ${h.score === null ? `<div class="note warn">Not scored because these couldn't be checked: ${esc(h.failed_checks.join(", "))}.</div>` : h.deductions.length ? `<table class="table"><tbody>${h.deductions.map((d) => `<tr><td>${esc(d.reason)}</td><td style="text-align:right;white-space:nowrap"><b>${d.points > 0 ? "−" : "+"}${Math.abs(d.points)}</b></td></tr>`).join("")}<tr><td><b>Score</b></td><td style="text-align:right"><b>${h.score}</b></td></tr></tbody></table>` : `<div class="note good">Nothing was deducted.</div>`}
    <p class="muted small">Not counted: programs that are only installed, single-user reports, corrected hardware errors, and shutdowns caused by holding the power button.</p>
    <div class="row"><button class="btn btn-primary" data-act="close-modal">Got it</button></div>`;
}

// ================================================================ CONFLICT SCANNER
const SEV = { high: ["bad", "High"], medium: ["warn", "Medium"], low: ["info", "Low"], info: ["neutral", "Info"] };
const STATE = { active: ["bad", "Both running now"], one_running: ["warn", "One running"], installed: ["neutral", "Both installed, not running"] };
const EVIDENCE = { vendor_documented: "Documented by the vendor", developer_forum: "Stated by a developer", community_reports: "Community reports", single_user_report: "One user's report, unconfirmed" };

function renderConflicts() {
  const actions = scanButton();
  const sub = "Programs on your PC that are known to clash.";
  if (!S.scan) return head("Conflict Scanner", sub, actions) + loadingCard("Scanning...");
  const all = S.scan.findings;
  const active = all.filter((f) => f.state === "active");
  const idle = all.filter((f) => f.state !== "active");
  const checksOk = S.scan.checks.processes && S.scan.checks.software;
  return head("Conflict Scanner", sub, actions) + `
  <div class="stack">
    ${checksOk ? "" : `<div class="note warn"><b>Partial check.</b> Some program information couldn't be read, so conflicts may be missing.</div>`}
    ${active.length ? active.map(findingCard).join("") : `<div class="card"><div class="row"><span class="icon-tile" style="background:var(--good-bg);color:var(--good)">${I.check}</span><div><h3>Nothing is clashing right now</h3><p class="muted small">Still having problems? Try the Crash Detective.</p></div></div></div>`}
    ${idle.length ? `<details class="card idle"><summary>Installed but not clashing right now (${idle.length})</summary>
      <p class="muted small">These could clash if both run at the same time. Nothing to do unless you open them together.</p>
      <div class="stack" style="margin-top:4px">${idle.map(findingCard).join("")}</div></details>` : ""}
    ${historyCard()}
  </div>`;
}

const STATUS = { active: ["bad", "Clashing now"], one_running: ["neutral", "One is running"], installed: ["neutral", "Not running"] };
const stripCredit = (t) => t.replace(/\s*\([^)]*\)\s*\.?\s*$/, "").replace(/\.?$/, ".");

function findingCard(f) {
  const active = f.state === "active";
  const [stCls, stTxt] = STATUS[f.state] || STATUS.installed;
  const canClose = (p) => p.closable_now ?? (p.closable && p.running);
  const closable = f.products.filter((p) => p.running && canClose(p));
  const manual = f.products.filter((p) => p.running && !canClose(p));
  const symptom = f.symptoms[0] ? f.symptoms[0].replace(/\.$/, "") + "." : "";
  const fix = f.solutions[0] ? stripCredit(f.solutions[0]) : "";
  const serviceSteps = manual.map((p) => {
    const svc = (p.running_services || [])[0];
    if (svc) return `<li><b>Turn off ${esc(p.name)}:</b> click <b>Open Services</b>, double-click <b>${esc(svc)}</b>, set Startup type to <b>Disabled</b>, then click <b>Stop</b>. Windows will ask for admin permission. To undo, set it back to Automatic.${p.controls_cooling ? ` <b>Note:</b> ${esc(p.name)} can control fans or pump speed. Check your temperatures afterwards.` : ""}</li>`;
    return `<li><b>${esc(p.name)}</b> runs with admin rights, so Conflict Guard can't close it. Close it from its own icon near the clock, or click <b>Uninstall</b> and remove it from the list.</li>`;
  }).join("");
  return `<article class="card finding${active ? "" : " quiet"}">
    <div class="row between" style="align-items:flex-start"><h2>${esc(f.title)}</h2><span class="pill ${stCls}">${stTxt}</span></div>
    ${symptom ? `<p><b>You'll notice:</b> ${esc(symptom)}</p>` : ""}
    ${fix ? `<p><b>Fix:</b> ${esc(fix)}</p>` : ""}
    ${active && (closable.length || manual.length) ? `<div class="row">${closable.map((p) => `<button class="btn btn-primary btn-sm" data-act="plan" data-products="${esc(p.id)}">Close ${esc(p.name)}</button>`).join("")}${manual.some((p) => (p.running_services || []).length) ? `<button class="btn btn-line btn-sm" data-act="open-tool" data-tool="services">Open Services</button>` : ""}${manual.length ? `<button class="btn btn-line btn-sm" data-act="open-tool" data-tool="apps">Uninstall...</button><span class="muted small">${esc(manual.map((p) => p.name).join(", "))} runs in the background. Steps under More info.</span>` : ""}</div>` : ""}
    <details class="more"><summary>More info</summary>
      <div class="stack" style="gap:10px;margin-top:10px">
        ${serviceSteps ? `<ul class="bullets">${serviceSteps}</ul>` : ""}
        <p><b>Why:</b> ${esc(f.mechanism)}</p>
        ${f.symptoms.length > 1 ? `<div><b>Signs</b><ul class="bullets">${f.symptoms.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></div>` : ""}
        ${f.solutions.length > 1 ? `<div><b>Other fixes</b><ul class="bullets">${f.solutions.slice(1).map((x) => `<li>${esc(x)}</li>`).join("")}</ul></div>` : ""}
        <p class="muted small">${esc((SEV[f.severity] || SEV.info)[1])} impact · ${esc(EVIDENCE[f.evidence] || f.evidence)}${f.affected_versions ? ` · ${esc(f.affected_versions)}` : ""}</p>
        ${f.sources.length ? `<ul class="clean small">${f.sources.filter((s) => /^https:\/\//.test(s.url)).map((s) => `<li><a href="${esc(s.url)}" target="_blank" rel="noopener noreferrer">${esc(s.title)} ${I.ext}</a></li>`).join("")}</ul>` : `<p class="muted small">No published source yet. Treat this as unconfirmed.</p>`}
        ${active && closable.length ? `<p class="muted tiny">Closing asks first and can be undone.</p>` : ""}
      </div>
    </details>
  </article>`;
}

function historyCard() {
  if (!S.history.length) return "";
  return `<div class="card"><h2>Recently closed by Conflict Guard</h2><ul class="clean">${S.history.slice(0, 8).map((h) => `<li class="row between" style="width:100%"><span><b>${esc(h.name)}</b> <span class="muted small">${esc(fmtDateTime(h.time))}</span></span>${h.undone ? `<span class="pill neutral">Reopened</span>` : `<button class="btn btn-line btn-sm" data-act="undo" data-id="${esc(h.id)}">Undo (reopen)</button>`}</li>`).join("")}</ul></div>`;
}

async function planClose(products) {
  try {
    const plan = await api("/api/actions/plan", { products });
    S.modal = { kind: "plan", plan }; renderModal();
  } catch (e) { toast(e.message); }
}
function planModal(plan) {
  return `<h2 id="modalTitle">Close ${plan.steps.length === 1 ? esc(plan.steps[0].name) : "these programs"}?</h2>
    <p class="muted">Conflict Guard asks each program to close normally. If one ignores that for 5 seconds, it ends it like End task in Task Manager. Nothing is uninstalled or changed.</p>
    <ul class="clean">${plan.steps.map((s) => `<li><span class="muted">•</span><span><b>${esc(s.name)}</b> <span class="muted small">${esc(s.processes.map((p) => p.name).join(", "))}</span>${s.skipped_other_users ? `<br><span class="muted tiny">${s.skipped_other_users} copy run by another account will be left alone.</span>` : ""}</span></li>`).join("")}</ul>
    ${plan.warnings.map((w) => `<div class="note warn">${esc(w)}</div>`).join("")}
    ${plan.needs_cooling_ack ? `<label class="switch"><input type="checkbox" id="coolingAck"> I understand the cooling note</label>` : ""}
    <div class="row"><button class="btn btn-primary" data-act="execute">Close now</button><button class="btn btn-line" data-act="close-modal">Cancel</button></div>
    <p class="muted tiny">This confirmation expires in two minutes.</p>`;
}
async function executePlan() {
  const plan = S.modal.plan;
  const ack = $("coolingAck") ? $("coolingAck").checked : false;
  if (plan.needs_cooling_ack && !ack) { toast("Please tick the cooling note first."); return; }
  try {
    const r = await api("/api/actions/execute", { plan_id: plan.plan_id, confirm: true, cooling_acknowledged: ack });
    const closed = r.results.filter((x) => x.status === "closed").map((x) => x.name);
    const denied = r.results.filter((x) => x.status === "access_denied").map((x) => x.name);
    toast(closed.length ? `Closed ${closed.join(", ")}. Checking again...` : denied.length ? `Windows didn't allow closing ${denied.join(", ")}.` : "Nothing needed closing.");
    S.modal = null; await runScan();
  } catch (e) { toast(e.message); S.modal = null; render(); }
}

// ================================================================ CRASH DETECTIVE
const CONF = { strong: ["good", "Strong correlation"], moderate: ["info", "Moderate correlation"], weak: ["neutral", "Weak correlation"], none: ["neutral", "No clear change"] };
const KIND_COLOR = { bugcheck: "#dc2626", unexpected_shutdown: "#f87171", hardware_error_fatal: "#b91c1c", gpu_reset: "#f59e0b", power_button: "#a8a29e", hardware_error_corrected: "#cbd5e1", hardware_error: "#94a3b8" };

function renderCrashes() {
  if (!S.scan) return head("Crash Detective", "Your crash history, explained.", scanButton()) + loadingCard("Reading Windows' crash records...");
  const c = S.scan.crash;
  if (!c.ok) return head("Crash Detective", "Your crash history, explained.", scanButton()) + `<div class="note bad"><b>Windows' crash records couldn't be read.</b> ${esc(c.error || "")} No conclusions are shown.</div>`;
  const max = Math.max(1, ...c.timeline.map((m) => m.crashes + m.gpu_resets + m.power_button));
  const marks = {};
  c.changes.filter((x) => x.product).forEach((x) => {
    const k = x.time.slice(0, 7), label = `${x.action === "removed" ? "Removed" : "Installed"} ${x.name}`;
    (marks[k] = marks[k] || []).includes(label) || marks[k].push(label);
  });
  const markHtml = (list) => !list ? "" : `<div class="marks">${list.slice(0, 3).map((t) => `<span class="mark${t.startsWith("Removed") ? " out" : ""}" title="${esc(t)}">${t.startsWith("Removed") ? "−" : "+"} ${esc(t.replace(/^(Removed|Installed) /, ""))}</span>`).join("")}${list.length > 3 ? `<span class="mark" title="${esc(list.slice(3).join(", "))}">+${list.length - 3} more</span>` : ""}</div>`;
  const chart = c.timeline.map((m) => {
    const seg = (n, color) => n ? `<i class="seg" style="height:${(n / max) * 150}px;background:${color}" title="${n}"></i>` : "";
    const total = m.crashes + m.gpu_resets + m.power_button;
    return `<div class="col"><div class="barwrap"><div class="bar" style="${total ? "" : "background:var(--good-bar)"}">${seg(m.crashes, "#f87171")}${seg(m.gpu_resets, "#fbbf24")}${seg(m.power_button, "#d6d3d1")}</div></div><span class="small muted">${esc(m.label)} · ${total}</span>${markHtml(marks[m.key])}</div>`;
  }).join("");
  const rank = { strong: 0, moderate: 1, weak: 2 };
  const interesting = c.analyses.filter((a) => (a.status === "analysed" && a.confidence !== "none") || a.status === "too_early")
    .sort((x, y) => (rank[x.confidence] ?? 3) - (rank[y.confidence] ?? 3));
  const quiet = c.analyses.filter((a) => !interesting.includes(a));
  return head("Crash Detective", "Your crashes, and what might be causing them.", scanButton()) + `
  <div class="stack">
    <div class="card">
      <div class="row between"><h2>Last six months</h2><div class="legend"><span><i class="sw-key" style="background:#f87171"></i>Crashes</span><span><i class="sw-key" style="background:#fbbf24"></i>Graphics driver resets</span><span><i class="sw-key" style="background:#d6d3d1"></i>Power button (not a crash)</span><span><b>+</b> installed <b>−</b> removed</span></div></div>
      <div class="chart" role="img" aria-label="Incidents per month: ${esc(c.timeline.map((m) => `${m.label} ${m.crashes} crashes, ${m.gpu_resets} resets, ${m.power_button} power-button`).join("; "))}">${chart}</div>
      ${c.history_start ? `<p class="muted tiny">Windows' records on this PC go back to ${esc(fmtDate(c.history_start))}.</p>` : ""}
    </div>
    ${interesting.length ? interesting.map(analysisCard).join("") : `<div class="note neutral">No install or removal of hardware software lines up with a clear change in crashes.</div>`}
    ${quiet.length ? `<details class="card flat"><summary>${plural(quiet.length, "other change")} checked, no clear link</summary><ul class="clean small" style="margin-top:10px">${quiet.map((a) => `<li><span class="muted">•</span><span>${a.action === "removed" ? "Removed" : "Installed"} <b>${esc(a.name)}</b> on ${esc(fmtDate(a.time))}: ${a.status === "analysed" ? `${a.before} crashes before vs ${a.after} after (${a.window_days}-day windows)` : a.status === "not_enough_crashes" ? "too few crashes around it to compare" : "Windows' records don't go back far enough to compare"}</span></li>`).join("")}</ul></details>` : ""}
    <div class="card">
      <h2>Incidents</h2>
      ${c.incidents.length ? `<div class="scroll-x"><table class="table"><thead><tr><th>When</th><th>What happened</th><th>Details</th></tr></thead><tbody>${c.incidents.slice().reverse().slice(0, 40).map((i) => `<tr><td style="white-space:nowrap">${esc(fmtDateTime(i.time))}</td><td><span class="dot" style="background:${KIND_COLOR[i.kind]}"></span> ${esc(i.label)}</td><td class="small">${i.stop_code ? `Stop code <b>${esc(i.stop_code)}</b> ${esc(i.stop_name || "")} <a href="${esc(c.bugcheck_reference)}" target="_blank" rel="noopener noreferrer">Reference ${I.ext}</a>` : ""}${i.driver ? `Driver: ${esc(i.driver)}` : ""}</td></tr>`).join("")}</tbody></table></div>` : `<div class="note good">Nothing recorded. No crashes, blue screens or graphics driver resets.</div>`}
    </div>
    <details class="card flat"><summary>How Crash Detective decides</summary>
      <ul class="bullets small" style="margin-top:10px">
        <li>Windows writes several records for one crash; records within 10 minutes are merged.</li>
        <li>Event 41 records whether the power button was held. Those shutdowns are shown but never counted as crashes.</li>
        <li>To judge a change, it compares two windows of the same length (up to 60 days) before and after it, and waits for at least 14 days afterwards.</li>
        <li>It then asks how likely a split that lopsided would be if the change made no difference (an exact binomial test), and turns that into strong, moderate, weak or no correlation.</li>
        <li>Other hardware or driver changes within a week lower the confidence, because they could explain the difference too.</li>
        <li>A correlation is a clue, not proof of cause.</li>
      </ul></details>
  </div>`;
}

function analysisCard(a) {
  const verb = a.action === "removed" ? "removed" : "installed";
  if (a.status === "too_early") {
    return `<div class="card"><div class="row"><span class="pill neutral">Too early to tell</span></div><h3>You ${verb} ${esc(a.name)} on ${esc(fmtDate(a.time))}</h3><p class="muted">Crash Detective waits ${a.days_needed} days before judging a change. ${a.days_observed} so far; check back in ${a.days_needed - a.days_observed} days.</p></div>`;
  }
  const [cls, txt] = CONF[a.confidence];
  const better = a.action === "removed" ? a.after < a.before : a.after > a.before;
  let summary;
  if (a.action === "removed") summary = `In the ${a.window_days} days before you removed it there ${a.before === 1 ? "was" : "were"} ${plural(a.before, "crash", "crashes")}; in the ${a.window_days} days after, ${a.after}.`;
  else summary = `In the ${a.window_days} days before you installed it there ${a.before === 1 ? "was" : "were"} ${plural(a.before, "crash", "crashes")}; in the ${a.window_days} days after, ${a.after}.`;
  let meaning = "";
  if (a.confidence === "strong" || a.confidence === "moderate") meaning = a.action === "removed" ? `That's a clear drop. It suggests ${esc(a.name)} was involved, though it doesn't prove it.` : `That's a clear rise. It suggests ${esc(a.name)} may be involved, though it doesn't prove it.`;
  else if (a.confidence === "weak") meaning = "There's some change, but it could easily be chance.";
  else meaning = better ? "The change is too small to mean much." : "No improvement linked to this change.";
  return `<div class="card"><div class="row"><span class="pill ${cls}">${txt}</span><span class="muted small">p = ${esc(a.p_value)}</span></div>
    <h3>You ${verb} ${esc(a.name)} on ${esc(fmtDate(a.time))}</h3>
    <div class="grid" style="grid-template-columns:repeat(2,minmax(0,1fr));gap:12px">
      <div class="card flat" style="padding:14px"><span class="label">Before</span><div class="stat"><b>${a.before}</b><span class="muted small">crashes in ${a.window_days} days</span></div></div>
      <div class="card flat" style="padding:14px"><span class="label">After</span><div class="stat"><b>${a.after}</b><span class="muted small">crashes in ${a.window_days} days</span></div></div>
    </div>
    <p>${esc(summary)} ${meaning}</p>
    ${a.confounders.length ? `<div class="note warn">Other changes within a week, which could also explain it: ${esc(a.confounders.map((x) => `${x.action} ${x.name} (${fmtDate(x.time)})`).join("; "))}.</div>` : ""}
  </div>`;
}

// ================================================================ RGB STUDIO
const SWATCHES = ["#ffffff", "#7c5cff", "#3b82f6", "#22d3ee", "#22c55e", "#facc15", "#fb923c", "#ef4444", "#ec4899"];
const SOURCE = { yours: ["brand", "Your calibration"], exact: ["good", "Matched from community"], similar: ["warn", "Matched from a similar part"], none: ["neutral", "Not calibrated"] };

async function connectRGB() {
  S.rgb.connecting = true; S.rgb.error = null; if (S.page === "rgb") render();
  try {
    const r = await api("/api/rgb/connect");
    Object.assign(S.rgb, { connected: true, devices: r.devices, profiles: r.profiles });
  } catch (e) { S.rgb.connected = false; S.rgb.error = e.message; }
  S.rgb.connecting = false; render();
}

function renderRGB() {
  const R = S.rgb;
  const conflicts = S.scan ? S.scan.findings.filter((f) => f.state === "active" && f.products.some((p) => p.id === "openrgb")) : [];
  const status = R.connecting ? `<span class="pill info">Connecting...</span>` : R.connected ? `<span class="pill good">Connected to OpenRGB · ${plural(R.devices.length, "part")}</span>` : `<span class="pill neutral">Not connected</span>`;
  return head("RGB Studio", "One colour on every part, matched across brands.",
    `<button class="btn btn-line" data-act="rgb-connect" ${R.connecting ? "disabled" : ""}>${R.connected ? "Reconnect" : "Connect"}</button>`) + `
  <div class="stack">
    ${R.error ? `<div class="note warn"><b>Can't reach OpenRGB.</b> ${esc(R.error)}</div>` : ""}
    ${conflicts.length ? `<div class="note warn"><b>Another RGB app is running.</b> ${esc(conflicts.map((f) => f.products.find((p) => p.id !== "openrgb").name).join(", "))} may overwrite these colours. Review it in the Conflict Scanner.</div>` : ""}
    <div class="card">
      <div class="row between"><h2>Colour</h2>${status}</div>
      <div class="swatches">${SWATCHES.map((c) => `<button class="swatch" style="background:${c}" aria-label="Colour ${c}" aria-pressed="${c === R.color}" data-act="pick" data-color="${c}"></button>`).join("")}
        <label class="row small muted" style="gap:8px">Custom <input type="color" class="color-input" id="customColor" value="${esc(R.color)}"></label></div>
      <div class="row">
        <button class="btn btn-primary" data-act="rgb-apply" ${R.connected ? "" : "disabled"}>Apply to all parts</button>
        <button class="btn btn-soft" data-act="eye-open" ${R.connected && R.devices.length > 1 ? "" : "disabled"}>Match colours by eye</button>
        <span class="muted small">Selected <b>${esc(R.color.toUpperCase())}</b></span>
      </div>
      <div class="divider"></div>
      <div class="row between"><span class="label">Saved profiles</span><div class="row"><input type="text" id="profileName" placeholder="Profile name" maxlength="40" aria-label="Profile name"><button class="btn btn-line btn-sm" data-act="profile-save">Save current colour</button></div></div>
      <div class="row">${(R.profiles.profiles || []).map((p) => `<span class="chip"><i class="sw-key" style="background:${esc(p.color)};width:16px;height:16px;border-radius:50%"></i>${esc(p.name)}<button class="btn-sm" data-act="profile-use" data-color="${esc(p.color)}" aria-label="Use ${esc(p.name)}">Use</button><button class="btn-sm muted" data-act="profile-delete" data-name="${esc(p.name)}" aria-label="Delete ${esc(p.name)}">×</button></span>`).join("") || `<span class="muted small">No profiles yet.</span>`}</div>
    </div>
    ${R.connected ? R.devices.map(deviceCard).join("") : !R.error && !R.connecting ? `<div class="note neutral">Open OpenRGB, go to its <b>SDK Server</b> tab and click <b>Start Server</b>, then press Connect.</div>` : ""}
  </div>`;
}

function deviceCard(d) {
  const [cls, txt] = SOURCE[d.source] || SOURCE.none;
  const res = S.rgb.results[d.key];
  return `<div class="card"><div class="device">
    <div class="glow" style="background:${esc(S.rgb.color)};box-shadow:0 0 0 1px var(--line-2),0 0 26px ${esc(S.rgb.color)}"></div>
    <div class="body">
      <div class="row between"><h3>${esc(d.key)}</h3><span class="pill ${cls}">${txt}${d.source === "exact" && d.reports ? ` · ${plural(d.reports, "user")}` : ""}</span></div>
      ${d.problems.map((p) => `<div class="note warn small">${esc(p)}</div>`).join("")}
      ${res ? `<p class="tiny ${res.ok ? "muted" : ""}" style="${res.ok ? "" : "color:var(--bad)"}">${res.ok ? `Sent using ${esc(res.mode || "the default")} mode.` : esc(res.error)}</p>` : ""}
      <details><summary>Fine-tune</summary>
        <div class="stack" style="gap:10px;margin-top:12px">
          <div class="row"><span class="small muted">Colour code that looks white on this part</span><input type="text" id="code-${esc(d.key)}" placeholder="#FFFFFF" maxlength="7" aria-label="White code for ${esc(d.key)}"><button class="btn btn-line btn-sm" data-act="code" data-key="${esc(d.key)}">Save</button></div>
          ${["Red", "Green", "Blue"].map((n, ch) => `<label class="slider">${n}<input type="range" min="0" max="100" step="1" value="${Math.round(d.gains[ch])}" data-gain="${ch}" data-key="${esc(d.key)}" aria-label="${n} level for ${esc(d.key)}"><span class="muted small" style="width:42px">${Math.round(d.gains[ch])}%</span></label>`).join("")}
          <div class="row"><button class="btn btn-line btn-sm" data-act="reset" data-key="${esc(d.key)}">Reset to ${d.source === "yours" ? "community or default" : "default"}</button></div>
        </div></details>
    </div></div></div>`;
}

// ---- eye test
function eyeModal() {
  const E = S.eye;
  if (E.stage === "pick") {
    return `<span class="muted small">Step 1</span><h2 id="modalTitle">Which part has the best white?</h2>
      <p class="muted">Everything is white now. Pick the part whose white looks cleanest; the others will be matched to it. A dim room works best.</p>
      <div class="stack" style="gap:8px">${S.rgb.devices.map((d) => `<button class="btn btn-line" style="justify-content:flex-start" data-act="eye-ref" data-key="${esc(d.key)}">${esc(d.key)}</button>`).join("")}</div>
      <button class="btn btn-line btn-sm" data-act="close-modal">Cancel</button>`;
  }
  if (E.stage === "done") {
    return `<span class="muted small">Done</span><h2 id="modalTitle">All matched</h2><p class="muted">Every part is matched to your ${esc(E.ref)}. These settings are used whenever you pick a colour.</p>
      <div class="row"><button class="btn btn-primary" data-act="go-community">Share with the community</button><button class="btn btn-line" data-act="close-modal">Close</button></div>`;
  }
  const answers = [["Bluer", "bluer", "#3b82f6"], ["Yellower", "yellower", "#eab308"], ["Greener", "greener", "#22c55e"], ["Pinker", "pinker", "#ec4899"], ["Brighter", "brighter", "#a8a29e"], ["Dimmer", "dimmer", "#78716c"]];
  return `<span class="muted small">Part ${E.index + 1} of ${E.queue.length}</span>
    <h2 id="modalTitle">Look at your ${esc(E.queue[E.index])}</h2>
    <p class="muted">Next to the ${esc(E.ref)}, its white looks...</p>
    <div class="answers">${answers.map(([t, k, c]) => `<button class="answer" style="border-color:${c}" data-act="eye-answer" data-answer="${k}">${t}</button>`).join("")}</div>
    ${E.atLimit ? `<div class="note warn small">This part is already as bright as it goes. Try making the reference dimmer instead, or accept the match.</div>` : ""}
    <div class="row"><button class="btn btn-primary" data-act="eye-next">They match</button><button class="btn btn-line btn-sm" data-act="eye-answer" data-answer="undo" ${E.canUndo ? "" : "disabled"}>Undo last step</button><button class="btn btn-line btn-sm" data-act="eye-next">Skip</button></div>
    ${E.rounds ? `<p class="muted tiny">Adjusted ${plural(E.rounds, "time")}. Steps get smaller as you go.</p>` : ""}`;
}
async function eyeBegin(refKey) {
  S.eye = { open: true, stage: "ask", ref: refKey, queue: S.rgb.devices.map((d) => d.key).filter((k) => k !== refKey), index: 0, rounds: 0, canUndo: false, atLimit: false };
  if (!S.eye.queue.length) { S.eye.stage = "done"; return renderModal(); }
  await eyeSend("start");
}
async function eyeSend(answer) {
  try {
    const r = await api("/api/rgb/eye", { device: S.eye.queue[S.eye.index], answer });
    Object.assign(S.eye, { rounds: r.rounds, canUndo: r.can_undo, atLimit: r.at_limit });
    renderModal();
  } catch (e) { toast(e.message); }
}
async function eyeNext() {
  S.eye.index += 1;
  if (S.eye.index >= S.eye.queue.length) { S.eye.stage = "done"; await connectRGB(); return; }
  await eyeSend("start");
}

// ================================================================ COMMUNITY
async function loadCommunity() {
  try { S.community = await api("/api/community/status"); } catch (e) { S.community = { error: e.message }; }
  render();
}
function renderCommunity() {
  const C = S.community;
  return head("Community", "Share what you find. Nothing is sent unless you choose.") + `
  <div class="stack">
    <div class="grid-2">
      <div class="card">
        <h2>Share your colour settings</h2>
        <p class="muted">Exports only your parts' model names and colour corrections. No names, serial numbers or PC details.</p>
        <div class="row"><button class="btn btn-primary" data-act="share" ${S.rgb.connected ? "" : "disabled"}>Create share file</button>${S.rgb.connected ? "" : `<span class="muted small">Connect in RGB Studio first.</span>`}</div>
        ${S.share ? `<p class="small">Saved to <b>${esc(S.share.path)}</b>. ${S.share.count ? `It contains ${plural(S.share.count, "part")}.` : "None of your parts are calibrated yet."}</p>
          <pre class="code">${esc(JSON.stringify(S.share.payload, null, 2))}</pre>
          <div class="row"><button class="btn btn-line btn-sm" data-act="copy-share">Copy</button></div>
          <p class="muted small">${REPO_URL ? `Submit it as a pull request or issue on <a href="${esc(REPO_URL)}" target="_blank" rel="noopener noreferrer">the project's GitHub page</a>.` : "Submit it on the project's GitHub page (see README) as a pull request or issue."}</p>` : ""}
      </div>
      <div class="card">
        <h2>Community colour database</h2>
        ${C && !C.error ? `<p class="muted">${plural(C.models, "part model")} available on this PC. Bundled with the app and updated with each release.</p>
          <label class="switch"><input type="checkbox" id="communityToggle" ${C.updates_enabled ? "checked" : ""}> Also download updates between releases</label>
          <p class="muted small">When on, Conflict Guard downloads the latest list from the project's GitHub when you press Update. It sends nothing about your PC, only a normal web request.</p>
          <div class="row"><button class="btn btn-line btn-sm" data-act="community-refresh" ${C.updates_enabled && C.configured ? "" : "disabled"}>Update now</button>${C.configured ? "" : `<span class="muted small">Online updates aren't set up in this build yet.</span>`}${C.last_refresh ? `<span class="muted small">Last updated ${esc(fmtDateTime(C.last_refresh))}</span>` : ""}</div>` : C && C.error ? `<p class="muted">${esc(C.error)}</p>` : `<div class="skeleton" style="height:80px"></div>`}
      </div>
    </div>
    <div class="grid-2">
      <div class="card">
        <h2>Report a conflict</h2>
        <p class="muted">Every conflict in Conflict Guard needs a source: a vendor support page, release notes, or a developer's statement. If you find one we're missing, open an issue with:</p>
        <ul class="bullets small"><li>Both program names and versions</li><li>What you saw happen</li><li>A link to where the vendor or developer documents it</li></ul>
        <p class="muted small">See CONTRIBUTING.md in the project.</p>
      </div>
      <div class="card">
        <h2>Privacy</h2>
        <ul class="bullets small"><li>All checks run on this PC. There's no account, no tracking and no analytics.</li><li>Conflict Guard only connects to the internet if you turn on community updates above, or open a source link.</li><li>Reports, settings and colour corrections are saved in your Conflict Guard data folder and never uploaded.</li><li>It runs without administrator rights and only closes programs after you confirm.</li></ul>
        <div class="row"><button class="btn btn-line btn-sm" data-act="open-data">Open data folder</button></div>
      </div>
    </div>
    <p class="muted tiny" id="aboutLine">Conflict Guard is free, open-source software under the GNU GPL v3.</p>
  </div>`;
}

// ---------------------------------------------------------------- modal
function renderModal() {
  const m = $("modal"), body = $("modalBody");
  if (S.page === "rgb" && S.eye && S.eye.open) { m.hidden = false; body.innerHTML = eyeModal(); return; }
  if (!S.modal) { m.hidden = true; return; }
  m.hidden = false;
  body.innerHTML = S.modal.kind === "plan" ? planModal(S.modal.plan) : S.modal.kind === "score" ? scoreModal() : "";
}
function closeModal() { S.modal = null; if (S.eye) S.eye.open = false; renderModal(); }

// ---------------------------------------------------------------- events
document.addEventListener("click", async (ev) => {
  const nav = ev.target.closest(".nav");
  if (nav) return show(nav.dataset.page);
  const el = ev.target.closest("[data-act]");
  if (!el || el.disabled) return;
  const d = el.dataset;
  switch (d.act) {
    case "scan": return runScan();
    case "go": return show(d.page);
    case "explain-score": S.modal = { kind: "score" }; return renderModal();
    case "close-modal": return closeModal();
    case "filter": S.filter = d.filter; return render();
    case "plan": return planClose(d.products.split(","));
    case "execute": return executePlan();
    case "undo":
      try { const r = await api("/api/actions/undo", { id: d.id }); toast(`Reopened ${r.reopened}.`); S.history = (await api("/api/actions/history")).history; render(); } catch (e) { toast(e.message); }
      return;
    case "rgb-connect": return connectRGB();
    case "pick": S.rgb.color = d.color; return render();
    case "profile-use": S.rgb.color = d.color; render(); return applyColor();
    case "rgb-apply": return applyColor();
    case "profile-save":
      try { S.rgb.profiles = await api("/api/rgb/profiles/save", { name: $("profileName").value, color: S.rgb.color }); toast("Profile saved"); render(); } catch (e) { toast(e.message); }
      return;
    case "profile-delete":
      try { S.rgb.profiles = await api("/api/rgb/profiles/delete", { name: d.name }); render(); } catch (e) { toast(e.message); }
      return;
    case "code":
      try { const r = await api("/api/rgb/code", { device: d.key, code: document.getElementById("code-" + d.key).value }); updateDevice(r.device); toast("Saved. The part now shows your white."); } catch (e) { toast(e.message); }
      return;
    case "reset":
      try { const r = await api("/api/rgb/reset", { device: d.key }); updateDevice(r.device); } catch (e) { toast(e.message); }
      return;
    case "eye-open":
      try { await api("/api/rgb/white"); S.eye = { stage: "pick", open: true }; renderModal(); } catch (e) { toast(e.message); }
      return;
    case "eye-ref": return eyeBegin(d.key);
    case "eye-answer": return eyeSend(d.answer);
    case "eye-next": return eyeNext();
    case "go-community": closeModal(); return show("community");
    case "share":
      try { S.share = await api("/api/community/share"); render(); } catch (e) { toast(e.message); }
      return;
    case "copy-share":
      try { await navigator.clipboard.writeText(JSON.stringify(S.share.payload, null, 2)); toast("Copied"); } catch (e) { toast("Copy failed; select the text instead."); }
      return;
    case "community-refresh":
      try { const r = await api("/api/community/refresh"); toast(`Updated: ${plural(r.models, "model")}.`); await loadCommunity(); } catch (e) { toast(e.message); }
      return;
    case "open-tool":
      try { await api("/api/open-tool", { tool: d.tool }); toast(d.tool === "services" ? "Opening Windows Services..." : "Opening Installed apps..."); } catch (e) { toast(e.message); }
      return;
    case "open-data":
      try { const r = await api("/api/open-data-folder"); toast(`Data folder: ${r.path}`); } catch (e) { toast(e.message); }
      return;
  }
});
document.addEventListener("change", async (ev) => {
  const t = ev.target;
  if (t.id === "customColor") { S.rgb.color = t.value.toLowerCase(); render(); return; }
  if (t.id === "communityToggle") {
    try { await api("/api/community/settings", { updates: t.checked }); await loadCommunity(); } catch (e) { toast(e.message); }
    return;
  }
  if (t.dataset && t.dataset.gain !== undefined) {
    const dev = S.rgb.devices.find((x) => x.key === t.dataset.key);
    if (!dev) return;
    const gains = [...dev.gains]; gains[+t.dataset.gain] = +t.value;
    try { const r = await api("/api/rgb/gains", { device: dev.key, gains }); updateDevice(r.device); } catch (e) { toast(e.message); }
  }
});
document.addEventListener("keydown", (ev) => { if (ev.key === "Escape" && !$("modal").hidden) closeModal(); });
$("modal").addEventListener("click", (ev) => { if (ev.target.id === "modal") closeModal(); });

function updateDevice(dev) { const i = S.rgb.devices.findIndex((x) => x.key === dev.key); if (i >= 0) S.rgb.devices[i] = dev; render(); }
async function applyColor() {
  try {
    const r = await api("/api/rgb/apply", { color: S.rgb.color });
    S.rgb.results = r.results;
    const failed = Object.entries(r.results).filter(([, v]) => !v.ok);
    toast(failed.length ? `Couldn't update ${failed.map(([k]) => k).join(", ")}.` : "Colour applied to every part.");
    render();
  } catch (e) { toast(e.message); }
}

// ---------------------------------------------------------------- start
api("/api/ping").then((r) => { $("versionLabel").textContent = `Version ${r.version}`; }).catch(() => {
  document.body.innerHTML = '<div style="padding:40px;font-family:Segoe UI,sans-serif"><h2>Conflict Guard needs to be opened from its own shortcut.</h2><p>Close this window and start Conflict Guard again.</p></div>';
});
render();
runScan();
