import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
import {buildSilentRenewalApp,createSilentRenewalHarness} from './frontend-silent-renewal-harness.mjs';
import {captureDOM,privacyCheck} from './frontend-silent-renewal-cycles.mjs';

const tokenPath='/oidc/protocol/openid-connect/token';
const draft='失败时保留的普通输入（虚构）';
const notice=page=>page.getByText('登录状态已失效',{exact:true}).last();
const counts=h=>h.snapshot().fixture.counts;
const now=page=>page.evaluate(()=>Date.now());
async function pause(h){await h.clock.pauseAt((await now(h.page))+1000);}
async function nextExchange(h,outcome){
  const initial=counts(h).refreshes;h.control.nextRefresh(outcome);
  for(let elapsed=0;elapsed<301000&&counts(h).refreshes===initial;elapsed+=1000)await h.advance(1000);
  assert.equal(counts(h).refreshes,initial+1,'one timer-triggered refresh');
}
function transportCheck(h){
  const s=h.snapshot();
  assert.deepEqual(s.blocked,{external:0,unknown:0,websocket:0},'only registered synthetic requests');
  assert.equal(s.errors.page,0,'no uncaught page errors');
  assert.equal(s.errors.route,0,'no route failures');
  assert.equal(s.errors.clock,0,'every dynamic request uses its browser frame clock');
  assert.equal(s.fixture.counts.businessWrites,0,'no automatic or blocked-action business writes');
  assert.equal(s.fixture.counts.unknown,0,'no unknown fixture routes');
}
async function retainedOrdinary(page,retained){
  assert.equal(page.url(),retained.url,'failure keeps route');
  assert(await page.evaluate(doc=>doc===document,retained.document),'failure keeps Document');
  for(const {node,expected} of retained.nodes){
    assert(await node.evaluate((el,value)=>el.isConnected&&!el.disabled&&el.value===value,expected),'ordinary input remains mounted and readable');
  }
  if(retained.modal)assert(await retained.modal.evaluate(el=>el.isConnected&&el.open),'same native dialog remains open');
  await privacyCheck(page);
}
async function copyableAndBlocked(page,input,value){
  await input.focus();await input.press('ControlOrMeta+A');
  assert(await input.evaluate(el=>el.selectionStart===0&&el.selectionEnd===el.value.length),'native selection remains available');
  assert(await input.evaluate(el=>el.dispatchEvent(new ClipboardEvent('copy',{bubbles:true,cancelable:true}))),'copy default is permitted without reading or replacing system clipboard');
  assert.equal(await input.evaluate(el=>el.dispatchEvent(new ClipboardEvent('paste',{bubbles:true,cancelable:true}))),false,'paste is blocked');
  await input.press('x');await input.press('Enter');
  assert.equal(await input.inputValue(),value,'native typing and Enter cannot edit or submit');
  await privacyCheck(page);
}
async function quietFailure(h){
  await h.advance(1000);const initial=counts(h);
  await h.page.evaluate(()=>{window.dispatchEvent(new Event('focus'));document.dispatchEvent(new Event('visibilitychange'));});
  await h.advance(350000);
  assert.deepEqual(counts(h),initial,'unavailable session does not read, renew, login or write again');
  transportCheck(h);return {noRetry:true,noAutomaticLogin:true,noProtectedRequests:true};
}
async function ordinarySetup(h,kind){
  await h.open(kind);await pause(h);
  const page=h.page,dialog=kind==='approvals'?page.getByRole('dialog',{name:'批准 · 审核（虚构）',exact:true}):undefined;
  const input=dialog?dialog.getByRole('textbox',{name:/^处理原因/}):page.getByRole('textbox',{name:'补充说明',exact:true});
  await input.fill(draft);
  if(dialog)await dialog.getByRole('checkbox',{name:'我已核对并确认批准',exact:true}).check();
  return {input,dialog,retained:await captureDOM(page,[{locator:input,expected:draft}],input,dialog)};
}
async function modelSetup(h,{typed=false,late=false}={}){
  let hold;
  if(late){
    await h.open('models',{editor:false});
    hold=h.control.holdNext('after',{method:'POST',path:'/api/v1/model-registry/'+h.ids.model+'/credential/reveal'});
    await h.page.getByRole('button',{name:'编辑配置',exact:true}).click();await hold.started;
  }else await h.open('models');
  await pause(h);
  const dialog=h.page.getByRole('dialog',{name:'编辑模型配置',exact:true});
  const input=dialog.getByRole('textbox',{name:/^显示名称/}),secret=dialog.getByLabel('API 密钥（可选）',{exact:true});
  if(typed){await input.fill(draft);await secret.fill('SYNTHETIC_TYPED_ONLY');}
  const value=typed?draft:'续期模型（虚构）';
  return {input,secret,dialog,hold,value,retained:await captureDOM(h.page,[{locator:input,expected:value}],input,dialog)};
}
async function secretsCleared(page,secret){
  assert(await secret.evaluate(el=>el.value===''&&el.disabled),'secret input clears and disables');
  assert(await page.evaluate(()=>!document.body.textContent.includes('SYNTHETIC_REVEAL_ONLY')),'revealed secret is absent');
  assert.equal(await page.getByRole('textbox',{name:'已保存密钥的只读显示',exact:true}).count(),0,'saved-key display is removed');
  await privacyCheck(page);
}
async function clearedDraft(page){
  assert(await page.evaluate(value=>![...document.querySelectorAll('input,textarea')].some(el=>el.value===value),draft),'old identity ordinary input is gone');
  assert.equal(await page.locator('dialog[open]').count(),0,'old identity dialog is gone');
  await privacyCheck(page);
}

export async function runFailures(){
  let h,retained,hold,step='memory production build';const reports=[];
  const finish=async(label,details)=>{
    transportCheck(h);const snapshot=h.snapshot();assert.equal(snapshot.fixture.pendingHolds,0);
    if(retained){await retained.dispose();retained=undefined;}
    await h.close();assert.equal(h.context.pages().length,0,'isolated context closes');
    reports.push({label,...details,snapshot});h=undefined;
  };
  try{
    const app=await buildSilentRenewalApp();
    step='network failure preserves original deadline';h=await createSilentRenewalHarness(app);
    let form=await ordinarySetup(h,'business');retained=form.retained;
    const issued=h.snapshot().samples.find(row=>row.path===tokenPath).at,initial=counts(h);
    await nextExchange(h,'network');await h.advance(1000);
    assert.equal(await notice(h.page).count(),0,'network failure does not invalidate unexpired original bearer');
    await form.input.evaluate(el=>el.setSelectionRange(el.value.length,el.value.length));
    await form.input.press('!');assert.equal(await form.input.inputValue(),draft+'!','old valid session remains editable');
    await form.input.fill(draft);await h.advance(Math.max(0,issued+299000-await now(h.page)));
    assert.equal(await notice(h.page).count(),0,'no early expiry before original deadline');
    await h.advance(3000);await notice(h.page).waitFor();await retainedOrdinary(h.page,retained);
    await copyableAndBlocked(h.page,form.input,draft);
    assert.equal(counts(h).issued,initial.issued,'network failure never issued a replacement');
    const network=await quietFailure(h);
    step='explicit recovery logout clears draft';
    await h.page.getByRole('button',{name:'退出平台会话',exact:true}).click();
    await h.page.getByRole('heading',{name:'已退出登录',exact:true}).waitFor();await clearedDraft(h.page);
    assert.equal(counts(h).auth,initial.auth,'logout does not automatically login');
    await finish('network expiry and explicit logout',{...network,originalDeadline:true,ordinaryCopy:true,logout:true});

    step='invalid_grant keeps approval dialog';h=await createSilentRenewalHarness(app);
    form=await ordinarySetup(h,'approvals');retained=form.retained;
    await nextExchange(h,'invalid_grant');await notice(h.page).waitFor();await retainedOrdinary(h.page,retained);
    await copyableAndBlocked(h.page,form.input,draft);await h.page.keyboard.press('Escape');
    assert(await form.dialog.evaluate(el=>el.open),'native Escape cannot dismiss retained dialog');
    assert(await form.dialog.getByRole('button',{name:'确认批准',exact:true}).isDisabled(),'protected confirmation is disabled');
    await form.dialog.getByRole('button',{name:'已处理输入，重新登录',exact:true}).waitFor();
    await finish('invalid_grant approval',{...await quietFailure(h),dialog:true,nativeInputGuard:true});

    for(const outcome of ['malformed','candidate_denied']){
      step=outcome+' model secret cleanup';h=await createSilentRenewalHarness(app);
      form=await modelSetup(h,{typed:outcome==='malformed'});retained=form.retained;
      await nextExchange(h,outcome);await notice(h.page).waitFor();await retainedOrdinary(h.page,retained);
      await secretsCleared(h.page,form.secret);await copyableAndBlocked(h.page,form.input,form.value);
      const save=form.dialog.getByRole('button',{name:'保存配置',exact:true});
      if(!await save.isDisabled())await save.click();
      await finish(outcome+' model',{...await quietFailure(h),secretCleared:true,ordinaryCopy:true});
    }

    step='current 401 and late reveal';h=await createSilentRenewalHarness(app);
    form=await modelSetup(h,{late:true});retained=form.retained;hold=form.hold;
    h.control.failNext({method:'GET',path:'/api/v1/model-registry/'+h.ids.model+'/connection-tests/qualification'},'unauthorized');
    await form.dialog.getByRole('button',{name:'更新测试条件',exact:true}).click();
    await notice(h.page).waitFor();await retainedOrdinary(h.page,retained);await secretsCleared(h.page,form.secret);
    hold.release();hold=undefined;await h.advance(1000);await secretsCleared(h.page,form.secret);
    await retainedOrdinary(h.page,retained);
    await finish('current 401 and late secret response',{...await quietFailure(h),lateSecretIgnored:true});

    for(const subject of ['human2','service']){
      step=subject+' replacement clears old identity';h=await createSilentRenewalHarness(app);
      form=await ordinarySetup(h,'business');retained=form.retained;h.control.nextLogin(subject);
      await nextExchange(h,subject);
      if(subject==='human2')await h.page.locator('.topbar-profile').getByText('fixture-user-two',{exact:true}).waitFor();
      else await h.page.getByText('企业认证校验失败，请重新登录或联系管理员。',{exact:true}).waitFor();
      await clearedDraft(h.page);const settled=counts(h);await h.advance(20000);
      assert.equal(counts(h).auth,settled.auth,'identity rejection has no authorization loop');
      assert.equal(counts(h).tokens,settled.tokens,'identity rejection has no repeated exchange');
      assert.equal(counts(h).refreshes,1,'old identity refresh chain ended');
      await finish(subject+' identity isolation',{oldContentCleared:true,serviceRejected:subject==='service'});
    }

    step='real cross-tab logout';h=await createSilentRenewalHarness(app);
    await h.open('business');const second=await h.newPage();await h.open('approvals',{target:second});await pause(h);
    const input=h.page.getByRole('textbox',{name:'补充说明',exact:true});await input.fill(draft);
    const dialog=second.getByRole('dialog',{name:'批准 · 审核（虚构）',exact:true});
    await dialog.getByRole('textbox',{name:/^处理原因/}).fill(draft);
    const before=counts(h);
    await h.page.getByRole('button',{name:'工作空间',exact:true}).click();
    await h.page.getByRole('menuitem',{name:'退出平台会话',exact:true}).click();
    await h.page.getByRole('heading',{name:'已退出登录',exact:true}).waitFor();
    await second.getByRole('heading',{name:'平台会话已退出',exact:true}).waitFor();
    await clearedDraft(h.page);await clearedDraft(second);await h.advance(350000);
    assert.equal(counts(h).auth,before.auth,'neither tab automatically reauthenticates after logout');
    assert.equal(counts(h).tokens,before.tokens,'both old refresh chains stop');
    await finish('cross-tab logout',{ordinaryAndDialogCleared:true,noAutoLogin:true});
    return {status:'PASS_WITH_LIMITATIONS',checks:['representative original failures','ordinary copy and native input blocking','secret cleanup and late-response isolation','explicit logout and Human/Service/cross-tab identity cleanup','no automatic writes or retry loops'],reports,build:app.summary};
  }catch(error){
    if(h)console.log(JSON.stringify({step,failureKind:['AssertionError','TimeoutError'].includes(error.name)?error.name:'Error',assertion:error.name==='AssertionError'?error.message.split('\n')[0]:undefined,snapshot:h.snapshot()}));
    throw new Error('FAIL: '+step);
  }finally{hold?.release();if(retained)await retained.dispose().catch(()=>{});if(h)await h.close();}
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
  runFailures().then(report=>console.log(JSON.stringify(report,null,2))).catch(error=>{console.error(error.message);process.exitCode=1;});
}
