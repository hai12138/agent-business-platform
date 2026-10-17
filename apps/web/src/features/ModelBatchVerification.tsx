import { useState } from 'react';
import { modelError } from '../data/model-display';
import type { RecordModel } from '../data/contracts';
import { platform } from '../data/service';
import { readModelEvidence,testModelConnection } from '../data/system-admin';
import { Alert,Badge,Button,Modal,Table } from '../ui/components';

type Outcome={id:string;name:string;state:'passed'|'failed';detail:string};
export function ModelBatchVerification({models,actorId,onClose}:{models:RecordModel[];actorId:string;onClose:()=>void}){
 const [results,setResults]=useState<Outcome[]>([]),[busy,setBusy]=useState(false),[started,setStarted]=useState(false);
 async function run(){
  setStarted(true);setBusy(true);
  for(const model of models){
   let outcome:Outcome;
   try{const result=await testModelConnection(model,false,platform,actorId),passed=result.fields.health==='healthy';outcome={id:model.id,name:model.name,state:passed?'passed':'failed',detail:passed?'合成适配器连接与能力验证通过':readModelEvidence(result).filter(item=>item.status==='failed').map(item=>item.detail).join('；')};}
   catch(error){outcome={id:model.id,name:model.name,state:'failed',detail:error instanceof Error?error.message:String(error)};}
   setResults(previous=>[...previous,outcome]);
  }
  setBusy(false);
 }
 const rows=models.map(model=>results.find(row=>row.id===model.id)??{id:model.id,name:model.name,state:'pending',detail:'等待检测'}),passed=results.filter(row=>row.state==='passed').length;
 return <Modal open width={760} title="批量测试模型连接与能力" onClose={()=>{if(!busy)onClose();}}><div className="stack">
  <p className="muted">使用最小合成样例，不携带真实业务或知识数据，不发起真实模型调用。每个模型独立返回结果；失败不会覆盖端点、凭据引用或生产版本。</p>
  <Alert tone={!started||busy?'amber':passed===models.length?'green':'amber'} title={!started?'待检测 '+models.length+' 个已启用模型':busy?'正在检测：'+results.length+' / '+models.length:'检测完成：'+passed+' 项通过，'+(results.length-passed)+' 项未通过'}>只记录适配器明确返回的能力；连接健康不等于支持全部能力。没有验证通过的能力不进入新的生产候选。</Alert>
  <Table rows={rows} rowKey={row=>row.id} columns={[{key:'name',title:'模型',render:row=>row.name},{key:'status',title:'检测状态',render:row=><Badge tone={row.state==='passed'?'green':row.state==='failed'?'red':'muted'}>{row.state==='passed'?'通过':row.state==='failed'?'未通过':'等待检测'}</Badge>},{key:'detail',title:'验证结果',render:row=><span className="wrap">{modelError(row.detail)}</span>}]}/>
  <div className="modal-footer">{!started?<><Button variant="secondary" onClick={onClose}>取消</Button><Button disabled={!models.length} onClick={()=>void run()}>开始检测</Button></>:<Button busy={busy} onClick={onClose}>完成</Button>}</div>
 </div></Modal>;
}
