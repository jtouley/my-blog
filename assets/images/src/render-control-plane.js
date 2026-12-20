// Renders src/control-plane/*.html to ../control-plane-*.png (the coffee-data-tracker control-plane post).
// Usage: node assets/images/src/render-control-plane.js [path/to/coffee-data-tracker]
// With a coffee-data-tracker checkout, it first re-renders control-plane/publish-sheet.png from the admin's own
// markup and CSS (publish-sheet.html, served from that checkout); without one it uses the committed screenshot.
const fs = require('fs');
const os = require('os');
const path = require('path');
const { chromium } = require('playwright');
const dir = path.join(__dirname, 'control-plane');
(async () => {
  const browser = await chromium.launch();
  const cdt = process.argv[2];
  if (cdt) {
    const css = (f) => fs.readFileSync(path.join(cdt, f), 'utf8');
    const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'sheet-'));
    fs.cpSync(path.join(cdt, 'app/static/fonts'), path.join(tmp, 'fonts'), { recursive: true });
    fs.writeFileSync(path.join(tmp, 'app.css'), css('app/static/app.css').replaceAll('url(/static/fonts/', 'url(fonts/'));
    fs.writeFileSync(path.join(tmp, 'admin.css'), css('admin/static/admin.css'));
    const html = fs.readFileSync(path.join(dir, 'publish-sheet.html'), 'utf8').replaceAll('CDT/app/static/', '').replaceAll('CDT/admin/static/', '');
    fs.writeFileSync(path.join(tmp, 'sheet.html'), html);
    const page = await browser.newPage({ viewport: { width: 400, height: 800 }, deviceScaleFactor: 2, colorScheme: 'light' });
    await page.goto('file://' + path.join(tmp, 'sheet.html'), { waitUntil: 'networkidle' });
    await page.evaluate(() => document.fonts.ready);
    await page.locator('dialog').screenshot({ path: path.join(dir, 'publish-sheet.png') });
    await page.close();
  }
  for (const name of ['append-only', 'write-path', 'publish-confirm', 'plan-guard']) {
    const page = await browser.newPage({ viewport: { width: 540, height: 1000 }, deviceScaleFactor: 2 });
    await page.goto('file://' + path.join(dir, name + '.html'), { waitUntil: 'networkidle' });
    await page.evaluate(() => document.fonts.ready);
    await page.locator('.fig').screenshot({ path: path.join(__dirname, '..', 'control-plane-' + name + '.png') });
    await page.close();
  }
  await browser.close();
})();
