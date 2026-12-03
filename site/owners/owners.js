"use strict";
/* Public dog-medicine lookup. Reads one pre-aggregated file built from FDA
   reports (scripts/build_fda_owner_data.py). Totals only; small numbers removed. */

const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmt = (n) => Number(n).toLocaleString("en-US");
let D = null;

const RED_FLAGS = [
  [/\b(not|isn'?t|won'?t|wont|hasn'?t( been)?|can'?t|cant|stopped|refus\w*|no longer)\s+(drink\w*)|can'?t keep (water|anything) down|no water/i,
    "Not drinking, or can't keep water down", "Dogs that vomit and don't drink can dehydrate within hours."],
  [/\bblood|bloody|black (stool|poop)|coffee.?grounds?/i, "Blood in vomit or stool", "This needs a vet the same day."],
  [/collaps|faint|can'?t (stand|get up)|unresponsive/i, "Collapse or can't stand", "Call a vet or emergency clinic now."],
  [/bloat|swollen (belly|stomach|tummy|abdomen)|hard (belly|stomach)|retch|dry.?heav|trying to (vomit|throw up)|nothing comes? up/i,
    "Swollen belly, or retching with nothing coming up", "This can be bloat (GDV), an emergency, especially in large deep-chested breeds."],
  [/seiz|convuls|\bfits?\b/i, "Seizure", "Any seizure should be discussed with a vet today. Several in a row, or one lasting over 5 minutes, is an emergency."],
  [/chocolate|grapes?|raisins?|xylitol|rat ?poison|poison|antifreeze|ate (a |my |our |some |the |his |her )?(pills?|meds|medication|tablets?|chews?)|swallowed|got into/i,
    "Possible poisoning, or something swallowed", "Call your vet or an animal poison control line now, even if your dog seems fine."],
  [/pale gums|white gums|blue gums|trouble breathing|can'?t breathe|struggling to breathe|breathing (hard|fast)/i,
    "Pale gums or trouble breathing", "Go to a vet or emergency clinic now."],
  [/swollen face|face (is )?swelling|facial swelling|hives/i, "Face swelling or hives", "This can be an allergic reaction. Call your vet now, sooner if breathing changes."],
  [/\bpupp(y|ies)\b|\bsenior\b|very old/i, "Very young or old dog", "Puppies and older dogs get worse faster, so call sooner."],
  [/(\d+|two|three|four|several|a few|few)\s+days|since yesterday|more than a day|over a day|24 ?h|all night|overnight|keeps? (vomiting|throwing up)|again and again|(several|many|\d+) times/i,
    "Lasting more than a day, or happening again and again", "Repeated or ongoing signs need a vet visit."],
];
const NEG = /\b(no|not|isn'?t|hasn'?t|without|never|stopped)\s+(\w+\s+){0,2}$/i;

const signById = (id) => D.signs.find((s) => s.id === id);
const medById = (id) => D.medicines.find((m) => m.id === id);
const per100 = (x) => (x < 1 ? "under 1" : `${x % 1 ? x.toFixed(1) : x}`);
const fdaDate = (s) => `${s.slice(0, 4)}`;

function parse(q) {
  const text = " " + q.toLowerCase().replace(/[^\w' ]+/g, " ").replace(/\s+/g, " ") + " ";
  const meds = D.medicines.filter((m) =>
    [m.name, m.id, ...m.brands].some((a) => text.includes(" " + a.toLowerCase().replace(/[^\w' ]+/g, " ") + " ")));
  const phrases = [];
  for (const s of D.signs) for (const ph of s.phrases) phrases.push([ph, s.id]);
  phrases.sort((a, b) => b[0].length - a[0].length);
  const signs = [], negated = new Set();
  let rest = text;
  for (const [ph, id] of phrases) {
    let i;
    while ((i = rest.indexOf(" " + ph + " ")) !== -1) {
      const selfNeg = /^(no|not|won't|wont|off|stopped|refusing)\b/.test(ph);
      if (!selfNeg && NEG.test(rest.slice(0, i + 1))) negated.add(id);
      else if (!signs.includes(id)) signs.push(id);
      rest = rest.slice(0, i + 1) + "_".repeat(ph.length) + rest.slice(i + 1 + ph.length);
    }
  }
  for (const s of signs) negated.delete(s);
  const flags = RED_FLAGS.filter(([re]) => re.test(q)).map(([, t, d]) => ({ t, d }));
  return { meds, signs, negated: [...negated], flags };
}

function run() {
  const q = $("#q").value.trim();
  if (!q) return;
  const breed = $("#breed").value;
  const r = parse(q);
  let h = "";
  if (r.flags.length) {
    h += `<div class="panel urgent"><h2>Call your vet now</h2>
      <p>What you described includes signs that shouldn’t wait for an online search:</p>
      <ul>${r.flags.map((f) => `<li><b>${esc(f.t)}.</b> ${esc(f.d)}</li>`).join("")}</ul>
      <p class="meta">The reports below are background for that conversation, not a reason to wait.</p></div>`;
  }
  const chips = [...r.meds.map((m) => `<span class="pill">${esc(m.name)}${m.brands.length ? ` (${esc(m.brands[0])})` : ""}</span>`),
    ...r.signs.map((s) => `<span class="pill">${esc(signById(s).plain)}</span>`),
    ...r.negated.map((s) => `<span class="pill"><s>${esc(signById(s).plain)}</s> (you said no)</span>`)];
  h += `<p class="understood">${chips.length ? `We understood: ${chips.join("")}` :
    "We didn’t recognise a medicine or a sign we have reports for. Try a medicine name (like Apoquel or carprofen) or words like vomiting, shaking or itchy."}</p>`;
  for (const m of r.meds.slice(0, 3)) h += medPanel(m, r.signs);
  const pairable = r.signs.filter((s) => D.pairs[[s, r.signs.find((t) => t !== s)].sort().join("|")] !== undefined);
  if (r.signs.length >= 2 && pairable.length >= 2) h += pairPanel(pairable.slice(0, 2), breed);
  for (const s of r.signs) h += signPanel(signById(s), breed, r.meds);
  if (chips.length || r.flags.length) h += notesPanel(r);
  $("#out").innerHTML = h;
}

function medPanel(m, highlight) {
  const max = Math.max(...m.signs.map((s) => Math.max(s.per100, s.usual_per100)), 1);
  const rows = m.signs.map((s) => `
    <div class="name ${highlight.includes(s.sign) ? "mine" : ""}">${esc(s.plain)}
      <small>${s.more_than_usual ? `<span class="more">More often than usual</span>` : `<span class="usual">About usual or less</span>`}</small></div>
    <div class="track" title="${esc(s.plain)}: ${s.per100} in 100 reports for ${esc(m.name)} vs ${s.usual_per100} in 100 for other medicines">
      <div class="fill" style="width:${(100 * s.per100) / max}%"></div>
      <div class="fill b" style="width:${(100 * s.usual_per100) / max}%"></div></div>
    <div class="val">${per100(s.per100)} vs ${per100(s.usual_per100)}</div>`).join("");
  return `<div class="panel">
    <h2>${esc(m.name)} <span class="sub">${m.brands.length ? `e.g. ${esc(m.brands.join(", "))} · ` : ""}${esc(m.use)}</span></h2>
    <p>There are <b>${fmt(m.reports)}</b> FDA reports about dogs that involved a product containing ${esc(m.name.toLowerCase())}.
      Out of every 100 of those reports, this many mention each sign, compared with reports for all other dog medicines:</p>
    <div class="legend" aria-hidden="true"><span><i class="sw" style="background:var(--series-a)"></i>${esc(m.name)} reports</span>
      <span><i class="sw" style="background:var(--series-b)"></i>Other medicines’ reports</span></div>
    <div class="bars">${rows}</div>
    ${m.hidden_signs ? `<p class="meta">${m.hidden_signs} other sign${m.hidden_signs > 1 ? "s were" : " was"} in fewer than ${D.min_cell} reports and ${m.hidden_signs > 1 ? "are" : "is"} not shown.</p>` : ""}
    <p class="meta">Most dogs given ${esc(m.name.toLowerCase())} never have a report filed. These numbers describe the reports, not your dog’s chances. Talk to your vet before stopping it.</p>
  </div>`;
}

function breedBars(rows, breed) {
  const max = Math.max(...rows.map((b) => b.ratio), 1.6) * 1.08;
  return `<div class="bars">${rows.map((b) => `
    <div class="name ${b.breed === breed ? "mine" : ""}">${esc(b.breed)}${b.breed === breed ? " (yours)" : ""}</div>
    <div class="track" title="${esc(b.breed)}: ${b.share_pct}% of these reports vs ${b.usual_share_pct}% of all dog reports">
      <div class="fill" style="width:${(100 * b.ratio) / max}%"></div>
      <div class="ref" style="left:${100 / max}%"></div></div>
    <div class="val">${b.ratio}×</div>`).join("")}</div>`;
}

function breedSection(rec, breed) {
  const higher = rec.breeds.filter((b) => b.higher), usual = rec.breeds.filter((b) => !b.higher);
  const mine = breed && rec.breeds.find((b) => b.breed === breed);
  let line = "";
  if (breed) {
    line = mine ? `<p><b>${esc(breed)}:</b> ${mine.higher
      ? `shows up <b>more often than usual</b>: ${mine.share_pct}% of these reports, vs ${mine.usual_share_pct}% of all dog reports (${mine.ratio}×).`
      : `about as often as usual (${mine.share_pct}% of these reports vs ${mine.usual_share_pct}% of all dog reports).`}</p>`
      : `<p class="meta"><b>${esc(breed)}:</b> not enough reports to say.</p>`;
  }
  return `<h3>Breeds</h3>${line}
    ${higher.length ? `<p>Breeds that show up in these reports <b>more often than usual</b> (1× = their usual share of dog reports):</p>${breedBars(higher.slice(0, 10), breed)}`
      : `<p>No breed stands out: each breed’s share is close to its usual share of dog reports.</p>`}
    ${usual.length ? `<details><summary>Most-reported breeds that are about as usual</summary>${breedBars(usual, breed)}</details>` : ""}`;
}

function signPanel(s, breed, meds) {
  const flagged = s.medicines.filter((m) => m.more_than_usual).slice(0, 8);
  const mine = meds.map((m) => s.medicines.find((x) => x.id === m.id)).filter(Boolean);
  return `<div class="panel">
    <h2>${esc(s.plain)}</h2>
    <p><span class="big">${fmt(s.reports)}</span> FDA reports about dogs mention ${esc(s.plain.toLowerCase())}:
      about ${per100(s.per100)} in every 100 dog reports.</p>
    ${breedSection(s, breed)}
    <h3>Medicines reported with it more often than usual</h3>
    ${flagged.length ? `<ul>${flagged.map((x) => { const m = medById(x.id); return `<li><b>${esc(m.name)}</b>${m.brands.length ? ` (e.g. ${esc(m.brands[0])})` : ""}:
      ${x.share_pct}% of these reports vs ${x.usual_share_pct}% of all dog reports (${x.ratio}×)</li>`; }).join("")}</ul>`
      : `<p class="meta">None stands out.</p>`}
    ${mine.filter((x) => !x.more_than_usual).map((x) => `<p class="meta">${esc(medById(x.id).name)}: about as usual for this sign (${x.share_pct}% vs ${x.usual_share_pct}%).</p>`).join("")}
    <p class="meta">Some of these medicines are given <i>because</i> of the problem, so they show up with it.</p>
  </div>`;
}

function pairPanel(ids, breed) {
  const p = D.pairs[[...ids].sort().join("|")];
  const label = ids.map((i) => signById(i).plain.toLowerCase()).join(" and ");
  if (!p || p.suppressed) return `<div class="panel"><p>Fewer than ${D.min_cell} reports mention ${esc(label)} together.</p></div>`;
  return `<div class="panel"><h2>Both: ${esc(label)}</h2>
    <p><span class="big">${fmt(p.reports)}</span> FDA reports about dogs mention both, about ${per100(p.per100)} in every 100 dog reports.</p>
    ${breedSection(p, breed)}</div>`;
}

function notesPanel(r) {
  const items = ["When it started, and how many times it has happened",
    "Whether your dog is drinking, eating and peeing normally",
    "Every medicine, flea/tick or heartworm product in the last month: name, dose and date given (and the lot number on the box)",
    "Anything new: food, treats, chews, something found on a walk",
    "Age, weight and breed",
    "A photo or video (of vomit, stool, skin, or the episode)"];
  if (r.meds.length) items.unshift(`When the last dose of ${r.meds.map((m) => m.name.toLowerCase()).join(", ")} was given, and how much`);
  return `<div class="panel"><h2>What to tell your vet</h2><ul>${items.map((i) => `<li>${esc(i)}</li>`).join("")}</ul>
    <p class="meta">You can report a suspected side effect to the drug’s maker (the phone number is on the label) or to the FDA. Ask your vet to help.</p></div>`;
}

(async () => {
  try {
    D = await (await fetch("data/fda.json")).json();
  } catch {
    $("#out").innerHTML = `<div class="panel"><p>Couldn’t load the data. Please refresh.</p></div>`;
    return;
  }
  $("#source").innerHTML = `Source: <a href="${esc(D.source_url)}">U.S. FDA Center for Veterinary Medicine adverse event reports, via openFDA</a>.
    ${fmt(D.dog_reports)} dog reports received ${fdaDate(D.first_received)}–${fdaDate(D.last_received)}; FDA data updated ${esc(D.fda_last_updated)}, page built ${esc(D.built)}.`;
  const breeds = [...new Set([...D.signs.flatMap((s) => s.breeds.map((b) => b.breed))])].sort();
  $("#breed").insertAdjacentHTML("beforeend", breeds.map((b) => `<option>${esc(b)}</option>`).join(""));
  $("#med-names").innerHTML = D.medicines.flatMap((m) => [m.name, ...m.brands]).map((n) => `<option value="${esc(n)}">`).join("");
  const ex = ["my dog is vomiting and not drinking", "Librela", "Apoquel", "Bravecto", "shaking after NexGard", "itchy and scratching all the time"];
  $("#examples").innerHTML = ex.map((e) => `<button type="button">${esc(e)}</button>`).join("");
  $("#examples").onclick = (e) => { const b = e.target.closest("button"); if (b) { $("#q").value = b.textContent; run(); } };
  $("#f").onsubmit = (e) => { e.preventDefault(); run(); };
  $("#breed").onchange = () => { if ($("#q").value.trim()) run(); };
  const qs = new URLSearchParams(location.search).get("q");
  if (qs) { $("#q").value = qs; run(); }
})();
