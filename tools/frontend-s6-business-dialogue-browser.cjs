// Synthetic UI only: isolated Chrome profile, no real API, credentials or provider.
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const {pathToFileURL}=require('node:url');
const root=path.resolve(__dirname,'..');
async function main(){
 const {createServer}=await import(pathToFileURL(path.join(root,'apps/web/node_modules/vite/dist/node/index.js')));
 const evidence=path.join(root,'.local/business-dialogue-20261014','browser-'+Date.now());fs.mkdirSync(evidence,{recursive:true});
 const server=await createServer({root:path.join(root,'apps/web'),configFile:false,envDir:false,esbuild:{jsx:'automatic'},server:{host:'127.0.0.1',port:0,strictPort:true},plugins:[{name:'isolated-dialogue',configureServer(vite){vite.middlewares.use(async(req,res,next)=>{if(!req.url?.startsWith('/businesses'))return next();const html=await vite.transformIndexHtml(req.url,'<html lang="zh-CN"><head><meta charset="UTF-8"></head><body><div id="root"></div><script type="module" src="/tests/s6-business-dialogue-fixture.tsx"></script></body></html>');res.setHeader('Content-Type','text/html');res.end(html);});}}]});
 let browser,page;const result={boundary:'SYNTHETIC_UI_ONLY',checks:[],status:'FAIL'};
 try{
  await server.listen();const address=server.httpServer.address(),origin='http://127.0.0.1:'+address.port;
  browser=await chromium.launch({channel:'chrome',headless:true});const context=await browser.newContext({viewport:{width:1448,height:1086},reducedMotion:'reduce'});
  await context.route('**/*',route=>new URL(route.request().url()).origin===origin?route.continue():route.abort());
  page=await context.newPage();const errors=[];page.on('pageerror',e=>errors.push(e.message));page.setDefaultTimeout(12000);
  const button=name=>page.getByRole('button',{name,exact:true});
  const screenshot=name=>page.screenshot({path:path.join(evidence,name+'.png'),fullPage:true});
  await page.goto(origin+'/businesses/new');await page.getByLabel('业务分析模型',{exact:true}).selectOption({index:1});
  await page.getByRole('textbox',{name:/业务名称/}).fill('虚构资料登记');
  const initial='我们想管理虚构资料的登记和复核。\n\n请先帮我明确步骤和例外情况。';
  await page.getByRole('textbox',{name:'补充说明',exact:true}).fill(initial);await button('发送 ↗').click();
  await page.getByText('业务分析师正在分析…',{exact:true}).waitFor();const retained=page.url();
  assert(await button('发送 ↗').isDisabled());assert.equal(await button('指定已有角色').count(),0);assert.equal(await button('继续本轮分析').count(),0);
  await screenshot('01-generating');result.checks.push('natural paragraphs / ongoing status / no premature role or duplicate send');
  await page.evaluate(()=>window.s6DialogueFixture.release('questions'));await page.getByText(/这些步骤中有哪些例外情况/).waitFor();
  assert.equal(await page.getByRole('log').locator('p').filter({hasText:initial}).evaluate(node=>getComputedStyle(node).whiteSpace),'pre-wrap');
  await page.evaluate(()=>window.s6DialogueFixture.openResume());await page.getByRole('link',{name:'继续业务分析',exact:true}).click();
  await page.getByText(initial,{exact:true}).waitFor();assert.equal(page.url().split('&model=')[0],retained.split('&model=')[0]);assert.equal(await page.evaluate(()=>window.s6DialogueFixture.invokes),1);
  await page.reload();await page.getByText(initial,{exact:true}).waitFor();assert.equal(await page.evaluate(()=>window.s6DialogueFixture.invokes),0);await screenshot('02-restored');result.checks.push('Business context resumes same retained conversation / refresh reads only');
  await page.getByLabel('业务分析模型',{exact:true}).selectOption({index:1});
  await page.getByRole('textbox',{name:'补充说明',exact:true}).fill('由资料员登记，复核员检查完整性。通过后归档，缺资料时退回补充。');await button('发送 ↗').click();
  await page.getByText('业务分析师正在分析…',{exact:true}).waitFor();await page.evaluate(()=>window.s6DialogueFixture.readError=503);
  await page.getByText(/HTTP 503/).first().waitFor();assert.equal(await page.evaluate(()=>window.s6DialogueFixture.invokes),1);
  await button('读取分析状态').click();await page.getByText(/已暂停自动查询/).waitFor();assert.equal(await page.evaluate(()=>window.s6DialogueFixture.invokes),1);
  await page.evaluate(()=>window.s6DialogueFixture.release('proposal'));await button('读取分析状态').click();await button('查看变更提案').waitFor();
  const before=await page.evaluate(()=>window.s6DialogueFixture.readBusiness());assert.equal((before.blueprint.workflow?.nodes??[]).length,0);
  await button('查看变更提案').click();const proposal=page.getByRole('dialog',{name:'业务变更提案',exact:true});await proposal.waitFor();await screenshot('03-proposal');
  await proposal.getByRole('button',{name:'继续修改',exact:true}).click();await page.reload();await button('查看变更提案').waitFor();assert.equal(await page.evaluate(()=>window.s6DialogueFixture.invokes),0);assert.equal(((await page.evaluate(()=>window.s6DialogueFixture.readBusiness())).blueprint.workflow?.nodes??[]).length,0);
  await button('查看变更提案').click();await proposal.getByRole('button',{name:'接受变更',exact:true}).click();await proposal.waitFor({state:'hidden'});
  assert.equal(await page.evaluate(()=>window.s6DialogueFixture.confirms),1);assert.equal(((await page.evaluate(()=>window.s6DialogueFixture.readBusiness())).blueprint.workflow?.nodes??[]).length,5);
  await page.getByText(/当前没有可绑定的已有角色/).waitFor();assert.equal(await button('指定已有角色').count(),0);
  await page.reload();await page.getByText(/当前没有可绑定的已有角色/).waitFor();assert.equal(((await page.evaluate(()=>window.s6DialogueFixture.readBusiness())).blueprint.workflow?.nodes??[]).length,5);await screenshot('04-confirmed-draft');
  result.checks.push('503 visible / status read never invokes / pending proposal immutable across reload / explicit synthetic confirmation persists Draft / missing role explained');
  await page.evaluate(()=>{window.s6DialogueFixture.discoveryError=403;window.s6DialogueFixture.openResume();});await page.getByText(/HTTP 403/).waitFor();assert.equal(await page.getByRole('link',{name:'继续业务分析',exact:true}).count(),0);result.checks.push('scoped discovery 403 stays explicit');
  assert.deepEqual(errors,[]);assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
  await page.close();page=await context.newPage();page.on('pageerror',e=>errors.push(e.message));page.setDefaultTimeout(12000);
  await page.goto(origin+'/businesses/new');await page.evaluate(()=>window.s6DialogueFixture.providerOutcome='unknown');
  await page.getByLabel('业务分析模型',{exact:true}).selectOption({index:1});await page.getByRole('textbox',{name:/业务名称/}).fill('虚构未知结果观察');
  await page.getByRole('textbox',{name:'补充说明',exact:true}).fill('仅用于离线观察回执，不调用真实模型。');await button('发送 ↗').click();
  await page.getByText(/本次调用结果未知，已停止自动查询/).waitFor();
  assert.equal(await page.getByText('业务分析师正在分析…',{exact:true}).count(),0);assert(await button('发送 ↗').isDisabled());
  const callsBefore=await page.evaluate(()=>window.s6DialogueFixture.calls.length);await page.waitForTimeout(3200);
  assert.equal(await page.evaluate(()=>window.s6DialogueFixture.calls.length),callsBefore);assert.equal(await page.evaluate(()=>window.s6DialogueFixture.invokes),1);
  const postsBefore=await page.evaluate(()=>window.s6DialogueFixture.calls.filter(call=>call.method==='POST').length);
  await button('读取分析状态').click();await button('读取分析状态').isEnabled();await page.getByText(/本次调用结果未知，已停止自动查询/).waitFor();
  await page.waitForTimeout(500);const manualCalls=await page.evaluate(()=>window.s6DialogueFixture.calls.slice(-3));
  assert.equal(manualCalls.length,3);assert(manualCalls.every(call=>call.method==='GET'));assert(manualCalls.some(call=>call.path.endsWith('/execution-status')));
  assert.equal(await page.evaluate(()=>window.s6DialogueFixture.calls.filter(call=>call.method==='POST').length),postsBefore);
  const callsAfter=await page.evaluate(()=>window.s6DialogueFixture.calls.length);await page.waitForTimeout(2500);assert.equal(await page.evaluate(()=>window.s6DialogueFixture.calls.length),callsAfter);
  await screenshot('05-unknown-stopped');result.checks.push('provider unknown stops spinner and queries / manual read only / no duplicate invoke');
  assert.deepEqual(errors,[]);
  result.status='PASS';await context.close();
 }catch(error){result.error=String(error);if(page){await page.screenshot({path:path.join(evidence,'failure.png'),fullPage:true});fs.writeFileSync(path.join(evidence,'failure.txt'),await page.locator('body').innerText());}throw error;}
 finally{if(browser)await browser.close();await server.close();fs.writeFileSync(path.join(evidence,'result.json'),JSON.stringify(result,null,2)+'\n');console.log(JSON.stringify({evidence,...result}));}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
