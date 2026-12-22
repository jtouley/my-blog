// Renders src/agent-gates/*.html to ../agent-gates-*.png (the "Hooks Are Rules" post).
// Usage: node assets/images/src/render-agent-gates.js
const path = require('path');
const { chromium } = require('playwright');
const dir = path.join(__dirname, 'agent-gates');
(async () => {
  const browser = await chromium.launch();
  for (const name of ['blocked', 'four-gates', 'handoff', 'fail-open']) {
    const page = await browser.newPage({ viewport: { width: 540, height: 1000 }, deviceScaleFactor: 2 });
    await page.goto('file://' + path.join(dir, name + '.html'), { waitUntil: 'networkidle' });
    await page.evaluate(() => document.fonts.ready);
    await page.locator('.fig').screenshot({ path: path.join(__dirname, '..', 'agent-gates-' + name + '.png') });
    await page.close();
  }
  await browser.close();
})();
