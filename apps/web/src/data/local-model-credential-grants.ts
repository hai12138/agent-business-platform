import {access,platformId,type AccessService,type PolicyInput} from './access';
import {DataError,type RecordModel} from './contracts';
import {HttpRepository,type RoleAssignmentDto} from './http';
import {readMetadata,type MetadataRecord,type ModelConfiguration} from './model-governance';

export const modelCredentialRoleCode='local-model-credential-test-20261009';
const description='Approved five TEST model credential permissions for one reviewed Registry and one Human; no Provider admission.';
export function modelCredentialPolicies(registryId:string):PolicyInput[]{
  platformId(registryId);
  return [...['read','provision','use','revoke'].map(action=>({resource_type:'model_credential',action})),{resource_type:'model_registry',action:'test_connection'}]
    .map(action=>({...action,effect:'allow',scope:'explicit_resources',environment:'TEST',resource_ids:[registryId],business_id:null,business_version_id:null}));
}
function fail():never{throw new DataError('permission','本次模型授权条件不匹配；请保留现状并复核。');}
type InspectionStage='identity'|'roles'|'model';
const stageNames:Record<InspectionStage,string>={identity:'当前登录身份',roles:'已有角色目录',model:'已批准的模型'};
/** Only bounded local diagnostics reach the UI, never response bodies or arbitrary errors. */
export class ModelGrantInspectionError extends DataError {
  constructor(readonly stage:InspectionStage,readonly issue:string,message:string){super('validation',message);}
}
function inspectionFailure(stage:InspectionStage,error:unknown):never{
  if(error instanceof ModelGrantInspectionError)throw error;
  const code=error instanceof DataError?error.code:'network';
  const explanation=code==='permission'?'读取被拒绝或登录已失效':code==='not_found'?'记录不存在或当前不可见':code==='validation'?'返回数据未通过校验':'读取未完成';
  throw new ModelGrantInspectionError(stage,code,stageNames[stage]+'：'+explanation+'。本次核对未写入授权，请保留现状并复核。');
}
export function modelGrantInspectionMessage(error:unknown){
  return error instanceof ModelGrantInspectionError?error.message+' 本次核对未创建角色或写入授权。':'无法核对授权条件；本次核对未写入授权，请保留现状并复核。';
}
function exact(rows:PolicyInput[],id:string){
  const fields=(row:PolicyInput)=>JSON.stringify([row.resource_type,row.action,row.effect,row.scope,row.environment,row.resource_ids,row.business_id,row.business_version_id]);
  return JSON.stringify(rows.map(fields).sort())===JSON.stringify(modelCredentialPolicies(id).map(fields).sort());
}
/** An explicit local operator plan. IDs come from the approved link, never from display names. */
export class ModelCredentialGrantOperation {
  readonly subjectId:string;
  readonly registryId:string;
  private reviewed:MetadataRecord<ModelConfiguration>|undefined;
  private generation:number|undefined;
  private attempted=false;
  private lifecycle=0;
  constructor(private service:AccessService,private http:HttpRepository,subjectId:string,registryId:string){
    this.subjectId=platformId(subjectId);this.registryId=platformId(registryId);
  }
  private async actor(){
    const generation=this.service.token.sessionSnapshot(),lifecycle=this.lifecycle;
    if(!this.service.token.read()||this.generation!==undefined&&this.generation!==generation)fail();
    const current=()=>{if(lifecycle!==this.lifecycle||generation!==this.service.token.sessionSnapshot()||!this.service.token.read())fail();};
    const actor=await this.service.session();current();
    if(actor.subject_type!=='human'||actor.subject_id!==this.subjectId)throw new ModelGrantInspectionError('identity','wrong_actor','当前登录身份与批准的唯一 Human 不一致。请使用批准账号重新打开此链接。');
    return {current,generation};
  }
  cancel(){this.lifecycle++;}
  private async model(){
    const row=readMetadata(await this.http.request('/model-registry/'+this.registryId),'model-registry') as MetadataRecord<ModelConfiguration>;
    if(row.id!==this.registryId)throw new ModelGrantInspectionError('model','wrong_model','返回的模型 ID 与批准目标不一致，已停止核对。');
    if(row.disabled)throw new ModelGrantInspectionError('model','disabled_model','已批准的模型已停用（当前修订 '+row.revision+'）。请返回模型页面核对；此链接不能自动改为其他模型。');
    if(row.selected_revision!==row.revision)throw new ModelGrantInspectionError('model','historical_model','读取到历史模型修订，尚未核对当前修订。请刷新后复核。');
    if(row.configuration.environment!=='TEST')throw new ModelGrantInspectionError('model','wrong_environment','已批准模型不在 TEST 环境，已停止核对，未扩大授权范围。');
    return row;
  }
  private sameModel(row:MetadataRecord<ModelConfiguration>){if(!this.reviewed||JSON.stringify(row)!==JSON.stringify(this.reviewed))fail();}
  private role(row:RecordModel){if(row.fields.code!==modelCredentialRoleCode||row.description!==description||row.status!=='enabled')fail();}
  private member(rows:RoleAssignmentDto[],assignmentId:string){
    if(rows.length!==1||rows[0].id!==assignmentId||rows[0].status!=='active'||rows[0].platform_user_id!==this.subjectId)fail();
  }
  async inspect(){
    if(this.attempted)fail();
    this.reviewed=undefined;
    let stage:InspectionStage='identity';
    try{
      const {current,generation}=await this.actor();
      stage='roles';const roles=await this.http.list('platform-roles');current();
      if(roles.some(row=>row.fields.code===modelCredentialRoleCode))throw new ModelGrantInspectionError('roles','existing_role','已有同名授权角色，可能来自先前操作。请核对其策略和成员；本次不会重复创建或覆盖。');
      stage='model';const model=await this.model();current();this.reviewed=model;this.generation=generation;
      return {subjectId:this.subjectId,model,policies:modelCredentialPolicies(this.registryId)};
    }catch(error){inspectionFailure(stage,error);}
  }
  async apply(){
    if(this.attempted||!this.reviewed)fail();this.attempted=true;
    const {current}=await this.actor();
    const model=await this.model();current();this.sameModel(model);
    const roles=await this.http.list('platform-roles');current();
    // Never adopt a shared, existing, partial or uncertain role.
    if(roles.some(row=>row.fields.code===modelCredentialRoleCode))fail();
    const role=await this.http.create('platform-roles',{name:'Local model credential TEST access',description,fields:{code:modelCredentialRoleCode},links:[]});current();this.role(role);
    const before=await this.service.rolePolicies('platform',role.id);current();
    const members=await this.http.roleAssignments('platform-roles',role.id);current();
    if(before.policies.length||members.length)fail();
    const saved=await this.service.replaceRolePolicies('platform',role.id,before.policy_version,modelCredentialPolicies(this.registryId));current();
    if(!exact(saved.policies,this.registryId))fail();
    const checked=await this.service.rolePolicies('platform',role.id);current();
    if(checked.policy_version!==saved.policy_version||!exact(checked.policies,this.registryId))fail();
    const latest=await this.model();current();this.sameModel(latest);
    const assignment=await this.http.assignRole('platform-roles',role.id,this.subjectId);current();
    const assigned=await this.http.roleAssignments('platform-roles',role.id);current();this.member(assigned,assignment.id);
    const final=await this.service.rolePolicies('platform',role.id);current();
    if(!exact(final.policies,this.registryId))fail();
    const advisories=[];
    for(const {resource_type,action} of modelCredentialPolicies(this.registryId)){
      const value=await this.service.decide({resource_type,action,resource_id:this.registryId});current();
      if(value.subject_type!=='human'||value.subject_id!==this.subjectId||value.resource_id!==this.registryId||value.policy_version!==final.policy_version)fail();
      advisories.push({resource_type,action,decision:value.decision});
    }
    const lastRole=await this.http.get('platform-roles',role.id);current();this.role(lastRole);
    const lastMembers=await this.http.roleAssignments('platform-roles',role.id);current();this.member(lastMembers,assignment.id);
    const lastPolicies=await this.service.rolePolicies('platform',role.id);current();
    if(lastPolicies.policy_version!==final.policy_version||!exact(lastPolicies.policies,this.registryId))fail();
    this.service.token.recheck();
    return {roleId:role.id,assignmentId:assignment.id,subjectId:this.subjectId,registryId:this.registryId,policyCount:5,policyVersion:final.policy_version,policies:final.policies,advisories};
  }
}
export function localModelCredentialOperation(subjectId:string,registryId:string){
  if(!import.meta.env.DEV||window.location.origin!=='https://localhost:19443'||import.meta.env.VITE_OIDC_ISSUER!=='https://localhost:19445/realms/local-acceptance-manual'||import.meta.env.VITE_OIDC_CLIENT_ID!=='local-acceptance-web'||import.meta.env.VITE_DATA_MODE!=='api')fail();
  return new ModelCredentialGrantOperation(access,new HttpRepository(),subjectId,registryId);
}
