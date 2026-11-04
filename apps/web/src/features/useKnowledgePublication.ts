import {useEffect,useState,useSyncExternalStore} from 'react';
import {accessToken} from '../data/access';
import {KnowledgeExecutionClient,type KnowledgePublication} from '../data/knowledge-execution';
import {platform} from '../data/service';
import {resourceError} from './resource-display';
const client=new KnowledgeExecutionClient(platform.http,accessToken);
const snapshot=()=>accessToken.snapshot()+':'+accessToken.availabilitySnapshot();
interface State {target:string;loading:boolean;publication:KnowledgePublication|null;error:string}
/** Resolves only the requested source revision. Reads never choose a draft generation or spend. */
export function useKnowledgePublication(asset:string|undefined,revision:number|undefined,tick=0){
 const session=useSyncExternalStore(accessToken.subscribe,snapshot,snapshot),target=[asset,revision,session,tick].join(':');
 const [state,setState]=useState<State>({target:'',loading:false,publication:null,error:''});
 useEffect(()=>{let active=true;setState({target,loading:!!asset,publication:null,error:''});
  if(asset&&revision)void client.publication(asset,revision).then(publication=>{if(active)setState({target,loading:false,publication,error:''});}).catch(error=>{if(active)setState({target,loading:false,publication:null,error:resourceError(error instanceof Error?error.message:'发布状态读取失败')});});
  return()=>{active=false;};
 },[asset,revision,session,target]);
 return state.target===target?state:{target,loading:!!asset,publication:null,error:''};
}
