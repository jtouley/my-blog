// Renders src/contract-prompt/*.html to ../contract-prompt-*.png (the "Contract Is the Prompt" post).
// Usage: node assets/images/src/render-contract-prompt.js
const path = require('path');
const { chromium } = require('playwright');
const dir = path.join(__dirname, 'contract-prompt');
(async () => {
  const browser = await chromium.launch();
  for (const name of ['three-layers', 'refusal', 'caveat-sources']) {
    const page = await browser.newPage({ viewport: { width: 540, height: 1000 }, deviceScaleFactor: 2 });
    await page.goto('file://' + path.join(dir, name + '.html'), { waitUntil: 'networkidle' });
    await page.evaluate(() => document.fonts.ready);
    await page.locator('.fig').screenshot({ path: path.join(__dirname, '..', 'contract-prompt-' + name + '.png') });
    await page.close();
  }
  await browser.close();
})();
