import {Children,isValidElement,type ChangeEvent,type ReactElement,type ReactNode} from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {expect,it,vi} from 'vitest';
import type {ModelConfiguration} from '../data/model-governance';
import {Input,Select} from '../ui/components';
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
