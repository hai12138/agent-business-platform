// Real platform HTTP + PostgreSQL; only external IdP and deliberately lost replies are synthetic.
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const assert=require('node:assert/strict');
const {spawn}=require('node:child_process');
const {randomUUID}=require('node:crypto');
const fs=require('node:fs'),path=require('node:path'),net=require('node:net');
const root=path.resolve(__dirname,'..'),port=Number(process.env.CONTENT_BROWSER_PORT);
assert(Number.isInteger(port)&&port>1024&&port<65536&&![5173,8000,55432,18876].includes(port));
const origin='http://127.0.0.1:'+port,evidence=path.join(root,'.local','v1content-20261004','browser-'+Date.now());
const runSuffix=randomUUID().slice(0,8),assetName='真实浏览器知识草稿 '+runSuffix,lostName='丢失回执草稿 '+runSuffix;
async function main(){
 await new Promise((resolve,reject)=>{const probe=net.createServer();probe.once('error',reject);probe.listen({host:'127.0.0.1',port,exclusive:true},()=>probe.close(resolve));});
 fs.mkdirSync(evidence,{recursive:true});
 const env=Object.fromEntries(Object.entries(process.env).filter(([key])=>!key.startsWith('VITE_')));
 const server=spawn(process.execPath,['node_modules/vite/bin/vite.js','--config','tests/s6-content-vite.config.ts','--host','127.0.0.1','--port',String(port),'--strictPort'],{cwd:path.join(root,'apps/web'),windowsHide:true,env:{...env,VITE_DATA_MODE:'mock',VITE_MODE_KNOWLEDGE:'api'},stdio:['ignore','pipe','pipe']});
 let log='',browser;server.stdout.on('data',c=>log+=c);server.stderr.on('data',c=>log+=c);
 const result={boundary:'REAL_PG_HTTP_SYNTHETIC_EXTERNAL_IDP',checks:[]};
 try{
  let ready=false;for(let i=0;i<40;i++){try{ready=(await fetch(origin+'/tests/s6-content-fixture.html')).ok;}catch{}if(ready)break;await new Promise(r=>setTimeout(r,250));}assert(ready);
  browser=await chromium.launch({channel:'msedge',headless:true});const context=await browser.newContext({viewport:{width:1448,height:1086},reducedMotion:'reduce'});
  await context.route('**/*',route=>new URL(route.request().url()).origin===origin?route.continue():route.abort());
  const page=await context.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));page.setDefaultTimeout(15000);
  await page.goto(origin+'/resources/knowledge');await page.getByRole('button',{name:'新建知识库',exact:true}).waitFor();
  await page.getByRole('button',{name:'新建知识库',exact:true}).click();let dialog=page.getByRole('dialog');
  await dialog.getByLabel('知识库名称').fill(assetName);await dialog.getByLabel('说明',{exact:true}).fill('本任务隔离资料');
  await page.screenshot({path:path.join(evidence,'create.png'),fullPage:true});await dialog.getByRole('button',{name:'创建知识库',exact:true}).click();
  await page.getByRole('heading',{name:assetName,exact:true}).first().waitFor();const assetId=page.url().split('/').pop();
  await page.getByRole('button',{name:'上传文档',exact:true}).click();dialog=page.getByRole('dialog');
  await dialog.getByLabel('知识文档').setInputFiles({name:'source.txt',mimeType:'text/plain',buffer:Buffer.from('isolated original\r\n中文\n')});
  await dialog.getByRole('button',{name:'保存为知识草稿',exact:true}).click();await page.getByText('source.txt',{exact:true}).waitFor();
  await page.getByRole('button',{name:'记录处理请求',exact:true}).click();await page.getByText(/处理受阻 · 草稿修订 2/).waitFor();
  assert(await page.getByRole('button',{name:'检索测试',exact:true}).isDisabled());assert(await page.getByRole('button',{name:'发布草稿版本',exact:true}).isDisabled());
  await page.reload();await page.getByText('source.txt',{exact:true}).waitFor();await page.getByText(/处理受阻 · 草稿修订 2/).waitFor();
  await page.screenshot({path:path.join(evidence,'blocked.png'),fullPage:true});result.checks.push('real upload/source revision/blocked durable capture/full reload/no retrieval or publication');
  await page.getByLabel('草稿历史修订').selectOption('1');await page.getByText('○ 等待上传并关联来源').waitFor();assert(await page.getByRole('button',{name:'上传文档',exact:true}).isDisabled());
  await page.getByLabel('草稿历史修订').selectOption('');await page.getByText('source.txt',{exact:true}).waitFor();result.checks.push('exact historical revision/no old-source substitution');
  await page.getByRole('button',{name:'编辑知识库与访问范围',exact:true}).click();dialog=page.getByRole('dialog');await dialog.getByLabel('知识库名称').fill('409 保留输入');
  const headers={Authorization:'Bearer reader-token'};let response=await page.request.get(origin+'/api/v1/knowledge-assets/'+assetId,{headers});let current=await response.json();
  response=await page.request.put(origin+'/api/v1/knowledge-assets/'+assetId,{headers,data:{expected_revision:current.revision,name:current.name,description:current.description,sources:current.sources.map(s=>({file_id:s.file_id,label:s.label})),reason:'isolated concurrent revision',idempotency_key:randomUUID()}});assert.equal(response.status(),200);
  await dialog.getByRole('button',{name:'保存知识库设置',exact:true}).click();await dialog.getByText(/409/).waitFor();assert.equal(await dialog.getByLabel('知识库名称').inputValue(),'409 保留输入');await page.screenshot({path:path.join(evidence,'conflict.png'),fullPage:true});await dialog.getByRole('button',{name:'取消',exact:true}).click();result.checks.push('real concurrent revision 409/input preserved');
  await page.goto(origin+'/resources/knowledge');await page.getByRole('button',{name:'新建知识库',exact:true}).click();dialog=page.getByRole('dialog');await dialog.getByLabel('知识库名称').fill(lostName);
  let dropped=false;await page.route('**/api/v1/knowledge-assets',async route=>{if(route.request().method()==='POST'&&!dropped){dropped=true;const actual=await route.fetch();assert.equal(actual.status(),201);await route.abort('failed');}else await route.continue();});
  await dialog.getByRole('button',{name:'创建知识库',exact:true}).click();await page.getByRole('button',{name:'核实命令',exact:true}).waitFor();await page.reload();await page.getByRole('button',{name:'核实命令',exact:true}).click();await page.getByText(/已核实 knowledge_asset.create/).waitFor();await page.getByRole('link',{name:lostName,exact:true}).waitFor();assert.equal(await page.getByRole('link',{name:lostName,exact:true}).count(),1);result.checks.push('actual committed write/lost transport reply/reload/scoped receipt/no duplicate retry');
  const admin={Authorization:'Bearer admin-token'};response=await page.request.get(origin+'/api/v1/platform-roles',{headers:admin});const roles=await response.json(),role=roles.find(r=>r.code==='content-fixture');assert(role);
  response=await page.request.get(origin+'/api/v1/platform-roles/'+role.id+'/assignments',{headers:admin});assert.equal(response.status(),200);const assignments=await response.json();assert.equal(assignments.length,1);response=await page.request.delete(origin+'/api/v1/platform-roles/'+role.id+'/assignments/'+assignments[0].id,{headers:admin});assert.equal(response.status(),200);
  await page.goto(origin+'/resources/knowledge/'+assetId);await page.getByText(/服务请求失败（403）/).first().waitFor();assert.equal(await page.getByText('source.txt',{exact:true}).count(),0);await page.screenshot({path:path.join(evidence,'denied.png'),fullPage:true});result.checks.push('actual permission revocation/no retained protected sources');
  assert.deepEqual(errors,[]);result.status='PASS';
 }catch(error){result.status='FAIL';result.error=String(error);if(browser){for(const context of browser.contexts())for(const page of context.pages()){await page.screenshot({path:path.join(evidence,'failure.png'),fullPage:true});result.visible=await page.locator('body').innerText();result.url=page.url();}}throw error;}
 finally{fs.writeFileSync(path.join(evidence,'result.json'),JSON.stringify(result,null,2));if(browser)await browser.close();server.kill();fs.writeFileSync(path.join(evidence,'server.log'),log);console.log(JSON.stringify({evidence,...result}));}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
