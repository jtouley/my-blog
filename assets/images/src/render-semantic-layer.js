// Renders src/semantic-layer/*.html to ../semantic-layer-*.png (the "One Metric, One Definition" post).
// Usage: node assets/images/src/render-semantic-layer.js
const path = require('path');
const { chromium } = require('playwright');
const dir = path.join(__dirname, 'semantic-layer');
(async () => {
  const browser = await chromium.launch();
  for (const name of ['split', 'reader', 'ontology']) {
    const page = await browser.newPage({ viewport: { width: 540, height: 1000 }, deviceScaleFactor: 2 });
    await page.goto('file://' + path.join(dir, name + '.html'), { waitUntil: 'networkidle' });
    await page.evaluate(() => document.fonts.ready);
    await page.locator('.fig').screenshot({ path: path.join(__dirname, '..', 'semantic-layer-' + name + '.png') });
    await page.close();
  }
  await browser.close();
})();
