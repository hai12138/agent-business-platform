import {platformId} from './access';
import {canonicalCapabilityValue} from './business-capability-authoring';
export const classifications=['Public','Internal','Sensitive','Restricted'] as const;
export type Classification=typeof classifications[number];
export type ConnectionPolicy={id:string;revision:number;scope:'platform'|'business'|'deployment';business_id:string|null;deployment_id:string|null;environment:'TEST';destinations:string[];classifications:Classification[];effect:'allow'|'deny';enabled:boolean};
export type ConnectionBoundary={scope:ConnectionPolicy['scope'];business:string;deployment:string};
export function connectionPolicy(value:unknown):ConnectionPolicy{
 if(!value||typeof value!=='object'||Array.isArray(value))throw Error('连接策略无效');
 const p=value as ConnectionPolicy;platformId(p.id);
 if(Object.keys(p).sort().join(',')!=='business_id,classifications,deployment_id,destinations,effect,enabled,environment,id,revision,scope'||!Number.isSafeInteger(p.revision)||p.revision<1||!['platform','business','deployment'].includes(p.scope)||p.environment!=='TEST'||!['allow','deny'].includes(p.effect)||typeof p.enabled!=='boolean'||!Array.isArray(p.destinations)||!p.destinations.length||p.destinations.length>1000||!Array.isArray(p.classifications)||!p.classifications.length||p.classifications.length>4||p.classifications.some(c=>!classifications.includes(c)))throw Error('连接策略无效');
 p.destinations.forEach(platformId);
 if(p.scope==='platform'?p.business_id!==null:!p.business_id)throw Error('业务范围无效');
 if(p.business_id)platformId(p.business_id);
 if(p.scope==='deployment'?!p.deployment_id:p.deployment_id!==null)throw Error('部署范围无效');
 if(p.deployment_id)platformId(p.deployment_id);return p;
}
export function sameConnectionPolicy(a:ConnectionPolicy,b:ConnectionPolicy){return canonicalCapabilityValue(a)===canonicalCapabilityValue(b);}
export function policyInBoundary(p:ConnectionPolicy,b:ConnectionBoundary){
 platformId(b.business);platformId(b.deployment);
 return p.scope===b.scope&&p.business_id===(b.scope==='platform'?null:b.business)&&p.deployment_id===(b.scope==='deployment'?b.deployment:null);
}
export function appendConnectionPolicy(before:ConnectionPolicy|null,b:ConnectionBoundary,source:string,classes:Classification[],id:string):ConnectionPolicy{
 platformId(source);platformId(id);platformId(b.business);platformId(b.deployment);
 if(!classes.length||classes.some(c=>!classifications.includes(c)))throw Error('请选择数据分类');
 if(before){connectionPolicy(before);if(!policyInBoundary(before,b)||before.id!==id||before.effect!=='allow'||!before.enabled)throw Error('请选择此范围内已启用的允许策略');
  if(before.destinations.includes(source)&&classes.every(c=>before.classifications.includes(c)))throw Error('所选来源和分类已包含');
 }else if(b.scope==='platform')throw Error('平台范围请选择已有策略');
 return connectionPolicy({...(before??{id,scope:b.scope,business_id:b.scope==='platform'?null:b.business,deployment_id:b.scope==='deployment'?b.deployment:null,environment:'TEST',effect:'allow',enabled:true}),revision:before?before.revision+1:1,destinations:[...new Set([...(before?.destinations??[]),source])],classifications:[...new Set([...(before?.classifications??[]),...classes])]});
}
