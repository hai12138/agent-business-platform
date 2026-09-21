// Browser-visible interaction checks. Uses an existing Playwright runtime, no installation.
const assert = require('node:assert/strict');
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
async function main() {
  const browser = await chromium.launch({ channel: 'msedge', headless: true });
  try {
    const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
    page.setDefaultTimeout(5000);
    await page.goto('http://127.0.0.1:5173/design-system');
    const trigger = page.getByRole('button', { name: '打开弹窗', exact: true });
    const dialog = page.getByRole('dialog', { name: '确认操作' });
    await trigger.click();
    const duration = await dialog.evaluate(el => parseFloat(getComputedStyle(el).animationDuration) * 1000);
    assert.ok(duration > 0 && duration <= 240, 'Dialog enters with a short, visible animation');
    await page.waitForTimeout(260);
    await page.keyboard.press('Escape');
    assert.equal(await dialog.count(), 1, 'Dialog stays modal while its exit runs');
    await dialog.waitFor({ state: 'hidden' });
    assert.equal(await trigger.evaluate(el => el === document.activeElement), true, 'Focus returns to opener');
    console.log('PASS: dialog enter / exit / Escape / focus restoration');
    const menuTrigger = page.getByRole('button', { name: '工作空间' });
    await menuTrigger.focus();
    await page.keyboard.press('ArrowDown');
    const firstItem = page.getByRole('menuitem', { name: 'Agent Portal', exact: true });
    assert.equal(await firstItem.count(), 1, 'ArrowDown opens the menu');
    assert.equal(await firstItem.evaluate(el => el === document.activeElement), true, 'First menu item receives focus');
    await page.keyboard.press('End');
    assert.equal(await page.getByRole('menuitem', { name: '退出会话' }).evaluate(el => el === document.activeElement), true);
    await page.keyboard.press('Escape');
    await page.getByRole('menu').waitFor({ state: 'hidden' });
    assert.equal(await menuTrigger.evaluate(el => el === document.activeElement), true, 'Menu Escape returns focus');
    console.log('PASS: menu keyboard / exit / focus restoration');
    const controlsTab = page.getByRole('tab', { name: '基础控件' });
    await controlsTab.focus();
    await page.keyboard.press('End');
    assert.equal(await page.getByRole('tab', { name: '反馈状态' }).getAttribute('aria-selected'), 'true', 'End selects last enabled tab');
    await page.keyboard.press('Home');
    assert.equal(await controlsTab.getAttribute('aria-selected'), 'true', 'Home selects first enabled tab');
    console.log('PASS: tabs keyboard selection');
    await page.getByText('提示', { exact: true }).hover();
    const tooltip = page.getByRole('tooltip', { name: '操作说明' });
    await tooltip.waitFor({ state: 'visible' });
    await page.getByText('提示', { exact: true }).locator('..').focus();
    await page.keyboard.press('Escape');
    await tooltip.waitFor({ state: 'hidden', timeout: 1500 });
    console.log('PASS: tooltip Escape dismissal');
    for (const reducedMotion of ['no-preference', 'reduce']) {
      await page.emulateMedia({ reducedMotion });
      await page.getByRole('button', { name: '打开抽屉', exact: true }).click();
      const drawer = page.getByRole('dialog', { name: '详情', exact: true });
      if (reducedMotion === 'reduce') {
        assert.equal(await drawer.evaluate(el => getComputedStyle(el).animationName), 'none', 'Reduced motion disables decoration');
      }
      await page.keyboard.press('Tab');
      // Native dialogs may yield focus to browser chrome (activeElement=body), never background controls.
      assert.equal(await drawer.evaluate(el => document.activeElement === document.body || el.contains(document.activeElement)), true, 'Tab cannot reach background controls');
      await page.keyboard.press('Tab');
      assert.equal(await drawer.evaluate(el => el.contains(document.activeElement)), true, 'Next Tab cycles into the native dialog');
      await page.keyboard.press('Escape');
      await drawer.waitFor({ state: 'hidden' });
      assert.equal(await page.getByRole('button', { name: '打开抽屉', exact: true }).evaluate(el => el === document.activeElement), true);
      await trigger.click();
      await page.keyboard.press('Escape');
      await dialog.waitFor({ state: 'hidden' });
      await menuTrigger.click();
      await page.keyboard.press('Escape');
      await page.getByRole('menu').waitFor({ state: 'hidden' });
    }
    console.log('PASS: normal + reduced motion modal / drawer / menu / focus trap');
    await page.goto('http://127.0.0.1:5173/businesses/biz1/designer');
    const diagram = page.locator('.bpmn-editor .viewport');
    await diagram.waitFor();
    const beforeZoom = await diagram.getAttribute('transform');
    await page.getByRole('button', { name: '放大流程图', exact: true }).click();
    assert.notEqual(await diagram.getAttribute('transform'), beforeZoom, 'View zoom visibly changes the canvas');
    await page.getByRole('button', { name: '适应画布', exact: true }).click();
    assert.equal(await page.locator('.bjs-powered-by').isVisible(), true, 'Required BPMN attribution remains visible');
    assert.equal(await page.locator('.bpmn-editor [data-element-id="start_label"] tspan').count(), 1, 'Start label renders on one line, outside its connector');
    console.log('PASS: BPMN view controls / required attribution');
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto('http://127.0.0.1:5173/conversation/agent1');
    const send = page.getByRole('button', { name: '发送', exact: true });
    const sendBox = await send.boundingBox();
    assert.ok(sendBox.height >= 44, 'H5 send action has a 44px touch target');
    assert.ok(sendBox.y + sendBox.height <= 844, 'H5 composer is visible in the initial viewport');
    console.log('PASS: H5 touch target / visible composer');
  } finally { await browser.close(); }
}
main().catch(error => { console.error(error); process.exitCode = 1; });
