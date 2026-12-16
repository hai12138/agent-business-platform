import {Children,isValidElement,type ChangeEvent,type ReactElement,type ReactNode} from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {expect,it,vi} from 'vitest';
import type {ModelConfiguration} from '../data/model-governance';
import {Checkbox,Input,Select} from '../ui/components';
import {ModelConnectionFields} from './RealModelRegistry';
import {customModelProvider} from './model-provider-presets';

const form:ModelConfiguration={name:'Existing name',provider:'OpenAI-compatible',model_id:'existing-model',endpoint:'https://api.example.com/approved',type:'Embedding',location:'cloud',environment:'TEST',credential_reference:'credential://existing/reference',embedding_dimensions:1536};
function elements(node:ReactNode):ReactElement<Record<string,unknown>>[]{return Children.toArray(node).flatMap(child=>isValidElement<Record<string,unknown>>(child)?[child,...elements(child.props.children as ReactNode)]:[]);}
it('renders the real editor with provider choices, address/model examples and no API Key field',()=>{
  const markup=renderToStaticMarkup(<ModelConnectionFields form={form} onChange={vi.fn()}/>);
  expect(markup).toContain('<select');
  for(const text of ['OpenAI 兼容（通用）','本地模型（Ollama / vLLM）','DeepSeek','自定义 / 保留既有供应商','API 地址','模型 ID，按服务商文档填写','型号以供应商文档为准','地址请勿包含凭据或查询参数'])expect(markup).toContain(text);
  expect(markup).not.toContain('type="password"');expect(markup).not.toContain('value="https://api.deepseek.com');
});
it('changes only the existing provider field when selecting a preset',()=>{
  const onChange=vi.fn(),element=ModelConnectionFields({form,onChange});
  const select=elements(element).find(child=>child.type===Select)!;
  (select.props.onChange as (event:ChangeEvent<HTMLSelectElement>)=>void)({target:{value:'DeepSeek'}} as ChangeEvent<HTMLSelectElement>);
  expect(onChange).toHaveBeenCalledExactlyOnceWith({...form,provider:'DeepSeek'});
  expect(onChange.mock.calls[0][0]).not.toHaveProperty('protocol');
});
it('keeps unknown existing provider values editable and preserves their exact model/address/reference',()=>{
  const custom={...form,provider:'Enterprise compatible gateway'},onChange=vi.fn(),element=ModelConnectionFields({form:custom,onChange});
  const all=elements(element),select=all.find(child=>child.type===Select)!,input=all.find(child=>child.type===Input&&child.props.value===custom.provider)!;
  expect(select.props.value).toBe(customModelProvider);expect(renderToStaticMarkup(element)).toContain('Enterprise compatible gateway');
  (input.props.onChange as (event:ChangeEvent<HTMLInputElement>)=>void)({target:{value:'Updated gateway'}} as ChangeEvent<HTMLInputElement>);
  expect(onChange).toHaveBeenCalledExactlyOnceWith({...custom,provider:'Updated gateway'});
});
it('opens the custom field without auto-filling an endpoint or changing saved metadata',()=>{
  const onChange=vi.fn(),element=ModelConnectionFields({form,onChange}),select=elements(element).find(child=>child.type===Select)!;
  (select.props.onChange as (event:ChangeEvent<HTMLSelectElement>)=>void)({target:{value:customModelProvider}} as ChangeEvent<HTMLSelectElement>);
  expect(onChange).toHaveBeenCalledExactlyOnceWith({...form,provider:''});
});
it('renames a new model along with its model ID until the name is typed, and never renames an existing one',()=>{
  const fresh:ModelConfiguration={...form,type:'Chat',name:'DeepSeek · deepseek-flash',provider:'DeepSeek',model_id:'deepseek-flash',endpoint:'https://api.deepseek.com/chat/completions'};
  const typeId=(follow:boolean,start:ModelConfiguration)=>{
    const onChange=vi.fn(),element=ModelConnectionFields({form:start,onChange,followName:follow});
    const input=elements(element).find(child=>child.type===Input&&child.props.value===start.model_id)!;
    (input.props.onChange as (event:ChangeEvent<HTMLInputElement>)=>void)({target:{value:'deepseek-v4-pro'}} as ChangeEvent<HTMLInputElement>);
    return onChange.mock.calls[0][0] as ModelConfiguration;
  };
  expect(typeId(true,fresh)).toMatchObject({model_id:'deepseek-v4-pro',name:'DeepSeek · deepseek-v4-pro'});
  expect(typeId(true,{...fresh,name:'财务助手'}).name).toBe('财务助手');
  expect(typeId(false,fresh).name).toBe('DeepSeek · deepseek-flash');
});
it('follows the model ID for the type on a new model until the type is picked by hand, and never on an existing one',()=>{
  const fresh:ModelConfiguration={...form,type:'Chat',name:'',provider:'阿里百炼',model_id:'',endpoint:'https://dashscope.aliyuncs.com/compatible-mode/v1'};
  const typeId=(start:ModelConfiguration,id:string,detect:boolean,manual=vi.fn())=>{
    const onChange=vi.fn(),element=ModelConnectionFields({form:start,onChange,detectType:detect,onTypeManual:manual});
    const input=elements(element).find(child=>child.type===Input&&child.props.value===start.model_id)!;
    (input.props.onChange as (event:ChangeEvent<HTMLInputElement>)=>void)({target:{value:id}} as ChangeEvent<HTMLInputElement>);
    return onChange.mock.calls[0][0] as ModelConfiguration;
  };
  expect(typeId(fresh,'text-embedding-v4',true).type).toBe('Embedding');
  expect(typeId(fresh,'qwen3.7-text-rerank',true).type).toBe('Reranker');
  expect(typeId(fresh,'qwen3-vl-plus',true).type).toBe('Vision');
  expect(typeId({...fresh,type:'Embedding'},'qwen3.8-max',true).type).toBe('Chat');
  expect(typeId({...fresh,type:'Embedding'},'text-embedding-v4',false).type).toBe('Embedding');
  expect(typeId({...fresh,type:'Chat',model_id:'old'},'text-embedding-v4',false).type).toBe('Chat');
  const onChange=vi.fn(),manual=vi.fn(),element=ModelConnectionFields({form:fresh,onChange,detectType:true,onTypeManual:manual});
  const select=elements(element).find(child=>child.type===Select&&child.props.value==='Chat')!;
  (select.props.onChange as (event:ChangeEvent<HTMLSelectElement>)=>void)({target:{value:'Reranker'}} as ChangeEvent<HTMLSelectElement>);
  expect(manual).toHaveBeenCalledOnce();expect(onChange.mock.calls[0][0].type).toBe('Reranker');
  expect(renderToStaticMarkup(element)).toContain('模型类型');
});
it('asks for the clear-text risk on a public http address and records the acknowledgement on the form',()=>{
  const plain:ModelConfiguration={...form,type:'Chat',provider:'OpenAI-compatible-local',endpoint:'http://203.0.114.98:20090/v1',embedding_dimensions:undefined,location:'cloud'};
  delete plain.embedding_dimensions;
  const onChange=vi.fn(),element=ModelConnectionFields({form:plain,onChange});
  const markup=renderToStaticMarkup(element);
  expect(markup).toContain('该地址是公网 HTTP');expect(markup).toContain('我了解风险，仍使用 HTTP');expect(markup).not.toContain('位置为“本地”');
  const box=elements(element).find(child=>child.type===Checkbox)!;
  (box.props.onChange as (event:ChangeEvent<HTMLInputElement>)=>void)({target:{checked:true}} as ChangeEvent<HTMLInputElement>);
  expect(onChange).toHaveBeenCalledExactlyOnceWith({...plain,allow_plaintext_public_http:true});
  for(const endpoint of ['http://192.168.1.20:8000/v1','https://203.0.114.98/v1'])expect(renderToStaticMarkup(<ModelConnectionFields form={{...plain,endpoint}} onChange={vi.fn()}/>)).not.toContain('我了解风险');
});
