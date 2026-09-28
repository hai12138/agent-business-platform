import { expect,it } from 'vitest';
import { AnalystMockRepository } from './analyst-mock';
import { analystDraftDefinition,AnalystWorkspaceService } from './analyst-workspace';
import { BusinessWorkspaceService } from './business-workspace';
import { HttpRepository } from './http';
import { MockRepository } from './mock';
import { PlatformService } from './service';

const owner='a5100000-0000-4000-8000-000000000030';

it('asks for an explicit field association when a workflow revision removes a referenced node, retaining the prior ready Draft and history',async()=>{
 const records=new MockRepository(undefined,[]);await records.create('business-roles',{name:'Reviewer',description:'Synthetic existing role',status:'enabled',fields:{version:'1'}});
 const repository=new AnalystMockRepository(records,owner),service=new AnalystWorkspaceService(repository),designer=new BusinessWorkspaceService(new PlatformService(records,new HttpRepository('/api'),'mock'));
 const conversation=await service.start({name:'Explicit node removal',goal:'Do not silently reassign a Human field',channel:'web',idempotency_key:'node-removal-start'});
 const first=await service.send(conversation,1,'Receive → Review','removal-first'),generated=await repository.runPending(conversation,first.id),proposal=await service.proposal(conversation,generated);
 await service.confirm(conversation,generated,proposal,1,'removal-first-confirm');
 const initial=await records.get('businesses',conversation.business_id),review=analystDraftDefinition(initial).workflow?.nodes.find(node=>node.name==='Review'),field=designer.blueprint(initial).fields[0];if(!review)throw new Error('The Review step must exist');
 const edited=await designer.saveField(initial,{...field,nodes:[review.id]}),resource=(await service.resources(conversation,'business_role')).candidates[0];let revision=edited.revision;
 for(const requirement of proposal.proposed.requirements)revision=(await service.bind(conversation,revision,requirement.id,resource)).revision;
 const prior=await records.get('businesses',initial.id),frozen=await service.freeze(conversation,revision),input=await service.send(conversation,revision,'Receive → Notify','remove-review'),completed=await repository.runPending(conversation,input.id);
 expect(completed).toMatchObject({status:'questions',proposal_id:null});
 expect(completed.questions.join(' ')).toContain('字段');
 await expect(service.proposal(conversation,completed)).rejects.toMatchObject({code:'not_found'});
 expect(await records.get('businesses',initial.id)).toEqual(prior);
 expect((await service.messages(conversation)).map(message=>message.role)).toEqual(['user','assistant','user','assistant']);
 expect(await service.proposal(conversation,generated)).toMatchObject({id:proposal.id,status:'confirmed'});
 expect(await service.readiness(conversation)).toMatchObject({test_ready:true,production_ready:false});
 expect(await service.freeze(conversation,revision)).toEqual(frozen);
 expect(frozen.blueprint.ui_fields.find(ui=>ui.field_id===field.id)?.node_ids).toEqual([review.id]);
});

it('preserves explicit Designer UI node references through a revised preview proposal, confirmation and Frozen snapshot',async()=>{
 const records=new MockRepository(undefined,[]);await records.create('business-roles',{name:'Reviewer',description:'Synthetic existing role',status:'enabled',fields:{version:'1'}});
 const analystRepository=new AnalystMockRepository(records,owner),service=new AnalystWorkspaceService(analystRepository),designer=new BusinessWorkspaceService(new PlatformService(records,new HttpRepository('/api'),'mock'));
 const conversation=await service.start({name:'Stable node references',goal:'Retain the explicit field association',channel:'web',idempotency_key:'stable-node-start'});
 const first=await service.send(conversation,1,'Receive → Review','initial-steps'),generated=await analystRepository.runPending(conversation,first.id),proposal=await service.proposal(conversation,generated);
 await service.confirm(conversation,generated,proposal,1,'initial-confirm');
 const initial=await records.get('businesses',conversation.business_id),review=analystDraftDefinition(initial).workflow?.nodes.find(node=>node.name==='Review');if(!review)throw new Error('The explicit Review step must exist');
 const field={id:crypto.randomUUID(),name:'Review evidence',code:'review_evidence',type:'string',required:true,sensitive:false,nodes:[review.id],validation:'{"min_length":1}'};
 const edited=await designer.saveField(initial,field),definition=analystDraftDefinition(edited),input=await service.send(conversation,edited.revision,'Receive → Review → Notify','extended-steps'),completed=await analystRepository.runPending(conversation,input.id),extended=await service.proposal(conversation,completed);
 expect(extended.proposed.workflow?.nodes.find(node=>node.name==='Review')?.id).toBe(review.id);
 expect(extended.proposed.ui_fields).toEqual(definition.ui_fields);
 expect(extended.proposed.fields).toEqual(definition.fields);
 expect(extended.proposed.workflow).toMatchObject({id:definition.workflow?.id,revision:2});
 expect(await records.get('businesses',initial.id)).toEqual(edited);
 const confirmation=await service.confirm(conversation,completed,extended,edited.revision,'extended-confirm');
 const resource=(await service.resources(conversation,'business_role')).candidates[0];let revision=confirmation.business_revision;
 for(const requirement of extended.proposed.requirements)revision=(await service.bind(conversation,revision,requirement.id,resource)).revision;
 expect(await service.readiness(conversation)).toMatchObject({design_ready:true,test_ready:true,production_ready:false});
 const frozen=await service.freeze(conversation,revision);
 expect(frozen).toMatchObject({status:'Frozen',blueprint:{ui_fields:definition.ui_fields}});
 expect(frozen.blueprint.workflow?.nodes.find(node=>node.name==='Review')?.id).toBe(review.id);
 expect(frozen.blueprint.ui_fields.find(ui=>ui.field_id===field.id)?.node_ids).toEqual([review.id]);
});
