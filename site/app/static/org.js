/* Demo users, the sign-in screen, and the organization admin view.
   The organization owns its data and its people; it connects its systems once
   (with its IT team) and can offer owners a paid add-on. Organization
   settings are kept in this browser for the demo. */

const ORG_NAME = "Cedar Hollow Veterinary Group";
const ROLES = [
  { id: "vet", email: "maya.ortiz@cedarhollow.example", who: "Dr. Maya Ortiz", title: "Veterinarian", where: "Cedar Hollow Animal Clinic", icon: "stethoscope",
    clinic: "C1", tabs: ["review", "patients"], start: "review", does: "Approve or reject flagged side effects" },
  { id: "admin", email: "jordan.lee@cedarhollow.example", who: "Jordan Lee", title: "Practice manager", where: ORG_NAME, icon: "building",
    tabs: ["org", "review", "patients", "overview", "privacy"], start: "org", does: "People, add-on plan, revenue, data" },
  { id: "it", email: "priya.nair@cedarhollow.example", who: "Priya Nair", title: "IT administrator", where: ORG_NAME, icon: "plug",
    tabs: ["org", "privacy"], start: "org", section: "connections", does: "Connect systems once; watch daily syncs" },
  { id: "owner", email: "elena.abernathy@example.com", who: "Elena Abernathy", title: "Pet owner", where: "Linked to their own pet", icon: "paw",
    tabs: ["ownerapp", "products", "symptoms"], start: "ownerapp", demo: "owner", does: "Medicines, check-ins, report a problem" },
  { id: "caregiver", email: "sam.sitter@example.net", who: "Sam Rivera", title: "Pet sitter (invited)", where: "Invited by the owner", icon: "heart",
    tabs: ["ownerapp", "products", "symptoms"], start: "ownerapp", demo: "caregiver", does: "Report what you see while caring" },
  { id: "sponsor", email: "safety@maker.example", who: "Drug-safety team", title: "Drug maker", where: "Pharmacovigilance", icon: "chart",
    tabs: ["sponsor"], start: "sponsor", does: "Rates and signals. Never an identity" },
  { id: "operator", email: "team@onehealth.example", who: "One Health team", title: "Platform operator", where: "All organizations", icon: "grid",
    tabs: ["overview", "privacy", "review", "patients", "sponsor", "ownerapp", "org"], start: "overview", does: "Everything, for support" },
];
const ICONS = {
  stethoscope: '<path d="M6 3v6a5 5 0 0 0 10 0V3"/><path d="M11 14v2a5 5 0 0 0 10 0v-2"/><circle cx="21" cy="12" r="2"/>',
  building: '<rect x="4" y="3" width="16" height="18" rx="1.5"/><path d="M9 8h2M13 8h2M9 12h2M13 12h2M10 21v-4h4v4"/>',
  plug: '<path d="M9 2v6M15 2v6M6 8h12v4a6 6 0 0 1-12 0z"/><path d="M12 18v4"/>',
  paw: '<circle cx="7" cy="9" r="2"/><circle cx="17" cy="9" r="2"/><circle cx="10" cy="5" r="2"/><circle cx="14" cy="5" r="2"/><path d="M8 17c0-3 2-5 4-5s4 2 4 5-2 3-4 3-4 0-4-3z"/>',
  heart: '<path d="M12 20s-7-4.5-7-10a4 4 0 0 1 7-2.5A4 4 0 0 1 19 10c0 5.5-7 10-7 10z"/>',
  chart: '<path d="M4 20V4M4 20h16"/><path d="M8 16v-5M12 16V8M16 16v-3"/>',
  grid: '<rect x="4" y="4" width="7" height="7" rx="1"/><rect x="13" y="4" width="7" height="7" rx="1"/><rect x="4" y="13" width="7" height="7" rx="1"/><rect x="13" y="13" width="7" height="7" rx="1"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="M21 21l-4.3-4.3"/>',
  inbox: '<path d="M4 13l3-8h10l3 8v6H4z"/><path d="M4 13h5l1 2h4l1-2h5"/>',
};
const icon = (k) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[k]}</svg>`;
const ROLE_KEY = "onehealth-demo-role";
const lsGet = (k, d) => { try { return JSON.parse(localStorage.getItem(k) || "null") ?? d; } catch { return d; } };
const lsPut = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch { /* private mode */ } };
const ACCESS_KEY = "onehealth-access-requests";   // people asking their vet for a login (from the sign-in page)
const currentRole = () => ROLES.find((r) => r.id === lsGet(ROLE_KEY, null)) || null;

/* ---------- organization admin ---------- */
const STAFF = [
  ["Dr. Maya Ortiz", "Veterinarian", "C1"], ["Dr. Ben Hale", "Veterinarian", "C2"], ["Dr. Aisha Grant", "Veterinarian", "C3"],
  ["Ana Ruiz", "Technician", "C1"], ["Leo Park", "Technician", "C4"], ["Jordan Lee", "Practice manager", "all"],
  ["Priya Nair", "IT administrator", "all"], ["Dr. Sofia Marsh", "Veterinarian", "C5"], ["Dr. Owen Pratt", "Veterinarian", "C6"],
];
const USER_ROLES = { "Veterinarian": "Reviews and approves cases", "Technician": "Sees cases, can't approve",
  "Practice manager": "Admin: people, plan, data", "IT administrator": "Connections and security", "Read-only": "Audit and reports" };

function orgDefaults(clinics) {
  return {
    users: STAFF.map(([name, role, loc], i) => ({ id: i + 1, name, role, loc,
      email: name.toLowerCase().replace(/^dr\. /, "").replace(/\s+/g, ".") + "@cedarhollow.example", active: i < 6 ? "Today" : "This week" })),
    systems: clinics.map((c, i) => ({ clinic_id: c.clinic_id, how: i % 3 === 2 ? "server" : "cloud", paused: false,
      last: null })),
    addon: { on: true, name: "Pet Health Watch", price: 4.99, share: 70 },
    sharing: { makers: true, fda: true, public: true }, reportFee: 15, seq: 100,
  };
}

async function orgView({ api, $, esc, fmt, section }) {
  const [clinics, ov] = await Promise.all([api("/api/clinics"), api("/api/overview")]);
  const st = Object.assign(orgDefaults(clinics), lsGet("onehealth-org", {}));
  const save = () => lsPut("onehealth-org", st);
  const name = (cid) => clinics.find((c) => c.clinic_id === cid)?.name || "All locations";
  const money = (n) => "$" + Math.round(n).toLocaleString("en-US");
  const perLoc = Math.round((ov.visits + ov.doses + (ov.other_records || 0)) / clinics.length / 365);
  const yesterday = () => { const d = new Date(Date.now() - 864e5); d.setHours(2, 4, 0, 0); return d; };

  const reqs = () => lsGet(ACCESS_KEY, []);
  const digitsOf = (x) => String(x || "").replace(/\D/g, "");
  const dirs = {};
  async function matchOnFile(r) {   // the client this request most likely is, from the location's own records
    try {
      dirs[r.clinic_id] ??= await api(`/api/clinics/${encodeURIComponent(r.clinic_id)}/patients`);
      const d = digitsOf(r.contact), e = r.contact.toLowerCase(), n = r.name.toLowerCase();
      return dirs[r.clinic_id].filter((p) => (d.length >= 7 && digitsOf(p.phone).endsWith(d.slice(-7))) || p.email === e
        || p.owner.toLowerCase() === n).slice(0, 3);
    } catch { return []; }
  }
  async function renderRequests() {
    const box = document.getElementById("access-list"); if (!box) return;
    const list = reqs().slice().reverse();
    if (!list.length) { box.innerHTML = `<p class="meta">No requests yet. Clients can ask for access from the sign-in page.</p>`; return; }
    const rows = await Promise.all(list.map(async (r) => {
      const m = r.status === "pending" ? await matchOnFile(r) : [];
      return `<div class="acc-row"><div><b>${esc(r.name)}</b> <span class="meta">· ${esc(r.contact)}${r.pet ? ` · pet: ${esc(r.pet)}` : ""}</span>
          <div class="meta">${esc(name(r.clinic_id))} · ${new Date(r.at).toLocaleString(undefined, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" })}</div>
          ${r.status === "pending" ? (m.length ? `<div class="acc-match">✓ On file: ${m.map((p) => `${esc(p.owner)}, ${esc(p.name)} (${esc(p.id)})`).join("; ")}</div>`
            : `<div class="acc-match none">No client on file matches this name, phone or email.</div>`) : ""}</div>
        <div class="acc-act">${r.status === "pending"
          ? `<button class="btn primary small" data-acc-ok="${r.id}">Approve &amp; invite</button><button class="btn small" data-acc-no="${r.id}">Decline</button>`
          : `<span class="pt-st ${r.status === "approved" ? "st-confirmed" : ""}">${r.status === "approved" ? "Invite sent" : "Declined"}</span>`}</div></div>`;
    }));
    box.innerHTML = rows.join("");
  }

  function render() {
    const enrolled = ov.linked_users || 0;
    const gross = st.addon.on ? enrolled * st.addon.price : 0;
    const yours = (gross * st.addon.share) / 100;
    const confirmed = ov.cases.confirmed || 0;
    const dataShare = st.sharing.makers ? confirmed * st.reportFee : 0;
    const pending = reqs().filter((r) => r.status === "pending").length;
    $("#org").innerHTML = `
    <div class="org-head"><div><h2>${esc(ORG_NAME)}</h2><p class="meta">Your organization owns this data. ${clinics.length} locations.</p></div>
      <nav class="org-nav">${["overview", "access", "connections", "people", "addon", "data"].map((s) =>
        `<a href="#org" data-sec="${s}" ${s === section ? 'aria-current="true"' : ""}>${{ overview: "Overview", access: `Access requests${pending ? ` (${pending})` : ""}`, connections: "Connections", people: "People", addon: "Owner add-on", data: "Your data" }[s]}</a>`).join("")}</nav></div>

    <div class="org-kpis" data-s="overview">
      <div><b>${clinics.length}</b><span>locations connected</span></div>
      <div><b>${st.users.length}</b><span>staff with access</span></div>
      <div><b>${fmt(enrolled)}</b><span>owners enrolled</span></div>
      <div class="good"><b>${money(yours)}</b><span>to you this month from the add-on</span></div>
    </div>

    <section class="org-sec" id="sec-access"><h3>Access requests${pending ? ` <span class="pt-flag-inline">${pending} new</span>` : ""}</h3>
      <p class="meta">Clients asking for a login. Approving sends an invite to the phone or email you have on file for them, so only the real client can sign in.</p>
      <div id="access-list"></div>
    </section>

    <section class="org-sec" id="sec-connections"><h3>Connections</h3>
      <p class="meta">Set up once with your IT team. Reads overnight. Staff change nothing.</p>
      <div class="sys">${st.systems.map((s, i) => {
        const last = s.last ? new Date(s.last) : yesterday();
        return `<div class="sys-row ${s.paused ? "paused" : ""}">
          <div class="sys-node">${s.how === "cloud" ? "☁" : "▤"}<span>${s.how === "cloud" ? "Cloud practice software" : "Office server"}</span></div>
          <div class="sys-pipe"><i></i><small>${s.paused ? "paused" : "daily · 2:00 AM · read-only"}</small></div>
          <div class="sys-node vault">🔒<span>Your vault</span></div>
          <div class="sys-info"><b>${esc(name(s.clinic_id))}</b>
            <span class="meta">${s.paused ? "Paused" : `✓ Last sync ${last.toLocaleString(undefined, { weekday: "short", hour: "numeric", minute: "2-digit" })} · ${fmt(perLoc)} new records`}</span>
            <span><button class="linkish" data-sync="${i}">Sync now</button> · <button class="linkish" data-pause="${i}">${s.paused ? "Resume" : "Pause"}</button></span></div></div>`;
      }).join("")}</div>
      <details class="org-add"><summary>+ Connect another system</summary>
        <form data-form="system"><label>Location<select name="clinic_id">${clinics.map((c) => `<option value="${c.clinic_id}">${esc(c.name)}</option>`).join("")}</select></label>
          <label>How it runs<select name="how"><option value="cloud">Cloud practice software (read-only API access)</option>
            <option value="server">On an office server (small read-only connector)</option><option value="export">Nightly export file (secure folder)</option></select></label>
          <button class="btn primary">Request setup</button><span class="meta">We schedule it with your IT contact.</span></form></details>
    </section>

    <section class="org-sec" id="sec-people"><h3>People</h3>
      <table class="org-table"><thead><tr><th>Name</th><th>Role</th><th>Location</th><th>Last active</th><th></th></tr></thead><tbody>
      ${st.users.map((u) => `<tr><td>${esc(u.name)}<div class="meta">${esc(u.email)}</div></td>
        <td><select data-role-of="${u.id}" aria-label="Role for ${esc(u.name)}">${Object.keys(USER_ROLES).map((r) => `<option ${r === u.role ? "selected" : ""}>${r}</option>`).join("")}</select>
          <div class="meta">${esc(USER_ROLES[u.role] || "")}</div></td>
        <td>${esc(name(u.loc))}</td><td>${esc(u.active)}</td>
        <td><button class="linkish" data-remove-user="${u.id}">Remove</button></td></tr>`).join("")}</tbody></table>
      <form data-form="invite-user" class="org-inline"><input name="name" required placeholder="Name"><input name="email" type="email" required placeholder="Work email">
        <select name="role">${Object.keys(USER_ROLES).map((r) => `<option>${r}</option>`).join("")}</select>
        <select name="loc"><option value="all">All locations</option>${clinics.map((c) => `<option value="${c.clinic_id}">${esc(c.name)}</option>`).join("")}</select>
        <button class="btn primary">Invite</button></form>
      <p class="meta">Sign-in through your existing accounts (single sign-on) when your IT team turns it on.</p>
    </section>

    <section class="org-sec" id="sec-addon"><h3>Owner add-on</h3>
      <div class="addon">
        <div class="addon-card"><div class="addon-top"><b>${esc(st.addon.name)}</b><label class="switch"><input type="checkbox" data-addon-on ${st.addon.on ? "checked" : ""}> Offered to clients</label></div>
          <ul><li>Every medicine your clinic gave, in one place</li><li>A check-in a few days after each new medicine</li>
            <li>Official safety notices for their pet’s products</li><li>Report a problem straight to your vets</li><li>Invite a sitter or family</li></ul>
          <label>Monthly price per pet <input type="number" min="0" step="0.5" value="${st.addon.price}" data-price></label>
          <p class="meta">You set the price. You keep ${st.addon.share}%. We bill clients and pay you monthly.</p></div>
        <div class="addon-money">
          <div class="m-row"><span>Owners enrolled</span><b>${fmt(enrolled)}</b></div>
          <div class="m-row"><span>Client payments / month</span><b>${money(gross)}</b></div>
          <div class="m-bar"><i style="width:${st.addon.share}%"></i></div>
          <div class="m-row good"><span>To you (${st.addon.share}%)</span><b>${money(yours)}</b></div>
          <div class="m-row"><span>Platform (${100 - st.addon.share}%)</span><b>${money(gross - yours)}</b></div>
        </div>
      </div>
    </section>

    <section class="org-sec" id="sec-data"><h3>Your data</h3>
      <div class="share">
        ${[["makers", "Share de-identified safety data with drug makers", `Earns your share of data fees: ${money(st.reportFee)} per vet-approved report (${money(dataShare)} to date).`],
           ["fda", "Send vet-approved reports to the FDA", "Fills a legal and public-health gap. Only cases your vets approve."],
           ["public", "Count in public safety statistics", "Totals only, never fewer than 11 animals."]].map(([k, t, d]) =>
          `<label class="share-row"><input type="checkbox" data-share="${k}" ${st.sharing[k] ? "checked" : ""}><span><b>${t}</b><br><span class="meta">${d}</span></span></label>`).join("")}
      </div>
      <div class="org-inline"><button class="btn" data-export>Export everything</button><button class="btn" data-delete>Delete organization data</button>
        <span class="meta" id="org-msg">Names and contacts stay in your vault, locked with your organization’s key.</span></div>
    </section>`;
    if (section && section !== "overview") document.getElementById(`sec-${section}`)?.scrollIntoView({ block: "start" });
    section = null;
    renderRequests();
  }
  $("#org").onclick = (e) => {
    const t = e.target;
    if (t.dataset.sec) { e.preventDefault(); document.getElementById(`sec-${t.dataset.sec}`)?.scrollIntoView({ behavior: "smooth", block: "start" }); if (t.dataset.sec === "overview") scrollTo({ top: 0, behavior: "smooth" }); }
    else if (t.dataset.sync) { const s = st.systems[t.dataset.sync]; t.textContent = "Syncing…"; setTimeout(() => { s.last = Date.now(); s.paused = false; save(); render(); }, 900); }
    else if (t.dataset.accOk || t.dataset.accNo) {
      const all = reqs(), r = all.find((x) => x.id === (t.dataset.accOk || t.dataset.accNo));
      if (r) { r.status = t.dataset.accOk ? "approved" : "declined"; r.decided_by = "Jordan Lee"; lsPut(ACCESS_KEY, all); render(); }
    }
    else if (t.dataset.pause) { const s = st.systems[t.dataset.pause]; s.paused = !s.paused; save(); render(); }
    else if (t.dataset.removeUser) { st.users = st.users.filter((u) => u.id !== Number(t.dataset.removeUser)); save(); render(); }
    else if ("export" in t.dataset) {
      const blob = new Blob([JSON.stringify({ organization: ORG_NAME, settings: st, totals: ov }, null, 1)], { type: "application/json" });
      const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(blob), download: "organization-export.json" }); a.click();
    } else if ("delete" in t.dataset) { $("#org-msg").textContent = "Deletion needs a second admin to confirm. Request sent to Priya Nair."; }
  };
  $("#org").onchange = (e) => {
    const t = e.target;
    if (t.dataset.roleOf) { st.users.find((u) => u.id === Number(t.dataset.roleOf)).role = t.value; }
    else if ("addonOn" in t.dataset) st.addon.on = t.checked;
    else if ("price" in t.dataset) st.addon.price = Math.max(0, Number(t.value) || 0);
    else if (t.dataset.share) st.sharing[t.dataset.share] = t.checked;
    else return;
    save(); render();
  };
  $("#org").onsubmit = (e) => {
    e.preventDefault();
    const fd = Object.fromEntries(new FormData(e.target));
    if (e.target.dataset.form === "invite-user") st.users.push({ id: ++st.seq, name: fd.name, email: fd.email, role: fd.role, loc: fd.loc, active: "Invited" });
    if (e.target.dataset.form === "system") st.systems.push({ clinic_id: fd.clinic_id, how: fd.how === "server" ? "server" : "cloud", paused: true, last: null });
    save(); render();
  };
  render();
}
