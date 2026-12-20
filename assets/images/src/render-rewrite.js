// Renders src/rewrite/*.html to ../rewrite-*.png (the "Rewrite You Don't Ship" post).
// Usage: node assets/images/src/render-rewrite.js
const path = require('path');
const { chromium } = require('playwright');
const dir = path.join(__dirname, 'rewrite');
(async () => {
  const browser = await chromium.launch();
  for (const name of ['harness', 'refusal', 'page-time']) {
    const page = await browser.newPage({ viewport: { width: 540, height: 1000 }, deviceScaleFactor: 2 });
    await page.goto('file://' + path.join(dir, name + '.html'), { waitUntil: 'networkidle' });
    await page.evaluate(() => document.fonts.ready);
    await page.locator('.fig').screenshot({ path: path.join(__dirname, '..', 'rewrite-' + name + '.png') });
    await page.close();
  }
  await browser.close();
})();
