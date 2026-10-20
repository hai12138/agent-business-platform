import { beforeEach,expect,it,vi } from 'vitest';
import type { ReactElement,ReactNode } from 'react';
import { Input,Textarea,Modal } from './components';
const h=vi.hoisted(()=>({blocked:false,notice:null as ReactNode,cursor:0,refs:[] as Array<{current:unknown}>,effects:[] as Array<{run:()=>unknown;deps:unknown}>,finish:undefined as undefined|(()=>void),cancel:vi.fn()}));
vi.mock('react',async original=>({...await original<typeof import('react')>(),
  useContext:()=>({notice:h.notice,blocked:()=>h.blocked}),useId:()=> 'fixture-dialog',
  useRef:(initial:unknown)=>h.refs[h.cursor++]??(h.refs[h.cursor-1]={current:initial}),
  useEffect:(run:()=>unknown,deps:unknown)=>{h.effects.push({run,deps});},
}));
vi.mock('./motion',()=>({afterExit:(element:{dataset:Record<string,string>},finish:()=>void)=>{element.dataset.motion='exit';h.finish=finish;return h.cancel.mockImplementation(()=>{delete element.dataset.motion;});}}));
beforeEach(()=>{h.blocked=false;h.notice=null;h.cursor=0;h.refs=[];h.effects=[];h.finish=undefined;h.cancel.mockReset();});
it.each([false,true])('preserves existing readonly=%s and the input identity/value across recovery',readOnly=>{
  for(const Control of [Input,Textarea]){
    const props={value:'ordinary draft',readOnly,'aria-label':'draft',ref:()=>undefined};const before=Control(props);expect(before.props.readOnly).toBe(readOnly);
    h.notice='recovery';const paused=Control(props);expect(paused.props.readOnly).toBe(true);expect(paused.props.value).toBe(props.value);expect(paused.props.disabled).toBeUndefined();expect(paused.type).toBe(before.type);expect(paused.props.ref).toBe(props.ref);
    h.notice=null;expect(Control(props).props.readOnly).toBe(readOnly);
  }
});
function fixture(){
  const dialog={open:false,dataset:{} as Record<string,string>,showModal:vi.fn(()=>{dialog.open=true;}),close:vi.fn(()=>{dialog.open=false;})},onClose=vi.fn(),child=<textarea defaultValue="ordinary draft"/>;
  const render=(open=true)=>{h.cursor=0;h.effects=[];return Modal({open,title:'Fixture',children:child,onClose});};
  const tree=render();h.refs[0].current=dialog;h.effects.forEach(effect=>effect.run());
  const parts=(node:typeof tree)=>node.props.children as Array<ReactElement<{children:ReactNode[]}>|null>;
  const close=(node=tree)=>(parts(node)[0]!.props.children[1] as ReactElement<{onClick:()=>void}>).props.onClick();
  return {dialog,onClose,child,render,tree,parts,close};
}
it('keeps native dialog/body child slots and open dependencies while exposing recovery inside the dialog',()=>{
  const f=fixture();expect(f.parts(f.tree)[1]!.props.children).toEqual([null,f.child]);expect(h.effects[0].deps).toEqual([true]);
  h.blocked=true;h.notice=<div data-session-recovery>Recover</div>;const paused=f.render();
  expect(f.parts(paused)[1]!.props.children).toEqual([h.notice,f.child]);expect(h.effects[0].deps).toEqual([true]);expect(f.dialog.showModal).toHaveBeenCalledOnce();
  const cancel={preventDefault:vi.fn()};paused.props.onCancel(cancel);f.close(paused);
  expect(cancel.preventDefault).toHaveBeenCalledOnce();expect(f.dialog.close).not.toHaveBeenCalled();expect(f.onClose).not.toHaveBeenCalled();
});
it('blocks old dismiss completion before React updates, cancels the exit, and permits ordinary closing after recovery',()=>{
  const f=fixture();f.close();expect(h.finish).toBeDefined();h.blocked=true;h.finish!();
  expect(f.dialog.close).not.toHaveBeenCalled();expect(f.onClose).not.toHaveBeenCalled();
  h.notice='recovery';f.render();h.effects[1].run();expect(h.cancel).toHaveBeenCalled();
  h.blocked=false;h.notice=null;f.close(f.render());h.finish!();expect(f.dialog.close).toHaveBeenCalledOnce();expect(f.onClose).toHaveBeenCalledOnce();
});
it('also fences an already scheduled controlled close when availability changes before commit',()=>{
  const f=fixture();f.render(false);h.effects[0].run();h.blocked=true;h.finish!();
  expect(f.dialog.close).not.toHaveBeenCalled();expect(f.onClose).not.toHaveBeenCalled();expect(f.dialog.dataset.motion).toBeUndefined();
});
