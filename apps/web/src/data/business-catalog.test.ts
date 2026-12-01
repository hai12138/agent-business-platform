import {expect, it, vi} from 'vitest';
import {adaptBusiness, BusinessModelingRepository} from './business-api';
import {decodeCatalogCandidates, type CatalogKind} from './business-catalog';
import {DataError} from './contracts';

const id=(n:number)=>'b0110000-0000-4000-8000-'+String(n).padStart(12,'0');
const candidate=(kind:CatalogKind)=>({id:id(4),kind,name:'已有资源',version:'12',usable:true,published:false,coverage:[],validity_verified:false,access_verified:false,evidence_origin:'authoritative'});
const result=(kind:CatalogKind)=>({state:'candidate',resource:null,candidates:[candidate(kind)]});
const receipt=(kind:CatalogKind)=>({id:id(1),draft_id:id(2),owner_id:id(3),revision:2,created_at:'2026-10-23T00:00:00Z',updated_at:'2026-10-23T00:00:00Z',blueprint:{schema_version:'1',metadata:{name:'业务',purpose:'目录引用'},workflow:null,fields:[],ui_fields:[],rules:[],statuses:[],transitions:[],requirements:[{id:id(5),kind,description:'已确认需求',source_node_id:null,origin:'business_interview',mandatory:true,confirmed:true}],bindings:[],configuration:{plugins:[],triggers:[],sla:[],notifications:[],metrics:[],views:[]},capabilities:[],permission_policies:[]}});
const bound=(kind:CatalogKind)=>{const row=receipt(kind);return {...row,revision:3,blueprint:{...row.blueprint,bindings:[{requirement_id:id(5),reference:{resource_id:id(4),version:'12'},confirmed_by:id(3),confirmed_at:row.updated_at}]}};};

it.each(['model','data_egress_policy'] as const)('projects %s only and submits one explicit exact binding',async kind=>{
 const request=vi.fn(async(path:string)=>path.includes('/resources/')?result(kind):bound(kind));
 const api=new BusinessModelingRepository({request}), record=adaptBusiness(receipt(kind));
 const rows=await api.resources(record.id,kind,'查询 &');
 expect(rows).toHaveLength(1);expect(rows[0].fields).toEqual({version:'12',scope:'',evidence_origin:'authoritative',usable:true,resource_kind:kind});
 expect(request).toHaveBeenNthCalledWith(1,'/businesses/'+record.id+'/resources/'+kind+'?query='+encodeURIComponent('查询 &'));
 expect((await api.bindCatalog(record,id(5),rows[0])).revision).toBe(3);
 expect(request).toHaveBeenNthCalledWith(2,'/businesses/'+record.id+'/bindings','POST',{expected_revision:2,requirement_id:id(5),resource_id:id(4),version:'12'});
 expect(record.revision).toBe(2);expect(record.links).toEqual([]);
});

it.each([
 {endpoint:'https://private.invalid'}, {credential_reference:'credential://private'}, {configuration:{}},
 {version:'01'}, {version:'1\n'}, {version:'２'}, {usable:false}, {published:true},
 {validity_verified:true}, {access_verified:true}, {coverage:['runtime']}, {evidence_origin:'synthetic'},
 {kind:'business_permission_policy'}, {id:'untrusted'}, {name:''},
])('rejects unapproved catalog fields or facts %j',async change=>{
 const data={...result('model'),candidates:[{...candidate('model'),...change}]};
 const api=new BusinessModelingRepository({request:vi.fn(async()=>data)});
 await expect(api.resources(id(1),'model')).rejects.toMatchObject({code:'validation'});
});

it('rejects duplicate candidates, incorrect cardinality and hidden extra envelope data',()=>{
 for(const data of [
  {...result('model'),state:'ambiguous_candidate',candidates:[candidate('model'),candidate('model')]},
  {...result('model'),state:'missing_dependency'}, {...result('model'),total:2},
  {...result('model'),resource:candidate('model')},
 ])expect(()=>decodeCatalogCandidates(data,'model')).toThrow(DataError);
 expect(decodeCatalogCandidates({state:'missing_dependency',resource:null,candidates:[]},'model')).toEqual([]);
});

it('refuses unconfirmed/wrong-kind/frozen selections before any write',async()=>{
 const request=vi.fn(async()=>result('model')),api=new BusinessModelingRepository({request});
 const selected=(await api.resources(id(1),'model'))[0],record=adaptBusiness(receipt('model'));
 request.mockClear();
 const unconfirmed=receipt('model');unconfirmed.blueprint.requirements[0].confirmed=false;
 for(const row of [adaptBusiness(unconfirmed),adaptBusiness(receipt('data_egress_policy')),{...record,status:'Frozen'}])await expect(api.bindCatalog(row,id(5),selected)).rejects.toMatchObject({code:'conflict'});
 await expect(api.bindCatalog(record,id(5),{...selected,source:'mock'})).rejects.toMatchObject({code:'conflict'});
 await expect(api.bindCatalog(record,id(5),{...selected,fields:{...selected.fields,version:'01'}})).rejects.toMatchObject({code:'conflict'});
 expect(request).not.toHaveBeenCalled();
});

it.each(['identity','revision','binding','version'] as const)('never treats a mismatched %s write receipt as success',async mismatch=>{
 const row=bound('model');
 if(mismatch==='identity')row.id=id(99);
 if(mismatch==='revision')row.revision=4;
 if(mismatch==='binding')row.blueprint.bindings[0].reference.resource_id=id(99);
 if(mismatch==='version')row.blueprint.bindings[0].reference.version='13';
 const request=vi.fn(async(path:string)=>path.includes('/resources/')?result('model'):row);
 const api=new BusinessModelingRepository({request});
 await expect(api.bindCatalog(adaptBusiness(receipt('model')),id(5),(await api.resources(id(1),'model'))[0])).rejects.toMatchObject({code:'validation'});
 expect(request).toHaveBeenCalledTimes(2);
});

it('keeps transport failure explicit with no alternate source or retry',async()=>{
 const request=vi.fn().mockRejectedValue(new DataError('permission','拒绝'));
 await expect(new BusinessModelingRepository({request}).resources(id(1),'model')).rejects.toMatchObject({code:'permission'});
 expect(request).toHaveBeenCalledTimes(1);
});
