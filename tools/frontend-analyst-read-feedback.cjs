// Isolated synthetic UI. No authenticated platform, supplier, credential or real request.
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const {pathToFileURL}=require('node:url');
const root=path.resolve(__dirname,'..');
async function main(){
 const {createServer}=await import(pathToFileURL(path.join(root,'apps/web/node_modules/vite/dist/node/index.js')));
 const evidence=path.join(root,'.local/analyst-read-feedback-20261014','browser-'+Date.now());fs.mkdirSync(evidence,{recursive:true});
 const server=await createServer({root:path.join(root,'apps/web'),configFile:false,envDir:false,esbuild:{jsx:'automatic'},server:{host:'127.0.0.1',port:0,strictPort:true},plugins:[{name:'analyst-read-fixture',configureServer(vite){vite.middlewares.use(async(req,res,next)=>{if(!req.url?.startsWith('/businesses'))return next();const html=await vite.transformIndexHtml(req.url,'<html lang="zh-CN"><head><meta charset="UTF-8"></head><body><div id="root"></div><script type="module" src="/tests/s6-business-dialogue-fixture.tsx"></script></body></html>');res.setHeader('Content-Type','text/html');res.end(html);});}}]});
 let browser,page;const result={boundary:'SYNTHETIC_UI_ONLY',checks:[],externalRequests:0,status:'FAIL'},errors=[];
 try{
  await server.listen();const origin='http://127.0.0.1:'+server.httpServer.address().port;
  browser=await chromium.launch({channel:'chrome',headless:true});const context=await browser.newContext({viewport:{width:1448,height:1086},reducedMotion:'reduce'});
  await context.route('**/*',route=>{if(new URL(route.request().url()).origin===origin)return route.continue();result.externalRequests++;return route.abort();});
  const button=name=>page.getByRole('button',{name,exact:true});
  const open=async()=>{if(page)await page.close();page=await context.newPage();page.on('pageerror',error=>errors.push(error.message));page.setDefaultTimeout(12000);await page.clock.install();await page.goto(origin+'/businesses/new');await page.getByLabel('业务分析模型',{exact:true}).selectOption({index:1});};
  const start=async()=>{await page.getByRole('textbox',{name:/业务名称/}).fill('虚构状态读取验证');await page.getByRole('textbox',{name:'补充说明',exact:true}).fill('仅使用隔离合成数据，验证读取反馈，不调用供应商。');await button('发送 ↗').click();};
  const posts=()=>page.evaluate(()=>window.s6DialogueFixture.calls.filter(call=>call.method==='POST').length);
  const snapshot=name=>page.screenshot({path:path.join(evidence,name+'.png'),fullPage:true});
  await open();await start();await page.getByText('业务分析师正在分析…',{exact:true}).waitFor();
  await page.clock.fastForward(65000);assert.equal(await page.getByText(/已暂停页面自动查询/).count(),0);
  await page.clock.fastForward(540000);await page.getByText(/已暂停页面自动查询/).waitFor();
  const before=await posts();
  await page.evaluate(()=>{const actual=window.fetch;window.readWaits=0;window.fetch=async(input,init)=>{const url=new URL(String(input),location.origin);if(window.holdRead&&/\/turns\/[^/]+$/.test(url.pathname)&&(init?.method??'GET')==='GET'){window.readWaits++;await new Promise(resolve=>{window.releaseRead=()=>{window.holdRead=false;resolve();};});}return actual(input,init);};window.holdRead=true;});
  await button('读取分析状态').click();await button('正在读取分析状态…').waitFor();assert(await button('正在读取分析状态…').isDisabled());
  await page.evaluate(()=>document.querySelector('button[disabled][aria-busy="true"]')?.click());
  assert.equal(await page.evaluate(()=>window.readWaits),1);await snapshot('01-reading-status');
  await page.evaluate(()=>window.releaseRead());await page.getByText('第 1 次读取：本轮仍在处理中，尚未取得最终结果。',{exact:true}).waitFor();
  await button('读取分析状态').click();await page.getByText('第 2 次读取：本轮仍在处理中，尚未取得最终结果。',{exact:true}).waitFor();assert.equal(await posts(),before);
  await snapshot('02-read-pending-again');
  const reads=await page.evaluate(()=>window.s6DialogueFixture.calls.length);await page.clock.fastForward(60000);assert.equal(await page.evaluate(()=>window.s6DialogueFixture.calls.length),reads);
  result.checks.push('max reasoning observes beyond 60 seconds, stops at 600 seconds; manual same-state reads have loading and distinct sequence; duplicate blocked; no POST or resumed polling');
  await page.evaluate(()=>window.s6DialogueFixture.readError=503);await button('读取分析状态').click();await page.getByText(/第 3 次读取：读取未完成：/).waitFor();await page.getByText(/HTTP 503/).first().waitFor();assert.equal(await posts(),before);await snapshot('03-read-error');
  await button('读取分析状态').click();await page.getByText('第 4 次读取：本轮仍在处理中，尚未取得最终结果。',{exact:true}).waitFor();assert.equal(await posts(),before);
  result.checks.push('HTTP 503 is visibly a read failure; a later manual GET recovers without another invocation');
  await open();await page.evaluate(()=>window.s6DialogueFixture.providerOutcome='unknown');await start();await page.getByText(/本次调用结果未知，已停止自动查询/).waitFor();
  const unknownPosts=await posts();await button('读取分析状态').click();await page.getByText('第 1 次读取：本次调用结果未知，不会自动重试。',{exact:true}).waitFor();assert.equal(await posts(),unknownPosts);assert(await button('发送 ↗').isDisabled());await snapshot('04-read-completed-unknown');
  result.checks.push('completed unknown remains explicitly unknown and locked after read; no retry or fake success');
  assert.deepEqual(errors,[]);assert.equal(result.externalRequests,0);assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);result.status='PASS';await context.close();
 }catch(error){result.error=String(error);if(page)await page.screenshot({path:path.join(evidence,'failure.png'),fullPage:true});throw error;}
 finally{if(browser)await browser.close();await server.close();fs.writeFileSync(path.join(evidence,'result.json'),JSON.stringify(result,null,2)+'\n');console.log(JSON.stringify({evidence,...result}));}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
