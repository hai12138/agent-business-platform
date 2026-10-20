import assert from 'node:assert/strict';
import {buildSilentRenewalApp,createSilentRenewalHarness} from './frontend-silent-renewal-harness.mjs';

let step='memory build',h;
try {
  const app=await buildSilentRenewalApp();
  h=await createSilentRenewalHarness(app);
  step='three production form entries';
  for(const kind of ['business','models','approvals']){
    await h.open(kind);
    assert.deepEqual(await h.page.evaluate(()=>({protocol:location.protocol,secure:isSecureContext})),{protocol:'https:',secure:true});
    assert.equal(h.snapshot().fixture.counts.businessWrites,0);
  }
  const initial=h.snapshot();
  assert.equal(initial.fixture.counts.auth,3);
  assert.equal(initial.fixture.counts.issued,3);
  assert(initial.samples.filter(row=>row.path.endsWith('/auth')).every(row=>row.at>=Date.parse('2026-10-20T00:00:00Z')&&row.at<Date.parse('2026-10-20T00:01:00Z')),'navigation reads the emulated main-frame clock');
  assert(initial.fixture.counts.reveals>0);
  assert.deepEqual(initial.errors,{page:0,console:0,route:0,clock:0});
  assert.deepEqual(initial.blocked,{external:0,unknown:0,websocket:0});
  assert.equal(initial.fixture.counts.rejected,0);
  const paths=new Set(initial.fixture.requests.map(row=>row.path));
  for(const suffix of ['/messages','/readiness','/resources/business_role','/revisions','/connection-tests/qualification','/credential/reveal','/connection-tests/offer','/interaction','/timeline'])
    assert([...paths].some(path=>path.endsWith(suffix)),'production request coverage');
  step='request clock and before/after response holds';
  const token={method:'POST',path:'/oidc/protocol/openid-connect/token'};
  await h.page.getByRole('dialog',{name:'批准 · 审核（虚构）',exact:true}).getByRole('button',{name:'取消',exact:true}).click();
  await h.page.getByRole('dialog').waitFor({state:'hidden'});
  await h.clock.pauseAt((await h.page.evaluate(()=>Date.now()))+1000);
  const count=initial.fixture.counts.issued,before=h.control.holdNext('before',token);
  const start=await h.page.evaluate(()=>Date.now());
  await h.advance(100000);const reads=h.snapshot().fixture.counts.reads;
  await h.page.getByRole('button',{name:'刷新',exact:true}).click();
  await h.until(()=>h.snapshot().fixture.counts.reads>reads);
  await h.advance(170000);await before.started;
  assert.equal(h.snapshot().fixture.counts.issued,count);
  await h.advance(1000);const releaseTime=await h.page.evaluate(()=>Date.now());before.release();
  await h.until(()=>h.snapshot().fixture.counts.issued===count+1);
  await h.until(()=>h.snapshot().fixture.counts.sessions>initial.fixture.counts.sessions);
  const first=h.snapshot().samples.filter(row=>row.path===token.path).at(-1);
  assert(first.at>=releaseTime,'before hold samples only after release');
  assert(h.snapshot().samples.some(row=>row.path.startsWith('/api/')&&row.at>start&&row.at<releaseTime),'API samples precede the large advance endpoint');
  const after=h.control.holdNext('after',token);
  await h.advance(270000);await after.started;
  const generated=h.snapshot().samples.filter(row=>row.path===token.path).at(-1);
  assert.equal(h.snapshot().fixture.counts.issued,count+2);
  await h.advance(1000);after.release();await h.until(()=>h.snapshot().fixture.pendingHolds===0);
  assert.deepEqual(h.snapshot().samples.filter(row=>row.path===token.path).at(-1),generated,'held response is not regenerated');
  assert.equal(h.snapshot().fixture.counts.businessWrites,0);
  assert.deepEqual(h.snapshot().errors,{page:0,console:0,route:0,clock:0});
  assert.equal(h.snapshot().fixture.counts.rejected,0);
  step='bounded network isolation negatives';
  const blocked=await h.page.evaluate(async()=>Promise.all(['/fixture-unregistered','https://blocked.invalid/fixture'].map(async url=>{
    try{await fetch(url);return false;}catch{return true;}
  })));
  assert.deepEqual(blocked,[true,true]);
  await h.until(()=>h.snapshot().errors.console===2);
  assert.deepEqual(h.snapshot().blocked,{external:1,unknown:1,websocket:0});
  step='destroyed request frame fails closed';
  const held=h.control.holdNext('before',{method:'GET',path:'/api/v1/access/session'});
  const other=await h.newPage();const navigation=other.goto(h.origin+h.routes.business,{waitUntil:'domcontentloaded'}).catch(()=>{});
  await held.started;await other.close();held.release();await navigation;
  await h.until(()=>h.snapshot().errors.clock===1);
  const final=h.snapshot();
  assert.deepEqual(final.errors,{page:0,console:2,route:0,clock:1});
  assert.deepEqual(final.blocked,{external:1,unknown:1,websocket:0});
  assert.equal(final.fixture.counts.rejected,0);assert.equal(final.fixture.counts.unknown,0);assert.equal(final.fixture.counts.businessWrites,0);
  assert.equal(final.fixture.pendingHolds,0);
  await h.close();assert.equal(h.context.pages().length,0);
  console.log(JSON.stringify({status:'PASS_WITH_LIMITATIONS',checks:['production App / real OIDC / three forms','HTTPS secure context','per-request clock / two hold phases','fail-closed external, unknown and destroyed frame','zero business writes / cleanup'],...final,build:app.summary},null,2));
} catch {
  if(h)console.log(JSON.stringify(h.snapshot()));
  console.error('FAIL: '+step);process.exitCode=1;
} finally { if(h)await h.close(); }
