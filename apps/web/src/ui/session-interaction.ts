/** Native defaults may select/copy text; stale product handlers may never run. */
export function installSessionInteractionGuard(blocked:()=>boolean,target:Window=window):()=>void{
  const url=()=>target.location.pathname+target.location.search+target.location.hash;
  let retained=url(),state=target.history.state;
  const options={capture:true,passive:false};
  // Lifecycle focus/visibility/storage must reach renewal and cross-tab logout.
  const events=['click','dblclick','auxclick','contextmenu','pointerdown','pointerup','pointermove','mousedown','mouseup','mousemove','touchstart','touchend','touchmove','wheel','keydown','keyup','beforeinput','input','change','submit','reset','paste','cut','copy','drop','dragstart','compositionstart','compositionupdate','compositionend','select','focusin','focusout'];
  const interact=(event:Event)=>{
    if(!blocked())return;
    const element=event.target as Element|null;
    if(typeof element?.closest!=='function')return;
    if(element.closest('[data-session-recovery]'))return;
    const control=element.closest('input,textarea,select,button,a,summary,[role="button"],[contenteditable]') as HTMLInputElement|null;
    const text=control?.tagName==='TEXTAREA'||control?.tagName==='INPUT'&&['text','search','email','url','tel'].includes(control.type);
    let allow=['focusin','focusout','select'].includes(event.type);
    if(['keydown','keyup'].includes(event.type)){
      const key=event as KeyboardEvent;
      allow=key.key==='Tab'&&!key.altKey&&!key.ctrlKey&&!key.metaKey
        ||!!text&&!key.altKey&&(['ArrowLeft','ArrowRight','ArrowUp','ArrowDown','Home','End'].includes(key.key)
          ||(key.ctrlKey||key.metaKey)&&!key.shiftKey&&['a','c'].includes(key.key.toLowerCase()));
    }else if(/^(pointer|mouse|touch)/.test(event.type)||['click','dblclick','wheel','contextmenu','copy'].includes(event.type)){
      allow=!!text||!control;
    }
    event.stopImmediatePropagation();
    if(!allow)event.preventDefault();
  };
  const route=(event:Event)=>{
    if(!blocked()){retained=url();state=target.history.state;return;}
    target.history.replaceState(state,'',retained);event.stopImmediatePropagation();
  };
  events.forEach(name=>target.addEventListener(name,interact,options));
  target.addEventListener('popstate',route,options);
  return()=>{events.forEach(name=>target.removeEventListener(name,interact,options));target.removeEventListener('popstate',route,options);};
}
