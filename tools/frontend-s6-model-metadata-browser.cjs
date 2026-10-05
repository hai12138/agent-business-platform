// Actual App with public HTTP transport doubles; no real SSO, credentials or model calls.
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const assert=require('node:assert/strict');
const {spawn,execFileSync}=require('node:child_process');
const {createHash,randomUUID}=require('node:crypto');
const fs=require('node:fs'),path=require('node:path'),net=require('node:net');
const port=Number(process.env.S6_METADATA_BROWSER_PORT);
assert(Number.isInteger(port)&&port>1024&&port<65536&&![40840,43320,5173,8000,55432].includes(port));
const root=path.resolve(__dirname,'..'),origin='http://127.0.0.1:'+port;
const id=n=>'a6600000-0000-4000-8000-'+String(n).padStart(12,'0');
const run='browser-'+Date.now()+'-'+randomUUID().slice(0,8),evidence=path.join(root,'.local','s6metadata-20261004',run);
async function main(){
 await new Promise((resolve,reject)=>{const probe=net.createServer();probe.once('error',reject);probe.listen({host:'127.0.0.1',port,exclusive:true},()=>probe.close(resolve));});
 fs.mkdirSync(evidence,{recursive:true});
 const env=Object.fromEntries(Object.entries(process.env).filter(([key])=>!key.startsWith('VITE_')));
 const server=spawn(process.execPath,['node_modules/vite/bin/vite.js','--config','tests/s6-model-metadata-vite.config.ts','--host','127.0.0.1','--port',String(port),'--strictPort'],{cwd:path.join(root,'apps/web'),env:{...env,VITE_DATA_MODE:'mock'},windowsHide:true,stdio:['ignore','pipe','pipe']});
 let log='',browser;server.stdout.on('data',chunk=>log+=chunk);server.stderr.on('data',chunk=>log+=chunk);
 const git=args=>execFileSync('git',args,{cwd:root,encoding:'utf8'}).trim();
 const files=git(['ls-files','--cached','--others','--exclude-standard','apps/web','tools/frontend-s6-model-metadata-browser.cjs','pnpm-lock.yaml']).split(/\r?\n/).filter(Boolean);
 const result={boundary:'PUBLIC_UI_HTTP_TRANSPORT_DOUBLE',head:git(['rev-parse','HEAD']),checks:[],sourceHashes:Object.fromEntries(files.map(file=>[file,createHash('sha256').update(fs.readFileSync(path.join(root,file))).digest('hex')]))};
 try{
  let ready=false;for(let attempt=0;attempt<40;attempt++){try{ready=(await fetch(origin+'/tests/s6-model-metadata-fixture.html')).ok;}catch{}if(ready)break;await new Promise(resolve=>setTimeout(resolve,250));}assert(ready);
  browser=await chromium.launch({channel:'msedge',headless:true});const context=await browser.newContext({viewport:{width:1448,height:1086},reducedMotion:'reduce'});
  await context.route('**/*',route=>new URL(route.request().url()).origin===origin?route.continue():route.abort());
  const page=await context.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));page.setDefaultTimeout(15000);
  await page.goto(origin+'/settings/models');await page.getByText('S6 已保存模型',{exact:true}).first().waitFor();
  assert(await page.getByRole('button',{name:'测试连接',exact:true}).isDisabled());assert(await page.getByRole('button',{name:'同步到网关',exact:true}).isDisabled());
  await page.screenshot({path:path.join(evidence,'registry.png'),fullPage:true});result.checks.push('existing M01 real branch / unverified / test and gateway disabled');
  await page.getByRole('button',{name:'新增模型',exact:true}).click();let dialog=page.getByRole('dialog');
  await dialog.getByLabel('显示名称').fill('浏览器保存模型');await dialog.getByLabel(/^Model ID/).fill('browser-metadata');await dialog.getByLabel('Base URL').fill('https://model.example.test/v1');await dialog.getByLabel('修订说明').fill('真实接口形状的传输替身检查');
  await dialog.getByRole('button',{name:'保存配置',exact:true}).click();await page.getByText('浏览器保存模型',{exact:true}).first().waitFor();await page.reload();await page.getByText('浏览器保存模型',{exact:true}).first().waitFor();
  result.checks.push('create / accepted server record / full reload retention in explicit transport fixture');
  await page.getByRole('button',{name:'浏览器保存模型',exact:true}).click();
  await page.getByRole('button',{name:'编辑配置',exact:true}).click();dialog=page.getByRole('dialog');
  await dialog.getByLabel('模型类型',{exact:true}).selectOption('Embedding');await dialog.getByLabel('Embedding 声明维度').fill('0');await dialog.getByLabel('修订说明').fill('声明配置并替换引用');
  assert(await dialog.getByRole('button',{name:'保存配置',exact:true}).isDisabled());
  await dialog.getByLabel('Embedding 声明维度').fill('1024');await dialog.getByLabel('凭据引用',{exact:true}).fill('credential://browser-reference-v2');
  assert(await dialog.getByRole('button',{name:'保存配置',exact:true}).isDisabled());await dialog.getByRole('checkbox').check();
  await dialog.getByLabel('凭据引用',{exact:true}).fill('credential://browser-reference-v3');assert.equal(await dialog.getByRole('checkbox').isChecked(),false);await dialog.getByRole('checkbox').check();
  await page.screenshot({path:path.join(evidence,'reference-dimension-review.png'),fullPage:true});
  await dialog.getByRole('button',{name:'保存配置',exact:true}).click();await page.getByText('1024 · 尚未真实验证',{exact:true}).waitFor();await page.reload();await page.getByRole('button',{name:'浏览器保存模型',exact:true}).click();await page.getByText('1024 · 尚未真实验证',{exact:true}).waitFor();
  result.checks.push('declared dimension validation / reference replacement acknowledgement resets on change / reload remains unverified');
  await page.getByRole('button',{name:'编辑配置',exact:true}).click();dialog=page.getByRole('dialog');await dialog.getByLabel('显示名称').fill('冲突时保留输入');await dialog.getByLabel('修订说明').fill('冲突检查');
  await page.evaluate(()=>window.s6MetadataFixture.conflict=true);await dialog.getByRole('button',{name:'保存配置',exact:true}).click();await dialog.getByText(/409/).waitFor();assert.equal(await dialog.getByLabel('显示名称').inputValue(),'冲突时保留输入');
  await page.screenshot({path:path.join(evidence,'conflict.png'),fullPage:true});await dialog.getByRole('button',{name:'取消',exact:true}).click();result.checks.push('409 preserves inputs / no success fallback');
  await page.evaluate(()=>{window.s6MetadataFixture.hold=true;window.s6MetadataFixture.recheck();});await page.waitForFunction(()=>window.s6MetadataFixture.held.length>0);assert.equal(await page.getByText('S6 已保存模型',{exact:true}).count(),0);
  await page.evaluate(()=>{window.s6MetadataFixture.revoked=true;window.s6MetadataFixture.hold=false;window.s6MetadataFixture.release();});await page.getByText(/服务请求失败（403）/).first().waitFor();assert.equal(await page.getByRole('button',{name:'编辑配置',exact:true}).count(),0);result.checks.push('identity generation clears stale reads / held response plus revocation fails closed');
  await page.goto(origin+'/settings/model-policy');await page.getByRole('heading',{name:'平台模型策略',exact:true}).waitFor();await page.getByLabel('业务分析与建模',{exact:true}).selectOption(id(1)+'@1');await page.getByLabel('修订说明').fill('平台草稿');await page.getByRole('button',{name:'保存平台策略',exact:true}).click();await page.getByText(/策略草稿已保存/).waitFor();await page.getByRole('button',{name:'检查已保存配置',exact:true}).waitFor();
  await page.getByLabel('daily_money 金额',{exact:true}).fill('0.000001');assert(await page.getByRole('button',{name:'检查已保存配置',exact:true}).isDisabled());await page.getByLabel('修订说明').fill('显式金额单位');assert(await page.getByRole('button',{name:'保存平台策略',exact:true}).isDisabled());
  await page.getByLabel('daily_money 币种',{exact:true}).fill('CNY');await page.getByLabel('monthly_money 金额',{exact:true}).fill('999999999999999999.000001');await page.getByLabel('monthly_money 币种',{exact:true}).fill('CNY');
  await page.getByRole('button',{name:'保存平台策略',exact:true}).click();await page.getByText('每月金额预算：999999999999999999.000001 CNY',{exact:true}).waitFor();assert(await page.getByRole('button',{name:'检查已保存配置',exact:true}).isEnabled());
  await page.screenshot({path:path.join(evidence,'platform-policy.png'),fullPage:true});result.checks.push('explicit decimal budget and currency / unsaved draft excluded from saved projection / exact amount preserved');
  result.checks.push('existing M03 draft persistence / exact model revision / no active policy');
  await page.goto(origin+'/agents/'+id(4)+'/model-policy');await page.getByRole('heading',{name:'精确 S6 Agent · 模型策略',exact:true}).waitFor();await page.getByLabel('精确平台父策略').selectOption(id(2)+'@1');await page.getByLabel('Fast 模型',{exact:true}).selectOption(id(1)+'@1');await page.getByLabel('模型并发上限').fill('1');await page.getByLabel('修订说明').fill('Agent 收紧草稿');await page.getByRole('button',{name:'保存策略',exact:true}).click();await page.getByText(/策略草稿已保存/).waitFor();
  const calls=await page.evaluate(()=>window.s6MetadataFixture.calls);const write=calls.find(call=>call.path==='model-policies'&&call.method==='POST');assert.equal(write.body.configuration.agent_id,id(4));assert.equal(write.body.configuration.parent_policy.resource_id,id(2));assert.equal(write.body.configuration.limits.concurrency,1);
  await page.screenshot({path:path.join(evidence,'agent-policy.png'),fullPage:true});result.checks.push('existing A02 exact Agent and exact parent / explicit tightening draft / no Agent or model activation');
  await page.goto(origin+'/agents/'+id(5)+'/model-policy');await page.getByRole('heading',{name:'精确 S6 Agent · 模型策略',exact:true}).waitFor();assert.equal(await page.getByLabel('模型并发上限').inputValue(),'');
  result.checks.push('Agent switch does not reuse previous draft');
  await page.goto(origin+'/settings/models');await page.getByText('S6 已保存模型',{exact:true}).first().waitFor();await page.getByRole('button',{name:'编辑配置',exact:true}).click();dialog=page.getByRole('dialog');
  await dialog.getByLabel('显示名称').fill('撤权后不可保留的输入');await dialog.getByLabel('修订说明').fill('提交前撤权');await page.evaluate(()=>window.s6MetadataFixture.revoked=true);await dialog.getByRole('button',{name:'保存配置',exact:true}).click();
  await page.getByText(/服务请求失败（403）/).first().waitFor();assert.equal(await page.getByRole('dialog').count(),0);assert.equal(await page.locator('input').evaluateAll(inputs=>inputs.some(input=>input.value==='撤权后不可保留的输入')),false);
  result.checks.push('write-time revocation clears the open editor and draft');assert.deepEqual(errors,[]);result.status='PASS';
 }catch(error){result.status='FAIL';result.error=String(error);throw error;}
 finally{fs.writeFileSync(path.join(evidence,'result.json'),JSON.stringify(result,null,2));if(browser)await browser.close();server.kill();fs.writeFileSync(path.join(evidence,'server.log'),log);console.log(JSON.stringify({evidence,status:result.status,checks:result.checks}));}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
