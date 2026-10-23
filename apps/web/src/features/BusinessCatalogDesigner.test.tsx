import {renderToStaticMarkup} from 'react-dom/server';
import {beforeEach,expect,it,vi} from 'vitest';
import {adaptBusiness} from '../data/business-api';
import type {RecordModel} from '../data/contracts';
import {BusinessDetail} from './BusinessDetailWorkspace';
const h=vi.hoisted(()=>({record:undefined as RecordModel|undefined,refresh:vi.fn(),catalog:vi.fn()}));
vi.mock('../data/hooks',()=>({useRecords:()=>({rows:h.record?[h.record]:[],reload:h.refresh}),useBusinessRecords:()=>({rows:[],reload:h.refresh}),useBusinessVersions:()=>({rows:[],reload:h.refresh})}));
vi.mock('./BusinessAnalystResume',()=>({BusinessAnalystResume:()=>null}));
vi.mock('./BusinessAgentShared',async original=>({...await original<typeof import('./BusinessAgentShared')>(),useBusinessReadiness:()=>({}),useWorkspaceCommand:()=>({busy:false,run:vi.fn()})}));
vi.mock('./BusinessCatalogBindings',()=>({BusinessCatalogBindings:(props:unknown)=>{h.catalog(props);return <section>Catalog scope marker</section>;}}));
const id='b0140000-0000-4000-8000-000000000001';
beforeEach(()=>{
 vi.clearAllMocks();h.record=adaptBusiness({id,draft_id:id,owner_id:id,revision:4,created_at:'2026-10-23T00:00:00Z',updated_at:'2026-10-23T00:00:00Z',blueprint:{schema_version:'1',metadata:{name:'当前业务',purpose:'范围接线'},workflow:null,fields:[],ui_fields:[],rules:[],statuses:[],transitions:[],requirements:[],bindings:[],configuration:{plugins:[],triggers:[],sla:[],notifications:[],metrics:[],views:[]},permission_policies:[],capabilities:[]}});
});
it('places the real scoped entry below original Designer resources and preserves existing structure',()=>{
 const html=renderToStaticMarkup(<BusinessDetail id={id} view="designer"/>);
 expect(html.indexOf('Catalog scope marker')).toBeGreaterThan(html.indexOf('已引用资源'));
 expect(html).toContain('formal-three');expect(html).toContain('设计建议');expect(html).toContain('流程设计器');expect(html).toContain('节点配置');
 expect(html).toContain('冻结用于测试');expect(html).toContain('知识依赖');expect(html).toContain('企业能力');
 expect(h.catalog).toHaveBeenCalledTimes(1);
 const props=h.catalog.mock.calls[0][0] as {record:RecordModel;onSaved:()=>void};expect(props.record).toBe(h.record);expect(props.record.revision).toBe(4);
 expect(h.refresh).not.toHaveBeenCalled();props.onSaved();expect(h.refresh).toHaveBeenCalled();
});
it.each(['overview','versions','knowledge'])('does not introduce a binding entry into %s',view=>{
 renderToStaticMarkup(<BusinessDetail id={id} view={view}/>);expect(h.catalog).not.toHaveBeenCalled();
});
it('does not install this real directory in a preview business',()=>{
 h.record={...h.record!,source:'mock'};renderToStaticMarkup(<BusinessDetail id={id} view="designer"/>);
 expect(h.catalog).not.toHaveBeenCalled();
});
