/** Isolated fixture browser. API fetch is synthetic; only CA-verified public Vite source is read. */
const fs=require('node:fs'),path=require('node:path'),https=require('node:https'),assert=require('node:assert/strict');
const modulePath=process.env.PLAYWRIGHT_MODULE,caPath=process.env.PHASE1_SOURCE_CA;
if(!modulePath||!caPath)throw new Error('explicit_playwright_and_public_CA_required');
const {chromium}=require(path.resolve(modulePath));
const sourceOrigin=process.env.PHASE1_SOURCE_ORIGIN||'https://localhost:19443';
if(sourceOrigin!=='https://localhost:19443')throw new Error('closed_public_source_origin_required');
const ca=fs.readFileSync(caPath),origin='https://phase1-business-fixture.invalid';
const out=path.resolve(process.env.PHASE1_BROWSER_OUTPUT||'.local/phase1-closure-20261012/business-browser');
fs.mkdirSync(out,{recursive:true,mode:0o700});
const checks=[],errors=[],blocked=[];
function source(suffix){return new Promise((resolve,reject)=>https.get(sourceOrigin+suffix,{ca,rejectUnauthorized:true},r=>{const parts=[];r.on('data',v=>parts.push(v));r.on('end',()=>resolve({status:r.statusCode,contentType:r.headers['content-type']||'text/plain',body:Buffer.concat(parts)}));}).on('error',reject));}
async function pageFor(browser){
  const page=await browser.newPage({viewport:{width:1448,height:1100}});page.setDefaultTimeout(10000);
  page.on('pageerror',e=>errors.push(e.message));await page.routeWebSocket('**/*',s=>s.close());
  await page.route('**/*',async route=>{
    const u=new URL(route.request().url());
    if(u.origin!==origin||!['/tests/','/src/','/node_modules/','/@','/assets/'].some(p=>u.pathname.startsWith(p))){blocked.push(u.pathname);return route.abort();}
    await route.fulfill(await source(u.pathname+u.search));
  });
  await page.goto(origin+'/tests/phase1-business-fixture.html');
  const select=page.getByLabel('业务分析模型',{exact:true});await select.getByRole('option',{name:'隔离分析模型',exact:false}).waitFor({state:'attached'});
  return page;
}
async function choose(page){await page.getByLabel('业务分析模型',{exact:true}).selectOption({label:'隔离分析模型 · deepseek-flash'});await page.getByText(/此模型仅有模拟验证证据/).waitFor();}
async function input(page,text,first=false){if(first)await page.getByRole('textbox',{name:/^业务名称\s*\*?$/}).fill('隔离资料办理');await page.getByRole('textbox',{name:/^补充说明或确认匹配结果\s*\*?$/}).fill(text);}
async function counts(page){return page.evaluate(()=>{const f=window.phase1BusinessFixture;return {invokes:f.invokes,messages:f.messages,confirms:f.confirms};});}
async function assertBusinessAlerts(page,missing=[]){
 const alerts=page.getByRole('alert'),texts=await alerts.allTextContents();
 assert.equal(texts.length,missing.length?1:0,'Unexpected business errors: '+texts.join(' | '));
 if(missing.length){
  const gap=alerts.filter({hasText:'所需资源尚未就绪'});assert.equal(await gap.count(),1,'Missing-resource facts must be visible');
  assert.deepEqual(await gap.getByRole('listitem').allTextContents(),missing);
  assert((await gap.innerText()).includes('业务不能运行或发布'));
 }
 assert.equal(await page.getByText('不得伪造接口或凭据。',{exact:true}).count(),0);
}
(async()=>{
 const browser=await chromium.launch({headless:true});
 try{
  const page=await pageFor(browser);
  await input(page,'需要办理资料',true);assert(await page.getByRole('button',{name:'发送',exact:true}).isDisabled());assert.deepEqual(await counts(page),{invokes:0,messages:0,confirms:0});await assertBusinessAlerts(page);checks.push('explicit model selection before analysis');
  await choose(page);await page.getByRole('button',{name:'发送',exact:true}).evaluate(e=>{e.click();e.click();});await page.getByText('请补充需要登记、复核和归档的步骤。',{exact:true}).waitFor();assert.deepEqual(await counts(page),{invokes:1,messages:1,confirms:0});await assertBusinessAlerts(page);checks.push('single message/call under double click and retained clarification');
  await input(page,'登记 → 复核 → 归档');await page.getByRole('button',{name:'发送',exact:true}).click();await page.getByRole('button',{name:'查看变更提案',exact:true}).click();
  let dialog=page.getByRole('dialog');await dialog.getByText('变更后',{exact:true}).waitFor();assert.equal((await page.evaluate(()=>window.phase1BusinessFixture.readBusiness())).revision,1);checks.push('generated proposal displayed without Draft mutation');
  await dialog.getByText('修改流程与业务要求',{exact:true}).click();await dialog.getByLabel('节点 3',{exact:true}).fill('复核资料');assert(await dialog.getByRole('button',{name:'接受变更',exact:true}).isDisabled());
  await dialog.getByRole('button',{name:'接受变更',exact:true}).evaluate(e=>e.click());assert.equal((await counts(page)).confirms,0);assert.equal((await page.evaluate(()=>window.phase1BusinessFixture.readBusiness())).revision,1);checks.push('pending edits cannot accept the old proposal');
  await dialog.getByRole('button',{name:'重新生成方案',exact:true}).evaluate(e=>{e.click();e.click();});await page.getByRole('dialog').waitFor({state:'hidden'});
  await page.getByRole('button',{name:'查看变更提案',exact:true}).click();dialog=page.getByRole('dialog');await dialog.getByText(/复核资料/).first().waitFor();assert.deepEqual(await counts(page),{invokes:3,messages:3,confirms:0});
  const visible=await dialog.innerText();assert(!/\b[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}\b/i.test(visible));checks.push('one revised generation and customer review without internal UUIDs');
  await dialog.getByRole('button',{name:'接受变更',exact:true}).click();await dialog.waitFor({state:'hidden'});const saved=await page.evaluate(()=>window.phase1BusinessFixture.readBusiness());assert.equal(saved.revision,2);assert(saved.blueprint.workflow.nodes.some(n=>n.name==='复核资料'));assert.equal((await counts(page)).confirms,1);checks.push('explicit confirmation retains the revised Draft');
  const expectedMissing=['登记 · 待确认业务角色','复核资料 · 待确认业务角色','归档 · 待确认业务角色'];
  assert.deepEqual(saved.blueprint.requirements.map(r=>({kind:r.kind,description:r.description,confirmed:r.confirmed})),expectedMissing.map(description=>({kind:'business_role',description,confirmed:true})));
  assert.deepEqual(saved.blueprint.bindings,[]);
  const readiness=await page.evaluate(()=>window.phase1BusinessFixture.readReadiness());assert.equal(readiness.test_ready,false);assert.equal(readiness.production_ready,false);
  assert.deepEqual(readiness.facts.filter(f=>f.state==='MissingDependency').map(f=>f.detail),expectedMissing);
  await page.getByRole('alert').filter({hasText:'所需资源尚未就绪'}).waitFor();await assertBusinessAlerts(page,expectedMissing);
  checks.push('declared role gaps are factual, visible and never executable; no external capability inferred');
  await page.screenshot({path:path.join(out,'confirmed.png'),fullPage:true});await page.close();

  const invalid=await pageFor(browser);await choose(invalid);await input(invalid,'验证稳定资源身份',true);await invalid.evaluate(()=>{window.phase1BusinessFixture.invalidResourceId=true;});
  await invalid.getByRole('button',{name:'发送',exact:true}).click();
  await invalid.getByRole('alert').filter({hasText:'需要稳定平台 ID，不能使用预览或外部身份'}).waitFor();
  await assert.rejects(()=>assertBusinessAlerts(invalid),/Unexpected business errors/);
  assert.deepEqual(await counts(invalid),{invokes:1,messages:1,confirms:0});checks.push('injected invalid stable ID remains visible and fails the normal acceptance guard');await invalid.close();

  const stale=await pageFor(browser);await choose(stale);await input(stale,'不应调用',true);await stale.evaluate(()=>{window.phase1BusinessFixture.ready=false;});await stale.getByRole('button',{name:'发送',exact:true}).click();await stale.getByText(/此模型尚未满足调用条件/).first().waitFor();assert.deepEqual(await counts(stale),{invokes:0,messages:0,confirms:0});checks.push('current qualification revoked before send blocks all writes');await stale.close();
  for(const mode of ['loss','rejectInvoke']){
    const failing=await pageFor(browser);await choose(failing);await input(failing,'保留说明',true);await failing.evaluate(key=>{window.phase1BusinessFixture[key]=true;},mode);await failing.getByRole('button',{name:'发送',exact:true}).click();await failing.getByRole('alert').filter({hasText:/说明已保存，但尚未确认模型调用结果/}).waitFor();
    const before=await counts(failing);assert.equal(before.invokes,1);await failing.getByRole('button',{name:'读取分析状态',exact:true}).click();assert.equal((await counts(failing)).invokes,1);checks.push(mode+' retains input history and status reads never resend');await failing.close();
  }
  assert.deepEqual(errors,[]);assert.deepEqual(blocked,[]);
  const report={status:'PASS',fixture_only:true,real_API_requests:0,provider_requests:0,source_CA_verified:true,checks,errors,blocked};fs.writeFileSync(path.join(out,'report.json'),JSON.stringify(report,null,2));console.log(JSON.stringify(report));
 }finally{await browser.close();}
})().catch(e=>{fs.writeFileSync(path.join(out,'failure.txt'),String(e.stack));console.error(e.message);process.exitCode=1;});
