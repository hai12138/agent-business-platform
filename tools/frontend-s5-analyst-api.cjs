// Formal frontend against the isolated Analyst API. Synthetic OIDC is test identity only.
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

async function login(page, origin, returnTo) {
  const target = new URL('/login', origin);
  if (returnTo) target.searchParams.set('returnTo', returnTo);
  await page.goto(target.toString());
  await page.getByRole('button', { name: '使用企业单点登录', exact: true }).click();
  await page.getByRole('button', { name: 'Continue as synthetic reader', exact: true }).click();
  await page.waitForURL(url => !url.pathname.includes('/login') && !url.pathname.includes('synthetic-oidc'));
}

async function send(page, text) {
  const proposal = page.getByRole('button', { name: '查看变更提案', exact: true });
  await page.getByRole('textbox', { name: '补充说明或确认匹配结果', exact: true }).fill(text);
  await page.getByRole('button', { name: '发送', exact: true }).click();
  await page.getByText(text, { exact: true }).waitFor();
  return proposal;
}

async function waitEnabled(page, name) {
  await page.waitForFunction(label => {
    const found = [...document.querySelectorAll('button')].find(item => item.textContent?.trim() === label);
    return found instanceof HTMLButtonElement && !found.disabled;
  }, name);
}

async function openFreshProposal(page, text) {
  const proposal = await send(page, text);
  await proposal.waitFor({ state: 'hidden' });
  await proposal.waitFor({ state: 'visible' });
  await proposal.click();
}

async function main() {
  const origin = process.env.S5_ANALYST_ORIGIN || 'http://127.0.0.1:18083';
  const url = new URL(origin);
  assert.equal(url.hostname, '127.0.0.1');
  assert.equal(url.username, '');
  const browser = await chromium.launch({ channel: 'msedge', headless: true });
  const context = await browser.newContext({ viewport: { width: 1448, height: 1086 }, reducedMotion: 'reduce' });
  const page = await context.newPage();
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  page.setDefaultTimeout(30000);
  const evidence = path.resolve('.local/s5-browser/analyst-api');
  fs.mkdirSync(evidence, { recursive: true });
  try {
    await login(page, origin);
    await page.locator('a[href="/businesses"]').first().click();
    await page.getByRole('button', { name: '创建业务', exact: true }).click();
    await page.getByRole('textbox', { name: '业务名称', exact: true }).fill('采购申请');
    const question = '请先提问';
    await send(page, question);
    await page.waitForURL(value => value.searchParams.has('analyst'));
    const analystUrl = page.url();
    const conversationId = new URL(analystUrl).searchParams.get('analyst');
    await page.getByText('请说明申请必须包含哪些信息？', { exact: true }).waitFor();
    await page.screenshot({ path: path.join(evidence, 'questions.png') });

    await openFreshProposal(page, '请给出提案');
    await page.getByRole('heading', { name: '当前定义' }).waitFor();
    await page.getByRole('heading', { name: '变更后' }).waitFor();
    await page.getByText('仅更新当前 Active Draft', { exact: false }).waitFor();
    await page.screenshot({ path: path.join(evidence, 'diff.png') });
    await page.getByRole('button', { name: '拒绝', exact: true }).click();
    await page.getByRole('dialog', { name: '业务变更提案' }).waitFor({ state: 'hidden' });

    const revision = '请给出修订提案';
    await openFreshProposal(page, revision);
    assert.equal(page.url(), analystUrl);
    await page.getByRole('dialog', { name: '业务变更提案' }).getByText(revision, { exact: true }).waitFor();
    await page.getByRole('button', { name: '接受变更', exact: true }).click();
    await page.getByRole('dialog', { name: '业务变更提案' }).waitFor({ state: 'hidden' });
    await page.locator('.page-header').getByRole('button', { name: '打开业务设计器', exact: true }).click();
    await page.waitForURL(value => /\/businesses\/[^/]+\/designer$/.test(value.pathname));
    const businessId = page.url().split('/businesses/')[1].split('/')[0];
    const freeze = page.getByRole('button', { name: '冻结用于测试', exact: true });
    assert.equal(await freeze.isDisabled(), true);
    await page.getByRole('button', { name: 'Review', exact: true }).click();
    const shownRole = page.locator('h3', { hasText: '引用角色' }).locator('xpath=following-sibling::p[1]');
    await shownRole.getByText('Needs Confirmation', { exact: true }).waitFor();
    await page.getByRole('button', { name: '指定其他已有角色', exact: true }).click();
    const roleDialog = page.getByRole('dialog', { name: '指定已有业务角色' });
    const roleChoice = roleDialog.getByRole('radio', { name: /Existing reviewer/ });
    await roleChoice.waitFor();
    await roleChoice.click();
    await page.getByRole('button', { name: '确认角色引用', exact: true }).click();
    await roleDialog.waitFor({ state: 'hidden' });
    await shownRole.getByText('Existing reviewer', { exact: true }).waitFor();
    await waitEnabled(page, '冻结用于测试');
    await page.getByRole('button', { name: '查看业务实体与字段', exact: true }).click();
    await page.getByRole('textbox', { name: '字段名称', exact: true }).fill('Reference note');
    await page.getByRole('button', { name: '保存字段配置', exact: true }).click();
    await page.getByRole('dialog', { name: '编辑业务字段' }).waitFor({ state: 'hidden' });
    await page.getByRole('radio', { name: '外部系统 API', exact: true }).click();
    await page.getByRole('button', { name: '保存节点配置', exact: true }).click();
    await page.getByRole('button', { name: 'Review', exact: true }).click();
    await page.getByRole('radio', { name: '平台内执行', exact: true }).click();
    await page.getByRole('button', { name: '保存节点配置', exact: true }).click();
    await waitEnabled(page, '冻结用于测试');
    await freeze.click();
    await page.getByRole('link', { name: '版本', exact: true }).click();
    await page.getByText('Frozen', { exact: true }).waitFor();
    await page.getByRole('button', { name: '查看固定快照', exact: true }).waitFor();
    await page.screenshot({ path: path.join(evidence, 'frozen.png') });
    const versionsPath = new URL(page.url()).pathname;

    await page.reload();
    await login(page, origin, versionsPath);
    await page.getByText('Frozen', { exact: true }).waitFor();
    assert.equal(new URL(page.url()).pathname, versionsPath);

    await page.goto(analystUrl);
    await login(page, origin, new URL(analystUrl).pathname + new URL(analystUrl).search);
    const userMessage = text => page.locator('.formal-chat-bubble.user', { hasText: text });
    await userMessage(question).waitFor();
    await userMessage(revision).waitFor();
    await page.getByText('请说明申请必须包含哪些信息？', { exact: true }).waitFor();
    assert.equal(new URL(page.url()).searchParams.get('analyst'), conversationId);
    assert.deepEqual(errors, []);
    const report = { origin, conversationId, businessId, analystUrl, versionsPath, dataMode: 'api', identity: 'synthetic-oidc reader', model: 'test_adapter NOT_VALIDATED' };
    fs.writeFileSync(path.join(evidence, 'result.json'), JSON.stringify(report, null, 2));
    console.log('PASS analyst browser ' + JSON.stringify(report));
  } finally {
    await browser.close();
  }
}

main().catch(error => {
  console.error(error);
  process.exit(1);
});
