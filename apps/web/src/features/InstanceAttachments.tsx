import {useCallback} from 'react';
import {access} from '../data/access';
import {ConversationAttachments} from './ConversationAttachments';
import {useRuntimeRead} from './RuntimeInteraction';
import {Alert} from '../ui/components';

export function InstanceAttachments({instance}:{instance:string}){
  const read=useCallback(()=>access.session(),[]),session=useRuntimeRead(read);
  if(session.error)return <Alert tone="red">{session.error}</Alert>;
  return session.data?.subject_type==='human'?<ConversationAttachments key={instance+':'+session.data.subject_id} conversation={instance} actor={session.data.subject_id} kind="instance"/>:null;
}
