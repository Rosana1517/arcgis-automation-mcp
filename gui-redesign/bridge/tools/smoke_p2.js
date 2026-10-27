// P2 前端复验：header RUNTIME、抽屉字段语义、手动工作流文字不黏连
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

  // 1) header meter
  const meters = await page.evaluate(() =>
    [...document.querySelectorAll('.band-meters .meter')].map(e => (e.textContent || '').replace(/\s+/g, ' ').trim()));
  console.log('=== HEADER METERS ===', JSON.stringify(meters));

  // 2) 抽屉字段语义：下发一笔（G-A1 两段式：plan → execute），选中看抽屉
  const disp = await page.evaluate(async () => {
    const H = { 'Content-Type': 'application/json', 'X-ArcGIS-Bridge': '1' };
    const plan = await (await fetch('/api/plan', {
      method: 'POST', headers: H, body: JSON.stringify({ text: 'P2 抽屉语义' }) })).json();
    return (await fetch('/api/execute', {
      method: 'POST', headers: H,
      body: JSON.stringify({ arguments: plan.arguments, preview_digest: plan.digest,
        approved_by: 'smoke-p2', label: plan.label }) })).json();
  });
  await page.waitForFunction((rid) => {
    const d = document.querySelector('[x-data]')._x_dataStack[0];
    return d.runs.some(r => r.id === rid);
  }, disp.run_id, { timeout: 20000 });
  await page.evaluate((rid) => { document.querySelector('[x-data]')._x_dataStack[0].selected = rid; }, disp.run_id);
  await page.waitForTimeout(1200);

  const drawer = await page.evaluate(() => {
    const secs = [...document.querySelectorAll('.drawer .sec')];
    const running = secs.find(s => (s.textContent || '').includes('執行'));
    if (!running) return { found: false };
    return {
      found: true,
      keys: [...running.querySelectorAll('.kv .k')].map(e => (e.textContent || '').trim()),
      values: [...running.querySelectorAll('.kv .v')].map(e => (e.textContent || '').replace(/\s+/g, ' ').trim()),
    };
  });
  console.log('=== DRAWER (running) ===', JSON.stringify(drawer, null, 2));
  await page.screenshot({ path: path.join(SHOTS, 'p2-01-drawer.png') });

  // 3) 手动工作流：步骤卡文字是否分行
  await page.click('.ws:has-text("手動工作流")');
  await page.waitForTimeout(800);
  const steps = await page.evaluate(() => {
    const cards = [...document.querySelectorAll('.step-card')].slice(0, 2);
    return cards.map(c => {
      const n = c.querySelector('.name'), t = c.querySelector('.tool'), p = c.querySelector('.params');
      const rn = n && n.getBoundingClientRect(), rt = t && t.getBoundingClientRect(), rp = p && p.getBoundingClientRect();
      return {
        name: n && n.textContent.trim(), tool: t && t.textContent.trim(), params: p && p.textContent.trim(),
        display: n && getComputedStyle(n).display,
        tops: [rn && Math.round(rn.top), rt && Math.round(rt.top), rp && Math.round(rp.top)],
        stacked: !!(rn && rt && rp && rn.top < rt.top && rt.top <= rp.top + 1),
        text: c.textContent.replace(/\s+/g, ' ').trim().slice(0, 80),
      };
    });
  });
  console.log('=== STEP CARDS ===', JSON.stringify(steps, null, 2));
  await page.screenshot({ path: path.join(SHOTS, 'p2-02-steps.png') });

  const hint = await page.evaluate(() => {
    const s = [...document.querySelectorAll('span')].find(x => (x.textContent || '').includes('未接入'));
    return s ? (s.textContent || '').trim() : null;
  });
  console.log('=== MANUAL HINT ===', JSON.stringify(hint));

  // 头部是否被挤换行（标题与提示各占一行视为正常，同一元素内换行视为异常）
  const head = await page.evaluate(() => {
    const h = document.querySelector('section.flow[x-show*="manual"] .editor-head')
      || [...document.querySelectorAll('.editor-head')].find(x => x.textContent.includes('手動工作流'));
    const t = h && h.querySelector('.t');
    const s = h && [...h.querySelectorAll('.s')].find(x => (x.textContent || '').includes('未接入'));
    const rect = e => e ? e.getBoundingClientRect().height : null;
    return { titleHeight: rect(t), hintHeight: rect(s), headHeight: rect(h) };
  });
  console.log('=== HEADER LAYOUT ===', JSON.stringify(head));

  console.log('=== ERRORS ===', errors.length ? errors : 'NONE');
  await browser.close();
})().catch(e => { console.error('FATAL', e); process.exit(1); });
