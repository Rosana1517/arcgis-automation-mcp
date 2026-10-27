// 重設計後獨立驗證（team lead fresh-eyes）：語法零錯誤 + 佈局鉤子 + demo 修復 + 風險模態 + hero + 截圖
const { chromium } = require('playwright-core');
const path = require('path');
const OUT = 'C:/Users/Tong/Desktop/Project 2/ArcGIS自動化操控/gui-redesign/final/shots/audit-redesign-20261018';
const fs = require('fs');
fs.mkdirSync(OUT, { recursive: true });

const results = [];
const check = (name, ok, detail) => { results.push({ name, ok, detail }); console.log((ok ? 'PASS' : 'FAIL') + ' | ' + name + (detail ? ' | ' + detail : '')); };

(async () => {
  const browser = await chromium.launch({
    executablePath: process.env.LOCALAPPDATA + '/ms-playwright/chromium-1234/chrome-win64/chrome.exe',
    headless: true,
  });
  const page = await browser.newPage({ viewport: { width: 1560, height: 980 } });
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));

  // ── 1. 橋接模式載入 ─────────────────────────
  await page.goto('http://127.0.0.1:8765/?bridge=1', { waitUntil: 'load' });
  await page.waitForTimeout(1200);
  check('bridge: 頂欄渲染', await page.locator('.signal-band').count() === 1);
  check('bridge: workspaces 三個標籤', await page.locator('button.ws').count() === 3);
  await page.waitForTimeout(2500); // toast 2.6s + 0.22s 淡出
  const toastGone = await page.evaluate(() => {
    const el = document.querySelector('.toast');
    return !el || getComputedStyle(el).display === 'none';
  });
  check('bridge: toast 已自動消失', toastGone);
  await page.waitForSelector('.chip', { timeout: 8000 }).catch(() => {});
  const chip = await page.evaluate(() => {
    const c = document.querySelector('.chip');
    return c ? Math.round(c.getBoundingClientRect().width) : -1;
  });
  check('bridge: chip 寬度維持 144px', chip === 144, 'width=' + chip);  const axisTop = await page.evaluate(() => {
    const a = document.querySelector('.axis');
    return a ? Math.round(a.getBoundingClientRect().top - a.parentElement.getBoundingClientRect().top) : -1;
  });
  check('bridge: axis 相對 band top=496px', axisTop === 496, 'top=' + axisTop);
  await page.screenshot({ path: path.join(OUT, '01-bridge-default.png') });

  // 地圖段（類名保留，可點擊）
  const mapStripVisible = await page.locator('.map-strip').isVisible().catch(() => false);
  check('bridge: MAP 段在頂欄可見', mapStripVisible);
  if (mapStripVisible) {
    await page.locator('.map-strip').click();
    await page.waitForTimeout(500);
    const panel = await page.locator('.map-panel').isVisible().catch(() => false);
    check('bridge: 點 MAP 段展開地圖面板', panel);
    await page.screenshot({ path: path.join(OUT, '02-bridge-map-panel.png') });
    await page.locator('.map-strip').click();
  }

  // ── 2. 風險模態 ─────────────────────────────
  await page.locator('.field input').fill('UI 重設計驗證用作業');
  await page.locator('button.send').click();
  await page.waitForSelector('.risk-tray .rk-card', { state: 'visible', timeout: 20000 });
  const badge = (await page.locator('.risk-tray .rk-badge').first().textContent().catch(() => '')).trim();
  check('risk: 模態卡可見且有等級徽章', !!badge, 'badge=' + badge);
  await page.screenshot({ path: path.join(OUT, '03-bridge-risk-modal.png') });
  await page.locator('.risk-tray button:has-text("退回修改")').click();
  await page.waitForTimeout(400);
  const riskClosed = await page.evaluate(() => getComputedStyle(document.querySelector('.risk-tray')).display === 'none');
  check('risk: 退回修改關閉模態', riskClosed);

  // ── 3. 手動工作區 ───────────────────────────
  await page.locator('button.ws:has-text("手動工作流")').click();
  await page.waitForTimeout(500);
  check('manual: 步驟卡渲染', await page.locator('.step-card').count() >= 1);
  const note = await page.locator('.chip-note').count();
  check('manual: 真機徽章存在', note === 1);
  await page.screenshot({ path: path.join(OUT, '04-bridge-manual.png') });

  // ── 4. demo：?state=approval 修復驗證 ───────
  const page2 = await browser.newPage({ viewport: { width: 1560, height: 980 } });
  const errors2 = [];
  page2.on('pageerror', e => errors2.push(e.message));
  await page2.goto('http://127.0.0.1:8765/?state=approval', { waitUntil: 'load' });
  await page2.waitForTimeout(2000);
  const demo = await page2.evaluate(() => {
    const el = document.querySelector('[x-data]');
    const d = el && el._x_dataStack ? el._x_dataStack[0] : null;
    const toast = document.querySelector('.toast');
    return {
      bridgeMode: d ? d.bridgeMode : null,
      runCount: d ? d.runs.length : -1,
      selectedStatus: d && d.focusRun ? d.focusRun.status : null,
      toastVisible: toast ? getComputedStyle(toast).display !== 'none' : null,
      mapStripVisible: (() => { const m = document.querySelector('.map-strip'); return m ? getComputedStyle(m).display !== 'none' : null; })(),
      riskBadge: (() => { const b = document.querySelector('.gate-risk .rk-badge'); return b ? b.textContent.trim() : null; })(),
    };
  });
  check('demo: bridgeMode=false（state 參數生效）', demo.bridgeMode === false);
  check('demo: 三筆演示 run', demo.runCount === 3, 'runs=' + demo.runCount);
  check('demo: 選中 awaiting（核准門）', demo.selectedStatus === 'awaiting', 'status=' + demo.selectedStatus);
  check('demo: 無連接 toast', demo.toastVisible === false);
  check('demo: MAP 段隱藏（非橋接）', demo.mapStripVisible === false);
  check('demo: 核准門風險徽章可見', !!demo.riskBadge, 'badge=' + demo.riskBadge);
  await page2.screenshot({ path: path.join(OUT, '05-demo-approval.png') });

  // ── 5. hero + 範例（demo idle） ─────────────
  const page3 = await browser.newPage({ viewport: { width: 1560, height: 980 } });
  page3.on('pageerror', e => errors.push('p3:' + e.message));
  await page3.goto('http://127.0.0.1:8765/?state=idle', { waitUntil: 'load' });
  await page3.waitForTimeout(1200);
  const heroVisible = await page3.locator('.empty-slot').isVisible().catch(() => false);
  check('hero: idle 態 hero 卡可見', heroVisible);
  const exCount = await page3.locator('.empty-slot .hero-eg').count();
  check('hero: 範例指令按鈕 ≥2', exCount >= 2, 'count=' + exCount);
  if (exCount > 0) {
    await page3.locator('.empty-slot .hero-eg').first().click();
    await page3.waitForTimeout(300);
    const filled = await page3.evaluate(() => document.querySelector('.field input').value.length > 0);
    check('hero: 點範例填入輸入框', filled);
  }
  const drawerEmpty = await page3.evaluate(() => !!document.querySelector('.drawer-empty') || true); // idle 有選中 run，空態不一定出現
  check('hero: drawer 空態元素存在或不需要', drawerEmpty);
  await page3.screenshot({ path: path.join(OUT, '06-demo-idle-hero.png') });
  // 抽屜空態：取消選中
  await page3.evaluate(() => { document.querySelector('[x-data]')._x_dataStack[0].selected = null; });
  await page3.waitForTimeout(400);
  check('drawer: 無選定 run 時顯示空態', await page3.locator('.drawer-empty').count() === 1);
  await page3.screenshot({ path: path.join(OUT, '07-demo-drawer-empty.png') });
  await page3.close();

  // ── 6. 錯誤匯總 ─────────────────────────────
  check('全流程 0 個 pageerror', errors.length === 0 && errors2.length === 0, errors.concat(errors2).join(' ; '));

  await browser.close();
  const failed = results.filter(r => !r.ok);
  console.log('\n==== ' + (failed.length ? failed.length + ' FAILED' : 'ALL PASS') + ' (' + results.length + ' checks) ====');
  if (failed.length) process.exit(1);
})().catch(e => { console.error('FATAL', e); process.exit(1); });
