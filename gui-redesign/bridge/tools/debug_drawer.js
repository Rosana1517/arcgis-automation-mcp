// 調試：抽屣打開機制 + 再跑一次按鈕的可達性
const { chromium } = require('playwright-core');
(async () => {
  const browser = await chromium.launch({
    executablePath: process.env.LOCALAPPDATA + '/ms-playwright/chromium-1234/chrome-win64/chrome.exe',
    headless: true,
  });
  const page = await browser.newPage({ viewport: { width: 1600, height: 1000 } });
  page.on('pageerror', e => console.log('PAGEERROR:', e.message));
  await page.goto('http://127.0.0.1:8765/?bridge=1', { waitUntil: 'load' });
  await page.waitForTimeout(2500);

  const info = await page.evaluate(() => {
    const d = document.querySelector('[x-data]')._x_dataStack[0];
    const first = d.runs[0];
    return {
      runCount: d.runs.length,
      selected: d.selected,
      firstId: first && first.id,
      firstStatus: first && first.status,
      focusRunStatus: d.focusRun && d.focusRun.status,
      drawerKeys: Object.keys(d).filter(k => /draw|panel|open|select/i.test(k)),
      drawerEls: [...document.querySelectorAll('[class*="drawer"]')].map(e => ({
        cls: e.className.slice(0, 60), display: getComputedStyle(e).display,
      })),
      rerunCount: [...document.querySelectorAll('button')].filter(b => (b.textContent || '').includes('再跑一次')).length,
    };
  });
  console.log(JSON.stringify(info, null, 2));

  // 嘗試點擊 run 列表第一行
  const rowSel = '.run-row, .runs .run, [class*="run-item"], .station-list > *';
  const rowCount = await page.locator(rowSel).count();
  console.log('run row candidates:', rowCount);
  if (rowCount) {
    await page.locator(rowSel).first().click();
    await page.waitForTimeout(800);
    const after = await page.evaluate(() => {
      const d = document.querySelector('[x-data]')._x_dataStack[0];
      return {
        selected: d.selected,
        focusStatus: d.focusRun && d.focusRun.status,
        rerun: [...document.querySelectorAll('button')].filter(b => (b.textContent || '').includes('再跑一次')).length,
      };
    });
    console.log('after row click:', JSON.stringify(after));
  }
  await browser.close();
})().catch(e => { console.error('FATAL', e); process.exit(1); });
