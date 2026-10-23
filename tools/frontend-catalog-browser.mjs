import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
import {buildSilentRenewalApp,createSilentRenewalHarness} from './frontend-silent-renewal-harness.mjs';
import {createCatalogScenario} from './catalog-browser-fixture.mjs';

export async function openCatalog(app,viewport){
 const scenario=createCatalogScenario(),h=await createSilentRenewalHarness(app,{scenario});
 try{
  if(viewport)await h.page.setViewportSize(viewport);
  await h.page.goto(h.origin+scenario.spaPaths[0],{waitUntil:'domcontentloaded'});
  await h.page.getByRole('heading',{name:'模型与出域策略依赖',exact:true}).waitFor();
  await h.page.locator('.topbar-profile').getByText('fixture-user-one',{exact:true}).waitFor();
  return {h,scenario,page:h.page};
 }catch(error){await h.close();throw error;}
}
export async function picker(page,kind='模型'){
 await page.getByRole('button',{name:'选择已有'+kind,exact:true}).click();
 const dialog=page.getByRole('dialog',{name:'选择已有'+kind,exact:true});
 await dialog.getByRole('radio').first().waitFor();return dialog;
}
export function cleanCatalog(h,rejected=0){
 const s=h.snapshot();assert.equal(s.errors.page,0);assert.equal(s.errors.route,0);assert.equal(s.errors.clock,0);
 assert(s.errors.console<=rejected);assert.deepEqual(s.blocked,{external:0,unknown:0,websocket:0});
 assert.equal(s.fixture.counts.unknown,0);assert.equal(s.fixture.counts.rejected,rejected);assert.equal(s.fixture.pendingHolds,0);
 return s;
}
export async function basicCatalog(app){
 const {h,scenario,page}=await openCatalog(app);
 try{
  let dialog=await picker(page);assert.equal(await dialog.locator(':checked').count(),0);
  assert(await dialog.getByRole('button',{name:'确认绑定',exact:true}).isDisabled());
  await dialog.getByRole('textbox',{name:'搜索模型名称',exact:true}).fill('不存在');await dialog.getByRole('button',{name:'搜索已有资源',exact:true}).click();
  await dialog.getByText('暂无可选资源',{exact:true}).waitFor();await dialog.getByRole('button',{name:'取消',exact:true}).click();
  assert.equal(scenario.snapshot().attempts,0);
  for(const [kind,index] of [['模型',0],['出域策略',1]]){
   dialog=await picker(page,kind);assert.equal(await dialog.locator(':checked').count(),0);
   await dialog.getByRole('radio').first().check();await dialog.getByRole('button',{name:'确认绑定',exact:true}).click();
   await h.until(()=>scenario.snapshot().writes===index+1);await dialog.waitFor({state:'hidden'});
   const selected=scenario.catalogs[index?'data_egress_policy':'model'][0];
   await page.getByText('当前绑定：'+selected.id+' · 修订 '+selected.version,{exact:true}).waitFor();
  }
  const snapshot=cleanCatalog(h),result=scenario.snapshot();assert.equal(result.attempts,2);assert.equal(result.revision,4);
  assert(result.reads[scenario.base+'/dependencies']>=2);assert(result.reads[scenario.base+'/readiness']>=2);
  return {status:'PASS_WITH_LIMITATIONS',browser:snapshot.browser,playwright:snapshot.playwright,scenario:result,checks:['production App and strict decoder','no preselection','search and cancel zero writes','two explicit exact bindings','readback with readiness and dependencies'],realSupplierCalls:0,humanVisualApproval:false};
 }finally{await h.close();}
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
 try{const app=await buildSilentRenewalApp();console.log(JSON.stringify({...await basicCatalog(app),build:app.summary},null,2));}
 catch(error){console.error(error);process.exitCode=1;}
}
