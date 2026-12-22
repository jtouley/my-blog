// Renders src/ratchet/*.html to ../ratchet-*.png (the "Ratchets" post).
// Usage: node assets/images/src/render-ratchet.js
const path = require('path');
const { chromium } = require('playwright');
const dir = path.join(__dirname, 'ratchet');
(async () => {
  const browser = await chromium.launch();
  for (const name of ['refusal', 'budgets']) {
    const page = await browser.newPage({ viewport: { width: 540, height: 1000 }, deviceScaleFactor: 2 });
    await page.goto('file://' + path.join(dir, name + '.html'), { waitUntil: 'networkidle' });
    await page.evaluate(() => document.fonts.ready);
    await page.locator('.fig').screenshot({ path: path.join(__dirname, '..', 'ratchet-' + name + '.png') });
    await page.close();
  }
  await browser.close();
})();
