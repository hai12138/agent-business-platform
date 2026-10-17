import { expect,it } from 'vitest';
import { createKnowledgeSource } from './resources';
import { PlatformService } from './service';
import { MockRepository } from './mock';
import { HttpRepository } from './http';
it('registers a supplied FAQ preview through the repository and blocks published knowledge changes',async()=>{
  const service=new PlatformService(new MockRepository(),new HttpRepository('/api'));
  const draft=await service.get('knowledge','knowledge2');
  const content='如何办理？\n填写事项并确认申请。';
  const doc=await createKnowledgeSource(draft,'faq','如何办理？',content,'',service);
  expect((await service.get('documents',doc.id)).fields.source_type).toBe('faq');
  expect(doc.description).toBe('常见问题知识来源');
  expect(doc.fields).toMatchObject({knowledge:draft.id,source_type:'faq',source_url:'',content,type:'text/plain',size:new Blob([content]).size});
  expect(doc.status).toBe('待解析');
  const web=await createKnowledgeSource(draft,'web','FAQ source','原始网页预览\n第二行','https://example.test/FAQ?q=raw',service);
  expect(web).toMatchObject({name:'FAQ source',description:'网页知识来源（仅预览，不抓取网络）',fields:{source_type:'web',source_url:'https://example.test/FAQ?q=raw',content:'原始网页预览\n第二行'}});
  await expect(createKnowledgeSource(await service.get('knowledge','knowledge1'),'web','网站资料','预览内容','https://example.test',service)).rejects.toThrow('已发布');
});
