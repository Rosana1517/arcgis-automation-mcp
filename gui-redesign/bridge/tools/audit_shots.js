// UI 現狀視覺審計：多狀態截圖（1560×980 = GUI 原生窗口尺寸）
const { chromium } = require('playwright-core');
const path = require('path');
const OUT = 'C:/Users/Tong/Desktop/Project 2/ArcGIS自動化操控/gui-redesign/final/shots/audit-20261018';

(async () => {
  const browser = await chromium.launch({
    executablePath: process.env.LOCALAPPDATA + '/ms-playwright/chromium-1234/chrome-win64/chrome.exe',
    headless: true,
  });
  const page = await browser.newPage({ viewport: { width: 1560, height: 980 } });
  page.on('pageerror', e => console.log('PAGEERROR:', e.message));
  await page.goto('http://127.0.0.1:8765/?bridge=1', { waitUntil: 'load' });
  await page.waitForTimeout(2500);
  await page.screenshot({ path: path.join(OUT, '01-default.png') });

  // 地圖面板展開
  await page.locator('.map-strip').click();
  await page.waitForTimeout(400);
  await page.screenshot({ path: path.join(OUT, '02-map-panel.png') });
  await page.locator('.map-strip').click();

  // 風險盤（plan 零副作用，不執行）
  await page.locator('.field input').fill('UI 審計用作業');
  await page.locator('button.send').click();
  await page.waitForSelector('.risk-tray', { state: 'visible', timeout: 20000 });
  await page.waitForTimeout(300);
  await page.screenshot({ path: path.join(OUT, '03-risk-tray.png') });
  await page.locator('.risk-tray button:has-text("退回修改")').click();

  // 抽屣：選一筆 succeeded run
  const succeeded = await page.evaluate(async () => {
    const j = await (await fetch('/api/runs')).json();
    return (j.runs || []).find(r => r.status === 'succeeded');
  });
  if (succeeded) {
    await page.evaluate((rid) => { document.querySelector('[x-data]')._x_dataStack[0].selected = rid; }, succeeded.run_id);
    await page.waitForTimeout(900);
    await page.screenshot({ path: path.join(OUT, '04-drawer-succeeded.png') });
    // 範本表單（抽屣內的按鈕，非手動工作區editor-head）
    const tplBtn = page.locator('.drawer button:has-text("存為範本")');
    if (await tplBtn.count()) { await tplBtn.first().click(); await page.waitForTimeout(300); }
    await page.screenshot({ path: path.join(OUT, '05-template-form.png') });
  }

  // 手動工作流工作區
  await page.locator('button.ws:has-text("手動工作流")').click();
  await page.waitForTimeout(500);
  await page.screenshot({ path: path.join(OUT, '06-manual-workspace.png') });

  // demo 模式
  const page2 = await browser.newPage({ viewport: { width: 1560, height: 980 } });
  await page2.goto('http://127.0.0.1:8765/?state=approval', { waitUntil: 'load' });
  await page2.waitForTimeout(1500);
  await page2.screenshot({ path: path.join(OUT, '07-demo-approval.png') });
  await page2.close();

  await browser.close();
  console.log('AUDIT SHOTS DONE');
})().catch(e => { console.error('FATAL', e); process.exit(1); });
