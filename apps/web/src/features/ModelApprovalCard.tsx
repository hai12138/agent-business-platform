import {useCallback,useEffect,useMemo,useState} from 'react';
import {access} from '../data/access';
import {DataError} from '../data/contracts';
import {ModelApprovalsClient,approvalPurposeLabels,approvalStatusLabels,type ApprovalInput,type ApprovalPurpose,type ModelApproval} from '../data/model-approvals';
import type {ModelConfiguration} from '../data/model-governance';
import {platform} from '../data/service';
import {Alert,Button,Card,ErrorState,Field,Input,Select,Skeleton} from '../ui/components';
import {useRuntimeRead} from './RuntimeInteraction';
import { randomId } from '../data/webcrypto';

const client=new ModelApprovalsClient(platform.http);
const purposes:ApprovalPurpose[]=['business_analysis','agent'];
const dayMs=86400000;

function defaultValidUntil(){return new Date(Date.now()+365*dayMs).toISOString().slice(0,10);}

export function ModelApprovalCard({registryId,config}:{registryId:string;config:ModelConfiguration}){
  const read=useCallback(()=>client.get(registryId),[registryId]);
  const state=useRuntimeRead<ModelApproval>(read);
  const grantRead=useCallback(async()=>{
    try{
      const [registry,egress]=await Promise.all([
        access.decide({action:'update',resource_type:'model_registry'}),
        access.decide({action:'update',resource_type:'data_egress_policy'}),
      ]);
      return registry.decision==='allow'&&egress.decision==='allow';
    }catch{return false;}
  },[]);
  const grant=useRuntimeRead(grantRead);
  const canUpdate=grant.data===true;
  const approval=state.data;
  const [resolved,setResolved]=useState<string[]|null>(null);
  const [confirmed,setConfirmed]=useState(false);
  const [currency,setCurrency]=useState('CNY');
  const [inputPrice,setInputPrice]=useState('');
  const [outputPrice,setOutputPrice]=useState('');
  const [priceRef,setPriceRef]=useState('');
  const [validUntil,setValidUntil]=useState(defaultValidUntil());
  const [selected,setSelected]=useState<ApprovalPurpose[]>([]);
  const [reason,setReason]=useState('');
  const [revokeReason,setRevokeReason]=useState('');
  const [busy,setBusy]=useState(''),[notice,setNotice]=useState(''),[error,setError]=useState('');
  useEffect(()=>{
    if(!approval)return;
    setCurrency(approval.currency??'CNY');
    setInputPrice(approval.input_minor_units_per_million?.toString()??'');
    setOutputPrice(approval.output_minor_units_per_million?.toString()??'');
    setPriceRef(approval.price_reference?.version??'');
    setValidUntil(approval.valid_until?approval.valid_until.slice(0,10):defaultValidUntil());
    setSelected(approval.purposes.filter(p=>p!=='connection_test'));
  },[approval]);
  const isChat=config.type==='Chat';
  const maxDate=useMemo(()=>new Date(Date.now()+365*dayMs).toISOString().slice(0,10),[]);
  const statusLabel=approval?(approval.status==='active'?'已批准至 '+(approval.valid_until??'').slice(0,10):approvalStatusLabels[approval.status]):approvalStatusLabels.none;
  const resolve=async()=>{
    if(busy)return;setBusy('resolve');setError('');setNotice('');
    try{setResolved(await client.resolve(registryId));setConfirmed(false);}
    catch(e){setError(e instanceof Error?e.message:'地址解析失败');}
    finally{setBusy('');}
  };
  const save=async()=>{
    if(busy||!approval)return;setBusy('save');setError('');setNotice('');
    const addresses=resolved??approval.resolved_addresses;
    if(addresses.length===0){setError('请先解析服务地址。');setBusy('');return;}
    if(!confirmed){setError('请确认以上地址为该厂商的服务地址。');setBusy('');return;}
    if(!reason.trim()||!priceRef.trim()||!inputPrice||!validUntil){setError('请填写价格依据、单价、有效期与理由。');setBusy('');return;}
    const input:ApprovalInput={
      expected_revision:approval.revision||null,
      allowed_addresses:addresses,
      currency,
      input_minor_units_per_million:Number(inputPrice),
      output_minor_units_per_million:isChat?Number(outputPrice||'0'):null,
      price_reference:{resource_id:approval.price_reference?.resource_id??randomId(),version:priceRef.trim()},
      valid_until:new Date(validUntil+'T23:59:59Z').toISOString(),
      purposes:['connection_test',...selected],
      reason:reason.trim(),
    };
    try{
      await client.save(registryId,input);
      setNotice('使用批准已保存。');setReason('');state.reload();
    }catch(e){
      if(e instanceof DataError&&e.code==='conflict'){setNotice('批准已被其他操作更新；已重新加载，请核对后再试。');state.reload();}
      else setError(e instanceof Error?e.message:'保存失败');
    }finally{setBusy('');}
  };
  const revoke=async()=>{
    if(busy||!approval)return;setBusy('revoke');setError('');setNotice('');
    try{
      await client.revoke(registryId,approval.revision,revokeReason.trim()||'页面撤销');
      setNotice('使用批准已撤销。');setRevokeReason('');state.reload();
    }catch(e){
      if(e instanceof DataError&&e.code==='conflict'){setNotice('批准已被其他操作更新；已重新加载，请核对后再试。');state.reload();}
      else setError(e instanceof Error?e.message:'撤销失败');
    }finally{setBusy('');}
  };
  const addresses=resolved??approval?.resolved_addresses??[];
  return <Card title="使用批准" description="连接测试与业务分析调用该模型前必须持有的批准；价格与地址以批准时解析为准。">
    {state.loading?<Skeleton/>:state.error?<ErrorState message={state.error} onRetry={state.reload}/>:approval?(
      <div className="stack">
        <p><span className={'badge '+(approval.status==='active'?'badge-ok':'badge-warn')}>{statusLabel}</span>{approval.protocol?' · '+approval.protocol:''}</p>
        {approval.status==='none'&&<Alert tone="amber">该模型尚未获得使用批准；连接测试与业务分析不可用。</Alert>}
        {approval.status==='stale'&&<Alert tone="amber">模型已修改，需重新批准。</Alert>}
        {approval.status==='reapproval_required'&&<Alert tone="amber">批准人已停用或失去权限，需重新批准。</Alert>}
        {!canUpdate&&<p className="muted">当前账号没有批准或外发策略修改权限；使用批准只读。</p>}
        {notice&&<Alert>{notice}</Alert>}
        {error&&<Alert tone="red">{error}</Alert>}
        <div className="grid-2">
          <Field label="币种"><Select value={currency} disabled={!canUpdate||busy!==''} onChange={e=>setCurrency(e.target.value)}><option value="CNY">CNY</option><option value="USD">USD</option></Select></Field>
          <Field label="输入单价（每百万词元，分）"><Input type="number" min={1} value={inputPrice} disabled={!canUpdate||busy!==''} onChange={e=>setInputPrice(e.target.value)}/></Field>
          {isChat&&<Field label="输出单价（每百万词元，分）"><Input type="number" min={1} value={outputPrice} disabled={!canUpdate||busy!==''} onChange={e=>setOutputPrice(e.target.value)}/></Field>}
          <Field label="价格依据"><Input maxLength={200} placeholder="如官方价目版本或合同条款" value={priceRef} disabled={!canUpdate||busy!==''} onChange={e=>setPriceRef(e.target.value)}/></Field>
          <Field label="有效期" hint="最长一年"><Input type="date" min={new Date().toISOString().slice(0,10)} max={maxDate} value={validUntil} disabled={!canUpdate||busy!==''} onChange={e=>setValidUntil(e.target.value)}/></Field>
        </div>
        <Field label="用途"><div className="stack">
          <label className="check"><input type="checkbox" checked disabled/> 连接测试（必选）</label>
          {purposes.map(purpose=><label className="check" key={purpose}><input type="checkbox" checked={selected.includes(purpose)} disabled={!canUpdate||busy!==''} onChange={e=>setSelected(previous=>e.target.checked?[...previous,purpose]:previous.filter(item=>item!==purpose))}/> {approvalPurposeLabels[purpose]}</label>)}
        </div></Field>
        <div className="row">
          <Button variant="secondary" busy={busy==='resolve'} disabled={!canUpdate||busy!==''} onClick={()=>void resolve()}>解析地址</Button>
          {addresses.length>0&&<span className="muted">{addresses.join('，')}</span>}
        </div>
        {addresses.length>0&&<label className="check"><input type="checkbox" checked={confirmed} disabled={!canUpdate||busy!==''} onChange={e=>setConfirmed(e.target.checked)}/> 我已确认以上地址为该厂商的服务地址</label>}
        <Field label="理由"><Input maxLength={500} value={reason} disabled={!canUpdate||busy!==''} onChange={e=>setReason(e.target.value)}/></Field>
        {canUpdate&&<div className="row">
          <Button busy={busy==='save'} disabled={busy!==''||approval.status==='active'&&false} onClick={()=>void save()}>批准</Button>
          {approval.revision>0&&!approval.revoked&&<>
            <Input style={{maxWidth:280}} maxLength={500} placeholder="撤销理由（可选）" value={revokeReason} disabled={busy!==''} onChange={e=>setRevokeReason(e.target.value)}/>
            <Button variant="secondary" busy={busy==='revoke'} disabled={busy!==''} onClick={()=>void revoke()}>撤销</Button>
          </>}
        </div>}
        {approval.reason&&<p className="muted">最近批准理由：{approval.reason}</p>}
      </div>
    ):null}
  </Card>;
}
