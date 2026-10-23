import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {buildSilentRenewalApp} from './frontend-silent-renewal-harness.mjs';
import {openCatalog,picker,cleanCatalog} from './frontend-catalog-browser.mjs';
const evidence=process.env.CATALOG_EVIDENCE_DIR;
assert(evidence&&path.isAbsolute(evidence)&&fs.statSync(evidence).isDirectory(),'explicit private evidence directory');
const results=[];
async function shot(page,name,box){
 assert(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1),'page fits viewport');
 assert(await box.evaluate(node=>node.scrollWidth<=node.clientWidth+1),'catalog content wraps');
 await box.scrollIntoViewIfNeeded();await page.clock.runFor(100);
 const target=path.join(evidence,name+'.png');assert(!fs.existsSync(target),'preserve existing evidence');
 await page.screenshot({path:target,fullPage:false,animations:'disabled'});
}
async function bound(page,scenario,kind='model'){
 const selected=scenario.catalogs[kind][0];await page.getByText('当前绑定：'+selected.id+' · 修订 '+selected.version,{exact:true}).waitFor();
}
async function keyboardRenewal(app){
 const {h,scenario,page}=await openCatalog(app,{width:1448,height:1086});
 try{
  const dialog=await picker(page),query=dialog.getByRole('textbox',{name:'搜索模型名称',exact:true});
  await query.fill('业务分析');await query.press('Enter');await dialog.getByRole('radio').waitFor();
  assert.equal(await dialog.locator(':checked').count(),0);assert.equal(scenario.snapshot().attempts,0);
  const radio=dialog.getByRole('radio');await radio.focus();await page.keyboard.press('Space');assert(await radio.isChecked());
  const node=await radio.elementHandle(),before=h.snapshot().fixture.counts.refreshes;
  await h.advance(300000);assert(h.snapshot().fixture.counts.refreshes>before);
  assert(await node.evaluate(el=>el.isConnected&&el.checked),'same selected DOM survives renewal');
  assert.equal(await query.inputValue(),'业务分析');assert.equal(scenario.snapshot().attempts,0);
  await shot(page,'desktop-selected-renewed',dialog);
  const hold=h.control.holdNext('after',{method:'POST',path:'/api/v1'+scenario.base+'/bindings'});
  try{
   await dialog.getByRole('button',{name:'确认绑定',exact:true}).dblclick();await hold.started;
   assert.equal(scenario.snapshot().attempts,1);assert.equal(scenario.snapshot().writes,1);
   assert(await dialog.locator('footer').getByRole('button',{name:'关闭',exact:true}).isDisabled());
  }finally{hold.release();}
  await dialog.waitFor({state:'hidden'});await bound(page,scenario);cleanCatalog(h);
  results.push({case:'keyboard-search-selection-renewal-double-click',status:'PASS',...scenario.snapshot()});
 }finally{await h.close();}
}
async function conflict(app){
 const {h,scenario,page}=await openCatalog(app);
 try{
  let dialog=await picker(page);await dialog.getByRole('radio').first().check();scenario.nextBind('conflict');
  await dialog.getByRole('button',{name:'确认绑定',exact:true}).click();
  await dialog.getByText('业务或资源版本已变化，请读取当前业务后重新选择。',{exact:true}).waitFor();
  assert.equal(scenario.snapshot().writes,0);assert(await dialog.getByRole('button',{name:'确认绑定',exact:true}).isDisabled());
  await dialog.getByRole('button',{name:'读取当前业务',exact:true}).click();await dialog.waitFor({state:'hidden'});
  dialog=await picker(page);assert.equal(await dialog.locator(':checked').count(),0);
  await dialog.getByRole('radio').first().check();await dialog.getByRole('button',{name:'确认绑定',exact:true}).click();
  await dialog.waitFor({state:'hidden'});await bound(page,scenario);assert.equal(scenario.snapshot().attempts,2);assert.equal(scenario.snapshot().writes,1);
  cleanCatalog(h,1);results.push({case:'409-read-current-and-explicit-reselection',status:'PASS',...scenario.snapshot()});
 }finally{await h.close();}
}
async function unknown(app){
 const {h,scenario,page}=await openCatalog(app,{width:390,height:844});
 try{
  let dialog=await picker(page,'出域策略');await dialog.getByRole('radio').check();
  await shot(page,'narrow-egress-selected',dialog);scenario.nextBind('unknown');
  await dialog.getByRole('button',{name:'确认绑定',exact:true}).click();
  await dialog.getByText('绑定结果未知，请读取当前业务核查；不会自动重发。',{exact:true}).waitFor();
  assert.equal(scenario.snapshot().attempts,1);assert.equal(scenario.snapshot().writes,1);
  assert(await dialog.getByRole('button',{name:'确认绑定',exact:true}).isDisabled());await shot(page,'narrow-unknown',dialog);
  await dialog.locator('footer').getByRole('button',{name:'关闭',exact:true}).click();await dialog.waitFor({state:'hidden'});
  await page.getByText('上次绑定结果待核查。',{exact:false}).waitFor();
  await page.getByRole('button',{name:'选择已有出域策略',exact:true}).click();
  dialog=page.getByRole('dialog',{name:'选择已有出域策略',exact:true});
  assert(await dialog.getByRole('button',{name:'搜索已有资源',exact:true}).isDisabled());
  assert(await dialog.getByRole('button',{name:'确认绑定',exact:true}).isDisabled());
  await dialog.getByRole('button',{name:'读取当前业务',exact:true}).click();await dialog.waitFor({state:'hidden'});await bound(page,scenario,'data_egress_policy');
  assert.equal(scenario.snapshot().attempts,1);assert.equal(scenario.snapshot().writes,1);
  await shot(page,'narrow-readback',page.locator('.business-catalog-binding').first());
  cleanCatalog(h,1);results.push({case:'unknown-single-write-close-reopen-readback-no-resend',status:'PASS',...scenario.snapshot()});
 }finally{await h.close();}
}
async function lateIdentity(app){
 const {h,scenario,page}=await openCatalog(app);
 try{
  const hold=h.control.holdNext('after',{method:'GET',path:'/api/v1'+scenario.base+'/resources/model'});
  try{
   await page.getByRole('button',{name:'选择已有模型',exact:true}).click();await hold.started;
   const refreshes=h.snapshot().fixture.counts.refreshes;h.control.nextLogin('human2');h.control.nextRefresh('human2');
   for(let elapsed=0;elapsed<301000&&h.snapshot().fixture.counts.refreshes===refreshes;elapsed+=1000)await page.clock.runFor(1000);
   assert.equal(h.snapshot().fixture.counts.refreshes,refreshes+1);
   await page.locator('.topbar-profile').getByText('fixture-user-two',{exact:true}).waitFor();
  }finally{hold.release();}
  await page.getByRole('dialog',{name:'选择已有模型',exact:true}).waitFor({state:'hidden'});
  await h.advance(1000);assert.equal(scenario.snapshot().attempts,0);
  assert.equal(await page.getByRole('button',{name:'确认绑定',exact:true}).count(),0);
  const rejected=h.snapshot().fixture.requests.filter(r=>r.status===403);
  const denied=['/businesses',...['resources/data_source','resources/business_role','resources/enterprise_capability','resources/knowledge_asset','proposals','revisions','versions'].map(s=>scenario.base+'/'+s)];
  assert.deepEqual(rejected.map(r=>r.method+' '+r.path).sort(),denied.map(p=>'GET /api/v1'+p).sort());
  cleanCatalog(h,8);results.push({case:'late-search-after-Human-change-no-selection-or-write',status:'PASS',...scenario.snapshot()});
 }finally{await h.close();}
}
try{
 const app=await buildSilentRenewalApp();
 for(const run of [keyboardRenewal,conflict,unknown,lateIdentity]){await run(app);console.log(JSON.stringify(results.at(-1)));}
 const result={status:'PASS_WITH_LIMITATIONS',cases:results,build:app.summary,realSupplierCalls:0,humanVisualApproval:false};
 fs.writeFileSync(path.join(evidence,'result.json'),JSON.stringify(result,null,2)+'\n',{flag:'wx',mode:0o600});
}catch(error){console.error(error);process.exitCode=1;}
