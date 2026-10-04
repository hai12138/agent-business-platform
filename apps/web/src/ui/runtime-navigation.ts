/** Existing formal destinations; channel changes composition, never Runtime scope. */
export function globalWorkHref(mobile = false, parameters: Record<string, string> = {}) {
  const query = new URLSearchParams(mobile ? { ...parameters, channel: 'h5' } : parameters).toString();
  return '/my-work' + (query ? '?' + query : '');
}

export const userInstanceHref = (id: string, mobile = false) =>
  (mobile ? '/h5/instances/' : '/my-work/instances/') + encodeURIComponent(id);

/** Exact configuration is selection context only; the server derives every Business/version. */
export function agentWorkHref(agentId:string,mobile=false,configurationId?:string){
  const query=new URLSearchParams();if(mobile)query.set('channel','h5');
  if(configurationId)query.set('configuration_id',configurationId);
  return '/agents/'+encodeURIComponent(agentId)+'/my-work'+(query.size?'?'+query:'');
}
