import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
import {buildSilentRenewalApp,createSilentRenewalHarness} from './frontend-silent-renewal-harness.mjs';

/** The page returns only a verdict; neither storage contents nor secret values leave it. */
export async function privacyCheck(page) {
  const privateFree=await page.evaluate(()=>{
    const forbidden=/access_token|refresh_token|id_token|synthetic-access-|synthetic-refresh-|synthetic-hint-|SYNTHETIC_REVEAL_ONLY|SYNTHETIC_TYPED_ONLY/i;
    return !forbidden.test(location.href)&&[localStorage,sessionStorage].every(storage=>
      Object.keys(storage).every(key=>!forbidden.test(key)&&!forbidden.test(storage.getItem(key)??'')));
  });
  assert(privateFree,'no credentials or secret inputs in URL or Web Storage');return privateFree;
}

/** Keep handles to public DOM nodes, never an application object or authentication store. */
export async function captureDOM(page,controls,focus,dialog) {
  await focus.focus();await focus.evaluate(node=>node.setSelectionRange(1,6,'backward'));
  const document=await page.evaluateHandle(()=>window.document),nodes=[];
  for(const control of controls){const node=await control.locator.elementHandle();assert(node,'retained input node');nodes.push({node,expected:control.expected,secretDisplay:!!control.secretDisplay});}
  const focused=await focus.elementHandle(),modal=dialog?await dialog.elementHandle():null;
  return {document,nodes,focused,modal,url:page.url(),dispose:async()=>{await document.dispose();for(const {node} of nodes)await node.dispose();await focused.dispose();if(modal)await modal.dispose();}};
}
export async function checkDOM(page,retained) {
  assert.equal(page.url(),retained.url,'route retained');
  assert(await page.evaluate(doc=>document===doc,retained.document),'same Document');
  for(const {node,expected,secretDisplay} of retained.nodes){
    const intact=await node.evaluate((element,{value,secret})=>element.isConnected&&element.ownerDocument===document&&
      (secret?element.getAttribute('aria-readonly')==='true'&&element.textContent.length>0:element.value===value),{value:expected,secret:secretDisplay});
    assert(intact,secretDisplay?'saved synthetic key display retained':'input node and value retained');
  }
  assert(await retained.focused.evaluate(node=>node.isConnected&&document.activeElement===node&&node.selectionStart===1&&node.selectionEnd===6&&node.selectionDirection==='backward'),'focus and backward selection retained');
  assert(await page.evaluate(modal=>modal?modal.isConnected&&modal.open&&document.querySelector('dialog[open]')===modal:!document.querySelector('dialog[open]'),retained.modal),'dialog identity and open state retained');
  await privacyCheck(page);
}
function healthy(snapshot) {
  assert.deepEqual(snapshot.errors,{page:0,console:0,route:0,clock:0},'no browser errors');
  assert.deepEqual(snapshot.blocked,{external:0,unknown:0,websocket:0},'no unexpected requests');
  assert.equal(snapshot.fixture.counts.businessWrites,0,'zero business writes');
  assert.equal(snapshot.fixture.counts.rejected,0,'zero rejected fixture requests');
  assert.equal(snapshot.fixture.counts.unknown,0,'zero unknown API requests');
}
async function threeCycles(h,retained) {
  const initial=h.snapshot().fixture.counts,start=await h.page.evaluate(()=>Date.now());
  for(let cycle=1;cycle<=3;cycle++){
    await h.advance(300000);
    await h.until(()=>h.snapshot().fixture.counts.issued>=initial.issued+cycle&&h.snapshot().fixture.counts.sessions>=initial.sessions+cycle);
    await checkDOM(h.page,retained);const snapshot=h.snapshot();healthy(snapshot);
    assert.equal(snapshot.fixture.counts.auth,initial.auth,'no repeated authorization navigation');
    assert.equal(snapshot.fixture.counts.tokens-snapshot.fixture.counts.refreshes,initial.tokens-initial.refreshes,'no repeated code exchange');
  }
  const elapsed=await h.page.evaluate(()=>Date.now())-start;
  assert(elapsed>=900000,'at least three complete synthetic lifetimes');
  return {cycles:3,elapsed,document:true,nodes:true,values:true,focus:true,selection:true,dialog:true,privacy:true};
}
async function sharedWake(h,retained) {
  const token={method:'POST',path:'/oidc/protocol/openid-connect/token'},initial=h.snapshot(),hold=h.control.holdNext('after',token);
  try {
    // Receipt time, rather than the fixture's earlier issuance sample, owns the timer.
    for(let elapsed=0;elapsed<300000&&h.snapshot().fixture.counts.refreshes===initial.fixture.counts.refreshes;elapsed+=1000)await h.advance(1000);
    assert.equal(h.snapshot().fixture.counts.refreshes,initial.fixture.counts.refreshes+1,'bounded next timer dispatch');await hold.started;
    await h.page.evaluate(()=>{window.dispatchEvent(new Event('focus'));document.dispatchEvent(new Event('visibilitychange'));window.dispatchEvent(new Event('focus'));});
    await h.advance(100);assert.equal(h.snapshot().fixture.counts.refreshes,initial.fixture.counts.refreshes+1,'wake events share timer exchange');
    assert.equal(h.snapshot().fixture.counts.issued,initial.fixture.counts.issued+1,'only one candidate issued');
    await checkDOM(h.page,retained);hold.release();
    await h.until(()=>h.snapshot().fixture.counts.sessions>initial.fixture.counts.sessions);
    await checkDOM(h.page,retained);healthy(h.snapshot());
    return {singleFlight:true,timer:true,focusEvent:true,visibleEvent:true};
  } finally {hold.release();}
}

export async function runCycles() {
  let step='memory production build',h,retained;
  const reports=[];
  try {
    const app=await buildSilentRenewalApp();
    for(const kind of ['business','models','approvals']){
      step=kind+' normal OIDC entry';h=await createSilentRenewalHarness(app);
      await h.open(kind);step=kind+' pause clock';await h.clock.pauseAt((await h.page.evaluate(()=>Date.now()))+1000);step=kind+' capture inputs';
      const page=h.page;
      if(kind==='business'){
        const input=page.getByRole('textbox',{name:'补充说明',exact:true}),value='业务普通说明（虚构）\n保留本段输入与选择。';await input.fill(value);
        retained=await captureDOM(page,[{locator:input,expected:value}],input);
        step='business three lifetimes';const cycles=await threeCycles(h,retained);
        step='timer focus visibility singleflight';const wake=await sharedWake(h,retained);reports.push({kind,cycles,wake});
      }else if(kind==='models'){
        const dialog=page.getByRole('dialog',{name:'编辑模型配置',exact:true}),name=dialog.getByRole('textbox',{name:/^显示名称/});
        const secret=dialog.getByLabel('API 密钥（可选）',{exact:true}),display=dialog.getByRole('textbox',{name:'已保存密钥的只读显示',exact:true});
        retained=await captureDOM(page,[{locator:name,expected:'续期模型（虚构）'},{locator:secret,expected:''},{locator:display,secretDisplay:true}],name,dialog);
        step='saved key three lifetimes';const saved=await threeCycles(h,retained);await retained.dispose();retained=undefined;
        const value='编辑模型配置（虚构）';await name.fill(value);await secret.fill('SYNTHETIC_TYPED_ONLY');
        await display.waitFor({state:'hidden'});
        retained=await captureDOM(page,[{locator:name,expected:value},{locator:secret,expected:'SYNTHETIC_TYPED_ONLY'}],name,dialog);
        step='model input three lifetimes';const cycles=await threeCycles(h,retained);reports.push({kind,saved,cycles});
      }else{
        const dialog=page.getByRole('dialog',{name:'批准 · 审核（虚构）',exact:true}),field=dialog.getByLabel('备注（虚构）',{exact:true}),reason=dialog.getByRole('textbox',{name:/^处理原因/});
        const value='审批字段（虚构）',comment='处理原因（虚构）\n等待人工核对，尚未提交。';await field.fill(value);await reason.fill(comment);
        retained=await captureDOM(page,[{locator:field,expected:value},{locator:reason,expected:comment}],reason,dialog);
        step='approval three lifetimes';reports.push({kind,cycles:await threeCycles(h,retained)});
      }
      await retained.dispose();retained=undefined;const final=h.snapshot();healthy(final);assert.equal(final.fixture.pendingHolds,0);
      await h.close();assert.equal(h.context.pages().length,0,'isolated context closed');reports.at(-1).snapshot=final;h=undefined;
    }
    return {status:'PASS_WITH_LIMITATIONS',checks:['three forms / at least three lifetimes','same document, input, focus, selection and dialogs','saved and typed synthetic secrets separated','singleflight timer and wake events','zero business writes / no credential persistence / cleanup'],reports,build:app.summary};
  } catch(error) {
    if(h)console.log(JSON.stringify({step,failureKind:['AssertionError','TimeoutError'].includes(error.name)?error.name:'Error',assertion:error.name==='AssertionError'?error.message.split('\n')[0]:undefined,snapshot:h.snapshot()}));
    throw new Error('FAIL: '+step);
  } finally {if(retained)await retained.dispose().catch(()=>{});if(h)await h.close();}
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
  runCycles().then(report=>console.log(JSON.stringify(report,null,2))).catch(error=>{console.error(error.message);process.exitCode=1;});
}
