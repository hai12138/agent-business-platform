import {renderToStaticMarkup} from 'react-dom/server';
import {expect,it} from 'vitest';
import {RealCapabilityState,realCapabilityState} from './RealCapabilityState';
const real={real:true,runtime:true,agents:true};
it.each(['/testing/regression','/runtime/traces','/settings/policy','/resources/assets','/resources/assets/id','/resources/dependencies','/security/audit','/search?q=sample'])('exposes the real gap at %s without simulated data or controls',path=>{
 const state=realCapabilityState(path,real);expect(state).not.toBeNull();const html=renderToStaticMarkup(<RealCapabilityState state={state!}/>);
 expect(html).toContain('尚未');expect(html).not.toContain('下方相关页面');expect(html).toContain('<a ');expect(html).not.toMatch(/待接入与验收|未取得发布统计|Mock|Hybrid|API Contract|<button|<input|共 0|0 个|PASS|FAIL/);
 expect(realCapabilityState(path,{...real,real:false})).toBeNull();
});
it.each(['/releases','/releases/versions','/releases/channels','/security/identity-bindings','/security/identity-providers','/security/organizations','/security/users','/security/users/id','/agents/id','/agents/id/overview','/agents/id/capabilities','/agents/id/knowledge','/agents/id/versions','/resources/plugins','/resources/plugins/id','/businesses','/businesses/new','/businesses/id/designer','/agents','/agents/id/builder','/agents/id/model-policy','/agents/id/my-work','/settings/models','/settings/models/id','/settings/model-policy','/resources/requirements','/resources/knowledge','/resources/knowledge/id','/resources/retrieval','/resources/data-sources','/resources/data-sources/id','/resources/capabilities','/resources/capabilities/id','/runtime','/runtime/id','/runtime/approvals','/portal','/my-work','/h5','/conversation/id','/testing','/testing?agent=id','/security/platform-roles','/security/business-roles'])('preserves the existing typed route %s',path=>{
 expect(realCapabilityState(path,real)).toBeNull();
});
it('keeps typed Agent testing when workflow testing is absent, without falling back to preview',()=>{
 expect(realCapabilityState('/testing?agent=id',{...real,runtime:false})).toBeNull();
 expect(realCapabilityState('/testing',{...real,runtime:false})).not.toBeNull();
 expect(realCapabilityState('/testing?agent=id',{...real,runtime:false,agents:false})).not.toBeNull();
});
it('preserves and escapes the search text without inventing result counts',()=>{
 const state=realCapabilityState('/search?q=%3Cscript%3E',real)!;
 const html=renderToStaticMarkup(<RealCapabilityState state={state}/>);expect(html).toContain('&lt;script&gt;');expect(html).not.toContain('<script>');expect(html).not.toContain('0');
});
