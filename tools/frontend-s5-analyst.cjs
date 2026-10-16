// Public browser interaction only; installed tool runtime, no package/browser installation.
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

async function main() {
  const origin = process.env.S5_PREVIEW_ORIGIN || 'http://127.0.0.1:5173';
  const url = new URL(origin);
  assert(['127.0.0.1', 'localhost'].includes(url.hostname) && !url.username && !url.password);
  const browser = await chromium.launch({ channel: 'msedge', headless: true });
  const context = await browser.newContext({ viewport: { width: 1448, height: 1086 }, reducedMotion: 'reduce' });
  const page = await context.newPage();
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  page.setDefaultTimeout(10000);
  try {
    await page.goto(origin + '/businesses/new');
    await page.getByRole('textbox', { name: '业务名称', exact: true }).fill('临时样品交接');
    const message = '希望建立样品交接业务，请先帮我明确参与者与需要记录的资料。';
    await page.getByRole('textbox', { name: '补充说明或确认匹配结果', exact: true }).fill(message);
    await page.getByRole('button', { name: '发送', exact: true }).click();
    await page.waitForURL(value => value.searchParams.has('analyst'));
    const retained = page.url();
    await page.getByText(message, { exact: true }).waitFor();
    await page.getByText('请补充流程中的参与者、主要步骤与最终结果。', { exact: true }).waitFor();
    await page.reload();
    await page.getByText(message, { exact: true }).waitFor();
    await page.getByText('请补充流程中的参与者、主要步骤与最终结果。', { exact: true }).waitFor();
    assert.equal(page.url(), retained);
    assert.equal(await page.locator('.business-interview-page .formal-three > .card').count(), 3);
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false);
    assert.deepEqual(errors, []);
    const folder = path.resolve('.local/s5-browser/analyst');
    fs.mkdirSync(folder, { recursive: true });
    await page.screenshot({ path: path.join(folder, 'B02-retained-questions.png') });
    console.log('PASS: visible Analyst questions and same conversation survive reload; formal three columns retained');
    await page.getByRole('textbox', { name: '补充说明或确认匹配结果', exact: true }).fill('登记样品信息 → 核对交接记录');
    await page.getByRole('button', { name: '发送', exact: true }).click();
    await page.getByRole('button', { name: '查看变更提案', exact: true }).click();
    const proposal = page.getByRole('dialog', { name: '业务变更提案', exact: true });
    await proposal.getByRole('heading', { name: '变更后', exact: true }).waitFor();
    assert((await proposal.innerText()).includes('登记样品信息 → 核对交接记录'));
    const blueprint = page.locator('.business-interview-page .formal-three > .card').nth(1);
    assert(!(await blueprint.innerText()).includes('登记样品信息'));
    await page.screenshot({ path: path.join(folder, 'B05-pending-proposal.png') });
    await proposal.getByRole('button', { name: '关闭', exact: true }).click();
    await page.reload();
    await page.getByRole('button', { name: '查看变更提案', exact: true }).click();
    assert(!(await blueprint.innerText()).includes('登记样品信息'));
    await proposal.getByRole('button', { name: '接受变更', exact: true }).click();
    await proposal.waitFor({ state: 'hidden' });
    await blueprint.getByText('登记样品信息', { exact: true }).waitFor();
    await blueprint.getByText('核对交接记录', { exact: true }).waitFor();
    await page.reload();
    await blueprint.getByText('登记样品信息', { exact: true }).waitFor();
    assert.equal(page.url(), retained);
    assert.deepEqual(errors, []);
    await page.screenshot({ path: path.join(folder, 'B02-confirmed-proposal.png') });
    console.log('PASS: pending proposal survives reload without Draft mutation; explicit Human accept updates retained Blueprint');
    for (const node of ['登记样品信息', '核对交接记录']) {
      await page.locator('.business-role-matches .formal-choice').filter({ hasText: node }).getByRole('button', { name: '指定已有角色', exact: true }).click();
      const roles = page.getByRole('dialog', { name: '确认业务角色映射', exact: true });
      await roles.getByRole('radio').first().check();
      await roles.getByRole('button', { name: '确认角色映射', exact: true }).click();
      await roles.waitFor({ state: 'hidden' });
    }
    await blueprint.getByText('测试就绪', { exact: true }).waitFor();
    assert.equal(await blueprint.getByText('生产就绪', { exact: true }).count(), 0);
    await page.reload();
    await blueprint.getByText('测试就绪', { exact: true }).waitFor();
    await page.screenshot({ path: path.join(folder, 'B02-bound-readiness.png') });
    assert.deepEqual(errors, []);
    console.log('PASS: explicit role references persist and readiness refreshes; no inferred Production availability');
    await page.getByRole('button', { name: '打开业务设计器', exact: true }).click();
    await page.getByRole('button', { name: '登记样品信息', exact: true }).click();
    await page.getByRole('button', { name: '编辑字段与预览表单', exact: true }).click();
    const field = page.getByRole('dialog', { name: '编辑业务字段', exact: true });
    await field.waitFor();
    assert.deepEqual(await field.getByLabel('类型', { exact: false }).locator('option').allTextContents(), ['文本', '整数', '小数', '布尔值', '日期', '日期时间', '选项', '文件']);
    assert.deepEqual(await field.getByLabel('类型', { exact: false }).locator('option').evaluateAll(options => options.map(option => option.value)), ['string', 'integer', 'decimal', 'boolean', 'date', 'datetime', 'choice', 'file']);
    await field.getByRole('textbox', { name: '字段名称', exact: false }).fill('样品说明');
    await field.getByRole('textbox', { name: '格式与错误提示', exact: true }).fill('{"max_length":200}');
    await page.screenshot({ path: path.join(folder, 'B11-typed-field.png') });
    await field.getByRole('button', { name: '保存字段配置', exact: true }).click();
    await field.waitFor({ state: 'hidden' });
    await page.getByRole('textbox', { name: '样品说明', exact: false }).waitFor();
    await page.goto(retained);
    await blueprint.getByText('测试就绪', { exact: true }).waitFor();
    assert.equal(await page.getByText('请先处理已有未同步的设计器改动', { exact: false }).count(), 0);
    assert.deepEqual(errors, []);
    console.log('PASS: formal Designer edits preserve the shared Analyst Draft and typed field contract');
  } finally {
    await context.close();
    await browser.close();
  }
}
main().catch(error => { console.error(error); process.exitCode = 1; });
