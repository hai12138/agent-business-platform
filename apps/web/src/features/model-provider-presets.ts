import {guessedLocation,modelEndpointShapeAllowed,plaintextRisk} from '../data/model-address';
import {openaiCompatibleConfigured} from './ManualModelProbe';
import {defaultModelCallSettings,type ModelConfiguration,type ModelReasoning} from '../data/model-governance';

/** Registry declarations only. Neither a preset nor a valid URL admits a transport. */
export const modelProviderPresets=[
  {value:'DeepSeek',label:'DeepSeek',shortName:'DeepSeek',endpointExample:'https://api.deepseek.com/chat/completions',modelExample:'deepseek-flash',hint:'DeepSeek 官方接口，使用完整 /chat/completions 地址。可选型号：deepseek-flash、deepseek-v4-pro。'},
  {value:'阿里百炼',label:'阿里百炼',shortName:'阿里百炼',endpointExample:'https://dashscope.aliyuncs.com/compatible-mode/v1',modelExample:'qwen3.8-max',hint:'百炼兼容模式根地址。型号以百炼控制台中当前账号可用的为准。'},
  {value:'OpenAI-compatible',label:'OpenAI 兼容（通用）',shortName:'OpenAI 兼容',endpointExample:'https://api.example.com/v1',modelExample:'模型 ID，按服务商文档填写',hint:'填写根地址，平台按模型类型调用 /chat/completions、/embeddings 或 /rerank。'},
  {value:'OpenAI-compatible-local',label:'本地模型（Ollama / vLLM）',shortName:'本地模型',endpointExample:'http://host.docker.internal:11434/v1',modelExample:'qwen3:8b',hint:'模型服务装在本服务器上时填 http://host.docker.internal:11434/v1，并让 Ollama 监听所有地址（OLLAMA_HOST=0.0.0.0）；127.0.0.1 指平台容器自身，不能用。其他机器填它的内网地址，如 http://192.168.1.20:11434/v1。'},
] as const;
type ModelType=ModelConfiguration['type'];
const bailianModelExamples:Record<ModelType,string>={Chat:'qwen3.8-max',Embedding:'qwen3.7-text-embedding',Vision:'qwen3-vl-plus',Reranker:'qwen3.7-text-rerank'};
/** What a preset fills in (only values the admin can use as they are); everything else is a placeholder. */
export function presetPrefill(provider:string,type:ModelType='Chat'):{endpoint:string;model:string}{
  if(provider==='DeepSeek')return {endpoint:'https://api.deepseek.com/chat/completions',model:'deepseek-flash'};
  if(provider==='阿里百炼')return {endpoint:'https://dashscope.aliyuncs.com/compatible-mode/v1',model:type==='Chat'?bailianModelExamples.Chat:''};
  return {endpoint:'',model:''};
}
/** Display name follows provider and model ID until an admin types a different one. */
export function autoModelName(form:Pick<ModelConfiguration,'provider'|'model_id'>):string{
  const model=form.model_id.trim();
  if(!model)return '';
  const short=modelProviderPresets.find(item=>item.value===form.provider)?.shortName??form.provider.trim();
  return short?`${short} · ${model}`:model;
}
/** `next` is the edited form; the name is renamed only while `previous` still carried the automatic name. */
export function followAutoName(previous:ModelConfiguration,next:ModelConfiguration):ModelConfiguration{
  const wasAuto=previous.name===''||previous.name===autoModelName(previous);
  return wasAuto&&next.name===previous.name?{...next,name:autoModelName(next)}:next;
}
export const customModelProvider='__custom_provider__';
export function modelProviderChoice(provider:string){return modelProviderPresets.some(item=>item.value===provider)?provider:customModelProvider;}
export function modelProviderHelp(provider:string,type:ModelType='Chat'){
  const preset=modelProviderPresets.find(item=>item.value===provider);
  if(!preset)return {endpointExample:'https://api.example.com/v1',modelExample:'模型 ID，按服务商文档填写',hint:'填写该供应商的接口地址和模型 ID；平台未内置的协议只能保存配置，不能测试连接。'};
  return provider==='阿里百炼'?{...preset,modelExample:bailianModelExamples[type]}:preset;
}
/** Read-only protocol label; mirrors the server's `approval_protocol`. */
export function modelProtocolLabel(config:ModelConfiguration):string{
  try{
    const url=new URL(config.endpoint);
    if(config.provider==='阿里百炼'&&url.protocol==='https:'&&url.hostname==='dashscope.aliyuncs.com'&&url.port===''&&!url.search&&!url.hash&&['/compatible-mode/v1','/compatible-mode/v1/chat/completions','/compatible-mode/v1/embeddings','/compatible-mode/v1/reranks'].includes(url.pathname.replace(/\/$/,''))){
      if(config.location!=='cloud')return '平台未内置（仅保存配置）';
      return config.type==='Chat'||config.type==='Vision'?'OpenAI 兼容':'百炼兼容模式';
    }
    if(config.provider==='DeepSeek'&&config.endpoint==='https://api.deepseek.com/chat/completions')return config.location==='cloud'&&config.type==='Chat'?'DeepSeek 官方':'平台未内置（仅保存配置）';
  }catch{return '平台未内置（仅保存配置）';}
  return openaiCompatibleConfigured({...config,environment:'TEST'})?'OpenAI 兼容':'平台未内置（仅保存配置）';
}

/** Preset fill for the analyst's highest reasoning; the official DeepSeek route is fixed and needs none. */
/** The model type a new form starts with, from the model ID (the admin can still change it). */
export function detectModelType(modelId:string):ModelType{
  const id=modelId.toLowerCase();
  if(id.includes('rerank'))return 'Reranker';
  if(id.includes('embed'))return 'Embedding';
  if(/(^|[-_.])vl([-_.]|$)|vision|ocr/.test(id))return 'Vision';
  return 'Chat';
}
/** DeepSeek and 阿里百炼 reasoning is handled by the model gateway; only other backends need the setting. */
export function reasoningConfigurable(form:Pick<ModelConfiguration,'type'|'provider'>):boolean{return form.type==='Chat'&&form.provider!=='DeepSeek'&&form.provider!=='阿里百炼';}
export function presetReasoning(provider:string):ModelReasoning|undefined{return provider==='OpenAI-compatible'?'openai_effort':provider==='OpenAI-compatible-local'?'vllm_template':undefined;}

/** Early form feedback mirrors existing metadata constraints; Backend remains authoritative. */
/** Soft hints for a local model address; they never block saving. */
export function modelEndpointWarnings(value:ModelConfiguration):string[]{
  if(value.location!=='local')return [];
  let url:URL;
  try{url=new URL(value.endpoint);}catch{return [];}
  const warnings:string[]=[];
  const host=url.hostname.toLowerCase().replace(/^\[|\]$/g,'');
  if(host==='127.0.0.1'||host==='localhost'||host==='::1')warnings.push('127.0.0.1 / localhost 指平台容器自身，访问不到本机或其他机器上的模型服务。本机的模型服务请填 http://host.docker.internal:端口/v1（并让它监听所有地址），其他机器填它的内网地址。');
  if(!/\/v1\/?$/.test(url.pathname)&&!/\/(chat\/completions|embeddings|rerank)\/?$/.test(url.pathname))warnings.push('Ollama / vLLM 的 OpenAI 兼容地址通常以 /v1 结尾，请确认。');
  return warnings;
}
export function modelConnectionIssues(value:ModelConfiguration):string[]{
  const issues:string[]=[];
  for(const [key,label,max] of [['name','显示名称',160],['provider','供应商 / 兼容协议',80],['model_id','模型 ID',200]] as const){
    if(!value[key].trim()||value[key].length>max)issues.push(`${label}须填写 1–${max} 个字符`);
  }
  try{
    const url=new URL(value.endpoint),authority=value.endpoint.match(/^https?:\/\/([^/]+)/i)?.[1];
    if(!authority||!url.hostname||!['https:','http:'].includes(url.protocol)||value.endpoint.length>2048||/[\s\\?#]/.test(value.endpoint)||authority.includes('@'))throw new Error();
    // Do not accept URL-normalized aliases (127.1, integer/hex hosts) as loopback drafts.
    if(!modelEndpointShapeAllowed(url.protocol,authority.replace(/:\d+$/,'').toLowerCase(),true))throw new Error();
  }catch{
    issues.push('API 地址须为有效的 http:// 或 https:// 地址，不能含账号、密码、查询参数或片段');
    return issues;
  }
  if(plaintextRisk(value.endpoint)==='public'&&value.allow_plaintext_public_http!==true)issues.push(plaintextPublicHttpIssue);
  return issues;
}
export const plaintextPublicHttpIssue='公网 HTTP 地址会以明文传输 API 密钥和对话内容；请改用 HTTPS，或在模型配置里勾选“我了解风险，仍使用 HTTP”后保存';
/** Whether the form offers the plain-http risk acknowledgement: generic providers over http to a public IP or a name. */
export function plaintextRiskApplicable(form:Pick<ModelConfiguration,'provider'|'endpoint'>):boolean{
  return form.provider!=='DeepSeek'&&form.provider!=='阿里百炼'&&plaintextRisk(form.endpoint)!==null;
}

// Public documentation examples only, never operator admission or a verified model claim.
// Source: https://api-docs.deepseek.com/ (checked 2026-10-09).
export function initialModelConfiguration():ModelConfiguration{return {name:'DeepSeek · deepseek-flash',provider:'DeepSeek',model_id:'deepseek-flash',endpoint:'https://api.deepseek.com/chat/completions',type:'Chat',location:'cloud',environment:'TEST',credential_reference:null,call_settings:{...defaultModelCallSettings}};}
/** The location recorded with a draft: DeepSeek / Bailian are public services; any other address follows its
 * form (http means a private server, a private IP literal too); the server derives the final value on save. */
export function withGuessedLocation(form:ModelConfiguration):ModelConfiguration{
  const location=form.provider==='DeepSeek'||form.provider==='阿里百炼'?'cloud':plaintextRisk(form.endpoint)==='public'?'cloud':plaintextRisk(form.endpoint)==='name'?'local':guessedLocation(form.endpoint,form.location);
  const next=location===form.location?form:{...form,location};
  return next.allow_plaintext_public_http!=null&&!(next.allow_plaintext_public_http&&plaintextRiskApplicable(next))?withoutPlaintextAcknowledgement(next):next;
}
export function withoutPlaintextAcknowledgement(form:ModelConfiguration):ModelConfiguration{const next={...form};delete next.allow_plaintext_public_http;return next;}
export const initialModelReason='创建模型配置草稿';
export function applyModelProviderPreset(form:ModelConfiguration,provider:string):ModelConfiguration{
  if(provider===customModelProvider)return {...form,provider:''};
  const was=presetPrefill(form.provider,form.type),now=presetPrefill(provider,form.type);
  const nextForm:ModelConfiguration={...form,provider,
    endpoint:!form.endpoint||form.endpoint===was.endpoint?now.endpoint:form.endpoint,
    model_id:!form.model_id||form.model_id===was.model?now.model:form.model_id};
  if(provider==='DeepSeek')delete nextForm.reasoning;
  else if(form.type==='Chat'&&(form.reasoning==null||form.reasoning===presetReasoning(form.provider))){
    const reasoning=presetReasoning(provider);
    if(reasoning)nextForm.reasoning=reasoning;else delete nextForm.reasoning;
  }
  return withGuessedLocation(nextForm);
}
/** A different model type: type-specific fields follow, and a prefilled Bailian model ID swaps with it. */
export function applyModelType(form:ModelConfiguration,type:ModelType):ModelConfiguration{
  const next:ModelConfiguration={...form,type};
  if(type!=='Embedding')delete next.embedding_dimensions;
  if(type!=='Chat')delete next.reasoning;else if(next.reasoning==null&&presetReasoning(next.provider))next.reasoning=presetReasoning(next.provider);
  const was=presetPrefill(form.provider,form.type),now=presetPrefill(form.provider,type);
  if(!form.model_id||form.model_id===was.model)next.model_id=now.model;
  return next;
}
export function modelConnectionFieldErrors(value:ModelConfiguration):Partial<Record<keyof ModelConfiguration,string>>{
  const errors:Partial<Record<keyof ModelConfiguration,string>>={};
  for(const [key,label,max] of [['name','显示名称',160],['provider','供应商',80],['model_id','模型 ID',200]] as const){
    if(!value[key].trim()||value[key].length>max)errors[key]=`请填写${label}（1–${max} 个字符）`;
  }
  const endpointIssue=modelConnectionIssues({...value,name:'valid',provider:'valid',model_id:'valid'})[0];
  if(endpointIssue)errors.endpoint=endpointIssue;
  return errors;
}
