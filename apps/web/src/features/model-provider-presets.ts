import {modelEndpointAllowed} from '../data/model-address';
import {defaultModelCallSettings,type ModelConfiguration,type ModelReasoning} from '../data/model-governance';

/** Registry declarations only. Neither a preset nor a valid URL admits a transport. */
export const modelProviderPresets=[
  {value:'DeepSeek',label:'DeepSeek',endpointExample:'https://api.deepseek.com/chat/completions',modelExample:'deepseek-flash',hint:'使用完整 /chat/completions 地址；可编辑示例不代表已获准调用。'},
  {value:'阿里百炼',label:'阿里百炼',endpointExample:'https://dashscope.aliyuncs.com/compatible-mode/v1',modelExample:'text-embedding-v4',hint:'使用百炼兼容模式根地址。对话、向量、视觉和重排模型都可以，模型 ID 按百炼文档填写。示例不是唯一可用型号。'},
  {value:'OpenAI-compatible',label:'OpenAI 兼容（通用）',endpointExample:'https://api.example.com/v1',modelExample:'my-chat-model',hint:'填写根地址，平台按模型类型调用 /chat/completions、/embeddings 或 /rerank。启用前需管理员批准。'},
  {value:'OpenAI-compatible-local',label:'本地模型（Ollama / vLLM）',endpointExample:'http://localhost:11434/v1',modelExample:'llama3.1',hint:'本地 OpenAI 兼容服务根地址，可以是本机或内网地址（如 http://192.168.1.20:8000/v1），不要用 127.0.0.1 指向其他机器，也不要用 Docker 内部地址；启用前需管理员批准。'},
] as const;
/** Preset fill for the analyst's highest reasoning; the official DeepSeek route is fixed and needs none. */
export function presetReasoning(provider:string):ModelReasoning|undefined{return provider==='阿里百炼'?'qwen':provider==='OpenAI-compatible'?'openai_effort':provider==='OpenAI-compatible-local'?'vllm_template':undefined;}
export const customModelProvider='__custom_provider__';
export function modelProviderChoice(provider:string){return modelProviderPresets.some(item=>item.value===provider)?provider:customModelProvider;}
export function modelProviderHelp(provider:string){return modelProviderPresets.find(item=>item.value===provider)??{endpointExample:'https://api.example.com/v1',modelExample:'my-chat-model',hint:'填写该供应商的非秘密配置；未知供应商可保存草稿，但不代表平台已支持其协议。'};}

/** Early form feedback mirrors existing metadata constraints; Backend remains authoritative. */
export function modelConnectionIssues(value:ModelConfiguration):string[]{
  const issues:string[]=[];
  for(const [key,label,max] of [['name','显示名称',160],['provider','供应商 / 兼容协议',80],['model_id','模型 ID',200]] as const){
    if(!value[key].trim()||value[key].length>max)issues.push(`${label}须填写 1–${max} 个字符`);
  }
  try{
    const url=new URL(value.endpoint),authority=value.endpoint.match(/^https?:\/\/([^/]+)/i)?.[1];
    if(!authority||!url.hostname||!['https:','http:'].includes(url.protocol)||value.endpoint.length>2048||/[\s\\?#]/.test(value.endpoint)||authority.includes('@'))throw new Error();
    // Do not accept URL-normalized aliases (127.1, integer/hex hosts) as loopback drafts.
    if(url.protocol==='http:'&&!modelEndpointAllowed(url.protocol,authority.replace(/:\d+$/,'').toLowerCase(),value.location))throw new Error();
  }catch{
    issues.push('API 地址须为有效 HTTPS 地址，不能含账号、密码、查询参数或片段；HTTP 地址仅限位置为“本地”的模型，且须是回环或内网地址');
  }
  return issues;
}

// Public documentation examples only, never operator admission or a verified model claim.
// Source: https://api-docs.deepseek.com/ (checked 2026-10-09).
export function initialModelConfiguration():ModelConfiguration{return {name:'DeepSeek 测试模型',provider:'DeepSeek',model_id:'deepseek-flash',endpoint:'https://api.deepseek.com/chat/completions',type:'Chat',location:'cloud',environment:'TEST',credential_reference:null,call_settings:{...defaultModelCallSettings}};}
export const initialModelReason='创建模型配置草稿';
const presetFillsExample=(provider:string)=>provider==='DeepSeek'||provider==='阿里百炼'||provider==='OpenAI-compatible'||provider==='OpenAI-compatible-local';
export function applyModelProviderPreset(form:ModelConfiguration,provider:string):ModelConfiguration{
  if(provider===customModelProvider)return {...form,provider:''};
  const previous=modelProviderPresets.find(item=>item.value===form.provider),next=modelProviderPresets.find(item=>item.value===provider);
  const nextForm:ModelConfiguration={...form,provider,
    location:provider==='OpenAI-compatible-local'?'local':form.location,
    endpoint:!form.endpoint||form.endpoint===previous?.endpointExample?(presetFillsExample(provider)?next!.endpointExample:''):form.endpoint,
    model_id:!form.model_id||form.model_id===previous?.modelExample?(presetFillsExample(provider)?next!.modelExample:''):form.model_id};
  if(provider==='DeepSeek')delete nextForm.reasoning;
  else if(form.type==='Chat'&&(form.reasoning==null||form.reasoning===presetReasoning(form.provider))){
    const reasoning=presetReasoning(provider);
    if(reasoning)nextForm.reasoning=reasoning;else delete nextForm.reasoning;
  }
  return nextForm;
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
