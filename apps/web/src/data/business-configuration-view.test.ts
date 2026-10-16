import {expect,it} from 'vitest';
import {configurationDiff,configurationLabels,describeConfiguration} from './business-configuration-view';
import type {Configuration} from './business-modeling-contract';
import {BusinessModelingRepository,adaptBusiness} from './business-api';

const id='a6700000-0000-4000-8000-000000000001',ref={resource_id:id,version:'v1'};
const config:Configuration={plugins:[{plugin:ref,settings:[{name:'active',value:false},{name:'limit',value:0}],credential:ref}],triggers:[{name:'Tick',kind:'schedule',event_name:null,schedule:'0 9 * * *',timezone:'UTC'}],sla:[{node_id:'review',deadline_minutes:60,calendar:ref}],notifications:[{event_name:'done',channel:ref,message:'Saved'}],metrics:[{id,name:'Count',aggregate:'count',field_id:null}],views:[{id,name:'Inbox',field_ids:['amount'],status_ids:['new']}]};
it.each(['plugins','triggers','sla','notifications','metrics','views'] as const)('detects same-count %s changes and preserves original definitions',key=>{
 const before=structuredClone(config),after=structuredClone(config);
 switch(key){case 'plugins':after.plugins[0].settings[1].value='0';break;case 'triggers':after.triggers[0].timezone='Asia/Shanghai';break;case 'sla':after.sla[0].calendar={...ref,version:'v2'};break;case 'notifications':after.notifications[0].channel={...ref,version:'v2'};break;case 'metrics':after.metrics[0].aggregate='sum';break;case 'views':after.views[0].status_ids=['closed'];}
 expect(configurationDiff(before,after).filter(r=>r.changed)).toHaveLength(1);
 expect(describeConfiguration(before)[key]).not.toEqual(describeConfiguration(after)[key]);
 expect(before).toEqual(config);
});
it('shows exact references, false/zero values, additions/removals and ignores object-key ordering',()=>{
 expect(describeConfiguration(config).plugins).toContain(`${id} @ v1`);
 expect(describeConfiguration(config).plugins).toContain('active = false');expect(describeConfiguration(config).plugins).toContain('limit = 0');
 const reordered=structuredClone(config);reordered.plugins[0].plugin={version:'v1',resource_id:id};
 expect(configurationDiff(config,reordered).every(row=>!row.changed)).toBe(true);
 const removed={...config,plugins:[]};expect(configurationDiff(config,removed)[0]).toMatchObject({after:'无',changed:true});
 expect(configurationDiff(undefined,config)[0]).toMatchObject({before:'无基础配置',changed:true});
});

it('localizes trigger and aggregate display while comparing original configuration and retaining section keys',()=>{
 const before=structuredClone(config),after=structuredClone(config);before.triggers[0].name=after.triggers[0].name='计划（虚构）';before.metrics[0].name=after.metrics[0].name='指标（虚构）';
 after.triggers[0].kind='event';after.metrics[0].aggregate='sum';
 const original=structuredClone({before,after}),shown=describeConfiguration(before),diff=configurationDiff(before,after);
 expect(shown.triggers).toBe('计划（虚构）；类型 定时；事件 未设置；计划 0 9 * * *；时区 UTC');
 expect(shown.metrics).toBe('指标（虚构） ['+id+']；聚合 计数；字段 未设置');
 expect(diff.filter(row=>row.changed).map(row=>row.section)).toEqual(['触发配置','指标定义']);
 expect(diff.find(row=>row.section==='触发配置')?.after).toContain('类型 事件');expect(diff.find(row=>row.section==='指标定义')?.after).toContain('聚合 求和');
 expect(configurationLabels.sla).toBe('SLA / 日历');expect(diff.find(row=>row.section==='SLA / 日历')?.changed).toBe(false);
 expect(shown.plugins).toContain('active = false');expect(shown.plugins).toContain('limit = 0');expect({before,after}).toEqual(original);
});

it.each(['toString','__proto__','constructor','future_kind'])('preserves unknown configuration values %s without mutating them',unknown=>{
 const value=structuredClone(config);Object.assign(value.triggers[0],{kind:unknown});Object.assign(value.metrics[0],{aggregate:unknown});
 const original=structuredClone(value),shown=describeConfiguration(value);
 expect(shown.triggers).toContain('类型 '+unknown+'；');expect(shown.metrics).toContain('聚合 '+unknown+'；');expect(value).toEqual(original);
});

const blueprint={schema_version:'1',metadata:{name:'Read evidence',purpose:'Bounded configuration'},workflow:null,fields:[],ui_fields:[],rules:[],statuses:[],transitions:[],requirements:[],bindings:[],configuration:config,capabilities:[],permission_policies:[]};
const dto={id,draft_id:id,owner_id:id,revision:1,blueprint,created_at:'2026-10-05T00:00:00Z',updated_at:'2026-10-05T00:00:00Z'};
const readiness={facts:[{key:'configuration/plugins',state:'Conflict',detail:'Exact version conflict',mandatory:true,requirement_state:null}],design_ready:true,test_ready:false,production_ready:false,evidence_origin:'authoritative'};
const dependencies=[{kind:'plugin',...ref,path:'configuration/plugins'},{kind:'plugin',resource_id:id,version:'v2',path:'configuration/plugins'}];
it('reads server exact references and conflict facts independently without inventing a per-resource status',async()=>{
 const calls:string[]=[];const repo=new BusinessModelingRepository({request:async(path,method)=>{expect(method??'GET').toBe('GET');calls.push(path);return path.endsWith('/readiness')?readiness:path.endsWith('/dependencies')?dependencies:dto;}});
 const result=await repo.inspection(adaptBusiness(dto));expect(result.dependencies).toEqual(dependencies);expect(result.facts[0].state).toBe('Conflict');expect(result.test).toBe(false);expect(result.evidenceOrigin).toBe('authoritative');expect(calls.at(-1)).toBe('/businesses/'+id);
});
it('rejects stale revisions and unavailable dependency reads instead of showing old successful readiness',async()=>{
 const repo=new BusinessModelingRepository({request:async path=>path.endsWith('/readiness')?readiness:path.endsWith('/dependencies')?dependencies:{...dto,revision:2}});
 await expect(repo.inspection(adaptBusiness(dto))).rejects.toMatchObject({code:'conflict'});
 const lost=new BusinessModelingRepository({request:async path=>{if(path.endsWith('/dependencies'))throw new TypeError('response lost');return readiness;}});
 await expect(lost.inspection(adaptBusiness(dto))).rejects.toThrow('response lost');
});
it.each([[{...dependencies[0],version:''}],[{...dependencies[0],resource_id:'wrong'}],{}])('rejects malformed exact dependency data',async payload=>{
 const repo=new BusinessModelingRepository({request:async()=>payload});await expect(repo.dependencies(id)).rejects.toThrow();
});
