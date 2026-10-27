// 抓一张「成功 run 的日志只有一条 RunAccepted」的取证截图
const { chromium } = require('playwright-core');
const path = require('path');
const SHOTS = 'C:/Users/Tong/Desktop/Project 2/ArcGIS自動化操控/gui-redesign/final/shots/live';

(async () => {
  const browser = await chromium.launch({
    executablePath: process.env.LOCALAPPDATA + '/ms-playwright/chromium-1234/chrome-win64/chrome.exe',
    headless: true,
  });
  const page = await browser.newPage({ viewport: { width: 1600, height: 1000 } });
  await page.goto('http://127.0.0.1:8765/?bridge=1', { waitUntil: 'load' });
  await page.waitForFunction(() => document.querySelectorAll('.chip').length > 0, { timeout: 20000 });
  const info = await page.evaluate(async () => {
    const j = await (await fetch('/api/runs')).json();
    const ok = (j.runs || []).find(r => r.status === 'succeeded');
    if (!ok) return null;
    const d = document.querySelector('[x-data]')._x_dataStack[0];
    d.select(ok.run_id);
    return { id: ok.run_id.slice(0, 8), chain: ok.events.map(e => e.event_type + '#' + e.sequence) };
  });
  await page.waitForTimeout(1200);
  const log = await page.evaluate(() => [...document.querySelectorAll('.log')].map(e => (e.textContent || '').replace(/\s+/g, ' ').trim()));
  console.log('run:', JSON.stringify(info));
  console.log('log lines:', JSON.stringify(log, null, 1));
  await page.screenshot({ path: path.join(SHOTS, 'p2-03-single-accepted.png') });
  await browser.close();
})().catch(e => { console.error('FATAL', e); process.exit(1); });
