// Renders src/mutation/*.html to ../mutation-*.png (the mutation-testing post).
// Usage: node assets/images/src/render-mutation.js
const path = require('path');
const { chromium } = require('playwright');
const dir = path.join(__dirname, 'mutation');
(async () => {
  const browser = await chromium.launch();
  for (const name of ['survivor', 'ratio', 'hard-stop']) {
    const page = await browser.newPage({ viewport: { width: 540, height: 1000 }, deviceScaleFactor: 2 });
    await page.goto('file://' + path.join(dir, name + '.html'), { waitUntil: 'networkidle' });
    await page.evaluate(() => document.fonts.ready);
    await page.locator('.fig').screenshot({ path: path.join(__dirname, '..', 'mutation-' + name + '.png') });
    await page.close();
  }
  await browser.close();
})();
