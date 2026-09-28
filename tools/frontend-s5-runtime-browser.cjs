// Formal Portal / Conversation / H5 against the isolated Runtime server.
// Synthetic OIDC is test identity only. Start and Task confirmation come from the page.
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const origin = process.env.S5_RUNTIME_ORIGIN;
const configuration = process.env.S5_RUNTIME_CONFIGURATION;
const evidenceDir = path.resolve('.local/s5-browser/runtime-api');

function requireOrigin() {
  const url = new URL(origin);
  assert.equal(url.hostname, '127.0.0.1');
  assert.equal(url.username, '');
  assert.match(configuration, /^[0-9a-f-]{36}$/i);
}

async function login(page, subject, returnTo) {
  const target = new URL('/login', origin);
  target.searchParams.set('returnTo', returnTo);
  await page.goto(target.toString());
  await page.getByRole('button', { name: '使用企业单点登录', exact: true }).click();
  await page.getByRole('button', { name: 'Continue as synthetic ' + subject, exact: true }).click();
  await page.waitForURL(url => !url.pathname.includes('/login') && !url.pathname.includes('synthetic-oidc'));
}

function watchApi(page, bucket) {
  page.on('response', async response => {
    const url = response.url();
    if (!url.startsWith(origin + '/v1/')) return;
    let body;
    try { body = await response.json(); } catch (error) { body = { parseError: String(error) }; }
    bucket.push({ method: response.request().method(), path: url.slice(origin.length), status: response.status(), body });
  });
}

async function fillOffer(page, title) {
  const heading = page.getByRole('heading', { name: title, exact: true });
  await heading.waitFor();
  const card = heading.locator('xpath=ancestor::section[contains(@class,"card")][1]');
  const inputs = card.locator('input');
  const count = await inputs.count();
  for (let index = 0; index < count; index += 1) await inputs.nth(index).fill('采购申请');
  return card;
}

async function confirmOnce(page, calls) {
  const before = calls.filter(item => item.path.includes('/confirm') && item.method === 'POST').length;
  await page.getByRole('button', { name: '生成动作确认', exact: true }).click();
  await page.getByRole('button', { name: '确认执行', exact: true }).click();
  try {
    await page.getByText('当前回执已成功', { exact: true }).waitFor({ timeout: 120000 });
  } catch (error) {
    const text = await page.locator('body').innerText();
    fs.writeFileSync(path.join(evidenceDir, 'confirm-timeout.json'), JSON.stringify({
      text,
      calls: calls.filter(item => item.path.includes('/confirm') || item.path.includes('/receipt') || item.path.includes('/action-offers') || item.status >= 400).map(item => ({ method: item.method, path: item.path, status: item.status, state: item.body?.result?.state ?? null, detail: item.body?.detail ?? item.body?.title ?? null })),
    }, null, 2));
    await page.screenshot({ path: path.join(evidenceDir, 'confirm-timeout.png'), fullPage: true });
    throw error;
  }
  await page.getByRole('button', { name: '确认执行', exact: true }).isDisabled();
  const confirms = calls.filter(item => item.path.includes('/confirm') && item.method === 'POST');
  assert.equal(confirms.length, before + 1);
  assert.equal(await page.getByRole('button', { name: '确认执行', exact: true }).isDisabled(), true);
}

async function main() {
  requireOrigin();
  fs.mkdirSync(evidenceDir, { recursive: true });
  const browser = await chromium.launch({ channel: 'msedge', headless: true });
  const result = { head: process.env.S5_HEAD || '', origin, configuration, desktop: {}, h5: {} };
  try {
    const starter = await browser.newContext({ viewport: { width: 1448, height: 1086 }, reducedMotion: 'reduce' });
    const starterPage = await starter.newPage();
    starterPage.setDefaultTimeout(60000);
    const starterCalls = [];
    watchApi(starterPage, starterCalls);
    await starterPage.addInitScript(() => {
      window.__labels = [];
      const remember = () => {
        for (const node of document.querySelectorAll('.alert strong')) {
          const text = (node.textContent || '').trim();
          if (text && window.__labels.at(-1) !== text) window.__labels.push(text);
        }
      };
      const start = () => {
        remember();
        new MutationObserver(remember).observe(document.documentElement, { childList: true, subtree: true, characterData: true });
        window.setInterval(remember, 50);
      };
      if (document.documentElement) start();
      else document.addEventListener('DOMContentLoaded', start);
    });
    await login(starterPage, 'admin', '/portal?configuration=' + configuration);
    const openedResponse = starterPage.waitForResponse(response => response.url().includes('/v1/conversations') && response.request().method() === 'POST');
    await starterPage.getByRole('button', { name: '进入对话', exact: true }).click();
    const createdResponse = await openedResponse;
    await starterPage.waitForURL(url => url.pathname.startsWith('/conversation/') && url.searchParams.has('conversation'));
    const opened = { status: createdResponse.status(), body: await createdResponse.json() };
    if (opened?.body?.mode !== 'runtime') {
      fs.writeFileSync(path.join(evidenceDir, 'starter-calls.json'), JSON.stringify(starterCalls.map(item => ({ method: item.method, path: item.path, status: item.status, mode: item.body?.mode ?? null, detail: item.body?.detail ?? null })), null, 2));
    }
    assert.equal(opened.body?.mode, 'runtime', JSON.stringify({ status: opened.status, url: starterPage.url(), body: opened.body }));
    assert.equal(starterCalls.some(item => item.path.includes('agent-test-conversations')), false);
    await starterPage.getByRole('textbox', { name: '消息', exact: true }).fill('start-process');
    await starterPage.getByRole('button', { name: '发送', exact: true }).click();
    await fillOffer(starterPage, '发起前核对');
    await confirmOnce(starterPage, starterCalls);
    const starterLabels = await starterPage.evaluate(() => window.__labels);
    const starterLive = await starterPage.locator('.alert strong').allTextContents();
    const starterReceipts = starterCalls.filter(item => item.path.includes('/receipt') && item.body?.result?.state).map(item => item.body.result.state);
    assert.ok(starterReceipts.includes('succeeded'));
    assert.equal(starterLabels.includes('当前回执已成功') || starterLive.includes('当前回执已成功'), true, JSON.stringify({ starterLabels, starterLive, starterReceipts }));
    if (starterReceipts.includes('pending')) assert.ok(starterLabels.indexOf('当前回执尚未成功：pending') >= 0);
    assert.equal(starterLabels.includes('当前回执已成功') && starterReceipts.every(state => state === 'pending'), false);
    await starterPage.screenshot({ path: path.join(evidenceDir, 'desktop-start-succeeded.png') });
    result.desktop.start = { conversation: starterPage.url(), receipts: starterReceipts, labels: starterLabels };

    const reviewer = await browser.newContext({ viewport: { width: 1448, height: 1086 }, reducedMotion: 'reduce' });
    const reviewerPage = await reviewer.newPage();
    reviewerPage.setDefaultTimeout(60000);
    const reviewerCalls = [];
    watchApi(reviewerPage, reviewerCalls);
    await login(reviewerPage, 'reader', '/portal?configuration=' + configuration);
    await reviewerPage.getByRole('button', { name: '进入对话', exact: true }).click();
    await reviewerPage.waitForURL(url => url.pathname.startsWith('/conversation/'));
    assert.notEqual(new URL(reviewerPage.url()).searchParams.get('conversation'), new URL(starterPage.url()).searchParams.get('conversation'));
    await reviewerPage.getByRole('textbox', { name: '消息', exact: true }).fill('complete-review');
    await reviewerPage.getByRole('button', { name: '发送', exact: true }).click();
    const taskCard = await fillOffer(reviewerPage, '任务前核对');
    const taskText = await taskCard.getByText(/Human Task /).textContent();
    const taskId = taskText.match(/[0-9a-f-]{36}/i)[0];
    await reviewerPage.getByRole('link', { name: '打开 My Work', exact: true }).click();
    await reviewerPage.getByRole('button', { name: new RegExp(taskId.slice(0, 8)) }).waitFor();
    await reviewerPage.screenshot({ path: path.join(evidenceDir, 'desktop-my-work.png') });
    await reviewerPage.getByRole('link', { name: 'Agent 首页' }).click();
    await reviewerPage.getByRole('link', { name: '办理', exact: true }).click();
    await reviewerPage.getByRole('textbox', { name: '消息', exact: true }).fill('complete-review');
    await reviewerPage.getByRole('button', { name: '发送', exact: true }).click();
    const again = await fillOffer(reviewerPage, '任务前核对');
    assert.match(await again.getByText(/Human Task /).textContent(), new RegExp(taskId));
    await confirmOnce(reviewerPage, reviewerCalls);
    await reviewerPage.getByRole('button', { name: '查看 Timeline', exact: true }).click();
    await reviewerPage.getByText(/[1-9]\d* 条事件/).waitFor();
    await reviewerPage.screenshot({ path: path.join(evidenceDir, 'desktop-task-timeline.png') });
    const taskReceipts = reviewerCalls.filter(item => item.path.includes('/receipt') && item.body?.result?.state).map(item => item.body.result.state);
    assert.ok(taskReceipts.includes('succeeded'));
    assert.equal(reviewerCalls.some(item => item.path.includes('/human-tasks/') && item.path.endsWith('/actions')), false);
    result.desktop.task = { taskId, receipts: taskReceipts, myWork: true, timeline: true };

    const mobile = await browser.newContext({ viewport: { width: 390, height: 844 }, reducedMotion: 'reduce', isMobile: true });
    const h5 = await mobile.newPage();
    h5.setDefaultTimeout(60000);
    const h5Calls = [];
    watchApi(h5, h5Calls);
    await login(h5, 'admin', '/h5?configuration=' + configuration);
    const h5Opened = h5.waitForResponse(response => response.url().includes('/v1/conversations') && response.request().method() === 'POST');
    await h5.getByRole('button', { name: '进入对话', exact: true }).click();
    const h5Created = await h5Opened;
    await h5.waitForURL(url => url.pathname === '/h5' && url.searchParams.has('conversation'));
    const h5Open = await h5Created.json();
    assert.equal(h5Open.channel, 'h5');
    assert.equal(h5Open.mode, 'runtime');
    await h5.getByRole('textbox', { name: '消息', exact: true }).fill('start-process');
    await h5.getByRole('button', { name: '发送', exact: true }).click();
    await fillOffer(h5, '发起前核对');
    assert.equal(await h5.getByRole('button', { name: '确认执行', exact: true }).isDisabled(), true);
    assert.equal(h5Calls.some(item => item.path.includes('/confirm')), false);
    await h5.screenshot({ path: path.join(evidenceDir, 'h5-start-offer.png') });
    result.h5 = { url: h5.url(), channel: 'h5', offer: true, confirmed: false };
    fs.writeFileSync(path.join(evidenceDir, 'result.json'), JSON.stringify(result, null, 2));
  } finally {
    await browser.close();
  }
}

main().catch(error => {
  console.error(error);
  process.exit(1);
});
