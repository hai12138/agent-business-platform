import {randomId} from '../data/webcrypto';
import type {ModelConfiguration,ModelPricing} from '../data/model-governance';

/** The optional 费用统计 section of the model form: empty means token usage only, priced at 0. */
export interface PricingDraft{currency:'CNY'|'USD';input:string;output:string;basis:string}
export const emptyPricing=():PricingDraft=>({currency:'CNY',input:'',output:'',basis:''});
const touched=(draft:PricingDraft)=>draft.input.trim()!==''||draft.output.trim()!==''||draft.basis.trim()!==''||draft.currency!=='CNY';
const price=(text:string)=>/^\d{1,10}$/.test(text.trim())&&Number(text)<=1_000_000_000;

export function pricingIssues(draft:PricingDraft,type:ModelConfiguration['type']):string[]{
  const issues:string[]=[];
  if(draft.input.trim()!==''&&!price(draft.input))issues.push('输入单价须为 0–1000000000 的整数（分 / 百万词元）');
  if(type==='Chat'&&draft.output.trim()!==''&&!price(draft.output))issues.push('输出单价须为 0–1000000000 的整数（分 / 百万词元）');
  const basis=draft.basis.trim();
  if(basis&&(basis.length>200||/[*?]/.test(basis)||['latest','current'].includes(basis.toLowerCase())))issues.push('价格依据须是确定的版本说明，不能含 * ? 或写 latest / current');
  return issues;
}

/** The pricing sent with a save, or undefined when the section was left alone. */
export function pricingFrom(draft:PricingDraft,type:ModelConfiguration['type'],id:()=>string=randomId):ModelPricing|undefined{
  if(!touched(draft))return undefined;
  const basis=draft.basis.trim();
  return {
    currency:draft.currency,
    input_minor_units_per_million:draft.input.trim()===''?0:Number(draft.input),
    output_minor_units_per_million:type==='Chat'?(draft.output.trim()===''?0:Number(draft.output)):null,
    ...(basis?{price_reference:{resource_id:id(),version:basis}}:{}),
  };
}
