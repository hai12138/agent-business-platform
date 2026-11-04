import {expect,it,vi} from 'vitest';
import {afterExit} from './motion';
function fixture(hidden=false){
 const document=Object.assign(new EventTarget(),{visibilityState:hidden?'hidden':'visible'}),dataset:Record<string,string>={};
 let resolve!:()=>void;const finished=new Promise<void>(yes=>{resolve=yes;});
 const element={dataset,ownerDocument:document,isConnected:true,getAnimations:()=>[{finished}]};
 return {document,element:element as unknown as HTMLElement,resolve};
}
it('closes a hidden document without waiting for a suspended animation',()=>{
 const f=fixture(true),complete=vi.fn();afterExit(f.element,complete);expect(complete).toHaveBeenCalledOnce();
});
it('finishes once when a visible animation completes',async()=>{
 const f=fixture(),complete=vi.fn();afterExit(f.element,complete);expect(complete).not.toHaveBeenCalled();f.resolve();await Promise.resolve();await Promise.resolve();await Promise.resolve();expect(complete).toHaveBeenCalledOnce();
});
it('finishes on backgrounding and does not finish again when the animation resumes',async()=>{
 const f=fixture(),complete=vi.fn();afterExit(f.element,complete);f.document.visibilityState='hidden';f.document.dispatchEvent(new Event('visibilitychange'));expect(complete).toHaveBeenCalledOnce();f.resolve();await Promise.resolve();await Promise.resolve();expect(complete).toHaveBeenCalledOnce();
});
it('cancellation retains the surface and removes its listener',async()=>{
 const f=fixture(),complete=vi.fn(),cancel=afterExit(f.element,complete);cancel();f.document.visibilityState='hidden';f.document.dispatchEvent(new Event('visibilitychange'));f.resolve();await Promise.resolve();await Promise.resolve();expect(complete).not.toHaveBeenCalled();expect(f.element.dataset.motion).toBeUndefined();
});
