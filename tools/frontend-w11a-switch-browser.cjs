/** Disposable UI transport fixture served by a loopback Vite test server. */
const assert = require('node:assert/strict');
const path = require('node:path');

const playwrightModule = process.env.PLAYWRIGHT_MODULE;
const source = process.env.W11A_SOURCE_ORIGIN;
if (!playwrightModule || !/^http:\/\/127\.0\.0\.1:\d+$/.test(source || '')) {
  throw new Error('explicit_local_test_source_and_playwright_required');
}
const { chromium } = require(path.resolve(playwrightModule));

(async () => {
  const browser = await chromium.launch({ headless: true, executablePath: process.env.W11A_CHROME_PATH });
  const errors = [];
  const blocked = [];
  const openPage = async () => {
    const page = await browser.newPage();
    page.setDefaultTimeout(10000);
    page.on('pageerror', error => errors.push(error.message));
    await page.routeWebSocket('**/*', socket => socket.close());
    await page.route('**/*', route => {
      const url = new URL(route.request().url());
      if (url.origin !== source || url.pathname.startsWith('/api/')) {
        blocked.push(route.request().url());
        return route.abort();
      }
      return route.continue();
    });
    await page.goto(source + '/tests/phase1-business-fixture.html');
    await page.evaluate(() => {
      history.replaceState({}, '', '/businesses/new');
      window.dispatchEvent(new PopStateEvent('popstate'));
    });
    await page.getByLabel('业务分析模型', { exact: true }).selectOption({ label: '隔离分析模型 · deepseek-flash' });
    await page.getByText(/此模型仅有模拟验证证据/).waitFor();
    return page;
  };
  const switchBusiness = page => page.evaluate(() => {
    history.pushState({}, '', '/businesses/new?analyst=a8840000-0000-4000-8000-000000000099');
    window.dispatchEvent(new PopStateEvent('popstate'));
  });
  try {
    const page = await openPage();
    await page.getByRole('textbox', { name: /^业务名称\s*\*?$/ }).fill('切换前的业务');
    await page.getByRole('textbox', { name: /^补充说明或确认匹配结果\s*\*?$/ }).fill('切换前的分析说明');
    await page.evaluate(() => { window.phase1BusinessFixture.holdQualification = true; });
    await page.getByRole('button', { name: '发送', exact: true }).click();
    await page.waitForFunction(() => window.phase1BusinessFixture.qualificationWaits === 1);
    await switchBusiness(page);
    await page.evaluate(() => window.phase1BusinessFixture.releaseQualification?.());
    await page.waitForFunction(() => !window.phase1BusinessFixture.releaseQualification);
    const result = await page.evaluate(() => {
      const f = window.phase1BusinessFixture;
      return { messages: f.messages, invokes: f.invokes, confirms: f.confirms, conversation: f.conversation };
    });
    assert.deepEqual(result, { messages: 0, invokes: 0, confirms: 0, conversation: undefined });
    await page.close();

    const late = await openPage();
    await late.getByRole('textbox', { name: /^业务名称\s*\*?$/ }).fill('迟到响应业务');
    await late.getByRole('textbox', { name: /^补充说明或确认匹配结果\s*\*?$/ }).fill('迟到响应说明');
    await late.evaluate(() => { window.phase1BusinessFixture.holdInvoke = true; });
    await late.getByRole('button', { name: '发送', exact: true }).click();
    try {
      await late.waitForFunction(() => window.phase1BusinessFixture.invokeWaits === 1);
    } catch (error) {
      const state = await late.evaluate(() => {
        const f = window.phase1BusinessFixture;
        return { calls: f.calls, messages: f.messages, invokes: f.invokes, alerts: [...document.querySelectorAll('[role="alert"]')].map(item => item.textContent) };
      });
      throw new Error('invoke_wait_failed: ' + JSON.stringify(state), { cause: error });
    }
    await switchBusiness(late);
    await late.evaluate(() => window.phase1BusinessFixture.releaseInvoke?.());
    await late.waitForFunction(() => !window.phase1BusinessFixture.releaseInvoke);
    await late.getByText('迟到响应说明', { exact: true }).waitFor({ state: 'detached' });
    const after = await late.evaluate(() => {
      const f = window.phase1BusinessFixture;
      return { messages: f.messages, invokes: f.invokes, confirms: f.confirms };
    });
    assert.deepEqual(after, { messages: 1, invokes: 1, confirms: 0 });
    assert.equal(await late.getByText('请补充需要登记、复核和归档的步骤。', { exact: true }).count(), 0);
    await late.close();

    const normal = await openPage();
    await normal.getByRole('textbox', { name: /^业务名称\s*\*?$/ }).fill('合成业务闭环');
    const input = normal.getByRole('textbox', { name: /^补充说明或确认匹配结果\s*\*?$/ });
    await input.fill('需要办理资料');
    await normal.getByRole('button', { name: '发送', exact: true }).click();
    await normal.getByText('请补充需要登记、复核和归档的步骤。', { exact: true }).waitFor();
    await input.fill('登记 → 复核 → 归档');
    await normal.getByRole('button', { name: '发送', exact: true }).click();
    await normal.getByRole('button', { name: '查看变更提案', exact: true }).click();
    const dialog = normal.getByRole('dialog');
    await dialog.getByText('变更后', { exact: true }).waitFor();
    assert.equal((await normal.evaluate(() => window.phase1BusinessFixture.readBusiness())).revision, 1);
    await dialog.getByRole('button', { name: '接受变更', exact: true }).click();
    await dialog.waitFor({ state: 'hidden' });
    assert.equal((await normal.evaluate(() => window.phase1BusinessFixture.readBusiness())).revision, 2);
    const normalCalls = await normal.evaluate(() => {
      const f = window.phase1BusinessFixture;
      return { messages: f.messages, invokes: f.invokes, confirms: f.confirms };
    });
    assert.deepEqual(normalCalls, { messages: 2, invokes: 2, confirms: 1 });
    await normal.close();
    assert.deepEqual(errors, []);
    assert.deepEqual(blocked, []);
    console.log('PASS: synthetic proposal confirms revision 2; switched Business blocks late qualification and ignores late invoke response without resending');
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
