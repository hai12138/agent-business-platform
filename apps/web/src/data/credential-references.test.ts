import { expect,it } from 'vitest';
import { PlatformService } from './service';
import { MockRepository } from './mock';
import { HttpRepository } from './http';
import { listPreviewCredentialReferences,selectPreviewCredentialReference } from './credential-references';
import { createPreviewCredential,previewModelConnection,saveModelDraft,testModelConnection } from './system-admin';
it('selects only an available source-qualified credential reference for the enabled human and rechecks revocation',async()=>{
 const service=new PlatformService(new MockRepository(),new HttpRepository());const scope={provider:'OpenAI-compatible',environment:'TEST',actorId:'u1'};
 const candidates=await listPreviewCredentialReferences(scope,service);const available=candidates.find(row=>row.name==='model-local-test-key')!;
 expect(available.available).toBe(true);expect(candidates.find(row=>row.name==='model-retired-key')?.available).toBe(false);
 const before=await service.list('models');expect(await selectPreviewCredentialReference(available.id,scope,service)).toBe('credential://demo/model-local-test-key');expect(await service.list('models')).toEqual(before);
 await expect(selectPreviewCredentialReference(available.id,{...scope,actorId:'u2'},service)).rejects.toThrow('访问');
 await expect(selectPreviewCredentialReference(available.id,{...scope,environment:'PROD'},service)).rejects.toThrow('环境');
 const record=await service.get('revisions',available.id);await service.save({...record,status:'revoked'});
 await expect(selectPreviewCredentialReference(available.id,scope,service)).rejects.toThrow('撤销');
 const actor=await service.get('users','u1');await service.save({...actor,status:'disabled'});await expect(listPreviewCredentialReferences(scope,service)).rejects.toThrow('启用');
});
it('new synthetic references are independently eligible and model commands recheck revoked references',async()=>{
 const service=new PlatformService(new MockRepository(),new HttpRepository()),scope={provider:'OpenAI-compatible',environment:'TEST',actorId:'u1'};
 const reference=await createPreviewCredential(scope.provider,scope.environment,service,scope.actorId);
 const selected=(await listPreviewCredentialReferences(scope,service)).find(row=>row.reference===reference)!;expect(selected.available).toBe(true);
 const model=await saveModelDraft({name:'引用撤销测试',fields:{provider:scope.provider,environment:scope.environment,credential_ref:reference,type:'Chat',location:'local',model_id:'reference-recheck',endpoint:'https://adapter.example.test/v1'}},undefined,service,scope.actorId);
 const metadata=await service.get('revisions',selected.id);await service.save({...metadata,status:'revoked'});
 const input={name:model.name,fields:model.fields};
 await expect(previewModelConnection(input,model,service,scope.actorId)).rejects.toThrow('撤销');
 await expect(testModelConnection(model,false,service,scope.actorId)).rejects.toThrow('撤销');
 await expect(saveModelDraft(input,model,service,scope.actorId)).rejects.toThrow('撤销');
 expect(await service.get('models',model.id)).toEqual(model);
});
