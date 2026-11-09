import {useCallback,useMemo,useRef,useState,useSyncExternalStore,type ReactNode} from 'react';
import {accessToken} from '../data/access';
import {DataError,HttpResponseError} from '../data/contracts';
import {platform} from '../data/service';
import {ServiceIdentityClient,type ServiceAssignment} from '../data/service-identities';
import {ServiceAuthenticationClient} from '../data/service-authentication';
import {Alert,Button,Card,Empty,ErrorState,PageHeader,Skeleton,Status,Table} from '../ui/components';
import {useAccessGrant} from '../ui/access';
import {useRuntimeRead} from './RuntimeInteraction';
import {resourceError} from './resource-display';
import './security-directories.css';

const session=()=>accessToken.sessionSnapshot()+':'+accessToken.availabilitySnapshot();
const DENIED='无权查看集成身份，请联系管理员开通权限。';
function denied(reason:unknown):never{
 if(reason instanceof HttpResponseError&&reason.status===403)throw new DataError('permission',DENIED);
 throw reason instanceof Error?reason:new Error('集成身份读取失败');
}
function ReadResult<T>({state,children}:{state:{loading:boolean;error?:string;data?:T;reload:()=>void};children:(data:T)=>ReactNode}){
 if(state.loading)return <Skeleton/>;
 if(state.error)return <ErrorState message={state.error} onRetry={state.reload}/>;
 return state.data===undefined?null:<>{children(state.data)}</>;
}

export function IntegrationIdentities(){
 const stamp=useSyncExternalStore(accessToken.subscribe,session,session);
 return <Directory key={stamp}/>;
}

function Directory(){
 const identities=useMemo(()=>new ServiceIdentityClient(platform.http,window.sessionStorage),[]);
 const authentication=useMemo(()=>new ServiceAuthenticationClient(platform.http,window.sessionStorage),[]);
 const canRead=useAccessGrant({action:'read',resource_type:'service_identity'});
 const [offset,setOffset]=useState(0);
 const read=useCallback(()=>identities.page(offset).catch(denied),[identities,offset]);
 const state=useRuntimeRead(read);
 const [selected,setSelected]=useState('');
 const [detail,setDetail]=useState<{service:string;assignments:ServiceAssignment[];bound:boolean;roles:Map<string,string>}|undefined>();
 const [detailError,setDetailError]=useState('');
 const [detailLoading,setDetailLoading]=useState(false);
 const detailFlight=useRef(false);

 const choose=useCallback(async(id:string)=>{
  if(detailFlight.current)return;detailFlight.current=true;setDetailLoading(true);setDetailError('');setDetail(undefined);setSelected(id);
  try{
   const [assignments,bindings,roles]=await Promise.all([
    identities.assignments(id).catch(denied),
    authentication.rows(id).catch(denied),
    platform.http.list('business-roles').catch(denied),
   ]);
   setDetail({service:id,assignments,bound:bindings.some(row=>row.status==='enabled'),roles:new Map(roles.map(row=>[row.id,row.name]))});
  }catch(reason){setDetailError(resourceError(reason instanceof Error?reason.message:'集成身份读取失败'));}
  finally{detailFlight.current=false;setDetailLoading(false);}
 },[identities,authentication]);

 const page=state.data;
 const current=detail&&detail.service===selected?detail:undefined;
 return <>
  <PageHeader title="集成身份"/>
  <Alert tone="blue">集成身份是平台自动任务（如超时提醒、定时触发）和外部系统调用平台时使用的机器账号，不对应任何人员，不能登录页面。后续在配置自动功能和外部接入时将由平台自动创建并授予最小权限。</Alert>
  {!canRead
   ?<Card title="集成身份目录"><Empty title="无权查看集成身份" description="当前账号没有查看集成身份的权限，请联系管理员开通权限。"/></Card>
   :<Card title="集成身份目录">
    <div className="actions">
     <Button variant="secondary" disabled={state.loading||offset===0} onClick={()=>setOffset(Math.max(0,offset-50))}>上一页</Button>
     <Button variant="secondary" disabled={state.loading||page===undefined||page.next_offset===null||page.next_offset>10000} onClick={()=>{if(page?.next_offset!=null)setOffset(page.next_offset);}}>下一页</Button>
    </div>
    <ReadResult state={state}>{data=><Table rows={data.items} rowKey={row=>row.id} selectedRowKey={selected} onRowSelect={row=>{void choose(row.id);}} columns={[
     {key:'name',title:'名称',render:row=><strong>{row.name}</strong>},
     {key:'status',title:'状态',render:row=><Status value={row.status}/>},
     {key:'id',title:'平台标识',render:row=><code className="security-stable-id">{row.id}</code>},
    ]}/>}</ReadResult>
   </Card>}
  {selected!==''&&<Card title="集成身份详情">
   {detailLoading&&<Skeleton/>}
   {detailError&&<ErrorState message={detailError} onRetry={()=>void choose(selected)}/>}
   {current&&<div className="stack">
    <dl className="security-directory-facts">
     <dt>名称</dt><dd>{page?.items.find(row=>row.id===current.service)?.name??current.service}</dd>
     <dt>平台标识</dt><dd><code className="security-stable-id">{current.service}</code></dd>
     <dt>外部程序凭据</dt><dd>{current.bound?'已绑定外部程序凭据':'未绑定'}</dd>
    </dl>
    <h3>已分配业务角色</h3>
    {current.assignments.length===0?<Empty title="暂无已分配业务角色" description="该集成身份尚未分配业务角色。"/>:current.assignments.map(row=><p key={row.id}>{current.roles.get(row.role_id)??row.role_id} · {row.status==='active'?'有效':'已撤销'}</p>)}
   </div>}
  </Card>}
 </>;
}
