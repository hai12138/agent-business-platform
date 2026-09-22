import type {RecordModel} from './contracts';
import {previewFeedback} from './feedback';

/** Explicit, ephemeral Figma examples. Never persisted or evidence of a real request. */
export function showModelFeedbackExample(kind:'conflict'|'quota',record:RecordModel):void {
 if(kind==='conflict'){
  const attempted:RecordModel={...record,id:'preview-conflict:'+record.id,module:'revisions',name:record.name+' · 独立合成冲突示例（未发生真实冲突）',description:'只供共享反馈展示，不存储到仓库',status:'Draft',revision:1,fields:{synthetic:true,example:'未保存的覆盖输入'},links:[]};
  previewFeedback.show({kind:'conflict',attempted,latest:{...attempted,revision:2,fields:{synthetic:true,example:'另一编辑者的合成覆盖输入'}}});
  return;
 }
 previewFeedback.show({kind:'execution',title:'配额与排队超时 · 独立合成示例',reason:'合成示例：资源池达到上限，排队超时；没有真实请求',execution:'not_started',policy:'仅演示继承策略与有界排队，不改变实际配额',policyHref:'/settings/model-policy'});
}
