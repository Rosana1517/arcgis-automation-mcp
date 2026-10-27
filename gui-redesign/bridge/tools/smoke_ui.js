// 定向复测：chip 渲染（显式等待）+ 取消中状态（显式等待 run 进入活跃态）
const { chromium } = require('playwright-core');
const path = require('path');
const SHOTS = 'C:/Users/Tong/Desktop/Project 2/ArcGIS自動化操控/gui-redesign/final/shots/live';

(async () => {
  const browser = await chromium.launch({
    executablePath: process.env.LOCALAPPDATA + '/ms-playwright/chromium-1234/chrome-win64/chrome.exe',
    headless: true,
  });
  const page = await browser.newPage({ viewport: { width: 1600, height: 1000 } });
  const errors = [];
  page.on('pageerror', e => errors.push('PAGEERROR: ' + e.message));
  page.on('console', m => { if (m.type() === 'error') errors.push('CONSOLE: ' + m.text()); });
  await page.goto('http://127.0.0.1:8765/?bridge=1', { waitUntil: 'load' });

  await page.waitForFunction(() => document.querySelectorAll('.chip').length > 0, { timeout: 20000 });
  const chips = await page.evaluate(() => {
    const band = document.querySelector('.band').getBoundingClientRect();
    const list = [...document.querySelectorAll('.chip')].map(c => {
      const r = c.getBoundingClientRect();
      return { cls: c.className, l: Math.round(r.left), r: Math.round(r.right), w: Math.round(r.width) };
    });
    const vis = list.filter(c => c.w > 0);
    return {
      count: list.length, visible: vis.length,
      badClass: list.filter(c => /object Object/.test(c.cls)).length,
      negative: list.filter(c => c.l < 0).length,
      outsideBand: vis.filter(c => c.r > band.right + 2 || c.l < band.left - 2).length,
      selected: document.querySelectorAll('.chip.on').length,
      classes: list.map(c => c.cls),
    };
  });
  console.log('=== CHIPS ===', JSON.stringify(chips, null, 2));
  await page.screenshot({ path: path.join(SHOTS, 'final-05-chips.png') });

  // 下发并等它进入 UI 的活跃态，再取消（G-A1 两段式：plan → execute）
  const disp = await page.evaluate(async () => {
    const H = { 'Content-Type': 'application/json', 'X-ArcGIS-Bridge': '1' };
    const plan = await (await fetch('/api/plan', {
      method: 'POST', headers: H, body: JSON.stringify({ text: '取消中终检' }) })).json();
    return (await fetch('/api/execute', {
      method: 'POST', headers: H,
      body: JSON.stringify({ arguments: plan.arguments, preview_digest: plan.digest,
        approved_by: 'smoke-ui', label: plan.label }) })).json();
  });
  console.log('execute:', disp.run_id.slice(0, 8));

  await page.waitForFunction((rid) => {
    const d = document.querySelector('[x-data]')._x_dataStack[0];
    return d.runs.some(r => r.id === rid);
  }, disp.run_id, { timeout: 20000 });
  await page.evaluate((rid) => { document.querySelector('[x-data]')._x_dataStack[0].selected = rid; }, disp.run_id);
  await page.waitForTimeout(1200);

  const btnCount = await page.locator('button:has-text("取消執行")').count();
  console.log('cancel buttons:', btnCount);
  if (btnCount) {
    await page.locator('button:has-text("取消執行")').first().click().catch(e => console.log('click:', e.message));
    await page.waitForTimeout(400);
    const c2 = page.locator('button:has-text("確認取消")').first();
    const hasConfirm = await c2.count();
    console.log('confirm button:', hasConfirm);
    if (hasConfirm) await c2.click().catch(e => console.log('confirm:', e.message));
    await page.waitForTimeout(800);
    const s = await page.evaluate(() => {
      const d = document.querySelector('[x-data]')._x_dataStack[0];
      const f = d.focusRun;
      return {
        status: f && f.status, cancelling: f && !!f.cancelling,
        statusText: f ? d.statusText(f) : null,
        cancelLabels: [...document.querySelectorAll('button')].map(b => (b.textContent || '').trim()).filter(t => /取消/.test(t) && t.length < 40),
        bodyHasCancelling: document.body.innerText.includes('取消中'),
      };
    });
    console.log('=== CANCELLING ===', JSON.stringify(s, null, 2));
    await page.screenshot({ path: path.join(SHOTS, 'final-06-cancelling.png') });

    // 等终态
    const t0 = Date.now();
    let st = null;
    while (Date.now() - t0 < 90000) {
      await page.waitForTimeout(1500);
      st = await page.evaluate(async (rid) => {
        const j = await (await fetch('/api/runs')).json();
        const x = (j.runs || []).find(z => z.run_id === rid);
        return x ? x.status : null;
      }, disp.run_id);
      if (['succeeded', 'failed', 'cancelled'].includes(st)) break;
    }
    console.log('terminal:', st, 'in', Math.round((Date.now() - t0) / 1000) + 's');
  }

  console.log('=== ERRORS ===', errors.length ? errors : 'NONE');
  await browser.close();
})().catch(e => { console.error('FATAL', e); process.exit(1); });
