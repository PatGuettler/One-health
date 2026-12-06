/* Report a problem: guided questions that fill FDA's Form 1932a (fda-1932a.pdf).

   Where it goes depends on the product:
     FDA animal drugs, compounded or unknown products -> Form FDA 1932a to FDA CVM
     EPA-registered flea and tick pesticides           -> NPIC (for EPA) and the maker
     vaccines                                          -> USDA Center for Veterinary Biologics
     pet food and treats                               -> FDA Safety Reporting Portal

   Sending a 1932a:
     with our server  (GET /api/fda-reports/status says ready): the reporter confirms
                      their email with a code and we email the filled form to FDA in
                      their name (copy to them, replies to them).
     without it       the reporter saves the filled form and an email to FDA opens,
                      already written; they attach the form and send. */
(() => {
  const $ = (s, el = document) => el.querySelector(s);
  const $$ = (s, el = document) => [...el.querySelectorAll(s)];
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  const f = $("#rf"), el = f.elements;
  const API = (window.OH && window.OH.reportApi) || "";
  const FDA_TO = "CVM1932a@fda.hhs.gov";
  const STATES = ["Alabama", "Alaska", "Arizona", "Arkansas", "California", "Colorado", "Connecticut", "Delaware", "District of Columbia",
    "Florida", "Georgia", "Hawaii", "Idaho", "Illinois", "Indiana", "Iowa", "Kansas", "Kentucky", "Louisiana", "Maine", "Maryland",
    "Massachusetts", "Michigan", "Minnesota", "Mississippi", "Missouri", "Montana", "Nebraska", "Nevada", "New Hampshire", "New Jersey",
    "New Mexico", "New York", "North Carolina", "North Dakota", "Ohio", "Oklahoma", "Oregon", "Pennsylvania", "Puerto Rico", "Rhode Island",
    "South Carolina", "South Dakota", "Tennessee", "Texas", "Utah", "Vermont", "Virginia", "Washington", "West Virginia", "Wisconsin", "Wyoming"];
  const ABBR = "AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA PR RI SC SD TN TX UT VT VA WA WV WI WY".split(" ");
  const stateName = (s) => { s = String(s || "").trim(); const i = ABBR.indexOf(s.toUpperCase()); return i >= 0 ? STATES[i] : STATES.find((n) => n.toLowerCase() === s.toLowerCase()) || ""; };
  $("#st").innerHTML = `<option value=""></option>` + STATES.map((s) => `<option>${s}</option>`).join("");
  const SIGNS = ["Vomiting", "Diarrhea", "Not eating", "Tired or weak", "Shaking or tremors", "Seizure", "Wobbly walking", "Itching or rash",
    "Hair loss at the spot", "Swelling", "Drinking or peeing more", "Breathing trouble", "Behavior change"];
  $("#signs").innerHTML = SIGNS.map((s) => `<button type="button" class="chip" aria-pressed="false">${s}</button>`).join("");

  /* ---------- steps ---------- */
  const panels = $$("[data-step]"), steps = $$("#steps li");
  let at = 0;
  function go(n) {
    at = n;
    panels.forEach((p, i) => (p.hidden = i !== n));
    steps.forEach((s, i) => { s.className = i < n ? "past" : i === n ? "on" : ""; });
    $("#back").hidden = n === 0;
    $("#next").hidden = n === panels.length - 1;
    if (n === panels.length - 1) review();
    const top = $("#steps").getBoundingClientRect().top + scrollY - 12;
    if (scrollY > top) scrollTo({ top, behavior: "smooth" });
  }
  const errAt = (n, msg) => { $("[data-err]", panels[n]).textContent = msg || ""; return !msg; };
  function check(n) {
    if (n === 0) {
      if (!prod) return errAt(0, "Pick the product, or choose one of the options under the search.");
      if (route().away) return errAt(0, "This one isn't reported to FDA on this form. Use the contacts above.");
      if ((prod.manual) && !el.prod_name.value.trim()) { el.prod_name.focus(); return errAt(0, "Type the product name as it is on the label."); }
    }
    if (n === 1 && !el.species.value) { el.species.focus(); return errAt(1, "Choose the species."); }
    if (n === 2 && !el.what.value.trim() && !signs().length) { el.what.focus(); return errAt(2, "Tell FDA what you saw, in a sentence or two."); }
    if (n === 3) {
      for (const k of ["first", "last", "email"]) if (!el[k].value.trim()) { el[k].focus(); return errAt(3, "Your name and email are needed so FDA can follow up."); }
      if (!el.email.checkValidity()) { el.email.focus(); return errAt(3, "That email doesn't look right."); }
    }
    return errAt(n, "");
  }
  $("#next").addEventListener("click", () => { if (check(at)) go(at + 1); });
  $("#back").addEventListener("click", () => go(at - 1));
  f.addEventListener("submit", (e) => e.preventDefault());
  f.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && e.target.tagName === "INPUT" && e.target.type !== "search" && e.target.id !== "code") { e.preventDefault(); $("#next").click(); }
  });

  /* ---------- 1. product ---------- */
  let P = null, prod = null;
  const shards = {};
  const loadP = () => (P ??= fetch("../products/data/index.json").then((r) => r.json()).then((d) => ({
    buckets: d.meta.buckets,
    rows: d.products.map(([id, name, kind, status, maker, ings, species, type]) =>
      ({ id, name, kind, status, maker, ings, species, type, hay: " " + [name, maker, ...ings].join(" ").toLowerCase() })),
  })));
  async function detail(id) {
    const d = await loadP(), b = parseInt(id, 16) % d.buckets;
    shards[b] ??= fetch(`../products/data/p${b}.json`).then((r) => r.json()).catch(() => ({}));
    return (await shards[b])[id] || {};
  }
  let pt;
  $("#p-q").addEventListener("input", () => { clearTimeout(pt); pt = setTimeout(findP, 120); });
  $("#p-q").addEventListener("focus", loadP, { once: true });
  async function findP() {
    const q = $("#p-q").value.toLowerCase().trim(), list = $("#p-list");
    if (q.length < 2) { list.innerHTML = ""; return; }
    const d = await loadP(), w = q.split(/\s+/);
    const r = d.rows.filter((p) => w.every((x) => p.hay.includes(x)))
      .sort((a, b) => (b.name.toLowerCase().startsWith(w[0]) - a.name.toLowerCase().startsWith(w[0])) || a.name.length - b.name.length);
    list.innerHTML = r.slice(0, 8).map((p) => `<li><button type="button" data-id="${p.id}"><span>${esc(p.name)}</span>
      <small>${esc([p.maker, p.ings.slice(0, 3).join(", "), p.species.slice(0, 3).join(", "), p.kind === "epa" ? "EPA pesticide" : p.type].filter(Boolean).join(" · "))}</small></button></li>`).join("") ||
      `<li class="hint">Nothing by that name. Try the ingredient, or choose "Not in the list".</li>`;
  }
  $("#p-list").addEventListener("click", async (e) => {
    const b = e.target.closest("button[data-id]"); if (!b) return;
    const p = (await loadP()).rows.find((x) => x.id === b.dataset.id);
    pick({ ...p, d: await detail(p.id) });
  });
  $("#p-other").addEventListener("click", (e) => {
    const b = e.target.closest("[data-other]"); if (!b) return;
    const o = b.dataset.other;
    pick({ manual: true, other: o, name: "", maker: "", kind: o === "vaccine" || o === "food" ? o : "fda", ings: [], d: {} });
  });
  function pick(p) {
    prod = p;
    $("#p-search").hidden = true;
    const m = p.manual;
    $("#p-manual").hidden = !m || p.kind !== "fda";
    $("#maker-l").firstChild.textContent = p.other === "compounded" ? "Pharmacy that made it " : "Maker ";
    const label = { vaccine: "A vaccine", food: "Pet food or treat", compounded: "Made by a pharmacy (compounded)", unlisted: "A product not in our list" };
    $("#p-picked").hidden = false;
    $("#p-picked").innerHTML = `<div class="picked"><div><b>${esc(m ? label[p.other] : p.name)}</b>${m ? "" : `<small>${esc(p.maker)}${p.d.app_no ? " · " + esc(p.d.app_no) : ""}${p.d.reg_no ? " · EPA Reg. " + esc(p.d.reg_no) : ""}</small>`}</div>
      <button type="button" class="btn ghost" id="p-change">Change</button></div>`;
    $("#p-change").onclick = () => { prod = null; $("#p-search").hidden = false; $("#p-picked").hidden = true; $("#p-manual").hidden = true;
      $("#p-route").innerHTML = ""; $("#kind-q").hidden = true; $("#next").disabled = false; $("#p-q").focus(); };
    const r = route();
    $("#p-route").innerHTML = `<div class="route${r.away ? " away" : ""}">${r.html}</div>`;
    $("#kind-q").hidden = r.away;
    $("#next").disabled = r.away;
    errAt(0, "");
    if (!m) guessRoute();
    if (m && p.kind === "fda") el.prod_name.focus();
  }
  function route() {
    const p = prod;
    if (p.kind === "epa") return { away: true, html: `<b>Flea and tick pesticides are reported to EPA, not FDA</b>
      <p>${esc(p.name)} is an EPA-registered pesticide. The National Pesticide Information Center takes reports for EPA, and the maker must pass them on too.</p>
      <div class="acts"><a class="btn" href="tel:18008587378">Call NPIC 1-800-858-7378</a>
      <a class="btn ghost" href="mailto:npic@oregonstate.edu?subject=${encodeURIComponent("Pet reaction to " + p.name)}">Email NPIC</a></div>
      <p class="hint" style="margin-top:10px">Also call ${esc(p.maker)}: the number is on the package. If your pet is sick now, call your vet first.</p>` };
    if (p.kind === "vaccine") return { away: true, html: `<b>Vaccines are reported to USDA</b>
      <p>USDA's Center for Veterinary Biologics handles vaccine reactions, with a short online form.</p>
      <div class="acts"><a class="btn" href="https://www.aphis.usda.gov/veterinary-biologics/adverse-event" target="_blank" rel="noopener">Open USDA's form</a>
      <a class="btn ghost" href="tel:18007526255">Call 1-800-752-6255</a></div>
      <p class="hint" style="margin-top:10px">USDA also suggests telling the vaccine's maker; they must report it to USDA.</p>` };
    if (p.kind === "food") return { away: true, html: `<b>Pet food goes to FDA's Safety Reporting Portal</b>
      <p>Keep the bag or can: the lot number and best-by date matter most.</p>
      <div class="acts"><a class="btn" href="https://www.fda.gov/animal-veterinary/report-problem/how-report-pet-food-complaint" target="_blank" rel="noopener">Report pet food to FDA</a></div>` };
    return { away: false, html: `<b>This goes to FDA on Form 1932a</b><p>We fill in FDA's form with your answers. About 3 minutes.</p>` };
  }
  function guessRoute() {
    const form = (prod.d.form || "").toLowerCase(), t = (prod.type || "").toLowerCase();
    el.route.value = /tablet|capsule|chew|paste|granule|powder|suspension|oral/.test(form + t) ? "Oral"
      : /spot|collar|shampoo|spray|topical|ointment|cream|lotion/.test(form + t + prod.name.toLowerCase()) ? "Topical"
      : /injection|injectable/.test(form) ? "Subcutaneous" : "";
  }

  /* ---------- 2 & 3 ---------- */
  el.species.addEventListener("change", () => { $("#other-sp").hidden = el.species.value !== "other"; });
  $("#signs").addEventListener("click", (e) => {
    const b = e.target.closest(".chip"); if (b) b.setAttribute("aria-pressed", b.getAttribute("aria-pressed") !== "true");
  });
  const signs = () => $$("#signs .chip[aria-pressed=true]").map((b) => b.textContent);

  /* ---------- 4. about you ---------- */
  const val = (n) => { const x = el[n]; return x ? (x.value ?? "").trim() : ""; };
  function who() {
    const vet = val("who") === "vet";
    $("#vetq").hidden = !vet;
    $("#vet-box").hidden = vet;
  }
  $$("input[name=who]").forEach((r) => r.addEventListener("change", who));
  $$("input[name=prev]").forEach((r) => r.addEventListener("change", () => { $("#case-l").hidden = val("prev") !== "yes"; }));
  let vet = null;
  const VS = window.VetSearch ? window.VetSearch("../ask/") : null;
  let vt;
  $("#v-q").addEventListener("input", () => { clearTimeout(vt); vt = setTimeout(findV, 150); });
  async function findV() {
    const q = $("#v-q").value.trim(), list = $("#v-list");
    if (!VS || q.length < 2) { list.innerHTML = ""; return; }
    const r = await VS.search(q, null, 6);
    list.innerHTML = r.rows.map((v, i) => `<li><button type="button" data-v="${i}"><span>${esc(v.name)}</span>
      <small>${esc(v.where)}${v.dist != null ? ` · ${v.dist.toFixed(1)} mi` : ""}</small></button></li>`).join("") ||
      `<li class="hint">No practice found. You can type the vet's name below instead.</li>`;
    list.onclick = async (e) => {
      const b = e.target.closest("[data-v]"); if (!b) return;
      vet = await VS.details(r.rows[+b.dataset.v]);
      list.innerHTML = ""; $("#v-q").parentElement.hidden = true;
      $("#v-picked").hidden = false;
      $("#v-picked").innerHTML = `<div class="picked"><div><b>${esc(vet.name)}</b><small>${esc(vet.where)}${vet.phone ? " · " + esc(vet.phone) : ""}</small></div>
        <button type="button" class="btn ghost" id="v-change">Change</button></div>`;
      $("#v-change").onclick = () => { vet = null; $("#v-picked").hidden = true; $("#v-q").parentElement.hidden = false; $("#v-q").focus(); };
    };
  }

  /* ---------- prefill: link from the owner app, or the signed-in account ---------- */
  const qs = new URLSearchParams(location.search);
  try {
    const role = JSON.parse(localStorage.getItem("onehealth-demo-role") || "null");
    const PEOPLE = { owner: ["Elena", "Abernathy", "elena.abernathy@example.com", "own"], caregiver: ["Sam", "Rivera", "sam.sitter@example.net", "oth"],
      vet: ["Maya", "Ortiz", "maya.ortiz@cedarhollow.example", "vet"] };
    const p = PEOPLE[role];
    if (p) { el.first.value = p[0]; el.last.value = p[1]; el.email.value = p[2]; $(`input[name=who][value=${p[3]}]`).checked = true; }
  } catch { /* private mode */ }
  for (const k of ["pet", "breed", "species", "first", "last", "email", "phone"]) if (qs.get(k) && el[k]) el[k].value = qs.get(k);
  if (qs.get("lot")) el.lot.value = qs.get("lot");
  if (/^\d{4}-\d{2}-\d{2}$/.test(qs.get("given") || "")) el.d_start.value = qs.get("given");
  if (qs.get("sex")) { const s = { male: "m", female: "f", "male neutered": "mn", "female spayed": "fs", mn: "mn", fs: "fs", m: "m", f: "f" }[qs.get("sex").toLowerCase().replace(/[^a-z ]/g, "")]; if (s) $(`input[name=sex][value=${s}]`).checked = true; }
  if (qs.get("who")) { const r = $(`input[name=who][value="${CSS.escape(qs.get("who"))}"]`); if (r) r.checked = true; }
  who();
  if (qs.get("product")) {
    (async () => {
      const name = qs.get("product").toLowerCase(), d = await loadP();
      const p = d.rows.find((x) => x.name.toLowerCase() === name) || d.rows.find((x) => x.name.toLowerCase().startsWith(name.split(" ")[0]));
      if (p) pick({ ...p, d: await detail(p.id) });
      else { $("#p-q").value = qs.get("product"); findP(); }
    })();
  }
  $("#other-sp").hidden = el.species.value !== "other";

  /* ---------- fill FDA's form ---------- */
  const mdy = (iso) => { const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso || ""); return m ? [m[2], m[3], m[1]] : ["", "", ""]; };
  const days = (a, b) => { if (!a || !b) return ""; const n = Math.round((new Date(b) - new Date(a)) / 864e5); return n >= 0 ? `${n} day${n === 1 ? "" : "s"}` : ""; };
  const SPEC = { dog: "dog[0].dog", cat: "cat[0].cat", horse: "horse[0].horse", rabbit: "rab[0].rabbit", ferret: "fer[0].ferret",
    guinea: "gpig[0].guinea", cattle: "cattle[0].cattle", goat: "goat[0].goat", sheep: "sheep[0].sheep", pig: "pig[0].pig",
    parrot: "par[0].parrot", cockatiel: "cktl[0].cockatiel", budgie: "budg[0].bud", fish: "fish[0].fish", other: "oth[0].other" };
  const SPECIES = Object.fromEntries($$("option", el.species).map((o) => [o.value, o.textContent]));
  const FORMS = ["Aerosol", "Capsule", "Cream", "Elixir", "Gel", "Granule", "Implant", "Injection", "Liquid", "Lotion", "Oil", "Ointment", "Paste",
    "Patch", "Pellet", "Powder", "Soap", "Solution", "Solution/drops", "Spray", "Suspension", "Syrup", "Tablet", "Tablet, chewable", "Tag"];
  const formOf = (s) => {
    s = (s || "").toLowerCase().replace(/\s*\/\s*/, "/");
    return FORMS.find((x) => x.toLowerCase() === s) || FORMS.find((x) => s.startsWith(x.toLowerCase())) ||
      (/shampoo/.test(s) ? "Soap" : /solution|concentrate/.test(s) ? "Solution" : "");
  };
  function answers() {
    const p = prod || { d: {}, ings: [] }, manual = p.manual;
    const product = manual ? val("prod_name") : p.name, maker = manual ? val("prod_maker") : p.maker;
    const wt = parseFloat(val("weight")), lb = isNaN(wt) ? "" : String(Math.round((val("weight_unit") === "kg" ? wt * 2.20462 : wt) * 10) / 10);
    const ings = (p.d.ingredients || p.ings.map((n) => ({ name: n }))).slice(0, 3);
    const kind = val("kind") || "ae";
    const sg = signs();
    const story = [val("what"), sg.length ? `Signs: ${sg.join(", ")}.` : "", kind === "loe" ? "The product did not work as expected (lack of effect)." : ""].filter(Boolean).join("\n\n");
    return { product, maker, lb, ings, kind, signs: sg, story, manual, other: p.other,
      species: val("species") === "other" ? val("species_other") || "Other" : SPECIES[val("species")] || "",
      age: val("age") ? `${val("age")} ${val("age_unit")}` : "" };
  }
  let TEMPLATE = null;
  async function buildPdf() {
    const a = answers(), { PDFDocument, StandardFonts } = PDFLib;
    TEMPLATE ??= fetch("fda-1932a.pdf").then((r) => { if (!r.ok) throw new Error("form"); return r.arrayBuffer(); });
    const doc = await PDFDocument.load(await TEMPLATE), form = doc.getForm();
    const font = await doc.embedFont(StandardFonts.Helvetica);
    const N = (n) => "topmostSubform[0]." + n;
    const T = (n, v, size = 9) => { if (v == null || v === "") return; try { const t = form.getTextField(N(n)); t.acroField.setDefaultAppearance(`/Helv ${size} Tf 0 g`); t.setText(String(v).slice(0, t.getMaxLength() || 4000)); } catch (e) { console.warn(n, e); } };
    const C = (n) => { try { form.getCheckBox(N(n)).check(); } catch (e) { console.warn(n, e); } };
    const D = (n, v) => { if (!v) return; try { form.getDropdown(N(n)).select(v); } catch (e) { console.warn(n, e); } };
    const date3 = (pg, sfx, iso) => { const [m, d, y] = mdy(iso); T(`${pg}.month${sfx}[0]`, m); T(`${pg}.day${sfx}[0]`, d); T(`${pg}.year${sfx}[0]`, y); };
    const today = new Date().toISOString().slice(0, 10);

    // page 1: report and reporter
    C("Page1[0].LsubT[0].ini[0].ini[0]");
    C({ ae: "Page1[0].LrepT[0].ae[0].adev[0]", loe: "Page1[0].LrepT[0].ae[0].adev[0]", pp: "Page1[0].LrepT[0].pp[0].prod[0]", pue: "Page1[0].LrepT[0].pue[0].both[0]" }[a.kind]);
    date3("Page1[0]", 1, today);
    const person = (pre, pg, v) => {
      T(`${pg}.${pre}firstname[0]`, v.first); T(`${pg}.${pre}lastname[0]`, v.last); T(`${pg}.${pre}streetaddress[0]`, v.street);
      T(`${pg}.${pre}city[0]`, v.city); T(`${pg}.${pre}postcode[0]`, v.zip); T(`${pg}.${pre}telephone[0]`, v.phone); T(`${pg}.${pre}email[0]`, v.email);
      if (stateName(v.state)) D(`${pg}.${pre}state[0]`, stateName(v.state));
      if (v.first || v.last || v.city) D(`${pg}.${pre}country[0]`, "United States");
    };
    const me = { first: val("first"), last: val("last"), street: val("street"), city: val("city"), state: val("state"), zip: val("zip"), phone: val("phone"), email: val("email") };
    person("rep01", "Page1[0]", me);
    C({ vet: "Page1[0].LsCat[0].vet[0].vet[0]", own: "Page1[0].LsCat[0].own[0].ani[0]", othHC: "Page1[0].LsCat[0].othHC[0].othpro[0]", oth: "Page1[0].LsCat[0].oth[0].oth[0]" }[val("who")]);
    if (val("prev") === "yes") { C("Page1[0].LprevRep[0].yes[0].yes[0]"); T("Page1[0].caseno[0]", val("prev_case")); } else C("Page1[0].LprevRep[0].no[0].no[0]");
    if (el.noid.checked) C("Page1[0].noID[0]");
    C(val("pref") === "tel" ? "Page1[0].LprefCont[0].tel[0].tele[0]" : "Page1[0].LprefCont[0].em[0].email[0]");
    // the vet who can be contacted: the reporter if a vet, else the practice they picked
    if (val("who") === "vet") person("rep02", "Page1[0]", me);
    else if (vet || val("vet_name")) {
      const nm = val("vet_name").replace(/^dr\.?\s+/i, "").split(/\s+/);
      person("rep02", "Page1[0]", { first: nm.length > 1 ? "Dr. " + nm.slice(0, -1).join(" ") : "", last: [nm.length ? nm[nm.length - 1] : "", vet ? `(${vet.name})` : ""].filter(Boolean).join(" "),
        city: vet?.town, state: vet?.st, zip: vet?.zip, phone: vet?.phone, email: vet?.email });
    }
    // page 2: owner and product
    if (val("who") === "own") person("rep03", "Page2[0]", me);
    else if (val("owner_name")) { const n = val("owner_name").split(/\s+/); person("rep03", "Page2[0]", { first: n.slice(0, -1).join(" "), last: n[n.length - 1] }); }
    T("Page2[0].prodname[0]", a.product + (prod?.d?.app_no ? ` (${prod.d.app_no})` : ""));
    C(a.other === "compounded" ? "Page2[0].Lcomp[0].yes[0].yescom[0]" : a.other === "unlisted" ? "Page2[0].Lcomp[0].unc[0].uncertain[0]" : "Page2[0].Lcomp[0].no[0].nocom[0]");
    T("Page2[0].diagnosis[0]", val("reason"));
    D("Page2[0].p01formulation[0]", formOf(prod?.d?.form));
    a.ings.forEach((g, i) => { T(`Page2[0].Table1[0].Row${i + 1}[0].item${i + 1}[0]`, g.name); T(`Page2[0].Table1[0].Row${i + 1}[0].strength${i + 1}[0]`, g.amount); });
    date3("Page2[0]", "", val("d_start")); date3("Page2[0]", 2, val("d_stop"));
    if (el.once.checked) { try { form.getCheckBox(N("Page2[0].durationoncedisplay[0]")).check(); } catch { /* optional */ } }
    else { const n = days(val("d_start"), val("d_stop")); if (n) { T("Page2[0].durationdisplay[0]", parseInt(n, 10) + 1); D("Page2[0].durationunitdisplay[0]", "Day"); } }
    T("Page2[0].doseadm[0]", val("dose")); T("Page2[0].interval[0]", val("freq"));
    D("Page2[0].p01administrationroute[0]", val("route"));
    C(`Page2[0].Ladmin[0].${val("by") || "own"}[0].${val("by") || "own"}[0]`);
    T("Page2[0].lotno[0]", val("lot"));
    // page 3: maker, outcome, animal
    T("Page3[0].maufname[0]", a.maker);
    if (val("who") === "vet") C(`Page3[0].Lsusp[0].${val("susp") || "unk"}[0].${val("susp") || "unk"}[0]`);
    T("Page3[0].treatment[0]", val("treatment"));
    if (val("stopped")) C({ yes: "Page3[0].LstopAE[0].yes[0].yes1[0]", no: "Page3[0].LstopAE[0].no[0].no1[0]", na: "Page3[0].LstopAE[0].na[0].not1[0]" }[val("stopped")]);
    if (val("again")) C({ yes: "Page3[0].LreintAE[0].yes[0].yes2[0]", no: "Page3[0].LreintAE[0].no[0].no2[0]", na: "Page3[0].LreintAE[0].na[0].not2[0]" }[val("again")]);
    if (val("outcome")) C({ rec: "Page3[0].Loutcome[0].rec[0].rec[0]", death: "Page3[0].Loutcome[0].die[0].death[0]", sick: "Page3[0].Loutcome[0].oth[0].oth[0]", unk: "Page3[0].Loutcome[0].oth[0].oth[0]" }[val("outcome")]);
    if (SPEC[val("species")]) C(`Page3[0].Lspec[0].${SPEC[val("species")]}[0]`);
    if (val("species") === "other") T("Page3[0].Lspec[0].oth[0].otherspec1[0]", val("species_other"));
    T("Page3[0].breed[0]", val("breed"));
    if (val("sex")) C({ m: "Page3[0].Lgen[0].male[0].male[0]", f: "Page3[0].Lgen[0].fem[0].fem[0]", mn: "Page3[0].Lgen[0].mneu[0].maln[0]", fs: "Page3[0].Lgen[0].fneu[0].femn[0]" }[val("sex")]);
    T("Page3[0].age[0]", a.age); T("Page3[0].weight[0]", a.lb);
    if (val("health")) C(`Page3[0].Lstat[0].${val("health")}[0].${val("health")}[0]`);
    T("Page3[0].numtreated[0]", val("n_treated") || "1"); T("Page3[0].numaffected[0]", val("n_affected") || "1");
    // page 4: timing, other problems and products
    date3("Page4[0]", "", val("d_event"));
    T("Page4[0].first[0]", days(val("d_start"), val("d_event")));
    T("Page4[0].last[0]", days(val("d_stop"), val("d_event")));
    if (val("other_probs")) { C("Page4[0].LprobConc[0].yes[0].yes1[0]"); T("Page4[0].clinicalprob[0]", val("other_probs")); } else C("Page4[0].LprobConc[0].none[0].none1[0]");
    if (val("other_meds")) { C("Page4[0].LprodConc[0].yes[0].yes2[0]"); T("Page4[0].prodadmin[0]", val("other_meds")); } else C("Page4[0].LprodConc[0].none[0].none2[0]");
    // page 5: the story
    T("Page5[0].describe[0]", a.story, 10);
    form.updateFieldAppearances(font);
    // viewers that redraw fields look fonts up by the name pdf-lib wrote, so list it in the form's resources
    try {
      const { PDFName, PDFDict } = PDFLib, dr = form.acroForm.dict.lookup(PDFName.of("DR"), PDFDict);
      dr.lookup(PDFName.of("Font"), PDFDict).set(PDFName.of(font.name), font.ref);
    } catch (e) { console.warn("DR", e); }
    return doc.save();
  }

  /* ---------- 5. review and send ---------- */
  let pdfBytes = null, pdfUrl = null;
  const fileName = () => `FDA-1932a-${(answers().product || "report").replace(/[^\w]+/g, "-").replace(/^-|-$/g, "").slice(0, 40)}.pdf`;
  async function review() {
    const a = answers();
    const rows = [["Product", a.product + (a.maker ? ` (${a.maker})` : "")], ["Animal", [a.species, val("breed"), a.age, a.lb && a.lb + " lb"].filter(Boolean).join(", ")],
      ["What happened", a.story.split("\n\n").slice(0, 2).join(" ")], ["Reporter", `${val("first")} ${val("last")} · ${val("email")}`]];
    $("#sum").innerHTML = rows.map(([k, v]) => `<dt>${k}</dt><dd>${esc(v)}</dd>`).join("");
    $("#sent").innerHTML = "";
    try {
      pdfBytes = await buildPdf();
      if (pdfUrl) URL.revokeObjectURL(pdfUrl);
      pdfUrl = URL.createObjectURL(new Blob([pdfBytes], { type: "application/pdf" }));
      $("#pv").src = pdfUrl; $("#pv-open").href = pdfUrl;
    } catch (e) {
      console.error(e);
      $("#sent").innerHTML = `<p class="err">We couldn't fill in the form here. You can still report on FDA's site: <a href="https://www.fda.gov/reportanimalae" target="_blank" rel="noopener">fda.gov/reportanimalae</a>.</p>`;
    }
    const sub = `Form FDA 1932a: ${a.product} - ${a.species || "animal"}`;
    const body = `Hello,\n\nPlease find attached my completed Form FDA 1932a reporting a suspected ${a.kind === "pp" ? "product problem" : a.kind === "loe" ? "lack of effect" : "adverse event"} with ${a.product}${a.maker ? ` (${a.maker})` : ""} in my ${(a.species || "animal").toLowerCase()}.\n\n${a.story}\n\nThank you,\n${val("first")} ${val("last")}\n${val("email")}${val("phone") ? "\n" + val("phone") : ""}`;
    $("#mail-btn").href = `mailto:${FDA_TO}?subject=${encodeURIComponent(sub)}&body=${encodeURIComponent(body)}`;
    const file = pdfBytes && new File([pdfBytes], fileName(), { type: "application/pdf" });
    $("#share-btn").hidden = !(file && navigator.canShare && navigator.canShare({ files: [file] }));
    $("#share-btn").onclick = () => navigator.share({ files: [file], title: sub, text: `Send to ${FDA_TO}\n\n${body}` }).catch(() => {});
    if (signedIn && signedIn.email !== val("email").toLowerCase()) signedIn = null;
    authUi();
  }
  $("#dl-btn").addEventListener("click", () => {
    if (!pdfUrl) return;
    const a = document.createElement("a"); a.href = pdfUrl; a.download = fileName(); document.body.append(a); a.click(); a.remove();
    $("#dl-btn").innerHTML = `<svg viewBox="0 0 24 24"><path d="M5 12l5 5L20 7"/></svg>Saved`;
  });

  /* sending through our server, in the reporter's name */
  let server = null, signedIn = null, reqId = null;
  const call = async (path, body, token) => {
    const r = await fetch(API + path, { method: body ? "POST" : "GET", headers: { "Content-Type": "application/json", ...(token ? { Authorization: "Bearer " + token } : {}) },
      body: body ? JSON.stringify(body) : undefined });
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(typeof j.detail === "string" ? j.detail.charAt(0).toUpperCase() + j.detail.slice(1) + "." : "That didn't work. Try again.");
    return j;
  };
  (async () => {
    try {
      const ctl = new AbortController(); setTimeout(() => ctl.abort(), 4000);
      const r = await fetch(API + "/api/fda-reports/status", { signal: ctl.signal });
      const j = r.ok && (r.headers.get("content-type") || "").includes("json") ? await r.json() : null;
      if (j && j.ready) { server = j; $("#send-server").hidden = false; $("#send-self").querySelector("b").textContent = "Or send it from your own email"; }
    } catch { /* static site: the reporter sends it from their own email */ }
  })();
  function authUi() {
    $("#auth").hidden = !!signedIn;
    $("#send-btn").hidden = !signedIn;
    if (signedIn) $("#send-btn").lastChild.textContent = `Send to FDA as ${val("first")} ${val("last")}`;
  }
  $("#code-btn").addEventListener("click", async () => {
    $("#send-err").textContent = "";
    try {
      const j = await call("/api/fda-reports/code", { email: val("email") });
      reqId = j.request_id;
      $("#code-to").textContent = val("email"); $("#code-box").hidden = false; $("#code").value = ""; $("#code").focus();
      $("#code-btn").lastChild.textContent = "Send a new code";
      if (j.dev_code) $("#code").value = j.dev_code, $("#code").dispatchEvent(new Event("input"));
    } catch (e) { $("#send-err").textContent = e.message; }
  });
  $("#code").addEventListener("input", async () => {
    const c = $("#code").value.replace(/\D/g, "");
    if (c.length !== 6) return;
    try {
      const j = await call("/api/fda-reports/verify", { request_id: reqId, code: c, email: val("email") });
      signedIn = { email: val("email").toLowerCase(), token: j.token };
      authUi();
    } catch (e) { $("#send-err").textContent = e.message; }
  });
  $("#send-btn").addEventListener("click", async () => {
    const b = $("#send-btn"); b.disabled = true; $("#send-err").textContent = "";
    try {
      let bin = ""; const u = new Uint8Array(pdfBytes);
      for (let i = 0; i < u.length; i += 0x8000) bin += String.fromCharCode.apply(null, u.subarray(i, i + 0x8000));
      const a = answers();
      const j = await call("/api/fda-reports", {
        pdf_base64: btoa(bin), file_name: fileName(), consent: el.consent.checked,
        reporter: { first: val("first"), last: val("last"), email: val("email"), phone: val("phone"), role: val("who") },
        summary: { product: a.product, maker: a.maker, kind: a.kind, species: a.species, breed: val("breed"), sex: val("sex"), age: a.age,
          weight_lb: a.lb, signs: a.signs, outcome: val("outcome"), route: val("route"), event_date: val("d_event") },
      }, signedIn.token);
      $("#send-server").hidden = true; $("#send-self").hidden = true; $("#back").hidden = true;
      $("#sent").innerHTML = `<div class="done"><b>${/fda\.hhs\.gov$/i.test(j.to) ? "Sent to FDA." : "Sent."}</b>Your report went to ${esc(j.to)} in your name, reference ${esc(j.id)}.
        A copy is in your inbox at ${esc(val("email"))}, and FDA's reply will come straight to you.</div>`;
    } catch (e) { $("#send-err").textContent = e.message; b.disabled = false; }
  });

  go(0);
})();
