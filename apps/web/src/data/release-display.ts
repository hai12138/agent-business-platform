/** Finite display projections only. Stored release snapshots, commands and test evidence remain raw. */
import {adminError,adminEnvironment} from './admin-display';
import {userDisplay,userTone} from './user-display';
export {adminError as releaseError,adminEnvironment as releaseEnvironment,userTone as releaseTone};
const channels:Readonly<Record<string,string>>={Web:'网页 / 移动端',WeCom:'企业微信',Feishu:'飞书',API:'API'};
const categories:Readonly<Record<string,string>>={Business:'业务','Business Capability':'业务能力','Enterprise Capability':'企业能力',Knowledge:'知识','Business Role':'业务角色',Provider:'提供方',Model:'模型','Model Policy':'模型策略','Dependency Snapshot':'依赖快照'};
const results:Readonly<Record<string,string>>={PASS:'通过',FAIL:'失败',BLOCKED:'阻断',ALLOW:'允许',DENY:'拒绝'};
const steps:Readonly<Record<string,string>>={Identity:'身份',Permission:'权限',Capability:'能力','Side Effect':'业务副作用','Deterministic Assertion':'确定性断言'};
const pools:Readonly<Record<string,string>>={fast:'快速模型',reasoning:'推理模型',vision:'视觉模型',reranker:'重排模型',fallback:'回退模型'};
const locations:Readonly<Record<string,string>>={local:'本地',cloud:'云端'};
const states:Readonly<Record<string,string>>={structure_verified:'结构已验证',incomplete:'不完整',Missing:'缺失'};
function label(value:unknown,labels:Readonly<Record<string,string>>):string{const key=String(value??'—');return Object.prototype.hasOwnProperty.call(labels,key)?labels[key]:key;}
export function releaseChannel(value:unknown):string{return label(value,channels);}
export function releaseCategory(value:unknown):string{return label(value,categories);}
export function releaseResult(value:unknown):string{return label(value,results);}
export function releaseStep(value:unknown):string{return label(value,steps);}
export function releasePool(value:unknown):string{return label(value,pools);}
export function releaseLocation(value:unknown):string{return label(value,locations);}
export function releaseStatus(value:unknown):string{return userDisplay(label(value,states));}
