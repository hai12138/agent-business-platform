import { DataError, type RecordModel } from './contracts';
import { PlatformService, platform } from './service';
import { readReleaseSnapshot } from './release-snapshot';
export function stringList(value: unknown): string[] { try { const data:unknown=JSON.parse(String(value??'[]')); return Array.isArray(data)?data.filter((item):item is string=>typeof item==='string'):[]; } catch { return []; } }
export interface AgentModelPolicy { fast:string; reasoning:string; vision:string; reranker:string; fallback:string; concurrency:number; rpm:number; tpm:number; timeout:number; output:number; context:number; retries:number; dailyTokens:number; monthlyBudget:number; dataLocation:'local'|'cloud'; cloudFallback:boolean }
export class AgentWorkspaceService {
  constructor(private readonly data: PlatformService) {}
  modelPolicy(record:RecordModel):AgentModelPolicy {
    const initial:AgentModelPolicy={fast:String(record.fields.model??''),reasoning:'',vision:'',reranker:'',fallback:'',concurrency:1,rpm:60,tpm:10000,timeout:30,output:2048,context:8000,retries:0,dailyTokens:10000,monthlyBudget:0,dataLocation:'local',cloudFallback:false};
    try { return {...initial,...JSON.parse(String(record.fields.model_policy??'{}'))}; } catch { return initial; }
  }
  modelEligibility(model:RecordModel,purpose:string,policy:AgentModelPolicy):string {
    if(model.status!=='enabled')return '模型未启用';
    if(policy.dataLocation==='local'&&model.fields.location!=='local')return '当前策略禁止出云';
    if(model.fields.environment==='TEST')return '当前环境不允许';
    if(!stringList(model.fields.verified_capabilities).includes(purpose))return '所需能力尚未验证或用途不匹配';
    return '';
  }
  policyErrors(policy:AgentModelPolicy,platformPolicy?:RecordModel):Record<string,string> {
    const errors:Record<string,string>={};
    for(const [key,label] of [['concurrency','并发'],['rpm','RPM'],['tpm','TPM'],['output','最大输出Token'],['context','最大上下文'],['dailyTokens','每日Token']] as const)if(!Number.isInteger(policy[key])||policy[key]<1)errors[key]=label+'必须为正整数';
    const ceiling=Number(platformPolicy?.fields.max_timeout);
    if(!Number.isFinite(ceiling)||ceiling<1)errors.platform='平台有效超时边界尚未确认';
    if(!Number.isInteger(policy.timeout)||policy.timeout<1||(Number.isFinite(ceiling)&&policy.timeout>ceiling))errors.timeout='请求超时必须为1–'+String(ceiling)+'秒';
    if(!Number.isInteger(policy.retries)||policy.retries<0)errors.retries='重试次数须为非负整数';
    if(!Number.isFinite(policy.monthlyBudget)||policy.monthlyBudget<0)errors.monthlyBudget='预算须为非负数';
    if(policy.output>policy.context)errors.output='最大输出不得超过上下文窗口';
    if(!platformPolicy||platformPolicy.status!=='enabled')errors.platform='平台有效策略尚未确认';
    if(platformPolicy?.fields.data_location==='local'&&policy.dataLocation!=='local')errors.dataLocation='平台强制仅本地，不能通过下级策略放宽';
    if(platformPolicy?.fields.cloud_fallback===false&&policy.cloudFallback)errors.dataLocation='平台禁止云端回退，不能通过下级策略放宽';
    return errors;
  }
  effectiveModelPolicy(record:RecordModel,platformPolicy?:RecordModel,deployment?:RecordModel):{base:AgentModelPolicy;override:Partial<AgentModelPolicy>;effective?:AgentModelPolicy;errors:Record<string,string>;source:'agent-policy'|'deployment-snapshot';sourceSummary:string} {
    let base=this.modelPolicy(record);const errors:Record<string,string>={};let override:Partial<AgentModelPolicy>={};
    if(deployment){
      if(deployment.fields.agent!==record.id||deployment.fields.version!==record.fields.version)errors.deployment='部署必须引用当前固定 Agent Version';
      try {
        const snapshot:unknown=JSON.parse(String(deployment.fields.model_policy_snapshot??'null')),candidate:unknown=JSON.parse(String(deployment.fields.model_policy_override??'{}'));
        if(!snapshot||typeof snapshot!=='object'||Array.isArray(snapshot))throw new Error('missing snapshot');
        for(const key of Object.keys(base) as (keyof AgentModelPolicy)[])if(!(key in snapshot)||typeof snapshot[key as keyof typeof snapshot]!==typeof base[key])throw new Error('invalid snapshot');
        base=snapshot as AgentModelPolicy;
        if(!candidate||typeof candidate!=='object'||Array.isArray(candidate))throw new Error('invalid override');
        for(const [key,value] of Object.entries(candidate))if(!(key in base)||typeof value!==typeof base[key as keyof AgentModelPolicy])throw new Error('invalid override');
        override=candidate;
      }catch{errors.snapshot='部署策略快照或覆盖来源不可验证';}
    }
    const effective={...base,...override};
    for(const key of ['concurrency','rpm','tpm','timeout','output','context','retries','dailyTokens','monthlyBudget'] as const)if(override[key]!==undefined&&effective[key]>base[key])errors[key]='部署覆盖只能收紧 Agent 约束';
    if(base.dataLocation==='local'&&effective.dataLocation!=='local'||!base.cloudFallback&&effective.cloudFallback)errors.dataLocation='部署覆盖不能放宽 Agent 数据出口边界';
    Object.assign(errors,this.policyErrors(effective,platformPolicy));
    const fixed=deployment?readReleaseSnapshot(deployment)?.agent:{id:record.id,version:String(record.fields.version??''),revision:record.revision};
    const sourceSummary=fixed?'Agent '+fixed.id+' / v'+fixed.version+' / Revision '+fixed.revision:'部署来源快照待验证';
    return {base,override,effective:Object.keys(errors).length?undefined:effective,errors,source:deployment?'deployment-snapshot':'agent-policy',sourceSummary};
  }
  async saveModelPolicy(record:RecordModel,policy:AgentModelPolicy) {
    await this.editable(record);
    const platformPolicy=(await this.data.list('policies')).find(row=>row.fields.scope==='platform');
    const errors=this.policyErrors(policy,platformPolicy);if(Object.keys(errors).length)throw new DataError('validation',Object.values(errors).join('；'));
    const models=await this.data.list('models');
    for(const [key,purpose] of [['fast','Chat'],['reasoning','Reasoning'],['vision','Vision'],['reranker','Rerank'],['fallback','Chat']] as const){if(!policy[key]&&key!=='fast')continue;const model=models.find(row=>row.id===policy[key]);if(!model)throw new DataError('validation','请选择已注册模型');const reason=this.modelEligibility(model,purpose,policy);if(reason)throw new DataError('validation',reason);}
    return this.data.save({...record,fields:{...record.fields,model:policy.fast,model_policy:JSON.stringify(policy),tests_passed:false}});
  }
  private async editable(record:RecordModel) {
    const current=await this.data.get('agents',record.id);
    if(current.revision!==record.revision)throw new DataError('conflict','Agent基础修订已变化，请保留输入并重新确认');
    if(current.status==='Published')throw new DataError('conflict','Agent Version已发布且不可修改，请创建新修订');
  }
  async selectBusinesses(record:RecordModel,businessIds:string[]) {
    await this.editable(record);
    const [businesses,caps,knowledge]=await Promise.all([this.data.list('businesses'),this.data.list('capabilities'),this.data.list('knowledge')]);
    const selected=businesses.filter(row=>businessIds.includes(row.id));
    if(selected.length!==new Set(businessIds).size||selected.some(row=>row.status!=='Published'))throw new DataError('validation','只能选择已发布 Business 与明确版本');
    const selectedCaps=caps.filter(cap=>selected.some(business=>cap.fields.business===business.id&&cap.fields.business_version===business.fields.version&&cap.fields.source_revision===business.revision)&&cap.status==='Published'&&cap.fields.scope==='business');
    if(selected.some(business=>!selectedCaps.some(cap=>cap.fields.business===business.id)))throw new DataError('validation','业务尚无具备发布来源的 Published Business Capability');
    const required=[...new Set(selected.flatMap(business=>business.links.filter(id=>knowledge.some(item=>item.id===id&&item.status==='Published'))))];
    const oldRequired=stringList(record.fields.required_knowledge),extra=record.links.filter(id=>!oldRequired.includes(id)&&knowledge.some(item=>item.id===id));
    return this.data.save({...record,links:[...selectedCaps.map(cap=>cap.id),...new Set([...required,...extra])],fields:{...record.fields,business_ids:JSON.stringify([...new Set(businessIds)]),required_knowledge:JSON.stringify(required),router_confirmed:false,tests_passed:false}});
  }
  async saveKnowledge(record:RecordModel,extraIds:string[]) {
    await this.editable(record);
    const knowledge=await this.data.list('knowledge'),required=stringList(record.fields.required_knowledge);
    if([...required,...extraIds].some(id=>!knowledge.some(row=>row.id===id&&row.status==='Published')))throw new DataError('validation','只能挂载已发布且版本固定的知识');
    const other=record.links.filter(id=>!knowledge.some(row=>row.id===id));
    return this.data.save({...record,links:[...other,...new Set([...required,...extraIds])],fields:{...record.fields,extra_knowledge:JSON.stringify(extraIds.filter(id=>!required.includes(id))),tests_passed:false}});
  }
  async confirmRouter(record:RecordModel,strategy:string) {
    await this.editable(record);if(!strategy.trim())throw new DataError('validation','请确认明确的澄清策略');
    return this.data.save({...record,fields:{...record.fields,strategy,router_confirmed:true,tests_passed:false}});
  }
}
export const agentWorkspace=new AgentWorkspaceService(platform);
