// Renders src/review-prompt/*.html to ../review-prompt-*.png (the "Don't Tell Your AI Reviewer What You Suspect" post).
// Usage: node assets/images/src/render-review-prompt.js
const path = require('path');
const { chromium } = require('playwright');
const dir = path.join(__dirname, 'review-prompt');
(async () => {
  const browser = await chromium.launch();
  for (const name of ['hunch', 'round-two', 'rounds']) {
    const page = await browser.newPage({ viewport: { width: 540, height: 1000 }, deviceScaleFactor: 2 });
    await page.goto('file://' + path.join(dir, name + '.html'), { waitUntil: 'networkidle' });
    await page.evaluate(() => document.fonts.ready);
    await page.locator('.fig').screenshot({ path: path.join(__dirname, '..', 'review-prompt-' + name + '.png') });
    await page.close();
  }
  await browser.close();
})();
