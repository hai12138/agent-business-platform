import { Alert, Card, PageHeader } from '../ui/components';
import { Link } from '../ui/router';

export interface CapabilityState {title:string; detail:string; links:{href:string;label:string}[]; query?:string}
interface Modes {real:boolean; runtime:boolean; agents:boolean}
const directoryLinks=[{href:'/businesses',label:'业务中心'},{href:'/agents',label:'Agent 中心'},{href:'/resources/knowledge',label:'知识中心'}];
const roleLinks=[{href:'/security/platform-roles',label:'平台角色'},{href:'/security/business-roles',label:'业务角色'}];
/** Stop unwired legacy components before mount. This is a visible gap, not an acceptance claim. */
export function realCapabilityState(location:string,modes:Modes):CapabilityState|null{
 if(!modes.real)return null;
 const [path,search='']=location.split('?');const query=new URLSearchParams(search);
 const state=(title:string,detail:string,links=directoryLinks):CapabilityState=>({title,detail,links});
 if(path==='/search')return {...state('全局搜索','跨模块搜索尚未接入。请进入相应目录查询；这里尚未取得搜索结果。'),query:query.get('q')??''};
 if(path==='/testing/regression'||path==='/testing'&&!modes.runtime&&!(modes.agents&&query.has('agent')))return state('调试与测试','通用回归用例执行尚未接入。业务和 Agent 的 TEST 验证仍从各自上下文进入。',[{href:'/testing',label:'业务 TEST 验证'},{href:'/agents',label:'Agent 中心'}]);
 const agent=/^\/agents\/([^/]+)(?:\/(overview|capabilities|knowledge|versions))?$/.exec(path);
 if(agent)return state('Agent 详情','该详情视图尚未接入真实数据。Agent 草稿装配和模型策略可从以下入口查看；此处不推断已发布版本或服务状态。',[{href:'/agents/'+agent[1]+'/builder',label:'编辑 Builder'},{href:'/agents/'+agent[1]+'/model-policy',label:'模型策略'},{href:'/agents',label:'Agent 中心'}]);
 if(path==='/releases'||path.startsWith('/releases/'))return state('发布与运行','此发布管理页面尚未接入生产晋级、回滚和完整渠道管理。TEST 运行可从业务实例与 Agent 上下文查看；未取得发布统计。',[{href:'/runtime',label:'业务实例'},{href:'/agents',label:'Agent 中心'}]);
 if(path==='/runtime/traces')return state('执行链与异常','全局执行链和告警查询尚未开放。请进入授权实例查看已有时间线和诊断。',[{href:'/runtime',label:'业务实例'}]);
 if(path==='/settings/policy')return state('策略与授权','此综合策略页面尚未接入。模型策略和角色授权分别在已有入口管理。',[{href:'/settings/model-policy',label:'模型策略'},...roleLinks]);
 if(path==='/resources/dependencies'||/^\/resources\/assets(?:\/[^/]+)?$/.test(path))return state('资产与依赖','跨资源资产目录和依赖影响查询尚未开放。未取得依赖事实，不能据此执行删除、弃用或升级。');
 if(/^\/resources\/plugins(?:\/[^/]+)?$/.test(path))return state('插件目录','版本化插件登记能力已存在，此目录管理页面尚未接入真实数据。');
 if(path==='/security/audit')return state('审计记录','审计目录查询与导出尚未开放。未读取审计记录，也未生成统计。',roleLinks);
 if(path==='/security/identity-bindings')return state('身份映射','身份绑定和解绑能力已存在；此映射目录与复核页面尚未接入。不会从姓名或组织关系推断身份绑定。',roleLinks);
 if(path==='/security/identity-providers')return state('身份提供方','身份源注册能力已存在，目录管理页面尚未接入；请使用部署管理流程。',roleLinks);
 if(path==='/security/organizations')return state('组织管理','组织创建与所属层级查询能力已存在，完整组织目录页面尚未接入。未读取组织树，不推断组织数量。',roleLinks);
 if(/^\/security\/users(?:\/[^/]+)?$/.test(path))return state('用户管理','用户基本读取能力已存在；当前组合管理页面所需的组织、身份源和资料编辑尚未接入。角色与授权管理可继续使用。',roleLinks);
 return null;
}
export function RealCapabilityState({state}:{state:CapabilityState}){
 return <><PageHeader title={state.title}/><Card title="当前能力状态"><Alert tone="amber">{state.detail}</Alert>{state.query!==undefined&&<p>搜索词：{state.query||'未输入'}</p>}<p className="muted">此页面仍待接入与验收。以下操作继续按当前账号权限验证。</p><div className="actions">{state.links.map(link=><Link key={link.href} href={link.href} className="button button-secondary">{link.label}</Link>)}</div></Card></>;
}
