// Render docs/slides.html to docs/Growth_Strategy_generated.pdf (the submitted docs/Growth_Strategy.pdf was edited by hand in PowerPoint) (+ PNG previews in docs/preview/).
// Usage: node scripts/render_slides.js   (requires Playwright + Chromium)
const { chromium } = require('playwright');
const path = require('path');
const fs = require('fs');

(async () => {
  const root = path.resolve(__dirname, '..');
  const html = 'file://' + path.join(root, 'docs', 'slides.html');
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1600, height: 900 }, deviceScaleFactor: 2 });
  await page.goto(html);
  await page.waitForTimeout(500);

  // Overflow check: any card/table that spills past its slide or clips its content.
  const report = await page.$$eval('section.slide', (slides) => slides.map((s, i) => {
    const r = s.getBoundingClientRect();
    const bad = [];
    s.querySelectorAll('.card, table, .answer, .foot').forEach((e) => {
      const q = e.getBoundingClientRect();
      if (q.bottom > r.bottom - 4 || e.scrollHeight > e.clientHeight + 2) {
        bad.push(`${e.className || e.tagName} bottom=${Math.round(q.bottom - r.top)} clip=${e.scrollHeight - e.clientHeight}`);
      }
    });
    return `slide ${i + 1}: ${bad.length ? 'OVERFLOW ' + bad.join(' | ') : 'ok'}`;
  }));
  console.log(report.join('\n'));

  await page.pdf({ path: path.join(root, 'docs', 'Growth_Strategy_generated.pdf'), width: '1600px', height: '900px', printBackground: true });
  const out = path.join(root, 'docs', 'preview_generated');
  fs.mkdirSync(out, { recursive: true });
  const slides = await page.$$('section.slide');
  for (let i = 0; i < slides.length; i++) {
    await slides[i].screenshot({ path: path.join(out, `slide${i + 1}.png`) });
  }
  await browser.close();
})();
