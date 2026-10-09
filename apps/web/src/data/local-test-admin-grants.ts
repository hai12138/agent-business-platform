import {access,platformId,type AccessService,type PolicyInput} from './access';
import {DataError,type RecordModel} from './contracts';
import {HttpRepository,type RoleAssignmentDto} from './http';
import plan from './local-test-admin-plan.json';

export const testAdminRoleCode='local-platform-test-admin-20261009';
const description='Approved fixed 111 Platform ALLOW all TEST actions for one Human; no fee or execution admission.';
export function testAdminGroups(){return plan.map(row=>({...row,actions:[...row.actions]}));}
export function testAdminPolicies():PolicyInput[]{
  return plan.flatMap(({resource_type,actions})=>actions.map(action=>({resource_type,action,effect:'allow',scope:'all',environment:'TEST',resource_ids:[],business_id:null,business_version_id:null})));
}
function fail():never{throw new DataError('permission','当前身份、目录或授权记录与批准方案不一致，请保留现状并复核。');}
function exact(rows:PolicyInput[]){
  const key=(p:PolicyInput)=>JSON.stringify([p.resource_type,p.action,p.effect,p.scope,p.environment,p.resource_ids,p.business_id,p.business_version_id]);
  return JSON.stringify(rows.map(key).sort())===JSON.stringify(testAdminPolicies().map(key).sort());
}
/** Fixed approved local plan. Reading the server catalog never adds future actions to it. */
export class TestAdminGrantOperation {
  readonly subjectId:string;
  private generation:number|undefined;
  private reviewed=false;
  private attempted=false;
  private lifecycle=0;
  constructor(private service:AccessService,private http:HttpRepository,subjectId:string){this.subjectId=platformId(subjectId);}
  cancel(){this.lifecycle++;}
  private async actor(){
    const generation=this.service.token.sessionSnapshot(),lifecycle=this.lifecycle;
    const current=()=>{if(lifecycle!==this.lifecycle||generation!==this.service.token.sessionSnapshot()||!this.service.token.read())fail();};current();
    if(this.generation!==undefined&&this.generation!==generation)fail();
    const actor=await this.service.session();current();
    if(actor.subject_type!=='human'||actor.subject_id!==this.subjectId)fail();
    return {current,generation};
  }
  private async catalog(){
    const rows=await this.service.catalog(),keys=rows.filter(row=>row.domain==='platform').map(row=>row.resource_type+'/'+row.action);
    if(new Set(keys).size!==keys.length||testAdminPolicies().some(row=>!keys.includes(row.resource_type+'/'+row.action)))fail();
  }
  private role(row:RecordModel){if(row.module!=='platform-roles'||row.source!=='api'||row.fields.code!==testAdminRoleCode||row.description!==description||row.status!=='enabled')fail();}
  private member(rows:RoleAssignmentDto[],id:string){if(rows.length!==1||rows[0].id!==id||rows[0].status!=='active'||rows[0].platform_user_id!==this.subjectId)fail();}
  async inspect(){
    if(this.attempted)fail();this.reviewed=false;
    const {current,generation}=await this.actor();await this.catalog();current();
    const roles=await this.http.list('platform-roles');current();
    if(roles.some(row=>row.fields.code===testAdminRoleCode))throw new DataError('conflict','已有同名 TEST 管理员角色，请核对其策略与成员；本次不重复创建或覆盖。');
    this.generation=generation;this.reviewed=true;
    return {subjectId:this.subjectId,policies:testAdminPolicies()};
  }
  async apply(){
    if(this.attempted||!this.reviewed)fail();this.attempted=true;
    const {current}=await this.actor();await this.catalog();current();
    const roles=await this.http.list('platform-roles');current();if(roles.some(row=>row.fields.code===testAdminRoleCode))fail();
    const role=await this.http.create('platform-roles',{name:'Local Platform TEST administrator',description,fields:{code:testAdminRoleCode},links:[]});current();this.role(role);
    const before=await this.service.rolePolicies('platform',role.id);current();
    const members=await this.http.roleAssignments('platform-roles',role.id);current();if(before.policies.length||members.length)fail();
    const saved=await this.service.replaceRolePolicies('platform',role.id,before.policy_version,testAdminPolicies());current();if(!exact(saved.policies))fail();
    const checked=await this.service.rolePolicies('platform',role.id);current();if(checked.policy_version!==saved.policy_version||!exact(checked.policies))fail();
    const assignment=await this.http.assignRole('platform-roles',role.id,this.subjectId);current();
    const assigned=await this.http.roleAssignments('platform-roles',role.id);current();this.member(assigned,assignment.id);
    const final=await this.service.rolePolicies('platform',role.id);current();if(!exact(final.policies))fail();
    const lastRole=await this.http.get('platform-roles',role.id);current();this.role(lastRole);
    const lastMembers=await this.http.roleAssignments('platform-roles',role.id);current();this.member(lastMembers,assignment.id);
    const last=await this.service.rolePolicies('platform',role.id);current();if(last.policy_version!==final.policy_version||!exact(last.policies))fail();
    this.service.token.recheck();
    return {roleId:role.id,assignmentId:assignment.id,subjectId:this.subjectId,policyCount:last.policies.length,policyVersion:last.policy_version};
  }
}
export function localTestAdminOperation(subjectId:string){
  if(!import.meta.env.DEV||window.location.origin!=='https://localhost:19443'||import.meta.env.VITE_OIDC_ISSUER!=='https://localhost:19445/realms/local-acceptance-manual'||import.meta.env.VITE_OIDC_CLIENT_ID!=='local-acceptance-web'||import.meta.env.VITE_DATA_MODE!=='api')fail();
  return new TestAdminGrantOperation(access,new HttpRepository(),subjectId);
}
