import {useCallback,useState,useSyncExternalStore} from 'react';
import {accessToken} from '../data/access';
import {AgentMyWorkRepository,AgentMyWorkService} from '../data/agent-my-work';
import {ConversationRuntimeClient,type RuntimeAgentEntry} from '../data/conversation-runtime';
import {platform} from '../data/service';
import {Alert,Button,Empty,ErrorState,Field,Select,Skeleton,Tabs} from '../ui/components';
import {RealRuntimeList,RealWorkItems} from './RealRuntime';
import {useRuntimeRead} from './RuntimeInteraction';
import {displayAgentError} from './agent-display';

const directory=new ConversationRuntimeClient(platform.http);
const work=new AgentMyWorkService(new AgentMyWorkRepository(platform.http));
export function RealAgentMyWork(props:{agentId:string;mobile:boolean;configurationId?:string;activeOnly:boolean;query:string}){
 const generation=useSyncExternalStore(accessToken.subscribe,accessToken.snapshot,accessToken.snapshot);
 return <AgentWorkSelection key={props.agentId+':'+props.mobile+':'+generation+':'+(props.configurationId??'')} {...props}/>;
}
function AgentWorkSelection({agentId,mobile,configurationId,activeOnly,query}:{agentId:string;mobile:boolean;configurationId?:string;activeOnly:boolean;query:string}){
 const channel=mobile?'h5':'web';
 const [offset,setOffset]=useState(0),[selected,setSelected]=useState(configurationId??'');
 const read=useCallback(()=>directory.entries(channel,100,offset),[channel,offset]);
 const state=useRuntimeRead(read),entries=(state.data??[]).filter(entry=>entry.agentId===agentId);
 const entry=entries.find(row=>row.configurationId===selected);
 return <><Field label="智能体装配版本"><Select aria-label="智能体装配版本" value={entry?.configurationId??''} disabled={state.loading||!!state.error} onChange={event=>setSelected(event.target.value)}><option value="">请选择当前可用的精确版本</option>{entries.map(row=><option key={row.configurationId} value={row.configurationId}>{row.name+' · '+row.versionId+' · 修订 '+row.configurationRevision}</option>)}</Select></Field>
 <div className="actions spaced"><Button variant="secondary" onClick={state.reload}>刷新可用版本</Button><Button variant="secondary" disabled={offset===0} onClick={()=>{setSelected('');setOffset(value=>Math.max(0,value-100));}}>上一页版本</Button><Button variant="secondary" onClick={()=>{setSelected('');setOffset(value=>value+100);}}>下一页版本</Button></div>
 {state.loading?<Skeleton/>:state.error?<ErrorState message={displayAgentError(state.error)} onRetry={state.reload}/>:entry?<SelectedAgentWork key={[entry.configurationId,entry.configurationRevision,entry.versionId,entry.hash].join(':')} entry={entry} channel={channel} activeOnly={activeOnly} query={query}/>:<Empty title="请选择可用智能体版本" description="仅显示当前身份和渠道可以进入的配置。没有可见版本时不会读取全局待办作为替代。"/>}
 </>;
}
function SelectedAgentWork({entry,channel,activeOnly,query}:{entry:RuntimeAgentEntry;channel:'web'|'h5';activeOnly:boolean;query:string}){
 const [kind,setKind]=useState('tasks');
 const tasks=useCallback(()=>work.tasks(entry,channel),[entry,channel]);
 const instances=useCallback(()=>work.instances(entry,channel),[entry,channel]);
 return <><Alert title={entry.name}>精确智能体版本 {entry.versionId} · 配置修订 {entry.configurationRevision}。只读取装配业务发布版本与当前权限的交集，不授予审批权限。</Alert><Tabs value={kind} onChange={setKind} tabs={[{id:'tasks',label:'工作事项'},{id:'instances',label:'业务实例'}]}/>
 {kind==='tasks'?<RealWorkItems readTasks={tasks} initialQuery={query} activeOnly={activeOnly} endUser mobile={channel==='h5'}/>:<RealRuntimeList readInstances={instances} endUser mobile={channel==='h5'}/>}
 </>;
}
