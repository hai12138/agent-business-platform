import type { RecordModel } from './contracts';
import {readinessDetailText} from './readiness-text';
import { platform, type PlatformService } from './service';
import { BusinessWorkspaceService } from './business-workspace';
export class DashboardService {
  constructor(private data:PlatformService){}
  async load(actorId:string){
    const [businesses,agents,work,proposals,requirements,deployments,instances,traces,capabilities]=await Promise.all([this.data.list('businesses'),this.data.list('agents'),this.data.list('work'),this.data.list('proposals'),this.data.list('requirements'),this.data.list('deployments'),this.data.list('instances'),this.data.list('traces'),this.data.list('capabilities')]);
    const workspace=new BusinessWorkspaceService(this.data);
    const businessFacts=await Promise.all(businesses.map(async record=>{
      const state=await workspace.readiness(record),blueprint=workspace.blueprint(record);
      const capabilityIds=new Set(capabilities.filter(row=>row.fields.scope==='business'&&row.fields.business===record.id).map(row=>row.id));
      const associatedAgents=agents.filter(agent=>{
        let businessIds:unknown=[];
        try{businessIds=JSON.parse(String(agent.fields.business_ids??'[]'));}catch{/* Legacy records may only have explicit capability links. */}
        return Array.isArray(businessIds)&&businessIds.includes(record.id)||agent.links.some(id=>capabilityIds.has(id));
      });
      return {record,readiness:state.production?'Production Ready':state.test?'Test Ready':state.design?'Design Ready':'Needs Confirmation',facts:state.facts,associations:{roles:new Set(blueprint.nodes.map(node=>node.roleRef).filter(Boolean)).size,datasets:null,agents:associatedAgents.length}};
    }));
    const todo=work.filter(row=>row.status==='待处理'&&row.fields.assignee===actorId).map(row=>({id:row.id,name:row.name,description:row.description,path:'/my-work',status:row.status}));
    const needs=requirements.filter(row=>row.status!=='Confirmed');
    for(const {record,facts} of businessFacts.filter(row=>row.record.status==='Draft'&&row.record.fields.owner_id===actorId)){
      const fact=facts.find(item=>item.state==='Needs Confirmation'||item.state==='Missing Dependency');
      if(fact)todo.push({id:'design-'+record.id,name:'确认 '+record.name+' '+fact.label,description:readinessDetailText(fact.label,fact.detail),path:'/businesses/'+record.id+'/designer',status:fact.state});
    }
    for(const need of needs.filter(row=>businesses.some(business=>business.id===row.fields.business&&business.fields.owner_id===actorId)))todo.push({id:need.id,name:'补充 '+need.name,description:need.description,path:'/resources/requirements/'+need.id,status:need.status});
    for(const agent of agents.filter(row=>row.status==='Draft'&&row.fields.owner_id===actorId))todo.push({id:'test-'+agent.id,name:'确认 '+agent.name+' 测试',description:'当前草稿尚未形成已发布版本',path:'/agents/'+agent.id+'/builder',status:agent.status});
    const changes=[...businesses,...agents].sort((a,b)=>b.updatedAt.localeCompare(a.updatedAt)).slice(0,3);
    const warnings=traces.filter(row=>['failed','isolated'].includes(row.status)).length;
    return {metrics:[{label:'待完善业务',value:businesses.filter(row=>row.status==='Draft').length,path:'/businesses',detail:'待补充信息或配置',icon:'dashboard-doc'},{label:'待确认建议',value:proposals.filter(row=>['Pending','Needs Confirmation','Draft'].includes(row.status)).length,path:'/businesses',detail:'待审核的优化建议',icon:'dashboard-doc-amber'},{label:'待测试智能体',value:agents.filter(row=>row.status==='Draft').length,path:'/testing',detail:'待完成的功能测试',icon:'dashboard-agent'},{label:'待发布版本',value:agents.filter(row=>row.status==='Published'&&!deployments.some(deployment=>deployment.fields.agent===row.id&&deployment.fields.environment==='PROD')).length,path:'/releases',detail:'待发布到生产环境',icon:'dashboard-send'},{label:'运行告警',value:warnings,path:'/runtime/traces',detail:'当前记录中的异常',icon:'dashboard-bell'}],businesses:businessFacts,todo,changes,needs,dataNeeds:businesses.filter(row=>row.status==='Draft'&&row.fields.gap_name),agents:{draft:agents.filter(row=>row.status==='Draft').length,published:agents.filter(row=>row.status==='Published').length},runtime:{deployments:deployments.filter(row=>row.status==='运行中').length,instances:instances.filter(row=>!['已完成','已驳回'].includes(row.status)).length,health:warnings?'需要关注':deployments.length&&deployments.every(row=>row.fields.health==='verified')?'良好':'待检查'}};
  }
}
export type DashboardView=Awaited<ReturnType<DashboardService['load']>>;
export const dashboard=new DashboardService(platform);
export function dashboardRecordPath(row:RecordModel){return (row.module==='businesses'?'/businesses/':'/agents/')+row.id;}
