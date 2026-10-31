// Synthetic model editor only. All /api/v1 requests are intercepted in the fixture.
const assert=require('node:assert/strict');
const {spawn}=require('node:child_process');
const path=require('node:path');
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const root=path.resolve(__dirname,'..');
const port=Number(process.env.MODEL_FORM_BROWSER_PORT);
assert(Number.isInteger(port)&&port>1024&&![19443,19444,19445,19446,55433,55434,55435].includes(port));
const local=`http://localhost:${port}`;
const virtual='https://fixture.example';
const server=spawn(process.execPath,['node_modules/vite/bin/vite.js','--config','tests/s6-model-metadata-vite.config.ts','--host','localhost','--port',String(port),'--strictPort'],{cwd:path.join(root,'apps/web'),env:{...process.env,VITE_DATA_MODE:'mock'},stdio:'ignore'});
const delay=ms=>new Promise(resolve=>setTimeout(resolve,ms));
(async()=>{
  let browser;
  try{
    let ready=false;
    for(let i=0;i<40;i++){try{ready=(await fetch(local+'/tests/model-form-fixture.html')).ok;}catch{}if(ready)break;await delay(250);}
    assert(ready,'synthetic fixture server unavailable');
    browser=await chromium.launch({executablePath:process.env.CHROME_EXECUTABLE,headless:true});
    const page=await browser.newPage();page.setDefaultTimeout(10000);
    const errors=[];page.on('pageerror',error=>errors.push(error.message));
    await page.route(virtual+'/**',async route=>{
      const response=await fetch(route.request().url().replace(virtual,local));
      await route.fulfill({status:response.status,headers:{'content-type':response.headers.get('content-type')||'application/octet-stream'},body:Buffer.from(await response.arrayBuffer())});
    });
    await page.goto(virtual+'/tests/model-form-fixture.html');
    assert.deepEqual(await page.evaluate(()=>[location.protocol,isSecureContext]),['https:',true]);
    await page.getByRole('button',{name:'新增模型'}).click();
    await page.locator('input[type=password]').fill('SYNTHETIC_KEY_ALPHA');
    await page.getByRole('button',{name:'测试连接'}).click();
    await page.getByText(/费用上限/).waitFor();
    assert.equal(await page.getByLabel('已保存密钥的只读显示').textContent(),'SYNTHETIC_KEY_ALPHA');
    assert.equal(await page.locator('input[type=password]').inputValue(),'');
    assert.equal(await page.evaluate(()=>window.modelFormFixture.confirms),0);
    await page.getByRole('button',{name:'测试连接'}).evaluate(button=>{button.click();button.click();});
    await page.getByText(/模拟测试通过/).waitFor();
    assert.equal(await page.evaluate(()=>window.modelFormFixture.confirms),1);
    assert.equal(await page.getByRole('button',{name:'读取测试结果'}).count(),0);
    await page.locator('input[type=password]').fill('SYNTHETIC_KEY_BETA');
    assert.equal(await page.getByText(/模拟测试通过/).count(),0);
    assert.equal(await page.getByLabel('已保存密钥的只读显示').count(),0);
    await page.getByRole('button',{name:'测试连接'}).click();
    await page.getByText(/修订 2/).waitFor();
    await page.getByText(/费用上限/).waitFor();
    assert.equal(await page.getByLabel('已保存密钥的只读显示').textContent(),'SYNTHETIC_KEY_BETA');
    assert.equal(await page.locator('input[type=password]').inputValue(),'');
    assert.equal(await page.evaluate(()=>window.modelFormFixture.confirms),1);
    await page.evaluate(()=>{window.modelFormFixture.mode='unknown';});
    await page.getByRole('button',{name:'测试连接'}).evaluate(button=>{button.click();button.click();});
    await page.getByText('结果未知；不会自动重试。').first().waitFor();
    assert.equal(await page.evaluate(()=>window.modelFormFixture.confirms),2);
    await delay(1500);
    assert.equal(await page.evaluate(()=>window.modelFormFixture.confirms),2);
    await page.getByRole('button',{name:'取消'}).click();
    await page.getByRole('dialog').waitFor({state:'hidden'});
    assert.equal(await page.getByLabel('已保存密钥的只读显示').isVisible(),false);
    await page.getByRole('button',{name:'编辑配置'}).click();
    await page.getByLabel('已保存密钥的只读显示').waitFor();
    assert.equal(await page.getByLabel('已保存密钥的只读显示').textContent(),'SYNTHETIC_KEY_BETA');
    assert.equal(await page.locator('input[type=password]').inputValue(),'');
    assert.equal(await page.evaluate(()=>window.modelFormFixture.revealReads),3);
    await page.getByRole('button',{name:'取消'}).click();
    await page.getByRole('dialog').waitFor({state:'hidden'});
    await page.evaluate(()=>{window.modelFormFixture.statusDelayMs=400;});
    await page.getByRole('button',{name:'编辑配置'}).click();
    await page.getByRole('region',{name:'已保存的 API 密钥'}).getByText('正在核对并读取已保存密钥…').waitFor();
    assert.equal(await page.getByLabel('已保存密钥的只读显示').count(),0);
    await page.getByLabel('已保存密钥的只读显示').waitFor();
    assert.equal(await page.getByLabel('已保存密钥的只读显示').textContent(),'SYNTHETIC_KEY_BETA');
    await page.getByRole('button',{name:'取消'}).click();
    await page.getByRole('dialog').waitFor({state:'hidden'});
    await page.evaluate(()=>{window.modelFormFixture.statusDelayMs=0;});
    for(const [mode,message] of [
      ['rejected','已保存密钥状态读取失败；请核对服务连接。'],
      ['403','当前账号无权读取已保存密钥状态，请核对会话和权限。'],
      ['404','已保存密钥状态不可用；请核对当前模型修订或服务路由。'],
      ['featureoff','当前服务尚未启用查看已保存密钥。'],
      ['nonowner','当前账号无权查看已保存密钥。'],
    ]){
      await page.evaluate(mode=>{window.modelFormFixture.statusMode=mode;},mode);
      await page.getByRole('button',{name:'编辑配置'}).click();
      await page.getByRole('region',{name:'已保存的 API 密钥'}).getByText(message).waitFor();
      assert.equal(await page.getByLabel('已保存密钥的只读显示').count(),0);
      assert.equal(await page.locator('input[type=password]').inputValue(),'');
      await page.getByRole('button',{name:'取消'}).click();
      await page.getByRole('dialog').waitFor({state:'hidden'});
    }
    const statusCalls=await page.evaluate(()=>window.modelFormFixture.calls.filter(call=>call.path.endsWith('/credential/reveal-status')));
    assert.equal(statusCalls.length,9);
    assert(statusCalls.every(call=>call.method==='GET'&&!call.hasSecret));
    await page.evaluate(()=>{window.modelFormFixture.statusMode='stored';});
    await page.evaluate(()=>{window.modelFormFixture.revealDelayMs=400;});
    await page.getByRole('button',{name:'编辑配置'}).click();
    await page.waitForFunction(()=>window.modelFormFixture.revealReads===5);
    await page.getByRole('button',{name:'取消'}).click();
    await page.getByRole('dialog').waitFor({state:'hidden'});
    await delay(550);
    assert.equal(await page.getByLabel('已保存密钥的只读显示').isVisible(),false);
    await page.getByRole('button',{name:'编辑配置'}).click();
    await page.waitForFunction(()=>window.modelFormFixture.revealReads===6);
    await page.evaluate(()=>window.modelFormFixture.replaceSession());
    await delay(550);
    assert.equal(await page.getByLabel('已保存密钥的只读显示').count(),0);
    const calls=await page.evaluate(()=>window.modelFormFixture.calls);
    assert.equal(calls.filter(call=>call.path.endsWith('/confirm')).length,2);
    assert.equal(calls.filter(call=>call.path.endsWith('/credential/reveal')).length,6);
    await page.goto(virtual+'/tests/model-form-fixture.html?fault=lost-confirm');
    await page.getByRole('button',{name:'新增模型'}).click();
    await page.locator('input[type=password]').fill('SYNTHETIC_LOST_CONFIRM_ONLY');
    await page.getByRole('button',{name:'测试连接'}).click();
    await page.getByText(/费用上限/).waitFor();
    await page.getByRole('button',{name:'测试连接'}).evaluate(button=>{button.click();button.click();});
    await page.getByText(/本次确认结果待核实/).waitFor();
    assert.equal(await page.getByRole('button',{name:'测试连接'}).isDisabled(),true);
    assert.equal(await page.getByText(/可以再试一次/).count(),0);
    await page.getByRole('button',{name:'更新测试条件'}).click();
    await page.getByText(/本次确认结果待核实/).waitFor();
    assert.equal(await page.getByRole('button',{name:'测试连接'}).isDisabled(),true);
    await page.getByRole('button',{name:'取消'}).click();
    await page.getByRole('dialog').waitFor({state:'hidden'});
    await page.getByRole('button',{name:'编辑配置'}).click();
    await page.getByText(/本次确认结果待核实/).waitFor();
    assert.equal(await page.getByRole('button',{name:'测试连接'}).isDisabled(),true);
    assert.equal(await page.getByText(/可以再试一次/).count(),0);
    assert.equal(await page.evaluate(()=>window.modelFormFixture.confirms),1);
    assert.equal(await page.evaluate(()=>window.modelFormFixture.calls.filter(call=>call.path.endsWith('/confirm')).length),1);
    assert.deepEqual(errors,[]);
    console.log('PASS: lost confirm read-only recovery/reopen retain write lock and one synthetic POST; synthetic editor save/reveal/reopen, status pending/rejected/403/404/feature-off/nonowner, dirty invalidation, one confirm per generation, automatic result polling, unknown no retry, close/session late-reveal isolation');
  }finally{if(browser)await browser.close();server.kill('SIGTERM');}
})().catch(error=>{console.error(error.stack);process.exitCode=1;});
