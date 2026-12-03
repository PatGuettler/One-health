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
  if (!r.ok) throw new Error(`${r.status} ${await r.text()}`);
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
    return (await getJSON(`queue/${m[1]}.json`)).map(withLocal).sort((a, b) =>
      (b.status === "suspected") - (a.status === "suspected") ||
      CONF_RANK[a.confidence] - CONF_RANK[b.confidence] || a.case_id - b.case_id);
  }
  if ((m = p.match(/^cases\/(\d+)\/review$/))) {
    const body = JSON.parse(opts.body || "{}");
    localReviews[m[1]] = { status: body.decision, outcome: body.outcome ?? null, reviewed_at: new Date().toISOString() };
    saveLocal();
    return { case_id: Number(m[1]), ...localReviews[m[1]] };
  }
  if ((m = p.match(/^cases\/(\d+)\/report$/))) {
    const queue = await getJSON(`queue/${$("#clinic-select").value}.json`);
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
  throw new Error(`No static data for ${p}`);
}
if (STATIC_BASE) {
  const bar = document.createElement("div");
  bar.className = "static-bar";
  bar.innerHTML = `<span>Interactive demo running in your browser on synthetic data. Reviews you make are saved only in this browser.</span>
    <span><button class="linkish" id="reset-reviews">Reset my reviews</button> · <a href="../">Back to the site</a></span>`;
  document.body.prepend(bar);
  $("#reset-reviews").addEventListener("click", () => {
    localReviews = {}; saveLocal();
    if (loaded.review) loadQueue();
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
  if (!loaded[name]) { loaded[name] = true; ({ overview, privacy, review, sponsor, owners })[name](); }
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
    return `<div class="example"><div class="note"><h4>In the clinic (raw, synthetic)</h4>${raw}</div>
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
  $("#queue").innerHTML = q.slice(0, 60).map(caseCard).join("") ||
    `<p class="meta">No suspected cases for this clinic.</p>`;
}
function caseCard(c) {
  const done = c.status !== "suspected";
  const opts = OUTCOMES.map((o) => `<option ${o === c.outcome ? "selected" : ""}>${esc(o)}</option>`).join("");
  return `<div class="case ${done ? "done" : ""}" id="case-${c.case_id}">
    <div class="case-head">
      <div><div class="case-title">${esc(c.patient_name)} · ${esc(c.preferred)} after ${esc(c.product)}</div>
        <div class="meta">${esc(c.patient_id)} · owner ${esc(c.owner)} · visit ${esc(c.visit_date)} ·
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
    <details><summary>Full note</summary><div class="note">${esc(c.raw_note)}</div></details>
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
      <td>${esc(e.event)}<div class="meta">${esc(e.soc)}</div></td>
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
      ${esc(c.days_since_dose)} d after dose · <span class="${c.status === "confirmed" ? "status-confirmed" : "meta"}">
      ${c.status === "confirmed" ? "✓ vet-confirmed" : "awaiting vet review"}</span>${c.outcome ? ` · ${esc(c.outcome)}` : ""}</div>
    <div class="meta">“${esc(c.sentence)}”</div></div>`).join("") || `<p class="meta">No cases.</p>`;
}

/* ---------- pet owners (concept) ----------
   Everything shown here comes from one pre-aggregated file: totals only,
   any number under the minimum cell size is already removed server-side. */
let OWN = null;
const RED_FLAGS = [
  [/\b(not|isn'?t|won'?t|wont|hasn'?t( been)?|can'?t|cant|stopped|refus\w*|no longer)\s+(drink\w*)|can'?t keep (water|anything) down|no water/i,
    "Not drinking, or can't keep water down", "Dogs that vomit and don't drink can dehydrate within hours."],
  [/\bblood|bloody|black (stool|poop)|coffee.?grounds?/i, "Blood in vomit or stool", "This needs a vet the same day."],
  [/collaps|faint|can'?t (stand|get up)|unresponsive/i, "Collapse or can't stand", "Call a vet or emergency clinic now."],
  [/bloat|swollen (belly|stomach|tummy|abdomen)|hard (belly|stomach)|retch|dry.?heav|trying to (vomit|throw up)|nothing comes? up/i,
    "Swollen belly or retching with nothing coming up", "This can be bloat (GDV), an emergency, especially in large deep-chested breeds."],
  [/seiz|convuls|\bfits?\b|twitching/i, "Seizure", "Any seizure should be discussed with a vet today; several in a row is an emergency."],
  [/chocolate|grapes?|raisins?|xylitol|rat ?poison|poison|antifreeze|ate (a |my |our |some |the )?(pills?|meds|medication|tablets?)|swallowed|got into/i,
    "Possible poisoning or something swallowed", "Call your vet or an animal poison line now, even if your dog seems fine."],
  [/pale gums|white gums|blue gums|trouble breathing|can'?t breathe|struggling to breathe|breathing (hard|fast)/i,
    "Pale gums or trouble breathing", "Go to a vet or emergency clinic now."],
  [/\bpupp(y|ies)\b|\bsenior\b|very old/i, "Very young or old dog", "Puppies and older dogs dehydrate faster; call sooner."],
  [/(\d+|two|three|four|several|a few|few)\s+days|since yesterday|more than a day|over a day|24 ?h|all night|overnight|keeps? (vomiting|throwing up)|again and again|(several|many|\d+) times/i,
    "Lasting more than a day, or happening again and again", "Repeated or ongoing signs need a vet visit."],
];
const NEG = /\b(no|not|isn'?t|hasn'?t|without|never|stopped)\s+(\w+\s+){0,2}$/i;

function parseOwnerQuery(q) {
  const text = " " + q.toLowerCase().replace(/[^\w' ]+/g, " ").replace(/\s+/g, " ") + " ";
  const products = Object.keys(OWN.products).filter((p) => text.includes(" " + p.toLowerCase() + " "));
  const phrases = [];
  for (const s of OWN.signs) for (const ph of s.phrases) phrases.push([ph, s.sign]);
  phrases.sort((a, b) => b[0].length - a[0].length);
  const signs = new Set(), negated = new Set();
  let rest = text;
  for (const [ph, sign] of phrases) {
    let i;
    while ((i = rest.indexOf(" " + ph + " ")) !== -1) {
      const before = rest.slice(0, i + 1);
      const selfNeg = /^(no|not|won't|wont|off|stopped)\b/.test(ph);
      (!selfNeg && NEG.test(before) ? negated : signs).add(sign);
      rest = rest.slice(0, i + 1) + "_".repeat(ph.length) + rest.slice(i + 1 + ph.length);
    }
  }
  for (const s of negated) if (signs.has(s)) negated.delete(s);
  const flags = RED_FLAGS.filter(([re]) => re.test(q)).map(([, t, d]) => ({ t, d }));
  return { products, signs: [...signs], negated: [...negated], flags };
}

const plainOf = (pt) => OWN.signs.find((s) => s.sign === pt).plain;
const per100 = (x) => (x < 1 ? `under 1` : `about ${x % 1 ? x.toFixed(1) : x}`);

async function owners() {
  OWN = await api("/api/owner/index");
  $("#min-cell").textContent = OWN.min_cell;
  const breeds = [...new Set(Object.values(OWN.combos).flatMap((c) => (c.by_breed || []).map((b) => b.breed)))].sort();
  $("#owner-breed").insertAdjacentHTML("beforeend", breeds.map((b) => `<option>${esc(b)}</option>`).join(""));
  const examples = ["my dog is vomiting and not drinking", "Meloxa", "itchy and scratching all the time",
    "wobbly and stumbling", "limping, not vomiting"];
  $("#owner-examples").innerHTML = examples.map((e) => `<button type="button">${esc(e)}</button>`).join("");
  $("#owner-examples").onclick = (e) => { const b = e.target.closest("button"); if (b) { $("#owner-q").value = b.textContent; runOwner(); } };
  $("#owner-form").onsubmit = (e) => { e.preventDefault(); runOwner(); };
  $("#owner-breed").onchange = () => { if ($("#owner-q").value.trim()) runOwner(); };
  $("#owner-out").innerHTML = `<div class="panel"><p class="meta">Try one of the examples above. Built from
    ${fmt(OWN.recheck_visits)} follow-up visits across the (synthetic) network.</p></div>`;
}

function runOwner() {
  const q = $("#owner-q").value.trim();
  const breed = $("#owner-breed").value;
  if (!q) return;
  const r = parseOwnerQuery(q);
  let html = "";
  // 1) Safety first: red flags before any data.
  if (r.flags.length) {
    html += `<div class="panel urgent"><h3>Call your vet now</h3>
      <p>What you described includes signs that shouldn't wait for an online search:</p>
      <ul>${r.flags.map((f) => `<li><b>${esc(f.t)}.</b> ${esc(f.d)}</li>`).join("")}</ul>
      <p class="meta">The network data below is background for that conversation, not a reason to wait.</p></div>`;
  }
  const recog = [...r.products.map((p) => `<span class="pill">${esc(p)}</span>`),
    ...r.signs.map((s) => `<span class="pill">${esc(plainOf(s))}</span>`),
    ...r.negated.map((s) => `<span class="pill"><s>${esc(plainOf(s))}</s> (you said no)</span>`)];
  html += `<p class="recognized">${recog.length ? `We understood: ${recog.join(" ")}` :
    "We didn't recognise a medicine or a symptom we have data for. Try words like vomiting, limping or itchy."}</p>`;
  for (const p of r.products) html += productPanel(p, r.signs);
  if (r.signs.length) html += symptomPanels(r.signs, breed, r.products);
  if (r.signs.length || r.products.length || r.flags.length) html += notesPanel(r);
  $("#owner-out").innerHTML = html;
}

function productPanel(name, highlight) {
  const p = OWN.products[name];
  const max = Math.max(...p.signs.map((s) => Math.max(s.per100, s.usual_per100)), 1);
  const rows = p.signs.map((s) => `
    <div class="${highlight.includes(s.sign) ? "mine" : ""}">${esc(s.plain)}<br>${s.more_than_usual
      ? `<span class="tag-more">More than usual</span>` : `<span class="tag-usual">About usual</span>`}</div>
    <div><div class="fill" style="width:${(100 * s.per100) / max}%" data-tip="After a dose: ${s.per100} in 100 visits (${s.cases} visits)"></div>
      <div class="fill usual" style="width:${(100 * s.usual_per100) / max}%" data-tip="Usual: ${s.usual_per100} in 100 comparable visits"></div></div>
    <div class="val">${per100(s.per100)} vs ${s.usual_per100} in 100</div>`).join("");
  return `<div class="panel"><h3>${esc(name)} <span class="meta">${esc(p.drug_class)} · ${esc(p.indication)}</span></h3>
    <p>In <b>${fmt(p.dogs)}</b> visits within ${OWN.window_days} days after a dose, this is how often vets wrote down each sign,
      compared with similar check-up visits where no new medicine was given.</p>
    <div class="viz-legend" aria-hidden="true"><span><i class="sw sw-exposed"></i>After a dose</span><span><i class="sw sw-bg"></i>Usual</span></div>
    <div class="hbars">${rows || `<p class="meta">No sign was recorded often enough to show.</p>`}</div>
    ${p.hidden_signs ? `<p class="meta">${p.hidden_signs} other sign${p.hidden_signs > 1 ? "s were" : " was"} recorded in fewer than ${OWN.min_cell} visits and ${p.hidden_signs > 1 ? "are" : "is"} not shown.</p>` : ""}
    <p class="meta">"More than usual" means the difference is unlikely to be chance. It doesn't prove the medicine caused it,
      and most dogs on ${esc(name)} had none of these. Ask your vet before stopping it.</p></div>`;
}

function symptomPanels(signs, breed, products) {
  const key = [...signs].sort().join("|");
  const c = OWN.combos[key];
  if (signs.length > 1 && (!c || c.suppressed)) {
    return `<div class="panel"><p>Fewer than ${OWN.min_cell} visits in the network recorded
      ${signs.map((s) => esc(plainOf(s).toLowerCase())).join(" + ")} together, so we don't show that combination.
      Here is each sign on its own.</p></div>` + signs.map((s) => comboPanel([s], OWN.combos[s], breed, products)).join("");
  }
  return comboPanel(signs, c, breed, products);
}

function comboPanel(signs, c, breed, products) {
  const label = signs.map((s) => plainOf(s).toLowerCase()).join(" + ");
  if (!c || c.suppressed) return `<div class="panel"><h3>${esc(label)}</h3><p>Fewer than ${OWN.min_cell} visits recorded this, so we don't show it.</p></div>`;
  const higher = c.by_breed.filter((b) => b.higher), usual = c.by_breed.filter((b) => !b.higher);
  const max = Math.max(...c.by_breed.map((b) => b.per100), c.per100, 0.1) * 1.1;
  const bars = (rows) => `<div class="hbars">${rows.map((b) => `
    <div class="${b.breed === breed ? "mine" : ""}">${esc(b.breed)}${b.breed === breed ? " (yours)" : ""}</div>
    <div class="track"><div class="fill" style="width:${(100 * b.per100) / max}%"
        data-tip="${esc(b.breed)}: ${b.cases} of ${fmt(b.visits)} visits (${b.per100} in 100)"></div>
      <div class="avg" style="left:${(100 * c.per100) / max}%" data-tip="All dogs: ${c.per100} in 100"></div></div>
    <div class="val">${b.per100} in 100${b.higher ? ` · ${b.ratio}× avg` : ""}</div>`).join("")}</div>`;
  const mine = breed && c.by_breed.find((b) => b.breed === breed);
  const breedLine = !breed ? "" : mine
    ? `<p><b>${esc(breed)}:</b> ${mine.higher ? `recorded <b>more often than average</b> (${mine.per100} vs ${c.per100} in 100).`
        : `about average (${mine.per100} vs ${c.per100} in 100; the difference could be chance).`}</p>`
    : `<p><b>${esc(breed)}:</b> fewer than ${OWN.min_cell} visits, so not shown.</p>`;
  const after = c.after_products.map((a) => `<li><b>${esc(a.product)}</b>: ${a.share_pct}% of these visits came within
      ${OWN.window_days} days of a dose, vs ${a.usual_share_pct}% of all check-ups.
      ${a.more_than_usual ? `<span class="tag-more">More than usual</span>` : `<span class="tag-usual">About usual</span>`}
      ${products.includes(a.product) ? " · <b>your dog's medicine</b>" : ""}</li>`).join("");
  return `<div class="panel"><h3>Dogs with ${esc(label)}</h3>
    <p><span class="big-stat">${fmt(c.n)}</span> follow-up visits recorded this: ${per100(c.per100)} in every 100 check-ups.</p>
    ${breedLine}
    <h4>Breeds</h4>
    ${higher.length ? `<p>Recorded <b>more often than average</b> in:</p>${bars(higher)}`
      : `<p>No breed stands out: the differences between breeds are within what chance would give.</p>`}
    ${usual.length ? `<details ${higher.length ? "" : "open"}><summary>${usual.length} breed${usual.length > 1 ? "s" : ""} about average</summary>${bars(usual)}</details>` : ""}
    <p class="meta">The line marks the average for all dogs (${c.per100} in 100).
      ${c.hidden_breeds ? `${c.hidden_breeds} breed${c.hidden_breeds > 1 ? "s have" : " has"} fewer than ${OWN.min_cell} visits and ${c.hidden_breeds > 1 ? "are" : "is"} hidden.` : ""}</p>
    <h4>Medicines given in the month before</h4>
    ${after ? `<ul>${after}</ul>` : `<p class="meta">No medicine reached ${OWN.min_cell} visits.</p>`}
    ${c.hidden_products ? `<p class="meta">${c.hidden_products} medicine${c.hidden_products > 1 ? "s" : ""} with fewer than ${OWN.min_cell} visits not shown.</p>` : ""}
  </div>`;
}

function notesPanel(r) {
  const items = ["When it started, and how many times it has happened",
    "Whether your dog is drinking, eating and peeing normally",
    "Every medicine, flea/tick or worming product in the last month: name, dose, date given (and the lot number on the box if you have it)",
    "Anything new: food, treats, chews, something found on a walk",
    "Age, weight and breed",
    "A photo of any vomit, stool or skin change"];
  if (r.products.length) items.unshift(`That your dog had ${r.products.join(", ")}, and when the last dose was`);
  return `<div class="panel"><h3>What to note for your vet</h3><ul>${items.map((i) => `<li>${esc(i)}</li>`).join("")}</ul></div>`;
}

const TABS = ["overview", "privacy", "review", "sponsor", "owners"];
showTab(TABS.includes(location.hash.slice(1)) ? location.hash.slice(1) : "overview");
addEventListener("hashchange", () => {
  const t = location.hash.slice(1);
  if (TABS.includes(t)) showTab(t);
});
