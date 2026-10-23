import assert from 'node:assert/strict';
import test from 'node:test';
import fixture from './silent-renewal-api-fixture.cjs';
const {createSilentRenewalFixture,CONFIG,IDS}=fixture;
const base='/api/v1/businesses/'+IDS.business+'/resources/';
for(const kind of ['model','data_egress_policy','data_source','knowledge_asset'])test('registers canonical '+kind,()=>{
 let handled=0;
 const f=createSilentRenewalFixture({scenario:{paths:[base+kind],handle(){handled++;throw new Error('unauthorized handler');}}});
 const response=f.handle({method:'GET',url:CONFIG.origin+base+kind,headers:{}},0);
 assert.equal(response.status,401);assert.equal(handled,0);assert.equal(f.snapshot().counts.unknown,0);f.close();
});
for(const path of ['https://external.invalid/api/v1/model','//external.invalid/api/v1/model',base+'../model',base+'model?query=x',base+'model#x',base+'%2e%2e/model',base+'Model',base+'模型',base+'model\\escape','/api/v2/model','/api/v1/'])test('rejects malformed scenario '+path,()=>{
 assert.throws(()=>createSilentRenewalFixture({scenario:{paths:[path],handle(){}}}),/invalid synthetic scenario/);
});
test('retains callback and list requirements',()=>{
 assert.throws(()=>createSilentRenewalFixture({scenario:{paths:base+'model',handle(){}}}),/invalid synthetic scenario/);
 assert.throws(()=>createSilentRenewalFixture({scenario:{paths:[base+'model'],handle:null}}),/invalid synthetic scenario/);
});
