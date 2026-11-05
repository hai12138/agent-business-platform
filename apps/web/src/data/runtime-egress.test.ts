import {expect,it} from 'vitest';
import {appendConnectionPolicy,connectionPolicy,policyInBoundary,sameConnectionPolicy,type ConnectionPolicy} from './runtime-egress';
const id=(n:number)=>'b5300000-0000-4000-8000-'+String(n).padStart(12,'0');
const boundary={scope:'business' as const,business:id(1),deployment:id(2)};
const before:ConnectionPolicy={id:id(3),revision:7,scope:'business',business_id:id(1),deployment_id:null,environment:'TEST',destinations:[id(4)],classifications:['Internal'],effect:'allow',enabled:true};
it('preserves every old target/classification and exact boundary when appending',()=>{
 const snapshot=structuredClone(before),after=appendConnectionPolicy(before,boundary,id(5),['Public'],id(3));
 expect(after).toEqual({...before,revision:8,destinations:[id(4),id(5)],classifications:['Internal','Public']});expect(before).toEqual(snapshot);
 expect(()=>appendConnectionPolicy(before,boundary,id(4),['Internal'],id(3))).toThrow('已包含');
});
it('creates a version-one exact deployment policy and refuses implicit platform creation',()=>{
 expect(appendConnectionPolicy(null,{...boundary,scope:'deployment'},id(5),['Public'],id(3))).toEqual({...before,revision:1,scope:'deployment',deployment_id:id(2),destinations:[id(5)],classifications:['Public']});
 expect(()=>appendConnectionPolicy(null,{...boundary,scope:'platform'},id(5),['Public'],id(3))).toThrow();
});
it.each([{business_id:id(8)},{deployment_id:id(2)},{effect:'deny'},{enabled:false},{environment:'PROD'},{revision:0}])('rejects foreign, denied, disabled or invalid base %#',change=>{
 expect(()=>appendConnectionPolicy({...before,...change} as ConnectionPolicy,boundary,id(5),['Public'],id(3))).toThrow();
});
it('requires a complete exact receipt, independent of JSON key ordering',()=>{
 expect(sameConnectionPolicy(before,{...before})).toBe(true);expect(sameConnectionPolicy(before,{...before,revision:8})).toBe(false);
 expect(policyInBoundary(before,{...boundary,business:id(9)})).toBe(false);
 expect(()=>connectionPolicy({...before,extra:true})).toThrow();expect(()=>connectionPolicy({...before,classifications:['secret']})).toThrow();
});
