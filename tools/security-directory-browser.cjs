/** Production directory UI/client against synthetic loopback HTTP, isolated Chrome context. */
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const {pathToFileURL}=require('node:url');
const {execFileSync}=require('node:child_process');
const {createHash,randomUUID}=require('node:crypto');
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const root=path.resolve(__dirname,'..'),web=path.join(root,'apps/web');
const port=Number(process.env.SECURITY_DIRECTORY_BROWSER_PORT||19624);
const executablePath=process.env.CHROME_EXECUTABLE;
assert(Number.isInteger(port)&&port>1024&&port<65536&&![5173,8000,55432,55433,55434].includes(port));
const origin='http://127.0.0.1:'+port,evidence=path.join(root,'.local','security-directory-browser',Date.now()+'-'+randomUUID().slice(0,8));
const id=n=>'a9000000-0000-4000-8000-'+String(n).padStart(12,'0'),time='2026-10-10T10:00:00Z';
const human=n=>({id:id(n),status:'enabled',principal_kind:'human',created_at:time,updated_at:time});
const accountNames=new Map([[id(1),'合成登录账号一'],[id(2),'合成登录账号二']]);
const organization={id:id(10),name:'合成组织',code:'SYNTH',status:'enabled',created_at:time,updated_at:time};
const unit=(n,name,parent_id=null)=>({...organization,id:id(n),organization_id:id(10),parent_id,name,code:'UNIT'+n,sort_order:n});
const provider={id:id(50),name:'合成身份源',issuer:'https://identity.invalid/realm',status:'disabled',created_at:time,updated_at:time};
const binding=(n,user,subject)=>({id:id(n),platform_user_id:id(user),identity_provider_id:id(50),subject,status:'enabled',created_at:time,unbound_at:null});
const result={boundary:'ACTUAL_ISOLATED_CHROME_PRODUCTION_COMPONENTS_SYNTHETIC_HTTP_ONLY',head:execFileSync('git',['rev-parse','HEAD'],{cwd:root,encoding:'utf8'}).trim(),checks:[],sourceHashes:{}};
const errors=[],outside=[],unexpected=[],calls=[];
let state,vite,browser,page;
const deferred=()=>{let resolve;const promise=new Promise(done=>{resolve=done;});return {promise,resolve};};
function reset(){state={users:[human(1),human(2)],organizations:[structuredClone(organization)],units:[unit(20,'根级 A'),unit(21,'根级 B'),unit(30,'部门 A',id(20)),unit(31,'部门 B',id(21))],paged:false,providerDenied:false,holdBindings:null,holdWrite:null,rejectWrite:false,abortWrite:false};calls.length=0;}
const writes=()=>calls.filter(call=>call.method!=='GET'&&call.path!=='/access/decisions');
async function until(check,label){for(let i=0;i<400;i++){if(await check())return;await new Promise(done=>setTimeout(done,25));}throw new Error('Timed out: '+label);}
async function open(route){reset();await page.goto(origin+route);}
async function shot(name){await page.screenshot({path:path.join(evidence,name+'.png')});}
async function org(){await page.getByRole('button',{name:'合成组织',exact:true}).click();await page.getByRole('button',{name:/根级 A/}).waitFor();}
async function newOrg(){await page.getByRole('button',{name:'新增组织',exact:true}).click();const dialog=page.getByRole('dialog',{name:'新增组织',exact:true});await dialog.getByRole('textbox',{name:'名称',exact:true}).fill('新合成组织');await dialog.getByRole('textbox',{name:'编码',exact:true}).fill('NEW');await dialog.getByRole('checkbox').check();return dialog;}
async function main(){
 fs.mkdirSync(evidence,{recursive:true});
 for(const file of ['apps/web/src/data/security-directory.ts','apps/web/src/data/account-labels.ts','apps/web/src/ui/use-account-labels.ts','apps/web/src/features/RealSecurityDirectories.tsx','apps/web/src/features/security-directories.css','apps/web/tests/security-directory-fixture.tsx','tools/security-directory-browser.cjs'])result.sourceHashes[file]=createHash('sha256').update(fs.readFileSync(path.join(root,file))).digest('hex');
 try{
  const {createServer}=await import(pathToFileURL(path.join(web,'node_modules/vite/dist/node/index.js')).href),react=(await import(pathToFileURL(path.join(web,'node_modules/@vitejs/plugin-react/dist/index.js')).href)).default;
  vite=await createServer({root:web,configFile:false,envDir:false,envPrefix:'UNUSED_',cacheDir:path.join(evidence,'vite-cache'),plugins:[react(),{name:'security-directory-fixture',configureServer(server){server.middlewares.use(async(req,res,next)=>{if(!(req.url||'').startsWith('/security/')){next();return;}res.setHeader('Content-Type','text/html');res.end(await server.transformIndexHtml('/','<!doctype html><meta charset="UTF-8"><div id="root"></div><script type="module" src="/tests/security-directory-fixture.tsx"></script>'));});}}],resolve:{alias:{react:path.join(web,'node_modules/react'),'react-dom':path.join(web,'node_modules/react-dom')}},define:{'import.meta.env.VITE_DATA_MODE':JSON.stringify('api'),'import.meta.env.VITE_API_BASE_URL':JSON.stringify('/api')},server:{host:'127.0.0.1',port,strictPort:true}});
  await vite.listen();browser=await chromium.launch({headless:true,...(executablePath?{executablePath}:{})});result.browserVersion=browser.version();result.browserSelection=executablePath?'explicit CHROME_EXECUTABLE':'Playwright default';const context=await browser.newContext({viewport:{width:1448,height:1086},reducedMotion:'reduce',serviceWorkers:'block'});
  await context.route('**/*',async route=>{
   const request=route.request(),url=new URL(request.url());if(url.origin!==origin){outside.push(url.origin);await route.abort();return;}if(!url.pathname.startsWith('/api/')){await route.continue();return;}
   const pathname=url.pathname.slice('/api/v1'.length),method=request.method(),body=pathname==='/platform-user-account-labels'?request.postData():request.postDataJSON();calls.push({path:pathname,query:url.search,method,body});const reply=(value,status=200)=>route.fulfill({status,contentType:'application/json',body:JSON.stringify(value)});
   if(pathname==='/platform-user-account-labels'){
    const ids=url.searchParams.getAll('user_id');
    const valid=method==='GET'&&request.postData()===null&&ids.length>=1&&ids.length<=10&&new Set(ids).size===ids.length
      &&[...url.searchParams.keys()].every(key=>key==='user_id')&&ids.every(value=>/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(value));
    const known=valid&&ids.every(value=>state.users.some(user=>user.id===value&&user.principal_kind==='human'));
    if(!known)unexpected.push(method+' '+pathname+' invalid or unknown Human');
    const response=!valid?{code:'invalid_request'}:!known?{code:'permission_denied'}:{items:ids.map(platform_user_id=>{
      const user=state.users.find(row=>row.id===platform_user_id),username=user.status==='enabled'?(accountNames.get(platform_user_id)??null):null;
      return {platform_user_id,username,status:username===null?'unavailable':'available'};
    })};
    await route.fulfill({status:!valid?422:!known?403:200,contentType:'application/json',headers:{'Cache-Control':'no-store'},body:JSON.stringify(response)});return;
   }
   if(pathname==='/access/decisions'){await reply({subject_id:id(1),subject_type:'human',policy_version:1,...body,resource_id:body.resource_id??null,decision:'allow',decision_code:'synthetic',reason:'synthetic',trace_id:id(999),timestamp:time});return;}
   if(method!=='GET'){
    if(state.holdWrite)await state.holdWrite.promise;
    if(state.abortWrite){await route.abort();return;}
    if(state.rejectWrite){await reply({code:'last_admin_or_current_permission'},409);return;}
    if(pathname==='/platform-users'&&method==='POST'){assert.equal(body,null);const row=human(3);state.users.push(row);await reply(row,201);return;}
    if(/^\/platform-users\//.test(pathname)&&method==='PATCH'){assert.deepEqual(Object.keys(body),['status']);const row=state.users.find(row=>pathname.endsWith(row.id));row.status=body.status;await reply(row);return;}
    if(pathname==='/organizations'&&method==='POST'){assert.deepEqual(Object.keys(body).sort(),['code','name']);const row={...organization,id:id(11),...body};state.organizations.push(row);await reply(row,201);return;}
    if(pathname==='/organizations/'+id(10)&&method==='PATCH'){state.organizations[0].status=body.status;await reply(state.organizations[0]);return;}
    if(pathname==='/organizations/'+id(10)+'/units'&&method==='POST'){assert.deepEqual(Object.keys(body).sort(),['code','name','parent_id','sort_order']);const row={...unit(40,body.name,body.parent_id),code:body.code,sort_order:body.sort_order};state.units.push(row);await reply(row,201);return;}
    const match=pathname.match(/^\/organization-units\/([^/]+)\/(parent|lifecycle)$/);if(match&&method==='PATCH'){const row=state.units.find(row=>row.id===match[1]);if(match[2]==='parent'){assert.deepEqual(Object.keys(body),['parent_id']);row.parent_id=body.parent_id;}else row.status=body.status;await reply(row);return;}
   }
   if(method==='GET'){
    if(pathname==='/platform-users'){await reply(state.users);return;}
    if(/^\/platform-users\/[^/]+$/.test(pathname)){await reply(state.users.find(row=>pathname.endsWith(row.id)));return;}
    if(pathname.endsWith('/profile')){await reply({platform_user_id:pathname.split('/')[2],revision:0,profile:null,updated_at:null});return;}
    if(pathname.endsWith('/organization-memberships')){await reply([]);return;}
    if(pathname.endsWith('/identity-bindings')){if(pathname.includes(id(3))){await reply({items:[],next_offset:null});return;}const user=pathname.includes(id(1))?1:2;const response={items:[binding(60+user,user,user===1?'first-subject':'second-subject')],next_offset:null};if(user===1&&state.holdBindings)await state.holdBindings.promise;await reply(response);return;}
    if(pathname==='/identity-providers'){if(state.providerDenied){await reply({private:'must not display'},403);return;}await reply(state.paged&&url.searchParams.get('offset')==='0'?{items:Array.from({length:50},(_,i)=>({...provider,id:id(600+i),name:'授权身份源 '+(i+1)})),next_offset:50}:{items:[provider],next_offset:null});return;}
    if(pathname==='/organizations'){await reply({items:state.organizations,next_offset:null});return;}
    if(pathname==='/organizations/'+id(10)+'/units'){await reply({items:state.units.filter(row=>row.parent_id===null),next_offset:null});return;}
    const match=pathname.match(/^\/organization-units\/([^/]+)\/descendants$/);if(match){await reply(state.units.filter(row=>row.parent_id===match[1]));return;}
   }
   unexpected.push(method+' '+pathname);await reply({unexpected:true},500);
  });
  page=await context.newPage();page.setDefaultTimeout(10000);page.on('pageerror',error=>errors.push(error.message));

  reset();state.paged=true;await page.goto(origin+'/security/identity-providers');await page.getByText('授权身份源 1',{exact:true}).waitFor();await page.getByText('已授权结果尚未读完，可继续下一窗口。',{exact:true}).waitFor();assert(await page.getByRole('button',{name:'下一窗口'}).isEnabled());assert(!(await page.locator('.security-directory-paging').innerText()).match(/源窗口|源目录|未授权数量/));await page.getByRole('button',{name:'下一窗口'}).click();await page.getByText('合成身份源',{exact:true}).waitFor();assert.equal(await page.getByText('授权身份源 1',{exact:true}).count(),0);assert(calls.some(call=>call.query==='?limit=50&offset=50'));assert.equal(writes().length,0);await shot('01-provider-authorized-pages');result.checks.push('authorized-only full first page has continuation; second authorized page is terminal without source offsets, hidden counts or writes');
  await page.goto(origin+'/security/identity-providers?horizon');await page.getByText(/已到授权结果读取窗口上限/).waitFor();assert(await page.getByRole('button',{name:'下一窗口'}).isDisabled());result.checks.push('production paging projection marks authorized-result offset 10000 / next 10050 incomplete and prevents a next request');
  reset();state.providerDenied=true;await page.goto(origin+'/security/identity-providers');await page.getByText('服务请求失败（403）',{exact:true}).waitFor();assert.equal(await page.getByText('合成身份源',{exact:true}).count(),0);assert(!await page.locator('body').innerText().then(text=>text.includes('must not display')));result.checks.push('403 clears provider rows and shows bounded error without raw server text or preview fallback');

  await open('/security/identity-bindings');await page.getByRole('combobox',{name:'平台用户'}).waitFor();
  const userSelector=page.getByRole('combobox',{name:'平台用户'});
  await until(async()=>{const text=await userSelector.textContent();return [...accountNames.values()].every(name=>(text??'').includes(name));},'Human account option labels');
  const options=await userSelector.locator('option').evaluateAll(nodes=>nodes.map(node=>({value:node.value,text:node.textContent})));
  assert.deepEqual(options.map(option=>option.value),['',id(1),id(2)]);
  for(const number of [1,2]){assert(options[number].text.includes(accountNames.get(id(number))));assert(options[number].text.includes(id(number)));}
  result.checks.push('Human selectors display synthetic login accounts and full stable IDs while retaining exact option UUID values');
  assert.equal(calls.filter(call=>call.path.endsWith('/identity-bindings')).length,0);state.holdBindings=deferred();await page.getByRole('combobox',{name:'平台用户'}).selectOption(id(1));await until(()=>calls.some(call=>call.path==='/platform-users/'+id(1)+'/identity-bindings'),'first Human binding request');await page.getByRole('combobox',{name:'平台用户'}).selectOption(id(2));await page.getByText('second-subject',{exact:true}).waitFor();state.holdBindings.resolve();await until(()=>page.getByText('second-subject',{exact:true}).isVisible(),'new selected user binding');assert.equal(await page.getByText('first-subject',{exact:true}).count(),0);assert.equal(writes().length,0);await shot('02-human-bindings');result.checks.push('Human mapping has no eager global binding read; target switch discards late prior-parent response and performs no identity mutation');

  await open('/security/organizations');await org();await page.getByRole('button',{name:/根级 A/}).click();await page.getByRole('button',{name:'部门 A',exact:true}).click();await page.getByRole('button',{name:'移动单元',exact:true}).click();let dialog=page.getByRole('dialog',{name:'移动组织单元',exact:true});await dialog.getByRole('combobox',{name:'读取目标分支'}).selectOption(id(21));await dialog.getByRole('combobox',{name:'新的上级组织单元'}).selectOption(id(31));await dialog.getByRole('checkbox').check();await shot('03-cross-branch-review');await dialog.getByRole('button',{name:'确认提交',exact:true}).click();await page.getByText(/服务端已确认 部门 A/).waitFor();assert.equal(writes().length,1);assert.deepEqual(writes()[0],{path:'/organization-units/'+id(30)+'/parent',query:'',method:'PATCH',body:{parent_id:id(31)}});assert.equal(state.units.find(row=>row.id===id(30)).parent_id,id(31));result.checks.push('explicit target-branch read enables authorized cross-root move to a child; one exact PATCH, current successful receipt, and no full-tree claim');

  await open('/security/organizations');await org();await page.getByRole('button',{name:'新增根级单元',exact:true}).click();dialog=page.getByRole('dialog',{name:'新增组织单元',exact:true});await dialog.getByRole('textbox',{name:'名称',exact:true}).fill('新根级部门');await dialog.getByRole('textbox',{name:'编码',exact:true}).fill('ROOT40');await dialog.getByRole('spinbutton',{name:'排序值'}).fill('7');await dialog.getByRole('checkbox').check();await dialog.getByRole('button',{name:'确认提交',exact:true}).click();await page.getByText(/服务端已确认 新根级部门/).waitFor();assert.deepEqual(writes()[0].body,{name:'新根级部门',code:'ROOT40',parent_id:null,sort_order:7});await page.getByRole('button',{name:'变更组织状态'}).click();dialog=page.getByRole('dialog',{name:'变更组织状态'});await dialog.getByRole('combobox',{name:'目标生命周期'}).selectOption('disabled');await dialog.getByRole('checkbox').check();await dialog.getByRole('button',{name:'确认提交',exact:true}).click();await page.getByText(/服务端已确认 合成组织.*停用/).waitFor();assert.equal(state.organizations[0].status,'disabled');assert.equal(writes().length,2);result.checks.push('existing root-unit creation and typed organization lifecycle operations submit exact payloads only after confirmation and invalidate reads');

  await open('/security/organizations');state.holdWrite=deferred();dialog=await newOrg();await dialog.getByRole('button',{name:'确认提交',exact:true}).evaluate(button=>{button.click();button.click();});await until(()=>writes().length===1,'single pending organization create');state.holdWrite.resolve();await page.getByText(/服务端已确认 新合成组织/).waitFor();assert.equal(writes().length,1);result.checks.push('two synchronous create clicks produce one POST and one validated creation receipt');

  await open('/security/users');await until(()=>page.getByRole('button',{name:'新增用户',exact:true}).isEnabled(),'user creation permission hint');
  const firstUser=page.locator('table a[href="/security/users/'+id(1)+'"]');await firstUser.filter({hasText:accountNames.get(id(1))}).waitFor();assert((await firstUser.innerText()).includes(id(1)));
  assert.equal(calls.filter(call=>call.path.endsWith('/profile')).length,0);
  await page.getByRole('button',{name:'新增用户',exact:true}).click();dialog=page.getByRole('dialog',{name:'新增人员'});assert.equal(await dialog.getByRole('textbox').count(),0);await dialog.getByRole('checkbox').check();await dialog.getByRole('button',{name:'确认提交',exact:true}).click();await page.getByText(/已创建稳定平台用户/).waitFor();assert.deepEqual(writes()[0],{path:'/platform-users',query:'',method:'POST',body:null});
  await page.locator('table a[href="/security/users/'+id(3)+'"]').filter({hasText:'账号不可用'}).waitFor();assert.equal(calls.filter(call=>call.path.endsWith('/profile')).length,0);
  result.checks.push('directory account labels keep full UUIDs without profile scans; a newly created unbound Human remains account-unavailable');
  await page.goto(origin+'/security/users/'+id(3));await until(()=>page.getByRole('button',{name:'变更用户状态'}).isEnabled(),'user lifecycle hint');await page.getByRole('button',{name:'变更用户状态'}).click();dialog=page.getByRole('dialog',{name:'变更用户状态'});await dialog.getByRole('combobox',{name:'目标用户状态'}).selectOption('disabled');await dialog.getByRole('checkbox').check();await dialog.getByRole('button',{name:'确认提交',exact:true}).click();await page.getByText(/用户状态已确认.*停用/).waitFor();assert.deepEqual(writes()[1].body,{status:'disabled'});await page.getByText('已到已授权结果末页；不代表源全量记录。',{exact:true}).waitFor();assert.equal(await page.getByText('目录响应不符合公开合同，请重新读取',{exact:true}).count(),0);await shot('04-human-lifecycle');result.checks.push('Human creation sends no body/profile/binding/role data; lifecycle sends status only, shows verified ID/status receipt, preserves readback on invalidation');

  await open('/security/users/'+id(1));await until(()=>page.getByRole('button',{name:'变更用户状态'}).isEnabled(),'user detail');state.rejectWrite=true;await page.getByRole('button',{name:'变更用户状态'}).click();dialog=page.getByRole('dialog',{name:'变更用户状态'});await dialog.getByRole('combobox',{name:'目标用户状态'}).selectOption('disabled');await dialog.getByRole('checkbox').check();await dialog.getByRole('button',{name:'确认提交',exact:true}).click();await dialog.getByRole('alert').filter({hasText:'最后管理员保护'}).waitFor();assert.equal(state.users[0].status,'enabled');assert.equal(writes().length,1);assert.equal(await dialog.getByRole('combobox',{name:'目标用户状态'}).inputValue(),'disabled');await page.keyboard.press('Escape');await dialog.waitFor({state:'hidden'});result.checks.push('server last-admin/current-permission 409 leaves Human state unchanged, keeps draft and shows failure without retry; modal closes by Escape');

  for(const abort of [false,true]){
   await open('/security/organizations');await page.evaluate(()=>window.securityDirectoryFixture.shortSession());state.holdWrite=deferred();state.abortWrite=abort;dialog=await newOrg();await dialog.getByRole('button',{name:'确认提交',exact:true}).click();await until(()=>writes().length===1,'held expiring write');await until(()=>page.evaluate(()=>window.securityDirectoryFixture.expired()),'natural token expiration');state.holdWrite.resolve();await dialog.getByRole('alert').filter({hasText:'结果待核实'}).waitFor();assert(await dialog.getByRole('button',{name:'确认提交',exact:true}).isDisabled());assert(await dialog.getByRole('button',{name:'返回目录核实',exact:true}).isEnabled());await dialog.getByRole('button',{name:'返回目录核实',exact:true}).click();await dialog.waitFor({state:'hidden'});assert.equal(writes().length,1);
  }
  result.checks.push('natural bearer expiry during a held 200 receipt and transport failure both become closeable uncertain results; submit stays disabled and neither is retried');

  await open('/security/organizations');state.holdWrite=deferred();dialog=await newOrg();await dialog.getByRole('button',{name:'确认提交',exact:true}).click();await until(()=>writes().length===1,'old session pending create');await page.evaluate(()=>window.securityDirectoryFixture.replaceSession());await dialog.waitFor({state:'hidden'});state.holdWrite.resolve();await until(()=>page.getByRole('button',{name:'新增组织',exact:true}).isVisible(),'replacement directory');assert.equal(await page.getByText(/服务端已确认 新合成组织/).count(),0);assert.equal(writes().length,1);result.checks.push('session replacement clears pending editor and discards old success receipt without resubmitting');

  await page.setViewportSize({width:760,height:600});await open('/security/organizations');dialog=await newOrg();await dialog.getByRole('button',{name:'确认提交',exact:true}).scrollIntoViewIfNeeded();const box=await dialog.getByRole('button',{name:'确认提交',exact:true}).boundingBox();assert(box&&box.x>=0&&box.x+box.width<=760&&box.y>=0&&box.y+box.height<=600);assert(await dialog.evaluate(node=>node.contains(document.activeElement)));await shot('05-organization-confirmation-760x600');await page.keyboard.press('Escape');await dialog.waitFor({state:'hidden'});assert.equal(writes().length,0);result.checks.push('760×600 confirmation controls remain reachable; native dialog contains focus and Escape cancels with zero writes');
  assert.deepEqual(errors,[]);assert.deepEqual(outside,[]);assert.deepEqual(unexpected,[]);result.status='PASS';
 }catch(error){result.status='FAIL';result.error=String(error);process.exitCode=1;if(page){try{await shot('failure');fs.writeFileSync(path.join(evidence,'failure.txt'),await page.locator('body').innerText());}catch{}}}
 finally{if(browser)await browser.close();if(vite)await vite.close();Object.assign(result,{consoleErrors:errors,unexpectedRequests:unexpected,blockedOrigins:outside,finishedAt:new Date().toISOString()});fs.writeFileSync(path.join(evidence,'result.json'),JSON.stringify(result,null,2));console.log(JSON.stringify({evidence,...result}));}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
