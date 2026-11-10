import {describe,expect,it} from 'vitest';
import {DataError} from './contracts';
import {preferredModelDefault,readModelDefaultItem,readModelDefaults,type ModelDefaults,type ModelDefaultItem} from './model-defaults';

const id='a8870000-0000-4000-8000-000000000001';
const item=(over:Partial<ModelDefaultItem>={}):ModelDefaultItem=>({purpose:'business_analysis',registry_id:id,model_name:'Chat（虚构）',type_required:'Chat',status:'set',revision:1,...over});
const all=(...items:ModelDefaultItem[]):ModelDefaults=>({items:[...items]});

describe('readModelDefaultItem',()=>{
 it('accepts a closed set or unset item',()=>{
  expect(readModelDefaultItem(item())).toEqual(item());
  expect(readModelDefaultItem(item({registry_id:null,model_name:null,status:'unset',revision:0}))).toMatchObject({status:'unset',revision:0});
  expect(readModelDefaultItem(item({status:'unavailable'}))).toMatchObject({status:'unavailable',registry_id:id});
 });
 it.each([
  [{...item(),extra:1}],
  [{...item(),purpose:'unknown_purpose'}],
  [{...item(),type_required:'Vision'}],
  [{...item(),status:'draft'}],
  [{...item(),revision:-1}],
  [{...item(),registry_id:'not-a-uuid'}],
  [{...item(),registry_id:null}],
  [{...item(),model_name:null}],
  [{...item(),status:'unset'}],
  [{...item({registry_id:null,model_name:null,status:'unset',revision:0}),status:'set'}],
 ] as const)('rejects invalid payload %j',value=>{
  expect(()=>readModelDefaultItem(value)).toThrow(DataError);
 });
});

describe('readModelDefaults',()=>{
 it('requires exactly the four purposes',()=>{
  const good=all(item(),item({purpose:'agent_default'}),item({purpose:'knowledge_embedding',type_required:'Embedding'}),item({purpose:'knowledge_rerank',type_required:'Reranker'}));
  expect(readModelDefaults(good)).toEqual(good);
  expect(()=>readModelDefaults({...good,items:good.items.slice(0,3)})).toThrow(DataError);
  expect(()=>readModelDefaults({...good,items:[...good.items,good.items[0]]})).toThrow(DataError);
  expect(()=>readModelDefaults({items:'x'})).toThrow(DataError);
 });
});

describe('preferredModelDefault',()=>{
 const defaults=all(item(),item({purpose:'agent_default',status:'unset',registry_id:null,model_name:null,revision:0}),item({purpose:'knowledge_embedding',type_required:'Embedding'}),item({purpose:'knowledge_rerank',type_required:'Reranker'}));
 it('returns the usable default when still selectable',()=>{
  expect(preferredModelDefault(defaults,'business_analysis',()=>true)).toBe(id);
  expect(preferredModelDefault(defaults,'knowledge_rerank',()=>true)).toBe(id);
 });
 it('returns empty without defaults, for unset/unavailable or ineligible registries',()=>{
  expect(preferredModelDefault(undefined,'business_analysis',()=>true)).toBe('');
  expect(preferredModelDefault(defaults,'agent_default',()=>true)).toBe('');
  expect(preferredModelDefault(all(item({status:'unavailable'})),'business_analysis',()=>true)).toBe('');
  expect(preferredModelDefault(defaults,'business_analysis',()=>false)).toBe('');
 });
});
