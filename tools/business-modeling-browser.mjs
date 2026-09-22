/** Visible browser -> real S2 API -> disposable PostgreSQL; only the external IdP is synthetic. */
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import net from 'node:net';
import path from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
import { setTimeout as delay } from 'node:timers/promises';
const require=createRequire(import.meta.url),root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..');
const port=18082,origin='http://127.0.0.1:'+port;
const folder=path.join(root,'.local','s2-browser',new Date().toISOString().replaceAll(/[:.]/g,'-')),frontend=path.join(folder,'frontend');
const environment=Object.fromEntries(Object.entries(process.env).filter(([key])=>!/^(PLATFORM_|KEYCLOAK_|VITE_|PG)/i.test(key)));
const python=path.join(root,'apps','api','.venv',process.platform==='win32'?'Scripts/python.exe':'bin/python');
let server,browser,initialized=false;
const checks=[],errors=[];
async function run(command,args,options={}){const child=spawn(command,args,{windowsHide:true,stdio:'inherit',...options});await new Promise((resolve,reject)=>{child.once('error',reject);child.once('exit',code=>code===0?resolve():reject(new Error('Command failed: '+code)));});}
async function ready(){for(let i=0;i<120;i++){if(server.exitCode!==null)throw new Error('S2 fixture exited');try{const r=await fetch(origin+'/__access_harness/status',{signal:AbortSignal.timeout(1000)});if(r.ok)return;}catch{/* bounded startup only */}await delay(250);}throw new Error('S2 startup timed out');}
function pass(name){checks.push(name);console.log('PASS '+name);}
async function main(){
 assert(process.argv.includes('--initialize-disposable-db'),'Explicit isolated fixture reset required');
 const dsn=new URL(process.env.S1_TEST_DATABASE_URL??'missing:');
 assert.deepEqual([dsn.protocol,dsn.hostname,dsn.port,dsn.pathname,dsn.username,dsn.search,dsn.hash],['postgresql:','127.0.0.1','55432','/s1_identity_test','s1_identity_test','','']);
 const probe=net.createServer();await new Promise((resolve,reject)=>{probe.once('error',reject);probe.listen(port,'127.0.0.1',resolve);});await new Promise(resolve=>probe.close(resolve));
 fs.mkdirSync(folder,{recursive:true});
 const vite=path.join(path.dirname(require.resolve('vite/package.json',{paths:[path.join(root,'apps','web')]})),'bin','vite.js');
 await run(process.execPath,[vite,'build','--outDir',frontend],{cwd:path.join(root,'apps','web'),env:{...environment,VITE_DATA_MODE:'hybrid',VITE_MODE_BUSINESSES:'api',VITE_API_BASE_URL:'',VITE_OIDC_ISSUER:origin+'/synthetic-oidc',VITE_OIDC_CLIENT_ID:'access-browser-public',VITE_OIDC_ALLOW_LOOPBACK:'true'}});
 initialized=true;
 server=spawn(python,['tests/business_browser_server.py','--initialize-disposable-db','--frontend-dir',frontend,'--port',String(port)],{cwd:path.join(root,'apps','api'),env:{...environment,PYTHONPATH:path.join(root,'apps','api')},windowsHide:true,stdio:['ignore','pipe','pipe']});
 server.stdout.on('data',chunk=>process.stdout.write(chunk));server.stderr.on('data',chunk=>process.stderr.write(chunk));
 await ready();
 const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');browser=await chromium.launch({channel:'msedge',headless:true});
 const page=await browser.newPage({viewport:{width:1448,height:1086},reducedMotion:'reduce'});page.setDefaultTimeout(12000);page.on('pageerror',e=>errors.push(e.message));
 let bearer='';page.on('request',request=>{if(request.url().startsWith(origin+'/v1/'))bearer=request.headers().authorization??bearer;});
 await page.goto(origin+'/login?returnTo=%2Fbusinesses');
 await page.getByRole('button',{name:'使用企业单点登录',exact:true}).click();
 await page.getByRole('button',{name:'Continue as synthetic reader',exact:true}).click();
 await page.getByRole('button',{name:'创建业务',exact:true}).click();
 await page.getByRole('textbox',{name:'业务名称',exact:true}).fill('Browser defined business');
 await page.getByRole('textbox',{name:'补充说明或确认匹配结果',exact:true}).fill('检查记录');
 await page.getByRole('button',{name:'发送',exact:true}).click();
 await page.getByRole('heading',{name:'草稿 · Browser defined business',exact:true}).waitFor();
 await page.getByRole('button',{name:'关闭通知',exact:true}).click();
 await page.getByText(/^已确认事实 /).waitFor();
 await page.screenshot({path:path.join(folder,'B02-real-interview.png')});
 await page.getByRole('button',{name:'打开业务设计器',exact:true}).click();
 await page.getByRole('button',{name:'查看变更提案',exact:true}).click();
 await page.getByRole('dialog').getByRole('heading',{name:'当前定义',exact:true}).waitFor();
 await page.screenshot({path:path.join(folder,'B05-real-proposal.png')});
 await page.getByRole('dialog').getByRole('button',{name:'接受变更',exact:true}).click();
 await page.getByRole('dialog').waitFor({state:'hidden'});
 await page.getByRole('button',{name:'检查记录',exact:true}).click();
 await page.getByRole('button',{name:'指定其他已有角色',exact:true}).click();
 await page.getByRole('radio',{name:/S2 existing reviewer/}).check();
 await page.getByRole('dialog').getByRole('button',{name:'确认角色引用',exact:true}).click();
 await page.getByRole('dialog').waitFor({state:'hidden'});
 await page.getByRole('button',{name:'编辑字段与预览表单',exact:true}).click();
 const field=page.getByRole('dialog');await field.getByRole('textbox',{name:'字段名称',exact:true}).fill('记录说明');await field.getByRole('textbox',{name:'字段编码',exact:true}).fill('record_note');
 await field.getByRole('button',{name:'保存字段配置',exact:true}).click();
 await field.waitFor({state:'hidden'});
 await page.getByRole('button',{name:'返回流程画布',exact:true}).click();
 await page.screenshot({path:path.join(folder,'B03-real-designer.png')});
 await page.getByRole('button',{name:'冻结用于测试',exact:true}).click();
 const frozen=page.getByRole('dialog',{name:'已冻结用于测试'});await frozen.waitFor();
 assert.match(await frozen.innerText(),/Frozen/);assert.match(await frozen.innerText(),/不是发布|不代表发布|未发布/);
 await page.screenshot({path:path.join(folder,'Frozen-result.png')});
 pass('Visible create -> proposal -> Human confirmation -> existing role -> schema -> immutable Frozen candidate');
 const businessId=new URL(page.url()).pathname.split('/')[2];
 const response=await fetch(origin+'/v1/businesses/'+businessId+'/versions',{headers:{Authorization:bearer}});
 assert.equal(response.status,200);const versions=await response.json();assert.equal(versions.length,1);assert.equal(versions[0].status,'Frozen');assert.equal(versions[0].readiness.production_ready,false);assert.equal(versions[0].readiness.evidence_origin,'authoritative');
 assert.match(versions[0].integrity_hash,/^[a-f0-9]{64}$/);assert.equal(versions[0].blueprint.bindings.length,1);
 pass('Real PostgreSQL snapshot contains the selected role, exact dependency version and integrity hash');
 await frozen.getByRole('button',{name:'关闭',exact:true}).last().click();
 await page.getByRole('link',{name:'版本',exact:true}).click();
 await page.getByRole('cell',{name:'Frozen',exact:true}).waitFor();
 pass('Frozen version is available in the existing version history without changing the Active Draft lifecycle');
 await page.getByRole('link',{name:'Designer',exact:true}).click();
 await page.getByRole('tab',{name:'流程图',exact:true}).click();
 await page.locator('.bjs-powered-by').waitFor({state:'visible'});
 await page.getByRole('button',{name:'适应画布',exact:true}).click();
 assert.equal(await page.getByRole('button',{name:'适应画布',exact:true}).isEnabled(),true);
 await page.screenshot({path:path.join(folder,'B03-real-bpmn.png')});
 pass('Persisted BPMN renders in the existing modeler with its required watermark');
 assert.equal(await page.getByRole('dialog',{name:'业务版本已发布'}).count(),0);
 assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
 assert.deepEqual(errors,[]);pass('No publication-success confusion, page error or horizontal overflow');
 fs.writeFileSync(path.join(folder,'result.json'),JSON.stringify({checks,errors,evidence:'Real platform API and PostgreSQL; synthetic external OIDC only'},null,2));
}
try{await main();}catch(error){console.error(error);process.exitCode=1;}finally{
 if(browser)await browser.close();
 if(server&&server.exitCode===null){server.kill();await new Promise(resolve=>server.once('exit',resolve));}
 if(initialized)await run(python,['tests/business_browser_server.py','--cleanup-disposable-db'],{cwd:path.join(root,'apps','api'),env:{...environment,PYTHONPATH:path.join(root,'apps','api')}});
}
