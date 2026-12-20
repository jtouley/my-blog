// Renders src/test-set/*.html to ../test-set-*.png (the coding-agent test-set post).
// Usage: node assets/images/src/render-test-set.js
const path = require('path');
const { chromium } = require('playwright');
const dir = path.join(__dirname, 'test-set');
(async () => {
  const browser = await chromium.launch();
  for (const name of ['de-overfit', 'hash-guard', 'sealed-set']) {
    const page = await browser.newPage({ viewport: { width: 540, height: 1000 }, deviceScaleFactor: 2 });
    await page.goto('file://' + path.join(dir, name + '.html'), { waitUntil: 'networkidle' });
    await page.evaluate(() => document.fonts.ready);
    await page.locator('.fig').screenshot({ path: path.join(__dirname, '..', 'test-set-' + name + '.png') });
    await page.close();
  }
  await browser.close();
})();
