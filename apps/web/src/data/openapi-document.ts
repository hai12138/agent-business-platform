import { DataError } from './contracts';

// Deliberately bounded JSON / YAML subset, not a general-purpose YAML interpreter.
export const API_DOCUMENT_MAX_BYTES=1024*1024;
const MAX_DEPTH=40, MAX_NODES=30000, MAX_LINES=10000, MAX_REFERENCES=1000, MAX_EXPANDED_NODES=50000;
const fail=(message:string):never=>{throw new DataError('validation','OpenAPI 文档：'+message);};
const safeKey=(key:string)=>{if(['__proto__','prototype','constructor','<<'].includes(key))fail('不支持危险键或合并键');return key;};
const isObject=(value:unknown):value is Record<string,unknown>=>value!==null&&typeof value==='object'&&!Array.isArray(value);

function plain(value:string):unknown {
  if(/^[!&*?%@`|>]/.test(value))fail('不支持标签（tag）、锚点（anchor）、别名（alias）、复杂键或块纯量；请使用普通映射、序列和单行纯量');
  if(/^(?:[-+]?\.inf|\.nan|[-+]?0[xob][\da-f]+)$/i.test(value))fail('不支持特殊数值格式');
  if(value==='null'||value==='~')return null;
  if(value==='true')return true;if(value==='false')return false;
  if(/^-?(?:0|[1-9]\d*)(?:\.\d+)?(?:e[+-]?\d+)?$/i.test(value)){
    const number=Number(value);if(!Number.isFinite(number)||Number.isInteger(number)&&!Number.isSafeInteger(number))fail('数字超出安全范围');return number;
  }
  if(/:\s|\s#/.test(value))fail('纯量中的冒号或注释标记需要引号');
  return value;
}

class FlowReader {
  private index=0;
  constructor(private readonly source:string){}
  private space(){while(/\s/.test(this.source[this.index]??'')&&this.index<this.source.length)this.index++;}
  private quoted():string {
    const quote=this.source[this.index++];let result='';
    while(this.index<this.source.length){const character=this.source[this.index++];
      if(character===quote){if(quote==="'"&&this.source[this.index]==="'"){result+="'";this.index++;continue;}return result;}
      if(character==='\\'&&quote==='"'){
        const escape=this.source[this.index++];const simple:Record<string,string>={'"':'"','\\':'\\','/':'/','b':'\b','f':'\f','n':'\n','r':'\r','t':'\t'};
        if(escape==='u'){const hex=this.source.slice(this.index,this.index+4);if(!/^[\da-f]{4}$/i.test(hex))fail('无效 Unicode 转义');result+=String.fromCharCode(parseInt(hex,16));this.index+=4;}
        else if(Object.hasOwn(simple,escape))result+=simple[escape];else fail('仅支持 JSON 兼容的双引号转义');
      }else{if(character==='\n'||character==='\r')fail('不支持跨行引号纯量');result+=character;}
    }return fail('引号未闭合');
  }
  private key():string {
    this.space();let key:string;
    if(['"',"'"].includes(this.source[this.index]))key=this.quoted();
    else{const start=this.index;while(this.index<this.source.length&&!/[:,{}[\]]/.test(this.source[this.index]))this.index++;key=this.source.slice(start,this.index).trim();if(!key||/^[!&*?%@`]/.test(key))fail('不支持复杂映射键');}
    this.space();if(this.source[this.index++]!==':')fail('映射缺少冒号');return safeKey(key);
  }
  value(depth=0):unknown {
    if(depth>MAX_DEPTH)fail('嵌套超过 40 层');this.space();const character=this.source[this.index];
    if(character==='{'||character==='['){this.index++;const end=character==='{'?'}':']';const value:Record<string,unknown>|unknown[]=character==='{'?Object.create(null):[];this.space();
      if(this.source[this.index]===end){this.index++;return value;}
      while(this.index<this.source.length){if(Array.isArray(value))value.push(this.value(depth+1));else{const key=this.key();if(Object.hasOwn(value,key))fail('重复映射键：'+key);value[key]=this.value(depth+1);}
        this.space();if(this.source[this.index]===end){this.index++;return value;}if(this.source[this.index++]!==',')fail('行内集合缺少分隔符');this.space();if(this.source[this.index]===end)fail('不支持尾随逗号');
      }return fail('行内集合未闭合');
    }
    if(character==='"'||character==="'")return this.quoted();
    const start=this.index;while(this.index<this.source.length&&!/[,}\]]/.test(this.source[this.index]))this.index++;
    const token=this.source.slice(start,this.index).trim();if(!token)fail('缺少纯量');return plain(token);
  }
  read(){const value=this.value();this.space();if(this.index!==this.source.length)fail('纯量或行内集合存在多余内容');return value;}
}

function uncomment(line:string):string {
  let quote='';for(let i=0;i<line.length;i++){const c=line[i];if(quote){if(c==='\\'&&quote==='"'){i++;continue;}if(c===quote){if(quote==="'"&&line[i+1]==="'"){i++;continue;}quote='';}}else if(c==='"'||c==="'")quote=c;else if(c==='#'&&(i===0||/\s/.test(line[i-1])))return line.slice(0,i).trimEnd();}return line.trimEnd();
}
function colon(text:string):number {
  let quote='',depth=0;for(let i=0;i<text.length;i++){const c=text[i];if(quote){if(c==='\\'&&quote==='"'){i++;continue;}if(c===quote){if(quote==="'"&&text[i+1]==="'"){i++;continue;}quote='';}}else if(c==='"'||c==="'")quote=c;else if(c==='{'||c==='[')depth++;else if(c==='}'||c===']')depth--;else if(c===':'&&depth===0&&(i===text.length-1||/\s/.test(text[i+1])))return i;}return -1;
}
interface Line {indent:number;text:string}
function yaml(source:string):unknown {
  if(source.includes('\t'))fail('YAML 子集不支持制表符；请使用空格缩进');
  const raw=source.split(/\r?\n/);if(raw.length>MAX_LINES)fail('行数超过 10000');
  const lines:Line[]=raw.map(uncomment).filter(line=>line.trim()).map(line=>({indent:line.length-line.trimStart().length,text:line.trimStart()}));
  if(lines[0]?.text==='---')lines.shift();if(lines.at(-1)?.text==='...')lines.pop();
  if(lines.some(line=>/^(?:---|\.\.\.|%)(?:\s|$)/.test(line.text)))fail('只接受单文档；不支持指令');
  if(!lines.length||lines[0].indent!==0)fail('文档必须从根映射开始');
  let cursor=0,nodes=0;
  const value=(text:string)=>['[','{',"'",'"'].includes(text[0])?new FlowReader(text).read():plain(text);
  const count=(depth:number)=>{if(depth>MAX_DEPTH)fail('嵌套超过 40 层');if(++nodes>MAX_NODES)fail('节点超过 30000');};
  function item(text:string,level:number,depth:number):unknown {count(depth);if(text)return value(text);return lines[cursor]?.indent>level?block(lines[cursor].indent,depth+1):null;}
  function mapping(level:number,depth:number,first?:Line):Record<string,unknown>{
    const result:Record<string,unknown>=Object.create(null);
    let line=first??lines[cursor++];
    while(line){const split=colon(line.text);if(split<1)fail('只支持普通键值映射，请检查缩进');const rawKey=line.text.slice(0,split).trim();
      const parsedKey=rawKey.startsWith('"')||rawKey.startsWith("'")?value(rawKey):rawKey;
      const key=typeof parsedKey==='string'?parsedKey:fail('只支持普通字符串映射键');
      if(!key||/^[!&*?%@`[{]/.test(key))fail('只支持普通字符串映射键');safeKey(key);if(Object.hasOwn(result,key))fail('重复映射键：'+key);
      result[key]=item(line.text.slice(split+1).trim(),level,depth+1);
      const next=lines[cursor];if(!next||next.indent<level)break;if(next.indent!==level||/^-($|\s)/.test(next.text))fail('映射缩进不一致');line=lines[cursor++];
    }return result;
  }
  function block(level:number,depth:number):unknown {count(depth);if(!/^-($|\s)/.test(lines[cursor].text))return mapping(level,depth);
    const result:unknown[]=[];while(lines[cursor]?.indent===level&&/^-($|\s)/.test(lines[cursor].text)){
      const line=lines[cursor++],rest=line.text.slice(1).trimStart();const offset=line.text.length-rest.length;
      result.push(colon(rest)>0?mapping(level+offset,depth+1,{indent:level+offset,text:rest}):item(rest,level,depth+1));
      if(lines[cursor]?.indent>level)fail('序列缩进不一致');
    }return result;
  }
  const result=block(0,0);if(cursor!==lines.length)fail('存在未解析内容');return result;
}

/** Parse data only. All references stay inside the uploaded document; never fetch URLs. */
export function readOpenApiDocument(text:string):Record<string,unknown> {
  if(new TextEncoder().encode(text).byteLength>API_DOCUMENT_MAX_BYTES)fail('大小超过 1 MB');
  for(let i=0;i<text.length;i++){const code=text.charCodeAt(i);if(code<32&&![9,10,13].includes(code)||code===127)fail('包含无效控制字符');}
  const clean=text.replace(/^\uFEFF/,'').trim();let document:unknown;
  if(clean.startsWith('{')){try{JSON.parse(clean);}catch{return fail('JSON 格式无效');}document=new FlowReader(clean).read();}else document=yaml(clean);
  let nodes=0;
  function validate(value:unknown,depth:number):void {
    if(depth>MAX_DEPTH)fail('嵌套超过 40 层');if(++nodes>MAX_NODES)fail('节点超过 30000');
    if(typeof value==='number'&&(!Number.isFinite(value)||Number.isInteger(value)&&!Number.isSafeInteger(value)))fail('数字超出安全范围');
    if(Array.isArray(value))value.forEach(child=>validate(child,depth+1));
    else if(isObject(value))for(const [key,child]of Object.entries(value)){safeKey(key);if(key==='$ref'&&(typeof child!=='string'||!child.startsWith('#/')))fail('仅支持文档内 $ref，禁止外部引用');validate(child,depth+1);}
  }
  validate(document,0);if(!isObject(document))return fail('根节点必须为映射');const root=document;
  let references=0,expanded=0;
  function resolve(value:unknown,depth:number,active:Set<string>):unknown {
    if(depth>MAX_DEPTH||++expanded>MAX_EXPANDED_NODES)fail('引用展开超过深度或节点上限');
    if(Array.isArray(value))return value.map(child=>resolve(child,depth+1,active));
    if(!isObject(value))return value;
    if(Object.hasOwn(value,'$ref')){
      const reference=String(value.$ref);if(++references>MAX_REFERENCES)fail('引用超过 1000 次');if(active.has(reference))fail('存在循环引用');
      if(Object.keys(value).length!==1)fail('$ref 不支持并列覆盖字段');
      let pointer:string;try{pointer=decodeURIComponent(reference.slice(1));}catch{return fail('引用编码无效');}
      if(!pointer.startsWith('/'))return fail('引用路径无效');let target:unknown=root;
      for(const encoded of pointer.slice(1).split('/')){if(/~(?:[^01]|$)/.test(encoded))fail('引用路径转义无效');const key=safeKey(encoded.replace(/~1/g,'/').replace(/~0/g,'~'));if(!(isObject(target)||Array.isArray(target))||!Object.hasOwn(target,key))return fail('引用目标不存在：'+reference);target=Reflect.get(target,key);}
      return resolve(target,depth+1,new Set([...active,reference]));
    }
    return Object.fromEntries(Object.entries(value).map(([key,child])=>[key,resolve(child,depth+1,active)]));
  }
  return resolve(root,0,new Set()) as Record<string,unknown>;
}
