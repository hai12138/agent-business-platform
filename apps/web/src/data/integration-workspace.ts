import { DataError, HttpResponseError, type RecordModel } from './contracts';
import {accessToken} from './access';
import type { CapabilityTestReceipt } from './integration-api';
import type { FieldMapping } from './resource-registry';
import { platform, type PlatformService } from './service';
import { randomId } from './webcrypto';

export class IntegrationWorkspaceService {
 constructor(private readonly data:PlatformService) {}
 mapping(record:RecordModel):Promise<FieldMapping[]>{return this.data.http.integrations.mapping(record);}
 /** User-supplied sample only: no provider dispatch, persisted sample or governance evidence. */
 previewMapping(sample:Record<string,unknown>,fields:FieldMapping[]):Record<string,unknown>{
  if(!fields.length||fields.length>100||new Set(fields.map(field=>field.target)).size!==fields.length)throw new DataError('validation','请确认非重复的输出映射');
  const output:[string,unknown][]=[];
  for(const field of fields){
   if(!field.target||!/^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*$/.test(field.source))throw new DataError('validation','请确认明确的对象字段路径');
   let value:unknown=sample,missing=false;
   for(const key of field.source.split('.')){
    if(!value||typeof value!=='object'||Array.isArray(value))throw new DataError('validation','来源路径类型不匹配');
    if(!Object.hasOwn(value,key)){missing=true;break;}value=Reflect.get(value,key);
   }
   if(missing){if(field.required)throw new DataError('validation','缺少必填来源字段：'+field.source);continue;}
   if(field.transform!=='保持原值'){
    if(typeof value!=='string')throw new DataError('validation','转换只接受字符串');
    if(field.transform==='去除首尾空格')value=value.trim();
    else if(field.transform==='按手机号规则脱敏'){
     if(value.length<8||value.length>20||!/^\+*\d+$/.test(value))throw new DataError('validation','手机号样例格式无效，不返回未脱敏结果');
     value=value.slice(0,3)+'****'+value.slice(-4);
    }else throw new DataError('unsupported','未确认的转换规则');
   }
   output.push([field.target,value]);
  }
  return Object.fromEntries(output);
 }
 testIntent(record:RecordModel,input:Record<string,unknown>,requestId=randomId()):CapabilityTestIntent {
  if(record.source!=='api'||record.module!=='capabilities'||this.data.modeFor('capabilities')!=='api')throw new DataError('validation','真实测试需要 API 模式的精确能力版本');
  if(!input||Array.isArray(input)||typeof input!=='object')throw new DataError('validation','测试输入须为契约 JSON 对象');
  return new CapabilityTestIntent(this.data,structuredClone(record),structuredClone(input),requestId);
 }
}

/** One user-confirmed intent. An uncertain enqueue is never silently reissued. */
export class CapabilityTestIntent {
 sent=false;
 private pending:Promise<CapabilityTestReceipt>|undefined;
 private receipt:CapabilityTestReceipt|undefined;
 constructor(private readonly data:PlatformService,private readonly record:RecordModel,private readonly input:Record<string,unknown>,readonly requestId:string) {}
 confirm():Promise<CapabilityTestReceipt>{
  this.pending??=this.submit();
  return this.pending;
 }
 private async submit():Promise<CapabilityTestReceipt>{
  const actor=accessToken.sessionSnapshot();
  const current=await this.data.get('capabilities',this.record.id);
  if(actor!==accessToken.sessionSnapshot())throw new DataError('permission','会话已变化，请核对原请求');
  if(current.revision!==this.record.revision)throw new DataError('conflict','能力修订已变化，请核对最新契约后重新确认');
  if(!['Review','Test'].includes(current.status))throw new DataError('conflict','需完成独立审查后才能运行真实契约测试');
  this.sent=true;
  try{this.receipt=await this.data.http.integrations.prepareTest(this.record.id,this.requestId,this.input);}
  catch(reason){if(reason instanceof HttpResponseError&&[401,403,404,409,422].includes(reason.status))this.sent=false;throw reason;}
  return this.receipt;
 }
 async refresh():Promise<CapabilityTestReceipt>{
  if(!this.sent)throw new DataError('conflict','测试尚未提交');
  if(!this.receipt){this.receipt=await this.data.http.integrations.testRequest(this.record.id,this.requestId);return this.receipt;}
  this.receipt=await this.data.http.integrations.testResult(this.receipt.id,this.record.id);
  return this.receipt;
 }
}

export const integrationWorkspace=new IntegrationWorkspaceService(platform);
