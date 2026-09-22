import type { RecordModel } from './contracts';
export type PreviewFeedback={kind:'conflict';attempted:RecordModel;latest:RecordModel}|{kind:'success';title:string;description:string;href?:string}|{kind:'execution';title:string;reason:string;execution:'not_started'|'unknown';policy:string;policyHref:string;capacity?:number;active?:number};
/** Ephemeral UI feedback, never a business fact or an authorization input. */
class FeedbackStore {
  private value:PreviewFeedback|null=null;private listeners=new Set<()=>void>();
  snapshot=()=>this.value;
  subscribe=(listener:()=>void)=>{this.listeners.add(listener);return()=>{this.listeners.delete(listener);};};
  show(value:PreviewFeedback){this.value=value;this.listeners.forEach(listener=>listener());}
  close=()=>{this.value=null;this.listeners.forEach(listener=>listener());};
}
export const previewFeedback=new FeedbackStore();
