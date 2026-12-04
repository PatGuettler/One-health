/* Pet product safety search: FDA animal drug labels (DailyMed), EPA pet
   pesticide registrations (PPLS), FDA adverse event totals (openFDA). */
(async () => {
  const $ = (s, el = document) => el.querySelector(s);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  const fmt = (n) => Number(n).toLocaleString("en-US");
  const IDX = await (await fetch("data/index.json")).json();
  const NOTICE = Object.fromEntries(IDX.notices.map((n) => [n.id, n]));
  // index rows: [id, name, kind, status, maker, ingredients, species, type, also, notices, rank]
  const P = IDX.products.map(([id, name, kind, status, maker, ings, species, type, also, notices, rank]) =>
    ({ id, name, kind, status, maker, ings, species, type, also, notices, rank,
       hay: [name, maker, ...ings, ...also, type].join(" ").toLowerCase() }));
  const shards = {};
  async function detail(id) {
    const b = parseInt(id, 16) % IDX.meta.buckets;
    shards[b] ??= fetch(`data/p${b}.json`).then((r) => r.json());
    return (await shards[b])[id];
  }

  const ANIMAL_ORDER = ["dog", "cat", "horse", "cattle", "pig", "sheep-goat", "poultry", "rabbit", "ferret", "small-pet",
    "bird", "reptile", "fish", "camelid", "bee", "wild"];
  const KINDS = [["all", "Everything"], ["fda", "Medicines (FDA)"], ["epa", "Pesticides: collars, spot-ons… (EPA)"]];
  const st = { animal: "all", kind: "all", approved: false };
  const SYN = { "flea collar": "collar", "tick collar": "collar", "spot on": "spot-on", "flea shampoo": "shampoo",
    "flea and tick": "flea", "dewormer": "wormer" };

  $("#ex").innerHTML = ["Seresto", "Bravecto", "NexGard", "Frontline", "Apoquel", "Librela", "flea collar", "permethrin"]
    .map((x) => `<button type="button" class="chip" data-q="${esc(x)}">${esc(x)}</button>`).join("");
  function renderFilters() {
    const b = (grp, v, label, on) => `<button type="button" data-${grp}="${v}" aria-pressed="${on}">${esc(label)}</button>`;
    const n = (a) => P.filter((p) => p.species.includes(a)).length;
    $("#filters").innerHTML = `<select data-animal-pick aria-label="Animal"><option value="all">All animals</option>${ANIMAL_ORDER.filter(n).map((a) =>
      `<option value="${a}" ${st.animal === a ? "selected" : ""}>${esc(SP[a][0].toUpperCase() + SP[a].slice(1))} (${fmt(n(a))})</option>`).join("")}</select>` +
      `<span class="sep"></span>` +
      KINDS.map(([v, l]) => b("kind", v, l, st.kind === v)).join("") + `<span class="sep"></span>` +
      b("approved", "1", "FDA-approved or EPA-registered only", st.approved);
  }
  const badge = (p) => {
    const cls = p.kind === "epa" ? "b-epa" : p.rank >= 3 ? "b-ok" : p.rank >= 1 ? "b-mid" : "b-no";
    return `<span class="badge ${cls}">${p.rank >= 2 ? "✓" : p.rank === 0 ? "!" : "·"} ${esc(p.status)}</span>`;
  };
  const SP = { dog: "dogs", cat: "cats", horse: "horses", cattle: "cattle", pig: "pigs", "sheep-goat": "sheep & goats",
    poultry: "poultry", fish: "fish & shrimp", bird: "birds", rabbit: "rabbits", ferret: "ferrets",
    "small-pet": "small pets (hamsters, guinea pigs…)", reptile: "reptiles & amphibians", camelid: "llamas & alpacas",
    bee: "honey bees", wild: "zoo & wild animals" };
  const TYPE = { collar: "Collar", "spot-on": "Spot-on", shampoo: "Shampoo", dip: "Dip", powder: "Powder", spray: "Spray",
    wipe: "Wipe", chewable: "Chewable", other: "Pesticide", household: "Household product, also labelled for pets", Rx: "Prescription", OTC: "Over the counter", VFD: "Vet feed directive" };

  function search(q) {
    let terms = q.toLowerCase().trim();
    for (const [k, v] of Object.entries(SYN)) terms = terms.replace(k, v);
    const words = terms.split(/\s+/).filter(Boolean);
    let r = P.filter((p) => words.every((w) => p.hay.includes(w) || (w === "collar" && p.type === "collar")));
    if (st.animal !== "all") r = r.filter((p) => p.species.includes(st.animal));
    if (st.kind !== "all") r = r.filter((p) => p.kind === st.kind);
    if (st.approved) r = r.filter((p) => p.rank >= 2);
    const first = words[0] || "";
    return r.sort((a, b) => (b.name.toLowerCase().startsWith(first) - a.name.toLowerCase().startsWith(first)) ||
      (b.rank - a.rank) || (b.notices.length - a.notices.length) || a.name.localeCompare(b.name));
  }
  function list(q) {
    const r = search(q);
    history.replaceState(null, "", q ? `?q=${encodeURIComponent(q)}` : location.pathname);
    $("#out").innerHTML = `<p class="count">${fmt(r.length)} product${r.length === 1 ? "" : "s"}${q ? ` for “${esc(q)}”` : ""}${r.length > 60 ? ", showing 60" : ""}</p>
      <div class="list">${r.slice(0, 60).map((p) => `<button class="item" data-id="${p.id}">
        <span class="n">${esc(p.name)}</span>${badge(p)}
        <span class="m">${esc(TYPE[p.type] || p.type)} · ${esc(p.ings.join(", ") || "ingredients not listed")}
          ${p.species.length ? ` · ${esc(p.species.map((s) => SP[s] || s).join(", "))}` : ""} · ${esc(p.maker)}
          ${p.notices.length ? ` · <span class="flag">⚠ Official notice</span>` : ""}</span></button>`).join("")}</div>` +
      (r.length ? "" : `<p class="meta">Nothing found. Try the active ingredient (on the box) or the maker.</p>`) +
      `<p class="meta">Vaccines and some antibody treatments (such as Cytopoint) are licensed by the USDA, not FDA or EPA, so they aren’t listed here. <a href="https://www.aphis.usda.gov/veterinary-biologics">USDA veterinary biologics</a>.</p>`;
  }

  function who(d) {
    if (d.kind === "epa" && d.type === "household") return ["epa", "EPA", "A household pesticide, also labelled for use on pets",
      "EPA registers it. Check the label for which animals and how. Problems go to the maker and EPA."];
    if (d.kind === "epa") return ["epa", "EPA", "Regulated as a pesticide by the EPA",
      "EPA registers it after reviewing safety data. Problems go to the maker and EPA, not the FDA, so FDA counts below miss most of them."];
    if (d.rank >= 3) return ["fda", "FDA", d.status, "FDA reviewed it for safety and effectiveness before approval. Side effects must be reported to FDA."];
    if (d.rank === 2) return ["fda", "FDA", d.status, "FDA allowed it on a limited basis while more evidence is gathered."];
    return ["none", "!", "Not approved by the FDA", "It is listed with FDA, but FDA has not reviewed whether it is safe or works. Many supplements, ear cleaners and older products are in this group."];
  }
  async function show(id) {
    const d = await detail(id);
    if (!d) return;
    history.replaceState(null, "", `?id=${id}`);
    const [cls, seal, head, line] = who(d);
    const facts = [
      d.app_no && ["Approval number", d.app_no], d.reg_no && ["EPA registration", d.reg_no],
      d.rx && ["How it's sold", TYPE[d.rx]], d.type && ["Type", TYPE[d.type] || d.type],
      d.signal_word && ["Label hazard word", d.signal_word], d.restricted && ["Use", "Restricted: certified applicators only"],
      d.form && ["Form", d.form], d.registered && ["Registered", d.registered], d.label_date && ["Label accepted", d.label_date],
      d.updated && ["Label updated", d.updated], d.species.length && ["For", d.species.map((s) => SP[s] || s).join(", ")],
    ].filter(Boolean);
    const reports = d.ingredients.filter((i) => i.fda_reports);
    const sp = d.species.length ? d.species : ["dog", "cat"];
    const rows = [];
    for (const i of reports) for (const s of sp) if (i.fda_reports[s]) rows.push([i, s, i.fda_reports[s]]);
    const max = Math.max(1, ...rows.map((x) => x[2]));
    $("#out").innerHTML = `<div class="detail">
      <button class="back" type="button" data-back>← Results</button>
      <h2>${esc(d.name)}</h2>
      <p class="meta">${esc(d.maker)}${d.also?.length ? ` · also sold as ${esc(d.also.slice(0, 6).join(", "))}` : ""}</p>
      <div class="who"><div class="seal ${cls}" aria-hidden="true">${seal}</div><p><b>${esc(head)}</b>${esc(line)}</p></div>
      ${d.notices.length ? `<h3>Government safety notices</h3>` + d.notices.map((n) => NOTICE[n]).map((n) => `<div class="notice">
        <b>${esc(n.title)}</b><p>${esc(n.summary)}</p>
        <p class="src">${esc(n.agency)}${n.date ? `, ${esc(n.date)}` : ""} · ${n.links.map(([l, u]) => `<a href="${esc(u)}" rel="noopener">${esc(l)}</a>`).join(" · ")}</p></div>`).join("") : ""}
      <dl class="facts">${facts.map(([k, v]) => `<div><dt>${esc(k)}</dt><dd>${esc(v)}</dd></div>`).join("")}</dl>
      <h3>Active ingredients</h3>
      <div class="ings">${d.ingredients.map((i) => `<span class="tag">${esc(i.name)}${i.amount ? ` · ${esc(i.amount)}` : ""}</span>`).join("") || `<span class="meta">Not listed on the label data.</span>`}</div>
      ${d.use ? `<h3>What it's for (label)</h3><p>${esc(d.use)}</p>` : ""}
      ${d.pests?.length ? `<h3>Label says it controls</h3><p>${esc(d.pests.join(", "))}</p>` : ""}
      ${d.warnings?.length ? `<h3>Label warnings</h3>` + d.warnings.map((w, k) => `<details class="warn" ${k === 0 ? "open" : ""}><summary>${esc(w.title)}</summary><p>${esc(w.text)}</p></details>`).join("") : ""}
      <h3>Reports to the FDA, by ingredient</h3>
      ${rows.length ? `<div class="rep">${rows.map(([i, s, n]) => `<span>${esc(i.name)} <small class="meta">${esc(SP[s] || s)}</small></span>
          <span><span class="bar" style="display:block;width:${(100 * n) / max}%"></span></span>
          <a href="../owners/?animal=${encodeURIComponent(s)}&q=${encodeURIComponent(i.name)}">${fmt(n)} reports →</a>`).join("")}</div>
        <p class="meta">All products with that ingredient, any brand. A report is not proof the product caused the problem.${d.kind === "epa" ? " Pesticide problems mostly go to EPA, so these are a small share." : ""}</p>`
        : `<p class="meta">No FDA adverse-event totals for these ingredients${d.kind === "epa" ? " (pesticide incidents are reported to EPA, which does not publish counts per product)" : ""}.</p>`}
      <h3>Official sources</h3>
      <p><a href="${esc(d.label_url)}" rel="noopener">${d.kind === "epa" ? "EPA-accepted label (PDF)" : "Full label on DailyMed"}</a>${d.record_url ? ` · <a href="${esc(d.record_url)}" rel="noopener">EPA product record</a>` : ""}</p>
      <h3>Had a problem?</h3>
      <div class="howto"><div><b>Call your vet</b><br>Bring the product, lot number and dates.</div>
        ${d.kind === "epa" ? `<div><b>Tell the maker and EPA</b><br>Call the number on the label, or the National Pesticide Information Center: <a href="https://npic.orst.edu/">1-800-858-7378</a>.</div>`
          : `<div><b>Tell the maker and FDA</b><br><a href="https://www.fda.gov/animal-veterinary/report-problem/how-report-animal-drug-and-device-side-effects-and-product-problems">How to report to FDA</a>.</div>`}</div>
      <div class="askbox"><div><b>Get alerts about this for your own pet</b><br><span class="meta">Your vet connects once, free, and you see your pet's medicines and any new notices.</span></div>
        <a class="askbtn" href="../ask/?product=${encodeURIComponent(d.name)}${d.species?.length === 1 ? `&species=${encodeURIComponent(d.species[0])}` : ""}">Ask your vet →</a></div>
    </div>`;
    window.scrollTo({ top: $("#out").offsetTop - 12, behavior: "smooth" });
  }

  const run = () => list($("#q").value);
  $("#f").addEventListener("submit", (e) => { e.preventDefault(); run(); });
  $("#q").addEventListener("input", () => { clearTimeout(run.t); run.t = setTimeout(run, 180); });
  $("#ex").addEventListener("click", (e) => { const b = e.target.closest("[data-q]"); if (b) { $("#q").value = b.dataset.q; run(); } });
  $("#filters").addEventListener("change", (e) => {
    if (e.target.matches("[data-animal-pick]")) { st.animal = e.target.value; renderFilters(); run(); }
  });
  $("#filters").addEventListener("click", (e) => {
    const b = e.target.closest("button"); if (!b) return;
    if (b.dataset.animal) st.animal = b.dataset.animal;
    if (b.dataset.kind) st.kind = b.dataset.kind;
    if (b.dataset.approved) st.approved = !st.approved;
    renderFilters(); run();
  });
  $("#out").addEventListener("click", (e) => {
    const it = e.target.closest("[data-id]"); if (it) return show(it.dataset.id);
    if (e.target.closest("[data-back]")) run();
  });
  const m = IDX.meta;
  $("#foot").innerHTML = `Sources: <a href="https://dailymed.nlm.nih.gov/dailymed/">DailyMed</a> animal drug labels (${fmt(m.counts.fda)} products) ·
    <a href="https://www.epa.gov/pesticide-labels">EPA pesticide labels</a> registered for pets (${fmt(m.counts.epa)}) ·
    <a href="https://open.fda.gov/apis/animalandveterinary/event/">FDA adverse event reports</a> to ${esc(m.sources.fda_events_date)} ·
    government notices linked on each product. Built ${esc(m.built)}. Information, not veterinary advice: ask your vet before starting or stopping any product.`;
  renderFilters();
  const params = new URLSearchParams(location.search);
  if (params.get("id")) show(params.get("id"));
  else { $("#q").value = params.get("q") || ""; run(); }
})();
