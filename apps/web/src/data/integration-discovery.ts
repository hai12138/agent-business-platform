import {DataError} from './contracts';
import {accessToken} from './access';
import type {DiscoveryBinding,DiscoveryJobReceipt} from './integration-api';
import {platform,type PlatformService} from './service';
import { randomId } from './webcrypto';

export class IntegrationDiscoveryService {
 constructor(private readonly data:PlatformService){}
 async load(sourceId:string){
  if(this.data.modeFor('data-sources')!=='api')throw new DataError('validation','真实发现只接受 API 来源');
  const [bindings,runs]=await Promise.all([this.data.http.integrations.discoveryBindings(sourceId),this.data.http.integrations.discoveryHistory(sourceId)]);
  return {bindings,runs};
 }
 intent(sourceId:string,binding:DiscoveryBinding):DiscoveryIntent{
  if(this.data.modeFor('data-sources')!=='api'||sourceId!==binding.sourceId||!binding.enabled)throw new DataError('validation','请选择当前启用的精确绑定');
  return new DiscoveryIntent(this.data,structuredClone(binding));
 }
}
export class DiscoveryIntent {
 sent=false;
 readonly requestId=randomId();
 private pending:Promise<DiscoveryJobReceipt>|undefined;
 private receipt:DiscoveryJobReceipt|undefined;
 constructor(private readonly data:PlatformService,readonly binding:DiscoveryBinding){}
 confirm():Promise<DiscoveryJobReceipt>{return this.pending??=this.submit();}
 private async submit(){
  const actor=accessToken.sessionSnapshot();
  const current=(await this.data.http.integrations.discoveryBindings(this.binding.sourceId)).find(row=>row.id===this.binding.id);
  if(actor!==accessToken.sessionSnapshot())throw new DataError('permission','会话已变化，请核对原请求');
  if(!current||!current.enabled||current.revision!==this.binding.revision)throw new DataError('conflict','绑定已更新或停用；不会重新启用旧配置');
  this.sent=true;
  this.receipt=await this.data.http.integrations.prepareDiscovery(this.binding,this.requestId);return this.receipt;
 }
 async refresh(){
  if(!this.sent)throw new DataError('conflict','结构发现尚未提交');
  if(!this.receipt){this.receipt=await this.data.http.integrations.discoveryRequest(this.binding,this.requestId);return this.receipt;}
  this.receipt=await this.data.http.integrations.discoveryResult(this.binding,this.requestId,this.receipt.id);return this.receipt;
 }
}
export const integrationDiscovery=new IntegrationDiscoveryService(platform);
