// Renders health-data-registry-pipeline.html to ../health-data-registry-pipeline.png
// Usage: node assets/images/src/render-pipeline.js
const path = require('path');
const { chromium } = require('playwright');
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1100, height: 1400 }, deviceScaleFactor: 2 });
  await page.goto('file://' + path.join(__dirname, 'health-data-registry-pipeline.html'));
  await page.evaluate(() => document.fonts.ready);
  await page.locator('#figure').screenshot({ path: path.join(__dirname, '..', 'health-data-registry-pipeline.png') });
  await browser.close();
})();
