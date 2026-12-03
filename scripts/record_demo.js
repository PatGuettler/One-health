// Records a scripted, silent walkthrough of the demo and writes WebVTT captions
// whose timings come from the actual recording.
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');

const BASE = 'http://localhost:8765';
const SITE = process.env.SITE_URL || 'http://localhost:8766';  // the static site/ folder (for the owner lookup)
const OUT = process.argv[2];

(async () => {
  const sig = await (await fetch(`${BASE}/api/sponsor/signals?product=Flexumab`)).json();
  const ov = await (await fetch(`${BASE}/api/overview`)).json();
  const pupd = sig.products[0].events.find((e) => e.event === 'Polyuria/polydipsia');
  const fmt = (n) => Number(n).toLocaleString('en-US');

  const browser = await chromium.launch();
  const ctx = await browser.newContext({
    viewport: { width: 1280, height: 720 }, colorScheme: 'light',
    recordVideo: { dir: OUT, size: { width: 1280, height: 720 } },
  });
  await ctx.addInitScript(() => {
    window.addEventListener('DOMContentLoaded', () => {
      const c = document.createElement('div');
      Object.assign(c.style, { position: 'fixed', left: '-40px', top: '-40px', width: '22px', height: '22px',
        borderRadius: '50%', background: 'rgba(27,100,190,.28)', border: '2px solid #1b64be', zIndex: 99999,
        pointerEvents: 'none', transform: 'translate(-50%,-50%)', transition: 'transform .12s' });
      document.body.appendChild(c);
      document.addEventListener('mousemove', (e) => { c.style.left = e.clientX + 'px'; c.style.top = e.clientY + 'px'; });
      document.addEventListener('mousedown', () => { c.style.transform = 'translate(-50%,-50%) scale(.65)'; });
      document.addEventListener('mouseup', () => { c.style.transform = 'translate(-50%,-50%)'; });
    });
  });
  const page = await ctx.newPage();
  const t0 = Date.now();
  const cues = [];
  const wait = (ms) => page.waitForTimeout(ms);
  const say = async (text, ms) => { cues.push({ start: (Date.now() - t0) / 1000, text }); await wait(ms); };
  let mx = 640, my = 360;
  const moveTo = async (loc) => {
    await loc.scrollIntoViewIfNeeded();
    const b = await loc.boundingBox();
    const x = b.x + Math.min(b.width / 2, 60), y = b.y + b.height / 2;
    await page.mouse.move(x, y, { steps: 28 }); mx = x; my = y;
    await wait(250);
  };
  const click = async (loc) => { await moveTo(loc); await page.mouse.down(); await wait(90); await page.mouse.up(); await wait(500); };
  const scrollTo = async (top) => { await page.evaluate((t) => window.scrollTo({ top: t, behavior: 'smooth' }), top); await wait(900); };
  const card = (title, sub, small) => page.evaluate(([t, s, sm]) => {
    const d = document.createElement('div'); d.id = '__card';
    d.innerHTML = `<div style="max-width:880px;padding:0 48px;text-align:center">
      <div style="font-size:40px;font-weight:700;letter-spacing:-.01em;line-height:1.2">${t}</div>
      <div style="font-size:22px;color:#5c6470;margin-top:16px;line-height:1.45">${s}</div>
      <div style="font-size:15px;color:#8a919b;margin-top:28px">${sm}</div></div>`;
    Object.assign(d.style, { position: 'fixed', inset: 0, background: '#ffffff', color: '#191919', zIndex: 99998,
      display: 'flex', alignItems: 'center', justifyContent: 'center', fontFamily: 'system-ui, sans-serif',
      opacity: 0, transition: 'opacity .5s' });
    document.body.appendChild(d); requestAnimationFrame(() => { d.style.opacity = 1; });
  }, [title, sub, small]);
  const uncard = async () => { await page.evaluate(() => { const d = document.getElementById('__card'); d.style.opacity = 0; setTimeout(() => d.remove(), 500); }); await wait(600); };

  // ---- 0. Title -----------------------------------------------------------
  await page.goto(BASE + '/'); await page.waitForSelector('.kpi');
  await card('One Health Signals', 'Drug-safety signals from veterinary clinic records', '');
  await say('One Health Signals: drug-safety signals from the records vet clinics already keep.', 4500);
  await uncard();

  // ---- 1. Overview --------------------------------------------------------
  await say('Every vet visit records whether a drug caused harm, but about 90% of suspected side effects are never reported.', 5200);
  await scrollTo(250);
  await say(`Here: ${ov.clinics} clinics, ${fmt(ov.patients)} dogs, ${fmt(ov.visits)} visits and ${fmt(ov.doses)} recorded doses. The doses are the denominator voluntary reports lack.`, 6500);
  await moveTo(page.locator('.kpi').nth(4));
  await say(`${fmt(ov.redactions)} identifying details were removed, and a leak scan finds none in the stored data.`, 4800);
  await scrollTo(600);
  await say('How it works: ingest the records, protect identities, detect side effects, have the vet confirm, and measure rates.', 5200);

  // ---- 2. Privacy ---------------------------------------------------------
  await scrollTo(0);
  await click(page.locator('button[data-tab="privacy"]'));
  await say('Privacy. On the left, a raw note as the clinic keeps it, with identifying details highlighted.', 4800);
  await moveTo(page.locator('#examples mark.pii').nth(2));
  await wait(600);
  await moveTo(page.locator('#examples .note').nth(1).locator('mark.red').nth(2));
  await say('On the right, what the platform stores. Names, phone numbers, addresses, microchips and vets are removed.', 5200);
  await moveTo(page.locator('#examples .note').nth(1).locator('mark.red').nth(1));
  await say('Dates shift by a fixed amount per animal, so the time between events stays accurate.', 4800);

  // ---- 3. Vet review ------------------------------------------------------
  await click(page.locator('button[data-tab="review"]'));
  await page.waitForSelector('.case');
  await say('Vet review. Vets see their own patients by name. Every lookup is logged, and no one outside the clinic sees identities.', 6000);
  await moveTo(page.locator('.case .quote').first());
  await say('Each suspected case shows the drug, the side effect, the days since the dose, and the sentence that triggered it.', 5500);
  await click(page.locator('.case').first().locator('button[data-report]'));
  await say('One click drafts the report. The vet checks it and submits it to the manufacturer or the FDA.', 5200);
  await click(page.locator('#report-dialog button'));
  await page.locator('.case').first().locator('select[data-outcome]').selectOption('Recovering');
  await click(page.locator('.case').first().locator('button[data-act="confirmed"]'));
  await say('Confirming a case adds it to the drug’s safety record.', 3800);

  // ---- 4. Sponsor ---------------------------------------------------------
  await scrollTo(0);
  await click(page.locator('button[data-tab="sponsor"]'));
  await page.waitForSelector('#signals tbody tr');
  await say('Drug-safety teams see anonymized rates for each product, compared with similar dogs that were not dosed.', 5500);
  await moveTo(page.locator('#signals tbody tr').first().locator('.bar.exposed'));
  await say(`Flexumab: increased thirst and urination in ${pupd.rate_per_1000} per 1,000 dogs after dosing, versus ${pupd.background_per_1000} per 1,000 background. Flagged.`, 6800);
  await click(page.locator('#signals tbody tr[data-ev="Ataxia"]'));
  await page.evaluate(() => { const el = document.querySelector('#cases-title');
    window.scrollTo({ top: el.getBoundingClientRect().top + window.scrollY - 130, behavior: 'smooth' }); });
  await wait(900);
  await moveTo(page.locator('#lots tbody tr').first());
  await say('Behind each signal are vet-confirmed, anonymized cases, plus a breakdown by manufacturing lot.', 5500);
  await scrollTo(0);
  await click(page.locator('#product-chips button[data-p="Dermumab"]'));
  await say('A product with no real problem shows no signal. It does not flag everything.', 5000);

  // ---- 5. Dog owners: public lookup on FDA reports ------------------------
  const fda = await (await fetch(`${SITE}/owners/data/index.json`)).json();
  await page.goto(`${SITE}/owners/`); await page.waitForSelector('#out .panel');
  await say(`For anyone with an animal: a free lookup built on all ${Math.round(fda.total_reports / 1e5) / 10} million FDA reports, for every species. Search a medicine, or describe what you see.`, 6500);
  await click(page.locator('#q'));
  await page.locator('#q').pressSequentially('my dog is vomiting and not drinking', { delay: 45 });
  await click(page.locator('button.go'));
  await say('Warning signs come first. Not drinking means call the vet now, before any data.', 5200);
  await page.evaluate(() => { const el = document.querySelectorAll('#out .panel:not(.urgent)')[1].querySelector('h3');
    window.scrollTo({ top: el.getBoundingClientRect().top + window.scrollY - 140, behavior: 'smooth' }); });
  await wait(900);
  await say('Then what has been reported: breeds that show it more often than usual, and medicines reported with it.', 6000);
  await scrollTo(0);
  await page.locator('#q').fill('');
  await page.locator('#q').pressSequentially('horse colic after ivermectin', { delay: 40 });
  await click(page.locator('button.go'));
  await say('It works for horses, cats, livestock and more, with warning signs for each animal: here, colic.', 5500);

  // ---- 6. Close -----------------------------------------------------------
  await card('Make every animal’s medical record count toward safer medicines.',
    'Without exposing anyone’s identity.', 'Piloting with drug-safety teams and independent clinics');
  await say('Our mission: make every animal’s medical record count toward safer medicines, without exposing anyone’s identity.', 6500);
  const total = (Date.now() - t0) / 1000;

  const video = page.video();
  await ctx.close(); await browser.close();
  fs.renameSync(await video.path(), path.join(OUT, 'raw.webm'));

  const ts = (s) => { const ms = Math.round(s * 1000); const h = Math.floor(ms / 3600000), m = Math.floor(ms / 60000) % 60,
    sec = Math.floor(ms / 1000) % 60, r = ms % 1000; return `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}:${String(sec).padStart(2, '0')}.${String(r).padStart(3, '0')}`; };
  let vtt = 'WEBVTT\n\n';
  cues.forEach((c, i) => {
    const end = i + 1 < cues.length ? cues[i + 1].start - 0.05 : total;
    vtt += `${i + 1}\n${ts(c.start)} --> ${ts(end)}\n${c.text}\n\n`;
  });
  fs.writeFileSync(path.join(OUT, 'captions.en.vtt'), vtt);
  fs.writeFileSync(path.join(OUT, 'cues.json'), JSON.stringify({ total, cues }, null, 1));
  console.log('duration', total.toFixed(1), 's, cues', cues.length);
})();
