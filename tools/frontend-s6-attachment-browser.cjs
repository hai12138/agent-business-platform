// Actual App with public HTTP transport doubles; no real SSO, credentials or model calls.
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const assert=require('node:assert/strict');
const {spawn,execFileSync}=require('node:child_process');
const {createHash,randomUUID}=require('node:crypto');
const fs=require('node:fs'),path=require('node:path'),net=require('node:net');
const port=Number(process.env.S6_ATTACHMENT_BROWSER_PORT);
assert(Number.isInteger(port)&&port>1024&&port<65536&&![40840,43320,5173,8000,55432].includes(port));
const root=path.resolve(__dirname,'..'),origin='http://127.0.0.1:'+port;
const id=n=>'a6600000-0000-4000-8000-'+String(n).padStart(12,'0');
const run='browser-'+Date.now()+'-'+randomUUID().slice(0,8),evidence=path.join(root,'.local','s6-attachment-20261005',run);
async function main(){
 await new Promise((resolve,reject)=>{const probe=net.createServer();probe.once('error',reject);probe.listen({host:'127.0.0.1',port,exclusive:true},()=>probe.close(resolve));});
 fs.mkdirSync(evidence,{recursive:true});
 const git=args=>execFileSync('git',args,{cwd:root,encoding:'utf8'}).trim();
 const files=git(['ls-files','--cached','--others','--exclude-standard','apps/web','tools/frontend-s6-attachment-browser.cjs','pnpm-lock.yaml']).split(/\r?\n/).filter(file=>file&&file!=='apps/web/node_modules'&&!file.startsWith('apps/web/node_modules/'));
 const result={boundary:'PUBLIC_UI_HTTP_TRANSPORT_DOUBLE',head:git(['rev-parse','HEAD']),checks:[],sourceHashes:Object.fromEntries(files.map(file=>[file,createHash('sha256').update(fs.readFileSync(path.join(root,file))).digest('hex')]))};
 const env=Object.fromEntries(Object.entries(process.env).filter(([key])=>!key.startsWith('VITE_')));
 const server=spawn(process.execPath,['node_modules/vite/bin/vite.js','--config','tests/s6-attachment-vite.config.ts','--host','127.0.0.1','--port',String(port),'--strictPort'],{cwd:path.join(root,'apps/web'),env:{...env,VITE_DATA_MODE:'mock'},windowsHide:true,stdio:['ignore','pipe','pipe']});
 let log='',browser;server.stdout.on('data',chunk=>log+=chunk);server.stderr.on('data',chunk=>log+=chunk);
 try{
  let ready=false;for(let attempt=0;attempt<40;attempt++){try{ready=(await fetch(origin+'/tests/s6-attachment-fixture.html')).ok;}catch{}if(ready)break;await new Promise(resolve=>setTimeout(resolve,250));}assert(ready);
  const executablePath=process.env.CHROME_EXECUTABLE;
  browser=await chromium.launch({headless:true,...(executablePath?{executablePath}:{channel:'msedge'})});
  result.browserVersion=browser.version();result.browserSelection=executablePath?'explicit CHROME_EXECUTABLE':'msedge';
  const context=await browser.newContext({viewport:{width:1448,height:1086},reducedMotion:'reduce'});
  await context.route('**/*',route=>new URL(route.request().url()).origin===origin?route.continue():route.abort());
  const page=await context.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));page.setDefaultTimeout(15000);

  const base=origin+'/tests/s6-attachment-fixture.html?conversation='+id(2);
  await page.goto(base);await page.getByRole('button',{name:'会话附件',exact:true}).click();
  let dialog=page.getByRole('dialog',{name:'会话附件',exact:true});
  await dialog.getByLabel('选择会话附件').setInputFiles({name:'browser.txt',mimeType:'text/plain',buffer:Buffer.from('browser note')});
  await dialog.getByRole('button',{name:'上传文件',exact:true}).click();await dialog.getByRole('button',{name:'核实附件回执',exact:true}).waitFor();
  assert.equal(await dialog.getByRole('button',{name:'上传文件',exact:true}).count(),0);
  await page.screenshot({path:path.join(evidence,'upload-unknown.png'),fullPage:true});
  await page.reload();await page.getByRole('button',{name:'会话附件',exact:true}).click();dialog=page.getByRole('dialog');
  await dialog.getByRole('button',{name:'核实附件回执',exact:true}).click();await dialog.getByLabel('附件用途').waitFor();
  assert.equal((await page.evaluate(()=>window.attachmentFixture.state.calls)).filter(call=>call.path==='/files'&&call.method==='POST').length,1);
  result.checks.push('upload reply loss / full reload / receipt only / no second upload');
  await dialog.getByLabel('附件用途').fill('浏览器用途');await dialog.getByRole('button',{name:'确认关联当前会话',exact:true}).click();await dialog.getByRole('button',{name:'核实附件回执',exact:true}).waitFor();
  const saved=await page.evaluate(()=>Object.entries(sessionStorage).filter(([key])=>key.startsWith('abp.attachment.')).map(([,value])=>value).join(''));
  assert(!saved.includes('browser note')&&!saved.includes('浏览器用途')&&!saved.includes('browser.txt'));
  await dialog.getByRole('button',{name:'关闭',exact:true}).last().click();
  await page.evaluate(other=>{history.pushState({},'',location.pathname+'?conversation='+other);window.dispatchEvent(new PopStateEvent('popstate'));},id(3));
  await page.getByRole('button',{name:'会话附件',exact:true}).click();dialog=page.getByRole('dialog');await dialog.getByRole('button',{name:'上传文件',exact:true}).waitFor();assert.equal(await dialog.getByRole('button',{name:'核实附件回执',exact:true}).count(),0);
  await page.goto(base);await page.getByRole('button',{name:'会话附件',exact:true}).click();dialog=page.getByRole('dialog');await dialog.getByRole('button',{name:'核实附件回执',exact:true}).click();await dialog.getByRole('button',{name:'撤销关联',exact:true}).waitFor();
  assert.equal((await page.evaluate(()=>window.attachmentFixture.state.rows)).length,1);
  result.checks.push('association reply loss / original context navigation isolation / recovered same association');
  const downloadPromise=page.waitForEvent('download');await dialog.getByRole('button',{name:'下载原文件',exact:true}).click();const download=await downloadPromise;await download.saveAs(path.join(evidence,'downloaded-note.txt'));assert.equal(fs.readFileSync(path.join(evidence,'downloaded-note.txt'),'utf8'),'browser note');
  result.checks.push('authenticated contextual original-byte download');
  await page.setViewportSize({width:390,height:844});await page.goto(base+'&mobile=1');await page.getByRole('button',{name:'会话附件',exact:true}).click();dialog=page.getByRole('dialog');await dialog.getByText('浏览器用途',{exact:true}).waitFor();await page.screenshot({path:path.join(evidence,'h5-attachment.png'),fullPage:true});
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1));result.checks.push('H5 same retained attachment identity / bounded viewport');
  await dialog.getByRole('button',{name:'撤销关联',exact:true}).click();await dialog.getByRole('button',{name:'取消',exact:true}).click();assert.equal((await page.evaluate(()=>window.attachmentFixture.state.calls)).filter(call=>call.path.endsWith('/remove')).length,0);
  await dialog.getByRole('button',{name:'撤销关联',exact:true}).click();await page.evaluate(()=>window.attachmentFixture.loseRemove=true);await dialog.getByRole('button',{name:'确认撤销关联',exact:true}).click();await dialog.getByRole('button',{name:'核实附件回执',exact:true}).waitFor();await dialog.getByRole('button',{name:'核实附件回执',exact:true}).click();await dialog.getByRole('cell',{name:'已撤销',exact:true}).waitFor();
  assert.equal((await page.evaluate(()=>window.attachmentFixture.state.calls)).filter(call=>call.path.endsWith('/remove')).length,1);result.checks.push('removal confirmation cancel / lost response recovery / no duplicate mutation');
  await page.evaluate(()=>window.attachmentFixture.revision=2);await dialog.getByRole('button',{name:'关闭',exact:true}).last().click();await page.getByRole('button',{name:'会话附件',exact:true}).click();dialog=page.getByRole('dialog');
  await dialog.getByLabel('选择会话附件').setInputFiles({name:'cancel.txt',mimeType:'text/plain',buffer:Buffer.from('cancel note')});await page.evaluate(()=>window.attachmentFixture.loseUpload=false);await dialog.getByRole('button',{name:'上传文件',exact:true}).click();await dialog.getByLabel('附件用途').waitFor();assert.equal(await page.evaluate(()=>JSON.parse(Object.entries(sessionStorage).find(([key,value])=>key.startsWith('abp.attachment.')&&value)[1]).revision),2);await dialog.getByRole('button',{name:'取消关联',exact:true}).click();await dialog.getByRole('button',{name:'上传文件',exact:true}).waitFor();assert.equal((await page.evaluate(()=>window.attachmentFixture.state.rows)).length,1);assert.equal(Object.keys(await page.evaluate(()=>window.attachmentFixture.state.files)).length,2);result.checks.push('fresh conversation revision on reopen / cancel retains File without association');
  await page.evaluate(()=>{window.attachmentFixture.revoked=true;window.attachmentFixture.changed();});await page.getByText(/403/).first().waitFor();assert.equal(await page.getByText('浏览器用途',{exact:true}).count(),0);assert.equal(await page.getByRole('dialog').count(),0);result.checks.push('identity generation and current revocation clear protected UI');
  const calls=await page.evaluate(()=>window.attachmentFixture.state.calls);assert(!calls.some(call=>/knowledge|model|provider|ingestion/.test(call.path)));assert.deepEqual(errors,[]);result.status='PASS';
 }catch(error){result.status='FAIL';result.error=String(error);throw error;}
 finally{fs.writeFileSync(path.join(evidence,'result.json'),JSON.stringify(result,null,2));if(browser)await browser.close();server.kill();fs.writeFileSync(path.join(evidence,'server.log'),log);console.log(JSON.stringify({evidence,status:result.status,checks:result.checks}));}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
