import { useState } from 'react';
import { modelDisplay,modelError } from '../data/model-display';
import type { RecordModel } from '../data/contracts';
import { modelCapabilities,readModelEvidence,testModelConnection } from '../data/system-admin';
import { stringList } from '../data/runtime';
import { platform } from '../data/service';
import { Alert,Button,Field,Input,Modal,Status } from '../ui/components';
export function ModelVerification({model,actorId,onClose,onSaved}:{model:RecordModel;actorId:string;onClose:()=>void;onSaved:(model:RecordModel)=>void}){
  const [current,setCurrent]=useState(model);const [phase,setPhase]=useState<'checking'|'failed'|'passed'>('checking');const [busy,setBusy]=useState(false);const [error,setError]=useState('');
  async function check(){setBusy(true);setError('');try{const result=await testModelConnection(current,false,platform,actorId);setCurrent(result);setPhase(result.fields.health==='healthy'?'passed':'failed');}catch(reason){setError(String(reason));setPhase('failed');}finally{setBusy(false);}}
  const verified=stringList(current.fields.verified_capabilities);
  return <Modal open title={phase==='checking'?'测试模型连接与能力':phase==='failed'?'模型检测失败':'模型能力验证通过'} onClose={()=>{if(!busy)onClose();}}><div className="stack"><p className="muted">使用最小合成样例，不携带真实业务或知识数据；不发起真实模型调用。</p><div className="grid-2">{[['provider','服务提供方 / 兼容协议'],['environment','运行环境'],['name','显示名称'],['type','模型类型'],['model_id','模型 ID'],['location','部署位置'],['endpoint','基础地址'],['auth','认证方式']].map(([key,label])=><Field key={key} label={label}><Input readOnly value={key==='name'?current.name:key==='auth'?'凭据引用':['environment','type','location'].includes(key)?modelDisplay(current.fields[key]??'—'):String(current.fields[key]??'—')}/></Field>)}</div><Field label="凭据引用"><Input readOnly value={String(current.fields.credential_ref??'—')}/></Field>
  {phase==='checking'?<Alert tone="amber" title={busy?'正在验证连接与能力':'待执行合成连接与能力检测'}>只验证适配器明确返回的能力；连接健康不等于支持全部能力。检测结果由合成适配器返回，不代表真实端点连通。</Alert>:phase==='failed'?<Alert tone="red" title="连接与能力验证未通过">{modelError(error||readModelEvidence(current).find(item=>item.status==='failed')?.detail||'缺少有效验证证据')}。未验证记录不进入生产模型候选；修正凭据引用或端点后重新检测。</Alert>:<Alert tone="green" title={'验证完成 · '+verified.length+' 项能力通过'}>{verified.map(modelDisplay).join(' / ')}。未验证能力不会自动声明支持；真实环境仍需独立验证。</Alert>}
  <div className="actions">{modelCapabilities.map(capability=><Status key={capability} value={modelDisplay(capability)+' · '+(phase==='passed'&&verified.includes(capability)?'通过':'待验证')}/>)}</div><div className="actions"><Button variant="secondary" disabled={busy} onClick={onClose}>取消</Button>{phase==='checking'?<Button busy={busy} onClick={()=>void check()}>开始检测</Button>:<><Button variant="secondary" onClick={()=>{setPhase('checking');setError('');}}>{phase==='failed'?'重新检测':'测试连接与能力'}</Button><Button disabled={!!error} onClick={()=>onSaved(current)}>{phase==='failed'?'保存未验证草稿':'保存验证结果'}</Button></>}</div></div></Modal>;
}
