/** Isolated component copy/screenshots only; never opens the installed API/Web or Key editor. */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { createHash } = require('node:crypto');
const { execFileSync } = require('node:child_process');
const { pathToFileURL } = require('node:url');
const root = path.resolve(__dirname, '..'), web = path.join(root, 'apps/web');
const port = Number(process.env.W19_BROWSER_PORT);
assert(Number.isInteger(port) && port > 1024 && ![5173, 8000, 55432, 19443, 19444, 19445].includes(port));
assert(process.env.PLAYWRIGHT_MODULE && process.env.W19_CHROME_PATH);
const { chromium } = require(process.env.PLAYWRIGHT_MODULE);
const origin = `http://127.0.0.1:${port}`, evidence = path.join(root, '.local/w19-copy-20261012/browser');
const manifest = JSON.parse(fs.readFileSync(path.join(root, '.local/w04b-readonly-evidence/candidate-manifest.json'), 'utf8'));
function protect() {
  for (const file of manifest.files) assert.equal(createHash('sha256').update(fs.readFileSync(path.join(root, file.path))).digest('hex'), file.sha256, file.path);
}
protect(); fs.mkdirSync(evidence, { recursive: true });
let vite, browser;
const checks = [], outside = [], api = [], errors = [];
async function main() {
  const { createServer } = await import(pathToFileURL(path.join(web, 'node_modules/vite/dist/node/index.js')).href);
  const react = (await import(pathToFileURL(path.join(web, 'node_modules/@vitejs/plugin-react/dist/index.js')).href)).default;
  vite = await createServer({ root: web, configFile: false, envDir: false, envPrefix: 'UNUSED_', cacheDir: path.join(evidence, 'vite-cache'), plugins: [react()], define: { 'import.meta.env.VITE_DATA_MODE': JSON.stringify('mock') }, server: { host: '127.0.0.1', port, strictPort: true, hmr: false } });
  await vite.listen();
  browser = await chromium.launch({ headless: true, executablePath: process.env.W19_CHROME_PATH });
  const context = await browser.newContext({ viewport: { width: 1448, height: 1086 }, reducedMotion: 'reduce', serviceWorkers: 'block' });
  await context.route('**/*', route => {
    const url = new URL(route.request().url());
    if (url.origin !== origin) { outside.push(url.origin); return route.abort(); }
    if (url.pathname.startsWith('/api/')) { api.push(url.pathname); return route.abort(); }
    return route.continue();
  });
  const page = await context.newPage();
  page.on('pageerror', error => errors.push(error.message));
  for (const view of ['dashboard', 'denied', 'error', 'search', 'releases', 'runtime/traces', 'security/audit', 'resources/dependencies', 'settings/policy', 'testing/regression']) {
    await page.goto(origin + '/tests/w19-copy-fixture.html?view=' + encodeURIComponent(view));
    const product = page.locator('[data-w19-product]');
    await product.getByRole('heading', { name: view === 'dashboard' || view === 'denied' || view === 'error' ? '工作台' : /全局搜索|发布与运行|执行链与异常|审计记录|资产与依赖|策略与授权|调试与测试/, exact: true }).first().waitFor();
    const text = await product.innerText();
    assert(!/API Contract|Mock|Hybrid|授权读取窗口|待接入与验收|不作推断|未取得发布统计/.test(text), view);
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false, view + ': horizontal overflow');
    if (view === 'dashboard') {
      assert.deepEqual(await product.locator('.metrics .metric-value').allTextContents(), ['1', '—', '0', '—', '—']);
      assert(text.includes('本页数量不是全部记录的总数') && text.includes('更多记录请进入对应列表查看'));
      assert(text.includes('整体健康状态：暂无法获取') && text.includes('确认需求后仍须核验知识是否满足'));
      assert(!/良好|Production Ready|Test Ready/.test(text));
    } else if (view === 'denied') {
      assert(text.includes('读取权限（403）') && !text.includes('本页暂无可见业务'));
      assert.equal((await product.locator('.metrics .metric-value').allTextContents())[0], '—');
      assert(text.includes('测试环境工作流部署：0'));
    } else if (view === 'error') {
      assert(text.includes('暂无法加载此区域的数据，请重试') && text.includes('读取权限（403）'));
      assert(!text.includes('活动业务实例：0') && !text.includes('测试环境工作流部署：0'));
    } else {
      assert(text.includes('尚未开放') && text.includes('下方相关页面'));
      assert.equal(await product.getByRole('button').count(), 0);
      assert.equal(await product.getByRole('textbox').count(), 0);
      assert(!/共 0|PASS|FAIL/.test(text));
      if (view === 'search') assert(text.includes('搜索词：资料复核'));
    }
    await page.screenshot({ path: path.join(evidence, view.replaceAll('/', '-') + '.png'), fullPage: true });
    checks.push(view);
    if (view === 'dashboard') {
      const title = product.getByRole('heading', { name: '本页业务暂无此类需求', exact: true });
      await title.scrollIntoViewIfNeeded();
      const inside = await title.evaluate(element => {
        const title = element.getBoundingClientRect(), card = element.closest('.card').getBoundingClientRect();
        return title.top >= card.top && title.bottom <= card.bottom;
      });
      assert(inside, 'existing scrollable empty card must expose its title');
      await page.screenshot({ path: path.join(evidence, 'dashboard-data-empty-scrolled.png'), fullPage: true });
      checks.push('dashboard-empty-card-scroll');
    }
  }
  assert.deepEqual(outside, []); assert.deepEqual(api, []); assert.deepEqual(errors, []);
  protect();
  fs.writeFileSync(path.join(evidence, 'report.json'), JSON.stringify({ base_head: execFileSync('git', ['rev-parse', 'HEAD'], { cwd: root, encoding: 'utf8' }).trim(), browser: browser.version(), checks, outside, api, errors, protected31_unchanged: true, evidence: 'synthetic isolated component states; no real identity/API/backend or full Figma/Human acceptance' }, null, 2));
  console.log(JSON.stringify({ checks: checks.length, outside: outside.length, api: api.length, errors: errors.length }));
}
main().catch(error => { console.error(error); process.exitCode = 1; }).finally(async () => { await browser?.close(); await vite?.close(); });
