import {renderToStaticMarkup} from 'react-dom/server';
import {expect,it,vi} from 'vitest';
import {adaptBusiness} from '../data/business-api';
import type {Requirement} from '../data/business-modeling-contract';
import type {RecordModel} from '../data/contracts';
import {BusinessCatalogBindings,BusinessCatalogPicker} from './BusinessCatalogBindings';
import type {useBusinessCatalogBinding} from './useBusinessCatalogBinding';
vi.mock('../data/service',()=>({platform:{http:{businesses:{}}}}));
const id=(n:number)=>'b0130000-0000-4000-8000-'+String(n).padStart(12,'0');
const need:Requirement={id:id(5),kind:'model',description:'业务分析模型',source_node_id:null,origin:'business_interview',mandatory:true,confirmed:true};
const row:RecordModel={id:id(4),module:'models',source:'api',name:'现有模型',description:'',status:'enabled',revision:1,updatedAt:'',links:[],fields:{version:'7',resource_kind:'model'}};
const base=()=>({scope:{},query:'',rows:[row],choice:'',phase:'ready' as const,message:'',available:true,pending:false,busy:false,search:vi.fn(),setQuery:vi.fn(),choose:vi.fn(),cancel:vi.fn(),confirm:vi.fn(),readCurrent:vi.fn()});
function picker(change:Partial<ReturnType<typeof useBusinessCatalogBinding>>={},kind:'model'|'data_egress_policy'='model'){
 const state={...base(),...change};const html=renderToStaticMarkup(<BusinessCatalogPicker kind={kind} need={{...need,kind}} state={state} open onClose={vi.fn()}/>);
 expect(state.confirm).not.toHaveBeenCalled();return html;
}
function draft(requirements:Requirement[]=[need]){return adaptBusiness({id:id(1),draft_id:id(2),owner_id:id(3),revision:2,created_at:'2026-10-23T00:00:00Z',updated_at:'2026-10-23T00:00:00Z',blueprint:{schema_version:'1',metadata:{name:'业务',purpose:'引用'},workflow:null,fields:[],ui_fields:[],rules:[],statuses:[],transitions:[],requirements,bindings:[{requirement_id:need.id,reference:{resource_id:row.id,version:'6'},confirmed_by:id(3),confirmed_at:'2026-10-23T00:00:00Z'}],configuration:{plugins:[],triggers:[],sla:[],notifications:[],metrics:[],views:[]},capabilities:[],permission_policies:[]}});}
it('shows source and exact IDs/revisions with no preselection or implicit write',()=>{
 const html=picker();expect(html).toContain('现有模型 · 修订 7');expect(html).toContain(row.id);expect(html).toContain('请选择平台资源及修订');
 expect(html).not.toContain('checked=""');expect(html).toMatch(/<button[^>]*disabled=""[^>]*>确认绑定/);
 expect(html).not.toContain('<form');expect(html.match(/type="radio"/g)).toHaveLength(1);
 expect(html.match(/<button[^>]*>/g)?.every(tag=>tag.includes('type="button"'))).toBe(true);
 expect(picker({choice:row.id})).toMatch(/checked=""/);
});
it.each([{phase:'unknown' as const,pending:true},{phase:'saving' as const,pending:true,busy:true},{available:false}])('blocks selection and writes for %j',change=>{
 const html=picker({...change,choice:row.id});expect(html).toMatch(/<fieldset[^>]*disabled=""/);
 expect(html).toMatch(/<button[^>]*disabled=""[^>]*>.*?确认绑定/);
 if('busy' in change&&change.busy){expect(html).toMatch(/<button[^>]*disabled=""[^>]*>关闭/);expect(html.split('</header>')[0]).not.toContain('>关闭</button>');}
  if(change.pending&&!('busy' in change))expect(html).toContain('>关闭</button>');
});
it('distinguishes empty, denied, stale and unknown states without inventing a candidate',()=>{
 expect(picker({rows:[]})).toContain('暂无可选资源');
 for(const [phase,message] of [['error','当前账号无权读取'],['stale','资源版本已变化'],['unknown','结果未知']] as const){
  const html=picker({rows:[],phase,message,pending:phase==='unknown'});expect(html).toContain(message);expect(html).toContain('读取当前业务');expect(html).not.toContain('type="radio"');
 }
 expect(picker({},'data_egress_policy')).toContain('搜索出域策略 ID');
});
it('lists only the two approved kinds and preserves current binding identity/version',()=>{
 const requirements=[need,{...need,id:id(6),kind:'data_egress_policy' as const},{...need,id:id(7),kind:'business_permission_policy' as const,description:'不进入本批'}];
 const html=renderToStaticMarkup(<BusinessCatalogBindings record={draft(requirements)} onSaved={vi.fn()}/>);
 expect(html).toContain('当前绑定：'+row.id+' · 修订 6');expect(html).toContain('选择已有出域策略');expect(html).not.toContain('不进入本批');
 expect(html).not.toContain('创建模型');expect(html).not.toContain('创建策略');
 expect(renderToStaticMarkup(<BusinessCatalogBindings record={{...draft(),source:'mock'}} onSaved={vi.fn()}/>)).toBe('');
});
it('makes unconfirmed needs and readonly versions explicit without an enabled entry',()=>{
 let html=renderToStaticMarkup(<BusinessCatalogBindings record={draft([{...need,confirmed:false}])} onSaved={vi.fn()}/>);
 expect(html).toContain('请先确认业务分析提案');expect(html).toMatch(/<button[^>]*disabled=""[^>]*>选择已有模型/);
 html=renderToStaticMarkup(<BusinessCatalogBindings record={{...draft(),status:'Frozen'}} onSaved={vi.fn()}/>);
 expect(html).toContain('当前版本只读');expect(html).toMatch(/<button[^>]*disabled=""[^>]*>选择已有模型/);
});
