import {useEffect,useState} from 'react';
import type {RecordModel} from '../data/contracts';
import {platform} from '../data/service';
import {Alert,Button,Field,Modal,Select,Skeleton} from '../ui/components';
import {RealConnectionDialog} from './IntegrationConfigurationDialogs';
import {resourceError} from './resource-display';

/** Edit only the selected source's current immutable TEST binding revision. */
export function SourceConfigurationEditor({source,onClose,onSaved}:{source:RecordModel;onClose:()=>void;onSaved:()=>void}){
 const [bindings,setBindings]=useState<Record<string,unknown>[]|null>(null),[selected,setSelected]=useState(''),[editing,setEditing]=useState(false),[error,setError]=useState(''),[tick,setTick]=useState(0);
 useEffect(()=>{
  let active=true;setBindings(null);setError('');
  void platform.http.integrations.bindings(source.id).then(rows=>{
   if(!active)return;
   const latest=new Map<string,Record<string,unknown>>();
   for(const row of rows){const id=String(row.id);if(!latest.has(id)||Number(row.revision)>Number(latest.get(id)!.revision))latest.set(id,row);}
   const current=[...latest.values()].filter(row=>row.kind===source.fields.kind);
   setBindings(current);setSelected(current.length===1?String(current[0].id):'');setEditing(current.length===0||current.length===1&&editable(current[0]));
  }).catch(reason=>{if(active)setError(resourceError(reason instanceof Error?reason.message:'配置读取失败'));});
  return()=>{active=false;};
 },[source,tick]);
 const binding=bindings?.find(row=>row.id===selected);
 if(bindings&&editing)return <RealConnectionDialog key={selected} type={String(source.fields.type)} source={source} binding={binding} onClose={onClose} onSaved={onSaved}/>;
 return <Modal open title="编辑配置" onClose={onClose}>
  {error?<Alert tone="red">{error}<Button variant="secondary" onClick={()=>setTick(value=>value+1)}>重新读取</Button></Alert>:bindings===null?<Skeleton/>:<>
   <Field label="连接配置"><Select aria-label="连接配置" value={selected} onChange={event=>setSelected(event.target.value)}><option value="">选择配置</option>{bindings.map(row=><option key={String(row.id)} value={String(row.id)}>{row.kind==='rest'?String(row.method)+' '+String(row.origin)+String(row.path):String(row.host)+' / '+String(row.database)+' / '+String(row.schema_name)+'.'+String(row.table_name)} · 修订 {String(row.revision)}{row.enabled?'':' · 已停用'}</option>)}</Select></Field>
   {binding&&!editable(binding)&&<Alert tone="amber">此配置已停用或操作类型不受支持。</Alert>}
   <footer className="modal-footer"><Button variant="secondary" onClick={onClose}>取消</Button><Button disabled={!binding||!editable(binding)} onClick={()=>setEditing(true)}>编辑所选配置</Button></footer>
  </>}
 </Modal>;
}
function editable(row:Record<string,unknown>){return row.enabled===true&&(row.kind==='rest'||(row.kind==='postgresql'||row.kind==='mysql')&&['select','insert'].includes(String(row.operation)));}
