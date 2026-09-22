// Public browser operations and public Business service only; isolated Mock context.
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const assert=require('node:assert/strict');const fs=require('node:fs');const path=require('node:path');
async function main(){
 const browser=await chromium.launch({channel:'msedge',headless:true});const context=await browser.newContext({viewport:{width:1448,height:1086},reducedMotion:'reduce'});
 const page=await context.newPage(),errors=[],checks=[];page.on('pageerror',error=>errors.push(error.message));page.setDefaultTimeout(10000);
 const folder=path.resolve('.local/frontend-f9/business-filters');fs.mkdirSync(folder,{recursive:true});
 const pass=message=>{checks.push(message);console.log('PASS '+message);};
 try{
  await page.goto('http://127.0.0.1:5173/businesses');await page.waitForLoadState('networkidle');
  assert.deepEqual(await page.getByRole('columnheader').allTextContents(),['业务名称','当前版本','建模事实','准备状态','能力','知识','集成','关联 Agent','最近更新']);
  assert.equal(await page.locator('.table-scroll').evaluate(element=>element.scrollWidth>element.clientWidth+1),false);pass('all nine formal columns visible without horizontal clipping');
  await page.getByRole('button',{name:'筛选',exact:true}).click();
  const owner=page.getByRole('combobox',{name:'业务负责人',exact:true}),sort=page.getByRole('combobox',{name:'业务排序',exact:true}),keyword=page.getByRole('textbox',{name:'搜索业务',exact:true}),pagination=page.getByRole('navigation',{name:'分页',exact:true});
  await owner.selectOption('合成预览审核人');await sort.selectOption('name');
  await pagination.getByText('共 1 条',{exact:true}).waitFor();assert.equal(await page.locator('tbody tr').count(),1);
  await page.locator('tbody').getByRole('link',{name:'采购业务 · 发布候选',exact:true}).waitFor();pass('owner scopes the current Business result');
  await keyword.fill('不存在的业务');await pagination.getByText('共 0 条',{exact:true}).waitFor();assert.equal(await page.locator('tbody tr').count(),0);pass('keyword and owner combine; empty result is not stale data');
  await page.getByRole('button',{name:'重置筛选',exact:true}).click();assert.equal(await owner.inputValue(),'');assert.equal(await keyword.inputValue(),'');assert.equal(await sort.inputValue(),'updated-desc');pass('reset clears filters and restores default order');
  await page.screenshot({path:path.join(folder,'B01-G05-default.png')});
  // Setup uses the already-public approved Mock service, not storage/private state.
  await page.evaluate(async()=>{const {businessWorkspace}=await import('/src/data/business-workspace.ts');for(const letter of 'ABCDEFGHI')await businessWorkspace.start('G05 列表测试 '+letter,'提交申请 → 审核申请');});
  await page.reload();await page.waitForLoadState('networkidle');await page.getByRole('button',{name:'筛选',exact:true}).click();
  await keyword.fill('G05 列表测试');await pagination.getByText('共 9 条',{exact:true}).waitFor();assert.equal(await page.locator('tbody tr').count(),8);
  await pagination.getByRole('button',{name:'下一页',exact:true}).click();await pagination.getByText('2 / 2',{exact:true}).waitFor();assert.equal(await page.locator('tbody tr').count(),1);pass('pagination counts the filtered result before slicing');
  await sort.selectOption('name');await pagination.getByText('1 / 2',{exact:true}).waitFor();assert.deepEqual(await page.locator('tbody td:first-child a').allTextContents(),['G05 列表测试 A','G05 列表测试 B','G05 列表测试 C','G05 列表测试 D','G05 列表测试 E','G05 列表测试 F','G05 列表测试 G','G05 列表测试 H']);pass('name sort is visible and returns to page one');
  await pagination.getByRole('button',{name:'下一页',exact:true}).click();await keyword.fill('G05 列表测试 I');await pagination.getByText('1 / 1',{exact:true}).waitFor();assert.equal(await page.locator('tbody tr').count(),1);pass('keyword change resets a later page');
  await keyword.fill('G05 列表测试');await pagination.getByRole('button',{name:'下一页',exact:true}).click();await page.getByRole('tab',{name:/^草稿 /}).click();await pagination.getByText('1 / 2',{exact:true}).waitFor();pass('status change resets a later page');
  await pagination.getByRole('button',{name:'下一页',exact:true}).click();await owner.selectOption('合成预览审核人');await pagination.getByText('共 0 条',{exact:true}).waitFor();await pagination.getByText('1 / 1',{exact:true}).waitFor();pass('owner change resets page and retains keyword/status constraints');
  await page.getByRole('button',{name:'重置筛选',exact:true}).click();await pagination.getByRole('button',{name:'上一页',exact:true}).waitFor();assert.equal(await pagination.getByRole('button',{name:'上一页',exact:true}).isDisabled(),true);assert.equal(await owner.inputValue(),'');assert.equal(await keyword.inputValue(),'');assert.equal(await sort.inputValue(),'updated-desc');assert.equal(await page.getByRole('tab',{name:/^全部 /}).getAttribute('aria-selected'),'true');pass('reset restores all filters, default order and first page');
  await page.screenshot({path:path.join(folder,'B01-G05-reset.png')});assert.deepEqual(errors,[]);assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>window.innerWidth),false);pass('no page error or horizontal overflow at formal desktop viewport');
  fs.writeFileSync(path.join(folder,'report.json'),JSON.stringify({checks,errors,viewport:{width:1448,height:1086}},null,2));
 }finally{await context.close();await browser.close();}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
