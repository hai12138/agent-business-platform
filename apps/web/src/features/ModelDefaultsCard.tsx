import {useCallback,useEffect,useState} from 'react';
import {access} from '../data/access';
import {DataError} from '../data/contracts';
import {ModelDefaultsClient,modelDefaultPurposeLabels,modelDefaultPurposes,modelDefaultTypeLabels,type ModelDefaultItem,type ModelDefaults} from '../data/model-defaults';
import type {MetadataRecord,ModelConfiguration} from '../data/model-governance';
import type {ModelConnectionStatus} from '../data/model-connection-status';
import {platform} from '../data/service';
import {Alert,Button,Card,ErrorState,Field,Select,Skeleton} from '../ui/components';
import {useRuntimeRead} from './RuntimeInteraction';

const defaultsClient=new ModelDefaultsClient(platform.http);

export function ModelDefaultsCard({models,connections}:{models:MetadataRecord<ModelConfiguration>[]|undefined;connections:Record<string,ModelConnectionStatus>|undefined}){
  const read=useCallback(()=>defaultsClient.defaults(),[]);
  const state=useRuntimeRead<ModelDefaults>(read);
  const grantRead=useCallback(async()=>{try{const decision=await access.decide({action:'update',resource_type:'model_registry'});return decision.decision==='allow';}catch{return false;}},[]);
  const grant=useRuntimeRead(grantRead);
  const canUpdate=grant.data===true;
  const [drafts,setDrafts]=useState<Record<string,string>>({});
  const [busy,setBusy]=useState(''),[notice,setNotice]=useState(''),[error,setError]=useState('');
  useEffect(()=>{if(state.data)setDrafts(Object.fromEntries(state.data.items.map(item=>[item.purpose,item.registry_id??''])));},[state.data]);
  const items=state.data?.items;
  const eligible=(item:ModelDefaultItem)=>!models?[]:models.filter(row=>!row.disabled&&row.configuration.environment==='TEST'&&row.configuration.type===item.type_required);
  const save=async(item:ModelDefaultItem)=>{
    if(busy)return;setBusy(item.purpose);setError('');setNotice('');
    try{
      await defaultsClient.save(item.purpose,drafts[item.purpose]||null,item.revision);
      setNotice('默认模型已保存。');state.reload();
    }catch(reason){
      if(reason instanceof DataError&&reason.code==='conflict'){setNotice('默认模型已被其他操作更新；已重新加载，请核对后再试。');state.reload();}
      else setError(reason instanceof Error?reason.message:'保存失败');
    }finally{setBusy('');}
  };
  return <Card title="默认模型" description="新建业务分析、智能体与知识库时预填的模型；仍可在各处单独更改。">
    {state.loading?<Skeleton/>:state.error?<ErrorState message={state.error} onRetry={state.reload}/>:items?(
      <div className="stack">
        {!canUpdate&&<p className="muted">当前账号只有查看权限；默认模型不可修改。</p>}
        {notice&&<Alert>{notice}</Alert>}
        {error&&<Alert tone="red">{error}</Alert>}
        {modelDefaultPurposes.map(purpose=>{
          const item=items.find(row=>row.purpose===purpose);
          if(!item)return null;
          const options=eligible(item),selected=drafts[purpose]??item.registry_id??'';
          const status=selected?connections?.[selected]:undefined;
          return <div className="model-default-row" key={purpose}>
            <Field label={modelDefaultPurposeLabels[purpose]} hint={modelDefaultTypeLabels[item.type_required]+'模型 · '+(item.status==='unset'?'未设置':item.status==='unavailable'?'默认模型已不可用，请重新选择':item.model_name??'')}>
              <Select value={selected} disabled={!canUpdate||busy!==''} onChange={event=>setDrafts(previous=>({...previous,[purpose]:event.target.value}))}>
                <option value="">未设置</option>
                {options.map(row=><option key={row.id} value={row.id}>{row.configuration.name+' · '+row.configuration.model_id}</option>)}
              </Select>
            </Field>
            {item.status==='unavailable'&&<Alert tone="amber">默认模型已不可用，请重新选择。</Alert>}
            {status?.message&&<p className="muted">连接状态：{status.message}</p>}
            {canUpdate&&<Button variant="secondary" disabled={busy!==''||(selected||'')===(item.registry_id??'')} busy={busy===purpose} onClick={()=>void save(item)}>保存</Button>}
          </div>;
        })}
      </div>
    ):null}
  </Card>;
}
