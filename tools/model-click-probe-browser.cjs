// Actual browser/component; public transport doubles only. No credential entry or paid calls.
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const {spawn}=require('node:child_process');
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const root=path.resolve(__dirname,'..'),port=Number(process.env.MODEL_PROBE_BROWSER_PORT);
assert(Number.isInteger(port)&&port>1024&&![19443,19444,19445,55433,55434,55435].includes(port));
const evidence=path.join(root,'.local',process.env.MODEL_PROBE_EVIDENCE_NAME||'model-click-probe-20261010');
assert(path.dirname(evidence)===path.join(root,'.local'));
const base=`http://127.0.0.1:${port}/tests/model-click-probe-fixture.html`;
async function main(){
  const server=spawn(process.execPath,['node_modules/vite/bin/vite.js','--config','tests/s6-model-metadata-vite.config.ts','--host','127.0.0.1','--port',String(port),'--strictPort'],{cwd:path.join(root,'apps/web'),env:{...process.env,VITE_DATA_MODE:'mock'},stdio:'ignore'});
  let browser;
  try{
    let ready=false;for(let i=0;i<40;i++){try{ready=(await fetch(base)).ok;}catch{}if(ready)break;await new Promise(r=>setTimeout(r,250));}assert(ready);
    browser=await chromium.launch({executablePath:process.env.CHROME_EXECUTABLE,headless:true});
    const page=await browser.newPage({viewport:{width:1100,height:850}}),errors=[];
    page.on('pageerror',e=>errors.push(e.message));
    await page.goto(base);await page.getByRole('button',{name:'读取本次测试条件'}).waitFor();
    assert.equal((await page.evaluate(()=>window.probeFixtureCalls)).length,0);
    const confirm=page.getByRole('button',{name:'确认并执行一次连接测试'});assert(await confirm.isDisabled());
    await page.getByRole('button',{name:'读取本次测试条件'}).click();await page.getByText(/^费用上限：/).waitFor();assert(await confirm.isDisabled());
    await page.getByRole('checkbox').check();
    await page.waitForFunction(()=>{const b=document.querySelector('.button-primary');return b&&!b.disabled&&getComputedStyle(b).backgroundColor==='rgb(0, 102, 204)';});
    await page.screenshot({path:path.join(evidence,'confirmation.png'),fullPage:true});
    await confirm.click();await page.getByRole('button',{name:'读取本次测试结果'}).click();await page.getByRole('status').filter({hasText:'结果未知'}).waitFor();
    assert.equal((await page.evaluate(()=>window.probeFixtureCalls)).filter(c=>c.method==='POST').length,1);assert(await confirm.isDisabled());
    await page.getByRole('button',{name:'读取本次测试结果'}).click();assert.equal((await page.evaluate(()=>window.probeFixtureCalls)).filter(c=>c.method==='POST').length,1);
    await page.reload();await page.getByRole('button',{name:'读取本次测试条件'}).waitFor();assert.equal((await page.evaluate(()=>window.probeFixtureCalls)).length,0);
    await page.goto(base+'?mode=unsupported');await page.getByText(/尚无真实连接测试适配器/).waitFor();assert.equal(await page.getByRole('button').count(),0);
    await page.goto(base+'?mode=permission');await page.getByRole('button',{name:'读取本次测试条件'}).waitFor();assert(await page.getByRole('button',{name:'读取本次测试条件'}).isDisabled());
    await page.goto(base+'?mode=denied');await page.getByRole('button',{name:'读取本次测试条件'}).click();await page.getByText(/当前无法生成测试确认/).waitFor();assert.equal((await page.evaluate(()=>window.probeFixtureCalls)).filter(c=>c.method==='POST').length,0);
    await page.goto(base+'?mode=unknown');await page.getByRole('button',{name:'读取本次测试条件'}).click();await page.getByRole('checkbox').check();await page.getByRole('button',{name:'确认并执行一次连接测试'}).click();await page.getByText(/请求已提交或结果未知/).waitFor();assert(await page.getByRole('button',{name:'确认并执行一次连接测试'}).isDisabled());
    await page.goto(base+'?mode=expired');await page.getByRole('button',{name:'读取本次测试条件'}).click();await page.getByRole('checkbox').check();await page.getByRole('button',{name:'确认并执行一次连接测试'}).click();await page.getByRole('button',{name:'模拟凭据过期'}).click();await page.getByRole('button',{name:'读取本次测试结果'}).click();await page.getByRole('status').filter({hasText:'结果未知'}).waitFor();assert.equal((await page.evaluate(()=>window.probeFixtureCalls)).filter(c=>c.method==='POST').length,1);
    assert.deepEqual(errors,[]);
    fs.writeFileSync(path.join(evidence,'browser.json'),JSON.stringify({status:'PASS',boundary:'synthetic public transport; no Key or supplier',checks:['no automatic request','explicit confirmation','one POST','refresh and reload do not dispatch','unsupported disabled','permission denied','unknown no retry','expired credential result read without resend'],pageErrors:errors},null,2));
    console.log('PASS: 8 browser flow groups, synthetic transport only');
  }finally{if(browser)await browser.close();server.kill('SIGTERM');}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
