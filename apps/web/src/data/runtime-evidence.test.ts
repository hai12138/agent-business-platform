import { expect,it } from 'vitest';
import { PlatformService } from './service';
import { MockRepository } from './mock';
import { HttpRepository } from './http';
import { decideWork } from './operations';
import { applyVerifiedCallback,CallbackIsolationError,replayStoredCallback } from './runtime';
import { projectTraceEvidence } from './trace-evidence';
const setup=()=>new PlatformService(new MockRepository(),new HttpRepository('/api'));

it('keeps the independent synthetic trace associated with only the already recorded completed callback',async()=>{
  const service=setup(),trace=await service.get('traces','trace-synthetic-history'),callback=await service.get('traces','user-example-callback');
  const instance=await service.get('instances','user-completed-example');
  expect(trace.fields.instance).toBe(instance.id);
  expect(projectTraceEvidence(trace).recovery.eventId).toBe(callback.fields.callback_event_id);
  expect(projectTraceEvidence(trace).call.requestId).toBe('DEMO-H5-EXT-001');
  expect(instance.revision).toBe(1);expect(instance.updatedAt).toBe('2026-09-20T03:00:00Z');
  expect((await service.get('traces','trace1')).fields.stage_evidence).toBeUndefined();
});

it('ignores an exact stored replay and isolates a payload conflict without changing completed facts',async()=>{
  const service=setup();await decideWork(await service.get('work','work1'),'approved','确认',service,'u2');
  const before=await service.get('instances','instance1'),input={eventId:'replay-event-001',source:String(before.fields.callback_source),requestId:String(before.fields.external_request_id),instanceId:before.id,version:String(before.fields.version),sequence:1,receivedAt:new Date().toISOString(),signatureVerified:true,result:'succeeded' as const};
  const first=await applyVerifiedCallback(input,service),repeat=await replayStoredCallback(first.evidence.id,service);
  expect(projectTraceEvidence(first.evidence).stages.some(stage=>stage.detail==='本次合成适配器证据校验已记录')).toBe(true);
  expect(first.evidence.fields.callback_digest).toBeTruthy();expect(first.instance.fields.workflow_state).toBe('COMPLETED');
  expect(repeat.duplicate).toBe(true);expect(repeat.evidence.status).toBe('ignored');
  expect(repeat.instance).toEqual(first.instance);
  const error=await applyVerifiedCallback({...input,sequence:4},service).catch(error=>error);
  expect(error).toBeInstanceOf(CallbackIsolationError);
  expect(JSON.parse(String(error.evidence.fields.reason_codes))).toEqual(['duplicate_payload']);
  expect(await service.get('instances',before.id)).toEqual(first.instance);
  await expect(replayStoredCallback('trace1',service)).rejects.toThrow('缺少');
});

it('does not advance business facts when saving verified callback evidence fails',async()=>{
  let saved:string|null=null,fail=false;
  const storage={getItem:()=>saved,setItem:(_key:string,value:string)=>{if(fail&&value.includes('atomic-event-test'))throw new Error('isolated storage failure');saved=value;}};
  const service=new PlatformService(new MockRepository(storage),new HttpRepository('/api'));
  await decideWork(await service.get('work','work1'),'approved','批准合成回调前置',service,'u2');
  const before=await service.get('instances','instance1');fail=true;
  await expect(applyVerifiedCallback({eventId:'atomic-event-test',source:String(before.fields.callback_source),requestId:String(before.fields.external_request_id),instanceId:before.id,version:String(before.fields.version),sequence:1,receivedAt:new Date().toISOString(),signatureVerified:true,result:'succeeded'},service)).rejects.toThrow('storage failure');
  expect(await service.get('instances',before.id)).toEqual(before);
  expect((await service.list('traces')).some(row=>row.fields.callback_event_id==='atomic-event-test')).toBe(false);
});

it('projects stored span outcomes and approved call evidence without inferring a successful stage or exposing arbitrary payload',async()=>{
  const service=setup(),legacy=await service.get('traces','trace1');
  expect(projectTraceEvidence(legacy).stages.every(row=>row.outcome==='unknown')).toBe(true);
  expect(projectTraceEvidence(legacy).call).toEqual({});
  const created=await service.create('traces',{name:'独立合成证据',description:'明确synthetic来源',status:'success',fields:{evidence_kind:'synthetic-preview',stage_evidence:JSON.stringify([{id:'identity',label:'身份解析',detail:'Platform User / 已存授权上下文',outcome:'passed'},{id:'external',label:'ERP动作调用',detail:'首次请求超时，结果未知',outcome:'pending'}]),call_evidence:JSON.stringify({requestId:'DEMO-EXT-TEST',idempotencyKey:'DEMO-EXT-TEST:create',credentialRef:'credential://synthetic/erp',secret:'secret-must-not-project',authorization:'Bearer do-not-display'})},links:[]});
  const view=projectTraceEvidence(created);
  expect(view.stages.map(row=>row.outcome)).toEqual(['passed','pending']);
  expect(view.call).toEqual({requestId:'DEMO-EXT-TEST',idempotencyKey:'DEMO-EXT-TEST:create',credentialRef:'credential://synthetic/erp'});
  expect(JSON.stringify(view)).not.toContain('secret-must-not-project');
  expect(JSON.stringify(view)).not.toContain('Bearer');
  expect(projectTraceEvidence({...legacy,fields:{...legacy.fields,stage_evidence:'not-json'}}).stages.every(row=>row.outcome==='unknown')).toBe(true);
});

it('returns a durable isolated result for untrusted callbacks without advancing the same instance',async()=>{
  const service=setup();await decideWork(await service.get('work','work1'),'approved','审批已确认',service,'u2');
  const before=await service.get('instances','instance1');
  const input={eventId:'untrusted-001',source:String(before.fields.callback_source),requestId:String(before.fields.external_request_id),instanceId:before.id,version:String(before.fields.version),sequence:4,receivedAt:new Date().toISOString(),signatureVerified:false,result:'succeeded' as const};
  const error=await applyVerifiedCallback(input,service).catch(error=>error);
  expect(error).toBeInstanceOf(CallbackIsolationError);
  expect(error.evidence.status).toBe('isolated');
  expect(error.evidence.fields).toMatchObject({event_id:'untrusted-001',sequence:4,instance:before.id,verification:'rejected',business_state_unchanged:true});
  expect(JSON.parse(String(error.evidence.fields.reason_codes))).toEqual(['signature','sequence']);
  expect(await service.get('traces',error.evidence.id)).toEqual(error.evidence);
  expect(await service.get('instances',before.id)).toEqual(before);
  expect((await service.list('audit')).some(row=>row.name==='callback.isolated'&&row.fields.target===before.id&&row.fields.evidence===error.evidence.id)).toBe(true);
});
