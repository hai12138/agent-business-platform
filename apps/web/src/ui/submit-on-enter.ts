import type {KeyboardEvent} from 'react';

/** Use the existing send submitter so native validation and submission guards stay in force. */
export function submitOnEnter(event:KeyboardEvent<HTMLTextAreaElement>) {
 if(event.defaultPrevented||event.key!=='Enter'||event.shiftKey||event.ctrlKey||event.altKey||event.metaKey
  ||event.nativeEvent.isComposing||event.nativeEvent.keyCode===229)return;
 event.preventDefault();
 const input=event.currentTarget;
 if(event.repeat||input.disabled||input.readOnly||!input.value.trim())return;
 const form=input.form,send=form?.querySelector<HTMLButtonElement>('button[type="submit"]');
 if(form&&send&&!send.disabled&&!send.matches(':disabled'))form.requestSubmit(send);
}
