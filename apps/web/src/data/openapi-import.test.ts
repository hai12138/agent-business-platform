import { expect, it } from 'vitest';
import { PlatformService } from './service';
import { MockRepository } from './mock';
import { HttpRepository } from './http';
import { discoverCandidates, registerDataSource, inspectApiDocument, readApiDocumentFile } from './resource-registry';

const input={name:'YAML source',type:'REST API',endpoint:'https://api.example.test',credential_ref:'credential://preview/openapi',environment:'TEST'};
const api=`openapi: 3.0.3
info:
  title: Synthetic API
  version: '1.0'
paths:
  /status:
    get:
      summary: Read status
      parameters:
        - name: id
          in: query
          required: true
          schema:
            type: string
            example: item-1
      responses:
        '200':
          description: OK
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/Status'
components:
  schemas:
    Status:
      type: object
      required: [id, state]
      properties:
        id:
          type: string
          example: item-1
        state:
          type: string
          enum: [ready, pending]
          example: ready
`;

it('imports bounded YAML with local Schema references into reviewable Enterprise candidates without business writes',async()=>{
  const service=new PlatformService(new MockRepository(undefined,[]),new HttpRepository());
  const before=await service.list('instances');
  const source=await registerDataSource(input,api,service);
  const [candidate]=await discoverCandidates(source,service);
  expect(candidate).toMatchObject({name:'Read status',status:'Draft',fields:{scope:'enterprise',kind:'Query',input:'id: string',output:'id, state'}});
  expect(candidate.fields.business).toBeUndefined();
  expect(JSON.parse(String(candidate.fields.mapping))).toEqual([
    {source:'id',target:'id',required:true,type:'string',transform:'保持原值'},
    {source:'state',target:'state',required:true,type:'string',enum:['ready','pending'],transform:'保持原值'},
  ]);
  expect(JSON.parse(String(candidate.fields.sample))).toEqual({id:'item-1',state:'ready'});
  expect(JSON.parse(String(candidate.fields.request_sample))).toEqual({id:'item-1'});
  expect(await service.list('instances')).toEqual(before);
});

it('reads ordinary UTF-8 YAML uploads and rejects unsafe file types, oversize and malformed bytes at the public file seam',async()=>{
  const file=new File([api],'erp-openapi.yaml',{type:'application/yaml'});
  expect(await readApiDocumentFile(file)).toMatchObject({text:api,candidates:[{name:'Read status',kind:'Query'}]});
  await expect(readApiDocumentFile(new File([api],'document.exe'))).rejects.toThrow('JSON / YAML');
  await expect(readApiDocumentFile(new File(['x'.repeat(1024*1024+1)],'big.yml'))).rejects.toThrow('1 MB');
  await expect(readApiDocumentFile(new File([new Uint8Array([0xff,0xfe,0xff])],'bad.yml'))).rejects.toThrow('UTF-8');
});

it.each([
  ['anchor',api.replace('info:', 'info: &shared')],
  ['alias',api.replace('title: Synthetic API', 'title: *shared')],
  ['custom tag',api.replace('title: Synthetic API', 'title: !execute Synthetic')],
  ['duplicate YAML key',api.replace('openapi: 3.0.3', 'openapi: 3.0.3\nopenapi: 3.1.0')],
  ['duplicate JSON key','{"openapi":"3.0.3","openapi":"3.1.0","paths":{"/x":{"get":{"responses":{}}}}}'],
  ['external reference',api.replace('#/components/schemas/Status', 'https://example.test/schema.json')],
  ['missing reference',api.replace('#/components/schemas/Status', '#/components/schemas/Missing')],
  ['cycle',api.replace('Status:\n      type: object','Status:\n      $ref: \'#/components/schemas/Status\'\n    Unused:\n      type: object')],
  ['dangerous key',api.replace('title: Synthetic API','__proto__: {polluted: true}')],
  ['multi document',api+'---\nextra: document'],
  ['block scalar',api.replace('title: Synthetic API','title: |\n    Unsupported multiline')],
  ['oversize',api+'#'+'x'.repeat(1024*1024)],
  ['deep structure',api+'extension:\n'+Array.from({length:45},(_,i)=>' '.repeat((i+1)*2)+'nested:').join('\n')],
  ['large node set',api+'extension: ['+Array.from({length:30001},()=>0).join(',')+']'],
])('rejects %s before creating source/candidate facts',async(_name,document)=>{
  const service=new PlatformService(new MockRepository(undefined,[]),new HttpRepository());
  await expect(registerDataSource(input,document,service)).rejects.toThrow('OpenAPI');
  expect(await service.list('data-sources')).toEqual([]);
  expect(await service.list('capabilities')).toEqual([]);
});

it('keeps quoted reference-like strings inert and resolves escaped local pointer keys',()=>{
  const document=api.replace('summary: Read status', 'summary: "*not-an-alias # literal"').replaceAll('#/components/schemas/Status','#/components/schemas/Status~1v1').replace('    Status:', '    Status/v1:');
  expect(inspectApiDocument(document)[0]).toMatchObject({name:'*not-an-alias # literal',sample:{id:'item-1',state:'ready'}});
});

it('explains unsupported syntax and external references in Chinese while retaining syntax tokens',()=>{
 expect(()=>inspectApiDocument(api.replace('#/components/schemas/Status','https://example.test/schema.json'))).toThrow('OpenAPI 文档：仅支持文档内 $ref，禁止外部引用');
 expect(()=>inspectApiDocument(api.replace('title: Synthetic API','title: *shared'))).toThrow('OpenAPI 文档：不支持标签（tag）、锚点（anchor）、别名（alias）、复杂键或块纯量；请使用普通映射、序列和单行纯量');
});

it('keeps ordinary single-line punctuation as literal text without interpreting code or URLs',()=>{
  const document=api.replace('summary: Read status','summary: Read status, safely (preview)').replace('title: Synthetic API','title: https://example.test/data#section');
  expect(inspectApiDocument(document)[0].name).toBe('Read status, safely (preview)');
});

it('bounds reference count, expansion size, document lines and discovered operations',()=>{
  const operation={get:{responses:{'200':{description:'OK'}}}};
  const root={openapi:'3.1.0',paths:{'/status':operation},components:{schemas:{small:{type:'string'},wide:{enum:Array.from({length:1000},(_,i)=>i)}}}};
  expect(()=>inspectApiDocument(JSON.stringify({...root,extension:Array.from({length:1001},()=>({$ref:'#/components/schemas/small'}))}))).toThrow('引用超过');
  expect(()=>inspectApiDocument(JSON.stringify({...root,extension:Array.from({length:60},()=>({$ref:'#/components/schemas/wide'}))}))).toThrow('展开');
  expect(()=>inspectApiDocument(api+'\n# comment'.repeat(10001))).toThrow('行数');
  expect(()=>inspectApiDocument(JSON.stringify({...root,paths:Object.fromEntries(Array.from({length:201},(_,i)=>['/status/'+i,operation]))}))).toThrow('200');
});

it('retains request/response schemas, declared authentication, examples and webhook candidates without enabling execution',async()=>{
  const service=new PlatformService(new MockRepository(undefined,[]),new HttpRepository());
  const bodySchema={type:'object',required:['state'],properties:{state:{type:'string',enum:['ready','pending']}}};
  const body={content:{'application/json':{schema:bodySchema,example:{state:'pending'}}}};
  const response={content:{'application/json':{schema:{type:'object',required:['ok'],properties:{ok:{type:'boolean'}}},example:{ok:true}}}};
  const requestBody={$ref:'#/components/requestBodies/change'};
  const document={
    openapi:'3.1.0',security:[{token:[]}],
    components:{securitySchemes:{token:{type:'http',scheme:'bearer'}},parameters:{id:{name:'id',in:'path',required:true,schema:{type:'string',example:'item-2'}}},requestBodies:{change:body}},
    paths:{'/items/{id}':{parameters:[{$ref:'#/components/parameters/id'}],post:{summary:'Change state',requestBody,responses:{'200':response}}}},
    webhooks:{changed:{post:{summary:'State changed',security:[],requestBody,responses:{'202':{description:'Acknowledged'}}}}},
  };
  const source=await registerDataSource(input,JSON.stringify(document),service);
  const candidates=await discoverCandidates(source,service);
  expect(candidates.map(row=>[row.name,row.fields.kind,row.fields.endpoint])).toEqual([['Change state','Action','POST /items/{id}'],['State changed','Event','Webhook changed']]);
  expect(candidates.every(row=>row.status==='Draft'&&row.fields.scope==='enterprise'&&!row.fields.business)).toBe(true);
  expect(JSON.parse(String(candidates[0].fields.request_sample))).toEqual({id:'item-2',body:{state:'pending'}});
  expect(JSON.parse(String(candidates[0].fields.sample))).toEqual({ok:true});
  expect(JSON.parse(String(candidates[0].fields.request_schema))).toMatchObject({type:'object',required:['state']});
  expect(JSON.parse(String(candidates[0].fields.response_schema))).toMatchObject({type:'object',required:['ok']});
  expect(JSON.parse(String(candidates[0].fields.authentication))).toEqual(['token (http/bearer)']);
  expect(JSON.parse(String(candidates[1].fields.authentication))).toEqual([]);
  expect(await service.list('events')).toEqual([]);
  expect(await service.list('instances')).toEqual([]);
});
