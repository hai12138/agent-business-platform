// Synthetic UI only. Isolated browser profile and HTTP fixture; no supplier or platform calls.
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const {pathToFileURL}=require('node:url');
const root=path.resolve(__dirname,'..');
async function main(){
 const {createServer}=await import(pathToFileURL(path.join(root,'apps/web/node_modules/vite/dist/node/index.js')));
 const evidence=path.join(root,'.local/analyst-core-20261014','browser-'+Date.now());fs.mkdirSync(evidence,{recursive:true});
 const server=await createServer({root:path.join(root,'apps/web'),configFile:false,envDir:false,esbuild:{jsx:'automatic'},server:{host:'127.0.0.1',port:0,strictPort:true},plugins:[{name:'analyst-core-fixture',configureServer(vite){vite.middlewares.use(async(req,res,next)=>{if(!req.url?.startsWith('/businesses'))return next();const html=await vite.transformIndexHtml(req.url,'<html lang="zh-CN"><head><meta charset="UTF-8"></head><body><div id="root"></div><script type="module" src="/tests/s6-business-dialogue-fixture.tsx"></script></body></html>');res.setHeader('Content-Type','text/html');res.end(html);});}}]});
 let browser,page;const result={boundary:'SYNTHETIC_UI_ONLY',checks:[],externalRequests:0,status:'FAIL'},errors=[];
 try{
  await server.listen();const origin='http://127.0.0.1:'+server.httpServer.address().port;
  browser=await chromium.launch({channel:'chrome',headless:true});const context=await browser.newContext({viewport:{width:1448,height:1086},reducedMotion:'reduce'});
  await context.route('**/*',route=>{if(new URL(route.request().url()).origin===origin)return route.continue();result.externalRequests++;return route.abort();});
  const open=async()=>{if(page)await page.close();page=await context.newPage();page.on('pageerror',e=>errors.push(e.message));page.setDefaultTimeout(12000);await page.goto(origin+'/businesses/new');await page.getByLabel('业务分析模型',{exact:true}).selectOption({index:1});};
  const button=name=>page.getByRole('button',{name,exact:true});
  const input=()=>page.getByRole('textbox',{name:'补充说明',exact:true});
  const start=async text=>{await page.getByRole('textbox',{name:/业务名称/}).fill('虚构业务核心验证');await input().fill(text);await button('发送 ↗').click();};
  const snapshot=name=>page.screenshot({path:path.join(evidence,name+'.png'),fullPage:true});
  const waitReadable=()=>page.waitForFunction(()=>[...document.querySelectorAll('button')].some(b=>b.textContent==='读取分析状态'&&!b.disabled));

  await open();await start('仅用合成数据验证自然多轮、提案及确认后的草稿读取。');
  await page.getByText('业务分析助手正在分析…',{exact:true}).waitFor();await page.evaluate(()=>window.s6DialogueFixture.release('questions'));
  await page.getByText(/这些步骤中有哪些例外情况/).waitFor();
  await input().fill('请建立登记、复核、归档三个节点，并形成待确认提案。');await button('发送 ↗').click();
  await page.getByText('业务分析助手正在分析…',{exact:true}).waitFor();await page.evaluate(()=>window.s6DialogueFixture.release('proposal'));
  await button('查看变更提案').waitFor();await button('查看变更提案').click();const dialog=page.getByRole('dialog',{name:'业务变更提案',exact:true});
  const before=await page.evaluate(()=>window.s6DialogueFixture.readBusiness());assert.equal(before.revision,1);assert.equal(before.blueprint.workflow,null);
  await page.evaluate(()=>{window.s6DialogueFixture.confirmReadError=503;window.s6DialogueFixture.confirmStaleRead=true;});await dialog.getByRole('button',{name:'接受变更',exact:true}).click();
  await page.getByText(/不会自动重复确认/).first().waitFor();assert.equal(await page.evaluate(()=>window.s6DialogueFixture.confirms),1);
  assert(await dialog.getByRole('button',{name:'接受变更',exact:true}).isDisabled());
  const invokes=await page.evaluate(()=>window.s6DialogueFixture.invokes);await dialog.getByRole('button',{name:'读取提案和草稿',exact:true}).click();
  await dialog.getByText(/尚未读到确认后的草稿版本/).waitFor();assert(await dialog.getByRole('button',{name:'接受变更',exact:true}).isDisabled());assert.equal(await page.evaluate(()=>window.s6DialogueFixture.confirms),1);
  await dialog.getByRole('button',{name:'读取提案和草稿',exact:true}).click();
  await dialog.getByText(/该提案已确认/).waitFor();await dialog.getByRole('button',{name:'继续修改',exact:true}).click();
  await page.getByText(/变更已确认并保存到草稿/).waitFor();assert.equal(await page.evaluate(()=>window.s6DialogueFixture.confirms),1);assert.equal(await page.evaluate(()=>window.s6DialogueFixture.invokes),invokes);
  const recovered=await page.evaluate(()=>window.s6DialogueFixture.readBusiness());assert.equal(recovered.revision,2);assert(recovered.blueprint.workflow.nodes.length>0);
  await snapshot('01-confirmed-read-recovery');await page.reload();await page.getByText(/变更已确认并保存到草稿/).waitFor();
  assert.equal((await page.evaluate(()=>window.s6DialogueFixture.readBusiness())).revision,2);assert.equal(await page.evaluate(()=>window.s6DialogueFixture.invokes),0);
  result.checks.push('natural questions -> proposal -> explicit confirm / failed Draft GET and stale Draft+confirmed Proposal stay locked -> read-only recovery / same revision after fixture reload');

  await open();await page.evaluate(()=>window.s6DialogueFixture.providerOutcome='unknown');await start('仅合成未知回执，不调用真实模型。');
  await page.getByText(/本次调用结果未知，已停止自动查询/).waitFor();await input().fill('保留这段新说明，明确结束旧轮后再手动发送。');
  const retained=await page.evaluate(()=>({business:window.s6DialogueFixture.conversation.business_id,conversation:window.s6DialogueFixture.conversation.id}));
  await button('结束本轮，保留记录').click();await page.getByRole('dialog',{name:'结束本轮分析',exact:true}).waitFor();
  assert.equal(await page.evaluate(()=>window.s6DialogueFixture.cancels),0);await button('确认结束本轮').click();
  await page.getByText(/本轮已结束，调用结果仍未知/).waitFor();assert.equal(await input().inputValue(),'保留这段新说明，明确结束旧轮后再手动发送。');
  assert.equal(await page.evaluate(()=>window.s6DialogueFixture.invokes),1);assert.equal(await page.evaluate(()=>window.s6DialogueFixture.cancels),1);assert(!(await button('发送 ↗').isDisabled()));
  const postEnd=await page.evaluate(()=>window.s6DialogueFixture.calls.filter(c=>c.method==='POST').length);await button('读取分析状态').click();await waitReadable();
  assert.equal(await page.evaluate(()=>window.s6DialogueFixture.calls.filter(c=>c.method==='POST').length),postEnd);
  await snapshot('02-ended-unknown');await page.evaluate(()=>window.s6DialogueFixture.providerOutcome=null);await button('发送 ↗').click();
  await page.getByText('业务分析助手正在分析…',{exact:true}).waitFor();assert.equal(await page.evaluate(()=>window.s6DialogueFixture.invokes),2);assert.equal(await page.evaluate(()=>window.s6DialogueFixture.messages),2);
  assert.deepEqual(await page.evaluate(()=>({business:window.s6DialogueFixture.conversation.business_id,conversation:window.s6DialogueFixture.conversation.id})),retained);
  const invocations=await page.evaluate(()=>window.s6DialogueFixture.calls.filter(c=>c.path.endsWith('/invoke')));assert.equal(invocations.length,2);
  await page.evaluate(()=>window.s6DialogueFixture.release('questions'));await page.getByText(/这些步骤中有哪些例外情况/).waitFor();
  result.checks.push('unknown requires explicit end confirmation + exact cancelled GET / preserved unsent text and old receipt / new Turn only on second Human send in same Business');

  await open();await page.evaluate(()=>{window.s6DialogueFixture.providerOutcome='unknown';window.s6DialogueFixture.cancelResponseLoss=true;});await start('模拟结束请求响应丢失。');
  await page.getByText(/本次调用结果未知，已停止自动查询/).waitFor();await button('结束本轮，保留记录').click();await button('确认结束本轮').click();
  await page.getByText(/尚未确认本轮已经结束/).first().waitFor();assert.equal(await button('结束本轮，保留记录').count(),0);assert(await button('发送 ↗').isDisabled());
  assert.equal(await page.evaluate(()=>window.s6DialogueFixture.cancels),1);await button('读取分析状态').click();await page.getByText(/本轮已结束，调用结果仍未知/).waitFor();
  assert.equal(await page.evaluate(()=>window.s6DialogueFixture.cancels),1);assert.equal(await page.evaluate(()=>window.s6DialogueFixture.invokes),1);await snapshot('03-lost-cancel-read-recovery');
  result.checks.push('lost cancel response stays locked / manual GET restores cancelled lifecycle / one cancel and one original invocation');

  await open();await page.evaluate(()=>window.s6DialogueFixture.providerOutcome='historical_unknown');await start('历史已结束但未知的合成调用，保留记录后另开一轮。');
  await page.getByText(/本次调用结果未知，已停止自动查询/).waitFor();await button('保留记录，开始新一轮').waitFor();assert.equal(await button('结束本轮，保留记录').count(),0);
  await input().fill('下一轮的新说明，须由我再点击发送。');await button('保留记录，开始新一轮').click();
  const historical=page.getByRole('dialog',{name:'保留记录，开始新一轮',exact:true});await historical.waitFor();
  const historicalPosts=await page.evaluate(()=>window.s6DialogueFixture.calls.filter(c=>c.method==='POST').length);await historical.getByRole('button',{name:'确认准备新一轮',exact:true}).click();
  await page.getByText(/旧轮记录和未知回执已保留/).waitFor();assert(!(await button('发送 ↗').isDisabled()));
  assert.equal(await page.evaluate(()=>window.s6DialogueFixture.calls.filter(c=>c.method==='POST').length),historicalPosts);assert.equal(await page.evaluate(()=>window.s6DialogueFixture.cancels),0);assert.equal(await page.evaluate(()=>window.s6DialogueFixture.invokes),1);
  assert.equal(await input().inputValue(),'下一轮的新说明，须由我再点击发送。');await snapshot('04-historical-unknown-read-acknowledgement');
  await page.evaluate(()=>window.s6DialogueFixture.providerOutcome=null);await button('发送 ↗').click();await page.getByText('业务分析助手正在分析…',{exact:true}).waitFor();
  assert.equal(await page.evaluate(()=>window.s6DialogueFixture.invokes),2);assert.equal(await page.evaluate(()=>window.s6DialogueFixture.messages),2);assert.equal(await page.evaluate(()=>window.s6DialogueFixture.cancels),0);
  result.checks.push('historical failed+unknown -> explicit acknowledgement + fresh GET only / terminal and ledger retained / no cancel or invoke until new Human send');
  assert.deepEqual(errors,[]);assert.equal(result.externalRequests,0);assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
  result.status='PASS';await context.close();
 }catch(error){result.error=String(error);if(page){await page.screenshot({path:path.join(evidence,'failure.png'),fullPage:true});fs.writeFileSync(path.join(evidence,'failure.txt'),await page.locator('body').innerText());}throw error;}
 finally{if(browser)await browser.close();await server.close();fs.writeFileSync(path.join(evidence,'result.json'),JSON.stringify(result,null,2)+'\n');console.log(JSON.stringify({evidence,...result}));}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
