import { DataError, type RecordModel } from './contracts';
import type { PlatformService } from './service';
import { BusinessWorkspaceService } from './business-workspace';

/** One local transaction publishes the explicitly declared contract and its source snapshot. */
export async function publishBusiness(record:RecordModel,data:PlatformService){
  if(data.modeFor('businesses')==='api'||data.modeFor('capabilities')==='api')throw new DataError('unsupported','Business 发布尚无 API Contract');
  const workspace=new BusinessWorkspaceService(data);
  if(!(await workspace.readiness(record)).production)throw new DataError('conflict','Readiness 未达到 Production Ready：角色、依赖、验证与发布审核须确认');
  const contracts=(await data.list('capabilities')).filter(cap=>cap.fields.business===record.id&&cap.fields.scope==='business'&&cap.status==='Draft');
  if(!contracts.length)throw new DataError('conflict','请先在业务内明确声明对外能力契约');
  for(const cap of contracts){
    if(cap.fields.contract_confirmed!==true||['code','version','kind','input','output','permission','precondition','execution_binding'].some(key=>!String(cap.fields[key]??'').trim()))throw new DataError('conflict','Business Capability 契约尚未明确确认');
    const enterprise=await data.get('capabilities',String(cap.fields.execution_binding));
    if(enterprise.status!=='Published'||enterprise.fields.scope!=='enterprise'||enterprise.fields.kind!==cap.fields.kind)throw new DataError('conflict','对外能力的 Enterprise Capability 执行绑定不匹配');
    const provider=await data.get('data-sources',String(enterprise.fields.provider));
    if(provider.status!=='enabled')throw new DataError('conflict','执行绑定的 Provider 已停用');
  }
  const version=String(record.fields.version??'1.0.0').replace('-draft','');const publishedAt=new Date().toISOString();
  const updates:RecordModel[]=[{...record,status:'Published',fields:{...record.fields,version,readiness:'Ready',published_at:publishedAt}},...contracts.map(cap=>({...cap,status:'Published',fields:{...cap.fields,version:String(cap.fields.version).replace('-draft',''),business_version:version,source_revision:record.revision+1,published_at:publishedAt}}))];
  return (await data.mock.updateMany(updates))[0];
}
