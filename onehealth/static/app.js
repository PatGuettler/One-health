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
  if ((m = p.match(/^clinics\/([\w-]+)\/patients$/))) return getJSON(`patients/${m[1]}.json`);
  if ((m = p.match(/^clinics\/([\w-]+)\/patients\/([\w-]+)$/))) {
    const c = (await getJSON(`chart/${m[1]}/${[...m[2]].reduce((n, ch) => n + ch.charCodeAt(0), 0) % 8}.json`))[m[2]];
    if (!c) throw new Error("No such patient");
    return { ...c, flagged: c.flagged.map(withLocal) };
  }
  if (p === "review/reasons") return getJSON("reasons.json");
  if ((m = p.match(/^episodes\/([\w-]+)\/review$/))) {
    const body = JSON.parse(opts.body || "{}");
    const at = new Date().toISOString();
    for (const d of body.decisions) {
      if (d.decision === "dismissed" && !d.reason) throw Object.assign(new Error("Pick a reason"), { status: 400 });
      const c = [...queueCases, ...ptCases].find((x) => x.case_id === d.case_id) || {};
      let comment = d.comment;
      for (const [w, tag] of [[c.patient_name, "[PET]"], ...String(c.owner || "").split(" ").map((x) => [x, "[OWNER]"])]) {
        if (comment && w) comment = comment.replace(new RegExp(`\\b${w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}\\b`, "gi"), tag);
      }
      localReviews[d.case_id] = { status: d.decision, outcome: d.decision === "confirmed" ? body.outcome : null,
        reason: d.reason || null, comment: comment || null, reviewed_at: at };
    }
    saveLocal();
    return { episode: m[1] };
  }
  if (p === "feedback") {
    const f = structuredClone(await getJSON("feedback.json"));
    const label = Object.fromEntries((await getJSON("reasons.json")).map((r) => [r.reason, r.label]));
    for (const [id, r] of Object.entries(localReviews)) {
      f.reviewed += 1;
      if (r.status !== "dismissed" || !r.reason) continue;
      f.not_related += 1;
      f.reasons.find((x) => x.reason === r.reason).n += 1;
      const c = queueCases.find((x) => x.case_id === Number(id));
      if (r.comment && c) f.comments.unshift({ event: c.preferred, product: c.product, source: c.source, reason: label[r.reason], comment: r.comment });
    }
    f.comments = f.comments.slice(0, 8);
    return f;
  }
  if ((m = p.match(/^cases\/(\d+)\/review$/))) {
    const body = JSON.parse(opts.body || "{}");
    localReviews[m[1]] = { status: body.decision, outcome: body.outcome ?? null, reviewed_at: new Date().toISOString() };
    saveLocal();
    return { case_id: Number(m[1]), ...localReviews[m[1]] };
  }
  if ((m = p.match(/^cases\/(\d+)\/report$/))) {
    const cids = [...new Set([$("#clinic-select").value, $("#pt-clinic").value].filter(Boolean))];
    const queue = [...OA_OFFLINE.store().cases, ...(await Promise.all(cids.map((cid) => getJSON(`queue/${cid}.json`)))).flat()];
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
/* where the public site lives: next to the app on GitHub Pages, under /site/ on our server */
const HOME = STATIC_BASE ? "../" : "/site/";
const LOGIN = HOME + "login/";

/* ---------- tabs ---------- */
const loaded = {};
document.querySelectorAll(".tabs button").forEach((b) =>
  b.addEventListener("click", () => showTab(b.dataset.tab)));
const ROLE = currentRole();
if (!ROLE) location.replace(LOGIN);
function showTab(name) {
  if (ROLE && !ROLE.tabs.includes(name)) name = ROLE.start;
  document.querySelectorAll(".tabs button").forEach((b) =>
    b.setAttribute("aria-selected", String(b.dataset.tab === name)));
  document.querySelectorAll(".tab").forEach((t) =>
    t.classList.toggle("active", t.id === `tab-${name}`));
  if (!loaded[name]) {
    loaded[name] = true;
    ({ overview, privacy, review, sponsor, patients, ownerapp: startOwnerApp,
       products: () => embed("products", "products/"), symptoms: () => embed("symptoms", symptomsUrl()),
       org: () => orgView({ api, $, esc, fmt, section: ROLE?.section }) })[name]();
  }
  history.replaceState(null, "", `#${name}`);
}
async function startOwnerApp() {
  let demo = null;
  if (ROLE?.demo && !lsGet("onehealth-owner-session", null)) {
    $("#oa-screen").innerHTML = `<p class="meta">Signing in…</p>`;
    demo = await demoOwnerSignIn(api, ROLE.demo);
  }
  ownerApp({ api, $, esc, demo, onSignOut: ROLE?.demo ? logOut : null });
}
/* the public product and symptom searches, shown inside the app for signed-in owners */
function embed(tab, path) {
  const fr = $(`#tab-${tab} iframe`);
  fr.src = HOME + path;
  const fit = () => { try { fr.style.height = fr.contentDocument.documentElement.scrollHeight + "px"; } catch { /* other origin */ } };
  fr.addEventListener("load", () => {
    fit();
    try { new ResizeObserver(fit).observe(fr.contentDocument.body); } catch { setInterval(fit, 800); }
  });
}
function symptomsUrl() {
  const pet = lsGet("onehealth-demo-pet", null);
  const sp = { canine: "dog", feline: "cat", equine: "horse" }[String(pet?.species || "").toLowerCase()];
  return "owners/" + (sp ? `?animal=${sp}` : "");
}
function logOut() {
  lsPut(ROLE_KEY, null);
  try { localStorage.removeItem("onehealth-owner-session"); } catch { /* private mode */ }
  location.href = HOME;
}
/* the signed-in account: only its own sections, its name, and Log out */
(function account() {
  $("#home-link").href = HOME;
  if (!ROLE) return;
  document.title = `${ROLE.who} · One Health Signals`;
  document.body.classList.add(`as-${ROLE.id}`);
  if (ROLE.demo) document.body.classList.add("solo");
  document.querySelectorAll(".tabs button").forEach((b) => {
    b.hidden = !ROLE.tabs.includes(b.dataset.tab);
    if (b.dataset.tab === "ownerapp" && ROLE.demo) b.textContent = ROLE.demo === "owner" ? "My pets" : "Pets I care for";
  });
  if (ROLE.tabs.length === 1) $(".tabs").hidden = true;
  $("#me").innerHTML = `<span class="me-ic">${icon(ROLE.icon)}</span>
    <span class="me-who"><b>${esc(ROLE.who)}</b><small>${esc(ROLE.title)} · ${esc(ROLE.where)}</small></span>
    <button class="btn ghost small" id="logout">Log out</button>`;
  $("#logout").addEventListener("click", logOut);
})();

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

/* ---------- patients & clients: search the clinic's own records ---------- */
let PT = [], ptCur = null;
const age = (born) => {
  if (!born) return "";
  const y = (Date.now() - new Date(born)) / 3.156e10;
  return y < 1 ? `${Math.max(1, Math.round(y * 12))} mo` : `${Math.floor(y)} yr`;
};
const digits = (s) => String(s || "").replace(/\D/g, "");
async function patients() {
  const clinics = await api("/api/clinics");
  const sel = $("#pt-clinic");
  sel.innerHTML = clinics.filter((c) => !ROLE?.clinic || c.clinic_id === ROLE.clinic)
    .map((c) => `<option value="${esc(c.clinic_id)}">${esc(c.name)}</option>`).join("");
  $("#pt-clinic-wrap").hidden = sel.options.length < 2;
  const load = async () => {
    $("#pt-list").innerHTML = `<p class="meta">Loading…</p>`; $("#pt-chart").innerHTML = "";
    PT = (await api(`/api/clinics/${encodeURIComponent(sel.value)}/patients`)).map((p) => ({
      ...p, hay: ` ${[p.name, p.owner, p.email, p.id, p.chip, p.breed, p.species].join(" ")} `.toLowerCase(), tel: digits(p.phone) }));
    findPatients();
  };
  sel.addEventListener("change", load);
  $("#pt-q").addEventListener("input", () => findPatients());
  $("#pt-list").addEventListener("click", (e) => { const b = e.target.closest("[data-pid]"); if (b) openChart(b.dataset.pid); });
  $("#pt-chart").addEventListener("click", (e) => {
    if (e.target.closest("[data-back]")) { document.body.classList.remove("pt-open"); ptCur = null; findPatients(); }
    if (e.target.closest("[data-to-review]")) scrollBelowHeader($("#pt-review .ep:not(.done)"), "smooth");
  });
  await load();
  $("#pt-q").focus();
}
function findPatients() {
  const q = $("#pt-q").value.trim().toLowerCase();
  const words = q.split(/\s+/).filter(Boolean);
  let r = PT.filter((p) => words.every((w) => p.hay.includes(" " + w) || p.hay.includes(w) && w.length > 2
    || (digits(w).length >= 3 && p.tel.includes(digits(w)))));
  if (!words.length) r = [...r].sort((a, b) => b.to_review - a.to_review || String(b.last_visit).localeCompare(String(a.last_visit)));
  else r.sort((a, b) => (b.name.toLowerCase().startsWith(words[0]) - a.name.toLowerCase().startsWith(words[0])) || a.name.localeCompare(b.name));
  const shown = r.slice(0, 60);
  $("#pt-count").textContent = words.length ? `${fmt(r.length)} match${r.length === 1 ? "" : "es"}${r.length > 60 ? ", showing 60" : ""}`
    : `${fmt(PT.length)} patients. Animals waiting for review first.`;
  const hl = (t) => !words.length ? esc(t) : esc(t).replace(new RegExp(`(${words.map((w) => w.replace(/[^\w@.]/g, "").replace(/\./g, "\\.")).filter(Boolean).join("|")})`, "gi"), "<mark>$1</mark>");
  $("#pt-list").innerHTML = shown.length ? shown.map((p) => `<button class="pt-row${p.id === ptCur ? " on" : ""}" data-pid="${esc(p.id)}" role="option" aria-selected="${p.id === ptCur}">
      <span class="pt-name">${hl(p.name)} <small>${esc([p.species, p.breed].filter(Boolean).join(" · "))}</small></span>
      <span class="pt-owner">${hl(p.owner)} · ${hl(p.phone)}</span>
      <span class="pt-meta">${hl(p.id)}${p.last_visit ? ` · last seen ${esc(p.last_visit)}` : ""}</span>
      ${p.to_review ? `<span class="pt-flag">${p.to_review} to review</span>` : ""}</button>`).join("")
    : `<p class="meta">No pet or client matches “${esc(q)}”.</p>`;
}
let ptCases = [];
function scrollBelowHeader(el, behavior = "auto") {
  if (!el) return;
  const bars = [...document.querySelectorAll("header, .tabs")].filter((x) => ["sticky", "fixed"].includes(getComputedStyle(x).position));
  const top = Math.max(0, ...bars.map((x) => x.getBoundingClientRect().bottom));
  window.scrollTo({ top: el.getBoundingClientRect().top + scrollY - top - 12, behavior });
}
async function openChart(pid, flash = null) {
  ptCur = pid;
  document.querySelectorAll(".pt-row").forEach((b) => b.classList.toggle("on", b.dataset.pid === pid));
  document.body.classList.add("pt-open");
  const box = $("#pt-chart");
  box.innerHTML = `<p class="meta">Opening…</p>`;
  const cid = $("#pt-clinic").value;
  const [c, q] = await Promise.all([api(`/api/clinics/${encodeURIComponent(cid)}/patients/${encodeURIComponent(pid)}`),
    api(`/api/clinics/${encodeURIComponent(cid)}/queue`),
    OUTCOMES.length ? null : Promise.all([api("/api/outcomes"), api("/api/review/reasons")]).then(([o, r]) => { OUTCOMES = o; REASONS = r; })]);
  if (ptCur !== pid) return;
  ptCases = q.filter((x) => x.patient_id === pid);
  const open = c.flagged.filter((f) => f.status === "suspected");
  const STATUS = { suspected: "To review", confirmed: "Reported", dismissed: "Not related" };
  const w = c.vitals.weight_kg, t = c.vitals.temp_c;
  box.innerHTML = `<button class="linkish pt-back" data-back>‹ All patients</button>
    <div class="pt-head">
      <div><h2>${esc(c.name)}</h2>
        <p class="meta">${esc([c.species, c.breed, c.sex, c.born && `${age(c.born)} (born ${c.born})`].filter(Boolean).join(" · "))}</p>
        <p class="meta">${esc(c.id)}${c.chip ? ` · Microchip ${esc(c.chip)}` : ""}</p></div>
      ${open.length ? (() => { const n = new Set(open.map((f) => f.episode)).size; return `<button class="btn primary" data-to-review>${n} case${n === 1 ? "" : "s"} to review ↓</button>`; })() : ""}
    </div>
    ${ptCases.length ? `<section class="pt-review" id="pt-review"><h3>${open.length ? "To review" : "Reviewed"}</h3>
      ${episodes(ptCases).sort((a, b) => b.pending - a.pending).map((e) => episodeCard(e, flash && flash.ep === e.ep ? flash.text : "")).join("")}</section>` : ""}
    <div class="pt-cards">
      <div class="pt-card"><h3>Client</h3><b>${esc(c.client.name)}</b>
        <a href="tel:${esc(digits(c.client.phone))}">${esc(c.client.phone)}</a>
        <a href="mailto:${esc(c.client.email)}">${esc(c.client.email)}</a><span class="meta">${esc(c.client.address)}</span></div>
      <div class="pt-card"><h3>Latest vitals</h3>
        ${w ? `<span>Weight <b>${esc(w.value)} kg</b> <small class="meta">${esc(w.date)}</small></span>` : ""}
        ${t ? `<span>Temperature <b>${esc(t.value)} °C</b> <small class="meta">${esc(t.date)}</small></span>` : ""}
        ${!w && !t ? `<span class="meta">None recorded</span>` : ""}</div>
      <div class="pt-card"><h3>Owner app</h3>${c.linked.length ? c.linked.map((l) =>
          `<span><b>${esc(l.role[0].toUpperCase() + l.role.slice(1))}</b> · ${esc(l.contact)}</span>`).join("")
        : `<span class="meta">No one linked yet</span>`}</div>
    </div>
    <h3>Medicines</h3>
    ${c.medicines.length ? `<table class="pt-table"><tr><th>Medicine</th><th>Lot</th><th>Given</th></tr>${c.medicines.map((m) =>
      `<tr><td>${esc(m.product)}</td><td>${esc(m.lot || "")}</td><td>${esc(m.date)}</td></tr>`).join("")}</table>` : `<p class="meta">None on record.</p>`}
    <h3>Possible reactions</h3>
    ${c.flagged.length ? `<table class="pt-table"><tr><th>Reaction</th><th>Medicine</th><th>Date</th><th></th></tr>${c.flagged.map((f) =>
      `<tr><td>${esc(f.event)}</td><td>${esc(f.product)}</td><td>${esc(f.date || "")}</td><td><span class="pt-st st-${esc(f.status)}">${STATUS[f.status] || esc(f.status)}</span></td></tr>`).join("")}</table>`
      : `<p class="meta">Nothing flagged.</p>`}
    ${c.labs_out_of_range.length ? `<h3>Labs out of range</h3><table class="pt-table"><tr><th>Test</th><th>Result</th><th>Range</th><th>Date</th></tr>${c.labs_out_of_range.map((l) =>
      `<tr><td>${esc(l.test)}</td><td><b class="lab-${l.flag}">${esc(l.value)} ${esc(l.unit)} ${l.flag === "high" ? "↑" : "↓"}</b></td><td>${esc(l.range)}</td><td>${esc(l.date)}</td></tr>`).join("")}</table>` : ""}
    <h3>Visits</h3>
    ${c.visits.map((v, i) => `<details class="pt-visit" ${i === 0 ? "open" : ""}><summary>${esc(v.date)}</summary><pre>${esc(v.note)}</pre></details>`).join("") || `<p class="meta">No visits.</p>`}
    ${c.notes.length ? `<h3>Other records</h3>${c.notes.map((n) => `<p class="pt-note"><span class="meta">${esc(n.date)} · ${esc(n.kind)}</span><br>${esc(n.text)}</p>`).join("")}` : ""}`;
  document.querySelectorAll("#pt-review .ep").forEach(refreshCard);
  const pt = PT.find((x) => x.id === pid);
  if (pt) { pt.to_review = new Set(open.map((f) => f.episode)).size; findPatients(); }
  if (flash) scrollBelowHeader($(`#pt-review .ep[data-ep="${CSS.escape(flash.ep)}"]`));
  else if (matchMedia("(max-width: 900px)").matches) window.scrollTo({ top: 0 });
}

/* ---------- vet review ---------- */
let OUTCOMES = [];
async function review() {
  [OUTCOMES, REASONS] = await Promise.all([api("/api/outcomes"), api("/api/review/reasons")]);
  const clinics = await api("/api/clinics");
  const sel = $("#clinic-select");
  sel.innerHTML = clinics.filter((c) => !ROLE?.clinic || c.clinic_id === ROLE.clinic)
    .map((c) => `<option value="${esc(c.clinic_id)}">${esc(c.name)}</option>`).join("");
  if (ROLE?.clinic) sel.closest("label").hidden = true;
  sel.addEventListener("change", loadQueue);
  loadQueue();
  loadFeedback();
}
let REASONS = [];
let queueCases = [], queueSource = "all";
const drafts = {};          // episode -> {case_id: {decision, reason, comment}} while the vet decides
async function loadQueue() {
  queueCases = await api(`/api/clinics/${encodeURIComponent($("#clinic-select").value)}/queue`);
  renderQueue();
}
function episodes(q) {
  const m = new Map();
  for (const c of q) {
    const k = c.episode || `case-${c.case_id}`;
    if (!m.has(k)) m.set(k, []);
    m.get(k).push(c);
  }
  return [...m].map(([ep, cases]) => ({ ep, cases, pending: cases.some((c) => c.status === "suspected") }));
}
function renderHeader(eps) {
  const n = (f) => eps.filter(f).length;
  const pl = (k, one, many) => `${fmt(k)} ${k === 1 ? one : many}`;
  $("#queue-stats").innerHTML = `<span class="pill">${pl(n((e) => e.pending), "animal", "animals")} awaiting review</span>
    <span class="pill">${pl(n((e) => !e.pending && e.cases.some((c) => c.status === "confirmed")), "report", "reports")} approved</span>
    <span class="pill">${n((e) => !e.pending && e.cases.every((c) => c.status === "dismissed"))} not related</span>`;
  const counts = {};
  for (const e of eps) for (const s of new Set(e.cases.map((c) => c.source || "note"))) counts[s] = (counts[s] || 0) + 1;
  const order = ["note", "lab", "vital", "diagnosis", "document", "linked_user"].filter((s) => counts[s]);
  if (queueSource !== "all" && !counts[queueSource]) queueSource = "all";
  $("#src-filter").innerHTML = [["all", "All", eps.length], ...order.map((s) => [s, SOURCE[s], counts[s]])]
    .map(([s, label, k]) => `<button type="button" data-src="${s}" aria-pressed="${s === queueSource}">${esc(label)}<span class="n">${k}</span></button>`).join("");
}
function renderQueue() {
  const eps = episodes(queueCases);
  renderHeader(eps);
  const shown = queueSource === "all" ? eps : eps.filter((e) => e.cases.some((c) => (c.source || "note") === queueSource));
  $("#queue").innerHTML = shown.slice(0, 40).map((e) => episodeCard(e)).join("") ||
    `<p class="meta">No suspected cases for this clinic.</p>`;
  document.querySelectorAll("#queue .ep").forEach(refreshCard);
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
const uniq = (xs) => [...new Set(xs)];
const PLURAL_SRC = { note: "visit notes", lab: "lab results", vital: "vital signs", diagnosis: "diagnoses",
  document: "documents", linked_user: "owner-app reports" };
function draftFor(ep, cases) {
  if (!drafts[ep]) {
    drafts[ep] = {};
    for (const c of cases) {
      drafts[ep][c.case_id] = c.status === "suspected" ? {} :
        { decision: c.status, reason: c.reason || (c.status === "dismissed" ? "" : undefined), comment: c.comment || "" };
    }
  }
  return drafts[ep];
}
function episodeCard({ ep, cases, pending }, flash = "") {
  const c0 = cases[0];
  const d = draftFor(ep, cases);
  const outcome = cases.find((c) => c.outcome)?.outcome;
  const opts = OUTCOMES.map((o) => `<option ${o === outcome ? "selected" : ""}>${esc(o)}</option>`).join("");
  const reasonOpts = (sel) => `<option value="">Why not related?</option>` +
    REASONS.map((r) => `<option value="${esc(r.reason)}" ${r.reason === sel ? "selected" : ""}>${esc(r.label)}</option>`).join("");
  const evidence = [];
  for (const c of cases) if (!evidence.some((x) => x.sentence === c.sentence)) evidence.push(c);
  const meds = uniq(cases.map((c) => c.product)), rx = uniq(cases.map((c) => c.preferred));
  const nApproved = cases.filter((c) => c.status === "confirmed").length;
  const status = pending ? "" : nApproved
    ? `<span class="status-confirmed">✓ Report approved</span>` : `<span class="status-dismissed">Not related</span>`;
  return `<div class="case ep ${pending ? "" : "done"}" data-ep="${esc(ep)}">
    <div class="case-head">
      <div><div class="case-title">${esc(c0.patient_name)} · ${esc(c0.visit_date)}</div>
        <div class="meta">${esc(c0.patient_id)} · owner ${esc(c0.owner)} ·
          ${meds.length} medicine${meds.length > 1 ? "s" : ""} · ${rx.length} reaction${rx.length > 1 ? "s" : ""}</div></div>
      <div>${status}</div>
    </div>
    ${flash ? `<div class="flash" role="status">${esc(flash)}</div>` : ""}
    ${evidence.map((c) => `<div class="quote"><span class="src src-${esc(c.source || "note")}">${esc(sourceLabel(c))}</span> ${esc(c.sentence)}</div>`).join("")}
    <table class="pairs"><thead><tr><th>Reaction</th><th>Medicine</th><th>Related?</th></tr></thead><tbody>
    ${cases.map((c) => {
      const x = d[c.case_id] || {};
      return `<tr data-case="${c.case_id}">
        <td><b>${esc(c.preferred)}</b><div class="meta">${esc(c.soc)}</div></td>
        <td>${esc(c.product)}<div class="meta">${esc(c.days_since_dose)} days after dose · lot ${esc(c.lot)} ·
          <span class="badge ${c.confidence}" data-tip="How strongly the record ties the reaction to the medicine">${esc(c.confidence)}</span></div></td>
        <td><div class="seg" role="group" aria-label="${esc(c.preferred)} after ${esc(c.product)}">
          <button type="button" data-dec="confirmed" aria-pressed="${x.decision === "confirmed"}">Related</button>
          <button type="button" data-dec="dismissed" aria-pressed="${x.decision === "dismissed"}">Not related</button></div>
          <div class="why" ${x.decision === "dismissed" ? "" : "hidden"}>
            <select data-reason aria-label="Reason">${reasonOpts(x.reason)}</select>
            <input data-comment maxlength="500" placeholder="What did we get wrong? (optional)" value="${esc(x.comment || "")}">
          </div></td></tr>`;
    }).join("")}
    </tbody></table>
    <div class="actions">
      ${cases.length > 1 ? `<button class="linkish" data-all>All related</button>` : ""}
      <label class="meta">Outcome <select data-outcome>${opts}</select></label>
      <button class="btn primary" data-send>Approve</button>
      <button class="btn" data-report>Preview report</button>
      <span class="meta" data-hint></span>
    </div>
    <details><summary>${cases.every((c) => (c.source || "note") === "note") ? "Full note" : "Full record"}</summary>
      ${uniq(cases.map((c) => recordText(c))).map((t) => `<div class="note">${esc(t)}</div>`).join("")}</details>
  </div>`;
}
const casesOf = (card) => (card.closest("#pt-review") ? ptCases : queueCases)
  .filter((c) => (c.episode || `case-${c.case_id}`) === card.dataset.ep);
function refreshCard(card) {
  const ep = card.dataset.ep, d = drafts[ep] || {};
  const cases = casesOf(card);
  const undecided = cases.filter((c) => !d[c.case_id]?.decision).length;
  const noReason = cases.filter((c) => d[c.case_id]?.decision === "dismissed" && !d[c.case_id].reason).length;
  const rel = cases.filter((c) => d[c.case_id]?.decision === "confirmed");
  const btn = $("[data-send]", card), hint = $("[data-hint]", card);
  btn.disabled = undecided > 0 || noReason > 0;
  const done = cases.every((c) => c.status !== "suspected");
  btn.textContent = rel.length ? (done ? "Update report" : "Approve & send to FDA and maker")
    : undecided ? "Approve" : "Save: not related";
  hint.textContent = undecided ? `${undecided} to decide` : noReason ? "Pick a reason for each “not related”"
    : rel.length ? `One report: ${uniq(rel.map((c) => c.product)).join(" + ")} → ${uniq(rel.map((c) => c.preferred)).join(", ")}`
    : "Nothing is sent";
}
const CARD = "#queue .ep, #pt-review .ep";
document.addEventListener("click", async (e) => {
  const card = e.target.closest(CARD); if (!card) return;
  const ep = card.dataset.ep, d = drafts[ep];
  const dec = e.target.closest("[data-dec]");
  if (dec) {
    const tr = dec.closest("tr"), id = tr.dataset.case;
    d[id] = { ...(d[id] || {}), decision: dec.dataset.dec };
    tr.querySelectorAll("[data-dec]").forEach((b) => b.setAttribute("aria-pressed", String(b === dec)));
    $(".why", tr).hidden = dec.dataset.dec !== "dismissed";
    if (dec.dataset.dec === "dismissed") $("[data-reason]", tr).focus();
    refreshCard(card);
  } else if ("all" in e.target.dataset) {
    card.querySelectorAll('[data-dec="confirmed"]').forEach((b) => b.click());
  } else if ("send" in e.target.dataset) {
    const outcome = $("[data-outcome]", card).value;
    const decisions = Object.entries(d).map(([case_id, x]) => ({ case_id: Number(case_id), decision: x.decision,
      reason: x.decision === "dismissed" ? x.reason : null, comment: x.decision === "dismissed" ? (x.comment || null) : null }));
    e.target.disabled = true;
    try {
      await api(`/api/episodes/${encodeURIComponent(ep)}/review`, { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ decisions, outcome: decisions.some((x) => x.decision === "confirmed") ? outcome : null }) });
    } catch (err) { $("[data-hint]", card).textContent = err.detail || err.message; e.target.disabled = false; return; }
    delete drafts[ep];
    loaded.sponsor = false; loaded.overview = false;
    const rel = decisions.filter((x) => x.decision === "confirmed").length;
    const flashText = (prods) => rel
      ? `Approved. One report (${prods.join(" + ")}) is queued for the FDA and ${prods.length > 1 ? "each maker" : "the maker"}.` +
        (rel < decisions.length ? " Your reasons for the rest were sent to the detector." : "")
      : "Saved as not related. Nothing is sent; your reasons were sent to the detector.";
    if (card.closest("#pt-review")) {
      const prods = uniq(casesOf(card).filter((c) => d[c.case_id]?.decision === "confirmed").map((c) => c.product));
      if (loaded.review) loadQueue();
      loadFeedback();
      return openChart(ptCur, { ep, text: flashText(prods) });
    }
    queueCases = await api(`/api/clinics/${encodeURIComponent($("#clinic-select").value)}/queue`);
    const eps = episodes(queueCases);
    renderHeader(eps);
    const done = eps.find((x) => x.ep === ep);
    const prods = uniq(done.cases.filter((c) => c.status === "confirmed").map((c) => c.product));
    card.outerHTML = episodeCard(done, flashText(prods));
    refreshCard($(`#queue .ep[data-ep="${CSS.escape(ep)}"]`));
    loadFeedback();
  } else if ("report" in e.target.dataset) {
    const cases = casesOf(card);
    const rel = cases.filter((c) => d[c.case_id]?.decision === "confirmed");
    const use = rel.length ? rel : cases;
    const reps = await Promise.all(use.map((c) => api(`/api/cases/${c.case_id}/report`)));
    showDraft(reps, use, $("[data-outcome]", card).value, rel.length > 0);
  }
});
document.addEventListener("change", (e) => {
  const tr = e.target.closest("tr[data-case]"), card = e.target.closest(CARD); if (!tr || !card) return;
  const x = drafts[card.dataset.ep][tr.dataset.case];
  if (e.target.matches("[data-reason]")) x.reason = e.target.value;
  refreshCard(card);
});
document.addEventListener("input", (e) => {
  const card = e.target.closest(CARD);
  if (!card || !e.target.matches("[data-comment]")) return;
  const tr = e.target.closest("tr[data-case]");
  drafts[card.dataset.ep][tr.dataset.case].comment = e.target.value;
});
function showDraft(reps, cases, outcome, decided) {
  const r0 = reps[0];
  const products = new Map(), events = new Map();
  reps.forEach((r, i) => {
    products.set(`${r.product.name}|${r.product.lot}`, r.product);
    const ev = events.get(r.event.preferred_term);
    if (!ev || r.event.days_since_dose < ev.days_since_dose) events.set(r.event.preferred_term, { ...r.event, outcome });
  });
  const dl = (o) => Object.entries(o).filter(([, v]) => v != null).map(([k, v]) => `<dt>${esc(k.replaceAll("_", " "))}</dt><dd>${esc(v)}</dd>`).join("");
  $("#report-body").innerHTML = `<h3>${esc(r0.title)}</h3>
    <div class="draft-banner">${decided ? "One report for everything you marked related. Sent to the FDA and each drug maker when you approve."
      : "Nothing marked yet: showing every medicine and reaction found."}</div>
    <dl class="report"><dt><b>Animal</b></dt><dd></dd>${dl(r0.animal)}</dl>
    <h4>Medicines (${products.size})</h4>
    <table class="mini"><thead><tr><th>Name</th><th>Lot</th><th>Route</th></tr></thead><tbody>
      ${[...products.values()].map((p) => `<tr><td>${esc(p.name)}</td><td>${esc(p.lot)}</td><td>${esc(p.route || "")}</td></tr>`).join("")}</tbody></table>
    <h4>Reactions (${events.size})</h4>
    <table class="mini"><thead><tr><th>Reaction</th><th>Body system</th><th>Days after dose</th><th>Outcome</th></tr></thead><tbody>
      ${[...events.values()].map((e) => `<tr><td>${esc(e.preferred_term)}</td><td>${esc(e.system_organ_class || "")}</td><td>${esc(e.days_since_dose)}</td><td>${esc(e.outcome)}</td></tr>`).join("")}</tbody></table>
    <h4>Linked by the vet</h4>
    <ul class="links">${cases.map((c) => `<li>${esc(c.product)} → ${esc(c.preferred)}</li>`).join("")}</ul>
    <dl class="report"><dt>From the record</dt><dd>${uniq(reps.map((r) => r.narrative_source)).map(esc).join("<br>")}</dd>
      <dt>Sent to</dt><dd>FDA Center for Veterinary Medicine · ${esc(uniq(cases.map((c) => c.product)).map((p) => `${p} maker`).join(" · "))}</dd></dl>`;
  $("#report-dialog").showModal();
}
async function loadFeedback() {
  const f = await api("/api/feedback");
  const max = Math.max(1, ...f.reasons.map((r) => r.n));
  $("#feedback").innerHTML = `<div class="fb-grid">
    <div><p class="fb-kpi"><b>${fmt(f.not_related)}</b> marked not related, of ${fmt(f.reviewed)} reviewed</p>
      ${f.reasons.map((r) => `<div class="fb-bar"><span>${esc(r.label)}</span>
        <span class="track"><span style="width:${(100 * r.n) / max}%"></span></span><span class="num">${fmt(r.n)}</span></div>`).join("")}</div>
    <div><h4>Flagged for a fix</h4>${f.flagged.length ? `<ul class="fb-list">${f.flagged.map((x) =>
        `<li><b>${esc(x.event)}</b> in ${esc(PLURAL_SRC[x.source] || "records")}: ${x.not_related} of ${x.reviewed} rejected</li>`).join("")}</ul>`
        : `<p class="meta">Nothing yet.</p>`}
      <h4>Recent comments</h4>${f.comments.length ? `<ul class="fb-list">${f.comments.map((c) =>
        `<li>“${esc(c.comment)}”<div class="meta">${esc(c.event)} · ${esc(c.product)} · ${esc(c.reason)}</div></li>`).join("")}</ul>`
        : `<p class="meta">None yet.</p>`}</div></div>`;
}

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
  $("#product-summary").textContent = `${p.drug_class} · ${p.route} · ${p.indication} · ${fmt(p.exposed_visits)} visits after ${name} alone vs ${fmt(SIG.comparator_visits)} comparable undosed rechecks` +
    (p.with_other_medicines ? ` · ${fmt(p.with_other_medicines)} more given with another medicine, left out so one drug isn’t blamed for another` : "");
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

const TABS = ["overview", "privacy", "review", "patients", "sponsor", "ownerapp", "products", "symptoms", "org"];
if (ROLE) showTab(TABS.includes(location.hash.slice(1)) ? location.hash.slice(1) : ROLE.start);
addEventListener("hashchange", () => {
  const t = location.hash.slice(1);
  if (TABS.includes(t)) showTab(t);
});
