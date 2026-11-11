import { formatDateTime } from '../ui/datetime';
import {useEffect,useRef,useState,useSyncExternalStore} from 'react';
import {accessToken} from '../data/access';
import {HttpResponseError} from '../data/contracts';
import {platform} from '../data/service';
import {ContentConfigurationClient,type ProcessingConfiguration,type SourceGeneration} from '../data/content-configuration';
import {Alert,Button,Card,Field,Select,Skeleton} from '../ui/components';
import {resourceError} from './resource-display';
function storage(){try{return typeof window==='undefined'?undefined:window.sessionStorage;}catch{return undefined;}}
const sessionSnapshot=()=>accessToken.snapshot()+':'+accessToken.availabilitySnapshot();
const defaultClient=new ContentConfigurationClient(platform.http,accessToken,storage());
interface State {target:string;loading:boolean;busy:boolean;items:SourceGeneration[];choices:ProcessingConfiguration[];next:number|null;error:string;pending:boolean}
const initial=(target:string):State=>({target,loading:true,busy:false,items:[],choices:[],next:null,error:'',pending:false});
export function ContentConfigurationPanel({assetId,revision,historical,disabled,hasSources,selected,onSelect,modelLabels,client=defaultClient}:{assetId:string;revision:number;historical:boolean;disabled:boolean;hasSources:boolean;selected?:string;onSelect:(id:string)=>void;modelLabels:Record<string,string>;client?:ContentConfigurationClient}){
 const session=useSyncExternalStore(accessToken.subscribe,sessionSnapshot,sessionSnapshot),target=assetId+':'+revision+':'+session;
 const [state,setState]=useState(()=>initial(target)),[choice,setChoice]=useState(''),[offset,setOffset]=useState(0),[tick,setTick]=useState(0);
 const current=useRef(target),flight=useRef(false);current.current=target;
 const shown=state.target===target?state:initial(target),pending=()=>{try{return client.pending();}catch{return true;}};
 useEffect(()=>{let active=true;setState(initial(target));setChoice('');
  void (async()=>{try{const page=await client.page(assetId,revision,offset);const choices=historical||disabled?[]:await client.options(assetId,revision).catch(reason=>{if(reason instanceof HttpResponseError&&reason.status===403)return [];throw reason;});if(active)setState({...initial(target),loading:false,...page,choices,next:page.next_offset,pending:pending()});}
   catch(reason){if(active)setState({...initial(target),loading:false,pending:pending(),error:reason instanceof Error?reason.message:'处理配置读取失败'});}})();return()=>{active=false;};
 },[assetId,revision,historical,disabled,session,client,offset,tick,target]);
 const run=async(recover=false)=>{const chosen=shown.choices.find(item=>item.reference.id+':'+item.reference.revision===choice);if(flight.current||!recover&&(!chosen||disabled||historical||!hasSources))return;flight.current=true;setState({...shown,busy:true,error:''});
  try{const result=recover?await client.recover():await client.capture(assetId,revision,chosen!.reference);if(current.current===target){setState(value=>({...value,busy:false,pending:pending()}));if(result?.asset_id===assetId&&result.source_revision===revision)onSelect(result.id);setTick(value=>value+1);}}
  catch(reason){if(current.current===target)setState(value=>({...value,busy:false,pending:pending(),error:reason instanceof Error?reason.message:'处理版本结果待核实'}));}finally{flight.current=false;}
 };
 useEffect(()=>setOffset(0),[assetId,revision]);
 const modelName=(id:string)=>modelLabels[id]??'向量模型';
 return <Card title="处理配置">
  {shown.error&&<Alert tone="red">{resourceError(shown.error)}</Alert>}
  {shown.pending&&<Alert tone="amber" title="处理版本待核实"><Button busy={shown.busy} onClick={()=>void run(true)}>核实原处理版本</Button></Alert>}
  {shown.loading?<Skeleton/>:<div className="stack">
   <Field label="处理版本"><Select value={selected??''} disabled={disabled||shown.busy||shown.pending} onChange={event=>onSelect(event.target.value)}><option value="">使用唯一处理版本</option>{selected&&!shown.items.some(item=>item.id===selected)&&<option value={selected}>已选处理版本（其他页）</option>}{shown.items.map((item,index)=><option key={item.id} value={item.id}>处理版本 {offset+index+1} · {modelName(item.configuration.embedding.id)} · {formatDateTime(item.created_at)}</option>)}</Select></Field>
   {(offset>0||shown.next!==null)&&<div className="actions"><Button variant="secondary" disabled={offset===0||shown.busy} onClick={()=>setOffset(Math.max(0,offset-20))}>上一页处理版本</Button><Button variant="secondary" disabled={shown.next===null||shown.busy} onClick={()=>setOffset(shown.next??offset)}>下一页处理版本</Button></div>}
   {!historical&&!disabled&&<><Field label="来源处理方案"><Select value={choice} disabled={shown.busy||shown.pending} onChange={event=>setChoice(event.target.value)}><option value="">请选择处理配置</option>{shown.choices.map((item,index)=><option key={item.reference.id+':'+item.reference.revision} value={item.reference.id+':'+item.reference.revision}>{modelName(item.configuration.embedding.id)} · 配置 {index+1} / r{item.reference.revision}</option>)}</Select></Field>
    <Button busy={shown.busy} disabled={!choice||!hasSources||shown.pending} onClick={()=>void run()}>保存处理版本</Button><p className="muted">固定当前来源与模型配置；确认预算后开始处理。</p></>}
   <Button variant="secondary" disabled={shown.busy} onClick={()=>setTick(value=>value+1)}>重新读取处理配置</Button>
  </div>}
 </Card>;
}
