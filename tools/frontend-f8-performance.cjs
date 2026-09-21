// Local observed motion cost, not a cross-device benchmark or production SLO.
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const fs = require('node:fs');
const path = require('node:path');
async function main() {
  const browser = await chromium.launch({ channel: 'msedge', headless: true });
  try {
    const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
    await page.goto('http://127.0.0.1:5173/design-system');
    await page.waitForLoadState('networkidle');
    const cdp = await page.context().newCDPSession(page);
    await cdp.send('Performance.enable');
    const read = async () => Object.fromEntries((await cdp.send('Performance.getMetrics')).metrics.map(m => [m.name, m.value]));
    const samples = [];
    for (let i = 0; i < 6; i++) {
      await page.getByRole('button', { name: '打开弹窗', exact: true }).click();
      const start = await read();
      await page.waitForTimeout(100);
      const end = await read();
      samples.push({ layoutDuringEntry: end.LayoutCount - start.LayoutCount, taskDuringEntryMs: (end.TaskDuration - start.TaskDuration) * 1000 });
      await page.getByRole('dialog', { name: '确认操作' }).evaluate(el => Promise.all(el.getAnimations().map(a => a.finished.catch(() => undefined))));
      await page.keyboard.press('Escape');
      await page.getByRole('dialog', { name: '确认操作' }).waitFor({ state: 'hidden' });
    }
    const output = path.resolve('.local/frontend-f8/performance.json');
    fs.mkdirSync(path.dirname(output), { recursive: true });
    fs.writeFileSync(output, JSON.stringify(samples, null, 2));
    console.log(JSON.stringify({ samples, output }, null, 2));
  } finally { await browser.close(); }
}
main().catch(error => { console.error(error); process.exitCode = 1; });
