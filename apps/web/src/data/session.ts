import { DataError } from './contracts';
import type { StoragePort } from './mock';
import { platform, type PlatformService } from './service';
const KEY='abp.preview.session.f9';
/** Local synthetic actor selection only; never credentials, tokens or real OIDC authentication. */
export class PreviewSessionService {
  private selected:string;private listeners=new Set<()=>void>();
  constructor(private data:PlatformService,private storage?:StoragePort){this.selected=storage?.getItem(KEY)??(data.modeFor('users')==='api'?'':'u1');}
  actorId=()=>this.selected;
  subscribe=(listener:()=>void)=>{this.listeners.add(listener);return()=>{this.listeners.delete(listener);};};
  private select(id:string){this.storage?.setItem(KEY,id);this.selected=id;this.listeners.forEach(listener=>listener());}
  async current(){
    if(this.data.modeFor('users')==='api')throw new DataError('unsupported','真实会话尚无前端 API Contract');
    if(!this.selected)throw new DataError('permission','会话已结束，请重新登录');
    const actor=await this.data.get('users',this.selected);
    if(actor.status!=='enabled'||actor.fields.principal_kind!=='human')throw new DataError('permission','当前会话不可用，请重新登录');
    return actor;
  }
  async signIn(username:string){
    if(this.data.modeFor('users')==='api')throw new DataError('unsupported','真实认证尚无前端 API Contract');
    const actor=(await this.data.list('users')).find(row=>row.fields.username===username.trim());
    if(!actor||actor.status!=='enabled'||actor.fields.principal_kind!=='human')throw new DataError('permission','账号或会话校验失败，请重新输入或联系管理员');
    this.select(actor.id);return actor;
  }
  signOut(){this.select('');}
}
export const previewSession=new PreviewSessionService(platform,typeof window==='undefined'?undefined:window.sessionStorage);
