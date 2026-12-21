// Renders src/every-table/*.html to ../every-table-*.png (the "Contracts for Every Table" post).
// Usage: node assets/images/src/render-every-table.js
const path = require('path');
const { chromium } = require('playwright');
const dir = path.join(__dirname, 'every-table');
(async () => {
  const browser = await chromium.launch();
  for (const name of ['gate', 'three-files', 'layers']) {
    const page = await browser.newPage({ viewport: { width: 540, height: 1000 }, deviceScaleFactor: 2 });
    await page.goto('file://' + path.join(dir, name + '.html'), { waitUntil: 'networkidle' });
    await page.evaluate(() => document.fonts.ready);
    await page.locator('.fig').screenshot({ path: path.join(__dirname, '..', 'every-table-' + name + '.png') });
    await page.close();
  }
  await browser.close();
})();
