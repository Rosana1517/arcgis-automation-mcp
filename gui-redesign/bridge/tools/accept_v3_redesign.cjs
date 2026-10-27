// v3 重設計三點驗收（team-lead 規格：(a)/(b)/(c)）
const { chromium } = require('playwright-core');
const SHOT = 'c:/Users/Tong/Desktop/Project 2/ArcGIS自動化操控/gui-redesign/final/shots/live-v2/';

(async () => {
  const browser = await chromium.launch({
    executablePath: process.env.LOCALAPPDATA + '/ms-playwright/chromium-1234/chrome-win64/chrome.exe',
    headless: true,
  });
  const out = [];
  const ok = (n, p, x) => { out.push((p ? 'PASS' : 'FAIL') + ' ' + n + (x ? ' :: ' + x : '')); return p; };
  const d = (page) => page.evaluate(() => document.querySelector('[x-data]')._x_dataStack[0]);

  // ── (a) /?bridge=1 載入無 pageerror、hero/toast 正常
  {
    const page = await browser.newPage({ viewport: { width: 1600, height: 1000 } });
    const errs = [];
    page.on('pageerror', e => errs.push('PAGEERROR: ' + e.message));
    page.on('console', m => { if (m.type() === 'error' && !/favicon/i.test(m.text())) errs.push('CONSOLE: ' + m.text()); });
    await page.goto('http://127.0.0.1:8765/?bridge=1', { waitUntil: 'load' });
    await page.waitForTimeout(2600);
    ok('(a) 載入 0 pageerror/console 錯誤', errs.length === 0, errs.join(' | ') || 'none');
    const hero = await page.evaluate(() => {
      const es = document.querySelector('.empty-slot');
      const eg = document.querySelectorAll('.hero-eg');
      return { visible: !!es && es.offsetParent !== null, egCount: eg.length,
               egText: eg.length ? eg[0].textContent.trim() : '',
               headerH: Math.round(document.querySelector('.signal-band').getBoundingClientRect().height) };
    });
    ok('(a) idle hero 可見（bridgeMode 初始空隊列）', hero.visible);
    ok('(a) hero 範例膠囊 ×2（含 trace_points3 範例）', hero.egCount === 2, hero.egText.slice(0, 40));
    ok('(a) header 合併後 ~50px（實測 ' + hero.headerH + 'px）', hero.headerH >= 46 && hero.headerH <= 56);
    const t = await d(page).catch(() => null);
    const toastOk = t ? /正在連接真機橋接服務/.test(t.toastMsg || '') : false;
    ok('(a) 連接 toast 機制正常（toastMsg 留痕）', toastOk, t ? (t.toastMsg || '').slice(0, 30) : 'n/a');
    await page.screenshot({ path: SHOT + 'v3-bridge-hero.png' });
    await page.close();
  }

  // ── (b) /?state=approval 在橋接埠 → 演示場景（bug fix 驗證）
  {
    const page = await browser.newPage({ viewport: { width: 1600, height: 1000 } });
    const errs = [];
    page.on('pageerror', e => errs.push('PAGEERROR: ' + e.message));
    page.on('console', m => { if (m.type() === 'error' && !/favicon/i.test(m.text())) errs.push('CONSOLE: ' + m.text()); });
    await page.goto('http://127.0.0.1:8765/?state=approval', { waitUntil: 'load' });
    await page.waitForTimeout(1200);
    const st = await page.evaluate(() => {
      const dd = document.querySelector('[x-data]')._x_dataStack[0];
      return {
        runs: dd.runs.length, bridgeMode: dd.bridgeMode, connected: dd.connected,
        selected: dd.selected, ws: dd.workspace,
        toastMsg: dd.toastMsg || '', toastShow: dd.toastShow,
        stripHidden: (() => { const s = document.querySelector('.map-strip'); return !s || s.offsetParent === null; })(),
        agentMeter: (document.querySelector('.band-meters').textContent.match(/AGENT[^·]*·\s*GPT-5/) || [])[0] || '',
      };
    });
    ok('(b) approval 有 3 筆 runs（非橋接空頁）', st.runs === 3, 'runs=' + st.runs);
    ok('(b) bridgeMode=false（?state 優先於橋接埠）', st.bridgeMode === false);
    ok('(b) MAP 段隱藏（非橋接 UI）', st.stripHidden);
    ok('(b) AGENT meter 顯示（GPT-5）', /GPT-5/.test(st.agentMeter), st.agentMeter);
    ok('(b) 無「正在連接」toast', !/正在連接/.test(st.toastMsg) && st.toastShow === false);
    ok('(b) selected=71d2 awaiting 卡出現', st.selected === 'run-20261016-71d2');
    ok('(b) 0 pageerror', errs.length === 0, errs.join(' | ') || 'none');
    await page.screenshot({ path: SHOT + 'v3-demo-approval.png' });
    await page.close();
  }

  // ── (c) 風險模態：fill+執行 → .risk-tray 可見且含 .rk-card → 退回修改關閉
  {
    const page = await browser.newPage({ viewport: { width: 1600, height: 1000 } });
    const errs = [];
    page.on('pageerror', e => errs.push('PAGEERROR: ' + e.message));
    page.on('console', m => { if (m.type() === 'error' && !/favicon/i.test(m.text())) errs.push('CONSOLE: ' + m.text()); });
    await page.goto('http://127.0.0.1:8765/?bridge=1', { waitUntil: 'load' });
    await page.waitForTimeout(2000);
    await page.locator('.field input').fill('v3 風險模態驗收 ' + Date.now() % 100000);
    await page.locator('button.send').click();
    await page.waitForSelector('.risk-tray', { state: 'visible', timeout: 20000 });
    await page.waitForTimeout(400);   // 等 rkIn 入場動畫（.22s）結束再量測幾何
    const m = await page.evaluate(() => {
      const tray = document.querySelector('.risk-tray');
      const card = document.querySelector('.risk-tray .rk-card');
      const r = tray.getBoundingClientRect();
      const c = card.getBoundingClientRect();
      return {
        overlay: getComputedStyle(tray).backgroundColor,
        centeredX: Math.abs((c.left + c.width / 2) - window.innerWidth / 2) < 2,
        centeredY: Math.abs((c.top + c.height / 2) - window.innerHeight / 2) < 2,
        cardW: Math.round(c.width), maxW: Math.round(card.getBoundingClientRect().width),
        topBorder: getComputedStyle(card).borderTopWidth + ' ' + getComputedStyle(card).borderTopColor,
        txt: card.textContent.includes('執行前風險確認') && card.textContent.includes('輸出路徑'),
      };
    });
    ok('(c) .risk-tray 可見且含 .rk-card', true);
    ok('(c) 覆蓋層 rgba(8,10,12,.62)', m.overlay === 'rgba(8, 10, 12, 0.62)', m.overlay);
    ok('(c) 卡片水平＋垂直居中', m.centeredX && m.centeredY);
    ok('(c) 卡片 ≤580px 寬', m.cardW <= 580, 'w=' + m.cardW);
    ok('(c) 等級頂邊框（>=3px 有色）', /^3px/.test(m.topBorder) && !/rgb\(54, 61, 70\)/.test(m.topBorder), m.topBorder);
    ok('(c) 標題+輸出路徑在卡內', m.txt);
    await page.screenshot({ path: SHOT + 'v3-risk-modal.png' });
    await page.locator('.risk-tray button:has-text("退回修改")').click();
    await page.waitForSelector('.risk-tray', { state: 'hidden', timeout: 4000 });
    ok('(c) 「退回修改」關閉模態', true);
    ok('(c) 全流程 0 pageerror', errs.length === 0, errs.join(' | ') || 'none');
    await page.close();
  }

  console.log('=== V3 ACCEPTANCE ===\n' + out.join('\n'));
  const fail = out.filter(s => s.startsWith('FAIL')).length;
  console.log('=== RESULT:', fail === 0 ? 'ALL PASS' : 'HAS FAILURES', '===');
  await browser.close();
  process.exit(fail ? 1 : 0);
})().catch(e => { console.error('FATAL', e); process.exit(1); });
