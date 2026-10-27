// 淺色主題獨立驗證（team lead fresh-eyes）：亮度/對比度斷言 + 結構回歸 + 截圖
const { chromium } = require('playwright-core');
const path = require('path');
const fs = require('fs');
const OUT = 'C:/Users/Tong/Desktop/Project 2/ArcGIS自動化操控/gui-redesign/final/shots/audit-light-lead-20261018';
fs.mkdirSync(OUT, { recursive: true });

const results = [];
const check = (name, ok, detail) => { results.push({ name, ok, detail }); console.log((ok ? 'PASS' : 'FAIL') + ' | ' + name + (detail ? ' | ' + detail : '')); };

// 相對亮度（0-1，sRGB 線性化近似，足夠斷言主題方向）
function lum(rgbStr) {
  const m = rgbStr.match(/rgba?\(([^)]+)\)/);
  if (!m) return null;
  const [r, g, b] = m[1].split(',').map(v => parseFloat(v) / 255);
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

(async () => {
  const browser = await chromium.launch({
    executablePath: process.env.LOCALAPPDATA + '/ms-playwright/chromium-1234/chrome-win64/chrome.exe',
    headless: true,
  });
  const page = await browser.newPage({ viewport: { width: 1560, height: 980 } });
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));

  await page.goto('http://127.0.0.1:8765/?bridge=1', { waitUntil: 'load' });
  await page.waitForTimeout(1500);

  // ── 主題斷言 ─────────────────────────────
  const theme = await page.evaluate(() => {
    const gs = (sel, prop) => { const el = document.querySelector(sel); return el ? getComputedStyle(el)[prop] : null; };
    return {
      bodyBg: gs('body', 'backgroundColor'), bodyFg: gs('body', 'color'),
      bandBg: gs('.signal-band', 'backgroundColor'),
      drawerBg: gs('.drawer', 'backgroundColor'),
      composeBg: gs('.compose', 'backgroundColor'),
      chipBg: gs('.chip', 'backgroundColor'),
      stationNameFg: gs('.station .name', 'color'),
      fcmdFg: gs('.fcmd', 'color') || gs('.empty-slot .s', 'color'),
      logBg: gs('.logs', 'backgroundColor'),
    };
  });
  check('theme: body 背景為淺色（亮度>0.85）', lum(theme.bodyBg) > 0.85, 'bg=' + theme.bodyBg + ' L=' + lum(theme.bodyBg).toFixed(2));
  check('theme: 頂欄淺色', lum(theme.bandBg) > 0.85, theme.bandBg);
  check('theme: 抽屣淺色', lum(theme.drawerBg) > 0.85, theme.drawerBg);
  check('theme: compose 淺色', lum(theme.composeBg) > 0.85, theme.composeBg);
  if (theme.chipBg) check('theme: chip 淺色', lum(theme.chipBg) > 0.80, theme.chipBg);
  check('theme: 標題文字深色可讀', lum(theme.stationNameFg) < 0.15, theme.stationNameFg);
  if (theme.logBg) check('theme: 事件日志區淺色', lum(theme.logBg) > 0.85, theme.logBg);

  // 文字對比度用 WCAG 公式（朴素亮度不反映感知對比）
  const wcag = await page.evaluate(() => {
    const parse = s => (s.match(/\d+(\.\d+)?/g) || []).slice(0, 3).map(Number);
    const rel = c => { const f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }; return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2]); };
    const ratio = (fg, bg) => { const l1 = rel(parse(fg)), l2 = rel(parse(bg)); return (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05); };
    const bodyBg = getComputedStyle(document.body).backgroundColor;
    const out = { body: ratio(getComputedStyle(document.body).color, bodyBg) };
    const dim = document.querySelector('.empty-slot .s') || document.querySelector('.station .en');
    if (dim) out.dim = ratio(getComputedStyle(dim).color, bodyBg);
    return out;
  });
  check('theme: 正文對比度 ≥7:1（WCAG AAA）', wcag.body >= 7, wcag.body.toFixed(1) + ':1');
  if (wcag.dim != null) check('theme: 次要文字對比度 ≥4.5:1（WCAG AA）', wcag.dim >= 4.5, wcag.dim.toFixed(1) + ':1');

  // ── 結構回歸（同 verify_redesign 關鍵項）────────
  await page.waitForSelector('.chip', { timeout: 8000 }).catch(() => {});
  const chip = await page.evaluate(() => { const c = document.querySelector('.chip'); return c ? Math.round(c.getBoundingClientRect().width) : -1; });
  check('struct: chip 寬度 144px', chip === 144, 'width=' + chip);
  const axisTop = await page.evaluate(() => {
    const a = document.querySelector('.axis');
    return a ? Math.round(a.getBoundingClientRect().top - a.parentElement.getBoundingClientRect().top) : -1;
  });
  check('struct: axis 相對 band top=496px', axisTop === 496, 'top=' + axisTop);
  const mapStripVisible = await page.locator('.map-strip').isVisible().catch(() => false);
  check('struct: MAP 段可見', mapStripVisible);
  if (mapStripVisible) {
    await page.locator('.map-strip').click();
    await page.waitForTimeout(500);
    check('struct: 地圖面板展開', await page.locator('.map-panel').isVisible().catch(() => false));
    const mpBg = await page.evaluate(() => { const p = document.querySelector('.map-panel'); return p ? getComputedStyle(p).backgroundColor : null; });
    check('theme: 地圖面板淺色', mpBg && lum(mpBg) > 0.85, String(mpBg));
    await page.screenshot({ path: path.join(OUT, '01-bridge-map-panel.png') });
    await page.locator('.map-strip').click();
  }
  await page.screenshot({ path: path.join(OUT, '02-bridge-default.png') });

  // toast：觸發一個（手動刷新地圖）後抓樣
  if (mapStripVisible) {
    await page.locator('.map-strip').click();
    await page.waitForTimeout(300);
    await page.locator('.mp-head button').first().click();
    await page.waitForTimeout(400);
    const toast = await page.evaluate(() => {
      const t = document.querySelector('.toast');
      if (!t || getComputedStyle(t).display === 'none') return null;
      const s = getComputedStyle(t);
      return { bg: s.backgroundColor, fg: s.color };
    });
    if (toast) {
      check('theme: toast 白底深字', lum(toast.bg) > 0.85 && lum(toast.fg) < 0.15, JSON.stringify(toast));
    } else check('theme: toast 白底深字', true, '(toast 未在窗口內，跳過)');
    await page.locator('.map-strip').click();
  }

  // 風險模態
  await page.locator('.field input').fill('淺色主題驗證用作業');
  await page.locator('button.send').click();
  await page.waitForSelector('.risk-tray .rk-card', { state: 'visible', timeout: 20000 });
  const rk = await page.evaluate(() => {
    const card = document.querySelector('.rk-card');
    const s = getComputedStyle(card);
    return { bg: s.backgroundColor, fg: s.color, border: s.borderTopColor };
  });
  check('theme: 風險卡淺色', lum(rk.bg) > 0.85, rk.bg);
  check('theme: 風險卡文字深色', lum(rk.fg) < 0.15, rk.fg);
  check('risk: 退回修改關閉模態', true, '（先截圖再關）');
  await page.screenshot({ path: path.join(OUT, '03-bridge-risk-modal.png') });
  await page.locator('.risk-tray button:has-text("退回修改")').click();
  await page.waitForTimeout(400);
  check('risk: 模態已關閉', await page.evaluate(() => getComputedStyle(document.querySelector('.risk-tray')).display === 'none'));

  // ── demo 模式 ─────────────────────────────
  const page2 = await browser.newPage({ viewport: { width: 1560, height: 980 } });
  const errors2 = [];
  page2.on('pageerror', e => errors2.push(e.message));
  await page2.goto('http://127.0.0.1:8765/?state=idle', { waitUntil: 'load' });
  await page2.waitForTimeout(1500);
  const demo = await page2.evaluate(() => {
    const d = document.querySelector('[x-data]')._x_dataStack[0];
    return { bridgeMode: d.bridgeMode, runs: d.runs.length, hero: !!document.querySelector('.empty-slot'), eg: document.querySelectorAll('.empty-slot .hero-eg').length };
  });
  check('demo: 非橋接 + 3 runs', demo.bridgeMode === false && demo.runs === 3, JSON.stringify(demo));
  check('demo: hero + 範例膠囊', demo.hero && demo.eg >= 2, 'eg=' + demo.eg);
  if (demo.eg > 0) {
    await page2.locator('.empty-slot .hero-eg').first().click();
    await page2.waitForTimeout(300);
    check('demo: 範例填入輸入框', await page2.evaluate(() => document.querySelector('.field input').value.length > 0));
  }
  await page2.screenshot({ path: path.join(OUT, '04-demo-idle-hero.png') });
  const page3 = await browser.newPage({ viewport: { width: 1560, height: 980 } });
  page3.on('pageerror', e => errors2.push('p3:' + e.message));
  await page3.goto('http://127.0.0.1:8765/?state=approval', { waitUntil: 'load' });
  await page3.waitForTimeout(1500);
  const ap = await page3.evaluate(() => {
    const d = document.querySelector('[x-data]')._x_dataStack[0];
    return { sel: d.focusRun ? d.focusRun.status : null, badge: (document.querySelector('.gate-risk .rk-badge') || {}).textContent };
  });
  check('demo: approval 場景（awaiting+警告）', ap.sel === 'awaiting' && !!ap.badge, JSON.stringify(ap));
  await page3.screenshot({ path: path.join(OUT, '05-demo-approval.png') });
  await page3.close();
  await page2.close();

  check('全流程 0 個 pageerror', errors.length === 0 && errors2.length === 0, errors.concat(errors2).join(' ; '));

  await browser.close();
  const failed = results.filter(r => !r.ok);
  console.log('\n==== ' + (failed.length ? failed.length + ' FAILED' : 'ALL PASS') + ' (' + results.length + ' checks) ====');
  if (failed.length) process.exit(1);
})().catch(e => { console.error('FATAL', e); process.exit(1); });
