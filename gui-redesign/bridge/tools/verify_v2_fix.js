// 修復復驗（lead 親跑）：dispatchReal 假受理缺陷修正後的 bridge 模式全鏈
// 1) 地圖感知條出現 2) compose→plan→風險盤→核准→execute→succeeded
// 3) 【缺陷修復點】抽屣「再跑一次」→ 必須彈風險盤並建 run（不再只 toast）
const { chromium } = require('playwright-core');

(async () => {
  const browser = await chromium.launch({
    executablePath: process.env.LOCALAPPDATA + '/ms-playwright/chromium-1234/chrome-win64/chrome.exe',
    headless: true,
  });
  const page = await browser.newPage({ viewport: { width: 1600, height: 1000 } });
  const errors = [];
  page.on('pageerror', e => errors.push('PAGEERROR: ' + e.message));
  page.on('console', m => { if (m.type() === 'error') errors.push('CONSOLE: ' + m.text()); });

  const steps = [];
  const ok = (name, pass, extra) => { steps.push((pass ? 'PASS' : 'FAIL') + ' ' + name + (extra ? ' :: ' + extra : '')); return pass; };

  const d = () => page.evaluate(() => document.querySelector('[x-data]')._x_dataStack[0]);
  const runs = () => page.evaluate(async () => (await (await fetch('/api/runs')).json()).runs || []);
  const waitRun = async (pred, timeout = 120000) => {
    const t0 = Date.now();
    while (Date.now() - t0 < timeout) {
      const r = (await runs()).find(pred);
      if (r && ['succeeded', 'failed', 'cancelled'].includes(r.status)) return r;
      await page.waitForTimeout(1500);
    }
    return null;
  };

  await page.goto('http://127.0.0.1:8765/?bridge=1', { waitUntil: 'load' });

  // 1) 地圖感知（真實圖層）
  await page.waitForFunction(() => {
    const s = document.querySelector('.map-strip');
    return s && s.offsetParent !== null && /圖層\s*2/.test(s.textContent);
  }, { timeout: 60000 });
  const strip = await page.locator('.map-strip').innerText();
  ok('mapstrip 真實圖層', /TRACE_~1|trace_points3|圖層/.test(strip), strip.replace(/\s+/g, ' ').slice(0, 90));

  // 2) compose → plan → 風險盤 → 核准 → execute
  await page.locator('.field input').fill('復驗 rerun 修復 ' + Date.now() % 100000);
  await page.locator('button.send').click();
  await page.waitForSelector('.risk-tray', { state: 'visible', timeout: 20000 });
  const trayTxt = await page.locator('.risk-tray').innerText();
  ok('風險盤出現(plan)', /執行前風險確認/.test(trayTxt));
  const digestA = await page.evaluate(() => document.querySelector('[x-data]')._x_dataStack[0].planDigest);
  ok('planDigest 存在', !!digestA);
  await page.locator('.risk-tray .btn.primary').click();

  const runA = await waitRun(r => r.label && r.label.includes('復驗 rerun 修復'));
  ok('run A succeeded', !!runA && runA.status === 'succeeded', runA ? runA.status + ' ' + runA.run_id.slice(0, 8) : 'not found');

  // 3) 【修復點】抽屣再跑一次 → 風險盤 → 核准 → 第二筆 run
  await page.evaluate((rid) => { document.querySelector('[x-data]')._x_dataStack[0].selected = rid; }, runA.run_id);
  // 等 Alpine 把 focusRun 渲染到位（輪詢周期 900ms，勿用裸 sleep）
  await page.waitForFunction((rid) => {
    const d = document.querySelector('[x-data]')._x_dataStack[0];
    return d.focusRun && d.focusRun.id === rid && d.focusRun.status === 'succeeded';
  }, runA.run_id, { timeout: 15000 });
  const rerunBtn = page.locator('button:has-text("再跑一次")');
  const rerunVisible = await rerunBtn.count();
  ok('抽屣再跑一次按鈕存在', rerunVisible > 0);
  if (rerunVisible) {
    await rerunBtn.first().click();
    let trayShown = true;
    try { await page.waitForSelector('.risk-tray', { state: 'visible', timeout: 15000 }); }
    catch (e) { trayShown = false; }
    ok('【修復】再跑一次彈風險盤（非假受理）', trayShown);
    if (trayShown) {
      const digestB = await page.evaluate(() => document.querySelector('[x-data]')._x_dataStack[0].planDigest);
      ok('新 planDigest 與前次不同', !!digestB && digestB !== digestA);
      await page.locator('.risk-tray .btn.primary').click();
      const t0 = Date.now();
      let runB = null;
      while (Date.now() - t0 < 120000) {
        const list = await runs();
        runB = list.find(r => r.created_at > runA.created_at);
        if (runB && ['succeeded', 'failed', 'cancelled'].includes(runB.status)) break;
        await page.waitForTimeout(1500);
      }
      ok('run B 新建並 succeeded', !!runB && runB.status === 'succeeded', runB ? runB.status + ' ' + runB.run_id.slice(0, 8) : 'not found');
    }
  }

  const pass = steps.filter(s => s.startsWith('FAIL')).length === 0 && errors.length === 0;
  console.log('=== STEPS ===\n' + steps.join('\n'));
  console.log('=== ERRORS ===', errors.length ? errors : 'NONE');
  console.log('=== RESULT:', pass ? 'ALL PASS' : 'HAS FAILURES', '===');
  await browser.close();
  process.exit(pass ? 0 : 1);
})().catch(e => { console.error('FATAL', e); process.exit(1); });
