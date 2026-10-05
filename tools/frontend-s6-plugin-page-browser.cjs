// Actual App with public HTTP transport doubles; no real SSO, credentials or model calls.
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const assert=require('node:assert/strict');
const {spawn,execFileSync}=require('node:child_process');
const {createHash,randomUUID}=require('node:crypto');
const fs=require('node:fs'),path=require('node:path'),net=require('node:net');
const port=Number(process.env.S6_PLUGIN_BROWSER_PORT);
assert(Number.isInteger(port)&&port>1024&&port<65536&&![40840,43320,5173,8000,55432].includes(port));
const root=path.resolve(__dirname,'..'),origin='http://127.0.0.1:'+port;
const id=n=>'a6700000-0000-4000-8000-'+String(n).padStart(12,'0');
const run='browser-'+Date.now()+'-'+randomUUID().slice(0,8),evidence=path.join(root,'.local','s6-plugin-page-20261005',run);
async function main(){
 await new Promise((resolve,reject)=>{const probe=net.createServer();probe.once('error',reject);probe.listen({host:'127.0.0.1',port,exclusive:true},()=>probe.close(resolve));});
 fs.mkdirSync(evidence,{recursive:true});
 const env=Object.fromEntries(Object.entries(process.env).filter(([key])=>!key.startsWith('VITE_')));
 const server=spawn(process.execPath,['node_modules/vite/bin/vite.js','--config','tests/s6-attachment-vite.config.ts','--host','127.0.0.1','--port',String(port),'--strictPort'],{cwd:path.join(root,'apps/web'),env:{...env,VITE_DATA_MODE:'mock',VITE_MODE_BUSINESSES:'api'},windowsHide:true,stdio:['ignore','pipe','pipe']});
 let log='',browser;server.stdout.on('data',chunk=>log+=chunk);server.stderr.on('data',chunk=>log+=chunk);
 const git=args=>execFileSync('git',args,{cwd:root,encoding:'utf8'}).trim();
 const files=git(['ls-files','--cached','--others','--exclude-standard','apps/web','tools/frontend-s6-plugin-page-browser.cjs','pnpm-lock.yaml']).split(/\r?\n/).filter(Boolean);
 const result={boundary:'PUBLIC_UI_HTTP_TRANSPORT_DOUBLE',head:git(['rev-parse','HEAD']),checks:[],sourceHashes:Object.fromEntries(files.map(file=>[file,createHash('sha256').update(fs.readFileSync(path.join(root,file))).digest('hex')]))};
 try{
  let ready=false;for(let attempt=0;attempt<40;attempt++){try{ready=(await fetch(origin+'/tests/s6-plugin-page-fixture.html')).ok;}catch{}if(ready)break;await new Promise(resolve=>setTimeout(resolve,250));}assert(ready);
  browser=await chromium.launch({channel:'msedge',headless:true});const context=await browser.newContext({viewport:{width:1448,height:1086},reducedMotion:'reduce'});
  await context.route('**/*',route=>{const url=new URL(route.request().url());if(url.origin!==origin)return route.abort();if(url.pathname==='/api/v1/access/session')return route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({subject_id:id(1),subject_type:'human',policy_version:1})});return route.continue();});
  const page=await context.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));page.setDefaultTimeout(15000);

  const base=origin+'/tests/s6-plugin-page-fixture.html';
  await page.goto(base);await page.getByRole('heading',{name:'当前草稿精确依赖',exact:true}).waitFor();
  assert.match(await page.locator('body').innerText(),/A 精确版本冲突/);assert.match(await page.locator('body').innerText(),/other-version/);assert.match(await page.locator('body').innerText(),/合成验证/);
  await page.screenshot({path:path.join(evidence,'B12-exact-dependencies.png'),fullPage:true});result.checks.push('typed exact references / duplicate shared paths / server conflict / synthetic origin');
  await page.getByRole('button',{name:'查看版本差异',exact:true}).click();let dialog=page.getByRole('dialog',{name:'业务版本与差异',exact:true});await dialog.getByText('插件配置',{exact:true}).waitFor();
  for(const label of ['插件配置','触发配置','SLA / 日历','通知配置','指标定义','视图定义']){const row=dialog.getByRole('row').filter({has:page.getByText(label,{exact:true})});assert.match(await row.innerText(),/已变化/);}
  assert.match(await dialog.getByRole('row').filter({has:page.getByText('Dependency Snapshot',{exact:true})}).innerText(),/plugin .*other-version/);assert.match(await dialog.getByRole('row').filter({has:page.getByText('Business Rule',{exact:true})}).innerText(),/未变化/);
  assert.match(await dialog.innerText(),/enabled = false/);assert.match(await dialog.innerText(),/limit = 0/);assert.match(await dialog.innerText(),/Asia\/Shanghai/);assert.match(await dialog.innerText(),/calendar-2/);
  await page.screenshot({path:path.join(evidence,'B18-configuration-diff.png'),fullPage:true});await dialog.getByRole('button',{name:'检查业务发布条件',exact:true}).scrollIntoViewIfNeeded();await page.screenshot({path:path.join(evidence,'B18-dependency-snapshot.png'),fullPage:true});assert(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth));result.checks.push('six complete configuration sections / same-count change / false-zero / exact reference');
  await page.keyboard.press('Escape');await dialog.waitFor({state:'hidden'});
  await page.getByRole('button',{name:'查看固定快照',exact:true}).click();dialog=page.getByRole('dialog');await dialog.getByRole('heading',{name:'固定快照精确依赖',exact:true}).waitFor();assert.match(await dialog.innerText(),/calendar-1/);await dialog.getByRole('button',{name:'关闭',exact:true}).last().click();result.checks.push('immutable captured configuration and dependencies / modal escape and close');
  await page.evaluate(()=>{const f=window.pluginPageFixture;f.failVersions=true;f.recheck();});await page.getByText(/503/).first().waitFor();await page.getByRole('button',{name:'查看版本差异',exact:true}).click();dialog=page.getByRole('dialog');await dialog.getByText(/503/).waitFor();assert(!/初始草稿/.test(await dialog.innerText()));
  await page.evaluate(()=>window.pluginPageFixture.failVersions=false);await dialog.getByRole('button',{name:'重新加载',exact:true}).evaluate(button=>{button.click();button.click();});await dialog.getByText('插件配置',{exact:true}).waitFor();await page.keyboard.press('Escape');result.checks.push('failed version GET is not empty history / explicit duplicate read retry / no writes');
  await page.evaluate(()=>{const f=window.pluginPageFixture;f.loseDependencies=true;f.recheck();});await page.waitForFunction(()=>!document.body.innerText.includes('当前草稿精确依赖'));await page.getByRole('alert').first().waitFor();assert(!/A 精确版本冲突/.test(await page.locator('body').innerText()));result.checks.push('lost dependency response clears stale success and shows error');
  await page.evaluate(()=>{const f=window.pluginPageFixture;f.loseDependencies=false;f.holdVersions=true;f.holdDependencies=true;f.recheck();});await page.waitForFunction(()=>window.pluginPageFixture.pending.length>=2);
  await page.evaluate(other=>{const f=window.pluginPageFixture;f.holdVersions=false;f.holdDependencies=false;history.pushState({},'',location.pathname+'?business='+other);window.dispatchEvent(new PopStateEvent('popstate'));},id(2));await page.getByText('B 精确版本冲突',{exact:true}).first().waitFor();await page.evaluate(()=>window.pluginPageFixture.release());await page.getByRole('button',{name:'查看版本差异',exact:true}).click();dialog=page.getByRole('dialog');await dialog.getByText('插件配置',{exact:true}).waitFor();assert(!/证据业务 A|A 精确版本冲突/.test(await page.locator('body').innerText()));await page.keyboard.press('Escape');result.checks.push('business navigation discards late version and readiness responses');
  await page.evaluate(()=>{const f=window.pluginPageFixture;f.stale=true;f.recheck();});await page.getByText(/业务修订已变化/).first().waitFor();assert.equal(await page.getByRole('heading',{name:'当前草稿精确依赖',exact:true}).count(),0);result.checks.push('revision changed during inspection fails closed');
  await page.evaluate(()=>{const f=window.pluginPageFixture;f.stale=false;f.empty=true;f.recheck();});await page.getByText('没有精确依赖引用。',{exact:true}).first().waitFor();result.checks.push('successful empty dependencies remain distinct from failed reads');
  await page.evaluate(()=>{const f=window.pluginPageFixture;f.deny=true;f.recheck();});await page.getByText(/403/).first().waitFor();assert.equal(await page.getByRole('heading',{name:'当前草稿精确依赖',exact:true}).count(),0);assert(!/other-version|B 精确版本冲突/.test(await page.locator('body').innerText()));result.checks.push('identity generation and current denial remove prior protected evidence');
  assert((await page.evaluate(()=>window.pluginPageFixture.calls)).every(call=>call.method==='GET'));assert.deepEqual(errors,[]);result.status='PASS';
 }catch(error){result.status='FAIL';result.error=String(error);if(browser){const failed=browser.contexts()[0]?.pages()[0];if(failed){await failed.screenshot({path:path.join(evidence,'failure.png'),fullPage:true});fs.writeFileSync(path.join(evidence,'failure.txt'),await failed.locator('body').innerText());}}throw error;}
 finally{fs.writeFileSync(path.join(evidence,'result.json'),JSON.stringify(result,null,2));if(browser)await browser.close();server.kill();fs.writeFileSync(path.join(evidence,'server.log'),log);console.log(JSON.stringify({evidence,status:result.status,checks:result.checks}));}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
