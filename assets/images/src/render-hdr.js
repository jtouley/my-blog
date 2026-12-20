// Renders every src/hdr/*.html to ../hdr-<name>.png (the health-data-registry posts).
// Usage: node assets/images/src/render-hdr.js
const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright');
const dir = path.join(__dirname, 'hdr');
(async () => {
  const browser = await chromium.launch();
  for (const file of fs.readdirSync(dir).filter((f) => f.endsWith('.html')).sort()) {
    const name = path.basename(file, '.html');
    const page = await browser.newPage({ viewport: { width: 540, height: 1000 }, deviceScaleFactor: 2 });
    await page.goto('file://' + path.join(dir, file), { waitUntil: 'networkidle' });
    await page.evaluate(() => document.fonts.ready);
    await page.locator('.fig').screenshot({ path: path.join(__dirname, '..', 'hdr-' + name + '.png') });
    await page.close();
  }
  await browser.close();
})();
