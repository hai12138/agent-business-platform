import { expect, it } from 'vitest';
import { PlatformService } from './service';
import { MockRepository } from './mock';
import { HttpRepository } from './http';
import { retrieve, confirmKnowledgeVerification, bindKnowledgeRequirement, saveKnowledgeSettings, processDocument } from './resources';

const setup = () => new PlatformService(new MockRepository(undefined, []), new HttpRepository('/api'));
it('localizes FAQ citation location without changing raw sources, content or retrieval facts',async()=>{
 const service=setup(),content='FAQ question\nOriginal answer';
 const library=await service.create('knowledge',{name:'FAQ library',description:'',fields:{version:'0.1.0-draft',index_id:'raw-index'}});
 const doc=await service.create('documents',{name:'FAQ source',description:'',status:'待检索验证',fields:{knowledge:library.id,source_type:'faq',content,index_id:'raw-index'}});
 expect(await retrieve('FAQ',library.id,service)).toEqual([{id:doc.id,title:'FAQ source',excerpt:content,source:library.id,score:1,version:'0.1.0-draft',index:'raw-index',location:'常见问题正文'}]);
 expect(await service.get('documents',doc.id)).toEqual(doc);
 expect(await service.get('knowledge',library.id)).toEqual(library);
});
it('exposes parsing and indexing as draft processing before retrieval can verify the new index',async()=>{
 const service=setup();
 const library=await service.create('knowledge',{name:'解析草稿',description:'',fields:{version:'0.1.0-draft',index_id:'old-index',verification_confirmed:true,verification_index:'old-index'}});
 const document=await service.create('documents',{name:'处理文本',description:'',status:'待解析',fields:{knowledge:library.id,content:'公开样例资料，仅用于解析过程验证。'}});
 const processing=processDocument(document,false,service);processing.catch(()=>{});
 await new Promise(resolve=>setTimeout(resolve,30));
 expect((await service.get('documents',document.id)).status).toBe('解析中');
 const completed=await processing;
 expect(completed.status).toBe('待检索验证');
 const changed=await service.get('knowledge',library.id);
 expect(changed.fields.verification_confirmed).toBe(false);
 expect(changed.fields.index_id).not.toBe('old-index');
});
it('retrieval returns scoped citations without confirming the knowledge version', async () => {
  const service = setup();
  const library = await service.create('knowledge', { name: '安全资料', description: '', fields: { version: '1.0.0-draft', index_id: 'index-a' } });
  const doc = await service.create('documents', { name: '安全规范', description: '', status: '待检索验证', fields: { knowledge: library.id, content: '必须核验安全材料', index_id: 'index-a' } });
  const hits = await retrieve('安全', library.id, service);
  expect(hits.map(hit => hit.id)).toEqual([doc.id]);
  expect((await service.get('documents', doc.id)).status).toBe('待检索验证');
  expect((await service.get('knowledge', library.id)).fields.verification_confirmed).toBeUndefined();
});
it('rechecks registered access roles and invalidates verification when settings change',async()=>{
 const service=setup();
 const manager=await service.create('platform-roles',{name:'资料管理员',description:'',status:'enabled',fields:{}});
 const reader=await service.create('business-roles',{name:'授权审阅人',description:'',status:'enabled',fields:{}});
 const library=await service.create('knowledge',{name:'已验证草稿',description:'',fields:{access:'旧范围',verification_confirmed:true,verification_index:'index-a',index_id:'index-a'}});
 const changed=await saveKnowledgeSettings(library,{manager_role:manager.id,retrieval_role:reader.id},service);
 expect(changed.fields.access).toBe('授权审阅人');
 expect(changed.fields.verification_confirmed).toBe(false);
 expect(changed.fields.verification_index).toBe('');
 await service.save({...reader,status:'disabled'});
 await expect(saveKnowledgeSettings(changed,{manager_role:manager.id,retrieval_role:reader.id},service)).rejects.toThrow('启用');
});
it('requires explicit current-index verification and published version coverage before binding', async () => {
  const service = setup();
  const library = await service.create('knowledge', { name: '安全资料', description: '', fields: { version: '1.0.0-draft', index_id: 'index-a' } });
  const doc = await service.create('documents', { name: '安全规范', description: '', status: '待检索验证', fields: { knowledge: library.id, content: '必须核验安全材料', index_id: 'index-a' } });
  const requirement = await service.mock.create('requirements', { name: '安全材料', description: '业务分析生成', status: 'Missing Dependency', fields: { origin: 'business-analysis', business: 'business-a', source_node: '核验', required: true } });
  await expect(confirmKnowledgeVerification(library, '安全', { coverage: false, validity: true, access: true }, service)).rejects.toThrow('核实');
  await expect(bindKnowledgeRequirement(requirement, library, { coverage: true, validity: true, access: true }, service)).rejects.toThrow('已发布');
  const verified = await confirmKnowledgeVerification(library, '安全', { coverage: true, validity: true, access: true }, service);
  expect((await service.get('documents', doc.id)).status).toBe('已验证');
  expect(verified.fields.verification_index).toBe('index-a');
  const published = await service.publish(verified);
  await expect(bindKnowledgeRequirement(requirement, published, { coverage: true, validity: false, access: true }, service)).rejects.toThrow('核实');
  const bound = await bindKnowledgeRequirement(requirement, published, { coverage: true, validity: true, access: true }, service);
  expect(bound.fields.knowledge).toBe(published.id);
  expect(bound.fields.version).toBe('1.0.0');
  expect(bound.links).toContain(published.id);
  expect(bound.status).toBe('Confirmed');
});
