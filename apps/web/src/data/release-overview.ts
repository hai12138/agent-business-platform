import type { RecordModel } from './contracts';
import { platform,type PlatformService } from './service';
import { frozenRuntimeSteps } from './runtime';
export interface ReleaseOverviewRecords {deployments:RecordModel[];channels:RecordModel[];instances:RecordModel[];traces:RecordModel[];work:RecordModel[]}
export function summarizeReleaseReads(reads:readonly {loading:boolean;error:string}[]){return {loading:reads.some(read=>read.loading),error:reads.find(read=>read.error)?.error??''};}
function distribution(rows:RecordModel[],field?:string){const values=new Map<string,number>();for(const row of rows){const status=String(field?row.fields[field]??'未记录':row.status);values.set(status,(values.get(status)??0)+1);}return [...values].map(([status,count])=>({status,count}));}
/** Stored facts only: no time window or denominator means no inferred percentage. */
export function projectReleaseOverview(records:ReleaseOverviewRecords){
 const {deployments,channels,instances,traces,work}=records;
 const incidents=traces.filter(row=>row.status==='failed'||row.status==='isolated');
 return {
  metrics:[{label:'部署总数',value:deployments.length,source:'deployments'},{label:'运行中',value:deployments.filter(row=>row.status==='运行中').length,source:'deployments.status'},{label:'渠道',value:channels.length,source:'channels'},{label:'Business Instance',value:instances.length,source:'instances'},{label:'Incident / 异常',value:incidents.length,source:'traces.status = failed | isolated'}],
  deployments:deployments.map(record=>({record,channels:channels.filter(row=>row.fields.deployment===record.id).map(row=>row.name)})),
  instances:instances.map(record=>({record,currentNode:String(record.fields.current_node??frozenRuntimeSteps(record).find(step=>step.state==='active')?.name??'未记录')})),
  operations:{rate:null,window:null,businessStates:distribution(instances),workflowStates:distribution(instances,'workflow_state'),taskStates:distribution(work),source:'instances.status / instances.workflow_state / work.status；各自独立'},
  channelRequests:channels.map(record=>({record,count:null,window:null,source:'请求量统计窗口与计数未记录'})),
  incidents,
 };
}
export async function getReleaseOverview(service:PlatformService=platform){
 const [deployments,channels,instances,traces,work]=await Promise.all((['deployments','channels','instances','traces','work'] as const).map(module=>service.list(module)));
 return projectReleaseOverview({deployments,channels,instances,traces,work});
}
