import {expect,it} from 'vitest';
import {PlatformService} from './service';
import {MockRepository} from './mock';
import {HttpRepository} from './http';
import {previewFeedback} from './feedback';
import {showModelFeedbackExample} from './model-feedback-examples';

it('opens explicitly synthetic model governance examples without changing Agent or Deployment facts',async()=>{
 const service=new PlatformService(new MockRepository(),new HttpRepository()),agent=await service.get('agents','agent1'),deployment=await service.get('deployments','deploy1');
 showModelFeedbackExample('conflict',agent);
 const conflict=previewFeedback.snapshot();expect(conflict?.kind).toBe('conflict');
 if(conflict?.kind!=='conflict')throw new Error('Expected conflict feedback');
 expect(conflict.attempted.name).toContain('独立合成冲突示例');expect(conflict.attempted.name).toContain('未发生真实冲突');
 expect(conflict.attempted.fields.synthetic).toBe(true);expect(conflict.latest.fields.synthetic).toBe(true);expect(conflict.latest.revision).toBeGreaterThan(conflict.attempted.revision);
 showModelFeedbackExample('quota',agent);
 expect(previewFeedback.snapshot()).toMatchObject({kind:'execution',title:'配额与排队超时 · 独立合成示例',execution:'not_started',policyHref:'/settings/model-policy'});
 expect(await service.get('agents',agent.id)).toEqual(agent);expect(await service.get('deployments',deployment.id)).toEqual(deployment);previewFeedback.close();
});
