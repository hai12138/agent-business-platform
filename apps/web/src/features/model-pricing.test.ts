import {describe,expect,it} from 'vitest';
import {emptyPricing,pricingFrom,pricingIssues} from './model-pricing';
import {approvalNotice} from './ModelApprovalStatus';
import type {ModelApproval} from '../data/model-approvals';

describe('费用统计（可选）',()=>{
  it('is not sent when left alone',()=>{expect(pricingFrom(emptyPricing(),'Chat')).toBeUndefined();});
  it('sends zero for the blank price of the other direction and only a Chat has an output price',()=>{
    expect(pricingFrom({...emptyPricing(),input:'12'},'Chat')).toEqual({currency:'CNY',input_minor_units_per_million:12,output_minor_units_per_million:0});
    expect(pricingFrom({...emptyPricing(),currency:'USD',input:'3',output:'9'},'Embedding')).toEqual({currency:'USD',input_minor_units_per_million:3,output_minor_units_per_million:null});
  });
  it('maps the basis text to an exact price reference',()=>{
    expect(pricingFrom({...emptyPricing(),basis:'2026-12 价目'},'Chat',()=>'00000000-0000-4000-8000-000000000001')?.price_reference).toEqual({resource_id:'00000000-0000-4000-8000-000000000001',version:'2026-12 价目'});
  });
  it('refuses non-integers, negatives, too large values and moving price references',()=>{
    expect(pricingIssues({...emptyPricing(),input:'1.5'},'Chat')).toHaveLength(1);
    expect(pricingIssues({...emptyPricing(),input:'-1'},'Chat')).toHaveLength(1);
    expect(pricingIssues({...emptyPricing(),output:'1000000001'},'Chat')).toHaveLength(1);
    expect(pricingIssues({...emptyPricing(),output:'abc'},'Embedding')).toEqual([]);
    expect(pricingIssues({...emptyPricing(),basis:'Latest'},'Chat')).toHaveLength(1);
    expect(pricingIssues({...emptyPricing(),input:'0',output:'0',basis:'v1'},'Chat')).toEqual([]);
  });
});

describe('approval notice',()=>{
  const item=(status:ModelApproval['status'])=>({status}) as ModelApproval;
  it('is silent while approved and explains the retry otherwise',()=>{
    expect(approvalNotice(undefined)).toBeNull();
    expect(approvalNotice(item('active'))).toBeNull();
    expect(approvalNotice(item('none'))).toContain('测试连接时会自动重试');
    expect(approvalNotice(item('stale'))).toContain('测试连接时会自动重试');
  });
});
