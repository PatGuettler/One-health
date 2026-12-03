"use strict";

const $ = (s, el = document) => el.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmt = (n) => Number(n).toLocaleString();

/* ---------- data access ----------
   Server mode: calls the FastAPI backend.
   Static mode (GitHub Pages): <body data-static-base="data/"> makes the same
   calls read precomputed JSON, and a vet's reviews are kept in this browser. */
const STATIC_BASE = document.body.dataset.staticBase;
const api = (path, opts) => (STATIC_BASE ? staticApi(path, opts) : serverApi(path, opts));
async function serverApi(path, opts) {
  const r = await fetch(path, opts);
  if (!r.ok) {
    let msg = await r.text();
    try { msg = JSON.parse(msg).detail || msg; } catch { /* plain text */ }
    throw Object.assign(new Error(msg), { status: r.status });
  }
  return r.json();
}
const LOCAL_KEY = "onehealth-demo-reviews";
let localReviews = {};
try { localReviews = JSON.parse(localStorage.getItem(LOCAL_KEY) || "{}") || {}; } catch { localReviews = {}; }
const saveLocal = () => { try { localStorage.setItem(LOCAL_KEY, JSON.stringify(localReviews)); } catch { /* private mode */ } };
const slug = (s) => String(s).toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
const jsonCache = {};
const getJSON = (rel) => (jsonCache[rel] ??= fetch(STATIC_BASE + rel).then((r) => {
  if (!r.ok) throw new Error(`${r.status} ${rel}`);
  return r.json();
}));
const CONF_RANK = { high: 0, medium: 1, low: 2 };
const withLocal = (c) => (localReviews[c.case_id] ? { ...c, ...localReviews[c.case_id] } : c);
async function staticApi(path, opts = {}) {
  const u = new URL(path, location.origin);
  const p = u.pathname.replace(/^\/api\//, "");
  const q = u.searchParams;
  let m;
  if (p === "overview") return getJSON("overview.json");
  if (p === "pipeline/examples") return getJSON("examples.json");
  if (p === "clinics") return getJSON("clinics.json");
  if (p === "outcomes") return getJSON("outcomes.json");
  if ((m = p.match(/^clinics\/([\w-]+)\/queue$/))) {
    const fromApp = OA_OFFLINE.store().cases.filter((c) => c.clinic_id === m[1]);
    return [...fromApp, ...(await getJSON(`queue/${m[1]}.json`))].map(withLocal).sort((a, b) =>
      (b.status === "suspected") - (a.status === "suspected") ||
      (b.case_id >= 900000) - (a.case_id >= 900000) ||
      CONF_RANK[a.confidence] - CONF_RANK[b.confidence] || a.case_id - b.case_id);
  }
  if ((m = p.match(/^cases\/(\d+)\/review$/))) {
    const body = JSON.parse(opts.body || "{}");
    localReviews[m[1]] = { status: body.decision, outcome: body.outcome ?? null, reviewed_at: new Date().toISOString() };
    saveLocal();
    return { case_id: Number(m[1]), ...localReviews[m[1]] };
  }
  if ((m = p.match(/^cases\/(\d+)\/report$/))) {
    const queue = [...OA_OFFLINE.store().cases, ...(await getJSON(`queue/${$("#clinic-select").value}.json`))];
    const c = withLocal(queue.find((x) => x.case_id === Number(m[1])));
    const report = structuredClone(c.report);
    if (c.outcome) report.event.outcome = c.outcome;
    return report;
  }
  if (p === "sponsor/signals") return getJSON("signals.json");
  if (p === "owner/index") return getJSON("owner.json");
  if (p === "sponsor/cases") {
    const all = await getJSON(`cases/${slug(q.get("product"))}.json`);
    return q.get("event") ? all.filter((c) => c.preferred === q.get("event")) : all;
  }
  if (p === "sponsor/lots") return getJSON(`lots/${slug(q.get("product"))}.json`);
  if (/^(app|link|me|dev)\//.test(p)) return OA_OFFLINE.route(p, q, opts, getJSON);
  throw new Error(`No static data for ${p}`);
}
if (STATIC_BASE) {
  const bar = document.createElement("div");
  bar.className = "static-bar";
  bar.innerHTML = `<a href="../">← One Health Signals</a>
    <span><a href="../owners/">Animal medicine lookup</a> · <button class="linkish" id="reset-reviews">Reset reviews</button></span>`;
  document.body.prepend(bar);
  $("#reset-reviews").addEventListener("click", () => {
    localReviews = {}; saveLocal();
    OA_OFFLINE.reset();
    try { localStorage.removeItem("onehealth-owner-session"); localStorage.removeItem("onehealth-owner-accounts"); } catch { /* private mode */ }
    if (loaded.review) loadQueue();
    if (loaded.ownerapp) location.reload();
  });
}

/* ---------- tabs ---------- */
const loaded = {};
document.querySelectorAll(".tabs button").forEach((b) =>
  b.addEventListener("click", () => showTab(b.dataset.tab)));
function showTab(name) {
  document.querySelectorAll(".tabs button").forEach((b) =>
    b.setAttribute("aria-selected", String(b.dataset.tab === name)));
  document.querySelectorAll(".tab").forEach((t) =>
    t.classList.toggle("active", t.id === `tab-${name}`));
  if (!loaded[name]) {
    loaded[name] = true;
    ({ overview, privacy, review, sponsor, ownerapp: () => ownerApp({ api, $, esc }) })[name]();
  }
  history.replaceState(null, "", `#${name}`);
}

/* ---------- tooltip ---------- */
const tip = $("#tooltip");
document.addEventListener("mousemove", (e) => {
  const t = e.target.closest("[data-tip]");
  if (!t) { tip.hidden = true; return; }
  tip.textContent = t.dataset.tip;
  tip.hidden = false;
  tip.style.left = Math.min(e.clientX + 12, innerWidth - 270) + "px";
  tip.style.top = e.clientY + 14 + "px";
});

/* ---------- overview ---------- */
async function overview() {
  const o = await api("/api/overview");
  const pending = o.cases.suspected || 0, confirmed = o.cases.confirmed || 0;
  const k = [
    ["Clinics", o.clinics, "independent practices"],
    ["Animals", o.patients, `${fmt(o.linked_patients)} linked across 2 clinics by hashed microchip`],
    ["Visits", o.visits, "free-text SOAP notes"],
    ["Doses recorded", o.doses, "the denominator voluntary reports lack"],
    ["Identifiers removed", o.redactions, `${o.leaks} leaks in the analytics store`, o.leaks === 0],
    ["Suspected cases", pending + confirmed + (o.cases.dismissed || 0),
      `${fmt(confirmed)} confirmed by vets · ${fmt(pending)} awaiting review`],
    ["Signals flagged", o.signals, "rate ratio lower bound > 1"],
  ];
  $("#kpis").innerHTML = k.map(([l, v, s, ok]) =>
    `<div class="kpi ${ok ? "ok" : ""}"><div class="v">${fmt(v)}</div><div class="l">${esc(l)}</div>
     <div class="s">${esc(s)}</div></div>`).join("");
  const x = o.extraction;
  const q = [
    ["Side-effect detection recall", `${Math.round(x.recall * 100)}%`, `${x.true_positives} of ${x.true_events} true mentions found`],
    ["Detection precision", `${Math.round(x.precision * 100)}%`, "vets confirm or dismiss every case"],
    ["Privacy leak scan", o.leaks === 0 ? "0 leaks" : `${o.leaks} leaks`, `${fmt(o.identifiers_checked)} known identifiers searched for`],
    ["Audit log", o.audit_chain_valid ? "Intact" : "BROKEN", "hash-chained record of every identity lookup"],
  ];
  $("#quality").innerHTML = q.map(([l, v, s]) =>
    `<div class="kpi"><div class="v">${esc(v)}</div><div class="l">${esc(l)}</div><div class="s">${esc(s)}</div></div>`).join("");
}

/* ---------- privacy ---------- */
const PII_LABELS = { OWNER: "Owner name", PET: "Pet name", VET: "Vet", CLINIC: "Clinic", FACILITY: "Facility",
  ADDRESS: "Address", CITY: "City", PHONE: "Phone", EMAIL: "Email", MICROCHIP: "Microchip", DATE: "Date (shifted)", ID: "Record ID" };
async function privacy() {
  const ex = await api("/api/pipeline/examples?n=3");
  const labels = new Set(ex.flatMap((e) => e.spans.map((s) => s.label)));
  $("#pii-legend").innerHTML = [...labels].map((l) => `<span class="pill">${esc(PII_LABELS[l] || l)}</span>`).join("");
  $("#examples").innerHTML = ex.map((e) => {
    let raw = "", pos = 0;
    for (const s of e.spans) {
      raw += esc(e.raw.slice(pos, s.start)) +
        `<mark class="pii" data-tip="${esc(PII_LABELS[s.label] || s.label)}">${esc(e.raw.slice(s.start, s.end))}</mark>`;
      pos = s.end;
    }
    raw += esc(e.raw.slice(pos));
    const red = esc(e.redacted)
      .replace(/\[([A-Z]+)\]/g, (m, l) => `<mark class="red" data-tip="${esc(PII_LABELS[l] || l)} removed">${m}</mark>`)
      .replace(/\b\d{4}-\d{2}-\d{2}\b/g, (m) => `<mark class="red" data-tip="Date shifted ${e.date_shift_days > 0 ? "+" : ""}${e.date_shift_days} days">${m}</mark>`);
    return `<div class="example"><div class="note"><h4>In the clinic (raw)</h4>${raw}</div>
      <div class="note"><h4>In the analytics tier</h4>${red}</div></div>`;
  }).join("");
}

/* ---------- vet review ---------- */
let OUTCOMES = [];
async function review() {
  OUTCOMES = await api("/api/outcomes");
  const clinics = await api("/api/clinics");
  const sel = $("#clinic-select");
  sel.innerHTML = clinics.map((c) => `<option value="${esc(c.clinic_id)}">${esc(c.name)}</option>`).join("");
  sel.addEventListener("change", loadQueue);
  loadQueue();
}
async function loadQueue() {
  const q = await api(`/api/clinics/${encodeURIComponent($("#clinic-select").value)}/queue`);
  const count = (s) => q.filter((c) => c.status === s).length;
  $("#queue-stats").innerHTML = `<span class="pill">${count("suspected")} awaiting review</span>
    <span class="pill">${count("confirmed")} confirmed</span><span class="pill">${count("dismissed")} dismissed</span>`;
  queueCases = q;
  renderQueue();
}
let queueCases = [], queueSource = "all";
function renderQueue() {
  const q = queueCases;
  const counts = {};
  for (const c of q) counts[c.source || "note"] = (counts[c.source || "note"] || 0) + 1;
  const order = ["note", "lab", "vital", "diagnosis", "document", "linked_user"].filter((s) => counts[s]);
  if (queueSource !== "all" && !counts[queueSource]) queueSource = "all";
  $("#src-filter").innerHTML = [["all", "All", q.length], ...order.map((s) => [s, SOURCE[s], counts[s]])]
    .map(([s, label, n]) => `<button type="button" data-src="${s}" aria-pressed="${s === queueSource}">${esc(label)}<span class="n">${n}</span></button>`).join("");
  const shown = queueSource === "all" ? q : q.filter((c) => (c.source || "note") === queueSource);
  $("#queue").innerHTML = shown.slice(0, 60).map(caseCard).join("") ||
    `<p class="meta">No suspected cases for this clinic.</p>`;
}
document.addEventListener("click", (e) => {
  const b = e.target.closest("#src-filter button");
  if (!b) return;
  queueSource = b.dataset.src;
  renderQueue();
});
const SOURCE = { note: "Visit note", lab: "Lab result", vital: "Vital sign", diagnosis: "Diagnosis",
  document: "Document", linked_user: "Owner app" };
function sourceLabel(c) {
  const kind = c.record_kind || "note";
  if (c.source === "linked_user") {
    const role = kind.split(":")[1] || "owner";
    return `Reported by the ${role === "other_vet" ? "other vet" : role} in the owner app`;
  }
  if (kind.startsWith("document:")) return kind.split(":")[1].replace(/^\w/, (x) => x.toUpperCase()) + " document";
  if (kind.startsWith("vital:")) return { "vital:weight_kg": "Weight", "vital:temp_c": "Temperature" }[kind] || "Vital sign";
  return SOURCE[c.source || "note"] || "Record";
}
function recordText(c) {
  if (c.record_kind === "lab") {
    try { const r = JSON.parse(c.raw_note); return `${r.test} ${r.value} ${r.unit} (reference ${r.low}–${r.high})`; } catch { /* plain */ }
  }
  if (c.record_kind === "vital:weight_kg") return `Weight ${c.raw_note} kg`;
  if (c.record_kind === "vital:temp_c") return `Temperature ${c.raw_note} °C`;
  return c.raw_note;
}
function caseCard(c) {
  const done = c.status !== "suspected";
  const opts = OUTCOMES.map((o) => `<option ${o === c.outcome ? "selected" : ""}>${esc(o)}</option>`).join("");
  return `<div class="case ${done ? "done" : ""}" id="case-${c.case_id}">
    <div class="case-head">
      <div><div class="case-title">${esc(c.patient_name)} · ${esc(c.preferred)} after ${esc(c.product)}</div>
        <div class="meta"><span class="src src-${esc(c.source || "note")}">${esc(sourceLabel(c))}</span>
          ${esc(c.patient_id)} · owner ${esc(c.owner)} · ${esc(c.visit_date)} ·
          ${esc(c.days_since_dose)} days after dose · lot ${esc(c.lot)}</div></div>
      <div><span class="badge ${c.confidence}" data-tip="How strongly the note ties the event to the drug">${esc(c.confidence)} confidence</span>
        ${done ? ` <span class="status-${c.status}">${c.status === "confirmed" ? "✓ Confirmed" : "Dismissed"}</span>` : ""}</div>
    </div>
    <div class="quote">${esc(c.sentence)}</div>
    <div class="actions">
      <label class="meta">Outcome <select data-outcome>${opts}</select></label>
      <button class="btn primary" data-act="confirmed">Confirm</button>
      <button class="btn" data-act="dismissed">Dismiss</button>
      <button class="btn" data-report>Draft report</button>
    </div>
    <details><summary>${(c.source || "note") === "note" ? "Full note" : "Full record"}</summary><div class="note">${esc(recordText(c))}</div></details>
  </div>`;
}
$("#queue").addEventListener("click", async (e) => {
  const card = e.target.closest(".case"); if (!card) return;
  const id = card.id.replace("case-", "");
  if (e.target.dataset.act) {
    const outcome = $("[data-outcome]", card).value;
    await api(`/api/cases/${id}/review`, { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ decision: e.target.dataset.act, outcome: e.target.dataset.act === "confirmed" ? outcome : null }) });
    loaded.sponsor = false; loaded.overview = false;
    loadQueue();
  } else if ("report" in e.target.dataset) {
    const r = await api(`/api/cases/${id}/report`);
    const dl = (o) => Object.entries(o).map(([k, v]) => `<dt>${esc(k.replaceAll("_", " "))}</dt><dd>${esc(v)}</dd>`).join("");
    $("#report-body").innerHTML = `<h3>${esc(r.title)}</h3><div class="draft-banner">${esc(r.status)}</div>
      <dl class="report"><dt><b>Product</b></dt><dd></dd>${dl(r.product)}<dt><b>Animal</b></dt><dd></dd>${dl(r.animal)}
      <dt><b>Event</b></dt><dd></dd>${dl(r.event)}<dt>source sentence (from the note)</dt><dd>${esc(r.narrative_source)}</dd>
      <dt>submit to</dt><dd>${esc(r.submit_to.join(" · "))}</dd></dl>`;
    $("#report-dialog").showModal();
  }
});

/* ---------- sponsor ---------- */
let SIG = null, currentProduct = null;
async function sponsor() {
  SIG = await api("/api/sponsor/signals");
  $("#product-chips").innerHTML = SIG.products.map((p) =>
    `<button role="tab" data-p="${esc(p.product)}">${esc(p.product)}${p.n_signals ? `<span class="n">▲ ${p.n_signals}</span>` : ""}</button>`).join("");
  $("#product-chips").onclick = (e) => { const b = e.target.closest("button"); if (b) selectProduct(b.dataset.p); };
  selectProduct(currentProduct || SIG.products[0].product);
}
async function selectProduct(name) {
  currentProduct = name;
  document.querySelectorAll("#product-chips button").forEach((b) => b.setAttribute("aria-selected", String(b.dataset.p === name)));
  const p = SIG.products.find((x) => x.product === name);
  $("#product-summary").textContent = `${p.drug_class} · ${p.route} · ${p.indication} · ${fmt(p.exposed_visits)} visits after a dose vs ${fmt(SIG.comparator_visits)} comparable undosed rechecks`;
  const max = Math.max(...p.events.map((e) => Math.max(e.rate_per_1000, e.background_per_1000)), 1);
  $("#signals").innerHTML = `<thead><tr><th>Event</th><th class="num">Cases / dosed</th><th class="num">Rate /1,000</th>
    <th class="num">Background /1,000</th><th class="bars">Comparison</th><th class="num">Rate ratio (95% CI)</th>
    <th class="num">Vet-confirmed</th><th>Flag</th></tr></thead><tbody>` +
    p.events.map((e) => `<tr class="clickable ${e.signal ? "signal" : ""}" data-ev="${esc(e.event)}">
      <td>${esc(e.event)}<div class="meta">${esc(e.soc)}${e.unit && e.unit !== "visits" ? ` · per ${esc(e.unit.replace(/s$/, ""))}` : ""}</div></td>
      <td class="num">${e.exposed_cases} / ${fmt(e.exposed_n)}</td>
      <td class="num">${e.rate_per_1000}</td><td class="num">${e.background_per_1000}</td>
      <td class="bars"><div class="bar exposed" style="width:${(100 * e.rate_per_1000) / max}%"
          data-tip="After ${esc(name)}: ${e.rate_per_1000} per 1,000 (${e.exposed_cases} of ${e.exposed_n})"></div>
        <div class="bar bg" style="width:${(100 * e.background_per_1000) / max}%"
          data-tip="Background: ${e.background_per_1000} per 1,000 (${e.background_cases} of ${e.background_n})"></div></td>
      <td class="num">${e.rr} (${e.ci_low}–${e.ci_high})</td>
      <td class="num">${e.confirmed}${e.pending_review ? ` <span class="meta">+${e.pending_review} pending</span>` : ""}</td>
      <td>${e.signal ? `<span class="status-critical">▲ Signal</span>` : `<span class="meta">-</span>`}</td></tr>`).join("") + "</tbody>";
  $("#signals").onclick = (ev) => { const tr = ev.target.closest("tr[data-ev]"); if (tr) loadCases(name, tr.dataset.ev); };
  const first = p.events.find((e) => e.signal) || p.events[0];
  loadCases(name, first.event);
  const lots = await api(`/api/sponsor/lots?product=${encodeURIComponent(name)}`);
  $("#lots").innerHTML = `<thead><tr><th>Lot</th><th class="num">Doses</th><th class="num">Cases</th><th class="num">/1,000</th></tr></thead><tbody>` +
    lots.map((l) => `<tr><td>${esc(l.lot)}</td><td class="num">${l.doses}</td><td class="num">${l.cases}</td>
      <td class="num">${l.doses ? Math.round((1000 * l.cases) / l.doses) : 0}</td></tr>`).join("") + "</tbody>";
}
async function loadCases(product, event) {
  document.querySelectorAll("#signals tr[data-ev]").forEach((tr) => tr.classList.toggle("selected", tr.dataset.ev === event));
  const cs = await api(`/api/sponsor/cases?product=${encodeURIComponent(product)}&event=${encodeURIComponent(event)}`);
  $("#cases-title").textContent = `De-identified cases: ${event} after ${product} (${cs.length})`;
  $("#cases").innerHTML = cs.slice(0, 25).map((c) => `<div class="mini-case">
    <div><b>${esc(c.breed)}</b> · ${esc(c.sex)} · ${esc(c.age_years)} y · ${esc(c.region)} · lot ${esc(c.lot)} ·
      ${esc(c.days_since_dose)} d after dose · ${esc(sourceLabel(c))} · <span class="${c.status === "confirmed" ? "status-confirmed" : "meta"}">
      ${c.status === "confirmed" ? "✓ vet-confirmed" : "awaiting vet review"}</span>${c.outcome ? ` · ${esc(c.outcome)}` : ""}</div>
    <div class="meta">“${esc(c.sentence)}”</div></div>`).join("") || `<p class="meta">No cases.</p>`;
}

document.addEventListener("owner-report", () => { loaded.sponsor = false; if (loaded.review) loadQueue(); });

const TABS = ["overview", "privacy", "review", "sponsor", "ownerapp"];
showTab(TABS.includes(location.hash.slice(1)) ? location.hash.slice(1) : "overview");
addEventListener("hashchange", () => {
  const t = location.hash.slice(1);
  if (TABS.includes(t)) showTab(t);
});
