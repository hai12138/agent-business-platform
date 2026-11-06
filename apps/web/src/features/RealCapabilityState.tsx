import type {ReactNode} from 'react';
import { Alert, Card, PageHeader } from '../ui/components';
import { Link } from '../ui/router';

export interface CapabilityState {title:string; detail:string; links:{href:string;label:string}[]; query?:string}
interface Modes {real:boolean; runtime:boolean; agents:boolean}
const directoryLinks=[{href:'/businesses',label:'业务中心'},{href:'/agents',label:'智能体中心'},{href:'/resources/knowledge',label:'知识中心'}];
/** Stop unwired legacy components before mount. This is a visible gap, not an acceptance claim. */
export function realCapabilityState(location:string,modes:Modes):CapabilityState|null{
 if(!modes.real)return null;
 const [path,search='']=location.split('?');const query=new URLSearchParams(search);
 const state=(title:string,detail:string,links=directoryLinks):CapabilityState=>({title,detail,links});
 if(path==='/testing/regression'||path==='/testing'&&!modes.runtime&&!(modes.agents&&query.has('agent')))return state('调试与测试','通用回归测试尚未开放。已接入的业务或智能体测试请通过对应入口查看。',[{href:'/testing',label:'业务测试环境验证'},{href:'/agents',label:'智能体中心'}]);
 return null;
}
export function RealCapabilityState({state,tabs}:{state:CapabilityState;tabs?:ReactNode}){
 return <><PageHeader title={state.title}/>{tabs}<Card title="当前能力状态"><Alert tone="amber">{state.detail}</Alert>{state.query!==undefined&&<p>搜索词：{state.query||'未输入'}</p>}<div className="actions">{state.links.map(link=><Link key={link.href} href={link.href} className="button button-secondary">{link.label}</Link>)}</div></Card></>;
}
