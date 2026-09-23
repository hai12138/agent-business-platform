/** Visible S4 catalog -> real API/PG/REST test worker. External OIDC alone is synthetic. */
import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import fs from 'node:fs';
import net from 'node:net';
import path from 'node:path';
import {createRequire} from 'node:module';
import {fileURLToPath} from 'node:url';
import {setTimeout as delay} from 'node:timers/promises';
const require=createRequire(import.meta.url),root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..');
const port=18084,origin='http://127.0.0.1:'+port;
const folder=path.join(root,'.local','s4-browser',new Date().toISOString().replaceAll(/[:.]/g,'-'));
const frontend=path.join(folder,'frontend');
const environment=Object.fromEntries(Object.entries(process.env).filter(([key])=>!/^(PLATFORM_|KEYCLOAK_|VITE_|PG)/i.test(key)));
const python=path.join(root,'apps','api','.venv',process.platform==='win32'?'Scripts/python.exe':'bin/python');
let server,browser;const checks=[],errors=[];
function pass(value){checks.push(value);console.log('PASS '+value);}
async function run(command,args,options){const child=spawn(command,args,{windowsHide:true,stdio:'inherit',...options});await new Promise((resolve,reject)=>{child.once('error',reject);child.once('exit',code=>code===0?resolve():reject(new Error('Command failed: '+code)));});}
async function poll(read,predicate,label){for(let i=0;i<120;i++){const value=await read();if(predicate(value))return value;await delay(250);}throw new Error('Deadline: '+label);}
async function main(){
 assert(process.argv.includes('--create-disposable-db'),'Explicit creation of a separate disposable database required');
 const dsn=new URL(process.env.S1_TEST_DATABASE_URL??'missing:');
 assert.deepEqual([dsn.protocol,dsn.hostname,dsn.port,dsn.pathname,dsn.username,dsn.search,dsn.hash],['postgresql:','127.0.0.1','55432','/s1_identity_test','s1_identity_test','','']);
 const probe=net.createServer();await new Promise((resolve,reject)=>{probe.once('error',reject);probe.listen(port,'127.0.0.1',resolve);});await new Promise(resolve=>probe.close(resolve));
 fs.mkdirSync(folder,{recursive:true});
 const vite=path.join(path.dirname(require.resolve('vite/package.json',{paths:[path.join(root,'apps','web')]})),'bin','vite.js');
 await run(process.execPath,[vite,'build','--outDir',frontend],{cwd:path.join(root,'apps','web'),env:{...environment,VITE_DATA_MODE:'hybrid',VITE_MODE_CAPABILITIES:'api',VITE_MODE_DATA_SOURCES:'api',VITE_API_BASE_URL:'',VITE_OIDC_ISSUER:origin+'/synthetic-oidc',VITE_OIDC_CLIENT_ID:'access-browser-public',VITE_OIDC_ALLOW_LOOPBACK:'true'}});
 server=spawn(python,['tests/capability_browser_server.py','--create-disposable-db','--frontend-dir',frontend,'--port',String(port)],{cwd:path.join(root,'apps','api'),env:{...environment,PYTHONPATH:path.join(root,'apps','api')},windowsHide:true,stdio:['ignore','pipe','pipe']});
 server.stdout.on('data',chunk=>process.stdout.write(chunk));server.stderr.on('data',chunk=>process.stderr.write(chunk));
 await poll(async()=>{if(server.exitCode!==null)throw new Error('S4 fixture exited');try{return (await fetch(origin+'/__access_harness/status',{signal:AbortSignal.timeout(1000)})).ok;}catch{return false;}},Boolean,'fixture startup');
 const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
 browser=await chromium.launch({channel:'chrome',headless:true});
 async function actor(subject){
  const page=await browser.newPage({viewport:{width:1448,height:1086},reducedMotion:'reduce'});
  page.setDefaultTimeout(12000);page.on('pageerror',error=>errors.push(error.message));
  await page.goto(origin+'/login?returnTo='+encodeURIComponent('/resources/capabilities'));
  await page.getByRole('button',{name:'使用企业单点登录',exact:true}).click();
  await page.getByRole('button',{name:'Continue as synthetic '+subject,exact:true}).click();
  await page.waitForURL(url=>url.pathname==='/resources/capabilities');return page;
 }
 const page=await actor('reader');
 await page.getByRole('button',{name:'浏览器真实记录查询',exact:true}).click();
 assert.equal(await page.getByRole('button',{name:'创建采购订单',exact:true}).count(),0);
 await page.screenshot({path:path.join(folder,'I08-real-registry.png')});
 pass('Real authorized catalog replaces neither identity nor unrelated preview modules');
 let submissions=0;
 page.on('request',request=>{if(request.method()==='POST'&&/\/versions\/\d+\/tests$/.test(new URL(request.url()).pathname))submissions++;});
 await page.getByRole('button',{name:'运行 TEST 契约测试',exact:true}).click();
 const dialog=page.getByRole('dialog',{name:'TEST 契约测试确认',exact:true});
 await dialog.getByText('这是真实 TEST 调用，不是模拟预览',{exact:true}).waitFor();
 await dialog.getByRole('textbox',{name:'测试输入 JSON',exact:true}).fill('{"query_id":"browser-42"}');
 await page.screenshot({path:path.join(folder,'I08-real-test-confirmation.png')});
 await dialog.getByRole('button',{name:'确认运行 TEST 测试',exact:true}).click();
 await dialog.getByRole('button',{name:'刷新测试回执',exact:true}).waitFor();
 assert.equal(await dialog.getByRole('textbox',{name:'测试输入 JSON',exact:true}).isDisabled(),true);
 await poll(async()=>{await dialog.getByRole('button',{name:'刷新测试回执',exact:true}).click();return dialog.innerText();},text=>text.includes('TEST 已通过，尚未发布'),'actual REST test result');
 assert.match(await dialog.innerText(),/verified-fixture-record/);assert.equal(submissions,1);
 await page.screenshot({path:path.join(folder,'I08-real-test-passed.png')});
 pass('Explicit confirmation -> one durable request -> actual controlled REST read -> verified receipt; refresh is read-only');
 await dialog.getByRole('button',{name:'关闭',exact:true}).last().click();
 await page.getByRole('button',{name:'浏览器真实记录查询',exact:true}).waitFor();
 assert.equal(await page.getByText('Review',{exact:true}).count(),2);
 pass('Passing a test does not automatically attach evidence, Publish or bind a Business');
 await page.getByRole('button',{name:'编辑动作输入输出映射',exact:true}).click();
 await page.getByRole('textbox',{name:'来源字段 1',exact:true}).waitFor();
 assert.equal(await page.getByRole('textbox',{name:'来源字段 1',exact:true}).inputValue(),'raw');
 const mappingWrites=[];
 page.on('request',request=>{if(['POST','PUT'].includes(request.method()))mappingWrites.push({url:request.url(),body:request.postData()});});
 await page.getByRole('textbox',{name:'第三方返回样例',exact:true}).fill('{"raw":" browser-local-sample "}');
 await page.getByRole('combobox',{name:'字段转换 1',exact:true}).selectOption('去除首尾空格');
 await page.getByRole('button',{name:'运行映射验证',exact:true}).click();
 await page.getByText('本地样例映射检查完成；未调用 Provider，未保存 TEST 证据。',{exact:true}).waitFor();
 assert.equal(mappingWrites.length,0);
 await page.getByRole('button',{name:'保存契约草稿',exact:true}).click();
 await page.getByText('契约草稿已保存；生产版本不受影响。',{exact:true}).waitFor();
 assert.equal(mappingWrites.length,2);
 assert.equal(mappingWrites.some(request=>request.body.includes('browser-local-sample')),false);
 await page.reload();
 // Existing S1 access tokens are memory-only: reload requires explicit login, not token storage.
 await page.getByText('服务请求失败（401）',{exact:true}).waitFor();
 const returnTo=new URL(page.url()).pathname;
 await page.goto(origin+'/login?returnTo='+encodeURIComponent(returnTo));
 await page.getByRole('button',{name:'使用企业单点登录',exact:true}).click();
 await page.getByRole('button',{name:'Continue as synthetic reader',exact:true}).click();
 await page.waitForURL(url=>url.pathname===returnTo);
 await page.getByRole('textbox',{name:'来源字段 1',exact:true}).waitFor();
 assert.equal(await page.getByRole('combobox',{name:'字段转换 1',exact:true}).inputValue(),'去除首尾空格');
 assert.equal(await page.getByRole('textbox',{name:'第三方返回样例',exact:true}).inputValue(),'{}');
 await page.screenshot({path:path.join(folder,'I09-real-mapping.png')});
 pass('Pinned mapping -> local sample validation without writes -> explicit immutable binding/contract save -> durable reload; sample not uploaded');
 assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
 const denied=await actor('unauthorized');
 await denied.getByText('服务请求失败（403）',{exact:true}).waitFor();
 assert.equal(await denied.getByRole('button',{name:'运行 TEST 契约测试',exact:true}).count(),0);
 await denied.screenshot({path:path.join(folder,'I08-real-denied.png')});
 pass('An unrelated Human remains denied, without preview catalog fallback');
 assert.deepEqual(errors,[]);
 fs.writeFileSync(path.join(folder,'result.json'),JSON.stringify({status:'PASS',checks,errors,evidence:'Real platform API/PostgreSQL/REST worker; only external OIDC is synthetic'},null,2));
 console.log('Evidence: '+path.relative(root,folder));
}
try{await main();}catch(error){console.error(error);process.exitCode=1;}finally{
 if(browser)await browser.close();
 if(server&&server.exitCode===null){server.kill();await new Promise(resolve=>server.once('exit',resolve));}
 // Preserve the uniquely created fixture DB and ignored evidence. Never prune other test state.
}
