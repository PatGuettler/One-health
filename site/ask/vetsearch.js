/* Find a vet practice by name, town, state or ZIP code.

   Practices: site/ask/vets.json (Overture Maps places and OpenStreetMap, merged):
   name, town, state, ZIP and location. Phone, email and website are in
   site/ask/vets/<n>.json, fetched by details() once someone picks a practice.
   ZIP codes: site/ask/zips.txt, the centre of every US ZIP code area (US Census
   Gazetteer), loaded only when someone types digits. A full ZIP sorts practices by
   distance from it; a partial one (3 or 4 digits) matches practices whose ZIP
   starts with it.

   VetSearch(baseUrl) -> { load(), search(query, here), details(row) }
   search returns { rows, total, zip } where each row has dist (miles) when sorted
   by distance. */
(function () {
  const norm = (t) => String(t || "").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[^\w ]+/g, " ");
  const miles = (a, b) => {
    const r = Math.PI / 180, dLat = (b[0] - a[0]) * r, dLon = (b[1] - a[1]) * r;
    const h = Math.sin(dLat / 2) ** 2 + Math.cos(a[0] * r) * Math.cos(b[0] * r) * Math.sin(dLon / 2) ** 2;
    return 7918 * Math.asin(Math.sqrt(h));
  };
  window.VetSearch = function (base) {
    let VETS = null, ZIPS = null, SHARD = 1000;
    const shards = {};
    const load = () => (VETS ??= fetch(base + "vets.json").then((r) => r.json()).then((d) => {
      SHARD = d.shard || SHARD;
      return d.rows.map((r, i) => ({ i, name: r[0], town: r[1], st: r[2], zip: r[3], lat: r[4], lon: r[5],
        where: [r[1], r[2]].filter(Boolean).join(", ") + (r[3] ? " " + r[3] : ""),
        hay: ` ${norm(r[0])} ${norm(r[1])} ${norm(r[2])} ${r[3] || ""} ` }));
    }).catch(() => []));
    async function details(v) {
      const k = Math.floor(v.i / SHARD);
      const rows = await (shards[k] ??= fetch(`${base}vets/${k}.json`).then((r) => r.json()).catch(() => []));
      const [phone, email, web] = rows[v.i % SHARD] || [];
      return { ...v, phone: phone || "", email: email || "", web: web ? (/^https?:/.test(web) ? web : "https://" + web) : "" };
    }
    const zips = () => (ZIPS ??= fetch(base + "zips.txt").then((r) => r.text()).then((t) => {
      const m = new Map();
      for (const l of t.split("\n")) { const [z, la, lo] = l.split(","); if (z) m.set(z, [+la, +lo]); }
      return m;
    }).catch(() => new Map()));
    async function search(query, here = null, limit = 30) {
      const all = await load();
      let words = norm(query).split(/\s+/).filter(Boolean);
      const zipWord = words.find((w) => /^\d{5}$/.test(w));
      let center = here, zip = null;
      if (zipWord) {
        const c = (await zips()).get(zipWord);
        if (c) { center = c; zip = zipWord; words = words.filter((w) => w !== zipWord); }
      }
      if (!words.length && !center) return { rows: [], total: 0, zip };
      const has = (v, w) => /^\d+$/.test(w) ? (v.zip || "").startsWith(w) || v.hay.includes(" " + w)
        : v.hay.includes(" " + w) || (w.length > 3 && v.hay.includes(w));
      let r = words.length ? all.filter((v) => words.every((w) => has(v, w))) : all;
      if (center) {
        r = r.map((v) => ({ ...v, dist: miles(center, [v.lat, v.lon]) }));
        if (zip && !words.length) r = r.filter((v) => v.dist <= 60);
        r.sort((a, b) => a.dist - b.dist);
      } else {
        const first = words[0];
        const score = (v) => (norm(v.name).startsWith(first) ? 0 : v.hay.includes(" " + first) ? 1 : 2);
        r.sort((a, b) => score(a) - score(b) || a.name.localeCompare(b.name));
      }
      return { rows: r.slice(0, limit), total: r.length, zip };
    }
    return { load, search, details, norm };
  };
})();
