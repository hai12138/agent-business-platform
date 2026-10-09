import type {ModelConfiguration} from '../data/model-governance';

/** Registry declarations only. Neither a preset nor a valid URL admits a transport. */
export const modelProviderPresets=[
  {value:'OpenAI-compatible',label:'OpenAI 兼容协议',endpointExample:'https://api.example.com/v1',hint:'填写供应商提供的兼容 API 地址；兼容声明不代表已接入或已验证。'},
  {value:'DeepSeek',label:'DeepSeek',endpointExample:'https://api.deepseek.com/chat/completions',hint:'现有 DeepSeek 测试适配器使用完整 /chat/completions 地址；仍需独立准入，不能仅凭此选择调用。'},
] as const;
export const customModelProvider='__custom_provider__';
export function modelProviderChoice(provider:string){return modelProviderPresets.some(item=>item.value===provider)?provider:customModelProvider;}
export function modelProviderHelp(provider:string){return modelProviderPresets.find(item=>item.value===provider)??{endpointExample:'https://api.example.com/v1',hint:'填写该供应商的非秘密配置；未知 Provider 可保存草稿，但不代表平台已支持其协议。'};}

/** Early form feedback mirrors existing metadata constraints; Backend remains authoritative. */
export function modelConnectionIssues(value:ModelConfiguration):string[]{
  const issues:string[]=[];
  for(const [key,label,max] of [['name','显示名称',160],['provider','Provider / 兼容协议',80],['model_id','Model ID',200]] as const){
    if(!value[key].trim()||value[key].length>max)issues.push(`${label}须填写 1–${max} 个字符`);
  }
  try{
    const url=new URL(value.endpoint),authority=value.endpoint.match(/^https?:\/\/([^/]+)/i)?.[1];
    if(!authority||!url.hostname||!['https:','http:'].includes(url.protocol)||value.endpoint.length>2048||/[\s\\?#]/.test(value.endpoint)||authority.includes('@'))throw new Error();
    // Do not accept URL-normalized aliases (127.1, integer/hex hosts) as loopback drafts.
    if(url.protocol==='http:'&&(value.location!=='local'||!/^((localhost|127\.0\.0\.1)|\[::1\])(?::\d+)?$/i.test(authority)))throw new Error();
  }catch{
    issues.push('Base URL 须为有效 HTTPS 地址，不能含账号、密码、查询参数或片段；仅本地草稿可使用 localhost、127.0.0.1 或 [::1] 的 HTTP 地址');
  }
  return issues;
}
