import { formatDateTime } from '../ui/datetime';
import { useRecords } from '../data/hooks';
import { modelDisplay,modelError } from '../data/model-display';
import { stringList } from '../data/runtime';
import { Alert,Card,Empty,ErrorState,Skeleton,Status,Table } from '../ui/components';

/** Projection of existing preview synchronization facts, not a live gateway monitor. */
export function ModelGatewayStatus(){
 const models=useRecords('models'),revisions=useRecords('revisions');
 if(models.loading||revisions.loading)return <Skeleton/>;
 if(models.error||revisions.error)return <ErrorState message={modelError(models.error||revisions.error)} onRetry={()=>{models.reload();revisions.reload();}}/>;
 const registered=models.rows.filter(row=>row.status==='enabled'),eligible=registered.filter(row=>row.fields.health==='healthy'&&stringList(row.fields.verified_capabilities).length);
 const history=revisions.rows.filter(row=>row.fields.kind==='gateway-synchronization').sort((a,b)=>b.updatedAt.localeCompare(a.updatedAt));
 return <div className="stack"><Alert title="未检测真实网关">这里只展示模型注册表和合成同步预览记录；没有实际网关连接、模型调用或密钥读取结果。</Alert><div className="grid-3"><Card title="启用模型"><strong>{registered.length}</strong></Card><Card title="已有用途验证证据"><strong>{eligible.length}</strong></Card><Card title="缺少验证证据"><strong>{registered.length-eligible.length}</strong></Card></div><Card title="网关同步记录">{history.length?<Table rows={history} rowKey={row=>row.id} columns={[{key:'id',title:'同步记录',render:row=>row.id},{key:'state',title:'状态',render:row=><Status value={modelDisplay(row.status)}/>},{key:'count',title:'模型数量',render:row=>Number(row.fields.count??0)},{key:'time',title:'记录时间',render:row=>formatDateTime(row.updatedAt)},{key:'source',title:'证据来源',render:()=> '前端合成同步预览'}]}/>:<Empty title="暂无网关同步记录" description="同步到网关会记录已验证模型的预览清单，不把配置发送到真实网关。"/>}</Card></div>;
}
