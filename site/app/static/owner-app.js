"use strict";
/* Owner and caregiver app.

   OA_OFFLINE: the static site (GitHub Pages) has no server, so this mirrors
   the server's rules in the browser: the code goes only to the contact on
   file, codes expire and lock, caregivers need an owner's invite, and reports
   become low-confidence cases in the clinic's review queue.

   ownerApp(): the phone screens, used with the server or offline alike. */

const OA_OFFLINE = (() => {
  const KEY = "onehealth-owner-app";
  const blank = () => ({ users: {}, links: [], reports: [], cases: [], messages: [], requests: {}, seq: 0 });
  let st;
  const store = () => {
    if (!st) {
      try { st = { ...blank(), ...(JSON.parse(localStorage.getItem(KEY) || "null") || {}) }; } catch { st = blank(); }
    }
    return st;
  };
  const save = () => { try { localStorage.setItem(KEY, JSON.stringify(st)); } catch { /* private mode */ } };
  const reset = () => { st = blank(); save(); };
  const norm = (c) => {
    c = String(c || "").trim().toLowerCase();
    if (c.includes("@")) return c;
    const d = c.replace(/\D/g, "");
    return d.length >= 10 ? d.slice(-10) : d;
  };
  const mask = (c) => (c.includes("@") ? `${c[0]}•••@${c.split("@")[1]}` : `•••-•••-${c.replace(/\D/g, "").slice(-4)}`);
  const rid = () => Math.random().toString(36).slice(2, 12);
  const fail = (status, msg) => Object.assign(new Error(msg), { status });
  const reEsc = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  let dataP;
  const data = (getJSON) => (dataP ??= getJSON("owner_app.json"));

  function send(to, text) { const s = store(); s.seq += 1; s.messages.push({ id: s.seq, to, text }); save(); }
  function newRequest(contact, targets, role, vouched, intro = "") {
    const id = rid(), code = String(Math.floor(Math.random() * 1e6)).padStart(6, "0");
    store().requests[id] = { contact, targets, role, vouched, code, tries: 0, expires: Date.now() + 15 * 60e3 };
    send(contact, `${intro}Your One Health code is ${code}. It expires in 15 minutes.${role !== "owner" ? ` Invite: ${id}` : ""}`);
    return id;
  }
  function extract(text, vocab) {
    const found = [];
    for (const sentence of text.toLowerCase().split(/(?<=[.!?;])\s+/)) {
      for (const [pt, terms] of Object.entries(vocab.terms)) {
        for (const t of terms) {
          const i = sentence.search(new RegExp(`\\b${reEsc(t)}`));
          if (i < 0) continue;
          const before = sentence.slice(Math.max(0, i - 40), i);
          if ([...vocab.negation, ...vocab.hypothetical].some((c) => before.includes(c))) continue;
          if (!found.includes(pt)) found.push(pt);
          break;
        }
      }
    }
    return found;
  }

  async function route(p, q, opts, getJSON) {
    const s = store(), d = await data(getJSON);
    const body = opts.body ? JSON.parse(opts.body) : {};
    const auth = () => {
      const u = ((opts.headers || {}).Authorization || "").replace("Bearer ", "");
      if (!s.users[u]) throw fail(401, "sign in again");
      return u;
    };
    const animal = (cid, pid) => d.samples.find((x) => x.clinic_id === cid && x.patient_id === pid);
    const linkOf = (uid, cid, pid) =>
      s.links.find((l) => l.uid === uid && l.clinic_id === cid && l.patient_id === pid && !l.revoked);
    let m;
    if (p === "app/clinics") return d.clinics;
    if (p === "app/samples") return d.samples.filter((x) => !s.links.some((l) => l.patient_id === x.patient_id && !l.revoked));
    if (p === "dev/messages") return s.messages.filter((x) => x.id > Number(q.get("after") || 0));
    if (p === "link/request") {
      const want = norm(body.contact);
      const hits = d.samples.filter((x) => (body.microchip
        ? x.microchip === String(body.microchip).trim()
        : x.clinic_id === body.clinic_id && x.patient_id === String(body.patient_id || "").trim().toUpperCase())
        && want && [norm(x.phone), norm(x.email)].includes(want));
      const answer = { sent_to: "the phone or email your clinic has on file" };
      if (!hits.length) return { request_id: rid(), ...answer };
      const onFile = norm(hits[0].email) === want ? hits[0].email : hits[0].phone;
      return { request_id: newRequest(onFile, hits.map((h) => [h.clinic_id, h.patient_id]), "owner", null), ...answer };
    }
    if (p === "link/verify") {
      const r = s.requests[body.request_id];
      if (!r || r.used || r.tries >= 5 || r.expires < Date.now()) throw fail(403, "Code expired or not valid. Ask for a new one.");
      if (String(body.code).trim() !== r.code) { r.tries += 1; save(); throw fail(403, "Wrong code"); }
      const uid = "u-" + norm(r.contact);
      s.users[uid] = { contact: r.contact };
      for (const [cid, pid] of r.targets) {
        s.links = s.links.filter((l) => !(l.uid === uid && l.clinic_id === cid && l.patient_id === pid));
        s.links.push({ uid, clinic_id: cid, patient_id: pid, role: r.role, vouched: r.vouched });
      }
      r.used = true; save();
      return { token: uid, user_id: uid };
    }
    if (p === "me/animals") {
      const uid = auth();
      return s.links.filter((l) => l.uid === uid && !l.revoked).map((l) => {
        const a = animal(l.clinic_id, l.patient_id);
        return { clinic_id: l.clinic_id, local_patient_id: l.patient_id, role: l.role, name: a.name, clinic: a.clinic };
      });
    }
    if ((m = p.match(/^me\/animals\/([\w-]+)\/([\w-]+)(?:\/(reports|invite|people\/(.+)))?$/))) {
      const uid = auth(), [, cid, pid, sub, target] = m;
      const link = linkOf(uid, cid, pid);
      if (!link) throw fail(403, "not linked to this animal");
      const a = animal(cid, pid);
      if (!sub) {
        const out = { clinic_id: cid, patient_id: pid, name: a.name, clinic: a.clinic, role: link.role,
          species: a.species, breed: a.breed, sex: a.sex, medicines: a.medicines,
          reports: s.reports.filter((r) => r.uid === uid && r.patient_id === pid).sort((x, y) => (x.date < y.date ? 1 : -1)) };
        if (link.role === "owner") {
          out.people = s.links.filter((l) => l.clinic_id === cid && l.patient_id === pid && !l.revoked)
            .sort((x, y) => (x.role !== "owner") - (y.role !== "owner"))
            .map((l) => ({ user_id: l.uid, role: l.role, contact: mask(s.users[l.uid].contact), you: l.uid === uid }));
        }
        return out;
      }
      if (sub === "reports") {
        const text = String(body.text || ""), day = body.date || new Date().toISOString().slice(0, 10);
        const findings = extract(text, d);
        if (body.temp_c >= 39.7) findings.push("Pyrexia");
        s.reports.push({ uid, clinic_id: cid, patient_id: pid, date: day, text, findings, role: link.role });
        // link each finding to a medicine given 1-30 days before, as the server does
        const meds = a.medicines.filter((x) => { const g = (new Date(day) - new Date(x.date)) / 864e5; return g >= 1 && g <= 30; });
        let red = text;
        for (const [w, tag] of [[a.name, "[PET]"], ...a.owner.split(" ").map((x) => [x, "[OWNER]"])]) {
          red = red.replace(new RegExp(`\\b${reEsc(w)}\\b`, "g"), tag);
        }
        for (const med of meds) {
          const days = Math.round((new Date(day) - new Date(med.date)) / 864e5);
          for (const f of findings) {
            s.seq += 1;
            s.cases.push({ case_id: 900000 + s.seq, clinic_id: cid, status: "suspected", outcome: null,
              episode: `app-${cid}-${pid}-${day}`,
              confidence: "low", source: "linked_user", record_kind: `linked_user:${link.role}`,
              patient_name: a.name, patient_id: pid, owner: a.owner, visit_date: day, raw_note: text,
              product: med.product, lot: med.lot, preferred: f, soc: d.soc[f] || "General signs or symptoms",
              sentence: red, days_since_dose: days,
              report: { title: "DRAFT suspected adverse drug event report",
                status: "Draft - to be reviewed and submitted by the attending veterinarian",
                product: { name: med.product, lot: med.lot },
                animal: { species: a.species, breed: a.breed, sex: a.sex },
                event: { preferred_term: f, system_organ_class: d.soc[f] || "General signs or symptoms",
                  days_since_dose: days, outcome: "Not yet recorded" },
                narrative_source: red, submit_to: ["Manufacturer (per label contact)", "FDA CVM (Form FDA 1932a)"] } });
          }
        }
        save();
        return { findings, sent_to: a.clinic };
      }
      if (sub === "invite") {
        if (link.role !== "owner") throw fail(403, "Only the owner can invite people.");
        return { request_id: newRequest(String(body.contact).trim(), [[cid, pid]], body.role, uid,
          `You've been invited to help care for ${a.name}. ` ) };
      }
      if (target) {
        if (link.role !== "owner" && target !== uid) throw fail(403, "Only the owner can remove people.");
        s.links.filter((l) => l.uid === target && l.clinic_id === cid && l.patient_id === pid).forEach((l) => { l.revoked = true; });
        save();
        return { removed: target };
      }
    }
    throw fail(404, "not found");
  }
  return { store, route, reset };
})();

/* ---------- the phone screens ---------- */
/* Demo sign-in: runs the real link flow (request a code to the contact on
   file, read it from the dev inbox, verify). A caregiver is invited by that
   owner first. Returns the session token. */
async function demoOwnerSignIn(api, kind) {
  const post = (path, body, token) => api(path, { method: "POST", body: JSON.stringify(body),
    headers: { "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}) } });
  const codeFor = async (to) => {
    const msgs = (await api("/api/dev/messages?after=0")).filter((m) => m.to === to);
    const m = msgs[msgs.length - 1];
    return { code: m.text.match(/code is (\d{6})/)[1], invite: (m.text.match(/Invite: (\S+)/) || [])[1], id: m.id };
  };
  // same animal for the owner and the sitter, across sign-ins
  let s = null;
  try { s = JSON.parse(localStorage.getItem("onehealth-demo-pet") || "null"); } catch { /* private mode */ }
  if (!s) {
    s = (await api("/api/app/samples"))[0];
    try { localStorage.setItem("onehealth-demo-pet", JSON.stringify(s)); } catch { /* private mode */ }
  }
  const r = await post("/api/link/request", { contact: s.phone, clinic_id: s.clinic_id, patient_id: s.patient_id });
  let c = await codeFor(s.phone);
  let token = (await post("/api/link/verify", { request_id: r.request_id, code: c.code })).token;
  if (kind === "caregiver") {
    const who = "sam.sitter@example.net";
    await post(`/api/me/animals/${encodeURIComponent(s.clinic_id)}/${encodeURIComponent(s.patient_id)}/invite`,
      { contact: who, role: "sitter" }, token);
    c = await codeFor(who);
    token = (await post("/api/link/verify", { request_id: c.invite, code: c.code })).token;
  }
  return { token, lastMsg: c.id, label: kind === "caregiver" ? `${s.name} (sitter)` : `${s.name} (owner)` };
}

function ownerApp({ api, $, esc, demo, onSignOut }) {
  const TOKEN_KEY = "onehealth-owner-session";
  const ACCOUNTS_KEY = "onehealth-owner-accounts";
  const get = (k, d) => { try { return JSON.parse(localStorage.getItem(k) || "null") ?? d; } catch { return d; } };
  const put = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch { /* private mode */ } };
  let token = get(TOKEN_KEY, null);
  let lastMsg = 0, messages = [];
  if (demo) {
    token = demo.token; lastMsg = demo.lastMsg; put(TOKEN_KEY, token);
    put(ACCOUNTS_KEY, [{ token, label: demo.label }, ...get(ACCOUNTS_KEY, []).filter((a) => a.label !== demo.label)].slice(0, 4));
  }
  let view = { screen: token ? "animals" : "start" };
  const screen = $("#oa-screen"), toast = $("#oa-toast");
  const authed = (path, opts = {}) => api(path, { ...opts, headers: { ...(opts.headers || {}), Authorization: `Bearer ${token}`,
    ...(opts.body ? { "Content-Type": "application/json" } : {}) } });
  const post = (path, body, a = false) => (a ? authed : api)(path, { method: "POST", body: JSON.stringify(body),
    headers: { "Content-Type": "application/json" } });
  const errText = (e) => String(e.message || e).replace(/^\d{3}\s*/, "").replace(/^\{"detail":"(.*)"\}$/, "$1");
  const go = (v) => { view = v; render(); };
  const fmtDate = (d) => new Date(d + "T12:00:00").toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
  // the report page fills FDA's Form 1932a; start it with this animal and its latest medicine
  const reportLink = (a) => {
    const m = a.medicines[0] || {}, sp = { canine: "dog", feline: "cat", equine: "horse" }[String(a.species || "").toLowerCase()] || "";
    const q = new URLSearchParams({ pet: a.name, breed: a.breed || "", sex: a.sex || "", species: sp, product: m.product || "", lot: m.lot || "", given: m.date || "" });
    return (location.pathname.includes("/app/") ? "../report/?" : "/site/report/?") + q;
  };
  const plusDays = (d, n) => new Date(new Date(d + "T12:00:00").getTime() + n * 864e5).toISOString().slice(0, 10);
  const ROLE = { owner: "Owner", sitter: "Sitter", caregiver: "Caregiver", breeder: "Breeder", groomer: "Groomer",
    trainer: "Trainer", other_vet: "Another vet" };

  async function render() {
    try {
      screen.innerHTML = await SCREENS[view.screen]();
      screen.scrollTop = 0;
      const f = screen.querySelector("input, textarea"); if (f && view.screen !== "animal") f.focus({ preventScroll: true });
    } catch (e) {
      if (e.status === 401 || /^401/.test(e.message)) { signOut(); return; }
      screen.innerHTML = `<p class="err">${esc(errText(e))}</p><button class="text-btn" data-go="animals">Back</button>`;
    }
  }
  function signOut() { token = null; put(TOKEN_KEY, null); if (onSignOut) return onSignOut(); go({ screen: "start" }); }

  const SCREENS = {
    async start() {
      const clinics = await api("/api/app/clinics");
      const accounts = get(ACCOUNTS_KEY, []);
      return `<h2>Link your animal</h2>
        <p>We’ll send a code to the phone or email your clinic has on file.</p>
        <form data-form="request">
          <label>Clinic</label><select name="clinic_id">${clinics.map((c) => `<option value="${esc(c.clinic_id)}">${esc(c.name)}</option>`).join("")}</select>
          <label>Patient ID or microchip</label><input name="ref" required autocomplete="off" placeholder="e.g. C1-P00011">
          <label>Your phone or email</label><input name="contact" required autocomplete="off">
          <button class="big-btn">Send code</button><div class="err"></div>
        </form>
        <button class="text-btn" data-go="accept">I was invited by an owner</button>
        ${accounts.length ? `<h3>Signed in before</h3>${accounts.map((a, i) =>
          `<button class="oa-card" data-account="${i}"><b>${esc(a.label)}</b><span>Continue</span></button>`).join("")}` : ""}`;
    },
    async code() {
      return `<h2>Enter your code</h2>
        <p>Sent to the contact your clinic has on file. It expires in 15 minutes.</p>
        <form data-form="verify"><label>6-digit code</label>
          <input name="code" inputmode="numeric" maxlength="6" required value="${esc(view.code || "")}" autocomplete="one-time-code">
          <button class="big-btn">Verify</button><div class="err"></div></form>
        <button class="text-btn" data-go="start">Start again</button>`;
    },
    async accept() {
      return `<h2>Accept an invite</h2>
        <p>Use the invite and code from the message the owner’s invite sent you.</p>
        <form data-form="accept">
          <label>Invite</label><input name="request_id" required value="${esc(view.rid || "")}" autocomplete="off">
          <label>Code</label><input name="code" inputmode="numeric" maxlength="6" required value="${esc(view.code || "")}">
          <button class="big-btn">Accept</button><div class="err"></div></form>
        <button class="text-btn" data-go="start">Back</button>`;
    },
    async animals() {
      const list = await authed("/api/me/animals");
      if (list.length === 1 && !view.stay) { view = { screen: "animal", cid: list[0].clinic_id, pid: list[0].local_patient_id }; return SCREENS.animal(); }
      return `<div class="oa-head"><h2>Your animals</h2><button class="text-btn" data-signout>Sign out</button></div>
        ${list.map((a) => `<button class="oa-card" data-animal="${esc(a.clinic_id)}|${esc(a.local_patient_id)}">
          <b>${esc(a.name)}</b><span>${esc(a.clinic)} · ${esc(ROLE[a.role] || a.role)}</span></button>`).join("") ||
          `<p>No animals linked yet.</p>`}
        <button class="text-btn" data-go="start">Link another animal</button>`;
    },
    async animal() {
      const a = await authed(`/api/me/animals/${encodeURIComponent(view.cid)}/${encodeURIComponent(view.pid)}`);
      const last = a.medicines[0];
      const when = last ? plusDays(last.date, 4) : new Date().toISOString().slice(0, 10);
      return `<div class="oa-head"><button class="text-btn" data-go-animals>‹ Animals</button><button class="text-btn" data-signout>Sign out</button></div>
        <h2>${esc(a.name)}</h2>
        <p>${esc(a.breed)} · ${esc(a.sex)} · ${esc(a.clinic)}${a.role !== "owner" ? ` · you’re the ${esc((ROLE[a.role] || a.role).toLowerCase())}` : ""}</p>
        <h3>How is ${esc(a.name)} doing?</h3>
        <form data-form="report">
          <textarea name="text" placeholder="What are you seeing? e.g. vomited twice since the last dose"></textarea>
          <div class="row2"><div><label>Weight (kg)</label><input name="weight_kg" inputmode="decimal"></div>
            <div><label>Temperature (°C)</label><input name="temp_c" inputmode="decimal"></div></div>
          <label>When did you notice it?</label><input name="date" type="date" value="${esc(when)}">
          <button class="big-btn">Send to ${esc(a.clinic)}</button><div class="err"></div>
          ${view.sent ? `<div class="ok">Sent to ${esc(view.sent.to)}.${view.sent.findings.length
            ? ` Noted: ${view.sent.findings.map((f) => `<span class="oa-tag hit">${esc(f)}</span>`).join("")}`
            : " Thanks, nothing that needs flagging."}</div>` : ""}
        </form>
        <h3>Medicines on record</h3>
        <ul class="oa-list">${a.medicines.map((m) => `<li>${esc(m.product)}<span>${esc(fmtDate(m.date))}</span></li>`).join("") || "<li>None</li>"}</ul>
        <a class="text-btn" target="_blank" rel="noopener" href="${esc(reportLink(a))}">Report a side effect to FDA ›</a>
        ${a.reports.length ? `<h3>Your updates</h3><ul class="oa-list">${a.reports.slice(0, 5).map((r) =>
          `<li><div>${esc(r.text || "Measurements")}<div>${r.findings.map((f) => `<span class="oa-tag hit">${esc(f)}</span>`).join("")}</div></div>
          <span>${esc(fmtDate(r.date))}</span></li>`).join("")}</ul>` : ""}
        ${a.people ? `<h3>People who can add updates</h3><ul class="oa-list">${a.people.map((p) =>
          `<li><div>${esc(ROLE[p.role] || p.role)}${p.you ? " (you)" : ""}<div><span>${esc(p.contact)}</span></div></div>
          ${p.you ? "" : `<button class="text-btn" data-remove="${esc(p.user_id)}">Remove</button>`}</li>`).join("")}</ul>
          <form data-form="invite"><label>Invite someone you trust</label>
            <div class="row2"><input name="contact" placeholder="Phone or email" required autocomplete="off">
              <select name="role">${["sitter", "caregiver", "breeder", "groomer", "trainer", "other_vet"].map((r) =>
                `<option value="${r}">${ROLE[r]}</option>`).join("")}</select></div>
            <button class="big-btn">Send invite</button><div class="err"></div>
            ${view.invited ? `<div class="ok">Invite sent to ${esc(view.invited)}.</div>` : ""}</form>` : ""}`;
    },
  };

  screen.addEventListener("click", async (e) => {
    const t = e.target.closest("button"); if (!t) return;
    if (t.dataset.go) { e.preventDefault(); go({ screen: t.dataset.go }); }
    else if ("goAnimals" in t.dataset) go({ screen: "animals", stay: true });
    else if ("signout" in t.dataset) signOut();
    else if (t.dataset.account) { const a = get(ACCOUNTS_KEY, [])[Number(t.dataset.account)]; token = a.token; put(TOKEN_KEY, token); go({ screen: "animals" }); }
    else if (t.dataset.animal) { const [cid, pid] = t.dataset.animal.split("|"); go({ screen: "animal", cid, pid }); }
    else if (t.dataset.remove) {
      await authed(`/api/me/animals/${encodeURIComponent(view.cid)}/${encodeURIComponent(view.pid)}/people/${encodeURIComponent(t.dataset.remove)}`, { method: "DELETE" });
      render();
    }
  });

  screen.addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = e.target, fd = Object.fromEntries(new FormData(f)), out = f.querySelector(".err");
    out.textContent = "";
    try {
      if (f.dataset.form === "request") {
        const ref = fd.ref.trim(), chip = /^\d{9,15}$/.test(ref);
        const r = await post("/api/link/request", { contact: fd.contact, ...(chip ? { microchip: ref } : { clinic_id: fd.clinic_id, patient_id: ref }) });
        go({ screen: "code", rid: r.request_id });
      } else if (f.dataset.form === "verify" || f.dataset.form === "accept") {
        const r = await post("/api/link/verify", { request_id: fd.request_id || view.rid, code: fd.code });
        token = r.token; put(TOKEN_KEY, token);
        const animals = await authed("/api/me/animals");
        const accounts = get(ACCOUNTS_KEY, []).filter((a) => a.token !== token);
        accounts.unshift({ token, label: animals.map((a) => `${a.name} (${(ROLE[a.role] || a.role).toLowerCase()})`).join(", ") || "Account" });
        put(ACCOUNTS_KEY, accounts.slice(0, 4));
        go({ screen: "animals" });
      } else if (f.dataset.form === "report") {
        const body = { text: fd.text, date: fd.date };
        if (fd.weight_kg) body.weight_kg = Number(fd.weight_kg);
        if (fd.temp_c) body.temp_c = Number(fd.temp_c);
        const r = await post(`/api/me/animals/${encodeURIComponent(view.cid)}/${encodeURIComponent(view.pid)}/reports`, body, true);
        go({ ...view, sent: { to: r.sent_to, findings: r.findings }, invited: null });
        document.dispatchEvent(new CustomEvent("owner-report"));
      } else if (f.dataset.form === "invite") {
        await post(`/api/me/animals/${encodeURIComponent(view.cid)}/${encodeURIComponent(view.pid)}/invite`, { contact: fd.contact, role: fd.role }, true);
        go({ ...view, invited: fd.contact, sent: null });
      }
    } catch (err) { out.textContent = errText(err); }
  });

  /* incoming texts and emails (the dev inbox on a server, this browser offline) */
  async function poll() {
    try {
      const fresh = await api(`/api/dev/messages?after=${lastMsg}`);
      for (const m of fresh) { lastMsg = Math.max(lastMsg, m.id); messages.push(m); }
      if (fresh.length) showToast(fresh[fresh.length - 1]);
    } catch { /* no inbox in production */ }
  }
  function showToast(m) {
    toast.innerHTML = `<b>Message to ${esc(m.to)}</b>${esc(m.text)}`;
    toast.hidden = false;
    toast.onclick = () => {
      toast.hidden = true;
      const code = (m.text.match(/code is (\d{6})/) || [])[1];
      const inv = (m.text.match(/Invite: (\S+)/) || [])[1];
      if (inv) { token = null; go({ screen: "accept", rid: inv, code }); }
      else if (view.screen === "code") go({ ...view, code });
    };
  }
  async function samples() {
    try {
      const list = await api("/api/app/samples");
      $("#oa-samples").innerHTML = `<h3>Clients on file at ${esc(list[0]?.clinic || "the clinic")}</h3>` + list.map((s) =>
        `<button class="oa-card" data-fill="${esc(s.patient_id)}|${esc(s.phone)}"><b>${esc(s.name)} · ${esc(s.breed)}</b>
          <span>${esc(s.owner)} · <code>${esc(s.patient_id)}</code> · ${esc(s.phone)}</span><br>
          <span>Latest: ${esc(s.medicines[0].product)}, ${esc(s.medicines[0].date)}</span></button>`).join("");
    } catch { $("#oa-samples").innerHTML = ""; }
  }
  $("#oa-samples").addEventListener("click", (e) => {
    const b = e.target.closest("[data-fill]"); if (!b) return;
    const [pid, phone] = b.dataset.fill.split("|");
    if (view.screen !== "start") { token = null; put(TOKEN_KEY, null); view = { screen: "start" }; }
    render().then(() => {
      screen.querySelector('[name="ref"]').value = pid;
      screen.querySelector('[name="contact"]').value = phone;
    });
  });
  document.addEventListener("owner-report", samples);

  render(); samples(); poll();
  setInterval(() => { if (!document.hidden && $("#tab-ownerapp").classList.contains("active")) poll(); }, 2000);
  const clock = () => { $("#oa-clock").textContent = new Date().toLocaleTimeString([], { hour: "numeric", minute: "2-digit" }); };
  clock(); setInterval(clock, 30e3);
}
