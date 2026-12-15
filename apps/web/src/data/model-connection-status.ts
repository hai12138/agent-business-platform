import {credentialTargetAllows} from './model-credentials';
import {modelExecutionMessage,readModelQualification,type ModelQualification} from './model-execution';
import type {MetadataRecord,ModelConfiguration} from './model-governance';

export type ModelConnectionStatus={status:'loading'|'unavailable'|'unsupported'|'disabled'|'not_tested'|'pending'|'passed'|'synthetic_passed'|'failed'|'blocked'|'unknown';checkedAt?:string;message?:string};

const failureLines:Readonly<Record<string,string>>={
  provider_destination_denied:'模型地址的解析结果不符合安全规则（云端模型只能解析到公网地址）。',
  provider_connect_failed:'无法连接到模型服务：地址不可达、内网穿透未运行或模型服务未启动，请检查后重试。',
  provider_invalid_key:'API 密钥无效。',
  provider_rejected:'模型服务拒绝了请求（额度、频率或参数）。',
  provider_timeout:'连接模型服务超时。',
  provider_model_unsupported:'模型不存在，或该模型不支持此类型的调用（请检查模型 ID 和模型类型）。',
  provider_request_rejected:'请求参数被模型服务拒绝。',
  provider_rate_limited:'模型服务限流，请稍后再试。',
  provider_service_error:'模型服务内部错误。',
  provider_dimension_mismatch:'返回的向量维度与配置声明的维度不一致。',
  provider_usage_missing:'模型服务没有返回用量，结果未知。',
  provider_sandbox_unavailable:'当前服务器不支持该模型的隔离校验，请升级到最新补丁。',
};
/** The vendor's own message, already sanitized and shortened by the server. */
export function failureDetailSuffix(detail:string|undefined):string{return detail?' 厂商返回：'+detail:'';}
/** One Chinese line for why a test did not pass; unknown codes keep the generic text and show the code. */
export function failureLine(code:string|undefined,generic:string):string{
  if(!code)return generic;
  return Object.hasOwn(failureLines,code)?failureLines[code]:generic+'（'+code+'）';
}

const CONTEXT_LENGTH=/context length|context window|context_length|num_ctx|prompt is too long|maximum context|too many tokens/i;
export const CONTEXT_HINT='模型的上下文长度不足：本地 Ollama 请设置 OLLAMA_CONTEXT_LENGTH=32768（或在 Modelfile 中设置 num_ctx）后重启 Ollama，或换用上下文更长的模型。';
/** Why a model call of the analyst did not pass: the code's Chinese line, the vendor's message and, for a too-short context, the fix. */
export function callFailureText(code:string|undefined,detail:string|undefined):string|null{
  if(!code)return null;
  const line=failureLine(code,'模型调用未完成。')+failureDetailSuffix(detail);
  return detail&&CONTEXT_LENGTH.test(detail)?line+' '+CONTEXT_HINT:line;
}

/** Accept only qualification already checked against its exact current configuration. */
export function connectionStatus(q:ModelQualification):ModelConnectionStatus{
  const test=q.test;
  if(!test)return {status:'not_tested',message:modelExecutionMessage(q)};
  const checkedAt=test.completed_at??undefined;
  if(test.status==='accepted'||!checkedAt)return {status:'pending',message:'测试尚未完成；请读取已有结果，不会自动重试。'};
  if(test.status==='passed')return {status:test.evidence_kind==='real_provider'?'passed':'synthetic_passed',checkedAt,message:modelExecutionMessage(q)};
  const messages={failed:'测试失败，请核对配置和 API 密钥。',blocked:'本次测试被当前权限或安全条件阻止。',unknown:'结果未知；请读取并核对已有结果，不会自动重试。'};
  return {status:test.status,checkedAt,message:failureLine(test.failure_code,messages[test.status])+failureDetailSuffix(test.failure_detail)};
}

/** Read only, bounded, session-scoped; failures never become an untested or old passed result. */
export async function readModelConnectionStatuses(rows:MetadataRecord<ModelConfiguration>[],transport:{request(path:string,method?:string,body?:unknown):Promise<unknown>},current:()=>boolean=()=>true,unresolved:(qualification:ModelQualification)=>'pending'|'unknown'|undefined=()=>undefined):Promise<Record<string,ModelConnectionStatus>>{
  const result:Record<string,ModelConnectionStatus>={};let cursor=0;
  async function read(){
    while(current()&&cursor<rows.length){
      const row=rows[cursor++],key=row.id+':'+row.revision;
      if(row.disabled){result[key]={status:'disabled'};continue;}
      if(!credentialTargetAllows(row,'read')){result[key]={status:'unsupported'};continue;}
      try{
        const value=await transport.request('/model-registry/'+row.id+'/connection-tests/qualification','GET');
        if(!current())return;
        const qualification=readModelQualification(value,row),held=unresolved(qualification);
        result[key]=held?{status:held,message:held==='pending'?'正在核对本次测试结果。':'本次确认结果待核实；旧测试结果不能代替本次确认，不会自动重发。'}:connectionStatus(qualification);
      }catch{
        if(!current())return;
        result[key]={status:'unavailable',message:'无法读取当前连接状态，请重新加载；不会自动发起测试。'};
      }
    }
  }
  await Promise.all(Array.from({length:Math.min(4,rows.length)},read));
  return current()?result:{};
}
