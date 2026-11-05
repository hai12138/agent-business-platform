import {expect,it,vi} from 'vitest';
import {IntegrationRepository} from './integration-api';

const id='b4400000-0000-4000-8000-000000000001',source='b4400000-0000-4000-8000-000000000002';
const row={id,name:'Local database reader',kind:'database_password',environment:'TEST',available:true};
it('reads references for the selected source and keeps unavailable entries distinct',async()=>{
 const request=vi.fn().mockResolvedValue([row,{...row,id:source,available:false}]);
 const refs=await new IntegrationRepository({request}).credentialReferences('database_password',source);
 expect(request).toHaveBeenCalledExactlyOnceWith('/data-sources/credential-references?kind=database_password&source_id='+source);
 expect(refs.map(r=>r.available)).toEqual([true,false]);expect(refs[0].name).toBe(row.name);
});
it.each([
 [{...row,kind:'bearer'}], [{...row,environment:'PROD'}], [{...row,available:'true'}],
 [{...row,variable:'PRIVATE_ENV_NAME'}], [{...row,password:'not-a-reference'}], [row,row], [{...row,name:''}],
].map(rows=>({rows})))('rejects mismatched or non-metadata catalogs %#',async({rows})=>{
 const api=new IntegrationRepository({request:vi.fn().mockResolvedValue(rows)});
 await expect(api.credentialReferences('database_password')).rejects.toMatchObject({code:'validation'});
});
it('does not treat failed reads as an empty successful catalog',async()=>{
 const request=vi.fn().mockRejectedValue(new Error('unavailable'));
 await expect(new IntegrationRepository({request}).credentialReferences('bearer')).rejects.toThrow('unavailable');
 expect(request).toHaveBeenCalledOnce();
});
