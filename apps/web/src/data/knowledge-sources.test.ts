import { expect,it } from 'vitest';
import { createKnowledgeSource } from './resources';
import { PlatformService } from './service';
import { MockRepository } from './mock';
import { HttpRepository } from './http';
it('registers a supplied FAQ preview through the repository and blocks published knowledge changes',async()=>{
  const service=new PlatformService(new MockRepository(),new HttpRepository('/api'));
  const draft=await service.get('knowledge','knowledge2');
  const doc=await createKnowledgeSource(draft,'faq','如何办理？','填写事项并确认申请。','',service);
  expect((await service.get('documents',doc.id)).fields.source_type).toBe('faq');
  expect(doc.status).toBe('待解析');
  await expect(createKnowledgeSource(await service.get('knowledge','knowledge1'),'web','网站资料','预览内容','https://example.test',service)).rejects.toThrow('已发布');
});
