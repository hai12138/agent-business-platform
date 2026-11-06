import {renderToStaticMarkup} from 'react-dom/server';
import {expect,it} from 'vitest';
import {AssetRelationships} from './RealResourceGovernance';
import type {Asset,AssetGraph} from '../data/resource-governance';
const id='00000000-0000-4000-8000-000000000001';
const asset:Asset={key:'knowledge/'+id+'/2',kind:'knowledge',id,version:'2',name:'<script>知识',state:'Published',current:true,owner_id:null,href:'/resources/knowledge/'+id};
it('renders exact version links and scope without delete/disable actions or unescaped names',()=>{
 const graph:AssetGraph={asset:{...asset,key:'knowledge/'+id+'/3',version:'3'},versions:[asset],dependencies:[asset],dependents:[],impacted:[],edges:[],observed_at:'2026-11-06T00:00:00Z',scope:'authorized_resources',mutation_authorized:false};
 const html=renderToStaticMarkup(<AssetRelationships graph={graph}/>);
 expect(html).toContain('version=2');expect(html).toContain('&lt;script&gt;知识');expect(html).not.toContain('<script>');expect(html).toContain('仅统计当前可读取的资源');expect(html).not.toMatch(/确认删除|确认停用|自动升级/);
});
