import {expect,it,vi} from 'vitest';
import {MemoryAccessToken} from './access';
import type {IdentityProvider} from './security-directory';
import {ServiceAuthenticationClient} from './service-authentication';
const id=(n:number)=>'b6100000-0000-4000-8000-'+String(n).padStart(12,'0');
const provider:IdentityProvider={id:id(1),name:'Local',status:'enabled',created_at:'2026-11-05T00:00:00Z',updated_at:'2026-11-05T00:00:00Z',issuer:'https://localhost:19445/realms/test'};
const actor={subject_id:id(2),subject_type:'human'},service=id(3),binding={id:id(4),service_identity_id:service,identity_provider_id:provider.id,subject:'service-subject',status:'enabled',created_at:'2026-11-05T00:00:00Z',unbound_at:null};
function setup(){const values=new Map<string,string>(),store={getItem:(k:string)=>values.get(k)??null,setItem:(k:string,v:string)=>{values.set(k,v);}},request=vi.fn(),token=new MemoryAccessToken();return {request,make:()=>new ServiceAuthenticationClient({request},store,token)};}
it('submits only explicit issuer/subject to the selected Service and verifies the provider',async()=>{
 const f=setup();f.request.mockResolvedValueOnce(actor).mockResolvedValueOnce(binding);await f.make().bind(service,provider,binding.subject);
 expect(f.request).toHaveBeenLastCalledWith('/service-identities/'+service+'/identity-bindings','POST',{issuer:provider.issuer,subject:binding.subject});expect(f.make().pending(service)).toBeNull();
});
it('restores a lost original binding by read only and never repeats the grant',async()=>{
 const f=setup();f.request.mockResolvedValueOnce(actor).mockRejectedValueOnce(Error('lost'));await expect(f.make().bind(service,provider,binding.subject)).rejects.toThrow('lost');
 await expect(f.make().bind(service,provider,binding.subject)).rejects.toThrow();f.request.mockResolvedValueOnce(actor).mockResolvedValueOnce([binding]);await f.make().recover(service);expect(f.make().pending(service)).toBeNull();expect(f.request.mock.calls.filter(c=>c[1]==='POST')).toHaveLength(1);
});
it.each(['actor','provider','subject','unbound','foreign-service'])('keeps the original lock on %s mismatch',async kind=>{
 const f=setup();f.request.mockResolvedValueOnce(actor).mockRejectedValueOnce(Error('lost'));await expect(f.make().bind(service,provider,binding.subject)).rejects.toThrow();
 const row={...binding,...(kind==='provider'?{identity_provider_id:id(9)}:kind==='subject'?{subject:'another'}:kind==='unbound'?{status:'unbound'}:kind==='foreign-service'?{service_identity_id:id(9)}:{})};
 f.request.mockResolvedValueOnce(kind==='actor'?{...actor,subject_id:id(9)}:actor).mockResolvedValueOnce([row]);await expect(f.make().recover(service)).rejects.toThrow();expect(f.make().pending(service)).not.toBeNull();expect(f.request.mock.calls.filter(c=>c[1]==='POST')).toHaveLength(1);
});
