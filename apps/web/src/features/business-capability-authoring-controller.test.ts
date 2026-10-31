import {expect,it,vi} from 'vitest';
import {MemoryAccessToken,type AccessRequest,type AccessService} from '../data/access';
import {adaptBusiness,decodeBlueprint,realBlueprint,type BusinessModelingRepository} from '../data/business-api';
import {fixture,id} from '../data/business-capability-authoring.fixture';
import type {Interview,Proposal} from '../data/business-modeling-contract';
import {HttpResponseError,type RecordModel} from '../data/contracts';
import {CapabilityAuthoringController} from './business-capability-authoring-controller';
function setup(){
 const f=fixture(),token=new MemoryAccessToken();token.accept('synthetic',300);let current=f.record,records:RecordModel[]=[],mode='success',deny=false;
 const access={decide:vi.fn(async({action,resource_type,resource_id}:AccessRequest)=>({subject_id:id(3),subject_type:'human',decision:deny?'deny':'allow',action,resource_type,resource_id}))} as unknown as AccessService;
 function stored(base:RecordModel,interview:Interview):RecordModel {
  const operation=interview.operations[0];if(operation.kind!=='set_capabilities')throw Error();
  const definition:Proposal={id:id(10),business_id:base.id,base_revision:base.revision,interview,proposed:decodeBlueprint({...realBlueprint(base),capabilities:operation.value}),diff:[{section:'capabilities',before:'before',after:'after'}],actor_id:id(3),created_at:'2026-10-31T00:00:00Z',trace_id:id(11),status:'pending',provider:'deterministic'};
  return {id:definition.id,module:'proposals',source:'api',name:'提案',description:interview.statement,status:'Needs Confirmation',revision:base.revision,updatedAt:definition.created_at,links:[base.id],fields:{target:base.id,base_revision:base.revision,s2_proposal:JSON.stringify(definition)}};
 }
 const model={get:vi.fn(async()=>current),resources:vi.fn(async()=>f.roles),proposals:vi.fn(async()=>records),propose:vi.fn(async(base:RecordModel,interview:Interview)=>{
  if(mode==='conflict')throw new HttpResponseError(409,'conflict','revision changed');const proposal=stored(base,interview);records=[proposal];if(mode==='unknown')throw Error('lost');if(mode==='tampered'){const def=JSON.parse(String(proposal.fields.s2_proposal));def.proposed.metadata.purpose='unreviewed';return {...proposal,fields:{...proposal.fields,s2_proposal:JSON.stringify(def)}};}return proposal;
 }),confirm:vi.fn(async(base:RecordModel,proposal:RecordModel)=>{
  const def:Proposal=JSON.parse(String(proposal.fields.s2_proposal));current=adaptBusiness({id:base.id,draft_id:id(9),owner_id:id(3),revision:base.revision+1,blueprint:def.proposed,created_at:'2026-10-31T00:00:00Z',updated_at:'2026-10-31T00:00:01Z'});records=[{...proposal,status:'Confirmed',fields:{...proposal.fields,s2_proposal:JSON.stringify({...def,status:'confirmed'})}}];if(mode==='confirm-unknown')throw Error('lost');return current;
 }),reject:vi.fn(async(_base:RecordModel,proposal:RecordModel)=>({...proposal,status:'Rejected'}))} as unknown as BusinessModelingRepository;
 const controller=new CapabilityAuthoringController(f.record,model,access,token);
 return {...f,token,access,model,controller,setMode:(value:string)=>{mode=value;},deny:()=>{deny=true;},setRecords:(value:RecordModel[])=>{records=value;},current:()=>current};
}
it('saves a proposal separately from confirmation and appends a Business revision only after the second action',async()=>{
 const f=setup();await f.controller.read();await Promise.all([f.controller.propose(f.input),f.controller.propose(f.input)]);
 expect(f.model.propose).toHaveBeenCalledTimes(1);expect(f.model.confirm).not.toHaveBeenCalled();expect(f.current().revision).toBe(7);expect(f.controller.snapshot().proposal?.status).toBe('Needs Confirmation');
 await f.controller.finish(true);expect(f.model.confirm).toHaveBeenCalledTimes(1);expect(f.current().revision).toBe(8);expect(f.controller.snapshot().saved?.revision).toBe(8);expect(f.access.decide).toHaveBeenCalledWith({resource_type:'business_definition',resource_id:id(1),action:'confirm'});
});
it('keeps an unknown proposal locked across remount, recovers with reads, and never repeats the POST',async()=>{
 const f=setup();f.setMode('unknown');await f.controller.propose(f.input);expect(f.controller.snapshot().pending?.kind).toBe('propose');f.controller.dispose();
 const restored=new CapabilityAuthoringController(f.record,f.model,f.access,f.token);restored.activate();await restored.propose(f.input);expect(f.model.propose).toHaveBeenCalledTimes(1);await restored.read();expect(restored.snapshot().pending).toBeUndefined();expect(restored.snapshot().proposal?.id).toBe(id(10));expect(f.model.confirm).not.toHaveBeenCalled();restored.dispose();
});
it('preserves one Business unknown write while another Business is opened and saved',async()=>{
 const f=setup();f.setMode('unknown');await f.controller.propose(f.input);const pending=f.controller.snapshot().pending;f.controller.dispose();
 const other=setup(),otherRecord={...other.record,id:id(30)},otherController=new CapabilityAuthoringController(otherRecord,other.model,other.access,f.token);
 await otherController.propose(other.input);expect(other.model.propose).toHaveBeenCalledTimes(1);expect(otherController.snapshot().pending).toBeUndefined();otherController.dispose();
 const restored=new CapabilityAuthoringController(f.record,f.model,f.access,f.token);expect(restored.snapshot().pending).toBe(pending);await restored.propose(f.input);expect(f.model.propose).toHaveBeenCalledTimes(1);await restored.read();expect(restored.snapshot().pending).toBeUndefined();expect(restored.snapshot().proposal?.id).toBe(id(10));restored.dispose();
});
it('shares a pending write between controllers before either can repeat the POST',async()=>{
 const f=setup(),other=new CapabilityAuthoringController(f.record,f.model,f.access,f.token);f.setMode('unknown');
 await Promise.all([f.controller.propose(f.input),other.propose(f.input)]);expect(f.model.propose).toHaveBeenCalledTimes(1);expect(other.snapshot().pending).toBe(f.controller.snapshot().pending);
 await other.propose(f.input);expect(f.model.propose).toHaveBeenCalledTimes(1);other.dispose();f.controller.dispose();
});
it('does not release an unknown write when no matching persisted proposal is visible',async()=>{
 const f=setup();f.setMode('unknown');await f.controller.propose(f.input);const pending=f.controller.snapshot().pending;f.setRecords([]);await f.controller.read();await f.controller.propose(f.input);expect(f.controller.snapshot().pending).toEqual(pending);expect(f.model.propose).toHaveBeenCalledTimes(1);
});
it('recovers a confirmed proposal without repeating its confirmation',async()=>{
 const f=setup();await f.controller.propose(f.input);f.setMode('confirm-unknown');await f.controller.finish(true);expect(f.controller.snapshot().pending?.kind).toBe('confirm');await f.controller.finish(true);await f.controller.read();expect(f.model.confirm).toHaveBeenCalledTimes(1);expect(f.controller.snapshot().pending).toBeUndefined();expect(f.controller.snapshot().saved?.revision).toBe(8);
});
it('a changed or invalid response cannot become a reviewable success',async()=>{
 const f=setup();f.setMode('tampered');await f.controller.propose(f.input);expect(f.controller.snapshot().pending?.kind).toBe('propose');expect(f.controller.snapshot().proposal).toBeUndefined();expect(f.model.confirm).not.toHaveBeenCalled();
});
it('409 retains the author input and blocks new submission until a current read',async()=>{
 const f=setup(),input=structuredClone(f.input);f.setMode('conflict');await f.controller.propose(f.input);await f.controller.propose(f.input);expect(f.model.propose).toHaveBeenCalledTimes(1);expect(f.controller.snapshot().conflict).toBe(true);expect(f.input).toEqual(input);await f.controller.read();expect(f.controller.snapshot().conflict).toBe(false);
});
it('current read denial clears prior authority and server choices and prevents writes',async()=>{
 const f=setup();await f.controller.read();expect(f.controller.snapshot().roles).toHaveLength(1);f.deny();await f.controller.propose(f.input);expect(f.model.propose).not.toHaveBeenCalled();expect(f.controller.snapshot()).toMatchObject({rights:undefined,roles:[],proposals:[],proposal:undefined});
});
it('same-Human renewal preserves pending work; a changed identity cannot confirm or accept late results',async()=>{
 const f=setup();await f.controller.propose(f.input);f.token.rotate('rotated',300,f.token.credentialSnapshot());expect(f.controller.snapshot().proposal?.id).toBe(id(10));f.token.accept('other',300);await f.controller.finish(true);expect(f.model.confirm).not.toHaveBeenCalled();
});
it('a stored proposal with changes outside capabilities cannot be selected for partial review',async()=>{
 const f=setup();await f.controller.propose(f.input);const proposal=f.controller.snapshot().proposal!,def=JSON.parse(String(proposal.fields.s2_proposal));def.proposed.metadata.purpose='unreviewed';const stored={...proposal,fields:{...proposal.fields,s2_proposal:JSON.stringify(def)}};f.setRecords([stored]);
 const restored=new CapabilityAuthoringController(f.record,f.model,f.access,f.token);await restored.read();restored.select(stored);expect(restored.snapshot().proposal).toBeUndefined();await restored.finish(true);expect(f.model.confirm).not.toHaveBeenCalled();restored.dispose();
});
