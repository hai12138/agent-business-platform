import { access,platformId,type AccessService,type PolicyInput } from './access';
import { DataError } from './contracts';
import { HttpRepository } from './http';

const code='local-product-test-20261009';
const description='Approved P1-P5: 25 Platform ALLOW TEST policies; no bootstrap or tester changes.';
/** Finite approved operator plan. Importing this module never grants anything. */
export function productTestPolicies():PolicyInput[]{
  const groups:[string,string[],PolicyInput['scope']][]=[
    ['business_definition',['create'],'all'],
    ['business_definition',['read','update','propose','confirm','bind','freeze'],'self_owned'],
    ['agent_definition',['read','create','update','freeze'],'all'],
    ['model_registry',['read','create','update','disable'],'all'],
    ['model_policy',['read','create','update'],'all'],
    ['knowledge_asset',['read','create','update','ingest'],'all'],
    ['file',['read','create'],'all'],
    ['plugin_manifest',['read'],'all'],
  ];
  return groups.flatMap(([resource_type,actions,scope])=>actions.map(action=>({resource_type,action,scope,effect:'allow',environment:'TEST',resource_ids:[],business_id:null,business_version_id:null})));
}
function fail():never{throw new DataError('permission','本次 TEST 授权条件不匹配；请保留现状并复核。');}
function exact(policies:PolicyInput[]){
  const fields=(row:PolicyInput)=>JSON.stringify([row.resource_type,row.action,row.scope,row.effect,row.environment,row.resource_ids,row.business_id,row.business_version_id]);
  return JSON.stringify(policies.map(fields).sort())===JSON.stringify(productTestPolicies().map(fields).sort());
}
/** Existing authenticated APIs only; no operator impersonation or private persistence. */
export class ProductTestGrantOperation {
  constructor(private service:AccessService,private http:HttpRepository){}
  private async actor(expected:string){
    platformId(expected);const generation=this.service.token.sessionSnapshot();const actor=await this.service.session();
    if(actor.subject_type!=='human'||actor.subject_id!==expected||generation!==this.service.token.sessionSnapshot())fail();
    return ()=>{if(generation!==this.service.token.sessionSnapshot()||!this.service.token.read())fail();};
  }
  async inspect(expectedActorId:string){
    const current=await this.actor(expectedActorId);
    const roles=await this.http.list('platform-roles');current();
    const existing=roles.find(role=>role.fields.code===code);
    if(existing)fail();
    return {subjectId:expectedActorId,policies:productTestPolicies()};
  }
  async apply(expectedActorId:string){
    const current=await this.actor(expectedActorId);
    const roles=await this.http.list('platform-roles');current();
    // Never adopt or overwrite an earlier/uncertain operation. Retain partial history for inspection.
    if(roles.some(role=>role.fields.code===code))fail();
    const role=await this.http.create('platform-roles',{name:'Local product TEST access',description,fields:{code},links:[]});current();
    const before=await this.service.rolePolicies('platform',role.id);current();
    const members=await this.http.roleAssignments('platform-roles',role.id);current();
    if(before.policies.length||members.length)fail();
    const saved=await this.service.replaceRolePolicies('platform',role.id,before.policy_version,productTestPolicies());current();
    if(!exact(saved.policies))fail();
    const checked=await this.service.rolePolicies('platform',role.id);current();
    if(checked.policy_version!==saved.policy_version||!exact(checked.policies))fail();
    const assignment=await this.http.assignRole('platform-roles',role.id,expectedActorId);current();
    const assigned=await this.http.roleAssignments('platform-roles',role.id);current();
    if(assigned.length!==1||assigned[0].id!==assignment.id||assigned[0].status!=='active'||assigned[0].platform_user_id!==expectedActorId)fail();
    const final=await this.service.rolePolicies('platform',role.id);current();
    if(!exact(final.policies))fail();
    const advisories=[];
    for(const [resource_type,action] of [['business_definition','create'],['agent_definition','read'],['agent_definition','create'],['model_registry','read'],['model_policy','read'],['knowledge_asset','read'],['file','create'],['plugin_manifest','read'],['model_credential','use'],['model_registry','test_connection'],['plugin_manifest','publish']]){
      const value=await this.service.decide({resource_type,action});current();
      if(value.subject_id!==expectedActorId||value.policy_version!==final.policy_version)fail();
      advisories.push({resource_type,action,decision:value.decision});
    }
    const finalMembers=await this.http.roleAssignments('platform-roles',role.id);current();
    const finalPolicies=await this.service.rolePolicies('platform',role.id);current();
    if(finalPolicies.policy_version!==final.policy_version||!exact(finalPolicies.policies)||finalMembers.length!==1||finalMembers[0].id!==assignment.id||finalMembers[0].status!=='active'||finalMembers[0].platform_user_id!==expectedActorId)fail();
    this.service.token.recheck();
    return {roleId:role.id,assignmentId:assignment.id,subjectId:expectedActorId,policyCount:25,policyVersion:final.policy_version,policies:final.policies,advisories};
  }
  async rollback(expectedActorId:string,roleId:string,assignmentId:string){
    const current=await this.actor(expectedActorId);
    const role=await this.http.get('platform-roles',platformId(roleId));current();
    const policies=await this.service.rolePolicies('platform',role.id);current();
    const members=await this.http.roleAssignments('platform-roles',role.id);current();
    if(role.fields.code!==code||role.description!==description||!exact(policies.policies)||members.length!==1||members[0].id!==platformId(assignmentId)||members[0].platform_user_id!==expectedActorId)fail();
    await this.http.revokeRole('platform-roles',role.id,assignmentId);current();
    await this.http.roleLifecycle('platform-roles',role.id,'disabled');current();
    this.service.token.recheck();return {roleId,assignmentId,status:'disabled',historyRetained:true};
  }
}
export function localProductTestOperation(){
  if(!import.meta.env.DEV||window.location.origin!=='https://localhost:19443'||import.meta.env.VITE_OIDC_ISSUER!=='https://localhost:19445/realms/local-acceptance-manual'||import.meta.env.VITE_OIDC_CLIENT_ID!=='local-acceptance-web'||import.meta.env.VITE_DATA_MODE!=='api')fail();
  return new ProductTestGrantOperation(access,new HttpRepository());
}
/** Human invokes in their own signed-in local product; nothing reads or prints their token. */
export function applyApprovedProductTestAccess(expectedActorId:string){return localProductTestOperation().apply(expectedActorId);}
export function rollbackProductTestAccess(expectedActorId:string,roleId:string,assignmentId:string){return localProductTestOperation().rollback(expectedActorId,roleId,assignmentId);}
