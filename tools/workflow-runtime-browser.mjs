/** Visible browser -> real S3 API/PG/Flowable. Only external OIDC is a synthetic fixture. */
import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import fs from 'node:fs';
import net from 'node:net';
import path from 'node:path';
import {createRequire} from 'node:module';
import {fileURLToPath} from 'node:url';
import {setTimeout as delay} from 'node:timers/promises';
const require=createRequire(import.meta.url),root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..');
const port=18083,origin='http://127.0.0.1:'+port;
const folder=path.join(root,'.local','s3-browser',new Date().toISOString().replaceAll(/[:.]/g,'-')),frontend=path.join(folder,'frontend');
const environment=Object.fromEntries(Object.entries(process.env).filter(([key])=>!/^(PLATFORM_|KEYCLOAK_|VITE_|PG)/i.test(key)));
const python=path.join(root,'apps','api','.venv',process.platform==='win32'?'Scripts/python.exe':'bin/python');
let server,worker,browser;const checks=[],errors=[];
async function run(command,args,options={}){const child=spawn(command,args,{windowsHide:true,stdio:'inherit',...options});await new Promise((resolve,reject)=>{child.once('error',reject);child.once('exit',code=>code===0?resolve():reject(new Error('Command failed: '+code)));});}
function pass(name){checks.push(name);console.log('PASS '+name);}
async function poll(read,predicate,label){for(let i=0;i<120;i++){const value=await read();if(predicate(value))return value;await delay(250);}throw new Error('Deadline: '+label);}
async function main(){
 assert(process.argv.includes('--initialize-disposable-db'),'Explicit isolated fixture reset required');
 const dsn=new URL(process.env.S1_TEST_DATABASE_URL??'missing:');
 assert.deepEqual([dsn.protocol,dsn.hostname,dsn.port,dsn.pathname,dsn.username,dsn.search,dsn.hash],['postgresql:','127.0.0.1','55432','/s1_identity_test','s1_identity_test','','']);
 assert.equal(environment.FLOWABLE_REST_URL,'http://127.0.0.1:18090/flowable-rest/service');
 const probe=net.createServer();await new Promise((resolve,reject)=>{probe.once('error',reject);probe.listen(port,'127.0.0.1',resolve);});await new Promise(resolve=>probe.close(resolve));
 fs.mkdirSync(folder,{recursive:true});
 const vite=path.join(path.dirname(require.resolve('vite/package.json',{paths:[path.join(root,'apps','web')]})),'bin','vite.js');
 await run(process.execPath,[vite,'build','--outDir',frontend],{cwd:path.join(root,'apps','web'),env:{...environment,VITE_DATA_MODE:'hybrid',VITE_MODE_WORK:'api',VITE_MODE_INSTANCES:'api',VITE_API_BASE_URL:'',VITE_OIDC_ISSUER:origin+'/synthetic-oidc',VITE_OIDC_CLIENT_ID:'access-browser-public',VITE_OIDC_ALLOW_LOOPBACK:'true'}});
 server=spawn(python,['tests/runtime_browser_server.py','--initialize-disposable-db','--frontend-dir',frontend,'--port',String(port)],{cwd:path.join(root,'apps','api'),env:{...environment,PYTHONPATH:path.join(root,'apps','api')},windowsHide:true,stdio:['ignore','pipe','pipe']});
 server.stdout.on('data',chunk=>process.stdout.write(chunk));server.stderr.on('data',chunk=>process.stderr.write(chunk));
 await poll(async()=>{if(server.exitCode!==null)throw new Error('Runtime fixture exited');try{return (await fetch(origin+'/__access_harness/status',{signal:AbortSignal.timeout(1000)})).ok;}catch{return false;}},Boolean,'fixture startup');
 worker=spawn(python,['services/workflow-adapter/worker.py','--poll'],{cwd:root,env:{...environment,PLATFORM_DATABASE_URL:environment.S1_TEST_DATABASE_URL},windowsHide:true,stdio:['ignore','pipe','pipe']});
 worker.stdout.on('data',()=>{});worker.stderr.on('data',()=>{});
 const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');browser=await chromium.launch({channel:'msedge',headless:true});
 async function actor(subject,returnTo){
  const page=await browser.newPage({viewport:{width:1448,height:1086},reducedMotion:'reduce'});page.setDefaultTimeout(12000);page.on('pageerror',e=>errors.push(e.message));let bearer='';
  page.on('request',request=>{if(request.url().startsWith(origin+'/v1/'))bearer=request.headers().authorization??bearer;});
  await page.goto(origin+'/login?returnTo='+encodeURIComponent(returnTo));
  await page.getByRole('button',{name:'使用企业单点登录',exact:true}).click();await page.getByRole('button',{name:'Continue as synthetic '+subject,exact:true}).click();
  await page.waitForURL(url=>url.pathname===returnTo.split('?')[0]);
  return {page,async get(route){const response=await fetch(origin+'/v1'+route,{headers:{Authorization:bearer}});assert.equal(response.status,200);return response.json();}};
 }
 const admin=await actor('admin','/testing');
 await poll(()=>admin.get('/workflow-deployments'),r=>r.items.some(d=>d.ready),'TEST deployment');
 await admin.page.getByRole('button',{name:'刷新部署',exact:true}).click();
 await admin.page.getByRole('checkbox',{name:'确认以当前身份在 TEST 启动该固定版本',exact:true}).check();
 const invalid=admin.page.waitForResponse(r=>r.url()===origin+'/v1/business-instances'&&r.request().method()==='POST');
 await admin.page.getByRole('button',{name:'确认提交',exact:true}).click();assert.equal((await invalid).status(),422);
 await admin.page.getByRole('textbox',{name:'核对说明',exact:true}).fill('浏览器初始说明');
 await admin.page.getByLabel('核对时间',{exact:true}).fill('2026-09-23T09:30:00+08:00');
 pass('Known input rejection keeps the TEST form editable for a separately confirmed correction');
 await admin.page.getByRole('checkbox',{name:'确认以当前身份在 TEST 启动该固定版本',exact:true}).check();
 const started=admin.page.waitForResponse(r=>r.url()===origin+'/v1/business-instances'&&r.request().method()==='POST');
 await admin.page.getByRole('button',{name:'确认提交',exact:true}).click();const command=await (await started).json();
 await poll(()=>admin.get('/runtime-commands/'+command.id),r=>r.state==='succeeded','instance start');
 await admin.page.getByRole('button',{name:'读取处理回执',exact:true}).click();await admin.page.getByRole('link',{name:'查看业务实例',exact:true}).click();
 await admin.page.getByRole('heading',{name:'业务信息',exact:true}).waitFor();
 await admin.page.getByRole('heading',{name:'实例已启动',exact:true}).waitFor();
 await admin.page.screenshot({path:path.join(folder,'R01-real-start.png')});
 const instance=await admin.get('/business-instances/'+command.target_id);
 const initialDetail=await admin.get('/business-instances/'+command.target_id+'/detail');
 assert.equal(initialDetail.fields.find(field=>field.label==='核对时间').value,'2026-09-23T09:30:00+08:00');
 pass('Visible datetime input preserves the explicit offset through the real public API');
 pass('Visible TEST form starts one real exact-version instance and reads its durable receipt');
 const reviewer=await actor('reader','/my-work');
 const first=await poll(()=>reviewer.get('/human-tasks'),r=>r.items.some(t=>t.node_id==='review'),'Human task observation');
 const review=first.items.find(t=>t.node_id==='review');await reviewer.page.getByRole('button',{name:'刷新',exact:true}).click();
 await reviewer.page.getByRole('button',{name:'退回补录',exact:true}).click();
 const dialog=reviewer.page.getByRole('dialog');await dialog.getByRole('checkbox').check();
 await dialog.getByRole('button',{name:'确认退回补录',exact:true}).click();await dialog.getByText('请填写处理原因',{exact:true}).waitFor();
 assert.equal((await reviewer.get('/human-tasks/'+review.id)).state,'assigned');
 await dialog.getByRole('textbox',{name:'处理原因',exact:true}).fill('请补充核对说明');
 await reviewer.page.screenshot({path:path.join(folder,'R12-real-confirmation.png')});
 await dialog.getByRole('button',{name:'确认退回补录',exact:true}).click();
 await poll(()=>reviewer.get('/human-tasks/'+review.id),t=>t.state==='completed','return action');
 await dialog.getByRole('button',{name:'返回任务',exact:true}).click();
 await admin.page.getByRole('link',{name:'我的待办',exact:true}).click();
 const supplement=await poll(()=>admin.get('/human-tasks'),r=>r.items.some(t=>t.node_id==='supplement'),'applicant supplement');
 await admin.page.getByRole('button',{name:'刷新',exact:true}).click();await admin.page.getByRole('button',{name:/^supplement/}).click();
 await admin.page.getByRole('button',{name:'提交',exact:true}).click();const supplementDialog=admin.page.getByRole('dialog');
 await supplementDialog.getByRole('textbox',{name:'核对说明',exact:true}).fill('浏览器补录后的说明');await supplementDialog.getByRole('checkbox').check();await supplementDialog.getByRole('button',{name:'确认提交',exact:true}).click();
 await poll(()=>admin.get('/human-tasks/'+supplement.items.find(t=>t.node_id==='supplement').id),t=>t.state==='completed','supplement action');
 await supplementDialog.getByRole('button',{name:'返回任务',exact:true}).click();
 const second=await poll(()=>reviewer.get('/human-tasks'),r=>r.items.some(t=>t.node_id==='review'&&t.state==='assigned'),'review return occurrence');
 const next=second.items.find(t=>t.node_id==='review'&&t.state==='assigned');assert.notEqual(next.id,review.id);assert.equal(next.instance_id,instance.id);
 await reviewer.page.getByRole('button',{name:'刷新',exact:true}).click();await reviewer.page.getByRole('button',{name:new RegExp('^review.*'+next.id.slice(0,8))}).click();
 await reviewer.page.getByRole('button',{name:'批准',exact:true}).click();await reviewer.page.getByRole('dialog').getByRole('checkbox').check();await reviewer.page.getByRole('dialog').getByRole('button',{name:'确认批准',exact:true}).click();
 await poll(()=>reviewer.get('/business-instances/'+instance.id),r=>r.workflow_state==='completed','real Timer and completion');
 await reviewer.page.getByRole('dialog').getByRole('button',{name:'返回任务',exact:true}).click();
 const timeline=await reviewer.get('/business-instances/'+instance.id+'/timeline');assert(timeline.events.some(e=>e.event_type==='timer.fired'));assert(timeline.events.some(e=>e.event_type==='business.status_changed'));
 const completed=await reviewer.get('/business-instances/'+instance.id+'/detail');assert.equal(completed.summary.business_status_label,'核验完成');assert.equal(completed.summary.version_id,instance.version_id);
 pass('Visible return -> original-applicant supplement -> new review -> approval -> real Timer -> explicit Business Status mapping');
 const scoped=await reviewer.get('/human-tasks?business_id='+instance.business_id);const global=await reviewer.get('/human-tasks');assert.deepEqual(scoped,global);
 await reviewer.page.screenshot({path:path.join(folder,'U08-real-completed.png')});
 const scopedPage=await actor('reader','/agents/explicit-context/my-work?business_id='+instance.business_id);
 await scopedPage.page.getByRole('heading',{name:'工作事项',exact:true}).waitFor();
 for(const item of scoped.items)await scopedPage.page.getByRole('button',{name:new RegExp(item.id.slice(0,8))}).waitFor();
 await scopedPage.page.screenshot({path:path.join(folder,'U02-shared-business-projection.png')});
 const mobile=await actor('reader','/h5/instances/'+instance.id);
 await mobile.page.setViewportSize({width:390,height:844});
 await mobile.page.getByRole('heading',{name:'流程已完成',exact:true}).waitFor();
 assert.equal(await mobile.page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
 await mobile.page.screenshot({path:path.join(folder,'H5-completed-instance.png'),fullPage:true});
 pass('Agent-context explicit Business filter uses shared tasks; narrow H5 detail retains real completed facts without overflow');
 const unauthorized=await actor('unauthorized','/my-work');assert.deepEqual((await unauthorized.get('/human-tasks')).items,[]);
 await unauthorized.page.getByRole('heading',{name:'工作事项',exact:true}).waitFor();assert.equal(await unauthorized.page.getByRole('button',{name:'批准',exact:true}).count(),0);
 pass('Global/scoped reads retain identical task facts; unrelated Human receives no tasks or approval action');
 assert.equal(await reviewer.page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);assert.deepEqual(errors,[]);
 pass('No browser page errors or horizontal overflow');
 fs.writeFileSync(path.join(folder,'result.json'),JSON.stringify({status:'PASS',checks,errors,instance_id:instance.id,version_id:instance.version_id,evidence:'Real platform PostgreSQL/API/Flowable; synthetic external OIDC only'},null,2));
 console.log('Evidence: '+path.relative(root,folder));
}
try{await main();}catch(error){console.error(error);process.exitCode=1;}finally{
 if(browser)await browser.close();
 for(const child of [worker,server])if(child&&child.exitCode===null){child.kill();await new Promise(resolve=>child.once('exit',resolve));}
 // Retain disposable Runtime facts and evidence for inspection; a later explicit fixture run resets them.
}
