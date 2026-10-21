import type {KeyboardEvent} from 'react';
import {expect,it,vi} from 'vitest';
import {submitOnEnter} from './submit-on-enter';

function setup(overrides:Record<string,unknown>={}) {
 const button={disabled:false,matches:vi.fn(()=>false)};
 const form={querySelector:vi.fn(()=>button),requestSubmit:vi.fn()};
 const input={form,value:'虚构消息',disabled:false,readOnly:false};
 const event={key:'Enter',shiftKey:false,ctrlKey:false,altKey:false,metaKey:false,repeat:false,
  defaultPrevented:false,nativeEvent:{isComposing:false,keyCode:13},currentTarget:input,preventDefault:vi.fn(),...overrides};
 return {button,form,input,event,press:()=>submitOnEnter(event as unknown as KeyboardEvent<HTMLTextAreaElement>)};
}
it('submits Enter once through the existing send button and native form validation',()=>{
 const h=setup();h.press();expect(h.event.preventDefault).toHaveBeenCalledOnce();
 expect(h.form.requestSubmit).toHaveBeenCalledExactlyOnceWith(h.button);
});
it.each([
 {key:'a'},{shiftKey:true},{ctrlKey:true},{altKey:true},{metaKey:true},{defaultPrevented:true},
 {nativeEvent:{isComposing:true,keyCode:13}},{nativeEvent:{isComposing:false,keyCode:229}},
])('preserves newline, other shortcuts and IME input: %j',overrides=>{
 const h=setup(overrides);h.press();expect(h.form.requestSubmit).not.toHaveBeenCalled();expect(h.event.preventDefault).not.toHaveBeenCalled();
});
it('suppresses long-press repeat without inserting a newline or sending again',()=>{
 const h=setup({repeat:true});h.press();expect(h.form.requestSubmit).not.toHaveBeenCalled();expect(h.event.preventDefault).toHaveBeenCalledOnce();
});
it.each(['disabled','readOnly'] as const)('does not submit a %s composer',property=>{
 const h=setup();h.input[property]=true;h.press();expect(h.form.requestSubmit).not.toHaveBeenCalled();
});
it('does not submit whitespace even if the send button is temporarily enabled',()=>{
 const h=setup();h.input.value=' \n  ';h.press();expect(h.form.requestSubmit).not.toHaveBeenCalled();
});
it('does not bypass a disabled send button for busy, permission or unknown states',()=>{
 const h=setup();h.button.disabled=true;h.press();expect(h.form.requestSubmit).not.toHaveBeenCalled();
});
it('does not bypass a disabled fieldset',()=>{
 const h=setup();h.button.matches.mockReturnValue(true);h.press();expect(h.form.requestSubmit).not.toHaveBeenCalled();
});
it('requires the original form and its explicit send submit button',()=>{
 const missing=setup();Object.assign(missing.input,{form:null});missing.press();expect(missing.form.requestSubmit).not.toHaveBeenCalled();
 const stopped=setup();stopped.form.querySelector.mockReturnValue(null as unknown as typeof stopped.button);stopped.press();expect(stopped.form.requestSubmit).not.toHaveBeenCalled();
});
