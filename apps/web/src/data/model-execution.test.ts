import { expect,it,vi } from 'vitest';
import {HttpResponseError} from './contracts';
import { ConfiguredAnalystClient,modelExecutionMessage,readModelQualification } from './model-execution';
import type { AnalystConversation,AnalystTurn } from './analyst-contract';
import type { MetadataRecord,ModelConfiguration } from './model-governance';
import { initialModelConfiguration } from '../features/model-provider-presets';

const id=(n:number)=>'a8830000-0000-4000-8000-'+String(n).padStart(12,'0');
const stamp='2026-10-12T00:00:00Z';
const row:MetadataRecord<ModelConfiguration>={id:id(1),revision:2,selected_revision:2,disabled:false,configuration:initialModelConfiguration(),verification_status:'unverified',credential_status:'unresolved',verified_capabilities:[],runtime_eligible:false,effective:false,actor_id:id(90),trace_id:id(91),reason:'Synthetic test',created_at:stamp,updated_at:stamp};
const credential={registry_id:row.id,registry_revision:row.revision,credential_reference:`credential://encrypted/${id(80)}/${id(10)}`,generation:id(10),owner_id:id(90),status:'available',expires_at:null,storage:'encrypted_postgres',test_admission:'provider'};
const test={id:id(60),registry_id:row.id,registry_revision:row.revision,credential_generation:id(10),status:'passed',evidence_kind:'synthetic_transport',code:null,attempt_count:1,created_at:stamp,completed_at:stamp,provider_completion_id:id(60)};
const qualified=()=>({registry_id:row.id,registry_revision:row.revision,credential:{...credential},test:{...test},runtime_eligible:true,evidence_kind:'synthetic_transport',diagnostic_code:null});
const conversation={id:id(20),owner_id:id(90),business_id:id(21),status:'active'} as AnalystConversation;
const turn={id:id(30),conversation_id:conversation.id,owner_id:conversation.owner_id,business_id:conversation.business_id,status:'accepted'} as AnalystTurn;

it('decodes exact persistent qualification without relabelling synthetic evidence',()=>{
  const q=readModelQualification(qualified(),row);
  expect(q.credential.storage).toBe('encrypted_postgres');expect(q.evidence_kind).toBe('synthetic_transport');
  expect(modelExecutionMessage(q)).toContain('模拟');expect(JSON.stringify(q)).not.toContain('secret');
});
it('retains the explicit business Analyst execution profile while accepting absent or null legacy fields',()=>{
 expect(readModelQualification({...qualified(),analyst_execution_profile:'business-analyst-max/1'},row).analyst_execution_profile).toBe('business-analyst-max/1');
 expect(readModelQualification({...qualified(),analyst_execution_profile:null},row).analyst_execution_profile).toBeNull();
 expect(readModelQualification(qualified(),row).analyst_execution_profile).toBeUndefined();
});
it.each(['max','business-analyst-max/2',true,{},undefined])('rejects an invalid explicit Analyst execution profile %s',analyst_execution_profile=>{
 expect(()=>readModelQualification({...qualified(),analyst_execution_profile},row)).toThrow();
});
it.each(['revision','generation','owner','missing receipt','status','evidence','unexpected','boolean','credential'])('rejects invalid qualification: %s',fault=>{
  const value=qualified();
  if(fault==='revision')value.registry_revision++;
  if(fault==='generation')value.test.credential_generation=id(11);
  if(fault==='owner')value.credential.owner_id='invalid';
  if(fault==='missing receipt')delete (value.test as Partial<typeof test>).provider_completion_id;
  if(fault==='status')value.test.status='unknown';
  if(fault==='evidence')value.evidence_kind='real_provider';
  if(fault==='unexpected')Object.assign(value,{secret:'must never be read'});
  if(fault==='boolean')Object.assign(value,{runtime_eligible:'true'});
  if(fault==='credential')value.credential.status='unavailable';
  expect(()=>readModelQualification(value,row)).toThrow();
});
it('sends only the exact accepted turn through the selected model, once under concurrent clicks',async()=>{
  const posts:unknown[]=[];
  const request=vi.fn(async(path:string,method?:string,body?:unknown)=>{if(method==='POST'){posts.push(body);expect(path).toBe('/model-registry/'+row.id+'/connection-tests/invoke');return {conversation_id:conversation.id,turn_id:turn.id};}return qualified();});
  const client=new ConfiguredAnalystClient({request});
  const results=await Promise.allSettled([client.invoke(row,conversation,turn),client.invoke(row,conversation,turn)]);
  expect(results.filter(r=>r.status==='fulfilled')).toHaveLength(1);
  expect(posts).toEqual([{conversation_id:conversation.id,turn_id:turn.id}]);
  await client.qualification(row);expect(posts).toHaveLength(1);
});
it.each(['unknown response','mismatched receipt'])('never retries after %s',async fault=>{
  const request=vi.fn(async(_path:string,method?:string)=>{if(method==='POST'){if(fault==='unknown response')throw new Error('synthetic response loss');return {conversation_id:conversation.id,turn_id:id(31)};}return qualified();});
  const client=new ConfiguredAnalystClient({request});
  await expect(client.invoke(row,conversation,turn)).rejects.toThrow();await expect(client.invoke(row,conversation,turn)).rejects.toThrow('已经提交');
  expect(request.mock.calls.filter(c=>c[1]==='POST')).toHaveLength(1);
});
it('dispatches with a platform-shared credential whose custodian differs from the conversation owner',async()=>{
  const q=qualified();q.credential.owner_id=id(92);
  const request=vi.fn(async(_path:string,method?:string)=>method==='POST'?{conversation_id:conversation.id,turn_id:turn.id}:q);
  await new ConfiguredAnalystClient({request}).invoke(row,conversation,turn);
  expect(request.mock.calls.filter(c=>c[1]==='POST')).toHaveLength(1);
});
it.each(['qualification revoked','completed turn','foreign conversation','session changed','disabled model'])('blocks dispatch on %s',async fault=>{
  const q=qualified();if(fault==='qualification revoked')q.runtime_eligible=false;
  const request=vi.fn(async()=>q),client=new ConfiguredAnalystClient({request});
  const selected=fault==='disabled model'?{...row,disabled:true}:row;
  const selectedTurn=fault==='completed turn'?{...turn,status:'questions' as const}:fault==='foreign conversation'?{...turn,conversation_id:id(22)}:turn;
  let checks=0;
  await expect(client.invoke(selected,conversation,selectedTurn,()=>fault!=='session changed'||++checks===1)).rejects.toThrow();
  expect(request.mock.calls.every(c=>c.length<2)).toBe(true);
});

const blockerCases = [
  ['not_tested', '尚未完成连接测试'],
  ['connection_unverified', '当前连接尚未得到确认'],
  ['credential_unavailable', '当前 API 密钥不可用'],
  ['business_disabled', '业务调用尚未开放'],
  ['runtime_unconfigured', '运行配置尚未就绪'],
  ['configuration_changed', '当前配置与连接测试证据不一致'],
  ['permission_denied', '当前账号无权'],
  ['egress_denied', '当前数据外发规则'],
  ['budget_exhausted', '预算或次数已用尽'],
] as const;
it.each(blockerCases)('preserves passed proof and the exact runtime blocker %s without dispatch', async (runtime_blocker, message) => {
  const value = {...qualified(), runtime_eligible: false, runtime_blocker};
  const q = readModelQualification(value, row);
  expect(q.test).toEqual(test);
  expect(q.runtime_blocker).toBe(runtime_blocker);
  expect(modelExecutionMessage(q)).toContain(message);
  const request = vi.fn(async () => value);
  await expect(new ConfiguredAnalystClient({request}).invoke(row, conversation, turn)).rejects.toThrow(message);
  expect(request.mock.calls).toHaveLength(1);
});
it('accepts explicit eligible null and legacy absence without inventing a blocked reason', () => {
  expect(readModelQualification({...qualified(), runtime_blocker: null}, row).runtime_eligible).toBe(true);
  const legacy = readModelQualification({...qualified(), runtime_eligible: false}, row);
  expect(legacy.test?.status).toBe('passed');
  expect(modelExecutionMessage(legacy)).toBe('连接测试已通过；业务调用条件尚未就绪，请查看具体原因');
  expect(modelExecutionMessage(legacy)).not.toMatch(/额度|重新测试/);
});
it.each([
  [true, 'business_disabled'], [true, 'unknown'], [true, undefined],
  [false, null], [false, 'unknown'], [false, undefined], [false, 0], [false, {}],
])('rejects inconsistent runtime eligibility %s / blocker %s', (runtime_eligible, runtime_blocker) => {
  expect(() => readModelQualification({...qualified(), runtime_eligible, runtime_blocker}, row)).toThrow();
});

const savedAccepted=()=>({...turn,request:{expected_conversation_revision:1,expected_business_revision:1,idempotency_key:'synthetic-input',text:'Fictitious description'},input_hash:'a'.repeat(64),message_id:id(31),revision:1,evidence_kind:'test_adapter',job:null,questions:[],proposal_id:null,result_hash:null,trace_id:id(91),created_at:stamp,updated_at:stamp});
it('continues an explicitly selected unstarted turn only after a fresh exact read',async()=>{
  const calls:string[]=[];
  const request=vi.fn(async(path:string,method?:string)=>{calls.push(method??'GET');if(method==='POST')return {conversation_id:conversation.id,turn_id:turn.id};return path.startsWith('/analyst-conversations/')?savedAccepted():qualified();});
  const client=new ConfiguredAnalystClient({request});
  await client.invoke(row,conversation,turn);
  await expect(client.invoke(row,conversation,turn)).rejects.toThrow('已经提交');
  await client.continueAccepted(row,conversation,turn);
  expect(request.mock.calls[2][0]).toBe('/analyst-conversations/'+conversation.id+'/turns/'+turn.id);
  expect(calls).toEqual(['GET','POST','GET','GET','POST']);
  await expect(client.invoke(row,conversation,turn)).rejects.toThrow('已经提交');
});
it.each(['generating','questions','proposal','failed','cancelled','unknown','owner','conversation','turn','job','provider'])('cannot continue fresh %s state',async fault=>{
  const fresh:Record<string,unknown>=savedAccepted();
  if(['generating','questions','proposal','failed','cancelled','unknown'].includes(fault))fresh.status=fault;
  if(fault==='owner')fresh.owner_id=id(99);
  if(fault==='conversation')fresh.conversation_id=id(98);
  if(fault==='turn')fresh.id=id(97);
  if(fault==='job')fresh.job={id:id(96)};
  if(fault==='provider')fresh.execution_kind='provider_execution';
  const request=vi.fn(async()=>fresh);
  await expect(new ConfiguredAnalystClient({request}).continueAccepted(row,conversation,turn)).rejects.toThrow();
  expect(request.mock.calls).toHaveLength(1);
});
it('locks an explicit continuation before its first await and ignores a navigation change',async()=>{
  let release!:(value:unknown)=>void;
  const request=vi.fn(()=>new Promise<unknown>(resolve=>{release=resolve;}));
  const client=new ConfiguredAnalystClient({request});let current=true;
  const first=client.continueAccepted(row,conversation,turn,()=>current);
  await expect(client.continueAccepted(row,conversation,turn)).rejects.toThrow();
  await expect(client.invoke(row,conversation,turn)).rejects.toThrow();
  current=false;release(savedAccepted());await expect(first).rejects.toThrow();
  expect(request.mock.calls).toHaveLength(1);
});
it('a failed fresh read never dispatches and response loss never triggers an automatic continuation',async()=>{
  let phase='read-error';
  const request=vi.fn(async(path:string,method?:string)=>{if(phase==='read-error')throw new Error('Synthetic read failure');if(method==='POST')throw new Error('Synthetic response loss');return path.startsWith('/analyst-conversations/')?savedAccepted():qualified();});
  const client=new ConfiguredAnalystClient({request});
  await expect(client.continueAccepted(row,conversation,turn)).rejects.toThrow();
  expect(request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(0);
  phase='response-loss';await expect(client.continueAccepted(row,conversation,turn)).rejects.toThrow();
  await client.qualification(row);
  await expect(client.invoke(row,conversation,turn)).rejects.toThrow('已经提交');
  expect(request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(1);
});
it('marks dispatch only after read and qualification succeed, including a lost POST response',async()=>{
  let phase='read';const marked=vi.fn();
  const request=vi.fn(async(path:string,method?:string)=>{
    if(phase==='read'||phase==='qualification'&&!path.startsWith('/analyst-conversations/'))throw new Error('Synthetic pre-dispatch read failure');
    if(method==='POST'){expect(marked).toHaveBeenCalledTimes(1);throw new Error('Synthetic response loss');}
    return path.startsWith('/analyst-conversations/')?savedAccepted():qualified();
  });
  const client=new ConfiguredAnalystClient({request});
  await expect(client.continueAccepted(row,conversation,turn,()=>true,marked)).rejects.toThrow();
  phase='qualification';await expect(client.continueAccepted(row,conversation,turn,()=>true,marked)).rejects.toThrow();
  expect(marked).not.toHaveBeenCalled();expect(request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(0);
  phase='post';await expect(client.continueAccepted(row,conversation,turn,()=>true,marked)).rejects.toThrow();
  expect(marked).toHaveBeenCalledTimes(1);expect(request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(1);
});
it('marks regular invoke only at POST, never for a qualification 403, and keeps the attempt locked',async()=>{
 let phase='qualification';const marked=vi.fn();
 const request=vi.fn(async(_path:string,method?:string)=>{if(phase==='qualification'||method==='POST')throw new HttpResponseError(403,'permission','Denied');return qualified();});
 const client=new ConfiguredAnalystClient({request});
 await expect(client.invoke(row,conversation,turn,()=>true,marked)).rejects.toMatchObject({status:403});expect(marked).not.toHaveBeenCalled();
 phase='post';await expect(client.invoke(row,conversation,turn,()=>true,marked)).rejects.toMatchObject({status:403});expect(marked).toHaveBeenCalledOnce();
 await expect(client.invoke(row,conversation,turn,()=>true,marked)).rejects.toThrow('已经提交');expect(request.mock.calls.filter(call=>call[1]==='POST')).toHaveLength(1);
});
it('decodes the explicit analyst reasoning flag and rejects a non-boolean one',()=>{
 for(const flag of [true,false,null])expect(readModelQualification({...qualified(),analyst_execution_profile:'business-analyst-max/1',analyst_reasoning:flag},row).analyst_reasoning).toBe(flag);
 expect(readModelQualification(qualified(),row).analyst_reasoning).toBeUndefined();
 for(const bad of ['yes',1,{}])expect(()=>readModelQualification({...qualified(),analyst_reasoning:bad},row)).toThrow();
});
