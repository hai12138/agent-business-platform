import {useRef,useState} from 'react';
import {accessToken} from '../data/access';
import {adminError} from '../data/admin-display';
import {DataError,type RecordModel} from '../data/contracts';
import {readImportTable,type ImportTable} from '../data/import-table';
import {platform} from '../data/service';
import {securityDirectory,validAccountPassword,validAccountPhone,validAccountUsername,type Organization,type OrganizationUnit} from '../data/security-directory';
import {Alert,Button,Checkbox,Field,Input,Modal,Select,Skeleton,Table} from '../ui/components';
import {accountCommandCatch} from './account-outcome';
import {loadEnabledBusinessRoles,loadEnabledOrganizations,loadOrganizationUnits} from './import-reads';

const requiredHeaders=['姓名','登录账号','手机号'];
const template='姓名,登录账号,手机号,邮箱,部门编码,业务角色编码\n张三,zhangsan,13800000000,zhangsan@example.com,DEPT001,BR001;BR002\n';
interface ImportRow{line:number;name:string;username:string;phone:string;email:string|null;unitCode:string;roleCodes:string[];unit:OrganizationUnit|null;roles:RecordModel[];errors:string[]}
type RowStatus='成功'|'失败'|'部分完成'|'待核实'|'未尝试'|'错误';
interface RowResult{line:number;name:string;login:string;status:RowStatus;detail:string}
const cell=(cells:string[],index:number|undefined)=>index===undefined?'':(cells[index]??'').trim();
function column(table:ImportTable,name:string){const index=table.headers.indexOf(name);return index<0?undefined:index;}
function buildRows(table:ImportTable,organization:Organization|undefined,unitsReady:boolean,units:OrganizationUnit[],roles:RecordModel[]):ImportRow[]{
 const name=column(table,'姓名')!,login=column(table,'登录账号')!,phone=column(table,'手机号')!;
 const email=column(table,'邮箱'),dept=column(table,'部门编码'),codes=column(table,'业务角色编码');
 const unitByCode=new Map(units.filter(row=>row.status==='enabled').map(row=>[row.code,row]));
 const roleByCode=new Map(roles.map(row=>[String(row.fields.code),row]));
 const seenLogin=new Map<string,number>(),seenPhone=new Map<string,number>(),rows:ImportRow[]=[];
 table.rows.forEach((cells,index)=>{
  const errors:string[]=[],line=table.lineNumbers[index]??index+2;
  if(table.rowErrors[index])errors.push(table.rowErrors[index]);
  const rowName=cell(cells,name),rowLogin=cell(cells,login),rowPhone=cell(cells,phone),rowEmail=cell(cells,email),unitCode=cell(cells,dept),roleList=cell(cells,codes).split(';').map(value=>value.trim()).filter(Boolean);
  if(!rowName)errors.push('姓名不能为空');
  if(!validAccountUsername(rowLogin))errors.push('登录账号无效：仅限小写字母、数字及 . _ @ -，且不能使用 admin');
  if(!validAccountPhone(rowPhone))errors.push('手机号须为 7–15 位数字（可选 +）');
  if(rowLogin&&seenLogin.has(rowLogin))errors.push('登录账号与第 '+seenLogin.get(rowLogin)+' 行重复');else if(rowLogin)seenLogin.set(rowLogin,line);
  if(rowPhone&&seenPhone.has(rowPhone))errors.push('手机号与第 '+seenPhone.get(rowPhone)+' 行重复');else if(rowPhone)seenPhone.set(rowPhone,line);
  let unit:OrganizationUnit|null=null;
  if(unitCode){
   if(!organization)errors.push('请先选择目标组织以解析部门编码');
   else if(!unitsReady)errors.push('部门数据未就绪，请重新选择组织');
   else{unit=unitByCode.get(unitCode)??null;if(!unit)errors.push('部门编码不存在：'+unitCode);}
  }
  const resolved:RecordModel[]=[];
  for(const code of roleList){const role=roleByCode.get(code);if(role)resolved.push(role);else errors.push('业务角色编码不存在：'+code);}
  rows.push({line,name:rowName,username:rowLogin,phone:rowPhone,email:rowEmail||null,unitCode,roleCodes:roleList,unit,roles:resolved,errors});
 });
 return rows;
}
function downloadTemplate(){
 const url=URL.createObjectURL(new Blob(['\uFEFF'+template],{type:'text/csv;charset=utf-8'}));
 const anchor=document.createElement('a');anchor.href=url;anchor.download='人员导入模板.csv';anchor.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
export function PeopleImport({onClose}:{onClose:()=>void}){
 const [step,setStep]=useState<'load'|'preview'|'result'>('load');
 const [table,setTable]=useState<ImportTable>();const [fileError,setFileError]=useState('');
 const [organizations,setOrganizations]=useState<Organization[]>([]);const [roles,setRoles]=useState<RecordModel[]>([]);const [meta,setMeta]=useState<'idle'|'loading'|'ready'>('idle');
 const [organizationId,setOrganizationId]=useState('');const [units,setUnits]=useState<OrganizationUnit[]>([]);const [unitsState,setUnitsState]=useState<'idle'|'loading'|'ready'|'error'>('idle');
 const [password,setPassword]=useState(''),[passwordConfirm,setPasswordConfirm]=useState('');
 const [confirmed,setConfirmed]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState('');
 const [processed,setProcessed]=useState(0),[results,setResults]=useState<RowResult[]>([]);
 const lock=useRef(false);
 const organization=organizations.find(row=>row.id===organizationId);
 const rows=table?buildRows(table,organization,unitsState==='ready',units,roles):[];
 const valid=rows.filter(row=>!row.errors.length);
 async function pickOrganization(id:string){
  setOrganizationId(id);setUnits([]);setUnitsState(id?'loading':'idle');
  if(!id)return;
  try{setUnits(await loadOrganizationUnits(id));setUnitsState('ready');}catch(reason){setUnitsState('error');setError(String(reason));}
 }
 async function accept(file:File){
  setFileError('');setBusy(true);
  try{
   const next=await readImportTable(file);
   const missing=requiredHeaders.filter(name=>!next.headers.includes(name));
   if(missing.length)throw new DataError('validation','缺少必需列：'+missing.join('、'));
   setTable(next);setStep('preview');setMeta('loading');setError('');
   const [orgs,roleRows]=await Promise.all([loadEnabledOrganizations(),loadEnabledBusinessRoles()]);
   setOrganizations(orgs);setRoles(roleRows);setMeta('ready');
  }catch(reason){setTable(undefined);setFileError(String(reason));}
  finally{setBusy(false);}
 }
 async function commit(){
  if(lock.current||!confirmed||busy||!table)return;
  if(!accessToken.read()){setError('会话已过期，请重新登录后读取用户事实');setConfirmed(false);return;}
  if(!validAccountPassword(password)){setError('密码须为 8–128 位且不含控制字符。');setConfirmed(false);return;}
  if(password!==passwordConfirm){setError('两次输入的密码不一致。');setConfirmed(false);return;}
  if(!valid.length){setError('没有可导入的记录。');return;}
  lock.current=true;setBusy(true);setError('');setProcessed(0);setResults([]);
  const outcomes=new Map<number,RowResult>();let attempted=0;
  try{
   for(const row of rows){
   if(row.errors.length){outcomes.set(row.line,{line:row.line,name:row.name,login:row.username,status:'错误',detail:row.errors.join('；')});continue;}
   attempted++;setProcessed(attempted);
   let personId='';
   try{personId=(await securityDirectory.createPerson({name:row.name,username:row.username,phone:row.phone,email:row.email,password})).platform_user_id;}
   catch(reason){
    const outcome=accountCommandCatch(reason);
    if('copy'in outcome){outcomes.set(row.line,{line:row.line,name:row.name,login:row.username,status:'失败',detail:outcome.copy});continue;}
    outcomes.set(row.line,{line:row.line,name:row.name,login:row.username,status:'待核实',detail:'人员创建结果待核实，请返回目录核实，勿重复导入。'});break;
   }
   const problems:string[]=[];let uncertain=false;
   if(row.unit){
    try{await platform.apiCreate('memberships',{name:'',description:'',fields:{platform_user_id:personId,organization_unit_id:row.unit.id,membership_type:'employee',is_primary:true}});}
    catch(reason){const outcome=accountCommandCatch(reason);if('copy'in outcome)problems.push('部门未完成：'+outcome.copy);else{uncertain=true;problems.push('部门结果待核实');}}
   }
   if(!uncertain)for(const role of row.roles){
    try{await platform.http.assignRole('business-roles',role.id,personId);}
    catch(reason){const outcome=accountCommandCatch(reason);if('copy'in outcome)problems.push('角色 '+String(role.fields.code)+' 未完成：'+outcome.copy);else{uncertain=true;problems.push('角色结果待核实');break;}}
   }
   if(uncertain){outcomes.set(row.line,{line:row.line,name:row.name,login:row.username,status:'待核实',detail:'人员已创建，'+problems.join('；')+'。请返回目录核实，勿重复导入。'});break;}
   outcomes.set(row.line,{line:row.line,name:row.name,login:row.username,status:problems.length?'部分完成':'成功',detail:problems.join('；')});
  }
   const ordered=rows.map(row=>outcomes.get(row.line)??{line:row.line,name:row.name,login:row.username,status:(row.errors.length?'错误':'未尝试') as RowStatus,detail:row.errors[0]??''});
   setResults(ordered);setStep('result');
  }finally{setPassword('');setPasswordConfirm('');setBusy(false);lock.current=false;}
 }
 const disabled=busy;
 return <Modal open title="批量导入人员" width={920} dismissible={!busy} onClose={onClose}><div className="stack">
  {step==='load'&&<>
   <p className="muted">上传 CSV / XLSX 文件，按表头列名读取；文件不包含密码，所有导入人员使用下方统一初始密码。</p>
   <div className="actions"><Button variant="secondary" onClick={downloadTemplate}>下载模板</Button></div>
   <Field label="导入文件" required hint="列：姓名、登录账号、手机号（必填）；邮箱、部门编码、业务角色编码（可选，多个角色编码用 ; 分隔）"><Input type="file" accept=".csv,.xlsx" disabled={busy} onChange={async event=>{const file=event.target.files?.[0];if(file)await accept(file);}}/></Field>
   {fileError&&<Alert tone="red">{adminError(fileError)}</Alert>}
   <Alert tone="amber">导入的人员将拥有平台全部管理权限。部门编码按所选组织内的单元编码解析；业务角色编码按业务角色编码解析。</Alert>
  </>}
  {step==='preview'&&table&&<>
   <p className="muted">{table.name} · 已读取 {table.rows.length} 条记录</p>
   {meta==='loading'?<Skeleton rows={2}/>:<Field label="目标组织" hint="用于解析部门编码；不选择时带部门编码的行将报错"><Select value={organizationId} disabled={busy} onChange={event=>void pickOrganization(event.target.value)}><option value="">不解析部门</option>{organizations.map(row=><option key={row.id} value={row.id}>{row.name} · {row.code}</option>)}</Select></Field>}
   {unitsState==='loading'&&<Skeleton rows={1}/>}{unitsState==='error'&&<Alert tone="red">部门数据读取失败，带部门编码的行将报错。</Alert>}
   <Alert tone="blue">文件中不包含密码；所有导入人员使用此初始密码，首次登录不要求修改。导入的人员将拥有平台全部管理权限。</Alert>
   <div className="grid-3"><Alert title="可导入" tone="green">{valid.length}</Alert><Alert title="错误">{rows.length-valid.length}</Alert></div>
   <Table rows={rows} rowKey={row=>String(row.line)} columns={[
    {key:'line',title:'行号',render:row=>row.line},
    {key:'name',title:'姓名',render:row=>row.name||'—'},
    {key:'login',title:'登录账号',render:row=>row.username||'—'},
    {key:'phone',title:'手机号',render:row=>row.phone||'—'},
    {key:'unit',title:'部门',render:row=>row.unit?.name??(row.unitCode||'—')},
    {key:'roles',title:'业务角色',render:row=>row.roles.map(role=>String(role.fields.code)).join('、')||row.roleCodes.join('、')||'—'},
    {key:'check',title:'校验结果',render:row=>row.errors.length?<span className="muted">{row.errors.join('；')}</span>:'通过'},
   ]}/>
   <Field label="初始密码" required hint="8–128 位，所有导入人员共用；提交后立即清除。"><Input type="password" autoComplete="new-password" value={password} disabled={disabled} onChange={event=>{setPassword(event.target.value);setConfirmed(false);}}/></Field>
   <Field label="确认密码" required><Input type="password" autoComplete="new-password" value={passwordConfirm} disabled={disabled} onChange={event=>{setPasswordConfirm(event.target.value);setConfirmed(false);}}/></Field>
   <Checkbox label={'我确认导入 '+valid.length+' 条记录'} checked={confirmed} disabled={disabled} onChange={event=>setConfirmed(event.target.checked)}/>
   {busy&&<Alert tone="blue">已处理 {processed} / {valid.length}</Alert>}
   {error&&<Alert tone="red">{adminError(error)}</Alert>}
   <footer className="modal-footer"><Button variant="secondary" disabled={busy} onClick={onClose}>取消</Button><Button busy={busy} disabled={!confirmed||!valid.length} onClick={()=>void commit()}>开始导入</Button></footer>
  </>}
  {step==='result'&&<>
   <Alert tone="blue">导入处理结果：成功 {results.filter(row=>row.status==='成功').length} · 部分完成 {results.filter(row=>row.status==='部分完成').length} · 失败 {results.filter(row=>row.status==='失败').length} · 待核实 {results.filter(row=>row.status==='待核实').length} · 未尝试 {results.filter(row=>row.status==='未尝试').length} · 错误 {results.filter(row=>row.status==='错误').length}</Alert>
   {results.some(row=>row.status==='待核实')&&<Alert tone="amber">存在结果待核实的行，已停止后续处理；请返回人员目录核实后再决定是否重新导入。</Alert>}
   <Table rows={results} rowKey={row=>String(row.line)} columns={[
    {key:'line',title:'行号',render:row=>row.line},
    {key:'name',title:'姓名',render:row=>row.name||'—'},
    {key:'login',title:'登录账号',render:row=>row.login||'—'},
    {key:'status',title:'结果',render:row=>row.status},
    {key:'detail',title:'说明',render:row=>row.detail||'—'},
   ]}/>
   <footer className="modal-footer"><Button onClick={onClose}>完成</Button></footer>
  </>}
 </div></Modal>;
}
