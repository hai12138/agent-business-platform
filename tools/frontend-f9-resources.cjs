// Browser-visible workflows using the approved existing browser runtime.
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
async function main(){
 const browser=await chromium.launch({channel:'msedge',headless:true});
 const folder=path.resolve('.local/frontend-f9/resources-qa');fs.mkdirSync(folder,{recursive:true});
 const failures=[],errors=[];
 try{
  const page=await browser.newPage({viewport:{width:1448,height:1086},reducedMotion:'reduce'});
  page.on('pageerror',error=>errors.push(error.message));
  const goto=async route=>{await page.goto('http://127.0.0.1:5173'+route);await page.waitForLoadState('networkidle');};
  const shot=async name=>{await page.evaluate(()=>window.scrollTo(0,0));return page.screenshot({path:path.join(folder,name+'.png'),fullPage:true});};
  const check=async(name,fn)=>{try{await fn();console.log('PASS '+name);}catch(error){failures.push(name+': '+error.message);console.error('FAIL '+name+': '+error.message);await shot('failure-'+failures.length);}};
  await check('formal knowledge tabs and generated-only requirements',async()=>{
   await goto('/resources/knowledge');await shot('K01-center');await page.getByRole('tab',{name:'知识需求',exact:true}).click();await page.getByRole('heading',{name:'知识需求',exact:true}).waitFor();assert.equal(await page.getByRole('button',{name:/新增知识需求|创建知识需求|编辑知识需求/}).count(),0);await shot('K02-requirements');
  });
  await check('upload requires explicit verification before publish',async()=>{
   await goto('/resources/knowledge');await page.getByRole('button',{name:'新建知识库',exact:true}).click();const dialog=page.getByRole('dialog',{name:'新建知识库',exact:true});
   await dialog.getByLabel('知识库名称').fill('F9 验证知识库');await dialog.getByLabel('说明',{exact:true}).fill('公开界面流程验证');await dialog.getByLabel('向量模型').selectOption('model2');await dialog.getByLabel('访问范围').selectOption({label:'采购专员'});await shot('K06-create');await dialog.getByRole('button',{name:'创建知识库',exact:true}).click();await page.getByRole('heading',{level:1,name:'F9 验证知识库'}).waitFor();
   await page.getByRole('button',{name:'上传文档',exact:true}).click();const upload=page.getByRole('dialog',{name:'上传知识文档'});await upload.getByLabel('知识文档').setInputFiles({name:'public-guide.txt',mimeType:'text/plain',buffer:Buffer.from('资源验证说明：供应商准入需要有效材料，资料有效期必须核实。')});await shot('K04-upload');await upload.getByRole('button',{name:'保存为知识草稿'}).click();await page.getByText('待检索验证',{exact:true}).waitFor();assert.equal(await page.getByRole('button',{name:'发布草稿版本'}).isDisabled(),true);await shot('K10-index-ready');
   await page.getByRole('button',{name:'检索测试',exact:true}).click();await page.getByRole('textbox',{name:'验证问题'}).fill('供应商准入');await page.getByRole('button',{name:'运行检索'}).click();await page.getByRole('button',{name:'定位原文'}).waitFor();const confirm=page.getByRole('button',{name:'确认本次检索验证'});assert.equal(await confirm.isDisabled(),true);await shot('K13-retrieval');
   for(const name of ['已核对需求内容覆盖与来源引用','已核对所选版本有效期','已核对当前业务访问权限'])await page.getByRole('checkbox',{name}).check();await confirm.click();await page.getByRole('button',{name:'发布草稿版本'}).waitFor();assert.equal(await page.getByRole('button',{name:'发布草稿版本'}).isEnabled(),true);await shot('K11-verified');await page.getByRole('button',{name:'发布草稿版本'}).click();await shot('K16-publish');await page.getByRole('dialog',{name:'发布知识版本确认'}).getByRole('button',{name:'确认发布知识版本'}).click();await page.getByRole('button',{name:'查看业务知识需求'}).waitFor();await shot('K12-published');
  });
  await check('new database discovers a testable Enterprise draft',async()=>{
   await goto('/resources/data-sources');await shot('I01-sources');await page.getByRole('button',{name:'添加数据库',exact:true}).click();const dialog=page.getByRole('dialog',{name:'添加数据库'});
   for(const [label,value]of [['数据源名称','F9 测试数据源'],['主机 / 端口','example.test:5432'],['数据库名称','preview'],['发现范围','public.asset'],['凭据引用','credential://preview/source']])await dialog.getByLabel(label).fill(value);await shot('I04-database');await dialog.getByRole('button',{name:'保存数据源'}).click();await page.getByRole('heading',{name:'F9 测试数据源',exact:true}).waitFor();await page.getByRole('tab',{name:'能力发现',exact:true}).click();await page.getByRole('heading',{name:'数据库能力发现'}).waitFor();await shot('I05-discovery');await page.getByRole('button',{name:/提交 \d+ 项 Candidate Review/}).click();await page.getByText(/已登记 1 项 Candidate Contract/).waitFor();
   await page.getByRole('button',{name:'编辑字段映射'}).click();await page.getByRole('heading',{name:'能力契约与字段映射'}).waitFor();assert.match(await page.getByRole('main').innerText(),/查询 asset/);await page.getByRole('button',{name:'预览转换结果'}).click();await page.getByRole('button',{name:'运行映射验证'}).click();await page.getByText(/正常响应字段映射：PASS/).waitFor();await shot('I09-mapping');
  });
  await check('API document import preserves Business gap context and creates candidates',async()=>{
   await goto('/resources/capabilities?import=api&business=biz1&node=review&gap=read-status');
   const dialog=page.getByRole('dialog',{name:'导入 API 文档与能力发现'});
   await dialog.getByLabel('数据源名称').fill('F9 文档 API');await dialog.getByLabel('Base URL').fill('https://api.example.test');await dialog.getByLabel('凭据引用').fill('credential://preview/api');
   const document={openapi:'3.0.0',paths:{'/status':{get:{summary:'F9 读取状态',responses:{'200':{content:{'application/json':{schema:{type:'object',required:['id'],properties:{id:{type:'string',example:'record-1'}}}}}}}}}}};
   await dialog.getByLabel('OpenAPI JSON / YAML 文档').setInputFiles({name:'api.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(document))});await dialog.getByText('F9 读取状态',{exact:true}).waitFor();await shot('I02-api-import');await dialog.getByRole('button',{name:'保存候选能力'}).click();const receipt=page.getByRole('dialog',{name:'操作反馈'});await receipt.getByText('候选能力已登记',{exact:true}).waitFor();await receipt.getByRole('button',{name:'关闭',exact:true}).last().click();await page.getByRole('button',{name:'F9 读取状态',exact:true}).waitFor();assert.match(await page.getByRole('main').innerText(),/Business biz1.*review.*read-status/);
  });
  await check('published knowledge settings enter a new draft in the same context',async()=>{
   await goto('/resources/knowledge/knowledge1');await page.getByRole('button',{name:'编辑知识库与访问范围'}).click();const dialog=page.getByRole('dialog',{name:'知识库设置与访问权限'});await dialog.waitFor();assert.match(await dialog.getByLabel('修改版本').inputValue(),/draft/);await shot('K14-settings');await dialog.getByRole('button',{name:'取消',exact:true}).click();await page.getByRole('button',{name:'添加网页 / FAQ'}).click();const source=page.getByRole('dialog',{name:'网页与 FAQ 知识来源'});await source.getByLabel('来源名称').fill('F9 FAQ');await source.getByLabel('FAQ 问题').fill('如何验证资料？');await source.getByLabel('FAQ 答案').fill('需核对引用和有效期。');await shot('K15-source');await source.getByRole('button',{name:'保存来源草稿'}).click();await page.getByText('F9 FAQ',{exact:true}).first().waitFor();
  });
  await check('referenced connection deletion fails closed',async()=>{
   await goto('/resources/data-sources');await page.getByRole('button',{name:'企业 ERP API',exact:true}).click();await page.getByRole('button',{name:'查看停用与删除影响'}).click();const dialog=page.getByRole('dialog',{name:'删除数据源 · 影响分析'});await dialog.getByRole('button',{name:'删除（存在引用）'}).waitFor();assert.equal(await dialog.getByRole('button',{name:'删除（存在引用）'}).isDisabled(),true);await shot('I03-impact');await dialog.getByRole('button',{name:'取消',exact:true}).click();
  });
  await check('knowledge binding requires all explicit confirmations',async()=>{
   await goto('/resources/requirements');await page.getByRole('button',{name:'绑定',exact:true}).first().click();const dialog=page.getByRole('dialog',{name:'绑定知识库版本'});await dialog.getByRole('radio').first().check();assert.equal(await dialog.getByRole('button',{name:'确认绑定版本'}).isDisabled(),true);await shot('K03-binding');await dialog.getByRole('button',{name:'取消',exact:true}).click();
  });
  await check('regression success is Test Ready only',async()=>{
   await goto('/testing');await shot('T01-workspace');await page.getByRole('button',{name:'修改信息'}).click();const dialog=page.getByRole('dialog',{name:'Mock 对话参数修改'});await shot('T06-parameters');await dialog.getByRole('button',{name:'取消',exact:true}).click();await page.getByRole('button',{name:'运行回归测试',exact:true}).click();await page.getByRole('button',{name:'查看通过结果'}).waitFor();await shot('T04-run');await page.locator('button:enabled').filter({hasText:'查看通过结果'}).waitFor();assert.equal(await page.getByRole('button',{name:'查看通过结果'}).isEnabled(),true);await page.getByRole('button',{name:'查看通过结果'}).click();await page.getByText('Test Ready',{exact:true}).waitFor();await shot('T02-ready');assert.match(await page.getByRole('main').innerText(),/Production Ready.*PROD Binding/);
  });
  await check('plugin and asset are inspection registries',async()=>{
   await goto('/resources/plugins');await shot('I14-plugins');assert.equal(await page.getByRole('button',{name:/新增|发布资源/}).count(),0);await goto('/resources/assets');await shot('I15-assets');assert.equal(await page.getByRole('button',{name:/新增|发布资源/}).count(),0);
  });
  assert.deepEqual(errors,[]);if(failures.length)throw new Error(failures.join('\n'));
 }finally{await browser.close();}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
