// 探針：驗證「正在連接真機橋接服務…」toast 是否在 2.6s 後自動消失（非卡死）
const { chromium } = require('playwright-core');
(async () => {
  const browser = await chromium.launch({
    executablePath: process.env.LOCALAPPDATA + '/ms-playwright/chromium-1234/chrome-win64/chrome.exe',
    headless: true,
  });
  const page = await browser.newPage({ viewport: { width: 1560, height: 980 } });
  page.on('pageerror', e => console.log('PAGEERROR:', e.message));
  await page.goto('http://127.0.0.1:8765/?bridge=1', { waitUntil: 'load' });
  const t0 = Date.now();
  let sawVisible = false, hiddenAt = null;
  while (Date.now() - t0 < 9000) {
    const vis = await page.evaluate(() => {
      const el = document.querySelector('.toast');
      if (!el) return null;
      return getComputedStyle(el).display !== 'none' && getComputedStyle(el).opacity !== '0';
    });
    if (vis) sawVisible = true;
    if (sawVisible && !vis && hiddenAt === null) hiddenAt = Date.now() - t0;
    await page.waitForTimeout(250);
  }
  console.log('sawVisible=', sawVisible, 'hiddenAfterMs=', hiddenAt);
  const stillVisible = await page.evaluate(() => {
    const el = document.querySelector('.toast');
    return el ? getComputedStyle(el).display !== 'none' : null;
  });
  console.log('stillVisible@9s=', stillVisible);
  const msg = await page.evaluate(() => {
    const el = document.querySelector('.toast');
    return el ? el.textContent.trim() : null;
  });
  console.log('toastText=', msg);
  await browser.close();
})().catch(e => { console.error('FATAL', e); process.exit(1); });
