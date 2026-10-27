// 響應式驗證：小視窗下不再被裁切（html,body 原寫死 1280x800）
const { chromium } = require('playwright-core');
(async () => {
  const browser = await chromium.launch({
    executablePath: process.env.LOCALAPPDATA + '/ms-playwright/chromium-1234/chrome-win64/chrome.exe',
    headless: true,
  });
  const results = [];
  for (const vp of [{ width: 1280, height: 720 }, { width: 1366, height: 768 }, { width: 1920, height: 1080 }]) {
    const page = await browser.newPage({ viewport: vp });
    const errors = [];
    page.on('pageerror', e => errors.push(e.message));
    await page.goto('http://127.0.0.1:8765/?bridge=1', { waitUntil: 'load' });
    await page.waitForTimeout(2200);
    const m = await page.evaluate(() => {
      const q = s => document.querySelector(s);
      const input = q('.field input');
      const strip = q('.map-strip');
      const band = q('.signal-band');
      const footer = q('footer') || q('.compose');
      return {
        docW: document.documentElement.scrollWidth,
        clientW: document.documentElement.clientWidth,
        inputVisible: !!input && input.getBoundingClientRect().width > 0,
        stripVisible: !!strip && strip.offsetParent !== null,
        bandH: band ? Math.round(band.getBoundingClientRect().height) : null,
        inputBottom: input ? Math.round(input.getBoundingClientRect().bottom) : null,
        vh: window.innerHeight,
        hScroll: document.documentElement.scrollWidth > document.documentElement.clientWidth,
      };
    });
    results.push({ vp: vp.width + 'x' + vp.height, ...m, jsErrors: errors.length });
    await page.close();
  }
  console.log(JSON.stringify(results, null, 2));
  await browser.close();
})().catch(e => { console.error('FATAL', e); process.exit(1); });
