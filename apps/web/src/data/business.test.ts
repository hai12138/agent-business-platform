import { describe, expect, it } from 'vitest';
import { workflowXml, interviewDraft, saveBusiness, proposeChange, acceptProposal } from './business';
import { retrieve } from './resources';
import { platform } from './service';
describe('business and resource services',()=>{
  it('uses user-defined process steps and escapes XML input',()=>{const xml=workflowXml(['A & B','<审批>']);expect(xml).toContain('A &amp; B');expect(xml).toContain('&lt;审批&gt;');expect(xml).not.toContain('采购');});
  it('creates a draft without silently confirming unknown dependencies',async()=>{const draft=await interviewDraft('自定义流程','一个新的工作流程');expect(draft.fields.readiness).toBe('Needs Confirmation');expect(draft.links).toEqual([]);});
  it('rejects an out-of-date change proposal',async()=>{const draft=await interviewDraft('提案测试','说明');const proposal=await proposeChange(draft,'增加一个节点');const updated=await saveBusiness({...draft,description:'更新后的说明'},'人工编辑');await expect(acceptProposal(updated,proposal)).rejects.toThrow('基础修订');});
  it('keeps exact proposal content and accepted snapshots while localizing generated history names',async()=>{
    const draft=await interviewDraft('修订核对（虚构）','User-authored purpose（虚构）'),description='Keep original API terms → review（虚构）';
    const proposal=await proposeChange(draft,description);
    expect(proposal).toMatchObject({name:'业务变更提案',description,status:'Needs Confirmation',fields:{target:draft.id,base_revision:draft.revision}});
    const saved=await acceptProposal(draft,proposal),revision=(await platform.list('revisions')).find(row=>row.fields.target===draft.id&&row.fields.revision===saved.revision);
    expect(saved.description).toBe(draft.description+'\n'+description);
    expect(revision).toMatchObject({name:'修订 '+saved.revision,description,status:'Confirmed',fields:{target:draft.id,revision:saved.revision,version:draft.fields.version}});
    expect(JSON.parse(String(revision?.fields.snapshot))).toEqual(saved);
    expect((await platform.get('proposals',proposal.id)).status).toBe('Confirmed');
  });
  it('returns no result instead of invented citations for unrelated queries',async()=>{expect(await retrieve('zzzz-no-match','knowledge1')).toEqual([]);expect((await retrieve('供应商准入','knowledge1'))[0].source).toBe('knowledge1');});
});
