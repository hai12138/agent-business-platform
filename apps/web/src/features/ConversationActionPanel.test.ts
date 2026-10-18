import { Children,createElement,isValidElement,type ChangeEvent,type ReactElement,type ReactNode } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { beforeEach,expect,it,vi } from 'vitest';
import type { AccountLabel } from '../data/account-labels';
import {Button,Select,Textarea} from '../ui/components';
import {RuntimeFields} from './RuntimeInteraction';
import type { OrdinaryInteraction, PreparedActionOffer } from '../data/conversation-runtime';
import { ConversationActionPanel } from './ConversationActionPanel';

const h = vi.hoisted(() => ({ labels: vi.fn<() => ReadonlyMap<string, AccountLabel>>() }));
vi.mock('../ui/use-account-labels', () => ({ useAccountLabels: h.labels }));
beforeEach(() => { h.labels.mockReset().mockReturnValue(new Map()); });

const id = 'a1100000-0000-4000-8000-000000000001';
const view: OrdinaryInteraction = { kind: 'start', publicationId: id, deploymentId: id, fields: [{
  id, label: '申请说明', field_type: 'text', section: '申请', required: true, readonly: false,
  validation: { minimum: null, maximum: null, min_length: null, max_length: null, choices: [] }, value: null,
}] };
const offer: PreparedActionOffer = { id, conversationId: id, turnId: id, integrityHash: 'ab'.repeat(32), conversationRevision: 2, request: {
  publication_id: id, target: { kind: 'start', deployment_id: id }, fields: { [id]: '准备的A' }, expected_conversation_revision: 2, idempotency_key: 'offer-A',
} };
const noop = () => undefined;

it('renders the prepared server A snapshot readonly rather than the changed B editor', () => {
  const html = renderToStaticMarkup(createElement(ConversationActionPanel, { view, values: { [id]: '改变的B' }, comment: '', target: '', offer, busy: false, confirmationStarted: false, onChange: noop, onComment: noop, onTarget: noop, onPrepare: noop, onEdit: noop }));
  expect(html).toContain('准备的A');
  expect(html).not.toContain('改变的B');
  expect(html).toContain('readOnly');
  expect(html).toContain('修改申请信息');
  expect(h.labels).toHaveBeenLastCalledWith([], false);
});


function elements(node:ReactNode):ReactElement<Record<string,unknown>>[]{return Children.toArray(node).flatMap(child=>isValidElement<Record<string,unknown>>(child)?[child,...elements(child.props.children as ReactNode)]:[]);}
function find<T>(node:ReactNode,type:unknown){const found=elements(node).find(element=>element.type===type);if(!found)throw new Error('Expected component missing');return found as ReactElement<T>;}
const task:OrdinaryInteraction={kind:'task',publicationId:id,taskId:id,expectedTaskRevision:4,fields:[{...view.fields[0],label:'Original Field（虚构）',value:'Original value（虚构）'}],action:{action:'transfer',enabled:true,confirmation:true,requires_reason:true,requires_input:false,eligible_target_ids:[id],failure:null}};
function checkTargetAccount(available: boolean) {
 const name = available ? '合成处理账号' : '账号不可用 · ' + id.slice(0, 8);
 if (available) h.labels.mockReturnValue(new Map([[id, { platform_user_id: id, status: 'available', username: name }]]));
 const before=structuredClone(task),onTarget=vi.fn(),onComment=vi.fn(),onPrepare=vi.fn();const tree=ConversationActionPanel({view:task,values:{[id]:'Original value（虚构）'},comment:'',target:'',busy:false,confirmationStarted:false,onChange:noop,onComment,onTarget,onPrepare,onEdit:noop});const html=renderToStaticMarkup(tree);
 expect(html).toContain('人工任务 '+id+' · 修订 4');expect(html).toContain('请选择当前允许的人员');expect(html).toContain('Original Field（虚构）');expect(html).toContain('Original value（虚构）');
 const select = find<Parameters<typeof Select>[0]>(tree, Select);
 const options = Children.toArray(select.props.children)
  .filter(isValidElement<{ value?: string; children: ReactNode }>)
  .map(option => [option.props.value, Children.toArray(option.props.children).join('')]);
 expect(options).toEqual([['', '请选择当前允许的人员'], [id, name + ' · ' + id]]);
 expect(h.labels).toHaveBeenLastCalledWith([id], true);
 select.props.onChange?.({target:{value:id}} as ChangeEvent<HTMLSelectElement>);
 expect(onTarget).toHaveBeenCalledExactlyOnceWith(id);
 find<Parameters<typeof Textarea>[0]>(tree,Textarea).props.onChange?.({target:{value:'Original reason（虚构）'}} as ChangeEvent<HTMLTextAreaElement>);expect(onComment).toHaveBeenCalledExactlyOnceWith('Original reason（虚构）');expect(onPrepare).not.toHaveBeenCalled();expect(task).toEqual(before);
}
it('localizes task and person labels while preserving raw targets, custom field values and callbacks',()=>checkTargetAccount(true));
it('keeps target callbacks and fields when the account is unavailable',()=>checkTargetAccount(false));
it('keeps prepared task inputs immutable and editing locked after confirmation or while busy',()=>{
 const prepared:PreparedActionOffer={...offer,taskId:id,request:{...offer.request,target:{kind:'task_action',task_id:id},expected_task_revision:4,target_user_id:id,comment:'Original reason（虚构）'}};const before=structuredClone(prepared);
 for(const state of [{busy:false,confirmationStarted:true},{busy:true,confirmationStarted:false}]){
  const tree=ConversationActionPanel({view:task,values:{[id]:'changed'},comment:'changed',target:'changed',offer:prepared,...state,onChange:noop,onComment:noop,onTarget:noop,onPrepare:noop,onEdit:noop});
  expect(find<Parameters<typeof Button>[0]>(tree,Button).props.disabled).toBe(true);expect(find<Parameters<typeof RuntimeFields>[0]>(tree,RuntimeFields).props.onChange).toBeUndefined();expect(find<Parameters<typeof RuntimeFields>[0]>(tree,RuntimeFields).props.values).toEqual(prepared.request.fields);const html=renderToStaticMarkup(tree);expect(html).toContain('处理人：'+id);expect(html).toContain('Original reason（虚构）');expect(html).not.toContain('changed');
  expect(h.labels).toHaveBeenLastCalledWith([], false);
 }
 const disabled={...task,action:{...task.action!,enabled:false}},tree=ConversationActionPanel({view:disabled,values:{},comment:'',target:'',busy:false,confirmationStarted:false,onChange:noop,onComment:noop,onTarget:noop,onPrepare:noop,onEdit:noop});expect(find<Parameters<typeof Button>[0]>(tree,Button).props.disabled).toBe(true);expect(prepared).toEqual(before);
});
