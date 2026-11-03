import type {ReactNode} from 'react';
import { Alert, Card, PageHeader } from '../ui/components';
import { Link } from '../ui/router';

export interface CapabilityState {title:string; detail:string; links:{href:string;label:string}[]; query?:string}
interface Modes {real:boolean; runtime:boolean; agents:boolean}
const directoryLinks=[{href:'/businesses',label:'业务中心'},{href:'/agents',label:'智能体中心'},{href:'/resources/knowledge',label:'知识中心'}];
const roleLinks=[{href:'/security/platform-roles',label:'平台角色'},{href:'/security/business-roles',label:'业务角色'}];
/** Stop unwired legacy components before mount. This is a visible gap, not an acceptance claim. */
export function realCapabilityState(location:string,modes:Modes):CapabilityState|null{
 if(!modes.real)return null;
 const [path,search='']=location.split('?');const query=new URLSearchParams(search);
 const state=(title:string,detail:string,links=directoryLinks):CapabilityState=>({title,detail,links});
 if(path==='/search')return {...state('全局搜索','全局搜索尚未开放。请进入业务、智能体或知识目录查找。'),query:query.get('q')??''};
 if(path==='/testing/regression'||path==='/testing'&&!modes.runtime&&!(modes.agents&&query.has('agent')))return state('调试与测试','通用回归测试尚未开放。已接入的业务或智能体测试请通过对应入口查看。',[{href:'/testing',label:'业务测试环境验证'},{href:'/agents',label:'智能体中心'}]);
 if(path==='/releases'||path.startsWith('/releases/'))return state('发布与运行','生产版本发布、回滚和完整渠道管理尚未开放。您可以查看测试环境中的业务实例和智能体；本页暂无发布统计。',[{href:'/runtime',label:'业务实例'},{href:'/agents',label:'智能体中心'}]);
 if(path==='/runtime/traces')return state('执行链与异常','全局执行链和告警查询尚未开放。请打开有权访问的业务实例，查看其时间线和异常记录。',[{href:'/runtime',label:'业务实例'}]);
 if(path==='/settings/policy')return state('策略与授权','综合策略管理尚未开放。模型策略和角色授权请进入下方对应页面查看。',[{href:'/settings/model-policy',label:'模型策略'},...roleLinks]);
 if(path==='/resources/dependencies'||/^\/resources\/assets(?:\/[^/]+)?$/.test(path))return state('资产与依赖','资产目录与依赖影响查询尚未开放。依赖未核实前，请勿删除、弃用或升级相关资源。');
 if(path==='/security/audit')return state('审计记录','审计记录查询与导出尚未开放；本页暂无审计统计。',roleLinks);
 return null;
}
export function RealCapabilityState({state,tabs}:{state:CapabilityState;tabs?:ReactNode}){
 return <><PageHeader title={state.title}/>{tabs}<Card title="当前能力状态"><Alert tone="amber">{state.detail}</Alert>{state.query!==undefined&&<p>搜索词：{state.query||'未输入'}</p>}<div className="actions">{state.links.map(link=><Link key={link.href} href={link.href} className="button button-secondary">{link.label}</Link>)}</div></Card></>;
}
