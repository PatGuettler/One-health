"use strict";
/* Animal medicine lookup. Reads pre-aggregated files built from every FDA
   animal adverse-event report (scripts/build_fda_owner_data.py).
   Totals only; numbers under 11 are removed before publishing. */

const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmt = (n) => Number(n).toLocaleString("en-US");
const per100 = (x) => (x < 1 ? "under 1" : `${x % 1 ? x.toFixed(1) : x}`);
const aboutPer100 = (x) => (x < 1 ? "fewer than 1 in every 100" : `about ${per100(x)} in every 100`);
const pctTxt = (x) => (x < 0.1 ? "under 0.1%" : `${x}%`);
const times = (r) => (r >= 10 ? "over 10×" : `${r.toFixed(1)}×`);
const cache = {};
let IDX = null, SP = null, species = "all";

/* ---------------- warning signs (checked before any data) ---------------- */
const FLAGS_ALL = [
  [/\bblood|bloody|black (stool|poop)|coffee.?grounds?/i, "Blood in vomit, stool or urine", "This needs a vet the same day."],
  [/collaps|faint|can'?t (stand|get up)|unresponsive|\bdown\b and|won'?t get up/i, "Collapse, or can't get up", "Call a vet or emergency clinic now."],
  [/seiz|convuls|\bfits?\b/i, "Seizure", "Any seizure needs a vet today. Several in a row, or one over 5 minutes, is an emergency."],
  [/chocolate|grapes?|raisins?|xylitol|rat ?poison|poison|antifreeze|lil(y|ies)|ate (a |my |our |some |the |his |her |its )?(pills?|meds|medication|tablets?|chews?|whole)|swallowed|got into/i,
    "Possible poisoning, or something swallowed", "Call your vet or an animal poison control line now, even if your animal seems fine."],
  [/pale gums|white gums|blue gums|trouble breathing|can'?t breathe|struggling to breathe|open.?mouth breathing|breathing (hard|fast)|gasping/i,
    "Pale gums or trouble breathing", "Go to a vet or emergency clinic now."],
  [/swollen face|face (is )?swelling|facial swelling|hives|swollen (lips?|mouth|tongue|eyes)/i,
    "Face swelling or hives", "This can be an allergic reaction. Call your vet now, and go straight in if breathing changes."],
  [/(\d+|two|three|four|several|a few|few)\s+days|since yesterday|more than a day|over a day|24 ?h|all night|overnight|keeps? (vomiting|throwing up)|again and again|(several|many|\d+) times/i,
    "Lasting more than a day, or happening again and again", "Ongoing or repeated signs need a vet visit."],
  [/\b(not|isn'?t|won'?t|wont|hasn'?t( been)?|can'?t|cant|stopped|refus\w*|no longer)\s+(drink\w*)|can'?t keep (water|anything) down/i,
    "Not drinking, or can't keep water down", "Animals that vomit and don't drink can dehydrate within hours."],
];
const FLAGS_BY_SPECIES = {
  dog: [[/bloat|swollen (belly|stomach|tummy|abdomen)|hard (belly|stomach)|retch|dry.?heav|trying to (vomit|throw up)|nothing comes? up/i,
    "Swollen belly, or retching with nothing coming up", "This can be bloat (GDV), an emergency, especially in large deep-chested dogs."],
    [/\bpupp(y|ies)\b|\bsenior\b|very old/i, "Puppy or older dog", "Young and old dogs get worse faster, so call sooner."]],
  cat: [[/strain\w* (to|when) (pee|urinat)|can'?t (pee|urinate)|not peeing|no urine|straining in (the )?litter|crying in (the )?litter|blocked/i,
    "Straining to pee, or not peeing", "A blocked bladder can kill a cat within a day or two, especially males. Go to a vet now."],
    [/dog (flea|tick)|permethrin|k9 advantix|vectra 3d|dog'?s (flea|tick)/i, "Dog flea or tick product on a cat",
      "Permethrin-type dog products can poison cats (tremors, seizures). Call a vet or poison line now; wash it off with dish soap if your vet says to."],
    [/not eating|won'?t eat|stopped eating|off food/i, "Cat not eating", "Cats that don't eat for a day or more can get serious liver disease. Call your vet."],
    [/\bkittens?\b/i, "Kitten", "Kittens get worse quickly, so call sooner."]],
  horse: [[/colic|rolling|pawing|looking at (his|her|its) (side|flank|belly)|no (manure|poop)|not passing manure|sweating and/i,
    "Signs of colic", "Call your vet now. Take away feed, and walk the horse only if it is safe to do so."],
    [/\bchoke|food coming (out|from) (the )?nose|green (froth|discharge) from nose/i, "Choke", "Call your vet now and take away food and water."],
    [/hot (hoof|hooves|feet)|bounding pulse|rocked back|reluctant to walk|laminitis|founder/i, "Possible laminitis", "Call your vet today. Keep the horse still on soft footing."]],
  cattle: [[/\bdown\b|can'?t (stand|get up)|downer/i, "Animal down and can't rise", "Call your vet now."],
    [/bloat|swollen (left )?side/i, "Bloat", "This can kill quickly. Call your vet now."],
    [/several (died|dead)|sudden death|found dead/i, "Sudden deaths in the group", "Call your vet now and keep the rest of the group off the same feed or product until checked."]],
  rabbit: [[/not eating|won'?t eat|stopped eating|not pooping|no (poop|droppings)|tiny (poop|droppings)/i,
    "Not eating or not pooping", "In rabbits this can be gut stasis, an emergency within hours. Call a vet now."]],
  "small-pet": [[/not eating|won'?t eat|stopped eating|not pooping/i, "Not eating or not pooping", "Small pets get very sick very fast. Call a vet now."]],
  bird: [[/fluffed|bottom of (the )?cage|tail bob|sitting on the floor|not perching/i,
    "Fluffed up, or sitting at the bottom of the cage", "Sick birds hide illness until they are very unwell. Call an avian vet now."]],
  human: [[/inject\w*|needle|stuck (myself|me)|self.?inject/i, "Accidental injection",
    "Seek medical care now and bring the product label. Some livestock drugs (for example tilmicosin) can be dangerous to people when injected."],
    [/eye|eyes/i, "Medicine in the eye", "Rinse with water for 15 minutes and call a poison control center."],
    [/swallow\w*|ate|ingest\w*|child/i, "Swallowed by a person", "Call a poison control center now, and bring the product label."]],
};
const HUMAN_RE = /\b(myself|my (hand|hands|skin|eye|eyes|finger|arm|face|son|daughter|kid|child)|i (injected|got|splashed|touched|swallowed|accidentally)|stuck myself|human|person|on me)\b/i;
const NEG = /\b(no|not|isn'?t|hasn'?t|without|never|stopped)\s+(\w+\s+){0,2}$/i;

/* ---------------- data loading ---------------- */
const getJSON = (f) => (cache[f] ??= fetch(`data/${f}`).then((r) => {
  if (!r.ok) throw new Error(f);
  return r.json();
}));
let animal = "";   // a single animal type within the group, e.g. "Goat" in sheep & goat
async function loadSpecies(id, type = "") {
  species = id;
  SP = await getJSON(`${id}.json`);
  const animals = SP.animals || [];
  animal = animals.some((a) => a.name === type) ? type : "";
  const sel = $("#animal");
  sel.value = `${id}|${animal}`;
  if (sel.selectedIndex < 0) sel.value = `${id}|${animals.length === 1 ? animals[0].name : ""}`;
  const counts = new Map();
  for (const a of animals.filter((a) => !animal || a.name === animal))
    for (const [b, n] of a.breeds) counts.set(b, (counts.get(b) || 0) + n);
  const breeds = [...counts].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
  $("#breeds").innerHTML = breeds.map(([b, n]) => `<option value="${esc(b)}" label="${fmt(n)} report${n === 1 ? "" : "s"}">`).join("");
  BREEDS = new Set(breeds.map(([b]) => b));
  if (!BREEDS.has($("#breed").value)) $("#breed").value = "";
  $("#breed").placeholder = breeds.length ? `Any of ${fmt(breeds.length)} breeds, type to search` : "Any breed";
  $("#breed-wrap").hidden = !breeds.length;
  return SP;
}
let BREEDS = new Set();
const breedValue = () => (BREEDS.has($("#breed").value.trim()) ? $("#breed").value.trim() : "");

const groupLabel = (id) => (IDX.groups.find((g) => g.id === id) || {}).label;
const signLabel = (s) => (s.startsWith("t:") ? s.slice(2).replace(/\s*\(see .*?\)\s*/gi, " ").replace(/\s+NOS$/, "").trim() : groupLabel(s));
const medLabel = (m) => (IDX.medicines[m] ? IDX.medicines[m].label : m);
const brandsOf = (m) => (IDX.medicines[m] ? IDX.medicines[m].brands : []);
const spInfo = (id) => IDX.species.find((s) => s.id === id) || IDX.species[0];
const plural = () => spInfo(species).plural;

/* ---------------- query parsing ---------------- */
function norm(t) { return " " + t.toLowerCase().replace(/[^\w' -]+/g, " ").replace(/-/g, " ").replace(/\s+/g, " ") + " "; }

function detectSpecies(q) {
  const text = norm(q);
  for (const s of IDX.species) {
    if (s.id === "human" || s.id === "all") continue;
    if (s.words.some((w) => text.includes(" " + w.trim() + " ") || text.includes(" " + w.trim() + "'s "))) return s.id;
  }
  return HUMAN_RE.test(q) ? "human" : null;
}

let MED_ALIASES = [];
let typedBrand = {};
const brandShown = (m) => typedBrand[m] || brandsOf(m)[0];
function buildAliases() {
  MED_ALIASES = [];
  for (const [m, info] of Object.entries(IDX.medicines)) {
    for (const a of new Set([m, info.label, ...info.brands])) {
      const k = norm(a).trim();
      if (k.length >= 4) MED_ALIASES.push([k, m]);
    }
  }
  MED_ALIASES.sort((a, b) => b[0].length - a[0].length);
}

function parse(q) {
  let text = norm(q);
  const meds = [];
  typedBrand = {};
  for (const [k, m] of MED_ALIASES) {
    const i = text.indexOf(" " + k + " ");
    if (i !== -1) {
      if (!meds.includes(m)) meds.push(m);
      const b = brandsOf(m).find((x) => norm(x).trim() === k);
      if (b && !typedBrand[m]) typedBrand[m] = b;
      text = text.slice(0, i + 1) + "_".repeat(k.length) + text.slice(i + 1 + k.length);
    }
  }
  const phrases = [];
  for (const g of IDX.groups) for (const ph of [...g.phrases, norm(g.label).trim()]) phrases.push([ph, g.id]);
  for (const s of SP.signs) if (s.id.startsWith("t:")) {
    const k = norm(signLabel(s.id)).trim().toLowerCase();
    if (k.length >= 6 && !/^(lack of efficacy|ineffective|elevated|abnormal|decreased|increased)/.test(k)) phrases.push([k, s.id]);
  }
  phrases.sort((a, b) => b[0].length - a[0].length);
  const signs = [], negated = new Set();
  for (const [ph, id] of phrases) {
    let i;
    while ((i = text.indexOf(" " + ph + " ")) !== -1) {
      const selfNeg = /^(no|not|won't|wont|off|stopped|refusing|can't|didn't|doesn't|isn't)\b/.test(ph);
      if (!selfNeg && NEG.test(text.slice(0, i + 1))) negated.add(id);
      else if (!signs.includes(id)) signs.push(id);
      text = text.slice(0, i + 1) + "_".repeat(ph.length) + text.slice(i + 1 + ph.length);
    }
  }
  for (const s of signs) negated.delete(s);
  // a detailed FDA term that belongs to a group the person already named adds nothing
  const groupsNamed = new Set(signs.filter((s) => !s.startsWith("t:")));
  const cleaned = signs.filter((s) => !s.startsWith("t:") ||
    !(SP.signs.find((x) => x.id === s)?.groups || []).some((g) => groupsNamed.has(g)));
  const flags = [...FLAGS_ALL, ...(FLAGS_BY_SPECIES[species] || [])]
    .filter(([re]) => re.test(q)).map(([, t, d]) => ({ t, d }));
  return { meds, signs: cleaned, negated: [...negated], flags };
}

/* ---------------- rendering ---------------- */
async function run(pushState = true) {
  const q = $("#q").value.trim();
  if (!q) { browse(); return; }
  const want = detectSpecies(q);
  if (want && want !== species && IDX.species.some((s) => s.id === want)) await loadSpecies(want);
  let r = parse(q);
  if (!want && r.meds.length && !SP.meds[r.meds[0]]) {
    const where = Object.entries((IDX.medicines[r.meds[0]] || {}).species || {})
      .filter(([s]) => IDX.species.some((x) => x.id === s)).sort((a, b) => b[1] - a[1]);
    const best = (where.find(([s]) => s !== "human") || where[0] || [])[0];
    if (best && best !== species) { await loadSpecies(best); r = parse(q); }
  }
  const breed = breedValue();
  if (pushState) {
    const u = new URL(location.href);
    u.searchParams.set("q", q); u.searchParams.set("animal", species);
    if (animal) u.searchParams.set("type", animal); else u.searchParams.delete("type");
    history.replaceState(null, "", u);
  }
  let h = "";
  if (r.flags.length) {
    h += `<div class="panel urgent"><h2>${species === "human" ? "Get medical help now" : "Call your vet now"}</h2>
      <p>What you described includes signs that shouldn’t wait for an online search:</p>
      <ul>${r.flags.map((f) => `<li><b>${esc(f.t)}.</b> ${esc(f.d)}</li>`).join("")}</ul>
      <p class="meta">The reports below are background for that conversation, not a reason to wait.</p></div>`;
  }
  const chips = [`<span class="pill">${esc(spInfo(species).label)}</span>`,
    ...r.meds.map((m) => `<span class="pill">${esc(medLabel(m))}${brandShown(m) ? ` (${esc(brandShown(m))})` : ""}</span>`),
    ...r.signs.map((s) => `<span class="pill">${esc(signLabel(s))}</span>`),
    ...r.negated.map((s) => `<span class="pill"><s>${esc(signLabel(s))}</s> (you said no)</span>`)];
  const understood = r.meds.length || r.signs.length;
  h += `<p class="understood">${understood ? `We understood: ${chips.join("")}` :
    `We didn’t find a medicine or a problem we have reports for in ${esc(plural())}. Try a medicine name (like carprofen or Revolution) or words like vomiting, itchy or limping.`}</p>`;
  for (const m of r.meds.slice(0, 3)) h += medPanel(m, r.signs);
  const groups = r.signs.filter((s) => !s.startsWith("t:"));
  if (groups.length >= 2) {
    const key = groups.slice(0, 2).sort().join("|");
    if (SP.pairs[key]) h += pairPanel(groups.slice(0, 2), SP.pairs[key], breed);
  }
  for (const s of r.signs.slice(0, 4)) h += signPanel(s, breed, r.meds);
  if (understood || r.flags.length) h += notesPanel(r);
  $("#out").innerHTML = h;
}

function medPanel(m, highlight) {
  const d = SP.meds[m];
  const info = IDX.medicines[m] || { label: m, brands: [], species: {} };
  const elsewhere = Object.entries(info.species).filter(([s]) => s !== species && IDX.species.some((x) => x.id === s))
    .sort((a, b) => b[1] - a[1]);
  const otherChips = elsewhere.map(([s, n]) =>
    `<button class="chip" data-switch="${esc(s)}">${esc(spInfo(s).label)} · ${fmt(n)}</button>`).join("");
  const head = `<h2>${esc(info.label)} <span class="sub">${info.brands.length ? `e.g. ${esc(info.brands.join(", "))}` : ""}</span></h2>`;
  const epa = info.epa ? `<p class="note">Many products with ${esc(info.label.toLowerCase())} are EPA-regulated pesticides (spot-ons, collars, sprays). Their side-effect reports mostly go to the EPA, so the FDA numbers here are incomplete.</p>` : "";
  if (!d) {
    return `<div class="panel">${head}${epa}<p>No reports (or fewer than ${IDX.min_cell}) about ${esc(plural())} for this medicine.</p>
      ${otherChips ? `<p class="meta">Reported in:</p><div class="chips">${otherChips}</div>` : ""}</div>`;
  }
  const usualDied = SP.outcomes.died + SP.outcomes.euthanised;
  const died = d.outcomes.died + d.outcomes.euthanised;
  const rows = d.groups.filter((s) => !["dosing", "product", "no-effect"].includes(s.s));
  const max = Math.max(...rows.map((s) => Math.max(s.per100, s.usual)), 1);
  const bar = (s) => `
    <div class="name ${highlight.includes(s.s) ? "mine" : ""}">${esc(signLabel(s.s))}
      <small>${s.more ? `<span class="more">More often than usual</span>` : `<span class="usual">About usual or less</span>`}</small></div>
    <div class="track" title="${esc(signLabel(s.s))}: ${s.per100} in 100 reports for ${esc(info.label)} vs ${s.usual} in 100 other reports">
      <div class="fill" style="width:${(100 * s.per100) / max}%"></div><div class="fill b" style="width:${(100 * s.usual) / max}%"></div></div>
    <div class="val">${per100(s.per100)} vs ${per100(s.usual)}</div>`;
  const top = rows.slice(0, 10), rest = rows.slice(10);
  const prob = d.groups.filter((s) => ["no-effect", "dosing", "product"].includes(s.s) && s.reports >= IDX.min_cell);
  const ymax = Math.max(...d.years, 1);
  const firstYear = SP.years[d.years.findIndex((v) => v > 0)] || SP.years[0];
  return `<div class="panel">${head}${epa}
    <p><b>${fmt(d.reports)}</b> FDA reports about ${esc(plural())} involved a product containing ${esc(info.label.toLowerCase())}.</p>
    <div class="stats">
      <div><b>${d.outcomes.recovered + d.outcomes.lasting}%</b><span>recovered</span></div>
      <div><b>${d.outcomes.ongoing}%</b><span>still ongoing when reported</span></div>
      <div><b>${died.toFixed(1)}%</b><span>died or euthanised (usual ${usualDied.toFixed(1)}%)</span></div>
      <div><b>${d.outcomes.unknown}%</b><span>outcome not given</span></div>
      <div><b>${d.vet_pct}%</b><span>reported by a vet</span></div>
    </div>
    <h3>Problems in these reports</h3>
    <p class="meta">Out of every 100 reports, compared with all other reports about ${esc(plural())}:</p>
    <div class="legend" aria-hidden="true"><span><i class="sw" style="background:var(--series-a)"></i>${esc(info.label)}</span>
      <span><i class="sw" style="background:var(--series-b)"></i>Other medicines</span></div>
    <div class="bars">${top.map(bar).join("")}</div>
    ${rest.length ? `<details><summary>${rest.length} more problems</summary><div class="bars">${rest.map(bar).join("")}</div></details>` : ""}
    ${d.terms.length ? `<h3>Specific findings reported much more often than usual</h3><ul>${d.terms.slice(0, 10).map((t) =>
      `<li>${esc(signLabel(t.s))}: ${fmt(t.reports)} reports (${times(t.ratio)} usual)</li>`).join("")}</ul>` : ""}
    ${prob.length ? `<h3>Other reports</h3><ul>${prob.map((s) => `<li>${esc(signLabel(s.s))}: ${per100(s.per100)} in 100 reports (usual ${per100(s.usual)})</li>`).join("")}</ul>` : ""}
    <h3>Reports per year</h3>
    <div class="years" role="img" aria-label="Reports per year">${d.years.map((v, i) =>
      `<i style="height:${(100 * v) / ymax}%" title="${SP.years[i]}: ${v ? fmt(v) : `under ${IDX.min_cell}`}"></i>`).join("")}</div>
    <div class="years-axis"><span>${SP.years[0]}</span><span>${SP.years[SP.years.length - 1]} (so far)</span></div>
    <p class="meta">More reports can mean more use, more awareness or a real change. ${firstYear > SP.years[0] ? `First reports from ${firstYear}.` : ""}</p>
    ${otherChips ? `<h3>Also reported in</h3><div class="chips">${otherChips}</div>` : ""}
    <p class="meta">Most animals given this medicine never have a report filed. These numbers describe the reports, not your animal’s chances. Talk to your vet before stopping it.</p>
  </div>`;
}

function breedBars(rows, breed) {
  const max = Math.max(...rows.map((b) => Math.min(b.ratio, 10)), 1.6) * 1.08;
  return `<div class="bars">${rows.map((b) => `
    <div class="name ${b.breed === breed ? "mine" : ""}">${esc(b.breed)}${b.breed === breed ? " (yours)" : ""}</div>
    <div class="track" title="${esc(b.breed)}: ${b.share}% of these reports vs ${b.usual}% of all reports">
      <div class="fill" style="width:${(100 * Math.min(b.ratio, 10)) / max}%"></div><div class="ref" style="left:${100 / max}%"></div></div>
    <div class="val">${times(b.ratio)}</div>`).join("")}</div>`;
}

function breedSection(rec, breed) {
  if (!rec.breeds || !rec.breeds.length) return "";
  const higher = rec.breeds.filter((b) => b.higher), usual = rec.breeds.filter((b) => !b.higher);
  const mine = breed && rec.breeds.find((b) => b.breed === breed);
  let line = "";
  if (breed) {
    line = mine ? `<p><b>${esc(breed)}:</b> ${mine.higher
      ? `shows up <b>more often than usual</b>: ${mine.share}% of these reports, vs ${mine.usual}% of all reports (${times(mine.ratio)}).`
      : `about as often as usual (${mine.share}% of these reports vs ${mine.usual}% of all reports).`}</p>`
      : `<p class="meta"><b>${esc(breed)}:</b> not enough reports to say.</p>`;
  }
  return `<h3>Breeds</h3>${line}
    ${higher.length ? `<p>Breeds that show up in these reports <b>more often than usual</b> (the line is each breed’s usual share):</p>${breedBars(higher, breed)}`
      : `<p>No breed stands out.</p>`}
    ${usual.length ? `<details><summary>Most-reported breeds that are about as usual</summary>${breedBars(usual, breed)}</details>` : ""}`;
}

function medList(rows, mine) {
  const flagged = rows.filter((x) => x.more), common = rows.filter((x) => !x.more);
  const li = (x) => `<li><button class="linkish" data-med="${esc(x.m)}">${esc(medLabel(x.m))}</button>${brandsOf(x.m).length ? ` (e.g. ${esc(brandsOf(x.m)[0])})` : ""}:
      ${pctTxt(x.share)} of these reports vs ${pctTxt(x.usual)} of all reports${x.more ? ` (${times(x.ratio)})` : ""}${mine.includes(x.m) ? " · <b>yours</b>" : ""}</li>`;
  return `<h3>Medicines reported with it more often than usual</h3>
    ${flagged.length ? `<ul>${flagged.map(li).join("")}</ul>` : `<p class="meta">None stands out.</p>`}
    ${common.length ? `<details><summary>Medicines most often in these reports</summary><ul>${common.map(li).join("")}</ul></details>` : ""}
    <p class="meta">Some medicines are given <i>because</i> of the problem, so they show up with it.</p>`;
}

function signPanel(id, breed, meds) {
  const s = SP.signs.find((x) => x.id === id);
  const label = signLabel(id);
  if (!s) return `<div class="panel"><h2>${esc(label)}</h2><p>Fewer than ${IDX.min_cell} reports about ${esc(plural())} mention this.</p></div>`;
  const usualDied = SP.outcomes.died + SP.outcomes.euthanised;
  return `<div class="panel">
    <h2>${esc(label)}</h2>
    <p><span class="big">${fmt(s.reports)}</span> FDA reports about ${esc(plural())} mention ${esc(label.toLowerCase())}:
      ${aboutPer100(s.per100)} reports.</p>
    ${s.died_pct != null && id !== "died" ? `<p class="meta">In these reports, ${s.died_pct}% of animals died or were euthanised (usual ${usualDied.toFixed(1)}%).</p>` : ""}
    ${breedSection(s, breed)}
    ${medList(s.meds, meds)}
  </div>`;
}

function pairPanel(ids, p, breed) {
  const label = ids.map((i) => signLabel(i).toLowerCase()).join(" and ");
  return `<div class="panel"><h2>Both: ${esc(label)}</h2>
    <p><span class="big">${fmt(p.reports)}</span> FDA reports about ${esc(plural())} mention both: ${aboutPer100(p.per100)} reports.</p>
    ${breedSection(p, breed)}${medList(p.meds, [])}</div>`;
}

function notesPanel(r) {
  const human = species === "human";
  const farm = ["cattle", "pig", "sheep-goat", "poultry", "camelid"].includes(species);
  const items = human ? [
    "The product name, active ingredient and lot number (bring the label or box)",
    "How you were exposed (skin, eye, swallowed, injected) and how much",
    "When it happened and what you’ve noticed since",
  ] : [
    "When it started, and how many times it has happened",
    "Whether your animal is drinking, eating, peeing and pooping normally",
    "Every medicine, flea/tick, wormer or vaccine in the last month: name, dose and date given (and the lot number on the box)",
    "Anything new: food, treats, plants, chemicals, something found outside",
    "Age, weight and breed",
    "A photo or video (of vomit, stool, skin, or the episode)",
  ];
  if (farm) items.push("How many animals are affected out of how many treated, and any meat or milk withdrawal times on the label");
  if (r.meds.length) items.unshift(`When the last dose of ${r.meds.map((m) => medLabel(m).toLowerCase()).join(", ")} was given, and how much`);
  return `<div class="panel"><h2>${human ? "What to tell the doctor or poison center" : "What to tell your vet"}</h2>
    <ul>${items.map((i) => `<li>${esc(i)}</li>`).join("")}</ul>
    <p class="meta">You can report a suspected side effect to the product’s maker (the phone number is on the label) or to the FDA
      (<a href="https://www.fda.gov/animal-veterinary/report-problem/how-report-animal-drug-and-device-side-effects-and-product-problems">how to report</a>).
      For pesticide spot-ons and collars, report to the EPA through the maker or the National Pesticide Information Center.</p></div>`;
}

function browse() {
  $("#out").innerHTML = "";
  const u = new URL(location.href);
  u.searchParams.delete("q"); u.searchParams.set("animal", species);
  history.replaceState(null, "", u);
}

/* ---------------- start ---------------- */
(async () => {
  try {
    IDX = await getJSON("index.json");
  } catch {
    $("#out").innerHTML = `<div class="panel"><p>Couldn’t load the data. Please refresh.</p></div>`;
    return;
  }
  buildAliases();
  $("#source").innerHTML = `Source: <a href="${esc(IDX.source_url)}">U.S. FDA Center for Veterinary Medicine adverse event reports, via openFDA</a>:
    ${fmt(IDX.total_reports)} reports across all species. FDA data exported ${esc(IDX.fda_export_date)}; page built ${esc(IDX.built)}.`;
  // every animal type in the FDA data, grouped
  const opt = (v, t) => `<option value="${esc(v)}">${esc(t)}</option>`;
  const groups = IDX.species.filter((s) => s.id !== "all" && s.id !== "human");
  const people = IDX.species.find((s) => s.id === "human");
  $("#animal").innerHTML = opt("all|", `All animals (${fmt(IDX.species[0].reports)} reports)`) +
    groups.map((g) => `<optgroup label="${esc(g.label)}">` +
      ((g.animals || []).length > 1 ? opt(`${g.id}|`, `All ${g.plural} (${fmt(g.reports)})`) : "") +
      (g.animals || []).map(([name, n]) => opt(`${g.id}|${name}`, `${name} (${fmt(n)})`)).join("") + `</optgroup>`).join("") +
    (people ? `<optgroup label="People">${opt("human|", `People exposed to animal medicines (${fmt(people.reports)})`)}</optgroup>` : "");
  $("#animal").addEventListener("change", async (e) => {
    const [id, type] = e.target.value.split("|");
    await loadSpecies(id, type); $("#q").value.trim() ? run() : browse();
  });
  // search as you type, across everything in the data: medicines and brands, problems, FDA terms, animals, breeds
  const q = $("#q"), sugg = $("#sugg");
  let items = [], cur = -1, timer;
  const norm1 = (t) => t.toLowerCase().replace(/[^\w ]+/g, " ");
  const allAnimals = IDX.species.filter((x) => x.id !== "all").flatMap((g) =>
    g.id === "human" ? [[g.label, g.id, ""]] : (g.animals || []).map(([n]) => [n, g.id, n]));
  function suggestions(text) {
    const words = norm1(text).split(/\s+/).filter(Boolean);
    if (!words.length) return [];
    const hit = (label) => { const h = " " + norm1(label); return words.every((w) => h.includes(" " + w)); };
    const out = [];
    for (const [m, info] of Object.entries(IDX.medicines)) {
      const name = [info.label, ...info.brands].find(hit);
      if (name) out.push({ kind: "Medicine", label: name, sub: name !== info.label ? info.label : (info.brands[0] || ""), go: () => (q.value = name) });
    }
    for (const g of IDX.groups) if (hit(g.label)) out.push({ kind: "Problem", label: g.label, go: () => (q.value = g.label.toLowerCase()) });
    for (const sg of SP.signs) if (sg.id.startsWith("t:") && hit(signLabel(sg.id)))
      out.push({ kind: "FDA term", label: signLabel(sg.id), go: () => (q.value = signLabel(sg.id).toLowerCase()) });
    for (const [label, id, type] of allAnimals) if (hit(label))
      out.push({ kind: "Animal", label, go: async () => { await loadSpecies(id, type); q.value = q.value.replace(new RegExp(words.join("|"), "gi"), "").trim(); } });
    for (const b of BREEDS) if (hit(b)) out.push({ kind: "Breed", label: b, go: () => { $("#breed").value = b; q.value = q.value.replace(new RegExp(words.join("|"), "gi"), "").trim(); } });
    const starts = (x) => norm1(x.label).startsWith(words[0]) ? 0 : 1;
    return out.sort((a, b) => starts(a) - starts(b) || a.label.length - b.label.length).slice(0, 10);
  }
  const hl = (t) => { const ws = norm1(q.value).split(/\s+/).filter(Boolean); return !ws.length ? esc(t)
    : esc(t).replace(new RegExp(`\\b(${ws.join("|")})`, "gi"), "<mark>$1</mark>"); };
  function showSugg() {
    items = suggestions(q.value); cur = -1;
    sugg.innerHTML = items.map((x, i) => `<li role="option" id="sg-${i}" data-i="${i}" aria-selected="false"><span>${hl(x.label)}${x.sub ? ` <small>${esc(x.sub)}</small>` : ""}</span><small>${x.kind}</small></li>`).join("");
    sugg.hidden = !items.length; q.setAttribute("aria-expanded", String(!sugg.hidden));
  }
  const closeSugg = () => { sugg.hidden = true; q.setAttribute("aria-expanded", "false"); cur = -1; };
  async function pick(i) { const x = items[i]; if (!x) return; closeSugg(); await x.go(); q.value.trim() ? run() : browse(); }
  q.addEventListener("input", () => {
    showSugg(); clearTimeout(timer);
    timer = setTimeout(() => { if (q.value.trim().length >= 3) run(); else if (!q.value.trim()) browse(); }, 450);
  });
  q.addEventListener("keydown", (e) => {
    if (sugg.hidden) return;
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault(); cur = (cur + (e.key === "ArrowDown" ? 1 : -1) + items.length) % items.length;
      sugg.querySelectorAll("li").forEach((li, i) => li.setAttribute("aria-selected", String(i === cur)));
      q.setAttribute("aria-activedescendant", `sg-${cur}`);
    } else if (e.key === "Enter" && cur >= 0) { e.preventDefault(); pick(cur); }
    else if (e.key === "Escape") closeSugg();
  });
  sugg.addEventListener("mousedown", (e) => { const li = e.target.closest("[data-i]"); if (li) { e.preventDefault(); pick(+li.dataset.i); } });
  q.addEventListener("blur", () => setTimeout(closeSugg, 120));
  $("#f").onsubmit = (e) => { e.preventDefault(); closeSugg(); clearTimeout(timer); run(); };
  $("#breed").addEventListener("change", () => { if ($("#q").value.trim()) run(); });
  $("#out").addEventListener("click", async (e) => {
    const sw = e.target.closest("[data-switch]"), med = e.target.closest("[data-med]"), sign = e.target.closest("[data-sign]");
    if (sw) { const keep = $("#q").value; await loadSpecies(sw.dataset.switch); $("#q").value = keep; run(); }
    else if (med) { $("#q").value = medLabel(med.dataset.med); run(); window.scrollTo({ top: $("#out").offsetTop - 20, behavior: "smooth" }); }
    else if (sign) { $("#q").value = signLabel(sign.dataset.sign).toLowerCase(); run(); }
  });
  const params = new URLSearchParams(location.search);
  const start = params.get("animal");
  await loadSpecies(IDX.species.some((s) => s.id === start) ? start : "all", params.get("type") || "");
  const startQ = params.get("q");
  if (startQ) { $("#q").value = startQ; run(false); } else browse();
})();
