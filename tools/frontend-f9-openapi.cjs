const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const assert=require('node:assert/strict');const fs=require('node:fs');const path=require('node:path');
async function main(){
 const browser=await chromium.launch({channel:'msedge',headless:true});const page=await browser.newPage({viewport:{width:1448,height:1086},reducedMotion:'reduce'});page.setDefaultTimeout(10000);
 const folder=path.resolve('.local/frontend-f9/openapi');fs.mkdirSync(folder,{recursive:true});const errors=[],providerRequests=[];
 page.on('pageerror',error=>errors.push(error.message));page.on('request',request=>{if(request.url().includes('example.test'))providerRequests.push(request.url());});
 const shot=name=>page.screenshot({path:path.join(folder,name+'.png'),fullPage:true,animations:'disabled'});
 try{
  await page.goto('http://127.0.0.1:5173/resources/capabilities?import=api&business=biz1&node=review&gap=read-status');
  const dialog=page.getByRole('dialog',{name:'导入 API 文档与能力发现'});
  await dialog.getByLabel('数据源名称').fill('独立合成 YAML API');await dialog.getByLabel('Base URL').fill('https://api.example.test');await dialog.getByLabel('凭据引用').fill('credential://preview/yaml');
  const upload=dialog.getByLabel('OpenAPI JSON / YAML 文档');
  const yaml=fs.readFileSync(path.resolve('tools/fixtures/synthetic-openapi.yaml'),'utf8');
  await upload.setInputFiles({name:'erp-openapi.yaml',mimeType:'application/yaml',buffer:Buffer.from(yaml)});
  await dialog.getByText('查询合成供应商',{exact:true}).waitFor();assert.equal(await dialog.locator('tbody tr').count(),4);
  assert.match(await dialog.innerText(),/GET \/suppliers/);assert.match(await dialog.innerText(),/POST \/purchase\/orders/);assert.match(await dialog.innerText(),/Webhook \/approval-completed/);assert.match(await dialog.innerText(),/需确认写权限/);assert.match(await dialog.innerText(),/需验证来源/);assert.match(await dialog.innerText(),/关联业务：0/);
  await shot('I02-yaml-candidates');
  await dialog.getByText('更换文档或连接配置 · 仅保存凭据引用',{exact:true}).click();await upload.setInputFiles({name:'external.yaml',mimeType:'application/yaml',buffer:Buffer.from(yaml.replaceAll('#/components/schemas/Result','https://example.test/external.json'))});
  await dialog.getByText(/禁止外部引用/).waitFor();assert.equal(await dialog.getByRole('button',{name:'保存候选能力',exact:true}).isDisabled(),true);assert.equal(await dialog.locator('tbody tr').count(),0);
  await upload.setInputFiles({name:'erp-openapi.yaml',mimeType:'application/yaml',buffer:Buffer.from(yaml)});await dialog.getByText('查询合成供应商',{exact:true}).waitFor();
  await dialog.getByRole('button',{name:'保存候选能力',exact:true}).click();const receipt=page.getByRole('dialog',{name:'操作反馈'});await receipt.getByText('候选能力已登记',{exact:true}).waitFor();await shot('I02-save-feedback');await receipt.getByRole('button',{name:'关闭',exact:true}).last().click();
  await page.getByRole('button',{name:'创建合成采购订单',exact:true}).click();await page.getByRole('button',{name:'编辑动作输入输出映射',exact:true}).click();await page.getByRole('heading',{name:'能力契约与字段映射',exact:true}).waitFor();assert.match(await page.getByLabel('请求参数样例').innerText(),/synthetic-order/);assert.match(await page.getByRole('main').innerText(),/Candidate 草稿/);await shot('I09-imported-local-ref');await page.reload();await page.getByLabel('请求参数样例').waitFor();assert.match(await page.getByLabel('请求参数样例').innerText(),/synthetic-order/);
  console.log('PASS YAML ordinary upload / 4 independent Query Action Event candidates / local refs / request sample / persisted Draft');
  console.log('PASS external reference refusal clears candidates and disables save / correction recovers');
  assert.deepEqual(providerRequests,[]);assert.deepEqual(errors,[]);console.log('PASS no provider request / no browser errors');
 }catch(error){await shot('failure');throw error;}finally{await browser.close();}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
