import {useRef,useState} from 'react';
import {accessToken} from '../data/access';
import {adminError} from '../data/admin-display';
import {DataError} from '../data/contracts';
import {readImportTable,type ImportTable} from '../data/import-table';
import {securityDirectory,type Organization,type OrganizationUnit} from '../data/security-directory';
import {Alert,Button,Checkbox,Field,Input,Modal,Skeleton,Table} from '../ui/components';
import {accountCommandCatch} from './account-outcome';
import {loadOrganizationUnits} from './import-reads';

const requiredHeaders=['单元编码','名称'];
const template='单元编码,名称,上级编码\nDEPT001,销售部,\nDEPT001-01,华东组,DEPT001\n';
interface UnitRow{line:number;code:string;name:string;parentCode:string;parent:UnitRow|null;existing:OrganizationUnit|null;errors:string[];depth:number;skip:boolean}
type RowStatus='成功'|'失败'|'跳过'|'上级未创建，跳过'|'待核实'|'未尝试'|'错误';
interface RowResult{line:number;code:string;name:string;status:RowStatus;detail:string}
const cell=(cells:string[],index:number|undefined)=>index===undefined?'':(cells[index]??'').trim();
function column(table:ImportTable,name:string){const index=table.headers.indexOf(name);return index<0?undefined:index;}
function downloadTemplate(){
 const url=URL.createObjectURL(new Blob(['\uFEFF'+template],{type:'text/csv;charset=utf-8'}));
 const anchor=document.createElement('a');anchor.href=url;anchor.download='组织单元导入模板.csv';anchor.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
function buildRows(table:ImportTable,units:OrganizationUnit[]):UnitRow[]{
 const code=column(table,'单元编码')!,name=column(table,'名称'),parent=column(table,'上级编码');
 const existingByCode=new Map(units.map(row=>[row.code,row]));
 const enabledByCode=new Map(units.filter(row=>row.status==='enabled').map(row=>[row.code,row]));
 const rows:UnitRow[]=table.rows.map((cells,index)=>{
  const errors:string[]=[],line=table.lineNumbers[index]??index+2,rowCode=cell(cells,code),rowName=cell(cells,name),parentCode=cell(cells,parent);
  if(table.rowErrors[index])errors.push(table.rowErrors[index]);
  if(!rowCode)errors.push('单元编码不能为空');
  if(!rowName)errors.push('名称不能为空');
  if(parentCode===rowCode)errors.push('上级编码不能与本行单元编码相同');
  return {line,code:rowCode,name:rowName,parentCode,parent:null,existing:existingByCode.get(rowCode)??null,errors,depth:0,skip:false};
 });
 const byCode=new Map(rows.filter(row=>row.code).map(row=>[row.code,row]));
 const seen=new Map<string,number>();
 for(const row of rows){
  if(row.code&&seen.has(row.code))row.errors.push('单元编码与第 '+seen.get(row.code)+' 行重复');else if(row.code)seen.set(row.code,row.line);
  if(!row.parentCode)continue;
  const fileParent=byCode.get(row.parentCode);
  if(fileParent&&fileParent!==row)row.parent=fileParent;
  else if(!fileParent&&enabledByCode.has(row.parentCode))row.parent=null;
  else if(!fileParent)row.errors.push('上级编码不存在：'+row.parentCode);
 }
 // Depth = longest file-internal parent chain; cycles are reported once per member.
 const state=new Map<UnitRow,'visiting'|'done'>(),depth=(row:UnitRow,trail:UnitRow[]=[]):number=>{
  if(state.get(row)==='done')return row.depth;
  if(state.get(row)==='visiting'||trail.includes(row)){for(const member of trail)member.errors.push('上级编码形成循环');return 0;}
  state.set(row,'visiting');
  const value=row.parent?1+depth(row.parent,[...trail,row]):0;
  row.depth=value;state.set(row,'done');return value;
 };
 for(const row of rows)depth(row);
 for(const row of rows)if(row.existing)row.skip=true;
 return rows.sort((a,b)=>a.depth-b.depth||a.line-b.line);
}
export function UnitImport({organization,onClose}:{organization:Organization;onClose:()=>void}){
 const [step,setStep]=useState<'load'|'preview'|'result'>('load');
 const [table,setTable]=useState<ImportTable>();const [fileError,setFileError]=useState('');
 const [units,setUnits]=useState<OrganizationUnit[]>([]);const [unitsState,setUnitsState]=useState<'idle'|'loading'|'ready'|'error'>('idle');
 const [confirmed,setConfirmed]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState('');
 const [processed,setProcessed]=useState(0),[results,setResults]=useState<RowResult[]>([]);
 const lock=useRef(false);
 const rows=table&&unitsState==='ready'?buildRows(table,units):[];
 const creatable=rows.filter(row=>!row.errors.length&&!row.skip);
 const skipped=rows.filter(row=>!row.errors.length&&row.skip);
 async function accept(file:File){
  setFileError('');setBusy(true);
  try{
   const next=await readImportTable(file);
   const missing=requiredHeaders.filter(name=>!next.headers.includes(name));
   if(missing.length)throw new DataError('validation','缺少必需列：'+missing.join('、'));
   setTable(next);setStep('preview');setUnitsState('loading');setError('');
   try{setUnits(await loadOrganizationUnits(organization.id));setUnitsState('ready');}catch(reason){setUnitsState('error');setError(String(reason));}
  }catch(reason){setTable(undefined);setFileError(String(reason));}
  finally{setBusy(false);}
 }
 async function commit(){
  if(lock.current||!confirmed||busy||!table||unitsState!=='ready')return;
  if(!accessToken.read()){setError('会话已过期，请重新登录后读取组织事实');setConfirmed(false);return;}
  if(!creatable.length){setError('没有可新增的记录。');return;}
  lock.current=true;setBusy(true);setError('');setProcessed(0);setResults([]);
  const outcomes=new Map<number,RowResult>();const resolved=new Map<string,string>();let attempted=0;
  for(const row of rows.filter(item=>!item.errors.length)){
   if(row.existing){resolved.set(row.code,row.existing.id);outcomes.set(row.line,{line:row.line,code:row.code,name:row.name,status:'跳过',detail:'已存在，跳过'});continue;}
   attempted++;setProcessed(attempted);
   let parentId:string|null=null,parentMissing=false;
   if(row.parentCode){
    const known=resolved.get(row.parentCode)??units.find(item=>item.code===row.parentCode&&item.status==='enabled')?.id;
    if(known===undefined)parentMissing=true;else parentId=known;
   }
   if(parentMissing){outcomes.set(row.line,{line:row.line,code:row.code,name:row.name,status:'上级未创建，跳过',detail:'上级单元未创建'});continue;}
   try{
    const created=await securityDirectory.createUnit(organization.id,row.name,row.code,parentId,0);
    resolved.set(row.code,created.id);
    outcomes.set(row.line,{line:row.line,code:row.code,name:row.name,status:'成功',detail:''});
   }catch(reason){
    const outcome=accountCommandCatch(reason);
    if('copy'in outcome){outcomes.set(row.line,{line:row.line,code:row.code,name:row.name,status:'失败',detail:outcome.copy});continue;}
    outcomes.set(row.line,{line:row.line,code:row.code,name:row.name,status:'待核实',detail:'创建结果待核实，请返回组织架构核实，勿重复导入。'});break;
   }
  }
  const ordered=rows.map(row=>outcomes.get(row.line)??{line:row.line,code:row.code,name:row.name,status:(row.errors.length?'错误':'未尝试') as RowStatus,detail:row.errors[0]??''});
  setResults(ordered);setStep('result');
  setBusy(false);lock.current=false;
 }
 return <Modal open title={'导入组织单元 · '+organization.name} width={860} dismissible={!busy} onClose={onClose}><div className="stack">
  {step==='load'&&<>
   <p className="muted">上传 CSV / XLSX 文件；上级编码留空表示根级单元。编码已存在的行将跳过。</p>
   <div className="actions"><Button variant="secondary" onClick={downloadTemplate}>下载模板</Button></div>
   <Field label="导入文件" required hint="列：单元编码、名称（必填）；上级编码（可选）"><Input type="file" accept=".csv,.xlsx" disabled={busy} onChange={async event=>{const file=event.target.files?.[0];if(file)await accept(file);}}/></Field>
   {fileError&&<Alert tone="red">{adminError(fileError)}</Alert>}
   <Alert tone="amber">仅新增 {organization.name} 下的组织单元；已存在编码的行跳过，不覆盖现有单元。</Alert>
  </>}
  {step==='preview'&&table&&<>
   <p className="muted">{table.name} · 已读取 {table.rows.length} 条记录 · 目标组织 {organization.name}</p>
   {unitsState==='loading'&&<Skeleton rows={2}/>}{unitsState==='error'&&<Alert tone="red">现有单元数据读取失败，无法校验上级与已存在编码。</Alert>}
   {unitsState==='ready'&&<div className="grid-3"><Alert title="新增" tone="green">{creatable.length}</Alert><Alert title="跳过">{skipped.length}</Alert><Alert title="错误">{rows.length-creatable.length-skipped.length}</Alert></div>}
   {unitsState==='ready'&&<Table rows={rows} rowKey={row=>String(row.line)} columns={[
    {key:'line',title:'行号',render:row=>row.line},
    {key:'code',title:'单元编码',render:row=>row.code||'—'},
    {key:'name',title:'名称',render:row=>row.name||'—'},
    {key:'parent',title:'上级编码',render:row=>row.parentCode||'（根级）'},
    {key:'check',title:'校验结果',render:row=>row.errors.length?<span className="muted">{row.errors.join('；')}</span>:row.skip?'已存在，跳过':'通过'},
   ]}/>}
   <Checkbox label={'我确认新增 '+creatable.length+' 个组织单元'} checked={confirmed} disabled={busy||unitsState!=='ready'} onChange={event=>setConfirmed(event.target.checked)}/>
   {busy&&<Alert tone="blue">已处理 {processed} / {creatable.length}</Alert>}
   {error&&<Alert tone="red">{adminError(error)}</Alert>}
   <footer className="modal-footer"><Button variant="secondary" disabled={busy} onClick={onClose}>取消</Button><Button busy={busy} disabled={!confirmed||!creatable.length||unitsState!=='ready'} onClick={()=>void commit()}>开始导入</Button></footer>
  </>}
  {step==='result'&&<>
   <Alert tone="blue">导入处理结果：成功 {results.filter(row=>row.status==='成功').length} · 失败 {results.filter(row=>row.status==='失败').length} · 跳过 {results.filter(row=>row.status==='跳过').length} · 上级未创建 {results.filter(row=>row.status==='上级未创建，跳过').length} · 待核实 {results.filter(row=>row.status==='待核实').length} · 未尝试 {results.filter(row=>row.status==='未尝试').length} · 错误 {results.filter(row=>row.status==='错误').length}</Alert>
   {results.some(row=>row.status==='待核实')&&<Alert tone="amber">存在结果待核实的行，已停止后续处理；请返回组织架构核实后再决定是否重新导入。</Alert>}
   <Table rows={results} rowKey={row=>String(row.line)} columns={[
    {key:'line',title:'行号',render:row=>row.line},
    {key:'code',title:'单元编码',render:row=>row.code||'—'},
    {key:'name',title:'名称',render:row=>row.name||'—'},
    {key:'status',title:'结果',render:row=>row.status},
    {key:'detail',title:'说明',render:row=>row.detail||'—'},
   ]}/>
   <footer className="modal-footer"><Button onClick={onClose}>完成</Button></footer>
  </>}
 </div></Modal>;
}
