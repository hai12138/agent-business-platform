/** Production role UI/services with synthetic loopback HTTP. Never use a live API/profile. */
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const {pathToFileURL}=require('node:url');
const {execFileSync}=require('node:child_process');
const {createHash,randomUUID}=require('node:crypto');
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const root=path.resolve(__dirname,'..'),web=path.join(root,'apps/web');
const port=Number(process.env.SECURITY_GRANULAR_BROWSER_PORT||19622);
assert(Number.isInteger(port)&&port>1024&&port<65536&&![5173,8000,55432,55433,55434].includes(port));
const origin='http://127.0.0.1:'+port;
const evidence=path.join(root,'.local','security-granular-browser',Date.now()+'-'+randomUUID().slice(0,8));
const id=n=>'a8900000-0000-4000-8000-'+String(n).padStart(12,'0');
const admin=id(1),roleId=id(10),registryId=id(20),secondRegistryId=id(21),thirdRegistryId=id(22);
const memberAccount='Synthetic member login';
const role={id:roleId,name:'合成精细权限角色',code:'synthetic-granular-role',description:'隔离 SELF、精确资源、组织范围与 TEST / PROD 策略核验',status:'active',role_kind:'platform',created_at:'synthetic',updated_at:'synthetic'};
const policy=(n,resource_type,action,extra={})=>({id:id(100+n),role_id:roleId,domain:'platform',resource_type,action,effect:'allow',scope:'all',environment:'TEST',resource_ids:[],business_id:null,business_version_id:null,...extra});
const initial=[
  policy(1,'model_credential','read',{scope:'self_owned'}),
  policy(2,'model_registry','update',{scope:'explicit_resources',resource_ids:[registryId]}),
  policy(3,'model_registry','read',{effect:'deny',scope:'explicit_resources',environment:'PROD',resource_ids:[secondRegistryId]}),
  policy(4,'organization','read',{scope:'organization'}),
  policy(5,'organization_unit','read',{scope:'organization_unit',environment:'PROD'}),
  policy(6,'platform_user','read',{scope:'organization_subtree'}),
  policy(7,'model_registry','read',{environment:'PROD'}),
];
const catalog=[['model_credential','read'],['model_registry','read'],['model_registry','update'],['organization','read'],['organization','update'],['organization_unit','read'],['platform_user','read'],['platform_role','read'],['permission_policy','update']].map(([resource_type,action])=>({domain:'platform',resource_type,action}));
const input=p=>Object.fromEntries(Object.entries(p).filter(([key])=>!['id','role_id','domain'].includes(key)));
const result={boundary:'ACTUAL_ISOLATED_CHROME_PUBLIC_UI_SYNTHETIC_HTTP_ONLY',head:execFileSync('git',['rev-parse','HEAD'],{cwd:root,encoding:'utf8'}).trim(),checks:[],sourceHashes:{}};
const errors=[],unexpected=[],outside=[],calls=[],committed=[];
let state,vite,browser,page;
const deferred=()=>{let resolve;const promise=new Promise(done=>{resolve=done;});return {promise,resolve};};
const resetState=()=>{state={version:7,policies:structuredClone(initial),roleName:role.name,denyUpdate:false,holdReads:false,pendingReads:[],holdWrite:null,rejectWrite:false,accountStatus:'available'};calls.length=0;committed.length=0;};
const writes=()=>calls.filter(call=>call.method!=='GET'&&call.path!=='access/decisions');
const accountReads=()=>calls.filter(call=>call.path==='platform-user-account-labels');
const tick=()=>new Promise(resolve=>setTimeout(resolve,25));
async function until(predicate,label){for(let i=0;i<400;i++){if(await predicate())return;await tick();}throw new Error('Timed out: '+label);}
async function openEditor(){
  resetState();await page.goto(origin+'/security/platform-roles');
  const trigger=page.getByRole('button',{name:'精细编辑权限策略',exact:true});
  await until(()=>trigger.isEnabled(),'granular editor admission');await trigger.click();
  const dialog=page.getByRole('dialog',{name:'精细编辑权限策略',exact:true});
  await dialog.getByRole('combobox',{name:'资源与动作 1',exact:true}).waitFor();return dialog;
}
async function review(dialog){
  await dialog.getByRole('button',{name:'预览精确变更',exact:true}).click();
  const confirmation=dialog.getByRole('checkbox',{name:'已逐条确认资源、动作、效果、环境与数据范围',exact:true});
  await confirmation.waitFor();assert(await dialog.getByRole('button',{name:'保存精确策略',exact:true}).isDisabled());
  await confirmation.check();return dialog.getByRole('button',{name:'保存精确策略',exact:true});
}
async function snapshot(name){await page.screenshot({path:path.join(evidence,name+'.png')});}
async function visibleFeedback(alert){
  await until(async()=>{const rect=await alert.boundingBox();return rect&&rect.y>=0&&rect.y+rect.height<=600;},'feedback visible without manual scrolling');
  assert(await alert.evaluate(node=>node===document.activeElement||document.activeElement?.contains(node)));
}
async function main(){
  fs.mkdirSync(evidence,{recursive:true});
  for(const file of ['apps/web/src/features/RealRoleViews.tsx','apps/web/src/features/GranularRolePolicyEditor.tsx','apps/web/src/data/role-policy-editor.ts','apps/web/src/data/account-labels.ts','apps/web/src/ui/use-account-labels.ts','apps/web/tests/security-granular-fixture.tsx','tools/security-granular-browser.cjs'])if(fs.existsSync(path.join(root,file)))result.sourceHashes[file]=createHash('sha256').update(fs.readFileSync(path.join(root,file))).digest('hex');
  try{
    const {createServer}=await import(pathToFileURL(path.join(web,'node_modules/vite/dist/node/index.js')).href);
    const react=(await import(pathToFileURL(path.join(web,'node_modules/@vitejs/plugin-react/dist/index.js')).href)).default;
    vite=await createServer({root:web,configFile:false,envDir:false,envPrefix:'UNUSED_',cacheDir:path.join(evidence,'vite-cache'),plugins:[react(),{name:'security-granular-fixture',configureServer(server){server.middlewares.use(async(req,res,next)=>{
      if((req.url||'').split('?')[0]!=='/security/platform-roles'){next();return;}
      res.setHeader('Content-Type','text/html');res.end(await server.transformIndexHtml('/','<!doctype html><meta charset="UTF-8"><div id="root"></div><script type="module" src="/tests/security-granular-fixture.tsx"></script>'));
    });}}],resolve:{alias:{react:path.join(web,'node_modules/react'),'react-dom':path.join(web,'node_modules/react-dom')}},define:{'import.meta.env.VITE_DATA_MODE':JSON.stringify('api'),'import.meta.env.VITE_API_BASE_URL':JSON.stringify('/api')},server:{host:'127.0.0.1',port,strictPort:true}});
    await vite.listen();
    browser=await chromium.launch({headless:true,...(process.env.CHROME_EXECUTABLE?{executablePath:process.env.CHROME_EXECUTABLE}:{})});
    result.browserVersion=browser.version();result.browserSelection=process.env.CHROME_EXECUTABLE?'explicit CHROME_EXECUTABLE':'Playwright default';
    const context=await browser.newContext({viewport:{width:760,height:600},reducedMotion:'reduce',serviceWorkers:'block'});
    await context.route('**/*',async route=>{
      const request=route.request(),url=new URL(request.url());
      if(url.origin!==origin){outside.push(url.origin);await route.abort();return;}
      if(!url.pathname.startsWith('/api/')){await route.continue();return;}
      const pathname=url.pathname.slice('/api/v1/'.length),method=request.method(),body=request.postDataJSON();
      calls.push({path:pathname,query:url.search,method,body});const reply=(value,status=200)=>route.fulfill({status,contentType:'application/json',body:JSON.stringify(value)});
      if(pathname==='platform-user-account-labels'&&method==='GET'){
        const ids=url.searchParams.getAll('user_id');
        if(ids.length!==1||ids[0]!==admin||[...url.searchParams.keys()].some(key=>key!=='user_id')||body!==null){
          unexpected.push(method+' '+pathname+url.search);await reply({code:'invalid_account_request'},422);return;
        }
        if(state.accountStatus==='denied'){await reply({code:'account_labels_denied'},403);return;}
        await reply({items:ids.map(platform_user_id=>({platform_user_id,username:state.accountStatus==='available'?memberAccount:null,status:state.accountStatus}))});return;
      }
      if(pathname==='access/session'){await reply({subject_id:admin,subject_type:'human',policy_version:state.version});return;}
      if(pathname==='platform-roles'&&method==='GET'){await reply([{...role,name:state.roleName}]);return;}
      if(pathname==='business-roles'&&method==='GET'){await reply([]);return;}
      if(pathname==='platform-users'&&method==='GET'){await reply([{id:admin,principal_kind:'human',status:'enabled',created_at:'synthetic',updated_at:'synthetic'}]);return;}
      if(pathname==='access/catalog'&&method==='GET'){await reply({actions:catalog});return;}
      if(pathname==='platform-roles/'+roleId+'/assignments'&&method==='GET'){await reply([{id:id(300),role_id:roleId,role_kind:'platform',platform_user_id:admin,status:'active',created_at:'synthetic',updated_at:'synthetic',revoked_at:null}]);return;}
      if(pathname==='access/decisions'&&method==='POST'){
        const denied=state.denyUpdate&&body.resource_type==='permission_policy'&&body.action==='update';
        await reply({subject_id:admin,subject_type:'human',policy_version:state.version,...body,resource_id:body.resource_id??null,decision:denied?'deny':'allow',decision_code:'synthetic-current-policy',reason:'Synthetic',trace_id:id(301),timestamp:'synthetic'});return;
      }
      if(pathname==='access/role-policies/platform/'+roleId){
        if(method==='GET'){
          const value={policy_version:state.version,policies:structuredClone(state.policies)};
          if(state.holdReads){const wait=deferred();state.pendingReads.push(wait);await wait.promise;}
          await reply(value);return;
        }
        if(method==='PUT'){
          if(state.holdWrite)await state.holdWrite.promise;
          if(state.rejectWrite||body.expected_version!==state.version){await reply({code:'conflict'},409);return;}
          assert.equal(body.expected_version,state.version);assert.deepEqual(Object.keys(body).sort(),['expected_version','policies']);
          for(const row of body.policies)assert.deepEqual(Object.keys(row).sort(),Object.keys(input(initial[0])).sort());
          state.version++;state.policies=body.policies.map((row,index)=>({...row,id:id(400+index),role_id:roleId,domain:'platform'}));
          committed.push(structuredClone(body));await reply({policy_version:state.version,policies:state.policies});return;
        }
      }
      unexpected.push(method+' '+pathname);await reply({unexpected:true},500);
    });
    page=await context.newPage();page.setDefaultTimeout(10000);page.on('pageerror',error=>errors.push(error.message));

    for(const status of ['available','unavailable','denied']){
      resetState();state.accountStatus=status;await page.goto(origin+'/security/platform-roles');
      await page.getByText('1 位已绑定用户',{exact:true}).waitFor();
      const trigger=page.getByRole('button',{name:'预览受影响用户',exact:true});
      await until(()=>trigger.isEnabled(),'member impact admission');
      assert.equal(accountReads().length,0);
      const responseReady=page.waitForResponse(response=>new URL(response.url()).pathname==='/api/v1/platform-user-account-labels');
      await trigger.click();const response=await responseReady;await response.finished();
      assert.equal(response.status(),status==='denied'?403:200);
      const impact=page.getByRole('dialog',{name:'权限变更影响',exact:true});
      const label=status==='available'?memberAccount:'账号不可用 · '+admin.slice(0,8);
      await impact.getByText(label,{exact:true}).waitFor();
      assert((await impact.innerText()).includes(admin));
      if(status!=='available')assert(!(await impact.innerText()).includes(memberAccount));
      assert.deepEqual(accountReads().map(call=>({method:call.method,query:call.query})),[{method:'GET',query:'?user_id='+admin}]);
      await page.waitForLoadState('networkidle');const callsAfterRead=calls.length;
      await impact.getByRole('checkbox',{name:'已复核上述明确权限与成员影响范围',exact:true}).check();
      await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
      assert.equal(calls.length,callsAfterRead);assert.equal(accountReads().length,1);
      assert.equal(calls.filter(call=>call.path.endsWith('/profile')).length,0);
      assert.equal(writes().length,0);assert.equal(committed.length,0);assert.deepEqual(state.policies,initial);
      await snapshot('00-member-account-'+status);await page.keyboard.press('Escape');await impact.waitFor({state:'hidden'});
      assert.equal(calls.length,callsAfterRead);
      result.checks.push('member account '+status+': known Human only, full stable ID retained, no profile reads, retries, grants or writes');
    }

    let dialog=await openEditor();
    assert.equal(await dialog.getByLabel('数据范围 1',{exact:true}).inputValue(),'self_owned');
    assert.equal(await dialog.getByLabel('数据范围 2',{exact:true}).inputValue(),'explicit_resources');
    assert.equal(await dialog.getByLabel('效果 3',{exact:true}).inputValue(),'deny');
    assert.equal(await dialog.getByRole('textbox',{name:'环境 3',exact:true}).inputValue(),'PROD');
    for(const [index,scope] of [[4,'organization'],[5,'organization_unit'],[6,'organization_subtree']])assert.equal(await dialog.getByLabel('数据范围 '+index,{exact:true}).inputValue(),scope);
    assert(await dialog.evaluate(node=>node.contains(document.activeElement)));
    await snapshot('01-granular-editor-760x600');
    const focusable='button:not([disabled]),input:not([disabled]),textarea:not([disabled]),select:not([disabled]),[tabindex="0"]';
    const first=dialog.locator(focusable).first();await first.focus();await page.keyboard.press('Shift+Tab');
    assert(await dialog.evaluate(node=>node.contains(document.activeElement)));await page.keyboard.press('Tab');assert(await first.evaluate(node=>node===document.activeElement));
    await page.keyboard.press('Escape');await dialog.waitFor({state:'hidden'});
    assert(await page.getByRole('button',{name:'精细编辑权限策略',exact:true}).evaluate(node=>node===document.activeElement));
    assert.equal(writes().length,0);result.checks.push('760×600 real modal exposes SELF / explicit / three organization scopes / TEST+PROD / DENY; keyboard focus containment, Escape and trigger restoration; zero writes');

    dialog=await openEditor();await dialog.getByRole('textbox',{name:'精确资源 ID 2',exact:true}).fill(registryId+'\n'+thirdRegistryId);
    let save=await review(dialog);await save.scrollIntoViewIfNeeded();
    const box=await save.boundingBox();assert(box&&box.x>=0&&box.x+box.width<=760&&box.y>=0&&box.y+box.height<=600);
    await snapshot('02-exact-review-760x600');await save.click();
    await page.getByText('权限变更已生效 · 策略版本 8',{exact:true}).waitFor();assert.equal(writes().length,1);assert.equal(committed.length,1);
    assert.deepEqual(committed[0].policies,initial.map((row,index)=>index===1?{...input(row),resource_ids:[registryId,thirdRegistryId]}:input(row)));
    result.checks.push('explicit resource edit submits one exact expected-version PUT; untouched SELF, DENY, organization scopes and mixed TEST/PROD retained byte-for-byte as policy inputs');

    dialog=await openEditor();await dialog.getByRole('textbox',{name:'环境 1',exact:true}).fill('PROD');save=await review(dialog);await save.click();
    await page.getByText('权限变更已生效 · 策略版本 8',{exact:true}).waitFor();assert.equal(committed.length,1);
    assert.deepEqual(committed[0].policies,initial.map((row,index)=>index===0?{...input(row),environment:'PROD'}:input(row)));
    result.checks.push('SELF policy environment can change explicitly without flattening its ownership scope or adjacent policies');

    dialog=await openEditor();await dialog.getByRole('button',{name:'添加策略',exact:true}).click();
    assert.equal(await dialog.getByRole('combobox',{name:'数据范围 8',exact:true}).inputValue(),'self_owned');
    assert.equal(await dialog.getByRole('textbox',{name:'环境 8',exact:true}).inputValue(),'');
    await dialog.getByRole('combobox',{name:'资源与动作 8',exact:true}).selectOption('organization/update');
    await dialog.getByRole('combobox',{name:'效果 8',exact:true}).selectOption('deny');
    await dialog.getByRole('combobox',{name:'数据范围 8',exact:true}).selectOption('explicit_resources');
    await dialog.getByRole('textbox',{name:'环境 8',exact:true}).fill('TEST');
    await dialog.getByRole('textbox',{name:'精确资源 ID 8',exact:true}).fill(id(23));save=await review(dialog);await save.click();
    await page.getByText('权限变更已生效 · 策略版本 8',{exact:true}).waitFor();assert.equal(committed.length,1);
    assert.deepEqual(committed[0].policies,[...initial.map(input),{action:'update',resource_type:'organization',effect:'deny',scope:'explicit_resources',resource_ids:[id(23)],environment:'TEST',business_id:null,business_version_id:null}]);
    result.checks.push('new policy starts with SELF and no inferred environment/action; explicit catalog, DENY, target and TEST selections append one exact rule and preserve existing set');

    dialog=await openEditor();await dialog.getByRole('textbox',{name:'精确资源 ID 2',exact:true}).fill('not-a-platform-id');
    await dialog.getByRole('button',{name:'预览精确变更',exact:true}).click();const invalidAlert=dialog.getByRole('alert').filter({hasText:/ID|资源|策略/}).last();await invalidAlert.waitFor();await visibleFeedback(invalidAlert);
    await dialog.getByRole('button',{name:'预览精确变更',exact:true}).click();await visibleFeedback(invalidAlert);
    const invalidSave=dialog.getByRole('button',{name:'保存精确策略',exact:true});assert(await invalidSave.count()===0||await invalidSave.isDisabled());assert.equal(writes().length,0);assert.deepEqual(state.policies,initial);
    await snapshot('03-invalid-resource-id');result.checks.push('invalid exact resource ID preserves draft and blocks review/save with zero mutation; first and repeated validation errors receive focus and enter viewport');

    dialog=await openEditor();await dialog.getByRole('button',{name:'移除策略 3',exact:true}).click();save=await review(dialog);
    assert.match(await dialog.getByRole('table',{name:'保存前策略',exact:true}).innerText(),/明确拒绝/);assert.doesNotMatch(await dialog.getByRole('table',{name:'保存后策略',exact:true}).innerText(),/明确拒绝/);assert.match(await dialog.innerText(),/移除|删除|减少/);await snapshot('04-deny-removal-review');await save.click();
    await page.getByText('权限变更已生效 · 策略版本 8',{exact:true}).waitFor();assert.deepEqual(committed[0].policies,initial.filter((_,index)=>index!==2).map(input));
    result.checks.push('explicit DENY removal remains visible in original/proposed review and requires confirmation before a scoped full replacement');

    dialog=await openEditor();await dialog.getByRole('textbox',{name:'环境 1',exact:true}).fill('PROD');save=await review(dialog);
    state.version=8;state.policies[6].environment='TEST';await save.click();
    const conflictAlert=dialog.getByRole('alert').filter({hasText:/策略版本、完整规则或动作目录/});await conflictAlert.waitFor();await visibleFeedback(conflictAlert);assert.equal(await dialog.getByRole('textbox',{name:'环境 1',exact:true}).inputValue(),'PROD');
    assert.equal(writes().length,0);assert.equal(committed.length,0);assert.match(await dialog.innerText(),/最新|当前|8/);
    await snapshot('05-concurrent-version-conflict');result.checks.push('concurrent version/snapshot change exposes conflict/latest evidence, retains the draft and sends no PUT');

    dialog=await openEditor();await dialog.getByRole('textbox',{name:'环境 1',exact:true}).fill('PROD');save=await review(dialog);state.denyUpdate=true;await save.click();
    await dialog.getByRole('alert').filter({hasText:/权限|无权|许可/}).last().waitFor();assert.equal(writes().length,0);assert.equal(committed.length,0);assert.equal(await dialog.getByRole('textbox',{name:'环境 1',exact:true}).inputValue(),'PROD');
    result.checks.push('permission revoked after review is rechecked before command; no write and draft preserved');

    dialog=await openEditor();await dialog.getByRole('textbox',{name:'环境 1',exact:true}).fill('PROD');save=await review(dialog);state.holdWrite=deferred();
    await save.evaluate(button=>{button.click();button.click();});await until(()=>writes().length===1,'one in-flight PUT');assert.equal(writes().length,1);
    state.holdWrite.resolve();await page.getByText('权限变更已生效 · 策略版本 8',{exact:true}).waitFor();assert.equal(writes().length,1);assert.equal(committed.length,1);
    result.checks.push('two synchronous save clicks produce exactly one pending PUT and one committed synthetic result');

    dialog=await openEditor();await dialog.getByRole('textbox',{name:'环境 1',exact:true}).fill('PROD');save=await review(dialog);state.rejectWrite=true;await save.click();
    await dialog.getByRole('alert').filter({hasText:/409|策略|冲突|版本/}).last().waitFor();assert.equal(writes().length,1);assert.equal(committed.length,0);assert.equal(await dialog.getByRole('textbox',{name:'环境 1',exact:true}).inputValue(),'PROD');
    result.checks.push('server-side conflict rejects command without synthetic state mutation and retains editable draft; no automatic retry');

    dialog=await openEditor();await dialog.getByRole('textbox',{name:'环境 1',exact:true}).fill('PROD');save=await review(dialog);state.holdReads=true;await save.click();
    await until(()=>state.pendingReads.length>0,'held current snapshot read');await page.evaluate(()=>window.securityGranularFixture.replaceSession());
    await dialog.waitFor({state:'hidden'});state.holdReads=false;state.pendingReads.splice(0).forEach(pending=>pending.resolve());
    await until(()=>page.getByRole('button',{name:'精细编辑权限策略',exact:true}).isEnabled(),'new session editor admission');
    assert.equal(writes().length,0);assert.equal(committed.length,0);
    await page.getByRole('button',{name:'精细编辑权限策略',exact:true}).click();dialog=page.getByRole('dialog',{name:'精细编辑权限策略',exact:true});
    await dialog.getByRole('textbox',{name:'环境 1',exact:true}).waitFor();assert.equal(await dialog.getByRole('textbox',{name:'环境 1',exact:true}).inputValue(),'TEST');
    result.checks.push('session replacement during pending reread closes and clears editor; old response cannot write or restore old draft');

    resetState();await page.goto(origin+'/security/platform-roles?fixture=same-role-refresh');
    dialog=page.getByRole('dialog',{name:'精细编辑权限策略',exact:true});await dialog.getByRole('textbox',{name:'环境 1',exact:true}).waitFor();
    await dialog.getByRole('textbox',{name:'环境 1',exact:true}).fill('PROD');save=await review(dialog);
    const readsBeforeRefresh=calls.filter(call=>call.method==='GET'&&call.path==='access/role-policies/platform/'+roleId).length;
    state.version=8;state.policies.push(policy(8,'organization','update',{scope:'explicit_resources',resource_ids:[id(25)]}));state.roleName='同 ID 刷新后的合成角色';
    await page.evaluate(()=>window.securityGranularFixture.refreshRole());await dialog.getByText(new RegExp(state.roleName)).waitFor();
    assert.equal(calls.filter(call=>call.method==='GET'&&call.path==='access/role-policies/platform/'+roleId).length,readsBeforeRefresh);
    assert.equal(await dialog.getByRole('textbox',{name:'环境 1',exact:true}).inputValue(),'PROD');
    assert.equal(await dialog.getByRole('combobox',{name:/^资源与动作 \d+$/}).count(),7);assert.match(await dialog.innerText(),/策略版本 7/);
    await save.click();const refreshedConflict=dialog.getByRole('alert').filter({hasText:/策略版本、完整规则或动作目录/});await refreshedConflict.waitFor();await visibleFeedback(refreshedConflict);
    assert.equal(writes().length,0);assert.equal(committed.length,0);assert.equal(state.policies.length,8);assert.equal(await dialog.getByRole('textbox',{name:'环境 1',exact:true}).inputValue(),'PROD');
    await snapshot('06-same-id-directory-refresh-conflict');
    result.checks.push('fresh same-ID directory object cannot replace reviewed base or discard concurrent new policy; original draft/version retained and current save rejects with zero PUT');

    assert.deepEqual(errors,[]);assert.deepEqual(unexpected,[]);assert.deepEqual(outside,[]);
    result.status='PASS';result.consoleErrors=errors;result.unexpectedRequests=unexpected;result.blockedOrigins=outside;
  }catch(error){
    result.status='FAIL';result.error=String(error);result.consoleErrors=errors;result.unexpectedRequests=unexpected;result.blockedOrigins=outside;process.exitCode=1;
    if(page){try{await snapshot('failure');fs.writeFileSync(path.join(evidence,'failure.txt'),await page.locator('body').innerText());}catch{}}
  }finally{
    if(browser)await browser.close();if(vite)await vite.close();result.finishedAt=new Date().toISOString();fs.writeFileSync(path.join(evidence,'result.json'),JSON.stringify(result,null,2));
    console.log(JSON.stringify({evidence,...result}));
  }
}
main().catch(error=>{console.error(error);process.exitCode=1;});
