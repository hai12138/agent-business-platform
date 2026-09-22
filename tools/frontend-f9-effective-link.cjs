const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
async function main(){
 const evidence=path.resolve('.local/frontend-f9/effective-final');fs.mkdirSync(evidence,{recursive:true});
 const browser=await chromium.launch({channel:'msedge',headless:true}),context=await browser.newContext({viewport:{width:1448,height:1086},reducedMotion:'reduce'}),page=await context.newPage();
 try{
  await page.goto('http://127.0.0.1:5173/agents/agent1/model-policy?effective=1');
  await page.getByRole('heading',{name:'生效模型策略',exact:true}).waitFor();
  await page.getByRole('columnheader',{name:'最终生效',exact:true}).waitFor();
  assert.equal(await page.getByRole('spinbutton').count(),0);
  const tableBottom=await page.getByRole('table').evaluate(table=>table.getBoundingClientRect().bottom);assert.ok(tableBottom<=1086,'Effective policy table must remain in first viewport, not displaced by raw snapshot JSON');
  await page.screenshot({path:path.join(evidence,'M13-effective.png')});
  console.log('PASS R10 existing route query opens readonly M13 effective projection');
  const before=await page.evaluate(async()=>{const {platform}=await import('/src/data/service.ts');return [await platform.get('agents','agent1'),await platform.get('deployments','deploy1')];});
  await page.getByRole('button',{name:'查看覆盖冲突示例',exact:true}).click();const conflict=page.getByRole('dialog',{name:'Draft Revision 冲突',exact:true});await conflict.waitFor();await conflict.getByText(/独立合成冲突示例/).waitFor();await conflict.getByRole('button',{name:'比较版本差异',exact:true}).click();await conflict.getByRole('columnheader',{name:'当前未保存输入',exact:true}).waitFor();await page.screenshot({path:path.join(evidence,'M13-G02-conflict-example.png')});await conflict.getByRole('button',{name:'返回继续编辑',exact:true}).click();
  await page.getByRole('button',{name:'查看配额超限示例',exact:true}).click();const quota=page.getByRole('dialog',{name:'配额与排队超时 · 独立合成示例',exact:true});await quota.waitFor();await quota.getByText('模型尚未执行，业务 Action 未发生。',{exact:true}).waitFor();await page.screenshot({path:path.join(evidence,'M13-G03-quota-example.png')});await quota.getByRole('button',{name:'返回稍后重试',exact:true}).click();
  const after=await page.evaluate(async()=>{const {platform}=await import('/src/data/service.ts');return [await platform.get('agents','agent1'),await platform.get('deployments','deploy1')];});assert.deepEqual(after,before);console.log('PASS M13 opens shared G02/G03 synthetic feedback without changing Agent or Deployment facts');
  await page.goto('http://127.0.0.1:5173/agents/agent1-draft/model-policy');const priority=page.getByRole('textbox',{name:'优先级',exact:true});await priority.waitFor();assert.equal(await priority.inputValue(),'标准');assert.equal(await priority.getAttribute('readonly'),'');await page.getByText('独立合成展示配置，不参与模型调度或发布门禁。',{exact:true}).waitFor();await page.screenshot({path:path.join(evidence,'A02-policy.png'),fullPage:true});console.log('PASS A02 priority remains explicitly readonly synthetic display, not scheduling configuration');
 }finally{await context.close();await browser.close();}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
