import {useEffect,useState,useSyncExternalStore} from 'react';
import {accessToken} from '../data/access';
import {assetLocation,resourceGovernance,resourceKinds,type Asset,type AssetGraph,type AssetPage,type AssetQuery,type ResourceKind} from '../data/resource-governance';
import {userError} from '../data/user-display';
import {Alert,Button,Card,Checkbox,Empty,ErrorState,Field,Input,Modal,PageHeader,Select,Skeleton,Table} from '../ui/components';
import {Link,navigate,useLocation} from '../ui/router';
import {ResourceTabs} from './ResourceTabs';
import './resource-governance.css';

const states:Record<string,string>={Draft:'草稿',Frozen:'已冻结',Published:'已发布',Enabled:'启用',Disabled:'停用',Configured:'已配置',Stored:'已保存',Deployed:'已部署',Prepared:'待部署',Detected:'已发现',Candidate:'候选',Deprecated:'已弃用',active:'有效',enabled:'启用',disabled:'停用',paused:'已暂停'};
export const assetVersion=(a:Asset)=>a.version==='current'?'当前资料':a.version.startsWith('draft:')?'草稿 r'+a.version.slice(6):(['business','agent','knowledge','model','model_policy','data_source'].includes(a.kind)?'r':'v')+a.version;
const errorMessage=(e:unknown)=>userError(e instanceof Error?e.message:'资源读取失败');
const relations:Record<string,string>={source:'来源',extra_knowledge:'额外知识',model_policy:'模型策略',parent_policy:'父策略',model_binding:'模型绑定',embedding:'向量模型',reranker:'重排模型',deployment:'部署版本',routing:'入口路由',binding:'业务绑定',published_capability:'已发布能力',source_file:'原始文件',policy_role:'策略角色'};

export function AssetRelationships({graph}:{graph:AssetGraph}){
 const [mode,setMode]=useState('direct');
 const rows=mode==='direct'?graph.dependencies:mode==='reverse'?graph.dependents:graph.impacted;
 return <div className="stack spaced"><div className="actions" role="group" aria-label="引用方向">{[['direct','直接依赖'],['reverse','直接引用'],['impact','传递影响']].map(([id,label])=><Button key={id} variant={mode===id?'primary':'secondary'} onClick={()=>setMode(id)}>{label} · {id==='direct'?graph.dependencies.length:id==='reverse'?graph.dependents.length:graph.impacted.length}</Button>)}</div>
 <div className="resource-graph-list">{rows.length?rows.map(row=><div className="resource-note" key={row.key}><Link href={assetLocation(row)}>{row.name}</Link><p>{resourceKinds[row.kind]} · {assetVersion(row)} · {states[row.state]??row.state}</p><details><summary>引用记录</summary>{graph.edges.filter(e=>mode==='direct'?e.source===graph.asset.key&&e.target===row.key:e.source===row.key).map(e=><small className="resource-reference" key={e.source+e.target+e.path}>{relations[e.relation]??e.relation}{e.path&&' · '+e.path}</small>)}</details></div>):<Empty title="当前可见范围内没有引用"/>}</div>
 <p className="muted">仅统计当前可读取的资源。升级不会替换已有版本；此查询不授权停用或删除。</p></div>;
}
export function ResourceGraphPanel({kind,id,version}:{kind:ResourceKind;id:string;version?:string}){
 const generation=useSyncExternalStore(accessToken.subscribe,accessToken.snapshot,accessToken.snapshot);
 const [refresh,setRefresh]=useState(0),[result,setResult]=useState<{key:string;graph?:AssetGraph;error?:string}>();
 const key=JSON.stringify([generation,kind,id,version,refresh]);
 useEffect(()=>{let active=true;const abort=new AbortController();void resourceGovernance.graph(kind,id,version,abort.signal).then(graph=>{if(active&&generation===accessToken.snapshot())setResult({key,graph});}).catch(e=>{if(active&&generation===accessToken.snapshot())setResult({key,error:errorMessage(e)});});return()=>{active=false;abort.abort();};},[key,generation,kind,id,version]);
 const ready=result?.key===key;
 if(!ready)return <Skeleton rows={5}/>;
 if(result.error)return <ErrorState message={result.error} onRetry={()=>setRefresh(n=>n+1)}/>;
 const g=result.graph!;
 return <div className="stack spaced"><div className="resource-graph-heading"><h3>{g.asset.name}</h3><Button variant="secondary" onClick={()=>setRefresh(n=>n+1)}>刷新引用</Button></div><p>{resourceKinds[g.asset.kind]} · {states[g.asset.state]??g.asset.state}</p>
 <Field label="查看版本"><Select aria-label="查看资源版本" value={g.asset.key} onChange={e=>{const chosen=g.versions.find(v=>v.key===e.target.value);if(chosen)navigate(assetLocation(chosen));}}>{g.versions.map(a=><option key={a.key} value={a.key}>{assetVersion(a)} · {states[a.state]??a.state}</option>)}</Select></Field>
 <AssetRelationships key={g.asset.key} graph={g}/><div className="actions"><Link className="button button-secondary" href={g.asset.href}>打开所属页面</Link><Link href={'/security/audit?q='+g.asset.id}>操作记录</Link></div><small className="muted">读取时间 {new Date(g.observed_at).toLocaleString('zh-CN')}</small></div>;
}
export function ResourceImpactDialog({kind,id,onClose}:{kind:ResourceKind;id:string;onClose:()=>void}){return <Modal open title="资源依赖影响" onClose={onClose} scrollBody footer={<Button variant="secondary" onClick={onClose}>返回资源</Button>}><ResourceGraphPanel kind={kind} id={id}/></Modal>;}

export function RealResourceGovernance({mode='assets',id}:{mode?:'assets'|'dependencies'|'search'|'policies';id?:string}){
 const location=useLocation(),params=new URLSearchParams(location.split('?')[1]),generation=useSyncExternalStore(accessToken.subscribe,accessToken.snapshot,accessToken.snapshot);
 const initial=params.get('q')??'';
 const [query,setQuery]=useState<AssetQuery>({query:initial,limit:25,policies:mode==='policies'}),[text,setText]=useState(initial),[kind,setKind]=useState(''),[state,setState]=useState(''),[history,setHistory]=useState(false),[refresh,setRefresh]=useState(0);
 const [result,setResult]=useState<{key:string;page?:AssetPage;error?:string}>();
 const key=JSON.stringify([generation,query,refresh]);
 useEffect(()=>{let active=true;const abort=new AbortController();void resourceGovernance.list(query,abort.signal).then(page=>{if(active&&generation===accessToken.snapshot())setResult({key,page});}).catch(e=>{if(active&&generation===accessToken.snapshot())setResult({key,error:errorMessage(e)});});return()=>{active=false;abort.abort();};},[key,generation,query]);
 const apply=()=>{setQuery({query:text.trim(),kind:kind as ResourceKind||undefined,state,history,policies:mode==='policies',limit:25,offset:0});setRefresh(n=>n+1);};
 const ready=result?.key===key,page=ready?result.page:undefined;
 const selectedKind=params.get('kind');const selected=id&&selectedKind&&Object.hasOwn(resourceKinds,selectedKind)?{kind:selectedKind as ResourceKind,id,version:params.get('version')??undefined}:undefined;
 const title={assets:'资产目录',dependencies:'依赖与影响',search:'全局搜索',policies:'策略与授权'}[mode];
 return <><PageHeader title={title} actions={<Button variant="secondary" onClick={()=>setRefresh(n=>n+1)}>刷新</Button>}/>{mode!=='search'&&mode!=='policies'&&<ResourceTabs/>}{mode==='policies'&&<nav className="security-module-tabs" aria-label="模型设置"><Link href="/settings/models">模型配置</Link><Link href="/settings/model-policy">平台模型策略</Link><Link className="active" href="/settings/policy">策略与授权</Link><Link href="/settings/models?view=gateway">网关状态</Link></nav>}
 <div className="resource-governance-grid"><Card title={mode==='policies'?'现有策略来源':'资源'} className="resource-directory-card"><form className="resource-governance-filters" onSubmit={e=>{e.preventDefault();apply();}}><Field label="查找资源"><Input aria-label="查找资源" value={text} maxLength={160} placeholder="名称或资源编号" onChange={e=>setText(e.target.value)}/></Field><Field label="类型"><Select aria-label="资源类型" value={kind} onChange={e=>setKind(e.target.value)}><option value="">全部类型</option>{Object.entries(resourceKinds).filter(([k])=>mode!=='policies'||['model_policy','business_policy','egress_policy','business_role','platform_role'].includes(k)).map(([k,v])=><option key={k} value={k}>{v}</option>)}</Select></Field><Field label="状态"><Select aria-label="资源状态" value={state} onChange={e=>setState(e.target.value)}><option value="">全部状态</option>{Object.entries(states).map(([k,v])=><option key={k} value={k}>{v}</option>)}</Select></Field><Checkbox label="包含历史版本" checked={history} onChange={e=>setHistory(e.target.checked)}/><Button type="submit">查询</Button></form>
 {!ready?<Skeleton rows={6}/>:result.error?<ErrorState message={result.error} onRetry={apply}/>:page&&<><p className="muted">可见资源 {page.total} 条</p><div className="resource-directory-scroll">{page.items.length?<Table rows={page.items} rowKey={a=>a.key} columns={[{key:'name',title:'资源',render:a=><Link href={assetLocation(a)}>{a.name}</Link>},{key:'kind',title:'类型',render:a=>resourceKinds[a.kind]},{key:'version',title:'版本',render:assetVersion},{key:'state',title:'状态',render:a=>states[a.state]??a.state},{key:'owner',title:'所有者',render:a=><small className="resource-owner">{a.owner_id??'未记录'}</small>}]} />:<Empty title="没有匹配的资源"/>}</div><div className="resource-directory-footer"><span>第 {Math.floor((query.offset??0)/25)+1} 页</span><div className="actions"><Button variant="secondary" disabled={!query.offset} onClick={()=>setQuery({...query,offset:Math.max(0,(query.offset??0)-25)})}>上一页</Button><Button variant="secondary" disabled={page.next_offset===null} onClick={()=>setQuery({...query,offset:page.next_offset!})}>下一页</Button></div></div></>}
 </Card><Card title={mode==='policies'?'管理入口':'引用详情'} className="resource-graph-card">{selected?<ResourceGraphPanel key={JSON.stringify([selected,generation])} {...selected}/>:mode==='policies'?<div className="stack spaced"><Link href="/security/platform-roles">平台角色与权限</Link><Link href="/security/business-roles">业务角色与权限</Link><Link href="/settings/model-policy">平台模型策略</Link><Link href="/agents">智能体模型策略</Link><Link href="/resources/data-sources">数据源出网范围</Link><Link href="/businesses">业务权限策略</Link><p className="muted">选择资源可查看版本与引用；修改在原管理页面完成。</p></div>:<Empty title="选择资源查看引用"/>}</Card></div>{selected&&mode==='policies'&&<Alert>策略由所属资源管理。</Alert>}</>;
}
