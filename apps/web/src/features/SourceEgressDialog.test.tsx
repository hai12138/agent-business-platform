import {expect,it} from 'vitest';
import {extendTestSourcePolicy} from './SourceEgressDialog';
const id='b4400000-0000-4000-8000-000000000031',existing='b4400000-0000-4000-8000-000000000032',source='b4400000-0000-4000-8000-000000000033';
const policy={id,revision:3,scope:'platform',environment:'TEST',effect:'allow',enabled:true,destinations:[existing],classifications:['Public'],business_id:null,deployment_id:null};
it('only appends the chosen source, preserving the exact existing TEST scope and classifications',()=>{
 const before=structuredClone(policy),after=extendTestSourcePolicy(policy,source);
 expect(after).toEqual({...before,revision:4,destinations:[existing,source]});expect(policy).toEqual(before);
});
it.each([{...policy,environment:'PROD'},{...policy,effect:'deny'},{...policy,enabled:false},{...policy,business_id:source},{...policy,revision:0}])('cannot repurpose another policy kind %#',value=>{
 expect(()=>extendTestSourcePolicy(value,source)).toThrow();
});
it('does not add duplicate or non-platform destinations',()=>{
 expect(()=>extendTestSourcePolicy(policy,existing)).toThrow('已包含');
 expect(()=>extendTestSourcePolicy(policy,'https://example.test')).toThrow();
});
