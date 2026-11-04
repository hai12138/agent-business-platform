import { access,type AccessService,type AccessAction,type RolePolicies,type PolicyInput } from './access';
import { DataError,type RecordModel } from './contracts';
import { platform } from './service';
import type { HttpRepository,RoleModule } from './http';

export class RoleAdministrationService {
  constructor(readonly http:HttpRepository,readonly access:AccessService){}
  async create(module:RoleModule,name:string,code:string,description:string){await this.access.require({resource_type:resource(module),action:'create'});const result=await this.http.create(module,{name,description,fields:{code}});this.access.token.recheck();return result;}
  async lifecycle(role:RecordModel,status:string){const module=roleModule(role);await this.access.require({resource_type:resource(module),action:'update',resource_id:role.id});const result=await this.http.roleLifecycle(module,role.id,status);this.access.token.recheck();return result;}
  async assignments(role:RecordModel){return this.http.roleAssignments(roleModule(role),role.id);}
  async users(){return this.http.list('users');}
  async assign(role:RecordModel,userIds:string[]){
    const module=roleModule(role);const results:{roleId:string;userId:string;status:string}[]=[];
    for(const userId of [...new Set(userIds)]){
      try{await this.access.require({resource_type:resource(module)+'_assignment',action:'assign',resource_id:role.id});
        const history=await this.http.roleAssignments(module,role.id);
        if(history.some(row=>row.platform_user_id===userId&&row.status==='active'))results.push({roleId:role.id,userId,status:'已存在，跳过'});
        else{await this.http.assignRole(module,role.id,userId);results.push({roleId:role.id,userId,status:'已追加'});}
      }catch(error){results.push({roleId:role.id,userId,status:error instanceof Error?error.message:'分配失败'});}
    }
    this.access.token.recheck();return results;
  }
  async revoke(role:RecordModel,assignmentId:string){
    const module=roleModule(role),generation=this.access.token.sessionSnapshot();
    const current=()=>{if(generation!==this.access.token.sessionSnapshot()||!this.access.token.read())throw new DataError('permission','登录身份已改变，请重新核对成员关系');};
    current();await this.access.require({resource_type:resource(module)+'_assignment',action:'revoke',resource_id:role.id});current();
    const result=await this.http.revokeRole(module,role.id,assignmentId);current();
    if(result.id!==assignmentId||result.status!=='disabled'||!result.revoked_at)throw new DataError('validation','撤销回执不匹配，请读取成员关系核实');
    this.access.token.recheck();return result;
  }
  async policyMatrix(role:RecordModel){
    if(roleModule(role)!=='platform-roles')throw new DataError('unsupported','业务策略必须绑定明确的业务与版本');
    const [snapshot,catalog]=await Promise.all([this.access.rolePolicies('platform',role.id),this.access.catalog()]);
    const actions=catalog.filter(isSupportedSecurityAction);
    const environments=[...new Set(snapshot.policies.map(rule=>rule.environment))];
    // Empty roles retain the existing explicit default; never infer TEST from the actor or URL.
    const environment=environments.length===0?'default':environments.length===1?environments[0]:null;
    const scoped=snapshot.policies.some(rule=>rule.scope!=='all'||rule.business_id!==null||rule.business_version_id!==null||rule.resource_ids.length>0);
    const readOnlyReason=scoped?'此角色包含本人所有、精确资源或其他细分范围；简化矩阵不能覆盖这些规则。':environment===null?'此角色包含多个环境；简化矩阵不能合并环境。':null;
    const readOnly=readOnlyReason!==null;
    const permissions=Object.fromEntries(['view','edit'].map(key=>{const group=actions.filter(action=>(action.action==='read')===(key==='view'));return ['security.'+key,group.length>0&&group.every(action=>snapshot.policies.some(rule=>rule.effect==='allow'&&rule.action===action.action&&rule.resource_type===action.resource_type&&rule.scope==='all'&&rule.environment===environment))];}));
    return {snapshot,actions,readOnly,readOnlyReason,environment,permissions};
  }
  async saveMatrix(role:RecordModel,snapshot:RolePolicies,changes:Record<string,boolean>,reason:string){
    if(roleModule(role)!=='platform-roles'||!reason.trim()||Object.keys(changes).some(key=>key!=='security.view'&&key!=='security.edit'))throw new DataError('validation','请确认明确的组织与安全权限范围和变更说明');
    const generation=this.access.token.sessionSnapshot();
    const guard=()=>{if(generation!==this.access.token.sessionSnapshot()||!this.access.token.read())throw new DataError('permission','登录身份已改变，请重新核对权限变更');};guard();
    await this.access.require({resource_type:'permission_policy',action:'update',resource_id:role.id});guard();
    const current=await this.policyMatrix(role);guard();if(current.snapshot.policy_version!==snapshot.policy_version||JSON.stringify(current.snapshot.policies)!==JSON.stringify(snapshot.policies))throw new DataError('conflict','策略已修改，请刷新并保留待确认变更');
    if(current.readOnly||current.environment===null)throw new DataError('unsupported',current.readOnlyReason??'简化矩阵保持只读');
    let policies:PolicyInput[]=[...current.snapshot.policies];
    for(const [key,enabled] of Object.entries(changes)){
      const selected=current.actions.filter(action=>(action.action==='read')===(key==='security.view'));
      policies=policies.filter(rule=>rule.effect==='deny'||!selected.some(action=>action.action===rule.action&&action.resource_type===rule.resource_type));
      if(enabled)policies.push(...selected.map(action=>({action:action.action,resource_type:action.resource_type,effect:'allow' as const,scope:'all' as const,resource_ids:[],environment:current.environment!,business_id:null,business_version_id:null})));
    }
    const result=await this.access.replaceRolePolicies('platform',role.id,snapshot.policy_version,policies);guard();this.access.token.recheck();return result;
  }
}
const securityActions:Record<string,readonly string[]>={platform_user:['read','create','update'],identity_provider:['read','create','update'],identity_binding:['read','create','delete'],service_identity:['read','create','update'],service_identity_binding:['read','create','delete'],organization:['read','create','update'],organization_unit:['read','create','update','delete'],organization_membership:['read','create','update'],external_organization_binding:['read','create'],platform_role:['read','create','update','delete'],business_role:['read','create','update','delete'],platform_role_assignment:['read','assign','revoke'],business_role_assignment:['read','assign','revoke'],service_role_assignment:['read','assign','revoke'],permission_policy:['read','update']};
function isSupportedSecurityAction(action:AccessAction){return action.domain==='platform'&&securityActions[action.resource_type]?.includes(action.action);}
export function resource(module:RoleModule){return module==='platform-roles'?'platform_role':'business_role';}
function roleModule(role:RecordModel):RoleModule{if(role.source!=='api'||role.module!=='platform-roles'&&role.module!=='business-roles')throw new DataError('validation','真实操作只接受真实角色目录记录');return role.module;}
export const roleAdministration=new RoleAdministrationService(platform.http,access);
