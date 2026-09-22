import { DataError,type RecordModel } from './contracts';
import { previewFeedback } from './feedback';
import type { PlatformService } from './service';
/** Consumes synthetic adapter outcomes only. It is not a scheduler, quota engine or Permission Decision. */
export async function requirePreviewModelAdmission(agent:RecordModel,service:PlatformService){
  if(service.modeFor('traces')==='api')throw new DataError('unsupported','模型执行回执尚无 API Contract');
  const evidence=(await service.list('traces')).filter(row=>row.fields.kind==='model-admission'&&row.fields.agent===agent.id).at(-1);
  if(!evidence)return;
  const capacity=Number(evidence.fields.capacity),active=Number(evidence.fields.active);
  const queueSeconds=Number(evidence.fields.queue_seconds),timeout=Number(evidence.fields.queue_timeout);
  const numbers=[capacity,active,queueSeconds,timeout];const valid=numbers.every(value=>Number.isFinite(value)&&value>=0)&&capacity>0;
  if(evidence.fields.synthetic===true&&evidence.status==='available'&&evidence.fields.execution==='not_started'&&valid&&active<capacity&&queueSeconds<=timeout)return;
  const execution=evidence.fields.execution==='not_started'?'not_started':'unknown';
  const reason=execution==='unknown'?'执行结果未知，请先核查记录':evidence.status==='budget_exceeded'?'预算已超过硬上限，当前请求未执行':evidence.status==='queue_timeout'?'当前请求未执行：排队已超时':'执行回执不完整，当前请求已阻断';
  previewFeedback.show({kind:'execution',title:'Usage / Quota / Cost 限制',reason,execution,policy:String(evidence.fields.policy_source||'策略来源待核对'),policyHref:'/agents/'+encodeURIComponent(agent.id)+'/model-policy',capacity:valid?capacity:undefined,active:valid?active:undefined});
  throw new DataError('conflict',reason);
}
