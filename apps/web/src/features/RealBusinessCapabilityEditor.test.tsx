import {renderToStaticMarkup} from 'react-dom/server';
import {expect,it} from 'vitest';
import {capabilityInterview} from '../data/business-capability-authoring';
import {fixture,id} from '../data/business-capability-authoring.fixture';
import {CapabilityDeclarationReview,RealBusinessCapabilityEditor} from './RealBusinessCapabilityEditor';
it('keeps the C02 modal and explicit proposal controls without an Analyst or raw JSON editor',()=>{
 const f=fixture(),html=renderToStaticMarkup(<RealBusinessCapabilityEditor business={f.record} onClose={()=>{}} onSaved={()=>{}}/>);
 for(const label of ['创建业务能力新版本','能力名称','能力编码','新版本','输入契约','输出契约','权限与前置条件','执行绑定','保存能力草稿提案','明确选择权限范围'])expect(html).toContain(label);
 expect(html).not.toContain('Analyst');expect(html).not.toContain('JSON');expect(html).not.toContain('确认能力声明变更');
});
it('shows exact role, scope, operation and fields in the confirmation review',()=>{
 const f=fixture(),operation=capabilityInterview(f.record,{...f.input,operation:'start',inputFields:[id(4)]},f.roles).operations[0];if(operation.kind!=='set_capabilities')throw Error();
 const html=renderToStaticMarkup(<CapabilityDeclarationReview capability={operation.value[0]} record={f.record}/>);
 for(const value of [id(6),id(2)+' @ 2','仅此能力资源','发起业务实例','字段 4','无业务字段'])expect(html).toContain(value);expect(html).not.toContain('undefined');
});
