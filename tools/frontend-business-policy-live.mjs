import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {buildSilentRenewalApp,createSilentRenewalHarness} from './frontend-silent-renewal-harness.mjs';
const base=new URL(process.env.POLICY_UI_BASE),business=process.env.POLICY_UI_BUSINESS,actor=process.env.POLICY_UI_ACTOR,owner=process.env.POLICY_UI_OWNER;
assert.equal(base.hostname,'127.0.0.1');assert.equal(base.protocol,'http:');assert(Number(base.port)>1024&&!['55432','55433','55434','8000'].includes(base.port));
assert(/^[0-9a-f-]{36}$/.test(business)&&/^[0-9a-f-]{36}$/.test(actor));
assert(/^[0-9a-f]{32}$/.test(owner));
const headers={Authorization:'Bearer writer','Content-Type':'application/json','X-Owned-Policy-UI':owner};
const proof=await fetch(new URL('/__owned_policy_ui__',base),{headers,redirect:'error',signal:AbortSignal.timeout(3000)});
assert.equal(proof.status,200);assert.deepEqual(await proof.json(),{owner,business,actor});
const route='/businesses/'+business+'/designer',app=await buildSilentRenewalApp(),h=await createSilentRenewalHarness(app,{scenario:{spaPaths:[route],paths:[],handle(){}}});
const calls=[],failures=[];
try{
 // Only business and current access endpoints go to this invocation's owned formal API.
 await h.context.route('**/api/v1/**',async intercepted=>{
  const request=intercepted.request(),url=new URL(request.url()),p=url.pathname.slice(4);
  if(!['/v1/access/session','/v1/access/decisions','/v1/businesses'].includes(p)&&!p.startsWith('/v1/businesses/'+business+'/')&&p!=='/v1/businesses/'+business)return intercepted.fallback();
  assert.equal(url.origin,h.origin);assert(['GET','POST'].includes(request.method()));
  try{const response=await fetch(new URL(p+url.search,base),{method:request.method(),redirect:'error',headers,...(request.postData()?{body:request.postData()}:{}),signal:AbortSignal.timeout(15000)});const bytes=await response.text();calls.push({method:request.method(),path:p,status:response.status});await intercepted.fulfill({status:response.status,contentType:'application/json',body:bytes});}
  catch{failures.push(p);await intercepted.abort('failed');}
 });
 const page=h.page;
 await page.goto(h.origin+route,{waitUntil:'domcontentloaded'});
 await page.getByRole('button',{name:'管理业务权限策略',exact:true}).click();
 const d=page.getByRole('dialog',{name:'业务权限策略',exact:true});
 await d.getByRole('button',{name:'新建策略',exact:true}).click();
 await d.getByRole('textbox',{name:'策略名称',exact:true}).fill('（虚构）页面创建策略');
 await d.getByRole('checkbox').first().check();
 await d.getByRole('button',{name:'创建停用策略',exact:true}).click();
 await d.getByText(/当前定义 v1 · 当前状态已停用/).waitFor();
 await d.getByRole('button',{name:'修订当前定义',exact:true}).click();
 await d.getByRole('textbox',{name:'策略名称',exact:true}).fill('（虚构）页面修订策略');
 await d.getByRole('button',{name:'保存新定义版本',exact:true}).click();
 await d.getByText(/当前定义 v2 · 当前状态已停用/).waitFor();
 await d.getByRole('button',{name:'查看停用影响',exact:true}).count().then(count=>assert.equal(count,0));
 await d.getByRole('button',{name:'查看启用影响',exact:true}).click();
 await d.getByText(/全部定义版本生效/).waitFor();
 await d.getByRole('button',{name:'确认启用全部版本',exact:true}).click();
 await d.getByText('操作已提交成功。',{exact:true}).waitFor();
 await d.getByRole('button',{name:'配置需求与能力引用',exact:true}).click();
 await d.getByRole('combobox',{name:'配置对象',exact:true}).selectOption('need:'+process.env.POLICY_UI_NEED);
 assert.equal(await d.locator('input[type=radio]:checked').count(),0);
 await d.getByRole('radio',{name:'（虚构）页面修订策略 · 版本 2',exact:true}).click();
 await d.getByRole('button',{name:'确认需求绑定',exact:true}).click();
 await d.getByText('需求绑定已保存；没有生成能力执行引用。',{exact:true}).waitFor();
 await d.getByRole('combobox',{name:'配置对象',exact:true}).selectOption('cap:'+process.env.POLICY_UI_CAPABILITY);
 await d.getByRole('radio',{name:'（虚构）页面修订策略 · 版本 2',exact:true}).click();
 await d.getByRole('button',{name:'生成选版提案',exact:true}).click();
 await d.getByRole('button',{name:'拒绝此提案',exact:true}).click();
 await d.getByText(/提案已拒绝，原业务引用不变/).waitFor();
 await d.getByRole('radio',{name:'（虚构）页面修订策略 · 版本 2',exact:true}).click();
 await d.getByRole('button',{name:'生成选版提案',exact:true}).click();
 await d.getByRole('button',{name:'确认执行引用变更',exact:true}).click();
 await d.getByText('已确认提案，业务引用已更新。',{exact:true}).waitFor();
 const response=await fetch(new URL('/v1/businesses/'+business,base),{headers});assert.equal(response.status,200);const current=await response.json();
 assert.equal(current.blueprint.capabilities[0].authorization.version,'2');assert.equal(current.blueprint.bindings.length,1);
 const selectedPolicy=current.blueprint.capabilities[0].authorization.resource_id;
 await d.getByRole('button',{name:'策略列表',exact:true}).click();
 await d.getByRole('button',{name:'查看策略',exact:true}).click();
 await d.getByRole('button',{name:'查看定义 v1',exact:true}).click();
 await d.getByText(/正在查看定义 v1；当前定义 v2/).waitFor();
 assert(await d.getByRole('button',{name:'修订当前定义',exact:true}).isDisabled());
 await d.getByRole('button',{name:'查看定义 v2',exact:true}).click();
 await d.getByRole('button',{name:'修订当前定义',exact:true}).click();
 await d.getByRole('textbox',{name:'策略名称',exact:true}).fill('（虚构）页面新定义');
 await d.getByRole('button',{name:'保存新定义版本',exact:true}).click();
 await d.getByText(/当前定义 v3 · 当前状态已启用/).waitFor();
 const beforeReselect=await (await fetch(new URL('/v1/businesses/'+business,base),{headers})).json();
 assert.equal(beforeReselect.blueprint.capabilities[0].authorization.version,'2');
 await d.getByRole('button',{name:'配置需求与能力引用',exact:true}).click();
 await d.getByRole('combobox',{name:'配置对象',exact:true}).selectOption('cap:'+process.env.POLICY_UI_CAPABILITY);
 assert.equal(await d.locator('input[type=radio]:checked').count(),0);
 await d.getByRole('radio',{name:'（虚构）页面新定义 · 版本 3',exact:true}).click();
 await d.getByRole('button',{name:'生成选版提案',exact:true}).click();
 await d.getByRole('button',{name:'确认执行引用变更',exact:true}).waitFor();
 await d.getByRole('button',{name:'策略列表',exact:true}).click();
 await d.getByRole('button',{name:'配置需求与能力引用',exact:true}).click();
 await d.getByRole('button',{name:'读取已有选版提案',exact:true}).click();
 await d.getByRole('button',{name:'审阅已存提案',exact:true}).click();
 await d.getByRole('button',{name:'确认执行引用变更',exact:true}).click();
 await d.getByText('已确认提案，业务引用已更新。',{exact:true}).waitFor();
 await d.getByRole('button',{name:'策略列表',exact:true}).click();
 await d.getByRole('button',{name:'查看策略',exact:true}).click();
 await d.getByRole('button',{name:'查看停用影响',exact:true}).click();
 await d.getByRole('button',{name:'确认停用全部版本',exact:true}).click();
 await d.getByText('操作已提交成功。',{exact:true}).waitFor();
 for(const version of [1,2,3]){
  const detail=await (await fetch(new URL('/v1/businesses/'+business+'/permission-policies/'+selectedPolicy+'/versions/'+version,base),{headers})).json();
  assert.equal(detail.head.enabled,false);assert.equal(detail.selected.version,version);
 }
 const afterReselect=await (await fetch(new URL('/v1/businesses/'+business,base),{headers})).json();
 assert.equal(afterReselect.blueprint.capabilities[0].authorization.version,'3');
 assert.equal(afterReselect.blueprint.bindings[0].reference.version,'2');
 assert.equal(failures.length,0);assert(calls.filter(c=>c.path.endsWith('/permission-policies')&&c.method==='POST'&&c.status===201).length===1);
 await d.getByRole('button',{name:'策略列表',exact:true}).click();await d.getByRole('button',{name:'查看策略',exact:true}).click();
 const output=process.env.POLICY_UI_EVIDENCE;if(output){assert(path.isAbsolute(output));fs.mkdirSync(output,{recursive:true});await page.screenshot({path:path.join(output,'policy-live-desktop.png')});await page.setViewportSize({width:390,height:844});await page.screenshot({path:path.join(output,'policy-live-narrow.png')});assert(await d.evaluate(el=>el.scrollWidth<=el.clientWidth+1));}
 console.log(JSON.stringify({status:'PASS_WITH_LIMITATIONS',evidence:'owned_pg_formal_api_actual_app',calls,build:app.summary,browser:h.snapshot().browser,humanVisualApproval:false},null,2));
}catch(error){console.error(error);console.error(JSON.stringify({calls,failures,transport:h.snapshot()},null,2));const output=process.env.POLICY_UI_EVIDENCE;if(output){await h.page.screenshot({path:path.join(output,'policy-live-failure.png')}).catch(()=>{});fs.writeFileSync(path.join(output,'policy-live-failure.txt'),await h.page.locator('body').innerText());}process.exitCode=1;}
finally{await h.close();}
